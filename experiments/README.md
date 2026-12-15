# Experiments

Repeatable experiments behind the decisions in
[docs/status-and-roadmap.md](../docs/status-and-roadmap.md). Nothing here ships
in the Docker image.

Every script reads the local SensoDat cache (run `make sensodat-up` once) and
writes one CSV row per seed and variant to `results/experiments/`. Git ignores
`results/`, so the tables on this page are the record; rerun a script to check
them.

## Path 1: better per-point inputs for the hazard model

Script: [`path1_hazard_inputs.py`](path1_hazard_inputs.py). Outcome: the
[`speed_hazard`](../tool/src/sdc_minimizer/strategies/speed_hazard.py) strategy.

**The question.** `curve_danger` describes every road point by the shape of its
curve. Does it improve when every point also gets inputs about what the *car*
does there? Those inputs can be learned from the ~75 thousand trajectory
positions that `Initialize` streams, instead of from the 299 failure labels
only.

### How we measured

* Data: SensoDat `campaign_11_frenetic`, 866 tests. OOB threshold 0.5 (299
  failing) unless stated.
* 5-fold cross-validation, repeated with seeds 42 to 46. The folds are the ones
  `make eval-local ARGS="--seed <s>"` uses.
* Everything learned from data is fitted on the training folds only: the
  driver models, the hazard weights and the pass/fail threshold.
* `base` is `curve_danger` on the same folds. The other rows are the **paired
  difference** from `base`, mean ± standard deviation over the 5 seeds.
* Metrics, as in `make eval-local`: right pass/fail decisions (the headline),
  AUC of the predicted P(fail), median and mean distance on the failures found
  (road points), recall, and the share of failing tests answered within ±10
  points.

### The candidate inputs

| Group | Inputs at every road point | Needs |
|---|---|---|
| **C**, curvature dynamics | how fast the curvature changes; the fastest change within ±10 points; how strongly the road switches direction | the road only |
| **S**, speed | predicted speed; cornering demand speed² × curvature; fastest predicted speed over the previous 25 points | speed model |
| **E**, curve entry | in a curve and its exit zone: predicted speed at the curve start and 10 points before it; entry demand speed² / radius; speed to lose from the approach to the apex | speed model |
| **O**, lateral position | predicted offset from the centre line; margin to the lane edge on the outside of the turn; smallest margin over the next 10 points; drift rate; how far the outer margin falls below 2 m | offset model |

The **driver models** see the road around a point: its distance from the start,
its curvature, and the curvature over three windows ahead and two behind (18
inputs). From that they predict the car's **speed** and its **lateral offset**
from the centre line. The trajectory has no time stamps, but it is recorded at a
fixed rate, so the distance between consecutive car positions is proportional
to the speed.

### Result 1: the road shape predicts the speed well, the offset much less

R² on unseen roads (5 folds split by road), about 75 thousand samples per target:

| Driver model | Speed | Lateral offset |
|---|---|---|
| linear (numpy) | 0.380 | 0.419 |
| additive linear splines (numpy) | **0.817** | 0.460 |
| two-stage splines: the offset model also sees the predicted speed² × curvature | 0.817 | 0.571 |
| gradient boosting (scikit-learn) | 0.847 | 0.621 |

### Result 2: speed and curvature dynamics make curve_danger better

Driver models: numpy splines. Training roads got cross-fitted driver inputs
(from models that never saw them). Threshold 0.5:

| Variant | Right decisions | AUC | Median distance | Mean distance | Recall | Within ±10 |
|---|---|---|---|---|---|---|
| `base` (curve_danger) | 70.67 % ± 0.34 | 0.725 | 11.0 | 22.0 | 32.8 % | 15.5 % |
| +C | +0.55 ± 0.29 | +0.004 | +0.4 | −0.6 | +1.7 | +0.9 |
| +S | +0.05 ± 0.28 | +0.008 | −2.0 | −0.2 | +2.3 | +3.7 |
| +E | +0.46 ± 0.53 | +0.012 | −2.6 | −3.5 | +4.0 | +6.0 |
| +O | −0.05 ± 0.60 | −0.001 | 0.0 | −0.4 | +0.1 | +0.5 |
| +S+E | +0.92 ± 0.39 | +0.019 | −4.0 | −4.7 | +6.4 | +11.6 |
| **+C+S+E** | **+1.16 ± 0.41** | **+0.028** | **−4.0** | −4.5 | **+9.5** | **+12.7** |
| +S+E+O | +0.79 ± 0.43 | +0.018 | −3.8 | −3.8 | +6.9 | +11.0 |
| all | +1.04 ± 0.21 | +0.028 | −3.6 | −4.3 | +10.3 | +12.3 |

Differences in percentage points and road points. **+C+S+E** makes the most
right decisions and ties for the smallest median distance: 7 points instead of
11, in every seed. It finds 42 % of the failures instead of 33 %, at about the
same precision (64 to 65 %).

### Result 3: what did not help, and one trade-off

* **The lateral offset (group O), with any driver model.** With the two-stage
  offset model (R² 0.57), `all` versus `+C+S+E` changes the right decisions by
  +0.09 points (−0.8 to +1.4 across seeds), the AUC by −0.001 in every seed, and
  the median distance by −0.4 points. That is noise, for one more model to fit.
  The model learns the car's *typical* position; failures are its rare
  extremes (Path 2).
* **Cross-fitting the driver inputs of the training roads.** Fitting the speed
  model once on all training roads and using its in-sample predictions gives
  the same result: `+C+S+E` +1.39 ± 0.83 points, AUC +0.028, median distance
  −4.0 (cross-fitted: +1.16, +0.028, −4.0). So `speed_hazard` fits the speed
  model once, which saves five fits in `Initialize`.
