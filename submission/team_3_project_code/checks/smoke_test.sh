#!/usr/bin/env bash
# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.
#
# Quick gem5 check (about a minute): reruns a small subset of our runs with
# the same settings and seeds and compares them with the rows in results/.
# Covers all six topologies, a run where Garnet's deadlock detector fires, and
# the dateline option (needs the patched gem5). Expected last line:
# "all rows identical".
#
# CSVs go to results/rerun_smoke/, raw gem5 output to results/runs/smoke/.
# Usage (from anywhere): bash checks/smoke_test.sh
set -eu
cd "$(dirname "$0")/.."
OUT=results/rerun_smoke
S="python3 simulation/sweep.py --warmup-cycles 5000 --run-dir results/runs/smoke --force"
mkdir -p "$OUT"

echo "1/4 main sweep subset: 4 topologies x 2 patterns x 3 rates (24 runs)"
$S --patterns uniform_random transpose --rates 0.1 0.5 0.9 --seeds 1 \
    --out $OUT/main_sweep.csv > $OUT/log.txt
echo "2/4 wire layouts: 2 Torus layouts x 2 rates (4 runs)"
$S --topologies TorusUnfolded TorusFolded --patterns uniform_random --rates 0.2 0.5 --seeds 1 \
    --out $OUT/wire_sweep.csv >> $OUT/log.txt
echo "3/4 deadlock stress: Ring and Torus, uniform 0.9, 200k cycles (2 runs; Ring deadlocks)"
$S --topologies Ring Torus --patterns uniform_random --rates 0.9 --seeds 1 --vcs 4 \
    --sim-cycles 200000 --window-cycles 20000 --out $OUT/deadlock_stress_vc4.csv >> $OUT/log.txt
echo "4/4 dateline VCs (patched gem5): Ring and Torus, uniform 0.3, 8 VCs (2 runs)"
$S --dateline --topologies Ring Torus --patterns uniform_random --vcs 8 --rates 0.3 --seeds 1 \
    --out $OUT/dateline_sweep_vc8.csv >> $OUT/log.txt

echo
python3 checks/compare_csv.py $OUT
