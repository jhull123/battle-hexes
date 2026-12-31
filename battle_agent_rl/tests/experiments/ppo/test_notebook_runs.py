"""Exercise the notebook campaign client and its read-only failure paths."""

from pathlib import Path
from shutil import copy2, copytree

import pytest

from battle_agent_rl.experiments.ppo import notebook_runs
from battle_agent_rl.experiments.ppo.notebook_analysis import (
    held_out_diagnostics, training_diagnostics, validation_diagnostics,
)
from battle_agent_rl.experiments.ppo.notebook_runs import NotebookCampaigns
from battle_agent_rl.experiments.ppo.store import read_json
from battle_agent_rl.ppo.artifacts import digest, write_json


ROOT = Path(__file__).resolve().parents[4]
STAGES = ("train", "validate", "held-out")
SECURITY_FIELDS = {
    "objective_control_shaping_reward", "objective_security_shaping_reward",
    "security_phi_before", "security_phi_after",
}


@pytest.fixture(scope="module")
def smoke(tmp_path_factory):
    root = tmp_path_factory.mktemp("ppo-notebook")
    config = read_json(
        ROOT / "specs/ppo-agent/evidence/14-crossroads-curriculum-smoke.json",
    )
    config.update(
        total_timesteps=32, n_steps=16, batch_size=8, checkpoint_interval=1,
        training_seeds=list(range(50000, 50033)), validation_seeds=[50100],
        held_out_seeds=[50200, 50201], model_seed=23,
        objective_control_weight=0.0,
    )
    configs = {
        "terminal": config,
        "security": {**config, "objective_security_weight": 0.5},
    }
    runs = NotebookCampaigns(ROOT, root, configs, mode="pilot")
    training, selections, games = [runs.run_stage(stage) for stage in STAGES]
    assert all(record["accepted_orders"] == 32 for record in training.values())
    assert selections.keys() == configs.keys()
    assert all(len(rows) == 2 for rows in games.values())
    assert training["security"]["training_reward"][
        "objective_security_weight"
    ] == 0.5
    return root, configs


def _snapshot(root):
    return {path.relative_to(root): (digest(path), path.stat().st_mtime_ns)
            for path in root.rglob("*") if path.is_file()}


def _copy_run(smoke, destination, *, training_only=False):
    source, configs = smoke
    config_path = destination / "configs/terminal.json"
    config_path.parent.mkdir(parents=True)
    copy2(source / "configs/terminal.json", config_path)
    run_dir = destination / "runs/terminal"
    copytree(source / "runs/terminal", run_dir,
             ignore=(lambda _, names: set(names) & {
                 "validation", "selected", "freeze.json", "held-out",
             }) if training_only else None)
    return {"terminal": configs["terminal"]}, run_dir, config_path


@pytest.fixture
def forbid_campaign(monkeypatch):
    def fail(*args):
        pytest.fail(f"Unexpected campaign invocation: {args}")

    monkeypatch.setattr(notebook_runs, "_invoke_campaign", fail)


def test_reuses_completed_evidence_in_both_modes(smoke, forbid_campaign):
    root, configs = smoke
    before = _snapshot(root)
    pilot = NotebookCampaigns(ROOT, root, configs, mode="pilot")
    load_only = NotebookCampaigns(ROOT, root, configs, mode="load-only")
    for stage in STAGES:
        loaded = load_only.run_stage(stage)
        assert loaded.keys() == configs.keys()
        assert pilot.run_stage(stage) == loaded
    assert _snapshot(root) == before


def test_load_only_analyzes_available_stages_across_runs(
        smoke, tmp_path, forbid_campaign):
    configs, _, _ = _copy_run(smoke, tmp_path, training_only=True)
    source, saved_configs = smoke
    copy2(source / "configs/security.json", tmp_path / "configs/security.json")
    copytree(source / "runs/security", tmp_path / "runs/security")
    configs.update(security=saved_configs["security"],
                   pending=configs["terminal"])
    runs = NotebookCampaigns(ROOT, tmp_path, configs, mode="load-only")
    before = _snapshot(tmp_path)

    training, selections, games = [runs.run_stage(stage) for stage in STAGES]
    assert training.keys() == {"terminal", "security"}
    diagnostics = {name: training_diagnostics(record, window=2)
                   for name, record in training.items()}
    assert all(result["candidate_steps"] == [16, 32]
               for result in diagnostics.values())
    assert selections.keys() == games.keys() == {"security"}
    rows = validation_diagnostics(selections, opponent="scripted-live")
    assert [row["run_id"] for row in rows] == ["security", "security"]
    assert sum(row["selected"] for row in rows) == 1
    assert held_out_diagnostics(games, scheduled={"security": 2})[
        "security"
    ]["completed"] == 2
    assert _snapshot(tmp_path) == before


