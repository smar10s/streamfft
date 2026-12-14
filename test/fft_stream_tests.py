# SPDX-License-Identifier: MIT
"""Shared streaming test bodies for the radix-4 FFT cores.

Each core passes its size, width, and tolerances. The bodies start the
clock, reset the DUT, run one scenario, and assert against the ideal
bit-reversed DFT stream.
"""

import math
import random

import cocotb
from cocotb.clock import Clock

from fft_common import (
    align_and_check,
    bitrev,
    dft_ref,
    expected_stream,
    reset_dut,
    run_stream,
)


async def _start(dut):
    cocotb.start_soon(Clock(dut.clk, 10, unit="ns").start())
    await reset_dut(dut)


def _frames_flat(frames):
    return [(re, im) for f in frames for re, im in zip(*f)]


async def _run(dut, frames, data_w, flush, valids=None):
    samples = _frames_flat(frames)
    if valids is None:
        valids = [1] * len(samples)
    out = await run_stream(dut, samples, valids, data_w, flush)
    return out, expected_stream(frames)


def _random_frames(rng, count, n, amp):
    return [([rng.randint(-amp, amp) for _ in range(n)],
             [rng.randint(-amp, amp) for _ in range(n)])
            for _ in range(count)]


async def impulse(dut, n, data_w, max_lat, tol, flush, amp=1000):
    await _start(dut)
    frames = [([amp] + [0] * (n - 1), [0] * n)] * 4
    out, exp = await _run(dut, frames, data_w, flush)
    latency, _ = align_and_check(out, exp, tol, max_lat)
    dut._log.info(f"impulse: latency={latency}")


async def shifted_impulse(dut, n, data_w, max_lat, tol, flush, amp=1000):
    await _start(dut)
    frames = [([0, amp] + [0] * (n - 2), [0] * n)] * 4
    out, exp = await _run(dut, frames, data_w, flush)
    latency, _ = align_and_check(out, exp, tol, max_lat)
    dut._log.info(f"shifted impulse: latency={latency}")


async def dc(dut, n, data_w, max_lat, tol, flush, amp=1, amp_im=0):
    await _start(dut)
    frames = [([amp] * n, [amp_im] * n)] * 4
    out, exp = await _run(dut, frames, data_w, flush)
    latency, _ = align_and_check(out, exp, tol, max_lat)
    body = out[latency:latency + n]
    assert abs(body[0][0] - amp * n) <= tol, body
    assert abs(body[0][1] - amp_im * n) <= tol, body
    for got in body[1:]:
        assert abs(got[0]) <= tol and abs(got[1]) <= tol, body
    dut._log.info(f"dc: latency={latency}")


async def odd_tone(dut, n, data_w, max_lat, tol, flush, bin_k=5, amp=500):
    await _start(dut)
    x_re = [int(round(amp * math.cos(2 * math.pi * bin_k * m / n)))
            for m in range(n)]
    x_im = [int(round(amp * math.sin(2 * math.pi * bin_k * m / n)))
            for m in range(n)]
    frames = [(x_re, x_im)] * 4
    out, exp = await _run(dut, frames, data_w, flush)
    latency, _ = align_and_check(out, exp, tol, max_lat)

    body = out[latency:latency + n]
    mags = [math.hypot(re, im) for re, im in body]
    peak = max(range(n), key=lambda i: mags[i])
    want_slot = bitrev(bin_k, int(math.log2(n)))
    assert peak == want_slot, f"bin {bin_k} in slot {peak}, want {want_slot}"
    assert mags[peak] > amp * n * 0.9, mags[peak]
    second = max(m for i, m in enumerate(mags) if i != peak)
    assert second < amp * n * 0.1, second
    dut._log.info(f"tone bin {bin_k}: slot {peak}, mag {mags[peak]:.0f}")


async def random_frames(dut, n, data_w, max_lat, tol, flush,
                        count=8, amp=1000, seed=3):
    await _start(dut)
    frames = _random_frames(random.Random(seed), count, n, amp)
    out, exp = await _run(dut, frames, data_w, flush)
    latency, checked = align_and_check(out, exp, tol, max_lat)
    dut._log.info(f"random: latency={latency}, {checked} samples")


async def valid_gaps(dut, n, data_w, max_lat, tol, flush,
                     count=6, amp=800, seed=5):
    await _start(dut)
    rng = random.Random(seed)
    frames = _random_frames(rng, count, n, amp)
    samples, valids = [], []
    for sample in _frames_flat(frames):
        samples.append(sample)
        valids.append(1)
        if rng.random() < 0.5:
            samples.append((0, 0))
            valids.append(0)
    out = await run_stream(dut, samples, valids, data_w, flush)
    exp = expected_stream(frames)
    latency, checked = align_and_check(out, exp, tol, max_lat)
    dut._log.info(f"gaps: latency={latency}, {checked} samples")


async def long_stream(dut, n, data_w, max_lat, tol, flush,
                      count=16, amp=1000, seed=17):
    await _start(dut)
    frames = _random_frames(random.Random(seed), count, n, amp)
    out, exp = await _run(dut, frames, data_w, flush)
    latency, checked = align_and_check(out, exp, tol, max_lat)
    dut._log.info(f"long stream: latency={latency}, {checked} samples")


