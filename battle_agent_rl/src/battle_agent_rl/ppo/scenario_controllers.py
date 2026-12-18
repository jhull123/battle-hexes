"""Live benchmark policies and their game-local scripted opening state."""

from dataclasses import asdict

import numpy as np

from battle_agent_rl.scripted import (
    ScriptedGameOpening, ScriptedOpening, ScriptedPlayer,
)

from .decision_actions import pending_flags
from .decision_controller import choose_action


SCRIPTED_LIVE = "scripted-live"
CONTROLLER_IDS = ("random", "hold", SCRIPTED_LIVE)
DEFAULT_SCRIPTED_OPENING = ScriptedOpening(mode="randomized")


def validate_controller(policy):
    if not callable(policy) and policy not in CONTROLLER_IDS:
        raise ValueError("Expected random, hold, scripted-live or a callable")


def scripted_player_factory(learner_seat, learner_policy, opponent_policy,
                            seed, config):
    """Return fresh scripted players by core seat; other seats use defaults."""
    policies = ((learner_seat, learner_policy),
                (1 - learner_seat, opponent_policy))
    seats = {seat for seat, policy in policies
             if policy == SCRIPTED_LIVE}
    if not seats:
        return None
    if type(seed) is not int:
        raise ValueError("scripted-live requires an integer game seed")
    opening = ScriptedGameOpening(seed)

    def player_for_seat(seat, name):
        if seat in seats:
            return ScriptedPlayer(
                name, opening_sampler=opening.for_seat(seat, config),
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
