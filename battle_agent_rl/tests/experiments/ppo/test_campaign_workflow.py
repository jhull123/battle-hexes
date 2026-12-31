"""Run the campaign CLI on a fresh, unregistered scenario."""

from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from battle_agent_rl.ppo.artifacts import digest, policy_digest, write_json
from battle_agent_rl.experiments.ppo.config import (
    ALGORITHM, PPO, CampaignConfig,
)
from battle_agent_rl.experiments.ppo.games import play_game
from battle_agent_rl.experiments.ppo import evaluation, store
from battle_agent_rl.experiments.ppo.store import CampaignRun
from battle_agent_rl.experiments.ppo.training import CampaignSnapshots
from battle_agent_rl.experiments.ppo.training_evidence import read_training
from battle_agent_rl.ppo.scenario_train import fit
from battle_agent_rl.ppo.scenario_artifact import (
    MaskablePPO, read_manifest, validate_artifact,
)
from battle_agent_rl.ppo.scenario_gym import MaskedScenarioEnv
from battle_agent_rl.ppo.scenario_policy import ScenarioPolicy
from battle_agent_rl.scripted import ScriptedOpening


ROOT = Path(__file__).resolve().parents[4]
CONFIG = (ROOT / "battle_agent_rl/campaigns/ppo/09-crossroads/campaign.json")


@pytest.fixture
def river_campaign(small_scenario, tmp_path):
    name = "editor-created-river-map"
    raw = small_scenario.model_copy(update={"id": name}).model_dump_json()
    (tmp_path / f"{name}.json").write_text(raw, encoding="utf-8")
    config = json.loads(CONFIG.read_text())
    opening = config["opponent_schedule"]["scripted_opening"]
    config.update(
        scenario_id=name, scenario_revision=None, scenario_dir=".",
        scenario_sha256=sha256(raw.encode()).hexdigest(), learner_seat=0,
        total_timesteps=32, n_steps=16, batch_size=8, checkpoint_interval=1,
        training_seeds="50000:50033", validation_seeds="50100:50102",
        held_out_seeds="50200:50202",
        opponent_schedule={"version": 2, "scripted_opening": opening},
    )
    path = tmp_path / "campaign.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    return path, tmp_path / "run", config


def _cli(path, directory, stage, *flags, error=None):
    pythonpath = os.pathsep.join(str(ROOT / p) for p in (
        "battle_agent_rl/src", "battle_hexes_core/src"))
    env = {**os.environ, "PYTHONHASHSEED": "0", "PYTHONPATH": pythonpath,
           "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1"}
    result = subprocess.run(
        [sys.executable, "-m", "battle_agent_rl.experiments.ppo.cli", stage,
         "--config", str(path), "--run-dir", str(directory), *flags],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False,
    )
    if error:
        assert result.returncode != 0 and error in result.stderr, result.stderr
    else:
        assert result.returncode == 0, result.stderr
    return result.stdout


def _read(root, name):
    return json.loads((root / name).read_text())


def _check_editor_training(directory):
    plan = _read(directory, "plan.json")
    assert plan["interface"]["action_space"]["n"] == 70
    assert plan["interface"]["turn_limit"] == 4
    assert plan["interface"]["slot_ids"] == [
        "Scout", "Support", "Guard", "Reserve"]
    assert plan["protocol"]["version"] == 2
    assert plan["plan_format_version"] == 2
    schedule = plan["config"]["opponent_schedule"]
    assert schedule["epsilon_start"] == schedule["epsilon_end"] == 0
    assert schedule["epsilon_decay_steps"] == 1
    training = _read(directory, "training.json")
    assert plan["training_reward"] == training["training_reward"]
    assert training["training_reward"]["objective_control_weight"] == 0
    assert training["training_reward"]["objective_security_weight"] == 0
    assert training["accepted_orders"] == training["collected_steps"] == 32
    candidates = training["candidates"]
    assert [c["steps"] for c in candidates] == [16, 32]
    assert [c["optimizer_steps"] for c in candidates] == [20, 40]
    assert all(c["policy_sha256"] != training["initial_policy_sha256"]
               for c in candidates)
    progress = 0
    for i, episode in enumerate(training["episodes"]):
        assert episode["seed"] == 50000 + i
        assert episode["opponent"] == "scripted-live"
        assert episode["accepted_orders_at_reset"] == progress
        assert episode["epsilon"] == 0
        assert episode["movement_seed"] == (
            f"battle-hexes:ppo-curriculum:v2:movement:{50000 + i}:1"
        )
        progress += episode["decisions"]
    assert progress == 32
    return candidates


