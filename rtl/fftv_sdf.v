// SPDX-License-Identifier: MIT
//
// fftv_sdf — variable-length streaming SDF FFT, 2^3 to 2^12 points.
//
// One pipe serves many transform sizes by changing its length between
// blocks.
//
// The fixed 4096 chain is six R2^2 stage pairs: 12, 10, 8, 6, 4 and the
// 4-point tail. Its last pairs alone are a 4^m-point FFT, so an even size
// enters part-way down the chain. An odd size first passes a radix-2
// split, which hands the chain two half-size frames.
//
//   even LOG2N: input -> pair LOG2N -> ... -> tail
//   odd  LOG2N: input -> radix-2 split -> pair LOG2N-1 -> ... -> tail
//
// The stages before the entry point see no valid samples and hold still.
// The output is bit-reversed over LOG2N bits for both forms.
//
// LOG2N is static per block. Change it only after the pipe has drained
// and been reset; switching on the fly is not handled yet.
//
// CMUL3 and BRAM_MIN pass to every stage; see sdf_r4t and sdf_delay.

`timescale 1ns/1ps

module fftv_sdf #(
    parameter IN_W     = 16,
    parameter DATA_W   = 24,
    parameter OUT_W    = 20,
    parameter CMUL3    = 0,
    parameter BRAM_MIN = 8
)(
    input  wire                      clk,
    input  wire                      rst_n,
    input  wire [3:0]                log2n,

    input  wire                      din_valid,
    input  wire signed [IN_W-1:0]    din_re,
    input  wire signed [IN_W-1:0]    din_im,

    output wire                      dout_valid,
    output wire signed [OUT_W-1:0]   dout_re,
    output wire signed [OUT_W-1:0]   dout_im
);

    wire signed [DATA_W-1:0] in_re = {{(DATA_W-IN_W){din_re[IN_W-1]}}, din_re};
    wire signed [DATA_W-1:0] in_im = {{(DATA_W-IN_W){din_im[IN_W-1]}}, din_im};

    wire odd = log2n[0];
    wire [3:0] even_n = odd ? log2n - 4'd1 : log2n;

    // ---------------------------------------------------------------
    // Radix-2 split for odd sizes
    // ---------------------------------------------------------------
    wire                     vr2;
    wire signed [DATA_W-1:0] rr2, ir2;

    sdf_r2v #(.MAX_LOG2N(11), .DW(DATA_W), .CMUL3(CMUL3)) u_r2 (
        .clk(clk), .rst_n(rst_n), .log2n(odd ? log2n : 4'd11),
        .din_valid(din_valid & odd), .din_re(in_re), .din_im(in_im),
        .dout_valid(vr2), .dout_re(rr2), .dout_im(ir2)
    );

    wire                     src_v  = odd ? vr2 : din_valid;
    wire signed [DATA_W-1:0] src_re = odd ? rr2 : in_re;
    wire signed [DATA_W-1:0] src_im = odd ? ir2 : in_im;

    // ---------------------------------------------------------------
    // R2^2 chain with an entry mux in front of each pair. Registering
    // the mux keeps it off the butterfly path.
    // ---------------------------------------------------------------
    wire                      v12, v10, v8, v6, v4;
    wire signed [DATA_W-1:0]  r12, i12, r10, i10, r8, i8, r6, i6, r4, i4;

    reg                       e12_v, e10_v, e8_v, e6_v, e4_v, e2_v;
    reg signed [DATA_W-1:0]   e12_r, e12_i, e10_r, e10_i, e8_r, e8_i;
    reg signed [DATA_W-1:0]   e6_r, e6_i, e4_r, e4_i, e2_r, e2_i;

    always @(posedge clk) begin
        if (!rst_n) begin
            e12_v <= 0; e10_v <= 0; e8_v <= 0;
            e6_v <= 0;  e4_v <= 0;  e2_v <= 0;
        end else begin
            e12_v <= (even_n == 12) & src_v;
            e10_v <= (even_n == 10) ? src_v : v12;
            e8_v  <= (even_n == 8)  ? src_v : v10;
            e6_v  <= (even_n == 6)  ? src_v : v8;
            e4_v  <= (even_n == 4)  ? src_v : v6;
            e2_v  <= (even_n == 2)  ? src_v : v4;
        end
        e12_r <= src_re;                        e12_i <= src_im;
        e10_r <= (even_n == 10) ? src_re : r12; e10_i <= (even_n == 10) ? src_im : i12;
        e8_r  <= (even_n == 8)  ? src_re : r10; e8_i  <= (even_n == 8)  ? src_im : i10;
        e6_r  <= (even_n == 6)  ? src_re : r8;  e6_i  <= (even_n == 6)  ? src_im : i8;
        e4_r  <= (even_n == 4)  ? src_re : r6;  e4_i  <= (even_n == 4)  ? src_im : i6;
        e2_r  <= (even_n == 2)  ? src_re : r4;  e2_i  <= (even_n == 2)  ? src_im : i4;
    end

    sdf_r4t #(.LOGN(12), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)) u_s12 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(e12_v), .din_re(e12_r), .din_im(e12_i),
        .dout_valid(v12), .dout_re(r12), .dout_im(i12));

    sdf_r4t #(.LOGN(10), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)) u_s10 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(e10_v), .din_re(e10_r), .din_im(e10_i),
        .dout_valid(v10), .dout_re(r10), .dout_im(i10));

    sdf_r4t #(.LOGN(8), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)) u_s8 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(e8_v), .din_re(e8_r), .din_im(e8_i),
        .dout_valid(v8), .dout_re(r8), .dout_im(i8));

    sdf_r4t #(.LOGN(6), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)) u_s6 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(e6_v), .din_re(e6_r), .din_im(e6_i),
        .dout_valid(v6), .dout_re(r6), .dout_im(i6));

    sdf_r4t #(.LOGN(4), .DW(DATA_W), .CMUL3(CMUL3), .BRAM_MIN(BRAM_MIN)) u_s4 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(e4_v), .din_re(e4_r), .din_im(e4_i),
        .dout_valid(v4), .dout_re(r4), .dout_im(i4));

    wire                      v2;
    wire signed [DATA_W-1:0]  r2, i2;

    sdf_bf2 #(.LOGN(2), .DW(DATA_W), .BRAM_MIN(BRAM_MIN)) u_tail (
        .clk(clk), .rst_n(rst_n),
        .din_valid(e2_v), .din_re(e2_r), .din_im(e2_i),
        .dout_valid(v2), .dout_re(r2), .dout_im(i2));

    wire signed [DATA_W-1:0] out_max = (1 << (OUT_W - 1)) - 1;
    wire signed [DATA_W-1:0] out_min = -(1 << (OUT_W - 1));

    wire signed [DATA_W-1:0] sat_re = (r2 > out_max) ? out_max :
                                      (r2 < out_min) ? out_min : r2;
    wire signed [DATA_W-1:0] sat_im = (i2 > out_max) ? out_max :
                                      (i2 < out_min) ? out_min : i2;

    assign dout_valid = v2;
    assign dout_re    = sat_re[OUT_W-1:0];
    assign dout_im    = sat_im[OUT_W-1:0];

endmodule
