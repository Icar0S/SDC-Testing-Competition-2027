"""Path 8: a convolutional hazard model, trained on the Frenetic roads of Path 4.

The question (docs/status-and-roadmap.md, section 4, step 2): Path 4's
gradient boosting hazard model, trained on the 18,168 roads of the Frenetic
collections and never on ours, ranks our roads with AUC 0.840, and 80 % right
pass/fail decisions needs about 0.865. Every new input tried on it moved the
AUC by less than 0.01. Gradient boosting looks at one road point at a time,
through hand-made windows. Does a model that reads the whole road, a 1D
convolutional network over the same per-point inputs, rank our roads better,
alone or averaged with the boosted models?

The model is the same kind of model as Path 4's: one hazard per road point,
P(the car first leaves the lane here | it has not yet), with the same likelihood
(each point the car reached in lane is a 0, the exit point a 1). Only the
function from the inputs to the hazard changes: residual blocks of dilated
convolutions that see about 60 road points behind and ahead.

Our 866 roads are never used to choose anything but the threshold (as in Path
4). The network's settings are chosen on held-out Frenetic roads, before any
of ours is scored.

Parts:

* ``--part inputs``: once (about 10 minutes). Every point's inputs for the
  Frenetic roads and ours: ``path4_more_data.py``'s ``--context`` inputs (48)
  and the signed curvature. Also Path 4's ``mixed`` ensemble (8 boosted
  models, fitted exactly as there) and its per-point logits on our roads.
* ``--part train``: the network, 5 models: the Frenetic roads in 5 groups, each
  model trained on 4 and stopped early on the fifth (about 10 minutes each).
  ``--folds 0`` trains only the first, to compare settings on its held-out
  roads; ``--grouping 1 --tag g1`` trains 5 more on another split.
* ``--part boost-folds``: one boosted model per group, like the networks (63
  leaves, 100 rows per leaf, ``--context``), for a fair comparison on held-out
  Frenetic roads and for the blend weight.
* ``--part blend``: the networks' weight in an average with the boosted model,
  chosen on the Frenetic roads that neither model saw.
* ``--part numpy-check``: the networks in numpy alone, as the image would run
  them: the same logits as torch, and the time for one road.
* ``--part evaluate``: the 5 seeds x 5 folds of Path 4 on our roads, with the
  three threshold rules: ``mixed``, the networks, and their averages.
* ``--part answers``: which road point to answer, under scores like
  ``1 / (1 + |error|)``: the median, the likeliest point, or the point with the
  best expected score; chosen on the Frenetic roads, checked on ours.
* ``--part export``: the image's model file (``conv_hazard`` in the tool): the
  networks of one run, the speed model their inputs came from, and the built-in
  threshold; then the tool reads it back and must give the run's inputs,
  logits and threshold on our roads.

Run from the repository root (needs the cache of Path 4's ``--part fetch``):

    uv run --with scikit-learn python experiments/path8_sequence_model.py --part inputs
    uv run --with torch python experiments/path8_sequence_model.py --part train
    uv run --with torch python experiments/path8_sequence_model.py --part train \
        --grouping 1 --tag g1
    uv run --with scikit-learn python experiments/path8_sequence_model.py --part boost-folds
    uv run python experiments/path8_sequence_model.py --part blend
    uv run python experiments/path8_sequence_model.py --part numpy-check
    uv run python experiments/path8_sequence_model.py --part evaluate --tags ",+g1"
    uv run python experiments/path8_sequence_model.py --part answers --tag ambiegen
    uv run python experiments/path8_sequence_model.py --part export --tag ambiegen
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Sequence
from itertools import pairwise
from pathlib import Path
from typing import Any

import click
import numpy as np
from numpy.typing import NDArray

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from next_steps_probes import auc
from path2_margins import evaluate
from path4_more_data import (
    ENSEMBLE,
    EXTRA,
    RESULTS,
    SEEDS,
    ContextProbe,
    Data,
    ExtraRows,
    boost_settings,
    fold_speed_model,
    save_results,
)

from sdc_minimizer.config import Settings
from sdc_minimizer.geometry import NO_OOB
from sdc_minimizer.strategies.curve_danger import (
    CURVATURE_WINDOW,
    _sigmoid,
    calibrated_threshold,
    find_curves,
    first_oob_distribution,
    median_index,
)
from sdc_minimizer.strategies.speed_hazard import SpeedHazard

INPUTS = RESULTS / "path8_inputs.npz"
#: The AmbieGen roads' inputs (``--part inputs-ambiegen``), for ``--part train --ambiegen``.
AMBIEGEN = RESULTS / "path8_inputs_ambiegen.npz"
#: Groups of the Frenetic roads: each network is stopped early on one.
GROUPS = 5
#: Threshold rules (see ``path4_more_data.threshold_by``).
RULES = ("calibrated", "tuned", "rate")
#: The network's settings (``--net`` changes them).
NET_SETTINGS: dict[str, Any] = {
    "width": 64,  # channels of every block
    "kernel": 5,
    "dilations": "1-2-4-8-16",  # one residual block each: about 62 points each way
    "dropout": 0.1,
    "lr": 2e-3,
    "weight_decay": 1e-4,
    "batch": 64,
    "epochs": 40,
    "patience": 6,  # epochs without a better held-out loss before stopping
    "inputs": "all",  # "all": the 48 inputs and the curvature; "raw": curvature-based only
}
#: The boosted models of ``--part boost-folds``: Path 4's best single model.
FOLD_BOOST = "max_leaf_nodes=63,min_samples_leaf=100"
#: The image's model file (``--part export``), read by the tool's ``conv_hazard``.
SHIPPED = Path(__file__).resolve().parents[1] / "tool/src/sdc_minimizer/models/conv_hazard.npz"
#: ``--part answers``: answer rules; ``best@c`` maximizes the expected ``1 / (1 + |error| / c)``.
ANSWER_RULES = ("median", "likeliest", "best@1", "best@2", "best@5")


# --- inputs ---------------------------------------------------------------------------


def padded(features: Sequence[NDArray[np.float64]]) -> NDArray[np.float32]:
    """Stack per-road inputs into one zero-padded ``(roads, longest, columns)`` array."""
    longest = max(len(f) for f in features)
    out = np.zeros((len(features), longest, features[0].shape[1]), dtype=np.float32)
    for i, f in enumerate(features):
        out[i, : len(f)] = f
    return out


def road_inputs(probe: ContextProbe, points: NDArray[np.float64]) -> NDArray[np.float64]:
    """The 48 inputs of Path 4's ``--context`` models, then the signed curvature (x10)."""
    kappa = find_curves(points)[0]
    return np.hstack([probe.point_features(points), 10.0 * kappa[:, None]])


