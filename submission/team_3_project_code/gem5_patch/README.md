# gem5_patch/

`gem5-dateline.patch` adds dateline virtual-channel classes to Garnet, so a
Ring or Torus can be run deadlock-free. Only the dateline experiments need it;
everything else also runs on unpatched gem5.

Garnet normally lets a packet use any free VC on every hop, so the wraparound
links of a ring create cyclic channel dependencies, and the network can
deadlock near saturation. With the patch, each Ring/Torus link can be given a
dimension and a dateline flag. On those links the VCs are split into two
halves. A packet uses the lower half until it crosses the dateline link of
its dimension, and the upper half after that. This makes the dependency graph
acyclic, at the cost of half the VCs per class.

**Applying.** The patch is for gem5 commit `f5c5a6e` (25.1.0.1); we have not
tested other versions.

```bash
cd gem5 && git apply ../gem5_patch/gem5-dateline.patch
```

Then rebuild (see Setup in the main README). The patch changes 8 files in
`src/mem/ruby/network/garnet/`. The text at the top of the patch file lists
what changed in each file; `git apply` ignores it.

**Using it.** Pass `--dateline` to `simulation/sweep.py`. Our Ring and Torus
topology files then set the link parameters. The VC count must be even. Without
`--dateline`, every link keeps the default (off), and gem5 gives exactly the
same results as unpatched gem5. We checked this by rerunning 219 runs.

`GEM5_LICENSE` is gem5's license. It still covers the patched files; only the
+/- lines in the patch are ours.
