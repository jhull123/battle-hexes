"""Select scripted redirects from phase-start occupancy and assignments."""

from collections import Counter
from collections.abc import Iterator

from battle_hexes_core.game.board import Board
from battle_hexes_core.game.hex import Hex
from battle_hexes_core.game.player import Player
from battle_hexes_core.unit.unit import Unit

Coords = tuple[int, int]


def overflow_redirects(
    board: Board,
    player: Player,
    objectives: dict[Coords, Hex],
    deployed: list[tuple[Unit, Hex]],
    assignments: dict[str, Coords],
) -> Iterator[tuple[str, Coords, Coords]]:
    """Yield unit, old target, and new target in the supplied unit-ID order."""
    limit = board.stacking_limit
    if limit is None or len(objectives) < 2:
        return
    held = _held_stacks(board, player, objectives)
    full = {coords for coords, count in held.items() if count >= limit}
    alternatives = {
        coords: hex_ for coords, hex_ in objectives.items()
        if coords not in held
    }
    if not full or not alternatives:
        return

    assigned = [
        (unit_id, start, assignments[unit_id])
        for unit, start in deployed
        if (unit_id := str(unit.get_id())) in assignments
    ]
    counts = Counter(target for _, _, target in assigned)
    for unit_id, start, old in assigned:
        if old not in full or old == (start.row, start.column):
            continue
        new = min(alternatives, key=lambda coords: (
            counts[coords], Board.hex_distance(start, alternatives[coords]),
            coords,
        ))
        counts[old] -= 1
        counts[new] += 1
        yield unit_id, old, new


def _held_stacks(
    board: Board, player: Player, objectives: dict[Coords, Hex],
) -> dict[Coords, int]:
    held = {}
    for coords in objectives:
        occupants = board.get_units_at(*coords)
        if occupants and all(player.owns(unit) for unit in occupants):
            held[coords] = len(occupants)
    return held
