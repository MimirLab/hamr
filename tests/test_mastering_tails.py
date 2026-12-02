from pathlib import Path

import numpy as np
import pytest

from audiobook import checks_setup, mastering_continuity, mastering_tails, qa_cache
from audiobook.core import RATE, Store, filehash


def pcm(path, burst_ms=30, trailing_ms=30):
    samples = np.zeros(RATE * 2, dtype='<i2')
    speech_end = RATE * 4 // 5
    samples[:speech_end] = 1200 * np.sin(np.arange(speech_end) / 10)
    burst_end = len(samples) - RATE * trailing_ms // 1000
    burst_at = burst_end - RATE * burst_ms // 1000
    samples[burst_at:burst_end:2] = 1000
    samples[burst_at + 1:burst_end:2] = -1000
    path.write_bytes(samples.tobytes())
    return {'samples': len(samples), 'sha256': filehash(path)}, speech_end


@pytest.mark.parametrize(('second_text', 'protected', 'burst_ms', 'repair'), [
    ('Ben whispered.', False, 30, True),
    ('Ben.', False, 30, False),
    ('Ben whispered.', True, 30, False),
    ('Ben whispered.', False, 200, False),
])
@pytest.mark.parametrize('kind', ['reporting_clause', 'dialogue'])
def test_detached_tail_repair_needs_two_exact_word_checks(
        tmp_path, monkeypatch, second_text, protected, burst_ms, repair, kind):
    store = Store(tmp_path / 'state')
    take = tmp_path / 'original.pcm'
    receipt, speech_end = pcm(take, burst_ms)
    unit = {'id': 'u1', 'text': 'Ben whispered.', 'chapter': 'Gate', 'pause_samples': 960,
            'cast': {'speaker': 'narrator' if kind=='reporting_clause' else 'ben', 'kind': kind}}
    if protected:
        unit['performance_candidate'] = {'recipe': 'whisper'}
    job = {'id': '0123456789abcdef', 'plan': {'utterances': [unit]}}
    requests = []

    def recognize(_python, model, rows):
        prefix = Path(rows[0]['path']).read_bytes()
        assert prefix == take.read_bytes()[:len(prefix)]
        assert len(prefix) // 2 == speech_end + mastering_continuity.CAST_EDGE_GUARD
        requests.append(model)
        return [{'text': 'Ben whispered.' if model == 'primary' else second_text}]

    monkeypatch.setattr(checks_setup, 'observer', lambda _: ('python', 'primary', 'secondary'))
    monkeypatch.setattr(qa_cache, 'observer_identity', lambda _python, model, _worker: {'model_sha256': model})
    monkeypatch.setattr(qa_cache, 'recognize', recognize)
    takes = [(take, 960)]
    repairs, observations = mastering_tails.prepare(store, job, takes, [receipt], {})
    assert bool(repairs) is repair
    assert bool(observations) is repair
    if repair:
        recipe = mastering_tails.RECIPE if kind=='reporting_clause' else mastering_tails.PADDED_DIALOGUE_RECIPE
        assert repairs['u1']['recipe']==recipe
        edges = {receipt['sha256']: mastering_continuity.observe_cast_edges(take, receipt['samples'])}
        edits = mastering_continuity.cast_boundaries([unit], [receipt], [{}], edges, repairs)
        assert edits['u1']['tail_artifact']['observers'] == ['primary', 'secondary']
        _, end = mastering_continuity.sample_bounds(receipt['samples'], edits['u1'])
        assert end == speech_end + mastering_continuity.CAST_EDGE_GUARD
        assert filehash(take) == receipt['sha256']
        assert mastering_tails.prepare(store, job, takes, [receipt], observations) == (repairs, observations)
    assert requests == (['primary', 'secondary'] if not protected and burst_ms < 50 else [])


def test_verified_terminal_burst_bypasses_ordinary_silence_trim_minimum(tmp_path, monkeypatch):
    store = Store(tmp_path/'state')
    take = tmp_path/'original.pcm'
    receipt,_ = pcm(take,burst_ms=80,trailing_ms=0)
    expected_end = receipt['samples'] - RATE*90//1000
    unit = {'id':'u1','text':'Down by the stairs.','chapter':'Dock','pause_samples':960,
            'cast':{'speaker':'bell','kind':'dialogue'}}
    job = {'id':'0123456789abcdef','plan':{'utterances':[unit]}}
    requests = []

    def recognize(_python,model,rows):
        assert Path(rows[0]['path']).read_bytes()==take.read_bytes()[:expected_end*2]
        requests.append(model)
        return [{'text':unit['text']}]

    monkeypatch.setattr(qa_cache,'independent_pair',lambda _:('python',('one','two'),['a','b']))
    monkeypatch.setattr(qa_cache,'recognize',recognize)
    repairs,_ = mastering_tails.prepare(store,job,[(take,960)],[receipt],{})
    assert repairs['u1']['recipe']==mastering_tails.TERMINAL_RECIPE
    assert requests==['one','two']
    edges={receipt['sha256']:mastering_continuity.observe_cast_edges(take,receipt['samples'])}
    edit = mastering_continuity.cast_boundaries([unit],[receipt],[{}],edges,repairs)['u1']
    assert 0<edit['trim_trailing_samples']<mastering_continuity.CAST_MIN_TRIM
    assert mastering_continuity.sample_bounds(receipt['samples'],edit)==(0,expected_end)
    assert filehash(take)==receipt['sha256']
    unit['simultaneous_group'] = 'u2'
    assert not mastering_tails.eligible(unit)
