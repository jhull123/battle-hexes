"""Campaign plan, checkpoint identities and write-once selection storage."""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
from shutil import copyfile

from battle_hexes_core.scenario.scenario_loader import (
    ScenarioData, ScenarioPaths,
)

from battle_agent_rl.ppo.artifacts import digest, policy_digest, write_json
from battle_agent_rl.ppo.reward_shaping import (
    REWARD_FORMAT_VERSION, TrainingReward,
)
from battle_agent_rl.ppo.scenario_artifact import (
    load_model, read_manifest, validate_artifact,
)
from battle_agent_rl.ppo.scenario_manifest import (
    interface_record, provenance_record,
)
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from .config import ALGORITHM, CampaignConfig


_SERVING = Path(__file__).resolve().parents[4] / "archive" / "ppo"
SELECTED = "selected"
PLAN_FORMAT_VERSION = 2
_PLAN_REWARD_VERSIONS = {1: 1, PLAN_FORMAT_VERSION: REWARD_FORMAT_VERSION}
_HISTORICAL_PLAN_KEYS = {
    "config", "protocol", "interface", "provenance", "runtime",
    "scenario_source",
}


def candidate_path(steps):
    return f"candidates/step-{steps:09d}"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_once(path, record):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2, sort_keys=True)
        handle.write("\n")


def _task(config, raw):
    if hashlib.sha256(raw).hexdigest() != config.scenario_sha256:
        raise ValueError("Pinned scenario file digest mismatch")
    scenario = ScenarioData.model_validate_json(raw)
    if scenario.id != config.scenario_id:
        raise ValueError("Scenario file ID does not match campaign")
    return ScenarioTask(scenario, config.learner_seat)


def _source(config, config_path):
    directory = (config_path.parent / config.scenario_dir
                 if config.scenario_dir else ScenarioPaths.default().directory)
    return directory / f"{config.scenario_id}.json"


def _plan_reward(plan, config):
    if "plan_format_version" not in plan:
        if plan.keys() != _HISTORICAL_PLAN_KEYS:
            raise ValueError("Invalid historical campaign plan")
        if config.objective_control_weight or config.objective_security_weight:
            raise ValueError("Historical plans require terminal-only rewards")
        return None
    version = plan["plan_format_version"]
    if type(version) is not int or version not in _PLAN_REWARD_VERSIONS:
        raise ValueError("Unsupported campaign plan format")
    reward = _read_plan_reward(version, plan.get("training_reward"))
    if reward != config.training_reward:
        raise ValueError("Saved plan has different training reward settings")
    return reward


def _read_plan_reward(plan_format_version, record):
    return TrainingReward.from_record(
        record, expected_version=_PLAN_REWARD_VERSIONS[plan_format_version])


