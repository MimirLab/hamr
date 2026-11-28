"""Age facts that can constrain an audiobook actor."""
import re
from collections import defaultdict

from .spoken_forms import ONES, TENS


AGES = {'adult':'adult','grown-up':'adult','child':'child','baby':'very young child',
        'infant':'very young child','toddler':'toddler'}
DESCRIPTION = re.compile(
    r'\s+(?:is|was)\s+(?:(?:always|still|now)\s+)?'
    r'(?P<description>(?:a|an|the)\s+(?:(?:young|little|small|hopeful|'
    r'happy|brave|quiet|shy|thoughtful|lively)\s+){0,2}'
    rf'(?P<noun>{"|".join(AGES)}))(?=\s*[,.;!?]|\s*$)',re.I)
AGE_VALUES = frozenset(AGES.values()) | {'teenage'}

YEAR_WORDS = {word:age for age,word in enumerate(ONES)}
YEAR_WORDS.update({word:age*10 for age,word in enumerate(TENS) if word})
AGE_NUMBER = (rf'(?P<years>\d{{1,4}}|(?:{"|".join(TENS[2:])})'
              rf'(?:[- ](?:{"|".join(ONES[1:10])}))?|{"|".join(ONES)})')
AGED_PERSON = r'(?P<noun>schoolboy|schoolgirl|boy|girl|child|man|woman)'
AGE_AFTER_NAME = re.compile(
    rf'\s+(?:is|was)\s+(?:(?:only|just|already)\s+)?'
    rf'(?:an?\s+{AGED_PERSON}\s+of\s+)?{AGE_NUMBER}\s+years? old\b',re.I)
AGE_IN_DESCRIPTION = re.compile(
    rf'\s+(?:is|was)\s+an?\s+(?:[\w-]+(?:,?\s+)){{0,4}}'
    rf'{AGED_PERSON}\s+of\s+{AGE_NUMBER}'
    r'(?=\s*[,.;!?]|\s+(?:with|who|whose)\b|\s*$)',re.I)
AGE_IN_FAMILY = re.compile(
    rf'\s*,\s*the (?:eldest|oldest|youngest) of the (?:{"|".join(ONES[2:10])}|siblings|children|sisters|brothers)'
    rf'\s*,\s+(?:is|was)\s+{AGE_NUMBER}(?=\s*[,.;!?]|\s*$)',re.I)
AGE_BEFORE_NAME = re.compile(rf'\s*{AGE_NUMBER}[-‑]year[-‑]old\s+',re.I)
AGE_ELSEWHERE = re.compile(r'\s*,?\s*(?:when|before|after|by the time)\b',re.I)
YEAR_JUMP = re.compile(
    rf'^\s*(?:{AGE_NUMBER}|many|several|some|a few)?\s*'
    r'(?:years?|decades?)\s+(?:later|earlier)\b',re.I)


def age_after_name(text, start, end):
    return (AGE_AFTER_NAME.match(text,start,end) or AGE_IN_DESCRIPTION.match(text,start,end)
            or AGE_IN_FAMILY.match(text,start,end))


def years_old(match):
    value = match['years'].casefold()
    if value.isdecimal():
        return int(value)
    return sum(YEAR_WORDS[part] for part in re.split(r'[- ]',value))


def young_portrayal(years):
    if years <= 2:
        return 'very young child'
    if years < 13:
        return 'child'
    if years < 18:
        return 'teenage'
    return None


def scoped_numeric_ages(analysis):
    """Apply an explicit age only to speech in the witnessed portrayal."""
    from .cast_timeline import source_time
    from .dialogue_analysis import visible_source

    if not any(row['dimension']=='age_years' for rows in analysis.named_descriptions.values() for row in rows):
        return
    scenes = analysis.discovery['block_scenes']
    time, _ = source_time(analysis)
    portrayal = {}
    spoken = defaultdict(set)
    jump = ''
    for block in analysis.document.blocks:
        text = visible_source(block)
        if not block.issue and block.role in ('heading','body') and YEAR_JUMP.match(text):
            jump = block.id
        moment = time[block.id]
        position = (scenes[block.id],moment.sequence,moment.day,moment.absolute,jump)
        portrayal[block.id] = position
        if block.role!='body' or block.issue:
            continue
        for span in analysis.source_spans(block):
            if not text[span['start']:span['end']].strip():
                continue
            if group:=span.get('shared_dialogue'):
                for member in group['members']:
                    spoken[member['speaker']].add(position)
            elif role:=span.get('speaker'):
                spoken[role].add(position)
    for role,rows in analysis.named_descriptions.items():
        appearances = spoken[role]
        if len(appearances)!=1:
            continue
        local = [row for row in rows if portrayal[row['source']['block']] in appearances]
        ages = {row['value'] for row in local if row['dimension']=='age_years' and not row['elsewhere']}
        if len(ages)!=1 or not (value:=young_portrayal(next(iter(ages)))):
            continue
        literal = {row['value'] for row in local if row['dimension']=='age'}
        if literal-{'child',value}:
            continue
        for row in local:
            if row['dimension']=='age_years' and not row['elsewhere']:
                yield role,{'dimension':'age','value':value,'scope':'portrayal_age','source':row['source']}


def grounded_ages(role, claims):
    """Retain stable age facts with a narrator's own words behind them."""
    name = re.escape(role['label'])
    subject = re.compile(rf'^\s*(?:{name}|he|she|they)\b',re.I)
    result = defaultdict(list)
    for row in claims.values():
        if (row['scope']!='identity' or row['basis']!='narrator_assertion' or row['stance']!='asserted'
                or row['facet'] not in ('embodiment','social_formation')):
            continue
        observation = row.get('source_observation',{})
        value = observation.get('age')
        if isinstance(value,str) and value in AGE_VALUES and row.get('witnesses'):
            result[value].append(row['id'])
        elif (owner:=subject.match(row['statement'])) and (fact:=DESCRIPTION.match(row['statement'],owner.end())):
            value = AGES[fact['noun'].casefold()]
            for witness in row.get('witnesses',()):
                printed = witness['text']
                if (name_span:=subject.match(printed)) and (seen:=DESCRIPTION.match(printed,name_span.end())):
                    if AGES[seen['noun'].casefold()]==value:
                        result[value].append(row['id'])
                        break
    return dict(result) if result.keys()-{'adult'} else {}
