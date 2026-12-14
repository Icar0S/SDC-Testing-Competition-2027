"""Metrics for a minimization tool, a readable summary table, and a CSV.

The 2027 rules rank tools on accuracy of the predicted location, initialization
time and minimization time, and define no tolerance for the location. We read
"accuracy" as **closest to the true point**, in two steps:

1. **Right pass/fail decision** (headline): ``-1`` on a passing test, any road
   point on a failing one. This is the pass/fail *accuracy*; precision, recall
   and F1 treat "will fail" (``index != -1``) as the positive class.
2. **Distance to the true point** (headline) on correctly predicted failures
   (both indices ``!= -1``): mean and median of ``|estimated - observed|``. A
   pass/fail error has no meaningful distance, so it is counted in step 1 only.

Also reported:

* **Localization on failing tests** (``observed != -1``): exact index hit rate,
  and "within +-k points" for k = 1, 3, 5, 10. A ``-1`` answer counts as a miss.
* **Exact match (all tests)**: share of tests where ``estimated == observed``.
  The strictest reading of "accuracy": only a perfect index counts.
* **Timing**: initialization (fit) time and per-test minimization time.
"""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

NO_OOB = -1
WITHIN_K = (1, 3, 5, 10)


@dataclass(frozen=True)
class PredictionRecord:
    """One evaluated test: the official label, our answer, and how long it took."""

    test_id: str
    observed: int
    estimated: int
    time_ms: float | None = None

    @property
    def abs_error(self) -> int | None:
        """``|estimated - observed|`` when both are failures, else ``None``."""
        if self.observed == NO_OOB or self.estimated == NO_OOB:
            return None
        return abs(self.estimated - self.observed)


@dataclass(frozen=True)
class Summary:
    """All metrics for one evaluation run. Rates are in [0, 1]; ``None`` = undefined."""

    n_tests: int
    n_failing: int
    n_predicted_failing: int
    n_true_positive: int
    exact_match: float
    accuracy: float
    precision: float | None
    recall: float | None
    f1: float | None
    exact_hit_rate_failing: float | None
    within_k_failing: dict[int, float] = field(default_factory=dict)
    mean_abs_error: float | None = None
    median_abs_error: float | None = None
    init_time_s: float | None = None
    minimize_mean_ms: float | None = None
    minimize_median_ms: float | None = None
    minimize_p95_ms: float | None = None


def _ratio(numerator: float, denominator: float) -> float | None:
    return float(numerator / denominator) if denominator else None


def summarize(
    records: Sequence[PredictionRecord],
    init_time_s: float | None = None,
    ks: Sequence[int] = WITHIN_K,
) -> Summary:
    """Compute every metric from per-test records."""
    if not records:
        raise ValueError("cannot summarize an empty evaluation")
    observed = np.array([r.observed for r in records])
    estimated = np.array([r.estimated for r in records])
    is_failing = observed != NO_OOB
    predicted_failing = estimated != NO_OOB
    true_positive = is_failing & predicted_failing
    error = np.abs(estimated - observed)

    tp = int(true_positive.sum())
    false_positive = int((predicted_failing & ~is_failing).sum())
    false_negative = int((is_failing & ~predicted_failing).sum())
    n_failing = int(is_failing.sum())
    tp_errors = error[true_positive]
    times = np.array([r.time_ms for r in records if r.time_ms is not None])

    return Summary(
        n_tests=len(records),
        n_failing=n_failing,
        n_predicted_failing=int(predicted_failing.sum()),
        n_true_positive=tp,
        exact_match=float(np.mean(observed == estimated)),
        accuracy=float(np.mean(is_failing == predicted_failing)),
        precision=_ratio(tp, tp + false_positive),
        recall=_ratio(tp, tp + false_negative),
        # Written as 2TP / (2TP + FP + FN) so it is 0 (not undefined) when we
        # never predict a failure but failures exist.
        f1=_ratio(2 * tp, 2 * tp + false_positive + false_negative),
        exact_hit_rate_failing=_ratio(int((true_positive & (error == 0)).sum()), n_failing),
        within_k_failing={
            k: float((true_positive & (error <= k)).sum() / n_failing) for k in ks if n_failing
        },
        mean_abs_error=float(tp_errors.mean()) if len(tp_errors) else None,
        median_abs_error=float(np.median(tp_errors)) if len(tp_errors) else None,
        init_time_s=init_time_s,
        minimize_mean_ms=float(times.mean()) if len(times) else None,
        minimize_median_ms=float(np.median(times)) if len(times) else None,
        minimize_p95_ms=float(np.percentile(times, 95)) if len(times) else None,
    )


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:5.1f} %"


def _num(value: float | None, fmt: str, unit: str = "") -> str:
    return "n/a" if value is None else format(value, fmt) + unit


def format_summary(summary: Summary, title: str, details: Mapping[str, str] | None = None) -> str:
    """Render the summary as a plain-text table for the console.

    Args:
        summary: The metrics to show.
        title: One-line heading.
        details: Extra ``label: value`` lines under the heading (data, split, ...).
    """
    s = summary
    width = 74
    lines: list[str] = ["=" * width, f" {title}"]
    lines += [f"   {label + ':':<8} {value}" for label, value in (details or {}).items()]
    lines.append("=" * width)

    def section(text: str) -> None:
        lines.append(f" {text}")

    def row(label: str, value: str) -> None:
        lines.append(f"   {label:<50}{value:>20}")

    section("Headline  (closest to the true point)")
    row("right pass/fail decisions (-1 vs. a road point)", _pct(s.accuracy))
    row(
        f"median distance, found failures (n = {s.n_true_positive})",
        _num(s.median_abs_error, ".1f", " road points"),
    )
    row(
        "  tests / observed failing / predicted failing",
        f"{s.n_tests} / {s.n_failing} / {s.n_predicted_failing}",
    )
    section('Pass/fail classification  (positive class = "will fail")')
    row("precision", _pct(s.precision))
    row("recall", _pct(s.recall))
    row("F1", _num(s.f1, ".3f"))
    section(f"Distance on correctly predicted failures  (n = {s.n_true_positive})")
    row("mean absolute error (road points)", _num(s.mean_abs_error, ".1f"))
    row("median absolute error (road points)", _num(s.median_abs_error, ".1f"))
    section(f"Localization on observed failing tests  (n = {s.n_failing})")
    row("exact index hit rate", _pct(s.exact_hit_rate_failing))
    for k, value in s.within_k_failing.items():
        row(f"within +-{k} road points", _pct(value))
    section("Strictest reading")
    row("exact match, all tests (estimated == observed)", _pct(s.exact_match))
    section("Timing")
    row("initialization (fit), mean per run", _num(s.init_time_s, ".3f", " s"))
    row("minimization per test: mean", _num(s.minimize_mean_ms, ".3f", " ms"))
    row("minimization per test: median", _num(s.minimize_median_ms, ".3f", " ms"))
    row("minimization per test: p95", _num(s.minimize_p95_ms, ".3f", " ms"))
    lines.append("=" * width)
    lines.append(" Our reading of the rules' accuracy: right pass/fail, then closest point.")
    return "\n".join(lines)


def write_csv(records: Sequence[PredictionRecord], path: Path) -> None:
    """Write one row per test: test_id, observed, estimated, abs_error, time_ms."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["test_id", "observed", "estimated", "abs_error", "time_ms"])
        for r in records:
            writer.writerow(
                [
                    r.test_id,
                    r.observed,
                    r.estimated,
                    "" if r.abs_error is None else r.abs_error,
                    "" if r.time_ms is None else f"{r.time_ms:.4f}",
                ]
            )
