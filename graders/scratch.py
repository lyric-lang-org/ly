"""LY-SCRATCH: python3 -B graders/scratch.py LY"""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ly = Path(sys.argv[1]).resolve(strict=True)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    base = root / ('scratch space ' + 'a'*120) / ('b'*130)
    base.mkdir(parents=True)
    keep = base / 'keep'
    keep.write_bytes(b'caller')
    app = root / 'app'
    repo = root / 'repo'
    for project in (app, repo):
        (project / 'src').mkdir(parents=True)
        (project / 'lyric.json').write_text('{"source":"src"}')
    compiler = root / 'compiler'
    compiler.write_text('''#!/bin/sh
set -eu
while [ "$#" -gt 0 ]; do
    case "$1" in
        --bind) test -f "$4/value"; printf 'source=%s\\n' "$4"; shift 4;;
        -o) printf 'program=%s\\n' "$2"; printf '#!/bin/sh\\necho executed\\n' > "$2"; chmod +x "$2"; shift 2;;
        *) shift;;
    esac
done
''')
    compiler.chmod(0o700)
    env = dict(HOME=str(root), PATH='/usr/bin:/bin', TMPDIR=str(base)+'/',
               LYRIC=str(compiler), GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='file')

    def run(dependency):
        result = sp.run([ly,'run'], cwd=app, env=env, capture_output=True, text=True, timeout=30)
        assert result.returncode == 0 and not result.stderr, result
        lines = result.stdout.splitlines()
        assert lines.pop() == 'executed', result
        paths = dict(line.split('=',1) for line in lines)
        scratch = Path(paths['program']).parent
        assert scratch.parent == base and scratch.name.startswith('ly-build.'), result
        if dependency:
            source = Path(paths['source'])
            assert source.parent.parent == scratch and source.parent.name.startswith('source.'), result
        assert list(base.iterdir()) == [keep] and keep.read_bytes() == b'caller'

    run(False)
    (repo / 'src/value').write_text('fixture')
    for args in [('init','-q'), ('add','.'), ('-c','user.name=Test','-c','user.email=test@example.invalid','commit','-qm','fixture'), ('tag','probe')]:
        sp.run(['git',*args], cwd=repo, env=env, check=True)
    (app / 'lyric.json').write_text(json.dumps({'source':'src','dependencies':{'lib':{'git':'../repo','tag':'probe'}}}))
    run(True)
    repo.rename(root / 'away')
    # Compare resolved helper paths and the snapshot root in the same namespace.
    alias = root / 'alias'
    alias.symlink_to(base, target_is_directory=True)
    env['TMPDIR'] = str(alias)
    env['GIT_ALLOW_PROTOCOL'] = ''
    run(True)
    print('LY-SCRATCH passed')
