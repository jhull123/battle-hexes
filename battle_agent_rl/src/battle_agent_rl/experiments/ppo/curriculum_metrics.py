"""Seed-block comparisons and objective-control summaries for increment 15."""

from bisect import bisect_left
from collections import Counter, defaultdict
import random
from statistics import mean

from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE
from .config import BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED
from .curriculum_plan import (
    ARMS, EPSILON_BUCKETS, INTERVAL_INDICES, SERVING, TACTICAL, run_id,
)
from .metrics import (
    match_points_twice, matrix, objective_margin, opening_mismatches,
    summarize_games,
)


METRICS = {"match_points": match_points_twice,
           "objective_margin": objective_margin}
OUTCOMES = ("win", "loss", "draw")


def training_buckets(episodes):
    buckets = [{"epsilon_upper": upper, "learner_orders": 0,
                "outcomes": dict.fromkeys(OUTCOMES, 0)}
               for upper in EPSILON_BUCKETS]
    for episode in episodes:
        bucket = buckets[bisect_left(EPSILON_BUCKETS, episode["epsilon"])]
        bucket["learner_orders"] += episode["decisions"]
        if episode["outcome"] is not None:
            bucket["outcomes"][episode["outcome"]] += 1
    return buckets


def objective_series(games, *, horizon=None):
    groups = defaultdict(list)
    for game in games:
        for sample in game["objective_control"]:
            key = (sample["boundary"], sample["cycle"])
            groups[key].append(sample["airborne_control"])
    if horizon is not None:
        for cycle in range(1, horizon + 1):
            groups.setdefault(("cycle_start", cycle), [])
    result = []
    for (boundary, cycle), controls in sorted(groups.items()):
        rates = ([mean(bits) for bits in zip(*controls, strict=True)]
                 if controls else None)
        airborne = sum(rates) if rates is not None else None
        sample = {
            "boundary": boundary, "cycle": cycle, "games": len(controls),
            "airborne_control_rate": rates,
            "mean_objectives": [len(rates) - airborne, airborne]
            if rates is not None else None,
        }
        if horizon is not None and boundary == "cycle_start":
            sample["conditional_on"] = "reaching this cycle"
        result.append(sample)
    return result


def verify_objective_samples(row, objective_count):
    samples = row["objective_control"]
    if any(len(s["airborne_control"]) != objective_count
           or any(type(bit) is not int or bit not in (0, 1)
                  for bit in s["airborne_control"]) for s in samples):
        raise ValueError("Invalid objective occupation bits")
    ending = row["ending_turn"]
    boundaries = [(s["boundary"], s["cycle"]) for s in samples]
    expected = [("cycle_start", cycle) for cycle in range(1, ending + 1)]
    if row["scores_final"]:
        expected.append(("terminal", ending))
    if boundaries != expected:
        raise ValueError("Objective samples do not match the reached cycles")


def bootstrap(block_sums, scale):
    """Resample sorted whole seed blocks, keeping integer replicate sums."""
    seeds = sorted(block_sums)
    rng = random.Random(BOOTSTRAP_SEED)
    sums = sorted(sum(block_sums[seed] for seed in rng.choices(
        seeds, k=len(seeds),
    )) for _ in range(BOOTSTRAP_SAMPLES))
    endpoints = [sums[index] for index in INTERVAL_INDICES]
    denominator = scale * len(seeds)
    return {"mean": sum(block_sums.values()) / denominator,
            "interval_95": [value / denominator for value in endpoints],
            "interval_sums": endpoints, "denominator": denominator}


def verdict(interval_sums):
    lower, upper = interval_sums
    if lower > 0:
        return "decay supported"
    if upper < 0:
        return "fixed favored"
    return "inconclusive"


def _contrast(indexed, seeds, model_seeds, arms, left, right):
    pairs = [
        (run_id(left, seed), run_id(right, seed) if right in arms else right)
        for seed in model_seeds
    ]
    inputs = {}
    for seed in sorted(seeds):
        rows = [(indexed[seed, SCRIPTED_LIVE, a],
                 indexed[seed, SCRIPTED_LIVE, b]) for a, b in pairs]
        inputs[seed] = {
            name: [metric(a) - metric(b) for a, b in rows]
            for name, metric in METRICS.items()
        }
    output = {"left": left, "right": right,
              "seed_blocks": [{"seed": seed, **values}
                              for seed, values in inputs.items()]}
    for name in METRICS:
        unit = 2 if name == "match_points" else 1
        block_sums = {seed: sum(values[name])
                      for seed, values in inputs.items()}
        output[name] = bootstrap(block_sums, unit * len(model_seeds))
        output[name]["by_model_seed"] = {
            str(seed): mean(values[name][i] for values in inputs.values())
            / unit
            for i, seed in enumerate(model_seeds)
        }
    return output


def comparison_report(
    rows, seeds, model_seeds, objective_count, training, *, error=None,
    arms=tuple(ARMS), primary=("decay", "fixed"), decide=verdict, horizon=None,
):
    policies = [run_id(arm, seed) for arm in arms for seed in model_seeds]
    policies.extend((SERVING, TACTICAL))
    try:
        return _report(rows, seeds, model_seeds, objective_count, training,
                       policies, error, arms, primary, decide, horizon)
    except (ValueError, TypeError, KeyError) as problem:
        return {"valid": False, "verdict": None,
                "error": str(problem), "training": training}


def _summary(games, scheduled, horizon):
    summary = summarize_games(games, scheduled)
    if horizon is not None:
        margins = Counter(objective_margin(g) for g in games
                          if g["scores_final"])
        summary["final_margin_histogram"] = [
            {"margin": margin, "count": count}
            for margin, count in sorted(margins.items())
        ]
    return dict(summary, objective_control=objective_series(
        games, horizon=horizon,
    ))


def _report(rows, seeds, model_seeds, objective_count, training, policies,
            error, arms, primary, decide, horizon):
    indexed, missing = matrix(rows, seeds, (SCRIPTED_LIVE,), policies,
                              policy_key="policy_id")
    mismatches = opening_mismatches(indexed, seeds, (SCRIPTED_LIVE,),
                                    policies, 1)
    for row in rows:
        if row["scores_final"]:
            verify_objective_samples(row, objective_count)
    games_by_policy = defaultdict(list)
    for row in rows:
        games_by_policy[row["policy_id"]].append(row)
    matchups = [
        {"policy": policy,
         **_summary(games_by_policy[policy], len(seeds), horizon)}
        for policy in policies
    ]
    valid = not (error or missing or mismatches
                 or any(m["cutoff_count"] for m in matchups))
    result = {"valid": valid, "error": error, "missing": missing,
              "opening_mismatches": mismatches, "matchups": matchups,
              "model_seeds": list(model_seeds), "training": training,
              "verdict": None, "contrasts": []}
    if horizon is not None:
        result["arms"] = [
            dict(arm=arm, **_summary(
                [game for seed in model_seeds
                 for game in games_by_policy[run_id(arm, seed)]],
                len(seeds) * len(model_seeds), horizon,
            ))
            for arm in arms
        ]
    if valid:
        comparisons = [
            primary,
            *((arm, primary[1]) for arm in arms if arm not in primary),
            *((arm, baseline)
              for arm in arms for baseline in (SERVING, TACTICAL)),
        ]
        contrasts = [_contrast(indexed, seeds, model_seeds, arms, left, right)
                     for left, right in comparisons]
        result["contrasts"] = contrasts
        endpoints = contrasts[0]["match_points"]["interval_sums"]
        result["verdict"] = decide(endpoints)
    return result
