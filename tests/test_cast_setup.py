from contextlib import nullcontext
import json
from types import SimpleNamespace

import numpy as np
import pytest

from audiobook import cast_profiles, cast_setup, cli, embedding_setup, hardware
from audiobook.core import Error, Store, digest, key, writejson
from audiobook.local_text import LocalTextRuntime, buffer_report


def cpu_host(available):
    return {'system':'Linux','arch':'x86_64','cpu_avx2':True,'cpu_count':8,'gpus':[],
            'ram_available_bytes':available,'ram_total_bytes':4*hardware.GIB,
            'vulkan':{'status':'unavailable'}}


def test_small_host_gets_a_ternary_cpu_candidate(tmp_path):
    store = Store(tmp_path/'state')
    data = cpu_host(5*hardware.GIB//2)
    advice = cast_setup.advise(store,data,2001)
    candidate = advice['recommended']
    assert candidate['profile']=='bonsai-2b-cpu'
    assert candidate['requested_context']==2001 and candidate['context']==2048
    assert all(pin['sha256'] for pin in cast_profiles.files(candidate))
    assert not advice['ready'] and not list((store.root/'assets').iterdir())
    automatic = cast_setup.advise(store,data)['recommended']
    assert automatic['model']=='Ternary Bonsai 2 2B'
    assert automatic['context']==32768 and automatic['context_selection']=='automatic'


def test_shared_device_counts_both_allocations_against_one_pool():
    data = cpu_host(2*hardware.GIB)
    budget = {'estimated_host_bytes':hardware.GIB,'estimated_device_bytes':hardware.GIB}
    gpu = {'memory_kind':'shared','available_vram_bytes':2*hardware.GIB,'name':'test integrated GPU'}
    assert 'system memory' in cast_profiles.fit(data,gpu,budget)
    assert cast_profiles.fit(data,{**gpu,'memory_kind':'dedicated'},budget) is None


def embedding_host():
    gpu = {'name':'AMD card','pci_bus':'0000:0a:00.0','memory_kind':'dedicated',
           'available_vram_bytes':8*hardware.GIB,'vulkan_device':True,'rocm_kfd_access':True}
    return {**cpu_host(8*hardware.GIB),'ram_total_bytes':16*hardware.GIB,
            'gpus':[gpu],'vulkan':{'status':'available'}}


def test_embedding_recommendation_prefers_the_same_encoder_on_supported_hardware(tmp_path,monkeypatch):
    store = Store(tmp_path/'state')
    monkeypatch.setattr(embedding_setup.shutil,'disk_usage',lambda _:SimpleNamespace(free=40*hardware.GIB))
    host = embedding_host()
    result = embedding_setup.advise(store,host)
    assert result['recommended']=='harrier270_q8-rocm'
    assert result['profiles']['harrier270_q8-rocm']['target']==result['profiles']['harrier270_q8']['target']
    host['gpus'][0]['rocm_kfd_access'] = False
    assert embedding_setup.advise(store,host)['recommended']=='harrier270_q8-vulkan'
    host['gpus'][0]['available_vram_bytes'] = 128*cast_profiles.MIB
    assert embedding_setup.advise(store,host)['recommended']=='harrier270_q8'
    assert embedding_setup.advise(store,cpu_host(3*hardware.GIB))['recommended']=='harrier270_q8'


def test_embedding_setup_rejects_gpu_checks_and_uses_the_same_cpu_encoder(tmp_path,monkeypatch):
    store = Store(tmp_path/'state')
    monkeypatch.setattr(embedding_setup,'inspect_host',embedding_host)
    monkeypatch.setattr(embedding_setup.shutil,'disk_usage',lambda _:SimpleNamespace(free=40*hardware.GIB))
    monkeypatch.setattr(embedding_setup,'remaining_bytes',lambda *args:0)
    monkeypatch.setattr(embedding_setup,'get_asset',lambda store,pin,cache,progress:tmp_path/pin['path'])
    monkeypatch.setattr(embedding_setup,'check_archive',lambda *args:None)
    monkeypatch.setattr(embedding_setup,'verified_runtime',lambda *args,**kwargs:(tmp_path,tmp_path/'llama-server'))
    monkeypatch.setattr(embedding_setup,'runtime_tree',lambda _:[])
    tried = []
    def device(row,executable):
        tried.append(row['profile'])
        if row['backend']!='cpu':
            raise Error('cast_device','The selected accelerator could not be verified.')
        assert embedding_setup.active(store) is None
        return None
    runtime = SimpleNamespace(placement={'device':'CPU'},allocation={},process=SimpleNamespace(pid=-1))
    monkeypatch.setattr(embedding_setup,'device_name',device)
    monkeypatch.setattr(embedding_setup,'LocalTextRuntime',lambda *args:nullcontext(runtime))
    monkeypatch.setattr(embedding_setup,'embed',lambda *args,**kwargs:(np.eye(2),{}))
    result = embedding_setup.provision(store,None)
    assert tried==['harrier270_q8-rocm','harrier270_q8-vulkan','harrier270_q8']
    assert result['identity']['profile']=='harrier270_q8'
    assert result['measurement']['ranks']==[0,1] and embedding_setup.active(store)==result


def test_backend_preference_uses_exact_measured_device_driver_and_context(tmp_path,monkeypatch):
    store = Store(tmp_path/'state')
    monkeypatch.setattr(cast_profiles.shutil,'disk_usage',lambda _:SimpleNamespace(free=40*hardware.GIB))
    gpu = {'name':'RX 6800 XT','vendor':'AMD','driver':'amdgpu','pci_id':'0x73bf',
           'pci_bus':'0000:0a:00.0','memory_kind':'dedicated','available_vram_bytes':15*hardware.GIB,
           'vulkan_device':True,'vulkan_driver':109060100,'rocm_kfd_access':True}
    host = {**cpu_host(14*hardware.GIB),'ram_total_bytes':16*hardware.GIB,
            'gpus':[gpu],'vulkan':{'status':'available'}}
    matched = cast_setup.advise(store,host,8192)
    assert matched['recommended']['profile']=='bonsai-27b-rocm'
    assert matched['recommended']['comparison']['correct']==8
    automatic = cast_setup.advise(store,host)['recommended']
    assert automatic['profile']=='bonsai-27b-rocm' and automatic['context']==65536
    assert 'comparison' not in automatic
    wide = cast_setup.advise(store,host,100000)
    compressed = next(row for row in wide['profiles'] if row['profile']=='bonsai-27b-rocm-bee-k2v3')
    assert compressed['context']==100096 and compressed['microbatch']==8
    assert not compressed['auto_eligible'] and compressed['cache_value']=='kvarn3'
    assert compressed['memory']['kv_bytes']<2*hardware.GIB
    assert cast_setup.advise(store,host,16384)['recommended']['profile']=='bonsai-27b-vulkan'
    gpu['vulkan_driver']+=1
    assert cast_setup.advise(store,host,8192)['recommended']['profile']=='bonsai-27b-vulkan'


def test_vulkan_inventory_matches_identical_cards_by_pci_address(tmp_path,monkeypatch):
    monkeypatch.setattr(hardware.platform,'system',lambda:'Linux')
    monkeypatch.setattr(hardware.shutil,'which',lambda _:None)
    sysroot = tmp_path/'sys'
    cards = sysroot/'class/drm'
    for index,bus in enumerate(('0000:01:00.0','0000:09:00.0')):
        card = cards/f'card{index}'
        card.mkdir(parents=True)
        device = sysroot/'devices'/bus
        device.mkdir(parents=True)
        (card/'device').symlink_to(device,target_is_directory=True)
        (device/'vendor').write_text('0x1002')
        (device/'device').write_text('0x73bf')
        (device/'mem_info_vram_total').write_text(str(16*hardware.GIB))
        (device/'mem_info_vram_used').write_text(str(index*hardware.GIB))
    rows = [{'name':'Identical AMD card','type':'DISCRETE_GPU','vendor_id':0x1002,'device_id':0x73bf,
             'pci_bus':bus,'device_uuid':uuid} for bus,uuid in
            [('0000:09:00.0','uuid-nine'),('0000:01:00.0','uuid-one')]]
    probe = json.dumps({'status':'available','devices':rows})
    observed = hardware.inspect_host(sysroot=sysroot,procroot=tmp_path,command=lambda args:(0,probe,''))
    by_pci = {gpu['pci_bus']:gpu for gpu in observed['gpus']}
    assert len(by_pci)==2
    assert by_pci['0000:01:00.0']['vulkan_device_uuid']=='uuid-one'
    assert by_pci['0000:09:00.0']['available_vram_bytes']==15*hardware.GIB
    assert by_pci['0000:09:00.0']['vulkan_index']==0


def test_unavailable_or_failed_profile_preserves_previous_activation(tmp_path,monkeypatch):
    store = Store(tmp_path/'state')
    previous = {'identity':{'profile':'known'},'recipe':{}}
    target = store.root/cast_setup.SETTINGS
    writejson(target,{'schema_version':1,'qualification':previous,'fingerprint':key(previous)})
    original = target.read_bytes()
    monkeypatch.setattr(cast_setup,'inspect_host',lambda:cpu_host(4*hardware.GIB))
    def fail(*args):
        raise Error('cast_control','The control failed.')
    monkeypatch.setattr(cast_setup,'configure',fail)
    with pytest.raises(Error) as exc:
        cast_setup.provision(store,None,profile='bonsai-4b-cpu')
    assert exc.value.code=='cast_control' and target.read_bytes()==original
    assert cast_setup.active(store)==previous


def test_automatic_setup_records_rejected_profile_before_activating_next(tmp_path,monkeypatch):
    store = Store(tmp_path/'state')
    options = [{'profile':name,'fits':True,'auto_eligible':True} for name in ('first','next')]
    monkeypatch.setattr(cast_setup,'inspect_host',lambda:cpu_host(hardware.GIB))
    monkeypatch.setattr(cast_setup,'candidates',lambda *args:options)

    def configure(store,row,cache,progress):
        if row['profile']=='first':
            raise Error('local_text_placement','Physical device verification failed.')
        assert not (store.root/cast_setup.SETTINGS).exists()
        return {'identity':{'profile':row['profile']},'recipe':{},'measurement':{'decision_seconds':.5}}

    monkeypatch.setattr(cast_setup,'configure',configure)
    result = cast_setup.provision(store,None)
    assert result['rejected'][0]['profile']=='first'
    assert cast_setup.active(store)['identity']['profile']=='next'


def test_verified_recipe_rejects_same_size_replaced_assets(tmp_path,monkeypatch):
    original = tmp_path/'work'
    relocated = tmp_path/'Project hamr'
    store = Store(original/'state')
    host = cpu_host(4*hardware.GIB)
    monkeypatch.setattr(cast_setup,'inspect_host',lambda:host)
    target = {'sha256':digest(b'gguf'), 'bytes':4, 'path':'model.gguf'}
    archive = {'sha256':'b'*64,'path':'runtime.tar.gz'}
    row = {'profile':'test-cpu','model_revision':'test','backend':'cpu','device':None,'pci_bus':None,
           'host_fingerprint':'host','context':2048,'cache_key':'f16','cache_value':'f16',
           'decoding':'ordinary','threads':4,'runtime':archive,'target':target,'draft':None,
           'memory':{'estimated_host_bytes':32,'estimated_device_bytes':0}}
    monkeypatch.setattr(cast_setup,'candidates',lambda *args:[row])
    model = cast_setup.owned_asset_directory(store,target)
    model.write_bytes(b'gguf')
    root = cast_setup.owned_asset_directory(store,archive).parent
    tree = root/'runtime'
    tree.mkdir()
    executable = tree/'llama-server'
    executable.write_bytes(b'executable')
    record = {'identity':cast_setup.identity(row),
              'recipe':{'executable':str(executable),'model':str(model),'draft':None},
              'runtime_tree_sha256':key(cast_setup.runtime_tree(tree))}
    writejson(store.root/cast_setup.SETTINGS,{'schema_version':1,'qualification':record,'fingerprint':key(record)})
    recipe, _ = cast_setup.verified_recipe(store)
    assert recipe.model==model and recipe.executable==executable
    embedding = {**row,'profile':'test-embedding','architecture':'test','pooling':'mean',
                 'dimensions':1,'run_reason':None}
    monkeypatch.setattr(embedding_setup,'inspect_host',lambda:host)
    monkeypatch.setattr(embedding_setup,'profiles',lambda *args:{'test-embedding':embedding})
    encoder = {'identity':embedding_setup.identity(embedding),'executable':str(executable),
               'runtime_tree_sha256':record['runtime_tree_sha256']}
    settings = (store.root/cast_setup.SETTINGS).read_bytes()
    store.db.close()
    original.rename(relocated)
    original.symlink_to(relocated,target_is_directory=True)

    for path in (original/'state',relocated/'state'):
        resumed = Store(path)
        assert cast_setup.installed_assets(resumed,record,row)
        text_recipe, _ = cast_setup.verified_recipe(resumed)
        embedding_recipe, _, _ = embedding_setup.verified_recipe(resumed,encoder)
        for recipe in (text_recipe,embedding_recipe):
            assert recipe.model==model.resolve() and recipe.executable==executable.resolve()
        assert (resumed.root/cast_setup.SETTINGS).read_bytes()==settings
        resumed.db.close()

    resumed = Store(original/'state')
    model.write_bytes(b'bad!')
    with pytest.raises(Error) as corrupted:
        cast_setup.verified_recipe(resumed)
    assert corrupted.value.code=='cast_analysis_integrity'
    with pytest.raises(Error) as corrupted_embedding:
        embedding_setup.verified_recipe(resumed,encoder)
    assert corrupted_embedding.value.code=='embedding_integrity'


def test_qualification_reports_structured_kvarn_body_and_tail():
    log = ('llama_kv_cache: size = 0.00 MiB, K (none): 0.00 MiB, V (none): 0.00 MiB\n'
           'llama_kv_cache_kvarn: type = kvarn_k2v3_g128, layers = 8, '
           'groups/stream = 16, streams = 1, KVarN = 27.53 MiB, equivalent F16 = 64.00 MiB')
    report = buffer_report(log)
    assert report['cache'][0]['key']=='none'
    assert report['structured_cache']==[
        {'key':'kvarn2','value':'kvarn3','group':128,'layers':8,
         'storage_mib':27.53,'equivalent_f16_mib':64.0}]


def test_native_long_context_tokenizer_keeps_the_complete_token_array(tmp_path):
    from contextlib import nullcontext

    total = 220000
    reply = b'{"tokens":[' + b','.join([b'12345']*total) + b']}'
    response = SimpleNamespace(headers={},raise_for_status=lambda:None,iter_raw=lambda:iter([reply]))
    runtime = LocalTextRuntime(SimpleNamespace(context=262144),tmp_path)
    runtime.client = SimpleNamespace(stream=lambda *a,**k:nullcontext(response))
    assert len(reply)>runtime.RESPONSE_BYTES
    assert len(runtime._post('/tokenize',{'content':'document'})['tokens'])==total
    with pytest.raises(ValueError,match='byte budget'):
        runtime._post('/v1/chat/completions',{})


def test_setup_main_keeps_cast_options_separate_from_synthesis(tmp_path,monkeypatch,capsys):
    home = tmp_path/'state'
    seen = []
    def add_runtime(store,progress,cache,profile,context):
        seen.append((profile,context))
        return {'qualification':{'identity':{'profile':profile}}}
    monkeypatch.setattr(cast_setup,'provision',add_runtime)
    def add_embeddings(store,progress,cache,profile):
        return {'identity':{'profile':profile or 'harrier270_q8'}}
    monkeypatch.setattr(embedding_setup,'provision',add_embeddings)
    assert cli.main(['--home',str(home),'setup','--cast-analysis','--cast-profile','bonsai-4b-cpu',
                     '--cast-context','3000','--json'])==0
    assert seen==[('bonsai-4b-cpu',3000)]
    result = json.loads(capsys.readouterr().out)
    assert result['cast_embedding']['identity']['profile']=='harrier270_q8'
    assert 'cast_analysis' in result
    assert cli.main(['--home',str(home),'setup','--cast-analysis','--json'])==0
    assert seen[-1]==(None,None)
    capsys.readouterr()
    assert not (home/'settings.json').exists()
    assert cli.main(['--home',str(home),'setup','--cast-context','3000','--json'])==2
    assert json.loads(capsys.readouterr().out)['error']['code']=='setup_scope'