def _assert_bad_archive_refused(path, directory, archive, original):
    archive.write_bytes(b"not a checkpoint")
    _cli(path, directory, "held-out", error="digest mismatch")
    assert not (directory / "held-out").exists()
    archive.write_bytes(original)


def _assert_frozen_reset_disagreement_refused(path, directory):
    log = directory / "training.json"
    original = log.read_bytes()
    training = json.loads(original)
    episodes = training["episodes"]
    # Keep the log internally consistent but shift the second reset.
    assert episodes[0]["decisions"] > 1 and len(episodes) > 1
    episodes[0]["decisions"] -= 1
    episodes[-1]["decisions"] += 1
    for episode in episodes[1:]:
        episode["accepted_orders_at_reset"] -= 1
    rows = iter(training["reward_steps"])
    for episode in episodes:
        base = {"win": 1, "loss": -1}.get(episode["outcome"], 0)
        for index in range(episode["decisions"]):
            end = index + 1 == episode["decisions"]
            terminal = end and episode["outcome"] is not None
            reward = base if terminal else 0
            next(rows).update(terminated=terminal, base_reward=reward,
                              reward=reward)
    write_json(log, training)
    for flags in ((), ("--replay-audit",)):
        _cli(path, directory, "held-out", *flags,
             error="Checkpoint disagrees with actual training resets")
        assert not (directory / "held-out").exists()
    log.write_bytes(original)


def test_editor_workflow_and_immutable_freeze(river_campaign):
    path, directory, _ = river_campaign
    _cli(path, directory, "validate", error="training is not complete")
    assert not (directory / "validation").exists()
    _cli(path, directory, "train")
    _cli(path, directory, "held-out", error="requires a frozen selection")
    assert not (directory / "held-out").exists()
    _cli(path, directory, "validate")
    candidates = _check_editor_training(directory)

    files = ("freeze.json", "selected/manifest.json",
             "selected/checkpoint.zip")
    frozen = [(directory / name).read_bytes() for name in files]
    _assert_bad_archive_refused(path, directory, directory / files[-1],
                                frozen[-1])
    _assert_frozen_reset_disagreement_refused(path, directory)
    assert "4 games" in _cli(
        path, directory, "fixed-checkpoints", "--step", "16", "--step", "32",
    )
    # Neither the original scenario path nor candidate archives are needed.
    path.with_name("editor-created-river-map.json").unlink()
    for candidate in candidates:
        (directory / candidate["path"] / "checkpoint.zip").unlink()

    _cli(path, directory, "held-out")
    assert "Replayed 24" in _cli(
        path, directory, "held-out", "--replay-audit")
    assert (directory / "held-out/started.json").is_file()
    _cli(path, directory, "validate", error="cannot replace")
    assert [(directory / name).read_bytes() for name in files] == frozen
    rows = _read(directory, "held-out/games.json")
    report = _read(directory, "held-out/report.json")
    assert len(rows) == 24
    assert all(row["core_status"] == "completed" for row in rows)
    assert report["valid"] and report["primary"]["paired_count"] == 2
    assert report["evaluated_seat"] == 0
    assert len(_read(directory, "validation/report.json")["ranking"]) == 2