* **Trade-off: a stronger speed model needs a new dependency.** Gradient
  boosting (scikit-learn) predicts the speed a little better (R² 0.85 against
  0.82). Used in-sample, the way `speed_hazard` ships, it makes 0.9 more right
  decisions per 100 tests than the splines with `+C+S+E` (better in all 5
  seeds, by 0.2 to 2.4). But it ranks the roads no better (AUC +0.002), its
  median distance is 8 instead of 7 in 3 of the 5 seeds, and the image would
  need scikit-learn. Its in-sample offset model also overfits the training
  roads, so `all` drops to +0.79. With cross-fitted inputs the gap is the
  same: `+S+E` gains +1.78 ± 0.97 with gradient boosting and +0.92 ± 0.39 with
  splines. We keep numpy for now; this stays an open option.

| Variant (driver inputs in-sample) | Splines: right decisions | Gradient boosting: right decisions | Splines: median distance | Gradient boosting: median distance |
|---|---|---|---|---|
| +S+E | +1.18 ± 0.42 | +2.13 ± 0.81 | −4.2 | −4.1 |
| +C+S+E | +1.39 ± 0.83 | +2.29 ± 0.69 | −4.0 | −3.4 |
| all | +1.66 ± 0.28 | +0.79 ± 0.18 | −3.4 | −2.4 |

### Result 4: the gain holds at threshold 0.25

At threshold 0.25, 663 of the 866 tests fail. Spline driver models, cross-fitted:

| Variant | Right decisions | AUC | Median distance | Recall | Within ±10 |
|---|---|---|---|---|---|
| `base` (curve_danger) | 80.65 % ± 0.26 | 0.798 | 13.0 | 93.2 % | 41.9 % |
| +C | −0.28 ± 0.66 | +0.011 | −1.4 | +0.0 | +3.3 |
| +S+E | +0.72 ± 0.31 | +0.006 | −3.0 | +0.3 | +5.6 |
| **+C+S+E** | **+0.67 ± 0.61** | +0.011 | −3.6 | +0.2 | +6.8 |
| all | +0.07 ± 0.72 | +0.018 | −5.6 | −2.3 | +9.0 |

With the speed model fitted in-sample, as shipped, `+C+S+E` gives +0.53 ± 0.74
points of right decisions, AUC +0.012 and a median distance 3.6 points shorter.

Here the offset inputs (`all`) do help localization: the median distance is 7
or 8 points instead of 9 or 10, because at 0.25 a smaller part of the car has to
cross the line. But they cost 0.6 points of right decisions against `+C+S+E`,
and right decisions come first in our reading of the rules.

### Decision

Ship **C + S + E**, with the numpy spline speed model fitted once on all
`Initialize` trajectories: the
[`speed_hazard`](../tool/src/sdc_minimizer/strategies/speed_hazard.py)
strategy. It needs no new dependency. The offset inputs stay here, as the
starting point of Path 2 (model the extremes of the drift, not its average).

The shipped strategy reproduces the experiment exactly: `make eval-local
STRATEGY=speed_hazard` (seed 42) gives the same 73.1 % right decisions and 188
predicted failures as the in-sample `+C+S+E` row of seed 42.

| `make eval-local`, seed 42 | `curve_danger` | `speed_hazard` |
|---|---|---|
| Right pass/fail decisions | 70.6 % | **73.1 %** |
| Median distance, found failures | 11 points (n = 97) | **7 points** (n = 127) |
| Precision / recall | 64.7 % / 32.4 % | 67.6 % / 42.5 % |
| Failing tests answered within ±10 points | 15.1 % | 28.1 % |
| Exact match, all tests (strictest reading) | 59.6 % | 58.7 % |
| Fit time per fold / answer time | 4.1 s / 0.31 ms | 5.7 s / 1.24 ms |

Seed 42 is a good seed for `speed_hazard`. Over the 5 seeds the gain in right
decisions is +1.4 points, not +2.5.

### Reproduce

```bash
# Result 1
uv run --with scikit-learn python experiments/path1_hazard_inputs.py --part driver --compare-hgb
# Result 2
uv run python experiments/path1_hazard_inputs.py --part hazard
# Result 3
uv run python experiments/path1_hazard_inputs.py --part hazard --model two_stage --variants base,+O,+S+E,+C+S+E,+S+E+O,all
uv run python experiments/path1_hazard_inputs.py --part hazard --in-sample --variants base,+S+E,+C+S+E,all
uv run --with scikit-learn python experiments/path1_hazard_inputs.py --part hazard --model hgb --variants base,+C,+S,+E,+O,+S+E,all
uv run --with scikit-learn python experiments/path1_hazard_inputs.py --part hazard --model hgb --in-sample --variants base,+S+E,+C+S+E,all
# Result 4
uv run python experiments/path1_hazard_inputs.py --part hazard --oob-threshold 0.25 --variants base,+C,+S+E,+C+S+E,all
uv run python experiments/path1_hazard_inputs.py --part hazard --oob-threshold 0.25 --in-sample --variants base,+C+S+E
```

A full run of `--part hazard` takes about 5 minutes (spline) to 15 minutes
(gradient boosting, cross-fitted) on a laptop.

## Probes for the next steps (2026-12-14)

Script: [`next_steps_probes.py`](next_steps_probes.py). Outcome: the ranked
next steps in [docs/status-and-roadmap.md](../docs/status-and-roadmap.md),
section 4.

