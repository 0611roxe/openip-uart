`timescale 1ns/1ps
(* blackbox *)
module uart_sram512x32(
    input wire clk,en,we,
    input wire [8:0] addr,
    input wire [31:0] din,
    output wire [31:0] dout
);
endmodule
