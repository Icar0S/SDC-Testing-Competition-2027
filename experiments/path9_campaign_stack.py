"""Path 9: toward a sure 80 %, the threshold rule and a model of the campaign itself.

The question (docs/status-and-roadmap.md, ranked step 2): conv_hazard makes
79.1 % right pass/fail decisions, and the best single threshold, chosen on all
866 of our roads, gives 80.3 %. Does a steadier threshold rule get that point?
And if not, what does?

Our 866 roads are never used to choose anything but what Initialize chooses:
the networks (Path 8) are fixed, and every rule or weight is fitted on the
training roads of each fold, then scored on the others.

Parts:

* ``--part rules``: threshold rules on the networks' P(fail), from the training
  roads of each fold: the calibration that ships, the best threshold on the
  training roads, rate matching, the Frenetic calibration's slope, a floor of
  failures the networks cannot see, a prior at the Frenetic calibration,
  smoothed and bagged best thresholds. On our roads, then on 20 Frenetic
  campaigns, where each campaign's own best threshold is the reference.
* ``--part stack``: what Initialize can add to the networks, on our roads:
  a point-level recalibration of their logits; their logit as one more input
  of speed_hazard; and ``conv_stack``, the road-level combination of their
  P(fail) with a speed_hazard fitted on the training roads. With the roads
  each one fixes and breaks against conv_hazard.
* ``--part campaigns``: ``conv_stack``'s combination on the 20 Frenetic
  campaigns, where the networks are at home: the out-of-group networks'
  P(fail), a speed_hazard fitted on each fold of the campaign.

Run from the repository root (needs Path 8's inputs and networks):

    uv run python experiments/path9_campaign_stack.py --part rules
    uv run python experiments/path9_campaign_stack.py --part stack
    uv run python experiments/path9_campaign_stack.py --part campaigns
"""

from __future__ import annotations

import csv
import sys
import time
from collections.abc import Callable, Sequence
from math import erf
from pathlib import Path

import click
import numpy as np
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from next_steps_probes import auc, scores
from path4_more_data import EXTRA, RESULTS, SEEDS, Data

from evaluation.dataset import load_executions
from evaluation.run_local import make_splits
from sdc_minimizer.config import Settings
from sdc_minimizer.geometry import NO_OOB, first_oob_road_index
from sdc_minimizer.strategies.conv_hazard import MIN_POINTS, ConvHazard
from sdc_minimizer.strategies.conv_stack import fit_stack, stack_inputs
from sdc_minimizer.strategies.curve_danger import (
    CURVATURE_WINDOW,
    _best_threshold,
    _sigmoid,
    calibrated_threshold,
    first_oob_distribution,
    fit_logistic,
    median_index,
)
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

#: Path 8's shipped run: the networks' logits on our roads ("own") and out of group ("oof").
RUN = RESULTS / "path8_net_ambiegen.npz"
INPUTS = RESULTS / "path8_inputs.npz"
SETTINGS = Settings(oob_threshold=0.5)
#: ``--part rules``: the threshold rules.
RULES = (
    "calibrated",
    "tuned",
    "rate",
    "Frenetic slope",
    "floor",
    "prior 200",
    "smooth 0.2",
    "bagged tuned",
)
#: ``--part stack``: the variants.
VARIANTS = ("conv_hazard", "recalibrated", "input of speed_hazard", "conv_stack")
#: Campaigns smaller than this are left out of ``--part rules`` and ``--part campaigns``.
MIN_CAMPAIGN = 500

Rule = Callable[[NDArray[np.float64], NDArray[np.bool_]], float]


def logit(p: NDArray[np.float64]) -> NDArray[np.float64]:
    p = np.clip(p, 1e-6, 1.0 - 1e-6)
    return np.log(p / (1.0 - p))


def p_fail_and_median(logits: NDArray, length: NDArray) -> tuple[NDArray, NDArray]:
    """P(fail) and the median answer of every road, from the networks' per-point logits."""
    p, median = np.zeros(len(length)), np.full(len(length), NO_OOB)
    for i, (row, n) in enumerate(zip(logits, length, strict=True)):
        p_first, p_pass = first_oob_distribution(_sigmoid(row[:n]))
        p[i], median[i] = 1.0 - p_pass, median_index(p_first)
    return p, median


def intercept_given_slope(z: NDArray, failing: NDArray, slope: float) -> float:
    """The maximum-likelihood ``a`` of ``sigmoid(a + slope * z)``."""
    a = 0.0
    for _ in range(100):
        q = _sigmoid(a + slope * z)
        step = float((q - failing).sum() / max(float((q * (1 - q)).sum()), 1e-9))
        a -= step
        if abs(step) < 1e-10:
            break
    return a


