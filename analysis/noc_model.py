"""Shared network model: topologies, Garnet traffic patterns, routing, link load.

Everything is parameterized by k: the k x k grid of endpoints (N = k * k cores)
that Garnet's synthetic traffic patterns are defined on. Standard library only,
so prediction-only scripts run without the analysis venv.

Link loads follow Dally & Towles (2004): with every core injecting 1 flit/cycle,
gamma[link] is the expected flits/cycle on that directed link, and the ideal
saturation throughput is min(1, 1 / max gamma).
"""

import heapq
from collections import defaultdict, deque

PATTERNS = [
    "uniform_random", "transpose", "bit_complement", "bit_reverse",
    "bit_rotation", "shuffle", "tornado", "neighbor",
]

# Names match the --topology values used by scripts/sweep.py.
TOPOLOGIES = ["Mesh_XY", "Torus", "Ring", "Tree"]
# Same graph and routing as Torus, different wire lengths (topologies/*.py).
WIRE_VARIANTS = {"TorusUnfolded": "Torus", "TorusFolded": "Torus"}


def base_topology(topology):
    return WIRE_VARIANTS.get(topology, topology)


def coords(i, k):
    return i % k, i // k


def idx(x, y, k):
    return y * k + x


# ---------------------------------------------------------------- traffic