@dataclass(frozen=True)
class CampaignRun:
    root: Path
    config: CampaignConfig
    task: ScenarioTask
    plan_sha256: str
    training_reward: TrainingReward | None = None
    plan_format_version: int | None = None

    def plan_config(self):
        """Compare and bind configs in the shape used by the saved plan."""
        exclude = set()
        if self.plan_format_version != PLAN_FORMAT_VERSION:
            exclude.add("objective_security_weight")
        if self.plan_format_version is None:
            exclude.add("objective_control_weight")
        return self.config.model_dump(exclude=exclude)

    def validate_reward_descriptor(self, record):
        reward = _read_plan_reward(self.plan_format_version, record)
        if reward != self.training_reward:
            raise ValueError("Training reward descriptor disagrees with plan")

    @classmethod
    def start(cls, root, config_path, runtime):
        if root.exists():
            raise ValueError("Campaign requires a new run directory")
        config = CampaignConfig.model_validate_json(config_path.read_bytes())
        config.require_curriculum()
        reward = config.training_reward
        source = _source(config, config_path)
        raw = source.read_bytes()
        task = _task(config, raw)
        root.mkdir(parents=True)
        (root / "scenario.json").write_bytes(raw)
        plan = {"config": config.model_dump(), "protocol": config.protocol,
                "interface": interface_record(task),
                "provenance": provenance_record(task), "runtime": runtime,
                "scenario_source": str(source.resolve()),
                "plan_format_version": PLAN_FORMAT_VERSION,
                "training_reward": reward.record()}
        write_json(root / "plan.json", plan)
        return cls(root, config, task, digest(root / "plan.json"), reward,
                   PLAN_FORMAT_VERSION)

    @classmethod
    def open(cls, root, config_path):
        plan_path = root / "plan.json"
        if not plan_path.is_file():
            raise ValueError("Campaign training is not complete")
        config = CampaignConfig.model_validate_json(config_path.read_bytes())
        raw = (root / "scenario.json").read_bytes()
        plan = read_json(plan_path)
        reward = _plan_reward(plan, config)
        task = _task(config, raw)
        run = cls(root, config, task, digest(plan_path), reward,
                  plan.get("plan_format_version"))
        if (plan["config"] != run.plan_config()
                or plan["protocol"] != config.protocol
                or plan["provenance"] != provenance_record(task)
                or plan["interface"] != interface_record(task)):
            raise ValueError("Saved plan does not match campaign inputs")
        return run

    def _checkpoint_directory(self, identity, path):
        directory = self.root / path
        if digest(directory / "manifest.json") != identity["manifest_sha256"]:
            raise ValueError("Checkpoint manifest digest mismatch")
        return directory

    def checkpoint_manifest(self, identity, path):
        directory = self._checkpoint_directory(identity, path)
        manifest = validate_artifact(
            directory, self.task, identity["checkpoint_sha256"],
            campaign_training_seeds=self.config.training_seeds,
        )
        self._check_manifest(identity, manifest)
        return manifest

    def retained_candidate_manifest(self, identity):
        """Verify retained candidate metadata without opening its archive."""
        directory = self._checkpoint_directory(identity, identity["path"])
        manifest = read_manifest(
            directory, self.task,
            campaign_training_seeds=self.config.training_seeds,
        )
        self._check_manifest(identity, manifest)
        if manifest["checkpoint"]["sha256"] != identity["checkpoint_sha256"]:
            raise ValueError("Candidate archive digest differs from manifest")
        return manifest

    def load_checkpoint(self, identity, path):
        directory = self._checkpoint_directory(identity, path)
        model, manifest = load_model(
            directory, self.task, identity["checkpoint_sha256"],
            campaign_training_seeds=self.config.training_seeds,
        )
        self._check_manifest(identity, manifest)
        if policy_digest(model) != identity["policy_sha256"]:
            raise ValueError("Checkpoint does not match its campaign identity")
        return model, manifest

    def _check_manifest(self, identity, manifest):
        config = self.config
        training = manifest["training"]
        if (manifest["provenance"] != provenance_record(self.task)
                or manifest["training_seed"] != config.model_seed
                or training["actual_timesteps"] != identity["steps"]
                or training["total_timesteps"] != config.total_timesteps
                or training["n_steps"] != config.n_steps
                or training["batch_size"] != config.batch_size
                or training["cycle_limit"] != self.task.spec.turn_limit
                or training["algorithm"] != ALGORITHM
                or training["opponent_policy"] !=
                config.opponent_schedule.model_dump()):
            raise ValueError("Checkpoint does not match its campaign identity")
        if self.training_reward is not None:
            self.validate_reward_descriptor(training.get("reward"))
        elif "reward" in training:
            raise ValueError("Unversioned plan has checkpoint reward metadata")

    def validation_destination(self):
        occupied = ("freeze.json", SELECTED, "held-out", "validation")
        if any((self.root / name).exists() for name in occupied):
            raise ValueError("Validation cannot replace an existing selection")
        return self.root / "validation"

    def freeze(self, ranking, *, validation_evidence=None):
        winner = ranking[0]["checkpoint"]
        selected = self.root / SELECTED
        selected.mkdir()  # Never replace any part of an existing selection.
        for name in ("manifest.json", "checkpoint.zip"):
            copyfile(self.root / winner["path"] / name, selected / name)
        self.load_checkpoint(winner, SELECTED)
        freeze = {"plan_sha256": self.plan_sha256,
                  "selected_path": SELECTED,
                  "checkpoint": winner, "validation_ranking": ranking}
        if validation_evidence is not None:
            freeze["validation_evidence"] = validation_evidence
        write_once(self.root / "freeze.json", freeze)
        return freeze

    def frozen_checkpoint(self, candidates):
        path = self.root / "freeze.json"
        if not path.is_file():
            raise ValueError("Held-out evaluation requires a frozen selection")
        freeze = read_json(path)
        chosen, ranking = freeze["checkpoint"], freeze["validation_ranking"]
        if (freeze["plan_sha256"] != self.plan_sha256
                or freeze["selected_path"] != SELECTED
                or not ranking or ranking[0]["checkpoint"] != chosen
                or chosen not in candidates
                or sorted(r["checkpoint"]["path"] for r in ranking)
                != sorted(c["path"] for c in candidates)
                or any(r["checkpoint"] not in candidates for r in ranking)):
            raise ValueError("Freeze does not match the recorded campaign")
        model, manifest = self.load_checkpoint(chosen, SELECTED)
        return chosen, model, manifest


def non_serving_path(path):
    root = path.resolve()
    if root.is_relative_to(_SERVING.resolve()):
        raise ValueError("Campaign outputs cannot use the serving archive")
    return root
