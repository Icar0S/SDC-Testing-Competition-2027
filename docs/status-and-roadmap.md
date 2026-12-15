# Status and roadmap

*Em português: [status-and-roadmap.pt-BR.md](status-and-roadmap.pt-BR.md). Both
versions say the same thing; update them together.*

*Last updated: 2026-12-14, after Path 6 (failures at the road start) and with
`speed_hazard` as the image default (branch `feat/hazard-inputs`). Unless
stated otherwise, numbers are on SensoDat `campaign_11_frenetic` with the
default OOB threshold 0.5.*

This page answers three questions: what we are building, where we stand, and
which next steps can bring us closest to the best possible tool.

## In short

* **Now:** `speed_hazard` makes **72.9 %** right pass/fail decisions (always
  `-1`: 65.5 %). On the failures it finds, its answer is a median of **7 road
  points** from the true one. It is the Docker image's default now, and the
  official evaluator gives it **75.4 %**.
* **Done on 14 Dec:** the image default (it was `max_curvature`, 43.1 %), and
  Path 6: a check for cars that start outside the evaluator's lane, and an
  input for roads that pass just behind their start. +0.85 points of right
  decisions; failing tests answered within ±10 points: 28.2 % → 32.6 %.
* **The gap is the pass/fail decision.** Of the 235 wrong decisions per 866
  tests, 160 are failures we miss. A third of those look safe to the model
  (P(fail) below 0.25).
