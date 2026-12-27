"""Read physical objective occupancy independently of scoring rules."""

from dataclasses import dataclass

from battle_hexes_core.game.game import Game
from battle_hexes_core.game.objective import Objective


@dataclass(frozen=True)
class ObjectiveState:
    """One objective and a snapshot of its on-board occupants."""

    objective: Objective
    occupying_unit_ids: tuple[str, ...]
    occupying_seats: tuple[int, ...]


def live_objective_state(game: Game) -> tuple[ObjectiveState, ...]:
    """Return one row per board objective in board order, including duplicates.

    Seats are zero-based in core player order, using core's unit ownership.
    Empty objectives have no unit IDs; an occupant without a matching player
    still appears by ID. No scores, victory rules or turn state are updated.
    """
    board = game.get_board()
    players = game.get_players()
    states = []
    for objective in board.get_objectives():
        units = board.get_units_at(*objective.coords)
        states.append(ObjectiveState(
            objective,
            tuple(unit.get_id() for unit in units),
            tuple(seat for seat, player in enumerate(players)
                  if any(player.owns(unit) for unit in units)),
        ))
    return tuple(states)
