"""LY5-NATIVE: python3 -B graders/native.py /path/to/ly /path/to/lyric"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def project(root, name, dependencies, sources=None):
    directory = root / name
    (directory / 'src').mkdir(parents=True)
    manifest = {'source': 'src', 'dependencies': dependencies}
    if sources is not None:
        manifest['c_sources'] = sources
    (directory / 'lyric.json').write_text(json.dumps(manifest))
    return directory


def check(root, ly, compiler):
    app = project(root, 'app', {'left': '../left', 'right': '../right'}, ['main.c'])
    project(root, 'left', {'common': '../shared'})
    right = project(root, 'right', {'other': '../shared'}, ['right.c'])
    (right / 'right.c').write_text('int sibling(void) { return 1; }\n')
    shared = project(root, 'shared', {}, ['native code/first.c', 'second.c'])
    (shared / 'native code').mkdir()
    # No imports. The declared graph alone must supply the native definitions.
    (app / 'src/main.ly').write_text('extern "C" func answer() -> i32\nffi func main() { println(answer()) }\n')
    (app / 'main.c').write_text('int first(void); int second(void);\nint answer(void) { return first() + second(); }\n')
    (shared / 'native code/first.c').write_text('int first(void) { return 40; }\n')
    (shared / 'second.c').write_text('int second(void) { return 2; }\n')
    wrapper = root / 'record'
    wrapper.write_text('#!/bin/sh\nset -eu\nprintf "%s\\0" "$@" > "$TRACE"\nexec "$REAL" "$@"\n')
    wrapper.chmod(0o700)
    trace = root / 'args'
    env = dict(os.environ, HOME=str(root), LYRIC=str(wrapper), REAL=str(compiler), TRACE=str(trace), GIT_ALLOW_PROTOCOL='')
    result = subprocess.run([ly, 'build'], cwd=app, env=env, capture_output=True, timeout=30)
    if result.returncode:
        raise AssertionError(result.stderr.decode())
    args = trace.read_bytes().decode().split('\0')
    actual = [args[i + 1] for i, arg in enumerate(args) if arg == '--c-source']
    wanted = [str(app / 'main.c'), str(right / 'right.c'),
              str(shared / 'native code/first.c'), str(shared / 'second.c')]
    if actual != wanted:
        raise AssertionError((actual, wanted))
    run = subprocess.run([app / 'a.out'], cwd=app, env=env, capture_output=True, timeout=5)
    if (run.returncode, run.stdout, run.stderr) != (0, b'42\n', b''):
        raise AssertionError(run)


def replay(root, ly, compiler):
    origin = project(root, 'origin', {}, ['answer.c'])
    (origin / 'src/lib.ly').write_text('package lib\n')
    source = origin / 'answer.c'
    released = b'int answer(void) { return 42; }\n'
    source.write_bytes(released)
    env = dict(os.environ, HOME=str(root), GIT_ALLOW_PROTOCOL='file',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    for command in (['init', '-q'], ['add', '.'],
                    ['-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                     'commit', '-qm', 'release'], ['tag', 'v1']):
        subprocess.run(['git', *command], cwd=origin, env=env, check=True, timeout=10)
    source.write_text('int answer(void) { return 99; }\n')
    app = project(root, 'consumer', {'lib': {'git': '../origin', 'tag': 'v1'}})
    (app / 'src/main.ly').write_bytes((root / 'app/src/main.ly').read_bytes())
    wrapper = root / 'capture'
    wrapper.write_text("""#!/bin/sh
set -eu
previous=''
for arg do
    if [ "$previous" = '--c-source' ]; then
        cat "$arg" >> "$CAPTURE"
    fi
    previous=$arg
