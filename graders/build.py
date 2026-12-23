"""Exercise the development CLI against real external libraries and compiler."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if not __debug__ or len(sys.argv) != 5:
    raise SystemExit('python3 graders/build.py LY LYRIC JSON_SOURCE UTF8_SOURCE')
ly, compiler, reader, codec = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
example = (reader.parent / 'examples/summary/main.ly').read_text()


def declare(directory, source, **dependencies):
    directory.mkdir(exist_ok=True)
    manifest = dict(source=str(source), dependencies=dependencies)
    (directory / 'lyric.json').write_text(json.dumps(manifest))


with tempfile.TemporaryDirectory(prefix='ly project ') as temp:
    root = Path(temp).resolve()
    app = root / 'client'
    library = root / 'JSON library'
    text = root / 'UTF8'
    declare(text, codec)
    declare(library, reader, utf8='../UTF8')
    declare(app, 'src', json='../JSON library')
    (app / 'src').mkdir()
    main = app / 'src/main.ly'
    main.write_text(example)
    document = dict(library='B♭', edition=2, modules=['a', 'b', 'c'])
    (app / 'input.json').write_text(json.dumps(document))

    def build(name, error=None):
        output = app / name
        assert not output.exists()
        result = subprocess.run([ly, 'build', '-o', name], cwd=app, capture_output=True,
                                env=dict(os.environ, LYRIC=str(compiler)), timeout=60)
        if error:
            assert result.returncode == 1 and not result.stdout, result
            assert error.encode() in result.stderr and not output.exists(), result
            return
        assert result.returncode == 0 and not result.stderr, result
        run = subprocess.run([output], cwd=app, capture_output=True, timeout=10)
        assert run.returncode == 0 and not run.stderr, run
        assert json.loads(run.stdout) == dict(library='B♭', edition=2, moduleCount=3), run

    build('transitive only')
    (root / 'alias').symlink_to(text, target_is_directory=True)
    declare(app, 'src', json='../JSON library', unicode='../alias')
    assert example.count('func main() {') == 1
    main.write_text('import unicode\n' + example.replace('func main() {', '''func main() {
    var offset = 0u64
    let checked = utf8.validate("valid", offset)
    assert(checked.is_ok() && offset == 5u64)'''))
    build('shared dependency')
    declare(root / 'other', codec)
    declare(app, 'src', json='../JSON library', unicode='../other')
    build('conflict', 'source claimed by')
    declare(app, 'src', json='../JSON library')
    (library / 'lyric.json').write_text('{')
    build('broken', f'{library}/lyric.json at byte 1:')
    (app / 'lyric.lock').write_text('{}')
    build('locked', 'lyric.lock')
print('local builds: transitive, shared, conflicting roots, malformed dependency, lock refusal passed')
