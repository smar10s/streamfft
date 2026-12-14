# streamfft

Streaming radix-2² SDF FFTs in Verilog. One sample per clock, natural
order in, bit-reversed order out. Gapless: the pipe advances only on
`din_valid`. Every core is checked against a DFT in cocotb, and
`fftv_sdf` bit-exactly against an integer model.

| Core | Points | Notes |
|---|---|---|
| `fft2_sdf` … `fft128_sdf` | 2, 8, 16, 32, 64, 128 | fixed size; `fft32p_sdf` is the pipelined 32 |
| `fft4096_sdf` | 4096 | six stage pairs |
| `fftv_sdf` | 2³ to 2¹² | length chosen per block |
| `fft_engine` | 2³ to 2¹² | `fftv_sdf` pipes with a length-switch sequencer |

Shared: `sdf_bf2`, `sdf_r4t`, `sdf_r2v`, `sdf_delay`, `cmul_pipe`, and
the generated tables `twiddle_rom` and `twiddle_half`. `CMUL3` trades a
DSP for a stage; `BRAM_MIN` sets which delays go to block RAM.

On an xc7z010 at 150 MHz, in one routed design: `fft8_sdf` is 435 LUT
and 4 DSP. `fft_engine` (one pipe to 4096) is 2,747 LUT, 16.5 BRAM36
and 18 DSP.

```
make venv && make test      # Verilator + cocotb 2.1, Python 3.11
python3 test/gen_twiddle_rom.py --verify
```

Python reference: `model/streamfft/fixed.py` (`from streamfft.fixed import fftv`).

The twiddle tables are not a closed form. `test/gen_twiddle_rom.py`
explains why, generates them, and verifies the RTL against them.

Grew out of [deimossdr](https://github.com/smar10s/deimossdr) and
[Neso](https://github.com/smar10s). MIT.
