# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Milestone 1 preliminary results: graph predictions vs. gem5/Garnet.

PRELIMINARY (Milestone 1). The final report does not use this script's
numbers, but two things in it are still part of the final pipeline:
summarize() is the saturation rule used for every final number (through
saturation_analysis.saturation_by_seed), and saturation_analysis.py reads
results/prelim_saturation_summary.csv, written here, to compare against
Milestone 1.
The color/label/marker tables are also reused by the figure scripts.

Reads the injection sweep from simulation/sweep.py, computes graph-based
predictions for the same 16-core networks, and writes:
    results/prelim_saturation_summary.csv
    figures/prelim_results.png
Does not run gem5.

Usage:
    python simulation/sweep.py --rates $(seq 0.025 0.025 0.8) --out results/prelim_fine.csv
    python analysis/prelim_results.py results/prelim_fine.csv
"""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import noc_model as nm

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "figures"
K = 4
MAX_RATE = 0.8  # the Milestone 1 sweep stopped at 0.8 (the final sweeps go to 1.0)

# plot styling per topology, also imported by the other figure scripts
LABELS = {"Mesh_XY": "Mesh", "Torus": "Torus", "Ring": "Ring", "Tree": "Tree"}
COLORS = {"Mesh_XY": "#1f77b4", "Torus": "#2ca02c", "Ring": "#d62728", "Tree": "#9467bd"}
MARKERS = {"Mesh_XY": "s", "Torus": "D", "Ring": "o", "Tree": "^"}


def summarize(df):
    """Measured saturation and deadlock rate per (topology, pattern).

    Saturation is the first swept rate where either
      * average latency > 3x the latency at the lowest swept rate, or
      * delivered throughput < 95% of the offered rate.
    The real threshold lies between this rate and the previous one, so the
    estimate is at most one rate step high. NaN means the cell never became
    unstable within the sweep. deadlock_rate is the first rate whose
    throughput falls below 10% of the best throughput at any lower rate.
    zero_load_latency is simply the latency at the lowest swept rate.
    Expects one seed per (topology, pattern, rate); see saturation_by_seed().
    """
    rows = []
    for (topo, pat), g in df.groupby(["topology", "pattern"]):
        g = g.sort_values("rate")
        t0 = g["avg_latency"].iloc[0]  # latency at the lowest rate
        # all rates where the network is past saturation; the first one counts
        unstable = g[(g["avg_latency"] > 3 * t0) | (g["throughput"] < 0.95 * g["rate"])]
        # Collapse relative to the best throughput already reached, not to the
        # offered rate: a network that saturates below 0.1 is slow, not deadlocked.
        deadlock = g[g["throughput"] < 0.1 * g["throughput"].cummax()]
        rows.append({
            "topology": topo,
            "pattern": pat,
            "avg_hops": g["avg_hops"].iloc[0],
            "zero_load_latency": t0,
            "predicted_saturation": nm.routed_saturation(topo, pat, K),
            "simulated_saturation": unstable["rate"].min() if len(unstable) else np.nan,
            "deadlock_rate": deadlock["rate"].min() if len(deadlock) else np.nan,
        })
    return pd.DataFrame(rows)


def main():
    # argv[1]: sweep CSV to summarize (default: the Milestone 1 sweep)
    csv = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "prelim_fine.csv"
    df = pd.read_csv(csv)
    s = summarize(df)
    s.to_csv(ROOT / "results" / "prelim_saturation_summary.csv", index=False)

    # least-squares line through (hops, zero-load latency) and its R^2
    slope, intercept = np.polyfit(s["avg_hops"], s["zero_load_latency"], 1)
    fit = slope * s["avg_hops"] + intercept
    r2 = 1 - ((s["zero_load_latency"] - fit) ** 2).sum() / (
        (s["zero_load_latency"] - s["zero_load_latency"].mean()) ** 2).sum()

    FIG.mkdir(exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(19, 5.3))

    # (A) latency vs. load, uniform random
    ax = axes[0]
    for topo in LABELS:
        g = df[(df["topology"] == topo) & (df["pattern"] == "uniform_random")].sort_values("rate")
        # drop points far past saturation so the curves stay readable
        ok = g[(g["avg_latency"] <= 60) & (g["throughput"] >= 0.5 * g["rate"])]
        ax.plot(ok["rate"], ok["avg_latency"], marker=MARKERS[topo], color=COLORS[topo],
                lw=2, ms=4, label=LABELS[topo])
    # mark where the Ring deadlocks under uniform traffic
    dl = s[(s["topology"] == "Ring") & (s["pattern"] == "uniform_random")]["deadlock_rate"].iloc[0]
    if not np.isnan(dl):
        ax.axvline(dl, color=COLORS["Ring"], ls=":", lw=1.5)
        ax.text(dl + 0.01, 52, "Ring\ndeadlocks", color=COLORS["Ring"], fontsize=10)
    ax.set_xlim(0, MAX_RATE)
    ax.set_ylim(0, 60)
    ax.set_xlabel("injection rate (packets / core / cycle)")
    ax.set_ylabel("average packet latency (cycles)")
    ax.set_title("A. Latency vs. load (uniform random traffic)")
    ax.legend(loc="upper right")
    ax.grid(alpha=0.3)

    # (B) zero-load latency vs. hop count
    ax = axes[1]
    for topo in LABELS:
        g = s[s["topology"] == topo]
        ax.scatter(g["avg_hops"], g["zero_load_latency"], marker=MARKERS[topo],
                   color=COLORS[topo], s=55, label=LABELS[topo], edgecolors="black", lw=0.5)
    xs = np.linspace(0.8, 8.2, 10)
    ax.plot(xs, slope * xs + intercept, "k--", lw=1)
    ax.text(0.9, 20.5, f"latency = {slope:.2f} x hops + {intercept:.1f}\n$R^2$ = {r2:.3f}",
            fontsize=11)
    ax.set_xlabel("average hops (graph shortest path)")
    ax.set_ylabel("low-load latency (cycles)")
    ax.set_title("B. Low load: latency is set by hop count")
    ax.grid(alpha=0.3)

    # (C) predicted vs. simulated saturation
    ax = axes[2]
    # cells predicted at or above 0.8 can't be checked with a sweep ending at 0.8
    shown = s[s["predicted_saturation"] < MAX_RATE]
    for topo in LABELS:
        g = shown[shown["topology"] == topo]
        ax.scatter(g["predicted_saturation"], g["simulated_saturation"].fillna(MAX_RATE),
                   marker=MARKERS[topo], color=COLORS[topo], s=60, label=LABELS[topo],
                   edgecolors="black", lw=0.5)
    ax.plot([0, MAX_RATE], [0, MAX_RATE], "k--", lw=1)
    ax.text(0.03, 0.08, "prediction = simulation", rotation=40, fontsize=10, color="0.3")
    ax.legend(loc="upper left")
    ring_ur = s[(s["topology"] == "Ring") & (s["pattern"] == "uniform_random")].iloc[0]
    ax.annotate("Ring, uniform:\ndeadlock before\nbandwidth limit",
                (ring_ur["predicted_saturation"], ring_ur["simulated_saturation"]),
                xytext=(0.52, 0.12), fontsize=10, color=COLORS["Ring"],
                arrowprops=dict(arrowstyle="->", color=COLORS["Ring"]))
    ax.set_xlim(0, MAX_RATE)
    ax.set_ylim(0, MAX_RATE)
    ax.set_xlabel("predicted saturation = 1 / load on busiest link")
    ax.set_ylabel("simulated saturation (gem5)")
    ax.set_title("C. High load: the busiest link predicts saturation")
    ax.grid(alpha=0.3)

    fig.suptitle("Preliminary results: 4 topologies x 8 traffic patterns x 32 injection rates "
                 "= 1,024 gem5/Garnet simulations (16 cores, 1-flit packets)", fontsize=13, y=1.01)
    fig.tight_layout()
    out = FIG / "prelim_results.png"
    fig.savefig(out, dpi=200, bbox_inches="tight")
    print(f"wrote {out}")
    print(f"zero-load fit: latency = {slope:.3f} * hops + {intercept:.2f}, R^2 = {r2:.4f}")
    # Same cells as the report's saturation table: tornado is merged into
    # neighbor (identical at 4x4) and deadlocked cells are excluded.
    err = s[(s["pattern"] != "tornado") & s["deadlock_rate"].isna()]
    # absolute error per cell
    diff = (err["simulated_saturation"] - err["predicted_saturation"]).abs()
    print(f"saturation prediction over {len(err)} cells (no tornado, no deadlock): "
          f"MAE = {diff.mean():.3f}, "
          f"mean error relative to prediction = {100 * (diff / err['predicted_saturation']).mean():.1f}%, "
          f"relative to simulation = {100 * (diff / err['simulated_saturation']).mean():.1f}%")
    for col in ["predicted_saturation", "simulated_saturation"]:
        print(col)
        print(s.pivot(index="topology", columns="pattern", values=col).round(3).to_string())


if __name__ == "__main__":
    main()
