# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Compare graph-only saturation predictors against gem5/Garnet (16 cores).

PRELIMINARY / quick check. Written between Milestone 1 and the final runs;
the final Table III numbers come from accuracy_analysis.baselines(), which
uses the same noc_model predictors. Run on results/saturation_summary.csv
it gives the same 27-cell MAEs (routed_cap here is min(routed, 0.8), which
equals capacity_saturation at 4 VCs with 1-cycle links). On the default
Milestone 1 file the numbers differ because that sweep stopped at 0.8.
Prints a table only; writes nothing and does not run gem5.

Predictors (all give saturation throughput in flits/node/cycle, capped at 1):
    pathlen   Average-path-length bound (Singla et al., NSDI 2014):
              total directed link capacity / (N * average hops).
    bisection Tightest bisection cut: cut capacity per direction /
              traffic crossing that cut per direction.
    betweenness  Every flow split evenly over ALL shortest paths (what
              edge betweenness assumes), then 1 / max link load.
    routed    Ours: load under the routing Garnet actually uses
              (XY on Mesh/Torus, shortest path on Ring/Tree),
              then 1 / max link load.
    routed_cap  routed, capped at the injection ceiling of the network
              interface: VCs / 5 = 0.8 at 4 VCs, measured identically on
              every topology with neighbor traffic (saturation_analysis.py).

Standard library only, so it runs without the analysis venv.

Usage:
    python3 analysis/baseline_comparison.py [results/prelim_saturation_summary.csv]
"""

import csv
import sys
from pathlib import Path

import noc_model as nm

ROOT = Path(__file__).resolve().parent.parent
K = 4
CEILING = 0.8  # NI limit at 4 VCs (4 / 5)

# (row key, printed name) for every predictor we compare
MODELS = [
    ("pathlen", "Average-path-length bound (Singla 2014)"),
    ("bisection", "Bisection bound"),
    ("betweenness", "Betweenness / even split over all shortest paths"),
    ("routed", "Ours: routing-aware busiest link"),
    ("routed_cap", "Ours + 0.8 injection ceiling (4 VCs / 5)"),
]


def evaluate(path):
    """One dict per cell: measured saturation plus every predictor's value.

    path is a saturation summary CSV with columns topology, pattern,
    simulated_saturation, and deadlock_rate (empty if no deadlock).
    """
    rows = []
    # one CSV row per (topology, pattern) cell
    for r in csv.DictReader(open(path)):
        topo, pat = r["topology"], r["pattern"]
        routed = nm.routed_saturation(topo, pat, K)
        rows.append({
            "topology": topo,
            "pattern": pat,
            "sim": float(r["simulated_saturation"]),
            "deadlock": r["deadlock_rate"] != "",  # empty means it never deadlocked
            "pathlen": nm.path_length_bound(topo, pat, K),
            "bisection": nm.bisection_bound(topo, pat, K),
            "betweenness": nm.betweenness_saturation(topo, pat, K),
            "routed": routed,
            "routed_cap": min(routed, CEILING),
        })
    return rows


def score(rows, key):
    """(MAE, mean relative error in % of the simulated value) for one predictor."""
    mae = sum(abs(r[key] - r["sim"]) for r in rows) / len(rows)
    # same error divided by the measured value, so it is in percent
    mape = 100 * sum(abs(r[key] - r["sim"]) / r["sim"] for r in rows) / len(rows)
    return mae, mape


def main():
    # argv[1]: saturation summary CSV (default: the Milestone 1 one)
    path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "prelim_saturation_summary.csv"
    rows = evaluate(path)

    # per-cell table, then the error of each predictor on two subsets of cells
    print(f"{'topology':9s} {'pattern':15s} {'sim':>6s}" + "".join(f" {k:>11s}" for k, _ in MODELS))
    for r in rows:
        tag = "  DEADLOCK" if r["deadlock"] else ""
        print(f"{r['topology']:9s} {r['pattern']:15s} {r['sim']:6.3f}"
              + "".join(f" {r[k]:11.3f}" for k, _ in MODELS) + tag)

    subsets = [
        ("All cells except Ring uniform deadlock", [r for r in rows if not r["deadlock"]]),
        ("Same, excluding tornado (identical to neighbor at 4x4)",
         [r for r in rows if not r["deadlock"] and r["pattern"] != "tornado"]),
    ]
    for title, sub in subsets:
        print(f"\n{title} (n={len(sub)})")
        for key, name in MODELS:
            mae, mape = score(sub, key)
            print(f"  {name:50s} MAE={mae:.3f}  mean rel. error={mape:5.1f}%")


if __name__ == "__main__":
    main()
