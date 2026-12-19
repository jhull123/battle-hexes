# Battle Agent RL

**Build a computer opponent, then watch it play by the same rules you do.**
This Python project contains Battle Hexes' scripted and learning-based
opponents, plus tools to inspect their decisions, train policies, and replay
checkpoints.

| Opponent | What works today |
| --- | --- |
| **Scripted Player** | Play it in the browser. It assigns units to objectives and can redirect spare units when a friendly objective is full. No training or model required. |
| **Q-Learning Player** | Play against the bundled tabular prototype or run the legacy trainer against Random. |
| **Trained Crossroads PPO** | Play as Airborne against the evaluated Wehrmacht checkpoint. You can also inspect live decisions, run a training campaign, or play from the console. |

[What PPO sees and chooses](PPO-EXPLAINER.md) ·
[Detailed PPO workflows](PPO.md) ·
[Crossroads roadmap](../specs/ppo-agent/crossroads-strength-schedule.md)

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
| [`campaigns/ppo/09-crossroads/`](campaigns/ppo/09-crossroads/) | The evaluated Crossroads checkpoint, manifest and held-out results. |

## Quick start: inspect decisions

Use **Python 3.12**. There is no separate build step. Run the examples from
the repository root in the same activated shell. Create `.venv312` if you
don't already have it, then activate it:

```sh
python3.12 -m venv .venv312
source .venv312/bin/activate
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
```

For a seeded trace of **Crossroads on D-Day**, use the scenario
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

Use the [scenario campaign workflow](PPO.md#reusable-scenario-campaign-09b-complete)
to train checkpoints, select one on validation seeds, and evaluate it on
separate held-out seeds. For interactive play against the retained Crossroads
checkpoint, use the [local game and resume commands](PPO.md#local-crossroads-play-and-resume-increment-10-complete).

### Play the bundled PPO opponent

You don't need to train to play. Start the [API with the PPO runtime](../battle_hexes_api/README.md#serve-crossroads-ppo),
run the [browser client against it](../battle-hexes-web/README.md#play-a-full-game-against-the-local-api),
and select **Crossroads on D-Day → Trained Crossroads PPO** for Player 2.
See the [Crossroads guide](PPO.md#browser-crossroads-play-increment-12) for
controls, compatible runtimes and release checks.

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
