import csv

import pytest

from evaluation.metrics import PredictionRecord, format_summary, summarize, write_csv
from evaluation.official_report import parse_report

R = PredictionRecord
RECORDS = [
    R("a", -1, -1, 1.0),  # passing, predicted pass: exact
    R("b", 10, 10, 2.0),  # failing, exact index
    R("c", 10, 13, 3.0),  # failing, 3 points off
    R("d", 20, -1, 4.0),  # failing, predicted pass (missed)
    R("e", -1, 5, 5.0),  # passing, predicted fail (false alarm)
]


def test_summary_metrics_on_a_hand_computed_example():
    s = summarize(RECORDS, init_time_s=1.5)
    assert (s.n_tests, s.n_failing, s.n_predicted_failing, s.n_true_positive) == (5, 3, 3, 2)
    assert s.exact_match == pytest.approx(2 / 5)
    assert s.accuracy == pytest.approx(3 / 5)
    assert s.precision == pytest.approx(2 / 3)
    assert s.recall == pytest.approx(2 / 3)
    assert s.f1 == pytest.approx(2 / 3)
    assert s.exact_hit_rate_failing == pytest.approx(1 / 3)
    assert s.within_k_failing == pytest.approx({1: 1 / 3, 3: 2 / 3, 5: 2 / 3, 10: 2 / 3})
    assert (s.mean_abs_error, s.median_abs_error) == (1.5, 1.5)
    assert s.minimize_mean_ms == pytest.approx(3.0)
    assert s.init_time_s == 1.5


def test_never_predicting_failures_gives_zero_recall_and_undefined_precision():
    s = summarize([R("a", -1, -1), R("b", 4, -1)])
    assert (s.precision, s.recall, s.f1) == (None, 0.0, 0.0)
    assert s.mean_abs_error is None


def test_no_failing_tests_at_all():
    s = summarize([R("a", -1, -1), R("b", -1, -1)])
    assert (s.recall, s.f1, s.exact_hit_rate_failing) == (None, None, None)
    assert s.exact_match == 1.0


def test_empty_evaluation_is_an_error():
    with pytest.raises(ValueError):
        summarize([])


def test_table_mentions_every_section_and_handles_missing_values():
    text = format_summary(summarize(RECORDS), "Title", {"data": "demo"})
    fragments = (
        "Title",
        "data:",
        "right pass/fail decisions",
        "median distance",
        "exact match",
        "F1",
        "within +-10",
        "p95",
        "closest point",
    )
    for fragment in fragments:
        assert fragment in text
    assert "n/a" in format_summary(summarize([R("a", -1, -1)]), "Only passes")


def test_csv_has_one_row_per_test(tmp_path):
    path = tmp_path / "out" / "results.csv"
    write_csv(RECORDS, path)
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    assert [r["test_id"] for r in rows] == ["a", "b", "c", "d", "e"]
    assert rows[2]["abs_error"] == "3"
    assert rows[3]["abs_error"] == ""  # undefined when one side is -1


def test_parse_official_evaluator_output():
    text = (
        "minimizing\n"
        "EvaluationReport(test_id='mt/test-1', observed_oob_id=-1, estimated_oob_id=-1)\n"
        "EvaluationReport(test_id='x', observed_oob_id=12, estimated_oob_id=15)\n"
    )
    assert parse_report(text) == [R("mt/test-1", -1, -1), R("x", 12, 15)]
