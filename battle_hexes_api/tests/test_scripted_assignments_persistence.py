"""Scripted assignments through creation, hydration and command commits."""

import json
import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from battle_agent_rl.scripted import ScriptedOpening
from battle_hexes_api.application import create_app
from battle_hexes_api.gamecreator import GameCreator
from battle_hexes_api.persistence import (
    CommandReceipt,
    GameStateCodec,
    SavedGameIncompatibleError,
    StoredGame,
    SystemClock,
    create_command_identity,
)
from battle_hexes_core.scenario.scenario_loader import ScenarioData


FIELD = "scripted_objective_assignments"
OVERFLOW_FIELD = "scripted_overflow_evaluated"


@pytest.fixture
def setup_game(monkeypatch):
    def setup(
        blue, groups=(), objectives=(0, 8), blocker=(11, 2),
        types=("human", "scripted"), opening=None, stacking_limit=None,
        fixed=(),
    ):
        hex_units = defaultdict(list)
        units = []
        for unit_id, faction, coords in [
            ("red", "red", blocker),
            *((unit_id, "blue", coords) for unit_id, coords in blue),
            *((unit_id, "blue", None) for _, _, _, ids in groups
              for unit_id in ids),
        ]:
            units.append({
                "id": unit_id, "name": unit_id, "faction": faction,
                "type": "Infantry", "attack": 1, "defense": 1,
                "movement": 0 if unit_id in fixed else 1,
            })
            if coords is not None:
                hex_units[coords].append(unit_id)
        scenario = ScenarioData.model_validate({
            "id": "assignment-fixture", "version": "1", "name": "Assignments",
            "description": "A board for exercising scripted objectives.",
            "board_size": (12, 3),
            "stacking_limit": stacking_limit,
            "factions": [
                {"id": "red", "name": "Red", "player": "Player 1",
                 "color": "#ff0000"},
                {"id": "blue", "name": "Blue", "player": "Player 2",
                 "color": "#0000ff"},
            ],
            "units": units,
            "hex_data": [
                {"coords": coords, "units": ids}
                for coords, ids in hex_units.items()
            ],
            "objectives": [
                {"coords": (row, 0), "points": 1, "type": "hold"}
                for row in objectives
            ],
            "reinforcements": [
                {"id": group, "arrival_turn": turn, "units": ids,
                 "entry_location": {"mode": "fixed", "coords": coords}}
                for group, turn, coords, ids in groups
            ],
        })
        monkeypatch.setattr(
            "battle_hexes_api.gamecreator.load_scenario",
            lambda _: scenario.to_core(),
        )
        monkeypatch.setattr(
            "battle_hexes_api.game_routes.load_scenario",
            lambda _: scenario.to_core(),
        )
        monkeypatch.setattr(
            "battle_hexes_api.command_adapters.serializers.load_scenario_data",
            lambda _: scenario,
        )
        openings = {
            seat: opening for seat, type_id in enumerate(types)
            if type_id == "scripted" and opening is not None
        }
        game = GameCreator.create_sample_game(
            scenario.id, types, scripted_openings=openings,
        )
        return game, GameStateCodec(scenario_loader=lambda _: scenario)

    return setup


def _snapshot(game, codec):
    now = SystemClock().now()
    return StoredGame(
        game_id=str(game.id), version=1, state_schema_version=1,
        scenario_id=game.scenario_id, scenario_version="1",
        state=codec.encode(game, scenario_version="1"),
        updated_at=now, expires_at=now + 600,
    )


def _seed(repository, snapshot):
    repository.create_game(snapshot, CommandReceipt(
        identity=create_command_identity("seed", "POST", "/games", None, {}),
        game_id=snapshot.game_id, game_version=1, status_code=200,
        content_type="application/json", response_body=b"{}",
        response_headers={},
        created_at=snapshot.updated_at, expires_at=snapshot.expires_at,
    ))