def test_orphaned_held_out_fails_before_any_work(
        smoke, tmp_path, forbid_campaign):
    configs, run_dir, _ = _copy_run(smoke, tmp_path, training_only=True)
    (run_dir / "held-out").mkdir()
    # Even an earlier run with wholly absent training must stay untouched.
    runs = NotebookCampaigns(
        ROOT, tmp_path, {"earlier": configs["terminal"], **configs},
        mode="pilot",
    )
    before = _snapshot(tmp_path)
    for stage in ("train", "validate"):
        with pytest.raises(ValueError, match="Orphaned held-out"):
            runs.run_stage(stage)
    assert _snapshot(tmp_path) == before
    assert not runs.run_dirs["earlier"].exists()
    assert not (run_dir / "validation").exists()
    assert not (run_dir / "freeze.json").exists()


def test_wholly_absent_validation_runs_only_in_pilot(
        smoke, tmp_path, monkeypatch):
    configs, run_dir, _ = _copy_run(smoke, tmp_path, training_only=True)
    calls = []

    def validate(*args):
        _, stage, _, destination = args
        calls.append(stage)
        assert stage == "validate"
        source = smoke[0] / "runs/terminal"
        for name in ("selected", "validation"):
            copytree(source / name, destination / name)
        copy2(source / "freeze.json", destination / "freeze.json")

    monkeypatch.setattr(notebook_runs, "_invoke_campaign", validate)
    load_only = NotebookCampaigns(ROOT, tmp_path, configs, mode="load-only")
    assert load_only.run_stage("validate") == {}
    assert not calls
    assert not (run_dir / "validation").exists()

    pilot = NotebookCampaigns(ROOT, tmp_path, configs, mode="pilot")
    assert pilot.run_stage("validate").keys() == configs.keys()
    assert calls == ["validate"]
    pilot = NotebookCampaigns(
        ROOT, tmp_path, {**configs, "missing": configs["terminal"]},
        mode="pilot",
    )
    with pytest.raises(ValueError, match="Freeze all configured runs"):
        pilot.run_stage("held-out")
    assert calls == ["validate"]
    assert not (run_dir / "held-out").exists()


@pytest.mark.parametrize(("problem", "expected"), [
    ("mismatched", "configuration differs"),
    ("partial", "validation"),
    ("archive", "digest mismatch"),
    ("ranking", "Stored ranking differs"),
    ("binding", "Freeze does not bind"),
    ("duplicate", "duplicate matchup"),
    ("missing", "complete retained games"),
    ("policy-digest", "does not match its campaign identity"),
    ("artifact-identity", "frozen policy identity"),
    ("step-identity", "frozen policy identity"),
    ("model-seed-identity", "frozen policy identity"),
    ("policy-id-identity", "frozen policy identity"),
    ("unknown", "Unsupported campaign plan format"),
    ("reward-field", "Invalid reward component"),
])
def test_inconsistent_evidence_is_not_replaced(
        smoke, tmp_path, forbid_campaign, problem, expected):
    configs, run_dir, config_path = _copy_run(smoke, tmp_path)
    _change_evidence(run_dir, config_path, problem)
    before = _snapshot(tmp_path)
    runs = NotebookCampaigns(ROOT, tmp_path, configs, mode="pilot")
    with pytest.raises(ValueError, match=expected):
        runs.run_stage("held-out")
    assert _snapshot(tmp_path) == before


def _change_evidence(run_dir, config_path, problem):
    if problem == "mismatched":
        write_json(config_path, {**read_json(config_path), "model_seed": 24})
    elif problem == "partial":
        (run_dir / "validation/report.json").unlink()
    elif problem == "archive":
        (run_dir / "selected/checkpoint.zip").write_bytes(b"changed")
    elif problem in ("ranking", "binding"):
        _change_freeze(run_dir, problem)
    elif problem in ("duplicate", "missing"):
        _change_game_count(run_dir, problem)
    elif problem in ("artifact-identity", "step-identity",
                     "model-seed-identity", "policy-id-identity"):
        _change_game_identity(run_dir, problem)
    elif problem in ("unknown", "policy-digest", "reward-field"):
        _change_training_evidence(run_dir, problem)


