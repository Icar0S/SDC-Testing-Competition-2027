"""conv_hazard and its numpy networks (sdc_minimizer.conv_net)."""

import json
import math
from pathlib import Path

import numpy as np
import pytest

from sdc_minimizer.config import Settings
from sdc_minimizer.conv_net import ConvNets, gelu
from sdc_minimizer.domain import Road, TestExecution
from sdc_minimizer.geometry import NO_OOB, first_oob_road_index
from sdc_minimizer.samples import driven_trajectory, example_executions, straight_road, turning_road
from sdc_minimizer.strategies import create_strategy
from sdc_minimizer.strategies.conv_hazard import ConvHazard, builtin_model
from sdc_minimizer.strategies.curve_danger import (
    calibrated_threshold,
    find_curves,
    first_oob_distribution,
)
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

#: One SensoDat road and the networks' average logit on it, computed by PyTorch.
FIXTURE = Path(__file__).parent / "fixtures" / "conv_hazard_road.json"

ROADS = [
    straight_road(),
    turning_road(radius=10.0),
    turning_road(radius=60.0),
    Road("three-points", [(0, 0), (1, 0), (2, 1)]),
    Road("empty", []),
]


def exact_gelu(v):
    return v * 0.5 * (1.0 + math.erf(v / math.sqrt(2.0)))


def reference_logits(arrays, k, x, dilations):
    """Network ``k`` point by point, as PyTorch defines its layers (float64, exact erf)."""

    def w(name):
        return np.asarray(arrays[f"net{k}/{name}"], dtype=np.float64)

    def norm(v, gamma, beta):
        mean = v.mean(axis=1, keepdims=True)
        var = ((v - mean) ** 2).mean(axis=1, keepdims=True)
        return (v - mean) / np.sqrt(var + 1e-5) * gamma + beta

    act = np.vectorize(exact_gelu)
    h = (x - w("mean")) / w("std") @ w("inp.weight")[:, :, 0].T + w("inp.bias")
    n = len(h)
    for b, d in enumerate(dilations):
        p = f"blocks.{b}."
        u = norm(h, w(p + "norm.weight"), w(p + "norm.bias"))
        conv = w(p + "conv.weight")  # (out, in, kernel), Conv1d(padding=d * (kernel - 1) // 2)
        pad = d * (conv.shape[2] - 1) // 2
        out = np.tile(w(p + "conv.bias"), (n, 1))
        for t in range(n):
            for j in range(conv.shape[2]):
                if 0 <= t + j * d - pad < n:
                    out[t] += conv[:, :, j] @ u[t + j * d - pad]
        h = h + act(out) @ w(p + "mix.weight")[:, :, 0].T + w(p + "mix.bias")
    u = act(norm(h, w("norm.weight"), w("norm.bias")))
    return u @ w("out.weight")[0] + w("out.bias")[0]


def random_arrays(rng, nets=2, inputs=3, width=4, kernel=3, dilations=(1, 2, 4)):
    """PyTorch-named parameters of ``nets`` random networks."""
    arrays = {}
    for k in range(nets):
        shapes = {
            "inp.weight": (width, inputs, 1),
            "inp.bias": (width,),
            "norm.weight": (width,),
            "norm.bias": (width,),
            "out.weight": (1, width),
            "out.bias": (1,),
            "mean": (inputs,),
        }
        for b in range(len(dilations)):
            shapes |= {
                f"blocks.{b}.norm.weight": (width,),
                f"blocks.{b}.norm.bias": (width,),
                f"blocks.{b}.conv.weight": (width, width, kernel),
                f"blocks.{b}.conv.bias": (width,),
                f"blocks.{b}.mix.weight": (width, width, 1),
                f"blocks.{b}.mix.bias": (width,),
            }
        for name, shape in shapes.items():
            arrays[f"net{k}/{name}"] = rng.normal(size=shape)
        arrays[f"net{k}/std"] = rng.uniform(0.5, 2.0, size=inputs)
    return arrays


def test_gelu_is_pytorchs_exact_gelu():
    x = np.linspace(-12.0, 12.0, 4801).astype(np.float32)
    expected = np.array([exact_gelu(float(v)) for v in x])
    assert np.abs(gelu(x) - expected).max() < 2e-6


