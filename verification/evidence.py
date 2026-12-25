"""Identify the sources and tools used by the release sweep without recording host paths."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import configure
from synchronizers import require

IP = configure.IP
ROOT = IP


def identity():
    import reportlab
    from tools.databook import font_path
    tools = {}
    names = ('iverilog','vvp','verilator','yosys','cc','cxx','tclsh','make','sha256sum')
    for name in names:
        exe = os.getenv(name.upper(), 'g++' if name=='cxx' else name)
        path = Path(shutil.which(exe) or exe)
        tools[name] = {'sha256':configure.digest(path)}
        if name in ('iverilog','vvp','verilator','yosys','cc','cxx','make'):
            flag = '-V' if name in ('iverilog','vvp','verilator','yosys') else '--version'
            line = subprocess.check_output([exe,flag], stderr=subprocess.STDOUT,text=True).splitlines()[0]
            tools[name]['version'] = line.replace(exe,path.name)
    tools['python'] = dict(version=sys.version.split()[0],sha256=configure.digest(Path(sys.executable)))
    tools['reportlab'] = reportlab.Version
    tools['font'] = configure.digest(font_path())
    tools['ipxact_schema'] = None
    if os.getenv('IPXACT_XSD'):
        xsd = Path(os.environ['IPXACT_XSD'])
        tools['ipxact_schema'] = {f.name:configure.digest(f) for f in sorted(xsd.parent.glob('*.xsd'))}
        tools['xmllint'] = configure.digest(Path(shutil.which('xmllint')))
    files = configure.inputs()
    for f in [ROOT/'Makefile', ROOT/'requirements.txt',*IP.joinpath('verification').glob('*'),
              *IP.joinpath('examples').glob('*')]:
        if f.is_file():
            files[str(f.relative_to(ROOT))] = configure.digest(f)
    return dict(inputs=sha256(json.dumps(files,sort_keys=True).encode()).hexdigest(), tools=tools)


def reception(log, fast):
    counts = {k:dict(points=0,within_2_percent=0,mismatches=0,unflagged=0) for k in ('rate','wake')}
    for line in log.splitlines():
        if not line.startswith(('rate,','wake,')):
            continue
        test,lcr,_,_,ppm,*mode,data = line.split(',')
        mask = (1 << (5 + (int(lcr)&3))) - 1
        expected = ''.join(f'{x & mask:02x}00' for x in (0x55,0,255,170,129,126))
        group = counts[test]
        group['points'] += 1
        if abs(int(ppm)) <= 20000:
            require(data == expected, line)
            group['within_2_percent'] += 1
        if data != expected:
            if test=='wake':
                require(mode[0]=='1' and 32500 <= int(ppm) <= 40000, line)
            group['mismatches'] += 1
            if len(data)==24 and all(data[i:i+2]=='00' for i in range(2,24,4)):
                group['unflagged'] += 1
    require(counts['wake']['mismatches']==(0 if fast else 154), counts)
    require(counts['rate']['within_2_percent']==3200 and counts['wake']['within_2_percent']==3840, counts)
    return counts
