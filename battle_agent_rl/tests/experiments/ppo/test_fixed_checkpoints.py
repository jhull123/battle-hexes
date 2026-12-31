"""Fixed checkpoints share campaign play and retain separate evidence."""

from copy import deepcopy
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory

import pytest

from battle_agent_rl.experiments.ppo import cli, fixed_checkpoints
from battle_agent_rl.experiments.ppo.config import PPO
from battle_agent_rl.experiments.ppo.evaluation import validate_campaign
from battle_agent_rl.experiments.ppo.runtime import runtime_record
from battle_agent_rl.experiments.ppo.scripted_evaluation import (
    evaluate_scripted_campaign,
)
from battle_agent_rl.experiments.ppo.store import CampaignRun, read_json
from battle_agent_rl.ppo.artifacts import digest, write_json
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE


ROOT = Path(__file__).resolve().parents[4]
STEPS = (8, 16)
SEEDS = (191000, 191001)


@pytest.fixture(scope="module")
def evaluation_runtime():
    runtime = runtime_record(["fixed-checkpoints", "--step", "8"])
    runtime["git_commit"] = "a" * 40
    python_version = runtime["versions"]["python"]
    runtime["versions"]["python"] = (
        "3.12.0" if python_version != "3.12.0" else "3.12.1"
    )
    return runtime


def _cli(config, root, stage, *flags):
    cli.main([stage, "--config", str(config), "--run-dir", str(root), *flags])


@pytest.fixture(scope="module")
def trained_campaign(tmp_path_factory):
    scratch = tmp_path_factory.mktemp("fixed-ppo")
    config = scratch / "campaign.json"
    run_dir = scratch / "run"
    pinned = read_json(
        ROOT / "battle_agent_rl/campaigns/ppo/09-crossroads/campaign.json",
    )
    pinned.update(
        total_timesteps=16, n_steps=8, batch_size=4, checkpoint_interval=1,
        training_seeds="20000:20017", validation_seeds=[30000],
        held_out_seeds=list(SEEDS),
        opponent_schedule={
            "version": 2,
            "scripted_opening": (
                pinned["opponent_schedule"]["scripted_opening"]
            ),
            "epsilon_start": 0.25, "epsilon_end": 0.25,
        },
    )
    write_json(config, pinned)
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("PYTHONHASHSEED", "0")
        _cli(config, run_dir, "train")
    return config, run_dir


@pytest.fixture
def campaign(trained_campaign, tmp_path):
    config, source = trained_campaign
    # Each case mutates its own copy. Discard the copied model archives
    # after each case rather than retaining a pair per parameter.
    with TemporaryDirectory(dir=tmp_path) as scratch:
        root = Path(scratch) / "run"
        copytree(source, root)
        yield CampaignRun.open(root, config), config


@pytest.fixture(scope="module")
def game_rows(trained_campaign, tmp_path_factory, evaluation_runtime):
    config, source = trained_campaign
    root = tmp_path_factory.mktemp("fixed-games") / "run"
    copytree(source, root)
    run = CampaignRun.open(root, config)
    result = fixed_checkpoints.evaluate_fixed_checkpoints(
        run, evaluation_runtime, steps=STEPS,
    )
    return result["games"]


def _fail_if_played(*args, **kwargs):
    pytest.fail("Unexpected evaluation game")


def _existing_evidence(run):
    return {
        path.relative_to(run.root): path.read_bytes()
        for path in run.root.rglob("*") if path.is_file()
        and path.relative_to(run.root).parts[0] != "fixed-checkpoints"
    }


