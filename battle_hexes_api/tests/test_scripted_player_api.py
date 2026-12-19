import json
import logging
from dataclasses import replace
from random import Random
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from battle_agent_rl.scripted import ScriptedPlayer
from battle_hexes_api.application import create_app
from battle_hexes_api.command_adapters import (
    CreateGameResponseSerializer, MovementAdapter,
)
from battle_hexes_api.gamecreator import GameCreator
from battle_hexes_api.persistence import (
    CommandRequest, CreatedGame, GameStateCodec,
)
from battle_hexes_core.combat.combatsolver import CombatSolver
from battle_hexes_core.scenario.scenario_loader import load_scenario_data


def _headers(key, version=None):
    headers = {"Idempotency-Key": key}
    if version is not None:
        headers["Expected-Game-Version"] = str(version)
    return headers


def _command(client, game, command, key=None):
    body = None if command == "movement" else {
        "units": [
            {field: unit[field] for field in ("id", "row", "column")}
            for unit in game["board"]["units"]
        ],
    }
    response = client.post(
        f"/games/{game['id']}/{command}", json=body,
        headers=_headers(key or command, game["gameVersion"]),
    )
    assert response.status_code == 200, response.text
    return response.json()


def _positions(game):
    return {unit["id"]: (unit["row"], unit["column"])
            for unit in game["board"]["units"]}


def _assert_empty_movement(before, response):
    assert response["plans"] == []
    assert response["defensiveFireEvents"] == []
    assert response["game"]["currentPhase"] == "movement"
    assert _positions(response["game"]) == _positions(before)


