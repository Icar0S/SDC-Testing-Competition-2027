import numpy as np
import pytest

from sdc_minimizer.config import Settings
from sdc_minimizer.domain import Road, TestExecution, Trajectory
from sdc_minimizer.geometry import first_oob_road_index
from sdc_minimizer.samples import (
    driven_trajectory,
    example_executions,
    straight_road,
    turning_road,
)
from sdc_minimizer.strategies import (
    STRATEGIES,
    UnknownStrategyError,
    available_strategies,
    create_strategy,
)
from sdc_minimizer.strategies.curve_danger import (
    FEATURE_NAMES,
    _best_threshold,
    calibrated_threshold,
    find_curves,
    first_oob_distribution,
    median_index,
    point_features,
)
from sdc_minimizer.strategies.max_curvature import MaxCurvature, _best_f1_threshold
from sdc_minimizer.strategies.speed_hazard import hazard_inputs

ROADS = [
    straight_road(),
    turning_road(radius=10.0),
    turning_road(radius=60.0),
    Road("three-points", [(0, 0), (1, 0), (2, 1)]),
    Road("empty", []),
]


def assert_valid(index, road):
    assert isinstance(index, int)
    assert -1 <= index <= len(road) - 1 or (len(road) == 0 and index == -1)


def test_registry_keys_match_class_names_and_have_descriptions():
    assert set(available_strategies()) == {
        "never_fails",
        "random_point",
        "max_curvature",
        "curve_danger",
        "speed_hazard",
        "conv_hazard",
        "conv_stack",
    }
    for name, cls in STRATEGIES.items():
        assert cls.name == name
        assert cls.description


def test_unknown_strategy_lists_the_choices():
    with pytest.raises(UnknownStrategyError, match="max_curvature"):
        create_strategy("does_not_exist")


@pytest.mark.parametrize("name", available_strategies())
@pytest.mark.parametrize("fit", [False, True], ids=["untrained", "trained"])
def test_every_strategy_returns_a_valid_index(name, fit):
    strategy = create_strategy(name, Settings(seed=1))
    if fit:
        strategy.fit(example_executions())
    for road in ROADS:
        assert_valid(strategy.predict(road), road)


@pytest.mark.parametrize("name", available_strategies())
def test_fit_accepts_an_empty_training_set(name):
    strategy = create_strategy(name)
    strategy.fit([])
    assert_valid(strategy.predict(ROADS[1]), ROADS[1])


def test_never_fails_always_answers_minus_one():
    strategy = create_strategy("never_fails")
    assert {strategy.predict(road) for road in ROADS} == {-1}


def test_random_point_is_reproducible_with_a_seed():
    road = straight_road()
    first = create_strategy("random_point", Settings(seed=7))
    second = create_strategy("random_point", Settings(seed=7))
    assert [first.predict(road) for _ in range(20)] == [second.predict(road) for _ in range(20)]


def test_max_curvature_untrained_flags_sharp_turns_only():
    strategy = MaxCurvature()
    sharp = turning_road(n_straight=30, radius=10.0)
    assert 30 <= strategy.predict(sharp) < len(sharp)  # somewhere on the arc
    assert strategy.predict(turning_road(radius=60.0)) == -1
    assert strategy.predict(straight_road()) == -1


def _execution_leaving_at(road, index):
    """A one-sample trajectory 3 m left of the centre line at ``road.points[index]``."""
    direction = road.points[index + 1] - road.points[index]
    left = np.array([-direction[1], direction[0]]) / np.linalg.norm(direction)
    return TestExecution(road, Trajectory([road.points[index] + 3.0 * left]), has_failed=True)


def _execution_passing(road):
    return TestExecution(road, Trajectory([(5.0, -2.5)]), has_failed=False)


def test_max_curvature_fit_learns_offset_and_threshold():
    strategy = MaxCurvature()
    sharp = [turning_road(n_straight=n, radius=9.0, test_id=f"sharp{n}") for n in (20, 30, 40)]
    gentle = [turning_road(n_straight=n, radius=40.0, test_id=f"gentle{n}") for n in (20, 30)]
    peaks = [strategy._sharpest_turn(road)[0] for road in sharp]
    training = [_execution_leaving_at(r, p + 4) for r, p in zip(sharp, peaks, strict=True)]
    training += [_execution_passing(road) for road in gentle]

    strategy.fit(training)

    assert strategy.index_offset == 4
    assert 8.9 < strategy.threshold_radius_m < 40.0  # between the sharp and gentle radii
    assert strategy.predict(sharp[0]) == peaks[0] + 4
    assert strategy.predict(gentle[0]) == -1


