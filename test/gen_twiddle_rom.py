#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Generate and verify the R2^2 SDF twiddle ROM.

WHAT THE ROM IS
---------------
A stage-pair twiddle ROM for size N has N entries, addressed by the enclosing
module's sample counter. It is divided into four equal groups of N/4 entries.
Group g uses stride s[g]: entry i of that group is

    W_N^(s[g] * i mod N)

so the four-element stride list is the complete ROM definition. Values are
Q1.15: round(32767 * exp(-j * 2*pi * phase / N)).

VERIFIED STRIDES
----------------
    N=8   -> [2, 1, 3, 0]   fft8_sdf,   rtl/fft8_sdf.v
    N=16  -> [2, 1, 3, 0]   fft16_sdf,  rtl/fft16_sdf.v
    N=32  -> [2, 1, 3, 0]   fft32_sdf,  rtl/fft32_sdf.v
    N=64  -> [2, 1, 3, 0]   fft64_sdf,  rtl/fft64_sdf.v
    N=128 -> [2, 1, 3, 0]   fft128_sdf, rtl/fft128_sdf.v

The list is self-similar. It was first found at N=16 and N=64; N=8/32/128
extend the proof with end-to-end DFT stream tests, not just by
comparing the generated table against itself.

WHY NOT A CLOSED FORM
---------------------
The obvious formula

    phase(c) = (c & (N/4 - 1)) * (c >> log2(N/4))

gives strides [0, 1, 2, 3] and is wrong. It assumes the butterfly pair emits
data in block-sequential order. The combinational BF pair with delay feedback
reorders the groups. Do not derive the table; verify it or recover it by sweep.

VERIFICATION
------------
--verify parses the twiddle case tables out of rtl/ and regenerates them
from the strides. The comparison is exact: every Q1.15 entry must match.

--recover runs the per-group sweep that discovered the table. The four groups
occupy disjoint counter ranges, so each stride can be searched independently:
4*N evaluations, not N^4. The score is the worst LSB error against the RTL
table. This proves the stride structure of the emitted table. It does not
re-litigate hardware behavior; that evidence lives in the HIL and OTA logs.

IMPLEMENTATION NOTES
-------------------------
  - N=128 = 4*4*4*2: one radix-2 innermost stage, then three radix-4 pairs.
    128 is not a power of four, so the N=64 decomposition does not apply.
  - The ROM address is gcnt_d1 because the BF2 input is registered.
  - There is no FILL_SKIP or per-transform reset. The stream is
    gapless and advances on din_valid.
  - Output reversal is log2(N) bits; N=128 uses 7.
  - Verify a level with DC, an impulse, a shifted impulse, a tone, and a
    random DFT stream before trusting the next size.

USAGE
-----
    python3 gen_twiddle_rom.py 16 --print
    python3 gen_twiddle_rom.py 128 --print
    python3 gen_twiddle_rom.py 16 --print --addr gcnt_d1
    python3 gen_twiddle_rom.py --verify
    python3 gen_twiddle_rom.py 128 --recover
    python3 gen_twiddle_rom.py 128 --verify --strides 2,1,3,0
