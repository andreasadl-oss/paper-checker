"""Measure the reader's error on the plots render.py wrote.

    python measure.py PLOTDIR RESULTDIR

The truth is the rendered data (the JSON beside each image), never the
reader's own output. Writes per-plot rows (``*_plots.csv``) and per-condition
summaries (``*_summary.csv`` and ``summary.md``) to RESULTDIR.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.optimize import linear_sum_assignment

from reader import Calibration, calibrate, find_frame, find_ticks, read_scatter, read_step_line

QUANTILE_TYPES = {6: "weibull", 7: "linear"}  # R's type 6 and type 7


def calibration_for(img, truth):
    """Frame and ticks detected; the 'user' types the first and last tick
    values. If detection does not find the true ticks, fall back to the true
    tick pixels (as if given) and say so."""
    t = truth["ticks"]
    try:
        frame = find_frame(img)
        xt, yt = find_ticks(img, frame)
        ok = (
            len(xt) == len(t["x"])
            and len(yt) == len(t["y"])
            and max(abs(a - b) for a, b in zip(xt + yt, t["x_px"] + t["y_px"])) <= 1.5
        )
    except ValueError:
        frame, ok = None, False
    if not ok:
        xt, yt = t["x_px"], t["y_px"]
    cal = Calibration(
        x=calibrate(xt[0], xt[-1], t["x"][0], t["x"][-1]),
        y=calibrate(yt[0], yt[-1], t["y"][0], t["y"][-1]),
    )
    return frame, cal, ok


def _match(a: np.ndarray, b: np.ndarray, within: float):
    """One-to-one nearest matching of point sets (k x 2), within a distance."""
    if len(a) == 0 or len(b) == 0:
        return []
    d = np.hypot(a[:, None, 0] - b[None, :, 0], a[:, None, 1] - b[None, :, 1])
    ia, ib = linear_sum_assignment(d)
    return [(i, j, d[i, j]) for i, j in zip(ia, ib) if d[i, j] <= within]


def _q(v, method):
    return np.quantile(v, [0.25, 0.5, 0.75], method=method)


def measure_scatter(img, truth, frame, cal, exclude=()):
    res = read_scatter(img, frame, cal, exclude=exclude)
    tx, ty = np.array(truth["x"]), np.array(truth["y"])
    tp = np.column_stack([truth["col"], truth["row"]])
    rp = np.array([[p.col, p.row] for p in res.points]).reshape(-1, 2)
    mpx = truth["marker_px"]
    pairs = _match(tp, rp, max(mpx, 3.0))
    matched_t = {i for i, _, _ in pairs}
    matched_r = {j for _, j, _ in pairs}
    # A true marker is isolated if no other true marker touches it.
    dd = np.hypot(tp[:, None, 0] - tp[None, :, 0], tp[:, None, 1] - tp[None, :, 1])
    np.fill_diagonal(dd, np.inf)
    # Anti-aliasing widens a marker by about a pixel: allow 2 px between
    # nominal edges before two markers count as not touching.
    isolated = dd.min(axis=1) > mpx + 2 if len(tp) > 1 else np.ones(len(tp), bool)
    boxed = np.zeros(len(tp), bool)  # under a box the user excluded
    for c0, r0, c1, r1 in exclude:
        boxed |= (
            (tp[:, 0] >= c0 - mpx / 2) & (tp[:, 0] <= c1 + mpx / 2)
            & (tp[:, 1] >= r0 - mpx / 2) & (tp[:, 1] <= r1 + mpx / 2)
        )
    isolated &= ~boxed
    iso_missed = sum(1 for i in np.flatnonzero(isolated) if i not in matched_t)
    in_overlap = 0
    for i in set(range(len(tp))) - matched_t:
        for o in res.overlaps:
            if np.hypot(tp[i, 0] - o.col, tp[i, 1] - o.row) <= np.sqrt(o.area / np.pi) + mpx / 2:
                in_overlap += 1
                break
    err_px = np.array([d for _, _, d in pairs])
    ex = np.array([abs(res.points[j].x - tx[i]) for i, j, _ in pairs])
    ey = np.array([abs(res.points[j].y - ty[i]) for i, j, _ in pairs])
    within = np.mean((ex <= res.tolerance_x) & (ey <= res.tolerance_y)) if pairs else np.nan
    upx, upy = cal.x.units_per_px, cal.y.units_per_px
    row = {
        "n_true": len(tp),
        "n_read": len(res.points),
        "n_overlap_blobs": len(res.overlaps),
        "n_isolated": int(isolated.sum()),
        "under_boxed_out": int(boxed.sum()),
        "isolated_missed": iso_missed,
        "hidden_in_overlap": in_overlap,
        "missed_other": len(tp) - len(matched_t) - in_overlap,
        "false_pickups": len(res.points) - len(matched_r),
        # Every true point read once, nothing else read, no overlap blob.
        "count_exact": int(len(pairs) == len(tp) == len(res.points) and not res.overlaps),
        "isolated_exact": int(iso_missed == 0 and len(res.points) - len(matched_r) == 0),
        "pos_err_px_median": float(np.median(err_px)) if pairs else np.nan,
        "pos_err_px_max": float(err_px.max()) if pairs else np.nan,
        "within_tolerance": float(within),
        "tolerance_px": res.tolerance_x / upx,
        "marker_px_true": mpx,
        "marker_px_read": res.marker_px,
    }
    rx = np.array([p.x for p in res.points])
    ry = np.array([p.y for p in res.points])
    if len(rx) >= 3:
        row["r_err"] = float(np.corrcoef(rx, ry)[0, 1] - np.corrcoef(tx, ty)[0, 1])
        row["mean_x_err_px"] = float((rx.mean() - tx.mean()) / upx)
        row["mean_y_err_px"] = float((ry.mean() - ty.mean()) / upy)
        for k, m in QUANTILE_TYPES.items():
            qr, qt = _q(rx, m), _q(tx, m)
            row[f"median_x_err_px_t{k}"] = float((qr[1] - qt[1]) / upx)
            row[f"quartile_x_err_px_t{k}"] = float(
                max(abs(qr[0] - qt[0]), abs(qr[2] - qt[2])) / upx
            )
    return row


def _dedupe_corners(pts):
    """Drop repeated vertices and those in the middle of a straight run."""
    out = []
    for p in pts:
        if out and p == out[-1]:
            continue
        out.append(p)
    keep = [out[0]] if out else []
    for prev, cur, nxt in zip(out, out[1:], out[2:]):
        if (cur[0] - prev[0]) * (nxt[1] - cur[1]) != (cur[1] - prev[1]) * (nxt[0] - cur[0]):
            keep.append(cur)
    if len(out) > 1:
        keep.append(out[-1])
    return keep


def _auc(xs, ys):
    return float(np.sum(np.diff(xs) * (np.array(ys[1:]) + np.array(ys[:-1])) / 2))


def measure_roc(img, truth, frame, cal):
    res = read_step_line(img, frame, cal)
    npos, nneg = truth["condition"]["n_pos"], truth["condition"]["n_neg"]
    true = [tuple(c) for c in truth["corners"]]
    snapped = _dedupe_corners(
        [(int(round(c.x * nneg)), int(round(c.y * npos))) for c in res.corners]
    )
    tp = np.column_stack([truth["col"], truth["row"]])
    rp = np.array([[c.col, c.row] for c in res.corners]).reshape(-1, 2)
    upx, upy = cal.x.units_per_px, cal.y.units_per_px
    plot_w = abs(cal.x.to_px(1) - cal.x.to_px(0))
    plot_h = abs(cal.y.to_px(1) - cal.y.to_px(0))
    step_px = min(plot_w / nneg, plot_h / npos)
    tol_px = max(res.tolerance_x / upx, res.tolerance_y / upy)
    row = {
        "n_pos": npos,
        "n_neg": nneg,
        "corners_true": len(true),
        "corners_read": len(res.corners),
        "snapped_exact": int(snapped == true),
        "step_px": step_px,
        "tolerance_px": tol_px,
        "step_over_2tol": step_px / (2 * tol_px) if tol_px else np.nan,
        "auc_err": _auc([c.x for c in res.corners], [c.y for c in res.corners])
        - truth["auc"]
        if len(res.corners) > 1
        else np.nan,
        "auc_snapped_err": _auc([a / nneg for a, _ in snapped], [b / npos for _, b in snapped])
        - truth["auc"]
        if len(snapped) > 1
        else np.nan,
    }
    if len(rp) == len(tp):
        d = np.hypot(*(rp - tp).T)  # corners are in path order
        row["corner_err_px_max"] = float(d.max())
        row["corner_within_tol"] = float(
            np.mean(
                (np.abs(rp - tp)[:, 0] <= tol_px) & (np.abs(rp - tp)[:, 1] <= tol_px)
            )
        )
    else:
        row["corner_err_px_max"] = np.nan
        row["corner_within_tol"] = np.nan
    return row


def measure_one(json_path: Path) -> list[dict]:
    truth = json.loads(json_path.read_text())
    img = np.asarray(Image.open(json_path.with_name(truth["image"])).convert("RGB"))
    frame, cal, ticks_ok = calibration_for(img, truth)
    if frame is None:
        return [{"plot": json_path.stem, "kind": truth["kind"], "frame_found": 0}]
    fn = measure_scatter if truth["kind"] == "scatter" else measure_roc
    head = {
        "plot": json_path.stem,
        "kind": truth["kind"],
        "condition": truth["condition"]["name"],
        "frame_found": 1,
        "ticks_detected": int(ticks_ok),
    }
    rows = [{**head, **fn(img, truth, frame, cal)}]
    if truth.get("exclude_px"):  # again, with the legend/title boxed out
        rows.append(
            {
                **head,
                "condition": head["condition"] + "_boxed_out",
                **measure_scatter(img, truth, frame, cal, [tuple(b) for b in truth["exclude_px"]]),
            }
        )
    return rows


def _p(v, q):
    v = np.array([x for x in v if x == x])
    return float(np.quantile(v, q)) if len(v) else np.nan


def _mean(v):
    v = [x for x in v if x == x]
    return float(np.mean(v)) if v else np.nan


def _complete(rs):
    """Plots where every true point was read once and nothing else was."""
    return [r for r in rs if r["count_exact"]]


def _cmax(key):
    return lambda rs: _p([abs(r.get(key, np.nan)) for r in _complete(rs)], 1.0)


SCATTER_SUMMARY = [
    ("plots", lambda rs: len(rs)),
    ("ticks_ok", lambda rs: np.mean([r["ticks_detected"] for r in rs])),
    ("n", lambda rs: rs[0]["n_true"]),
    ("complete", lambda rs: len(_complete(rs)) / len(rs)),
    ("isolated_exact", lambda rs: np.mean([r["isolated_exact"] for r in rs])),
    ("missed_isolated_per_plot", lambda rs: np.mean([r["isolated_missed"] for r in rs])),
    ("hidden_in_overlap_%", lambda rs: 100 * np.sum([r["hidden_in_overlap"] for r in rs]) / np.sum([r["n_true"] for r in rs])),
    ("under_box_per_plot", lambda rs: np.mean([r["under_boxed_out"] for r in rs])),
    ("false_pickups_per_plot", lambda rs: np.mean([r["false_pickups"] for r in rs])),
    ("pos_err_px_p95", lambda rs: _p([r["pos_err_px_max"] for r in rs], 0.95)),
    ("within_tol", lambda rs: _mean([r["within_tolerance"] for r in rs])),
    ("tol_px", lambda rs: np.median([r["tolerance_px"] for r in rs])),
    ("r_err_max_complete", _cmax("r_err")),
    ("r_err_p95_all", lambda rs: _p([abs(r.get("r_err", np.nan)) for r in rs], 0.95)),
    ("mean_x_err_px_max", _cmax("mean_x_err_px")),
    ("median_x_err_px_max_t7", _cmax("median_x_err_px_t7")),
    ("quartile_x_err_px_max_t7", _cmax("quartile_x_err_px_t7")),
    ("median_x_err_px_max_t6", _cmax("median_x_err_px_t6")),
    ("quartile_x_err_px_max_t6", _cmax("quartile_x_err_px_t6")),
]

ROC_SUMMARY = [
    ("plots", lambda rs: len(rs)),
    ("ticks_ok", lambda rs: np.mean([r["ticks_detected"] for r in rs])),
    ("n_pos", lambda rs: rs[0]["n_pos"]),
    ("n_neg", lambda rs: rs[0]["n_neg"]),
    ("corner_count_exact", lambda rs: np.mean([r["corners_read"] == r["corners_true"] for r in rs])),
    ("snapped_exact", lambda rs: np.mean([r["snapped_exact"] for r in rs])),
    ("corner_err_px_max", lambda rs: _p([r["corner_err_px_max"] for r in rs], 1.0)),
    ("corner_within_tol", lambda rs: _mean([r["corner_within_tol"] for r in rs])),
    ("tol_px", lambda rs: np.median([r["tolerance_px"] for r in rs])),
    ("step_px", lambda rs: np.median([r["step_px"] for r in rs])),
    ("step_over_2tol", lambda rs: np.median([r["step_over_2tol"] for r in rs])),
    ("auc_err_max", lambda rs: _p([abs(r["auc_err"]) for r in rs], 1.0)),
    ("auc_snapped_err_max", lambda rs: _p([abs(r["auc_snapped_err"]) for r in rs], 1.0)),
]


def _fmt(v):
    if isinstance(v, (int, np.integer)):
        return str(v)
    if v != v:
        return "–"
    return f"{v:.3f}" if abs(v) < 10 else f"{v:.1f}"


def summarise(rows, spec, order):
    by = defaultdict(list)
    for r in rows:
        by[r["condition"]].append(r)
    out = []
    for name in order:
        if name in by:
            out.append({"condition": name, **{k: f(by[name]) for k, f in spec}})
    return out


def write_csv(path, rows):
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows({k: _fmt(v) if not isinstance(v, str) else v for k, v in r.items()} for r in rows)


def markdown(rows):
    keys = list(rows[0])
    lines = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    for r in rows:
        lines.append("| " + " | ".join(v if isinstance(v, str) else _fmt(v) for v in r.values()) + " |")
    return "\n".join(lines)


def main() -> None:
    from render import ROC, SCATTER

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("plotdir", type=Path)
    ap.add_argument("resultdir", type=Path)
    a = ap.parse_args()
    a.resultdir.mkdir(parents=True, exist_ok=True)
    rows = [r for p in sorted(a.plotdir.glob("*.json")) for r in measure_one(p)]
    no_frame = [r for r in rows if not r["frame_found"]]
    rows = [r for r in rows if r["frame_found"]]
    sc = [r for r in rows if r["kind"] == "scatter"]
    ro = [r for r in rows if r["kind"] == "roc"]
    write_csv(a.resultdir / "scatter_plots.csv", sc)
    write_csv(a.resultdir / "roc_plots.csv", ro)
    order = [n for c in SCATTER for n in (c.name, c.name + "_boxed_out")]
    s1 = summarise(sc, SCATTER_SUMMARY, order)
    s2 = summarise(ro, ROC_SUMMARY, [c.name for c in ROC])
    write_csv(a.resultdir / "scatter_summary.csv", s1)
    write_csv(a.resultdir / "roc_summary.csv", s2)
    md = ["## Scatter", "", markdown(s1), "", "## ROC", "", markdown(s2), ""]
    if no_frame:
        md += [f"No frame found: {', '.join(r['plot'] for r in no_frame)}", ""]
    (a.resultdir / "summary.md").write_text("\n".join(md))
    print("\n".join(md))


if __name__ == "__main__":
    main()
