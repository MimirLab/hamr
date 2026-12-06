"""Evidence and sample-level edits for audiobook joins and isolated gain faults."""
import re
from statistics import median

import numpy as np

from . import cast_mix, mastering_bursts
from .core import Error, RATE, key
from .performance import QUOTATION


RECIPE = 'continuity-5'
CAST_EDGE_METER = 'cast-quiet-margins-5ms-v1'
CAST_EDGE_LIMIT = RATE * 2
CAST_QUIET_PEAK = 32
CAST_EDGE_GUARD = RATE * 80 // 1000
CAST_MIN_TRIM = RATE // 4
EDGE_METER = 'quiet-edges-5ms-v1'
WINDOW = RATE // 200
EDGE_LIMIT = RATE // 5
QUIET_PEAK = 24  # About -63 dBFS on signed 16-bit PCM.
GUARD = RATE // 100  # Keep at least 10 ms per edge out of pause accounting.
MAX_COMPENSATION = RATE * 120 // 1000
STEP_SAMPLES = 8
MIN_STEP = 700


def _quiet_samples(edge, peak=QUIET_PEAK):
    count = len(edge) // WINDOW
    windows = edge[:count * WINDOW].reshape(count, WINDOW)
    found = np.flatnonzero(np.max(np.abs(windows), axis=1) > peak)
    return int(found[0] if found.size else count) * WINDOW


