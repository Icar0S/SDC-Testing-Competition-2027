"""The official ground truth: where did the car first leave its lane?

The rules (5 m right lane, 2 m x 2 m car box, OOB when more than ``threshold``
of the box is outside, nearest road point to the *first* OOB position, ``-1``
if none) are implemented once, in ``sdc_minimizer.geometry``, because the tool
needs the same labels to learn from ``Initialize`` data. This module applies
them to executions and can **verify** them against the upstream evaluator::

    make verify-ground-truth
    # = bash scripts/fetch_upstream.sh && uv run python -m evaluation.ground_truth verify

Why verify against upstream code instead of copying it into our tests? We
import it from a local clone at run time, so the check always runs against the
evaluator's current code, not against a copy that may fall behind.

Important: this module must not import ``sdc_minimizer.generated``. The
upstream evaluator registers protobuf messages with the same names, and protobuf
refuses to load two definitions of the same message in one process.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

import click

from sdc_minimizer.config import DEFAULT_OOB_THRESHOLD
from sdc_minimizer.domain import TestExecution
from sdc_minimizer.geometry import first_oob_road_index

REPO_ROOT = Path(__file__).resolve().parent.parent
#: Where `scripts/fetch_upstream.sh` clones the competition repository.
UPSTREAM_EVALUATOR_DIR = (
    REPO_ROOT
    / ".cache"
    / "upstream"
    / "sdc-testing-competition"
    / "tools"
    / "minimizers"
    / "tool_evaluator"
)


def observed_oob_index(
    execution: TestExecution, oob_threshold: float = DEFAULT_OOB_THRESHOLD
) -> int:
    """Return the official label of an execution: OOB road-point index, or ``-1``."""
    return first_oob_road_index(execution.road.points, execution.trajectory.points, oob_threshold)


def observed_oob_indices(
    executions: Sequence[TestExecution], oob_threshold: float = DEFAULT_OOB_THRESHOLD
) -> list[int]:
    """Return :func:`observed_oob_index` for every execution."""
    return [observed_oob_index(e, oob_threshold) for e in executions]


def load_upstream_evaluator(directory: Path) -> ModuleType:
    """Import the official evaluator's ``main.py`` from a local clone."""
    main_py = directory / "main.py"
    if not main_py.exists():
        raise FileNotFoundError(
            f"{main_py} not found; run `bash scripts/fetch_upstream.sh` to clone upstream"
        )
    # main.py does `import interface_2027_pb2`, which lives next to it.
    sys.path.insert(0, str(directory))
    spec = importlib.util.spec_from_file_location("upstream_tool_evaluator", main_py)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def upstream_oob_index(upstream: ModuleType, execution: TestExecution, oob_threshold: float) -> int:
    """Compute the label with the upstream evaluator's own ``_get_oob_index``."""
    interface = upstream.interface  # the upstream generated protobuf module
    message = interface.SDCTestExecution(
        testCase=interface.SDCTestCase(
            testId=execution.test_id,
            roadPoints=[
                interface.RoadPoint(sequenceNumber=i, x=x, y=y)
                for i, (x, y) in enumerate(execution.road.points.tolist())
            ],
        ),
        trajectory=interface.SDCTrajectory(
            testId=execution.test_id,
            trajectoryPoints=[
                interface.TrajectoryPoint(sequenceNumber=i, x=x, y=y)
                for i, (x, y) in enumerate(execution.trajectory.points.tolist())
            ],
        ),
        hasFailed=execution.has_failed,
    )
    return int(upstream._get_oob_index(message, oob_threshold))


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def cli() -> None:
    """Ground-truth utilities."""


@cli.command()
@click.option(
    "--upstream-dir",
    type=click.Path(path_type=Path, file_okay=False),
    default=UPSTREAM_EVALUATOR_DIR,
    show_default=".cache/upstream/.../tool_evaluator",
    help="Directory of the official evaluator (contains main.py).",
)
@click.option("--data", type=click.Path(path_type=Path), help="Cache file (default: auto).")
@click.option("--oob-threshold", "thresholds", multiple=True, type=float, default=(0.5, 0.25))
@click.option("--limit", type=int, help="Only check the first N tests.")
def verify(
    upstream_dir: Path, data: Path | None, thresholds: tuple[float, ...], limit: int | None
) -> None:
    """Check that our labels equal the official evaluator's on every test."""
    from evaluation.dataset import DatasetError, load_executions

    try:
        upstream = load_upstream_evaluator(upstream_dir)
        executions, source = load_executions(data, limit=limit)
    except (FileNotFoundError, DatasetError) as error:
        raise click.ClickException(str(error)) from error

    all_ok = True
    for threshold in thresholds:
        mismatches = []
        n_oob = 0
        for execution in executions:
            ours = observed_oob_index(execution, threshold)
            theirs = upstream_oob_index(upstream, execution, threshold)
            n_oob += ours != -1
            if ours != theirs:
                mismatches.append((execution.test_id, ours, theirs))
        status = "OK " if not mismatches else "MISMATCH"
        identical = len(executions) - len(mismatches)
        click.echo(
            f"[{status}] threshold {threshold}: {identical}/{len(executions)} "
            f"identical labels ({n_oob} OOB) on {source}"
        )
        for test_id, ours, theirs in mismatches[:10]:
            click.echo(f"    {test_id}: ours={ours} upstream={theirs}")
        all_ok &= not mismatches
    if not all_ok:
        sys.exit(1)


if __name__ == "__main__":
    cli()