def test_fixed_and_validation_selected_workflow(campaign, monkeypatch):
    run, config = campaign
    assert fixed_checkpoints.read_fixed_checkpoints(run, steps=STEPS) is None
    frozen = validate_campaign(run, {}, opponents=(SCRIPTED_LIVE,))
    evaluate_scripted_campaign(run, {})
    before = _existing_evidence(run)
    monkeypatch.setenv("PYTHONHASHSEED", "0")
    _cli(config, run.root, "fixed-checkpoints",
         "--step", "16", "--step", "8")
    monkeypatch.setattr(fixed_checkpoints, "play_comparison_game",
                        _fail_if_played)
    result = fixed_checkpoints.read_fixed_checkpoints(run, steps=STEPS)
    assert _existing_evidence(run) == before
    assert [summary["completed"] for summary in result["summaries"]] == [2, 2]
    assert [(row["step"], row["seed"]) for row in result["games"]] == [
        (step, seed) for step in STEPS for seed in SEEDS
    ]
    assert [row for row in result["games"]
            if row["artifact"] == frozen["checkpoint"]] == read_json(
        run.root / "held-out/games.json",
    )
    with pytest.raises(ValueError, match="metadata differs"):
        fixed_checkpoints.read_fixed_checkpoints(run, steps=[8])


def test_single_without_freeze_or_unrequested_archive(
    campaign, monkeypatch, evaluation_runtime,
):
    run, _ = campaign
    candidate = read_json(run.root / "training.json")["candidates"][1]
    (run.root / candidate["path"] / "checkpoint.zip").unlink()
    before = _existing_evidence(run)
    result = fixed_checkpoints.evaluate_fixed_checkpoints(
        run, evaluation_runtime, steps=[8],
    )
    assert _existing_evidence(run) == before
    assert not (run.root / "freeze.json").exists()
    assert not (run.root / "selected").exists()
    monkeypatch.setattr(fixed_checkpoints, "play_comparison_game",
                        _fail_if_played)
    retained = fixed_checkpoints.read_fixed_checkpoints(run, steps=[8])
    assert result["summaries"] == retained["summaries"]
    metadata = retained["evaluation"]
    assert metadata["runtime"] == evaluation_runtime
    training_runtime = read_json(run.root / "plan.json")["runtime"]
    assert metadata["runtime"]["git_commit"] != training_runtime["git_commit"]
    assert metadata["runtime"]["versions"] != training_runtime["versions"]
    assert metadata["seeds"] == list(SEEDS)
    assert metadata["scenario_sha256"] == run.config.scenario_sha256
    assert metadata["evaluated_seat"] == 1
    assert metadata["evaluated_policy"] == PPO
    assert metadata["opponent_policy"] == SCRIPTED_LIVE
    assert metadata["cycle_limit"] == 8
    assert metadata["epsilon"] == 0.0
    assert metadata["scripted_opening"] == {
        "mode": "randomized", "balanced_probability": 0.5,
    }
    assert metadata["checkpoints"] == [retained["games"][0]["artifact"]]


@pytest.mark.parametrize(("steps", "error"), [
    ([], "distinct positive"), ([8, 8], "distinct positive"),
    ([True], "distinct positive"), ([0], "distinct positive"),
    ([8, 12], "Unrecorded checkpoint steps"),
])
def test_invalid_requests_fail_before_play(
    campaign, monkeypatch, evaluation_runtime, steps, error,
):
    run, _ = campaign
    monkeypatch.setattr(fixed_checkpoints, "play_comparison_game",
                        _fail_if_played)
    with pytest.raises(ValueError, match=error):
        fixed_checkpoints.evaluate_fixed_checkpoints(
            run, evaluation_runtime, steps=steps,
        )
    assert not (run.root / "fixed-checkpoints").exists()


