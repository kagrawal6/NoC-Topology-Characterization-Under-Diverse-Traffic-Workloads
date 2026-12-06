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

from topologies.BaseTopology import SimpleTopology

from m5.objects import *
from m5.params import *

# Bidirectional ring of num_cpus routers. Router i hosts cache i and directory i.
# All links have weight 1, so table routing takes the shortest direction
# (ties at distance N/2 are broken randomly per hop).
# By default there are no dateline VCs: the ring has cyclic channel
# dependencies and can deadlock near saturation. With --dateline (patched
# gem5), the links between routers N-1 and 0 are the dateline.


class Ring(SimpleTopology):
    description = "Ring"

    def __init__(self, controllers):
        # every controller gem5 created (the L1 caches and the directories)
        self.nodes = controllers

    # called by gem5 to create the routers and links of the network
    def makeTopology(self, options, network, IntLink, ExtLink, Router):
        num_routers = options.num_cpus
        link_latency = options.link_latency
        router_latency = options.router_latency

        # one router per core
        routers = [
            Router(router_id=i, latency=router_latency)
            for i in range(num_routers)
        ]
        network.routers = routers

        link_count = 0
        ext_links = []
        # NI links: controller i goes to router i mod N, so cache i and
        # directory i share router i
        for i, n in enumerate(self.nodes):
            ext_links.append(
                ExtLink(
                    link_id=link_count,
                    ext_node=n,
                    int_node=routers[i % num_routers],
                    latency=link_latency,
                )
            )
            link_count += 1
        network.ext_links = ext_links

        dateline = getattr(options, "dateline", False)
        int_links = []
        # one link pair per neighboring router pair: clockwise and back
        for i in range(num_routers):
            nxt = (i + 1) % num_routers
            # patched gem5 only: the ring is dimension 0, and the link between
            # router N-1 and router 0 is the dateline
            classes = (
                {"vc_class_dim": 0, "dateline": nxt == 0} if dateline else {}
            )
            for src, dst, out_dir, in_dir in [
                (i, nxt, "CW", "CCW"),
                (nxt, i, "CCW", "CW"),
            ]:
                int_links.append(
                    IntLink(
                        link_id=link_count,
                        src_node=routers[src],
                        dst_node=routers[dst],
                        src_outport=out_dir,
                        dst_inport=in_dir,
                        latency=link_latency,
                        weight=1,  # equal weights: routing takes the fewest hops
                        **classes,
                    )
                )
                link_count += 1
        network.int_links = int_links