def part_inputs(seed: int) -> None:
    """Every point's inputs, and Path 4's ``mixed`` ensemble on our roads."""
    from sklearn.ensemble import HistGradientBoostingClassifier

    oob_threshold = 0.5
    data = Data.load(EXTRA, oob_threshold)
    print(data.describe(oob_threshold), flush=True)
    executions, extra = data.executions, data.extra

    # The speed model and the inputs, exactly as path4_more_data.py --part boost --context.
    start = time.perf_counter()
    speed = fold_speed_model([], [], extra, np.flatnonzero(data.same), 2000, 0)
    probe = ContextProbe(Settings(seed=0, oob_threshold=oob_threshold))
    probe.speed = speed
    plain = SpeedHazard.point_features(probe, executions[0].road.points).shape[1]

    # Path 4's mixed ensemble: the same rows and models as its pre-trained ``mixed frenetic``.
    rows = ExtraRows.build(probe, extra, 0.1, 0)
    frenetic = np.char.find(extra.names.astype(str), "frenetic") >= 0
    chosen = np.flatnonzero(frenetic[rows.road])
    x, y, w = rows.x[chosen], rows.y[chosen], rows.w[chosen]
    del rows
    own = [road_inputs(probe, e.road.points) for e in executions]
    stacked = np.vstack(own)[:, :-1]
    logits = []
    for change in ENSEMBLE:
        for width in (plain, stacked.shape[1]):
            settings = boost_settings(change)
            booster = HistGradientBoostingClassifier(**settings, random_state=seed)
            booster.fit(x[:, :width], y, sample_weight=w)
            logits.append(booster.decision_function(stacked[:, :width]))
            print(
                f"   mixed member {len(logits)}/8: {time.perf_counter() - start:.0f} s", flush=True
            )
    del x, y, w

    # The Frenetic roads the boosted models learned from: not starting outside, long enough.
    kept = np.flatnonzero(
        frenetic
        & ~extra.at_start
        & np.array([len(e.road) >= 2 * CURVATURE_WINDOW + 1 for e in extra.executions])
    )
    theirs = [road_inputs(probe, extra.executions[i].road.points) for i in kept]
    ruled = [probe.start_answer(e.road.points) for e in executions]
    np.savez(
        INPUTS,
        x=padded(theirs),
        length=np.array([len(f) for f in theirs]),
        label=extra.labels[kept],
        collection=extra.names[kept].astype(str),
        own_x=padded(own),
        own_length=np.array([len(f) for f in own]),
        observed=data.observed,
        ruled=np.array([NO_OOB if r is None else r for r in ruled]),
        is_ruled=np.array([r is not None for r in ruled]),
        mixed=np.mean(logits, axis=0),
        plain=plain,
    )
    print(
        f"   {len(kept)} Frenetic roads (of {int(frenetic.sum())}), {len(own)} of ours, "
        f"{own[0].shape[1]} inputs; {time.perf_counter() - start:.0f} s -> {INPUTS}",
        flush=True,
    )


def load_inputs(*names: str) -> dict[str, Any]:
    """The arrays of ``--part inputs``: all of them, or only ``names`` (less memory)."""
    if not INPUTS.exists():
        raise click.ClickException(f"{INPUTS} is missing: run --part inputs first")
    with np.load(INPUTS) as saved:
        return {name: saved[name] for name in (names or saved.files)}


def part_inputs_ambiegen() -> None:
    """The same inputs for the AmbieGen roads of Path 4 (with the same speed model)."""
    oob_threshold = 0.5
    data = Data.load(EXTRA, oob_threshold)
    extra = data.extra
    start = time.perf_counter()
    speed = fold_speed_model([], [], extra, np.flatnonzero(data.same), 2000, 0)
    probe = ContextProbe(Settings(seed=0, oob_threshold=oob_threshold))
    probe.speed = speed
    frenetic = np.char.find(extra.names.astype(str), "frenetic") >= 0
    kept = np.flatnonzero(
        ~frenetic
        & ~extra.at_start
        & np.array([len(e.road) >= 2 * CURVATURE_WINDOW + 1 for e in extra.executions])
    )
    theirs = [road_inputs(probe, extra.executions[i].road.points).astype(np.float32) for i in kept]
    np.savez(
        AMBIEGEN,
        x=padded(theirs),
        length=np.array([len(f) for f in theirs]),
        label=extra.labels[kept],
        collection=extra.names[kept].astype(str),
    )
    lengths = [len(f) for f in theirs]
    print(
        f"   {len(kept)} AmbieGen roads (of {int((~frenetic).sum())}), "
        f"{np.mean(extra.labels[kept] != NO_OOB):.1%} failing, {min(lengths)} to "
        f"{max(lengths)} points; {time.perf_counter() - start:.0f} s -> {AMBIEGEN}",
        flush=True,
    )


