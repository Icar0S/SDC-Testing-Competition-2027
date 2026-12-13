"""Draw one test as a PNG: the lane, the car's path, and observed vs. predicted OOB point.

An optional learning aid, separate from the competition path. It needs matplotlib:

    uv sync --group viz
    make plot ARGS="--test-id mt_set5/frenetic/test-656"

The strategy is fitted on every *other* test of the dataset (leave-one-out),
so the plotted prediction is for a road the strategy has not seen.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import click
import matplotlib

REPO_ROOT = Path(__file__).resolve().parent.parent
# Running `python scripts/plot_test.py` puts scripts/ (not the repository root)
# on the import path; add the root so `evaluation` can be imported.
sys.path.insert(0, str(REPO_ROOT))

matplotlib.use("Agg")  # render to a file, no window
import matplotlib.pyplot as plt  # noqa: E402
import shapely  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from evaluation.dataset import DatasetError, load_executions  # noqa: E402
from evaluation.ground_truth import observed_oob_index  # noqa: E402
from sdc_minimizer.config import DEFAULT_STRATEGY, Settings  # noqa: E402
from sdc_minimizer.geometry import CAR_HALF_SIZE_M, first_oob_position, right_lane_polygon  # noqa: E402
from sdc_minimizer.strategies import available_strategies, create_strategy  # noqa: E402
from sdc_minimizer.strategies.base import sanitize_prediction  # noqa: E402

# Identity colors: the first three slots of a colorblind-validated categorical
# palette; markers also differ in shape, so color is never the only cue.
TRAJECTORY, OBSERVED, PREDICTED = "#257de0", "#f47230", "#00b894"
TEXT, MUTED, LANE, LANE_EDGE = "#191919", "#666666", "#e3e3e3", "#b3b3b3"


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.option("--test-id", help="Test to draw (default: the first test that went OOB).")
@click.option("--strategy", type=click.Choice(available_strategies()), default=DEFAULT_STRATEGY)
@click.option("--oob-threshold", type=float, default=0.5, show_default=True)
@click.option("--data", type=click.Path(path_type=Path), help="Cache file (default: auto).")
@click.option("--out", type=click.Path(path_type=Path), help="PNG path (default: results/).")
def main(
    test_id: str | None, strategy: str, oob_threshold: float, data: Path | None, out: Path | None
) -> None:
    """Plot one SensoDat test with the observed and the predicted OOB road point."""
    try:
        executions, _ = load_executions(data)
    except DatasetError as error:
        raise click.ClickException(str(error)) from error
    if test_id is None:
        target = next(e for e in executions if observed_oob_index(e, oob_threshold) != -1)
    else:
        matches = [e for e in executions if e.test_id == test_id]
        if not matches:
            raise click.ClickException(f"test {test_id!r} not found")
        target = matches[0]

    model = create_strategy(strategy, Settings(strategy=strategy, oob_threshold=oob_threshold))
    model.fit([e for e in executions if e is not target])
    road, path = target.road.points, target.trajectory.points
    predicted = sanitize_prediction(model.predict(target.road), len(road))
    observed = observed_oob_index(target, oob_threshold)
    first_oob = first_oob_position(road, path, oob_threshold)

    fig, ax = plt.subplots(figsize=(7, 7))
    for part in shapely.get_parts(right_lane_polygon(road)):
        ax.fill(
            *part.exterior.xy,
            fc=LANE,
            ec=LANE_EDGE,
            lw=0.8,
            label="lane (5 m, right of centre line)",
        )
    ax.plot(road[:, 0], road[:, 1], "--", color=MUTED, lw=1, label="centre line (road points)")
    ax.plot(path[:, 0], path[:, 1], color=TRAJECTORY, lw=2, label="car trajectory")
    ax.annotate("start", road[0], textcoords="offset points", xytext=(6, 6), color=TEXT)
    if first_oob is not None:
        x, y = path[first_oob]
        size = 2 * CAR_HALF_SIZE_M
        car = Rectangle((x - size / 2, y - size / 2), size, size, fill=False, ec=TEXT, lw=1.5)
        ax.add_patch(car)
    # Labels go on opposite sides so the two points never share one spot.
    for index, color, marker, name, offset, align in (
        (observed, OBSERVED, "o", "observed OOB", (-9, -14), "right"),
        (predicted, PREDICTED, "X", "predicted", (9, 7), "left"),
    ):
        if index != -1:
            ax.scatter(
                *road[index],
                s=90,
                color=color,
                marker=marker,
                zorder=5,
                edgecolors="white",
                linewidths=1.5,
                label=f"{name}: index {index}",
            )
            ax.annotate(
                f"{name} {index}",
                road[index],
                textcoords="offset points",
                xytext=offset,
                ha=align,
                color=TEXT,
                fontsize=9,
            )

    ax.set_title(
        f"{target.test_id}: observed OOB index {observed}, predicted {predicted} ({strategy})",
        color=TEXT,
        fontsize=10,
        loc="left",
    )
    ax.set_xlabel("x (m)", color=MUTED)
    ax.set_ylabel("y (m)", color=MUTED)
    ax.set_aspect("equal")
    ax.grid(color="#f0f0f0", lw=0.8)
    for spine in ax.spines.values():
        spine.set_color("#cccccc")
    ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1.0), fontsize=8, frameon=False)
    fig.text(
        0.01,
        0.01,
        f"Box = car (2 m x 2 m) at the first OOB position; -1 = test passes. "
        f"OOB = more than {oob_threshold:.0%} of the car outside the lane.",
        fontsize=7,
        color=MUTED,
    )

    path_out = (
        out or REPO_ROOT / "results" / f"plot_{re.sub(r'[^A-Za-z0-9_-]+', '_', target.test_id)}.png"
    )
    path_out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path_out, dpi=130, bbox_inches="tight")
    click.echo(f"Observed {observed}, predicted {predicted}. Saved {path_out}")


if __name__ == "__main__":
    main()
