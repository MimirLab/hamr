from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest

from audiobook import backend, cli, cuda_setup, cuda_speech, hardware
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
    monkeypatch.setattr(cuda_setup.shutil,'disk_usage',lambda _:SimpleNamespace(free=1024**4))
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
        controls={k:environment[k] for k in ('UV_CACHE_DIR','TMPDIR','CUDA_VISIBLE_DEVICES')
                  if k in environment}
        calls.append(('command',list(map(str,command)),controls))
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
        if cuda_setup.PROBE in command:
            assert environment['CUDA_VISIBLE_DEVICES']==''
    calls.clear()
    assert cuda_setup.provision(store)==root
    assert not any(c[0]=='download' for c in calls)
    assert not any(c[0]=='command' and 'venv' in c[1] for c in calls)
    assert len([c for c in calls if c[0]=='command'])==2
    assert (store.root/'settings.json').read_bytes()==original


def test_new_installation_checks_disk_budget_before_mutating_assets(installation,monkeypatch):
    store,original,calls=installation
    monkeypatch.setattr(cuda_setup.shutil,'disk_usage',lambda _:SimpleNamespace(free=2*1024**3))
    with pytest.raises(Error) as error:
        cuda_setup.provision(store)
    assert error.value.code=='disk_space'
    assert not calls
    assert (store.root/'settings.json').read_bytes()==original
    assert not list((store.root/'assets').rglob('cuda-assets-ready.json'))


def test_failed_dependency_probe_never_marks_assets_ready_or_changes_engine(installation,monkeypatch):
    store,original,calls=installation
    execute=cuda_setup.execute
    def fail_probe(command,*args,**kwargs):
        if cuda_setup.PROBE in command:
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


def test_ready_environment_reuse_does_not_require_another_installations_disk_budget(installation,monkeypatch):
    store,_,calls=installation
    root=cuda_setup.provision(store)
    monkeypatch.setattr(cuda_setup.shutil,'disk_usage',lambda _:SimpleNamespace(free=2*1024**3))
    calls.clear()
    assert cuda_setup.provision(store)==root
    assert not any(c[0]=='command' and 'venv' in c[1] for c in calls)


def test_failed_reuse_validation_clears_the_ready_marker_and_next_setup_rebuilds(installation,monkeypatch):
    store,original,calls=installation
    root=cuda_setup.provision(store);execute=cuda_setup.execute
    def changed(command,*args,**kwargs):
        if cuda_setup.PROBE in command:
            raise Error('cuda_setup_failed','Pinned inventory changed')
        return execute(command,*args,**kwargs)
    monkeypatch.setattr(cuda_setup,'execute',changed)
    with pytest.raises(Error,match='Pinned inventory'):
        cuda_setup.provision(store)
    assert not (root/'cuda-assets-ready.json').exists()
    assert (store.root/'settings.json').read_bytes()==original
    calls.clear();monkeypatch.setattr(cuda_setup,'execute',execute)
    assert cuda_setup.provision(store)==root
    assert any(c[0]=='command' and 'venv' in c[1] for c in calls)
    assert not any(c[0]=='download' for c in calls)
    assert (root/'cuda-assets-ready.json').exists()


def test_dependency_probe_rejects_an_unpinned_inventory_before_cuda_imports():
    result=subprocess.run([sys.executable,'-I','-c',cuda_setup.PROBE,'{}'],capture_output=True,text=True,timeout=30)
    assert result.returncode and 'Pinned CUDA package inventory changed.' in result.stderr


