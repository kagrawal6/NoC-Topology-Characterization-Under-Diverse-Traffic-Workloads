# Authors: Steve Cho and Kushal Agrawal
# 18-755 Networks in the Real World, Fall 2026, Carnegie Mellon University
#
# AI acknowledgment:
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.
#
# gem5 topology config (follows the structure of gem5's configs/topologies/
# Mesh_XY.py). simulation/sweep.py symlinks it into gem5/configs/topologies and
# gem5 loads it by class name via --topology. Never run directly.

from topologies.Torus import Torus

# Torus drawn flat on the k x k tile grid: neighbor links span one tile and
# each row's and column's wraparound link spans k - 1 tiles. One tile of wire
# costs one link cycle (--link-latency). Routing and weights are unchanged, so
# packets still take the wraparound link whenever it is fewer hops.
# NI links stay at --link-latency (the NI sits next to its router).


class TorusUnfolded(Torus):
    description = "TorusUnfolded"

    # only the router-to-router link latency differs from Torus
    def int_latency(self, options, span):
        return options.link_latency * span
