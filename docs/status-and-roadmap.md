# Status and roadmap

*Last updated: 2026-12-13. Unless stated otherwise, numbers come from the code at
commit `2c94c7e` (PR #2, merged into `feat/base-repository`), on SensoDat
`campaign_11_frenetic` with the default OOB threshold 0.5.*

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
| Time to initialize | 2.7 s to fit on 866 tests, plus 1.9 s to receive them | **Fine.** Not where the competition is decided now. Keep it under about 10 s. |
| Time to minimize | 0.33 ms per road in the tool; about 7 ms with the evaluator, MongoDB and Docker | **Fine.** Keep it under about 1 ms. |
| Accuracy | **70.6 %** right pass/fail decisions (65.5 % for always `-1`); **11 road points** median distance on the failures found | **This is the work.** We just passed the trivial baseline. |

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
* **Four strategies**, selected with `SDC_STRATEGY` (table below).

### Strategies and results

5-fold cross-validation (`make eval-local STRATEGY=<name>`), 866 tests, 299 of
them failing:

| Strategy | Idea | Right pass/fail | Median distance (failures found) | Predicted failures (right) | Exact match |
|---|---|---|---|---|---|
| `never_fails` | always `-1` | 65.5 % | n/a | 0 | 65.5 % |
| `random_point` | random index | 34.5 % | 61 points | 866 (299) | 0.2 % |
| `max_curvature` | sharpest turn, if sharp enough | 43.1 % | 21 points | 718 (262) | 13.3 % |
| **`curve_danger`** | per-point hazard model on curve shape | **70.6 %** | **11 points** | 150 (97) | 59.6 % |

The official evaluator, run against `curve_danger`, trains and tests on the
same 866 tests, so its numbers are slightly optimistic: 72.2 % right decisions,
a 10-point median distance, and 142 failures predicted, of which 100 were real.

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

> **Not on `main` yet, and not the image default yet.** `main` stopped at PR #1.
> PR #2 (`curve_danger` and the new metrics) was merged into
> `feat/base-repository` afterwards. The Docker image still defaults to
> `max_curvature`, which scores **below** always `-1`. Both are the first items
> in [Open items](#open-items-before-submission).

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

#### Automated checks: 112 unit tests (`make test`, about 12 s)

| File | Tests | What it protects |
|---|---|---|
| `test_geometry.py` | 8 | the lane is on the right; OOB fraction and threshold (strictly greater than); nearest-point ties; curvature sign and value |
| `test_ground_truth.py` | 10 | the label rules: in-lane car passes, known exit point, left and right exits, first OOB only, the road-start case, gradual drift at 0.5 and 0.25, valid labels on SensoDat |
| `test_server.py` | 34 | the gRPC contract for every strategy: `Name`, `Minimize` without `Initialize`, empty streams and roads, a failing `fit` (answers `ok=false`, keeps serving), a failing `predict` (answers `-1`), out-of-range answers clamped, large messages |
| `test_strategies.py` | 24 | the registry; every strategy answers a valid index, trained or not; the threshold and median logic of `max_curvature` and `curve_danger` |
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
| Bring `feat/base-repository` (with PR #2) into `main` | `main` misses `curve_danger` and the new metrics | minutes |
| Make the final strategy the image default (`DEFAULT_STRATEGY` in `config.py` and `SDC_STRATEGY` in `tool/Dockerfile`) | the image now defaults to `max_curvature`: 43.1 %, below always `-1` | minutes |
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
| 99 % right pass/fail decisions | 70.6 % | **Unknown.** It depends on how much of the outcome the road shape decides. SensoDat has no repeated runs of the same road, so we cannot measure the simulator's own randomness. Our best signal separates roads with AUC 0.73. |
| 99 % of answers within a few points | 9 % within ±5 of all failing tests; median distance 11 on found failures | **Possible in principle at ±2.** The label noise (fact 7) is only 1–3 points. The limit is predicting the car, not the label. |
| 99 % exact index | 0.7 % on failing tests | **Not possible.** The label jumps 1–3 points between car samples, so even a perfect model would hit it only about half of the time. |

So "99 %" is a direction, not a target anyone can reach. In a competition
without a leaderboard, the practical goal is to be **as close as the data
allows**, and closer than the other tools.

**Realistic targets for the submission, to measure progress:**

| Metric (5-fold CV) | Now | Target 15 Jan |
|---|---|---|
| Right pass/fail decisions | 70.6 % | 75 % or more |
| Pass/fail AUC | 0.72 | 0.78 or more |
| Failures found (recall) | 32 % | 45 % or more, at the same precision (about 65 %) |
| Median distance, failures found | 11 points | 7 points or less |
| Initialization / answer time | 2.7 s / 0.33 ms | under 10 s / under 1 ms |

---

## 4. Paths forward

### What we already tried (do not repeat)

All of these were cross-validated on SensoDat:

| Idea | Result |
|---|---|
| Tune for exact match | Always answers `-1`: no gain over `never_fails`. |
| "The car leaves at the end of the arc" (exit tangent point) as a feature | No gain: AUC 0.722 → 0.717, ±10 37.5 % → 38.8 % (noise). The exit is about 12 points before the arc end. |
| Gradient boosting on road-level summaries (curve counts, tightest radius, total turn, straights, S-bends) | **Worse** than `curve_danger`: 65.2 % vs 70.9 % right decisions, AUC 0.63 vs 0.73. Summaries lose *where* the danger is. |
| Predicted cornering demand (predicted speed² × curvature) | No signal: AUC 0.52. The autopilot slows down for curves, so the planned demand is similar on every road. |
| Peak of the predicted lateral drift | No signal: AUC 0.54. The model learns the car's *typical* drift; failures are the rare extremes. |

**Lesson:** the per-point hazard structure of `curve_danger` is the right
backbone. The gains will come from **better per-point inputs** and from
modelling the **extremes** of the car's behaviour, not its average.

### Ranked paths

#### Path 1: better per-point inputs for the hazard model (highest priority)

* **Idea:** keep `curve_danger`, and give every road point inputs that describe
  what the car is *doing* there, not only the road shape:
  * the car's **predicted speed**. Speed is predictable from geometry alone:
    R² 0.82, measured on about 75 thousand trajectory samples;
  * the **predicted lateral offset** (R² 0.62, mean error 0.37 m) and how
    fast it changes;
  * **entry speed versus curve radius**, the mismatch that makes the car go
    wide (fact 5);
  * **curvature rate of change**: abrupt transitions and S-bends, where the
    car must switch direction.
* **Why it should work:** these models learn from **about 75 thousand car positions**
  instead of only 299 failure labels. As inputs, they add information without
  asking the small label set to learn everything.
* **Measure:** AUC, right decisions and median distance with
  `make eval-local STRATEGY=curve_danger`.
* **Effort:** 2–4 days. Watch the initialization time: the extra models are
  trained in `fit`.

#### Path 2: model the extremes of the drift, not the average

* **Idea:** for every road point, predict the **probability that the car's
  offset leaves the safe band** (more than 2.5 m from the lane centre), instead
  of the expected offset. Use quantile regression or classification on the
  trajectory samples, then feed that probability into the hazard (Path 1) or
  use it directly as the hazard.
* **Why:** fact 6 and the drift probe show the average is predictable and the
  failures are the tail.
* **Effort:** 3–5 days.

#### Path 3: a dedicated "where" model inside the failing curve

* **Idea:** once a failure is predicted, choose the point with a second model
  trained only on failing curves. Inputs: curve entry, apex, arc end, radius,
  predicted entry speed. The target is the offset of the exit from the apex.
  Answer the median of its distribution.
* **Why:** the median distance (11 points) is the second half of the score.
  With a known curve and no model, the best fixed point gives 9 points; a
  model with speed inputs should do better.
* **Measure:** median distance on found failures; within ±5 and ±10.
* **Effort:** 2–3 days, after Path 1.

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
  model change.
* **Effort:** 1–2 days.

### Suggested plan until 15 January 2027

| Week | Focus |
|---|---|
| 14–20 Dec | Open items (merge to `main`, image default). Path 1: speed and offset models as hazard inputs. |
| 21–27 Dec | Path 2 (drift extremes). Keep whatever improves CV. |
| 28 Dec – 3 Jan | Path 3 (where model). Path 4 (more data), starting with the download and the settings check. |
| 4–10 Jan | Path 5. Feature freeze, regenerate built-in weights, final CV and official run. |
| 11–15 Jan | Submission: final name, pre-built image, offline check, pull request to the competition repository. |

After the submission, the same numbers and lessons feed the tool paper
(20 Feb).

---

## 5. Reproduce the numbers on this page

```bash
make sensodat-up                                  # once: data into MongoDB + local cache
make eval-local STRATEGY=curve_danger             # 5-fold CV; also never_fails, random_point, max_curvature
make eval-local STRATEGY=curve_danger ARGS="--oob-threshold 0.25"
make docker-build && make docker-run STRATEGY=curve_danger
make eval-official                                # second terminal: the official evaluator
make verify-ground-truth                          # our labels vs the evaluator's
make test && make lint
```

The probes behind "What the data has taught us" and "What we already tried"
(exit point, arc features, road-level boosting, cornering demand, lateral drift)
were one-off scripts and are not in the repository yet. Moving them to an
`experiments/` folder would make them repeatable.
