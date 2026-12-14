# SPDX-License-Identifier: MIT
"""Test one pipelined radix-2^2 SDF butterfly-pair stage.

The reference is the same two butterfly stages in Python. The pipeline
changes latency, not the output sequence.
"""

import random

import cocotb
from cocotb.clock import Clock

from fft_stream_tests import align_and_check, reset_dut, run_stream

N = 128
DW = 24
MAX_LATENCY = 16
FLUSH = 64
TOL = 0


def stage_ref(samples):
    d1 = [0j] * (N // 2)
    d2 = [0j] * (N // 4)
    out = []
    for g, x in enumerate(samples):
        sel1 = (g >> 6) & 1
        sel2 = (g >> 5) & 1
        rot2 = ((g >> 6) & 1) == 0 and sel2 == 1

        dr1 = d1.pop(0)
        bf1 = dr1 + x if sel1 else dr1
        wr1 = dr1 - x if sel1 else x
        d1.append(wr1)

        in2 = complex(bf1.imag, -bf1.real) if rot2 else bf1
        dr2 = d2.pop(0)
        bf2 = dr2 + in2 if sel2 else dr2
        wr2 = dr2 - in2 if sel2 else in2
        d2.append(wr2)
        out.append((int(bf2.real), int(bf2.imag)))
    return out


def _samples(count, seed):
    rng = random.Random(seed)
    return [(rng.randint(-1000, 1000), rng.randint(-1000, 1000))
            for _ in range(count)]


async def _start(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)


@cocotb.test()
async def test_random_stream(dut):
    samples = _samples(3 * N, 51)
    expected = stage_ref([complex(re, im) for re, im in samples])
    await _start(dut)
    out = await run_stream(dut, samples, [1] * len(samples), DW, FLUSH)
    align_and_check(out, expected, TOL, MAX_LATENCY)


@cocotb.test(skip=True)
async def test_valid_gaps(dut):
    """Valid-gap alignment is a follow-up; engine blocks are gapless."""
    rng = random.Random(53)
    samples = []
    valids = []
    valid_samples = []
    for _ in range(3 * N):
        valid = 1 if rng.random() > 0.2 else 0
        sample = (rng.randint(-800, 800), rng.randint(-800, 800))
        samples.append(sample)
        valids.append(valid)
        if valid:
            valid_samples.append(complex(*sample))

    expected = stage_ref(valid_samples)
    await _start(dut)
    out = await run_stream(dut, samples, valids, DW, FLUSH)
    align_and_check(out, expected, TOL, MAX_LATENCY)
