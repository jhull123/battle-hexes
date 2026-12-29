# 20 — Crossroads objective-security reward shaping

## Reward accounting

The [increment 20 specification](../20-objective-security-reward-shaping.md)
adds an independent security weight to both trainers and the non-learning
inspector. Tests cover both learner seats, equal credit with changing security,
holds, objective-free play, invalid orders, resets, and discounted totals.
The cutoff checks cover a post-wrap arrival and fresh order IDs for the
opponent seat. Vectorized collection uses the final observation to bootstrap
once at cutoff and never at core completion; raw rows exclude the bootstrap.
Campaign tests exercise malformed evidence and a loaded discount mismatch in
the second candidate before any games or freeze. `./server-side-checks.sh`
passed, with the 11 DynamoDB integration tests skipped.

## Crossroads training and replay

Bounded CPU runs trained Wehrmacht for 48 accepted orders. Both trainers used
control weight `0.5` and discount `0.99`. Each ran twice with security weight
`0` and twice with `0.5`. Within each setting, all action, reward and reset
traces matched across repeats. Orders were legal, weights changed, and all
snapshots reloaded with legal predictions. The combined campaign selected
the 16-order checkpoint, completed its 12 held-out games and replayed all 12
exactly. These short runs verify integration.

For the combined campaign's first order, control stayed at `1.0` while
security fell from `0.854860` to `0.840333`. The row records control shaping
of `-0.005`, security shaping of `-0.011465`, and a raw reward of `-0.016465`
with base reward `0` (values rounded here).

The separate backward-parity check ran each trainer on pre-increment source
`c0de6d1bc44d9e77b0a9552755f81f42e979db63` using the same seeds, runtime, and
control weight `0.5`. Comparing parsed values against the new zero-security
runs matched the existing fields in all 48 rows from each trainer, including
the action sequence. The campaign episode trace and standalone manifest
reset trace matched across versions.

### Reproduce the bounded runs

From the repository root, use the
[pinned x86 CPU environment](../../../battle_agent_rl/PPO.md#reusable-scenario-campaign-09b-complete)
and its exports. The recorded smokes used Python `3.12.16`, PyTorch
`2.5.1+cpu`, NumPy `2.5.4`, Gymnasium `1.2.3` and SB3/SB3-Contrib `2.8.0`.

```sh
(
    set -eu
    scratch="$(mktemp -d "${TMPDIR:-/tmp}/crossroads-20.XXXXXX")" || exit 1
    python - "$scratch" <<'PY'
import json
from pathlib import Path
import sys

scratch = Path(sys.argv[1])
source = Path("specs/ppo-agent/evidence/14-crossroads-curriculum-smoke.json")
config = json.loads(source.read_text())
config.update(total_timesteps=48, n_steps=16, batch_size=8,
              objective_control_weight=0.5, validation_seeds=[180000],
              held_out_seeds=[190000])
for weight in (0, 0.5):
    config["objective_security_weight"] = weight
    (scratch / f"security-{weight}.json").write_text(json.dumps(config))
PY
    for weight in 0 0.5; do
        for repeat in 1 2; do
            python -m battle_agent_rl.experiments.ppo.cli train \
                --config "$scratch/security-$weight.json" \
                --run-dir "$scratch/campaign-$weight-$repeat"
            python -m battle_agent_rl.ppo.scenario_train \
                --scenario d_day_crossroads --learner-seat 1 --seed 23 \
                --total-timesteps 48 --cycle-limit 1 \
                --objective-control-weight 0.5 --objective-security-weight "$weight" \
                --run-dir "$scratch/standalone-$weight-$repeat"
        done
    done
    campaign() {
        python -m battle_agent_rl.experiments.ppo.cli "$@" \
            --config "$scratch/security-0.5.json" \
            --run-dir "$scratch/campaign-0.5-1"
    }
    campaign validate
    campaign held-out
    campaign held-out --replay-audit
)
```

## Historical reader compatibility and exact replay

The new readers validated the unversioned 09c campaign and all nine format-1
campaigns retained by increment 18. Checks opened their plans, validated
training logs, and loaded the frozen selections with the existing identity and
reset checks. Before/after file digests matched. The source-bound reader still
refused mismatched source and runtime bindings.

Separately, the [increment 18 replay procedure](18-crossroads-objective-control-evaluation.md#verification-and-reproduction)
matched all 33 audit games from the recorded source commit and runtime.
The [09c replay procedure](09c-crossroads-benchmark.md#reproduce-and-inspect)
matched all 36 audit games on a compatible checkout with its pinned runtime.
