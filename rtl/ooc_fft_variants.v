// SPDX-License-Identifier: MIT
//
// ooc_fft_variants — OOC wrappers that fix the FFT build parameters.
// The OOC flow takes no generics, so each variant is its own top.
// They are never instantiated in the system build.

`timescale 1ns/1ps

module ooc_f4096_c3 (
    input  wire               clk,
    input  wire               rst_n,
    input  wire               din_valid,
    input  wire signed [15:0] din_re,
    input  wire signed [15:0] din_im,
    output wire               dout_valid,
    output wire signed [19:0] dout_re,
    output wire signed [19:0] dout_im
);
    fft4096_sdf #(.IN_W(16), .DATA_W(24), .OUT_W(20), .CMUL3(1), .BRAM_MIN(8)) u (
        .clk(clk), .rst_n(rst_n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im));
endmodule

module ooc_f4096_b128 (
    input  wire               clk,
    input  wire               rst_n,
    input  wire               din_valid,
    input  wire signed [15:0] din_re,
    input  wire signed [15:0] din_im,
    output wire               dout_valid,
    output wire signed [19:0] dout_re,
    output wire signed [19:0] dout_im
);
    fft4096_sdf #(.IN_W(16), .DATA_W(24), .OUT_W(20), .CMUL3(0), .BRAM_MIN(128)) u (
        .clk(clk), .rst_n(rst_n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im));
endmodule

module ooc_f4096_c3b128 (
    input  wire               clk,
    input  wire               rst_n,
    input  wire               din_valid,
    input  wire signed [15:0] din_re,
    input  wire signed [15:0] din_im,
    output wire               dout_valid,
    output wire signed [19:0] dout_re,
    output wire signed [19:0] dout_im
);
    fft4096_sdf #(.IN_W(16), .DATA_W(24), .OUT_W(20), .CMUL3(1), .BRAM_MIN(128)) u (
        .clk(clk), .rst_n(rst_n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im));
endmodule

module ooc_fftv_base (
    input  wire               clk,
    input  wire               rst_n,
    input  wire [3:0]         log2n,
    input  wire               din_valid,
    input  wire signed [15:0] din_re,
    input  wire signed [15:0] din_im,
    output wire               dout_valid,
    output wire signed [19:0] dout_re,
    output wire signed [19:0] dout_im
);
    fftv_sdf #(.IN_W(16), .DATA_W(24), .OUT_W(20), .CMUL3(0), .BRAM_MIN(8)) u (
        .clk(clk), .rst_n(rst_n), .log2n(log2n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im));
endmodule

module ooc_fftv_c3b64 (
    input  wire               clk,
    input  wire               rst_n,
    input  wire [3:0]         log2n,
    input  wire               din_valid,
    input  wire signed [15:0] din_re,
    input  wire signed [15:0] din_im,
    output wire               dout_valid,
    output wire signed [19:0] dout_re,
    output wire signed [19:0] dout_im
);
    fftv_sdf #(.IN_W(16), .DATA_W(24), .OUT_W(20), .CMUL3(1), .BRAM_MIN(64)) u (
        .clk(clk), .rst_n(rst_n), .log2n(log2n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im));
endmodule

module ooc_fftv_c3b128 (
    input  wire               clk,
    input  wire               rst_n,
    input  wire [3:0]         log2n,
    input  wire               din_valid,
    input  wire signed [15:0] din_re,
    input  wire signed [15:0] din_im,
    output wire               dout_valid,
    output wire signed [19:0] dout_re,
    output wire signed [19:0] dout_im
);
    fftv_sdf #(.IN_W(16), .DATA_W(24), .OUT_W(20), .CMUL3(1), .BRAM_MIN(128)) u (
        .clk(clk), .rst_n(rst_n), .log2n(log2n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im));
endmodule