def _post_command(client, snapshot, command, payload=None, *, key=None):
    return client.post(
        f"/games/{snapshot.game_id}/{command}", json=payload,
        headers={
            "Idempotency-Key": key or command,
            "Expected-Game-Version": str(snapshot.version),
        },
    )


def _command(client, snapshot, command, payload=None, *, key=None):
    response = _post_command(client, snapshot, command, payload, key=key)
    assert response.status_code == 200, response.text
    return response.json()


def _end_turn_on_disk(game, codec):
    snapshot = _snapshot(game, codec)
    positions = [
        {"id": unit.id, "row": unit.row, "column": unit.column}
        for unit in game.board.get_units()
    ]
    with TestClient(create_app(codec=codec)) as client:
        repo = client.app.state.game_repository
        _seed(repo, snapshot)
        result = _command(client, snapshot, "end-turn", {"units": positions})
        saved = repo.load_game(snapshot.game_id)
        assert saved.version == snapshot.version + 1
        replay = _command(client, snapshot, "end-turn", {"units": positions})
        assert replay == result
        assert repo.load_game(snapshot.game_id) == saved
        return saved, codec.decode(saved)


def test_creation_and_reload_keep_independent_targets_after_displacement(
    setup_game,
):
    game, codec = setup_game(
        [("a", (3, 0)), ("b", (7, 0))], types=("scripted", "scripted"),
    )
    first, second = game.players
    assert first.objective_assignments() == {"red": (8, 0)}
    expected = {"a": (0, 0), "b": (8, 0)}
    assert second.objective_assignments() == expected
    game.board.get_unit_by_id("a").set_coords(7, 0)
    game.board.get_unit_by_id("b").set_coords(1, 0)

    snapshot = _snapshot(game, codec)
    restored = codec.decode(snapshot)

    assert codec.encode(restored, scenario_version="1") == snapshot.state
    assert restored.players[1].objective_assignments() == expected
    plans = restored.players[1].movement()
    assert [(p.unit.id, p.path[-1].row) for p in plans] == [("a", 6), ("b", 2)]


def test_legacy_fixed_targets_are_repaired_without_changing_mobile_targets(
    setup_game,
):
    game, codec = setup_game(
        [("guard", (0, 0)), ("bunker", (3, 0)), ("mobile", (1, 0))],
        fixed=("guard", "bunker"),
    )
    expected = {"guard": (0, 0), "mobile": (8, 0)}
    assert game.players[1].objective_assignments() == expected

    snapshot = _snapshot(game, codec)
    restored = codec.decode(snapshot)
    assert restored.players[1].objective_assignments() == expected
    state = json.loads(snapshot.state)
    state[FIELD] = [
        {"unit_id": "guard", "row": 8, "column": 0},
        {"unit_id": "bunker", "row": 8, "column": 0},
        {"unit_id": "mobile", "row": 0, "column": 0},
    ]
    legacy = replace(snapshot, state=json.dumps(state).encode())
    restored = codec.decode(legacy)
    assert restored.players[1].objective_assignments() == {
        "guard": (0, 0), "mobile": (0, 0),
    }


def test_fixed_reinforcements_hold_at_entry_and_count_toward_balance(
    setup_game,
):
    game, codec = setup_game(
        [], groups=[
            ("mixed", 2, (0, 0), ["a-mobile", "z-guard"]),
            ("bunker", 2, (4, 0), ["fixed-away"]),
        ],
        fixed=("z-guard", "fixed-away"),
    )
    game.next_player()
    game.current_phase = "end_turn"
    _, restored = _end_turn_on_disk(game, codec)

    assert restored.players[1].objective_assignments() == {
        "z-guard": (0, 0), "a-mobile": (8, 0),
    }
    assert restored.board.get_unit_by_id("fixed-away").get_coords() == (4, 0)


