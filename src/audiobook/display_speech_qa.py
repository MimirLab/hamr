"""Recognize alternate transcript notation at exact Game Interface readings."""
from collections import Counter
import re

from .cast_displays import LABEL_PROTECTED, ROLE
from .core import digest, key
from .interface_readings import EMPTY_FIELD, EMPTY_LABEL, RARITY, detailed_progression, progression
from .spoken_forms import roman
from .speech_compare import comparison_tokens, mathematical_markers, notation_observation
from .typed_readings import PROGRESSION_KINDS, ROMAN_VALUE, expand


RANK_DASH = re.compile(r'(?<=[0-9])[ \t]*[-–—][ \t]*(?=[0-9])')
PANEL_HEADING = re.compile(r'[A-Z][a-z]+(?:[ \t]+[A-Z][a-z]+){1,3}')
PANEL_FIRST_FIELD = re.compile(r'(?:Class|Race|Type|Signature Title):|Essence Level[ \t]+(?=[0-9])',re.I)
PANEL_RANKED_LABEL = re.compile(
    rf"(?P<name>[A-Z][\w'’\-]*(?:[ \t]+[A-Z][\w'’\-]*){{0,7}})[ \t]+(?P<rank>{ROMAN_VALUE})"
    rf"(?:[ \t]+\((?P<rarity>{RARITY})\))?")
PLANNED_EMPTY = re.compile(rf"(?<![\w'’])(?P<label>{EMPTY_LABEL}):[ \t]*N(?:/|[ \t]+)A(?![\w'’])",re.I)
OBSERVED_EMPTY = re.compile(rf"(?<![\w'’])(?P<label>(?i:{EMPTY_LABEL}))[ \t:.,]+(?P<value>N\.A\.?|NA)(?![\w'’])")


def display_sources(job):
    if not job['plan'].get('full_cast'):
        return {}
    return {block['id']:block['source'] for block in job['document']['blocks']
            if block['role']=='body' and not block.get('issue')
            and not any(span['kind'] in LABEL_PROTECTED
                        for span in block['locator'].get('inline_semantics',()))}


def transition_sources(job):
    return {block:source for block,source in display_sources(job).items() if '->' in source or '→' in source}


def full_source(span, sources):
    if (source:=sources.get(span['block'])) is None:
        return None
    printed = source.strip()
    if (span.get('start')==len(source)-len(source.lstrip()) and span.get('end')==len(source.rstrip())
            and span.get('sha256')==digest(printed.encode())):
        return printed
    return None


def printed_transition(source):
    """Return the spoken connector's position in a complete typed reading."""
    prepared,edits = expand(source,kinds=PROGRESSION_KINDS,progression=True)
    if len(edits)==1:
        edit = edits[0]
        start,reading,kind = edit['input_start'],edit['spoken'],edit['kind']
    elif not edits and (display:=progression(source) or detailed_progression(source)):
        match,reading = display
        start,kind = match.start(),'display_progression'
        prepared = source[:start]+reading+source[match.end():]
    else:
        return None
    left,connector,_ = reading.partition(' to ')
    if connector:
        return prepared,len(comparison_tokens(source[:start]+left)),kind
    return None


def transition_observation(unit, observed, sources):
    """Keep both endpoints and the complete printed reading at the connector."""
    cast = unit.get('cast',{})
    spans = cast.get('evidence',())
    if cast.get('speaker')!=ROLE or len(spans)!=1:
        return observed,None
    span, = spans
    printed = full_source(span,sources)
    if not printed or ('->' not in printed and '→' not in printed):
        return observed,None
    if not (reading:=printed_transition(printed)):
        return observed,None
    prepared,index,kind = reading
    expected = comparison_tokens(unit['text'])
    if expected!=comparison_tokens(prepared) or expected[index:index+1]!=['to']:
        return observed,None
    heard = comparison_tokens(observed)
    if kind in ('rarity_transition','display_progression') and heard==expected[:index]+['#2']+expected[index+1:]:
        form = 'numeral_at_connector'
    elif (kind=='rank_transition' and heard==expected[:index]+expected[index+1:]
          and comparison_tokens(RANK_DASH.sub(' to ',observed))==expected):
        form = 'dash_between_ranks'
    else:
        return observed,None
    return unit['text'],{'block':span['block'],'source_sha256':span['sha256'],
                         'kind':kind,'transcribed_form':form}


