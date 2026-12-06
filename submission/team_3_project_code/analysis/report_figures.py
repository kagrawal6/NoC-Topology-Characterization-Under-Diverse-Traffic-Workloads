# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Figures for the final report (Fig. 1 to Fig. 6).

White background, sized for an IEEE two-column page (3.5 in column, 7.16 in
page width). Reads the CSVs in results/ only; no simulation is run. Needs
results/baselines_summary.csv, wire_summary.csv, and vc_summary.csv, so
run saturation_analysis.py and accuracy_analysis.py first.

Writes figures/report/*.pdf (report figure number in brackets):
    topologies.pdf      [Fig. 1] the four 16-core graphs, links colored by edge betweenness
    transpose.pdf       [Fig. 2] Mesh transpose link loads: XY routing vs. even split
    wire_latency.pdf    [Fig. 3] zero-load latency of the three Torus layouts vs. Mesh
    accuracy.pdf        [Fig. 4] predicted vs. gem5 saturation for three predictors
    endpoint.pdf        [Fig. 5] NI ceiling vs. VCs, Mesh uniform at 16 VCs, sim / bound
    deadlock.pdf        [Fig. 6] Ring CDG with and without dateline classes, Ring uniform curves

Usage:
    python analysis/report_figures.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd

import noc_model as nm
from saturation_analysis import saturation_by_seed
from deadlock_analysis import draw_ring_cdg
from plot_networks import TOPS, metrics
from prelim_results import COLORS, LABELS, MARKERS

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
OUT = ROOT / "figures" / "report"
K = 4
COL, PAGE = 3.5, 7.16  # IEEE column and page width in inches
UNIT = "packets/node/cycle"

# small fonts so the figures match the 10 pt text of the paper
plt.rcParams.update({
    "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 6.5,
    "axes.spines.top": False, "axes.spines.right": False,
    "legend.frameon": False, "pdf.fonttype": 42,
})


# write one figure to figures/report/ as a PDF and free its memory
def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / name, bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print("wrote", OUT / name)


def topologies():
    """Fig. 1: graphs with links colored by plain edge betweenness."""
    fig, axes = plt.subplots(1, 4, figsize=(PAGE, 1.75),
                             gridspec_kw={"width_ratios": [1, 1, 1, 1.9]})
    # bisection widths from noc_model.bisection_cuts (same as Table I)
    bisection = {"Mesh 4x4": 4, "Torus 4x4": 8, "Ring 16": 2, "Binary Tree (16 leaves)": 1}
    titles = {"Mesh 4x4": "Mesh 4x4", "Torus 4x4": "Torus 4x4", "Ring 16": "Ring 16",
              "Binary Tree (16 leaves)": "Binary tree (16 leaves + 15 switches)"}
    for ax, (name, make) in zip(axes, TOPS.items()):
        G, pos, endpoints = make()
        m = metrics(G, endpoints)
        eb = nx.edge_betweenness_centrality(G, normalized=True)
        edges = list(G.edges())
        # betweenness keyed by edge in whichever direction networkx stored it
        ecol = {e: eb[e] if e in eb else eb[e[::-1]] for e in edges}
        kw = dict(ax=ax, edge_cmap=plt.cm.plasma, edge_vmin=0, edge_vmax=0.6)
        # draw the torus wraparound links as arcs so they don't overlap the grid
        if name.startswith("Torus"):
            straight = [e for e in edges if abs(pos[e[0]][0] - pos[e[1]][0])
                        + abs(pos[e[0]][1] - pos[e[1]][1]) == 1]
            wrap = [e for e in edges if e not in straight]
            nx.draw_networkx_edges(G, pos, edgelist=straight, width=1.6,
                                   edge_color=[ecol[e] for e in straight], **kw)
            nx.draw_networkx_edges(G, pos, edgelist=wrap, width=1.0,
                                   edge_color=[ecol[e] for e in wrap],
                                   connectionstyle="arc3,rad=0.35", arrows=True,
                                   arrowstyle="-", **kw)
        else:
            nx.draw_networkx_edges(G, pos, width=1.6, edge_color=[ecol[e] for e in edges], **kw)
        # cores as orange circles, Tree switches as gray squares
        core = [v for v in G if v in endpoints]
        switch = [v for v in G if v not in endpoints]
        nx.draw_networkx_nodes(G, pos, nodelist=core, ax=ax, node_size=45,
                               node_color="#f28c28", edgecolors="black", linewidths=0.5)
        nx.draw_networkx_nodes(G, pos, nodelist=switch, ax=ax, node_size=35,
                               node_color="#9db4c0", edgecolors="black", linewidths=0.5,
                               node_shape="s")
        ax.set_title(f"{titles[name]}\nD={m['diameter']}, $\\bar H$={m['avg_hops']:.2f}\n"
                     f"bisection {bisection[name]}", fontsize=7)
        ax.set_axis_off()
        if name.startswith("Ring"):
            ax.set_aspect("equal")
    sm = plt.cm.ScalarMappable(cmap=plt.cm.plasma, norm=plt.Normalize(0, 0.6))
    cbar = fig.colorbar(sm, ax=axes, fraction=0.012, pad=0.01)
    cbar.set_label("edge betweenness\n(normalized)", fontsize=6.5)
    cbar.ax.tick_params(labelsize=6)
    save(fig, "topologies.pdf")


def transpose():
    """Undirected view of directed loads: each segment shows its busier direction."""
    T = nm.traffic("transpose", K)
    # the same traffic under XY routing vs. the even split betweenness assumes
    routes = [("Garnet XY routing (our model)", nm.garnet_routing("Mesh_XY", K)),
              ("Even split over shortest paths\n(betweenness)",
               nm.all_shortest_paths(*nm.build("Mesh_XY", K)))]
    fig, axes = plt.subplots(1, 2, figsize=(COL, 1.95))
    cmap, vmax = plt.cm.Reds, 3.0
    for ax, (title, route) in zip(axes, routes):
        load = nm.link_loads(T, route)
        peak = max(load.values())
        adj = nm.grid(K)
        # each undirected link once, colored and sized by its busier direction
        for a, b in [(a, b) for a in sorted(adj) for b in adj[a] if a < b]:
            w = max(load.get((a, b), 0.0), load.get((b, a), 0.0))
            (x0, y0), (x1, y1) = nm.coords(a, K), nm.coords(b, K)
            ax.plot([x0, x1], [y0, y1], color=cmap(0.15 + 0.85 * w / vmax) if w else "0.85",
                    lw=0.8 + 2.2 * w / vmax, solid_capstyle="round", zorder=1)
            # write the load next to the busiest links
            if abs(w - peak) < 1e-9:
                ax.text((x0 + x1) / 2 + (0.13 if x0 == x1 else 0),
                        (y0 + y1) / 2 + (0.13 if y0 == y1 else 0),
                        f"{w:.2g}", fontsize=6.5, color="#a50f15", ha="center", va="center",
                        weight="bold", zorder=3)
        for i in range(K * K):
            x, y = nm.coords(i, K)
            diag = x == y  # cores on the diagonal send to themselves under transpose
            ax.plot(x, y, "o", ms=8, color="white" if not diag else "0.85",
                    markeredgecolor="black", markeredgewidth=0.6, zorder=2)
            ax.text(x, y, str(i), fontsize=5.5, ha="center", va="center", zorder=3)
        ax.set_title(f"{title}\nmax load {peak:.2f} $\\Rightarrow$ $\\Theta$ = {1 / peak:.2f}",
                     fontsize=7)
        ax.set_xlim(-0.4, K - 0.6)
        ax.set_ylim(-0.4, K - 0.6)
        ax.set_aspect("equal")
        ax.axis("off")
    save(fig, "transpose.pdf")


def wire_latency():
    """Fig. 3: gem5 zero-load latency per pattern (bars) vs. the routed wire model."""
    w = pd.read_csv(RESULTS / "wire_summary.csv")
    pats = ["uniform_random", "transpose", "bit_complement", "bit_reverse",
            "bit_rotation", "shuffle", "neighbor"]
    short = {"uniform_random": "uniform", "transpose": "transp.", "bit_complement": "bit-comp.",
             "bit_reverse": "bit-rev.", "bit_rotation": "bit-rot.", "shuffle": "shuffle",
             "neighbor": "neighbor"}
    configs = [("Mesh_XY", "Mesh", COLORS["Mesh_XY"]),
               ("Torus", "Torus, 1-cycle links", COLORS["Torus"]),
               ("TorusUnfolded", "Torus, unfolded (wrap 3 cycles)", "#ff7f0e"),
               ("TorusFolded", "Torus, folded (all 2 cycles)", "#8c564b")]
    fig, ax = plt.subplots(figsize=(COL, 1.9))
    width = 0.2
    # bars are gem5, black ticks are the model, grouped by pattern
    for j, (topo, label, color) in enumerate(configs):
        d = w[w.topology == topo].set_index("pattern")
        x = np.arange(len(pats)) + (j - 1.5) * width
        ax.bar(x, d.loc[pats, "t0_sim"], width, color=color, label=label)
        ax.plot(x, d.loc[pats, "t0_routed"], "_", color="black", ms=5, mew=1.2,
                label="model (routed + wire)" if j == 0 else None)
    ax.set_xticks(range(len(pats)), [short[p] for p in pats], rotation=25, ha="right")
    ax.set_ylabel("zero-load latency (cycles)")
    ax.set_ylim(6, 15.5)
    ax.legend(ncol=2, loc="upper left", fontsize=6, handlelength=1.2, columnspacing=0.8)
    save(fig, "wire_latency.pdf")


def accuracy():
    """Fig. 4: predicted vs. gem5 saturation on the 27 evaluated cells."""
    b = pd.read_csv(RESULTS / "baselines_summary.csv")
    b = b[b["eval27"]]
    panels = [("betweenness", "Betweenness (even split)"),
              ("routed", "Routing-aware busiest link"),
              ("ours_cap", "Routing-aware + endpoint cap")]
    fig, axes = plt.subplots(1, 3, figsize=(PAGE, 2.15), sharey=True)
    # Mesh transpose is circled: betweenness misses it because XY routing
    # puts the traffic on fewer links than an even split would
    mt = b[(b.topology == "Mesh_XY") & (b.pattern == "transpose")].iloc[0]
    for ax, (col, title) in zip(axes, panels):
        err = (b[col] - b["sim"]).abs().mean()
        ax.plot([0, 1.05], [0, 1.05], "--", color="0.6", lw=0.8)
        for topo in nm.TOPOLOGIES:
            d = b[b.topology == topo]
            ax.scatter(d[col], d["sim"], s=18, marker=MARKERS[topo], color=COLORS[topo],
                       edgecolor="black", linewidth=0.3, label=LABELS[topo], zorder=3)
        ax.scatter([mt[col]], [mt["sim"]], s=70, facecolor="none", edgecolor="black",
                   lw=0.9, zorder=4)
        ax.annotate("Mesh transpose", xy=(mt[col], mt["sim"]),
                    xytext=(mt[col] + (-0.35 if mt[col] > 0.6 else 0.12), 0.1),
                    fontsize=6.5, arrowprops=dict(arrowstyle="->", lw=0.6))
        ax.set_title(f"{title}\nMAE {err:.3f}")
        ax.set_xlim(0, 1.05)
        ax.set_ylim(0, 1.05)
        ax.set_aspect("equal")
        ax.set_xlabel("predicted saturation")
    axes[0].set_ylabel(f"gem5 saturation\n({UNIT})")
    axes[0].legend(loc="upper left", handletextpad=0.2)
    save(fig, "accuracy.pdf")


def endpoint():
    """Fig. 5: (a) neighbor saturation vs. VCs, (b) Mesh at 16 VCs, (c) gem5 / theta*."""
    fig, axes = plt.subplots(1, 3, figsize=(PAGE, 1.85),
                             gridspec_kw={"width_ratios": [1, 1.25, 1]})

    ax = axes[0]
    frames = [pd.read_csv(RESULTS / "main_sweep.csv").query("pattern == 'neighbor' and seed == 1")]
    frames += [pd.read_csv(RESULTS / f"neighbor_vc{v}.csv") for v in (1, 2, 8, 16)]
    df = pd.concat(frames, ignore_index=True)
    vcs = [1, 2, 4, 8, 16]
    # NI limit line, then measured neighbor saturation per topology
    ax.plot(vcs, [min(1.0, v / 5) for v in vcs], "-", color="0.3", lw=1.0,
            label="min(1, VCs/5)", zorder=1)
    for i, topo in enumerate(nm.TOPOLOGIES):
        sat = [saturation_by_seed(df[(df.topology == topo) & (df.vcs == v)])
               ["simulated_saturation"].iloc[0] for v in vcs]
        # small horizontal offset per topology so overlapping markers stay visible
        ax.plot(np.array(vcs) * (1 + 0.06 * (i - 1.5)), sat, MARKERS[topo], ms=3.5,
                color=COLORS[topo], markeredgecolor="black", markeredgewidth=0.3,
                label=LABELS[topo], zorder=3)
    ax.set_xscale("log", base=2)
    ax.set_xticks(vcs, [str(v) for v in vcs])
    ax.set_xlabel("VCs per virtual network")
    ax.set_ylabel(f"saturation ({UNIT})")
    ax.set_ylim(0, 1.1)
    ax.set_title("(a) Neighbor traffic")
    ax.legend(loc="lower right", handletextpad=0.2)

    ax = axes[1]
    d = pd.read_csv(RESULTS / "vc_sweep_vc16.csv")
    for pat, label, color in [("neighbor", "neighbor", "0.55"),
                              ("uniform_random", "uniform", COLORS["Mesh_XY"])]:
        g = d[(d.topology == "Mesh_XY") & (d.pattern == pat)].sort_values("rate")
        ax.plot(g["rate"], g["throughput"], "-", color=color, lw=1.3, label=f"gem5, {label}")
    # where Mesh uniform levels off, well below the bound of 1.0
    u = d[(d.topology == "Mesh_XY") & (d.pattern == "uniform_random") & (d.rate >= 0.8)]
    plateau = u["throughput"].mean()
    ax.axhline(1.0, ls="--", color="black", lw=0.8)
    ax.text(0.03, 1.02, "routing-aware bound (both patterns): 1.0", fontsize=6.5, va="bottom")
    ax.annotate(f"plateau {plateau:.2f}", xy=(0.9, plateau), xytext=(0.62, 0.5),
                fontsize=6.5, arrowprops=dict(arrowstyle="->", lw=0.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1.15)
    ax.set_xlabel(f"offered load ({UNIT})")
    ax.set_ylabel(f"delivered ({UNIT})")
    ax.set_title("(b) Mesh, 16 VCs (NI cap removed)")
    ax.legend(loc="lower right")

    ax = axes[2]
    s = pd.read_csv(RESULTS / "vc_summary.csv")
    s = s[s.pattern == "uniform_random"]
    topos = ["Mesh_XY", "Torus", "Tree"]
    width = 0.26
    for j, v in enumerate([4, 8, 16]):
        r = s[s.vcs == v].set_index("topology")
        # how close gem5 gets to the routing-aware bound
        ratio = [r.loc[t, "sim"] / r.loc[t, "theta_star"] for t in topos]
        x = np.arange(len(topos)) + (j - 1) * width
        ax.bar(x, ratio, width, color=["#c6dbef", "#6baed6", "#2171b5"][j], label=f"{v} VCs")
    ax.axhline(1.0, ls="--", color="black", lw=0.8)
    ax.set_xticks(range(len(topos)), [LABELS[t] for t in topos])
    ax.set_ylabel("gem5 / routed bound $\\Theta^*$")
    ax.set_ylim(0, 1.3)
    ax.set_title("(c) Uniform traffic")
    ax.legend(loc="upper center", ncol=3, handlelength=1.0, columnspacing=0.8)
    fig.tight_layout(w_pad=1.0)
    save(fig, "endpoint.pdf")


def deadlock():
    """Fig. 6: Ring CDG without and with dateline classes, and Ring uniform
    throughput at 8 VCs with and without the dateline (seed 1)."""
    fig, axes = plt.subplots(1, 3, figsize=(PAGE, 2.25),
                             gridspec_kw={"width_ratios": [1, 1, 1.25]})
    cycle = draw_ring_cdg(axes[0], dateline=False)
    axes[0].set_title(f"(a) Ring CDG, uniform traffic:\ncycle of {len(cycle)} channels (red)")
    draw_ring_cdg(axes[1], dateline=True)
    axes[1].set_title("(b) With dateline VC classes:\nacyclic")
    # draw_ring_cdg's text is sized for figures/cdg.png, so shrink it here
    for ax in axes[:2]:
        for t in ax.texts:
            t.set_fontsize(5)
        leg = ax.get_legend()
        if leg:
            for t in leg.get_texts():
                t.set_fontsize(6)

    ax = axes[2]
    for csv, label, color, ls in [("vc_sweep_vc8.csv", "no dateline", "#d62728", "-"),
                                  ("dateline_sweep_vc8.csv", "dateline (4 VCs per class)",
                                   "#2ca02c", "-")]:
        d = pd.read_csv(RESULTS / csv)
        d = d[(d.topology == "Ring") & (d.pattern == "uniform_random")].sort_values("rate")
        ax.plot(d["rate"], d["throughput"], ls, color=color, lw=1.3, label=label)
    ax.plot([0, 0.4], [0, 0.4], ":", color="0.6", lw=0.8)
    ax.axhline(0.5, ls="--", color="black", lw=0.8)
    ax.text(0.98, 0.51, "routed bound 0.5", fontsize=6.5, ha="right", va="bottom")
    ax.annotate("deadlock: 0 delivered", xy=(0.36, 0.0), xytext=(0.42, 0.08),
                fontsize=6.5, arrowprops=dict(arrowstyle="->", lw=0.6))
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 0.6)
    ax.set_xlabel(f"offered load ({UNIT})")
    ax.set_ylabel(f"delivered ({UNIT})")
    ax.set_title("(c) Ring, uniform, 8 VCs (gem5)")
    ax.legend(loc="center right", bbox_to_anchor=(1.0, 0.55))
    fig.tight_layout(w_pad=0.5)
    save(fig, "deadlock.pdf")


if __name__ == "__main__":
    # Figs. 1 to 6 in order
    topologies()
    transpose()
    wire_latency()
    accuracy()
    endpoint()
    deadlock()
