# PPO Training and Evaluation in Jupyter

*Exploratory design analysis — December 28, 2026. Not an implementation specification.*

## Motivation

Battle Hexes is both a wargame and a reinforcement learning laboratory.
Jupyter would complement the software-engineering-oriented CLI workflow with
a familiar data-science environment: formulate hypotheses, configure experiments,
run training, visualize learning, compare policies, investigate unexpected
behavior and record conclusions alongside executable analysis.

This is especially relevant to opponent curricula, objective-control reward
shaping and future objective-security shaping. Notebooks can make ablation
studies and the distinction between training behavior and actual playing
strength easier to explore.

## Architecture and responsibilities

The existing infrastructure is already a strong foundation:

- `battle_agent_rl.ppo.scenario_train.fit()` is the reusable masked PPO trainer.
- `battle_agent_rl.experiments.ppo.training.train_campaign()` orchestrates a
  campaign and its post-update snapshots.
- The campaign and comparison CLIs separate training, validation, checkpoint
  freezing, held-out evaluation and audit replay.
- Structured artifacts already retain plans, runtime and scenario provenance,
  reset logs, reward components, checkpoints, evaluation games and reports.

The notebook should be another client of the same training and evaluation
infrastructure, not a second training implementation. Expose reusable
programmatic entry points where useful, with the CLI remaining appropriate for
automation and unattended runs.

```mermaid
flowchart TD
    CLI[CLI / automation] --> Shared[Shared campaign and experiment functions]
    NB[Jupyter / experimentation] --> Shared
    AWS[SageMaker AI training job] --> Shared
    Shared --> PPO[MaskablePPO and Gymnasium environment]
    Shared --> Artifacts[Experiment artifacts]
    PPO --> Core[Battle Hexes Core]
    Artifacts --> Analysis[Notebook analysis]
```

Core remains authoritative for game rules, scoring and outcomes. The
observation/action contract, masking, training algorithm and frozen inference
should not diverge between interfaces. AWS-specific orchestration should not
enter the game engine or policy.

## Notebook structure

An initial notebook could follow these sections:

1. **Setup:** imports, repository/runtime information and dependencies.
2. **Experiment definition:** hypothesis, scenario, learner seat, model seeds,
   training budget, hyperparameters, opponent schedule, rewards, evaluation
   protocol and fresh non-serving run directory.
3. **Training:** invoke the existing campaign or comparison workflow and
   retain its outputs.
4. **Training analysis:** inspect reward components, episode outcomes, PPO
   optimization metrics and realized epsilon over training.
5. **Validation and evaluation:** compare candidates on validation seeds,
   freeze selections and then report results on disjoint held-out seeds.
6. **Conclusions:** document results, limitations and the next hypothesis.

Expose configuration in clearly labeled cells, backed by the existing validated
configuration rather than inventing a separate notebook-only schema. The notebook runs the full half-budget pilot by default and reuses completed,
matching artifacts. To review saved artifacts without launching any missing
training, validation, or held-out evaluation, start Jupyter with
`BATTLE_HEXES_NOTEBOOK_MODE=load-only jupyter lab`. A notebook should be usable from a fresh
kernel without hidden execution-order dependencies.

An eventual `compare_ppo_experiments.ipynb` could load multiple completed
campaigns from disk (or fetched cloud artifacts), plot aligned learning curves,
and compare arms and model seeds in tables. Keep reusable data loading and
nontrivial analysis in Python modules when it becomes beneficial across
notebooks; leave exploratory plotting and narrative in the notebook.

## Training and evaluation visualization

| Area | Useful metrics and views |
| --- | --- |
| Learning | Episode return and length, policy/value loss, entropy, approximate KL, clip fraction and explained variance over updates |
| Curriculum | Planned and realized epsilon against accepted learner orders, episode counts and training outcomes by epsilon |
| Rewards | Base reward, objective-control shaping, future objective-security shaping, and total reward, separately at order and episode level |
| Checkpoint selection | Validation match points, win/loss/draw rates and objective margins by checkpoint step, selected checkpoint marked |
| Playing strength | Held-out win/loss/draw, match points, final margin distributions, paired contrasts and uncertainty across arms and model seeds |
| Game behavior | Objective control by cycle, individual objective occupation, terminal states, casualties and optional board/trajectory inspection where data is available |
| Computational performance | Accepted learner orders per second, elapsed training and evaluation time |

Pandas tables and Matplotlib plots are sufficient to begin with. Useful
visuals include a curriculum curve, validation learning curves, grouped
outcome bars, reward decomposition and paired effect estimates with intervals.
Use actual persisted evidence to populate them, rather than hard-coded
illustrative results.

Campaign records already contain per-order rewards and episode information
(increment 17). Some optimizer/update-level time series and game diagnostics
may require additional instrumentation. Capture metrics without affecting
learning, RNG consumption or evaluation behavior. Prefer durable machine-readable
records with consistent step units over notebook-only output or terminal logs.

Do not interpret a falling loss or rising shaped return as evidence of better
play. A decaying epsilon changes the training opponent during the experiment,
so raw training win rates cannot be compared directly across the curriculum.
Use a fixed fully scripted evaluation opponent. Preserve the distinction
between core endings and external cutoffs, validation selection and held-out
testing, and conditional cycle-start samples and actual terminal samples.
Show contributing game counts at each cycle; do not carry results into
unreached cycles.

## First notebook: increment 18

The initial notebook placeholder is
[`18-objective-control-reward-shaping.ipynb`](../battle_agent_rl/notebooks/18-objective-control-reward-shaping.ipynb).

