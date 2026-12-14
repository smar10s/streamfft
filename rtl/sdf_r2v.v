// SPDX-License-Identifier: MIT
//
// sdf_r2v — variable-length radix-2 DIF SDF stage with its twiddle.
//
// This stage turns an even-length FFT chain into any length. An N-point
// transform, N = 2^LOG2N with LOG2N odd, is one radix-2 split and then
// two N/2-point transforms. N/2 is a power of four, so the R2^2 chain
// does the rest.
//
// The split has a delay of N/2. For each frame it emits the sum half
//   y[n] = x[n] + x[n + N/2]
// and then the difference half, rotated:
//   z[n] = (x[n] - x[n + N/2]) * W_N^n
// The chain after it sees y and z as two frames of N/2.
//
// LOG2N is a static input, from 3 to MAX_LOG2N. Change it only while the
// stage is idle and reset. The twiddle is one half-circle table of
// W_MAX^j, read at a stride of MAX / N.

`timescale 1ns/1ps

module sdf_r2v #(
    parameter MAX_LOG2N = 11,
    parameter DW        = 24,
    parameter CMUL3     = 0
)(
    input  wire                     clk,
    input  wire                     rst_n,
    input  wire [3:0]               log2n,

    input  wire                     din_valid,
    input  wire signed [DW-1:0]     din_re,
    input  wire signed [DW-1:0]     din_im,

    output wire                     dout_valid,
    output wire signed [DW-1:0]     dout_re,
    output wire signed [DW-1:0]     dout_im
);

    localparam AW = MAX_LOG2N - 1;   // delay address width
    localparam MAXD = 1 << AW;

    // Frame counter over N; the top bit selects the half.
    // The length decodes are registered. LOG2N only changes under reset.
    // The half select is a register too, set from the next count. It
    // drives the butterfly and the twiddle index, so it must be a flop.
    reg  [MAX_LOG2N-1:0] gcnt;
    reg  [MAX_LOG2N-1:0] nmask;
    reg  [MAX_LOG2N-1:0] hbit;
    reg  [AW-1:0]        half_m1;
    reg  [3:0]           tw_shift;
    reg                  sel;
    wire [MAX_LOG2N-1:0] gcnt_nx = (gcnt + 1'b1) & nmask;

    always @(posedge clk) begin
        nmask    <= (1 << log2n) - 1;
        hbit     <= 1 << (log2n - 1);
        half_m1  <= (1 << (log2n - 1)) - 1;
        tw_shift <= MAX_LOG2N - log2n;
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            gcnt <= 0;
            sel  <= 1'b0;
        end else if (din_valid) begin
            gcnt <= gcnt_nx;
            sel  <= |(gcnt_nx & hbit);
        end
    end

    // ---------------------------------------------------------------
    // Delay of N/2 in block RAM, with a programmable wrap
    // ---------------------------------------------------------------
    // The read runs two entries ahead, through two registers. The second
    // register is the block RAM's own output register, which keeps the
    // slow RAM clock-to-out off the butterfly adder. N/2 is at least 4,
    // so the entry read two ahead was written in time.
    // Both pointers are registers that wrap at N/2. The read pointer
    // starts two ahead of the write pointer.
    reg  [AW-1:0] wr_ptr, rd_ptr;

    (* ram_style = "block" *) reg signed [DW-1:0] mem_re [0:MAXD-1];
    (* ram_style = "block" *) reg signed [DW-1:0] mem_im [0:MAXD-1];

    reg signed [DW-1:0] ra_re, ra_im;   // RAM latch
    reg signed [DW-1:0] rd_re, rd_im;   // RAM output register
    reg signed [DW-1:0] wp_re, wp_im;
    reg [AW-1:0]        wp_ptr;
    reg                 wp_valid;

    integer i;
    initial begin
        for (i = 0; i < MAXD; i = i + 1) begin
            mem_re[i] = 0;
            mem_im[i] = 0;
        end
        ra_re = 0;
        ra_im = 0;
        rd_re = 0;
        rd_im = 0;
        wp_valid = 0;
    end

    reg signed [DW-1:0] wr_re, wr_im;
    always @(*) begin
        if (sel) begin
            wr_re = rd_re - din_re;
            wr_im = rd_im - din_im;
        end else begin
            wr_re = din_re;
            wr_im = din_im;
        end
    end

    // Registered write, one cycle late. The entry is not read again for
    // N/2 - 2 cycles, so the delay is unchanged.
    always @(posedge clk) begin
        wp_re    <= wr_re;
        wp_im    <= wr_im;
        wp_ptr   <= wr_ptr;
        wp_valid <= din_valid;
        if (wp_valid) begin
            mem_re[wp_ptr] <= wp_re;
            mem_im[wp_ptr] <= wp_im;
        end
    end

    always @(posedge clk) begin
        if (din_valid) begin
            ra_re <= mem_re[rd_ptr];
            ra_im <= mem_im[rd_ptr];
            rd_re <= ra_re;
            rd_im <= ra_im;
        end
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            wr_ptr <= 0;
            rd_ptr <= 2;
        end else if (din_valid) begin
            wr_ptr <= (wr_ptr == half_m1) ? {AW{1'b0}} : wr_ptr + 1'b1;
            rd_ptr <= (rd_ptr == half_m1) ? {AW{1'b0}} : rd_ptr + 1'b1;
        end
    end

    // ---------------------------------------------------------------
    // Butterfly output and twiddle index, registered together
    // ---------------------------------------------------------------
    wire signed [DW-1:0] bf_re = sel ? (rd_re + din_re) : rd_re;
    wire signed [DW-1:0] bf_im = sel ? (rd_im + din_im) : rd_im;

    // The difference half leaves while the next frame's first half comes
    // in, so its sample index n is the current counter. Sum samples take
    // W^0. The table index is n * MAX / N.
    wire [AW-1:0] n_idx = gcnt[AW-1:0] & half_m1;
    wire [AW-1:0] tw_idx = sel ? {AW{1'b0}}
                               : n_idx << tw_shift;

    reg signed [DW-1:0] bq_re, bq_im;
    reg                 bq_valid;

    always @(posedge clk) begin
        if (!rst_n) begin
            bq_re    <= 0;
            bq_im    <= 0;
            bq_valid <= 0;
        end else begin
            if (din_valid) begin
                bq_re <= bf_re;
                bq_im <= bf_im;
            end
            bq_valid <= din_valid;
        end
    end

    wire signed [15:0] tw_re, tw_im;
    twiddle_half_2048 u_rom (
        .clk(clk), .en(din_valid), .j(tw_idx),
        .q_re(tw_re), .q_im(tw_im));

    // ROM output and data are aligned here; register once more before the
    // multiplier, as the R2^2 stages do.
    reg signed [DW-1:0] dq_re, dq_im;
    reg signed [15:0]   tq_re, tq_im;
    reg                 dq_valid;

    always @(posedge clk) begin
        if (!rst_n) begin
            dq_re <= 0; dq_im <= 0; tq_re <= 0; tq_im <= 0;
            dq_valid <= 0;
        end else begin
            if (bq_valid) begin
                dq_re <= bq_re;
                dq_im <= bq_im;
                tq_re <= tw_re;
                tq_im <= tw_im;
            end
            dq_valid <= bq_valid;
        end
    end

    cmul_pipe #(.DW(DW), .CMUL3(CMUL3)) u_cmul (
        .clk(clk), .rst_n(rst_n),
        .din_valid(dq_valid), .din_re(dq_re), .din_im(dq_im),
        .tw_re(tq_re), .tw_im(tq_im),
        .dout_valid(dout_valid), .dout_re(dout_re), .dout_im(dout_im)
    );

endmodule
