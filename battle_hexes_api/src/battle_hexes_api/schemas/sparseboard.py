"""Schemas describing sparse board representations."""

from typing import List, Optional, TYPE_CHECKING

from battle_hexes_core.game.movement import MovementCalculator
from battle_hexes_core.game.unitmovementplan import UnitMovementPlan

from pydantic import Field

from .api_model import ApiBaseModel

from .combat import CombatResultSchema
from .game_status import GameStatus
from .game_log import GameLogRecordModel, game_log_from_game

from .unit import SparseUnit

if TYPE_CHECKING:  # pragma: no cover - imported for type checking only
    from battle_hexes_core.game.board import Board


class SparseBoard(ApiBaseModel):
    """A lightweight representation of the game board used by the API."""

    units: List[SparseUnit] = Field(default_factory=list)
    game_version: Optional[int] = Field(
        default=None, exclude_if=lambda value: value is None
    )
    last_combat_results: Optional[List[CombatResultSchema]] = None
    scores: Optional[dict[str, int]] = None
    game_status: Optional[GameStatus] = None
    turn_limit: Optional[int] = None
    turn_number: int = 1
    active_player: Optional[str] = None
    current_phase: Optional[str] = None
    pending_combats: List[dict[str, List[str]]] = Field(default_factory=list)
    game_log: List[GameLogRecordModel] = Field(default_factory=list)

    def add_unit(self, unit: SparseUnit) -> None:
        self.units.append(unit)

    def get_units(self) -> List[SparseUnit]:
        return self.units

    @classmethod
    def from_game(
        cls,
        game,
        include_scores: bool = False,
        combat_results=None,
        game_status=None,
        game_version: int | None = None,
    ) -> "SparseBoard":
        """Create a sparse board from a game with computed status."""

        sparse_board = cls.from_board(game.get_board())
        if not isinstance(sparse_board, cls):
            sparse_board = cls()
        status = game_status
        if status is None:
            status = game.get_game_status()
        sparse_board.game_status = GameStatus.from_core(status)
        sparse_board.game_version = game_version
        turn_limit = getattr(game, "turn_limit", None)
        turn_number = getattr(game, "turn_number", 1)
        sparse_board.turn_limit = (
            turn_limit if isinstance(turn_limit, int) else None
        )
        sparse_board.turn_number = (
            turn_number if isinstance(turn_number, int) else 1
        )
        current_player = (
            game.get_current_player()
            if hasattr(game, "get_current_player")
            else None
        )
        player_name = getattr(current_player, "name", None)
        sparse_board.active_player = (
            player_name if isinstance(player_name, str) else None
        )
        phase = getattr(game, "current_phase", None)
        sparse_board.current_phase = phase if isinstance(phase, str) else None
        combats = getattr(game, "pending_combats", None)
        sparse_board.pending_combats = (
            combats if isinstance(combats, list) else []
        )
        if hasattr(game, "reinforcements_deployer"):
            sparse_board.game_log = game_log_from_game(game)
        if include_scores:
            scores = game.get_score_tracker().get_scores()
            sparse_board.scores = scores if isinstance(scores, dict) else {}
        if combat_results is not None:
            sparse_board.last_combat_results = [
                CombatResultSchema.from_combat_result_data(battle)
                for battle in combat_results.get_battles()
            ]
        return sparse_board

    @classmethod
    def from_board(cls, board: "Board") -> "SparseBoard":
        """Create a ``SparseBoard`` from the provided ``Board``."""

        board_units = board.get_units()
        if not isinstance(board_units, (list, tuple)):
            board_units = []
        units = [SparseUnit.from_unit(unit) for unit in board_units]
        return cls(units=units)

    def apply_to_board(self, board: "Board") -> None:
        """Update ``board`` to match the data contained in this schema."""

        movement = MovementCalculator(board)
        for unit_data in self.units:
            unit_id = str(unit_data.id)
            unit = board.get_unit_by_id(unit_id)
            self._sync_movement_points_remaining(
                board,
                movement,
                unit,
                unit_data.row,
                unit_data.column,
            )
            unit.set_coords(unit_data.row, unit_data.column)

    def _sync_movement_points_remaining(
        self,
        board: "Board",
        movement: MovementCalculator,
        unit,
        target_row: int,
        target_column: int,
    ) -> None:
        current_coords = unit.get_coords()
        if current_coords is None:
            return

        target_coords = (target_row, target_column)
        if current_coords == target_coords:
            return

        start_hex = board.get_hex(*current_coords)
        target_hex = board.get_hex(target_row, target_column)
        path = board.shortest_path(unit, start_hex, target_hex)
        movement_points_spent = 0
        for from_hex, to_hex in zip(path, path[1:]):
            movement_points_spent += movement.move_cost(unit, from_hex, to_hex)
        unit.current_turn_movement_points_remaining = max(
            unit.get_move() - movement_points_spent,
            0,
        )

    def to_movement_plans(self, board: "Board") -> List[UnitMovementPlan]:
        """Create movement plans for any units whose coordinates changed."""

        plans: list[UnitMovementPlan] = []
        for unit_data in self.units:
            unit = board.get_unit_by_id(str(unit_data.id))
            current_coords = unit.get_coords()
            target_coords = (unit_data.row, unit_data.column)

            if current_coords is None or current_coords == target_coords:
                continue

            start_hex = board.get_hex(*current_coords)
            target_hex = board.get_hex(unit_data.row, unit_data.column)
            path = board.shortest_path(unit, start_hex, target_hex)
            plans.append(UnitMovementPlan(unit, path))

        return plans


class HumanMoveRequest(SparseBoard):
    """The selected unit disambiguates a hold from an unchanged board."""

    ordered_unit_id: str | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )
