# NoC Topology Characterization Under Diverse Traffic Workloads

Team 3: Steve Cho and Kushal Agrawal
18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University

This is the code and processed data for our final project. We predict three
properties of a network-on-chip from its graph and check them against the
gem5/Garnet simulator, for four 16-core topologies (4x4 Mesh, 4x4 Torus,
16-router Ring, binary Tree with 16 leaves) and eight synthetic traffic
patterns:

* low-load latency, from hop counts along the routed paths;
* saturation throughput, from the load on the busiest link under the routing
  Garnet actually uses, capped by two measured hardware limits;
* deadlock risk, from cycles in the channel dependency graph (CDG). We also
  patched Garnet to add dateline virtual channels, which remove those cycles.

All processed results are included, so every figure and number in the report
can be regenerated in about 15 seconds without gem5 (section 6). Rerunning the
simulations themselves needs gem5 (sections 4 and 7).

## 1. Folder structure

```
team_3_project_code/
├── README.md
├── requirements.txt           pinned Python packages
├── analysis/                  graph model and analysis (no gem5 needed)
│   ├── noc_model.py           the model: topologies, traffic, routing, link loads,
│   │                          capacity limits, latency, CDG, dateline (stdlib only)
│   ├── saturation_analysis.py measured saturation per seed, long runs, NI ceiling,
│   │                          uniform deadlock stress
│   ├── accuracy_analysis.py   model vs. gem5: baselines (Table III), rank
│   │                          correlation, wire layouts, VC sweep, M/D/1 latency
│   ├── deadlock_analysis.py   CDG vs. observed deadlock (Table V), dateline VCs
│   ├── report_figures.py      Figs. 1-6 of the report (figures/report/*.pdf)
│   ├── report_numbers.py      report numbers the scripts above do not print
│   ├── plot_networks.py       topology drawings and graph metrics
│   ├── presentation_figures.py  figures for the slides
│   ├── prelim_results.py      Milestone 1 analysis; summarize() is the saturation rule
│   ├── baseline_comparison.py Milestone 1 predictor comparison (standalone)
│   └── prelim_channel_load.py Milestone 1 8x8 model-only study
├── simulation/                runs gem5
│   ├── sweep.py               runs gem5 simulations in parallel, one CSV row per run
│   ├── garnet_synth.py        gem5 config (modified gem5 example), called by sweep.py
│   ├── run_main_sweeps.sh     main sweep, long runs, neighbor VCs, deadlock stress
│   ├── run_wire_vc_sweeps.sh  wire-length layouts, VC sweep
│   └── run_cdg_dateline_sweeps.sh  CDG stress, dateline stress and sweep
├── topologies/                gem5 topology files (Ring, Torus, Tree, 2 Torus wire layouts)
├── gem5_patch/
│   ├── gem5-dateline.patch    our Garnet change (dateline VC classes)
│   └── GEM5_LICENSE           gem5's license, which covers the patched files
├── checks/                    checks of the patch and of the capacity formulas
├── tools/clang++-sdk          macOS compiler wrapper for building gem5 (optional)
├── results/                   processed results (section 9)
│   ├── *.csv                  one CSV per sweep, plus *_summary.csv from the analysis
│   ├── checks/                CSVs from the checks
│   └── sample_runs/           two raw gem5 output folders
└── figures/                   generated figures (report/, presentation/, and PNGs)
```

Each simulation script has a matching analysis script:

| Simulation script | Output CSVs | Analyzed by |
|---|---|---|
| `run_main_sweeps.sh` | `main_sweep`, `long_runs_100k`, `neighbor_vc*`, `deadlock_stress_vc*` | `saturation_analysis.py` |
| `run_wire_vc_sweeps.sh` | `wire_sweep`, `wire_sweep_vc16`, `vc_sweep_vc*` | `accuracy_analysis.py` (also uses `main_sweep`) |
| `run_cdg_dateline_sweeps.sh` | `cdg_stress_vc*`, `dateline_stress_vc*`, `dateline_sweep_vc*` | `deadlock_analysis.py` |

gem5 itself is not included. The scripts expect it at `gem5/` inside this
folder, built as in section 4.

## 2. Requirements

Versions are the ones we used; others will probably work but were not tested.

