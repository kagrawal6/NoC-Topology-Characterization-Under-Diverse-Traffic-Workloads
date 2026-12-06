# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.

"""Run Garnet synthetic-traffic sweeps and collect results into a CSV.

This is the only script that launches gem5. Every simulation in the report
went through it (called from the simulation/run_*_sweeps.sh scripts).

Each run is one (topology, traffic pattern, injection rate, seed) point. Our
custom topologies in topologies/ are symlinked into gem5/configs/topologies
first. Runs use simulation/garnet_synth.py, which matches gem5's
garnet_synth_traffic.py exactly unless --seeds, --warmup-cycles,
--window-cycles, or --dateline are given.

Inputs:  the gem5 binary at gem5/build/NULL/gem5.opt (Garnet_standalone build)
Outputs: one gem5 output directory per run under --run-dir (stats.txt, plus
         stderr.txt if the run failed), and one CSV row per run in --out.
         Latencies in the CSV are in cycles; throughput and
         injection_accepted are in packets/core/cycle.

Runs go in parallel (--jobs threads, each waiting on one gem5 process). A run
that crashes, times out, or hits Garnet's deadlock panic is still written to
the CSV with status "fail"; we keep these rows on purpose, because the
analysis treats a deadlock panic as a measurement (throughput 0), not as
missing data.

Usage:
    python simulation/sweep.py --num-cpus 16 --out results/prelim_fine.csv
    python simulation/sweep.py --rates $(seq 0.025 0.025 1.0) --seeds 1 2 3 \
        --warmup-cycles 5000 --out results/final_16core.csv
"""

import argparse
import csv
import itertools
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

# All paths are relative to the project root, and gem5 must be checked out
# (and built) in <root>/gem5.
ROOT = Path(__file__).resolve().parent.parent
GEM5 = ROOT / "gem5"
GEM5_BIN = GEM5 / "build" / "NULL" / "gem5.opt"
CONFIG = ROOT / "simulation" / "garnet_synth.py"
RUN_DIR = ROOT / "results" / "runs"

TOPOLOGIES = ["Mesh_XY", "Torus", "Ring", "Tree"]
# topologies that read --mesh-rows; the others get --mesh-rows=0
GRID_TOPOLOGIES = {"Mesh_XY", "Torus", "TorusUnfolded", "TorusFolded"}
# topologies whose files know what to do with --dateline
DATELINE_TOPOLOGIES = {"Ring", "Torus", "TorusUnfolded", "TorusFolded"}
TICKS_PER_CYCLE = 1000  # 1 ps ticks, 1 GHz clocks
PATTERNS = [
    "uniform_random",
    "transpose",
    "bit_complement",
    "bit_reverse",
    "bit_rotation",
    "shuffle",
    "tornado",
    "neighbor",
]
# packets/core/cycle; the final experiments pass their own 40-rate grid
RATES = [0.02, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.7, 0.8]

# Milestone 1 settings; runs with these keep their original directory names.
DEFAULT_VCS = 4
DEFAULT_SIM_CYCLES = 20_000

# CSV column -> gem5 stat name in stats.txt. gem5 reports latencies in ticks.
STATS = {
    "avg_latency": "system.ruby.network.average_packet_latency",
    "avg_network_latency": "system.ruby.network.average_packet_network_latency",
    "avg_queueing_latency": "system.ruby.network.average_packet_queueing_latency",
    "avg_hops": "system.ruby.network.average_hops",
    "packets_injected": "system.ruby.network.packets_injected::total",
    "packets_received": "system.ruby.network.packets_received::total",
    "sim_ticks": "simTicks",
}
# Per-packet averages, combined across stats blocks weighted by packets received.
AVERAGES = ["avg_latency", "avg_network_latency", "avg_queueing_latency", "avg_hops"]
# gem5 omits a vector total that is zero (e.g. a deadlocked window).
COUNTS = ["packets_injected", "packets_received"]
BLOCK_START = "---------- Begin Simulation Statistics ----------"


def link_topologies():
    # gem5 only finds topologies inside gem5/configs/topologies. An existing
    # file or link with the same name is left alone.
    for f in (ROOT / "topologies").glob("*.py"):
        dst = GEM5 / "configs" / "topologies" / f.name
        if not dst.exists():
            dst.symlink_to(f)


def parse_block(text):
    """Pull the STATS values out of one stats.txt block (None if missing/nan)."""
    out = {}
    for key, stat in STATS.items():
        # stats.txt lines look like "<stat name>   <value>   # description"
        m = re.search(rf"^{re.escape(stat)}\s+(\S+)", text, re.MULTILINE)
        out[key] = float(m.group(1)) if m and m.group(1) != "nan" else None
    for key in COUNTS:
        if out[key] is None and out["sim_ticks"]:
            out[key] = 0.0
    return out


