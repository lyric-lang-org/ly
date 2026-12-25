"""LY2-REPLAY: a moving tag must not change a locked build."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

if not __debug__ or len(sys.argv) != 3:
    raise SystemExit('python3 graders/replay.py LY LYRIC')
ly, compiler = (Path(x).resolve(strict=True) for x in sys.argv[1:])
with tempfile.TemporaryDirectory(prefix='ly replay ') as temp:
    root = Path(temp).resolve()
    app = root / 'app'
    repo = root / 'reader'
    for project in (app, repo):
        (project / 'src').mkdir(parents=True)
    manifest = dict(source='src', dependencies=dict(ruler=dict(git='../reader', tag='v1')))
    (app / 'lyric.json').write_text(json.dumps(manifest))
    (app / 'src/main.ly').write_text('import ruler\nfunc main() { println(measure.width()) }\n')
    (repo / 'lyric.json').write_text('{"source":"src"}')
    wrapper = root / 'forward'
    wrapper.write_text('''#!/bin/bash
set -eu
: > "$OBSERVED.invoked"
args=("$@")
while (( $# )); do
    if [[ $1 == --bind && $3 == ruler ]]; then
        cat "$4/lib.ly" > "$OBSERVED"
    fi
    shift
done
if [[ -n ${GATE:-} ]]; then
    : > "$OBSERVED.ready"
    for ((i=0; i<600; i++)); do
        if [[ -f $GATE ]]; then break; fi
        sleep .05
    done
    [[ -f $GATE ]] || exit 70
fi
exec "$REAL_COMPILER" "${args[@]}"
''')
    wrapper.chmod(0o700)
    env = dict(os.environ, HOME=str(root), LYRIC=str(wrapper), REAL_COMPILER=str(compiler),
               GIT_ALLOW_PROTOCOL='file', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0')

    def git(*args):
        return sp.check_output(['git', *args], cwd=repo, env=env, timeout=15).strip()

    git('init', '-q', '--template=')
    (repo / '.gitattributes').write_text('*.ly text eol=crlf\n')
    git('add', '.gitattributes')
    source = repo / 'src/lib.ly'
    for n in (42, 43):
        source.write_text(f'package measure\npub func width() -> i32 {{ return {n} }}\n')
        git('add', 'lyric.json', 'src/lib.ly')
        git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', str(n))
        if n == 42:
            git('tag', 'v1')
            pinned = git('rev-parse', 'HEAD')
            expected = sp.check_output(['git', 'cat-file', 'blob', 'v1:src/lib.ly'], cwd=repo, env=env, timeout=15)
            assert expected == source.read_bytes() and b'\r' not in expected
            tree = git('rev-parse', 'v1^{tree}')
    lock = app / 'lyric.lock'

    def build(stage, gate=''):
        observed = root / stage
        result = sp.run([ly, 'build', '-o', stage], cwd=app, env=dict(env, GATE=gate, OBSERVED=str(observed)),
                        capture_output=True, timeout=60)
        assert (result.returncode, result.stderr) == (0, b''), result
        assert observed.read_bytes() == expected, (stage, observed.read_bytes(), expected)
        run = sp.run([app / stage], cwd=app, capture_output=True, timeout=10)
        assert (run.returncode, run.stdout, run.stderr) == (0, b'42\n', b''), run
        assert lock.is_file(), 'successful Git build did not create lyric.lock'
        return lock.read_bytes()

    saved = build('initial')
    assert pinned in saved and tree in saved
    # Both IDs exist, but they describe different snapshots.
    wrong_tree = git('rev-parse', 'HEAD^{tree}')
    assert wrong_tree != tree and saved.count(tree) == 1
    inconsistent = saved.replace(tree, wrong_tree)
    lock.write_bytes(inconsistent)
    marker = root / 'mismatch'
    refused = sp.run([ly, 'build', '-o', 'bad'], cwd=app,
                     env=dict(env, OBSERVED=str(marker)), capture_output=True, timeout=60)
    assert refused.returncode == 1 and not refused.stdout, refused
    assert all(part in refused.stderr for part in
               (b'lyric.lock expects tree', wrong_tree, pinned, tree)), refused
    assert not (root / 'mismatch.invoked').exists() and not (app / 'bad').exists()
    assert lock.read_bytes() == inconsistent
    # Deriving the expected tree is insufficient: a tree resolves to itself.
    not_a_commit = saved.replace(pinned, tree)
    lock.write_bytes(not_a_commit)
    refused = sp.run([ly, 'build', '-o', 'bad'], cwd=app,
                     env=dict(env, OBSERVED=str(marker)), capture_output=True, timeout=60)
    assert refused.returncode == 1 and not refused.stdout, refused
    assert tree in refused.stderr and b'commit object' in refused.stderr, refused
    assert not (root / 'mismatch.invoked').exists() and not (app / 'bad').exists()
    assert lock.read_bytes() == not_a_commit
    lock.write_bytes(saved)
    git('tag', '-f', 'v1', 'HEAD')
    assert git('rev-parse', 'v1') != pinned
    assert build('moved') == saved
    # Hold two real builds at the compiler boundary while the tag points at 43.
    gate = root / 'release'
    stages = ('left', 'right')
    with ThreadPoolExecutor(max_workers=2) as pool:
        builds = [pool.submit(build, stage, str(gate)) for stage in stages]
        try:
            deadline = time.monotonic() + 15
            while not all((root / (stage + '.ready')).exists() for stage in stages):
                for task in builds:
                    if task.done():
                        raise AssertionError(('build exited before release', task.result()))
                if time.monotonic() > deadline:
                    raise AssertionError('builds did not overlap')
                time.sleep(.02)
            blocked = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=5)
            assert blocked.returncode == 1 and not blocked.stdout, blocked
            assert b'cannot lock project directory' in blocked.stderr, blocked
            assert lock.read_bytes() == saved
        finally:
            gate.touch()
        for task in builds:
            assert task.result() == saved
    repo.rename(root / 'hidden')
    assert build('offline') == saved
    app = app.rename(root / 'relocated app')
    lock = app / 'lyric.lock'
    assert build('relocated') == saved
    assert bytes(root) not in saved, saved
    print('LY2-REPLAY passed')
