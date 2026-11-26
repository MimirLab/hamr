"""Choose shared-reply timing using the combined speech from the actual takes."""
from functools import partial
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile

import numpy as np

from . import cast_mix, qa_cache
from .core import Error, RATE, key
from .mastering_continuity import render_take
from .speech_compare import comparison_tokens


RECIPE = 'checked-shared-replies-1'


def delays(group, spread):
    return {unit['id']: spread * i // (len(group)-1) for i, unit in enumerate(group[1:], 1)}


def write_mix(path, group, paths, edits, offsets):
    tracks = []
    for unit in group:
        uid = unit['id']
        track = partial(render_take, paths[uid], edits[uid])
        tracks.append(partial(cast_mix.delayed, track, offsets[uid]) if offsets.get(uid) else track)
    with path.open('wb') as stream:
        for block in cast_mix.mix(tracks):
            frames = np.frombuffer(block, dtype='<f4')
            stream.write(np.rint(frames*32768).astype('<i2').tobytes())


def prepare(store, job, takes, receipts, edits, edges, cache):
    units = job['plan']['utterances']
    groups = [group for group in cast_mix.groups(units)
              if len(group)>1 and group[0].get('cast',{}).get('shared_dialogue')]
    if not groups:
        return {}, {}, {}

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
        options = tuple(dict.fromkeys(size for size in (spread, spread//2) if size))
        track_keys = [(row['sha256'], edits[unit['id']]) for unit,row in zip(group,rows,strict=True)]
        identity = key([RECIPE, track_keys, expected, options])
        known = cache.get(identity) if isinstance(cache,dict) else None
        group_id = group[0][cast_mix.GROUP]
        if isinstance(known,dict) and known.get('selected_spread') in (0,*options):
            checks[group_id] = used[identity] = known
        else:
            pending.append((group, identity, expected, options))

    if pending and (pair := qa_cache.independent_pair(store)):
        python, models, fingerprints = pair
        # Each comparison uses the same gain, trims and mixer as the export.
        scratch = store.path(job)/'scratch'
        width = qa_cache.BATCH_SIZE//2
        for first in range(0,len(pending),width):
            batch = pending[first:first+width]
            with TemporaryDirectory(dir=scratch if scratch.is_dir() else None) as folder:
                requests, candidates = [], []
                for group,identity,expected,options in batch:
                    for spread in options:
                        path = Path(folder)/f'{len(requests)}.pcm'
                        write_mix(path, group, paths, edits, delays(group,spread))
                        requests.append({'utterance':path.stem,'path':str(path)})
                        candidates.append((identity,spread,expected))
                try:
                    results = [qa_cache.recognize(python,model,requests) for model in models]
                except (Error,OSError,ValueError,subprocess.SubprocessError):
                    break
            verified = {identity:[] for _,identity,_,_ in batch}
            for (identity,spread,expected),a,b in zip(candidates,*results,strict=True):
                if comparison_tokens(a['text'])==comparison_tokens(b['text'])==expected:
                    verified[identity].append(spread)
            for group,identity,_,options in batch:
                checks[group[0][cast_mix.GROUP]] = used[identity] = {
                    'recipe':RECIPE,'tried_spreads':list(options),'verified_spreads':verified[identity],
                    'selected_spread':max(verified[identity],default=0),'observers':fingerprints}

    offsets = {}
    for group in groups:
        proof = checks.get(group[0][cast_mix.GROUP],{})
        if spread := proof.get('selected_spread'):
            offsets.update(delays(group,spread))
    return offsets, checks, used


def capture_decoded(book, ranges):
    """Copy selected absolute sample ranges from one continuous decode."""
    end = ranges[-1][1]
    command = ['ffmpeg','-v','error','-nostdin','-i',str(book),'-map','0:a:0',
               '-af',f'atrim=end_sample={end}','-ar',str(RATE),'-ac','1','-f','s16le','pipe:1']
    with TemporaryFile() as log, subprocess.Popen(command,stdout=subprocess.PIPE,stderr=log) as decoder:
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
        return dict.fromkeys(selected, {'reason':'speech_check_unavailable'})
    python, models, fingerprints = pair
    groups = [group for group in cast_mix.groups(rows) if group[0].get(cast_mix.GROUP) in selected]
    scratch = store.path(job)/'scratch'
    rejected = {}
    with TemporaryDirectory(dir=scratch if scratch.is_dir() else None) as folder:
        ranges = [(group[0]['start_sample'], max(unit['end_sample'] for unit in group),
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
                        rejected[uid] = {'reason':'decoded_word_disagreement','observers':fingerprints,
                                         'observed':[a['text'],b['text']]}
        except (Error,OSError,ValueError,subprocess.SubprocessError):
            return dict.fromkeys(selected,{'reason':'speech_check_unavailable'})
    return rejected