def test_losses_leave_only_surviving_targets_in_the_save(setup_game):
    game, codec = setup_game([
        ("a", (0, 0)), ("b", (1, 0)), ("c", (7, 0)), ("d", (8, 0)),
    ])
    game.board.remove_units(game.board.get_unit_by_id(i) for i in ("a", "b"))
    game.board.get_unit_by_id("c").set_coords(2, 0)

    snapshot = _snapshot(game, codec)
    restored = codec.decode(snapshot)

    assert restored.players[1].objective_assignments() == {
        "c": (8, 0), "d": (8, 0),
    }
    records = json.loads(snapshot.state)[FIELD]
    assert [r["unit_id"] for r in records] == ["c", "d"]


def test_groups_commit_sequential_assignments_even_for_the_inactive_seat(
    setup_game,
):
    game, codec = setup_game(
        [(f"initial{i}", (row, 0))
         for i, row in enumerate([0, 0, 4, 4, 8, 8])],
        groups=[
            ("first", 2, (2, 0), ["r3", "r2", "r1"]),
            ("second", 2, (6, 0), ["r0"]),
        ],
        objectives=(0, 4, 8),
    )
    game.board.remove_units(
        game.board.get_unit_by_id(f"initial{i}") for i in (3, 4, 5)
    )
    game.board.get_unit_by_id("initial2").set_coords(9, 0)
    game.next_player()
    game.current_phase = "end_turn"

    saved, restored = _end_turn_on_disk(game, codec)

    assert restored.current_player is restored.players[0]
    assert restored.players[1].objective_assignments() == {
        "initial0": (0, 0), "initial1": (0, 0), "initial2": (4, 0),
        "r0": (4, 0), "r1": (8, 0), "r2": (4, 0), "r3": (8, 0),
    }
    assert [a["unit_id"] for a in json.loads(saved.state)[FIELD]] == [
        "initial0", "initial1", "initial2", "r0", "r1", "r2", "r3",
    ]


def test_turn_one_arrival_is_in_initial_balance_but_blocked_retry_is_not(
    setup_game,
):
    game, codec = setup_game(
        [("a", (4, 0))], blocker=(2, 1), objectives=(0, 10),
        groups=[
            ("immediate", 1, (1, 0), ["initial"]),
            ("blocked", 1, (2, 1), ["delayed"]),
            ("future", 4, (6, 0), ["pending"]),
        ],
    )
    expected = {"a": (10, 0), "initial": (0, 0)}
    assert game.players[1].objective_assignments() == expected

    game.board.get_unit_by_id("red").set_coords(11, 2)
    game.next_player()
    game.current_phase = "end_turn"
    _, restored = _end_turn_on_disk(game, codec)

    assert restored.players[1].objective_assignments() == {
        **expected, "delayed": (0, 0),
    }
    history = restored.reinforcements_deployer.game_log
    assert [event.outcome for event in history] == [
        "arrived", "blocked", "arrived",
    ]


def test_legacy_save_seeds_from_restored_positions_without_writing_on_read(
    setup_game,
):
    game, codec = setup_game(
        [("a", (3, 0))], groups=[
            ("immediate", 1, (7, 0), ["arrived"]),
            ("future", 3, (5, 0), ["pending"]),
        ],
    )
    game.board.get_unit_by_id("a").set_coords(7, 0)
    game.board.get_unit_by_id("arrived").set_coords(1, 0)
    game.next_player()
    snapshot = _snapshot(game, codec)
    document = json.loads(snapshot.state)
    del document[FIELD]
    legacy = replace(snapshot, state=json.dumps(document).encode())

    with TestClient(create_app(codec=codec)) as client:
        repo = client.app.state.game_repository
        _seed(repo, legacy)
        expected = {"a": (8, 0), "arrived": (0, 0)}
        for _ in range(2):
            response = client.get(f"/games/{legacy.game_id}")
            assert response.status_code == 200
            assert response.json()["gameVersion"] == legacy.version
            assert "scriptedObjectiveAssignments" not in response.json()
            assert repo.load_game(legacy.game_id) == legacy
            assert codec.decode(legacy).players[1].objective_assignments() == (
                expected
            )

        _command(client, legacy, "movement")
        saved = repo.load_game(legacy.game_id)
        assert saved.version == legacy.version + 1
        assert json.loads(saved.state)[FIELD] == [
            {"unit_id": "a", "row": 8, "column": 0},
            {"unit_id": "arrived", "row": 0, "column": 0},
        ]


