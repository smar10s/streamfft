// SPDX-License-Identifier: MIT

`timescale 1ns/1ps
// rtl/fft_engine.v
//
// Parameterized bank of variable-length FFT pipes. Each pipe owns its
// length and its switch sequencer, so a scheduler can retune one pipe
// without stalling the others.
//
// The wrapper also fixes the input scale. The FFT datapath is 24 bits.
// A long transform grows the data by log2(N) bits, so the caller can
// shift by BACKOFF before the pipe to keep headroom. The shift is
// arithmetic and saturates naturally at the port width.
//
// The switch sequencer drains the old frame with valid zeros and resets
// the pipe, so a block never starts mid-frame. Gaps between blocks are
// otherwise invisible: the pipe advances only on valid samples.

module fft_engine #(
    parameter PIPES      = 1,
    parameter IN_W       = 16,
    parameter DATA_W     = 24,
    parameter OUT_W      = 20,
    parameter BACKOFF    = 0,
    parameter CMUL3      = 0,
    parameter BRAM_MIN   = 8,
    parameter [3:0] INIT_LOG2N = 4'd12,
    parameter MAX_LOG2N  = 12
) (
    input  wire                         clk,
    input  wire                         rst,

    input  wire [PIPES-1:0]             sw_start,
    input  wire [PIPES*4-1:0]           sw_log2n,
    output wire [PIPES-1:0]             sw_busy,
    output wire [PIPES-1:0]             sw_done,

    input  wire [PIPES-1:0]             in_valid,
    input  wire [PIPES*IN_W-1:0]        in_re,
    input  wire [PIPES*IN_W-1:0]        in_im,

    output wire [PIPES-1:0]             out_valid,
    output wire [PIPES*OUT_W-1:0]       out_re,
    output wire [PIPES*OUT_W-1:0]       out_im
);

    genvar i;

    generate
        for (i = 0; i < PIPES; i = i + 1) begin : g_pipe
            wire [3:0] log2n;
            wire       pipe_rst;
            wire       flush;
            wire       busy;
            wire       done;

            fft_switch_ctrl #(
                .INIT_LOG2N(INIT_LOG2N),
                .MAX_LOG2N(MAX_LOG2N)
            ) u_switch (
                .clk(clk),
                .rst(rst),
                .start(sw_start[i]),
                .log2n_new(sw_log2n[4*i +: 4]),
                .log2n(log2n),
                .pipe_rst(pipe_rst),
                .flush(flush),
                .busy(busy),
                .done(done)
            );

            assign sw_busy[i] = busy;
            assign sw_done[i] = done;

            wire signed [IN_W-1:0] bo_re =
                $signed(in_re[IN_W*i +: IN_W]) >>> BACKOFF;
            wire signed [IN_W-1:0] bo_im =
                $signed(in_im[IN_W*i +: IN_W]) >>> BACKOFF;

            wire signed [IN_W-1:0] din_re = flush ? {IN_W{1'b0}} : bo_re;
            wire signed [IN_W-1:0] din_im = flush ? {IN_W{1'b0}} : bo_im;
            wire                   din_valid = flush | in_valid[i];

            wire                  dout_valid;
            wire [OUT_W-1:0]      dout_re;
            wire [OUT_W-1:0]      dout_im;

            fftv_sdf #(
                .IN_W(IN_W),
                .DATA_W(DATA_W),
                .OUT_W(OUT_W),
                .CMUL3(CMUL3),
                .BRAM_MIN(BRAM_MIN)
            ) u_fft (
                .clk(clk),
                .rst_n(~(rst | pipe_rst)),
                .log2n(log2n),
                .din_valid(din_valid),
                .din_re(din_re),
                .din_im(din_im),
                .dout_valid(dout_valid),
                .dout_re(dout_re),
                .dout_im(dout_im)
            );

            assign out_valid[i] = dout_valid;
            assign out_re[OUT_W*i +: OUT_W] = dout_re;
            assign out_im[OUT_W*i +: OUT_W] = dout_im;
        end
    endgenerate

endmodule
