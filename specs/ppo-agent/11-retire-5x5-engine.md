# 11 — Retire the 5×5 PPO engine

## Decision and scope

Remove the fixed 5×5, one-unit-per-side PPO engine delivered in increments
01–05. Do not move it into a legacy package, keep compatibility aliases, or
translate old checkpoints into a new policy contract. Crossroads training
and held-out evaluation ([09](09-crossroads-training-setup.md)) and frozen
core-play parity ([10](10-frozen-policy-crossroads-inference-parity.md)) are
the prerequisites. Keep the existing 9×9 inspection and playable paths
working; changing opponent selection is increment 12, not this change.

This is a deletion and dependency cleanup, not a training or serving redesign.
Do not change core rules, API/UI behavior, supported checkpoint formats,
dependency pins, the bundled 9×9 artifacts, or the selected Crossroads artifact
and its binding. Do not retrain or reselect either serving policy.

## Implementation requirements

1. Remove the fixed scenario builder, training environment and Gym adapter,
   rollout and trained inspection, training/evaluation/checkpoint-selection
   pipeline, and frozen `PPOPlayer` and local game runner. Remove their package
   exports, the `battle_agent_rl.ppo.train`, `.evaluate`, and `.local_game`
   entry points and both root wrappers (`inspect-ppo-rollout.sh` and
   `train-and-inspect-ppo.sh`). Trace remaining imports, CLI references,
   packaging and test/CI entry points before deleting modules.
2. Separate shared utilities from fixed-contract code before removing that
   code. In particular, `ppo/artifacts.py` imports the fixed Gym adapter but
   also supplies digest, version and JSON helpers used by scenario artifacts,
   Crossroads and 9×9. Keep the live helpers and their behavior without any
   dependency on the 5×5 environment or manifest loader. Retain other
   shared utilities with live callers (for example, `SnapshotPPO` for 9×9).
   Avoid introducing another engine or duplicating utilities.
3. Delete legacy-only tests and fixtures. Where a maintained contract lacks
   equivalent coverage, move useful assertions (legal masks including hold,
   seeded behavior, cutoff versus core completion, and policy compatibility)
   to a supported path. Check mixed test files too: keep wrong-contract
   rejection coverage without importing the retired implementation or
   generating a legacy checkpoint at test time.
4. Update active instructions in `battle_agent_rl/README.md` and `PPO.md`
   to point to the supported scenario/campaign workflows. Update
   `PPO-EXPLAINER.md` where the current architecture or status changes.
   Preserve the numbered foundation specs and results as historical records;
   point historical replay to the final pre-removal revision (record its full
   SHA on delivery) rather than offering replay from the current tree.
   No separate legacy archive or checkpoint export is needed.

## Acceptance and evidence

- Record the removed paths/entry points and the pre-removal SHA. Audit
  remaining 5×5 references: historical documentation and compatibility
  rejection data may remain; no maintained import, script, CI job, artifact
  loader or player calls the fixed engine. Stale active examples are removed.
- Run `./server-side-checks.sh` in the project's Python 3.12 test environment.
  Exercise existing 9×9 inspector, artifact loading and API game coverage;
  the advertised 9×9 opponent and its create/play/resume behavior are unchanged.
- In a fresh scratch run directory, exercise the Crossroads campaign's
  `train → validate → held-out` flow using a bounded smoke configuration.
  Separately run the [09c retained audit replay](evidence/09c-crossroads-benchmark.md)
  and [10 frozen parity and save/resume checks](evidence/10-crossroads-inference-parity.md)
  with the recorded runtime and unchanged selected artifact. Confirm parity
  for observations, masks, orders, resolved events, scores and core endings,
  and that the policy weights remain unchanged. A smoke campaign validates
  the workflow, not strength or full official benchmark retraining.
- Record commands, runtime and results, then mark 11 complete in the playable
  schedule and update PPO status. Specification publication alone is not
  completion.

## Open Questions

No questions.
