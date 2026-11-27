"""Compare graph-only saturation predictors against gem5/Garnet (16 cores).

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
              every topology with neighbor traffic (phase1_analysis.py).

Standard library only, so it runs without the analysis venv.

Usage:
    python3 analysis/baseline_comparison.py [results/saturation_summary.csv]
"""

import csv
import sys
from pathlib import Path

import noc_model as nm

ROOT = Path(__file__).resolve().parent.parent
K = 4
CEILING = 0.8

MODELS = [
    ("pathlen", "Average-path-length bound (Singla 2014)"),
    ("bisection", "Bisection bound"),
    ("betweenness", "Betweenness / even split over all shortest paths"),
    ("routed", "Ours: routing-aware busiest link"),
    ("routed_cap", "Ours + 0.8 injection ceiling (4 VCs / 5)"),
]


def evaluate(path):
    rows = []
    for r in csv.DictReader(open(path)):
        topo, pat = r["topology"], r["pattern"]
        routed = nm.routed_saturation(topo, pat, K)
        rows.append({
            "topology": topo,
            "pattern": pat,
            "sim": float(r["simulated_saturation"]),
            "deadlock": r["deadlock_rate"] != "",
            "pathlen": nm.path_length_bound(topo, pat, K),
            "bisection": nm.bisection_bound(topo, pat, K),
            "betweenness": nm.betweenness_saturation(topo, pat, K),
            "routed": routed,
            "routed_cap": min(routed, CEILING),
        })
    return rows


def score(rows, key):
    mae = sum(abs(r[key] - r["sim"]) for r in rows) / len(rows)
    mape = 100 * sum(abs(r[key] - r["sim"]) / r["sim"] for r in rows) / len(rows)
    return mae, mape


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "results" / "saturation_summary.csv"
    rows = evaluate(path)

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