def test_best_f1_threshold_separates_scores_and_keeps_ties_together():
    scores = np.array([0.1, 0.2, 0.3, 0.4])
    assert _best_f1_threshold(scores, np.array([False, False, True, True])) == 0.3
    tied = np.array([0.5, 0.5, 0.1])
    assert _best_f1_threshold(tied, np.array([True, False, False])) == 0.5


def test_curve_danger_finds_one_left_curve_and_no_curve_on_a_straight():
    _, curves = find_curves(turning_road(n_straight=30, radius=10.0, angle_deg=90.0).points)
    assert len(curves) == 1
    curve = curves[0]
    assert curve.direction == 1  # left turn
    assert 27 <= curve.start <= 32
    assert 8.0 < curve.min_radius_m < 12.0
    assert 60.0 < curve.turn_deg < 100.0
    assert find_curves(straight_road().points)[1] == []
    assert point_features(straight_road().points)[:, 0].sum() == 0  # never "in a curve"


def test_curve_danger_untrained_uses_its_builtin_model():
    strategy = create_strategy("curve_danger")
    assert strategy.is_trained
    # The sample roads are short and gentle by SensoDat standards: no failure.
    assert {strategy.predict(road) for road in ROADS} == {-1}
    assert strategy.hazard(turning_road(radius=10.0).points).shape == (
        len(turning_road(radius=10.0)),
    )


def _sharp_exits_and_gentle_passes():
    """Training set: the car leaves sharp curves at their exit and passes gentle ones.

    The trajectories have one sample each: too few to fit a speed model.
    """
    sharp = [turning_road(n_straight=n, radius=8.0, test_id=f"sharp{n}") for n in range(20, 44, 2)]
    gentle = [turning_road(n_straight=n, radius=50.0, test_id=f"gentle{n}") for n in (20, 30, 40)]
    exits = [find_curves(road.points)[1][0].end for road in sharp]
    training = [_execution_leaving_at(r, e) for r, e in zip(sharp, exits, strict=True)]
    training += [_execution_passing(road) for road in gentle]
    return sharp, gentle, exits, training


def test_curve_danger_learns_that_sharp_curves_fail_near_their_exit():
    sharp, gentle, exits, training = _sharp_exits_and_gentle_passes()
    strategy = create_strategy("curve_danger")
    strategy.fit(training)

    assert strategy.predict(gentle[0]) == -1
    # The median of the exit distribution: at the exit or one point before it.
    assert exits[0] - 1 <= strategy.predict(sharp[0]) <= exits[0]


def test_speed_hazard_untrained_is_curve_danger():
    speed_hazard, curve_danger = create_strategy("speed_hazard"), create_strategy("curve_danger")
    assert not speed_hazard.speed.is_fitted
    for road in ROADS:
        assert speed_hazard.predict(road) == curve_danger.predict(road)
    points = turning_road(radius=10.0).points
    assert speed_hazard.hazard(points) == pytest.approx(curve_danger.hazard(points))


def test_speed_hazard_without_enough_trajectory_samples_is_curve_danger():
    sharp, gentle, _, training = _sharp_exits_and_gentle_passes()
    speed_hazard, curve_danger = create_strategy("speed_hazard"), create_strategy("curve_danger")
    speed_hazard.fit(training)
    curve_danger.fit(training)

    assert not speed_hazard.speed.is_fitted
    assert speed_hazard.weights == pytest.approx(curve_danger.weights)
    # Without speed inputs it keeps curve_danger's tuned threshold.
    assert speed_hazard.decision_threshold == curve_danger.decision_threshold
    for road in (sharp[0], gentle[0]):
        assert speed_hazard.predict(road) == curve_danger.predict(road)


def test_speed_hazard_inputs_are_zero_on_a_straight_except_the_speed():
    road = straight_road()
    kappa, curves = find_curves(road.points)
    inputs = hazard_inputs(kappa, curves, np.full(len(road), 1.2))
    assert inputs.shape == (len(road), 10)  # C: 3, S: 3, E: 4
    assert inputs[:, 3].tolist() == [1.2] * len(road)  # the predicted speed
    assert not np.delete(inputs, [3, 5], axis=1).any()  # 5: the fastest speed before
    assert hazard_inputs(kappa, curves, np.ones(len(road)), ("S",)).shape == (len(road), 3)


