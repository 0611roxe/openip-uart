`timescale 1ns/1ps
module uart_ram_1rw #(parameter integer WIDTH=9,AW=9)(
    input wire clk,en,we,
    input wire [AW-1:0] addr,
    input wire [WIDTH-1:0] din,
    output wire [WIDTH-1:0] dout,
    input wire [13:0] march,
    output wire mismatch
);
`ifndef SYNTHESIS
    if(AW!=9 || (WIDTH!=9 && WIDTH!=12)) initial $fatal(1,"geometry");
`endif
    wire [31:0] q;
    wire select_test=march[13];
    wire [31:0] payload={{(32-WIDTH){1'b0}},din};
    uart_sram512x32 macro_cell(.clk,
        .en(select_test ? march[12] : en),.we(select_test ? march[11] : we),
        .addr(select_test ? march[8:0] : addr),
        .din(select_test ? {32{march[10]}} : payload),.dout(q));
    assign mismatch=(q!={32{march[9]}});
    assign dout=q[WIDTH-1:0];
endmodule
