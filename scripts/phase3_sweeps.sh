#!/usr/bin/env bash
# Phase 3 simulation sweeps (Documentation/Milestone_2.md, tasks 3.2 and 3.3).
# The dateline runs need gem5 built with patches/gem5-dateline.patch.
# Each sweep writes its own CSV under results/; existing CSVs are never overwritten.
# Run from the repo root: bash scripts/phase3_sweeps.sh
set -u
cd "$(dirname "$0")/.."

RATES=$(python3 -c "print(' '.join(f'{i * 0.025:.3f}' for i in range(1, 41)))")
SWEEP="python3 scripts/sweep.py --warmup-cycles 5000"
# Same stress setup as Phase 1 task 1.4 (phase1_deadlock_vc*.csv).
STRESS="$SWEEP --rates 0.70 0.75 0.80 0.85 0.90 0.95 1.00 --seeds 1 2 3 4 5
        --sim-cycles 200000 --window-cycles 20000"
NON_UNIFORM="transpose bit_complement bit_reverse bit_rotation shuffle tornado neighbor"

# 3.2: does the pattern CDG predict deadlock? No dateline. Uniform is in phase1_deadlock_vc*.csv.
# CDG cyclic: Ring transpose and bit_reverse. Acyclic: the other 12 cells.
for v in 1 2 4; do
    $STRESS --topologies Ring Torus --patterns $NON_UNIFORM --vcs "$v" \
        --out "results/phase3_cdg_stress_vc$v.csv"
done

# 3.3: dateline deadlock test on every pattern whose CDG is cyclic without it.
# 2 VCs = 1 per class (deadlock yes/no only; Theta_NI is 0.4).
for v in 2 4; do
    $STRESS --dateline --topologies Ring Torus \
        --patterns uniform_random transpose bit_reverse --vcs "$v" \
        --out "results/phase3_dateline_stress_vc$v.csv"
done

# 3.3: dateline throughput, all 16 Ring and Torus cells, same method as phase2_vc8.csv.
# 8 VCs: model predicts no change; 4 VCs: model predicts halved class capacity.
for v in 8 4; do
    $SWEEP --dateline --topologies Ring Torus --vcs "$v" --rates $RATES --seeds 1 \
        --out "results/phase3_dateline_vc$v.csv"
done
