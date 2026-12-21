"""Live benchmark policies and their game-local scripted opening state."""

from dataclasses import asdict
from random import Random

import numpy as np

from battle_agent_rl.scripted import (
    ScriptedGameOpening, ScriptedOpening, ScriptedPlayer,
)

from .decision_actions import pending_flags
from .decision_controller import choose_action


SCRIPTED_LIVE = "scripted-live"
CONTROLLER_IDS = ("random", "hold", SCRIPTED_LIVE)
DEFAULT_SCRIPTED_OPENING = ScriptedOpening(mode="randomized")
MOVEMENT_SEED_FORMAT = (
    "battle-hexes:ppo-curriculum:v2:movement:{game_seed}:{opponent_core_seat}"
)


def validate_controller(policy):
    if not callable(policy) and policy not in CONTROLLER_IDS:
        raise ValueError("Expected random, hold, scripted-live or a callable")


def movement_seed(game_seed, opponent_seat):
    return MOVEMENT_SEED_FORMAT.format(
        game_seed=game_seed, opponent_core_seat=opponent_seat,
    )


def scripted_player_factory(learner_seat, learner_policy, opponent_policy,
                            seed, config, *, opponent_epsilon=0.0):
    """Return fresh scripted players by core seat; other seats use defaults."""
    if (type(opponent_epsilon) not in (int, float)
            or not 0 <= opponent_epsilon <= 1):
        raise ValueError("Opponent epsilon must be between 0 and 1")
    if opponent_epsilon and opponent_policy != SCRIPTED_LIVE:
        raise ValueError("Opponent epsilon requires scripted-live")
    opponent_seat = 1 - learner_seat
    policies = ((learner_seat, learner_policy),
                (opponent_seat, opponent_policy))
    seats = {seat for seat, policy in policies
             if policy == SCRIPTED_LIVE}
    if not seats:
        return None
    if type(seed) is not int:
        raise ValueError("scripted-live requires an integer game seed")
    opening = ScriptedGameOpening(seed)

    def player_for_seat(seat, name):
        if seat in seats:
            epsilon = opponent_epsilon if seat == opponent_seat else 0.0
            return ScriptedPlayer(
                name, opening_sampler=opening.for_seat(seat, config),
                epsilon=epsilon,
                movement_rng=Random(movement_seed(seed, seat)) if epsilon
                else None,
            )
        return None

    return player_for_seat


def scripted_openings(game, seed, config):
    """Snapshot opening assignments before either side moves or reassigns."""
    return [
        {"seat": seat, "seed": seed, **asdict(config),
         "assignments": player.objective_assignments()}
        for seat, player in enumerate(game.players)
        if isinstance(player, ScriptedPlayer)
    ]


def controller_action(binding, pending, policy, rng):
    if callable(policy):
        return policy(binding, frozenset(pending))
    if policy == SCRIPTED_LIVE:
        return _scripted_action(binding, pending)
    if policy == "random" and rng is None:
        raise ValueError("Random orders require a policy RNG")
    return choose_action(binding, pending, policy, rng)


def _scripted_action(binding, pending):
    player = binding.learner
    if not isinstance(player, ScriptedPlayer):
        raise ValueError("scripted-live requires a scripted player at reset")
    slots = np.flatnonzero(pending_flags(binding, pending))
    if not slots.size:
        raise RuntimeError("No pending live unit for a scripted order")
    binding.game.prepare_movement_phase()
    slot = int(slots[0])
    row, column = player.live_destination(binding.learner_slots[slot])
    rows, columns = binding.spec.board_size
    if not (0 <= row < rows and 0 <= column < columns):
        raise ValueError("Scripted destination is off board")
    cell = row * columns + column
    return slot * binding.spec.cells + cell
