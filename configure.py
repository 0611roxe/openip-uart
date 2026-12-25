"""Build a standalone UART kit from a named preset or a strict JSON configuration."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from tools import mbist, options, specialize
from tools.specialize import edit

IP = Path(__file__).resolve().parent
WORK = IP / 'build'
OUT = IP / 'out'
PROTOCOLS = ('rs485', 'nine', 'sir', 'lin')


def unique(items):
    result = {}
    for k, v in items:
        if k in result:
            raise ValueError('duplicate configuration key: ' + k)
        result[k] = v
    return result


def read(path):
    return json.loads(path.read_text(), object_pairs_hook=unique)


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + '\n')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


PROFILES = read(IP/'config/profiles.json')


def resolve(raw):
    defaults = PROFILES['basic']
    if not isinstance(raw, dict) or raw.keys() - defaults.keys():
        raise ValueError('expected a JSON object with documented keys')
    c = defaults | raw
    for k, value in c.items():
        if type(value) is not type(defaults[k]):
            raise ValueError(f'wrong type for {k}')
    if c['depth'] not in (128, 1024, 2048) or (c['depth'] == 128 and c['mbist']):
        raise ValueError('choose depth 128, 1024 or 2048. MBIST requires SRAM')
    if not 0 <= c['timeout'] <= 65535 or c['protection'] not in (0, 1, 2):
        raise ValueError('invalid APB timeout or protection')
    if c['auto_address'] and not c['nine']:
        raise ValueError('auto_address requires nine')
    return c


def inputs():
    files = [Path(__file__).resolve(), IP/'upstream.sha256', IP/'LICENSE', IP/'NOTICE',
             IP/'docs/FONT-LICENSE.txt', IP/'docs/assets/ecos_logo_color.svg']
    for name in ('rtl','sim','sw','constraints','config','spec','tools','vendor'):
        files.extend(p for p in (IP/name).rglob('*') if p.is_file() and '__pycache__' not in p.parts)
    return {str(f.relative_to(IP)):digest(f) for f in files}


def profile(name, c):
    p = read(IP/'spec/platform.json')
    p['config'].update({k:c[k] for k in (*PROTOCOLS, *options.KEYS, 'depth')},
                       storage='sync' if c['depth'] > 128 else 'registers')
    p['parameters'].update({k.upper():int(c[k]) for k in PROTOCOLS}, AW=c['depth'].bit_length()-1)
    p.update(name=name, banks=c['depth']//256, mbist='march_c_minus' if c['mbist'] else 'none',
             options=dict(managed=True, clock_gating=True, direction='independent' if c['rs485'] else 'disabled'),
             bus=dict(apb4=True, protection=c['protection'], timeout=c['timeout']), inputs=inputs())
    return p


def registers(c):
    x = sum(c[k] << i for i,k in enumerate(PROTOCOLS))
    o = options.mask(c)
    pc = c['rs485'] + 2*c['sir'] + 4*c['nine'] + 8*bool(c['timeout']) + 16*c['protection']
    n = c['depth']
    values = dict(XCAP=x, OPTSTAT=o, PCAP=pc, DEPTH=n & 255, DEPTH_H=n >> 8)
    include = dict(XDIR=c['rs485'], IRCTRL=c['sir'], AMASK=c['nine'], ADDR2=c['nine'], ACTRL=c['nine'],
                   RTSMARK=c['independent_rts'], RTSMARK_H=c['independent_rts'],
                   DMASEL=c['dma_modes'], TXADDR=c['auto_address'], OPTSTAT=bool(o))
    disabled = set()
    for enabled, keys in [(x,'XMODE XSTAT'), (c['rs485'],'RSLEAD RSTAIL'), (c['nine'],'XADDR TX9 RX9'),
                          (c['lin'],'LINDL LINDH LINFR LINCFG LINSTAT LINPID'),
                          (n>128,'TXMARK_H TXCOUNT_H RXCOUNT_H')]:
        if not enabled:
            disabled.update(keys.split())
    table = []
    for row in read(IP/'spec/registers.json'):
        key = row[0]
        if not include.get(key, True):
            continue
        if key in disabled:
            row[2:6] = ['R','disabled','00','Reads zero. Writes have no effect.']
        if key in values:
            row[4] = f'{values[key]:02X}'
        if key == 'OPTSTAT' and not c['auto_address']:
            row[-1][:2] = ['7:4 RSVD']
        table.append(row)
    return table, x, pc


def emit(kit, c, p):
    for folder in ('sim','sw','constraints','spec','rtl'):
        (kit/folder).mkdir()
    def copy(name, dest=None):
        shutil.copyfile(IP/name, kit/(dest or name))
    def patch(name, *pairs):
        path = kit/name
        data = path.read_text()
        for a,b in pairs:
            data = edit(data, a, b)
        path.write_text(data)
    for name in ('LICENSE','NOTICE'):
        shutil.copyfile(IP/name,kit/name)
    copy('upstream.sha256')
    for src in sorted((IP/'rtl').glob('*.*')):
        copy(src.relative_to(IP))
    for src in sorted((IP/'sim').glob('*')):
        if src.name not in ('kit.mk','march.sv','model.sv') and src.is_file():
            copy(src.relative_to(IP))
    copy('sim/kit.mk','Makefile')
    copy('constraints/platform.sdc','platform.sdc')
    copy('constraints/uart.upf')
    for folder in ('include','src'):
        (kit/'sw'/folder).mkdir()
        for src in sorted((IP/'sw'/folder).glob('*')):
            if src.name!='uart_managed.h' or c['rs485']:
                copy(src.relative_to(IP))
    n = c['depth']
    queue = kit/'rtl/uart_queue.sv'
    data, count = re.subn(r'^`ifdef OPENIP_SYNC_STORAGE\n(.*?)^`else\n(.*?)^`endif\n',
                          lambda m:m.group(1 if n>128 else 2), queue.read_text(), flags=re.M|re.S)
    assert count==1
    queue.write_text(data)
    core = kit/'rtl/uart_ip.sv'
    data = core.read_text()
    policy = f'.TIMEOUT({c["timeout"]}),.PROTECTION({c["protection"]})'
    assert data.count('.TIMEOUT(8),.PROTECTION(2)')==2
    core.write_text(data.replace('.TIMEOUT(8),.PROTECTION(2)',policy))
    patch('rtl/uart_ip.sv', ('.DIR(1)',f'.DIR({int(c["rs485"])})'))
    wrapper = kit/'rtl/uart_selected.sv'
    s = wrapper.read_text()
    params = ','.join(f'.{k}({v})' for k,v in sorted(p['parameters'].items()))
    start,end = s.index('uart_ip #(')+len('uart_ip #('), s.index(') core(')
    wrapper.write_text(s[:start]+params+s[end:])
    if not c['rs485']:
        patch('rtl/uart_selected.sv',(',\n    output wire rs485_de, rs485_re_n\n);',
                                       '\n);\n    wire rs485_de,rs485_re_n;'))
        patch('rtl/uart_platform.sv',('    wire both_n=',"    assign rs485_de=1'b0;\n    assign rs485_re_n=1'b0;\n    wire both_n="))
    specialize.specialize(kit/'rtl',c)
    modules = 'uart_queue.sv uart_transmitter.v uart_receiver.v uart_modes.sv uart_access.sv uart_features.sv uart_ip.sv'.split()
    if n>128:
        for f in ('banked.sv','ram.sv','leaf.sv'):
            copy('rtl/memory/'+f,'rtl/'+f)
            modules.append(f)
        for f in ('model.sv','march.sv'):
            copy('sim/'+f)
    modules.extend(['uart_selected.sv','uart_platform.sv'])
    files = ['rtl/'+m for m in modules]
    sources = '+incdir+rtl\n'+'\n'.join(files)+'\n'
    (kit/'files.f').write_text(sources)
    (kit/'sim.f').write_text(sources.replace('rtl/leaf.sv','sim/model.sv'))
    (kit/'synth.ys').write_text('read_verilog -sv -Irtl '+' '.join(files)+
        '\nhierarchy -check -top uart_platform\nsynth -top uart_platform\ncheck -assert\nwrite_json build/uart.json\n')
    patch('sim/test.sv',('integer DEPTH=128;',f'integer DEPTH={n};'))
    if c['mbist']:
        mbist.integrate(kit,n)
    if n>128 and not c['nine']:
        patch('rtl/ram.sv',('WIDTH!=9 && WIDTH!=12','WIDTH!=8 && WIDTH!=11'))
    if not c['sir']:
        patch('platform.sdc',('set RX_SHARED 0','set RX_SHARED 1'),
              ('if {$RX_SHARED ni {0 1}}','if {$RX_SHARED != 1}'),
              ('# Select shared only after verifying the wake and IR input chains were merged.',
               '# No infrared receiver. There are ten wake and serial input pins.'))
        patch('sim/constraints.tcl', ('foreach mode {0 1}','foreach mode {1}'),
              ('apply_template 0 $invalid','apply_template 1 $invalid'),
              ('{RX_SHARED 1}','{RX_SHARED 0}'),('RX_META_D [pins rx 10]','RX_META_D [pins rx 11]'))
    options.specialize(kit,c)
    rows,x,pc = registers(c)
    save(kit/'spec/registers.json',rows)
    save(kit/'profile.json',p)
    flags = dict(sorted(p['parameters'].items()))
    flags.update(DEPTH=n, DUAL=1, BANKS=p['banks'], MBIST=int(c['mbist']),
                 MBIST_COMMANDS=5120*int(c['mbist']),SYNC_RAM=int(n>128))
    header = '#ifndef OPENIP_UART_CONFIG_H\n#define OPENIP_UART_CONFIG_H\n#include "uart.h"\n'
    header += ''.join(f'#define UART_CFG_{k} {v}u\n' for k,v in flags.items())
    header += '#define uart_selected_mmio uart_mmio\n#define UART_CFG_MANAGED 1u\n#define UART_CFG_CLOCK_GATING 1u\n'
    header += f'#define UART_CFG_DIRECTION {int(c["rs485"])}u\n'
    if c['rs485']:
        header += '#include "uart_managed.h"\n'
    header += f'#define UART_CFG_APB4 1u\n#define UART_CFG_TIMEOUT {c["timeout"]}u\n#define UART_CFG_PROTECTION {c["protection"]}u\n'
    header += ''.join(f'#define UART_CFG_{k.upper()} {int(c[k])}u\n' for k in options.KEYS)
    header += f'#define UART_CFG_OPTIONS {options.mask(c)}u\n#include "uart_protocol.h"\n#endif\n'
    (kit/'sw/include/uart_config.h').write_text(header)
    sim = f'localparam integer W=32,LIMIT={c["timeout"]},PROT={c["protection"]},CAP={pc},ACK=1,MANAGED=1;\n'
    sim += f'localparam integer EXTENSIONS={x};\nlocalparam integer QUEUE_DEPTH={n},BANK_COUNT={n//256};\n'
    if c['mbist']:
        sim += '`define UART_TEST_MBIST\n'
    (kit/'sim/options.svh').write_text(sim+f'localparam integer OPTION_MASK={options.mask(c)};\n')


def generate(name,c,docs=False):
    if not re.fullmatch('[a-z][a-z0-9_]{0,47}',name):
        raise ValueError('expected a lower-case instance identifier')
    if name in PROFILES and c!=PROFILES[name]:
        raise ValueError('reserved profile name')
    WORK.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    dest = OUT/name
    if dest.is_symlink() or (dest.exists() and not ((dest/'SHA256SUMS').is_file() and
        (dest/'profile.json').is_file() and read(dest/'profile.json').get('name')==name)):
        raise ValueError('unrecognized destination')
    with tempfile.TemporaryDirectory(dir=WORK) as d:
        kit = Path(d)/'kit'
        kit.mkdir()
        p = profile(name,c)
        if docs:
            p['databook'] = [f'out/databook/Databook{lang}.{ext}' for lang in ('','.zh-CN')
                             for ext in ('pdf','html','md')]
            shutil.copyfile(IP/'docs/FONT-LICENSE.txt',kit/'FONT-LICENSE.txt')
        else:
            p['databook'] = []
        emit(kit,c,p)
        def run(script):
            subprocess.run([sys.executable,script],cwd=kit,check=True)
        run(IP/'tools/registers.py')
        run(IP/'tools/ipxact.py')
        shutil.rmtree(kit/'build')
        if docs:
            subprocess.run([sys.executable,'-m','tools.databook',kit],cwd=IP,check=True)
        (kit/'SHA256SUMS').write_text(''.join(f'{digest(f)}  {f.relative_to(kit)}\n'
            for f in sorted(kit.rglob('*')) if f.is_file()))
        run('sim/contract.py')
        previous = Path(d)/'previous'
        if dest.exists():
            dest.rename(previous)
        try:
            kit.rename(dest)
        except OSError:
            if previous.exists():
                previous.rename(dest)
            raise
    print('KIT_READY',name,flush=True)


if __name__=='__main__':
    if not __debug__:
        sys.exit('Enable Python assertions')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name',nargs='?')
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--preset',choices=sorted(PROFILES))
    group.add_argument('--config',type=Path)
    parser.add_argument('--list',action='store_true')
    parser.add_argument('--docs',action='store_true',help='include bilingual Databooks')
    args=parser.parse_args()
    if args.list:
        print('\n'.join(PROFILES))
        sys.exit()
    try:
        name=args.name or ('custom' if args.config else args.preset or 'basic')
        raw=read(args.config) if args.config else PROFILES[args.preset or name]
        generate(name,resolve(raw),args.docs)
    except (ValueError,KeyError,OSError) as error:
        parser.error(str(error))
