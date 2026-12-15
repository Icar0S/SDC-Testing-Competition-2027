"""Path 2 probe, with Path 4's data: does the car's predicted margin to the lane edge help?

The question (docs/status-and-roadmap.md, Path 2): the hazard model learns from
one label per road, its first exit, but every trajectory also shows how close
the car came to leaving the lane everywhere else. Path 1 found that the car's
*average* lateral offset adds nothing; Path 2 asks about the extremes, the
smallest margin to the lane edge. On 866 roads there was too little data for
that; the 20,000 roads of the frenetic collections (Path 4) are many more.

What it does:

1. The target, from every trajectory up to its first exit: at each road point,
   the car's smallest margin to the lane edges over the next 10 road points.
   The margin of a car position is the distance of its centre to the nearer
   edge of the lane (the centre line or the road edge, 5 m apart).
2. A gradient boosting regression learns it from the hazard inputs of
   ``path4_more_data.py --part boost --context`` (speed_hazard's inputs and the
   road context), on the hazard rows of the frenetic collections. The roads are
   in 5 groups, and each extra road gets the prediction of the model fitted
   without its group (cross-fitting), so the hazard model trains on margins as
   good as those it will see on new roads. Our roads get the mean of the 5.
3. Three more hazard inputs: the predicted margin at the point, and its
   smallest value over the next 10 points and over the last 10.
4. Gradient boosting hazard models, trained on the frenetic collections only
   (the same in every fold, like Path 4's ``boost frenetic``), without and with
   those inputs, on the same rows: one model with ``--boost``'s settings, and
   Path 4's ``mixed`` ensemble of 8 models. The threshold is chosen on our
   training roads; 5 seeds x 5 folds on ``campaign_11_frenetic``.
5. The roadmap's probe: the road's smallest predicted margin as a score alone.

Run from the repository root (needs the cache of Path 4's ``--part fetch``):

    uv run --with scikit-learn python experiments/path2_margins.py   # about 20 minutes
"""

from __future__ import annotations

import sys
import time
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any

import click
import numpy as np
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from next_steps_probes import auc, scores
from path1_hazard_inputs import lateral_offsets
from path4_more_data import (
    ENSEMBLE,
    EXTRA,
    SEEDS,
    ContextProbe,
    Data,
    ExtraRows,
    boost_settings,
    fold_speed_model,
    save_results,
    threshold_by,
)
from path6_road_start import START_LABELS

from evaluation.run_local import make_splits
from sdc_minimizer.config import Settings
from sdc_minimizer.domain import TestExecution
from sdc_minimizer.geometry import LANE_WIDTH_M, NO_OOB
from sdc_minimizer.speed_model import nearest_indices, shifted
from sdc_minimizer.strategies.curve_danger import _sigmoid, first_oob_distribution, median_index
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

#: The target and the window inputs look this many road points ahead (or back).
WINDOW = 10
#: Cross-fitting groups of the extra roads.
GROUPS = 5
#: The margin regression's settings (scikit-learn's HistGradientBoostingRegressor).
MARGIN_SETTINGS: dict[str, Any] = {
    "max_iter": 200,
    "learning_rate": 0.1,
    "max_leaf_nodes": 63,
    "min_samples_leaf": 100,
    "l2_regularization": 1.0,
    "early_stopping": False,
}
#: Threshold rules (see ``path4_more_data.threshold_by``).
RULES = ("calibrated", "tuned", "rate")


def margin_target(execution: TestExecution, first: int) -> NDArray[np.float64]:
    """At every road point, the car's smallest margin to the lane edges over the next points.

    NaN where no car position up to the first exit (trajectory index ``first``,
    -1 if none) is that close to the point.
    """
    road, trajectory = execution.road.points, execution.trajectory.points
    positions = trajectory if first < 0 else trajectory[: first + 1]
    at = nearest_indices(road, positions)
    offset = lateral_offsets(road, at, positions)  # left positive; the lane is [-5, 0] m
    margin = np.minimum(-offset, offset + LANE_WIDTH_M)
    point = np.full(len(road), np.nan)
    np.fmin.at(point, at, margin)
    return np.fmin.reduce(shifted(point, 0, WINDOW), axis=0)


def margin_inputs(margin: NDArray[np.float64]) -> NDArray[np.float64]:
    """The three new hazard inputs of one road, from its predicted margin at every point."""
    ahead = np.fmin.reduce(shifted(margin, 0, WINDOW), axis=0)
    behind = np.fmin.reduce(shifted(margin, -WINDOW, 0), axis=0)
    return np.column_stack([margin, ahead, behind])


