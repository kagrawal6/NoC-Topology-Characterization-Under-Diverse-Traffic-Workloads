# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Predict NoC latency, saturation throughput, and deadlock risk from the graph.

Command-line front end to noc_model.py: prints one row per (topology,
traffic pattern) with the model's predictions. No simulation is run, so a
full table takes well under a second. Standard library only.

Columns:
    hops       average router-to-router hops per packet
    T0         zero-load latency in cycles: routed path length (1-cycle
               routers, per-link wire latency) plus a fixed 5.03-cycle NI
               overhead that we calibrated on our gem5 runs
    bound      routing-aware throughput bound theta* = 1 / (load on the busiest
               directed link), packets/core/cycle, capped at 1
    predicted  bound with the two hardware limits we measured in Garnet:
               the NI limit min(1, VCs / 5) and the per-link credit limit
               min(1, VCs / (2L + 2)) for an L-cycle link
    limit      which term sets `predicted`: link, NI, or none (= 1.0)
    deadlock   "possible" if the channel dependency graph of the routing has
               a cycle for this traffic, "no" if it is acyclic

The hardware limits were measured with 1-cycle routers and 1-flit packets;
for other router designs treat `bound` as the prediction.

Usage:
    python3 analysis/predict.py                                # all 4 topologies x 8 patterns
    python3 analysis/predict.py --topologies Torus --patterns transpose
    python3 analysis/predict.py --k 8 --vcs 8                  # 64 cores, 8 VCs
    python3 analysis/predict.py --topologies Ring Torus --dateline
"""

import argparse
import sys

import noc_model as nm

NI_OVERHEAD = 5.03  # cycles; T_NI fitted once on our 32 one-cycle-link gem5 cells
ALL_TOPOLOGIES = nm.TOPOLOGIES + list(nm.WIRE_VARIANTS)  # the 4 main ones + 2 Torus layouts


def predict(topology, pattern, k, vcs, dateline):
    """Prediction row for one (topology, pattern) as a dict."""
    adj, endpoints = nm.build(topology, k)
    # saturation with the measured hardware limits (VCs split in two with a dateline)
    if dateline:
        predicted = nm.dateline_saturation(topology, pattern, k, vcs)
    else:
        predicted = nm.capacity_saturation(topology, pattern, k, vcs)
    ni = nm.injection_ceiling(vcs)
    # if the prediction equals the NI limit, the NI is the bottleneck; otherwise a link is
    limit = "none" if predicted >= 1.0 else ("NI" if predicted == ni else "link")
    # deadlock is possible only if the channel dependency graph has a cycle
    cycle = nm.find_cycle(nm.channel_dependency_graph(topology, pattern, k, dateline))
    return {
        "topology": topology,
        "pattern": pattern,
        "hops": nm.avg_hops(nm.traffic(pattern, k), adj, endpoints),
        "T0": nm.routed_latency(topology, pattern, k, NI_OVERHEAD),
        "bound": nm.routed_saturation(topology, pattern, k),
        "predicted": predicted,
        "limit": limit,
        "deadlock": f"possible ({len(cycle)}-channel cycle)" if cycle else "no",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--topologies", nargs="+", default=nm.TOPOLOGIES, choices=ALL_TOPOLOGIES)
    p.add_argument("--patterns", nargs="+", default=nm.PATTERNS, choices=nm.PATTERNS)
    p.add_argument("--k", type=int, default=4,
                   help="grid side; N = k*k cores (power of 2, default 4 = 16 cores)")
    p.add_argument("--vcs", type=int, default=4, help="virtual channels per virtual network")
    p.add_argument("--dateline", action="store_true",
                   help="dateline VC classes on Ring/Torus links (needs an even --vcs)")
    args = p.parse_args()

    # the traffic patterns are defined on a power-of-2 grid, like in Garnet
    if args.k < 2 or args.k & (args.k - 1):
        sys.exit("--k must be a power of 2 (2, 4, 8, ...)")
    if args.vcs < 1:
        sys.exit("--vcs must be at least 1")
    if args.dateline and (args.vcs % 2 or set(args.topologies) - {"Ring", "Torus", *nm.WIRE_VARIANTS}):
        sys.exit("--dateline needs an even --vcs and only Ring/Torus topologies")

    # header line, then one row per (topology, pattern)
    print(f"{args.k * args.k} cores, {args.vcs} VCs per vnet"
          + (", dateline VC classes" if args.dateline else ""))
    print(f"{'topology':14s} {'pattern':15s} {'hops':>5s} {'T0':>6s} {'bound':>6s} "
          f"{'predicted':>9s} {'limit':>5s}  deadlock")
    for t in args.topologies:
        for pat in args.patterns:
            r = predict(t, pat, args.k, args.vcs, args.dateline)
            print(f"{t:14s} {pat:15s} {r['hops']:5.2f} {r['T0']:6.2f} {r['bound']:6.3f} "
                  f"{r['predicted']:9.3f} {r['limit']:>5s}  {r['deadlock']}")


if __name__ == "__main__":
    main()
