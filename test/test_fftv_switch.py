# SPDX-License-Identifier: MIT
"""Test fftv_sdf length switching, and measure what a switch costs.

The engine shares one pipe across classes by time, so it changes length
between blocks. Each stage counts its own valid inputs and wraps at its
own size. Changing length without a reset leaves the new entry stage
mid-frame, which corrupts every later output. A flush alone cannot fix
that, because the pipe only advances on valid input.

The switch protocol is therefore: flush with zeros until the last real
frame is out, pulse reset, then set the new length. The pipe latency is
N - 1 valid samples, so the flush is N - 1 samples of the old length.
That flush is the switch cost. Reset is a few clocks.

Each test runs a sequence of lengths through one pipe with that
protocol, checks every output against the ideal DFT, and asserts the
flush needed is exactly N - 1.
"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, RisingEdge, Timer

from fft_common import align_and_check, expected_stream, to_signed

OUT_W = 20
TOL = 96
AMP = 100
TAIL_CLOCKS = 64      # idle clocks to drain the clocked register stages
RESET_CLOCKS = 3


def _frames(rng, log2n, count):
    n = 1 << log2n
    return [([rng.randint(-AMP, AMP) for _ in range(n)],
             [rng.randint(-AMP, AMP) for _ in range(n)])
            for _ in range(count)]


async def _clock(dut, out, valid, re=0, im=0):
    """One clock with the given input. Capture any output sample."""
    mask = (1 << len(dut.din_re)) - 1
    dut.din_valid.value = valid
    dut.din_re.value = re & mask
    dut.din_im.value = im & mask
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    if int(dut.dout_valid.value) == 1:
        w = len(dut.dout_re)
        out.append((to_signed(int(dut.dout_re.value), w),
                    to_signed(int(dut.dout_im.value), w)))


async def _segment(dut, rng, log2n, flush):
    """Frames at one length, then a zero flush. Returns outputs and frames."""
    n = 1 << log2n
    frames = _frames(rng, log2n, 3 if n < 1024 else 2)
    out = []
    for f_re, f_im in frames:
        for re, im in zip(f_re, f_im):
            await _clock(dut, out, 1, re, im)
    for _ in range(flush):
        await _clock(dut, out, 1)
    for _ in range(TAIL_CLOCKS):
        await _clock(dut, out, 0)
    return out, frames


async def _switch(dut, log2n):
    """The switch: reset for a few clocks, with the new length set."""
    dut.log2n.value = log2n
    dut.rst_n.value = 0
    dut.din_valid.value = 0
    await ClockCycles(dut.clk, RESET_CLOCKS)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 1)


async def _switch_run(dut, sequence, seed):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.din_re.value = 0
    dut.din_im.value = 0
    rng = random.Random(seed)
    for i, log2n in enumerate(sequence):
        n = 1 << log2n
        await _switch(dut, log2n)
        # The minimum flush: the pipe latency, N - 1 valid samples.
        out, frames = await _segment(dut, rng, log2n, flush=n - 1)
        exp = expected_stream(frames)
        latency, checked = align_and_check(out, exp, TOL, n + 64)
        assert checked == len(exp), (
            f"seg{i} N={n}: {checked} of {len(exp)} samples came out")
        assert latency == n - 1, f"seg{i} N={n}: latency {latency} != N-1"
        dut._log.info(f"seg{i} N={n}: latency {latency}, all "
                      f"{checked} samples correct; switch cost {n - 1} "
                      f"samples + {RESET_CLOCKS} reset clocks")


@cocotb.test()
async def test_switch_down_up(dut):
    """Long to short and back, the scheduler's commonest moves."""
    await _switch_run(dut, [12, 5, 12], seed=901)


@cocotb.test()
async def test_switch_odd_even(dut):
    """Odd sizes use the radix-2 split; even sizes bypass it."""
    await _switch_run(dut, [11, 8, 9, 10, 7], seed=902)


@cocotb.test()
async def test_switch_every_size(dut):
    """A class-batched schedule visits every SF once per block."""
    await _switch_run(dut, [5, 6, 7, 8, 9, 10, 11, 12, 3, 4], seed=903)
