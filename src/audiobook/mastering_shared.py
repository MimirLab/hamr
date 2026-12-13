"""Choose shared-reply timing using the combined speech from the actual takes."""
from . import scratch as runtime_scratch
from functools import partial
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile

import numpy as np

from . import cast_mix, qa_cache
from .core import Error, RATE, key
from .mastering_continuity import render_take
from .speech_compare import comparison_tokens


RECIPE = 'checked-shared-replies-2'


def candidates(group, spread):
    if len(group) != 2:
        return tuple(size for size in (spread, spread//2) if size)
    sizes = (spread, min(spread,RATE*60//1000), min(spread,RATE*30//1000),
             min(spread//2,RATE*15//1000))
    return tuple(offset for size in dict.fromkeys(sizes) if size for offset in (size,-size))


def delays(group, offset):
    """A negative candidate lets the second actor lead without moving source rows."""
    if offset < 0:
        return {group[0]['id']:-offset}
    spread = offset
    return {unit['id']: spread * i // (len(group)-1) for i, unit in enumerate(group[1:], 1)}


def reply_tracks(group, paths, edits, offsets):
    tracks = []
    for unit in group:
        uid = unit['id']
        track = partial(render_take, paths[uid], edits.get(uid,{}))
        tracks.append(partial(cast_mix.delayed, track, offsets[uid]) if offsets.get(uid) else track)
    return tracks


def compare_contributors(speech, group, paths, edits):
    """Compare the decoded reply with the sum and each one-track omission.

    Static mix headroom and programme gain cancel in cosine similarity.
    Work a second at a time, using the timeline for offsets and the approved
    takes for references. No recognizer or additional book decode is needed.
    """
    start = min(row['start_sample'] for row in group)
    offsets = {row['id']:row['start_sample']-start for row in group}
    streams = [iter(track()) for track in reply_tracks(group,paths,edits,offsets)]
    energy = np.zeros(len(group)+1)
    cross = np.zeros_like(energy)
    observed = 0.
    # Reduce the influence of high frequencies affected by AAC bandwidth limits.
    window = np.ones(8)/8
    def smooth(samples):
        return np.convolve(samples,window)[:len(samples)]

    speech.seek(0)
    while data:=speech.read(2*RATE):
        decoded = smooth(np.frombuffer(data,dtype='<i2').astype(float))
        observed += decoded @ decoded
        frames = np.zeros((len(group),len(decoded)))
        for frame,stream in zip(frames,streams):
            samples = np.frombuffer(next(stream,b''),dtype='<f4')
            if len(samples)>len(frame):
                raise Error('mastering_level_bounds','A shared take extends beyond its decoded timeline.')
            if len(samples):
                frame[:len(samples)] = smooth(samples)
        total = frames.sum(axis=0)
        for i in range(len(group)+1):
            reference = total if i==0 else total-frames[i-1]
            energy[i] += reference @ reference
            cross[i] += decoded @ reference

    if any(next(stream,None) is not None for stream in streams):
        raise Error('mastering_level_bounds','A shared take extends beyond its decoded timeline.')
    divisor = np.sqrt(energy*observed)
    similarity = np.divide(cross,divisor,out=np.zeros_like(cross),where=divisor>0)
    full = similarity[0]
    closest = max(similarity[1:])
    # A weak match alone is never evidence against a particular actor.
    # Require a near-exact, clearly separated alternative on measurable speech.
    usable = speech.tell()//2 >= RATE//10 and observed > 0 and energy[0] > 0
    minimum, margin = .995, .02
    if usable and closest >= minimum and closest-full >= margin:
        suspects = [row['id'] for row,score in zip(group,similarity[1:]) if closest-score < margin]
        raise Error('mastering_mix_missing',
                    f'Decoded shared reply {group[0][cast_mix.GROUP]} may be missing a voice. '
                    f'Check {" or ".join(suspects)} (similarity {closest:.4f} with a voice omitted, '
                    f'{full:.4f} for the planned mix).')
    return {'result':'consistent' if usable and full>=minimum and full-closest>=margin else 'inconclusive',
            'full_similarity':round(float(full),6),'closest_omission_similarity':round(float(closest),6)}


def write_mix(path, group, paths, edits, offsets):
    tracks = reply_tracks(group,paths,edits,offsets)
    with path.open('wb') as stream:
        for block in cast_mix.mix(tracks):
            frames = np.frombuffer(block, dtype='<f4')
            stream.write(np.rint(frames*32768).astype('<i2').tobytes())


def prepare(store, job, takes, receipts, edits, edges, cache, *, rejected=None, force_alignment=False, checkpoint=None):
    units = job['plan']['utterances']
    groups = [group for group in cast_mix.groups(units)
              if len(group)>1 and group[0].get('cast',{}).get('shared_dialogue')]
    if not groups:
        return {}, {}, {}
    pair = qa_cache.independent_pair(store)
    if not pair:
        return {}, {}, {}
    python, models, fingerprints = pair

    source = {block['id']:block['source'] for block in job['document']['blocks']}
    paths = {unit['id']:path for unit,(path,_) in zip(units,takes,strict=True)}
    recorded = {unit['id']:receipt for unit,receipt in zip(units,receipts,strict=True)}
    used, checks, pending = {}, {}, []
    for group in groups:
        rows = [recorded[unit['id']] for unit in group]
        active = [row['samples']-edges[row['sha256']]['leading']-edges[row['sha256']]['trailing'] for row in rows]
        spread = cast_mix.shared_reply_spread(group, active, source)
        expected = comparison_tokens(group[0]['text'])
        if not spread or not expected:
            continue
        options = candidates(group,spread)
        track_keys = [(row['sha256'], edits[unit['id']]) for unit,row in zip(group,rows,strict=True)]
        identity = key([RECIPE, track_keys, expected, options, fingerprints])
        known = cache.get(identity) if isinstance(cache,dict) else None
        group_id = group[0][cast_mix.GROUP]
        if isinstance(known,dict) and isinstance(verified := known.get('verified_candidates'),list) \
                and all(type(option) is int and option in options for option in verified):
            checks[group_id] = used[identity] = known
        else:
            pending.append((group, identity, expected, options))

    if pending:
        # Each comparison uses the same gain, trims and mixer as the export.
        scratch = store.path(job)/'scratch'
        width = max(1,qa_cache.BATCH_SIZE//max(len(pending_group[-1]) for pending_group in pending))
        for first in range(0,len(pending),width):
            batch = pending[first:first+width]
            with TemporaryDirectory(dir=runtime_scratch.directory(scratch if scratch.is_dir() else None)) as folder:
                requests, subjects = [], []
                for group,identity,expected,options in batch:
                    for offset in options:
                        path = Path(folder)/f'{len(requests)}.pcm'
                        write_mix(path, group, paths, edits, delays(group,offset))
                        requests.append({'utterance':path.stem,'path':str(path)})
                        subjects.append((identity,offset,expected))
                try:
                    results = [qa_cache.recognize(python,model,requests) for model in models]
                except (Error,OSError,ValueError,subprocess.SubprocessError):
                    break
            verified = {identity:[] for _,identity,_,_ in batch}
            for (identity,offset,expected),a,b in zip(subjects,*results,strict=True):
                if comparison_tokens(a['text'])==comparison_tokens(b['text'])==expected:
                    verified[identity].append(offset)
            for group,identity,_,options in batch:
                checks[group[0][cast_mix.GROUP]] = used[identity] = {
                    'recipe':RECIPE,'tried_candidates':list(options),'verified_candidates':verified[identity],
                    'observers':fingerprints}
            if checkpoint:
                checkpoint(used)

    offsets = {}
    selections = {}
    for group in groups:
        group_id = group[0][cast_mix.GROUP]
        proof = checks.get(group_id)
        if proof is None:
            continue
        failures = (rejected or {}).get(group_id,())
        excluded = {failure['candidate'] for failure in failures}
        chosen = (0 if force_alignment else
                  next((option for option in proof['verified_candidates'] if option not in excluded),0))
        edit = delays(group,chosen) if chosen else {}
        offsets.update(edit)
        selections[group_id] = {**proof,'selected_candidate':chosen,'selected_spread':abs(chosen),
            'delays_by_utterance':edit}
        if failures:
            selections[group_id]['rejected_after_decode'] = failures
    return offsets, selections, used


def capture_decoded(book, ranges):
    """Copy selected absolute sample ranges from one continuous decode."""
    end = ranges[-1][1]
    command = ['ffmpeg','-v','error','-nostdin','-i',str(book),'-map','0:a:0',
               '-af',f'atrim=end_sample={end}','-ar',str(RATE),'-ac','1','-f','s16le','pipe:1']
    with TemporaryFile(dir=runtime_scratch.directory()) as log, subprocess.Popen(command,stdout=subprocess.PIPE,stderr=log, env=runtime_scratch.environment()) as decoder:
        position = 0
        try:
            for first,last,path in ranges:
                with path.open('wb') as output:
                    for boundary, destination in ((first,None),(last,output)):
                        while position<boundary:
                            pcm = decoder.stdout.read(2*min(boundary-position,RATE))
                            if not pcm or len(pcm)%2:
                                raise OSError('Short decoded shared reply.')
                            position += len(pcm)//2
                            if destination is not None:
                                destination.write(pcm)
            if decoder.wait(timeout=30):
                raise OSError('Could not decode the shared replies.')
        finally:
            if decoder.poll() is None:
                decoder.kill()


def verify_decoded(store, job, book, rows, checks):
    selected = {group:proof for group,proof in checks.items() if proof['selected_spread']}
    if not selected:
        return {}
    pair = qa_cache.independent_pair(store)
    if not pair:
        return {uid:{'reason':'speech_check_unavailable','candidate':proof['selected_candidate']}
                for uid,proof in selected.items()}
    python, models, fingerprints = pair
    groups = [group for group in cast_mix.groups(rows) if group[0].get(cast_mix.GROUP) in selected]
    scratch = store.path(job)/'scratch'
    rejected = {}
    with TemporaryDirectory(dir=runtime_scratch.directory(scratch if scratch.is_dir() else None)) as folder:
        ranges = [(min(unit['start_sample'] for unit in group), max(unit['end_sample'] for unit in group),
                   Path(folder)/f'{index}.pcm') for index,group in enumerate(groups)]
        try:
            capture_decoded(book,ranges)
            for first in range(0,len(groups),qa_cache.BATCH_SIZE):
                batch = groups[first:first+qa_cache.BATCH_SIZE]
                requests = [{'utterance':group[0][cast_mix.GROUP],'path':str(path)}
                            for group,(_,_,path) in zip(batch,ranges[first:first+len(batch)],strict=True)]
                observations = [qa_cache.recognize(python,model,requests) for model in models]
                for group,a,b in zip(batch,*observations,strict=True):
                    uid = group[0][cast_mix.GROUP]
                    if comparison_tokens(a['text'])==comparison_tokens(b['text'])==comparison_tokens(group[0]['text']):
                        checks[uid]['decoded_observers'] = fingerprints
                    else:
                        rejected[uid] = {'reason':'decoded_word_disagreement',
                                         'candidate':selected[uid]['selected_candidate'],'observers':fingerprints,
                                         'observed':[a['text'],b['text']]}
        except (Error,OSError,ValueError,subprocess.SubprocessError):
            return {uid:{'reason':'speech_check_unavailable','candidate':proof['selected_candidate']}
                    for uid,proof in selected.items()}
    return rejected
