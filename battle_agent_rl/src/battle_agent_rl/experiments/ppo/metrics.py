"""Validation ranking and held-out game and seed-paired statistics."""

from collections import Counter, defaultdict
from itertools import product
import random
from statistics import mean

from .config import (
    BOOTSTRAP_INTERVAL_INDICES, BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED, PPO,
)
from battle_agent_rl.ppo.scenario_controllers import SCRIPTED_LIVE


_POINTS = {"win": 2, "draw": 1, "loss": 0}  # Twice the match points.


def matrix(rows, seeds, opponents, policies, *, policy_key="evaluated_policy"):
    expected = list(product(seeds, opponents, policies))
    allowed, by_game = set(expected), {}
    for row in rows:
        key = (row["seed"], row["opponent_policy"], row[policy_key])
        if key not in allowed or key in by_game:
            raise ValueError(f"Unexpected or duplicate matchup: {key}")
        if ((row["outcome"] in _POINTS
             and row["core_status"] == "completed" and row["scores_final"])
                or (row["outcome"] == "cutoff"
                    and row["core_status"] == "in_progress"
                    and not row["scores_final"])):
            by_game[key] = row
        else:
            raise ValueError(f"Inconsistent core ending for matchup: {key}")
    return by_game, [key for key in expected if key not in by_game]


def objective_margin(row):
    return row["scores"][0] - row["scores"][1]


def verify_final_score(row):
    """Check the recorded final score of a completed campaign matchup."""
    seed = row["seed"]
    if row.get("scores_final") is not True:
        raise ValueError(
            f"Expected a completed final game on game seed {seed}"
        )
    scores = row.get("scores")
    if ("cutoff_reason" not in row or row["cutoff_reason"] is not None
            or not isinstance(scores, list) or len(scores) != 2
            or any(type(score) is not int for score in scores)):
        raise ValueError(f"Invalid final score record on game seed {seed}")


def match_points_twice(row):
    return _POINTS[row["outcome"]]


def validation_result(checkpoint, rows, seeds, opponents):
    indexed, missing = matrix(rows, seeds, opponents, (PPO,))
    if missing or any(row["outcome"] == "cutoff" for row in rows):
        raise ValueError("Validation requires a complete, uncapped matrix")
    statistics = {}
    for opponent in opponents:
        games = [indexed[s, opponent, PPO] for s in seeds]
        statistics[opponent] = {
            "games": len(games),
            "match_points_times_two": sum(
                match_points_twice(g) for g in games),
            "objective_margin_total": sum(objective_margin(g) for g in games),
        }
    return {"checkpoint": checkpoint, "statistics": statistics}


def rank_validation(results, *, include_random=True):
    def sort_key(result):
        stats, checkpoint = result["statistics"], result["checkpoint"]
        tactical = stats[SCRIPTED_LIVE]
        tactical_key = (-tactical["match_points_times_two"],
                        -tactical["objective_margin_total"])
        random_key = ((-stats["random"]["match_points_times_two"],)
                      if include_random else ())
        return (*tactical_key, *random_key,
                checkpoint["steps"], checkpoint["path"])
    return sorted(results, key=sort_key)


def _mean(values):
    return mean(values) if values else None


def summarize_games(rows, scheduled):
    completed = [r for r in rows if r["scores_final"]]
    cutoffs = [{k: r[k] for k in ("seed", "scores", "cycle_limit",
                                  "cutoff_reason", "scores_final")}
               for r in rows if r["outcome"] == "cutoff"]
    counts = Counter(r["outcome"] for r in completed)
    histogram = Counter(tuple(r["scores"]) for r in completed)
    return {
        "scheduled": scheduled, "recorded": len(rows),
        "completed": len(completed),
        "outcomes": {key: counts[key] for key in _POINTS},
        "outcome_rates": {key: counts[key] / len(completed)
                          if completed else None for key in _POINTS},
        "final_score_histogram": [
            {"scores": scores, "count": count}
            for scores, count in sorted(histogram.items())
        ],
        "mean_final_scores": [_mean([r["scores"][i] for r in completed])
                              for i in (0, 1)],
        "mean_final_margin": _mean([objective_margin(r) for r in completed]),
        "cutoff_count": len(cutoffs),
        "cutoff_rate": len(cutoffs) / scheduled,
        "cutoffs": cutoffs,
    }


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


