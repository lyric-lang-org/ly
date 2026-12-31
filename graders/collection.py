"""LY-COLLECTION: python3 -B graders/collection.py LY LYRIC"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ly, compiler = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    repo = root / 'repo'
    app = root / 'app'
    collection = root / 'collection.json'
    lock = app / 'lyric.lock'
    env = dict(TMPDIR=str(Path(tmp).resolve()),
               HOME=str(root), PATH='/opt/homebrew/bin:/usr/bin:/bin',
               LYRIC=str(compiler), LY_COLLECTION=str(collection),
               GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='file')
    for project in (repo, app):
        (project / 'src').mkdir(parents=True)
    (app / 'lyric.json').write_text(json.dumps({
        'source': 'src', 'track': 'Testing', 'dependencies': {'wire': {'library': 'net'}}
    }))
    (repo / 'lyric.json').write_text('{"source":"src"}')

    def git(*args):
        return subprocess.check_output(['git', *args], cwd=repo, env=env, text=True).strip()

    def publish_fixture(version):
        (repo / 'src/version').write_text(version)
        git('add', '.')
        git('-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
            'commit', '-qm', version)
        git('tag', '-f', 'probe')
        return git('rev-parse', 'HEAD')

    def select(revision, commit):
        collection.write_text(json.dumps([
            ['lyric-collection-v1', 'Testing', revision], ['net', str(repo), 'probe', commit]
        ]))
        result = update()
        assert (result.returncode, result.stdout, result.stderr) == (0, b'', b''), result
        assert json.loads(lock.read_bytes()) == [
            ['.', 'wire', str(repo), 'probe', '../repo', commit,
             git('rev-parse', 'HEAD^{tree}'), 'net', 'Testing', revision]
        ]

    def update():
        return subprocess.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=30)

    git('init', '-q')
    first = publish_fixture('A')
    select('first', first)
    original = lock.read_bytes()
    second = publish_fixture('B')
    result = update()
    error = f'ly: app -> wire: collection expects {first}, but probe selected {second}\n'
    assert (result.returncode, result.stdout, result.stderr) == (1, b'', error.encode()), result
    assert lock.read_bytes() == original
    # A blanket refusal would also preserve the old lock. Explicitly authorize B.
    select('second', second)

    # Replay matches the request, not just the import spelling.
    saved = lock.read_bytes()
    collection.unlink()
    del env['LY_COLLECTION']
    env['GIT_ALLOW_PROTOCOL'] = ''
    manifest = app / 'lyric.json'
    for library, track in [('other', 'Testing'), ('net', 'Stable')]:
        manifest.write_text(json.dumps({
            'source': 'src', 'track': track, 'dependencies': {'wire': {'library': library}}
        }))
        result = subprocess.run([ly, 'build'], cwd=app, env=env, capture_output=True, timeout=30)
        error = f'ly: lyric.lock does not match app -> wire ({library}, {track})\n'
        assert (result.returncode, result.stdout, result.stderr) == (1, b'', error.encode()), result
        assert lock.read_bytes() == saved
    print('LY-COLLECTION passed')
