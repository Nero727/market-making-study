"""task7_paper_figures.py -- the two figures of the task-7 paper (summary/TASK7_PAPER.md).

Presentation only: every plotted value is read from the E1 result tables in outputs/measurement/csv/;
nothing is computed except the Glosten-Milgrom reference curve of Figure 2, which comes from the
paper's binary illustration (section 2). Requires matplotlib (presentation dependency only; the
analysis code itself is standard-library only).

usage (from the task folder): python code/presentation/task7_paper_figures.py outputs/measurement summary/figures

Figure 1: mean signed midpoint revision (cents) after a trade, by horizon -- rule R, horizon_common
          population, price band [0.40,0.60), from 2026-09-20, more than eight minutes left in the window,
          window-equal weights. One line per side x leg.
Figure 2: mean revision divided by the baseline spread at the next recorded book update, by price
          band -- rule R, own population, from 2026-09-20, more than eight minutes left, window-equal
          weights; BUY and SELL in two panels, with the Glosten-Milgrom ratio for theta = 0.2 as a
          dashed reference.

Colours follow the validated categorical palette (slots 1-4, light mode; adjacent-pair CVD dE >= 9.1).
Two slots are below 3:1 contrast on the surface, so every line is direct-labelled and the paper repeats
the values in tables."""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

SURFACE, INK, INK2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
SERIES = {("BUY", "UP"): "#2a78d6", ("SELL", "UP"): "#eb6834", ("BUY", "DN"): "#1baf7a", ("SELL", "DN"): "#eda100"}
BANDS = ["[0.00,0.05)", "[0.05,0.20)", "[0.20,0.40)", "[0.40,0.60)", "[0.60,0.80)", "[0.80,0.95)", "[0.95,1.00]"]
BAND_MID = [0.025, 0.125, 0.30, 0.50, 0.70, 0.875, 0.975]


def load(path):
    """{(horizon_type, horizon, side, leg, price_band, tte_band, era, weighting): {statistic: (value, status)}}"""
    cells = defaultdict(dict)
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            k = (r["horizon_type"], r["horizon"], r["side"], r["leg"], r["price_band"], r["tte_band"], r["era"], r["weighting"])
            cells[k][r["statistic"]] = (r["value"], r["cell_status"])
    return cells


def value(cells, key, statistic):
    """The statistic of an `ok` cell as a float, else None (never plot a counts_only or empty cell)."""
    v = cells.get(key, {}).get(statistic)
    return float(v[0]) if v and v[1] == "ok" else None


def style(ax):
    ax.set_facecolor(SURFACE)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def gm_ratio(p, theta, side):
    """Section 2 binary illustration: revision as a share of the spread, (A - p)/(A - B) after a buy,
    (p - B)/(A - B) after a sell."""
    a = p * (1 + theta) / (1 - theta + 2 * theta * p)
    b = p * (1 - theta) / (1 + theta - 2 * theta * p)
    return (a - p) / (a - b) if side == "BUY" else (p - b) / (a - b)


def figure1(e1_dir, out):
    cells = load(e1_dir / "csv" / "e1_R_horizon_common.csv")
    hz = [("event", "1", "next update"), ("clock", "1", "1 s"), ("clock", "10", "10 s"), ("clock", "60", "60 s"), ("clock", "300", "5 min")]
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=200)
    fig.patch.set_facecolor(SURFACE)
    style(ax)
    xs = list(range(len(hz)))
    ax.axhline(0, color=INK2, linewidth=1)
    for (side, leg), colour in SERIES.items():
        ys = [100 * value(cells, (ht, h, side, leg, "[0.40,0.60)", "[480,900]", "from_0920", "window_equal"), "mean") for ht, h, _ in hz]
        n = int(cells[(hz[0][0], hz[0][1], side, leg, "[0.40,0.60)", "[480,900]", "from_0920", "window_equal")]["n_notifications"][0])
        ax.plot(xs, ys, color=colour, linewidth=2, marker="o", markersize=5, markeredgecolor=SURFACE, markeredgewidth=1.5)
        ax.annotate(f"{side} {leg}  (N = {n:,})", (xs[-1], ys[-1]), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=9, color=INK)
    ax.set_xticks(xs, [lab for _, _, lab in hz])
    ax.set_xlim(-0.3, len(hz) - 1 + 1.9)
    ax.set_ylabel("mean signed revision (cents toward the trade)", color=INK2, fontsize=9)
    ax.set_xlabel("horizon after the trade notification", color=INK2, fontsize=9)
    ax.set_title("Figure 1. Midpoint revision after a trade, by horizon", loc="left", fontsize=11, color=INK)
    fig.text(0.01, 0.01, "Rule R, common population of all horizons, price 0.40-0.60, from 2026-09-20, 8–15 min left, "
             "window-equal weights.", fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / "fig1_revision_by_horizon.png", facecolor=SURFACE)
    plt.close(fig)


def figure2(e1_dir, out):
    cells = load(e1_dir / "csv" / "e1_R_own.csv")
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.9), dpi=200, sharey=True)
    fig.patch.set_facecolor(SURFACE)
    for ax, side in zip(axes, ("BUY", "SELL")):
        style(ax)
        ax.plot(BAND_MID, [gm_ratio(p, 0.2, side) for p in BAND_MID], color=INK2, linewidth=1.5, linestyle="--", label="Belief benchmark, θ = 0.2")
        for leg in ("UP", "DN"):
            pts = [(p, value(cells, ("event", "1", side, leg, b, "[480,900]", "from_0920", "window_equal"), "mean_rev_over_spread"))
                   for p, b in zip(BAND_MID, BANDS)]
            pts = [(p, y) for p, y in pts if y is not None]
            ax.plot([p for p, _ in pts], [y for _, y in pts], color=SERIES[(side, leg)], linewidth=2, marker="o", markersize=5,
                    markeredgecolor=SURFACE, markeredgewidth=1.5)
            lx, ly = pts[3] if len(pts) > 3 else pts[-1]
            ax.annotate(f"{side} {leg}", (lx, ly), xytext=(4, 8 if leg == "UP" else -14), textcoords="offset points", fontsize=9, color=INK)
        ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
        ax.set_xlim(0, 1)
        ax.set_xlabel("baseline midpoint of the traded token", color=INK2, fontsize=9)
        ax.set_title(f"{side} notifications", loc="left", fontsize=10, color=INK)
        ax.legend(loc="lower left" if side == "BUY" else "upper left", frameon=False, fontsize=8, labelcolor=INK2)   # model reference only; data lines are direct-labelled
    axes[0].set_ylabel("mean of revision/spread at the next update", color=INK2, fontsize=9)
    fig.suptitle("Figure 2. Revision relative to the spread, by price level", x=0.01, ha="left", fontsize=11, color=INK)
    fig.text(0.01, 0.01, "Rule R, own population, next recorded book update, from 2026-09-20, 8–15 min left, window-equal weights. "
             "Points at band midpoints.", fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    fig.savefig(out / "fig2_revision_by_price.png", facecolor=SURFACE)
    plt.close(fig)


def main(e1_dir, out):
    e1_dir, out = Path(e1_dir), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    figure1(e1_dir, out)
    figure2(e1_dir, out)
    print("wrote", out / "fig1_revision_by_horizon.png", "and", out / "fig2_revision_by_price.png")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