def at_rows(
    per_road: dict[int, NDArray[np.float64]], road: NDArray[np.int64], point: NDArray[np.int64]
) -> NDArray[np.float64]:
    """The values ``per_road[road][point]`` of every row (one value or one row per point)."""
    roads = sorted(per_road)
    lengths = np.array([len(per_road[r]) for r in roads])
    start = np.zeros(max(roads) + 1, dtype=np.int64)
    start[roads] = np.concatenate([[0], np.cumsum(lengths)[:-1]])
    return np.concatenate([per_road[r] for r in roads])[start[road] + point]


def evaluate(
    name: str,
    distributions: Sequence[tuple[NDArray[np.float64], float]],
    ruled: Sequence[int | None],
    observed: NDArray[np.int64],
    rule: str,
    seeds: Sequence[int],
    saved: dict[str, NDArray[Any]],
) -> list[dict[str, Any]]:
    """Right decisions of one fixed model: only the threshold is chosen per fold."""
    n = len(observed)
    failing = observed != NO_OOB
    at_start = failing & (observed < START_LABELS)
    is_ruled = np.array([r is not None for r in ruled])
    road_p_fail = np.where(is_ruled, 1.0, [1.0 - p_pass for _, p_pass in distributions])
    rows = []
    for seed in seeds:
        answers = np.full(n, NO_OOB)
        for train, test in make_splits(n, "kfold", 5, 0.2, seed):
            kept = train[~is_ruled[train]]
            threshold = threshold_by(rule, road_p_fail[kept], failing[kept])
            for i in test:
                if ruled[i] is not None:
                    answers[i] = ruled[i]
                elif road_p_fail[i] >= threshold:
                    answers[i] = median_index(distributions[i][0])
        saved[f"{name}/{seed}/p_fail"], saved[f"{name}/{seed}/answers"] = road_p_fail, answers
        rows.append(
            {
                "variant": name,
                "seed": seed,
                **scores(answers, observed),
                "auc": auc(road_p_fail, failing),
                "start_found": int(np.sum(at_start & (answers != NO_OOB))),
                "false_alarms": int(np.sum(~failing & (answers != NO_OOB))),
            }
        )
    return rows


