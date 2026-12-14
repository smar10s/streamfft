# SPDX-License-Identifier: MIT
"""Test fftv_sdf: one variable-length pipe, every size from 8 to 4096.

Each test sets the length, resets, and streams random frames. The output
must match the ideal DFT in log2(N)-bit-reversed order. Odd sizes pass
the radix-2 split; even sizes enter the R2^2 chain part-way down.

The DUT is built twice by the Makefile: once with the four-multiply
complex multiply and once with three. Both must pass the same checks.
"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

from fft_common import align_and_check, expected_stream, run_stream

OUT_W = 20
TOL = 96


async def _start(dut, log2n):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.log2n.value = log2n
    dut.rst_n.value = 0
    dut.din_valid.value = 0
    dut.din_re.value = 0
    dut.din_im.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


async def _random(dut, log2n, count, amp, seed):
    n = 1 << log2n
    await _start(dut, log2n)
    rng = random.Random(seed)
    frames = [([rng.randint(-amp, amp) for _ in range(n)],
               [rng.randint(-amp, amp) for _ in range(n)])
              for _ in range(count)]
    samples = [(re, im) for f in frames for re, im in zip(*f)]
    flush = n + 600
    out = await run_stream(dut, samples, [1] * len(samples), OUT_W, flush)
    exp = expected_stream(frames)
    latency, checked = align_and_check(out, exp, TOL, n + 600)
    dut._log.info(f"N={n}: latency={latency}, {checked} samples")
    return latency


def _make(log2n, count, amp):
    async def body(dut):
        await _random(dut, log2n, count, amp, seed=700 + log2n)
    body.__name__ = f"test_random_n{1 << log2n}"
    body.__qualname__ = body.__name__
    return cocotb.test()(body)


# Small sizes get more frames so the stream is checked past the first one.
for _k, _count in ((3, 8), (4, 8), (5, 6), (6, 6), (7, 4), (8, 4),
                   (9, 3), (10, 3), (11, 2), (12, 2)):
    globals()[f"test_random_n{1 << _k}"] = _make(_k, _count, 100)
