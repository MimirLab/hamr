"""Resolve a lone spelling discrepancy at a printed cast name."""
from pathlib import Path

from .core import Error, key
from .jobs import clip_key, valid_take
from .pronunciation import SOURCE_WORD, name_observation_spellings, words
from .qa_cache import (BATCH_SIZE, audible_text, model_fingerprint, observer_identity,
                       read_observation, recognize, write_observation)

# CMUdict 74790861: M IH1 R AH0 / M IH1 R ER0. The distinct endings
# require a matching second transcription of the same audio.
NEAR_SPELLINGS = {('mira', 'mirror')}


def name_roles(job):
    cast = job['plan'].get('full_cast') or {}
    names = {}
    for role in cast.get('roles', []):
        if role['id'].startswith('character:'):
            for name in (role['label'], *(role.get('aliases') or ())):
                names.setdefault(name.lower(), set()).add(role['id'])
    return names


def spelling_candidate(unit, row, role_names):
    if (not (unit.get('cast') or {}).get('reading_parts') or row['word_errors'] != 1
            or row['observation_warnings'] or row.get('expected_intentional_event')):
        return None
    expected = unit['text']
    printed = list(SOURCE_WORD.finditer(expected))
    heard = words(row['comparison_text'])
    if len(printed) != len(heard):
        return None
    differences = [(i, match[0], actual) for i, (match, actual) in enumerate(zip(printed, heard))
                   if match[0].lower().replace('’', "'") != actual]
    if len(differences) != 1:
        return None
    index, name, other = differences[0]
    start, end = printed[index].span()
    if (not name.istitle() or name.lower() not in role_names or other in role_names
            or (start and (expected[start-1].isalnum() or expected[start-1]=='_'))
            or (end<len(expected) and (expected[end].isalnum() or expected[end]=='_'))):
        return None
    if [index, other, name.lower()] in name_observation_spellings(expected):
        return {'kind': 'same_dictionary_pronunciation', 'expected': name, 'observed': other}
    if len(heard)>1 and (name.lower(), other) in NEAR_SPELLINGS:
        return {'kind': 'confirmed_by_independent_transcript', 'expected': name, 'observed': other}
    return None


def check_spellings(store, job, disputes, role_names, primary, python, model, *, saved_observer=None, recheck=False):
    """Attach narrowly supported resolutions and leave the raw ASR evidence intact."""
    if not role_names:
        return None
    needs_observation = []
    for unit, row in disputes:
        candidate = spelling_candidate(unit, row, role_names)
        if not candidate:
            continue
        if candidate['kind'] == 'same_dictionary_pronunciation':
            row['cast_name_resolution'] = candidate
        else:
            needs_observation.append((unit, row, candidate))
    if not needs_observation or (model is None and saved_observer is None):
        return None

    try:
        identity = saved_observer if saved_observer is not None else observer_identity(
            python, model, Path(__file__).with_name('qa_worker.py'))
    except (Error, OSError, ValueError):
        return None
    if not isinstance(identity, dict):
        return None
    fingerprint = model_fingerprint(identity)
    if not fingerprint or not model_fingerprint(primary) or fingerprint == model_fingerprint(primary):
        return None

    observations, pending, targets = {}, {}, []
    for unit, row, candidate in needs_observation:
        k = clip_key(unit, job)
        receipt = valid_take(store, job, unit, k)
        if not receipt or receipt['sha256'] != row['pcm_sha256']:
            raise Error('qa_clip_changed', 'PCM changed during cast name confirmation.')
        if k not in observations and k not in pending:
            if raw := read_observation(store, k, receipt, identity):
                observations[k] = raw
            elif not recheck:
                pending[k] = ({'utterance': unit['id'], 'path': str(store.root/'clips'/k/'audio.pcm')}, receipt, unit)
        targets.append((k, unit, row, candidate))
    work = list(pending.items())
    for offset in range(0, len(work), BATCH_SIZE):
        batch = work[offset:offset+BATCH_SIZE]
        try:
            recognized = recognize(python, model, [clip for _,(clip,_,_) in batch])
        except Error:
            break
        for (k, (_, receipt, unit)), raw in zip(batch, recognized, strict=True):
            latest = valid_take(store, job, unit, k)
            if not latest or latest['sha256'] != receipt['sha256']:
                raise Error('qa_clip_changed', 'PCM changed during cast name confirmation.')
            write_observation(store, k, latest, identity, raw)
            observations[k] = raw

    for k, unit, row, candidate in targets:
        raw = observations.get(k)
        if raw and words(unit['text']) == words(audible_text(raw, row['audio_seconds'])) and not any(
                seg['start'] >= row['audio_seconds']+.1 or seg['end'] > row['audio_seconds']+1
                for seg in raw['segments']):
            row['cast_name_resolution'] = {**candidate, 'observer_sha256': key(identity), 'observation': raw}
    return identity
