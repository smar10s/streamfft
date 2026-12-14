# SPDX-License-Identifier: MIT
"""Headroom test for fft128_sdf with the output clamp disabled.

OUT_W is overridden to 24 in the sim build so full-scale 16-bit input
reaches the measurement. This proves DATA_W=24 covers IN_W + log2(N) + 1
without an output clamp hiding an internal overflow.
"""

import cocotb

import fft_stream_tests as suite

N = 128
OUT_W = 24
MAX_LATENCY = 160
FLUSH = 256


@cocotb.test()
async def test_impulse_full_scale(dut):
    await suite.impulse(dut, N, OUT_W, MAX_LATENCY, 16, FLUSH, amp=32767)


@cocotb.test()
async def test_random_full_scale(dut):
    await suite.random_frames(dut, N, OUT_W, MAX_LATENCY, 1024, FLUSH,
                              count=4, amp=20000, seed=151)


@cocotb.test()
async def test_dynamic_range_60db_full_scale(dut):
    await suite.dynamic_range(dut, N, OUT_W, MAX_LATENCY, 4096, FLUSH,
                              strong_bin=21, weak_bin=5,
                              strong=30000, weak=30)


@cocotb.test()
async def test_dc_full_scale(dut):
    """Worst-case real sum: every sample at the 16-bit positive limit."""
    await suite.dc(dut, N, OUT_W, MAX_LATENCY, 512, FLUSH, amp=32767)


@cocotb.test()
async def test_complex_dc_full_scale(dut):
    """Worst-case complex bin: 32767+j32767 on every sample."""
    await suite.dc(dut, N, OUT_W, MAX_LATENCY, 512, FLUSH,
                   amp=32767, amp_im=32767)
