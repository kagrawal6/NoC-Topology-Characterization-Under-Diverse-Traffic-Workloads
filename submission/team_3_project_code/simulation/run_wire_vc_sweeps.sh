#!/usr/bin/env bash
# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.
#
# Wire-length and VC-count sweeps (report Table II rows "Wire layouts" and
# "VC sweep"). 6,400 runs. Works with unpatched or patched gem5.
# Analyzed by analysis/accuracy_analysis.py.
#
#   wire       wire_sweep.csv, wire_sweep_vc16.csv   torus layouts with longer links (RQ1, Fig. 3)
#   vc_sweep   vc_sweep_vc{1,2,8,16}.csv             saturation vs. VCs (RQ3, Fig. 5b/5c)
#
# Same method as run_main_sweeps.sh: 5k-cycle warm-up, 20k measured cycles,
# rates 0.025 to 1.0. An existing CSV is never overwritten.
#
# Usage (from anywhere):
#   bash simulation/run_wire_vc_sweeps.sh             # both experiments
#   bash simulation/run_wire_vc_sweeps.sh wire        # only one (names above)
#   OUT_DIR=results/rerun bash simulation/run_wire_vc_sweeps.sh   # CSVs go to results/rerun
set -u
cd "$(dirname "$0")/.."
OUT=${OUT_DIR:-results}
ONLY=${1:-all}
want() { [ "$ONLY" = all ] || [ "$ONLY" = "$1" ]; }
case "$ONLY" in all|wire|vc_sweep) ;; *) echo "unknown experiment: $ONLY (use: wire, vc_sweep)"; exit 1 ;; esac

RATES=$(python3 -c "print(' '.join(f'{i * 0.025:.3f}' for i in range(1, 41)))")
SWEEP="python3 simulation/sweep.py --warmup-cycles 5000 --rates $RATES"

if want wire; then
    # Wire-length torus layouts (TorusUnfolded: 3-cycle wraparound links;
    # TorusFolded: every link 2 cycles), 3 seeds like main_sweep.csv.
    # 2 layouts x 8 patterns x 40 rates x 3 seeds = 1,920 runs.
    $SWEEP --topologies TorusUnfolded TorusFolded --seeds 1 2 3 --out "$OUT/wire_sweep.csv"

    # Check: with 16 VCs the credit round trip no longer limits any link. 640 runs.
    $SWEEP --topologies TorusUnfolded TorusFolded --vcs 16 --seeds 1 --out "$OUT/wire_sweep_vc16.csv"
fi

if want vc_sweep; then
    # All 32 cells at 8 and 16 VCs (the 4-VC runs are main_sweep.csv, seed 1).
    # 32 cells x 40 rates x 2 VC counts = 2,560 runs.
    for v in 8 16; do
        $SWEEP --vcs "$v" --seeds 1 --out "$OUT/vc_sweep_vc$v.csv"
    done

    # 1 and 2 VCs on the deadlock-free topologies (Ring and Torus deadlock there).
    # 2 topologies x 8 patterns x 40 rates x 2 VC counts = 1,280 runs.
    for v in 1 2; do
        $SWEEP --topologies Mesh_XY Tree --vcs "$v" --seeds 1 --out "$OUT/vc_sweep_vc$v.csv"
    done
fi