@pytest.mark.parametrize(("field", "value", "message"), [
    ("training_seeds", "50100:50133", "overlap"),
    ("held_out_seeds", "50100:50102", "overlap"),
    ("validation_seeds", [1, 1], "distinct"),
    ("validation_seeds", [True], "valid integer"),
    ("held_out_seeds", "5:5", "distinct"),
    ("n_steps", 12, "whole rollouts"),
    ("training_seeds", "50000:50032", "possible reset"),
    *((field, value, field)
      for field in ("objective_control_weight", "objective_security_weight")
      for value in (True, "0.5", None, -0.1, 1.1, float("nan"), float("inf"))),
])
def test_campaign_plan_validation(river_campaign, field, value, message):
    _, _, config = river_campaign
    with pytest.raises(ValueError, match=message):
        CampaignConfig.model_validate({**config, field: value})


@pytest.mark.parametrize("changes", [
    {"training_reward": None}, {"plan_format_version": True},
    {"plan_format_version": 3}, {"plan_format_version": 1},
])
def test_new_plan_requires_explicit_reward_descriptor(river_campaign, changes):
    path, directory, _ = river_campaign
    CampaignRun.start(directory, path, {})
    plan = _read(directory, "plan.json")
    if "training_reward" in changes:
        assert plan["training_reward"]["objective_control_weight"] == 0
        del plan["training_reward"]
    else:
        plan.update(changes)
    write_json(directory / "plan.json", plan)

    with pytest.raises(ValueError, match="reward descriptor|plan format"):
        CampaignRun.open(directory, path)


def test_loaded_gamma_preflight_before_any_games(river_campaign, monkeypatch):
    path, directory, config = river_campaign
    config["objective_control_weight"] = 0.5
    config["objective_security_weight"] = 0.5
    write_json(path, config)
    _cli(path, directory, "train")
    run = CampaignRun.open(directory, path)
    record = _read(directory, "training.json")
    first, second = record["candidates"]
    for candidate in (first, second):
        manifest = run.checkpoint_manifest(candidate, candidate["path"])
        assert manifest["training"]["reward"] == record["training_reward"]

    def fail_if_played(*args, **kwargs):
        pytest.fail("An evaluation game began before preflight passed")

    with monkeypatch.context() as patch:
        patch.setattr(evaluation, "play_game", fail_if_played)
        _alter_loaded_gamma(patch, directory / second["path"])
        with pytest.raises(ValueError, match="gamma"):
            evaluation.validate_campaign(run, {})
    assert not (directory / "validation").exists()
    assert not (directory / "freeze.json").exists()

    _cli(path, directory, "validate")
    with monkeypatch.context() as patch:
        patch.setattr(evaluation, "play_game", fail_if_played)
        _alter_loaded_gamma(patch, directory / "selected")
        for replay in (False, True):
            with pytest.raises(ValueError, match="gamma"):
                evaluation.held_out_campaign(run, {}, replay_audit=replay)
    assert not (directory / "held-out").exists()
    _cli(path, directory, "held-out")
    assert "Replayed 24" in _cli(path, directory, "held-out", "--replay-audit")


def _alter_loaded_gamma(patch, directory):
    load = MaskablePPO.load

    def load_with_bad_gamma(archive, **kwargs):
        model = load(archive, **kwargs)
        if Path(archive).parent == directory:
            model.gamma = 0.5
        return model

    patch.setattr(MaskablePPO, "load", staticmethod(load_with_bad_gamma))


