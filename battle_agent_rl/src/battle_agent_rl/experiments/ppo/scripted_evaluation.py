"""Evaluate one frozen campaign policy against fully scripted play."""

from time import perf_counter

from battle_agent_rl.ppo.artifacts import digest, policy_digest, write_json
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE
from battle_agent_rl.ppo.scenario_policy import ScenarioPolicy

from .config import PPO
from .curriculum_evaluation import EvaluatedPolicy, play_comparison_game
from .evaluation import _assert_frozen_bytes
from .metrics import matrix, summarize_games
from .training_evidence import check_checkpoint_resets, read_training


def evaluate_scripted_campaign(run, runtime):
    """Save one complete held-out game per seed for the frozen policy."""
    start = perf_counter()
    freeze_sha256 = digest(run.root / "freeze.json")
    training = read_training(run)
    identity, model, manifest = run.frozen_checkpoint(training["candidates"])
    check_checkpoint_resets(identity, manifest, training)
    policy = EvaluatedPolicy(PPO, ScenarioPolicy(model, run.task), identity,
                             model_seed=run.config.model_seed)
    metadata = {"plan_sha256": run.plan_sha256, "freeze_sha256": freeze_sha256,
                "checkpoint": identity}
    directory = run.root / "held-out"
    directory.mkdir()
    write_json(directory / "started.json", dict(metadata, runtime=runtime))

    rows, error = _play_scripted(run, policy, freeze_sha256)
    write_json(directory / "games.json", rows)
    seeds = run.config.held_out_seeds
    _, missing = matrix(rows, seeds, (SCRIPTED_LIVE,), (PPO,))
    summary = summarize_games(rows, len(seeds))
    report = dict(metadata, **summary, opponent=SCRIPTED_LIVE,
                  missing=missing, error=error, seconds=perf_counter() - start,
                  valid=not (error or missing or summary["cutoff_count"]))
    path = directory / "report.json"
    write_json(path, report)
    if not report["valid"]:
        raise ValueError(f"Invalid scripted held-out evaluation; see {path}")
    return report


def _play_scripted(run, policy, freeze_sha256):
    settings = run.config.opponent_schedule.scripted_opening
    opening = settings.controller_settings()
    rows = []
    try:
        for seed in run.config.held_out_seeds:
            row, _ = play_comparison_game(run.task, seed, PPO, policy,
                                          opening, audit=False)
            rows.append(row)
        expected_digest = policy.checkpoint["policy_sha256"]
        if policy_digest(policy.policy.model) != expected_digest:
            raise ValueError("Evaluation mutated the policy")
        _assert_frozen_bytes(run, policy.checkpoint, freeze_sha256)
    except (ValueError, RuntimeError, AssertionError, OSError) as error:
        return rows, str(error)
    return rows, None
