# simulation/

Everything that runs gem5. It needs a patched gem5 build at `gem5/` in the
repository root (see Setup in the main README).

## How a run works

`sweep.py` builds one gem5 command per (topology, pattern, rate, seed) and
runs them in parallel. Each command runs `garnet_synth.py`, which sets up
Garnet with gem5's synthetic traffic tester. When a run finishes, `sweep.py`
reads its `stats.txt` and writes one CSV row. The columns are explained in
`results/README.md`. Before the first run, it symlinks `topologies/*.py` into
`gem5/configs/topologies`, so that gem5 can find our topologies.

What `sweep.py` always passes to gem5:

* Garnet network, with one cache and one directory per core;
* 1 GHz tester and network clocks, so rates and latencies are in network
  cycles;
* `--inj-vnet=0`, so every packet is 1 flit;
* cycle counts converted to gem5 ticks (1 cycle = 1000 ticks).

Everything else is a gem5 default: 1-cycle routers and links, table routing
(XY on Mesh/Torus through the link weights in our topology files), and
Garnet's deadlock detector, which stops a run after 50,000 cycles without
progress. All of `sweep.py`'s options are in the main README (Parameters).

`garnet_synth.py` is gem5's `configs/example/garnet_synth_traffic.py` with
four options added: `--seed`, `--warmup-ticks` (reset statistics after a
warm-up), `--window-ticks` (dump statistics every window, so a deadlock shows
up as throughput dropping to zero), and `--dateline`. Without these options it
behaves like the original.

Raw gem5 output goes to `results/runs/<run tag>/`. The tag lists the
settings that differ from the defaults. For example,
`Ring_uniform_random_0.900_n16_c200000_w5000_win20000_s1` is a 200k-cycle run
with a 5k-cycle warm-up, 20k-cycle windows, and seed 1. A failed run also
keeps gem5's `stderr.txt`. Our runs produced about 26 GB of raw output, but
the CSVs hold everything the analysis needs.

## Our experiments

The `run_*_sweeps.sh` scripts contain the exact commands for our runs. Each
takes an optional experiment name and writes its CSVs to `$OUT_DIR` (default
`results/`). An existing CSV is never overwritten.

| Experiment | What it varies | Runs |
|---|---|---:|
| `main_sweep` | all 32 topology/pattern cells, seeds 1-3 | 3,840 |
| `neighbor_vc` | neighbor traffic at 1, 2, 8, 16 VCs | 640 |
| `deadlock_stress` | uniform traffic on Torus, Mesh, Ring; stress test at 1, 2, 4 VCs | 315 |
| `long_runs` | all cells with 100k measured cycles instead of 20k | 1,280 |
| `wire` | the two longer-wire Torus layouts (seeds 1-3, plus 16 VCs) | 2,560 |
| `vc_sweep` | all cells at 8 and 16 VCs; Mesh and Tree at 1 and 2 VCs | 3,840 |
| `cdg_stress` | Ring and Torus, the 7 non-uniform patterns; stress test at 1, 2, 4 VCs | 1,470 |
| `dateline_stress` | Ring and Torus with dateline VCs, the 3 patterns with dependency cycles | 420 |
| `dateline_sweep` | all Ring and Torus cells with dateline VCs, at 4 and 8 VCs | 1,280 |

Shared settings: 16 cores in a 4x4 grid, a 5,000-cycle warm-up, and 40 rates
from 0.025 to 1.0. Saturation sweeps measure 20,000 cycles. Stress tests run
200,000 cycles in 20,000-cycle windows, at rates 0.70 to 1.00 and seeds 1-5.
Times on our 15-core machine ranged from 3 minutes (`neighbor_vc`) to about
20 minutes (`main_sweep`, `vc_sweep`).

One more set of runs is cited in the report but not in the scripts: Ring
with 4 dateline VCs at low rates (`results/dateline_ring_low_rates.csv`). This
command reproduces it:

```bash
python3 simulation/sweep.py --dateline --topologies Ring \
    --patterns transpose bit_reverse uniform_random --vcs 4 \
    --rates 0.15 0.175 0.20 0.25 0.30 0.40 --seeds 1 2 3 --sim-cycles 200000 \
    --window-cycles 20000 --warmup-cycles 5000 --out results/rerun/dateline_ring_low_rates.csv
```

## Notes

* gem5 is deterministic for a fixed seed, so rerunning a command gives the
  same CSV rows. `--jobs` does not change results.
* A deadlocked run either ends with Garnet's detector (`status=fail`,
  `deadlock_panic=True`) or finishes with near-zero throughput. We keep both,
  and the analysis counts them as deadlocks, not as missing data.
* For more than 16 cores, set `--num-cpus` and `--mesh-rows` (e.g. 64 and 8).
  We never ran this, and the analysis scripts assume 16.
