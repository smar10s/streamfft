// SPDX-License-Identifier: MIT
//
// fft2_sdf — one radix-2 SDF butterfly (the innermost stage of fft128).
//
// DIF butterfly with a one-sample delay. Natural in, natural out: the
// 1-bit reversal is the identity, so X[0] then X[1] each frame.
//
// The stage is gapless and elastic. All state advances only on din_valid,
// so input gaps are absorbed and reproduced on dout_valid one clock
// later. There is no per-transform reset or fill gate.

`timescale 1ns/1ps

module fft2_sdf #(
    parameter DATA_W = 24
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

    reg gcnt;

    always @(posedge clk) begin
        if (!rst_n)
            gcnt <= 0;
        else if (din_valid)
            gcnt <= gcnt + 1'b1;
    end

    wire sel = gcnt;

    wire signed [DATA_W-1:0] dl_rd_re, dl_rd_im;
    reg  signed [DATA_W-1:0] dl_wr_re, dl_wr_im;

    sdf_delay #(.DEPTH(1), .DW(DATA_W)) u_dl (
        .clk(clk), .rst_n(rst_n), .en(din_valid),
        .wr_re(dl_wr_re), .wr_im(dl_wr_im),
        .rd_re(dl_rd_re), .rd_im(dl_rd_im)
    );

    always @(*) begin
        if (sel) begin
            dl_wr_re = dl_rd_re - din_re;
            dl_wr_im = dl_rd_im - din_im;
        end else begin
            dl_wr_re = din_re;
            dl_wr_im = din_im;
        end
    end

    reg signed [DATA_W-1:0] bf_re, bf_im;
    reg                     bf_valid;

    always @(posedge clk) begin
        if (!rst_n) begin
            bf_re    <= 0;
            bf_im    <= 0;
            bf_valid <= 0;
        end else if (din_valid) begin
            if (sel) begin
                bf_re <= dl_rd_re + din_re;
                bf_im <= dl_rd_im + din_im;
            end else begin
                bf_re <= dl_rd_re;
                bf_im <= dl_rd_im;
            end
            bf_valid <= 1;
        end else begin
            bf_valid <= 0;
        end
    end

    assign dout_valid = bf_valid;
    assign dout_re    = bf_re;
    assign dout_im    = bf_im;

endmodule
