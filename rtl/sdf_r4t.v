// SPDX-License-Identifier: MIT
//
// sdf_r4t — one radix-4 SDF stage pair with its twiddle multiply.
//
// The butterfly pair is the pipelined sdf_bf2 stage: BF1 and BF2 with a
// register between them, which is what closes 200 MHz at this width.
//
// The twiddle multiply is a separate stream stage. It counts the BF2
// output samples from zero, so its table index is the sample index in
// the frame. The ROM read and the data are registered together; the
// multiply then sees table[c] with sample c. Counting the BF2 output
// stream also keeps the frame aligned across valid gaps.
//
// The stage is a building block, not a complete FFT. Bit-reversal and
// the tail are the caller's.
//
// CMUL3=1 selects the three-multiply complex multiply; see cmul_pipe.
// BRAM_MIN passes through to the butterfly delay lines.

`timescale 1ns/1ps

module sdf_r4t #(
    parameter LOGN     = 12,
    parameter DW       = 24,
    parameter CMUL3    = 0,
    parameter BRAM_MIN = 8
)(
    input  wire                     clk,
    input  wire                     rst_n,

    input  wire                     din_valid,
    input  wire signed [DW-1:0]     din_re,
    input  wire signed [DW-1:0]     din_im,

    output wire                     dout_valid,
    output wire signed [DW-1:0]     dout_re,
    output wire signed [DW-1:0]     dout_im
);

    // ---------------------------------------------------------------
    // Pipelined radix-4 butterfly pair
    // ---------------------------------------------------------------
    wire                     bf2_valid;
    wire signed [DW-1:0]     bf2_re, bf2_im;

    sdf_bf2 #(.LOGN(LOGN), .DW(DW), .BRAM_MIN(BRAM_MIN)) u_bf2 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(bf2_valid), .dout_re(bf2_re), .dout_im(bf2_im)
    );

    // ---------------------------------------------------------------
    // Twiddle: stream index and flat table
    // ---------------------------------------------------------------
    reg [LOGN-1:0] cnt;

    always @(posedge clk) begin
        if (!rst_n)
            cnt <= 0;
        else if (bf2_valid)
            cnt <= cnt + 1'b1;
    end

    wire signed [15:0] tw_re, tw_im;

    /* verilator lint_off WIDTHEXPAND */
    generate
        if (LOGN == 12) begin : gen_rom_4096
            twiddle_rom_4096 u_rom (
                .clk(clk), .c(cnt), .q_re(tw_re), .q_im(tw_im));
        end else if (LOGN == 10) begin : gen_rom_1024
            twiddle_rom_1024 u_rom (
                .clk(clk), .c(cnt), .q_re(tw_re), .q_im(tw_im));
        end else if (LOGN == 8) begin : gen_rom_256
            twiddle_rom_256 u_rom (
                .clk(clk), .c(cnt), .q_re(tw_re), .q_im(tw_im));
        end else if (LOGN == 5) begin : gen_rom_32
            twiddle_rom_32 u_rom (
                .clk(clk), .c(cnt), .q_re(tw_re), .q_im(tw_im));
        end else if (LOGN == 6) begin : gen_rom_64
            twiddle_rom_64 u_rom (
                .clk(clk), .c(cnt), .q_re(tw_re), .q_im(tw_im));
        end else if (LOGN == 4) begin : gen_rom_16
            twiddle_rom_16 u_rom (
                .clk(clk), .c(cnt), .q_re(tw_re), .q_im(tw_im));
        end else if (LOGN == 2) begin : gen_rom_4
            twiddle_rom_4 u_rom (
                .clk(clk), .c(cnt), .q_re(tw_re), .q_im(tw_im));
        end else begin : gen_rom_8
            twiddle_rom_8 u_rom (
                .clk(clk), .c(cnt), .q_re(tw_re), .q_im(tw_im));
        end
    endgenerate
    /* verilator lint_on WIDTHEXPAND */

    // ---------------------------------------------------------------
    // Register the data with the ROM read so sample c meets table[c]
    // ---------------------------------------------------------------
    reg signed [DW-1:0] d_q_re, d_q_im;
    reg                 d_q_valid;

    always @(posedge clk) begin
        if (!rst_n) begin
            d_q_re    <= 0;
            d_q_im    <= 0;
            d_q_valid <= 0;
        end else begin
            if (bf2_valid) begin
                d_q_re <= bf2_re;
                d_q_im <= bf2_im;
            end
            d_q_valid <= bf2_valid;
        end
    end

    // ---------------------------------------------------------------
    // Twiddle multiply, rounded back to DW
    // ---------------------------------------------------------------
    cmul_pipe #(.DW(DW), .CMUL3(CMUL3)) u_cmul (
        .clk(clk), .rst_n(rst_n),
        .din_valid(d_q_valid), .din_re(d_q_re), .din_im(d_q_im),
        .tw_re(tw_re), .tw_im(tw_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im)
    );

endmodule
