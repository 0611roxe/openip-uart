    // Only arm with an empty multi-entry FIFO. The bridge serializes APB
    // commands. The second reserved slot is filled on the very next clock.
    reg [7:0] prefix_byte,first_payload;
    reg prefix_armed,payload_pending;
    wire prefix_locked=(a==40 && (!nine || !multi || testing || busy || !empty ||
                        lcr[6] || prefix_armed || payload_pending)) ||
                       (a==47 && prefix_armed) ||
                       ((a==0 || a==47) && payload_pending);
    wire insert_prefix=put && prefix_armed;
    wire enqueue=put || (payload_pending && !flush_tx);
    wire [7:0] enqueue_byte=payload_pending ? first_payload : insert_prefix ? prefix_byte : wd;
    wire enqueue_mark=insert_prefix || (marked && !payload_pending);
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin
            prefix_armed<=0; payload_pending<=0; prefix_byte<=0; first_payload<=0;
        end else if (flush_tx || change_mode) begin
            prefix_armed<=0; payload_pending<=0; prefix_byte<=0; first_payload<=0;
        end else begin
            payload_pending<=insert_prefix;
            if (wr && a==40) begin prefix_byte<=wd; prefix_armed<=1; end
            if (insert_prefix) begin first_payload<=wd; prefix_armed<=0; end
        end
    end
