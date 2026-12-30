"""Validation, freeze enforcement, and replay for paired PPO comparisons."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import product
import json

from battle_agent_rl.ppo.artifacts import digest, policy_digest, write_json
from battle_agent_rl.ppo.crossroads_artifact import (
    CAMPAIGN_DIR, CrossroadsArtifact,
)
from battle_agent_rl.ppo.decision_observation import objective_control
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE
from battle_agent_rl.ppo.scenario_policy import ScenarioPolicy
from .config import AUDIT_SEED_COUNT, PPO
from .curriculum_metrics import comparison_report, training_buckets
from .curriculum_plan import (
    REFERENCE, SERVING, TACTICAL, verify_serving_files,
)
from .curriculum_report import comparison_text
from .evaluation import (
    preflight_validation, validate_campaign, validate_preflighted,
)
from .games import play_game
from .movement_audit import tactical_review
from .store import SELECTED, read_json, write_once
from .training_evidence import check_checkpoint_resets, read_training
from .validation_evidence import verify_validation_selection


def read_comparison_training(plan):
    records = {name: read_training(run) for name, run in plan.runs.items()}
    initial_weights = defaultdict(set)
    for name, run in plan.runs.items():
        initial_weights[run.config.model_seed].add(
            records[name]["initial_policy_sha256"],
        )
    for seed, digests in initial_weights.items():
        if len(digests) != 1:
            raise ValueError(f"Model seed {seed}: initial weights differ")
    return records


def _freeze_record(plan):
    verify_serving_files()
    runs = {}
    for name, run in plan.runs.items():
        path = run.root / "freeze.json"
        identity = read_json(path)["checkpoint"]
        for filename, key in (("manifest.json", "manifest_sha256"),
                              ("checkpoint.zip", "checkpoint_sha256")):
            if digest(run.root / SELECTED / filename) != identity[key]:
                raise ValueError(f"{name}: frozen artifact digest mismatch")
        runs[name] = {"freeze_sha256": digest(path), "checkpoint": identity,
                      "training_sha256": digest(run.root / "training.json")}
    return {"plan_sha256": plan.sha256, "runs": runs,
            "09c_reference": REFERENCE}


def _check_freeze(plan):
    path = plan.root / "freeze.json"
    if not path.is_file():
        raise ValueError("Held-out requires all frozen selections")
    if read_json(path) != _freeze_record(plan):
        raise ValueError("Experiment freeze does not match the recorded runs")
    return digest(path)


def validate(plan, runtime):
    path = plan.root / "freeze.json"
    if path.exists() or (plan.root / "held-out").exists():
        raise ValueError("Validation cannot replace an existing selection")
    records = read_comparison_training(plan)
    verify_serving_files()
    for run in plan.runs.values():
        run.validation_destination()
    bind_results = plan.protocol.get("bind_validation_results", False)
    preflighted = {
        name: preflight_validation(run, records[name])
        for name, run in plan.runs.items()
    } if bind_results else {}
    for name, run in plan.runs.items():
        result = _validate_run(run, runtime, preflighted.pop(name, None))
        step = result["checkpoint"]["steps"]
        print(f"{name}: froze step {step}", flush=True)
    write_once(path, _freeze_record(plan))
    return path


def _validate_run(run, runtime, models):
    opponents = (SCRIPTED_LIVE,)
    if models is None:
        return validate_campaign(run, runtime, opponents=opponents)
    return validate_preflighted(
        run, runtime, models, opponents=opponents, bind_results=True,
    )


@dataclass(frozen=True)
class EvaluatedPolicy:
    controller: str
    policy: ScenarioPolicy | None = None
    checkpoint: dict | None = None
    arm: str | None = None
    model_seed: int | None = None

    def record(self):
        return {"arm": self.arm, "model_seed": self.model_seed,
                "step": self.checkpoint["steps"] if self.checkpoint else None,
                "artifact": self.checkpoint}


def _load_policies(plan, records):
    policies = {}
    for name, run in plan.runs.items():
        training = records[name]
        if plan.protocol.get("bind_validation_results", False):
            verify_validation_selection(run, training)
        identity, model, manifest = run.frozen_checkpoint(
            training["candidates"],
        )
        check_checkpoint_resets(identity, manifest, training)
        policies[name] = EvaluatedPolicy(
            PPO, ScenarioPolicy(model, run.task), identity,
            name.rsplit("-", 1)[0], run.config.model_seed,
        )
    task = plan.reference_run.task
    reference, manifest = CrossroadsArtifact(CAMPAIGN_DIR).load_policy(
        task, REFERENCE["checkpoint_sha256"],
    )
    identity = read_json(CAMPAIGN_DIR / "freeze.json")["checkpoint"]
    policies[SERVING] = EvaluatedPolicy(
        PPO, reference, identity, model_seed=manifest["training_seed"],
    )
    policies[TACTICAL] = EvaluatedPolicy(SCRIPTED_LIVE)
    return policies


def play_comparison_game(task, seed, name, entry, opening, *, audit,
                         audit_movement=False):
    samples = []

    def sample(binding, boundary):
        samples.append({
            "cycle": binding.game.turn_number, "boundary": boundary,
            "airborne_control": objective_control(binding),
        })

    row, trace = play_game(
        task, seed, entry.controller, SCRIPTED_LIVE, opening,
        policy=entry.policy,
        checkpoint=entry.checkpoint["checkpoint_sha256"]
        if entry.checkpoint else None,
        audit=audit, observe_boundary=sample, audit_movement=audit_movement,
    )
    return dict(row, policy_id=name, objective_control=samples,
                **entry.record()), trace


def _play_matrix(plan, policies, seeds, audit_seeds):
    run = plan.reference_run
    settings = run.config.opponent_schedule.scripted_opening
    opening = settings.controller_settings()
    rows, audit = [], []
    for seed, (name, entry) in product(seeds, policies.items()):
        try:
            row, trace = play_comparison_game(
                run.task, seed, name, entry, opening,
                audit=seed in audit_seeds,
                audit_movement=bool(plan.protocol.get("tactical_review")),
            )
        except (ValueError, RuntimeError, AssertionError) as error:
            return rows, audit, f"{seed}/{name}: {error}"
        rows.append(row)
        if trace is not None:
            audit.append({"game": row, "trace": trace})
    for name, entry in policies.items():
        if (entry.policy is not None and policy_digest(entry.policy.model)
                != entry.checkpoint["policy_sha256"]):
            return rows, audit, f"{name}: evaluation mutated the policy"
    return rows, audit, None


def _report(plan, rows, records, freeze_sha256, compare, error=None):
    run = plan.reference_run
    training = {name: training_buckets(record["episodes"])
                for name, record in records.items()}
    report = compare(
        rows, run.config.held_out_seeds, plan.model_seeds,
        len(run.task.spec.objective_coords), training, error=error,
    )
    return dict(report, plan_sha256=plan.sha256, freeze_sha256=freeze_sha256)


def evaluate(plan, runtime, *, replay_audit=False, compare=comparison_report):
    freeze_sha256 = _check_freeze(plan)
    records = read_comparison_training(plan)
    policies = _load_policies(plan, records)
    directory = plan.root / "held-out"
    run = plan.reference_run
    seeds = run.config.held_out_seeds
    metadata = {"plan_sha256": plan.sha256, "freeze_sha256": freeze_sha256}
    if replay_audit:
        return _replay(plan, policies, directory, metadata, runtime)

    directory.mkdir()
    write_json(directory / "started.json", dict(metadata, runtime=runtime))
    rows, audit, error = _play_matrix(plan, policies, seeds,
                                      seeds[:AUDIT_SEED_COUNT])
    try:
        _assert_frozen(plan, freeze_sha256)
    except (ValueError, OSError, KeyError) as problem:
        error = str(problem) if error is None else f"{error}; {problem}"
    report = _report(plan, rows, records, freeze_sha256, compare, error)
    write_json(directory / "games.json", rows)
    write_json(directory / "audit.json", dict(metadata, games=audit))
    write_json(directory / "report.json", report)
    (directory / "report.txt").write_text(comparison_text(report),
                                          encoding="utf-8")
    if not report["valid"]:
        raise ValueError(f"Invalid held-out; see {directory}/report.json")
    if plan.protocol.get("tactical_review"):
        write_json(directory / "tactical-review.json", _review(plan, audit))
    return f'{directory / "report.txt"}: {report["verdict"]}'


def _assert_frozen(plan, expected):
    if _check_freeze(plan) != expected:
        raise ValueError("Experiment freeze changed during evaluation")


def _review(plan, audit):
    run = plan.reference_run
    return tactical_review(
        audit, run.config.held_out_seeds[:AUDIT_SEED_COUNT], plan.model_seeds,
        plan.protocol["tactical_review"]["arms"],
        run.task.spec.objective_coords,
    )


def _replay(plan, policies, directory, metadata, runtime):
    expected = read_json(directory / "audit.json")
    report = read_json(directory / "report.json")
    if not report["valid"] or any(report[k] != v for k, v in metadata.items()):
        raise ValueError("No valid audit for the frozen experiment")
    run = plan.reference_run
    seeds = run.config.held_out_seeds[:AUDIT_SEED_COUNT]
    _, audit, error = _play_matrix(plan, policies, seeds, seeds)
    _assert_frozen(plan, metadata["freeze_sha256"])
    actual = json.loads(json.dumps(dict(metadata, games=audit)))
    if error or actual != expected:
        raise ValueError(f"Held-out replay mismatch: {error or 'trace'}")
    if plan.protocol.get("tactical_review"):
        review = read_json(directory / "tactical-review.json")
        if json.loads(json.dumps(_review(plan, audit))) != review:
            raise ValueError("Held-out replay mismatch: tactical review")
    # Leave original evaluation evidence untouched when repeating the replay.
    path = directory / "replay-verification.json"
    try:
        write_once(path, dict(metadata, games=len(audit), runtime=runtime))
    except FileExistsError:
        pass
    return f"Replayed {len(audit)} held-out audit games exactly"


def regenerate_report(plan, *, compare=comparison_report):
    directory = plan.root / "held-out"
    frozen = _check_freeze(plan)
    original = read_json(directory / "report.json")
    report = _report(plan, read_json(directory / "games.json"),
                     read_comparison_training(plan), frozen, compare,
                     original["error"])
    if json.loads(json.dumps(report)) != original:
        raise ValueError("Retained rows do not reproduce the held-out report")
    return comparison_text(report).rstrip()
