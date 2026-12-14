// SPDX-License-Identifier: MIT
//
// fft16_sdf — 16-point streaming R2^2 SDF FFT, 16 = 4 * 4.
//
// Two radix-4 stage pairs: delays 8 and 4 with W16, then delays 2 and 1
// with W4. The last stage is the whole 4-point transform, so this size
// needs no radix-2 tail.
//
// Natural input, 4-bit-reversed output. Streaming is gapless: one
// complex sample per clock, state advances on din_valid only, and there
// is no per-transform reset or fill gate.
//
// The twiddle tables are the generated twiddle_rom_16 and _4. This core
// backs the 16-channel front-end polyphase filter bank.

`timescale 1ns/1ps

module fft16_sdf #(
    parameter DATA_W   = 24,
    parameter CMUL3    = 0,
    parameter BRAM_MIN = 8
)(
    input  wire                      clk,
    input  wire                      rst_n,

    input  wire                      din_valid,
    input  wire signed [DATA_W-1:0]  din_re,
    input  wire signed [DATA_W-1:0]  din_im,

    output wire                      dout_valid,
    output wire signed [DATA_W-1:0]  dout_re,
    output wire signed [DATA_W-1:0]  dout_im
);

    wire              s16_valid;
    wire signed [DATA_W-1:0] s16_re, s16_im;

    sdf_r4t #(
        .LOGN(4), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)
    ) u_stage_16 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(s16_valid), .dout_re(s16_re), .dout_im(s16_im)
    );

    sdf_r4t #(
        .LOGN(2), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)
    ) u_stage_4 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(s16_valid), .din_re(s16_re), .din_im(s16_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im)
    );

endmodule
