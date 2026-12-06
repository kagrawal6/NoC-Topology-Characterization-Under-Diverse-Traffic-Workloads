# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Check that the dateline patch did not change default (no --dateline) runs.

verify_dateline_patch.sh repeats 219 runs on the patched gem5 with the same
settings and seeds as rows already in our results CSVs (which were made
before the patch). This script matches each repeated row to the original
row by (topology, pattern, rate, seed, vcs, sim_cycles) and reports any
column that differs. Garnet is deterministic for a fixed seed, so we expect
exact equality, not just closeness.

Standard library only. Does not run gem5.

Usage (from the project root):
    python3 checks/compare_regression.py                     # archived copies
    python3 checks/compare_regression.py results/runs/_checks  # fresh re-run
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# repeated-run CSV -> original CSV it must reproduce
PAIRS = {
    "verify_main.csv": "main_sweep.csv",
    "verify_wire.csv": "wire_sweep.csv",
    "verify_stress.csv": "deadlock_stress_vc4.csv",
    "verify_vc8.csv": "vc_sweep_vc8.csv",
}
KEY = ["topology", "pattern", "rate", "seed", "vcs", "sim_cycles"]
COMPARE = ["status", "avg_latency", "avg_network_latency", "avg_queueing_latency",
           "avg_hops", "packets_injected", "packets_received", "sim_ticks",
           "throughput", "deadlock_panic", "windows", "min_window_throughput"]


def key(row):
    # rates were written as e.g. "0.1" in one CSV and "0.100" on the command line
    return tuple(f"{float(row[k]):.6f}" if k == "rate" else row[k] for k in KEY)


def main():
    check_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "checks"
    if not check_dir.is_absolute():
        check_dir = ROOT / check_dir
    total = bad = 0
    for new_name, old_name in PAIRS.items():
        new_path = check_dir / new_name
        if not new_path.exists():
            print(f"{new_name}: missing in {check_dir}")
            bad += 1
            continue
        old = {key(r): r for r in csv.DictReader(open(ROOT / "results" / old_name))}
        n_ok = 0
        rows = list(csv.DictReader(open(new_path)))
        for r in rows:
            o = old.get(key(r))
            if o is None:
                print(f"  {new_name}: no matching row in {old_name} for {key(r)}")
                bad += 1
                continue
            diffs = [c for c in COMPARE if r.get(c) != o.get(c)]
            if diffs:
                bad += 1
                print(f"  {new_name} {key(r)}: " +
                      ", ".join(f"{c} {o.get(c)} -> {r.get(c)}" for c in diffs))
            else:
                n_ok += 1
        total += len(rows)
        print(f"{new_name}: {n_ok} / {len(rows)} rows identical to {old_name}")
    print(f"total: {total} rows compared, {bad} problems")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
