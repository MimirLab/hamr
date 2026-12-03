"""Check a low-register book actor against comparable voices and real dialogue."""

from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import wave

import numpy as np

from . import performance, qa_cache, speech_text
from .core import RATE, atomic, digest, fault, key, writejson
from .speech_compare import comparison_tokens


# A retry trigger for an explicitly low adult voice with too few peers. It is
# deliberately above the highest unflagged comparable reference in the replay.
SPARSE_TRIGGER_HZ = 190
SPARSE_MIN_DROP = 2**(2/12)
DEEP_ROLE_MIN_DROP = 2**(1/12)
MIN_DIALOGUE_DROP = {'low_adult_reference':SPARSE_MIN_DROP,'requested_deep_warrior':DEEP_ROLE_MIN_DROP}
PRINTED_NAME_PAIR = re.compile(r'\b[A-Z][a-z]{2,}[ \t]+[A-Z][a-z]{2,}\b')


def pitch(pcm):
    """Estimate a median F0 from voiced PCM using a fixed-window difference function."""
    samples = np.frombuffer(pcm,dtype='<i2').astype(np.float64) / 32768
    rate = RATE // 2
    signal = (samples[0:len(samples)-1:2]+samples[1::2])/2
    lag_min,lag_max = rate//475,rate//65
    frame,step = rate*6//100,rate//100
    if len(signal)<frame:
        return None
    width = frame-lag_max
    lags = np.arange(lag_max+1)
    windows = np.lib.stride_tricks.sliding_window_view(signal,frame)[::step]
    values = []
    for start in range(0,len(windows),128):
        spans = windows[start:start+128]
        spans = spans[np.std(spans[:,:width],axis=1)>=.012]
        if not len(spans):
            continue
        baseline = spans[:,:width]
        power = np.pad(np.cumsum(spans**2,axis=1),((0,0),(1,0)))
        shifted = power[:,width+lags]-power[:,lags]
        dot = np.fft.irfft(np.fft.rfft(spans)*np.fft.rfft(baseline,n=frame).conj(),n=frame)[:,:lag_max+1]
        differences = (power[:,[width]]+shifted-2*dot).clip(0)
        score = differences[:,1:]*lags[1:]/np.maximum(np.cumsum(differences,axis=1)[:,1:],1e-12)
        center = score[:,lag_min-1:lag_max-2]
        minima = ((center<.20)&(center<score[:,lag_min-2:lag_max-3])
                  &(center<=score[:,lag_min:lag_max-1]))
        values.extend(rate/(minima[minima.any(axis=1)].argmax(axis=1)+lag_min))
    return round(float(np.median(values)),1) if len(values)>=24 else None


def dialogue(job, role, *, same_chapter=False):
    blocks = {block['id']:block['source'] for block in job['document']['blocks']}
    lines = []
    for unit in job['plan']['utterances']:
        cast = unit.get('cast',{})
        if (cast.get('speaker')!=role or cast.get('kind')!='dialogue'
                or 'performance_candidate' in unit or 'performance' in unit):
            continue
        text = unit['text']
        end = text.rstrip('”’»" ').removesuffix('﻿')[-1:]
        if end not in ('.','?','!') or not 4<=len(comparison_tokens(text))<=16:
            continue
        parts = cast.get('reading_parts',[])
        if len(parts)!=1 or not cast.get('evidence'):
            continue
        part, = parts
        source = blocks[part['block']][part['start']:part['end']]
        if source!=text or not any(digest(source.encode())==entry.get('sha256') and
                                  all(entry.get(field)==part[field] for field in ('block','start','end'))
                                  for entry in cast['evidence']):
            continue
        lines.append((unit,end))
    if not lines:
        return []
    first, kind = lines[0]
    later = [(unit,end) for unit,end in lines[1:] if unit['chapter']!=first['chapter']]
    if not later and same_chapter:
        later = [(unit,end) for unit,end in lines[1:] if unit['text']!=first['text']]
    second = next((unit for unit,end in later if end!=kind),later[0][0] if later else None)
    return [first,second] if second else [first]


