# Tutorial: adding a strategy

A strategy is one Python class with two methods:

* `fit(executions)`: optional; learn from already executed tests.
* `predict(road) -> int`: return the index of the road point nearest to where the
  car will first leave its lane, or `-1` if the test will pass.

In this tutorial we add `typical_position`: if most training tests failed, it
predicts the place along the road where failures usually happen. It is not a good
strategy, but it uses every part of the interface. It takes about ten minutes.

## Step 1: write the class

Create `tool/src/sdc_minimizer/strategies/typical_position.py`:

```python
"""Example strategy: answer the typical OOB position when failures are common."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from sdc_minimizer.config import Settings
from sdc_minimizer.domain import Road, TestExecution
from sdc_minimizer.geometry import NO_OOB, first_oob_road_index
from sdc_minimizer.strategies.base import Strategy


class TypicalPosition(Strategy):
    """Predict the median relative OOB position if most training tests failed.

    Learns two numbers in ``fit``: the share of failing tests, and where along
    the road (as a fraction from 0 = start to 1 = end) failures usually happen.
    """

    name = "typical_position"
    description = "Median relative OOB position if most training tests fail, else -1."

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__(settings)
        # Defaults for when Initialize is never called: predict "pass".
        self.failure_rate = 0.0
        self.relative_position = 0.5

    def fit(self, executions: Sequence[TestExecution]) -> None:
        """Learn the failure rate and the median relative OOB position."""
        if not executions:
            return
        threshold = self.settings.oob_threshold
        labels = [
            first_oob_road_index(e.road.points, e.trajectory.points, threshold) for e in executions
        ]
        positions = [
            label / (len(e.road) - 1)
            for label, e in zip(labels, executions, strict=True)
            if label != NO_OOB
        ]
        self.failure_rate = len(positions) / len(executions)
        if positions:
            self.relative_position = float(np.median(positions))

    def predict(self, road: Road) -> int:
        """Return the typical OOB index, or -1 when failures are rare."""
        if len(road) == 0 or self.failure_rate <= 0.5:
            return NO_OOB
        return round(self.relative_position * (len(road) - 1))
```

Things to notice:

* **`name`** is the key you select the strategy with; **`description`** is shown
  by `python -m sdc_minimizer strategies`.
* **Labels come from `first_oob_road_index`**, the same rule the official
  evaluator scores with. Do not use `execution.has_failed` as the label: it is the
  simulator's verdict and disagrees with the scored label on about 8 % of
  SensoDat tests (see [competition-rules.md](competition-rules.md)).
* **`self.settings.oob_threshold`** keeps the strategy correct if the organizers
  change the threshold.
* **The constructor sets usable defaults.** The evaluator may call `Minimize`
  without ever calling `Initialize`.

## Step 2: register it (one line)

In `tool/src/sdc_minimizer/strategies/__init__.py`, import the class and add it
to `_REGISTERED`:

```python
from sdc_minimizer.strategies.typical_position import TypicalPosition

_REGISTERED: tuple[type[Strategy], ...] = (
    NeverFails,
    RandomPoint,
    MaxCurvature,
    CurveDanger,
    SpeedHazard,
    TypicalPosition,
)
```

`tests/test_strategies.py` has a check that lists the expected strategy names;
add `"typical_position"` there too.

## Step 3: try it

```bash
uv run python -m sdc_minimizer strategies        # is it listed?
make selfcheck STRATEGY=typical_position         # does it answer over gRPC?
make test                                        # every strategy is checked automatically
make eval-local STRATEGY=typical_position        # how good is it? (needs make sensodat-up)
```

`tests/test_strategies.py` and `tests/test_server.py` run **every registered
strategy** through the basic checks: valid indices, empty roads, training on an
empty set, and the gRPC round trip. You get that coverage for free.

## Step 4: read the result

On `campaign_11_frenetic`, only 34.5 % of the tests fail at the default 0.5
threshold. `typical_position` learns that failures are rare, answers `-1` every
time, and scores exactly like `never_fails` (65.5 % right pass/fail decisions).
Now try the smaller threshold the organizers mentioned:

```bash
make eval-local STRATEGY=typical_position ARGS="--oob-threshold 0.25"
make eval-local STRATEGY=never_fails      ARGS="--oob-threshold 0.25"
```

At 0.25, 77 % of the tests fail, so `typical_position` predicts a failure
everywhere, always at the same relative position. Its right pass/fail decisions
jump to 76.6 %, against 23.4 % for `never_fails`. But its median distance to
the true point is 45 road points, about 40 m. The lesson: deciding *whether* is
half of the job; a good strategy must also place the failure *close* to where it
happens. The per-test CSV in
`results/local_typical_position.csv` shows where it went wrong, and
`make plot STRATEGY=typical_position ARGS="--test-id <id>"` draws one test.

## Step 5: ship it

* Make it the default: change `DEFAULT_STRATEGY` in `config.py`,
  `SDC_STRATEGY` in `tool/Dockerfile`, `STRATEGY` in the `Makefile` (which
  `make docker-run` passes to the image) and the default in `tool/README.md`.
  `tests/test_repository.py` fails if they disagree. Alternatively, leave the
  defaults and run `docker run -e SDC_STRATEGY=typical_position ...`.
* `make docker-build && make docker-check-offline` proves that it works offline.
* With the tool running (`make docker-run`), `make eval-official` runs the real
  evaluator against it.

## Rules of thumb

* **No network at run time.** Everything the strategy needs, such as model
  weights, must be in `tool/` and copied into the image by the Dockerfile.
  Add a runtime package with `uv add --package sdc-minimizer "<pkg>==<version>"`,
  then run `make lock` to refresh `tool/requirements.lock`, which the Docker
  image installs from.
* **Keep `predict` fast.** Minimization time is part of the ranking. Put
  expensive work in `fit`, which runs once.
* **Keep `fit` reasonable too.** Initialization time also counts.
  `make eval-grpc` prints both times as the evaluator would measure them.
* **Never import protobuf types** in a strategy. Use `Road`, `Trajectory`
  and `TestExecution` from `domain.py`.
* **Be reproducible.** Seed any randomness from `self.settings.seed`.
* **Do not worry about crashes taking the server down.** The server catches
  them and answers `-1` (or `ok=false` for `fit`), but they are logged and count
  as wrong answers, so test the edge cases: empty roads, very short roads,
  `fit([])`.
