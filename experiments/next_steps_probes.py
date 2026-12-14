"""Probes behind the ranked next steps in docs/status-and-roadmap.md (2026-12-14).

Each part answers one question about ``speed_hazard`` on SensoDat
``campaign_11_frenetic`` (OOB threshold 0.5, 5 seeds x 5 folds, the folds of
``make eval-local``):

* ``records``: P(fail), the median answer and the tuned threshold of every test,
  for ``curve_danger`` and ``speed_hazard``. ``mistakes``, ``road-start`` and
  ``learning-curve`` read them.
* ``mistakes``: what kind of mistakes are left? Missed failures or false
  alarms, how far from the threshold, how well calibrated, how far off.
* ``road-start``: the failures labelled at the very start of the road, and what
  a simple rule for them would change.
* ``learning-curve``: would more training data of the same kind help?
* ``twins``: are there repeated roads, to measure the simulator's own noise?
* ``near-miss``: do near misses (OOB at a lower threshold) rank the 0.5 failures
  better than the 0.5 labels themselves?
* ``physics-speed``: does a physics speed profile improve the speed model?

Run from the repository root (needs the SensoDat cache, ``make sensodat-up``):

    uv run python experiments/next_steps_probes.py --part records         # about 3 minutes
    uv run python experiments/next_steps_probes.py --part mistakes
    uv run python experiments/next_steps_probes.py --part road-start
    uv run python experiments/next_steps_probes.py --part learning-curve  # about 4 minutes
    uv run python experiments/next_steps_probes.py --part twins
    uv run python experiments/next_steps_probes.py --part near-miss       # about 8 minutes
    uv run python experiments/next_steps_probes.py --part physics-speed   # about 2 minutes
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from pathlib import Path

import click
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluation.dataset import load_executions
from evaluation.ground_truth import observed_oob_indices
from evaluation.run_local import make_splits
from sdc_minimizer.config import Settings
from sdc_minimizer.domain import TestExecution
from sdc_minimizer.geometry import (
    NO_OOB,
    cumulative_length,
    first_oob_position,
    nearest_road_point_index,
    oob_fractions,
    right_lane_polygon,
)
from sdc_minimizer.speed_model import SplineRidge, road_context, speed_samples
from sdc_minimizer.strategies.curve_danger import (
    CURVATURE_WINDOW,
    CurveDanger,
    find_curves,
    first_oob_distribution,
    median_index,
)
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

RESULTS = Path(__file__).resolve().parents[1] / "results" / "experiments"
SEEDS = (42, 43, 44, 45, 46)
STRATEGIES = {"curve_danger": CurveDanger, "speed_hazard": SpeedHazard}
# In SensoDat the first recorded car position is 2.3 to 2.7 m into the road and
# within 0.2 m of the lane centre in 865 of 866 tests (6.9 m at most), so we
# assume 2.5 m in, on the lane centre.
START_ALONG_M = 2.5
LANE_CENTRE_M = 2.5
# Points 0-10 against points 40 and later: "does the road come back near its start?"
START_POINTS, FAR_POINTS = 11, 40
START_GAP_M = 10.0


# --- shared helpers -----------------------------------------------------------------


def auc(score: np.ndarray, positive: np.ndarray) -> float:
    """Rank AUC with average ranks for ties."""
    order = np.argsort(score, kind="mergesort")
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1)
    _, inverse, counts = np.unique(score, return_inverse=True, return_counts=True)
    ranks = (np.bincount(inverse, ranks) / counts)[inverse]
    n_pos, n_neg = positive.sum(), (~positive).sum()
    return float((ranks[positive].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def p_fail_and_median(model: CurveDanger, execution: TestExecution) -> tuple[float, int]:
    """P(fail) and the median first-OOB index, whatever the decision."""
    road = execution.road
    if not model.is_trained or len(road) < 2 * CURVATURE_WINDOW + 1:
        return 0.0, NO_OOB
    p_first, p_pass = first_oob_distribution(model.hazard(road.points))
    return 1.0 - p_pass, median_index(p_first)


def cv_records(
    executions: list[TestExecution],
    make_model: Callable[[int], CurveDanger],
    seed: int,
    subset: Callable[[int, np.ndarray], np.ndarray] | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """One seed of 5-fold CV: P(fail), median answer and tuned threshold of every test."""
    n = len(executions)
    p_fail, median, threshold = np.zeros(n), np.full(n, NO_OOB), np.zeros(n)
    for fold, (train, test) in enumerate(make_splits(n, "kfold", 5, 0.2, seed)):
        if subset is not None:
            train = subset(fold, train)
        model = make_model(seed)
        model.fit([executions[i] for i in train])
        for i in test:
            p_fail[i], median[i] = p_fail_and_median(model, executions[i])
            threshold[i] = model.decision_threshold
    return p_fail, median, threshold


def scores(answers: np.ndarray, observed: np.ndarray) -> dict[str, float]:
    """The numbers of ``make eval-local`` for one set of answers."""
    failing = observed != NO_OOB
    found = (answers != NO_OOB) & failing
    error = np.abs(answers - observed)
    return {
        "right": float(np.mean((answers != NO_OOB) == failing)),
        "found": float(found.sum()),
        "median": float(np.median(error[found])) if found.any() else float("nan"),
        "mean": float(np.mean(error[found])) if found.any() else float("nan"),
        "within5": float(np.sum(found & (error <= 5)) / failing.sum()),
        "within10": float(np.sum(found & (error <= 10)) / failing.sum()),
        "exact": float(np.mean(answers == observed)),
    }


def mean_scores(rows: list[dict[str, float]]) -> dict[str, float]:
    return {key: float(np.mean([r[key] for r in rows])) for key in rows[0]}


def load_records(name: str) -> dict[str, np.ndarray]:
    path = RESULTS / f"next_steps_records_{name}.npz"
    if not path.exists():
        raise click.ClickException(f"{path} is missing: run --part records first")
    return dict(np.load(path))


def answers_of(records: dict[str, np.ndarray], row: int) -> np.ndarray:
    p, m, t = records["p_fail"][row], records["median"][row], records["threshold"][row]
    return np.where(p >= t, m, NO_OOB)


# --- parts --------------------------------------------------------------------------


def part_records(executions: list[TestExecution], observed: np.ndarray) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    for name, cls in STRATEGIES.items():
        rows = []
        for seed in SEEDS:
            start = time.perf_counter()
            rows.append(cv_records(executions, lambda s, cls=cls: cls(Settings(seed=s)), seed))
            print(f"{name}, seed {seed}: {time.perf_counter() - start:.0f} s", flush=True)
        p, m, t = (np.array(x) for x in zip(*rows, strict=True))
        path = RESULTS / f"next_steps_records_{name}.npz"
        np.savez(path, p_fail=p, median=m, threshold=t, observed=observed)
        print(f"   saved {path}")


def part_mistakes() -> None:
    for name in STRATEGIES:
        r = load_records(name)
        p, m, t, observed = r["p_fail"], r["median"], r["threshold"], r["observed"]
        failing = observed != NO_OOB
        seeds = range(len(p))
        predicted = p >= t
        missed, false_alarm = ~predicted & failing, predicted & ~failing
        found = predicted & failing
        k = 1 / len(p)  # per seed
        print(f"\n=== {name}, {len(p)} seeds x 5 folds, per seed of {p.shape[1]} tests ===")
        aucs = [auc(p[s], failing) for s in seeds]
        print(f"right decisions {np.mean(predicted == failing):.2%}; AUC {np.mean(aucs):.3f}")
        print(
            f"missed failures {missed.sum() * k:.0f}, false alarms {false_alarm.sum() * k:.0f}, "
            f"found failures {found.sum() * k:.0f}"
        )
        for margin in (0.05, 0.10):
            near = (missed & (p >= t - margin)) | (false_alarm & (p < t + margin))
            print(f"wrong decisions within {margin:.2f} of the threshold: {near.sum() * k:.0f}")
        print(f"missed failures with P(fail) < 0.25: {(missed & (p < 0.25)).sum() * k:.0f}")
        print(f"tuned thresholds: {t.min():.3f} to {t.max():.3f}, mean {t.mean():.3f}")
        fixed = {
            x: np.mean([np.mean((p[s] >= x) == failing) for s in seeds])
            for x in (0.4, 0.45, 0.5, 0.55, 0.6)
        }
        best = np.mean(
            [max(np.mean((p[s] >= x) == failing) for x in np.unique(p[s])) for s in seeds]
        )
        print(
            "right decisions with a fixed threshold: "
            + ", ".join(f"{x}: {v:.2%}" for x, v in fixed.items())
            + f"; best threshold chosen on the test roads: {best:.2%}"
        )
        tuned = np.array([np.mean((p[s] >= t[s]) == failing) for s in seeds])
        at_half = np.array([np.mean((p[s] >= 0.5) == failing) for s in seeds])
        print(f"fixed 0.5 minus tuned, per seed (points): {np.round(100 * (at_half - tuned), 2)}")
        for x in (0.3, 0.4, 0.5):
            s_ = mean_scores([scores(np.where(p[s] >= x, m[s], NO_OOB), observed) for s in seeds])
            found_x = np.mean([np.sum((p[s] >= x) & failing) / failing.sum() for s in seeds])
            print(
                f"operating point P(fail) >= {x}: right {s_['right']:.2%}, "
                f"failures found {found_x:.1%}, median distance {s_['median']:.1f}, "
                f"failing tests within 10 points {s_['within10']:.1%}"
            )
        print("calibration (P(fail) bin: mean P(fail), share failing, tests per seed):")
        edges = np.array([0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 1.01])
        flat_p, flat_f = p.ravel(), np.tile(failing, len(p))
        bins = np.digitize(flat_p, edges) - 1
        for b in range(len(edges) - 1):
            sel = bins == b
            if sel.any():
                print(
                    f"   [{edges[b]:.1f}, {min(edges[b + 1], 1.0):.1f}): "
                    f"{flat_p[sel].mean():.2f}, {flat_f[sel].mean():.2f}, {sel.sum() * k:.0f}"
                )
        error, signed = np.abs(m - observed), m - observed
        e = error[found]
        print(
            f"found failures: within 2 points {np.mean(e <= 2):.0%}, 5: {np.mean(e <= 5):.0%}, "
            f"10: {np.mean(e <= 10):.0%}, more than 20: {np.mean(e > 20):.0%}; "
            f"answer early {np.mean(signed[found] < 0):.0%}, late {np.mean(signed[found] > 0):.0%}"
        )
        every = np.broadcast_to(failing, p.shape)
        print(
            f"if every failure were predicted: median distance {np.median(error[every]):.0f}, "
            f"within 10 points {np.mean(error[every] <= 10):.0%}; "
            f"missed failures alone: median {np.median(error[missed]):.0f}"
        )


def road_start(executions: list[TestExecution]) -> tuple[np.ndarray, np.ndarray]:
    """Per road: the answer if the car starts outside the lane (else -1), and the start gap."""
    start_answer = np.full(len(executions), NO_OOB)
    start_gap = np.zeros(len(executions))
    for n, e in enumerate(executions):
        p = e.road.points
        tangent = (p[1] - p[0]) / np.linalg.norm(p[1] - p[0])
        right = np.array([tangent[1], -tangent[0]])
        start = p[0] + START_ALONG_M * tangent + LANE_CENTRE_M * right
        if oob_fractions(right_lane_polygon(p), start[None, :])[0] > 0.5:
            start_answer[n] = nearest_road_point_index(p, start)
        gaps = np.linalg.norm(p[:START_POINTS, None, :] - p[None, FAR_POINTS:, :], axis=2)
        start_gap[n] = gaps.min()
    return start_answer, start_gap


def part_road_start(executions: list[TestExecution], observed: np.ndarray) -> None:
    failing = observed != NO_OOB
    start_answer, start_gap = road_start(executions)
    at_start = failing & (observed <= 2)
    near = start_gap < START_GAP_M
    print(
        f"failures labelled at points 0-2: {at_start.sum()} of {failing.sum()}; "
        f"on roads that come back within {START_GAP_M:.0f} m of their start: "
        f"{np.sum(at_start & near)}"
    )
    print(
        f"roads that come back within {START_GAP_M:.0f} m of their start: {near.sum()}: "
        f"{np.sum(near & at_start)} fail at the start, "
        f"{np.sum(near & failing & ~at_start)} fail later, {np.sum(near & ~failing)} pass"
    )
    first_out = [
        first_oob_position(e.road.points, e.trajectory.points, 0.5) == 0 for e in executions
    ]
    ruled = start_answer != NO_OOB
    pairs = [(int(a), int(o)) for a, o in zip(start_answer[ruled], observed[ruled], strict=True)]
    print(
        f"start position already outside the evaluator's lane polygon: {ruled.sum()} roads "
        f"(first recorded position OOB: {sum(first_out)}); rule answer vs label: {pairs}"
    )
    for gap in (5.0, 8.0, 10.0, 12.0, 15.0):
        sel = start_gap < gap
        print(
            f"   start gap < {gap:4.1f} m: {sel.sum():3d} roads, "
            f"{np.sum(sel & at_start)} start failures, "
            f"{np.sum(sel & failing & ~at_start)} later failures, {np.sum(sel & ~failing)} passes"
        )
    r = load_records("speed_hazard")
    rules = {
        "speed_hazard": lambda a: a,
        "+ start position rule": lambda a: np.where(ruled, start_answer, a),
        "+ start position rule + answer 0 on roads that come back near their start": lambda a: (
            np.where(ruled, start_answer, np.where(near, 0, a))
        ),
    }
    print("\nspeed_hazard CV answers with the rules (mean of 5 seeds):")
    for label, rule in rules.items():
        rows = [scores(rule(answers_of(r, k)), observed) for k in range(len(r["p_fail"]))]
        s = mean_scores(rows)
        print(
            f"   {label}: right {s['right']:.2%}, median {s['median']:.1f}, mean {s['mean']:.1f}, "
            f"within 5 {s['within5']:.1%}, within 10 {s['within10']:.1%}, "
            f"exact {s['exact']:.1%}, found {s['found']:.0f}"
        )


def part_learning_curve(executions: list[TestExecution], observed: np.ndarray) -> None:
    failing = observed != NO_OOB
    full = load_records("speed_hazard")
    base = [(answers_of(full, k), full["p_fail"][k]) for k in range(len(SEEDS))]
    right_base = np.array([scores(a, observed)["right"] for a, _ in base])
    auc_base = np.array([auc(p, failing) for _, p in base])
    for fraction in (0.25, 0.5, 0.75, 1.0):
        if fraction == 1.0:
            runs = base
        else:
            runs = []
            for seed in SEEDS:

                def subset(
                    fold: int, train: np.ndarray, seed=seed, fraction=fraction
                ) -> np.ndarray:
                    order = np.random.default_rng(1000 * seed + fold).permutation(train)
                    return np.sort(order[: round(fraction * len(train))])

                p, m, t = cv_records(
                    executions, lambda s: SpeedHazard(Settings(seed=s)), seed, subset
                )
                runs.append((np.where(p >= t, m, NO_OOB), p))
        right = np.array([scores(a, observed)["right"] for a, _ in runs])
        aucs = np.array([auc(p, failing) for _, p in runs])
        medians = np.array([scores(a, observed)["median"] for a, _ in runs])
        d_auc = aucs - auc_base
        print(
            f"{fraction:4.0%} of each training fold (about {round(fraction * 693)} roads): "
            f"right {right.mean():.2%} ({100 * (right - right_base).mean():+.2f} points), "
            f"AUC {aucs.mean():.3f} ({d_auc.mean():+.4f} +- {d_auc.std(ddof=1):.4f}), "
            f"median distance {medians.mean():.1f}",
            flush=True,
        )


def part_twins(executions: list[TestExecution], observed: np.ndarray) -> None:
    kappa = np.array([find_curves(e.road.points)[0] for e in executions])
    n = len(kappa)
    largest = np.empty((n, n))
    for a in range(n):
        largest[a] = np.abs(kappa - kappa[a]).max(axis=1)
    np.fill_diagonal(largest, np.inf)
    nearest = largest.min(axis=1)
    print(
        "closest other road, largest curvature difference at any point (1/m): "
        f"minimum {nearest.min():.4f}, median {np.median(nearest):.4f}"
    )
    pairs = []
    for a in np.flatnonzero(observed != NO_OOB):
        m = min(kappa.shape[1], observed[a] + 30)
        d = np.abs(kappa[:, :m] - kappa[a, :m]).max(axis=1)
        d[a] = np.inf
        pairs += [(a, b) for b in np.flatnonzero(d < 0.005)]
    print(f"roads equal (0.005 1/m) to a failing road until 30 points after it fails: {len(pairs)}")
    for a, b in pairs:
        print(
            f"   {executions[a].test_id} fails at {observed[a]}; "
            f"{executions[b].test_id}: label {observed[b]}"
        )


def part_near_miss(executions: list[TestExecution], observed: np.ndarray) -> None:
    thresholds = (0.1, 0.25, 0.5)
    failing = observed != NO_OOB
    p = {x: np.zeros((len(SEEDS), len(executions))) for x in thresholds}
    for row, seed in enumerate(SEEDS):
        for x in thresholds:

            def make(s: int, x: float = x) -> SpeedHazard:
                return SpeedHazard(Settings(oob_threshold=x, seed=s))

            p[x][row] = cv_records(executions, make, seed)[0]
        print(f"seed {seed} done", flush=True)
    logit = {x: np.log(np.clip(v, 1e-6, 1 - 1e-6) / np.clip(1 - v, 1e-6, 1)) for x, v in p.items()}
    base = np.array([auc(p[0.5][k], failing) for k in range(len(SEEDS))])
    for x in thresholds:
        a = np.array([auc(p[x][k], failing) for k in range(len(SEEDS))])
        print(
            f"P(fail) learned from labels at {x}: AUC against the 0.5 labels {a.mean():.4f} "
            f"(paired vs 0.5: {(a - base).mean():+.4f} +- {(a - base).std(ddof=1):.4f})"
        )
    for combo in ((0.25, 0.5), (0.1, 0.25, 0.5)):
        a = np.array([auc(sum(logit[x][k] for x in combo), failing) for k in range(len(SEEDS))])
        print(
            f"sum of the logits of {combo}: AUC {a.mean():.4f} "
            f"(paired vs 0.5: {(a - base).mean():+.4f} +- {(a - base).std(ddof=1):.4f})"
        )


def part_physics_speed(executions: list[TestExecution]) -> None:
    kappa = np.array([find_curves(e.road.points)[0] for e in executions])
    s = np.array([cumulative_length(e.road.points) for e in executions])
    ds = np.diff(s, axis=1)
    context, at, speed, road_of = [], [], [], []
    for r, e in enumerate(executions):
        first = first_oob_position(e.road.points, e.trajectory.points, 0.5)
        samples = speed_samples(e.road.points, e.trajectory.points, first)
        if len(samples.at) == 0:
            continue
        context.append(road_context(kappa[r], s[r])[samples.at])
        at.append(samples.at)
        speed.append(samples.speed)
        road_of.append(np.full(len(samples.at), r))
    x, y = np.vstack(context), np.concatenate(speed)
    at_, road_ = np.concatenate(at), np.concatenate(road_of)

    def profile(params: list[float], roads: np.ndarray) -> np.ndarray:
        a_lat, a_acc, a_brake, v_max, half_window, v_start = params
        w = int(half_window)
        padded = np.pad(np.abs(kappa[roads]), ((0, 0), (w, w)), mode="edge")
        c = np.concatenate([np.zeros((len(roads), 1)), np.cumsum(padded, axis=1)], axis=1)
        smooth = np.maximum((c[:, 2 * w + 1 :] - c[:, : -2 * w - 1]) / (2 * w + 1), 1e-6)
        limit = np.minimum(v_max, np.sqrt(a_lat / smooth))
        step = ds[roads]
        v = np.empty_like(limit)
        v[:, 0] = np.minimum(limit[:, 0], v_start)
        for i in range(1, limit.shape[1]):  # accelerate from the start
            reach = np.sqrt(v[:, i - 1] ** 2 + 2 * a_acc * step[:, i - 1])
            v[:, i] = np.minimum(limit[:, i], reach)
        for i in range(limit.shape[1] - 2, -1, -1):  # brake before curves
            v[:, i] = np.minimum(v[:, i], np.sqrt(v[:, i + 1] ** 2 + 2 * a_brake * step[:, i]))
        return v

    def predict(params: list[float], mask: np.ndarray) -> np.ndarray:
        roads = np.unique(road_[mask])
        return profile(params, roads)[np.searchsorted(roads, road_[mask]), at_[mask]]

    def fit(mask: np.ndarray) -> list[float]:
        params, steps = [0.02, 0.005, 0.01, 4.0, 3.0, 0.3], [0.5, 0.5, 0.5, 0.3, 0.0, 0.5]
        best = np.sum((predict(params, mask) - y[mask]) ** 2)
        for _ in range(6):  # coordinate search
            for j in range(len(params)):
                if j == 4:
                    candidates = [max(0.0, params[4] + d) for d in (-2, -1, 1, 2)]
                else:
                    h = steps[j]
                    candidates = [
                        params[j] * f for f in (1 - h, 1 / (1 - h), 1 - h / 3, 1 / (1 - h / 3))
                    ]
                for c in candidates:
                    trial = params.copy()
                    trial[j] = c
                    error = np.sum((predict(trial, mask) - y[mask]) ** 2)
                    if error < best:
                        best, params = error, trial
            steps = [h / 2 for h in steps]
        return params

    def r2(target: np.ndarray, prediction: np.ndarray) -> float:
        return float(1 - np.sum((target - prediction) ** 2) / np.sum((target - target.mean()) ** 2))

    folds = np.array_split(np.random.default_rng(42).permutation(len(executions)), 5)
    physics, spline, both = np.zeros(len(y)), np.zeros(len(y)), np.zeros(len(y))
    for test_roads in folds:
        test = np.isin(road_, test_roads)
        params = fit(~test)
        physics[test] = predict(params, test)
        spline[test] = SplineRidge().fit(x[~test], y[~test]).predict(x[test])
        model = SplineRidge().fit(np.column_stack([x[~test], predict(params, ~test)]), y[~test])
        both[test] = model.predict(np.column_stack([x[test], physics[test]]))
    print(
        f"speed R^2 on unseen roads ({len(y)} samples): "
        f"physics profile alone {r2(y, physics):.3f}, splines {r2(y, spline):.3f}, "
        f"splines + the physics profile as one more input {r2(y, both):.3f}"
    )


PARTS = [
    "records",
    "mistakes",
    "road-start",
    "learning-curve",
    "twins",
    "near-miss",
    "physics-speed",
]


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--part", required=True, type=click.Choice(PARTS))
def main(part: str) -> None:
    """Run one probe; see the module docstring."""
    if part == "mistakes":
        part_mistakes()
        return
    executions, source = load_executions()
    observed = np.array(observed_oob_indices(executions, 0.5))
    print(f"{source}: {len(executions)} tests, {np.sum(observed != NO_OOB)} failing at 0.5")
    if part == "records":
        part_records(executions, observed)
    elif part == "road-start":
        part_road_start(executions, observed)
    elif part == "learning-curve":
        part_learning_curve(executions, observed)
    elif part == "twins":
        part_twins(executions, observed)
    elif part == "near-miss":
        part_near_miss(executions, observed)
    else:
        part_physics_speed(executions)


if __name__ == "__main__":
    main()
