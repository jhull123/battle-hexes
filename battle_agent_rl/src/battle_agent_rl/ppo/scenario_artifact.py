"""Save, validate and load task-bound PPO checkpoints."""

import json
import hashlib
from pathlib import Path
import pickle
from zipfile import BadZipFile

from sb3_contrib import MaskablePPO
import torch

from .artifact_validation_cache import ArtifactValidationCache
from .artifacts import compatible_versions, digest, versions, write_json
from .reward_shaping import TrainingReward, unit_interval
from .scenario_manifest import (
    POLICY_KWARGS, interface_record, provenance_record,
    validate_training_opponent,
)
from .scenario_policy import ScenarioPolicy


_validation_cache = ArtifactValidationCache()


def _algorithm_record(model):
    return {
        "learning_rate": model.learning_rate,
        "gamma": model.gamma, "gae_lambda": model.gae_lambda,
        "n_epochs": model.n_epochs, "clip_range": model.clip_range(1),
        "ent_coef": model.ent_coef, "vf_coef": model.vf_coef,
        "max_grad_norm": model.max_grad_norm,
        "normalize_advantage": model.normalize_advantage,
        "target_kl": model.target_kl,
    }


def save_run(run_dir, model, task, *, seed, total_timesteps, n_steps,
             batch_size, episode_seeds, outcomes, changed,
             optimizer_updates=None, cycle_limit=None,
             opponent_policy="random", episode_resets=None,
             campaign_training_seeds=None, training_reward=None):
    ScenarioPolicy(model, task)  # Reject a mislabeled model before publishing.
    training = {
        "total_timesteps": total_timesteps, "n_steps": n_steps,
        "batch_size": batch_size, "actual_timesteps": model.num_timesteps,
        "optimizer_updates": optimizer_updates,
        "ppo_epochs": model._n_updates, "episode_seeds": list(episode_seeds),
        "outcomes": outcomes, "parameters_changed": changed,
        "cycle_limit": cycle_limit or task.spec.turn_limit,
        "opponent_policy": opponent_policy,
        "torch_num_threads": torch.get_num_threads(),
        "algorithm": _algorithm_record(model),
    }
    if episode_resets is not None:
        training["episode_resets"] = [row.copy() for row in episode_resets]
    if training_reward is not None:
        training["reward"] = training_reward.record()
        _validate_reward_discount(training, model.gamma)
    validate_training_opponent(
        training, task.learner_seat, training_seed=seed,
        campaign_training_seeds=campaign_training_seeds,
    )
    directory = Path(run_dir)
    directory.mkdir(parents=True, exist_ok=False)
    archive = directory / "checkpoint.zip"
    model.save(archive)
    manifest = {
        "format_version": 3, **interface_record(task),
        "provenance": provenance_record(task),
        "device": "cpu", "versions": versions(), "training_seed": seed,
        "policy": {"name": "MultiInputPolicy", "kwargs": POLICY_KWARGS},
        "training": training,
        "checkpoint": {"path": archive.name, "sha256": digest(archive)},
    }
    write_json(directory / "manifest.json", manifest)
    return manifest


def _validate_reward_discount(training, gamma):
    if "reward" in training:
        settings = TrainingReward.from_record(training["reward"])
        if settings.gamma != unit_interval(gamma, "gamma"):
            raise ValueError("Checkpoint gamma disagrees with training reward")


def _validate_manifest(manifest, task, runtime, check_versions,
                       campaign_training_seeds):
    expected = interface_record(task)
    training = manifest["training"]
    entry = manifest["checkpoint"]
    provenance = manifest["provenance"]
    # Provenance is self-consistent evidence, NOT an exact-gameplay gate.
    snapshot_digest = hashlib.sha256(json.dumps(
        provenance["scenario_data"], sort_keys=True).encode()).hexdigest()
    validate_training_opponent(
        training, task.learner_seat,
        training_seed=manifest.get("training_seed"),
        campaign_training_seeds=campaign_training_seeds,
    )
    if "reward" in training:
        _validate_reward_discount(training, training["algorithm"]["gamma"])
    if (manifest["format_version"] != 3 or
            any(manifest.get(k) != v for k, v in expected.items()) or
            manifest["device"] != "cpu" or
            not check_versions(manifest["versions"], dict(runtime)) or
            manifest["policy"] != {"name": "MultiInputPolicy",
                                   "kwargs": POLICY_KWARGS} or
            not training["parameters_changed"] or
            training["optimizer_updates"] < 1 or
            not 1 <= training["cycle_limit"] <= task.spec.turn_limit or
            entry["path"] != "checkpoint.zip" or
            not isinstance(entry["sha256"], str) or
            len(entry["sha256"]) != 64 or
            provenance["sha256"] != snapshot_digest):
        raise ValueError("Incompatible scenario PPO artifact manifest")


def read_manifest(run_dir, task, *, runtime=None,
                  check_versions=compatible_versions,
                  campaign_training_seeds=None):
    """Read a standalone manifest or validate it with a campaign seed plan."""
    try:
        manifest = json.loads((Path(run_dir) / "manifest.json").read_text())
        _validate_manifest(manifest, task, runtime or versions(),
                           check_versions, campaign_training_seeds)
        return manifest
    except (OSError, KeyError, TypeError, AttributeError,
            json.JSONDecodeError) as error:
        raise ValueError(
            f"Invalid scenario PPO artifact: {error}") from error


def validate_artifact(run_dir, task, checkpoint_digest=None, *,
                      check_versions=compatible_versions,
                      campaign_training_seeds=None):
    runtime = versions()
    interface = json.dumps(interface_record(task), sort_keys=True)
    if campaign_training_seeds is not None:
        campaign_training_seeds = tuple(campaign_training_seeds)

    def validate(directory):
        manifest = read_manifest(
            directory, task, runtime=runtime, check_versions=check_versions,
            campaign_training_seeds=campaign_training_seeds,
        )
        if digest(directory / "checkpoint.zip") != \
                manifest["checkpoint"]["sha256"]:
            raise ValueError("Checkpoint digest mismatch")
        return manifest

    try:
        manifest = _validation_cache.validate(
            run_dir, (runtime, interface, check_versions,
                      campaign_training_seeds), validate,
        )
    except OSError as error:
        raise ValueError(f"Missing scenario checkpoint: {error}") from error
    if checkpoint_digest not in (None, manifest["checkpoint"]["sha256"]):
        raise ValueError("Checkpoint digest mismatch")
    return manifest


def load_model(run_dir, task, checkpoint_digest=None, *,
               check_versions=compatible_versions,
               campaign_training_seeds=None):
    manifest = validate_artifact(
        run_dir, task, checkpoint_digest, check_versions=check_versions,
        campaign_training_seeds=campaign_training_seeds,
    )
    try:
        archive = Path(run_dir) / "checkpoint.zip"
        model = MaskablePPO.load(archive, device="cpu")
    except (OSError, EOFError, RuntimeError, BadZipFile, KeyError,
            AttributeError, TypeError, pickle.UnpicklingError) as error:
        raise ValueError(
            f"Missing or damaged PPO checkpoint: {error}",
        ) from error
    ScenarioPolicy(model, task)  # Check the archive's persisted binding too.
    _validate_reward_discount(manifest["training"], model.gamma)
    return model, manifest
