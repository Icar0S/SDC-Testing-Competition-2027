"""Path 7 experiment: a physics speed profile in the speed model.

The question (docs/status-and-roadmap.md, Path 7): ``speed_hazard`` predicts the
car's speed with numpy splines (R² 0.82 on unseen roads). Gradient boosting
predicts it better (0.85), and in Path 1 that made 0.9 more right pass/fail
decisions per 100 tests. Does a physics speed profile
(``tool/src/sdc_minimizer/physics_profile.py``), given to the splines as one
more input, do the same without scikit-learn?

Parts:

* ``--part defaults``: fit the profile on all SensoDat trajectories, from a
  neutral start, and print the values of ``SENSODAT_PROFILE``.
* ``--part speed``: speed R² on unseen roads (the folds of ``make eval-local``,
  5 seeds): overall, on the first 40 road points (where the car accelerates
  from rest) and on the rest of the road.
* ``--part hazard``: 5 seeds x 5 folds of ``speed_hazard`` with each speed
  model, compared in pairs on the same folds. It uses ``speed_hazard``'s
  pass/fail threshold as shipped, calibrated on the training roads (Path 5).
  ``--tuned-threshold`` tunes it for the most right decisions on the training
  roads instead, as ``speed_hazard`` did when this experiment was first run.

Speed models:

* ``splines``: ``speed_hazard`` as shipped (the profile is off by default);
* ``physics``: ``SpeedModel(physics=True)``. The splines get the profile as one
  more input, and ``Initialize`` refits the profile from ``SENSODAT_PROFILE``
  (100 profile evaluations);
* ``physics-fixed``: ``SENSODAT_PROFILE`` as it is, not refitted;
* ``physics-neutral``: the profile fitted on the training roads from a neutral
  start (600 evaluations), so nothing learned from the test roads can leak in;
* ``hgb``: scikit-learn gradient boosting on the splines' 18 inputs, the
  reference from Path 1 (needs ``uv run --with scikit-learn``).

Run from the repository root (needs the SensoDat cache, ``make sensodat-up``):

    uv run python experiments/path7_physics_speed.py --part defaults
    uv run --with scikit-learn python experiments/path7_physics_speed.py --part speed
    uv run --with scikit-learn python experiments/path7_physics_speed.py --part hazard
    uv run --with scikit-learn python experiments/path7_physics_speed.py --part hazard \\
        --tuned-threshold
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

from next_steps_probes import auc, scores
from path6_road_start import START_LABELS, run_variant

from evaluation.dataset import load_executions
from evaluation.ground_truth import observed_oob_indices
from evaluation.run_local import make_splits
from sdc_minimizer.config import Settings
from sdc_minimizer.domain import TestExecution
from sdc_minimizer.geometry import NO_OOB, cumulative_length, first_oob_position
from sdc_minimizer.physics_profile import SENSODAT_PROFILE, PhysicsProfile
from sdc_minimizer.speed_model import SpeedModel, SpeedSamples, speed_samples
from sdc_minimizer.strategies.curve_danger import CURVATURE_WINDOW, CurveDanger, find_curves
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

RESULTS = Path(__file__).resolve().parents[1] / "results" / "experiments"
SEEDS = (42, 43, 44, 45, 46)
#: A start that knows nothing about SensoDat: gentle limits, even smoothing.
NEUTRAL_PROFILE = PhysicsProfile(
    lateral=0.05, accel=0.02, brake=0.02, top=3.0, behind=5.0, ahead=5.0
)
FULL_BUDGET = 600
#: First step sizes of the restarts (on the logarithms of the parameters).
RESTART_STEPS = (0.5, 0.2, 0.1)
#: The car accelerates from rest over about the first 40 road points.
EARLY_POINTS = 40


# --- speed models ---------------------------------------------------------------------


def samples_as_pairs(samples: Sequence[SpeedSamples]) -> list[tuple[np.ndarray, np.ndarray]]:
    return [(s.at, s.speed) for s in samples]


class FixedPhysics(SpeedModel):
    """The SensoDat profile as it is, not refitted in ``Initialize``."""

    def __init__(self) -> None:
        super().__init__(physics=True)

    def fit_physics(self, kappas, lengths, samples):
        return SENSODAT_PROFILE


def fit_from(
    profile: PhysicsProfile, kappas, lengths, samples: Sequence[SpeedSamples]
) -> PhysicsProfile:
    """Fit the profile with restarts: Nelder-Mead can stall, a fresh simplex moves it on."""
    for step in RESTART_STEPS:
        profile = profile.fitted(kappas, lengths, samples_as_pairs(samples), FULL_BUDGET, step)
    return profile


class NeutralPhysics(SpeedModel):
    """The profile fitted on the training roads only, from a neutral start."""

    def __init__(self) -> None:
        super().__init__(physics=True)

    def fit_physics(self, kappas, lengths, samples):
        return fit_from(NEUTRAL_PROFILE, kappas, lengths, samples)


class GradientBoosting(SpeedModel):
    """scikit-learn gradient boosting on the splines' inputs (Path 1's reference)."""

    def __init__(self) -> None:
        super().__init__(physics=False)

    def fit(self, kappas, lengths, samples):
        from sklearn.ensemble import HistGradientBoostingRegressor

        self.model = None
        if sum(len(s.speed) for s in samples) < self.MIN_SAMPLES:
            return False
        roads = zip(kappas, lengths, samples, strict=True)
        x = np.vstack([self.inputs(kappa, s)[sample.at] for kappa, s, sample in roads])
        y = np.concatenate([sample.speed for sample in samples])
        regressor = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.1, random_state=0)
        self.model = regressor.fit(x, y)
        return True


SPEED_MODELS: dict[str, Callable[[], SpeedModel]] = {
    "splines": SpeedModel,
    "physics": lambda: SpeedModel(physics=True),
    "physics-fixed": FixedPhysics,
    "physics-neutral": NeutralPhysics,
    "hgb": GradientBoosting,
}


def with_speed_model(
    make: Callable[[], SpeedModel], tuned_threshold: bool = False
) -> Callable[[Settings], SpeedHazard]:
    """``speed_hazard`` with another speed model, and optionally a tuned threshold."""

    class Variant(SpeedHazard):
        def new_speed_model(self) -> SpeedModel:
            return make()

        def choose_threshold(self, p_fail, failing):
            if tuned_threshold:
                return CurveDanger.choose_threshold(self, p_fail, failing)
            return super().choose_threshold(p_fail, failing)

    return Variant


# --- data -----------------------------------------------------------------------------


def speed_data(
    executions: list[TestExecution], oob_threshold: float
) -> tuple[list[np.ndarray], list[np.ndarray], list[SpeedSamples]]:
    """Curvature, distance along the road and speed samples of every test, as speed_hazard."""
    kappas, lengths, samples = [], [], []
    for e in executions:
        points, trajectory = e.road.points, e.trajectory.points
        kappas.append(find_curves(points)[0])
        lengths.append(cumulative_length(points))
        first = first_oob_position(points, trajectory, oob_threshold)
        samples.append(speed_samples(points, trajectory, first))
    return kappas, lengths, samples


def r2(target: np.ndarray, prediction: np.ndarray) -> float:
    residual = np.sum((target - prediction) ** 2)
    return float(1.0 - residual / np.sum((target - target.mean()) ** 2))


# --- parts ----------------------------------------------------------------------------


def part_defaults(executions: list[TestExecution]) -> None:
    kappas, lengths, samples = speed_data(executions, 0.5)
    y = np.concatenate([s.speed for s in samples])

    def in_sample_r2(profile: PhysicsProfile) -> float:
        roads = zip(kappas, lengths, samples, strict=True)
        return r2(y, np.concatenate([profile.speed(k, s)[smp.at] for k, s, smp in roads]))

    # Nelder-Mead can stall: start from several points and restart each with a
    # fresh, larger simplex, then keep the best fit.
    starts = {
        "neutral": NEUTRAL_PROFILE,
        "even, wide": PhysicsProfile(0.05, 0.02, 0.02, 3.0, 10.0, 10.0),
        "ahead only": PhysicsProfile(0.05, 0.02, 0.02, 3.0, 1.0, 10.0),
    }
    print(f"{len(y)} samples; R^2 of the profile alone, in-sample:")
    best = None
    for name, profile in starts.items():
        start = time.perf_counter()
        profile = fit_from(profile, kappas, lengths, samples)
        fit = in_sample_r2(profile)
        print(
            f"   from {name:12s} {fit:.4f} in {time.perf_counter() - start:4.1f} s: "
            + ", ".join(f"{k}={v:.4g}" for k, v in vars(profile).items())
        )
        if best is None or fit > best[0]:
            best = (fit, profile)
    print(f"   SENSODAT_PROFILE (shipped): {in_sample_r2(SENSODAT_PROFILE):.4f}")
    values = ", ".join(f"{k}={v:.3g}" for k, v in vars(best[1]).items())
    print(f"best: PhysicsProfile({values})")


def part_speed(executions: list[TestExecution], seeds: Sequence[int], names: Sequence[str]) -> None:
    kappas, lengths, samples = speed_data(executions, 0.5)
    n = len(executions)
    y = np.concatenate([s.speed for s in samples])
    early = np.concatenate([s.at for s in samples]) < EARLY_POINTS
    road = np.concatenate([np.full(len(s.at), r) for r, s in enumerate(samples)])
    columns = [*names, "profile alone"]
    table: dict[str, list[tuple[float, float, float]]] = {c: [] for c in columns}
    seconds: dict[str, list[float]] = {c: [] for c in names}
    for seed in seeds:
        predicted = {c: np.zeros(len(y)) for c in columns}
        for train, test in make_splits(n, "kfold", 5, 0.2, seed):
            rows = np.isin(road, test)
            pick = lambda values, ids: [values[i] for i in ids]  # noqa: E731
            for name in names:
                model = SPEED_MODELS[name]()
                start = time.perf_counter()
                model.fit(pick(kappas, train), pick(lengths, train), pick(samples, train))
                seconds[name].append(time.perf_counter() - start)
                predicted[name][rows] = np.concatenate(
                    [model.predict(kappas[i], lengths[i])[samples[i].at] for i in test]
                )
                if name == "physics-neutral":
                    predicted["profile alone"][rows] = np.concatenate(
                        [model.physics.speed(kappas[i], lengths[i])[samples[i].at] for i in test]
                    )
        for c in columns:
            if c == "profile alone" and "physics-neutral" not in names:
                continue
            p = predicted[c]
            table[c].append((r2(y, p), r2(y[early], p[early]), r2(y[~early], p[~early])))
        print(f"   seed {seed} done", flush=True)

    print(f"\nSpeed R^2 on unseen roads, {len(y)} samples, mean +- sd over {len(seeds)} seeds:")
    print(f"   {'model':18s}{'all':>16s}{'first 40 points':>18s}{'the rest':>16s}{'fit (s)':>10s}")
    for c in columns:
        if not table[c]:
            continue
        values = np.array(table[c])
        line = f"   {c:18s}"
        for j, width in ((0, 16), (1, 18), (2, 16)):
            line += f"{values[:, j].mean():>{width - 8}.4f} +-{values[:, j].std():.4f}"
        line += f"{np.mean(seconds[c]):>10.2f}" if c in seconds else ""
        print(line)


def part_hazard(
    executions: list[TestExecution],
    seeds: Sequence[int],
    names: Sequence[str],
    oob_threshold: float,
    tuned_threshold: bool,
) -> None:
    observed = np.array(observed_oob_indices(executions, oob_threshold))
    failing = observed != NO_OOB
    at_start = failing & (observed < START_LABELS)
    print(f"{failing.sum()} failing at {oob_threshold:g}")
    rows, saved = [], {}
    for name in names:
        make = with_speed_model(SPEED_MODELS[name], tuned_threshold)
        for seed in seeds:
            start = time.perf_counter()
            p_fail, answers = run_variant(executions, make, seed, oob_threshold)
            seconds = time.perf_counter() - start
            saved[f"{name}/{seed}/p_fail"], saved[f"{name}/{seed}/answers"] = p_fail, answers
            rows.append(
                {
                    "variant": name,
                    "seed": seed,
                    **scores(answers, observed),
                    "auc": auc(p_fail, failing),
                    "start_found": int(np.sum(at_start & (answers != NO_OOB))),
                    "false_alarms": int(np.sum(~failing & (answers != NO_OOB))),
                    "seconds": seconds,
                }
            )
            print(f"   {name}, seed {seed}: {seconds:.0f} s", flush=True)

    RESULTS.mkdir(parents=True, exist_ok=True)
    stem = "path7_physics_speed" + ("_tuned" if tuned_threshold else "")
    stem += "" if oob_threshold == 0.5 else f"_oob{oob_threshold:g}"
    with (RESULTS / f"{stem}.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    np.savez(RESULTS / f"{stem}.npz", observed=observed, **saved)

    metrics = ("right", "auc", "found", "median", "within5", "within10", "exact", "false_alarms")
    print(f"\nMean of {len(seeds)} seeds (right, within5/10 and exact in %):")
    print("   " + f"{'variant':18s}" + "".join(f"{m:>13s}" for m in metrics))
    for name in names:
        mine = [r for r in rows if r["variant"] == name]
        line = f"   {name:18s}"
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
            ("median", 1, True),
        ):
            d = np.array(
                [(r[m] - base[r["seed"]][m]) * scale for r in rows if r["variant"] == name]
            )
            better = int(np.sum(d < 0)) if lower_is_better else int(np.sum(d > 0))
            parts.append(f"{m} {d.mean():+.3f} +-{d.std():.3f} ({better})")
        print(f"   {name:18s}" + "; ".join(parts))
    print(f"\nper-seed results: {RESULTS / f'{stem}.csv'}")


@click.command()
@click.option("--part", required=True, type=click.Choice(["defaults", "speed", "hazard"]))
@click.option("--variants", default=",".join(SPEED_MODELS), show_default=True)
@click.option("--seeds", default=",".join(map(str, SEEDS)), show_default=True)
@click.option("--oob-threshold", default=0.5, show_default=True, help="Share of the car outside.")
@click.option(
    "--tuned-threshold", is_flag=True, help="hazard: tune the threshold, as before Path 5."
)
def main(part: str, variants: str, seeds: str, oob_threshold: float, tuned_threshold: bool) -> None:
    """Run one part of the Path 7 experiment; see the module docstring."""
    names = [v for v in variants.split(",") if v]
    seed_list = [int(s) for s in seeds.split(",")]
    executions, source = load_executions()
    usable = all(len(e.road) >= 2 * CURVATURE_WINDOW + 1 for e in executions)
    print(f"{source}: {len(executions)} tests" + ("" if usable else " (some roads too short)"))
    if part == "defaults":
        part_defaults(executions)
    elif part == "speed":
        part_speed(executions, seed_list, names)
    else:
        part_hazard(executions, seed_list, names, oob_threshold, tuned_threshold)


if __name__ == "__main__":
    main()
