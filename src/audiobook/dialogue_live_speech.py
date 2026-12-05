"""Printed names and reporting clauses for live comments and calls."""

import re

from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name


NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{1,2}}'
RADIO_LEAD = re.compile(
    rf'(?P<name>{NAME}) (?:was )?(?:shouted|shouting|spoke|speaking|called|calling)'
    r' into (?:his|her|their|the|a) (?:transmission crystal|speaking crystal|radio|handset|communicator)[—–][ \t]*')
RADIO_REPORTED_HANDOFF = re.compile(
    rf'[ \t]*\n\n[ \t]*(?:In|At|From) (?:the )?{NAME}[’\x27]s (?:booth|station|channel)[—–][ \t]*'
    r'(?P<first>["“][^"“”\r\n]{3,150}[,!?]["”])'
    rf'(?P<tag>[ \t]+(?:said|reported) (?P<role>a (?:{PERSON_TOKEN} ){{1,4}}(?:Scout|Lookout|Observer)),'
    r'[ \t]+(?:all )?(?:frantic|breathless|alarmed|excited)\.[ \t]+)'
    r'(?P<last>["“][^"“”\r\n]{3,225}[.!?]["”])[ \t]*(?=\n\n|$)')
FEED = re.compile(r'(?:A|Another) voice (?:cut|broke) into the (?:feed|broadcast)[—–][ \t]*')
SELF = re.compile(
    rf'(?P<name>(?:Field Reporter|Correspondent|Reporter) {PERSON_TOKEN}(?: {PERSON_TOKEN})?) '
    r'here[—–,][ \t]*')
DAIS = re.compile(
    r'\b[Aa]n? (?:[A-Za-z-]+ ){0,3}(?P<role>woman|man) on (?:a|the) (?:dais|stage|platform|podium)'
    r' was (?:speaking|lecturing)(?:,[ \t]+[^.!?]{1,55})?\.[ \t]*$')
BANNER = re.compile(
    rf'A banner above (?P<person>her|him) read [‘\x27](?:Lecture|Talk|Seminar) on [^’\x27"“”\n]{{3,90}},[ \t]+'
    rf'by (?:(?:World |National |City )?Rank #\d+,[ \t]+)?(?P<name>{NAME})\.[’\x27][ \t]*')


def paragraph_start(text, offset):
    boundary = text.rfind('\n\n',0,offset)
    return boundary+2 if boundary>=0 else 0


def radio_paragraph(text, start):
    lead = RADIO_LEAD.fullmatch(text,paragraph_start(text,start),start)
    if lead and person_name(lead['name']):
        return lead


def radio_handoff(text, start, end):
    """Match a named transmission followed by a separate, fully reported exchange."""
    if (text[start] in '"“' and text[end-2] in '.!?' and text[end-1] in '"“”'
            and '\n' not in text[start:end] and radio_paragraph(text,start)):
        return RADIO_REPORTED_HANDOFF.match(text,end)


def printed_speaker(text, quote):
    start = paragraph_start(text,quote.start)
    if radio := radio_paragraph(text,quote.start):
        return radio.start(),radio.span('name')
    if FEED.fullmatch(text,start,quote.start) and (identity:=SELF.match(text,quote.start+1,quote.end-1)):
        return start,identity.span('name')
    for banner in BANNER.finditer(text,start,quote.start):
        if banner.end()!=quote.start:
            continue
        speech = DAIS.search(text,start,banner.start())
        if speech and banner['person']==('her' if speech['role']=='woman' else 'him'):
            return speech.start(),banner.span('name')


def live_speech_reports(text, quotes, reports, witness):
    by_start = {quote.start:quote for quote in quotes}
    for quote in quotes:
        if quote.depth or quote.continued_at or quote.missing_opening or text[quote.start] not in '"“':
            continue
        evidence = printed_speaker(text,quote)
        if not evidence:
            continue
        start,(left,right) = evidence
        name = person_name(text[left:right])
        if not name:
            continue
        existing = reports.get(quote)
        if existing and normalize_name(existing['actor'])!=normalize_name(name):
            continue
        if not existing and len(proof:=witness(start,quote.end))==1:
            reports[quote] = {'actor':name,'verb':'said','basis':'verified_cast_report','quote':quote,
                              'mention_start':left,'mention_end':right,'reporting_start':quote.end,
                              'reporting_end':quote.end,'introduction_witness':proof}
        follow = radio_handoff(text,quote.start,quote.end)
        if not follow:
            continue
        first,last = (by_start.get(follow.start(part)) for part in ('first','last'))
        if (not first or not last or first.end!=follow.end('first') or last.end!=follow.end('last')
                or any((known:=reports.get(turn)) and normalize_name(known['actor'])!=normalize_name(follow['role'])
                       for turn in (first,last))):
            continue
        proof = witness(start,last.end)
        if len(proof)!=2:
            continue
        anchor = {'actor':follow['role'],'verb':'said','basis':'verified_cast_report','source_scoped_role':True,
                  'mention_start':follow.start('role'),'mention_end':follow.end('role'),'introduction_witness':proof}
        reports[first] = {**anchor,'quote':first,'reporting_start':first.end,'reporting_end':last.start}
        reports[last] = {**anchor,'quote':last,'reporting_start':last.end,'reporting_end':last.end}
