"""Reduce isolated high-frequency overload in accepted speech during export."""

from . import scratch as runtime_scratch
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from .core import Error, RATE, key


RECIPE = 'high-band-burst-1'
FRAME = RATE // 100
HOP = FRAME // 2
CROSSOVER = 5400
ATTENUATION_DB = 16
FADE = RATE * 6 // 1000
RADIUS = 96
WINDOW = np.hanning(FRAME)
CROSSOVER_BIN = CROSSOVER * FRAME // RATE
UPPER_BIN = 9000 * FRAME // RATE
_taps = np.arange(-RADIUS, RADIUS + 1)
_bandwidth = 2 * CROSSOVER / RATE
LOW_PASS = _bandwidth * np.sinc(_bandwidth * _taps) * np.hanning(len(_taps))
LOW_PASS /= LOW_PASS.sum()


def _candidates(signal):
    selected = []
    steps = []
    start_limit = len(signal) - FRAME + 1
    for offset in range(0, start_limit, RATE):
        frames = np.lib.stride_tricks.sliding_window_view(
            signal[offset:offset + RATE + HOP], FRAME)[::HOP]
        peaks = np.abs(np.diff(frames.astype(np.int32), axis=1)).max(axis=1)
        strong = np.flatnonzero(peaks >= 19000)
        if not strong.size:
            continue
        samples = frames[strong].astype(np.float64)
        rms = np.sqrt(np.mean(samples ** 2, axis=1))
        power = np.abs(np.fft.rfft(samples * WINDOW, axis=1)) ** 2
        total = power.sum(axis=1)
        high = power[:, CROSSOVER_BIN:].sum(axis=1)
        top = power[:, UPPER_BIN:].sum(axis=1)
        keep = (high >= total * .77) & (top >= total * .20) & (rms >= 1800)
        selected.extend(offset + strong[keep] * HOP)
        steps.extend(peaks[strong[keep]])
    return np.asarray(selected), np.asarray(steps)


def observe(path, size):
    if size < FRAME:
        return []
    with path.open('rb') as stream:
        signal = np.memmap(stream, dtype='<i2', mode='r', shape=(size,))
        candidates, steps = _candidates(signal)
        if not candidates.size:
            return []
        splits = np.flatnonzero(np.diff(candidates) > 2 * HOP) + 1
        groups = np.split(candidates, splits)
        regions = []
        for entries, peaks in zip(groups, np.split(steps, splits), strict=True):
            strongest = int(entries[np.argmax(peaks)])
            context = max(0, strongest - 35 * HOP)
            stop = min(size, strongest + 36 * HOP + FRAME)
            windows = np.lib.stride_tricks.sliding_window_view(
                signal[context:stop], FRAME)[::HOP].astype(np.float64)
            levels = np.sqrt(np.mean(windows ** 2, axis=1))
            center = (strongest - context) // HOP
            nearby = np.r_[levels[:max(0, center - 3)], levels[center + 4:]]
            active = nearby[nearby > 320]
            normal = max(350, np.median(active)) if active.size else 350
            # Spectral dominance alone also occurs in clean sibilants.
            if levels[center] < 1.4 * normal or entries[-1] - entries[0] > RATE // 5:
                continue
            start = max(RADIUS, int(entries[0]) - FADE)
            end = min(size - RADIUS, int(entries[-1]) + FRAME + FADE)
            if end - start <= 2 * FADE:
                continue
            if regions and start <= regions[-1][1]:
                regions[-1][1] = end
            else:
                regions.append([start, end])
        return regions


def _valid_scan(scan, samples):
    if not isinstance(scan, dict) or type(scan.get('samples')) is not int or scan['samples'] != samples:
        return False
    regions = scan.get('regions')
    if not isinstance(regions, list):
        return False
    previous_end = RADIUS-1
    for region in regions:
        if (not isinstance(region, list) or len(region) != 2 or
                any(type(bound) is not int for bound in region)):
            return False
        start, end = region
        if start <= previous_end or end > samples - RADIUS or end - start <= 2 * FADE:
            return False
        previous_end = end
    return True


def plan(units, takes, receipts, *, cache=None):
    """Plan treatment and retain scans for the exact PCM when given a cache."""
    saved = cache.get('takes') if cache is not None and cache.get('recipe') == RECIPE else None
    if not isinstance(saved, dict):
        saved = {}
    seen = {}
    edits = {}
    for unit, (path, _), receipt in zip(units, takes, receipts, strict=True):
        if unit.get('reaction') or (unit.get('performance') or {}).get('event'):
            continue
        sha = receipt['sha256']
        if sha not in seen:
            samples = receipt['samples']
            prior = saved.get(sha)
            seen[sha] = prior if _valid_scan(prior, samples) else {
                'samples': samples, 'regions': observe(path, samples)}
        if regions := seen[sha]['regions']:
            edits[unit['id']] = {'recipe': RECIPE, 'source_pcm_sha256': sha,
                                 'crossover_hz': CROSSOVER, 'attenuation_db': ATTENUATION_DB,
                                 'regions': regions}
    if cache is not None:
        cache.update(recipe=RECIPE, takes=seen)
    return edits


