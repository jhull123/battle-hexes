"""Destination choices for projected batch and live scripted orders."""

from random import Random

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


def random_destination(
    movement: MovementCalculator, unit: Unit, start: Hex, rng: Random,
) -> Hex:
    reachable = movement.get_reachable_hex_costs(
        unit, start, unit.current_turn_movement_points_remaining,
    )
    candidates = sorted(reachable, key=lambda hex_: (hex_.row, hex_.column))
    return candidates[rng.randrange(len(candidates))]
