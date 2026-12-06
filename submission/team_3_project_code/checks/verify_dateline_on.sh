#!/usr/bin/env bash
# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.
#
# Sanity check for the --dateline path (patched gem5 only): the link
# parameters reach gem5, and cases that always deadlock without a dateline
# stop deadlocking. The first sweep
# keeps config.ini, so you can check that the Ring/Torus wraparound links
# have dateline=true and vc_class_dim set. The second runs the cases that
# deadlock without a dateline (rate 1.0, 1 VC per class) and should show
# deadlock_panic = False and no collapsed window. 2 + 12 runs.
# Writes to results/runs/_checks (archived copies are in results/checks).
# Run from anywhere: bash checks/verify_dateline_on.sh
set -eu
cd "$(dirname "$0")/.."
S="python3 simulation/sweep.py --warmup-cycles 5000 --run-dir results/runs/_checks/verify_dl --force"
C=results/runs/_checks
$S --dateline --dump-config --topologies Ring Torus --patterns uniform_random --rates 0.1 --seeds 1 \
    --out $C/verify_dl_config.csv > /dev/null
$S --dateline --topologies Ring Torus --patterns uniform_random transpose bit_reverse --vcs 2 \
    --rates 1.0 --seeds 1 2 --sim-cycles 200000 --window-cycles 20000 --out $C/verify_dl_on.csv > /dev/null
echo dateline checks done