def test_speed_hazard_learns_from_full_trajectories():
    # The car slows down in curves and leaves sharp ones on the outside, 4
    # points after their start; it passes gentle curves.
    sharp = [
        turning_road(n_straight=n, radius=8.0, angle_deg=180.0, test_id=f"sharp{n}")
        for n in range(20, 44, 2)
    ]
    gentle = [turning_road(n_straight=n, radius=60.0, test_id=f"gentle{n}") for n in (20, 30, 40)]
    training = [
        TestExecution(
            r, driven_trajectory(r, leave_at=find_curves(r.points)[1][0].start + 4), has_failed=True
        )
        for r in sharp
    ]
    training += [TestExecution(r, driven_trajectory(r), has_failed=False) for r in gentle]

    strategy = create_strategy("speed_hazard")
    strategy.fit(training)

    assert strategy.speed.is_fitted
    # The threshold is calibrated on the training roads' P(fail), not tuned.
    p_fail = np.array(
        [1 - first_oob_distribution(strategy.hazard(e.road.points))[1] for e in training]
    )
    failing = np.array(
        [first_oob_road_index(e.road.points, e.trajectory.points) != -1 for e in training]
    )
    assert strategy.decision_threshold == pytest.approx(calibrated_threshold(p_fail, failing))
    assert strategy.decision_threshold != pytest.approx(_best_threshold(p_fail, failing))
    assert strategy.point_features(sharp[0].points).shape == (
        len(sharp[0]),
        len(FEATURE_NAMES) + 11,  # C: 3, S: 3, E: 4, R: 1
    )
    assert strategy.predict(gentle[0]) == -1
    truth = first_oob_road_index(sharp[0].points, training[0].trajectory.points)
    assert truth != -1
    assert abs(strategy.predict(sharp[0]) - truth) <= 2


def test_best_threshold_makes_the_most_right_pass_fail_decisions():
    p_fail = np.array([0.9, 0.8, 0.3, 0.1])
    # The two riskiest roads fail: predict a failure from 0.8 up.
    assert _best_threshold(p_fail, np.array([True, True, False, False])) == 0.8
    # Only the riskiest fails: stop there, the next would be a wrong alarm.
    assert _best_threshold(p_fail, np.array([True, False, False, False])) == 0.9
    # Nothing fails: always answer -1.
    assert _best_threshold(p_fail, np.zeros(4, dtype=bool)) == float("inf")


def test_calibrated_threshold_is_where_the_roads_fail_half_of_the_time():
    rng = np.random.default_rng(0)
    p_fail = rng.uniform(0.01, 0.99, 5000)
    log_odds = np.log(p_fail / (1 - p_fail))
    # Honest probabilities: the roads fail half of the time at P(fail) = 0.5.
    honest = rng.uniform(size=p_fail.size) < p_fail
    assert calibrated_threshold(p_fail, honest) == pytest.approx(0.5, abs=0.02)
    # Probabilities too low by 0.4 in log-odds: half of the roads fail at sigmoid(-0.4) = 0.40.
    too_low = rng.uniform(size=p_fail.size) < 1 / (1 + np.exp(-(log_odds + 0.4)))
    assert calibrated_threshold(p_fail, too_low) == pytest.approx(0.401, abs=0.02)
    # No failures, or P(fail) ranking the roads backwards: always -1, as _best_threshold.
    p = np.array([0.9, 0.8, 0.3, 0.1])
    assert calibrated_threshold(p, np.zeros(4, dtype=bool)) == float("inf")
    assert calibrated_threshold(p, np.array([False, False, True, True])) == float("inf")
    # Separable roads: a threshold between the passing and the failing ones.
    assert 0.3 < calibrated_threshold(p, np.array([True, True, False, False])) < 0.8


def test_median_index_minimizes_the_expected_distance():
    # 30 % on point 1, 25 % on points 4 and 5: the likeliest point is 1, but 4
    # is closer to the truth on average (expected distance 1.4 vs 2.2 points).
    p_first = np.array([0.0, 0.3, 0.0, 0.0, 0.25, 0.25])
    assert median_index(p_first) == 4
    assert median_index(np.array([0.0, 0.0, 1.0])) == 2
    assert median_index(np.zeros(3)) == 0
