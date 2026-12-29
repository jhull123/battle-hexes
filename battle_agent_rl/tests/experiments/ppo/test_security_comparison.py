"""Increment 21 CLI, retained validation gate, and tactical review."""

import json
from shutil import copyfile

import pytest

from battle_agent_rl.experiments.ppo import (
    curriculum_evaluation, evaluation, security_comparison,
)
from battle_agent_rl.experiments.ppo.movement_audit import tactical_review
from battle_agent_rl.experiments.ppo.security_comparison import (
    SecurityPlan, declared_configs, main, security_verdict,
)
from battle_agent_rl.experiments.ppo.store import read_json
from battle_agent_rl.ppo.artifacts import digest, write_json


def test_official_protocol_pairs_only_security_weight_and_keeps_splits():
    configs = declared_configs()
    assert len(configs) == 6
    pools = []
    for seed, first in zip((9022, 9023, 9024), (350000, 360000, 370000)):
        base = configs[f"terminal-only-{seed}"]
        shaped = configs[f"security-half-weight-{seed}"]
        assert shaped == dict(base, objective_security_weight=0.5)
        assert base["objective_security_weight"] == 0.0
        assert base["objective_control_weight"] == 0.0
        assert base["training_seeds"] == f"{first}:{first + 8193}"
        assert base["validation_seeds"] == "380000:380024"
        assert base["held_out_seeds"] == "390000:390064"
        assert base["total_timesteps"] == 8192
        assert base["n_steps"] == 128
        assert base["batch_size"] == 64
        assert base["checkpoint_interval"] == 16
        opponent = base["opponent_schedule"]
        assert opponent["epsilon_start"] == opponent["epsilon_end"] == 0.25
        pools.append(range(first, first + 8193))
    pools.extend((range(380000, 380024), range(390000, 390064)))
    assert len(set().union(*pools)) == sum(map(len, pools))


@pytest.mark.parametrize(("bounds", "expected"), [
    ((1, 2), "security shaping supported"),
    ((-2, -1), "terminal-only favored"),
    ((0, 2), "inconclusive"),
    ((-2, 0), "inconclusive"),
])
def test_verdict_uses_strict_bounds(bounds, expected):
    assert security_verdict(bounds) == expected


def _bounded_configs():
    configs = declared_configs()
    for config in configs.values():
        first = int(config["training_seeds"].split(":")[0])
        config.update(total_timesteps=32, n_steps=8, batch_size=4,
                      checkpoint_interval=1, validation_seeds=[380000, 380001],
                      held_out_seeds=[390000, 390001, 390002],
                      training_seeds=f"{first}:{first + 33}")
    return configs


def _reject(args, capsys, message):
    with pytest.raises(SystemExit) as error:
        main(args)
    assert error.value.code == 1
    assert message in capsys.readouterr().err


def _check_all_arm_gate(root, args, monkeypatch, capsys):
    late = root / "runs" / "security-half-weight-9024"
    archive = late / "candidates" / "step-000000032" / "checkpoint.zip"
    original = archive.read_bytes()
    archive.write_bytes(b"not a checkpoint")
    with monkeypatch.context() as patch:
        games = []
        patch.setattr(evaluation, "play_game",
                      lambda *a, **kw: games.append((a, kw)))
        _reject(["validate", *args], capsys, "Checkpoint digest mismatch")
        assert not games
    assert not (root / "freeze.json").exists()
    for run in (root / "runs").iterdir():
        assert not (run / "freeze.json").exists()
        assert not (run / "selected").exists()
        assert not (run / "validation").exists()
    archive.write_bytes(original)


def _rebind(root, run, freeze):
    path = run / "freeze.json"
    write_json(path, freeze)
    experiment_path = root / "freeze.json"
    experiment = read_json(experiment_path)
    experiment["runs"][run.name].update(
        checkpoint=freeze["checkpoint"], freeze_sha256=digest(path),
    )
    write_json(experiment_path, experiment)


def _check_held_out_gate(root, args, monkeypatch, capsys):
    run = root / "runs" / "security-half-weight-9024"
    freeze_path = run / "freeze.json"
    original = (freeze_path.read_bytes(), (root / "freeze.json").read_bytes())
    freeze = read_json(freeze_path)
    path = run / "validation" / "games-000000032.json"
    original_games = path.read_bytes()
    original_result = read_json(path)
    candidate = original_result["checkpoint"]["path"]
    cases = {
        "missing": original_result["games"][:1],
        "duplicate": original_result["games"][:1] * 2,
        "unexpected": [dict(row, seed=390000)
                       for row in original_result["games"]],
        "cutoff": [dict(row, cutoff_reason="cap")
                   for row in original_result["games"]],
    }
    with monkeypatch.context() as patch:
        games = []
        patch.setattr(curriculum_evaluation, "play_game",
                      lambda *a, **kw: games.append((a, kw)))
        for defect, rows in cases.items():
            write_json(path, dict(original_result, games=rows))
            freeze["validation_evidence"]["results_sha256"][candidate] = (
                digest(path)
            )
            _rebind(root, run, freeze)
            message = {
                "missing": "complete, uncapped matrix",
                "duplicate": "duplicate matchup",
                "unexpected": "Unexpected",
                "cutoff": "Invalid validation game",
            }[defect]
            _reject(["held-out", *args], capsys, message)
        path.write_bytes(original_games)
        _check_incorrect_winner(root, run, args, capsys, original)
        assert not games
    for file, data in zip((freeze_path, root / "freeze.json"), original):
        file.write_bytes(data)
    assert not (root / "held-out").exists()