def with_ambiegen(data: dict[str, Any]) -> tuple[dict[str, Any], NDArray[np.int64]]:
    """Our inputs and the Frenetic roads', then the AmbieGen roads', with one more column.

    The column says which generator built the road: 1 for AmbieGen, 0 for the
    Frenetic roads and ours. AmbieGen roads longer than the Frenetic roads (197
    points) are cut there: an exit after the cut counts as none within it, which
    is the hazard likelihood of a road observed up to the cut (censored), so
    nothing is learned wrong. Returns the data and the indices of the AmbieGen
    roads in it.
    """
    if not AMBIEGEN.exists():
        raise click.ClickException(f"{AMBIEGEN} is missing: run --part inputs-ambiegen first")
    more = np.load(AMBIEGEN)
    n, longest, width = data["x"].shape
    m = len(more["length"])
    x = np.zeros((n + m, longest, width + 1), dtype=np.float32)  # filled in place: less memory
    x[:n, :, :-1] = data["x"]
    for start in range(0, m, 2000):
        part = more["x"][start : start + 2000, :longest]
        x[n + start : n + start + len(part), : part.shape[1], :-1] = part
    x[n:, :, -1] = 1.0
    cut_label = np.where(more["label"] >= longest, NO_OOB, more["label"])
    joined = dict(data)
    joined["x"] = x
    joined["length"] = np.concatenate([data["length"], np.minimum(more["length"], longest)])
    joined["label"] = np.concatenate([data["label"], cut_label])
    own = np.zeros((*data["own_x"].shape[:2], width + 1), dtype=np.float32)
    own[:, :, :-1] = data["own_x"]
    joined["own_x"] = own
    print(
        f"   + {m} AmbieGen roads, {np.mean(cut_label != NO_OOB):.1%} failing within "
        f"{longest} points",
        flush=True,
    )
    return joined, np.arange(n, n + m)


def groups_of(n: int, grouping: int = 0) -> NDArray[np.int64]:
    """The group (0 to GROUPS - 1) of every Frenetic road: the same in every part.

    ``grouping`` 0 is the one ``--part boost-folds`` uses; others split the
    roads differently, for more networks.
    """
    return np.random.default_rng([8, grouping]).permutation(n) % GROUPS


def observed_rows(length: NDArray[np.int64], label: NDArray[np.int64]) -> NDArray[np.int64]:
    """How many points of each road the car reached in lane, plus its exit point."""
    return np.where(label == NO_OOB, length, label + 1)


# --- the network ----------------------------------------------------------------------


def net_settings(overrides: str) -> dict[str, Any]:
    """NET_SETTINGS with ``key=value,...`` overrides."""
    settings = dict(NET_SETTINGS)
    for item in filter(None, overrides.split(",")):
        key, _, value = item.partition("=")
        if key not in settings:
            raise click.ClickException(f"unknown network setting {key!r}")
        if isinstance(settings[key], str):
            settings[key] = value
        else:
            number = float(value)
            settings[key] = int(number) if number.is_integer() else number
    return settings


def columns_of(settings: dict[str, Any], plain: int, total: int) -> NDArray[np.int64]:
    """The input columns the network reads.

    ``all``: all of them. ``raw``: only those that need no hand-made curve
    detection: the signed curvature, the curvature dynamics (group C), the
    predicted speed and the road context (the speed model's windows).
    """
    if settings["inputs"] == "all":
        return np.arange(total)
    if settings["inputs"] == "raw":
        groups_c_and_s = np.arange(plain - 11, plain - 5)  # C (3) and S (3) of speed_hazard
        context = np.arange(plain, total - 1)
        return np.concatenate([groups_c_and_s, context, [total - 1]])
    raise click.ClickException(f"unknown inputs {settings['inputs']!r}")


