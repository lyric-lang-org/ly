"""LY-MAKE: rebuild the matched tools and exercise the book itself."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def check(root, answer=None):
    command = ['make']
    bundle = root / 'build/current'
    expected = f'export LY="{bundle}/ly"\n'
    if answer is not None:
        command.append('spin')
        expected += f'{answer}\n'
    env = os.environ.copy()
    for key in ('LY', 'LYRIC', 'MAKEFLAGS', 'MFLAGS', 'MAKELEVEL', 'PWD'):
        env.pop(key, None)
    result = subprocess.run(command, cwd=root, env=env, capture_output=True, timeout=180)
    if result.returncode or result.stderr or result.stdout != expected.encode():
        raise SystemExit(f'{command}: expected {expected!r}, got {result!r}')
    for name in ('ly', 'lyric'):
        tool = bundle / name
        if not tool.is_file() or not os.access(tool, os.X_OK):
            raise SystemExit(f'not executable: {tool}')
    if not (bundle / 'stdlib').is_dir():
        raise SystemExit('missing standard library')


def main():
    if len(sys.argv) != 5:
        raise SystemExit('usage: makefile.py LY_ROOT LYRIC_ROOT JSON_ROOT UTF8_ROOT')
    source, compiler, json, utf8 = [Path(arg).resolve(strict=True) for arg in sys.argv[1:]]
    with tempfile.TemporaryDirectory(prefix='ly make ') as tmp:
        parent = Path(tmp).resolve()
        (parent / 'lyric').symlink_to(compiler)
        libs = parent / 'lyric-libs'
        libs.mkdir()
        (libs / 'lyric-json').symlink_to(json)
        (libs / 'lyric-utf8').symlink_to(utf8)
        root = parent / 'ly'
        (root / 'book').mkdir(parents=True)
        shutil.copytree(source / 'src', root / 'src')
        for name in ('Makefile', 'build.sh', 'package.sh', 'entry.c', 'git.c', 'LICENSE'):
            shutil.copy2(source / name, root / name)
        chapter = Path('book/08-collections.md')
        book = root / chapter
        shutil.copy2(source / chapter, book)
        check(root)
        (root / 'build/current/ly').unlink()
        check(root, 42)

        # A stale script or canned answer also prints 42. Change only the book.
        before, heading, example = book.read_bytes().partition(b'\n## Take it for a Spin\n')
        if not heading or example.count(b'42i32') != 1:
            raise SystemExit('expected one answer literal in Chapter 8 walkthrough')
        book.write_bytes(before + heading + example.replace(b'42i32', b'43i32'))
        check(root, 43)
    print('LY-MAKE passed')


if __name__ == '__main__':
    main()
