# SPDX-License-Identifier: MIT
"""Bit-exact model of the variable-length FFT pipe in the bitstream.

This mirrors `rtl/fftv_sdf.v` and `rtl/fft_engine.v` integer for integer.
cocotb checks the RTL against it with no tolerance.

The pipe is a radix-2^2 single-path delay feedback FFT.
- An even size enters a chain of stage pairs part-way down. Each pair is
  two radix-2 butterflies with a -j rotation between them, then a
  twiddle multiply.
- An odd size first passes a radix-2 split with its own twiddle.
- The last pair is a 4-point butterfly with no twiddle.
- Butterfly sums wrap at the datapath width, as Verilog does.
- Every twiddle multiply rounds half up and wraps back to that width.
  That includes W^0, which the ROM holds as 32767, not 32768.
- The output saturates to the port width, in bit-reversed order.

Inside a pipe each frame's output depends only on that frame, once the
fill has passed. So frames are independent here, and are batched on the
leading axes.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np

DATA_W = 24
IN_W = 16
OUT_W = 20
# The radix-2 split reads one half-circle table at a stride.
HALF_N = 2048


def _wrap(x: np.ndarray, bits: int) -> np.ndarray:
    """Two's-complement wrap to ``bits``, as a Verilog assignment does."""
    half = 1 << (bits - 1)
    return ((x + half) & ((1 << bits) - 1)) - half


def _sat(x: np.ndarray, bits: int) -> np.ndarray:
    hi = (1 << (bits - 1)) - 1
    return np.clip(x, -hi - 1, hi)


def _w(phase: int, n: int) -> tuple[int, int]:
    """W_N^phase in Q1.15, rounded as the ROM generator does."""
    angle = -2.0 * math.pi * phase / n
    return int(round(32767 * math.cos(angle))), int(round(32767 * math.sin(angle)))


@lru_cache(maxsize=None)
def _r22_twiddles(n: int) -> tuple[np.ndarray, np.ndarray]:
    """Twiddles for the four output groups of one stage pair, in stream order.

    The groups leave as sum-sum, sum-diff, diff-sum, diff-diff. Their
    exponents are 0, 2, 1 and 3 times the index inside the group.
    """
    q = n // 4
    re = np.empty(n, dtype=np.int64)
    im = np.empty(n, dtype=np.int64)
    for g, e in enumerate((0, 2, 1, 3)):
        for m in range(q):
            re[g * q + m], im[g * q + m] = _w((e * m) % n, n)
    return re, im


@lru_cache(maxsize=None)
def _r2_twiddles(n: int) -> tuple[np.ndarray, np.ndarray]:
    """Twiddles for the radix-2 split: W^0 on the sums, W_N^m on the diffs."""
    h = n // 2
    shift = int(math.log2(HALF_N)) - int(math.log2(n))
    re = np.empty(n, dtype=np.int64)
    im = np.empty(n, dtype=np.int64)
    re[:h], im[:h] = _w(0, HALF_N)
    for m in range(h):
        re[h + m], im[h + m] = _w(m << shift, HALF_N)
    return re, im


def _cmul(a: np.ndarray, b: np.ndarray, c: np.ndarray, d: np.ndarray,
          dw: int) -> tuple[np.ndarray, np.ndarray]:
    """(a + jb)(c + jd) with a Q1.15 twiddle, rounded half up, wrapped."""
    re = (a * c - b * d + 16384) >> 15
    im = (a * d + b * c + 16384) >> 15
    return _wrap(re, dw), _wrap(im, dw)


def _cat(parts):
    return np.concatenate(parts, axis=-1)


