import json, os, shutil, subprocess as sp, sys, tempfile
from pathlib import Path
ly, compiler, reader, codec = map(Path, sys.argv[1:])
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    origins = root/'origins'
    app = root/'app'
    (app/'src').mkdir(parents=True)
    shutil.copyfile(reader.parent/'examples/summary/main.ly', app/'src/main.ly')
    (app/'input.json').write_bytes(b'{"library":"json","edition":2,"modules":["reader","writer"]}')
    def manifest(directory, **deps):
        (directory/'lyric.json').write_text(json.dumps(dict(source='src',dependencies=deps)))
    manifest(app, json=dict(git='../origins/reader',tag='v1'))
    wrapper = root/'observe'
    wrapper.write_text('''#!/bin/bash
set -eu
: > "$OBS/invoked"
args=("$@")
while (( $# )); do
    if [[ $1 == --bind ]]; then
        cp -R "$4" "$OBS/$3"
        printf '%s\\n' "$2" "$3" "$4" >> "$OBS/edges"
        shift 4
    else
        shift
    fi
done
exec "$REAL" "${args[@]}"
''')
    wrapper.chmod(0o700)
    env=dict(os.environ,HOME=str(root),GIT_CONFIG_NOSYSTEM='1',GIT_ALLOW_PROTOCOL='file',LYRIC=str(wrapper),REAL=str(compiler))
    def git(repo,*args):
        return sp.check_output(['git','-c','user.name=Fixture','-c','user.email=test@example.invalid',*args],cwd=repo,env=env,timeout=15).strip()
    def sources(base):
        return {p.relative_to(base):p.read_bytes() for p in base.rglob('*.ly')}
    repos = {'json':origins/'reader','utf8':origins/'codec'}
    def revision(repo,label):
        git(repo,'add','src','lyric.json')
        git(repo,'commit','-qm',label)
        git(repo,'tag','-f','v1')
        return git(repo,'rev-parse','HEAD')
    original = {'json':sources(reader),'utf8':sources(codec)}
    pins = []
    for name,repo in repos.items():
        for path,data in original[name].items():
            dest=repo/'src'/path
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
        manifest(repo,**({'utf8':dict(git='../codec',tag='v1')} if name=='json' else {}))
        git(repo,'init','-q','--template=')
        pins.append(revision(repo,'original'))
    def build(stage, expected, ids):
        obs=root/stage
        obs.mkdir()
        exe=app/'summary'
        assert not exe.exists()
        result=sp.run([ly,'build','-o','summary'],cwd=app,env=dict(env,OBS=str(obs)),capture_output=True,timeout=60)
        assert result.returncode==0,result
        owner,name,target,parent,child,leaf=(obs/'edges').read_text().splitlines()
        assert (owner,name,target,child)==(str(app/'src'),'json',parent,'utf8')
        for dep in repos:
            assert sources(obs/dep)==expected[dep],dep
        lock=(app/'lyric.lock').read_bytes()
        assert all(i in lock for i in ids) and bytes(root) not in lock,lock
        run=sp.run([exe],cwd=app,env=env,capture_output=True,timeout=10)
        assert (run.returncode,run.stdout,run.stderr)==(0,b'{"library":"json","edition":2,"moduleCount":2}\n',b''),run
        exe.unlink()
        print(stage,run.stdout.decode().strip(),flush=True)
        return lock
    saved=build('initial',original,pins)
    moved=[]
    for repo in repos.values():
        with next((repo/'src').rglob('*.ly')).open('ab') as f:
            f.write(b'\n// moved tag\n')
        moved.append(revision(repo,'changed'))
    assert all(i not in saved for i in moved)
    assert build('moved',original,pins)==saved
    cold=root/'cold-home'
    cold.mkdir()
    env['HOME']=str(cold)
    # A reachable origin with a valid but unrelated v1 cannot satisfy the pin.
    real= root/'original-codec'
    repo=repos['utf8']
    repo.rename(real)
    shutil.copytree(real,repo,ignore=shutil.ignore_patterns('.git'))
    git(repo,'init','-q','--template=')
    alternative=revision(repo,'unrelated history')
    assert alternative!=pins[1] and git(repo,'rev-parse','v1')==alternative
    obs=root/'no-substitute'
    obs.mkdir()
    refused=sp.run([ly,'build','-o','summary'],cwd=app,env=dict(env,OBS=str(obs)),capture_output=True,timeout=60)
    assert refused.returncode==1 and not refused.stdout,refused
    assert b'cannot recover locked commit '+pins[1] in refused.stderr and b'../origins/codec' in refused.stderr,refused
    assert not (obs/'invoked').exists() and not (app/'summary').exists()
    assert (app/'lyric.lock').read_bytes()==saved
    print('no substitute:',refused.stderr.decode().splitlines()[-1])
    repo.rename(root/'unrelated-codec')
    real.rename(repo)
    # Keep this positive case independent of any objects fetched before refusal.
    cold=root/'fresh-home'
    cold.mkdir()
    env['HOME']=str(cold)
    assert build('cold',original,pins)==saved
    origins.rename(root/'hidden')
    app=(app.rename(root/'relocated app'))
    env['GIT_ALLOW_PROTOCOL']=''
    assert build('offline',original,pins)==saved
    (root/'hidden').rename(origins)
    env['GIT_ALLOW_PROTOCOL']='file'
    updated={name:sources(repo/'src') for name,repo in repos.items()}
    def update():
        settings=env.copy()
        settings.pop('LYRIC',None)
        return sp.run([ly,'update'],cwd=app,env=settings,capture_output=True,timeout=60)
    lockfile=app/'lyric.lock'
    repos['utf8'].rename(root/'missing')
    failure=update()
    assert failure.returncode==1 and b'codec' in failure.stderr,failure
    assert lockfile.read_bytes()==saved
    print('update refused:',failure.stderr.decode().strip())
    (root/'missing').rename(repos['utf8'])
    success=update()
    assert success.returncode==0,success
    replacement=lockfile.read_bytes()
    assert all(i in replacement for i in moved) and not any(i in replacement for i in pins)
    origins.rename(root/'hidden')
    env['GIT_ALLOW_PROTOCOL']=''
    assert build('updated-offline',updated,moved)==replacement
    print('LY2-TRANSITIVE passed')
