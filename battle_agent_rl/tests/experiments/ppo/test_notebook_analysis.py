"""Verify the numeric inputs to notebook tables and plots."""

from copy import deepcopy

import pytest

from battle_agent_rl.experiments.ppo.notebook_analysis import (
    held_out_diagnostics, mean_training_curve, objective_diagnostics,
    training_diagnostics, validation_diagnostics,
)


@pytest.mark.parametrize("version", [None, 1, 2])
def test_training_uses_recorded_returns_and_completed_windows(version):
    training = {
        "episodes": [
            {"decisions": 2, "outcome": "win"},
            {"decisions": 1, "outcome": "draw"},
            {"decisions": 1, "outcome": None},
        ],
        "candidates": [{"steps": 4}], "optimizer_steps": 3,
    }
    if version is not None:
        training["reward_steps"] = [
            {"base_reward": 0, "shaping_reward": 0.25, "reward": 0.25},
            {"base_reward": 1, "shaping_reward": -0.5, "reward": 0.5},
            {"base_reward": 0, "shaping_reward": 0.5, "reward": 0.5},
            {"base_reward": 0, "shaping_reward": 0.5, "reward": 0.5},
        ]
    if version == 2:
        for row in training["reward_steps"]:
            row.update(objective_control_shaping_reward=0,
                       objective_security_shaping_reward=row["shaping_reward"])
    before = deepcopy(training)

    result = training_diagnostics(training, window=2)
    assert result["completed"] == 2
    assert result["wins"] == 1
    assert result["candidate_steps"] == [4]
    assert result["optimizer_steps"] == 3
    assert [episode["end_order"] for episode in result["episodes"]] == [2, 3]
    assert result["episodes"][0] == {
        "end_order": 2, "win": 1, "length": 2,
        "base_return": None if version is None else 1,
        "shaping_return": None if version is None else -0.25,
        "return": None if version is None else 0.75,
    }
    assert result["means"] == {
        "length": 1.5,
        "base_return": None if version is None else 0.5,
        "shaping_return": None if version is None else 0.125,
        "return": None if version is None else 0.625,
    }
    assert result["rolling"] == [{
        "end_order": 3, "win": 0.5, "length": 1.5,
        "return": None if version is None else 0.625,
    }]
    assert training_diagnostics(training, window=3)["rolling"] == []
    assert training == before


def test_no_completed_episodes_have_no_means():
    training = {"episodes": [{"decisions": 1, "outcome": None}],
                "candidates": [], "optimizer_steps": 0}
    assert training_diagnostics(training, window=1)["means"] == {
        "length": None, "base_return": None, "shaping_return": None,
        "return": None,
    }
    with pytest.raises(ValueError, match="positive"):
        training_diagnostics(training, window=0)


def test_mean_training_curve_aligns_orders_and_weights_seeds_equally():
    curves = [
        [{"end_order": 10, "win": 0.0, "length": 10, "return": -1},
         {"end_order": 30, "win": 1.0, "length": 30, "return": 1}],
        [{"end_order": 20, "win": 0.0, "length": 60, "return": None},
         {"end_order": 25, "win": 1.0, "length": 70, "return": None},
         {"end_order": 40, "win": 1.0, "length": 90, "return": None}],
    ]
    assert mean_training_curve(curves, orders=(10, 20, 25, 40)) == [
        {"end_order": 20, "win": 0.25, "length": 40, "return": None},
        {"end_order": 25, "win": 0.875, "length": 47.5, "return": None},
    ]
    assert mean_training_curve([*curves, []], orders=(20, 25)) == []


def test_validation_uses_frozen_identity_and_preserves_match_points():
    stats = {"games": 3, "match_points_times_two": 3,
             "objective_margin_total": -1}
    selected = {"path": "selected", "steps": 64, "checkpoint_sha256": "a"}
    other = {**selected, "checkpoint_sha256": "b"}
    rows = [{"checkpoint": identity, "statistics": {"scripted-live": stats}}
            for identity in (other, selected)]
    freezes = {
        "run-b": {"checkpoint": selected, "validation_ranking": rows},
        "run-a": {"checkpoint": other, "validation_ranking": rows},
    }
    result = validation_diagnostics(freezes, opponent="scripted-live")
    assert [row["run_id"] for row in result] == ["run-a"] * 2 + ["run-b"] * 2
    assert [row["selected"] for row in result] == [True, False, False, True]
    assert result[0]["match_points_times_two"] == 3
    assert result[0]["mean_final_margin"] == -1 / 3
    assert "wins" not in result[0]


