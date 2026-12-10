"""The official ground truth, checked on hand-made roads with known answers.

Road: straight along +x, one point per metre (index i is at x = i).
Lane: y in [-5, 0]. Car: 2 m x 2 m box. OOB: more than 50 % of the box outside.
"""

import numpy as np
import pytest

from evaluation.ground_truth import observed_oob_index
from sdc_minimizer.domain import TestExecution, Trajectory
from sdc_minimizer.samples import in_lane_trajectory, leaving_trajectory, straight_road

ROAD = straight_road(n_points=50)


def run(trajectory_points, threshold=0.5):
    execution = TestExecution(ROAD, Trajectory(trajectory_points), has_failed=False)
    return observed_oob_index(execution, threshold)


def test_car_in_lane_on_straight_road_passes():
    assert run(in_lane_trajectory(ROAD).points) == -1


def test_car_jumping_out_at_a_known_point():
    assert run(leaving_trajectory(ROAD, leave_at=30).points) == 30


def test_leaving_to_the_right_also_counts():
    points = in_lane_trajectory(ROAD).points.copy()
    points[12:, 1] = -6.5  # right of the lane's outer edge at y = -5
    assert run(points) == 12


def test_only_the_first_oob_counts():
    points = in_lane_trajectory(ROAD).points.copy()
    points[20, 1] = 3.0  # out ...
    points[35:, 1] = 3.0  # ... back in, then out again
    assert run(points) == 20


def gradual_drift():
    # Starts near the lane centre and drifts left by 0.1 m per metre. The 0.05 m
    # offset keeps every position away from an exact 50 % / 25 % boundary.
    # It starts at x = 2, not 0: the lane polygon ends flat at road point 0, so
    # a car centred exactly there has half its box behind the road start, which
    # counts as OOB for any threshold below 0.5.
    x = np.arange(2, 50, dtype=float)
    return np.column_stack([x, -2.5 + 0.1 * x + 0.05])


def test_car_centred_on_the_first_road_point_is_half_outside():
    assert run([(0.0, -2.5)], threshold=0.5) == -1  # exactly 0.5 is not "more than"
    assert run([(0.0, -2.5)], threshold=0.25) == 0


def test_gradual_drift_with_default_threshold():
    # More than half the box is outside once its centre crosses y = 0: x >= 25.
    assert run(gradual_drift()) == 25


def test_gradual_drift_with_smaller_threshold():
    # More than a quarter is outside once the centre crosses y = -0.5: x >= 20.
    assert run(gradual_drift(), threshold=0.25) == 20


def test_oob_position_maps_to_the_nearest_road_point():
    # Off the lane at x = 17.4 -> nearest road point is 17.
    assert run([(5.0, -2.5), (17.4, 4.0)]) == 17


def test_empty_trajectory_and_degenerate_road_mean_no_oob():
    assert run(np.zeros((0, 2))) == -1
    tiny = TestExecution(straight_road(n_points=1), Trajectory([(0, 9)]), has_failed=True)
    assert observed_oob_index(tiny) == -1


@pytest.mark.dataset
def test_labels_on_sensodat_are_valid_indices():
    from evaluation.dataset import default_cache_path, load_cache

    cache = default_cache_path()
    if not cache.exists():
        pytest.skip("SensoDat cache missing; run `make sensodat-up`")
    executions = load_cache(cache)
    labels = [observed_oob_index(e) for e in executions]
    assert all(-1 <= label < len(e.road) for label, e in zip(labels, executions, strict=True))
    assert any(label != -1 for label in labels)
    assert any(label == -1 for label in labels)