@pytest.mark.parametrize('verified',[True,False])
@pytest.mark.parametrize('automatic',[True,False])
def test_managed_profile_uses_the_existing_speech_verification_and_activation_gate(tmp_path,monkeypatch,capsys,verified,automatic):
    root=tmp_path/'ordinary setup';cache=tmp_path/'cached assets';stage=tmp_path/'managed CUDA'
    with closing(Store(root).db):
        writejson(root/'settings.json',{'profile':'previous engine'})
    original=(root/'settings.json').read_bytes();events=[]
    monkeypatch.setattr(cuda_speech,'require_host',lambda:events.append('host'))
    def provision(store,progress,selected_cache):
        assert store.root==root and selected_cache==cache
        assert (root/'settings.json').read_bytes()==original
        events.append('assets');return stage
    monkeypatch.setattr(cuda_setup,'provision',provision)
    monkeypatch.setattr(cuda_speech,'local_identity',lambda directory:{
        'profile':cuda_speech.PROFILE,'adapter':cuda_speech.ADAPTER,'model':str(stage/'official-weights')})
    class Trial:
        def __init__(self,store,identity):self.health={'actual_device':cuda_speech.DEVICE}
        def __enter__(self):events.append('opened');return self
        def __exit__(self,*args):events.append('closed')
        def speech(self,text):
            assert (root/'settings.json').read_bytes()==original
            return b'pcm',{'actual_device':cuda_speech.DEVICE,'request':{'transport':cuda_speech.ADAPTER},
                           'completion':{'request_and_pcm_verified':verified}}
    monkeypatch.setattr(backend,'Engine',Trial)
    if automatic:
        host={'system':'Linux','arch':'x86_64','cpu_avx2':False,'ram_available_bytes':24*hardware.GIB,
              'gpus':[{'name':'NVIDIA GeForce RTX 5090','available_vram_bytes':32*hardware.GIB}],
              'vulkan':{'status':'unavailable','loader_found':False,'reason':'fixture'}}
        monkeypatch.setattr(cli,'doctor',lambda _:hardware.advise(host,loadjson(backend.CATALOG)))
    selection=['--auto'] if automatic else ['--profile',cuda_speech.PROFILE]
    status=cli.main(['--home',str(root),'setup',*selection,
                     '--cache',str(cache),'--engine-only','--json'])
    result=json.loads(capsys.readouterr().out)
    assert events==['host','assets','opened','closed']
    if verified:
        assert status==0 and loadjson(root/'settings.json')==result['identity']
    else:
        assert status==2 and result['error']['code']=='device_unverified'
        assert (root/'settings.json').read_bytes()==original


def test_managed_profile_rejects_current_gpu_memory_pressure_before_acquisition(tmp_path,monkeypatch):
    def busy():raise Error('insufficient_memory','Not enough free VRAM')
    monkeypatch.setattr(cuda_speech,'require_host',busy)
    monkeypatch.setattr(cuda_setup,'provision',lambda *args:pytest.fail('Acquired assets before GPU admission'))
    with closing((store:=Store(tmp_path/'state')).db),pytest.raises(Error) as error:
        backend.setup(store,cuda_speech.PROFILE)
    assert error.value.code=='insufficient_memory'
    assert not (store.root/'settings.json').exists()


@pytest.mark.parametrize('changed',[{'runtime':'other'}, {'packages':['different weights']},
                                    {'settings':{'device':'cuda','parallel':2}}])
def test_managed_profile_requires_the_catalogs_exact_native_recipe(changed):
    row={'id':cuda_speech.PROFILE,'runtime':'official-cuda','packages':['official'],
         'settings':{'device':'cuda','parallel':1},**changed}
    with pytest.raises(Error) as error:
        backend.setup_profile(cuda_speech.PROFILE,{'profiles':[row]})
    assert error.value.code=='unsupported_profile'


@pytest.mark.parametrize('free,expected',[(32,'likely'),(26,'insufficient_memory'),(None,'tentative')])
def test_cuda_advice_uses_its_device_and_memory_without_a_vulkan_requirement(free,expected):
    catalog=loadjson(backend.CATALOG)
    host={'system':'Linux','arch':'x86_64','cpu_avx2':False,'ram_available_bytes':24*hardware.GIB,
          'gpus':[{'name':'NVIDIA GeForce RTX 5090','available_vram_bytes':None if free is None else free*hardware.GIB}],
          'vulkan':{'status':'unavailable','loader_found':False,'reason':'fixture'}}
    advice=hardware.advise(host,catalog)
    row=next(r for r in advice['profiles'] if r['id']==cuda_speech.PROFILE)
    assert row['implemented'] and row['compatibility']==expected
    assert row['precision']=='BF16' and row['settings']=={'device':'cuda','parallel':1}
    recommendation=advice['recommended_profile']
    if expected=='likely':
        assert recommendation['profile']==cuda_speech.PROFILE and recommendation['automatic_eligible']
    else:
        assert recommendation is None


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
