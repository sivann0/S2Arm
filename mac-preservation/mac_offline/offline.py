#!/usr/bin/env python3
# Copyright 2027 S2Arm contributors
# SPDX-License-Identifier: Apache-2.0
"""Local S2Arm Mac image exporter, test runner and save manager. Python >= 3.11."""
import csv, argparse, contextlib, datetime, fcntl, hashlib, json, os, platform, plistlib
import re, shutil, sqlite3, subprocess, sys, tempfile, uuid
from pathlib import Path

ROOT = Path.home() / 'Library/Application Support/S2ArmOffline'
HERE = Path(__file__).resolve().parent
HOST = 'Contents/Helpers/S2ArmGame.app'
BIN = 'Contents/MacOS/s2arm-host'
INFO = 'Contents/Info.plist'

def check(ok, why):
    if not ok:
        raise ValueError(why)

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def valid(s, pattern=r'[0-9A-Fa-f]{16}'):
    check(re.fullmatch(pattern, s), f'Invalid identifier {s!r}')
    return s.upper()

def clean_tree(src):
    check(src.is_dir() and not src.is_symlink(), str(src))
    for parent, dirs, files in os.walk(src, onerror=lambda e: (_ for _ in ()).throw(e)):
        for n in dirs+files:
            p = Path(parent)/n
            check(not p.is_symlink() and (p.is_file() or p.is_dir()), f'Unsupported file {p}')
            if p.is_file():
                yield p

def inventory(src):
    return {str(p.relative_to(src)): sha(p) for p in clean_tree(src) if p.name != '.DS_Store'}

def manifest(image):
    list(clean_tree(image))
    obj = json.loads((image/'manifest.json').read_text())
    check(obj.get('files') and (image/'main').is_file(), 'Incomplete Mac runtime')
    for rel, pair in obj['files'].items():
        p = image/rel
        check(not Path(rel).is_absolute() and '..' not in Path(rel).parts and p.is_file(), rel)
        check(p.stat().st_size == pair[0] and (not pair[1] or sha(p)==pair[1]), f'Invalid {rel}')
    return obj

def run(*args):
    subprocess.run(args, check=True)

def signature(app):
    run('/usr/bin/codesign','--verify','--strict','--deep',app)

def meta(app):
    signature(app)
    d = plistlib.loads((app/INFO).read_bytes())
    gid = valid(d['OfflineID'])
    check(d['OfflineEngine']==sha(app/HOST/BIN), 'Wrong engine')
    return gid,d

def export(folder, dest, custom=None):
    folder, dest = folder.resolve(), dest.absolute()
    check(dest.suffix=='.app' and not dest.exists() and not dest.is_symlink(), 'Choose a new .app')
    check(not dest.resolve().is_relative_to(folder), 'Export outside the game folder')
    game = json.loads((folder/'game.json').read_text())
    gid = valid(game['id'])
    ident = valid(game['hostMac'],r'[0-9a-fA-F]{12}').lower()
    engine = custom.resolve() if custom else folder.parent.parent/'hosts/mac.noindex'/ident/'S2ArmGame.app'
    signature(engine)
    list(clean_tree(engine))
    fp = sha(engine/BIN)
    image = folder/'image/mac'
    obj = manifest(image)
    check(obj.get('gameId','').upper()==gid and obj.get('engine')=='S2Arm', 'Wrong game or engine')
    check(obj.get('target')=='macos-arm64' and obj.get('schema')==1, 'Expected macOS image')
    abi,chain = obj.get('hostAbi',1),obj.get('dmshChain')
    check((engine/'Contents/MacOS/libs2a_vaguard.dylib').is_file(), 'Missing address guard')
    if custom:
        props = plistlib.loads((engine/INFO).read_bytes())
        check(chain and (abi,chain)==(props.get('OfflineABI'),props.get('OfflineChain')), 'Engine ABI or shader chain mismatch')
    else:
        check(fp.startswith(ident), 'Library host digest mismatch')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        app = Path(tmp)/dest.name
        exe = app/'Contents/MacOS/Offline'
        exe.parent.mkdir(parents=True)
        shutil.copytree(engine, app/HOST)
        shutil.copytree(image,app/'Contents/Resources/image')
        manifest(app/'Contents/Resources/image')
        info = dict(CFBundleName=game.get('name') or obj.get('gameName') or folder.name, CFBundleExecutable='Offline',
                    CFBundleIdentifier='local.s2arm.offline.g'+gid.lower(), CFBundlePackageType='APPL',
                    LSMinimumSystemVersion='15.0', CFBundleVersion='1', OfflineID=gid, OfflineEngine=fp,
                    OfflineABI=abi, OfflineChain=chain or '', OfflineVersion=str(game.get('version') or obj.get('version') or 'unknown'),
                    NSBluetoothAlwaysUsageDescription='连接游戏手柄', NSMicrophoneUsageDescription='用于需要声音输入的游戏')
        (app/INFO).write_bytes(plistlib.dumps(info))
        run('/usr/bin/xcrun','clang','-fobjc-arc','-framework','Foundation',HERE/'Offline.m','-o',exe)
        run('/usr/bin/codesign','--sign','-',app)
        meta(app)
        app.rename(dest)
    print(dest, fp[:12])

