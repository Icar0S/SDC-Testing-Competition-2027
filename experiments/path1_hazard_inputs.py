"""Path 1 experiment: better per-point inputs for curve_danger's hazard model.

The question (docs/status-and-roadmap.md, Path 1): does curve_danger improve
when every road point also gets inputs about what the *car* does there,
learned from the ~75 thousand trajectory samples instead of only the 299
failure labels?

Two parts:

1. ``--part driver``: how well can a model predict, from the road geometry
   alone, the car's speed (spacing of consecutive trajectory samples, which
   are recorded at a fixed rate) and its lateral offset from the centre line?
2. ``--part hazard``: repeated 5-fold cross-validation of the hazard model with
   new input groups added to curve_danger's 19 inputs. Everything learned from
   data (driver models, hazard weights, decision threshold) is fitted on the
   training folds only.

Input groups. C, S and E are what the ``speed_hazard`` strategy ships, so they
come from ``sdc_minimizer.strategies.speed_hazard``. O did not help and lives
only here.

* C: curvature dynamics; S: predicted speed; E: curve entry (see speed_hazard);
* O: predicted lateral offset, margins to the lane edges, drift.

Driver models (``--model``):

* ``spline``: numpy additive splines, what speed_hazard ships;
* ``linear``: the same without bends;
* ``two_stage``: spline, and the offset model also sees the predicted speed
  through ``speed**2 x curvature``;
* ``hgb``: scikit-learn gradient boosting, a reference for a stronger model.

Run (needs the SensoDat cache, ``make sensodat-up``):

    uv run python experiments/path1_hazard_inputs.py --part driver
    uv run --with scikit-learn python experiments/path1_hazard_inputs.py --part driver --compare-hgb
    uv run python experiments/path1_hazard_inputs.py --part hazard
    uv run python experiments/path1_hazard_inputs.py --part hazard --in-sample
    uv run --with scikit-learn python experiments/path1_hazard_inputs.py --part hazard --model hgb
"""

from __future__ import annotations

import csv
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import click
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evaluation.dataset import load_executions
from evaluation.metrics import PredictionRecord, summarize
from evaluation.run_local import make_splits
from sdc_minimizer.geometry import (
    NO_OOB,
    cumulative_length,
    first_oob_position,
    nearest_road_point_index,
)
from sdc_minimizer.speed_model import (
    CONTEXT_WINDOWS,
    SpeedSamples,
    SplineRidge,
    nearest_indices,
    road_context,
    shifted,
    speed_samples,
    window_stats,
)
from sdc_minimizer.strategies import curve_danger as cd
from sdc_minimizer.strategies.speed_hazard import hazard_inputs

RESULTS = Path(__file__).resolve().parents[1] / "results" / "experiments"

#: Below this outer margin (m) the car is closer to the lane edge than to the lane centre.
MARGIN_WARNING_M = 2.0

# --------------------------------------------------------------------------- data


@dataclass
class RoadData:
    """Everything the experiment needs about one executed test, computed once."""

    label: int  # official answer: first-OOB road index or -1
    kappa: np.ndarray  # signed curvature (1/m), curve_danger's window
    curves: list
    context: np.ndarray  # (n, 18) road_context, input of the driver models
    base: np.ndarray  # (n, 19) curve_danger's inputs
    speed: SpeedSamples  # speed samples up to the first OOB
    offset_at: np.ndarray  # nearest road point of each car position up to the first OOB
    offset: np.ndarray  # lateral offset of those positions (m, left positive)


def lateral_offsets(road: np.ndarray, index: np.ndarray, positions: np.ndarray) -> np.ndarray:
    """Signed distance of each position from the road centre line (left positive)."""
    n = len(road)
    tangent = road[np.minimum(index + 1, n - 1)] - road[np.maximum(index - 1, 0)]
    tangent = tangent / np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-9)
    left = np.column_stack([-tangent[:, 1], tangent[:, 0]])
    return np.einsum("ij,ij->i", positions - road[index], left)


def prepare(threshold: float) -> list[RoadData]:
    """Load SensoDat and precompute every per-road array."""
    executions, source = load_executions()
    print(f"data: {source}, {len(executions)} tests, OOB threshold {threshold}")
    roads = []
    for e in executions:
        points, traj = e.road.points, e.trajectory.points
        k = first_oob_position(points, traj, threshold)
        label = NO_OOB if k is None else nearest_road_point_index(points, traj[k])
        kappa, curves = cd.find_curves(points)
        positions = traj if k is None else traj[: k + 1]
        at = nearest_indices(points, positions) if len(positions) else np.zeros(0, dtype=int)
        roads.append(
            RoadData(
                label=label,
                kappa=kappa,
                curves=curves,
                context=road_context(kappa, cumulative_length(points)),
                base=cd.point_features(points),
                speed=speed_samples(points, traj, k),
                offset_at=at,
                offset=lateral_offsets(points, at, positions) if len(at) else np.zeros(0),
            )
        )
    return roads


