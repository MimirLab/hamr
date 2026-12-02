"""Compile story boundaries into pause intent before acoustic assembly."""

from collections import Counter
from pathlib import Path
import re

from .core import Error, RATE, digest, key, loadjson
from .dialogue_interjections import DASH


RULES = Path(__file__).with_name('cast_cadence.json')
IMMEDIATE_ONSET = re.compile(
    r'^\s*(?:at\s+(?:that|the\s+same)\s+(?:moment|instant)|without\s+warning'
    r'|(?:a|the)\s+(?:(?:chain|rope|wire|cable)\s+snapped|(?:glass|window|pane)\s+shattered'
    r'|(?:door|gate)\s+slammed|shot\s+rang\s+out))\b', re.I)
DELAYED_ONSET = re.compile(
    r'\b(?:later|eventually|at last|after|afterwards?)\b', re.I)
PARAGRAPH_PAUSE = RATE * 350 // 1000
IMMEDIATE_PAUSE = RATE * 285 // 1000
LEGACY_CUTOFF = re.compile(r'—[”\"\']?$')
PRINTED_CUTOFF = re.compile(rf'{DASH}[”\"’\'»]?$')


def delivery(unit):
    candidate = unit.get('performance_candidate') or {}
    return unit['cast'].get('delivery') or candidate.get('recipe')


def immediate_handoffs(job, groups):
    """Find owned reporting tags whose next narrator beat explicitly arrives fast."""
    from .boundaries import sentence_spans

    blocks = {block['id']:block for block in job.get('document',{}).get('blocks',())}
    for previous,tag,following in zip(groups,groups[1:],groups[2:]):
        quote,left,right = previous[-1],tag[-1],following[0]
        cadence = left.get('cadence',{})
        if (cadence.get('kind') != 'paragraph' or cadence.get('target_samples') != PARAGRAPH_PAUSE
                or left.get('authored_pause_samples') or left['pause_samples'] > PARAGRAPH_PAUSE
                or right.get('delivery_boundary') in ('authored_lines','incomplete')):
            continue
        cast = left.get('cast',{})
        incoming = right.get('cast',{})
        outgoing = cast.get('exit',cast)
        if (cast.get('speaker') != 'narrator' or incoming.get('speaker') != 'narrator'
                or outgoing.get('kind') != 'reporting_clause'
                or incoming.get('entry',incoming).get('kind') != 'narration'
                or not set(outgoing.get('reported_turns',())).intersection(quote.get('cast',{}).get('source_turns',()))):
            continue
        parts = incoming.get('reading_parts')
        if not parts:
            continue
        part = parts[0]
        block = blocks.get(part['block'])
        if not block or block.get('role') != 'body':
            continue
        start = part['start']
        body = block['source'][start:part['end']]
        if not (cue := IMMEDIATE_ONSET.match(body)):
            continue
        sentence = next(iter(sentence_spans(body)),None)
        if sentence is None or DELAYED_ONSET.search(body[:sentence['end']]):
            continue
        witness = cue[0].lstrip()
        end = start+cue.end()
        yield left['id'],{'kind':'immediate_action','target_samples':IMMEDIATE_PAUSE,
            'evidence':{'block':part['block'],'start':end-len(witness),'end':end,
                        'sha256':digest(witness.encode())}}


def annotate(plan, *, typographic_cutoffs=False):
    registry = loadjson(RULES)
    configured = plan['policy'].get('full_cast', {})
    overrides = configured.get('cadence', {}) if isinstance(configured,dict) else {}
    if not isinstance(overrides,dict) or overrides.keys()-registry['targets_ms'].keys():
        raise Error('cast_cadence','Cadence settings must map known transition kinds to milliseconds.')
    if any(type(value) is not int or not 0<=value<=5000 for value in overrides.values()):
        raise Error('cast_cadence','Pause targets must be integer milliseconds between zero and 5000.')
    targets = {**registry['targets_ms'],**overrides}
    cutoff = PRINTED_CUTOFF if typographic_cutoffs else LEGACY_CUTOFF
    units = plan['utterances']
    expressive = plan['policy'].get('performance')!='off'
    pause_blocks = {row['block'] for row in plan['decisions'] if row['action']=='pause'}
    words = Counter()
    for unit in units:
        words[unit.get('chapter_id') or unit['chapter']] += len(unit['text'].split())
    for index,(left,right) in enumerate(zip(units,units[1:])):
        first = left.get('chapter_id') or left['chapter']
        second = right.get('chapter_id') or right['chapter']
        left_edge = left['cast'].get('exit',left['cast'])
        right_edge = right['cast'].get('entry',right['cast'])
        before,after = left_edge['kind'],right_edge['kind']
        left_delivery = delivery(left) if expressive else None
        right_delivery = delivery(right) if expressive else None
        parenthetical = (set(left_edge.get('reported_turns',[])).intersection(right['cast'].get('source_turns',[]))
                         or set(right_edge.get('reported_turns',[])).intersection(left['cast'].get('source_turns',[])))
        target = left['pause_samples']
        if first!=second:
            kind = 'short_chapter' if words[first]<=registry['short_chapter_words'] else 'chapter'
        elif target>=12000 and pause_blocks.intersection(left['sources']):
            kind = 'scene_break'
        elif before=='heading':
            kind = 'heading'
        elif before=='speaker_label':
            kind = 'speaker_label'
        elif before=='dialogue' and re.search(r'(?:…|\.{3})[”\"\']?$',left['text']):
            kind = 'hesitation'
        elif before=='dialogue' and after=='dialogue' and cutoff.search(left['text']):
            kind = 'interruption'
        elif parenthetical:
            kind = 'directed_reporting_clause' if left_delivery or right_delivery else 'reporting_clause'
        elif before=='reporting_clause' and after=='dialogue' and index:
            previous = units[index-1]
            same_turn = set(left_edge.get('reported_turns',[])).intersection(previous['cast'].get('source_turns',[]))
            if same_turn:
                previous_delivery = delivery(previous) if expressive else None
                kind = 'delivery_change' if previous_delivery!=right_delivery else 'dialogue_exchange'
            else:
                kind = 'narration_to_dialogue'
        elif before=='dialogue' and after!='dialogue':
            kind = 'dialogue_to_narration'
        elif before!='dialogue' and after=='dialogue':
            kind = 'narration_to_dialogue'
        elif before==after=='dialogue':
            if left_delivery!=right_delivery:
                kind = 'delivery_change'
            else:
                kind = 'question_response' if re.search(r'\?[”\"\']?$',left['text']) else 'dialogue_exchange'
        else:
            kind = 'paragraph'
        if kind in targets:
            target = round(targets[kind]*RATE/1000)
        target = max(target,left.get('authored_pause_samples',0))
        left['cadence'] = {'revision':registry['revision'],'kind':kind,'target_samples':target,
                           'registry_sha256':key(registry),'source_blocks':list(dict.fromkeys(left['sources']+right['sources']))}
