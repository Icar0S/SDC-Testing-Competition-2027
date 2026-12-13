import numpy as np
import pytest

from evaluation.dataset import (
    DatasetError,
    execution_from_document,
    load_cache,
    load_executions,
    save_cache,
)
from evaluation.run_local import make_splits
from sdc_minimizer.samples import example_executions


def sensodat_document(outcome="FAIL"):
    """The shape of a SensoDat MongoDB document, reduced to the fields we read."""
    return {
        "OpenDRIVE": {
            "header": {"sdc_test_info": {"@test_id": "set/gen/test-1", "@test_outcome": outcome}},
            "road": {
                "planView": {
                    "geometry": [
                        {"@x": "1.0000000000000000e+01", "@y": "0.1"},
                        {"@x": "1.1e+01", "@y": "0.2"},
                    ]
                }
            },
        },
        "execution_data": {
            "simulation_data": [{"position": [10.0, -2.5, 0.3]}, {"position": [11.0, -2.4, 0.3]}]
        },
    }


def test_execution_from_document_maps_fields_and_rounds_to_float32():
    execution = execution_from_document(sensodat_document())
    assert execution.test_id == "set/gen/test-1"
    assert execution.has_failed is True
    assert execution.road.points[:, 0].tolist() == [10.0, 11.0]
    # 0.1 is stored as the float32 value the evaluator would send over gRPC.
    assert execution.road.points[0, 1] == float(np.float32(0.1))
    assert execution.trajectory.points.shape == (2, 2)  # the z coordinate is dropped


def test_pass_outcome_and_single_geometry_element():
    document = sensodat_document(outcome="PASS")
    geometry = document["OpenDRIVE"]["road"]["planView"]["geometry"]
    document["OpenDRIVE"]["road"]["planView"]["geometry"] = geometry[0]
    execution = execution_from_document(document)
    assert execution.has_failed is False
    assert len(execution.road) == 1


def test_cache_round_trip(tmp_path):
    executions = example_executions()
    path = tmp_path / "cache.json.gz"
    save_cache(executions, path, source="unit test")
    loaded = load_cache(path)
    assert [e.test_id for e in loaded] == [e.test_id for e in executions]
    assert [e.has_failed for e in loaded] == [e.has_failed for e in executions]
    for a, b in zip(loaded, executions, strict=True):
        assert np.array_equal(a.road.points, b.road.points)
        assert np.array_equal(a.trajectory.points, b.trajectory.points)


def test_missing_explicit_cache_is_a_clear_error(tmp_path):
    with pytest.raises(DatasetError, match="does not exist"):
        load_executions(cache=tmp_path / "missing.json.gz")


def test_kfold_splits_cover_every_test_exactly_once():
    splits = make_splits(23, "kfold", folds=5, test_size=0.2, seed=0)
    assert len(splits) == 5
    tested = np.concatenate([test for _, test in splits])
    assert sorted(tested.tolist()) == list(range(23))
    for train, test in splits:
        assert not set(train) & set(test)
        assert len(train) + len(test) == 23


def test_holdout_and_none_splits():
    [(train, test)] = make_splits(10, "holdout", folds=5, test_size=0.3, seed=0)
    assert (len(train), len(test)) == (7, 3)
    [(train, test)] = make_splits(4, "none", folds=5, test_size=0.3, seed=0)
    assert train.tolist() == test.tolist() == [0, 1, 2, 3]
