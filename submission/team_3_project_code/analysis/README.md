# analysis/

The model, plus the scripts that compare it with our gem5 results. Nothing in
this folder runs gem5.

## The model (`noc_model.py`)

Standard library only. Everything is parameterized by `k`: Garnet's traffic
patterns are defined on a k x k grid of cores, so N = k² (k = 4 is 16 cores).
Topology names are `Mesh_XY`, `Torus`, `Ring`, `Tree`, `TorusUnfolded`, and
`TorusFolded`; pattern names are as in gem5 (`nm.PATTERNS`).

```python
import noc_model as nm                                   # run from analysis/

nm.routed_saturation("Mesh_XY", "transpose", 4)          # 0.333  routing-aware bound
nm.capacity_saturation("Mesh_XY", "uniform_random", 4, vcs=4)   # 0.8, NI-limited
nm.routed_latency("Torus", "uniform_random", 4, 5.03)    # 9.03 cycles at zero load
cdg = nm.channel_dependency_graph("Ring", "uniform_random", 4)
nm.find_cycle(cdg)                                       # list of channels, or None
```

How a prediction is built:

1. `traffic(pattern, k)` gives the traffic matrix `{(src, dst): rate}`. Each
   core injects 1 packet/cycle in total, so link loads come out per unit of
   offered load.
2. `build(topology, k)` gives the graph as `(adjacency, endpoints)`.
   `endpoints[i]` is the router of core i. On the Tree, cores sit on the
   leaves and the internal routers only forward traffic.
3. `garnet_routing(topology, k)` returns `route(s, d)`, the fraction of the
   s→d flow on each directed link, following Garnet's table routing (XY on
   Mesh/Torus, shortest path on Ring/Tree, with ties split evenly).
4. `link_loads(T, route)` adds up the load on each directed link. Then
   `saturation(load)` = 1 / max load (capped at 1); this is
   `routed_saturation`.
5. `capacity_saturation` caps that with the two limits we measured in
   Garnet: `injection_ceiling(vcs)` = min(1, VCs/5) at the network interface,
   and `link_capacity(L, vcs)` = min(1, VCs/(2L+2)) for an L-cycle link.
   `dateline_saturation` does the same when Ring/Torus VCs are split into
   two dateline classes.

Deadlock: `channel_dependency_graph(topology, pattern, k, dateline)` links two
channels when a packet of this traffic can hold one while waiting for the
other. A cycle (from `find_cycle`) means deadlock is possible.

For comparison, the file also has the graph-only predictors we tested against:
`path_length_bound`, `bisection_bound`, and `betweenness_saturation`. It also
has `hop_latency` and `shortest_latency`.

The 5.03-cycle NI overhead in the latency formula was fitted on our gem5
runs (`accuracy_analysis.py` prints it). The VCs/5 and VCs/(2L+2) limits hold
for Garnet with 1-cycle routers and 1-flit packets. Different router designs
need new measurements.

## `predict.py`

Prints the model's predictions for any set of topologies and patterns; see the
main README for the options and the meaning of each column.

## Reproducing our analysis

| Script | Reads | Writes |
|---|---|---|
| `prelim_results.py` | `prelim_fine.csv` (Milestone 1 sweep) | `prelim_saturation_summary.csv`, `figures/prelim_results.png` |
| `saturation_analysis.py` | main sweep, long runs, neighbor VCs, deadlock stress | `saturation_summary.csv` |
| `accuracy_analysis.py` | the above plus wire and VC sweeps | `baselines_summary.csv`, `wire_summary.csv`, `vc_summary.csv`, 4 figures |
| `deadlock_analysis.py` | stress and dateline CSVs | `cdg_summary.csv`, `dateline_summary.csv`, 2 figures |
| `report_figures.py` | summary CSVs | `figures/report/*.pdf` |
| `report_numbers.py` | summary CSVs | prints only |
| `plot_networks.py` | nothing | `figures/networks.png` |
| `presentation_figures.py` | summary CSVs | `figures/presentation/*.png` |

Run them in the order shown above (top to bottom). All CSVs are in
`results/`. Three rules from these scripts are used for every number:

* **saturation** (`prelim_results.summarize`): the first rate where latency is
  more than 3x its low-load value, or throughput is below 95% of the offered
  load;
* **deadlock in a stress run** (`saturation_analysis.collapsed`): Garnet's
  deadlock detector fired, or a 20k-cycle window fell to 10% of the run's mean
  throughput;
* **deadlock in a sweep run**: throughput below 10% of the best seen so far.

## Older scripts

These are from Milestone 1 and are kept for reference:

* `prelim_channel_load.py`: an 8x8 model-only study, which includes a
  hypercube and a flattened butterfly.
* `baseline_comparison.py`: the first version of the predictor comparison.
  `accuracy_analysis.py` replaced it.
