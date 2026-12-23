"""Build locally without device access. Require an exact versioned BIN unless --candidate."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build'
V = json.loads((ROOT/'versions.json').read_text(encoding='utf8'))
MRS = Path('C:/app/pro/MRS-Studio3/MounRiver_Studio3/resources/app/resources/win32/components/WCH/Toolchain/RISC-V Embedded GCC12.7z')


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(*cmd, cwd=ROOT):
    subprocess.run(list(map(str,cmd)),cwd=cwd,check=True)


def compiler():
    directory = os.environ.get('WCH_GCC_BIN')
    if directory:
        return Path(directory).resolve()
    local = BUILD/'toolchains/gcc12'
    if os.name == 'nt':
        if not (local/'bin/riscv-wch-elf-gcc.exe').exists() and MRS.is_file():
            if sha(MRS) != V['gcc12_archive_sha256']:
                sys.exit('MRS archive differs. Provide WCH_GCC_BIN explicitly.')
            local.mkdir(parents=True,exist_ok=True)
            run('tar','-xf',MRS,'-C',local)
        if (local/'bin/riscv-wch-elf-gcc.exe').exists():
            return local/'bin'
    path=shutil.which('riscv-wch-elf-gcc')
    if path:
        return Path(path).parent
    return Path('/usr/share/MRS3/MRS-linux-x64/resources/app/resources/linux/components/WCH/Toolchain/RISC-V Embedded GCC12/bin')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--candidate',action='store_true',help='Allow a different BIN in a separate build directory')
    ap.add_argument('--hw',choices=('1.0','1.2'),default='1.0')
    args=ap.parse_args()
    baseline = V.copy()
    v12 = baseline.pop('v12')
    if args.hw == '1.2':
        baseline.update(v12)

    tools=compiler()
    os.environ['PATH']=str(tools)+os.pathsep+os.environ['PATH']
    gcc=tools/('riscv-wch-elf-gcc.exe' if os.name=='nt' else 'riscv-wch-elf-gcc')
    if not gcc.is_file():
        sys.exit('Set WCH_GCC_BIN to the WCH GCC 12.2.0 bin folder')
    version=subprocess.check_output([gcc,'-dumpfullversion'],text=True).strip()
    if version != V['compiler']:
        sys.exit('Expected WCH GCC '+V['compiler']+', found '+version)
    out=BUILD/('candidate' if args.candidate else 'verified')
    if args.hw == '1.2':
        out = BUILD/'v1.2'/('candidate' if args.candidate else 'verified')
    run('cmake','-S',ROOT/'firmware','-B',out,'-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DXHUB_HW='+args.hw,
        '-DTOOLCHAIN_DIR='+tools.as_posix(),'-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
        *['-UWCH_'+x for x in ('gcc','ar','size','objcopy','objdump')])
    run('cmake','--build',out,'--parallel','6','--clean-first')
    files=[out/('Xhub.'+ext) for ext in ('bin','hex','elf','map')]
    hashes={p.name:sha(p) for p in files}
    match=hashes['Xhub.bin']==baseline['bin_sha256']
    print('BIN SHA-256',hashes['Xhub.bin'],'baseline match:',match)
    if not match and not args.candidate:
        sys.exit('Firmware BIN mismatch. Reference and release archive not replaced.')
    git=subprocess.run(['git','--no-optional-locks','rev-parse','HEAD'],cwd=ROOT,text=True,capture_output=True) if shutil.which('git') else None
    sources=[p for p in (ROOT/'firmware').rglob('*') if p.is_file()
             and not any(x.startswith(('build','.idea','cmake-build','.cache')) for x in p.relative_to(ROOT/'firmware').parts)]
    sources += [ROOT/'versions.json',Path(__file__).resolve()]
    meta={'baseline':baseline,'matches_baseline':match,'gcc':version,'gcc_binary_sha256':sha(gcc),
          'git_head_before_local_edits':git.stdout.strip() if git and not git.returncode else None,
          'artifacts':hashes,'sources':{p.relative_to(ROOT).as_posix():sha(p) for p in sorted(sources)}}
    if match:
        (out/baseline['image']).write_bytes(files[0].read_bytes())
    manifest=out/'manifest.json'
    manifest.write_text(json.dumps(meta,indent=2)+'\n',encoding='utf8')
    with zipfile.ZipFile(out/'snapshot.zip','w',zipfile.ZIP_DEFLATED) as z:
        for p in files+[manifest]:
            z.write(p,p.name)
        for p in sources:
            z.write(p,'source/'+p.relative_to(ROOT).as_posix())
    print('Snapshot:',out/'snapshot.zip')


if __name__=='__main__':
    main()
