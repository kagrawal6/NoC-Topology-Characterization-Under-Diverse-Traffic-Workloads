# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Compare rerun sweep CSVs with the ones in results/.

Each rerun row is matched to our row with the same settings (topology,
pattern, rate, seed, vcs, sim_cycles, warmup_cycles, dateline) and every
measured column is compared. Garnet is deterministic for a fixed seed, so a
correct rerun gives exactly the same values. The rerun may be a subset of our
runs (e.g. a few rates); our rows that were not rerun are ignored.

Standard library only. Does not run gem5.

Usage (from the project root):
    python3 checks/compare_csv.py results/rerun/main_sweep.csv   # vs. results/main_sweep.csv
    python3 checks/compare_csv.py results/rerun                  # every CSV in the folder
    python3 checks/compare_csv.py NEW.csv REFERENCE.csv
Exit status is 0 only if every row matched.
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KEY = ["topology", "pattern", "rate", "seed", "vcs", "sim_cycles", "warmup_cycles", "dateline"]
COMPARE = ["status", "avg_latency", "avg_network_latency", "avg_queueing_latency",
           "avg_hops", "packets_injected", "packets_received", "sim_ticks", "throughput",
           "injection_accepted", "deadlock_panic", "windows", "min_window_throughput",
           "last_window_throughput"]


# sweep.py defaults, for older CSVs that lack these columns (prelim_fine.csv
# has no settings columns; the other older CSVs have no dateline column)
MISSING = {"vcs": "4", "sim_cycles": "20000", "warmup_cycles": "0", "dateline": "False"}


def key(row):
    vals = []
    for k in KEY:
        v = row[k] if k in row else MISSING.get(k, "")
        # rates are written as e.g. "0.1" or "0.100"
        vals.append(f"{float(v):.6f}" if k == "rate" else v)
    return tuple(vals)


def compare(new_path, ref_path):
    """Print one summary line (and up to 5 mismatches); return True if all rows match."""
    if not ref_path.exists():
        print(f"{new_path.name}: no reference file {ref_path}")
        return False
    ref = {key(r): r for r in csv.DictReader(open(ref_path))}
    rows = list(csv.DictReader(open(new_path)))
    missing, differ = 0, []
    for r in rows:
        old = ref.get(key(r))
        if old is None:
            missing += 1
            continue
        cols = [c for c in COMPARE if c in r and c in old and r[c] != old[c]]
        if cols:
            differ.append((key(r), cols))
    ok = not missing and not differ
    ref_name = ref_path.relative_to(ROOT) if ref_path.is_relative_to(ROOT) else ref_path
    print(f"{new_path.name}: {len(rows)} rows, {len(rows) - missing - len(differ)} identical, "
          f"{len(differ)} differ, {missing} not in {ref_name}" + ("" if ok else "  <-- CHECK"))
    for k, cols in differ[:5]:
        print(f"    {k[:4]}: {', '.join(cols)}")
    return ok


def main():
    args = [Path(a) if Path(a).is_absolute() else ROOT / a for a in sys.argv[1:]]
    if len(args) == 1 and args[0].is_dir():
        pairs = [(p, ROOT / "results" / p.name) for p in sorted(args[0].glob("*.csv"))]
    elif len(args) == 1:
        pairs = [(args[0], ROOT / "results" / args[0].name)]
    elif len(args) == 2:
        pairs = [(args[0], args[1])]
    else:
        sys.exit(__doc__)
    if not pairs:
        sys.exit(f"no CSVs in {args[0]}")
    results = [compare(n, r) for n, r in pairs]
    print("all rows identical" if all(results) else "SOME ROWS DIFFER (see above)")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
