"""Selection ordering, paired arithmetic and real core endings."""

from itertools import product
import random

import pytest

from battle_agent_rl.experiments.ppo.config import (
    HELD_OUT_OPPONENTS, HELD_OUT_POLICIES, PPO, VALIDATION_OPPONENTS,
)
from battle_agent_rl.experiments.ppo.games import play_game
from battle_agent_rl.experiments.ppo.metrics import (
    held_out_report, paired_difference, rank_validation, validation_result,
)
from battle_agent_rl.ppo.scenario_gym import MaskedScenarioEnv
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from battle_agent_rl.scripted import ScriptedOpening


def _row(seed, opponent, policy, outcome="draw", scores=(1, 1)):
    complete = outcome != "cutoff"
    return {
        "seed": seed, "opponent_policy": opponent, "evaluated_policy": policy,
        "outcome": outcome, "core_status": "completed" if complete
        else "in_progress", "scores_final": complete, "scores": scores,
        "cycle_limit": 4, "cutoff_reason": None if complete else "cycle cap",
        "opening": {"first_seat": []},
    }


def test_validation_ties_use_unrounded_objective_margin_then_random_and_path():
    def candidate(steps, path, margin, random_outcome, tactical="loss"):
        return validation_result({"steps": steps, "path": path}, [
            _row(1, "scripted-live", PPO, tactical, margin),
            _row(1, "random", PPO, random_outcome),
        ], [1], VALIDATION_OPPONENTS)

    ranking = rank_validation([
        candidate(16, "latest", (1, 2), "win"),
        candidate(8, "a", (1, 2), "win"),
        candidate(8, "b", (1, 2), "win"),
        candidate(1, "below-random", (1, 2), "draw"),
        candidate(1, "below-margin", (0, 3), "win"),
        candidate(32, "win-first", (2, 1), "loss", "win"),
    ])
    assert [r["checkpoint"]["path"] for r in ranking] == [
        "win-first", "a", "b", "latest", "below-random", "below-margin",
    ]


def test_incomplete_and_duplicate_validation_games_fail():
    row = _row(1, "random", PPO)
    for rows, error in (([row], "complete"), ([row, row], "duplicate")):
        with pytest.raises(ValueError, match=error):
            validation_result({}, rows, [1], VALIDATION_OPPONENTS)


def test_paired_uncertainty_uses_only_two_completed_members():
    ppo = {
        1: _row(1, "hold", PPO, "win", (2, 1)),
        2: _row(2, "hold", PPO, "draw", (1, 1)),
        3: _row(3, "hold", PPO, "cutoff"),
    }
    baseline = {
        1: _row(1, "hold", "hold", "loss", (0, 3)),
        2: _row(2, "hold", "hold", "draw", (1, 1)),
        3: _row(3, "hold", "hold", "loss", (0, 3)),
    }
    difference = paired_difference(ppo, baseline)
    assert difference["paired_seeds"] == [1, 2]
    assert difference["match_points"] == {"mean": .5, "interval_95": [0, 1]}
    assert difference["objective_margin"] == {
        "mean": 2, "interval_95": [0, 4]}
    assert paired_difference({3: ppo[3]}, baseline)["match_points"] is None


def test_missing_matchup_and_mismatched_opening_prevent_verdict():
    rows = [_row(1, o, p)
            for o, p in product(HELD_OUT_OPPONENTS, HELD_OUT_POLICIES)]
    rows[0]["opening"]["first_seat"] = ["different"]
    report = held_out_report(
        rows[:-1], [1], HELD_OUT_OPPONENTS, HELD_OUT_POLICIES, 1,
    )
    assert not report["valid"] and report["verdict"] == "invalid protocol"
    assert len(report["missing"]) == len(report["opening_mismatches"]) == 1


def test_core_cutoff_scores_are_not_final(small_scenario):
    task = ScenarioTask(small_scenario, 0)
    cutoff, trace = play_game(
        task, 42, "hold", "hold", ScriptedOpening(), cycle_limit=1, audit=True,
    )
    assert cutoff["outcome"] == "cutoff"
    assert cutoff["learner_orders"] == 1 and not trace[-1]["legal"]
    rows = [_row(42, o, p) for o, p in product(
        HELD_OUT_OPPONENTS, HELD_OUT_POLICIES) if (o, p) != ("hold", "hold")]
    report = held_out_report(
        rows + [cutoff], [42], HELD_OUT_OPPONENTS, HELD_OUT_POLICIES, 0,
    )
    result = next(m for m in report["matchups"]
                  if m["opponent"] == m["policy"] == "hold")
    assert result["completed"] == 0 and result["cutoff_rate"] == 1
    assert result["mean_final_scores"] == [None, None]
    assert result["cutoffs"][0]["scores_final"] is False
    assert report["verdict"] == "invalid protocol"


@pytest.mark.parametrize("opponent", ["random", "hold", "scripted-live"])
def test_fixed_first_seat_opens_identically_across_policies(
        small_scenario, opponent):
    task = ScenarioTask(small_scenario, 1)
    openings = []
    for evaluated in ("hold", "random", "scripted-live"):
        row, _ = play_game(task, 42, evaluated, opponent,
                           ScriptedOpening("randomized"))
        openings.append(row["opening"]["first_seat"])
    assert openings[0]["orders"]
    assert openings[0] == openings[1] == openings[2]


def test_opening_can_finish_before_any_prediction(small_scenario, monkeypatch):
    payload = small_scenario.model_dump(mode="json")
    payload["hex_data"] = [cell for cell in payload["hex_data"]
                           if cell.get("units") != ["Guard"]]
    payload["reinforcements"][0]["units"].append("Guard")
    payload["reinforcements"][0]["arrival_turn"] = 10
    payload["stacking_limit"] = 2
    payload["objectives"] = [{"coords": [3, 0], "points": 1, "type": "occupy"}]
    task = ScenarioTask(small_scenario.model_validate(payload), 1)
    monkeypatch.setattr(random.Random, "choice", lambda _, legal: 21)

    class NoPrediction:
        def predict(self, *args):
            pytest.fail("An ending at reset cannot request a decision")

    row, trace = play_game(task, 0, PPO, "random", ScriptedOpening(),
                           policy=NoPrediction(), checkpoint="frozen",
                           cycle_limit=1, audit=True)
    assert row["core_status"] == "completed" and row["scores_final"]
    assert row["learner_orders"] == 0 and row["outcome"] == "loss"
    assert row["scores"] == [0, 1] and len(trace) == 1
    with pytest.raises(RuntimeError, match="before a learner decision"):
        MaskedScenarioEnv(task).reset(seed=0)
