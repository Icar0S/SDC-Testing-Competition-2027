"""Path 5 experiment: a pass/fail threshold that does not depend on the training roads.

The question (docs/status-and-roadmap.md, Path 5): ``curve_danger`` predicts a
failure when P(fail) reaches a threshold tuned for the most right decisions on
the training roads, and ``speed_hazard`` did the same before Path 5. That
threshold moves from fold to fold (0.44 to 0.55 for ``speed_hazard``). Which
rule makes the most right decisions on unseen roads?

Threshold rules, compared on the same fitted models, so only the threshold
differs:

* ``tuned``: tuned on the fitted model's own P(fail) of the training roads
  (``curve_danger``, and ``speed_hazard`` before Path 5);
* ``fixed``: P(fail) >= 0.5, the threshold with the most right decisions when
  the probabilities are honest;
* ``oof``: tuned on out-of-fold P(fail) of the training roads, from 5 more fits
  of the model (5-fold cross-validation inside the training roads), so the
  threshold sees the probabilities of roads the model did not learn from;
* ``calibrated``: a logistic calibration of the training roads' outcomes on
  their P(fail) (one slope and one intercept on the log-odds); the threshold is
  the P(fail) where the calibrated probability reaches 0.5. It uses every
  training road, not only those near the threshold, so it moves less than
  ``tuned``, and unlike ``fixed`` it follows probabilities that are too low or
  too high. No extra fits (``speed_hazard`` as shipped);
* ``calibrated-oof``: the same calibration on the out-of-fold P(fail);
* ``oracle``: one threshold for all the test roads of a seed, chosen on those
  test roads. Not a rule (it looks at the answers); the most any threshold
  could give.

Parts:

* ``--part cv``: 5 seeds x 5 folds (the folds of ``make eval-local``), for
  ``speed_hazard`` and ``curve_danger``. The answers of ``speed_hazard`` with
  its shipped rule (``SHIPPED``) are checked against its ``predict``.
* ``--part in-sample``: fit on all tests and answer the same tests, the way the
  official evaluator runs the tool.

Run from the repository root (needs the SensoDat cache, ``make sensodat-up``):

    uv run python experiments/path5_threshold.py --part cv          # about 25 minutes
    uv run python experiments/path5_threshold.py --part cv --oob-threshold 0.25
    uv run python experiments/path5_threshold.py --part in-sample
"""

from __future__ import annotations

import csv
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import click
import numpy as np
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from next_steps_probes import auc, p_fail_and_median, scores

from evaluation.dataset import load_executions
from evaluation.ground_truth import observed_oob_indices
from evaluation.run_local import make_splits
from sdc_minimizer.config import Settings
from sdc_minimizer.domain import TestExecution
from sdc_minimizer.geometry import NO_OOB
from sdc_minimizer.strategies.curve_danger import (
    CurveDanger,
    _best_threshold,
    calibrated_threshold,
)
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

RESULTS = Path(__file__).resolve().parents[1] / "results" / "experiments"
SEEDS = (42, 43, 44, 45, 46)
RULES = ("tuned", "fixed", "oof", "calibrated", "calibrated-oof")
INNER_FOLDS = 5
#: The rule ``fixed``: the threshold with the most right decisions for honest probabilities.
FIXED_THRESHOLD = 0.5
#: The rule of speed_hazard as shipped; ``--part cv`` checks its answers against ``predict``.
SHIPPED = "calibrated"


class KeepsTrainingScores:
    """Mixin: remember the training roads' P(fail) and outcomes, whatever the rule."""

    train_p_fail: NDArray[np.float64] = np.zeros(0)
    train_failing: NDArray[np.bool_] = np.zeros(0, dtype=bool)

    def choose_threshold(self, p_fail: NDArray[np.float64], failing: NDArray[np.bool_]) -> float:
        self.train_p_fail, self.train_failing = p_fail, failing
        return super().choose_threshold(p_fail, failing)  # type: ignore[misc]


