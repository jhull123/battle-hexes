"""Adapter for creating an authoritative game."""

from battle_agent_rl.scripted import ScriptedOpening
from battle_hexes_core.scenario.scenario_loader import load_scenario_data

from battle_hexes_api.gamecreator import GameCreator
from battle_hexes_api.persistence import CreatedGame
from battle_hexes_api.player_types import list_player_types


class CreateGameAdapter:
    """Validate scenario input and construct a game with save metadata."""

    def __init__(
        self,
        request,
        scenario_loader=load_scenario_data,
        game_creator=GameCreator,
    ):
        self._request = request
        self._scenario_loader = scenario_loader
        self._game_creator = game_creator

    def __call__(self):
        player_types = self._request.player_types
        supported = {definition.id for definition in list_player_types()}
        if not supported.issuperset(player_types):
            raise ValueError("Unsupported player type")
        scenario = self._scenario_loader(self._request.scenario_id)
        randomized = ScriptedOpening(mode="randomized")
        openings = {
            seat: randomized for seat, type_id in enumerate(player_types)
            if type_id == "scripted"
        }
        options = {}
        if openings:
            options["scripted_openings"] = openings
        if self._request.scripted_epsilons:
            options["scripted_epsilons"] = {
                int(seat): epsilon
                for seat, epsilon in self._request.scripted_epsilons.items()
            }
        game = self._game_creator.create_sample_game(
            self._request.scenario_id,
            player_types,
            **options,
        )
        return CreatedGame(
            game=game,
            scenario_id=self._request.scenario_id,
            scenario_version=scenario.version,
        )
