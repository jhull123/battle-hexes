import unittest
from types import SimpleNamespace

from battle_hexes_api.schemas import (
    CreateGameRequest,
    DefensiveFireEventModel,
    FactionModel,
    GameModel,
    MovementResponseModel,
    ReinforcementsModel,
    ScenarioModel,
    SparseBoard,
    SparseUnit,
    UnitModel,
)
from battle_hexes_core.defensivefire.defensive_fire import DefensiveFireResult
from battle_hexes_core.game.board import Board
from battle_hexes_core.game.game import Game
from battle_hexes_core.game.objective import Objective
from battle_hexes_core.game.player import Player, PlayerType
from battle_hexes_core.game.terrain import Terrain
from battle_hexes_core.scenario.scenario import Scenario, ScenarioVictory
from battle_hexes_core.unit.faction import Faction
from battle_hexes_core.unit.unit import Unit


class TestApiAliases(unittest.TestCase):
    def test_create_game_request_accepts_camel_case_aliases(self):
        request = CreateGameRequest.model_validate({
            "scenarioId": "elim_1",
            "playerTypes": ["human", "random"],
        })

        self.assertEqual(request.scenario_id, "elim_1")
        self.assertEqual(request.player_types, ["human", "random"])

    def test_game_model_dumps_nested_camel_case_aliases(self):
        model = GameModel(
            id="00000000-0000-0000-0000-000000000000",
            players=[],
            board={
                "rows": 1,
                "columns": 1,
                "units": [
                    {
                        "id": "unit-1",
                        "name": "Unit 1",
                        "factionId": "allies",
                        "type": "Infantry",
                        "attack": 2,
                        "defense": 3,
                        "move": 4,
                        "row": 0,
                        "column": 0,
                    }
                ],
                "terrain": {
                    "default": "open",
                    "types": {
                        "open": {
                            "name": "Open",
                            "color": "#C6AA5C",
                            "moveCost": 1,
                            "combatOddsShift": 0,
                        }
                    },
                    "hexes": [],
                },
                "roadTypes": {"secondary": 1.0},
                "roadPaths": [],
            },
            objectives=[],
            scores={},
            turn_limit=10,
            turn_number=2,
            combat_results_table={"dieRolls": [], "rows": []},
        )

        payload = model.model_dump(by_alias=True)

        self.assertEqual(payload["turnLimit"], 10)
        self.assertEqual(payload["turnNumber"], 2)
        self.assertIsNone(payload["gameStatus"])
        self.assertIn("roadTypes", payload["board"])
        self.assertIn("roadPaths", payload["board"])
        self.assertEqual(
            payload["board"]["units"][0]["factionId"],
            "allies",
        )
        terrain = payload["board"]["terrain"]["types"]["open"]
        self.assertEqual(terrain["moveCost"], 1)
        self.assertEqual(terrain["combatOddsShift"], 0)
        self.assertIn("combatResultsTable", payload)

    def test_reinforcement_units_expose_combat_stats(self):
        unit = SimpleNamespace(
            id="stug-a",
            name="StuG. III Zug A",
            faction=SimpleNamespace(id="wehrmacht"),
            player=SimpleNamespace(name="Player 2"),
            attack=4,
            defense=4,
            move=7,
        )
        group = SimpleNamespace(
            arrival_turn=3,
            status="scheduled",
            units=(unit,),
            coords=(0, 16),
        )
        game = SimpleNamespace(
            turn_number=1,
            reinforcements_deployer=SimpleNamespace(
                groups=(group,),
                pending=lambda _turn_number: (group,),
            ),
        )

        payload = ReinforcementsModel.from_game(game).model_dump(by_alias=True)

        self.assertEqual(
            payload["pending"][0]["units"][0],
            {
                "unitId": "stug-a",
                "name": "StuG. III Zug A",
                "factionId": "wehrmacht",
                "attack": 4,
                "defense": 4,
                "movement": 7,
                "entryCoordinate": (0, 16),
            },
        )

    def test_faction_model_exposes_nested_sound_keys_as_camel_case(self):
        faction = Faction(
            id="allies",
            name="Allies",
            color="#556B2F",
            sounds={
                "defensive_fire": {
                    "effect": "m1_single_rifle_shot.ogg",
                    "no_effect": "m1_no_effect.ogg",
                },
            },
        )

        payload = FactionModel.from_core(faction).model_dump(by_alias=True)

        self.assertEqual(
            payload["sounds"],
            {
                "defensiveFire": {
                    "effect": "m1_single_rifle_shot.ogg",
                    "noEffect": "m1_no_effect.ogg",
                },
            },
        )


