from contextlib import closing
import json
from pathlib import Path
import subprocess

import pytest

from audiobook import backend, cuda_setup, cuda_speech
from audiobook.core import Error, Store, digest, loadjson, writejson


@pytest.fixture
def installation(tmp_path, monkeypatch):
    store = Store(tmp_path/'new Hamr state')
    writejson(store.root/'settings.json', {'profile':'existing working engine'})
    original = (store.root/'settings.json').read_bytes()
    data = b'pinned fixture bytes'
    base = {'url':'https://example.invalid/pinned','bytes':len(data),'sha256':digest(data)}
    model = {**base,'path':'weights/model.bin'}
    wheels = [{**base,'name':'fixture','version':'1','filename':'fixture.whl','kind':'wheel'},
              {**base,'name':'sox','version':'1.5.0','filename':'sox.tar.gz','kind':'source'}]
    manifest = tmp_path/'assets.json'
    writejson(manifest, {'python':'3.12.16','files':wheels})
    monkeypatch.setattr(cuda_setup,'ASSETS',manifest)
    monkeypatch.setattr(cuda_setup,'LOCK',tmp_path/'runtime.lock')
    monkeypatch.setattr(cuda_setup,'SOURCE_LOCK',tmp_path/'source.lock')
    cuda_setup.LOCK.write_text('fixture==1')
    cuda_setup.SOURCE_LOCK.write_text('sox==1.5.0')
    monkeypatch.setattr(cuda_setup.platform,'system',lambda:'Linux')
    monkeypatch.setattr(cuda_setup.platform,'machine',lambda:'x86_64')
    monkeypatch.setattr(cuda_setup.shutil,'which',lambda name:'/fixture/'+name)
    monkeypatch.setattr(cuda_speech,'official_package',lambda:(
        {'revision':'a'*40,'repo':'https://example.invalid/source'},{'files':[model]}))
    calls = []
    def checkout(*args):
        calls.append(('source',args[0]))
    def acquire(url,target,expected,size,**kwargs):
        if target.exists():
            assert target.read_bytes()==data
        else:
            target.write_bytes(data)
            calls.append(('download',target))
    def execute(command,log,environment,*,timeout):
        calls.append(('command',list(map(str,command)),dict(environment)))
        if command[1]=='venv':
            python=Path(command[-1])/'bin/python'
            python.parent.mkdir(parents=True,exist_ok=True)
            python.write_text('fixture executable')
    monkeypatch.setattr(cuda_setup,'source_checkout',checkout)
    monkeypatch.setattr(backend,'acquire',acquire)
    monkeypatch.setattr(cuda_setup,'execute',execute)
    with closing(store.db):
        yield store,original,calls


def test_asset_staging_preserves_active_engine_and_reuses_pins(installation):
    store,original,calls=installation
    root=cuda_setup.provision(store)
    assert (store.root/'settings.json').read_bytes()==original
    assert loadjson(root/'cuda-assets-ready.json')==cuda_setup.recipe()
    assert len([c for c in calls if c[0]=='download'])==3
    commands=[c for c in calls if c[0]=='command']
    assert len([c for c in commands if 'venv' in c[1]])==1
    for _,command,environment in commands:
        assert Path(environment['UV_CACHE_DIR']).is_relative_to(root)
        assert Path(environment['TMPDIR']).is_relative_to(root)
        if command[-1]==cuda_setup.PROBE:
            assert environment['CUDA_VISIBLE_DEVICES']==''
    first=list(calls);calls.clear()
    assert cuda_setup.provision(store)==root
    assert not any(c[0]=='download' for c in calls)
    assert not any(c[0]=='command' and 'venv' in c[1] for c in calls)
    assert len([c for c in calls if c[0]=='command'])==2
    assert (store.root/'settings.json').read_bytes()==original


