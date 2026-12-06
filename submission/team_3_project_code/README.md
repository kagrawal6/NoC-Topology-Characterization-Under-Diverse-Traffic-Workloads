# NoC Topology Characterization Under Diverse Traffic Workloads

Steve Cho and Kushal Agrawal (Team 3), 18-755 Networks in the Real World,
Fall 2026, Carnegie Mellon University

A graph model that predicts the zero-load latency, saturation throughput, and
deadlock risk of a network-on-chip from its topology, its routing, and the
traffic pattern, without running a simulator. We checked it against 15,645
gem5/Garnet simulations of four 16-core topologies (Mesh, Torus, Ring, Tree)
under eight synthetic traffic patterns. With the two hardware limits we
measured in Garnet, the saturation prediction is off by 0.027 packets/core/cycle
on average (mean absolute error).

The repository has three parts:

* the **model** (`analysis/noc_model.py`, plus `analysis/predict.py` to use it
  from the command line). It needs only Python;
* the **simulation setup**: gem5 topology files, a small gem5 patch, and
  `simulation/sweep.py`, which runs gem5 in parallel and writes one CSV row per
  run;
* our **results and analysis**: the CSVs from all our runs and the scripts
  that turn them into the numbers and figures in our report.

## Project structure

```
├── analysis/                     model and analysis scripts (no gem5 needed)
│   ├── noc_model.py              the model: topologies, traffic, routing, link loads,
│   │                             capacity limits, latency, channel dependency graphs
│   ├── predict.py                command-line predictions from the model
│   ├── saturation_analysis.py    measured saturation from the main sweeps
│   ├── accuracy_analysis.py      model vs. gem5: baselines, rankings, wires, VCs
│   ├── deadlock_analysis.py      dependency cycles vs. observed deadlock, dateline VCs
│   ├── report_figures.py         figures of the report
│   ├── report_numbers.py         tables and numbers the scripts above do not print
│   ├── plot_networks.py          topology drawings and graph metrics
│   ├── presentation_figures.py   figures for the slides
│   └── prelim_*.py, baseline_comparison.py   earlier (Milestone 1) scripts
├── simulation/                   everything that runs gem5
│   ├── sweep.py                  runs gem5 simulations in parallel, one CSV row per run
│   ├── garnet_synth.py           gem5 config script (modified gem5 example)
│   └── run_*_sweeps.sh           the exact commands of our experiments
├── topologies/                   gem5 topology files: Ring, Torus, Tree, two Torus layouts
├── gem5_patch/                   our Garnet change (dateline VC classes) and gem5's license
├── results/                      one CSV per experiment, summary CSVs, two raw gem5 outputs
├── figures/                      generated figures
├── tools/clang++-sdk             compiler wrapper for building gem5 on macOS
└── requirements.txt              Python packages for the analysis scripts
```

Each folder has its own README with more detail.

## Setup

Run all commands from the repository root.

**Model only.** Python 3 is enough; `noc_model.py` and `predict.py` use only
the standard library.

**Analysis scripts and figures.** We used Python 3.14; versions are pinned.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Simulations.** You need gem5 at `gem5/` in the repository root, patched and
built for Garnet:

```bash
mkdir gem5 && cd gem5
git init
git remote add origin https://github.com/gem5/gem5.git
git fetch --depth 1 origin f5c5a6e390f55dd5984977815bf9d0bd05da6945   # the commit we used
git checkout FETCH_HEAD
git apply ../gem5_patch/gem5-dateline.patch
export CXX=$PWD/../tools/clang++-sdk CC=/usr/bin/clang   # macOS only
scons defconfig build/NULL build_opts/Garnet_standalone
scons build/NULL/gem5.opt -j$(sysctl -n hw.ncpu)          # Linux: -j$(nproc)
cd ..
```

