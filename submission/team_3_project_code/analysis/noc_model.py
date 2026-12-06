# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Shared network model: topologies, Garnet traffic patterns, routing, link load.

This is the core of the graph analysis. Every other script in analysis/ imports
it. It never runs gem5; it only computes predictions from the graph.

Everything is parameterized by k: the k x k grid of endpoints (N = k * k cores)
that Garnet's synthetic traffic patterns are defined on. The report uses k = 4
(16 cores); k = 8 is only used for model-only 64-core predictions. Standard
library only, so prediction-only scripts run without the analysis venv.

Data structures used throughout:
    traffic matrix T   {(src core, dst core): rate}. Each source injects a
                       total of 1 packet/cycle, so loads come out per unit of
                       offered load.
    adjacency          {router: set(neighbor routers)}, undirected. Each
                       undirected edge is one physical link (two directions).
    endpoints          endpoints[i] = router that core i is attached to. On the
                       Mesh, Torus, and Ring this is router i. On the Tree the
                       cores sit on the 16 leaves and the 15 internal routers
                       only forward traffic, so routers (31) != cores (16).
    route(s, d)        {(router a, router b): fraction of the s->d flow that
                       uses the directed channel a -> b}. Fractions below 1
                       mean the flow is split over several paths.
    load / gamma       {(a, b): packets/cycle on directed channel a -> b when
                       every core injects 1 packet/cycle}. Direction matters
                       because the two directions of a link have separate
                       buffers and separate capacity.

