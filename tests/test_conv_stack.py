"""conv_stack: conv_hazard's networks combined in Initialize with a local speed_hazard."""

import numpy as np
import pytest
from test_conv_hazard import ROADS, turning_executions

from sdc_minimizer.config import Settings
from sdc_minimizer.geometry import NO_OOB
from sdc_minimizer.samples import example_executions, turning_road
from sdc_minimizer.strategies import create_strategy
from sdc_minimizer.strategies.conv_hazard import ConvHazard, builtin_model
from sdc_minimizer.strategies.conv_stack import ConvStack, fit_stack, stack_inputs
from sdc_minimizer.strategies.curve_danger import _sigmoid, first_oob_distribution, median_index
from sdc_minimizer.strategies.speed_hazard import SpeedHazard


def every_road():
    return [*ROADS, *(e.road for e in turning_executions())]


def test_conv_stack_is_registered():
    assert isinstance(create_strategy("conv_stack"), ConvStack)


def test_without_initialize_conv_stack_answers_as_conv_hazard():
    stack, conv = ConvStack(), ConvHazard()
    assert stack.local is None
    for road in every_road():
        assert stack.predict(road) == conv.predict(road)


def test_initialize_with_too_few_roads_keeps_conv_hazards_builtin_threshold():
    strategy = ConvStack()
    strategy.fit(example_executions())
    assert strategy.local is None
    assert strategy.decision_threshold == builtin_model().threshold


def test_the_combination_needs_two_positive_weights():
    rng = np.random.default_rng(0)
    failing = rng.random(400) < 0.35
    p_fail = np.clip(np.where(failing, 0.6, 0.2) + rng.normal(0, 0.15, 400), 0.01, 0.99)
    similar = np.clip(p_fail + rng.normal(0, 0.1, 400), 0.01, 0.99)

    weights = fit_stack(p_fail, similar, failing)

    assert weights is not None
    assert weights[1] > 0 and weights[2] > 0
    # A second model that says the opposite gets a negative weight: not used.
    assert fit_stack(p_fail, 1.0 - p_fail, failing) is None
    assert stack_inputs(np.array([0.5]), np.array([0.5])) == pytest.approx(np.array([[1, 0, 0]]))


def test_initialize_combines_the_networks_with_a_local_speed_hazard():
    training = turning_executions()
    strategy = ConvStack()
    strategy.fit(training)

    assert isinstance(strategy.local, SpeedHazard)
    assert strategy.local.is_trained
    assert strategy.weights is not None
    assert strategy.weights[1] > 0 and strategy.weights[2] > 0
    assert [strategy.predict(e.road) != NO_OOB for e in training] == [
        e.has_failed for e in training
    ]
    for road in every_road():
        answer = strategy.predict(road)
        assert -1 <= answer <= max(len(road) - 1, -1)
        if answer != NO_OOB and strategy.start_answer(road.points) is None:
            # The networks place the failure, as in conv_hazard.
            p_first, _ = first_oob_distribution(strategy.hazard(road.points))
            assert answer == median_index(p_first)


def test_the_decision_uses_the_combined_p_fail():
    strategy = ConvStack()
    strategy.fit(turning_executions())
    road = turning_road(radius=10.0)
    p_networks = 1.0 - first_oob_distribution(strategy.hazard(road.points))[1]
    p_local = strategy.local_p_fail(strategy.local, road.points)

    expected = _sigmoid(
        stack_inputs(np.array([p_networks]), np.array([p_local])) @ strategy.weights
    )

    assert strategy.decision_p_fail(road.points, p_networks) == pytest.approx(float(expected[0]))


def test_at_another_oob_threshold_conv_stack_is_speed_hazard():
    settings = Settings(oob_threshold=0.25)
    strategy, speed_hazard = ConvStack(settings), SpeedHazard(settings)
    training = turning_executions()
    strategy.fit(training)
    speed_hazard.fit(training)
    assert strategy.local is None
    for road in every_road():
        assert strategy.predict(road) == speed_hazard.predict(road)