class TestScenarioModel(unittest.TestCase):
    def test_round_trip(self):
        core_scenario = Scenario(
            id="s1",
            name="Scenario 1",
            description="Briefing text",
            victory=None,
        )

        model = ScenarioModel.from_core(core_scenario)
        self.assertEqual(model.id, "s1")
        self.assertEqual(model.name, "Scenario 1")
        self.assertEqual(model.description, "Briefing text")
        self.assertIsNone(model.victory)

        converted = model.to_core()
        self.assertEqual(converted, core_scenario)

    def test_round_trip_with_victory(self):
        core_scenario = Scenario(
            id="s2",
            name="Scenario 2",
            description="Hold crossroads.",
            victory=ScenarioVictory(
                method="objective_control",
                scoring_side="Allies",
                description="Allies win by holding the objective.",
            ),
        )

        model = ScenarioModel.from_core(core_scenario)

        self.assertEqual(model.victory.method, "objective_control")
        self.assertEqual(model.victory.scoring_side, "Allies")
        self.assertEqual(
            model.victory.description,
            "Allies win by holding the objective.",
        )

        converted = model.to_core()
        self.assertEqual(converted.id, "s2")
        self.assertEqual(converted.name, "Scenario 2")
        self.assertEqual(converted.description, "Hold crossroads.")
        self.assertEqual(converted.victory.method, "objective_control")
        self.assertEqual(converted.victory.scoring_side, "Allies")
        self.assertEqual(
            converted.victory.description,
            "Allies win by holding the objective.",
        )


class TestGameModel(unittest.TestCase):
    def _game_model(self):
        board = Board(2, 2)
        faction = Faction(id="f1", name="Faction 1", color="#ffffff")
        player = Player(
            name="Alice",
            type=PlayerType.HUMAN,
            factions=[faction],
        )
        unit = Unit(
            id="u1",
            name="Unit 1",
            faction=faction,
            player=player,
            type="Infantry",
            attack=3,
            defense=2,
            move=1,
        )
        board.add_unit(unit, 0, 1)
        board.set_road_types({"secondary": 1.0})
        board.set_road_paths((("secondary", ((0, 0), (0, 1))),))
        board.get_hex(0, 0).set_terrain(Terrain("open", "#C6AA5C"))
        board.get_hex(0, 0).objectives.append(
            Objective(coords=(0, 0), points=2, type="hold")
        )
        game = Game([player], board)
        scenario = Scenario(
            id="scenario-1",
            name="Scenario 1",
            terrain_default="open",
        )
        return GameModel.from_game(game, scenario), game

    def test_from_game(self):
        model, game = self._game_model()
        self.assertEqual(model.id, game.get_id())
        self.assertEqual(model.players[0].name, "Alice")
        self.assertEqual(model.players[0].type, "Human")
        self.assertEqual(model.board.rows, 2)
        self.assertEqual(model.game_status.state, "completed")
        self.assertEqual(model.board.columns, 2)
        self.assertEqual(len(model.board.units), 1)
        self.assertEqual(model.board.terrain.default, "open")
        self.assertEqual(model.board.road_types, {"secondary": 1.0})
        self.assertEqual(model.board.road_paths[0].type, "secondary")
        self.assertEqual(
            [
                (coord.row, coord.column)
                for coord in model.board.road_paths[0].path
            ],
            [(0, 0), (0, 1)],
        )
        self.assertEqual(len(model.objectives), 1)
        objective_model = model.objectives[0]
        self.assertEqual(objective_model.row, 0)
        self.assertEqual(objective_model.column, 0)
        self.assertEqual(objective_model.points, 2)
        self.assertEqual(objective_model.type, "hold")
        unit_model = model.board.units[0]
        self.assertEqual(unit_model.id, "u1")
        self.assertEqual(unit_model.row, 0)
        self.assertEqual(unit_model.column, 1)

    def test_from_game_combat_results_table(self):
        model, _ = self._game_model()
        table = model.combat_results_table
        self.assertEqual(table.die_rolls, [1, 2, 3, 4, 5, 6])
        self.assertEqual(len(table.rows), 13)
        self.assertEqual(table.rows[0].odds, (1, 7))
        self.assertEqual(
            table.rows[0].automatic_result.code,
            "ATTACKER_ELIMINATED",
        )
        self.assertIsNone(table.rows[0].results)
        self.assertEqual(len(table.rows[1].results), 6)
        self.assertEqual(
            table.rows[1].results[2].text,
            "Attacker Retreat 2 Hexes",
        )
        payload = model.model_dump(by_alias=True)
        self.assertNotIn("results", payload["combatResultsTable"]["rows"][0])
        self.assertNotIn(
            "automaticResult",
            payload["combatResultsTable"]["rows"][1],
        )
        self.assertEqual(
            payload["combatResultsTable"]["rows"][1]["results"][2]["code"],
            "ATTACKER_RETREAT_2",
        )