def verify_objective_samples(row, objective_count, *, horizon=None):
    samples = row["objective_control"]
    ending = row["ending_turn"]
    if horizon is not None:
        cycles = [ending, *(sample["cycle"] for sample in samples)]
        if any(type(cycle) is not int or not 1 <= cycle <= horizon
               for cycle in cycles):
            raise ValueError(
                f"Objective ending or sample outside scenario horizon on "
                f"game seed {row['seed']}"
            )
    if any(len(s["airborne_control"]) != objective_count
           or any(type(bit) is not int or bit not in (0, 1)
                  for bit in s["airborne_control"]) for s in samples):
        raise ValueError("Invalid objective occupation bits")
    boundaries = [(s["boundary"], s["cycle"]) for s in samples]
    last_cycle = ending
    if not row["scores_final"]:
        # The environment wraps before checking the limit and stops before
        # sampling the next cycle start.
        limit = row.get("cycle_limit")
        if type(limit) is not int or limit < 1 or ending != limit + 1:
            raise ValueError("Objective cutoff does not match the cycle limit")
        last_cycle = limit
    expected = [("cycle_start", cycle) for cycle in range(1, last_cycle + 1)]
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
    endpoints = [sums[index] for index in BOOTSTRAP_INTERVAL_INDICES]
    denominator = scale * len(seeds)
    return {
        "mean": sum(block_sums.values()) / denominator,
        "interval_95": [value / denominator for value in endpoints],
        "interval_sums": endpoints,
        "denominator": denominator,
    }


def paired_difference(ppo, baseline):
    seeds = sorted(s for s in ppo.keys() & baseline.keys()
                   if ppo[s]["scores_final"] and baseline[s]["scores_final"])
    differences = [
        ((match_points_twice(ppo[s]) - match_points_twice(baseline[s])) / 2,
         objective_margin(ppo[s]) - objective_margin(baseline[s]))
        for s in seeds
    ]
    names = ("match_points", "objective_margin")
    result = {name: None for name in names}
    if seeds:
        rng = random.Random(BOOTSTRAP_SEED)
        points, margins = [], []
        for _ in range(BOOTSTRAP_SAMPLES):
            games = rng.choices(differences, k=len(seeds))
            points.append(mean(d[0] for d in games))
            margins.append(mean(d[1] for d in games))
        for i, replicate in enumerate((points, margins)):
            replicate.sort()
            result[names[i]] = {
                "mean": mean(d[i] for d in differences),
                "interval_95": [replicate[j]
                                for j in BOOTSTRAP_INTERVAL_INDICES],
            }
    return {"paired_seeds": seeds, "paired_count": len(seeds), **result}


def opening_mismatches(indexed, seeds, opponents, policies, evaluated_seat):
    if evaluated_seat == 0:
        return []  # The varied policy opens, not the fixed opponent.
    mismatches = []
    for seed, opponent in product(seeds, opponents):
        openings = [indexed[key]["opening"]["first_seat"]
                    for policy in policies
                    if (key := (seed, opponent, policy)) in indexed]
        if openings and any(value != openings[0] for value in openings[1:]):
            mismatches.append({"seed": seed, "opponent": opponent})
    return mismatches


def held_out_report(rows, seeds, opponents, policies, evaluated_seat,
                    error=None):
    indexed, missing = matrix(rows, seeds, opponents, policies)
    mismatches = opening_mismatches(
        indexed, seeds, opponents, policies, evaluated_seat,
    )
    matchups, contrasts = [], []
    for opponent in opponents:
        games = {p: {s: indexed[s, opponent, p] for s in seeds
                     if (s, opponent, p) in indexed} for p in policies}
        for policy in policies:
            matchups.append({"opponent": opponent, "policy": policy,
                             **summarize_games(list(games[policy].values()),
                                               len(seeds))})
            if policy != PPO:
                differences = paired_difference(games[PPO], games[policy])
                contrasts.append({"opponent": opponent, "baseline": policy,
                                  **differences})
    invalid = bool(error or missing or mismatches
                   or any(m["cutoff_count"] for m in matchups))
    primary = next(c for c in contrasts
                   if c["opponent"] == c["baseline"] == SCRIPTED_LIVE)
    return {"matchups": matchups, "contrasts": contrasts, "primary": primary,
            "evaluated_seat": evaluated_seat, "missing": missing,
            "opening_mismatches": mismatches,
            "opening_check_applicable": evaluated_seat == 1,
            "error": error, "valid": not invalid,
            "verdict": _verdict(primary["match_points"], invalid)}


def _verdict(statistic, invalid):
    if invalid:
        return "invalid protocol"
    lower, upper = statistic["interval_95"]
    if lower > 0:
        return "improvement supported"
    if upper < 0:
        return "weakness supported"
    return "inconclusive"