@pytest.mark.parametrize("records", [
    None, [], [("a", 0), ("a", 8)], [("pending", 0)], [("red", 0)], [("a", 1)],
])
def test_present_invalid_assignment_never_falls_back(setup_game, records):
    game, codec = setup_game(
        [("a", (3, 0))], groups=[("future", 3, (5, 0), ["pending"])],
    )
    snapshot = _snapshot(game, codec)
    document = json.loads(snapshot.state)
    document[FIELD] = None if records is None else [
        {"unit_id": unit_id, "row": row, "column": 0}
        for unit_id, row in records
    ]
    corrupt = replace(snapshot, state=json.dumps(document).encode())

    with pytest.raises(SavedGameIncompatibleError):
        codec.decode(corrupt)


def test_non_scripted_game_omits_and_rejects_assignment_field(setup_game):
    game, codec = setup_game([("a", (3, 0))], types=("human", "human"))
    snapshot = _snapshot(game, codec)
    document = json.loads(snapshot.state)
    assert FIELD not in document
    assert codec.encode(codec.decode(snapshot), scenario_version="1") == (
        snapshot.state
    )

    document[FIELD] = []
    with pytest.raises(SavedGameIncompatibleError):
        codec.decode(replace(snapshot, state=json.dumps(document).encode()))


@pytest.mark.parametrize("objectives", [(), (0, 8)])
def test_initially_empty_side_loads_and_handles_first_arrival(
    setup_game, objectives, monkeypatch,
):
    monkeypatch.setattr("battle_agent_rl.scripted.opening.randbits",
                        lambda _: pytest.fail("requested entropy"))
    game, codec = setup_game(
        [], groups=[("first", 2, (4, 0), ["reserve"])], objectives=objectives,
        opening=ScriptedOpening(mode="randomized"),
    )
    snapshot = _snapshot(game, codec)
    assert json.loads(snapshot.state)[FIELD] == []
    restored = codec.decode(snapshot)
    restored.next_player()
    restored.next_player()
    reloaded = codec.decode(_snapshot(restored, codec))
    scripted = reloaded.players[1]

    assert scripted.objective_assignments() == (
        {"reserve": (0, 0)} if objectives else {}
    )
    if not objectives:
        assert scripted.movement() == []


def test_randomized_start_uses_turn_one_arrivals_and_later_keeps_targets(
    setup_game, monkeypatch, caplog,
):
    logger = "uvicorn.error.scripted_reinforcements"
    caplog.set_level(logging.INFO, logger=logger)

    def last_rank(stop):
        assert stop == 9  # Three active units, three objectives.
        return stop - 1

    monkeypatch.setattr("battle_agent_rl.scripted.opening.Random",
                        lambda _: SimpleNamespace(randrange=last_rank))
    game, codec = setup_game(
        [("a", (1, 0)), ("b", (3, 0))], objectives=(0, 4, 8),
        blocker=(8, 0),
        groups=[
            ("immediate", 1, (7, 0), ["turn-one"]),
            ("blocked", 1, (8, 0), ["delayed"]),
            ("future", 4, (9, 0), ["pending"]),
        ],
        opening=ScriptedOpening(mode="randomized", balanced_probability=0),
    )
    assert game.players[1].objective_assignments() == dict.fromkeys(
        ("a", "b", "turn-one"), (0, 0),
    )
    assert not any(record.name == logger for record in caplog.records)
    monkeypatch.setattr(
        "battle_agent_rl.scripted.opening.sample_objective_quotas",
        lambda *args: pytest.fail("rerolled the starting quotas"),
    )

    game.board.remove_units(game.board.get_unit_by_id("b"))
    game.board.get_unit_by_id("a").set_coords(10, 0)
    game.board.get_unit_by_id("red").set_coords(0, 0)
    game.next_player()
    game.current_phase = "end_turn"
    saved, restored = _end_turn_on_disk(game, codec)

    expected = {"a": (0, 0), "turn-one": (0, 0), "delayed": (8, 0)}
    assert restored.players[1].objective_assignments() == expected
    assert [a["unit_id"] for a in json.loads(saved.state)[FIELD]] == [
        "a", "delayed", "turn-one",
    ]
    logs = [record for record in caplog.records if record.name == logger]
    assert len(logs) == 1
    assert logs[0].levelno == logging.INFO
    assert str(restored.id) in logs[0].getMessage()
    assert logs[0].args[-1] == {"delayed": (8, 0)}


