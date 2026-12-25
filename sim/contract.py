"""Cross-check the kit metadata without importing any generator or EDA library."""
from pathlib import Path
from xml.etree import ElementTree as ET
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / name).read_text())


def file(name):
    path = ROOT / name
    assert path.resolve().is_relative_to(ROOT) and path.is_file() and not path.is_symlink(), name
    return path


def require_ports(xml, expected):
    actual = {}
    for port in xml.findall('./{*}model/{*}ports/{*}port'):
        name = port.findtext('{*}name')
        assert name not in actual
        vector = port.find('.//{*}vector')
        width = 1
        if vector is not None:
            assert vector.findtext('{*}right') == '0'
            width += int(vector.findtext('{*}left'))
        actual[name] = port.findtext('{*}wire/{*}direction'), width
    assert actual == expected, actual.keys() ^ expected.keys()
    maps = [(e.findtext('{*}logicalPort/{*}name'), e.findtext('{*}physicalPort/{*}name'))
            for e in xml.findall('.//{*}portMap')]
    apb = 'pclk presetn psel penable pwrite paddr pstrb pprot pwdata prdata pready pslverr'.split()
    assert sorted(maps) == sorted(('PRESETn' if n == 'presetn' else n.upper(), n) for n in apb)
    serial = xml.find('.//{*}serialDomain')
    assert [serial.get(k) for k in ('clock', 'reset', 'irqClock')] == ['sclk', 'sresetn', 'pclk']


def hierarchy(ports, banks, config):
    modules = read('build/uart.json')['modules']
    mapped = modules['uart_platform']['ports']
    assert {k: (v['direction'].removesuffix('put'), len(v['bits'])) for k, v in mapped.items()} == ports

    def count(module):
        if module == 'uart_sram512x32':
            return 1
        if module not in modules:
            assert module.startswith('$_'), module
            return 0
        return sum(count(c['type']) for c in modules[module]['cells'].values())
    assert count('uart_platform') == banks
    for key, engines in [('rs485',['uart_turnaround']), ('sir',['uart_sir_rx','uart_ir_input']),
                         ('nine',['uart_address_match']), ('lin',['uart_lin_sync','uart_lin_frame'])]:
        for engine in engines:
            assert any(engine in name for name in modules) == config[key], engine