def build_net(channels: int, settings: dict[str, Any]) -> Any:
    import torch
    from torch import nn

    width, kernel = int(settings["width"]), int(settings["kernel"])
    dilations = [int(d) for d in str(settings["dilations"]).split("-")]

    class Block(nn.Module):
        """LayerNorm, a dilated convolution, GELU and a 1x1 mix, added back."""

        def __init__(self, dilation: int) -> None:
            super().__init__()
            self.norm = nn.LayerNorm(width)
            self.conv = nn.Conv1d(
                width, width, kernel, dilation=dilation, padding=dilation * (kernel - 1) // 2
            )
            self.mix = nn.Conv1d(width, width, 1)
            self.drop = nn.Dropout(float(settings["dropout"]))

        def forward(self, h: torch.Tensor, m: torch.Tensor) -> torch.Tensor:
            # Masked again after the norm: the convolution must read zeros past the road's end.
            z = self.norm(h.transpose(1, 2)).transpose(1, 2) * m
            return (h + self.drop(self.mix(nn.functional.gelu(self.conv(z))))) * m

    class Net(nn.Module):
        """Per-point hazard logits of ``(roads, channels, points)`` inputs."""

        def __init__(self) -> None:
            super().__init__()
            self.inp = nn.Conv1d(channels, width, 1)
            self.blocks = nn.ModuleList([Block(d) for d in dilations])
            self.norm = nn.LayerNorm(width)
            self.out = nn.Linear(width, 1)

        def forward(self, x: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
            m = mask[:, None, :]
            h = self.inp(x) * m
            for block in self.blocks:
                h = block(h, m)  # padding stays zero: it never leaks into the road
            return self.out(nn.functional.gelu(self.norm(h.transpose(1, 2)))).squeeze(-1)

    return Net()


def hazard_loss(logits: Any, observed: Any, exit_at: Any) -> Any:
    """The hazard model's likelihood, summed over the observed points of each road.

    ``observed[r, t]`` is 1 for the points the car reached in lane and its exit
    point; ``exit_at[r, t]`` is 1 at the exit point only.
    """
    import torch

    per_point = torch.nn.functional.binary_cross_entropy_with_logits(
        logits, exit_at, reduction="none"
    )
    return (per_point * observed).sum() / logits.shape[0]


def road_p_fail(logits: NDArray[np.float64], length: NDArray[np.int64]) -> NDArray[np.float64]:
    """1 - P(no exit on any point of the road), from per-point hazard logits."""
    mask = np.arange(logits.shape[1])[None, :] < length[:, None]
    log_pass = np.where(mask, -np.logaddexp(0.0, logits), 0.0).sum(axis=1)
    return 1.0 - np.exp(log_pass)


def held_out_scores(
    logits: NDArray[np.float64], length: NDArray[np.int64], label: NDArray[np.int64]
) -> dict[str, float]:
    """Loss per road and the road AUC of per-point logits on held-out roads."""
    seen = observed_rows(length, label)
    t = np.arange(logits.shape[1])[None, :]
    mask = t < seen[:, None]
    target = (t == label[:, None]) & (label[:, None] != NO_OOB)
    nll = np.where(mask, np.logaddexp(0.0, logits) - target * logits, 0.0).sum(axis=1)
    return {"loss": float(nll.mean()), "auc": auc(road_p_fail(logits, length), label != NO_OOB)}


def train_one(
    data: dict[str, Any],
    columns: NDArray[np.int64],
    train: NDArray[np.int64],
    held: NDArray[np.int64],
    settings: dict[str, Any],
    seed: int,
) -> tuple[Any, list[dict[str, float]], Any]:
    """Train one network on ``train``, stopping on ``held``; return it, its history, scaling."""
    import torch

    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    x_all, length, label = data["x"], data["length"], data["label"]
    longest = x_all.shape[1]
    sample = rng.choice(train, size=min(3000, len(train)), replace=False)  # for the scaling
    valid = np.arange(longest)[None, :] < length[sample][:, None]
    flat = x_all[sample][:, :, columns][valid]
    mean, std = flat.mean(axis=0), flat.std(axis=0) + 1e-6
    del flat

    def tensors(roads: NDArray[np.int64]) -> tuple[Any, Any, Any, Any]:
        t = np.arange(longest)[None, :]
        mask = t < length[roads][:, None]
        x = np.empty((len(roads), len(columns), longest), dtype=np.float32)
        for start in range(0, len(roads), 1000):  # in blocks: no full-size temporary copies
            block = roads[start : start + 1000]
            z = (x_all[block][:, :, columns] - mean) / std
            z *= mask[start : start + 1000, :, None]
            x[start : start + len(block)] = z.transpose(0, 2, 1)
        seen = t < observed_rows(length[roads], label[roads])[:, None]
        exit_at = (t == label[roads][:, None]) & (label[roads][:, None] != NO_OOB)
        return (
            torch.from_numpy(x),
            torch.from_numpy(mask.astype(np.float32)),
            torch.from_numpy(seen.astype(np.float32)),
            torch.from_numpy(exit_at.astype(np.float32)),
        )

    x_train, m_train, s_train, e_train = tensors(train)
    x_held, m_held, _, _ = tensors(held)
    net = build_net(len(columns), settings)
    optimizer = torch.optim.AdamW(
        net.parameters(), lr=float(settings["lr"]), weight_decay=float(settings["weight_decay"])
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, factor=0.5, patience=2)
    batch, history = int(settings["batch"]), []
    best, best_state, waited = np.inf, None, 0
    for epoch in range(int(settings["epochs"])):
        began = time.perf_counter()
        net.train()
        order = rng.permutation(len(train))
        total = 0.0
        for start in range(0, len(order), batch):
            pick = torch.from_numpy(order[start : start + batch])
            logits = net(x_train[pick], m_train[pick])
            loss = hazard_loss(logits, s_train[pick], e_train[pick])
            optimizer.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.parameters(), 5.0)
            optimizer.step()
            total += float(loss) * len(pick)
        held_logits = predict(net, x_held, m_held)
        scores = held_out_scores(held_logits, length[held], label[held])
        scheduler.step(scores["loss"])
        history.append({"epoch": epoch + 1, "train_loss": total / len(train), **scores})
        print(
            f"      epoch {epoch + 1:2d}: train {total / len(train):.4f}, held-out "
            f"{scores['loss']:.4f}, AUC {scores['auc']:.4f} ({time.perf_counter() - began:.0f} s)",
            flush=True,
        )
        if scores["loss"] < best - 1e-4:
            best, waited = scores["loss"], 0
            best_state = {k: v.detach().clone() for k, v in net.state_dict().items()}
        else:
            waited += 1
            if waited >= int(settings["patience"]):
                break
    net.load_state_dict(best_state)
    return net, history, (mean, std)


def predict(net: Any, x: Any, mask: Any, batch: int = 256) -> NDArray[np.float64]:
    """Per-point logits, ``(roads, points)``."""
    import torch

    net.eval()
    out = []
    with torch.no_grad():
        for start in range(0, x.shape[0], batch):
            out.append(net(x[start : start + batch], mask[start : start + batch]).numpy())
    return np.concatenate(out).astype(np.float64)


def scaled(
    x: NDArray[np.float32], length: NDArray[np.int64], columns: NDArray[np.int64], scaling: Any
) -> tuple[Any, Any]:
    import torch

    mean, std = scaling
    mask = np.arange(x.shape[1])[None, :] < length[:, None]
    z = np.where(mask[:, :, None], (x[:, :, columns] - mean) / std, 0.0).astype(np.float32)
    return (
        torch.from_numpy(z).transpose(1, 2).contiguous(),
        torch.from_numpy(mask.astype(np.float32)),
    )


