# Battle Hexes Core

**One rules engine for every Battle Hexes match.** Core turns a scenario
definition into a playable hex board and answers the questions that decide a
turn: Can this unit reach that hex? Does defensive fire stop it? What does
combat do to the board, and has either side won?

[Read the game rules](../HOW_TO_PLAY.md) · [See the API guide](../battle_hexes_api/README.md)

## Run one move without a server

Core is a Python library, not a service. There is no separate build step.
Use **Python 3.12** and run these commands from the repository root. If you
already have `.venv312` for the other Python projects, reuse it.

```sh
python3.12 -m venv .venv312
source .venv312/bin/activate
python -m pip install 'pydantic>=2.12' -r requirements-test.txt
```

Pydantic validates scenario JSON; the rules and domain models use the standard
library. The test requirements add tools such as pytest and Flake8. You don't
need FastAPI, AWS, Node.js, or a trained model to use Core.

This example loads **Elimination Demo 1**, asks the board for a route to the
village, and applies it through the game engine:

```sh
PYTHONPATH="$PWD/battle_hexes_core/src" python - <<'PY'
from battle_hexes_core.game.player import Player, PlayerType
from battle_hexes_core.game.unitmovementplan import UnitMovementPlan
from battle_hexes_core.gamecreator.gamecreator import GameCreator
from battle_hexes_core.scenario.scenario_loader import load_scenario

scenario = load_scenario("elim_1")
red = Player("Red", PlayerType.HUMAN)
blue = Player("Blue", PlayerType.HUMAN)
game = GameCreator().create_game(scenario, red, blue)
board = game.get_board()

unit = board.get_units_for_player(red)[0]
start = board.get_hex(*unit.get_coords())
village = board.get_hex(5, 5)
path = board.shortest_path(unit, start, village)
game.apply_movement_plans([UnitMovementPlan(unit, path)])
print(f"{scenario.name}: {unit.name} is now at {unit.get_coords()}")
PY
```

Expected output: `Elimination Demo 1: Red Unit is now at (5, 5)`.

## How the pieces fit

The [API](../battle_hexes_api/README.md) calls Core to apply orders and returns
the resulting state to the [browser](../battle-hexes-web/README.md). The API
owns HTTP and saved games; Core owns movement, combat, scoring, and when a
game ends. The [agent project](../battle_agent_rl/README.md) uses the same
engine to decide which orders are available and resolve their consequences.
See that project for policy training and evaluation.

| Start here | Responsibility |
| --- | --- |
| [`scenario/`](src/battle_hexes_core/scenario/) and [`scenarios/`](src/battle_hexes_core/scenarios/) | Parse and validate scenario JSON and expose the scenario definitions. |
| [`gamecreator/`](src/battle_hexes_core/gamecreator/) | Build the board, place the starting units and objectives, and set up reinforcement groups. |
| [`game/`](src/battle_hexes_core/game/) and [`unit/`](src/battle_hexes_core/unit/) | Own live game, board, and unit state, including pathfinding, terrain costs, stacking limits, and turn transitions. |
| [`combat/`](src/battle_hexes_core/combat/) and [`defensivefire/`](src/battle_hexes_core/defensivefire/) | Resolve combat odds, retreats, and defensive fire during movement. |
| [`scoring/`](src/battle_hexes_core/scoring/) | Compute objective scores and evaluate scenario-specific victory and turn limits. |

## Work with scenarios

Start with [Elimination Demo 1](src/battle_hexes_core/scenarios/elim_1.json)
for a small example, or
[Crossroads on D-Day](src/battle_hexes_core/scenarios/d_day_crossroads.json)
for an objective-control scenario with terrain, stacking, and timed
reinforcements. The JSON uses `snake_case` keys and zero-based `[row, column]`
coordinates. A scenario file's name must match its `id` when loaded by ID.

`load_scenario()` reads the definition and checks it before `GameCreator`
builds a live game. You can pass `scenario_dir=` to the loader to try a local
scenario directory without editing the bundled maps. Bump the scenario's
`version` for changes that make existing saved games incompatible. If you add
a property that needs to reach the browser, follow the
[end-to-end scenario change guide](../documentation/end-to-end-change-instructions.md).

## Checks

With `.venv312` active, run from the repository root:

```sh
./battle_hexes_core/checks.sh
```

That runs the [Core tests](tests/) and Flake8. To focus on scenario loading and
validation, run `python -m pytest tests/scenario` from `battle_hexes_core/`.
For changes that also affect the API or agents, install the
[full Python check dependencies](../battle_hexes_api/README.md#checks) and run
`./server-side-checks.sh` from the repository root.