def _create_scripted_match(client, scenario_id, **options):
    response = client.post(
        "/games", headers=_headers("create-scripted"),
        json={"scenarioId": scenario_id,
              "playerTypes": ["scripted", "scripted"], **options},
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def objective_free_app():
    scenario = load_scenario_data("elim_1").model_copy(
        update={"objectives": []},
    )
    codec = GameStateCodec(scenario_loader=lambda _scenario_id: scenario)
    with patch("battle_hexes_api.gamecreator.load_scenario",
               return_value=scenario.to_core()):
        yield create_app(codec=codec)


def test_player_type_catalog_exposes_scripted():
    with TestClient(create_app()) as client:
        response = client.get("/player-types")
    assert response.status_code == 200
    assert {"id": "scripted", "name": "Scripted Player"} in response.json()


def test_objective_free_scripted_seats_survive_load_and_hand_off(
    objective_free_app,
):
    with TestClient(objective_free_app) as client:
        created = _create_scripted_match(client, "elim_1")
        game_id = created["id"]
        loaded = client.get(f"/games/{game_id}")
        assert loaded.status_code == 200, loaded.text
        game = loaded.json()
        for payload in [created, game]:
            assert payload["playerTypeIds"] == ["scripted", "scripted"]
            assert payload["scriptedEpsilons"] == {"0": 0, "1": 0}
            assert [p["type"] for p in payload["players"]] == [
                "Computer", "Computer"]
        saved = client.app.state.game_repository.load_game(game_id)
        restored = client.app.state.game_state_codec.decode(saved)
        assert all(isinstance(p, ScriptedPlayer) for p in restored.players)
        assert restored.get_board().get_objectives() == []

        first = _command(client, game, "movement")
        _assert_empty_movement(game, first)
        assert _command(client, game, "movement") == first
        stale = client.post(f"/games/{game_id}/movement",
                            headers=_headers("stale", game["gameVersion"]))
        assert stale.status_code == 409
        closing = _command(client, first["game"], "end-movement")["game"]
        assert closing["pendingCombats"] == []
        assert closing["currentPhase"] == "end_turn"
        handoff = _command(client, closing, "end-turn")
        assert handoff["activePlayer"] == game["players"][1]["name"]
        second = _command(client, handoff, "movement", key="second-movement")
        _assert_empty_movement(handoff, second)


def test_created_epsilon_changes_movement_and_resumes_the_same_stream(
    objective_free_app, caplog,
):
    def seat_rngs():
        return [Random(7), Random(13)]

    log_name = "uvicorn.error.scripted_startup"
    caplog.set_level(logging.INFO, logger=log_name)
    with (
        patch("battle_hexes_api.gamecreator.Random", side_effect=seat_rngs()),
        TestClient(objective_free_app) as client,
    ):
        created = _create_scripted_match(
            client, "elim_1", scriptedEpsilons={"0": 1, "1": 0.5},
        )
        game_id = created["id"]
        repository = client.app.state.game_repository
        codec = client.app.state.game_state_codec
        loaded = client.get(f"/games/{game_id}")
        assert loaded.status_code == 200
        for payload in (created, loaded.json()):
            assert payload["scriptedEpsilons"] == {"0": 1, "1": 0.5}

        moved = _command(client, created, "movement")
        # At zero the same objective-free board produces no orders.
        assert _positions(created)["red_unit_1"] == (5, 6)
        assert _positions(moved["game"])["red_unit_1"] == (4, 5)
        saved = repository.load_game(game_id)
        with patch.object(ScriptedPlayer, "movement",
                          side_effect=AssertionError("movement was replayed")):
            assert _command(client, created, "movement") == moved
        assert repository.load_game(game_id) == saved

    assert sum(record.name == log_name for record in caplog.records) == 2
    with patch("battle_hexes_api.gamecreator.Random", side_effect=seat_rngs()):
        uninterrupted = GameCreator.create_sample_game(
            "elim_1", ["scripted", "scripted"],
            scripted_epsilons={0: 1, 1: 0.5},
        )
    MovementAdapter()(uninterrupted)
    reloaded = codec.decode(saved)
    for seat, (original, restored) in enumerate(zip(
        uninterrupted.players, reloaded.players, strict=True,
    )):
        assert restored.epsilon == original.epsilon == (1, 0.5)[seat]
        initial_rng_state = seat_rngs()[seat].getstate()
        assert (restored.movement_rng_state() == initial_rng_state) == (
            seat == 1
        )
        original_unit = uninterrupted.board.get_units_for_player(original)[0]
        restored_unit = reloaded.board.units[original_unit.get_id()]
        assert original_unit.get_coords() == restored_unit.get_coords()
        assert (restored.live_destination(restored_unit)
                == original.live_destination(original_unit)
                == ((2, 5), (9, 7))[seat])
        assert restored.movement_rng_state() == original.movement_rng_state()


def test_legacy_and_explicit_zero_keep_the_same_behavior(
    objective_free_app, caplog,
):
    log_name = "uvicorn.error.scripted_startup"
    caplog.set_level(logging.INFO, logger=log_name)
    with TestClient(objective_free_app) as client:
        created = _create_scripted_match(
            client, "elim_1", scriptedEpsilons={"0": 0},
        )
        repository = client.app.state.game_repository
        codec = client.app.state.game_state_codec
        saved = repository.load_game(created["id"])
        state = json.loads(saved.state)
        for player in state["players"]:
            del player["scripted_movement"]
        legacy = replace(saved, state=json.dumps(state).encode())
        for snapshot in (saved, legacy):
            game = codec.decode(snapshot)
            for player in game.players:
                unit = game.board.get_units_for_player(player)[0]
                assert player.epsilon == 0
                assert player.movement() == []
                assert player.live_destination(unit) == unit.get_coords()
                assert player.movement_rng_state() is None
    records = [record for record in caplog.records if record.name == log_name]
    assert len(records) == 2
    assert all(record.levelno == logging.INFO for record in records)
    assert [record.args[-1] for record in records] == [0, 0]


@pytest.mark.parametrize("settings", [
    {"0": -0.01}, {"0": 1.01}, {"0": True}, {"0": None}, {"0": "0.5"},
    {"0": float("nan")}, {"0": float("inf")}, {"0": -float("inf")},
    {"1": 0.5}, {"2": 0.5},
])
def test_create_rejects_invalid_epsilon(settings):
    body = json.dumps({
        "scenarioId": "elim_1", "playerTypes": ["scripted", "human"],
        "scriptedEpsilons": settings,
    })
    with TestClient(create_app()) as client:
        response = client.post(
            "/games", content=body,
            headers={**_headers("invalid-epsilon"),
                     "Content-Type": "application/json"},
        )
    assert response.status_code == 422, response.text


def test_scripted_moves_toward_objectives_on_new_and_reloaded_game():
    scenario_id = "d_day_crossroads"
    unit_id = "Airborne Inf. A"
    destination = (8, 10)
    new_game = GameCreator.create_sample_game(
        scenario_id, ["scripted", "scripted"]
    )
    assert new_game.players[0].objective_assignments()[unit_id] == (3, 15)
    new_plan = next(
        plan for plan in new_game.get_current_player().movement()
        if plan.unit.get_id() == unit_id
    )
    assert (new_plan.path[-1].row, new_plan.path[-1].column) == destination

    with (
        patch("battle_agent_rl.scripted.opening.Random") as opening_rng,
        TestClient(create_app()) as client,
    ):
        # Exercise the balanced branch of the browser default on both seats.
        opening_rng.return_value.randrange.return_value = 0
        created = _create_scripted_match(client, scenario_id)
        loaded = client.get(f"/games/{created['id']}")
        assert loaded.status_code == 200
        game = loaded.json()
        assert _positions(game)[unit_id] == (12, 11)

        moved = _command(client, game, "movement")
        plan = next(
            plan for plan in moved["plans"] if plan["unitId"] == unit_id
        )
        assert plan["path"][0] == {"row": 12, "column": 11}
        assert plan["path"][-1] == {
            "row": destination[0], "column": destination[1],
        }
        assert _positions(moved["game"])[unit_id] == destination


def _seed_adjacent_units(client):
    game = GameCreator.create_sample_game("elim_1", ["scripted", "human"])
    game.board.units["red_unit_1"].set_coords(8, 8)
    scenario_version = load_scenario_data("elim_1").version
    service = client.app.state.game_command_service
    service.create(
        CommandRequest("seed-scripted", "POST", "/games", {}, None),
        lambda: CreatedGame(game, "elim_1", scenario_version),
        CreateGameResponseSerializer(scenario_version),
    )
    response = client.get(f"/games/{game.id}")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize("die_roll, completed", [(1, False), (6, True)])
def test_no_orders_do_not_skip_pending_combat(
    objective_free_app, die_roll, completed,
):
    with TestClient(objective_free_app) as client:
        start = _seed_adjacent_units(client)
        moved = _command(client, start, "movement")
        _assert_empty_movement(start, moved)
        closing = _command(client, moved["game"], "end-movement")["game"]
        assert closing["currentPhase"] == "combat"
        assert closing["pendingCombats"]

        with patch.object(CombatSolver, "_roll_die", return_value=die_roll):
            combat = _command(client, closing, "combat")
        assert combat["lastCombatResults"]
        if completed:
            assert combat["gameStatus"]["state"] == "completed"
            assert combat["currentPhase"] is None
        else:
            assert combat["currentPhase"] == "end_turn"
            game = client.get(f"/games/{closing['id']}").json()
            handoff = _command(client, game, "end-turn")
            assert handoff["currentPhase"] == "movement"
            assert handoff["activePlayer"] == start["players"][1]["name"]
