"""Projected occupancy and shared core reachability for security scores."""

from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass

from battle_hexes_core.game.hex import Hex
from battle_hexes_core.game.movement import (
    MovementCalculator, can_occupy, entry_cost, reachable_costs,
)
from battle_hexes_core.unit.unit import Unit


@dataclass(frozen=True)
class UnitOrigin:
    unit: Unit
    tile: Hex
    arrival_round: int | None = None


class _MovementView:
    """Core movement queries for one mover against stationary blockers."""

    def __init__(self, projection, occupancy, unit, cleared=()):
        self._projection = projection
        self._blocked = set()
        self._pinned = set()
        self._edges = {}
        stacking_limit = projection.board.stacking_limit
        for tile, stack in occupancy.items():
            occupants = tuple(u for u in stack if u is not unit
                              and u not in cleared)
            if not can_occupy(unit, occupants, stacking_limit):
                self._blocked.add(id(tile))
            if any(not u.is_friendly(unit) for u in occupants):
                self._pinned.update(map(id, self.get_neighboring_hexes(tile)))

    def get_neighboring_hexes(self, hex):
        return self._projection.neighbors(hex)

    def enemy_adjacent(self, unit, hex):
        return id(hex) in self._pinned

    def can_unit_enter_hex(self, unit, row, column):
        tile = self._projection.board.get_hex(row, column)
        return tile is not None and self.allows_holding(id(tile))

    def allows_holding(self, key):
        return key not in self._blocked

    def costs(self, endpoints, budget):
        return reachable_costs(endpoints, budget, self._legal_edges)

    def _legal_edges(self, key):
        if key in self._pinned:
            return ()
        if key not in self._edges:
            self._edges[key] = tuple(
                edge for edge in self._projection.terrain_edges(key)
                if edge[0] not in self._blocked)
        return self._edges[key]


class SecurityProjection:
    """Evaluation-local snapshot of live units and conditional arrivals."""

    def __init__(self, game, available_unit_ids):
        self.board = game.board
        self.current_round = game.turn_number
        self.turn_limit = game.turn_limit
        self._available_unit_ids = frozenset(available_unit_ids)
        self._current_player = game.current_player
        self._second_player = game.players[1]
        self._neighbors = {}
        self._terrain_edges = {}
        self._follow_up_views = {}
        self._tiles_by_id = {id(tile): tile for tile in self.board.hexes}
        live_units = [
            UnitOrigin(unit, self.board.get_hex(*unit.get_coords()))
            for unit in self.board.get_units()
        ]
        live = defaultdict(tuple)
        for origin in live_units:
            live[origin.tile] += (origin.unit,)
        self.live = dict(live)
        arrivals, self._rounds, self._occupancies = self._project_arrivals(
            game.reinforcements_deployer.groups)
        self.origins = (*live_units, *arrivals)

    def _project_arrivals(self, groups):
        pending = sorted(
            ((max(group.arrival_turn, self.current_round + 1), group)
             for group in groups if not group.entered),
            key=lambda entry: entry[0],
        )
        arrivals = []
        rounds, occupancies = [self.current_round], [self.live]
        for arrival_round, group in pending:
            if arrival_round > self.turn_limit:
                break
            tile = self.board.get_hex(*group.coords)
            stack = occupancies[-1].get(tile, ())
            if tile is None or not can_occupy(
                    group.units[0], stack, self.board.stacking_limit,
                    entering=len(group.units)):
                continue
            if arrival_round != rounds[-1]:
                rounds.append(arrival_round)
                occupancies.append(occupancies[-1].copy())
            occupancies[-1][tile] = (*stack, *group.units)
            arrivals.extend(UnitOrigin(unit, tile, arrival_round)
                            for unit in group.units)
        return arrivals, rounds, occupancies

    def neighbors(self, tile):
        key = id(tile)
        if key not in self._neighbors:
            self._neighbors[key] = self.board.get_neighboring_hexes(tile)
        return self._neighbors[key]

    def terrain_edges(self, key):
        """Share the fixed map's weighted edges across movement projections."""
        if key not in self._terrain_edges:
            self._terrain_edges[key] = tuple(
                (id(tile), entry_cost(tile))
                for tile in self.neighbors(self._tiles_by_id[key]))
        return self._terrain_edges[key]

    def reachable_phases(self, origin):
        """Yield phase costs by tile identity from all carried origins."""
        unit = origin.unit
        turn = self._first_round(origin)
        endpoints = (id(origin.tile),)
        live_origin = endpoints[0] if origin.arrival_round is None else None
        last_snapshot = None
        normal_move = unit.get_move()
        while turn <= self.turn_limit and endpoints:
            snapshot = bisect_right(self._rounds, turn) - 1
            if snapshot != last_snapshot:
                view = _MovementView(self, self._occupancies[snapshot], unit)
                # Arrival eligibility already accounts for live units that
                # stay put. Only hypothetical positions can be displaced.
                endpoints = [key for key in endpoints
                             if key == live_origin or view.allows_holding(key)]
                last_snapshot = snapshot
            budget = self._budget(unit, turn)
            costs = view.costs(endpoints, budget)
            yield turn, costs
            if budget == normal_move and len(costs) == len(endpoints):
                # With fixed occupancy, the same zero-cost endpoints in
                # later phases only get a worse time discount.
                if snapshot + 1 == len(self._rounds):
                    break
                turn = self._rounds[snapshot + 1]
            else:
                turn += 1
            endpoints = costs

    def _first_round(self, origin):
        if origin.arrival_round is not None:
            return origin.arrival_round
        if (self._current_player is self._second_player
                and origin.unit.player is not self._second_player):
            return self.current_round + 1
        return self.current_round

    def _budget(self, unit, turn):
        if turn == self.current_round and unit.player is self._current_player:
            if unit.id not in self._available_unit_ids:
                return 0
            return unit.current_turn_movement_points_remaining
        return unit.get_move()

    def can_follow_up(self, unit, turn, contact, target, garrison):
        """Check next own phase: later arrivals can only add obstructions."""
        if turn >= self.turn_limit:
            return False
        snapshot = bisect_right(self._rounds, turn + 1) - 1
        key = (unit, snapshot, garrison)
        if key not in self._follow_up_views:
            self._follow_up_views[key] = _MovementView(
                self, self._occupancies[snapshot], unit, cleared=garrison)
        view = self._follow_up_views[key]
        if (unit.get_coords() != (contact.row, contact.column)
                and not view.allows_holding(id(contact))):
            return False
        return MovementCalculator(view).can_step(
            unit, contact, target, move_points=unit.get_move())