def test_failed_dependency_probe_never_marks_assets_ready_or_changes_engine(installation,monkeypatch):
    store,original,calls=installation
    execute=cuda_setup.execute
    def fail_probe(command,*args,**kwargs):
        if command[-1]==cuda_setup.PROBE:
            raise Error('cuda_setup_failed','Controlled import failure')
        return execute(command,*args,**kwargs)
    monkeypatch.setattr(cuda_setup,'execute',fail_probe)
    with pytest.raises(Error,match='Controlled import'):
        cuda_setup.provision(store)
    assert not list((store.root/'assets').rglob('cuda-assets-ready.json'))
    assert (store.root/'settings.json').read_bytes()==original
    downloads=len([c for c in calls if c[0]=='download'])
    monkeypatch.setattr(cuda_setup,'execute',execute)
    root=cuda_setup.provision(store)
    assert (root/'cuda-assets-ready.json').is_file()
    assert len([c for c in calls if c[0]=='download'])==downloads


def git(path,*args):
    return subprocess.check_output(['git','-c','core.hooksPath=/dev/null',
        '-c','commit.gpgsign=false','-c','user.email=fixture@example.invalid',
        '-c','user.name=Fixture',*args],cwd=path,text=True).strip()


@pytest.mark.parametrize('use_cache',[True,False])
def test_source_staging_finishes_a_real_local_checkout_and_keeps_it_independent(tmp_path,use_cache):
    cached=tmp_path/'cache';cached.mkdir()
    source=cached/'official-source';source.mkdir()
    git(source,'init')
    (source/'model.py').write_text('PINNED = True\n')
    git(source,'add','model.py');git(source,'commit','-m','Pinned fixture')
    revision=git(source,'rev-parse','HEAD')
    target=tmp_path/'candidate source';target.mkdir()
    if not use_cache:
        git(target,'init')  # Reproduce a setup interrupted before fetching.
    import os
    runtime={'revision':revision,'repo':str(source)}
    cuda_setup.source_checkout(target,runtime,cached if use_cache else None,
                               tmp_path/'install.log',dict(os.environ))
    assert git(target,'rev-parse','HEAD')==revision
    assert not git(target,'status','--porcelain')
    (source/'model.py').write_text('CHANGED = True\n')
    assert (target/'model.py').read_text()=='PINNED = True\n'
    cuda_setup.source_checkout(target,runtime,None,tmp_path/'install.log',dict(os.environ))
    (target/'model.py').write_text('TAMPERED = True\n')
    with pytest.raises(Error) as error:
        cuda_setup.source_checkout(target,runtime,None,tmp_path/'install.log',dict(os.environ))
    assert error.value.code=='backend_changed'
    assert (target/'model.py').read_text()=='TAMPERED = True\n'


def test_corrupt_cached_asset_is_retained_and_not_imported(tmp_path):
    source=tmp_path/'cached';source.write_bytes(b'wrong')
    target=tmp_path/'target'
    with pytest.raises(Error) as error:
        cuda_setup.cached_asset(source,target,{'bytes':5,'sha256':digest(b'right')})
    assert error.value.code=='asset_integrity'
    assert source.read_bytes()==b'wrong' and not target.exists()


def test_installer_timeout_is_distinct_from_changed_assets(tmp_path,monkeypatch):
    def timeout(*args,**kwargs):
        raise subprocess.TimeoutExpired(args[0],10)
    monkeypatch.setattr(cuda_setup.subprocess,'run',timeout)
    with pytest.raises(Error) as error:
        cuda_setup.execute(['uv','pip','sync'],tmp_path/'log',{},timeout=10)
    assert error.value.code=='cuda_setup_timeout'


def test_runtime_lock_covers_each_downloadable_package_exactly():
    manifest=loadjson(cuda_setup.ASSETS)
    assert manifest['python']=='3.12.16' and manifest['minimum_glibc']=='2.28'
    specs={line for p in [cuda_setup.LOCK,cuda_setup.SOURCE_LOCK]
           for line in p.read_text().splitlines() if line and not line.startswith('#')}
    expected={f"{row['name']}=={row['version']} --hash=sha256:{row['sha256']}"
              for row in manifest['files']}
    assert specs==expected and len(specs)==109
    assert manifest['payload_bytes']==sum(row['bytes'] for row in manifest['files'])
    assert [row['name'] for row in manifest['files'] if row['kind']=='source']==['sox']
    assert all(row['url'].startswith('https://') and Path(row['filename']).name==row['filename']
               for row in manifest['files'])

