import numpy as np
import pytest

from sdc_minimizer.geometry import cumulative_length, menger_curvature
from sdc_minimizer.physics_profile import (
    SENSODAT_PROFILE,
    PhysicsProfile,
    nelder_mead,
    smoothing_matrix,
)
from sdc_minimizer.samples import straight_road, turning_road

PROFILE = PhysicsProfile(lateral=0.1, accel=0.05, brake=0.07, top=2.5, behind=6.0, ahead=2.0)


def shape(points):
    return menger_curvature(points, 3), cumulative_length(points)


def wiggly_road(seed, n=120):
    """A random road: random bends, uneven point spacing."""
    rng = np.random.default_rng(seed)
    heading = np.cumsum(rng.normal(0.0, 0.06, n - 1))
    step = rng.uniform(0.6, 1.5, n - 1)[:, None] * np.column_stack(
        [np.cos(heading), np.sin(heading)]
    )
    return np.vstack([np.zeros(2), np.cumsum(step, axis=0)])


def loop_profile(profile, kappa, s):
    """The textbook version: a speed limit, then a forward and a backward pass, point by point."""
    curvature = smoothing_matrix(len(kappa), profile.behind, profile.ahead) @ np.abs(kappa)
    limit = np.minimum(profile.top, np.sqrt(profile.lateral / np.maximum(curvature, 1e-9)))
    v = np.zeros(len(kappa))  # from rest at the first point
    for i in range(1, len(v)):
        v[i] = min(limit[i], np.sqrt(v[i - 1] ** 2 + 2 * profile.accel * (s[i] - s[i - 1])))
    for i in range(len(v) - 2, -1, -1):
        v[i] = min(v[i], np.sqrt(v[i + 1] ** 2 + 2 * profile.brake * (s[i + 1] - s[i])))
    return v


@pytest.mark.parametrize("seed", range(5))
def test_running_minima_equal_the_point_by_point_passes(seed):
    kappa, s = shape(wiggly_road(seed))
    assert PROFILE.speed(kappa, s) == pytest.approx(loop_profile(PROFILE, kappa, s), abs=1e-9)


def test_several_roads_at_once_equal_one_by_one():
    roads = [shape(wiggly_road(seed)) for seed in range(3)]
    together = PROFILE.speed(np.vstack([k for k, _ in roads]), np.vstack([s for _, s in roads]))
    for row, (kappa, s) in zip(together, roads, strict=True):
        assert row == pytest.approx(PROFILE.speed(kappa, s))


def test_on_a_straight_the_car_accelerates_from_rest_to_its_top_speed():
    kappa, s = shape(straight_road(n_points=200, spacing=0.5).points)
    expected = np.minimum(PROFILE.top, np.sqrt(2 * PROFILE.accel * s))
    assert PROFILE.speed(kappa, s) == pytest.approx(expected)


def test_the_car_brakes_before_a_curve_and_takes_it_slowly():
    points = turning_road(n_straight=80, radius=10.0, angle_deg=90.0).points
    kappa, s = shape(points)
    speed = PROFILE.speed(kappa, s)
    straight = np.minimum(PROFILE.top, np.sqrt(2 * PROFILE.accel * s))
    arc = np.abs(kappa) > 0.05
    first = int(np.argmax(arc))
    assert speed[first - 10] < straight[first - 10]  # braking starts before the curve
    assert speed[arc].max() < 0.7 * PROFILE.top  # slow in the curve
    # Never faster than the limit of the smoothed curvature ...
    smoothed = smoothing_matrix(len(kappa), PROFILE.behind, PROFILE.ahead) @ np.abs(kappa)
    assert (speed <= np.sqrt(PROFILE.lateral / np.maximum(smoothed, 1e-9)) + 1e-9).all()
    # ... and no faster changes than the acceleration and braking limits allow.
    gained = np.diff(speed**2) / np.diff(s)
    assert gained.max() <= 2 * PROFILE.accel + 1e-9
    assert gained.min() >= -2 * PROFILE.brake - 1e-9


def test_smoothing_rows_sum_to_one_and_lean_backwards():
    matrix = smoothing_matrix(30, 6.0, 2.0)
    assert matrix.sum(axis=1) == pytest.approx(np.ones(30))
    middle = matrix[15]
    assert middle[15 - 4] > middle[15 + 4]  # the wider side is behind the point


def test_fitting_finds_the_profile_behind_the_samples():
    roads = [shape(wiggly_road(seed, n=150)) for seed in range(8)]
    kappas, lengths = [k for k, _ in roads], [s for _, s in roads]
    rng = np.random.default_rng(1)
    samples = []
    for kappa, s in roads:
        at = np.sort(rng.choice(len(kappa), 60, replace=False))
        samples.append((at, PROFILE.speed(kappa, s)[at]))

    def error(profile):
        return sum(
            float(np.sum((profile.speed(k, s)[at] - v) ** 2))
            for k, s, (at, v) in zip(kappas, lengths, samples, strict=True)
        )

    fitted = SENSODAT_PROFILE.fitted(kappas, lengths, samples, max_evaluations=600)
    assert error(fitted) < 0.01 * error(SENSODAT_PROFILE)
    # Starting from the answer, the search never makes the fit worse.
    assert error(PROFILE.fitted(kappas, lengths, samples, max_evaluations=30)) <= error(PROFILE)
    assert PROFILE.fitted(kappas, lengths, [(np.zeros(0, int), np.zeros(0))] * 8, 30) == PROFILE


def test_nelder_mead_finds_the_minimum_of_a_curved_valley():
    def rosenbrock(x):
        return float((1 - x[0]) ** 2 + 100 * (x[1] - x[0] ** 2) ** 2)

    best = nelder_mead(
        rosenbrock, np.array([-1.2, 1.0]), 0.5, max_evaluations=2000, tolerance=1e-14
    )
    assert best == pytest.approx([1.0, 1.0], abs=1e-3)
    start = np.array([3.0, -2.0])
    assert rosenbrock(nelder_mead(rosenbrock, start, 0.5, max_evaluations=5)) <= rosenbrock(start)
