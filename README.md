# Network-on-Chip Topology Characterization Under Diverse Traffic Workloads

Predict Network-on-Chip performance from **topology + routing + traffic**, then check against **gem5/Garnet**.

We model Mesh, Torus, Ring, and Tree as graphs, predict low-load latency from hop count and saturation from the busiest link, and validate with cycle-accurate sweeps (~1k runs at 16 cores in Milestone 1; routing-aware saturation prediction has a mean absolute error of about 0.08, roughly 10%).

**Team:** Steve Cho, Kushal Agrawal (CMU 18-755)

More detail (theory, results, stretch goals, references): **[Documentation/Project_Documentation.md](Documentation/Project_Documentation.md)**

## Setup

```bash
git submodule update --init --recursive

# Dateline virtual channels (Phase 3); runs without --dateline are unchanged
cd gem5 && git apply ../patches/gem5-dateline.patch && cd ..

# macOS: export CXX=$(pwd)/clang++-sdk   # if default clang++ fails
cd gem5 && scons build/NULL/gem5.opt -j$(sysctl -n hw.ncpu) && cd ..

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Needs a C++ toolchain and [scons](https://scons.org/) (`pip install scons` in the venv works). Binary: `gem5/build/NULL/gem5.opt`. The patch only touches `src/mem/ruby/network/garnet/`; `git -C gem5 diff` shows it, and `git -C gem5 checkout -- src` removes it. Homebrew Python refuses a global `pip install`, so use the venv (tested with Python 3.14).

## Run

```bash
# Analytical Θ* / graph metrics (no gem5)
python analysis/prelim_channel_load.py

# Our model vs. graph-only baselines on the Milestone 1 results (no venv needed)
python3 analysis/baseline_comparison.py

# Garnet sweep → CSV
python scripts/sweep.py --num-cpus 16 --out results/prelim_fine.csv

# Milestone 1 injection grid
python scripts/sweep.py --num-cpus 16 --rates $(seq 0.025 0.025 0.8) \
  --out results/prelim_fine.csv

# Plots
python analysis/plot_networks.py
python analysis/prelim_results.py results/prelim_fine.csv

# Phase 1: seeds, warm-up, rates to 1.0, VC sweep, deadlock stress, long runs (~45 min)
bash scripts/phase1_sweeps.sh
python analysis/phase1_analysis.py

# Phase 2: wire-length torus layouts, VC sweep (~35 min), then baselines, rank
# correlation, wire latency/bandwidth, VC model, latency vs. load
bash scripts/phase2_sweeps.sh
python analysis/phase2_analysis.py

# Phase 3: channel dependency graphs, deadlock stress, dateline VCs (~1 h; patched gem5)
bash scripts/phase3_sweeps.sh
python analysis/phase3_analysis.py

# Slide-ready figures for the final presentation (no new runs)
python analysis/presentation_figures.py
```

`scripts/sweep.py` symlinks `topologies/` into gem5 and sets clocks correctly. Useful flags: `--topologies`, `--patterns`, `--rates`, `--vcs`, `--seeds`, `--warmup-cycles`, `--window-cycles`, `--dateline` (Ring/Torus, even `--vcs`), `--jobs`, `--timeout`, `--run-dir`. It refuses to overwrite an existing `--out` CSV unless you pass `--force`.

## Layout

| Path | Contents |
|---|---|
| `topologies/` | Ring, Torus, Tree (Mesh is built into gem5); TorusUnfolded, TorusFolded (Torus with wire-length link latencies) |
| `scripts/` | `sweep.py`, `garnet_synth.py` (gem5's synthetic-traffic config + seed, warm-up, stats windows, dateline), `phase1_sweeps.sh`, `phase2_sweeps.sh`, `phase3_sweeps.sh` |
| `patches/` | `gem5-dateline.patch`: opt-in dateline VC classes in Garnet |
| `analysis/` | `noc_model.py` (shared traffic, topologies, routing, predictors, channel dependency graphs) + analysis and plotting scripts |
| `results/` | CSVs (+ `runs/`) |
| `figures/` | `networks.png`, `prelim_results.png`; Phase 2: `baseline_comparison.png`, `wire_latency.png`, `vc_sweep.png`, `latency_vs_load.png`; Phase 3: `cdg.png`, `dateline.png`; `presentation/`: dark-theme slide figures |
| `Documentation/` | Project docs and milestones; `Presentation_2.md`: final-presentation review |
