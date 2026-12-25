"""Trace the generic synthesis netlist, including the inputs of each synchronizer."""
import json

def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def bit(module, name, index=0):
    return module['netnames'][name]['bits'][index]


def users(module, wire):
    return {(n,p) for n,cell in module['cells'].items() for p,b in cell['connections'].items()
            if wire in b and cell['port_directions'][p]=='input'}


def chain(module, pin, first, second, index):
    # Every first-stage Q must have exactly one sink, the next D.
    source=bit(module,pin)
    meta=bit(module,first,index)
    sync=bit(module,second,index)
    def stage(d,q):
        [(name,cell)] = [(n,c) for n,c in module['cells'].items() if c['connections'].get('Q')==[q]]
        require(cell['type']=='$_DFF_PN1_' and
                cell['connections']==dict(C=[bit(module,'clk')],R=[bit(module,'resetn')],D=[d],Q=[q]),
                (pin,name,cell))
        return (name,'D')
    first_load=stage(source,meta)
    second_load=stage(meta,sync)
    require(users(module,meta)=={second_load},(pin,'first-stage fanout'))
    return first_load


def verify(modules, config):
    w=modules['uart_selected']
    core=w['cells']['core']
    c=modules[core['type']]
    pins=core['connections']
    fast=config['fast_wake']
    sir=config['sir']
    for i,pin in enumerate(('dcd_n','ri_n','dsr_n','cts_n','uart_rx')):
        load=chain(w,pin,'wake_meta','wake_sync',i)
        require(users(w,bit(w,pin))=={load,('core',pin)},pin)
        require(pins[pin]==[bit(w,pin)],pin)
    require(pins['clk']==[bit(w,'core_clk')] and pins['ref_clk']==[bit(w,'clk')],'clock wiring')
    for i,pin in enumerate(('cts_n','dsr_n','ri_n','dcd_n')):
        load=chain(c,pin,'meta','sync_in',i)
        require(users(c,bit(c,pin))=={load},pin)
    require(len(c['netnames']['meta']['bits'])==5-int(fast),'core input count')
    raw=set()
    if fast:
        require(pins['rx_synced']==[bit(w,'wake_sync',4)],'second stage')
        require(users(c,bit(c,'rx_synced')),'unused synchronized input')
    else:
        require('rx_synced' not in pins,'undeclared shared path')
        raw.add(chain(c,'uart_rx','meta','sync_in',4))
    if sir:
        ir=c['cells']['ir_front']
        require(ir['connections']['clk']==[bit(c,'ref_clk')],'IR clock')
        m=modules[ir['type']]
        first=chain(m,'pin','meta','sync_pin',0)
        require(users(m,bit(m,'pin'))=={first},'IR fanout')
        raw.add(('ir_front','pin'))
    require(users(c,bit(c,'uart_rx'))==raw,'raw RX bypass')
    return 10-int(fast)+int(sir)


def inspect(kit, config):
    modules=json.loads((kit/'build/uart.json').read_text())['modules']
    count=verify(modules,config)
    if config['fast_wake']:
        # Corrupt only the in-memory graph and require a specific diagnostic.
        w=modules['uart_selected']
        w['cells']['core']['connections']['rx_synced']=[bit(w,'wake_meta',4)]
        try:
            verify(modules,config)
        except RuntimeError as error:
            require(error.args==(('uart_rx','first-stage fanout'),),error)
        else:
            raise RuntimeError('first-stage substitution accepted')
    return count
