from contextlib import closing
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from audiobook import backend, checks_setup, cli, cuda_speech, hardware
from audiobook.core import Error, Store, digest, key, loadjson, writejson
from audiobook.cuda_speech_worker import MAX_SEQ_LEN, render


@pytest.mark.parametrize(('code','output','expected'),[
    (18,'Failed to initialize NVML: Driver/library version mismatch','cuda_driver_mismatch'),
    (None,'',None),
    (0,'NVIDIA GeForce RTX 4090, 30000\n','cuda_unavailable'),
    (0,'NVIDIA GeForce RTX 5090, 27647\n','insufficient_memory'),
    (0,'NVIDIA GeForce RTX 5090, 27648\n',None),
    (0,'NVIDIA GeForce RTX 5090, [Not Supported]\n',None),
])
def test_cuda_setup_checks_driver_and_device_memory(monkeypatch,code,output,expected):
    monkeypatch.setattr(cuda_speech.platform,'system',lambda:'Linux')
    monkeypatch.setattr(cuda_speech.platform,'machine',lambda:'x86_64')
    monkeypatch.setattr(hardware,'_command',lambda argv:(code,output,''))
    if expected:
        with pytest.raises(Error) as stopped:
            cuda_speech.require_host()
        assert stopped.value.code==expected
    else:
        cuda_speech.require_host()


@pytest.mark.parametrize('verified',[True,False])
def test_staged_cuda_setup_activates_only_after_verified_speech_and_staging(
        tmp_path,monkeypatch,capsys,verified):
    root = tmp_path/'Hamr setup'
    stage = tmp_path/'CUDA assets'
    settings = root/'settings.json'
    with closing(Store(root).db):
        writejson(settings,{'profile':'already active'})
    original = settings.read_bytes()
    calls = []

    def identify(path):
        assert path==stage
        calls.append('assets')
        return {'profile':cuda_speech.PROFILE,'adapter':cuda_speech.ADAPTER,
                'model':str(stage/'official-weights')}

    class Trial:
        def __init__(self,store,identity):
            assert store.root==root and identity['profile']==cuda_speech.PROFILE
            self.health = {'actual_device':cuda_speech.DEVICE,'sample_rate':24000}

        def __enter__(self):
            calls.append('opened')
            return self

        def speech(self,text):
            assert settings.read_bytes()==original and text
            return b'pcm',{'actual_device':cuda_speech.DEVICE,
                           'request':{'transport':cuda_speech.ADAPTER},
                           'completion':{'request_and_pcm_verified':verified}}

        def __exit__(self,*args):
            calls.append('closed')

    def stage_checks(store,progress,cache,*,activate):
        assert settings.read_bytes()==original and not activate
        calls.append('speech checks')
        return {'test':'speech checks'}

    monkeypatch.setattr(cuda_speech,'require_host',lambda:calls.append('host'))
    monkeypatch.setattr(cuda_speech,'local_identity',identify)
    monkeypatch.setattr(backend,'Engine',Trial)
    monkeypatch.setattr(checks_setup,'preflight',lambda:None)
    monkeypatch.setattr(checks_setup,'provision',stage_checks)
    monkeypatch.setattr(checks_setup,'speech_advice',lambda store:{'active':'fixture'})
    status = cli.main(['--home',str(root),'setup','--cuda-stage',str(stage),'--json'])
    result = json.loads(capsys.readouterr().out)
    assert calls[:4]==['host','assets','opened','closed'], result
    if verified:
        assert status==0 and calls[4:]==['speech checks']
        assert loadjson(settings)==result['identity']
        assert loadjson(root/'speech-checks.json')==result['speech_checks']
    else:
        assert status==2 and result['error']['code']=='device_unverified'
        assert len(calls)==4 and settings.read_bytes()==original
        assert not (root/'speech-checks.json').exists()


