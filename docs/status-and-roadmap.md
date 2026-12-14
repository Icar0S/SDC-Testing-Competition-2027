# Status and roadmap

*Last updated: 2026-12-13, with the Path 1 results (branch `feat/hazard-inputs`).
Unless stated otherwise, numbers are on SensoDat `campaign_11_frenetic` with the
default OOB threshold 0.5.*

This page answers three questions: what we are building, where we stand, and
which paths can bring us closer to the best possible tool.

---

## 1. The final goal

### What the competition asks

The SDC Testing Competition 2027 (ICST 2027, San Sebastián) is about **test
minimization** for self-driving cars tested in simulation. It does **not** mean
running fewer tests. In the words of
[`2027.md`](https://github.com/christianbirchler-org/sdc-testing-competition/blob/main/competitions/2027.md):
*"we minimize the test cases themselves"*.

* A test case is a road: a list of about 197 points (x, y), about 0.9 m apart.
  The car starts at point 0 and drives in the right lane.
* A test **fails** when the car leaves its lane. More than 50 % of the car's
  2 × 2 m box must be outside the 5 m right lane. The simulation stops at that
  moment.
* For each road, our tool answers **one number**: the index of the road point
  nearest to where the car will first leave its lane, or `-1` if the test will
  pass.
* With that answer, a test engineer can simulate only the interesting part of a
  long scenario. That saves expensive simulator time.

### How tools are judged

`2027.md` lists three criteria:

| Criterion | What is measured |
|---|---|
| Time to initialize | `Initialize`: the tool receives already executed tests and may learn from them |
| Time to minimize | `Minimize`: the tool answers one road |
| Accuracy | how well the answer matches where the car really leaves the lane |

No formula, no weighting and no tolerance are published. The official evaluator
prints the observed and estimated index of every test.

**Our reading (team decision, see [competition-rules.md](competition-rules.md)):**
the upstream repository is our only source, and we do not ask the organizers.
Without a stated tolerance, **the closer the answer to the true point, the
better**. So we judge accuracy in two steps:

1. **Right pass/fail decision**: `-1` on a passing road, a road point on a
   failing one.
2. **Distance**: on failures we predicted, how many road points our answer is
   from the true one.

Exact match (only a perfect index counts) stays in every report as the
strictest reading.

### What "winning" means

There is no public leaderboard. Other teams' tools appear only after the
submission deadline. So we cannot measure our rank. We can measure two things:
how far we are above the trivial baselines, and how close we are to the limits
the data allows (section 3).

### Deadlines

| Event | Date (AoE) | Days left |
|---|---|---|
| Tool submission | 15 Jan 2027 | 33 |
| Tool paper | 20 Feb 2027 | 69 |
| Camera-ready paper | 28 Feb 2027 | 77 |

---

## 2. Where we are

### At a glance

| Criterion | Now | Verdict |
|---|---|---|
| Time to initialize | `speed_hazard`: 4.5 s to fit on 866 tests, plus 0.9 s to receive them (official evaluator run) | **Fine.** Not where the competition is decided now. Keep it under about 10 s. |
| Time to minimize | `speed_hazard`: 1.2 ms per road in the tool (`curve_danger`: 0.3 ms); about 8 ms with the evaluator, MongoDB and Docker | **Fine.** A little above our 1 ms aim; the evaluator's own round trip dominates. |
| Accuracy | `speed_hazard`: **72.1 %** right pass/fail decisions over 5 seeds (65.5 % for always `-1`, 70.7 % for `curve_danger`); **7 road points** median distance on the failures found (11 for `curve_danger`) | **This is still the work.** Path 1 cut the distance to our target; pass/fail decisions are the gap now. |

### What is built

* **The tool** (`tool/`): a gRPC server in Docker that implements the official
  `interface_2027.proto` unchanged.
  * It works without internet and runs as a non-root user.
  * It never crashes on bad input: it always answers `-1` or a valid index.
  * It works even if `Initialize` is never called.
* **The official evaluator** runs end to end against our image: `name`,
  `initialize`, `minimize --evaluation`.
* **Our ground truth** reproduces the evaluator's labels exactly, on all 866
  tests, at thresholds 0.5 and 0.25 (`make verify-ground-truth`).
* **An evaluation harness** with three levels:
  * `make eval-local`: in-process, 5-fold cross-validation;
  * `make eval-grpc`: through gRPC, like the evaluator;
  * `make eval-official`: the real evaluator.
* **CI on GitHub Actions** runs lint, tests, stub and lock freshness, the
  offline Docker check, and a weekly check against upstream.
* **Five strategies**, selected with `SDC_STRATEGY` (table below).
* **Experiments** (`experiments/`) that can be rerun, with their results in
  [experiments/README.md](../experiments/README.md).

### Strategies and results

5-fold cross-validation (`make eval-local STRATEGY=<name>`), 866 tests, 299 of
them failing:

| Strategy | Idea | Right pass/fail | Median distance (failures found) | Predicted failures (right) | Exact match |
|---|---|---|---|---|---|
| `never_fails` | always `-1` | 65.5 % | n/a | 0 | 65.5 % |
| `random_point` | random index | 34.5 % | 61 points | 866 (299) | 0.2 % |
| `max_curvature` | sharpest turn, if sharp enough | 43.1 % | 21 points | 718 (262) | 13.3 % |
| `curve_danger` | per-point hazard model on curve shape | 70.6 % | 11 points | 150 (97) | 59.6 % |
| **`speed_hazard`** | `curve_danger` + curvature dynamics + the car's predicted speed into each curve | **73.1 %** | **7 points** | 188 (127) | 58.7 % |

These are seed 42, which is a good seed for `speed_hazard`. Over 5 seeds,
`speed_hazard` makes 72.1 % right decisions against 70.7 % for `curve_danger`,
and its median distance is 7 points in every seed.

The official evaluator trains and tests on the same 866 tests, so its numbers
are slightly optimistic:

| Official evaluator | Right decisions | Median distance | Failures predicted (real) |
|---|---|---|---|
| `curve_danger` | 72.2 % | 10 points | 142 (100) |
| `speed_hazard` | **74.2 %** | **7 points** | 162 (119) |

**How `curve_danger` works:**
1. It splits the road into curves (radius below 60 m).
2. It describes every road point by its curve: sharpness, entry and exit,
   turn angle, straight length before the curve, S-bends, and radius class.
3. A logistic **hazard** model gives the chance that the car first leaves the
   lane at each point.
4. From the hazards come P(fail) and the distribution of the exit point.
5. It predicts a failure when P(fail) reaches a threshold tuned for right
   decisions (0.55 on SensoDat). It then answers the **median** of the
   exit-point distribution, the answer with the smallest expected distance.

**What `speed_hazard` adds** (Path 1, see
[experiments/README.md](../experiments/README.md)):
1. In `Initialize`, it fits a **speed model** on the trajectories: from the
   curvature around a point, the distance the car moves between two recorded
   positions. It is numpy only and explains 82 % of the speed variance on
   unseen roads.
2. It gives the hazard model 10 more inputs at every point: how fast the
   curvature changes (C); the predicted speed and cornering demand (S); and,
   in curves, the entry speed against the radius and the braking needed
   before the apex (E).
3. Everything else is `curve_danger`. Without `Initialize`, it *is*
   `curve_danger` with the built-in model.

> **Not the image default yet.** The Docker image still defaults to
> `max_curvature`, which scores **below** always `-1`. See
> [Open items](#open-items-before-submission).

### What the data has taught us

| # | Fact | Source |
|---|---|---|
| 1 | Two thirds of the roads pass (567 of 866), so "always `-1`" is right 65.5 % of the time. | labels |
| 2 | Every road has a turn tighter than about 25 m, so the tightest radius alone barely separates failing from passing roads (AUC 0.58). | `max_curvature` analysis |
| 3 | The share of curves the car fails in rises as the radius drops: 0.4 % above 35 m, 5 % at 20–25 m, 10 % at 18–20 m, 23–26 % below 18 m. Below about 18 m the radius makes no further difference. | PR #2 |
| 4 | Roads with more curves fail more: 26 % with 2 curves, 40 % with 5. | PR #2 |
| 5 | The car leaves the lane on the **outside** of the curve in 74 % of failures: it goes wide. | exit-point analysis |
| 6 | It leaves about 12 points (11 m) **before** the road leaves the curve's circle, near the apex. It does not leave at the end of the arc. Even when we know which curve fails, no fixed point in the curve locates the exit better than a 9-point median error. | exit-point analysis |
| 7 | **The label itself is fuzzy.** The car is recorded about every 2 m, so between the last sample in lane and the first sample outside, the index jumps 1 point (34 %), 2 points (47 %) or 3 points (15 %). Even a perfect prediction of the crossing hits the exact index only about half of the time. | exit-point analysis |
| 8 | The simulator's own pass/fail verdict (`hasFailed`) differs from the scored label on 73 of 866 tests. We always train on the scored label. | `verify-ground-truth` |
| 9 | At threshold 0.25, 77 % of the roads fail instead of 35 %. Strategies must read the threshold from the settings. | labels |
| 10 | The car's speed is predictable from the road shape alone: R² 0.82 on unseen roads with numpy splines, 0.85 with gradient boosting. Speed into a curve against its radius is what the curve shape alone missed. | Path 1 |
| 11 | The car's lateral position is much less predictable (R² 0.46 to 0.62). As an input it adds nothing at threshold 0.5. | Path 1 |

### The tests we have

#### The dataset: SensoDat `campaign_11_frenetic`

* **866 executed tests** from the Frenetic road generator. BeamNG's autopilot
  drove them with risk factor 1.5 and a maximum speed of 120 km/h, the
  competition's settings.
* Every road has **197 points**, about 0.9 m apart.
* Trajectories have 1–158 car positions, about 0.11 s apart.
* Labels: **299 failing** at threshold 0.5, 663 at 0.25.
* It lives in MongoDB (`make sensodat-up`) and in a 4 MB local cache file used
  by every evaluation command.

#### Automated checks: 130 unit tests (`make test`, about 15 s)

| File | Tests | What it protects |
|---|---|---|
| `test_geometry.py` | 8 | the lane is on the right; OOB fraction and threshold (strictly greater than); nearest-point ties; curvature sign and value |
| `test_ground_truth.py` | 10 | the label rules: in-lane car passes, known exit point, left and right exits, first OOB only, the road-start case, gradual drift at 0.5 and 0.25, valid labels on SensoDat |
| `test_server.py` | 39 | the gRPC contract for every strategy: `Name`, `Minimize` without `Initialize`, empty streams and roads, a failing `fit` (answers `ok=false`, keeps serving), a failing `predict` (answers `-1`), out-of-range answers clamped, large messages |
| `test_strategies.py` | 31 | the registry; every strategy answers a valid index, trained or not; the threshold and median logic of `max_curvature` and `curve_danger`; `speed_hazard` equals `curve_danger` without trajectories and learns from full ones |
| `test_speed_model.py` | 6 | the spline model bends where a line cannot; window statistics stay on the road; speed samples stop at the first OOB; the model learns that the car slows down in curves |
| `test_config_and_cli.py` | 12 | defaults match the competition; environment variables and flags; friendly errors; the in-process self-check |
| `test_metrics.py` | 7 | every metric on a hand-computed example; edge cases; CSV; parsing the official evaluator's output |
| `test_converters.py` | 6 | proto ↔ domain conversion, float32 rounding, point order |
| `test_dataset.py` | 6 | MongoDB document mapping, cache round trip, cross-validation splits |
| `test_repository.py` | 5 | licence copy in `tool/`, the vendored `.proto` matches upstream, stubs import, pinned and locked runtime deps, no MongoDB in the server path |

#### End-to-end checks

| Command | What it proves |
|---|---|
| `make selfcheck` | the server answers `Name`, `Minimize` before and after `Initialize`, and an empty road, in-process |
| `make docker-check-offline` | the image works with `--network none`; gRPC calls from inside the container succeed |
| `make verify-ground-truth` | our labels equal the official evaluator's on every test |
| `make eval-official` | the real evaluator completes `name`, `initialize`, `minimize --evaluation` against the running image |
| CI | all of the above that need no dataset, on every push |

### Open items before submission

| Item | Why it matters | Effort |
|---|---|---|
| Make the final strategy the image default (`DEFAULT_STRATEGY` in `config.py` and `SDC_STRATEGY` in `tool/Dockerfile`) | the image now defaults to `max_curvature`: 43.1 %, below always `-1`. `speed_hazard` is the best candidate. | minutes |
| Push a pre-built image to a registry and link it in `tool/README.md` | required by the submission rules | an hour |
| Final tool name (`TOOL_NAME` in `config.py`) | shown by the evaluator | minutes |
| Licence decision (ours MIT, upstream GPL-3.0) and team names in the README | submission and paper | team |
| Update the PR #2 description on GitHub | it still says the strategy always answers `-1` | minutes |

---

## 3. How far can we go? About "99 %"

"99 % efficiency" can mean three different things, and the data limits each one
differently:

| Meaning | Where we are | Known limit |
|---|---|---|
| 99 % right pass/fail decisions | 72.1 % | **Unknown.** It depends on how much of the outcome the road shape decides. SensoDat has no repeated runs of the same road, so we cannot measure the simulator's own randomness. Our best signal separates roads with AUC 0.75. |
| 99 % of answers within a few points | 15 % within ±5 of all failing tests; median distance 7 on found failures | **Possible in principle at ±2.** The label noise (fact 7) is only 1–3 points. The limit is predicting the car, not the label. |
| 99 % exact index | 0.7 % on failing tests | **Not possible.** The label jumps 1–3 points between car samples, so even a perfect model would hit it only about half of the time. |

So "99 %" is a direction, not a target anyone can reach. In a competition
without a leaderboard, the practical goal is to be **as close as the data
allows**, and closer than the other tools.

**Realistic targets for the submission, to measure progress:**

| Metric (5-fold CV, 5 seeds) | Before Path 1 (`curve_danger`) | Now (`speed_hazard`) | Target 15 Jan |
|---|---|---|---|
| Right pass/fail decisions | 70.7 % | 72.1 % | 75 % or more |
| Pass/fail AUC | 0.725 | 0.753 | 0.78 or more |
| Failures found (recall) | 33 % | 42 %, precision 65 % | 45 % or more, at the same precision (about 65 %) |
| Median distance, failures found | 11 points | **7 points (reached)** | 7 points or less |
| Initialization / answer time | 2.7 s / 0.3 ms | 4.5 s / 1.2 ms | under 10 s / about 1 ms |

---

## 4. Paths forward

### What we already tried (do not repeat)

All of these were cross-validated on SensoDat:

| Idea | Result |
|---|---|
| Tune for exact match | Always answers `-1`: no gain over `never_fails`. |
| "The car leaves at the end of the arc" (exit tangent point) as a feature | No gain: AUC 0.722 → 0.717, ±10 37.5 % → 38.8 % (noise). The exit is about 12 points before the arc end. |
| Gradient boosting on road-level summaries (curve counts, tightest radius, total turn, straights, S-bends) | **Worse** than `curve_danger`: 65.2 % vs 70.9 % right decisions, AUC 0.63 vs 0.73. Summaries lose *where* the danger is. |
| Predicted cornering demand (predicted speed² × curvature) as one score per road | No signal: AUC 0.52. The autopilot slows down for curves, so the planned demand is similar on every road. As per-point inputs to the hazard model it does help (Path 1). |
| Peak of the predicted lateral drift | No signal: AUC 0.54. The model learns the car's *typical* drift; failures are the rare extremes. |
| Path 1: predicted lateral offset as hazard inputs (offset, margins to the lane edges, drift), with three offset models | No gain at threshold 0.5: −0.1 to +0.3 points of right decisions on top of the speed inputs (noise), AUC unchanged; −1.5 points with a gradient boosting offset model fitted in-sample (it overfits the training roads). At 0.25 it shortens the median distance by 2 points but costs 0.6 points of right decisions. |
| Path 1: cross-fitting the speed inputs of the training roads | Not needed: in-sample inputs give the same result, with five fewer fits in `Initialize`. |

**Lesson:** the per-point hazard structure of `curve_danger` is the right
backbone. Better per-point inputs paid off when they came from what the car
*does on average and predictably* (its speed). For the lateral position, the
gains can only come from modelling the **extremes** of the car's behaviour,
not its average.

### Ranked paths

#### Path 1: better per-point inputs for the hazard model (done: `speed_hazard`)

* **Idea:** keep `curve_danger`, and give every road point inputs that describe
  what the car is *doing* there, learned from about 75 thousand car positions
  instead of only 299 failure labels.
* **Result** (5 seeds × 5 folds, all tables in
  [experiments/README.md](../experiments/README.md)):
  * **+1.4 points of right decisions** (70.7 % → 72.1 %), AUC 0.725 → 0.753;
  * **median distance 11 → 7 points**, in every seed;
  * recall 33 % → 42 % at the same precision (65 %);
  * at threshold 0.25 too: +0.5 points, median distance 13 → 9.4.
* **What worked:** the predicted speed and cornering demand (S), the entry
  speed against the curve radius (E), and how fast the curvature changes (C).
* **What did not:** the predicted lateral offset (see "What we already
  tried").
* **Open option:** a gradient boosting speed model (scikit-learn) makes 0.9 more
  right decisions per 100 tests in all 5 seeds. But it has the same AUC, a
  median distance of 8 instead of 7 in 3 of 5 seeds, and a new dependency in
  the image. Decide at the feature freeze, or try a richer numpy speed model
  first.

#### Path 2: model the extremes of the drift, not the average (now the highest priority)

* **Idea:** for every road point, predict the **probability that the car's
  offset leaves the safe band** (more than 2.5 m from the lane centre), instead
  of the expected offset. Use quantile regression or classification on the
  trajectory samples, then feed that probability into the hazard (Path 1) or
  use it directly as the hazard.
* **Why:** fact 6, the drift probe and Path 1 (fact 11) show the average is
  predictable but useless as an input; the failures are the tail. Pass/fail
  decisions are now the gap to the targets, and this is the path aimed at
  them.
* **Start from:** the offset model and the O inputs in
  `experiments/path1_hazard_inputs.py`.
* **Effort:** 3–5 days.

#### Path 3: a dedicated "where" model inside the failing curve

* **Idea:** once a failure is predicted, choose the point with a second model
  trained only on failing curves. Inputs: curve entry, apex, arc end, radius,
  predicted entry speed. The target is the offset of the exit from the apex.
  Answer the median of its distribution.
* **Why:** the distance is the second half of the score. With a known curve
  and no model, the best fixed point gives 9 points. Path 1 brought the hazard
  model's median to 7, so this path now has less to win: only 28 % of the
  failing tests are answered within ±10 points.
* **Measure:** median distance on found failures; within ±5 and ±10.
* **Effort:** 2–3 days. Lower priority than Paths 2 and 4.

#### Path 4: more training data

* **Idea:** SensoDat has about 70 collections (other generators and campaigns).
  Use the ones run with the same autopilot settings (risk factor 1.5,
  120 km/h) to pre-train the built-in model and as extra training data.
* **Why:** 299 failures is a small training set. The organizers will also
  evaluate on "a dataset of test cases for BeamNG" that may come from other
  generators, so training on several generators guards against surprises.
* **Caution:** check each collection's settings first. Measure on
  `campaign_11_frenetic` with cross-validation, and also train on one generator
  and test on another.
* **Effort:** 2–3 days (download, check, export a cache per collection).

#### Path 5: robustness and stability (cheap, do before the freeze)

* **Bagging:** average the hazards of several models fitted on resampled
  training sets. This gives more stable decisions near the threshold.
* **Threshold 0.25:** the organizers may use it. Check that the tuned P(fail)
  threshold and the built-in model still behave (`ARGS="--oob-threshold 0.25"`).
* **No `Initialize`:** keep the built-in weights current, and regenerate them
  with `uv run python -m sdc_minimizer.strategies.curve_danger` after every
  model change. `speed_hazard` has no built-in speed model: without
  `Initialize` it answers with `curve_danger`'s built-in model.
* **Effort:** 1–2 days.

### Suggested plan until 15 January 2027

| Week | Focus |
|---|---|
| 13 Dec | **Done:** Path 1, shipped as `speed_hazard`. |
| 14–20 Dec | Image default (`speed_hazard`, after review). Path 2 (drift extremes). Keep whatever improves CV. |
| 21–27 Dec | Path 4 (more data), starting with the download and the settings check. |
| 28 Dec – 3 Jan | Gradient boosting speed model or a richer numpy one (Path 1 open option). Path 3 (where model) if time allows. |
| 4–10 Jan | Path 5. Feature freeze, regenerate built-in weights, final CV and official run. |
| 11–15 Jan | Submission: final name, pre-built image, offline check, pull request to the competition repository. |

After the submission, the same numbers and lessons feed the tool paper
(20 Feb).

---

## 5. Reproduce the numbers on this page

```bash
make sensodat-up                                  # once: data into MongoDB + local cache
make eval-local STRATEGY=speed_hazard             # 5-fold CV; also never_fails, random_point, max_curvature, curve_danger
make eval-local STRATEGY=speed_hazard ARGS="--oob-threshold 0.25"
make docker-build && make docker-run STRATEGY=speed_hazard
make eval-official                                # second terminal: the official evaluator
make verify-ground-truth                          # our labels vs the evaluator's
make test && make lint
uv run python experiments/path1_hazard_inputs.py --part hazard   # Path 1, about 5 minutes
```

Path 1 is in `experiments/`, with every command and table in
[experiments/README.md](../experiments/README.md). The older probes behind
"What the data has taught us" and "What we already tried" (exit point, arc
features, road-level boosting, cornering demand, lateral drift) were one-off
scripts and are not in the repository yet.