def test_validation_rejects_misaligned_reward_row(river_campaign, monkeypatch):
    path, directory, config = river_campaign
    write_json(path, {**config, "objective_security_weight": 0.5})
    _cli(path, directory, "train")
    run = CampaignRun.open(directory, path)
    log = directory / "training.json"
    original = log.read_bytes()
    changes = [
        (0, {"action": -1}, "Misaligned reward row"),
        (0, {"security_phi_before": -0.1}, "Invalid reward potentials"),
        (0, {"objective_security_shaping_reward": 0.9},
         "Invalid reward component"),
        (0, {"reward": float("nan")}, "Invalid reward arithmetic"),
    ]
    first = json.loads(original)["reward_steps"][0]
    assert not first["terminated"]
    other_potential = 0 if first["security_phi_after"] else 1
    changes.append((1, {"security_phi_before": other_potential},
                    "Invalid reward potentials"))

    def fail_if_played(*args, **kwargs):
        pytest.fail("An evaluation game began before preflight passed")

    monkeypatch.setattr(evaluation, "play_game", fail_if_played)
    for index, updates, error in changes:
        record = json.loads(original)
        record["reward_steps"][index].update(updates)
        write_json(log, record)
        with pytest.raises(ValueError, match=error):
            evaluation.validate_campaign(run, {})

    record = json.loads(original)
    del record["reward_steps"][0]["objective_control_shaping_reward"]
    write_json(log, record)
    with pytest.raises(ValueError, match="Invalid reward component"):
        read_training(run)
    assert not (directory / "validation").exists()


def test_exact_scenario_pin_precedes_training(river_campaign):
    path, directory, _ = river_campaign
    source = path.with_name("editor-created-river-map.json")
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Pinned scenario file digest"):
        CampaignRun.start(directory, path, {})
    assert not directory.exists()


@pytest.mark.parametrize("settings", [
    {"version": 1, "cycle": ["random"]},
    {"version": None}, {"version": 2.0}, {"epsilon_start": "1"},
    {"epsilon_start": True}, {"epsilon_end": 1}, {"epsilon_start": 1.01},
    {"epsilon_start": float("inf")}, {"epsilon_decay_steps": 1.0},
    {"epsilon_decay_steps": False}, {"epsilon_decay_steps": 0},
])
def test_invalid_curriculum_precedes_creation(river_campaign, settings):
    path, directory, config = river_campaign
    config["opponent_schedule"].update(settings)
    write_json(path, config)
    with pytest.raises(ValueError):
        CampaignRun.start(directory, path, {})
    assert not directory.exists()


def test_symlinked_serving_archive_is_excluded(tmp_path, monkeypatch):
    storage = tmp_path / "serving-storage"
    storage.mkdir()
    archive = tmp_path / "archive" / "ppo"
    archive.parent.mkdir()
    archive.symlink_to(storage, target_is_directory=True)
    monkeypatch.setattr(store, "_SERVING", archive)

    for path in (archive, archive / "run", storage, storage / "run"):
        with pytest.raises(ValueError, match="cannot use the serving archive"):
            store.non_serving_path(path)
    assert not list(storage.iterdir())
    other_run = tmp_path / "experiment-run"
    assert store.non_serving_path(other_run) == other_run


def test_gym_seed_cannot_restart_schedule(river_campaign):
    path, directory, config = river_campaign
    config["training_seeds"] = [50032, *range(50000, 50032)]
    write_json(path, config)
    run = CampaignRun.start(directory, path, {})
    env = MaskedScenarioEnv(
        run.task, episode_seed_at=run.config.training_seed_at,
        curriculum=run.config.require_curriculum(),
    )
    _, first = env.reset(seed=123)
    _, second = env.reset(seed=456)
    assert [first["episode_seed"], second["episode_seed"]] == [50032, 50000]
    assert first["scripted_openings"][0]["seed"] == 50032
    assert second["scripted_openings"][0]["seed"] == 50000


def test_campaign_descriptor_validated_in_checkpoint(river_campaign):
    path, directory, config = river_campaign
    config["training_seeds"] = [50032, *range(50000, 50032)]
    write_json(path, config)
    _cli(path, directory, "train")
    run = CampaignRun.open(directory, path)
    identity = _read(directory, "training.json")["candidates"][0]
    snapshot = directory / identity["path"]
    _, manifest = run.load_checkpoint(identity, identity["path"])
    assert manifest["learner_seat"] == 0
    assert manifest["training"]["episode_seeds"][:2] == [50032, 50000]
    assert manifest["training_seed"] != 50032
    # A cached campaign validation can't satisfy standalone or another plan.
    with pytest.raises(ValueError, match="standalone training seed sequence"):
        validate_artifact(snapshot, task=run.task)
    with pytest.raises(ValueError, match="campaign seed plan"):
        read_manifest(snapshot, task=run.task,
                      campaign_training_seeds=range(50000, 50033))
    manifest["training"]["opponent_policy"]["version"] = 1
    write_json(snapshot / "manifest.json", manifest)
    with pytest.raises(ValueError):
        read_manifest(snapshot, task=run.task,
                      campaign_training_seeds=run.config.training_seeds)


