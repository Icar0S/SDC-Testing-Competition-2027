import numpy as np
import pytest

from sdc_minimizer.geometry import cumulative_length, menger_curvature
from sdc_minimizer.samples import (
    driven_trajectory,
    in_lane_trajectory,
    straight_road,
    turning_road,
)
from sdc_minimizer.speed_model import (
    SpeedModel,
    SplineRidge,
    road_context,
    speed_samples,
    window_stats,
)


def shape(road):
    return menger_curvature(road.points, 3), cumulative_length(road.points)


def context(road):
    return road_context(*shape(road))


def fit_speed_model(roads, physics=True):
    samples = [speed_samples(r.points, driven_trajectory(r).points, None) for r in roads]
    model = SpeedModel(physics=physics)
    kappas, lengths = zip(*(shape(r) for r in roads), strict=True)
    return model, model.fit(kappas, lengths, samples)


def training_roads():
    return [
        turning_road(n_straight=n, radius=r, angle_deg=90.0, test_id=f"r{r}-{n}")
        for r in (8.0, 12.0, 16.0)
        for n in (20, 35, 50, 65)
    ]


def test_spline_ridge_follows_a_bent_effect_that_a_line_cannot():
    rng = np.random.default_rng(0)
    x = rng.uniform(-2, 2, size=(2000, 2))
    y = np.abs(x[:, 0]) + 0.5 * x[:, 1]
    x_new = rng.uniform(-2, 2, size=(500, 2))
    y_new = np.abs(x_new[:, 0]) + 0.5 * x_new[:, 1]

    def r2(model):
        residual = y_new - model.fit(x, y).predict(x_new)
        return 1 - residual.var() / y_new.var()

    assert r2(SplineRidge()) > 0.99
    assert r2(SplineRidge(knots=0)) < 0.5  # a straight line cannot bend at 0


def test_window_stats_use_only_points_on_the_road():
    values = np.array([1.0, -3.0, 2.0, 0.0])
    mean, absmax, signed = window_stats(values, 0, 1)
    assert mean.tolist() == [-1.0, -0.5, 1.0, 0.0]
    assert absmax.tolist() == [3.0, 3.0, 2.0, 0.0]
    assert signed.tolist() == [-3.0, -3.0, 2.0, 0.0]
    assert window_stats(values, 5, 6)[0].tolist() == [0.0] * 4  # entirely past the end


def test_road_context_describes_every_point():
    road = turning_road()
    assert context(road).shape == (len(road), 18)
    assert np.isfinite(context(road)).all()


def test_speed_samples_stop_at_the_first_oob():
    road = straight_road()
    traj = in_lane_trajectory(road).points
    samples = speed_samples(road.points, traj, None)
    assert samples.speed == pytest.approx(np.ones(len(road) - 1))  # one metre per sample
    assert samples.at.tolist() == list(range(len(road) - 1))
    stopped = speed_samples(road.points, traj, 10)
    assert (len(stopped.at), len(stopped.speed)) == (10, 10)
    assert len(speed_samples(road.points, traj, 0).speed) == 0  # left the lane at once


@pytest.mark.parametrize("physics", [True, False])
def test_speed_model_learns_that_the_car_slows_down_in_curves(physics):
    model, fitted = fit_speed_model(training_roads(), physics)
    assert fitted and model.is_fitted
    assert (model.physics is not None) == physics
    road = turning_road(n_straight=40, radius=10.0, angle_deg=90.0)
    assert model.inputs(*shape(road)).shape == (len(road), 19 if physics else 18)
    speed = model.predict(*shape(road))
    assert speed[5:30].mean() > 0.9  # straight: one metre per sample
    assert speed[45:50].mean() < 0.7  # arc: half a metre per sample


def test_speed_model_needs_enough_samples():
    model, fitted = fit_speed_model(training_roads()[:1])
    assert not fitted and not model.is_fitted
    assert model.physics is None
    with pytest.raises(RuntimeError):
        model.predict(np.zeros(3), np.arange(3.0))


def test_a_stored_speed_model_predicts_exactly_the_same():
    model, fitted = fit_speed_model(training_roads(), physics=False)
    assert fitted
    stored = {name: value.copy() for name, value in model.state().items()}

    restored = SpeedModel.from_state(stored)

    road = turning_road(n_straight=40, radius=10.0, angle_deg=90.0)
    assert restored.is_fitted
    assert np.array_equal(restored.predict(*shape(road)), model.predict(*shape(road)))


def test_only_a_fitted_speed_model_without_physics_can_be_stored():
    with pytest.raises(RuntimeError):
        SpeedModel().state()
    model, _ = fit_speed_model(training_roads(), physics=True)
    with pytest.raises(ValueError):
        model.state()
