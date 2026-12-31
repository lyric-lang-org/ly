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
        check(prefix + good, b'OK src 1\nlocal 4:json 4:../a')
    check(b'{"dependencies":{},"source":"app"}', b'OK app 0')
    check(b'{"source":"lib"}', b'OK lib 0')

    check(b'{"source":"src","track":"Testing","dependencies":{"wire":{"library":"net"}}}',
          b'OK src 1\ntrack Testing\nlibrary 4:wire 3:net')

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
    check(b'{"source":"src","dependencies":{"editable":"../reader","pinned": {"tag":"v1","git":"../reader"}}}',
          b'OK src 2\nlocal 8:editable 9:../reader\ngit 6:pinned 9:../reader 2:v1')
    check(b'{"source":"src","dependencies":{"pinned":"git ../reader v1"}}',
          b'OK src 1\nlocal 6:pinned 16:git ../reader v1')
    def request(fields):
        return b'{"source":"src","dependencies":{"reader":' + fields + b'}}'

    check(request(br'{"git":"../my repo","tag":"v\u0031"}'),
          b'OK src 1\ngit 6:reader 10:../my repo 2:v1')
    for incomplete in (b'{}', b'{"git":"r"}', b'{"tag":"v1"}'):
        reject(request(incomplete), b'"reader"', 'expected git and tag')
    for extra in (br'"g\u0069t"', br'"t\u0061g"', b'"script"'):
        reject(request(b'{"git":"r","tag":"v1",' + extra + b':"x"}'),
               extra, 'duplicate or unknown git key')
    for empty in (b'""', br'"a\u0000b"'):
        reject(request(b'{"git":' + empty + b',"tag":"v1"}'),
               b'"git"', 'invalid git repository')
        reject(request(b'{"git":"r","tag":' + empty + b'}'),
               b'"tag"', 'invalid git tag')
    reject(request(b'{"git":"r","tag":false}'), b'false', 'expected "')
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
