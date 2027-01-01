"""Check experiment planning and paired analysis with small notebook inputs."""

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from battle_agent_rl.experiments.ppo import (
    notebook_evidence, notebook_runs,
)
from battle_agent_rl.experiments.ppo.notebook_analysis import (
    provenance_diagnostics,
)
from battle_agent_rl.experiments.ppo.notebook_comparison import (
    fixed_replicates, weight_contrasts,
)
from battle_agent_rl.experiments.ppo.notebook_design import (
    Contrast, resolve_weight_comparison,
)
from battle_agent_rl.experiments.ppo.notebook_runs import (
    NotebookCampaigns, read_archived_json,
)
from battle_agent_rl.experiments.ppo.store import read_json
from battle_agent_rl.ppo.artifacts import write_json


ROOT = Path(__file__).resolve().parents[4]
ARCHIVE = (ROOT / "battle_agent_rl/campaigns/ppo"
           / "18-crossroads-objective-control/records.tar.gz")


def design_for_test(**overrides):
    template = read_archived_json(ARCHIVE, "./plan.json")["runs"][
        "terminal-only-9012"
    ]["config"]
    return resolve_weight_comparison("weight-test", template, **{
        "arms": {"base": 0.1, "mid": 0.25, "high": 0.9},
        "model_seeds": (11, 12),
        "training_pools": {11: range(100, 125), 12: range(200, 225)},
        "training": {"total_timesteps": 24, "n_steps": 8, "batch_size": 4,
                     "checkpoint_interval": 1},
        "validation_seeds": [300], "held_out_seeds": [400, 401],
        "fixed_steps": (24, 8, 16), "reference": "base",
        "extra_pairs": {("mid", "high"): (16,)},
        **overrides,
    })


def test_changed_arms_steps_and_subset_contrasts():
    design = design_for_test()
    assert len(design.configs) == 6
    assert design.game_counts() == {
        "validation": 18, "selected": 12, "fixed": 36,
    }
    assert design.steps == (8, 16, 24)
    assert len(design.contrasts) == 16
    assert Contrast("mid", 16, "high", 16) in design.contrasts
    assert Contrast("mid", 8, "high", 8) not in design.contrasts
    assert Contrast("high", 24, "high", 8) in design.contrasts
    for seed in design.model_seeds:
        matched = [design.configs[design.run_ids[arm, seed]]
                   for arm in design.arms]
        assert all(config.training_seeds == matched[0].training_seeds
                   for config in matched)


def test_default_design():
    arms = {"terminal": 0.0, "half": 0.5, "three-quarter": 0.75, "unit": 1.0}
    design = design_for_test(
        arms=arms, model_seeds=(9012, 9013, 9014),
        training_pools={9012: range(700000, 716385),
                        9013: range(720000, 736385),
                        9014: range(740000, 756385)},
        training={"total_timesteps": 16384, "objective_security_weight": 0.0},
        reference="terminal", validation_seeds=range(330000, 330024),
        held_out_seeds=range(760000, 760064), fixed_steps=(8192, 16384),
        extra_pairs={("three-quarter", "half"): None,
                     ("three-quarter", "unit"): None},
    )
    assert len(design.configs) == 12
    assert design.game_counts() == {
        "validation": 2304, "selected": 768, "fixed": 1536,
    }
    assert len(design.contrasts) == 14
    for step in design.steps:
        extra = Contrast("three-quarter", step, "unit", step)
        assert extra in design.contrasts
        assert Contrast("half", step, "terminal", step) in design.contrasts
    assert Contrast("terminal", 16384, "terminal", 8192) in design.contrasts


@pytest.mark.parametrize(("overrides", "message"), [
    ({"training_pools": {11: range(100, 125), 12: range(120, 145)}},
     "overlap"),
    ({"held_out_seeds": [101, 400]}, "overlap"),
    ({"fixed_steps": (8, 9)}, "planned checkpoints"),
    ({"fixed_steps": (8, 8)}, "planned checkpoints"),
    ({"reference": "unknown"}, "reference arm"),
    ({"extra_pairs": {("mid", "unknown"): None}}, "Invalid contrast arms"),
    ({"extra_pairs": {("mid", "high"): (12,)}},
     "Invalid comparison steps"),
])
def test_rejects_invalid_design(overrides, message):
    with pytest.raises(ValueError, match=message):
        design_for_test(**overrides)


