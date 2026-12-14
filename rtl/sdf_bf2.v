// SPDX-License-Identifier: MIT
//
// sdf_bf2 — one radix-2^2 SDF butterfly-pair stage.
//
// Two radix-2 butterflies with delays N/2 and N/4, the -j rotation on the
// second difference block, and a pipeline register between the BF1 output
// and the BF2 input. The register splits the BF1 add/sub and the -j
// negation into separate cycles. That is the change the 200 MHz OOC needs:
// the unpipelined chain is delay read -> BF1 add -> negation -> BF2.
//
// The BF2 stream is the valid-delayed BF1 stream. Its delay line advances
// on that stream, so a gap does not move the pair. The stage output is the
// BF2 stream one register later. Latency is three valid samples; the
// transform sequence is unchanged.
//
// The stage is a building block, not a complete FFT. It has no twiddle
// multiply and no tail. Bit-reversal and the remaining stages are the
// caller's.
//
// BRAM_MIN is the shallowest delay line put in block RAM. Shallower lines
// use LUT RAM.

`timescale 1ns/1ps

module sdf_bf2 #(
    parameter LOGN     = 7,
    parameter DW       = 24,
    parameter BRAM_MIN = 8
)(
    input  wire                     clk,
    input  wire                     rst_n,

    input  wire                     din_valid,
    input  wire signed [DW-1:0]     din_re,
    input  wire signed [DW-1:0]     din_im,

    output reg                      dout_valid,
    output reg  signed [DW-1:0]     dout_re,
    output reg  signed [DW-1:0]     dout_im
);

    localparam D1 = 1 << (LOGN - 1);
    localparam D2 = 1 << (LOGN - 2);

    reg [LOGN-1:0] gcnt;
    always @(posedge clk) begin
        if (!rst_n)
            gcnt <= 0;
        else if (din_valid)
            gcnt <= gcnt + 1'b1;
    end

    wire sel1 = gcnt[LOGN-1];
    wire sel2 = gcnt[LOGN-2];
    wire rot2 = ~gcnt[LOGN-1] & gcnt[LOGN-2];

    // ---------------------------------------------------------------
    // BF1: delay D1
    // ---------------------------------------------------------------
    wire signed [DW-1:0] dl1_rd_re, dl1_rd_im;
    reg  signed [DW-1:0] dl1_wr_re, dl1_wr_im;

    sdf_delay #(.DEPTH(D1), .DW(DW), .WR_PIPE(1), .BRAM_MIN(BRAM_MIN)) u_dl1 (
        .clk(clk), .rst_n(rst_n), .en(din_valid),
        .wr_re(dl1_wr_re), .wr_im(dl1_wr_im),
        .rd_re(dl1_rd_re), .rd_im(dl1_rd_im)
    );

    always @(*) begin
        if (sel1) begin
            dl1_wr_re = dl1_rd_re - din_re;
            dl1_wr_im = dl1_rd_im - din_im;
        end else begin
            dl1_wr_re = din_re;
            dl1_wr_im = din_im;
        end
    end

    wire signed [DW-1:0] bf1_re = sel1 ? (dl1_rd_re + din_re) : dl1_rd_re;
    wire signed [DW-1:0] bf1_im = sel1 ? (dl1_rd_im + din_im) : dl1_rd_im;

    // Pipeline register: BF1 output, its select controls, and the valid.
    reg signed [DW-1:0] bf1_q_re, bf1_q_im;
    reg                 sel2_q, rot2_q, valid1;

    always @(posedge clk) begin
        if (!rst_n) begin
            bf1_q_re <= 0;
            bf1_q_im <= 0;
            sel2_q   <= 0;
            rot2_q   <= 0;
            valid1   <= 0;
        end else begin
            if (din_valid) begin
                bf1_q_re <= bf1_re;
                bf1_q_im <= bf1_im;
                sel2_q   <= sel2;
                rot2_q   <= rot2;
            end
            valid1 <= din_valid;
        end
    end

    // ---------------------------------------------------------------
    // BF2 input: -j rotation, then the BF2 register
    // ---------------------------------------------------------------
    wire signed [DW-1:0] in2_re = rot2_q ? bf1_q_im  : bf1_q_re;
    wire signed [DW-1:0] in2_im = rot2_q ? -bf1_q_re : bf1_q_im;

    reg signed [DW-1:0] bf2_in_re, bf2_in_im;
    reg                 sel2_d, valid2;

    always @(posedge clk) begin
        if (!rst_n) begin
            bf2_in_re <= 0;
            bf2_in_im <= 0;
            sel2_d    <= 0;
            valid2    <= 0;
        end else begin
            if (valid1) begin
                bf2_in_re <= in2_re;
                bf2_in_im <= in2_im;
                sel2_d    <= sel2_q;
            end
            valid2 <= valid1;
        end
    end

    // ---------------------------------------------------------------
    // BF2: delay D2
    // ---------------------------------------------------------------
    wire signed [DW-1:0] dl2_rd_re, dl2_rd_im;
    reg  signed [DW-1:0] dl2_wr_re, dl2_wr_im;

    sdf_delay #(.DEPTH(D2), .DW(DW), .WR_PIPE(1), .BRAM_MIN(BRAM_MIN)) u_dl2 (
        .clk(clk), .rst_n(rst_n), .en(valid2),
        .wr_re(dl2_wr_re), .wr_im(dl2_wr_im),
        .rd_re(dl2_rd_re), .rd_im(dl2_rd_im)
    );

    always @(*) begin
        if (sel2_d) begin
            dl2_wr_re = dl2_rd_re - bf2_in_re;
            dl2_wr_im = dl2_rd_im - bf2_in_im;
        end else begin
            dl2_wr_re = bf2_in_re;
            dl2_wr_im = bf2_in_im;
        end
    end

    wire signed [DW-1:0] bf2_re = sel2_d ? (dl2_rd_re + bf2_in_re) : dl2_rd_re;
    wire signed [DW-1:0] bf2_im = sel2_d ? (dl2_rd_im + bf2_in_im) : dl2_rd_im;

    always @(posedge clk) begin
        if (!rst_n) begin
            dout_valid <= 0;
            dout_re    <= 0;
            dout_im    <= 0;
        end else begin
            if (valid2) begin
                dout_re <= bf2_re;
                dout_im <= bf2_im;
            end
            dout_valid <= valid2;
        end
    end

endmodule
