"""Crossroads through the public versioned commands and game codec."""

import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from battle_agent_rl.ppo.crossroads_game import BrowserCrossroadsGame
from battle_agent_rl.ppo.scenario_policy import ScenarioPolicy
from battle_hexes_api.application import create_app


SCENARIO = "d_day_crossroads"
PPO_TYPE = "ppo-crossroads-frozen"
MATCHUP = ("human", PPO_TYPE)


def create(client, scenario=SCENARIO, players=MATCHUP):
    return client.post(
        "/games", headers={"Idempotency-Key": str(uuid4())},
        json={"scenarioId": scenario, "playerTypes": players},
    )


def command(client, game, route, *, board=None, key=None):
    return client.post(
        f"/games/{game['id']}/{route}",
        headers={
            "Idempotency-Key": key or str(uuid4()),
            "Expected-Game-Version": str(game["gameVersion"]),
        },
        json=board,
    )


def projection(response):
    assert response.status_code == 200, response.text
    body = response.json()
    return body.get("game", body)


def board(game):
    return {"units": game["board"]["units"]}


def find_unit(game, unit_id):
    return next(unit for unit in game["board"]["units"]
                if unit["id"] == unit_id)


def step(client, game, unit_id, row, column):
    request = {"units": [dict(unit) for unit in board(game)["units"]]}
    unit = find_unit({"board": request}, unit_id)
    unit.update(row=row, column=column)
    return command(client, game, "move", board=request)


def finish_airborne(client, game):
    game_id = game["id"]
    game = projection(command(client, game, "end-movement", board=board(game)))
    if game["currentPhase"] == "combat":
        projection(command(client, game, "combat", board=board(game)))
        game = projection(client.get(f"/games/{game_id}"))
    return projection(command(client, game, "end-turn", board=board(game)))


@pytest.mark.parametrize(("scenario", "players"), [
    (SCENARIO, (PPO_TYPE, "human")),
    (SCENARIO, (PPO_TYPE, PPO_TYPE)),
    (SCENARIO, ("unknown", PPO_TYPE)),
    ("elim_1", MATCHUP),
    ("ppo_9x9_experimental", ("ppo-9x9-experimental", "human")),
])
def test_unsupported_new_games_are_rejected(scenario, players):
    with TestClient(create_app()) as client:
        assert create(client, scenario, players).status_code == 422


@pytest.mark.parametrize(
    "opponent", ["human", "random", "q-learning", "scripted"],
)
def test_supported_airborne_types_create_and_reload(opponent):
    with TestClient(create_app()) as client:
        game = projection(create(client, players=(opponent, PPO_TYPE)))
        assert game["playerTypeIds"] == [opponent, PPO_TYPE]
        assert game["activePlayer"] == "Player 1"
        assert projection(client.get(f"/games/{game['id']}")) == game
        if opponent != "human":
            moved = projection(command(client, game, "movement"))
            assert moved["currentPhase"] in ("combat", "end_turn")


def test_scripted_batch_commits_the_next_phase_once():
    app = create_app()
    with TestClient(app) as client:
        game = projection(create(client, players=("scripted", PPO_TYPE)))
        key = str(uuid4())
        human_step = step(client, game, "Airborne Inf. A", 11, 11)
        assert human_step.status_code == 409
        moved = command(client, game, "movement", key=key)
        after = projection(moved)
        assert moved.json()["plans"]
        assert after["activePlayer"] == "Player 1"
        assert after["currentPhase"] in ("combat", "end_turn")
        replay = command(client, game, "movement", key=key)
        assert replay.content == moved.content

    repo = app.state.game_repository
    with TestClient(create_app(repository=repo)) as client:
        game_id = game["id"]
        resumed = projection(client.get(f"/games/{game_id}"))
        assert resumed == after
        assert command(client, resumed, "movement").status_code == 409


def test_missing_bundle_rejects_ppo_games_only(monkeypatch, tmp_path):
    monkeypatch.setenv("BATTLE_HEXES_PPO_RUN_DIR", str(tmp_path))
    with TestClient(create_app()) as client:
        result = create(client)
        assert result.status_code == 503
        assert result.json()["code"] == "ppoArtifactUnavailable"
        assert projection(create(client, players=("human", "random")))
        assert projection(create(client, "elim_1", ("random", "human")))


def test_missing_game_bound_checkpoint_rejects_reads_and_commands(
        monkeypatch, tmp_path):
    with TestClient(create_app()) as client:
        game = projection(create(client))
        monkeypatch.setenv("BATTLE_HEXES_PPO_RUN_DIR", str(tmp_path))
        read = client.get(f"/games/{game['id']}")
        write = command(client, game, "end-movement", board=board(game))
        for response in (read, write):
            assert response.status_code == 409
            assert response.json()["code"] == "ppoSavedCheckpointUnavailable"


