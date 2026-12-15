"""Path 4 experiment: train on more SensoDat collections.

The question (docs/status-and-roadmap.md, Path 4): the hazard model still learns
from more data (fact 14: +0.015 AUC each time the data doubles). SensoDat has 36
collections, about 32,600 executed tests, and we train on one of them
(``campaign_11_frenetic``, 866 tests). Do the other collections, run with the
same settings, make more right pass/fail decisions on ``campaign_11_frenetic``?

Parts:

* ``--part fetch``: download every other collection whose tests ran with the
  competition's settings, and keep only what the tool sees: the road, the car's
  positions and the outcome. It streams each Git LFS object (12.9 GB in all),
  checks its SHA-256 against the LFS pointer, reads one BSON document at a time
  and writes ``data/cache/<collection>.json.gz`` (about 4 MB each). It also
  writes ``results/experiments/path4_collections.json``: per collection, the
  number of tests, their outcomes, and the documents left out.
* ``--part overlap``: are any roads of the other collections the same as a
  ``campaign_11_frenetic`` road, exactly or in shape (curvature profile)? Such
  a road would leak a test answer into training, so ``--part cv`` and
  ``--part boost`` leave them out (there are none).
* ``--part transfer``: ``speed_hazard`` fitted on one collection and scored on
  ``campaign_11_frenetic``, and the other way round: how alike are they?
* ``--part cv``: ``speed_hazard``'s logistic hazard model, with extra roads
  added to its training folds.
* ``--part boost``: gradient boosting as the hazard model (needs scikit-learn),
  trained with the extra roads or on them only.

``cv`` and ``boost`` run 5 seeds x 5 folds on ``campaign_11_frenetic``, the
folds of ``make eval-local``, compared in pairs with ``speed_hazard`` as
shipped (variant ``base``). Extra roads only ever train: the test folds are
always the same ``campaign_11_frenetic`` tests, and the pass/fail threshold is
chosen on the ``campaign_11_frenetic`` training roads only, as ``Initialize``
would do with the competition's tests.

How the extra roads are used:

* Two sampling rates: ``campaign_11_frenetic`` records the car's position about
  every 1.6 m, and so do 9 other collections (campaign_10 and 11 ambiegen,
  campaign_11_frenetic_v, all of campaigns 13 and 14); the other 25 record it
  about every 0.7 m. The speed model learns metres per trajectory sample, so it
  learns only from roads sampled like ours (its R² hardly grows after a few
  thousand roads). In ``cv`` that is our training roads and 2,000 random roads
  of those 9 collections, fitted once per fold and shared by the variants. In
  ``boost`` it is the 2,000 extra roads alone, so every road's inputs are the
  same in every fold.
* Memory: the hazard model learns from one row per road point, and 30,000 extra
  roads give 5 million rows, too many for a laptop. So the extra roads keep
  every exit row but a random 10 % of their in-lane rows, each weighted by 10:
  the weighted fit has the same expected likelihood. The logistic fit reads
  them a block at a time.
* ``offsets`` (``cv``): each extra collection gets its own intercept, so its
  failure rate (21 to 46 % at OOB threshold 0.5, ours is 35 %) does not shift
  ours; predictions use our intercept.

Variants of ``--part cv`` (``--variants``): ``speed`` only swaps in the shared
speed model; ``+same`` adds the hazard rows of the 9 collections sampled like
ours and ``+same/4`` those of a random quarter of their roads; ``+all`` adds
those of all 34 collections. ``lean`` checks the code: the path of the other
variants without any extra road, it must answer exactly as ``base``.

Variants of ``--part boost``: see BOOST_VARIANTS. ``boost +frenetic`` trains on
our training roads and the roads of the frenetic collections; ``boost
frenetic`` on those extra roads only, so the model is the same in every fold,
as a model shipped in the image would be. ``ensemble`` and ``mixed`` average
several such models; ``tuned`` and ``rate`` choose the threshold another way.
``--boost`` changes the boosting settings, ``--context`` adds the speed model's
18 road context inputs, and ``--speed-model hgb`` swaps the speed model.

Run from the repository root (needs the cache of ``make sensodat-up``):

    uv run python experiments/path4_more_data.py --part fetch      # about 15 minutes, 12.9 GB
    uv run python experiments/path4_more_data.py --part overlap    # about 4 minutes
    uv run python experiments/path4_more_data.py --part transfer   # about 5 minutes
    uv run python experiments/path4_more_data.py --part cv         # about 30 minutes
    uv run --with scikit-learn python experiments/path4_more_data.py --part boost  # 10 minutes
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import click
import numpy as np
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from next_steps_probes import auc, p_fail_and_median, scores
from path6_road_start import START_LABELS

from evaluation.dataset import (
    default_cache_path,
    execution_from_document,
    load_cache,
    load_executions,
    save_cache,
)
from evaluation.ground_truth import observed_oob_indices
from evaluation.run_local import make_splits
from sdc_minimizer.config import Settings
from sdc_minimizer.domain import TestExecution
from sdc_minimizer.geometry import (
    NO_OOB,
    cumulative_length,
    first_oob_position,
    nearest_road_point_index,
)
from sdc_minimizer.road_start import start_outside_lane
from sdc_minimizer.speed_model import SpeedModel, road_context, speed_samples
from sdc_minimizer.strategies.curve_danger import (
    CURVATURE_WINDOW,
    L2_PENALTY,
    CurveDanger,
    _best_threshold,
    _sigmoid,
    calibrated_threshold,
    find_curves,
    first_oob_distribution,
    fit_logistic,
    median_index,
)
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

RESULTS = Path(__file__).resolve().parents[1] / "results" / "experiments"
SEEDS = (42, 43, 44, 45, 46)
SENSODAT = "christianbirchler-org/sensodat/main/mongodump/sensodat/{name}.bson"
#: The small text file in the Git tree: the LFS object's SHA-256 and size.
POINTER_URL = "https://raw.githubusercontent.com/" + SENSODAT
#: The LFS object itself: the collection's BSON dump.
MEDIA_URL = "https://media.githubusercontent.com/media/" + SENSODAT
#: The run settings of ``campaign_11_frenetic``, the official evaluator's default.
COMPETITION_SETTINGS = {
    "@rf": "1.5",
    "@oob": "0.5",
    "@max_speed": "120",
    "@obstacles": "False",
    "@bump_dist": "20",
    "@delineator_dist": "None",
    "@tree_dist": "None",
    "@field_of_view": "120",
}
OWN = "campaign_11_frenetic"
#: Every other collection; campaign_2_frenetic_v is left out, its documents do
#: not record their run settings.
EXTRA = (
    "campaign_2_ambiegen",
    "campaign_2_frenetic",
    "campaign_3_ambiegen",
    "campaign_3_frenetic",
    "campaign_4_ambiegen",
    "campaign_4_frenetic",
    "campaign_4_frenetic_v",
    "campaign_5_ambiegen",
    "campaign_5_frenetic",
    "campaign_5_frenetic_v",
    "campaign_6_ambiegen",
    "campaign_6_frenetic",
    "campaign_6_frenetic_v",
    "campaign_7_ambiegen",
    "campaign_7_frenetic",
    "campaign_7_frenetic_v",
    "campaign_8_ambiegen",
    "campaign_8_frenetic",
    "campaign_9_ambiegen",
    "campaign_9_frenetic",
    "campaign_10_ambiegen",
    "campaign_11_ambiegen",
    "campaign_11_frenetic_v",
    "campaign_12_frenetic",
    "campaign_12_freneticV",
    "campaign_13_ambiegen",
    "campaign_13_frenetic",
    "campaign_13_frenetic_v",
    "campaign_14_ambiegen",
    "campaign_14_frenetic",
    "campaign_14_frenetic_v",
    "campaign_15_ambiegen",
    "campaign_15_frenetic",
    "campaign_15_freneticV",
)
CHUNK = 1 << 20
#: Two roads count as the same shape when their curvature differs by less than
#: this at every point (1/m). Within campaign_11_frenetic the closest pair
#: differs by about 0.02 (fact 13).
SAME_SHAPE = 0.005
#: A collection is sampled like ours when the car's median distance between two
#: trajectory samples is within this factor of ours (1.6 m); the others are
#: 2.2 to 2.4 times as dense.
SAME_RATE = 1.4
#: Extra rows per block of the hazard fit, which reads them a block at a time.
BLOCK_ROWS = 50_000


# --- fetch ----------------------------------------------------------------------------


def lfs_pointer(name: str) -> tuple[str, int]:
    """The SHA-256 and size of a collection's Git LFS object."""
    with urllib.request.urlopen(POINTER_URL.format(name=name), timeout=60) as response:
        text = response.read().decode("utf-8")
    fields = {key: value for key, _, value in (line.partition(" ") for line in text.splitlines())}
    return fields["oid"].removeprefix("sha256:"), int(fields["size"])


