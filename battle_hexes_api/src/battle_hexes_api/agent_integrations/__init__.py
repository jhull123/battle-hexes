"""Explicit API-owned saved-game and ordinary-command integration selection."""

from functools import cached_property, lru_cache
import os

from battle_agent_rl.ppo.crossroads_artifact import (
    CAMPAIGN_DIR, LEARNER_SEAT, SCENARIO_ID, CrossroadsArtifact,
)
from battle_agent_rl.ppo.crossroads_game import CrossroadsGame
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from battle_hexes_api.persistence.command_errors import CommandErrorTranslator
from battle_hexes_api.persistence.errors import SavedGameIncompatibleError

from .crossroads_state import CrossroadsSnapshots, PLAYER_TYPES, TYPE_ID


@lru_cache(maxsize=1)
def _serving_artifact(root):
    return CrossroadsArtifact(root, serving=True)


class NoAgentIntegration:
    def create_game(self, seed):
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
        return ScenarioTask.load(SCENARIO_ID, learner_seat=LEARNER_SEAT)

    @staticmethod
    def artifact():
        return _serving_artifact(
            os.environ.get("BATTLE_HEXES_PPO_RUN_DIR", CAMPAIGN_DIR),
        )

    @property
    def snapshots(self):
        return CrossroadsSnapshots(self.task, self.artifact())

    def create_game(self, seed):
        def human(_seat, name):
            return CrossroadsSnapshots.create_player("human", name, [], None)

        try:
            session = CrossroadsGame.create(
                self.task, self.artifact(), seed, airborne_factory=human,
            )
        except (ValueError, ImportError) as error:
            raise CommandErrorTranslator.error(
                503, "ppoArtifactUnavailable",
            ) from error
        game = session.game
        game.player_type_ids = list(PLAYER_TYPES)
        game.crossroads_session = session
        return game

    @staticmethod
    def command(kind):
        from .crossroads_commands import CrossroadsCommands
        return getattr(CrossroadsCommands, kind)

    def encode_state(self, game):
        return self.snapshots.encode_state(game)

    def validate_state(self, document, scenario):
        self.snapshots.validate_state(document, scenario)

    def restore_state(self, game, document):
        self.snapshots.restore_state(game, document)


class AgentIntegrations:
    """Select by authoritative scenario, seats and extension presence."""

    def __init__(self):
        self._ordinary = NoAgentIntegration()
        self._crossroads = CrossroadsIntegration()

    def select(self, scenario_id, player_type_ids, extension_present):
        if (scenario_id == SCENARIO_ID
                and tuple(player_type_ids) == PLAYER_TYPES):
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
