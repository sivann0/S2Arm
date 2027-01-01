#!/usr/bin/env python3
# Copyright 2027 S2Arm contributors
# SPDX-License-Identifier: Apache-2.0
"""No game required. Builds a temporary native host. Tests only a random unused ID."""
import json, os, plistlib, shutil, subprocess, tempfile, uuid
from pathlib import Path
import offline as kit

def test(tmp,gid):
    import sqlite3
    def fixture_db():
        c=sqlite3.connect(tmp/'test.sqlite')
        c.execute('CREATE TABLE IF NOT EXISTS results(utc,title_id,name,version,engine,chip,macos,status,fps REAL,issues,artifacts)')
        return c
    kit.db=fixture_db
    game=tmp/'games'/'Debug Fixture'
    img=game/'image/mac'
    img.mkdir(parents=True)
    (img/'main').write_text('fixture')
    (img/'manifest.json').write_text(json.dumps(dict(files={'main':[7,kit.sha(img/'main')]},
        engine='S2Arm',target='macos-arm64',schema=1,gameId=gid,hostAbi=1,dmshChain='0be3f28548fd')))
    template=tmp/'Probe.app'
    exe=template/kit.BIN
    exe.parent.mkdir(parents=True)
    (template/kit.INFO).write_bytes(plistlib.dumps(dict(CFBundleExecutable='s2arm-host',
        CFBundlePackageType='APPL',CFBundleIdentifier='local.fixture.host',OfflineABI=1,OfflineChain='test')))
    (tmp/'probe.c').write_text(r'''
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <errno.h>
#include <string.h>
#include <arpa/inet.h>
int main(int argc,char **argv) {
    if(argc!=2 || strcmp(argv[1],getenv("S2A_GAME_DATA")) || getenv("S2A_SAVE_DIR")) return 3;
    int s=socket(AF_INET,SOCK_STREAM,0);
    struct sockaddr_in a={.sin_family=AF_INET,.sin_port=htons(9),.sin_addr.s_addr=htonl(INADDR_LOOPBACK)};
    if((s>=0 && connect(s,(void*)&a,sizeof(a))==0) || (errno!=EPERM && errno!=EACCES)) return 4;
    if(chdir(argv[1]) || access("main",R_OK) || chdir(getenv("S2A_SAVE_FOLDER"))) return 5;
    FILE *f=fopen("sample","w"); if(!f) return 6; fputs("saved",f); fclose(f);
    if(getenv("DM_NVN_SHOT")){
        char buf[4096]; snprintf(buf,sizeof(buf),strchr(getenv("DM_NVN_SHOT"),':')+1,1);
        f=fopen(buf,"wb"); if(!f) return 7;
        FILE *src=fopen("sample","r"); fclose(src);
        unsigned char png[]={137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82,0,0,0,1,0,0,0,1,8,4,0,0,0,181,28,12,2,0,0,0,11,73,68,65,84,120,218,99,100,248,15,0,1,5,1,1,39,24,227,102,0,0,0,0,73,69,78,68,174,66,96,130};
        fwrite(png,1,sizeof(png),f); fclose(f);
    }
    puts("fixture fps=24"); return 0;
}''')
    kit.run('xcrun','clang',tmp/'probe.c','-o',exe)
    kit.run('xcrun','clang','-dynamiclib',tmp/'probe.c','-o',exe.parent/'libs2a_vaguard.dylib')
    kit.run('codesign','-s','-',template)
    tag=kit.sha(exe)[:12]
    (game/'game.json').write_text(json.dumps(dict(id=gid,hostMac=tag,name='Probe',version='fixture')))
    template.rename(tmp/'staged.app')
    engine=tmp/'hosts/mac.noindex'/tag/'S2ArmGame.app'
    engine.parent.mkdir(parents=True)
    (tmp/'staged.app').rename(engine)
    try: kit.export(game,tmp/'Invalid.app',engine)
    except ValueError as e: assert 'mismatch' in str(e)
    else: raise AssertionError('accepted wrong chain')
    kit.export(game,tmp/'First.app')
    (tmp/'games').rename(tmp/'hidden')
    (tmp/'hosts').rename(tmp/'hiddenHosts')
    app=tmp/'Moved 测试.app'
    (tmp/'First.app').rename(app)
    root=Path.home()/'Library/Application Support/S2ArmOffline'/gid
    kit.run(app/'Contents/MacOS/Offline')
    assert (root/'data/SaveData/sample').read_text()=='saved'
    _,d=kit.meta(app)
    kit.probe(app,gid,d)
    assert kit.db().execute("SELECT fps FROM results").fetchone()[0]==24
    assert len(list((root/'runs').glob('*/frame-1.png')))==1
    kit.select(root,app)
    second=tmp/'Second.app'
    shutil.copytree(app,second)
    kit.select(root,second)
    kit.select(root)
    assert json.loads((root/'pins.json').read_text())[-1]['path']==str(app)
    kit.backup(root,d)
    stamp=next((root/'backups').iterdir())
    save=root/'data/SaveData/sample'
    save.write_text('new')
    kit.restore(root,d,stamp.name)
    assert save.read_text()=='saved' and len(list((root/'backups').iterdir()))==2
    (stamp/'data/SaveData/sample').write_text('bad')
    try: kit.restore(root,d,stamp.name)
    except ValueError: pass
    else: raise AssertionError('accepted corrupt backup')
    assert save.read_text()=='saved'
    print('PASS native export, moved app, offline socket denial, probe, isolated saves, SQLite, pin/rollback, verified restore, corrupt data rejection')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as t:
        gid=uuid.uuid4().hex[:16].upper()
        root=kit.ROOT/gid
        root.mkdir(parents=True,exist_ok=False)
        try: test(Path(t),gid)
        finally: shutil.rmtree(root)

