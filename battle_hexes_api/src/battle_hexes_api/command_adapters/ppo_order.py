"""One frozen masked PPO decision applied through the live core turn path."""

from dataclasses import dataclass

from battle_hexes_api.persistence.command_errors import CommandErrorTranslator

from .common import notify_game_completion


@dataclass(frozen=True)
class OrderResult:
    plan: object | None
    fire: tuple
    combats: tuple


class PpoOrderAdapter:
    def __call__(self, game):
        session = getattr(game, "crossroads_session", None)
        if session is None or not session.ppo_movement:
            raise CommandErrorTranslator.error(409, "invalidPpoTurn")
        from battle_agent_rl.ppo.crossroads_game import CheckpointUnavailable

        fire_start = len(game.defensive_fire_log)
        combat_start = len(game.combat_log)
        try:
            result = (session.play_ppo_order() if session.pending
                      else session.advance_without_order())
        except CheckpointUnavailable as error:
            raise CommandErrorTranslator.error(
                409, "ppoSavedCheckpointUnavailable", game_id=str(game.id),
            ) from error
        except (ValueError, RuntimeError) as error:
            raise CommandErrorTranslator.error(
                409, "ppoPredictionInvalid") from error
        notify_game_completion(game)
        return OrderResult(
            result.plan, tuple(game.defensive_fire_log[fire_start:]),
            tuple(game.combat_log[combat_start:]),
        )
