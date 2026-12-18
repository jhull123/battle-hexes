"""Camel-case projection of an already-resolved PPO order."""

from dataclasses import asdict

from battle_hexes_api.agent_integrations.crossroads_state import (
    crossroads_scenario,
)

from .api_model import ApiBaseModel
from .game_log import CombatEventModel
from .game_model import GameModel, PpoTurnModel
from .movement import DefensiveFireEventModel, MovementPlanModel


class PpoOrderResponse(ApiBaseModel):
    game_version: int
    game: GameModel
    ppo_turn: PpoTurnModel
    plan: MovementPlanModel | None
    defensive_fire_events: list[DefensiveFireEventModel]
    combat_events: list[CombatEventModel]

    @classmethod
    def from_result(cls, game, result, version):
        projection = GameModel.from_game(
            game, crossroads_scenario(game), game_version=version,
            scenario_version=game.scenario_version)
        return cls(
            game_version=version, game=projection,
            ppo_turn=projection.ppo_turn,
            plan=(MovementPlanModel.from_plan(result.plan)
                  if result.plan is not None else None),
            defensive_fire_events=[DefensiveFireEventModel.from_result(event)
                                   for event in result.fire],
            combat_events=[CombatEventModel.model_validate(asdict(event))
                           for event in result.combats],
        )
