"""Use bounded timing evidence to confirm the complete source reading."""
from pathlib import Path

from . import checks_setup, qa_cache
from .core import Error,key
from .jobs import clip_key,valid_take
from .speech_compare import comparison_tokens,mathematical_markers,notation_observation


WORKER = Path(__file__).with_name('qa_timed_worker.py')
MAX_TAKES = 32
SHORT_TAKE_SECONDS = 1.25
WORD_TIME_TOLERANCE = .25


def bounded_segments(row, raw):
    segments = raw['segments']
    limit = row['audio_seconds'] + WORD_TIME_TOLERANCE
    return (bool(segments) and any(segment['end']>segment['start'] for segment in segments)
            and all(segment['text'] and 0<=segment['start']<=segment['end']<=limit for segment in segments)
            and all(right['start']>=left['start'] and right['end']>=left['end']
                    for left,right in zip(segments,segments[1:])))


def complete_timed_reading(unit, row, raw, roles):
    if not bounded_segments(row,raw):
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
    primary_model = qa_cache.model_fingerprint(primary)
    coarse_model = qa_cache.model_fingerprint(coarse) if coarse else None
    untimed, short, coarse_matches = [], [], []
    readings = {}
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
            elif (coarse_model and coarse_model!=primary_model
                  and complete_timed_reading(unit,row,raw,roles)):
                coarse_matches.append((unit,row))
                readings[unit['id']] = coarse,raw
        elif row['audio_seconds']<=SHORT_TAKE_SECONDS:
            short.append((unit,row))
    selected = []
    clips = set()
    # Reuse an exact readback first so one extra model can settle the passage.
    for unit,row in [*coarse_matches,*untimed,*short]:
        clip = clip_key(unit,job)
        if clip not in clips and len(clips)==MAX_TAKES:
            continue
        clips.add(clip)
        selected.append((unit,row))
    needs_word_boundaries = [(unit,row) for unit,row in selected if unit['id'] not in readings]
    first, observations = qa_cache.observe_subset(
        store,job,needs_word_boundaries,python,model,{primary_model},
        label='Speech QA word timing',saved=saved.get('first'),recheck=recheck,stage='word_timing',worker=WORKER)
    readings.update({uid:(first,raw) for uid,raw in observations.items()})
    if not readings:
        return {}
    recovered = [(unit,row) for unit,row in selected
                 if unit['id'] in readings and complete_timed_reading(unit,row,readings[unit['id']][1],roles)]
    existing = {primary_model}
    if first:
        existing.add(qa_cache.model_fingerprint(first))
    elif coarse_model:
        existing.add(coarse_model)
    second, confirmations = qa_cache.observe_subset(
        store,job,recovered,python,Path(extra) if extra else None,
        existing,
        label='Speech QA independent word timing',saved=saved.get('second'),recheck=recheck,
        stage='independent_word_timing',worker=WORKER)
    for unit,row in recovered:
        uid = unit['id']
        witness, raw = readings[uid]
        if (uid in confirmations and qa_cache.model_fingerprint(witness)!=qa_cache.model_fingerprint(second)
                and complete_timed_reading(unit,row,confirmations[uid],roles)):
            row['word_timing_resolution'] = {
                'pcm_sha256':row['pcm_sha256'],'original_comparison_text':row['comparison_text'],
                'observations':[{'observer_sha256':key(identity),'observation':evidence}
                                for identity,evidence in ((witness,raw),(second,confirmations[uid]))]}
    return {name:identity for name,identity in (('coarse',coarse),('first',first),('second',second))
            if identity}
