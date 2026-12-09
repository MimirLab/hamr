import json
from pathlib import Path

import pytest

from audiobook import hardware, cli
from audiobook.core import Store


def catalog():
    return json.loads((Path(__file__).parents[1] / 'src/audiobook/catalog.json').read_text())


def host(free=15, ram=24, vulkan='available', system='Linux', arch='x86_64', avx=True):
    return {'system': system, 'arch': arch, 'cpu_avx2': avx,
            'gpus': [{'name': 'A test GPU', 'available_vram_bytes': None if free is None else free*hardware.GIB, 'memory_kind': 'dedicated'}],
            'ram_available_bytes': ram*hardware.GIB, 'vulkan': {'status': vulkan, 'reason': 'fixture'}}


@pytest.mark.parametrize('free,expected', [(15,'vulkan-f16'), (7,'vulkan-q8'), (5,'vulkan-q6'), (3.5,'vulkan-q4'), (1,'cpu-q8')])
def test_starting_choice_uses_free_memory_and_headroom(free, expected):
    result = hardware.advise(host(free=free), catalog())
    recommendation = result['recommended_profile']
    assert recommendation['profile'] == expected
    assert recommendation['reasons'] and recommendation['uncertainty']
    assert recommendation['command'] == 'hamr setup --profile ' + expected


def test_unknown_memory_starts_small_and_does_not_claim_compatibility():
    result = hardware.advise(host(free=None, vulkan='unknown'), catalog())
    assert result['recommended_profile']['profile'] == 'vulkan-q4'
    assert result['recommended_profile']['confidence'] == 'tentative'
    assert result['uncertainties']


@pytest.mark.parametrize('ram,expected', [(24,'cpu-q8'), (11,'cpu-q6'), (10,'cpu-q4')])
def test_software_vulkan_or_missing_driver_offers_cpu(ram, expected):
    data = host(ram=ram, vulkan='unavailable');data['gpus'] = []
    result = hardware.advise(data, catalog())
    assert result['recommended_profile']['profile'] == expected
    assert not result['recommended_profile']['automatic_eligible']
    assert all(p['compatibility']=='unavailable' for p in result['profiles'] if p['implemented'] and p['id'].startswith('vulkan-'))


def test_cpu_q6_timing_evidence_stays_on_the_tested_platform():
    data = host(ram=11, vulkan='unavailable', system='Windows')
    data['gpus'] = []
    result = hardware.advise(data, catalog())
    assert result['recommended_profile']['profile'] == 'cpu-q4'
    q6 = next(row for row in result['profiles'] if row['id']=='cpu-q6')
    assert q6['testing_status']=='implemented_experimental' and q6['testing_evidence'] is None


def test_missing_linked_loader_does_not_suggest_cpu_will_fix_it():
    data=host(vulkan='unavailable'); data['vulkan']['loader_found']=False
    result=hardware.advise(data,catalog())
    assert result['recommended_profile'] is None
    assert all(p['compatibility']=='unavailable' and 'loader library' in p['reasons'][0] for p in result['profiles'] if p['implemented'] and p['runtime']=='hoppou')


def test_no_identified_gpu_with_unknown_probe_prefers_cpu():
    data = host(vulkan='unknown'); data['gpus'] = []
    assert hardware.advise(data, catalog())['recommended_profile']['profile'] == 'cpu-q8'


def test_shared_memory_starts_small_and_explains_uncertainty():
    data = host(); data['gpus'][0]['memory_kind'] = 'shared'
    result = hardware.advise(data, catalog())
    assert result['recommended_profile']['profile'] == 'vulkan-q4'
    assert any('shared' in message for message in result['uncertainties'])


def test_only_vulkan_capable_gpu_memory_counts_toward_recommendation():
    data = host(free=7)
    data['gpus'][0]['vulkan_device'] = True
    data['gpus'].append({'name': 'Large unsupported GPU', 'available_vram_bytes': 20*hardware.GIB})
    result = hardware.advise(data, catalog())
    assert result['recommended_profile']['profile'] == 'vulkan-q8'
    assert result['recommended_profile']['confidence'] == 'tentative'


