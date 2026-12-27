"""Readable report built from the same records as the JSON comparison."""

from .curriculum_metrics import OUTCOMES


def _counts(outcomes):
    return "/".join(str(outcomes[key]) for key in OUTCOMES)


def _rates(rates):
    return "/".join(f"{rates[k]:.1%}" for k in OUTCOMES)


def _estimate(metric):
    lower, upper = metric["interval_95"]
    return f'{metric["mean"]:+.3f} [{lower:+.3f}, {upper:+.3f}]'


def comparison_text(report):
    if not report["valid"]:
        return ("Invalid comparison protocol; no strength verdict.\n"
                f'Error: {report.get("error") or "none"}; '
                f'missing: {len(report.get("missing", []))}; '
                f'opening mismatches: '
                f'{len(report.get("opening_mismatches", []))}. '
                "See per-game evidence and JSON report for details.\n")
    lines = [
        f'Primary verdict: {report["verdict"]}',
        "Airborne: scripted-live, epsilon 0. Results from Wehrmacht's seat.",
        "",
        "Policy | completed/scheduled | W/L/D | W/L/D rates | "
        "final score counts (Wehrmacht-Airborne) | mean margin",
    ]
    for row in report["matchups"]:
        scores = ", ".join(f'{a}-{b}: {cell["count"]}'
                           for cell in row["final_score_histogram"]
                           for a, b in [cell["scores"]])
        lines.append(
            f'{row["policy"]} | {row["completed"]}/{row["scheduled"]} | '
            f'{_counts(row["outcomes"])} | {_rates(row["outcome_rates"])} | '
            f'{scores} | {row["mean_final_margin"]:+.3f}'
        )
    lines.extend(("", "Paired contrast | match points | final margin"))
    for row in report["contrasts"]:
        lines.append(
            f'{row["left"]} minus {row["right"]} | '
            f'{_estimate(row["match_points"])} | '
            f'{_estimate(row["objective_margin"])}'
        )
    primary = report["contrasts"][0]
    lines.extend((
        "Intervals resample evaluation seed blocks for these trained pairs. "
        "Only decay minus fixed match points is primary.",
        "",
        "Decay minus fixed by model seed | match points | final margin",
    ))
    for seed in report["model_seeds"]:
        points = primary["match_points"]["by_model_seed"][str(seed)]
        margin = primary["objective_margin"]["by_model_seed"][str(seed)]
        lines.append(f"{seed} | {points:+.3f} | {margin:+.3f}")
    lines.extend(("", "Policy | boundary | cycle | games reaching sample | "
                  "Airborne control rates in objective order | "
                  "mean Wehrmacht/Airborne objective credit"))
    for row in report["matchups"]:
        for sample in row["objective_control"]:
            rates = ", ".join(f"{p:.1%}"
                              for p in sample["airborne_control_rate"])
            wehrmacht, airborne = sample["mean_objectives"]
            lines.append(
                f'{row["policy"]} | {sample["boundary"]} | '
                f'{sample["cycle"]} | {sample["games"]} | {rates} | '
                f'{wehrmacht:.3f}/{airborne:.3f}'
            )
    lines.extend(("", "Training run | reset epsilon | learner orders | W/L/D"))
    for name, buckets in report["training"].items():
        previous = 0
        for bucket in buckets:
            upper = bucket["epsilon_upper"]
            label = f"({previous}, {upper}]" if upper else "0"
            lines.append(
                f'{name} | {label} | {bucket["learner_orders"]} | '
                f'{_counts(bucket["outcomes"])}'
            )
            previous = upper
    return "\n".join(lines) + "\n"
