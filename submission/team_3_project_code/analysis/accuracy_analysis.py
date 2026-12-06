# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Model accuracy: baseline comparison, rank correlation, wire lengths, VCs, latency.

Compares the graph predictions (noc_model) with gem5, one printed section
per comparison. Simulated saturation uses saturation_analysis.saturation_by_seed.
Inputs are the CSVs from simulation/run_main_sweeps.sh and
simulation/run_wire_vc_sweeps.sh, plus results/saturation_summary.csv, so run
saturation_analysis.py first.
Does not run gem5.

Report numbers printed here: Table III (MAE and relative error of the five
predictors on 27 cells, and the 25-cell variant), the Spearman correlations
and pair counts in RQ2, the wire-latency MAEs and T0 values in RQ1, the
per-VC MAEs in RQ3, and the M/D/1 latency errors in RQ3.

Writes:
    results/baselines_summary.csv  per-cell predictions vs. simulation
    results/wire_summary.csv       wire-length cells
    results/vc_summary.csv         saturation vs. VCs
    figures/baseline_comparison.png, figures/wire_latency.png,
    figures/vc_sweep.png, figures/latency_vs_load.png

Usage:
    python analysis/accuracy_analysis.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
from scipy.stats import spearmanr

import noc_model as nm
from saturation_analysis import saturation_by_seed
from prelim_results import COLORS, LABELS, MARKERS

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIG = ROOT / "figures"
K = 4
STEP = 0.025  # rate resolution of every sweep

# (CSV column, label, fn(topology, pattern, k) -> saturation in packets/core/cycle)
PREDICTORS = [
    ("pathlen", "Path-length bound", nm.path_length_bound),
    ("bisection", "Bisection bound", nm.bisection_bound),
    ("betweenness", "Betweenness (all shortest paths)", nm.betweenness_saturation),
    ("routed", "Ours: routed busiest link", nm.routed_saturation),
    ("ours_cap", "Ours + injection ceiling", lambda t, p, k: nm.capacity_saturation(t, p, k, 4)),
]

# plot styles for the two extra Torus layouts, on top of the four main topologies
WIRE_LABELS = {**LABELS, "TorusUnfolded": "Torus, unfolded", "TorusFolded": "Torus, folded"}
WIRE_COLORS = {**COLORS, "TorusUnfolded": "#ff7f0e", "TorusFolded": "#8c564b"}
WIRE_MARKERS = {**MARKERS, "TorusUnfolded": "P", "TorusFolded": "X"}


def mae(a, b):
    """Mean absolute error, in the units of the inputs."""
    return float(np.mean(np.abs(np.asarray(a) - np.asarray(b))))


def rel_err(pred, sim):
    """Mean of |pred - sim| / sim, in percent (relative to gem5, not the model)."""
    return float(100 * np.mean(np.abs(np.asarray(pred) - np.asarray(sim)) / np.asarray(sim)))


def cell_saturation(df):
    """Mean over seeds of the saturation rate, per (topology, pattern)."""
    s = saturation_by_seed(df)
    # average the per-seed saturation; a deadlock in any seed is kept (min rate)
    return (s.groupby(["topology", "pattern"])
            .agg(sim=("simulated_saturation", "mean"),
                 deadlock_rate=("deadlock_rate", "min"),
                 censored=("censored", "sum"))
            .reset_index())


# ------------------------------------------- graph-only predictors vs. gem5

