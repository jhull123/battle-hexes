# Battle Hexes

**Take the crossroads. Hold it until the clock runs out.**

Battle Hexes is a turn-based strategy game that brings tabletop
hex-and-counter wargaming to the browser. Terrain shapes your route, defensive
fire can turn back a move before combat begins, and holding the right hex can
matter more than eliminating the enemy. Under the hood, the same rules engine
powers both the browser game and experiments in training computer opponents.

[**Play the development build**](https://dev.battlehexes.com/index.html) ·
[Read the rules](HOW_TO_PLAY.md) ·
[Explore the subprojects](#inside-the-repo)

![Battle Hexes in play: hex map, unit counters, and turn controls](docs/images/battle-hexes-gameplay.png)

## Pick a battlefield

| Scenario | What makes it interesting |
| --- | --- |
| **Crossroads on D-Day** | On an 18×18 map, American airborne troops have eight turns to secure three objectives. German defenders score for every objective the Americans don't occupy, and reinforcements are scheduled for turn three. Choose **Trained Crossroads PPO** for the German side to play as Airborne. |
| **East Front: Frozen Roadblock** | Soviet riflemen and ski troops have three turns to clear a German roadblock and occupy a snowbound junction outside Moscow. |
| **Elimination and Village demos** | Start with a straightforward fight or try a smaller scenario built around a village objective. |

In the regular scenarios, choose a human or computer player for each side. The
computer options include Random, Q-Learning, and a Scripted Player that moves
toward objectives and redirects spare units when a friendly objective fills up.

## What happens on the board

- **Movement has consequences.** Terrain changes how far units can travel,
  friendly stacks can hit a scenario's occupancy limit, and entering a hex
  next to an enemy stops the move. Eligible defenders can fire immediately
  and force the moving unit back.
- **Combat uses a results table.** Compare attack and defense strengths, shift
  the odds for the defender's terrain, and roll for a result that can include
  retreats, exchanges, or elimination.
- **Reinforcements aren't guaranteed to arrive on time.** If their entry hex
  is enemy-occupied or too crowded, the group waits off-board and tries again
  on a later turn.
- **See why the board changed.** The browser shows scenario objectives and scores,
  animates moves and retreats, and logs combat, defensive fire, and reinforcement
  events. You can resume from the game URL while the save is available; with
  DynamoDB configured, a game can survive an API restart.

## Inside the repo

| Subproject | What it does |
| --- | --- |
| [`battle-hexes-web`](battle-hexes-web/README.md) | The p5.js browser client: pick a scenario, issue orders on the hex map, and watch the turn play out. |
| [`battle_hexes_api`](battle_hexes_api/README.md) | The FastAPI backend: creates and resumes games, applies commands through core, and stores state in memory or DynamoDB. |
| [`battle_hexes_core`](battle_hexes_core/README.md) | The dependency-free Python rules engine. It loads [scenario definitions](battle_hexes_core/src/battle_hexes_core/scenarios/) from JSON and decides what's legal, how combat resolves, and who wins. |
| [`battle_agent_rl`](battle_agent_rl/README.md) | Scripted and learning-based computer players, plus tools to train, inspect, and evaluate PPO policies using the same rules as the game. |

### Setting up the API

The [API guide](battle_hexes_api/README.md) covers running the service. For its
local Python 3.12 environment (`.venv312`), see **Install dependencies** in the
[Python CI workflow](.github/workflows/api-test.yml).

## On the horizon

- **Stronger computer play.** The
  [longer-term AI goal](specs/ppo-agent/crossroads-strength-schedule.md) is to
  measure and improve how well it contests objectives against tactical opponents,
  not just whether it beats Random.
- **A scenario editor.** Maps, units, and victory conditions already live in
  JSON. A dedicated editor is a [backlog idea](TODO.md#scenario-editor) for
  designing new battles without hand-editing those files.

## License

[Apache License 2.0](LICENSE).
