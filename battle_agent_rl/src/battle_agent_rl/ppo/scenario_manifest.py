"""Lossless task-interface metadata, distinct from gameplay provenance."""

from dataclasses import asdict
import hashlib
import json

import numpy as np
from gymnasium import spaces

from .episode_schedule import (
    CurriculumReset, OpponentCurriculum, OpponentSchedule,
)


POLICY_KWARGS = {"net_arch": {"pi": [64, 64], "vf": [64, 64]}}
REWARD = {"win": 1, "loss": -1, "draw": 0, "cutoff": 0,
          "perspective": "learner", "timing": "once at core completion"}


def space_record(space):
    """Record exact dtypes/bounds, not abbreviated Box reprs."""
    if isinstance(space, spaces.Dict):
        return {key: space_record(value)
                for key, value in space.spaces.items()}
    record = {"type": type(space).__name__, "shape": list(space.shape),
              "dtype": str(space.dtype)}
    if isinstance(space, spaces.Box):
        for name in ("low", "high"):
            values = getattr(space, name)
            record[name] = (values.flat[0].item() if values.size and
                            np.all(values == values.flat[0]) else
                            values.tolist())
    elif isinstance(space, spaces.Discrete):
        record.update(n=int(space.n), start=int(space.start))
    elif not isinstance(space, spaces.MultiBinary):
        raise ValueError("Unsupported policy space")
    return record


def interface_record(task):
    binding = task.create_game(None)  # Raw core configuration, no transitions.
    players = binding.game.players
    return {
        "contract": task.contract, "scenario_id": task.scenario_id,
        "scenario_version": task.scenario_version,
        "decision_spec": json.loads(json.dumps(asdict(task.spec))),
        "learner_seat": task.learner_seat,
        "core_player_order": [p.name for p in players],
        "scoring_seat": (players.index(binding.scoring_player)
                         if binding.scoring_player is not None else None),
        "slot_ids": list(task.spec.slot_ids),
        "turn_limit": task.spec.turn_limit,
        "observation_space": space_record(task.observation_space()),
        "action_space": space_record(task.action_space()),
        "reward": dict(REWARD),
    }


def provenance_record(task):
    snapshot = task.scenario.model_dump(mode="json")
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode())
    return {"scenario_data": snapshot, "sha256": digest.hexdigest()}


def validate_training_opponent(training, learner_seat, *, training_seed,
                               campaign_training_seeds=None):
    opponent = training["opponent_policy"]
    if isinstance(opponent, dict) and opponent.get("version") == 2:
        curriculum = OpponentCurriculum.model_validate(opponent)
        if not OpponentCurriculum.model_fields.keys() <= opponent.keys():
            raise ValueError("Checkpoint needs fully resolved curriculum")
        if type(training_seed) is not int:
            raise ValueError("Checkpoint needs an integer model seed")
        _validate_curriculum_resets(training, curriculum, 1 - learner_seat)
        seeds = training["episode_seeds"]
        if campaign_training_seeds is not None:
            if tuple(seeds) != tuple(campaign_training_seeds[:len(seeds)]):
                raise ValueError("Checkpoint violates the campaign seed plan")
        elif any(seed != training_seed + ordinal
                 for ordinal, seed in enumerate(seeds)):
            raise ValueError(
                "Checkpoint violates the standalone training seed sequence"
            )
    elif isinstance(opponent, dict):
        OpponentSchedule.model_validate(opponent)
    elif opponent not in ("random", "hold"):
        raise ValueError("Incompatible scenario PPO opponent schedule")


def _validate_curriculum_resets(training, curriculum, opponent_seat):
    rows = training.get("episode_resets")
    seeds = training["episode_seeds"]
    steps = training["actual_timesteps"]
    if (not isinstance(rows, list) or not rows or not isinstance(seeds, list)
            or len(rows) != len(seeds)
            or any(type(seed) is not int for seed in seeds)
            or len(set(seeds)) != len(seeds)
            or type(steps) is not int or steps < 1):
        raise ValueError("Invalid checkpoint curriculum reset log")

    previous = -1
    for row, seed in zip(rows, seeds, strict=True):
        record = CurriculumReset.model_validate(row)
        progress = record.accepted_orders_at_reset
        expected = curriculum.reset_record(seed, opponent_seat, progress)
        if (not previous < progress <= steps
                or (previous == -1 and progress != 0)
                or record != expected):
            raise ValueError("Checkpoint reset disagrees with curriculum")
        previous = progress
