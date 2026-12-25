// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
// Prepare a complete wire image one tick before launch. The countdown
// schedules the next reservation in parallel with the final stop interval.
module uart_emit (
    input wire clk, rst, clear, tick, grant, available,
    input wire [5:0] format,
    input wire [7:0] data,
    input wire nine, mark, infrared, replace_head,
    output reg level,
    output wire consume,
    output wire occupied, light
);
    wire [3:0] width_bits = 4'd5 + {2'b0,format[1:0]};
    wire [7:0] payload = data & (8'hff >> (8-width_bits));
    wire check_bit = nine ? mark :
                     (!format[4] ^ (!format[5] && ^payload));
    wire [8:0] image = {1'b0,payload} |
                      ({8'hff,!format[3] || check_bit} << width_bits);
    wire [7:0] extra_stop = !format[2] ? 0 : format[1:0]==0 ? 8 : 16;
    wire [7:0] duration = {width_bits,4'b0} + (format[3] ? 8'd48 : 8'd32) + extra_stop;

    reg [7:0] left;
    reg [8:0] bits;
    reg [3:0] phase;
    reg [1:0] pulse;
    reg reserve, launch, retire;
    // A single-slot writer may arrive on the capture edge. Consume the
    // outgoing head immediately in that case, before the new byte is stored.
    wire capture = tick && reserve && grant && available;
    assign consume = retire || (capture && replace_head);
    assign occupied = |left || reserve || launch;
    assign light = infrared && |pulse;
    always @(posedge clk or posedge rst) begin
        if (rst) begin
            left<=0; phase<=0; pulse<=0; level<=1; bits<='1;
            reserve<=0; launch<=0; retire<=0;
        end else if (clear) begin
            left<=0; phase<=0; pulse<=0; level<=1; bits<='1;
            reserve<=0; launch<=0; retire<=0;
        end else begin
            retire<=0;
            if (!grant || !available) reserve<=0;
            if (tick) begin
                if (left!=0) left<=left-1'b1;
                if (pulse!=0) pulse<=pulse-1'b1;
                if (launch) begin
                    launch<=0;
                    left<=duration;
                    phase<=15;
                    level<=0;
                    pulse<=3;
                end else begin
                    if (capture) begin
                        reserve<=0;
                        launch<=1;
                        retire<=!replace_head;
                        bits<=image;
                    end else if (left<=3 && available && grant) reserve<=1;
                    if (left>1) begin
                        phase<=phase-1'b1;
                        if (phase==0) begin
                            level<=bits[0];
                            if (!bits[0]) pulse<=3;
                            bits<={1'b1,bits[8:1]};
                        end
                    end
                end
            end
        end
    end
endmodule
