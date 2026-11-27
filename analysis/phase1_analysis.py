"""Phase 1 analysis: seeds and warm-up, injection ceiling, long runs, deadlock stress.

Reads the CSVs written by scripts/phase1_sweeps.sh and prints one section per
task in Documentation/Milestone_2.md. Saturation uses the same definition as
Milestone 1 (prelim_results.summarize), applied separately to each seed.
A cell that never saturates up to rate 1.0 is recorded as 1.0 (censored).

Writes results/phase1_saturation_summary.csv, which has the columns that
analysis/baseline_comparison.py reads.

Usage:
    python analysis/phase1_analysis.py
"""

from pathlib import Path

import pandas as pd

import noc_model as nm
from prelim_results import summarize

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
K = 4
MAX_RATE = 1.0
VCS = [1, 2, 4, 8, 16]


def saturation_by_seed(df):
    """One summarize() row per (seed, topology, pattern); censored cells -> MAX_RATE."""
    # A run that hit Garnet's deadlock panic aborts before dumping stats.
    df = df.copy()
    df.loc[df["deadlock_panic"], "throughput"] = 0.0
    parts = []
    for seed, g in df.groupby("seed"):
        s = summarize(g)
        s["seed"] = seed
        s["censored"] = s["simulated_saturation"].isna()
        s["simulated_saturation"] = s["simulated_saturation"].fillna(MAX_RATE)
        parts.append(s)
    return pd.concat(parts, ignore_index=True)


def main_sweep():
    print("=== 1.1 + 1.2: saturation over 3 seeds, 5k warm-up, rates to 1.0 ===")
    per_seed = saturation_by_seed(pd.read_csv(RESULTS / "phase1_main.csv"))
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

    m1 = pd.read_csv(RESULTS / "saturation_summary.csv")
    s = s.merge(m1[["topology", "pattern", "simulated_saturation"]]
                .rename(columns={"simulated_saturation": "m1_saturation"}),
                on=["topology", "pattern"])

    long_csv = RESULTS / "phase1_long100k.csv"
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

    spread = s["simulated_saturation_max"] - s["simulated_saturation_min"]
    print(f"\ncells whose saturation differs across seeds: {(spread > 0).sum()} / {len(s)}"
          f" (max spread {spread.max():.3f})")
    changed = s[(s["simulated_saturation"] - s["m1_saturation"]).abs() > 1e-9]
    print(f"cells whose mean saturation differs from Milestone 1: {len(changed)}")
    if len(changed):
        print(changed[["topology", "pattern", "m1_saturation", "simulated_saturation"]]
              .round(3).to_string(index=False))
    censored_m1 = s[(s["predicted_saturation"] >= 0.8) & (s["deadlock_rate"].isna())]
    print(f"cells predicted >= 0.8 (censored by the Milestone 1 sweep end): {len(censored_m1)}")
    if "long100k_saturation" in s.columns:
        seed1 = per_seed[per_seed["seed"] == 1][["topology", "pattern", "simulated_saturation"]]
        both = s.merge(seed1.rename(columns={"simulated_saturation": "seed1"}),
                       on=["topology", "pattern"])
        d = both["long100k_saturation"] - both["seed1"]
        print(f"\n=== 1.3: 100k vs. 20k measured cycles (seed 1) ===\n"
              f"same saturation rate: {(d.abs() < 1e-9).sum()} / {len(s)}, "
              f"within one rate step (0.025): {(d.abs() <= 0.025 + 1e-9).sum()} / {len(s)}, "
              f"max difference {d.abs().max():.3f}")

    out = RESULTS / "phase1_saturation_summary.csv"
    s.to_csv(out, index=False)
    print(f"\nwrote {out}")
    return s


def injection_ceiling():
    print("\n=== 1.1: neighbor-traffic saturation vs. VCs per vnet ===")
    frames = [pd.read_csv(RESULTS / "phase1_main.csv").query("pattern == 'neighbor' and seed == 1")]
    for v in VCS:
        path = RESULTS / f"phase1_vc_neighbor_vc{v}.csv"
        if path.exists():
            frames.append(pd.read_csv(path))
    df = pd.concat(frames, ignore_index=True)
    rows = []
    for (topo, vcs), g in df.groupby(["topology", "vcs"]):
        s = saturation_by_seed(g).iloc[0]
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
    print("\n=== 1.4: deadlock stress (uniform, 200k measured cycles, 20k windows, 5 seeds) ===")
    frames = [pd.read_csv(p) for p in sorted(RESULTS.glob("phase1_deadlock_vc*.csv"))]
    if not frames:
        print("no data")
        return None
    df = pd.concat(frames, ignore_index=True)
    df["collapsed"] = collapsed(df)
    t = (df.groupby(["topology", "vcs", "rate"])
         .agg(runs=("seed", "count"),
              deadlock_panic=("deadlock_panic", "sum"),
              collapsed=("collapsed", "sum"),
              throughput=("throughput", "mean"),
              min_window=("min_window_throughput", "min"))
         .reset_index())
    print(t.round(3).to_string(index=False))
    s = (df.groupby(["topology", "vcs"])
         .agg(runs=("seed", "count"), deadlock_panic=("deadlock_panic", "sum"),
              collapsed=("collapsed", "sum")).reset_index())
    print("\nsummary over rates 0.70 to 1.00:")
    print(s.to_string(index=False))
    return t


def main():
    main_sweep()
    injection_ceiling()
    deadlock_stress()


if __name__ == "__main__":
    main()