def test_staged_cuda_setup_respects_an_active_pipeline(tmp_path,monkeypatch):
    store = Store(tmp_path/'state')
    monkeypatch.setattr(cuda_speech,'require_host',lambda:pytest.fail('Started a competing CUDA check'))
    with closing(store.db), store.lock('pipeline'), pytest.raises(Error) as stopped:
        backend.setup_cuda(store,tmp_path/'stage')
    assert stopped.value.code=='busy'


@pytest.mark.parametrize('broken', ['request', 'pcm', 'completion', None])
def test_cuda_take_receipt_must_confirm_the_request_and_complete_audio(broken):
    fields = {'text':'The lantern is lit.', 'seed':'42'}
    pcm = b'\x01\x00\x02\x00'
    reference = 'reference-sha'
    headers = {'x-hamr-request-sha256': cuda_speech.request_digest(fields, reference),
               'x-hamr-pcm-sha256': digest(pcm), 'x-hamr-generated-frames': '91'}
    if broken == 'request':
        reference = 'another-reference'
    elif broken == 'pcm':
        pcm = pcm[:-2]
    elif broken == 'completion':
        headers['x-hamr-generated-frames'] = '1500'
    if broken:
        with pytest.raises(Error, match='did not confirm'):
            cuda_speech.verify_take(headers, fields, pcm, reference)
    else:
        assert cuda_speech.verify_take(headers, fields, pcm, reference) == 91


@pytest.mark.parametrize(('cause','error_code'),[
    (subprocess.TimeoutExpired(['python','-Im','pip','freeze'],120),'backend_validation_timeout'),
    (ValueError('package inventory differs'),'backend_changed'),
])
def test_cuda_launch_distinguishes_a_validation_timeout_from_changed_assets(tmp_path,monkeypatch,cause,error_code):
    def reject(_):
        raise cause

    monkeypatch.setattr(cuda_speech,'validate',reject)
    with pytest.raises(Error) as stopped:
        cuda_speech.launch({},1,tmp_path,{})
    assert stopped.value.code==error_code and stopped.value.__cause__ is cause


def test_cuda_environment_inventory_preserves_the_exact_package_digest(monkeypatch,tmp_path):
    python = tmp_path/'python'

    def freeze(command, *, text, timeout, env):
        assert command==[str(python),'-Im','pip','freeze']
        assert text and timeout==120
        assert env['TMPDIR']==env['TEMP']==env['TMP']
        assert Path(env['TMPDIR']).parent.name=='scratch'
        return 'torch==1\ntransformers==2\n'

    monkeypatch.setattr(cuda_speech.subprocess,'check_output',freeze)
    assert cuda_speech.environment_digest(python)==key(['torch==1','transformers==2'])


def test_cuda_health_binds_the_exact_recipe():
    identity = {'adapter':cuda_speech.ADAPTER, 'settings':{'device':'cuda','parallel':1}}
    health = {'adapter':cuda_speech.ADAPTER,'actual_device':cuda_speech.DEVICE,'identity':key(identity)}
    assert cuda_speech.verify_health(health, identity) == cuda_speech.DEVICE
    with pytest.raises(Error, match='did not confirm'):
        cuda_speech.verify_health(health, {**identity,'model_sha256':'other-model'})


@pytest.mark.parametrize('stop', ['natural','context_limit','exception'])
def test_cuda_worker_keeps_pcm_private_until_the_decoder_finishes(stop):
    class Runtime:
        _backbone_graph = SimpleNamespace(_prefill_len=MAX_SEQ_LEN-2 if stop=='context_limit' else 100)

        def iter_audio_chunks(self, inputs, *, seed, token_observer):
            token_observer(None)
            yield SimpleNamespace(sample_rate=24000, audio=np.array([0.5,-0.5],dtype=np.float32))
            if stop=='exception':
                raise RuntimeError('Device lost after a partial take')

    if stop=='natural':
        assert render(Runtime(),{},42) == (b'\x00\x40\x00\xc0',1)
    elif stop=='context_limit':
        with pytest.raises(ValueError,match='reached a limit'):
            render(Runtime(),{},42)
    else:
        with pytest.raises(RuntimeError,match='partial take'):
            render(Runtime(),{},42)