def test_airborne_steps_resume_and_leave_movement_open():
    app = create_app()
    with TestClient(app) as client:
        catalog = {row["id"] for row in client.get("/player-types").json()}
        assert PPO_TYPE in catalog and "ppo-9x9-experimental" not in catalog
        game = projection(create(client))
        game_id = game["id"]
        assert game["scenarioVersion"] == "1"
        assert game["activePlayer"] == "Player 1"
        assert game["ppoTurn"]["pendingUnitIds"] == []
        assert "humanPendingUnitIds" not in game
        assert command(client, game, "ppo/order").status_code == 409
        assert command(client, game, "movement").status_code == 409

        tampered = board(game)
        first_german = next(
            unit for unit in tampered["units"]
            if unit["factionId"] == "Wehrmacht"
        )
        first_german["row"] += 1
        rejected = command(client, game, "end-movement", board=tampered)
        assert rejected.status_code == 409
        game = projection(client.get(f"/games/{game_id}"))

        unit_id = "Airborne Inf. A"
        assert step(client, game, unit_id, 10, 11).status_code == 409
        game = projection(step(client, game, unit_id, 11, 11))
        assert find_unit(game, unit_id)["movementPointsRemaining"] == 4
        repo = app.state.game_repository
        saved = json.loads(repo.load_game(game_id).state)
        assert saved["ppo_state"]["pending_unit_ids"] == []

    with TestClient(create_app(repository=repo)) as client:
        assert projection(client.get(f"/games/{game_id}")) == game
        game = projection(step(client, game, unit_id, 11, 10))
        assert find_unit(game, unit_id)["movementPointsRemaining"] == 3
        assert game["currentPhase"] == "movement"
        assert game["activePlayer"] == "Player 1"
        assert game["ppoTurn"]["pendingUnitIds"] == []


def test_defensive_fire_stops_airborne_on_its_first_step(monkeypatch):
    original = BrowserCrossroadsGame.create

    def with_nearby_defender(*args, **kwargs):
        session = original(*args, **kwargs)
        session.game.board.get_unit_by_id("B / Inf. Zug").set_coords(10, 11)
        return session

    monkeypatch.setattr(BrowserCrossroadsGame, "create", with_nearby_defender)
    with TestClient(create_app()) as client:
        game = projection(create(client))
        unit_id = "Airborne Inf. A"
        response = step(client, game, unit_id, 11, 11)
        resolved = projection(response)
        assert any(event["targetUnitId"] == unit_id
                   for event in response.json()["defensiveFireEvents"])
        units = {unit["id"]: unit for unit in resolved["board"]["units"]}
        if unit_id in units:
            assert units[unit_id]["movementPointsRemaining"] == 0
            assert step(client, resolved, unit_id, 12, 12).status_code == 409


def test_wehrmacht_receipts_resume_and_complete_crossroads(monkeypatch):
    app = create_app()
    with TestClient(app) as client:
        game = finish_airborne(client, projection(create(client)))
        game_id = game["id"]
        assert game["activePlayer"] == "Player 2"
        assert command(
            client, game, "end-movement", board=board(game),
        ).status_code == 409

        repo = app.state.game_repository
        before = repo.load_game(game_id)
        with monkeypatch.context() as patch:
            patch.setattr(ScenarioPolicy, "predict", lambda *a: -1)
            invalid = command(client, game, "ppo/order")
            assert invalid.status_code == 409
            assert invalid.json()["code"] == "ppoPredictionInvalid"
        assert repo.load_game(game_id) == before
        key = str(uuid4())
        first = command(client, game, "ppo/order", key=key)
        pending = projection(first)
        replay = command(client, game, "ppo/order", key=key)
        assert replay.content == first.content
        assert command(client, game, "ppo/order").status_code == 409
        unit_id = first.json()["plan"]["unitId"]
        starting_ids = game["ppoTurn"]["pendingUnitIds"]
        assert len(pending["ppoTurn"]["pendingUnitIds"]) == 2
        unit = find_unit(pending, unit_id)
        slot = starting_ids.index(unit_id)
        repeated_action = slot * 324 + unit["row"] * 18 + unit["column"]
        with monkeypatch.context() as patch:
            patch.setattr(
                ScenarioPolicy, "predict", lambda *_: repeated_action,
            )
            repeated = command(client, pending, "ppo/order")
            assert repeated.status_code == 409
            assert repeated.json()["code"] == "ppoPredictionInvalid"

    with TestClient(create_app(repository=repo)) as client:
        game = projection(client.get(f"/games/{game_id}"))
        assert game == pending
        verify_complete_game(client, game)


def verify_complete_game(client, game):
    for _ in range(72):
        if game["gameStatus"]["state"] == "completed":
            break
        if game["activePlayer"] == "Player 1":
            game = finish_airborne(client, game)
        else:
            game = projection(command(client, game, "ppo/order"))
    assert game["turnNumber"] == game["turnLimit"] == 8
    assert game["gameStatus"]["state"] == "completed"
    assert game["gameStatus"]["reason"] == "objective_control"
    assert game["scores"] == {"Player 1": 0, "Player 2": 3}
    assert game["activePlayer"] is None
    assert game["ppoTurn"]["pendingUnitIds"] == []
    assert projection(client.get(f"/games/{game['id']}")) == game
    assert command(client, game, "ppo/order").status_code == 409


def test_empty_wehrmacht_phase_closes_without_prediction(monkeypatch):
    original = BrowserCrossroadsGame.create

    def with_undeployed_wehrmacht(*args, **kwargs):
        session = original(*args, **kwargs)
        game = session.game
        enemy_units = game.board.get_units_for_player(game.players[1])
        game.board.remove_units(enemy_units)
        return session

    def unexpected_prediction(*_args, **_kwargs):
        pytest.fail("PPO predicted for an empty turn")

    monkeypatch.setattr(BrowserCrossroadsGame, "create",
                        with_undeployed_wehrmacht)
    monkeypatch.setattr(ScenarioPolicy, "predict", unexpected_prediction)
    with TestClient(create_app()) as client:
        game = finish_airborne(client, projection(create(client)))
        assert game["ppoTurn"]["pendingUnitIds"] == []
        response = command(client, game, "ppo/order")
        game = projection(response)
        assert response.json()["plan"] is None
        assert game["activePlayer"] == "Player 1" and game["turnNumber"] == 2
