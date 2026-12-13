import logging

import numpy as np

from sdc_minimizer import converters
from sdc_minimizer.domain import Road, TestExecution, Trajectory
from sdc_minimizer.generated import interface_2027_pb2 as pb


def test_road_round_trip_keeps_float32_values():
    road = Road("t1", [(0.1, 0.2), (10.5, -3.25)])
    back = converters.road_from_proto(converters.road_to_proto(road))
    assert back.test_id == "t1"
    # Proto `float` is 32-bit: values come back rounded exactly like the evaluator sees them.
    expected = np.array([(0.1, 0.2), (10.5, -3.25)], dtype=np.float32).astype(np.float64)
    assert np.array_equal(back.points, expected)


def test_road_to_proto_numbers_points_from_zero():
    message = converters.road_to_proto(Road("t", [(0, 0), (1, 0), (2, 0)]))
    assert [p.sequenceNumber for p in message.roadPoints] == [0, 1, 2]


def test_execution_round_trip():
    execution = TestExecution(Road("t2", [(0, 0), (1, 0)]), Trajectory([(0, -2), (1, 3)]), True)
    back = converters.execution_from_proto(converters.execution_to_proto(execution))
    assert back.test_id == "t2"
    assert back.has_failed is True
    assert back.trajectory.points.tolist() == [[0, -2], [1, 3]]


def test_arrival_order_is_kept_even_with_unexpected_sequence_numbers(caplog):
    message = pb.SDCTestCase(
        testId="shuffled",
        roadPoints=[
            pb.RoadPoint(sequenceNumber=1, x=5, y=0),
            pb.RoadPoint(sequenceNumber=0, x=0, y=0),
        ],
    )
    with caplog.at_level(logging.WARNING):
        road = converters.road_from_proto(message)
    # The evaluator scores the position in the list, so we must not reorder.
    assert road.points.tolist() == [[5, 0], [0, 0]]
    assert "sequence numbers" in caplog.text


def test_empty_road():
    road = converters.road_from_proto(pb.SDCTestCase(testId="empty"))
    assert len(road) == 0
    assert road.points.shape == (0, 2)


def test_minimization_reply():
    reply = converters.minimization_reply("abc", 7)
    assert (reply.testId, reply.roadPoint) == ("abc", 7)
