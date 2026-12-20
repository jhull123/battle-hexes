"""Scripted seat lifecycle and live order execution through reset/step."""

import random
from unittest.mock import Mock

import pytest

from battle_agent_rl.ppo import scenario_environment
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE
from battle_agent_rl.ppo.scenario_environment import ScenarioEnvironment
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from battle_agent_rl.scripted import (
    ScriptedGameOpening, ScriptedOpening, ScriptedPlayer,
)

from .scenario_env_helpers import finish_cycle, hold


@pytest.fixture
def configure_stochastic_player(monkeypatch):
    default_factory = scenario_environment.scripted_player_factory

    def configure(stochastic_seat, epsilon, movement_rng_factory):
        def factory(learner_seat, learner_policy, opponent_policy, seed,
                    config, **kwargs):
            standard_player = default_factory(
                learner_seat, learner_policy, opponent_policy, seed, config,
                **kwargs,
            )
            opening = ScriptedGameOpening(seed)

            def player_for_seat(seat, name):
                if seat != stochastic_seat:
                    return standard_player(seat, name)
                return ScriptedPlayer(
                    name, opening_sampler=opening.for_seat(seat, config),
                    epsilon=epsilon, movement_rng=movement_rng_factory(),
                )

            return player_for_seat

        monkeypatch.setattr(
            scenario_environment, "scripted_player_factory", factory,
        )

    return configure


def test_opening_is_fresh_and_independent_of_other_seat(crossroads_task):
    env = ScenarioEnvironment(crossroads_task, opponent_policy="hold")
    both = env.reset(17, learner_policy=SCRIPTED_LIVE,
                     opponent_policy=SCRIPTED_LIVE)
    old_learner, old_opponent = env.learner, env.binding.opponent
    assert [p.name for p in env.game.players] == ["Player 1", "Player 2"]
    assert all(isinstance(p, ScriptedPlayer) for p in env.game.players)
    assert all(u.player is old_learner for u in env.binding.learner_slots)
    assert all(u.player is old_opponent
               for u in env.opponent_binding.learner_slots)
    airborne, german = both.info["scripted_openings"]
    assert (airborne["seat"], german["seat"]) == (0, 1)
    assert set(airborne["assignments"]) == set(
        crossroads_task.spec.opponent_ids)
    assert german["assignments"]["Crossroads Feldwache"] == (6, 9)
    assert set(german["assignments"]) == set(
        crossroads_task.spec.learner_ids[:3])

    airborne_only = env.reset(17, opponent_policy=SCRIPTED_LIVE)
    assert env.binding.opponent is not old_opponent
    assert airborne_only.info["scripted_openings"] == [airborne]
    for key in ("orders", "defensive_fire", "combats"):
        assert airborne_only.info[key] == both.info[key]

    german_only = env.reset(17, learner_policy=SCRIPTED_LIVE)
    assert env.learner is not old_learner
    assert german_only.info["scripted_openings"] == [german]
    assert {len(o["path"]) for o in german_only.info["orders"]} == {1}
    assert env.rng.getstate() == random.Random(17).getstate()
    changed = env.reset(18, learner_policy=SCRIPTED_LIVE)
    assert changed.info["scripted_openings"][0]["assignments"] != (
        german["assignments"])

    default = env.reset(17)
    assert not any(isinstance(p, ScriptedPlayer) for p in env.game.players)
    assert "scripted_openings" not in default.info
    with pytest.raises(RuntimeError, match="controller"):
        env.choose_learner_action()


@pytest.mark.parametrize("seed", [None, True, "17"])
def test_scripted_requires_an_explicit_integer_seed(crossroads_task, seed):
    env = ScenarioEnvironment(crossroads_task, opponent_policy=SCRIPTED_LIVE)
    with pytest.raises(ValueError, match="game seed"):
        env.reset(seed)


def test_opening_record_reflects_episode_configuration(crossroads_task):
    env = ScenarioEnvironment(crossroads_task, opponent_policy=SCRIPTED_LIVE)
    state = env.reset(17, scripted_opening=ScriptedOpening("randomized", 1))
    opening, = state.info["scripted_openings"]
    assert opening["seed"] == 17
    assert opening["mode"] == "randomized"
    assert opening["balanced_probability"] == 1
    assert len(set(opening["assignments"].values())) == 3


def small_scripted_env(scenario, scout, support, guard, objectives):
    payload = scenario.model_dump(mode="json")
    payload["hex_data"] = [
        {"coords": coords, "units": [name]}
        for name, coords in (("Scout", scout), ("Support", support),
                             ("Guard", guard))
    ]
    payload["objectives"] = [{"coords": coords, "points": 1, "type": "occupy"}
                             for coords in objectives]
    payload["reinforcements"] = payload["reinforcements"][:1]
    payload["defensive_fire"] = {
        "base_probability": 0.5, "minimum": 0, "maximum": 1,
    }
    task = ScenarioTask(scenario.model_validate(payload), 0)
    return ScenarioEnvironment(task, opponent_policy="hold")


