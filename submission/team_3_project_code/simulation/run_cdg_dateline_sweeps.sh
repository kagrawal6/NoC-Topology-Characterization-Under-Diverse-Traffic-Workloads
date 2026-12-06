#!/usr/bin/env bash
# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.
#
# Deadlock (CDG) and dateline VC sweeps (report Table II rows "CDG stress",
# "Dateline stress", and "Dateline sweep"). 3,170 runs.
# The dateline runs need gem5 built with gem5_patch/gem5-dateline.patch.
# Analyzed by analysis/deadlock_analysis.py.
#
#   cdg_stress        cdg_stress_vc{1,2,4}.csv      does a cyclic CDG predict deadlock? (Table V)
#   dateline_stress   dateline_stress_vc{2,4}.csv   same stress test with dateline VCs
#   dateline_sweep    dateline_sweep_vc{4,8}.csv    saturation with dateline VCs (Fig. 6c)
#
# An existing CSV is never overwritten.
#
# Usage (from anywhere):
#   bash simulation/run_cdg_dateline_sweeps.sh                  # all three experiments
#   bash simulation/run_cdg_dateline_sweeps.sh dateline_sweep   # only one (names above)
#   OUT_DIR=results/rerun bash simulation/run_cdg_dateline_sweeps.sh   # CSVs go to results/rerun
set -u
cd "$(dirname "$0")/.."
OUT=${OUT_DIR:-results}
ONLY=${1:-all}
want() { [ "$ONLY" = all ] || [ "$ONLY" = "$1" ]; }
case "$ONLY" in all|cdg_stress|dateline_stress|dateline_sweep) ;; *) echo "unknown experiment: $ONLY (use: cdg_stress, dateline_stress, dateline_sweep)"; exit 1 ;; esac

RATES=$(python3 -c "print(' '.join(f'{i * 0.025:.3f}' for i in range(1, 41)))")
SWEEP="python3 simulation/sweep.py --warmup-cycles 5000"
# Same stress setup as the deadlock stress test in run_main_sweeps.sh.
STRESS="$SWEEP --rates 0.70 0.75 0.80 0.85 0.90 0.95 1.00 --seeds 1 2 3 4 5
        --sim-cycles 200000 --window-cycles 20000"
NON_UNIFORM="transpose bit_complement bit_reverse bit_rotation shuffle tornado neighbor"

# Does the pattern CDG predict deadlock? No dateline. Uniform is in deadlock_stress_vc*.csv.
# CDG cyclic: Ring transpose and bit_reverse. Acyclic: the other 12 cells.
# 2 topologies x 7 patterns x 7 rates x 5 seeds x 3 VCs = 1,470 runs.
if want cdg_stress; then
    for v in 1 2 4; do
        $STRESS --topologies Ring Torus --patterns $NON_UNIFORM --vcs "$v" \
            --out "$OUT/cdg_stress_vc$v.csv"
    done
fi

# Dateline deadlock test on every pattern whose CDG is cyclic without it.
# 2 VCs = 1 per class (deadlock yes/no only; Theta_NI is 0.4).
# 2 topologies x 3 patterns x 7 rates x 5 seeds x 2 VCs = 420 runs.
if want dateline_stress; then
    for v in 2 4; do
        $STRESS --dateline --topologies Ring Torus \
            --patterns uniform_random transpose bit_reverse --vcs "$v" \
            --out "$OUT/dateline_stress_vc$v.csv"
    done
fi

# Dateline throughput, all 16 Ring and Torus cells, same method as vc_sweep_vc8.csv.
# 8 VCs: model predicts no change; 4 VCs: model predicts halved class capacity.
# 2 topologies x 8 patterns x 40 rates x 2 VCs = 1,280 runs.
if want dateline_sweep; then
    for v in 8 4; do
        $SWEEP --dateline --topologies Ring Torus --vcs "$v" --rates $RATES --seeds 1 \
            --out "$OUT/dateline_sweep_vc$v.csv"
    done
fi