def cuda_host(**changes):
    data=host(free=32)
    data['gpus'][0]['name']='NVIDIA GeForce RTX 5090'
    return {**data,**changes}


@pytest.mark.parametrize('visible',[None,'0'])
def test_supported_native_cuda_precedes_vulkan_without_changing_its_recipe(visible):
    data=cuda_host(cuda_visible_devices=visible)
    # Exact admission boundaries: not the old, smaller Vulkan working set.
    data['gpus'][0]['available_vram_bytes']=27*hardware.GIB
    data['ram_available_bytes']=20*hardware.GIB
    result=hardware.advise(data,catalog())
    recommendation=result['recommended_profile']
    assert recommendation['profile']=='cuda-bf16-fast-decode'
    assert recommendation['automatic_eligible'] and recommendation['confidence']=='moderate'
    assert recommendation['testing_status']=='locally_tested'
    row=next(row for row in result['profiles'] if row['id']==recommendation['profile'])
    assert row['settings']=={'device':'cuda','parallel':1} and row['precision']=='BF16'
    assert 'better sound' in recommendation['quality_basis']


@pytest.mark.parametrize('change',[
    {'free':26}, {'free':None}, {'ram':19}, {'ram':None},
    {'system':'Windows'}, {'arch':'aarch64'}, {'name':'NVIDIA GeForce RTX 4090'},
    {'mask':''}, {'mask':'-1'}, {'mask':'1'}, {'mask':'GPU-unverified'},
    {'memory_kind':'shared'}, {'second_gpu':True},
])
def test_cuda_uncertain_fit_or_device_mapping_keeps_existing_choices(change):
    data=cuda_host();gpu=data['gpus'][0]
    if 'free' in change:gpu['available_vram_bytes']=None if change['free'] is None else change['free']*hardware.GIB
    if 'ram' in change:data['ram_available_bytes']=None if change['ram'] is None else change['ram']*hardware.GIB
    for name in ('system','arch'):
        if name in change:data[name]=change[name]
    for name in ('name','memory_kind'):
        if name in change:gpu[name]=change[name]
    if 'mask' in change:data['cuda_visible_devices']=change['mask']
    if change.get('second_gpu'):data['gpus'].append({'name':'Another GPU','available_vram_bytes':hardware.GIB})
    result=hardware.advise(data,catalog())
    recommendation=result['recommended_profile']
    assert recommendation is None or recommendation['profile'].startswith(('vulkan-','cpu-'))


def test_cuda_mask_is_read_without_importing_or_loading_cuda(tmp_path,monkeypatch):
    monkeypatch.setenv('CUDA_VISIBLE_DEVICES','-1')
    monkeypatch.setattr(hardware.platform,'system',lambda:'Linux')
    monkeypatch.setattr(hardware.platform,'machine',lambda:'x86_64')
    monkeypatch.setattr(hardware.shutil,'which',lambda _:None)
    calls=[]
    def command(args):
        calls.append(args)
        return 1,'','unavailable'
    observed=hardware.inspect_host(sysroot=tmp_path/'sys',procroot=tmp_path,command=command)
    assert observed['cuda_visible_devices']=='-1'
    assert calls==[[hardware.sys.executable,'-m','audiobook.vulkan_probe']]


def test_guided_cuda_choice_describes_the_full_model(tmp_path,monkeypatch,capsys):
    data=cuda_host();result={'hardware':data,**hardware.advise(data,catalog()),'issues':[]}
    monkeypatch.setattr(cli,'doctor',lambda _:result)
    monkeypatch.setattr(cli.sys.stdin,'isatty',lambda:True)
    monkeypatch.setattr('builtins.input',lambda _: '')
    assert cli.choose_backend(Store(tmp_path/'state'),False)=='cuda-bf16-fast-decode'
    printed=capsys.readouterr().out
    assert 'Full model, using your graphics device' in printed and 'Compact model' not in printed


@pytest.mark.parametrize('change', [{'system':'Darwin','arch':'arm64'}, {'avx':False}, {'ram':1,'free':0}])
def test_unsupported_host_or_insufficient_memory_has_no_false_suggestion(change):
    result = hardware.advise(host(**change), catalog())
    assert result['recommended_profile'] is None


