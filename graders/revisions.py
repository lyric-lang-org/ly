"""LY2-REVISIONS: resolve the declared diamond before compiling."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

if not __debug__ or len(sys.argv) != 3:
    raise SystemExit('python3 graders/revisions.py LY LYRIC')
ly, compiler = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])


def exercise(conflict):
    with tempfile.TemporaryDirectory(prefix='ly revisions ') as temp:
        root = Path(temp).resolve()
        repo = root / 'utf8'
        app = root / 'app'
        wrapper = root / 'forward'
        wrapper.write_text('''#!/bin/bash
set -eu
printf '%s\\0' "$@" > args
args=("$@")
count=0
while (( $# )); do
    if [[ $1 == --bind && $3 == utf8 ]]; then
        cat "$4/value.ly" > "observed-$count"
        count=$((count + 1))
    fi
    shift
done
exec "$REAL_COMPILER" "${args[@]}"
''')
        wrapper.chmod(0o700)
        env = dict(os.environ, HOME=str(root), LYRIC=str(wrapper), REAL_COMPILER=str(compiler),
                   GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_TERMINAL_PROMPT='0')

        def project(directory, **dependencies):
            (directory / 'src').mkdir(parents=True)
            manifest = dict(source='src', dependencies=dependencies)
            (directory / 'lyric.json').write_text(json.dumps(manifest))

        def git(*args):
            return subprocess.check_output(['git', *args], cwd=repo, env=env, timeout=15).strip().decode()

        project(repo)
        git('init', '-q', '--template=')
        source = repo / 'src/value.ly'
        for value in (42, 43):
            source.write_text(f'package digits\npub func value() -> i32 {{ return {value} }}\n')
            git('add', 'lyric.json', 'src/value.ly')
            git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                'commit', '-qm', str(value))
            if value == 42:
                git('tag', 'v1')
        git('tag', 'second', 'HEAD' if conflict else 'refs/tags/v1')
        first = git('rev-parse', 'refs/tags/v1^{commit}')
        second = git('rev-parse', 'refs/tags/second^{commit}')
        assert (first != second) == conflict
        source.write_text('package digits\npub func value() -> i32 { return 44 }\n')
        project(app, json='../json', xml='../xml')
        for name, tag in [('json', 'v1'), ('xml', 'second')]:
            project(root / name, utf8=dict(git='../utf8', tag=tag))
        # No imports: even the incompatible graph would compile if forwarded.
        (app / 'src/main.ly').write_text('func main() { println(42) }\n')
        result = subprocess.run([ly, 'build', '-o', 'demo'], cwd=app, env=env,
                                capture_output=True, timeout=60)
        log = app / 'args'
        demo = app / 'demo'
        if conflict:
            assert not log.exists(), 'compiler invoked for conflicting revisions'
            assert result.returncode == 1 and not result.stdout, result
            assert not demo.exists() and not (app / 'lyric.lock').exists()
            for text in [str(repo), f'app -> json -> utf8: tag v1 -> {first}',
                         f'app -> xml -> utf8: tag second -> {second}']:
                assert text.encode() in result.stderr, result
            return
        assert result.returncode == 0 and not result.stderr, result
        argv = log.read_bytes().decode().split('\0')
        edges = [argv[i+1:i+4] for i, arg in enumerate(argv) if arg == '--bind']
        assert len(edges) == 4, edges
        targets = []
        for name in ('json', 'xml'):
            owner = str(root / name / 'src')
            assert [str(app / 'src'), name, owner] in edges, edges
            target, = [dest for origin, alias, dest in edges if origin == owner and alias == 'utf8']
            targets.append(target)
        assert targets[0] == targets[1], edges
        expected = subprocess.check_output(['git', 'cat-file', 'blob', first + ':src/value.ly'],
                                           cwd=repo, env=env, timeout=15)
        for index in range(2):
            assert (app / f'observed-{index}').read_bytes() == expected
        run = subprocess.run([demo], cwd=app, capture_output=True, timeout=10)
        assert (run.returncode, run.stdout, run.stderr) == (0, b'42\n', b''), run


exercise(True)
exercise(False)
print('LY2-REVISIONS passed')