def part_train(
    overrides: str, folds: Sequence[int], tag: str, threads: int, grouping: int, ambiegen: bool
) -> None:
    import torch

    torch.set_num_threads(threads)
    settings = net_settings(overrides)
    data = load_inputs()
    frenetic_roads, own_width = len(data["length"]), data["own_x"].shape[1]
    groups = groups_of(frenetic_roads, grouping)
    extra_training = np.zeros(0, dtype=np.int64)  # roads that always train, never held out
    if ambiegen:
        if settings["inputs"] != "all":
            raise click.ClickException("--ambiegen needs the inputs 'all'")
        data, extra_training = with_ambiegen(data)
    columns = columns_of(settings, int(data["plain"]), data["x"].shape[2])
    print(f"   network: {settings}; {len(columns)} input columns", flush=True)
    own_x = data["own_x"]
    if own_x.shape[1] < data["x"].shape[1]:  # pad our roads to the same length
        own_x = np.pad(own_x, ((0, 0), (0, data["x"].shape[1] - own_x.shape[1]), (0, 0)))
    own_logits, oof = [], np.full((frenetic_roads, data["x"].shape[1]), np.nan)
    histories, weights = {}, {}  # weights: every network's parameters and input scaling
    for k in folds:
        began = time.perf_counter()
        train, held = np.flatnonzero(groups != k), np.flatnonzero(groups == k)
        train = np.concatenate([train, extra_training])
        print(f"   model {k + 1}/{GROUPS}: {len(train)} roads, {len(held)} held out", flush=True)
        net, history, scaling = train_one(
            data, columns, train, held, settings, seed=k + GROUPS * grouping
        )
        histories[k] = history
        for name, value in net.state_dict().items():
            weights[f"net{k}/{name}"] = value.numpy()
        weights[f"net{k}/mean"], weights[f"net{k}/std"] = scaling
        oof[held] = predict(net, *scaled(data["x"][held], data["length"][held], columns, scaling))
        own = predict(net, *scaled(own_x, data["own_length"], columns, scaling))
        own_logits.append(own[:, :own_width])
        best = min(history, key=lambda h: h["loss"])
        print(
            f"   model {k + 1}: best epoch {best['epoch']}, held-out loss {best['loss']:.4f}, "
            f"AUC {best['auc']:.4f}; {time.perf_counter() - began:.0f} s",
            flush=True,
        )
    stem = f"path8_net_{tag}" if tag else "path8_net"
    np.savez(
        RESULTS / f"{stem}.npz",
        own=np.array(own_logits),
        oof=oof,
        folds=np.array(list(folds)),
        grouping=grouping,
        ambiegen=ambiegen,
        columns=columns,
        **weights,
    )
    with (RESULTS / f"{stem}.json").open("w", encoding="utf-8") as handle:
        json.dump({"settings": settings, "history": histories}, handle, indent=1)
    if len(folds) == GROUPS:
        print(f"   out-of-group AUC on all Frenetic roads: {oof_auc(load_inputs(), oof):.4f}")
    print(f"   -> {RESULTS / f'{stem}.npz'}")


def oof_auc(data: dict[str, Any], logits: NDArray[np.float64]) -> float:
    return auc(road_p_fail(np.nan_to_num(logits), data["length"]), data["label"] != NO_OOB)


# --- boosted models per group ---------------------------------------------------------


def part_boost_folds(seed: int, keep: float = 0.1) -> None:
    """One boosted model per group of Frenetic roads, as the networks are trained."""
    from sklearn.ensemble import HistGradientBoostingClassifier

    data = load_inputs()
    x_all, length, label = data["x"], data["length"], data["label"]
    groups = groups_of(len(length))
    width = x_all.shape[2] - 1  # Path 4's --context inputs, without the signed curvature
    rng = np.random.default_rng([seed, 1])
    seen = observed_rows(length, label)
    rows_road, rows_point, rows_y, rows_w = [], [], [], []
    for r in range(len(length)):
        in_lane = seen[r] - (label[r] != NO_OOB)
        chosen = np.flatnonzero(rng.random(in_lane) < keep)
        y, w = np.zeros(len(chosen)), np.full(len(chosen), 1.0 / keep)
        if label[r] != NO_OOB:
            chosen, y, w = np.append(chosen, label[r]), np.append(y, 1.0), np.append(w, 1.0)
        rows_road.append(np.full(len(chosen), r))
        rows_point.append(chosen)
        rows_y.append(y)
        rows_w.append(w)
    road, point = np.concatenate(rows_road), np.concatenate(rows_point)
    y, w = np.concatenate(rows_y), np.concatenate(rows_w)
    x = x_all[road, point, :width]
    oof = np.full(x_all.shape[:2], np.nan)
    settings = boost_settings(FOLD_BOOST)
    for k in range(GROUPS):
        began = time.perf_counter()
        fit_rows = groups[road] != k
        booster = HistGradientBoostingClassifier(**settings, random_state=seed)
        booster.fit(x[fit_rows], y[fit_rows], sample_weight=w[fit_rows])
        held = np.flatnonzero(groups == k)
        flat = x_all[held][:, :, :width].reshape(-1, width)
        oof[held] = booster.decision_function(flat).reshape(len(held), -1)
        scores = held_out_scores(oof[held], length[held], label[held])
        print(
            f"   boosted model {k + 1}/{GROUPS}: held-out loss {scores['loss']:.4f}, "
            f"AUC {scores['auc']:.4f}; {time.perf_counter() - began:.0f} s",
            flush=True,
        )
    np.savez(RESULTS / "path8_boost_folds.npz", oof=oof)
    print(f"   out-of-group AUC on all Frenetic roads: {oof_auc(data, oof):.4f}")