class SpeedHazardRecorded(KeepsTrainingScores, SpeedHazard):
    pass


class CurveDangerRecorded(KeepsTrainingScores, CurveDanger):
    pass


MODELS: dict[str, Callable[[Settings], CurveDanger]] = {
    "speed_hazard": SpeedHazardRecorded,
    "curve_danger": CurveDangerRecorded,
}


class Records:
    """Every test's start answer, P(fail) and median answer, and each rule's threshold."""

    def __init__(self, n: int) -> None:
        self.start = np.full(n, NO_OOB)
        self.ruled = np.zeros(n, dtype=bool)
        self.p_fail = np.zeros(n)
        self.median = np.full(n, NO_OOB)
        self.threshold = {rule: np.full(n, np.inf) for rule in RULES}

    def answers(self, threshold: NDArray[np.float64] | float) -> NDArray[np.int64]:
        model = np.where(self.p_fail >= threshold, self.median, NO_OOB)
        return np.where(self.ruled, self.start, model)


def oof_scores(
    executions: list[TestExecution],
    make: Callable[[Settings], CurveDanger],
    train: NDArray[np.int64],
    failing: NDArray[np.bool_],
    settings: Settings,
    seed: int,
) -> tuple[NDArray[np.float64], NDArray[np.bool_]]:
    """Out-of-fold P(fail) and outcome of the training roads the hazard model answers."""
    p_fail, kept = np.zeros(len(train)), np.zeros(len(train), dtype=bool)
    for inner_train, inner_test in make_splits(len(train), "kfold", INNER_FOLDS, 0.2, seed):
        model = make(settings)
        model.fit([executions[i] for i in train[inner_train]])
        for j in inner_test:
            execution = executions[train[j]]
            kept[j] = model.start_answer(execution.road.points) is None
            p_fail[j] = p_fail_and_median(model, execution)[0]
    return p_fail[kept], failing[train][kept]


def fill(
    records: Records,
    executions: list[TestExecution],
    make: Callable[[Settings], CurveDanger],
    train: NDArray[np.int64],
    test: NDArray[np.int64],
    failing: NDArray[np.bool_],
    settings: Settings,
    seed: int,
    check: bool,
) -> None:
    """Fit on ``train`` and record the answers of ``test``."""
    model = make(settings)
    model.fit([executions[i] for i in train])
    p_in, failing_in = model.train_p_fail, model.train_failing  # type: ignore[attr-defined]
    p_oof, failing_oof = oof_scores(executions, make, train, failing, settings, seed)
    thresholds = {
        "tuned": _best_threshold(p_in, failing_in),
        "fixed": FIXED_THRESHOLD,
        "oof": _best_threshold(p_oof, failing_oof),
        "calibrated": calibrated_threshold(p_in, failing_in),
        "calibrated-oof": calibrated_threshold(p_oof, failing_oof),
    }
    for i in test:
        road = executions[i].road
        start = model.start_answer(road.points)
        records.ruled[i] = start is not None
        records.start[i] = NO_OOB if start is None else start
        records.p_fail[i], records.median[i] = p_fail_and_median(model, executions[i])
        for rule, threshold in thresholds.items():
            records.threshold[rule][i] = threshold
        if check:  # the shipped strategy must answer what its rule gives
            if start is not None:
                expected = start
            elif records.p_fail[i] >= thresholds[SHIPPED]:
                expected = int(records.median[i])
            else:
                expected = NO_OOB
            assert model.decision_threshold == thresholds[SHIPPED], model.decision_threshold
            assert model.predict(road) == expected, (road.test_id, model.predict(road), expected)


