"""Run with python3 -B graders/run.py COMPILER JSON_ROOT UTF8_ROOT [SRC]."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
if len(sys.argv) not in (4, 5):
    raise SystemExit(__doc__)
compiler, library, codec = [Path(arg).resolve(strict=True) for arg in sys.argv[1:4]]
source = Path(sys.argv[4]).resolve(strict=True) if len(sys.argv) == 5 else root / 'src'
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    for module in ('common', 'manifest', 'paths'):
        shutil.copytree(source / module, work / module)
    shutil.copyfile(root / 'graders/manifest.ly', work / 'main.ly')
    # Both clients load all Common contracts, including the native path adapter.
    options = ['--bind', '.', 'json', library, '--bind', library, 'utf8', codec,
               '--c-source', 'paths/path.c']
    client = work / 'reader'
    subprocess.run([compiler, 'main.ly', *options, '-o', client],
                   cwd=work, check=True, timeout=120)
    def check(data, expected):
        (work / 'input.json').write_bytes(data)
        result = subprocess.run([client], cwd=work, capture_output=True, timeout=10)
        # The same input through the library's disk and memory interfaces.
        if result.returncode or result.stderr or result.stdout != (expected + b'\n') * 2:
            raise SystemExit(f'{data[-100:]!r}: expected twice {expected!r}; got {result}')

    good = b'{"source":"src","dependencies":{"json":"../a"}}\n'
    for prefix in (b'', b' ' * 4093):
        check(prefix + good, b'OK src 1\njson ../a')
    check(b'{"dependencies":{},"source":"app"}', b'OK app 0')
    check(b'{"source":"lib"}', b'OK lib 0')

    def reject(data, position, reason):
        offset = data.index(position) if isinstance(position, bytes) else position
        check(data, f'ERR {offset} {reason}'.encode())

    reject(b'{}', 2, 'missing source')
    for path in (b'""', br'"a\u0000b"'):
        data = b'{"source":' + path + b'}'
        reject(data, b'}', 'invalid source path')
    reject(b'{"source":"a","postinstall":"no"}', b'"postinstall"', 'duplicate or unknown key')
    reject(b'{"source":"a"}junk', b'junk', 'unexpected trailing input')
    for key, value in ((b'"dependencies"', b'{}'), (b'"source"', b'"a"')):
        data = b'{' + key + b':' + value + b',' + key + b':' + value + b'}'
        reject(data, data.rindex(key), 'duplicate or unknown key')
    reject(br'{"source":"a","dependencies":{"json":"a\u0000b"}}', b'"json"', 'invalid dependency')
    reject(br'{"source":"src","dependencies":{"json":"../a","j\u0073on":"../b"}}' + b'\n',
           br'"j\u0073on"', 'duplicate dependency')
    reject(b'{"source":', len(b'{"source":'), 'expected "')
    print('PASS manifest')

    # A cwd-relative lookup would find the decoy lib, not work/lib.
    shutil.copyfile(root / 'graders/paths.ly', work / 'paths.ly')
    (work / 'elsewhere').mkdir()
    (work / 'lib').mkdir()
    (work / 'work/lib').mkdir(parents=True)
    app = work / 'work/app'
    app.mkdir()
    (app / 'lyric.json').write_bytes(b'{"source":".","dependencies":{"lib":"../lib"}}')
    probe = work / 'directories'
    subprocess.run([compiler, 'paths.ly', *options, '-o', probe], cwd=work, check=True, timeout=120)
    result = subprocess.run([probe], cwd=work / 'elsewhere', capture_output=True, timeout=10)
    expected = bytes((work / 'work/lib').resolve()) + b'\n'
    if (result.returncode, result.stdout, result.stderr) != (0, expected, b''):
        raise SystemExit(repr(result))
    print('PASS declaring directory')