def _bf_pair(re: np.ndarray, im: np.ndarray, dw: int
             ) -> tuple[np.ndarray, np.ndarray]:
    """Radix-2^2 butterflies on the last axis. Output in stream order."""
    n = re.shape[-1]
    h, q = n // 2, n // 4
    s_re = _wrap(re[..., :h] + re[..., h:], dw)
    s_im = _wrap(im[..., :h] + im[..., h:], dw)
    d_re = _wrap(re[..., :h] - re[..., h:], dw)
    d_im = _wrap(im[..., :h] - im[..., h:], dw)
    # -j on the second quarter of the difference block.
    d_re, d_im = (_cat([d_re[..., :q], d_im[..., q:]]),
                  _cat([d_im[..., :q], _wrap(-d_re[..., q:], dw)]))
    out_re, out_im = [], []
    for u_re, u_im in ((s_re, s_im), (d_re, d_im)):
        out_re += [_wrap(u_re[..., :q] + u_re[..., q:], dw),
                   _wrap(u_re[..., :q] - u_re[..., q:], dw)]
        out_im += [_wrap(u_im[..., :q] + u_im[..., q:], dw),
                   _wrap(u_im[..., :q] - u_im[..., q:], dw)]
    return _cat(out_re), _cat(out_im)


def _chain(re: np.ndarray, im: np.ndarray, dw: int
           ) -> tuple[np.ndarray, np.ndarray]:
    """The R2^2 chain from a frame of size 4^k down to the 4-point tail.

    Each pair's four output groups are independent smaller frames. They
    go on a new axis, so every pair is one array operation.
    """
    n = re.shape[-1]
    lead = re.shape[:-1]
    size = n
    while True:
        re, im = _bf_pair(re, im, dw)
        if size == 4:
            break
        t_re, t_im = _r22_twiddles(size)
        re, im = _cmul(re, im, t_re, t_im, dw)
        size //= 4
        re = re.reshape(*re.shape[:-1], 4, size)
        im = im.reshape(*im.shape[:-1], 4, size)
    return re.reshape(*lead, n), im.reshape(*lead, n)


def fftv_frame(re, im, *, data_w: int = DATA_W, out_w: int = OUT_W
               ) -> tuple[np.ndarray, np.ndarray]:
    """Frames through the pipe, on the last axis. Output in stream order.

    Input is IN_W-bit, output OUT_W-bit. Stream order is bit-reversed.
    Leading axes are independent frames.
    """
    re = np.asarray(re, dtype=np.int64)
    im = np.asarray(im, dtype=np.int64)
    n = re.shape[-1]
    log2n = n.bit_length() - 1
    if n != 1 << log2n or not 3 <= log2n <= 12:
        raise ValueError("frame size must be a power of two from 8 to 4096")
    if log2n % 2:
        h = n // 2
        y_re = _wrap(re[..., :h] + re[..., h:], data_w)
        y_im = _wrap(im[..., :h] + im[..., h:], data_w)
        z_re = _wrap(re[..., :h] - re[..., h:], data_w)
        z_im = _wrap(im[..., :h] - im[..., h:], data_w)
        t_re, t_im = _r2_twiddles(n)
        a_re, a_im = _cmul(_cat([y_re, z_re]), _cat([y_im, z_im]),
                           t_re, t_im, data_w)
        p = _chain(a_re[..., :h], a_im[..., :h], data_w)
        r = _chain(a_re[..., h:], a_im[..., h:], data_w)
        out_re, out_im = _cat([p[0], r[0]]), _cat([p[1], r[1]])
    else:
        out_re, out_im = _chain(re, im, data_w)
    return _sat(out_re, out_w), _sat(out_im, out_w)


def bitrev(k: int, bits: int) -> int:
    out = 0
    for _ in range(bits):
        out = (out << 1) | (k & 1)
        k >>= 1
    return out


@lru_cache(maxsize=None)
def natural_order(n: int) -> np.ndarray:
    """Index into a stream-order frame that gives natural bin order."""
    bits = n.bit_length() - 1
    return np.array([bitrev(k, bits) for k in range(n)], dtype=np.intp)


def fftv(re, im, *, backoff: int = 0, data_w: int = DATA_W,
         out_w: int = OUT_W) -> tuple[np.ndarray, np.ndarray]:
    """Frames through fft_engine, in natural bin order, as integers.

    ``backoff`` is the engine's arithmetic right shift of the input.
    """
    re = np.asarray(re, dtype=np.int64) >> backoff
    im = np.asarray(im, dtype=np.int64) >> backoff
    s_re, s_im = fftv_frame(re, im, data_w=data_w, out_w=out_w)
    order = natural_order(re.shape[-1])
    return s_re[..., order], s_im[..., order]
