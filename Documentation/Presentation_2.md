# Final Presentation: Review and Suggestions

Review of the draft deck (12 slides, Dec 2 talk, **6 minutes**) against the professor's
presentation spec and the data in this repo. The professor also flagged that the
Milestone 1 slides were too crammed, so most suggestions remove text, not add it.

New slide-ready figures: `figures/presentation/` (made by
`analysis/presentation_figures.py`, dark theme matching the deck). See
[Figures](#6-figures).

---

## 1. Summary

The deck is already in good shape: the story (predict → verify → where the graph fails →
real chips) matches the spec, and almost every number is correct. What to do:

1. **Fix 3 factual issues:**
   - The "63%" on the Limitations slide.
   - "West first" on the routing slide.
   - The "more VCs per dateline class" fix on the Limitations slide.
2. **Fill the 2 placeholders:** Kushal's contributions, and the "Year" footer.
3. **Cut text** on the Overview, Approach, Limitations and Conclusion slides.
4. **Add the impact number** the spec asks for. The model scores all 32 cases in
   **~0.01 s**; the gem5 sweep for the same cases took **~45 min on 15 cores**.
5. **Use 2–3 of the new figures:**
   - Limitations: `limitation_contention.png`.
   - Real world: `realworld_scaling.png`.
   - Optionally Result 3: `result3_dateline.png`.
6. **Hit 5:45, not 6:00.** Rehearse with a timer; the budget is in Section 2.

---

## 2. Time budget (6 min = 360 s)

11 presented slides + references (not presented). Target **~5:45** to leave slack.

| # | Slide | Time | Cumulative |
|---|---|---|---|
| 0 | Title (names, course) | 5 s | 0:05 |
| 1 | Overview | 30 s | 0:35 |
| 2 | Prior Work | 30 s | 1:05 |
| 3 | Approach | 35 s | 1:40 |
| 4 | Importance of Routing | 30 s | 2:10 |
| 5 | Result 1 · Throughput | 30 s | 2:40 |
| 6 | Result 2 · Latency | 35 s | 3:15 |
| 7 | Result 3 · Deadlock | 40 s | 3:55 |
| 8 | Limitations | 25 s | 4:20 |
| 9 | Real-World Significance | 35 s | 4:55 |
| 10 | Conclusion & Future Work | 25 s | 5:20 |
| 11 | Contributions & Lessons | 20 s | 5:40 |
| 12 | References | 0 s (leave up for Q&A) | — |

If you run long, the cheapest cut is to merge slide 4 into slide 5. Show the mesh
picture on the left and the error bars on the right; that saves about 20 s.

---

## 3. Spec checklist

| Professor's spec | Covered by | Status |
|---|---|---|
| Goal: what is the problem? | 1 | ✅ |
| Goal: main tasks? | 1 (Predict / Verify / Analysis boxes) | ✅ |
| Prior work, put project in perspective | 2 | ✅ |
| Approach: main steps | 3, 4 | ✅ |
| Approach: tasks and assumptions | 3 (assumptions line) | ✅ |
| Results: main results | 5, 6, 7 | ✅ |
| Results: interpret in real-world context | bottom bars on 5–7, slide 9 | ✅ |
| Results: tie back to initial motivation | 9 col. 3, 10 | ⚠️ make explicit: "predict without simulating" → show the speed number |
| Results: limitations **and possible solutions** | 8 | ⚠️ fix the 63% and the Ring-transpose row |
| Conclusion: main ideas and findings | 10 | ✅ (use 0.027, see below) |
| Conclusion: **impact of your work** | — | ❌ missing: add one line |
| Conclusion: future extensions | 10 | ✅ |
| Contributions: who did what | 11 | ❌ Kushal column is a placeholder |
| Lessons learned | 11 | ✅ |

---

## 4. Fact check of the draft (against the repo data)

| Slide | Claim | Verdict | Source |
|---|---|---|---|
| 3 | 15,000+ runs, 4 × 8 × 40 | ✅ ~16.7k runs total | `results/*.csv` |
| 4 | Betweenness 0.77 / ours 0.33 / gem5 0.35 | ✅ | `results/phase2_baselines.csv` (Mesh_XY, transpose) |
| 4 | 3 flows share one link | ✅ link (1,0)→(0,0): flows from (1,0), (2,0), (3,0) | `noc_model.link_loads` |
| 4 | "West first" | ⚠️ that is the name of a *different* routing algorithm (west-first turn model). Say **"X first, then Y"** | — |
| 5 | 0.356 / 0.243 / 0.174 / 0.078 / 0.027 | ✅ | `Milestone_2.md` Phase 1 results; `phase2_baselines.csv` |
| 5 | "decreases error by more than 50%" | ✅ but undersold: 0.174 → 0.078 is 2.2×; 0.174 → 0.027 is **6.4×** | — |
| 6 | 9.02 / 10.03 / 10.03 / 11.02; 0.02 vs 1.29 cycles; 5 of 8 | ✅ | `results/phase2_wire_summary.csv` (`t0_sim`) |
| 7 | 4 of 4 loops deadlocked; 0 of 13 (1,365 runs) | ✅ | `results/phase3_cdg_summary.csv` |
| 7 | 246 → 35 of 420 | ✅ the 35 left are all one case: Ring transpose, 4 VCs, offered load ≥ 0.25 | `results/phase3_dateline_stress_vc*.csv` |
| 8 | "63% of predicted limit" | ❌ **misleading** (see below) | `results/phase2_vc_summary.csv` |
| 8 | "Only 75% even with 4× buffers" | ✅ 16 VCs: saturation 0.75 (throughput levels off at 0.74) | same |
| 8 | Ring transpose fix: "more VCs per dateline class" | ❌ **not supported**: at 2 VCs (1 per class) it survived; at 4 VCs it deadlocked | `Milestone_2.md` Phase 3 results |
| 9 | Ring 0.5 → 0.125, Mesh 1.0 → 0.5 at 64 cores | ✅ model only (label it) | `noc_model.routed_saturation` |
| 10 | "Throughput error 0.078" | ⚠️ inconsistent with slide 5's best number. Use **0.027** (or say "0.078 from routing alone, 0.027 with injection limit") | — |

**Why 63% is misleading.** Mesh uniform at 4 VCs saturates at 0.625, and 63% is
0.625 / 1.0. But at 4 VCs our model already predicts 0.8, because of the injection limit
(4 VCs / 5). Part of that 63% is therefore something we *do* model. The clean router
contention number is the 16-VC one, where injection is not the limit: gem5 levels off
at **0.74 vs. 1.0 predicted**. Use that one number and drop 63%.

---

## 5. Slide-by-slide suggestions

Format: **Keep** / **Change** / **Remove** / **Add**, then a one-line speaker note.

### Slide 0: Title (not in the attachments)
- Check that it has the title, both names, course (18-755), and date. Don't spend time
  on it; say names and go.

### Slide 1: Overview
- **Change** footer "Year" → "2026".
- **Remove** one bullet level to de-cram. Suggested 3 bullets:
  - NoC = the on-chip network linking cores, caches and memory; more cores → it becomes the bottleneck
  - Intel moved Xeon from a ring to a mesh (Skylake-SP) as core counts grew
  - Simulating is slow. The NoC is a graph: can we predict from the graph instead?
- **Change** box 1: "Throughput, latency **and deadlock** from the graph alone" (deadlock is
  Result 3, so promise it here).
- Speaker note: "Choosing a NoC topology normally means hours of simulation; we ask how
  much the graph alone can tell you."

### Slide 2: Prior Work
- **Keep** the three-column layout and the "Our Work" box; it puts the project in perspective.
- **Change** the bordered "Pande et al., Bakhoda et al." line to match the other two columns
  (no box).
- **Change** "Utilizes slow simulation" → "Rely on slow simulation".
- **Change** "Our Work" bullets:
  - Routing-aware, like the models
  - Cheap, like the graph metrics (milliseconds, no training)
  - Checked head-to-head against both in gem5
- Speaker note: "Graph metrics are fast but assume traffic spreads out ideally; real routers
  use one fixed path. Queueing/ML models follow routing but need detailed parameters or
  training. We sit in between."

### Slide 3: Approach
- **Keep** the flow (inputs → load on every link → outputs).
- **Change** "Throughput = 1 / busiest-link load" → "= 1 / busiest-link load
  (capped by injection limit)". Slide 5 uses the injection limit, so introduce it here.
- **Change** the Assumptions line to: "16 cores · 1-flit packets · 4 virtual channels ·
  1-cycle routers · synthetic traffic · deterministic routing". The last item matters:
  it is the assumption that makes the model work, and future work relaxes it.
- **Remove** nothing else; the slide is dense but it is the map for the rest of the talk.
- Speaker note: "We trace every packet along the path the router actually uses, add up the
  load per link, and the busiest link sets throughput. We checked this against 15,000+ gem5
  runs."

### Slide 4: Importance of Routing (best slide, keep)
- **Change** "West first, one shared link" → "X first, then Y: 3 flows share one link".
- **Change** the unit "pkts/node/cycle" → "packets/node/cycle" (match slides 5 and 6).
- Speaker note: "Betweenness assumes traffic spreads over all paths and predicts 0.77. XY routing
  puts three flows on one link, so we predict 0.33. gem5 measures 0.35."

### Slide 5: Result 1 · Throughput
- **Change** title → **"Following the routing cuts error 6× vs. the best graph metric"**
  (0.174 → 0.027), or keep "more than 50%" if you prefer a conservative claim.
- **Add** a one-line footnote: "Injection limit = measured hardware cap: a core injects at most
  VCs/5 packets per cycle (0.8 with 4 VCs)." Without it, the audience doesn't know what
  "+ injection limit" means.
- **Keep** the bars (faster to read in 30 s than a scatter). Use
  `presentation/result1_accuracy.png` as a backup slide if someone asks "on which cases?".
- Speaker note: "Across 27 cases, routing-aware load is 2× more accurate than the best graph
  metric, and 6× with the injection limit."

### Slide 6: Result 2 · Latency
- **Keep** as is; it is clear.
- **Change** bar labels to explain the layouts in place:
  - "Torus, long wrap wires" → "Torus, flat layout (long wrap wires)"
  - "Torus, folded layout" → "Torus, folded (every link 2 tiles)"
- **Add** small grey text under the subtitle: "1 tile of wire = 1 cycle".
- Speaker note: "Count hops and the torus wins. Lay it on a flat chip, and the wraparound
  wires are long: it ties the mesh, and the folded layout real chips use is slower on 5 of
  8 patterns. Our routed-path model predicts these latencies within 0.02 cycles."

### Slide 7: Result 3 · Deadlock
- **Keep** the CDG drawing and the two "loop / no loop" boxes; they are the core result.
- **Option A (minimal):** keep the third box, but say in speech that the 35 remaining
  deadlocks are one case under heavy overload.
- **Option B (recommended, less text):** replace the third box ("246 → 35 of 420") with
  `presentation/result3_dateline.png`. It shows the fix in one glance: without the
  dateline the ring delivers nothing past 0.35; with it, it keeps delivering. Move the
  246 → 35 number to the speaker notes.
- Speaker note: "The topology graph can't see deadlock, but a second graph can: link-to-link
  dependencies. Every case with a loop deadlocked; none without did. Breaking the loop with
  dateline virtual channels, which we added to gem5, removes the collapse."
- Be honest if asked: the dateline trades some peak throughput (Ring 0.33 → 0.25 at
  8 VCs) for never collapsing.

### Slide 8: Limitations
- **Change** the left box: replace "63%" with
  `presentation/limitation_contention.png`, or the text "**74%** — even with 16 virtual
  channels, a mesh under uniform traffic tops out at 0.74 vs. 1.0 predicted. Packets
  collide inside routers, which no graph models."
- **Remove** the "Ring transpose deadlocks under heavy overload" row. It is too niche for 6
  minutes, and its fix ("more VCs per dateline class") is contradicted by our data.
- **Keep** 3 rows:
  - Router contention → per-link queueing model (Ogras, Kiasari)
  - Synthetic, steady traffic → real application traces
  - 16 cores, 1-flit packets → 64-core, multi-flit runs
- Speaker note: "Where the graph still fails is inside the router: contention costs about a
  quarter of the throughput, and no graph metric sees it."

### Slide 9: Real-World Significance
- **Column 1 (Intel ring → mesh):** replace the text bullets with
  `presentation/realworld_scaling.png`, or add the torus to the text. Label it
  "model prediction, not simulated".
  - Ring 0.5 → 0.125 (÷4)
  - Mesh 1.0 → 0.5 (÷2)
  - Torus 1.0 → 1.0 (same)
- **Column 2 (torus cost):** "Folded torus slower than mesh on 5 of 8" repeats slide 6.
  Replace it with the trade-off the scaling figure shows:
  - Keeps full capacity at 64 cores…
  - …but pays with long wires (slide 6) and extra buffer classes to avoid deadlock (slide 7)
  - Google TPU v4 accepts that cost: 3D torus
- **Column 3 (designers):** **add the speed number**; this is the "impact" the spec asks for:
  - "Model: all 32 cases + deadlock check in ~0.01 s; gem5: ~45 min on 15 cores"
  - Find the bottleneck link without simulating; simulate only where routers contend
- Speaker note: "Our model explains Intel's move: at 64 cores a ring loses 4× its capacity, a
  mesh only 2×. A torus keeps it, which is why TPUs use one, but it pays in wires and
  deadlock buffers. Designers can screen these options in milliseconds."

### Slide 10: Conclusion & Future Work
- **Change** findings bullet 1 → "Throughput error **0.027** vs. 0.17–0.36 for graph metrics".
- **Add** an "Impact" line (spec requirement), e.g. in the Main Idea box: "Screen topology
  and routing choices in milliseconds; keep simulation for router contention."
- **Change** Future Work to 3 bullets (no overlap with slide 8):
  - Queueing model for router contention
  - Real application traces and 64-core runs
  - Adaptive routing (our model assumes one fixed path per packet)
- Speaker note: "Once the graph follows the routing rules, it predicts throughput, latency
  and deadlock; what's left is contention inside the router."

### Slide 11: Contributions & Lessons Learned
- **Change** Kushal's placeholder "[final-phase work]". Suggested wording; please confirm
  the split between you:
  - Simulation sweeps and method (seeds, warm-up, long runs)
  - Wire-length and virtual-channel experiments
  - Deadlock analysis and gem5 dateline patch
- **Keep** Lessons; optionally tighten the third: "A simulator patch must reproduce old
  results exactly".
- Speaker note: one sentence each, then the lessons.

### Slide 12: References
- **Change** footer "Network in the Real World" → "Networks in the Real World".
- **Add** B. Towles and W. J. Dally, "Worst-case traffic for oblivious routing functions,"
  SPAA 2002. Our busiest-link model rests on it (channel load under a fixed routing
  function).

### Backup slides (after References, for Q&A only)
1. `presentation/result1_accuracy.png`: predicted vs. gem5 for every case.
2. `presentation/result3_dateline.png`, if not used on slide 7.
3. `cdg.png` panel C: loop vs. deadlock for all 32 topology × pattern cases.
4. `vc_sweep.png`: answers "isn't it just buffer size?"

---

## 6. Figures

### New, slide-ready (dark theme, `figures/presentation/`)

Regenerate with `python analysis/presentation_figures.py`.

**Result 1 (backup): predicted vs. gem5, best graph metric vs. ours.** Orange point is
the Mesh transpose case from slide 4.

![Result 1 accuracy](../figures/presentation/result1_accuracy.png)

**Result 3 (slide 7, option B): the dateline removes the collapse.**

![Result 3 dateline](../figures/presentation/result3_dateline.png)

**Limitations (slide 8): router contention.**

![Limitation contention](../figures/presentation/limitation_contention.png)

**Real world (slide 9): 16 → 64 cores, model prediction.**

![Real-world scaling](../figures/presentation/realworld_scaling.png)

### Figures from `Milestone_2.md` (paper style, white background)

Better suited to the report than to slides, except as backups.

**Baseline comparison (RQ2 headline, report Fig.)**

![Baseline comparison](../figures/baseline_comparison.png)

**Channel dependency graphs (RQ3, report Fig.)**

![Channel dependency graphs](../figures/cdg.png)

**Dateline results (RQ3, report Fig.)**

![Dateline results](../figures/dateline.png)

### Other figures in `figures/`

| File | What it shows | Use |
|---|---|---|
| `wire_latency.png` | Wire-length latency and bandwidth | Report (RQ1); slide 6 already shows the same as native bars |
| `vc_sweep.png` | Saturation vs. virtual channels | Report; backup slide |
| `latency_vs_load.png` | Queueing-model latency curves | Report appendix / skip |
| `networks.png` | The 4 topologies, edge betweenness | Report method section |
| `prelim_results.png` | Milestone 1 data | Superseded; don't use |

---

## 7. Where each slide number comes from (for both of us)

| Number | File |
|---|---|
| MAE 0.356 / 0.243 / 0.174 / 0.078 / 0.027 | `results/phase2_baselines.csv` (`eval27` rows); `Documentation/Milestone_2.md` Phase 1 results |
| 0.77 / 0.33 / 0.35 (Mesh transpose) | `results/phase2_baselines.csv` |
| 9.02 / 10.03 / 11.02 cycles; 0.02 vs. 1.29; 5 of 8 | `results/phase2_wire_summary.csv` (`t0_sim`); `Milestone_2.md` 2.3 |
| 4 of 4, 0 of 13, 1,365 runs | `results/phase3_cdg_summary.csv`; `Milestone_2.md` Phase 3 |
| 246 → 35 of 420 | `results/phase3_dateline_stress_vc*.csv`; `Milestone_2.md` 3.3 |
| 0.74 / 0.75 at 16 VCs | `results/phase2_vc16.csv`, `results/phase2_vc_summary.csv` |
| 16 → 64-core capacities | `analysis/noc_model.py` (`routed_saturation`, k = 4 vs 8) |
| ~0.01 s model vs. ~45 min gem5 | timed `noc_model` on all 32 cases; `Milestone_2.md` Phase 1 tooling |
