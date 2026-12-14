# SPDX-License-Identifier: MIT
"""Test the streaming radix-2 SDF stage (fft2_sdf).

Contract under test:
  - natural input, natural output (the 1-bit reversal is the identity)
  - one complex sample per clock, din_valid may gap
  - no per-transform reset or fill gate: frames follow each other
  - the transform is defined over the sequence of valid samples

The first dout_valid after reset is pipeline fill and is discarded.
"""

import math
import random

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, ClockCycles, Timer

DATA_W = 24
N = 2


def to_signed(v, bits):
    v = int(v) & ((1 << bits) - 1)
    if v >= (1 << (bits - 1)):
        v -= 1 << bits
    return v


def dft_ref(x_re, x_im):
    X_re, X_im = [], []
    for k in range(len(x_re)):
        sr = si = 0.0
        for n in range(len(x_re)):
            a = -2.0 * math.pi * k * n / len(x_re)
            sr += x_re[n] * math.cos(a) - x_im[n] * math.sin(a)
            si += x_re[n] * math.sin(a) + x_im[n] * math.cos(a)
        X_re.append(int(round(sr)))
        X_im.append(int(round(si)))
    return X_re, X_im


async def reset_dut(dut):
    dut.rst_n.value = 0
    dut.din_valid.value = 0
    dut.din_re.value = 0
    dut.din_im.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


async def run_stream(dut, samples, valids, flush=4):
    """Drive one value per clock, capture every dout_valid.

    samples: list of (re, im). Ignored when valids[i] is 0.
    valids:  list of 0/1, same length.
    flush:   valid zero samples appended to drain the last output. The
             stage advances on valid samples, not clocks, so a gap cannot
             flush a pending result.

    Output is captured one clock after the input that produced it.
    """
    out = []
    seq = list(zip(samples, valids))
    seq += [((0, 0), 1)] * flush

    for (re, im), valid in seq:
        dut.din_valid.value = valid
        dut.din_re.value = re & ((1 << DATA_W) - 1)
        dut.din_im.value = im & ((1 << DATA_W) - 1)
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        if int(dut.dout_valid.value) == 1:
            out.append((
                to_signed(int(dut.dout_re.value), DATA_W),
                to_signed(int(dut.dout_im.value), DATA_W),
            ))

    dut.din_valid.value = 0
    dut.din_re.value = 0
    dut.din_im.value = 0
    return out


def expected_frames(frames):
    """Concatenate each frame's DFT, natural order."""
    out = []
    for x_re, x_im in frames:
        X_re, X_im = dft_ref(x_re, x_im)
        out.extend(zip(X_re, X_im))
    return out


async def check_frames(dut, frames, valids=None, log=None):
    flat = [(xr, xi) for f in frames for xr, xi in zip(*f)]
    samples = [p for p in flat]
    if valids is None:
        valids = [1] * len(samples)
    out = await run_stream(dut, samples, valids)

    assert out, "no output produced"
    body = out[1:]
    want = expected_frames(frames)
    assert len(body) >= len(want), f"truncated: {len(body)} < {len(want)}"
    for i, (got, exp) in enumerate(zip(body, want)):
        assert got == exp, f"sample {i}: got {got} expected {exp}"
    if log:
        log.info(f"{len(want)} outputs checked")
    return body


@cocotb.test()
async def test_impulse(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    await check_frames(dut, [([1000, 0], [0, 0])], log=dut._log)


@cocotb.test()
async def test_dc(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    await check_frames(dut, [([100, 100], [0, 0])], log=dut._log)


@cocotb.test()
async def test_alternating(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    await check_frames(dut, [([500, -500], [0, 0])], log=dut._log)


@cocotb.test()
async def test_shifted_impulse(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    await check_frames(dut, [([0, 1000], [0, 0])], log=dut._log)


@cocotb.test()
async def test_random_single_frame(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    rng = random.Random(7)
    frame = ([rng.randint(-2000, 2000) for _ in range(N)],
             [rng.randint(-2000, 2000) for _ in range(N)])
    await check_frames(dut, [frame], log=dut._log)


@cocotb.test()
async def test_continuous_frames(dut):
    """Six different frames back to back, no reset between them."""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    rng = random.Random(11)
    frames = [([rng.randint(-500, 500) for _ in range(N)],
               [rng.randint(-500, 500) for _ in range(N)]) for _ in range(6)]
    await check_frames(dut, frames, log=dut._log)


@cocotb.test()
async def test_valid_gaps_inside_frame(dut):
    """Gaps must neither drop, duplicate, nor misalign valid samples."""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    x_re = [300, -900]
    x_im = [-200, 700]

    samples = []
    valids = []
    for xr, xi in zip(x_re, x_im):
        samples.extend([(xr, xi), (0, 0), (0, 0)])
        valids.extend([1, 0, 0])

    out = await run_stream(dut, samples, valids)
    assert len(out) >= 3, f"expected fill + 2 data outputs, got {out}"
    X_re, X_im = dft_ref(x_re, x_im)
    assert out[1] == (X_re[0], X_im[0]), out
    assert out[2] == (X_re[1], X_im[1]), out


@cocotb.test()
async def test_gaps_between_frames(dut):
    """Frame boundary crossed by an idle cycle keeps alignment."""
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)
    frames = [([1000, 0], [0, 0]), ([0, 1000], [0, 0])]
    flat = [(xr, xi) for f in frames for xr, xi in zip(*f)]
    samples = [flat[0], (0, 0), flat[1], flat[2], flat[3]]
    valids = [1, 0, 1, 1, 1]

    out = await run_stream(dut, samples, valids)
    want = expected_frames(frames)
    assert len(out) - 1 >= len(want), f"output count {len(out)}"
    assert out[1:1 + len(want)] == want, f"got {out[1:]} want {want}"
