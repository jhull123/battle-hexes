"""Run or verify explicit checkpoint evaluation for a scenario campaign."""

from contextlib import contextmanager
from hashlib import sha256
import json

from battle_agent_rl.ppo.artifacts import digest, policy_digest
from battle_agent_rl.ppo.scenario_policy import ScenarioPolicy

from .config import PPO
from .curriculum_evaluation import EvaluatedPolicy, play_comparison_game
from .fixed_checkpoint_evidence import (
    evaluation_metadata, summarize_fixed_games,
)
from .runtime import verify_runtime_record
from .store import non_serving_path, read_json, write_once
from .training_evidence import (
    check_checkpoint_resets, load_candidate, read_training,
)


FIXED_CHECKPOINTS = "fixed-checkpoints"


def evaluate_fixed_checkpoints(run, runtime, *, steps):
    """Evaluate recorded steps against scripted play and publish once."""
    with _stage_context(run) as directory:
        verify_runtime_record(runtime)
        training, metadata = _request(run, steps)
        started = dict(metadata, runtime=runtime)
        policies = _preflight(run, metadata["checkpoints"], training)

        directory.mkdir()  # Claim the stage without replacing existing output.
        write_once(directory / "started.json", started)
        games = _play_games(run, policies)
        summaries = summarize_fixed_games(run, metadata["checkpoints"], games)
        _verify_source_files(run, metadata)
        _publish(directory, games, summaries)
        return {"evaluation": started, "games": games, "summaries": summaries}


def read_fixed_checkpoints(run, *, steps):
    """Return verified settings and results, or None for an absent stage."""
    with _stage_context(run) as directory:
        if not directory.exists() and not directory.is_symlink():
            return None
        if directory.is_symlink():
            raise ValueError("Expected a campaign evidence directory")
        training, metadata = _request(run, steps)
        report = read_json(directory / "report.json")
        started = _read_bound(
            directory / "started.json", report["started_sha256"],
        )
        runtime = started["runtime"]
        verify_runtime_record(runtime)
        if started != dict(metadata, runtime=runtime):
            raise ValueError("Evaluation metadata differs from the request")
        games = _read_bound(directory / "games.json", report["games_sha256"])
        summaries = summarize_fixed_games(run, metadata["checkpoints"], games)
        if report["summaries"] != summaries:
            raise ValueError("Report summaries differ from retained games")
        for identity in metadata["checkpoints"]:
            manifest = run.checkpoint_manifest(identity, identity["path"])
            check_checkpoint_resets(identity, manifest, training)
        _verify_source_files(run, metadata)
        return {"evaluation": started, "games": games, "summaries": summaries}


@contextmanager
def _stage_context(run):
    directory = run.root / FIXED_CHECKPOINTS
    try:
        non_serving_path(run.root)
        yield directory
    except (OSError, ValueError, RuntimeError, AssertionError, KeyError,
            TypeError, AttributeError) as error:
        raise ValueError(f"{directory}: {error}") from error


def _request(run, steps):
    steps = list(steps)
    if (not steps or any(type(step) is not int or step < 1 for step in steps)
            or len(steps) != len(set(steps))):
        raise ValueError("Expected distinct positive integer checkpoint steps")
    path = run.root / "training.json"
    if not path.is_file():
        raise ValueError("Campaign training is not complete")
    training_sha256 = digest(path)
    training = read_training(run)
    by_step = {identity["steps"]: identity for identity in
               training["candidates"]}
    unknown = sorted(set(steps) - by_step.keys())
    if unknown:
        raise ValueError(f"Unrecorded checkpoint steps: {unknown}")
    candidates = [by_step[step] for step in sorted(steps)]
    return training, evaluation_metadata(run, training_sha256, candidates)


def _preflight(run, candidates, training):
    policies = []
    for identity in candidates:
        try:
            model = load_candidate(run, identity, training)
            policies.append(EvaluatedPolicy(
                PPO, ScenarioPolicy(model, run.task), identity,
                model_seed=run.config.model_seed,
            ))
        except (OSError, KeyError, TypeError, ValueError,
                RuntimeError) as error:
            raise ValueError(f"Step {identity['steps']}: {error}") from error
    return policies


def _play_games(run, policies):
    games = []
    opening = run.config.opponent_schedule.scripted_opening
    settings = opening.controller_settings()
    for policy in policies:
        identity = policy.checkpoint
        for seed in run.config.held_out_seeds:
            try:
                row, _ = play_comparison_game(
                    run.task, seed, PPO, policy, settings, audit=False,
                )
            except (ValueError, RuntimeError, AssertionError,
                    OSError) as error:
                raise ValueError(
                    f"Step {identity['steps']}, seed {seed}: {error}"
                ) from error
            games.append(row)
        if policy_digest(policy.policy.model) != identity["policy_sha256"]:
            raise ValueError(f"Step {identity['steps']}: policy mutated")
    return games


def _verify_source_files(run, metadata):
    for filename, key in (("plan.json", "plan_sha256"),
                          ("training.json", "training_sha256"),
                          ("scenario.json", "scenario_sha256")):
        if digest(run.root / filename) != metadata[key]:
            raise ValueError(f"Campaign input changed: {filename}")
    for identity in metadata["checkpoints"]:
        directory = run.root / identity["path"]
        if (digest(directory / "manifest.json") != identity["manifest_sha256"]
                or digest(directory / "checkpoint.zip")
                != identity["checkpoint_sha256"]):
            raise ValueError(f"Step {identity['steps']}: artifact changed")


def _publish(directory, games, summaries):
    games_path = directory / "games.json"
    write_once(games_path, games)
    pending = directory / ".report.json.tmp"
    write_once(pending, {
        "started_sha256": digest(directory / "started.json"),
        "games_sha256": digest(games_path),
        "summaries": summaries,
    })
    pending.replace(directory / "report.json")


def _read_bound(path, expected_digest):
    contents = path.read_bytes()
    if sha256(contents).hexdigest() != expected_digest:
        raise ValueError(f"Evidence binding differs for {path.name}")
    return json.loads(contents)
