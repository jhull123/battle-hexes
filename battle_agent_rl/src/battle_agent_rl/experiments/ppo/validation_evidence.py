"""Bind and verify scripted validation results using retained records."""

from battle_agent_rl.ppo.artifacts import digest
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE

from .metrics import rank_validation, validation_result
from .store import read_json
from .training_evidence import check_checkpoint_resets


def candidate_results_path(directory, identity):
    return directory / f'games-{identity["steps"]:09d}.json'


def validation_binding(directory, candidates):
    return {
        "report_sha256": digest(directory / "report.json"),
        "results_sha256": {
            identity["path"]: digest(
                candidate_results_path(directory, identity))
            for identity in candidates
        },
    }


def verify_validation_selection(run, training, *, require_binding=True):
    """Recompute the ranking and return the verified scripted selection."""
    directory = run.root / "validation"
    freeze = read_json(run.root / "freeze.json")
    candidates = training["candidates"]
    if require_binding or "validation_evidence" in freeze:
        if freeze.get("validation_evidence") != validation_binding(
                directory, candidates):
            raise ValueError(
                "Freeze does not bind retained validation records"
            )
    report = read_json(directory / "report.json")
    if (report["plan_sha256"] != run.plan_sha256
            or freeze["plan_sha256"] != run.plan_sha256):
        raise ValueError("Validation report differs from the campaign plan")
    results = [_retained_result(run, directory, identity, training)
               for identity in candidates]
    ranking = rank_validation(results, include_random=False)
    if ranking != report["ranking"] or ranking != freeze["validation_ranking"]:
        raise ValueError("Stored ranking differs from retained games")
    if freeze["checkpoint"] != ranking[0]["checkpoint"]:
        raise ValueError("Frozen checkpoint did not win validation")
    return freeze


def _retained_result(run, directory, identity, training):
    manifest = run.retained_candidate_manifest(identity)
    check_checkpoint_resets(identity, manifest, training)
    result = read_json(candidate_results_path(directory, identity))
    if result["checkpoint"] != identity or result["error"] is not None:
        raise ValueError("Invalid validation candidate result")
    rows = result["games"]
    for row in rows:
        verify_game_identity(run, row, identity, "validation")
    return validation_result(
        identity, rows, run.config.validation_seeds, (SCRIPTED_LIVE,),
    )


def verify_game_identity(run, row, identity, stage):
    """Check the binding and final score of a retained uncapped game."""
    if (type(row["seed"]) is not int
            or row["checkpoint_sha256"] != identity["checkpoint_sha256"]
            or row["evaluated_seat"] != run.config.learner_seat
            or row["cycle_limit"] != run.task.spec.turn_limit
            or row["cutoff_reason"] is not None
            or row["scores_final"] is not True
            or not isinstance(row["scores"], list)
            or len(row["scores"]) != 2
            or any(type(score) is not int for score in row["scores"])):
        raise ValueError(f"Invalid {stage} game identity or final score")
