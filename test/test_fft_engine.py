# SPDX-License-Identifier: MIT
"""Tests for the parameterized FFT engine wrapper.

The wrapper owns the pipe count, the input backoff and the per-pipe
length switch. Each test warms a pipe up through the switch sequencer,
then checks a three-frame stream against the ideal DFT.

The switch sequencer itself is checked separately in
``test_fft_switch_ctrl.py``: flush length, reset width and done timing.
"""

import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, FallingEdge, ClockCycles, Timer

from fft_common import align_and_check, expected_stream, to_signed

TOL = 96
AMP = 200
RESET_CLOCKS = 5


def frames(rng, log2n, amp, count=3):
    n = 1 << log2n
    return [([rng.randint(-amp, amp) for _ in range(n)],
             [rng.randint(-amp, amp) for _ in range(n)])
            for _ in range(count)]


def capture(dut, outs, pipes):
    valid = int(dut.out_valid.value)
    if not valid:
        return
    w = len(dut.out_re) // pipes
    mask = (1 << w) - 1
    re_word = int(dut.out_re.value)
    im_word = int(dut.out_im.value)
    for i in range(pipes):
        if (valid >> i) & 1:
            outs[i].append((
                to_signed((re_word >> (i * w)) & mask, w),
                to_signed((im_word >> (i * w)) & mask, w)))


async def start(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.rst.value = 1
    dut.sw_start.value = 0
    dut.sw_log2n.value = 0
    dut.in_valid.value = 0
    dut.in_re.value = 0
    dut.in_im.value = 0
    await ClockCycles(dut.clk, RESET_CLOCKS)
    dut.rst.value = 0
    await ClockCycles(dut.clk, 2)


async def feed(dut, outs, pipes, in_w, re, im, valid=1):
    mask = (1 << in_w) - 1
    word_re = 0
    word_im = 0
    for i in range(pipes):
        word_re |= (re & mask) << (i * in_w)
        word_im |= (im & mask) << (i * in_w)
    dut.in_valid.value = ((1 << pipes) - 1) if valid else 0
    dut.in_re.value = word_re
    dut.in_im.value = word_im
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    capture(dut, outs, pipes)


async def warmup(dut, log2n, pipes):
    sink = [[] for _ in range(pipes)]
    dut.sw_log2n.value = sum(log2n << (4 * i) for i in range(pipes))
    dut.sw_start.value = (1 << pipes) - 1
    await RisingEdge(dut.clk)
    await Timer(1, unit="ns")
    dut.sw_start.value = 0
    for _ in range((1 << 12) + 256):
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        capture(dut, sink, pipes)
        if int(dut.sw_done.value) == (1 << pipes) - 1:
            return
    raise AssertionError("warmup switch never completed")


def check(out, frames_, log2n):
    exp = expected_stream(frames_)
    latency, checked = align_and_check(out, exp, TOL, (1 << log2n) + 256)
    assert checked == len(exp), f"{checked} of {len(exp)} outputs"
    assert latency < (1 << log2n) + 256, latency


async def run_frames(dut, rng, log2n, amp, pipes, in_w):
    outs = [[] for _ in range(pipes)]
    frames_ = frames(rng, log2n, amp)
    for f_re, f_im in frames_:
        for re, im in zip(f_re, f_im):
            await feed(dut, outs, pipes, in_w, re, im)
    for _ in range((1 << log2n) - 1):
        await feed(dut, outs, pipes, in_w, 0, 0)
    for _ in range(64):
        await feed(dut, outs, pipes, in_w, 0, 0, valid=0)
    return outs, frames_


@cocotb.test()
async def test_switch_warmup_and_stream(dut):
    await start(dut)
    pipes = len(dut.in_valid)
    assert pipes == 1, pipes
    in_w = len(dut.in_re) // pipes
    await warmup(dut, 7, pipes)
    outs, frames_ = await run_frames(dut, random.Random(7001), 7, AMP,
                                     pipes, in_w)
    check(outs[0], frames_, 7)


@cocotb.test()
async def test_pipe_count(dut):
    await start(dut)
    pipes = len(dut.in_valid)
    assert pipes == 2, pipes
    in_w = len(dut.in_re) // pipes
    await warmup(dut, 6, pipes)
    outs, frames_ = await run_frames(dut, random.Random(7002), 6, AMP,
                                     pipes, in_w)
    for p in range(pipes):
        check(outs[p], frames_, 6)


@cocotb.test()
async def test_backoff(dut):
    await start(dut)
    pipes = len(dut.in_valid)
    assert int(dut.BACKOFF.value) == 1
    in_w = len(dut.in_re) // pipes
    await warmup(dut, 7, pipes)
    outs, frames_ = await run_frames(dut, random.Random(7003), 7, AMP,
                                     pipes, in_w)
    backoff = int(dut.BACKOFF.value)
    shifted = [([v >> backoff for v in re], [v >> backoff for v in im])
               for re, im in frames_]
    check(outs[0], shifted, 7)
