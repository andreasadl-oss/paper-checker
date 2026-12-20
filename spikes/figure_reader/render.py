"""Render scatter plots and empirical ROC curves from known, seeded data.

    python render.py OUTDIR [--reps 30]

For every condition and repetition it writes an image and a JSON file with
the true data: the plotted values, their pixel positions, the tick values in
view and their pixel positions, and the marker or line size in pixels. The
same command always writes the same data (images can differ by a few
anti-aliased pixels between matplotlib versions).
"""

from __future__ import annotations

import argparse
import io
import json
import zlib
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

SEED = 20261220


@dataclass(frozen=True)
class Scatter:
    name: str
    n: int = 25
    marker: str = "o"
    size: float = 36.0  # matplotlib s: marker area in pt^2 (6 pt across)
    filled: bool = True
    color: str = "k"
    grid: str = ""  # "", "light" (matplotlib default), "dark"
    fit_line: bool = False
    legend: bool = False
    title: bool = False
    figsize: tuple[float, float] = (6.4, 4.8)
    dpi: int = 100
    jpeg: int = 0  # JPEG quality; 0 = PNG
    kind: str = field(default="scatter", init=False)


@dataclass(frozen=True)
class Roc:
    name: str
    n_pos: int = 20
    n_neg: int = 20
    lw: float = 1.5
    color: str = "k"
    diagonal: bool = False
    grid: str = ""
    legend: bool = False
    tight: bool = False  # axes exactly 0..1: the curve runs on the spines
    figsize: tuple[float, float] = (4.8, 4.8)
    dpi: int = 100
    jpeg: int = 0
    kind: str = field(default="roc", init=False)


B = Scatter("base")
BOOKLIKE = Scatter(
    "booklike", size=20, fit_line=True, title=True, figsize=(4.6, 3.0), dpi=250, jpeg=75
)
SCATTER = [
    B,
    *(replace(B, name=f"n{n}", n=n) for n in (10, 50, 100, 200, 500)),
    replace(B, name="size_s9", size=9),
    replace(B, name="size_s100", size=100),
    replace(B, name="shape_square", marker="s"),
    replace(B, name="shape_triangle", marker="^"),
    replace(B, name="shape_diamond", marker="D"),
    replace(B, name="shape_open_circle", filled=False),
    replace(B, name="shape_x", marker="x"),
    replace(B, name="colour_blue", color="C0"),
    replace(B, name="grid_light", grid="light"),
    replace(B, name="grid_dark", grid="dark"),
    replace(B, name="fit_line", fit_line=True),
    replace(B, name="legend", legend=True),
    replace(B, name="title_inside", title=True),
    replace(B, name="dpi72", dpi=72),
    replace(B, name="dpi200", dpi=200),
    replace(B, name="dpi300", dpi=300),
    replace(B, name="small_figure", figsize=(3.2, 2.4)),
    *(replace(B, name=f"jpeg_q{q}", jpeg=q) for q in (95, 75, 50, 25)),
    BOOKLIKE,
    replace(BOOKLIKE, name="booklike_n100", n=100),
]

R = Roc("base")
ROC = [
    R,
    *(
        replace(R, name=f"n{p}x{q}", n_pos=p, n_neg=q)
        for p, q in ((5, 5), (10, 10), (50, 50), (100, 100), (20, 80), (80, 20))
    ),
    replace(R, name="lw0p75", lw=0.75),
    replace(R, name="lw3", lw=3.0),
    replace(R, name="diagonal", diagonal=True),
    replace(R, name="grid_light", grid="light"),
    replace(R, name="legend", legend=True),
    replace(R, name="colour_blue", color="C0"),
    replace(R, name="tight_axes", tight=True),
    replace(R, name="dpi72", dpi=72),
    replace(R, name="dpi200", dpi=200),
    replace(R, name="dpi300", dpi=300),
    *(replace(R, name=f"jpeg_q{q}", jpeg=q) for q in (75, 50)),
    replace(R, name="n50x50_jpeg_q75", n_pos=50, n_neg=50, jpeg=75),
    replace(R, name="n50x50_diagonal", n_pos=50, n_neg=50, diagonal=True),
    replace(R, name="n200x200", n_pos=200, n_neg=200),
    replace(R, name="small_n50x50", n_pos=50, n_neg=50, figsize=(3.0, 3.0)),
    replace(R, name="tight_n50x50_jpeg_q75", n_pos=50, n_neg=50, tight=True, jpeg=75),
]


