#!/usr/bin/env bash
# Phase 1 simulation sweeps (Documentation/Milestone_2.md, tasks 1.1 to 1.4).
# Each sweep writes its own CSV under results/; existing CSVs are never overwritten.
# Run from the repo root: bash scripts/phase1_sweeps.sh
set -u
cd "$(dirname "$0")/.."

RATES=$(python3 -c "print(' '.join(f'{i * 0.025:.3f}' for i in range(1, 41)))")
SWEEP="python3 scripts/sweep.py --warmup-cycles 5000"

# 1.1 + 1.2: all 32 cells, rates 0.025 to 1.0, 3 seeds, 5k-cycle warm-up, 20k measured.
$SWEEP --rates $RATES --seeds 1 2 3 --out results/phase1_main.csv

# 1.1: injection ceiling vs. VC count on neighbor traffic (4 VCs is in phase1_main).
for v in 1 2 8 16; do
    $SWEEP --patterns neighbor --vcs "$v" --rates $RATES --seeds 1 \
        --out "results/phase1_vc_neighbor_vc$v.csv"
done

# 1.4: deadlock stress test. Torus under test, Ring positive control, Mesh negative control.
for v in 4 2 1; do
    $SWEEP --topologies Torus Mesh_XY Ring --patterns uniform_random \
        --rates 0.70 0.75 0.80 0.85 0.90 0.95 1.00 --seeds 1 2 3 4 5 --vcs "$v" \
        --sim-cycles 200000 --window-cycles 20000 \
        --out "results/phase1_deadlock_vc$v.csv"
done

# 1.3: 100k measured cycles, one seed, to check the 20k-cycle saturation calls.
$SWEEP --rates $RATES --seeds 1 --sim-cycles 100000 --out results/phase1_long100k.csv