**The question.** After Path 1, where is `speed_hazard` still wrong, and which
next step can fix the most of it? Same data and folds as Path 1: 5 seeds (42 to
46) × 5 folds, OOB threshold 0.5, `speed_hazard` and `curve_danger` exactly as
they ship.

### What kind of mistakes are left (`--part mistakes`)

| Per 866 tests, mean of 5 seeds | `curve_danger` | `speed_hazard` |
|---|---|---|
| Right decisions / AUC | 70.67 % / 0.725 | 72.06 % / 0.753 |
| Missed failures / false alarms / found failures | 201 / 53 / 98 | 174 / 68 / 125 |
| Wrong decisions within 0.1 of the threshold | 64 | 74 |
| Missed failures with P(fail) below 0.25 | 58 | 60 |
| Tuned threshold, range over the folds | 0.50 to 0.59 | 0.46 to 0.57 |
| Right decisions with a fixed threshold of 0.5 | 70.30 % | 72.61 % |
| Right decisions with the best threshold chosen on the test roads | 71.62 % | 73.00 % |
| Found failures within ±2 / ±5 / ±10 points; more than 20 off | 12 / 26 / 47 %; 32 % | 14 / 37 / 67 %; 17 % |
| If every failing road were answered: median distance, within ±10 | 13, 38 % | 10, 54 % |

A fixed 0.5 instead of the tuned threshold changes `speed_hazard`'s right
decisions by +0.12, −0.46, +0.46, +1.62 and +1.04 points in the 5 seeds, and
`curve_danger`'s by −0.37 on average. So it is not a rule yet (Path 5).

`speed_hazard`'s P(fail) is close to calibrated (pooled over the 5 seeds):

| P(fail) bin | 0–0.1 | 0.1–0.2 | 0.2–0.3 | 0.3–0.4 | 0.4–0.5 | 0.5–0.6 | 0.6–0.7 | 0.7–1 |
|---|---|---|---|---|---|---|---|---|
| Mean P(fail) | 0.07 | 0.15 | 0.25 | 0.35 | 0.45 | 0.55 | 0.65 | 0.82 |
| Share failing | 0.08 | 0.14 | 0.29 | 0.40 | 0.40 | 0.55 | 0.72 | 0.72 |
| Tests per seed | 79 | 200 | 172 | 126 | 94 | 74 | 42 | 79 |

Operating points of `speed_hazard` (a fixed P(fail) threshold for all folds):

| Predict a failure when P(fail) ≥ | Right decisions | Failures found | Median distance | Failing tests within ±10 |
|---|---|---|---|---|
| 0.3 | 67.34 % | 72.1 % | 8.6 | 42.2 % |
| 0.4 | 70.39 % | 55.5 % | 8.2 | 34.2 % |
| 0.5 | 72.61 % | 42.9 % | 7.0 | 28.6 % |
| the tuned threshold (as shipped) | 72.06 % | 41.8 % | 7.0 | 28.2 % |

### Failures at the road start (`--part road-start`, `--part twins`)

10 of the 299 failures are labelled at road points 0–2. All 10 roads come back
near their start: the smallest distance between road points 0–10 and road
points 40 and later is below 10 m.

| The road comes back near its start, within | Roads | Fail at points 0–2 | Fail later | Pass |
|---|---|---|---|---|
| 5 m | 7 | 3 | 2 | 2 |
| 8 m | 18 | 9 | 2 | 7 |
| 10 m | 22 | 10 | 3 | 9 |
| 12 m | 28 | 10 | 4 | 14 |
| 15 m | 42 | 10 | 9 | 23 |

* On 5 roads, a car 2.5 m into the road on the lane centre is already outside
  the evaluator's lane polygon. The first recorded position is OOB on exactly
  these 5 roads, and the rule "answer the road point nearest to that start
  position" gives 1, 2, 1, 2 and 193 for labels 1, 2, 2, 2 and 196.
* On the other 6 start failures, the car moves backwards past road point 0
  within 2–4 s.
* `--part twins`: no two roads are alike (the closest other road differs in
  curvature by at least 0.0197 1/m somewhere; median 0.0367). Only 5 roads equal
  a failing road up to 30 points after its failure. All 5 are twins of start
  failures that do not come back near their start, and all 5 pass.
* [Path 6](#path-6-failures-at-the-road-start) below turns both kinds of start
  failure into a check and a model input.

The rules applied to `speed_hazard`'s cross-validated answers (mean of 5 seeds;
the 10 m was chosen by looking at all 866 roads):

| Answers | Right decisions | Median distance | Mean distance | Failing tests within ±5 | Within ±10 | Exact match | Failures found |
|---|---|---|---|---|---|---|---|
| `speed_hazard` | 72.06 % | 7.0 | 17.5 | 15.5 % | 28.2 % | 57.9 % | 125 |
| + start position outside the lane polygon | 72.54 % | 7.0 | 16.6 | 17.2 % | 29.8 % | 58.2 % | 129 |
| + answer 0 on every road that comes back within 10 m | 72.42 % | 6.6 | 15.7 | 19.2 % | 32.5 % | 57.9 % | 137 |

### Learning curve (`--part learning-curve`)

`speed_hazard` trained on a random part of each training fold (the same test
folds), paired with the full fold:

| Training roads per fold | Right decisions | AUC | Median distance |
|---|---|---|---|
| about 173 (25 %) | 69.05 % (−3.00) | 0.722 (−0.031 ± 0.014) | 8.6 |
| about 346 (50 %) | 70.44 % (−1.62) | 0.739 (−0.015 ± 0.005) | 7.6 |
| about 520 (75 %) | 71.92 % (−0.14) | 0.748 (−0.006 ± 0.003) | 7.2 |
| 693 (100 %) | 72.06 % | 0.753 | 7.0 |

