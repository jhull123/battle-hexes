"""Destination heuristic for projected batch and live scripted orders."""

from battle_hexes_core.game.board import Board
from battle_hexes_core.game.hex import Hex
from battle_hexes_core.game.movement import MovementCalculator
from battle_hexes_core.unit.unit import Unit


def objective_destination(
    movement: MovementCalculator, unit: Unit, start: Hex, target: Hex,
) -> Hex:
    if start == target:
        return start
    costs = movement.get_reachable_hex_costs(
        unit, start, unit.current_turn_movement_points_remaining,
    )
    destination = min(costs, key=lambda hex_: (
        Board.hex_distance(target, hex_), costs[hex_], hex_.row, hex_.column,
    ))
    # Prefer an accessible neighbor of a blocked target, but never shuffle
    # between equally distant hexes.
    start_distance = Board.hex_distance(target, start)
    if Board.hex_distance(target, destination) < start_distance:
        return destination
    return start


def objective_path(
    board: Board, unit: Unit, start: Hex, target: Hex,
) -> list[Hex]:
    movement = MovementCalculator(board)
    destination = objective_destination(movement, unit, start, target)
    if destination == start:
        return []
    return movement.shortest_path(unit, start, destination)