def _isolated_step(edge):
    # Require a short one-sided discontinuity at the actual file edge and
    # 40 ms of already quiet audio between it and the nearest audible speech.
    # A transient followed by immediately adjacent speech is not evidence.
    if (len(edge) < STEP_SAMPLES + RATE // 25 or abs(edge[0] - edge[1]) < MIN_STEP
            or np.max(np.abs(edge[1:STEP_SAMPLES + RATE // 25])) > QUIET_PEAK):
        return 0
    return STEP_SAMPLES


def observe_take_edges(stream, samples, *, ordinary, cast):
    """Read the requested edge windows from the same open PCM file."""
    width = min(samples, CAST_EDGE_LIMIT if cast else EDGE_LIMIT)
    stream.seek(0)
    head = np.frombuffer(stream.read(width * 2), dtype='<i2').astype(np.int32)
    stream.seek((samples - width) * 2)
    tail = np.frombuffer(stream.read(width * 2), dtype='<i2').astype(np.int32)[::-1]
    edges = cast_edges = None
    if ordinary:
        first,last = head[:EDGE_LIMIT],tail[:EDGE_LIMIT]
        edges = {'leading_quiet':_quiet_samples(first),'trailing_quiet':_quiet_samples(last),
                 'leading_step':_isolated_step(first),'trailing_step':_isolated_step(last)}
    if cast:
        cast_edges = {'leading':_quiet_samples(head,CAST_QUIET_PEAK),
                      'trailing':_quiet_samples(tail,CAST_QUIET_PEAK),
                      'strict_leading':_quiet_samples(head,0),'strict_trailing':_quiet_samples(tail,0)}
    return edges,cast_edges


def observe_edges(path, samples):
    with path.open('rb') as stream:
        return observe_take_edges(stream,samples,ordinary=True,cast=False)[0]


def valid_edges(reading, samples):
    fields = ('leading_quiet', 'trailing_quiet', 'leading_step', 'trailing_step')
    return (isinstance(reading, dict) and set(reading) == set(fields)
            and all(type(reading[field]) is int and 0 <= reading[field] <= min(samples, EDGE_LIMIT)
                    for field in fields)
            and reading['leading_step'] in (0, STEP_SAMPLES)
            and reading['trailing_step'] in (0, STEP_SAMPLES))


def observe_cast_edges(path, samples):
    """Measure bounded padding and keep a strict-zero option for quiet acting."""
    with path.open('rb') as stream:
        return observe_take_edges(stream,samples,ordinary=False,cast=True)[1]


def valid_cast_edges(reading, samples):
    return (isinstance(reading,dict) and set(reading)=={'leading','trailing','strict_leading','strict_trailing'}
            and all(type(value) is int and 0<=value<=min(samples,CAST_EDGE_LIMIT) for value in reading.values()))


def sample_bounds(samples, edit):
    first = edit.get('trim_leading_samples',0)
    last = samples - edit.get('trim_trailing_samples',0)
    if type(first) is not int or type(last) is not int or not 0<=first<last<=samples:
        raise Error('mastering_trim','The planned audio bounds would remove or exceed the take.')
    return first,last


def align_mixes(units, receipts, takes, edits):
    if not any(cast_mix.GROUP in unit for unit in units):
        return
    leading = {}
    for unit, receipt, (path, _) in zip(units, receipts, takes, strict=True):
        if cast_mix.GROUP in unit:
            edge = observe_cast_edges(path, receipt['samples'])
            leading[unit['id']] = edge['leading'] if edge['leading'] < receipt['samples'] else 0
    cast_mix.align(units, leading, edits)


def _trim_excess_reporting_quiet(left, right, excess, strict_edges, sizes, edits):
    """Reach a planned tag pause using only sample-proven silence."""
    removed = 0
    for unit, side in ((left,'trailing'),(right,'leading')):
        uid = unit['id']
        field = f'trim_{side}_samples'
        edit = edits.get(uid,{})
        first,last = sample_bounds(sizes[uid],edit)
        remaining = strict_edges[uid][f'strict_{side}']-edit.get(field,0)
        cut = min(excess-removed,max(0,remaining-CAST_EDGE_GUARD),last-first-1)
        if cut:
            edit = edits.setdefault(uid,{})
            edit[field] = edit.get(field,0)+cut
            edit['edge_meter'] = CAST_EDGE_METER
            removed += cut
    return removed


def cast_boundaries(units, receipts, levels, observations, tail_repairs=None, *, mix_delays=None, job=None):
    """Account for existing quiet margins once at each connected cast handoff."""
    edits = {}
    measured = {}
    leading_edges = {}
    strict_edges = {}
    sizes = {}
    for unit,receipt in zip(units,receipts,strict=True):
        uid = unit['id']
        sizes[uid] = receipt['samples']
        observation = observations[receipt['sha256']]
        leading_edges[uid] = observation['leading'] if observation['leading']<receipt['samples'] else 0
        protected = bool(unit.get('performance_candidate') or unit.get('performance') or unit.get('reaction')
                         or unit.get('quote_timing') or unit.get('cast',{}).get('delivery'))
        if (not protected and not unit.get('performance_state')
                and unit.get('delivery_boundary') not in ('authored_lines','incomplete')):
            strict_edges[uid] = observation
        prefix = 'strict_' if protected else ''
        leading,trailing = observation[prefix+'leading'],observation[prefix+'trailing']
        tail_repair = (tail_repairs or {}).get(uid)
        if tail_repair:
            trailing = max(trailing, receipt['samples']-tail_repair['trim_at']+CAST_EDGE_GUARD)
        first = max(0,leading-CAST_EDGE_GUARD)
        last = max(0,trailing-CAST_EDGE_GUARD)
        first = first if first>=CAST_MIN_TRIM else 0
        last = last if last>=CAST_MIN_TRIM or tail_repair else 0
        if first+last>=receipt['samples']:
            first=last=0
        if first or last:
            edits[uid]={'trim_leading_samples':first,'trim_trailing_samples':last,
                        'edge_meter':CAST_EDGE_METER}
            if tail_repair and last:
                edits[uid]['tail_artifact'] = tail_repair
        measured[uid] = (leading, trailing)
    cast_mix.align(units, leading_edges, edits)
    edges = []
    groups = list(cast_mix.groups(units))
    from .cadence import immediate_handoffs
    handoffs = dict(immediate_handoffs(job,groups)) if job is not None else {}
    for group in groups:
        group_edges = []
        for unit in group:
            uid = unit['id']
            edit = edits.get(uid,{})
            leading,trailing = measured[uid]
            first,last = sample_bounds(sizes[uid],edit)
            length = last-first
            tail = max(0,trailing-(sizes[uid]-last))
            delay = (mix_delays or {}).get(uid,0)
            if delay:
                edits[uid]['mix_delay_samples'] = delay
            group_edges.append((max(0,leading-first)+delay, length-tail+delay, length+delay))
        edges.append((min(head for head,_,_ in group_edges),
                      max(length for _,_,length in group_edges)-max(active for _,active,_ in group_edges)))
    voices = {unit['id']:row for unit,row in zip(units,levels,strict=True)}
    for index,(before,after) in enumerate(zip(groups,groups[1:])):
        left,right = before[-1],after[0]
        pause = left['pause_samples']
        same_chapter = (left['chapter'],left.get('chapter_id'))==(right['chapter'],right.get('chapter_id'))
        cadence = handoffs.get(left['id'],left.get('cadence'))
        if cadence is None and (not same_chapter or pause not in (960,1200,4320,7200,8400)):
            continue
        actor_change = voices[left['id']].get('voice_identity')!=voices[right['id']].get('voice_identity')
        if cadence is not None:
            target = cadence['target_samples']
        else:
            target = min(pause,4320) if actor_change else pause
        quiet = edges[index][1]+edges[index+1][0]
        removed = 0
        if (quiet>target and cadence and cadence['kind']=='reporting_clause' and same_chapter
                and len(before)==len(after)==1 and not left.get('authored_pause_samples')
                and all(u['id'] in strict_edges and not (mix_delays or {}).get(u['id'])
                        for u in (left,right))):
            removed = _trim_excess_reporting_quiet(left,right,quiet-target,strict_edges,sizes,edits)
            quiet -= removed
        revised = max(0,target-quiet)
        if revised!=pause or removed:
            edits.setdefault(left['id'],{}).update(pause_samples=revised,planned_pause_samples=pause,
                                                   target_pause_samples=target,existing_quiet_samples=quiet)
            if removed:
                edits[left['id']]['cadence_quiet_trim_samples'] = removed
            if cadence:
                edits[left['id']]['cadence_kind'] = cadence['kind']
                if 'evidence' in cadence:
                    edits[left['id']]['cadence_evidence'] = cadence['evidence']
    return edits


def _comparable(left, right):
    return (left['protection'] is None and right['protection'] is None
            and left.get('voice_identity') == right.get('voice_identity')
            and (left['chapter'], left['scene']) == (right['chapter'], right['scene']))


def _protected_form(unit):
    return (unit.get('delivery_boundary') in ('authored_lines', 'incomplete')
            or any(mark in unit['text'] for mark in ('"', '“', '”', '‘'))
            or re.search(QUOTATION, unit['text']) is not None)


def _reading_offset(index, levels, units):
    nearby = levels[index - 2:index] + levels[index + 1:index + 3]
    current = levels[index]
    # Four contiguous anchors exclude a change of register throughout a paragraph.
    # Unattributed quoted speech is a poor level reference even without a cue.
    if (not all(_comparable(current, other) for other in nearby)
            or any(_protected_form(unit) for unit in units[index - 2:index + 3])):
        return None
    baselines = [row['active_rms_dbfs'] for row in nearby]
    if max(baselines) - min(baselines) > 3:
        return None
    offset = current['active_rms_dbfs'] - median(baselines)
    peak = current['sample_peak_dbfs']
    peak_offset = peak - median(row['sample_peak_dbfs'] for row in nearby)
    if abs(offset) < 7 or abs(offset - peak_offset) > 3:
        return None
    gain = min(3, -offset, -3 - peak) if offset < 0 else -3
    if abs(gain) < .25:
        return None
    return {'gain_db': round(gain, 2), 'offset_db': round(offset, 2),
            'anchors': [row['utterance'] for row in nearby]}


def plan(job, receipts, levels, edges, cast_edges=None, *, calibrated=False, tail_repairs=None, mix_delays=None):
    units = job['plan']['utterances']
    edits = {}
    if cast_edges is not None:
        edits = cast_boundaries(units, receipts, levels, cast_edges, tail_repairs,
                               mix_delays=mix_delays,job=job if calibrated else None)
    from .mastering_cast import plan as cast_levels
    if not calibrated:
        for uid, correction in cast_levels(units, levels).items():
            edits.setdefault(uid, {}).update(correction)
    protected = [_protected_form(unit) for unit in units]
    for index, (unit, receipt, level) in enumerate(zip(units, receipts, levels, strict=True)):
        uid = unit['id']
        if level['protection'] or protected[index]:
            continue
        transition = dict(edits.get(uid,{}))
        observation = edges[receipt['sha256']]
        # Enforce the same protection on both sides of an edited join.
        if 0 < index and not protected[index - 1] and _comparable(levels[index - 1], level) and observation['leading_step']:
            transition['fade_in_samples'] = observation['leading_step']
        if index + 1 < len(units) and not protected[index + 1] and _comparable(level, levels[index + 1]):
            if observation['trailing_step']:
                transition['fade_out_samples'] = observation['trailing_step']
            following = edges[receipts[index + 1]['sha256']]
            pause = unit['pause_samples']
            if cast_edges is None and pause in (4320, 7200, 8400):
                trailing = max(0, observation['trailing_quiet'] - GUARD)
                leading = max(0, following['leading_quiet'] - GUARD)
                reduction = min(trailing + leading, MAX_COMPENSATION, pause // 2)
                if reduction >= 2 * WINDOW:
                    transition.update(pause_samples=pause - reduction, planned_pause_samples=pause,
                                      trailing_quiet_samples=observation['trailing_quiet'],
                                      leading_quiet_samples=following['leading_quiet'])
        if not calibrated and 2 <= index < len(units) - 2:
            if 'gain_db' not in transition and (correction := _reading_offset(index, levels, units)):
                transition.update(correction)
        if transition:
            edits[uid] = transition
    return edits


def identity(receipts, units, edits):
    stream = {'recipe': RECIPE,
              'takes': [(r['sha256'], r['samples'], u['pause_samples'], edits.get(u['id']))
                        for u, r in zip(units, receipts, strict=True)]}
    if groups := {unit['id']: unit[cast_mix.GROUP] for unit in units if cast_mix.GROUP in unit}:
        stream['simultaneous_groups'] = groups
    return key(stream)


def _region_gain(samples, position, regions):
    """Smooth level transitions; coordinates refer to immutable raw samples."""
    points = np.arange(position,position+len(samples))
    for region in regions:
        first,start,end,last = (region[k] for k in ('before','start','end','after'))
        if first==start:
            start = min(end,first+RATE//200)
        if end==last:
            end = max(start,last-RATE//200)
        strength = np.zeros(len(samples),dtype=np.float64)
        inside = (points>=start)&(points<end)
        strength[inside] = 1
        if start>first:
            rising = (points>=first)&(points<start)
            strength[rising] = .5-.5*np.cos(np.pi*(points[rising]-first)/(start-first))
        if last>end:
            falling = (points>=end)&(points<last)
            strength[falling] = .5+.5*np.cos(np.pi*(points[falling]-end)/(last-end))
        samples *= 1+(10**(region['gain_db']/20)-1)*strength


def render_take(path, edit):
    gain = 10 ** (edit.get('gain_db', 0) / 20) / 32768
    first = edit.get('fade_in_samples', 0)
    last = edit.get('fade_out_samples', 0)
    restoration = edit.get('burst_restoration', {}).get('regions', ())
    with path.open('rb') as stream:
        start_sample,end_sample = sample_bounds(path.stat().st_size//2,edit)
        stream.seek(start_sample*2)
        remaining = end_sample-start_sample
        while remaining:
            chunk = stream.read(min(remaining, RATE) * 2)
            samples = np.frombuffer(chunk, dtype='<i2').astype('<f4')
            if samples.size == 0:
                raise OSError(f'Unexpected EOF in accepted take: {path}')
            if restoration:
                mastering_bursts.apply(stream, samples, end_sample-remaining, restoration)
            samples *= gain
            _region_gain(samples,end_sample-remaining,edit.get('gain_regions',[]))
            if first:
                samples[:first] *= np.linspace(0, 1, first)
                first = 0
            remaining -= samples.size
            if last and remaining < last:
                # The final block can be shorter than the fade. Start in
                # the preceding block when necessary and finish at EOF.
                fade = np.linspace(1, 0, last)
                edge = min(last - remaining, samples.size)
                samples[-edge:] *= fade[last - remaining - edge:last - remaining]
            yield samples.tobytes()


def render(takes, units, edits):
    """Apply track edits and mix simultaneous takes in bounded float chunks."""
    from functools import partial

    if len(takes)!=len(units):
        raise ValueError('Every rendered entry needs one accepted take.')
    paths = iter(takes)
    for group in cast_mix.groups(units):
        tracks = []
        for unit in group:
            path, pause = next(paths)
            edit = edits.get(unit['id'], {})
            track = partial(render_take, path, edit)
            delay = edit.get('mix_delay_samples', 0)
            tracks.append(partial(cast_mix.delayed, track, delay) if delay else track)
        if len(tracks)==1:
            yield from tracks[0]()
        else:
            yield from cast_mix.mix(tracks)
        pause = edit.get('pause_samples', pause)
        while pause:
            size = min(pause, RATE)
            yield bytes(size * 4)
            pause -= size
