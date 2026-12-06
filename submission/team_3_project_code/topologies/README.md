# topologies/

gem5 topology files for the networks gem5 does not ship with. Mesh_XY is
gem5's own (`gem5/configs/topologies/Mesh_XY.py`). `simulation/sweep.py`
symlinks these files into `gem5/configs/topologies/`, and gem5 picks one by
class name through `--topology`. They only run inside gem5.

| File | Network |
|---|---|
| `Ring.py` | bidirectional ring; the shortest way around, ties broken at random per hop |
| `Torus.py` | 2D torus: Mesh_XY plus wraparound links in every row and column |
| `TorusUnfolded.py` | Torus drawn flat: wraparound links span k-1 tiles (3 cycles at k = 4) |
| `TorusFolded.py` | Torus with interleaved routers: every link spans 2 tiles (2 cycles) |
| `Tree.py` | binary tree; cores on the leaves, internal routers only forward |

All files follow the structure of `Mesh_XY.py`:

* Router i hosts core i's cache and directory controllers (on the Tree,
  leaf i does).
* Each physical link is two unidirectional `IntLink`s.
* Garnet's table routing picks the path with the lowest total link weight.
  On the Torus, X links have weight 1 and Y links weight 2, which gives XY
  routing, the same as Mesh_XY. On the Ring every link has weight 1, so
  packets take the shortest way around.
* Link latency is `--link-latency` (1 cycle by default). The two Torus layouts
  only override `int_latency()` to multiply it by the wire length in tiles.

**Dateline VCs.** With `--dateline` (patched gem5 only), Ring and Torus links
get two extra parameters. `vc_class_dim` is 0 for X links and 1 for Y links
(always 0 on the Ring). `dateline` marks the wraparound links. A packet
switches to the upper half of the VCs after crossing the dateline in that
dimension, which breaks the cyclic channel dependency. See `gem5_patch/`.

**Adding a topology.** Copy the closest file, change `makeTopology()`, and
give the class and the file the same name. Use link weights to steer table
routing. Then run it with
`python3 simulation/sweep.py --topologies YourTopology ...`. If it is laid out
on a grid and reads `--mesh-rows`, add it to `GRID_TOPOLOGIES` in `sweep.py`
(other topologies get `--mesh-rows=0`). For model predictions, also add it to
`build()` and `garnet_routing()` in `analysis/noc_model.py`.