def shortlist(job, records, eligible, recipes, *, sparse=False):
    from .cast_reference import SEEDS, read_take, reference_fields, saved_take

    groups = defaultdict(dict)
    for role,row in records.items():
        proposal = eligible.get(role)
        if (row['status']!='verified' or not proposal or proposal.get('reference_pitch_open')
                or row['recipe_sha256']!=recipes[role]):
            continue
        profile = proposal.get('profile',{})
        if profile.get('pitch')!='low' or not profile.get('placement'):
            continue
        path = Path(row['voice']['reference'])
        take = row['take']
        if row.get('register_comparison',{}).get('status')=='retry_selected':
            # Use the same original cohort after an interruption between actors.
            seed = SEEDS[0]+proposal.get('reference_seed_offset',0)
            try:
                take,path = saved_take(path.parent,seed,reference_fields(proposal,seed))
            except (FileNotFoundError,ValueError,TypeError,KeyError,wave.Error,EOFError):
                continue
        if path is not None and (measured:=pitch(read_take(path,take))) is not None:
            groups[(profile['placement'],proposal.get('reference_guidance',1))][role] = measured
    result = {}
    for values in groups.values():
        for role,measured in values.items():
            row = records[role]
            proposal = eligible[role]
            offset = proposal.get('reference_seed_offset',0)
            if row.get('register_comparison') or row['take']['seed']!=SEEDS[0]+offset:
                continue
            peers = [hz for peer,hz in values.items() if peer!=role]
            if proposal.get('voice_routes',{}).get('archetype')=='deep-warrior':
                units = dialogue(job,role,same_chapter=True)
                if len(units)!=2:
                    continue
                result[role] = {'baseline_hz':measured,'peer_count':len(peers),
                                'candidate_range_hz':[65,round(measured/DEEP_ROLE_MIN_DROP,1)],
                                'basis':'requested_deep_warrior','units':units}
                continue
            if len(peers)>=8:
                q1,q3 = np.percentile(peers,[25,75])
                width = 1.5*(q3-q1)
                bounds = [round(float(q1-width),1),round(float(q3+width),1)]
                basis = 'comparable_cast'
                if measured<=q3+width:
                    continue
            else:
                profile = eligible[role]['profile']
                if (not sparse or profile['placement']!='masculine' or profile.get('age')!='adult'
                        or profile.get('resonance')!='chest-centered' or measured<SPARSE_TRIGGER_HZ):
                    continue
                basis = 'low_adult_reference'
                bounds = [65,round(measured/SPARSE_MIN_DROP,1)]
            if not (units:=dialogue(job,role,same_chapter=sparse)):
                continue
            result[role] = {'baseline_hz':measured,'peer_count':len(peers),
                            'candidate_range_hz':bounds,'basis':basis,
                            'units':units}
    return result


def observe_dialogue(store, python, model, second_model, probes, expected):
    from .cast_reference import read_take

    rows = {}
    with TemporaryDirectory(dir=store.root/'runtime',prefix='cast-register-check-') as directory:
        batch = {}
        for slot,(take,source) in probes.items():
            if source is None:
                continue
            pcm = read_take(source,take)
            identity = key(slot)
            path = Path(directory)/(identity+'.pcm')
            atomic(path,pcm)
            rows[slot] = {'pitch_hz':pitch(pcm),'take':take,'heard':[]}
            batch[slot] = {'utterance':identity,'path':str(path)}
        for checker in (model,second_model):
            if checker is None or not batch:
                break
            observations = qa_cache.recognize(python,checker,list(batch.values()))
            for slot,observed in zip(batch,observations,strict=True):
                row = rows[slot]
                row['heard'].append(qa_cache.audible_text(observed,row['take']['seconds']))
            batch = {slot:clip for slot,clip in batch.items()
                     if comparison_tokens(rows[slot]['heard'][-1]) != comparison_tokens(expected[slot[:2]])}
    return rows


def complete_dialogue(expected, observed):
    """Accept exact words with one joined printed name anchored on both sides."""
    intended, heard = comparison_tokens(expected), comparison_tokens(observed)
    if intended == heard:
        return True
    if len(intended) != len(heard) + 1:
        return False
    pairs = {tuple(match[0].lower().split()) for match in PRINTED_NAME_PAIR.finditer(expected)}
    for index in range(1, len(intended) - 2):
        names = intended[index:index+2]
        if (tuple(names) in pairs and heard[index] == ''.join(names)
                and intended[:index] == heard[:index] and intended[index+2:] == heard[index+1:]):
            return True
    return False


def verified_dialogue(expected, observations):
    words = comparison_tokens(expected)
    if any(comparison_tokens(heard) == words for heard in observations):
        return True
    return len(observations) == 2 and all(complete_dialogue(expected, heard) for heard in observations)


