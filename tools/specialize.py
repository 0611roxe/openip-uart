"""Remove unused engines in a fixed kit, even for hierarchy-preserving synthesis."""
def edit(s,anchor,new):
    if s.count(anchor)!=1:raise ValueError('template mismatch '+anchor)
    return s.replace(anchor,new)


def replace_block(path, start, end, value):
    text = path.read_text()
    if text.count(start) != 1:
        raise ValueError(f'unexpected source structure for {start}')
    begin = text.index(start)
    stop = text.index(end, begin) + len(end)
    path.write_text(edit(text, text[begin:stop], value))


def specialize(rtl, cfg):
    core = rtl / 'uart_ip.sv'
    modes = rtl / 'uart_modes.sv'
    features = rtl / 'uart_features.sv'

    def prune(owner, module, name, ties):
        replace_block(owner, module + name, ');', ties)
        definition = features if module in ('uart_ir_input','uart_address_match') else modes
        replace_block(definition, 'module ' + module, 'endmodule', '')

    if not cfg['lin']:
        prune(core, 'uart_lin_sync', ' #(.FRACTIONAL(FRACTIONAL)) header(',
              'assign {lin_lock,lin_search,lin_break,lin_error,lin_update,measured_rate} = 29\'b0;')
        prune(core, 'uart_lin_frame', ' subscriber(',
              "assign {frame_active,frame_events,frame_pid} = 16'b0;")
    if not cfg['rs485']:
        prune(core, 'uart_turnaround', ' direction(', "assign {driving,rs_ready} = 2'b0;")
    if not cfg['nine']:
        prune(rtl / 'uart_receiver.v', 'uart_address_match', ' destination(', "assign addressed = 1'b0;")
    if not cfg['sir']:
        prune(core, 'uart_ir_input', ' ir_front(', "assign ir_qualified = 1'b1;")
        prune(core, 'uart_sir_rx', ' demod(', "assign ir_rx = 1'b1;")
        replace_block(rtl / 'uart_transmitter.v', '// Encode each zero separately', 'assign optical=|pulse;',
                      "assign optical = 1'b0;")
