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

## Path 4: training on more SensoDat collections

Script: [`path4_more_data.py`](path4_more_data.py). Outcome: nothing shipped
yet. A gradient boosting hazard model, trained beforehand on the roads of the
other Frenetic collections, makes about 5 more right decisions per 100 tests
than `speed_hazard`, in every seed. Shipping it needs team decisions (see
Decision).

**The question.** The hazard model still learns from more data: in the
learning curve above, its AUC grows by 0.015 each time the training data
doubles. SensoDat has 36 collections, and we trained on one of them
(`campaign_11_frenetic`, 866 tests). Do the others, run with the same
settings, make more right pass/fail decisions on `campaign_11_frenetic`?

### The data

`--part fetch` downloads every other collection from the SensoDat repository
(12.9 GB of Git LFS objects, each checked against its SHA-256) and keeps only
what the tool sees: the road, the car's positions and the outcome.

* **34 collections, 30,662 tests**, all run with the settings of
  `campaign_11_frenetic` (risk factor 1.5, OOB 0.5, top speed 120, no
  obstacles). `campaign_2_frenetic_v` is left out: its documents do not record
  their settings. 108 tests without a trajectory are skipped.
* By test generator, failing at OOB threshold 0.5 by our ground truth:

  | Generator | Collections | Tests | Failing |
  |---|---|---|---|
  | AmbieGen | 13 | 12,464 | 37.2 % |
  | Frenetic | 12 | 11,200 | 26.7 % |
  | FreneticV | 9 | 6,998 | 24.5 % |
  | `campaign_11_frenetic` (ours) | 1 | 866 | 34.5 % |

* **None of them is one of our roads** (`--part overlap`): no road is
  identical to one of ours, and none has the same shape (largest curvature
  difference below 0.005 1/m), also when moved or turned.
* **The same conventions:** in every collection the car starts about 3.5 m
  from road point 0, never at the other end, and drives a median 2.5 m right of
  the centre line, as in ours.
* **Two sampling rates.** Ours records the car's position about every 1.6 m,
  and so do 9 other collections (8,502 tests: campaign_10 and 11 AmbieGen,
  `campaign_11_frenetic_v`, all of campaigns 13 and 14). The other 25 record it
  about every 0.7 m. The speed model learns metres per trajectory sample, so it
  only learns from roads sampled like ours.
* **The simulator is nearly deterministic.** 59 roads were run more than once
  (all in AmbieGen collections), 257 pairs of runs. They agree on pass or fail
  in 95.3 % of the pairs, and on the exact answer in 85.6 %. That noise is far
  from what keeps us below 80 % right decisions.

### How we measured

As in Paths 5–7: 5 seeds × 5 folds of `make eval-local` on
`campaign_11_frenetic`, paired on the same folds with `speed_hazard` as
shipped (`base`: 73.44 % right decisions, AUC 0.7655). In brackets: the paired
difference from `base` and the number of seeds where it is positive. Extra
roads only ever train. The test folds are always the same
`campaign_11_frenetic` tests, and the pass/fail threshold is chosen on the
`campaign_11_frenetic` training roads only, as `Initialize` would do with the
competition's tests. The rule we set beforehand: keep a change if it makes
more right decisions in at least 4 of 5 seeds and the AUC does not drop.

The hazard model learns from one row per road point, and 30,000 roads give 5
million rows, too many for a laptop. So the extra roads keep every exit row
and a random 10 % of their in-lane rows, each weighted by 10, which keeps the
same expected likelihood.

### Result 1: the logistic hazard model does not gain

`--part cv`: `speed_hazard`'s own model, with extra roads in its training
folds. The speed model of every variant but `base` learns from our training
roads and 2,000 random roads of the 9 collections sampled like ours.

| Variant | Right decisions | AUC | Failures found | Median distance | Failing tests within ±10 | False alarms |
|---|---|---|---|---|---|---|
| `base` | 73.44 % | 0.7655 | 136.0 | 6.6 | 32.3 % | 67.0 |
| `speed`: only the larger speed model | 73.81 % (+0.37, 4) | 0.7657 | 136.2 | 6.6 | 32.1 % | 64.0 |
| `+same/4`: hazard rows of a quarter of the roads sampled like ours | 72.22 % (−1.22, 0) | 0.7586 | 119.6 | 6.2 | 29.6 % | 61.2 |
| `+same`: of all of them | 72.47 % (−0.97, 0) | 0.7630 | 120.8 | 6.9 | 29.4 % | 60.2 |
| `+same offsets`: one intercept per collection | 72.38 % (−1.06, 0) | 0.7633 | 118.8 | 6.8 | 28.0 % | 59.0 |
| `+all`: of all 34 collections | 72.61 % (−0.83, 0) | 0.7702 | 127.4 | 7.5 | 27.8 % | 65.6 |
| `+all offsets` | 72.59 % (−0.86, 0) | 0.7702 | 123.4 | 7.0 | 28.2 % | 61.8 |

* The logistic model is too simple to use more roads: with all 34 collections
  its AUC rises by only 0.005, and it finds fewer failures. Intercepts per
  collection do not change that.
* Only `speed` passes the rule: +0.37 points, better in 4 of 5 seeds, with 3
  fewer false alarms.

### Result 2: a model fitted on one collection, scored on another

`--part transfer`: `speed_hazard` fitted on all tests of one collection and
scored on all of `campaign_11_frenetic`, and the other way round.

| Fitted on | AUC on our tests | Right decisions on our tests | Our model on theirs: AUC |
|---|---|---|---|
| our own training folds (`base`) | 0.766 | 73.4 % | — |
| one Frenetic collection | 0.745–0.776 | 70.2–73.6 % | 0.729–0.806 |
| one FreneticV collection (8 with 500 tests or more) | 0.722–0.763 | 70.8–72.9 % | 0.723–0.779 |
| one AmbieGen collection | 0.675–0.743 | 65.2–71.6 % | 0.627–0.724 |

* About 950 tests of another Frenetic campaign rank our roads as well as our
  own 693 training tests do: same generator, same simulator.
