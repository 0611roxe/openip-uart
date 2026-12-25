"""Independent bus, line, memory, fault, clock and reset regression."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
IP = HERE.parent
sys.path.insert(0,str(IP))
import configure
import domains
import evidence
from synchronizers import require

REFERENCE = configure.read(HERE/'reference.json')
GRID = [(3000,5000,0),(3000,5000,4998),(7001,3001,91),
        (13000,5000,4999),(5000,5000,0),(5000,5000,4999)]


def design(kit):
    files={}
    for name in ('rtl','sw','constraints','files.f','sim.f','synth.ys','platform.sdc','Makefile','sim'):
        base=kit/name
        for f in base.rglob('*') if base.is_dir() else [base]:
            if not f.is_file() or f.name=='contract.py':
                continue
            data=f.read_bytes()
            files[str(f.relative_to(kit))]=sha256(data).hexdigest()
    return sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()


def runner(kit,work):
    def run(key,args,reject=None):
        log=work/(key+'.log')
        with log.open('w') as f:
            status=subprocess.run(args,cwd=kit,stdout=f,stderr=subprocess.STDOUT,timeout=900).returncode
        text=log.read_text()
        if reject is None and status==0:
            return text
        if reject and status>0 and reject in text and 'FAIL ' in text:
            return text
        raise RuntimeError(f'{log}\n{text[-900:]}')
    return run


def tool(name):
    return os.getenv(name.upper(),name)


def test(name,extended):
    kit=configure.OUT/name
    work=configure.WORK/'verification'/name
    work.mkdir(exist_ok=True,parents=True)
    c=configure.resolve(configure.PROFILES[name])
    configure.generate(name,c,docs=extended)
    before=configure.digest(kit/'SHA256SUMS')
    run=runner(kit,work)
    ref=REFERENCE[name]
    require(design(kit)==ref['design'],f'{name} design differs from release')
    output=run('check',['make','-j1','check'])
    for marker in ('CONTRACT_PASS','BRIDGE_PASS','STORAGE_PASS','POWER_INTENT_PASS',
                   'SDC_TEMPLATE_PASS','PLATFORM_PASS','DUAL_SDK_PASS','POLICY_PASS'):
        require(marker in output,(name,marker))
    for marker,k in [('DUPLEX_PASS','rs485'),('ADDRESS_FILTER_PASS','nine'),
                     ('IR_NARROW_LOOP_PASS','sir'),('MBIST_PASS','mbist')]:
        require(output.count(marker)==3*int(c[k]),(name,marker))
    if c['depth']>128:
        require('MARCH_PASS' in output and 'INJECTION_PASS' in output,name)
    run('reset-compile',[tool('iverilog'),'-g2012','-Isim','-s','reset_check',
                         '-f','sim.f','-o',work/'reset',HERE/'reset.sv'])
    resets=0
    for i,(ph,sh,offset) in enumerate(GRID):
        text=run('reset'+str(i),[tool('vvp'),work/'reset',f'+P={ph}',f'+S={sh}',f'+O={offset}'])
        record,=[s for s in text.splitlines() if s.startswith('RESET_PASS ')]
        fields=list(map(int,record.split()[1:]))
        require(fields[:4]==[ph,sh,offset,33 if c['mbist'] else 30] and fields[4]>0,record)
        resets+=fields[3]
    require(resets==ref['resets'],name)
    stats=dict(kit=before,resets=resets,design=ref['design'])
    if extended:
        stats['netlist']=domains.review(kit,c)
        stats['pins']=pins(kit,work,run,c)
    for source in ('bus','traffic') if extended else ('bus',):
        obj=work/source
        run(source+'-compile',command(kit,work,obj,source,run))
        text=run(source,[obj/'Vuart_platform'])
        actual=configure.digest(work/(source+'.log'))
        require(actual==ref[source],(name,source,actual,'unexpected waveform or response'))
        stats[source]=actual
        if source=='traffic':
            faults=sum(int(row.split(',')[2]) for row in text.splitlines() if row.startswith('fault,'))
            faults+=sum(map(int,text.splitlines()[0].split(',')[2:]))
            stats['rx']=evidence.reception(text,c['fast_wake'])
            stats.update(faults=faults,wake_points=text.count('\nwake,'))
    if extended and name=='full':
        stats['mutations']=mutate(kit,work,run)
    run('inventory',['sha256sum','--strict','--quiet','-c','SHA256SUMS'])
    require(before==configure.digest(kit/'SHA256SUMS'),name)
    configure.save(work/'result.json',stats)
    print('VERIFIED',name,'resets',resets,flush=True)
    return stats


def pins(kit,work,run,c):
    # Replay the exact generic mapped JSON inspected by domains.review.
    run('write-gates',[tool('yosys'),'-p','read_json build/uart.json; write_verilog -noattr build/gates.v'])
    gate=['build/gates.v']+(['sim/model.sv'] if c['depth']>128 else [])
    logs={}
    edges={}
    for kind,files in [('rtl',['-f','sim.f']),('gate',gate)]:
        key='pins-'+kind
        run(key+'-compile',[tool('iverilog'),'-g2012','-Isim','-s','pins','-o',work/key,*files,os.path.relpath(HERE/'pins.sv',kit)])
        text=run(key,[tool('vvp'),work/key])
        require('PINS_PASS' in text and ('MARCH ' in text)==c['mbist'],key)
        logs[kind]=configure.digest(work/(key+'.log'))
        key='edges-'+kind
        run(key+'-compile',[tool('iverilog'),'-g2012','-Isim','-s','edges','-o',work/key,*files,os.path.relpath(HERE/'edges.sv',kit)])
        require('EDGES_PASS' in run(key,[tool('vvp'),work/key]),key)
        edges[kind]=configure.digest(work/(key+'.log'))
    require(logs['rtl']==logs['gate'] and edges['rtl']==edges['gate'],(kit.name,logs,edges))
    return dict(logs=logs,edges=edges,mapped=configure.digest(kit/'build/uart.json'))


def command(kit,work,obj,source,run):
    objects=[]
    for stem in ('uart','uart_safe','uart_flow_checked'):
        dest=work/(stem+'.o')
        run(stem,[tool('cc'),'-std=c11','-Wall','-Wextra','-Werror','-Isw/include',
            '-c','sw/src/'+stem+'.c','-o',dest])
        objects.append(dest)
    return [tool('verilator'),'--cc','--exe','--build','--assert','-j','2',
            '--top-module','uart_platform','-Mdir',obj,'-f','sim.f',
            '-CFLAGS',f'-I{kit}/sw/include -std=c++17',HERE/(source+'.cpp'),*objects]


def mutate(kit,work,run):
    changes=[
        ('ownership','uart','return (p->read(p->ctx, 0xfcu) & 0x80u) != 0;', 'return 0;', '!sent && !used'),
        ('acknowledge','uart_safe','uint8_t cap = read_reg(t, UART_CAP);',
         'uint8_t cap = read_reg(t, UART_CAP); (void)read_reg(t, UART_USR);','after==199'),
        ('option','uart_safe','(status & 15u) != UART_CFG_OPTIONS','0','==UART_UNSUPPORTED'),
        ('cap','uart_safe','!(cap & UART_CAP_PEEK_MASK)','0','==UART_UNSUPPORTED'),
        ('service','uart','t->tx_left && prefix_pending(p)','0','word=2 got=193 want=194')]
    for case,stem,old,new,marker in changes:
        path=work/case
        path.mkdir(exist_ok=True)
        source=(kit/'sw/src'/(stem+'.c')).read_text()
        require(source.count(old)==1,case)
        (path/'bad.c').write_text(source.replace(old,new))
        run(case+'-cc',[tool('cc'),'-std=c11','-Isw/include','-c',path/'bad.c','-o',path/'bad.o'])
        objects=[path/'bad.o' if s==stem else work/(s+'.o') for s in ['uart','uart_safe','uart_flow_checked']]
        obj=work/'bus'
        run(case+'-link',[tool('cxx') if 'CXX' in os.environ else 'g++',
            *[obj/f for f in ('bus.o','verilated.o','verilated_threads.o','Vuart_platform__ALL.a')],
            *objects,'-pthread','-latomic','-o',path/'probe'])
        run(case+'-reject',[path/'probe'],marker)
    return [x[0] for x in changes]


def invalid():
    settings=[None,[],{'depth':129},{'depth':True},{'mbist':True},{'timeout':-1},{'timeout':65536},
              {'protection':3},{'auto_address':True},{'rts':True},{'nine':False,'auto_address':True}]
    settings.extend({key:v} for key in (*configure.PROTOCOLS,*configure.options.KEYS) for v in (1,0,None,'false'))
    for raw in settings:
        try:
            configure.resolve(raw)
        except ValueError:
            continue
        raise RuntimeError(f'invalid settings accepted {raw}')
    try:
        json.loads('{"nine":true,"nine":false}',object_pairs_hook=configure.unique)
    except ValueError:
        return len(settings)+1
    raise RuntimeError('duplicate keys accepted')


def main():
    if not __debug__:
        sys.exit('Enable Python assertions')
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('--full',action='store_true')
    args.add_argument('names',nargs='*')
    opt=args.parse_args()
    names=opt.names or (list(REFERENCE) if opt.full else ['basic','full','full_march2048'])
    require(set(names)<=REFERENCE.keys() and len(set(names))==len(names),'invalid or duplicate profile')
    require(set(configure.PROFILES)==set(REFERENCE),'profile list mismatch')
    release=opt.full and set(names)==REFERENCE.keys()
    if release:
        (configure.WORK/'matrix.json').unlink(missing_ok=True)
        source=evidence.identity()
    before=configure.inputs()
    require(invalid()==44,'guard')
    with ThreadPoolExecutor(int(os.environ.get('UART_JOBS','2'))) as pool:
        jobs={n:pool.submit(test,n,opt.full) for n in names}
        results={n:j.result() for n,j in jobs.items()}
    require(before==configure.inputs(),'generator changed while testing')
    if release:
        require(sum(x['faults'] for x in results.values())==2630,'fault coverage')
        require(sum(x['wake_points'] for x in results.values())==239616,'wake coverage')
        require(sum(x['resets'] for x in results.values())==4734,'reset coverage')
        require(source==evidence.identity(),'tools or test sources changed')
        configure.save(configure.WORK/'matrix.json',dict(source=source,profiles=results,invalid=44))
    print('PASS',len(results),'profiles and 44 invalid settings')


if __name__=='__main__':
    main()
