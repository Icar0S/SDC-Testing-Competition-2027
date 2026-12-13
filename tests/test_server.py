"""Smoke tests of the real gRPC server, called through a real gRPC client."""

import grpc
import numpy as np
import pytest

from sdc_minimizer.config import TOOL_NAME, Settings
from sdc_minimizer.converters import execution_to_proto, road_to_proto
from sdc_minimizer.domain import Road, TestExecution, Trajectory
from sdc_minimizer.generated import interface_2027_pb2 as pb
from sdc_minimizer.generated import interface_2027_pb2_grpc as pb_grpc
from sdc_minimizer.samples import example_executions, straight_road, turning_road
from sdc_minimizer.server import CompetitionToolServicer, build_server, create_servicer
from sdc_minimizer.strategies import Strategy, available_strategies
from sdc_minimizer.strategies.base import sanitize_prediction

LOCAL = Settings(host="127.0.0.1", port=0)


def start(servicer):
    server, port = build_server(servicer, LOCAL)
    server.start()
    channel = grpc.insecure_channel(f"127.0.0.1:{port}")
    grpc.channel_ready_future(channel).result(timeout=10)
    return server, channel, pb_grpc.CompetitionToolStub(channel)


@pytest.fixture(params=available_strategies())
def stub(request):
    server, channel, stub = start(create_servicer(LOCAL.with_overrides(strategy=request.param)))
    yield stub
    channel.close()
    server.stop(grace=None)


class Broken(Strategy):
    name = "broken"
    description = "fails on purpose"

    def fit(self, executions):
        raise RuntimeError("fit exploded")

    def predict(self, road):
        raise RuntimeError("predict exploded")


class ReturnsConstant(Strategy):
    name = "constant"
    description = "returns a fixed value"
    value: object = 0

    def predict(self, road):
        return self.value


@pytest.fixture
def custom():
    """Start a server around any strategy factory; stops everything afterwards."""
    started = []

    def _start(factory):
        server, channel, stub = start(CompetitionToolServicer(factory))
        started.append((server, channel))
        return stub

    yield _start
    for server, channel in started:
        channel.close()
        server.stop(grace=None)


def test_name(stub):
    assert stub.Name(pb.Empty()).name == TOOL_NAME


def test_minimize_works_without_initialize(stub):
    road = turning_road(test_id="no-init")
    reply = stub.Minimize(road_to_proto(road))
    assert reply.testId == "no-init"
    assert -1 <= reply.roadPoint < len(road)


def test_initialize_then_minimize(stub):
    reply = stub.Initialize(iter([execution_to_proto(e) for e in example_executions()]))
    assert reply.ok
    road = turning_road(test_id="after-init")
    answer = stub.Minimize(road_to_proto(road))
    assert answer.testId == "after-init"
    assert -1 <= answer.roadPoint < len(road)


def test_initialize_with_an_empty_stream(stub):
    assert stub.Initialize(iter([])).ok


def test_empty_road_answers_minus_one(stub):
    assert stub.Minimize(pb.SDCTestCase(testId="empty")).roadPoint == -1


def test_failing_fit_answers_not_ok_and_the_server_keeps_working(custom):
    stub = custom(Broken)
    assert stub.Initialize(iter([execution_to_proto(e) for e in example_executions()])).ok is False
    assert stub.Name(pb.Empty()).name == TOOL_NAME


def test_failing_predict_answers_minus_one(custom):
    stub = custom(Broken)
    reply = stub.Minimize(road_to_proto(straight_road(test_id="boom")))
    assert (reply.testId, reply.roadPoint) == ("boom", -1)


@pytest.mark.parametrize(("value", "expected"), [(10_000, 49), (-7, -1), (np.int64(3), 3)])
def test_out_of_range_answers_are_clamped(custom, value, expected):
    stub = custom(lambda: type("C", (ReturnsConstant,), {"value": value})())
    assert stub.Minimize(road_to_proto(straight_road(n_points=50))).roadPoint == expected


def test_large_initialize_message_is_accepted(custom):
    # ~300k trajectory points is > 4 MB, gRPC's default message limit.
    stub = custom(lambda: ReturnsConstant())
    big = TestExecution(straight_road(), Trajectory(np.zeros((300_000, 2))), has_failed=False)
    assert stub.Initialize(iter([execution_to_proto(big)])).ok


@pytest.mark.parametrize(
    ("value", "n_points", "expected"),
    [
        (5, 10, 5),
        (12, 10, 9),
        (-3, 10, -1),
        (True, 10, -1),
        (2.5, 10, -1),
        (None, 10, -1),
        (4, 0, -1),
    ],
)
def test_sanitize_prediction(value, n_points, expected):
    assert sanitize_prediction(value, n_points) == expected


def test_road_and_trajectory_points_are_read_only():
    road = Road("r", [(0, 0), (1, 0)])
    with pytest.raises(ValueError):
        road.points[0, 0] = 99
