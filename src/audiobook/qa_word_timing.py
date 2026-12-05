"""Confirm complete source words when coarse timestamps miss the recorded boundary."""
from pathlib import Path

from . import checks_setup, qa_cache
from .core import Error,key
from .jobs import clip_key,valid_take
from .speech_compare import comparison_tokens,mathematical_markers,notation_observation


WORKER = Path(__file__).with_name('qa_timed_worker.py')
MAX_TAKES = 32
SHORT_TAKE_SECONDS = 1.25
WORD_TIME_TOLERANCE = .25


def complete_timed_reading(unit, row, raw, roles):
    words = raw['segments']
    limit = row['audio_seconds'] + WORD_TIME_TOLERANCE
    if (not words or not any(word['end']>word['start'] for word in words)
            or any(not word['text'] or not 0<=word['start']<=word['end']<=limit for word in words)
            or any(right['start']<left['start'] or right['end']<left['end']
                   for left,right in zip(words,words[1:]))):
        return False
    expected = unit['text']
    spoken = notation_observation(expected,raw['text'],name_roles=roles)
    return (comparison_tokens(spoken)==comparison_tokens(expected)
            and mathematical_markers(spoken)==mathematical_markers(expected))


def check_words(store, job, disputes, roles, primary, python, model, coarse, *, saved, recheck):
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
    untimed, short = [], []
    for unit, row in disputes:
        if (row['flags'] not in ([qa.RESIDUAL_WORD_REVIEW],[qa.WORD_ERROR_REVIEW])
                or row['observation_warnings'] or row['listening_findings'] or 'cast_name_dispute' in row
                or any(unit.get(field) for field in ('performance','reaction','fragment_echo'))
                or qa.boundary_confirmation(job,unit,required)):
            continue
        clip = clip_key(unit,job)
        receipt = valid_take(store,job,unit,clip)
        if not receipt or receipt['sha256']!=row['pcm_sha256']:
            raise Error('qa_clip_changed','PCM changed before word timing could be checked.')
        raw = qa_cache.read_observation(store,clip,receipt,coarse) if coarse else None
        if raw is not None:
            if not qa_cache.reading(unit,row,raw,roles,coarse)['timing_valid']:
                untimed.append((unit,row))
        elif row['audio_seconds']<=SHORT_TAKE_SECONDS:
            short.append((unit,row))
    selected = []
    clips = set()
    for unit,row in [*untimed,*short]:
        clip = clip_key(unit,job)
        if clip not in clips and len(clips)==MAX_TAKES:
            continue
        clips.add(clip)
        selected.append((unit,row))
    first, observations = qa_cache.observe_subset(
        store,job,selected,python,model,{qa_cache.model_fingerprint(primary)},
        label='Speech QA word timing',saved=saved.get('first'),recheck=recheck,stage='word_timing',worker=WORKER)
    if not first:
        return {}
    recovered = [(unit,row) for unit,row in selected
                 if unit['id'] in observations and complete_timed_reading(unit,row,observations[unit['id']],roles)]
    second, confirmations = qa_cache.observe_subset(
        store,job,recovered,python,Path(extra) if extra else None,
        {qa_cache.model_fingerprint(primary),qa_cache.model_fingerprint(first)},
        label='Speech QA independent word timing',saved=saved.get('second'),recheck=recheck,
        stage='independent_word_timing',worker=WORKER)
    for unit,row in recovered:
        uid = unit['id']
        if uid in confirmations and complete_timed_reading(unit,row,confirmations[uid],roles):
            row['word_timing_resolution'] = {
                'pcm_sha256':row['pcm_sha256'],'original_comparison_text':row['comparison_text'],
                'observations':[{'observer_sha256':key(identity),'observation':data[uid]}
                                for identity,data in ((first,observations),(second,confirmations))]}
    return {name:identity for name,identity in (('coarse',coarse),('first',first),('second',second))
            if identity}
