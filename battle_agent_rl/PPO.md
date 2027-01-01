# Battle Hexes PPO Agent

For a plain-language walkthrough of the environment, model inputs, action space,
and masks, see [PPO-EXPLAINER.md](PPO-EXPLAINER.md). Keep that explainer and its
examples accurate in the same change when relevant game rules, PPO contracts,
architecture, or implementation status change; distinguish the delivered
Crossroads contract from release verification and later strength work.

## Status

[Schedule 2](../specs/ppo-agent/playable-player-schedule.md) is complete.
Increment 11 retired the fixed 5×5 engine. Increment 12 removed the
experimental 9×9 prototype and made the evaluated Crossroads Wehrmacht
opponent selectable in the API and web client. Core remains authoritative
for rules and results.
Training uses SB3-Contrib `MaskablePPO` against a live scripted opponent with
an [optional epsilon curriculum](#opponent-curriculum-increment-14-complete).
Browser games use the frozen checkpoint from the
[Crossroads benchmark](#crossroads-benchmark-increment-09-complete).

## Data-driven environment (increment 08 complete)

**08 is complete.** AC-001–AC-006 and the bounded policy-integration smoke are
verified. Delivered under `battle_agent_rl.ppo`:

- `scenario_task.ScenarioTask(scenario_data, learner_seat)`, or
  `ScenarioTask.load(scenario_id, learner_seat=..., scenario_dir=...)`: accepts
  core-loaded data or loads JSON through core, with no Python registration,
  scenario-specific module or default learner seat. Derives roster ownership/
  order, dimensions, objectives, reinforcement groups, horizon and bounds through core.
  The shared implementation fixes the scenario-independent interface version.
- `ScenarioTask.create_game(rng)` and `bind_game(game, learner=None)`:
  raw creation and structural/model-interface binding, without an exact-gameplay
  lock or reference-game comparison. `decision_binding` owns permanent rosters,
  all reinforcement groups and explicit learner/opponent/scoring-player roles.
  Core player order is untouched.
- `decision_contract`: task-supplied dimensions/bounds and exact space
  construction. `decision_observation`: fresh, unnormalized public-state arrays
  including stacks, readiness, terrain/roads, objectives, existing scores and
  true horizon. Dimensions, roster counts and group counts follow scenario data.
  `task.observation_space()` and `task.action_space()` use the shared builder.
- `decision_actions`: pending-ID masks and validated action-to-core-plan
  conversion, still read-only. Core provides path validation.

08b adds `scenario_environment.ScenarioEnvironment(task, cycle_limit=None,
opponent_policy="random")`, with structural `reset(seed)` / `step(action)`
transitions and `action_masks()`. It initializes core scores, plays the opening
opponent turn when the learner is second, resolves each order live, consumes its
pending ID, and automatically closes empty turns. The shared
`battle_hexes_core.game.live_turn` module runs the order/phase workflow;
scenario execution opts into ordinary core scoring,
including after combat and before final evaluation. Core owns arrival, fire,
retreat, combat, scoring and completion. Rewards are learner-relative `+1/-1/0`
only at core completion. External caps stop after the second core seat's turn,
retain any normal wrap/arrivals and the true horizon, and are not core draws.

The boundary is **scenario data plus runtime learner selection; shared decision
machinery**. A scenario editor can add a differently named JSON file without
changing Python, within the structural limits below. This is not a universal
scenario interface, policy generalization or multi-scenario training.

For an already core-advanced **Wehrmacht movement** decision:

```python
from battle_agent_rl.ppo.scenario_task import ScenarioTask
from battle_agent_rl.ppo.decision_actions import (
    action_mask, action_plan, pending_at_movement_start,
)
from battle_agent_rl.ppo.decision_observation import observation

task = ScenarioTask.load("d_day_crossroads", learner_seat=1)
# Or: ScenarioTask(already_loaded_scenario_data, learner_seat=1).
binding = task.bind_game(game)
pending = set(pending_at_movement_start(binding))  # Once at movement start.
inputs = observation(binding, pending)
mask = action_mask(binding, pending)
slot, plan = action_plan(binding, pending, action)  # Read-only conversion.
```

The caller owns order consumption: remove the selected unit ID after its core
resolution, even for hold, retreat or elimination; do not regenerate pending
from movement points. Dead IDs are filtered from inputs/masks. `active=False`
clears pending inputs/masks for an external ending without falsifying horizon.
`task.create_game(rng)` creates **raw core state** (Airborne-first for Crossroads),
not an environment reset: it does not score or play the opening turn. Encoding
only reads already-computed scores and never deploys, scores or evaluates rules.
Space declarations load Gymnasium lazily; state inspection needs no trainer.
Objective-control bits describe occupation by **core's configured scoring
player**, not necessarily the opponent. Crossroads configures Airborne as that
player. Complete scenario rosters are sorted by unit ID within each side,
learner-first, including undeployed reserves; arrivals/casualties never shift
slots. Current Crossroads retains all thirteen original fields/spaces, slot order
and 1,620 action indices. The interface label remains
`battle-hexes-unit-destination-live-v2`: configuration is scenario-derived, not
fixed to eight turns. Variations may change spaces and slot/action mappings;
this does not authorize policy reuse. The old Crossroads forwarding modules and
`scenario_binding` have been removed; callers use the cohesive task interface.
The served Crossroads checkpoint is separately evaluated and bound to the
exact scenario configuration.

Supported decision inputs need two nonempty complete rosters, unique IDs,
positive dimensions and a finite positive turn limit. Objective inputs require
core's unambiguous objective-control scoring role. Numeric fields must fit the
existing `int8`/`int32`/`float32` contract; core validates scenario relationships.
Slots/spaces stay fixed within a task/episode, not across different scenarios.

### Non-learning inspection (08b)

From the repository root:

```sh
source .venv312/bin/activate
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
python -m battle_agent_rl.ppo.scenario_inspection --scenario d_day_crossroads --learner-seat 1 --seed 0 --policy hold --opponent-policy hold --expect-ending completed
python -m battle_agent_rl.ppo.scenario_inspection --scenario d_day_crossroads --learner-seat 1 --seed 17 --policy random --expect-ending completed
python -m battle_agent_rl.ppo.scenario_inspection --scenario d_day_crossroads --learner-seat 1 --seed 0 --policy hold --opponent-policy hold --cycle-limit 2 --expect-ending cutoff
```

JSON-line traces show provenance/runtime versions, both RNG seeds, opening and
subsequent opponent actions, learner decisions/legal indices, live public inputs,
all intervening core events, scores and authoritative endings. Random learner
inspection uses a separate RNG (`--policy-seed`, defaulting to `--seed`); core
and opponent share the game RNG. Inspection audits each return without importing
Gymnasium or trainer libraries. `--scenario-dir` loads editor JSON through core;
the learner seat is always explicit. Matching seeds/data/runtime replay exactly.
The hold and seed-17 random examples both finish turn 8 with Wehrmacht winning
3–0; the two-cycle example cuts off with arrivals already deployed on turn 3,
core still active and `remaining_cycles=[6]`. These are plumbing, not skill results.

See the [input/mask audit](../specs/ppo-agent/evidence/08-state-action-audit.md)
and [08b execution evidence](../specs/ppo-agent/evidence/08-executable-environment.md).

### Policy integration and local human orders (08c)

`scenario_gym.MaskedScenarioEnv` exposes native `action_masks()` and Gym tuples
over the same environment, without duplicating rules. Core completion terminates;
an external cap truncates. A reset that ends before any learner decision fails
explicitly because Gym reset cannot signal termination; it never sends an empty
mask to a rollout collector. Structural inspection still supports such endings.

The `scenario_train` trainer requires an explicit `--scenario` plus
`--learner-seat`; `--scenario-dir` loads editor JSON without registration.
Standalone training uses `scripted-live` opponents with the usual seeded
opening variation. Set `--epsilon-start`, `--epsilon-end` and
`--epsilon-decay-steps` to configure linear decay by accepted PPO orders.
Their independent defaults are `0.0`, `0.0` and `1`, so omitting all flags
uses ordinary scripted movement throughout. Epsilon is chosen at reset and
stays fixed through the game. The checkpoint records the resolved curriculum
and the game seed, movement seed, accepted-order count and epsilon at each
actual reset.

The initial scenario baseline uses `MultiInputPolicy`, separate `pi`/`vf`
`[64,64]` networks, default Tanh and the standard flatten/concatenate extractor.

The `scenario_artifact` save/read/validate/load entry points accept
`task=task`. Scenario manifests record the interface, scenario identity/version,
complete configuration snapshot/digest, horizon, seat, core order, ordered slots,
exact spaces/bounds, reward, training configuration/seeds, versions and checkpoint
digest. `ScenarioPolicy(model, task)` checks the archive's own persisted interface
and exact spaces before prediction, rejects empty masks and rejects illegal output
rather than substituting hold. Scenario provenance is not an exact-gameplay gate;
this does not establish suitability or compatibility across different tasks.

From the repository root, with `.venv312` active and the `PYTHONPATH` above:

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
# Choose a fresh temporary run directory; never replace a committed model.
python -m battle_agent_rl.ppo.scenario_train --scenario d_day_crossroads --learner-seat 1 --seed 23 --total-timesteps 16 --n-steps 16 --batch-size 8 --cycle-limit 2 --run-dir /tmp/opencode/standalone-crossroads-smoke
python -m battle_agent_rl.ppo.scenario_human --run-dir /tmp/opencode/standalone-crossroads-smoke --scenario d_day_crossroads --learner-seat 1 --seed 1000
# Optional explicit validation substitute, not interactive human play:
python -m battle_agent_rl.ppo.scenario_human --run-dir /tmp/opencode/standalone-crossroads-smoke --scenario d_day_crossroads --learner-seat 1 --seed 1000 --scripted-human hold
```

The local driver waits for each explicit first-seat human order, using human-local
slot/destination indices shown in its prompt. EOF/interrupt aborts; there are no
automatic human holds. PPO only predicts after the handoff to its movement phase.
Both human and substitute orders use the environment's shared conversion and core
execution, including scoring, reinforcements and empty turns.

The historical 08c smoke collected 16 legal steps, changed weights in 20 optimizer
updates, and saved/reloaded only temporary artifacts. Seed-1000 scripted replay
completed turn 8 in 36 legal learner orders with unchanged weights; repeat runs
matched. This proves plumbing, **not strength**. Commands, configuration and
gate coverage: [08c evidence](../specs/ppo-agent/evidence/08-policy-integration.md).
The separately evaluated checkpoint is available for
[local Crossroads play](#local-crossroads-play-and-resume-increment-10-complete).

## Live scripted benchmark (09a complete)

The [non-learning inspector](#non-learning-inspection-08b) also accepts
`scripted-live` on either seat:

```sh
python -m battle_agent_rl.ppo.scenario_inspection --scenario d_day_crossroads --learner-seat 1 --seed 17 --policy scripted-live --opponent-policy scripted-live --expect-ending completed
```

`ScenarioEnvironment.reset(seed, learner_policy=..., opponent_policy=...)`
can choose controllers for one game without changing subsequent defaults.
Scripted seats are fresh core `ScriptedPlayer`s. Core supplies the starting
board, phase preparation and arrival callbacks. The controller chooses one
pending unit's destination from the resolved board; it never replays an
ordinary batch plan. The same mask and live-order validation apply.
An explicit integer game seed is required for scripted play. The opening
settings and realized assignments appear in the reset trace, and orders are
recorded as they execute. Seat-local opening streams do not consume game RNG.
See [09a evidence](../specs/ppo-agent/evidence/09a-live-benchmark-controllers.md).

## Stochastic scripted player (increment 13 complete)

Python callers can construct `ScriptedPlayer` with `epsilon` in `[0, 1]`
and a dedicated `movement_rng=Random(seed)` for reproducible movement. Each
eligible mobile unit's order follows the objective script unless selected
to sample uniformly from its legal destinations, including hold. Batch
planning uses projected occupancy; live orders use the board after the
previous order resolves. The opening sampler and core fire and combat rolls
use independent streams.

The browser title screen offers a separate epsilon slider for each Scripted
seat. `POST /games` accepts `scriptedEpsilons` keyed by zero-based seat (for
example `{"0": 0.25}`); omitted seats use `0`. The setting stays fixed for
the game. Saves keep each seat's epsilon and movement RNG state, and older
saves use zero. Manual and automatic rematches take the saved epsilon values
from the game response and start fresh movement streams. `scripted-live`
still defaults to zero. See
[increment 13 evidence](../specs/ppo-agent/evidence/13-stochastic-scripted-player.md)
for the seeded replay and historical compatibility checks.

## Opponent curriculum (increment 14 complete)

Both the standalone trainer and the campaign use a fresh `scripted-live`
opponent on every reset. Epsilon decays linearly with accepted learner orders
and stays fixed through each episode, including the opening turn. Epsilon
defaults to zero; seeded opening assignments still vary independently. Each
checkpoint records the resolved settings and actual resets, including an
automatic reset on the checkpoint's last order. Validation and held-out
evaluation use the configured openings and epsilon zero.

New campaigns require `opponent_schedule` version `2` with `scripted_opening`.
Omitted `epsilon_start`, `epsilon_end`, and `epsilon_decay_steps` resolve to
`0.0`, `0.0`, and `1`; equal endpoints keep epsilon fixed. See the
[Crossroads smoke config](../specs/ppo-agent/evidence/14-crossroads-curriculum-smoke.json)
for a decay example and the
[completion evidence](../specs/ppo-agent/evidence/14-crossroads-curriculum.md)
for repeat training, checkpoint reloads and the 09c audit replay. Use the
recorded revision to reproduce version 1 training. Existing version 1 plans
and manifests still support validation and frozen held-out replay.

## Reusable scenario campaign (09b complete)

The [09 campaign workflow](../specs/ppo-agent/09-crossroads-training-setup.md)
trains one CPU model, saves checkpoints after completed updates, and selects
using only validation games. `validate` copies the chosen artifact into
`selected/` and writes `freeze.json`; it refuses to run again in that directory.
`held-out` requires this freeze and can replay the audit without any unselected
ZIPs. The original scenario JSON and resolved plan are saved with the run.

New training runs and the bundled Crossroads serving checkpoint use the same
[`requirements-ppo.txt`](../requirements-ppo.txt) pins for Stable-Baselines3 and
SB3-Contrib. Version 2.8.0 fixes the masked-categorical `Simplex` error that can
interrupt training with large action spaces. The retained 09c benchmark uses
2.8.0 on x86_64. For exact replay, use the runtime and commands recorded in
the [09c evidence](../specs/ppo-agent/evidence/09c-crossroads-benchmark.md#reproduce-and-inspect).

From the repository root, with Python 3.12 available (x86_64 CPU example):

```sh
python3.12 -m venv .venv312
source .venv312/bin/activate
python -m pip install -r requirements.txt -r requirements-test.txt -r requirements-ppo-x86-serving.txt
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
```

Commands share the same config and a fresh, non-serving run directory:

```sh
config=specs/ppo-agent/evidence/14-crossroads-curriculum-smoke.json
run="$(mktemp -d /tmp/opencode/crossroads-curriculum.XXXXXX)/run"
python -m battle_agent_rl.experiments.ppo.cli train --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli validate --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "$run" --replay-audit
```

`plan.json` records the resolved settings and runtime, `training.json` records
the legal orders and reset log, and `validation/` records the candidate games
and ranking. Before games begin, the campaign checks the checkpoint reset
records against the training log. Under `held-out/`, `games.json` and
`report.json` contain score, ending and paired uncertainty data; `report.txt`
is the readable summary.
`audit.json` holds the first three held-out seed blocks for replay. The
`scenario_dir` in a config, if supplied, is relative to the config file.

The [09b river-map smoke](../specs/ppo-agent/evidence/09b-scenario-campaign.md)
first exercised these commands with a version 1 plan on an unregistered map.

## Crossroads benchmark (increment 09 complete)

The [official campaign](../specs/ppo-agent/evidence/09c-crossroads-benchmark.md)
trained Wehrmacht for 8,192 legal orders and selected the 2,048-order snapshot
using validation only. All 768 held-out games reached core completion with
zero external cutoffs; 36 audit games replayed exactly in a fresh process.
Against scripted Airborne, PPO scored −0.406 match points per game relative
to scripted Wehrmacht (paired 95% interval [−0.531, −0.281]): weakness supported.

The [campaign configuration and evidence](campaigns/ppo/09-crossroads) include
the reloadable checkpoint under `selected/`. The same artifact powers the
local frozen Crossroads player.

## Crossroads curriculum comparison (increment 15 complete)

The [predeclared experiment](../specs/ppo-agent/15-evaluate-stochastic-scripted-curriculum.md)
pairs three model seeds across two training schedules: decay from epsilon
`1` to `0` over 4,096 accepted orders, and fixed epsilon `0.25`. Each run
trains for 8,192 orders. Validation selects one checkpoint per run against
scripted Airborne at epsilon `0`; the held-out stage uses a separate game
seed range and adds the serving checkpoint and scripted Wehrmacht.

The [held-out result](../specs/ppo-agent/evidence/15-crossroads-curriculum-evaluation.md)
was **inconclusive**: decay gained 0.021 match points per game over fixed
epsilon (paired 95% interval [−0.0208, +0.0625]). Both training arms trailed
scripted Wehrmacht. All 512 held-out games completed and all 24 retained
audit games replayed exactly.

From the repository root, use the
[pinned x86 CPU environment](#reusable-scenario-campaign-09b-complete):

```sh
scratch="$(mktemp -d "${TMPDIR:-/tmp}/crossroads-15.XXXXXX")" || exit 1
run="$scratch/run"
comparison() {
    python -m battle_agent_rl.experiments.ppo.curriculum_comparison \
        "$@" --run-dir "$run"
}
comparison train
comparison validate
comparison held-out
comparison held-out --replay-audit
comparison report
```

The experiment plan binds the six training plans. The experiment freeze
binds all six selections before held-out play. `held-out/report.txt` shows
the paired outcomes, margins, objective control by cycle and training
outcomes by realized epsilon. `report` regenerates the summary from the
retained game and training records. The serving bundle remains the 09c
checkpoint.

## Objective-control reward shaping (increment 16 complete)

Python callers can opt in at the Gym boundary with
`MaskedScenarioEnv(task, objective_control_gamma=gamma)`, using the same
`gamma` as `MaskablePPO`. The unit-scale shaping term is
`gamma * next_potential - previous_potential`, added to the base reward.
Potential is the normalized learner-relative objective margin on the live
board. It starts at the first learner decision, goes to zero at core
completion, and uses the actual final board at an external cutoff, including
any arrivals. SB3 bootstraps from that cutoff observation.

Omitting the option or passing `None` keeps terminal-only rewards.
See the [completion evidence](../specs/ppo-agent/evidence/16-objective-control-reward-shaping.md)
for seeded reward parity and the cutoff bootstrap test.

## Configure and inspect shaped training (increment 17 complete)

Set `--objective-control-weight` on `scenario_train` or set the top-level
`"objective_control_weight"` in campaign JSON. Both accept finite weights
in `[0, 1]` and default to `0` (terminal-only). Weight `1` recovers the
original unit-scale shaping term. Both commands use PPO's discount of `0.99`.

From the repository root, use the
[pinned CPU environment and exports](#reusable-scenario-campaign-09b-complete):

```sh
scratch="$(mktemp -d "${TMPDIR:-/tmp}/ppo-shaped.XXXXXX")" || exit 1
run="$scratch/run"
python -m battle_agent_rl.ppo.scenario_train --scenario d_day_crossroads --learner-seat 1 --seed 23 --objective-control-weight 0.5 --run-dir "$run"
python -m battle_agent_rl.ppo.scenario_inspection --scenario d_day_crossroads --learner-seat 1 --seed 17 --policy hold --opponent-policy hold --cycle-limit 2 --objective-control-weight 0.5
```

Both trainers write `training.json` with `training_reward` and one
`reward_steps` row per accepted order. The row separates base and shaping
rewards and gives the raw Gym total before any vector cast or SB3 cutoff
bootstrap. Explicitly passing the inspector flag, even at `0`, shows those
same components without training.

New campaign plans declare their format and reward settings; checkpoint
manifests store the settings under `training.reward`. Validation checks every
candidate's loaded discount before playing. Historical unversioned plans and
the frozen serving checkpoint remain usable. See the
[verification and campaign commands](../specs/ppo-agent/evidence/17-configure-and-inspect-shaped-training.md).
Increment 18 owns the strength comparison.

## Evaluate objective-control shaping (increment 18)

The [predeclared comparison](../specs/ppo-agent/18-evaluate-objective-control-reward-shaping.md)
uses three matched model seeds at weights `0`, `0.5` and `1.0` against the
same fixed training opponent. The primary outcome is the paired difference
in held-out match points between `0.5` and `0`. Increment 18 is complete:
the [official result](../specs/ppo-agent/evidence/18-crossroads-objective-control-evaluation.md)
was **inconclusive** (−0.0208 match points per game, paired 95% interval
[−0.0573, +0.0156]). Both shaping weights improved final margin
descriptively, but neither established better match outcomes. All 704
held-out games completed and 33 audit games replayed exactly.

From the repository root, use a clean checkout and the
[pinned x86 CPU environment](#reusable-scenario-campaign-09b-complete).
Keep the run directory outside the checkout, and use the same commit and
runtime through replay:

```sh
scratch="$(mktemp -d "${TMPDIR:-/tmp}/crossroads-18.XXXXXX")" || exit 1
run="$scratch/run"
comparison() {
    python -m battle_agent_rl.experiments.ppo.shaping_comparison \
        "$@" --run-dir "$run"
}
comparison train
comparison validate
comparison held-out
comparison held-out --replay-audit
comparison report
```

`train` binds the source and runtime in `plan.json`. Validation freezes
one checkpoint per run before held-out play. The reports in `held-out/`
include the paired result and objective control at cycle starts and at
game endings. Cycle-start averages include only games that reached that
cycle; the reports show how many games contribute to each average.

### Objective-control pilot notebook

The [pilot notebook](notebooks/18-objective-control-reward-shaping.ipynb)
uses the same campaign CLI to train, select and evaluate a separate
half-budget experiment. Change the experiment settings and output directory
in Section 4. Run All defaults to the nine-run pilot and reuses validated
records; incomplete or orphaned records stop execution before their missing
prerequisites are created. Keep outputs outside the checkout.

To regenerate the saved analysis, use the pinned x86_64 PPO CPU environment
with the notebook requirements and select its Python kernel. Follow Section 14
of the notebook to start Jupyter in `load-only` mode. That mode verifies saved
checkpoint artifacts and evidence without invoking campaign stages or playing
games. See the [notebook infrastructure verification](../specs/ppo-notebooks/evidence/01-notebook-infrastructure.md).

Sections 6–11 use shared, read-only training, validation, held-out and
paired-comparison helpers. In load-only mode a partly complete pilot still
shows diagnostics for saved stages and explains why comparisons with missing
results are omitted. See the
[analysis regression](../specs/ppo-notebooks/evidence/02-reusable-experiment-analysis.md)
for the full and partial pilot checks.

### Fixed-checkpoint evaluation (PPO notebooks increment 03)

Use the same campaign config and run directory as training. For a run with
snapshots at 8,192 and 16,384 accepted orders:

```sh
python -m battle_agent_rl.experiments.ppo.cli fixed-checkpoints \
  --config "$config" --run-dir "$run" --step 8192 --step 16384
```

Each requested snapshot plays the campaign's held-out seeds against live
scripted play at epsilon zero. Results are written once to `fixed-checkpoints/`.
The command reads the original candidate archives; the validation winner and
its held-out results are separate. If an experiment uses both kinds of
evaluation, record the requested steps and freeze the validation selections
before either held-out evaluation.

Call `read_fixed_checkpoints(run, steps=[8192, 16384])` from
`battle_agent_rl.experiments.ppo.fixed_checkpoints` with an opened `CampaignRun`
to verify and load saved evaluation metadata, game rows and summaries without
playing any games. The reader checks runtime provenance, first-seat opening
events when the scripted opponent opens, and agreement between the recorded
core winner and the evaluated player's outcome. It returns `None` when the
whole stage is absent and rejects incomplete or mismatched evidence. See the
[fixed-checkpoint verification](../specs/ppo-notebooks/evidence/03-fixed-checkpoint-evaluation.md).

### Objective-control weight comparison notebook

Open [the weight-comparison notebook](notebooks/objective-control-weight-comparison.ipynb)
in local JupyterLab or SageMaker Studio. Its default design trains weights
`0`, `0.5`, `0.75` and `1.0` with three matched model seeds. It compares
checkpoints at 8,192 and 16,384 accepted orders on fresh shared held-out
seeds; the validation-selected results are reported separately.

The configuration cell controls the experiment and its contrasts. Like the
pilot, **Run All** runs missing stages and reuses verified results, including
when the notebook runs unattended. Set `BATTLE_HEXES_NOTEBOOK_MODE=load-only`
to inspect the design or saved results without playing games. All validation
winners freeze before either held-out evaluation. `experiment.json` records
the resolved configuration; keep it with `configs/` and `runs/` outside the
checkout. The notebook shows source and runtime changes from saved campaign
records so you can account for them when interpreting comparisons. See the
[bounded verification](../specs/ppo-notebooks/evidence/04-objective-control-weight-experiment.md)
for what was tested; the full research experiment has not been run.

## Objective-security evaluation (increment 19 complete)

The shared, read-only game metric lives in `battle_hexes_core.analysis`.
Call `evaluate_objective_security(game, perspective, available_unit_ids)`
with a core `Game`, one of its `Player` objects, and the IDs still allowed
to move for the current seat. It reports live credit and a tactical security
score from `0` to `1` per objective, plus the arithmetic mean of the independent
scores. It projects movement, support, threats and reinforcements through the
scenario horizon. These scores are not win probabilities.

PPO callers keep using
`battle_agent_rl.ppo.objective_security.evaluate_objective_security(binding,
pending_ids)`, which delegates to core and preserves the binding's objective
order. Pass the current seat's unspent order IDs, including at a cutoff
where core has already advanced to the next seat. Only a core ending
switches the metric to final credit. See the
[Crossroads position checks and benchmark](../specs/ppo-agent/evidence/19-crossroads-objective-security.md)
and the opt-in training setting below.

## Objective-security reward shaping (increment 20 complete)

Set `--objective-security-weight` on `scenario_train` or `scenario_inspection`,
or `"objective_security_weight"` in campaign JSON. It defaults to `0` and accepts
finite values in `[0, 1]`, independently of the objective-control weight.
Python callers can set `TrainingReward(objective_security_weight=...)` and
pass it as `training_reward` to `MaskedScenarioEnv`.

The security potential is the learner's mean objective security. Each accepted
order adds the weighted discounted change in security, alongside any control
shaping. Both use PPO's discount and zero successor potential at core
completion. A cutoff uses the actual post-arrival board and the current seat's
fresh orders. SB3 bootstraps separately from that cutoff observation.

New logs show both weighted components, both pairs of potentials and the raw
Gym reward. Campaign validation checks every candidate in the run before its
first game. New campaign plans use format 2; readers still validate format 1
and unversioned evidence. See the
[completion evidence](../specs/ppo-agent/evidence/20-crossroads-objective-security-shaping.md)
for zero-security parity, exact historical replays, and reproducible CPU
training. Increment 21 owns the strength comparison.

## Evaluate objective-security shaping (increment 21)

The [predeclared comparison](../specs/ppo-agent/21-evaluate-objective-security-reward-shaping.md)
trains three matched seeds with security weights `0` and `0.5` and control
weight `0` in both arms. Before validation, it checks every candidate across
both arms. Before held-out play or replay, it recomputes each selection from
the retained validation games, without needing unselected checkpoint archives.
The held-out verdict uses paired match points against fully scripted Airborne.
Objective margin, control by cycle, and the paired movement review are
descriptive.

The [official comparison](../specs/ppo-agent/evidence/21-crossroads-objective-security-evaluation.md)
is complete: security shaping gained **0.09375 match points per game**
(paired 95% interval `[+0.05729, +0.13021]`). The shaped arm won 19 of
192 games versus 1 of 192 for terminal-only, but still trailed scripted
Wehrmacht. All 512 held-out games completed and all 24 audit games replayed
exactly.

To run the protocol, use the
[pinned x86 CPU environment](#reusable-scenario-campaign-09b-complete) from
a clean checkout. Keep the same commit and runtime through replay:

```sh
(
    set -eu
    scratch="$(mktemp -d "${TMPDIR:-/tmp}/crossroads-21.XXXXXX")" || exit 1
    run="$scratch/run"
    comparison() {
        python -m battle_agent_rl.experiments.ppo.security_comparison \
            "$@" --run-dir "$run"
    }
    comparison train
    comparison validate
    comparison held-out
    comparison held-out --replay-audit
    comparison report
)
```

The per-run freezes bind the complete validation matrices and rankings.
`held-out/tactical-review.json` records the opening movement phase and the
first response to Airborne occupation for each policy in the nine audited
pairs, including holds and absent phases.

## Local Crossroads play and resume (increment 10 complete)

Airborne (Player 1) takes explicit console orders. The frozen 2,048-order
checkpoint plays Wehrmacht (Player 2) directly in a core game. One input
chooses one pending unit and destination. The prompt lists the current unit
slots, positions, and legal indices. Invalid input can be retried; EOF or
Ctrl+C stops play. The trace records orders, fire, combat, reinforcements,
scores and the core result. A full game has the scenario's eight-turn limit.

From the repository root, activate the Python 3.12 environment with the
[recorded x86 CPU dependencies](#reusable-scenario-campaign-09b-complete):

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src:$PWD/battle_hexes_api/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
python -m battle_hexes_api.crossroads_local --seed 190000 --save /tmp/crossroads.json
python -m battle_hexes_api.crossroads_local --resume /tmp/crossroads.json
python -m battle_hexes_api.crossroads_parity
```

`--save` writes a version-1 snapshot after each resolved order or empty phase.
`--resume` updates that file unless given a different `--save` path. The saved
pending orders and RNG belong to the same resolved board; a spent hold stays
spent even if movement points did not change. Reload validates the bound
checkpoint and exact evaluated scenario. It restores the core game without
advancing it and loads the policy when Wehrmacht next needs a prediction.

The parity command independently runs the evaluator and ordinary game
on three seeds for each of random, hold and `scripted-live` Airborne. All nine
pairs matched their inputs, orders, events and endings, and reproduced the
retained 09 audit fields. Use `--trace PATH` to write the full trace, including
the actual observation arrays and masks. See the
[increment 10 evidence](../specs/ppo-agent/evidence/10-crossroads-inference-parity.md)
for the replay and save/resume checks.

## Browser Crossroads play (increment 12)

Start the [API with the pinned serving dependencies](../battle_hexes_api/README.md#serve-crossroads-ppo)
and run `npm run build && npm run serve` in `battle-hexes-web`. In the title
screen, select **Crossroads on D-Day → Trained Crossroads PPO** for Player 2.
Choose any existing Player 1 type. Airborne moves first. When playing Human,
select a unit and click an adjacent hex to
resolve that step immediately. Keep clicking adjacent hexes as long as the
unit can move. Only PPO has one order per unit. Use
**End Movement** to leave the other units in place, then finish combat when
required and end your turn. Wehrmacht resolves its orders and hands back
control. With an automated Airborne player, both sides play through their
turns automatically, including after reload. The game ends through core by
turn eight.

With the API and backend-connected web build running, verify the adjacent
movement controls from `battle-hexes-web` with:

```sh
BATTLE_HEXES_E2E_LIVE_URL=http://127.0.0.1:4173 npm run test:e2e -- crossroads-movement.test.js crossroads-scripted.test.js
```

Both local serving and the ARM64 deployment image use the same committed
[`freeze.json` and `selected/` bundle](campaigns/ppo/09-crossroads). The API
validates the exact scenario, manifest, archive and loaded weights. Each
save keeps that archive digest, PPO's pending orders, Airborne's remaining
movement points, and the shared game RNG. Resume from the game URL; an
unavailable game-bound checkpoint requires a new game. Use DynamoDB to
preserve saves across API restarts.

See the [ARM64 image smoke and parity commands](../battle_hexes_api/README.md#arm64-deployment-image)
for the runtime checks. The [09 held-out results](../specs/ppo-agent/evidence/09c-crossroads-benchmark.md)
measure weakness against a scripted baseline; browser play does not change
that strength result.

## Historical 5×5 foundation

The [foundation schedule](../specs/ppo-agent/implementation-schedule.md)
retains the specifications and results. For historical replay, use the final
pre-removal revision `4c083b368510f023f83dc56fa6f2e5201373ab58` and its
[workflow instructions](https://github.com/jhull123/battle-hexes/blob/4c083b368510f023f83dc56fa6f2e5201373ab58/battle_agent_rl/PPO.md#run-locally).

## Direction

Keep training and inference on the same observation/action contract, with
scenario data and runtime learner selection in shared decision machinery;
core remains responsible for rules and victory. A generalized implementation
does not establish a policy's ability to play other scenarios. Strength work
is planned in [Schedule 3](../specs/ppo-agent/crossroads-strength-schedule.md).
