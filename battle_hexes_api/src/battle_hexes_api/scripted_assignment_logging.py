"""Report scripted objective assignments in the server log."""

import logging
from collections.abc import Mapping
from functools import partial
from uuid import UUID

from battle_agent_rl.scripted import ScriptedOpening, ScriptedPlayer
from battle_hexes_core.game.game import Game


# Inherit the server's configured log level and handler under Uvicorn.
opening_logger = logging.getLogger("uvicorn.error.scripted_opening")
startup_logger = logging.getLogger("uvicorn.error.scripted_startup")
reinforcement_logger = logging.getLogger(
    "uvicorn.error.scripted_reinforcements"
)
overflow_logger = logging.getLogger("uvicorn.error.scripted_overflow")


def log_scripted_openings(
    game: Game, openings: Mapping[int, ScriptedOpening],
) -> None:
    for seat, player in enumerate(game.players):
        if not isinstance(player, ScriptedPlayer):
            continue
        startup_logger.info(
            "Scripted player started: game=%s seat=%s player=%s ε=%s",
            game.id, seat + 1, player.name, player.epsilon,
        )
        counts = player.objective_assignment_counts()
        if counts:
            split = "/".join(map(str, counts.values()))
            opening_logger.info(
                "Scripted opening split: game=%s player=%s mode=%s "
                "split=%s assignments=%s",
                game.id, player.name, openings[seat].mode, split, counts,
            )


def attach_scripted_assignment_logging(game: Game) -> None:
    """Observe new assignments on fresh games and on hydrated commands."""
    for player in game.players:
        if isinstance(player, ScriptedPlayer):
            player.on_reinforcement_assignments = partial(
                _log_reinforcement_assignments, game.id, player.name,
            )
            player.on_overflow_assignment = partial(
                _log_overflow_assignment, game.id, player.name,
            )


def _log_reinforcement_assignments(
    game_id: UUID, player_name: str, entry: tuple[int, int],
    assignments: dict[str, tuple[int, int]],
) -> None:
    reinforcement_logger.info(
        "Scripted reinforcement assignments: game=%s player=%s entry=%s "
        "assignments=%s",
        game_id, player_name, entry, assignments,
    )


def _log_overflow_assignment(
    game_id: UUID, player_name: str, unit_id: str,
    old: tuple[int, int], new: tuple[int, int],
) -> None:
    overflow_logger.info(
        "Scripted overflow reassignment: game=%s player=%s unit=%s "
        "from=%s to=%s",
        game_id, player_name, unit_id, old, new,
    )
