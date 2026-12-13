"""Small synthetic roads and trajectories with known answers.

Used by ``selfcheck`` (so the container can test itself without any dataset),
by the unit tests, and as readable examples of the coordinate conventions.

Convention reminder: the lane is on the *right* of the direction of travel.
For a road driving along +x, "right" is -y, so the lane spans y in [-5, 0]
and the ideal lane centre is y = -2.5.
"""

from __future__ import annotations

import numpy as np

from sdc_minimizer.domain import Road, TestExecution, Trajectory

#: Lateral position of the lane centre for roads that drive along +x.
LANE_CENTER_Y = -2.5


def straight_road(n_points: int = 50, spacing: float = 1.0, test_id: str = "straight") -> Road:
    """A straight road along the +x axis starting at the origin."""
    xs = np.arange(n_points) * spacing
    return Road(test_id=test_id, points=np.column_stack([xs, np.zeros(n_points)]))


def turning_road(
    n_straight: int = 30,
    radius: float = 10.0,
    angle_deg: float = 90.0,
    spacing: float = 1.0,
    test_id: str = "turn",
) -> Road:
    """A straight road along +x followed by a left turn of the given radius and angle.

    The sharpest point is everywhere along the arc, which starts at index ``n_straight``.
    """
    straight = np.column_stack([np.arange(n_straight) * spacing, np.zeros(n_straight)])
    start_x = n_straight * spacing
    arc_length = np.deg2rad(angle_deg) * radius
    n_arc = max(int(arc_length / spacing), 2)
    theta = np.linspace(0.0, np.deg2rad(angle_deg), n_arc)
    # Circle centred at (start_x, radius): a left (counter-clockwise) turn.
    arc = np.column_stack([start_x + radius * np.sin(theta), radius - radius * np.cos(theta)])
    return Road(test_id=test_id, points=np.vstack([straight, arc]))


def in_lane_trajectory(road: Road) -> Trajectory:
    """A car driving exactly in the middle of the lane of a :func:`straight_road`."""
    return Trajectory(points=road.points + np.array([0.0, LANE_CENTER_Y]))


def leaving_trajectory(road: Road, leave_at: int, offset_y: float = 3.0) -> Trajectory:
    """On a :func:`straight_road`, stay in lane until point ``leave_at``, then jump out.

    From ``leave_at`` on, the car is at ``y = offset_y``, i.e. left of the centre
    line and fully out of the lane, so the first OOB is at road point ``leave_at``.
    """
    points = road.points + np.array([0.0, LANE_CENTER_Y])
    points[leave_at:, 1] = offset_y
    return Trajectory(points=points)


def example_executions() -> list[TestExecution]:
    """A tiny, valid training set: one passing and one failing straight-road test."""
    road_pass = straight_road(test_id="example-pass")
    road_fail = straight_road(test_id="example-fail")
    return [
        TestExecution(road_pass, in_lane_trajectory(road_pass), has_failed=False),
        TestExecution(road_fail, leaving_trajectory(road_fail, leave_at=30), has_failed=True),
    ]