@dataclass
class Fetched:
    """What one collection gave."""

    executions: list[TestExecution] = field(default_factory=list)
    settings: Counter[str] = field(default_factory=Counter)
    outcomes: Counter[str] = field(default_factory=Counter)
    skipped: Counter[str] = field(default_factory=Counter)

    def add(self, document: dict[str, Any]) -> None:
        """Keep a document's test if it ran with the competition's settings."""
        header = document["OpenDRIVE"]["header"]
        run_config = header.get("run_config") or {}
        same = all(run_config.get(k) == v for k, v in COMPETITION_SETTINGS.items())
        self.settings["competition" if same else json.dumps(run_config, sort_keys=True)] += 1
        info = header["sdc_test_info"]
        if not same:
            self.skipped["other settings"] += 1
        elif info.get("@is_valid") != "True":
            self.skipped["not valid"] += 1
        else:
            execution = execution_from_document(document)
            if len(execution.trajectory.points) < 2:
                self.skipped["no trajectory"] += 1
            else:
                self.outcomes[info["@test_outcome"]] += 1
                self.executions.append(execution)


def fetch_collection(name: str) -> dict[str, Any]:
    """Stream one collection, keep the tests run with the competition's settings."""
    import bson  # only this part needs it (pymongo's BSON codec)

    expected_sha, expected_size = lfs_pointer(name)
    digest, received, buffer, fetched = hashlib.sha256(), 0, bytearray(), Fetched()
    with urllib.request.urlopen(MEDIA_URL.format(name=name), timeout=120) as response:
        while chunk := response.read(CHUNK):
            digest.update(chunk)
            received += len(chunk)
            buffer += chunk
            # A BSON dump is a sequence of documents, each starting with its size.
            while len(buffer) >= 4 and len(buffer) >= int.from_bytes(buffer[:4], "little"):
                size = int.from_bytes(buffer[:4], "little")
                fetched.add(bson.decode(bytes(buffer[:size])))
                del buffer[:size]
    if buffer:
        raise click.ClickException(f"{name}: {len(buffer)} bytes left after the last document")
    if received != expected_size or digest.hexdigest() != expected_sha:
        raise click.ClickException(f"{name}: download does not match its Git LFS pointer")
    source = f"SensoDat {name} (sha256 {expected_sha})"
    save_cache(fetched.executions, default_cache_path(name), source)
    return {
        "tests": len(fetched.executions),
        "outcomes": dict(fetched.outcomes),
        "settings": dict(fetched.settings),
        "skipped": dict(fetched.skipped),
        "sha256": expected_sha,
        "bytes": received,
    }


def part_fetch(names: Sequence[str]) -> None:
    summary_path = RESULTS / "path4_collections.json"
    summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name in names:
        if name in summary and default_cache_path(name).exists():
            print(f"   {name}: already fetched ({summary[name]['tests']} tests)")
            continue
        start = time.perf_counter()
        summary[name] = fetch_collection(name)
        summary_path.write_text(json.dumps(summary, indent=1))
        s = summary[name]
        print(
            f"   {name}: {s['tests']} tests, outcomes {s['outcomes']}, skipped {s['skipped']} "
            f"({s['bytes'] / 1e6:.0f} MB in {time.perf_counter() - start:.0f} s)",
            flush=True,
        )
    total = sum(summary[n]["tests"] for n in names)
    print(f"\n{total} tests in {len(names)} collections; summary: {summary_path}")


# --- data -----------------------------------------------------------------------------


@dataclass
class Collection:
    """The roads of some collections, with what training needs to know about each."""

    executions: list[TestExecution]
    names: NDArray[np.str_]  # the collection of each road
    #: Index of the car's first OOB sample, or -1 if it never leaves the lane.
    firsts: NDArray[np.int64]
    #: The official answer: road index of the first OOB, or -1.
    labels: NDArray[np.int64]
    #: The car starts outside the lane (the road-start check answers these roads).
    at_start: NDArray[np.bool_]

    def subset(self, keep: NDArray[np.bool_]) -> Collection:
        return Collection(
            [e for e, k in zip(self.executions, keep, strict=True) if k],
            self.names[keep],
            self.firsts[keep],
            self.labels[keep],
            self.at_start[keep],
        )

    def __len__(self) -> int:
        return len(self.executions)


def label_collection(name: str, oob_threshold: float) -> Collection:
    """Load a fetched collection and its labels (computed once, then read from a file)."""
    executions = load_cache(default_cache_path(name))
    path = RESULTS / f"path4_labels_{name}_oob{oob_threshold:g}.npz"
    if path.exists():
        saved = np.load(path)
        firsts, labels, at_start = saved["firsts"], saved["labels"], saved["at_start"]
    else:
        firsts, labels, at_start = [], [], []
        for e in executions:
            k = first_oob_position(e.road.points, e.trajectory.points, oob_threshold)
            firsts.append(-1 if k is None else k)
            labels.append(
                NO_OOB
                if k is None
                else nearest_road_point_index(e.road.points, e.trajectory.points[k])
            )
            start = start_outside_lane(e.road.points, oob_threshold=oob_threshold)
            at_start.append(start is not None)
        np.savez(path, firsts=firsts, labels=labels, at_start=at_start)
    return Collection(
        executions,
        np.full(len(executions), name),
        np.asarray(firsts, dtype=np.int64),
        np.asarray(labels, dtype=np.int64),
        np.asarray(at_start, dtype=bool),
    )


def load_extra(names: Sequence[str], oob_threshold: float) -> Collection:
    parts = [label_collection(n, oob_threshold) for n in names]
    return Collection(
        [e for p in parts for e in p.executions],
        np.concatenate([p.names for p in parts]),
        np.concatenate([p.firsts for p in parts]),
        np.concatenate([p.labels for p in parts]),
        np.concatenate([p.at_start for p in parts]),
    )


