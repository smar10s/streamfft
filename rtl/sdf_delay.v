// SPDX-License-Identifier: MIT
//
// sdf_delay — circular delay line used by the R2^2 SDF stages.
//
// DEPTH samples deep, one complex sample per enabled clock.
// Read is combinational: the output is always the oldest entry.
//
// DEPTH >= BRAM_MIN is promoted to block RAM. Its read runs two entries
// ahead through two registers, the second being the RAM output register.
// That keeps the RAM clock-to-out off the butterfly adder. The output
// still holds the oldest entry when the butterfly samples it.
// Lines from 8 up to BRAM_MIN use a one-ahead read ring in LUT RAM.
// The registered read keeps the LUT RAM off the butterfly path. The
// default of 8 keeps the original mapping.
//
// WR_PIPE=1 registers the write data and address, breaking the
// butterfly-to-BRAM path. The write lands one cycle late but is not read
// again for DEPTH-1 cycles, so the effective delay is unchanged.

`timescale 1ns/1ps

module sdf_delay #(
    parameter DEPTH   = 2,
    parameter DW      = 17,
    parameter WR_PIPE = 0,
    parameter BRAM_MIN = 8
)(
    input  wire             clk,
    input  wire             rst_n,
    input  wire             en,
    input  wire signed [DW-1:0] wr_re,
    input  wire signed [DW-1:0] wr_im,
    output wire signed [DW-1:0] rd_re,
    output wire signed [DW-1:0] rd_im
);

    generate
        if (DEPTH == 1) begin : gen_reg
            reg signed [DW-1:0] sr_re, sr_im;

            initial begin
                sr_re = 0;
                sr_im = 0;
            end

            assign rd_re = sr_re;
            assign rd_im = sr_im;

            always @(posedge clk) begin
                if (!rst_n) begin
                    sr_re <= 0;
                    sr_im <= 0;
                end else if (en) begin
                    sr_re <= wr_re;
                    sr_im <= wr_im;
                end
            end
        end else if (DEPTH <= 4) begin : gen_sr
            reg signed [DW-1:0] sr_re [0:DEPTH-1];
            reg signed [DW-1:0] sr_im [0:DEPTH-1];

            integer k;
            initial begin
                for (k = 0; k < DEPTH; k = k + 1) begin
                    sr_re[k] = 0;
                    sr_im[k] = 0;
                end
            end

            assign rd_re = sr_re[DEPTH-1];
            assign rd_im = sr_im[DEPTH-1];

            always @(posedge clk) begin
                if (!rst_n) begin
                    for (k = 0; k < DEPTH; k = k + 1) begin
                        sr_re[k] <= 0;
                        sr_im[k] <= 0;
                    end
                end else if (en) begin
                    sr_re[0] <= wr_re;
                    sr_im[0] <= wr_im;
                    for (k = 1; k < DEPTH; k = k + 1) begin
                        sr_re[k] <= sr_re[k-1];
                        sr_im[k] <= sr_im[k-1];
                    end
                end
            end
        end else if (DEPTH >= BRAM_MIN) begin : gen_bram
            localparam AW = $clog2(DEPTH);

            reg [AW-1:0] wr_ptr;
            wire [AW-1:0] next_wr_ptr = (wr_ptr == DEPTH[AW-1:0] - 1)
                                        ? {AW{1'b0}} : wr_ptr + 1;

            (* ram_style = "block" *) reg signed [DW-1:0] mem_re [0:DEPTH-1];
            (* ram_style = "block" *) reg signed [DW-1:0] mem_im [0:DEPTH-1];

            reg signed [DW-1:0] rd_reg_re, rd_reg_im;

            integer i;
            initial begin
                wr_ptr = 0;
                rd_reg_re = 0;
                rd_reg_im = 0;
                for (i = 0; i < DEPTH; i = i + 1) begin
                    mem_re[i] = 0;
                    mem_im[i] = 0;
                end
            end

            assign rd_re = rd_reg_re;
            assign rd_im = rd_reg_im;

            if (WR_PIPE) begin : gen_wr_pipe
                reg signed [DW-1:0] wr_pipe_re, wr_pipe_im;
                reg [AW-1:0]        wr_pipe_ptr;
                reg                 wr_pipe_valid;

                initial begin
                    wr_pipe_re = 0;
                    wr_pipe_im = 0;
                    wr_pipe_ptr = 0;
                    wr_pipe_valid = 0;
                end

                always @(posedge clk) begin
                    wr_pipe_re    <= wr_re;
                    wr_pipe_im    <= wr_im;
                    wr_pipe_ptr   <= wr_ptr;
                    wr_pipe_valid <= en;
                end

                always @(posedge clk) begin
                    if (wr_pipe_valid) begin
                        mem_re[wr_pipe_ptr] <= wr_pipe_re;
                        mem_im[wr_pipe_ptr] <= wr_pipe_im;
                    end
                end
            end else begin : gen_wr_direct
                always @(posedge clk) begin
                    if (en) begin
                        mem_re[wr_ptr] <= wr_re;
                        mem_im[wr_ptr] <= wr_im;
                    end
                end
            end

            // The read runs two entries ahead, through two registers. The
            // first is the RAM latch; the second is the RAM's own output
            // register. Without it the slow RAM clock-to-out sits in
            // front of the butterfly adder, which caps the stage near
            // 200 MHz. The output still holds the oldest entry when the
            // butterfly samples it, so the delay is unchanged.
            //
            // The read pointer is its own register, two ahead of the write
            // pointer. DEPTH is at least 8 here, so the entry read two
            // ahead was written in time, even with the write pipe.
            reg [AW-1:0] rd_ptr;
            wire [AW-1:0] next_rd_ptr = (rd_ptr == DEPTH[AW-1:0] - 1)
                                        ? {AW{1'b0}} : rd_ptr + 1;
            reg signed [DW-1:0] ra_re, ra_im;

            initial begin
                rd_ptr = 2;
                ra_re = 0;
                ra_im = 0;
            end

            // No reset on the two read registers: a sync reset can stop
            // the second from mapping onto the RAM output register. The
            // memory is not reset either, so the reset bought nothing.
            always @(posedge clk) begin
                if (en) begin
                    ra_re     <= mem_re[rd_ptr];
                    ra_im     <= mem_im[rd_ptr];
                    rd_reg_re <= ra_re;
                    rd_reg_im <= ra_im;
                end
            end

            always @(posedge clk) begin
                if (!rst_n) begin
                    wr_ptr <= 0;
                    rd_ptr <= 2;
                end else if (en) begin
                    wr_ptr <= next_wr_ptr;
                    rd_ptr <= next_rd_ptr;
                end
            end
        end else if (DEPTH >= 8) begin : gen_lutram
            localparam AW = $clog2(DEPTH);

            reg [AW-1:0] wr_ptr;
            wire [AW-1:0] next_wr_ptr = (wr_ptr == DEPTH[AW-1:0] - 1)
                                        ? {AW{1'b0}} : wr_ptr + 1;

            (* ram_style = "distributed" *) reg signed [DW-1:0] mem_re [0:DEPTH-1];
            (* ram_style = "distributed" *) reg signed [DW-1:0] mem_im [0:DEPTH-1];

            reg signed [DW-1:0] rd_reg_re, rd_reg_im;

            integer i;
            initial begin
                wr_ptr = 0;
                rd_reg_re = 0;
                rd_reg_im = 0;
                for (i = 0; i < DEPTH; i = i + 1) begin
                    mem_re[i] = 0;
                    mem_im[i] = 0;
                end
            end

            assign rd_re = rd_reg_re;
            assign rd_im = rd_reg_im;

            if (WR_PIPE) begin : gen_wr_pipe
                reg signed [DW-1:0] wr_pipe_re, wr_pipe_im;
                reg [AW-1:0]        wr_pipe_ptr;
                reg                 wr_pipe_valid;

                initial begin
                    wr_pipe_re = 0;
                    wr_pipe_im = 0;
                    wr_pipe_ptr = 0;
                    wr_pipe_valid = 0;
                end

                always @(posedge clk) begin
                    wr_pipe_re    <= wr_re;
                    wr_pipe_im    <= wr_im;
                    wr_pipe_ptr   <= wr_ptr;
                    wr_pipe_valid <= en;
                end

                always @(posedge clk) begin
                    if (wr_pipe_valid) begin
                        mem_re[wr_pipe_ptr] <= wr_pipe_re;
                        mem_im[wr_pipe_ptr] <= wr_pipe_im;
                    end
                end
            end else begin : gen_wr_direct
                always @(posedge clk) begin
                    if (en) begin
                        mem_re[wr_ptr] <= wr_re;
                        mem_im[wr_ptr] <= wr_im;
                    end
                end
            end

            always @(posedge clk) begin
                if (!rst_n) begin
                    rd_reg_re <= 0;
                    rd_reg_im <= 0;
                end else if (en) begin
                    rd_reg_re <= mem_re[next_wr_ptr];
                    rd_reg_im <= mem_im[next_wr_ptr];
                end
            end

            always @(posedge clk) begin
                if (!rst_n)
                    wr_ptr <= 0;
                else if (en)
                    wr_ptr <= next_wr_ptr;
            end
        end else begin : gen_ram
            localparam AW = $clog2(DEPTH);

            reg [AW-1:0] wr_ptr;
            reg signed [DW-1:0] mem_re [0:DEPTH-1];
            reg signed [DW-1:0] mem_im [0:DEPTH-1];

            integer i;
            initial begin
                wr_ptr = 0;
                for (i = 0; i < DEPTH; i = i + 1) begin
                    mem_re[i] = 0;
                    mem_im[i] = 0;
                end
            end

            assign rd_re = mem_re[wr_ptr];
            assign rd_im = mem_im[wr_ptr];

            always @(posedge clk) begin
                if (!rst_n)
                    wr_ptr <= 0;
                else if (en) begin
                    mem_re[wr_ptr] <= wr_re;
                    mem_im[wr_ptr] <= wr_im;
                    wr_ptr <= (wr_ptr == DEPTH[AW-1:0] - 1)
                              ? {AW{1'b0}} : wr_ptr + 1;
                end
            end
        end
    endgenerate

endmodule
