"""Explicit API-owned saved-game and ordinary-command integration selection."""

from functools import cached_property, lru_cache
import os

from battle_hexes_api.persistence.command_errors import CommandErrorTranslator
from battle_hexes_api.persistence.errors import SavedGameIncompatibleError

from .crossroads_state import (
    CrossroadsSnapshots, TYPE_ID, supports_crossroads_matchup,
)


@lru_cache(maxsize=1)
def _serving_artifact(root):
    from battle_agent_rl.ppo.crossroads_artifact import CrossroadsArtifact

    return CrossroadsArtifact(root, serving=True)


class NoAgentIntegration:
    def create_game(self, seed, player_factory):
        return None

    def command(self, kind):
        return None

    def encode_state(self, game):
        return None

    def validate_state(self, document, scenario):
        pass

    def restore_state(self, game, document):
        pass


class CrossroadsIntegration:
    @cached_property
    def task(self):
        from battle_agent_rl.ppo.crossroads_artifact import (
            LEARNER_SEAT, SCENARIO_ID,
        )
        from battle_agent_rl.ppo.scenario_task import ScenarioTask

        return ScenarioTask.load(SCENARIO_ID, learner_seat=LEARNER_SEAT)

    @staticmethod
    def artifact():
        from battle_agent_rl.ppo.crossroads_artifact import CAMPAIGN_DIR

        return _serving_artifact(
            os.environ.get("BATTLE_HEXES_PPO_RUN_DIR", CAMPAIGN_DIR),
        )

    @property
    def snapshots(self):
        from battle_agent_rl.ppo.crossroads_game import BrowserCrossroadsGame

        return CrossroadsSnapshots(
            self.task, self.artifact(), session_type=BrowserCrossroadsGame,
        )

    def create_game(self, seed, player_factory):
        try:
            from battle_agent_rl.ppo.crossroads_game import (
                BrowserCrossroadsGame,
            )

            session = BrowserCrossroadsGame.create(
                self.task, self.artifact(), seed,
                airborne_factory=player_factory,
            )
        except (ValueError, ImportError) as error:
            raise CommandErrorTranslator.error(
                503, "ppoArtifactUnavailable",
            ) from error
        game = session.game
        game.crossroads_session = session
        return game

    @staticmethod
    def command(kind):
        from .crossroads_commands import CrossroadsCommands
        return getattr(CrossroadsCommands, kind)

    def encode_state(self, game):
        return self.snapshots.encode_state(game)

    def validate_state(self, document, scenario):
        try:
            self.snapshots.validate_state(document, scenario)
        except ImportError as error:
            raise SavedGameIncompatibleError(
                "ppo_artifact_unavailable"
            ) from error

    def restore_state(self, game, document):
        self.snapshots.restore_state(game, document)


class AgentIntegrations:
    """Select by authoritative scenario, seats and extension presence."""

    def __init__(self):
        self._ordinary = NoAgentIntegration()
        self._crossroads = CrossroadsIntegration()

    def select(self, scenario_id, player_type_ids, extension_present):
        if supports_crossroads_matchup(scenario_id, player_type_ids):
            return self._crossroads
        if TYPE_ID in player_type_ids or extension_present:
            raise SavedGameIncompatibleError("ppo_scenario_or_seat")
        return self._ordinary

    def for_game(self, game):
        extension_present = any(
            getattr(game, name, None) is not None
            for name in ("crossroads_session", "ppo_state")
        )
        return self.select(game.scenario_id, game.player_type_ids,
                           extension_present)

    def for_document(self, document):
        return self.select(document.scenario_id,
                           [player.type_id for player in document.players],
                           document.ppo_state is not None)


integrations = AgentIntegrations()
