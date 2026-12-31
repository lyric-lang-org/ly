"""LY3-LOOPBACK: exercise real Git smart HTTPS entirely on loopback."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import ssl
import subprocess as sp
import sys
import tempfile
from threading import Thread

ly, compiler = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
base = 'https://127.0.0.1/'
seen = []


class Backend(BaseHTTPRequestHandler):
    def serve(self):
        path, _, query = self.path.partition('?')
        if path not in [f'/{name}.git/{op}' for name in ('reader', 'codec', 'nested')
                        for op in ('info/refs', 'git-upload-pack')]:
            self.send_error(404)
            return
        if path == '/codec.git/info/refs' and getattr(self.server, 'codec_down', False):
            seen.append('codec unavailable')
            self.send_error(503)
            return
        size = int(self.headers.get('Content-Length', '0'))
        cgi = dict(env, GIT_PROJECT_ROOT=str(sites), GIT_HTTP_EXPORT_ALL='1',
                   REQUEST_METHOD=self.command, PATH_INFO=path, QUERY_STRING=query,
                   CONTENT_TYPE=self.headers.get('Content-Type', ''), CONTENT_LENGTH=str(size))
        reply = sp.check_output(['/usr/bin/git', 'http-backend'], env=cgi,
                                input=self.rfile.read(size), timeout=15)
        headers, body = reply.split(b'\r\n\r\n', 1)
        assert b'Status:' not in headers, headers
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.wfile.write(b''.join(self._headers_buffer) + headers + b'\r\n\r\n' + body)
        seen.append(path)

    do_GET = do_POST = serve


def git(directory, *args):
    return sp.check_output(['/usr/bin/git', '-c', 'user.name=Test', '-c',
                            'user.email=test@example.invalid', *args], cwd=directory,
                           env=env, timeout=15, text=True).strip()


def project(path, source, dependency=None):
    (path / 'src').mkdir(parents=True)
    (path / 'src/main.ly').write_text(source)
    deps = {}
    if dependency:
        deps[dependency] = {'git': base + dependency + '.git', 'tag': 'v1'}
    (path / 'lyric.json').write_text(json.dumps(dict(source='src', dependencies=deps)))


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    env = dict(TMPDIR=str(Path(tmp).resolve()),
               PATH='/usr/bin:/bin', HOME=str(home), GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_ALLOW_PROTOCOL='https', LYRIC=str(compiler))
    wrapper = home / 'observe'
    wrapper.write_text(r"""#!/bin/bash
set -eu
args=("$@")
while (( $# )); do
    if [[ $1 == --bind ]]; then
        case $3 in reader|codec) ;; *) exit 2 ;; esac
        cp -R "$4" "$OBS/$3"
        printf '%s\n' "$2" "$3" "$4" >> "$OBS/edges"
        shift 4
    else
        shift
    fi
