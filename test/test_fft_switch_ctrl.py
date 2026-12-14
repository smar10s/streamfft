# SPDX-License-Identifier: MIT
"""Tests for the FFT length-switch sequencer.

The sequence is fixed by the pipe: flush the old frame with N-1 valid
zeros, drain, then hold reset for three clocks with the new length. A
wrong flush leaves the new frame mid-slot; a short reset corrupts it.
"""

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge, ClockCycles, Timer

INIT_LOG2N = 12


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value = 1
    dut.start.value = 0
    dut.log2n_new.value = 0
    await ClockCycles(dut.clk, 4)
    dut.rst.value = 0
    await ClockCycles(dut.clk, 2)


async def do_switch(dut, new_len):
    dut.log2n_new.value = new_len
    dut.start.value = 1
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    dut.start.value = 0

    flush, reset, busy, done = 0, 0, 0, 0
    for _ in range((1 << 12) + 256):
        await FallingEdge(dut.clk)
        await Timer(1, unit="ns")
        flush += int(dut.flush.value)
        reset += int(dut.pipe_rst.value)
        busy += int(dut.busy.value)
        done += int(dut.done.value)
        if int(dut.done.value):
            break
        await RisingEdge(dut.clk)
    return flush, reset, busy, done


@cocotb.test()
async def test_init_length(dut):
    await start(dut)
    assert int(dut.log2n.value) == INIT_LOG2N, int(dut.log2n.value)
    assert int(dut.busy.value) == 0
    assert int(dut.pipe_rst.value) == 0


@cocotb.test()
async def test_flush_and_reset_lengths(dut):
    await start(dut)
    flush, reset, busy, done = await do_switch(dut, 7)
    assert flush == (1 << INIT_LOG2N) - 1, flush
    assert reset == 3, reset
    assert busy >= flush + 3, busy
    assert done == 1, done
    assert int(dut.log2n.value) == 7, int(dut.log2n.value)

    flush, reset, busy, done = await do_switch(dut, 5)
    assert flush == (1 << 7) - 1, flush
    assert reset == 3, reset
    assert done == 1, done
    assert int(dut.log2n.value) == 5, int(dut.log2n.value)