def floor_threshold(z: NDArray, failing: NDArray) -> float:
    """``P(fail) = c + (1 - c) sigmoid(a + b z)``: a share ``c`` of failures the networks miss.

    Fitted by EM; the threshold is where it reaches 0.5.
    """
    x = np.column_stack([np.ones_like(z), z])
    w = fit_logistic(x, failing.astype(float))
    c = 0.02
    for _ in range(200):
        s = _sigmoid(x @ w)
        unseen = np.where(failing, c / (c + (1 - c) * s), 0.0)
        c = float(unseen.mean())
        weight = np.where(failing, 1.0 - unseen, 1.0)
        before = w.copy()
        for _ in range(20):
            p = _sigmoid(x @ w)
            gradient = x.T @ (weight * (p - failing))
            hessian = (x * (weight * p * (1 - p))[:, None]).T @ x + 1e-9 * np.eye(2)
            w = w - np.linalg.solve(hessian, gradient)
        if np.abs(w - before).sum() < 1e-7:
            break
    if c >= 0.5 or not w[1] > 0:
        return calibrated_threshold(_sigmoid(z), failing)
    return float(_sigmoid(np.array((logit(np.array((0.5 - c) / (1 - c))) - w[0]) / w[1])))


def prior_threshold(z: NDArray, failing: NDArray, prior: NDArray, info: NDArray) -> float:
    """The calibration with a Gaussian prior at ``prior``, worth ``info`` (precision)."""
    x = np.column_stack([np.ones_like(z), z])
    w = prior.copy()
    for _ in range(50):
        p = _sigmoid(x @ w)
        step = np.linalg.solve(
            (x * (p * (1 - p))[:, None]).T @ x + info, x.T @ (p - failing) + info @ (w - prior)
        )
        w -= step
        if np.abs(step).max() < 1e-9:
            break
    return float(_sigmoid(np.array(-w[0] / w[1])))


def smoothed_threshold(z: NDArray, failing: NDArray, bandwidth: float) -> float:
    """The most right decisions, each road counted by a normal kernel around the threshold."""
    cdf = np.vectorize(lambda v: 0.5 * (1.0 + erf(v / 2**0.5)))
    grid = np.linspace(-3.0, 1.5, 451)
    right = [
        float((failing * cdf((z - t) / bandwidth) + ~failing * cdf((t - z) / bandwidth)).sum())
        for t in grid
    ]
    return float(_sigmoid(np.array(grid[int(np.argmax(right))])))


def make_rules(frenetic_p: NDArray, frenetic_failing: NDArray) -> dict[str, Rule]:
    """The rules of ``--part rules``; some start from the Frenetic roads' calibration."""
    zf = logit(frenetic_p)
    xf = np.column_stack([np.ones_like(zf), zf])
    calibration = fit_logistic(xf, frenetic_failing.astype(float))
    q = _sigmoid(xf @ calibration)
    info_per_road = (xf * (q * (1 - q))[:, None]).T @ xf / len(zf)
    rng = np.random.default_rng(0)

    def bagged(p: NDArray, f: NDArray) -> float:
        draws = [rng.integers(0, len(p), len(p)) for _ in range(100)]
        return float(
            _sigmoid(np.median([logit(np.array(_best_threshold(p[d], f[d]))) for d in draws]))
        )

    return {
        "calibrated": calibrated_threshold,
        "tuned": _best_threshold,
        "rate": lambda p, f: float(np.quantile(p, 1.0 - f.mean())),
        "Frenetic slope": lambda p, f: float(
            _sigmoid(np.array(-intercept_given_slope(logit(p), f, calibration[1]) / calibration[1]))
        ),
        "floor": lambda p, f: floor_threshold(logit(p), f),
        "prior 200": lambda p, f: prior_threshold(logit(p), f, calibration, 200 * info_per_road),
        "smooth 0.2": lambda p, f: smoothed_threshold(logit(p), f, 0.2),
        "bagged tuned": bagged,
    }


def load_networks() -> dict[str, NDArray]:
    """The shipped networks' P(fail) and median answer on our roads and the Frenetic ones."""
    run, inputs = np.load(RUN), np.load(INPUTS)
    p_own, median_own = p_fail_and_median(run["own"].mean(axis=0), inputs["own_length"])
    p_frenetic, _ = p_fail_and_median(run["oof"], inputs["length"])
    return {
        "p_own": p_own,
        "median_own": median_own,
        "observed": inputs["observed"],
        "is_ruled": inputs["is_ruled"],
        "ruled": inputs["ruled"],
        "p_frenetic": p_frenetic,
        "frenetic_failing": inputs["label"] != NO_OOB,
        "collection": inputs["collection"],
    }


