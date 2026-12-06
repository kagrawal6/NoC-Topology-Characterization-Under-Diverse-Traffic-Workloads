# figures/

Every figure here is generated from the CSVs in `results/`; rerunning the
script overwrites it.

| Figure | Script |
|---|---|
| `report/*.pdf` (the six figures of our report) | `analysis/report_figures.py` |
| `networks.png` (the four topologies, links colored by betweenness) | `analysis/plot_networks.py` |
| `baseline_comparison.png`, `wire_latency.png`, `vc_sweep.png`, `latency_vs_load.png` | `analysis/accuracy_analysis.py` |
| `cdg.png`, `dateline.png` | `analysis/deadlock_analysis.py` |
| `prelim_results.png` | `analysis/prelim_results.py` (Milestone 1) |
| `presentation/*.png` | `analysis/presentation_figures.py` |