def scatter_data(rng: np.random.Generator, n: int):
    rho = rng.uniform(0.2, 0.95)
    z1, z2 = rng.standard_normal(n), rng.standard_normal(n)
    x = 450 + 110 * z1
    y = 50 + 12 * (rho * z1 + np.sqrt(1 - rho**2) * z2)
    return np.round(x, 2), np.round(y, 2)


def empirical_roc(pos, neg):
    """Corners of the empirical ROC, as (FP, TP) counts, and its AUC.

    Scores are continuous (no ties), so the curve is a staircase: up one
    step per positive and right one per negative, highest score first.
    """
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    labels = np.r_[np.ones(len(pos)), np.zeros(len(neg))][np.argsort(-np.r_[pos, neg])]
    tp = fp = 0
    path = [(0, 0)]
    for is_pos in labels:
        if is_pos:
            tp += 1
        else:
            fp += 1
        path.append((fp, tp))
    corners = [path[0]]
    for prev, cur, nxt in zip(path, path[1:], path[2:]):
        if (cur[0] - prev[0], cur[1] - prev[1]) != (nxt[0] - cur[0], nxt[1] - cur[1]):
            corners.append(cur)
    corners.append(path[-1])
    auc = float(np.mean(pos[:, None] > neg[None, :]))
    return corners, auc


def roc_data(rng: np.random.Generator, n_pos: int, n_neg: int):
    d = rng.uniform(0.5, 2.5)
    return empirical_roc(rng.standard_normal(n_pos) + d, rng.standard_normal(n_neg))


def _grid(ax, grid: str):
    if grid == "light":
        ax.grid(True)
    elif grid == "dark":
        ax.grid(True, color="k", linewidth=0.8)


def _px(fig, ax, xs, ys):
    """Data -> pixel (column, row) centres in the saved image."""
    h = fig.get_size_inches()[1] * fig.dpi
    pts = ax.transData.transform(np.column_stack([xs, ys]))
    return pts[:, 0] - 0.5, h - pts[:, 1] - 0.5


def _ticks(fig, ax):
    xlo, xhi = sorted(ax.get_xlim())
    ylo, yhi = sorted(ax.get_ylim())
    xt = [float(t) for t in ax.get_xticks() if xlo - 1e-9 <= t <= xhi + 1e-9]
    yt = [float(t) for t in ax.get_yticks() if ylo - 1e-9 <= t <= yhi + 1e-9]
    xpx, _ = _px(fig, ax, xt, [ylo] * len(xt))
    _, ypx = _px(fig, ax, [xlo] * len(yt), yt)
    return {"x": xt, "x_px": xpx.tolist(), "y": yt, "y_px": ypx.tolist()}


def _save(fig, path: Path, jpeg: int):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=fig.dpi)
    plt.close(fig)
    img = Image.open(buf).convert("RGB")
    if jpeg:
        img.save(path.with_suffix(".jpg"), quality=jpeg)
        return path.with_suffix(".jpg")
    img.save(path.with_suffix(".png"))
    return path.with_suffix(".png")


