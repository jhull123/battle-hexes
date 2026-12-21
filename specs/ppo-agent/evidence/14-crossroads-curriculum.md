# 14 — Crossroads opponent curriculum verification

Two fresh masked PPO runs on Crossroads, learner seat 1 (Wehrmacht), each
accepted **256 legal orders**, completed four 64-order rollouts and made 80
optimizer updates. They matched exactly on sampled learner actions, episode
records (including opening assignments and opening orders), and the initial
and post-update tensor digests. Each episode used a fresh `scripted-live`
Airborne opponent. The
[smoke config](14-crossroads-curriculum-smoke.json) uses model seed `9009`,
batch size `32`, and epsilon `1 → 0` over `128` accepted orders.

| Game seed | Accepted orders at reset | Epsilon | Orders in episode | Outcome |
| ---: | ---: | ---: | ---: | --- |
| 20000 | 0 | 1.0 | 34 | Win |
| 20001 | 34 | 0.734375 | 28 | Win |
| 20002 | 62 | 0.515625 | 35 | Win |
| 20003 | 97 | 0.2421875 | 26 | Loss |
| 20004 | 123 | 0.0390625 | 25 | Loss |
| 20005 | 148 | 0.0 | 24 | Loss |
| 20006 | 172 | 0.0 | 26 | Loss |
| 20007 | 198 | 0.0 | 21 | Loss |
| 20008 | 219 | 0.0 | 29 | Loss |
| 20009 | 248 | 0.0 | 8 | In progress |

Each movement seed was `battle-hexes:ppo-curriculum:v2:movement:<game_seed>:0`.
The episode that started at order 123 kept epsilon `0.0390625` through order
148. Controlled tests hit the exact decay endpoint and demonstrate that
terminal and truncating orders count before the vector wrapper resets.

Every saved policy differed from the initial weights
(`94523df3c10520f0910ce37ec9fe5ed4ce09bdaf08b539a2bfd3512509b7674c`).
After reload, corresponding checkpoints played identical deterministic
traces against scripted Airborne on seed `30000`, chose only legal orders,
and kept their weights.

| Checkpoint step | Resets in manifest | Learner orders in reload check | Policy SHA-256 |
| ---: | ---: | ---: | --- |
| 64 | 3 | 32 | `e464a2d8dd4d442479b9a502a81ba820e75c8d47c7adc60c2ad98cc42b354cbd` |
| 128 | 5 | 32 | `b63ff17757e8893986c973432e8db03347aaa45223c82fc6653060b721943847` |
| 192 | 7 | 33 | `7b653a6fb972ff4e0f4fb71013ab5bb2f5a66db83e30027518fa9cb2669cebd5` |
| 256 | 10 | 29 | `06d77125cbef5d7373f1a96cf28ba6fc0fa05e08be2a7d2ca2d1d94a56489787` |

Validation froze step 128. All 36 held-out games completed, and all 36
replayed exactly in a fresh process. The CLI tests reject an omitted reset
at the checkpoint step, an extra future reset, and disagreement between a
frozen manifest and an otherwise consistent training log. The held-out and
audit commands reject that disagreement before starting games.

The committed **2,048-order** serving checkpoint loaded and made a legal
prediction through the serving loader. The saved version 1 campaign reproduced
all 36 retained 09c audit games exactly using the
[archived replay command](09c-crossroads-benchmark.md#reproduce-and-inspect).
The retained checkpoint, manifest, and freeze matched their published digests.

`./server-side-checks.sh` passed on Python 3.12: 212 core, 402 RL, and 326 API
tests (11 skipped), plus the inspection smokes, Flake8, Ruff, and Pylint's
module-size check.

This smoke verifies training and replay behavior. The strength comparison
belongs to [increment 15](../crossroads-strength-schedule.md#15--evaluate-the-stochastic-scripted-curriculum).

## Reproduce

Runs used Python `3.12.16`, PyTorch `2.5.1+cpu`, NumPy `2.5.4`, Gymnasium
`1.2.3`, and SB3/SB3-Contrib `2.8.0` on an x86_64 Intel i5-1230U, with
deterministic Torch operations and one intra-op and one inter-op thread.
From the repository root, use the
[pinned CPU environment](../../../battle_agent_rl/PPO.md#reusable-scenario-campaign-09b-complete):

```sh
export PYTHONPATH="$PWD/battle_agent_rl/src:$PWD/battle_hexes_core/src"
export PYTHONHASHSEED=0 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export config=specs/ppo-agent/evidence/14-crossroads-curriculum-smoke.json
export smoke="$(mktemp -d /tmp/opencode/ppo-14-smoke.XXXXXX)"
ppo() { python -m battle_agent_rl.experiments.ppo.cli "$@" --config "$config"; }

ppo train --run-dir "$smoke/first"
ppo train --run-dir "$smoke/repeat"
trace='{actions, episodes, initial_policy_sha256, weights: [.candidates[].policy_sha256]}'
diff -u <(jq -S "$trace" "$smoke/first/training.json") \
        <(jq -S "$trace" "$smoke/repeat/training.json")
ppo validate --run-dir "$smoke/first"
ppo held-out --run-dir "$smoke/first"
ppo held-out --run-dir "$smoke/first" --replay-audit
./server-side-checks.sh
```

Check reloads and reset prefixes against the two runs:

```sh
python - <<'PY'
import json
import os
from pathlib import Path

from battle_agent_rl.experiments.ppo.games import play_game
from battle_agent_rl.experiments.ppo.runtime import configure_cpu
from battle_agent_rl.experiments.ppo.store import CampaignRun
from battle_agent_rl.ppo.artifacts import policy_digest
from battle_agent_rl.ppo.scenario_policy import ScenarioPolicy

configure_cpu()
checks = []
for trial in ("first", "repeat"):
    run = CampaignRun.open(Path(os.environ["smoke"]) / trial,
                           Path(os.environ["config"]))
    log = json.loads((run.root / "training.json").read_text())
    opening = run.config.opponent_schedule.scripted_opening.controller_settings()
    traces = []
    for candidate in log["candidates"]:
        model, manifest = run.load_checkpoint(candidate, candidate["path"])
        training = manifest["training"]
        resets = training["episode_resets"]
        expected = [
            {key: episode[key] for key in resets[0]}
            for episode in log["episodes"]
            if episode["accepted_orders_at_reset"] <= candidate["steps"]
        ]
        assert resets == expected
        assert len(resets) == candidate["reset_count"]
        traces.append(play_game(
            run.task, 30000, "ppo", "scripted-live", opening,
            policy=ScenarioPolicy(model, run.task), checkpoint="smoke", audit=True,
        ))
        assert policy_digest(model) == candidate["policy_sha256"]
        assert policy_digest(model) != log["initial_policy_sha256"]
    checks.append(traces)
assert checks[0] == checks[1]
PY
```

The [standalone command](../../../battle_agent_rl/PPO.md#policy-integration-and-local-human-orders-08c)
was also run with no epsilon flags, `--epsilon-start .5 --epsilon-end .5`,
and `--epsilon-start 1 --epsilon-decay-steps 12`. The first two stayed at
`0.0` and `0.5` respectively. The decay resets used `1.0`, `0.5`, and `0.0`
at accepted-order counts `0`, `6`, and `12`. The fixed run recorded an eager
reset at step 16 with zero subsequent learner orders. An invalid epsilon and
the removed `--opponent-policy` flag both failed before creating a run.
