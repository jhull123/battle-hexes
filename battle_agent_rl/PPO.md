# Battle Hexes PPO Agent

For a plain-language walkthrough of the environment, model inputs, action space,
and masks, see [PPO-EXPLAINER.md](PPO-EXPLAINER.md). Keep that explainer and its
examples accurate in the same change when relevant game rules, PPO contracts,
architecture, or implementation status change; distinguish the delivered
Crossroads contract from later campaign/playable work and the existing 9×9 slice.

## Status

The 5×5 one-unit foundation (increments 01–05), 9×9 multi-unit prototype
(06), and experimental, 10-turn 9×9 PPO opponent (07) are complete. Increment
07 has trained checkpoints and a one-order-at-a-time API/web path; its deployed
browser acceptance run covered durable saved-state resume, visible fire and
combat retreat, and a displayed core-completed result. See the
[acceptance evidence](../specs/ppo-agent/evidence/07-dev-browser-acceptance-2026-10-24.md).
The [active schedule](../specs/ppo-agent/playable-player-schedule.md)
continues toward a Crossroads opponent; these 9×9 weights do not transfer to it.
Core remains authoritative for rules and results. Training uses SB3-Contrib
`MaskablePPO`. The [Crossroads benchmark](#crossroads-benchmark-increment-09-complete)
and [local frozen-player parity](#local-crossroads-play-and-resume-increment-10-complete)
are complete. Selectable Crossroads play remains increment 12.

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
  conversion, still read-only. Core path validation remains shared with 06/07;
  their existing fixed contracts, behavior and committed artifacts are unchanged.

08b adds `scenario_environment.ScenarioEnvironment(task, cycle_limit=None,
opponent_policy="random")`, with structural `reset(seed)` / `step(action)`
transitions and `action_masks()`. It initializes core scores, plays the opening
opponent turn when the learner is second, resolves each order live, consumes its
pending ID, and automatically closes empty turns. `live_turn` extracts 07's
order/phase workflow; scenario execution opts into ordinary core scoring,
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
No Crossroads checkpoint is bundled for serving; 06/07 are unchanged.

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

The existing `multi_unit_train` trainer accepts an explicit `--scenario` plus
`--learner-seat`; `--scenario-dir` loads editor JSON without registration. Without
task selection its 9×9 defaults and `[32,32]` architecture remain unchanged.
The initial scenario baseline uses `MultiInputPolicy`, separate `pi`/`vf`
`[64,64]` networks, default Tanh and the standard flatten/concatenate extractor.

The existing `playable_artifact` save/read/validate/load entry points accept
`task=task`. Scenario manifests record the interface, scenario identity/version,
complete configuration snapshot/digest, horizon, seat, core order, ordered slots,
exact spaces/bounds, reward, training configuration/seeds, versions and checkpoint
digest. `ScenarioPolicy(model, task)` checks the archive's own persisted interface
and exact spaces before prediction, rejects empty masks and rejects illegal output
rather than substituting hold. Scenario provenance is not an exact-gameplay gate;
this does not establish suitability or compatibility across different tasks.
Legacy 06/07 checks and artifacts are unchanged.

From the repository root, with `.venv312` active and the `PYTHONPATH` above:

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
# Choose a fresh temporary run directory; never replace a committed model.
python -m battle_agent_rl.ppo.multi_unit_train --scenario d_day_crossroads --learner-seat 1 --seed 23 --total-timesteps 16 --n-steps 16 --batch-size 8 --cycle-limit 2 --opponent-policy hold --run-dir /tmp/opencode/08c-crossroads-smoke
python -m battle_agent_rl.ppo.scenario_human --run-dir /tmp/opencode/08c-crossroads-smoke --scenario d_day_crossroads --learner-seat 1 --seed 1000
# Optional explicit validation substitute, not interactive human play:
python -m battle_agent_rl.ppo.scenario_human --run-dir /tmp/opencode/08c-crossroads-smoke --scenario d_day_crossroads --learner-seat 1 --seed 1000 --scripted-human hold
```

The local driver waits for each explicit first-seat human order, using human-local
slot/destination indices shown in its prompt. EOF/interrupt aborts; there are no
automatic human holds. PPO only predicts after the handoff to its movement phase.
Both human and substitute orders use the environment's shared conversion and core
execution, including scoring, reinforcements and empty turns.

The verified smoke collected 16 legal steps, changed weights in 20 optimizer
updates, and saved/reloaded only temporary artifacts. Seed-1000 scripted replay
completed turn 8 in 36 legal learner orders with unchanged weights; repeat runs
matched. This proves plumbing, **not strength**. Commands, configuration and
gate coverage: [08c evidence](../specs/ppo-agent/evidence/08-policy-integration.md).
The serving checkpoint and selectable Crossroads opponent remain later work.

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

## Reusable scenario campaign (09b complete)

The [09 campaign workflow](../specs/ppo-agent/09-crossroads-training-setup.md)
trains one CPU model, saves checkpoints after completed updates, and selects
using only validation games. `validate` copies the chosen artifact into
`selected/` and writes `freeze.json`; it refuses to run again in that directory.
`held-out` requires this freeze and can replay the audit without any unselected
ZIPs. The original scenario JSON and resolved plan are saved with the run.

New training runs and the bundled 9×9 serving checkpoints use the same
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
python -m battle_agent_rl.experiments.ppo.cli train --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli validate --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "$run"
python -m battle_agent_rl.experiments.ppo.cli held-out --config "$config" --run-dir "$run" --replay-audit
```

`plan.json` records the resolved settings and runtime, `training.json` records
the legal orders and reset log, and `validation/` records the candidate games
and ranking. Under `held-out/`, `games.json` and `report.json` contain score,
ending and paired uncertainty data; `report.txt` is the readable summary.
`audit.json` holds the first three held-out seed blocks for replay. The
`scenario_dir` in a config, if supplied, is relative to the config file.

The [unregistered river-map smoke](../specs/ppo-agent/evidence/09b-scenario-campaign.md)
exercises these exact commands.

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

## Experimental trained 9×9 game (increment 07 complete)

One Git-tracked model per architecture lives in
`battle_agent_rl/archive/ppo/{x86_64,arm64}/`, each with `manifest.json` and
`checkpoint.zip`. From the repository root, with the Python 3.12 environment
using the [pinned serving libraries](#checkpoint-evidence-and-replay) activated:

```sh
./battle_agent_rl/train-ppo.sh          # replace the host architecture's model
./battle_agent_rl/train-ppo.sh arm64    # optional: ARM64 on x86 via Docker/QEMU
./battle_hexes_api/dev.sh              # serve the host architecture's model
```

The trainer requests 16 steps (seed 0, rollout 16, batch 8), requires legal
masked actions and updated weights, and replaces **only** the selected model.
Native training requires Python 3.12 with the exact serving library versions;
a different Python patch version is allowed. The x86-to-ARM64 command uses the
pinned training image. To play, run
`npm run build && npm run serve` in `battle-hexes-web`, open
`http://localhost:4173`, and select **Elimination Demo 3 → Trained 9×9 PPO**.
PPO takes the first seat; Human, Random, Q-Learning or Scripted takes the second.

To train and serve a local candidate without replacing the bundled model:

```sh
run="$(mktemp -d)/run"
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 python -m battle_agent_rl.ppo.multi_unit_train \
  --seed 0 --total-timesteps 16 --n-steps 16 --batch-size 8 --run-dir "$run"
BATTLE_HEXES_PPO_RUN_DIR="$run" ./battle_hexes_api/dev.sh
```

`dev.sh` selects the bundled model by host architecture when there is no
override. The deployment image bundles the committed ARM64 model and **never
trains during build or deployment**. The manifest checks scenario, policy
contract, spaces, SHA-256, Python major/minor and exact library versions before
loading on CPU. The full training Python version stays in the manifest; a
different serving Python patch version logs a warning but still loads.
Architecture-specific library builds are not interchangeable.
Successful validation is cached per process for the most recent manifest/
checkpoint pair. Every access stats both files (device, inode, size, nanosecond
mtime and ctime); a change, including same-path replacement or a same-size write
with restored mtime, requires full compatibility and SHA-256 validation again.
Runtime versions also form part of the cache key. Validation compares metadata
before and after hashing and rejects a changing pair; failures are not cached.
Unchanged pairs avoid repeated checkpoint reads and Python patch warnings,
including when loading a model. Each saved game's digest is still checked on
every restore, and callers receive copies of validated manifest data.
This assumes an administrator-controlled local filesystem with reliable stat
metadata, not hostile metadata spoofing or snapshots that preserve every stat
field. It cannot make validation/loading atomic with concurrent artifact writes;
publish artifacts while serving is stopped for a race-free rollout. Restart
workers after changing runtime code or scenario rules. Each worker validates
independently; there is no TTL or persistent validation cache.
Replacing either model expires saved games tied to its previous digest: GET
and orders fail with a clear server-log and browser message; they never use the
new weights silently. The default API store is in-memory and does not survive
a server restart; DynamoDB is needed for durable games.

The 9×9 v3 action is a unit slot plus row-major destination (162 actions).
Core-derived masks restrict each live decision; defensive fire resolves before
the next order, and combat runs once per side. The scenario has a 10-turn core
limit. A training/evaluation cutoff leaves core `in_progress`, not a draw.
See the [07 contract](../specs/ppo-agent/07-trained-9x9-human-visible-slice.md)
for observation fields, turn timing and persistence rules.

### Checkpoint evidence and replay

For each architecture, `archive/ppo/<architecture>/manifest.json` records the
checkpoint SHA-256, training configuration and runtime versions; the adjacent
`checkpoint.zip` is the artifact it identifies. Use
[`requirements-ppo-serving.txt`](../requirements-ppo-serving.txt) for serving
dependency pins and the Dockerfile for the ARM64 image's Python base. Native
ARM64 training may use another Python 3.12 patch version with matching library
versions. Do not copy checkpoint digests, version pins or replay counts into
this document: replacing a model can invalidate all three.

Replay each committed model on the declared seeds 1000–1019 in its matching
runtime, especially after retraining or changing game rules:

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
python -m battle_agent_rl.ppo.multi_unit_evaluate \
  --run-dir battle_agent_rl/archive/ppo/x86_64 --seeds 1000:1020
# For ARM64 on x86, using the matching training image:
docker run --rm --platform linux/arm64 \
  -v "$PWD/battle_agent_rl/archive/ppo:/models" \
  --entrypoint python battle-hexes-ppo-training:arm64 \
  -m battle_agent_rl.ppo.multi_unit_evaluate \
  --run-dir /models/arm64 --seeds 1000:1020
```

Evaluation writes `evaluation.json` next to the model; it is ignored by Git,
not a third tracked artifact. Check its `checkpointDigest` against the
manifest and its per-seed episodes against the win/loss/draw/cutoff counts
before reporting results for that model. A short smoke run and replay are
integration evidence, **not** evidence of skill.

The [ARM64 image smoke check](../battle_hexes_api/README.md#arm64-deployment-image)
exercises the bundled model and ordinary play under the deployment task limit.
It does not measure production DynamoDB behavior or concurrency.

## Run locally

The earlier fixed **5×5** environment, trainer and core `PPOPlayer` are
separate from the playable 9×9 opponent. To inspect them from the repo root:

```sh
source .venv312/bin/activate
./inspect-ppo-rollout.sh --seed 0 --policy random --expect-ending completed
./inspect-ppo-rollout.sh --seed 42 --step-limit 1 --policy hold --expect-ending cutoff
./train-and-inspect-ppo.sh
```

The inspector needs no training dependencies; `./inspect-ppo-rollout.sh --help`
and `./train-and-inspect-ppo.sh --help` show options. The trainer smoke run
does not save a model by default. For a saved 5×5 experiment, use the commands
in [checkpoint evaluation](#checkpoint-evaluation) below.

## Checkpoint evaluation

The **5×5** trainer saves snapshots into a new `--run-dir`; the evaluator
selects a checkpoint on validation seeds and tests it on distinct held-out
seeds. With `.venv312` active, from the repo root:

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
python -m battle_agent_rl.ppo.train --seed 0 --step-limit 50 \
  --total-timesteps 512 --n-steps 64 --batch-size 32 \
  --run-dir /tmp/ppo-5x5-run --checkpoint-interval 4
python -m battle_agent_rl.ppo.evaluate --run-dir /tmp/ppo-5x5-run
```

The fixed 512-step experiment selected the 256-step snapshot (validation
score 0.708). On 200 held-out seeds it scored 0.677; its paired score
difference against center-then-hold was **-0.087** (95% interval
[-0.160, -0.018]). The result does **not** support improvement over all
baselines. See [spec 04](../specs/ppo-agent/04-evaluation-and-checkpoints.md)
and the [foundation schedule](../specs/ppo-agent/implementation-schedule.md)
for selection protocol and evidence.

## Local core-game inference

With a selected 5×5 checkpoint, run
`python -m battle_agent_rl.ppo.local_game /tmp/ppo-5x5-run --seed 42`.
`PPOPlayer.from_checkpoint(...)` loads the frozen policy on CPU, validates its
scenario/contract/digest, and must be bound to the fixed game before play. It
never learns during a turn. See [spec 05](../specs/ppo-agent/05-inference-player.md)
for the Python interface and parity checks.

## Evidence and observation audit

The 5×5 observation contains row-major occupancy, defensive-fire readiness
and remaining steps; its core-derived mask includes legal destinations and
hold. Future rolls remain private. Uniform random play over seeds 0–99 won
36, lost 44 and drew 20. A step-limit cutoff is **not** a core draw; the
inspector audits observations and masks against core at each decision. See
[spec 02](../specs/ppo-agent/02-rollout-inspection.md) for the audit and
[spec 03](../specs/ppo-agent/03-masked-ppo-training.md) for reproducibility.

## Multi-unit prototype

Increment 06's fixed 9×9 v1 inspector is independent of both the 5×5 player
and the trained v3 game. Inspect it without trainer dependencies using
`python -m battle_agent_rl.ppo.multi_unit_inspection --seed 17 --cycle-limit 2 --policy random`
with `PYTHONPATH=battle_agent_rl/src:battle_hexes_core/src`. The 162-action
slot/destination mask allows only pending living units' reachable cells;
cutoffs leave core in progress. See [spec 06](../specs/ppo-agent/06-multi-unit-design.md).

## Direction

Keep training and inference on the same observation/action contract, with
scenario data and runtime learner selection in shared decision machinery;
core remains responsible for rules and victory. A generalized implementation
does not establish a policy's ability to play other scenarios. The experimental
9×9 player is not a Crossroads policy and should be hidden or retired when the evaluated
Crossroads opponent arrives. Follow the [active schedule](../specs/ppo-agent/playable-player-schedule.md);
strength work beyond that is deferred to [schedule 3](../specs/ppo-agent/crossroads-strength-schedule.md).
