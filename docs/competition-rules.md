# Competition rules and facts

Everything here was checked against the official repository
[christianbirchler-org/sdc-testing-competition](https://github.com/christianbirchler-org/sdc-testing-competition)
on **2026-12-10**, at commit
[`6fdc775`](https://github.com/christianbirchler-org/sdc-testing-competition/tree/6fdc775cdce0be16a86786f10178d063de8e312d)
(2026-11-03). The main sources are
[`competitions/2027.md`](https://github.com/christianbirchler-org/sdc-testing-competition/blob/main/competitions/2027.md)
and the evaluator in
[`tools/minimizers/tool_evaluator/main.py`](https://github.com/christianbirchler-org/sdc-testing-competition/blob/main/tools/minimizers/tool_evaluator/main.py).
The organizers have said the evaluator may be refactored, so re-check these
facts before relying on them (see [Keeping up with upstream](#keeping-up-with-upstream)).
What the organizers said in the repository's forum, and the other submissions,
were read on **2026-12-19** (see [The forum and other submissions](#the-forum-and-other-submissions)).

## Dates (ICST 2027, San Sebastián, Spain)

| Event                              | Date (AoE)      |
|------------------------------------|-----------------|
| Competition opens                  | 1 Dec 2026      |
| **Tool submission**                | **15 Jan 2027** |
| Tool paper submission              | 20 Feb 2027     |
| Camera-ready tool paper submission | 28 Feb 2027     |

## The task: intra-scenario test minimization

* A **test case** is a road: an ordered list of 2D road points `(x, y)`. The car
  starts at the point with sequence number 0.
* BeamNG.tech's built-in autopilot drives it with **risk factor 1.5** and a
  **maximum speed of 120 km/h**.
* A test **fails** when the car drives **out of bounds (OOB)** of its lane; the
  simulation then stops. It **passes** when the car stays in the lane throughout.
* Our tool predicts, **without simulating**, the index of the road point closest
  to where the car first goes OOB, or **`-1`** if the test will pass.

## The gRPC interface

Defined in `tools/minimizers/interface_2027.proto`, vendored unchanged as
[`proto/interface_2027.proto`](../proto/interface_2027.proto).

| RPC          | Input                                       | Output                         |
|--------------|---------------------------------------------|--------------------------------|
| `Name`       | `Empty`                                     | `NameReply{name}`              |
| `Initialize` | stream of `SDCTestExecution` (road, trajectory, `hasFailed`) | `InitializationReply{ok}` |
| `Minimize`   | `SDCTestCase{testId, roadPoints}`           | `MinimizationReply{testId, roadPoint}` |

The proto has no `package` statement, so the service's full name is just
`CompetitionTool`. Field names must match exactly, because the evaluator's stubs
are generated from the same file.

## How the official evaluator computes the ground truth

`_get_oob_index` in the evaluator:

1. **Centre line:** `shapely.LineString` through the road points.
2. **Lane:** the right side, 5 m wide: `center_line.buffer(distance=-5, single_sided=True)`.
3. **Car:** a 2 m × 2 m **axis-aligned** box centred on each trajectory position.
   It does not rotate with the car's heading.
4. **OOB:** `difference(box, lane).area / box.area > oob`. The comparison is
   *strictly greater*, so exactly 50 % outside is still in the lane.
5. **Label:** the road point with the smallest Euclidean distance to the
   **first** OOB position (ties go to the lowest index), or `-1` if no position is OOB.

The threshold is 0.5 in the evaluator (`Evaluator.evaluate(..., oob=0.5)`); the
organizers may try smaller values. In our code it is configurable
(`SDC_OOB_THRESHOLD`, `--oob-threshold`).

**Verified:** `make verify-ground-truth` imports the upstream `main.py` and
compares its labels with ours on all 866 tests of `campaign_11_frenetic`: they
are identical at both 0.5 and 0.25.

## How the official evaluator runs

```bash
docker run --rm --net=host evaluator-image --tool-uri localhost:50051 name
docker run --rm --net=host evaluator-image --tool-uri localhost:50051 initialize --sensodat-uri mongodb://localhost:27017
docker run --rm --net=host evaluator-image --tool-uri localhost:50051 minimize --evaluation
```

* Data comes from [SensoDat](https://github.com/christianbirchler-org/sensodat) in
  MongoDB: URI `mongodb://localhost:27017`, database `sensodat`, collection
  `campaign_11_frenetic` (all defaults).
* `minimize --evaluation` prints one line per test:
  `EvaluationReport(test_id='...', observed_oob_id=N, estimated_oob_id=M)`.

## Ranking

The organizers list three criteria: **time to initialize**, **time to run the
minimization**, and **accuracy** of the predicted location. **No formula and no
tolerance have been published.** The evaluator prints observed and estimated
indices but does not aggregate them or measure time.

**Our reading (team decision):** the upstream repository, `2027.md` and the
organizers' answers in its forum are our only sources, and we do not ask the
organizers. Without a stated tolerance, the closer the answer to the true point,
the better. The organizers' forum answer of 30 Nov 2026 says the same, and is
not a formula yet (see [below](#the-forum-and-other-submissions)). So
[`evaluation/metrics.py`](../evaluation/metrics.py) puts two numbers first:
right pass/fail decisions (`-1` vs. a road point), then the distance to the true
point on correctly predicted failures. Exact match stays in the report as the
strictest reading.

## Evaluation environment

A virtual machine with **GPU/CUDA**, **Docker** and **no internet access**. The
tool runs in its own container, listens on **port 50051**, and is reached with
`--net=host`. Everything (packages, models, weights) must be inside the image.

## Submission

* **Preferred:** a pull request to the competition repository with the tool in a
  `tool` directory, a `LICENSE.md`, and a link to a **pre-built Docker image**.
  Our `tool/` directory is self-contained for this reason, and a version tag
  publishes our image to `ghcr.io/icar0s/curvecut` (see the README,
  *Publishing the image*).
* **Closed source:** email the repository to `christian.birchler@unibe.ch` with
  the subject `[2027 SDC Tool Competition] Submission <TOOL NAME>`. Our tool
  name is **CurveCut**.

## Observations and differences found while building this repository

These are what we found upstream on 2026-12-10, where it is ambiguous or differs
from what one might assume. Re-check them when upstream changes.

1. **`minimize` does not call `Initialize`.** It is a separate evaluator command.
   The tool must give sensible answers without training data. Ours do: every
   strategy has untrained defaults.
2. **`initialize` and `minimize` read the same collection.** Training data equals
   test data in the official flow, which rewards memorization. Our local harness
   therefore defaults to 5-fold cross-validation (`--split none` mimics upstream).
3. **`hasFailed` is not the label we are scored against.** `hasFailed` is the
   simulator's verdict (`test_outcome != "PASS"`); scoring uses the geometric
   rule above. In `campaign_11_frenetic` they disagree on 73 of 866 tests:
   45 FAIL without geometric OOB, 28 PASS with one. Example:
   `mt_set5/frenetic/test-656` passed in the simulator, but 54 % of the box is
   outside the lane on a tight right turn, so its label is 23.
4. **The threshold changes the labels a lot.** At 0.5, 299 tests (34.5 %) are
   OOB; at 0.25, 663 (76.6 %).
5. **Road start.** The lane polygon ends flat at road point 0, so a car centred
   exactly on it is 50 % "outside". Harmless at 0.5 (strictly greater), but it is
   OOB at any smaller threshold. In SensoDat the first recorded position is
   about 3.5 m into the road, so this does not happen there.
6. **The sample tool path.** `2027.md` mentions `tools/minimizers/sample_tool`;
   the directory is actually `tools/minimizers/random_baseline_python`.
7. **`initialize --sensodat-uri` has no default** (pymongo then uses
   `localhost:27017`); `minimize` defaults to `mongodb://localhost:27017`.
8. **Python version.** The evaluator pins `numpy==2.5.4`, which needs Python
   3.12 or newer. We use Python 3.12 so our geometry stack matches the evaluator's.
9. **License.** The upstream repository is GPL-3.0, with the plain license
   text and no "only" or "or later" notice. **Team decision (17 Dec):** our
   tool is GPL-3.0-or-later too ([`LICENSE.md`](../LICENSE.md), the same
   text), so the vendored `.proto`, the stubs generated from it and our code
   share one license. We copy no other upstream code: ground-truth
   verification imports the evaluator from a local clone at run time.

## SensoDat `campaign_11_frenetic` at a glance

| Fact                                   | Value                                 |
|----------------------------------------|---------------------------------------|
| Tests                                  | 866                                   |
| Run configuration                      | rf 1.5, OOB 0.5, max speed 120 (all)  |
| Road points per test                   | 197 (all), about 0.9 m apart          |
| Road length                            | 129 to 229 m                          |
| Trajectory samples                     | 1 to 158, median 89, about 0.11 s apart |
| Simulator FAIL                         | 316 (36.5 %)                          |
| Geometric OOB at 0.5 (the label)       | 299 (34.5 %)                          |
| Tightest turn per road                 | radius between about 12 and 25 m      |

Run `uv run python -m evaluation.dataset info` to print these from your copy.

## The forum and other submissions

Read on 2026-12-19 in the repository's
[discussions](https://github.com/christianbirchler-org/sdc-testing-competition/discussions)
and pull requests. These are answers and examples, **not rules**: the rules are
`2027.md`, and the organizers will announce the scoring later.

**[Discussion #67](https://github.com/christianbirchler-org/sdc-testing-competition/discussions/67)**,
"Questions about 2027 rules", answered by the organizer Christian Birchler on
30 Nov 2026:

* A team of one person may take part.
* AI assistants may be used, under the same guidelines as ICST 2027's research
  track (they cover how to disclose their use in the paper).
* The PR and the image can be updated any number of times; the most recent
  version after the deadline (15 Jan 2027 AoE) is the one evaluated.
* The tool goes in `tools/minimizers/`; a PR in another directory is not
  rejected for that.
* Anyone can submit a tool by PR, but to be part of the competition and of its
  report, a paper must be submitted and presented at the conference.
* **Scoring:** the organizers "will come up with a clear scoring mechanism".
  The closer to the true point, the better: "something like" `1/|i_oob - î|`,
  where `î` is the tool's index, or perhaps a distance in metres. They do not
  disclose the metric yet, "to avoid potential bias in the results". How a
  `-1` is scored is not said.
* A follow-up of 13 Dec 2026 asks whether a missed failure (`-1` on a failing
  test) and a false alarm are penalized, and equally. **It had no answer on
  19 Dec.** So we keep two headline numbers, right pass/fail decisions and
  the distance on found failures (see [Ranking](#ranking)).

**What this changes for us.** Under a score like `1 / (1 + |error|)`, the
answer that maximizes the expected score is not always the median we answer.
We measured it: on the networks of `conv_hazard`, the median scores as well as
the best alternative, on the other collections' roads and on ours
(`experiments/README.md`, Path 8, "Which road point to answer"). So the answer
rule stays.

**Other 2027 submissions.** One was open on 19 Dec:
[PR #68](https://github.com/christianbirchler-org/sdc-testing-competition/pull/68),
IM4SDC, opened on 6 Dec 2026. It ships a pre-trained network as an ONNX file
(convolutions, attention and a recurrent layer), trained on 25,782 SensoDat
roads of the AmbieGen, Frenetic and FreneticV generators, and calibrates its
alarm threshold in `Initialize`. The organizer thanked the authors in the PR
and said they would reach out there if they met issues. Nobody objected to a
model trained on other SensoDat roads. Neither `2027.md` nor the forum forbids
or allows it, so this is an example, not a rule. **Team decision (19 Dec):**
ship `conv_hazard`, a model pre-trained on other SensoDat collections, and say
in its README and in the paper which collections it learned from.

The forum's other discussions are about the 2024 to 2026 editions (test
selection and prioritization), with no shared tools or data for 2027.

## Keeping up with upstream

```bash
make sync-proto            # did the official .proto change?
make verify-ground-truth   # does our ground truth still equal the evaluator's?
make eval-official         # does the latest evaluator still work with our tool?
```

CI runs `make sync-proto` weekly. When something changes, update this file with
the date, the new upstream commit, and what changed.
