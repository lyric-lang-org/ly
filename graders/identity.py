"""LY2-IDENTITY: distinguish a project from its temporary extraction."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ly, compiler = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])


def project(path, deps, code):
    (path / 'src').mkdir(parents=True)
    doc = {'source': 'src', 'dependencies': deps}
    (path / 'lyric.json').write_text(json.dumps(doc))
    (path / 'src/main.ly').write_text(code + '\n')


def tag(path):
    for args in [('init', '-q', '--template='), ('add', '.'),
                 ('commit', '-qm', 'snapshot'), ('tag', 'v1')]:
        sp.run(['git', '-c', 'user.name=Example', '-c', 'user.email=test@example.invalid', *args],
               cwd=path, env=env, timeout=15, check=True)


def pinned(path):
    return {'git': path, 'tag': 'v1'}


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    env = dict(os.environ, HOME=tmp, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
               GIT_ALLOW_PROTOCOL='file', LYRIC=str(compiler))
    codec = root / 'codec'
    project(codec, {}, 'package digits\npub func width() -> i32 { return 42 }')
    tag(codec)
    pairs = [('editing', '../codec'), ('fixed', pinned('../codec'))]
    for name, order in [('localfirst', pairs), ('gitfirst', reversed(pairs))]:
        app = root / name
        project(app, dict(order), 'func main() {}')
        for command in [('update',), ('build', '-o', 'bad')]:
            result = sp.run([ly, *command], cwd=app, env=env, capture_output=True, timeout=30)
            assert result.returncode == 1 and not result.stdout, result
            for part in (b'editable', b'pinned', b'app -> editing', b'app -> fixed', b'../codec'):
                assert part in result.stderr, result
            assert not (app / 'lyric.lock').exists() and not (app / 'bad').exists()

    reader = root / 'reader'
    project(reader, {'part': 'helper'}, 'package reader\nimport part\npub func size() -> i32 { return helper.size() }')
    project(reader / 'helper', {'utf8': pinned('../../codec')},
            'package helper\nimport utf8\npub func size() -> i32 { return digits.width() }')
    tag(reader)
    (reader / 'helper').rename(root / 'not-in-working-tree')
    app = root / 'app'
    project(app, {'lib': pinned('../reader')}, 'import lib\nfunc main() { println(reader.size()) }')
    for stage in ('first', 'offline'):
        result = sp.run([ly, 'build', '-o', stage], cwd=app, env=env, capture_output=True, timeout=60)
        assert result.returncode == 0, result
        run = sp.run([app / stage], cwd=app, env=env, capture_output=True, timeout=10)
        assert (run.returncode, run.stdout, run.stderr) == (0, b'42\n', b''), run
        data = (app / 'lyric.lock').read_bytes()
        if stage == 'first':
            saved = data
            assert sorted(row[:5] for row in json.loads(data)) == [
                ['.', 'lib', '../reader', 'v1', '../reader'],
                ['../reader/helper', 'utf8', '../../codec', 'v1', '../codec']]
            reader.rename(root / 'hidden-reader')
            codec.rename(root / 'hidden-codec')
            env['GIT_ALLOW_PROTOCOL'] = ''
        else:
            assert saved == data
print('LY2-IDENTITY passed')
