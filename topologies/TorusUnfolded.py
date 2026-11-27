from topologies.Torus import Torus

# Torus drawn flat on the k x k tile grid: neighbor links span one tile and
# each row's and column's wraparound link spans k - 1 tiles. One tile of wire
# costs one link cycle (--link-latency). Routing and weights are unchanged, so
# packets still take the wraparound link whenever it is fewer hops.
# NI links stay at --link-latency (the NI sits next to its router).


class TorusUnfolded(Torus):
    description = "TorusUnfolded"

    def int_latency(self, options, span):
        return options.link_latency * span