| Software | Version | Needed for |
|---|---|---|
| Python | 3.14.6 | everything |
| numpy, pandas, matplotlib, networkx, scipy | see `requirements.txt` | analysis scripts |
| gem5 | 25.1.0.1, commit `f5c5a6e390f55dd5984977815bf9d0bd05da6945` | simulations only |
| SCons | 4.11.1 | building gem5 |
| C++ compiler | Apple clang 21.0.0 (through `tools/clang++-sdk`) | building gem5 |
| OS | macOS 26.5.2, Apple Silicon, 15 cores | not tested on Linux |

`noc_model.py`, `baseline_comparison.py`, `simulation/sweep.py`, and the Python
files in `checks/` only use the standard library. gem5's own build
requirements are listed at <https://www.gem5.org/documentation/general_docs/building>.

## 3. Python setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

This is enough for sections 5.1 and 6.

## 4. Building gem5 (only for running simulations)

Run from this folder.

```bash
# 1. gem5 at our exact commit (13 commits after the v25.1.0.1 tag)
mkdir gem5 && cd gem5
git init
git remote add origin https://github.com/gem5/gem5.git
git fetch --depth 1 origin f5c5a6e390f55dd5984977815bf9d0bd05da6945
git checkout FETCH_HEAD

# 2. our dateline patch (only needed for --dateline runs; see section 7)
git apply ../gem5_patch/gem5-dateline.patch

# 3. build (venv active so scons is found)
export CXX=$PWD/../tools/clang++-sdk CC=/usr/bin/clang   # macOS only, see tools/clang++-sdk
scons defconfig build/NULL build_opts/Garnet_standalone
scons build/NULL/gem5.opt -j$(sysctl -n hw.ncpu)          # Linux: -j$(nproc)
cd ..
```

The `defconfig` line is needed: plain `build/NULL` builds the MI_example
protocol, and Garnet's synthetic traffic tester needs Garnet_standalone.
`sweep.py` expects the binary at `gem5/build/NULL/gem5.opt` and symlinks our
`topologies/*.py` into `gem5/configs/topologies/` itself.

We had gem5 as a git submodule at this commit, so we did not rerun the fetch
commands or a full rebuild for this package. We did check that the patch
applies cleanly to this commit and gives the exact sources our binary was
built from.

## 5. Quick start

### 5.1 Graph model only (no gem5)

```bash
cd analysis
python3 -c "import noc_model as nm
print(nm.routed_saturation('Mesh_XY', 'transpose', 4))      # 0.333 (XY routing)
print(nm.betweenness_saturation('Mesh_XY', 'transpose', 4)) # 0.769 (even split)
print(nm.capacity_saturation('Mesh_XY', 'uniform_random', 4, 4))  # 0.8 (NI limit)
print(nm.find_cycle(nm.channel_dependency_graph('Ring', 'uniform_random', 4)) is not None)  # True
"
cd ..
```

### 5.2 A small gem5 sweep (needs section 4, a few seconds)

```bash
python3 simulation/sweep.py --topologies Mesh_XY --patterns uniform_random \
    --rates 0.1 0.3 --seeds 1 --warmup-cycles 5000 --out results/quickstart.csv
```

This makes two runs. `avg_latency` should be 10.124139855 and 10.434409719
cycles and `throughput` 0.10081875 and 0.30096875 packets/core/cycle, the same
as the matching rows of `results/main_sweep.csv` (Garnet is deterministic for
a fixed seed). Raw gem5 output goes to `results/runs/<run tag>/stats.txt`.

To parse a raw stats file yourself, for example one of the samples:

```bash
python3 -c "import sys; sys.path.insert(0, 'simulation'); import sweep
from pathlib import Path
p = Path('results/sample_runs/Mesh_XY_uniform_random_0.100_n16_w5000_s1/stats.txt')
print(sweep.combine(sweep.parse_stats(p)))"
```

Latencies come out in ticks (1000 ticks = 1 cycle); `packets_received` is
32262, as in the CSV row.

## 6. Reproducing the report results (no gem5)

Run in this order, because later scripts read CSVs written by earlier ones:

