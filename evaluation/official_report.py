"""Summarise the console output of the official evaluator with our metrics.

``minimize --evaluation`` prints one line per test, such as::

    EvaluationReport(test_id='mt_set5/frenetic/test-549', observed_oob_id=-1, estimated_oob_id=-1)

``make eval-official`` saves that output to ``results/official_evaluation.txt``
and runs this module on it::

    uv run python -m evaluation.official_report results/official_evaluation.txt
"""

from __future__ import annotations

import re
from pathlib import Path

import click

from evaluation.metrics import PredictionRecord, format_summary, summarize, write_csv

REPORT_LINE = re.compile(
    r"EvaluationReport\(test_id='(?P<test_id>[^']*)', "
    r"observed_oob_id=(?P<observed>-?\d+), estimated_oob_id=(?P<estimated>-?\d+)\)"
)


def parse_report(text: str) -> list[PredictionRecord]:
    """Extract one record per ``EvaluationReport(...)`` line."""
    return [
        PredictionRecord(m["test_id"], int(m["observed"]), int(m["estimated"]))
        for m in REPORT_LINE.finditer(text)
    ]


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.argument("log_file", type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--minimize-seconds", type=float, help="Wall time of the minimize run, if measured.")
@click.option(
    "--csv", "csv_path", type=click.Path(path_type=Path), help="Also write a per-test CSV."
)
def main(log_file: Path, minimize_seconds: float | None, csv_path: Path | None) -> None:
    """Print our metrics table for an official evaluator log file."""
    records = parse_report(log_file.read_text(encoding="utf-8", errors="replace"))
    if not records:
        raise click.ClickException(f"no EvaluationReport lines found in {log_file}")
    details = {
        "log": str(log_file),
        "tests": str(len(records)),
        "timing": "not reported by the official evaluator",
    }
    click.echo(
        format_summary(summarize(records), "Official evaluator output, our metrics", details)
    )
    if minimize_seconds is not None:
        click.echo(
            f" Wall time of the official minimize run: {minimize_seconds:.1f} s "
            f"({minimize_seconds / len(records) * 1e3:.1f} ms per test, incl. MongoDB and Docker)"
        )
    if csv_path:
        write_csv(records, csv_path)
        click.echo(f" Per-test results: {csv_path}")


if __name__ == "__main__":
    main()