def part_blend(tag: str) -> None:
    """The networks' weight in an average with a boosted model, chosen on Frenetic roads only.

    Every Frenetic road has the logits of a network and of a boosted model that
    never saw it (``--part train`` and ``--part boost-folds``). The weight with
    the lowest loss on them is the one ``--part evaluate --blend`` should use.
    """
    data = load_inputs()
    stem = f"path8_net_{tag}" if tag else "path8_net"
    net = np.load(RESULTS / f"{stem}.npz")["oof"]
    boost = np.load(RESULTS / "path8_boost_folds.npz")["oof"]
    if np.isnan(net).any() or np.isnan(boost).any():
        raise click.ClickException(
            "both need all 5 groups: run --part train and --part boost-folds"
        )
    length, label = data["length"], data["label"]
    print("   network weight: held-out loss, AUC (Frenetic roads, out of group)")
    best = None
    for weight in np.linspace(0.0, 1.0, 11):
        scores = held_out_scores(weight * net + (1 - weight) * boost, length, label)
        print(f"   {weight:.1f}: {scores['loss']:.4f}, {scores['auc']:.4f}")
        if best is None or scores["loss"] < best[1]:
            best = (weight, scores["loss"])
    print(f"   lowest loss at weight {best[0]:.1f}")


# --- the network in numpy, as the image would run it -----------------------------------


def _erf(x: NDArray[np.float64]) -> NDArray[np.float64]:
    """Abramowitz and Stegun 7.1.26: largest error 1.5e-7."""
    t = 1.0 / (1.0 + 0.3275911 * np.abs(x))
    poly = t * (
        0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429)))
    )
    return np.sign(x) * (1.0 - poly * np.exp(-x * x))


def _gelu(x: NDArray[np.float64]) -> NDArray[np.float64]:
    return 0.5 * x * (1.0 + _erf(x / np.sqrt(2.0)))


def _layer_norm(h: NDArray[np.float64], gamma: Any, beta: Any) -> NDArray[np.float64]:
    mean = h.mean(axis=-1, keepdims=True)
    var = h.var(axis=-1, keepdims=True)
    return (h - mean) / np.sqrt(var + 1e-5) * gamma + beta


def numpy_logits(
    weights: dict[str, NDArray[Any]], k: int, x: NDArray[np.float64], settings: dict[str, Any]
) -> NDArray[np.float64]:
    """One road's per-point logits from network ``k``, in numpy only.

    ``x`` is the road's ``(points, columns)`` inputs, the columns the network
    reads, not yet scaled.
    """
    w = {
        name.removeprefix(f"net{k}/"): v
        for name, v in weights.items()
        if name.startswith(f"net{k}/")
    }
    kernel = int(settings["kernel"])
    z = (x - w["mean"]) / w["std"]
    h = z @ w["inp.weight"][:, :, 0].T + w["inp.bias"]
    n = len(h)
    for b, d in enumerate(int(d) for d in str(settings["dilations"]).split("-")):
        p = f"blocks.{b}."
        u = _layer_norm(h, w[p + "norm.weight"], w[p + "norm.bias"])
        pad = d * (kernel - 1) // 2
        u = np.pad(u, ((pad, pad), (0, 0)))
        taps = np.hstack([u[j * d : j * d + n] for j in range(kernel)])  # (points, kernel x width)
        conv = w[p + "conv.weight"]  # (out, in, kernel)
        u = taps @ conv.transpose(0, 2, 1).reshape(conv.shape[0], -1).T + w[p + "conv.bias"]
        h = h + _gelu(u) @ w[p + "mix.weight"][:, :, 0].T + w[p + "mix.bias"]
    u = _gelu(_layer_norm(h, w["norm.weight"], w["norm.bias"]))
    return (u @ w["out.weight"].T)[:, 0] + w["out.bias"][0]


def part_numpy_check(tag: str) -> None:
    """The numpy networks give the saved logits on our roads; how long one road takes."""
    stem = f"path8_net_{tag}" if tag else "path8_net"
    saved = dict(np.load(RESULTS / f"{stem}.npz"))
    with (RESULTS / f"{stem}.json").open(encoding="utf-8") as handle:
        settings = json.load(handle)["settings"]
    data = load_inputs()
    columns = saved["columns"]
    largest = 0.0
    for j, k in enumerate(saved["folds"]):
        for i in range(len(data["own_length"])):
            x = data["own_x"][i, : data["own_length"][i]][:, columns].astype(np.float64)
            logits = numpy_logits(saved, int(k), x, settings)
            largest = max(largest, float(np.abs(logits - saved["own"][j, i, : len(x)]).max()))
    x = data["own_x"][0][:, columns].astype(np.float64)
    began = time.perf_counter()
    for _ in range(50):
        for k in saved["folds"]:
            numpy_logits(saved, int(k), x, settings)
    per_road = (time.perf_counter() - began) / 50 * 1e3
    print(
        f"   numpy against torch on our {len(data['own_length'])} roads: largest logit "
        f"difference {largest:.2e}; one road through all {len(saved['folds'])} networks: "
        f"{per_road:.2f} ms"
    )


# --- evaluate -------------------------------------------------------------------------


def distributions_of(
    logits: NDArray[np.float64], length: NDArray[np.int64]
) -> list[tuple[NDArray[np.float64], float]]:
    return [
        first_oob_distribution(_sigmoid(row[:n])) for row, n in zip(logits, length, strict=True)
    ]


