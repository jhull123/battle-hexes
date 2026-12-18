"""Shared command-adapter behavior."""

from dataclasses import dataclass


@dataclass(frozen=True)
class MovementCommandResult:
    plans: tuple
    movement_resolution: object


@dataclass(frozen=True)
class CombatCommandResult:
    combat_results: object


def apply_plans(game, plans) -> tuple[MovementCommandResult, bool]:
    plans = tuple(plans)
    resolution = game.apply_movement_plans(plans)
    finalized = game.finalize_completed_movement()
    if finalized:
        resolution.game_status = game.get_game_status()
    return MovementCommandResult(plans, resolution), finalized


def apply_player_movement(game) -> tuple[MovementCommandResult, bool]:
    game.prepare_movement_phase()
    return apply_plans(game, game.get_current_player().movement())


class GameAlreadyCompletedError(RuntimeError):
    """Raised when a command targets a game that has already completed."""


def reject_completed_game(game) -> None:
    """Reject a terminal game before a command can mutate it."""

    if getattr(game.get_game_status(), "state", None) == "completed":
        raise GameAlreadyCompletedError("Game is already completed")


def notify_game_completion(game) -> None:
    """Run state-affecting completion callbacks inside the command boundary."""

    if game.is_game_over():
        for player in game.get_players():
            player.end_game_cb()