def parse_stats(path):
    """One dict per stats dump (warm-up and windows produce several)."""
    text = path.read_text() if path.exists() else ""
    # gem5 appends one block per stats dump; [1:] skips the text before the first
    blocks = [parse_block(b) for b in text.split(BLOCK_START)[1:]]
    return [b for b in blocks if b["sim_ticks"]]


def combine(blocks):
    """Merge stats blocks into totals and packet-weighted averages.

    With --window-cycles each window is its own block; this gives the
    whole measured period as if it had been one block.
    """
    if len(blocks) == 1:
        return dict(blocks[0])
    # counts and time just add up over the blocks
    out = {"sim_ticks": sum(b["sim_ticks"] for b in blocks)}
    for key in COUNTS:
        out[key] = sum(b[key] for b in blocks)
    received = out["packets_received"]
    for key in AVERAGES:
        weighted = [(b[key], b["packets_received"]) for b in blocks
                    if b[key] is not None and b["packets_received"]]
        out[key] = sum(v * n for v, n in weighted) / received if received else None
    return out


def run_tag(topology, pattern, rate, seed, args):
    """Run directory name. Only non-default settings are appended, so the
    Milestone 1 runs keep their original names (e.g. Mesh_XY_shuffle_0.300_n16)."""
    tag = f"{topology}_{pattern}_{rate:.3f}_n{args.num_cpus}"
    if args.vcs != DEFAULT_VCS:
        tag += f"_vc{args.vcs}"
    if args.sim_cycles != DEFAULT_SIM_CYCLES:
        tag += f"_c{args.sim_cycles}"
    if args.warmup_cycles:
        tag += f"_w{args.warmup_cycles}"
    if args.window_cycles:
        tag += f"_win{args.window_cycles}"
    if args.dateline:
        tag += "_dl"
    if seed is not None:
        tag += f"_s{seed}"
    return tag


def run_one(topology, pattern, rate, seed, args):
    """Run one gem5 simulation and return its CSV row (never raises on failure)."""
    outdir = ROOT / args.run_dir / run_tag(topology, pattern, rate, seed, args)
    total_cycles = args.warmup_cycles + args.sim_cycles
    # build the gem5 command line: gem5 options first, then the config script's
    cmd = [str(GEM5_BIN), "-q", f"--outdir={outdir}"]
    if not args.dump_config:
        cmd += ["--dump-config=", "--json-config="]  # skip the ~2 MB config files
    cmd += [
        str(CONFIG),
        "--network=garnet",
        f"--num-cpus={args.num_cpus}",
        f"--num-dirs={args.num_cpus}",
        f"--topology={topology}",
        f"--mesh-rows={args.mesh_rows if topology in GRID_TOPOLOGIES else 0}",
        f"--synthetic={pattern}",
        f"--injectionrate={rate}",
        "--inj-vnet=0",  # vnet 0 only: every packet is 1 flit
        # The tester stops when curTick() >= sim_cycles, so pass ticks.
        f"--sim-cycles={total_cycles * TICKS_PER_CYCLE}",
        f"--vcs-per-vnet={args.vcs}",
        # Run tester and network on the same clock so that injection rate
        # and latency are both in network cycles.
        "--sys-clock=1GHz",
        "--ruby-clock=1GHz",
    ]
    if seed is not None:
        cmd.append(f"--seed={seed}")
    if args.warmup_cycles:
        cmd.append(f"--warmup-ticks={args.warmup_cycles * TICKS_PER_CYCLE}")
    if args.window_cycles:
        cmd.append(f"--window-ticks={args.window_cycles * TICKS_PER_CYCLE}")
    if args.dateline:
        cmd.append("--dateline")

    # run gem5 and wait for it (each worker thread handles one run at a time)
    row = {"topology": topology, "pattern": pattern, "rate": rate}
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT,
                              timeout=args.timeout)
        returncode, stderr = proc.returncode, proc.stderr
    except subprocess.TimeoutExpired:
        returncode, stderr = -1, "timeout"
    # A deadlock panic still leaves the stats dumped before it (e.g. earlier
    # windows), so failed runs can have partial numbers.
    blocks = parse_stats(outdir / "stats.txt")
    row.update(combine(blocks) if blocks else {k: None for k in STATS})
    row["status"] = "ok" if returncode == 0 and blocks else "fail"
    if row["status"] != "ok":
        outdir.mkdir(parents=True, exist_ok=True)
        (outdir / "stderr.txt").write_text(stderr[-4000:])
    # gem5 reports latencies in ticks; convert to cycles
    for key in ("avg_latency", "avg_network_latency", "avg_queueing_latency"):
        if row[key] is not None:
            row[key] /= TICKS_PER_CYCLE

    # accepted throughput: packets delivered per core per network cycle
    def per_core_cycle(count, ticks):
        return count / (args.num_cpus * ticks / TICKS_PER_CYCLE)

    measured = blocks and row["sim_ticks"]  # False if gem5 never dumped stats
    row["throughput"] = (per_core_cycle(row["packets_received"], row["sim_ticks"])
                         if measured else None)

    row.update({
        "vcs": args.vcs,
        "sim_cycles": args.sim_cycles,
        "warmup_cycles": args.warmup_cycles,
        "seed": seed,
        "dateline": args.dateline,
        "injection_accepted": (per_core_cycle(row["packets_injected"], row["sim_ticks"])
                               if measured else None),
        # Garnet panics when an NI finds no free VC for garnet_deadlock_threshold
        # consecutive tries (50,000 by default).
        "deadlock_panic": "Possible network deadlock" in stderr,
        "windows": len(blocks),
        "min_window_throughput": None,
        "last_window_throughput": None,
    })
    # with windows, keep the worst and the last window's throughput (a
    # deadlocked network drops to ~0 in some window)
    if args.window_cycles and blocks:
        window_thr = [per_core_cycle(b["packets_received"], b["sim_ticks"]) for b in blocks]
        row["min_window_throughput"] = min(window_thr)
        row["last_window_throughput"] = window_thr[-1]
    return row