@pytest.mark.parametrize(("damage", "message"), [
    ("training", "training is not complete"),
    ("missing", "Step 16.*Missing scenario checkpoint"),
    ("archive", "Step 16.*digest mismatch"),
    ("manifest", "Step 16.*manifest digest mismatch"),
])
def test_second_candidate_preflight(
    campaign, monkeypatch, evaluation_runtime, damage, message,
):
    run, _ = campaign
    log = run.root / "training.json"
    candidate = read_json(log)["candidates"][1]
    archive = run.root / candidate["path"] / "checkpoint.zip"
    if damage == "training":
        log.unlink()
    elif damage == "missing":
        archive.unlink()
    else:
        path = archive if damage == "archive" else archive.with_name(
            "manifest.json",
        )
        path.write_bytes(b"corrupt")
    monkeypatch.setattr(fixed_checkpoints, "play_comparison_game",
                        _fail_if_played)
    with pytest.raises(ValueError, match=message):
        fixed_checkpoints.evaluate_fixed_checkpoints(
            run, evaluation_runtime, steps=STEPS,
        )
    assert not (run.root / "fixed-checkpoints").exists()


def _rebind(directory, name, value):
    target = directory / f"{name}.json"
    write_json(target, value)
    report_path = directory / "report.json"
    report = read_json(report_path)
    report[f"{name}_sha256"] = digest(target)
    write_json(report_path, report)


_MISSING = object()


@pytest.mark.parametrize(("path", "value"), [
    (("architecture",), _MISSING),
    (("cpu",), 64),
    (("dependencies",), {}),
    (("dependencies", "invalid-package"), True),
    (("versions", "sb3_contrib"), _MISSING),
    (("torch_build",), ""),
    (("torch_deterministic",), "true"),
    (("torch_threads",), True),
    (("torch_interop_threads",), 0),
    (("environment", "OMP_NUM_THREADS"), _MISSING),
    (("environment", "MKL_NUM_THREADS"), 1),
])
def test_invalid_runtime_rejected_on_publish_and_read(
    campaign, game_rows, evaluation_runtime, monkeypatch, path, value,
):
    run, _ = campaign
    invalid = deepcopy(evaluation_runtime)
    fields = invalid
    for key in path[:-1]:
        fields = fields[key]
    if value is _MISSING:
        del fields[path[-1]]
    else:
        fields[path[-1]] = value

    directory = run.root / "fixed-checkpoints"
    monkeypatch.setattr(fixed_checkpoints, "play_comparison_game",
                        _fail_if_played)
    with pytest.raises(ValueError, match="campaign runtime"):
        fixed_checkpoints.evaluate_fixed_checkpoints(run, invalid, steps=[8])
    assert not directory.exists()

    _serve_rows(monkeypatch, [row for row in game_rows if row["step"] == 8])
    fixed_checkpoints.evaluate_fixed_checkpoints(
        run, evaluation_runtime, steps=[8],
    )
    started = read_json(directory / "started.json")
    _rebind(directory, "started", dict(started, runtime=invalid))
    with pytest.raises(ValueError, match="campaign runtime"):
        fixed_checkpoints.read_fixed_checkpoints(run, steps=[8])


@pytest.mark.parametrize(("damage", "message"), [
    ("ending", "outside scenario horizon"),
    ("ending_float", "outside scenario horizon"),
    ("cycle", "outside scenario horizon"),
    ("cycle_bool", "outside scenario horizon"),
    ("missing_opening", "first-seat opening"),
    ("malformed_opening", "first-seat opening"),
    ("mismatched_opening", "openings differ"),
    ("cutoff", "completed final game"),
    ("identity", "differs from its checkpoint identity"),
    ("extra_seed", "Unexpected or duplicate matchup"),
    ("duplicate", "Unexpected or duplicate matchup"),
])
def test_invalid_rows_rejected_on_publish_and_read(
    campaign, game_rows, monkeypatch, evaluation_runtime, damage, message,
):
    run, _ = campaign
    steps = STEPS if damage == "mismatched_opening" else (8,)
    original = [row for row in game_rows if row["step"] in steps]
    bad = _damaged_rows(original, damage)
    _assert_invalid_rows(
        run, evaluation_runtime, steps, original, bad, monkeypatch, message,
    )


