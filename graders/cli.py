"""LY3-CLI: local builds and the lifetime of a private run output."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ly, compiler = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
with tempfile.TemporaryDirectory() as tmp:
    app = Path(tmp).resolve()
    env = dict(TMPDIR=str(Path(tmp).resolve()),
               PATH='/usr/bin:/bin', HOME=str(app), GIT_ALLOW_PROTOCOL='', LYRIC=str(compiler))
    (app / 'src').mkdir()
    source = app / 'src/main.ly'
    source.write_text('func main() { println(41) }\n')
    (app / 'lyric.json').write_text('{"source":"src","dependencies":{}}')

    def invoke(*args, **extra):
        return sp.run(args, cwd=app, env=dict(env, **extra), capture_output=True, timeout=60)

    def expect(result, status, stdout, stderr=b''):
        assert (result.returncode, result.stdout, result.stderr) == (status, stdout, stderr), result

    expect(invoke(ly, 'build'), 0, b'')
    old = app / 'a.out'
    expect(invoke(old), 0, b'41\n')
    saved = old.read_bytes()
    source.write_text('func main() { println(42) }\n')
    expect(invoke(ly, 'run'), 0, b'42\n')
    assert old.read_bytes() == saved

    # The compiler can produce an executable and still fail, or succeed without one.
    fake = app / 'compiler'
    fake.write_text(r'''#!/bin/bash
set -eu
while [[ $1 != -o ]]; do shift; done
printf '%s' "$2" > output-path
if [[ $MODE == empty ]]; then exit 0; fi
cat > "$2" <<'PROGRAM'
#!/bin/bash
set -eu
touch started
exec "$PYTHON" -c 'import fcntl, os
fd = os.open(".", os.O_RDONLY)
fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
print("unlocked")
raise SystemExit(37)'
PROGRAM
chmod +x "$2"
if [[ $MODE == fail ]]; then
    echo 'compiler rejected input' >&2
    exit 23
fi
''')
    fake.chmod(0o700)
    marker = app / 'started'
    receipt = app / 'output-path'
    for mode in ('fail', 'empty', 'success'):
        result = invoke(ly, 'run', LYRIC=str(fake), MODE=mode, PYTHON=sys.executable)
        output = Path(receipt.read_text())
        receipt.unlink()
        assert output.is_absolute() and output != old and not output.parent.exists(), output
        assert old.read_bytes() == saved
        if mode == 'fail':
            assert result.returncode == 23 and not result.stdout, result
            assert b'compiler rejected input' in result.stderr and not marker.exists(), result
        elif mode == 'empty':
            assert result.returncode == 1 and not result.stdout and not marker.exists(), result
            assert bytes(output) in result.stderr, result
        else:
            expect(result, 37, b'unlocked\n')
            assert marker.exists()
    refusal = invoke(ly, 'run', 'https://example.invalid/reader.git', LYRIC=str(fake))
    assert refusal.returncode == 2 and not refusal.stdout and b'usage:' in refusal.stderr, refusal
    assert not receipt.exists()
print('LY3-CLI passed')
