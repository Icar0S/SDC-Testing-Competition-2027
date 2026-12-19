# Status and roadmap

*Em português: [status-and-roadmap.pt-BR.md](status-and-roadmap.pt-BR.md). Both
versions say the same thing; update them together.*

*Last updated: 2026-12-17, with Path 8, a convolutional hazard model, on the
branch `feat/sequence-model` (experiments only, nothing shipped), and the
tool's name, CurveCut, its image on ghcr.io (`v1.0.1`), its licence, GPL-3.0,
and its authors (open items, section 2). The rest is as of 2026-12-15, with
everything on `main` after PR #8, which brought Path 4 and a probe of
Path 2. Unless stated otherwise, numbers are on SensoDat
`campaign_11_frenetic` with the default OOB threshold 0.5.*

This page answers three questions: what we are building, where we stand, and
which next steps can bring us closest to the best possible tool.

## In short

* **Now:** `speed_hazard` makes **73.4 %** right pass/fail decisions (always
  `-1`: 65.5 %). On the failures it finds, its answer is a median of **6.6
  road points** from the true one. It is the Docker image's default.
* **Done on 14 Dec (PRs #6 and #5, now on `main`):**
  * the image default (it was `max_curvature`, 43.1 %), and Path 6, the road
    start: +0.85 points of right decisions;
  * Path 7, a physics speed profile in the speed model: the speed model is now
    as accurate as gradient boosting, and the AUC goes up in every seed, but
    the right decisions do not. Not shipped; the code stays, off by default;
  * the first step of Path 5, the pass/fail threshold: `speed_hazard` now
    predicts a failure where its training roads fail half of the time (a
    calibration), instead of tuning the threshold for the most right
    decisions on them. +0.53 points of right decisions at OOB threshold 0.5,
    +0.32 at 0.25, better in 4 of 5 seeds each. The official evaluator, which
    scores the training roads, gives 75.1 % instead of 75.4 %.
* **The gap is still the pass/fail decision.** Of the 230 wrong decisions per
  866 tests, 163 are failures we miss. A third of those look safe to the model
  (P(fail) below 0.25).
* **New on 15 Dec, Path 4 (experiments, not shipped):** SensoDat has 34 more
  collections run with the competition's settings, 30,662 tests, none of them
  one of our roads. `speed_hazard`'s logistic model cannot use them; gradient
  boosting can. A gradient boosting hazard model trained beforehand on the
  18,168 roads of the Frenetic collections, never on ours, makes **78.5 %**
  right decisions (+5.1 points, better in all 5 seeds), AUC 0.84, with a median
  distance of **3.0** points and 60 % of the failing tests answered within ±10.
* **New on 17 Dec, Path 8 (experiments, not shipped):** a small convolutional
  network that reads the whole road, with the same per-point inputs and the
  same hazard likelihood, trained on Path 4's roads (all 34 collections, each
  road flagged with its generator) and never on ours. It ranks our roads with
  **AUC 0.864**, against 0.840 for the best boosted model. Averaged with Path
  4's ensemble it makes **79.1–80.0 %** right decisions with the shipped
  threshold rule, depending on the blend weight (better than Path 4's best in
  every seed; 78.9–79.8 % with the other two rules), with a median distance of
  **2** points.
