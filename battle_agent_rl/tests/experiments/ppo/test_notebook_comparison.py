"""Verify strict game pairing and reproducible game-seed block intervals."""

from copy import deepcopy

import pytest

from battle_agent_rl.experiments.ppo.notebook_comparison import (
    HeldOutReplicate, paired_comparison,
)


MODEL_SEEDS = (17, 23)
GAME_SEEDS = (10, 11)


def _replicate(arm, model_seed, step, outcomes):
    plan = {
        "config": {
            "scenario_id": "crossroads", "scenario_sha256": "scenario-digest",
            "learner_seat": 1, "model_seed": model_seed,
            "held_out_seeds": list(GAME_SEEDS),
            "opponent_schedule": {"scripted_opening": {"mode": "randomized"}},
        },
        "protocol": {
            "version": 2, "training_opponent": {"evaluation_epsilon": 0.0},
        },
    }
    checkpoint = f"{arm}-{model_seed}-{step}"
    scores = {"win": [2, 1], "loss": [1, 2], "draw": [1, 1]}
    games = [
        {"seed": seed, "model_seed": model_seed, "step": step,
         "artifact": {"steps": step, "checkpoint_sha256": checkpoint},
         "checkpoint_sha256": checkpoint, "evaluated_policy": "ppo",
         "policy_id": checkpoint, "opponent_policy": "scripted-live",
         "evaluated_seat": 1, "cycle_limit": 8,
         "opening": {"first_seat": {"orders": [seed]}}, "scores_final": True,
         "core_status": "completed", "outcome": outcome, "cutoff_reason": None,
         "scores": scores[outcome]}
        for seed, outcome in zip(GAME_SEEDS, outcomes, strict=True)
    ]
    return HeldOutReplicate(plan, games)


@pytest.fixture
def sides():
    return (
        {17: _replicate("test", 17, 32, ("win", "draw")),
         23: _replicate("test", 23, 64, ("win", "loss"))},
        {17: _replicate("reference", 17, 64, ("draw", "win")),
         23: _replicate("reference", 23, 32, ("loss", "loss"))},
    )


def test_paired_bootstrap_resamples_whole_game_seed_blocks(sides):
    left, right = sides
    original = deepcopy(sides)
    result = paired_comparison(left, right, model_seeds=MODEL_SEEDS)
    assert sides == original
    assert result["model_count"] == result["block_count"] == 2
    assert result["pairs"][17] == {
        10: {"win": 1, "margin": 1}, 11: {"win": -1, "margin": -1},
    }
    assert result["win"] == {
        "estimate": 25, "interval": (-50, 100),
        "model_seed_range": (0, 50), "by_model_seed": {17: 0, 23: 50},
    }
    assert result["margin"] == {
        "estimate": 0.5, "interval": (-0.5, 1.5),
        "model_seed_range": (0, 1), "by_model_seed": {17: 0, 23: 1},
    }
    for replicate in (*left.values(), *right.values()):
        replicate.games.reverse()
        replicate.plan["config"]["held_out_seeds"].reverse()
    assert paired_comparison(left, right, model_seeds=(23, 17)) == result


@pytest.mark.parametrize(("mutate", "pattern"), [
    (lambda rows: rows.pop(), "completed final game"),
    (lambda rows: rows.append(deepcopy(rows[0])), "duplicate matchup"),
    (lambda rows: rows[0].update(seed=12), "Unexpected or duplicate matchup"),
    (lambda rows: rows[0].update(outcome="cutoff", core_status="in_progress",
                                 scores_final=False), "completed final game"),
    (lambda rows: rows[0].update(evaluated_seat=0), "evaluated_seat"),
    (lambda rows: rows[0].update(evaluated_policy="random"),
     "evaluated_policy"),
    (lambda rows: rows[0].update(opponent_policy="random"), "opponent_policy"),
    (lambda rows: rows[1].update(cycle_limit=4), "cycle_limit"),
    (lambda rows: rows[0].update(opening={"first_seat": {}}),
     "opening differs"),
    (lambda rows: rows[0].update(opening=None), "opening differs"),
])
def test_pairs_reject_bad_game_matrices(sides, mutate, pattern):
    left, right = sides
    mutate(right[17].games)
    with pytest.raises(ValueError, match=f"right model seed 17: .*{pattern}"):
        paired_comparison(left, right, model_seeds=MODEL_SEEDS)


@pytest.mark.parametrize("mutate", [
    lambda game: game.pop("scores"),
    lambda game: game.update(scores=None),
    lambda game: game.update(scores="12"),
    lambda game: game.update(scores=[1]),
    lambda game: game.update(scores=[1, 2, 3]),
    lambda game: game.update(scores=[1, "2"]),
    lambda game: game.update(scores=[1, True]),
    lambda game: game.update(scores=[1, 2.0]),
    lambda game: game.update(scores=[1, float("nan")]),
    lambda game: game.update(scores=[float("inf"), 2]),
    lambda game: game.update(cutoff_reason="external cycle limit"),
])
def test_pairs_reject_invalid_final_scores(sides, mutate):
    left, right = sides
    mutate(right[17].games[1])
    with pytest.raises(
        ValueError,
        match=r"right model seed 17: Invalid final score .*seed 11",
    ):
        paired_comparison(left, right, model_seeds=MODEL_SEEDS)


@pytest.mark.parametrize(("field", "value"), [
    ("scenario_id", "other"),
    ("scenario_sha256", "other"),
    ("learner_seat", 0),
    ("opponent_schedule", {"scripted_opening": {"mode": "balanced"}}),
    ("held_out_seeds", [10, 12]),
])
def test_pairs_reject_different_declared_conditions(sides, field, value):
    left, right = sides
    right[17].plan["config"][field] = value
    with pytest.raises(ValueError,
                       match="right model seed 17: (Mismatched|Declared)"):
        paired_comparison(left, right, model_seeds=MODEL_SEEDS)


def test_pairs_reject_different_evaluation_epsilon(sides):
    left, right = sides
    right[17].plan["protocol"]["training_opponent"]["evaluation_epsilon"] = 0.5
    with pytest.raises(ValueError, match="evaluation_epsilon"):
        paired_comparison(left, right, model_seeds=MODEL_SEEDS)


@pytest.mark.parametrize("step", [64, 96])
def test_pairs_reject_mixed_checkpoint_identities_within_one_side(sides, step):
    left, right = sides
    right[17].games[1].update(
        step=step, checkpoint_sha256="another-checkpoint",
        artifact={"steps": step, "checkpoint_sha256": "another-checkpoint"},
    )
    with pytest.raises(ValueError,
                       match="right model seed 17: Mixed checkpoint"):
        paired_comparison(left, right, model_seeds=MODEL_SEEDS)


def test_pairs_require_all_declared_models_on_each_side(sides):
    left, right = sides
    with pytest.raises(ValueError, match="nonempty declared model seeds"):
        paired_comparison({}, {}, model_seeds=[])
    del right[17]
    with pytest.raises(ValueError, match=r"right .* missing \[17\]"):
        paired_comparison(left, right, model_seeds=MODEL_SEEDS)
