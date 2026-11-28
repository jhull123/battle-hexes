import logging
import random
from itertools import product
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from battle_agent_rl.scripted import ScriptedOpening, ScriptedPlayer
from battle_hexes_api.application import create_app
from battle_hexes_api.gamecreator import GameCreator
from battle_hexes_core.game.board import Board


CROSSROADS = "d_day_crossroads"
OBJECTIVES = ((2, 3), (3, 15), (6, 9))
OPENING_RNG = "battle_agent_rl.scripted.opening.Random"
OPENING_LOGGER = "uvicorn.error.scripted_opening"


def _force_crossroads_split(monkeypatch, quotas):
    unbalanced = [
        v for v in product(range(7), repeat=3)
        if sum(v) == 6 and v != (2, 2, 2)
    ]
    rank = unbalanced.index(quotas)

    def draw(stop):
        if stop == 2:
            return 1  # Select the unbalanced family at the default 50%.
        assert stop == len(unbalanced)
        return rank

    monkeypatch.setattr(
        OPENING_RNG, lambda _: SimpleNamespace(randrange=draw),
    )


@pytest.mark.parametrize(("quotas", "target"), list(zip(
    [(6, 0, 0), (0, 6, 0), (0, 0, 6)], OBJECTIVES,
)))
def test_crossroads_all_in_preview_keeps_targets_and_movement_legal(
    monkeypatch, quotas, target,
):
    _force_crossroads_split(monkeypatch, quotas)
    game = GameCreator.create_sample_game(
        CROSSROADS, ["scripted", "human"],
        scripted_openings={0: ScriptedOpening(mode="randomized")}, seed=0,
    )
    player = game.players[0]
    units = sorted(game.board.get_units_for_player(player), key=lambda u: u.id)
    expected = {unit.id: target for unit in units}
    assert len(expected) == 6
    assert player.objective_assignments() == expected
    assert game.board.stacking_limit == 2

    # Make the open objective full; the other two already have enemy units.
    if target == OBJECTIVES[0]:
        for unit in units[:2]:
            unit.set_coords(*target)
    row, column = target
    adjacent = units[2]
    adjacent.set_coords(row, column - 1)
    target_hex = game.board.get_hex(*target)

    plans = player.movement()
    assert all(plan.unit is not adjacent for plan in plans)
    assert all(target_hex not in plan.path for plan in plans)
    assert all(
        Board.hex_distance(plan.path[-1], target_hex)
        < Board.hex_distance(plan.path[0], target_hex)
        for plan in plans
    )
    assert player.objective_assignments() == expected


def test_crossroads_redirects_all_four_overflow_units_next_phase(monkeypatch):
    _force_crossroads_split(monkeypatch, (6, 0, 0))
    game = GameCreator.create_sample_game(
        CROSSROADS, ["scripted", "human"],
        scripted_openings={0: ScriptedOpening(mode="randomized")}, seed=0,
    )
    player = game.current_player
    board = game.board
    units = sorted(board.get_units_for_player(player), key=lambda u: u.id)
    target, *alternatives = OBJECTIVES
    units[0].set_coords(*target)
    units[1].set_coords(2, 2)
    opening = dict.fromkeys((unit.id for unit in units), target)

    game.prepare_movement_phase()
    game.apply_movement_plans(player.movement())
    assert {unit.id for unit in board.get_units_at(*target)} == {
        unit.id for unit in units[:2]
    }
    assert player.objective_assignments() == opening

    game.next_player()
    game.next_player()
    assert player.objective_assignments() == opening
    target_hex = board.get_hex(*target)
    assert any(
        Board.hex_distance(target_hex, board.get_hex(*unit.get_coords())) > 1
        for unit in units[2:]
    )
    game.prepare_movement_phase()
    assignments = player.objective_assignments()
    assert [assignments[unit.id] for unit in units[:2]] == [target, target]
    assert all(assignments[unit.id] in alternatives for unit in units[2:])
    assert tuple(player.objective_assignment_counts().values()) == (2, 2, 2)

    plans = player.movement()
    assert plans
    for plan in plans:
        assert plan.unit not in units[:2]
        destination = board.get_hex(*assignments[plan.unit.id])
        assert Board.hex_distance(plan.path[-1], destination) < (
            Board.hex_distance(plan.path[0], destination)
        )
        assert all(
            player.owns(occupant) for hex_ in plan.path
            for occupant in board.get_units_at(hex_.row, hex_.column)
        )


@pytest.mark.parametrize(("mode", "probability", "expected_counts"), [
    ("deterministic", 0.5, (1, 1, 1)),
    ("randomized", 1, (1, 1, 1)),
    ("randomized", 0, (2, 0, 1)),
])
def test_crossroads_fixed_german_defender_holds_its_own_objective(
    mode, probability, expected_counts,
):
    game = GameCreator.create_sample_game(
        CROSSROADS, ["human", "scripted"],
        scripted_openings={1: ScriptedOpening(mode, probability)}, seed=3,
    )
    player = game.players[1]
    defender = "Crossroads Feldwache"
    assert player.objective_assignments()[defender] == (6, 9)
    assert tuple(player.objective_assignment_counts().values()) == (
        expected_counts
    )
    assert all(plan.unit.id != defender for plan in player.movement())


