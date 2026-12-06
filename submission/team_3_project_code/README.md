# NoC Topology Characterization Under Diverse Traffic Workloads

Team 3: Steve Cho and Kushal Agrawal
18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University

We predict latency, saturation throughput, and deadlock risk of four 16-core
network-on-chip topologies (Mesh, Torus, Ring, Tree) under eight traffic
patterns from their graphs, and check the predictions against 15,645 gem5/Garnet
simulations. This folder has the model, the simulation scripts, the analysis
scripts, and all processed results.

## How to reproduce

All commands are run from this folder. Pick a mode:

| Mode | What it does | Needs | Time |
|---|---|---|---|
| [A](#mode-a-report-numbers-and-figures-from-our-data) | Recompute every report number and figure from our simulation CSVs | Python | 15 s |
| [B](#mode-b-gem5-smoke-test) | Rerun 32 of our simulations and check they match exactly | gem5 | 30 s |
| [C](#mode-c-rerun-one-experiment) | Rerun one full experiment (e.g. the 640 neighbor-VC runs) and compare | gem5 | 3-20 min each |
| [D](#mode-d-rerun-everything) | Rerun all 15,645 simulations and compare | gem5 | about 2-3 h |
| [E](#mode-e-checks-of-the-gem5-patch-and-the-capacity-formulas) | Checks of the gem5 patch and of the capacity formulas | gem5 | 1-5 min each |
| [F](#mode-f-your-own-runs) | Your own simulations with other settings | gem5 | |

Times are from our machine (15 cores; runs go in parallel).

## Setup

**Python (all modes).** We used Python 3.14; package versions are pinned.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**gem5 (modes B-F).** The scripts expect a gem5 build at `gem5/` inside this
folder. If you already have gem5 at our commit, patched and built as below,
just link it: `ln -s /path/to/your/gem5 gem5`. Otherwise:

```bash
mkdir gem5 && cd gem5
git init
git remote add origin https://github.com/gem5/gem5.git
git fetch --depth 1 origin f5c5a6e390f55dd5984977815bf9d0bd05da6945   # gem5 25.1.0.1 + 13 commits
git checkout FETCH_HEAD
git apply ../gem5_patch/gem5-dateline.patch      # our dateline VC change
export CXX=$PWD/../tools/clang++-sdk CC=/usr/bin/clang   # macOS only, see tools/clang++-sdk
scons defconfig build/NULL build_opts/Garnet_standalone
scons build/NULL/gem5.opt -j$(sysctl -n hw.ncpu)          # Linux: -j$(nproc)
cd ..
```

* `defconfig ... Garnet_standalone` is required; the default protocol does not
  support Garnet's synthetic traffic tester.
* The patch only adds the `--dateline` option. Without that option the patched
  gem5 gives exactly the same results as unpatched gem5 (checked in mode E).
* Our topology files in `topologies/` are linked into gem5 automatically by
  `simulation/sweep.py`.
* We built gem5 this way on macOS 26 (Apple clang 21, SCons 4.11.1). We had
  gem5 as a submodule, so we did not rerun the fetch commands or a clean
  rebuild for this package; we did check that the patch applies cleanly to
  this commit. Linux was not tested. gem5's build requirements:
  <https://www.gem5.org/documentation/general_docs/building>.

## Mode A: report numbers and figures from our data

No gem5 needed. Run in this order (later scripts read CSVs written by earlier ones):

```bash
python3 analysis/prelim_results.py        # Milestone 1 summary (used for comparison)
python3 analysis/saturation_analysis.py   # measured saturation, seeds, long runs, NI limit
python3 analysis/accuracy_analysis.py     # model vs. gem5: Table III, correlations, wires, VCs
python3 analysis/deadlock_analysis.py     # CDG vs. deadlock (Table V), dateline
python3 analysis/report_figures.py        # Figs. 1-6 -> figures/report/*.pdf
python3 analysis/report_numbers.py        # Tables I-II and the remaining numbers
```

Each script prints its results in sections. What to look for:

| Report item | Printed by (section) | Expected |
|---|---|---|
| Table I | `report_numbers.py` (Table I) | Mesh 16 routers, 24 links, diameter 6, avg hops 2.67, ... |
| Table II | `report_numbers.py` (Table II) | total 15,645 runs |
| Seeds and run length (Sec. IV-A) | `saturation_analysis.py` (Main sweep, Long runs) | 2 / 32 cells differ across seeds; 31 / 32 same at 100k cycles |
| RQ1 latency fit | `report_numbers.py` (RQ1) | T0 = 2.013 * hops + 4.980, R^2 = 0.99999 |
| RQ1 wire layouts, Fig. 3 | `accuracy_analysis.py` (Wire-length torus layouts) | latency MAE 1.294 / 0.167 / 0.019; saturation MAE 0.204 -> 0.030 |
| Table III | `accuracy_analysis.py` (Graph-only baselines) | MAE 0.356, 0.243, 0.174, 0.078, 0.027 (27 cells) |
| RQ2 rankings | `accuracy_analysis.py` (Rank correlation) | Spearman 0.98 routed, 0.94 betweenness, ... |
| RQ3 VCs, Fig. 5 | `accuracy_analysis.py` (Saturation vs. VCs), `report_numbers.py` (RQ3) | per-VC MAE 0.014 / 0.011 / 0.026 / 0.030 / 0.029; 19 of 27 cells within 5% |
| Table V | `deadlock_analysis.py` (Observed deadlock) | cyclic CDG 386 / 420 runs deadlocked, acyclic 0 / 1365 |
| Dateline, Fig. 6 | `deadlock_analysis.py` (Dateline deadlock test, Saturation with dateline VCs) | 246 -> 35 deadlocked runs; MAE 0.031 vs. 0.263 at 4 VCs |
| Latency vs. load (Limitations) | `accuracy_analysis.py` (Latency vs. load) | mean errors 2.2-9.9%, max 28.9% |
| 16 vs. 64 cores | `report_numbers.py` (Real world) | model only; we never simulated 64 cores |

The model runtime printed last depends on the machine. Two optional scripts
make the remaining figures: `analysis/plot_networks.py` and
`analysis/presentation_figures.py`.

To query the model directly:

```bash
cd analysis && python3 -c "import noc_model as nm
print(nm.routed_saturation('Mesh_XY', 'transpose', 4))            # 0.333
print(nm.capacity_saturation('Mesh_XY', 'uniform_random', 4, 4))  # 0.8
print(nm.find_cycle(nm.channel_dependency_graph('Ring', 'uniform_random', 4)) is not None)  # True
" && cd ..
```

## Mode B: gem5 smoke test

```bash
bash checks/smoke_test.sh
```

This reruns 32 of our simulations with the same settings and seeds (all six
topologies, a Ring run that deadlocks, and two dateline runs) and compares
them with our CSVs. gem5 is deterministic for a fixed seed, so every row must
match exactly. Expected end of the output:

```
dateline_sweep_vc8.csv: 2 rows, 2 identical, 0 differ, 0 not in results/dateline_sweep_vc8.csv
deadlock_stress_vc4.csv: 2 rows, 2 identical, 0 differ, 0 not in results/deadlock_stress_vc4.csv
main_sweep.csv: 24 rows, 24 identical, 0 differ, 0 not in results/main_sweep.csv
wire_sweep.csv: 4 rows, 4 identical, 0 differ, 0 not in results/wire_sweep.csv
all rows identical
```

## Mode C: rerun one experiment

The simulations are organized as the experiments in the report's Table II.
Each command reruns one experiment with exactly the settings we used and
writes its CSVs to `results/rerun/` (our CSVs in `results/` are not touched).
Then compare:

```bash
OUT_DIR=results/rerun bash simulation/run_main_sweeps.sh neighbor_vc
python3 checks/compare_csv.py results/rerun        # expect "all rows identical"
```

| Experiment | Command (prefix each with `OUT_DIR=results/rerun`) | Runs | Time | CSVs |
|---|---|---:|---|---|
| Main sweep | `bash simulation/run_main_sweeps.sh main_sweep` | 3,840 | 20 min | `main_sweep.csv` |
| Neighbor VCs | `bash simulation/run_main_sweeps.sh neighbor_vc` | 640 | 3 min | `neighbor_vc{1,2,8,16}.csv` |
| Deadlock stress | `bash simulation/run_main_sweeps.sh deadlock_stress` | 315 | not timed | `deadlock_stress_vc{1,2,4}.csv` |
| Long runs | `bash simulation/run_main_sweeps.sh long_runs` | 1,280 | 14 min | `long_runs_100k.csv` |
| Wire layouts | `bash simulation/run_wire_vc_sweeps.sh wire` | 2,560 | 14 min | `wire_sweep.csv`, `wire_sweep_vc16.csv` |
| VC sweep | `bash simulation/run_wire_vc_sweeps.sh vc_sweep` | 3,840 | about 20 min | `vc_sweep_vc{1,2,8,16}.csv` |
| CDG stress | `bash simulation/run_cdg_dateline_sweeps.sh cdg_stress` | 1,470 | not timed | `cdg_stress_vc{1,2,4}.csv` |
| Dateline stress | `bash simulation/run_cdg_dateline_sweeps.sh dateline_stress` | 420 | 13 min | `dateline_stress_vc{2,4}.csv` |
| Dateline sweep | `bash simulation/run_cdg_dateline_sweeps.sh dateline_sweep` | 1,280 | 6 min | `dateline_sweep_vc{4,8}.csv` |

Settings shared by all of them: 16 cores, 1-flit packets, 1-cycle routers and
links, 5,000 warm-up cycles. Sweeps use 40 rates (0.025 to 1.0) and 20,000
measured cycles; stress tests use 7 rates (0.70 to 1.00) and 200,000 cycles
in 20,000-cycle windows. The exact options are in the scripts, one block per
experiment. A script stops with an error instead of overwriting an existing
CSV, so delete `results/rerun/` (or use another `OUT_DIR`) before running
the same experiment again.

To run the analysis on your own reruns, copy them over ours and run mode A
(this replaces our CSVs; the ZIP has the originals):
`cp results/rerun/*.csv results/`.

## Mode D: rerun everything

```bash
export OUT_DIR=results/rerun
bash simulation/run_main_sweeps.sh           # 6,075 runs, about 45 min
bash simulation/run_wire_vc_sweeps.sh        # 6,400 runs
bash simulation/run_cdg_dateline_sweeps.sh   # 3,170 runs
python3 checks/compare_csv.py results/rerun
```

We ran each batch separately, so the 2-3 h total is an estimate from the
parts we timed. Raw gem5 output (about 26 GB) goes to `results/runs/`.

## Mode E: checks of the gem5 patch and the capacity formulas

These are extra checks mentioned in the report, not part of the 15,645 runs.

| Check | Command | Runs | Expected |
|---|---|---:|---|
| The patch does not change normal runs | `bash checks/verify_dateline_patch.sh` then `python3 checks/compare_regression.py results/runs/_checks` | 219 | `219 rows compared, 0 problems` (our result: `python3 checks/compare_regression.py`) |
| Dateline settings reach gem5 and stop the deadlocks | `bash checks/verify_dateline_on.sh` | 14 | `deadlock_panic = False` in `results/runs/_checks/verify_dl_on.csv` |
| Ring, 4 VCs, dateline, low rates ("extra long runs" in RQ3) | see below | 54 | same as `results/checks/dateline_ring_low_rates.csv` |
| Link latency vs. the NI and link limits (Eq. 5) | `python3 checks/latency_checks.py --vary link` | 120 | peak throughput 0.800 / 0.571 / 0.445 (neighbor) and 0.500 / 0.333 / 0.250 (bit-complement) for L = 1, 2, 3 |
| Router latency vs. the same limits | `python3 checks/latency_checks.py --vary router` | 174 | printed table |

```bash
python3 simulation/sweep.py --dateline --topologies Ring --patterns transpose bit_reverse uniform_random \
    --vcs 4 --rates 0.15 0.175 0.20 0.25 0.30 0.40 --seeds 1 2 3 --sim-cycles 200000 \
    --window-cycles 20000 --warmup-cycles 5000 --out results/rerun/dateline_ring_low_rates.csv
python3 checks/compare_csv.py results/rerun/dateline_ring_low_rates.csv results/checks/dateline_ring_low_rates.csv
```

## Mode F: your own runs

`simulation/sweep.py` runs any combination of the options below, one gem5
run per (topology, pattern, rate, seed), and writes one CSV row per run.
Examples:

```bash
# Torus, transpose traffic, three loads, 8 VCs
python3 simulation/sweep.py --topologies Torus --patterns transpose --rates 0.2 0.4 0.6 \
    --vcs 8 --seeds 1 --warmup-cycles 5000 --out results/my_runs/torus_transpose.csv

# deadlock-style run: long, with per-window throughput
python3 simulation/sweep.py --topologies Ring --patterns uniform_random --rates 0.9 --seeds 1 \
    --sim-cycles 200000 --window-cycles 20000 --warmup-cycles 5000 --out results/my_runs/ring.csv
```

| Option | Meaning | Default | Allowed values | Used in the report |
|---|---|---|---|---|
| `--topologies` | topologies to run | `Mesh_XY Torus Ring Tree` | `Mesh_XY`, `Torus`, `Ring`, `Tree`, `TorusUnfolded` (3-cycle wraparound links), `TorusFolded` (all links 2 cycles) | all six |
| `--patterns` | synthetic traffic patterns | all 8 | `uniform_random`, `transpose`, `bit_complement`, `bit_reverse`, `bit_rotation`, `shuffle`, `tornado`, `neighbor` | all 8 |
| `--rates` | offered load, packets per core per cycle | 13 rates, 0.02-0.8 | 0 < rate <= 1, up to 3 decimals | 0.025-1.0 step 0.025; 0.70-1.00 step 0.05 |
| `--seeds` | random seeds, one run each | gem5's default seed | integers | 1-3 (main, wire), 1, or 1-5 (stress) |
| `--vcs` | virtual channels per virtual network | 4 | >= 1; even with `--dateline` | 1, 2, 4, 8, 16 |
| `--sim-cycles` | measured cycles after warm-up | 20000 | > 0, multiple of `--window-cycles` | 20000, 100000, 200000 |
| `--warmup-cycles` | cycles run before statistics are reset | 0 | >= 0 | 5000 |
| `--window-cycles` | record throughput every this many cycles | 0 (off) | 0 or a divisor of `--sim-cycles` | 20000 (stress tests) |
| `--dateline` | dateline VC classes on Ring/Torus links | off | Ring/Torus topologies only, even `--vcs`, patched gem5 | dateline experiments |
| `--num-cpus` | number of cores | 16 | power of 2 | 16 (the analysis assumes 16) |
| `--mesh-rows` | rows of the Mesh/Torus grid | 4 | divides `--num-cpus` | 4 |
| `--out` | output CSV | `results/prelim_fine.csv` | any path | |
| `--force` | allow overwriting `--out` | off | flag | |
| `--run-dir` | folder for raw gem5 output | `results/runs` | any path | |
| `--jobs` | gem5 processes in parallel | number of CPUs | >= 1 | does not change results |
| `--timeout` | time limit per run, seconds | 600 | > 0 | 600 |
| `--dump-config` | keep gem5's config files | off | flag | |

`sweep.py` always passes these to gem5: Garnet network, 1 GHz clocks (so
rates and latencies are in network cycles), 1-flit packets (`--inj-vnet=0`),
and gem5's defaults for router latency (1), link latency (1), table routing
(XY on Mesh/Torus with our link weights), and the deadlock detector threshold
(50,000 cycles). It calls `simulation/garnet_synth.py`, our modified copy of
gem5's `garnet_synth_traffic.py`, which adds `--seed`, `--warmup-ticks`,
`--window-ticks`, and `--dateline`.

## Output files

**Sweep CSVs** (`results/*.csv` except `*_summary.csv`): one row per gem5 run.

| Column | Meaning |
|---|---|
| `topology`, `pattern`, `rate`, `vcs`, `sim_cycles`, `warmup_cycles`, `seed`, `dateline` | run settings |
| `avg_latency`, `avg_network_latency`, `avg_queueing_latency` | packet latency in cycles: total, in the network, waiting at the source |
| `avg_hops` | router-to-router hops per packet |
| `throughput`, `injection_accepted` | delivered and injected packets per core per cycle |
| `packets_injected`, `packets_received`, `sim_ticks` | raw counts over the measured period (1000 ticks = 1 cycle) |
| `status` | `ok`, or `fail` if gem5 stopped with an error |
| `deadlock_panic` | True if Garnet's deadlock detector stopped the run |
| `windows`, `min_window_throughput`, `last_window_throughput` | per-window throughput (only with `--window-cycles`) |

A run that deadlocks without the detector firing has `status=ok`, throughput
near 0, and empty latencies. A run stopped by the detector has `status=fail`
and `deadlock_panic=True`; the analysis counts it as throughput 0. Older CSVs
have no `dateline` column (it was off), and the Milestone 1 sweep
`prelim_fine.csv` has only the first 12 columns.

**Summary CSVs** (`*_summary.csv`) are written by the mode A scripts, one row
per topology and pattern (and VC count for `vc_summary.csv` and
`dateline_summary.csv`). `results/checks/` has the CSVs from mode E, and
`results/sample_runs/` has two raw gem5 output folders (a normal run and one
stopped by the deadlock detector). The raw output of all our runs (26 GB) is
not included; the sweep CSVs contain everything the analysis uses.

## Folder layout

```
analysis/      graph model (noc_model.py) and analysis scripts (mode A)
simulation/    sweep.py (runs gem5), garnet_synth.py (gem5 config), run_*_sweeps.sh (modes C, D)
topologies/    our gem5 topology files: Ring, Torus, Tree, TorusUnfolded, TorusFolded
gem5_patch/    gem5-dateline.patch and gem5's license
checks/        smoke_test.sh, compare_csv.py, and the mode E checks
results/       our simulation CSVs, summaries, check results, two raw samples
figures/       generated figures (report/ = report figures)
tools/         clang++-sdk, macOS compiler wrapper for building gem5
```

`prelim_results.py`, `baseline_comparison.py`, `prelim_channel_load.py`, and
`results/prelim_*.csv` are from Milestone 1. `prelim_results.summarize()` is
still the saturation rule used for every number.

## Notes

* Saturation is the first rate on the 0.025 grid where latency exceeds 3x
  its low-load value or throughput falls below 95% of the offered load; a
  sweep run counts as deadlocked if throughput falls below 10% of the best so
  far, a stress run if Garnet's detector fires or a window falls to 10% of the
  run's mean.
* All simulations are 16 cores; the 64-core numbers in the report are model
  predictions only. The patch was tested only at gem5 commit `f5c5a6e`.
* Two report numbers come from manual checks whose output we did not keep:
  the 300k-cycle rerun of the one Torus uniform deadlock at 4 VCs, and the
  hop-count agreement (compare the `avg_hops` column with `noc_model.avg_hops`).

## AI acknowledgment and licenses

We used ChatGPT, Claude, and Cursor to help write and debug parts of the code,
explain concepts, and improve comments and documentation. All results come
from our own gem5 runs and our scripts. We take responsibility for the code,
experiments, and results.

gem5 (<https://github.com/gem5/gem5>) is BSD-licensed (copy in
`gem5_patch/GEM5_LICENSE`) and is not included. The patch changes 8 files in
`src/mem/ruby/network/garnet/`. `simulation/garnet_synth.py` is a modified copy
of gem5's `configs/example/garnet_synth_traffic.py` (Georgia Institute of
Technology) with its license kept and our changes marked. `topologies/*.py`
follow gem5's `configs/topologies/Mesh_XY.py`.
