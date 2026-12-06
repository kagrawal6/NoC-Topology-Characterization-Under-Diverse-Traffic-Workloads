# Presentation Script: Kushal (Approach → Limitations)

**Target: 3:30 for 9 slides** (about 500 words, ~145 words/min, which leaves room to
point and pause).
Times in brackets are targets; the running total is at the end of each slide.
**Bold** words are the ones to stress.

---

## Slide 1: Approach — Graph Prediction → Simulation Verification [30 s · 0:30]

> Our approach has two halves: **predict from the graph**, then **verify in simulation**.
> We take three inputs: the topology, the **routing rule the hardware actually uses**,
> like XY on mesh and torus, and a traffic pattern. We trace every packet along its
> real path and count the load on each link. The **busiest link** sets throughput, the
> routed path plus wire delay sets latency, and a **loop** in the channel dependency
> graph signals deadlock. We checked all of this against **over 15,000 gem5 runs**.

*(Point at the three output boxes as you name them; don't read the assumptions line.)*

---

## Slide 2: Importance of Routing [25 s · 0:55]

> Here's why routing matters. Take a mesh with transpose traffic. **Betweenness**
> assumes traffic spreads over every shortest path, so it predicts **0.77**. But real
> routers use XY: **X first, then Y**. That funnels **three flows onto this one link**,
> so we predict **0.33**, and gem5 measures **0.35**. Same graph; the routing decides
> where the bottleneck is.

*(Point at the orange link. The slide still says "West first"; change it to
"X first, then Y" before the talk.)*

---

## Slide 3: Result 1 — Throughput (bars) [25 s · 1:20]

> Across 27 cases, this is each predictor's error against gem5. The standard graph
> metrics are off by **0.17 to 0.36**. Following the routing alone cuts that to
> **0.078**. Adding one measured hardware limit, how fast a core can inject, brings it
> to **0.027**: **six times better** than the best graph metric. Real chips route with
> fixed rules, so following them finds the real hotspot.

---

## Slide 4: Result 1 — Throughput (scatter) [15 s · 1:35]

> Here is every case. The dashed line is a perfect prediction. Betweenness **scatters
> off the line** — the orange point is the mesh transpose case from before. Ours sit
> **almost on the line**.

*(Keep this one short: it is the same result, just shown per case.)*

---

## Slide 5: Result 2 — Latency [30 s · 2:05]

> Now latency. Counting hops, the **torus wins**: 9 cycles versus 10 for the mesh. But on
> a flat chip, the torus's wraparound links are **long wires**. Charge one cycle per
> tile of wire, and the torus **ties** the mesh. The folded layout real chips use is
> **slower than the mesh on 5 of 8 patterns**. Our model predicts these latencies within
> **0.02 cycles**; hop count alone is off by 1.3.

---

## Slide 6: Result 3 — Deadlock (CDG) [30 s · 2:35]

> The topology graph **can't see deadlock**, but a second graph can: the **channel
> dependency graph**. An arrow means a packet holding one link waits for the next, so a
> **loop** means packets can wait on each other **forever**. Every case with a loop
> deadlocked; **none of the 13 without one did**, across 1,365 runs. To fix it, we added
> **dateline virtual channels** to gem5, which break the loop.

---

## Slide 7: Result 3 — Deadlock (dateline graph) [20 s · 2:55]

> Here's a ring. Without the dateline, past 0.35 the network **stops completely**:
> nothing gets delivered. With the dateline it saturates but **keeps delivering**. That's
> the real cost: rings and tori need **extra buffer classes**, and a mesh with XY never
> pays it.

---

## Slide 8: Limitations (74%) [20 s · 3:15]

> So where does the graph still fail? **Inside the router.** Even with 16 virtual
> channels, a mesh under uniform traffic reaches only **74%** of our prediction, because
> packets **collide inside routers**. A queueing model could capture that. We also used
> synthetic traffic and 16 cores; real traces and 64-core runs are next.

---

## Slide 9: Limitations (graph) [15 s · 3:30]

> You can see it here: gem5 follows the prediction, then **flattens at 0.74**. That
> shaded gap is router contention, the one thing no graph sees. With that, I'll hand
> over to Steve.

*(Change the hand-off line if someone else presents the next slide.)*

---

## If you're running long

Cut in this order (saves ~30 s total):
1. Slide 4: say only "Here's every case: theirs scatter, ours sit on the line." (–7 s)
2. Slide 8: drop the last sentence; the table already shows the fixes. (–8 s)
3. Slide 5: drop "hop count alone is off by 1.3". (–5 s)
4. Slide 1: drop "We checked all of this…"; the check bar is on screen. (–5 s)

## Likely questions (one-line answers)

- **"35 runs still deadlocked with the dateline?"** One case only: Ring transpose with
  4 virtual channels, at loads far above its saturation point. At or near saturation it
  is fine, and with 2 virtual channels it survived even heavy overload.
- **"Why is the dateline's peak lower than without it?"** Splitting the buffers into two
  classes costs some peak throughput (0.33 → 0.25), but it never collapses.
- **"Where does the injection limit come from?"** We measured it: a core can inject at
  most VCs/5 packets per cycle (0.8 with 4 VCs), on every topology.
- **"What's a folded torus?"** The routers are reordered so no wire is long, but then
  every link spans 2 tiles.
- **"Isn't the 74% just buffer size?"** No: going from 4 to 16 virtual channels only
  raised it from 63% to 74% of the prediction; the rest of the gap is contention.
