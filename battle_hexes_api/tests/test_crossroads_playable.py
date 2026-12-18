"""Crossroads through the public versioned commands and game codec."""

from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from battle_agent_rl.ppo.crossroads_game import CrossroadsGame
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
    (SCENARIO, ("scripted", PPO_TYPE)),
    ("elim_1", MATCHUP),
    ("ppo_9x9_experimental", ("ppo-9x9-experimental", "human")),
])
def test_unsupported_new_games_are_rejected(scenario, players):
    with TestClient(create_app()) as client:
        assert create(client, scenario, players).status_code == 422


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


def test_airborne_orders_resume_and_leave_movement_open():
    app = create_app()
    with TestClient(app) as client:
        catalog = {row["id"] for row in client.get("/player-types").json()}
        assert PPO_TYPE in catalog and "ppo-9x9-experimental" not in catalog
        game = projection(create(client))
        game_id = game["id"]
        assert game["scenarioVersion"] == "1"
        assert game["activePlayer"] == "Player 1"
        assert game["ppoTurn"]["pendingUnitIds"] == []
        initial_human = game["humanPendingUnitIds"]
        assert len(initial_human) == 6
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

        unit_id = initial_human[0]
        game = projection(command(
            client, game, "move",
            board={**board(game), "orderedUnitId": unit_id},
        ))
        assert game["humanPendingUnitIds"] == initial_human[1:]
        repo = app.state.game_repository

    with TestClient(create_app(repository=repo)) as client:
        assert projection(client.get(f"/games/{game_id}")) == game
        used = {**board(game), "orderedUnitId": unit_id}
        assert command(client, game, "move", board=used).status_code == 409
        for pending_id in initial_human[1:]:
            game = projection(command(
                client, game, "move",
                board={**board(game), "orderedUnitId": pending_id},
            ))
        assert game["currentPhase"] == "movement"
        assert game["activePlayer"] == "Player 1"
        assert game["humanPendingUnitIds"] == []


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
        assert unit_id in game["ppoTurn"]["pendingUnitIds"]
        assert len(pending["ppoTurn"]["pendingUnitIds"]) == 2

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
    original = CrossroadsGame.create

    def with_undeployed_wehrmacht(*args, **kwargs):
        session = original(*args, **kwargs)
        game = session.game
        enemy_units = game.board.get_units_for_player(game.players[1])
        game.board.remove_units(enemy_units)
        return session

    def unexpected_prediction(*_args, **_kwargs):
        pytest.fail("PPO predicted for an empty turn")

    monkeypatch.setattr(CrossroadsGame, "create", with_undeployed_wehrmacht)
    monkeypatch.setattr(ScenarioPolicy, "predict", unexpected_prediction)
    with TestClient(create_app()) as client:
        game = finish_airborne(client, projection(create(client)))
        assert game["ppoTurn"]["pendingUnitIds"] == []
        response = command(client, game, "ppo/order")
        game = projection(response)
        assert response.json()["plan"] is None
        assert game["activePlayer"] == "Player 1" and game["turnNumber"] == 2
