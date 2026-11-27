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
    routed_cap  routed, capped at the 0.8 ceiling seen identically on
              every topology (endpoint injection limit + sweep end).

Standard library only, so it runs without the analysis venv.

Usage:
    python3 analysis/baseline_comparison.py [results/saturation_summary.csv]
"""

import csv
import sys
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
K = 4
N = K * K
CEILING = 0.8


def coords(i):
    return i % K, i // K


def idx(x, y):
    return y * K + x


def traffic_matrix(name):
    """Destination functions from GarnetSyntheticTraffic.cc."""
    T = {}
    for s in range(N):
        if name == "uniform_random":
            for d in range(N):
                T[(s, d)] = 1.0 / N
            continue
        x, y = coords(s)
        d = {
            "transpose": idx(y, x),
            "bit_complement": idx(K - x - 1, K - y - 1),
            "tornado": idx((x + K // 2 - 1) % K, y),
            "neighbor": idx((x + 1) % K, y),
            "shuffle": s * 2 if s < N // 2 else s * 2 - N + 1,
            "bit_reverse": int(format(s, f"0{N.bit_length() - 1}b")[::-1], 2),
            "bit_rotation": s // 2 if s % 2 == 0 else s // 2 + N // 2,
        }[name]
        T[(s, d)] = 1.0
    return T


def grid(wrap):
    G = defaultdict(set)
    for i in range(N):
        x, y = coords(i)
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            a, b = x + dx, y + dy
            if wrap:
                a, b = a % K, b % K
            if 0 <= a < K and 0 <= b < K:
                G[i].add(idx(a, b))
    return G, list(range(N))


def ring():
    G = defaultdict(set)
    for i in range(N):
        G[i].add((i + 1) % N)
        G[(i + 1) % N].add(i)
    return G, list(range(N))


def tree():
    """Binary tree in heap order; leaves N-1 .. 2N-2 are the endpoints."""
    G = defaultdict(set)
    for c in range(1, 2 * N - 1):
        p = (c - 1) // 2
        G[c].add(p)
        G[p].add(c)
    return G, list(range(N - 1, 2 * N - 1))


TOPOLOGIES = {"Mesh_XY": grid(False), "Torus": grid(True), "Ring": ring(), "Tree": tree()}


def bfs(G, s):
    dist, count, q = {s: 0}, {s: 1}, deque([s])
    while q:
        u = q.popleft()
        for v in G[u]:
            if v not in dist:
                dist[v], count[v] = dist[u] + 1, 0
                q.append(v)
            if dist[v] == dist[u] + 1:
                count[v] += count[u]
    return dist, count


def even_split_loads(G, ep, T):
    load = defaultdict(float)
    for (s, d), w in T.items():
        if s == d:
            continue
        a, b = ep[s], ep[d]
        ds, cs = bfs(G, a)
        dd, cd = bfs(G, b)
        for u in G:
            for v in G[u]:
                if ds[u] + 1 + dd[v] == ds[b]:
                    load[(u, v)] += w * cs[u] * cd[v] / cs[b]
    return load


def dimension_order_paths(s, d, wrap):
    """X then Y. On a torus take the shorter direction; split exact ties."""
    def legs(a, b):
        if a == b:
            return [[]]
        if not wrap:
            return [[1 if b > a else -1] * abs(b - a)]
        fwd, bwd = (b - a) % K, (a - b) % K
        if fwd != bwd:
            return [[1] * fwd] if fwd < bwd else [[-1] * bwd]
        return [[1] * fwd, [-1] * bwd]

    (x, y), (dx, dy) = coords(s), coords(d)
    paths = []
    for lx in legs(x, dx):
        for ly in legs(y, dy):
            p, cx, cy = [s], x, y
            for step in lx:
                cx = (cx + step) % K
                p.append(idx(cx, cy))
            for step in ly:
                cy = (cy + step) % K
                p.append(idx(cx, cy))
            paths.append(p)
    return paths


def routed_loads(topo, T):
    G, ep = TOPOLOGIES[topo]
    if topo in ("Ring", "Tree"):
        return even_split_loads(G, ep, T)
    load = defaultdict(float)
    for (s, d), w in T.items():
        if s == d:
            continue
        paths = dimension_order_paths(s, d, topo == "Torus")
        for p in paths:
            for e in zip(p, p[1:]):
                load[e] += w / len(paths)
    return load


def from_load(load):
    return min(1.0, 1.0 / max(load.values())) if load else 1.0


def avg_hops(topo, T):
    G, ep = TOPOLOGIES[topo]
    total = 0.0
    for (s, d), w in T.items():
        total += w * bfs(G, ep[s])[0][ep[d]]
    return total / sum(T.values())


def path_length_bound(topo, T):
    G, _ = TOPOLOGIES[topo]
    capacity = sum(len(G[u]) for u in G)
    h = avg_hops(topo, T)
    return min(1.0, capacity / (N * h)) if h > 0 else 1.0


def cuts(topo):
    """Candidate bisections as (set of endpoint indices on one side, links per direction)."""
    if topo in ("Mesh_XY", "Torus"):
        per = K * (2 if topo == "Torus" else 1)
        return [({i for i in range(N) if coords(i)[0] < K // 2}, per),
                ({i for i in range(N) if coords(i)[1] < K // 2}, per)]
    if topo == "Ring":
        return [({(i + o) % N for i in range(N // 2)}, 2) for o in range(N // 2)]
    return [(set(range(N // 2)), 1)]


def bisection_bound(topo, T):
    best = 1.0
    for side, cap in cuts(topo):
        fwd = sum(w for (s, d), w in T.items() if s in side and d not in side)
        bwd = sum(w for (s, d), w in T.items() if s not in side and d in side)
        if max(fwd, bwd) > 0:
            best = min(best, cap / max(fwd, bwd))
    return best


MODELS = [
    ("pathlen", "Average-path-length bound (Singla 2014)"),
    ("bisection", "Bisection bound"),
    ("betweenness", "Betweenness / even split over all shortest paths"),
    ("routed", "Ours: routing-aware busiest link"),
    ("routed_cap", "Ours + 0.8 endpoint/sweep ceiling"),
]


def evaluate(path):
    rows = []
    for r in csv.DictReader(open(path)):
        topo, pat = r["topology"], r["pattern"]
        G, ep = TOPOLOGIES[topo]
        T = traffic_matrix(pat)
        routed = from_load(routed_loads(topo, T))
        rows.append({
            "topology": topo,
            "pattern": pat,
            "sim": float(r["simulated_saturation"]),
            "deadlock": r["deadlock_rate"] != "",
            "pathlen": path_length_bound(topo, T),
            "bisection": bisection_bound(topo, T),
            "betweenness": from_load(even_split_loads(G, ep, T)),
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
