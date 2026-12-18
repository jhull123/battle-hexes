"""Validate browser orders and drive the existing Crossroads game."""

from battle_agent_rl.ppo.live_turn import resolve_combat
from battle_hexes_core.defensivefire.defensive_fire import (
    MovementResolutionResult,
)

from battle_hexes_api.command_adapters.common import (
    CombatCommandResult, MovementCommandResult, notify_game_completion,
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
        _reject()

    @staticmethod
    def move(game, sparse_board):
        _require_airborne(game, "movement")
        changes = _board_changes(game, sparse_board)
        unit_id = sparse_board.ordered_unit_id
        if unit_id is None and len(changes) == 1:
            unit_id = next(iter(changes))
        session = game.crossroads_session
        if unit_id not in session.pending or changes.keys() - {unit_id}:
            _reject()
        unit = game.board.get_unit_by_id(unit_id)
        destination = changes.get(unit_id, unit.get_coords())
        try:
            plan, resolution = session.move_airborne(unit_id, destination)
        except (ValueError, RuntimeError) as error:
            raise CommandErrorTranslator.error(
                409, "invalidPpoTurn",
            ) from error
        notify_game_completion(game)
        return MovementCommandResult((plan,), resolution)

    @staticmethod
    def end_movement(game, sparse_board):
        _require_unchanged(game, sparse_board, "movement")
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