The `Garnet_standalone` config is required, because gem5's default protocol
does not support the synthetic traffic tester. The patch only adds the
`--dateline` option; without it, gem5 behaves exactly as unpatched. If you
already have gem5 built at this commit, `ln -s /path/to/gem5 gem5` works too.
We built gem5 on macOS 26 (Apple clang 21); we have not tried Linux. See
[gem5's build docs](https://www.gem5.org/documentation/general_docs/building)
for its requirements.

## Predicting a network

```bash
python3 analysis/predict.py --topologies Mesh_XY Torus --patterns uniform_random transpose
```

```
16 cores, 4 VCs per vnet
topology       pattern          hops     T0  bound predicted limit  deadlock
Mesh_XY        uniform_random   2.50  10.03  1.000     0.800    NI  no
Mesh_XY        transpose        2.50  10.03  0.333     0.333  link  no
Torus          uniform_random   2.00   9.03  1.000     0.800    NI  possible (4-channel cycle)
Torus          transpose        2.00   9.03  0.667     0.667  link  no
```

* `T0` is the zero-load latency in cycles.
* `bound` is the routing-aware throughput bound, θ* = 1 / (load on the busiest
  link): route every flow the way Garnet does and see which link carries the
  most traffic.
* `predicted` adds the two hardware limits we measured in Garnet. One is at
  the network interface (VCs / 5); the other is the credit round trip on each
  link.
* `limit` says what sets `predicted`: `link` (the busiest link or its credit
  limit), `NI` (the network interface), or `none` (no limit below 1.0).
* `deadlock` says whether the channel dependency graph has a cycle.

Saturation is in packets per core per cycle, the same unit as gem5's
injection rate. Run `python3 analysis/predict.py` with no options for all 32
combinations, or add `--k 8` for 64 cores and `--vcs 8` for 8 virtual
channels. `analysis/README.md` covers using `noc_model` from Python, for
example to get link loads or the dependency graph itself.

The model assumes Garnet-like routers: 1-cycle routers, 1-flit packets, and
table routing (XY on Mesh/Torus, shortest path on Ring/Tree). The `bound`
column does not depend on these hardware details; the `predicted` column
does. Latency is zero-load only; queueing near saturation is not modeled.

## Running simulations

`simulation/sweep.py` runs one gem5 simulation per combination of topology,
pattern, injection rate, and seed, and writes one CSV row per run:

```bash
python3 simulation/sweep.py --topologies Torus --patterns transpose \
    --rates 0.2 0.4 0.6 0.8 --seeds 1 --warmup-cycles 5000 --out results/my_runs/torus.csv
```

Each row has the latency, throughput, hop count, and status of one run. The
columns are explained in `results/README.md`. To find where a network
saturates, sweep the rate (we used 0.025 to 1.0 in steps of 0.025) and look
for the point where latency rises sharply or throughput stops following the
offered load. `analysis/prelim_results.py`'s `summarize()` does this on a
whole CSV.

## Reproducing our results

**Numbers and figures from our data** (about 15 s, no gem5). Later scripts
read CSVs written by earlier ones, so keep this order:

```bash
python3 analysis/prelim_results.py
python3 analysis/saturation_analysis.py
python3 analysis/accuracy_analysis.py
python3 analysis/deadlock_analysis.py
python3 analysis/report_figures.py
python3 analysis/report_numbers.py
```

Each script prints its results in labeled sections and rewrites the summary
CSVs and figures. For example, `accuracy_analysis.py` prints the model's
saturation MAE (0.027 over 27 cells), and `deadlock_analysis.py` shows that
386 of 420 runs with a dependency cycle deadlocked, against 0 of 1,365
without one.

**The simulations.** Our 15,645 runs are nine experiments spread over three
scripts. Each script holds the exact `sweep.py` commands and can run one
experiment at a time:

```bash
OUT_DIR=results/rerun bash simulation/run_main_sweeps.sh neighbor_vc   # 640 runs, ~3 min
```

| Script | Experiments | Runs |
|---|---|---:|
| `run_main_sweeps.sh` | `main_sweep`, `neighbor_vc`, `deadlock_stress`, `long_runs` | 6,075 |
| `run_wire_vc_sweeps.sh` | `wire`, `vc_sweep` | 6,400 |
| `run_cdg_dateline_sweeps.sh` | `cdg_stress`, `dateline_stress`, `dateline_sweep` | 3,170 |

Without an experiment name, a script runs all of its experiments. On our
15-core machine everything takes about 2-3 hours. `OUT_DIR` keeps the new CSVs
away from ours, because the scripts refuse to overwrite an existing CSV.
gem5 is deterministic for a fixed seed, so a rerun gives the same rows as our
CSVs (we reran `neighbor_vc` and `dateline_sweep` and got identical files). To
analyze your own reruns, copy them into `results/` and run the analysis
scripts. `simulation/README.md` lists what each experiment varies.

## Parameters

**`analysis/predict.py`**

| Option | Meaning | Default | Allowed values |
|---|---|---|---|
| `--topologies` | networks to predict | `Mesh_XY Torus Ring Tree` | those four, plus `TorusUnfolded` and `TorusFolded` (Torus with longer wires) |
| `--patterns` | traffic patterns | all 8 | `uniform_random`, `transpose`, `bit_complement`, `bit_reverse`, `bit_rotation`, `shuffle`, `tornado`, `neighbor` |
| `--k` | grid side; N = k² cores | 4 | power of 2 |
| `--vcs` | virtual channels per virtual network | 4 | >= 1; even with `--dateline` |
| `--dateline` | dateline VC classes on Ring/Torus links | off | Ring/Torus topologies only |

**`simulation/sweep.py`**

| Option | Meaning | Default | Allowed values | What we used |
|---|---|---|---|---|
| `--topologies` | topologies to simulate | `Mesh_XY Torus Ring Tree` | those four, `TorusUnfolded` (3-cycle wraparound links), `TorusFolded` (every link 2 cycles) | all six |
| `--patterns` | synthetic traffic patterns | all 8 | as for `predict.py` | all 8 |
| `--rates` | offered load, packets per core per cycle | 13 rates from 0.02 to 0.8 | 0 < rate <= 1 | 0.025 to 1.0 in steps of 0.025 |
| `--seeds` | random seeds, one run per seed | gem5's default seed | integers | 1 2 3 |
| `--vcs` | virtual channels per virtual network | 4 | >= 1; even with `--dateline` | 1, 2, 4, 8, 16 |
| `--sim-cycles` | measured cycles after warm-up | 20000 | > 0; a multiple of `--window-cycles` | 20000 (200000 for deadlock tests) |
| `--warmup-cycles` | cycles simulated before statistics are reset | 0 | >= 0 | 5000 |
| `--window-cycles` | also record throughput every this many cycles | 0 (off) | 0 or a divisor of `--sim-cycles` | 20000 for deadlock tests |
| `--dateline` | dateline VC classes on Ring/Torus links | off | Ring/Torus topologies, even `--vcs`, patched gem5 | dateline experiments |
| `--num-cpus` | number of cores | 16 | power of 2 | 16 |
| `--mesh-rows` | rows of the Mesh/Torus grid | 4 | divides `--num-cpus` | 4 |
| `--out` | output CSV | `results/prelim_fine.csv` | any path | |
| `--force` | allow overwriting `--out` | off | flag | |
| `--run-dir` | folder for raw gem5 output | `results/runs` | any path | |
| `--jobs` | gem5 processes in parallel | number of CPUs | >= 1 | does not change results |
| `--timeout` | time limit per run, in seconds | 600 | > 0 | 600 |
| `--dump-config` | keep gem5's config files in each run folder | off | flag | |

Router latency, link latency, and packet size stay at gem5's defaults (1 cycle,
1 cycle, 1 flit). `simulation/README.md` explains what `sweep.py` passes to
gem5.

