# AGENTS.md — Battle Hexes

Welcome, agents!

This repository now contains multiple projects:

- **`battle_hexes_core`**: dependency-free domain classes.
- **`battle_agent_rl`**: reinforcement learning agents (work in progress).
- **`battle_hexes_api`**: the FastAPI backend using the above packages.
- **`battle-hexes-web`**: the JavaScript frontend using p5.js.
Python source files are located directly inside each project's `src` directory (e.g. `battle_hexes_core/src`).


See [HOW_TO_PLAY.md](HOW_TO_PLAY.md) for a primer on the core game rules.

## Helper scripts
Each Python project contains a `checks.sh` script that runs its unit tests and
`flake8` linter:

- `battle_hexes_core/checks.sh`
- `battle_hexes_api/checks.sh`

From the repository root you can execute `./server-side-checks.sh` to run the
tests and linter across **all** Python packages. The script adjusts
`PYTHONPATH` so the API can import the core and agent packages while tests run.

### Working with CloudFormation

- Install the infrastructure linting dependency with
  `python -m pip install -r requirements-infrastructure.txt`.
- Run `./cloudformation-checks.sh` whenever adding or changing a CloudFormation
  template, or when changing the CloudFormation lint workflow, script, or
  dependency pin.
- The script is the canonical local and CI entry point. Keep its template list
  synchronized with the CloudFormation files in the repository.
- Treat `cfn-lint` errors as blockers. Review warnings and either address them
  when they are relevant to the change or document why they are intentionally
  left in place.
- `cfn-lint` performs static validation only. Do not treat a passing lint run as
  proof that deployment parameters, permissions, imports, or runtime behavior
  work in AWS.

### Working with the API

- Install dependencies using both requirement files from the repository root:
  `pip install -r requirements.txt -r requirements-test.txt`.
- Keep code Flake8-compliant and run `./server-side-checks.sh` before sending a
  PR to ensure tests and linting pass. If `flake8` is missing from the
  environment, install it before running the checks (e.g. `pip install flake8`).


### API/Core/Schema Boundaries

- Core owns game rules, scoring, victory detection, and the timing of game-status evaluation.
- API routes orchestrate requests and core operations but do not execute or invoke game-rule evaluators.
- Code under `battle_hexes_api/.../schemas` contains API data models, validation, serialization, and conversion from already-computed core results.
- Schema modules must not execute game logic.
- `main.py` should remain thin and must not contain schema assembly helpers or import core evaluators such as `GameStatusEvaluator`.

### Working with the Web Frontend

- Install Node dependencies inside `battle-hexes-web` with `npm install`.
- Run unit tests with `npm test`.
- Agents will not be able to run integration tests (`npm run test:e2e`) because
  most environments (like the Codex sandbox) will not allow binary downloads. As such, 
  running the e2e tests is not necessary for opening a PR.

### Working with the PPO agent

- Before changing PPO-related code, specs, or documentation, read
  `battle_agent_rl/PPO.md` and `specs/ppo-agent/implementation-schedule.md`,
  plus the relevant numbered specification.
- Read `battle_agent_rl/PPO-EXPLAINER.md` when changing PPO or game/scenario
  behavior it describes. Update it in the same change for affected observations,
  actions/masks, rules, turn timing, rewards, architecture, or implementation
  status; verify its examples against core and the active contract. Preserve
  its plain-language style and distinguish planned from implemented behavior.
- If implementation would deviate from a numbered specification, explain the
  proposed deviation and its reason to the user and ask them how to proceed
  before making that deviation. Do not silently redefine the contract.
- After an increment is implemented and its completion evidence is verified,
  update the schedule to mark it done with delivered work and evidence, and
  update `battle_agent_rl/PPO.md` to reflect the new current state. Writing a
  specification alone does not mark an increment done.

## Change quality guidance

- Prefer small, focused methods; avoid introducing long methods when a few well-named helpers would make the logic easier to read.
- Keep cyclomatic complexity reasonable by extracting branching logic into helper functions or dedicated classes when behavior grows beyond a straightforward flow.
- Prefer testing observable behavior and public contracts over incidental implementation details.
- Do not add tests that assert exact log message text, private helper calls, or other brittle internals unless the log/output is itself part of documented behavior or an explicit operational requirement.

### Code structure and decomposition

Before implementing a feature, identify its distinct responsibilities and keep
each module focused on one cohesive concern. Do not combine public value types,
orchestration, serialization or normalization, error translation,
reconciliation, and persistence adapters in one module.

- Treat production Python modules around 250 lines and public methods around 30
  lines as prompts to split by responsibility. If a module exceeds 300 lines or
  a private method exceeds 40 lines, make and document an explicit
  decomposition decision.
- When two workflows repeat the same sequence of three or more steps, extract
  the shared workflow instead of maintaining parallel implementations.
- Prefer a small number of cohesive modules over one large service module or
  many trivial one-function modules.
- Before submitting, inspect changed files for duplicated control flow,
  repeated error translation, and helpers that move complexity without
  clarifying ownership.
- Test extracted collaborators through public contracts, and retain service
  tests that verify the end-to-end orchestration.

## Naming and Casing

This repository follows a canonical naming/casing policy. Follow these rules when
adding or modifying code, samples, and tests:

- **Python internals:** Use snake_case for variables, functions, methods, and
  model/attribute names (including Pydantic model attributes).
- **Scenario JSON:** Keep scenario files in snake_case; do not convert existing
  scenario JSON to camelCase as part of normal changes.
- **HTTP API JSON:** Use camelCase for request and response JSON (the
  client-facing contract consumed by the frontend).
- **Frontend / JavaScript:** Use camelCase for properties, method names, and
  frontend model fields.

## End-to-end scenario change guidance

- Read `documentation/end-to-end-change-instructions.md` when a task adds,
  removes, renames, or changes the behavior of data that starts in scenario JSON
  and must flow through the core loader/domain model, API serialization, and the
  web frontend.
- You usually do not need to read it for isolated bug fixes, refactors, tests,
  documentation-only work, UI changes that do not touch scenario-backed data, or
  backend/frontend changes that do not alter scenario file properties. Prefer
  skipping it in those cases to keep context and token usage focused on the task.

## Documentation examples

Copy-paste shell examples must work with only their stated prerequisites.
Don’t rely on tool-specific or pre-existing scratch directories. Use
`mktemp -d` under `${TMPDIR:-/tmp}` and check that it succeeds before deriving
output paths. Verify changed examples in a clean shell.

## Specification docs

- Place all implementation/design specs in the repository `specs/` directory (use a feature-specific subdirectory when helpful).
- Do not leave new spec files in project package directories unless explicitly requested.
- Do not perform code changes when creating a specification unless explicitly requested.
- Include an "Open Questions" section at the end of the spec to clarify any ambiguities that need to be resolved for implementation. If there are no such ambiguities then simply list state "No questions." in this section. Do not create questions just to fill out this section. The questions should be useful, essential, and limited. 