def destination(name, s, k):
    """Destination functions from GarnetSyntheticTraffic.cc (k must be a power of 2)."""
    n = k * k
    x, y = coords(s, k)
    if name == "transpose":
        return idx(y, x, k)
    if name == "bit_complement":
        return idx(k - x - 1, k - y - 1, k)
    if name == "tornado":
        return idx((x + k // 2 - 1) % k, y, k)
    if name == "neighbor":
        return idx((x + 1) % k, y, k)
    if name == "shuffle":
        return s * 2 if s < n // 2 else s * 2 - n + 1
    if name == "bit_reverse":
        return int(format(s, f"0{n.bit_length() - 1}b")[::-1], 2)
    if name == "bit_rotation":
        return s // 2 if s % 2 == 0 else s // 2 + n // 2
    raise ValueError(name)


def traffic(name, k):
    """{(src, dst): rate} with each source injecting 1 in total.

    uniform_random includes src == dst, as in Garnet, so measured average hops
    are the graph average times (N - 1) / N.
    """
    n = k * k
    if name == "uniform_random":
        return {(s, d): 1.0 / n for s in range(n) for d in range(n)}
    return {(s, destination(name, s, k)): 1.0 for s in range(n)}


# ------------------------------------------------------------- topologies
# Undirected adjacency {router: set(routers)}; endpoints[i] is core i's router.

def grid(k, wrap=False):
    adj = defaultdict(set)
    for i in range(k * k):
        x, y = coords(i, k)
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            a, b = x + dx, y + dy
            if wrap:
                a, b = a % k, b % k
            if 0 <= a < k and 0 <= b < k:
                adj[i].add(idx(a, b, k))
    return adj


def ring(n):
    adj = defaultdict(set)
    for i in range(n):
        adj[i].add((i + 1) % n)
        adj[(i + 1) % n].add(i)
    return adj


def tree(n_leaves):
    """Binary tree in heap order (same labels as nx.balanced_tree)."""
    adj = defaultdict(set)
    for c in range(1, 2 * n_leaves - 1):
        p = (c - 1) // 2
        adj[c].add(p)
        adj[p].add(c)
    return adj


def flattened_butterfly(k):
    adj = defaultdict(set)
    for i in range(k * k):
        x, y = coords(i, k)
        adj[i].update(idx(x2, y, k) for x2 in range(k) if x2 != x)
        adj[i].update(idx(x, y2, k) for y2 in range(k) if y2 != y)
    return adj


def build(topology, k):
    """(adjacency, endpoints) for one of TOPOLOGIES with k * k cores."""
    n = k * k
    topology = base_topology(topology)
    if topology == "Mesh_XY":
        return grid(k), list(range(n))
    if topology == "Torus":
        return grid(k, wrap=True), list(range(n))
    if topology == "Ring":
        return ring(n), list(range(n))
    if topology == "Tree":
        return tree(n), list(range(n - 1, 2 * n - 1))
    raise ValueError(topology)


# ---------------------------------------------------------------- routing
# A route maps (src core, dst core) -> {(router, router): fraction of the flow}.

def path_split(paths):
    load = {}
    for p in paths:
        for a, b in zip(p, p[1:]):
            load[(a, b)] = load.get((a, b), 0.0) + 1.0 / len(paths)
    return load


def dimension_order_paths(s, d, k, wrap=False):
    """X then Y. On a torus take the shorter direction; split exact ties."""
    def legs(a, b):
        if a == b:
            return [[]]
        if not wrap:
            return [[1 if b > a else -1] * abs(b - a)]
        fwd, bwd = (b - a) % k, (a - b) % k
        if fwd != bwd:
            return [[1] * fwd] if fwd < bwd else [[-1] * bwd]
        return [[1] * fwd, [-1] * bwd]

    (x, y), (dx, dy) = coords(s, k), coords(d, k)
    paths = []
    for lx in legs(x, dx):
        for ly in legs(y, dy):
            p, cx, cy = [s], x, y
            for step in lx:
                cx = (cx + step) % k
                p.append(idx(cx, cy, k))
            for step in ly:
                cy = (cy + step) % k
                p.append(idx(cx, cy, k))
            paths.append(p)
    return paths


def dimension_order(k, wrap=False):
    return lambda s, d: path_split(dimension_order_paths(s, d, k, wrap))


def per_hop_random_mesh(k):
    """Uniform choice among productive ports at every hop.

    Approximates Garnet's table routing (lookupRoutingTable) when all link
    weights are equal.
    """
    n = k * k

    def route(s, d):
        sx, sy = coords(s, k)
        dx, dy = coords(d, k)
        order = sorted(range(n), key=lambda v: abs(coords(v, k)[0] - sx) + abs(coords(v, k)[1] - sy))
        flow, load = {s: 1.0}, {}
        for v in order:
            if v not in flow or v == d:
                continue
            x, y = coords(v, k)
            nxt = []
            if x != dx:
                nxt.append(idx(x + (1 if dx > x else -1), y, k))
            if y != dy:
                nxt.append(idx(x, y + (1 if dy > y else -1), k))
            for nb in nxt:
                share = flow[v] / len(nxt)
                load[(v, nb)] = load.get((v, nb), 0.0) + share
                flow[nb] = flow.get(nb, 0.0) + share
        return load

    return route


def flattened_butterfly_dor(k):
    def route(s, d):
        (x, y), (dx, dy) = coords(s, k), coords(d, k)
        p = [s]
        if x != dx:
            p.append(idx(dx, y, k))
        if y != dy:
            p.append(idx(dx, dy, k))
        return path_split([p])
    return route


def bfs(adj, s):
    """Distances and shortest-path counts from s."""
    dist, count, q = {s: 0}, {s: 1}, deque([s])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in dist:
                dist[v], count[v] = dist[u] + 1, 0
                q.append(v)
            if dist[v] == dist[u] + 1:
                count[v] += count[u]
    return dist, count


def all_shortest_paths(adj, endpoints=None):
    """Even split over every shortest path: what edge betweenness assumes."""
    cache = {}

    def from_(r):
        if r not in cache:
            cache[r] = bfs(adj, r)
        return cache[r]

    def route(s, d):
        a, b = (endpoints[s], endpoints[d]) if endpoints else (s, d)
        (ds, cs), (dd, cd) = from_(a), from_(b)
        load = {}
        for u in adj:
            for v in adj[u]:
                if ds[u] + 1 + dd[v] == ds[b]:
                    load[(u, v)] = cs[u] * cd[v] / cs[b]
        return load

    return route


def garnet_routing(topology, k):
    """Routing Garnet uses for our topologies.

    Mesh and Torus: table routing with X links weight 1 and Y links weight 2,
    i.e. XY; torus ties go either way at random (split 50/50 here).
    Ring: shortest way around, ties random. Tree: the unique path.
    """
    topology = base_topology(topology)
    if topology == "Mesh_XY":
        return dimension_order(k)
    if topology == "Torus":
        return dimension_order(k, wrap=True)
    adj, endpoints = build(topology, k)
    return all_shortest_paths(adj, endpoints)


# -------------------------------------------------------------- link load

def link_loads(T, route):
    load = defaultdict(float)
    for (s, d), w in T.items():
        if s == d or w == 0:
            continue
        for link, frac in route(s, d).items():
            load[link] += w * frac
    return load


def saturation(load):
    """Ideal saturation throughput, capped at 1 flit/core/cycle."""
    return min(1.0, 1.0 / max(load.values())) if load else 1.0


def avg_hops(T, adj, endpoints):
    total = 0.0
    for (s, d), w in T.items():
        total += w * bfs(adj, endpoints[s])[0][endpoints[d]]
    return total / sum(T.values())


# ------------------------------------------------------------- predictors
# All return predicted saturation throughput in flits/core/cycle.

def routed_saturation(topology, pattern, k):
    """Ours: busiest link under the routing Garnet actually uses."""
    return saturation(link_loads(traffic(pattern, k), garnet_routing(topology, k)))


def betweenness_saturation(topology, pattern, k):
    """Busiest link if every flow splits evenly over all shortest paths."""
    adj, endpoints = build(topology, k)
    return saturation(link_loads(traffic(pattern, k), all_shortest_paths(adj, endpoints)))


def path_length_bound(topology, pattern, k):
    """Singla et al. (NSDI 2014): total link capacity / (N x average hops)."""
    adj, endpoints = build(topology, k)
    capacity = sum(len(adj[u]) for u in adj)
    h = avg_hops(traffic(pattern, k), adj, endpoints)
    return min(1.0, capacity / (k * k * h)) if h > 0 else 1.0


def bisection_cuts(topology, k):
    """Candidate bisections as (cores on one side, links per direction)."""
    n = k * k
    topology = base_topology(topology)
    if topology in ("Mesh_XY", "Torus"):
        per = k * (2 if topology == "Torus" else 1)
        return [({i for i in range(n) if coords(i, k)[0] < k // 2}, per),
                ({i for i in range(n) if coords(i, k)[1] < k // 2}, per)]
    if topology == "Ring":
        return [({(i + o) % n for i in range(n // 2)}, 2) for o in range(n // 2)]
    if topology == "Tree":
        return [(set(range(n // 2)), 1)]
    raise ValueError(topology)


def bisection_bound(topology, pattern, k):
    """Tightest cut: links per direction / traffic crossing per direction."""
    T = traffic(pattern, k)
    best = 1.0
    for side, cap in bisection_cuts(topology, k):
        fwd = sum(w for (s, d), w in T.items() if s in side and d not in side)
        bwd = sum(w for (s, d), w in T.items() if s not in side and d in side)
        if max(fwd, bwd) > 0:
            best = min(best, cap / max(fwd, bwd))
    return best


# ------------------------------------------------- wires, credits, latency
# One tile of wire = one link cycle. Must match int_latency() in topologies/.
# At 16 cores only the torus variants have links longer than one tile: a ring
# can be laid out as a loop through all tiles, and an H-tree over a 4 x 4 grid
# needs at most one tile per link.

def link_latency(topology, k, a, b):
    """Cycles on the router-to-router link a -> b."""
    if topology == "TorusFolded":
        return 2
    if topology == "TorusUnfolded":
        (ax, ay), (bx, by) = coords(a, k), coords(b, k)
        return k - 1 if max(abs(ax - bx), abs(ay - by)) == k - 1 else 1
    return 1


def link_capacity(latency, vcs):
    """Flits/cycle a link sustains with 1-flit packets.

    A VC is held until its credit returns, a round trip of 2 * latency + 2
    cycles (measured, Milestone_2.md Phase 1 note 7).
    """
    return min(1.0, vcs / (2 * latency + 2))


def injection_ceiling(vcs, ext_latency=1):
    """Theta_NI: the NI's VC round trip is one cycle longer, 2 * latency + 3."""
    return min(1.0, vcs / (2 * ext_latency + 3))


def capacity_saturation(topology, pattern, k, vcs=4):
    """Ours with per-link capacity and the NI ceiling.

    min(Theta_NI, min over links of capacity / load). With 1-cycle links and
    4 VCs this equals min(routed_saturation, 0.8).
    """
    load = link_loads(traffic(pattern, k), garnet_routing(topology, k))
    links = min((link_capacity(link_latency(topology, k, *l), vcs) / g
                 for l, g in load.items() if g > 0), default=1.0)
    return min(injection_ceiling(vcs), links)


def routed_latency(topology, pattern, k, overhead, router_latency=1):
    """Ours: zero-load latency along the routed paths, with wire lengths.

    overhead + average over packets of sum(router + link cycles) on the path.
    Self-addressed packets count with 0 hops, as in Garnet.
    """
    T = traffic(pattern, k)
    load = link_loads(T, garnet_routing(topology, k))
    cycles = sum(g * (router_latency + link_latency(topology, k, *l)) for l, g in load.items())
    return overhead + cycles / sum(T.values())


def shortest_latency(topology, pattern, k, overhead, router_latency=1):
    """Routing-agnostic: every packet takes its lowest-latency path (Dijkstra)."""
    adj, endpoints = build(topology, k)
    T = traffic(pattern, k)
    total, dist_cache = 0.0, {}
    for (s, d), w in T.items():
        a = endpoints[s]
        if a not in dist_cache:
            dist, heap = {a: 0}, [(0, a)]
            while heap:
                du, u = heapq.heappop(heap)
                if du > dist[u]:
                    continue
                for v in adj[u]:
                    dv = du + router_latency + link_latency(topology, k, u, v)
                    if dv < dist.get(v, float("inf")):
                        dist[v] = dv
                        heapq.heappush(heap, (dv, v))
            dist_cache[a] = dist
        total += w * dist_cache[a][endpoints[d]]
    return overhead + total / sum(T.values())


def hop_latency(topology, pattern, k, overhead, router_latency=1):
    """Hop count only: every hop costs a router plus a 1-cycle link."""
    adj, endpoints = build(topology, k)
    return overhead + (router_latency + 1) * avg_hops(traffic(pattern, k), adj, endpoints)
