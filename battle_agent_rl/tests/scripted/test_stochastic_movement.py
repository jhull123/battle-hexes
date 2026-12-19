from random import Random
from unittest.mock import Mock, call

import pytest

from battle_agent_rl.scripted import (
    ScriptedGameOpening, ScriptedOpening, ScriptedPlayer,
)
from battle_hexes_core.game.game import Game

from .board_helpers import add_unit, destinations, hex_coords, setup_board


@pytest.mark.parametrize("epsilon", [
    True, False, "0.5", None, float("nan"), float("inf"), -float("inf"),
    -0.01, 1.01, 10**400,
])
def test_rejects_invalid_epsilon(epsilon):
    with pytest.raises(ValueError, match="Epsilon"):
        ScriptedPlayer("Scripted", epsilon=epsilon)


@pytest.mark.parametrize("options", [{}, {"epsilon": 0}])
def test_zero_epsilon_keeps_seeded_scripted_orders_and_assignments(options):
    rng = Mock(spec=Random)
    opening = ScriptedGameOpening(17).for_seat(
        0, ScriptedOpening("randomized", 1),
    )
    board, player, enemy = setup_board(
        6, 1, [(0, 0), (5, 0)], opening_sampler=opening, movement_rng=rng,
        **options,
    )
    left = add_unit(board, player, "a", (1, 0))
    right = add_unit(board, player, "b", (4, 0))
    Game([player, enemy], board)

    assert player.objective_assignments() == {"a": (0, 0), "b": (5, 0)}
    plans = player.movement()
    assert [list(map(hex_coords, plan.path)) for plan in plans] == [
        [(1, 0), (0, 0)], [(4, 0), (5, 0)],
    ]
    assert [player.live_destination(unit) for unit in (left, right)] == [
        (0, 0), (5, 0),
    ]
    assert not rng.mock_calls


def test_default_movement_rng_is_lazy_and_private(monkeypatch):
    first_rng, second_rng = Mock(spec=Random), Mock(spec=Random)
    first_rng.randrange.return_value = 0
    second_rng.randrange.return_value = 1
    factory = Mock(side_effect=[first_rng, second_rng])
    monkeypatch.setattr("battle_agent_rl.scripted.scripted.Random", factory)

    def setup_player(**options):
        board, player, enemy = setup_board(2, 1, [(1, 0)], **options)
        mover = add_unit(board, player, "mover", (0, 0))
        Game([player, enemy], board)
        return player, mover

    scripted, scripted_unit = setup_player()
    first, first_unit = setup_player(epsilon=1)
    second, second_unit = setup_player(epsilon=1)
    assert scripted.live_destination(scripted_unit) == (1, 0)
    assert destinations(scripted.movement()) == [("mover", (1, 0))]
    factory.assert_not_called()

    assert first.live_destination(first_unit) == (0, 0)
    assert second.live_destination(second_unit) == (1, 0)
    assert first.live_destination(first_unit) == (0, 0)
    assert factory.call_count == 2


@pytest.mark.parametrize("index", range(3))
def test_full_epsilon_samples_each_legal_destination_in_coordinate_order(
    index,
):
    rng = Mock(spec=Random)
    rng.randrange.return_value = index
    board, player, enemy = setup_board(
        5, 1, [(0, 0)], epsilon=1, movement_rng=rng,
    )
    mover = add_unit(board, player, "mover", (1, 0), move=3)
    mover.current_turn_movement_points_remaining = 1
    Game([player, enemy], board)

    assert player.live_destination(mover) == (index, 0)
    expected = [] if index == 1 else [("mover", (index, 0))]
    assert destinations(player.movement()) == expected
    assert rng.mock_calls == [call.randrange(3), call.randrange(3)]
    assert player.objective_assignments() == {"mover": (0, 0)}


def test_intermediate_epsilon_chooses_a_branch_per_unit():
    rng = Mock(spec=Random)
    rng.random.side_effect = [0.24, 0.25, 0.24, 0.25]
    rng.randrange.return_value = 0
    board, player, enemy = setup_board(
        6, 1, [(5, 0)], epsilon=0.25, movement_rng=rng,
    )
    first = add_unit(board, player, "a", (1, 0))
    second = add_unit(board, player, "b", (3, 0))
    Game([player, enemy], board)

    assert destinations(player.movement()) == [("a", (0, 0)), ("b", (4, 0))]
    assert player.live_destination(first) == (0, 0)
    assert player.live_destination(second) == (4, 0)
    assert rng.mock_calls == [
        call.random(), call.randrange(3), call.random(),
        call.random(), call.randrange(3), call.random(),
    ]


@pytest.mark.parametrize(("epsilon", "roll", "moves"), [
    (0, None, False), (0.25, 0.24, True), (0.25, 0.25, False), (1, None, True),
])
def test_objective_free_board(epsilon, roll, moves):
    rng = Mock(spec=Random)
    rng.random.return_value = roll
    rng.randrange.return_value = 1
    board, player, enemy = setup_board(
        2, 1, epsilon=epsilon, movement_rng=rng,
    )
    mover = add_unit(board, player, "mover", (0, 0))
    Game([player, enemy], board)

    expected = [("mover", (1, 0))] if moves else []
    assert destinations(player.movement()) == expected
    assert player.live_destination(mover) == (int(moves), 0)
    assert player.objective_assignments() == {}
    assert rng.random.call_count == (2 if roll is not None else 0)
    assert rng.randrange.call_args_list == ([call(2)] * 2 if moves else [])


def test_random_plans_use_projected_occupancy_for_unassigned_unit():
    rng = Mock(spec=Random)
    rng.randrange.side_effect = [1, 1]
    board, player, enemy = setup_board(
        4, 1, [(3, 0)], limit=1, epsilon=1, movement_rng=rng,
    )
    second = add_unit(board, player, "b", (0, 0), move=2)
    first = add_unit(board, player, "a", (1, 0))
    Game([player, enemy], board)
    player.restore_objective_assignments({"a": (3, 0)})

    assert destinations(player.movement()) == [("a", (2, 0)), ("b", (1, 0))]
    assert rng.randrange.call_args_list == [call(2), call(2)]
    assert (first.get_coords(), second.get_coords()) == ((1, 0), (0, 0))
    assert player.objective_assignments() == {"a": (3, 0)}


def test_immobile_and_pinned_units_hold_and_invalid_units_do_not_draw():
    rng = Mock(spec=Random)
    rng.randrange.return_value = 0
    board, player, enemy = setup_board(
        4, 1, [(3, 0)], epsilon=1, movement_rng=rng,
    )
    fixed = add_unit(board, player, "fixed", (0, 0), move=0)
    mover = add_unit(board, player, "mover", (1, 0))
    guard = add_unit(board, enemy, "guard", (2, 0))
    casualty = add_unit(board, player, "casualty", (3, 0))
    board.remove_units([casualty])
    Game([player, enemy], board)

    assert player.live_destination(fixed) == (0, 0)
    for unit in (guard, casualty):
        with pytest.raises(ValueError, match="deployed friendly unit"):
            player.live_destination(unit)
    assert not rng.mock_calls
    assert player.live_destination(mover) == (1, 0)
    assert player.movement() == []
    assert rng.mock_calls == [call.randrange(1), call.randrange(1)]
