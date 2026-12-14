"""Path 6 experiment: failures at the road start.

The question (docs/status-and-roadmap.md, Path 6): 10 of the 299 failures of
SensoDat ``campaign_11_frenetic`` (OOB threshold 0.5) are labelled at road
points 0-2. Can the tool get them right, and what does that cost elsewhere?

Two mechanisms, both in ``tool/src/sdc_minimizer/road_start.py``:

* the car starts outside the evaluator's lane polygon: a rule, no model;
* the car rolls back off the start of roads that pass just behind their
  start: input R of ``speed_hazard``'s hazard model, learned from ``Initialize``.

Variants, each with 5 seeds x 5 folds (the folds of ``make eval-local``),
compared in pairs on the same folds:

* ``base``: ``speed_hazard`` before Path 6 (no start rule, no input R);
* ``rule``: plus the start rule;
* ``rule+near``: plus an input that flags roads coming back within 10 m of
  their start (points 0-10 against points 40 and later), the definition of
  ``next_steps_probes.py``, fixed before this experiment;
* ``rule+behind``: plus input R as shipped (a later part of the road passes
  within 5 m of the point 5 m behind the start). We defined it after looking at
  the 22 roads that come back near their start, so its numbers are optimistic;
* ``rule+chosen``: plus input R with both distances chosen inside each training
  fold, from 5 x 4 candidates, by how well they separate the training roads
  that fail at the start. This is the honest estimate for ``rule+behind``;
* ``curve_danger`` and ``curve_danger+rule``: the start rule is in
  ``curve_danger`` too.

Run from the repository root (needs the SensoDat cache, ``make sensodat-up``):

    uv run python experiments/path6_road_start.py                 # about 15 minutes
    uv run python experiments/path6_road_start.py --variants base,rule --seeds 42
    uv run python experiments/path6_road_start.py --oob-threshold 0.25 \
        --variants base,rule,rule+behind
"""

from __future__ import annotations

import csv
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import click
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from next_steps_probes import auc, p_fail_and_median, scores

from evaluation.dataset import load_executions
from evaluation.ground_truth import observed_oob_indices
from evaluation.run_local import make_splits
from sdc_minimizer.config import Settings
from sdc_minimizer.domain import Points, TestExecution
from sdc_minimizer.geometry import NO_OOB
from sdc_minimizer.road_start import distance_to_later_part, start_frame
from sdc_minimizer.strategies.curve_danger import CurveDanger
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

RESULTS = Path(__file__).resolve().parents[1] / "results" / "experiments"
SEEDS = (42, 43, 44, 45, 46)
#: A failure "at the start" is labelled at one of these road points.
START_LABELS = 3
#: rule+chosen: metres behind the first road point, and radii (metres), to choose from.
BEHIND_CANDIDATES = (0.0, 2.5, 5.0, 7.5, 10.0)
RADIUS_CANDIDATES = (2.5, 5.0, 7.5, 10.0)


def no_inputs(points: Points) -> np.ndarray:
    return np.zeros((len(points), 0))


def flag_at_start(points: Points, flag: bool) -> np.ndarray:
    column = np.zeros((len(points), 1))
    column[0, 0] = float(flag)
    return column


def comes_back_near(points: Points) -> bool:
    """next_steps_probes.py: does the road come back within 10 m of its start?"""
    if len(points) <= 40:
        return False
    gaps = np.linalg.norm(points[:11, None, :] - points[None, 40:, :], axis=2)
    return bool(gaps.min() < 10.0)


def behind_distance(points: Points, behind_m: float) -> float:
    frame = start_frame(points)
    if frame is None:
        return float("inf")
    origin, forward, _ = frame
    return distance_to_later_part(points, origin - behind_m * forward)


class Base(SpeedHazard):
    def start_answer(self, points):
        return None

    def start_inputs(self, points):
        return no_inputs(points)


class RuleOnly(SpeedHazard):
    def start_inputs(self, points):
        return no_inputs(points)


class RuleNear(SpeedHazard):
    def start_inputs(self, points):
        return flag_at_start(points, comes_back_near(points))


class RuleChosen(SpeedHazard):
    """Input R with its two distances chosen on the training roads."""

    #: Official label of every test, by test id (set once by ``main``).
    labels: dict[str, int] = {}  # noqa: RUF012 - filled once per run
    chosen: list[tuple[float, float] | None] = []  # noqa: RUF012 - every fold's choice

    def __init__(self, settings: Settings | None = None) -> None:
        super().__init__(settings)
        self.choice: tuple[float, float] | None = None

    def fit(self, executions: Sequence[TestExecution]) -> None:
        roads = [e.road for e in executions if self.start_answer(e.road.points) is None]
        at_start = np.array([0 <= self.labels[r.test_id] < START_LABELS for r in roads])
        distances = {
            d: np.array([behind_distance(r.points, d) for r in roads]) for d in BEHIND_CANDIDATES
        }
        best, best_ll = None, log_likelihood(np.zeros(len(roads), bool), at_start)
        for d in BEHIND_CANDIDATES:
            for c in RADIUS_CANDIDATES:
                ll = log_likelihood(distances[d] < c, at_start)
                if ll > best_ll + 1e-9:
                    best, best_ll = (d, c), ll
        self.choice = best
        self.chosen.append(best)
        super().fit(executions)

    def start_inputs(self, points):
        if self.choice is None:
            return no_inputs(points)
        d, c = self.choice
        return flag_at_start(points, behind_distance(points, d) < c)


