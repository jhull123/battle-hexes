"""Validate campaign reset history and compare it with checkpoint snapshots."""

from collections import Counter
import json

from battle_agent_rl.ppo.episode_schedule import CurriculumReset
from .reward_evidence import validate_reward_evidence
from .store import candidate_path


def read_training(run):
    path = run.root / "training.json"
    if not path.is_file():
        raise ValueError("Campaign training is not complete")
    record = json.loads(path.read_text(encoding="utf-8"))
    validate_training(run, record)
    return record


def load_candidate(run, identity, training):
    """Reload and verify a recorded candidate before evaluation."""
    model, manifest = run.load_checkpoint(identity, identity["path"])
    check_checkpoint_resets(identity, manifest, training)
    return model


def _reset_fields(episode):
    return {key: episode[key] for key in CurriculumReset.model_fields
            if key in episode}


def _validate_resets(config, episodes):
    if not episodes or len(episodes) > config.total_timesteps + 1:
        raise ValueError("Invalid training reset count")
    schedule = config.opponent_schedule
    progress = 0
    for ordinal, row in enumerate(episodes):
        outcome, decisions = row["outcome"], row["decisions"]
        if (type(decisions) is not int or decisions < 0
                or outcome not in (None, "win", "loss", "draw")
                or (outcome is None and ordinal != len(episodes) - 1)
                or (outcome is not None and decisions == 0)):
            raise ValueError("Invalid training episode decisions or outcome")
        seed = config.training_seed_at(ordinal)
        if schedule.version == 1:
            matches = (row["seed"] == seed
                       and row["opponent"] == schedule.policy_at(ordinal))
        else:
            expected = schedule.reset_record(
                seed, 1 - config.learner_seat, progress,
            )
            matches = CurriculumReset.model_validate(
                _reset_fields(row),
            ) == expected
        if not matches:
            raise ValueError("Actual training resets violate the schedule")
        progress += decisions
    if schedule.version == 2 and episodes[-1]["outcome"] is not None:
        raise ValueError("Training log is missing the final eager reset")


def validate_training(run, record):
    config = run.config
    budget = config.total_timesteps
    episodes, candidates = record["episodes"], record["candidates"]
    _validate_resets(config, episodes)
    outcomes = Counter(e["outcome"] for e in episodes if e["outcome"])
    if (record["plan_sha256"] != run.plan_sha256
            or not record["parameters_changed"]
            or record["optimizer_steps"] < 1
            or record["collected_steps"] != budget
            or record["accepted_orders"] != budget
            or record["completed_rollouts"] != budget // config.n_steps
            or len(record["actions"]) != budget
            or sum(e["decisions"] for e in episodes) != budget
            or outcomes != record["outcomes"]
            or [entry["steps"] for entry in candidates] != config.checkpoints()
            or candidates[-1]["reset_count"] != len(episodes)
            or candidates[-1]["optimizer_steps"] != record["optimizer_steps"]):
        raise ValueError("Training evidence does not match the campaign")
    _validate_candidates(config, record)
    validate_reward_evidence(run, record)


def _validate_candidates(config, record):
    previous_updates = 0
    for entry in record["candidates"]:
        if (entry["path"] != candidate_path(entry["steps"])
                or entry["rollouts"] != entry["steps"] // config.n_steps
                or entry["policy_sha256"] == record["initial_policy_sha256"]
                or entry["optimizer_steps"] <= previous_updates
                or type(entry["reset_count"]) is not int
                or not 1 <= entry["reset_count"] <= len(record["episodes"])):
            raise ValueError("Invalid post-update checkpoint evidence")
        previous_updates = entry["optimizer_steps"]


def check_checkpoint_resets(identity, manifest, record):
    training = manifest["training"]
    episodes = record["episodes"]
    if training["opponent_policy"]["version"] == 2:
        # The log is validated before deriving the prefix. A reset before
        # the step callback can land exactly on the snapshot's timestep.
        episodes = [row for row in episodes
                    if row["accepted_orders_at_reset"]
                    <= training["actual_timesteps"]]
        expected = [_reset_fields(episode) for episode in episodes]
        if training["episode_resets"] != expected:
            raise ValueError(
                "Checkpoint disagrees with actual training resets"
            )
    else:
        episodes = episodes[:identity["reset_count"]]
    if (identity["reset_count"] != len(episodes)
            or training["episode_seeds"] != [e["seed"] for e in episodes]
            or training["optimizer_updates"] != identity["optimizer_steps"]):
        raise ValueError("Checkpoint disagrees with actual training resets")
