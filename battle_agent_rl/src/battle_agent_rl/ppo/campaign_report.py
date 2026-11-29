"""Human-readable companion to the per-game and statistical JSON reports."""

from .campaign_config import PROTOCOL


def _estimate(metric):
    if metric is None:
        return "n/a"
    lower, upper = metric["interval_95"]
    return f'{metric["mean"]:+.3f} [{lower:+.3f}, {upper:+.3f}]'


def held_out_text(report, checkpoint):
    lines = [
        f'Selected checkpoint: {checkpoint["checkpoint_sha256"]}',
        f'Evaluated core seat: {report["evaluated_seat"]} (zero-based)',
        f'Primary verdict: {report["verdict"]}',
        "",
        "Opponent / policy | completed/scheduled | W/L/D | cutoffs | "
        "final score counts (evaluated-opponent) | mean objective margin",
    ]
    for row in report["matchups"]:
        counts = "/".join(str(row["outcomes"][k])
                          for k in ("win", "loss", "draw"))
        objectives = ", ".join(
            f'{a}-{b}: {cell["count"]}'
            for cell in row["final_score_histogram"]
            for a, b in [cell["scores"]]
        ) or "n/a"
        lines.append(
            f'{row["opponent"]} / {row["policy"]} | '
            f'{row["completed"]}/{row["scheduled"]} | {counts} | '
            f'{row["cutoff_count"]} | {objectives} | '
            f'{row["mean_final_margin"]}'
        )
    lines.extend(("", "Paired PPO minus baseline (mean and 95% intervals)",
                  "Opponent / baseline | pairs | match points | margin"))
    for row in report["contrasts"]:
        lines.append(
            f'{row["opponent"]} / {row["baseline"]} | {row["paired_count"]} | '
            f'{_estimate(row["match_points"])} | '
            f'{_estimate(row["objective_margin"])}'
        )
    primary = PROTOCOL["primary"]
    lines.extend((
        "",
        f'Primary: {primary["baseline"]} baseline vs {primary["opponent"]} '
        "opponent, match points only. Other contrasts are descriptive.",
        "Intervals resample paired game seeds, not training runs.",
        "Cutoff scores are not final and are excluded from paired estimates.",
    ))
    if not report["valid"]:
        missing, mismatches = report["missing"], report["opening_mismatches"]
        lines.append(f'Protocol failure: {len(missing)} missing cells; '
                     f'{len(mismatches)} opening mismatches; '
                     f'error: {report["error"] or "none"}. See JSON details.')
    return "\n".join(lines) + "\n"