# ------------------------------------------------------------------ driver models

#: A fitted pair of driver models: road id -> (speed, offset) at every road point.
Driver = Callable[[int], tuple[np.ndarray, np.ndarray]]


def make_model(kind: str):
    if kind in ("spline", "two_stage"):
        return SplineRidge()
    if kind == "linear":
        return SplineRidge(knots=0)
    if kind == "hgb":
        from sklearn.ensemble import HistGradientBoostingRegressor

        return HistGradientBoostingRegressor(max_iter=200, learning_rate=0.1, random_state=0)
    raise ValueError(kind)


def stack(roads: list[RoadData], ids, target: str) -> tuple[np.ndarray, np.ndarray]:
    """Training rows of the given roads: road context at each sample, and the target."""
    xs, ys = [], []
    for r in ids:
        rd = roads[r]
        at, y = (rd.speed.at, rd.speed.speed) if target == "speed" else (rd.offset_at, rd.offset)
        xs.append(rd.context[at])
        ys.append(y)
    return np.vstack(xs), np.concatenate(ys)


def acceleration_context(kappa: np.ndarray, speed: np.ndarray) -> np.ndarray:
    """(n, 12) inputs of the two-stage offset model: speed and speed**2 x curvature."""
    lateral = speed**2 * kappa
    cols = [speed, 10 * lateral]
    for a, b in CONTEXT_WINDOWS:
        mean, _, signed = window_stats(lateral, a, b)
        cols += [10 * mean, 10 * signed]
    return np.column_stack(cols)


def fit_driver(roads: list[RoadData], ids, kind: str) -> Driver:
    """Fit the speed and the offset model on the given roads."""
    speed_model = make_model(kind).fit(*stack(roads, ids, "speed"))
    if kind != "two_stage":
        offset_model = make_model(kind).fit(*stack(roads, ids, "offset"))
        return lambda r: (
            speed_model.predict(roads[r].context),
            offset_model.predict(roads[r].context),
        )

    def offset_x(r: int, speed: np.ndarray) -> np.ndarray:
        return np.hstack([roads[r].context, acceleration_context(roads[r].kappa, speed)])

    # Trained on the *predicted* speed, as it will be used on a new road.
    x = np.vstack(
        [offset_x(r, speed_model.predict(roads[r].context))[roads[r].offset_at] for r in ids]
    )
    offset_model = SplineRidge().fit(x, np.concatenate([roads[r].offset for r in ids]))

    def predict(r: int) -> tuple[np.ndarray, np.ndarray]:
        speed = speed_model.predict(roads[r].context)
        return speed, offset_model.predict(offset_x(r, speed))

    return predict


def group_folds(ids: np.ndarray, k: int, seed: int) -> list[np.ndarray]:
    return np.array_split(np.random.default_rng(seed).permutation(ids), k)


def r2(y: np.ndarray, p: np.ndarray) -> float:
    return 1.0 - float(np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2))


def part_driver(roads: list[RoadData], kinds: list[str]) -> None:
    ids = np.arange(len(roads))
    folds = group_folds(ids, 5, 0)
    predicted: dict[str, dict[int, tuple[np.ndarray, np.ndarray]]] = {k: {} for k in kinds}
    seconds = {}
    for kind in kinds:
        start = time.perf_counter()
        for test in folds:
            driver = fit_driver(roads, ids[~np.isin(ids, test)], kind)
            predicted[kind].update({r: driver(r) for r in test})
        seconds[kind] = (time.perf_counter() - start) / len(folds)

    print("\nDriver models: R^2 on unseen roads (5 folds split by road)")
    print(f"   {'target':8s} {'samples':>8s}  " + "  ".join(f"{k:>10s}" for k in kinds))
    targets = {
        "speed": [(rd.speed.at, rd.speed.speed) for rd in roads],
        "offset": [(rd.offset_at, rd.offset) for rd in roads],
    }
    for column, (target, per_road) in enumerate(targets.items()):
        y = np.concatenate([values for _, values in per_road])
        cells = []
        for kind in kinds:
            p = np.concatenate(
                [predicted[kind][r][column][at] for r, (at, _) in enumerate(per_road)]
            )
            cells.append(f"{r2(y, p):10.3f}")
        print(f"   {target:8s} {len(y):8d}  " + "  ".join(cells))
    print(
        "   seconds per fold (fit both models on 4/5 of the roads, predict the rest): "
        + ", ".join(f"{k} {s:.2f}" for k, s in seconds.items())
    )