## Limitations

* All simulations are 16 cores. `predict.py --k 8` works, but our 64-core
  numbers have not been checked against gem5.
* The NI and link limits were measured in Garnet with 1-cycle routers and
  1-flit packets, and router latency changes both. For other designs, use the
  `bound` column.
* The model gives zero-load latency and saturation, not latency-vs-load
  curves. A quick M/D/1 queueing extension (in `accuracy_analysis.py`) was off
  by 2-10% on average, but by up to 29% at single rates, because it ignores
  contention inside routers.
* Traffic is synthetic and stationary; real applications are burstier.
* The patch has only been tested at gem5 commit `f5c5a6e`.

## AI acknowledgment and licenses

We used ChatGPT, Claude, and Cursor to help write and debug parts of the code,
explain concepts, and improve comments and documentation. All results come
from our own gem5 runs and our scripts. We take responsibility for the code,
experiments, and results.

gem5 (<https://github.com/gem5/gem5>) is BSD-licensed (copy in
`gem5_patch/GEM5_LICENSE`) and is not included here. The patch changes 8 files in
`src/mem/ruby/network/garnet/`. `simulation/garnet_synth.py` is a modified copy
of gem5's `configs/example/garnet_synth_traffic.py` (Georgia Institute of
Technology), with its license kept and our changes marked. `topologies/*.py`
follow the structure of gem5's `configs/topologies/Mesh_XY.py`.
