"""Specialize only selected options. Fail closed on a changed insertion site."""
from pathlib import Path
from .specialize import edit

HERE = Path(__file__).resolve().parents[1]/'rtl/options'
KEYS = ('independent_rts', 'dma_modes', 'auto_address', 'fast_wake')


def mask(c):
    return sum(c[key] << i for i, key in enumerate(KEYS))


def shared_input(kit, s):
    # The always-on second stage is in SCLK, the parent of the gated clock.
    # Only IR qualification (if fitted) still needs the asynchronous core pin.
    wrapper = kit / 'rtl/uart_selected.sv'
    wrapper.write_text(edit(wrapper.read_text(), '.uart_rx,.uart_tx', '.uart_rx,.rx_synced(wake_sync[4]),.uart_tx'))
    s = edit(s, 'input wire uart_rx,', 'input wire uart_rx,rx_synced,')
    s = edit(s, '[4:0] meta, sync_in;', '[3:0] meta, sync_in;')
    s = edit(s, '[4:0] pipe1,pipe2;', '[3:0] pipe1,pipe2;')
    s = edit(s, 'meta<={uart_rx,MODEM', 'meta<={MODEM')
    s = edit(s, 'meta<=31; pipe1<=31; pipe2<=31; sync_in<=31;',
             'meta<=15; pipe1<=15; pipe2<=15; sync_in<=15;')
    assert 'sync_in[4]' in s
    s = s.replace('sync_in[4]', 'rx_synced')
    path = kit / 'platform.sdc'
    path.write_text(edit(path.read_text(), '11 - $RX_SHARED', '10 - $RX_SHARED')
                    .replace('ten wake', 'nine wake'))
    path = kit / 'sim/constraints.tcl'
    data = path.read_text()
    invalid = 11 if 'pins rx 11]' in data else 10
    data = edit(data, f'pins rx {invalid}]', f'pins rx {invalid-1}]')
    path.write_text(data.replace('11-$', '10-$'))
    return s


def specialize(kit, c):
    cap = mask(c)
    if not cap:
        return
    path = kit / 'rtl/uart_ip.sv'
    s = path.read_text()
    blocks,locks,reads = [],['locked'],[]
    armed = "1'b0"
    if c['independent_rts']:
        blocks.append('rts')
        locks.append('rts_locked')
        reads += [(37,'rts_mark[7:0]'), (38,"{5'b0,rts_mark[10:8]}")]
        s = edit(s, 'flow[1] ? trigger :', 'flow[1] ? rts_stop :')
        s = edit(s, 'wire trigger=nr>=threshold;', '''wire trigger=nr>=threshold;
    wire rts_stop=multi && rts_mark!=0 ? rx_used>={1'b0,rts_mark} : trigger;''')
    if c['dma_modes']:
        blocks.append('dma')
        locks.append('dma_locked')
        reads.append((39,"{7'b0,dma_level}"))
        for side in ('tx','rx'):
            s = edit(s, f'enter_test || ack_{side}', f'enter_test || dma_select || ack_{side}')
        for cond,reg in [('tx_low','tx_req'),('multi ? nt!=DEPTH : empty','tx_single'),
                         ('trigger','rx_req'),('data_ready','rx_single')]:
            s = edit(s, f'if ({cond}) {reg}<=1;', f'if (dma_level || ({cond})) {reg}<=({cond});')
    if c['auto_address']:
        blocks.append('address')
        locks.append('prefix_locked')
        reads.append((40,'prefix_byte'))
        armed = 'prefix_armed'
        s = edit(s, 'tx_fmt,put,wd,tick', 'tx_fmt,enqueue,enqueue_byte,tick')
        s = edit(s, 'test_head,nine,marked,sir', 'test_head,nine,enqueue_mark,sir')
        s = edit(s, 'if (put || !ier', 'if (enqueue || !ier')
    if c['fast_wake']:
        s = shared_input(kit, s)
    if blocks:
        # Declare the aggregate before the APB instance. Its terms depend on
        # registered state only, never on the terminal transfer strobes.
        s = edit(s, '    uart_access #(', '    wire option_locked;\n    uart_access #(')
        s = edit(s, '.locked,.pready', '.locked(option_locked),.pready')
        body = ''.join((HERE / (name+'.svh')).read_text() for name in blocks)
        body += '    assign option_locked='+' || '.join(locks)+';\n'
        s = edit(s, '    wire bad_config=', body+'    wire bad_config=')
    reads.append((63, "{"+armed+f",3'b0,4'h{cap:x}"+"}"))
    cases = ''.join(f'          {i}: result={expr};\n' for i,expr in reads)
    path.write_text(edit(s, '          default: result=feature_data;', cases+'          default: result=feature_data;'))
