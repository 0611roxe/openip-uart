`timescale 1ns/1ps
// Synchronous byte queue. The drop policy changes only on a mode flush.
module uart_queue #(parameter integer WIDTH=11, AW=7, parameter bit RX=1)(
    input wire clk, rst, flush, multi, push, pop, clear_oe,
    input wire [WIDTH-1:0] din,
    output wire [WIDTH-1:0] dout,
    output reg [AW:0] count,
    output reg overrun,
    output wire any_error
);
    localparam [AW:0] DEPTH={1'b1,{AW{1'b0}}};
    reg [AW-1:0] rd, wr;
    reg [AW:0] errors;
    wire take=pop && count!=0;
    wire put=push && (count<DEPTH || take);
    assign any_error=RX && multi && (|errors);
    generate if (AW==1) begin : single_slot
        reg [WIDTH-1:0] slot;
        always @(posedge clk) if (!flush && push) slot<=din;
        assign dout=slot;
    end else begin : storage
    // Only validity metadata needs reset. In single mode both pointers stay at 0.
`ifdef OPENIP_SYNC_STORAGE
    // The outgoing head is still visible at the sampling edge. Prefetch the
    // next head, bypassing a write collision regardless of macro read mode.
    wire [AW-1:0] next_rd = (flush || !multi) ? {AW{1'b0}} :
                            take ? rd + 1'b1 : rd;
    wire write_bank = !flush && (multi ? put : push);
    wire [WIDTH-1:0] mem_out;
    reg forward;
    reg [WIDTH-1:0] forwarded;
    always @(posedge clk) begin
        forward <= write_bank && wr == next_rd;
        if (write_bank && wr == next_rd) forwarded <= din;
    end
    uart_sync_storage #(.WIDTH(WIDTH),.AW(AW)) bank(
        .clk,.we(write_bank),.waddr(wr),.raddr(next_rd),.din,.dout(mem_out),.*);
    assign dout = forward ? forwarded : mem_out;
`else
    uart_storage #(.WIDTH(WIDTH),.AW(AW)) bank(
        .clk,.we(!flush && (multi ? put : push)),.waddr(wr),.raddr(rd),.din,.dout);
`endif
    end endgenerate
    // Count bad entries using the outgoing head, including a full swap.
    wire add_error=RX && put && |din[2:0];
    wire remove_error=RX && take && |dout[2:0];
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            count<=0; rd<=0; wr<=0; errors<=0; overrun<=0;
        end else if (flush) begin
            count<=0; rd<=0; wr<=0; errors<=0; overrun<=0;
        end else begin
            if (push && !take && (multi ? count==DEPTH : count!=0)) overrun<=1;
            else if (clear_oe) overrun<=0;
            if (!multi) begin
                if (push) count<=1;
                else if (take) count<=0;
            end else begin
                if (take) rd<=rd+1'b1;
                if (add_error && !remove_error) errors<=errors+1'b1;
                if (!add_error && remove_error) errors<=errors-1'b1;
                if (put) wr<=wr+1'b1;
                if (put && !take) count<=count+1'b1;
                if (take && !put) count<=count-1'b1;
            end
        end
    end
endmodule

// A technology wrapper may replace this module at elaboration. The FIFO
// samples the OLD value on a same-address read and write at the clock edge.
`ifndef OPENIP_EXTERNAL_STORAGE
module uart_storage #(parameter integer WIDTH=8, AW=4)(
    input wire clk, we,
    input wire [AW-1:0] waddr,raddr,
    input wire [WIDTH-1:0] din,
    output wire [WIDTH-1:0] dout
);
    reg [WIDTH-1:0] mem [0:(1<<AW)-1];
    always @(posedge clk) if (we) mem[waddr]<=din;
    assign dout=mem[raddr];
endmodule
`endif
