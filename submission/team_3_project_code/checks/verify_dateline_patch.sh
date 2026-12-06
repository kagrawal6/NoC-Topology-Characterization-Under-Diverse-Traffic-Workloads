#!/usr/bin/env bash
# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.
#
# Regression check for gem5_patch/gem5-dateline.patch: default runs (no
# --dateline) on the patched gem5 must match the unpatched results. 219 runs
# that were first made on unpatched gem5 are repeated on the patched build
# with the same seeds (160 main-sweep rows, 48 wire-layout rows, 3 stress runs, 8 rows at
# 8 VCs). Then compare with: python3 checks/compare_regression.py
# results/runs/_checks
# Writes to results/runs/_checks so the archived copies in results/checks
# are not overwritten. Needs the patched gem5 binary.
# Run from anywhere: bash checks/verify_dateline_patch.sh
set -eu
cd "$(dirname "$0")/.."
S="python3 simulation/sweep.py --warmup-cycles 5000 --run-dir results/runs/_checks/verify_dl --force"
C=results/runs/_checks
$S --rates 0.1 0.3 0.5 0.8 1.0 --seeds 1 --out $C/verify_main.csv > /dev/null
$S --topologies TorusFolded TorusUnfolded --rates 0.2 0.5 0.9 --seeds 2 --out $C/verify_wire.csv > /dev/null
$S --topologies Torus Ring Mesh_XY --patterns uniform_random --rates 0.95 --seeds 3 --vcs 4 \
    --sim-cycles 200000 --window-cycles 20000 --out $C/verify_stress.csv > /dev/null
$S --topologies Ring Torus --patterns uniform_random tornado --vcs 8 --rates 0.3 0.6 --seeds 1 \
    --out $C/verify_vc8.csv > /dev/null
echo verify runs done