* **80 % is in reach, not yet sure.** With 35 % failing tests, 80 % right
  decisions needs an AUC of about 0.865, and Path 8 has 0.864–0.865. But the
  threshold, chosen on 693 training roads, now costs 0.4 to 1.6 points: even
  the best threshold chosen on all test roads at once gives Path 8 only
  80.3–80.7 %. A sure 80 % in every seed needs a steadier threshold or a still
  better ranking. A probe of Path 2 (the car's margin to the lane edge) did
  not add to Path 4's best model.
* **Best next steps, in order** (details in [section 4](#4-next-steps)):
  1. ship a pre-trained model, now Path 8's networks (alone, or averaged with
     Path 4's ensemble): team decisions first (what the rules allow, which
     roads, how much answer time; the licence is settled), then a fast numpy
     forward pass, so the image needs no PyTorch;
  2. toward a sure 80 %: a steadier threshold, or a still better ranking;
  3. the rest of Path 5 before the freeze: the built-in model and threshold.
* **Settled:** Path 2 (drift extremes) stops after its probe. The gradient
  boosting speed model of Path 7 made Path 4's model worse.

## Our progress so far

All of this but the last row is on `main` (PRs #1 to #8); the last two rows
are experiments, not shipped in the image (the last is on a branch). The repository started on 10 Dec.
The numbers are 5-fold cross-validation over 5 seeds at OOB threshold 0.5, for
the best strategy of each stage (`curve_danger` in the base, `speed_hazard`
after it). The official evaluator trains and tests on the same 866 tests, so
its numbers are slightly optimistic.

| Merged | PR | What it brought | Right decisions | Median distance | Failing tests within ±10 | Official evaluator |
|---|---|---|---|---|---|---|
| 13 Dec | #1–#3 | The base: the gRPC server in Docker, the exact ground truth, the local and official evaluation, CI, and `curve_danger` | 70.7 % | 11 points | 15.5 % | 72.2 % |
| 13 Dec | #4 | Path 1: `speed_hazard`, with the car's predicted speed | 72.1 % | 7 points | 28.2 % | 74.2 % |
| 14 Dec | #6 | `speed_hazard` as the image default; the probes and this roadmap; Path 6, the road start | 72.9 % | 6.8 points | 32.6 % | 75.4 % |
| 14 Dec | #5 | Path 5's first step: the calibrated threshold; Path 7, the physics profile (not shipped) | **73.4 %** | **6.6 points** | 32.3 % | 75.1 % |
| 15 Dec | #8 | *Path 4: a gradient boosting hazard model pre-trained on the other Frenetic collections (candidate, not shipped)* | *78.5 %* | *3.0 points* | *59.7 %* | *not run* |
| *not merged* | *branch* | *Path 8: a convolutional hazard model pre-trained on all 34 collections, averaged with Path 4's ensemble (candidate, not shipped)* | *79.1–80.0 %* | *2 points* | *59–60 %* | *not run* |

* **Since the base:** +2.8 points of right decisions, the median distance down
  from 11 to 6.6 points, and the failing tests answered within ±10 points
  doubled (15.5 % → 32.3 %). Path 4's candidate would add 5.1 more points, Path 8's 5.7 to 6.6.
* **Until PR #6, the image answered with `max_curvature`** (43.1 % right
  decisions, below always `-1`). Since then it answers with `speed_hazard`.
* **Target for 15 Jan:** 75 % right decisions (section 3). The candidates of
  Paths 4 and 8 pass it once shipped; our stretch goal, 80 %, is within Path
  8's range, but not in every seed.

The paths of the roadmap:

| Path | Status |
|---|---|
| 1. Better per-point inputs (the car's speed) | **Done and shipped** (PR #4) |
| 2. Extremes of the lateral drift | Probed with Path 4's roads: **stopped** (no gain on top of Path 4's best model) |
| 3. A model of "where" inside the failing curve | Open, if time allows |
| 4. More training data | **Done** (PR #8, in `experiments/`): a pre-trained gradient boosting hazard model, +5.1 points. **Not shipped yet:** team decisions first |
| 5. Robustness and stability | First step, the threshold: **done and shipped** (PR #5). The built-in model remains; bagging only if `speed_hazard` stays |
| 6. Failures at the road start | **Done and shipped** (PR #6) |
| 7. A physics speed profile | Done, **not shipped** (PR #5): it stays in the code, off. The gradient boosting speed model it tried to match is dropped (it made Path 4's model worse) |
| 8. A convolutional hazard model that reads the whole road | **Done** (branch `feat/sequence-model`): AUC 0.864, 79.1–80.0 % right decisions with Path 4's ensemble. **Not shipped yet:** team decisions first |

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
| Time to minimize | `speed_hazard`: 1.3 to 1.8 ms per road in the tool, depending on the day (`curve_danger`: 0.4 to 0.7 ms); Path 6 added 0.3 ms. 7 to 8 ms with the evaluator, MongoDB and Docker. | **Fine.** Above our 1 ms aim, but the evaluator's own round trip dominates. |
| Accuracy | `speed_hazard`: **73.4 %** right pass/fail decisions over 5 seeds (65.5 % for always `-1`, 71.5 % for `curve_danger`); **6.6 road points** median distance on the failures found (9.8 for `curve_danger`) | **This is still the work.** Paths 1 and 6 cut the distance to our target; pass/fail decisions are the gap now. |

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
| **`speed_hazard`** | `curve_danger` + curvature dynamics + the car's predicted speed into each curve + roads that pass just behind their start; a calibrated threshold | **74.0 %** | **7 points** | 194 (134) | 59.8 % |

These are seed 42. Over 5 seeds, `speed_hazard` makes 73.4 % right decisions
against 71.5 % for `curve_danger`, and its median distance is 6 to 7 points in
every seed. Seed 42 is a little above the mean (74.0 % against 73.4 %).

The official evaluator trains and tests on the same 866 tests, so its numbers
are slightly optimistic:

| Official evaluator | Right decisions | Median distance | Failures predicted (real) |
|---|---|---|---|
| `curve_danger` | 72.7 % | 10 points | 157 (110) |
| `speed_hazard` | **75.1 %** | **6 points** | 201 (142) |

With the tuned threshold, before Path 5, `speed_hazard` made 75.4 % here; the
tuned threshold is the best possible on the roads it was tuned on. Before
Path 6 they made 72.2 % and 74.2 %.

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
4. Path 5 changes the threshold. `speed_hazard` predicts a failure where the
   training roads fail half of the time: a logistic calibration of their
   outcomes on their P(fail) gives about 0.50 at OOB threshold 0.5 and 0.40
   at 0.25. A threshold tuned for the most right decisions counts only the
   few roads near it and moves more from one training set to the next.
5. Everything else is `curve_danger`. Without `Initialize`, it *is*
   `curve_danger` with the built-in model, tuned threshold included.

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
| 13 | **No two roads are alike.** For every road, the closest other road differs in curvature by about 0.02 1/m or more somewhere (median 0.037 1/m). So `campaign_11_frenetic` alone cannot measure the simulator's own randomness; other SensoDat collections can (fact 19). | probe: `twins` |
| 14 | **The model still learns from more data.** With 173, 346, 520 and 693 training roads, the AUC is 0.722, 0.739, 0.748 and 0.753: about +0.015 each time the data doubles. | probe: `learning-curve` |
| 15 | **Near misses are a different event.** P(fail) learned from the labels at threshold 0.25 or 0.1 ranks the 0.5 failures worse than the 0.5 labels do (AUC 0.65 and 0.58, against 0.75). | probe: `near-miss` |
| 16 | A physics speed profile (a speed limit from the curvature, acceleration from rest, braking before curves), properly fitted, explains 80 % of the speed variance alone. As one more input it lifts the numpy speed model from 0.817 to 0.848, as high as gradient boosting (0.846), and the AUC by 0.007 in every seed, but not the right decisions. Gradient boosting, with the same R², does make more. | Path 7 |
| 17 | **A threshold tuned on the training roads fits their noise.** For `speed_hazard` it moves from 0.44 to 0.55 between folds; a calibration on all training roads stays within 0.003 of 0.5 and makes 0.5 more right decisions per 100 tests. At OOB threshold 0.25, P(fail) is too low in the middle (roads at 0.40–0.55 fail 56–69 % of the time): a fixed 0.5 loses 0.8 points there, the calibration moves to about 0.40 and gains 0.3. `curve_danger`'s probabilities are shaped differently; its tuned threshold stays. | Path 5 |
| 18 | **SensoDat has 34 more collections with the competition's settings:** 30,662 tests from AmbieGen (37 % failing at 0.5), Frenetic (27 %) and FreneticV (25 %). None is one of our roads, and the conventions are the same (start, lane side). 9 of them record the car every 1.6 m like ours, the other 25 every 0.7 m. | Path 4 |
| 19 | **The simulator is nearly deterministic.** In those collections, 59 roads were run more than once: 257 pairs of runs agree on pass or fail 95.3 % of the time, and on the exact answer 85.6 %. | Path 4 |
| 20 | **More roads need a more flexible model.** The logistic hazard model gains nothing from 30,000 more roads (AUC +0.005 at best, fewer right decisions). Gradient boosting on the same inputs gains AUC +0.064 and 3 points of right decisions from the 18,168 Frenetic roads. Our own 693 training roads add nothing to them, and AmbieGen roads cost a little. | Path 4 |
| 21 | **80 % right decisions needs a better ranking, not a better threshold.** At 35 % failing tests, it needs an AUC of about 0.865. Path 4's best models have 0.840, and the best possible single threshold gives them at most 78.8 %. Path 8 reaches 0.864–0.865 (fact 23). | Paths 4 and 8 |
| 22 | **The car's smallest margin to the lane edge is learnable** from 18,000 roads (R² 0.73), and it ranks failures almost as well as `speed_hazard` (AUC 0.757). But it adds only +0.002 AUC to one boosted model, and makes the best ensemble worse. | Path 2 probe |
| 23 | **A network that reads the whole road ranks better than boosting on the same inputs.** On held-out Frenetic roads: AUC 0.893 against 0.862, in every group; on ours: 0.861 against 0.840. The hand-made curve inputs still help it (0.884 without them, on held-out roads), and the AmbieGen roads help it when it knows the generator (0.897 out of group; 0.864 on ours), although they cost boosting a little (fact 20). | Path 8 |
| 24 | **With AUC 0.865, the threshold becomes the limit.** The best possible single threshold gives Path 8 80.3–80.7 %; the rules, from 693 training roads, give 0.4 to 1.6 points less, and two blend weights that tie on Frenetic roads differ by 0.9 points on ours. A fixed 0.5 gives only 77.7–78.5 %: the networks learn on roads that fail less often than ours (26 % against 35 %). | Path 8 |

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

#### Automated checks: 160 unit tests (`make test`, about 15 s)

| File | Tests | What it protects |
|---|---|---|
| `test_geometry.py` | 8 | the lane is on the right; OOB fraction and threshold (strictly greater than); nearest-point ties; curvature sign and value |
| `test_ground_truth.py` | 10 | the label rules: in-lane car passes, known exit point, left and right exits, first OOB only, the road-start case, gradual drift at 0.5 and 0.25, valid labels on SensoDat |
| `test_server.py` | 39 | the gRPC contract for every strategy: `Name`, `Minimize` without `Initialize`, empty streams and roads, a failing `fit` (answers `ok=false`, keeps serving), a failing `predict` (answers `-1`), out-of-range answers clamped, large messages |
| `test_strategies.py` | 32 | the registry; every strategy answers a valid index, trained or not; the threshold and median logic of `max_curvature` and `curve_danger`; the calibrated threshold; `speed_hazard` equals `curve_danger` without trajectories, and learns from full ones with a calibrated threshold |
| `test_speed_model.py` | 7 | the spline model bends where a line cannot; window statistics stay on the road; speed samples stop at the first OOB; the model learns that the car slows down in curves, with and without the physics profile |
| `test_physics_profile.py` | 11 | the running minima equal a point-by-point loop; a straight road; braking before a curve within the limits; the smoothing leans backwards; fitting recovers a profile and never gets worse; Nelder–Mead |
| `test_road_start.py` | 13 | a road that runs back over its start puts the car outside the lane, and the answer equals the official label; the OOB threshold; which roads pass behind their start; strategies answer such roads without training and leave them out of `fit`; `speed_hazard` learns from `Initialize` whether cars roll back there |
| `test_config_and_cli.py` | 12 | defaults match the competition; environment variables and flags; friendly errors; the in-process self-check |
| `test_metrics.py` | 7 | every metric on a hand-computed example; edge cases; CSV; parsing the official evaluator's output |
| `test_converters.py` | 6 | proto ↔ domain conversion, float32 rounding, point order |
| `test_dataset.py` | 6 | MongoDB document mapping, cache round trip, cross-validation splits |
| `test_repository.py` | 9 | licence copy in `tool/`, the vendored `.proto` matches upstream, stubs import, pinned and locked runtime deps, no MongoDB in the server path, one default strategy in `config.py`, `tool/Dockerfile`, the `Makefile` and `tool/README.md`; one version in `tool/pyproject.toml` and `__version__`; one image name (`TOOL_NAME` in lower case) in the publish workflow, the `Makefile` and `tool/README.md`; one licence (the GPL-3.0 text) in `tool/pyproject.toml`, the image's label and `LICENSE.md`, which the image copies |

#### End-to-end checks

| Command | What it proves |
|---|---|
| `make selfcheck` | the server answers `Name`, `Minimize` before and after `Initialize`, and an empty road, in-process |
| `make docker-check-offline` | the image works with `--network none`; gRPC calls from inside the container succeed; the image carries `LICENSE.md` |
| `make verify-ground-truth` | our labels equal the official evaluator's on every test |
| `make eval-official` | the real evaluator completes `name`, `initialize`, `minimize --evaluation` against the running image |
| CI | all of the above that need no dataset, on every push |
| Publish workflow | on a version tag, the offline check again, before the image is pushed to ghcr.io |

### Open items before submission

| Item | Why it matters | Effort |
|---|---|---|
| Tag the final version before the deadline: the tag publishes the image, and `tool/README.md` must link it. `v1.0.0` and `v1.0.1`, which carries the licence, are public on ghcr.io since 17 Dec (steps in the README's *Publishing the image*) | the submission links a pre-built image | minutes |
| Update the PR #2 description on GitHub | it is merged, but its description still says the strategy always answers `-1` (cosmetic) | minutes |

---

## 3. How far can we go? About "99 %"

"99 % efficiency" can mean three different things, and the data limits each one
differently:

| Meaning | Where we are | Known limit |
|---|---|---|
| 99 % right pass/fail decisions | 73.4 % (candidates: Path 4 up to 78.5 %, Path 8 up to 80.0 %) | **About 95–98 % at most.** Repeated runs of the same road agree on pass or fail 95.3 % of the time (fact 19), so the simulator's own randomness costs only a few points. The rest is the model: our best ranking has AUC 0.865 (Path 8), what 80 % right decisions needs (fact 21), and the threshold now costs about a point (fact 24). |
| 99 % of answers within a few points | 19.1 % of all failing tests within ±5 (42 % of the failures we find); median distance 6.6 on found failures | **Possible in principle at ±2.** The label noise (fact 7) is only 1–3 points. The limit is predicting the car, not the label. |
| 99 % exact index | 3.7 % on failing tests, mostly the start failures | **Not possible.** The label jumps 1–3 points between car samples, so even a perfect model would hit it only about half of the time. |

So "99 %" is a direction, not a target anyone can reach. In a competition
without a leaderboard, the practical goal is to be **as close as the data
allows**, and closer than the other tools.

**Realistic targets for the submission, to measure progress:**

| Metric (5-fold CV, 5 seeds) | Before Path 1 (`curve_danger`) | Now (`speed_hazard`, after Paths 6 and 5) | Path 4's best variant (not shipped) | Path 8 with Path 4's ensemble (not shipped) | Target 15 Jan |
|---|---|---|---|---|---|
| Right pass/fail decisions | 70.7 % | 73.4 % | **78.5 %** | **79.1–80.0 %** | 75 % or more |
| Pass/fail AUC | 0.725 | 0.766 | **0.838** | **0.864–0.865** | 0.78 or more |
| Failures found (recall) | 33 % | **45 %, precision 67 % (reached)** | **69 %, precision 69 %** | **65–66 %, precision 72–73 %** | 45 % or more, at the same precision (about 65 %) |
| Median distance, failures found | 11 points | **6.6 points (reached)** | **3.0 points** | **2 points** | 7 points or less |
| Failing tests answered within ±10 points | 15.5 % | 32.3 % | **59.7 %** | **59–60 %** | 35 % or more |
| Initialization / answer time | 2.7 s / 0.3 ms | 6 to 7 s / 1.3 to 1.8 ms | not measured; answers about 40 ms more (numpy trees) | not measured; 5 networks about 25–30 ms in a first numpy version, plus about 85 ms with Path 4's ensemble | under 10 s / about 1 ms |

`speed_hazard` is 1.6 points short of the 75 % target; the candidates of
Paths 4 and 8 pass every accuracy target, so the target now depends on
shipping one (team decisions, section 4). Their cost is the answer time. Our
stretch goal of 80 % is within Path 8's range, but not yet in every seed: the
ranking it needs (AUC 0.865, fact 21) is reached, and the threshold is now the
limit (fact 24).

---

## 4. Next steps

### What the new probes say about `speed_hazard`'s mistakes

5 seeds × 5 folds, per 866 tests (`next_steps_probes.py --part mistakes`),
before Path 6. After Paths 6 and 5 there are 230 wrong decisions (163 missed
failures, 67 false alarms; 58 of the misses have P(fail) below 0.25), and
41 % of the failures found are within ±5 points.

| Question | Answer | What it means |
|---|---|---|
| Which mistakes are left? | 242 wrong decisions: **174 missed failures**, 68 false alarms | Most of the gap is failures the model does not see coming. |
| Are they close calls? | 74 of the 242 are within 0.1 of the threshold. But 60 of the 174 missed failures have P(fail) below 0.25. | A better ranking flips some close calls. A third of the misses need information the inputs do not have yet. |
| Is the threshold right? | The tuned threshold varies from 0.46 to 0.57 between folds. A fixed 0.5 gives 72.6 % (better in 4 of 5 seeds, not in all). Even the best threshold chosen on the test roads themselves gives only 73.0 %. | The threshold costs at most 0.9 points. Make it more stable (Path 5), but do not expect more. **Done:** the calibrated threshold got about 0.5 of them (Path 5). |
| Are the probabilities honest? | Yes, within about 0.05 in most bins. The top bin is overconfident: 0.82 predicted, 0.72 observed. | A fixed 0.5 threshold is a sound default. |
| How far off are the failures we find? | 14 % within ±2 points, 37 % within ±5, 67 % within ±10, and 17 % more than 20 points off. Answers are early a little more often than late (56 %). | The far misses are mostly the wrong curve. ±2 is about the label's own noise (fact 7). |
| Would perfect decisions make the distance worse? | Answering every failing road: median distance 10, 54 % within ±10. The missed failures alone: median 12. | The failures we miss are not much harder to locate. |
| What if we predicted more failures? | P(fail) ≥ 0.4 instead of 0.5: 55 % of failures found instead of 43 %, and 34 % of failing tests within ±10 instead of 29 %, but 2.2 fewer right decisions per 100 tests. | A one-line switch, if the organizers ever weigh the distance above the decision. Our reading keeps the decision first. |

### The best next steps, ranked

Done on 14 Dec (PRs #6 and #5): `speed_hazard` as the image default, Path 6,
Path 7 (not shipped) and the first step of Path 5. Done on 15 Dec, as
experiments (PR #8, not shipped): Path 4 and a probe of Path 2; on 17 Dec,
on the branch `feat/sequence-model`: Path 8 (details below). The rest, ranked by expected gain for the effort, with
what we already measured:

| # | Step | Evidence so far | Expected gain | Effort | Risk |
|---|---|---|---|---|---|
| 1 | **Ship a pre-trained model: Path 8's networks, alone or with Path 4's ensemble** | Path 8: 79.1–80.0 % right decisions, +5.7 to +6.6 points, better than Path 4's best in every seed; median distance 2; 59–60 % of failing tests within ±10 | about +6 points of right decisions | first three team decisions (rules, which collections, answer time; the licence is settled); then 2–3 days: a fast numpy forward pass with tests (and Path 4's tree evaluator if the average keeps it), the built-in model and threshold in the image | medium: the decisions; answers take about 25–30 ms (5 networks, first numpy version), 85 ms more with Path 4's ensemble, instead of 1.5 ms |
| 2 | **Toward a sure 80 %: a steadier threshold, or a better ranking** | Path 8 has the AUC that 80 % needs (0.865), but the rules lose 0.4–1.6 points to the best threshold (fact 24); 5 more networks of the same kind added +0.001 AUC | about half a point if the threshold steadies | 1–3 days per idea | high |
| 3 | **Path 5, the rest: the built-in model** | without `Initialize`, `speed_hazard` answers with `curve_danger`'s built-in model; Path 4's model would be built in already | sensible answers without `Initialize` | half a day | low |
| 4 | **Path 3: a "where" model inside the failing curve** | 15 % of found failures are more than 20 points off; 41 % within ±5 (with `speed_hazard`; Path 4's model already halves the median distance) | more answers within ±5 | 2–3 days | medium |

The gradient boosting speed model (Path 7's fallback, step 2 before) is
dropped: with Path 4's boosted hazard model it made the AUC worse (0.822
against 0.837), and its gain with the logistic model (+0.5 points) is much
smaller than Path 4's.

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

#### Ship a pre-trained model (team decisions, then 2–3 days)

* **Now Path 8's networks** (see "Path 8" below): they rank better than Path
  4's trees, and the 5 networks trained on all 34 collections rank alone as
  well as 10 networks averaged with Path 4's ensemble. Everything below
  applies to them too. Their numpy evaluator is a forward pass (written, it
  gives PyTorch's logits; to be made faster) instead of a tree walker, and
  for decision 3 they gain from all 34 collections when they know the
  generator.

* **What:** a gradient boosting hazard model on `speed_hazard`'s inputs (and
  the road context), trained once, before the submission, on the 18,168 roads
  of SensoDat's other Frenetic and FreneticV collections, and built into the
  image with its fixed speed model. `Initialize` only chooses the threshold on
  the competition's tests; without it, a built-in threshold answers.
* **Team decisions first:**
  1. **Licence: settled on 17 Dec.** SensoDat and the upstream repository
     are GPL-3.0, and so is our tool now (GPL-3.0-or-later), so a model
     trained on SensoDat ships under SensoDat's own licence.
  2. **Rules:** [competition-rules.md](competition-rules.md) says nothing about
     models trained on other data. We do not guess what the organizers allow:
     the team decides, and the paper says which collections the model saw.
  3. **Which roads:** the Frenetic collections only (the best on Frenetic
     roads), or all 34 (AUC 0.826 instead of 0.829, perhaps more robust if the
     final evaluation uses other generators).
  4. **Accuracy against answer time:** the 8-model ensemble (AUC 0.840)
     answers in about 85 ms, one model (AUC 0.837) in about 7 ms;
     `speed_hazard` takes 1.5 ms. Time to minimize is one of the criteria.
* **Then:** a numpy evaluator of the exported trees, so the image needs no
  scikit-learn (on a test model it gave exactly scikit-learn's answers); a
  script that trains the model and writes its arrays; tests; the threshold
  rule (`rate`, as many predicted failures as the training roads have: the
  best on average over 14 models); `make eval-local` and the official
  evaluator.
* **What it is not:** a lookup of roads. None of the training roads is one of
  ours (fact 18), and the model keeps tree weights only.

#### Toward a sure 80 %: a steadier threshold, or a better ranking (1–3 days per idea)

* **Why:** fact 24. Path 8 has the ranking that 80 % needs (AUC 0.865), but
  the threshold, chosen on 693 training roads, costs 0.4 to 1.6 points, and
  the best possible threshold gives only 80.3–80.7 %.
* **What we know:** each input of the boosted model moved its AUC by less
  than 0.01; a network that reads the whole road gave +0.021, the AmbieGen
  roads with an input that names the generator +0.003 more, and 5 more
  networks of the same kind +0.001.
* **Ideas, none measured yet:** a threshold rule with fewer numbers to learn
  from 693 roads (the networks' calibration on Frenetic roads, corrected only
  for the failure rate of the training roads); networks of other settings in
  the average (dropout 0.2 ranked better on one group); one margin target per
  lane edge as a second output of the network.

#### Path 5: the rest (half a day)

* **Done: the decision threshold** (details below, in "Path 5's first step").
* **Bagging:** Path 4's ensembles already average several models. For
  `speed_hazard` it might add 0.2 points; worth it only if `speed_hazard`
  stays the shipped strategy.
* **Threshold 0.25:** the organizers may use it. The new threshold rule is
  checked there (+0.32 points); Path 6 too (right decisions do not change, 2.1
  points more failing tests within ±10). Path 4's model is not checked at 0.25
  yet: its labels and training rows must be rebuilt at that threshold.
* **No `Initialize`:** keep the built-in weights current, and regenerate them
  with `uv run python -m sdc_minimizer.strategies.curve_danger` after every
  model change (done for Path 6; Path 5 did not change `curve_danger`).
  `speed_hazard` has no built-in speed model: without `Initialize` it answers
  with `curve_danger`'s built-in model and its tuned threshold (0.537). The
  road-start check needs no `Initialize`; input R does. Path 4's model would
  be built in, speed model and threshold included.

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

#### Path 8: a convolutional hazard model (done: not shipped yet)

* **Result** (5 seeds × 5 folds; tables in
  [experiments/README.md](../experiments/README.md#path-8-a-convolutional-hazard-model-trained-on-path-4s-roads)):
  a 1D convolutional network (5 residual blocks of dilated convolutions that
  see 62 road points each way, 125,000 numbers) over the same per-point inputs
  as Path 4's boosted model, with the same hazard likelihood, trained on Path
  4's roads and never on ours. Its settings, the AmbieGen roads and the blend
  weight were chosen on held-out Frenetic roads, where it ranks better than
  boosting in every group (AUC 0.893 against 0.862). On our roads: AUC 0.861
  (5 networks, Frenetic roads), 0.863 (10) and 0.864 (5, all 34 collections,
  each road flagged with its generator). Averaged with Path 4's ensemble:
  79.1–80.0 % right decisions with the shipped threshold rule (78.9–79.8 %
  with the other two), better than Path 4's best in every seed, with a median
  distance of 2 points.
* **What else we learned:** the hand-made curve inputs still help the network;
  the AmbieGen roads help it when it knows the generator; a numpy forward pass
  gives PyTorch's logits within 6e-6; the threshold is now the limit (fact
  24).
* **Caveat:** two blend weights that tie on Frenetic roads differ by 0.9 points
  on ours, so expect about 79–80 % on new roads of this kind.

#### Path 4: more training data (done: not shipped yet)

* **Result** (5 seeds × 5 folds; tables in
  [experiments/README.md](../experiments/README.md#path-4-training-on-more-sensodat-collections)):
  SensoDat has 34 more collections with the competition's settings (fact 18).
  `speed_hazard`'s logistic model gains nothing from them: −0.8 to −1.2 points
  with their hazard rows; only a speed model fitted on more roads helps
  (+0.37 points, better in 4 of 5 seeds). Gradient boosting does gain. Trained
  on the Frenetic roads only, never on ours, one model makes 76.4 % right
  decisions (+3.0 points, all 5 seeds). With 63 leaves, the road context,
  ensembles and the `rate` threshold: up to 78.5 % (+5.1, all 5 seeds), AUC
  0.838–0.840. The median distance falls from 6.6 to 3.0 points, and 47–60 %
  of the failing tests are answered within ±10 instead of 32 %.
* **What else we learned:** one collection of the same generator ranks our
  roads as well as our own training roads; AmbieGen roads cost a little; our
  own roads add nothing to the pre-trained model, so `Initialize` only needs
  to choose the threshold; the simulator agrees with itself 95.3 % of the time
  (fact 19); Path 7's gradient boosting speed model is worse here.
* **Caveat:** we chose among about 45 pairs of model and threshold rule on the
  same folds, so expect about 78 % on new roads of this kind.

#### Path 2: a probe of the drift extremes (done: stopped)

* **Result** (tables in
  [experiments/README.md](../experiments/README.md#path-2-probe-the-cars-margin-to-the-lane-edge-learned-from-path-4s-roads)):
  with Path 4's 18,168 Frenetic roads, the car's smallest margin to the lane
  edge over the next 10 points is learnable (R² 0.73 on held-out roads), and a
  road's smallest predicted margin alone ranks failures with AUC 0.757
  (`speed_hazard`: 0.766). As three more inputs of Path 4's models it gives one
  model +0.002 AUC and +0.3 to +0.7 points of right decisions, but the 8-model
  ensemble −0.006 AUC and up to −0.9 points.
* **Decision:** stopped. The bar was +0.01 AUC.

#### Path 5's first step: the pass/fail threshold (done)

* **Result** (5 seeds × 5 folds; tables in
  [experiments/README.md](../experiments/README.md#path-5-first-step-the-passfail-threshold)):
  `speed_hazard` now predicts a failure where its training roads fail half of
  the time, from a logistic calibration of their outcomes on their P(fail).
  +0.53 points of right decisions at OOB threshold 0.5 (72.91 % → 73.44 %)
  and +0.32 at 0.25 (81.36 % → 81.69 %), better in 4 of 5 seeds each, with 8
  fewer false alarms per seed at 0.5. Failing tests within ±10: −0.3 points
  at 0.5, +0.1 at 0.25.
* **What else we tried:** a fixed 0.5 gains as much at 0.5 but loses 0.8
  points at 0.25, where P(fail) is too low. Tuning on out-of-fold P(fail)
  gains nothing, and needs 5 more fits. For `curve_danger` every new rule
  loses at 0.5, so it keeps its tuned threshold.
* **Caveats:** we chose the calibration among four rules, after a first run.
  At OOB threshold 0.5 it answers almost like the fixed 0.5 we planned
  beforehand. The official evaluator scores the training roads, so there the
  tuned threshold wins by construction: 75.1 % instead of 75.4 %.
* **Cost:** one logistic fit with two parameters in `Initialize`, about
  0.3 ms.

#### Path 7: a physics speed profile in the speed model (done: not shipped)

* **Result** (5 seeds × 5 folds; tables in
  [experiments/README.md](../experiments/README.md#path-7-a-physics-speed-profile-in-the-speed-model)):
  the profile makes the numpy speed model as accurate as gradient boosting
  (R² 0.817 → 0.848; gradient boosting 0.846), and the AUC goes up by 0.007
  in all 5 seeds. The right decisions do not go up: −0.07 points, better in 3
  of 5 seeds, with the threshold tuned as before Path 5 (7 more failures found
  per seed, with 8 more false alarms); −0.05 points, better in 2 of 5 seeds,
  with the calibrated threshold.
* **Decision:** not shipped, because the rule we fixed beforehand (right
  decisions up in at least 4 of 5 seeds) fails. `physics_profile.py` stays,
  tested, behind `SpeedModel(physics=True)`.
* **What we learned:** properly fitted, the profile alone explains 80 % of the
  speed variance (the probe's crude search: 31 %). The speed R² does not
  predict the gain in decisions: gradient boosting has the same R² and makes
  more right decisions (+0.53 points; dropped after Path 4, see the ranking).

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
* **Follow-up:** Path 7 tried the numpy route to what the gradient boosting
  speed model gave, and fell short (see Path 7 above).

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
| Path 7: a physics speed profile as one more input of the speed model | Better speed (R² 0.817 → 0.848) and AUC (+0.007, all 5 seeds), but no more right decisions: −0.07 points, better in 3 of 5 seeds. Fitted on the training roads only, or not refitted at all, it gives the same. Kept in the code, off by default. |
| Path 5: a fixed threshold, P(fail) ≥ 0.5 | +0.60 points at OOB threshold 0.5, but −0.81 at 0.25, where P(fail) is too low. The calibrated threshold that shipped gains at both. For `curve_danger`: −0.90 at 0.5. |
| Path 5: the threshold tuned on out-of-fold P(fail) (5 more fits in `Initialize`) | No gain: −0.09 points at 0.5, −0.25 at 0.25. Its threshold moves even more than the in-sample one. |
| Path 4: the logistic hazard model with the hazard rows of 9 or 34 more collections, with or without one intercept per collection | **Worse:** −0.8 to −1.2 points, in all 5 seeds; AUC +0.005 at best. Only the larger speed model helps (+0.37). |
| Path 4: gradient boosting on our 693 training roads only | Ranks better (AUC +0.017) but decides worse: −0.9 points. |
| Path 4: AmbieGen roads in the boosted model's training | A little worse than the Frenetic roads alone (AUC 0.826 or 0.821 against 0.829). |
| Path 4: our own training roads added to the pre-trained model's, or a recalibration of its logit on them | No gain over the model that never sees them. |
| Path 4: a gradient boosting speed model (8,502 roads) for the boosted hazard model | **Worse:** AUC 0.822 against 0.837 with the splines. |
| Path 4: a better threshold rule | Not where the gap is: the best single threshold, chosen on all test roads, gives the boosted models at most 78.8 %. |
| Path 2 probe: the predicted margin to the lane edge as hazard inputs | +0.002 AUC for one boosted model, −0.006 for the 8-model ensemble. Stopped. |
| Path 8: the network without the hand-made curve inputs (signed curvature, curvature dynamics, speed and road context only) | **Worse** on held-out Frenetic roads: AUC 0.884 against 0.891. |
| Path 8: 5 more networks of the same kind (another split of the groups) | AUC +0.001 on our roads; about the same right decisions. |
| Path 8: a fixed threshold of 0.5 for the networks | **Worse:** 77.7–78.5 %, against 79–80 % with the rules. The networks learn on roads that fail less often than ours. |

**Lesson:** the per-point hazard structure of `curve_danger` is the right
backbone. Better per-point inputs paid off when they came from what the car
*does on average and predictably* (its speed). For the lateral position, the
gains can only come from modelling the **extremes** of the car's behaviour,
not its average, and near misses are not simply small failures. Path 4 adds:
the biggest gain came from **more roads with a flexible model**, not from new
inputs; and with 18,000 roads even the extremes of the drift are learnable,
but the boosted hazard model already knows what they tell. Path 8 adds: a
model that reads the whole road ranks better than more inputs for a
point-by-point model, and once the ranking is there, the threshold becomes the
limit.

### Suggested plan until 15 January 2027

| Week | Focus |
|---|---|
| 13 Dec | **Done:** the base (PRs #1–#3); Path 1, shipped as `speed_hazard` (PR #4). Probes for the next steps. |
| 14–20 Dec | **Done:** `speed_hazard` as the image default; Path 6 (road start); Path 7 (physics speed profile, not shipped); Path 5's first step, the threshold (PRs #6 and #5); Path 4 and the probe of Path 2 (experiments, PR #8); the name, CurveCut, the image on ghcr.io (`v1.0.1`), the licence (GPL-3.0-or-later) and the authors in the README (17 Dec); Path 8 (experiments, branch `feat/sequence-model`, 17 Dec). **Next:** the team decisions on the pre-trained model (rules, which roads, answer time). |
| 21–27 Dec | If the team says yes: ship the pre-trained model (Path 8's networks and a fast numpy forward pass, with or without Path 4's trees; built-in model and threshold, tests, official run). If not: `speed_hazard` stays, and the time goes to Path 3 and the rest of Path 5. |
| 28 Dec – 3 Jan | The rest of Path 5 (built-in weights; the pre-trained model at OOB threshold 0.25). One idea toward a sure 80 % (a steadier threshold) if time allows. |
| 4–10 Jan | Path 3 if time allows. Feature freeze, regenerate built-in weights, final CV and official run. |
| 11–15 Jan | Submission: tag the final version (the tag publishes the image), offline check, pull request to the competition repository. |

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
uv run --with scikit-learn python experiments/path7_physics_speed.py --part hazard   # Path 7, about 15 minutes
uv run python experiments/path5_threshold.py --part cv           # Path 5's threshold, about 20 minutes
uv run python experiments/path4_more_data.py --part fetch        # Path 4: once, 12.9 GB; then --part overlap, transfer, cv
uv run --with scikit-learn python experiments/path4_more_data.py --part boost   # Path 4's boosted models, about 10 minutes
uv run --with scikit-learn python experiments/path2_margins.py   # the probe of Path 2, about 20 minutes
uv run --with scikit-learn python experiments/path8_sequence_model.py --part inputs   # Path 8; then --part train (--with torch), blend, evaluate
uv run python experiments/next_steps_probes.py --part records    # then --part mistakes, road-start, learning-curve, ...
```

Paths 1, 2 (probe), 4, 5, 6, 7 and 8 and the probes for the next steps are in
`experiments/`, with every command and table in
[experiments/README.md](../experiments/README.md).
The older probes behind facts 2–7 and the first rows of "What we already tried"
(exit point, arc features, road-level boosting, cornering demand, lateral
drift) were one-off scripts and are not in the repository yet.