class TestSparseUnit(unittest.TestCase):
    def test_from_unit(self):
        faction = Faction(id="f2", name="Faction 2", color="#000000")
        player = Player(
            name="Bob",
            type=PlayerType.HUMAN,
            factions=[faction],
        )
        unit = Unit(
            id="u2",
            name="Unit 2",
            faction=faction,
            player=player,
            type="Infantry",
            attack=4,
            defense=3,
            move=2,
            row=5,
            column=7,
        )

        unit.defensive_fire_available = False

        sparse_unit = SparseUnit.from_unit(unit)

        self.assertEqual(sparse_unit.id, "u2")
        self.assertEqual(sparse_unit.row, 5)
        self.assertEqual(sparse_unit.column, 7)
        self.assertFalse(sparse_unit.defensive_fire_available)


class TestUnitModel(unittest.TestCase):
    def test_from_unit(self):
        faction = Faction(id="f3", name="Faction 3", color="#ff0000")
        player = Player(
            name="Charlie",
            type=PlayerType.HUMAN,
            factions=[faction],
        )
        unit = Unit(
            id="u3",
            name="Unit 3",
            faction=faction,
            player=player,
            type="Cavalry",
            attack=6,
            defense=4,
            echelon="company",
            move=3,
            row=2,
            column=4,
        )

        unit.defensive_fire_available = False

        unit_model = UnitModel.from_unit(unit)

        self.assertEqual(unit_model.id, "u3")
        self.assertEqual(unit_model.name, "Unit 3")
        self.assertEqual(unit_model.faction_id, "f3")
        self.assertEqual(unit_model.type, "Cavalry")
        self.assertEqual(unit_model.attack, 6)
        self.assertEqual(unit_model.echelon, "company")
        self.assertEqual(unit_model.defense, 4)
        self.assertEqual(unit_model.move, 3)
        self.assertEqual(unit_model.row, 2)
        self.assertEqual(unit_model.column, 4)
        self.assertFalse(unit_model.defensive_fire_available)