Increment 18 is a natural first experiment because it is already implemented
and provides a reproducible, multi-arm comparison with retained evidence.
The [numbered specification](ppo-agent/18-evaluate-objective-control-reward-shaping.md)
and [official evidence](ppo-agent/evidence/18-crossroads-objective-control-evaluation.md)
remain authoritative for this experiment.

The protocol compares three objective-control reward weights (0, 0.5, 1.0)
at model seeds 9012, 9013 and 9014: nine fresh CPU training runs, 8,192
accepted orders per run, fixed training epsilon 0.25, four eligible snapshots
per run, and evaluation against scripted Airborne at epsilon zero.
Validation comprises 864 games and selects one checkpoint per run; only
after all selections are frozen does held-out evaluation play 704 games,
including the serving PPO and scripted Wehrmacht comparators.

The existing `battle_agent_rl.experiments.ppo.shaping_comparison` workflow
provides train, validate, held-out, report and audit replay. It binds a clean
source commit and pinned runtime and requires that binding throughout the
experiment. The notebook should leverage that workflow and the retained
records, not reproduce the comparison or bootstrap arithmetic in cells.
See the [PPO guide](../battle_agent_rl/PPO.md#evaluate-objective-control-shaping-increment-18)
for the current commands. Keep run outputs outside the checkout and do not
modify the serving checkpoint or the retained official evidence. A run on
a new source revision or runtime is a new experiment, not an exact replay of
the existing official result.

The official result was inconclusive: half-weight minus terminal-only was
−0.0208 match points per game (paired 95% interval [−0.0573, +0.0156]).
Both shaped arms improved final objective margin descriptively without
establishing better game outcomes. This is an excellent example of why
reward and game-performance plots belong side by side.

## Repository organization

Keep notebooks inside the existing RL project:

```text
battle_agent_rl/
  notebooks/
    18-objective-control-reward-shaping.ipynb
    compare_ppo_experiments.ipynb     # possible later addition
  src/battle_agent_rl/
    ppo/
    experiments/ppo/
  tests/
  PPO.md
  README.md
```

Jupyter, Pandas and Matplotlib should be optional experimentation dependencies,
not runtime requirements for Core, the API or the serving image. Preserve
the existing pinned PPO runtime and record the notebook environment.
Keep generated experiment outputs and models outside the source tree unless
deliberately retained as curated evidence. Clear generated notebook outputs
when appropriate to keep Git diffs readable.

## AWS SageMaker AI

The original Amazon SageMaker ML service is now called Amazon SageMaker AI.
There are two useful levels of cloud integration.

### Hosted JupyterLab

Start with SageMaker Studio's JupyterLab environment. Clone the repository,
install compatible pinned dependencies and run the same notebook as locally.
This offers hands-on experience with managed notebooks and compute, with
minimal application changes.

### Managed training jobs

Eventually use the notebook (local or hosted) to submit a managed SageMaker
training job. Package the same Battle Hexes training code, scenario and
dependencies into a compatible job environment; execute the same campaign
or comparison workflow on dedicated compute. Retain the run plan and
provenance, capture logs and metrics in CloudWatch where appropriate, and
store checkpoints and experiment artifacts in S3 for later notebook analysis.

```mermaid
flowchart TD
    J[Jupyter notebook] --> Job[SageMaker AI training job]
    Job --> S3[Amazon S3: artifacts and checkpoints]
    Job --> CW[CloudWatch: logs and metrics]
    S3 --> A[Jupyter analysis]
```

SageMaker supports collecting model artifacts under `/opt/ml/model` and
other training outputs under `/opt/ml/output/data`. A job adapter can stage
the existing artifacts without changing their schema or weakening the
experiment's clean-source/runtime binding. Record the actual AWS runtime;
historical evidence replay still requires its original bound environment.

Start with CPU compute: the small Crossroads policy and Python simulation
may make environment execution the bottleneck. Measure throughput before
paying for GPU compute. Use bounded jobs, limited IAM permissions, explicit
S3 locations and budget controls. Enable idle shutdown where supported and
stop unused JupyterLab resources. No managed inference endpoint is needed;
the existing FastAPI/ECS deployment can continue serving the selected model
through the existing promotion and compatibility process.

AWS references:
- [Amazon SageMaker Studio](https://docs.aws.amazon.com/sagemaker/latest/dg/studio-updated.html)
- [Training output artifacts](https://docs.aws.amazon.com/sagemaker/latest/dg/your-algorithms-training-algo-output.html)
- [Idle shutdown](https://docs.aws.amazon.com/sagemaker/latest/dg/studio-updated-idle-shutdown.html)

## Possible progression

These are exploration priorities, not a committed implementation schedule:

1. Identify and expose a clean shared programmatic interface to the existing
   campaign/comparison workflow where needed.
2. Capture missing time-series metrics without changing training behavior.
3. Build the local increment 18 training/evaluation notebook.
4. Add cross-experiment and multi-seed comparison analysis.
5. Document running the notebooks in SageMaker Studio JupyterLab.
6. Explore managed SageMaker training jobs and S3 artifact retrieval.

Add and update unit tests for new reusable Python functions, instrumentation,
evaluation and reporting behaviors. Verify notebook execution with a small
seeded smoke workload rather than running the full strength experiment in
routine tests. Preserve official replay and artifact validation guarantees.

Avoid prematurely introducing MLflow, Weights & Biases, Optuna or a heavy
MLOps framework. The existing campaign infrastructure plus Jupyter, Pandas
and Matplotlib is a sensible initial laboratory. Revisit specialized tooling
when tracking, tuning or cloud orchestration needs justify it.
