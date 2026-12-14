// SPDX-License-Identifier: MIT
// OOC wrapper: one sdf_bf2 stage at N=128, 20-bit data.

`timescale 1ns/1ps

module sdf_bf2_w20 (
    input  wire                     clk,
    input  wire                     rst_n,
    input  wire                     din_valid,
    input  wire signed [19:0]       din_re,
    input  wire signed [19:0]       din_im,
    output wire                     dout_valid,
    output wire signed [19:0]       dout_re,
    output wire signed [19:0]       dout_im
);
    sdf_bf2 #(.LOGN(7), .DW(20)) u_sdf_bf2 (
        .clk(clk), .rst_n(rst_n),
        .din_valid(din_valid), .din_re(din_re), .din_im(din_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im)
    );
endmodule