def view(check_synth):
    p = read('profile.json')
    c, bus = p['config'], p['bus']
    depth = c['depth']
    assert type(depth) is int and depth in (128, 1024, 2048)
    banks = depth // 256
    assert p['banks'] == banks and p['mbist'] in ('none', 'march_c_minus')
    mbist = p['mbist'] != 'none'
    assert not mbist or banks
    assert p['top'] == p['wrapper'] == 'uart_platform' and p['inner'] == 'uart_selected'
    assert p['version'] == '1.0' and c['clock'] == 'dual' and c['apb_width'] == 32
    assert c['storage'] == ('sync' if banks else 'registers') and p['defines'] == []
    assert bus['apb4'] is True
    timeout, protect = bus['timeout'], bus['protection']
    assert type(timeout) is int and 0 <= timeout <= 65535
    assert type(protect) is int and protect in (0, 1, 2)
    keys = ('rs485','nine','sir','lin')
    assert all(type(c[k]) is bool for k in keys)
    assert (p['options']['direction']=='independent') == c['rs485']
    flags = sum(c[k] << i for i,k in enumerate(keys))
    cap = c['rs485'] + 2*c['sir'] + 4*c['nine'] + 8 * bool(timeout) + 16 * protect
    assert p['constraints'] == 'platform.sdc' and p['power'] == 'constraints/uart.upf'
    file(p['constraints'])
    file(p['power'])
    if p['databook']:
        pdf, html, md, chinese_pdf, chinese_html, chinese_md = map(file, p['databook'])
        file('FONT-LICENSE.txt')
        for item in (pdf, chinese_pdf):
            assert item.read_bytes().startswith(b'%PDF-')
        pictures={'architecture','read','fault','serial','dma','wake'}
        pictures.update(picture for k,picture in [('rs485','direction'),('nine','address'),('sir','infrared')] if c[k])
        timing=read('out/databook/timing.json')
        assert timing['profile']==p['name'] and timing['version']==p['version']
        assert set(timing['signals'])==pictures-{'architecture'}
        for picture in pictures:
            assert ET.parse(file('out/databook/'+picture+'.svg')).getroot().tag.endswith('svg')
        active=[r for r in read('spec/registers.json') if r[3]!='disabled']
        for item in (html, md, chinese_html, chinese_md):
            text = item.read_text()
            assert '\ufffd' not in text and 'timing.json' in text
            assert set(re.findall(r'([a-z_]+)\.svg',text))==pictures|{'ecos_logo_color'}
            assert text.count('<details>')==text.count('</details>')>=5
            if item.suffix=='.md':
                assert r'</summary>\n' not in text
                assert text.count('\n## ') in (5,6)
            assert ('寄存器总览' if item in (chinese_md,chinese_html) else 'Register overview') in text
            assert all('reg-'+row[0] in text for row in active)
            if item.suffix=='.html':
                reset_rows=re.findall(r'<tr class="reset"><th [^>]+>[^<]+</th>(.*?)</tr>',text)
                assert len(reset_rows)==len(active)
                for row,(_,_,_,_,value,_,_) in zip(reset_rows,active):
                    bits=''.join(re.findall(r'<td>([01-])</td>',row))
                    assert bits==('-'*8 if value=='—' else f'{int(value,16):08b}')
                assert text.count('<p class="caption">')==2
                assert '<a href="#reg-SFCR">SFCR</a>' in text
            assert not re.search(r'^(?:## |<h2>)0x',text,re.M)
            for token in (p['name'], p['version'], p['top'], 'platform.sdc', 'constraints/uart.upf', f'0x{cap:02X}'):
                assert token in text, token
            assert ('mbist_failed' in text) == mbist
            for reg, word, *_ in read('spec/registers.json'):
                assert f'{reg}   /   0x{word*4:02X}   /' in text
    header = file('sw/include/uart_config.h').read_text()
    cfg = dict(APB4=1, DUAL=1, DEPTH=depth, APB_WIDTH=32, PROTECTION=protect, TIMEOUT=timeout,
               BANKS=banks, MBIST=int(mbist), MBIST_COMMANDS=5120*int(mbist))
    cfg.update({k.upper():int(c[k]) for k in keys}, DIRECTION=int(c['rs485']))
    for key, value in cfg.items():
        assert re.findall(r'^#define UART_CFG_' + key + r' (\d+)u$', header, re.M) == [str(value)], key
    assert f'EXTENSIONS={flags};' in file('sim/options.svh').read_text()
    for name in ('uart_safe','uart_flow_checked'):
        file('sw/include/'+name+'.h')
        file('sw/src/'+name+'.c')
    assert f'LIMIT={timeout},PROT={protect},CAP={cap},' in file('sim/options.svh').read_text()
    sources = file('files.f').read_text().splitlines()
    assert sources[0] == '+incdir+rtl' and sources[-1] == 'rtl/uart_platform.sv'
    assert len(set(sources)) == len(sources)
    assert ('rtl/leaf.sv' in sources) == bool(banks) and ('rtl/uart_mbist.sv' in sources) == mbist
    assert file('sim.f').read_text() == file('files.f').read_text().replace('rtl/leaf.sv','sim/model.sv')
    assert file('synth.ys').read_text().splitlines()[0].split()[3:] == sources[1:]
    for n in file('sim.f').read_text().splitlines()[1:]:
        file(n)
    stem = 'uart_platform_' + p['name']
    base = 'out/ipxact/'
    xml = ET.parse(file(base + stem + '.xml'))
    assert xml.findtext('{*}name') == stem and xml.findtext('{*}version') == p['version']
    assert xml.findtext('.//{*}moduleName') == p['top']
    for name in ('apb4', 'apb4_rtl'):
        assert ET.parse(file(base + name + '.xml')).findtext('{*}name') == name
    flist = [e.findtext('{*}name') for e in xml.findall('.//{*}file')]
    assert flist == ['../../rtl/uart_defines.v'] + ['../../'+n for n in sources[1:]]
    for n in flist:
        file(base + n)
    inputs = ('pclk presetn sclk sresetn psel penable pwrite paddr pstrb pprot pwdata uart_rx '
              'cts_n dsr_n ri_n dcd_n dma_tx_ack_n dma_rx_ack_n sleep_req wake_req test_en')
    outputs = ('prdata pready pslverr uart_tx irq baud_tick tx_idle rx_idle rts_n dtr_n out1_n out2_n '
               'dma_tx_req_n dma_rx_req_n dma_tx_single_n dma_rx_single_n sleep_ack wake_pending rs485_de rs485_re_n')
    if mbist:
        inputs += ' mbist_mode mbist_start'
        outputs += ' mbist_failed mbist_active mbist_done mbist_busy mbist_step mbist_row'
    widths = dict(paddr=8, pwdata=32, prdata=32, pstrb=4, pprot=3, mbist_failed=banks, mbist_step=3, mbist_row=9)
    ports = {n: (direction, widths.get(n, 1)) for direction, names in [('in',inputs),('out',outputs)]
             for n in names.split()}
    require_ports(xml, ports)
    regs = read('spec/registers.json')
    offsets = {}
    for primary in xml.findall('.//{*}register'):
        for alias in [primary, *primary.findall('.//{*}alternateRegister')]:
            name = alias.findtext('{*}name')
            assert name not in offsets
            offsets[name] = int(primary.findtext('{*}addressOffset'))
        if primary.findtext('{*}name') == 'PCAP':
            fields = primary.findall('{*}field')
            assert sum(int(f.findtext('.//{*}value')) << int(f.findtext('{*}bitOffset')) for f in fields) == cap
    assert offsets == {r[0]:4*r[1] for r in regs} and len(offsets) == len(regs)
    assert offsets['PCAP'] == 248 and next(r[4] for r in regs if r[0]=='PCAP') == f'{cap:02X}'
    assert next(r[4] for r in regs if r[0]=='XCAP') == f'{flags:02X}'
    for key, names in [('rs485','XDIR'),('sir','IRCTRL'),('nine','AMASK ACTRL ADDR2')]:
        assert all((n in offsets) == c[key] for n in names.split())
    regdefs = file('sw/include/uart_regs.h').read_text()
    for name, offset in offsets.items():
        assert f'#define UART_{name} 0x{offset:02x}u\n' in regdefs, name
    options = ('independent_rts','dma_modes','auto_address','fast_wake')
    assert all(type(c[k]) is bool for k in options)
    assert not c['auto_address'] or c['nine']
    bitmap = sum(c[k] << i for i,k in enumerate(options))
    expected = {'RTSMARK': (148,c['independent_rts']), 'RTSMARK_H': (152,c['independent_rts']),
                'DMASEL': (156,c['dma_modes']), 'TXADDR': (160,c['auto_address']),
                'OPTSTAT': (252,bool(bitmap))}
    for sym,(offset,enabled) in expected.items():
        assert offsets.get(sym) == (offset if enabled else None), sym
    for k in options:
        assert f'#define UART_CFG_{k.upper()} {int(c[k])}u\n' in header
    assert f'OPTION_MASK={bitmap};' in file('sim/options.svh').read_text()
    if p['databook']:
        assert f'Option mask 0x{bitmap:02X}' in html.read_text()
        assert f'可选功能掩码为 0x{bitmap:02X}' in chinese_html.read_text()
    core = file('rtl/uart_ip.sv').read_text()
    for k,token in zip(options, ('rts_mark','dma_level','prefix_armed','rx_synced')):
        assert (token in core) == c[k]
    assert ('.rx_synced(wake_sync[4])' in file('rtl/uart_selected.sv').read_text()) == c['fast_wake']
    if bitmap:
        opt, = (r for r in xml.findall('.//{*}register') if r.findtext('{*}name')=='OPTSTAT')
        assert sum(int(f.findtext('.//{*}value')) << int(f.findtext('{*}bitOffset'))
                   for f in opt.findall('{*}field')) == bitmap
        assert f'#define UART_OPTSTAT_RESET 0x{bitmap:02x}u\n' in regdefs
        assert next(r[4] for r in regs if r[0]=='OPTSTAT') == f'{bitmap:02X}'
    assert '#define UART_CAP_PEEK_MASK 0x80u' in regdefs
    assert '#define UART_FLAGS_BUSY_MASK 0x80u' in regdefs
    assert f'#define UART_CFG_OPTIONS {bitmap}u' in header
    for reg, key in [('FLAGS','BUSY'),('CAP','PEEK')]+([('OPTSTAT','ARMED')] if c['auto_address'] else []):
        field, = (f for r in xml.findall('.//{*}register') if r.findtext('{*}name')==reg
                  for f in r.findall('{*}field') if f.findtext('{*}name')==key)
        assert field.findtext('{*}bitOffset')=='7'
        if key=='ARMED':
            assert field.findtext('{*}volatile')=='true'
        if key=='BUSY':
            assert field.findtext('{*}access')=='read-only'
    if check_synth:
        hierarchy(ports, banks, c)
    print('CONTRACT_PASS', stem, 'ports',len(ports),'registers',len(regs),'synth',int(check_synth))


if __name__ == '__main__':
    if not __debug__ or sys.argv[1:] not in ([], ['--synth']):
        sys.exit('Run contract.py [--synth] with assertions enabled')
    view(bool(sys.argv[1:]))
