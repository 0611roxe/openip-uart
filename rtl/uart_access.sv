`timescale 1ns/1ps
// APB4 peripheral with word-spaced byte registers. All bus effects use
// the single, successful terminal beat. A timeout of zero disables waits.
module uart_access #(
    parameter integer TIMEOUT=0, PROTECTION=0
) (
    input wire clk, resetn, psel, penable, pwrite, lane0, strobed,
    input wire [2:0] pprot,
    input wire [7:0] paddr,
    input wire dlab, testing, nine, no_space, no_data, locked,
    output wire pready, pslverr, wr, rd
);
    localparam integer W=TIMEOUT<2 ? 1 : $clog2(TIMEOUT+1);
    reg [W-1:0] elapsed;
    wire access=resetn && psel && penable;
    wire [5:0] word_index=paddr[7:2];
    wire protected_access=(PROTECTION!=0 && (!pprot[0] || pprot[2])) ||
                          (PROTECTION==2 && pprot[1]);
    wire illegal=protected_access || |paddr[1:0] || (!pwrite && strobed) ||
                 (pwrite && lane0 && locked);
    wire tx=pwrite && lane0 && (word_index==0 || (nine && word_index==47));
    wire rx=!pwrite && word_index==0;
    wire blocked=(TIMEOUT!=0) && !testing && !dlab &&
                 ((tx && no_space) || (rx && no_data));
    // A newly available queue wins on the deadline.
    assign pready=!access || illegal || !blocked || elapsed==W'(TIMEOUT);
    assign pslverr=access && pready && (illegal || blocked);
    assign wr=access && pready && !pslverr && pwrite && lane0;
    assign rd=access && pready && !pslverr && !pwrite;
    always @(posedge clk or negedge resetn)
        if (!resetn) elapsed<=0;
        else if (!access || pready) elapsed<=0;
        else elapsed<=elapsed+1'b1;
endmodule
