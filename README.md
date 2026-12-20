# CurveCut: SDC Testing Competition 2027

This repository holds **CurveCut**, our tool for the
[SDC Testing Competition 2027](https://github.com/christianbirchler-org/sdc-testing-competition/blob/main/competitions/2027.md)
at ICST 2027 (San Sebastián). Given the road of a self-driving-car test, the tool
predicts **where the car will first leave its lane**, without running the
simulator, so the simulation can be shortened to the part that matters. Hence
the name: it finds the curve where the car fails, so the test can be cut there.
It is a gRPC server in a Docker container. Around it, the repository has a local
evaluation harness, scripts for the official evaluator and the SensoDat
dataset, and docs that explain every piece.

**Tool deadline: 15 January 2027 (AoE).**

## The whole project in one figure

[![From problem to solution: the problem, the task, the data, our speed_hazard strategy, how far we got and what is next](docs/methodology-figure.png)](docs/methodology-figure.png)

Read it panel by panel, following the arrows (click the figure to see it full
size):

1. **The problem:** a simulated test is slow and costly. If we know *where* the
   car will fail, the engineer only needs to simulate that part of the road.
2. **The task:** the official evaluator sends our tool tests that were already
   run (`Initialize`) and then new roads (`Minimize`). For each road, the tool
   answers a road-point index, or `-1` if the car stays in its lane.
3. **Data and ground truth:** the 866 SensoDat tests we learn from, how a
   failure is labelled, and what the data taught us.
4. **Our solution:** how the `speed_hazard` strategy turns a new road into an
   answer, step by step.
5. **How far we got:** the right pass/fail decisions of every strategy (higher
   is better) and the median distance to the true point (lower is better).
6. **Where we are, and what is next.**

The figure shows `main` on 15 Dec 2026, when the image's strategy was
`speed_hazard`. Since `v1.2.0` it is `conv_stack`: a hazard model pre-trained
on other SensoDat roads (`conv_hazard`, `v1.1.0`), whose pass/fail decision
`Initialize` corrects with a `speed_hazard` fitted on the streamed tests (see
[Current baselines](#current-baselines)).
The [roadmap](docs/status-and-roadmap.md) always has the current numbers. To change
the figure, open [`docs/methodology-figure.excalidraw`](docs/methodology-figure.excalidraw)
(or the [Portuguese version](docs/methodology-figure-pt-BR.excalidraw)) at
[excalidraw.com](https://excalidraw.com), then export the PNG again.

## The task in one picture

A test case is a list of road points. BeamNG's autopilot drives the car in the
lane to the **right** of the centre line. Our tool answers with the index of the
road point nearest to where the car first drives out of bounds (OOB), or `-1` if
it never does.

```text
   road points (index)          what the car does                  our answer
   0 ─ 1 ─ 2 ─ ... ─ 40 ─ ...   stays in the lane all the way  ──▶  -1  (test passes)
   0 ─ 1 ─ 2 ─ ... ─ 40 ─ ...   leaves the lane near point 40  ──▶  40  (test fails there)
```

```mermaid
flowchart LR
    A["Road: [(x0,y0), (x1,y1), ... (xn,yn)]"] -->|Minimize| B[CurveCut]
    B --> C["index of the first OOB road point<br/>or -1 = passes"]
    D["Executed tests: road + trajectory + verdict"] -.->|"Initialize (optional training)"| B
```

"Out of bounds" has a precise, official definition: more than 50 % of a
2 m × 2 m box around the car lies outside the 5 m lane. Details and every other
rule are in [docs/competition-rules.md](docs/competition-rules.md).

## Quickstart

**Prerequisites:** [Git](https://git-scm.com/),
[Docker](https://docs.docker.com/get-docker/) (Docker Desktop on Windows and
macOS, and it must be running), [uv](https://docs.astral.sh/uv/getting-started/installation/)
and GNU make. uv downloads Python 3.12 for you if needed.
On Windows, install make with `scoop install make` (or `choco install make`),
then run make from any terminal: PowerShell, cmd or Git Bash. Recipes always run
in the Git Bash that comes with Git for Windows.

```bash
git clone https://github.com/Icar0S/SDC-Testing-Competition-2027.git
cd SDC-Testing-Competition-2027
make install          # creates .venv with Python 3.12 and every dependency (uv.lock)
make test             # about 160 unit tests, about 15 seconds
make docker-build     # builds the competition image from tool/
make docker-run       # starts the tool on localhost:50051 (keep this terminal open)
```

In a **second terminal**, ask the tool for its name with the **official
evaluator**. This command clones the competition repository and builds its
evaluator image the first time:

```bash
make official-name
```

You should see:

```text
start tool evaluator
name of the tool: CurveCut
```

`make help` lists every command. Stop the tool with Ctrl+C in the first
terminal (or `make docker-stop`).

> **Why uv?** It installs Python itself and resolves dependencies in seconds.
> It also writes one cross-platform lock file (`uv.lock`), so everyone gets the
> same versions. The Docker image does not need uv: it installs from
> `tool/requirements.lock`, a hash-pinned export of the same lock.

## Running evaluations

First, get the data. This step runs once, downloads about 225 MB, and needs
Docker:

```bash
make sensodat-up      # SensoDat campaign_11_frenetic -> MongoDB container + local cache file
```

Then choose how close to the real competition you want to be:

| Command | What it does | Needs |
|---|---|---|
| `make eval-local STRATEGY=max_curvature` | Calls the strategy in-process with 5-fold cross-validation. Fast, and the right loop for developing ideas. | the cache |
| `make eval-grpc` | Streams the data through gRPC to the **running tool**, the way the evaluator does, and times it on the client side. | `make docker-run` |
| `make eval-official` | Builds and runs the **official evaluator** (`name`, `initialize`, `minimize --evaluation`) and summarises its output with our metrics. | `make docker-run`, MongoDB |
| `make verify-ground-truth` | Checks that our OOB labels equal the official evaluator's on every test. | the cache |

Pass extra options with `ARGS`, for example
`make eval-local STRATEGY=never_fails ARGS="--oob-threshold 0.25 --limit 200"`.
See all of them with `uv run python -m evaluation.run_local --help`.

### Reading the output

```text
==========================================================================
 Local evaluation of strategy 'curve_danger'
   data:    campaign_11_frenetic.json.gz (cache), 866 tests
   split:   5-fold cross-validation
   OOB:     more than 50% of the car outside the lane
==========================================================================
 Headline  (closest to the true point)
   right pass/fail decisions (-1 vs. a road point)                 70.6 %
   median distance, found failures (n = 97)              11.0 road points
     tests / observed failing / predicted failing         866 / 299 / 150
 Pass/fail classification  (positive class = "will fail")
   precision                                                       64.7 %
   recall                                                          32.4 %
   F1                                                               0.432
 Distance on correctly predicted failures  (n = 97)
   mean absolute error (road points)                                 21.5
   median absolute error (road points)                               11.0
 Localization on observed failing tests  (n = 299)
   exact index hit rate                                             0.7 %
   ...
   within +-10 road points                                         15.1 %
 Strictest reading
   exact match, all tests (estimated == observed)                  59.6 %
 Timing
   initialization (fit), mean per run                             3.115 s
   minimization per test: mean                                   0.334 ms
   ...
```

The 2027 rules rank tools on **accuracy of the predicted location**, **time to
initialize** and **time to minimize**, and define no tolerance for the
location. We read accuracy as "closest to the true point", in two steps:

* **Right pass/fail decisions** (headline): `-1` on a passing test, any road
  point on a failing one. Precision, recall and F1 detail the failure
  predictions.
* **Distance** (headline): for failures we predicted correctly, how many road
  points our answer is from the true one (road points are about 0.9 m apart).
* **Localization** asks, among tests that really failed, how often our index was
  exactly right or within ±k road points.
* **Exact match** is the strictest reading: only a perfect index counts. It
  rewards answering `-1` almost everywhere, so it is not our target.
* **Timing** covers initialization (`fit`) and the per-test answer time.

Every run also writes a CSV with one row per test
(`test_id, observed, estimated, abs_error, time_ms`) to `results/`.

### Current baselines

5-fold cross-validation on `campaign_11_frenetic` (866 tests, 299 OOB at
threshold 0.5), measured with `make eval-local`:

| Strategy | Right pass/fail | Median distance (found failures) | Predicted failures (right) | Exact match | Fit time (per fold) | Answer time (mean) |
|---|---|---|---|---|---|---|
| `never_fails` | 65.5 % | n/a | 0 | 65.5 % | 0.000 s | 0.001 ms |
| `random_point` | 34.5 % | 61 points | 866 (299) | 0.2 % | 0.000 s | 0.001 ms |
| `max_curvature` | 43.1 % | 21 points | 718 (262) | 13.3 % | about 3 s | 0.03 ms |
| `curve_danger` | 71.6 % | 10 points | 159 (106) | 60.0 % | about 5 s | 0.7 ms |
| `speed_hazard` | 74.0 % | 7 points | 194 (134) | 59.8 % | about 7 s | 1.7 ms |
| `conv_hazard` | 79.0 % | **2 points** | 275 (196) | 59.6 % | about 11 s | 11.6 ms |
| `conv_stack` | **80.4 %** | **2 points** | 281 (205) | 60.5 % | about 21 s | 16.5 ms |

These are seed 42. Over 10 seeds (see
[experiments/README.md](experiments/README.md), Path 9), `conv_stack` makes
80.35 % right decisions (more than 80 % in 9 of them, 79.45 % in one) and
`conv_hazard` 79.21 %; over 5 seeds `speed_hazard` makes 73.4 % and
`curve_danger` 71.5 %. Their median distances are 2, 2, 6 to 7 and 9 to 10
points in every seed. `conv_hazard`'s fit only chooses its threshold (lesson
8), and its time goes to running the networks on every training road;
`conv_stack` also fits `speed_hazard` (lesson 9). The official flow, which
trains and tests on the same 866 tests (`ARGS="--split none"`), gives
`conv_stack` 81.1 %, `conv_hazard` 78.9 % and `speed_hazard` 75.1 %; with a
threshold tuned on those same tests `speed_hazard` gave 75.4 % (see lesson 7).
Timings vary from day to day on the same laptop: `conv_stack`'s were measured
on 20 Dec, when `conv_hazard` took 15.4 s per fold and 16.3 ms per answer. In
the image, with one BLAS thread, the official evaluator's `Initialize` on 866
tests takes 18 s with `conv_stack` and 13 s with `conv_hazard`, and an answer
about 11 ms with either. Measured in one process, the road-start check (lesson
6) adds about 0.1 ms per answer to `curve_danger` and 0.3 ms to
`speed_hazard`.

Nine lessons for the next strategy:
1. **Two thirds of the tests pass**, so answering `-1` everywhere already makes
   65.5 % right decisions. Predict a failure only where it is the likelier
   outcome.
2. **Curvature helps with *where*, not *whether*.** The sharpest turn lands
   closer to the OOB point than chance (median distance 21 vs 61 points). But
   every road has a turn tighter than about 25 m, so curvature alone cannot
   tell passing roads from failing ones.
3. **Answer the median, not the likeliest point.** When the closest answer
   wins, the median of the predicted exit positions has the smallest expected
   distance. Even then, the exact index is hard: the car is recorded about every
   2 m, so the label itself moves by 1 to 3 road points.
4. **The official flow trains and tests on the same data.** Run with
   `ARGS="--split none"` to reproduce it, identical per test to the official
   evaluator's output.
5. **Learn from the trajectories, not only from the labels.** `Initialize`
   streams about 75 thousand car positions but only 299 failures. The
   positions teach a model of the car's speed (`speed_model.py`). That model
   explains 82 % of the speed variance on unseen roads. `speed_hazard` adds the
   predicted speed into each curve to `curve_danger`'s inputs.
6. **Read the evaluator's geometry, not only the simulator's.** The lane is a
   one-sided buffer of the centre line. Where a road runs back over its own
   start, that buffer leaves out the start of the lane, and the car is out of
   bounds before it moves. `road_start.py` checks this exactly; it gets 5
   failures right that no model of the car would.
7. **Do not tune the decision threshold on the training roads.** A threshold
   tuned for the most right decisions there counts only the few roads near
   it, so it fits their noise. `speed_hazard` predicts a failure where its
   training roads fail half of the time, from a calibration on all of them:
   about 0.50 at OOB threshold 0.5, 0.40 at 0.25, where its probabilities are
   too low. That makes 0.5 more right decisions per 100 unseen tests.
8. **Learn from other roads too.** `Initialize` streams 866 tests at most, but
   SensoDat has 34 more collections run with the competition's settings.
   `conv_hazard`'s five networks learned from 30,628 of their roads, never
   from `campaign_11_frenetic`, so `Initialize` only has to choose their
   threshold. They read the whole road, about 62 points each way, which ranks
   the roads better than models of one point at a time
   ([experiments/README.md](experiments/README.md), Paths 4 and 8). They run
   in numpy (`conv_net.py`), so the image needs no machine-learning framework.
9. **Correct a pre-trained model with the campaign, not with the threshold.**
   The best threshold chosen on the test roads themselves promised
   `conv_hazard` 80.3 %. On 20 other campaigns such a threshold beats every
   rule that sees only the training roads by 0.8 points, so no rule gets it.
   What the networks miss is the campaign: they never saw
   `campaign_11_frenetic`, and 10.8 % of the roads they call safe fail there
   (2.9 % on the roads they learned from). `conv_stack` fits `speed_hazard`
   on the `Initialize` tests and lets a regression of three numbers combine
   both models' P(fail): 1.1 more right decisions per 100 tests, and no change
   on campaigns the networks already know (Path 9).

## Project structure

| Path | Purpose |
|---|---|
| `tool/` | **Everything that ships to the competition**: `Dockerfile`, `LICENSE.md`, `README.md` for the organizers, `requirements.lock`, and the `sdc_minimizer` package |
| `tool/src/sdc_minimizer/server.py` | The gRPC server, a thin adapter that converts, delegates and never crashes |
| `tool/src/sdc_minimizer/strategies/` | The prediction algorithms; add yours here |
| `tool/src/sdc_minimizer/conv_net.py`, `models/` | The pre-trained networks of `conv_hazard` and `conv_stack` in numpy, and their model file (written by `experiments/path8_sequence_model.py --part export`) |
| `tool/src/sdc_minimizer/geometry.py` | Lane, out-of-bounds rule, curvature (the official ground-truth logic) |
| `tool/src/sdc_minimizer/generated/` | gRPC stubs made by `make proto`; do not edit |
| `proto/` | The official `interface_2027.proto`, vendored unchanged |
| `evaluation/` | Local harness: dataset loading, ground truth, metrics, runners (not shipped) |
| `experiments/` | Repeatable experiments behind the roadmap's decisions, with their results (not shipped) |
| `scripts/` | SensoDat setup, official evaluator, offline check, proto sync, plotting |
| `tests/` | Unit and integration tests (`make test`) |
| `docs/` | [Status and roadmap](docs/status-and-roadmap.md) ([em português](docs/status-and-roadmap.pt-BR.md)), [methodology figure](docs/methodology-figure.png) (sources in `.excalidraw`, English and Portuguese), [architecture](docs/architecture.md), [competition rules](docs/competition-rules.md), [adding a strategy](docs/adding-a-strategy.md), [the tool paper](docs/paper/README.md) (LaTeX, IEEEtran; `make paper`) |
| `.github/workflows/ci.yml` | CI: lint, tests, stub and lock freshness, Docker image offline check |
| `.github/workflows/publish-image.yml` | Publishes the image to ghcr.io when a version tag is pushed ([Publishing the image](#publishing-the-image)) |

Generated and downloaded files (`data/`, `results/`, `.cache/`) are git-ignored.

## Adding a strategy

1. Create `tool/src/sdc_minimizer/strategies/my_idea.py` with a `Strategy`
   subclass: set `name` and `description`, and implement `predict(road)` and,
   optionally, `fit(executions)`.
2. Add the class to `_REGISTERED` in `strategies/__init__.py`.
3. Run `make test`, then `make eval-local STRATEGY=my_idea`.

The step-by-step tutorial, with a complete working example, is in
[docs/adding-a-strategy.md](docs/adding-a-strategy.md).

To draw one test (lane, trajectory, observed and predicted OOB point) as a PNG:
`make plot ARGS="--test-id mt_set5/frenetic/test-656"`.

## Competition constraints checklist

- [x] Implements the official `interface_2027.proto` unchanged; `Name`, `Initialize` and `Minimize` were tested with the official evaluator
- [x] Listens on port **50051**; works with `--net=host`
- [x] Works **offline** (`make docker-check-offline` runs it with `--network none`)
- [x] Everything is baked into the image at build time; the base image is pinned by digest and the dependencies by hash
- [x] Self-contained **`tool/`** directory with its own `Dockerfile`
- [x] **`LICENSE.md`** in `tool/`: GPL-3.0, the license of the competition repository (see [License](#license))
- [x] Tool name: **CurveCut** (`TOOL_NAME` in `tool/src/sdc_minimizer/config.py`)
- [x] **Pre-built image** on ghcr.io, public, linked in `tool/README.md` (`v1.0.1`, with the license inside, since 17 Dec; `v1.2.0`, with `conv_stack`, since 20 Dec; tag the final version before the deadline, see [Publishing the image](#publishing-the-image))
- [x] Authors listed ([Authors](#authors))
- [x] **Pull request** to the competition repository: [#69](https://github.com/christianbirchler-org/sdc-testing-competition/pull/69), with `tool/` as `tools/minimizers/CurveCut/` and the image `v1.2.0`, since 20 Dec (see [Submitting to the competition](#submitting-to-the-competition))
- [ ] GPU: not used yet. If a model needs it, switch the base image (see the note in `tool/Dockerfile`)

## Publishing the image

The submission needs a link to a pre-built image. Pushing a version tag
publishes one to the GitHub Container Registry, through
[`publish-image.yml`](.github/workflows/publish-image.yml). The workflow builds
the image from `tool/`, runs the offline check on it, and only then pushes
`ghcr.io/icar0s/curvecut:v<version>` and `ghcr.io/icar0s/curvecut:latest`.

1. **Set the version.** It is in three places: `tool/pyproject.toml`,
   `tool/src/sdc_minimizer/__init__.py` and the link in `tool/README.md`
   (now `1.2.0`). For a new release, change all three, run `make lock` and
   `make test` (a test checks that they agree), and commit to `main`.
2. **Wait until CI passes on `main`.**
3. **Tag that commit and push the tag:**

   ```bash
   git tag v1.2.0
   git push origin v1.2.0
   ```

   The workflow stops if the tag is not `v` plus the version of step 1.
4. **First release only (done for `v1.0.0`): make the package public**, so
   the organizers can pull it without logging in. On GitHub, open your
   profile, then *Packages → curvecut → Package settings*. If the package is
   private, choose *Change visibility → Public* at the bottom of the page.
5. **Check it like the organizers will**, without logging in to ghcr.io:

   ```bash
   docker pull ghcr.io/icar0s/curvecut:v1.2.0
   make docker-run IMAGE=ghcr.io/icar0s/curvecut:v1.2.0
   ```

Give the organizers the version tag, never `latest`: `latest` moves with every
release, while a version tag stays what we submitted. The workflow's summary
page also shows the image digest (`@sha256:...`), which names the exact bytes.

## Submitting to the competition

The competition asks for a pull request to its repository with the tool, a
`LICENSE.md` and a link to a pre-built image
([competition-rules.md](docs/competition-rules.md#submission)). Tools go in
`tools/minimizers/`, so ours is `tools/minimizers/CurveCut/`: a copy of the
files git tracks in `tool/`, which builds on its own.

Ours is pull request
[#69](https://github.com/christianbirchler-org/sdc-testing-competition/pull/69),
opened on 20 Dec 2026 from the branch `submit-curvecut` of
[Icar0S/sdc-testing-competition](https://github.com/Icar0S/sdc-testing-competition),
with the image `v1.2.0`. GitHub shows *Review required* and *Merging is
blocked* on it: the competition repository needs a maintainer's approval to
merge, which is the organizers' step. There is nothing to fix on our side.

1. **Fork** [christianbirchler-org/sdc-testing-competition](https://github.com/christianbirchler-org/sdc-testing-competition)
   on GitHub (once).
2. **Copy `tool/` into a branch of the fork.** The clone goes in `.cache/`,
   which git ignores; `git archive` copies only tracked files. If
   `git commit` says git does not know who you are, set `user.name` and
   `user.email` in the clone with `git config`, as in this repository:

   ```bash
   git clone https://github.com/Icar0S/sdc-testing-competition .cache/submission/sdc-testing-competition
   cd .cache/submission/sdc-testing-competition
   git switch -c submit-curvecut            # later updates: git switch submit-curvecut
   rm -rf tools/minimizers/CurveCut && mkdir -p tools/minimizers/CurveCut
   git -C ../../.. archive HEAD:tool | tar -x -C tools/minimizers/CurveCut
   docker build -t curvecut-submission tools/minimizers/CurveCut   # the copy builds alone
   git add tools/minimizers/CurveCut
   git commit -m "Add CurveCut, a test minimizer for ICST 2027"
   git push -u origin submit-curvecut
   ```

3. **Open the pull request** from the fork's `submit-curvecut` branch to
   `main` of the competition repository, titled
   `[ICST 2027] Tool Submission: CurveCut`. Give the image's version tag and
   digest (never `latest`), the license and the tool directory.
4. **To update it before the deadline:** publish a new version (see
   [Publishing the image](#publishing-the-image)), then repeat step 2 from
   `cd` on, in the clone you already have, with `git switch submit-curvecut`
   and a message such as `Update CurveCut to v1.3.0`. The pull request picks
   up the pushed commit; change the image tag and digest in its description.
   The organizers evaluate the most recent version after the deadline.

## Troubleshooting

| Problem | Fix |
|---|---|
| `make: command not found` (Windows) | `scoop install make` (or `choco install make`), then open a new terminal |
| `Git Bash was not found in ...` (Windows) | Install [Git for Windows](https://git-scm.com/download/win), or tell make where it is: `make <command> GIT_ROOT="D:/Tools/Git"` |
| `'git-lfs' was not found on your path`, or a script runs in Linux (`uname -r` shows `microsoft`) | `bash scripts/...` typed in PowerShell or cmd starts **WSL's** bash, not Git Bash. Use the `make` commands, which always use Git Bash, or run scripts from a Git Bash terminal |
| `Cannot connect to the Docker daemon` | Start Docker Desktop (or `sudo systemctl start docker`) and wait until it is ready |
| `port is already allocated` / `address already in use` on 50051 | Another tool is running: `docker ps`, then `make docker-stop`; or use `make docker-run PORT=50052` and `TARGET=localhost:50052` |
| gRPC `failed to connect to all addresses` / `no tool answering` | Start the tool first (`make docker-run` or `make serve`) and check its log |
| `make eval-official` stops at *evaluator name* with `StatusCode.UNAVAILABLE ... Connection refused` | No tool is listening on 50051. `make docker-check-offline` removes its own container when it ends, so start one in a second terminal: `make docker-run` (or `make docker-run IMAGE=ghcr.io/icar0s/curvecut:v1.2.0`), wait for `CurveCut listening`, then run `make eval-official` again |
| The official evaluator cannot reach `localhost:50051` (Docker Desktop) | Our scripts publish the port with `-p`, which `--net=host` containers can reach. If that still fails, enable *Settings → Resources → Network → Enable host networking*, or use `make eval-official TOOL_URI=host.docker.internal:50051` |
| MongoDB `ServerSelectionTimeoutError` | Run `make sensodat-up`. It is idempotent and restarts the `sdc-mongo` container |
| Port 27017 is taken by a local MongoDB | `make sensodat-up MONGO_PORT=27018`, then pass `ARGS="--mongo-uri mongodb://localhost:27018"` to the eval commands and `SENSODAT_URI=mongodb://localhost:27018` to `make eval-official` |
| `cache file ... does not exist` / `is empty` | Run `make sensodat-up` (it exports `data/cache/campaign_11_frenetic.json.gz`) |
| A shell script fails with `$'\r': command not found` | The file got Windows line endings. Run `git config core.autocrlf false` and check out again; `.gitattributes` forces LF |
| Paths like `/tmp/x` turn into `C:/Program Files/Git/tmp/x` | Git Bash path conversion. Our scripts set `MSYS_NO_PATHCONV=1`; do the same in your own commands |
| CI says the stubs or the lock file are stale | Run `make proto` or `make lock` and commit the result |
| *Publish image* fails with `denied` after every layer says `Pushed` | The repository may not write to the `curvecut` package. In the package's *Package settings*, under *Manage Actions access*, give `SDC-Testing-Competition-2027` the *Write* role, then *Re-run failed jobs* (no new tag needed) |

## Authors

In the order of the tool paper:

| Author | Institution | E-mail |
|---|---|---|
| Icaro Santos de Oliveira | Universidade Estadual do Ceará (UECE), Brazil | icaro.santos@aluno.uece.br |
| Ismayle Santos | Universidade Estadual do Ceará (UECE), Brazil | ismayle.santos@uece.br |

**Contact for the tool:** Icaro Santos de Oliveira, icarooliveira.santos23@gmail.com.

## License

CurveCut is free software: you can redistribute it and modify it under the
terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License or (at your option) any later
version (`GPL-3.0-or-later`). It comes with no warranty. The full text is in
[LICENSE.md](LICENSE.md). Copyright (C) 2026 the CurveCut authors.

It is the license of the competition repository, whose
`proto/interface_2027.proto` (and the stubs generated from it) we include, and
of the SensoDat dataset we train and evaluate on.

## Citation

*TODO: add the BibTeX of our tool paper (due 20 Feb 2027).*

```bibtex
@inproceedings{curvecut-2027,
  title     = {TODO: CurveCut at the SDC Testing Competition 2027},
  author    = {Icaro Santos de Oliveira and Ismayle Santos},
  booktitle = {Proceedings of the IEEE International Conference on Software Testing,
               Verification and Validation Workshops (ICSTW)},
  year      = {2027}
}
```

We use the SensoDat dataset; please cite it as well:

```bibtex
@inproceedings{sensodat,
  author    = {Christian Birchler and Cyrill Rohrbach and Timo Kehrer and Sebastiano Panichella},
  title     = {SensoDat: Simulation-based Sensor Dataset of Self-driving Cars},
  booktitle = {21st IEEE/ACM International Conference on Mining Software Repositories (MSR)},
  year      = {2024},
  doi       = {10.1145/3643991.3644891}
}
```