The AUC grows by about 0.015 per doubling and has not levelled off: more data
of the same kind should still help (Path 4).

### Near misses (`--part near-miss`)

`speed_hazard` fitted with the labels at a lower OOB threshold, scored against
the 0.5 labels:

| P(fail) learned from the labels at | AUC against the 0.5 labels |
|---|---|
| 0.1 (797 roads failing) | 0.576 |
| 0.25 (663 roads failing) | 0.649 |
| 0.5 (299 roads failing) | **0.753** |
| 0.25 and 0.5, logits added | 0.707 |
| 0.1, 0.25 and 0.5, logits added | 0.644 |

Near misses happen in other places than the real failures, so they are no
shortcut to more failure labels (Path 2).

### Physics speed profile (`--part physics-speed`)

A speed limit from the curvature, `min(v_max, sqrt(a_lat / |curvature|))` on a
smoothed curvature, then a forward pass that accelerates from a standing start
and a backward pass that brakes before curves. Its 6 parameters are fitted by a
coordinate search on the training roads. Speed R² on unseen roads (5 folds split
by road, seed 42, 75,062 samples):

| Speed model | R² |
|---|---|
| physics profile alone | 0.314 |
| additive linear splines (as shipped) | 0.816 |
| splines + the physics profile as one more input | **0.842** |
| gradient boosting (Result 1 above, other folds) | 0.847 |

The search is crude: the smoothing window stopped at its 15-point limit. A
better fit should make the profile stronger on its own (Path 7).

### Reproduce

```bash
uv run python experiments/next_steps_probes.py --part records         # about 3 minutes; the next three need it
uv run python experiments/next_steps_probes.py --part mistakes
uv run python experiments/next_steps_probes.py --part road-start
uv run python experiments/next_steps_probes.py --part learning-curve  # about 4 minutes
uv run python experiments/next_steps_probes.py --part twins
uv run python experiments/next_steps_probes.py --part near-miss       # about 8 minutes
uv run python experiments/next_steps_probes.py --part physics-speed   # about 2 minutes
```

## Path 6: failures at the road start

Script: [`path6_road_start.py`](path6_road_start.py). Outcome: a road-start
check in `curve_danger` (and so in `speed_hazard`) and input R of
`speed_hazard`, both from
[`road_start.py`](../tool/src/sdc_minimizer/road_start.py).

**The question.** 10 of the 299 failures are labelled at road points 0–2 (see
the probe above). Can the tool answer them right, and what does that cost on
the other roads?

### Two mechanisms

* **The car starts outside the lane (5 roads).** The evaluator's lane is a
  one-sided buffer of the centre line. When a later part of the road runs back
  over the start, that buffer leaves out the start of the lane, and the car's
  first recorded position is already out of bounds. Our geometry code is the
  evaluator's, so a check finds these roads without any model. It flags the
  same 5 roads for any start from 2.3 to 5 m into the road and 2 to 3 m right
  of the centre line. Its answer, the road point nearest to the start, is 1, 2,
  1, 2 and 193 for labels 1, 2, 2, 2 and 196.
* **The car rolls back off the start (6 roads).** The car rolls 2.6 to 2.9 m
  backwards, behind road point 0, where the lane polygon ends, and never drives
  off. On all 6 roads a later part of the road passes within 5 m of the point
  5 m behind road point 0. 13 roads do that: these 6, 3 of the first kind, 1
  that fails at point 8 and 3 that pass. Where the later part crosses about
  10 m behind the start (2 roads), the car drives off normally. We do not know
  why the car rolls back.

The first becomes a rule: `curve_danger` checks it before its hazard model and
leaves these roads out of its training. The second becomes input R of
`speed_hazard`'s hazard model: 1 at road point 0 of a road that passes behind
its start, 0 elsewhere. `Initialize` decides how much it matters.

### How we measured

As in Path 1: 5 seeds × 5 folds, the folds of `make eval-local`, and paired
differences on the same folds. `base` is `speed_hazard` before Path 6; its
answers equal the earlier runs exactly.