def campaigns_of(collection: NDArray) -> list[str]:
    names = sorted(set(collection.tolist()))
    return [c for c in names if (collection == c).sum() >= MIN_CAMPAIGN]


# --- rules ----------------------------------------------------------------------------


def part_rules(seeds: Sequence[int]) -> None:
    d = load_networks()
    p, failing, is_ruled = d["p_own"], d["observed"] != NO_OOB, d["is_ruled"]
    n, kept = len(p), ~d["is_ruled"]
    rules = make_rules(d["p_frenetic"], d["frenetic_failing"])

    def right_with(threshold: float, idx: NDArray) -> NDArray:
        answers = np.where(is_ruled[idx], d["ruled"][idx], NO_OOB)
        flagged = ~is_ruled[idx] & (p[idx] >= threshold)
        answers[flagged] = d["median_own"][idx][flagged]
        return (answers != NO_OOB) == failing[idx]

    every = np.arange(n)
    best = _best_threshold(p[kept], failing[kept])
    print(
        f"Our roads: the best single threshold on all of them, {best:.3f}, gives "
        f"{right_with(best, every).mean():.2%}; a fixed threshold gives:"
    )
    print(
        "  "
        + "  ".join(
            f"{t:.2f}: {right_with(t, every).mean():.1%}" for t in np.arange(0.2, 0.52, 0.04)
        )
    )
    print(f"\n{'rule':16s} {'right':>7s} {'min':>7s} {'max':>7s} {'threshold':>9s} {'sd':>6s}")
    for name, rule in rules.items():
        rights, thresholds = [], []
        for seed in seeds:
            right = np.zeros(n, dtype=bool)
            for train, test in make_splits(n, "kfold", 5, 0.2, seed):
                t = rule(p[train[kept[train]]], failing[train[kept[train]]])
                thresholds.append(t)
                right[test] = right_with(t, test)
            rights.append(right.mean())
        print(
            f"{name:16s} {np.mean(rights):7.2%} {min(rights):7.2%} {max(rights):7.2%} "
            f"{np.mean(thresholds):9.3f} {np.std(thresholds):6.3f}",
            flush=True,
        )

    print(f"\nThe Frenetic campaigns (seeds {list(seeds)}), the networks out of group:")
    pf, ff, collection = d["p_frenetic"], d["frenetic_failing"], d["collection"]
    table: dict[str, list[float]] = {name: [] for name in ["own best", *rules]}
    for c in campaigns_of(collection):
        m = collection == c
        pc, fc = pf[m], ff[m]
        table["own best"].append(float(np.mean((pc >= _best_threshold(pc, fc)) == fc)))
        for name, rule in rules.items():
            rights = []
            for seed in seeds:
                predicted = np.zeros(len(pc), dtype=bool)
                for train, test in make_splits(len(pc), "kfold", 5, 0.2, seed):
                    predicted[test] = pc[test] >= rule(pc[train], fc[train])
                rights.append(np.mean(predicted == fc))
            table[name].append(float(np.mean(rights)))
        print(
            f"  {c:24s} own best {table['own best'][-1]:.2%}, calibrated "
            f"{table['calibrated'][-1]:.2%}",
            flush=True,
        )
    base = np.array(table["calibrated"])
    print(f"\n{len(base)} campaigns, mean right decisions:")
    for name, values in table.items():
        v = np.array(values)
        print(
            f"  {name:16s} {v.mean():.2%}  vs calibrated {np.mean(v - base):+.2%} "
            f"(better in {int((v > base).sum())}, worse in {int((v < base).sum())})"
        )


# --- stack ----------------------------------------------------------------------------