def log_likelihood(flag: np.ndarray, at_start: np.ndarray) -> float:
    """Bernoulli log-likelihood of ``at_start`` with one rate for each side of ``flag``."""
    total = 0.0
    for side in (flag, ~flag):
        n, k = side.sum(), at_start[side].sum()
        for count in (k, n - k):
            if count > 0:
                total += count * np.log(count / n)
    return float(total)


class CurveDangerBase(CurveDanger):
    def start_answer(self, points):
        return None


VARIANTS: dict[str, Callable[[Settings], CurveDanger]] = {
    "base": Base,
    "rule": RuleOnly,
    "rule+near": RuleNear,
    "rule+behind": SpeedHazard,
    "rule+chosen": RuleChosen,
    "curve_danger": CurveDangerBase,
    "curve_danger+rule": CurveDanger,
}


def run_variant(
    executions: list[TestExecution],
    make: Callable[[Settings], CurveDanger],
    seed: int,
    oob_threshold: float,
) -> tuple[np.ndarray, np.ndarray]:
    """One seed of 5-fold CV: every test's P(fail) and answer (P(fail) = 1 for the rule)."""
    n = len(executions)
    p_fail, answers = np.zeros(n), np.full(n, NO_OOB)
    for train, test in make_splits(n, "kfold", 5, 0.2, seed):
        model = make(Settings(seed=seed, oob_threshold=oob_threshold))
        model.fit([executions[i] for i in train])
        for i in test:
            road = executions[i].road
            answers[i] = model.predict(road)
            ruled = model.start_answer(road.points) is not None
            p_fail[i] = 1.0 if ruled else p_fail_and_median(model, executions[i])[0]
    return p_fail, answers


@click.command()
@click.option("--variants", default=",".join(VARIANTS), show_default=True)
@click.option("--seeds", default=",".join(map(str, SEEDS)), show_default=True)
@click.option("--oob-threshold", default=0.5, show_default=True, help="Share of the car outside.")
def main(variants: str, seeds: str, oob_threshold: float) -> None:
    """Run the Path 6 experiment; see the module docstring."""
    names = [v for v in variants.split(",") if v]
    seed_list = [int(s) for s in seeds.split(",")]
    executions, source = load_executions()
    observed = np.array(observed_oob_indices(executions, oob_threshold))
    failing = observed != NO_OOB
    at_start = failing & (observed < START_LABELS)
    print(
        f"{source}: {len(executions)} tests, {failing.sum()} failing at {oob_threshold:g}, "
        f"{at_start.sum()} of them at the start"
    )
    RuleChosen.labels = {e.test_id: int(o) for e, o in zip(executions, observed, strict=True)}

    rows, saved = [], {}
    for name in names:
        start = time.perf_counter()
        for seed in seed_list:
            p_fail, answers = run_variant(executions, VARIANTS[name], seed, oob_threshold)
            saved[f"{name}/{seed}/p_fail"], saved[f"{name}/{seed}/answers"] = p_fail, answers
            s = scores(answers, observed)
            rows.append(
                {
                    "variant": name,
                    "seed": seed,
                    **s,
                    "auc": auc(p_fail, failing),
                    "start_found": int(np.sum(at_start & (answers != NO_OOB))),
                    "start_within2": int(
                        np.sum(at_start & (answers != NO_OOB) & (np.abs(answers - observed) <= 2))
                    ),
                    "false_alarms": int(np.sum(~failing & (answers != NO_OOB))),
                }
            )
        print(f"   {name}: {time.perf_counter() - start:.0f} s", flush=True)

    RESULTS.mkdir(parents=True, exist_ok=True)
    stem = "path6_road_start" + ("" if oob_threshold == 0.5 else f"_oob{oob_threshold:g}")
    out = RESULTS / f"{stem}.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    np.savez(RESULTS / f"{stem}.npz", observed=observed, **saved)

    metrics = ("right", "auc", "found", "median", "within5", "within10", "exact")
    extra = ("start_found", "start_within2", "false_alarms")
    print(f"\nMean of {len(seed_list)} seeds (right, within5/10 and exact in %):")
    print("   " + f"{'variant':20s}" + "".join(f"{m:>13s}" for m in metrics + extra))
    for name in names:
        mine = [r for r in rows if r["variant"] == name]
        line = f"   {name:20s}"
        for m in metrics + extra:
            value = np.mean([r[m] for r in mine])
            scale = 100 if m in ("right", "within5", "within10", "exact") else 1
            line += f"{value * scale:>13.2f}" if m != "auc" else f"{value:>13.4f}"
        print(line)

    for reference, others in (
        ("base", [n for n in names if n.startswith("rule")]),
        ("curve_danger", [n for n in names if n == "curve_danger+rule"]),
    ):
        if reference not in names or not others:
            continue
        print(f"\nPaired differences from {reference} (mean +- sd over seeds; seeds better):")
        base = {r["seed"]: r for r in rows if r["variant"] == reference}
        for name in others:
            mine = {r["seed"]: r for r in rows if r["variant"] == name}
            parts = []
            for m in ("right", "auc", "found", "within10", "median"):
                d = np.array([mine[s][m] - base[s][m] for s in seed_list])
                scale = 100 if m in ("right", "within10") else 1
                better = np.sum(d < 0) if m == "median" else np.sum(d > 0)
                parts.append(f"{m} {d.mean() * scale:+.3f} +-{d.std() * scale:.3f} ({better})")
            print(f"   {name:20s}" + "; ".join(parts))

    if RuleChosen.chosen:
        values, counts = np.unique([str(c) for c in RuleChosen.chosen], return_counts=True)
        print(
            "\nrule+chosen, (metres behind, radius) chosen per fold:",
            dict(zip(values, counts, strict=True)),
        )
    print(f"\nper-seed results: {out}")


if __name__ == "__main__":
    main()