class TestMovementSchemas(unittest.TestCase):
    def test_defensive_fire_event_model_from_result(self):
        result = DefensiveFireResult(
            firing_unit_id="u1",
            target_unit_id="u2",
            trigger_hex=(3, 4),
            target_hex_before=(3, 4),
            outcome="retreat",
            retreat_destination=(2, 4),
            probability=0.5,
            roll=0.4,
        )

        model = DefensiveFireEventModel.from_result(result)

        self.assertEqual(model.firing_unit_id, "u1")
        self.assertEqual(model.target_unit_id, "u2")
        self.assertEqual(model.retreat_destination, (2, 4))
        self.assertIn("forced the target to retreat", model.message)

    def test_movement_response_model_defaults_event_list(self):
        response = MovementResponseModel(
            game=GameModel(
                id="00000000-0000-0000-0000-000000000000",
                players=[],
                board={
                    "rows": 1,
                    "columns": 1,
                    "units": [],
                    "terrain": {"default": None, "types": {}, "hexes": []},
                    "road_types": {},
                    "road_paths": [],
                },
                objectives=[],
                scores={},
                combat_results_table={"dieRolls": [], "rows": []},
            ),
            sparse_board=SparseBoard(units=[]),
        )

        self.assertEqual(response.plans, [])
        self.assertEqual(response.defensive_fire_events, [])
        self.assertEqual(response.model_dump(by_alias=True)["turnLimit"], None)
        self.assertEqual(response.model_dump(by_alias=True)["turnNumber"], 1)

    def test_movement_response_model_from_movement_result(self):
        game = type("GameStub", (), {})()
        game.get_board = lambda: type("BoardStub", (), {})()
        game.get_score_tracker = lambda: type(
            "ScoreTrackerStub",
            (),
            {"get_scores": lambda self: {"Alice": 4}},
        )()
        game.turn_limit = 6
        game.turn_number = 3
        plan = type(
            "PlanStub",
            (),
            {"to_dict": lambda self: {"unit_id": "u1", "path": []}},
        )()
        movement_resolution = type(
            "MovementResolutionStub",
            (),
            {
                "defensive_fire_results": [
                    DefensiveFireResult(
                        firing_unit_id="u1",
                        target_unit_id="u2",
                        trigger_hex=(1, 1),
                        target_hex_before=(1, 1),
                        outcome="no_effect",
                        retreat_destination=None,
                    )
                ],
                "game_status": SimpleNamespace(
                    state="completed",
                    winner_player_name="Alice",
                    winner_faction_id="f1",
                    reason="unit_elimination",
                    message="Alice wins.",
                ),
            },
        )()

        original_from_game = GameModel.from_game
        original_from_board = SparseBoard.from_board
        try:
            GameModel.from_game = classmethod(
                lambda cls, core_game, scenario=None: GameModel(
                    id="00000000-0000-0000-0000-000000000000",
                    players=[],
                    board={
                        "rows": 1,
                        "columns": 1,
                        "units": [],
                        "terrain": {
                            "default": None,
                            "types": {},
                            "hexes": [],
                        },
                        "road_types": {},
                        "road_paths": [],
                    },
                    objectives=[],
                    scores={},
                    combat_results_table={"dieRolls": [], "rows": []},
                )
            )
            SparseBoard.from_board = classmethod(
                lambda cls, board: SparseBoard(units=[])
            )

            response = MovementResponseModel.from_movement_result(
                game,
                [plan],
                movement_resolution,
            )
        finally:
            GameModel.from_game = original_from_game
            SparseBoard.from_board = original_from_board

        self.assertEqual(response.plans[0].unit_id, "u1")
        self.assertEqual(
            response.model_dump(by_alias=True)["plans"],
            [{"unitId": "u1", "path": []}],
        )
        self.assertEqual(
            response.defensive_fire_events[0].outcome,
            "no_effect",
        )
        self.assertEqual(response.sparse_board.game_status.state, "completed")
        self.assertEqual(
            response.sparse_board.game_status.winner_player_name,
            "Alice",
        )
        self.assertEqual(response.scores, {"Alice": 4})
        self.assertEqual(response.model_dump(by_alias=True)["turnLimit"], 6)
        self.assertEqual(response.model_dump(by_alias=True)["turnNumber"], 3)
