# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Measured saturation from the main sweeps: seeds, long runs, NI ceiling, deadlock.

Analysis of the CSVs written by simulation/run_main_sweeps.sh (main sweep,
long runs, neighbor VC sweep, uniform deadlock stress); prints one section
for each. Saturation uses the same definition as Milestone 1
(prelim_results.summarize), applied separately to each seed. A cell that
never saturates up to rate 1.0 is recorded as 1.0 (censored).

Inputs:  results/main_sweep.csv, long_runs_100k.csv, neighbor_vc*.csv,
         deadlock_stress_vc*.csv, and results/prelim_saturation_summary.csv
         (written by prelim_results.py, only used to compare against
         Milestone 1).
Outputs: results/saturation_summary.csv, which has the columns that
         analysis/baseline_comparison.py reads, plus printed tables.
Does not run gem5. Supports report Section IV-A (seed agreement, 100k vs. 20k
cycles), the gem5 column of Table IV, Fig. 5a, and the uniform rows of Table V.

saturation_by_seed() and collapsed() are reused by accuracy_analysis.py,
deadlock_analysis.py, and report_figures.py, so every number in the report
uses the same rules.

Usage:
    python analysis/saturation_analysis.py
"""

from pathlib import Path

import pandas as pd

import noc_model as nm
from prelim_results import summarize

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
K = 4             # 4x4 grid, 16 cores
MAX_RATE = 1.0    # top of the sweep; never-saturating cells are set to this
VCS = [1, 2, 4, 8, 16]  # VC counts in the neighbor VC sweep


def saturation_by_seed(df):
    """One summarize() row per (seed, topology, pattern); censored cells -> MAX_RATE.

    df is a sweep CSV from simulation/sweep.py. The returned frame has the
    summarize() columns plus `seed` and `censored` (True if the cell never
    became unstable below MAX_RATE, so the true saturation is >= 1.0).
    """
    # A run that hit Garnet's deadlock panic aborts before dumping stats.
    # Treat it as zero delivered throughput so it counts as unstable (and as
    # a deadlock) instead of silently dropping out.
    df = df.copy()
    df.loc[df["deadlock_panic"], "throughput"] = 0.0
    parts = []
    # summarize() expects one run per rate, so apply it to each seed separately
    for seed, g in df.groupby("seed"):
        s = summarize(g)
        s["seed"] = seed
        # NaN saturation = never unstable in the sweep; record it at MAX_RATE
        s["censored"] = s["simulated_saturation"].isna()
        s["simulated_saturation"] = s["simulated_saturation"].fillna(MAX_RATE)
        parts.append(s)
    return pd.concat(parts, ignore_index=True)


def main_sweep():
    """Per-cell saturation over 3 seeds, compared with Milestone 1 and 100k runs.

    Writes results/saturation_summary.csv (one row per cell, with the
    mean, std, min, and max over seeds) and returns it as a DataFrame.
    """
    print("=== Main sweep: saturation over 3 seeds, 5k warm-up, rates to 1.0 ===")
    per_seed = saturation_by_seed(pd.read_csv(RESULTS / "main_sweep.csv"))
    # collapse the 3 seeds of each cell into one row (mean and spread)
    g = per_seed.groupby(["topology", "pattern"])
    s = g.agg(avg_hops=("avg_hops", "mean"),
              zero_load_latency=("zero_load_latency", "mean"),
              predicted_saturation=("predicted_saturation", "first"),
              simulated_saturation=("simulated_saturation", "mean"),
              simulated_saturation_std=("simulated_saturation", "std"),
              simulated_saturation_min=("simulated_saturation", "min"),
              simulated_saturation_max=("simulated_saturation", "max"),
              censored_seeds=("censored", "sum"),
              deadlock_rate=("deadlock_rate", "min")).reset_index()

    # add the Milestone 1 result for the same cell, for comparison
    m1 = pd.read_csv(RESULTS / "prelim_saturation_summary.csv")
    s = s.merge(m1[["topology", "pattern", "simulated_saturation"]]
                .rename(columns={"simulated_saturation": "m1_saturation"}),
                on=["topology", "pattern"])

    # and the 100k-cycle runs, to check that 20k cycles were long enough
    long_csv = RESULTS / "long_runs_100k.csv"
    if long_csv.exists():
        long = saturation_by_seed(pd.read_csv(long_csv))
        s = s.merge(long[["topology", "pattern", "simulated_saturation", "deadlock_rate"]]
                    .rename(columns={"simulated_saturation": "long100k_saturation",
                                     "deadlock_rate": "long100k_deadlock_rate"}),
                    on=["topology", "pattern"])

    cols = [c for c in ["topology", "pattern", "predicted_saturation", "m1_saturation",
                        "simulated_saturation", "simulated_saturation_std",
                        "censored_seeds", "long100k_saturation", "deadlock_rate",
                        "long100k_deadlock_rate"]
            if c in s.columns]
    print(s[cols].round(3).to_string(index=False))

    # cells where the 3 seeds disagree on the saturation rate
    spread = s["simulated_saturation_max"] - s["simulated_saturation_min"]
    print(f"\ncells whose saturation differs across seeds: {(spread > 0).sum()} / {len(s)}"
          f" (max spread {spread.max():.3f})")
    changed = s[(s["simulated_saturation"] - s["m1_saturation"]).abs() > 1e-9]
    print(f"cells whose mean saturation differs from Milestone 1: {len(changed)}")
    if len(changed):
        print(changed[["topology", "pattern", "m1_saturation", "simulated_saturation"]]
              .round(3).to_string(index=False))
    # Milestone 1 stopped at 0.8, so it could not see saturation above that
    censored_m1 = s[(s["predicted_saturation"] >= 0.8) & (s["deadlock_rate"].isna())]
    print(f"cells predicted >= 0.8 (censored by the Milestone 1 sweep end): {len(censored_m1)}")
    if "long100k_saturation" in s.columns:
        # the long runs used seed 1 only, so compare against seed 1
        seed1 = per_seed[per_seed["seed"] == 1][["topology", "pattern", "simulated_saturation"]]
        both = s.merge(seed1.rename(columns={"simulated_saturation": "seed1"}),
                       on=["topology", "pattern"])
        d = both["long100k_saturation"] - both["seed1"]
        print(f"\n=== Long runs: 100k vs. 20k measured cycles (seed 1) ===\n"
              f"same saturation rate: {(d.abs() < 1e-9).sum()} / {len(s)}, "
              f"within one rate step (0.025): {(d.abs() <= 0.025 + 1e-9).sum()} / {len(s)}, "
              f"max difference {d.abs().max():.3f}")

    out = RESULTS / "saturation_summary.csv"
    s.to_csv(out, index=False)
    print(f"\nwrote {out}")
    return s


def injection_ceiling():
    """Neighbor-traffic saturation for 1, 2, 4, 8, 16 VCs on every topology.

    Neighbor traffic puts at most one flow on any channel, so the graph
    predicts 1.0 everywhere; whatever limit shows up here is the NI ceiling.
    """
    print("\n=== Neighbor VC sweep: neighbor-traffic saturation vs. VCs per vnet ===")
    # the 4-VC neighbor runs are already in the main sweep (seed 1)
    frames = [pd.read_csv(RESULTS / "main_sweep.csv").query("pattern == 'neighbor' and seed == 1")]
    for v in VCS:
        path = RESULTS / f"neighbor_vc{v}.csv"
        if path.exists():
            frames.append(pd.read_csv(path))
    df = pd.concat(frames, ignore_index=True)
    rows = []
    for (topo, vcs), g in df.groupby(["topology", "vcs"]):
        s = saturation_by_seed(g).iloc[0]  # one seed, one pattern -> one row
        rows.append({"topology": topo, "vcs": vcs,
                     "saturation": s["simulated_saturation"],
                     "censored": s["censored"],
                     "peak_throughput": g["throughput"].max()})
    t = pd.DataFrame(rows)
    print("saturation rate:")
    print(t.pivot(index="topology", columns="vcs", values="saturation").round(3).to_string())
    print("peak accepted throughput:")
    print(t.pivot(index="topology", columns="vcs", values="peak_throughput").round(3).to_string())
    return t


def collapsed(df):
    """Deadlocked runs: Garnet's panic, or a stats window at or below 10% of the
    run's mean throughput (a live but slow network keeps every window near its
    mean; comparing with the offered rate would flag slow networks)."""
    return df["deadlock_panic"] | (df["min_window_throughput"] <= 0.1 * df["throughput"])


def deadlock_stress():
    """Count deadlocked runs (collapsed()) per topology, VC count, and rate."""
    print("\n=== Deadlock stress (uniform, 200k measured cycles, 20k windows, 5 seeds) ===")
    frames = [pd.read_csv(p) for p in sorted(RESULTS.glob("deadlock_stress_vc*.csv"))]
    if not frames:
        print("no data")
        return None
    df = pd.concat(frames, ignore_index=True)
    df["collapsed"] = collapsed(df)
    # deadlocked runs out of 5 seeds, for every topology, VC count, and rate
    t = (df.groupby(["topology", "vcs", "rate"])
         .agg(runs=("seed", "count"),
              deadlock_panic=("deadlock_panic", "sum"),
              collapsed=("collapsed", "sum"),
              throughput=("throughput", "mean"),
              min_window=("min_window_throughput", "min"))
         .reset_index())
    print(t.round(3).to_string(index=False))
    # same, summed over all rates
    s = (df.groupby(["topology", "vcs"])
         .agg(runs=("seed", "count"), deadlock_panic=("deadlock_panic", "sum"),
              collapsed=("collapsed", "sum")).reset_index())
    print("\nsummary over rates 0.70 to 1.00:")
    print(s.to_string(index=False))
    return t


def main():
    # each function prints one section; main_sweep also writes the summary CSV
    main_sweep()
    injection_ceiling()
    deadlock_stress()


if __name__ == "__main__":
    main()