```bash
python3 analysis/prelim_results.py      # prelim_saturation_summary.csv (Milestone 1)
python3 analysis/saturation_analysis.py # saturation_summary.csv
python3 analysis/accuracy_analysis.py   # baselines_summary.csv, wire_summary.csv, vc_summary.csv
python3 analysis/deadlock_analysis.py   # cdg_summary.csv, dateline_summary.csv
python3 analysis/report_figures.py      # figures/report/*.pdf
python3 analysis/report_numbers.py      # remaining report numbers (printed)
python3 analysis/plot_networks.py       # figures/networks.png (optional)
python3 analysis/presentation_figures.py  # figures/presentation/*.png (optional)
```

The scripts print their results. When we ran this sequence, every regenerated
CSV matched the included one byte for byte and every PNG matched pixel for
pixel. Where each report item comes from:

| Report item | Script (function) |
|---|---|
| Fig. 1, Table I | `report_figures.py` (`topologies`), `report_numbers.py` (`table1`) |
| Fig. 2 | `report_figures.py` (`transpose`) |
| Table II run counts | `report_numbers.py` (`run_counts`) |
| Seed agreement, 100k vs. 20k cycles (Sec. IV-A) | `saturation_analysis.py` (`main_sweep`) |
| RQ1: T0 fit | `report_numbers.py` (`latency_fit`) |
| RQ1: wire layouts, Fig. 3 | `accuracy_analysis.py` (`wire`), `report_figures.py` (`wire_latency`) |
| Table III, Table IV, Fig. 4 | `accuracy_analysis.py` (`baselines`), `baselines_summary.csv`, `report_figures.py` (`accuracy`) |
| RQ2: Spearman correlations | `accuracy_analysis.py` (`rank_correlation`) |
| RQ2: MAEs without neighbor cells | `report_numbers.py` (`neighbor_excluded`) |
| RQ3: NI ceiling vs. VCs (Fig. 5a) | `saturation_analysis.py` (`injection_ceiling`) |
| RQ3: per-VC MAEs, Fig. 5b/5c | `accuracy_analysis.py` (`vc_sweep`), `report_numbers.py` (`vc16_residual`), `report_figures.py` (`endpoint`) |
| RQ3: link/router latency check | `checks/latency_checks.py` (runs gem5) |
| Table V | `deadlock_analysis.py` (`cdg_summary`) |
| RQ3: dateline results, Fig. 6 | `deadlock_analysis.py` (`dateline_stress`, `dateline_throughput`), `report_figures.py` (`deadlock`) |
| 16 vs. 64 cores, model runtime | `report_numbers.py` (`scaling`, `runtime`) |
| M/D/1 latency errors, grid rounding | `accuracy_analysis.py` (`latency_vs_load`), `report_numbers.py` (`grid_rounding`) |

Two report numbers come from manual checks whose output we did not keep: the
300k-cycle rerun of the one Torus uniform deadlock at 4 VCs, and the
measured-vs-graph hop count agreement (measured hops are the `avg_hops`
column of every sweep CSV; graph values come from `noc_model.avg_hops`).

## 7. Rerunning the simulations

Every run uses 16 cores, 1-flit packets, 1-cycle routers and links, Bernoulli
injection, 1 GHz clocks, and a 5,000-cycle warm-up. Unless listed otherwise:
4 VCs, 20,000 measured cycles, and 40 rates from 0.025 to 1.000. Seeds are
fixed, so reruns give the same CSVs.

```bash
bash simulation/run_main_sweeps.sh          # 6,075 runs, about 45 min on 15 cores
bash simulation/run_wire_vc_sweeps.sh       # 6,400 runs
bash simulation/run_cdg_dateline_sweeps.sh  # 3,170 runs, needs the patched gem5
```

The scripts refuse to overwrite an existing CSV, so move the included CSVs
aside before rerunning. Only the dateline runs need the patch; every other run
gives the same result on patched and unpatched gem5 (first check below).

