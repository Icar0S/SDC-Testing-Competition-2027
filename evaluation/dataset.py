"""Load SensoDat test executions for local evaluation.

Two sources give the same result, a list of :class:`TestExecution`:

* **MongoDB**, filled by ``make sensodat-up``. The official evaluator reads this.
* **A gzipped JSON cache** (``data/cache/<collection>.json.gz``), exported from
  MongoDB by the same command, so evaluations run without a database.

Field mapping. This is our own re-implementation of what the official
evaluator's MongoDB aggregation pipeline extracts, not a copy of it:

=================  ===========================================================
Value              MongoDB document field
=================  ===========================================================
test id            ``OpenDRIVE.header.sdc_test_info.@test_id``
outcome            ``OpenDRIVE.header.sdc_test_info.@test_outcome`` (``"PASS"`` or ``"FAIL"``)
road points        ``OpenDRIVE.road.planView.geometry[].@x`` / ``.@y`` (strings)
trajectory         ``execution_data.simulation_data[].position[0]`` / ``[1]``
=================  ===========================================================

``has_failed`` is ``outcome != "PASS"``, exactly as in the evaluator.

All coordinates are rounded to 32-bit floats. The evaluator sends them through
the proto's ``float`` fields and computes the ground truth on those rounded
values, so we must use exactly the same numbers.

Usage::

    uv run python -m evaluation.dataset export   # MongoDB -> cache file
    uv run python -m evaluation.dataset info     # print dataset statistics
"""

from __future__ import annotations

import gzip
import json
import time
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import click
import numpy as np

from sdc_minimizer.domain import Road, TestExecution, Trajectory

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MONGO_URI = "mongodb://localhost:27017"
DEFAULT_DATABASE = "sensodat"
DEFAULT_COLLECTION = "campaign_11_frenetic"
CACHE_FORMAT = "sdc-minimizer-executions"
CACHE_VERSION = 1

# Only fetch the fields we need: SensoDat documents also hold 81 sensor time series.
_PROJECTION = {
    "OpenDRIVE.header.sdc_test_info.@test_id": 1,
    "OpenDRIVE.header.sdc_test_info.@test_outcome": 1,
    "OpenDRIVE.road.planView.geometry.@x": 1,
    "OpenDRIVE.road.planView.geometry.@y": 1,
    "execution_data.simulation_data.position": 1,
}


class DatasetError(RuntimeError):
    """Raised when the dataset cannot be loaded; the message says how to fix it."""


def default_cache_path(collection: str = DEFAULT_COLLECTION) -> Path:
    """Return where ``make sensodat-up`` writes the cache for ``collection``."""
    return REPO_ROOT / "data" / "cache" / f"{collection}.json.gz"


def _float32(values: Iterable[Sequence[float]]) -> np.ndarray:
    return np.array(list(values), dtype=np.float32).astype(np.float64).reshape(-1, 2)


def execution_from_document(document: dict[str, Any]) -> TestExecution:
    """Convert one SensoDat MongoDB document into a :class:`TestExecution`."""
    info = document["OpenDRIVE"]["header"]["sdc_test_info"]
    geometry = document["OpenDRIVE"]["road"]["planView"]["geometry"]
    if isinstance(geometry, dict):  # XML-to-JSON gives a dict when there is one element
        geometry = [geometry]
    samples = document["execution_data"]["simulation_data"]
    road = Road(
        test_id=str(info["@test_id"]),
        points=_float32((float(g["@x"]), float(g["@y"])) for g in geometry),
    )
    trajectory = Trajectory(points=_float32((s["position"][0], s["position"][1]) for s in samples))
    return TestExecution(road, trajectory, has_failed=info["@test_outcome"] != "PASS")


def load_from_mongo(
    uri: str = DEFAULT_MONGO_URI,
    collection: str = DEFAULT_COLLECTION,
    database: str = DEFAULT_DATABASE,
    limit: int | None = None,
) -> list[TestExecution]:
    """Read test executions from MongoDB, in natural order (as the evaluator does)."""
    import pymongo  # only the evaluation tooling needs it
    from pymongo.errors import PyMongoError

    client: pymongo.MongoClient[dict[str, Any]] = pymongo.MongoClient(
        uri, serverSelectionTimeoutMS=5000
    )
    try:
        documents = client[database][collection].find({}, _PROJECTION, limit=limit or 0)
        executions = [execution_from_document(d) for d in documents]
    except PyMongoError as error:
        raise DatasetError(
            f"cannot read {database}.{collection} from {uri}: {error}\n"
            "Is MongoDB running? Start it and load the data with `make sensodat-up`."
        ) from error
    finally:
        client.close()
    if not executions:
        raise DatasetError(
            f"{database}.{collection} at {uri} is empty; load it with `make sensodat-up`."
        )
    return executions


