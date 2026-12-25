"""Structural checks on generic Yosys netlists and targeted negative controls."""
from collections import Counter
from functools import lru_cache
import json
from synchronizers import require
from synchronizers import bit, users, inspect


def structural(modules, mbist):
    top=modules['uart_platform']
    selected=modules['uart_selected']
    cells=top['cells']
    wires=lambda name:top['netnames'][name]['bits']
    def wire(key):
        return bit(top,key)
    p,s=wire('pclk'),wire('sclk')
    pn,sn=wire('pn'),wire('sn')
    both=wire('both_n')
    outputs={}
    ff={}
    for name,c in cells.items():
        ports=c['connections']
        for pin,bits in ports.items():
            if c['port_directions'][pin]=='output':
                for q in bits:
                    if type(q)==int:
                        require(q not in outputs,'multiple drivers')
                        outputs[q]=name
        if 'DFF' in c['type']:
            ff[ports['Q'][0]]=ports
    require(len(ff)==83,'bridge flop count')

    def gate(q,kind,a,b):
        cell=cells[outputs[q]]
        x=cell['connections']
        actual=(x['A'][0],x['B'][0])
        require(cell['type']==kind and (actual==(a,b) or (kind=='$_AND_' and actual==(b,a))),'reset logic')
    gate(both,'$_AND_',wire('presetn'),wire('sresetn'))
    for pin in ['presetn','sresetn']:
        require([name for name,_ in users(top,wire(pin))]==[outputs[both]],'raw reset bypass')
    links=set()
    for name,src,clk,rst in [('prelease','1',p,both),('srelease','1',s,both),
                             ('req_sync',wire('request'),s,sn),('ack_sync',wire('acknowledge'),p,pn),
                             ('irq_sync',wire('irq_level'),p,pn)]:
        a,b=wires(name)
        require(top['netnames'][name]['attributes']['async_reg']=='true','synchronizer attribute')
        for q,d in [(a,src),(b,a)]:
            require(ff[q]==dict(C=[clk],R=[rst],Q=[q],D=[d]),'synchronizer path')
        require(users(top,a)=={(outputs[b],'D')},'first stage fanout')
        if rst!=both:
            links.add((src,a))
    require({wire('pn'),wire('sn')}=={wires('prelease')[1],wires('srelease')[1]} and
            wire('irq')==wires('irq_sync')[1],'release or IRQ')
    release=set(wires('prelease')+wires('srelease'))
    require(users(top,both)=={(outputs[b],'R') for b in release},'combined reset loads')

    # Traverse combinational cones at every bridge D and enable. Serial and
    # MBIST module outputs are SCLK data, APB inputs are PCLK data.
    domains={q:x['C'][0] for q,x in ff.items()}
    for name in ('psel','penable','paddr','pprot','pwrite','pwdata','pstrb'):
        domains.update(dict.fromkeys(wires(name),p))

    @lru_cache(None)
    def origins(q):
        if not isinstance(q,int):
            return set()
        if q in domains:
            return {q}
        cell=outputs[q]
        if cell in ('serial','controller'):
            domains[q]=s
            return {q}
        c=cells[cell]
        return set().union(*(origins(v) for k,bits in c['connections'].items()
                             if c['port_directions'][k]=='input' for v in bits))

    for src,dst,n,c1,c2 in [('command','local_command',24,p,s),('response','result',9,s,p)]:
        a,b=wires(src),wires(dst)
        require(len(set(a))==len(set(b))==n,'bus width')
        for x,y in zip(a,b):
            require(ff[y]['D']==[x] and domains[x]==c1 and domains[y]==c2,'bundle mapping')
            links.add((x,y))
        for bank in [a,b]:
            require(len({ff[q]['E'][0] for q in bank})==1,'shared enable')
    seen=set()
    for q,z in ff.items():
        clk=domains[q]
        require(clk in (p,s) and z['R']==[both if q in release else pn if clk==p else sn],
                'wrong reset domain')
        for port in ('D','E'):
            for v in z.get(port,[]):
                for orig in origins(v):
                    if domains[orig]!=clk:
                        require(port=='D' and (orig,q) in links,'unexpected crossing')
                        seen.add((orig,q))
    require(seen==links and len(seen)==36,'missing crossing')
    for name in ('prdata','pready','pslverr','irq'):
        for v in wires(name):
            require(all(domains[x]==p for x in origins(v)),'APB return path')
    serial=cells['serial']['connections']
    require(serial['clk']==[s],'serial clock')
    for name in ('paddr','pprot','pstrb','pwrite','pwdata','penable','psel'):
        require(all(domains[x]==s for v in serial[name] for x in origins(v)),'serial APB path')
    if mbist:
        ctrl=cells['controller']['connections']
        require(ctrl['clk']==[s] and ctrl['resetn']==[sn],'MBIST domain')
        gate(serial['resetn'][0],'$_ANDNOT_',sn,wire('mbist_active'))
    else:
        require(serial['resetn']==[sn],'serial reset')

    model=modules['uart_clock_gate']
    parts={c['type']:c['connections'] for c in model['cells'].values()}
    require(len(model['cells'])==2 and set(parts)=={'$_DLATCH_N_','$_AND_'},'gate topology')
    latch,product=parts['$_DLATCH_N_'],parts['$_AND_']
    ck=bit(model,'clk')
    require(latch['D']==[bit(model,'enable')] and latch['E']==[ck] and
            {product['A'][0],product['B'][0]}=={ck,latch['Q'][0]} and
            product['Y']==[bit(model,'gated_clk')],'gate bypass')
    gate_inst=selected['cells']['gated.gate_impl']
    require(gate_inst['type']=='uart_clock_gate' and gate_inst['connections']=={
        k:[bit(selected,n)] for k,n in [('clk','clk'),('enable','run_clock'),('gated_clk','core_clk')]},
        'gate wiring')
    core=selected['cells']['core']
    for pin,net in [('clk','core_clk'),('ref_clk','clk'),('resetn','resetn')]:
        require(core['connections'][pin]==[bit(selected,net)],'core clock/reset')
    # Inventory local clocks and reset pins, including unreset storage flops.
    stats=Counter()
    for name,m in modules.items():
        if name=='uart_platform':
            continue
        for inst,c in m['cells'].items():
            z=c['connections']
            if 'DFF' in c['type']:
                require(z['C']==[bit(m,'clk')],'internal clock')
                if 'R' in z:
                    require(any(k in m['ports'] and z['R']==m['ports'][k]['bits']
                                for k in ('rst','resetn','wb_rst_i')),'internal reset')
                stats['reset' if 'R' in z else 'unreset']+=1
            elif c['type'] in modules and 'clk' in z and name!='uart_selected':
                clock='ref_clk' if inst in ('access_unit','ir_front') else 'clk'
                require(z['clk']==[bit(m,clock)],'child clock')
                for pin in ('resetn','rst','wb_rst_i'):
                    if pin in z:
                        net='resetn' if pin=='resetn' else ('rst' if 'rst' in m['netnames'] else 'wb_rst_i')
                        require(z[pin]==[bit(m,net)],'child reset')
    return dict(bridge_flops=len(ff),crossings=len(seen),module_flops=dict(stats))


