"""Age facts that can constrain an audiobook actor."""
import re
from collections import defaultdict

from .boundaries import sentence_spans

from .spoken_forms import ONES, TENS


AGES = {'adult':'adult','grown-up':'adult','child':'child','baby':'very young child',
        'infant':'very young child','toddler':'toddler'}
# Bare boy/girl can describe adults; preserve the older saved source recipes.
AMBIGUOUS_PERSON_AGE_REVISION = 438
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
SPOKEN_AGE_REVISION = 256
SPOKEN_AGE = re.compile(
    rf"^I(?:[’']m|\s+am)\s+{AGE_NUMBER}(?P<units>\s+years? old)?"
    r"(?:,\s+[a-z][a-z'-]+)?[,.!?]*$",re.I)
AGE_QUESTION = re.compile(r'\b(?:how old are you|what age are you)\s*\?$',re.I)
AGE_ESTIMATE = re.compile(
    rf"(?<!\w)(?:you[’']re|you are|(?:he|she)[’']s|(?:he|she) is)\s+(?:like|about|around)\s+"
    rf"{AGE_NUMBER}(?:\s+years? old)?[.!?]*$",re.I)
QUOTE_MARKS = '\'"“”‘’«»'


BIOGRAPHY_HYPHENATED_AGE = re.compile(
    rf'\s+(?:is|was)\s+(?:(?:a|an|the)\s+(?:[\w-]+\s+){{0,4}})?'
    rf'{AGE_NUMBER}[-‑]year[-‑]old\b',re.I)
AGE_REPORT_END = r'(?:\s+years?\s+old)?(?=\s*(?:[,.;!?]|$))'
ADULTHOOD_PHASE = re.compile(
    r'\b(?:as an adult|(?:into|through(?:out)?|during|in)\s+(?:(?:her|his|their)\s+)?adulthood)\b',re.I)
ADULT_PREDICATE = re.compile(
    r'\s+(?:(?:is|was|became|grew into)\s+(?:(?:already|now)\s+)?an adult|(?:entered|reached) adulthood)\b',re.I)


def attributed_age(text, character):
    target = rf'(?:{re.escape(character)}|her|him|them)'
    subject = rf'(?:{re.escape(character)}|she|he|they)'
    modifier = r'(?:(?:about|around|like|maybe|only)\s+)?'
    copula = r'(?:\s+(?:is|was|are|were)|[’\'](?:s|re))'
    report = re.compile(
        rf'\b(?:(?:dismiss(?:es|ed)?|describ(?:es|ed)|mistak(?:es|en)|mistook)\s+{target}\s+as'
        rf'|(?:say(?:s)?|said|guess(?:es|ed)?|think(?:s)?|thought|claim(?:s|ed)?)\s+'
        rf'(?:that\s+)?{subject}{copula})\s+{modifier}{AGE_NUMBER}{AGE_REPORT_END}',re.I)
    return {years_old(match) for match in report.finditer(text)}


def asserted_age_mentions(text, character):
    """Find plain, named age assertions in a biography or an accepted observation."""
    label = re.compile(rf'^\s*{re.escape(character)}\b',re.I)
    for sentence in sentence_spans(text):
        line = sentence['text']
        if not (name:=label.match(line)):
            continue
        age = age_after_name(line,name.end(),len(line)) or BIOGRAPHY_HYPHENATED_AGE.match(line,name.end())
        if age and not re.search(r'\b(?:according to|(?:he|she|they) (?:says|said|claims|claimed))\b',
                                 line[age.end():],re.I):
            yield years_old(age)



def self_reported_age(text, character):
    name = re.escape(character)
    frame = rf'^\s*{name}\s+(?:says|said|states|stated|reports|reported)\s+(?:that\s+)?'
    subject = rf'(?:{name}|she|he|they|[“"‘\']?I)'
    copula = r'(?:\s+(?:am|is|was|are|were)|[’\'](?:m|s|re))'
    return re.match(frame+subject+copula+rf'\s+(?:only\s+)?{AGE_NUMBER}{AGE_REPORT_END}',text,re.I)


def biography_age_uses_estimate(text, character, cards):
    """Keep an attributed guess out of the character's own numeric age."""
    ages = set(asserted_age_mentions(text,character))
    if not ages:
        return False
    estimated = {age for card in cards for age in attributed_age(card['statement'],character)}
    if not ages & estimated:
        return False
    return bool(ages & (estimated-grounded_claim_years(character,cards)))