def _fixed_games(design, arm, seed):
    config = design.configs[design.run_ids[arm, seed]]
    games = []
    for step in design.steps:
        identity = {"steps": step, "checkpoint_sha256": f"{arm}/{seed}/{step}"}
        win = arm == "mid" and step >= 16
        for game_seed in config.held_out_seeds:
            games.append({
                "seed": game_seed, "model_seed": seed, "step": step,
                "artifact": identity, "scores_final": True,
                "checkpoint_sha256": identity["checkpoint_sha256"],
                "evaluated_policy": "ppo", "opponent_policy": "scripted-live",
                "evaluated_seat": 1, "cycle_limit": 8,
                "core_status": "completed", "cutoff_reason": None,
                "opening": {"first_seat": {"seed": game_seed}},
                "outcome": "win" if win else "loss",
                "scores": [2, 1] if win else [1, 2],
            })
    plan = {"config": config.model_dump(), "protocol": config.protocol}
    return {"plan": plan, "games": games}


def test_grouped_equal_step_and_budget_effects():
    design = design_for_test()
    fixed = {run: _fixed_games(design, arm, seed)
             for (arm, seed), run in design.run_ids.items()}
    groups = fixed_replicates(design, fixed)
    same_step = Contrast("mid", 16, "high", 16)
    budget = Contrast("mid", 16, "mid", 8)
    design = replace(design, contrasts=(same_step, budget))
    effects, pending = weight_contrasts(design, groups)
    assert not pending
    for contrast in (same_step, budget):
        assert effects[contrast]["win"]["estimate"] == 100
        assert effects[contrast]["margin"]["estimate"] == 2
        assert effects[contrast]["block_count"] == 2
    groups["high", 16].pop(12)
    effects, pending = weight_contrasts(design, groups)
    assert pending[same_step] == [("high", 16, 12)]
    assert effects.keys() == {budget}
    group = groups["mid", 16][11].games
    group[0]["opening"]["first_seat"] = {}
    with pytest.raises(ValueError, match="opening differs"):
        weight_contrasts(design, groups)
    group.pop()
    with pytest.raises(ValueError, match="completed final game"):
        weight_contrasts(design, groups)


@pytest.fixture
def runtime():
    return {
        "git_commit": "a" * 40, "git_dirty": False, "architecture": "x86_64",
        "versions": {"python": "3.12.16", "torch": "2.5.1+cpu"},
        "dependencies": {},
    }


@pytest.fixture
def workflow(tmp_path, monkeypatch):
    monkeypatch.delenv("BATTLE_HEXES_NOTEBOOK_MODE", raising=False)
    design = design_for_test()
    runs = NotebookCampaigns(ROOT, tmp_path, design=design)
    stages = {name: {} for name in runs.configs}
    calls = []

    def invoke(_, stage, config, directory, *, steps=()):
        calls.append(stage)
        assert config.is_file()
        assert runs.protocol.verify(has_evidence=True)
        assert steps == (design.steps if stage == "fixed-checkpoints" else ())
        if stage == "train":
            stages[directory.name][stage] = {"initial_policy_sha256": "same"}
        else:
            stages[directory.name][stage] = {}

    monkeypatch.setattr(notebook_runs, "_invoke_campaign", invoke)
    monkeypatch.setattr(NotebookCampaigns, "_read",
                        lambda _, name: stages[name])
    return design, runs, stages, calls


def test_default_runs_missing_stages_and_keeps_results_separate(workflow):
    _, runs, stages, calls = workflow
    assert len(runs.run_stage("train")) == 6
    name = next(iter(stages))
    stages[name]["validate"] = {}
    for stage in ("fixed-checkpoints", "held-out"):
        with pytest.raises(ValueError, match="Freeze all configured runs"):
            runs.run_stage(stage)
    assert calls == ["train"] * 6
    assert len(runs.run_stage("validate")) == 6
    assert len(runs.run_stage("fixed-checkpoints")) == 6
    assert all("held-out" not in records for records in stages.values())
    assert len(runs.run_stage("held-out")) == 6
    assert len(runs.run_stage("fixed-checkpoints")) == 6
    assert calls == (["train"] * 6 + ["validate"] * 5
                     + ["fixed-checkpoints"] * 6 + ["held-out"] * 6)


def test_resume_reports_mixed_provenance(workflow, runtime):
    _, runs, stages, calls = workflow
    runs.run_stage("train")
    original = runs.protocol.path.read_bytes()
    reference, other = sorted(stages)[:2]
    stages[reference]["provenance"] = {"train": runtime}
    stages[other]["provenance"] = {
        "train": dict(runtime, git_commit="b" * 40, git_dirty=True,
                      dependencies={"pydantic": "2.14.2"}),
        "validate": None,
    }
    assert len(runs.run_stage("validate")) == 6
    assert calls == ["train"] * 6 + ["validate"] * 6
    assert runs.protocol.path.read_bytes() == original
    diagnostics = provenance_diagnostics(runs.provenance)
    assert diagnostics["reference_run"] == reference
    by_stage = {(row["run"], row["stage"]): row
                for row in diagnostics["stages"]}
    assert by_stage[reference, "train"]["differences"] == []
    assert by_stage[other, "train"]["differences"] == [
        "git_commit", "git_dirty", "dependencies",
    ]
    assert by_stage[other, "validate"]["provenance available"] is False


