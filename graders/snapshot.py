"""LY3-SNAPSHOT: source and project paths must stay in the extraction."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ly = Path(sys.argv[1]).resolve(strict=True)


def project(path, source, deps):
    (path / 'src').mkdir(parents=True, exist_ok=True)
    (path / 'src/main.ly').write_text('func main() {}\n')
    (path / 'lyric.json').write_text(json.dumps(dict(source=source, dependencies=deps)))


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    env = dict(TMPDIR=str(Path(tmp).resolve()),
               PATH=os.environ['PATH'], HOME=tmp, GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_ALLOW_PROTOCOL='file')
    repo = root / 'repo'
    app = root / 'app'
    lock = app / 'lyric.lock'
    project(repo, 'src', {'helper': 'helper'})
    project(repo / 'shared', 'src', {})

    def git(*args):
        sp.run(['git', '-c', 'user.name=Example', '-c', 'user.email=test@example.invalid',
                *args], cwd=repo, env=env, check=True, timeout=15)

    git('init', '-q', '--template=')
    for tag, source, dep in [('good', 'src', '../shared'),
                              ('source', '../../missing', '../shared'),
                              ('dependency', 'src', './src/../../../missing'),
                              ('absolute', str(app / 'src'), '../shared')]:
        project(repo / 'helper', source, {'shared': dep})
        git('add', '.')
        git('commit', '-qm', tag)
        git('tag', tag)
        project(app, 'src', {'reader': {'git': '../repo', 'tag': tag}})
        result = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=30)
        if tag == 'good':
            assert result.returncode == 0 and not result.stdout, result
            saved = lock.read_bytes()
            assert json.loads(saved)[0][3] == tag
        else:
            assert result.returncode == 1 and not result.stdout, result
            request = dep if tag == 'dependency' else source
            for part in ('app -> reader -> helper', 'leaves snapshot', request):
                assert part.encode() in result.stderr, result
            assert lock.read_bytes() == saved
print('LY3-SNAPSHOT passed')
