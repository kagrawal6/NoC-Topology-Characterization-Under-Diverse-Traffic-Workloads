# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""One-seed Mesh check of how link or router latency changes the two ceilings.

This is the check behind the two capacity formulas in report Eq. 5 (end of
the "Endpoint limit" paragraph in Section IV-D, and the "One size and one
router" limitation). We originally ran it as a one-off command; this file
packages the same gem5 command lines, rate grids, and saturation rule so it
can be rerun.

For each latency L in 1, 2, 3 it sweeps two patterns on the 4x4 Mesh,
4 VCs, seed 1, 5k warm-up + 20k measured cycles:
    neighbor        limited by the NI: expect about 4 / (2L + 3)
    bit_complement  limited by the busiest link (load 2): expect about
                    (4 / (2L + 2)) / 2
With --vary link, every link (NI links included) gets --link-latency=L.
With --vary router, every router gets --router-latency=L.

Saturation uses the same rule as prelim_results.summarize (latency > 3x
the lowest-rate latency, or throughput < 95% of offered), and peak
throughput is printed because the rate grid is coarse.

Runs gem5 (120 runs for link, 174 for router; the link check took about
30 s in total on our machine with 15 parallel jobs). Raw outputs go to
--run-dir; with
--reuse, runs whose stats.txt already exists are parsed instead of rerun.

Usage (from the project root, after building gem5):
    python3 checks/latency_checks.py --vary link
    python3 checks/latency_checks.py --vary router
"""

import argparse
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "simulation"))
import sweep  # noqa: E402  (reuse the gem5 paths and the stats parser)

# rate grids in thousandths, exactly as in the original one-off runs
GRIDS = {
    "link": [("neighbor", range(100, 1001, 50)), ("bit_complement", range(100, 601, 25))],
    "router": [("neighbor", range(100, 1001, 25)), ("bit_complement", range(100, 601, 25))],
}
OPTION = {"link": "--link-latency", "router": "--router-latency"}
TAG = {"link": "L", "router": "R"}


def run(base, vary, pat, lat, rate, reuse):
    out = base / f"{pat}_{TAG[vary]}{lat}_{rate:.3f}"
    if not (reuse and (out / "stats.txt").exists()):
        cmd = [str(sweep.GEM5_BIN), "-q", f"--outdir={out}", "--dump-config=", "--json-config=",
               str(sweep.CONFIG), "--network=garnet", "--num-cpus=16", "--num-dirs=16",
               "--topology=Mesh_XY", "--mesh-rows=4", f"--synthetic={pat}",
               f"--injectionrate={rate}", "--inj-vnet=0",
               "--sim-cycles=25000000", "--warmup-ticks=5000000",  # ticks: 25k and 5k cycles
               "--vcs-per-vnet=4", "--sys-clock=1GHz", "--ruby-clock=1GHz",
               f"{OPTION[vary]}={lat}", "--seed=1"]
        subprocess.run(cmd, capture_output=True, cwd=ROOT)
    b = sweep.parse_stats(out / "stats.txt")[0]
    T = sweep.TICKS_PER_CYCLE
    return pat, lat, rate, b["packets_received"] / (16 * b["sim_ticks"] / T), b["avg_latency"] / T


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--vary", choices=["link", "router"], required=True)
    p.add_argument("--run-dir", default=None,
                   help="default: results/runs/_checks/linklat or .../routerlat")
    p.add_argument("--jobs", type=int, default=15)
    p.add_argument("--reuse", action="store_true",
                   help="parse existing stats.txt files instead of rerunning them")
    args = p.parse_args()

    name = "linklat" if args.vary == "link" else "routerlat"
    base = Path(args.run_dir) if args.run_dir else ROOT / "results" / "runs" / "_checks" / name
    base = base if base.is_absolute() else (ROOT / base)
    if not args.reuse and not sweep.GEM5_BIN.exists():
        sys.exit(f"missing {sweep.GEM5_BIN}; build gem5 first")

    jobs = [(pat, L, r / 1000) for L in (1, 2, 3) for pat, rs in GRIDS[args.vary] for r in rs]
    with ThreadPoolExecutor(args.jobs) as ex:
        res = list(ex.map(lambda a: run(base, args.vary, *a, args.reuse), jobs))
    for pat in ("neighbor", "bit_complement"):
        for L in (1, 2, 3):
            rows = sorted((r, t, l) for pp, LL, r, t, l in res if pp == pat and LL == L)
            t0 = rows[0][2]
            sat = next((r for r, t, l in rows if l > 3 * t0 or t < 0.95 * r), None)
            print(f"{pat:15s} {args.vary}_latency={L}  T0={t0:5.2f}  saturation={sat}  "
                  f"peak_thr={max(t for _, t, _ in rows):.3f}")


if __name__ == "__main__":
    main()
