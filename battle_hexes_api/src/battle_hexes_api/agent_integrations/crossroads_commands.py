"""Validate browser orders and drive the existing Crossroads game."""

from battle_hexes_core.defensivefire.defensive_fire import (
    MovementResolutionResult,
)
from battle_hexes_core.game.live_turn import resolve_combat
from battle_hexes_core.game.movement import MovementCalculator
from battle_hexes_core.game.player import PlayerType
from battle_hexes_core.game.unitmovementplan import UnitMovementPlan

from battle_hexes_api.command_adapters.common import (
    CombatCommandResult, MovementCommandResult, apply_plans,
    apply_player_movement,
    notify_game_completion,
)
from battle_hexes_api.persistence.command_errors import CommandErrorTranslator


def _reject():
    raise CommandErrorTranslator.error(409, "invalidPpoTurn")


def _require_airborne(game, phase):
    if (game.current_player is not game.players[0]
            or game.current_phase != phase):
        _reject()


def _board_changes(game, sparse_board):
    units = {unit.id: unit.get_coords() for unit in game.board.get_units()}
    submitted = {
        unit.id: (unit.row, unit.column) for unit in sparse_board.units
    }
    if (len(submitted) != len(sparse_board.units)
            or submitted.keys() != units.keys()):
        _reject()
    return {unit_id: coords for unit_id, coords in submitted.items()
            if coords != units[unit_id]}


def _require_unchanged(game, sparse_board, phase):
    _require_airborne(game, phase)
    if _board_changes(game, sparse_board):
        _reject()


class CrossroadsCommands:
    @staticmethod
    def movement(game):
        _require_airborne(game, "movement")
        if game.current_player.type is not PlayerType.CPU:
            _reject()
        result, finalized = apply_player_movement(game)
        if not finalized:
            game.crossroads_session.close_airborne_movement()
            result.movement_resolution.game_status = game.get_game_status()
        notify_game_completion(game)
        return result

    @staticmethod
    def move(game, sparse_board):
        _require_airborne(game, "movement")
        if game.current_player.type is not PlayerType.HUMAN:
            _reject()
        changes = _board_changes(game, sparse_board)
        if len(changes) != 1:
            _reject()
        unit_id, destination = next(iter(changes.items()))
        unit = game.board.get_unit_by_id(unit_id)
        target = game.board.get_hex(*destination)
        if not game.current_player.owns(unit) or target is None:
            _reject()
        origin = game.board.get_hex(*unit.get_coords())
        if not MovementCalculator(game.board).can_step(unit, origin, target):
            _reject()
        plan = UnitMovementPlan(unit, [origin, target])
        result, _ = apply_plans(game, [plan])
        notify_game_completion(game)
        return result

    @staticmethod
    def end_movement(game, sparse_board):
        _require_unchanged(game, sparse_board, "movement")
        if game.current_player.type is not PlayerType.HUMAN:
            _reject()
        game.crossroads_session.close_airborne_movement()
        notify_game_completion(game)
        resolution = MovementResolutionResult(
            game_status=game.get_game_status(),
        )
        return MovementCommandResult((), resolution)

    @staticmethod
    def combat(game, sparse_board):
        _require_unchanged(game, sparse_board, "combat")
        results = resolve_combat(game, game.crossroads_session.rng)
        notify_game_completion(game)
        return CombatCommandResult(results)

    @staticmethod
    def end_turn(game, sparse_board):
        _require_unchanged(game, sparse_board, "end_turn")
        game.crossroads_session.end_airborne_turn()
        notify_game_completion(game)
