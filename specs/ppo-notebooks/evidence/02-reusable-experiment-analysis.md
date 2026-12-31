# Reusable experiment analysis verification

[Increment 02 specification](../02-extract-reusable-experiment-analysis.md) ·
[Objective-control pilot notebook](../../../battle_agent_rl/notebooks/18-objective-control-reward-shaping.ipynb)

## Saved pilot regression

Executed the notebook at `d50779b` and the refactored notebook in separate fresh
kernels using Section 14's load-only setup: x86_64 Python 3.12.16, Torch
`2.5.1+cpu`, NumPy `2.5.4`, Gymnasium `1.2.3`, Stable-Baselines3 and SB3-Contrib
`2.8.0`, and Matplotlib `3.11.2`. Both executions used the original
`~/.local/share/battle-hexes/notebook-runs/half-budget-4096/` records and the
retained Increment 18 archive.

Both loaded nine training runs, nine freezes, 432 validation games and 576
held-out games. The seven analysis cells reproduced the same tables,
summaries and rendered figures byte-for-byte. The underlying plot values
matched to floating-point roundoff. Full-precision bootstrap estimates,
interval endpoints and across-model-seed ranges matched exactly. The pilot
won 8 of 576 games versus 32 of 576 on the matched benchmark records.

| Weight | Pilot minus benchmark win rate (95% paired interval, percentage points) | Pilot minus benchmark final objective margin (95% paired interval) |
| --- | --- | --- |
| 0 | −5.21 [−8.33, −2.60] | −0.312 [−0.438, −0.188] |
| 0.5 | −2.08 [−5.21, +1.04] | −0.646 [−0.802, −0.490] |
| 1 | −5.21 [−8.85, −2.08] | −0.031 [−0.135, +0.073] |

The check failed on any campaign invocation, training or game play and
compared file digests and modification times before and after. The saved
pilot and official archive were unchanged.

## Partial and absent evidence

A fresh load-only kernel read a scratch copy containing six training runs,
five freezes, 240 validation games and 256 held-out games. It showed the
available diagnostics and reproduced the complete weight-0 comparison.
It explained that weights 0.5 and 1 lacked held-out results for some or all
of their configured model seeds and omitted those comparisons. With an
absent pilot root, the notebook still showed the official benchmark and
left the pilot root absent.

Unit tests cover reward summaries including unversioned logs, frozen
validation identities, draw and cutoff accounting, objective horizons and
early endings, whole game-seed blocks, and invalid pairs including mixed
checkpoint steps and same-step mixed artifacts. The campaign-client test
also verifies that available training, validation and held-out evidence
remains analyzable while other stages are pending.

## Campaign compatibility

The current code matched the retained Increment 09c report metrics exactly
and regenerated the Increment 15, 18 and 21 reports byte-for-byte. The
documented audit commands replayed all 36 Increment 09c and 24 Increment 15
audit games on the current checkout. The recorded clean commits and
dependency inventory reproduced all 33 Increment 18 and 24 Increment 21
audit games, and their reports, using copies of the retained bundles.

The server-side test suite passed: 235 core, 563 agent and 326 API tests,
with 11 DynamoDB integration skips. The inspection smokes passed, as did
Flake8, Ruff and the Pylint module-size check on the final files.

## PR #455 review follow-up

Crossroads hold-versus-hold at seed `3` with `cycle_limit=3` recorded an
external cutoff at `ending_turn=4`, with cycle-start samples for cycles 1–3
and no terminal sample. Objective diagnostics counted those three samples
and excluded the cutoff from terminal statistics. Unit tests also reject
missing, extra, terminal and out-of-horizon samples on cutoff records.

Paired comparisons now use the same final-score check as retained campaign
validation. Unit tests reject missing scores, invalid sequence lengths and
types, non-finite values and a non-null cutoff reason, with the comparison
side, model seed and game seed in the error. All 50 focused notebook analysis
and comparison tests passed.

Fresh load-only kernels reproduced all seven saved-pilot analysis outputs
and the full-precision bootstrap results, and verified the partial and
absent pilot cases again. The 09c report metrics and the 15, 18 and 21
reports matched the retained evidence; all four audit replays matched
exactly. The current validator also verified all six bound Increment 21
selections from retained validation games.

`./server-side-checks.sh` passed: 235 core, 579 agent and 326 API tests,
with 11 DynamoDB integration skips, plus inspection smokes and lint.
