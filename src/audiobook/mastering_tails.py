"""Check a detached burst in a short narrator tag before removing it."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from .core import Error, RATE, key
from .mastering_continuity import CAST_EDGE_GUARD


RECIPE = 'reporting-tail-burst-1'
FRAME = RATE // 200
LOOKBACK = RATE * 3 // 2
MIN_QUIET = 350 // 5
QUIET_PEAK = 24


def separated_tail(path, samples):
    """Locate a brief burst following a long quiet gap at the end of a take."""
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
    peaks = np.max(np.abs(tail.reshape(-1, FRAME)), axis=1)
    active = np.flatnonzero(peaks >= 225)
    splits = np.flatnonzero(np.diff(active) > MIN_QUIET)
    if not len(splits):
        return None
    prior, first = active[splits[-1]:splits[-1] + 2]
    last = active[-1] + 1
    while last < len(peaks) and peaks[last] > 64:
        last += 1
    if not 4 <= last - first <= 15 or not 2 <= len(peaks) - last <= 28:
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
    trim_at = quiet * FRAME + CAST_EDGE_GUARD
    if np.any(tail[trim_at - FRAME:trim_at + FRAME]):
        return None
    return {'trim_at': int(offset + trim_at), 'quiet_samples': int((end - quiet) * FRAME),
            'burst_samples': [int(offset + first * FRAME), int(offset + last * FRAME)]}


def eligible(unit):
    cast = unit.get('cast', {})
    return (cast.get('speaker') == 'narrator' and cast.get('kind') == 'reporting_clause'
            and not cast.get('delivery')
            and not any(unit.get(field) for field in ('reaction', 'performance', 'performance_candidate',
                                                       'quote_timing')))


def prepare(store, job, takes, receipts, cache):
    from . import checks_setup, qa_cache
    from .speech_compare import comparison_tokens

    edits, observations, pair = {}, {}, None
    for unit, (path, _), receipt in zip(job['plan']['utterances'], takes, receipts, strict=True):
        if not eligible(unit) or receipt['samples'] > 8 * RATE:
            continue
        target = separated_tail(path, receipt['samples'])
        if target is None:
            continue
        expected = comparison_tokens(unit['text'])
        if not expected:
            continue
        identity = key([RECIPE, receipt['sha256'], target, expected])
        saved = cache.get(identity) if isinstance(cache, dict) else None
        if isinstance(saved, dict) and saved.get('pcm_sha256') == receipt['sha256'] \
                and saved.get('trim_at') == target['trim_at'] and len(saved.get('observers', ())) == 2:
            proof = saved
        else:
            if pair is None:
                try:
                    python, primary, secondary = checks_setup.observer(store)
                    worker = Path(__file__).with_name('qa_worker.py')
                    fingerprints = [qa_cache.model_fingerprint(qa_cache.observer_identity(python, model, worker))
                                    for model in (primary, secondary)] if secondary else []
                except (Error, OSError, ValueError, subprocess.SubprocessError):
                    fingerprints = []
                if len(set(fingerprints)) != 2 or not all(fingerprints):
                    break
                pair = python, (primary, secondary), fingerprints
            python, models, fingerprints = pair
            scratch = store.path(job) / 'scratch'
            with TemporaryDirectory(dir=scratch if scratch.is_dir() else None) as folder:
                prefix = Path(folder) / 'speech.pcm'
                with path.open('rb') as audio:
                    prefix.write_bytes(audio.read(target['trim_at'] * 2))
                request = [{'utterance': unit['id'], 'path': str(prefix)}]
                try:
                    matches = [comparison_tokens(qa_cache.recognize(python, model, request)[0]['text'])
                               for model in models]
                except (Error, OSError, ValueError, subprocess.SubprocessError):
                    continue
            if any(words != expected for words in matches):
                continue
            proof = {**target, 'recipe': RECIPE, 'pcm_sha256': receipt['sha256'], 'observers': fingerprints}
        observations[identity] = proof
        edits[unit['id']] = proof
    return edits, observations