def part_stack(seeds: Sequence[int]) -> None:
    executions, source = load_executions()
    n = len(executions)
    print(f"{n} tests from {source}", flush=True)
    labels = np.array(
        [first_oob_road_index(e.road.points, e.trajectory.points, 0.5) for e in executions]
    )
    failing = labels != NO_OOB
    conv = ConvHazard(SETTINGS)
    ruled = [conv.start_answer(e.road.points) for e in executions]
    is_ruled = np.array([r is not None for r in ruled])
    usable = ~is_ruled & np.array([len(e.road) >= MIN_POINTS for e in executions])
    start = time.perf_counter()
    logits = {}
    for e in executions:
        if len(e.road) >= MIN_POINTS:
            logits[np.asarray(e.road.points).tobytes()] = conv.model.networks.logits(
                conv.point_features(e.road.points)
            ).astype(np.float64)
    conv_logit = [logits.get(np.asarray(e.road.points).tobytes()) for e in executions]
    print(f"the networks on every road: {time.perf_counter() - start:.0f} s", flush=True)

    def distribution(hazard: NDArray) -> tuple[float, int]:
        p_first, p_pass = first_oob_distribution(hazard)
        return 1.0 - p_pass, median_index(p_first)

    conv_p, conv_median = np.zeros(n), np.full(n, NO_OOB)
    for i in np.flatnonzero(usable):
        conv_p[i], conv_median[i] = distribution(_sigmoid(conv_logit[i]))

    class LogitInput(SpeedHazard):
        """speed_hazard with the networks' logit as one more input at every point."""

        def point_features(self, points: NDArray) -> NDArray:
            z = logits[np.asarray(points).tobytes()]
            return np.hstack([super().point_features(points), z[:, None]])

    def decide(p: NDArray, median: NDArray, threshold: float, test: NDArray, out: NDArray) -> None:
        for i in test:
            if is_ruled[i]:
                out[i] = ruled[i]
            elif usable[i] and p[i] >= threshold:
                out[i] = median[i]

    rows: dict[str, list[dict[str, float]]] = {v: [] for v in VARIANTS}
    for seed in seeds:
        start = time.perf_counter()
        answers = {v: np.full(n, NO_OOB) for v in VARIANTS}
        p_of = {v: np.zeros(n) for v in VARIANTS}
        for train, test in make_splits(n, "kfold", 5, 0.2, seed):
            tr, te = train[usable[train]], test[usable[test]]
            both = np.concatenate([tr, te])
            # conv_hazard: the networks, the calibrated threshold
            p_of["conv_hazard"][test] = conv_p[test]
            decide(
                conv_p,
                conv_median,
                calibrated_threshold(conv_p[tr], failing[tr]),
                test,
                answers["conv_hazard"],
            )
            # recalibrated: sigmoid(a + b * logit) at every point
            xs, ys = [], []
            for i in tr:
                last = len(conv_logit[i]) - 1 if labels[i] == NO_OOB else labels[i]
                xs.append(conv_logit[i][: last + 1])
                ys.append(np.arange(last + 1) == labels[i])
            x, y = np.concatenate(xs), np.concatenate(ys).astype(float)
            a, b = fit_logistic(np.column_stack([np.ones_like(x), x]), y)
            rp, rm = np.zeros(n), np.full(n, NO_OOB)
            for i in both:
                rp[i], rm[i] = distribution(_sigmoid(a + b * conv_logit[i]))
            p_of["recalibrated"][test] = rp[test]
            decide(rp, rm, calibrated_threshold(rp[tr], failing[tr]), test, answers["recalibrated"])
            # input of speed_hazard
            model = LogitInput(SETTINGS)
            model.fit([executions[i] for i in train])
            sp, sm = np.zeros(n), np.full(n, NO_OOB)
            for i in both:
                sp[i], sm[i] = distribution(model.hazard(executions[i].road.points))
            p_of["input of speed_hazard"][test] = sp[test]
            decide(sp, sm, model.decision_threshold, test, answers["input of speed_hazard"])
            # conv_stack: the tool's combination with a local speed_hazard
            local = SpeedHazard(SETTINGS)
            local.fit([executions[i] for i in train])
            lp = np.zeros(n)
            for i in both:
                lp[i] = distribution(local.hazard(executions[i].road.points))[0]
            weights = fit_stack(conv_p[tr], lp[tr], failing[tr])
            if weights is None:
                q, threshold = conv_p, calibrated_threshold(conv_p[tr], failing[tr])
            else:
                q = _sigmoid(stack_inputs(conv_p, lp) @ weights)
                threshold = calibrated_threshold(q[tr], failing[tr])
            p_of["conv_stack"][test] = q[test]
            decide(q, conv_median, threshold, test, answers["conv_stack"])
        base = (answers["conv_hazard"] != NO_OOB) == failing
        line = []
        for v in VARIANTS:
            right = (answers[v] != NO_OOB) == failing
            rows[v].append(
                {"variant": v, "seed": seed}
                | scores(answers[v], labels)
                | {
                    "auc": auc(np.where(is_ruled, 1.0, p_of[v]), failing),
                    "fixed": float((right & ~base).sum()),
                    "broke": float((~right & base).sum()),
                }
            )
            line.append(f"{v} {right.mean():.2%}")
        print(f"seed {seed} ({time.perf_counter() - start:.0f} s): " + ", ".join(line), flush=True)

    every_row = [row for v in VARIANTS for row in rows[v]]
    path = RESULTS / "path9_stack.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(every_row[0]))
        writer.writeheader()
        writer.writerows(every_row)
    print(f"   one row per seed and variant -> {path}")

    print(
        f"\n{'variant':22s} {'right':>7s} {'min':>7s} {'max':>7s} {'AUC':>6s} {'median':>6s} "
        f"{'found':>6s} {'+-5':>6s} {'fixed':>6s} {'broke':>6s}"
    )
    for v in VARIANTS:
        r = rows[v]
        right = [x["right"] for x in r]

        def mean(key: str, r: list[dict[str, float]] = r) -> float:
            return float(np.mean([x[key] for x in r]))

        print(
            f"{v:22s} {np.mean(right):7.2%} {min(right):7.2%} {max(right):7.2%} "
            f"{mean('auc'):6.3f} {mean('median'):6.1f} {mean('found'):6.0f} "
            f"{mean('within5'):6.1%} {mean('fixed'):6.1f} {mean('broke'):6.1f}"
        )