def test_overflow_redirects_before_first_scripted_order(small_scenario):
    env = small_scripted_env(small_scenario, (2, 0), (0, 0), (4, 6),
                             [(0, 0), (3, 1)])
    env.reset(17, learner_policy=SCRIPTED_LIVE)
    env.learner.restore_objective_assignments({"Scout": (0, 0)})

    state = env.step(env.choose_learner_action())

    order, = state.info["orders"]
    assert order["unit_id"] == "Scout"
    assert order["path"][-1] == (3, 1)
    assert env.learner.objective_assignments() == {
        "Scout": (3, 1), "Support": (0, 0),
    }
    state = env.step(env.choose_learner_action())
    assert state.info["orders"][0]["unit_id"] == "Support"
    assert state.info["orders"][0]["path"] == ((0, 0),)


@pytest.mark.parametrize((
    "stochastic", "roll", "outcome", "scout_end", "support_end",
), [
    (False, 0.0, "retreated", (3, 0), (2, 1)),
    (False, 0.99, "noEffect", (2, 1), (2, 0)),
    (True, 0.0, "retreated", (3, 0), (2, 1)),
    (True, 0.99, "noEffect", (2, 1), (3, 0)),
])
def test_second_scripted_order_uses_resolved_occupancy(
        small_scenario, configure_stochastic_player, stochastic, roll,
        outcome, scout_end, support_end):
    if stochastic:
        rng = Mock(spec=random.Random)
        # Support's same index selects a different destination after retreat.
        rng.randrange.side_effect = [0, 7]
        configure_stochastic_player(0, 1, lambda: rng)
    units = list(small_scenario.units)
    units[1] = units[1].model_copy(update={"movement": 3})
    scenario = small_scenario.model_copy(update={"units": units})
    env = small_scripted_env(scenario,
                             (3, 0), (2, 0), (2, 2), [(2, 1)])
    before = env.reset(17, learner_policy=SCRIPTED_LIVE)
    env.rng.random = lambda: roll

    rng_before_selection = env.rng.getstate()
    first = env.choose_learner_action()
    assert env.rng.getstate() == rng_before_selection
    assert before.legal_action_mask[first]
    after = env.step(first)
    assert after.info["orders"][0]["path"][-1] == (2, 1)
    shot, = after.info["defensive_fire"]
    assert shot.outcome == outcome
    assert env.binding.learner_slots[0].get_coords() == scout_end

    rng_before_selection = env.rng.getstate()
    second = env.choose_learner_action()
    assert env.rng.getstate() == rng_before_selection
    assert after.legal_action_mask[second]
    result = env.step(second)
    order = result.info["orders"][0]
    assert order["unit_id"] == "Support"
    assert order["path"][-1] == support_end
    assert not result.info["defensive_fire"]  # The first order spent the shot.


def test_missing_target_holds_but_an_illegal_destination_fails(
        small_scenario, monkeypatch):
    task = ScenarioTask(small_scenario, 0)
    env = ScenarioEnvironment(task, opponent_policy="hold")
    before = env.reset(17, learner_policy=SCRIPTED_LIVE)
    env.learner.restore_objective_assignments({})
    assert env.choose_learner_action() == 28  # Scout holds at (4, 0).

    with monkeypatch.context() as patch:
        patch.setattr(env.learner, "live_destination", lambda unit: (0, 6))
        with pytest.raises(ValueError, match="not a legal"):
            env.step(env.choose_learner_action())
        assert env.decision_count == 0
        assert (env.action_masks() == before.legal_action_mask).all()
    state = env.step(env.choose_learner_action())
    assert state.info["orders"][0]["path"] == ((4, 0),)


@pytest.mark.parametrize("stochastic", [False, True])
def test_empty_scripted_turn_closes_without_an_order(
    small_scenario, configure_stochastic_player, stochastic,
):
    rng = Mock(spec=random.Random)
    if stochastic:
        configure_stochastic_player(0, 0.5, lambda: rng)
    payload = small_scenario.model_dump(mode="json")
    payload["hex_data"] = payload["hex_data"][1:]
    payload["reinforcements"].append({
        "id": "scout-wave", "units": ["Scout"], "arrival_turn": 2,
        "entry_location": {"mode": "fixed", "coords": [4, 0]},
    })
    task = ScenarioTask(small_scenario.model_validate(payload), 1)
    env = ScenarioEnvironment(task, opponent_policy=SCRIPTED_LIVE)
    state = env.reset(17)
    assert env.game.current_player is env.learner
    assert not state.info["orders"]
    assert state.info["scripted_openings"][0]["assignments"] == {}
    assert not rng.mock_calls


