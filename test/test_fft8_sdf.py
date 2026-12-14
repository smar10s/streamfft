# SPDX-License-Identifier: MIT
"""Test fft8_sdf: radix-4 stage pair + W8 twiddle + fft2_sdf.

Natural input, 3-bit-reversed output, gapless and elastic on din_valid.
Expected values come from a DFT stream, not from a second RTL model.
"""

import cocotb

import fft_stream_tests as suite

N = 8
DATA_W = 24
MAX_LATENCY = 32
FLUSH = 64
TOL = 8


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
                         bin_k=3, amp=500)


@cocotb.test()
async def test_random_frames(dut):
    await suite.random_frames(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                              count=8, amp=2000, seed=3)


@cocotb.test()
async def test_valid_gaps(dut):
    await suite.valid_gaps(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                           count=6, amp=800, seed=5)


@cocotb.test()
async def test_long_stream_no_drift(dut):
    await suite.long_stream(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                            count=16, amp=1500, seed=17)


@cocotb.test()
async def test_linearity(dut):
    await suite.linearity(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                          amp=500, seed=23)


@cocotb.test()
async def test_blocker(dut):
    await suite.blocker(dut, N, DATA_W, MAX_LATENCY, TOL, FLUSH,
                        weak_bin=3, strong_bin=6, weak=40, strong=2000)


@cocotb.test()
async def test_dynamic_range_60db(dut):
    """Strong and weak tones 60 dB apart, strong bin below full scale."""
    await suite.dynamic_range(dut, N, DATA_W, MAX_LATENCY, 16, FLUSH,
                              strong_bin=3, weak_bin=5,
                              strong=4000, weak=4)