def test_seeded_factory_reproduces_both_sides_without_using_game_rng(
    monkeypatch,
):
    def unexpected_draw(*args):
        pytest.fail("opening used shared combat or defensive-fire randomness")

    monkeypatch.setattr(random, "random", unexpected_draw)
    opening = ScriptedOpening(mode="randomized")
    previous_state = random.getstate()
    snapshots = []
    game_ids = []
    try:
        for shared_seed, types in (
            (17, ["scripted", "scripted"]),
            (91, ["scripted", "scripted"]),
            (52, ["human", "scripted"]),
        ):
            state = random.Random(shared_seed).getstate()
            random.setstate(state)
            openings = {
                seat: opening for seat, type_id in enumerate(types)
                if type_id == "scripted"
            }
            game = GameCreator.create_sample_game(
                CROSSROADS, types, scripted_openings=openings, seed=0,
            )
            assert random.getstate() == state
            game_ids.append(game.id)
            snapshots.append([p.objective_assignments() for p in game.players
                              if isinstance(p, ScriptedPlayer)])
    finally:
        random.setstate(previous_state)

    assert len(set(game_ids)) == 3
    assert snapshots[0] == snapshots[1]
    assert list(map(len, snapshots[0])) == [6, 3]
    assert snapshots[2] == snapshots[0][1:]


def test_factory_uses_each_seats_own_mode_and_probability(caplog):
    types = ["scripted", "scripted"]
    caplog.set_level(logging.INFO, logger=OPENING_LOGGER)
    openings = {1: ScriptedOpening(mode="randomized", balanced_probability=0)}
    mixed = GameCreator.create_sample_game(
        CROSSROADS, types, scripted_openings=openings, seed=0,
    )
    assert tuple(mixed.players[0].objective_assignment_counts().values()) == (
        2, 2, 2,
    )
    assert tuple(mixed.players[1].objective_assignment_counts().values()) != (
        1, 1, 1,
    )
    mixed_modes = [
        record.args[2] for record in caplog.records
        if record.name == OPENING_LOGGER
    ]
    assert mixed_modes == ["deterministic", "randomized"]

    openings[0] = ScriptedOpening(mode="randomized", balanced_probability=1)
    randomized = GameCreator.create_sample_game(
        CROSSROADS, types, scripted_openings=openings, seed=0,
    )
    assert randomized.players[0].objective_assignments() == (
        mixed.players[0].objective_assignments()
    )
    assert randomized.players[1].objective_assignments() == (
        mixed.players[1].objective_assignments()
    )


@pytest.mark.parametrize("seed", [True, False, 2.0, "0"])
def test_factory_rejects_invalid_game_seed(seed):
    with pytest.raises(ValueError, match="seed"):
        GameCreator.create_sample_game(CROSSROADS, ["scripted", "human"],
                                       seed=seed)


@pytest.mark.parametrize("seat", [-1, True, 1, 2])
def test_factory_rejects_options_for_invalid_or_non_scripted_seats(seat):
    with pytest.raises(ValueError, match="scripted seat"):
        GameCreator.create_sample_game(
            CROSSROADS, ["scripted", "human"],
            scripted_openings={seat: ScriptedOpening()},
        )


def test_browser_creation_randomizes_and_replay_reuses_the_committed_opening(
    monkeypatch, caplog,
):
    _force_crossroads_split(monkeypatch, (6, 0, 0))
    request = {
        "headers": {"Idempotency-Key": "randomized-opening"},
        "json": {"scenarioId": CROSSROADS,
                 "playerTypes": ["scripted", "human"]},
    }

    caplog.set_level(logging.INFO, logger=OPENING_LOGGER)
    with TestClient(create_app()) as client:
        state = client.app.state
        created = client.post("/games", **request)
        assert created.status_code == 200, created.text
        game_id = created.json()["id"]
        first = state.game_repository.load_game(game_id)

        def unexpected_draw(*args):
            pytest.fail("restoring or replaying the game sampled an opening")

        monkeypatch.setattr(
            "battle_agent_rl.scripted.opening.sample_objective_quotas",
            unexpected_draw,
        )
        assert client.post("/games", **request).content == created.content
        assert state.game_repository.load_game(game_id) == first
        assert client.get(f"/games/{game_id}").status_code == 200
        restored = state.game_state_codec.decode(first)
        expected = restored.players[0].objective_assignments()
        assert len(expected) == 6 and set(expected.values()) == {OBJECTIVES[0]}

        path = f"/games/{game_id}/movement"
        headers = {"Idempotency-Key": "move", "Expected-Game-Version": "1"}
        moved = client.post(path, headers=headers)
        assert moved.status_code == 200, moved.text
        second = state.game_repository.load_game(game_id)
        assert second.version == 2
        assert client.post(path, headers=headers).content == moved.content
        assert state.game_repository.load_game(game_id) == second
        restored = state.game_state_codec.decode(second)
        assert restored.players[0].objective_assignments() == expected

    logs = [record for record in caplog.records
            if record.name == OPENING_LOGGER]
    assert [record.levelno for record in logs] == [logging.INFO]
    assert "mode=randomized split=6/0/0 assignments=" in logs[0].getMessage()
    assert logs[0].args[-1] == dict(zip(OBJECTIVES, (6, 0, 0)))