# --- campaigns ------------------------------------------------------------------------


def part_campaigns(seed: int) -> None:
    start = time.perf_counter()
    data = Data.load(EXTRA, 0.5)
    extra = data.extra
    frenetic = np.char.find(extra.names.astype(str), "frenetic") >= 0
    kept = np.flatnonzero(
        frenetic
        & ~extra.at_start
        & np.array([len(e.road) >= 2 * CURVATURE_WINDOW + 1 for e in extra.executions])
    )
    d = load_networks()
    if (
        len(kept) != len(d["p_frenetic"])
        or (extra.names[kept].astype(str) != d["collection"]).any()
    ):
        raise click.ClickException(
            "the Frenetic roads differ from Path 8's: rerun its --part inputs"
        )
    print(f"{len(kept)} Frenetic roads: {time.perf_counter() - start:.0f} s", flush=True)
    rows = []
    for c in campaigns_of(d["collection"]):
        m = np.flatnonzero(d["collection"] == c)
        executions = [extra.executions[kept[i]] for i in m]
        p, failing = d["p_frenetic"][m], d["frenetic_failing"][m]
        conv = np.zeros(len(m), dtype=bool)
        stacked = np.zeros(len(m), dtype=bool)
        q_out = np.zeros(len(m))
        for train, test in make_splits(len(m), "kfold", 5, 0.2, seed):
            conv[test] = p[test] >= calibrated_threshold(p[train], failing[train])
            local = SpeedHazard(SETTINGS)
            local.fit([executions[i] for i in train])
            lp = np.array(
                [1.0 - first_oob_distribution(local.hazard(e.road.points))[1] for e in executions]
            )
            weights = fit_stack(p[train], lp[train], failing[train])
            q = p if weights is None else _sigmoid(stack_inputs(p, lp) @ weights)
            q_out[test] = q[test]
            stacked[test] = q[test] >= calibrated_threshold(q[train], failing[train])
        rows.append(
            (
                np.mean(conv == failing),
                np.mean(stacked == failing),
                auc(p, failing),
                auc(q_out, failing),
            )
        )
        print(
            f"  {c:24s} conv_hazard {rows[-1][0]:.2%}, conv_stack {rows[-1][1]:.2%} "
            f"({rows[-1][1] - rows[-1][0]:+.2%}); AUC {rows[-1][2]:.3f} -> {rows[-1][3]:.3f}",
            flush=True,
        )
    a = np.array(rows)
    difference = a[:, 1] - a[:, 0]
    print(
        f"\n{len(a)} campaigns: conv_hazard {a[:, 0].mean():.2%}, conv_stack {a[:, 1].mean():.2%}, "
        f"difference {difference.mean():+.2%} (sd {difference.std():.2%}; better in "
        f"{int((difference > 0).sum())}, worse in {int((difference < 0).sum())})"
    )


@click.command()
@click.option("--part", type=click.Choice(["rules", "stack", "campaigns"]), required=True)
@click.option("--seeds", default=",".join(map(str, SEEDS)), show_default=True)
def main(part: str, seeds: str) -> None:
    """Run one part of Path 9; see the module docstring."""
    seed_list = [int(s) for s in seeds.split(",")]
    if part == "rules":
        part_rules(seed_list)
    elif part == "stack":
        part_stack(seed_list)
    else:
        part_campaigns(seed_list[0])


if __name__ == "__main__":
    main()
