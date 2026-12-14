# SPDX-License-Identifier: MIT
"""Test fft32p_sdf: two pipelined radix-4 pairs and a radix-2 tail.

Natural input, 5-bit-reversed output, gapless and elastic on din_valid.
"""

import cocotb

import fft_stream_tests as suite

N = 32
DATA_W = 24
MAX_LATENCY = 96
FLUSH = 128
TOL = 12


@cocotb.test()
async def test_impulse(dut):
    await suite.impulse(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH)


@cocotb.test()
async def test_shifted_impulse(dut):
    await suite.shifted_impulse(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH)


@cocotb.test()
async def test_dc(dut):
    await suite.dc(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH, amp=30)


@cocotb.test()
async def test_odd_tone(dut):
    await suite.odd_tone(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                         bin_k=5, amp=200)


@cocotb.test()
async def test_random_frames(dut):
    await suite.random_frames(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                              count=8, amp=1000, seed=31)


@cocotb.test()
async def test_valid_gaps(dut):
    await suite.valid_gaps(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                           count=6, amp=600, seed=37)


@cocotb.test()
async def test_long_stream_no_drift(dut):
    await suite.long_stream(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                            count=16, amp=800, seed=41)


@cocotb.test()
async def test_linearity(dut):
    await suite.linearity(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                          amp=300, seed=43)


@cocotb.test()
async def test_blocker(dut):
    await suite.blocker(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                        weak_bin=3, strong_bin=10, weak=20, strong=1000)


@cocotb.test()
async def test_dynamic_range_60db(dut):
    """Strong and weak tones 60 dB apart, strong bin below full scale."""
    await suite.dynamic_range(dut, N, DATA_W, MAX_LATENCY, 32, FLUSH,
                              strong_bin=13, weak_bin=5,
                              strong=4000, weak=4)
