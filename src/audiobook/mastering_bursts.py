"""Reduce isolated high-frequency overload in accepted speech during export."""

import numpy as np

from .core import RATE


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


def plan(units, takes, receipts):
    seen = {}
    edits = {}
    for unit, (path, _), receipt in zip(units, takes, receipts, strict=True):
        if unit.get('reaction') or (unit.get('performance') or {}).get('event'):
            continue
        sha = receipt['sha256']
        if sha not in seen:
            seen[sha] = observe(path, receipt['samples'])
        if seen[sha]:
            edits[unit['id']] = {'recipe': RECIPE, 'source_pcm_sha256': sha,
                                 'crossover_hz': CROSSOVER, 'attenuation_db': ATTENUATION_DB,
                                 'regions': seen[sha]}
    return edits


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