* AmbieGen roads teach less about Frenetic roads, and the other way round.

### Result 3: gradient boosting learns from the extra roads

`--part boost`: the hazard model is scikit-learn's
`HistGradientBoostingClassifier` (200 trees of 31 leaves, at least 200 rows
per leaf, learning rate 0.1), on `speed_hazard`'s 30 inputs. One speed model,
fitted on 2,000 extra roads sampled like ours, gives every road its inputs, the
same in every fold.

* `boost`: our training roads only.
* `boost +frenetic`, `boost +all`: our training roads and the extra roads of
  the Frenetic and FreneticV collections (18,168 roads), or of all 34
  collections; refitted in every fold.
* `boost frenetic`, `boost extras`: those extra roads only, never ours. The
  model is fitted once, before any fold, like a model built into the image.
  Our training roads only choose the threshold.
* `recal frenetic`: `boost frenetic`'s logit, recalibrated on our training
  roads (two numbers).
* `logistic`: `speed_hazard`'s model with the same fixed speed model.
* The threshold rule: `calibrated` (as shipped), `tuned` (the most right
  decisions on the training roads) or `rate` (as many predicted failures as
  the training roads have).

| Variant | Right decisions | AUC | Failures found | Median distance | Failing tests within ±10 | False alarms |
|---|---|---|---|---|---|---|
| `base` | 73.44 % | 0.7655 | 136.0 | 6.6 | 32.3 % | 67.0 |
| `logistic` | 73.63 % (+0.19, 3) | 0.7657 | 136.4 | 6.8 | 31.2 % | 65.8 |
| `boost` | 72.54 % (−0.90, 0) | 0.7822 | 115.4 | 3.8 | 30.8 % | 54.2 |
| `boost +frenetic` | 76.35 % (+2.91, 5) | 0.8312 | 172.4 | 3.0 | 48.8 % | 78.2 |
| `boost +all` | 74.90 % (+1.46, 5) | 0.8210 | 163.0 | 3.0 | 45.6 % | 81.4 |
| `boost extras` | 76.03 % (+2.59, 5) | 0.8256 | 162.6 | 3.0 | 44.4 % | 71.2 |
| `boost frenetic` | 76.42 % (+2.98, 5) | 0.8291 | 164.8 | 3.0 | 47.4 % | 70.0 |
| `boost frenetic tuned` | 75.98 % (+2.54, 5) | 0.8291 | 190.2 | 3.0 | 53.9 % | 99.2 |
| `boost frenetic rate` | 76.79 % (+3.35, 5) | 0.8291 | 199.0 | 3.0 | 56.0 % | 101.0 |
| `recal frenetic` | 75.87 % (+2.43, 5) | 0.8259 | 164.0 | 3.0 | 45.8 % | 74.0 |
| `recal frenetic tuned` | 76.35 % (+2.91, 5) | 0.8259 | 187.8 | 3.0 | 51.7 % | 93.6 |

* **Boosting is what learns from more roads.** On our roads alone it ranks
  better than `base` (AUC +0.017) but decides worse. With the Frenetic roads
  its AUC jumps by 0.064 and it makes about 3 more right decisions per 100
  tests, in every seed.
* **Our own roads add nothing to the Frenetic ones:** `boost frenetic`, which
  never sees them, is as good as `boost +frenetic`. So the model can be
  trained once and built into the image; `Initialize` only chooses the
  threshold.
* **AmbieGen roads cost a little** (`+all`, `extras`), as Result 2 suggested.
* **The failures it finds are located better:** median distance 3.0 instead
  of 6.6, and 47–56 % of the failing tests answered within ±10 instead of 32 %.

### Result 4: settings, road context, ensembles and the threshold

All models here are trained on the Frenetic roads only, like `boost
frenetic`. `+ context` adds the speed model's 18 road context inputs (the
curvature from 25 points behind to 50 ahead). `ensemble` averages the
per-point hazards of four models, in logit: 200 trees of 31 or of 63 leaves,
500 trees at learning rate 0.05, and 400 trees of 63 leaves at learning rate
0.05. `mixed` averages 8: each of those four with and without the road
context. Right decisions per threshold rule:

| Hazard model | AUC | `calibrated` | `tuned` | `rate` |
|---|---|---|---|---|
| 200 trees, 31 leaves (Result 3) | 0.8291 | 76.42 % | 75.98 % | 76.79 % |
| the same + context | 0.8328 | 76.91 % | 76.91 % | 77.55 % |
| 63 leaves, 100 rows per leaf | 0.8371 | **78.15 % (+4.71, 5)** | 77.58 % | 76.58 % |
| the same + context | 0.8326 | 76.95 % | 76.88 % | 77.00 % |
| 500 trees, learning rate 0.05 | 0.8296 | 76.00 % | 77.94 % | 77.67 % |
| the same + context | 0.8355 | 76.67 % | 77.27 % | 77.44 % |
| 63 leaves, 100 rows per leaf, 400 trees, learning rate 0.05, + context | 0.8374 | 77.27 % | 76.35 % | 77.58 % |
| 127 leaves, 50 rows per leaf | 0.8285 | 75.75 % | 76.37 % | 75.80 % |
| the same + context | 0.8321 | 75.89 % | 75.45 % | 76.28 % |
| 63 leaves, 100 rows per leaf, with a gradient boosting speed model (8,502 roads) | 0.8218 | 74.80 % | 74.94 % | 76.21 % |
| the same + context | 0.8237 | 75.70 % | 76.51 % | 76.72 % |
| `ensemble` | 0.8354 | 77.69 % | 77.97 % | 77.21 % |
| `ensemble` + context | 0.8380 | 76.88 % | 78.04 % | **78.50 % (+5.06, 5)** |
| `mixed` | **0.8404** | 77.99 % | 77.94 % | 78.34 % (+4.90, 5) |

Every cell is better than `base` in all 5 seeds.

