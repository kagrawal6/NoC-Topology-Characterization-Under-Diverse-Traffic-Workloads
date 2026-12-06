#!/usr/bin/env bash
# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.
#
# Main simulation sweeps (first batch of runs; report Table II rows "Main
# sweep", "Long runs", "Neighbor VCs", and "Deadlock stress"). 6,075 runs.
# Works with unpatched or patched gem5. Analyzed by analysis/saturation_analysis.py.
#
#   main_sweep        main_sweep.csv              all 32 cells, 40 rates, 3 seeds (RQ1, RQ2)
#   neighbor_vc       neighbor_vc{1,2,8,16}.csv   neighbor traffic at other VC counts (Fig. 5a)
#   deadlock_stress   deadlock_stress_vc{1,2,4}.csv  uniform traffic, long runs (Table V)
#   long_runs         long_runs_100k.csv          100k-cycle runs to check the 20k-cycle results
#
# Every run uses 16 cores (4x4), 1-flit packets, 1-cycle routers and links,
# 1 GHz clocks, and a 5,000-cycle warm-up; anything not set here is a sweep.py
# default (see README). An existing CSV is never overwritten.
#
# Usage (from anywhere):
#   bash simulation/run_main_sweeps.sh                  # all four experiments
#   bash simulation/run_main_sweeps.sh long_runs        # only one (names above)
#   OUT_DIR=results/rerun bash simulation/run_main_sweeps.sh   # CSVs go to results/rerun
set -u
cd "$(dirname "$0")/.."
OUT=${OUT_DIR:-results}
ONLY=${1:-all}
want() { [ "$ONLY" = all ] || [ "$ONLY" = "$1" ]; }
case "$ONLY" in all|main_sweep|neighbor_vc|deadlock_stress|long_runs) ;; *) echo "unknown experiment: $ONLY (use: main_sweep, neighbor_vc, deadlock_stress, long_runs)"; exit 1 ;; esac

# 40 injection rates: 0.025, 0.050, ..., 1.000 packets/core/cycle
RATES=$(python3 -c "print(' '.join(f'{i * 0.025:.3f}' for i in range(1, 41)))")
SWEEP="python3 simulation/sweep.py --warmup-cycles 5000"

# Main sweep: all 32 cells, rates 0.025 to 1.0, 3 seeds, 20k measured cycles.
# 4 topologies x 8 patterns x 40 rates x 3 seeds = 3,840 runs.
if want main_sweep; then
    $SWEEP --rates $RATES --seeds 1 2 3 --out "$OUT/main_sweep.csv"
fi

# Injection ceiling vs. VC count on neighbor traffic (4 VCs is in main_sweep).
# 4 topologies x 40 rates x 4 VC counts = 640 runs.
if want neighbor_vc; then
    for v in 1 2 8 16; do
        $SWEEP --patterns neighbor --vcs "$v" --rates $RATES --seeds 1 \
            --out "$OUT/neighbor_vc$v.csv"
    done
fi

# Deadlock stress test. Torus under test, Ring positive control, Mesh negative control.
# 200k measured cycles in ten 20k-cycle windows, so a run that stops delivering
# packets shows up as a near-zero window. 3 x 7 rates x 5 seeds x 3 VCs = 315 runs.
if want deadlock_stress; then
    for v in 4 2 1; do
        $SWEEP --topologies Torus Mesh_XY Ring --patterns uniform_random \
            --rates 0.70 0.75 0.80 0.85 0.90 0.95 1.00 --seeds 1 2 3 4 5 --vcs "$v" \
            --sim-cycles 200000 --window-cycles 20000 \
            --out "$OUT/deadlock_stress_vc$v.csv"
    done
fi

# Long runs: 100k measured cycles, one seed, to check the 20k-cycle saturation calls.
# 32 cells x 40 rates = 1,280 runs; the slowest sweep here.
if want long_runs; then
    $SWEEP --rates $RATES --seeds 1 --sim-cycles 100000 --out "$OUT/long_runs_100k.csv"
fi
