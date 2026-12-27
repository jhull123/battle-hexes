"""Validation ranking and held-out seed-paired statistics."""

from collections import Counter
from itertools import product
import random
from statistics import mean

from .config import BOOTSTRAP_SAMPLES, BOOTSTRAP_SEED, PPO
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
                "interval_95": [replicate[249], replicate[9749]],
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