* **The ranking improves a little with each step:** AUC 0.829 → 0.840.
* **The right decisions follow it only loosely.** For one model the threshold
  rules differ by up to 1.6 points, and no rule is best for every model.
  Averaged over the 14 models, `rate` is best (77.12 %, against 76.87 % for
  `tuned` and 76.65 % for `calibrated`), and it beats `calibrated` for 12 of
  them. That fits a model trained on other roads: the Frenetic collections fail
  less often than ours (26 % against 35 %), and `rate` corrects for that.
* **The rest is not in the threshold.** Even the one threshold with the most
  right decisions on all 866 roads at once, which no rule can know, gives these
  models 76.6–78.8 % (78.75 % for the two best). With 34.5 % failing tests, 80 %
  right decisions needs an AUC of about 0.865 (binormal model: 0.840 gives
  78.1 %, 0.865 gives 80.1 %).
* A gradient boosting speed model, better than the splines in Path 7, is
  worse here.
* We picked the best of about 45 pairs of model and rule on the same folds, so
  the best numbers are a little optimistic: expect about 78 % on new roads of
  this kind.

### Can it ship?

* **No scikit-learn at prediction time.** A numpy function of about 20 lines
  walks the exported trees (input, threshold, children, leaf values, and the
  side for a missing input). On a test model it reproduced scikit-learn's
  `predict_proba` exactly (largest difference 0.0). The 8 models of `mixed`
  have at most about 240,000 tree nodes: about 10 MB of arrays in the image.
* **Answer time is the cost.** Walking all trees at once in numpy, one road
  (197 points) takes about 7 ms for one model of 200 trees with 63 leaves, 42
  ms for the 4 models of `ensemble` and about 85 ms for the 8 of `mixed`
  (synthetic trees of the same sizes, this laptop), on top of the inputs.
  `speed_hazard` answers in 1.3–1.8 ms, and time to minimize is one of the
  three criteria.
* **Without `Initialize`**, a built-in threshold (the rule applied to all of
  `campaign_11_frenetic`) gives sensible answers; with it, the rule runs on the
  competition's tests. Both fit the rules summary: everything inside the
  image, and `Minimize` may come without `Initialize`.
* **Team decisions:**
  1. SensoDat and the upstream repository are GPL-3.0. Can a model trained on
     SensoDat ship in our image, and under which licence? *Settled on 17 Dec:
     the tool is GPL-3.0-or-later too, so the model ships under SensoDat's own
     licence.*
  2. [competition-rules.md](../docs/competition-rules.md) says nothing about
     models trained on other data; we do not guess what the organizers allow.
  3. Frenetic roads only (the best on Frenetic roads) or all collections
     (AUC 0.826 instead of 0.829 here, maybe more robust to other generators)?

### Decision

`speed_hazard` stays the default for now. The candidate is a gradient
boosting hazard model pre-trained on the Frenetic collections: every variant of
Results 3 and 4 that never sees our roads passes our rule, by 1.4 to 5.1
points. The best is about 78.5 % right decisions, 5 points above
`speed_hazard`, but not the 80 % we aimed for. Before shipping: the three team
decisions above, the numpy tree evaluator with tests, and one choice of model
and threshold rule, made once. `mixed` with `rate` has the best AUC (0.840) and
the rules disagree least on it, but its answers take about 85 ms; one model of
63 leaves has AUC 0.837 and answers in about 7 ms. The probe below tried one
more input.

### Reproduce

```bash
uv run python experiments/path4_more_data.py --part fetch      # once: about 15 minutes, 12.9 GB
uv run python experiments/path4_more_data.py --part overlap    # about 4 minutes
uv run python experiments/path4_more_data.py --part transfer   # Result 2, about 5 minutes
uv run python experiments/path4_more_data.py --part cv         # Result 1, about 30 minutes
uv run --with scikit-learn python experiments/path4_more_data.py --part boost   # Result 3, about 10 minutes
# Result 4, one line of the table per run. Add --context for the "+ context" lines,
# and --speed-model hgb --speed-roads 8502 for the gradient boosting speed model:
uv run --with scikit-learn python experiments/path4_more_data.py --part boost \
  --variants "boost frenetic,boost frenetic tuned,boost frenetic rate" \
  --boost max_leaf_nodes=63,min_samples_leaf=100
uv run --with scikit-learn python experiments/path4_more_data.py --part boost \
  --variants "ensemble frenetic,ensemble frenetic tuned,ensemble frenetic rate"
uv run --with scikit-learn python experiments/path4_more_data.py --part boost --context \
  --suffix mixed --variants "mixed frenetic,mixed frenetic tuned,mixed frenetic rate"
```

## Path 2 probe: the car's margin to the lane edge, learned from Path 4's roads

Script: [`path2_margins.py`](path2_margins.py). Outcome: not shipped; Path 2
stops here.

**The question.** The hazard model learns from one label per road, its first
exit, but every trajectory also shows how close the car came to leaving the
lane everywhere else. Path 1 found that the car's *average* lateral offset
adds nothing; Path 2 is about the extremes, the smallest margin to the lane
edge. On 866 roads there was too little data to learn it; the 18,168 roads of
the Frenetic collections are many more. Does a predicted margin help the
pre-trained hazard models of Path 4?

### What the probe does

1. **The target**, from every trajectory up to its first exit: at each road
   point, the car's smallest margin to the lane edges over the next 10 road
   points. The margin of a car position is the distance of its centre to the
   nearer edge of the lane (the centre line or the road edge, 5 m apart).
2. **A gradient boosting regression** learns it from the inputs of Path 4's
   `+ context` models, on the Frenetic roads' hazard rows. The roads are in 5
   groups, and each road gets the prediction of the model fitted without its
   group, so the hazard model trains on margins as good as those of new roads.
   Our roads get the mean of the 5 models.
3. **Three more hazard inputs:** the predicted margin at the point, and its
   smallest value over the next 10 and the last 10 points.
4. Path 4's pre-trained models, without and with those inputs, on the same
   rows: one model (63 leaves, 100 rows per leaf, + context) and `mixed`.

### Result