def test_repeat_training_and_replay_snapshot_in_memory(river_campaign):
    path, directory, raw = river_campaign
    raw["opponent_schedule"].update(
        epsilon_start=1.0, epsilon_end=0.25, epsilon_decay_steps=64,
    )
    write_json(path, raw)
    checks = []
    for trial in (directory, directory.with_name("repeat")):
        run = CampaignRun.start(trial, path, {})
        config = run.config
        writer = CampaignSnapshots(run)
        model, env, recorder, _ = fit(
            config.model_seed, config.total_timesteps, config.n_steps,
            config.batch_size, task=run.task,
            curriculum=config.require_curriculum(),
            episode_seed_at=config.training_seed_at,
            after_update=writer, algorithm_kwargs=ALGORITHM,
        )
        final = writer.entries[-1]
        reloaded, _ = run.load_checkpoint(final, final["path"])
        traces = [
            play_game(run.task, config.validation_seeds[0], PPO, "hold",
                      ScriptedOpening(), policy=ScenarioPolicy(m, run.task),
                      checkpoint=final["checkpoint_sha256"], audit=True)
            for m in (model, reloaded)
        ]
        assert traces[0] == traces[1]
        assert policy_digest(reloaded) == final["policy_sha256"]
        checks.append((recorder.actions, env.episodes,
                       [c["policy_sha256"] for c in writer.entries]))
    assert checks[0] == checks[1]


def test_validation_checks_exact_snapshot_reset_prefix(river_campaign):
    path, directory, config = river_campaign
    source = path.with_name("editor-created-river-map.json")
    scenario = {**_read(source.parent, source.name), "turn_limit": 1}
    write_json(source, scenario)
    config.update(scenario_sha256=digest(source), total_timesteps=4,
                  n_steps=2, batch_size=2)
    config["opponent_schedule"].update(epsilon_start=0.5, epsilon_end=0.5)
    write_json(path, config)
    _cli(path, directory, "train")
    record_path = directory / "training.json"
    record = _read(directory, "training.json")
    identity = record["candidates"][0]
    manifest_path = directory / identity["path"] / "manifest.json"
    manifest = _read(manifest_path.parent, manifest_path.name)
    resets = manifest["training"]["episode_resets"]
    final = _read(directory / record["candidates"][1]["path"], "manifest.json")
    assert [r["accepted_orders_at_reset"] for r in resets] == [0, 1, 2]
    future = final["training"]["episode_resets"][3]
    for rows, error in (
        (resets[:-1], "Checkpoint disagrees with actual training resets"),
        ([*resets, future], "Checkpoint reset disagrees with curriculum"),
    ):
        manifest["training"].update(episode_resets=rows,
                                    episode_seeds=[r["seed"] for r in rows])
        write_json(manifest_path, manifest)
        identity.update(manifest_sha256=digest(manifest_path),
                        reset_count=len(rows))
        write_json(record_path, record)
        _cli(path, directory, "validate", error=error)
        assert not (directory / "validation").exists()


def test_crossroads_plan_matches_pinned_protocol():
    config = CampaignConfig.model_validate_json(CONFIG.read_bytes())
    source = (ROOT / "battle_hexes_core/src/battle_hexes_core/scenarios"
              / "d_day_crossroads.json")
    assert sha256(source.read_bytes()).hexdigest() == config.scenario_sha256
    assert config.checkpoints() == [2048, 4096, 6144, 8192]
    assert config.learner_seat == 1
    assert len(config.validation_seeds) == 24
    assert len(config.held_out_seeds) == 64