def test_doctor_applies_the_tightest_cgroup_memory_headroom(tmp_path,monkeypatch):
    monkeypatch.setattr(hardware.platform,'system',lambda:'Linux')
    monkeypatch.setattr(hardware.platform,'machine',lambda:'x86_64')
    monkeypatch.setattr(hardware.shutil,'which',lambda _:None)
    proc,sys=tmp_path/'proc',tmp_path/'sys'
    (proc/'self').mkdir(parents=True)
    (proc/'self/cgroup').write_text('0::/parent/child\n')
    (proc/'meminfo').write_text('MemTotal: 67108864 kB\nMemAvailable: 33554432 kB\n')
    (proc/'cpuinfo').write_text('flags: avx2\n')
    parent=sys/'fs/cgroup/parent'
    child=parent/'child'
    child.mkdir(parents=True)
    for folder,limit,used in ((parent,hardware.GIB*2,hardware.GIB),(child,'max',0)):
        (folder/'memory.max').write_text(str(limit))
        (folder/'memory.current').write_text(str(used))
    observed=hardware.inspect_host(sys,proc,command=lambda args:(1,'','fixture'))
    assert observed['host_ram_available_bytes']==32*hardware.GIB
    assert observed['ram_available_bytes']==hardware.GIB and observed['cgroup_ram_limited']
    assert hardware.advise(observed,catalog())['recommended_profile'] is None


@pytest.mark.parametrize(('reserved','host_budget','expected'),[(0,20,6),(5,20,3),(0,4,4),('max',20,1)])
def test_linux_fit_credits_only_clean_inactive_disk_cache(tmp_path,reserved,host_budget,expected):
    gib = hardware.GIB
    proc,sys = tmp_path/'proc',tmp_path/'sys'
    (proc/'self').mkdir(parents=True)
    (proc/'self/cgroup').write_text('0::/parent/child\n')
    parent = sys/'fs/cgroup/parent'
    child = parent/'child'
    child.mkdir(parents=True)
    # The child has more usable room than its ancestor. Active data, shared
    # memory and uncommitted writes still count under the ancestor's cap.
    for folder,limit,used in ((parent,8,7),(child,9,3)):
        (folder/'memory.max').write_text(str(limit*gib))
        (folder/'memory.current').write_text(str(used*gib))
    fields = {'file':7,'shmem':1,'inactive_file':6,'file_dirty':1,'file_writeback':0}
    (parent/'memory.stat').write_text(''.join(f'{key} {value*gib}\n' for key,value in fields.items()))
    (parent/'memory.min').write_text('max' if reserved=='max' else str(reserved*gib))
    assert hardware.effective_ram(host_budget*gib,sys,proc)==expected*gib


def test_every_model_has_cpu_and_vulkan_choices_with_bound_download_sizes():
    records = catalog()
    rows = hardware.profile_catalog(records,{'system':'Linux','arch':'x86_64'})
    mapping = {r['id']: r for r in rows}
    runtime = records['runtimes']['hoppou']
    timed, previous = runtime['profile_archives']['linux_x86_64']
    timed_profiles = {'vulkan-f16','vulkan-q8','cpu-q8'}
    assert set(timed['profiles'])==timed_profiles|{'cpu-q6'}
    assert timed['quote_guidance']==timed['narration_conditioning']==1
    assert set(previous['profiles'])==timed_profiles and previous['sha256']!=timed['sha256']
    terms = next(f['bytes'] for f in records['packages']['official']['files'] if f['path']=='LICENSE')
    assert sum(r['implemented'] for r in rows if r['runtime']=='hoppou') == 9
    assert mapping['cuda-bf16-fast-decode']['implemented']
    for variant in ('f16','q8','q6','q4'):
        gpu, cpu = mapping['vulkan-'+variant],mapping['cpu-'+variant]
        assert gpu['implemented'] and cpu['implemented']
        for row in (gpu,cpu):
            model = records['packages'][row['packages'][0]]['payload_bytes']
            asset = timed if row['id'] in timed['profiles'] else runtime['linux_x86_64']
            assert row['download_bytes']==model+asset['bytes']+terms
            assert row['download_bytes']>2*hardware.GIB
    assert not mapping['cuda-bf16-eager']['implemented']
    assert mapping['vulkan-f16']['testing_status'] == 'locally_tested'
    assert mapping['vulkan-q6']['testing_status'] == 'implemented_experimental'
    assert mapping['cpu-q6']['testing_status'] == 'short_control_tested'
    assert mapping['vulkan-q8-cpu-text-encoder']['settings']['parallel'] == 1