* The margin is far more predictable than the average offset of Path 1: R²
  0.733 on held-out roads (5 groups, 0.732 to 0.736). The road's smallest
  predicted margin alone ranks our roads with AUC 0.757, almost as well as
  `speed_hazard` (0.766). Path 1's peak of the predicted drift had 0.54.
* As hazard inputs, mean of 5 seeds; in brackets the paired difference from
  the same model without margins:

  | Hazard model | AUC | `calibrated` | `tuned` | `rate` |
  |---|---|---|---|---|
  | one model | 0.8326 | 76.95 % | 76.88 % | 77.00 % |
  | one model + margins | 0.8344 | 77.64 % (+0.69, 5) | 77.14 % (+0.25, 4) | 77.48 % (+0.48, 5) |
  | `mixed` | 0.8404 | 77.99 % | 77.94 % | 78.34 % |
  | `mixed` + margins | 0.8343 | 77.78 % (−0.21, 1) | 77.14 % (−0.81, 1) | 77.44 % (−0.90, 0) |

* **One model gains a little** (AUC +0.002; more right decisions in 5 of 5
  seeds with two of the three rules), **the ensemble loses** (AUC −0.006, worse
  in at least 4 of 5 seeds with every rule). A likely reason, not tested: the
  members now differ less. The margin is learned from the road context, so the
  four members without the context get much of it back through the margin.
* The roadmap's bar for going on was +0.01 AUC. The best model gets −0.006.

### Decision

Stop Path 2. The extremes of the drift are learnable with enough roads, but
they rank failures about as well as the hazard model already does, so they add
almost nothing to it.

### Reproduce

```bash
uv run --with scikit-learn python experiments/path2_margins.py   # about 20 minutes
```

## Path 8: a convolutional hazard model, trained on Path 4's roads

Script: [`path8_sequence_model.py`](path8_sequence_model.py). Outcome:
**shipped on 19 Dec as `conv_hazard`**, the image's default (the 5 networks
of Result 3 alone: 79.1 % right decisions, median distance 2 points; see
"Shipped" below). A small 1D convolutional network, trained on Path 4's roads and
never on ours, ranks our roads better than every boosted model: AUC 0.864
against 0.840, the ranking that 80 % right decisions needs (fact 21). The
right decisions follow it to **79.1–80.0 %** with the shipped threshold rule
(`calibrated`), depending on the blend weight (78.9–79.8 % with the other two
rules): 1.1 to 2.0 points more than `mixed` and about 6 more than
`speed_hazard`, better in every seed. 80 % is not reached in every seed:
even the best possible threshold gives these rankings only 80.3–80.7 %.

**The question.** Path 4's boosted hazard model reaches AUC 0.840 on our
roads, and 80 % right decisions needs about 0.865. Every input tried on it
moved the AUC by less than 0.01. Gradient boosting sees one road point at a
time, through hand-made windows of the road around it. Does a model that reads
the whole road, with the same per-point inputs, rank our roads better?

### The model

* **The same kind of model as Path 4's:** one hazard per road point, P(the car
  first leaves the lane here | it has not yet), with the same likelihood: each
  point the car reached in lane is a 0, the exit point a 1. P(fail), the
  median answer and the road-start check are unchanged.
* **Inputs:** at every point, the 48 inputs of Path 4's `+ context` models
  (`speed_hazard`'s 30 and the road context) and the signed curvature, each
  scaled to mean 0 and standard deviation 1. The speed model is Path 4's.
* **The network:** a 1×1 convolution to 64 channels; 5 residual blocks, each a
  LayerNorm, a convolution of 5 taps (dilated 1, 2, 4, 8 and 16 points), GELU
  and a 1×1 mix, with dropout 0.1; then a LayerNorm, GELU and one output per
  point. Each point sees 62 road points behind and ahead. 125,000 numbers.
* **Training:** every point of every road (no sampling of rows, as boosting
  needed), AdamW (learning rate 0.002, weight decay 0.0001), batches of 64
  roads; the learning rate halves after 2 epochs without a better held-out
  loss, and training stops after 6. About 10 minutes per network on the
  laptop's CPU, with PyTorch 2.16 (only for the experiment; the image would
  run the network in numpy).

### How we measured

* **The Frenetic roads train, ours do not.** The 18,168 roads of Path 4's
  pre-trained models are split into 5 groups. Each network trains on 4 groups
  and stops early on the fifth, so every Frenetic road also gets the logits of
  a network that never saw it.
* **Every choice is made on Frenetic roads**, before our roads are scored:
  the settings (on the held-out roads of group 1) and the network's weight in
  an average with a boosted model (on all Frenetic roads, out of group).
* **Then our roads,** as in Path 4: 5 seeds × 5 folds of
  `campaign_11_frenetic`, the threshold chosen on the training folds by the
  three rules, paired with `mixed` (rebuilt exactly: AUC 0.8404, 77.99 %,
  77.94 % and 78.34 %).
* **One early look:** after the settings were chosen, we scored the first
  network alone and its plain average (0.5) with `mixed` on our roads. That
  changed no choice, but it is why the 0.5 average below is a sensitivity
  check, not a result.

### Result 1: on held-out Frenetic roads

The settings, on the held-out roads of group 1 (3,634 roads), against Path 4's
best single boosted model (63 leaves, 100 rows per leaf, `+ context`) fitted
on the same 4 groups:

| Model | Held-out loss per road | AUC |
|---|---|---|
| boosted model | 1.337 | 0.865 |
| network, the settings above | **1.001** | 0.891 |
| the same, dropout 0.2 and weight decay 0.001 | 1.014 | **0.896** |
| the same, `raw` inputs: no hand-made curve inputs (25 columns: signed curvature, groups C and S, the road context) | 1.062 | 0.884 |

We kept the first: the lowest loss, the measure of early stopping. The AUC of
the second is within the spread of one group. The hand-made curve inputs still
help the network (`raw`).

All 18,168 Frenetic roads, each scored by the models that never saw it (5
networks, 5 boosted models):

