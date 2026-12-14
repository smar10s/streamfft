# SPDX-License-Identifier: MIT
"""Test fft4096_sdf: six radix-4 stages, natural in, 12-bit-reversed out.

4096 = 4^6, so there is no radix-2 tail. Every stage but the last carries a W_N twiddle.

Inputs are held well below full scale. The internal width is 24 bits,
and a 4096-point transform grows the data by 12 bits.
"""

import cocotb

import fft_stream_tests as suite

N = 4096
OUT_W = 20
MAX_LATENCY = N + 512
FLUSH = N + 512
TOL = 96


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
                              count=4, amp=100, seed=409)


@cocotb.test()
async def test_long_stream_no_drift(dut):
    await suite.long_stream(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH,
                            count=6, amp=100, seed=419)


@cocotb.test()
async def test_linearity(dut):
    await suite.linearity(dut, N, OUT_W, MAX_LATENCY, TOL, FLUSH,
                          amp=50, seed=421)