def review(kit,c):
    name=kit.name
    mods=json.loads((kit/'build/uart.json').read_text())['modules']
    metrics=structural(mods,c['mbist'])
    metrics['inputs']=inspect(kit,c)
    top=mods['uart_platform']
    def ff(net):
        return next(x['connections'] for x in top['cells'].values()
                    if x['connections'].get('Q')==[bit(top,net)])
    product=next(x['connections'] for x in mods['uart_clock_gate']['cells'].values()
                 if x['type']=='$_AND_')
    bad=[(ff('request'),'R',bit(top,'sn'),'wrong reset domain'),
         (ff('request'),'E',bit(top,'ack_sync'),'first stage fanout'),
         (ff('request'),'E',bit(top,'irq_level'),'unexpected crossing'),
         (ff('result'),'D',bit(top,'response',1),'bundle mapping'),
         (ff('prelease'),'D',bit(top,'presetn'),'raw reset bypass'),
         (product,'A',bit(mods['uart_clock_gate'],'enable'),'gate bypass')]
    for obj,key,value,msg in bad:
        old=obj[key]
        obj[key]=[value]
        try:
            structural(mods,c['mbist'])
        except RuntimeError as e:
            require(str(e)==msg,(name,msg,str(e)))
        else:
            raise RuntimeError('undetected '+msg)
        finally:
            obj[key]=old
    metrics['rejected']=[case[-1] for case in bad]
    return metrics