| Model | Loss per road | AUC |
|---|---|---|
| boosted model | 1.369 | 0.862 |
| network | 1.043 | 0.893 |
| average in logit, network weight 0.8 (the lowest loss of 0, 0.1, …, 1) | **1.034** | **0.895** |

The network is better in every group: AUC +0.026 to +0.036.

### Result 2: on our roads

Mean of 5 seeds; in brackets, the paired difference from `mixed` with the
same rule and the seeds where it is positive. `net`: the 5 networks averaged in
logit; `net ×10`: those and 5 more, trained the same way on another split of
the Frenetic roads into groups (`--grouping 1`).

| Hazard model | AUC | `calibrated` | `tuned` | `rate` |
|---|---|---|---|---|
| `mixed` (Path 4) | 0.8404 | 77.99 % | 77.94 % | 78.34 % |
| `net` | 0.8614 | 78.94 % (+0.95, 5) | 78.45 % (+0.51, 3) | 78.41 % (+0.07, 1) |
| **`net` 0.8 + `mixed` 0.2** (weight from Result 1) | **0.8624** | **79.56 % (+1.57, 5)** | 78.82 % (+0.88, 5) | **79.52 % (+1.18, 5)** |
| `net` 0.5 + `mixed` 0.5 (sensitivity, see above) | 0.8601 | 80.02 % (+2.03, 5) | 79.68 % (+1.73, 5) | 78.59 % (+0.25, 3) |
| `net ×10` | 0.8628 | 78.96 % (+0.97, 5) | 79.21 % (+1.27, 5) | 79.15 % (+0.81, 5) |
| **`net ×10` 0.8 + `mixed` 0.2** | **0.8632** | **79.82 % (+1.82, 5)** | 79.21 % (+1.27, 5) | 79.15 % (+0.81, 5) |
| `net ×10` 0.5 + `mixed` 0.5 (sensitivity) | 0.8609 | 79.86 % (+1.87, 5) | 79.68 % (+1.73, 5) | 78.82 % (+0.48, 5) |

* **The ranking gains about as much as on Frenetic roads**: AUC +0.021 over
  `mixed` (+0.031 on Frenetic roads, against one boosted model). Path 4's
  steps of the boosted model gave +0.011 together.
* **With 5 networks, the 0.8 average makes 79.2–79.9 % right decisions per
  seed with `calibrated` and 79.45–79.56 % with `rate`**: every seed above
  `mixed`. The 0.5 average passes 80 % on average (79.8–80.3 % per seed), but
  its weight was not chosen on Frenetic roads, so it counts as an optimistic
  bound.
* **10 networks add little:** AUC +0.001, and the 0.8 average makes 79.82 %
  (79.68–80.02 % per seed), the best of all with a weight chosen beforehand.
  More networks of the same kind will not close the last 0.2 points.
* **The failures found are closer**: median distance 2 points instead of 3,
  and 59.8 % of the failing tests answered within ±10 instead of 50.1 %
  (`calibrated`), with 8 more false alarms per 866 tests.
* We compared 3 models with 3 rules here, against about 45 pairs in Path 4.

### Result 3: the AmbieGen roads, flagged

Boosting got worse with Path 4's 12,460 AmbieGen roads (another generator,
37 % failing). The network gets them with one more input, 1 on AmbieGen roads
and 0 on the Frenetic roads and ours; AmbieGen roads longer than 197 points
are cut there (an exit after the cut counts as none within it, the hazard
likelihood of a road observed up to the cut). They only ever train; the
held-out groups are the same Frenetic roads as before.

* **On held-out Frenetic roads, better in all 5 groups:** loss per road
  1.009 against 1.043 (0.965–1.046 against 1.001–1.081 per group), AUC 0.8965
  out of group against 0.8926. So we kept them, before scoring our roads (and then looked
  at the first network on our roads alone: AUC 0.860 against 0.853).
* **The blend weight, on Frenetic roads:** lowest loss at 0.9 (1.0026), with
  0.8 practically tied (1.0034, and a higher AUC: 0.8984 against 0.8982).
* **On our roads** (in brackets: against `mixed` with the same rule, and the
  seeds where it is positive):

  | Hazard model | AUC | `calibrated` | `tuned` | `rate` |
  |---|---|---|---|---|
  | `mixed` (Path 4) | 0.8404 | 77.99 % | 77.94 % | 78.34 % |
  | `net ×10` 0.8 + `mixed` 0.2 (Result 2) | 0.8632 | 79.82 % (+1.82, 5) | 79.21 % (+1.27, 5) | 79.15 % (+0.81, 5) |
  | `net ambiegen` (5 networks alone) | 0.8641 | 79.15 % (+1.15, 5) | 79.45 % (+1.50, 5) | 78.75 % (+0.42, 5) |
  | `net ambiegen` 0.9 + `mixed` 0.1 (the lowest loss) | 0.8644 | 79.12 % (+1.13, 5) | 79.84 % (+1.89, 5) | 78.85 % (+0.51, 5) |
  | `net ambiegen` 0.8 + `mixed` 0.2 (tied) | **0.8651** | **80.02 % (+2.03, 5)** | 79.84 % (+1.89, 5) | 79.26 % (+0.92, 5) |

* **The ranking improves again** (AUC +0.001 to +0.002 over `net ×10`, and the
  5 networks alone match `net ×10` with `mixed`), **but the right decisions do
  not follow**: two blend weights that tie on Frenetic roads differ by 0.9
  points with `calibrated` on ours. Per seed, the 0.8 blend makes
  79.79–80.37 % with `calibrated`; the 0.9 blend 78.87–79.56 %.
* **The threshold is now the limit.** The best single threshold, chosen on all
  866 roads at once (no rule can know it), gives `mixed` 78.75 %, `net ×10` +
  `mixed` 80.25 %, and the AmbieGen blends 80.48 % (0.9) and 80.72 % (0.8). The
  rules reach 0.4 to 1.6 points below that. A fixed threshold of 0.5 gives only
  77.7–78.5 %: the networks learn on roads that fail less often than ours (26 %
  against 35 %), and the rules correct for it from 693 training roads.
