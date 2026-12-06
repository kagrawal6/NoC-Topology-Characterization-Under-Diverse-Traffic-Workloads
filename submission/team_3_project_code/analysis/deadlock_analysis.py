# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Deadlock: channel dependency graphs, deadlock stress, dateline VCs.

Inputs are the CSVs from simulation/run_main_sweeps.sh, run_wire_vc_sweeps.sh,
and run_cdg_dateline_sweeps.sh, plus results/saturation_summary.csv (run
saturation_analysis.py first). A run counts as deadlocked under
saturation_analysis.collapsed(). Does not run gem5.

Supports report RQ3 (Section IV-D): Table V (CDG cycle vs. deadlocked runs),
the dateline stress and dateline sweep numbers, and Fig. 6a/6b (Ring CDG
drawn by draw_ring_cdg(), reused by report_figures.py).

Writes:
    results/cdg_summary.csv       CDG cycles vs. observed deadlock
    results/dateline_summary.csv  saturation with dateline VCs vs. model
    figures/cdg.png, figures/dateline.png

Usage:
    python analysis/deadlock_analysis.py
"""

import math
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import noc_model as nm
from saturation_analysis import collapsed, saturation_by_seed
from prelim_results import COLORS, LABELS, MARKERS

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIG = ROOT / "figures"
K = 4
RING_TOPOLOGIES = ["Ring", "Torus"]  # the topologies with wraparound links
# short pattern names for the figure axes
SHORT = {"uniform_random": "uniform", "transpose": "transpose",
         "bit_complement": "bit-comp.", "bit_reverse": "bit-rev.",
         "bit_rotation": "bit-rot.", "shuffle": "shuffle", "tornado": "tornado",
         "neighbor": "neighbor"}


def load(glob):
    """Concatenate every results/ CSV matching glob (None if there are none)."""
    frames = [pd.read_csv(p) for p in sorted(RESULTS.glob(glob))]
    if not frames:
        return None
    df = pd.concat(frames, ignore_index=True)
    # older CSVs were written before the dateline option existed (always off)
    if "dateline" not in df:
        df["dateline"] = False
    return df


def deadlock_counts(df):
    """deadlocked / runs per (topology, pattern, vcs)."""
    df = df.assign(collapsed=collapsed(df))  # True for every deadlocked run
    return (df.groupby(["topology", "pattern", "vcs"])
            .agg(runs=("seed", "count"), deadlocked=("collapsed", "sum"),
                 throughput=("throughput", "mean"))
            .reset_index())


# --------------------------------------- dependency cycles vs. deadlock

def cdg_summary():
    """Build the CDG of every (topology, pattern), look for a cycle, and line
    that up with how many stress runs actually deadlocked (no dateline).

    A cyclic CDG means deadlock is possible, not certain, so the useful test
    is the other direction: no acyclic cell should ever deadlock.
    Writes results/cdg_summary.csv.
    """
    print("=== Channel dependency graph per topology and traffic pattern ===")
    rows = []
    for topo in nm.TOPOLOGIES:
        for pat in nm.PATTERNS:
            # build the CDG of this cell and look for a cycle
            g = nm.channel_dependency_graph(topo, pat, K)
            cycle = nm.find_cycle(g)
            row = {"topology": topo, "pattern": pat, "channels": len(g),
                   "dependencies": sum(len(v) for v in g.values()),
                   "cdg_cyclic": cycle is not None,
                   "cycle_length": len(cycle) if cycle else 0}
            # with dateline classes, the Ring/Torus CDG should become acyclic
            if topo in RING_TOPOLOGIES:
                dl = nm.find_cycle(nm.channel_dependency_graph(topo, pat, K, dateline=True))
                row["cdg_cyclic_dateline"] = dl is not None
            rows.append(row)
    s = pd.DataFrame(rows)

    print("\n=== Observed deadlock, no dateline (200k cycles, rates 0.70 to 1.00, 5 seeds) ===")
    stress = pd.concat([d for d in (load("deadlock_stress_vc*.csv"),
                                    load("cdg_stress_vc*.csv")) if d is not None],
                       ignore_index=True)
    stress = stress[~stress["dateline"]]
    counts = deadlock_counts(stress)
    # one deadlocked/runs column pair per VC count, joined onto the CDG table
    for v in sorted(counts["vcs"].unique()):
        c = counts[counts["vcs"] == v]
        s = s.merge(c[["topology", "pattern", "deadlocked", "runs"]]
                    .rename(columns={"deadlocked": f"deadlocked_vc{v}", "runs": f"runs_vc{v}"}),
                    on=["topology", "pattern"], how="left")
    long = pd.read_csv(RESULTS / "saturation_summary.csv")
    s = s.merge(long[["topology", "pattern", "long100k_deadlock_rate"]],
                on=["topology", "pattern"], how="left")
    # totals over all VC counts
    dl_cols = [c for c in s.columns if c.startswith("deadlocked_vc")]
    run_cols = [c for c in s.columns if c.startswith("runs_vc")]
    s["deadlocked"] = s[dl_cols].sum(axis=1, min_count=1)
    s["runs"] = s[run_cols].sum(axis=1, min_count=1)
    print(s.drop(columns=["channels", "dependencies"]).to_string(index=False))

    # the main test: cyclic cells may deadlock, acyclic cells never should
    tested = s[s["runs"] > 0]
    cyc, acyc = tested[tested["cdg_cyclic"]], tested[~tested["cdg_cyclic"]]
    print(f"\ncells stress-tested: {len(tested)}")
    print(f"  CDG cyclic:  {len(cyc)} cells, {int((cyc['deadlocked'] > 0).sum())} deadlocked; "
          f"{int(cyc['deadlocked'].sum())} / {int(cyc['runs'].sum())} runs")
    print(f"  CDG acyclic: {len(acyc)} cells, {int((acyc['deadlocked'] > 0).sum())} deadlocked; "
          f"{int(acyc['deadlocked'].sum())} / {int(acyc['runs'].sum())} runs")
    for v in sorted(counts["vcs"].unique()):
        c = tested[tested[f"runs_vc{v}"] > 0]
        cc, ca = c[c["cdg_cyclic"]], c[~c["cdg_cyclic"]]
        print(f"  {v} VCs: cyclic {int(cc[f'deadlocked_vc{v}'].sum())} / {int(cc[f'runs_vc{v}'].sum())}, "
              f"acyclic {int(ca[f'deadlocked_vc{v}'].sum())} / {int(ca[f'runs_vc{v}'].sum())}")
    if "cdg_cyclic_dateline" in s:
        print(f"Ring/Torus cells still cyclic with dateline classes: "
              f"{int(s['cdg_cyclic_dateline'].fillna(False).sum())}")

    out = RESULTS / "cdg_summary.csv"
    s.to_csv(out, index=False)
    print(f"wrote {out}")
    return s


# ------------------------------------------------------------ dateline VCs

def dateline_stress():
    """Deadlocked runs with dateline VCs vs. the same cells without them."""
    print("\n=== Dateline deadlock test (same stress setup) ===")
    dl = load("dateline_stress_vc*.csv")
    if dl is None:
        print("no data")
        return None
    base = pd.concat([d for d in (load("deadlock_stress_vc*.csv"),
                                  load("cdg_stress_vc*.csv")) if d is not None],
                     ignore_index=True)
    keys = ["topology", "pattern", "vcs"]
    # same cells side by side: with dateline (dl) and without (base)
    t = deadlock_counts(dl).merge(
        deadlock_counts(base).rename(columns={"runs": "runs_no_dl", "deadlocked": "deadlocked_no_dl",
                                              "throughput": "throughput_no_dl"}),
        on=keys, how="left")
    # Mean accepted throughput at offered 0.70 to 1.00 is not the saturation
    # rate: flows that avoid the bottleneck keep injecting past saturation.
    print(t[["topology", "pattern", "vcs", "deadlocked_no_dl", "runs_no_dl", "deadlocked", "runs",
             "throughput_no_dl", "throughput"]].round(3).to_string(index=False))
    print(f"dateline runs deadlocked: {int(t['deadlocked'].sum())} / {int(t['runs'].sum())}; "
          f"same cells without dateline: {int(t['deadlocked_no_dl'].sum())} / {int(t['runs_no_dl'].sum())}")
    # cells the dateline fixed vs. cells that still deadlock
    residual = t[(t["deadlocked"] > 0) & (t["deadlocked_no_dl"] > 0)]
    fixed = t[(t["deadlocked"] == 0) & (t["deadlocked_no_dl"] > 0)]
    print(f"  fixed (were deadlocking, now 0): {len(fixed)} cells; "
          f"still deadlocking with dateline: {len(residual)} cells")
    if len(residual):
        print(residual[["topology", "pattern", "vcs", "deadlocked", "runs"]].to_string(index=False))
    return t


def cell_saturation(df):
    # single-seed sweeps here, so no averaging over seeds is needed
    s = saturation_by_seed(df)
    return s[["topology", "pattern", "simulated_saturation", "deadlock_rate", "zero_load_latency"]]


def dateline_throughput():
    """Saturation of all 16 Ring/Torus cells with dateline VCs, at 4 and 8 VCs.

    Compares gem5 with nm.dateline_saturation (each class gets half the VCs)
    and with the no-dateline model. Writes results/dateline_summary.csv.
    """
    print("\n=== Saturation with dateline VCs (5k warm-up, 20k cycles, seed 1) ===")
    # the matching runs without dateline, at the same VC count
    baselines = {4: pd.read_csv(RESULTS / "main_sweep.csv").query("seed == 1"),
                 8: pd.read_csv(RESULTS / "vc_sweep_vc8.csv")}
    parts = []
    for v, base in baselines.items():
        path = RESULTS / f"dateline_sweep_vc{v}.csv"
        if not path.exists():
            continue
        dl = cell_saturation(pd.read_csv(path))
        no = cell_saturation(base[base["topology"].isin(RING_TOPOLOGIES)])
        t = dl.merge(no, on=["topology", "pattern"], suffixes=("", "_no_dl"))
        t["vcs"] = v
        # model with dateline classes vs. the same model without them
        t["predicted"] = [nm.dateline_saturation(r.topology, r.pattern, K, v) for r in t.itertuples()]
        t["predicted_no_dl"] = [nm.capacity_saturation(r.topology, r.pattern, K, v)
                                for r in t.itertuples()]
        parts.append(t)
    if not parts:
        print("no data")
        return None
    t = pd.concat(parts, ignore_index=True)
    cols = ["vcs", "topology", "pattern", "predicted_no_dl", "simulated_saturation_no_dl",
            "deadlock_rate_no_dl", "predicted", "simulated_saturation", "deadlock_rate",
            "zero_load_latency_no_dl", "zero_load_latency"]
    print(t[cols].round(3).to_string(index=False))

    for v, g in t.groupby("vcs"):
        err = (g["simulated_saturation"] - g["predicted"]).abs()
        err_no = (g["simulated_saturation"] - g["predicted_no_dl"]).abs()
        # cells where splitting the VCs actually lowers the prediction
        changed = g[(g["predicted"] - g["predicted_no_dl"]).abs() > 1e-9]
        print(f"\n{v} VCs, dateline: MAE {err.mean():.3f} with VC classes in the model, "
              f"{err_no.mean():.3f} without ({len(g)} cells); "
              f"{len(changed)} cells where the classes change the prediction")
        if len(changed):
            ch_err = (changed["simulated_saturation"] - changed["predicted"]).abs()
            ch_err_no = (changed["simulated_saturation"] - changed["predicted_no_dl"]).abs()
            print(f"  on those cells: MAE {ch_err.mean():.3f} with classes, {ch_err_no.mean():.3f} without")
        print(f"  dateline cells that deadlocked: {int(g['deadlock_rate'].notna().sum())}; "
              f"without dateline: {int(g['deadlock_rate_no_dl'].notna().sum())}")
        # the dateline should not change latency at low load
        dt0 = (g["zero_load_latency"] - g["zero_load_latency_no_dl"]).abs().max()
        print(f"  max change in zero-load latency: {dt0:.3f} cycles")

    out = RESULTS / "dateline_summary.csv"
    t.to_csv(out, index=False)
    print(f"wrote {out}")
    return t


# -------------------------------------------------------------------- figures

def ring_position(a, b, n, radius):
    """Midpoint angle of link a -> b on a ring of n routers drawn as a circle."""
    # halfway between the two routers, measured clockwise from the top
    mid = a + 0.5 if (b - a) % n == 1 else b + 0.5
    theta = math.pi / 2 - 2 * math.pi * mid / n
    return radius * math.cos(theta), radius * math.sin(theta)


def draw_ring_cdg(ax, dateline):
    """Clockwise channels of the 16-router ring under uniform traffic.

    Each square is a channel (a directed link, or link + VC class with the
    dateline) and each arrow a dependency between channels. The cycle found
    by nm.find_cycle is drawn in red. Returns that cycle (None if acyclic).
    """
    n = K * K
    g = nm.channel_dependency_graph("Ring", "uniform_random", K, dateline=dateline)
    # keep only clockwise channels (a -> a + 1) so the drawing stays readable
    cw = {c: deps for c, deps in g.items() if (c[1] - c[0]) % n == 1}

    # class 0 channels on the inner circle, class 1 on the outer one
    def pos(c):
        r = 1.0 if not dateline or c[2] == 0 else 1.35
        return ring_position(c[0], c[1], n, r)

    # the routers, drawn as numbered circles inside the channels
    for i in range(n):
        t = math.pi / 2 - 2 * math.pi * i / n
        ax.plot(0.62 * math.cos(t), 0.62 * math.sin(t), "o", color="0.8", ms=12, zorder=1)
        ax.text(0.62 * math.cos(t), 0.62 * math.sin(t), str(i), ha="center", va="center",
                fontsize=8, zorder=2)
    cycle = nm.find_cycle(cw)
    # consecutive pairs of the cycle (wrapping around) are the red arrows
    on_cycle = set(zip(cycle, cycle[1:] + cycle[:1])) if cycle else set()
    for c, deps in cw.items():
        for d in deps:
            if d not in cw:
                continue
            hot = (c, d) in on_cycle
            ax.annotate("", xy=pos(d), xytext=pos(c),
                        arrowprops=dict(arrowstyle="-|>", lw=2 if hot else 0.6,
                                        color="#d62728" if hot else "0.6",
                                        shrinkA=4, shrinkB=4,
                                        connectionstyle="arc3,rad=0.15"))
    for c in cw:
        x, y = pos(c)
        cls1 = dateline and c[2] == 1
        ax.plot(x, y, "s", ms=7, color="#1f77b4" if not cls1 else "#2ca02c", zorder=3)
    if dateline:
        x, y = ring_position(n - 1, 0, n, 1.55)
        ax.plot([0.75 * x / 1.55, x], [0.75 * y / 1.55, y], "k--", lw=1)
        ax.text(x, y + 0.06, "dateline", ha="center", fontsize=9)
    ax.plot([], [], "s", color="#1f77b4", label="class 0 channel" if dateline else "channel")
    if dateline:
        ax.plot([], [], "s", color="#2ca02c", label="class 1 channel")
    ax.legend(loc="lower center", fontsize=9, frameon=False, ncol=2,
              bbox_to_anchor=(0.5, -0.04))
    ax.set_aspect("equal")
    ax.set_xlim(-1.5, 1.5)
    ax.set_ylim(-1.55, 1.7)
    ax.axis("off")
    return cycle


def plot_cdg(s):
    """figures/cdg.png: Ring CDG with/without dateline and the CDG/deadlock grid."""
    FIG.mkdir(exist_ok=True)
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.4),
                             gridspec_kw={"width_ratios": [1, 1, 1.5]})
    cycle = draw_ring_cdg(axes[0], dateline=False)
    axes[0].set_title(f"(A) Ring, uniform: CDG has a cycle\n"
                      f"({len(cycle)} clockwise channels, red)", fontsize=11)
    draw_ring_cdg(axes[1], dateline=True)
    axes[1].set_title("(B) Ring + dateline VC classes: acyclic\n"
                      "(class 0 never wraps; class 1 never reaches the dateline again)",
                      fontsize=11)

    # panel C: one colored square per cell, with deadlocked/runs written on it
    ax = axes[2]
    topos, pats = nm.TOPOLOGIES, nm.PATTERNS
    grid = np.zeros((len(topos), len(pats)))
    for i, t in enumerate(topos):
        for j, p in enumerate(pats):
            r = s[(s["topology"] == t) & (s["pattern"] == p)].iloc[0]
            grid[i, j] = 1 if r["cdg_cyclic"] else 0
            runs = r["runs"]
            label = "-" if pd.isna(runs) else f"{int(r['deadlocked'])}/{int(runs)}"
            ax.text(j, i, label, ha="center", va="center", fontsize=8.5,
                    color="white" if r["cdg_cyclic"] else "black")
    ax.imshow(grid, cmap=plt.matplotlib.colors.ListedColormap(["#c7e9c0", "#d62728"]),
              aspect="auto", vmin=0, vmax=1)
    ax.set_xticks(range(len(pats)), [SHORT[p] for p in pats], rotation=35, ha="right")
    ax.set_yticks(range(len(topos)), [LABELS[t] for t in topos])
    ax.set_title("(C) CDG cyclic (red) vs. acyclic (green);\n"
                 "text: deadlocked / stress runs at 1, 2, 4 VCs, no dateline", fontsize=11)
    fig.tight_layout()
    out = FIG / "cdg.png"
    fig.savefig(out, dpi=200)
    plt.close(fig)
    print(f"wrote {out}")


def plot_dateline(t):
    """figures/dateline.png: Ring uniform throughput curves and model vs. gem5."""
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    ax = axes[0]
    # (CSV, VCs, dateline on, label, color, line style)
    curves = [("main_sweep.csv", 4, False, "No dateline, 4 VCs", "#d62728", ":"),
              ("dateline_sweep_vc4.csv", 4, True, "Dateline, 4 VCs (2 per class)", "#2ca02c", ":"),
              ("vc_sweep_vc8.csv", 8, False, "No dateline, 8 VCs", "#d62728", "-"),
              ("dateline_sweep_vc8.csv", 8, True, "Dateline, 8 VCs (4 per class)", "#2ca02c", "-")]
    for csv, v, dl, label, color, ls in curves:
        path = RESULTS / csv
        if not path.exists():
            continue
        g = pd.read_csv(path)
        g = g[(g["topology"] == "Ring") & (g["pattern"] == "uniform_random")]
        if "seed" in g and g["seed"].notna().any():
            g = g[g["seed"] == 1]
        g = g.sort_values("rate")
        g.loc[g["deadlock_panic"], "throughput"] = 0.0  # panicked runs delivered nothing
        ax.plot(g["rate"], g["throughput"], ls=ls, color=color, lw=2, label=label)
    ax.plot([0, 1], [0, 1], color="0.8", lw=1)
    ax.axhline(nm.routed_saturation("Ring", "uniform_random", K), color="0.4", lw=1, ls="--")
    ax.text(0.02, 0.51, "bandwidth bound 0.5", fontsize=8, color="0.3")
    ax.set_xlabel("offered rate (flits/core/cycle)")
    ax.set_ylabel("accepted throughput (flits/core/cycle)")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 0.6)
    ax.set_title("(A) Ring, uniform: the dateline removes the collapse", fontsize=11)
    ax.legend(fontsize=8, loc="upper right")

    # panel B: filled markers are 8 VCs, hollow ones 4 VCs
    ax = axes[1]
    for (topo, v), g in t.groupby(["topology", "vcs"]):
        ax.scatter(g["predicted"], g["simulated_saturation"], marker=MARKERS[topo],
                   s=60 if v == 8 else 45, facecolor=COLORS[topo] if v == 8 else "none",
                   edgecolor=COLORS[topo], lw=1.5, label=f"{LABELS[topo]}, {v} VCs")
    ax.plot([0, 1], [0, 1], color="0.5", lw=1, ls="--")
    ax.set_xlabel("predicted saturation, dateline model (per-class capacity)")
    ax.set_ylabel("simulated saturation, dateline")
    ax.set_xlim(0, 1.05)
    ax.set_ylim(0, 1.05)
    ax.set_title("(B) Dateline cells: model vs. gem5", fontsize=11)
    ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout()
    out = FIG / "dateline.png"
    fig.savefig(out, dpi=200)
    plt.close(fig)
    print(f"wrote {out}")


def main():
    # CDG table and figure, then the two dateline experiments
    s = cdg_summary()
    plot_cdg(s)
    dateline_stress()
    t = dateline_throughput()
    if t is not None:
        plot_dateline(t)


if __name__ == "__main__":
    main()
