"""Separate validation, immutable selection, and held-out replay stages."""

from itertools import product
import json
from time import perf_counter

from battle_agent_rl.ppo.artifacts import digest, policy_digest, write_json
from .config import (
    AUDIT_SEED_COUNT, HELD_OUT_OPPONENTS, HELD_OUT_POLICIES, PPO,
    VALIDATION_OPPONENTS,
)
from .games import play_game
from .metrics import (
    held_out_report, rank_validation, validation_result,
)
from .report import held_out_text
from .store import SELECTED
from .training_evidence import check_checkpoint_resets, read_training
from .validation_evidence import candidate_results_path, validation_binding
from battle_agent_rl.ppo.scenario_policy import ScenarioPolicy


def _evaluate(run, model, identity, seeds, opponents, policies, *,
              audit_seeds=()):
    policy = ScenarioPolicy(model, run.task)
    settings = run.config.opponent_schedule.scripted_opening
    opening = settings.controller_settings()
    rows, audit = [], []
    for seed, opponent, evaluated in product(seeds, opponents, policies):
        try:
            row, trace = play_game(
                run.task, seed, evaluated, opponent, opening,
                policy=policy if evaluated == PPO else None,
                checkpoint=identity["checkpoint_sha256"] if evaluated == PPO
                else None, audit=seed in audit_seeds,
            )
        except (ValueError, RuntimeError, AssertionError) as error:
            return rows, audit, f"{seed}/{opponent}/{evaluated}: {error}"
        rows.append(row)
        if trace is not None:
            audit.append({"game": row, "trace": trace})
    if policy_digest(model) != identity["policy_sha256"]:
        return rows, audit, "Evaluation mutated the policy"
    return rows, audit, None


def preflight_validation(run, training):
    # Complete preflight for every loaded archive before any game starts.
    return [_load_candidate(run, identity, training)
            for identity in training["candidates"]]


def _load_candidate(run, identity, training):
    model, manifest = run.load_checkpoint(identity, identity["path"])
    check_checkpoint_resets(identity, manifest, training)
    return identity, model


def validate_campaign(run, runtime, *, opponents=VALIDATION_OPPONENTS):
    training = read_training(run)
    run.validation_destination()
    models = preflight_validation(run, training)
    return validate_preflighted(run, runtime, models, opponents=opponents)


def validate_preflighted(run, runtime, models, *, opponents,
                         bind_results=False):
    start = perf_counter()
    directory = run.validation_destination()
    directory.mkdir()
    seeds = run.config.validation_seeds
    rankings = []
    for identity, model in models:
        rows, _, error = _evaluate(
            run, model, identity, seeds, opponents, (PPO,),
        )
        write_json(candidate_results_path(directory, identity),
                   {"checkpoint": identity, "games": rows, "error": error})
        if error:
            raise ValueError(f"Validation failed: {error}")
        rankings.append(validation_result(
            identity, rows, seeds, opponents,
        ))
    ranking = rank_validation(rankings, include_random="random" in opponents)
    write_json(directory / "report.json", {
        "plan_sha256": run.plan_sha256, "ranking": ranking, "runtime": runtime,
        "seconds": perf_counter() - start,
    })
    evidence = (validation_binding(directory, [i for i, _ in models])
                if bind_results else None)
    return run.freeze(ranking, validation_evidence=evidence)


def _assert_frozen_bytes(run, identity, freeze_sha256):
    selected = run.root / SELECTED
    archive = digest(selected / "checkpoint.zip")
    manifest = digest(selected / "manifest.json")
    if (digest(run.root / "freeze.json") != freeze_sha256
            or manifest != identity["manifest_sha256"]
            or archive != identity["checkpoint_sha256"]):
        raise ValueError("Frozen selection changed during evaluation")


def held_out_campaign(run, runtime, *, replay_audit=False):
    start = perf_counter()
    freeze_path = run.root / "freeze.json"
    if not freeze_path.is_file():
        raise ValueError("Held-out evaluation requires a frozen selection")
    freeze_sha256 = digest(freeze_path)
    training = read_training(run)
    identity, model, manifest = run.frozen_checkpoint(training["candidates"])
    check_checkpoint_resets(identity, manifest, training)
    directory = run.root / "held-out"
    if replay_audit:
        return _replay_audit(run, directory, identity, model, freeze_sha256)
    directory.mkdir()  # Replay never overwrites the first held-out results.
    write_json(directory / "started.json", {
        "plan_sha256": run.plan_sha256, "freeze_sha256": freeze_sha256,
        "checkpoint": identity, "runtime": runtime,
    })
    seeds = run.config.held_out_seeds
    rows, audit, error = _evaluate(
        run, model, identity, seeds, HELD_OUT_OPPONENTS, HELD_OUT_POLICIES,
        audit_seeds=seeds[:AUDIT_SEED_COUNT],
    )
    write_json(directory / "games.json", rows)
    write_json(directory / "audit.json", _audit_record(run, identity, audit))
    report = held_out_report(
        rows, seeds, HELD_OUT_OPPONENTS, HELD_OUT_POLICIES,
        run.task.learner_seat, error,
    )
    report.update(checkpoint=identity, plan_sha256=run.plan_sha256,
                  freeze_sha256=freeze_sha256, seconds=perf_counter() - start)
    write_json(directory / "report.json", report)
    (directory / "report.txt").write_text(held_out_text(report, identity),
                                          encoding="utf-8")
    _assert_frozen_bytes(run, identity, freeze_sha256)
    if not report["valid"]:
        path = directory / "report.json"
        raise ValueError(f"Held-out protocol failed; see {path}")
    return report


def _audit_record(run, identity, games):
    return {"plan_sha256": run.plan_sha256, "checkpoint": identity,
            "games": games}


def _replay_audit(run, directory, identity, model, freeze_sha256):
    report = json.loads((directory / "report.json").read_text())
    expected = json.loads((directory / "audit.json").read_text())
    if not report["valid"] or report["freeze_sha256"] != freeze_sha256:
        raise ValueError("No valid held-out audit for the frozen selection")
    seeds = run.config.held_out_seeds[:AUDIT_SEED_COUNT]
    _, audit, error = _evaluate(
        run, model, identity, seeds, HELD_OUT_OPPONENTS, HELD_OUT_POLICIES,
        audit_seeds=seeds,
    )
    _assert_frozen_bytes(run, identity, freeze_sha256)
    actual = json.loads(json.dumps(_audit_record(run, identity, audit)))
    if error or actual != expected:
        raise ValueError("Held-out audit replay did not match")
    return {"audited_games": len(audit), "checkpoint": identity}