def _change_freeze(run_dir, problem):
    path = run_dir / "freeze.json"
    freeze = read_json(path)
    if problem == "ranking":
        freeze["validation_ranking"].reverse()
    else:
        freeze["validation_evidence"] = None
    write_json(path, freeze)


def _change_game_count(run_dir, problem):
    path = run_dir / "held-out/games.json"
    first, second = read_json(path)
    write_json(path, [first, first] if problem == "duplicate" else [second])


def _change_game_identity(run_dir, problem):
    path = run_dir / "held-out/games.json"
    rows = read_json(path)
    row = rows[0]
    if problem == "artifact-identity":
        row["artifact"] = dict(row["artifact"], path="candidates/wrong")
    elif problem == "step-identity":
        row["step"] += 1
    elif problem == "model-seed-identity":
        row["model_seed"] += 1
    else:
        row["policy_id"] = "different-policy"
    write_json(path, rows)


def _change_training_evidence(run_dir, problem):
    path = run_dir / ("plan.json" if problem == "unknown" else "training.json")
    training = read_json(path)
    if problem == "unknown":
        training["plan_format_version"] = 99
    elif problem == "policy-digest":
        training["candidates"][0]["policy_sha256"] = "0" * 64
    else:
        del training["reward_steps"][0][
            "objective_security_shaping_reward"
        ]
    write_json(path, training)


def test_rejects_checkout_alias_before_writing(tmp_path, forbid_campaign):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    link = tmp_path / "output"
    link.symlink_to(checkout, target_is_directory=True)
    with pytest.raises(ValueError, match="outside the checkout"):
        NotebookCampaigns(checkout, link, {}, mode="pilot")
    assert not list(checkout.iterdir())


@pytest.mark.parametrize("version", [None, 1])
def test_historical_reward_formats(
        smoke, tmp_path, forbid_campaign, version):
    configs, run_dir, config_path = _copy_run(
        smoke, tmp_path, training_only=True,
    )
    _write_historical_training(run_dir, config_path, version)
    before = _snapshot(tmp_path)
    request = {**configs["terminal"], "objective_security_weight": 0}
    runs = NotebookCampaigns(
        ROOT, tmp_path, {"terminal": request}, mode="load-only",
    )
    assert runs.run_stage("train")["terminal"] == read_json(
        run_dir / "training.json",
    )
    assert _snapshot(tmp_path) == before

    request["objective_security_weight"] = 0.5
    runs = NotebookCampaigns(
        ROOT, tmp_path, {"terminal": request}, mode="load-only",
    )
    with pytest.raises(ValueError, match="configuration differs"):
        runs.run_stage("train")

    if version == 1:
        training_path = run_dir / "training.json"
        training = read_json(training_path)
        training["reward_steps"][0]["objective_security_shaping_reward"] = 0
        write_json(training_path, training)
        with pytest.raises(ValueError, match="Unexpected reward components"):
            NotebookCampaigns(
                ROOT, tmp_path, configs, mode="load-only",
            ).run_stage("train")


def _write_historical_training(run_dir, config_path, version):
    """Express the terminal-only fixture in an older campaign format."""
    config = read_json(config_path)
    config.pop("objective_security_weight")
    plan_path = run_dir / "plan.json"
    plan = read_json(plan_path)
    plan["config"] = config
    reward = {
        "version": 1,
        "definition": "terminal_plus_objective_control_potential",
        "objective_control_weight": 0.0, "gamma": 0.99,
    }
    training_path = run_dir / "training.json"
    training = read_json(training_path)
    if version == 1:
        plan.update(plan_format_version=1, training_reward=reward)
        training["training_reward"] = reward
        training["reward_steps"] = [
            {key: val for key, val in row.items()
             if key not in SECURITY_FIELDS}
            for row in training["reward_steps"]
        ]
    else:
        config.pop("objective_control_weight")
        for field in ("plan_format_version", "training_reward"):
            plan.pop(field)
        for field in ("training_reward", "reward_steps"):
            training.pop(field)
    write_json(config_path, config)
    write_json(plan_path, plan)
    training["plan_sha256"] = digest(plan_path)
    for candidate in training["candidates"]:
        manifest_path = run_dir / candidate["path"] / "manifest.json"
        manifest = read_json(manifest_path)
        if version == 1:
            manifest["training"]["reward"] = reward
        else:
            manifest["training"].pop("reward")
        write_json(manifest_path, manifest)
        candidate["manifest_sha256"] = digest(manifest_path)
    write_json(training_path, training)
