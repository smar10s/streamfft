# SPDX-License-Identifier: MIT
"""Shared cocotb helpers for the streaming FFT cores."""

import math

from cocotb.triggers import RisingEdge, ClockCycles, Timer


def to_signed(v, bits):
    v = int(v) & ((1 << bits) - 1)
    if v >= (1 << (bits - 1)):
        v -= 1 << bits
    return v


def fft_ref(x_re, x_im):
    """Ideal DFT in O(N log N), for sizes where the direct sum is too slow.

    Iterative radix-2 Cooley-Tukey, natural order out. The direct DFT is
    kept as the small-N oracle.
    """
    n_pts = len(x_re)
    bits = int(math.log2(n_pts))
    x = [complex(re, im) for re, im in zip(x_re, x_im)]

    for i in range(n_pts):
        j = bitrev(i, bits)
        if j > i:
            x[i], x[j] = x[j], x[i]

    size = 2
    while size <= n_pts:
        half = size // 2
        step = -2.0 * math.pi / size
        tw = [complex(math.cos(step * k), math.sin(step * k))
              for k in range(half)]
        for start in range(0, n_pts, size):
            for k in range(half):
                a = x[start + k]
                b = x[start + k + half] * tw[k]
                x[start + k] = a + b
                x[start + k + half] = a - b
        size *= 2

    return ([int(round(v.real)) for v in x],
            [int(round(v.imag)) for v in x])


def dft_ref(x_re, x_im):
    if len(x_re) >= 1024:
        return fft_ref(x_re, x_im)
    n_pts = len(x_re)
    out_re, out_im = [], []
    for k in range(n_pts):
        sr = si = 0.0
        for n in range(n_pts):
            a = -2.0 * math.pi * k * n / n_pts
            sr += x_re[n] * math.cos(a) - x_im[n] * math.sin(a)
            si += x_re[n] * math.sin(a) + x_im[n] * math.cos(a)
        out_re.append(int(round(sr)))
        out_im.append(int(round(si)))
    return out_re, out_im


def bitrev(k, bits):
    out = 0
    for _ in range(bits):
        out = (out << 1) | (k & 1)
        k >>= 1
    return out


def bitrev_order(n_pts):
    bits = int(math.log2(n_pts))
    return [bitrev(p, bits) for p in range(n_pts)]


def expected_stream(frames):
    """Ideal output stream for continuous frames, bit-reversed order."""
    n_pts = len(frames[0][0])
    order = bitrev_order(n_pts)
    stream = []
    for x_re, x_im in frames:
        X_re, X_im = dft_ref(x_re, x_im)
        stream.extend((X_re[k], X_im[k]) for k in order)
    return stream


async def reset_dut(dut):
    dut.rst_n.value = 0
    dut.din_valid.value = 0
    dut.din_re.value = 0
    dut.din_im.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2)


async def run_stream(dut, samples, valids, _data_w, flush):
    """Drive one sample per clock, capture every dout_valid.

    Input and output widths come from the DUT ports, not from the caller:
    fft128 has IN_W=16 and OUT_W=20. flush valid zero samples are
    appended. The cores advance on valid samples, not clocks, so idle
    cycles cannot drain a pending result.
    """
    out = []
    seq = list(zip(samples, valids)) + [((0, 0), 1)] * flush
    in_w = len(dut.din_re)
    out_w = len(dut.dout_re)
    mask = (1 << in_w) - 1

    for (re, im), valid in seq:
        dut.din_valid.value = valid
        dut.din_re.value = re & mask
        dut.din_im.value = im & mask
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        if int(dut.dout_valid.value) == 1:
            out.append((
                to_signed(int(dut.dout_re.value), out_w),
                to_signed(int(dut.dout_im.value), out_w),
            ))

    dut.din_valid.value = 0
    dut.din_re.value = 0
    dut.din_im.value = 0
    return out


def _max_err(got, expected):
    err = 0
    for (gr, gi), (er, ei) in zip(got, expected):
        err = max(err, abs(gr - er), abs(gi - ei))
    return err


def align_and_check(out, expected, tol, max_latency=64):
    """Find the constant stream latency, then reject any later mismatch.

    A streaming FFT is a fixed delay, so once the delay is found every
    output must match the ideal stream. Checking past the first frame is
    what catches drift.

    An SDF pipeline delays by about one block, so max_latency can be
    larger than a frame at big N. Use a short probe window around the
    expected stream's peak: a flat or sparse frame can have an all-zero
    prefix, and a zero prefix matches the fill at a wrong latency.
    """
    peak = max(range(len(expected)), key=lambda i: abs(expected[i][0])
               + abs(expected[i][1]))
    start = max(0, peak - 16)
    probe = min(64, len(expected) - start)
    best_latency, best_err = None, None
    for latency in range(max_latency + 1):
        n = min(probe, len(out) - latency - start)
        if n <= 0:
            continue
        err = _max_err(out[latency + start:latency + start + n],
                       expected[start:start + n])
        if best_err is None or err < best_err:
            best_latency, best_err = latency, err

    assert best_latency is not None, "no output produced"
    n = min(len(expected), len(out) - best_latency)
    assert n > 0, "not enough output after latency"
    err = _max_err(out[best_latency:best_latency + n],
                   expected[:n])
    assert err <= tol, (
        f"latency {best_latency}: max error {err} > {tol} "
        f"over {n} samples"
    )
    return best_latency, n