@click.command()
@click.option("--seeds", default=",".join(map(str, SEEDS)), show_default=True)
@click.option("--keep", default=0.1, show_default=True, help="Share of in-lane extra rows kept.")
@click.option(
    "--speed-roads", default=2000, show_default=True, help="Extra roads of the speed model."
)
@click.option(
    "--boost",
    "overrides",
    default="max_leaf_nodes=63,min_samples_leaf=100",
    show_default=True,
    help="The single hazard model's changes to path4_more_data.BOOST_SETTINGS.",
)
@click.option(
    "--ensemble/--no-ensemble",
    default=True,
    show_default=True,
    help="Also the mixed ensemble of path4_more_data.py (8 models), without and with margins.",
)
def main(seeds: str, keep: float, speed_roads: int, overrides: str, ensemble: bool) -> None:
    """Run the probe; see the module docstring."""
    from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

    oob_threshold, seed_list = 0.5, [int(s) for s in seeds.split(",")]
    data = Data.load(EXTRA, oob_threshold)
    print(data.describe(oob_threshold))
    executions, observed, extra = data.executions, data.observed, data.extra
    failing = observed != NO_OOB

    # The hazard inputs, as in path4_more_data.py --part boost --context.
    start = time.perf_counter()
    speed = fold_speed_model([], [], extra, np.flatnonzero(data.same), speed_roads, 0)
    probe = ContextProbe(Settings(seed=0, oob_threshold=oob_threshold))
    probe.speed = speed
    rows = ExtraRows.build(probe, extra, keep, 0)
    frenetic = np.char.find(extra.names.astype(str), "frenetic") >= 0
    chosen = np.flatnonzero(frenetic[rows.road])
    x, y, w = rows.x[chosen], rows.y[chosen], rows.w[chosen]
    road, point = rows.road[chosen], rows.point[chosen]
    del rows
    roads = np.unique(road)
    features = [probe.point_features(e.road.points) for e in executions]
    ruled = [probe.start_answer(e.road.points) for e in executions]
    print(
        f"   hazard rows: {len(y)} of {len(roads)} frenetic roads; "
        f"{time.perf_counter() - start:.0f} s",
        flush=True,
    )

    # 1. The margin target at every point of those roads, and at every hazard row.
    start = time.perf_counter()
    targets = {int(r): margin_target(extra.executions[r], int(extra.firsts[r])) for r in roads}
    target = at_rows(targets, road, point)
    known = ~np.isnan(target)
    print(
        f"   margin target: {known.mean():.1%} of the rows; mean {np.nanmean(target):.2f} m, "
        f"below 0.5 m in {np.mean(target[known] < 0.5):.1%}; "
        f"{time.perf_counter() - start:.0f} s",
        flush=True,
    )

    # 2. Cross-fitted margin models.
    start = time.perf_counter()
    group = np.random.default_rng([0, 2]).integers(0, GROUPS, len(extra))
    models = []
    for g in range(GROUPS):
        fit_rows = known & (group[road] != g)
        model = HistGradientBoostingRegressor(**MARGIN_SETTINGS, random_state=0)
        models.append(model.fit(x[fit_rows], target[fit_rows]))
        held = known & (group[road] == g)
        residual = target[held] - model.predict(x[held])
        r2 = 1.0 - residual.var() / target[held].var()
        print(f"   margin model {g + 1}/{GROUPS}: R² {r2:.3f} on its held-out roads", flush=True)

    # 3. Predicted margins at every point: extra roads by their own group's model, ours by all.
    predicted: dict[int, NDArray[np.float64]] = {}
    for g in range(GROUPS):
        mine = [int(r) for r in roads if group[r] == g]
        for block in range(0, len(mine), 500):
            part = mine[block : block + 500]
            inputs = [probe.point_features(extra.executions[r].road.points) for r in part]
            values = models[g].predict(np.vstack(inputs))
            bounds = np.cumsum([0] + [len(f) for f in inputs])
            for r, (a, b) in zip(part, pairwise(bounds), strict=True):
                predicted[r] = values[a:b]
    stacked = np.vstack(features)
    ours = np.mean([m.predict(stacked) for m in models], axis=0)
    bounds = np.cumsum([0] + [len(f) for f in features])
    own_margin = [ours[a:b] for a, b in pairwise(bounds)]
    print(f"   margins predicted everywhere; {time.perf_counter() - start:.0f} s", flush=True)

    # 4. The new inputs, at the hazard rows and at every point of our roads.
    extra_inputs = {r: margin_inputs(m) for r, m in predicted.items()}
    x_margin = np.hstack([x, at_rows(extra_inputs, road, point)])
    stacked_margin = np.hstack([stacked, np.vstack([margin_inputs(m) for m in own_margin])])

    # 5. The probe: the road's smallest predicted margin, as a score on its own.
    smallest = np.array([-m.min() for m in own_margin])
    print(f"   road's smallest predicted margin as a score: AUC {auc(smallest, failing):.4f}")

    # 6. Hazard models without and with the margin inputs, on the same rows: one model with
    #    --boost's settings, and the mixed ensemble of path4_more_data.py (--ensemble).
    full = np.arange(stacked.shape[1])
    plain = np.arange(SpeedHazard.point_features(probe, executions[0].road.points).shape[1])
    margins = np.arange(stacked.shape[1], stacked_margin.shape[1])
    single = boost_settings(overrides)
    print(f"   hazard boosting: {single}", flush=True)
    hazard_models = {
        "boost": [(single, full)],
        "boost +margins": [(single, np.concatenate([full, margins]))],
    }
    if ensemble:
        mixed = [(boost_settings(change), cols) for change in ENSEMBLE for cols in (plain, full)]
        hazard_models["mixed"] = mixed
        hazard_models["mixed +margins"] = [(s, np.concatenate([c, margins])) for s, c in mixed]
    results, saved = [], {}
    for name, members in hazard_models.items():
        start = time.perf_counter()
        logits = np.zeros(len(stacked))
        for settings, columns in members:
            # As path4_more_data.py's pre-trained models (fitted in the first fold of seed 42).
            booster = HistGradientBoostingClassifier(**settings, random_state=seed_list[0])
            booster.fit(x_margin[:, columns], y, sample_weight=w)
            logits += booster.decision_function(stacked_margin[:, columns])
        h = _sigmoid(logits / len(members))  # per-point hazards, members averaged in logit
        distributions = [first_oob_distribution(h[a:b]) for a, b in pairwise(bounds)]
        for rule in RULES:
            variant = name if rule == "calibrated" else f"{name} {rule}"
            results += evaluate(variant, distributions, ruled, observed, rule, seed_list, saved)
        print(f"   {name}: {time.perf_counter() - start:.0f} s", flush=True)
    chosen_names = list(dict.fromkeys(r["variant"] for r in results))
    save_results("path2_margins", oob_threshold, results, saved, observed, chosen_names)


if __name__ == "__main__":
    main()
