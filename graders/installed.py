"""LY6-INSTALLED: python3 -B graders/installed.py /path/to/ly /path/to/lyric"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from native import project


def check(root, ly, compiler):
    prefix = root / 'installed here'
    headers = prefix / 'include'
    libs = prefix / 'lib'
    headers.mkdir(parents=True)
    libs.mkdir()
    env = dict(os.environ, HOME=str(root), PKG_CONFIG_PATH='', PKG_CONFIG_LIBDIR=str(root),
               GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1')
    (root / 'numbers.pc').write_text(f'''prefix={prefix}
Name: numbers
Description: same symbol, different implementations
Version: 3.10
Cflags: -I${{prefix}}/include
Libs: -L${{prefix}}/lib -lanswer
''')
    (headers / 'answer.h').write_text('int answer(void);\n')
    archive = libs / 'libanswer.a'
    dynamic = libs / 'libanswer.dylib'
    source = root / 'answer.c'

    def setup(*args):
        subprocess.run(args, check=True, cwd=root, env=env, timeout=30)

    source.write_text('int answer(void) { return 42; }\n')
    setup('cc', '-c', source, '-o', 'answer.o')
    setup('ar', 'rcs', archive, 'answer.o')
    source.write_text('int answer(void) { return 99; }\n')
    setup('cc', '-dynamiclib', source, '-o', dynamic, '-install_name', dynamic)
    # A binding's name is data, even if it looks like an option. Test the
    # planner alone: the recorder deliberately stops before language checks.
    collision = project(root, 'collision', {'-I': '../installed here'})
    (prefix / 'lyric.json').write_text(json.dumps(dict(source='include',
                                                       c_libraries={'numbers': '>=3.9'})))
    recorder = root / 'record'
    recorder.write_text('#!/bin/sh\nprintf "%s\\0" "$@"\nexit 19\n')
    recorder.chmod(0o700)
    result = subprocess.run([ly, 'build'], cwd=collision, env=dict(env, LYRIC=str(recorder)),
                            capture_output=True, timeout=30)
    src = collision / 'src'
    expected = [src, '--bind', src, '-I', headers, '-I', headers,
                '--c-library', archive, '-o', 'a.out']
    if (result.returncode != 19 or result.stderr or
            result.stdout != b''.join(os.fsencode(x) + b'\0' for x in expected)):
        raise AssertionError(('binding operand is not an include option', result))

    origin = project(root, 'origin', {}, ['client.c'])
    (origin / 'src/lib.ly').write_text('package lib\n')
    (origin / 'client.c').write_text('#include <answer.h>\nint invoke(void) { return answer(); }\n')
    (origin / 'lyric.json').write_text(json.dumps(dict(source='src', c_sources=['client.c'],
                                                       c_libraries={'numbers': '>=3.9'})))
    for cmd in (['init', '-q'], ['add', '.'], ['-c', 'user.name=Test', '-c',
                'user.email=test@example.invalid', 'commit', '-qm', 'release'], ['tag', 'v1']):
        setup('git', '-C', origin, *cmd)
    later = project(root, 'later', {})
    app = project(root, 'app', {'lib': {'git': '../origin', 'tag': 'v1'}, 'later': '../later'})
    (app / 'src/main.ly').write_text('extern "C" func invoke() -> i32\nffi func main() { println(invoke()) }\n')
    marker = root / 'called'
    guard = root / 'guard'
    guard.write_text('#!/bin/sh\n: > "$MARKER"\nexit 1\n')
    guard.chmod(0o700)
    lock = app / 'lyric.lock'
    manifest = later / 'lyric.json'
    manifest.write_text('{"source":"src","c_libraries":{"numbers":">=3.11"}}')
    result = subprocess.run([ly, 'build'], cwd=app, env=dict(env, LYRIC=str(guard), MARKER=str(marker)),
                            capture_output=True, timeout=30)
    if (result.returncode != 1 or result.stdout or marker.exists() or lock.exists()
            or (app / 'a.out').exists() or not all(term in result.stderr for term in
            (b'app -> later', b'numbers', b'>=3.11', b'pkg-config'))):
        raise AssertionError(result)
    # Both requests now succeed. Count the actual link inputs, not linker warnings.
    manifest.write_text('{"source":"src","c_libraries":{"numbers":">=3.1"}}')
    capture = root / 'arguments'
    wrapper = root / 'compiler'
    wrapper.write_text('#!/bin/sh\nprintf "%s\\0" "$@" > "$CAPTURE"\nexec "$REAL" "$@"\n')
    wrapper.chmod(0o700)
    env.update(LYRIC=str(wrapper), REAL=str(compiler), CAPTURE=str(capture))
    for expected in (b'42\n', b'99\n'):
        result = subprocess.run([ly, 'run'], cwd=app, env=env, capture_output=True, timeout=30)
        args = capture.read_bytes().split(b'\0')
        capture.unlink()
        inputs = [args[i+1] for i, arg in enumerate(args) if arg == b'--c-library']
        includes = [args[i+1] for i, arg in enumerate(args) if arg == b'-I']
        if includes != [os.fsencode(headers)]:
            raise AssertionError(('expected one include directory', includes))
        selected = archive if archive.exists() else dynamic
        if inputs != [os.fsencode(selected)]:
            raise AssertionError(('expected one selected library', inputs))
        if (result.returncode, result.stdout, result.stderr) != (0, expected, b''):
            raise AssertionError((expected, result))
        if expected == b'42\n':
            saved = lock.read_bytes()
            archive.unlink()
            env['GIT_ALLOW_PROTOCOL'] = ''
        elif saved != lock.read_bytes():
            raise AssertionError('installed libraries changed the source lock')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as folder:
        check(Path(folder).resolve(), Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
    print('LY6-INSTALLED passed: later minimum, archive 42, dynamic 99, unchanged lock')