def baselines():
    """Score every predictor against gem5 saturation (report Table III, Fig. 4).

    eval27 drops tornado (same traffic as neighbor at 4x4) and any cell that
    deadlocked in the 20k-cycle sweep (only Ring uniform). eval25 also drops
    cells that deadlock at their saturation rate in the 100k-cycle runs
    (Ring transpose and bit-reverse). Writes results/baselines_summary.csv.
    """
    print("=== Graph-only baselines vs. ours (main sweep) ===")
    s = pd.read_csv(RESULTS / "saturation_summary.csv")
    rows = []
    # one row per cell: gem5 saturation, deadlock flags, then every predictor
    for _, r in s.iterrows():
        row = {"topology": r["topology"], "pattern": r["pattern"],
               "sim": r["simulated_saturation"],
               "deadlock_20k": not np.isnan(r["deadlock_rate"]),
               "deadlock_100k_at_sat": (not np.isnan(r["long100k_deadlock_rate"])
                                        and r["long100k_deadlock_rate"]
                                        <= r["simulated_saturation"] + 1e-9)}
        for key, _, fn in PREDICTORS:
            row[key] = fn(r["topology"], r["pattern"], K)
        rows.append(row)
    b = pd.DataFrame(rows)
    # which cells count toward the error averages (see the docstring)
    b["eval27"] = ~b["deadlock_20k"] & (b["pattern"] != "tornado")
    b["eval25"] = b["eval27"] & ~b["deadlock_100k_at_sat"]
    b.to_csv(RESULTS / "baselines_summary.csv", index=False)

    print(f"{'predictor':34s} {'MAE 27':>7s} {'rel 27':>7s} {'MAE 25':>7s} {'rel 25':>7s}")
    for key, name, _ in PREDICTORS:
        e27, e25 = b[b["eval27"]], b[b["eval25"]]
        print(f"{name:34s} {mae(e27[key], e27['sim']):7.3f} {rel_err(e27[key], e27['sim']):6.1f}% "
              f"{mae(e25[key], e25['sim']):7.3f} {rel_err(e25[key], e25['sim']):6.1f}%")

    # one scatter panel per predictor: predicted vs. simulated saturation
    e = b[b["eval27"]]
    fig, axes = plt.subplots(1, len(PREDICTORS), figsize=(22, 4.8), sharey=True)
    for ax, (key, name, _) in zip(axes, PREDICTORS):
        for topo in nm.TOPOLOGIES:
            g = e[e["topology"] == topo]
            ax.scatter(g[key], g["sim"], marker=MARKERS[topo], color=COLORS[topo], s=55,
                       edgecolors="black", lw=0.5, label=LABELS[topo])
        ax.plot([0, 1.05], [0, 1.05], "k--", lw=1)
        ax.set_xlim(0, 1.05)
        ax.set_ylim(0, 1.05)
        ax.set_title(f"{name}\nMAE = {mae(e[key], e['sim']):.3f}", fontsize=11)
        ax.set_xlabel("predicted saturation")
        ax.grid(alpha=0.3)
        # label the two Mesh cells where XY routing makes the difference
        if key in ("betweenness", "routed"):
            for pat in ("transpose", "bit_reverse"):
                r = e[(e["topology"] == "Mesh_XY") & (e["pattern"] == pat)].iloc[0]
                ax.annotate(f"Mesh {pat.replace('_', '-')}", (r[key], r["sim"]),
                            xytext=(r[key] + 0.04, r["sim"] + (0.12 if pat == "transpose" else 0.04)),
                            fontsize=8, arrowprops=dict(arrowstyle="->", lw=0.7))
    axes[0].set_ylabel("simulated saturation (gem5)")
    axes[0].legend(loc="upper left", fontsize=9)
    fig.suptitle("Saturation predicted from the graph vs. gem5/Garnet: 27 cells "
                 "(16 cores, 4 VCs, 3 seeds, 5k warm-up; tornado and the Ring uniform deadlock excluded)",
                 fontsize=12, y=1.02)
    fig.tight_layout()
    fig.savefig(FIG / "baseline_comparison.png", dpi=200, bbox_inches="tight")
    print(f"wrote {FIG / 'baseline_comparison.png'}")
    return b


# ----------------------------------------------- ranking topologies (RQ2)

def topology_metrics(topology):
    """Traffic-independent graph metrics (diameter is between cores only)."""
    adj, endpoints = nm.build(topology, K)
    # networkx copy of the graph so we can use its metric functions
    g = nx.Graph([(u, v) for u in adj for v in adj[u]])
    ep = set(endpoints)  # routers that have a core (all but the Tree's inner ones)
    dist = dict(nx.all_pairs_shortest_path_length(g))
    return {
        "diameter": max(dist[a][b] for a in ep for b in ep),
        "bisection_width": min(cap for _, cap in nm.bisection_cuts(topology, K)),
        "algebraic_connectivity": nx.algebraic_connectivity(g, method="tracemin_lu"),
        "max_edge_betweenness": max(nx.edge_betweenness_centrality(g, normalized=False).values()),
    }


