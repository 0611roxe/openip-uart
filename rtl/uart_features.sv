`timescale 1ns/1ps
// Optional APB4 profile registers. Keep the line control and the active
// data path on the same edge. XDIR changes require idle hardware.
module uart_features #(
    parameter bit DIR=0, SIR=0, NINE=0,
    parameter integer TIMEOUT=0, PROTECTION=0
) (
    input wire clk,resetn,soft_reset,wr,busy,testing,extended,empty,break_on,
    input wire [5:0] word_index,
    input wire [7:0] wd,
    input wire rs,driving,rts_n,
    output wire locked,duplex,rs485_de,rs485_re_n,
    output reg [4:0] irctrl,
    output reg [7:0] mask,second,
    output reg [1:0] filter_ctl,
    output reg [7:0] data
);
    reg [2:0] direction;
    wire configuring=word_index==58 || (word_index>=59 && word_index<=61);
    assign locked=(word_index==57 && (!DIR || wd>5 || busy || !empty || break_on || testing)) ||
                  (configuring && (extended || testing ||
                   (word_index==58 ? (!SIR || |wd[7:5]) : (!NINE || (word_index==61 && |wd[7:2])))));
    assign duplex=DIR && direction==5 && rs;
    assign rs485_de=DIR && (direction==5 ? rs && driving : direction==4 ? !rts_n : direction[0]);
    assign rs485_re_n=DIR && (direction==5 ? 1'b0 : direction==4 ? !rts_n : direction[1]);
    always @(posedge clk or negedge resetn)
        if (!resetn) begin direction<=0;irctrl<=0;mask<=8'hff;second<=0;filter_ctl<=0;end
        else if (soft_reset) begin direction<=0;irctrl<=0;mask<=8'hff;second<=0;filter_ctl<=0;end
        else if (wr && !locked) case(word_index)
            57:direction<=wd[2:0];
            58:irctrl<=wd[4:0];
            59:mask<=wd;
            60:second<=wd;
            61:filter_ctl<=wd[1:0];
            default:;
        endcase
    always @* case(word_index)
        57:data=DIR ? {5'b0,direction} : 0;
        58:data=SIR ? {3'b0,irctrl} : 0;
        59:data=NINE ? mask : 0;
        60:data=NINE ? second : 0;
        61:data=NINE ? {6'b0,filter_ctl} : 0;
        62:data={2'b0,2'(PROTECTION),TIMEOUT!=0,NINE,SIR,DIR};
        default:data=0;
    endcase
endmodule

// Qualify a synchronized active-low optical input independently of the
// baud enable. Six extra reference cycles bridge wake and clock restart.
module uart_ir_input(
    input wire clk,resetn,enabled,pin,
    input wire [2:0] minimum_minus_one,
    output wire pulse_n
);
    (* async_reg="true" *) reg meta,sync_pin;
    reg [3:0] width_low;
    reg [2:0] tail;
    always @(posedge clk or negedge resetn)
        if (!resetn) begin meta<=1;sync_pin<=1;end
        else begin meta<=pin;sync_pin<=meta;end
    always @(posedge clk or negedge resetn)
        if (!resetn) begin width_low<=0;tail<=0;end
        else if (!enabled) begin width_low<=0;tail<=0;end
        else if (sync_pin) begin
            width_low<=0;
            if (tail!=0) tail<=tail-1'b1;
        end else begin
            if (width_low<8) width_low<=width_low+1'b1;
            if (width_low>={1'b0,minimum_minus_one}) tail<=6;
        end
    assign pulse_n=tail==0;
endmodule

module uart_address_match(
    input wire [7:0] value,primary_addr,mask,second,
    input wire secondary,broadcast,
    output wire hit
);
    assign hit=(((value ^ primary_addr) & mask)==0) ||
               (secondary && value==second) || (broadcast && &value);
endmodule