def grounded_claim_years(character, cards):
    grounded = set()
    for card in cards:
        if (card['basis']=='narrator_assertion' and card['stance']=='asserted'
                and card['scope'] in ('identity','narrative_phase')):
            grounded.update(asserted_age_mentions(card['statement'],character))
            years = (card.get('source_observation') or {}).get('age_years')
            if type(years) is int and card.get('witnesses'):
                grounded.add(years)
        elif card['basis']=='self_report' and card['stance'] in ('asserted','claimed'):
            if match:=self_reported_age(card['statement'],character):
                grounded.add(years_old(match))
    return grounded


def biography_projects_adulthood(text, character, cards):
    """Require evidence of the character's own adult phase before extending a child's portrayal."""
    if not ADULTHOOD_PHASE.search(text):
        return False
    years = grounded_claim_years(character,cards)
    if years and max(years)>=18:
        return False
    label = re.escape(character)
    named = re.compile(rf'^\s*{label}\b',re.I)
    adult_frame = re.compile(rf'^\s*(?:as an adult|in adulthood)\s*,?\s*{label}\b',re.I)
    child = bool(years)
    for card in cards:
        if (card['basis']!='narrator_assertion' or card['stance']!='asserted'
                or card['scope'] not in ('identity','narrative_phase')):
            continue
        for sentence in sentence_spans(card['statement']):
            line = sentence['text']
            if adult_frame.match(line):
                return False
            if name:=named.match(line):
                if ADULT_PREDICATE.match(line,name.end()):
                    return False
                description = DESCRIPTION.match(line,name.end())
                child |= bool(description and AGES[description['noun'].casefold()]!='adult')
    return child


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


def spoken_ages(analysis):
    """Read first-person age from an owned quote with explicit age wording or an age prompt."""
    from .cast_dossier import source_part
    from .cast_timeline import source_time
    from .dialogue_analysis import visible_source

    previous = None
    observations = defaultdict(list)
    for fragment in analysis.discovery['quotation_fragments']:
        parts = fragment['parts']
        current = (fragment,source_part(analysis.blocks,parts[0])) if len(parts)==1 else (fragment,None)
        prior,previous = previous,current
        role,proof = fragment.get('speaker'),current[1]
        if (role not in analysis.roles or not proof or fragment.get('continued') or fragment.get('shared_dialogue')
                or fragment.get('kind')!='dialogue'
                or fragment.get('basis') not in ('explicit_reporting_clause','direct_attribution')):
            continue
        block = analysis.blocks[proof['block']]
        if block.issue or visible_source(block)[proof['start']:proof['end']]!=proof['text']:
            continue
        if not (claim:=SPOKEN_AGE.fullmatch(proof['text'].strip(QUOTE_MARKS).strip())):
            continue
        years = years_old(claim)
        related = []
        if not claim['units']:
            if not prior:
                continue
            prompt,context = prior
            if (not context or prompt['scene']!=fragment['scene'] or prompt.get('speaker')==role
                    or not 0<=analysis.block_order[block.id]-analysis.block_order[context['block']]<=1):
                continue
            prior_block = analysis.blocks[context['block']]
            if visible_source(prior_block)[context['start']:context['end']]!=context['text']:
                continue
            line = context['text'].strip(QUOTE_MARKS).strip()
            estimate = AGE_ESTIMATE.search(line)
            if not AGE_QUESTION.search(line) and not (estimate and 3<=years_old(estimate)<=17):
                continue
            related = [context]
        observations[role].append({'age_years':years,'source':proof,'related_sources':related})
    if not observations:
        return
    time,_ = source_time(analysis)
    phases = {}
    jump = None
    for block in analysis.document.blocks:
        if not block.issue and block.role in ('heading','body') and YEAR_JUMP.match(block.source):
            jump = block.id
        moment = time[block.id]
        phases[block.id] = (moment.sequence,moment.absolute,jump)
    appearances = defaultdict(set)
    for block in analysis.document.blocks:
        for span in analysis.source_spans(block):
            if span.get('speaker') in observations:
                appearances[span['speaker']].add(phases[block.id])
    for role,rows in observations.items():
        years = rows[0]['age_years']
        if (not 3<=years<=17 or len({row['age_years'] for row in rows})!=1 or len(appearances[role])!=1):
            continue
        descriptions = analysis.named_descriptions.get(role,())
        if any(row['dimension']=='age_years' and row['value']!=years
               for row in descriptions if not row.get('elsewhere')):
            continue
        for row in rows:
            yield role,{**row,'dimension':'age','value':young_portrayal(years),
                        'scope':'portrayal_age','basis':'self_report'}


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
