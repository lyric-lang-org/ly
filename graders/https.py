"""LY3-HTTPS: a hosted request cannot select a lookalike local repository."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile

ly = Path(sys.argv[1]).resolve(strict=True)
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    env = dict(os.environ, HOME=tmp, GIT_CONFIG_GLOBAL='/dev/null',
               GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='')
    app = root / 'app'
    (app / 'src').mkdir(parents=True)
    url = 'https://example.invalid/reader.git'
    request = {'source': 'src', 'dependencies': {'json': {'git': url, 'tag': 'v1'}}}
    (app / 'lyric.json').write_text(json.dumps(request))
    # A filesystem resolver collapses the two slashes. Give it a real tag to find.
    decoy = app / 'https:' / 'example.invalid' / 'reader.git'
    (decoy / 'src').mkdir(parents=True)
    (decoy / 'lyric.json').write_text('{"source":"src"}')
    (decoy / 'src/lib.ly').write_text('package decoy\npub func answer() -> i32 { return 42 }\n')
    for args in [('init', '-q', '--template='), ('add', '.'),
                 ('commit', '-qm', 'decoy'), ('tag', 'v1')]:
        sp.run(['git', '-c', 'user.name=Example', '-c', 'user.email=test@example.invalid', *args],
               cwd=decoy, env=env, check=True, timeout=15)
    result = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=20)
    assert result.returncode == 1 and not result.stdout, result
    assert not (app / 'lyric.lock').exists(), result
    assert b"transport 'file'" not in result.stderr and str(decoy).encode() not in result.stderr, result
    for detail in (b'app -> json', url.encode(), b'v1', b'disabled'):
        assert detail in result.stderr, result
    def object_id(spec):
        return sp.check_output(['git', 'rev-parse', spec], cwd=decoy, env=env,
                               text=True, timeout=15).strip()

    commit = object_id('v1^{commit}')
    tree = object_id('v1^{tree}')
    local = decoy.relative_to(app).as_posix()
    lock = app / 'lyric.lock'
    # Test the decoded spelling, not the normalized local origin.
    for bad in (local, 'https://', 'https:///reader.git', 'http://example.invalid/r',
                'https://user:SYNTHETIC@example.invalid/r', url + '?SYNTHETIC',
                url + '#fragment', url + '/..', url + '\n'):
        request['dependencies']['json']['git'] = bad
        (app / 'lyric.json').write_text(json.dumps(request))
        refusal = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=20)
        assert refusal.returncode == 1 and not refusal.stdout and not lock.exists(), refusal
        assert b'SYNTHETIC' not in refusal.stderr
        assert b'invalid Git locator' in refusal.stderr, refusal
    request['dependencies']['json']['git'] = url
    (app / 'lyric.json').write_text(json.dumps(request))
    # A valid manifest must not let update overwrite malformed lock fields.
    for field in (0, 2, 4):
        row = ['.', 'json', url, 'v1', url, commit, tree]
        row[field] = 'https://user:SYNTHETIC@example.invalid/r'
        original = json.dumps([row]).encode()
        lock.write_bytes(original)
        refusal = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=20)
        assert refusal.returncode == 1 and not refusal.stdout
        assert b'SYNTHETIC' not in refusal.stderr
        assert b'invalid Git locator' in refusal.stderr, refusal
        assert lock.read_bytes() == original

    for spelling, origin in [(url, local), ('./' + local, url)]:
        row = ['.', 'json', spelling, 'v1', origin, commit, tree]
        original = json.dumps([row]).encode()
        lock.write_bytes(original)
        result = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=20)
        assert result.returncode == 1 and not result.stdout, result
        assert b'HTTPS origin does not match request' in result.stderr, result
        assert lock.read_bytes() == original
    lock.unlink()

    # Explicitly request the local repository. Only a complete file token permits it.
    request['dependencies']['json']['git'] = './' + local
    (app / 'lyric.json').write_text(json.dumps(request))
    env['GIT_ALLOW_PROTOCOL'] = 'https:profile'
    denied = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=20)
    assert denied.returncode == 1 and not denied.stdout and not lock.exists(), denied
    assert b"transport 'file' not allowed" in denied.stderr, denied
    env['GIT_ALLOW_PROTOCOL'] = 'https:file'
    allowed = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=20)
    assert allowed.returncode == 0 and not allowed.stdout, allowed
    assert json.loads(lock.read_bytes()) == [['.', 'json', './' + local, 'v1', local, commit, tree]]
    # The cache knows objects, not how to contact the original server.
    decoy.rename(root / 'hidden')
    env['GIT_ALLOW_PROTOCOL'] = ''
    env['LYRIC'] = str(Path(sys.argv[2]).resolve(strict=True))
    request['dependencies']['json']['git'] = url
    (app / 'lyric.json').write_text(json.dumps(request))
    (app / 'src/main.ly').write_text('import json\nfunc main() { println(decoy.answer()) }\n')
    pinned = json.dumps([['.', 'json', url, 'v1', url, commit, tree]]).encode()
    lock.write_bytes(pinned)
    output = app / 'fresh'
    assert not output.exists()
    warm = sp.run([ly, 'build', '-o', output], cwd=app, env=env, capture_output=True, timeout=60)
    assert warm.returncode == 0 and not warm.stdout, warm
    assert lock.read_bytes() == pinned
    run = sp.run([output], cwd=app, env=env, capture_output=True, timeout=10)
    assert (run.returncode, run.stdout, run.stderr) == (0, b'42\n', b''), run
    # A misrouted recovery could actually fetch this commit from the decoy.
    (root / 'hidden').rename(decoy)
    cold_home = root / 'cold-home'
    cold_home.mkdir()
    cold_env = dict(env, HOME=str(cold_home), GIT_ALLOW_PROTOCOL='file')
    target = app / 'cold'
    assert not target.exists()
    cold = sp.run([ly, 'build', '-o', target], cwd=app, env=cold_env,
                  capture_output=True, timeout=30)
    assert cold.returncode == 1 and not cold.stdout, cold
    for part in ('app -> json', 'cannot recover locked commit', commit, url):
        assert part.encode() in cold.stderr, cold
    assert not target.exists() and lock.read_bytes() == pinned
print('LY3-HTTPS passed')