@contextlib.contextmanager
def exclusive(gid):
    root = ROOT/gid
    root.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (root/'active.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield root

def backup(root,d):
    data=root/'data'
    check(data.is_dir(), 'No standalone data')
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    base=root/'backups'
    base.mkdir(exist_ok=True)
    before=inventory(data)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        stage=Path(tmp)/'stage'
        shutil.copytree(data,stage/'data')
        check(inventory(stage/'data') == before == inventory(data),'Data changed during backup')
        record=dict(id=root.name,engine=d['OfflineEngine'],version=d['OfflineVersion'],files=before)
        (stage/'backup.json').write_text(json.dumps(record,indent=2))
        stage.rename(base/stamp)
    print(base/stamp)

def restore(root,d,stamp):
    src=root/'backups'/valid(stamp,r'\d{8}-\d{6}-\d{6}')
    rec=json.loads((src/'backup.json').read_text())
    check(rec['id']==root.name and inventory(src/'data')==rec['files'], 'Backup verification failed')
    live=root/'data'
    if live.exists():
        backup(root,d)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage=Path(tmp)/'new'
        shutil.copytree(src/'data',stage)
        check(inventory(stage)==rec['files'], 'Restore verification failed')
        old=root/('previous-'+uuid.uuid4().hex)
        if live.exists():
            live.rename(old)
        try:
            stage.rename(live)
        except BaseException:
            if old.exists(): old.rename(live)
            raise
        if old.exists(): shutil.rmtree(old)
    print('Restored',stamp,'from',rec['engine'][:12], 'to',d['OfflineEngine'][:12])

def select(root,app=None):
    p=root/'pins.json'
    hist=json.loads(p.read_text()) if p.exists() else []
    if app:
        hist.append(dict(path=str(app),digest=sha(app/INFO)))
    else:
        check(len(hist)>1,'No previous pinned app')
        hist.pop()
    chosen=Path(hist[-1]['path'])
    check(meta(chosen)[0]==root.name and sha(chosen/INFO)==hist[-1]['digest'],'Pinned build changed')
    tmp=p.with_suffix('.new')
    tmp.write_text(json.dumps(hist,indent=2))
    tmp.replace(p)
    print(chosen)

def record(gid,d,status,issue='',fps=None,artifacts=''):
    check(fps is None or 0<=fps<=1000,'Invalid FPS')
    chip=subprocess.check_output(['/usr/sbin/sysctl','-n','machdep.cpu.brand_string'],text=True).strip()
    with db() as conn:
        conn.execute('INSERT INTO results VALUES (datetime("now"),?,?,?,?,?,?,?,?,?,?)',
                    (gid,d['CFBundleName'],d['OfflineVersion'],d['OfflineEngine'],chip,platform.mac_ver()[0],
                     status,fps,issue,str(artifacts)))

def db():
    ROOT.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(ROOT/'compatibility.sqlite3')
    c.execute('CREATE TABLE IF NOT EXISTS results(utc,title_id,name,version,engine,chip,macos,status,fps REAL,issues,artifacts)')
    return c

def probe(app,gid,d):
    key=str(uuid.uuid4()).upper()
    dest=ROOT/gid/'runs'/key
    code=subprocess.run([app/'Contents/MacOS/Offline','--probe',key]).returncode
    log=dest/'host.log'
    text=log.read_text(errors='replace') if log.exists() else ''
    shots=[p.name for p in sorted(dest.glob('frame-*.png')) if p.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')]
    rates=[float(x) for x in re.findall(r'(?i)\bfps\s*[=:]\s*(\d+(?:\.\d+)?)',text)]
    fps=round(sum(rates)/len(rates),2) if rates and max(rates)<=1000 else None
    timing=dest/'frames.tsv'
    samples=[]
    if timing.exists():
        with timing.open(errors='replace') as f:
            for row in csv.DictReader(f,delimiter='\t'):
                us=row.get('wall_us') or ''
                if us.isdigit() and int(us)>0: samples.append(int(us))
    if samples:
        measured=round(1_000_000*len(samples)/sum(samples),2)
        fps=measured if measured<=1000 else None
    status='exit-error' if code not in (0,124) else 'no-frame' if not (shots or samples) else 'frame-observed'
    result=dict(id=gid,version=d['OfflineVersion'],engine=d['OfflineEngine'],exit=code,status=status,
                frames=shots,meanFPS=fps,timingSamples=len(samples),log=str(log))
    if dest.exists(): (dest/'report.json').write_text(json.dumps(result,indent=2))
    record(gid,d,status,f'exit={code}',fps,dest)
    print(json.dumps(result,ensure_ascii=False))
    if status!='frame-observed': raise SystemExit(1)

def main():
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    subs=cli.add_subparsers(dest='cmd',required=True)
    exp=subs.add_parser('export')
    exp.add_argument('folder',type=Path)
    exp.add_argument('destination',type=Path)
    exp.add_argument('--host',type=Path,help='Local host stamped with matching ABI + shader chain')
    for cmd in ('verify','backup','restore','pin','probe','note'):
        p=subs.add_parser(cmd)
        p.add_argument('app',type=Path)
        if cmd=='restore': p.add_argument('stamp')
        if cmd=='note':
            p.add_argument('status',choices=['playable','issues','broken','untested'])
            p.add_argument('--fps',type=float)
            p.add_argument('--issue',default='')
    for cmd in ('rollback','run'):
        subs.add_parser(cmd).add_argument('id')
    subs.add_parser('report')
    a=cli.parse_args()
    if a.cmd=='export': return export(a.folder,a.destination,a.host)
    if a.cmd=='report':
        with db() as c:
            c.row_factory=sqlite3.Row
            for row in c.execute('SELECT * FROM results ORDER BY rowid DESC'):
                print(json.dumps(dict(row),ensure_ascii=False))
        return
    if a.cmd in ('run','rollback'):
        gid=valid(a.id)
        with exclusive(gid) as root:
            if a.cmd=='rollback': return select(root)
            rec=json.loads((root/'pins.json').read_text())[-1]
            app=Path(rec['path'])
            check(meta(app)[0]==gid and sha(app/INFO)==rec['digest'],'Pinned build changed')
        return run('/usr/bin/open',app)
    app=a.app.resolve()
    gid,d=meta(app)
    if a.cmd=='verify':
        manifest(app/'Contents/Resources/image')
        return print(gid,d['OfflineEngine'])
    if a.cmd=='probe': return probe(app,gid,d)
    if a.cmd=='note': return record(gid,d,a.status,a.issue,a.fps)
    with exclusive(gid) as root:
        if a.cmd=='pin': select(root,app)
        if a.cmd=='backup': backup(root,d)
        if a.cmd=='restore': restore(root,d,a.stamp)

if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as e:
        sys.exit(str(e))

