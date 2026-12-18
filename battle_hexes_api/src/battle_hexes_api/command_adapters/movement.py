"""Adapters for movement-phase game commands."""

from battle_hexes_core.scoring.objective_scorer import ObjectiveScorer
from battle_hexes_api.agent_integrations import integrations

from .common import (
    MovementCommandResult, notify_game_completion, reject_completed_game,
)


def _apply_plans(game, plans) -> tuple[MovementCommandResult, bool]:
    plans = tuple(plans)
    resolution = game.apply_movement_plans(plans)
    finalized = game.finalize_completed_movement()
    if finalized:
        resolution.game_status = game.get_game_status()
    return MovementCommandResult(plans, resolution), finalized


class MovementAdapter:
    """Obtain and execute the current player's movement plans."""

    def __init__(self, agent_integrations=integrations):
        self._integrations = agent_integrations

    def __call__(self, game):
        reject_completed_game(game)
        command = self._integrations.for_game(game).command("movement")
        if command is not None:
            return command(game)
        game.prepare_movement_phase()
        plans = game.get_current_player().movement()
        result, _ = _apply_plans(game, plans)
        notify_game_completion(game)
        return result


class HumanMoveAdapter:
    """Convert and execute a submitted sparse-board movement."""

    def __init__(self, sparse_board, agent_integrations=integrations):
        self._sparse_board = sparse_board
        self._integrations = agent_integrations

    def __call__(self, game):
        reject_completed_game(game)
        command = self._integrations.for_game(game).command("move")
        if command is not None:
            return command(game, self._sparse_board)
        game.prepare_movement_phase()
        plans = self._sparse_board.to_movement_plans(game.get_board())
        result, _ = _apply_plans(game, plans)
        notify_game_completion(game)
        return result


class EndMovementAdapter:
    """Apply final movement, score objectives, and enter the next phase."""

    def __init__(self, sparse_board, scorer_factory=ObjectiveScorer,
                 agent_integrations=integrations):
        self._sparse_board = sparse_board
        self._scorer_factory = scorer_factory
        self._integrations = agent_integrations

    def __call__(self, game):
        reject_completed_game(game)
        command = self._integrations.for_game(game).command("end_movement")
        if command is not None:
            return command(game, self._sparse_board)
        game.prepare_movement_phase()
        plans = self._sparse_board.to_movement_plans(game.get_board())
        result, finalized = _apply_plans(game, plans)
        if not finalized:
            self._scorer_factory().award_hold_objectives(game)
            game.end_movement()
        notify_game_completion(game)
        return result
