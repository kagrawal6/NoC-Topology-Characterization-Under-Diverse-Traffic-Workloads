# results/

The processed output of all 15,645 of our gem5 runs, plus the summaries the
analysis scripts write. Rates, throughput, and saturation are in packets per
core per cycle. Latencies are in cycles.

## Run CSVs (one row per gem5 run)

| Files | Experiment (see `simulation/README.md`) |
|---|---|
| `main_sweep.csv` | all 32 cells, 40 rates, seeds 1-3 |
| `long_runs_100k.csv` | same with 100k measured cycles, seed 1 |
| `neighbor_vc{1,2,8,16}.csv` | neighbor traffic at other VC counts |
| `deadlock_stress_vc{1,2,4}.csv` | uniform traffic stress test |
| `wire_sweep.csv`, `wire_sweep_vc16.csv` | longer-wire Torus layouts |
| `vc_sweep_vc{1,2,8,16}.csv` | saturation vs. VC count |
| `cdg_stress_vc{1,2,4}.csv` | stress test, non-uniform patterns |
| `dateline_stress_vc{2,4}.csv`, `dateline_sweep_vc{4,8}.csv` | with dateline VCs |
| `dateline_ring_low_rates.csv` | extra Ring dateline runs at low rates (54 runs, not in the 15,645) |
| `prelim_fine.csv` | Milestone 1 sweep (13 rates up to 0.8, gem5's default seed) |

| Column | Meaning |
|---|---|
| `topology`, `pattern`, `rate`, `vcs`, `sim_cycles`, `warmup_cycles`, `seed`, `dateline` | run settings |
| `avg_latency` | packet latency, from creation to delivery |
| `avg_network_latency`, `avg_queueing_latency` | time in the network, and time waiting at the source |
| `avg_hops` | router-to-router hops per packet |
| `throughput` | delivered packets per core per cycle (accepted throughput) |
| `injection_accepted` | injected packets per core per cycle |
| `packets_injected`, `packets_received`, `sim_ticks` | raw counts over the measured period (1000 ticks = 1 cycle) |
| `status` | `ok`, or `fail` if gem5 stopped with an error |
| `deadlock_panic` | True if Garnet's deadlock detector stopped the run |
| `windows`, `min_window_throughput`, `last_window_throughput` | per-window throughput (only with `--window-cycles`) |

A deadlocked run shows up in one of two ways:

* the detector stopped it: `status=fail` and `deadlock_panic=True`. The
  analysis counts this as throughput 0.
* it finished, but throughput is near 0 and the latencies are empty.

CSVs from before the dateline patch have no `dateline` column (it was off).
`prelim_fine.csv` has only the first 12 columns.

## Summary CSVs (written by the analysis scripts)

One row per topology and pattern, plus a `vcs` column where several VC
counts are included.

| File | Contents |
|---|---|
| `saturation_summary.csv` | measured saturation (mean and range over seeds), zero-load latency, deadlock rate, 100k-cycle check |
| `baselines_summary.csv` | measured saturation (`sim`) against each predictor: `pathlen`, `bisection`, `betweenness`, `routed`, and ours with the capacity limits (`ours_cap`) |
| `wire_summary.csv` | Torus layouts: measured vs. predicted zero-load latency and saturation |
| `vc_summary.csv` | saturation vs. VCs: measured, bound (`theta_star`), predicted |
| `cdg_summary.csv` | dependency graph size and cycle, and deadlocked runs per VC count |
| `dateline_summary.csv` | saturation and deadlock rate with and without dateline VCs, measured and predicted |
| `prelim_saturation_summary.csv` | Milestone 1 summary |

## Raw output

`sample_runs/` has two raw gem5 output folders: a normal run, and a Ring run
stopped by the deadlock detector (with its `stderr.txt`). The raw output of
all our runs is about 26 GB and is not included.