def row(
    model: str,
    rule: str,
    seed: int | str,
    answers: NDArray[np.int64],
    records: Records,
    observed: NDArray[np.int64],
    reference: NDArray[np.int64],
) -> dict[str, float | int | str]:
    failing = observed != NO_OOB
    p_fail = np.where(records.ruled, 1.0, records.p_fail)
    return {
        "model": model,
        "rule": rule,
        "seed": seed,
        **scores(answers, observed),
        "auc": auc(p_fail, failing),
        "false_alarms": int(np.sum(~failing & (answers != NO_OOB))),
        "flipped": int(np.sum((answers != NO_OOB) != (reference != NO_OOB))),
    }


def oracle_threshold(records: Records, failing: NDArray[np.bool_]) -> float:
    """The best single threshold for these test roads (an upper bound, not a rule)."""
    free = ~records.ruled
    return _best_threshold(records.p_fail[free], failing[free])


def write(rows: list[dict], stem: str, saved: dict[str, np.ndarray]) -> Path:
    RESULTS.mkdir(parents=True, exist_ok=True)
    out = RESULTS / f"{stem}.csv"
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    np.savez(RESULTS / f"{stem}.npz", **saved)
    return out


METRICS = ("right", "found", "median", "within5", "within10", "exact", "false_alarms", "flipped")
PERCENT = ("right", "within5", "within10", "exact")


def print_means(rows: list[dict], models: Sequence[str]) -> None:
    print("\nMean over seeds (right, within5/10 and exact in %; flipped: decisions unlike tuned):")
    print("   " + f"{'model':14s}{'rule':16s}" + "".join(f"{m:>13s}" for m in (*METRICS, "auc")))
    for model in models:
        for rule in (*RULES, "oracle"):
            mine = [r for r in rows if r["model"] == model and r["rule"] == rule]
            line = f"   {model:14s}{rule:16s}"
            for m in METRICS:
                scale = 100 if m in PERCENT else 1
                line += f"{np.mean([r[m] for r in mine]) * scale:>13.2f}"
            print(line + f"{np.mean([r['auc'] for r in mine]):>13.4f}")


def print_paired(rows: list[dict], models: Sequence[str], seeds: Sequence[int]) -> None:
    print("\nPaired differences from tuned (mean +- sd over seeds; seeds better):")
    for model in models:
        base = {r["seed"]: r for r in rows if r["model"] == model and r["rule"] == "tuned"}
        for rule in (*RULES[1:], "oracle"):
            mine = {r["seed"]: r for r in rows if r["model"] == model and r["rule"] == rule}
            parts = []
            for m, scale, lower_is_better in (
                ("right", 100, False),
                ("found", 1, False),
                ("within10", 100, False),
                ("exact", 100, False),
                ("median", 1, True),
                ("false_alarms", 1, True),
            ):
                d = np.array([(mine[s][m] - base[s][m]) * scale for s in seeds])
                better = int(np.sum(d < 0)) if lower_is_better else int(np.sum(d > 0))
                parts.append(f"{m} {d.mean():+.2f} +-{d.std():.2f} ({better})")
            per_seed = [round((mine[s]["right"] - base[s]["right"]) * 100, 2) for s in seeds]
            print(f"   {model:14s}{rule:16s}" + "; ".join(parts) + f"; right per seed {per_seed}")


