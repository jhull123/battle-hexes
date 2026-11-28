# Battle Agent RL

**Build a computer opponent, then watch it play by the same rules you do.**
This Python project contains Battle Hexes' scripted and learning-based
opponents, plus tools to inspect their decisions, train policies, and replay
checkpoints.

| Opponent | What works today |
| --- | --- |
| **Scripted Player** | Play it in the browser. It assigns units to objectives and can redirect spare units when a friendly objective is full. No training or model required. |
| **Q-Learning Player** | Play against the bundled tabular prototype or run the legacy trainer against Random. |
| **Trained 9×9 PPO** | Play the experimental, frozen checkpoint in **Elimination Demo 3**. This proves the model can play a complete browser game, not that it plays well. |
| **Crossroads PPO** | Inspect real Crossroads games and run local training and checkpoint reloads. Campaign training, held-out evaluation, and a selectable browser opponent are still planned. The 9×9 weights do not transfer. |

[What PPO sees and chooses](PPO-EXPLAINER.md) ·
[Detailed PPO workflows](PPO.md) ·
[Crossroads roadmap](../specs/ppo-agent/playable-player-schedule.md)

## How the pieces fit

[Core](../battle_hexes_core/README.md) owns the rules, board state, and results.
For PPO (Proximal Policy Optimization), this project turns public game state
into model inputs and a **legal-action mask**: which unit can move where or
hold. The policy picks one order, Core resolves it, and the agent observes the
new state before choosing again. Training uses SB3-Contrib's `MaskablePPO`.
The [API](../battle_hexes_api/README.md) runs the served opponent without
updating its weights, persists the game, and returns the results to the
[browser](../battle-hexes-web/README.md). The browser does not load a model.

| Start here | Responsibility |
| --- | --- |
| [`scripted/`](src/battle_agent_rl/scripted/) | Objective assignments and movement planning for the rule-based opponent. |
| [`qlearningplayer/`](src/battle_agent_rl/qlearningplayer/) | Tabular player, trainer, and settings loader. |
| [`ppo/`](src/battle_agent_rl/ppo/) | Environments, observations and action masks, training, inspection, and checkpoint validation. |
| [`archive/ppo/`](archive/ppo/) | The committed 9×9 serving checkpoint and manifest for each supported architecture. |

## Quick start: inspect decisions

Use **Python 3.12**. There is no separate build step. Run the examples from
the repository root in the same activated shell. Create `.venv312` if you
don't already have it, then activate it:

```sh
python3.12 -m venv .venv312
source .venv312/bin/activate
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
```

The fastest tour is a seeded random rollout on the original **5×5** test
board. It prints the board, legal destinations, chosen moves, and results.
No model, training libraries, or API needed.

```sh
./inspect-ppo-rollout.sh --seed 0 --policy random --expect-ending completed
```

For a trace of the real **Crossroads on D-Day** scenario, use the scenario
inspector with seat `1` (the second player, Wehrmacht). It prints JSON lines
with orders, events, objective scores, and the ending. This run uses random
choices, not a trained opponent; it only needs Pydantic and NumPy.

```sh
python -m pip install 'pydantic>=2.12' numpy
python -m battle_agent_rl.ppo.scenario_inspection \
  --scenario d_day_crossroads --learner-seat 1 \
  --seed 17 --policy random --expect-ending completed
```

## Train and replay PPO

In the same environment, install Pydantic and the
[PPO dependencies for your architecture](../battle_hexes_api/README.md#serve-the-experimental-ppo-opponent).
Run a short **5×5** training session and inspect the resulting policy without
saving a checkpoint:

```sh
./train-and-inspect-ppo.sh
```

To work with a saved **9×9** checkpoint, train in a fresh temporary directory,
then replay on seeds not used for training:

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
experiment=$(mktemp -d)
python -m battle_agent_rl.ppo.multi_unit_train \
  --seed 0 --total-timesteps 16 --n-steps 16 --batch-size 8 \
  --run-dir "$experiment/run"
python -m battle_agent_rl.ppo.multi_unit_evaluate \
  --run-dir "$experiment/run" --seeds 1000:1020
```

The run writes `manifest.json` and `checkpoint.zip`; the replay writes
`evaluation.json` with wins, losses, draws, and cutoffs. A cutoff is a run
stopped by an experiment limit, not a game draw. These smoke runs check that
training and replay work, not that the policy is strong. For Crossroads
training and interactive local play, see the
[scenario policy workflow](PPO.md#policy-integration-and-local-human-orders-08c).

### Play the bundled PPO opponent

You don't need to train to play. Start the [API with the PPO runtime](../battle_hexes_api/README.md#serve-the-experimental-ppo-opponent),
run the [browser client against it](../battle-hexes-web/README.md#play-a-full-game-against-the-local-api),
and select **Elimination Demo 3 → Trained 9×9 PPO**. PPO takes the first seat;
choose **Human** for the second.

Use `./battle_agent_rl/train-ppo.sh` **only to replace a tracked serving
checkpoint**, not for routine experiments. It targets the host architecture
by default. Stop the API before replacing the model: saved PPO games are tied
to the previous checkpoint digest and won't resume with different weights.
See the [9×9 serving guide](PPO.md#experimental-trained-99-game-increment-07-complete)
for architecture-specific commands and replay.

## Train the Q-learning prototype

The legacy trainer uses the starting setup from **Elimination Demo 1** against
Random and does not need Torch. With Pydantic installed, use a scratch
directory so the run doesn't overwrite a bundled table. The example creates
that directory for you:

```sh
repo_root=$PWD
scratch=$(mktemp -d)
(
  cd "$scratch" || exit
  "$repo_root/battle_agent_rl/train_qlearning.sh" 10 --max-turns 5
)
```

The trainer reads `qlsettings.json` and resumes from `q_table.pkl` if those
files already exist in its working directory, then writes `q_table.pkl` there.
See the [bundled settings](qlsettings.json) for an example. A scratch run does
not change the table the API uses.

## Checks

With the PPO runtime installed and `.venv312` active, run from the repo root:

```sh
python -m pip install -r requirements-test.txt
./battle_agent_rl/checks.sh
```

This runs the agent tests and Flake8. For changes that cross into Core or the
API, use [`./server-side-checks.sh`](../server-side-checks.sh) with the
[full Python check dependencies](../battle_hexes_api/README.md#checks).
