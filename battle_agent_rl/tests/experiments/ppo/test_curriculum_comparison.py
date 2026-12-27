"""Increment 15 ranking, paired inference and frozen experiment workflow."""

import json

import pytest

from battle_agent_rl.experiments.ppo import curriculum_plan
from battle_agent_rl.experiments.ppo.curriculum_comparison import main
from battle_agent_rl.experiments.ppo.curriculum_evaluation import (
    EvaluatedPolicy, play_comparison_game,
)
from battle_agent_rl.experiments.ppo.curriculum_metrics import (
    bootstrap, comparison_report, training_buckets, verdict,
)
from battle_agent_rl.experiments.ppo.curriculum_plan import (
    SERVING, TACTICAL, declared_configs, run_id,
)
from battle_agent_rl.experiments.ppo.games import play_game
from battle_agent_rl.experiments.ppo.metrics import rank_validation
from battle_agent_rl.experiments.ppo.store import read_json
from battle_agent_rl.ppo.scenario_controllers import (
    DEFAULT_SCRIPTED_OPENING, SCRIPTED_LIVE,
)
from battle_agent_rl.ppo.scenario_task import ScenarioTask


def test_validation_ties_use_margin_step_and_path():
    def candidate(points, margin, step, path):
        return {"checkpoint": {"steps": step, "path": path},
                "statistics": {SCRIPTED_LIVE: {
                    "match_points_times_two": points,
                    "objective_margin_total": margin,
                }}}

    records = [candidate(0, 4, 8, "e"), candidate(1, 0, 2, "d"),
               candidate(1, 2, 6, "c"), candidate(1, 2, 4, "b"),
               candidate(1, 2, 4, "a")]
    assert [r["checkpoint"]["path"] for r in rank_validation(
        records, include_random=False,
    )] == list("abcde")


def test_bootstrap_exact_zero_endpoint_from_nonzero_blocks():
    blocks = {seed: -3 if seed < 10 else 1 for seed in range(64)}
    result = bootstrap(blocks, scale=6)
    assert result["interval_sums"] == [0, 44]
    assert result["interval_95"] == [0, 44 / 384]
    assert result["mean"] == 24 / 384
    assert verdict(result["interval_sums"]) == "inconclusive"
    assert verdict([-44, 0]) == "inconclusive"
    assert verdict([-44, -1]) == "fixed favored"
    assert verdict([1, 44]) == "decay supported"


def test_training_buckets_count_partial_exposure_only():
    epsilons = [0, 0.25, 0.5, 0.75, 1, 0.01, 0]
    outcomes = ["draw", "win", "loss", "loss", "win", None, None]
    decisions = [2, 3, 4, 5, 6, 7, 0]
    episodes = [dict(epsilon=e, outcome=o, decisions=d)
                for e, o, d in zip(epsilons, outcomes, decisions)]
    buckets = training_buckets(episodes)
    assert [b["learner_orders"] for b in buckets] == [2, 10, 4, 5, 6]
    assert [sum(b["outcomes"].values()) for b in buckets] == [1] * 5
    assert buckets[1]["outcomes"] == {"win": 1, "loss": 0, "draw": 0}


def _matrix():
    policies = [run_id(arm, seed) for arm in ("decay", "fixed")
                for seed in (1, 2, 3)] + [SERVING, TACTICAL]
    rows = []
    for seed in (10, 11):
        for policy, outcome in zip(
            policies, ["win", "draw", "loss", "loss", "draw", "draw",
                       "loss", "win"],
        ):
            rows.append({
                "seed": seed, "policy_id": policy,
                "opponent_policy": SCRIPTED_LIVE, "core_status": "completed",
                "opening": {"first_seat": {"orders": [seed]}},
                "scores_final": True, "outcome": outcome, "scores": [3, 0],
                "ending_turn": 1, "objective_control": [
                    {"boundary": b, "cycle": 1, "airborne_control": [0, 1, 0]}
                    for b in ("cycle_start", "terminal")
                ],
            })
    return rows


def test_report_keeps_all_models_in_each_seed_block():
    report = comparison_report(_matrix(), (10, 11), (1, 2, 3), 3, {})
    assert report["valid"] and report["verdict"] == "decay supported"
    primary, versus_serving, *_ = report["contrasts"]
    assert primary["seed_blocks"][0] == {
        "seed": 10, "match_points": [2, 0, -1], "objective_margin": [0, 0, 0],
    }
    assert primary["match_points"]["mean"] == 1 / 6
    assert primary["match_points"]["by_model_seed"] == {
        "1": 1, "2": 0, "3": -0.5,
    }
    assert versus_serving["match_points"]["mean"] == 0.5
    assert report["matchups"][0]["objective_control"] == [
        {"boundary": b, "cycle": 1, "games": 2,
         "airborne_control_rate": [0, 1, 0], "mean_objectives": [2, 1]}
        for b in ("cycle_start", "terminal")
    ]


