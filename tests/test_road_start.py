"""The road start: cars that start outside the lane, and roads that pass behind their start."""

import numpy as np
import pytest

from sdc_minimizer.domain import Road, TestExecution, Trajectory
from sdc_minimizer.geometry import first_oob_road_index, nearest_road_point_index
from sdc_minimizer.road_start import (
    behind_start_input,
    passes_behind_start,
    start_frame,
    start_outside_lane,
    start_position,
)
from sdc_minimizer.samples import driven_trajectory, straight_road, turning_road
from sdc_minimizer.strategies import create_strategy
from sdc_minimizer.strategies.curve_danger import find_curves


def path(pieces, spacing=1.0):
    """Road points from (0, 0) along +x: ("line", metres) and ("arc", radius, degrees left)."""
    points = [np.zeros(2)]
    heading = 0.0
    for piece in pieces:
        if piece[0] == "line":
            steps = [(spacing, 0.0)] * round(piece[1] / spacing)
        else:
            _, radius, degrees = piece
            n = max(round(np.deg2rad(degrees) * radius / spacing), 2)
            turn = np.deg2rad(degrees) / n
            steps = [(2 * radius * np.sin(turn / 2), turn)] * n
        for length, turn in steps:
            heading += turn / 2
            points.append(points[-1] + length * np.array([np.cos(heading), np.sin(heading)]))
            heading += turn / 2
    return np.array(points)


def back_over_start(left_m=1.0, test_id="back-over-start"):
    """A teardrop: its last straight runs back over the start, ``left_m`` metres left of it."""
    loop_back = ("arc", (20 - left_m) / 2, 180)
    return Road(
        test_id, path([("line", 10), ("arc", 10, 180), ("line", 30), loop_back, ("line", 60)])
    )


def behind_start(cross_x=-5.0, test_id="behind-start"):
    """A road that comes back and crosses the space behind its start, along x = ``cross_x``."""
    return Road(
        test_id,
        path(
            [("line", 20), ("arc", 12, 180), ("line", 10 - cross_x), ("arc", 10, 90), ("line", 50)]
        ),
    )


def rolling_back(road, metres=3.0, samples=4):
    """The car starts at the usual place and rolls straight back, behind the first road point.

    By default it moves 1 m per sample, as fast as ``driven_trajectory`` on a
    straight, so the speed model cannot tell these roads apart.
    """
    _, forward, _ = start_frame(road.points)
    start = start_position(road.points)
    steps = np.linspace(0.0, metres, samples)[:, None]
    return TestExecution(road, Trajectory(start - steps * forward), has_failed=True)


def test_start_frame_and_position_of_a_straight_road():
    origin, forward, right = start_frame(straight_road().points)
    assert origin.tolist() == [0.0, 0.0]
    assert forward.tolist() == [1.0, 0.0]
    assert right.tolist() == [0.0, -1.0]  # the lane is on the right: y < 0
    assert start_position(straight_road().points).tolist() == [2.5, -2.5]  # the lane centre
    for degenerate in ([], [(1, 1)], [(1, 1), (1, 1)]):
        assert start_frame(degenerate) is None
        assert start_outside_lane(degenerate) is None
        assert not passes_behind_start(degenerate)


def test_a_car_starts_inside_the_lane_of_an_ordinary_road():
    for road in (straight_road(), turning_road(radius=10.0), behind_start()):
        assert start_outside_lane(road.points) is None


@pytest.mark.parametrize("left_m", [2.0, 1.0, 0.0, -2.0])
def test_a_road_back_over_its_start_puts_the_car_outside_the_lane(left_m):
    # The evaluator's one-sided buffer leaves out the start of the lane here,
    # so a car recorded at its start position is already out of bounds.
    road = back_over_start(left_m)
    start = start_position(road.points)
    answer = start_outside_lane(road.points)
    assert answer == nearest_road_point_index(road.points, start)
    assert answer == first_oob_road_index(road.points, [start])
    if left_m < 0:  # the later straight is the closer one: the answer is on it
        assert answer > 100


def test_the_start_check_follows_the_oob_threshold_and_the_start_offset():
    points = straight_road().points
    on_the_centre_line = (2.5, 0.0)  # half of the car is outside the lane
    assert start_outside_lane(points, on_the_centre_line, oob_threshold=0.4) == 2
    assert start_outside_lane(points, on_the_centre_line, oob_threshold=0.6) is None
    assert start_outside_lane(points, (2.5, -2.5)) == 2  # left of the centre line


def test_passes_behind_start():
    assert passes_behind_start(behind_start(cross_x=-5.0).points)  # right through that point
    assert passes_behind_start(behind_start(cross_x=-9.0).points)  # 4 m from it
    assert not passes_behind_start(behind_start(cross_x=-13.0).points)  # 8 m from it
    assert not passes_behind_start(straight_road().points)
    assert not passes_behind_start(turning_road(angle_deg=180.0).points)

    road = behind_start()
    column = behind_start_input(road.points)
    assert column.shape == (len(road), 1)
    assert column[0, 0] == 1.0 and column[1:].sum() == 0.0
    assert not behind_start_input(straight_road().points).any()


@pytest.mark.parametrize("name", ["curve_danger", "speed_hazard"])
def test_strategies_answer_a_car_that_starts_outside_the_lane_without_training(name):
    road = back_over_start()
    truth = first_oob_road_index(road.points, [start_position(road.points)])
    assert create_strategy(name).predict(road) == truth


def _curves_with_full_trajectories():
    """Enough trajectory samples for the speed model: sharp curves fail, gentle ones pass."""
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
    return training + [TestExecution(r, driven_trajectory(r), has_failed=False) for r in gentle]


def test_fit_leaves_out_cars_that_start_outside_the_lane():
    training = _curves_with_full_trajectories()
    starts_outside = rolling_back(back_over_start(), metres=0.0, samples=1)
    with_it, without_it = create_strategy("curve_danger"), create_strategy("curve_danger")
    with_it.fit([*training, starts_outside])
    without_it.fit(training)

    assert with_it.weights == pytest.approx(without_it.weights)
    assert with_it.decision_threshold == without_it.decision_threshold


@pytest.mark.parametrize("rolls_back", [True, False])
def test_speed_hazard_learns_how_often_cars_roll_back_where_the_road_passes_behind(rolls_back):
    behind = [behind_start(cross_x=x, test_id=f"behind{x}") for x in (-4.0, -5.0, -6.0, -7.0)]
    drive = rolling_back if rolls_back else lambda r: TestExecution(r, driven_trajectory(r), False)
    training = [drive(road) for road in behind]
    assert {first_oob_road_index(e.road.points, e.trajectory.points) for e in training} == (
        {0} if rolls_back else {-1}
    )

    strategy = create_strategy("speed_hazard")
    strategy.fit(_curves_with_full_trajectories() + training)

    assert strategy.speed.is_fitted
    unseen = behind_start(cross_x=-5.5)
    assert strategy.point_features(unseen.points)[:, -1].tolist() == [1.0] + [0.0] * (
        len(unseen) - 1
    )
    if rolls_back:
        assert strategy.predict(unseen) == 0
    else:
        assert strategy.predict(unseen) != 0
    assert strategy.predict(turning_road(n_straight=25, radius=60.0)) == -1
