"""Scripted CPU policy for ordinary core turns."""

import logging
from collections import Counter
from collections.abc import Callable
from random import Random

from battle_hexes_core.combat.combatresults import CombatResults
from battle_hexes_core.game.board import Board
from battle_hexes_core.game.hex import Hex
from battle_hexes_core.game.movement import MovementCalculator
from battle_hexes_core.game.player import Player, PlayerType
from battle_hexes_core.game.unitmovementplan import UnitMovementPlan
from battle_hexes_core.unit.faction import Faction
from battle_hexes_core.unit.unit import Unit

from .balanced_assignment import balanced_target_indices, exact_target_indices
from .movement_destination import objective_destination, random_destination
from .movement_projection import MovementProjection
from .opening import OpeningSampler
from .overflow_assignment import overflow_redirects

Coords = tuple[int, int]
ReinforcementAssignmentObserver = Callable[
    [Coords, dict[str, Coords]], None
]
OverflowAssignmentObserver = Callable[[str, Coords, Coords], None]
logger = logging.getLogger(__name__)


class ScriptedPlayer(Player):
    """Advance toward assigned objectives, with optional random orders."""

    def __init__(
        self,
        name: str,
        factions: list[Faction] | None = None,
        board: Board | None = None,
        *,
        opening_sampler: OpeningSampler | None = None,
        epsilon: int | float = 0.0,
        movement_rng: Random | None = None,
    ) -> None:
        if (isinstance(epsilon, bool) or not isinstance(epsilon, (int, float))
                or not 0 <= epsilon <= 1):
            raise ValueError("Epsilon must be between 0 and 1")
        super().__init__(name, PlayerType.CPU, factions or [])
        self._board = board
        self._opening_sampler = opening_sampler
        self._epsilon = epsilon
        self._movement_rng = movement_rng
        self._assignments: dict[str, Coords] = {}
        self.on_reinforcement_assignments: (
            ReinforcementAssignmentObserver | None
        ) = None
        self.on_overflow_assignment: OverflowAssignmentObserver = (
            self._log_overflow_assignment
        )

    def game_started_cb(self, board: Board) -> None:
        self._board = board
        self._initialize_assignments(self._opening_sampler)

    @property
    def epsilon(self) -> int | float:
        return self._epsilon

    def movement_rng_state(self) -> tuple | None:
        """Read the dedicated movement stream without advancing it."""
        if self._movement_rng is not None:
            return self._movement_rng.getstate()
        return None

    def initialize_objective_assignments(self) -> None:
        """Balance assignments deterministically on a restored legacy board."""
        self._initialize_assignments(None)

    def _initialize_assignments(self, sample: OpeningSampler | None) -> None:
        objectives = self._objective_hexes()
        if not objectives:
            self._assignments = {}
            return

        targets = list(objectives)
        units = self._mobile_units()
        fixed = Counter(self._fixed_assignments(objectives).values())
        fixed_counts = tuple(fixed[target] for target in targets)
        distances = [
            [Board.hex_distance(start, hex_) for hex_ in objectives.values()]
            for _, start in units
        ]
        if sample is None:
            indices = balanced_target_indices(distances, fixed_counts)
        else:
            indices = exact_target_indices(
                distances, sample(len(units), len(targets), fixed_counts),
            )
        self._assignments = {
            _unit_id(unit): targets[index]
            for (unit, _), index in zip(units, indices, strict=True)
        }

    def objective_assignments(self) -> dict[str, Coords]:
        """Return the targets of living, deployed units for persistence."""
        mobile = {
            unit_id: self._assignments[unit_id]
            for unit, _ in self._mobile_units()
            if (unit_id := _unit_id(unit)) in self._assignments
        }
        return {**mobile, **self._fixed_assignments(self._objective_hexes())}

    def objective_assignment_counts(self) -> dict[Coords, int]:
        """Count living assignments in objective order, including zeros."""
        counts = Counter(self.objective_assignments().values())
        return {target: counts[target] for target in self._objective_hexes()}

    def restore_objective_assignments(
        self, assignments: dict[str, Coords],
    ) -> None:
        # Old saves may contain unreachable fixed-unit targets. Their valid
        # hold assignments are derived from the board, not restored targets.
        self._assignments = {
            unit_id: assignments[unit_id]
            for unit, _ in self._mobile_units()
            if (unit_id := _unit_id(unit)) in assignments
        }

    def reinforcements_arrived_cb(
        self, units: tuple[Unit, ...], coords: Coords,
    ) -> None:
        board = self._board
        if board is None or not (objectives := self._objective_hexes()):
            return
        entry = board.get_hex(*coords)
        assert entry is not None  # the group has been placed by core
        distances = {
            target: Board.hex_distance(entry, hex_)
            for target, hex_ in objectives.items()
        }
        counts = Counter(self.objective_assignments().values())
        assigned = {}
        for unit in sorted(units, key=_unit_id):
            unit_id = _unit_id(unit)
            if unit.move == 0:
                if coords in objectives:
                    assigned[unit_id] = coords
                continue
            if unit_id in self._assignments:
                continue
            target = min(
                objectives, key=lambda c: (counts[c], distances[c], c),
            )
            self._assignments[unit_id] = target
            assigned[unit_id] = target
            counts[target] += 1

        if assigned and self.on_reinforcement_assignments is not None:
            self.on_reinforcement_assignments(coords, assigned)

    def prepare_movement_cb(self) -> None:
        if self._board is None:
            return
        for unit_id, old, new in overflow_redirects(
            self._board, self, self._objective_hexes(),
            self._deployed_units(), self.objective_assignments(),
        ):
            self._assignments[unit_id] = new
            self.on_overflow_assignment(unit_id, old, new)

    def _log_overflow_assignment(
        self, unit_id: str, old: Coords, new: Coords,
    ) -> None:
        logger.info(
            "Scripted overflow reassignment: player=%s unit=%s from=%s to=%s",
            self.name, unit_id, old, new,
        )

    def movement(self) -> list[UnitMovementPlan]:
        board = self._board
        if board is None:
            return []
        objectives = self._objective_hexes()
        if not objectives and self._epsilon == 0:
            return []

        projection = MovementProjection(board)
        movement = MovementCalculator(projection.board)
        plans = []
        for unit, start in self._mobile_units():
            target = objectives.get(self._assignments.get(_unit_id(unit)))
            destination = self._destination(movement, unit, start, target)
            if destination == start:
                continue
            path = movement.shortest_path(unit, start, destination)
            if path:
                plan = UnitMovementPlan(unit, path)
                projection.accept(plan)
                plans.append(plan)
        return plans

    def live_destination(self, unit: Unit) -> Coords:
        """Choose on the actual board after core has prepared this phase."""
        board = self._board
        coords = unit.get_coords()
        if (board is None or coords is None or not self.owns(unit)
                or unit not in board.get_units()):
            raise ValueError("Expected a deployed friendly unit")
        if unit.move == 0:
            return coords
        target_coords = self._assignments.get(_unit_id(unit))
        target = self._objective_hexes().get(target_coords)
        start = board.get_hex(*coords)
        destination = self._destination(
            MovementCalculator(board), unit, start, target,
        )
        return destination.row, destination.column

    def _destination(
        self, movement: MovementCalculator, unit: Unit, start: Hex,
        target: Hex | None,
    ) -> Hex:
        if self._epsilon > 0:
            if self._movement_rng is None:
                self._movement_rng = Random()
            rng = self._movement_rng
            if self._epsilon == 1 or rng.random() < self._epsilon:
                return random_destination(movement, unit, start, rng)
        if target is None:
            return start
        return objective_destination(movement, unit, start, target)

    def _mobile_units(self) -> list[tuple[Unit, Hex]]:
        return [(unit, start) for unit, start in self._deployed_units()
                if unit.move > 0]

    def _fixed_assignments(
        self, objectives: dict[Coords, Hex],
    ) -> dict[str, Coords]:
        return {
            _unit_id(unit): coords
            for unit, start in self._deployed_units()
            if unit.move == 0
            and (coords := (start.row, start.column)) in objectives
        }

    def _deployed_units(self) -> list[tuple[Unit, Hex]]:
        board = self._board
        if board is None:
            return []
        return [
            (unit, start)
            for unit in sorted(board.get_units_for_player(self), key=_unit_id)
            if (coords := unit.get_coords()) is not None
            and (start := board.get_hex(*coords)) is not None
        ]

    def _objective_hexes(self) -> dict[Coords, Hex]:
        board = self._board
        if board is None:
            return {}
        coords_set = {obj.coords for obj in board.get_objectives()}
        return {
            coords: hex_
            for coords in sorted(coords_set)
            if (hex_ := board.get_hex(*coords)) is not None
        }

    def combat_results(self, combat_results: CombatResults) -> None:
        pass


def _unit_id(unit: Unit) -> str:
    return str(unit.get_id())
