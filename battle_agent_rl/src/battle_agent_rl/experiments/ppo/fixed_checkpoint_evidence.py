"""Validate fixed-checkpoint evaluation metadata and complete game matrices."""

import json
from typing import Literal

from pydantic import TypeAdapter
from typing_extensions import TypedDict

from battle_hexes_core.combat.combat_event import CombatEvent
from battle_hexes_core.defensivefire.defensive_fire_event import (
    DefensiveFireEvent,
)
from battle_hexes_core.game.reinforcement import ReinforcementArrivalEvent
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE
from battle_agent_rl.ppo.scenario_task import SCENARIO_PLAYER_NAMES

from .config import PPO
from .metrics import (
    matrix, opening_mismatches, summarize_games, verify_objective_samples,
)
from .validation_evidence import verify_game_identity


class _OpeningOrder(TypedDict):
    role: Literal["opponent"]
    turn_number: int
    action: int
    unit_id: str
    path: tuple[tuple[int, int], ...]


class _OpeningEvents(TypedDict):
    orders: list[_OpeningOrder]
    defensive_fire: list[DefensiveFireEvent]
    combats: list[CombatEvent]
    reinforcements: list[ReinforcementArrivalEvent]


_OPENING_EVENTS = TypeAdapter(_OpeningEvents)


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
        _verify_outcome(run, game)
        verify_objective_samples(
            game, len(run.task.spec.objective_coords),
            horizon=run.task.spec.turn_limit,
        )
        if run.config.learner_seat == 1:
            _verify_first_seat_opening(run, game.get("opening"), seed)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Step {step}, seed {seed}: {error}") from error


def _verify_outcome(run, game):
    evaluated = run.config.learner_seat
    seats = game.get("seats")
    if (type(game["evaluated_seat"]) is not int
            or not isinstance(seats, list)
            or len(seats) != len(SCENARIO_PLAYER_NAMES)):
        raise ValueError("Invalid campaign player identities")
    for seat, name in enumerate(SCENARIO_PLAYER_NAMES):
        factions = [f.name for f in run.task.scenario.factions
                    if f.player == name]
        player = seats[seat]
        if (not isinstance(player, dict)
                or type(player.get("seat")) is not int
                or player["seat"] != seat or player.get("player") != name
                or player.get("factions") != factions
                or player.get("policy") !=
                (PPO if seat == evaluated else SCRIPTED_LIVE)):
            raise ValueError(
                f"Invalid campaign player identity at seat {seat}"
            )

    outcomes = {
        None: "draw",
        SCENARIO_PLAYER_NAMES[evaluated]: "win",
        SCENARIO_PLAYER_NAMES[1 - evaluated]: "loss",
    }
    winner = game["winner"]
    if winner is not None and (
        not isinstance(winner, str) or winner not in outcomes
    ):
        raise ValueError("Invalid core winner identity")
    if game["outcome"] != outcomes[winner]:
        raise ValueError("Recorded outcome disagrees with core winner")


def _verify_first_seat_opening(run, opening, seed):
    first = opening.get("first_seat") if isinstance(opening, dict) else None
    if not isinstance(first, dict):
        raise ValueError("Missing or invalid first-seat opening")
    try:
        # The campaign serializes core event dataclasses (including tuples)
        # as JSON. Validate that representation on both paths.
        _OPENING_EVENTS.validate_json(json.dumps(first, allow_nan=False),
                                      strict=True)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"Invalid first-seat opening events: {error}"
        ) from error
    scripted = first.get("scripted_opening")
    settings = run.config.opponent_schedule.scripted_opening.model_dump()
    if (not isinstance(scripted, dict)
            or opening.get("scripted_assignments") != [scripted]
            or type(scripted.get("seat")) is not int or scripted["seat"] != 0
            or type(scripted.get("seed")) is not int
            or scripted["seed"] != seed
            or type(scripted.get("balanced_probability")) not in (int, float)
            or any(scripted.get(key) != value
                   for key, value in settings.items())):
        raise ValueError("Invalid first-seat scripted opening settings")
    assignments = scripted.get("assignments")
    objectives = run.task.spec.objective_coords
    if not isinstance(assignments, dict) or any(
        unit not in run.task.spec.opponent_ids
        or not isinstance(coords, (list, tuple))
        or any(type(coord) is not int for coord in coords)
        or tuple(coords) not in objectives
        for unit, coords in assignments.items()
    ):
        raise ValueError("Invalid first-seat opening assignments")