| Variant | What it adds to `base` |
|---|---|
| `rule` | the start check |
| `rule+near` | and an input for roads that come back within 10 m of their start (the probe's definition, fixed before this experiment) |
| `rule+behind` | and input R as shipped. We defined it after looking at the roads that come back near their start, so its numbers are optimistic. |
| `rule+chosen` | and input R with both distances chosen inside each training fold (5 distances behind the start × 4 radii), by how well they separate the training roads that fail at the start. This is the honest estimate for `rule+behind`. |

### Result: +0.85 points of right decisions, 4.5 points more failing tests within ±10

Mean of 5 seeds. In brackets: the paired difference from `base` and the number
of seeds where it is positive.

| Variant | Right decisions | AUC | Failures found | Median distance | Failing tests within ±5 | Within ±10 | Start failures found (of 10) | False alarms |
|---|---|---|---|---|---|---|---|---|
| `base` | 72.06 % | 0.7532 | 125.0 | 7.0 | 15.5 % | 28.2 % | 0.8 | 68.0 |
| `rule` | 72.61 % (+0.55, 4) | 0.7577 | 133.6 | 6.8 | 18.2 % | 30.6 % | 4.0 | 71.8 |
| `rule+near` | 71.71 % (−0.35, 2) | 0.7616 | 136.2 | 7.0 | 17.7 % | 30.8 % | 5.0 | 82.2 |
| **`rule+behind`** | **72.91 % (+0.85, 4)** | **0.7655** | **139.4** | 6.8 | **19.2 %** | **32.6 %** | **10.0** | 75.0 |
| `rule+chosen` | 72.89 % (+0.83, 4) | 0.7635 | 138.2 | 6.9 | 18.9 % | 32.2 % | 9.0 | 74.0 |
| `curve_danger` | 70.67 % | 0.7252 | 98.0 | 11.0 | 8.5 % | 15.5 % | 1.2 | 53.0 |
| `curve_danger` + the check | 71.52 % (+0.85, 5) | 0.7307 | 104.6 | 9.8 | 10.8 % | 18.2 % | 5.0 | 52.2 |

* **Where the gain comes from.** On the 15 roads of the two mechanisms,
  `rule+behind` makes 8 or 9 more right decisions than `base` in every seed:
  4 or 5 from the check, and 4 from input R (7 failures found, 3 false
  alarms). On the other 851 roads, refitting the model (5 roads fewer, one
  input more) flips 7 to 35 borderline decisions per seed, a net −11 to +7.
  That noise comes from the decision threshold (Path 5), not from the start.
* **Input R is not a lucky choice.** Chosen inside the training folds, the
  distances are (5 m behind, 5 m radius) in 19 of 25 folds and (7.5 m, 2.5 m)
  in 5. The result is within 0.02 points of the shipped definition.
* **"Comes back within 10 m" is too coarse.** It raises P(fail) on all 17 such
  roads, and 9 of them pass: 10 more false alarms than `rule`.
* The AUC goes up in every seed (+0.012 for `rule+behind`).
* `rule+behind` answers 9.8 of the 10 start failures within ±2 points (`base`:
  none), most of them exactly: the exact index on failing tests goes from 0.7 %
  to 3.7 %.

With the official evaluator (it trains and tests on the same 866 tests):

| Official evaluator | Right decisions | Median distance (failures found) | Failing tests within ±10 | Wall time per test |
|---|---|---|---|---|
| `speed_hazard` before Path 6 | 74.2 % | 7 points (119) | 26.8 % | 8.1 ms |
| `speed_hazard` | **75.4 %** | **6 points (136)** | **32.8 %** | 8.1 ms |
| `curve_danger` before Path 6 | 72.2 % | 10 points (100) | 17.4 % | 6.9 ms |
| `curve_danger` | 72.7 % | 10 points (110) | 20.1 % | 6.9 ms |

**Time.** The check costs about 0.13 ms per road. Most of it is the lane
polygon, which is built only for the 4 % of roads that come back within 15 m of
their start; elsewhere the polygon cannot differ from a plain strip. Input R
costs 0.05 ms. Measured in one process, `speed_hazard` answers in 1.76 ms
instead of 1.45 ms, and `curve_danger` in 0.52 ms instead of 0.39 ms. The
check gives the same answers as the full polygon on all 866 roads, at OOB
thresholds 0.5, 0.25 and 0.1.

### At OOB threshold 0.25

At 0.25 the check flags the same 5 roads, and the same 10 failures are at the
road start. `base`, `rule` and `rule+behind`, 5 seeds × 5 folds:

| Threshold 0.25 | Right decisions | AUC | Median distance | Failing tests within ±10 | Start failures within ±2 points (of 10) |
|---|---|---|---|---|---|
| `base` | 81.18 % | 0.8091 | 9.4 | 48.8 % | 0 |
| `rule` | 81.11 % (−0.07, 2) | 0.8104 | 9.0 | 49.5 % | 4.0 |
| `rule+behind` | 81.36 % (+0.19, 3) | 0.8083 | 8.8 | 50.8 % | 9.4 |

* `base` already predicts a failure on 8.8 of the 10 start failures, but never
  answers them at the start. Path 6 moves those answers to the start: failing
  tests within ±10 go up by 2.1 points with `rule+behind`, in all 5 seeds.
* Right decisions and AUC do not change beyond noise (+0.19 ± 0.21 points,
  better in 3 of 5 seeds; AUC −0.001).
* So at 0.25 Path 6 helps the distance and costs nothing.

### Decision

Ship `rule+behind`: the check in `curve_danger` and input R in
`speed_hazard`. `make eval-local` (seed 42) reproduces the seed-42 rows of the
experiment: 72.7 % right decisions for `speed_hazard` and 71.6 % for
`curve_danger`. Seed 42 is now a little below the 5-seed mean of
`speed_hazard` (72.9 %); before Path 6 it was well above it (73.1 % against
72.1 %).

| `make eval-local`, seed 42 | `curve_danger` | `speed_hazard` |
|---|---|---|
| Right pass/fail decisions | 71.6 % | **72.7 %** |
| Median distance, found failures | 10 points (n = 106) | **6.5 points** (n = 136) |
| Precision / recall | 66.7 % / 35.5 % | 65.1 % / 45.5 % |
| Failing tests answered within ±10 points | 18.1 % | 32.1 % |
| Exact match, all tests (strictest reading) | 60.0 % | 58.3 % |
| Fit time per fold / answer time | 5.1 s / 0.70 ms | 7.1 s / 1.74 ms |

The laptop was slower than on the day of the Path 1 table, for the old code
too (1.45 ms per answer instead of 1.24 ms). "Time" above gives the cost of
Path 6 alone.

### Reproduce

```bash
uv run python experiments/path6_road_start.py                     # about 15 minutes
uv run python experiments/path6_road_start.py --oob-threshold 0.25 --variants base,rule,rule+behind
```

## Path 7: a physics speed profile in the speed model

Script: [`path7_physics_speed.py`](path7_physics_speed.py). Outcome:
[`physics_profile.py`](../tool/src/sdc_minimizer/physics_profile.py), tested
but off by default (`SpeedModel(physics=True)` turns it on).

**The question.** `speed_hazard` predicts the car's speed with numpy splines
(R² 0.82 on unseen roads). Gradient boosting predicts it better (0.85), and in
Path 1 that made 0.9 more right decisions per 100 tests. The probe above found
that a physics speed profile, given to the splines as one more input, comes
close. Does it also make more right decisions, without scikit-learn?

### The profile

Three rules give a speed at every road point from the road's shape alone:

1. **A speed limit from the curvature.** The sideways acceleration,
   `speed² × curvature`, stays below a limit, and the speed below a top speed.
   The curvature is smoothed first, much more behind the point (21.6 road
   points) than ahead of it (3.4): the car is still slow just after a curve.
2. **Acceleration.** The car starts from rest at road point 0, and `speed²`
   grows by at most `2 × acceleration` per metre.
3. **Braking.** Before a curve the car brakes at a limited rate, so that it
   reaches the curve's limit in time.

Both passes are running minima over the road (`np.minimum.accumulate`, no loop
over the points). The six parameters are fitted by least squares on the
speed samples: Nelder–Mead on their logarithms, restarted with a smaller first
step when it stalls. Fitted on all 866 roads from a neutral start, they are
`SENSODAT_PROFILE`: lateral limit 0.112, acceleration 0.053, braking 0.065,
top speed 2.65 (metres per trajectory sample), smoothing 21.6 points behind
and 3.35 ahead (in-sample R² 0.800). A second start gives the same values; a
third, with all the smoothing ahead of the point, stalls at R² 0.748.

### Result 1: as good a speed model as gradient boosting

Speed R² on unseen roads (the folds of `make eval-local`, 75,062 samples, mean
of 5 seeds; every standard deviation is below 0.002). The first 40 road points
are where the car accelerates from rest.

| Speed model | All points | First 40 points | The rest |
|---|---|---|---|
| splines (`speed_hazard` as shipped) | 0.817 | 0.850 | 0.489 |
| the profile alone | 0.799 | 0.790 | 0.495 |
| `physics`: splines + the profile, refitted in `Initialize` from `SENSODAT_PROFILE` | **0.848** | 0.889 | **0.560** |
| `physics-fixed`: splines + `SENSODAT_PROFILE`, not refitted | **0.848** | 0.889 | **0.560** |
| `physics-neutral`: splines + the profile fitted on the training roads only, from a neutral start | **0.848** | 0.889 | **0.560** |
| `hgb`: gradient boosting on the splines' 18 inputs | 0.846 | **0.895** | 0.546 |

* With a proper fit the profile alone explains 80 % of the variance (the
  probe's coordinate search: 31 %).
* With the profile, the splines are as accurate as gradient boosting: better
  after the start, a little worse during the acceleration from rest.
* Nothing leaks from the test roads: `physics-neutral`, fitted on the training
  roads only, gives the same R² as `SENSODAT_PROFILE`, fitted on all roads.

### Result 2: better ranking, the same decisions

`speed_hazard` with each speed model, 5 seeds × 5 folds, paired on the same
folds. The decision threshold is tuned on the training roads, as it was when
Path 7 ran (see Path 5 below for the threshold). In brackets: the paired
difference from `splines` and the number of seeds where it is positive.

| Speed model | Right decisions | AUC | Failures found | Median distance | Failing tests within ±5 | Within ±10 | Exact match | False alarms |
|---|---|---|---|---|---|---|---|---|
| `splines` | 72.91 % | 0.7655 | 139.4 | 6.8 | 19.2 % | 32.6 % | 58.11 % | 75.0 |
| `physics` | 72.84 % (−0.07, 3) | 0.7724 (5) | 146.8 | 7.0 | 19.6 % | 33.8 % | 57.07 % | 83.0 |
| `physics-fixed` | 72.98 % (+0.07, 3) | 0.7723 (5) | 147.0 | 6.9 | 19.5 % | 34.0 % | 57.23 % | 82.0 |
| `physics-neutral` | 72.84 % (−0.07, 3) | 0.7724 (5) | 146.0 | 7.0 | 19.6 % | 33.6 % | 57.16 % | 82.2 |
| `hgb` | **73.56 % (+0.65, 4)** | 0.7696 (4) | 141.2 | 6.8 | 20.6 % | 31.4 % | 58.73 % | 71.2 |

* **The profile ranks the roads better:** the AUC goes up by 0.007 in all 5
  seeds, and 7 more failures are found per seed.
* **It does not make more right decisions:** −0.07 ± 0.83 points, better in 3
  of 5 seeds. The failures it adds come with as many false alarms (+8).
* **Gradient boosting does:** +0.65 ± 0.96 points, better in 4 of 5 seeds,
  with 4 fewer false alarms. But it answers fewer failing tests within ±10
  (−1.2 points, better in no seed), and it needs scikit-learn in the image.

### Result 3: the same with the shipped threshold

Path 5 (below) then changed `speed_hazard`'s pass/fail threshold: it is now
calibrated on the training roads instead of tuned. The same run with the
calibrated threshold, where `splines` is `speed_hazard` as shipped:

| Speed model | Right decisions | AUC | Failures found | Median distance | Failing tests within ±5 | Within ±10 | Exact match | False alarms |
|---|---|---|---|---|---|---|---|---|
| `splines` | 73.44 % | 0.7655 | 136.0 | 6.6 | 19.1 % | 32.3 % | 59.03 % | 67.0 |
| `physics` | 73.39 % (−0.05, 2) | 0.7724 (5) | 135.2 | 6.8 | 18.8 % | 32.0 % | 59.01 % | 66.6 |
| `physics-fixed` | 73.39 % (−0.05, 2) | 0.7723 (5) | 135.0 | 6.7 | 18.8 % | 32.0 % | 59.05 % | 66.4 |
| `physics-neutral` | 73.42 % (−0.02, 2) | 0.7724 (5) | 135.2 | 6.8 | 18.9 % | 32.0 % | 59.03 % | 66.4 |
| `hgb` | **73.97 % (+0.53, 4)** | 0.7696 (4) | 131.8 | 6.6 | 19.8 % | 30.0 % | 60.16 % | 58.2 |

* **The profile still makes no more right decisions:** −0.05 ± 0.68 points,
  better in 2 of 5 seeds and worse in 2. With this threshold it no longer
  finds more failures either.
* **Gradient boosting still does:** +0.53 ± 0.68 points, better in 4 of 5
  seeds, with 9 fewer false alarms and 1.1 points more exact matches in every
  seed. It finds 4 fewer failures per seed, and answers 2.3 points fewer
  failing tests within ±10, in every seed.

### Decision

Do not ship the profile: with either threshold, it does not make more right
decisions in at least 4 of 5 seeds, the rule we set beforehand. It stays in
the tool, tested and off by default (`SpeedModel(physics=True)`), so later
experiments can turn it on.

Gradient boosting passes that rule with both thresholds. But it answers fewer
failing tests within ±10 and needs scikit-learn in the image, so it is a team
decision (step 2 of the ranking in the roadmap).

### Reproduce

```bash
uv run python experiments/path7_physics_speed.py --part defaults
uv run --with scikit-learn python experiments/path7_physics_speed.py --part speed
uv run --with scikit-learn python experiments/path7_physics_speed.py --part hazard     # Result 3, about 15 minutes
uv run --with scikit-learn python experiments/path7_physics_speed.py --part hazard --tuned-threshold  # Result 2
```

## Path 5, first step: the pass/fail threshold

Script: [`path5_threshold.py`](path5_threshold.py). Outcome: `speed_hazard`
predicts a failure when the road is more likely to fail than to pass, by a
calibration of P(fail) on its training roads (`calibrated_threshold` in
[`curve_danger.py`](../tool/src/sdc_minimizer/strategies/curve_danger.py)).
`curve_danger` keeps its tuned threshold.

**The question.** `curve_danger` predicts a failure when P(fail) reaches a
threshold tuned for the most right decisions on the training roads, and
`speed_hazard` did the same. That threshold counts only the few training roads
near it, so it moves from fold to fold: 0.44 to 0.55 for `speed_hazard` at OOB
threshold 0.5. In the probes, a fixed 0.5 made more right decisions in 4 of 5
seeds. Which rule makes the most right decisions on unseen roads, at OOB
threshold 0.5 and at 0.25?

### The rules

| Rule | The threshold is | Extra fits in `Initialize` |
|---|---|---|
| `tuned` | the one with the most right decisions on the training roads (before Path 5) | none |
| `fixed` | 0.5: the right threshold when the probabilities are honest | none |
| `oof` | tuned like `tuned`, but on out-of-fold P(fail): 5-fold cross-validation inside the training roads | 5 |
| `calibrated` | the P(fail) at which the training roads fail half of the time: a logistic calibration of their outcomes on their P(fail), two parameters fitted on every training road | none |
| `calibrated-oof` | the same, on out-of-fold P(fail) | 5 |
| `oracle` | one threshold for all test roads of a seed, chosen on those test roads. Not a rule (it looks at the answers): the most any single threshold could give | — |

We added the two calibrated rules after a first run of the other three: at OOB
threshold 0.25 the best threshold is about 0.41, not 0.5, so a fixed 0.5 cannot
be right there.

### How we measured

5 seeds × 5 folds, the folds of `make eval-local`. All rules answer with the
same fitted models, so only the threshold differs and the paired differences
are exact. On every test road the script also checks that the shipped
`speed_hazard` answers what its rule gives.

### Result at OOB threshold 0.5

Mean of 5 seeds. In brackets: the paired difference from `tuned` and the
number of seeds where it is positive.

| `speed_hazard` | Right decisions | Failures found | Median distance | Failing tests within ±10 | Exact match | False alarms | Threshold, all folds |
|---|---|---|---|---|---|---|---|
| `tuned` (before) | 72.91 % | 139.4 | 6.8 | 32.6 % | 58.11 % | 75.0 | 0.44–0.55 |
| `fixed` | 73.51 % (+0.60, 4) | 136.6 | 6.6 | 32.4 % | 59.03 % | 67.0 | 0.5 |
| `oof` | 72.82 % (−0.09, 1) | 131.8 | 6.4 | 31.4 % | 58.89 % | 68.2 | 0.43–0.57 |
| **`calibrated`** | **73.44 % (+0.53, 4)** | 136.0 | 6.6 | 32.3 % | 59.03 % | 67.0 | 0.50–0.51 |
| `calibrated-oof` | 73.51 % (+0.60, 4) | 123.4 | 6.4 | 30.0 % | 60.55 % | 53.8 | 0.52–0.55 |
| `oracle` | 74.00 % (+1.09, 5) | 133.4 | 6.5 | 31.8 % | 59.88 % | 59.6 | 0.49–0.53 |

* At 0.5 the probabilities are honest: `calibrated` puts the threshold within
  0.003 of 0.5 in every fold, so it answers almost like `fixed`. Both make 0.5
  to 0.6 more right decisions per 100 tests than `tuned`, better in 4 of 5
  seeds, with 8 fewer false alarms in every seed. They find 3 fewer failures;
  failing tests within ±10: −0.2 to −0.3 points.
* Tuning on out-of-fold P(fail) (`oof`) does not help: its threshold moves even
  more.
* `calibrated-oof` makes as many right decisions as `fixed`, with a higher
  threshold: it finds 16 fewer failures, and 2.7 points fewer failing tests
  within ±10, in every seed.
* The best any single threshold could do is 1.1 points above `tuned`.

### Result at OOB threshold 0.25

| `speed_hazard` | Right decisions | Failures found | Median distance | Failing tests within ±10 | Exact match | False alarms | Threshold, all folds |
|---|---|---|---|---|---|---|---|
| `tuned` (before) | 81.36 % | 619.8 | 8.8 | 50.8 % | 13.53 % | 118.2 | 0.36–0.54 |
| `fixed` | 80.55 % (−0.81, 1) | 594.2 | 8.6 | 49.1 % | 15.61 % | 99.6 | 0.5 |
| `oof` | 81.11 % (−0.25, 2) | 616.6 | 8.8 | 50.6 % | 13.65 % | 117.2 | 0.34–0.49 |
| **`calibrated`** | **81.69 % (+0.32, 4)** | 621.4 | 8.8 | 50.9 % | 13.67 % | 117.0 | 0.38–0.42 |
| `calibrated-oof` | 81.50 % (+0.14, 4) | 626.0 | 8.8 | 51.1 % | 12.96 % | 123.2 | 0.34–0.40 |
| `oracle` | 81.94 % (+0.58, 4) | 622.2 | 8.8 | 50.9 % | 13.83 % | 115.6 | 0.39–0.41 |

* At 0.25 the probabilities are too low in the middle: roads with P(fail)
  0.40 to 0.55 fail 56 % to 69 % of the time. So `fixed` misses 26 failures per
  seed and loses 0.8 points.
* `calibrated` finds the right place, next to the oracle in every fold. It
  gains 0.32 points, better in 4 of 5 seeds. It is the only rule that gains at
  both OOB thresholds.

### `curve_danger`

| `curve_danger` | OOB 0.5: right decisions | OOB 0.25: right decisions |
|---|---|---|
| `tuned` (as shipped) | 71.52 % | 80.65 % |
| `fixed` | 70.62 % (−0.90, 1) | 80.72 % (+0.07, 2) |
| `oof` | 71.11 % (−0.42, 1) | 80.74 % (+0.09, 4) |
| `calibrated` | 70.85 % (−0.67, 1) | 80.90 % (+0.25, 4) |
| `calibrated-oof` | 71.48 % (−0.05, 1) | 80.67 % (+0.02, 3) |

At 0.5, `curve_danger`'s probabilities are too high around the threshold (the
oracle is at 0.54 to 0.60), but its calibration over all roads says about
0.51, so `calibrated` loses 0.67 points. Its tuned threshold stays.

### Fit on all tests, answer the same tests

The official evaluator trains and tests on the same tests (`--split none`).
There the tuned threshold is the best possible by construction, so every other
rule looks worse:

| `speed_hazard`, fit on all 866 tests | OOB 0.5: right decisions | Failing tests within ±10 | OOB 0.25: right decisions |
|---|---|---|---|
| `tuned` (before) | 75.40 % | 32.8 % | 81.87 % |
| `fixed` | 74.83 % | 34.4 % | 80.60 % |
| `oof` | 74.71 % | 35.8 % | 81.64 % |
| **`calibrated`** | **75.06 %** | 34.4 % | **81.76 %** |
| `calibrated-oof` | 75.17 % | 32.8 % | 81.76 % |

What `calibrated` loses here is the advantage of tuning on the roads that are
then scored, not accuracy on new roads.

### Decision

Ship `calibrated` in `speed_hazard`. It passes our rule (more right decisions
in at least 4 of 5 seeds) at OOB threshold 0.5, and again at 0.25, where a
fixed 0.5 fails. It needs no extra fits: one logistic fit with two parameters
on the training roads' P(fail). Without the speed model, `speed_hazard` is
`curve_danger`, tuned threshold included. Two caveats:

* We chose `calibrated` among four rules and added it after the first run. At
  OOB threshold 0.5, the default, it answers almost like a fixed 0.5, the rule
  we planned beforehand.
* The official evaluator's number goes down a little, because it scores the
  training roads (table above).

`make eval-local` (seed 42) reproduces the seed-42 rows of the experiment:

| `make eval-local`, seed 42 | `speed_hazard` before | `speed_hazard` |
|---|---|---|
| Right pass/fail decisions | 72.7 % | **74.0 %** |
| Median distance, found failures | 6.5 points (n = 136) | 7 points (n = 134) |
| Precision / recall | 65.1 % / 45.5 % | 69.1 % / 44.8 % |
| Failing tests answered within ±10 points | 32.1 % | 31.4 % |
| Exact match, all tests (strictest reading) | 58.3 % | 59.8 % |
| `ARGS="--split none"` (the official flow): right decisions | 75.4 % | 75.1 % |
| `ARGS="--oob-threshold 0.25"`: right decisions | 80.7 % | 81.3 % |

The calibration adds about 0.3 ms to `Initialize`; answers take the same time.

### Reproduce

```bash
uv run python experiments/path5_threshold.py --part cv                     # about 20 minutes
uv run python experiments/path5_threshold.py --part cv --oob-threshold 0.25
uv run python experiments/path5_threshold.py --part in-sample              # about 2 minutes
uv run python experiments/path5_threshold.py --part in-sample --oob-threshold 0.25
```