# ------------------------------------------------------------- new hazard inputs

GROUPS = ("C", "S", "E", "O")
VARIANTS = {
    "base": (),
    "+C": ("C",),
    "+S": ("S",),
    "+E": ("E",),
    "+O": ("O",),
    "+S+E": ("S", "E"),
    "+C+S+E": ("C", "S", "E"),
    "+S+E+O": ("S", "E", "O"),
    "all": ("C", "S", "E", "O"),
}


def offset_inputs(kappa: np.ndarray, offset: np.ndarray) -> np.ndarray:
    """Group O: predicted offset and the margins to the lane edges (lane = [-5, 0] m)."""
    direction = np.sign(kappa) * (np.abs(kappa) > 1.0 / cd.CURVE_RADIUS_M)
    margin_left, margin_right = -offset, offset + 5.0
    margin_min = np.minimum(margin_left, margin_right)
    # The outside of a left turn is the right edge; of a right turn, the centre line.
    margin_out = np.where(
        direction > 0, margin_right, np.where(direction < 0, margin_left, margin_min)
    )
    return np.column_stack(
        [
            offset,
            margin_out,
            np.nanmin(shifted(margin_min, 0, 10), axis=0),
            np.gradient(offset) * 10,
            np.maximum(0.0, MARGIN_WARNING_M - margin_out),
        ]
    )


def group_features(rd: RoadData, speed: np.ndarray, offset: np.ndarray) -> dict[str, np.ndarray]:
    """Return every new input group of one road, from its predicted speed and offset."""
    groups = {g: hazard_inputs(rd.kappa, rd.curves, speed, (g,)) for g in ("C", "S", "E")}
    groups["O"] = offset_inputs(rd.kappa, offset)
    return groups


def driver_predictions(roads, train, test, kind: str, cross_fit: bool, seed: int):
    """Predicted (speed, offset) at every road point of the train and test roads.

    Test roads use models fitted on all training roads. Training roads use
    cross-fitted predictions (models that never saw that road), unless
    ``cross_fit`` is False. Cross-fitting trains the hazard model on inputs as
    noisy as the ones it will see on new roads, but costs 5 more fits.
    """
    driver = fit_driver(roads, train, kind)
    out = {r: driver(r) for r in test}
    if not cross_fit:
        out.update({r: driver(r) for r in train})
        return out
    train = np.asarray(train)
    for part in group_folds(train, 5, seed):
        inner = fit_driver(roads, train[~np.isin(train, part)], kind)
        out.update({r: inner(r) for r in part})
    return out


# --------------------------------------------------------------- hazard experiment


def auc(score: np.ndarray, positive: np.ndarray) -> float:
    order = np.argsort(score, kind="stable")
    ranks = np.empty(len(score))
    ranks[order] = np.arange(1, len(score) + 1)
    for value in np.unique(score):  # average ranks of ties
        tie = score == value
        if tie.sum() > 1:
            ranks[tie] = ranks[tie].mean()
    n_pos, n_neg = positive.sum(), (~positive).sum()
    return float((ranks[positive].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg))


def hazard_fold(roads, features: dict[int, np.ndarray], train, test):
    """Fit curve_danger's hazard model on ``train`` and answer every ``test`` road.

    Mirrors ``CurveDanger.fit_hazard`` and ``CurveDanger.predict``.
    """
    rows, targets = [], []
    for r in train:
        f, label = features[r], roads[r].label
        last = len(f) - 1 if label == NO_OOB else label
        rows.append(f[: last + 1])
        t = np.zeros(last + 1)
        if label != NO_OOB:
            t[label] = 1.0
        targets.append(t)
    x, y = np.vstack(rows), np.concatenate(targets)
    mean = x.mean(axis=0)
    std = np.where(x.std(axis=0) > 1e-9, x.std(axis=0), 1.0)
    w = cd.fit_logistic(np.column_stack([np.ones(len(x)), (x - mean) / std]), y)

    def answer(r):
        h = cd._sigmoid(w[0] + ((features[r] - mean) / std) @ w[1:])
        p_first, p_pass = cd.first_oob_distribution(h)
        return 1.0 - p_pass, cd.median_index(p_first)

    train_p = np.array([answer(r)[0] for r in train])
    threshold = cd._best_threshold(train_p, np.array([roads[r].label != NO_OOB for r in train]))
    result = {}
    for r in test:
        p_fail, index = answer(r)
        result[r] = (p_fail, index if p_fail >= threshold else NO_OOB)
    return result