@pytest.mark.parametrize("version", [1, 2])
def test_original_experiment_records_still_load(workflow, runtime, version):
    _, runs, _, _ = workflow
    record = dict(runs.protocol.record, version=version, runtime=runtime)
    write_json(runs.protocol.path, record)
    assert runs.protocol.verify(has_evidence=True)
    assert len(runs.run_stage("train")) == 6
    assert read_json(runs.protocol.path) == record


def test_load_only_environment_does_not_launch_or_write(
        tmp_path, workflow, monkeypatch):
    design, _, stages, calls = workflow
    monkeypatch.setenv("BATTLE_HEXES_NOTEBOOK_MODE", "load-only")
    reader = NotebookCampaigns(ROOT, tmp_path, design=design)
    assert reader.run_stage("train") == {}
    assert not list(tmp_path.iterdir())
    reader.protocol.save()
    original = reader.protocol.path.read_bytes()
    name = next(iter(stages))
    stages[name]["train"] = {"initial_policy_sha256": "same"}
    assert set(reader.run_stage("train")) == {name}
    assert not calls
    assert reader.protocol.path.read_bytes() == original


def test_fixed_evidence_requires_all_freezes(workflow):
    _, runs, stages, calls = workflow
    runs.run_stage("train")
    name = next(iter(stages))
    stages[name].update({"validate": {}, "fixed-checkpoints": {}})
    with pytest.raises(ValueError, match="not all runs are frozen"):
        runs.run_stage("validate")
    assert calls == ["train"] * 6


def test_resume_requires_saved_protocol(workflow):
    design, runs, _, calls = workflow
    runs.run_stage("train")
    original = runs.protocol.path.read_bytes()
    changed = replace(design, contrasts=design.contrasts[:-1])
    with pytest.raises(ValueError, match="Saved experiment protocol differs"):
        NotebookCampaigns(
            ROOT, runs.output, design=changed, mode="load-only",
        ).run_stage("train")
    assert runs.protocol.path.read_bytes() == original
    runs.protocol.path.unlink()
    with pytest.raises(ValueError, match="Missing experiment protocol"):
        runs.run_stage("validate")
    assert calls == ["train"] * 6
    assert not runs.protocol.path.exists()


def test_openings_match_across_fixed_and_selected_stages(workflow):
    _, runs, stages, calls = workflow
    runs.run_stage("train")
    runs.run_stage("validate")
    first, second, *_ = stages.values()
    first["fixed-checkpoints"] = {
        "games": [{"seed": 400, "opening": {"first_seat": {"order": "hold"}}}],
    }
    second["held-out"] = [
        {"seed": 400, "opening": {"first_seat": {"order": "move"}}},
    ]
    with pytest.raises(ValueError, match="Airborne opening mismatch"):
        runs.run_stage("held-out")
    assert calls == ["train"] * 6 + ["validate"] * 6


def test_reader_keeps_stage_provenance(tmp_path, monkeypatch, runtime):
    config = next(iter(design_for_test().configs.values()))
    run = tmp_path / "run"
    for folder in ("validation", "held-out", "fixed-checkpoints"):
        (run / folder).mkdir(parents=True)
    fake_run = SimpleNamespace(
        root=run, frozen_checkpoint=lambda _: (None, None, None),
    )
    monkeypatch.setattr(notebook_evidence.CampaignRun, "open",
                        lambda *_: fake_run)
    monkeypatch.setattr(notebook_evidence, "read_training",
                        lambda _: {"candidates": []})
    monkeypatch.setattr(notebook_evidence, "verify_validation_selection",
                        lambda *_args, **_kwargs: {})
    monkeypatch.setattr(notebook_evidence, "check_checkpoint_resets",
                        lambda *_: None)
    monkeypatch.setattr(notebook_evidence, "_read_games", lambda *_: [])
    monkeypatch.setattr(
        notebook_evidence, "read_fixed_checkpoints",
        lambda *_args, **_kwargs: {
            "evaluation": read_json(run / "fixed-checkpoints/started.json"),
        },
    )
    changed = dict(runtime, git_commit="b" * 40)
    write_json(run / "plan.json", {"runtime": runtime})
    write_json(run / "validation/report.json", {"runtime": changed})
    write_json(run / "held-out/started.json", {})
    write_json(run / "fixed-checkpoints/started.json", {"runtime": changed})
    evidence = notebook_evidence.read_run(
        config, tmp_path / "input.json", run, steps=(8,),
    )
    assert evidence["provenance"] == {
        "train": runtime, "validate": changed, "held-out": None,
        "fixed-checkpoints": changed,
    }
