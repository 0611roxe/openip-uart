`timescale 1ns/1ps
// Replace the abstract leaf with a compatible technology binding.
module uart_ram_1rw #(parameter integer WIDTH=9,AW=9)(
    input wire clk,en,we,
    input wire [AW-1:0] addr,
    input wire [WIDTH-1:0] din,
    output wire [WIDTH-1:0] dout
);
`ifndef SYNTHESIS
    if(AW!=9 || (WIDTH!=9 && WIDTH!=12)) initial $fatal(1,"geometry");
`endif
    wire [31:0] q;
    uart_sram512x32 macro_cell(.clk,.en,.we,.addr,.din({{(32-WIDTH){1'b0}},din}),.dout(q));
    assign dout=q[WIDTH-1:0];
endmodule
