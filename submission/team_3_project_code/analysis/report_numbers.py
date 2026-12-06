# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Report numbers that the other analysis scripts do not print.

While writing the report we computed a few numbers with short one-off
commands. This script collects those commands so the numbers can be checked.
It only calls existing noc_model functions and reads existing CSVs; it adds
no new method and writes no files. Does not run gem5.

Prints, in order:
    Table I        structural properties of the four 16-core topologies
    Table II       simulation run counts, from the row counts of the CSVs
    RQ1            T0 vs. hop count least-squares fit
    RQ2            MAEs without the four neighbor cells
    Limitations    capped MAE after rounding predictions up to the 0.025 grid
    RQ3            16-VC cells within +-5% of theta*, Mesh uniform plateau
    Real world     16 -> 64 core uniform predictions (model only, never simulated)
    Real world     model runtime for all 32 cells (machine-dependent)

Needs results/baselines_summary.csv and vc_summary.csv, so run
saturation_analysis.py and accuracy_analysis.py first.

Usage:
    python analysis/report_numbers.py
"""

import math
import time
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

import noc_model as nm

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
K = 4
STEP = 0.025

# Table II rows -> the CSVs that hold them (one row per gem5 run).
EXPERIMENTS = [
    ("Main sweep", ["main_sweep.csv"]),
    ("Long runs", ["long_runs_100k.csv"]),
    ("VC sweep 8, 16", ["vc_sweep_vc8.csv", "vc_sweep_vc16.csv"]),
    ("VC sweep 1, 2 (Mesh, Tree)", ["vc_sweep_vc1.csv", "vc_sweep_vc2.csv"]),
    ("Neighbor VCs", [f"neighbor_vc{v}.csv" for v in (1, 2, 8, 16)]),
    ("Wire layouts", ["wire_sweep.csv", "wire_sweep_vc16.csv"]),
    ("Deadlock stress", [f"deadlock_stress_vc{v}.csv" for v in (1, 2, 4)]),
    ("CDG stress", [f"cdg_stress_vc{v}.csv" for v in (1, 2, 4)]),
    ("Dateline stress", [f"dateline_stress_vc{v}.csv" for v in (2, 4)]),
    ("Dateline sweep", ["dateline_sweep_vc4.csv", "dateline_sweep_vc8.csv"]),
]


# mean absolute error between two pandas columns
def mae(pred, sim):
    return (pred - sim).abs().mean()


# routers, links, degree, diameter, average hops, and bisection per topology
def table1():
    print("=== Table I: structural properties (16 cores) ===")
    print(f"{'':8s} {'routers':>7s} {'links':>5s} {'degree':>6s} {'diam':>4s} "
          f"{'avg hops':>8s} {'bisection':>9s}")
    for t in nm.TOPOLOGIES:
        adj, ep = nm.build(t, K)
        g = nx.Graph([(u, v) for u in adj for v in adj[u]])  # networkx copy of the graph
        # hop counts between distinct cores (the Tree's switches are not cores)
        hops = [nx.shortest_path_length(g, a, b) for a in ep for b in ep if a != b]
        degs = [g.degree(n) for n in g]
        bisection = min(c for _, c in nm.bisection_cuts(t, K))
        degree = f"{min(degs)}-{max(degs)}" if min(degs) != max(degs) else str(min(degs))
        print(f"{t:8s} {g.number_of_nodes():7d} {g.number_of_edges():5d} {degree:>6s} "
              f"{max(hops):4d} {sum(hops) / len(hops):8.2f} {bisection:9d}")


# number of gem5 runs per experiment = number of rows in its CSVs
def run_counts():
    print("\n=== Table II: simulation runs (rows in each CSV) ===")
    total = 0
    for name, files in EXPERIMENTS:
        n = sum(len(pd.read_csv(RESULTS / f)) for f in files)
        total += n
        print(f"  {name:28s} {n:6,d}")
    print(f"  {'Total':28s} {total:6,d}")


# straight-line fit of zero-load latency against average hop count
def latency_fit():
    print("\n=== RQ1: least-squares fit T0 = a * hops + b over the 32 cells ===")
    # same fit as prelim_results.py, but on the final 3-seed, 5k-warm-up data
    s = pd.read_csv(RESULTS / "saturation_summary.csv")
    a, b = np.polyfit(s["avg_hops"], s["zero_load_latency"], 1)
    resid = s["zero_load_latency"] - (a * s["avg_hops"] + b)  # distance from the line
    t0 = s["zero_load_latency"]
    r2 = 1 - (resid ** 2).sum() / ((t0 - t0.mean()) ** 2).sum()
    print(f"  T0 = {a:.3f} * hops + {b:.3f} cycles, R^2 = {r2:.5f}, "
          f"largest residual {resid.abs().max():.3f} cycles")


# MAE again without the neighbor cells, which every predictor gets right
def neighbor_excluded():
    print("\n=== RQ2: MAE on the 27 cells without the 4 neighbor cells ===")
    b = pd.read_csv(RESULTS / "baselines_summary.csv")
    e = b[b["eval27"] & (b["pattern"] != "neighbor")]
    print(f"  {len(e)} cells: routed {mae(e['routed'], e['sim']):.3f}, "
          f"routed + cap {mae(e['ours_cap'], e['sim']):.3f}, "
          f"betweenness {mae(e['betweenness'], e['sim']):.3f}")


# how much of the error comes from measuring saturation on a 0.025 grid
def grid_rounding():
    print("\n=== Limitations: rounding predictions up to the 0.025 rate grid ===")
    b = pd.read_csv(RESULTS / "baselines_summary.csv")
    e = b[b["eval27"]]

    # first grid rate >= the prediction, the most a grid measurement can report
    def grid(p):
        return min(1.0, math.ceil(round(p / STEP, 6)) * STEP)

    for key in ("betweenness", "routed", "ours_cap"):
        rounded = e[key].map(grid)
        print(f"  {key:12s} MAE {mae(e[key], e['sim']):.3f} raw, "
              f"{mae(rounded, e['sim']):.3f} after rounding")


# at 16 VCs the hardware limits are gone, so any gap to theta* is router contention
def vc16_residual():
    print("\n=== RQ3: router contention at 16 VCs ===")
    s = pd.read_csv(RESULTS / "vc_summary.csv")
    s16 = s[(s["vcs"] == 16) & (s["pattern"] != "tornado") & s["deadlock_rate"].isna()].copy()
    # at 16 VCs Theta_NI = 1 and every link has capacity 1, so pred == theta*
    s16["ratio"] = s16["sim"] / s16["pred"]
    # inclusive: 0.35 / (1/3) is exactly 1.05 but comes out a hair above in floating point
    close = (s16["ratio"] - 1).abs() <= 0.05 + 1e-9
    print(f"  cells within +-5% of theta*: {int(close.sum())} of {len(s16)}")
    print("  cells outside:")
    print(s16[~close][["topology", "pattern", "theta_star", "sim", "ratio"]]
          .sort_values("ratio").round(3).to_string(index=False))
    # Mesh uniform levels off below 1.0 even with 16 VCs
    d = pd.read_csv(RESULTS / "vc_sweep_vc16.csv")
    g = d[(d["topology"] == "Mesh_XY") & (d["pattern"] == "uniform_random") & (d["rate"] >= 0.8)]
    print(f"  Mesh uniform, 16 VCs, offered >= 0.8: mean throughput "
          f"{g['throughput'].mean():.3f} (min {g['throughput'].min():.3f}, "
          f"max {g['throughput'].max():.3f})")


# model-only prediction of how uniform saturation changes from 16 to 64 cores
def scaling():
    print("\n=== Real world: uniform saturation, 16 vs. 64 cores (MODEL ONLY) ===")
    for t in nm.TOPOLOGIES:
        small = nm.routed_saturation(t, "uniform_random", 4)
        large = nm.routed_saturation(t, "uniform_random", 8)
        print(f"  {t:8s} 16 cores {small:.4g}  64 cores {large:.4g}")
    print("  (64-core values are graph predictions; we did not simulate 64 cores)")


# wall-clock time of the model for all 32 cells (to compare with hours of gem5)
def runtime():
    print("\n=== Real world: model runtime for all 32 cells (depends on the machine) ===")
    t0 = time.perf_counter()
    for t in nm.TOPOLOGIES:
        for p in nm.PATTERNS:
            nm.routed_saturation(t, p, K)
            nm.find_cycle(nm.channel_dependency_graph(t, p, K))
    print(f"  routed model + CDG check: {time.perf_counter() - t0:.3f} s")
    # same again with every predictor from Table III
    t0 = time.perf_counter()
    for t in nm.TOPOLOGIES:
        for p in nm.PATTERNS:
            for f in (nm.routed_saturation, nm.betweenness_saturation,
                      nm.path_length_bound, nm.bisection_bound):
                f(t, p, K)
            nm.capacity_saturation(t, p, K, 4)
            nm.find_cycle(nm.channel_dependency_graph(t, p, K))
    print(f"  all predictors + CDG check: {time.perf_counter() - t0:.3f} s")


if __name__ == "__main__":
    table1()
    run_counts()
    latency_fit()
    neighbor_excluded()
    grid_rounding()
    vc16_residual()
    scaling()
    runtime()