def rank_correlation(b):
    """How well each metric ranks the cells, and the topologies per pattern.

    Spearman correlation over the 27 cells, plus a pairwise check: for every
    pair of topologies under the same pattern that gem5 separates by more
    than half a rate step, does the metric order them the same way, tie
    them, or invert them? b is the frame returned by baselines().
    """
    print("\n=== Rank correlation with simulated saturation, best-topology agreement ===")
    topo_m = {t: topology_metrics(t) for t in nm.TOPOLOGIES}
    b = b.copy()
    # attach the topology-only metrics and avg hops to every cell
    for m in ["diameter", "bisection_width", "algebraic_connectivity", "max_edge_betweenness"]:
        b[m] = b["topology"].map(lambda t: topo_m[t][m])
    b["avg_hops"] = [nm.avg_hops(nm.traffic(p, K), *nm.build(t, K))
                     for t, p in zip(b["topology"], b["pattern"])]
    # sign: +1 if a larger value should mean higher saturation
    metrics = [("avg_hops", -1, "pattern"), ("diameter", -1, "topology"),
               ("bisection_width", 1, "topology"), ("algebraic_connectivity", 1, "topology"),
               ("max_edge_betweenness", -1, "topology"),
               ("pathlen", 1, "pattern"), ("bisection", 1, "pattern"),
               ("betweenness", 1, "pattern"), ("routed", 1, "pattern"), ("ours_cap", 1, "pattern")]
    e = b[b["eval27"]]
    # Best topology per pattern: all 4 topologies compete (deadlock counts as measured).
    patterns = [p for p in nm.PATTERNS if p not in ("tornado", "neighbor")]
    print(f"{'metric':24s} {'needs':8s} {'Spearman (27 cells)':>20s} {'best topology':>14s} "
          f"{'pairs right / tied / inverted':>30s}")
    out = []
    for m, sign, needs in metrics:
        rho = spearmanr(sign * e[m], e["sim"]).correlation
        agree, right, tied, pairs = 0, 0, 0, 0
        for p in patterns:
            g = b[b["pattern"] == p]
            score = sign * g[m]
            # topologies the metric ranks first vs. the ones gem5 ranks first
            picked = set(g["topology"][score >= score.max() - 1e-9])
            best = set(g["topology"][g["sim"] >= g["sim"].max() - STEP / 2])
            agree += picked <= best
            # check every pair of topologies under this pattern
            rows = list(zip(score, g["sim"]))
            for i in range(len(rows)):
                for j in range(i + 1, len(rows)):
                    (mi, si), (mj, sj) = rows[i], rows[j]
                    if abs(si - sj) > STEP / 2:
                        pairs += 1
                        right += (mi - mj) * (si - sj) > 1e-12
                        tied += abs(mi - mj) <= 1e-12
        out.append({"metric": m, "input": needs, "spearman": rho, "best_topology": agree,
                    "pairs_right": right, "pairs_tied": tied, "pairs": pairs})
        print(f"{m:24s} {needs:8s} {rho:20.2f} {agree:>9d} / {len(patterns)} "
              f"{right:>16d} / {tied} / {pairs - right - tied}  (of {pairs})")
    print("(best topology: the metric's top choice, ties included, must be among the "
          "topologies within half a rate step of gem5's best. Pairs: topology pairs within a "
          "pattern that gem5 separates by more than half a step. Neighbor and tornado "
          "excluded: all four topologies tie at the ceiling.)")
    return pd.DataFrame(out)


# ------------------------------------------------- wire-length Torus layouts

