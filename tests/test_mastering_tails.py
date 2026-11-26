from pathlib import Path

import numpy as np
import pytest

from audiobook import checks_setup, mastering_continuity, mastering_tails, qa_cache
from audiobook.core import RATE, Store, filehash


def pcm(path, burst_ms=30):
    samples = np.zeros(RATE * 2, dtype='<i2')
    speech_end = RATE * 4 // 5
    samples[:speech_end] = 1200 * np.sin(np.arange(speech_end) / 10)
    burst_end = len(samples) - RATE * 30 // 1000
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
def test_detached_tail_repair_needs_two_exact_word_checks(
        tmp_path, monkeypatch, second_text, protected, burst_ms, repair):
    store = Store(tmp_path / 'state')
    take = tmp_path / 'original.pcm'
    receipt, speech_end = pcm(take, burst_ms)
    unit = {'id': 'u1', 'text': 'Ben whispered.', 'chapter': 'Gate', 'pause_samples': 960,
            'cast': {'speaker': 'narrator', 'kind': 'reporting_clause'}}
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
        edges = {receipt['sha256']: mastering_continuity.observe_cast_edges(take, receipt['samples'])}
        edits = mastering_continuity.cast_boundaries([unit], [receipt], [{}], edges, repairs)
        assert edits['u1']['tail_artifact']['observers'] == ['primary', 'secondary']
        _, end = mastering_continuity.sample_bounds(receipt['samples'], edits['u1'])
        assert end == speech_end + mastering_continuity.CAST_EDGE_GUARD
        assert filehash(take) == receipt['sha256']
        assert mastering_tails.prepare(store, job, takes, [receipt], observations) == (repairs, observations)
    assert requests == (['primary', 'secondary'] if not protected and burst_ms < 50 else [])