* **Best next steps, in order** (details in [section 4](#4-next-steps)):
  1. add a physics speed profile to the speed model (1–2 days: as accurate as
     gradient boosting, without its dependency);
  2. more training data, if SensoDat has collections with the same settings
     (the AUC still grows by about 0.015 each time the data doubles);
  3. a more stable decision threshold, and the other robustness checks, before
     the freeze. Path 6 showed the cost again: refitting the model flips up
     to 35 borderline decisions per seed.
* **Demoted:** Path 2 (drift extremes). Its cheapest version failed, so it is
  now a one-day probe after the steps above.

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

| Event | Date (AoE) | Days left (from 14 Dec) |
|---|---|---|
| Tool submission | 15 Jan 2027 | 32 |
| Tool paper | 20 Feb 2027 | 68 |
| Camera-ready paper | 28 Feb 2027 | 76 |

---

## 2. Where we are

### At a glance

| Criterion | Now | Verdict |
|---|---|---|
| Time to initialize | `speed_hazard`: about 6 s to receive and fit 866 tests (official evaluator run) | **Fine.** Not where the competition is decided now. Keep it under about 10 s. |
| Time to minimize | `speed_hazard`: 1.5 to 1.8 ms per road in the tool, depending on the day (`curve_danger`: 0.4 to 0.7 ms); Path 6 added 0.3 ms. About 8 ms with the evaluator, MongoDB and Docker. | **Fine.** Above our 1 ms aim, but the evaluator's own round trip dominates. |
| Accuracy | `speed_hazard`: **72.9 %** right pass/fail decisions over 5 seeds (65.5 % for always `-1`, 71.5 % for `curve_danger`); **7 road points** median distance on the failures found (10 for `curve_danger`) | **This is still the work.** Paths 1 and 6 cut the distance to our target; pass/fail decisions are the gap now. |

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
| `curve_danger` | per-point hazard model on curve shape, after a road-start check | 71.6 % | 10 points | 159 (106) | 60.0 % |
| **`speed_hazard`** | `curve_danger` + curvature dynamics + the car's predicted speed into each curve + roads that pass just behind their start | **72.7 %** | **6.5 points** | 209 (136) | 58.3 % |

These are seed 42. Over 5 seeds, `speed_hazard` makes 72.9 % right decisions
against 71.5 % for `curve_danger`, and its median distance is 6.5 to 7 points
in every seed. Before Path 6, seed 42 was a lucky seed (73.1 % against a mean
of 72.1 %); now it is a little below the mean.

The official evaluator trains and tests on the same 866 tests, so its numbers
are slightly optimistic:

| Official evaluator | Right decisions | Median distance | Failures predicted (real) |
|---|---|---|---|
| `curve_danger` | 72.7 % | 10 points | 157 (110) |
| `speed_hazard` | **75.4 %** | **6 points** | 186 (136) |

Before Path 6 they made 72.2 % and 74.2 %.

**How `curve_danger` works:**
1. It splits the road into curves (radius below 60 m).
2. It describes every road point by its curve: sharpness, entry and exit,
   turn angle, straight length before the curve, S-bends, and radius class.
3. A logistic **hazard** model gives the chance that the car first leaves the
   lane at each point.
4. From the hazards come P(fail) and the distribution of the exit point.
5. It predicts a failure when P(fail) reaches a threshold tuned for right
   decisions (about 0.54 on all of SensoDat). It then answers the **median**
   of the exit-point distribution, the answer with the smallest expected
   distance.
6. Before all that, it checks whether the car starts outside the evaluator's
   lane polygon (Path 6). If so, it answers the road point nearest to the
   car's start, and the hazard model never learns from that road.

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
3. Path 6 adds input R at road point 0: 1 when a later part of the road
   passes within 5 m of the point 5 m behind the start, where the car
   sometimes rolls back off the start.
4. Everything else is `curve_danger`. Without `Initialize`, it *is*
   `curve_danger` with the built-in model.

> **The image default** since 14 December (`SDC_STRATEGY=speed_hazard` in
> `tool/Dockerfile`).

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
| 12 | **10 of the 299 failures are at the road start** (points 0–2). In 4 of them, plus one labelled 196, a later part of the road runs back over the start, and the evaluator's lane polygon (a one-sided buffer) leaves out the start of the lane: the car starts out of bounds. In the other 6, the car rolls 2.6–2.9 m back, behind the first road point, and never drives off; on all 6, a later part of the road passes just behind the start. Path 6 handles both. Five other roads share their first 30 points with some of these, but do not come back to the start: all five pass. | probes: `road-start`, `twins`; Path 6 |
| 13 | **No two roads are alike.** For every road, the closest other road differs in curvature by about 0.02 1/m or more somewhere (median 0.037 1/m). So SensoDat cannot measure the simulator's own randomness. | probe: `twins` |
| 14 | **The model still learns from more data.** With 173, 346, 520 and 693 training roads, the AUC is 0.722, 0.739, 0.748 and 0.753: about +0.015 each time the data doubles. | probe: `learning-curve` |
| 15 | **Near misses are a different event.** P(fail) learned from the labels at threshold 0.25 or 0.1 ranks the 0.5 failures worse than the 0.5 labels do (AUC 0.65 and 0.58, against 0.75). | probe: `near-miss` |
| 16 | A simple physics speed profile (a curvature speed limit, braking before curves, acceleration after them) is weak alone (R² 0.31), but as one more input it lifts the numpy speed model from 0.816 to 0.842, close to gradient boosting (0.847). | probe: `physics-speed` |

The probes are in
[`experiments/next_steps_probes.py`](../experiments/next_steps_probes.py), with
their results in [experiments/README.md](../experiments/README.md).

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

#### Automated checks: 144 unit tests (`make test`, about 15 s)

| File | Tests | What it protects |
|---|---|---|
| `test_geometry.py` | 8 | the lane is on the right; OOB fraction and threshold (strictly greater than); nearest-point ties; curvature sign and value |
| `test_ground_truth.py` | 10 | the label rules: in-lane car passes, known exit point, left and right exits, first OOB only, the road-start case, gradual drift at 0.5 and 0.25, valid labels on SensoDat |
| `test_server.py` | 39 | the gRPC contract for every strategy: `Name`, `Minimize` without `Initialize`, empty streams and roads, a failing `fit` (answers `ok=false`, keeps serving), a failing `predict` (answers `-1`), out-of-range answers clamped, large messages |
| `test_strategies.py` | 31 | the registry; every strategy answers a valid index, trained or not; the threshold and median logic of `max_curvature` and `curve_danger`; `speed_hazard` equals `curve_danger` without trajectories and learns from full ones |
| `test_speed_model.py` | 6 | the spline model bends where a line cannot; window statistics stay on the road; speed samples stop at the first OOB; the model learns that the car slows down in curves |
| `test_road_start.py` | 13 | a road that runs back over its start puts the car outside the lane, and the answer equals the official label; the OOB threshold; which roads pass behind their start; strategies answer such roads without training and leave them out of `fit`; `speed_hazard` learns from `Initialize` whether cars roll back there |
| `test_config_and_cli.py` | 12 | defaults match the competition; environment variables and flags; friendly errors; the in-process self-check |
| `test_metrics.py` | 7 | every metric on a hand-computed example; edge cases; CSV; parsing the official evaluator's output |
| `test_converters.py` | 6 | proto ↔ domain conversion, float32 rounding, point order |
| `test_dataset.py` | 6 | MongoDB document mapping, cache round trip, cross-validation splits |
| `test_repository.py` | 6 | licence copy in `tool/`, the vendored `.proto` matches upstream, stubs import, pinned and locked runtime deps, no MongoDB in the server path, one default strategy in `config.py`, `tool/Dockerfile`, the `Makefile` and `tool/README.md` |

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
| Push a pre-built image to a registry and link it in `tool/README.md` | required by the submission rules | an hour |
| Final tool name (`TOOL_NAME` in `config.py`) | shown by the evaluator | minutes |
| Licence decision (ours MIT, upstream GPL-3.0) and team names in the README | submission and paper | team |
| Update the PR #2 description on GitHub | it is merged, but its description still says the strategy always answers `-1` (cosmetic) | minutes |

---

## 3. How far can we go? About "99 %"

"99 % efficiency" can mean three different things, and the data limits each one
differently:

| Meaning | Where we are | Known limit |
|---|---|---|
| 99 % right pass/fail decisions | 72.9 % | **Unknown.** It depends on how much of the outcome the road shape decides. SensoDat has no repeated runs and no two roads alike (fact 13), so we cannot measure the simulator's own randomness. Our best signal separates roads with AUC 0.75, and it still grows with more data (fact 14). |
| 99 % of answers within a few points | 19.2 % of all failing tests within ±5 (41 % of the failures we find); median distance 7 on found failures | **Possible in principle at ±2.** The label noise (fact 7) is only 1–3 points. The limit is predicting the car, not the label. |
| 99 % exact index | 3.7 % on failing tests, mostly the start failures | **Not possible.** The label jumps 1–3 points between car samples, so even a perfect model would hit it only about half of the time. |

So "99 %" is a direction, not a target anyone can reach. In a competition
without a leaderboard, the practical goal is to be **as close as the data
allows**, and closer than the other tools.

**Realistic targets for the submission, to measure progress:**

| Metric (5-fold CV, 5 seeds) | Before Path 1 (`curve_danger`) | Now (`speed_hazard`, after Path 6) | Target 15 Jan |
|---|---|---|---|
| Right pass/fail decisions | 70.7 % | 72.9 % | 75 % or more |
| Pass/fail AUC | 0.725 | 0.766 | 0.78 or more |
| Failures found (recall) | 33 % | **47 %, precision 65 % (reached)** | 45 % or more, at the same precision (about 65 %) |
| Median distance, failures found | 11 points | **7 points (reached)** | 7 points or less |
| Failing tests answered within ±10 points | 15.5 % | 32.6 % | 35 % or more |
| Initialization / answer time | 2.7 s / 0.3 ms | 6 to 7 s / 1.5 to 1.8 ms | under 10 s / about 1 ms |

With Path 6 done, the expected gains of the remaining steps in section 4 add
up to about 74.5–75 % right decisions. So the 75 % target still needs every
step to deliver.

---

## 4. Next steps

### What the new probes say about `speed_hazard`'s mistakes

5 seeds × 5 folds, per 866 tests (`next_steps_probes.py --part mistakes`),
before Path 6. After Path 6 there are 235 wrong decisions (160 missed
failures, 75 false alarms), and 41 % of the failures found are within ±5
points.

| Question | Answer | What it means |
|---|---|---|
| Which mistakes are left? | 242 wrong decisions: **174 missed failures**, 68 false alarms | Most of the gap is failures the model does not see coming. |
| Are they close calls? | 74 of the 242 are within 0.1 of the threshold. But 60 of the 174 missed failures have P(fail) below 0.25. | A better ranking flips some close calls. A third of the misses need information the inputs do not have yet. |
| Is the threshold right? | The tuned threshold varies from 0.46 to 0.57 between folds. A fixed 0.5 gives 72.6 % (better in 4 of 5 seeds, not in all). Even the best threshold chosen on the test roads themselves gives only 73.0 %. | The threshold costs at most 0.9 points. Make it more stable (Path 5), but do not expect more. |
| Are the probabilities honest? | Yes, within about 0.05 in most bins. The top bin is overconfident: 0.82 predicted, 0.72 observed. | A fixed 0.5 threshold is a sound default. |
| How far off are the failures we find? | 14 % within ±2 points, 37 % within ±5, 67 % within ±10, and 17 % more than 20 points off. Answers are early a little more often than late (56 %). | The far misses are mostly the wrong curve. ±2 is about the label's own noise (fact 7). |
| Would perfect decisions make the distance worse? | Answering every failing road: median distance 10, 54 % within ±10. The missed failures alone: median 12. | The failures we miss are not much harder to locate. |
| What if we predicted more failures? | P(fail) ≥ 0.4 instead of 0.5: 55 % of failures found instead of 43 %, and 34 % of failing tests within ±10 instead of 29 %, but 2.2 fewer right decisions per 100 tests. | A one-line switch, if the organizers ever weigh the distance above the decision. Our reading keeps the decision first. |

### The best next steps, ranked

Done on 14 Dec: `speed_hazard` as the image default, and Path 6 (details
below). The rest, ranked by expected gain for the effort, with what we already
measured:

| # | Step | Evidence so far | Expected gain | Effort | Risk |
|---|---|---|---|---|---|
| 1 | **Path 7: a physics speed profile in the speed model** | fact 16; a gradient boosting speed model gave +0.9 points of right decisions, in all 5 seeds | +0.5 to +0.9 points of right decisions, numpy only | 1–2 days | low to medium |
| 2 | **Path 4: more training data** | fact 14: +0.015 AUC each time the data doubles | about +0.01 AUC and +1 point of right decisions, if collections with the same settings exist | 2–3 days, after a half-day settings check | medium |
| 3 | **Path 5: robustness and a stable threshold** | the threshold costs up to 0.9 points; Path 6's refits flipped 7 to 35 borderline decisions per seed | +0.3 to +0.5 points, and fewer surprises | 1–2 days | low |
| 4 | **Path 2: extremes of the drift** | the average offset adds nothing (fact 11); near misses rank failures worse (fact 15) | unknown | 1-day probe first; 3–5 days if it passes | high |
| 5 | **Path 3: a "where" model inside the failing curve** | 15 % of found failures are more than 20 points off; 41 % within ±5 | more answers within ±5 | 2–3 days | medium |

### What we will not do

* **Memorize the `Initialize` roads.** The official flow initializes and
  evaluates on the same collection
  ([competition-rules.md](competition-rules.md), observation 2). A lookup table
  of the roads seen in `Initialize` would score almost perfectly there. We will
  not build one: it predicts nothing, the final evaluation may use other tests,
  and we could not defend it in the tool paper. Our models only keep fitted
  weights, never roads.
* **Tune for exact match** (see "What we already tried"): it always answers
  `-1`.

### The steps in detail

#### Path 7: a physics speed profile in the speed model (1–2 days)

* **Idea:** compute for every road a classic speed profile, as racing-line
  tools do. Take a speed limit from the curvature (lateral acceleration). Add
  braking before curves and acceleration out of them, starting from rest. Give
  it to the spline speed model as one more input.
* **Why:** fact 16. With it, the numpy model predicts the speed almost as well
  as gradient boosting (R² 0.842 against 0.847). Gradient boosting's speed made
  0.9 more right decisions per 100 tests in all 5 seeds (Path 1), with the same
  AUC and a median distance of 8 instead of 7 in 3 of the 5 seeds. This gets
  that accuracy without adding scikit-learn to the image. The profile has
  physical parameters, so it should also hold up better on roads from other
  generators.
* **Measure:** paired 5-seed CV against `speed_hazard`. Keep it if the right
  decisions go up in at least 4 of 5 seeds and the AUC does not drop.
* **Start from:** `--part physics-speed`. Its fit is a crude coordinate
  search; a better optimizer and a longer smoothing window (it hit the
  15-point limit) should make the profile stronger on its own.

#### Path 4: more training data (2–3 days)

* **Idea:** SensoDat has about 70 collections (other generators and campaigns).
  Use the ones run with the same autopilot settings (risk factor 1.5,
  120 km/h). Ship them in the image as extra training data and for the
  built-in model.
* **Why:** fact 14. The model is still data-hungry: the AUC rose 0.015 per
  doubling from 173 to 693 roads. Doubling the data again could add about
  0.01 AUC and 1 point of right decisions. Learning curves flatten, so this
  is an upper estimate. The organizers will also evaluate on "a dataset of
  test cases for BeamNG" that may come from other generators, so training on
  several generators guards against surprises.
* **First, half a day:** list the collections and check their settings. Stop
  here if none match.
* **Caution:** measure on `campaign_11_frenetic` with cross-validation, and
  also train on one generator and test on another. Ship fitted weights or
  training data, never a lookup of roads (see "What we will not do"). Say in
  the paper which collections the tool saw.

#### Path 5: robustness and stability (1–2 days, before the freeze)

* **The decision threshold:** tune it on out-of-fold P(fail) inside
  `Initialize`, or fix it at 0.5, the right rule for honest probabilities.
  Measure paired over 5 seeds (fixed 0.5 helped `speed_hazard` in 4 of 5 seeds
  but hurt `curve_danger`).
* **Bagging:** average the hazards of several models fitted on resampled
  training sets. This gives more stable decisions near the threshold.
* **Threshold 0.25:** the organizers may use it. Check that the tuned P(fail)
  threshold and the built-in model still behave (`ARGS="--oob-threshold 0.25"`).
  At 0.25 the failures sit earlier on the road, and near misses behave
  differently (fact 15). Path 6 is already checked there: right decisions do
  not change, and 2.1 points more failing tests are answered within ±10.
* **No `Initialize`:** keep the built-in weights current, and regenerate them
  with `uv run python -m sdc_minimizer.strategies.curve_danger` after every
  model change (done for Path 6). `speed_hazard` has no built-in speed model:
  without `Initialize` it answers with `curve_danger`'s built-in model. The
  road-start check needs no `Initialize`; input R does. Path 7 should get a
  built-in default.

#### Path 2: model the extremes of the drift, not the average (now a probe)

* **Idea:** learn from how close the car came to leaving the lane in every
  curve it drove through: the smallest margin to the lane edge per curve.
  Thousands of curves give that number, against only 299 failures. Feed the
  predicted margin into the hazard model.
* **What failed already:** the predicted average offset (Path 1, fact 11), and
  the cheapest version of this idea: labels at a lower OOB threshold (fact 15).
  Those near misses happen in other places than the real failures. With a
  threshold, every road is also cut at its first near miss; the per-curve
  margin keeps the whole trajectory up to the real failure.
* **Probe first (one day):** predict the per-curve margin on unseen roads. Go on
  only if the road's predicted smallest margin, added to `speed_hazard`'s
  score, raises the AUC by at least 0.01.
* **Start from:** the offset model and the O inputs in
  `experiments/path1_hazard_inputs.py`.

#### Path 3: a dedicated "where" model inside the failing curve (2–3 days)

* **Idea:** once a failure is predicted, choose the point with a second model
  trained only on failing curves. Inputs: curve entry, apex, arc end, radius,
  predicted entry speed. The target is the offset of the exit from the apex.
  Answer the median of its distribution.
* **Why:** the median distance has reached its target, but only 41 % of the
  failures we find are answered within ±5 points. 15 % are more than 20 points
  off, usually in the wrong curve. A stated tolerance of a few points would
  make this matter.
* **Measure:** within ±5 and ±10 on found failures, and the median distance.

#### Path 6: failures at the road start (done)

* **Result** (5 seeds × 5 folds; tables in
  [experiments/README.md](../experiments/README.md#path-6-failures-at-the-road-start)):
  +0.85 points of right decisions (72.06 % → 72.91 %, better in 4 of 5
  seeds), AUC 0.753 → 0.766, failing tests answered within ±10 points
  28.2 % → 32.6 % (all 5 seeds), and all 10 start failures found. Official
  evaluator: 74.2 % → 75.4 %.
* **What shipped** ([`road_start.py`](../tool/src/sdc_minimizer/road_start.py)):
  * a check before the hazard model, in `curve_danger` and so in
    `speed_hazard`: if the car's start position is outside the evaluator's
    lane polygon, answer the road point nearest to it. It needs no model and no
    `Initialize`, and it flags the same 5 roads for any start from 2.3 to 5 m
    into the road. The hazard model no longer learns from those roads.
  * input R of `speed_hazard`: 1 at road point 0 when a later part of the road
    passes within 5 m of the point 5 m behind the start. 13 roads do that; on 6
    of them the car rolls back off the start. The hazard model learns how often
    from `Initialize`.
* **Honest estimate:** we defined input R after looking at the data. With its
  two distances chosen inside each training fold instead, the gain is +0.83
  points, not +0.85. The probe's coarser rule, "comes back within 10 m",
  costs right decisions: it raises P(fail) on 9 roads that pass.
* **At threshold 0.25:** the check flags the same 5 roads, and the same 10
  failures are at the start. Right decisions do not change (+0.19 points,
  noise); failing tests answered within ±10 go up by 2.1 points, in all 5
  seeds.
* **Cost:** 0.13 ms per answer for the check (the lane polygon is built only
  for the 4 % of roads that come back near their start) and 0.05 ms for input
  R.
* **Left open:** why the car rolls back. The polygon effect is the evaluator's
  own geometry, so it holds on any dataset the evaluator scores. The roll-back
  may be specific to BeamNG; input R lets `Initialize` decide how much it
  matters.

#### Path 1: better per-point inputs for the hazard model (done: `speed_hazard`)

* **Result** (5 seeds × 5 folds, all tables in
  [experiments/README.md](../experiments/README.md)): +1.4 points of right
  decisions (70.7 % → 72.1 %), AUC 0.725 → 0.753, median distance 11 → 7 points
  in every seed, recall 33 % → 42 % at the same precision (65 %). At threshold
  0.25 too: +0.5 points, median distance 13 → 9.4.
* **What worked:** the predicted speed and cornering demand (S), the entry
  speed against the curve radius (E), and how fast the curvature changes (C).
* **Follow-up:** Path 7 is the numpy route to what the gradient boosting speed
  model gave. Gradient boosting stays the fallback if Path 7 falls short.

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
| Near misses: P(fail) learned from labels at OOB threshold 0.25 or 0.1, alone or added to the 0.5 score | **Worse:** AUC 0.65 and 0.58 alone; 0.71 added to the 0.5 score, against 0.75 for the 0.5 score alone. |
| Path 6: an input for roads that come back within 10 m of their start (road points 0–10 against points 40 and later) | **Worse** than the road-start check alone: −0.9 points of right decisions. It raises P(fail) on all 17 such roads, and 9 of them pass. The narrower input R (roads that pass just behind the start) is what shipped. |

**Lesson:** the per-point hazard structure of `curve_danger` is the right
backbone. Better per-point inputs paid off when they came from what the car
*does on average and predictably* (its speed). For the lateral position, the
gains can only come from modelling the **extremes** of the car's behaviour,
not its average, and near misses are not simply small failures.

### Suggested plan until 15 January 2027

| Week | Focus |
|---|---|
| 13 Dec | **Done:** Path 1, shipped as `speed_hazard`. Probes for the next steps. |
| 14–20 Dec | **Done:** `speed_hazard` as the image default; Path 6 (road start). **Next:** Path 7 (physics speed profile). |
| 21–27 Dec | Path 4: the settings check first, then training with the extra collections if any match. |
| 28 Dec – 3 Jan | Path 5 (threshold, bagging, 0.25, built-in weights). Path 2 probe (one day): go or stop. |
| 4–10 Jan | Path 3 if time allows. Feature freeze, regenerate built-in weights, final CV and official run. |
| 11–15 Jan | Submission: final name, pre-built image, offline check, pull request to the competition repository. |

After the submission, the same numbers and lessons feed the tool paper
(20 Feb).

---

## 5. Reproduce the numbers on this page

```bash
make sensodat-up                                  # once: data into MongoDB + local cache
make eval-local STRATEGY=speed_hazard             # 5-fold CV; also never_fails, random_point, max_curvature, curve_danger
make eval-local STRATEGY=speed_hazard ARGS="--oob-threshold 0.25"
make docker-build && make docker-run              # the image's default strategy is speed_hazard
make eval-official                                # second terminal: the official evaluator
make verify-ground-truth                          # our labels vs the evaluator's
make test && make lint
uv run python experiments/path1_hazard_inputs.py --part hazard   # Path 1, about 5 minutes
uv run python experiments/path6_road_start.py                    # Path 6, about 15 minutes
uv run python experiments/next_steps_probes.py --part records    # then --part mistakes, road-start, learning-curve, ...
```

Paths 1 and 6 and the probes for the next steps are in `experiments/`, with
every command and table in [experiments/README.md](../experiments/README.md).
The older probes behind facts 2–7 and the first rows of "What we already tried"
(exit point, arc features, road-level boosting, cornering demand, lateral
drift) were one-off scripts and are not in the repository yet.