@pytest.mark.parametrize(("event_type", "events"), [
    ("orders", [{}]),
    ("orders", [{"role": "opponent", "turn_number": 1, "action": True,
                 "unit_id": "A", "path": [[0, 1]]}]),
    ("defensive_fire", [{}]),
    ("defensive_fire", [{
        "turn_number": 1, "player_name": "Player 1",
        "firing_unit": {"unit_id": "A", "name": 123},
        "target_unit": {"unit_id": "B", "name": "B"},
        "success_probability": 0.5, "random_roll": 0.25,
        "outcome": "retreat", "summary": "Test event",
    }]),
    ("combats", [{}]),
    ("reinforcements", [{}]),
    ("reinforcements", [{
        "turn_number": 1, "player_name": "Player 2", "unit_count": 2,
        "entry_coordinate": ["0", 1], "outcome": "arrived",
    }]),
])
def test_malformed_nested_openings_rejected_for_one_checkpoint(
    campaign, game_rows, evaluation_runtime, monkeypatch, event_type, events,
):
    run, _ = campaign
    original = [row for row in game_rows if row["step"] == 8]
    bad = deepcopy(original)
    bad[0]["opening"]["first_seat"][event_type] = events
    _assert_invalid_rows(
        run, evaluation_runtime, [8], original, bad, monkeypatch,
        "Invalid first-seat opening events",
    )


@pytest.mark.parametrize(("updates", "message"), [
    ({"winner": "Player 1", "outcome": "win"}, "disagrees with core winner"),
    ({"winner": "Player 2", "outcome": "loss"}, "disagrees with core winner"),
    ({"winner": "Player 2", "outcome": "draw"}, "disagrees with core winner"),
    ({"winner": None, "outcome": "loss"}, "disagrees with core winner"),
    ({"winner": "Unknown player"}, "Invalid core winner identity"),
    ({"winner": 1}, "Invalid core winner identity"),
    ({"evaluated_seat": True}, "Invalid campaign player identities"),
    ({"seats": []}, "Invalid campaign player identities"),
])
def test_contradictory_results_rejected_on_publish_and_read(
    campaign, game_rows, evaluation_runtime, monkeypatch, updates, message,
):
    run, _ = campaign
    original = [row for row in game_rows if row["step"] == 8]
    bad = deepcopy(original)
    bad[0].update(updates)
    _assert_invalid_rows(
        run, evaluation_runtime, [8], original, bad, monkeypatch, message,
    )


@pytest.mark.parametrize(("field", "value"), [
    ("player", "Player 1"), ("player", ""), ("seat", True),
    ("seat", 0), ("policy", SCRIPTED_LIVE), ("factions", ["Airborne"]),
])
def test_invalid_player_bindings_rejected_on_publish_and_read(
    campaign, game_rows, evaluation_runtime, monkeypatch, field, value,
):
    run, _ = campaign
    original = [row for row in game_rows if row["step"] == 8]
    bad = deepcopy(original)
    bad[0]["seats"][1][field] = value
    _assert_invalid_rows(
        run, evaluation_runtime, [8], original, bad, monkeypatch,
        "Invalid campaign player identity",
    )


@pytest.mark.parametrize(("winner", "outcome"), [
    ("Player 2", "win"), ("Player 1", "loss"), (None, "draw"),
])
def test_outcome_consistency_uses_winner_without_recomputing_victory(
    campaign, game_rows, evaluation_runtime, monkeypatch, winner, outcome,
):
    run, _ = campaign
    rows = deepcopy([row for row in game_rows if row["step"] == 8])
    for row in rows:
        row.update(winner=winner, outcome=outcome, scores=[0, 3])
    _serve_rows(monkeypatch, rows)
    fixed_checkpoints.evaluate_fixed_checkpoints(
        run, evaluation_runtime, steps=[8],
    )
    result = fixed_checkpoints.read_fixed_checkpoints(run, steps=[8])
    assert result["summaries"][0]["outcomes"][outcome] == len(rows)


