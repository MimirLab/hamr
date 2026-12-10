"""Check detached bursts in short cast takes before removing them."""
from . import scratch as runtime_scratch
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from .core import Error, RATE, key
from .mastering_continuity import CAST_EDGE_GUARD


RECIPE = 'reporting-tail-burst-1'
TERMINAL_RECIPE = 'dialogue-terminal-burst-1'
PADDED_DIALOGUE_RECIPE = 'dialogue-tail-burst-1'
FRAME = RATE // 200
LOOKBACK = RATE * 3 // 2
MIN_QUIET = 350 // 5
QUIET_PEAK = 24


def _read_tail(path, samples):
    width = min(samples, LOOKBACK)
    width -= width % FRAME
    if width < MIN_QUIET * FRAME:
        return None
    offset = samples - width
    with path.open('rb') as audio:
        audio.seek(offset * 2)
        tail = np.frombuffer(audio.read(width * 2), dtype='<i2').astype(np.int32)
    if len(tail) != width:
        return None
    return tail, offset


def separated_tail(path, samples, *, terminal=False):
    """Locate a brief burst following a long quiet gap at the end of a take."""
    if signal := _read_tail(path, samples):
        return _separated_tail(*signal, terminal=terminal)
    return None


def _separated_tail(tail, offset, *, terminal):
    peaks = np.max(np.abs(tail.reshape(-1, FRAME)), axis=1)
    active = np.flatnonzero(peaks >= 225)
    splits = np.flatnonzero(np.diff(active) > MIN_QUIET)
    if not len(splits):
        return None
    prior, first = active[splits[-1]:splits[-1] + 2]
    last = active[-1] + 1
    while last < len(peaks) and peaks[last] > 64:
        last += 1
    if terminal:
        if active[-1]!=len(peaks)-1 or not 4<=last-first<=20:
            return None
    elif not 4<=last-first<=15 or not 2<=len(peaks)-last<=28:
        return None
    burst = tail[first * FRAME:last * FRAME]
    if np.max(np.abs(np.diff(burst))) < 300:
        return None
    # A weak onset can precede the burst. Look behind it for uninterrupted quiet.
    end = first
    while end > max(first - 4, prior + 1) and peaks[end - 1] > QUIET_PEAK:
        end -= 1
    quiet = end
    while quiet > prior and peaks[quiet - 1] <= QUIET_PEAK:
        quiet -= 1
    if end - quiet < MIN_QUIET:
        return None
    trim_at = (end-2)*FRAME if terminal else quiet*FRAME+CAST_EDGE_GUARD
    if np.any(tail[trim_at - FRAME:trim_at + FRAME]):
        return None
    return {'trim_at': int(offset + trim_at), 'quiet_samples': int((end - quiet) * FRAME),
            'burst_samples': [int(offset + first * FRAME), int(offset + last * FRAME)]}


def eligible(unit):
    cast = unit.get('cast', {})
    kind = 'reporting_clause' if cast.get('speaker')=='narrator' else 'dialogue'
    return (cast.get('kind')==kind and not cast.get('shared_dialogue')
            and not cast.get('delivery')
            and not any(unit.get(field) for field in ('reaction', 'performance', 'performance_candidate',
                                                       'quote_timing','simultaneous_group')))


def _prefix_readings(python, model, requests):
    from . import qa_cache
    from .speech_compare import comparison_tokens

    try:
        observed = qa_cache.recognize(python, model, requests)
        return {request['utterance']:comparison_tokens(result['text'])
                for request, result in zip(requests, observed, strict=True)}
    except (Error, OSError, ValueError, subprocess.SubprocessError):
        # A failed batch must not disqualify the other exact prefixes.
        if len(requests) == 1:
            return {}
        readings = {}
        for request in requests:
            readings.update(_prefix_readings(python, model, [request]))
        return readings


def prepare(store, job, takes, receipts, cache, *, checkpoint=None):
    from . import qa_cache
    from .speech_compare import comparison_tokens

    edits, observations, pending = {}, {}, []
    pair = None
    scratch = store.path(job) / 'scratch'

    def verify(batch, pair):
        python, models, fingerprints = pair
        with TemporaryDirectory(prefix='tail-check-', dir=runtime_scratch.directory(scratch if scratch.is_dir() else None)) as folder:
            requests = []
            for index, (uid, _, path, _, proof) in enumerate(batch):
                prefix = Path(folder) / f'{index}.pcm'
                with path.open('rb') as audio:
                    data = audio.read(proof['trim_at'] * 2)
                if len(data) != proof['trim_at'] * 2:
                    continue
                prefix.write_bytes(data)
                requests.append({'utterance':uid, 'path':str(prefix)})
            if not requests:
                return
            first, second = (_prefix_readings(python, model, requests) for model in models)
        verified = False
        for uid, identity, _, expected, proof in batch:
            if first.get(uid) == second.get(uid) == expected:
                proof = {**proof, 'observers':fingerprints}
                observations[identity] = proof
                edits[uid] = proof
                verified = True
        if checkpoint and verified:
            checkpoint(observations)

    for unit, (path, _), receipt in zip(job['plan']['utterances'], takes, receipts, strict=True):
        if not eligible(unit) or receipt['samples'] > 8 * RATE:
            continue
        signal = _read_tail(path, receipt['samples'])
        if signal is None:
            continue
        terminal = unit['cast']['kind']=='dialogue'
        target = _separated_tail(*signal, terminal=terminal)
        recipe = TERMINAL_RECIPE if terminal else RECIPE
        if terminal and target is None:
            target = _separated_tail(*signal, terminal=False)
            recipe = PADDED_DIALOGUE_RECIPE
        if target is None:
            continue
        expected = comparison_tokens(unit['text'])
        if not expected:
            continue
        identity = key([recipe, receipt['sha256'], target, expected])
        saved = cache.get(identity) if isinstance(cache, dict) else None
        if isinstance(saved, dict) and saved.get('pcm_sha256') == receipt['sha256'] \
                and saved.get('trim_at') == target['trim_at'] and len(saved.get('observers', ())) == 2:
            observations[identity] = saved
            edits[unit['id']] = saved
            continue
        if pair is None:
            pair = qa_cache.independent_pair(store)
            if not pair:
                break
        proof = {**target, 'recipe':recipe, 'pcm_sha256':receipt['sha256']}
        pending.append((unit['id'], identity, path, expected, proof))
        if len(pending) == qa_cache.BATCH_SIZE:
            verify(pending, pair)
            pending.clear()
    if pending:
        verify(pending, pair)
    return edits, observations
