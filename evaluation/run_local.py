"""Evaluate a strategy in-process (no gRPC, no Docker) on SensoDat.

    make eval-local STRATEGY=max_curvature
    uv run python -m evaluation.run_local --strategy max_curvature --split kfold --folds 5

Splits:

* ``kfold`` (default): k-fold cross-validation. Every test is predicted by a
  strategy that did **not** see it during ``fit``. This is the honest estimate
  for unseen roads.
* ``holdout``: one random train/test split (``--test-size``).
* ``none``: fit on all tests, then predict the same tests. This is what the
  official evaluator does today (``initialize`` and ``minimize`` read the same
  collection), but it rewards memorization.
"""

from __future__ import annotations

import time
from pathlib import Path

import click
import numpy as np

from evaluation.dataset import DEFAULT_COLLECTION, DEFAULT_MONGO_URI, DatasetError, load_executions
from evaluation.ground_truth import observed_oob_indices
from evaluation.metrics import PredictionRecord, format_summary, summarize, write_csv
from sdc_minimizer.config import DEFAULT_STRATEGY, Settings
from sdc_minimizer.strategies import available_strategies, create_strategy
from sdc_minimizer.strategies.base import sanitize_prediction

REPO_ROOT = Path(__file__).resolve().parent.parent


def make_splits(
    n: int, split: str, folds: int, test_size: float, seed: int
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Return ``(train_indices, test_indices)`` pairs for the chosen split."""
    order = np.random.default_rng(seed).permutation(n)
    if split == "none":
        everything = np.arange(n)
        return [(everything, everything)]
    if split == "holdout":
        n_test = max(1, round(n * test_size))
        return [(np.sort(order[n_test:]), np.sort(order[:n_test]))]
    parts = np.array_split(order, folds)
    return [
        (np.sort(np.concatenate(parts[:i] + parts[i + 1 :])), np.sort(part))
        for i, part in enumerate(parts)
    ]


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "--strategy",
    type=click.Choice(available_strategies()),
    default=DEFAULT_STRATEGY,
    show_default=True,
)
@click.option(
    "--split", type=click.Choice(["kfold", "holdout", "none"]), default="kfold", show_default=True
)
@click.option("--folds", type=click.IntRange(min=2), default=5, show_default=True)
@click.option(
    "--test-size",
    type=click.FloatRange(0, 1, min_open=True, max_open=True),
    default=0.2,
    show_default=True,
    help="For --split holdout.",
)
@click.option(
    "--seed", type=int, default=42, show_default=True, help="Seeds the split and random strategies."
)
@click.option(
    "--oob-threshold", type=click.FloatRange(0, 1, min_open=True), default=0.5, show_default=True
)
@click.option(
    "--data",
    type=click.Path(path_type=Path),
    help="Cache file (default: data/cache/<collection>.json.gz, else MongoDB).",
)
@click.option("--mongo-uri", default=DEFAULT_MONGO_URI, show_default=True)
@click.option("--collection", default=DEFAULT_COLLECTION, show_default=True)
@click.option(
    "--limit", type=click.IntRange(min=1), help="Only use the first N tests (quick runs)."
)
@click.option(
    "--no-fit",
    is_flag=True,
    help="Skip fit(): measure the untrained defaults (Minimize without Initialize).",
)
@click.option(
    "--out",
    type=click.Path(path_type=Path),
    help="CSV path (default: results/local_<strategy>.csv).",
)
def main(
    strategy: str,
    split: str,
    folds: int,
    test_size: float,
    seed: int,
    oob_threshold: float,
    data: Path | None,
    mongo_uri: str,
    collection: str,
    limit: int | None,
    no_fit: bool,
    out: Path | None,
) -> None:
    """Evaluate one strategy locally and print the metrics table."""
    try:
        executions, source = load_executions(data, mongo_uri, collection, limit)
    except DatasetError as error:
        raise click.ClickException(str(error)) from error
    settings = Settings(strategy=strategy, oob_threshold=oob_threshold, seed=seed)
    observed = observed_oob_indices(executions, oob_threshold)
    splits = make_splits(len(executions), split, folds, test_size, seed)

    records: list[PredictionRecord] = []
    fit_seconds: list[float] = []
    for train_idx, test_idx in splits:
        model = create_strategy(strategy, settings)
        if not no_fit:
            start = time.perf_counter()
            model.fit([executions[i] for i in train_idx])
            fit_seconds.append(time.perf_counter() - start)
        for i in test_idx:
            road = executions[i].road
            start = time.perf_counter()
            # Same clamping as the server, so we score exactly what would be sent.
            estimated = sanitize_prediction(model.predict(road), len(road), road.test_id)
            elapsed_ms = (time.perf_counter() - start) * 1e3
            records.append(PredictionRecord(road.test_id, observed[i], estimated, elapsed_ms))

    split_label = {
        "kfold": f"{folds}-fold cross-validation",
        "holdout": f"one holdout split, {test_size:.0%} test",
        "none": "train = test (like the official evaluator)",
    }[split]
    details = {
        "data": f"{source}, {len(executions)} tests",
        "split": "none, fit() skipped (untrained defaults)" if no_fit else split_label,
        "OOB": f"more than {oob_threshold:.0%} of the car outside the lane",
    }
    init_time = float(np.mean(fit_seconds)) if fit_seconds else None
    summary = summarize(records, init_time)
    click.echo(format_summary(summary, f"Local evaluation of strategy '{strategy}'", details))

    csv_path = out or REPO_ROOT / "results" / f"local_{strategy}.csv"
    write_csv(records, csv_path)
    click.echo(f" Per-test results: {csv_path}")


if __name__ == "__main__":
    main()