def same_as_own(own: Sequence[TestExecution], extra: Collection) -> NDArray[np.float64]:
    """For every extra road, its curvature distance to the closest ``campaign_11_frenetic`` road.

    The distance is the largest curvature difference along the road (1/m). It is
    ``0`` for a road identical to one of ours, also when moved or turned, and
    ``inf`` for a road with another number of points.
    """
    lengths = Counter(len(e.road) for e in own)
    n = lengths.most_common(1)[0][0]
    ours = np.array([find_curves(e.road.points)[0] for e in own if len(e.road) == n], np.float32)
    distance = np.full(len(extra), np.inf)
    for i, e in enumerate(extra.executions):
        if len(e.road) == n:
            kappa = find_curves(e.road.points)[0].astype(np.float32)
            distance[i] = float(np.min(np.max(np.abs(ours - kappa), axis=1)))
    return distance


def part_overlap(names: Sequence[str], oob_threshold: float) -> None:
    own, _ = load_executions()
    own_roads = {np.asarray(e.road.points, np.float32).tobytes() for e in own}
    extra = load_extra(names, oob_threshold)
    distance = same_as_own(own, extra)
    distances = {name: distance[extra.names == name] for name in names}
    np.savez(RESULTS / "path4_shape_distance.npz", **distances)
    identical = np.array(
        [np.asarray(e.road.points, np.float32).tobytes() in own_roads for e in extra.executions]
    )
    print(f"{len(extra)} extra roads; closest campaign_11_frenetic road, curvature distance:")
    print(
        f"   {'collection':24s}{'roads':>7s}{'identical':>11s}{'< 0.005':>9s}{'< 0.01':>8s}"
        f"{'< 0.02':>8s}{'median':>8s}{'other length':>14s}"
    )
    for name in names:
        mine = extra.names == name
        d = distance[mine]
        finite = d[np.isfinite(d)]
        median = np.median(finite) if len(finite) else float("nan")
        print(
            f"   {name:24s}{mine.sum():>7d}{identical[mine].sum():>11d}{(d < 0.005).sum():>9d}"
            f"{(d < 0.01).sum():>8d}{(d < 0.02).sum():>8d}{median:>8.3f}"
            f"{(~np.isfinite(d)).sum():>14d}"
        )
    failing = extra.labels != NO_OOB
    print(
        f"\nall: {identical.sum()} identical, {(distance < SAME_SHAPE).sum()} with the same shape "
        f"(< {SAME_SHAPE} 1/m); {failing.mean():.1%} fail at OOB threshold {oob_threshold:g}, "
        f"{extra.at_start.sum()} start outside the lane"
    )


def median_step(executions: Sequence[TestExecution]) -> float:
    """The median over tests of the car's mean distance between two trajectory samples (m)."""
    steps = [
        float(np.linalg.norm(np.diff(e.trajectory.points, axis=0), axis=1).mean())
        for e in executions
        if len(e.trajectory) >= 2
    ]
    return float(np.median(steps))


def sampled_like_ours(own: Sequence[TestExecution], extra: Collection) -> NDArray[np.bool_]:
    """For every extra road: does its collection record the car as often as ours?"""
    ours = median_step(own)
    like = {}
    for name in np.unique(extra.names):
        mine = [e for e, n in zip(extra.executions, extra.names, strict=True) if n == name]
        like[str(name)] = 1 / SAME_RATE < median_step(mine) / ours < SAME_RATE
    return np.array([like[str(n)] for n in extra.names])


# --- the strategy, trained on extra roads ---------------------------------------------


def fold_speed_model(
    training: Sequence[TestExecution],
    firsts: Sequence[int | None],
    extra: Collection | None = None,
    pool: NDArray[np.int64] | None = None,
    speed_roads: int = 2000,
    seed: int = 0,
    make: Callable[[], SpeedModel] = SpeedModel,
) -> SpeedModel:
    """Fit the speed model on our training roads and ``speed_roads`` random roads of ``pool``.

    Without ``extra`` it is the speed model ``speed_hazard`` fits; ``make``
    gives another kind of speed model.

    Args:
        training: Our training roads; ``firsts`` gives the first OOB sample of each.
        extra: The extra roads.
        pool: Which extra roads the speed model may learn from (those sampled like ours).
        speed_roads: How many of them it learns from, at most.
        seed: Seed of the random choice.
    """
    roads = [
        (e, k)
        for e, k in zip(training, firsts, strict=True)
        if len(e.road) >= 2 * CURVATURE_WINDOW + 1
    ]
    if extra is not None and pool is not None:
        rng = np.random.default_rng(seed)
        for i in rng.choice(pool, size=min(speed_roads, len(pool)), replace=False):
            k = int(extra.firsts[i])
            roads.append((extra.executions[i], None if k < 0 else k))
    speed = make()
    speed.fit(
        [find_curves(e.road.points)[0] for e, _ in roads],
        [cumulative_length(e.road.points) for e, _ in roads],
        [speed_samples(e.road.points, e.trajectory.points, k) for e, k in roads],
    )
    return speed


@dataclass
class ExtraRows:
    """The hazard model's training rows from the extra roads, for one speed model.

    Every exit row, and a random share ``keep`` of the in-lane rows, each
    weighted ``1 / keep``. Roads where the car starts outside the lane are left
    out, as ``fit_hazard`` leaves ours out.
    """

    x: NDArray[np.float64]  # the inputs, not standardized: one row per kept road point
    y: NDArray[np.float64]  # 1 at the exit point, else 0
    w: NDArray[np.float64]  # the row's weight
    road: NDArray[np.int64]  # the extra road the row comes from
    point: NDArray[np.int64]  # and its road point

    @classmethod
    def build(cls, model: SpeedHazard, extra: Collection, keep: float, seed: int) -> ExtraRows:
        """Draw the rows, the same ones for every fold of a seed; ``model`` gives the inputs."""
        rng = np.random.default_rng([seed, 1])
        xs, ys, ws, roads, points = [], [], [], [], []
        for i, (e, label, at_start) in enumerate(
            zip(extra.executions, extra.labels, extra.at_start, strict=True)
        ):
            if at_start or len(e.road) < 2 * CURVATURE_WINDOW + 1:
                continue
            features = model.point_features(e.road.points)
            in_lane = len(features) if label == NO_OOB else int(label)
            chosen = np.flatnonzero(rng.random(in_lane) < keep)
            y, w = np.zeros(len(chosen)), np.full(len(chosen), 1.0 / keep)
            if label != NO_OOB:
                chosen = np.append(chosen, int(label))
                y, w = np.append(y, 1.0), np.append(w, 1.0)
            xs.append(features[chosen])
            ys.append(y)
            ws.append(w)
            roads.append(np.full(len(chosen), i))
            points.append(chosen)
        return cls(
            np.vstack(xs),
            np.concatenate(ys),
            np.concatenate(ws),
            np.concatenate(roads),
            np.concatenate(points),
        )


