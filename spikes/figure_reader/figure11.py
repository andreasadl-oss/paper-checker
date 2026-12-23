"""Read the book's Figure 11 (Khadilkar et al. 2010, Heathers 2025 p. 44).

    python figure11.py [PDF]

Renders p. 44 at 600 dpi with poppler's ``pdftoppm`` (and extracts the
embedded image with ``pdfimages`` for comparison), reads the scatter with the
four tick values a user would type, and prints the statistics the book gives:
median X 441 (IQR 355-575), r = 0.89, n = 25 from its own digitising; the
paper's printed values are median 438 (IQR 354-555) and r = 0.8.
"""

from __future__ import annotations

import itertools
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import stats

from reader import Calibration, calibrate, find_frame, find_ticks, read_scatter

REPO = Path(__file__).resolve().parents[2]
PDF = next((REPO / "docs" / "book").glob("*.pdf"))

# Typed by the user (read off the rendered page): first and last tick labels.
X_FIRST, X_LAST = 200.0, 900.0
Y_FIRST, Y_LAST = 20.0, 90.0
# Figure 11 on p. 44, as fractions of the page (left, top, right, bottom).
CROP = (0.262, 0.285, 0.762, 0.550)
# The bold title inside the frame, boxed out by the user, in data units:
# x 285-775, y 90.5-94.
TITLE_BOX = (285.0, 94.0, 775.0, 90.5)

R_QUANTILE_TYPES = {
    1: "inverted_cdf", 2: "averaged_inverted_cdf", 3: "closest_observation",
    4: "interpolated_inverted_cdf", 5: "hazen", 6: "weibull", 7: "linear",
    8: "median_unbiased", 9: "normal_unbiased",
}


def page_600dpi(pdf: Path, tmp: Path) -> np.ndarray:
    subprocess.run(
        ["pdftoppm", "-f", "44", "-l", "44", "-r", "600", "-png", str(pdf), str(tmp / "p")],
        check=True,
    )
    page = Image.open(next(tmp.glob("p*.png"))).convert("RGB")
    w, h = page.size
    l, t, r, b = CROP
    return np.asarray(page.crop((int(l * w), int(t * h), int(r * w), int(b * h))))


def embedded(pdf: Path, tmp: Path) -> np.ndarray:
    subprocess.run(["pdfimages", "-f", "44", "-l", "44", "-j", str(pdf), str(tmp / "e")], check=True)
    jpg = sorted(tmp.glob("e-*.jpg"))[-1]  # the figure is the page's only JPEG
    return np.asarray(Image.open(jpg).convert("RGB"))


def read(img: np.ndarray, box_title: bool):
    frame = find_frame(img)
    xt, yt = find_ticks(img, frame)
    cal = Calibration(
        x=calibrate(xt[0], xt[-1], X_FIRST, X_LAST), y=calibrate(yt[0], yt[-1], Y_FIRST, Y_LAST)
    )
    exclude = []
    if box_title:
        x0, y0, x1, y1 = TITLE_BOX
        exclude = [(int(cal.x.to_px(x0)), int(cal.y.to_px(y0)), int(cal.x.to_px(x1)), int(cal.y.to_px(y1)))]
    return frame, xt, yt, read_scatter(img, frame, cal, exclude=exclude)


def summary(x: np.ndarray, y: np.ndarray) -> str:
    lines = [f"  n = {len(x)}"]
    for k, m in R_QUANTILE_TYPES.items():
        qx = np.quantile(x, [0.25, 0.5, 0.75], method=m)
        qy = np.quantile(y, [0.25, 0.5, 0.75], method=m)
        lines.append(
            f"  type {k}: median X {qx[1]:.1f} (IQR {qx[0]:.1f}-{qx[2]:.1f});"
            f"  median Y {qy[1]:.1f} ({qy[0]:.1f}-{qy[2]:.1f})"
        )
    lines.append(f"  Pearson r = {stats.pearsonr(x, y)[0]:.3f}, Spearman rho = {stats.spearmanr(x, y)[0]:.3f}")
    return "\n".join(lines)