def summarize_run(roads, answers: dict[int, tuple[float, int]]) -> dict[str, float]:
    ids = sorted(answers)
    records = [PredictionRecord(str(r), roads[r].label, answers[r][1]) for r in ids]
    s = summarize(records, ks=(5, 10))
    failing = np.array([roads[r].label != NO_OOB for r in ids])
    return {
        "right_decisions": s.accuracy,
        "auc": auc(np.array([answers[r][0] for r in ids]), failing),
        "median_distance": s.median_abs_error if s.median_abs_error is not None else np.nan,
        "mean_distance": s.mean_abs_error if s.mean_abs_error is not None else np.nan,
        "recall": s.recall,
        "precision": s.precision if s.precision is not None else np.nan,
        "within_10": s.within_k_failing.get(10, np.nan),
        "exact_match": s.exact_match,
        "predicted_failures": s.n_predicted_failing,
    }


def part_hazard(roads, seeds, kind: str, cross_fit: bool, variants, out: Path) -> None:
    n = len(roads)
    rows = []
    fit_secs = []
    for seed in seeds:
        answers = {v: {} for v in variants}
        for train, test in make_splits(n, "kfold", 5, 0.2, seed):
            start = time.perf_counter()
            pred = driver_predictions(roads, train, test, kind, cross_fit, seed)
            fit_secs.append(time.perf_counter() - start)
            groups = {r: group_features(roads[r], *pred[r]) for r in pred}
            for v in variants:
                feats = {
                    r: np.hstack([roads[r].base] + [groups[r][g] for g in VARIANTS[v]])
                    for r in pred
                }
                answers[v].update(hazard_fold(roads, feats, train, test))
        for v in variants:
            rows.append({"seed": seed, "variant": v, **summarize_run(roads, answers[v])})
        print(f"   seed {seed} done", flush=True)

    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    metrics = ("right_decisions", "auc", "median_distance", "mean_distance", "recall", "within_10")
    print(
        f"\nHazard inputs, {len(seeds)} x 5-fold CV (driver models: {kind}, "
        f"{'cross-fitted' if cross_fit else 'in-sample'} on training roads)"
    )
    print(f"   driver models per fold: {np.mean(fit_secs):.1f} s (fit and predict)")
    print(f"   {'variant':8s}" + "".join(f"{m:>17s}" for m in metrics))
    base = {m: np.array([r[m] for r in rows if r["variant"] == "base"]) for m in metrics}
    for v in variants:
        line = f"   {v:8s}"
        for m in metrics:
            values = np.array([r[m] for r in rows if r["variant"] == v])
            scale = 100 if m in ("right_decisions", "recall", "within_10") else 1
            if v == "base":
                line += f"{np.mean(values) * scale:>11.3f} +-{np.std(values) * scale:4.2f}"
            else:
                d = (values - base[m]) * scale
                line += f"{d.mean():>+11.3f} +-{d.std():4.2f}"
        print(line)
    print("   base row: mean +- sd over seeds; other rows: paired difference from base")
    print("   (right_decisions, recall, within_10 in %; distances in road points)")
    print(f"   per-seed results: {out}")


@click.command()
@click.option("--part", type=click.Choice(["driver", "hazard"]), required=True)
@click.option("--compare-hgb", is_flag=True, help="Driver part: also fit gradient boosting.")
@click.option(
    "--model",
    "kind",
    type=click.Choice(["spline", "linear", "two_stage", "hgb"]),
    default="spline",
    show_default=True,
    help="Hazard part: the driver models.",
)
@click.option(
    "--in-sample", is_flag=True, help="Driver inputs of training roads without cross-fitting."
)
@click.option("--oob-threshold", default=0.5, show_default=True, help="Share of the car outside.")
@click.option("--seeds", default="42,43,44,45,46", show_default=True)
@click.option("--variants", default=",".join(VARIANTS), show_default=True)
@click.option("--out", type=click.Path(path_type=Path), help="CSV path for the per-seed results.")
def main(part, compare_hgb, kind, in_sample, oob_threshold, seeds, variants, out):
    roads = prepare(oob_threshold)
    if part == "driver":
        part_driver(roads, ["linear", "spline", "two_stage"] + (["hgb"] if compare_hgb else []))
        return
    if out is None:
        suffix = ("_insample" if in_sample else "") + (
            "" if oob_threshold == 0.5 else f"_oob{oob_threshold:g}"
        )
        out = RESULTS / f"path1_hazard_{kind}{suffix}.csv"
    part_hazard(
        roads,
        [int(s) for s in seeds.split(",")],
        kind,
        not in_sample,
        [v for v in variants.split(",") if v],
        out,
    )


if __name__ == "__main__":
    main()
