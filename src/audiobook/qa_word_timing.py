"""Use bounded timing evidence to confirm the complete source reading."""
from pathlib import Path

import numpy as np

from . import checks_setup, qa_cache
from .cast_name_qa import competing_name_readback, pronunciation_forms
from .chapter_spelling import body_compound_observation, split_sites
from .continued_dialogue import QUIET_PEAK, quiet_intervals
from .core import Error, RATE, digest, key
from .jobs import clip_key,valid_take
from .speech_compare import comparison_tokens,mathematical_markers,notation_observation


WORKER = Path(__file__).with_name('qa_timed_worker.py')
MAX_TAKES = 32
SHORT_TAKE_SECONDS = 1.25
WORD_TIME_TOLERANCE = .25
COMPOUND_PAUSE_SAMPLES = RATE * 120 // 1000


def bounded_segments(row, raw):
    segments = raw['segments']
    limit = row['audio_seconds'] + WORD_TIME_TOLERANCE
    return (bool(segments) and any(segment['end']>segment['start'] for segment in segments)
            and all(segment['text'] and 0<=segment['start']<=segment['end']<=limit for segment in segments)
            and all(right['start']>=left['start'] and right['end']>=left['end']
                    for left,right in zip(segments,segments[1:])))


def complete_timed_reading(unit, row, raw, roles, *, exact_names=False, protected_compounds=()):
    if not bounded_segments(row,raw):
        return False
    expected = unit['text']
    spoken = raw['text'] if exact_names else notation_observation(expected,raw['text'],name_roles=roles,protected_compounds=protected_compounds)
    return (comparison_tokens(spoken)==comparison_tokens(expected)
            and mathematical_markers(spoken)==mathematical_markers(expected))


def compound_candidate(unit, row, coarse, spellings):
    if not bounded_segments(row,coarse):
        return None
    first = qa_cache.audible_text(row,row['audio_seconds'])
    second = qa_cache.audible_text(coarse,row['audio_seconds'])
    heard = comparison_tokens(first)
    if comparison_tokens(second)!=heard:
        return None
    _, proof = body_compound_observation(unit,first,spellings,corroborated=True)
    if not proof:
        return None
    markers = mathematical_markers(unit['text'])
    if mathematical_markers(first)==markers==mathematical_markers(second):
        return heard,proof


def compound_intervals(unit, row, raw, heard):
    if (not bounded_segments(row,raw) or comparison_tokens(raw['text'])!=heard
            or mathematical_markers(raw['text'])!=mathematical_markers(unit['text'])):
        return None
    words = raw['segments']
    texts = [word['text'] for word in words]
    intervals = []
    for site,pair in split_sites(comparison_tokens(unit['text']),heard):
        start,end = site['observed_token_range']
        matches = [
            index for index,(left,right) in enumerate(zip(texts,texts[1:]))
            if all(comparison_tokens(text)==[token] for text,token in zip((left,right),pair))
            and comparison_tokens(' '.join(texts[:index]))==heard[:start]
            and comparison_tokens(' '.join(texts[index+2:]))==heard[end:]
        ]
        if len(matches)!=1:
            return None
        (index,) = matches
        left,right = words[index:index+2]
        if not all(word['end']>word['start'] for word in (left,right)):
            return None
        # A recognizer can close a timestamp gap across real silence. Use its
        # word midpoints to find the seam, then measure the recording itself.
        intervals.append([round((word['start']+word['end'])*RATE/2) for word in (left,right)])
    return intervals


