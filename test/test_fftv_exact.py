# SPDX-License-Identifier: MIT
"""fftv_sdf against the integer model, with no tolerance.

The model is `model/streamfft/fixed.py`. Every output sample must match
it exactly.

Each size streams random frames, then a frame of near full-scale values
that overflows the 20-bit output, so saturation is checked too. The
latency is found once on the first frame, then every later sample must
be equal.
"""

import os
import random

import cocotb
import numpy as np
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles

from fft_common import run_stream
from streamfft.fixed import fftv_frame

OUT_W = 20


async def _start(dut, log2n):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    dut.log2n.value = log2n
    dut.rst_n.value = 0
    dut.din_valid.value = 0
    dut.din_re.value = 0
    dut.din_im.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


def _frames(n, seed):
    rng = random.Random(seed)
    out = []
    for amp in (100, 3000, 32767):
        out.append(([rng.randint(-amp, amp) for _ in range(n)],
                    [rng.randint(-amp, amp) for _ in range(n)]))
    # A full-scale tone: the bin saturates the output port.
    t = np.arange(n)
    tone = 32000 * np.exp(2j * np.pi * 3 * t / n)
    out.append(([int(v) for v in np.round(tone.real)],
                [int(v) for v in np.round(tone.imag)]))
    return out


async def _exact(dut, log2n, seed):
    n = 1 << log2n
    await _start(dut, log2n)
    frames = _frames(n, seed)
    samples = [(re, im) for f in frames for re, im in zip(*f)]
    out = await run_stream(dut, samples, [1] * len(samples), OUT_W, n + 600)
    want = []
    for re, im in frames:
        s_re, s_im = fftv_frame(re, im)
        want += list(zip(s_re.tolist(), s_im.tolist()))
    # The pipe is a fixed delay: find it on the first frame, then check all.
    for lat in range(len(out) - len(want) + 1):
        if out[lat:lat + n] == want[:n]:
            break
    else:
        raise AssertionError(f"N={n}: no latency matches the first frame")
    got = out[lat:lat + len(want)]
    bad = [i for i, (g, w) in enumerate(zip(got, want)) if g != w]
    assert not bad, (f"N={n}: {len(bad)} of {len(want)} samples differ, "
                     f"first at {bad[0]}: {got[bad[0]]} != {want[bad[0]]}")
    dut._log.info(f"N={n}: latency {lat}, {len(want)} samples exact")


def _make(log2n):
    async def body(dut):
        await _exact(dut, log2n, seed=900 + log2n)
    body.__name__ = f"test_exact_n{1 << log2n}"
    body.__qualname__ = body.__name__
    return cocotb.test()(body)


for _k in range(3, 13):
    globals()[f"test_exact_n{1 << _k}"] = _make(_k)