def part_evaluate(seeds: Sequence[int], tags: Sequence[str], blends: Sequence[float]) -> None:
    data = load_inputs()
    observed, length = data["observed"], data["own_length"]
    ruled = [
        None if not r else int(a) for r, a in zip(data["is_ruled"], data["ruled"], strict=True)
    ]
    bounds = list(pairwise(np.cumsum([0, *length])))
    longest = data["own_x"].shape[1]
    mixed = np.zeros((len(length), longest))
    for i, (a, b) in enumerate(bounds):
        mixed[i, : b - a] = data["mixed"][a:b]
    models: dict[str, NDArray[np.float64]] = {"mixed": mixed}
    for spec in tags:  # runs of --part train joined by "+" are averaged together
        own = []
        for tag in spec.split("+"):
            stem = f"path8_net_{tag}" if tag else "path8_net"
            path = RESULTS / f"{stem}.npz"
            if not path.exists():
                raise click.ClickException(f"{path} is missing: run --part train first")
            own.append(np.load(path)["own"])
        name = f"net {spec}" if spec else "net"
        # The networks averaged in logit, like Path 4's ensembles.
        models[name] = np.concatenate(own).mean(axis=0)
        for weight in blends:
            models[f"{name} + mixed {weight:g}"] = weight * models[name] + (1 - weight) * mixed
    failing = observed != NO_OOB
    results, saved = [], {}
    for name, logits in models.items():
        distributions = distributions_of(logits, length)
        for rule in RULES:
            variant = name if rule == "calibrated" else f"{name} {rule}"
            results += evaluate(variant, distributions, ruled, observed, rule, seeds, saved)
        p = [1.0 - p_pass for _, p_pass in distributions]
        print(f"   {name}: AUC on our roads {auc(np.where(data['is_ruled'], 1.0, p), failing):.4f}")
    chosen = list(dict.fromkeys(r["variant"] for r in results))
    save_results("path8_evaluate", 0.5, results, saved, observed, chosen)
    for name in chosen:
        right = [r["right"] for r in results if r["variant"] == name]
        print(f"   {name:24s} right decisions per seed: {min(right):.2%} to {max(right):.2%}")


# --- which road point to answer -----------------------------------------------------


def answer_of(p_first: NDArray[np.float64], rule: str) -> int:
    """The road point ``rule`` answers, given P(first OOB at i) (see ANSWER_RULES)."""
    if rule == "median":
        return median_index(p_first)
    if rule == "likeliest":
        return int(np.argmax(p_first))
    scale = float(rule.removeprefix("best@"))
    i = np.arange(len(p_first))
    gain = 1.0 / (1.0 + np.abs(i[:, None] - i[None, :]) / scale)
    return int(np.argmax(gain @ p_first))


def localization(answers: NDArray[np.int64], truth: NDArray[np.int64]) -> dict[str, float]:
    """How close the answers are to the true points of failing roads."""
    error = np.abs(answers - truth)
    return {
        "exact": float(np.mean(error == 0)),
        "within 1": float(np.mean(error <= 1)),
        "within 3": float(np.mean(error <= 3)),
        "median": float(np.median(error)),
        **{f"1/(1+e/{c})": float(np.mean(1.0 / (1.0 + error / c))) for c in (1, 2, 5)},
    }


def print_table(title: str, rows: dict[str, dict[str, float]]) -> None:
    print(title)
    columns = list(next(iter(rows.values())))
    print("   " + " " * 10 + "".join(f"{c:>11s}" for c in columns))
    for name, row in rows.items():
        print(f"   {name:10s}" + "".join(f"{row[c]:11.4f}" for c in columns))


def part_answers(tag: str, seeds: Sequence[int]) -> None:
    """Answer rules on the Frenetic roads out of group, then on ours (only failures found)."""
    data = load_inputs("length", "label", "observed", "own_length", "is_ruled", "ruled")
    stem = f"path8_net_{tag}" if tag else "path8_net"
    run = np.load(RESULTS / f"{stem}.npz")
    length, label, oof = data["length"], data["label"], run["oof"]
    failing = np.flatnonzero(label != NO_OOB)
    theirs = [first_oob_distribution(_sigmoid(oof[i, : length[i]]))[0] for i in failing]
    print_table(
        f"The {len(failing)} failing Frenetic roads, each scored by the network that did not "
        "learn from it:",
        {
            rule: localization(np.array([answer_of(p, rule) for p in theirs]), label[failing])
            for rule in ANSWER_RULES
        },
    )
    observed, own_length = data["observed"], data["own_length"]
    ruled = [
        None if not r else int(a) for r, a in zip(data["is_ruled"], data["ruled"], strict=True)
    ]
    distributions = distributions_of(run["own"].mean(axis=0), own_length)
    rows = {}
    for rule in ANSWER_RULES:
        found = {}
        results = evaluate(rule, distributions, ruled, observed, "calibrated", seeds, found)
        scores = []
        for seed in seeds:
            answers = found[f"{rule}/{seed}/answers"].copy()
            flagged = (answers != NO_OOB) & ~data["is_ruled"]
            chosen = np.flatnonzero(flagged)
            answers[chosen] = [answer_of(distributions[i][0], rule) for i in chosen]
            hit = (answers != NO_OOB) & (observed != NO_OOB)
            scores.append(localization(answers[hit], observed[hit]))
        rows[rule] = {
            "right": float(np.mean([r["right"] for r in results])),
            **{k: float(np.mean([s[k] for s in scores])) for k in scores[0]},
        }
    print_table(
        f"Our {len(observed)} roads, {len(seeds)} seeds x 5 folds, calibrated threshold; "
        "the failures found:",
        rows,
    )


# --- the image's model file -----------------------------------------------------------