@dataclass
class TrainingRows:
    """The rows of one hazard fit: our roads' rows, then the chosen extra rows."""

    own_x: NDArray[np.float64]
    own_y: NDArray[np.float64]
    extra: ExtraRows | None = None
    chosen: NDArray[np.int64] = field(default_factory=lambda: np.zeros(0, dtype=np.int64))
    #: The intercept column of each extra road (``offsets``), or None for one intercept.
    columns: NDArray[np.int64] | None = None

    @property
    def offsets(self) -> int:
        return 0 if self.columns is None else int(self.columns.max()) + 1

    def extra_blocks(self) -> Iterator[NDArray[np.int64]]:
        for start in range(0, len(self.chosen), BLOCK_ROWS):
            yield self.chosen[start : start + BLOCK_ROWS]

    def moments(self) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
        """The weighted mean and standard deviation of every input."""
        if self.extra is None or not len(self.chosen):  # exactly fit_hazard's arithmetic
            std = self.own_x.std(axis=0)
            return self.own_x.mean(axis=0), np.where(std > 1e-9, std, 1.0)
        extra = self.extra
        total = len(self.own_x) + float(extra.w[self.chosen].sum())
        mean = self.own_x.sum(axis=0)
        for rows in self.extra_blocks():
            mean = mean + extra.w[rows] @ extra.x[rows]
        mean = mean / total
        square = ((self.own_x - mean) ** 2).sum(axis=0)
        for rows in self.extra_blocks():
            square = square + extra.w[rows] @ (extra.x[rows] - mean) ** 2
        std = np.sqrt(square / total)
        return mean, np.where(std > 1e-9, std, 1.0)

    def design(
        self,
        x: NDArray[np.float64],
        mean: NDArray[np.float64],
        std: NDArray[np.float64],
        roads: NDArray[np.int64] | None = None,
    ) -> NDArray[np.float64]:
        width = x.shape[1]
        block = np.zeros((len(x), 1 + width + self.offsets))
        block[:, 0] = 1.0
        block[:, 1 : 1 + width] = (x - mean) / std
        if roads is not None and self.columns is not None:
            block[np.arange(len(x)), 1 + width + self.columns[roads]] = 1.0
        return block

    def blocks(
        self, mean: NDArray[np.float64], std: NDArray[np.float64]
    ) -> Iterator[tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]]:
        """The design matrix, targets and weights, a block of rows at a time."""
        yield self.design(self.own_x, mean, std), self.own_y, np.ones(len(self.own_y))
        extra = self.extra
        if extra is None:
            return
        for rows in self.extra_blocks():
            design = self.design(extra.x[rows], mean, std, extra.road[rows])
            yield design, extra.y[rows], extra.w[rows]


def fit_weighted_logistic(
    rows: TrainingRows,
    mean: NDArray[np.float64],
    std: NDArray[np.float64],
    l2: float = L2_PENALTY,
    iterations: int = 50,
) -> NDArray[np.float64]:
    """``fit_logistic`` with row weights, a block of rows at a time.

    With our rows only it computes exactly the numbers of ``fit_logistic``.
    """
    width = 1 + rows.own_x.shape[1] + rows.offsets
    weights = np.zeros(width)
    penalty = np.full(width, l2)
    penalty[0] = 0.0
    for _ in range(iterations):
        gradient = penalty * weights
        hessian = np.diag(penalty + 1e-9)
        for design, y, w in rows.blocks(mean, std):
            p = _sigmoid(design @ weights)
            gradient = design.T @ (w * (p - y)) + gradient
            hessian = (design * (w * p * (1 - p))[:, None]).T @ design + hessian
        step = np.linalg.solve(hessian, gradient)
        weights -= step
        if np.max(np.abs(step)) < 1e-6:
            break
    return weights


class MoreData(SpeedHazard):
    """speed_hazard with a given speed model and rows of extra roads (see the module docstring).

    Args:
        settings: As for every strategy.
        speed: A fitted speed model; without one, :meth:`fit` fits ``speed_hazard``'s.
        extra: The extra roads' rows, drawn with ``speed``.
        use: Which extra roads' rows the hazard model learns from (default: all).
        columns: The intercept column of each used extra road, to give each
            collection its own intercept; ``None`` for one intercept.
    """

    def __init__(
        self,
        settings: Settings | None = None,
        speed: SpeedModel | None = None,
        extra: ExtraRows | None = None,
        use: NDArray[np.bool_] | None = None,
        columns: NDArray[np.int64] | None = None,
    ) -> None:
        super().__init__(settings)
        self.given_speed, self.extra, self.use, self.columns = speed, extra, use, columns

    def fit(self, executions: Sequence[TestExecution]) -> None:
        threshold = self.settings.oob_threshold
        firsts = [
            first_oob_position(e.road.points, e.trajectory.points, threshold) for e in executions
        ]
        labels = [
            NO_OOB if k is None else nearest_road_point_index(e.road.points, e.trajectory.points[k])
            for e, k in zip(executions, firsts, strict=True)
        ]
        self.fit_known(executions, firsts, labels)

    def fit_known(
        self,
        executions: Sequence[TestExecution],
        firsts: Sequence[int | None],
        labels: Sequence[int],
    ) -> None:
        """:meth:`fit`, given each road's first OOB sample and official answer."""
        self.use_builtin_model()
        usable = [len(e.road) >= 2 * CURVATURE_WINDOW + 1 for e in executions]
        executions = [e for e, u in zip(executions, usable, strict=True) if u]
        firsts = [k for k, u in zip(firsts, usable, strict=True) if u]
        labels = [label for label, u in zip(labels, usable, strict=True) if u]
        if self.given_speed is None:
            self.speed = fold_speed_model(executions, firsts)
        else:
            self.speed = self.given_speed
        self.fit_lean_hazard(executions, labels)

    def fit_lean_hazard(self, executions: Sequence[TestExecution], labels: Sequence[int]) -> None:
        """``fit_hazard`` with the extra roads' rows; the threshold sees our roads only."""
        kept = [self.start_answer(e.road.points) is None for e in executions]
        executions = [e for e, k in zip(executions, kept, strict=True) if k]
        labels = [label for label, k in zip(labels, kept, strict=True) if k]
        own_features = [self.point_features(e.road.points) for e in executions]
        rows = TrainingRows(*hazard_rows(own_features, labels))
        if self.extra is not None:
            use = self.use if self.use is not None else np.ones(self.extra.road.max() + 1, bool)
            rows.extra, rows.columns = self.extra, self.columns
            rows.chosen = np.flatnonzero(use[self.extra.road])
        self.mean, self.std = rows.moments()
        self.weights = fit_weighted_logistic(rows, self.mean, self.std)[: 1 + len(self.mean)]
        failing = np.array(labels) != NO_OOB
        self.decision_threshold = self.choose_threshold(self.p_fail(own_features), failing)

    def p_fail(self, features: Sequence[NDArray[np.float64]]) -> NDArray[np.float64]:
        """P(fail) of the roads with these inputs."""
        return np.array(
            [
                1.0
                - first_oob_distribution(
                    _sigmoid(self.weights[0] + ((f - self.mean) / self.std) @ self.weights[1:])
                )[1]
                for f in features
            ]
        )


