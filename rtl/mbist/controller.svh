    wire [13:0] march;
    wire [@LAST@:0] mismatch;
    uart_mbist #(.BANKS(@COUNT@)) controller(
        .clk(sclk),.resetn(sn),.mode(mbist_mode),.start(mbist_start),
        .mismatch,.active(mbist_active),.busy(mbist_busy),.done(mbist_done),
        .failed(mbist_failed),.first_row(mbist_row),.first_step(mbist_step),.command(march));
    // The selected UART remains in reset during destructive testing.
    // Its integrated gate is open in reset. The bridge only returns errors.
