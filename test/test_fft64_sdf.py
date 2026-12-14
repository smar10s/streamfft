# SPDX-License-Identifier: MIT
"""Test fft64_sdf: three radix-4 stage pairs (64 = 4 * 4 * 4).

Natural input, 6-bit-reversed output, gapless and elastic on din_valid.
Expected values come from a DFT stream, not from a second RTL model.
"""

import cocotb

import fft_stream_tests as suite

N = 64
DATA_W = 24
MAX_LATENCY = 160
FLUSH = 256
TOL = 12


@cocotb.test()
async def test_impulse(dut):
    await suite.impulse(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH)


@cocotb.test()
async def test_shifted_impulse(dut):
    await suite.shifted_impulse(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH)


@cocotb.test()
async def test_dc(dut):
    await suite.dc(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH, amp=100)


@cocotb.test()
async def test_odd_tone(dut):
    await suite.odd_tone(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                         bin_k=21, amp=500)


@cocotb.test()
async def test_random_frames(dut):
    await suite.random_frames(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                              count=8, amp=2000, seed=64)


@cocotb.test()
async def test_valid_gaps(dut):
    await suite.valid_gaps(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                           count=6, amp=800, seed=65)


@cocotb.test()
async def test_long_stream_no_drift(dut):
    await suite.long_stream(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                            count=16, amp=1500, seed=66)


@cocotb.test()
async def test_linearity(dut):
    await suite.linearity(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                          amp=500, seed=67)


@cocotb.test()
async def test_blocker(dut):
    await suite.blocker(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                        weak_bin=21, strong_bin=43, weak=40, strong=2000)


@cocotb.test()
async def test_dynamic_range_60db(dut):
    """Strong and weak tones 60 dB apart, strong bin below full scale."""
    await suite.dynamic_range(dut, N, DATA_W, MAX_LATENCY, 64, FLUSH,
                              strong_bin=21, weak_bin=43,
                              strong=4000, weak=4)
