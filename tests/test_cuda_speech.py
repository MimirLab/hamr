from types import SimpleNamespace

import numpy as np
import pytest

from audiobook import cuda_speech
from audiobook.core import Error, digest, key
from audiobook.cuda_speech_worker import MAX_SEQ_LEN, render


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
