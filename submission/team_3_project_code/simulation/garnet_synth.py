# Copyright (c) 2016 Georgia Institute of Technology
# All rights reserved.
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are
# met: redistributions of source code must retain the above copyright
# notice, this list of conditions and the following disclaimer;
# redistributions in binary form must reproduce the above copyright
# notice, this list of conditions and the following disclaimer in the
# documentation and/or other materials provided with the distribution;
# neither the name of the copyright holders nor the names of its
# contributors may be used to endorse or promote products derived from
# this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
# "AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
# LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR
# A PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
# OWNER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
# SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT
# LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE,
# DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY
# THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
# (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
#
# Author: Tushar Krishna
#
# ---------------------------------------------------------------------------
# Modified for our 18-755 project (Networks in the Real World, Fall 2026,
# Carnegie Mellon University) by Steve Cho and Kushal Agrawal, starting from
# gem5/configs/example/garnet_synth_traffic.py in gem5 25.1.0.1. The original
# copyright and license above still apply; only the four options below and
# the warm-up/window loop at the end are our changes.
#
# AI acknowledgment (for our changes only):
# We used ChatGPT, Claude, and Cursor to help write and debug parts of this
# code, explain concepts, and improve the comments and documentation.
# We take responsibility for the code, experiments, and results.
#
# Role in the project: gem5 runs this config once per simulation. We do not
# call it by hand; simulation/sweep.py builds the command line. It creates one
# GarnetSyntheticTraffic tester per core, wires them to the Ruby/Garnet
# network chosen by --topology, and runs until the tester's --sim-cycles
# (which, despite the name, gem5 compares against ticks).
#
# Additions (all off by default, so default runs match the original script):
#   --seed          reseed gem5's RNGs (injection decisions, uniform-random
#                   destinations) and libc rand() (Garnet's routing
#                   tie-breaks in RoutingUnit::lookupRoutingTable).
#   --warmup-ticks  run this long, then reset all stats before measuring.
#   --window-ticks  after warm-up, dump and reset stats every window, so
#                   stats.txt holds one block per window (throughput over
#                   time, used to tell deadlock from saturation).
#   --dateline      dateline VC classes on Ring and Torus links; needs gem5
#                   built with gem5_patch/gem5-dateline.patch. The option is
#                   read by topologies/Ring.py and topologies/Torus.py, which
#                   mark the wraparound links as datelines.

import argparse
import ctypes
import os
import sys

import m5
from m5.defines import buildEnv
from m5.objects import *
from m5.util import addToPath

# gem5's configs/ folder (gem5 sits next to simulation/ in the repo root), so
# that gem5's own common/ and ruby/ config helpers can be imported below
GEM5_CONFIGS = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "gem5",
    "configs",
)
addToPath(GEM5_CONFIGS)

from common import Options
from ruby import Ruby

parser = argparse.ArgumentParser()
Options.addNoISAOptions(parser)

parser.add_argument(
    "--synthetic",
    default="uniform_random",
    choices=[
        "uniform_random",
        "tornado",
        "bit_complement",
        "bit_reverse",
        "bit_rotation",
        "neighbor",
        "shuffle",
        "transpose",
    ],
)

parser.add_argument(
    "-i",
    "--injectionrate",
    type=float,
    default=0.1,
    metavar="I",
    help="Injection rate in packets per cycle per node. \
                        Takes decimal value between 0 to 1 (eg. 0.225). \
                        Number of digits after 0 depends upon --precision.",
)

parser.add_argument(
    "--precision",
    type=int,
    default=3,
    help="Number of digits of precision after decimal point\
                        for injection rate",
)

parser.add_argument(
    "--sim-cycles", type=int, default=1000, help="Number of simulation cycles"
)

parser.add_argument(
    "--num-packets-max",
    type=int,
    default=-1,
    help="Stop injecting after --num-packets-max.\
                        Set to -1 to disable.",
)

parser.add_argument(
    "--single-sender-id",
    type=int,
    default=-1,
    help="Only inject from this sender.\
                        Set to -1 to disable.",
)

parser.add_argument(
    "--single-dest-id",
    type=int,
    default=-1,
    help="Only send to this destination.\
                        Set to -1 to disable.",
)