@pytest.mark.parametrize("defect", ["missing", "duplicate", "unexpected",
                                    "opening", "cutoff", "sample"])
def test_incomplete_or_inconsistent_games_have_no_verdict(defect):
    rows = _matrix()
    if defect == "missing":
        rows.pop()
    elif defect == "duplicate":
        rows.append(rows[0])
    elif defect == "unexpected":
        rows[0]["seed"] = 12
    elif defect == "opening":
        rows[0]["opening"]["first_seat"] = None
    elif defect == "cutoff":
        rows[0].update(outcome="cutoff", core_status="in_progress",
                       scores_final=False, cycle_limit=1, cutoff_reason="cap")
    else:
        rows[0]["objective_control"].pop()
    report = comparison_report(rows, (10, 11), (1, 2, 3), 3, {})
    assert not report["valid"] and report["verdict"] is None


def test_control_sampling_preserves_game_and_audit():
    args = (ScenarioTask.load("d_day_crossroads", learner_seat=1), 250000)
    opening = DEFAULT_SCRIPTED_OPENING
    original, plain_trace = play_game(
        *args, SCRIPTED_LIVE, SCRIPTED_LIVE, opening, audit=True,
    )
    sampled, sampled_trace = play_comparison_game(
        *args, TACTICAL, EvaluatedPolicy(SCRIPTED_LIVE), opening, audit=True,
    )
    assert {k: sampled[k] for k in original} == original
    assert plain_trace == sampled_trace
    samples = sampled["objective_control"]
    assert samples[0]["airborne_control"] == [0, 0, 0]
    assert samples[-1]["boundary"] == "terminal"
    assert [s["cycle"] for s in samples[:-1]] == list(
        range(1, original["ending_turn"] + 1),
    )


def _short_configs():
    configs = declared_configs()
    for config in configs.values():
        first_seed = int(config["training_seeds"].split(":")[0])
        config.update(total_timesteps=16, n_steps=8, batch_size=4,
                      checkpoint_interval=1, validation_seeds=[240000],
                      held_out_seeds=[250000],
                      training_seeds=f"{first_seed}:{first_seed + 17}")
    return configs


def _expect_cli_failure(args, capsys, message):
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 1
    assert message in capsys.readouterr().err


def test_plan_rejects_seed_overlap_before_training(tmp_path, monkeypatch):
    configs = _short_configs()
    for config in configs.values():
        config["held_out_seeds"] = config["validation_seeds"]
    monkeypatch.setattr(curriculum_plan, "declared_configs", lambda: configs)
    with pytest.raises(ValueError, match="splits overlap"):
        curriculum_plan.ComparisonPlan.start(tmp_path / "invalid", {})
    assert not list(tmp_path.glob("invalid/runs/*/training.json"))


def test_commands_freeze_and_replay(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    monkeypatch.setattr(curriculum_plan, "declared_configs", _short_configs)
    root = tmp_path / "comparison"
    args = ["--run-dir", str(root)]
    main(["train", *args])
    _expect_cli_failure(["held-out", *args], capsys, "frozen selections")
    main(["validate", *args])

    run = root / "runs" / "decay-9009"
    freeze = run / "freeze.json"
    archive = run / "selected" / "checkpoint.zip"
    original_freeze = freeze.read_bytes()
    original_archive = archive.read_bytes()
    freeze.unlink()
    _expect_cli_failure(["held-out", *args], capsys, "freeze.json")
    freeze.write_bytes(original_freeze)
    archive.write_bytes(b"changed")
    _expect_cli_failure(["held-out", *args], capsys, "artifact digest")
    assert not (root / "held-out").exists()
    archive.write_bytes(original_archive)
    for candidate in root.glob("runs/*/candidates/*/checkpoint.zip"):
        candidate.unlink()

    main(["held-out", *args])
    main(["held-out", *args, "--replay-audit"])
    assert "Replayed 8 held-out audit games exactly" in capsys.readouterr().out
    main(["report", *args])
    assert "Primary verdict:" in capsys.readouterr().out
    _expect_cli_failure(["validate", *args], capsys, "cannot replace")
    assert freeze.read_bytes() == original_freeze
    assert archive.read_bytes() == original_archive
    report = read_json(root / "held-out" / "report.json")
    assert report["valid"] and len(report["matchups"]) == 8
    config = root / "configs" / "decay-9009.json"
    config.write_text(json.dumps(dict(read_json(config), model_seed=4)))
    _expect_cli_failure(["report", *args], capsys, "differs from protocol")
