`timescale 1ns/1ps
// Half-duplex line ownership. The tail starts only after the UART has
// accounted for its complete final stop bit, including the serializer tail.
module uart_turnaround (
    input wire clk, resetn, enabled, tick, request, transmitting, rx_free,
    input wire [7:0] lead_ticks, tail_ticks,
    output reg drive, output wire ready
);
    reg [7:0] lead, tail;
    assign ready=drive && lead==0;
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin drive<=0; lead<=0; tail<=0; end
        else if (!enabled) begin drive<=0; lead<=0; tail<=0; end
        else if (tick) begin
            if (!drive) begin
                if (request && rx_free) begin
                    drive<=1;
                    lead<=lead_ticks;
                    tail<=tail_ticks;
                end
            end else begin
                if (lead!=0) lead<=lead-1'b1;
                if (request || transmitting) tail<=tail_ticks;
                else if (tail>1) tail<=tail-1'b1;
                else begin drive<=0; tail<=0; end
            end
        end
    end
endmodule

// The optical receiver is active low. Capture pulses at clk resolution,
// then hold through the normal UART vote window in sample-tick units.
module uart_sir_rx (
    input wire clk, resetn, enabled, tick, pin,
    output wire level
);
    reg old;
    reg [3:0] width_left;
    always @(posedge clk or negedge resetn)
        if (!resetn) begin old<=1; width_left<=0; end
        else if (!enabled) begin old<=1; width_left<=0; end
        else begin
            old<=pin;
            if (old && !pin) width_left<=12;
            else if (tick && width_left!=0) width_left<=width_left-1'b1;
        end
    assign level=(width_left==0);
endmodule

// LIN receive header. Count synchronized clk edges across eight sync bits.
// Periods are compared independently so a missing transition cannot pass
// merely by having the right total length. Commit only inside a valid stop.
module uart_lin_sync #(parameter bit FRACTIONAL=1) (
    input wire clk, resetn, enabled, tick, pin, tx_active,
    output reg locked, break_event, error_event, update,
    output wire searching,
    output reg [23:0] rate
);
    localparam [2:0] WAIT_LOW=0, DOMINANT=1, DELIMITER=2, SYNC=3, STOP=4;
    reg [2:0] state;
    reg [7:0] low_ticks;
    reg [5:0] wait_ticks;
    reg last_pin;
    reg [3:0] transitions;
    reg [21:0] interval, first;
    reg [23:0] span;
    wire changed=pin!=last_pin;
    wire [21:0] tolerance=(first>>3)+1'b1;
    wire inconsistent=interval<16 || interval>first+tolerance || interval<first-tolerance;
    // In Q16.8 units, divisor = elapsed clocks * 256 / (8 * 16).
    wire [24:0] measured={span,1'b0};
    wire [24:0] rounded=measured+25'd128;
    wire [24:0] candidate=FRACTIONAL ? measured : {rounded[24:8],8'd0};
    assign searching=state!=WAIT_LOW;
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin
            state<=WAIT_LOW; locked<=0; low_ticks<=0; wait_ticks<=0;
            last_pin<=1; interval<=0; transitions<=0; first<=0; span<=0;
            rate<=0; update<=0; break_event<=0; error_event<=0;
        end else begin
            last_pin<=pin;
            update<=0;
            break_event<=0;
            error_event<=0;
            if (!enabled) begin
                state<=WAIT_LOW; locked<=0; low_ticks<=0; wait_ticks<=0;
            end else if (tx_active) begin
                low_ticks<=0;
                state<=WAIT_LOW;
            end else begin
                if (pin) low_ticks<=0;
                else if (tick && low_ticks!=255) low_ticks<=low_ticks+1'b1;
                if (tick) wait_ticks<=wait_ticks+1'b1;
                if (tick && !pin && low_ticks==175) begin
                    break_event<=1;
                    locked<=0;
                    state<=DOMINANT;
                end else case (state)
                    DOMINANT: if (pin) begin state<=DELIMITER; wait_ticks<=0; end
                    DELIMITER: begin
                        if (wait_ticks>=48 || (!pin && wait_ticks<8)) begin
                            error_event<=1; state<=WAIT_LOW;
                        end else if (!pin) begin
                            transitions<=0; interval<=1; span<=0;
                            wait_ticks<=0; state<=SYNC;
                        end
                    end
                    SYNC: begin
                        if (transitions<8) span<=span+1'b1;
                        interval<=interval+1'b1;
                        if (wait_ticks>=32 || (changed &&
                            (interval<16 || (transitions!=0 && inconsistent)))) begin
                            error_event<=1; state<=WAIT_LOW;
                        end else if (changed) begin
                            wait_ticks<=0; interval<=1;
                            if (transitions==0) first<=interval;
                            transitions<=transitions+1'b1;
                            if (transitions==8) state<=STOP;
                        end
                    end
                    STOP: begin
                        interval<=interval+1'b1;
                        if (!pin || candidate[24] || candidate[23:8]==0) begin
                            error_event<=1; state<=WAIT_LOW;
                        end else if (interval>=(first>>1)) begin
                            rate<=candidate[23:0]; update<=1; locked<=1;
                            state<=WAIT_LOW;
                        end
                    end
                    default: state<=WAIT_LOW;
                endcase
            end
        end
    end
endmodule

// Passive LIN subscriber. Inspect bytes on admission to the RX queue. Never
// consume or rewrite them. Only a validated sync can open a new transaction.
module uart_lin_frame (
    input wire clk, resetn, enabled, tick, begin_frame, new_break, flush,
    input wire [3:0] length,
    input wire classic, arrived, lost,
    input wire [10:0] incoming,
    input wire [6:0] clear_events,
    output wire active,
    output reg [6:0] events,
    output reg [7:0] pid
);
    localparam [1:0] IDLE=0, IDENT=1, DATA=2, CHECK=3;
    reg [1:0] state;
    reg [3:0] left;
    reg [7:0] sum;
    reg [8:0] elapsed;
    wire [7:0] octet=incoming[10:3];
    wire p0=octet[0]^octet[1]^octet[2]^octet[4];
    wire p1=~(octet[1]^octet[3]^octet[4]^octet[5]);
    wire diagnostic=octet[5:1]==5'd30;
    wire bad_id=octet[7:6]!={p1,p0} || octet[5:1]==31 || (diagnostic && length!=8);
    wire [8:0] wide={1'b0,sum}+{1'b0,octet};
    wire [7:0] folded=wide[7:0]+{7'b0,wide[8]};
    assign active=state!=IDLE;

    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin
            state<=IDLE; events<=0; pid<=0; left<=0; elapsed<=0; sum<=0;
        end else if (!enabled) begin
            state<=IDLE; events<=0; pid<=0; left<=0; elapsed<=0; sum<=0;
        end else begin
            events<=events & ~clear_events;
            if (begin_frame) begin
                state<=IDENT; left<=length; elapsed<=0; sum<=0;
            end else if (active) begin
                if (new_break || flush) begin state<=IDLE; events[4]<=1; end
                else if (arrived) begin
                    elapsed<=0;
                    if (lost) begin state<=IDLE; events[5]<=1; end
                    else if (|incoming[2:0]) begin state<=IDLE; events[3]<=1; end
                    else if (state==IDENT) begin
                        pid<=octet;
                        if (bad_id) begin state<=IDLE; events[1]<=1; end
                        else begin
                            sum<=classic || diagnostic ? 8'b0 : octet;
                            state<=DATA;
                        end
                    end else if (state==DATA) begin
                        left<=left-1'b1;
                        sum<=folded;
                        if (left==1) state<=CHECK;
                    end else begin
                        state<=IDLE;
                        if (octet==~sum) events[0]<=1;
                        else events[2]<=1;
                    end
                end else if (tick) begin
                    if (elapsed==319) begin state<=IDLE; events[6]<=1; end
                    else elapsed<=elapsed+1'b1;
                end
            end
        end
    end
endmodule