parser.add_argument(
    "--inj-vnet",
    type=int,
    default=-1,
    choices=[-1, 0, 1, 2],
    help="Only inject in this vnet (0, 1 or 2).\
                        0 and 1 are 1-flit, 2 is 5-flit.\
                        Set to -1 to inject randomly in all vnets.",
)

parser.add_argument(
    "--seed",
    type=int,
    default=None,
    help="Seed for gem5's RNGs and libc rand(). Default: gem5's defaults.",
)

parser.add_argument(
    "--warmup-ticks",
    type=int,
    default=0,
    help="Reset stats after this many ticks. Must be less than "
    "--sim-cycles (which the tester compares against curTick()).",
)

parser.add_argument(
    "--window-ticks",
    type=int,
    default=0,
    help="After warm-up, dump and reset stats every this many ticks.",
)

parser.add_argument(
    "--dateline",
    action="store_true",
    help="Split each vnet's VCs into two dateline classes on ring links "
    "(topologies/Ring.py, Torus.py). Needs an even --vcs-per-vnet.",
)

#
# Add the ruby specific and protocol specific options
#
Ruby.define_options(parser)

args = parser.parse_args()

if args.warmup_ticks and args.warmup_ticks >= args.sim_cycles:
    sys.exit("--warmup-ticks must be less than --sim-cycles")

# Must happen before the testers are constructed: each tester seeds its own
# RNG with globalSeed + id in its constructor, while reseeding afterwards
# would give every live RNG the same seed.
if args.seed is not None:
    from _m5.core import seedRandom

    seedRandom(args.seed)

# one synthetic traffic generator per core; each sends packets to the
# directories at --injectionrate following the --synthetic pattern
cpus = [
    GarnetSyntheticTraffic(
        num_packets_max=args.num_packets_max,
        single_sender=args.single_sender_id,
        single_dest=args.single_dest_id,
        sim_cycles=args.sim_cycles,
        traffic_type=args.synthetic,
        inj_rate=args.injectionrate,
        inj_vnet=args.inj_vnet,
        precision=args.precision,
        num_dest=args.num_dirs,
    )
    for i in range(args.num_cpus)
]

# create the desired simulated system
system = System(cpu=cpus, mem_ranges=[AddrRange(args.mem_size)])


# Create a top-level voltage domain and clock domain
system.voltage_domain = VoltageDomain(voltage=args.sys_voltage)

system.clk_domain = SrcClockDomain(
    clock=args.sys_clock, voltage_domain=system.voltage_domain
)

Ruby.create_system(args, False, system)

# Create a seperate clock domain for Ruby
system.ruby.clk_domain = SrcClockDomain(
    clock=args.ruby_clock, voltage_domain=system.voltage_domain
)

i = 0
for ruby_port in system.ruby._cpu_ports:
    #
    # Tie the cpu test ports to the ruby cpu port
    #
    cpus[i].test = ruby_port.in_ports
    i += 1

# -----------------------
# run simulation
# -----------------------

root = Root(full_system=False, system=system)
root.system.mem_mode = "timing"

# Not much point in this being higher than the L1 latency
m5.ticks.setGlobalFrequency("1ps")

# instantiate configuration
m5.instantiate()

# Garnet's RoutingUnit breaks ties between equal-weight output links with
# libc rand(), which gem5's seedRandom() does not touch, so seed it here too.
if args.seed is not None:
    ctypes.CDLL(None).srand(args.seed)

TICK_LIMIT = "simulate() limit reached"

# Warm-up: run without measuring so buffers reach steady state, then throw
# those statistics away. Packets in flight at the reset still count when
# they arrive later.
if args.warmup_ticks:
    exit_event = m5.simulate(args.warmup_ticks)
    if exit_event.getCause() != TICK_LIMIT:
        sys.exit(f"warm-up ended early: {exit_event.getCause()}")
    m5.stats.reset()

if args.window_ticks:
    # The tester ends the run at --sim-cycles; the final partial window is
    # written by gem5's normal stats dump at exit.
    while True:
        exit_event = m5.simulate(args.window_ticks)
        if exit_event.getCause() != TICK_LIMIT:
            break
        m5.stats.dump()
        m5.stats.reset()
else:
    # simulate until program terminates
    exit_event = m5.simulate(args.abs_max_tick)

print("Exiting @ tick", m5.curTick(), "because", exit_event.getCause())