def wire():
    """Zero-load latency and saturation of the two wire-length Torus layouts.

    T0 is gem5's latency at the lowest swept rate (0.025), averaged over
    seeds. The NI overhead is fit once on the 32 one-cycle cells and then
    reused unchanged for the 16 wire-layout cells, so those are true
    predictions. Writes results/wire_summary.csv (report RQ1, Fig. 3).
    """
    print("\n=== Wire-length torus layouts ===")
    base = pd.read_csv(RESULTS / "main_sweep.csv")
    variants = pd.read_csv(RESULTS / "wire_sweep.csv")
    df = pd.concat([base, variants], ignore_index=True)
    # measured zero-load latency = latency at the lowest rate, mean over seeds
    low = df[df["rate"] == df["rate"].min()]
    t0 = low.groupby(["topology", "pattern"])["avg_latency"].mean().reset_index(name="t0_sim")
    # T_NI: average gap between measured T0 and the routed path latency
    overhead = float(np.mean([r.t0_sim - nm.routed_latency(r.topology, r.pattern, K, 0)
                              for r in t0[t0["topology"].isin(nm.TOPOLOGIES)].itertuples()]))
    print(f"overhead calibrated on the 32 one-cycle-link cells: {overhead:.2f} cycles "
          "(NI + NI links); not refit for the variants")
    # the three latency predictors, all with the same overhead
    for col, fn in [("t0_hops", nm.hop_latency), ("t0_shortest", nm.shortest_latency),
                    ("t0_routed", nm.routed_latency)]:
        t0[col] = [fn(t, p, K, overhead) for t, p in zip(t0["topology"], t0["pattern"])]

    sat = cell_saturation(df)
    # saturation predicted as if every link were 1 cycle vs. with real wire lengths
    sat["pred_no_wire"] = [nm.capacity_saturation(nm.base_topology(t), p, K, 4)
                           for t, p in zip(sat["topology"], sat["pattern"])]
    sat["pred_wire"] = [nm.capacity_saturation(t, p, K, 4) for t, p in zip(sat["topology"], sat["pattern"])]
    w = t0.merge(sat, on=["topology", "pattern"])

    # the 16-VC runs, where long links should no longer hit the credit limit
    v16_path = RESULTS / "wire_sweep_vc16.csv"
    if v16_path.exists():
        s16 = cell_saturation(pd.read_csv(v16_path)).rename(
            columns={"sim": "sim_vc16", "deadlock_rate": "deadlock_rate_vc16"})
        s16["pred_wire_vc16"] = [nm.capacity_saturation(t, p, K, 16)
                                 for t, p in zip(s16["topology"], s16["pattern"])]
        w = w.merge(s16[["topology", "pattern", "sim_vc16", "pred_wire_vc16"]],
                    on=["topology", "pattern"], how="left")
    w.to_csv(RESULTS / "wire_summary.csv", index=False)

    var = w[w["topology"].isin(nm.WIRE_VARIANTS)]  # only the two new layouts
    print("zero-load latency on the 16 wire-variant cells (cycles):")
    for col, name in [("t0_hops", "hop count only"), ("t0_shortest", "lowest-latency paths"),
                      ("t0_routed", "ours: routed paths + wire latency")]:
        print(f"  {name:36s} MAE = {mae(var[col], var['t0_sim']):.3f}, "
              f"max error = {np.max(np.abs(var[col] - var['t0_sim'])):.3f}")
    uni = w[w["pattern"] == "uniform_random"].set_index("topology")
    print("uniform zero-load latency: " + ", ".join(
        f"{WIRE_LABELS[t]} {uni.loc[t, 't0_sim']:.2f}" for t in
        ["Mesh_XY", "Torus", "TorusUnfolded", "TorusFolded", "Ring", "Tree"]))
    ok = ~var["deadlock_rate"].notna()  # leave deadlocked cells out of the MAE
    print(f"saturation on wire-variant cells without deadlock (n={ok.sum()}): "
          f"wire-unaware model MAE = {mae(var[ok]['pred_no_wire'], var[ok]['sim']):.3f}, "
          f"wire-aware (per-link capacity) MAE = {mae(var[ok]['pred_wire'], var[ok]['sim']):.3f}")
    if "sim_vc16" in var:
        print(f"16-VC check (credit round trip no longer limits links): "
              f"wire-aware model MAE = {mae(var['pred_wire_vc16'], var['sim_vc16']):.3f}")
    cols = ["topology", "pattern", "t0_sim", "t0_hops", "t0_shortest", "t0_routed",
            "sim", "pred_no_wire", "pred_wire", "deadlock_rate"]
    cols += [c for c in ("sim_vc16", "pred_wire_vc16") if c in var]
    print(var[cols].round(3).to_string(index=False))

    # figure: A latency predictions, B latency per layout, C saturation predictions
    fig, axes = plt.subplots(1, 3, figsize=(18, 5.2))
    ax = axes[0]
    for col, name, mk in [("t0_hops", "hop count only", "o"), ("t0_shortest", "lowest-latency paths", "s"),
                          ("t0_routed", "ours: routed + wire", "D")]:
        ax.scatter(var["t0_sim"], var[col], marker=mk, s=45, label=name, edgecolors="black", lw=0.5)
    lim = [var["t0_sim"].min() - 1, var["t0_sim"].max() + 1]
    ax.plot(lim, lim, "k--", lw=1)
    ax.set_xlabel("simulated zero-load latency (cycles)")
    ax.set_ylabel("predicted zero-load latency (cycles)")
    ax.set_title("A. Zero-load latency, wire-length torus layouts")
    ax.legend()
    ax.grid(alpha=0.3)

    ax = axes[1]
    order = ["Torus", "TorusUnfolded", "TorusFolded", "Mesh_XY"]
    pats = [p for p in nm.PATTERNS if p != "tornado"]
    x = np.arange(len(pats))
    for i, t in enumerate(order):
        g = w[w["topology"] == t].set_index("pattern").loc[pats]
        ax.bar(x + (i - 1.5) * 0.2, g["t0_sim"], 0.2, color=WIRE_COLORS[t], label=WIRE_LABELS[t])
    ax.set_xticks(x, [p.replace("_", "\n") for p in pats], fontsize=8)
    ax.set_ylabel("zero-load latency (cycles)")
    ax.set_title("B. Does the torus hop advantage survive wires?")
    ax.legend(fontsize=9)
    ax.grid(alpha=0.3, axis="y")

    ax = axes[2]
    v = var[ok]
    for t in nm.WIRE_VARIANTS:
        g = v[v["topology"] == t]
        ax.scatter(g["pred_no_wire"], g["sim"], marker="o", facecolors="none",
                   edgecolors=WIRE_COLORS[t], s=55, label=f"{WIRE_LABELS[t]}: wire-unaware")
        ax.scatter(g["pred_wire"], g["sim"], marker=WIRE_MARKERS[t], color=WIRE_COLORS[t],
                   s=60, edgecolors="black", lw=0.5, label=f"{WIRE_LABELS[t]}: per-link capacity")
    ax.plot([0, 1], [0, 1], "k--", lw=1)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    ax.set_xlabel("predicted saturation")
    ax.set_ylabel("simulated saturation (gem5)")
    ax.set_title("C. Long links also cut bandwidth (4 VCs)")
    ax.legend(fontsize=8, loc="upper left")
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "wire_latency.png", dpi=200, bbox_inches="tight")
    print(f"wrote {FIG / 'wire_latency.png'}")
    return w