def report(name: str, img: np.ndarray) -> None:
    for box_title in (False, True):
        frame, xt, yt, res = read(img, box_title)
        print(f"\n=== {name}, {img.shape[1]}x{img.shape[0]} px, title {'boxed out' if box_title else 'not boxed'}")
        print(f"frame {frame}; {len(xt)} x ticks, {len(yt)} y ticks")
        print(f"marker {res.marker_px:.0f} px; tolerance x ±{res.tolerance_x:.2f}, y ±{res.tolerance_y:.3f}")
        print(f"{len(res.points)} distinct points, {len(res.overlaps)} overlap blobs:")
        for o in res.overlaps:
            print(f"  overlap at ({o.x:.1f}, {o.y:.2f}), area {o.area} px")
        pts = sorted((p.x, p.y) for p in res.points)
        print("  points: " + ", ".join(f"({a:.1f}, {b:.2f})" for a, b in pts))
        x = np.array([p.x for p in res.points])
        y = np.array([p.y for p in res.points])
        print("Distinct points only:")
        print(summary(x, y))
        # For comparison with the book's n = 25 only (the reader never does
        # this): count each overlap blob as two points at its centroid.
        ox = np.array([o.x for o in res.overlaps])
        oy = np.array([o.y for o in res.overlaps])
        print("Each overlap blob as two points at its centroid (comparison only):")
        print(summary(np.r_[x, ox, ox], np.r_[y, oy, oy]))


def hidden_points(img: np.ndarray, n: int = 25) -> None:
    """The book's n = 25 against the blobs the reader sees (title boxed out).

    The reader counts distinct markers only. Here, for comparison, the
    n - (number of blobs) hidden points are placed at blob centres in every
    possible way, and the statistics are recomputed for each placement.
    """
    _, _, _, res = read(img, box_title=True)
    blobs = np.array([(p.x, p.y) for p in res.points] + [(o.x, o.y) for o in res.overlaps])
    k = n - len(blobs)
    print(f"\n=== {len(blobs)} blobs seen, {k} points hidden if n = {n}")
    rows = []
    for combo in itertools.combinations_with_replacement(range(len(blobs)), k):
        pts = np.r_[blobs, blobs[list(combo)]]
        q = np.quantile(pts[:, 0], [0.25, 0.5, 0.75], method="linear")
        qy = np.quantile(pts[:, 1], [0.25, 0.5, 0.75], method="linear")
        rows.append((np.corrcoef(pts.T)[0, 1], combo, q, qy))
    r = np.array([row[0] for row in rows])
    print(f"Pearson r over all {len(rows)} placements: {r.min():.3f} to {r.max():.3f}")
    tol = res.tolerance_x
    fit = [
        row for row in rows
        if abs(row[2][1] - 441) <= tol and abs(row[2][0] - 355) <= tol and abs(row[2][2] - 575) <= tol
    ]
    rf = np.array([row[0] for row in fit])
    print(
        f"{len(fit)} placements give the book's median X 441 (IQR 355-575) within "
        f"±{tol:.1f} (type 7); their r: {rf.min():.3f} to {rf.max():.3f}"
    )
    book_y = (43.1, 49.2, 64.4)
    best = min(fit, key=lambda row: abs(row[0] - 0.89) + sum(abs(row[3] - book_y)))
    where = ", ".join(f"({blobs[i, 0]:.0f}, {blobs[i, 1]:.1f})" for i in best[1])
    print(
        f"Closest to all the book's numbers: hidden at {where}: r = {best[0]:.3f}, "
        f"median X {best[2][1]:.1f} ({best[2][0]:.1f}-{best[2][2]:.1f}), "
        f"median Y {best[3][1]:.1f} ({best[3][0]:.1f}-{best[3][2]:.1f})"
    )


def main() -> None:
    pdf = Path(sys.argv[1]) if len(sys.argv) > 1 else PDF
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        page = page_600dpi(pdf, tmp)
        report("p. 44 at 600 dpi", page)
        report("embedded JPEG (native pixels)", embedded(pdf, tmp))
        hidden_points(page)


if __name__ == "__main__":
    main()
