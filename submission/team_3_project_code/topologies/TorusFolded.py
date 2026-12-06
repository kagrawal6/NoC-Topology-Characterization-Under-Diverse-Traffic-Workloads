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

# Folded torus: routers are interleaved along each row and column so that no
# wire is long, but every router-to-router link spans two tiles. One tile of
# wire costs one link cycle (--link-latency). Routing is unchanged.
# NI links stay at --link-latency (the NI sits next to its router).


class TorusFolded(Torus):
    description = "TorusFolded"

    # only the router-to-router link latency differs from Torus
    def int_latency(self, options, span):
        return options.link_latency * 2
