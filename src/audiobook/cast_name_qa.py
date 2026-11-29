"""Verify speech when the only discrepancies are at printed cast names."""
from collections import defaultdict
from pathlib import Path
import re
import sys

from .core import Error, key
from .jobs import clip_key, valid_take
from .pronunciation import SOURCE_WORD, name_observation_spellings, words
from .qa_cache import (BATCH_SIZE, audible_text, model_fingerprint, observer_identity,
                       read_observation, recognize, write_observation)
from .speech_compare import comparison_tokens, notation_observation

# CMUdict 74790861: M IH1 R AH0 / M IH1 R ER0. The distinct endings
# require a matching second transcription of the same audio.
NEAR_SPELLINGS = {('mira', 'mirror')}
ARTICLES = {'a','an','the'}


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


def pronunciation_forms(job, role_names):
    forms = defaultdict(list)
    for name,roles in role_names.items():
        tokens = comparison_tokens(name)
        if tokens:
            forms[tuple(tokens)].append((name,name,roles))
            possessive = name+"'s"
            forms[tuple(comparison_tokens(possessive))].append((possessive,possessive,roles))
    for source,spoken in job['plan'].get('aliases',{}).items():
        name = source.casefold().replace('’',"'")
        roles = role_names.get(name.removesuffix("'s"),())
        if len(roles)==1 and (tokens:=comparison_tokens(spoken)):
            forms[tuple(tokens)].append((source,spoken,roles))
    return forms


def name_pattern(form):
    surface = re.escape(form.replace('’',"'")).replace("'","['’]")
    return re.compile(r"(?<![\w'’])"+surface+r"(?![\w'’])",re.I)


def name_capitalized(surface):
    return any(word[0].isupper() and word.casefold() not in ARTICLES for word in surface.split())


def printed_name(source, spoken, text, prefix, suffix, parts):
    authored = name_pattern(source)
    uses_override = source.casefold()!=spoken.casefold()
    occurrences = list(name_pattern(spoken).finditer(text))
    witnesses = [m[0] for part in parts for m in authored.finditer(part) if name_capitalized(m[0])]
    if not witnesses or (uses_override and len(witnesses)!=len(occurrences)):
        return None
    for index,match in enumerate(occurrences):
        if not uses_override and not name_capitalized(match[0]):
            continue
        if (comparison_tokens(text[:match.start()])==prefix
                and comparison_tokens(text[match.end():])==suffix):
            if uses_override:
                return witnesses[index]
            return next((source for source in witnesses if source==match[0]),witnesses[0])
    return None


def name_site(site, text, tokens, observed, parts, forms, width):
    start,end = site['expected_token_range']
    first,last = site['observed_token_range']
    heard = tuple(observed[first:last])
    matches = {}
    # A verifier can change one word of a printed name while transcribing
    # its title or other components correctly. Require those same neighbors.
    for left in range(max(0,end-width),start+1):
        for right in range(end,min(len(tokens),left+width)+1):
            entries = forms.get(tuple(tokens[left:right]))
            if not entries or first<start-left:
                continue
            full_heard = tuple(tokens[left:start])+heard+tuple(tokens[end:right])
            if tokens[left] in ARTICLES and full_heard[:1]!=(tokens[left],):
                continue
            if tuple(observed[first-(start-left):last+(right-end)])!=full_heard:
                continue
            for source,spoken,roles in entries:
                name = printed_name(source,spoken,text,tokens[:left],tokens[right:],parts)
                if name is None:
                    continue
                competing = any(other!=roles for form in (heard,full_heard) for _,_,other in forms.get(form,()))
                matches.setdefault(right-left,{})[name.casefold()] = {
                    'printed':name,'recognized':' '.join(full_heard),'different_cast_name':competing}
    if not matches or len(names:=matches[max(matches)])!=1:
        return None
    return next(iter(names.values()))


def name_dispute(unit, row, forms, blocks):
    """Bind every differing word site to the corresponding planned and printed name."""
    edits = row.get('residual_word_edits',[])
    if (not edits or not forms or row.get('observation_warnings') or row.get('expected_intentional_event')
            or any(site['operation']!='replace' for site in edits)):
        return None
    text = unit['text']
    tokens = comparison_tokens(text)
    parts = [blocks[part['block']][part['start']:part['end']]
             for part in (unit.get('cast') or {}).get('reading_parts',[]) if part.get('block') in blocks]
    observed = comparison_tokens(row['comparison_text'])
    width = max(map(len,forms))
    sites = [name_site(site,text,tokens,observed,parts,forms,width) for site in edits]
    if None in sites:
        return None
    if len(sites)==1:
        return sites[0]
    return {'printed':', '.join(dict.fromkeys(site['printed'] for site in sites)),
            'recognized':', '.join(site['recognized'] for site in sites),
            'different_cast_name':any(site['different_cast_name'] for site in sites),'sites':sites}