# ------------------------------------------------- saturation vs. VC count

def vc_sweep():
    """Saturation at 1, 2, 4, 8, 16 VCs vs. Eq. 5 and vs. a fixed 0.8 cap.

    All VC counts use seed 1 (4 VCs comes from main_sweep.csv). Cells that
    deadlock in the sweep are left out of the MAE. Writes
    results/vc_summary.csv (report RQ3, Fig. 5b/5c).
    """
    print("\n=== Saturation vs. VCs per vnet ===")
    frames = [pd.read_csv(RESULTS / "main_sweep.csv").query("seed == 1")]
    for v in (1, 2, 8, 16):
        p = RESULTS / f"vc_sweep_vc{v}.csv"
        if p.exists():
            frames.append(pd.read_csv(p))
    df = pd.concat(frames, ignore_index=True)
    parts = []
    # measured saturation per cell, separately for each VC count
    for vcs, g in df.groupby("vcs"):
        s = cell_saturation(g)
        s["vcs"] = vcs
        parts.append(s)
    s = pd.concat(parts, ignore_index=True)
    # three predictions: bound alone, our VC-aware model, and the bound with a fixed 0.8 cap
    s["theta_star"] = [nm.routed_saturation(t, p, K) for t, p in zip(s["topology"], s["pattern"])]
    s["pred"] = [nm.capacity_saturation(t, p, K, v)
                 for t, p, v in zip(s["topology"], s["pattern"], s["vcs"])]
    s["pred_fixed_cap"] = np.minimum(s["theta_star"], 0.8)
    s.to_csv(RESULTS / "vc_summary.csv", index=False)

    ev = s[(s["pattern"] != "tornado") & s["deadlock_rate"].isna()]  # cells used for the MAE
    print(f"{'VCs':>4s} {'cells':>6s} {'MAE ours(VCs)':>14s} {'MAE min(Θ*,0.8)':>16s} {'deadlocked cells':>17s}")
    for v, g in ev.groupby("vcs"):
        dl = s[(s["vcs"] == v) & s["deadlock_rate"].notna()]
        print(f"{v:4d} {len(g):6d} {mae(g['pred'], g['sim']):14.3f} "
              f"{mae(g['pred_fixed_cap'], g['sim']):16.3f} "
              f"{', '.join(f'{r.topology} {r.pattern}' for r in dl.itertuples()) or '-':>17s}")
    pivot = s[s["pattern"] == "uniform_random"].pivot(index="topology", columns="vcs", values="sim")
    print("uniform-random saturation by VCs:")
    print(pivot.round(3).to_string())
    print("ratio simulated / Θ* (contention gap), uniform random:")
    print((pivot.div(s[s["pattern"] == "uniform_random"].groupby("topology")["theta_star"].first(),
                     axis=0)).round(2).to_string())
    # the cells where our model is furthest off
    worst = ev.assign(err=(ev["pred"] - ev["sim"]).abs()).sort_values("err", ascending=False).head(8)
    print("largest errors of ours(VCs):")
    print(worst[["topology", "pattern", "vcs", "theta_star", "pred", "sim"]].round(3).to_string(index=False))

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    for topo, pat, ls in [("Mesh_XY", "uniform_random", "-"), ("Torus", "uniform_random", "-"),
                          ("Mesh_XY", "transpose", "--"), ("Tree", "uniform_random", ":")]:
        g = s[(s["topology"] == topo) & (s["pattern"] == pat)].sort_values("vcs")
        ax.plot(g["vcs"], g["sim"], marker=MARKERS[topo], color=COLORS[topo], ls=ls,
                label=f"{LABELS[topo]} {pat.replace('_', ' ')}: gem5")
        ax.plot(g["vcs"], g["pred"], color=COLORS[topo], ls=ls, alpha=0.35, lw=4)
    ax.set_xscale("log", base=2)
    ax.set_xticks([1, 2, 4, 8, 16], ["1", "2", "4", "8", "16"])
    ax.set_xlabel("VCs per vnet")
    ax.set_ylabel("saturation rate")
    ax.set_title("A. Saturation vs. VCs (thick faint line = model)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    ax = axes[1]
    for v, g in ev.groupby("vcs"):
        ax.scatter(g["pred"], g["sim"], s=35, label=f"{v} VCs", edgecolors="black", lw=0.4)
    ax.plot([0, 1], [0, 1], "k--", lw=1)
    ax.set_xlabel("predicted: min(VCs/5, min over links of capacity/load)")
    ax.set_ylabel("simulated saturation (gem5)")
    ax.set_title("B. Model vs. gem5 at every VC count")
    ax.legend(fontsize=9)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIG / "vc_sweep.png", dpi=200, bbox_inches="tight")
    print(f"wrote {FIG / 'vc_sweep.png'}")
    return s