def test_builtin_probe_is_bounded_and_does_not_need_vulkaninfo(tmp_path, monkeypatch):
    monkeypatch.setattr(hardware.shutil, 'which', lambda _: None)
    (tmp_path/'meminfo').write_text('MemTotal: 33554432 kB\nMemAvailable: 16777216 kB\n')
    (tmp_path/'cpuinfo').write_text('flags : avx avx2 sse\n')
    calls = []
    def command(args):
        calls.append(args)
        return 0,json.dumps({'status':'available','devices':[{'name':'Test discrete GPU','type':'DISCRETE_GPU','vendor_id':0x10de,'device_id':1,'vram_bytes':8*hardware.GIB,'available_budget_bytes':7*hardware.GIB}], 'reason':'inventory','gpu_work_submitted':False}),''
    data = hardware.inspect_host(sysroot=tmp_path/'sys', procroot=tmp_path, command=command)
    assert calls[0][-1] == 'audiobook.vulkan_probe'
    assert data['vulkan']['status'] == 'available'
    assert data['gpus'][0]['available_vram_bytes'] == 7*hardware.GIB
    assert data['gpus'][0]['memory_measurement'] == 'driver_budget'
    assert data['cpu_avx2'] is True


def test_failed_inventory_stays_unknown(tmp_path, monkeypatch):
    monkeypatch.setattr(hardware.shutil,'which',lambda _:None)
    data = hardware.inspect_host(sysroot=tmp_path,procroot=tmp_path,command=lambda _: (None,'','TimeoutExpired'))
    assert data['vulkan']['status'] == 'unknown'


def test_nvidia_memory_is_available_without_amd_specific_sysfs(tmp_path, monkeypatch):
    monkeypatch.setattr(hardware.shutil,'which',lambda name:'/bin/tool' if name=='nvidia-smi' else None)
    def command(args):
        if args[0]=='nvidia-smi':return 0,'00000000:01:00.0, A test NVIDIA GPU, 8192, 7168\n',''
        return 0,json.dumps({'status':'unknown'}),''
    data=hardware.inspect_host(sysroot=tmp_path,procroot=tmp_path,command=command)
    assert data['gpus'][0]['vendor']=='NVIDIA'
    assert data['gpus'][0]['available_vram_bytes']==7*hardware.GIB


def test_guided_selection_uses_suggestion_only_after_user_choice(tmp_path, monkeypatch, capsys):
    data=host();advice=hardware.advise(data,catalog())
    result={'hardware':data,**advice,'issues':[]}
    monkeypatch.setattr(cli,'doctor',lambda _:result)
    monkeypatch.setattr(cli.sys.stdin,'isatty',lambda:True)
    monkeypatch.setattr('builtins.input',lambda _: '')
    assert cli.choose_backend(Store(tmp_path/'state'),False)=='vulkan-f16'
    assert 'Suggested starting choice' in capsys.readouterr().out


def test_headless_setup_requires_explicit_selection(tmp_path, capsys):
    assert cli.main(['--home',str(tmp_path/'state'),'setup','--json'])==2
    assert json.loads(capsys.readouterr().out)['error']['code']=='profile_required'


