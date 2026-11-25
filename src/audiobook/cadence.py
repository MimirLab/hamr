"""Compile story boundaries into pause intent before acoustic assembly."""

from collections import Counter
from pathlib import Path
import re

from .core import Error, RATE, key, loadjson


RULES = Path(__file__).with_name('cast_cadence.json')


def delivery(unit):
    candidate = unit.get('performance_candidate') or {}
    return unit['cast'].get('delivery') or candidate.get('recipe')


def annotate(plan):
    registry = loadjson(RULES)
    configured = plan['policy'].get('full_cast', {})
    overrides = configured.get('cadence', {}) if isinstance(configured,dict) else {}
    if not isinstance(overrides,dict) or overrides.keys()-registry['targets_ms'].keys():
        raise Error('cast_cadence','Cadence settings must map known transition kinds to milliseconds.')
    if any(type(value) is not int or not 0<=value<=5000 for value in overrides.values()):
        raise Error('cast_cadence','Pause targets must be integer milliseconds between zero and 5000.')
    targets = {**registry['targets_ms'],**overrides}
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
        elif before=='dialogue' and after=='dialogue' and re.search(r'—[”\"\']?$',left['text']):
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
