"""Adapters for movement-phase game commands."""

from dataclasses import dataclass

from battle_hexes_core.scoring.objective_scorer import ObjectiveScorer
from battle_hexes_api.agent_integrations import integrations

from .common import notify_game_completion, reject_completed_game


@dataclass(frozen=True)
class MovementCommandResult:
    """Already-computed movement values needed by response serialization."""

    plans: tuple
    movement_resolution: object


def _prepare_movement(
    game, agent_integrations, command_kind, sparse_board=None,
):
    reject_completed_game(game)
    integration = agent_integrations.for_game(game)
    integration.authorize(game, command_kind, sparse_board)
    game.prepare_movement_phase()
    return integration


def _apply_plans(
    game, plans, integration, command_kind,
) -> tuple[MovementCommandResult, bool]:
    plans = tuple(plans)
    resolution = game.apply_movement_plans(plans)
    finalized = integration.finalize_movement_if_completed(game, command_kind)
    if not finalized and game.finalize_completed_movement():
        finalized = True
        resolution.game_status = game.get_game_status()
    return MovementCommandResult(plans, resolution), finalized


class MovementAdapter:
    """Obtain and execute the current player's movement plans."""

    def __init__(self, agent_integrations=integrations):
        self._integrations = agent_integrations

    def __call__(self, game):
        integration = _prepare_movement(game, self._integrations, "movement")
        plans = game.get_current_player().movement()
        result, _ = _apply_plans(
            game, plans, integration, "movement",
        )
        integration.capture_rng(game)
        notify_game_completion(game)
        return result


class HumanMoveAdapter:
    """Convert and execute a submitted sparse-board movement."""

    def __init__(self, sparse_board, agent_integrations=integrations):
        self._sparse_board = sparse_board
        self._integrations = agent_integrations

    def __call__(self, game):
        integration = _prepare_movement(
            game, self._integrations, "move", self._sparse_board,
        )
        plans = self._sparse_board.to_movement_plans(game.get_board())
        result, _ = _apply_plans(game, plans, integration, "move")
        integration.capture_rng(game)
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
        integration = _prepare_movement(
            game, self._integrations, "end-movement", self._sparse_board,
        )
        plans = self._sparse_board.to_movement_plans(game.get_board())
        result, finalized = _apply_plans(
            game, plans, integration, "end-movement",
        )
        if not finalized:
            self._scorer_factory().award_hold_objectives(game)
            game.end_movement()
        integration.capture_rng(game)
        notify_game_completion(game)
        return result
