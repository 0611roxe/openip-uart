`timescale 1ns/1ps
// Drop-in replacement for uart_sync_storage in uart_queue only.
// Each bank has one synchronous read-or-write port. Adjacent addresses
// rotate across banks. This is NOT a general random-access 1R1W memory.
module uart_sync_storage #(parameter integer WIDTH=8, AW=9)(
    input wire clk,we,rst,flush,
    input wire [AW-1:0] waddr,raddr,
    input wire [WIDTH-1:0] din,
    output wire [WIDTH-1:0] dout
);
    localparam integer SELECT=AW==11 ? 2 : 1;
    localparam integer BANKS=1<<SELECT;
    localparam integer ROW=AW-SELECT;
    if (AW<4 || AW>11 || (WIDTH!=8 && WIDTH!=9 && WIDTH!=11 && WIDTH!=12)) begin : bad_size
        initial $fatal(1,"invalid FIFO memory geometry");
    end
    wire [SELECT-1:0] rb=raddr[SELECT-1:0],wb=waddr[SELECT-1:0];
    // When the head and tail require different rows in the same bank,
    // service the read and save one write. A following push rotates to
    // another bank. A following pop also rotates; a stationary head uses
    // the previous read value. Exact-address hits bypass in uart_queue.
    wire defer=we && rb==wb && waddr!=raddr;
    reg pending,hold;
    reg [WIDTH-1:0] saved,held;
    reg [AW-1:0] address;
    reg [SELECT-1:0] selected;
    wire [SELECT-1:0] prev=address[SELECT-1:0];
    wire [BANKS*WIDTH-1:0] q;
    wire [WIDTH-1:0] head=q[selected*WIDTH+:WIDTH];
    // Only the deferred control bit needs reset. Ignore any pending
    // tail during a flush; the head itself is invalidated by the FIFO.
    always @(posedge clk or posedge rst)
        if(rst) pending<=0;
        else pending<=defer && !flush;
    always @(posedge clk) begin
        if(defer)begin address<=waddr;saved<=din;end
        selected<=rb;
        hold<=pending && rb==prev;
        if(pending && rb==prev)held<=head;
    end
    assign dout=hold ? held : head;
    for(genvar k=0;k<BANKS;k++)begin : banks
        localparam [SELECT-1:0] INDEX=SELECT'(k);
        wire immediate=we && !defer && wb==INDEX;
        wire commit=pending && prev==INDEX;
        wire [ROW-1:0] row=immediate ? waddr[AW-1:SELECT] :
                            commit ? address[AW-1:SELECT] : raddr[AW-1:SELECT];
        uart_ram_1rw #(.WIDTH(WIDTH),.AW(ROW)) ram(
            .clk,.en(!rst && !flush && (immediate || commit || rb==INDEX)),.we(immediate || commit),
            .addr(row),.din(immediate ? din : saved),.dout(q[k*WIDTH+:WIDTH]));
    end
endmodule
