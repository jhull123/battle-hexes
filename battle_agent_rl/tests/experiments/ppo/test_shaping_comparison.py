"""Increment 18's predeclared comparison, provenance gates, and reports."""

import json

import pytest

from battle_agent_rl.experiments.ppo import shaping_comparison, shaping_plan
from battle_agent_rl.experiments.ppo.curriculum_plan import (
    SERVING, TACTICAL, run_id,
)
from battle_agent_rl.experiments.ppo.curriculum_report import comparison_text
from battle_agent_rl.experiments.ppo.shaping_comparison import (
    main, shaping_report, shaping_verdict,
)
from battle_agent_rl.experiments.ppo.shaping_plan import WEIGHTS
from battle_agent_rl.experiments.ppo.store import read_json


def test_official_protocol_is_paired_with_disjoint_seed_splits():
    by_model = {}
    for config in shaping_plan.declared_configs().values():
        assert config["learner_seat"] == 1
        assert config["total_timesteps"] == 8192
        assert config["n_steps"] * config["checkpoint_interval"] == 2048
        schedule = config["opponent_schedule"]
        assert schedule["epsilon_start"] == schedule["epsilon_end"] == 0.25
        by_model.setdefault(config["model_seed"], []).append(config)
    pools = []
    for seed, first in zip((9012, 9013, 9014), (300000, 310000, 320000)):
        control, half, unit = by_model[seed]
        assert control["training_seeds"] == f"{first}:{first + 8193}"
        assert control["validation_seeds"] == "330000:330024"
        assert control["held_out_seeds"] == "340000:340064"
        assert half == dict(control, objective_control_weight=0.5)
        assert unit == dict(control, objective_control_weight=1.0)
        assert control["objective_control_weight"] == 0.0
        pools.append(range(first, first + 8193))
    pools.extend((range(330000, 330024), range(340000, 340064)))
    assert len(set().union(*pools)) == sum(map(len, pools))


def _game(seed, policy, outcome, turn):
    return {
        "seed": seed, "policy_id": policy, "opponent_policy": "scripted-live",
        "core_status": "completed", "scores_final": True, "outcome": outcome,
        "scores": [2, 1], "ending_turn": turn,
        "opening": {"first_seat": {"orders": [seed]}},
        "objective_control": [
            {"boundary": "cycle_start", "cycle": cycle,
             "airborne_control": [0, 0, 0]}
            for cycle in range(1, turn + 1)
        ] + [{"boundary": "terminal", "cycle": turn,
              "airborne_control": [0, 1, 0]}],
    }


def _matrix():
    rows = []
    for game_seed in range(64):
        for model_seed in (1, 2, 3):
            half = "loss" if game_seed < 10 else (
                "win" if model_seed == 1 else "draw")
            outcomes = ("draw", half, "win")
            for arm, outcome in zip(WEIGHTS, outcomes, strict=True):
                turn = 2 if (game_seed, model_seed, arm) == (
                    0, 1, "half-weight") else 1
                rows.append(_game(game_seed, run_id(arm, model_seed),
                                  outcome, turn))
        rows.extend(_game(game_seed, policy, "draw", 1)
                    for policy in (SERVING, TACTICAL))
    return rows


def test_report_separates_reached_cycles_and_keeps_primary_verdict():
    report = shaping_report(_matrix(), range(64), (1, 2, 3), 3, {})
    assert report["valid"] and report["verdict"] == "inconclusive"
    primary, descriptive, *_ = report["contrasts"]
    assert primary["match_points"]["interval_sums"] == [0, 44]
    assert primary["match_points"]["denominator"] == 384
    assert len(primary["seed_blocks"]) == 64
    assert descriptive["left"] == "unit-weight"
    assert descriptive["match_points"]["mean"] == 0.5
    half = next(row for row in report["arms"] if row["arm"] == "half-weight")
    cycle_two = half["objective_control"][1]
    assert cycle_two == {
        "cycle": 2, "boundary": "cycle_start", "games": 1,
        "conditional_on": "reaching this cycle",
        "airborne_control_rate": [0, 0, 0], "mean_objectives": [3, 0],
    }
    assert half["objective_control"][2]["games"] == 0
    assert half["objective_control"][2]["airborne_control_rate"] is None
    assert half["objective_control"][-1]["boundary"] == "terminal"
    assert half["objective_control"][-1]["mean_objectives"] == [2, 1]
    text = comparison_text(report)
    assert "conditional on reaching that cycle" in text
    assert "compare different subsets" in text
    assert "Arm: half-weight | cycle_start | 2 | 1 |" in text
    assert "half-weight-1 | cycle_start | 2 | 1 |" in text
    assert "Arm: terminal-only | cycle_start | 2 | 0 |" in text
    assert "Arm: half-weight | terminal | 2 | 1 |" in text
    assert shaping_verdict([-2, -1]) == "terminal-only favored"
    assert shaping_verdict([-2, 0]) == "inconclusive"
    assert shaping_verdict([1, 2]) == "half-weight shaping supported"