| Experiment (report Table II) | Script | Runs | Seeds | Settings | Output CSV |
|---|---|---:|---|---|---|
| Main sweep | main | 3,840 | 1-3 | all 32 cells | `main_sweep.csv` |
| Neighbor VCs | main | 640 | 1 | neighbor traffic, 1/2/8/16 VCs | `neighbor_vc*.csv` |
| Deadlock stress | main | 315 | 1-5 | Torus/Mesh/Ring, uniform, rates 0.70-1.00, 1/2/4 VCs, 200k cycles in 20k windows | `deadlock_stress_vc*.csv` |
| Long runs | main | 1,280 | 1 | 100k measured cycles | `long_runs_100k.csv` |
| Wire layouts | wire_vc | 1,920 + 640 | 1-3 / 1 | TorusUnfolded, TorusFolded; 4 VCs, then 16 VCs | `wire_sweep.csv`, `wire_sweep_vc16.csv` |
| VC sweep | wire_vc | 2,560 + 1,280 | 1 | all cells at 8/16 VCs; Mesh and Tree at 1/2 VCs | `vc_sweep_vc*.csv` |
| CDG stress | cdg_dateline | 1,470 | 1-5 | Ring/Torus, 7 non-uniform patterns, stress setup | `cdg_stress_vc*.csv` |
| Dateline stress | cdg_dateline | 420 | 1-5 | `--dateline`, 3 patterns, 2/4 VCs, stress setup | `dateline_stress_vc*.csv` |
| Dateline sweep | cdg_dateline | 1,280 | 1 | `--dateline`, all Ring/Torus cells, 4/8 VCs | `dateline_sweep_vc*.csv` |
| Total | | 15,645 | | | |

Checks (not counted in the 15,645; the first three need the patched gem5):

| Check | Command | Runs | Included result |
|---|---|---:|---|
| Patch leaves default runs unchanged | `bash checks/verify_dateline_patch.sh`, then `python3 checks/compare_regression.py results/runs/_checks` | 219 | `results/checks/verify_*.csv`; `python3 checks/compare_regression.py` reports 219/219 identical |
| Dateline settings reach gem5 and stop the deadlocks | `bash checks/verify_dateline_on.sh` | 14 | `results/checks/verify_dl_*.csv` |
| Ring at 4 VCs with dateline, lower rates | `python3 simulation/sweep.py --dateline --topologies Ring --patterns transpose bit_reverse uniform_random --vcs 4 --rates 0.15 0.175 0.20 0.25 0.30 0.40 --seeds 1 2 3 --sim-cycles 200000 --window-cycles 20000 --warmup-cycles 5000 --out results/runs/_checks/dateline_ring_low_rates.csv --run-dir results/runs/_checks/verify_dl --force` | 54 | `results/checks/dateline_ring_low_rates.csv` |
| Link latency vs. the two capacity limits | `python3 checks/latency_checks.py --vary link` | 120 | printed (about 30 s) |
| Router latency vs. the two capacity limits | `python3 checks/latency_checks.py --vary router` | 174 | printed |

The Milestone 1 sweep (`results/prelim_fine.csv`, 1,024 runs, no warm-up,
rates up to 0.8) was made with
`python3 simulation/sweep.py --rates $(seq 0.025 0.025 0.8) --out results/prelim_fine.csv`.

## 8. Parameters

### 8.1 `simulation/sweep.py`

This is the only program that launches gem5. "Allowed" is what the code
accepts; the analysis scripts assume 16 cores.