def observe_disputes(store,job,targets,python,model,existing,*,saved=None,recheck=False):
    if not targets or (model is None and saved is None):
        return None,{}
    try:
        identity = saved if saved is not None else observer_identity(
            python, model, Path(__file__).with_name('qa_worker.py'))
    except (Error, OSError, ValueError):
        return None,{}
    if not isinstance(identity, dict):
        return None,{}
    fingerprint = model_fingerprint(identity)
    if not fingerprint or None in existing or fingerprint in existing:
        return None,{}

    observations, pending, requested = {}, {}, {}
    for unit, row, _ in targets:
        k = clip_key(unit, job)
        receipt = valid_take(store, job, unit, k)
        if not receipt or receipt['sha256'] != row['pcm_sha256']:
            raise Error('qa_clip_changed', 'PCM changed during cast name confirmation.')
        if k not in observations and k not in pending:
            if raw := read_observation(store, k, receipt, identity):
                observations[k] = raw
            elif not recheck:
                pending[k] = ({'utterance': unit['id'], 'path': str(store.root/'clips'/k/'audio.pcm')}, receipt, unit)
        requested[unit['id']] = k
    work = list(pending.items())
    total = len(observations)+len(work)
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
        print(f'Speech QA name checks: {len(observations)}/{total} saved takes.',
              file=sys.stderr,flush=True)
    return identity,{uid:observations[k] for uid,k in requested.items() if k in observations}


def reading(unit,row,raw,role_names,identity):
    text = audible_text(raw,row['audio_seconds'])
    timing_valid = not any(seg['start']>=row['audio_seconds']+.1 or seg['end']>row['audio_seconds']+1
                           for seg in raw['segments'])
    compared = notation_observation(unit['text'],text,name_roles=role_names)
    exact = timing_valid and comparison_tokens(compared)==comparison_tokens(unit['text'])
    return {'observer_sha256':key(identity),'text':text,'matches_reading':exact,'timing_valid':timing_valid}


def check_spellings(store, job, disputes, role_names, primary, python, model, *, saved_observer=None,
                    saved_challenger=None,recheck=False):
    """Leave literal observations intact and verify a disputed name on its exact take."""
    if not role_names:
        return None,None
    from .checks_setup import configured

    targets = []
    forms = pronunciation_forms(job,role_names)
    blocks = {block['id']:block['source'] for block in job.get('document',{}).get('blocks',[])}
    for unit,row in disputes:
        candidate = spelling_candidate(unit,row,role_names)
        if candidate and candidate['kind']=='same_dictionary_pronunciation':
            row['cast_name_resolution'] = candidate
            continue
        if detail:=name_dispute(unit,row,forms,blocks):
            row['cast_name_dispute'] = detail
        if candidate or detail:
            targets.append((unit,row,candidate))
    identities = {model_fingerprint(primary)}
    identity,observations = observe_disputes(store,job,targets,python,model,identities,
                                            saved=saved_observer,recheck=recheck)
    challenged = []
    for unit,row,candidate in targets:
        if (raw:=observations.get(unit['id'])) is None:
            continue
        result = reading(unit,row,raw,role_names,identity)
        detail = row.get('cast_name_dispute')
        if detail:
            detail['second_observation'] = result
        if candidate and result['timing_valid'] and words(unit['text'])==words(result['text']):
            row['cast_name_resolution'] = {**candidate, 'observer_sha256':key(identity),'observation':raw}
        elif detail and result['matches_reading'] and not detail['different_cast_name']:
            challenged.append((unit,row,None))

    if not challenged:
        return identity,None
    identities.add(model_fingerprint(identity))
    third = None
    if not recheck and primary.get('profile')=='fluid-int8' and (configuration:=configured(store)):
        third = Path(configuration['model'])
    challenger,observations = observe_disputes(store,job,challenged,python,third,identities,
                                               saved=saved_challenger,recheck=recheck)
    for unit,row,_ in challenged:
        if (raw:=observations.get(unit['id'])) is None:
            continue
        detail = row['cast_name_dispute']
        result = reading(unit,row,raw,role_names,challenger)
        detail['third_observation'] = result
        if result['matches_reading']:
            row['cast_name_resolution'] = {'kind':'corroborated_name_reading','expected':detail['printed'],
                'observed':detail['recognized'],'readings':[detail['second_observation'],result]}
            if sites:=detail.get('sites'):
                row['cast_name_resolution']['sites'] = sites
    return identity,challenger
