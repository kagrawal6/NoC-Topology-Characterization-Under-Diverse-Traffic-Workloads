# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Slide-ready figures for the final presentation.

Same data as the paper figures, but one message per figure, large text, and the
deck's dark theme (black background, lime = ours / good, orange = problem).
Reads results/*.csv only (results/baselines_summary.csv must exist, so run
accuracy_analysis.py first). Does not run gem5.

The 64-core bars in realworld_scaling are model predictions only
(routed_saturation with k = 8). We never simulated 64 cores.

Writes:
    figures/presentation/result1_accuracy.png       Result 1: predicted vs. gem5
    figures/presentation/result3_dateline.png       Result 3: deadlock vs. dateline
    figures/presentation/limitation_contention.png  Limitations: router contention
    figures/presentation/realworld_scaling.png      Real world: 16 -> 64 cores

Usage:
    python analysis/presentation_figures.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

import noc_model as nm

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUT = ROOT / "figures" / "presentation"

# colors of the slide deck: background, text, dimmed text, and the accents
BG, FG, DIM = "#000000", "#FFFFFF", "#8E8E93"
LIME, ORANGE, GRAY = "#D9F99D", "#F4895F", "#6E6E73"
UNIT = "packets / node / cycle"

# dark theme and large fonts for every slide figure
plt.rcParams.update({
    "figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG,
    "text.color": FG, "axes.labelcolor": FG, "axes.edgecolor": DIM,
    "xtick.color": FG, "ytick.color": FG,
    "axes.spines.top": False, "axes.spines.right": False,
    "font.size": 18, "axes.titlesize": 22, "axes.labelsize": 19,
    "legend.frameon": False, "legend.fontsize": 18,
})


# write one figure to figures/presentation/ and free its memory
def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print("wrote", OUT / name)


def ring_uniform(csv):
    # (offered rate, accepted throughput) of Ring uniform in a single-seed sweep CSV
    d = pd.read_csv(RESULTS / csv)
    d = d[(d.topology == "Ring") & (d.pattern == "uniform_random")].sort_values("rate")
    return d["rate"], d["throughput"]


# best graph metric vs. our model, predicted vs. gem5 saturation
def result1_accuracy():
    b = pd.read_csv(RESULTS / "baselines_summary.csv")
    b = b[b["eval27"]]
    mt = b[(b.topology == "Mesh_XY") & (b.pattern == "transpose")].iloc[0]  # highlighted in orange
    # (CSV column, title, marker color, title color)
    panels = [("betweenness", "Best graph metric (betweenness)", GRAY, FG),
              ("ours_cap", "Ours (routing + injection limit)", LIME, LIME)]
    fig, axes = plt.subplots(1, 2, figsize=(14, 6.6), sharey=True)
    for ax, (col, title, color, title_color) in zip(axes, panels):
        err = (b[col] - b["sim"]).abs().mean()
        ax.plot([0, 1.05], [0, 1.05], "--", color=DIM, lw=1.5)
        ax.scatter(b[col], b["sim"], s=130, color=color, edgecolor=BG, zorder=3)
        ax.scatter([mt[col]], [mt["sim"]], s=260, color=ORANGE, edgecolor=FG, zorder=4)
        ax.set_title(f"{title}\nmean error {err:.3f}", color=title_color)
        ax.set_xlim(0, 1.05)
        ax.set_ylim(0, 1.05)
        ax.set_aspect("equal")
        ax.set_xlabel("predicted saturation")
    axes[0].set_ylabel("gem5 saturation")
    axes[0].annotate("Mesh transpose", xy=(mt["betweenness"], mt["sim"]),
                     xytext=(0.42, 0.12), color=ORANGE,
                     arrowprops=dict(arrowstyle="->", color=ORANGE, lw=2))
    axes[1].text(0.62, 0.9, "perfect\nprediction", color=DIM, fontsize=15,
                 rotation=45, ha="center", va="center")
    fig.tight_layout()
    save(fig, "result1_accuracy.png")


# Ring uniform throughput with and without dateline VCs
def result3_dateline():
    fig, ax = plt.subplots(figsize=(12, 6.2))
    ax.plot([0, 0.4], [0, 0.4], ":", color=DIM, lw=1.5)
    x, y = ring_uniform("vc_sweep_vc8.csv")
    ax.plot(x, y, color=ORANGE, lw=4, label="No dateline")
    x, y = ring_uniform("dateline_sweep_vc8.csv")
    ax.plot(x, y, color=LIME, lw=4, label="Dateline virtual channels")
    ax.annotate("deadlock:\nnothing delivered", xy=(0.38, 0.005), xytext=(0.47, 0.07),
                color=ORANGE, arrowprops=dict(arrowstyle="->", color=ORANGE, lw=2))
    ax.text(0.62, 0.205, "saturated, but still delivering", color=LIME, ha="center")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 0.4)
    ax.set_xlabel(f"offered load ({UNIT})")
    ax.set_ylabel(f"delivered ({UNIT})")
    ax.set_title("Ring, uniform traffic, 8 virtual channels (gem5)")
    ax.legend(loc="upper right")
    fig.tight_layout()
    save(fig, "result3_dateline.png")


# Mesh uniform at 16 VCs stops below the graph prediction of 1.0
def limitation_contention():
    d = pd.read_csv(RESULTS / "vc_sweep_vc16.csv")
    d = d[(d.topology == "Mesh_XY") & (d.pattern == "uniform_random")].sort_values("rate")
    plateau = d[d["rate"] >= 0.8]["throughput"].mean()  # where the curve levels off
    fig, ax = plt.subplots(figsize=(12, 6.2))
    ax.axhline(1.0, ls="--", color=LIME, lw=3)
    ax.text(0.02, 1.03, "graph prediction 1.0", color=LIME)
    # shade the gap between the prediction and what gem5 reaches
    ax.fill_between([0.74, 1.0], plateau, 1.0, color=ORANGE, alpha=0.25, lw=0)
    ax.text(0.87, (plateau + 1.0) / 2, "router\ncontention", color=ORANGE,
            ha="center", va="center")
    ax.plot(d["rate"], d["throughput"], color=FG, lw=4)
    ax.text(0.87, plateau - 0.08, f"gem5 levels off at {plateau:.2f}", color=FG,
            ha="center", va="top")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.12)
    ax.set_xlabel(f"offered load ({UNIT})")
    ax.set_ylabel(f"delivered ({UNIT})")
    ax.set_title("Mesh, uniform traffic, 16 virtual channels (gem5)")
    fig.tight_layout()
    save(fig, "limitation_contention.png")


def realworld_scaling():
    """Predicted uniform-traffic saturation at 16 (4x4) and 64 (8x8) cores."""
    topologies = [("Ring", "Ring", ORANGE), ("Mesh_XY", "Mesh", LIME), ("Torus", "Torus", LIME)]
    fig, ax = plt.subplots(figsize=(12, 6.2))
    w = 0.36

    # drop trailing zeros (0.500 -> 0.5) but keep one digit (1.000 -> 1.0)
    def fmt(v):
        s = f"{v:.3f}".rstrip("0")
        return s + "0" if s.endswith(".") else s

    for i, (topo, label, color) in enumerate(topologies):
        # model only: k = 4 is 16 cores, k = 8 is 64 cores
        small = nm.routed_saturation(topo, "uniform_random", 4)
        large = nm.routed_saturation(topo, "uniform_random", 8)
        # a gray 16-core bar next to a colored 64-core bar
        for x, v, c, cores in [(i - w / 2, small, GRAY, "16"), (i + w / 2, large, color, "64")]:
            ax.bar(x, v, w, color=c)
            ax.text(x, v + 0.02, fmt(v), ha="center", color=FG if c == GRAY else c)
            ax.text(x, 0.02, cores, ha="center", fontsize=16, color=FG if c == GRAY else BG)
        # how many times lower the 64-core value is
        change = "same" if abs(small - large) < 1e-9 else f"÷{small / large:.0f}"
        ax.text(i, 1.17, change, ha="center", fontsize=24, color=color, weight="bold")
    ax.set_xticks(range(len(topologies)), [t[1] for t in topologies], fontsize=22)
    ax.set_ylim(0, 1.3)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_ylabel(f"max uniform load\n({UNIT})")
    ax.set_title("Model prediction: 16 → 64 cores (no simulation needed)")
    fig.tight_layout()
    save(fig, "realworld_scaling.png")


if __name__ == "__main__":
    result1_accuracy()
    result3_dateline()
    limitation_contention()
    realworld_scaling()
