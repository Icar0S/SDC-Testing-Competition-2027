import numpy as np
import pytest
import shapely

from sdc_minimizer import geometry
from sdc_minimizer.samples import straight_road, turning_road


def test_lane_is_on_the_right_of_the_driving_direction():
    # Driving along +x, "right" is -y: the lane spans y in [-5, 0].
    lane = geometry.right_lane_polygon(straight_road(n_points=50).points)
    assert lane.contains(shapely.Point(10, -2.5))
    assert not lane.contains(shapely.Point(10, 2.5))
    assert lane.area == pytest.approx(49 * 5.0)


def test_lane_needs_at_least_two_points():
    with pytest.raises(ValueError, match="at least two points"):
        geometry.right_lane_polygon([(0.0, 0.0)])


def test_oob_fraction_is_zero_inside_half_on_the_line_and_one_outside():
    lane = geometry.right_lane_polygon(straight_road().points)
    fractions = geometry.oob_fractions(lane, [(10, -2.5), (10, 0.0), (10, 3.0)])
    assert fractions == pytest.approx([0.0, 0.5, 1.0])


def test_oob_threshold_is_strictly_greater_than():
    road = straight_road().points
    # Car centred on the centre line: exactly half of it is outside the lane.
    on_the_line = [(10.0, 0.0)]
    assert geometry.first_oob_road_index(road, on_the_line, oob_threshold=0.5) == -1
    assert geometry.first_oob_road_index(road, on_the_line, oob_threshold=0.49) == 10


def test_nearest_road_point_prefers_the_lowest_index_on_ties():
    assert geometry.nearest_road_point_index([(0, 0), (2, 0)], (1, 0)) == 0
    assert geometry.nearest_road_point_index([(0, 0), (2, 0), (5, 0)], (4.9, 3)) == 2


def test_menger_curvature_is_inverse_radius_with_sign_for_direction():
    road = turning_road(n_straight=30, radius=10.0, angle_deg=90)
    curvature = geometry.menger_curvature(road.points)
    assert curvature[10] == pytest.approx(0.0)  # on the straight part
    assert curvature[40] == pytest.approx(0.1, rel=1e-6)  # on the arc, left turn
    mirrored = road.points * np.array([1.0, -1.0])  # the same turn, to the right
    assert geometry.menger_curvature(mirrored)[40] == pytest.approx(-0.1, rel=1e-6)


def test_menger_curvature_handles_short_and_degenerate_roads():
    assert geometry.menger_curvature([(0, 0), (1, 0)]).tolist() == [0.0, 0.0]
    assert geometry.menger_curvature([(0, 0)] * 5).tolist() == [0.0] * 5


def test_cumulative_length():
    lengths = geometry.cumulative_length([(0, 0), (3, 4), (3, 5)])
    assert lengths.tolist() == pytest.approx([0.0, 5.0, 6.0])
