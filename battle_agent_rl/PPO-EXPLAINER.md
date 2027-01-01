# PPO: what the model sees and chooses

This is the plain-language companion to [PPO.md](PPO.md) and the
[Crossroads contract](../specs/ppo-agent/08-crossroads-environment-policy-contract.md).
Keep it in sync when the game or PPO contract changes; it explains the contract,
not a separate set of rules.

**Current status:** Data-driven scenario loading/binding, permanent slots,
observations, legal-action masks and action-to-core-plan conversion are
implemented, including Crossroads. The non-learning environment and inspector
run complete games with seeded random, hold or live scripted controllers,
resolving each order before the next choice. Increment 08's Gym adapter,
checkpoint loading and local human-order driver are verified. Increment 09a
adds live ScriptedPlayer support. Increment 09 is complete: the Crossroads
campaign trained several checkpoints, chose one on validation games, then
reloaded it for a comparison on separate game seeds. The selected Wehrmacht
checkpoint lost all 64 games against scripted Airborne; scripted Wehrmacht
won 26 of the same 64 games. See the
[benchmark report](../specs/ppo-agent/evidence/09c-crossroads-benchmark.md).
Increment 10 uses that same checkpoint in a local core game. Its inputs,
orders and results matched the evaluator in nine independent seeded replays.
Local games can be saved and resumed on either side's turn. Increment 12
brings that same evaluated checkpoint to the browser and removes the
experimental 9×9 game. The Crossroads policy uses SB3 2.8.0 and was
evaluated with the x86_64 CPU runtime. The playable release is complete; see
[Schedule 2](../specs/ppo-agent/playable-player-schedule.md) for the evidence.
Increment 14 adds the same opponent curriculum to standalone and campaign
training. Increment 15 tested it on fresh Crossroads games. The
[comparison](../specs/ppo-agent/evidence/15-crossroads-curriculum-evaluation.md)
did not establish that decaying epsilon plays better than keeping it fixed.
Scripted Wehrmacht still won more often than either training group.
Browser games still use the evaluated 09c checkpoint.

## The basic loop

```text
Core game → observation + legal-action mask → PPO chooses one action
    ↑                                               ↓
    └──────── core resolves movement/fire ───────────┘
```

- **Environment:** the game plus the adapter that resets it, accepts actions,
  advances turns, and returns observations, rewards, and ending flags.
- **Observation:** numbers describing the current public game state.
- **Action space:** the fixed menu of choices the model can output.
- **Action mask:** which items on that menu are legal right now.
- **Policy:** the neural network that assigns probabilities to those choices.

Core still owns movement, defensive fire, combat, scoring, and completion.
The neural network chooses orders; it does not replace the rules engine.

## One set of machinery, scenario data and a runtime seat

The design is **scenario data plus runtime learner selection; shared decision
machinery**. A scenario editor can create a new JSON file without adding Python
code or registering its name. `ScenarioTask` accepts already-loaded core scenario
data, or loads an ID from the usual scenario directory or a supplied directory.
The caller chooses the learner seat in runtime/training configuration; it is not
hardcoded in a scenario module. The interface version belongs to shared code,
not the scenario. Core supplies ownership and the complete roster, including
reserves; shared code derives unit order, board size, objectives, reinforcement groups,
horizon and input bounds. These facts are not copied into PPO constants, and
valid scenario changes are not rejected for differing from today's Crossroads.
The checks instead catch unsupported inputs, such as missing turn limits,
unassigned units, unsupported objective rules or numbers too large for the
observation's data types.

Learner and opponent are roles, not faction names or fixed first/second seats.
The side whose occupation earns objective points is a separate role read from
core's scoring rule. For Crossroads, the learner is Wehrmacht and that scoring
side is Airborne. Shared code does not assume the scoring side is the opponent.

This supports the long-term goal of a generalized Battle Hexes PPO player, but
data-driven loading is **not** a generalized trained policy. A differently named
5×7 JSON file with four units and two reinforcement groups is tested through
the production loading, binding, observation, mask and order-conversion path for
either learner seat. It now also runs through the non-learning environment,
including both groups' arrivals and core completion. The campaign smoke trains
fresh weights for this map; it does not reuse Crossroads weights or prove a
model can play another map. There is no multi-scenario training. The inputs
and action numbers below describe today's Crossroads file. The
interface label remains
`battle-hexes-unit-destination-live-v2`, reflecting scenario-derived configuration
rather than a fixed eight-turn task. Matching that label alone does not make a
model compatible with another roster, board or set of input bounds.