def main():
    # Every option is documented in README.md (Parameters).
    p = argparse.ArgumentParser()
    p.add_argument("--num-cpus", type=int, default=16)
    p.add_argument("--mesh-rows", type=int, default=4)
    p.add_argument("--sim-cycles", type=int, default=DEFAULT_SIM_CYCLES,
                   help="measured cycles (after warm-up)")
    p.add_argument("--warmup-cycles", type=int, default=0,
                   help="cycles simulated before stats are reset")
    p.add_argument("--window-cycles", type=int, default=0,
                   help="dump stats every this many measured cycles")
    p.add_argument("--seeds", nargs="+", type=int, default=[None],
                   help="random seeds; default: gem5's built-in seeds")
    p.add_argument("--vcs", type=int, default=DEFAULT_VCS)
    p.add_argument("--dateline", action="store_true",
                   help="dateline VC classes on Ring/Torus (patched gem5, even --vcs)")
    p.add_argument("--timeout", type=int, default=600, help="seconds per run")
    p.add_argument("--jobs", type=int, default=os.cpu_count())
    p.add_argument("--topologies", nargs="+", default=TOPOLOGIES)
    p.add_argument("--patterns", nargs="+", default=PATTERNS)
    p.add_argument("--rates", nargs="+", type=float, default=RATES)
    p.add_argument("--out", default="results/prelim_fine.csv")
    p.add_argument("--force", action="store_true", help="overwrite --out if it exists")
    p.add_argument("--run-dir", default=str(RUN_DIR.relative_to(ROOT)),
                   help="parent directory of the per-run gem5 output directories")
    p.add_argument("--dump-config", action="store_true",
                   help="keep gem5's config.ini/config.json in each run dir (~2 MB)")
    args = p.parse_args()

    # check the options before starting hundreds of gem5 runs
    out = ROOT / args.out
    if out.exists() and not args.force:
        sys.exit(f"{out} exists; pass --force to overwrite or choose another --out")
    if args.window_cycles and args.sim_cycles % args.window_cycles:
        sys.exit("--sim-cycles must be a multiple of --window-cycles")
    if args.dateline and (args.vcs % 2 or set(args.topologies) - DATELINE_TOPOLOGIES):
        sys.exit("--dateline needs an even --vcs and only Ring/Torus topologies")
    if not GEM5_BIN.exists():
        sys.exit(f"missing {GEM5_BIN}; build gem5 first")
    link_topologies()

    # every combination of topology, pattern, rate, and seed is one gem5 run
    points = list(itertools.product(args.topologies, args.patterns, args.rates, args.seeds))
    rows = []
    # threads are enough here: each one just waits on its own gem5 process
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(run_one, t, pat, r, s, args) for t, pat, r, s in points]
        for i, fut in enumerate(as_completed(futures), 1):
            rows.append(fut.result())
            print(f"[{i}/{len(points)}] {rows[-1]['topology']} "
                  f"{rows[-1]['pattern']} {rows[-1]['rate']} seed={rows[-1]['seed']} "
                  f"lat={rows[-1]['avg_latency']} {rows[-1]['status']}",
                  flush=True)

    # runs finish in random order; sort so the CSV is the same every time
    out.parent.mkdir(parents=True, exist_ok=True)
    rows.sort(key=lambda r: (r["topology"], r["pattern"], r["rate"],
                             -1 if r["seed"] is None else r["seed"]))
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    failed = sum(r["status"] != "ok" for r in rows)
    print(f"wrote {out} ({len(rows)} runs, {failed} failed)")


if __name__ == "__main__":
    main()