Link loads follow Dally & Towles (2004): with every core injecting 1 flit/cycle,
gamma[link] is the expected flits/cycle on that directed link, and the ideal
saturation throughput is min(1, 1 / max gamma). All our packets are 1 flit, so
packets and flits are the same thing here.
"""

import heapq
from collections import defaultdict, deque

# Garnet's synthetic traffic patterns (the --synthetic names in gem5)
PATTERNS = [
    "uniform_random", "transpose", "bit_complement", "bit_reverse",
    "bit_rotation", "shuffle", "tornado", "neighbor",
]

# Names match the --topology values used by simulation/sweep.py.
TOPOLOGIES = ["Mesh_XY", "Torus", "Ring", "Tree"]
# Same graph and routing as Torus, different wire lengths (topologies/*.py).
WIRE_VARIANTS = {"TorusUnfolded": "Torus", "TorusFolded": "Torus"}


def base_topology(topology):
    # the wire-length variants share the plain Torus graph and routing
    return WIRE_VARIANTS.get(topology, topology)


# core i sits at grid position (x, y) = (i mod k, i div k), the same numbering
# Garnet's traffic generator uses, and it is reused on every topology so the
# comparison between topologies uses the exact same source-destination pairs
def coords(i, k):
    return i % k, i // k


# inverse of coords(): grid position back to the core id
def idx(x, y, k):
    return y * k + x


# ---------------------------------------------------------------- traffic

def destination(name, s, k):
    """Destination functions from GarnetSyntheticTraffic.cc (k must be a power of 2).

    Neighbor and tornado wrap around within a row, so the core at x = k-1
    sends to x = 0. At k = 4 tornado's offset k/2 - 1 is 1, so tornado and
    neighbor give the same mapping and we leave tornado out of error averages.
    """
    n = k * k
    x, y = coords(s, k)
    if name == "transpose":  # swap x and y
        return idx(y, x, k)
    if name == "bit_complement":  # mirror through the center of the grid
        return idx(k - x - 1, k - y - 1, k)
    if name == "tornado":  # k/2 - 1 steps to the right in the same row
        return idx((x + k // 2 - 1) % k, y, k)
    if name == "neighbor":  # one step to the right in the same row
        return idx((x + 1) % k, y, k)
    if name == "shuffle":  # rotate the bits of the core id left by one
        return s * 2 if s < n // 2 else s * 2 - n + 1
    if name == "bit_reverse":  # write the id in binary and reverse the bits
        return int(format(s, f"0{n.bit_length() - 1}b")[::-1], 2)
    if name == "bit_rotation":  # rotate the bits of the core id right by one
        return s // 2 if s % 2 == 0 else s // 2 + n // 2
    raise ValueError(name)


def traffic(name, k):
    """{(src, dst): rate} with each source injecting 1 in total.

    uniform_random includes src == dst, as in Garnet, so measured average hops
    are the graph average times (N - 1) / N. Self-addressed packets still pass
    through the NI and the local router in Garnet, but they cross no
    router-to-router link, so they add no channel load (see link_loads).
    """
    n = k * k
    if name == "uniform_random":
        # every source spreads its 1 packet/cycle evenly over all n cores
        return {(s, d): 1.0 / n for s in range(n) for d in range(n)}
    # permutation patterns: each source sends everything to one destination
    return {(s, destination(name, s, k)): 1.0 for s in range(n)}


# ------------------------------------------------------------- topologies
# Undirected adjacency {router: set(routers)}; endpoints[i] is core i's router.

def grid(k, wrap=False):
    """k x k mesh, or a torus if wrap=True (adds the wraparound links)."""
    adj = defaultdict(set)
    for i in range(k * k):
        x, y = coords(i, k)
        # connect to the east, west, north, and south neighbors
        for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            a, b = x + dx, y + dy
            if wrap:
                # torus: stepping off one edge comes back in on the other
                a, b = a % k, b % k
            # mesh: neighbors outside the grid don't exist
            if 0 <= a < k and 0 <= b < k:
                adj[i].add(idx(a, b, k))
    return adj


def ring(n):
    # router i is linked to i + 1, and router n - 1 back to router 0
    adj = defaultdict(set)
    for i in range(n):
        adj[i].add((i + 1) % n)
        adj[(i + 1) % n].add(i)
    return adj


def tree(n_leaves):
    """Binary tree in heap order (same labels as nx.balanced_tree).

    Router 0 is the root and router c has parent (c - 1) // 2, the same ids as
    topologies/Tree.py. The leaves are routers n_leaves-1 .. 2*n_leaves-2.
    """
    adj = defaultdict(set)
    for c in range(1, 2 * n_leaves - 1):
        p = (c - 1) // 2
        adj[c].add(p)
        adj[p].add(c)
    return adj


def flattened_butterfly(k):
    # only used by the Milestone 1 analytical study (prelim_channel_load.py);
    # we never simulated a flattened butterfly
    adj = defaultdict(set)
    for i in range(k * k):
        x, y = coords(i, k)
        # every router links directly to all others in its row and its column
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
        # cores live on the leaves only, so core i maps to router n - 1 + i
        return tree(n), list(range(n - 1, 2 * n - 1))
    raise ValueError(topology)


# ---------------------------------------------------------------- routing
# A route maps (src core, dst core) -> {(router, router): fraction of the flow}.

def path_split(paths):
    """Split one flow evenly over the given router paths.

    Used when Garnet breaks a routing tie at random (e.g. the two directions
    around a Torus ring at distance k/2): on average each path gets an equal
    share, so each directed channel on a path gets 1 / len(paths).
    """
    load = {}
    for p in paths:
        # consecutive routers on the path are the directed channels it uses
        for a, b in zip(p, p[1:]):
            load[(a, b)] = load.get((a, b), 0.0) + 1.0 / len(paths)
    return load


def dimension_order_paths(s, d, k, wrap=False):
    """X then Y. On a torus take the shorter direction; split exact ties."""
    # list of possible step sequences (+1 or -1 per hop) along one dimension
    def legs(a, b):
        if a == b:
            return [[]]
        if not wrap:
            # mesh: only one way to go
            return [[1 if b > a else -1] * abs(b - a)]
        # torus: hops going forward vs. backward around the ring
        fwd, bwd = (b - a) % k, (a - b) % k
        if fwd != bwd:
            return [[1] * fwd] if fwd < bwd else [[-1] * bwd]
        # both ring directions are the same distance: keep both paths
        return [[1] * fwd, [-1] * bwd]

    (x, y), (dx, dy) = coords(s, k), coords(d, k)
    # all X legs first, then the Y leg, so a packet never turns from Y back to X
    paths = []
    for lx in legs(x, dx):
        for ly in legs(y, dy):
            # walk the X leg, then the Y leg, recording every router visited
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
    # XY routing as a route(s, d) function (XY on the Mesh, XY with the
    # shorter direction on the Torus)
    return lambda s, d: path_split(dimension_order_paths(s, d, k, wrap))


def per_hop_random_mesh(k):
    """Uniform choice among productive ports at every hop.

    Approximates Garnet's table routing (lookupRoutingTable) when all link
    weights are equal. Only used in the Milestone 1 study; our gem5 Mesh uses
    X weight 1 and Y weight 2, which gives XY routing instead.
    """
    n = k * k

    def route(s, d):
        sx, sy = coords(s, k)
        dx, dy = coords(d, k)
        # visit routers in order of distance from s, so all the flow arriving
        # at a router is known before we split it onward
        order = sorted(range(n), key=lambda v: abs(coords(v, k)[0] - sx) + abs(coords(v, k)[1] - sy))
        flow, load = {s: 1.0}, {}
        for v in order:
            if v not in flow or v == d:
                continue
            x, y = coords(v, k)
            # productive ports: the ones that move the packet closer to d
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
    # Milestone 1 study only: one hop in X, then one hop in Y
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
    """Distances and shortest-path counts from s.

    Returns (dist, count): dist[v] is the hop distance from s, and count[v] is
    how many different shortest paths go from s to v.
    """
    dist, count, q = {s: 0}, {s: 1}, deque([s])
    while q:
        u = q.popleft()
        for v in adj[u]:
            if v not in dist:
                # first time we reach v: it is one hop further than u
                dist[v], count[v] = dist[u] + 1, 0
                q.append(v)
            # every shortest path to u extends to a shortest path to v
            if dist[v] == dist[u] + 1:
                count[v] += count[u]
    return dist, count


def all_shortest_paths(adj, endpoints=None):
    """Even split over every shortest path: what edge betweenness assumes.

    The share of an s -> d flow on channel u -> v is
        (# shortest paths s->u) * (# shortest paths v->d) / (# shortest s->d)
    whenever u -> v lies on some shortest path, which is the standard
    edge-betweenness count. Weighting it by the traffic matrix (link_loads)
    gives traffic-weighted edge betweenness, our betweenness baseline. On the
    Ring and Tree this is also what Garnet does, since the Tree has a single
    path and Ring ties at distance N/2 are broken at random (50/50).
    """
    cache = {}  # router -> bfs() result, so each BFS runs only once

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
                # u -> v is on a shortest a -> b path exactly when this holds
                if ds[u] + 1 + dd[v] == ds[b]:
                    load[(u, v)] = cs[u] * cd[v] / cs[b]
        return load

    return route


def garnet_routing(topology, k):
    """Routing Garnet uses for our topologies.

    Mesh and Torus: table routing with X links weight 1 and Y links weight 2,
    i.e. XY; torus ties go either way at random (split 50/50 here).
    Ring: shortest way around, ties random. Tree: the unique path.
    This is the routing function R in the report; the routing-aware model
    differs from the betweenness baseline only on the Mesh and Torus.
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
    """Channel load gamma_c = sum over flows of T[s, d] * P_sd(c) (report Eq. 3).

    T is the traffic matrix and route(s, d) gives P_sd, the fraction of each
    flow on each directed channel. The result is in packets/cycle per channel
    when every core injects one packet per cycle.
    """
    load = defaultdict(float)  # missing channels have load 0
    for (s, d), w in T.items():
        # self traffic does not use any router-to-router links
        if s == d or w == 0:
            continue
        for link, frac in route(s, d).items():
            load[link] += w * frac
    return load


def saturation(load):
    """Ideal saturation throughput, capped at 1 flit/core/cycle (report Eq. 4).

    A channel carries at most 1 flit/cycle, so the busiest channel saturates
    first: the network saturates at an injection rate of 1 / max gamma.
    """
    return min(1.0, 1.0 / max(load.values())) if load else 1.0


def avg_hops(T, adj, endpoints):
    """Traffic-weighted average shortest-path hop count (self traffic = 0 hops)."""
    total = 0.0
    for (s, d), w in T.items():
        # hop distance between the routers of the two cores, weighted by traffic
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
    """Singla et al. (NSDI 2014): total link capacity / (N x average hops).

    Every hop of every packet uses one unit of some directed link's capacity,
    so N * rate * avg_hops can never exceed the total capacity |C|. Singla et
    al. derive it for uniform traffic; we apply it to every pattern.
    """
    adj, endpoints = build(topology, k)
    # each undirected link is two directed channels of capacity 1
    capacity = sum(len(adj[u]) for u in adj)
    h = avg_hops(traffic(pattern, k), adj, endpoints)
    return min(1.0, capacity / (k * k * h)) if h > 0 else 1.0


def bisection_cuts(topology, k):
    """Candidate bisections as (cores on one side, links per direction).

    We only use the standard cuts: the two grid halvings on the Mesh and
    Torus, every diameter of the Ring, and the root on the Tree.
    """
    n = k * k
    topology = base_topology(topology)
    if topology in ("Mesh_XY", "Torus"):
        # a vertical or horizontal cut through the middle crosses k links,
        # or 2k on the torus because of the wraparound links
        per = k * (2 if topology == "Torus" else 1)
        return [({i for i in range(n) if coords(i, k)[0] < k // 2}, per),
                ({i for i in range(n) if coords(i, k)[1] < k // 2}, per)]
    if topology == "Ring":
        # any half of the ring, cut at two places (2 links)
        return [({(i + o) % n for i in range(n // 2)}, 2) for o in range(n // 2)]
    if topology == "Tree":
        # left vs. right half of the leaves: cut one of the root's two links
        return [(set(range(n // 2)), 1)]
    raise ValueError(topology)


def bisection_bound(topology, pattern, k):
    """Tightest cut: links per direction / traffic crossing per direction."""
    T = traffic(pattern, k)
    best = 1.0
    for side, cap in bisection_cuts(topology, k):
        # traffic crossing the cut in each direction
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
        # the wraparound links are the ones joining column/row 0 and k - 1
        (ax, ay), (bx, by) = coords(a, k), coords(b, k)
        return k - 1 if max(abs(ax - bx), abs(ay - by)) == k - 1 else 1
    return 1


def link_capacity(latency, vcs):
    """Flits/cycle a router-to-router link sustains with 1-flit packets (b_c).

    A VC is held until its credit returns, a round trip of 2 * latency + 2
    cycles, so `vcs` VCs carry at most vcs / (2L + 2) flits per cycle. This
    formula was measured in our Garnet setup (1-cycle routers, 1-flit packets;
    we swept link latency 1-3 on the Mesh), not derived from the source, and
    should not be treated as a general hardware law.
    """
    return min(1.0, vcs / (2 * latency + 2))


def injection_ceiling(vcs, ext_latency=1):
    """Theta_NI: the NI's VC round trip is one cycle longer, 2 * latency + 3.

    ext_latency is the NI-to-router link latency. It is 1 cycle in every
    experiment we ran (the wire layouts only lengthen router-to-router links),
    so Theta_NI = min(1, VCs / 5). Also measured in Garnet, not derived.
    """
    return min(1.0, vcs / (2 * ext_latency + 3))


def capacity_saturation(topology, pattern, k, vcs=4):
    """Ours with per-link capacity and the NI ceiling (report Eq. 5).

    min(Theta_NI, min over links of capacity / load). With 1-cycle links and
    4 VCs this equals min(routed_saturation, 0.8).
    """
    load = link_loads(traffic(pattern, k), garnet_routing(topology, k))
    # rate at which each link hits its own capacity; the smallest one wins
    links = min((link_capacity(link_latency(topology, k, *l), vcs) / g
                 for l, g in load.items() if g > 0), default=1.0)
    return min(injection_ceiling(vcs), links)


def routed_latency(topology, pattern, k, overhead, router_latency=1):
    """Ours: zero-load latency along the routed paths, with wire lengths.

    overhead + average over packets of sum(router + link cycles) on the path.
    Self-addressed packets count with 0 hops, as in Garnet. This is report
    Eq. 2. `overhead` is T_NI, calibrated once (5.03 cycles) on the 32
    one-cycle-link cells in accuracy_analysis.wire() and not refit afterwards.
    Summing load * per-hop delay over channels equals summing delay along each
    routed path, weighted by how much traffic takes that path.
    """
    T = traffic(pattern, k)
    load = link_loads(T, garnet_routing(topology, k))
    # each unit of load on a link costs one router plus that link's cycles
    cycles = sum(g * (router_latency + link_latency(topology, k, *l)) for l, g in load.items())
    return overhead + cycles / sum(T.values())


def shortest_latency(topology, pattern, k, overhead, router_latency=1):
    """Routing-agnostic: every packet takes its lowest-latency path (Dijkstra).

    Wire-aware but ignores how Garnet actually routes (by hop weight, not by
    delay), which is why it misses on the unfolded Torus.
    """
    adj, endpoints = build(topology, k)
    T = traffic(pattern, k)
    total, dist_cache = 0.0, {}
    for (s, d), w in T.items():
        a = endpoints[s]
        if a not in dist_cache:
            # Dijkstra from a; each hop costs a router plus the link latency
            dist, heap = {a: 0}, [(0, a)]
            while heap:
                du, u = heapq.heappop(heap)
                if du > dist[u]:  # stale heap entry, already found shorter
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
    """Hop count only: every hop costs a router plus a 1-cycle link (report Eq. 1)."""
    adj, endpoints = build(topology, k)
    return overhead + (router_latency + 1) * avg_hops(traffic(pattern, k), adj, endpoints)


# --------------------------------------------------- channel dependencies
# Dally & Seitz (1987): routing is deadlock-free if its channel dependency
# graph (CDG) is acyclic. Nodes are directed router-to-router links, plus a VC
# class when datelines are on; a -> b if some routed packet can hold a while
# requesting b. Injection and ejection channels cannot be on a cycle.

def garnet_paths(topology, k, s, d):
    """Every router path Garnet's routing can give a packet from core s to d.

    Mesh/Torus: the XY paths (both directions on a Torus tie). Ring/Tree: all
    shortest paths, found by walking toward d one hop closer at a time.
    """
    topology = base_topology(topology)
    if topology in ("Mesh_XY", "Torus"):
        return dimension_order_paths(s, d, k, wrap=topology == "Torus")
    adj, endpoints = build(topology, k)
    a, b = endpoints[s], endpoints[d]
    to_b = bfs(adj, b)[0]  # hop distance from every router to b
    # depth-first walk that only takes hops getting one step closer to b
    paths, stack = [], [[a]]
    while stack:
        p = stack.pop()
        if p[-1] == b:
            paths.append(p)
            continue
        stack.extend(p + [v] for v in adj[p[-1]] if to_b[v] == to_b[p[-1]] - 1)
    return paths


def link_dimension(topology, k, a, b):
    """Ring dimension of link a -> b (0: the ring or X, 1: Y); None if not a ring."""
    topology = base_topology(topology)
    if topology == "Ring":
        return 0
    if topology == "Torus":
        # same row means an X link
        return 0 if coords(a, k)[1] == coords(b, k)[1] else 1
    return None


def is_dateline(topology, k, a, b):
    """Wraparound links: Ring 0 <-> N-1, Torus column 0 <-> k-1 and row 0 <-> k-1.

    Must match the links topologies/Ring.py and Torus.py mark with dateline=True.
    """
    topology = base_topology(topology)
    if topology == "Ring":
        return {a, b} == {0, k * k - 1}
    if topology == "Torus":
        (ax, ay), (bx, by) = coords(a, k), coords(b, k)
        return {ax, bx} == {0, k - 1} if ay == by else {ay, by} == {0, k - 1}
    return False


def channels(topology, k, path, dateline=False):
    """Channels a packet holds along a router path: (a, b) or (a, b, VC class).

    Dateline rule (same as the Garnet patch, OutputUnit::next_vc_class): class 1
    on and after a dateline link while the packet stays in that dimension,
    class 0 otherwise (and again after turning into a new dimension).
    """
    out, cls, dim = [], 0, None  # current VC class and ring dimension
    for a, b in zip(path, path[1:]):
        if not dateline:
            out.append((a, b))
            continue
        d = link_dimension(topology, k, a, b)
        # switch to class 1 on the dateline link; keep the class while staying
        # in the same dimension; reset to class 0 when moving from X to Y
        cls = 1 if is_dateline(topology, k, a, b) else (cls if d == dim else 0)
        dim = d
        out.append((a, b, cls))
    return out


def channel_dependency_graph(topology, pattern, k, dateline=False):
    """{channel: set(next channels)} for the flows of one traffic pattern.

    uniform_random uses every source-destination pair, so its CDG is the
    CDG of the routing function itself. A packet holding one channel requests
    the next channel on its path, so consecutive channels on every possible
    routed path become an edge. Per Dally & Seitz, an acyclic CDG means this
    routing cannot deadlock; a cycle only means deadlock is possible.
    """
    cdg = defaultdict(set)
    for (s, d), w in traffic(pattern, k).items():
        if s == d or w == 0:
            continue
        # every path the routing could pick for this flow adds its dependencies
        for p in garnet_paths(topology, k, s, d):
            ch = channels(topology, k, p, dateline)
            for c in ch:
                cdg[c]  # touch it so channels with no successor are still nodes
            for x, y in zip(ch, ch[1:]):
                cdg[x].add(y)
    return dict(cdg)


def find_cycle(graph):
    """One directed cycle as a list of nodes, or None if the graph is acyclic.

    Iterative depth-first search with three node states (unvisited, on the
    current DFS stack, finished). Reaching a node that is still on the stack
    means we found a back edge, i.e. a cycle.
    """
    state = {}  # 1: on the DFS stack, 2: finished
    for root in graph:
        if root in state:
            continue
        state[root] = 1
        # stack of (node, iterator over its remaining successors)
        stack = [(root, iter(graph[root]))]
        while stack:
            u, it = stack[-1]
            for v in it:
                if state.get(v) == 1:
                    # back edge: the cycle is the stack from v to u
                    nodes = [n for n, _ in stack]
                    return nodes[nodes.index(v):]
                if v not in state:
                    # go deeper into v; u's iterator resumes later
                    state[v] = 1
                    stack.append((v, iter(graph.get(v, ()))))
                    break
            else:
                # all successors of u explored without a cycle
                state[u] = 2
                stack.pop()
    return None


def class_link_loads(topology, pattern, k):
    """Link loads split by dateline VC class: {(a, b, class): flits/cycle}.

    Same as link_loads, but each flow is split evenly over garnet_paths (the
    Torus/Ring ties) and each hop is tagged with the class it would use.
    """
    load = defaultdict(float)
    for (s, d), w in traffic(pattern, k).items():
        if s == d or w == 0:
            continue
        paths = garnet_paths(topology, k, s, d)
        for p in paths:
            # tied paths are equally likely, so each gets 1 / len(paths)
            for ch in channels(topology, k, p, dateline=True):
                load[ch] += w / len(paths)
    return load


def dateline_saturation(topology, pattern, k, vcs):
    """capacity_saturation with dateline VC classes on every ring link.

    Each class has vcs // 2 VCs, so it sustains link_capacity(L, vcs // 2);
    the link as a whole still sustains link_capacity(L, vcs). Injection and
    ejection VCs are not split, so Theta_NI is unchanged.
    """
    per_class = class_link_loads(topology, pattern, k)
    # add the two classes back together to get the load on each physical link
    total = defaultdict(float)
    for (a, b, _), g in per_class.items():
        total[(a, b)] += g
    # each class only has half the VCs, so it hits the credit limit sooner
    limits = [link_capacity(link_latency(topology, k, a, b), vcs // 2) / g
              for (a, b, _), g in per_class.items() if g > 0]
    # and both classes together still share one physical link
    limits += [link_capacity(link_latency(topology, k, a, b), vcs) / g
               for (a, b), g in total.items() if g > 0]
    return min([injection_ceiling(vcs)] + limits)
