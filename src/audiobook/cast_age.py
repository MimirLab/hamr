"""Age facts that can constrain an audiobook actor."""
import re
from collections import defaultdict


AGES = {'adult':'adult','grown-up':'adult','child':'child','baby':'very young child',
        'infant':'very young child','toddler':'toddler'}
DESCRIPTION = re.compile(
    r'\s+(?:is|was)\s+(?:(?:always|still|now)\s+)?'
    r'(?P<description>(?:a|an|the)\s+(?:(?:young|little|small|hopeful|'
    r'happy|brave|quiet|shy|thoughtful|lively)\s+){0,2}'
    rf'(?P<noun>{"|".join(AGES)}))(?=\s*[,.;!?]|\s*$)',re.I)
AGE_VALUES = frozenset(AGES.values())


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