def render_scatter(c: Scatter, rng, path: Path) -> dict:
    x, y = scatter_data(rng, c.n)
    fig, ax = plt.subplots(figsize=c.figsize, dpi=c.dpi)
    _grid(ax, c.grid)
    kw = dict(marker=c.marker, s=c.size, label="patients", zorder=3)
    if c.filled or c.marker == "x":
        ax.scatter(x, y, color=c.color, **kw)
    else:
        ax.scatter(x, y, facecolors="none", edgecolors=c.color, **kw)
    if c.fit_line:
        b, a = np.polyfit(x, y, 1)
        xs = np.array([x.min(), x.max()])
        ax.plot(xs, a + b * xs, "k-", lw=1.5, label="fit", zorder=4)
    boxed = []  # artists a user would box out as not data
    if c.legend:
        boxed.append(ax.legend(loc="upper left"))
    if c.title:
        boxed.append(ax.text(0.5, 0.97, "Correlation of X and Y", transform=ax.transAxes,
                             ha="center", va="top", fontweight="bold"))
    ax.set_xlabel("X")
    ax.set_ylabel("Y")
    fig.canvas.draw()
    col, row = _px(fig, ax, x, y)
    h = fig.get_size_inches()[1] * fig.dpi
    exclude = []
    for a in boxed:
        e = a.get_window_extent()
        exclude.append([int(e.x0) - 2, int(h - e.y1) - 2, int(e.x1) + 2, int(h - e.y0) + 2])
    truth = {
        "kind": "scatter",
        "condition": asdict(c),
        "x": x.tolist(),
        "y": y.tolist(),
        "col": col.tolist(),
        "row": row.tolist(),
        "marker_px": float(np.sqrt(c.size) / 72 * c.dpi),
        "ticks": _ticks(fig, ax),
        "exclude_px": exclude,
    }
    truth["image"] = _save(fig, path, c.jpeg).name
    return truth


def render_roc(c: Roc, rng, path: Path) -> dict:
    corners, auc = roc_data(rng, c.n_pos, c.n_neg)
    fx = [fp / c.n_neg for fp, _ in corners]
    ty = [tp / c.n_pos for _, tp in corners]
    fig, ax = plt.subplots(figsize=c.figsize, dpi=c.dpi)
    _grid(ax, c.grid)
    if c.diagonal:
        ax.plot([0, 1], [0, 1], "k--", lw=1)
    ax.plot(fx, ty, color=c.color, lw=c.lw, label=f"AUC = {auc:.2f}")
    if c.tight:
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
    else:
        ax.set_xlim(-0.02, 1.02)
        ax.set_ylim(-0.02, 1.02)
    if c.legend:
        ax.legend(loc="lower right")
    ax.set_xlabel("1 - specificity")
    ax.set_ylabel("Sensitivity")
    fig.canvas.draw()
    col, row = _px(fig, ax, fx, ty)
    truth = {
        "kind": "roc",
        "condition": asdict(c),
        "corners": [list(t) for t in corners],  # (FP, TP) counts
        "x": fx,
        "y": ty,
        "col": col.tolist(),
        "row": row.tolist(),
        "auc": auc,
        "line_px": c.lw / 72 * c.dpi,
        "ticks": _ticks(fig, ax),
    }
    truth["image"] = _save(fig, path, c.jpeg).name
    return truth


def render_all(outdir: Path, reps: int, only: str = "") -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    for kind, conds, fn in (("scatter", SCATTER, render_scatter), ("roc", ROC, render_roc)):
        for c in conds:
            if only and only not in f"{kind}_{c.name}":
                continue
            for rep in range(reps):
                # One stream per (kind, condition, repetition): adding a
                # condition never changes another's data.
                rng = np.random.default_rng([SEED, zlib.crc32(f"{kind}_{c.name}".encode()), rep])
                stem = outdir / f"{kind}_{c.name}_{rep:02d}"
                truth = fn(c, rng, stem)
                stem.with_suffix(".json").write_text(json.dumps(truth))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("outdir", type=Path)
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--only", default="", help="substring of kind_condition")
    a = ap.parse_args()
    render_all(a.outdir, a.reps, a.only)


if __name__ == "__main__":
    main()
