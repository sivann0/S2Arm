# Copyright 2027 S2Arm contributors
# SPDX-License-Identifier: Apache-2.0
import sys, re, plistlib, tempfile, shutil
from pathlib import Path
import offline as kit
src=kit.HERE.parents[1]
template=Path(sys.argv[1])
kit.signature(template)
build=src/'build'
dest=build/'OfflineHost'
dest.mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(dir=dest) as tmp:
    app=Path(tmp)/'S2ArmGame.app'
    shutil.copytree(template,app)
    for part in ('s2arm-host','libs2a_vaguard.dylib'):
        shutil.copy2(build/part,app/'Contents/MacOS'/part)
    d=plistlib.loads((app/kit.INFO).read_bytes())
    d['OfflineABI']=int(re.search(r'#define S2A_HOST_ABI (\d+)',(src/'runtime/include/s2a_host_abi.h').read_text())[1])
    d['OfflineChain']=re.search(r'#define DMSH_CHAIN "(\w+)"',(src/'graphics/nvn/gfx/nvn/dmsh_chain.h').read_text())[1]
    (app/kit.INFO).write_bytes(plistlib.dumps(d))
    kit.run('/usr/bin/codesign','--force','--sign','-',app)
    kit.signature(app)
    key=kit.sha(app/kit.BIN)[:16]
    if not (dest/key).exists():
        (dest/key).mkdir()
        app.rename(dest/key/app.name)
    link=dest/app.name
    new=Path(tmp)/'new'
    new.symlink_to(Path(key)/app.name)
    new.replace(link)
    print('Local host',link.resolve())
