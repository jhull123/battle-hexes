# Notebook infrastructure verification

[Increment 01 specification](../01-extract-notebook-infrastructure.md) ·
[Objective-control pilot notebook](../../../battle_agent_rl/notebooks/18-objective-control-reward-shaping.ipynb)

## Saved pilot regression

Executed the notebook from `f295342` and the refactored notebook in separate
fresh Jupyter kernels using Section 14's load-only setup: x86_64 Python
3.12.16, Torch `2.5.1+cpu`, NumPy `2.5.4`, Gymnasium `1.2.3`, and
Stable-Baselines3 and SB3-Contrib `2.8.0`. Both kernels read the actual
`~/.local/share/battle-hexes/notebook-runs/half-budget-4096/` pilot and the
retained Increment 18 archive. The check failed on any campaign invocation,
training or game play, and compared file digests and modification times before
and after.

Both notebooks loaded nine training runs, nine frozen selections, 432
validation games and 576 held-out games. All seven analysis cells produced
identical tables, figures and summaries. The paired intervals also matched
exactly at full precision. The pilot and official archive were unchanged.

| Control weight | Pilot wins | Mean final objective margin | Pilot minus benchmark win rate (95% paired interval, percentage points) |
| --- | ---: | ---: | --- |
| 0 | 1 / 192 | −2.302 | −5.21 [−8.33, −2.60] |
| 0.5 | 3 / 192 | −2.375 | −2.08 [−5.21, +1.04] |
| 1.0 | 4 / 192 | −1.719 | −5.21 [−8.85, −2.08] |

With an absent pilot root, a fresh load-only kernel displayed the archived
benchmark, reported zero pilot games, and left the pilot root absent.

## Bounded run-or-load checks

[`test_notebook_runs.py`](../../../battle_agent_rl/tests/experiments/ppo/test_notebook_runs.py)
drives the campaign CLI with two Crossroads runs at model seed 23, including
one with security weight `0.5`. Each run has 32 accepted training orders, two
checkpoint candidates, one validation seed, and two separate held-out seeds.
All 20 tests passed. Reopening the completed runs in both modes reused
the saved evidence without a campaign invocation or write. The orphaned
`held-out/` case failed before starting any campaign or writing evidence;
a genuinely absent validation stage ran in pilot mode. The tests also
covered legacy reward formats, version-2 security evidence, malformed
and mixed records, invalid checkpoint and ranking evidence, and duplicate
or missing held-out games.

Candidate preflight loads every candidate through `CampaignRun.load_checkpoint`,
verifying its archive, manifest, training metadata, and independently computed
policy digest before any stage invocation. A test corrupts a candidate's
`policy_sha256` while leaving its manifest and archive intact; preflight rejects
it, and pilot mode performs no campaign invocation or write. Four additional
negative cases independently alter a held-out row's `artifact`, `step`,
`model_seed`, or `policy_id`. Each is rejected against the frozen checkpoint
and campaign configuration before any invocation or evidence write.

After these changes, the notebook was rerun in a fresh load-only kernel with
`PYTHONPATH` unset. It loaded all 576 held-out games, and SHA-256 checks
confirmed the pilot and official archive were unchanged.

## Existing replay contracts

Used the recorded commits and dependency inventory for the
[Increment 18](../../ppo-agent/evidence/18-crossroads-objective-control-evaluation.md#verification-and-reproduction)
and [Increment 21](../../ppo-agent/evidence/21-crossroads-objective-security-evaluation.md#verification-and-reproduction)
replay commands, with copies of the retained bundles. All 33 Increment 18 and
24 Increment 21 audit games replayed exactly, and both reports regenerated
byte-for-byte. On the current checkout, the shared readers also verified all
six bound Increment 21 validation selections and regenerated its report from
the retained records.

`./server-side-checks.sh` passed: 235 core, 523 agent, and 326 API tests,
with 11 DynamoDB integration skips, plus inspection smokes and lint.
