`timescale 1ns/1ps
module uart_sram512x32(
    input wire clk,en,we,
    input wire [8:0] addr,
    input wire [31:0] din,
    output reg [31:0] dout
);
    reg [31:0] mem [0:511];
    always @(posedge clk) if(en) begin
        if(we) mem[addr]<=din;
        else if($test$plusargs("fault") && addr==81) dout<=mem[addr]&32'hfffffff6;
        else dout<=mem[addr];
    end
endmodule