def test_held_out_groups_by_step_and_keeps_draws_and_cutoffs_separate():
    draw = {"step": 10, "scores_final": True, "outcome": "draw",
            "scores": [2, 2]}
    loss = {"step": 20, "scores_final": True, "outcome": "loss",
            "scores": [1, 2]}
    cutoff = {"step": 20, "scores_final": False, "outcome": "cutoff",
              "scores": [2, 0], "seed": 2, "cycle_limit": 1,
              "cutoff_reason": "cycle_limit"}
    groups = {10: [draw], 20: [loss, cutoff]}
    result = held_out_diagnostics(groups, scheduled={10: 1, 20: 2})
    assert result[10]["outcomes"] == {"win": 0, "loss": 0, "draw": 1}
    assert result[20]["completed"] == 1
    assert result[20]["cutoff_count"] == 1
    assert result[20]["outcome_rates"]["loss"] == 1
    assert result[20]["mean_final_scores"] == [1, 2]
    assert result[20]["mean_final_margin"] == -1


def _objective_game(seed, ending, samples):
    rows = [
        {"boundary": "cycle_start", "cycle": cycle, "airborne_control": bits}
        for cycle, bits in enumerate(samples[:ending], start=1)
    ]
    rows.append({"boundary": "terminal", "cycle": ending,
                 "airborne_control": samples[-1]})
    return {"seed": seed, "ending_turn": ending, "scores_final": True,
            "objective_control": rows}


@pytest.fixture
def cutoff_game():
    return {
        "seed": 3, "cycle_limit": 3, "ending_turn": 4, "scores_final": False,
        "outcome": "cutoff", "core_status": "in_progress",
        "cutoff_reason": "external cycle limit",
        "objective_control": [
            {"boundary": "cycle_start", "cycle": cycle,
             "airborne_control": bits}
            for cycle, bits in enumerate([[0, 0], [1, 0], [1, 1]], start=1)
        ],
    }


def test_objective_means_condition_on_reached_cycles_and_separate_endings(
        cutoff_game):
    games = [
        _objective_game(1, 2, [[0, 0], [1, 0], [1, 1]]),
        _objective_game(2, 3, [[0, 0], [0, 1], [0, 1], [0, 1]]),
        cutoff_game,
    ]
    result = objective_diagnostics(games, objective_coords=[(0, 0), (1, 1)],
                                   horizon=4)
    cycles = result["cycles"]
    assert [row["games"] for row in cycles] == [3, 3, 2, 0]
    assert cycles[1]["airborne_control_rate"] == [2 / 3, 1 / 3]
    assert cycles[2]["mean_objectives"] == [0.5, 1.5]
    assert cycles[3]["mean_objectives"] is None
    assert result["terminal"] == {
        "games": 2, "early_endings": 2, "mean_ending_turn": 2.5,
        "mean_objectives": [0.5, 1.5],
    }


@pytest.mark.parametrize(("mutate", "pattern"), [
    (lambda game: game.update(ending_turn=3), "cycle limit"),
    (lambda game: game["objective_control"].pop(), "reached cycles"),
    (lambda game: game["objective_control"].append(
        {"boundary": "cycle_start", "cycle": 4, "airborne_control": [0, 0]}),
     "reached cycles"),
    (lambda game: game["objective_control"].append(
        {"boundary": "terminal", "cycle": 4, "airborne_control": [0, 0]}),
     "reached cycles"),
    (lambda game: game["objective_control"][2].update(cycle=5),
     "outside scenario horizon"),
])
def test_cutoff_samples_must_stop_at_the_recorded_limit(
        cutoff_game, mutate, pattern):
    mutate(cutoff_game)
    with pytest.raises(ValueError, match=pattern):
        objective_diagnostics([cutoff_game], objective_coords=[(0, 0), (1, 1)],
                              horizon=4)


@pytest.mark.parametrize(("ending", "sample", "pattern"), [
    (3, {}, "outside scenario horizon"),
    (0, {}, "outside scenario horizon"),
    (1, {"cycle": 3}, "outside scenario horizon"),
    (1, {"cycle": 0}, "outside scenario horizon"),
    (1, {"boundary": "terminal"}, "reached cycles"),
    (1, {"airborne_control": [0, 1]}, "occupation bits"),
    (1, {"airborne_control": [2]}, "occupation bits"),
])
def test_objective_samples_validate_boundaries_bits_and_horizon(
        ending, sample, pattern):
    game = _objective_game(1, ending, [[0], [0], [0], [1]])
    game["objective_control"][0].update(sample)
    with pytest.raises(ValueError, match=pattern):
        objective_diagnostics([game], objective_coords=[(0, 0)], horizon=2)
