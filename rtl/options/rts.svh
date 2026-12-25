    // Atomic high-then-low update. A zero watermark follows the RX trigger.
    reg [2:0] rts_stage;
    reg [10:0] rts_mark;
    wire [10:0] rts_next={rts_stage,wd};
    wire rts_locked=(a==37 && (testing || {1'b0,rts_next}>=capacity)) ||
                    (a==38 && (testing || |wd[7:3] || {1'b0,wd[2:0],8'b0}>=capacity));
    always @(posedge clk or negedge resetn)
        if (!resetn) begin rts_mark<=0; rts_stage<=0; end
        else if (soft_reset) begin rts_mark<=0; rts_stage<=0; end
        else if (wr && a==38) rts_stage<=wd[2:0];
        else if (wr && a==37) begin rts_mark<=rts_next; rts_stage<=0; end