@pytest.mark.parametrize("points", [1, 5, 40])
def test_networks_match_pytorchs_layers_point_by_point(points):
    # 40 points is longer than every padding; 1 and 5 are shorter than some.
    rng = np.random.default_rng(points)
    dilations = (1, 2, 4)
    arrays = random_arrays(rng, dilations=dilations)
    networks = ConvNets.from_arrays(arrays, nets=2, dilations=dilations)
    x = rng.normal(size=(points, 3))

    every = networks.all_logits(x)

    assert every.shape == (2, points)
    for k in range(2):
        expected = reference_logits(arrays, k, x, dilations)
        assert every[k] == pytest.approx(expected, abs=1e-4, rel=1e-4)
    assert networks.logits(x) == pytest.approx(every.mean(axis=0), abs=1e-6)


def test_the_builtin_model_is_the_one_trained_for_oob_threshold_one_half():
    model = builtin_model()
    assert model is builtin_model()  # loaded once per process
    assert (model.networks.nets, model.networks.inputs) == (5, 50)
    assert model.oob_threshold == 0.5
    assert 0.0 < model.threshold < 1.0
    assert model.generator == 0.0  # "Frenetic", like SensoDat's roads
    assert model.speed.is_fitted


def test_conv_hazard_gives_pytorchs_logits_on_a_sensodat_road():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    road = Road(fixture["test_id"], fixture["points"])
    strategy = ConvHazard()

    inputs = strategy.point_features(road.points)
    logits = strategy.model.networks.logits(inputs)

    assert inputs.shape == (len(road), 50)
    assert not inputs[:, -1].any()  # the generator column
    assert logits == pytest.approx(fixture["torch_logits"], abs=1e-4)
    answer = strategy.predict(road)
    assert answer != NO_OOB
    assert abs(answer - fixture["label"]) <= 2


@pytest.mark.parametrize("road", ROADS, ids=lambda r: r.test_id)
def test_conv_hazard_answers_every_road_with_a_valid_index(road):
    answer = create_strategy("conv_hazard").predict(road)
    assert isinstance(answer, int)
    assert -1 <= answer <= len(road) - 1


def test_a_straight_road_passes():
    assert create_strategy("conv_hazard").predict(straight_road(n_points=197)) == NO_OOB


def turning_executions():
    """12 roads that fail 4 points into a sharp curve and 12 that pass a gentle one."""
    sharp = [
        turning_road(n_straight=n, radius=8.0, angle_deg=180.0, test_id=f"sharp{n}")
        for n in range(20, 44, 2)
    ]
    gentle = [
        turning_road(n_straight=n, radius=60.0, test_id=f"gentle{n}") for n in range(20, 44, 2)
    ]
    executions = [
        TestExecution(
            r, driven_trajectory(r, leave_at=find_curves(r.points)[1][0].start + 4), has_failed=True
        )
        for r in sharp
    ]
    return executions + [TestExecution(r, driven_trajectory(r), has_failed=False) for r in gentle]


def test_initialize_with_too_few_roads_keeps_the_builtin_threshold():
    strategy = ConvHazard()
    strategy.fit(example_executions())
    assert strategy.decision_threshold == builtin_model().threshold


def test_initialize_only_calibrates_the_threshold():
    training = turning_executions()
    strategy = ConvHazard()
    road = turning_road(radius=10.0)
    before = strategy.hazard(road.points)

    strategy.fit(training)

    p_fail = np.array(
        [1.0 - first_oob_distribution(strategy.hazard(e.road.points))[1] for e in training]
    )
    failing = np.array(
        [first_oob_road_index(e.road.points, e.trajectory.points) != NO_OOB for e in training]
    )
    assert failing.sum() == 12
    assert strategy.decision_threshold == pytest.approx(calibrated_threshold(p_fail, failing))
    assert strategy.hazard(road.points) == pytest.approx(before)  # the networks did not change


def test_at_another_oob_threshold_conv_hazard_is_speed_hazard():
    settings = Settings(oob_threshold=0.25)
    strategy, speed_hazard = ConvHazard(settings), SpeedHazard(settings)
    assert isinstance(strategy.fallback, SpeedHazard)
    training = turning_executions()
    strategy.fit(training)
    speed_hazard.fit(training)
    for road in [*ROADS, *(e.road for e in training)]:
        assert strategy.predict(road) == speed_hazard.predict(road)
