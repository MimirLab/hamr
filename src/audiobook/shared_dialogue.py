"""Find source-owned shared replies and derive one take per actor."""
from itertools import combinations
import re

from .cast_mix import GROUP
from .core import RATE, digest, key


WORD = r"[^\W\d_]+(?:[-'’][^\W\d_]+)*\.?"
NAME = rf"{WORD}(?:[^\S\n]+{WORD}){{0,2}}?"
NAME_SEAM = r"(?:\s*,\s*(?:and\s+)?|\s+and\s+)"
PAIR = rf"{NAME}(?:{NAME_SEAM}{NAME})+"
SUBJECT = rf"(?P<subject>they|{PAIR})"
SPEAK = r"(?:said|replied|answered|responded|asked|whispered|shouted|cried|called|murmured|chorused|exclaimed)"
VERB = rf"(?P<verb>{SPEAK})"
SEQUENTIAL = ('in turn','one after the other','in succession','in sequence','one by one',
              'separately','individually','a moment apart','a second apart')
CONCURRENT = ('in unison','together','at once','at the same time','simultaneously')
ORDER = rf"(?P<order>{'|'.join((*SEQUENTIAL,*CONCURRENT))})"
COUNT = r"(?P<count>both|each|all)"
TAG = rf"{SUBJECT}\s+(?:{COUNT}\s+)?{VERB}(?:\s+{ORDER})?"
POST = re.compile(rf"\s*{TAG}(?=[\s]*[,.!?;:]|\s*$)", re.I)
INVERTED = re.compile(rf"\s*{VERB}\s+{SUBJECT}\s+{ORDER}(?=[\s]*[,.!?;:]|\s*$)", re.I)
PRE = re.compile(rf"(?:^|(?<=[.!?;,:]))\s*{TAG}\s*[, :]?\s*$", re.I)
REPLY = re.compile(rf"(?:^|(?<=[.!?]))\s*{TAG}\s+(?P<spoken>yes[.!?]|no[.!?])", re.I)
PAIR_ACTION = re.compile(
    rf"(?P<first>{NAME})\s+(?:(?:turned|looked)\s+(?:at|to|toward|towards)|"
    rf"faced)\s+(?P<second>{NAME})\s*[.!?]", re.I)
JOINT_SUBJECT = re.compile(rf"(?P<subject>{PAIR})\s+(?:waited|arrived|stood|sat|paused|stopped|turned)\b[^.!?]*[.!?]", re.I)
AFTER_QUOTE = re.compile(rf'\s*[, ]?\s*{ORDER}\b', re.I)


# A plural report can rule out solo delivery even when the source never
# names the individual speakers needed for a shared performance.
COLLECTIVE = r"(?:both|all)(?: (?:of (?:them|us)|[a-z]+s))?"
COLLECTIVE_AFTER = re.compile(rf"[ \t,]*(?:{SPEAK} {COLLECTIVE}|(?:{COLLECTIVE}|they both) {SPEAK})(?=[,.!?;:]|$)",re.I)
COLLECTIVE_BEFORE = re.compile(rf"(?:^|[.!?]\s+){COLLECTIVE} {VERB}[,:]\s*$",re.I)


def collective_report(text, part):
    return bool(COLLECTIVE_AFTER.match(text,part['end']) or
                COLLECTIVE_BEFORE.search(text, max(0,part['start']-80),part['start']))


def names(text, offset):
    from .dialogue_identity import person_name

    if not re.search(r'\band\b',text,re.I):
        return []
    edges = [0]
    stops = []
    for match in re.finditer(NAME_SEAM, text, re.I):
        edges.append(match.end())
        stops.append(match.start())
    witnesses = []
    for first, last in zip(edges, [*stops, len(text)], strict=True):
        surface = text[first:last].strip()
        if not (label := person_name(surface)):
            return []
        first += len(text[first:last])-len(text[first:last].lstrip())
        witnesses.append((label, offset+first, offset+first+len(surface)))
    return witnesses if len({label.casefold() for label, _, _ in witnesses})>=2 else []


def member_spans(match, text, offset, prior_end, previous):
    subject = match['subject']
    if subject.casefold()!='they':
        return names(subject,offset+match.start('subject')),None
    count = match.groupdict().get('count')
    if count is None or count.casefold()!='both':
        return [],None
    prior = text[:prior_end].rstrip()
    block = None
    if not prior and previous:
        block,prior = previous
        prior = prior.rstrip()
    boundary = max(prior.rfind(mark,0,len(prior)-1) for mark in '.!?')+1
    sentence = prior[boundary:].lstrip()
    start = len(prior)-len(sentence)
    if witness := PAIR_ACTION.fullmatch(sentence):
        return names_from_action(witness,start),block
    if witness := JOINT_SUBJECT.fullmatch(sentence):
        return names(witness['subject'],start+witness.start('subject')),block
    return [],None


def names_from_action(match, offset):
    from .dialogue_identity import person_name

    result = []
    for field in ('first','second'):
        if not (label := person_name(match[field])):
            return []
        result.append((label,offset+match.start(field),offset+match.end(field)))
    return result