def test_sampled_live_hold_spends_pending_order(
    small_scenario, configure_stochastic_player,
):
    rng = Mock(spec=random.Random)
    rng.randrange.side_effect = lambda stop: stop - 1
    configure_stochastic_player(0, 1, lambda: rng)
    env = small_scripted_env(
        small_scenario, (4, 6), (0, 0), (2, 2), [(2, 1)],
    )
    env.reset(17, learner_policy=SCRIPTED_LIVE)
    scout, support = env.binding.learner_slots
    core_rng_state = env.rng.getstate()

    action = env.choose_learner_action()
    assert env.rng.getstate() == core_rng_state
    state = env.step(action)
    order, = state.info["orders"]
    assert order["unit_id"] == scout.id
    assert order["path"] == ((4, 6),)
    assert scout.current_turn_movement_points_remaining == scout.move
    assert env.pending == {support.id}
    assert not state.legal_action_mask[action]
    next_state = env.step(env.choose_learner_action())
    assert next_state.info["orders"][0]["unit_id"] == support.id


def test_turn_one_arrival_is_part_of_scripted_opening(small_scenario):
    payload = small_scenario.model_dump(mode="json")
    red = payload["reinforcements"][1]
    red["arrival_turn"] = 1
    red["entry_location"]["coords"] = [3, 1]
    task = ScenarioTask(small_scenario.model_validate(payload), 0)
    env = ScenarioEnvironment(task, opponent_policy="hold")
    state = env.reset(17, learner_policy=SCRIPTED_LIVE)
    opening, = state.info["scripted_openings"]
    assert opening["assignments"]["Support"] == (3, 1)
    assert state.info["reinforcements"][0].turn_number == 1
    assert state.observation["pending"].tolist() == [1, 1]


@pytest.mark.parametrize("stochastic", [False, True])
def test_scripted_reinforcements_assign_only_after_successful_wrap(
        crossroads_task, configure_stochastic_player, stochastic):
    if stochastic:
        rng = Mock(spec=random.Random)
        rng.randrange.return_value = 0
        configure_stochastic_player(1, 1, lambda: rng)
    env = ScenarioEnvironment(crossroads_task, opponent_policy="hold")
    env.reset(17, learner_policy=SCRIPTED_LIVE)
    blocker = env.binding.learner_slots[0]
    blocker.set_coords(0, 16)
    arrivals = []

    def record(coords, assignments):
        arrivals.append((env.game.turn_number, env.game.current_player,
                         coords, assignments))

    env.learner.on_reinforcement_assignments = record
    finish_cycle(env)
    reserves = set(crossroads_task.spec.learner_ids[3:])
    for turn in (3, 4):
        state = finish_cycle(env)
        assert [e.outcome for e in state.info["reinforcements"]] == ["blocked"]
        assert env.game.turn_number == turn
        assert not arrivals
        assert reserves.isdisjoint(env.pending)
        assert reserves.isdisjoint(env.learner.objective_assignments())
    blocker.set_coords(3, 15)
    state = hold(env)
    assert not state.info["reinforcements"] and not arrivals
    state = finish_cycle(env)
    assert [e.outcome for e in state.info["reinforcements"]] == ["arrived"]
    (turn, owner_at_wrap, coords, assignments), = arrivals
    assert (turn, coords) == (5, (0, 16))
    assert owner_at_wrap is env.game.players[0]  # Before Airborne plays.
    assert set(assignments) == reserves
    assert reserves <= env.pending
    assert reserves <= env.learner.objective_assignments().keys()

    if stochastic:
        assert_first_reserve_samples(env, reserves, coords, rng)


def assert_first_reserve_samples(env, reserves, entry, rng):
    while min(env.pending) not in reserves:
        hold(env)
    action = env.choose_learner_action()
    assert env.action_masks()[action]
    order, = env.step(action).info["orders"]
    assert order["unit_id"] in reserves
    assert order["path"][0] == entry
    assert order["path"][-1] != entry
    rng.randrange.assert_called_once()


def scripted_crossroads_trace(task):
    env = ScenarioEnvironment(task, opponent_policy=SCRIPTED_LIVE)
    state = env.reset(17, learner_policy=SCRIPTED_LIVE)
    trace = [state.info]
    while not env.done:
        action = env.choose_learner_action()
        assert state.legal_action_mask[action]
        state = env.step(action)
        trace.append(state.info)
    assert state.terminated
    return trace


def test_seeded_stochastic_crossroads_replay(
    crossroads_task, configure_stochastic_player,
):
    default_trace = scripted_crossroads_trace(crossroads_task)
    configure_stochastic_player(0, 0, lambda: random.Random(1700))
    assert scripted_crossroads_trace(crossroads_task) == default_trace

    configure_stochastic_player(0, 0.5, lambda: random.Random(1700))
    trace = scripted_crossroads_trace(crossroads_task)
    assert trace == scripted_crossroads_trace(crossroads_task)
    openings = trace[0]["scripted_openings"]
    assert openings == default_trace[0]["scripted_openings"]
    assert trace[0]["orders"] != default_trace[0]["orders"]
    assert any(entry["defensive_fire"] for entry in trace)
    assert any(entry["combats"] for entry in trace)
