"""Create a deterministic archive of tracked files and the verified kit inventories."""
from hashlib import sha256
from pathlib import Path
import json
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import configure
import evidence
from site_docs import publish
from synchronizers import require


def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT,text=True).strip()


def checksum(data):
    return sha256(data).hexdigest()


def inventory(files):
    return ''.join(f'{checksum(data)}  {name}\n' for name,data in sorted(files.items())).encode()


def collect():
    prefix = git('rev-parse','--show-prefix')
    require(not git('status','--porcelain','--untracked-files=all','--','.'),'A clean source tree is required')
    commit = git('rev-parse','HEAD')
    files = {}
    for entry in git('ls-tree','-rz','--full-tree',commit+':'+prefix.rstrip('/') if prefix else commit).split('\0'):
        if not entry:
            continue
        meta, name = entry.split('\t',1)
        path = ROOT/name
        require(meta.startswith('100644 blob ') and not path.is_symlink(), name)
        require(not {'build','out','.git','.local','.baseline_snapshot'} & set(path.parts[len(ROOT.parts):]), name)
        files[name] = path.read_bytes()
    matrix = configure.WORK/'matrix.json'
    require(matrix.exists(),'Run make verify before packaging')
    report = configure.read(matrix)
    require(report['source']==evidence.identity(),'Input change. Run make verify again')
    profiles = report['profiles']
    reference = configure.read(configure.IP/'verification/reference.json')
    require(profiles.keys()==reference.keys()==configure.PROFILES.keys() and report['invalid']==44,'Partial sweep')
    for name, result in profiles.items():
        directory = configure.OUT/name
        work = configure.WORK/'verification'/name
        require(configure.read(work/'result.json')==result,name)
        require(all(result[k]==value for k,value in reference[name].items()),name)
        for kind,expected in result['pins']['logs'].items():
            require(configure.digest(work/f'pins-{kind}.log')==expected,name)
        require(configure.digest(directory/'build/uart.json')==result['pins']['mapped'],name)
        for kind,expected in result['pins']['edges'].items():
            require(configure.digest(work/f'edges-{kind}.log')==expected,name)
        for probe in ('traffic','bus'):
            require(configure.digest(work/(probe+'.log'))==result[probe],name)
        require(configure.read(directory/'profile.json')['inputs']==configure.inputs(),name)
        sums = (directory/'SHA256SUMS').read_bytes()
        require(checksum(sums)==result['kit'], f'{name} changed. Run make verify again')
        target = f'out/{name}/'
        files[target+'SHA256SUMS'] = sums
        for row in sums.decode().splitlines():
            expected, relative = row.split('  ',1)
            path = directory/relative
            require(path.resolve().is_relative_to(directory.resolve()) and not path.is_symlink(),path)
            require('..' not in Path(relative).parts and not Path(relative).is_absolute(),relative)
            data = path.read_bytes()
            require(checksum(data)==expected,path)
            files[target+relative] = data
    publish(check=True)
    version = configure.read(configure.IP/'spec/platform.json')['version']
    manifest = dict(project='OpenIP UART',version=version,commit=commit,verification=report,
                    scope='Standalone digital IP. See RELEASE_NOTES.md for measured limits.')
    files['manifest.json'] = (json.dumps(manifest,sort_keys=True,indent=2)+'\n').encode()
    files['SHA256SUMS'] = inventory(files)
    require(git('rev-parse','HEAD')==commit and not git('status','--porcelain','--','.'),'Source changed')
    return 'openip-uart-'+version, files


def main():
    name, files = collect()
    out = ROOT/'out'
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as staging:
        path = Path(staging)/(name+'.zip')
        with ZipFile(path,'w') as archive:
            for member,data in sorted(files.items()):
                entry = ZipInfo(name+'/'+member, (2000,1,1,0,0,0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                archive.writestr(entry,data,compress_type=ZIP_DEFLATED,compresslevel=9)
        with ZipFile(path) as archive:
            require(len(archive.namelist())==len(files) and archive.testzip() is None,'ZIP error')
            for member,data in files.items():
                require(archive.read(name+'/'+member)==data,member)
        sums = inventory({path.name:path.read_bytes()})
        path.replace(out/path.name)
        (out/'SHA256SUMS').write_bytes(sums)
        print('PACKAGE_OK',len(files),sums.decode().strip())


if __name__=='__main__':
    main()
