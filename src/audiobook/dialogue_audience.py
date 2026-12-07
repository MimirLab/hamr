"""Bind anonymous audience reactions without naming the person being discussed."""

import re

from .dialogue_identity import PERSON_TOKEN,person_name
from .dialogue_service_speakers import paragraph_end,paragraph_start,previous_paragraph


LABEL = 'unidentified crowd voices'
BRIEF = ('Portray anonymous audience reactions with a supporting performer. These lines may belong '
         'to different onlookers; their common personal identity, age, gender and nationality are '
         'unestablished. Follow the printed delivery of each line.')
GROUP = r'(?:crowd|audience|people|folks|bystanders|spectators)'
REACTION = re.compile(
    rf'(?P<actor>(?:[Tt]he )?(?i:{GROUP})) (?:stared|gaped|looked on) in '
    r'(?:shock|awe|disbelief|astonishment|amazement)\.[ \t]+Then[—–:][ \t]*')
VOCAL_REACTION = re.compile(
    rf'(?P<actor>(?:[Tt]he )?(?i:{GROUP})) (?:started|began) '
    r'(?:gasping|whispering|murmuring|shouting)(?:,[ \t]+[^.!?;:“”"\n]{1,110})?[—–:][ \t]*')
HEARD = re.compile(
    r'(?P<actor>He|She|They) heard (?P<possessive>his|her|their) (?:name|title)'
    r'[^.!?;:“”"\n]{0,110}[—–:][ \t]*')
MOVEMENT = re.compile(
    r'(?P<actor>He|She|They) (?:(?:started|kept) walking (?:back|away|on)|'
    r'walked (?:back|away|on)|turned (?:back|away))\.[ \t]*')
WHISPERING_AUDIENCE = re.compile(rf'\b(?i:(?:{GROUP}))\b')
HUSHED = re.compile(r'\bWhispering in hushed tones\.')
UNCERTAIN_FRAME = re.compile(r'\b(?:imagined|imagining|dreamed|dreamt|remembered|hallucinated|pretended)\b',re.I)
THIRD_PERSON = re.compile(r'\b(?:he|she|him|her|his|hers|they|them|their)\b',re.I)
PRESENTATION = re.compile(rf"(?i:\b(?:it[’']s|that[’']s|it is|that is)) the {PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,4}}[!?]")
NAMED_REACTION = re.compile(
    rf"\b(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{1,2}})(?:[’']s| has| did| does| is| was| won)\b")
GROUP_ADDRESS = re.compile(r'\b(?:everyone|all of you)\b',re.I)
FIRST_PERSON_COMMITMENT = re.compile(r"\b(?:I|we)(?:[’'](?:m|re|ll)| am| are| will)\b",re.I)


def closed_paragraph(text,quote):
    """Accept a closed mixed quote only when its delimiters enclose one bare paragraph."""
    return (not quote.depth and not quote.continued_at and not quote.missing_opening
            and quote.start==paragraph_start(text,quote.start)
            and quote.end==paragraph_end(text,quote.end)
            and text[quote.start] in ('"','“') and text[quote.end-1] in ('"','”')
            and not any(mark in text[quote.content_start:quote.end-1] for mark in ('"','“','”')))


def frame(text,quote):
    start,end = previous_paragraph(text,quote.start)
    prose = text[start:end]
    direct = REACTION.fullmatch(prose) or VOCAL_REACTION.fullmatch(prose)
    if direct:
        return start,(start+direct.start('actor'),start+direct.end('actor')),'said'
    heard = HEARD.fullmatch(prose)
    if not heard or (heard['actor'],heard['possessive']) not in (('He','his'),('She','her'),('They','their')):
        return
    bridge_start,bridge_end = previous_paragraph(text,start)
    bridge = MOVEMENT.fullmatch(text,bridge_start,bridge_end)
    earlier_start,earlier_end = previous_paragraph(text,bridge_start)
    earlier = text[earlier_start:earlier_end]
    audience = WHISPERING_AUDIENCE.search(earlier)
    if (bridge and bridge['actor']==heard['actor'] and audience and HUSHED.search(earlier)
            and not UNCERTAIN_FRAME.search(text[earlier_start:end])):
        return earlier_start,(earlier_start+audience.start(),earlier_start+audience.end()),'whispered'


def observations(text,quotes,reports,witness):
    """Keep the audience role local and require corroboration from multiple reactions."""
    proposals = []
    covered = set()
    for index,quote in enumerate(quotes):
        if quote in covered or not closed_paragraph(text,quote) or not (intro:=frame(text,quote)):
            continue
        start,mention,verb = intro
        run = []
        for candidate in quotes[index:]:
            if (candidate in reports or not closed_paragraph(text,candidate)
                    or candidate.end-quote.start>6000
                    or run and text[run[-1].end:candidate.start].strip()):
                break
            run.append(candidate)
        if len(run)<2:
            continue
        lines = [text[q.content_start:q.end-1] for q in run]
        if any(FIRST_PERSON_COMMITMENT.search(line) for line in lines):
            continue
        observed = sum(bool(THIRD_PERSON.search(line) or PRESENTATION.search(line)) for line in lines)
        named = any(person_name(match['name']) for line in lines for match in NAMED_REACTION.finditer(line))
        addressed = any(GROUP_ADDRESS.search(line) for line in lines)
        if observed<2 and not (named and addressed):
            continue
        if proof:=witness(start,run[-1].end):
            proposals.append((run,mention,verb,proof))
            covered.update(run)
    # Two independently introduced audiences in one scene do not establish a
    # shared identity. Leave that case to explicit source or review evidence.
    if len(proposals)!=1:
        return
    run,mention,verb,proof = proposals[0]
    for quote in run:
        reports[quote] = {'quote':quote,'actor':LABEL,'surface_actor':text[slice(*mention)],
                         'mention_start':mention[0],'mention_end':mention[1],
                         'reporting_start':quote.end,'reporting_end':quote.end,'verb':verb,
                         'basis':'verified_cast_report','source_scoped_role':True,
                         'bounded_source_speaker':True,'audience_voice':True,
                         'introduction_witness':proof}
