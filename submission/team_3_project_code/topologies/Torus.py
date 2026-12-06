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

# 2D torus: Mesh_XY plus wraparound links in every row and column.
# Router i hosts cache i and directory i. X links have weight 1 and Y links
# weight 2 (same convention as Mesh_XY), so table routing resolves X first.
# By default there are no dateline VCs: the wraparound rings can deadlock
# near saturation. With --dateline (patched gem5), each row's and column's
# wraparound links are its dateline; X links are dimension 0, Y links 1.
# Every link takes --link-latency cycles; TorusUnfolded and TorusFolded
# override int_latency() to model physical wire lengths.


class Torus(SimpleTopology):
    description = "Torus"

    def __init__(self, controllers):
        # every controller gem5 created (the L1 caches and the directories)
        self.nodes = controllers

    def int_latency(self, options, span):
        """Cycles on a router-to-router link spanning `span` tiles when the
        torus is drawn flat (1 for neighbor links, k - 1 for wraparound)."""
        return options.link_latency

    # called by gem5 to create the routers and links of the network
    def makeTopology(self, options, network, IntLink, ExtLink, Router):
        num_routers = options.num_cpus
        num_rows = options.mesh_rows
        assert num_rows > 0 and num_routers % num_rows == 0
        num_cols = num_routers // num_rows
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

        # router id at (row, col); the modulo is what creates the wraparound
        def rid(row, col):
            return (row % num_rows) * num_cols + (col % num_cols)

        dateline = getattr(options, "dateline", False)
        int_links = []

        # One unidirectional link. dim is 0 for X and 1 for Y; wrap marks the
        # wraparound link, which is the dateline when --dateline is on.
        def add(src, dst, out_dir, in_dir, weight, span, dim, wrap):
            nonlocal link_count
            classes = (
                {"vc_class_dim": dim, "dateline": wrap} if dateline else {}
            )
            int_links.append(
                IntLink(
                    link_id=link_count,
                    src_node=routers[src],
                    dst_node=routers[dst],
                    src_outport=out_dir,
                    dst_inport=in_dir,
                    latency=self.int_latency(options, span),
                    weight=weight,
                    **classes,
                )
            )
            link_count += 1

        # X links: each router to its east neighbor and back (last column wraps)
        for row in range(num_rows):
            for col in range(num_cols):
                here, east = rid(row, col), rid(row, col + 1)
                wrap = col == num_cols - 1
                span = num_cols - 1 if wrap else 1
                add(here, east, "East", "West", 1, span, 0, wrap)
                add(east, here, "West", "East", 1, span, 0, wrap)
        # Y links: each router to its north neighbor and back (last row wraps)
        for row in range(num_rows):
            for col in range(num_cols):
                here, north = rid(row, col), rid(row + 1, col)
                wrap = row == num_rows - 1
                span = num_rows - 1 if wrap else 1
                add(here, north, "North", "South", 2, span, 1, wrap)
                add(north, here, "South", "North", 2, span, 1, wrap)

        network.int_links = int_links
