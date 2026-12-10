import numpy as np
import pytest

from sdc_minimizer.config import Settings
from sdc_minimizer.domain import Road, TestExecution, Trajectory
from sdc_minimizer.samples import example_executions, straight_road, turning_road
from sdc_minimizer.strategies import (
    STRATEGIES,
    UnknownStrategyError,
    available_strategies,
    create_strategy,
)
from sdc_minimizer.strategies.max_curvature import MaxCurvature, _best_f1_threshold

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
    assert set(available_strategies()) == {"never_fails", "random_point", "max_curvature"}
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
