"""Read complete scripted-only notebook campaigns without playing games."""

import json

from battle_agent_rl.ppo.artifacts import digest
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE

from .config import PPO, CampaignConfig
from .curriculum_metrics import verify_objective_samples
from .metrics import matrix, summarize_games
from .store import SELECTED, CampaignRun, read_json
from .training_evidence import check_checkpoint_resets, read_training
from .validation_evidence import (
    verify_game_identity, verify_validation_selection,
)


def read_run(config, config_path, directory):
    """Return completed stages; only a wholly absent stage can be pending."""
    stage, source = "train", config_path
    try:
        if config_path.exists():
            saved = CampaignConfig.model_validate_json(
                config_path.read_bytes(),
            )
            if saved != config:
                raise ValueError("Saved input configuration differs")
        if not directory.exists():
            return {}

        source = directory
        run = CampaignRun.open(directory, config_path)
        training = read_training(run)
        for candidate in training["candidates"]:
            _, manifest = run.load_checkpoint(candidate, candidate["path"])
            check_checkpoint_resets(candidate, manifest, training)
        evidence = {"train": training}

        stage, source = "validate", directory / "validation"
        freeze = _read_selection(run, training)
        if freeze is not None:
            evidence["validate"] = freeze

        stage, source = "held-out", directory / "held-out"
        if _present(source):
            if freeze is None:
                raise ValueError(
                    "Orphaned held-out evidence: missing validation and freeze"
                )
            evidence["held-out"] = _read_games(run, freeze)
        return evidence
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        raise ValueError(
            f"{directory.name} {stage} ({source}): {error}"
        ) from error


def _present(path):
    return path.exists() or path.is_symlink()


def _read_selection(run, training):
    if not any(_present(run.root / name) for name in (
            "validation", "freeze.json", SELECTED)):
        return None
    freeze = verify_validation_selection(run, training, require_binding=False)
    identity, _, manifest = run.frozen_checkpoint(training["candidates"])
    check_checkpoint_resets(identity, manifest, training)
    return freeze


def _read_games(run, freeze):
    directory = run.root / "held-out"
    report = read_json(directory / "report.json")
    started = read_json(directory / "started.json")
    games = read_json(directory / "games.json")
    identity = freeze["checkpoint"]
    metadata = {
        "plan_sha256": run.plan_sha256,
        "freeze_sha256": digest(run.root / "freeze.json"),
        "checkpoint": identity,
    }
    if any(record[key] != value for record in (started, report)
           for key, value in metadata.items()):
        raise ValueError("Held-out records differ from the plan or freeze")

    seeds = run.config.held_out_seeds
    for game in games:
        _verify_held_out_identity(run, game, identity)
        verify_game_identity(run, game, identity, "held-out")
        verify_objective_samples(game, len(run.task.spec.objective_coords))
    _, missing = matrix(games, seeds, (SCRIPTED_LIVE,), (PPO,))
    # Compare the summary in its on-disk shape (score pairs are JSON lists).
    summary = json.loads(json.dumps(summarize_games(games, len(seeds))))
    if (missing or summary["cutoff_count"] or report["valid"] is not True
            or report["missing"] != [] or report["error"] is not None
            or report["opponent"] != SCRIPTED_LIVE
            or any(report[key] != value for key, value in summary.items())):
        raise ValueError(
            "Held-out report differs from complete retained games"
        )
    return games


def _verify_held_out_identity(run, game, identity):
    expected = {
        "artifact": identity,
        "step": identity["steps"],
        "model_seed": run.config.model_seed,
        "policy_id": PPO,
    }
    if any(game.get(field) != value for field, value in expected.items()):
        raise ValueError(
            "Held-out game differs from its frozen policy identity"
        )


def verify_openings(evidence, configs):
    """Compare fixed-opponent openings across comparable notebook runs."""
    openings = {}
    for run_id, stages in evidence.items():
        config = configs[run_id]
        if config.learner_seat == 0:
            continue
        for game in stages.get("held-out", ()):
            seed = game["seed"]
            key = (config.scenario_sha256,
                   config.opponent_schedule.scripted_opening, seed)
            opening_record = game.get("opening")
            opening = (opening_record.get("first_seat")
                       if isinstance(opening_record, dict) else None)
            if (not isinstance(opening, dict)
                    or openings.setdefault(key, opening) != opening):
                raise ValueError(
                    f"{run_id} held-out: Airborne opening mismatch "
                    f"on seed {seed}"
                )