def part_cv(
    executions: list[TestExecution],
    observed: NDArray[np.int64],
    models: Sequence[str],
    seeds: Sequence[int],
    oob_threshold: float,
) -> None:
    failing = observed != NO_OOB
    n = len(executions)
    rows, saved = [], {}
    for name in models:
        for seed in seeds:
            start = time.perf_counter()
            records = Records(n)
            settings = Settings(seed=seed, oob_threshold=oob_threshold)
            for train, test in make_splits(n, "kfold", 5, 0.2, seed):
                check = name == "speed_hazard"
                fill(records, executions, MODELS[name], train, test, failing, settings, seed, check)
            tuned = records.answers(records.threshold["tuned"])
            for rule in RULES:
                answers = records.answers(records.threshold[rule])
                rows.append(row(name, rule, seed, answers, records, observed, tuned))
            oracle = oracle_threshold(records, failing)
            rows.append(
                row(name, "oracle", seed, records.answers(oracle), records, observed, tuned)
            )
            saved[f"{name}/{seed}/p_fail"] = records.p_fail
            saved[f"{name}/{seed}/median"] = records.median
            saved[f"{name}/{seed}/start"] = np.where(records.ruled, records.start, -2)
            for rule in RULES:
                saved[f"{name}/{seed}/{rule}"] = records.threshold[rule]
            folds = {
                rule: np.round(np.unique(records.threshold[rule]), 3).tolist()
                for rule in RULES
                if rule != "fixed"
            }
            print(
                f"   {name}, seed {seed}: {time.perf_counter() - start:.0f} s; "
                f"thresholds by fold {folds}, oracle {oracle:.3f}",
                flush=True,
            )

    stem = "path5_threshold" + ("" if oob_threshold == 0.5 else f"_oob{oob_threshold:g}")
    out = write(rows, stem, {"observed": observed, **saved})
    print_means(rows, models)
    print_paired(rows, models, seeds)
    print(f"\nper-seed results: {out}")


def part_in_sample(
    executions: list[TestExecution],
    observed: NDArray[np.int64],
    models: Sequence[str],
    oob_threshold: float,
) -> None:
    failing = observed != NO_OOB
    n = len(executions)
    everything = np.arange(n)
    rows = []
    for name in models:
        start = time.perf_counter()
        records = Records(n)
        settings = Settings(seed=SEEDS[0], oob_threshold=oob_threshold)
        check = name == "speed_hazard"
        fill(
            records,
            executions,
            MODELS[name],
            everything,
            everything,
            failing,
            settings,
            SEEDS[0],
            check,
        )
        tuned = records.answers(records.threshold["tuned"])
        for rule in RULES:
            answers = records.answers(records.threshold[rule])
            rows.append(row(name, rule, "all", answers, records, observed, tuned))
        chosen = {rule: round(float(records.threshold[rule][0]), 3) for rule in RULES}
        print(f"   {name}: {time.perf_counter() - start:.0f} s; thresholds {chosen}", flush=True)
    stem = "path5_threshold_in_sample" + ("" if oob_threshold == 0.5 else f"_oob{oob_threshold:g}")
    out = write(rows, stem, {"observed": observed})
    print("\nFit on all tests, answer the same tests (right, within5/10 and exact in %):")
    print("   " + f"{'model':14s}{'rule':16s}" + "".join(f"{m:>13s}" for m in METRICS))
    for r in rows:
        line = f"   {r['model']:14s}{r['rule']:16s}"
        for m in METRICS:
            line += f"{r[m] * (100 if m in PERCENT else 1):>13.2f}"
        print(line)
    print(f"\nresults: {out}")


@click.command()
@click.option("--part", required=True, type=click.Choice(["cv", "in-sample"]))
@click.option("--models", default=",".join(MODELS), show_default=True)
@click.option("--seeds", default=",".join(map(str, SEEDS)), show_default=True)
@click.option("--oob-threshold", default=0.5, show_default=True, help="Share of the car outside.")
def main(part: str, models: str, seeds: str, oob_threshold: float) -> None:
    """Run one part of the Path 5 threshold experiment; see the module docstring."""
    names = [m for m in models.split(",") if m]
    seed_list = [int(s) for s in seeds.split(",")]
    executions, source = load_executions()
    observed = np.array(observed_oob_indices(executions, oob_threshold))
    print(
        f"{source}: {len(executions)} tests, {np.sum(observed != NO_OOB)} failing "
        f"at {oob_threshold:g}"
    )
    if part == "cv":
        part_cv(executions, observed, names, seed_list, oob_threshold)
    else:
        part_in_sample(executions, observed, names, oob_threshold)


if __name__ == "__main__":
    main()
