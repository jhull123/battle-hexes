"""Validate campaign reset history and compare it with checkpoint snapshots."""

from collections import Counter
import json
from math import isclose

from battle_agent_rl.ppo.episode_schedule import CurriculumReset
from battle_agent_rl.ppo.reward_shaping import TrainingReward

from .store import candidate_path


def read_training(run):
    path = run.root / "training.json"
    if not path.is_file():
        raise ValueError("Campaign training is not complete")
    record = json.loads(path.read_text(encoding="utf-8"))
    validate_training(run, record)
    return record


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
    if run.training_reward is not None:
        _validate_rewards(run.training_reward, record)


def _validate_rewards(settings, record):
    if TrainingReward.from_record(record.get("training_reward")) != settings:
        raise ValueError("Training log disagrees with campaign reward")
    steps = record.get("reward_steps")
    if not isinstance(steps, list) or len(steps) != record["collected_steps"]:
        raise ValueError("Training log needs a reward row per accepted order")
    actions = record["actions"]
    progress = 0
    for episode in record["episodes"]:
        end = progress + episode["decisions"]
        outcome = episode["outcome"]
        potential = None
        for index in range(progress, end):
            terminal = outcome is not None and index + 1 == end
            base = {"win": 1, "loss": -1}.get(outcome, 0) if terminal else 0
            potential = _validate_reward_step(
                settings, steps[index], index + 1, actions[index],
                terminal, base, potential)
        progress = end


def _bounded_number(value, limit):
    return type(value) in (int, float) and -limit <= value <= limit


def _close(actual, expected):
    return isclose(actual, expected, rel_tol=0.0, abs_tol=1e-12)


def _validate_reward_step(settings, row, order, action, terminal, base,
                          previous_potential):
    if (not isinstance(row, dict)
            or type(row.get("accepted_order")) is not int
            or row["accepted_order"] != order
            or type(action) is not int
            or type(row.get("action")) is not int
            or row["action"] != action
            or row.get("terminated") is not terminal
            or row.get("truncated") is not False
            or not _bounded_number(row.get("base_reward"), 1)
            or row["base_reward"] != base
            or "phi_before" not in row or "phi_after" not in row):
        raise ValueError(f"Misaligned reward row at order {order}")
    before, after = row["phi_before"], row["phi_after"]
    if settings.objective_control_weight:
        if (not _bounded_number(before, 1) or not _bounded_number(after, 1)
                or (terminal and after != 0)
                or (previous_potential is not None
                    and not _close(before, previous_potential))):
            raise ValueError(f"Invalid reward potentials at order {order}")
        shaping = settings.shaping_term(before, after)
    else:
        if before is not None or after is not None:
            raise ValueError(f"Unexpected reward potentials at order {order}")
        shaping = 0.0
    if (not _bounded_number(row.get("shaping_reward"), 2)
            or not _close(row["shaping_reward"], shaping)
            or not _bounded_number(row.get("reward"), 3)
            or not _close(row["reward"], base + shaping)):
        raise ValueError(f"Invalid reward arithmetic at order {order}")
    return after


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
