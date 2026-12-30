"""Windows benchmark helper. Run commands from this README's directory."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
WORK = ROOT / '.work'
MAYA = 'https://github.com/mw00/project-maya.git'
MAYA_REV = '223fb900e78bd4bca0eb41e987428686c353c1ce'
GGML = 'https://github.com/tc-mb/llama.cpp-omni.git'
GGML_REV = '76819dd4b11132bc73cb0a5c0855571a6ea3999f'
PATCHES = [
    ('01-ernie55-b65.patch', '959db9bd951ac5499bde63244212c461b37a9625'),
    ('02-decode.patch', '666f885e9a2b70b109cb2e9c010439aa635fc831'),
]
PROFILE = ROOT / 'data' / 'expert-profile.bin'
SHARDS = [
    '98ef1f52630c848a2b23977a2e655ffdc54675d690e40d5d48290dc8daf403e4',
    '1af9e9b4a2669dffa572bd4cf526d71953e92555dd2237e9bf931d0be896f892',
]
MODES = ('fast',)


def run(*cmd, cwd=ROOT):
    subprocess.run(cmd, cwd=cwd, check=True)


def verify_sha(file, sha):
    with file.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != sha:
            raise SystemExit(f'SHA-256 mismatch: {file}')
    print('SHA-256 OK:', file.name)


def checkout(directory, url, sha):
    if not directory.exists():
        run('git', 'init', '-q', directory)
        run('git', 'config', 'core.autocrlf', 'false', cwd=directory)
        run('git', 'fetch', '--depth=1', url, sha, cwd=directory)
        run('git', 'checkout', '--detach', sha, cwd=directory)
    if not (directory/'.git').is_dir() or subprocess.check_output(
            ['git','rev-parse','HEAD'], cwd=directory, text=True).strip() != sha:
        raise SystemExit(f'Expected {sha} in {directory}. Use a clean workspace.')


def sources():
    WORK.mkdir(exist_ok=True)
    checkout(WORK/'llama', GGML, GGML_REV)
    mode = 'fast'
    folder = WORK/mode
    checkout(folder, MAYA, MAYA_REV)
    run('git','diff','--exit-code','--quiet',cwd=folder)
    def tree():
        return subprocess.check_output(['git','write-tree'],cwd=folder,text=True).strip()
    stages = PATCHES
    if tree()!=stages[-1][1]:
        for name, expected in stages:
            if tree()==expected:
                continue
            p = ROOT/'patches'/name
            run('git','apply','--check','--index',p,cwd=folder)
            run('git','apply','--index',p,cwd=folder)
            if tree()!=expected:
                raise SystemExit(f'{mode}: unexpected source tree after {name}')
    print(mode,tree())


def build():
    mode = 'fast'
    out = WORK/('build-'+mode)
    run('cmake','-G','Ninja','-S',WORK/mode,'-B',out,
        '-DCMAKE_BUILD_TYPE=Release','-DCMAKE_CXX_COMPILER=icx','-DCMAKE_C_COMPILER=icx',
        '-DMAYA_ENABLE_SYCL=ON','-DMAYA_BUILD_TESTS=OFF','-DMAYA_DS4_SYCL_TARGETS=',
        '-DMAYA_GGML_DIR='+(WORK/'llama').as_posix(),'-DPython3_EXECUTABLE='+sys.executable)
    run('cmake','--build',out,'--target','maya-ds4','-j','6')


def pack(model):
    expected = [model/f'ERNIE-5.5-Flash-Preview-Maya-XS-IQ1_S-{i:05d}-of-00002.gguf' for i in (1,2)]
    if sorted(model.glob('*.gguf'))!=expected:
        raise SystemExit('Expected only the two Maya XS GGUF shards. See README.')
    if (model/'maya-ds4').exists():
        raise SystemExit('Existing maya-ds4 detected. Use serve with the existing compatible pack, or a new folder.')
    for file,sha in zip(expected,SHARDS):
        verify_sha(file,sha)
    run(sys.executable,WORK/'fast/tools/ds4/pack_ernie55.py','--model',model)


def config(mode, model):
    folder = WORK/('build-'+'fast')
    packdir = model/'maya-ds4'
    env = dict(MAYA_DS4_WATCHDOG_S='1800', MAYA_DS4_INPLACE_TRIM_GB='16', MAYA_DS4_RAM_MARGIN_GB='5')
    return dict(backend='intel', reasoning_effort='none', exe=str(folder/'maya-ds4.exe'),
                cwd=str(folder), args=['--pack',str(packdir),'--gpus','0','--max-context','8192',
                '--prefill-chunk','0','--cpu-threads','7','--reserve-mib','896',
                '--dspark','none','--suffix-draft','0','--verbose','--tp','1','--expert-profile',str(PROFILE),
                '--profile-readonly'], tokenizer=str(packdir/'tokenizer'), model_name='ernie-5.5-flash-preview',
                sampling={'temperature':1.0,'top_p':0.95}, env=env, log=str(WORK/(mode+'.log')))


def serve(mode, model):
    verify_sha(PROFILE,'ecd00225d8c4659488515f1f74343c997496d207b02c2c0a2e66aea505e89c50')
    c = config(mode,model)
    for file in [Path(c['exe']),model/'maya-ds4/ds4.txt',Path(c['tokenizer'])/'tokenizer.json']:
        if not file.is_file():
            raise SystemExit(f'Missing {file}')
    path = WORK/(mode+'.json')
    path.write_text(json.dumps(c,indent=2),encoding='utf8')
    (WORK/'sycl-cache').mkdir(exist_ok=True)
    os.environ.setdefault('ONEAPI_DEVICE_SELECTOR','level_zero:0')
    os.environ.update(SYCL_CACHE_PERSISTENT='1', SYCL_CACHE_DIR=str(WORK/'sycl-cache'),
                      MAYA_REQUEST_TIMEOUT_S='1800', PYTHONIOENCODING='utf-8')
    if 'B65_REFERENCE' in os.environ:
        raise SystemExit('Unset B65_REFERENCE before running.')
    print(mode,path,os.environ['ONEAPI_DEVICE_SELECTOR'],flush=True)
    run(sys.executable,'-u','-m','serve.server','--engine','maya','--config',path,
        '--host','127.0.0.1','--port','8098',cwd=WORK/'fast')


def bench(tag):
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',tag):
        raise SystemExit('Use a simple run label')
    out = ROOT/'experiments'
    out.mkdir(exist_ok=True)
    jobs = [('',[]),('-quality',['--quality']),('-repeat',['--only','zh,en,code'])]
    if any((out/(tag+s+'.jsonl')).exists() for s,_ in jobs):
        raise SystemExit('Choose a fresh label to preserve prior measurements.')
    for suffix,args in jobs:
        run(sys.executable,'-u',ROOT/'compare.py',tag+suffix,'--port','8098',*args)


def main():
    os.environ['PYTHONUTF8']='1'
    os.environ['NO_PROXY']='127.0.0.1,localhost'
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('sources','build','pack','serve','bench'):
        sub=subs.add_parser(cmd)
        if cmd=='serve':
            sub.add_argument('mode',choices=MODES)
        if cmd in ('serve','pack'):
            sub.add_argument('--model',type=Path,default=ROOT/'models/Maya-XS')
        if cmd=='bench':
            sub.add_argument('tag')
    args=p.parse_args()
    if args.cmd=='sources': sources()
    elif args.cmd=='build': build()
    elif args.cmd=='pack': pack(args.model.resolve())
    elif args.cmd=='serve': serve(args.mode,args.model.resolve())
    elif args.cmd=='bench': bench(args.tag)


if __name__=='__main__':
    main()
