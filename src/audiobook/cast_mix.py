"""Audio assembly for several independently checked actors speaking at once."""
from itertools import groupby, zip_longest
from math import sqrt
import re

import numpy as np

from .core import Error, RATE, digest


GROUP = 'simultaneous_group'
PREROLL = RATE // 50
PEAK = 10 ** (-3 / 20)
SHARED_REPLY_SPREAD = RATE * 70 // 1000
UNISON = re.compile(r'\bin\s+(?:perfect\s+)?unison\b', re.I)
AFTER_QUOTE_UNISON = re.compile(r'\s*,?\s*in\s+(?:perfect\s+)?unison\b', re.I)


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


def shared_reply_spread(group, active_samples, source_blocks):
    shared = group[0].get('cast', {}).get('shared_dialogue')
    if not shared or not all(unit.get('cast', {}).get('shared_dialogue') == shared for unit in group):
        return 0
    witness = shared['witness']
    block = source_blocks.get(witness['block'], '')
    reporting = block[witness['start']:witness['end']]
    if digest(reporting.encode()) != witness['sha256'] or UNISON.search(reporting):
        return 0
    part = group[0]['cast']['reading_parts'][-1]
    if AFTER_QUOTE_UNISON.match(source_blocks.get(part['block'], ''), part['end']):
        return 0
    if len(group) == 2:
        return min(SHARED_REPLY_SPREAD, max(0, min(active_samples)) // 6)
    return min(RATE * 30 // 1000, max(0, min(active_samples)) // 8)


def delayed(track, samples):
    """Keep mixer blocks sample-aligned when adding a short lead-in."""
    width = RATE * 4
    pending = bytes(samples * 4)
    for chunk in track():
        pending += chunk
        if len(pending) >= width:
            yield pending[:width]
            pending = pending[width:]
    if pending:
        yield pending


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