def test_randomized_balanced_rank_differs_from_legacy_and_baseline(
    setup_game, monkeypatch,
):
    monkeypatch.setattr(
        "battle_agent_rl.scripted.opening.Random",
        lambda _: SimpleNamespace(randrange=lambda stop: stop - 1),
    )
    units = [(str(i), (row, 0)) for i, row in enumerate((0, 5, 5, 10, 10))]
    opening = ScriptedOpening(mode="randomized", balanced_probability=1)
    game, codec = setup_game(units, objectives=(0, 5, 10), opening=opening)
    assert tuple(game.players[1].objective_assignment_counts().values()) == (
        2, 2, 1,
    )
    snapshot = _snapshot(game, codec)
    document = json.loads(snapshot.state)
    del document[FIELD]
    legacy = replace(snapshot, state=json.dumps(document).encode())
    monkeypatch.setattr(
        "battle_agent_rl.scripted.opening.sample_objective_quotas",
        lambda *args: pytest.fail("legacy or deterministic mode sampled"),
    )
    baseline, _ = setup_game(
        units, objectives=(0, 5, 10), opening=ScriptedOpening(),
    )
    for restored in [baseline, codec.decode(legacy), codec.decode(legacy)]:
        assert restored.players[1].objective_assignments() == dict(units)


def test_randomized_deployed_side_with_no_objectives_skips_sampling(
    setup_game, monkeypatch,
):
    monkeypatch.setattr(
        "battle_agent_rl.scripted.opening.sample_objective_quotas",
        lambda *args: pytest.fail("sampled an opening with no objectives"),
    )
    game, codec = setup_game(
        [("a", (1, 0))], objectives=(),
        opening=ScriptedOpening(mode="randomized"),
    )
    assert game.players[1].movement() == []
    assert json.loads(_snapshot(game, codec).state)[FIELD] == []


def _overflow_game(setup_game, *, with_slot=False, two_scripted=False):
    units = [
        ("holder1", (0, 0)), ("holder2", (int(with_slot), 0)),
        ("mover", (3, 0)), ("runner", (5, 0)),
    ]
    first_type = "scripted" if two_scripted else "human"
    game, codec = setup_game(
        units, stacking_limit=2, types=(first_type, "scripted"),
    )
    opening = dict.fromkeys((unit_id for unit_id, _ in units), (0, 0))
    game.players[1].restore_objective_assignments(opening)
    if not two_scripted:
        game.next_player()
    return game, codec, opening