def hazard_rows(
    features: Sequence[NDArray[np.float64]], labels: Sequence[int]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """``fit_hazard``'s rows: each point the car reached in lane is a 0, the exit point a 1."""
    xs, ys = [], []
    for f, label in zip(features, labels, strict=True):
        last = len(f) - 1 if label == NO_OOB else label
        xs.append(f[: last + 1])
        target = np.zeros(last + 1)
        if label != NO_OOB:
            target[label] = 1.0
        ys.append(target)
    return np.vstack(xs), np.concatenate(ys)


# --- cv -------------------------------------------------------------------------------

#: The default variants of ``--part cv``.
CV_VARIANTS = ("base", "speed", "+same/4", "+same", "+same offsets", "+all", "+all offsets")

#: How a variant makes its model: from the settings, the fold's shared speed
#: model and the fold's extra rows.
Maker = Callable[[Settings, SpeedModel | None, ExtraRows | None], CurveDanger]
#: What the variants of one fold share: from the seed, the training roads and
#: their first OOB samples, the speed model and the extra rows.
Shared = Callable[
    [int, list[TestExecution], list[int | None]], tuple[SpeedModel | None, ExtraRows | None]
]


def variants(extra: Collection, same: NDArray[np.bool_]) -> dict[str, Maker]:
    """Every variant of ``--part cv``."""
    quarter = np.random.default_rng(0).random(len(extra)) < 0.25
    everything = np.ones(len(extra), dtype=bool)

    def columns(use: NDArray[np.bool_]) -> NDArray[np.int64]:
        """One intercept column per collection of the used roads."""
        result = np.full(len(extra), -1, dtype=np.int64)
        result[use] = np.unique(extra.names[use], return_inverse=True)[1]
        return result

    def more(use: NDArray[np.bool_], offsets: bool = False) -> Maker:
        chosen = columns(use) if offsets else None
        return lambda settings, speed, rows: MoreData(settings, speed, rows, use, chosen)

    return {
        "base": lambda settings, speed, rows: SpeedHazard(settings),
        "lean": lambda settings, speed, rows: MoreData(settings),
        "speed": lambda settings, speed, rows: MoreData(settings, speed),
        "+same/4": more(same & quarter),
        "+same": more(same),
        "+same offsets": more(same, offsets=True),
        "+all": more(everything),
        "+all offsets": more(everything, offsets=True),
    }


@dataclass
class Data:
    """Our tests with their answers, and the extra roads."""

    executions: list[TestExecution]
    source: str
    observed: NDArray[np.int64]  # the official answer of each of our tests
    firsts: list[int | None]  # the car's first OOB sample of each of our tests
    extra: Collection
    same: NDArray[np.bool_]  # the extra roads sampled like ours
    left_out: int  # extra roads left out: shaped like one of ours

    @classmethod
    def load(cls, names: Sequence[str], oob_threshold: float) -> Data:
        executions, source = load_executions()
        observed = np.array(observed_oob_indices(executions, oob_threshold))
        firsts = [
            first_oob_position(e.road.points, e.trajectory.points, oob_threshold)
            for e in executions
        ]
        distance_path = RESULTS / "path4_shape_distance.npz"
        if not distance_path.exists():
            raise click.ClickException(f"{distance_path} is missing: run --part overlap first")
        extra = load_extra(names, oob_threshold)
        saved = np.load(distance_path)
        missing = [name for name in names if name not in saved]
        if missing:
            raise click.ClickException(f"{distance_path} lacks {missing}: rerun --part overlap")
        distance = np.concatenate([saved[name] for name in names])
        if len(distance) != len(extra):
            raise click.ClickException(f"{distance_path} is out of date: rerun --part overlap")
        fresh = distance >= SAME_SHAPE  # never a road shaped like one of ours
        extra = extra.subset(fresh)
        same = sampled_like_ours(executions, extra)
        return cls(executions, source, observed, firsts, extra, same, int((~fresh).sum()))

    def describe(self, oob_threshold: float) -> str:
        failing = int((self.observed != NO_OOB).sum())
        like = np.unique(self.extra.names[self.same])
        return (
            f"{self.source}: {len(self.executions)} tests, {failing} failing at "
            f"{oob_threshold:g}; {len(self.extra)} extra roads, {self.left_out} left out (same "
            f"shape), {self.same.sum()} of them sampled like ours in {len(like)} collections: "
            f"{', '.join(like)}"
        )


def no_shared(
    seed: int, training: list[TestExecution], firsts: list[int | None]
) -> tuple[SpeedModel | None, ExtraRows | None]:
    return None, None


def cross_validate(
    data: Data,
    makers: dict[str, Maker],
    chosen: Sequence[str],
    seeds: Sequence[int],
    oob_threshold: float,
    shared: Shared = no_shared,
) -> tuple[list[dict[str, Any]], dict[str, NDArray[Any]]]:
    """5 folds per seed; per fold, every variant sees the same shared speed model and rows."""
    unknown = [v for v in chosen if v not in makers]
    if unknown:
        raise click.ClickException(f"unknown variants {unknown}; known: {list(makers)}")
    executions, observed, n = data.executions, data.observed, len(data.executions)
    failing = observed != NO_OOB
    at_start = failing & (observed < START_LABELS)
    rows, saved = [], {}
    for seed in seeds:
        settings = Settings(seed=seed, oob_threshold=oob_threshold)
        p_fail = {v: np.zeros(n) for v in chosen}
        answers = {v: np.full(n, NO_OOB) for v in chosen}
        seconds = dict.fromkeys(chosen, 0.0)
        for fold, (train, test) in enumerate(make_splits(n, "kfold", 5, 0.2, seed)):
            start = time.perf_counter()
            training = [executions[i] for i in train]
            firsts = [data.firsts[i] for i in train]
            labels = [int(observed[i]) for i in train]
            speed, extra_rows = shared(seed, training, firsts)
            shared_seconds = time.perf_counter() - start
            for v in chosen:
                began = time.perf_counter()
                model = makers[v](settings, speed, extra_rows)
                if isinstance(model, MoreData):
                    model.fit_known(training, firsts, labels)
                else:
                    model.fit(training)
                for i in test:
                    road = executions[i].road
                    answers[v][i] = model.predict(road)
                    ruled = model.start_answer(road.points) is not None
                    p_fail[v][i] = 1.0 if ruled else p_fail_and_median(model, executions[i])[0]
                seconds[v] += time.perf_counter() - began
            note = "" if extra_rows is None else f", {len(extra_rows.y)} extra rows"
            print(
                f"   seed {seed}, fold {fold + 1}/5: {time.perf_counter() - start:.0f} s "
                f"({shared_seconds:.0f} s for the shared speed model and rows{note})",
                flush=True,
            )
        for v in chosen:
            saved[f"{v}/{seed}/p_fail"], saved[f"{v}/{seed}/answers"] = p_fail[v], answers[v]
            rows.append(
                {
                    "variant": v,
                    "seed": seed,
                    **scores(answers[v], observed),
                    "auc": auc(p_fail[v], failing),
                    "start_found": int(np.sum(at_start & (answers[v] != NO_OOB))),
                    "false_alarms": int(np.sum(~failing & (answers[v] != NO_OOB))),
                    "seconds": seconds[v],
                }
            )
        print(
            f"   seed {seed}: right "
            + ", ".join(f"{r['variant']} {r['right']:.4f}" for r in rows if r["seed"] == seed)
            + "; AUC "
            + ", ".join(f"{r['variant']} {r['auc']:.4f}" for r in rows if r["seed"] == seed),
            flush=True,
        )
    return rows, saved


def save_results(
    stem: str,
    oob_threshold: float,
    rows: list[dict[str, Any]],
    saved: dict[str, NDArray[Any]],
    observed: NDArray[np.int64],
    chosen: Sequence[str],
) -> None:
    stem += "" if oob_threshold == 0.5 else f"_oob{oob_threshold:g}"
    with (RESULTS / f"{stem}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    np.savez(RESULTS / f"{stem}.npz", observed=observed, **saved)
    print_summary(rows, chosen)
    print(f"\nper-seed results: {RESULTS / f'{stem}.csv'}")


def part_cv(
    names: Sequence[str],
    seeds: Sequence[int],
    chosen: Sequence[str],
    oob_threshold: float,
    keep: float,
    speed_roads: int,
) -> None:
    data = Data.load(names, oob_threshold)
    print(data.describe(oob_threshold))
    needs_rows = any(v.startswith("+") for v in chosen)
    needs_speed = needs_rows or "speed" in chosen
    pool = np.flatnonzero(data.same)

    def shared(
        seed: int, training: list[TestExecution], firsts: list[int | None]
    ) -> tuple[SpeedModel | None, ExtraRows | None]:
        speed, extra_rows = None, None
        if needs_speed:
            speed = fold_speed_model(training, firsts, data.extra, pool, speed_roads, seed)
        if needs_rows:
            probe = SpeedHazard(Settings(seed=seed))
            probe.speed = speed
            extra_rows = ExtraRows.build(probe, data.extra, keep, seed)
        return speed, extra_rows

    makers = variants(data.extra, data.same)
    rows, saved = cross_validate(data, makers, chosen, seeds, oob_threshold, shared)
    save_results("path4_more_data", oob_threshold, rows, saved, data.observed, chosen)


# --- boost: a more flexible hazard model ----------------------------------------------

#: ``--part boost`` variants: (model, training rows besides ours, threshold rule).
#:
#: * model: ``shipped`` (``speed_hazard`` as shipped), ``logistic``, ``boost``
#:   (gradient boosting), ``recal``: a boosting model trained on extra roads
#:   only, whose logit our training roads recalibrate (two numbers),
#:   ``ensemble``: the boosting models of ENSEMBLE, or ``mixed``: each of them
#:   with and without the road context inputs (needs ``--context``);
#: * rows: ``None`` (ours only); ``frenetic`` or ``all`` (ours and those extra
#:   roads'); ``frenetic only`` or ``all only`` (those extra roads' only: the
#:   model is then the same in every fold, as a model shipped in the image);
#: * threshold rule, on our training roads' P(fail): ``calibrated`` (as
#:   shipped), ``tuned`` (the most right decisions on them) or ``rate`` (as many
#:   failures predicted as they have).
BOOST_VARIANTS: dict[str, tuple[str, str | None, str]] = {
    "base": ("shipped", None, "calibrated"),
    "logistic": ("logistic", None, "calibrated"),
    "logistic +all": ("logistic", "all", "calibrated"),
    "logistic +all tuned": ("logistic", "all", "tuned"),
    "boost": ("boost", None, "calibrated"),
    "boost +frenetic": ("boost", "frenetic", "calibrated"),
    "boost +frenetic tuned": ("boost", "frenetic", "tuned"),
    "boost +frenetic rate": ("boost", "frenetic", "rate"),
    "boost +all": ("boost", "all", "calibrated"),
    "boost +all tuned": ("boost", "all", "tuned"),
    "boost extras": ("boost", "all only", "calibrated"),
    "boost extras tuned": ("boost", "all only", "tuned"),
    "boost extras rate": ("boost", "all only", "rate"),
    "boost frenetic": ("boost", "frenetic only", "calibrated"),
    "boost frenetic tuned": ("boost", "frenetic only", "tuned"),
    "boost frenetic rate": ("boost", "frenetic only", "rate"),
    "recal frenetic": ("recal", "frenetic only", "calibrated"),
    "recal frenetic tuned": ("recal", "frenetic only", "tuned"),
    "ensemble frenetic": ("ensemble", "frenetic only", "calibrated"),
    "ensemble frenetic tuned": ("ensemble", "frenetic only", "tuned"),
    "ensemble frenetic rate": ("ensemble", "frenetic only", "rate"),
    "mixed frenetic": ("mixed", "frenetic only", "calibrated"),
    "mixed frenetic tuned": ("mixed", "frenetic only", "tuned"),
    "mixed frenetic rate": ("mixed", "frenetic only", "rate"),
}
#: The members of the ``ensemble`` model: changes to BOOST_SETTINGS (see
#: ``--boost``). Their per-point hazards are averaged in logit. The ``mixed``
#: model has twice as many members: each of these with and without the road
#: context inputs.
ENSEMBLE = (
    "",
    "max_leaf_nodes=63,min_samples_leaf=100",
    "max_iter=500,learning_rate=0.05",
    "max_leaf_nodes=63,min_samples_leaf=100,max_iter=400,learning_rate=0.05",
)
#: The default ``--part boost`` variants.
BOOST_DEFAULT = (
    "base",
    "logistic",
    "boost",
    "boost +frenetic",
    "boost +frenetic tuned",
    "boost +all",
    "boost extras",
    "boost frenetic",
    "boost frenetic tuned",
    "boost frenetic rate",
    "recal frenetic",
    "recal frenetic tuned",
)
#: Gradient boosting's settings (scikit-learn's HistGradientBoostingClassifier).
BOOST_SETTINGS: dict[str, Any] = {
    "max_iter": 200,
    "learning_rate": 0.1,
    "max_leaf_nodes": 31,
    "min_samples_leaf": 200,
    "l2_regularization": 1.0,
    "early_stopping": False,
}


class ContextProbe(SpeedHazard):
    """speed_hazard's inputs plus the speed model's road description (``--context``).

    :func:`~sdc_minimizer.speed_model.road_context`: 18 more columns, the
    curvature around the point, from 25 points behind to 50 ahead.
    """

    def point_features(self, points: NDArray[np.float64]) -> NDArray[np.float64]:
        inputs = super().point_features(points)
        if not self.speed.is_fitted or len(points) < 2 * CURVATURE_WINDOW + 1:
            return inputs
        kappa = find_curves(points)[0]
        return np.hstack([inputs, road_context(kappa, cumulative_length(points))])


def threshold_by(rule: str, p_fail: NDArray[np.float64], failing: NDArray[np.bool_]) -> float:
    """The P(fail) from which a road is predicted to fail, chosen on the training roads."""
    if rule == "calibrated":
        return calibrated_threshold(p_fail, failing)
    if rule == "tuned":
        return _best_threshold(p_fail, failing)
    return float(np.quantile(p_fail, 1.0 - failing.mean()))


def boost_settings(overrides: str) -> dict[str, Any]:
    """BOOST_SETTINGS with ``key=value,...`` overrides (numbers or true/false)."""
    settings = dict(BOOST_SETTINGS)
    for item in filter(None, overrides.split(",")):
        key, _, value = item.partition("=")
        if key not in settings:
            raise click.ClickException(f"unknown boosting setting {key!r}")
        if value.lower() in ("true", "false"):
            settings[key] = value.lower() == "true"
        else:
            number = float(value)
            settings[key] = int(number) if number.is_integer() else number
    return settings


def part_boost(
    names: Sequence[str],
    seeds: Sequence[int],
    chosen: Sequence[str],
    oob_threshold: float,
    keep: float,
    speed_roads: int,
    overrides: str = "",
    context: bool = False,
    speed_model: str = "splines",
    suffix: str = "",
) -> None:
    """Gradient boosting as the hazard model, with one fixed speed model (needs scikit-learn)."""
    from sklearn.ensemble import HistGradientBoostingClassifier

    unknown = [v for v in chosen if v not in BOOST_VARIANTS]
    if unknown:
        raise click.ClickException(f"unknown variants {unknown}; known: {list(BOOST_VARIANTS)}")
    if not context and any(BOOST_VARIANTS[v][0] == "mixed" for v in chosen):
        raise click.ClickException("the mixed variants need --context")
    booster_settings = boost_settings(overrides)
    data = Data.load(names, oob_threshold)
    print(data.describe(oob_threshold))
    print(
        f"   boosting: {booster_settings}; road context inputs: {context}; "
        f"speed model: {speed_model}"
    )
    executions, observed, n = data.executions, data.observed, len(data.executions)
    failing = observed != NO_OOB
    at_start = failing & (observed < START_LABELS)

    # Every road's inputs with one speed model, fitted on extra roads only: once for all folds.
    start = time.perf_counter()
    pool = np.flatnonzero(data.same)
    make = SpeedModel
    if speed_model == "hgb":
        from path7_physics_speed import GradientBoosting

        make = GradientBoosting
    speed = fold_speed_model([], [], data.extra, pool, speed_roads, 0, make)
    probe = (ContextProbe if context else SpeedHazard)(
        Settings(seed=0, oob_threshold=oob_threshold)
    )
    probe.speed = speed
    features = [probe.point_features(e.road.points) for e in executions]
    ruled = [probe.start_answer(e.road.points) for e in executions]
    extra_rows = ExtraRows.build(probe, data.extra, keep, 0)
    frenetic = np.char.find(data.extra.names.astype(str), "frenetic") >= 0
    subsets = {
        "all": np.arange(len(extra_rows.y)),
        "frenetic": np.flatnonzero(frenetic[extra_rows.road]),
    }
    stacked = np.vstack(features)
    # The columns of speed_hazard's own inputs; with --context, the road context follows them.
    plain = SpeedHazard.point_features(probe, executions[0].road.points).shape[1]
    bounds = list(pairwise(np.cumsum([0] + [len(f) for f in features])))
    print(
        f"   inputs: one speed model from {min(speed_roads, len(pool))} extra roads sampled like "
        f"ours; {len(extra_rows.y)} extra rows ({len(subsets['frenetic'])} frenetic); "
        f"{time.perf_counter() - start:.0f} s",
        flush=True,
    )
    pretrained: dict[tuple[str, str | None], Any] = {}  # the same in every fold
    raws: dict[str | None, NDArray[np.float64]] = {}  # a pre-trained model's logits, our points

    def own_rows(train: NDArray[np.int64], inputs: Sequence[NDArray[np.float64]]) -> Any:
        kept = [i for i in train if ruled[i] is None]
        return hazard_rows([inputs[i] for i in kept], [int(observed[i]) for i in kept])

    def fit(kind: str, which: str | None, train: NDArray[np.int64], seed: int) -> Any:
        only = which is not None and which.endswith(" only")
        if only and (kind, which) in pretrained:
            return pretrained[kind, which]
        if kind in ("ensemble", "mixed"):
            rows = subsets[(which or "").removesuffix(" only")]
            x, y, w = extra_rows.x[rows], extra_rows.y[rows], extra_rows.w[rows]
            widths = (stacked.shape[1],) if kind == "ensemble" else (plain, stacked.shape[1])
            members = []  # (model, how many input columns it reads)
            for change in ENSEMBLE:
                for width in widths:
                    settings = {**booster_settings, **boost_settings(change)}
                    booster = HistGradientBoostingClassifier(**settings, random_state=seed)
                    members.append((booster.fit(x[:, :width], y, sample_weight=w), width))
            pretrained[kind, which] = members
            return members
        if kind == "recal":
            if which not in raws:
                raws[which] = fit("boost", which, train, seed).decision_function(stacked)
            by_road = [raws[which][a:b, None] for a, b in bounds]
            x, y = own_rows(train, by_road)
            return fit_logistic(np.column_stack([np.ones(len(x)), x[:, 0]]), y)
        x_own, y_own = np.zeros((0, stacked.shape[1])), np.zeros(0)
        if not only:
            x_own, y_own = own_rows(train, features)
        rows = subsets[which.removesuffix(" only")] if which else np.zeros(0, dtype=np.int64)
        if kind == "logistic":
            training = TrainingRows(x_own, y_own, extra_rows if len(rows) else None, rows)
            mean, std = training.moments()
            model: Any = (fit_weighted_logistic(training, mean, std), mean, std)
        else:
            x = np.vstack([x_own, extra_rows.x[rows]])
            y = np.concatenate([y_own, extra_rows.y[rows]])
            w = np.concatenate([np.ones(len(y_own)), extra_rows.w[rows]])
            booster = HistGradientBoostingClassifier(**booster_settings, random_state=seed)
            model = booster.fit(x, y, sample_weight=w)
        if only:
            pretrained[kind, which] = model
        return model

    def hazards(kind: str, which: str | None, model: Any) -> list[NDArray[np.float64]]:
        if kind == "boost":
            h = model.predict_proba(stacked)[:, 1]
        elif kind in ("ensemble", "mixed"):
            logits = [member.decision_function(stacked[:, :width]) for member, width in model]
            h = _sigmoid(np.mean(logits, axis=0))
        elif kind == "recal":
            h = _sigmoid(model[0] + model[1] * raws[which])
        else:
            weights, mean, std = model
            h = _sigmoid(weights[0] + ((stacked - mean) / std) @ weights[1:])
        return [h[a:b] for a, b in bounds]

    rows_out, saved = [], {}
    fixed: dict[tuple[str, str | None], Any] = {}  # pre-trained models' distributions
    for seed in seeds:
        settings = Settings(seed=seed, oob_threshold=oob_threshold)
        p_fail = {v: np.zeros(n) for v in chosen}
        answers = {v: np.full(n, NO_OOB) for v in chosen}
        seconds = dict.fromkeys(chosen, 0.0)
        for fold, (train, test) in enumerate(make_splits(n, "kfold", 5, 0.2, seed)):
            fold_start = time.perf_counter()
            fitted: dict[tuple[str, str | None], Any] = {}  # the variants share their models
            for v in chosen:
                began = time.perf_counter()
                kind, which, rule = BOOST_VARIANTS[v]
                if kind == "shipped":
                    model = SpeedHazard(settings)
                    model.fit([executions[i] for i in train])
                    for i in test:
                        road = executions[i].road
                        answers[v][i] = model.predict(road)
                        ruled_i = model.start_answer(road.points) is not None
                        p_fail[v][i] = (
                            1.0 if ruled_i else p_fail_and_median(model, executions[i])[0]
                        )
                    seconds[v] += time.perf_counter() - began
                    continue
                same_every_fold = (
                    kind in ("boost", "ensemble", "mixed")
                    and which is not None
                    and which.endswith(" only")
                )
                store = fixed if same_every_fold else fitted
                if (kind, which) not in store:
                    model = fit(kind, which, train, seed)
                    distributions = [first_oob_distribution(h) for h in hazards(kind, which, model)]
                    store[kind, which] = distributions
                distributions = store[kind, which]
                road_p_fail = np.array([1.0 - p_pass for _, p_pass in distributions])
                kept = np.array([i for i in train if ruled[i] is None])
                threshold = threshold_by(rule, road_p_fail[kept], failing[kept])
                for i in test:
                    if ruled[i] is not None:
                        answers[v][i], p_fail[v][i] = ruled[i], 1.0
                        continue
                    p_fail[v][i] = road_p_fail[i]
                    if road_p_fail[i] >= threshold:
                        answers[v][i] = median_index(distributions[i][0])
                seconds[v] += time.perf_counter() - began
            print(
                f"   seed {seed}, fold {fold + 1}/5: {time.perf_counter() - fold_start:.0f} s",
                flush=True,
            )
        for v in chosen:
            saved[f"{v}/{seed}/p_fail"], saved[f"{v}/{seed}/answers"] = p_fail[v], answers[v]
            rows_out.append(
                {
                    "variant": v,
                    "seed": seed,
                    **scores(answers[v], observed),
                    "auc": auc(p_fail[v], failing),
                    "start_found": int(np.sum(at_start & (answers[v] != NO_OOB))),
                    "false_alarms": int(np.sum(~failing & (answers[v] != NO_OOB))),
                    "seconds": seconds[v],
                }
            )
        mine = [r for r in rows_out if r["seed"] == seed]
        print(
            f"   seed {seed}: right "
            + ", ".join(f"{r['variant']} {r['right']:.4f}" for r in mine)
            + "; AUC "
            + ", ".join(f"{r['variant']} {r['auc']:.4f}" for r in mine),
            flush=True,
        )
    tag = "".join(f"_{item.replace('=', '')}" for item in filter(None, overrides.split(",")))
    tag += "_context" if context else ""
    tag += f"_speed{speed_model}{speed_roads}" if speed_model != "splines" else ""
    tag += f"_{suffix}" if suffix else ""
    save_results(f"path4_boost{tag}", oob_threshold, rows_out, saved, observed, chosen)


def part_transfer(names: Sequence[str], oob_threshold: float) -> None:
    """``speed_hazard`` fitted on one collection, scored on another."""
    own, source = load_executions()
    own_observed = np.array(observed_oob_indices(own, oob_threshold))
    settings = Settings(seed=0, oob_threshold=oob_threshold)
    ours = SpeedHazard(settings)
    ours.fit(own)

    def score(
        model: SpeedHazard, executions: Sequence[TestExecution], observed: NDArray[np.int64]
    ) -> tuple[float, float]:
        failing = observed != NO_OOB
        p_fail = np.array(
            [
                1.0
                if model.start_answer(e.road.points) is not None
                else p_fail_and_median(model, e)[0]
                for e in executions
            ]
        )
        answers = np.array([model.predict(e.road) for e in executions])
        return auc(p_fail, failing), float(np.mean((answers != NO_OOB) == failing))

    print(
        f"{source}: speed_hazard fitted on one collection, scored on another (AUC, right decisions)"
    )
    print(f"   {'collection':24s}{'roads':>6s}{'fail':>6s}{'it -> ours':>18s}{'ours -> it':>18s}")
    for name in names:
        theirs = label_collection(name, oob_threshold)
        model = SpeedHazard(settings)
        model.fit(theirs.executions)
        there = score(model, own, own_observed)
        back = score(ours, theirs.executions, theirs.labels)
        print(
            f"   {name:24s}{len(theirs):>6d}{np.mean(theirs.labels != NO_OOB):>6.0%}"
            f"{there[0]:>10.3f}{there[1]:>8.1%}{back[0]:>10.3f}{back[1]:>8.1%}",
            flush=True,
        )


def print_summary(rows: list[dict[str, Any]], names: Sequence[str]) -> None:
    metrics = ("right", "auc", "found", "median", "within5", "within10", "exact", "false_alarms")
    print("\nMean of the seeds (right, within5/10 and exact in %):")
    print("   " + f"{'variant':14s}" + "".join(f"{m:>13s}" for m in metrics))
    for name in names:
        mine = [r for r in rows if r["variant"] == name]
        line = f"   {name:14s}"
        for m in metrics:
            value = np.mean([r[m] for r in mine])
            scale = 100 if m in ("right", "within5", "within10", "exact") else 1
            line += f"{value:>13.4f}" if m == "auc" else f"{value * scale:>13.2f}"
        print(line)
    reference = names[0]
    print(f"\nPaired differences from {reference} (mean +- sd over seeds; seeds better):")
    base = {r["seed"]: r for r in rows if r["variant"] == reference}
    for name in names[1:]:
        parts = []
        for m, scale, lower_is_better in (
            ("right", 100, False),
            ("auc", 1, False),
            ("found", 1, False),
            ("within10", 100, False),
            ("false_alarms", 1, True),
        ):
            d = np.array(
                [(r[m] - base[r["seed"]][m]) * scale for r in rows if r["variant"] == name]
            )
            better = int(np.sum(d < 0)) if lower_is_better else int(np.sum(d > 0))
            parts.append(f"{m} {d.mean():+.3f} +-{d.std():.3f} ({better})")
        print(f"   {name:14s}" + "; ".join(parts))


# --- main -----------------------------------------------------------------------------


@click.command()
@click.option(
    "--part",
    required=True,
    type=click.Choice(["fetch", "overlap", "cv", "boost", "transfer"]),
)
@click.option("--collections", default=",".join(EXTRA), help="Extra collections, comma-separated.")
@click.option(
    "--variants",
    "chosen",
    default=None,
    help=f"--part cv: {','.join(CV_VARIANTS)} (default); --part boost: "
    f"{','.join(BOOST_DEFAULT)} (default), or others of BOOST_VARIANTS.",
)
@click.option("--seeds", default=",".join(map(str, SEEDS)), show_default=True)
@click.option("--oob-threshold", default=0.5, show_default=True, help="Share of the car outside.")
@click.option("--keep", default=0.1, show_default=True, help="Share of in-lane extra rows kept.")
@click.option(
    "--speed-roads", default=2000, show_default=True, help="Extra roads of the speed model."
)
@click.option(
    "--boost",
    "overrides",
    default="",
    help="--part boost: settings to change, e.g. max_iter=500,learning_rate=0.05.",
)
@click.option("--context", is_flag=True, help="--part boost: add the road context inputs.")
@click.option(
    "--speed-model",
    type=click.Choice(["splines", "hgb"]),
    default="splines",
    show_default=True,
    help="--part boost: the fixed speed model (hgb needs scikit-learn).",
)
@click.option("--suffix", default="", help="--part boost: added to the results' file name.")
def main(
    part: str,
    collections: str,
    chosen: str | None,
    seeds: str,
    oob_threshold: float,
    keep: float,
    speed_roads: int,
    overrides: str,
    context: bool,
    speed_model: str,
    suffix: str,
) -> None:
    """Run one part of the Path 4 experiment; see the module docstring."""
    names = [c for c in collections.split(",") if c]
    if part == "fetch":
        part_fetch(names)
    elif part == "overlap":
        part_overlap(names, oob_threshold)
    elif part == "transfer":
        part_transfer(names, oob_threshold)
    else:
        seed_list = [int(s) for s in seeds.split(",")]
        defaults = {"cv": CV_VARIANTS, "boost": BOOST_DEFAULT}
        variant_list = [v for v in (chosen or ",".join(defaults[part])).split(",") if v]
        if part == "boost":
            options = (oob_threshold, keep, speed_roads, overrides, context, speed_model, suffix)
            part_boost(names, seed_list, variant_list, *options)
        else:
            part_cv(names, seed_list, variant_list, oob_threshold, keep, speed_roads)


if __name__ == "__main__":
    main()
