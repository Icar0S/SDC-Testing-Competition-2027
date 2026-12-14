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
