# Objective-control weight experiment verification

See the [Increment 04 specification](../04-objective-control-weight-experiment.md)
and the [notebook](../../../battle_agent_rl/notebooks/objective-control-weight-comparison.ipynb).

## Default configuration inspection

A fresh load-only kernel resolved 12 run IDs, eight candidate steps per run
(`2048` through `16384`, every `2048` orders), and 14 contrasts. It scheduled
2,304 validation games, 1,536 fixed-checkpoint held-out games and 768
validation-selected held-out games. The resolved configs use the archived
Increment 18 Crossroads pin and training controls, with security weight zero.
The dry inspection did not create an experiment directory or launch a stage.

Training pools start at `700000`, `720000` and `740000` and each contain
16,385 ordered seeds. Validation reuses `330000`–`330023`. The fresh held-out
range `760000`–`760063` was checked against the declared training, validation
and held-out splits in the retained 09c campaign, the 15, 18 and 21 archives,
the saved half-budget pilot, and checked-in campaign configurations and
evidence JSON. The scan checked 64 records per split (including repeated
declarations); none intersected the new held-out set. The repository's PPO
specifications and workflow notes were also searched for prior tuning uses.
This check covers the retained and documented experiments.

## Original bounded notebook smoke configuration

Use a separate artifact root and change only the notebook's configuration
cell. The current notebook uses the pilot default with
`BATTLE_HEXES_NOTEBOOK_MODE` unset rather than the historical `MODE` shown
below. The verification used Python 3.12.16, Torch `2.5.1+cpu`, NumPy `2.5.4`,
Gymnasium `1.2.3`, and Stable-Baselines3/SB3-Contrib `2.8.0` with the
notebook dependencies. The game-playing pass used a disposable clean Git
checkout of the implementation snapshot.

```python
EXPERIMENT_ID = "objective-control-smoke"
ARMS = {"base": 0.0, "light": 0.25, "strong": 0.9}
REFERENCE_ARM = "base"
EXTRA_ARM_CONTRASTS = {("strong", "light"): (128,)}
MODEL_SEEDS = (41, 42)
TRAINING_POOLS = {41: range(810000, 810129), 42: range(811000, 811129)}
VALIDATION_SEEDS = (812000,)
HELD_OUT_SEEDS = (813000, 813001)
TRAINING = {
    "total_timesteps": 128, "n_steps": 64, "batch_size": 32,
    "checkpoint_interval": 1, "objective_security_weight": 0.0,
}
FIXED_STEPS = (64, 128)
TRAINING_WINDOW = 1
MODE = "run-or-load"
```

The fresh run trained six policies for 128 accepted orders each, completed
12 validation games and verified all six freezes before either held-out
stage. It then completed 24 fixed and 12 selected held-out games. The fixed
rows for each winning checkpoint matched its selected-policy rows exactly.
The notebook rendered three figures and reported eight paired contrasts,
including the explicitly configured contrast at step 128.

A second fresh run-or-load kernel reused the evidence. A fresh load-only
kernel running from a different source revision also reproduced the tables,
plot data and paired estimates. Both passes disabled invocations and runtime
probes and left file hashes and modification times unchanged.

In a scratch copy of the smoke evidence, an absent fixed stage was pending,
a dirty checkout could not resume it, and an incomplete fixed-stage
directory was rejected. The attempted resume did not change any records.

Local JupyterLab and SageMaker Studio JupyterLab use the same notebook and
documented kernel setup. Verification used local Jupyter kernels; a hosted
Studio instance was not part of the smoke.

## Regression checks

- The original pilot ran load-only from its actual saved evidence: nine
  training runs, nine verified freezes and 576 held-out games, with
  campaign invocations disabled. It regenerated its figures; all 154 checked
  pilot and archive files retained their content and modification times.
- The existing CLI replayed all 36 audit games from the retained 09c bundle
  exactly, using the serving artifact in a scratch copy.
- Unit tests cover default and changed designs, cross-stage openings,
  freeze ordering, contrast grouping and missing pairs, and source/runtime
  enforcement on launch, resume and saved evidence.
- `./server-side-checks.sh` passed (235 core, 662 agent and 326 API tests;
  11 DynamoDB integration skips), including inspection and lint checks. The
  final focused run passed all 27 weight-comparison tests.

## Pilot workflow and informational provenance

- The notebook uses the original pilot's `BATTLE_HEXES_NOTEBOOK_MODE`
  setting rather than a widget. An unset value runs missing work; setting
  `load-only` opens existing results without invoking the campaign.
- With the mode unset, a fresh unattended kernel ran six campaigns from a
  modified checkout using the bounded configuration above. It completed
  12 validation, 24 fixed held-out and 12 selected held-out games and
  rendered the analysis. A second default Run All reused the evidence with
  campaign invocations disabled.
- A scratch copy with one held-out stage absent resumed under a different
  core revision and Python environment. A fresh load-only kernel flagged
  both differences and regenerated the results without launching commands.
  The saved protocol and all previously completed records were unchanged.
- Fresh load-only kernels reopened both version 1 and version 2 notebook
  evidence, regenerated the comparisons and displayed each stage's
  provenance without changing the original plan records. The original pilot
  reopened nine runs and 576 games without campaign commands.
- The retained 09c bundle replayed all 36 audit games exactly. The focused
  notebook comparison and weight-experiment unit checks passed (50 tests).
  `./server-side-checks.sh` passed: 235 core, 656 agent and 326 API tests,
  with 11 DynamoDB integration skips.
