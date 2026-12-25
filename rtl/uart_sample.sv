// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
// Absolute positions are relative to the first low sample, numbered zero.
// A bitmap collects the payload. No parity or stop symbols enter the data.
module uart_sample (
    input wire clk, rst, clear, tick, pin, nine,
    input wire [5:0] format,
    output wire occupied,
    output reg valid, mark,
    output reg [10:0] record,
    output wire [7:0] duration
);
    wire [3:0] width_bits = 4'd5 + {2'b0,format[1:0]};
    wire [7:0] extra = {width_bits,4'b0}+8'd24;
    wire [7:0] center = extra + (format[3] ? 8'd16 : 8'd0);
    assign duration = center + (!format[2] ? 8'd8 : format[1:0]==0 ? 8'd16 : 8'd24);
    wire [7:0] stop_at = center - {7'b0,format[3]};
    reg [7:0] age, payload, low_ticks;
    reg waiting, symbol, stop;
    wire parity_fault = !nine && format[3] &&
                        (symbol ^ !format[4] ^ (!format[5] && ^payload));
    assign occupied = waiting || age!=0;
    wire [2:0] index = age[6:4]-1'b1;
    wire payload_sample = age[3:0]==8 && age>=24 && age<extra;

    always @(posedge clk or posedge rst) begin
        if (rst) begin
            age<=0; valid<=0; waiting<=0; low_ticks<=0;
            payload<=0; symbol<=0; stop<=1; record<=0; mark<=0;
        end else if (clear) begin
            age<=0; valid<=0; waiting<=0; low_ticks<=0;
            payload<=0; symbol<=0; stop<=1; record<=0; mark<=0;
        end else begin
            valid<=0;
            // A release between baud enables also interrupts a break.
            if (pin) low_ticks<=0;
            if (tick) begin
                // Measure the uninterrupted low interval independently of
                // sampling. A low stop can grow into a break after any data.
                if (!pin && !waiting) low_ticks<=low_ticks+1'b1;
                if (waiting) begin
                    if (pin) waiting<=0;
                end else if (low_ticks==duration-1'b1) begin
                    valid<=1; mark<=0; record<=11'd5;
                    age<=0; waiting<=!pin;
                end else if (age==0) begin
                    if (!pin) begin
                        age<=1; payload<=0; symbol<=0;
                    end
                end else if (age<=stop_at) begin
                    age<=age+1'b1;
                    if (age==8 && pin) age<=0;
                    if (payload_sample) payload[index]<=pin;
                    if (age==extra) symbol<=pin;
                    if (age==stop_at) stop<=pin;
                end else if (stop || pin) begin
                    // A new start may coincide with delivery of the last frame.
                    valid<=1; mark<=nine && symbol;
                    record<={payload,1'b0,parity_fault,!stop};
                    age<={7'b0,!pin}; payload<=0; symbol<=0;
                end
            end
        end
    end
endmodule
