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
    arm_rows = [dict(row, policy=f'Arm: {row["arm"]}')
                for row in report.get("arms", [])]
    results = report["matchups"] + arm_rows
    lines = [
        f'Primary verdict: {report["verdict"]}',
        "Airborne: scripted-live, epsilon 0. Results from Wehrmacht's seat.",
        "",
    ]
    lines.extend(_outcome_table(results, margins=bool(arm_rows)))
    lines.extend(_contrast_table(report))
    if arm_rows:
        lines.extend(("", "Cycle-start objective control "
                      "(conditional on reaching that cycle).",
                      "Late-cycle averages may compare different subsets "
                      "of games because some games end earlier."))
        lines.extend(_control_table(results, "cycle_start"))
        lines.extend(("", "Terminal objective control (at the core ending)."))
        lines.extend(_control_table(results, "terminal"))
    else:
        lines.extend(_control_table(results))
    lines.extend(_training_table(report["training"]))
    return "\n".join(lines) + "\n"


def _outcome_table(results, *, margins):
    distribution = ("final margin counts" if margins else
                    "final score counts (Wehrmacht-Airborne)")
    lines = ["Policy | completed/scheduled | W/L/D | W/L/D rates | "
             f"{distribution} | mean margin"]
    for row in results:
        if margins:
            scores = ", ".join(f'{cell["margin"]:+d}: {cell["count"]}'
                               for cell in row["final_margin_histogram"])
        else:
            scores = ", ".join(f'{a}-{b}: {cell["count"]}'
                               for cell in row["final_score_histogram"]
                               for a, b in [cell["scores"]])
        lines.append(
            f'{row["policy"]} | {row["completed"]}/{row["scheduled"]} | '
            f'{_counts(row["outcomes"])} | {_rates(row["outcome_rates"])} | '
            f'{scores} | {row["mean_final_margin"]:+.3f}'
        )
    return lines


def _contrast_table(report):
    lines = ["", "Paired contrast | match points | final margin"]
    for row in report["contrasts"]:
        lines.append(
            f'{row["left"]} minus {row["right"]} | '
            f'{_estimate(row["match_points"])} | '
            f'{_estimate(row["objective_margin"])}'
        )
    primary = report["contrasts"][0]
    label = f'{primary["left"]} minus {primary["right"]}'
    lines.extend((
        "Intervals resample evaluation seed blocks for these trained pairs. "
        f"Only {label} match points is primary.",
        "",
        f"{label.capitalize()} by model seed | match points | final margin",
    ))
    for seed in report["model_seeds"]:
        points = primary["match_points"]["by_model_seed"][str(seed)]
        margin = primary["objective_margin"]["by_model_seed"][str(seed)]
        lines.append(f"{seed} | {points:+.3f} | {margin:+.3f}")
    return lines


def _control_table(results, boundary=None):
    lines = ["", "Policy | boundary | cycle | games reaching sample | "
             "Airborne control rates in objective order | "
             "mean Wehrmacht/Airborne objective credit"]
    for row in results:
        for sample in row["objective_control"]:
            if boundary is not None and sample["boundary"] != boundary:
                continue
            rates = credit = "—"
            if sample["games"]:
                rates = ", ".join(f"{p:.1%}"
                                  for p in sample["airborne_control_rate"])
                wehrmacht, airborne = sample["mean_objectives"]
                credit = f"{wehrmacht:.3f}/{airborne:.3f}"
            lines.append(f'{row["policy"]} | {sample["boundary"]} | '
                         f'{sample["cycle"]} | {sample["games"]} | '
                         f'{rates} | {credit}')
    return lines


def _training_table(training):
    lines = ["", "Training run | reset epsilon | learner orders | W/L/D"]
    for name, buckets in training.items():
        previous = 0
        for bucket in buckets:
            upper = bucket["epsilon_upper"]
            label = f"({previous}, {upper}]" if upper else "0"
            lines.append(
                f'{name} | {label} | {bucket["learner_orders"]} | '
                f'{_counts(bucket["outcomes"])}'
            )
            previous = upper
    return lines
