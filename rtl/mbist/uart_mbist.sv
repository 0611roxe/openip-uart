`timescale 1ns/1ps
// One run per reset. All banks receive the same full-width March C- command.
// The last read is compared in the drain cycle before done is asserted.
module uart_mbist #(parameter integer BANKS=4)(
    input wire clk, resetn, mode, start,
    input wire [BANKS-1:0] mismatch,
    output reg active, busy, done,
    output reg [BANKS-1:0] failed,
    output reg [8:0] first_row,
    output reg [2:0] first_step,
    output wire [13:0] command
);
    reg sampled, second, drain, check, expected;
    reg [2:0] step, read_step;
    reg [8:0] row, read_row;
    wire reverse_order=step==3 || step==4;
    wire write_cycle=step==0 || second;
    wire write_data=second && step[0];
    wire last_row=reverse_order ? row==0 : row==511;
    wire enable=busy && !drain;
    assign command={active,enable,write_cycle,write_data,expected,row};

    always @(posedge clk or negedge resetn)
        if(!resetn) begin
            sampled<=0;active<=0;busy<=0;done<=0;drain<=0;
            check<=0;expected<=0;second<=0;row<=0;step<=0;
            failed<=0;first_row<=0;first_step<=0;read_row<=0;read_step<=0;
        end else begin
            if(!sampled) begin sampled<=1;active<=mode;end
            if(active && start && !busy && !done) busy<=1;
            check<=enable && !write_cycle;
            if(enable && !write_cycle) begin
                read_row<=row;read_step<=step;
                expected<=!step[0];
            end
            if(check) begin
                failed<=failed | mismatch;
                if(!( |failed) && |mismatch) begin
                    first_row<=read_row;first_step<=read_step;
                end
            end
            if(busy) begin
                if(drain) begin busy<=0;done<=1;end
                else if(step!=0 && step!=5 && !second) second<=1;
                else begin
                    second<=0;
                    if(!last_row) row<=reverse_order ? row-1'b1 : row+1'b1;
                    else if(step==5) drain<=1;
                    else begin
                        step<=step+1'b1;
                        row<=(step==2 || step==3) ? 9'd511 : 9'd0;
                    end
                end
            end
        end
endmodule
