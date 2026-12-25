"""LY4-ARCHIVE: verify a local release without executing its contents."""
from pathlib import Path
import subprocess
import sys
import tarfile

if len(sys.argv) != 5:
    sys.exit('usage: archive.py ARCHIVE LYRIC_ROOT JSON_ROOT UTF8_ROOT')
archive, compiler, reader, codec = map(Path, sys.argv[1:])
root = Path(__file__).resolve().parents[1]
install = compiler / 'build/O2'
subprocess.run([sys.executable, '-B', compiler / 'graders/distribution/attribution.py',
                archive, compiler], check=True)
expected = {'lyric/lyric': install / 'lyric',
            'lyric/third_party/ly/LICENSE': root / 'LICENSE',
            'lyric/third_party/lyric-json/LICENSE': reader / 'LICENSE',
            'lyric/third_party/lyric-utf8/LICENSE': codec / 'LICENSE'}
if not (install / 'stdlib').is_dir():
    sys.exit('Missing deployed stdlib')
for path in (install / 'stdlib').rglob('*'):
    if path.is_file():
        expected['lyric/' + path.relative_to(install).as_posix()] = path
with tarfile.open(archive, 'r:gz') as stream:
    files = {}
    for member in stream:
        if member.isdir():
            continue
        if not member.isfile() or member.name in files:
            sys.exit(f'Expected unique regular file: {member.name}')
        files[member.name] = member
    for name in ('lyric/ly', 'lyric/lyric'):
        if name not in files or not files[name].mode & 0o100:
            sys.exit(f'Missing executable: {name}')
    for name, source in expected.items():
        if name not in files:
            sys.exit(f'Missing file: {name}')
        with stream.extractfile(files[name]) as data:
            if data.read() != source.read_bytes():
                sys.exit(f'Content differs: {name}')
    for name in files:
        if name.startswith('lyric/stdlib/') and name not in expected:
            sys.exit(f'Unexpected library file: {name}')
print('LY4-ARCHIVE passed')