* So, on new roads of this kind, expect **about 79–80 %**, not a sure 80 %.

### Result 4: which road point to answer

The organizers' forum answer of 30 Nov 2026
([competition-rules.md](../docs/competition-rules.md#the-forum-and-other-submissions))
suggests a score "something like" `1/|i_oob - î|`, or perhaps a distance in
metres: the closer, the better, and much better when exact. The median we
answer minimizes the expected distance; for a score like `1 / (1 + |error|)`
another point can be better. `--part answers` compares it, on the 5 AmbieGen
networks, with the likeliest point and with the point of the best expected
`1 / (1 + |error| / c)` (`best@c`), first on the 4,674 failing Frenetic roads
(each scored by the network that did not learn from it), then on the
failures our roads' threshold finds (`calibrated`, 5 seeds):

| Answer | Frenetic: exact | within 1 | `1/(1+e)` | Ours: exact | within 1 | `1/(1+e)` |
|---|---|---|---|---|---|---|
| median (shipped) | **17.4 %** | 45.6 % | **0.438** | 14.3 % | **42.7 %** | 0.406 |
| likeliest | 16.9 % | 44.2 % | 0.430 | **15.4 %** | 42.2 % | 0.410 |
| `best@1` | 17.1 % | 45.3 % | 0.435 | 15.3 % | 42.2 % | **0.410** |
| `best@2` | 17.1 % | 45.7 % | 0.436 | 15.3 % | 41.6 % | 0.408 |
| `best@5` | 17.2 % | **46.2 %** | **0.438** | 14.3 % | 40.6 % | 0.400 |

* **The rule hardly matters.** The median distance is 2 points for every
  rule, and the scores move by less than 0.01. On the Frenetic roads, which
  choose, the median has the most exact hits and the best `1/(1+e)` (tied
  with `best@5`); on ours `best@1` scores 0.004 more.
* **The median stays:** it is the best answer for a distance in metres, the
  other reading the organizers gave, and as good as any for `1/(1+e)`.

### Shipped: `conv_hazard`

* **What ships:** the 5 AmbieGen networks alone, with the `calibrated`
  threshold rule. The blend weight that the Frenetic roads choose (0.9) adds
  nothing on our roads (79.12 % against 79.15 %); 0.8 was better only on our
  roads, so choosing it would be choosing on them. Without `mixed`, the image
  needs no trees and answers in a third of the time. `tuned` gives 79.45 %
  here, but the rule was chosen in Path 5, before these networks.
* **The model file:** `--part export` writes
  `tool/src/sdc_minimizer/models/conv_hazard.npz` (2.4 MB): the networks'
  weights in float32; the speed model of `--part inputs`, refitted exactly
  (the same 2,000 roads of the other collections); and the built-in
  threshold, 0.279: the `calibrated` rule on all 866 of our roads, what
  `Initialize` chooses on them, for when `Initialize` never runs. Then it reads
  the file back through the tool: on our 866 roads the tool's inputs equal the
  training inputs within 4.4e-8 (relative), its logits PyTorch's within
  3.3e-6, and `Initialize` on all of them chooses 0.2791 again.
* **No PyTorch at prediction time:** `conv_net.py` runs the 5 networks
  stacked, in float32, with the inputs' scaling folded into the first layer
  and each convolution as a sum of 5 shifted matrix products: 6 to 10 ms per
  197-point road (the first numpy version took 25 to 30 ms), about a third of
  it in GELU. Tried and dropped: the tanh approximation of GELU (faster, but
  the logits move by 2.4e-3) and a lookup table for it (not faster).
* **The tool's own harness gives the same answers:** `make eval-local
  STRATEGY=conv_hazard` makes 79.0 % with seed 42, 196 failures found, median
  distance 2 points, the numbers of `--part evaluate` for `net ambiegen`. The
  official flow (`--split none`): 78.9 %, against `speed_hazard`'s 75.1 %.
  `Initialize` takes about 13 s on 866 roads (`speed_hazard`: 5 s), an answer
  about 11 ms (`speed_hazard`: about 1 ms).
* **Without `Initialize`:** the built-in threshold makes 78.9 % on our roads
  (chosen on them). One chosen the same way on the Frenetic roads (0.53)
  would make 78.1 %: on our roads the networks' P(fail) is too low (0.23 on
  average, against 34.5 % failing).

### Decision

Shipped on 19 Dec as the image's default, `conv_hazard` (`v1.1.0`), after the
team decided to use a model pre-trained on other SensoDat collections (see
[competition-rules.md](../docs/competition-rules.md#the-forum-and-other-submissions)).
Still open then: a sure 80 % (the threshold, Result 3; Path 9 found it is
not the threshold, and shipped `conv_stack`); the networks at other OOB
thresholds (there `conv_hazard` is `speed_hazard`); and the generator column
for roads of other generators (0, "Frenetic", now).

### Reproduce

```bash
uv run --with scikit-learn python experiments/path8_sequence_model.py --part inputs   # about 10 minutes, 740 MB
uv run --with torch python experiments/path8_sequence_model.py --part train           # about 60 minutes
uv run --with torch python experiments/path8_sequence_model.py --part train --grouping 1 --tag g1   # 5 more
uv run --with scikit-learn python experiments/path8_sequence_model.py --part boost-folds   # 1 minute
uv run python experiments/path8_sequence_model.py --part blend
uv run python experiments/path8_sequence_model.py --part numpy-check
uv run python experiments/path8_sequence_model.py --part evaluate --tags ",+g1"
uv run python experiments/path8_sequence_model.py --part inputs-ambiegen       # Result 3, 1 minute
uv run --with torch python experiments/path8_sequence_model.py --part train --ambiegen --tag ambiegen   # 80 minutes
uv run python experiments/path8_sequence_model.py --part blend --tag ambiegen
uv run python experiments/path8_sequence_model.py --part evaluate --tags ",+g1,ambiegen" --blends 0.8,0.9,0.5
uv run python experiments/path8_sequence_model.py --part answers --tag ambiegen   # Result 4
uv run python experiments/path8_sequence_model.py --part export --tag ambiegen    # the image's model file
# The settings of Result 1, one network each:
uv run --with torch python experiments/path8_sequence_model.py --part train --folds 0 --tag probe_reg \
  --net dropout=0.2,weight_decay=0.001
uv run --with torch python experiments/path8_sequence_model.py --part train --folds 0 --tag probe_raw \
  --net inputs=raw
```

## Path 9: toward a sure 80 %, the threshold and a model of the campaign

Script: [`path9_campaign_stack.py`](path9_campaign_stack.py). Outcome:
**shipped on 20 Dec as `conv_stack`**, the image's default since `v1.2.0`:
**80.35 % right decisions** over 10 seeds (80.0–80.7 % in 9 of them, 79.45 %
in one), against 79.21 % for `conv_hazard`, with the same answers' distance
(median 2 points). No threshold rule gets there (Result 1): the point comes
from a model of the campaign itself, fitted in `Initialize` (Results 2 to 4).

**The question.** `conv_hazard` makes 79.1 % right decisions over 5 seeds,
and the best single threshold, chosen on all 866 of our roads, gives 80.25 %
(Path 8, Result 3; fact 24 of the roadmap). Does the shipped threshold rule
lose that point, and would a steadier rule get it? If not, what can
`Initialize` add to the networks?

### How we measured

* The networks are `conv_hazard`'s (Path 8's `ambiegen` run) and stay fixed.
  Only what `Initialize` would learn is fitted, on the training roads of each
  fold: 5-fold cross-validation, seeds 42 to 46 (and 47 to 51 for Result 3),
  the folds of `make eval-local`.
* **The 20 Frenetic campaigns** with at least 500 roads (Path 4's data): the
  networks' P(fail) out of group (each road scored by the network that did
  not train on it), and 5-fold cross-validation inside each campaign. Unlike
  ours, those campaigns are not new to the networks: they trained on other
  roads of each.

### Result 1: no threshold rule gets the point

Mean right decisions. Ours: 5 seeds, the threshold's mean ± standard deviation
over the 25 folds. Campaigns: the mean over the 20, and the difference from
`calibrated`, with the campaigns where it is better and worse.

| Rule, chosen on the training roads | Ours | per seed | threshold | 20 campaigns | vs `calibrated` |
|---|---|---|---|---|---|
| **`calibrated`** (shipped: the logistic calibration's P(fail) = 0.5) | **79.15 %** | 78.98–79.56 % | 0.279 ± 0.014 | 83.81 % | |
| `tuned`: the most right decisions on the training roads | 79.45 % | 78.29–79.91 % | 0.310 ± 0.037 | 83.81 % | −0.00 (7 / 13) |
| `rate`: as many failures predicted as there are | 78.75 % | 78.64–78.87 % | 0.240 ± 0.007 | 83.74 % | −0.08 (8 / 12) |
| `Frenetic slope`: the Frenetic roads' slope, our intercept | 78.71 % | 78.41–78.98 % | 0.264 ± 0.012 | 83.75 % | −0.06 (5 / 13) |
| `floor`: a share of failures the networks cannot see | 79.15 % | 78.98–79.56 % | 0.279 ± 0.014 | 83.82 % | +0.01 (8 / 6) |
| `prior 200`: the calibration with a prior at the Frenetic one, worth 200 roads | 79.70 % | 79.45–79.91 % | 0.328 ± 0.012 | 83.85 % | +0.04 (12 / 6) |
| `smooth 0.2`: the most right decisions, each road smoothed over the threshold | 79.33 % | 78.52–79.91 % | 0.330 ± 0.031 | 83.86 % | +0.05 (9 / 11) |
| `bagged tuned`: the median `tuned` over 100 resamples | 79.47 % | 78.41–79.91 % | 0.316 ± 0.032 | 83.87 % | +0.06 (8 / 11) |
| *The best threshold on the test roads themselves* | *80.25 %* (all 866) | | *0.294* | *84.60 %* | *+0.79 (20 / 0)* |

* **The best threshold on the test roads is out of reach.** On each of the 20
  campaigns it beats `calibrated` by 0.79 points on average, and no rule that
  sees only the training roads gets more than 0.06 of that. Our gap (80.25 %
  against 79.15 %, 1.1 points) is of the same kind: what a threshold chosen
  with the answers in hand promises, not what a rule loses. Fact 24 read it
  as a loss to win back; it is not one.
* **The rules that win on our roads fit one bin.** `prior 200`, `tuned`,
  `smooth` and `bagged` land at 0.31–0.33, where a fixed threshold gives
  79.7 %: our 38 roads with P(fail) 0.25 to 0.30 fail less often (34 %) than
  their neighbours (47 % below, 59 % above). On the campaigns these rules gain
  nothing, so we read that bin as noise and keep `calibrated`.
* `floor`'s share of unseen failures goes to zero on our roads: the
  calibration's flatter slope already explains them, so it is `calibrated`.

### Result 2: what the networks miss on our roads

The networks' P(fail) on ours (not counting the 5 roads of the road-start
rule) and, out of group, on the Frenetic roads:

| Networks' P(fail) | Our roads | fail | Frenetic roads | fail |
|---|---|---|---|---|
| below 0.1 | 446 | **10.8 %** | 9,112 | 2.9 % |
| 0.1 to 0.2 | 90 | 33.3 % | 1,627 | 16.8 % |
| 0.2 to 0.3 | 76 | 40.8 % | 1,157 | 26.9 % |
| 0.3 to 0.4 | 39 | 61.5 % | 930 | 37.4 % |
| 0.4 to 0.6 | 72 | 61.1 % | 1,641 | 48.2 % |
| 0.6 and more | 138 | 84.8 % | 3,701 | 72.6 % |

On the Frenetic roads the networks are honest; on ours, roads fail more often
than they say at every level, most of all among those they call safe: 48 of
our failures are roads with P(fail) below 0.1, which no threshold reaches.
The networks never saw `campaign_11_frenetic`, and something about it makes
the car fail more often than on the roads they learned from. A model fitted
on the campaign's own tests can see part of it.

### Result 3: what `Initialize` can add

Mean of 10 seeds (42 to 51); "fixed" and "broke": roads per seed whose
decision becomes right or wrong, against `conv_hazard`. "Found": the failures
predicted, of 299.

| Variant (fitted on the training roads of each fold) | Right | per seed | AUC | Median distance | Found | Within ±5 | Fixed | Broke |
|---|---|---|---|---|---|---|---|---|
| `conv_hazard`: the networks, `calibrated` | 79.21 % | 78.98–79.56 % | 0.864 | 2 | 196 | 54.3 % | | |
| recalibrated: `sigmoid(a + b logit)` at every point | 78.86 % | 78.52–79.21 % | 0.863 | 2 | 191 | 52.4 % | 9.7 | 12.8 |
| the networks' logit as one more input of `speed_hazard` | 78.64 % | 77.94–79.21 % | 0.862 | 2 | 193 | 53.5 % | 34.2 | 39.2 |
| **`conv_stack`**: the networks' and a local `speed_hazard`'s P(fail), combined per road | **80.35 %** | **79.45–80.72 %** | 0.864 | 2 | 204 | 56.2 % | 26.8 | 17.0 |

* **`conv_stack` learns three numbers.** `speed_hazard` is fitted on the
  training roads exactly as `speed_hazard` fits itself; then a logistic
  regression of each road's outcome on both models' P(fail), in logit:
  `P(fail) = sigmoid(w0 + w1 logit(p_networks) + w2 logit(p_speed_hazard))`,
  with `speed_hazard`'s L2 penalty. The weights barely move between folds:
  about 0.69, 0.60 and 0.31. The threshold is `calibrated` on that P(fail);
  the answer's road point is still the networks' median.
* **It passes 80 % in 9 of 10 seeds** (80.02–80.72 %; seed 47: 79.45 %). It
  fixes about 27 decisions per seed and breaks 17: 10 roads net. On its own,
  27 against 17 is not conclusive (a sign test gives p = 0.17); Result 4 adds
  that it does no harm where it has nothing to correct.
* **The ranking does not change overall** (AUC 0.864): the gain is in the
  decisions, near the threshold. It finds 9 more failures per seed with 1
  fewer false alarm (recall 68.3 % against 65.4 %, precision 73.0 % against
  71.9 %), and 1.9 points more of the failing tests within ±5 road points.
* **The two other variants lose.** A recalibration of every point changes
  the hazards monotonically, and learns nothing about the roads it got wrong.
  `speed_hazard` with the networks' logit learns 31 weights from 693 roads and
  changes about 73 decisions per seed, more of them for the worse.
* A probe outside the script fitted the combination on `speed_hazard`'s P(fail)
  out of sample (5 inner folds, 5 times the fits): 79.91 % and 79.79 % on
  seeds 42 and 43, against 80.25 % and 80.02 % in sample. In sample,
  `speed_hazard`'s P(fail) is a little too sure, which gives it more weight
  (0.31 against 0.13–0.17), and that weight is what helps here.

### Result 4: on the Frenetic campaigns, nothing

`conv_stack`'s combination against the networks alone on the 20 campaigns
(seed 42): 83.85 % for the networks, 83.78 % combined, a difference of
**−0.07 points** (standard deviation 0.63 from campaign to campaign; better
in 8, worse in 10, the same in 2), from +1.47 to −1.04. The AUC moves by
−0.002 on average.

The networks were trained on other roads of these campaigns, so there is
little for a model of the campaign to correct, and the combination neither
helps nor harms on average. On ours, a campaign the networks never saw, it
fixes 10 roads net per seed. Expect the gain on campaigns that are new to the
networks, and nothing on the others.

### Shipped: `conv_stack`

* **The strategy:** `ConvStack` in
  [`conv_stack.py`](../tool/src/sdc_minimizer/strategies/conv_stack.py), a
  `conv_hazard` whose `Initialize` also fits `speed_hazard` on every streamed
  test and the combination of Result 3 on the roads the threshold learns from.
  The networks decide alone, as `conv_hazard`, without `Initialize`, with
  fewer than 10 failing or 10 passing roads, or when the regression does not
  give both models a positive weight. At an OOB threshold other than 0.5 it
  is `speed_hazard`, as `conv_hazard` is.
* **The tool's own harness gives the same answers:** `make eval-local
  STRATEGY=conv_stack` makes 80.4 % with seed 42, 205 failures found, median
  distance 2 points, the numbers of `--part stack` for seed 42 (80.37 %). The
  official flow (`--split none`): 81.1 %, against `conv_hazard`'s 78.9 %.
  The official evaluator, on the image built from this branch, gives the
  same: 81.1 %, 206 failures found, median distance 2 points (`conv_hazard`'s
  image on the same day: 78.9 %, 195).
* **Time:** in the image (one BLAS thread), the official evaluator's
  `Initialize` on 866 tests takes 18 s wall time, against 13 s for
  `conv_hazard` on the same day (the server's own count: 15.6 s against 11.3
  s to fit); an answer about 11 ms with either (mean 11.1 against 11.8 ms
  over 800 calls). In one process on the laptop, slower that day: 21.3 s
  against 15.4 s per fold, 16.5 against 16.3 ms per answer.

### Decision

Shipped on 20 Dec as the image's default (`v1.2.0`), which reaches the 80 %
of our stretch goal on average and in 9 of 10 seeds. The threshold rule stays
`calibrated` (Result 1). Still open: the networks at other OOB thresholds
(there `conv_stack` is `speed_hazard`).

### Reproduce

```bash
uv run python experiments/path9_campaign_stack.py --part rules       # Result 1, 2 minutes
uv run python experiments/path9_campaign_stack.py --part stack \
  --seeds 42,43,44,45,46,47,48,49,50,51                                # Result 3, 12 minutes
uv run python experiments/path9_campaign_stack.py --part campaigns   # Result 4, about 15 minutes
```
