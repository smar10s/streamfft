// SPDX-License-Identifier: MIT

`timescale 1ns/1ps
// rtl/fft_switch_ctrl.v
//
// Length-switch sequencer for one variable-length FFT pipe. A length
// change cannot be made on the fly: every stage counts its own frame,
// and the pipe only advances on valid input. The protocol is therefore
// a zero flush of N-1 samples at the old length, then a three-clock
// reset while the new length is set.
//
// The flush pushes the last real frame out. It is driven as valid
// zero samples by the engine wrapper; this unit only owns the timing.

module fft_switch_ctrl #(
    parameter [3:0] INIT_LOG2N = 4'd12,
    parameter       MAX_LOG2N  = 12
) (
    input  wire       clk,
    input  wire       rst,
    input  wire       start,
    input  wire [3:0] log2n_new,
    output reg  [3:0] log2n,
    output reg        pipe_rst,
    output reg        flush,
    output reg        busy,
    output reg        done
);

    localparam CNT_W = MAX_LOG2N + 1;
    localparam [CNT_W-1:0] ONE = {{(CNT_W-1){1'b0}}, 1'b1};
    localparam [CNT_W-1:0] TWO = {{(CNT_W-2){1'b0}}, 2'd2};

    localparam [1:0] S_IDLE  = 2'd0;
    localparam [1:0] S_FLUSH = 2'd1;
    localparam [1:0] S_DRAIN = 2'd2;
    localparam [1:0] S_RESET = 2'd3;

    localparam [5:0] DRAIN_LAST = 6'd63;

    reg [1:0]        state;
    reg [CNT_W-1:0]  count;
    reg [5:0]        drain_cnt;
    reg [1:0]        rst_cnt;

    always @(posedge clk) begin
        if (rst) begin
            state    <= S_IDLE;
            count    <= 0;
            rst_cnt  <= 0;
            drain_cnt <= 0;
            log2n    <= INIT_LOG2N;
            pipe_rst <= 1'b0;
            flush    <= 1'b0;
            busy     <= 1'b0;
            done     <= 1'b0;
        end else begin
            done <= 1'b0;

            case (state)
                S_IDLE: begin
                    if (start) begin
                        busy  <= 1'b1;
                        flush <= 1'b1;
                        count <= (ONE << log2n) - TWO;
                        state <= S_FLUSH;
                    end
                end

                S_FLUSH: begin
                    if (count == 0) begin
                        flush     <= 1'b0;
                        drain_cnt <= DRAIN_LAST;
                        state     <= S_DRAIN;
                    end else begin
                        count <= count - 1'b1;
                    end
                end

                S_DRAIN: begin
                    if (drain_cnt == 0) begin
                        pipe_rst <= 1'b1;
                        log2n    <= log2n_new;
                        rst_cnt  <= 2'd2;
                        state    <= S_RESET;
                    end else begin
                        drain_cnt <= drain_cnt - 1'b1;
                    end
                end

                S_RESET: begin
                    if (rst_cnt == 0) begin
                        pipe_rst <= 1'b0;
                        busy     <= 1'b0;
                        done     <= 1'b1;
                        state    <= S_IDLE;
                    end else begin
                        rst_cnt <= rst_cnt - 1'b1;
                    end
                end

                default: begin
                    state <= S_IDLE;
                end
            endcase
        end
    end

endmodule