def qualify(store, job, records, eligible, cache, recipes, engine_factory, backend_groups, synthesize,
            python, model, second_model, guard, *, sparse=False):
    from .cast_reference import (SCRIPT, SEEDS, candidate, occupied_references, owned_dir, read_take, reference_observations,
                                 reference_fields, verified_transcript)

    flagged = shortlist(job,records,eligible,recipes,sparse=sparse)
    if not flagged:
        return
    taken, probes, attempts = {}, {}, {}
    used = occupied_references(job,eligible)
    for effective,roles in backend_groups(flagged):
        with ExitStack() as stack:
            engine = None

            def active():
                nonlocal engine
                if engine is None:
                    engine = stack.enter_context(engine_factory(store,effective))
                return engine

            for role in roles:
                guard()
                seed = SEEDS[1]+eligible[role].get('reference_seed_offset',0)
                take,path = candidate(cache[role],seed,lambda: synthesize(active(),role,seed),
                                      reference_fields(eligible[role],seed))
                attempt = attempts[role] = {'seed':seed}
                if path is None:
                    attempt.update(status='signal_rejected',error=take.get('error'))
                    continue
                attempt['reference_sha256'] = take['wav_sha256']
                if take['wav_sha256'] in used:
                    attempt['status'] = 'reference_already_in_use'
                    continue
                hz = pitch(read_take(path,take))
                attempt['pitch_hz'] = hz
                lower,upper = flagged[role]['candidate_range_hz']
                if hz is None:
                    attempt['status'] = 'register_unmeasurable'
                    continue
                if not lower<=hz<=upper:
                    attempt['status'] = 'register_outside_candidate_range'
                    continue
                attempt['status'] = 'speech_check_pending'
                taken[role] = take,path,hz
                prior = records[role]['voice']
                next_voice = {**prior,'reference':str(path),'reference_sha256':take['wav_sha256'],
                              'transcript':SCRIPT,'seconds':take['seconds']}
                for unit in flagged[role]['units']:
                    text,options = performance.request(unit)
                    text = speech_text.clean(job,text)
                    for name,voice in (('baseline',prior),('retry',next_voice)):
                        guard()
                        identity = key([voice['reference_sha256'],voice['transcript'],text,options])
                        folder = owned_dir(owned_dir(cache[role]/'register-comparison')/identity)

                        expected = {'text':text,'seed':str(options['seed']),'ref_text':voice['transcript'],
                                    'cfg_scale':format(options.get('cfg_scale',1),'g')}
                        probes[role,unit['id'],name] = candidate(
                            folder,options['seed'],lambda: active().speech(text,voice=voice,**options),
                            expected,reference_sha256=voice['reference_sha256'],minimum=.2)
    guard()
    observe = reference_observations(store,python,model,second_model,{role:item[:2] for role,item in taken.items()})
    expected = {(role,unit['id']):unit['text']
                for role,entry in flagged.items() for unit in entry['units']}
    rows = observe_dialogue(store,python,model,second_model,probes,expected)
    guard()
    for role,entry in flagged.items():
        row = records[role]
        original_sha = row['voice']['reference_sha256']
        alternate = taken.get(role)
        attempt = attempts[role]
        spoken = []
        ratio = MIN_DIALOGUE_DROP.get(entry['basis'],1)
        for unit in entry['units']:
            checks = {name:rows.get((role,unit['id'],name)) for name in ('baseline','retry')}
            retry, base = checks['retry'],checks['baseline']
            complete = bool(retry and verified_dialogue(expected[role,unit['id']], retry['heard']))
            comparable = bool(base and retry and base['pitch_hz'] and retry['pitch_hz'])
            lower = bool(comparable and retry['pitch_hz']<base['pitch_hz']/ratio)
            spoken.append({'utterance':unit['id'],'source':unit['cast']['reading_parts'],'text':unit['text'],
                           'complete_retry_reading':complete,'lower_register':lower,**checks})
        replace = (alternate and verified_transcript(observe.get(role,[]))==(SCRIPT,'script')
                   and alternate[0]['wav_sha256'] not in used
                   and all(item['lower_register'] and item['complete_retry_reading'] for item in spoken))
        summary = {name:value for name,value in entry.items() if name!='units'}
        if entry['basis']=='comparable_cast':
            summary['peer_range_hz'] = entry['candidate_range_hz']
        summary.update(status='retry_selected' if replace else 'original_retained',
                       original_reference_sha256=original_sha,actual_lines=spoken,retry_attempt=attempt)
        if alternate:
            attempt['status'] = 'selected' if replace else 'speech_or_register_check_failed'
            summary.update(retry_reference_sha256=alternate[0]['wav_sha256'],retry_hz=alternate[2],
                           retry_observations=observe.get(role,[]))
        if replace:
            take,path,_ = alternate
            used.add(take['wav_sha256'])
            row.pop('prefix_source',None)
            row.update(take=take,observations=observe[role],transcript_verification='script',
                       voice={**row['voice'],'reference':str(path),'reference_sha256':take['wav_sha256'],
                              'transcript':SCRIPT,'seconds':take['seconds']})
        row['register_comparison'] = summary
        writejson(cache[role]/'verified.json',row)
        fault('after_cast_register_comparison')