@pytest.mark.parametrize(
    "defect", ["missing", "duplicate", "opening", "cutoff"],
)
def test_invalid_matrix_has_no_verdict(defect):
    rows = _matrix()
    if defect == "missing":
        rows.pop()
    elif defect == "duplicate":
        rows.append(rows[0])
    elif defect == "opening":
        rows[0]["opening"]["first_seat"] = None
    else:
        rows[0].update(outcome="cutoff", core_status="in_progress",
                       scores_final=False, cycle_limit=1, cutoff_reason="cap")
    report = shaping_report(rows, range(64), (1, 2, 3), 3, {})
    assert not report["valid"] and report["verdict"] is None


def _short_configs():
    configs = shaping_plan.declared_configs()
    for config in configs.values():
        first_seed = int(config["training_seeds"].split(":")[0])
        config.update(total_timesteps=16, n_steps=8, batch_size=4,
                      checkpoint_interval=1, validation_seeds=[330000],
                      held_out_seeds=[340000],
                      training_seeds=f"{first_seed}:{first_seed + 17}")
    return configs


def _reject(args, capsys, reason):
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 1
    assert reason in capsys.readouterr().err


def _check_validation_binding(root, args, override, capsys):
    plan = root / "plan.json"
    original = plan.read_bytes()
    unbound = read_json(plan)
    unbound["runtime"].pop("git_commit")
    plan.write_text(json.dumps(unbound))
    _reject(args, capsys, "clean source commit")
    plan.write_bytes(original)
    commit = override["git_commit"]
    override["git_commit"] = "b" * 40
    _reject(args, capsys, "differs from the plan")
    rebound = read_json(plan)
    rebound["runtime"]["git_commit"] = override["git_commit"]
    plan.write_text(json.dumps(rebound))
    _reject(args, capsys, "runtime differs from the plan")
    plan.write_bytes(original)
    override["git_commit"] = commit
    assert not list(root.glob("runs/*/validation"))


def test_commands_check_source_and_runtime_and_replay(tmp_path, monkeypatch,
                                                      capsys):
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    monkeypatch.setattr(shaping_plan.ShapingPlan, "configs",
                        staticmethod(_short_configs))
    actual_runtime = shaping_comparison.runtime_record
    override = {"git_commit": "a" * 40, "git_dirty": True}

    def record(command, **kwargs):
        return dict(actual_runtime(command, **kwargs), **override)

    monkeypatch.setattr(shaping_comparison, "runtime_record", record)
    root = tmp_path / "shaping"
    args = ["--run-dir", str(root)]
    _reject(["train", *args], capsys, "clean source commit")
    assert not root.exists()
    override["git_dirty"] = False
    main(["train", *args])
    plan = root / "plan.json"
    original = plan.read_bytes()
    _check_validation_binding(root, ["validate", *args], override, capsys)
    _reject(["held-out", *args], capsys, "all frozen selections")
    main(["validate", *args])
    override["torch_build"] = "different build"
    _reject(["held-out", *args], capsys, "differs from the plan")
    assert not (root / "held-out").exists()
    override.pop("torch_build")
    for candidate in root.glob("runs/*/candidates/*/checkpoint.zip"):
        candidate.unlink()
    main(["held-out", *args])
    override["git_dirty"] = True
    replay = ["held-out", *args, "--replay-audit"]
    _reject(replay, capsys, "clean source commit")
    assert not (root / "held-out" / "replay-verification.json").exists()
    override["git_dirty"] = False
    main(replay)
    assert "Replayed 11 held-out audit games exactly" in (
        capsys.readouterr().out)
    main(["report", *args])
    report_path = root / "held-out" / "report.txt"
    assert capsys.readouterr().out == report_path.read_text()
    assert plan.read_bytes() == original