INVERTED_PAIR = re.compile(rf"\s*{VERB}\s+(?P<subject>{PAIR})(?=\s*[.!?;:]|\s*$)",re.I)


def observes(text, quotes, protected, previous=None, *, inverted_pairs=False):
    """Pick direct quoted group clauses and exact reported yes/no replies."""
    for quote_start, quote_end, turn in quotes:
        before = max(0,quote_start-260)
        after = text[quote_end:quote_end+260]
        candidates = [(PRE.search(text[before:quote_start]),before,before),
                      (POST.match(after) or INVERTED.match(after)
                       or (inverted_pairs and INVERTED_PAIR.match(after)),quote_end,quote_start)]
        matches = [(match,offset,prior) for match,offset,prior in candidates if match]
        # A conflicting clause on each side is ordinary dialogue ambiguity.
        if len(matches)!=1:
            continue
        match,offset,prior = matches[0]
        clause_start = offset+match.start()
        if any(clause_start<last and first<offset+match.end() for first,last in protected):
            continue
        if offset!=quote_end:
            prior = clause_start
        members,origin = member_spans(match,text,offset,prior,previous)
        if members:
            decision = event(match,members,quote_start,quote_end,clause_start,offset+match.end(),turn)
            decision['name_block'] = origin
            if offset!=quote_end and (adverb:=AFTER_QUOTE.match(after)):
                decision['simultaneous'] = adverb['order'].casefold() not in SEQUENTIAL
            yield decision
    for match in REPLY.finditer(text):
        if any(match.start('subject')<end and start<match.end() for start,end in protected):
            continue
        members,origin = member_spans(match,text,0,match.start(),previous)
        if members:
            yield {**event(match,members,match.start('spoken'),match.end('spoken'),
                           match.start('subject'),match.start('spoken'),None),'name_block':origin}


def event(match, members, first, last, report_first, report_last, turn):
    order = (match.groupdict().get('order') or '').casefold()
    count = (match.groupdict().get('count') or '').casefold()
    return {'names':members, 'start':first, 'end':last, 'turn':turn,
            'report_start':report_first, 'report_end':report_last, 'verb':match['verb'].casefold(),
            'simultaneous':order not in SEQUENTIAL and (count!='each' or bool(order))}


def visible_event(event):
    block = event['block']
    if block.locator.get('speech_owner'):
        return False
    ranges = [(event['start'],event['end']),(event['report_start'],event['report_end'])]
    if event['name_block'] in (None,block.id):
        ranges.extend((first,last) for _,first,last in event['names'])
    return not any(mark['kind'] in ('hidden','speech_owner')
                   and any(mark['source_start']<last and first<mark['source_end'] for first,last in ranges)
                   for mark in block.locator.get('inline_semantics',()))


def distinct_speakers(events, bindings):
    """Keep the printed members distinct as other names are reconciled."""
    pairs = {
        frozenset(((left.casefold(),None),(right.casefold(),None)))
        for event in events if visible_event(event)
        for (left,_,_),(right,_,_) in combinations(event['names'],2)
    }

    def distinct(left, right):
        if not pairs:
            return False
        return any({bindings.get(name) for name in pair}=={left,right} for pair in pairs)

    return distinct


def parallel_cast(unit, cast, member, original):
    return {**unit,'cast':{**cast,**member,
                             'occurrence':key([original,member['speaker']])[:24]}}


def voices(units):
    """Project the shared occurrence into each actor's whole-book dossier."""
    for unit in units:
        yield unit
        cast = unit['cast']
        if turn:=cast.get('shared_dialogue'):
            for member in turn['members'][1:]:
                yield parallel_cast(unit,cast,member,cast['occurrence'])


def expand(units):
    if not any(unit['cast'].get('shared_dialogue') for unit in units):
        return units
    from .performance import candidate_id

    next_id = max(int(unit['id'][1:]) for unit in units)+1
    result = []
    for unit in units:
        result.append(unit)
        cast = unit['cast']
        if not (turn:=cast.get('shared_dialogue')):
            continue
        parts = cast['reading_parts']
        group = key([turn['id'],parts])[:24]
        if turn['simultaneous']:
            unit[GROUP] = group
        siblings = [parallel_cast(unit,cast,member,cast['occurrence']) for member in turn['members'][1:]]
        for sibling in siblings:
            sibling.update(id=f'u{next_id:05d}',shared_take_of=unit['id'])
            if candidate:=unit.get('performance_candidate'):
                source = {**candidate['source'],'shared_speaker':sibling['cast']['speaker']}
                candidate = {**candidate,'source':source}
                candidate['id'] = candidate_id(turn['edition_sha256'],candidate)
                sibling['performance_candidate'] = candidate
            next_id += 1
        for earlier in [unit,*siblings[:-1]]:
            earlier.pop('cadence',None)
            earlier.pop('authored_pause_samples',None)
            earlier['pause_samples'] = 0 if turn['simultaneous'] else RATE*180//1000
        result.extend(siblings)
    return result