@pytest.mark.parametrize("legacy", [False, True])
def test_overflow_runs_on_first_command_and_round_trips(setup_game, legacy):
    game, codec, opening = _overflow_game(setup_game)
    snapshot = _snapshot(game, codec)
    raw = json.loads(snapshot.state)
    assert raw[OVERFLOW_FIELD] is False
    if legacy:
        del raw[OVERFLOW_FIELD]
        snapshot = replace(snapshot, state=json.dumps(raw).encode())

    with TestClient(create_app(codec=codec)) as client:
        repo = client.app.state.game_repository
        _seed(repo, snapshot)
        response = client.get(f"/games/{snapshot.game_id}")
        assert response.json()["gameVersion"] == snapshot.version
        assert repo.load_game(snapshot.game_id) == snapshot
        assert codec.decode(snapshot).players[1].objective_assignments() == (
            opening
        )

        result = _command(client, snapshot, "movement")
        saved = repo.load_game(snapshot.game_id)
        assert json.loads(saved.state)[OVERFLOW_FIELD] is True
        assert "scriptedOverflowEvaluated" not in result["game"]
        destinations = {
            p["unitId"]: p["path"][-1]["row"] for p in result["plans"]
        }
        assert destinations == {"mover": 4, "runner": 6}
        restored = codec.decode(saved)
        assert restored.players[1].objective_assignments() == {
            **opening, "mover": (8, 0), "runner": (8, 0),
        }
        assert codec.encode(restored, scenario_version="1") == saved.state


def test_overflow_noop_is_saved_and_not_repeated_after_restart(setup_game):
    game, codec, opening = _overflow_game(setup_game, with_slot=True)
    start = _snapshot(game, codec)
    with TestClient(create_app(codec=codec)) as client:
        repo = client.app.state.game_repository
        _seed(repo, start)
        first = _command(client, start, "movement")
        filled = repo.load_game(start.game_id)
        restored = codec.decode(filled)
        assert len(restored.board.get_units_at(0, 0)) == 2
        assert restored.players[1].objective_assignments() == opening
        assert json.loads(filled.state)[OVERFLOW_FIELD] is True

    with TestClient(create_app(codec=codec, repository=repo)) as client:
        assert _command(client, start, "movement") == first
        assert repo.load_game(start.game_id) == filled
        _command(client, filled, "movement", key="same-phase")
        moved = repo.load_game(start.game_id)
        scripted = codec.decode(moved).players[1]
        assert scripted.objective_assignments() == opening
        assert json.loads(moved.state)[OVERFLOW_FIELD] is True
        _command(client, moved, "end-movement", {"units": []})
        closing = repo.load_game(start.game_id)
        _command(client, closing, "end-turn", {"units": []})
        opponent = repo.load_game(start.game_id)
        _command(client, opponent, "end-turn", {"units": []}, key="handoff")
        next_phase = repo.load_game(start.game_id)
        assert json.loads(next_phase.state)[OVERFLOW_FIELD] is False
        _command(client, next_phase, "movement", key="next-phase")
        saved = repo.load_game(start.game_id)
        assert codec.decode(saved).players[1].objective_assignments() == {
            **opening, "mover": (8, 0), "runner": (8, 0),
        }


def test_empty_end_movement_saves_redirects_and_replay_is_silent(
    setup_game, caplog,
):
    game, codec, opening = _overflow_game(setup_game)
    start = _snapshot(game, codec)
    log_name = "uvicorn.error.scripted_overflow"
    caplog.set_level(logging.INFO, logger=log_name)
    with TestClient(create_app(codec=codec)) as client:
        repo = client.app.state.game_repository
        _seed(repo, start)
        first = _command(client, start, "end-movement", {"units": []})
        saved = repo.load_game(start.game_id)
        assert saved.version == start.version + 1
        assert first["plans"] == []
        document = json.loads(saved.state)
        assert document["current_phase"] == "end_turn"
        assert OVERFLOW_FIELD not in document
        assert document["units"] == json.loads(start.state)["units"]
        assert codec.decode(saved).players[1].objective_assignments() == {
            **opening, "mover": (8, 0), "runner": (8, 0),
        }

    with TestClient(create_app(codec=codec, repository=repo)) as client:
        assert _command(client, start, "end-movement", {"units": []}) == first
        assert repo.load_game(start.game_id) == saved
    records = [record for record in caplog.records if record.name == log_name]
    assert [record.levelno for record in records] == [logging.INFO] * 2
    assert all(unit_id in record.getMessage()
               for unit_id, record in zip(("mover", "runner"), records))


