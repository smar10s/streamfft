# SPDX-License-Identifier: MIT
"""Test fft128_sdf: radix-4 stage pair + W128 twiddle + fft32_sdf.

Natural input, 7-bit-reversed output, gapless and elastic on din_valid.
The output saturates to OUT_W bits; internal arithmetic keeps DATA_W.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

import fft_stream_tests as suite
from fft_common import (
    align_and_check,
    expected_stream,
    reset_dut,
    run_stream,
)

N = 128
IN_W = 16
OUT_W = 20
MAX_LATENCY = 160
FLUSH = 256
TOL = 12


@cocotb.test()
async def test_impulse(dut):
    await suite.impulse(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH)


@cocotb.test()
async def test_shifted_impulse(dut):
    await suite.shifted_impulse(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH)


@cocotb.test()
async def test_dc(dut):
    await suite.dc(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH, amp=100)


@cocotb.test()
async def test_odd_tone(dut):
    await suite.odd_tone(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH,
                         bin_k=21, amp=100)


@cocotb.test()
async def test_random_frames(dut):
    await suite.random_frames(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH,
                              count=8, amp=100, seed=127)


@cocotb.test()
async def test_valid_gaps(dut):
    await suite.valid_gaps(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH,
                           count=4, amp=80, seed=131)


@cocotb.test()
async def test_long_stream_no_drift(dut):
    await suite.long_stream(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH,
                            count=8, amp=100, seed=137)


@cocotb.test()
async def test_linearity(dut):
    await suite.linearity(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH,
                          amp=50, seed=139)


@cocotb.test()
async def test_blocker(dut):
    await suite.blocker(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH,
                        weak_bin=3, strong_bin=21, weak=10, strong=200)


@cocotb.test()
async def test_dynamic_range_60db(dut):
    """Strong and weak tones 60 dB apart, strong bin below full scale."""
    await suite.dynamic_range(dut, N, OUT_W, MAX_LATENCY, 64, FLUSH,
                              strong_bin=21, weak_bin=5,
                              strong=4000, weak=4)


@cocotb.test()
async def test_output_saturation(dut):
    """Only the output clamps; internal growth has room."""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)

    hi = (1 << (OUT_W - 1)) - 1
    lo = -(1 << (OUT_W - 1))
    frames = [([8000] * N, [0] * N), ([-8000] * N, [0] * N)] * 2
    exp = [(max(lo, min(hi, re)), max(lo, min(hi, im)))
           for re, im in expected_stream(frames)]
    out = await run_stream(
        dut,
        [(re, im) for f in frames for re, im in zip(*f)],
        [1] * (2 * 2 * N),
        OUT_W,
        FLUSH,
    )
    latency, checked = align_and_check(out, exp, 4, MAX_LATENCY)
    dut._log.info(f"saturation: latency={latency}, {checked} samples")


@cocotb.test()
async def test_reset_mid_stream_flush(dut):
    """A mid-stream reset leaves stale delays; 2N valid samples recover."""
    import random

    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    rng = random.Random(151)

    pre = [([rng.randint(-500, 500) for _ in range(N)],
            [rng.randint(-500, 500) for _ in range(N)]) for _ in range(2)]
    pre_flat = [(re, im) for f in pre for re, im in zip(*f)]
    await run_stream(dut, pre_flat, [1] * len(pre_flat), OUT_W, FLUSH)

    dut.rst_n.value = 0
    dut.din_valid.value = 0
    dut.din_re.value = 0
    dut.din_im.value = 0
    await ClockCycles(dut.clk, 3)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)

    zeros = [(0, 0)] * (2 * N)
    await run_stream(dut, zeros, [1] * len(zeros), OUT_W, FLUSH)

    frames = [([rng.randint(-500, 500) for _ in range(N)],
               [rng.randint(-500, 500) for _ in range(N)]) for _ in range(2)]
    flat = [(re, im) for f in frames for re, im in zip(*f)]
    out = await run_stream(dut, flat, [1] * len(flat), OUT_W, FLUSH)

    exp = expected_stream(frames)
    latency, checked = align_and_check(out, exp, TOL, 2 * N)
    dut._log.info(
        f"reset recovery: latency={latency} (<= {2 * N}), {checked} samples")