async def linearity(dut, n, data_w, max_lat, tol, flush, amp=500, seed=23):
    """F(a + b) equals F(a) + F(b) at the same stream latency."""
    await _start(dut)
    rng = random.Random(seed)
    fa = _random_frames(rng, 2, n, amp)
    fb = _random_frames(rng, 2, n, amp)
    fab = [([a + b for a, b in zip(fa[i][0], fb[i][0])],
            [a + b for a, b in zip(fa[i][1], fb[i][1])])
           for i in range(2)]

    out_a, exp_a = await _run(dut, fa, data_w, flush)
    lat_a, _ = align_and_check(out_a, exp_a, tol, max_lat)

    await reset_dut(dut)
    out_b, exp_b = await _run(dut, fb, data_w, flush)
    lat_b, _ = align_and_check(out_b, exp_b, tol, max_lat)
    assert lat_b == lat_a, f"latency changed: {lat_a} vs {lat_b}"

    await reset_dut(dut)
    out_ab, exp_ab = await _run(dut, fab, data_w, flush)
    lat_ab, _ = align_and_check(out_ab, exp_ab, tol, max_lat)
    assert lat_ab == lat_a, f"latency changed: {lat_a} vs {lat_ab}"

    n_out = min(len(out_a), len(out_b), len(out_ab)) - lat_a
    err = 0
    for i in range(n_out):
        sa = out_a[lat_a + i]
        sb = out_b[lat_a + i]
        sab = out_ab[lat_a + i]
        err = max(err, abs(sab[0] - (sa[0] + sb[0])),
                  abs(sab[1] - (sa[1] + sb[1])))
    assert err <= tol, f"linearity error {err} > {tol}"
    dut._log.info(f"linearity: latency={lat_a}, {n_out} samples, err={err}")


async def blocker(dut, n, data_w, max_lat, tol, flush,
                  weak_bin=3, strong_bin=10, weak=40, strong=2000):
    """A weak tone must survive next to a strong one in another bin."""
    await _start(dut)
    x_re = [0] * n
    x_im = [0] * n
    for m in range(n):
        a_weak = 2 * math.pi * weak_bin * m / n
        a_strong = 2 * math.pi * strong_bin * m / n
        x_re[m] = int(round(weak * math.cos(a_weak)
                            + strong * math.cos(a_strong)))
        x_im[m] = int(round(weak * math.sin(a_weak)
                            + strong * math.sin(a_strong)))
    frames = [(x_re, x_im)] * 4
    out, exp = await _run(dut, frames, data_w, flush)
    latency, _ = align_and_check(out, exp, tol, max_lat)

    body = out[latency:latency + n]
    mags = [math.hypot(re, im) for re, im in body]
    bits = int(math.log2(n))
    weak_slot = bitrev(weak_bin, bits)
    strong_slot = bitrev(strong_bin, bits)
    assert mags[strong_slot] > strong * n * 0.9, mags[strong_slot]
    assert mags[weak_slot] > weak * n * 0.8, mags[weak_slot]
    dut._log.info(
        f"blocker: strong {mags[strong_slot]:.0f}, weak {mags[weak_slot]:.0f}")


async def dynamic_range(dut, n, data_w, max_lat, tol, flush,
                        strong_bin, weak_bin, strong, weak,
                        spur_ratio=0.25):
    """Two tones 60 dB apart, with the strong bin below full scale.

    The strong tone must not saturate the output; otherwise clamping
    spreads broadband spurs over the weak bin and the test proves
    nothing. Every other bin must stay well below the weak bin.
    """
    await _start(dut)
    x_re = [0] * n
    x_im = [0] * n
    for m in range(n):
        a_s = 2 * math.pi * strong_bin * m / n
        a_w = 2 * math.pi * weak_bin * m / n
        x_re[m] = int(round(strong * math.cos(a_s)
                            + weak * math.cos(a_w)))
        x_im[m] = int(round(strong * math.sin(a_s)
                            + weak * math.sin(a_w)))

    frames = [(x_re, x_im)] * 4
    out, exp = await _run(dut, frames, data_w, flush)
    latency, _ = align_and_check(out, exp, tol, max_lat)

    body = out[latency:latency + n]
    mags = [math.hypot(re, im) for re, im in body]
    bits = int(math.log2(n))
    strong_slot = bitrev(strong_bin, bits)
    weak_slot = bitrev(weak_bin, bits)

    exp_strong = math.hypot(*exp[strong_slot])
    exp_weak = math.hypot(*exp[weak_slot])
    assert abs(mags[strong_slot] - exp_strong) <= exp_strong * 0.01, (
        f"strong bin {mags[strong_slot]:.0f} vs {exp_strong:.0f}")
    assert abs(mags[weak_slot] - exp_weak) <= exp_weak * 0.10, (
        f"weak bin {mags[weak_slot]:.0f} vs {exp_weak:.0f}")

    spur = max(m for i, m in enumerate(mags)
               if i not in (strong_slot, weak_slot))
    assert spur < exp_weak * spur_ratio, (
        f"worst spur {spur:.0f} > {spur_ratio:.2f} * weak {exp_weak:.0f}")

    ratio_db = 20 * math.log10(strong / weak)
    sfdr_db = 20 * math.log10(exp_strong / max(spur, 1e-9))
    dut._log.info(
        f"dynamic range: {ratio_db:.0f} dB, weak {mags[weak_slot]:.0f}, "
        f"worst spur {spur:.1f}, SFDR {sfdr_db:.1f} dB")