"""

import argparse
import math
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
RTL_DIR = REPO_ROOT / "rtl"

# Strides verified against the RTL and cocotb tests.
KNOWN_STRIDES = {
    4: (2, 1, 3, 0),
    8: (2, 1, 3, 0),
    16: (2, 1, 3, 0),
    32: (2, 1, 3, 0),
    64: (2, 1, 3, 0),
    128: (2, 1, 3, 0),
}

# Self-similar extrapolations. None of these are verified.
CANDIDATE_STRIDES = {}

TW_ENTRY_RE = re.compile(
    r"(?P<aw>\d+)'d\s*(?P<idx>\d+)\s*:\s*begin\s+"
    r"tw_rom_re\s*=\s*(?P<rs>-?)16'sd(?P<re>\d+)\s*;\s*"
    r"tw_rom_im\s*=\s*(?P<is>-?)16'sd(?P<im>\d+)\s*;\s*end"
)

# Flat tables for the 4096 chain. The stage counter is the address, so
# there is no quadrant logic between the ROM and the multiply.
ROM_NS = (4, 8, 16, 32, 64, 256, 1024, 4096)
# Tables this small cost a whole RAMB18 for a few LUTs of content, so
# they are LUT ROM. The read stays registered either way.
LUT_ROM_MAX = 64
ROM_FILE = "twiddle_rom.v"
ROM_ENTRY_RE = re.compile(
    r"rom\[(?P<idx>\d+)\]\s*=\s*32'h(?P<val>[0-9a-fA-F]{8});"
)
ROM_MODULE_RE = re.compile(r"module\s+twiddle_rom_(?P<n>\d+)\s*\(")


def w_n(phase, N):
    """W_N^phase in Q1.15, rounded the same way the RTL tables were made."""
    angle = -2.0 * math.pi * phase / N
    return int(round(32767 * math.cos(angle))), int(round(32767 * math.sin(angle)))


def parse_strides(text):
    strides = tuple(int(part) for part in text.split(","))
    if len(strides) != 4:
        raise SystemExit("Need exactly four comma-separated strides")
    return strides


def gen_table(N, strides):
    if N < 4 or (N & (N - 1)):
        raise SystemExit(f"N must be a power of two >= 4, got {N}")
    if len(strides) != 4:
        raise SystemExit("Need exactly four strides, one per group")
    if any(not 0 <= s < N for s in strides):
        raise SystemExit(f"Every stride must be in 0..{N - 1}, got {list(strides)}")

    quarter = N // 4
    return {
        c: w_n((strides[c // quarter] * (c % quarter)) % N, N)
        for c in range(N)
    }


def parse_rtl_tables(paths):
    """Return {N: (path, {idx: (re, im)})} for every twiddle case table."""
    found = {}
    for path in paths:
        text = path.read_text()
        groups = {}
        for m in TW_ENTRY_RE.finditer(text):
            aw = int(m["aw"])
            idx = int(m["idx"])
            re = int(m["re"]) * (-1 if m["rs"] else 1)
            im = int(m["im"]) * (-1 if m["is"] else 1)
            groups.setdefault(aw, {})[idx] = (re, im)

        for aw, entries in groups.items():
            N = 1 << aw
            missing = sorted(set(range(N)) - set(entries))
            if missing:
                raise SystemExit(
                    f"{path}: N={N} table is incomplete, missing {missing[:8]}"
                )
            if N in found and found[N][1] != entries:
                raise SystemExit(
                    f"{path}: conflicting N={N} tables in "
                    f"{found[N][0]} and {path}"
                )
            found[N] = (path, entries)
    return found


def print_verilog(N, strides, addr):
    table = gen_table(N, strides)
    quarter = N // 4
    idx_bits = int(math.log2(N))

    if N in KNOWN_STRIDES and strides == KNOWN_STRIDES[N]:
        status = "VERIFIED against the RTL and cocotb"
    elif N in CANDIDATE_STRIDES and strides == CANDIDATE_STRIDES[N]:
        status = "CANDIDATE, unverified"
    else:
        status = "CUSTOM, unverified"

    print(f"// Twiddle ROM for N={N}, R2^2 SDF stage pair")
    print(f"// Generated by gen_twiddle_rom.py from strides {list(strides)}")
    print(f"// STATUS: {status}")
    print(f"// Entry i of group g is W_{N}^(stride[g] * i).")
    print(f"always @(*) begin")
    print(f"    case ({addr}[{idx_bits - 1}:0])")
    for c in range(N):
        phase = (strides[c // quarter] * (c % quarter)) % N
        re, im = table[c]
        re_str = f"-16'sd{-re}" if re < 0 else f" 16'sd{re}"
        im_str = f"-16'sd{-im}" if im < 0 else f" 16'sd{im}"
        print(
            f"        {idx_bits}'d{c}: begin tw_rom_re = {re_str:>10}; "
            f"tw_rom_im = {im_str:>10}; end // W^{phase}"
        )
    print(f"    endcase")
    print(f"end")


def verify_one(N, path, entries, strides):
    expected = gen_table(N, strides)
    bad = [
        (i, entries[i], expected[i])
        for i in range(N)
        if entries[i] != expected[i]
    ]
    if bad:
        print(f"N={N:<3} FAIL  {path.name}  strides={list(strides)}")
        for i, got, want in bad[:8]:
            print(f"  entry {i}: rtl={got} generated={want}")
        if len(bad) > 8:
            print(f"  ... {len(bad) - 8} more")
        return False
    print(f"N={N:<3} OK    {path.name}  strides={list(strides)}  ({N} entries)")
    return True


def recover_one(N, path, entries):
    quarter = N // 4
    strides = []
    ok = True

    for group in range(4):
        scored = []
        for stride in range(N):
            err = 0
            for i in range(quarter):
                re, im = w_n((stride * i) % N, N)
                rtl_re, rtl_im = entries[group * quarter + i]
                err = max(err, abs(re - rtl_re), abs(im - rtl_im))
            scored.append((err, stride))
        scored.sort()
        best_err, best_stride = scored[0]
        runner_err, runner_stride = scored[1]
        strides.append(best_stride)
        ambiguity = "  (TIE)" if runner_err == best_err else ""
        print(
            f"  group {group}: stride {best_stride}  err={best_err}  "
            f"next={runner_stride} err={runner_err}{ambiguity}"
        )
        ok = ok and best_err == 0 and runner_err > best_err

    strides = tuple(strides)
    print(f"N={N:<3} {path.name}  recovered strides={list(strides)}")
    if not ok:
        print(f"N={N} does not match a per-group stride model", file=sys.stderr)
        return None
    return strides


def resolve_strides(N, explicit):
    if explicit is not None:
        return parse_strides(explicit)
    if N in KNOWN_STRIDES:
        return KNOWN_STRIDES[N]
    if N in CANDIDATE_STRIDES:
        return CANDIDATE_STRIDES[N]
    raise SystemExit(
        f"No known or candidate strides for N={N}; pass --strides S0,S1,S2,S3"
    )


def rtl_paths(explicit):
    if explicit:
        return [Path(p) for p in explicit]
    paths = sorted(RTL_DIR.glob("*.v"))
    if not paths:
        raise SystemExit(f"No RTL files found under {RTL_DIR}")
    return paths


def rom_words(N):
    """Return [(counter, 32-bit word)] for the full R2^2 twiddle table."""
    table = gen_table(N, (2, 1, 3, 0))
    words = []
    for c in range(N):
        re, im = table[c]
        words.append((c, ((re & 0xFFFF) << 16) | (im & 0xFFFF)))
    return words


def emit_rom_file(path):
    lines = [
        "// SPDX-License-Identifier: MIT",
        "//",
        "// twiddle_rom — flat R2^2 SDF twiddle tables for the 4096 chain.",
        "// Generated by test/gen_twiddle_rom.py; do not edit by hand.",
        "//",
        "// Each module is addressed by the stage counter and returns W_N^p",
        "// in Q1.15. Storing the full table removes the quadrant logic from",
        "// the datapath. The read is registered. Tables up to 64 entries are",
        "// LUT ROM; larger ones are block RAM.",
        "",
        "`timescale 1ns/1ps",
        "",
    ]
    for N in ROM_NS:
        logn = int(math.log2(N))
        words = rom_words(N)
        lines.extend([
            f"module twiddle_rom_{N} (",
            "    input  wire               clk,",
            f"    input  wire [{logn - 1}:0]         c,",
            "    output wire signed [15:0] q_re,",
            "    output wire signed [15:0] q_im",
            ");",
            f"    localparam H = {len(words)};",
            "",
            f'    (* rom_style = "{"distributed" if N <= LUT_ROM_MAX else "block"}" *) '
            "reg [31:0] rom [0:H-1];",
            "    reg [31:0] q;",
            "",
            "    initial begin",
        ])
        for idx, word in words:
            lines.append(f"        rom[{idx}] = 32'h{word:08x};")
        lines.extend([
            "    end",
            "",
            "    always @(posedge clk)",
            "        q <= rom[c];",
            "",
            "    assign q_re = q[31:16];",
            "    assign q_im = q[15:0];",
            "endmodule",
            "",
        ])
    path.write_text("\n".join(lines))
    print(f"wrote {path} ({len(ROM_NS)} modules)")


HALF_N = 2048
HALF_FILE = "twiddle_half.v"


def emit_half_file(path, N=HALF_N):
    """Half-circle table W_N^j, j < N/2, for the variable radix-2 stage.

    A smaller N reads it at a stride of HALF_N / N. The read is enabled
    and registered, so it maps to one block RAM.
    """
    aw = int(math.log2(N)) - 1
    lines = [
        "// SPDX-License-Identifier: MIT",
        "//",
        f"// twiddle_half — W_{N}^j for j < {N // 2}, Q1.15.",
        "// Generated by test/gen_twiddle_rom.py; do not edit by hand.",
        "//",
        "// The variable-length radix-2 stage reads it at a stride.",
        "",
        "`timescale 1ns/1ps",
        "",
        f"module twiddle_half_{N} (",
        "    input  wire               clk,",
        "    input  wire               en,",
        f"    input  wire [{aw - 1}:0]         j,",
        "    output wire signed [15:0] q_re,",
        "    output wire signed [15:0] q_im",
        ");",
        f"    localparam H = {N // 2};",
        "",
        '    (* rom_style = "block" *) reg [31:0] rom [0:H-1];',
        "    reg [31:0] q;",
        "",
        "    initial begin",
        "        q = 0;",
    ]
    for j in range(N // 2):
        re, im = w_n(j, N)
        word = ((re & 0xFFFF) << 16) | (im & 0xFFFF)
        lines.append(f"        rom[{j}] = 32'h{word:08x};")
    lines += ["    end", "", "    always @(posedge clk)", "        if (en)",
              "            q <= rom[j];", "", "    assign q_re = q[31:16];",
              "    assign q_im = q[15:0];", "endmodule", ""]
    path.write_text("\n".join(lines))
    print(f"wrote {path}")


def verify_rom_file(path):
    text = path.read_text()
    found = {}
    current = None
    for line in text.splitlines():
        m = ROM_MODULE_RE.search(line)
        if m:
            current = int(m["n"])
            found[current] = {}
            continue
        m = ROM_ENTRY_RE.search(line)
        if m and current is not None:
            found[current][int(m["idx"])] = int(m["val"], 16)

    if not found:
        raise SystemExit(f"{path}: no twiddle tables found")

    failed = False
    for N in ROM_NS:
        if N not in found:
            print(f"N={N:<4} MISSING table in {path.name}")
            failed = True
            continue
        got = found[N]
        want = dict(rom_words(N))
        bad = [(i, got.get(i), w) for i, w in want.items() if got.get(i) != w]
        extra = sorted(set(got) - set(want))
        if bad or extra:
            print(f"N={N:<4} FAIL  {path.name}")
            for i, g, w in bad[:8]:
                print(f"  entry {i}: rtl={g} generated={w}")
            if extra:
                print(f"  unexpected entries: {extra[:8]}")
            failed = True
        else:
            print(f"N={N:<4} OK    {path.name}  ({len(want)} entries)")
    return not failed


def main():
    parser = argparse.ArgumentParser(
        description="Generate and verify the R2^2 SDF twiddle ROM")
    parser.add_argument("N", type=int, nargs="?",
                        help="FFT size (power of two >= 4)")
    parser.add_argument("--print", dest="emit", action="store_true",
                        help="emit the Verilog case table (default with N)")
    parser.add_argument("--verify", action="store_true",
                        help="compare the RTL table against the strides")
    parser.add_argument("--recover", action="store_true",
                        help="recover strides from the RTL table by sweep")
    parser.add_argument("--emit-rom", action="store_true",
                        help=f"write rtl/{ROM_FILE}")
    parser.add_argument("--verify-rom", action="store_true",
                        help=f"check rtl/{ROM_FILE}")
    parser.add_argument("--strides", default=None,
                        help='strides per group, e.g. "2,1,3,0"')
    parser.add_argument("--addr", default="gcnt",
                        help="counter expression used in the emitted case "
                             "(default: gcnt)")
    parser.add_argument("--rtl", action="append",
                        help="RTL file to scan (repeatable; default: rtl/*.v)")
    args = parser.parse_args()

    rom_path = RTL_DIR / ROM_FILE

    if args.emit_rom:
        emit_rom_file(rom_path)
        emit_half_file(RTL_DIR / HALF_FILE)
        return 0
    if args.verify_rom:
        return 0 if verify_rom_file(rom_path) else 1

    if not args.emit and not args.verify and not args.recover:
        if args.N is None:
            args.verify = True
        else:
            args.emit = True

    if args.emit:
        if args.N is None:
            raise SystemExit("--print needs an N")
        strides = resolve_strides(args.N, args.strides)
        print_verilog(args.N, strides, args.addr)
        return 0

    tables = parse_rtl_tables(rtl_paths(args.rtl))
    rom_ok = True
    if args.verify and rom_path.exists():
        rom_ok = verify_rom_file(rom_path)
    if not tables:
        return 0 if rom_ok else 1

    if args.N is not None:
        if args.N not in tables:
            raise SystemExit(f"No N={args.N} twiddle table found in the RTL")
        selected = {args.N: tables[args.N]}
    else:
        selected = tables

    if args.recover:
        failed = False
        for N in sorted(selected):
            path, entries = selected[N]
            print(f"N={N}  {path}")
            if recover_one(N, path, entries) is None:
                failed = True
        return 1 if failed else 0

    failed = False
    for N in sorted(selected):
        path, entries = selected[N]
        if args.strides is not None:
            strides = parse_strides(args.strides)
        elif N in KNOWN_STRIDES:
            strides = KNOWN_STRIDES[N]
        elif N in CANDIDATE_STRIDES:
            strides = CANDIDATE_STRIDES[N]
        else:
            print(f"N={N:<3} SKIP  {path.name}  (no expected strides; "
                  f"use --recover {N})")
            continue
        if not verify_one(N, path, entries, strides):
            failed = True
    return 0 if (not failed and rom_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