def _assert_invalid_rows(
    run, runtime, steps, original, bad, monkeypatch, message,
):
    directory = run.root / "fixed-checkpoints"
    _serve_rows(monkeypatch, original)
    fixed_checkpoints.evaluate_fixed_checkpoints(run, runtime, steps=steps)
    _rebind(directory, "games", bad)
    with pytest.raises(ValueError, match=message):
        fixed_checkpoints.read_fixed_checkpoints(run, steps=steps)

    directory.rename(directory.with_name("previous-fixed"))
    _serve_rows(monkeypatch, bad)
    with pytest.raises(ValueError, match=message):
        fixed_checkpoints.evaluate_fixed_checkpoints(run, runtime, steps=steps)
    assert not (directory / "report.json").exists()


def _damaged_rows(original, damage):
    bad = deepcopy(original)
    row = bad[-1] if damage == "mismatched_opening" else bad[0]
    if damage == "ending":
        row["ending_turn"] = 9
    elif damage == "ending_float":
        row["ending_turn"] = float(row["ending_turn"])
    elif damage == "cycle":
        row["objective_control"][0]["cycle"] = 9
    elif damage == "cycle_bool":
        row["objective_control"][0]["cycle"] = True
    elif damage == "missing_opening":
        del row["opening"]["first_seat"]
    elif damage == "malformed_opening":
        row["opening"]["first_seat"] = {}
    elif damage == "mismatched_opening":
        row["opening"]["first_seat"]["orders"].clear()
    elif damage == "cutoff":
        row.update(outcome="cutoff", scores_final=False)
    elif damage == "identity":
        row["artifact"]["manifest_sha256"] = "0" * 64
    elif damage == "extra_seed":
        row["seed"] += 100
        row["opening"]["first_seat"]["scripted_opening"]["seed"] = row["seed"]
    elif damage == "duplicate":
        bad[1] = bad[0]
    return bad


def _serve_rows(monkeypatch, rows):
    results = iter(rows)
    monkeypatch.setattr(
        fixed_checkpoints, "play_comparison_game",
        lambda *args, **kwargs: (next(results), None),
    )


def test_saved_evidence_failures_and_retry(
    campaign, game_rows, monkeypatch, evaluation_runtime,
):
    run, _ = campaign
    directory = run.root / "fixed-checkpoints"
    directory.mkdir()
    with pytest.raises(ValueError, match="report.json"):
        fixed_checkpoints.read_fixed_checkpoints(run, steps=STEPS)
    monkeypatch.setattr(fixed_checkpoints, "play_comparison_game",
                        _fail_if_played)
    with pytest.raises(ValueError, match="File exists"):
        fixed_checkpoints.evaluate_fixed_checkpoints(
            run, evaluation_runtime, steps=STEPS,
        )
    directory.rmdir()

    _serve_rows(monkeypatch, game_rows)
    fixed_checkpoints.evaluate_fixed_checkpoints(
        run, evaluation_runtime, steps=STEPS,
    )
    started = read_json(directory / "started.json")
    _rebind(directory, "started", dict(started, epsilon=0.25))
    with pytest.raises(ValueError, match="metadata differs"):
        fixed_checkpoints.read_fixed_checkpoints(run, steps=STEPS)
    _rebind(directory, "started", started)
    report = directory / "report.json"
    original_report = read_json(report)
    damaged = deepcopy(original_report)
    damaged["summaries"][0]["completed"] = 1
    write_json(report, damaged)
    with pytest.raises(ValueError, match="summaries differ"):
        fixed_checkpoints.read_fixed_checkpoints(run, steps=STEPS)
    write_json(report, original_report)
    _rebind(directory, "games", game_rows[:-1])
    with pytest.raises(ValueError, match="missing game"):
        fixed_checkpoints.read_fixed_checkpoints(run, steps=STEPS)
    write_json(directory / "games.json", game_rows)
    with pytest.raises(ValueError, match="Evidence binding"):
        fixed_checkpoints.read_fixed_checkpoints(run, steps=STEPS)
