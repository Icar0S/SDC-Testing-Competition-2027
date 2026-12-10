"""Evaluate the *running* tool over gRPC, the way the official evaluator does.

    make docker-run          # in one terminal (or: make serve)
    make eval-grpc           # in another

Unlike ``run_local`` this measures the real thing: protobuf conversion, the
gRPC round trip and the server's thread pool. The times are measured on the
client side, as an evaluator would see them.

By default every test is streamed to ``Initialize`` and then sent to
``Minimize``, the same as the official evaluator. Use ``--holdout 0.2`` to keep
20 % of the tests out of ``Initialize`` and only evaluate on those.
"""

from __future__ import annotations

import time
from pathlib import Path

import click
import grpc
import numpy as np

from evaluation.dataset import DEFAULT_COLLECTION, DEFAULT_MONGO_URI, DatasetError, load_executions
from evaluation.ground_truth import observed_oob_index
from evaluation.metrics import PredictionRecord, format_summary, summarize, write_csv
from sdc_minimizer.converters import execution_to_proto, road_to_proto
from sdc_minimizer.generated import interface_2027_pb2 as pb
from sdc_minimizer.generated import interface_2027_pb2_grpc as pb_grpc

REPO_ROOT = Path(__file__).resolve().parent.parent


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option(
    "--target", default="localhost:50051", show_default=True, help="HOST:PORT of the tool."
)
@click.option(
    "--initialize/--no-initialize",
    default=True,
    show_default=True,
    help="Call Initialize before Minimize.",
)
@click.option(
    "--holdout",
    type=click.FloatRange(0, 1, max_open=True),
    default=0.0,
    show_default=True,
    help="Share of tests kept out of Initialize and used for Minimize (0 = official behaviour).",
)
@click.option("--seed", type=int, default=42, show_default=True, help="Seeds the holdout split.")
@click.option(
    "--oob-threshold", type=click.FloatRange(0, 1, min_open=True), default=0.5, show_default=True
)
@click.option("--data", type=click.Path(path_type=Path), help="Cache file (default: auto).")
@click.option("--mongo-uri", default=DEFAULT_MONGO_URI, show_default=True)
@click.option("--collection", default=DEFAULT_COLLECTION, show_default=True)
@click.option("--limit", type=click.IntRange(min=1), help="Only use the first N tests.")
@click.option(
    "--out", type=click.Path(path_type=Path), help="CSV path (default: results/grpc.csv)."
)
def main(
    target: str,
    initialize: bool,
    holdout: float,
    seed: int,
    oob_threshold: float,
    data: Path | None,
    mongo_uri: str,
    collection: str,
    limit: int | None,
    out: Path | None,
) -> None:
    """Call Name, Initialize and Minimize on a running tool and print the metrics."""
    try:
        executions, source = load_executions(data, mongo_uri, collection, limit)
    except DatasetError as error:
        raise click.ClickException(str(error)) from error

    order = np.random.default_rng(seed).permutation(len(executions))
    n_test = round(len(executions) * holdout)
    test_set = set(order[:n_test].tolist()) if holdout else set(range(len(executions)))
    train = [e for i, e in enumerate(executions) if not holdout or i not in test_set]
    test = [e for i, e in enumerate(executions) if i in test_set]

    with grpc.insecure_channel(target) as channel:
        try:
            grpc.channel_ready_future(channel).result(timeout=10)
        except grpc.FutureTimeoutError:
            raise click.ClickException(
                f"no tool answering at {target}; start it with `make docker-run` or `make serve`"
            ) from None
        stub = pb_grpc.CompetitionToolStub(channel)
        click.echo(f"Tool name: {stub.Name(pb.Empty()).name}")

        init_time: float | None = None
        if initialize:
            start = time.perf_counter()
            reply = stub.Initialize(execution_to_proto(e) for e in train)
            init_time = time.perf_counter() - start
            click.echo(
                f"Initialize: ok={reply.ok} with {len(train)} executions in {init_time:.2f} s"
            )
            if not reply.ok:
                click.echo("Warning: the tool reported a failed initialization.", err=True)

        records = []
        with click.progressbar(test, label="Minimize", width=30) as bar:
            for execution in bar:
                request = road_to_proto(execution.road)
                start = time.perf_counter()
                reply = stub.Minimize(request)
                elapsed_ms = (time.perf_counter() - start) * 1e3
                if reply.testId != execution.test_id:
                    click.echo(
                        f"\nWarning: sent {execution.test_id!r}, got back {reply.testId!r}",
                        err=True,
                    )
                observed = observed_oob_index(execution, oob_threshold)
                records.append(
                    PredictionRecord(execution.test_id, observed, int(reply.roadPoint), elapsed_ms)
                )

    if holdout:
        split = f"{holdout:.0%} held out of Initialize"
    else:
        split = "train = test (like the official evaluator)" if initialize else "no Initialize"
    details = {
        "data": f"{source}, {len(test)} tests minimized",
        "split": split,
        "OOB": f"more than {oob_threshold:.0%} of the car outside the lane",
        "timing": "client side, including the gRPC round trip",
    }
    title = f"gRPC evaluation of the tool at {target}"
    click.echo(format_summary(summarize(records, init_time), title, details))
    csv_path = out or REPO_ROOT / "results" / "grpc.csv"
    write_csv(records, csv_path)
    click.echo(f" Per-test results: {csv_path}")


if __name__ == "__main__":
    main()