def part_export(tag: str) -> None:
    """Write the image's model file; then the tool must read back the run's model."""
    from sdc_minimizer.strategies import conv_hazard

    stem = f"path8_net_{tag}" if tag else "path8_net"
    run = dict(np.load(RESULTS / f"{stem}.npz"))
    with (RESULTS / f"{stem}.json").open(encoding="utf-8") as handle:
        settings = json.load(handle)["settings"]
    nets = len(run["folds"])
    if list(run["folds"]) != list(range(nets)) or not bool(run["ambiegen"]):
        raise click.ClickException("export expects a full run of --part train --ambiegen")
    if settings["inputs"] != "all":
        raise click.ClickException("export expects networks that read all inputs")
    oob_threshold = 0.5
    data = Data.load(EXTRA, oob_threshold)
    # The speed model of --part inputs: the inputs the networks learned from.
    speed = fold_speed_model([], [], data.extra, np.flatnonzero(data.same), 2000, 0)
    inputs = load_inputs("own_x", "own_length", "observed", "is_ruled")
    observed, own_length, is_ruled = inputs["observed"], inputs["own_length"], inputs["is_ruled"]
    # The built-in threshold: the calibration of the averaged networks on our roads.
    p_fail = np.array(
        [1.0 - p_pass for _, p_pass in distributions_of(run["own"].mean(axis=0), own_length)]
    )
    threshold = calibrated_threshold(p_fail[~is_ruled], (observed != NO_OOB)[~is_ruled])
    arrays: dict[str, NDArray[Any]] = {
        name: value.astype(np.float32) for name, value in run.items() if name.startswith("net")
    }
    arrays |= {f"speed/{name}": value for name, value in speed.state().items()}
    arrays |= {
        "nets": np.array(nets),
        "dilations": np.array([int(d) for d in str(settings["dilations"]).split("-")]),
        "oob_threshold": np.array(oob_threshold),
        "threshold": np.array(threshold),
        "generator": np.array(0.0),  # the generator column: 0 = Frenetic, like our roads
    }
    SHIPPED.parent.mkdir(exist_ok=True)
    np.savez_compressed(SHIPPED, **arrays)
    print(
        f"   {nets} networks, built-in threshold {threshold:.4f}: "
        f"{SHIPPED.stat().st_size / 1e6:.2f} MB -> {SHIPPED}",
        flush=True,
    )

    # The tool reads it back: the same inputs, logits and threshold on our roads.
    conv_hazard.builtin_model.cache_clear()
    strategy = conv_hazard.ConvHazard(Settings(oob_threshold=oob_threshold))
    worst_input = worst_logit = 0.0
    for i, execution in enumerate(data.executions):
        n = int(own_length[i])
        x = strategy.point_features(execution.road.points)
        trained = inputs["own_x"][i, :n].astype(np.float64)
        worst_input = max(
            worst_input, float(np.max(np.abs(x[:, :-1] - trained) / (1.0 + np.abs(trained))))
        )
        logits = strategy.model.networks.logits(x)
        worst_logit = max(worst_logit, float(np.abs(logits - run["own"][:, i, :n].mean(0)).max()))
    strategy.fit(data.executions)
    print(
        f"   the tool on our {len(data.executions)} roads: largest input difference "
        f"{worst_input:.1e} (relative), largest logit difference {worst_logit:.1e}; "
        f"Initialize on all of them chooses {strategy.decision_threshold:.4f}"
    )


# --- main -----------------------------------------------------------------------------


@click.command()
@click.option(
    "--part",
    required=True,
    type=click.Choice(
        [
            "inputs",
            "inputs-ambiegen",
            "train",
            "boost-folds",
            "blend",
            "numpy-check",
            "evaluate",
            "answers",
            "export",
        ]
    ),
)
@click.option("--seeds", default=",".join(map(str, SEEDS)), show_default=True)
@click.option("--net", "overrides", default="", help="--part train: changes to NET_SETTINGS.")
@click.option(
    "--folds",
    default=",".join(map(str, range(GROUPS))),
    show_default=True,
    help="--part train: which models (groups held out) to train.",
)
@click.option(
    "--tag",
    default="",
    help="--part train: name of the run's results; --part answers, export: the run to use.",
)
@click.option(
    "--grouping", default=0, show_default=True, help="--part train: how the groups are drawn."
)
@click.option(
    "--ambiegen", is_flag=True, help="--part train: the AmbieGen roads train too, flagged."
)
@click.option(
    "--tags",
    default="",
    help="--part evaluate: the runs of --part train to score, comma-separated; "
    "runs joined by + are averaged (the first run's tag is empty: +g1).",
)
@click.option(
    "--blends",
    default="0.8,0.5",
    show_default=True,
    help="--part evaluate: the networks' weights in averages with mixed (0.8: --part blend).",
)
@click.option("--threads", default=10, show_default=True, help="--part train: CPU threads.")
def main(
    part: str,
    seeds: str,
    overrides: str,
    folds: str,
    tag: str,
    grouping: int,
    ambiegen: bool,
    tags: str,
    blends: str,
    threads: int,
) -> None:
    """Run one part of Path 8; see the module docstring."""
    seed_list = [int(s) for s in seeds.split(",")]
    if part == "inputs":
        part_inputs(seed_list[0])
    elif part == "inputs-ambiegen":
        part_inputs_ambiegen()
    elif part == "train":
        part_train(overrides, [int(k) for k in folds.split(",")], tag, threads, grouping, ambiegen)
    elif part == "boost-folds":
        part_boost_folds(seed_list[0])
    elif part == "blend":
        part_blend(tag)
    elif part == "numpy-check":
        part_numpy_check(tag)
    elif part == "answers":
        part_answers(tag, seed_list)
    elif part == "export":
        part_export(tag)
    else:
        weights = [float(b) for b in blends.split(",") if b]
        part_evaluate(seed_list, [t.strip() for t in tags.split(",")], weights)


if __name__ == "__main__":
    main()