def ranked_panel_labels(rows, spans, expected):
    """Locate unambiguous labels beside their printed rank and rarity."""
    for heading, kind in (('Titles:', 'panel_ranked_title'), ('Skills:', 'panel_ranked_skill')):
        if rows.count(heading) != 1:
            continue
        start = rows.index(heading) + 1
        for row, span in zip(rows[start:], spans[start:], strict=True):
            match = PANEL_RANKED_LABEL.fullmatch(row)
            if match is None or bool(match['rarity']) != (heading == 'Titles:'):
                break
            rank = roman(match['rank'])
            if rank is None:
                break
            name = match['name']
            if len(name.split()) != 2:
                continue
            tokens = comparison_tokens(f"{name} {rank} {match['rarity'] or ''}")
            if sum(expected[i:i+len(tokens)] == tokens for i in range(len(expected)-len(tokens)+1)) == 1:
                yield name, span, kind


def status_observation(unit, observed, sources):
    """Compare exact initials and joined labels within their printed fields."""
    cast = unit.get('cast',{})
    spans = cast.get('evidence',())
    parts = cast.get('reading_parts',())
    if (cast.get('speaker')!=ROLE or not spans
            or [part['block'] for part in parts]!=[span['block'] for span in spans]):
        return observed,None
    rows = [full_source(span,sources) for span in spans]
    if not all(rows):
        return observed,None
    text = unit['text']
    expected = comparison_tokens(text)
    planned_fields = Counter(match['label'].casefold() for match in PLANNED_EMPTY.finditer(text))
    source_fields = [(match['label'].casefold(),span) for row,span in zip(rows,spans)
                     if (match:=EMPTY_FIELD.match(row))]
    field_counts = Counter(label for label,_ in source_fields)
    exact_fields = {label:span for label,span in source_fields
                    if field_counts[label]==planned_fields[label]==1}
    edits = []

    def expand_initials(match):
        span = exact_fields.get(match['label'].casefold())
        if span is None:
            return match[0]
        edits.append({'kind':'empty_field','block':span['block'],'source_sha256':span['sha256'],
                      'observed':match['value']})
        return match[0][:match.start('value')-match.start()]+'N A'

    revised = OBSERVED_EMPTY.sub(expand_initials,observed)
    if len(rows)>1 and PANEL_HEADING.fullmatch(rows[0]) and (field:=PANEL_FIRST_FIELD.match(rows[1])):
        header = rows[0]
        planned_prefix = comparison_tokens(header+' '+field[0])
        compact = ''.join(header.split())
        if (expected[:len(planned_prefix)]==planned_prefix
                and (match:=re.match(r'[ \t]*'+re.escape(compact)+r"(?![\w'’])",revised,re.I))):
            revised = header+revised[match.end():]
            edits.insert(0,{'kind':'panel_heading','block':spans[0]['block'],'source_sha256':spans[0]['sha256'],
                            'observed':match[0].strip()})
        for name, span, kind in ranked_panel_labels(rows, spans, expected):
            compact = ''.join(name.split())
            token = rf"(?<![\w'’]){re.escape(compact)}(?![\w'’])"
            matches = list(re.finditer(token, revised, re.I))
            if len(matches) == 1:
                match, = matches
                revised = revised[:match.start()] + name + revised[match.end():]
                edits.append({'kind':kind,'block':span['block'],'source_sha256':span['sha256'],
                              'observed':match[0]})
    if (edits and comparison_tokens(revised)==expected
            and mathematical_markers(revised)==mathematical_markers(text)):
        return revised,edits
    return observed,None


def check_statuses(store, job, disputes, sources, primary, python, model, *, saved=None, recheck=False):
    """Require independent evidence from the exact take before resolving a panel."""
    from .qa_cache import model_fingerprint, observe_subset, reading

    targets = []
    for unit,row in disputes:
        if row['observation_warnings'] or row.get('expected_intentional_event'):
            continue
        revised,edits = status_observation(unit,row['comparison_text'],sources)
        if edits:
            targets.append((unit,row,revised,edits))
    identity,readbacks = observe_subset(store,job,[(unit,row) for unit,row,_,_ in targets],python,model,
                                        {model_fingerprint(primary)},label='Speech QA status panel checks',
                                        saved=saved,recheck=recheck,stage='display_status')
    for unit,row,revised,edits in targets:
        if (raw:=readbacks.get(unit['id'])) is None:
            continue
        witness = reading(unit,row,raw,{},identity)
        expected = unit['text']
        observed = notation_observation(expected,witness['text'])
        observed,independent_edits = status_observation(unit,observed,sources)
        if (not witness['timing_valid'] or comparison_tokens(expected)!=comparison_tokens(observed)
                or mathematical_markers(expected)!=mathematical_markers(observed)):
            continue
        row['display_status_resolution'] = {'sites':edits,'original_comparison_text':row['comparison_text'],
                                            'independent_sites':independent_edits or [],
                                            'observer_sha256':key(identity),'independent_observation':raw}
        row['comparison_text'] = revised
    return identity