def continuous_compound(store, job, unit, row, raw, candidate):
    heard,source = candidate
    if not (intervals:=compound_intervals(unit,row,raw,heard)):
        return None
    clip = clip_key(unit,job)
    data = (store.root/'clips'/clip/'audio.pcm').read_bytes()
    if digest(data)!=row['pcm_sha256']:
        raise Error('qa_clip_changed','PCM changed during compound word timing.')
    pcm = np.frombuffer(data,dtype='<i2').astype(np.int32)
    pauses = []
    for begin,end in intervals:
        if not 0<=begin<end<=len(pcm):
            return None
        longest = max((b-a for a,b in quiet_intervals(pcm,begin,end,QUIET_PEAK)),default=0)
        if longest>=COMPOUND_PAUSE_SAMPLES:
            return None
        pauses.append({'sample_range':[begin,end],'longest_quiet_samples':longest})
    return {'source':source,'seams':pauses,'maximum_quiet_samples':COMPOUND_PAUSE_SAMPLES}


def check_words(store, job, disputes, roles, primary, python, model, coarse, *, saved, recheck,
                compound_spellings):
    from . import qa

    extra = (checks_setup.configured(store) or {}).get('word_timing_model') if not recheck else None
    if (recheck and not saved) or (not recheck and (
            not model or not isinstance(extra,str) or not (Path(extra)/'model.bin').is_file())):
        return {}
    coarse = coarse or saved.get('coarse')
    if not recheck and coarse is None:
        try:
            coarse = qa_cache.observer_identity(python,model,Path(qa_cache.__file__).with_name('qa_worker.py'))
        except (Error,OSError,ValueError):
            return {}
    required = qa.retaken_boundary_checks(job)
    primary_model = qa_cache.model_fingerprint(primary)
    coarse_model = qa_cache.model_fingerprint(coarse) if coarse else None
    first_observer = saved.get('first') if recheck else None
    confirmation_observer = saved.get('second') if recheck else None
    untimed, short, coarse_matches, compounds = [], [], [], []
    readings = {}
    receipts = {}
    compound_matches = {}
    name_matches = set()
    forms = None
    for unit, row in disputes:
        if (row['flags'] not in ([qa.RESIDUAL_WORD_REVIEW],[qa.WORD_ERROR_REVIEW])
                or row['observation_warnings'] or row['listening_findings']
                or any(unit.get(field) for field in ('performance','reaction','fragment_echo'))
                or qa.boundary_confirmation(job,unit,required)):
            continue
        name = row.get('cast_name_dispute')
        if name:
            readback = name.get('second_observation') or {}
            if (name['different_cast_name'] or not coarse_model or coarse_model==primary_model
                    or readback.get('observer_sha256')!=key(coarse) or not readback.get('matches_reading')):
                continue
        clip = clip_key(unit,job)
        receipt = valid_take(store,job,unit,clip)
        if not receipt or receipt['sha256']!=row['pcm_sha256']:
            raise Error('qa_clip_changed','PCM changed before word timing could be checked.')
        receipts[unit['id']] = (clip,receipt)
        # A cache-only recheck should spend its take budget on available evidence.
        if confirmation_observer and qa_cache.read_observation(store,clip,receipt,confirmation_observer) is None:
            continue
        raw = qa_cache.read_observation(store,clip,receipt,coarse) if coarse else None
        if name:
            if not raw or not complete_timed_reading(unit,row,raw,roles,exact_names=True):
                continue
            if forms is None:
                forms = pronunciation_forms(job,roles)
                blocks = {block['id']:block['source'] for block in job['document']['blocks']}
            if ((challenger:=name.get('third_observation'))
                    and competing_name_readback(unit,challenger['text'],forms,blocks)):
                continue
            coarse_matches.append((unit,row))
            readings[unit['id']] = coarse,raw
            name_matches.add(unit['id'])
            continue
        if raw is not None:
            if not qa_cache.reading(unit,row,raw,roles,coarse)['timing_valid']:
                untimed.append((unit,row))
            elif (coarse_model and coarse_model!=primary_model
                  and complete_timed_reading(unit,row,raw,roles,protected_compounds=compound_spellings[0])):
                coarse_matches.append((unit,row))
                readings[unit['id']] = coarse,raw
            elif (coarse_model and coarse_model!=primary_model
                  and (candidate:=compound_candidate(unit,row,raw,compound_spellings))):
                compounds.append((unit,row))
                compound_matches[unit['id']] = candidate
                readings[unit['id']] = coarse,raw
        elif first_observer and qa_cache.read_observation(store,clip,receipt,first_observer) is not None:
            untimed.append((unit,row))
        elif row['audio_seconds']<=SHORT_TAKE_SECONDS:
            short.append((unit,row))
    if not recheck:
        try:
            if readings or untimed or short:
                confirmation_observer = qa_cache.observer_identity(python,Path(extra),WORKER)
            if untimed or short:
                first_observer = qa_cache.observer_identity(python,model,WORKER)
        except (Error,OSError,ValueError):
            # The observation stage can still use any valid reading it can obtain.
            pass
    selected = []
    new_work = set()
    # Reuse an exact readback first so one extra model can settle the passage.
    for unit,row in [*coarse_matches,*compounds,*untimed,*short]:
        uid = unit['id']
        clip,receipt = receipts[uid]
        if not recheck and clip not in new_work:
            first_reading = readings.get(uid)
            if first_reading is None and first_observer:
                first_reading = (first_observer,qa_cache.read_observation(store,clip,receipt,first_observer))
            needs_check = first_reading is None or first_reading[1] is None
            if not needs_check:
                identity,raw = first_reading
                eligible = (uid in compound_matches or complete_timed_reading(
                    unit,row,raw,roles,exact_names=uid in name_matches,protected_compounds=compound_spellings[0]))
                needs_check = eligible and (confirmation_observer is None or (
                    qa_cache.model_fingerprint(confirmation_observer) not in
                    {primary_model,qa_cache.model_fingerprint(identity)}
                    and qa_cache.read_observation(store,clip,receipt,confirmation_observer) is None))
            if needs_check:
                if len(new_work)==MAX_TAKES:
                    continue
                new_work.add(clip)
        selected.append((unit,row))
    needs_word_boundaries = [(unit,row) for unit,row in selected if unit['id'] not in readings]
    first, observations = qa_cache.observe_subset(
        store,job,needs_word_boundaries,python,model,{primary_model},
        label='Speech QA word timing',saved=first_observer,recheck=recheck,stage='word_timing',worker=WORKER)
    readings.update({uid:(first,raw) for uid,raw in observations.items()})
    if not readings:
        return {}
    recovered = [(unit,row) for unit,row in selected if unit['id'] in readings and (
        unit['id'] in compound_matches or complete_timed_reading(
            unit,row,readings[unit['id']][1],roles,exact_names=unit['id'] in name_matches,protected_compounds=compound_spellings[0]))]
    existing = {primary_model}
    if first:
        existing.add(qa_cache.model_fingerprint(first))
    elif coarse_model:
        existing.add(coarse_model)
    second, confirmations = qa_cache.observe_subset(
        store,job,recovered,python,Path(extra) if extra else None,
        existing,
        label='Speech QA independent word timing',saved=confirmation_observer,recheck=recheck,
        stage='independent_word_timing',worker=WORKER)
    for unit,row in recovered:
        uid = unit['id']
        witness, raw = readings[uid]
        if uid not in confirmations or qa_cache.model_fingerprint(witness)==qa_cache.model_fingerprint(second):
            continue
        confirmation = confirmations[uid]
        detail = {}
        if candidate:=compound_matches.get(uid):
            proof = continuous_compound(store,job,unit,row,confirmation,candidate)
            if not proof:
                continue
            detail['chapter_compound'] = proof
        elif not complete_timed_reading(unit,row,confirmation,roles,exact_names=uid in name_matches,protected_compounds=compound_spellings[0]):
            continue
        row['word_timing_resolution'] = {
            **detail,'pcm_sha256':row['pcm_sha256'],'original_comparison_text':row['comparison_text'],
            'observations':[{'observer_sha256':key(identity),'observation':evidence}
                            for identity,evidence in ((witness,raw),(second,confirmation))]}
    return {name:identity for name,identity in (('coarse',coarse),('first',first),('second',second))
            if identity}