## Who plays whom?

For Crossroads, **PPO plays Player 2 / Wehrmacht**. **Player 1 / Airborne**
moves first and can be Human, Random, Q-Learning, or Scripted in the browser.
The automated players use their ordinary movement plans, and the browser
passes control between them and PPO without waiting for a click. Random,
hold, or scripted controllers can stand in for the human in environment checks. The
[local Crossroads game](PPO.md#local-crossroads-play-and-resume-increment-10-complete)
waits for each explicit Airborne order and drives the ordinary core game.
The earlier `scenario_human` command drives the evaluation environment.
Both use the same order conversion and core execution. PPO waits until its
movement turn; an empty turn advances without a prediction. The browser
lets you select an Airborne unit and click an adjacent hex to move immediately.
Core applies terrain costs and defensive fire on each step. Click another
adjacent hex if the unit can still move. Only the browser's PPO side uses
one order per unit. Choose **End Movement** to leave units where they are,
then resolve combat and end your turn as usual.

ScriptedPlayer can play either seat in an inspection game. It assigns units to
objectives at the start and assigns reinforcements when they arrive. The game
seed makes its opening repeatable without using up any fire or combat rolls.
Unlike the ordinary batch player, this version chooses one move at a time: if
defensive fire forces the first unit back, the next unit chooses from the board
as it really is, not where the first unit expected to end up.

Increment 13 lets Python callers give the scripted player a chance to pick a
random legal destination for each mobile unit. This chance is called
**epsilon**. At 0, the player follows its usual script. At 1, each mobile
unit samples a destination, which can be its current hex or even the one
the script would have chosen. A unit that cannot move still holds. This
setting leaves opening assignments and fire and combat rolls on their own
random streams. In the browser, choose Scripted and set **ε (random move
probability)** below that player's type. Each seat starts at 0 and keeps its
chosen value for the whole game. Resuming picks up each seat's movement draws
where it left off. Starting a rematch, manually or automatically, keeps the
same slider settings and starts new movement draws. Inspection games still
use 0 by default.

Both PPO trainers use this live scripted opponent every game. By default it
follows the script and still varies its opening with the game seed. With decay
configured, each new game gets an epsilon based on how many orders PPO has
already played. The opponent uses that value from its first order to the end
of the game. An accepted hold counts; an invalid order or an opponent order
doesn't. If the last training order ends a game and immediately starts another,
the saved checkpoint records that reset too. Evaluation always uses zero
epsilon for scripted play. See the
[training commands](PPO.md#opponent-curriculum-increment-14-complete).
The [Crossroads experiment](PPO.md#crossroads-curriculum-comparison-increment-15-complete)
compared decay with fixed epsilon `0.25` across three training seeds. Each
run chose its checkpoint on validation games, then played separate games
against scripted Airborne at epsilon zero. Decay won a few more games overall,
but the difference varied across training seeds and could also be explained
by game-seed variation.

A campaign can also test specific saved versions of the learner on the same
held-out game seeds. That lets you compare, for example, how it plays halfway
through training and at the end. Those results are saved separately and
do not change which version validation picked. See
[fixed-checkpoint evaluation](PPO.md#fixed-checkpoint-evaluation-ppo-notebooks-increment-03).

The board is 18×18, with three objectives and an eight-turn limit. Wehrmacht
starts with three units; two more are scheduled to arrive on turn 3.

## Action space: why `Discrete(1620)`?

There are five permanent Wehrmacht unit slots and 324 board cells:

```text
5 units × (18 × 18 destinations) = 1,620 unit/destination choices
```

`Discrete(1620)` means one integer from **0 through 1,619**. It includes legal
and illegal choices; the mask filters them.

| Slot | Unit | Action IDs |
| --- | --- | --- |
| 0 | A / Inf. Zug | 0–323 |
| 1 | B / Inf. Zug | 324–647 |
| 2 | Crossroads Feldwache | 648–971 |
| 3 | MG Trupp A (reinforcement) | 972–1295 |
| 4 | StuG. III Zug A (reinforcement) | 1296–1619 |

Slots never shift after an elimination. Reinforcement slots exist from the start but
cannot act before deployment. Airborne units are not in PPO's action space.
The order is derived by sorting the complete scenario roster by unit ID within
each side, learner first—not by looking at who is on the board. Sorting is
case-sensitive. This gives the table above for today's file, even if its unit
entries or reinforcement list are rearranged. Adding or renaming a unit can
change the next episode's slots and action numbers, so a policy must not silently
reuse an old mapping. Within an episode, arrivals and casualties never change it.

### Encoding and decoding an order

Coordinates are zero-based:

```python
action = slot * 324 + row * 18 + column
```

For example, **German B → row 4, column 7** is:

```text
1 × 324 + 4 × 18 + 7 = 403
```

That illustrates the encoding, not a claim that this destination is legal.
Decode the integer with:

```python
slot, cell = divmod(403, 324)  # slot 1, cell 79
row, column = divmod(cell, 18) # row 4, column 7
```

PPO chooses both **which unit goes next** and **its destination**. Core supplies
the legal path and resolves its consequences. Choosing the unit's current hex
means hold; it is not a separate action type.

## The mask: what can I do right now?

The mask is a separate Boolean array with shape `(1620,)`:

```python
mask = [False, False, ..., True, ..., False]
# True = legal now; False = unavailable now
```

Only reachable destinations for deployed units with pending orders are enabled.
Eliminated, awaiting, and already-ordered units have entirely false action blocks.
The zero-movement Feldwache has a hold-only order.

The delivered turn driver rebuilds the mask after each order resolves,
including defensive fire and retreat, before choosing again. Each unit gets
**one order per friendly movement phase**, starting with its full movement
allowance. It can move less than its
maximum, but cannot split its movement into multiple orders. Hold also spends
the order.

The converter only validates and returns a core plan; it does not apply it or
spend an order. The environment applies the plan through the shared live-order
workflow and keeps pending unit IDs separately from
movement points. This matters for hold: a unit can still have all its movement
points after using its one order. The mask excludes stale pending casualties.
The local parity game saves both sides' order lists. Browser saves keep only
PPO's pending list; Airborne resumes with its remaining movement points. Both
save the resolved board and random generator state. Reloading after a PPO
hold doesn't give that unit another order, and the next fire or combat uses
the same random sequence as uninterrupted play.

An all-false mask means there are no legal actions. The environment must advance
automatically or finish the episode, not ask PPO to choose from an empty menu.

**Invalid predictions are errors, not silent holds.** Reject them before any
board change or random draw. Drawing from the random-number generator (RNG)
advances its state, even if the result is discarded; an invalid request must
not secretly change the next valid fire or combat roll.

## Observation: what does PPO see?

The model receives a dictionary of NumPy arrays, not prose or a screenshot.
The first five unit rows are Wehrmacht; the next six are Airborne A–F.
Learner-first arrays do **not** change core's Airborne-first turn order.
These shapes and bounds follow the loaded scenario: another valid definition
can have different roster counts, board dimensions, objectives, groups and
horizon. Unit limits include undeployed reserves; point limits include stacked
objectives. Score limits follow core's objective count: its current control rule
counts objectives, not their declared point values (including zero-point ones).
Shared code uses core's resolved terrain
and defaults, rather than a second set of scenario facts.

| Field | Shape | What it tells PPO |
| --- | --- | --- |
| `positions` | `(11, 324)` | One row per unit; a 1 marks its board cell. Separate rows preserve stacks. |
| `unit_status` | `(11,)` | 0 awaiting deployment, 1 on board, 2 eliminated. |
| `unit_stats` | `(11, 4)` | Attack, defense, full movement, defensive-fire modifier. |
| `movement_remaining` | `(11,)` | Live movement points; zero off-board. |
| `fire_flags` | `(11, 4)` | Public readiness relative to Wehrmacht, last-friendly-turn eligibility, forced retreat, fire spent. |
| `pending` | `(5,)` | Which German units still have an order. |
| `terrain` | `(324, 3)` | Movement cost, defensive-fire modifier, combat odds shift per cell. |
| `road_edges` | `(324, 6)` | Road costs in core neighbor-direction order; zero for no road/out-of-bounds. |
| `objective_points` | `(324,)` | Objective locations and point values. |
| `objective_control` | `(3,)` | Whether **Airborne** occupies each objective, in scenario objective order. |
| `scores` | `(2,)` | Wehrmacht score, then Airborne score. |
| `reinforcement` | `(1, 4)` | Arrival turn, entry row, entry column, group status. |
| `remaining_cycles` | `(1,)` | True scenario horizon, including the current cycle. |

No future rolls, RNG state, or hypothetical combat outcomes are exposed.
Roads are observable metadata: **current core movement uses destination terrain
cost, not a road discount**.

### A sample model input

Imagine Airborne has held all its units in place on turn 1. We are now at
Wehrmacht's first decision. This is a **NumPy-style display**, not executable
code: `...` abbreviates array entries that are present in the real input.

```python
obs = {
    "positions": array([                  # (11, 324), int8
        [0, ..., 1, ..., 0],              # German A: 1 at cell 69
        [0, ..., 1, ..., 0],              # German B: 1 at cell 77
        [0, ..., 1, ..., 0],              # Feldwache: 1 at cell 117
        [0, ..., 0],                      # MG: all zero, off-board
        [0, ..., 0],                      # StuG: all zero, off-board
        [0, ..., 1, ..., 0],              # Airborne A: cell 227
        [0, ..., 1, ..., 0],              # Airborne B: cell 223
        [0, ..., 1, ..., 0],              # Airborne C: cell 286
        [0, ..., 1, ..., 0],              # Airborne D: cell 289
        [0, ..., 1, ..., 0],              # Airborne E: cell 288
        [0, ..., 1, ..., 0],              # Airborne F: cell 295
    ], dtype=int8),

    "unit_status": array([1,1,1,0,0,1,1,1,1,1,1], dtype=int8),

    "unit_stats": array([
        [2,2,4,1.00], [2,2,4,1.00], [1,1,0,0.50],
        [1,2,3,1.33], [4,4,7,1.33],
        [3,2,5,1.00], [3,2,5,1.00], [3,2,5,1.00],
        [3,2,5,1.00], [3,2,5,1.00], [3,2,5,1.00],
    ], dtype=float32),

    "movement_remaining": array([4,4,0,0,0,5,5,5,5,5,5], dtype=int8),

    "fire_flags": array([
        [1,1,0,0], [1,1,0,0], [1,1,0,0],
        [0,0,0,0], [0,0,0,0],
        [1,1,0,0], [1,1,0,0], [1,1,0,0],
        [1,1,0,0], [1,1,0,0], [1,1,0,0],
    ], dtype=int8),

    "pending": array([1,1,1,0,0], dtype=int8),
    "terrain": array([[2,0.85,-1], [1,1.00,0], ...], dtype=float32),
    "road_edges": array([[0,0,0,0,0,0], ...], dtype=float32),
    "objective_points": array([0, ..., 1, ..., 0], dtype=int8),
    "objective_control": array([0,0,0], dtype=int8),
    "scores": array([3,0], dtype=int8),
    "reinforcement": array([[3,0,16,0]], dtype=int32),
    "remaining_cycles": array([8], dtype=int32),
}
```

Cell index is `row * 18 + column`; the three objective cells are 39, 69, and 117.
German B's **position cell** is 77, but its **hold action** is `324 + 77 = 401`.
Those numbers have different meanings.

Reinforcement status is 0 scheduled, 1 delayed, or 2 entered. Unit status still
distinguishes a deployed unit that later is eliminated. Zero-filled off-board positions
alone cannot tell those situations apart.

## What does the neural network do with this?

The implemented Crossroads baseline is `MaskablePPO` with `MultiInputPolicy`:

```python
policy_kwargs = {"net_arch": {"pi": [64, 64], "vf": [64, 64]}}
```

SB3 converts the arrays to tensors and flattens/concatenates their features.
These board arrays are not automatically processed by a spatial CNN.

- **Policy network:** two 64-neuron hidden layers, then 1,620 scores (logits).
- **Mask and softmax:** give illegal actions zero probability and normalize the
  legal choices to probabilities summing to 1.
- **Choice:** sample during training; choose the highest-probability legal
  action during deterministic play.
- **Value network:** separate two 64-neuron hidden layers and one value estimate
  of expected future return, used during training.

Both networks use `Tanh` hidden activations. The mask is supplied separately;
it is not another field in the observation dictionary. The task-bound policy
wrapper first checks contract, seat, stable slots and exact spaces. It refuses
an empty mask, then makes this inference call:

```python
action, _ = model.predict(obs, action_masks=mask, deterministic=True)
```

The architecture is a modest CPU baseline, not a promise of playing strength.
Training time also depends on how many simulated games are needed and how
quickly core can run them.

## Turns, rewards, and endings (shared environment and local driver)

The following now runs through `ScenarioEnvironment.reset()` and `step()`.
Random, hold and live scripted controllers exercise it without a neural network.
The thin Gym adapter and the environment's `scenario_human` driver reuse
these transitions. Core provides the shared live-order and phase operations
used by the environment, the ordinary local game, and browser combat.

The non-learning environment resolves the opening Airborne turn before returning
its first Wehrmacht decision. Each step applies one German order. After the
last order, it closes Wehrmacht's turn and, unless ended/capped, resolves the
next Airborne turn before the next learner decision. Empty sides close through
the same core phases without choosing an invented pass action. The human
driver waits for actual commands instead of acting automatically. Invalid input
asks again; EOF/interrupt aborts rather than silently choosing hold.

Reinforcements arrive **before Airborne moves on turn 3**, not immediately
before PPO moves. They can be attacked before their first order and cannot
fire defensively during that intervening Airborne turn. Core handles blocked
entry, retries, movement resets, and fire readiness.

Airborne scores occupied objectives; Wehrmacht scores the rest, even empty
ones. Scores reflect current control, not accumulated captures. Core scoring
and PPO read the same live occupancy query. That query distinguishes empty
objectives from Wehrmacht-held objectives; both still give PPO an Airborne
occupation bit of zero.

| Core result | Base PPO reward |
| --- | --- |
| Wehrmacht wins | +1 |
| Airborne wins | -1 |
| Draw | 0 |
| Still playing or externally cut off | 0 |

The base reward is delivered once at completion. Eliminating a side is not
automatically victory: core's objective-conditioned rules decide.

An **external cutoff** stops an experiment early; it is not a completed draw.
For example, a cap of two cycles stops after Wehrmacht's turn 2, before the
next Airborne action. Core may already have advanced to turn 3 and deployed
arrivals; `remaining_cycles` is then `[6]`, not zero. A real core ending takes
precedence over a cutoff. Ordinary turn-limit completion is at the end of
Wehrmacht's turn 8.

### Optional training feedback for objective control

[Increment 16](PPO.md#objective-control-reward-shaping-increment-16-complete)
lets Python callers add feedback to the base reward. At each decision, take
the learner's objective credit minus the opponent's and divide by the number
of objectives. For example, if Airborne occupies one of three objectives,
Wehrmacht gets credit for two and its potential is `(2 - 1) / 3 = 1/3`.

After an order and the phases it triggers, multiply the new potential by PPO's
discount factor and subtract the old potential. Multiply that difference by
the shaping weight before adding it to the base reward. The first comparison
starts after opening play. At a real ending the new potential is zero; at a
cutoff it comes from the board where play stopped, including any arrivals. A
hold with unchanged control can still have a small shaping term because the new
potential is discounted.

Both [training commands](PPO.md#configure-and-inspect-shaped-training-increment-17-complete)
default to weight zero and allow weights up to one. Their logs show the base
reward, the shaping term, and their sum for each accepted order. The seeded
inspector can show the same breakdown. PPO estimates future reward from
the cutoff observation separately; that estimate isn't included in the logs.

The [increment 18 comparison](PPO.md#evaluate-objective-control-shaping-increment-18)
tests whether that feedback helps the learner play better. Each training
seed is used at weights `0`, `0.5` and `1`. Checkpoints are chosen on
validation games, then compared on fresh games against fully scripted
Airborne. The cycle-start averages show only games that reached that cycle,
so later averages may cover different sets of games. The game-result
comparison uses every held-out game in the declared matchups. The
[official comparison](../specs/ppo-agent/evidence/18-crossroads-objective-control-evaluation.md)
did not establish that weight `0.5` plays better than terminal-only
training. Both shaping weights lost by smaller objective margins on
average, but neither established a better game result. Browser games
still use the 09c checkpoint.

The [objective-control pilot notebook](PPO.md#objective-control-pilot-notebook)
lets you reopen a shorter training experiment and see the same plots and
comparisons from its saved records. Load-only mode checks those records
without training a model or playing any games. If some runs are still
pending, the notebook shows the results it has and explains which
comparisons need more saved games.

The [weight-comparison notebook](PPO.md#objective-control-weight-comparison-notebook)
adds weight `0.75` and prepares longer runs with the same three model seeds.
It compares policies saved after the same number of orders, and compares
earlier and later policies from each run. A separate table shows how the
validation winners played on the new held-out seeds. As in the pilot, **Run
All** trains or reuses saved results by default. Use load-only mode to inspect
results. The notebook flags software changes between stages so you can consider
them when interpreting the results. The small verification run does not tell
us which weight plays best.

See [PPO.md's inspection commands](PPO.md#non-learning-inspection-08b) to print
decisions, public inputs, legal choices, fire/combat/arrival events and final
results. Repeating the same game seed, learner-policy seed, data and runtime
repeats the trace. Invalid choices are rejected without changing the game,
pending orders or either future game roll. No training occurs in this inspector.

### How safe is an objective?

[Increment 19](PPO.md#objective-security-evaluation-increment-19-complete)
can tell apart two empty objectives that both give Wehrmacht a point. An
objective Airborne can't reach can score `1` for security, while the same
objective can score less once Airborne is nearby. The evaluator considers
who is on the board, who can reach the objective or fight for it, and how
much time remains. A possible reinforcement can help the estimate without
counting as a unit already on the objective.

The evaluator is a shared game tool. It can read a core game from either
player's point of view without a PPO model or setup. It scores each objective
on its own and then averages the scores. The scores are not chances of winning.
A unit that could help at either of two objectives can count in both
estimates; that doesn't mean it can be in both places at once. The evaluator
does not change the board or the model's inputs.

[Increment 20](PPO.md#objective-security-reward-shaping-increment-20-complete)
lets trainers use the average security score as optional feedback. It uses
the same calculation as objective-control feedback: discount the new value,
subtract the old one, then multiply by the weight. A move can change security
while both sides still get the same objective credit. Trainers can use either
kind of feedback or combine them. Both weights default to zero, and the logs
show each contribution separately.

At a real ending, both new values are zero. At a cutoff, security uses the
board after any arrivals and considers the fresh orders of whichever side
is about to move, while still scoring from the learner's point of view.
Core still decides who wins.

The [increment 21 comparison](PPO.md#evaluate-objective-security-shaping-increment-21)
used three matched training seeds with and without security feedback. It
checked the validation games behind each chosen checkpoint before playing
fresh games against scripted Airborne. The group trained with security
feedback won 19 of 192 games, up from 1 of 192 for the group trained without
it. Most of that gain came from one training seed, and scripted Wehrmacht
still won more often. The audit separately looked at Wehrmacht's opening
movement and what each policy did in the first cycle that started with
Airborne on an objective, including holds. Those observations help explain
how the policies played; wins, draws and losses determine the comparison.

## Keeping this reference accurate

Update this file in the same change whenever relevant rules, scenario data,
observations, action encoding/masking, turn timing, rewards, model architecture,
or implementation status changes. Recheck the numeric examples against core
and the active contract. Keep planned behavior clearly separate from delivered
behavior; if implementation and specification disagree, flag it rather than
silently documenting a new contract.

For exact bounds, validation requirements, and acceptance criteria, use the
[08 specification](../specs/ppo-agent/08-crossroads-environment-policy-contract.md).
For delivered status and later work, use [PPO.md](PPO.md) and the
[Schedule 2](../specs/ppo-agent/playable-player-schedule.md) for the playable
release and [Schedule 3](../specs/ppo-agent/crossroads-strength-schedule.md) for
planned strength work.