done
exec "$REAL" "${args[@]}"
""")
    wrapper.chmod(0o700)
    sites = home / 'sites'
    app = home / 'app'
    project(app, 'import reader\nfunc main() { println(reader.answer()) }\n', 'reader')
    project(sites / 'reader.git', 'package reader\nimport codec\npub func answer() -> i32 { return codec.value() + 1 }\n', 'codec')
    project(sites / 'codec.git', 'package codec\npub func value() -> i32 { return 41 }\n')
    rows = []
    for name in ('reader', 'codec'):
        repo = sites / (name + '.git')
        git(repo, 'init', '-q', '--template=')
        git(repo, 'add', '.')
        git(repo, 'commit', '-qm', 'initial')
        git(repo, 'tag', 'v1')
        url = base + repo.name
        owner = '.' if name == 'reader' else base + 'reader.git'
        rows.append([owner, name, url, 'v1', url, git(repo, 'rev-parse', 'HEAD'),
                     git(repo, 'rev-parse', 'HEAD^{tree}')])
    config = home / 'tls.cnf'
    config.write_text('[req]\ndistinguished_name=dn\nx509_extensions=ext\nprompt=no\n[dn]\nCN=127.0.0.1\n[ext]\nsubjectAltName=IP:127.0.0.1\nbasicConstraints=CA:TRUE\n')
    cert = home / 'cert.pem'
    key = home / 'key.pem'
    sp.run(['/usr/bin/openssl', 'req', '-newkey', 'rsa:2048', '-nodes', '-x509', '-days', '1',
            '-config', config, '-keyout', key, '-out', cert], env=env, check=True, timeout=15)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    with HTTPServer(('127.0.0.1', 0), Backend) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        def empty_cache():
            cache = home / '.ly/objects.git'
            cache.mkdir(parents=True)
            git(cache, 'init', '-q', '--bare', '--template=')
            git(cache, 'config', 'http.sslCAInfo', str(cert))
            git(cache, 'config', f'url.https://127.0.0.1:{server.server_port}/.insteadOf', base)
            return cache

        lock = app / 'lyric.lock'

        def check_nested_owner():
            client = home / 'nested-client'
            repo = sites / 'nested.git'
            project(client, 'import nested\nfunc main() { println(nested.answer()) }\n', 'nested')
            project(repo, 'package nested\nimport helper\npub func answer() -> i32 { return helper.read() }\n')
            directory = 'lib one#2'
            (repo / 'lyric.json').write_text(json.dumps(dict(source='src', dependencies={'helper': directory})))
            project(repo / directory, 'package helper\nimport codec\npub func read() -> i32 { return codec.value() }\n', 'codec')
            git(repo, 'init', '-q')
            git(repo, 'add', '.')
            git(repo, 'commit', '-qm', 'nested helper')
            git(repo, 'tag', 'v1')
            sp.run([ly, 'update'], cwd=client, env=env, check=True, timeout=60)
            receipt = client / 'lyric.lock'
            saved = receipt.read_bytes()
            outer, inner = json.loads(saved)
            assert outer[4] == base + 'nested.git', outer
            assert inner[:5] == [base + 'nested.git#' + directory, 'codec',
                                 base + 'codec.git', 'v1', base + 'codec.git'], inner
            replay = sp.run([ly, 'run'], cwd=client, env=dict(env, GIT_ALLOW_PROTOCOL=''),
                            capture_output=True, timeout=60)
            assert (replay.returncode, replay.stdout) == (0, b'41\n'), replay
            assert receipt.read_bytes() == saved

        def build(name, expected, protocols='https'):
            target = app / name
            assert not target.exists()
            observation = home / ('observed-' + name)
            observation.mkdir()
            build_env = dict(env, GIT_ALLOW_PROTOCOL=protocols, OBS=str(observation),
                             REAL=str(compiler), LYRIC=str(wrapper))
            result = sp.run([ly, 'build', '-o', target], cwd=app,
                            env=build_env, capture_output=True, timeout=60)
            assert result.returncode == 0 and not result.stdout, result
            assert json.loads(lock.read_bytes()) == rows
            edges = (observation / 'edges').read_text().splitlines()
            assert len(edges) == 6, edges
            bindings = {alias: (parent, child) for parent, alias, child in
                        zip(edges[::3], edges[1::3], edges[2::3])}
            assert bindings['reader'][0] == str(app / 'src'), edges
            assert bindings['codec'][0] == bindings['reader'][1], edges
            for row in rows:
                alias = row[1]
                repo = sites / (alias + '.git')
                blob = sp.check_output(['/usr/bin/git', 'cat-file', 'blob', row[5] + ':src/main.ly'],
                                       cwd=repo, env=env, timeout=15)
                captured = observation / alias
                files = {f.relative_to(captured).as_posix(): f.read_bytes()
                         for f in captured.rglob('*') if f.is_file()}
                assert files == {'main.ly': blob}, (name, alias)
            run = sp.run([target], cwd=app, env=env, capture_output=True, timeout=10)
            assert (run.returncode, run.stdout, run.stderr) == (0, expected, b''), run

        def require_transfers():
            for name in ('reader', 'codec'):
                assert f'/{name}.git/git-upload-pack' in seen, seen
            seen.clear()

        cache = empty_cache()
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            build('fresh', b'42\n')
            require_transfers()
            pinned = lock.read_bytes()

            # Keep the original commit advertised, independently of the moving tag.
            codec = sites / 'codec.git'
            check_nested_owner()
            git(codec, 'tag', 'retained', 'v1')
            # Fetching the moved tag must not bring the locked commit as an ancestor.
            git(codec, 'checkout', '-q', '--orphan', 'unrelated')
            (codec / 'src/main.ly').write_text('package codec\npub func value() -> i32 { return 42 }\n')
            git(codec, 'commit', '-qam', 'new answer')
            git(codec, 'tag', '-f', 'v1')
            assert git(codec, 'rev-parse', 'v1') != rows[1][5]
            cache.rename(home / 'first-cache')
            empty_cache()
            build('recovered', b'42\n')
            require_transfers()
            assert lock.read_bytes() == pinned
            build('offline', b'42\n', protocols='')
            assert not seen and lock.read_bytes() == pinned

            update = sp.run([ly, 'update'], cwd=app, env=env, capture_output=True, timeout=60)
            assert update.returncode == 0 and not update.stdout, update
            rows[1][5:] = [git(codec, 'rev-parse', 'HEAD'), git(codec, 'rev-parse', 'HEAD^{tree}')]
            assert json.loads(lock.read_bytes()) == rows
            build('updated', b'43\n', protocols='')

            # A reachable repository and a working tag do not imply retention.
            saved = lock.read_bytes()
            cache.rename(home / 'updated-cache')
            empty_cache()
            codec.rename(home / 'original-codec')
            project(codec, 'package codec\npub func value() -> i32 { return 99 }\n')
            git(codec, 'init', '-q', '--template=')
            git(codec, 'add', '.')
            git(codec, 'commit', '-qm', 'replacement')
            git(codec, 'tag', 'v1')
            missing = rows[1][5]
            assert git(codec, 'rev-parse', 'v1') != missing
            probe = git(codec, 'cat-file', '--batch-all-objects', '--batch-check=%(objectname)')
            assert missing not in probe.splitlines()
            marker = home / 'unexpected-compiler'
            stop = home / 'stop'
            stop.write_text('#!/bin/sh\n: > "$MARKER"\nexit 77\n')
            stop.chmod(0o700)
            denied_env = dict(env, LYRIC=str(stop), MARKER=str(marker))
            target = app / 'missing'
            seen.clear()
            failure = sp.run([ly, 'build', '-o', target], cwd=app, env=denied_env,
                             capture_output=True, timeout=60)
            assert '/codec.git/info/refs' in seen, seen
            assert failure.returncode == 1 and not failure.stdout, failure
            for part in ('app -> reader -> codec', 'cannot recover locked commit', missing, rows[1][4]):
                assert part.encode() in failure.stderr, failure
            assert not marker.exists() and not target.exists()
            assert lock.read_bytes() == saved

            # An update must publish the entire graph or none of it.
            reader = sites / 'reader.git'
            with (reader / 'src/main.ly').open('a') as source:
                source.write('// New reader revision.\n')
            git(reader, 'commit', '-qam', 'move reader')
            git(reader, 'tag', '-f', 'v1')
            assert git(reader, 'rev-parse', 'v1') != rows[0][5]
            seen.clear()
            server.codec_down = True
            outage = sp.run([ly, 'update'], cwd=app, env=denied_env,
                            capture_output=True, timeout=60)
            assert seen.index('/reader.git/git-upload-pack') < seen.index('codec unavailable'), seen
            assert outage.returncode == 1 and not outage.stdout, outage
            for part in ('app -> reader -> codec', 'cannot prepare', rows[1][4], 'at tag v1'):
                assert part.encode() in outage.stderr, outage
            assert not marker.exists() and lock.read_bytes() == saved
        finally:
            server.shutdown()
            worker.join()
print('LY3-LOOPBACK passed')