# ------------------------------------------------- latency below saturation

def queue_latency(topology, pattern, rate, overhead, vcs=4):
    """T0 plus M/D/1 waiting at every link on the routed path and at the NI.

    Each directed link is treated as an independent M/D/1 queue with
    deterministic service time 1 / link_capacity (cycles per packet) and
    utilization rho = rate * gamma * service. Mean M/D/1 wait is
    rho * service / (2 (1 - rho)). Link waits are averaged over packets by
    weighting with gamma; the NI is one more queue with service 1 / Theta_NI.
    Returns inf once any queue reaches rho >= 1. This is a rough check, not
    part of the main model; the report only quotes it for 6 cells.
    """
    T = nm.traffic(pattern, K)
    load = nm.link_loads(T, nm.garnet_routing(topology, K))
    total = sum(T.values()) / (K * K)  # packets per core per unit rate
    wait = 0.0
    for l, g in load.items():
        # cycles per packet on this link, and how busy the link is at this rate
        service = 1 / nm.link_capacity(nm.link_latency(topology, K, *l), vcs)
        rho = rate * g * service
        if rho >= 1:
            return np.inf
        wait += g * rho * service / (2 * (1 - rho))
    # the NI is one more queue that every packet goes through
    service = 1 / nm.injection_ceiling(vcs)
    rho = rate * total * service
    if rho >= 1:
        return np.inf
    wait = wait / sum(T.values()) + rho * service / (2 * (1 - rho))
    return nm.routed_latency(topology, pattern, K, overhead) + wait


