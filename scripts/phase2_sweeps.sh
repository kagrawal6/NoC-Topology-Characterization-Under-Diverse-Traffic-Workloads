#!/usr/bin/env bash
# Phase 2 simulation sweeps (Documentation/Milestone_2.md, tasks 2.3 and 2.4).
# Same method as Phase 1: 5k-cycle warm-up, 20k measured cycles, rates 0.025 to 1.0.
# Each sweep writes its own CSV under results/; existing CSVs are never overwritten.
# Run from the repo root: bash scripts/phase2_sweeps.sh
set -u
cd "$(dirname "$0")/.."

RATES=$(python3 -c "print(' '.join(f'{i * 0.025:.3f}' for i in range(1, 41)))")
SWEEP="python3 scripts/sweep.py --warmup-cycles 5000 --rates $RATES"

# 2.3: wire-length torus layouts (TorusUnfolded: 3-cycle wraparound links;
# TorusFolded: every link 2 cycles), 3 seeds like phase1_main.csv.
$SWEEP --topologies TorusUnfolded TorusFolded --seeds 1 2 3 --out results/phase2_wire.csv

# 2.3 check: with 16 VCs the credit round trip no longer limits any link.
$SWEEP --topologies TorusUnfolded TorusFolded --vcs 16 --seeds 1 --out results/phase2_wire_vc16.csv

# 2.4: all 32 cells at 8 and 16 VCs (the 4-VC runs are phase1_main.csv, seed 1).
for v in 8 16; do
    $SWEEP --vcs "$v" --seeds 1 --out "results/phase2_vc$v.csv"
done

# 2.4: 1 and 2 VCs on the deadlock-free topologies (Ring and Torus deadlock there).
for v in 1 2; do
    $SWEEP --topologies Mesh_XY Tree --vcs "$v" --seeds 1 --out "results/phase2_vc$v.csv"
done