def test_guided_choice_retries_typo_then_cancels_without_assets(tmp_path, monkeypatch, capsys):
    from audiobook.core import Error
    data=host();advice=hardware.advise(data,catalog())
    monkeypatch.setattr(cli,'doctor',lambda _:{'hardware':data,**advice,'issues':[]})
    monkeypatch.setattr(cli.sys.stdin,'isatty',lambda:True)
    answers=iter(['a typo','q'])
    monkeypatch.setattr('builtins.input',lambda _:next(answers))
    store=Store(tmp_path/'state')
    with pytest.raises(Error) as failure:cli.choose_backend(store,False)
    assert failure.value.code=='setup_cancelled'
    assert list((store.root/'assets').iterdir())==[]
    assert 'Press Enter to install' in capsys.readouterr().out
@pytest.mark.parametrize(('available','profile'),[(512*1024**2,'whisper'),(8*1024**3,'fluid-int8')])
def test_speech_diagnostic_advice_uses_current_cpu_ram(tmp_path,monkeypatch,available,profile):
    from types import SimpleNamespace
    from audiobook import asr_fluid

    monkeypatch.setattr(asr_fluid.shutil,'disk_usage',lambda path:SimpleNamespace(free=3*1024**3))
    advisory=asr_fluid.advice(SimpleNamespace(root=tmp_path),
                            {'system':'Linux','arch':'x86_64','ram_available_bytes':available})
    assert advisory['recommended']==profile
    assert advisory['download_bytes']==800847271
    assert not (tmp_path/asr_fluid.RECORD).exists()


def test_fluid_rechecks_changed_model_bytes_before_reusing_an_observer(tmp_path,monkeypatch):
    import os
    from audiobook import asr_fluid
    from audiobook.core import Error, digest, filehash, writejson

    model = tmp_path/'model'
    model.mkdir()
    weights = model/'weights'
    weights.write_bytes(b'good')
    manifest = tmp_path/'assets.json'
    writejson(manifest,{'files':[{'path':weights.name,'bytes':4,'sha256':digest(b'good')}]})
    monkeypatch.setattr(asr_fluid,'ASSETS',manifest)
    monkeypatch.setattr(asr_fluid,'observer_identity',lambda:('ffmpeg','fixture'))
    hashed = []

    def count_hash(path):
        hashed.append(path)
        return filehash(path)

    monkeypatch.setattr(asr_fluid,'filehash',count_hash)
    recipe = asr_fluid.Recipe('python',str(model))
    expected = recipe.identity()
    assert recipe.identity()==expected
    assert hashed==[weights]

    previous = weights.stat()
    weights.write_bytes(b'evil')
    os.utime(weights,ns=(previous.st_atime_ns,previous.st_mtime_ns))
    with pytest.raises(Error) as failure:
        recipe.identity()
    assert failure.value.code=='asr_diagnostic_integrity'
    assert hashed==[weights,weights]

    replacement = model/'new-weights'
    replacement.write_bytes(b'good')
    replacement.replace(weights)
    assert recipe.identity()==expected
    assert hashed==[weights,weights,weights]


@pytest.mark.parametrize(('available','system','requested','active','recommended'),[
    (2,'Linux','auto','whisper','whisper'),
    (8,'Linux','auto','fluid-int8','fluid-int8'),
    (8,'Linux','whisper','whisper','fluid-int8'),
    (2,'Linux','fluid-int8',None,'whisper'),
    (12,'Windows','auto','whisper','whisper'),
])
def test_required_speech_verifier_uses_available_stage_memory(tmp_path,monkeypatch,available,system,requested,active,recommended):
    from types import SimpleNamespace
    from audiobook import asr_fluid, checks_setup
    from audiobook.core import filehash
    import sys

    saved={'requested_profile':requested,'fluid':{'profile':'fluid-int8','lock_sha256':filehash(asr_fluid.LOCK),
                                                  'model':str(tmp_path),'python':sys.executable}}
    monkeypatch.setattr(checks_setup,'configured',lambda store:saved)
    monkeypatch.setattr(asr_fluid.shutil,'disk_usage',lambda path:SimpleNamespace(free=3*1024**3))
    host={'system':system,'arch':'x86_64','ram_available_bytes':available*1024**3}
    result=checks_setup.speech_advice(SimpleNamespace(root=tmp_path),host)
    assert (result['active'],result['recommended'])==(active,recommended)
