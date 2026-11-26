"""Audio assembly for several independently checked actors speaking at once."""
from itertools import groupby, zip_longest
from math import sqrt

import numpy as np

from .core import Error, RATE


GROUP = 'simultaneous_group'
PREROLL = RATE // 50
PEAK = 10 ** (-3 / 20)


def groups(units):
    """Keep a simultaneous beat in one consecutive, chapter-local group."""
    for identity, members in groupby(units, key=lambda unit: unit.get(GROUP, unit['id'])):
        group = list(members)
        if len(group) > 1 and len({(unit['chapter'], unit.get('chapter_id')) for unit in group}) != 1:
            raise Error('cast_mix_chapter', f'Simultaneous group {identity} crosses chapters.')
        yield group


def align(units, edges, edits):
    """Align measured audible starts by removing surplus quiet lead-in."""
    for group in groups(units):
        if len(group) == 1:
            continue
        leading = {unit['id']: max(edges[unit['id']] -
                                  edits.get(unit['id'], {}).get('trim_leading_samples', 0), 0)
                   for unit in group}
        preroll = min(PREROLL, *leading.values())
        for uid, samples in leading.items():
            edit = edits.setdefault(uid, {})
            trim = edit.get('trim_leading_samples', 0) + samples - preroll
            edit.update(trim_leading_samples=trim, mix_onset_samples=preroll)


def mix(tracks):
    """Sum aligned float streams with stable, group-wide headroom."""
    def summed():
        for frames in zip_longest(*(track() for track in tracks), fillvalue=b''):
            arrays = [np.frombuffer(frame, dtype='<f4') for frame in frames]
            block = np.zeros(max(map(len, arrays)), dtype='<f4')
            for samples in arrays:
                block[:len(samples)] += samples
            yield block

    peak = max((float(np.max(np.abs(block))) for block in summed()), default=0)
    gain = min(1 / sqrt(len(tracks)), PEAK / peak) if peak else 1
    for block in summed():
        block *= gain
        yield block.tobytes()
