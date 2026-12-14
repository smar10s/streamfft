// SPDX-License-Identifier: MIT
//
// cmul_pipe — pipelined complex multiply by a Q1.15 twiddle.
//
// Data is DW bits; the twiddle is 16-bit Q1.15. The product is rounded
// back to DW bits. Latency is four register stages, or five with CMUL3.
//
// CMUL3=1 uses three real multiplies instead of four. For
// (a + jb)(c + jd):
//   k1 = c(a + b),  k2 = a(d - c),  k3 = b(c + d)
//   re = k1 - k3,   im = k1 + k2
// The result is bit-identical to the four-multiply form. The pre-adds
// take one extra register stage, so CMUL3 adds one cycle of latency.
// The stages downstream count their own input, so that is harmless.

`timescale 1ns/1ps

module cmul_pipe #(
    parameter DW    = 24,
    parameter CMUL3 = 0
)(
    input  wire                     clk,
    input  wire                     rst_n,

    input  wire                     din_valid,
    input  wire signed [DW-1:0]     din_re,
    input  wire signed [DW-1:0]     din_im,
    input  wire signed [15:0]       tw_re,
    input  wire signed [15:0]       tw_im,

    output reg                      dout_valid,
    output reg  signed [DW-1:0]     dout_re,
    output reg  signed [DW-1:0]     dout_im
);

    localparam PROD_W = DW + 16;

    // ---------------------------------------------------------------
    // One more register before the multiplier. The ROM is a block RAM,
    // and its clock-to-out plus the DSP input path does not fit 5 ns.
    // ---------------------------------------------------------------
    reg signed [PROD_W:0] s3_re, s3_im;
    reg                   s3_valid;

    generate
        if (CMUL3) begin : gen_cmul3
            // Register the operands first. The twiddle comes straight from
            // a block RAM, so its pre-adds get a cycle of their own.
            reg signed [DW-1:0] i_a, i_b;
            reg signed [15:0]   i_c, i_d;
            reg                 i_valid;

            always @(posedge clk) begin
                if (!rst_n) begin
                    i_a <= 0; i_b <= 0; i_c <= 0; i_d <= 0;
                    i_valid <= 0;
                end else begin
                    if (din_valid) begin
                        i_a <= din_re;
                        i_b <= din_im;
                        i_c <= tw_re;
                        i_d <= tw_im;
                    end
                    i_valid <= din_valid;
                end
            end

            reg signed [DW:0]   p_ab;          // a + b
            reg signed [16:0]   p_dc, p_cd;    // d - c, c + d
            reg signed [DW-1:0] p_a, p_b;
            reg signed [15:0]   p_c;
            reg                 p_valid;

            always @(posedge clk) begin
                if (!rst_n) begin
                    p_ab <= 0; p_dc <= 0; p_cd <= 0;
                    p_a <= 0; p_b <= 0; p_c <= 0;
                    p_valid <= 0;
                end else begin
                    if (i_valid) begin
                        p_ab <= {i_a[DW-1], i_a} + {i_b[DW-1], i_b};
                        p_dc <= {i_d[15], i_d} - {i_c[15], i_c};
                        p_cd <= {i_c[15], i_c} + {i_d[15], i_d};
                        p_a  <= i_a;
                        p_b  <= i_b;
                        p_c  <= i_c;
                    end
                    p_valid <= i_valid;
                end
            end

            reg signed [PROD_W:0] k1, k2, k3;
            reg                   k_valid;

            always @(posedge clk) begin
                if (!rst_n) begin
                    k1 <= 0; k2 <= 0; k3 <= 0;
                    k_valid <= 0;
                end else if (p_valid) begin
                    k1 <= p_c  * p_ab;
                    k2 <= p_a  * p_dc;
                    k3 <= p_b  * p_cd;
                    k_valid <= 1;
                end else begin
                    k_valid <= 0;
                end
            end

            always @(posedge clk) begin
                if (!rst_n) begin
                    s3_re    <= 0;
                    s3_im    <= 0;
                    s3_valid <= 0;
                end else if (k_valid) begin
                    s3_re    <= k1 - k3;
                    s3_im    <= k1 + k2;
                    s3_valid <= 1;
                end else begin
                    s3_valid <= 0;
                end
            end
        end else begin : gen_cmul4
            reg signed [DW-1:0]   mul_re, mul_im;
            reg signed [15:0]     mul_tw_re, mul_tw_im;
            reg                   mul_valid;

            always @(posedge clk) begin
                if (!rst_n) begin
                    mul_re     <= 0;
                    mul_im     <= 0;
                    mul_tw_re  <= 0;
                    mul_tw_im  <= 0;
                    mul_valid  <= 0;
                end else begin
                    if (din_valid) begin
                        mul_re    <= din_re;
                        mul_im    <= din_im;
                        mul_tw_re <= tw_re;
                        mul_tw_im <= tw_im;
                    end
                    mul_valid <= din_valid;
                end
            end

            // Pipelined complex multiply (3 stages after the input register)
            reg signed [PROD_W-1:0] s2_rr, s2_ri, s2_ir, s2_ii;
            reg                     s2_valid;

            always @(posedge clk) begin
                if (!rst_n) begin
                    s2_rr    <= 0;
                    s2_ri    <= 0;
                    s2_ir    <= 0;
                    s2_ii    <= 0;
                    s2_valid <= 0;
                end else if (mul_valid) begin
                    s2_rr    <= mul_re * mul_tw_re;
                    s2_ri    <= mul_re * mul_tw_im;
                    s2_ir    <= mul_im * mul_tw_re;
                    s2_ii    <= mul_im * mul_tw_im;
                    s2_valid <= 1;
                end else begin
                    s2_valid <= 0;
                end
            end

            always @(posedge clk) begin
                if (!rst_n) begin
                    s3_re    <= 0;
                    s3_im    <= 0;
                    s3_valid <= 0;
                end else if (s2_valid) begin
                    s3_re    <= {s2_rr[PROD_W-1], s2_rr} - {s2_ii[PROD_W-1], s2_ii};
                    s3_im    <= {s2_ri[PROD_W-1], s2_ri} + {s2_ir[PROD_W-1], s2_ir};
                    s3_valid <= 1;
                end else begin
                    s3_valid <= 0;
                end
            end
        end
    endgenerate

    wire signed [PROD_W:0] shift_re = $signed(s3_re + 16384) >>> 15;
    wire signed [PROD_W:0] shift_im = $signed(s3_im + 16384) >>> 15;

    always @(posedge clk) begin
        if (!rst_n) begin
            dout_re    <= 0;
            dout_im    <= 0;
            dout_valid <= 0;
        end else if (s3_valid) begin
            dout_re    <= shift_re[DW-1:0];
            dout_im    <= shift_im[DW-1:0];
            dout_valid <= 1;
        end else begin
            dout_valid <= 0;
        end
    end

endmodule
