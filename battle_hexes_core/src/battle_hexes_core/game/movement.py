import heapq
from collections.abc import Callable, Iterable
from functools import partial
from itertools import count
from typing import List, Protocol, Set, TypeVar

from battle_hexes_core.game.hex import Hex
from battle_hexes_core.unit.unit import Unit


class MovementBoard(Protocol):
    def get_neighboring_hexes(self, hex: Hex) -> list[Hex]: ...

    def enemy_adjacent(self, unit: Unit, hex: Hex) -> bool: ...

    def can_unit_enter_hex(
            self, unit: Unit, row: int, column: int,
    ) -> bool: ...


def can_occupy(
        unit: Unit, occupants: Iterable[Unit], stacking_limit: int | None,
        *, entering: int = 1,
) -> bool:
    """Check hostility and capacity for a unit or friendly group."""
    count_occupants = 0
    for occupant in occupants:
        if not occupant.is_friendly(unit):
            return False
        count_occupants += 1
    return (stacking_limit is None
            or count_occupants + entering <= stacking_limit)


def entry_cost(tile: Hex) -> int:
    """The core movement cost is paid on entering the destination terrain."""
    return 1 if tile.terrain is None else tile.terrain.move_cost


Node = TypeVar("Node")


def reachable_costs(
        origins: Iterable[Node], budget: int,
        edges: Callable[[Node], Iterable[tuple[Node, int]]],
) -> dict[Node, int]:
    """Find minimum costs from any phase origin over legal movement edges."""
    min_cost = dict.fromkeys(origins, 0)
    queue_counter = count()
    queue = [(0, next(queue_counter), origin) for origin in min_cost]
    while queue:
        current_cost, _, origin = heapq.heappop(queue)
        if current_cost > min_cost[origin] or current_cost >= budget:
            continue
        for neighbor, step_cost in edges(origin):
            new_cost = current_cost + step_cost
            if new_cost > budget:
                continue
            prior_cost = min_cost.get(neighbor)
            if prior_cost is None or new_cost < prior_cost:
                min_cost[neighbor] = new_cost
                heapq.heappush(
                    queue, (new_cost, next(queue_counter), neighbor))
    return min_cost


class MovementCalculator:
    def __init__(self, board: MovementBoard):
        self.board = board

    def move_cost(self, unit: Unit, from_hex: Hex, to_hex: Hex) -> int:
        """Return movement cost for entering ``to_hex`` from ``from_hex``."""
        del unit, from_hex
        return entry_cost(to_hex)

    def can_step(
            self, unit: Unit, origin: Hex, target: Hex,
            *, move_points: int | None = None,
    ) -> bool:
        """Check an adjacent step before moving the unit or resolving fire."""
        if move_points is None:
            move_points = unit.current_turn_movement_points_remaining
        return (
            target in self.board.get_neighboring_hexes(origin)
            and not self.board.enemy_adjacent(unit, origin)
            and self.board.can_unit_enter_hex(unit, target.row, target.column)
            and self.move_cost(unit, origin, target)
            <= move_points
        )

    def get_reachable_hexes(
            self, unit: Unit, start: Hex, move_points: int = None
    ) -> Set[Hex]:
        """Get all hexes reachable by the unit from the start hex."""
        costs = self.get_reachable_hex_costs(unit, start, move_points)
        # Insert in discovery order as before; some callers sample the set.
        return set(costs.keys())

    def get_reachable_hex_costs(
            self, unit: Unit, start: Hex, move_points: int | None = None
    ) -> dict[Hex, int]:
        """Get the minimum legal movement cost to each reachable hex."""
        if move_points is None:
            move_points = unit.get_move()
        return reachable_costs((start,), move_points,
                               partial(self.legal_edges, unit))

    def legal_edges(self, unit: Unit, origin: Hex):
        """Yield legal adjacent entries and their costs before budgeting."""
        if not self.board.enemy_adjacent(unit, origin):
            for neighbor in self.board.get_neighboring_hexes(origin):
                if self.board.can_unit_enter_hex(
                        unit, neighbor.row, neighbor.column):
                    yield neighbor, self.move_cost(unit, origin, neighbor)

    def shortest_path(
            self, unit: Unit, start: Hex, end: Hex
    ) -> List[Hex]:
        """Find the shortest path from start to end hex for the unit."""
        move_points = unit.get_move()
        reachable_hexes = self.get_reachable_hexes(unit, start, move_points)

        if end not in reachable_hexes:
            return []

        min_cost_by_coord: dict[tuple[int, int], float] = {
            (start.row, start.column): 0,
        }
        predecessor_by_coord: dict[tuple[int, int], tuple[int, int] | None] = {
            (start.row, start.column): None,
        }
        hex_by_coord: dict[tuple[int, int], Hex] = {
            (start.row, start.column): start,
        }
        queue_counter = count()
        queue: list[tuple[float, int, Hex]] = [(0, next(queue_counter), start)]

        while queue:
            current_cost, _, current_hex = heapq.heappop(queue)
            current_coord = (current_hex.row, current_hex.column)
            if current_cost > min_cost_by_coord[current_coord]:
                continue

            if current_hex == end:
                return self._build_path(
                    end,
                    predecessor_by_coord,
                    hex_by_coord,
                )

            if self.board.enemy_adjacent(unit, current_hex):
                # Cannot continue moving once adjacent to an enemy unit
                continue

            for neighbor in self.board.get_neighboring_hexes(current_hex):
                if neighbor not in reachable_hexes:
                    continue

                if not self.board.can_unit_enter_hex(
                    unit,
                    neighbor.row,
                    neighbor.column,
                ):
                    continue

                step_cost = self.move_cost(unit, current_hex, neighbor)
                new_cost = current_cost + step_cost
                if new_cost > move_points:
                    continue

                coord = (neighbor.row, neighbor.column)
                prior_cost = min_cost_by_coord.get(coord, float("inf"))
                if new_cost < prior_cost:
                    min_cost_by_coord[coord] = new_cost
                    predecessor_by_coord[coord] = current_coord
                    hex_by_coord[coord] = neighbor
                    heapq.heappush(
                        queue,
                        (new_cost, next(queue_counter), neighbor),
                    )

        return []

    def _build_path(
            self,
            end: Hex,
            predecessor_by_coord: dict[
                tuple[int, int],
                tuple[int, int] | None,
            ],
            hex_by_coord: dict[tuple[int, int], Hex],
    ) -> List[Hex]:
        coord = (end.row, end.column)
        path: list[Hex] = []
        while coord is not None:
            path.append(hex_by_coord[coord])
            coord = predecessor_by_coord[coord]

        path.reverse()
        return path
