"""Crossroads adapter for the version-1 agent snapshot boundary."""

import json
import logging
import math
import random

from pydantic import BaseModel, ConfigDict, Field

from battle_agent_rl.ppo.crossroads_artifact import (
    SCENARIO_ID,
    SCENARIO_VERSION,
)
from battle_agent_rl.ppo.crossroads_game import (
    CrossroadsGame,
)
from battle_hexes_api.persistence.errors import SavedGameIncompatibleError
from battle_hexes_api.player_types import list_player_types


TYPE_ID = "ppo-crossroads-frozen"
PLAYER_TYPES = ("human", TYPE_ID)
logger = logging.getLogger(__name__)


def supports_crossroads_matchup(scenario_id, player_types):
    return (
        scenario_id == SCENARIO_ID and len(player_types) == 2
        and player_types[1] == TYPE_ID
        and player_types[0] in {
            player.id for player in list_player_types() if player.id != TYPE_ID
        }
    )


class PpoState(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    contract: str
    checkpoint_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    checkpoint_path: str
    pending_unit_ids: list[str]
    rng_state: list


def _tuples(value):
    if isinstance(value, list):
        return tuple(_tuples(item) for item in value)
    return value


def restore_rng(raw):
    rng = random.Random()
    try:
        rng.setstate(_tuples(raw))
    except (TypeError, ValueError, IndexError) as error:
        raise SavedGameIncompatibleError("ppo_rng_state") from error
    return rng


def turn_projection(game):
    session = getattr(game, "crossroads_session", None)
    if not isinstance(session, CrossroadsGame):
        return {}
    pending = session.pending if session.ppo_movement else ()
    return {
        "ppo_turn": {
            "contract": session.task.contract,
            "checkpoint_digest": session.checkpoint_digest,
            "pending_unit_ids": pending,
        },
    }


def crossroads_scenario(game):
    session = getattr(game, "crossroads_session", None)
    if isinstance(session, CrossroadsGame):
        return session.task.scenario.to_core()
    return None


class CrossroadsSnapshots:
    def __init__(self, task, artifact, *, session_type=CrossroadsGame):
        self._task = task
        self._artifact = artifact
        self._session_type = session_type

    def select(self, scenario_id, player_types):
        if (not supports_crossroads_matchup(scenario_id, player_types)
                or (self._session_type is CrossroadsGame
                    and tuple(player_types) != PLAYER_TYPES)):
            raise SavedGameIncompatibleError("ppo_scenario_or_seat")
        return self

    def for_game(self, game):
        return self.select(game.scenario_id, game.player_type_ids)

    def for_document(self, document):
        return self.select(
            document.scenario_id, [p.type_id for p in document.players]
        )

    @staticmethod
    def create_player(type_id, name, factions, board):
        from battle_hexes_api.gamecreator import GameCreator
        return GameCreator._create_player(type_id, name, factions, board)

    def encode_state(self, game):
        session = game.crossroads_session
        if (session.game is not game
                or session.rng is not game.defensive_fire_resolver.rng):
            raise SavedGameIncompatibleError("ppo_turn_state")
        return {
            "contract": self._task.contract,
            "checkpoint_digest": session.checkpoint_digest,
            "checkpoint_path": "checkpoint.zip",
            "pending_unit_ids": list(session.pending),
            "rng_state": json.loads(json.dumps(session.rng.getstate())),
        }

    def validate_state(self, document, scenario):
        if (
            document.scenario_version != SCENARIO_VERSION
            or scenario.model_dump(mode="json")
            != self._task.scenario.model_dump(mode="json")
            or not 1 <= document.turn_number <= self._task.spec.turn_limit
        ):
            raise SavedGameIncompatibleError("ppo_scenario_or_seat")
        state, _ = self._parse_state(document)
        self._validate_pending(document, scenario, state)
        try:
            self._artifact.validate(self._task, state.checkpoint_digest)
        except (ValueError, ImportError) as error:
            logger.warning(
                "Saved Crossroads game %s: checkpoint %s unavailable: %s",
                document.game_id, state.checkpoint_digest, error,
            )
            raise SavedGameIncompatibleError(
                "ppo_artifact_unavailable"
            ) from error

    def restore_state(self, game, document):
        state, rng = self._parse_state(document)
        game.crossroads_session = self._session_type._restore_hydrated(
            game,
            self._task,
            self._artifact,
            checkpoint_digest=state.checkpoint_digest,
            pending=state.pending_unit_ids,
            rng=rng,
        )

    def _parse_state(self, document):
        try:
            state = PpoState.model_validate(document.ppo_state)
        except ValueError as error:
            raise SavedGameIncompatibleError("ppo_turn_state") from error
        if (
            state.contract != self._task.contract
            or state.checkpoint_path != "checkpoint.zip"
        ):
            raise SavedGameIncompatibleError("ppo_turn_state")
        raw = state.rng_state
        if (
            len(raw) != 3
            or type(raw[0]) is not int
            or raw[0] != 3
            or not isinstance(raw[1], list)
            or any(type(word) is not int or not 0 <= word <= 0xFFFFFFFF
                   for word in raw[1])
            or (
                raw[2] is not None
                and (type(raw[2]) is not float or not math.isfinite(raw[2]))
            )
        ):
            raise SavedGameIncompatibleError("ppo_rng_state")
        return state, restore_rng(raw)

    def _validate_pending(self, document, scenario, state):
        spec = self._task.spec
        slot_ids = ()
        if document.current_phase == "movement" and not document.terminal:
            if document.current_player_name == document.players[1].name:
                slot_ids = spec.learner_ids
            elif document.players[0].type_id == "human":
                # Local parity saves and older Human browser saves.
                slot_ids = spec.opponent_ids
        pending = set(state.pending_unit_ids)
        if state.pending_unit_ids != [
            unit_id for unit_id in slot_ids if unit_id in pending
        ]:
            raise SavedGameIncompatibleError("ppo_turn_state")
        # A resolved hold still has full movement. Trust the order ledger.
        for saved, definition in zip(
            document.units, scenario.units, strict=True
        ):
            if (
                saved.defensive_fire_modifier
                != definition.defensive_fire_modifier
            ):
                raise SavedGameIncompatibleError("ppo_scenario_or_seat")
            if saved.unit_id in pending and (
                saved.disposition != "active"
                or saved.movement_points_remaining != definition.movement
            ):
                raise SavedGameIncompatibleError("ppo_turn_state")
