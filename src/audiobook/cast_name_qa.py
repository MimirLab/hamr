"""Verify speech when the only discrepancies are at printed cast names."""
from collections import defaultdict
from pathlib import Path
import re

from .core import key
from .dialogue_identity import NON_NAMES
from .pronunciation import SOURCE_WORD, name_observation_spellings, pronunciation_roles, words
from .qa_cache import model_fingerprint, observe_subset, reading
from .speech_compare import LEX, comparison_tokens, notation_observation, residual_edits

# CMUdict 74790861: M IH1 R AH0 / M IH1 R ER0. The distinct endings
# require a matching second transcription of the same audio.
NEAR_SPELLINGS = {('mira', 'mirror')}
ARTICLES = {'a','an','the'}
NAME_PARTICLES = {'da', 'das', 'de', 'del', 'di', 'dos', 'du', 'van', 'von'}
NAME_CASE_EXCLUSIONS = NON_NAMES | {'me', 'us', 'them', 'him', 'it', 'our', 'your', 'their'}
WORD_LINKS = ('-', '‐', '‑')


def name_roles(job):
    cast = job['plan'].get('full_cast') or {}
    names = {}
    for role in cast.get('roles', []):
        if role['id'].startswith('character:'):
            for name in (role['label'], *(role.get('aliases') or ())):
                names.setdefault(name.lower(), set()).add(role['id'])
    return pronunciation_roles(names)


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
    surface = name.replace('’',"'")
    stem = surface.removesuffix("'s")
    if (not stem.istitle() or stem.lower() not in role_names or other.removesuffix("'s") in role_names
            or (start and (expected[start-1].isalnum() or expected[start-1]=='_'))
            or (end<len(expected) and (expected[end].isalnum() or expected[end]=='_'))):
        return None
    if [index, other, surface.lower()] in name_observation_spellings(expected):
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


def competing_name_readback(unit, text, forms, blocks):
    """Check each changed name even if the readback also differs elsewhere."""
    reference = comparison_tokens(unit['text'])
    for edit in residual_edits(reference,comparison_tokens(text)):
        dispute = name_dispute(unit,{'comparison_text':text,'residual_word_edits':[edit]},forms,blocks)
        if dispute and dispute['different_cast_name']:
            return True
    return False


def mentioned_name_sites(unit, row, blocks, cast_names):
    """Find possible printed names for display in listening review."""
    edits = row.get('residual_word_edits', [])
    parts = (unit.get('cast') or {}).get('reading_parts', [])
    if (not parts or not edits or row.get('observation_warnings') or row.get('expected_intentional_event')
            or any(edit['operation'] != 'replace' for edit in edits)):
        return []
    text = unit['text']
    matches = list(LEX.finditer(text))
    surfaces = [match[0] for match in matches]
    tokens = [surface.lower().replace('’', "'") for surface in surfaces]
    if tokens != comparison_tokens(text) or len(tokens) < 3:
        return []
    witnesses = [' '.join(blocks[part['block']]['source'][part['start']:part['end']].split())
                 for part in parts if part.get('block') in blocks]

    def has_name_case(surface):
        return len(surface) > 1 and surface.isalpha() and surface.istitle()

    candidates = []
    for index, surface in enumerate(surfaces):
        if ((candidates and index < candidates[-1][1]) or not has_name_case(surface)
                or tokens[index] in NAME_CASE_EXCLUSIONS):
            continue
        end = index + 1
        if (index + 2 < len(tokens) and tokens[index+1] in NAME_PARTICLES
                and has_name_case(surfaces[index+2])
                and all(text[matches[i].end():matches[i+1].start()].isspace() for i in (index,index+1))):
            end = index + 3
        # Single title-cased words require an interior position after ordinary
        # words. A sentence opener or a heading alone supplies no name evidence.
        elif (index == 0 or not surfaces[index-1].islower()
              or not text[matches[index-1].end():matches[index].start()].isspace()):
            continue
        start_pos, end_pos = matches[index].start(), matches[end-1].end()
        if text[start_pos-1:start_pos] in WORD_LINKS or text.startswith(WORD_LINKS, end_pos):
            continue
        printed = ' '.join(surfaces[index:end])
        if any(re.search(r"(?<![\w'’])"+re.escape(printed)+r"(?![\w'’])", part) for part in witnesses):
            candidates.append((index,end,printed))

    result = []
    for edit in edits:
        first,last = edit['expected_token_range']
        matches = [(start,end,name) for start,end,name in candidates if start <= first < last <= end]
        if len(matches) != 1:
            return []
        start,end,name = matches[0]
        replacement = ' '.join(tokens[start:first] + edit['observed'] + tokens[last:end])
        if replacement in cast_names or ' '.join(edit['observed']) in cast_names:
            return []
        result.append(name)
    return list(dict.fromkeys(result))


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
    identity,observations = observe_subset(store,job,[(unit,row) for unit,row,_ in targets],python,model,identities,
                                           label='Speech QA name checks',saved=saved_observer,recheck=recheck,
                                           stage='cast_names')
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
            challenged.append((unit,row))

    if not challenged:
        return identity,None
    identities.add(model_fingerprint(identity))
    third = None
    if not recheck and primary.get('profile')=='fluid-int8' and (configuration:=configured(store)):
        third = Path(configuration['model'])
    challenger,observations = observe_subset(store,job,challenged,python,third,identities,
                                             label='Speech QA independent name checks',saved=saved_challenger,
                                             recheck=recheck,stage='cast_name_confirmation')
    for unit,row in challenged:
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