done
exec "$REAL" "$@"
""")
    wrapper.chmod(0o700)
    # Select a real pin, then fail on a later project before publication.
    project(root, 'broken', {}, ['absent.c'])
    broken = project(root, 'pending', {'lib': {'git': '../origin', 'tag': 'v1'},
                                       'later': '../broken'})
    marker = root / 'early-compiler'
    guard = root / 'guard'
    guard.write_text('#!/bin/sh\n: > "$MARKER"\nexit 1\n')
    guard.chmod(0o700)
    bad = subprocess.run([ly, 'build'], cwd=broken, capture_output=True, timeout=30,
                         env=dict(env, HOME=str(broken), LYRIC=str(guard), MARKER=str(marker)))
    if (bad.returncode != 1 or bad.stdout or b'app -> later' not in bad.stderr
            or b'regular C source' not in bad.stderr or b'absent.c' not in bad.stderr
            or marker.exists() or (broken / 'lyric.lock').exists() or (broken / 'a.out').exists()):
        raise AssertionError(bad)
    lock = app / 'lyric.lock'
    for phase in ('fresh', 'offline'):
        capture = root / phase
        env.update(LYRIC=str(wrapper), REAL=str(compiler), CAPTURE=str(capture))
        if phase == 'offline':
            origin.rename(root / 'hidden')
            env['GIT_ALLOW_PROTOCOL'] = ''
        subprocess.run([ly, 'build'], cwd=app, env=env, check=True, timeout=30)
        if capture.read_bytes() != released:
            raise AssertionError(f'{phase}: expected exactly the released C bytes')
        binary = app / 'a.out'
        run = subprocess.run([binary], cwd=app, env=env, capture_output=True, timeout=5)
        if (run.returncode, run.stdout, run.stderr) != (0, b'42\n', b''):
            raise AssertionError(run)
        binary.unlink()
        if phase == 'fresh':
            pinned = lock.read_bytes()
        elif lock.read_bytes() != pinned:
            raise AssertionError('offline build changed the lock')


def refuse(root, ly):
    app = project(root, 'bad', {'helper': '../helper'})
    helper = project(root, 'helper', {})
    manifest = helper / 'lyric.json'
    marker = root / 'invoked'
    compiler = root / 'unexpected'
    compiler.write_text('#!/bin/sh\ntouch "$MARKER"\nexit 1\n')
    compiler.chmod(0o700)
    env = dict(os.environ, HOME=str(root), LYRIC=str(compiler), MARKER=str(marker), GIT_ALLOW_PROTOCOL='')
    (helper / 'valid.c').write_text('int valid;\n')
    (helper / 'dir.c').mkdir()
    (helper / 'link.c').symlink_to('valid.c')
    (helper / 'via').symlink_to('.')
    os.mkfifo(helper / 'pipe.c')

    def reject(raw, *details):
        manifest.write_text(raw)
        result = subprocess.run([ly, 'build'], cwd=app, env=env, capture_output=True, timeout=5)
        if result.returncode != 1 or result.stdout or any(x.encode() not in result.stderr for x in details):
            raise AssertionError((raw, details, result))
        if marker.exists() or (app / 'a.out').exists() or (app / 'lyric.lock').exists():
            raise AssertionError('bad native input reached compiler or published output')

    prefix = '{"source":"src","c_sources":['
    for name in ['', '/absolute.c', '../outside.c', 'd/../valid.c', './valid.c', 'a//b.c',
                 'valid.c\0extra.c', 'only.h', 'dir/.c']:
        reject(prefix + json.dumps(name) + ']}', str(manifest), f'at byte {len(prefix)}:',
               'expected project-relative .c file')
    first = prefix + '"valid.c",'
    reject(first + r'"v\u0061lid.c"]}', str(manifest), f'at byte {len(first)}:', 'duplicate C source')
    for name in ['missing.c', 'dir.c', 'pipe.c', 'link.c', 'via/valid.c']:
        reject(prefix + json.dumps(name) + ']}', 'app -> helper', str(helper / name), 'regular C source')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='native projects ') as temp:
        inputs = Path(temp).resolve(), Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
        check(*inputs)
        replay(*inputs)
        refuse(*inputs[:2])
    print('LY5-NATIVE passed')