| Argument | Meaning | Default | Allowed values | Used in the report |
|---|---|---|---|---|
| `--topologies` | topologies to run | `Mesh_XY Torus Ring Tree` | `Mesh_XY` (gem5's), and ours: `Ring`, `Torus`, `Tree`, `TorusUnfolded`, `TorusFolded` | all six |
| `--patterns` | traffic patterns | all 8 | `uniform_random transpose bit_complement bit_reverse bit_rotation shuffle tornado neighbor` | all 8 |
| `--rates` | offered load per core (packets/core/cycle, Bernoulli) | 13 rates from 0.02 to 0.8 | 0 < rate <= 1, at most 3 decimals | 0.025-1.000 step 0.025; 0.70-1.00 step 0.05 for stress tests |
| `--seeds` | random seeds, one run per seed | none (gem5's fixed default seeds) | any integer | 1-3, 1, or 1-5 (see section 7) |
| `--num-cpus` | number of cores | 16 | power of 2; multiple of `--mesh-rows` for grids | 16 |
| `--mesh-rows` | rows of the Mesh/Torus grid | 4 | divides `--num-cpus` | 4 |
| `--vcs` | virtual channels per virtual network | 4 | >= 1; even with `--dateline` | 1, 2, 4, 8, 16 |
| `--sim-cycles` | measured cycles after warm-up | 20000 | > 0, multiple of `--window-cycles` | 20000, 100000, 200000 |
| `--warmup-cycles` | cycles simulated before stats are reset | 0 | >= 0 | 5000 (0 in Milestone 1) |
| `--window-cycles` | dump stats every this many cycles | 0 (off) | 0 or a divisor of `--sim-cycles` | 20000 in stress tests |
| `--dateline` | dateline VC classes on Ring/Torus links | off | Ring/Torus only, even `--vcs`, patched gem5 | dateline runs |
| `--timeout` | wall-clock limit per run (s) | 600 | > 0 | 600 |
| `--jobs` | parallel gem5 processes | CPU count | >= 1 | 15 (does not affect results) |
| `--out` | output CSV (relative to this folder) | `results/prelim_fine.csv` | any path | see section 7 |
| `--force` | allow overwriting `--out` | off | flag | |
| `--run-dir` | folder for raw gem5 output | `results/runs` | any path | `results/runs` |
| `--dump-config` | keep gem5's config.ini/config.json | off | flag | only in `verify_dateline_on.sh` |

Each run gets a folder named
`{topology}_{pattern}_{rate}_n{num_cpus}` plus `_vc{V}`, `_c{cycles}`,
`_w{warmup}`, `_win{window}`, `_dl`, `_s{seed}` for settings that differ from
the defaults, e.g. `Ring_uniform_random_0.900_n16_c200000_w5000_win20000_s1`.

### 8.2 Settings `sweep.py` fixes (not options)

| gem5 setting | Value | Why |
|---|---|---|
| `--network` | `garnet` | Garnet network model |
| `--num-dirs` | same as `--num-cpus` | one directory per router |
| `--inj-vnet` | 0 | every packet is 1 flit |
| `--sys-clock`, `--ruby-clock` | 1GHz | rates and latencies in network cycles |
| tick length | 1 ps | 1 cycle = 1000 ticks |
| `--router-latency`, `--link-latency` | 1 cycle (gem5 default) | the two wire layouts set longer router-to-router links in their topology files |
| `--routing-algorithm` | 0, table-based (gem5 default) | with our link weights this is XY routing on Mesh/Torus |
| `--garnet-deadlock-threshold` | 50,000 (gem5 default) | Garnet stops a run if an NI finds no free VC for this many cycles |

### 8.3 Options we added to `simulation/garnet_synth.py`

`sweep.py` sets these; they only matter when running gem5 by hand.

| Option | Meaning | Default |
|---|---|---|
| `--seed` | seed for gem5's RNGs and libc `rand()` (routing tie-breaks) | none |
| `--warmup-ticks` | simulate this long, then reset stats | 0 |
| `--window-ticks` | after warm-up, dump and reset stats every window | 0 |
| `--dateline` | dateline VC classes on Ring/Torus links (patched gem5, even VC count) | off |

### 8.4 Analysis constants (in the code)

| Constant | Where | Value | Meaning |
|---|---|---|---|
| `K` | analysis scripts | 4 | grid side, 16 cores (8 only for the model-only 64-core numbers) |
| saturation rule | `prelim_results.summarize` | 3x, 95% | first rate where latency > 3x the lowest-rate latency or throughput < 95% of offered |
| sweep deadlock rule | `prelim_results.summarize` | 10% | throughput below 10% of the best throughput at a lower rate |
| stress deadlock rule | `saturation_analysis.collapsed` | 10% | Garnet's detector fired, or a 20k window at or below 10% of the run's mean |
| `MAX_RATE` | `saturation_analysis` | 1.0 | cells that never saturate are recorded as 1.0 |
| T_NI | `accuracy_analysis.wire` | 5.03 cycles | NI overhead, fitted once on the 32 one-cycle-link cells |

## 9. Output files

**Sweep CSVs** (everything in `results/` except `*_summary.csv`): one row per
gem5 run. Older CSVs have a different column order and no `dateline` column
(those runs had it off), and `prelim_fine.csv` has only the first 12 columns,
so read columns by name.

| Column | Meaning |
|---|---|
| `topology`, `pattern`, `rate` | settings (rate in packets/core/cycle) |
| `avg_latency`, `avg_network_latency`, `avg_queueing_latency` | packet latency: total, in the network, and waiting at the source (cycles) |
| `avg_hops` | router-to-router hops per packet |
| `packets_injected`, `packets_received`, `sim_ticks` | counts and length of the measured period (1000 ticks per cycle) |
| `status` | `ok`, or `fail` if gem5 exited with an error, timed out, or wrote no stats |
| `throughput` | received packets / (cores x cycles) |
| `vcs`, `sim_cycles`, `warmup_cycles`, `seed`, `dateline` | settings |
| `injection_accepted` | injected packets / (cores x cycles) |
| `deadlock_panic` | True if Garnet's deadlock detector fired |
| `windows`, `min_window_throughput`, `last_window_throughput` | per-window results (only with `--window-cycles`) |

Failed runs are kept. A sweep run that deadlocks without the detector firing
has `status=ok`, throughput near 0, and empty latencies (e.g. Ring uniform at
rate 0.3 in `main_sweep.csv`); the 10% rule catches it. A run where the
detector fired has `status=fail` and `deadlock_panic=True`, and the analysis
counts its throughput as 0. There were no timeouts or crashes in the final
data.

**Summary CSVs** are written by the analysis scripts (section 6), one row per
topology and pattern (and VC count for `vc_summary.csv` and
`dateline_summary.csv`). `simulated_saturation`
/ `sim` is the measured saturation, `predicted_saturation` / `theta_star` is the
routed bound, and `deadlock_rate` is the first deadlocked rate (empty if none).

**Raw gem5 output** (`stats.txt`, one block per stats dump) is in
`results/sample_runs/` for two runs: a normal run and a stress run that hit
the deadlock detector (with its `stderr.txt`). The raw output of all runs
(about 16,200 folders, 26 GB) is too large to submit. Everything the analysis
needs was parsed from it into the sweep CSVs, and it can be regenerated with
the scripts in section 7. We reran a sample (five runs, including the two in
section 5.2, a deadlocked Ring run, and a dateline run, plus the 120-run link
latency check) and got exactly the recorded values.

## 10. Limitations

* All simulations use 16 cores, one router design, 1-flit packets, and
  synthetic traffic. The 64-core numbers in the report are model predictions
  only.
* The two capacity limits (NI: min(1, V/5); link: min(1, V/(2L+2))) were
  measured in this Garnet setup, not derived, and router latency changes them.
* Measured saturation is the first unstable rate on a 0.025 grid, so it can be
  up to one step above the true value.
* Ring transpose with dateline VCs at 4 VCs triggers Garnet's deadlock detector
  at loads of 0.25 and above, although the class-aware CDG has no cycle. We do
  not know why.
* The patch was only tested at gem5 commit `f5c5a6e`.
* Runtimes depend on the machine.

## 11. AI acknowledgment, licenses, and references

We used ChatGPT, Claude, and Cursor to help write and debug parts of the code,
explain concepts, and improve comments and documentation. All results come
from our own gem5 runs and our scripts. We take responsibility for the code,
experiments, and results.

* gem5 (<https://github.com/gem5/gem5>) is under a BSD-style license, copied in
  `gem5_patch/GEM5_LICENSE`; gem5 is not redistributed here. The patch changes
  8 files under `src/mem/ruby/network/garnet/`, which keep their original
  headers. `simulation/garnet_synth.py` is a modified copy of gem5's
  `configs/example/garnet_synth_traffic.py` (Georgia Institute of Technology,
  Tushar Krishna) with its license kept and our changes marked.
  `topologies/*.py` follow gem5's `configs/topologies/Mesh_XY.py`.
* Main references (full list in the report): Dally and Towles, *Principles and
  Practices of Interconnection Networks*, 2004; Dally and Seitz, "Deadlock-free
  message routing in multiprocessor interconnection networks," IEEE Trans.
  Comput., 1987; Singla et al., "High throughput data center topology design,"
  NSDI 2014; Agarwal et al., "GARNET: A detailed on-chip network model inside a
  full-system simulator," ISPASS 2009.
