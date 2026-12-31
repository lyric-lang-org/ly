"""LY4-BUNDLE: resolve the compiler beside the actual executable after relocation."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ly, compiler = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    original = root / 'original'
    original.mkdir()
    shutil.copy2(ly, original / 'ly')
    shutil.copy2(compiler, original / 'lyric')
    shutil.copytree(compiler.parent / 'stdlib', original / 'stdlib')
    bundle = original.rename(root / 'moved tools')
    links = root / 'bin'
    links.mkdir()
    (links / 'ly').symlink_to('../moved tools/ly')
    app = root / 'app'
    (app / 'src').mkdir(parents=True)
    (app / 'lyric.json').write_text('{"source":"src"}')
    (app / 'src/main.ly').write_text('func main() { println(42) }\n')
    for directory in (app, links):
        decoy = directory / 'lyric'
        decoy.write_text('#!/bin/sh\ntouch wrong-compiler\nexit 29\n')
        decoy.chmod(0o700)
    home = root / 'home'
    home.mkdir()
    env = dict(TMPDIR=str(Path(tmp).resolve()),
               HOME=str(home), PATH=f'{links}:/usr/bin:/bin', GIT_ALLOW_PROTOCOL='')

    def invoke(command, **settings):
        result = subprocess.run(['ly', command], env={**env, **settings}, cwd=app,
                                capture_output=True, timeout=60)
        assert not (app / 'wrong-compiler').exists(), result
        return result

    run = invoke('run')
    assert (run.returncode, run.stdout, run.stderr) == (0, b'42\n', b''), run
    build = invoke('build')
    assert build.returncode == 0 and (app / 'a.out').is_file(), build
    (app / 'a.out').unlink()
    relative = invoke('build', LYRIC='lyric')
    assert relative.returncode == 2 and b'LYRIC' in relative.stderr, relative
    sibling = bundle / 'lyric'
    # An explicit choice must not silently fall back to the working sibling.
    absent = root / 'missing compiler'
    refused = invoke('build', LYRIC=str(absent))
    assert refused.returncode == 1 and bytes(absent) in refused.stderr, refused
    assert not (app / 'a.out').exists()
    sibling.unlink()
    missing = invoke('build')
    assert missing.returncode == 1 and bytes(sibling) in missing.stderr, missing
    assert not (app / 'a.out').exists()
    override = invoke('run', LYRIC=str(compiler))
    assert (override.returncode, override.stdout, override.stderr) == (0, b'42\n', b''), override
    update = invoke('update')
    assert update.returncode == 0, update
print('LY4-BUNDLE passed')