def latency_vs_load(overhead):
    """Compare queue_latency() with gem5 latency on 6 cells (seed 1, 4 VCs).

    Errors are reported only up to 0.9x the measured saturation rate, since
    M/D/1 blows up near saturation by construction.
    """
    print("\n=== Latency vs. load, per-link M/D/1 queues (seed 1, 4 VCs) ===")
    df = pd.read_csv(RESULTS / "main_sweep.csv").query("seed == 1")
    sat = pd.read_csv(RESULTS / "saturation_summary.csv").set_index(["topology", "pattern"])
    cases = [("Mesh_XY", "uniform_random"), ("Mesh_XY", "transpose"), ("Torus", "uniform_random"),
             ("Ring", "bit_complement"), ("Tree", "uniform_random"), ("Torus", "shuffle")]
    fig, axes = plt.subplots(2, 3, figsize=(16, 8.5))
    errs = []
    for ax, (t, p) in zip(axes.flat, cases):
        g = df[(df["topology"] == t) & (df["pattern"] == p)].sort_values("rate")
        s = sat.loc[(t, p), "simulated_saturation"]
        g = g[g["rate"] < s]  # only rates below the measured saturation
        pred = np.array([queue_latency(t, p, r, overhead) for r in g["rate"]])
        t0 = np.array([nm.routed_latency(t, p, K, overhead)] * len(g))
        below = g["rate"] <= 0.9 * s
        e = np.abs(pred[below] - g["avg_latency"][below]) / g["avg_latency"][below]
        errs.append((t, p, 100 * e.mean(), 100 * e.max()))
        ax.plot(g["rate"], g["avg_latency"], "ko-", ms=3, label="gem5")
        ax.plot(g["rate"], pred, color="#d62728", lw=2, label="T0 + M/D/1 queues")
        ax.plot(g["rate"], t0, color="0.6", ls="--", label="T0 only")
        ax.set_title(f"{LABELS[t]}, {p.replace('_', ' ')} (saturates at {s:.3f})", fontsize=10)
        ax.set_xlabel("injection rate")
        ax.set_ylabel("latency (cycles)")
        ax.set_ylim(0, max(g["avg_latency"].max(), 1) * 1.2)
        ax.grid(alpha=0.3)
    axes.flat[0].legend(fontsize=9)
    fig.suptitle("Latency below saturation: zero-load latency plus per-link queueing", y=1.0)
    fig.tight_layout()
    fig.savefig(FIG / "latency_vs_load.png", dpi=200, bbox_inches="tight")
    for t, p, mean_e, max_e in errs:
        print(f"  {LABELS[t]:5s} {p:15s} mean |error| {mean_e:5.1f}%, max {max_e:5.1f}% "
              "(rates up to 0.9 x saturation)")
    print(f"wrote {FIG / 'latency_vs_load.png'}")


def main():
    # each step prints one section; the wire and VC steps are skipped if their CSVs are missing
    FIG.mkdir(exist_ok=True)
    b = baselines()
    rank_correlation(b)
    w = wire() if (RESULTS / "wire_sweep.csv").exists() else None
    if all((RESULTS / f"vc_sweep_vc{v}.csv").exists() for v in (8, 16)):
        vc_sweep()
    # same overhead fit as in wire(); 5.0 is only a fallback if the wire CSV is missing
    overhead = float(np.mean([r.t0_sim - nm.routed_latency(r.topology, r.pattern, K, 0)
                              for r in w[w["topology"].isin(nm.TOPOLOGIES)].itertuples()])) \
        if w is not None else 5.0
    latency_vs_load(overhead)


if __name__ == "__main__":
    main()
