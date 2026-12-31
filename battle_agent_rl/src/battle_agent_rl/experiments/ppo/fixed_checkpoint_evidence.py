"""Validate fixed-checkpoint evaluation metadata and complete game matrices."""

import json

from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE

from .config import PPO
from .metrics import (
    matrix, opening_mismatches, summarize_games, verify_objective_samples,
)
from .validation_evidence import verify_game_identity


def evaluation_metadata(run, training_sha256, candidates):
    return {
        "format_version": 1,
        "plan_sha256": run.plan_sha256,
        "training_sha256": training_sha256,
        "scenario_id": run.config.scenario_id,
        "scenario_sha256": run.config.scenario_sha256,
        "evaluated_seat": run.config.learner_seat,
        "evaluated_policy": PPO,
        "cycle_limit": run.task.spec.turn_limit,
        "opponent_policy": SCRIPTED_LIVE,
        "epsilon": 0.0,
        "scripted_opening": (
            run.config.opponent_schedule.scripted_opening.model_dump()
        ),
        "seeds": list(run.config.held_out_seeds),
        "checkpoints": candidates,
    }


def verify_runtime(runtime):
    """Require evaluation provenance independently of the training runtime."""
    if (not isinstance(runtime, dict)
            or not isinstance(runtime.get("git_commit"), str)
            or not runtime["git_commit"]
            or type(runtime.get("git_dirty")) is not bool
            or not isinstance(runtime.get("versions"), dict)
            or not runtime["versions"]):
        raise ValueError("Missing or invalid evaluation runtime provenance")


def summarize_fixed_games(run, candidates, games):
    by_step = {candidate["steps"]: candidate for candidate in candidates}
    for game in games:
        _verify_game(run, by_step, game)
    seeds = run.config.held_out_seeds
    indexed, missing = matrix(
        games, seeds, (SCRIPTED_LIVE,), by_step, policy_key="step",
    )
    if missing:
        seed, _, step = missing[0]
        raise ValueError(f"Step {step}, seed {seed}: missing game")
    mismatches = opening_mismatches(
        indexed, seeds, (SCRIPTED_LIVE,), by_step, run.config.learner_seat,
    )
    if mismatches:
        seed = mismatches[0]["seed"]
        raise ValueError(f"Seed {seed}: first-seat openings differ across "
                         f"steps {list(by_step)}")
    summaries = [
        {
            "step": step,
            **summarize_games(
                [indexed[seed, SCRIPTED_LIVE, step] for seed in seeds],
                len(seeds),
            ),
        }
        for step in by_step
    ]
    # Compare and return the same JSON-compatible score pairs on both paths.
    return json.loads(json.dumps(summaries))


def _verify_game(run, candidates, game):
    step, seed = game.get("step"), game.get("seed")
    try:
        if type(step) is not int or step not in candidates:
            raise ValueError("Unexpected checkpoint step")
        identity = candidates[step]
        if (game.get("artifact") != identity
                or game.get("model_seed") != run.config.model_seed
                or game.get("policy_id") != PPO
                or game.get("evaluated_policy") != PPO):
            raise ValueError("Game differs from its checkpoint identity")
        verify_game_identity(run, game, identity, "fixed-checkpoint")
        verify_objective_samples(
            game, len(run.task.spec.objective_coords),
            horizon=run.task.spec.turn_limit,
        )
        if run.config.learner_seat == 1:
            _verify_first_seat_opening(run, game.get("opening"), seed)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Step {step}, seed {seed}: {error}") from error


def _verify_first_seat_opening(run, opening, seed):
    first = opening.get("first_seat") if isinstance(opening, dict) else None
    if not isinstance(first, dict):
        raise ValueError("Missing or invalid first-seat opening")
    for key in ("orders", "defensive_fire", "combats", "reinforcements"):
        events = first.get(key)
        if not isinstance(events, list) or any(
            not isinstance(event, dict) for event in events
        ):
            raise ValueError(f"Invalid first-seat opening {key}")
    scripted = first.get("scripted_opening")
    settings = run.config.opponent_schedule.scripted_opening.model_dump()
    if (not isinstance(scripted, dict)
            or opening.get("scripted_assignments") != [scripted]
            or type(scripted.get("seat")) is not int or scripted["seat"] != 0
            or type(scripted.get("seed")) is not int
            or scripted["seed"] != seed
            or any(scripted.get(key) != value
                   for key, value in settings.items())):
        raise ValueError("Invalid first-seat scripted opening settings")
    assignments = scripted.get("assignments")
    objectives = run.task.spec.objective_coords
    if not isinstance(assignments, dict) or any(
        not isinstance(coords, (list, tuple))
        or any(type(coord) is not int for coord in coords)
        or tuple(coords) not in objectives for coords in assignments.values()
    ):
        raise ValueError("Invalid first-seat opening assignments")
