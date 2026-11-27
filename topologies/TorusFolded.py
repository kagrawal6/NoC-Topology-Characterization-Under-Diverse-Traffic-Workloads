from topologies.Torus import Torus

# Folded torus: routers are interleaved along each row and column so that no
# wire is long, but every router-to-router link spans two tiles. One tile of
# wire costs one link cycle (--link-latency). Routing is unchanged.
# NI links stay at --link-latency (the NI sits next to its router).


class TorusFolded(Torus):
    description = "TorusFolded"

    def int_latency(self, options, span):
        return options.link_latency * 2