def test_handoff_resets_overflow_guard_and_racing_commands_commit_once(
    setup_game, monkeypatch,
):
    game, codec, opening = _overflow_game(setup_game, two_scripted=True)
    start = _snapshot(game, codec)
    with TestClient(create_app(codec=codec)) as client:
        repo = client.app.state.game_repository
        _seed(repo, start)
        _command(client, start, "movement")
        moved = repo.load_game(start.game_id)
        inactive = codec.decode(moved).players[1]
        assert inactive.objective_assignments() == opening
        assert json.loads(moved.state)[OVERFLOW_FIELD] is True
        _command(client, moved, "end-movement", {"units": []})
        closed = repo.load_game(start.game_id)
        _command(client, closed, "end-turn", {"units": []})
        handed_off = repo.load_game(start.game_id)
        doc = json.loads(handed_off.state)
        assert doc["turn_number"] == 1
        assert doc[OVERFLOW_FIELD] is False

        barrier = Barrier(2, timeout=10)
        commit = repo.commit_command

        def simultaneous_commit(*args):
            barrier.wait()
            return commit(*args)

        with monkeypatch.context() as patch:
            patch.setattr(repo, "commit_command", simultaneous_commit)
            with ThreadPoolExecutor(max_workers=2) as pool:
                requests = [
                    pool.submit(_command, client, handed_off, "movement",
                                key="matching") for _ in range(2)
                ]
                assert requests[0].result() == requests[1].result()
        saved = repo.load_game(start.game_id)
        assert saved.version == handed_off.version + 1
        assert json.loads(saved.state)[OVERFLOW_FIELD] is True
        assert codec.decode(saved).players[1].objective_assignments() == {
            **opening, "mover": (8, 0), "runner": (8, 0),
        }
        stale = _post_command(client, handed_off, "movement", key="stale")
        assert stale.status_code == 409
        assert repo.load_game(start.game_id) == saved


@pytest.mark.parametrize(("phase", "scripted_active", "marker"), [
    ("movement", True, None), ("movement", True, "false"),
    ("movement", True, 1), ("movement", False, False),
    ("end_turn", True, True),
])
def test_overflow_marker_validates_type_and_active_phase(
    setup_game, phase, scripted_active, marker,
):
    game, codec, _ = _overflow_game(setup_game)
    if not scripted_active:
        game.next_player()
    game.current_phase = phase
    snapshot = _snapshot(game, codec)
    raw = json.loads(snapshot.state)
    if not scripted_active or phase != "movement":
        assert OVERFLOW_FIELD not in raw
    raw[OVERFLOW_FIELD] = marker
    with pytest.raises(SavedGameIncompatibleError):
        codec.decode(replace(snapshot, state=json.dumps(raw).encode()))


@pytest.mark.parametrize(("blue", "objectives", "groups"), [
    ([("unit", (3, 0))], (), ()),
    ([], (0, 8), [("future", 2, (4, 0), ["reserve"])]),
])
def test_overflow_no_units_or_objectives_preserves_phase_flow(
    setup_game, blue, objectives, groups,
):
    game, codec = setup_game(blue, objectives=objectives, groups=groups,
                             stacking_limit=2)
    game.next_player()
    start = _snapshot(game, codec)
    with TestClient(create_app(codec=codec)) as client:
        repo = client.app.state.game_repository
        _seed(repo, start)
        assert _command(client, start, "movement")["plans"] == []
        moved = repo.load_game(start.game_id)
        assert json.loads(moved.state)[OVERFLOW_FIELD] is True
        _command(client, moved, "end-movement", {"units": []})
        raw = json.loads(repo.load_game(start.game_id).state)
        assert raw[FIELD] == []
        assert raw["current_phase"] == "end_turn"
        assert OVERFLOW_FIELD not in raw
