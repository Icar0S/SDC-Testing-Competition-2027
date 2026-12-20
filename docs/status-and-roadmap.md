# Status and roadmap

*Em português: [status-and-roadmap.pt-BR.md](status-and-roadmap.pt-BR.md). Both
versions say the same thing; update them together.*

*Last updated: 2026-12-20, with the submission: pull request
[#69](https://github.com/christianbirchler-org/sdc-testing-competition/pull/69)
to the competition repository, with the image `v1.2.0`. Its default is
`conv_stack`, Path 9's model of the campaign (PR #11), and the published
image gives the same 81.1 % in the official evaluator as the one built
locally. The tool paper's first draft is in `docs/paper/`. `conv_hazard`, Path 8's networks, is on `main` since PR #10 (20 Dec);
the tool's name, CurveCut, its image on ghcr.io, its licence, GPL-3.0, and
its authors since 17 Dec.
Unless stated otherwise, numbers are on SensoDat `campaign_11_frenetic` with
the default OOB threshold 0.5.*

This page answers three questions: what we are building, where we stand, and
which next steps can bring us closest to the best possible tool.

## In short

* **Now:** `conv_stack` makes **80.35 %** right pass/fail decisions over 10
  seeds, 80 % or more in 9 of them (always `-1`: 65.5 %; `speed_hazard`, the
  image's default until `v1.0.1`: 73.4 %; `conv_hazard`, in `v1.1.0`: 79.2 %
  on the same 10 seeds). On the failures it finds, its answer is a median of
  **2 road points** from the true one. It is the Docker image's default from
  `v1.2.0` on.
* **Submitted on 20 Dec:** pull request
  [#69](https://github.com/christianbirchler-org/sdc-testing-competition/pull/69)
  adds `tool/` to the competition repository as `tools/minimizers/CurveCut/`,
  with the image `ghcr.io/icar0s/curvecut:v1.2.0`. It can be updated until
  15 Jan, and the last version is the one evaluated. GitHub shows *Review
  required* on it: merging needs the approval of a maintainer, which is the
  organizers' step, not something for us to fix.
* **New on 20 Dec, `conv_stack` (Path 9):** `conv_hazard`'s five networks
  (pre-trained on 30,628 roads of 34 other SensoDat collections, run in
  numpy; Path 8, shipped on 19 Dec), with the pass/fail decision corrected
  for the campaign. The networks never saw our roads, and they miss what is
  new in them: of the 446 roads they give P(fail) below 0.1, 10.8 % fail,
  against 2.9 % on the Frenetic roads they learned from (fact 28). So
  `Initialize` also fits a `speed_hazard` on the campaign's tests, and a
  logistic regression combines both models' logits into the decision; the
  answer is still the networks' median. In the official evaluator: **81.1 %**
  right decisions (`conv_hazard`: 78.9 %). The cost: `Initialize` takes about
  18 s in the image instead of 13 s; an answer still takes about 11 ms.
* **The team decided on 19 Dec** to ship a model trained on other SensoDat
  collections. Neither `2027.md` nor the forum forbids or allows it, and the
  one other 2027 submission so far, IM4SDC, ships a network pre-trained on
  SensoDat roads too
  ([competition-rules.md](competition-rules.md#the-forum-and-other-submissions)).
* **What the organizers said** (forum, 30 Nov): the scoring will be
  announced; the closer to the true point, the better, "something like"
  `1/|i_oob - î|`, or a distance in metres. How a `-1` counts is not said.
  For such a score, the median point we answer is as good as the
  alternatives we tried (fact 25).
* **The gap is still the pass/fail decision.** With seed 42, 170 of 866
  decisions are wrong: 94 failures we miss and 76 false alarms.
* **The threshold was not the limit** (fact 27, which corrects fact 24). The
  best threshold chosen on all test roads promised 80.25 % to `conv_hazard`,
  but that is the optimism of choosing with the answers in hand: on 20 other
  Frenetic campaigns, each campaign's own best threshold beats the calibrated
  one by 0.79 points, in all 20, and seven other threshold rules gain at most
  0.06. The point came from a model of the campaign instead (`conv_stack`).
* **Best next steps, in order** (details in [section 4](#4-next-steps)):
  1. the tool paper (due 20 Feb): its first draft is in
     [`docs/paper/`](paper/README.md) since 20 Dec. The scope stays closed at
     80 %; a new version goes to pull request #69 only if it is better;
  2. the networks at OOB threshold 0.25 (now `speed_hazard` answers there);
  3. Path 3, a "where" model inside the failing curve.
* **Settled:** Path 2 (drift extremes) stops after its probe. The gradient
  boosting speed model of Path 7 made Path 4's model worse. Path 4's trees,
  averaged into the networks at the weight the other collections choose, add
  nothing, and neither does a steadier threshold rule (Path 9).

## Our progress so far

All of this is on `main` (PRs #1 to #11), and the image of the last row,
`v1.2.0`, is the one submitted (pull request #69 to the competition
repository). Rows in italics are experiments, not shipped
in the image. The repository started on 10 Dec. The numbers are 5-fold
cross-validation over 5 seeds at OOB threshold 0.5 (10 seeds for
`conv_stack`; its first 5 give the same 80.35 %), for the best strategy of
each stage (`curve_danger` in the base, then `speed_hazard`, then
`conv_hazard`, then `conv_stack`). The official evaluator trains and tests on
the same 866 tests, so its numbers are slightly optimistic.

| Merged | PR | What it brought | Right decisions | Median distance | Failing tests within ±10 | Official evaluator |
|---|---|---|---|---|---|---|
| 13 Dec | #1–#3 | The base: the gRPC server in Docker, the exact ground truth, the local and official evaluation, CI, and `curve_danger` | 70.7 % | 11 points | 15.5 % | 72.2 % |
| 13 Dec | #4 | Path 1: `speed_hazard`, with the car's predicted speed | 72.1 % | 7 points | 28.2 % | 74.2 % |
| 14 Dec | #6 | `speed_hazard` as the image default; the probes and this roadmap; Path 6, the road start | 72.9 % | 6.8 points | 32.6 % | 75.4 % |
| 14 Dec | #5 | Path 5's first step: the calibrated threshold; Path 7, the physics profile (not shipped) | 73.4 % | 6.6 points | 32.3 % | 75.1 % |
| 15 Dec | #8 | *Path 4: a gradient boosting hazard model pre-trained on the other Frenetic collections (not shipped)* | *78.5 %* | *3.0 points* | *59.7 %* | *not run* |
| 19 Dec | #9 | *Path 8: a convolutional hazard model pre-trained on all 34 collections, alone or averaged with Path 4's ensemble* | *79.1–80.0 %* | *2 points* | *59–60 %* | *not run* |
| 20 Dec | #10 | `conv_hazard`, the image's default in `v1.1.0`: Path 8's 5 networks alone, in numpy | 79.1 % | 2 points | 59.5 % | 78.9 % |
| 20 Dec | #11 | `conv_stack`, the image's default from `v1.2.0`, the submitted one: `conv_hazard`'s networks, with the pass/fail decision corrected in `Initialize` by a `speed_hazard` of the campaign (Path 9) | **80.35 %** | **2 points** | **61.7 %** | **81.1 %** |

* **Since the base:** about +9.7 points of right decisions, the median
  distance down from 11 to 2 points, and four times as many failing tests
  answered within ±10 points (15.5 % → 61.7 %).
* **The image's strategy:** `max_curvature` until PR #6 (43.1 % right
  decisions, below always `-1`), then `speed_hazard` until `v1.0.1`,
  `conv_hazard` in `v1.1.0` (merged, never tagged), and `conv_stack` from
  `v1.2.0` on.
* **Target for 15 Jan:** 75 % right decisions (section 3), passed in every
  seed since `conv_hazard`. Our stretch goal, 80 %, is reached by
  `conv_stack`: 80.35 % on average, 80 % or more in 9 of 10 seeds (79.45 % in
  the tenth), and 81.1 % in the official evaluator.

The paths of the roadmap:

| Path | Status |
|---|---|
| 1. Better per-point inputs (the car's speed) | **Done and shipped** (PR #4) |
| 2. Extremes of the lateral drift | Probed with Path 4's roads: **stopped** (no gain on top of Path 4's best model) |
| 3. A model of "where" inside the failing curve | Open, if time allows |
| 4. More training data | **Done** (PR #8, in `experiments/`): a pre-trained gradient boosting hazard model, +5.1 points. Its roads now train Path 8's networks, which shipped |
| 5. Robustness and stability | First step, the threshold: **done and shipped** (PR #5). The built-in model: **done** with `conv_hazard` (networks, speed model and threshold built in). Open: the networks at OOB threshold 0.25 |
| 6. Failures at the road start | **Done and shipped** (PR #6) |
| 7. A physics speed profile | Done, **not shipped** (PR #5): it stays in the code, off. The gradient boosting speed model it tried to match is dropped (it made Path 4's model worse) |
| 8. A convolutional hazard model that reads the whole road | **Done** (PR #9) and **shipped** as `conv_hazard` (PR #10): AUC 0.864, 79.1 % right decisions; its networks answer in `conv_stack` too |
| 9. A model of the campaign in `Initialize` | **Done and shipped** as `conv_stack` (PR #11, submitted in `v1.2.0`): 80.35 % right decisions. A steadier threshold rule, tried first, gains nothing (fact 27) |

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
prints the observed and estimated index of every test. In the forum, the
organizers said on 30 Nov that a scoring mechanism will come, that the closer
to the true point the better ("something like" `1/|i_oob - î|`, or a distance
in metres), and that they keep it undisclosed to avoid bias
([competition-rules.md](competition-rules.md#the-forum-and-other-submissions)).

**Our reading (team decision, see [competition-rules.md](competition-rules.md)):**
the upstream repository and the organizers' forum answers are our only
sources, and we do not ask the organizers.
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
| Time to initialize | `conv_stack`: about 18 s in the image for 866 tests (15.6 s to fit): it runs the networks on every road and fits a `speed_hazard` on the campaign (`conv_hazard`: 13 s; `speed_hazard`: 5–6 s) | **Acceptable.** Above our 10 s aim; it is done once per campaign. |
| Time to minimize | about 11 ms per road in the image, most of it the 5 networks; 17.3 ms per test in the official run, with MongoDB and Docker (`speed_hazard`: 1.3 to 1.8 ms in the tool, 7 to 8 ms with the evaluator) | **The price of the accuracy.** No weight of time against accuracy is published. |
| Accuracy | `conv_stack`: **80.35 %** right pass/fail decisions over 10 seeds (65.5 % for always `-1`, 73.4 % for `speed_hazard`, 79.2 % for `conv_hazard`); 81.1 % in the official evaluator; **2 road points** median distance on the failures found (6.6 for `speed_hazard`) | **At our 80 % stretch goal**, in 9 of 10 seeds; above the 75 % target in all. |

### What is built

* **The tool** (`tool/`): a gRPC server in Docker that implements the official
  `interface_2027.proto` unchanged.
  * It works without internet and runs as a non-root user.
  * It never crashes on bad input: it always answers `-1` or a valid index.
  * It works even if `Initialize` is never called.
* **The official evaluator** runs end to end against our image, the
  published `v1.2.0` included: `name`, `initialize`, `minimize --evaluation`.
* **The submission:** pull request #69 to the competition repository, with
  `tool/` as `tools/minimizers/CurveCut/` and the image `v1.2.0` (steps in
  the README's *Submitting to the competition*).
* **Our ground truth** reproduces the evaluator's labels exactly, on all 866
  tests, at thresholds 0.5 and 0.25 (`make verify-ground-truth`).
* **An evaluation harness** with three levels:
  * `make eval-local`: in-process, 5-fold cross-validation;
  * `make eval-grpc`: through gRPC, like the evaluator;
  * `make eval-official`: the real evaluator.
* **CI on GitHub Actions** runs lint, tests, stub and lock freshness, the
  offline Docker check, and a weekly check against upstream.
* **Seven strategies**, selected with `SDC_STRATEGY` (table below).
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
| `speed_hazard` | `curve_danger` + curvature dynamics + the car's predicted speed into each curve + roads that pass just behind their start; a calibrated threshold | 74.0 % | 7 points | 194 (134) | 59.8 % |
| `conv_hazard` | five convolutional networks pre-trained on other SensoDat collections, on `speed_hazard`'s inputs and the road context; `Initialize` only chooses the threshold | 79.0 % | 2 points | 275 (196) | 59.6 % |
| **`conv_stack`** | `conv_hazard`'s networks and answers; `Initialize` also fits a `speed_hazard` and combines both into the pass/fail decision | **80.4 %** | **2 points** | 281 (205) | 60.5 % |

These are seed 42. Over 10 seeds, `conv_stack` makes 80.35 % right decisions
(79.45–80.72 % per seed) and `conv_hazard` 79.21 % (78.98–79.56 %); over 5
seeds, `speed_hazard` 73.4 % and `curve_danger` 71.5 %. Their median
distances are 2, 2, 6 to 7 and 9 to 10 points in every seed. Seed 42 is about
the mean for `conv_stack` and `conv_hazard`, a little above it for
`speed_hazard` (74.0 % against 73.4 %).

The official evaluator trains and tests on the same 866 tests, so its numbers
are slightly optimistic:

| Official evaluator | Right decisions | Median distance | Failures predicted (real) |
|---|---|---|---|
| `curve_danger` | 72.7 % | 10 points | 157 (110) |
| `speed_hazard` | 75.1 % | 6 points | 201 (142) |
| `conv_hazard` (the evaluator on the image, 20 Dec) | 78.9 % | 2 points | 274 (195) |
| **`conv_stack`** (the evaluator on the image built locally and on the published `v1.2.0`, 20 Dec) | **81.1 %** | **2 points** | 277 (206) |

On the image, `conv_stack` also answers 62.2 % of the failing tests within
±10 road points and 11.0 % exactly, with a precision of 74.4 % and a recall
of 68.9 %. Its own flow in one process (`--split none`) gives the same 81.1 %.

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

**What `conv_hazard` changes** (Path 8, see
[experiments/README.md](../experiments/README.md#path-8-a-convolutional-hazard-model-trained-on-path-4s-roads)):
1. Its hazard model is trained before the submission, on 30,628 roads of 34
   other SensoDat collections, never on ours: five 1D convolutional networks
   (5 residual blocks of dilated convolutions each, about 62 points each
   way), averaged in logit.
2. Their inputs at every point: `speed_hazard`'s, from a speed model fitted
   once on 2,000 of those roads; the speed model's road context (18 columns);
   the signed curvature; and a generator column, 0 ("Frenetic") for every
   road the tool is asked about.
3. `Initialize` only chooses the threshold, by `speed_hazard`'s calibration.
   Without it, or with fewer than 10 failing or 10 passing roads, a built-in
   threshold answers: 0.279, the calibration on our 866 roads, where the
   networks' P(fail) is too low (fact 26).
4. The road-start check and the median answer are `speed_hazard`'s. At an
   OOB threshold other than 0.5, `conv_hazard` is `speed_hazard`.

**What `conv_stack` adds** (Path 9, see
[experiments/README.md](../experiments/README.md#path-9-toward-a-sure-80--the-threshold-and-a-model-of-the-campaign)):
1. In `Initialize`, after `conv_hazard`'s threshold, it fits a `speed_hazard`
   on the same tests: a hazard model of this campaign, from its own roads.
2. A logistic regression of the training roads' outcomes on
   `[1, logit(networks' P(fail)), logit(speed_hazard's P(fail))]`, with
   `speed_hazard`'s L2 penalty, gives the decision's P(fail). The weights
   barely move between folds: an intercept of about 0.69, 0.60 on the
   networks' logit and 0.31 on `speed_hazard`'s. The networks lead, and the
   campaign's model corrects them.
3. It predicts a failure where that combined P(fail) reaches its calibrated
   threshold (about 0.5); the answer is still the networks' median.
4. Both weights must be positive, or the networks decide alone. Without
   `Initialize`, or with too few failing or passing roads, `conv_stack` is
   `conv_hazard`; at an OOB threshold other than 0.5, it is `speed_hazard`.

> **The image default:** `conv_stack` from `v1.2.0` (`SDC_STRATEGY=conv_stack`
> in `tool/Dockerfile`); `conv_hazard` in `v1.1.0`, merged on 20 Dec but never
> tagged; `speed_hazard` from 14 Dec to `v1.0.1`.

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
| 24 | **With AUC 0.865, the threshold becomes the limit.** The best possible single threshold gives Path 8 80.3–80.7 %; the rules, from 693 training roads, give 0.4 to 1.6 points less, and two blend weights that tie on Frenetic roads differ by 0.9 points on ours. A fixed 0.5 gives only 77.7–78.5 %: the networks learn on roads that fail less often than ours (26 % against 35 %). **Fact 27 corrects this:** the best threshold on the test roads is out of reach for any rule. | Path 8 |
| 25 | **For a score like the one the organizers suggest, the answer rule hardly matters.** The median, the likeliest point and the point of the best expected score 1 / (1 + distance) move that score by less than 0.01, on held-out Frenetic roads and on ours, and the median distance is 2 points for all of them. The median is also the best answer for a distance in metres. | Path 8 (`--part answers`) |
| 26 | **The networks' P(fail) is too low on our roads:** 0.23 on average, against 34.5 % failing; on the Frenetic roads it is honest (0.261 against 25.7 %). So the built-in threshold is 0.28, chosen on our roads; one chosen the same way on the Frenetic roads (0.53) would make 0.8 points fewer right decisions without `Initialize`. | Path 8 (`--part export`) |
| 27 | **The best threshold on the test roads is out of reach.** Chosen with the answers in hand, it is optimistic: on 20 other Frenetic campaigns, each campaign's own best threshold beats `calibrated` by 0.79 points on average, in all 20; seven other rules (`tuned`, the failure rate, the Frenetic slope, a floor of unseen failures, a prior at the Frenetic calibration, smoothing, bagging) move it by −0.08 to +0.06. On our roads, the ones that gain (up to 79.7 %, against 79.15 %) fit a bin of 38 roads with P(fail) 0.25 to 0.30 that fail less often (34 %) than their neighbours. | Path 9 (`--part rules`) |
| 28 | **The networks miss what is new in a campaign they never saw.** On our roads their P(fail) is too low at every level (fact 26), most of all among the roads they call safe: 446 roads with P(fail) below 0.1 fail 10.8 % of the time, against 2.9 % on the Frenetic roads, and no threshold reaches those 48 failures. A `speed_hazard` fitted on the campaign's own tests sees part of it: combined with the networks, 1.1 more right decisions per 100 tests over 10 seeds. On 20 Frenetic campaigns the networks already know, the same combination changes nothing (−0.07 points). | Path 9 (`--part stack`, `--part campaigns`) |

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

#### Automated checks: 200 unit tests (`make test`, about 15 s)

| File | Tests | What it protects |
|---|---|---|
| `test_geometry.py` | 8 | the lane is on the right; OOB fraction and threshold (strictly greater than); nearest-point ties; curvature sign and value |
| `test_ground_truth.py` | 10 | the label rules: in-lane car passes, known exit point, left and right exits, first OOB only, the road-start case, gradual drift at 0.5 and 0.25, valid labels on SensoDat |
| `test_server.py` | 49 | the gRPC contract for every strategy: `Name`, `Minimize` without `Initialize`, empty streams and roads, a failing `fit` (answers `ok=false`, keeps serving), a failing `predict` (answers `-1`), out-of-range answers clamped, large messages |
| `test_strategies.py` | 38 | the registry; every strategy answers a valid index, trained or not; the threshold and median logic of `max_curvature` and `curve_danger`; the calibrated threshold; `speed_hazard` equals `curve_danger` without trajectories, and learns from full ones with a calibrated threshold |
| `test_conv_hazard.py` | 15 | the numpy networks equal a point-by-point version of PyTorch's layers, GELU included; the built-in model; PyTorch's logits on a SensoDat road; valid answers on every road; `Initialize` only calibrates the threshold, and keeps the built-in one with too few roads; at another OOB threshold, `conv_hazard` is `speed_hazard` |
| `test_conv_stack.py` | 7 | without `Initialize`, or with too few roads, `conv_stack` is `conv_hazard`; the combination needs two positive weights; `Initialize` combines the networks with a local `speed_hazard`, and the answers stay the networks' median; the decision uses the combined P(fail); at another OOB threshold, `conv_stack` is `speed_hazard` |
| `test_speed_model.py` | 9 | the spline model bends where a line cannot; window statistics stay on the road; speed samples stop at the first OOB; the model learns that the car slows down in curves, with and without the physics profile; a stored speed model predicts exactly the same |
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

Done on 20 Dec: `v1.2.0` tagged and public on ghcr.io; the published image
checked offline and with the official evaluator (81.1 %, as when built
locally); pull request
[#69](https://github.com/christianbirchler-org/sdc-testing-competition/pull/69)
opened in the competition repository.

| Item | Why it matters | Effort |
|---|---|---|
| Only if a later version is better than `v1.2.0`: tag it and update pull request #69 (step 4 of the README's *Submitting to the competition*) | the last version before 15 Jan is the one evaluated ([competition-rules.md](competition-rules.md#the-forum-and-other-submissions)) | an hour |
| Update the PR #2 description on GitHub | it is merged, but its description still says the strategy always answers `-1` (cosmetic) | minutes |

---

## 3. How far can we go? About "99 %"

"99 % efficiency" can mean three different things, and the data limits each one
differently:

| Meaning | Where we are | Known limit |
|---|---|---|
| 99 % right pass/fail decisions | 80.35 % (`conv_stack`) | **About 95–98 % at most.** Repeated runs of the same road agree on pass or fail 95.3 % of the time (fact 19), so the simulator's own randomness costs only a few points. The rest is the model: the networks rank as well as 80 % needs (AUC 0.864, fact 21); a model of the campaign corrects their decisions on roads new to them (fact 28), and no threshold rule adds more (fact 27). |
| 99 % of answers within a few points | 56 % of all failing tests within ±5 (82 % of the failures we find); median distance 2 on found failures | **Possible in principle at ±2.** The label noise (fact 7) is only 1–3 points. The limit is predicting the car, not the label. |
| 99 % exact index | 11 % on failing tests | **Not possible.** The label jumps 1–3 points between car samples, so even a perfect model would hit it only about half of the time. |

So "99 %" is a direction, not a target anyone can reach. In a competition
without a leaderboard, the practical goal is to be **as close as the data
allows**, and closer than the other tools.

**Realistic targets for the submission, to measure progress:**

| Metric (5-fold CV, 5 seeds; 10 for `conv_stack`) | Before Path 1 (`curve_danger`) | `speed_hazard` (`v1.0.1`) | Path 4's best variant (not shipped) | `conv_hazard` (`v1.1.0`) | Now: `conv_stack` (`v1.2.0`) | Target 15 Jan |
|---|---|---|---|---|---|---|
| Right pass/fail decisions | 70.7 % | 73.4 % | 78.5 % | 79.1 % | **80.35 % (reached)** | 75 % or more |
| Pass/fail AUC | 0.725 | 0.766 | 0.838 | 0.864 | **0.864 (reached)** | 0.78 or more |
| Failures found (recall) | 33 % | 45 %, precision 67 % | 69 %, precision 69 % | 65 %, precision 72 % | **68 %, precision 73 % (reached)** | 45 % or more, at the same precision (about 65 %) |
| Median distance, failures found | 11 points | 6.6 points | 3.0 points | 2 points | **2 points (reached)** | 7 points or less |
| Failing tests answered within ±10 points | 15.5 % | 32.3 % | 59.7 % | 59.5 % | **61.7 % (reached)** | 35 % or more |
| Initialization / answer time | 2.7 s / 0.3 ms | 6 to 7 s / 1.3 to 1.8 ms | not measured; answers about 40 ms more (numpy trees) | about 13 s / about 11 ms | about 18 s / about 11 ms in the image | under 10 s / about 1 ms |

`conv_stack` passes every accuracy target, in every seed, and reaches our
stretch goal of 80 % on average (80.35 %) and in 9 of 10 seeds (79.45 % in
seed 47); the official evaluator gives 81.1 %. Its cost is time, over both
time targets. What is left is not the threshold (fact 27): the next point
needs a better ranking, and the networks' AUC has not moved since Path 8.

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
experiments (PR #8): Path 4 and a probe of Path 2; on 17 Dec (PR #9): Path 8.
Done on 19 Dec (PR #10): Path 8 shipped as `conv_hazard`; on 20 Dec
(PR #11): Path 9, shipped as `conv_stack` (details below), then tagged as
`v1.2.0` and submitted (pull request #69 to the competition repository).
The rest, ranked by expected gain for the effort, with what we already
measured:

| # | Step | Evidence so far | Expected gain | Effort | Risk |
|---|---|---|---|---|---|
| 1 | **Merge, tag `v1.2.0` and submit: done on 20 Dec** | `conv_stack` reaches 80 % (80.35 % over 10 seeds, 81.1 % in the official evaluator, on the image built locally and on the published one); the team closed the scope at 80 % | pull request #69 to the competition repository, with the image we measured | done | low |
| 2 | **The networks at OOB threshold 0.25** | the organizers may use it; there `conv_stack` is `speed_hazard`, because the networks learned the 0.5 labels | Path 8's gain at 0.25 too, if it holds there | 1–2 days: new labels, 5 networks, about 90 minutes of training | medium |
| 3 | **Path 3: a "where" model inside the failing curve** | with `conv_stack`, about 82 % of the failures found are within ±5 road points | more answers within ±5 | 2–3 days | medium |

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

#### Ship a pre-trained model (done: `conv_hazard`, 19 Dec)

* **What shipped:** Path 8's 5 networks trained on all 34 collections, alone,
  with the `calibrated` threshold rule. The blend with Path 4's ensemble at
  the weight the Frenetic roads choose (0.9) adds nothing on our roads
  (79.12 % against 79.15 %), and without the trees the image needs no tree
  evaluator and answers faster.
* **The team decisions** (19 Dec):
  1. **Licence:** settled on 17 Dec. SensoDat and the upstream repository
     are GPL-3.0, and so is our tool (GPL-3.0-or-later).
  2. **Rules:** neither `2027.md` nor the organizers' forum answers forbid
     or allow models trained on other data. The one other 2027 submission,
     IM4SDC, ships a network pre-trained on SensoDat roads
     ([competition-rules.md](competition-rules.md#the-forum-and-other-submissions)).
     We ship ours, and the tool's README and the paper say which collections
     it learned from.
  3. **Which roads:** all 34 collections, each road flagged with its
     generator: they rank our roads best (fact 23).
  4. **Accuracy against answer time:** about 11 ms per answer and 13 s for
     `Initialize`, against 1–2 ms and 5–6 s, for about 6 points of right
     decisions. Time to minimize is one of the criteria, with no published
     weight.
* **How:** `path8_sequence_model.py --part export` writes the model file
  (2.4 MB): the networks' weights, the speed model of their inputs and the
  built-in threshold. Then it reads the file back through the tool: the
  tool's inputs equal the training inputs within 4.4e-8, its logits
  PyTorch's within 3.3e-6. `conv_net.py` runs the networks in numpy; 15 tests
  check them, among them PyTorch's logits on a SensoDat road.
* **What it is not:** a lookup of roads. None of the training roads is one of
  ours (fact 18), and the model keeps network weights only.

#### Path 9: a model of the campaign in `Initialize` (done: shipped as `conv_stack`, 20 Dec)

* **The question:** fact 24 said that the threshold, chosen on 693 training
  roads, cost `conv_hazard` 0.4 to 1.6 points against the best threshold on
  the test roads (80.25 %). Would a steadier rule get them back?
* **Result 1, the threshold** (tables in
  [experiments/README.md](../experiments/README.md#path-9-toward-a-sure-80--the-threshold-and-a-model-of-the-campaign)):
  no. Seven rules make 78.7–79.7 % on our roads (`calibrated`: 79.15 %), and
  on 20 other Frenetic campaigns none of them gains more than 0.06 points,
  while each campaign's own best threshold beats `calibrated` by 0.79 in all
  20. That best threshold is optimism, not a loss (fact 27). The rules that
  win on our roads fit one noisy bin. `calibrated` stays.
* **Result 2, what the networks miss:** on our roads they are too sure of the
  safe ones (fact 28): 48 of our failures have P(fail) below 0.1.
* **Result 3, `conv_stack`:** `Initialize` fits a `speed_hazard` on the
  campaign, and a logistic regression combines both models' logits into the
  decision: 80.35 % over 10 seeds (79.21 % for `conv_hazard`), 80 % or more
  in 9 of 10, the same AUC (0.864) and median distance (2 points), 9 more
  failures found per seed with 1 fewer false alarm. A recalibration of the
  networks, or their logit as one more input of `speed_hazard`, lose.
* **Caveat:** per seed it fixes about 27 decisions and breaks 17; on its own
  that is not conclusive (a sign test gives p = 0.17). On 20 Frenetic
  campaigns the networks already know, it changes nothing on average (−0.07
  points, from −1.04 to +1.47): expect the gain on campaigns new to the
  networks, like ours, and none on the others.
* **Shipped** on 20 Dec as `conv_stack`, the image's default from `v1.2.0`.
  The official evaluator on the image: 81.1 % right decisions, 206 failures
  found, median distance 2 points (`conv_hazard`'s image: 78.9 %, 195);
  `Initialize` 18 s instead of 13 s; about 11 ms per answer with either.

#### Path 5: the rest (half a day)

* **Done: the decision threshold** (details below, in "Path 5's first step").
* **Bagging:** `conv_hazard` already averages five networks; 5 more added
  +0.001 AUC (Path 8).
* **Threshold 0.25:** the organizers may use it. The new threshold rule is
  checked there (+0.32 points); Path 6 too (right decisions do not change, 2.1
  points more failing tests within ±10). The networks of `conv_hazard` and
  `conv_stack` learned the 0.5 labels: at 0.25 the tool is `speed_hazard`,
  until networks learn the 0.25 labels (step 2).
* **No `Initialize`:** keep the built-in weights current, and regenerate them
  with `uv run python -m sdc_minimizer.strategies.curve_danger` after every
  model change (done for Path 6; Path 5 did not change `curve_danger`).
  `speed_hazard` has no built-in speed model: without `Initialize` it answers
  with `curve_danger`'s built-in model and its tuned threshold (0.537). The
  road-start check needs no `Initialize`; input R does. `conv_hazard` is built
  in: networks, speed model and threshold (0.279); without `Initialize`,
  `conv_stack` is `conv_hazard`.

#### Path 3: a dedicated "where" model inside the failing curve (2–3 days)

* **Idea:** once a failure is predicted, choose the point with a second model
  trained only on failing curves. Inputs: curve entry, apex, arc end, radius,
  predicted entry speed. The target is the offset of the exit from the apex.
  Answer the median of its distribution.
* **Why:** the median distance has reached its target, but with
  `speed_hazard` only 41 % of the failures we found were answered within ±5
  points (`conv_stack`: 82 %), and 15 % were more than 20 points off, usually
  in the wrong curve. A stated tolerance of a few points would make this
  matter.
* **Measure:** within ±5 and ±10 on found failures, and the median distance.

#### Path 8: a convolutional hazard model (done: shipped as `conv_hazard`)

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
  gives PyTorch's logits within 6e-6; the threshold looked like the limit
  (fact 24), until Path 9 (fact 27).
* **Caveat:** two blend weights that tie on Frenetic roads differ by 0.9 points
  on ours, so expect about 79–80 % on new roads of this kind.
* **Shipped** on 19 Dec as `conv_hazard`: the 5 networks of all 34
  collections alone, 79.1 % (see "Ship a pre-trained model" above). For a
  score like the one the organizers suggest, the median answer is as good as
  the alternatives (fact 25).

#### Path 4: more training data (done: not shipped; its roads train `conv_hazard`)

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
| Path 8: averaged with Path 4's ensemble at the weight the Frenetic roads choose (0.9) | No gain on our roads: 79.12 % against 79.15 % for the networks alone (0.8 makes 80.02 %, but only our roads choose it). Shipped alone. |
| Path 8: the likeliest point, or the point of the best expected score 1 / (1 + distance / c), instead of the median | No gain: the scores move by less than 0.01 (fact 25). |
| Path 8 in the image: GELU by its tanh approximation, or by a lookup table | The tanh form is faster but moves the logits by 2.4e-3; the table is not faster. The image keeps the exact GELU. |
| Path 9: seven threshold rules instead of `calibrated` (`tuned`, the failure rate, the Frenetic slope, a floor of unseen failures, a prior at the Frenetic calibration, smoothing, bagging) | No gain where it counts: +0.06 points at best on 20 Frenetic campaigns. On our roads some make up to 79.7 %, by fitting one noisy bin (fact 27). |
| Path 9: a recalibration of the networks' hazard at every point, `sigmoid(a + b logit)`, on the training roads | **Worse:** 78.86 % against 79.21 % (10 seeds). |
| Path 9: the networks' logit as one more input of `speed_hazard` | **Worse:** 78.64 %; it changes about 73 decisions per seed, more of them for the worse. |
| Path 9: `conv_stack`'s combination fitted on `speed_hazard`'s out-of-sample P(fail) (5 inner folds) | **Worse** than in sample: 79.91 % and 79.79 % on seeds 42 and 43, against 80.25 % and 80.02 %, with 5 times the fits. |

**Lesson:** the per-point hazard structure of `curve_danger` is the right
backbone. Better per-point inputs paid off when they came from what the car
*does on average and predictably* (its speed). For the lateral position, the
gains can only come from modelling the **extremes** of the car's behaviour,
not its average, and near misses are not simply small failures. Path 4 adds:
the biggest gain came from **more roads with a flexible model**, not from new
inputs; and with 18,000 roads even the extremes of the drift are learnable,
but the boosted hazard model already knows what they tell. Path 8 adds: a
model that reads the whole road ranks better than more inputs for a
point-by-point model, and once the ranking is there, the threshold looks like
the limit. Path 9 adds: it is not (fact 27); what a model trained elsewhere
misses on a new campaign, a small model of that campaign can correct (fact
28).

### Suggested plan until 15 January 2027

| Week | Focus |
|---|---|
| 13 Dec | **Done:** the base (PRs #1–#3); Path 1, shipped as `speed_hazard` (PR #4). Probes for the next steps. |
| 14–20 Dec | **Done:** `speed_hazard` as the image default; Path 6 (road start); Path 7 (physics speed profile, not shipped); Path 5's first step, the threshold (PRs #6 and #5); Path 4 and the probe of Path 2 (experiments, PR #8); the name, CurveCut, the image on ghcr.io (`v1.0.1`), the licence (GPL-3.0-or-later) and the authors in the README (17 Dec); Path 8 (experiments, PR #9, 17 Dec); what the organizers said in the forum; `conv_hazard`, Path 8 shipped as the image default (PR #10, 19 Dec); Path 9 and `conv_stack`, the image default from `v1.2.0` (PR #11, 20 Dec), which reaches 80 %; the official evaluator on both images (20 Dec); `v1.2.0` tagged, its published image checked offline and with the official evaluator, and the submission, pull request #69 to the competition repository (20 Dec). **Next:** the tool paper. |
| 21–27 Dec | The tool paper's first draft, started on 20 Dec in `docs/paper/` (about 2.5 pages; the participants' papers of 2025 and 2026 have 2) (the submission was done on 20 Dec, and the scope stays closed at 80 %). If time allows: the networks at OOB threshold 0.25. |
| 28 Dec – 3 Jan | The tool paper (due 20 Feb). Only if the scope is reopened: the networks at 0.25, then Path 3. |
| 4–10 Jan | The tool paper. A last official run on the published image. |
| 11–15 Jan | If anything changed: a new tag and pull request #69 updated (the last version before the deadline is the one evaluated). |

After the submission, the same numbers and lessons feed the tool paper
(20 Feb).

---

## 5. Reproduce the numbers on this page

```bash
make sensodat-up                                  # once: data into MongoDB + local cache
make eval-local STRATEGY=conv_stack               # 5-fold CV; also never_fails, random_point, max_curvature, curve_danger, speed_hazard, conv_hazard
make eval-local STRATEGY=speed_hazard ARGS="--oob-threshold 0.25"
make docker-build && make docker-run              # the image's default strategy is conv_stack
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
uv run --with scikit-learn python experiments/path8_sequence_model.py --part inputs   # Path 8; then --part train (--with torch), blend, evaluate, answers, export
uv run python experiments/path9_campaign_stack.py --part rules   # Path 9, 2 minutes; then --part stack, campaigns
uv run python experiments/next_steps_probes.py --part records    # then --part mistakes, road-start, learning-curve, ...
```

Paths 1, 2 (probe), 4, 5, 6, 7, 8 and 9 and the probes for the next steps are in
`experiments/`, with every command and table in
[experiments/README.md](../experiments/README.md).
The older probes behind facts 2–7 and the first rows of "What we already tried"
(exit point, arc features, road-level boosting, cornering demand, lateral
drift) were one-off scripts and are not in the repository yet.