def check(store, job, takes, receipts, treatments, cache, *, checkpoint=None):
    """Keep a treated take only while its words fare at least as well as the original."""
    if not treatments or not job.get('audio_gate', True):
        return treatments, {}, {}
    from . import qa_cache
    from .checks_setup import observer
    from .mastering_continuity import render_take
    from .speech_compare import comparison_tokens, notation_observation, residual_edits

    failures = (Error, OSError, ValueError, subprocess.SubprocessError)
    try:
        python, model, _ = observer(store, use_second=False)
        identity = qa_cache.observer_identity(python, model, Path(qa_cache.__file__).with_name('qa_worker.py'))
    except failures:
        return {}, {uid:'checker_unavailable' for uid in treatments}, {}
    fingerprint = key(identity)
    decisions, observations, pending = {}, {}, []
    for unit, (path, _), receipt in zip(job['plan']['utterances'], takes, receipts, strict=True):
        uid = unit['id']
        if uid not in treatments:
            continue
        treatment = treatments[uid]
        signature = key([treatment, unit['text'], fingerprint])
        saved = cache.get(signature) if isinstance(cache, dict) else None
        if type(saved) is bool:
            observations[signature] = saved
            decisions[uid] = 'preserved' if saved else 'new_word_discrepancy'
        else:
            pending.append((uid, signature, unit['text'], path, receipt))

    def errors(text, result, seconds):
        heard = notation_observation(text, qa_cache.audible_text(result, seconds))
        return {(tuple(edit['expected_token_range']), tuple(edit['observed']))
                for edit in residual_edits(comparison_tokens(text), comparison_tokens(heard))}

    width = qa_cache.BATCH_SIZE // 2
    scratch = store.path(job) / 'scratch'
    for start in range(0, len(pending), width):
        batch = pending[start:start + width]
        with TemporaryDirectory(prefix='burst-check-', dir=runtime_scratch.directory(scratch if scratch.is_dir() else None)) as directory:
            requests, prior = [], {}
            for uid, _, _, path, receipt in batch:
                saved = qa_cache.read_observation(store, path.parent.name, receipt, identity)
                if saved is None:
                    requests.append({'utterance': uid + '-raw', 'path': str(path)})
                else:
                    prior[uid + '-raw'] = saved
                target = Path(directory) / f'{uid}.pcm'
                with target.open('wb') as output:
                    for block in render_take(path, {'burst_restoration':treatments[uid]}):
                        signal = np.frombuffer(block, '<f4')
                        output.write(np.rint(signal * 32768).clip(-32768,32767).astype('<i2').tobytes())
                requests.append({'utterance': uid + '-restored', 'path': str(target)})
            try:
                heard = {request['utterance']:row for request,row in
                         zip(requests, qa_cache.recognize(python, model, requests), strict=True)}
            except failures:
                decisions.update({uid:'checker_unavailable' for uid, *_ in batch})
                continue
        for uid, signature, text, _, receipt in batch:
            raw = prior.get(uid + '-raw') or heard[uid + '-raw']
            restored = heard[uid + '-restored']
            seconds = receipt['samples'] / RATE
            preserved = errors(text, restored, seconds) <= errors(text, raw, seconds)
            observations[signature] = preserved
            decisions[uid] = 'preserved' if preserved else 'new_word_discrepancy'
        if checkpoint:
            checkpoint(observations)
    retained = {uid: treatments[uid] for uid, result in decisions.items() if result=='preserved'}
    return retained, decisions, observations


def apply(stream, samples, offset, regions):
    """Modify only the overlapping frames, with the same FIR halo across blocks."""
    resume = stream.tell()
    for start, end in regions:
        first, last = max(start, offset), min(end, offset + len(samples))
        if first >= last:
            continue
        stream.seek((first - RADIUS) * 2)
        window = np.frombuffer(stream.read((last - first + 2 * RADIUS) * 2), dtype='<i2')
        high = window[RADIUS:-RADIUS] - np.convolve(window, LOW_PASS, 'valid')
        points = np.arange(first, last)
        fraction = np.minimum(np.minimum(points - start, end - 1 - points) / FADE, 1)
        envelope = .5 - .5 * np.cos(np.pi * fraction)
        samples[first - offset:last - offset] -= high * envelope * (1 - 10 ** (-ATTENUATION_DB / 20))
    stream.seek(resume)