def save_cache(executions: Sequence[TestExecution], path: Path, source: str) -> None:
    """Write executions to a gzipped JSON file (coordinates as plain lists)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": CACHE_FORMAT,
        "version": CACHE_VERSION,
        "source": source,
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "executions": [
            {
                "test_id": e.test_id,
                "has_failed": e.has_failed,
                "road": e.road.points.tolist(),
                "trajectory": e.trajectory.points.tolist(),
            }
            for e in executions
        ],
    }
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        json.dump(payload, handle, separators=(",", ":"))


def load_cache(path: Path) -> list[TestExecution]:
    """Read executions written by :func:`save_cache`."""
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        payload = json.load(handle)
    if payload.get("format") != CACHE_FORMAT or payload.get("version") != CACHE_VERSION:
        raise DatasetError(f"{path} is not a version-{CACHE_VERSION} cache; re-export it")
    return [
        TestExecution(
            road=Road(item["test_id"], item["road"]),
            trajectory=Trajectory(item["trajectory"]),
            has_failed=item["has_failed"],
        )
        for item in payload["executions"]
    ]


def load_executions(
    cache: Path | None = None,
    mongo_uri: str = DEFAULT_MONGO_URI,
    collection: str = DEFAULT_COLLECTION,
    limit: int | None = None,
) -> tuple[list[TestExecution], str]:
    """Load executions from the cache if it exists, otherwise from MongoDB.

    Returns:
        The executions and a short description of where they came from.
    """
    cache_path = cache if cache is not None else default_cache_path(collection)
    if cache_path.exists():
        executions = load_cache(cache_path)
        source = f"{cache_path.name} (cache)"
    elif cache is not None:
        raise DatasetError(f"cache file {cache} does not exist")
    else:
        executions = load_from_mongo(mongo_uri, collection)
        source = f"{collection} (MongoDB {mongo_uri})"
    if limit is not None:
        executions = executions[:limit]
    return executions, source


# ---------------------------------------------------------------------------- CLI
@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def cli() -> None:
    """Export SensoDat from MongoDB to a cache file, or print dataset statistics."""


@cli.command()
@click.option("--mongo-uri", default=DEFAULT_MONGO_URI, show_default=True)
@click.option("--collection", default=DEFAULT_COLLECTION, show_default=True)
@click.option(
    "--out", type=click.Path(path_type=Path), help="Default: data/cache/<collection>.json.gz"
)
def export(mongo_uri: str, collection: str, out: Path | None) -> None:
    """Read a collection from MongoDB and write the cache file."""
    start = time.perf_counter()
    try:
        executions = load_from_mongo(mongo_uri, collection)
    except DatasetError as error:
        raise click.ClickException(str(error)) from error
    path = out or default_cache_path(collection)
    save_cache(executions, path, source=f"{mongo_uri}/{DEFAULT_DATABASE}.{collection}")
    size_mb = path.stat().st_size / 1e6
    elapsed = time.perf_counter() - start
    click.echo(
        f"Exported {len(executions)} executions to {path} ({size_mb:.1f} MB) in {elapsed:.1f} s"
    )


@cli.command()
@click.option("--data", type=click.Path(path_type=Path), help="Cache file (default: auto).")
@click.option("--collection", default=DEFAULT_COLLECTION, show_default=True)
@click.option("--oob-threshold", default=0.5, show_default=True)
def info(data: Path | None, collection: str, oob_threshold: float) -> None:
    """Print statistics: size, pass/fail balance, and simulator vs geometric labels."""
    from evaluation.ground_truth import observed_oob_index

    try:
        executions, source = load_executions(data, collection=collection)
    except DatasetError as error:
        raise click.ClickException(str(error)) from error
    observed = np.array([observed_oob_index(e, oob_threshold) for e in executions])
    simulator_fail = np.array([e.has_failed for e in executions])
    geometric_fail = observed != -1
    road_points = np.array([len(e.road) for e in executions])
    samples = np.array([len(e.trajectory) for e in executions])
    n = len(executions)

    def spread(values: np.ndarray) -> str:
        return f"min {values.min()}, median {np.median(values):.0f}, max {values.max()}"

    def share(mask: np.ndarray) -> str:
        return f"{mask.sum():4d} ({mask.mean():5.1%})"

    click.echo(f"Source: {source}")
    click.echo(f"Tests:  {n}")
    click.echo(f"Road points per test:          {spread(road_points)}")
    click.echo(f"Trajectory samples per test:   {spread(samples)}")
    click.echo(f"Simulator verdict FAIL:        {share(simulator_fail)}")
    click.echo(
        f"Geometric OOB (> {oob_threshold} outside): {share(geometric_fail)}  <- what is scored"
    )
    click.echo(f"  both agree:                  {(simulator_fail == geometric_fail).sum():4d}")
    click.echo(f"  FAIL but no geometric OOB:   {(simulator_fail & ~geometric_fail).sum():4d}")
    click.echo(f"  PASS but geometric OOB:      {(~simulator_fail & geometric_fail).sum():4d}")
    click.echo(f"Baseline 'never_fails' exact-match accuracy: {(~geometric_fail).mean():.1%}")


if __name__ == "__main__":
    cli()
