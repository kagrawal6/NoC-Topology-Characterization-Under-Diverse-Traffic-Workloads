# Milestone 2: Plan to Finish the Project

Working plan for the final report and presentation (first week of December 2026).
This is the shared reference for both of us: what the TA asked for, what the
existing data already shows, what is wrong in the current write-ups, what to do
next (in phases, with concrete steps), and the related work we should cite.

Written Nov 26, 2026, after a full pass over the repository, the gem5 source,
the Milestone 1 report/slides, and the literature. Numbers below come from
`results/prelim_fine.csv` and `results/saturation_summary.csv` (the Milestone 1
sweep: 4 topologies x 8 patterns x 32 rates = 1,024 runs, 16 cores, 1-flit
packets, 4 VCs, 20,000 cycles).

Status legend for checklists: `[ ]` not started, `[~]` in progress, `[x]` done.
Priority tags: **MUST** (needed for a defensible final), **SHOULD** (clearly
strengthens it), **NICE** (only if time allows).

---

## Contents

1. [TL;DR](#1-tldr)
2. [TA feedback and how we answer each point](#2-ta-feedback-and-how-we-answer-each-point)
3. [Headline result: our model vs. graph-only baselines](#3-headline-result-our-model-vs-graph-only-baselines)
4. [Corrections to what we have already written](#4-corrections-to-what-we-have-already-written)
5. [What the existing data already tells us](#5-what-the-existing-data-already-tells-us)
6. [Repository audit](#6-repository-audit)
7. [Phased plan](#7-phased-plan)
8. [Related work: what to cite and how we differ](#8-related-work-what-to-cite-and-how-we-differ)
9. [Proposed research questions for the final](#9-proposed-research-questions-for-the-final)
10. [Final report and slide outline](#10-final-report-and-slide-outline)
11. [Timeline](#11-timeline)
12. [Open decisions](#12-open-decisions)
13. [gem5 / Garnet reference notes](#13-gem5--garnet-reference-notes)

---

## 1. TL;DR

- The TA's main criticism is that we cite no prior work on graph-theoretic
  analysis or prediction of Network-on-Chip performance, which is our core claim.
  There is plenty, and it gives us a sharp way to show what is new: published
  graph metrics (betweenness, average path length, bisection) assume traffic
  spreads over **all** shortest paths or is routed optimally. On-chip routers
  use **one deterministic path** (for example, XY routing). Our model computes
  link load under the routing the hardware actually uses.
- On our existing 16-core gem5 data this matters a lot. Mean absolute error of
  the predicted saturation rate (27 cells, same set as Table II of the
  Milestone 1 report, Ring uniform-random deadlock excluded):
  - average-path-length bound (Singla et al.): **0.354**
  - bisection bound: **0.241**
  - betweenness (even split over all shortest paths): **0.172**
  - **ours, routing-aware busiest link: 0.077**
  - ours, capped at the 0.8 injection ceiling: 0.025. Phase 1 explained the cap:
    VCs / 5 at the network interface.
  - Phase 1 data (warm-up, 3 seeds, rates to 1.0): 0.356 / 0.243 / 0.174 / 0.078 /
    0.027, the same ranking. See Section 7, Phase 1 results.
- RQ1 (latency = 2.01 x hops + 4.98, R^2 = 1.000) is a calibration check, as the
  TA says. We keep it as a sanity check and add a real latency finding:
  **wire-length-aware link latency** (long wrap-around and tree links cost more
  cycles), where hop count alone can rank topologies wrongly.
- The Torus deadlock mentioned in the Milestone 1 conclusion is **not** in our
  data (Torus uniform plateaus at 0.733 throughput, no collapse). Remove the
  claim or test it properly (Phase 3).
  **Update (Phase 1):** longer runs show Torus does deadlock: every time with 1 or
  2 VCs, and in 1 of 35 runs with 4 VCs. Ring deadlocks on transpose and bit-reverse
  too, not only on uniform.
  **Update (Phase 3):** the pattern-restricted CDG predicts those cells exactly
  (4 cyclic cells deadlocked in stress tests; 13 acyclic cells never). Dateline VC
  classes make the CDG acyclic and remove the collapse; see Section 7, Phase 3.
- **Before starting Phase 2 or later, read the "What Phase N changes…" notes in
  Section 7** (Phase 1 → 2–5, Phase 2 → 3–5, Phase 3 → 4–5).
- Deadlock is the clearest case where the topology graph is blind. A different
  graph, the **channel dependency graph**, predicts it (Dally & Seitz 1987), and
  Phase 3 confirms it in gem5 and shows the dateline fix.
- Compute is not a bottleneck: the whole 1,056-run sweep takes ~20 minutes
  serially (1 to 2 s per run).

---

## 2. TA feedback and how we answer each point

TA feedback on the Milestone 1 report and presentation (verbatim):

> Only two prior studies are discussed (Bakhoda, Pande). The other references
> are tools or textbooks. There is no prior work on graph-theoretic analysis or
> prediction of NoC performance, which is this project's core claim.
>
> Prelim results: Strong figures and table, clear links to RQ1/RQ2, and good
> analysis of where the graph model fails. Clear next steps and roles.
> -1: The RQ1 fit (R^2 = 1.000) is expected by construction (identical 1-cycle
> routers and links), so it is more a sanity check than a finding. The
> conclusion mentions a Torus deadlock that the results do not report.

| TA point | Our response | Where in this plan |
|---|---|---|
| No graph-theoretic / prediction prior work | New Related Work section with 4 groups (graph and network-science topology metrics, analytical NoC models, ML/GNN prediction, theory we build on), plus a quantitative head-to-head against the graph-only metrics on our own gem5 data | Sections 3 and 8; Phase 2 |
| RQ1 R^2 = 1 is by construction | Reframe as calibration. Add a non-trivial latency experiment: per-link latency proportional to physical wire length, predicted with weighted shortest paths | Phase 2, task 2.3 |
| Torus deadlock not shown in results | Remove the claim now. Then test deadlock properly (long runs, fewer VCs) and add the channel-dependency-graph analysis that predicts which topologies can deadlock | Section 4; Phase 3 |
| (Positive) failure analysis is good | Keep it and make it the RQ3 backbone: endpoint injection limit, router contention, deadlock | Sections 5 and 9 |

---

## 3. Headline result: our model vs. graph-only baselines

### 3.1 What each predictor is

All predict the saturation injection rate (flits per node per cycle, capped at 1).
"Load" on a link = expected flits per cycle on that directed link when every node
injects at rate 1.

| Predictor | What it assumes | Formula |
|---|---|---|
| Average-path-length bound (Singla et al., NSDI 2014) | Ideal fluid routing; only total capacity and mean distance matter | total directed link capacity / (N x average hops) |
| Bisection bound | Traffic only limited by the narrowest cut | cut capacity per direction / traffic crossing that cut per direction (tightest of the standard cuts) |
| Betweenness / even split | Each flow splits evenly over **all** shortest paths (what edge betweenness, and traffic-weighted betweenness in Maqsood et al. 2017, assume) | 1 / max link load |
| **Ours: routing-aware busiest link** | Each flow follows the routing function Garnet actually uses: XY on Mesh and Torus (ties on Torus split 50/50, matching Garnet's random tie break), shortest path on Ring (ties split) and Tree (unique) | 1 / max link load |
| Ours + endpoint cap | Same, but also limited by the per-node injection ceiling of 0.8 seen identically on every topology | min(ours, 0.8) |

Reproduce with (standard library only, no venv needed):

```bash
python3 analysis/baseline_comparison.py            # reads results/saturation_summary.csv
```

### 3.2 Summary

27 cells = 4 topologies x 7 pattern columns of Table II (tornado is identical to
neighbor at 4x4, so it is merged as in the report), minus the Ring uniform-random
deadlock. This is the set that reproduces the report's "about 0.08".

| Predictor | MAE (27 cells) | Mean rel. error vs. sim (27) | MAE (31 cells, tornado kept) | Mean rel. error (31) |
|---|---|---|---|---|
| Average-path-length bound | 0.354 | 104.0% | 0.334 | 93.8% |
| Bisection bound | 0.241 | 53.0% | 0.235 | 49.4% |
| Betweenness / even split | 0.172 | 33.3% | 0.176 | 32.2% |
| **Ours (routing-aware)** | **0.077** | **12.4%** | 0.092 | 14.1% |
| Ours + 0.8 cap | 0.025 | 5.6% | 0.022 | 4.9% |

Relative error here is |pred - sim| / sim. The Milestone 1 report's "~10%" divides
by the prediction instead; both are fine as long as we say which one we use.

### 3.3 Full per-cell table

`sim` = simulated saturation from gem5. All other columns are predictions.

| Topology | Pattern | sim | path-length | bisection | betweenness | **ours** | ours + cap |
|---|---|---|---|---|---|---|---|
| Mesh | bit_complement | 0.500 | 0.750 | 0.500 | 0.323 | **0.500** | 0.500 |
| Mesh | bit_reverse | 0.350 | 1.000 | 1.000 | 0.870 | **0.333** | 0.333 |
| Mesh | bit_rotation | 0.500 | 1.000 | 1.000 | 0.750 | **0.500** | 0.500 |
| Mesh | neighbor | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Mesh | shuffle | 0.500 | 1.000 | 1.000 | 0.750 | **0.500** | 0.500 |
| Mesh | tornado | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Mesh | transpose | 0.350 | 1.000 | 1.000 | 0.769 | **0.333** | 0.333 |
| Mesh | uniform_random | 0.625 | 1.000 | 1.000 | 0.821 | **1.000** | 0.800 |
| Ring | bit_complement | 0.250 | 0.500 | 0.250 | 0.250 | **0.250** | 0.250 |
| Ring | bit_reverse | 0.300 | 0.533 | 0.500 | 0.333 | **0.333** | 0.333 |
| Ring | bit_rotation | 0.250 | 0.571 | 0.500 | 0.250 | **0.250** | 0.250 |
| Ring | neighbor | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Ring | shuffle | 0.250 | 0.571 | 0.500 | 0.250 | **0.250** | 0.250 |
| Ring | tornado | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Ring | transpose | 0.300 | 0.571 | 0.500 | 0.333 | **0.333** | 0.333 |
| Ring | uniform_random (deadlock) | 0.275 | 0.500 | 0.500 | 0.500 | **0.500** | 0.500 |
| Torus | bit_complement | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Torus | bit_reverse | 0.550 | 1.000 | 1.000 | 1.000 | **0.667** | 0.667 |
| Torus | bit_rotation | 0.625 | 1.000 | 1.000 | 0.923 | **0.667** | 0.667 |
| Torus | neighbor | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Torus | shuffle | 0.650 | 1.000 | 1.000 | 0.923 | **0.667** | 0.667 |
| Torus | tornado | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Torus | transpose | 0.600 | 1.000 | 1.000 | 1.000 | **0.667** | 0.667 |
| Torus | uniform_random | 0.750 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Tree | bit_complement | 0.125 | 0.469 | 0.125 | 0.125 | **0.125** | 0.125 |
| Tree | bit_reverse | 0.225 | 0.682 | 0.250 | 0.250 | **0.250** | 0.250 |
| Tree | bit_rotation | 0.225 | 0.625 | 0.250 | 0.250 | **0.250** | 0.250 |
| Tree | neighbor | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Tree | shuffle | 0.250 | 0.625 | 0.250 | 0.250 | **0.250** | 0.250 |
| Tree | tornado | 0.800 | 1.000 | 1.000 | 1.000 | **1.000** | 0.800 |
| Tree | transpose | 0.225 | 0.682 | 0.250 | 0.250 | **0.250** | 0.250 |
| Tree | uniform_random | 0.225 | 0.612 | 0.250 | 0.250 | **0.250** | 0.250 |

### 3.4 How to read it (talking points)

- **Where routing matters, betweenness is badly wrong.** Mesh transpose: betweenness
  says 0.769, ours says 0.333, gem5 says 0.350 (betweenness is 2.2x too optimistic).
  Mesh bit-reverse: 0.870 vs. 0.333 vs. 0.350 (2.5x). XY routing forces all
  transpose traffic through the same corner links; "spread over all shortest
  paths" hides that.
- **Betweenness can also be too pessimistic.** Mesh bit-complement: betweenness says
  0.323, ours and gem5 both say 0.500. Even splitting overloads the center links,
  which XY routing does not do.
- **Ring and Tree: betweenness = ours.** With unique shortest paths (Tree) or
  symmetric ties (Ring), routing has no freedom, so both models coincide. That is
  a useful control: the difference only appears when routing has choices.
- **Bisection and path length are upper bounds, not predictors.** They are tight
  only when the bottleneck is the bisection itself (Tree, Ring bit-complement,
  Mesh bit-complement).
- **What is left after our model** (|error| > 0.05 after the cap):
  - Mesh uniform: 0.80 (capped) vs. 0.625 sim, and Torus uniform 0.80 vs. 0.75:
    router contention (allocation and head-of-line blocking). Towles & Dally:
    "Practical systems can typically reach 60-75% of this bound."
  - Torus bit-reverse 0.667 vs. 0.55, Torus transpose 0.667 vs. 0.60: needs a
    look. Likely contention at the tie-split links (Garnet breaks ties randomly
    per packet, not exactly 50/50 per cycle). Per-link counters (task 1.5)
    would settle it.
  - Ring uniform: deadlock (Phase 3).
  - Tree: sim is consistently 0.225 vs. 0.25 predicted (one sweep step below). This
    is consistent with the "3 x T0" saturation rule triggering slightly before the
    hard limit. Report it as within one rate step.
- **Caveat on the "ours + cap" row.** 0.8 is both the observed injection ceiling and
  the end of our sweep (Section 5.3). Until we extend the sweep to 1.0 and explain
  the ceiling (task 1.1), present the capped number as provisional.
  **Update (Phase 1):** the ceiling is explained and no longer provisional. It is
  VCs / 5 at the network interface (0.2, 0.4, 0.8 for 1, 2, 4 VCs; 1.0 from 8 VCs),
  identical on all four topologies, and the sweep to 1.0 shows none of the 11 cells
  predicted at 1.0 goes past 0.8. See the Phase 1 results in Section 7.

---

## 4. Corrections to what we have already written

Fix these before anything else (Phase 0). They are factual.

Status (Nov 26): items 1, 2, 3, 5 `[x]` fixed in Phase 0. Item 4 `[ ]` (slides).
Items 6 to 9 `[ ]` apply to the final report (`Documentation/milestone 2/Milestone_2.tex`).

1. **Hop sanity check: "within about 7%" is wrong; it is within ~1%.**
   `Milestone_1.tex` line 238 currently says "They match in rank order and stay
   within about 7%". Garnet's uniform-random traffic can pick the source as its own
   destination (0 hops). Counting that (graph average x 15/16), graph vs. gem5:
   Mesh 2.500 vs. 2.494 (0.24%), Torus 2.000 vs. 1.997 (0.15%), Tree 6.125 vs. 6.105
   (0.33%), Ring 4.000 vs. 3.960 (1.01%). Suggested text:
   > They agree to within 1% once we account for uniform-random packets that are
   > addressed to their own source (0 hops), so the simulated wiring matches the graph.
   (Earlier advice in chat to change this to 7% was a mistake.)
2. **Torus deadlock claim (conclusion, line 345).** "resolve the Ring (and Torus)
   deadlock": our data shows no Torus deadlock. Drop "(and Torus)" or replace with
   Phase 3 results.
3. **Stale 5% / 5.3% numbers.** `README.md` ("~5%") and
   `Documentation/Project_Documentation.md` ("~5% mean error" in the RQ table and
   "Mean absolute error ≈ 5.3%" in the results section). The current, verified
   statement is MAE ≈ 0.08 (≈10% relative to the prediction), 27 cells, Ring deadlock
   excluded. The old 5.3% was a different subset (only predictions below 0.8, n=20).
4. **Milestone 1 slide 5, average-hops row** reads "2.67 4.27 8.53 2.13". These are
   averages that exclude self-traffic, and the Tree value is a typo: it should be
   6.53 (6.125 x 16/15). If the slides are reused, either use the self-inclusive
   values (Mesh 2.50, Ring 4.00, Tree 6.13, Torus 2.00) or fix the Tree number.
5. **"Torus handles about 1.6x more load" for bit-complement (line 316-317).** Torus
   bit-complement sim = 0.80, but that is the injection ceiling, not a Torus limit
   (prediction is 1.0). Say "at least 1.6x".
6. **Abstract is in future tense** ("We will generate... We will look into...").
   For the final, rewrite in past tense with results.
7. **RQ3 still says "(Method TBD)"** (line 160). Section 9 proposes a concrete method.
8. **Deadlock bullet wording** (line 329): "This behavior suggests a deadlock
   behavior" reads awkwardly. Suggest: "Throughput collapses from 0.25 to 0.005
   flits/node/cycle, consistent with deadlock: packets travelling both ways around
   the ring hold buffers the other direction needs."
9. **Conclusion contains the Steve / Kushal role split.** Fine for Milestone 1. The
   final report has its own required "Contributions and Lessons Learned" section, so
   move it there and update it to what each of us actually did.

---

## 5. What the existing data already tells us

All numbers from `results/prelim_fine.csv`.

### 5.1 Torus does not deadlock in our 20k-cycle runs

**Update (Phase 1, task 1.4):** in longer runs it does. Torus uniform deadlocks in
every 200k-cycle run with 1 or 2 VCs, and in 1 of 35 runs with the default 4 VCs.
See the Phase 1 results in Section 7. The 20k-cycle data below is still correct.

| Rate | Throughput | Avg latency |
|---|---|---|
| 0.700 | 0.699 | 14.24 |
| 0.725 | 0.724 | 25.97 |
| 0.750 | 0.733 | 231.02 |
| 0.775 | 0.733 | 537.88 |
| 0.800 | 0.733 | 837.30 |

Throughput plateaus at 0.733 and stays there. That is normal saturation, not
deadlock. Caveat: runs are 20,000 cycles, and Garnet's built-in deadlock panic only
fires after a VC is stuck for 50,000 cycles (`--garnet-deadlock-threshold`), so a
slow-forming deadlock could be missed. Phase 3 tests this with longer runs.

### 5.2 Ring uniform-random collapses (deadlock signature)

| Rate | Throughput | Avg latency (of delivered packets) |
|---|---|---|
| 0.250 | 0.250 | 14.61 |
| 0.275 | 0.005 | 18.12 |
| 0.300 | 0.004 | 21.09 |
| 0.400 | 0.001 | 18.48 |
| 0.800 | 0.000 | 17.32 |

Throughput drops by 50x in one step and keeps falling. Latency of the few delivered
packets stays low because only early packets get through. Our deadlock rule
(throughput < 0.1 x rate) flags this at 0.275.

### 5.3 The 0.8 ceiling is at the injection side, not in the network

Every topology hits 0.80 on neighbor traffic (and Torus on bit-complement). At that
point, the **network latency is flat** and the **source queueing latency jumps to
the same value on every topology**:

| Topology / pattern | Rate | Network latency | Queueing latency |
|---|---|---|---|
| Mesh / neighbor | 0.775 → 0.800 | 6.00 → 6.00 | 5.77 → 44.09 |
| Ring / neighbor | 0.775 → 0.800 | 6.00 → 6.00 | 5.77 → 44.09 |
| Torus / neighbor | 0.775 → 0.800 | 5.00 → 5.00 | 5.77 → 44.09 |
| Tree / neighbor | 0.775 → 0.800 | 9.00 → 9.00 | 5.77 → 44.08 |
| Torus / bit_complement | 0.775 → 0.800 | 7.00 → 7.00 | 5.77 → 44.09 |

Identical queueing across different topologies means the limit is the same piece of
hardware on every topology: the network interface (NI) and its link into the first
router. **Hypothesis to test (task 1.1):** the NI must grab a free VC at the router
input for each packet. A VC is held until its credit comes back, so the maximum
injection rate is about (number of VCs) / (VC turnaround cycles). With 4 VCs and a
~5-cycle turnaround, that gives ~0.8. If true, 2 VCs should cap near 0.4 and 8 VCs
should push the cap to 1.0 (or to the next limit). Either outcome is a clean result.

Also note: our sweep stops at 0.8, so cells with prediction 1.0 are **censored**. We
do not know whether they would saturate at 0.8, 0.85, or 1.0.

**Update (Phase 1, task 1.1): hypothesis confirmed.** Neighbor-traffic saturation is
0.2 / 0.4 / 0.8 / 1.0 / 1.0 at 1 / 2 / 4 / 8 / 16 VCs, the same on all four topologies
(Torus at 1 VC: 0.175), and peak accepted throughput is 0.2 / 0.4 / 0.8 / 0.999 / 0.999.
So Θ_NI = VCs / 5, capped at 1 flit/cycle. With rates up to 1.0, all 11 censored
cells still saturate at exactly 0.8: they are injection-limited, not network-limited.

### 5.4 Router contention gap (Mesh and Torus uniform)

Mesh uniform: throughput 0.598 at 0.600, 0.617 at 0.625, then plateaus at 0.628. Torus
uniform plateaus at 0.733. Both are below the predicted 1.0 and below the 0.8 ceiling.
This is the known gap between channel-load bounds and real routers (allocation
conflicts, head-of-line blocking, finite buffers). Towles & Dally (SPAA 2002):
"Practical systems can typically reach 60-75% of this bound." Mesh at 0.628/1.0 is
right in that band. A VC sweep (task 2.4) will show whether more buffering closes it.

### 5.5 Hop counts match the graph (see Section 4, item 1)

Uniform-random hops agree within 1% after accounting for self-addressed packets.
Zero-load latency follows T0 = 2.01 H + 4.98 with R^2 = 1.000 across all 32 cells.

---

## 6. Repository audit

### 6.1 Code and scripts

- `scripts/sweep.py`
  - Default rates stop at 0.8 (task 1.1: extend to 1.0; the CLI already accepts
    `--rates`).
  - No warm-up: stats include the cold start (task 1.2).
  - Single random seed: every run uses gem5's default seed (5489, see
    `gem5/src/base/random.cc`). No variance estimate (task 1.2).
  - Does not pass `--routing-algorithm`, so Garnet uses table routing (algorithm 0)
    with our link weights. On Mesh and Torus, X links have weight 1 and Y links
    weight 2, which produces XY routing. Document this in the report method.
  - Passes `--inj-vnet=0` (1-flit control packets). Multi-flit (vnet 2, 5-flit data
    packets) is untested.
- `analysis/prelim_results.py` (K=4) and `analysis/prelim_channel_load.py` (K=8)
  duplicate the traffic-pattern and routing code. Merge into one module
  parameterized by K (task 0.6). `analysis/baseline_comparison.py` (new, stdlib only)
  is a third copy for now. Fold it in at the same time.
- `analysis/prelim_results.py` computes the old "5.3%" metric (MAPE over predictions
  < 0.8, divided by prediction). Update it to print the MAE and relative error we
  actually report, so the script and the paper agree.
- `topologies/Ring.py` and `topologies/Torus.py` have no dateline / VC classes
  (expected; Garnet's VC allocation has no class concept, see Section 13).
- No per-link statistics are recorded. gem5 only reports network-wide totals
  (`int_link_utilization`, `avg_link_utilization`), so we cannot yet show **which**
  link saturates (task 1.5).

### 6.2 Environment and reproducibility

- System `python3` is 3.14 (Homebrew) with no numpy, pandas, networkx, or matplotlib.
  The README's `pip install ...` fails on a fresh macOS Homebrew Python
  (externally-managed environment). Add `requirements.txt` and venv instructions
  (task 0.4).
- gem5 build works with the `clang++-sdk` wrapper (`export CXX=$(pwd)/clang++-sdk`).
  Any C++ change (Phases 1 and 3) needs a rebuild:
  `cd gem5 && scons build/NULL/gem5.opt -j$(sysctl -n hw.ncpu)`.
- The `gem5` submodule shows as modified (`? gem5`) because `sweep.py` symlinks our
  topology files into `gem5/configs/topologies/`. Add `ignore = untracked` for the
  submodule in `.gitmodules`, or copy at runtime into a temp dir (task 0.5).

### 6.3 Repository hygiene

- `.DS_Store` is still tracked (and modified) even though `.gitignore` lists it.
  Run `git rm --cached .DS_Store` (and any nested ones).
- `Documentation/Milestone_1.pdf` duplicates
  `Documentation/Latex_files/Milestone_1/Milestone_1.pdf`. Keep one.
- `Documentation/Milestone 1 Presentation.pdf` has a space in the name. Rename to
  `Milestone_1_Presentation.pdf` for consistency.
- `results/runs/` is ignored (correct). Keep it that way. It was pushed by mistake once
  and removed.

### 6.4 Documents

- `Documentation/Latex_files/Milestone_1/Milestone_1.tex`: see Section 4 (items 1, 2,
  5 to 9).
- `README.md`: "~5%" claim (Section 4, item 3).
- `Documentation/Project_Documentation.md`: "~5%" and "5.3%" (Section 4, item 3). Add a
  short "Related work" pointer to Section 8 of this file once it is final.
- Milestone 1 slides: hop row (Section 4, item 4), "~5% (20 cases)" claim.

---

## 7. Phased plan

Phases are ordered by dependency, but Phases 1 to 4 have two parallel tracks:

- **Simulation track:** gem5 runs, C++ changes, rebuilds.
- **Analysis and writing track:** Python analysis, figures, report.

Both of us work on everything at the end (Phase 5).

### Phase 0: Correctness and hygiene (half a day) — `[x]` done Nov 26

What was done:

- 0.1 / 0.3: `Milestone_1.tex` hop line now says it agrees within 1% after scaling by
  15/16 for self-addressed packets; "(and Torus)" removed from the conclusion;
  bit-complement says "at least 1.6x". PDF rebuilt. Items 6 to 9 in Section 4 (tense,
  RQ3 method, deadlock wording, roles) are left for the final report, not the
  submitted Milestone 1.
- 0.2: README and `Project_Documentation.md` now say MAE ≈ 0.08 (≈10%); Torus marked
  "no deadlock seen yet"; pointer to this file added.
- 0.4: `requirements.txt` added; README setup uses a `.venv`; `.venv/` ignored. Tested
  with Python 3.14 (matplotlib 3.11.2, networkx 3.7, numpy 2.5.5, pandas 3.1.1,
  scipy 1.18.1).
- 0.5: `.DS_Store` untracked; presentation renamed to
  `Documentation/Milestone_1_Presentation.pdf`; gem5 submodule set to
  `ignore = untracked`. The two Milestone 1 PDFs are **not** duplicates:
  `Documentation/Milestone_1.pdf` is the submitted (pdfTeX) version and was kept as the
  record; `Latex_files/Milestone_1/Milestone_1.pdf` is built from the corrected source.
- 0.6: `analysis/noc_model.py` holds the shared traffic patterns (all 8), topologies,
  routing functions, link loads, and the five predictors, parameterized by k (standard
  library only). `prelim_results.py`, `prelim_channel_load.py`, and
  `baseline_comparison.py` import it. `plot_networks.py` only draws NetworkX graphs and
  was left alone. Verified: `saturation_summary.csv`, the baseline comparison output,
  and `prelim_results.png` are byte-identical to before; `prelim_channel_load.py` gained
  a `bit_rotation` column.
- 0.7: `prelim_results.py` now prints "27 cells (no tornado, no deadlock): MAE = 0.077,
  mean error relative to prediction = 10.0%, relative to simulation = 12.4%".
- Not done here: Milestone 1 slides (Section 4, item 4) are a PDF export; fix in the
  slide source if they are reused.

| # | Task | Priority | Done when |
|---|---|---|---|
| 0.1 | Fix `Milestone_1.tex` hop line back to "within 1%" with the self-traffic note (Section 4, item 1) | MUST | Text updated; PDF rebuilt (`tectonic Milestone_1.tex` in `Documentation/Latex_files/Milestone_1/`) |
| 0.2 | Replace "5%" / "5.3%" in `README.md` and `Project_Documentation.md` with "MAE ≈ 0.08 (≈10%)" | MUST | `rg "5\.3\|~5%" README.md Documentation/` returns nothing stale |
| 0.3 | Remove "(and Torus)" deadlock claim; "at least 1.6x" for bit-complement | MUST | Lines 316 and 345 fixed |
| 0.4 | Add `requirements.txt` (`numpy pandas networkx matplotlib scipy`) and README venv steps: `python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`; add `.venv/` to `.gitignore` | MUST | Fresh clone can run `analysis/prelim_results.py` |
| 0.5 | Untrack `.DS_Store`; delete the duplicate PDF; rename the presentation PDF; set `ignore = untracked` on the gem5 submodule | SHOULD | `git status` clean after a sweep |
| 0.6 | Create `analysis/noc_model.py` with one copy of: coordinates, traffic matrices (all 8 patterns), topology graphs, routing functions (XY, torus XY with ties, shortest path), link-load computation, all five predictors. Parameterize by K. Make `prelim_results.py`, `prelim_channel_load.py`, `baseline_comparison.py` import it | SHOULD | Scripts produce identical numbers to before |
| 0.7 | Update `prelim_results.py` to print MAE and relative error the way the report states them | SHOULD | Script output matches the paper |

### Phase 1: Harden the simulation method (1 to 2 days, mostly compute) — `[x]` 1.1 to 1.4 done Nov 26; 1.5 `[ ]`

| # | Task | Priority | Details |
|---|---|---|---|
| 1.1 | **Extend sweep to 1.0 and measure the injection ceiling** | MUST | Rerun all 32 (topology, pattern) cells with `--rates $(seq 0.025 0.025 1.0)`. Separately, run neighbor traffic on Mesh at `--vcs 2`, `4`, `8` to test the VC-turnaround hypothesis (Section 5.3). Add `Θ_NI` (measured ceiling) to the model: prediction = min(Θ*, Θ_NI). Report how many cells were censored before. |
| 1.2 | **Warm-up and seeds** | MUST | Copy `gem5/configs/example/garnet_synth_traffic.py` into `scripts/garnet_synth.py`. Before `m5.instantiate()`, call `m5.core.seedRandom(args.seed)` (bound in `gem5/src/python/pybind11/core.cc`, calls `Random::reseedAll`). The tester seeds per-CPU RNGs from `Random::globalSeed + id` in its constructor, so the seed must be set before instantiation. Then `m5.simulate(warmup_ticks)`, `m5.stats.reset()`, `m5.simulate(rest)`. Add `--seed` and `--warmup-cycles` to `sweep.py`. Run 3 to 5 seeds at rates within ±0.1 of each saturation point; report mean ± std of the saturation rate. |
| 1.3 | **Longer runs near saturation** | SHOULD | 100,000 cycles for rates around each saturation point to confirm the 20k-cycle saturation calls. Cost: ~5x per run, still minutes in parallel. |
| 1.4 | **Torus deadlock stress test** (feeds Phase 3) | MUST | Torus uniform, rates 0.7 to 1.0, 200,000 cycles, `--vcs 4`, `2`, `1`. Record throughput over time if possible (or compare 50k vs. 200k runs). Outcome: either "no deadlock observed in N runs" or a reproducible collapse. |
| 1.5 | **Per-link flit counters** | NICE | In `GarnetNetwork::collateStats()` (`gem5/src/mem/ruby/network/garnet/GarnetNetwork.cc`), each link's `getLinkUtilization()` is summed into totals. Add a `statistics::Vector` indexed by link (or print `name()` + count with `inform()` as a quick hack). Map link ids to router pairs via `config.ini` (`int_links*.src_node` / `dst_node`). Lets us show the predicted bottleneck link is the measured busiest one. Needs a gem5 rebuild. |

#### Phase 1 tooling (what changed and how it was checked)

- `scripts/garnet_synth.py`: copy of gem5's `configs/example/garnet_synth_traffic.py`
  (BSD header kept) with three new options:
  - `--seed N` calls `seedRandom(N)` before `m5.instantiate()` (tester RNGs are seeded
    in their constructors) and `srand(N)` after it. Garnet's routing tie-breaks in
    `RoutingUnit::lookupRoutingTable` use libc `rand()`, which gem5 never seeds, so
    without `srand` the Torus runs would not change with the seed.
  - `--warmup-ticks T` simulates T ticks, then `m5.stats.reset()`.
  - `--window-ticks W` dumps and resets stats every W ticks (throughput over time).
- `scripts/sweep.py`:
  - Uses the wrapper.
  - New options: `--seeds`, `--warmup-cycles` (total simulated = warm-up + `--sim-cycles`),
    `--window-cycles`, `--force`, `--dump-config`.
  - Refuses to overwrite an existing `--out` CSV unless `--force` is given.
  - Run directories get suffixes for every non-default setting (`_vc2`, `_c200000`,
    `_w5000`, `_win20000`, `_s3`), so Milestone 1 runs are never overwritten. Runs at
    Milestone 1 settings keep their old names.
  - gem5's config.ini/config.json (2.2 MB per run) are skipped unless `--dump-config`
    is given.
  - New CSV columns come after the old ones: `vcs`, `sim_cycles`, `warmup_cycles`,
    `seed`, `injection_accepted` (packets injected / core / cycle), `deadlock_panic`,
    `windows`, `min_window_throughput`, `last_window_throughput`.
  - gem5 omits a zero packet count from stats.txt, so a missing count reads as 0.
- Checks done:
  - With no new options, the wrapper output is identical to the original script.
  - 96 points (all 32 cells at rates 0.1 / 0.4 / 0.8) reproduce the Milestone 1 rows in
    `results/prelim_fine.csv` exactly, every column.
  - Seed 5489 equals the default on Mesh but not on Torus (expected: `srand` changes
    tie-breaks). The same seed twice gives identical stats; different seeds differ
    slightly.
  - Warm-up gives exactly 20,000 measured cycles.
  - Windows produce one stats block per window.
- `deadlock_panic` comes from Garnet's NI check (`NetworkInterface.cc` line 485): it
  panics when an NI finds no free VC for 50,000 consecutive tries. A saturated but
  live network keeps freeing VCs, so this does not fire on long source queues (Torus
  at rate 1.0 ran 100k cycles without it). A panicked run aborts before the final
  stats dump; `phase1_analysis.py` counts it as throughput 0.
- `scripts/phase1_sweeps.sh` runs every Phase 1 sweep (about 45 minutes on 15 cores,
  6,075 runs). `analysis/phase1_analysis.py` prints the tables below and writes
  `results/phase1_saturation_summary.csv`.

#### Phase 1 results

Data: `results/phase1_main.csv` (32 cells x 40 rates 0.025 to 1.0 x seeds 1 to 3,
5k-cycle warm-up, 20k measured), `results/phase1_vc_neighbor_vc{1,2,8,16}.csv`,
`results/phase1_deadlock_vc{4,2,1}.csv`, `results/phase1_long100k.csv`.

- **1.2 Warm-up and seeds barely matter.**
  - 30 of 32 cells give the same saturation rate on all 3 seeds. The other two (Torus
    bit-reverse, Tree uniform) vary by one rate step (0.025).
  - The 3-seed mean differs from Milestone 1 in 4 cells, each by at most one step:
    Ring uniform 0.275 → 0.250, Torus bit-reverse 0.550 → 0.533, Torus transpose
    0.600 → 0.575, Tree uniform 0.225 → 0.217.
  - Milestone 1 conclusions stand.
- **1.1 Injection ceiling = VCs / 5** (details in Section 5.3).
  - All 11 cells predicted at 1.0 still saturate at exactly 0.8 with rates up to 1.0.
  - So min(Θ*, Θ_NI) with Θ_NI = VCs / 5 is a measured hardware constant, not a fit.
- **Baseline comparison on the Phase 1 data** (`python3 analysis/baseline_comparison.py
  results/phase1_saturation_summary.csv`). Same ranking as Section 3:

  | Predictor | MAE, 27 cells (rel. err.) | MAE, 31 cells (rel. err.) |
  |---|---|---|
  | Path-length bound | 0.356 (104.9%) | 0.336 (94.6%) |
  | Bisection bound | 0.243 (53.6%) | 0.237 (49.9%) |
  | Betweenness | 0.174 (33.9%) | 0.177 (32.8%) |
  | Ours (routing-aware) | 0.078 (12.9%) | 0.094 (14.5%) |
  | Ours + Θ_NI = 0.8 | 0.027 (6.1%) | 0.023 (5.3%) |

  The 27 cells exclude tornado and Ring uniform. Relative error is relative to the
  simulation.
- **1.3 100k measured cycles confirm the 20k calls.**
  - 31 of 32 cells give the same saturation rate (seed 1). Torus uniform is one step
    lower (0.725 vs. 0.750).
  - New: Ring transpose and Ring bit-reverse **deadlock** in the 100k runs at every
    rate from their saturation point (0.30) up. The deadlock panic fired in all 29 runs
    per cell.
  - At 20k cycles those cells only looked saturated. Ring uniform also deadlocks
    (0.25 and up).
  - So Ring deadlock is not limited to uniform traffic. Phase 3 should predict it from
    the channel dependency graph.
- **1.4 Deadlock stress test** (uniform, rates 0.70 to 1.00 in steps of 0.05, 5 seeds,
  200k measured cycles, 20k-cycle windows; 35 runs per row):

  | Topology | 4 VCs | 2 VCs | 1 VC |
  |---|---|---|---|
  | Torus (under test) | 1 / 35 deadlocked | 35 / 35 (panic) | 35 / 35 (panic) |
  | Ring (positive control) | 35 / 35 (panic) | 35 / 35 | 35 / 35 |
  | Mesh XY (negative control) | 0 / 35, throughput 0.629 | 0 / 35, 0.305 | 0 / 35, 0.129 |

  - The single 4-VC Torus deadlock was at rate 0.95, seed 3. Throughput was a steady
    0.734 for 8 windows (160k cycles), fell in window 9, and was zero in window 10.
  - It formed too late for the 50k-cycle panic in that run. Re-running the same point
    for 300k cycles (deterministic) hits Garnet's panic "Possible network deadlock in
    vnet: 0" at cycle ~231k.
  - Conclusion for the report: Torus with Garnet's default 4 VCs and no dateline can
    deadlock, but rarely. The other 34 of 35 high-load runs stayed live at 0.734 for
    200k cycles. With fewer VCs, it deadlocks every time.
  - Mesh with XY routing never deadlocks, as theory says.
  - This replaces "no Torus deadlock seen yet".
- Not done: 1.5 per-link counters (NICE; needs a C++ change and a gem5 rebuild).
- Disk: `results/runs/` is now ~8.8 GB (gitignored). Only the CSVs are tracked.

#### What Phase 1 changes for Phases 2 to 5 (read before starting them)

Two quick follow-up checks were run for this list (scratch outputs in
`results/runs/_checks/`, not in tracked CSVs; rerun properly before quoting in the report):

- **Pattern-restricted channel dependency graph** (CDG). Built from the routed
  paths of each pattern only, with both directions included where Garnet breaks
  ties randomly.
- **Link-latency test**: Mesh, 4 VCs, seed 1, 5k warm-up, `--link-latency` 1 / 2 / 3.

1. **Choose one dataset of record and regenerate everything from it.** `[~]` Phase 2
   uses the Phase 1 data. Sections 1 and 3 of this file and `prelim_results.png`
   still show Milestone 1 numbers.
   - The TL;DR, Section 3 tables, `figures/prelim_results.png`, and the default input
     of `baseline_comparison.py` all still use the Milestone 1 sweep (no warm-up, one
     seed, rates to 0.8).
   - The final report's method will say "5k warm-up, 3 seeds, rates to 1.0", so its
     numbers must come from `results/phase1_saturation_summary.csv`.
   - Numbers move a little: our model's MAE goes from 0.077 to 0.078 on 27 cells.
     Some saturation values become seed means that are off the rate grid, e.g. Torus
     bit-reverse 0.533. Decide whether to report the mean or the median over seeds
     (Section 12).
   - `prelim_results.py` hard-codes `MAX_RATE = 0.8` and a "32 injection rates" title.
     Task 2.1 should read the Phase 1 summary and plot to 1.0.
2. **Two cells in the 27-cell evaluation set deadlock in long runs.** `[~]` Phase 2
   reports both sets (27 and 25); the choice for the report is still open.
   - Ring transpose and Ring bit-reverse deadlock at 0.30 in 100k-cycle runs. That is
     their measured saturation and below the predicted 0.333.
   - So part of their 0.033 error may be deadlock onset rather than bandwidth, the same
     reason Ring uniform is excluded.
   - Choose a rule and state it, e.g. "exclude a cell if, in long runs, it deadlocks at
     or below its measured saturation".
   - The conclusions don't depend on the choice. With the rule (25 cells):

     | Predictor | MAE, 25 cells (rel. err.) |
     |---|---|
     | Path-length bound | 0.364 (106.5%) |
     | Bisection bound | 0.246 (52.6%) |
     | Betweenness | 0.185 (35.7%) |
     | Ours | 0.082 (13.1%) |
     | Ours + Θ_NI | 0.026 (5.7%) |

     Without the rule (27 cells): 0.078 for ours and 0.027 for ours + Θ_NI.
3. **Deadlock depends on run length, so always state the run length.**
   - Ring transpose and bit-reverse only looked saturated at 20k cycles. The 4-VC
     Torus deadlock formed after ~176k cycles.
   - "No deadlock in 20k-cycle runs" is not evidence of deadlock freedom.
   - Practical rules for every later sweep that touches Ring or Torus at or above
     saturation (2.4, 3.3, 4.1):
     - Use `--window-cycles`. A run that hits Garnet's panic aborts without its final
       stats dump, so without windows nothing is left.
     - In the analysis, count `deadlock_panic` runs as throughput 0, as
       `phase1_analysis.py` does. `prelim_results.summarize()` alone does not, and it
       would silently score those cells as "never saturated" (this happened once,
       during the Phase 1 analysis).
   - Section 13's deadlock note is updated accordingly.
4. **Task 3.1: compute the CDG per traffic pattern, not just per topology.**
   - A topology-level CDG says only "Ring and Torus can deadlock". The pattern-restricted
     CDG predicts exactly which runs deadlocked:

     | | Cyclic (can deadlock) | Acyclic |
     |---|---|---|
     | Ring | uniform, transpose, bit-reverse | bit-complement, bit-rotation, shuffle, tornado, neighbor |
     | Torus | uniform | the other 7 |

   - Ring matches the 100k runs exactly: the three cyclic patterns deadlocked; none of
     the five acyclic ones did, over 40 rates each.
   - For Torus, only uniform was stress-tested. The CDG makes a testable prediction:
     Torus transpose, bit-reverse and shuffle at high load with 1 or 2 VCs should
     **not** deadlock, while uniform deadlocks in 35 of 35 runs there. That is about
     105 runs of the Phase 1 deadlock setup. Add this as part of 3.2.
   - This is a strong graph-based result for RQ3: a graph derived from topology +
     routing + traffic predicts deadlock, which the topology graph cannot.
   - Caveat: an acyclic pattern CDG guarantees no deadlock only if no other traffic
     shares the network. Mixed traffic would use the union of the dependencies.
5. **Task 3.2 is answered.** Torus with 4 VCs and no dateline deadlocks rarely (1 of 35
   runs); with 1 or 2 VCs it deadlocks every time. Report the rate as an observation
   (1 in 35 runs of 200k cycles at rates 0.70 to 1.00), not a probability estimate.
6. **Task 3.3 (dateline) interacts with the injection ceiling.**
   - **Superseded by Phase 3:** the shipped patch leaves NI injection unrestricted
     (classes on router-to-router links only), so Θ_NI stays VCs / 5. Per-class
     capacity on internal links still applies (Phase 2 note 2, Phase 3 results).
   - Original sketch (history only): splitting injection into class 0 would halve
     Θ_NI (0.4 at 4 VCs) and would require comparing at equal VCs per class.
7. **Task 2.3 (wire-length latency) will also change throughput, not just latency.**
   - Garnet holds a VC until its credit returns, so a longer link means a longer credit
     round trip and fewer packets per VC per cycle. Measured on Mesh with 1-flit packets
     and 4 VCs:

     | Link latency L | Neighbor saturation (NI-limited) | Bit-complement saturation (internal-link limited) | Low-load latency (bit-complement) |
     |---|---|---|---|
     | 1 | 0.800 = 4/5 | 0.500 | 13.1 |
     | 2 | 0.571 = 4/7 | 0.333 | 19.2 |
     | 3 | 0.445 ≈ 4/9 | 0.250 | 25.3 |

   - So Θ_NI = VCs / (2L + 3). Internal link capacity is min(1, VCs / (2L + 2)): 1,
     0.667 and 0.5, divided by bit-complement's busiest-link load of 2.
   - At L = 1 (all our data so far) internal links run at full rate, which is why the
     uncapped 1/γ_max model worked.
   - In 2.3, a 3-tile Torus wrap link or a long Tree link would lose bandwidth as well
     as adding cycles.
   - Plan: extend the model to per-link capacity, saturation = min over links of
     c_l / γ_l with c_l = min(1, VCs / (2 L_l + 2)), and Θ_NI = VCs / (2 L_ext + 3).
     This is a natural graph extension (edge weights become latencies and capacities).
     Check it once against a run with enough VCs (e.g. 16) to remove the effect.
   - Also: `--link-latency` is one global value. Per-link latencies need edits to our
     `topologies/*.py` (`latency=` per link). Mesh uses gem5's built-in `Mesh_XY`, but
     its links are all one tile, so it can stay as is.
   - Also check `--router-latency`, which probably enters the round trip too (untested).
8. **Task 2.4 (VC sweep) should include the ceiling.**
   - Θ_NI moves with VCs (0.2 / 0.4 / 0.8 / 1.0 for 1 / 2 / 4 / ≥ 8 VCs), so compare
     against min(Θ*, VCs / 5), not min(Θ*, 0.8).
   - The Phase 1 Mesh controls already give the uniform plateau: 0.129 / 0.305 / 0.629
     at 1 / 2 / 4 VCs.
   - Running all 32 cells at 8 and 16 VCs (~2,560 runs, ~20 min) removes the ceiling.
     That makes the 11 cells predicted at 1.0 informative for the first time and tests
     the uncapped model directly.
9. **Packet size is part of the ceiling.**
   - Everything so far uses 1-flit packets (`--inj-vnet=0`), so every packet needs its
     own VC turnaround.
   - With 5-flit packets (`--inj-vnet=2`), a VC carries 5 flits per allocation, so
     VCs / (2L + 3) is not expected to hold as is.
   - State this in Limitations (5.4), or run one neighbor sweep at `--inj-vnet=2` if
     there is time.
10. **Task 4.1 (64 cores): budget for deadlocks and longer runs.**
    - The pattern-restricted CDG must be recomputed at 8x8; tornado differs from
      neighbor there.
    - Use windows and panic handling for Ring-64 and Torus 8x8.
    - Expect each run to take several times longer (64 NIs; Tree has 127 routers).
      Size the rate grid accordingly, e.g. 0.025 steps only near the predicted
      saturation.
11. **Small method details for the report (5.2).**
    - The tester injects when a random integer in 0..1000 is below λ·1000, so the
      offered rate is λ·1000/1001 (0.1% low).
    - Garnet's routing tie-breaks use libc `rand()`, so the seed must also be applied
      with `srand()`; `garnet_synth.py` does this.
    - Saturation is resolved to one rate step (0.025). The 100k-cycle runs move one
      cell by one step (Torus uniform 0.750 → 0.725).

### Phase 2: Core contribution, answering the TA (about 2 days) — `[x]` 2.1 to 2.5 done Nov 27

| # | Task | Priority | Details |
|---|---|---|---|
| 2.1 | **Baseline comparison as the headline result** | MUST | Section 3 numbers, regenerated after Phase 1 data. Figure: predicted vs. simulated scatter with one panel per predictor (or one plot, colors per predictor), y = x line. Table: MAE / relative error per predictor. Highlight Mesh transpose and bit-reverse. **Phase 1 notes 1 to 2:** use `results/phase1_saturation_summary.csv` and decide on the Ring transpose/bit-reverse rule. |
| 2.2 | **Rank correlation of graph metrics with saturation** | MUST | For each metric (average hops, diameter, bisection width, algebraic connectivity λ2, max edge betweenness, path-length bound, routing-aware max load), compute Spearman correlation with simulated saturation across all cells; also "does the metric pick the same best topology per pattern as gem5?" (count of 7 or 8 patterns). This is the quantitative answer to "which structural properties matter". |
| 2.3 | **RQ1 reframed + wire-length experiment** | MUST | Keep T0 = 2.01H + 4.98 as calibration ("router + link = 2 cycles per hop, ~5 cycles NI overhead"). New experiment: set each IntLink's `latency` proportional to physical length in our topology files. Torus wrap links span 3 tiles in a 4x4 (or use a folded torus where every link spans 2 tiles); Tree links double in length per level going up (H-tree layout); Mesh and Ring links span 1 tile (Ring laid out as a snake, with one long closing link, or folded). Predict T0 with weighted shortest paths (NetworkX `weight=`), compare with gem5. Question it answers: does the Torus's hop advantage survive realistic wires? **Phase 1 note 7:** longer links also cut throughput (VC credit round trip), so predict saturation with per-link capacity too. |
| 2.4 | **Explain the contention gap** | SHOULD | Mesh and Torus uniform at `--vcs 2, 4, 8` (and maybe `--router-latency 2`). Plot sim / Θ* ratio vs. VCs. Cite Towles & Dally's 60-75%. **Phase 1 note 8:** compare against min(Θ*, VCs / 5); run all 32 cells at 8 and 16 VCs. |
| 2.5 | **Latency-vs-load prediction** | NICE | Per-link queue model: each link with utilization ρ = γ λ adds a waiting time (M/D/1: ρ / (2(1-ρ))). Sum along the routed path, add T0. Compare curves with gem5 below saturation. Cite Ogras 2010 and Kiasari 2013 as the full versions of this idea. |

#### Phase 2 tooling (what changed and how it was checked)

- `topologies/Torus.py`: link latency now comes from an `int_latency(options, span)`
  hook, where `span` is the tiles a link covers when the torus is drawn flat (1, or
  k - 1 for wraparound). The base class returns `--link-latency` for every link, as
  before.
  - Verified: 24 Milestone 1 Torus rows and 16 Phase 1 Torus rows (seed 2, warm-up)
    reproduce exactly, every column.
- New wire-length layouts, both subclasses of `Torus`, with routing and weights
  unchanged and NI links kept at 1 cycle:
  - `topologies/TorusUnfolded.py`: wraparound links take 3 cycles.
  - `topologies/TorusFolded.py`: every router-to-router link takes 2 cycles.
  - Verified in gem5's config.ini: 48 links at 1 cycle and 16 at 3 (unfolded); 64 at
    2 (folded); all 32 NI links at 1.
- `scripts/sweep.py`: the two layouts get `--mesh-rows` like Mesh and Torus.
- `analysis/noc_model.py`: new functions, all with existing outputs unchanged
  (`baseline_comparison.py` output identical):
  - `link_latency`: per-link wire cycles for each layout.
  - `link_capacity` = min(1, VCs / (2L + 2)).
  - `injection_ceiling` = min(1, VCs / (2L_ext + 3)).
  - `capacity_saturation` = min(Θ_NI, min over links of capacity / load). With
    1-cycle links and 4 VCs it equals min(routed, 0.8) on all 32 cells, checked.
  - Zero-load latency predictors: `routed_latency` (ours: routed paths + wire
    cycles), `shortest_latency` (lowest-latency paths, routing-agnostic), and
    `hop_latency` (hop count only).
- `analysis/prelim_results.py` `summarize()`: the deadlock rule is now "throughput
  below 10% of the best throughput already reached", instead of "below 10% of the
  offered rate".
  - The old rule flagged Tree at 1 to 2 VCs as deadlocked: it saturates near 0.05,
    which is under 10% of any offered rate above 0.5, but a tree cannot deadlock.
  - Verified: `saturation_summary.csv` and `phase1_saturation_summary.csv` are
    unchanged.
- `scripts/phase2_sweeps.sh`: 6,400 runs, about 35 minutes, all at 5k warm-up and
  20k measured cycles, rates 0.025 to 1.0:
  - wire layouts: 3 seeds (`phase2_wire.csv`), plus 16 VCs with seed 1
    (`phase2_wire_vc16.csv`);
  - all 32 cells at 8 and 16 VCs (`phase2_vc8.csv`, `phase2_vc16.csv`);
  - Mesh and Tree at 1 and 2 VCs (`phase2_vc1.csv`, `phase2_vc2.csv`).
  - All runs succeeded.
- `analysis/phase2_analysis.py` prints every table below and writes the figures and
  `results/phase2_{baselines,wire_summary,vc_summary}.csv`.

#### Phase 2 results

Decisions applied (Section 12, recommended options):

- Phase 1 data is the dataset of record.
- Both evaluation sets are reported: 27 cells, and 25 without Ring transpose and
  bit-reverse.
- Both torus layouts are simulated.
- Per-link capacity is modeled, with a 16-VC check.

**2.1 Headline: graph-only baselines vs. ours** (`figures/baseline_comparison.png`).

| Predictor | MAE, 27 cells (rel. err.) | MAE, 25 cells (rel. err.) |
|---|---|---|
| Path-length bound | 0.356 (104.9%) | 0.364 (106.5%) |
| Bisection bound | 0.243 (53.6%) | 0.246 (52.5%) |
| Betweenness (all shortest paths) | 0.174 (33.9%) | 0.185 (35.7%) |
| Ours: routed busiest link | 0.078 (12.9%) | 0.082 (13.1%) |
| Ours + injection ceiling | 0.027 (6.1%) | 0.026 (5.7%) |

![Baseline comparison](../figures/baseline_comparison.png)

**2.2 Which structural properties matter.** Spearman correlation is computed over the
27 cells. "Pairs" counts topology pairs within a pattern (neighbor and tornado
excluded) that gem5 separates by more than half a rate step: 35 pairs.

| Metric | Input | Spearman | Pairs right / tied / inverted |
|---|---|---|---|
| Average hops | topology + pattern | 0.88 | 32 / 3 / 0 |
| Diameter | topology | 0.67 | 30 / 5 / 0 |
| Bisection width | topology | 0.70 | 35 / 0 / 0 |
| Algebraic connectivity λ2 | topology | 0.70 | 35 / 0 / 0 |
| Max edge betweenness (topology only) | topology | 0.70 | 35 / 0 / 0 |
| Path-length bound | topology + pattern | 0.81 | 26 / 5 / 4 |
| Bisection bound | topology + pattern | 0.88 | 30 / 5 / 0 |
| Betweenness saturation | topology + pattern | 0.94 | 34 / 1 / 0 |
| **Ours (routed, ± ceiling)** | topology + routing + pattern | **0.98** | 31 / 4 / 0 |

How to read it honestly:

- **Values.** Ours predicts saturation values best: highest Spearman and lowest MAE.
- **Ranking at 16 cores is easy.** gem5 ranks Torus > Mesh > Ring > Tree on almost every
  pattern, so any per-topology score with that order (bisection width, λ2) orders all
  35 pairs correctly. It does so without knowing the pattern, and it cannot predict a
  single saturation value.
- **Our 4 misses are predicted ties, never inversions:**
  - Mesh vs. Torus, uniform: both bandwidth-sufficient; gem5 separates them by
    contention.
  - Mesh vs. Ring, transpose and bit-reverse: both predicted 0.333; Ring's 0.30 comes
    from its late deadlock (Phase 1 note 2).
  - Ring vs. Tree, bit-rotation: Tree's usual one-step offset.
- The best-topology test (does the metric's top pick match gem5's) cannot separate the
  metrics here (Torus wins nearly everything), so it is reported only in the script
  output.
- Suggested report wording: "topology-level metrics rank these four topologies
  correctly but cannot predict how much load a given workload sustains; routing-aware
  load predicts the value."
- The 64-core runs (4.1) are where rankings can change (e.g. 8x8 Mesh transpose vs.
  Ring).

**2.3 Wire-length experiment** (`figures/wire_latency.png`). One tile of wire = one
link cycle. At 16 cores only the torus has long wires: a ring can be laid out as a
loop through all tiles, and an H-tree over 4x4 needs at most one tile per link.

- **Zero-load latency on the 16 wire-variant cells.** The overhead (5.03 cycles: NI
  plus NI links) is calibrated on the 32 one-cycle cells and not refit.
  - Hop count only: MAE 1.29 cycles (max 2.0).
  - Lowest-latency paths: MAE 0.17 (max 0.50). It assumes packets avoid the slow
    wraparound links; Garnet routes by hops and does not.
  - **Ours, routed paths + wire cycles: MAE 0.019 (max 0.037).** This is the
    non-trivial RQ1 result the TA asked for.
- **The torus hop advantage does not survive wires.** Uniform zero-load latency:

  | Topology | Cycles |
  |---|---|
  | Torus | 9.02 |
  | Mesh | 10.03 |
  | Torus, unfolded | 10.03 (ties Mesh) |
  | Torus, folded | 11.02 (worse than Mesh) |
  | Ring | 13.09 |
  | Tree | 17.33 |

- **Long links also cut bandwidth** (Phase 1 note 7). On the 16 wire-variant cells:
  - Wire-unaware model (Torus predictions): MAE 0.204.
  - **Per-link capacity model: MAE 0.030.** Examples: unfolded Torus transpose sim
    0.317 vs. 0.333 predicted (0.667 without wires); folded Torus shuffle 0.450 vs.
    0.444.
  - 16-VC check, where the credit round trip no longer limits any link: MAE 0.045.
    The remaining error is the usual contention, e.g. Torus bit-reverse 0.525 vs.
    0.667.
- Takeaway for the report: wire length changes both latency and throughput. A graph
  with edge latencies and edge capacities, combined with the actual routing,
  predicts both.

**2.4 VC sweep and the contention gap** (`figures/vc_sweep.png`).

| VCs | Cells evaluated | MAE, ours(VCs) | MAE, fixed min(Θ*, 0.8) |
|---|---|---|---|
| 1 | 14 (Mesh, Tree) | 0.014 | 0.321 |
| 2 | 14 (Mesh, Tree) | 0.011 | 0.219 |
| 4 | 27 | 0.026 | 0.026 |
| 8 | 27 | 0.030 | 0.058 |
| 16 | 27 | 0.029 | 0.056 |

- Ours(VCs) is min(VCs/5, min over links of min(1, VCs/4) / load). It holds from 1 to
  16 VCs, which confirms link capacity = VCs / (2L + 2) at L = 1: 0.25 and 0.5 at 1
  and 2 VCs.
- From 8 VCs the ceiling disappears and the 11 cells predicted at 1.0 (neighbor,
  tornado, Torus bit-complement) reach 1.0.
- **Contention gap (simulated / Θ*), uniform random:**

  | Topology | 4 VCs | 8 VCs | 16 VCs |
  |---|---|---|---|
  | Mesh | 0.625 | 0.70 | 0.75 |
  | Torus | 0.75 | 0.875 | 0.875 |
  | Tree | 0.90 | 0.90 | 0.90 |

  - More buffering narrows the gap but does not close it, consistent with Towles &
    Dally's "60-75% of the bound" for Mesh. Mesh and Torus uniform are the largest
    remaining errors.
  - Tree stays one step below 0.25 at every VC count, so that offset is not buffering.
- **Ring uniform still deadlocks with more VCs.** The onset moves from 0.25 (4 VCs) to
  0.35 (8) and 0.375 (16), in 20k-cycle runs. More VCs delay deadlock; only breaking
  the cycle (dateline, 3.3) removes it.

**2.5 Latency vs. load** (NICE; `figures/latency_vs_load.png`). The model is T0 plus
M/D/1 waiting at each routed link (service time 1 / capacity) and at the NI.

| Cell | Mean / max error, rates up to 0.9 × saturation |
|---|---|
| Tree uniform | 2.2% / 3.9% |
| Mesh uniform | 3.0% / 5.1% |
| Torus uniform | 3.7% / 7.4% |
| Ring bit-complement | 8.1% / 20.6% |
| Mesh transpose | 9.4% / 28.9% |
| Torus shuffle | 9.9% / 27.9% |

- It overestimates on permutation patterns: each source sends to a single destination,
  which is smoother than the Poisson arrivals M/D/1 assumes.
- It underestimates the final rise just before saturation (head-of-line blocking).
- Present it as a first-order curve, with Ogras 2010 / Kiasari 2013 as the full
  models.

**Report figures produced:** `baseline_comparison.png` (RQ2 headline),
`wire_latency.png` (RQ1), `vc_sweep.png` (RQ3: ceiling and contention),
`latency_vs_load.png` (optional).

#### What Phase 2 changes for Phases 3 to 5 (read before starting them)

Two quick checks were run for this list (scratch outputs in `results/runs/_checks/`, not
in tracked CSVs; rerun properly before quoting in the report):

- **Router-latency test**: Mesh, 4 VCs, seed 1, `--router-latency` 1 / 2 / 3.
- **Rate-grid check** on `results/phase2_baselines.csv`.

1. **The capacity formulas depend on router latency too. Generalize them before
   using any non-default router.**

   | Router latency R | Neighbor peak (NI-limited) | Bit-complement peak (link-limited, load 2) | Bit-complement zero-load latency |
   |---|---|---|---|
   | 1 | 0.800 = 4/5 | 0.500 (link capacity 1) | 13.1 |
   | 2 | 0.667 = 4/6 | 0.400 (link capacity 0.8 = 4/5) | 18.2 |
   | 3 | 0.571 = 4/7 | 0.333 (link capacity 0.667 = 4/6) | 23.2 |

   - Together with the link-latency test (Phase 1 note 7):
     - Link capacity = min(1, VCs / (2L + R + 1)).
     - Θ_NI = min(1, VCs / (2L_ext + R + 2)).
     - Both reduce to the formulas in `noc_model.py` (2L + 2 and 2L + 3) at R = 1.
   - Zero-load latency: each extra router cycle added 5 cycles for 4 hops, so the
     source router counts too. With R ≠ 1, the overhead constant must become
     (calibrated NI part) + R instead of a fixed 5.03.
   - To do `[ ]`: add a `router_latency` argument (default 1, so outputs are unchanged)
     to `link_capacity`, `injection_ceiling`, `capacity_saturation`, and the latency
     predictors. Rerun the two Phase 1/2 checks properly if the report states the
     general formula.
   - Report wording: the round trip is flit link + router + credit link + about one
     cycle of buffer turnaround. Present it as measured in Garnet, not derived from
     the source.
2. **Task 3.3 (dateline): the class split also halves internal link capacity, not just
   the NI ceiling** (extends Phase 1 note 6).
   - A packet can only use its own class's VCs, so at 4 VCs (2 per class) each class
     gets at most 2 / (2L + R + 1) = 0.5 flits/cycle per link at L = R = 1.
   - Before the dateline almost all packets are in class 0, so those links are
     effectively capped at 0.5.
   - Model prediction for a 4-VC dateline Ring: uniform ≤ min(Θ_NI = 0.4, 0.5 / 2)
     = 0.25 (Ring uniform load is 2 on the busiest link). That is no better than the
     current deadlock point, so a 4-VC dateline run would look like a failure even
     though it removes the deadlock.
   - **Run the dateline at 8 VCs** (4 per class: link capacity 1, Θ_NI 0.8). Compare it
     with the no-dateline 8-VC baseline from Phase 2, where Ring uniform deadlocks at
     0.35, predicted Θ = 0.5.
   - Model it with per-class capacity, so `capacity_saturation` needs a class-aware
     variant: links before the dateline at VCs/2.
3. **Task 3.1/3.2: deadlock checks of low-capacity networks need the new collapse rule.**
   - `phase1_analysis.deadlock_stress()` still marks a run "collapsed" when a window's
     throughput falls below 10% of the offered rate. That is the same flaw fixed in
     `summarize()` in Phase 2.
   - A dateline test at 2 VCs (Θ_NI 0.2, link capacity 0.25 per class) offered 0.7 to
     1.0 sits close to that line.
   - To do `[ ]`: change it to "a window below 10% of the run's best window, or a
     deadlock panic" before running Phase 3 stress tests. This doesn't affect the
     Phase 1 conclusions: every flagged run also panicked or went to exactly zero.
4. **Task 4.1 (64 cores): code assumes 16 cores in places.**
   - `prelim_results.summarize()` computes `predicted_saturation` with the
     module-level `K = 4`, and `phase1_analysis.py` / `phase2_analysis.py` also fix
     `K = 4`. On 64-core data they would silently compare against 16-core
     predictions.
   - To do `[ ]`: pass `k` explicitly, e.g. `summarize(df, k)`, before analyzing
     `--num-cpus 64` runs.
   - `noc_model.py` is already parameterized by `k`. Run tags include `_n64`, so data
     does not collide.
   - `sweep.py` needs `--num-cpus 64 --mesh-rows 8`. Tree requires a power of two
     (64 is fine).
5. **Task 4.1 with wires: at 64 cores Tree also gets long links, and the unfolded
   torus gets very long ones.**
   - H-tree on 8x8: link lengths 0.5, 0.5, 1, 1, 2, 2 tiles going up, so the top two
     levels are 2-cycle links.
   - Unfolded 8x8 torus: wraparound links take 7 cycles, so link capacity at 4 VCs is
     4 / 16 = 0.25.
   - Ring can still be a 1-tile loop.
   - To do if 4.1 includes wires `[ ]`:
     - give `topologies/Tree.py` the same `int_latency` hook as `Torus.py`;
     - add the H-tree lengths to `noc_model.link_latency`. The Tree layout must map
       heap-order leaves to tiles; leaf i = core i at tile (i mod k, i div k);
     - verify the latencies in config.ini as done for the torus variants.
   - The 16-core overhead (5.03 cycles) should carry over (same NI), but check it on
     one 64-core point.
6. **Report claims need updating (5.1, 5.2).**
   - **"Parameter-free" is no longer exactly true.** Sections 8.1 and 8.3 call our
     model parameter-free. The capacity-aware version uses three known design
     parameters: VCs per vnet, link latencies, router latency. The latency predictor
     uses one constant calibrated on the 1-cycle cells (5.03 cycles of NI overhead).
     Suggested wording: "no fitted parameters for saturation; only design parameters
     the architect already knows (VC count, link and router latency)".
     - Keep the contrast with Ogras 2010 / Kiasari 2013 honest: they model buffers and
       arbitration in detail; we model only the credit round trip.
   - **RQ3 framing (Section 9).** It lists "endpoint injection" as a limit invisible to
     the graph. After Phases 1 and 2, the injection ceiling and the long-link bandwidth
     loss are both predicted by graph + design parameters. What remains invisible is
     router contention (the Mesh/Torus uniform gap) and deadlock, which needs the CDG.
   - **The torus wire result has two parts with different strength.**
     - Latency: the hop advantage is gone at any VC count.
     - Throughput: the folded torus loses a third of its bandwidth only at 4 VCs. At
       16 VCs, folded Torus uniform reaches 0.875, the same as plain Torus.
     - So say "with 4 VCs, long links also cost bandwidth; enough buffering (≥ 2L + R + 1
       VCs) recovers it", and connect this to real chips (4.2): long-wire tori
       (TPU v4) use deep buffers.
   - **Ranking vs. value (2.2).** Use the wording from the Phase 2 results so we don't
     claim that topology-only metrics rank badly at 16 cores; they don't.
7. **Remaining unexplained gaps to list as limitations (5.4).**
   - Mesh and Torus uniform: router contention. At 16 VCs they reach 0.75 and 0.875
     of the bound.
   - Torus bit-reverse and transpose: 0.525 to 0.6 vs. 0.667 at every VC count, so not
     buffering. Likely the random per-packet tie split. Per-link counters (1.5) would
     confirm.
   - Tree: one rate step below the bound (0.225 vs. 0.25) at every VC count. Latency
     rises faster than M/D/1 near the root link, so it is a real near-capacity effect,
     not a rule artifact.
   - The latency-vs-load model overestimates on permutation traffic, by up to 29%.
   - Rate resolution: checked and not a problem. Rounding each prediction up to the
     first grid rate (0.025 steps) changes the ours + Θ_NI MAE only from 0.027 to
     0.028, and 15 of 27 cells then match exactly. The remaining errors are real
     effects, not grid quantization.
8. **Figure budget (5.3, 10-page limit).** There are now at least 7 candidate figures:
   networks, prelim_results, baseline_comparison, wire_latency, vc_sweep,
   latency_vs_load, CDG, plus dateline and 64-core if done.
   - Plan for about 5 in the paper: networks + CDG combined, baseline comparison,
     wire latency (panels A and C), VC sweep (panel A), and one deadlock figure.
   - Move the rest to slides or backup.
   - `prelim_results.png` is still Milestone 1 data (Phase 1 note 1). Either
     regenerate it from Phase 1 data or drop it in favor of the Phase 2 figures.
9. **Seeds and run counts to state in the method (5.2).**
   - `phase1_main` and `phase2_wire`: 3 seeds.
   - VC sweeps (`phase2_vc*.csv`): 1 seed. Phase 1 showed seed spread is at most one
     rate step.
   - All runs: 5k-cycle warm-up and 20k measured cycles. Long-run and deadlock checks
     ran 100k or 200k cycles.

### Phase 3: Deadlock (about 2 days, highest engineering risk) — `[x]` 3.1 to 3.3 done Nov 27; 3.4 not needed

| # | Task | Priority | Details |
|---|---|---|---|
| 3.1 | **Channel dependency graph (CDG) analysis** | MUST (cheap) | Nodes = directed links. Edge from link a to link b if some routed path uses a and then b. Build it with NetworkX for each topology + routing function, run `nx.find_cycle` / `nx.simple_cycles`. Expected: Mesh XY acyclic, Tree acyclic, Ring cyclic (both directions), Torus cyclic (within each ring dimension). Dally & Seitz (already cited as `b6`): acyclic CDG ⇒ deadlock-free. Present as "the topology graph cannot see deadlock; the channel dependency graph, derived from topology + routing, can". Figure: CDG of the 16-node ring with the cycle highlighted. **Phase 1 note 4:** also build the CDG per traffic pattern; it predicts exactly which Ring patterns deadlocked. |
| 3.2 | **Report the Torus result honestly** | MUST | From task 1.4: a cyclic CDG means deadlock is *possible*, not that it *happens* at a given load and VC count. If it never collapses, say so; if it does at 1 to 2 VCs, show it. **Answered in Phase 1 (note 5):** deadlocks in 35 of 35 runs at 1 or 2 VCs and 1 of 35 at 4 VCs. Remaining: the stress test of Torus patterns whose CDG is acyclic (note 4). |
| 3.3 | **Dateline VCs in Garnet** | SHOULD | See Section 13 for the code path. Sketch: split each vnet's VCs into two classes. Packets start in class 0 (restrict `NetworkInterface::calculateVC`), and move to class 1 after crossing the dateline link of the current dimension (Ring: link between routers 15 and 0; Torus: each row's and column's wrap link, reset to class 0 when turning from X to Y). Restrict `OutputUnit::has_free_vc` and `OutputUnit::select_free_vc` to the packet's class. Store the class bit in `RouteInfo`/`flit`. Rebuild, rerun Ring and Torus sweeps. Expected: Ring uniform no longer collapses and saturates near 0.5 (or below, from halved VCs per class). **Phase 1 note 6:** injecting only into class 0 halves Θ_NI (0.4 at 4 VCs); compare at equal VCs per class, and test deadlock where the baseline always deadlocks. **Phase 2 notes 2 to 3:** the class split also halves internal link capacity (a 4-VC dateline Ring is predicted ≤ 0.25 on uniform); run at 8 VCs, and fix the collapse rule first. **Done with a design change:** classes apply only to router-to-router links (NI unrestricted), so Θ_NI is unchanged. |
| 3.4 | **Fallback if 3.3 runs long** | MUST (decision by ~Dec 1) | Ship 3.1 + 3.2 and list 3.3 as future work. The CDG analysis already gives a graph-based answer to the deadlock question. **Not needed:** 3.3 is done. |

#### Phase 3 tooling (what changed and how it was checked)

- **`analysis/noc_model.py`** gets the channel dependency graph (CDG), still standard
  library only:
  - `garnet_paths`: every router path Garnet's routing can take.
    - Mesh and Torus: XY; torus ties go either way.
    - Ring and Tree: all shortest paths.
  - `channel_dependency_graph(topology, pattern, k, dateline=False)` and
    `find_cycle`. Uniform traffic uses every source-destination pair, so its CDG is
    the CDG of the routing function.
  - Dateline helpers: `link_dimension`, `is_dateline`, `channels`.
  - `class_link_loads` and `dateline_saturation`: the capacity model with VC classes.
    - Each class sustains `link_capacity(L, VCs/2)`.
    - The link as a whole still sustains `link_capacity(L, VCs)`.
    - Θ_NI is unchanged, because injection is not split (see the gem5 patch below).
  - Checked: the per-class loads sum to the existing `link_loads` on all 16 Ring and
    Torus cells. No existing function changed.
- **`patches/gem5-dateline.patch`**: opt-in dateline VC classes in Garnet, 8 files in
  `src/mem/ruby/network/garnet/`, about 100 lines. `gem5/` is a submodule pinned to
  upstream, so the change lives in our repo as a patch (README: `git apply`).
  - `GarnetIntLink` gets two parameters:
    - `vc_class_dim` (default -1 = no classes): the ring dimension of the link.
    - `dateline` (default False).
  - `RouteInfo` carries the packet's current class and dimension.
  - `OutputUnit::next_vc_class`: class 1 on a dateline link and on later links of the
    same dimension; class 0 otherwise, including after turning into a new dimension.
  - `has_free_vc` / `select_free_vc` search only that half of the vnet's VCs. They are
    called from `SwitchAllocator`, which also writes the new class into the head
    flit's route.
  - **Design choice that differs from the Section 13 sketch:** classes apply only to
    router-to-router links. Injection and ejection channels cannot be part of a
    dependency cycle, so the NI may inject into any VC. Θ_NI stays VCs / 5 instead of
    halving (this removes the Phase 1 note 6 problem).
  - The same rule is in `noc_model.channels`; the CDG with dateline classes is
    acyclic for every Ring and Torus pattern.
- **Topologies and scripts:**
  - `topologies/Ring.py` and `Torus.py` (and the wire variants that inherit from it)
    set the two parameters only under `--dateline`. Dateline links:
    - Ring: routers 15 ↔ 0.
    - Torus: every row's and column's wraparound link.
    - X links are dimension 0 and Y links dimension 1.
  - `scripts/garnet_synth.py` gets `--dateline`.
  - `scripts/sweep.py` gets:
    - `--dateline`: refuses odd VC counts and non-ring topologies; adds `_dl` to run
      directories and a `dateline` column to CSVs.
    - `--run-dir`, so check runs don't overwrite `results/runs/`.
- **gem5 rebuild.** `scons` is now installed in `.venv` (it was missing). The build
  links the same Homebrew Python 3.14 as before. The pre-patch binary is kept as
  `gem5/build/NULL/gem5.opt.pre_dateline`.
- **Verification that the patch changes nothing by default:**
  - 219 runs without `--dateline` were rerun on the new binary. Every column matches
    the recorded CSVs exactly:
    - 160 `phase1_main` rows (all 32 cells, 5 rates);
    - 48 `phase2_wire` rows;
    - 8 `phase2_vc8` rows;
    - 3 200k-cycle stress rows, including the rare Torus 4-VC deadlock (seed 3, rate
      0.95), which is very sensitive to any change.
  - Scripts: `results/runs/_checks/verify_dateline_patch.sh`, then
    `verify_dateline_on.sh`.
- **Verification that the dateline is wired correctly** (config.ini of a `--dateline`
  run):
  - Ring: 32 links with `vc_class_dim=0`; `dateline=true` exactly on the 15 ↔ 0 pair.
  - Torus: 32 links in dimension 0, 32 in dimension 1, 16 dateline links.
  - With an odd `--vcs`, `sweep.py` refuses to run and gem5 itself fails at startup.
- **`analysis/phase1_analysis.py`: collapse rule fixed** (Phase 2 note 3) and shared as
  `collapsed()`.
  - A run counts as deadlocked if it hits Garnet's panic, or if a window is at or below
    10% of the run's mean throughput.
  - There is no per-run best-window column, so the run mean stands in for it.
  - Verified: identical to the old rule on all 315 Phase 1 stress runs.
- **`scripts/phase3_sweeps.sh`** (about 3,200 runs) and **`analysis/phase3_analysis.py`**
  (tables below, `results/phase3_{cdg,dateline}_summary.csv`, `figures/cdg.png`,
  `figures/dateline.png`).

#### Phase 3 results

**3.1 + 3.2: the pattern CDG predicts deadlock exactly.** Stress setup matches Phase 1
task 1.4: rates 0.70 to 1.00, 200k measured cycles, 20k windows, 5 seeds, VCs 1 / 2 / 4,
no dateline. Phase 1 covered Mesh/Torus/Ring uniform; Phase 3 adds the other 7 patterns
on Ring and Torus (1,470 runs).

| CDG | Cells tested | Cells that deadlocked | Deadlocked / runs |
|---|---|---|---|
| Cyclic | 4 (Ring uniform, transpose, bit-reverse; Torus uniform) | 4 | 386 / 420 |
| Acyclic | 13 (Mesh uniform; Torus × 7 non-uniform; Ring × 5 non-cyclic) | 0 | 0 / 1,365 |

Per VC count, every cyclic cell deadlocks at 1 and 2 VCs (140 / 140). At 4 VCs the same
cells deadlock in 106 / 140 runs (Torus uniform only 1 / 35; Ring all three patterns
35 / 35). Every acyclic cell is 0 / 455 at each VC count.

![Channel dependency graphs](../figures/cdg.png)

So a graph derived from topology + routing + traffic predicts deadlock, which the
topology graph cannot. A cyclic CDG means deadlock is possible, not certain at a given
load and VC count (Torus uniform at 4 VCs: 1 in 35).

With dateline VC classes the CDG is acyclic for every Ring and Torus pattern (0 of 16
cells still cyclic).

**3.3: dateline removes the collapse, and the class-aware capacity model fits.**

Deadlock stress with `--dateline` on the previously cyclic cells:

| | Without dateline | With dateline |
|---|---|---|
| Deadlocked / runs | 246 / 420 | 35 / 420 |
| Cells fixed (were deadlocking, now 0) | — | 5 of 6 stressed cells |
| Still deadlocking | — | Ring transpose at 4 VCs only (35 / 35) |

Ring transpose at 4 VCs with dateline is a residual case. Follow-up 200k-cycle runs
near saturation (scratch: `results/runs/_checks/phase3_transpose_long.csv`):

- rates ≤ 0.20: 0 panics in 9 runs (survives well past the measured saturation 0.150);
- rates ≥ 0.25: panics in every run.

At 2 VCs with dateline the same cell survives even rates 0.70 to 1.00. So the dateline
removes the CDG cycle and the deadlock at and near capacity; under heavy overload with
2 VCs per class this one cell still hits Garnet's NI threshold. Report as a limitation.

Saturation sweeps (5k warm-up, 20k cycles, seed 1) vs. the class-aware model:

| VCs | MAE, dateline model | MAE, ignoring classes | Cells where classes change the prediction | Deadlock with / without dateline |
|---|---|---|---|---|
| 4 | 0.031 | 0.263 | 15 of 16 | 0 / 1 (Ring uniform) |
| 8 | 0.042 | 0.042 | 0 of 16 | 0 / 1 (Ring uniform) |

At 8 VCs each class has 4 VCs, so per-class capacity equals full-link capacity and the
two predictors agree. Ring uniform with an 8-VC dateline saturates at 0.275 with no
deadlock (without dateline it deadlocked at 0.35); predicted 0.5, so the remaining gap
is router contention, the same kind of gap as Mesh/Torus uniform. Zero-load latency
changes by at most 0.071 cycles (4 VCs) and 0 (8 VCs).

![Dateline results](../figures/dateline.png)

**Report figures produced:** `cdg.png` (RQ3: topology graph vs. CDG), `dateline.png`
(RQ3: fix and capacity model).

#### What Phase 3 changes for Phases 4 and 5 (read before starting them)

Quick analytical checks for this list (no new gem5 runs; predictions from
`noc_model.py` at k = 8 and for wire + dateline):

1. **Task 4.1 (64 cores): the pattern CDG changes in one important place.**
   - Tornado ≠ neighbor at 8x8 for capacity (already noted): Mesh tornado predicted
     0.333, neighbor 0.800.
   - **New:** Torus tornado's pattern CDG is acyclic at 4x4 and **cyclic at 8x8**
     (full row wrap: 0→1→…→7→0). It is the only (topology, pattern) pair whose
     cyclic/acyclic status flips from 16 to 64 cores. Dateline classes make it
     acyclic again. Neighbor on Torus stays acyclic.
   - So a 64-core Torus tornado stress test without `--dateline` is expected to
     deadlock (especially at 1–2 VCs), unlike at 16 cores. Treat it like Torus
     uniform: either run with dateline, or report "cyclic CDG, deadlock possible".
   - Dateline wrap links are still the row/column wraps; Ring dateline is still
     0 ↔ N−1. Expect longer runs and more windows for Ring-64 and Torus-8x8.
2. **Task 4.1 baseline comparison: turn dateline on for Ring and Torus, or the
   numbers will be deadlock-censored.**
   - Without dateline, Ring uniform / transpose / bit-reverse stay cyclic and will
     collapse near the predicted rates (at 64 cores: 0.125 / 0.10 / 0.10). Torus
     uniform and Torus tornado are cyclic too.
   - Mesh and Tree stay acyclic; leave dateline off for them.
   - With dateline, use `dateline_saturation` (not `capacity_saturation`) as the
     prediction. At 64 cores, 4 VCs: Ring uniform predicted 0.0625 with classes,
     0.125 without; Torus uniform 0.5 with classes, 0.8 without.
   - Odd `--vcs` is refused with `--dateline`. Keep even counts.
   - Analysis scripts still hard-code `K = 4` (Phase 2 note 4), including
     `phase3_analysis.py`. Pass `k` before analyzing any 64-core CSV.
3. **Do not combine wire layouts and dateline at 64 cores unless you model both.**
   - Phase 3 never ran `--dateline` on TorusUnfolded / TorusFolded. Those classes
     inherit the Torus dateline hooks, so it would run, but the capacity hit stacks:
     wrap links are both long and class-split.
   - Model preview, uniform, 8x8:
     | Layout | 4 VCs no DL | 4 VCs + DL | 16 VCs no DL | 16 VCs + DL |
     |---|---|---|---|---|
     | Torus | 0.800 | 0.500 | 1.000 | 1.000 |
     | TorusFolded | 0.667 | 0.333 | 1.000 | 1.000 |
     | TorusUnfolded | 0.250 | 0.125 | 1.000 | 0.500 |
   - Recommendation: keep the wire experiment (2.3) and the dateline experiment (3.3)
     separate in the report. If 4.1 includes wires, pick one of (no dateline + report
     CDG risk) or (dateline + enough VCs that per-class capacity is not the story).
4. **Task 4.2 (real chips): the dateline result is the Ring/Torus talking point.**
   - Commercial tori (TPU) use dateline or equivalent VC classes; our gem5 patch is a
     small version of that.
   - Do **not** claim the dateline restores the full routed prediction. Ring uniform
     at 8 VCs with dateline saturates at 0.275 vs. predicted 0.5; the leftover is
     router contention, the same kind of gap as Mesh/Torus uniform.
   - The residual Ring-transpose overload panic (4-VC dateline, rates ≥ 0.25) is a
     caveat, not the headline. Near and below measured saturation (≤ 0.20) it is
     fine; at 2 VCs with dateline the same cell survived rates 0.70–1.00.
5. **Report (5.2, 5.3, 5.4).**
   - RQ3 method is now complete: CDG cycle detection + stress confirmation + dateline
     as the constructive fix. Update the RQ3 "invisible to the graph" list: deadlock
     is visible once you build the CDG; the remaining invisible piece is router
     contention.
   - Method must state the design choice: VC classes on router-to-router links only;
     NI injection unrestricted, so Θ_NI is unchanged. This supersedes Phase 1 note 6
     (that note assumed injection into class 0 only).
   - Prefer `cdg.png` and `dateline.png` over regenerating `prelim_results.png` for
     the deadlock story. Figure budget is tighter: these two are must-haves alongside
     baseline_comparison and wire_latency (Phase 2 note 8). Drop or slide-only:
     `latency_vs_load`, old `prelim_results`.
   - Limitations to list: Ring transpose + 4-VC dateline under heavy overload; NI
     unrestricted (differs from some textbook sketches); 1-flit packets; synthetic
     stationary traffic; single Garnet router.
   - Seeds: CDG stress used 5 seeds; dateline throughput sweeps used 1 seed
     (same as Phase 2 VC sweeps).
   - Section 12 "exclude Ring transpose / bit-reverse" decision: with dateline those
     cells have measurable saturation (0.150 / 0.175 at 4 VCs, close to 0.167). Prefer
     reporting the with-dateline numbers over dropping the cells.
6. **Any further gem5 C++ change (1.5 per-link counters, 4.3 many-to-few) needs the
   same verification bar as the dateline patch.**
   - Re-apply `patches/gem5-dateline.patch` after every `git submodule update`.
   - Rebuild with `.venv` scons (`pip install scons` if missing). Keep
     `gem5.opt.pre_dateline` only as a reference; the live binary is the patched one.
   - Rerun a no-`--dateline` bit-identical sample against Phase 1/2 CSVs before trusting
     new results (Phase 3 used 219 runs, including the rare Torus 4-VC deadlock seed).
   - Then confirm `--dateline` still sets `vc_class_dim` / `dateline` in config.ini.
7. **Still open from earlier phases (not fixed in Phase 3).**
   - Phase 2 note 1: `link_capacity` / `injection_ceiling` still assume R = 1.
     Latency helpers already take `router_latency`. Only matters if a run changes
     `--router-latency`.
   - Phase 2 note 4: `K = 4` hard-coded in analysis scripts.
   - Phase 2 note 5: Tree has no wire-latency hook for 8x8 H-tree.
   - Collapse rule in `phase1_analysis.collapsed()` uses the run mean as the
     reference (no per-run best-window column). Fine for Phase 3; if 64-core windows
     are noisy, add `max_window_throughput` to the CSV first.

### Phase 4: Scale and real chips (1 to 2 days)

| # | Task | Priority | Details |
|---|---|---|---|
| 4.1 | **64-core subset** | SHOULD | 8x8 Mesh and Torus, 64-node Ring, 64-leaf Tree (127 routers). Patterns: uniform, transpose, bit-complement, tornado, neighbor (tornado ≠ neighbor at 8x8). Re-run the baseline comparison (2.1) at 64 cores. Analytical preview below the table. **Phase 1 note 10:** use windows and panic handling for Ring and Torus; recompute the pattern CDGs at 8x8. **Phase 2 notes 4 to 5:** `K = 4` is hard-coded in the analysis scripts; Tree needs a latency hook if wires are included. **Phase 3 notes 1 to 3, 6:** Torus tornado CDG becomes cyclic at 8x8; use `--dateline` for Ring/Torus saturation numbers; do not stack wires + dateline without modeling both; `K = 4` still hard-coded. |
| 4.2 | **Real-chip case study** | SHOULD | Intel Xeon ring → mesh (Skylake-SP, 2017); Google TPU v4 3D torus with optical reconfiguration (Jouppi et al., ISCA 2023); GPU many-to-few-to-many traffic (Bakhoda et al., MICRO 2010, already cited). Tie each to a result: ring bisection limit, torus wrap links + deadlock avoidance, hotspot traffic and the endpoint limit. **Phase 3 note 4:** dateline is the talking point; do not claim it restores full predicted throughput. |
| 4.3 | **Many-to-few traffic** | NICE | Garnet's `--single-dest-id` only makes everyone send to one node (trivial 1/N limit). A real many-to-few pattern (k memory-controller nodes) needs a new case in `GarnetSyntheticTraffic.cc`. Same rebuild as 1.5 / 3.3. |
| 4.4 | **Cost-normalized comparison** | NICE | Saturation per link, per router port, or per unit of wire length (from 2.3). |

**64-core preview (task 4.1).** 8x8 Mesh, analytical only (no gem5 yet), from the
"Mesh, XY (DOR)" and "Mesh, all-min-paths split" rows of
`analysis/prelim_channel_load.py`:

| Pattern | XY routing (ours) | Betweenness | Ratio |
|---|---|---|---|
| bit_complement | 0.250 | 0.105 | 2.4x (betweenness too pessimistic) |
| bit_reverse | 0.143 | 0.342 | 2.4x (too optimistic) |
| transpose | 0.143 | 0.327 | 2.3x (too optimistic) |
| shuffle | 0.250 | 0.371 | 1.5x |
| uniform_random | 0.500 | 0.374 | 1.3x |
| tornado | 0.333 | 0.333 | 1.0x |

The same 2 to 2.5x disagreement we see at 16 cores persists at 64 cores, and now also
affects uniform random and shuffle, so 64-core gem5 runs would test the RQ2 claim on
more patterns.

### Phase 5: Final report and presentation (about 2 days, overlaps Phases 2 to 4)

| # | Task | Priority |
|---|---|---|
| 5.1 | New Related Work section (Section 8 citations + positioning paragraph) | MUST |
| 5.2 | Rewrite abstract, RQs (Section 9), method (warm-up, seeds, routing via link weights), results. See Phase 2 notes 6 and 9; Phase 3 note 5 (NI unrestricted, CDG method complete, with-dateline Ring cells) | MUST |
| 5.3 | Figures: baseline comparison; predicted vs. simulated with endpoint cap; CDG; wire-latency T0; Ring before/after dateline; 64-core table. Phase 2 note 8 + Phase 3 note 5: `cdg.png` and `dateline.png` are must-haves within the ~5-figure budget | MUST |
| 5.4 | Limitations: synthetic stationary traffic (Bogdan & Marculescu), 1-flit packets, 16 cores, single router microarchitecture. Add Phase 2 note 7 gaps and Phase 3 note 5 (Ring-transpose overload, NI unrestricted) | MUST |
| 5.5 | Slides (reuse the Milestone 1 figure style); dry run | MUST |
| 5.6 | Update `README.md` and `Project_Documentation.md` with final numbers | SHOULD |

---

## 8. Related work: what to cite and how we differ

### 8.1 The gap we fill (one sentence)

Graph and network-science analyses of interconnects predict performance from the
topology alone and assume traffic spreads over all shortest paths (or is routed
optimally). Analytical NoC models do handle deterministic routing, but through
detailed queueing models that need router and buffer parameters. We sit between them:
a parameter-free, routing-aware graph metric, compared head-to-head against the
standard graph metrics on cycle-accurate simulation, with a map of where any
graph-only model fails.

**Update after Phase 2 (note 6):** "parameter-free" holds for the basic routed model.
The capacity-aware version also uses known design parameters: VC count, link latency,
router latency. Reword accordingly, here and in the 8.3 paragraph.

Important honesty point: Kiasari et al. (TVLSI 2013) and Ogras et al. (TCAD 2010)
already model deterministic routing analytically. We should **not** claim to be the
first routing-aware model. Our claim is narrower: routing awareness is the missing
ingredient in the network-science metrics (betweenness, path length, cuts), and we
quantify how much it matters with gem5.

### 8.2 Papers, grouped

**A. Graph and network-science topology metrics (closest to our core claim)**

| Paper | What it does | Its assumption | How we differ / how to use it |
|---|---|---|---|
| A. Singla, P. B. Godfrey, A. Kolla, "High Throughput Data Center Topology Design," USENIX NSDI 2014, pp. 29-41 | Theorem 1: throughput ≤ N·r / (⟨D⟩·f), i.e. total capacity over (average shortest-path length x flows). Shows random regular graphs approach the bound | Fluid, splittable, optimally routed flows | Our "path-length bound" baseline. On our data MAE 0.354: it ignores where load concentrates |
| S. A. Jyothi, A. Singla, P. B. Godfrey, A. Kolla, "Measuring and Understanding Throughput of Network Topologies," SC 2016 (arXiv:1402.2531) | Shows cut-based metrics such as bisection bandwidth "yield incorrect conclusions about throughput performance"; proposes near-worst-case traffic benchmarking | Optimal multicommodity-flow routing | Supports our finding that bisection is a weak predictor (MAE 0.241). We add the routing restriction real NoCs have |
| T. Maqsood, K. Bilal, S. A. Madani, "Congestion-aware core mapping for Network-on-Chip based systems using betweenness centrality," Future Generation Computer Systems, doi:10.1016/j.future.2016.12.031 (accepted Dec 2016; check final volume/year) | Uses a modified, traffic-weighted edge betweenness to find congested NoC links and guide core mapping | Betweenness counts all shortest paths (even split) | **Closest prior work and our direct foil.** Our "betweenness" baseline is this assumption. Mesh transpose: 0.769 (betweenness) vs. 0.333 (ours) vs. 0.350 (gem5) |
| U. Y. Ogras, R. Marculescu, "'It's a Small World After All': NoC Performance Optimization via Long-Range Link Insertion," IEEE TVLSI, vol. 14, no. 7, Jul. 2006 | Adds long-range links to a mesh, small-world style, to improve latency and throughput | Network-science view of NoC topology design | Shows network-science ideas are established in NoC design; we focus on prediction, not design |
| K. Chang, S. Deb, et al., "Performance evaluation and design trade-offs for wireless network-on-chip architectures," ACM JETC, 2012, doi:10.1145/2287696.2287706 (check full author list) | Hierarchical small-world NoCs with mm-wave wireless shortcuts; inspired by "natural complex networks" | Average path length as the main design objective | We show average path length explains zero-load latency only (by construction), not throughput |
| (Optional) A. Singla, C.-Y. Hong, L. Popa, P. B. Godfrey, "Jellyfish: Networking Data Centers Randomly," NSDI 2012 | Random-graph topologies beat structured ones on throughput | Graph-level reasoning | Background for "graph structure predicts throughput" in data centers |

**B. Analytical NoC performance models (what a full model looks like)**

| Paper | What it does | How we differ |
|---|---|---|
| U. Y. Ogras, P. Bogdan, R. Marculescu, "An Analytical Approach for Network-on-Chip Performance Analysis," IEEE TCAD, vol. 29, no. 12, pp. 2001-2013, Dec. 2010 | Router-level queueing model (FCFS buffers) giving latency, throughput and buffer utilization for a given routing and traffic | Needs per-router buffer and service models; ours needs only topology + routing + traffic matrix. We position ours as the zero-parameter first-order screen and report where it fails |
| A. E. Kiasari, Z. Lu, A. Jantsch, "An Analytical Latency Model for Networks-on-Chip," IEEE TVLSI, vol. 21, no. 1, pp. 113-123, Jan. 2013 | Queueing model for wormhole NoCs; "works for arbitrary network topology with deterministic routing under arbitrary traffic patterns" | Same as above; cite as the natural extension for our latency-under-load task (2.5) |
| A. E. Kiasari, A. Jantsch, Z. Lu, "Mathematical Formalisms for Performance Evaluation of Networks-on-Chip," ACM Computing Surveys, vol. 45, no. 3, art. 38, Jun. 2013 | Survey of queueing, network calculus, and other formal NoC models | One citation that covers the whole analytical-model landscape |
| P. Bogdan, R. Marculescu, "Statistical Physics Approaches for Network-on-Chip Traffic Characterization," CODES+ISSS 2009, pp. 461-470 | Real NoC traffic is non-stationary and self-similar; queueing and Markov models miss this | Limitation for us: Garnet synthetic traffic is stationary. Cite in Limitations |

**C. ML and GNN prediction**

| Paper | What it does | How we differ |
|---|---|---|
| Z. Qian et al., "A Support Vector Regression (SVR)-Based Latency Model for Network-on-Chip (NoC) Architectures," IEEE TCAD, vol. 35, no. 3, pp. 471-484, 2016 | Learned latency model trained on simulation data | Needs training data per configuration; ours needs none and is interpretable (names the bottleneck link) |
| G. Malik, N. Kapre, "GraphNoC: Graph Neural Networks for Application-Specific FPGA NoC Performance Prediction," ICFPT 2024 | Encodes NoC + traffic as graphs and trains GNNs to predict routing latency (up to 148x faster benchmarking) | Same trade-off: black box, needs a dataset. Good contrast because it also treats the NoC as a graph |

**D. Theory we build on (some already cited)**

| Paper | Use |
|---|---|
| B. Towles, W. J. Dally, "Worst-case Traffic for Oblivious Routing Functions," SPAA 2002 | Channel load under a fixed (oblivious) routing function is linear in the traffic matrix: the basis of our model. Also the "60-75% of this bound" quote |
| W. J. Dally, C. L. Seitz, "Deadlock-free message routing in multiprocessor interconnection networks," IEEE Trans. Comput., 1987 (already `b6`) | Channel dependency graph; acyclic ⇒ deadlock-free (Phase 3) |
| W. J. Dally, B. Towles, *Principles and Practices of Interconnection Networks*, 2004 (already `b5`) | Channel load, Θ = 1 / γ_max, dateline VCs |
| N. Enright Jerger, T. Krishna, L.-S. Peh, *On-Chip Networks*, 2nd ed., 2017 (already `ocn`) | Router microarchitecture; why contention appears |

**E. Real chips (Phase 4)**

- N. P. Jouppi et al., "TPU v4: An Optically Reconfigurable Supercomputer for Machine
  Learning with Hardware Support for Embeddings," ISCA 2023 (3D torus).
- Intel Skylake-SP mesh (Hot Chips 2017 / Intel documentation): find a citable source.
- Bakhoda et al., MICRO 2010 (already `b1`): many-to-few-to-many GPU traffic.

### 8.3 Draft positioning paragraph (LaTeX-ready)

```latex
Prior graph-theoretic analyses predict interconnect performance from topology
alone: average path length bounds throughput under ideal routing~\cite{singla14},
cut metrics such as bisection bandwidth can mislead~\cite{jyothi16}, small-world
link insertion reduces average distance~\cite{ogras06}, and traffic-weighted edge
betweenness has been used as a congestion proxy for NoC core mapping~\cite{maqsood}.
These metrics implicitly assume that traffic spreads over all shortest paths or is
routed optimally. On-chip routers instead use deterministic routing, so each flow
follows a single path. Analytical NoC models do capture deterministic routing, but
through detailed queueing models of routers and buffers~\cite{ogras10,kiasari13};
learned models~\cite{qian16,graphnoc} need training data. We compute channel load
under the routing function the hardware actually implements~\cite{towles02}, a
parameter-free graph quantity, and compare it head-to-head with path length,
bisection, and betweenness on cycle-accurate gem5/Garnet simulation. On 16 cores it
lowers saturation-prediction error from 0.17 (betweenness) to 0.08. We also map
where any topology-graph model fails: endpoint injection limits, router contention,
and deadlock, which only the channel dependency graph~\cite{b6} exposes.
```

### 8.4 Draft `\bibitem`s for the new references

Check the fields marked "check" before submitting.

```latex
\bibitem{singla14}
A. Singla, P. B. Godfrey, and A. Kolla,
``High throughput data center topology design,''
in \textit{Proc. 11th USENIX Symp. Networked Systems Design and Implementation (NSDI)},
2014, pp. 29--41.

\bibitem{jyothi16}
S. A. Jyothi, A. Singla, P. B. Godfrey, and A. Kolla,
``Measuring and understanding throughput of network topologies,''
in \textit{Proc. Int. Conf. High Performance Computing, Networking, Storage and Analysis (SC)},
2016. % check pages

\bibitem{maqsood}
T. Maqsood, K. Bilal, and S. A. Madani,
``Congestion-aware core mapping for network-on-chip based systems using betweenness centrality,''
\textit{Future Generation Computer Systems}, % check volume, pages, year
doi: 10.1016/j.future.2016.12.031.

\bibitem{ogras06}
U. Y. Ogras and R. Marculescu,
``\,`It's a small world after all'\,'': NoC performance optimization via long-range link insertion,''
\textit{IEEE Trans. Very Large Scale Integr. (VLSI) Syst.}, vol. 14, no. 7, Jul. 2006. % check pages

\bibitem{ogras10}
U. Y. Ogras, P. Bogdan, and R. Marculescu,
``An analytical approach for network-on-chip performance analysis,''
\textit{IEEE Trans. Comput.-Aided Design Integr. Circuits Syst.},
vol. 29, no. 12, pp. 2001--2013, Dec. 2010.

\bibitem{kiasari13}
A. E. Kiasari, Z. Lu, and A. Jantsch,
``An analytical latency model for networks-on-chip,''
\textit{IEEE Trans. Very Large Scale Integr. (VLSI) Syst.},
vol. 21, no. 1, pp. 113--123, Jan. 2013.

\bibitem{kiasari13survey}
A. E. Kiasari, A. Jantsch, and Z. Lu,
``Mathematical formalisms for performance evaluation of networks-on-chip,''
\textit{ACM Comput. Surv.}, vol. 45, no. 3, Art. 38, Jun. 2013.

\bibitem{bogdan09}
P. Bogdan and R. Marculescu,
``Statistical physics approaches for network-on-chip traffic characterization,''
in \textit{Proc. IEEE/ACM CODES+ISSS}, 2009, pp. 461--470.

\bibitem{qian16}
Z. Qian, D.-C. Juan, P. Bogdan, C.-Y. Tsui, D. Marculescu, and R. Marculescu,
``A support vector regression (SVR)-based latency model for network-on-chip (NoC) architectures,''
\textit{IEEE Trans. Comput.-Aided Design Integr. Circuits Syst.},
vol. 35, no. 3, pp. 471--484, 2016. % check author list

\bibitem{graphnoc}
G. Malik and N. Kapre,
``GraphNoC: Graph neural networks for application-specific FPGA NoC performance prediction,''
in \textit{Proc. Int. Conf. Field-Programmable Technology (ICFPT)}, 2024.

\bibitem{towles02}
B. Towles and W. J. Dally,
``Worst-case traffic for oblivious routing functions,''
in \textit{Proc. 14th ACM Symp. Parallel Algorithms and Architectures (SPAA)}, 2002.

\bibitem{chang12}
K. Chang, S. Deb, et al., % check full author list
``Performance evaluation and design trade-offs for wireless network-on-chip architectures,''
\textit{ACM J. Emerg. Technol. Comput. Syst.}, 2012, doi: 10.1145/2287696.2287706.
```

---

## 9. Proposed research questions for the final

These keep our Milestone 1 structure but answer the TA's points.

- **RQ1 (low load, calibration plus wires).** Does average hop count predict
  zero-load latency, and does it still rank topologies correctly when link delay
  follows physical wire length?
  *Method:* T0 vs. hops fit (calibration); then the wire-length experiment (task 2.3)
  with weighted shortest paths.
- **RQ2 (high load, routing-aware vs. routing-agnostic).** How accurately does
  routing-aware channel load predict saturation, compared with the standard graph
  metrics (average path length, bisection, betweenness)?
  *Method:* MAE / relative error per predictor (task 2.1) and rank correlation plus
  "same best topology" agreement (task 2.2), at 16 cores and, if done, 64 cores.
- **RQ3 (where graphs fail, and what that means for real chips).** Which performance
  limits are invisible to the topology graph (endpoint injection, router contention,
  deadlock), which derived graph exposes them (channel dependency graph), and how do
  these map to commercial designs (Intel mesh, TPU torus, GPU many-to-few)?
  *Method:* residual analysis after the routing-aware model (Section 3.4), VC sweeps
  (tasks 1.1, 2.4), CDG cycle detection (3.1), deadlock stress tests (1.4, 3.3), case
  study (4.2).

**Updates after Phase 2:**

- RQ1's method is the routed-path latency with wire cycles, not weighted shortest
  paths. The lowest-latency-path version was the weaker baseline (MAE 0.17 vs. 0.019
  cycles).
- RQ2's best-topology test is uninformative at 16 cores. Lead with values (MAE,
  Spearman) and pair ordering; see the Phase 2 results.
- In RQ3, the injection limit and the long-link bandwidth loss are now predicted
  (VCs, link and router latency), so "invisible to the graph" leaves router contention
  and deadlock (Phase 2 note 6).
- **Phase 3:** deadlock is visible once you build the pattern CDG (and the dateline
  removes the cycle). What remains invisible to any of these graphs is router
  contention (Ring uniform with 8-VC dateline: 0.275 vs. predicted 0.5).

---

## 10. Final report and slide outline

**Report (IEEE format, same template as Milestone 1)**

1. Introduction: problem, why graph models, contributions (3 bullets: routing-aware vs.
   graph baselines; failure map incl. CDG; real-chip mapping).
2. Related Work: Section 8.
3. Approach: network construction, routing (via link weights), traffic, predictors
   (Section 3.1 table), simulation method (warm-up, seeds, saturation and deadlock
   rules).
4. Results:
   - RQ1: calibration fit; wire-length experiment.
   - RQ2: baseline comparison figure and table; rank correlation; best-topology
     agreement.
   - RQ3: endpoint ceiling; contention gap vs. VCs; CDG and deadlock; real chips.
5. Discussion and limitations.
6. Conclusion.

**Slides (about 10 to 12)**

1. Title. 2. Problem and why it matters. 3. Prior work and the gap (one slide, the
table from 8.1 compressed). 4. Approach (graph + routing → link load; gem5 validation).
5. RQ1 (calibration + wires). 6. RQ2 headline figure (baseline comparison). 7. Why
betweenness is wrong (Mesh transpose picture: XY paths vs. all shortest paths).
8. RQ3: endpoint ceiling and contention. 9. RQ3: deadlock and CDG. 10. Real chips.
11. Takeaways. 12. Backup: full table.

---

## 11. Timeline

Final due date: **fill in** (first week of December). Suggested schedule from Nov 27:

| Days | Simulation track | Analysis and writing track |
|---|---|---|
| Nov 27 | Phase 0 fixes; start 1.1 (sweep to 1.0) and 1.4 (Torus long runs) | Phase 0 fixes; 0.6 shared model module |
| Nov 28-29 | 1.2 warm-up + seeds wrapper; VC sweeps (1.1, 2.4) | 2.1 baseline figure, 2.2 correlations, 3.1 CDG |
| Nov 30 - Dec 1 | 2.3 wire-latency topologies + runs; start 3.3 dateline (decision point Dec 1) | Related work section; RQ rewrite; 4.2 case study |
| Dec 2 | 4.1 64-core subset; finish or drop 3.3 | Results section with final numbers |
| Dec 3+ | Re-runs for any gaps | Slides, dry run, final PDF |

---

## 12. Open decisions

- [x] Do we attempt the dateline C++ change (3.3), or ship the CDG analysis (3.1) and
      list dateline VCs as future work? **Done: both.** Patch in `patches/gem5-dateline.patch`;
      classes on router-to-router links only (Θ_NI unchanged).
- [ ] Which relative-error definition do we use in the final (divide by sim or by
      prediction)? Pick one and use it everywhere.
- [ ] Do we include 64 cores (4.1) or keep the scope at 16?
- [ ] Wire-length model for 2.3: unfolded torus (wrap = 3 tiles) or folded torus
      (all links 2 tiles)? Unfolded is simpler and makes the point more strongly;
      folded is what real chips do. Could show both.
- [ ] Do we keep tornado as a separate column at 64 cores (it differs from neighbor
      there)? **Phase 3 note 1:** yes if 4.1 is done — Torus tornado also becomes
      CDG-cyclic at 8x8, so it is a new deadlock case, not a duplicate of neighbor.
- Phase 2 applied the recommended options for the next three decisions and shows
  both alternatives where they differ. Confirm before writing the report.
- [ ] Final numbers from the Phase 1 dataset (`results/phase1_saturation_summary.csv`)
      instead of the Milestone 1 sweep? Recommended: yes. Report the seed mean or the
      median? (Phase 1 note 1.)
- [ ] Exclude Ring transpose and Ring bit-reverse from the evaluation set, since they
      deadlock at their saturation point in long runs? MAE 0.082 on 25 cells vs. 0.078
      on 27; the conclusions are the same either way. (Phase 1 note 2.)
      **Phase 3 update:** with `--dateline` those cells have measurable saturation
      (0.150 / 0.175 at 4 VCs ≈ predicted 0.167). Prefer reporting with-dateline
      numbers over dropping the cells.
- [ ] For the wire-length experiment (2.3): model per-link capacity
      min(1, VCs / (2L + 2)), or give the network enough VCs (e.g. 16) to hide it?
      Recommended: model it, and use 16 VCs as a check. (Phase 1 note 7.)

---

## 13. gem5 / Garnet reference notes

Paths relative to `gem5/`.

- **Routing.** `--routing-algorithm` 0 = table routing (default): picks the output with
  minimum link weight, random among ties. 1 = XY (mesh only). 2 = custom stub (panics).
  Our Mesh and Torus get XY behavior from weights (X = 1, Y = 2).
  `src/mem/ruby/network/garnet/RoutingUnit.cc`.
- **VC allocation / dateline (implemented in `patches/gem5-dateline.patch`).**
  - Unpatched: `OutputUnit::has_free_vc` / `select_free_vc` scan the whole vnet;
    no classes. Called from `SwitchAllocator::send_allowed` and `vc_allocate`.
  - Patched: `GarnetIntLink` carries `vc_class_dim` and `dateline`;
    `OutputUnit::next_vc_class` picks class 0 or 1; `has_free_vc` / `select_free_vc`
    search only that half. Class lives in `RouteInfo` on the head flit.
  - Injection (`NetworkInterface::calculateVC`) is **not** restricted: escape-path
    theory only needs router-to-router channels in the CDG, and leaving the NI free
    keeps Θ_NI = VCs / 5. Odd `--vcs-per-vnet` with dateline is a fatal error.
- **Deadlock detection.** `NetworkInterface.cc` ~line 485 panics if a VC stays busy for
  more than `--garnet-deadlock-threshold` cycles (default 50,000). Our 20k-cycle runs
  never reach it, so we detect deadlock by throughput collapse instead.
  - Precisely: it panics when an NI finds no free VC for that many consecutive tries,
    so a saturated but live network does not trigger it.
  - The panic aborts gem5 before the final stats dump. Use `--window-cycles` in
    `sweep.py` to keep partial data, and treat `deadlock_panic` runs as throughput 0
    (Phase 1 note 3).
- **Link statistics.** `NetworkLink::getLinkUtilization()` (`NetworkLink.hh`) holds a
  per-link flit count. `GarnetNetwork::collateStats()` (`GarnetNetwork.cc` ~line 554)
  only sums them into `int_link_utilization`, `ext_in_link_utilization`,
  `ext_out_link_utilization`, `avg_link_utilization`.
- **Random seed.** `Random::globalSeed` defaults to 5489 (`src/base/random.cc`). Python
  binding: `m5.core.seedRandom(seed)` (`src/python/pybind11/core.cc`). The synthetic
  tester seeds each CPU's RNG with `Random::globalSeed + id` in its constructor
  (`src/cpu/testers/garnet_synthetic_traffic/GarnetSyntheticTraffic.cc` line 107), so
  set the seed before `m5.instantiate()`.
- **Useful options.**
  - `configs/example/garnet_synth_traffic.py`: `--synthetic`, `--injectionrate`,
    `--sim-cycles`, `--num-packets-max`, `--single-sender-id`, `--single-dest-id`,
    `--inj-vnet` (0 and 1: 1-flit; 2: 5-flit data; -1: mixed), `--precision`.
  - `configs/network/Network.py`: `--router-latency`, `--link-latency`,
    `--link-width-bits`, `--vcs-per-vnet`, `--routing-algorithm`,
    `--garnet-deadlock-threshold`.
- **Traffic quirk.** `uniform_random` can pick the source as the destination, so
  measured average hops = graph average x (N-1)/N.
- **Build.** `export CXX=$(pwd)/clang++-sdk` (macOS header workaround), then
  `cd gem5 && scons build/NULL/gem5.opt -j$(sysctl -n hw.ncpu)`.
