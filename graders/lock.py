"""LY2-LOCK: stale decisions may be updated, malformed ones must survive."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ly = Path(sys.argv[1]).resolve(strict=True)
with tempfile.TemporaryDirectory() as tmp:
    app = Path(tmp)
    (app / 'src').mkdir()
    (app / 'lyric.json').write_text('{"source":"src"}')
    lock = app / 'lyric.lock'
    env = dict(os.environ, HOME=tmp, GIT_ALLOW_PROTOCOL='', LYRIC='/usr/bin/false')

    def invoke(*args):
        return subprocess.run([ly, *args], cwd=app, env=env, capture_output=True, timeout=10)

    row = ['.', 'reader', '.././lib', 'v1', '../lib', 'a' * 40, 'b' * 40]
    lock.write_text(json.dumps([row]))
    result = invoke('update')
    assert result.returncode == 0 and not result.stdout and not result.stderr, result
    assert json.loads(lock.read_bytes()) == []

    def reject(rows, reason, field=None):
        original = json.dumps(rows).encode()
        for command in [('update',), ('build', '-o', 'out')]:
            lock.write_bytes(original)
            result = invoke(*command)
            assert result.returncode == 1 and not result.stdout, (rows, result)
            assert b'lyric.lock at byte ' in result.stderr and reason in result.stderr, (rows, result)
            if field is not None:
                offset = original.index(json.dumps(rows[0][field]).encode())
                assert f'lyric.lock at byte {offset}:'.encode() in result.stderr, result
            assert lock.read_bytes() == original and not (app / 'out').exists()

    reject([row, row], b'duplicate dependency selection')
    reject([row[:-1] + ['z' * 40]], b'invalid selection or commit')
    reject([row[:5] + ['z' * 40, row[6]]], b'invalid selection or commit')
    for index in (0, 4):
        for path in ('/absolute', 'a//b', 'a/', './a', 'a/../b'):
            changed = row.copy()
            changed[index] = path
            reject([changed], b'normalized relative path', index)
    for index in range(7):
        changed = row.copy()
        changed[index] += '\0x'
        reject([changed], b'NUL', index)
    print('LY2-LOCK passed')
