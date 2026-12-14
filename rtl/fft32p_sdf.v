// SPDX-License-Identifier: MIT
//
// fft32p_sdf — 32-point streaming R2^2 SDF FFT, 32 = 4 * 4 * 2.
//
// Two pipelined radix-4 stage pairs, then one radix-2 tail. The pairs
// are delays 16 and 8 with W32, then delays 4 and 2 with W8. The tail
// is a one-sample butterfly. This is the decomposition fft32_sdf uses,
// built from the stages that close 200 MHz in fft64_sdf.
//
// Natural input, 5-bit-reversed output. Streaming is gapless: one
// complex sample per clock, state advances on din_valid only, and there
// is no per-transform reset or fill gate.
//
// The twiddle tables are the generated twiddle_rom_32 and _8. This core
// backs the 32-channel front-end polyphase filter bank.

`timescale 1ns/1ps

module fft32p_sdf #(
    parameter DATA_W   = 24,
    parameter CMUL3    = 0,
    parameter BRAM_MIN = 16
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

    wire              s32_valid;
    wire signed [DATA_W-1:0] s32_re, s32_im;

    sdf_r4t #(
        .LOGN(5), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)
    ) u_stage_32 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(s32_valid), .dout_re(s32_re), .dout_im(s32_im)
    );

    wire              s8_valid;
    wire signed [DATA_W-1:0] s8_re, s8_im;

    sdf_r4t #(
        .LOGN(3), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)
    ) u_stage_8 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(s32_valid), .din_re(s32_re), .din_im(s32_im),
        .dout_valid(s8_valid), .dout_re(s8_re), .dout_im(s8_im)
    );

    fft2_sdf #(.DATA_W(DATA_W)) u_tail (
        .clk(clk), .rst_n(rst_n),
        .din_valid(s8_valid), .din_re(s8_re), .din_im(s8_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im)
    );

endmodule
