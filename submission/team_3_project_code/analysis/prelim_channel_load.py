# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Preliminary analytical study: graph metrics and ideal saturation throughput.

PRELIMINARY (Milestone 1, model only). Uses 64-node (8x8) networks,
including a hypercube and a flattened butterfly that we never simulated.
None of its output is in the final report; we keep it because it was the
starting point for the routing-aware model. Prints two tables and writes
nothing. Does not run gem5.

For each (topology, routing function, traffic pattern) triple, computes the
per-channel load gamma_c and the ideal throughput bound
    theta* = b / max_c gamma_c          (Dally & Towles, 2004, Ch. 3)
with b = 1 flit/cycle per channel and injection capped at 1 flit/node/cycle.

Traffic patterns, topologies, and routing functions live in noc_model.py.

Usage:
    python analysis/prelim_channel_load.py
"""

import networkx as nx
import numpy as np

import noc_model as nm

K = 8      # 8x8 grid
N = K * K  # 64 nodes

PATTERNS = [
    "uniform_random",
    "transpose",
    "bit_complement",
    "tornado",
    "neighbor",
    "shuffle",
    "bit_reverse",
    "bit_rotation",
]


def graph_metrics():
    """Structural metrics of the 64-node graphs (links, degree, diameter,
    average shortest path, algebraic connectivity lambda2, and how uneven
    edge betweenness is)."""
    # networkx versions of each 64-node topology
    undirected = {
        "Ring-64": nx.cycle_graph(N),
        "Mesh 8x8": nx.grid_2d_graph(K, K),
        "Torus 8x8": nx.grid_2d_graph(K, K, periodic=True),
        "Hypercube 6D": nx.hypercube_graph(6),
        "FlatButterfly 8x8": nx.Graph(nm.flattened_butterfly(K)),
    }
    print(f"{'topology':20s}{'links':>7s}{'degree':>9s}{'diam':>6s}{'ASPL':>7s}"
          f"{'lambda2':>9s}{'maxEB/meanEB':>14s}")
    for name, G in undirected.items():
        degs = [deg for _, deg in G.degree()]
        eb = list(nx.edge_betweenness_centrality(G, normalized=False).values())
        lam2 = sorted(nx.laplacian_spectrum(G))[1]  # second-smallest Laplacian eigenvalue
        print(f"{name:20s}{G.number_of_edges():7d}{f'{min(degs)}-{max(degs)}':>9s}"
              f"{nx.diameter(G):6d}{nx.average_shortest_path_length(G):7.2f}"
              f"{lam2:9.3f}{max(eb) / np.mean(eb):14.2f}")


def throughput_table():
    """theta* for each topology/routing pair under each traffic pattern."""
    # (label, route function) pairs; each route function comes from noc_model
    configs = [
        ("Ring-64, minimal", nm.all_shortest_paths(nm.ring(N))),
        ("Mesh, XY (DOR)", nm.dimension_order(K)),
        ("Mesh, per-hop random min", nm.per_hop_random_mesh(K)),
        ("Mesh, all-min-paths split", nm.all_shortest_paths(nm.grid(K))),
        ("Torus, minimal", nm.all_shortest_paths(nm.grid(K, wrap=True))),
        ("FlatButterfly, DOR", nm.flattened_butterfly_dor(K)),
    ]
    print("\nIdeal saturation throughput theta* (flits/node/cycle)")
    print(f"{'topology / routing':28s}" + "".join(f"{p[:10]:>11s}" for p in PATTERNS))
    for name, route in configs:
        # theta* = 1 / busiest channel load, for every pattern
        row = [nm.saturation(nm.link_loads(nm.traffic(p, K), route)) for p in PATTERNS]
        print(f"{name:28s}" + "".join(f"{v:11.3f}" for v in row))


if __name__ == "__main__":
    graph_metrics()
    throughput_table()