def _check_incorrect_winner(root, run, args, capsys, original):
    freeze = json.loads(original[0])
    selected = run / "selected"
    names = ("checkpoint.zip", "manifest.json")
    selected_bytes = {name: (selected / name).read_bytes() for name in names}
    wrong = freeze["validation_ranking"][1]["checkpoint"]
    for name in names:
        copyfile(run / wrong["path"] / name, selected / name)
    freeze["checkpoint"] = wrong
    for flags in ([], ["--replay-audit"]):
        _rebind(root, run, freeze)
        _reject(["held-out", *args, *flags], capsys,
                "Frozen checkpoint did not win validation")
    report_path = run / "validation" / "report.json"
    original_report = report_path.read_bytes()
    report = read_json(report_path)
    ranking = freeze["validation_ranking"]
    ranking[0], ranking[1] = ranking[1], ranking[0]
    write_json(report_path, dict(report, ranking=ranking))
    freeze["validation_evidence"]["report_sha256"] = digest(report_path)
    _rebind(root, run, freeze)
    _reject(["held-out", *args], capsys,
            "Stored ranking differs from retained games")
    report_path.write_bytes(original_report)
    for name, data in selected_bytes.items():
        (selected / name).write_bytes(data)


def test_bounded_commands_and_preflight(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    monkeypatch.setattr(
        SecurityPlan, "configs", staticmethod(_bounded_configs),
    )
    actual_runtime = security_comparison.runtime_record
    override = {"git_commit": "a" * 40, "git_dirty": True}

    def runtime(command, **kwargs):
        return dict(actual_runtime(command, **kwargs), **override)

    monkeypatch.setattr(security_comparison, "runtime_record", runtime)
    root = tmp_path / "security"
    args = ["--run-dir", str(root)]
    _reject(["train", *args], capsys, "clean source commit")
    assert not root.exists()
    override["git_dirty"] = False
    main(["train", *args])
    _check_all_arm_gate(root, args, monkeypatch, capsys)
    main(["validate", *args])
    override["torch_build"] = "different build"
    _reject(["held-out", *args], capsys, "differs from the plan")
    override.pop("torch_build")
    _check_held_out_gate(root, args, monkeypatch, capsys)
    for candidate in root.glob("runs/*/candidates/*/checkpoint.zip"):
        candidate.unlink()
    main(["held-out", *args])
    held_out = root / "held-out"
    assert len(read_json(held_out / "games.json")) == 24
    assert len(read_json(held_out / "tactical-review.json")["pairs"]) == 9
    main(["held-out", *args, "--replay-audit"])
    assert "Replayed 24 held-out audit games exactly" in (
        capsys.readouterr().out)
    main(["report", *args])
    assert capsys.readouterr().out == (held_out / "report.txt").read_text()


def _review_game(seed, arm, first_occupation, phases, orders=()):
    return {
        "game": {
            "seed": seed, "policy_id": f"{arm}-9022",
            "seats": [{"player": "Airborne"}, {"player": "Wehrmacht"}],
            "evaluated_seat": 1,
            "objective_control": [
                {"boundary": "cycle_start", "cycle": cycle,
                 "airborne_control": [0, int(cycle >= first_occupation)]}
                for cycle in range(1, 5)
            ],
        },
        "trace": {
            "learner_movement": [
                {"cycle": cycle, "boundary": boundary}
                for cycle in phases for boundary in ("start", "end")
            ],
            "transitions": [
                {"orders": orders, "defensive_fire": [], "combats": []}
            ],
        },
    }


def test_tactical_review_resolves_first_cycle_per_policy_and_keeps_holds():
    base, security = "terminal-only", "security-half-weight"
    hold = dict(turn_number=2, role="learner", path=[[3, 4]])
    games = [
        _review_game(7, base, 2, [1, 2], [hold]),
        _review_game(7, security, 3, [1, 2, 3, 4]),
        _review_game(8, base, 5, [1, 2, 3, 4]),
        _review_game(8, security, 4, [1, 2, 3]),
    ]
    review = tactical_review(games, [7, 8], [9022], [base, security],
                             [(1, 2), (3, 4)])
    policies = review["pairs"][0]["policies"]
    assert policies[base]["opening"]["cycle"] == 1
    assert policies[base]["first_response"]["orders"] == [hold]
    response = policies[security]["first_response"]
    assert response["cycle"] == 3 and response["orders"] == []
    assert response["airborne_occupied_at_cycle_start"] == [(3, 4)]
    policies = review["pairs"][1]["policies"]
    assert policies[base]["first_response"]["absent"] == "no qualifying cycle"
    response = policies[security]["first_response"]
    assert response["absent"] == "core ended before movement"
    assert response["cycle"] == 4
