"""Printed names and reporting clauses for live comments and calls."""

import re

from .core import digest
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
CREATURE_IDENTIFICATION = re.compile(
    rf'["“](?:It(?:[—–]it)? (?:says|reads),[ \t]+)?(?P<name>{PERSON_TOKEN}) the '
    rf'(?P<kind>{PERSON_TOKEN})[—–]classification[—–](?P<classification>{PERSON_TOKEN})'
    r'(?: [A-Z][a-z-]+){0,2}(?=[.!?])')
CREATURE_SPEAKS = re.compile(r'(?:Then )?[Tt]he (?P<kind>[a-z-]+) opened its mouth\.',re.I)
CREATURE_LAUGHS = re.compile(
    r'The (?P<kind>[a-z-]+) laughed\.(?:[ \t]+It [^"“”\r\n.!?]{4,80}\.)?',re.I)
CREATURE_EXPRESSION = re.compile(r'It (?:smiled|grinned)(?: [a-z]+ly)?\.[ \t]+')
CAPITAL_SPEECH = re.compile(r"[A-Z][A-Z0-9'’—–,;: .!?-]{7,420}[.!?]")

CAPITAL_CONVERSATION = re.compile(r'^(?:SO|GREETINGS|HELLO)\b|\b(?:I|ME|MY|WE|OUR|YOU|YOUR)\b')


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


CREATURE_SPEECH_IDENTITY = 'named_creature_speech'


def named_creature_speech(document,scenes,fragments):
    """Find capitalized speech after a creature is named and visibly starts speaking."""
    from .cast_displays import GAME_CUE
    from .dialogue_context import protected_ownership

    blocks = document.blocks
    occupied = {p['block'] for q in fragments for p in q['parts']}

    def body(block):
        return (block.role=='body' and not block.issue and not protected_ownership(
            block,{'start':0,'end':len(block.source)}))

    def speech(block,start=0):
        text = block.source[start:]
        return (block.id not in occupied and body(block) and CAPITAL_SPEECH.fullmatch(text)
                and len(text.split())>=3 and CAPITAL_CONVERSATION.search(text) and not GAME_CUE.match(text))

    def source(block,start=0):
        return {'block':block.id,'start':start,'end':len(block.source)}

    def witness(parts):
        return [{**source(block,start),'visible_sha256':digest(block.source[start:].encode())}
                for block,start in parts]

    for index,header in enumerate(blocks):
        if header.id not in occupied or not body(header) or not (named:=CREATURE_IDENTIFICATION.match(header.source)):
            continue
        name = person_name(named['name'])
        kind = named['kind'].casefold()
        scene = scenes[header.id]
        if not name:
            continue
        opening = next((i for i in range(index+1,min(index+4,len(blocks)-1))
                        if (opens:=CREATURE_SPEAKS.fullmatch(blocks[i].source))
                        and opens['kind'].casefold()==kind and body(blocks[i]) and speech(blocks[i+1])
                        and all(scenes[block.id]==scene for block in blocks[index:i+2])),None)
        if opening is None:
            continue
        head = [(header,0),(blocks[opening],0),(blocks[opening+1],0)]
        yield scene,name,[source(blocks[opening+1])],witness(head)

        return_terms = {kind,named['classification'].casefold()}
        named_creature = re.compile(rf'\bthe {re.escape(kind)}\b',re.I)
        for pos in range(opening+3,min(opening+31,len(blocks)-1)):
            laugh,first,last = blocks[pos-1:pos+2]
            if any(scenes[block.id]!=scene for block in (laugh,first,last)):
                break
            if CREATURE_IDENTIFICATION.match(first.source):
                break
            if (not (cue:=CREATURE_LAUGHS.fullmatch(laugh.source)) or cue['kind'].casefold() not in return_terms
                    or not body(laugh) or blocks[pos-2].id not in occupied or not speech(first)
                    or not (beat:=CREATURE_EXPRESSION.match(last.source)) or not speech(last,beat.end())):
                continue
            recent = next((block for block in reversed(blocks[max(opening+2,pos-9):pos-2])
                           if block.id not in occupied and body(block) and named_creature.search(block.source)),None)
            if recent is None:
                continue
            facts = witness([*head,(recent,0),(laugh,0),(first,0),(last,0)])
            yield scene,name,[source(first)],facts
            yield scene,name,[source(last,beat.end())],facts
            break


OFFICE = r'(?i:captain|commander|lieutenant|colonel|general|sergeant|chief|director)'
OFFICER_NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN})?'
OFFICE_INTRODUCTION = re.compile(
    rf'\b(?:its|his|her|their|the) (?P<office>{OFFICE})[—–](?P<name>{OFFICER_NAME}),(?=[ \t])')
OFFICE_ACKNOWLEDGMENT = r'(?i:(?:[yn]-)?(?:yes|no)|aye|understood|of course)'
OFFICE_REPLY = re.compile(rf'{OFFICE_ACKNOWLEDGMENT}(?:,?[ \t]+(?i:sir|ma[’\x27]am))?[.!?]')
OFFICE_BEAT = r'(?i:nodded|saluted|snapped to attention|came to attention|stood at attention)'
OFFICE_REACTION = re.compile(rf'(?i:the) (?P<office>{OFFICE}) {OFFICE_BEAT}[—–:][ \t]*')
OFFICE_LISTENER = re.compile(
    rf'["”] (?:the )?{OFFICER_NAME} (?:told|asked|said to) the (?P<office>{OFFICE}), '
    rf'who {OFFICE_BEAT}\.[ \t]*')
NAMED_OFFICE_LISTENER = re.compile(
    rf'["”] (?:the )?{OFFICER_NAME}(?:[ \t]+{PERSON_TOKEN})? '
    rf'(?:told|asked|said to|rumbled to|called to|spoke to) '
    rf'(?P<office>{OFFICE}) (?P<name>{OFFICER_NAME})\.'
    r'(?:[ \t]+["“][^"“”\n]+["”])?[ \t]*')


def named_office_address(text, reply_start):
    """Bind an action beat to the officeholder addressed in the preceding paragraph."""
    start = paragraph_start(text,reply_start)
    beat = OFFICE_REACTION.fullmatch(text,start,reply_start)
    if not beat or not start:
        return None
    previous = paragraph_start(text,start-2)
    address = NAMED_OFFICE_LISTENER.search(text,previous,start-2)
    if (address and address.end()==start-2 and person_name(address['name'])
            and normalize_name(address['office'])==normalize_name(beat['office'])):
        return address
    return None


def unclosed_office_reply(text, start):
    """Recover a terminal acknowledgment only with an adjacent named addressee and reply beat."""
    stop = text.find('\n',start)
    if stop<0:
        stop = len(text)
    end = start + len(text[start:stop].rstrip(' \t'))
    if OFFICE_REPLY.fullmatch(text,start+1,end) and named_office_address(text,start):
        return end
    return None


def office_reply_reports(text, quotes, reports, witness):
    """Link an officeholder's immediate reply to printed identity evidence in the same scene."""
    for quote in quotes:
        if quote in reports or quote.continued_at or quote.missing_opening or text[quote.start] not in '"“':
            continue
        end = quote.end
        if text[end-1] in '"”':
            end -= 1
        if not OFFICE_REPLY.fullmatch(text,quote.start+1,end):
            continue
        identity = named_office_address(text,quote.start)
        if identity:
            proof = witness(identity.start(),quote.end)
            if len(proof)!=2:
                continue
        else:
            start = paragraph_start(text,quote.start)
            listener = OFFICE_LISTENER.search(text,start,quote.start)
            if not listener or listener.end()!=quote.start:
                continue
            office = normalize_name(listener['office'])
            identities = {normalize_name(match['name']):match for match in OFFICE_INTRODUCTION.finditer(
                text,max(0,start-1800),start)
                if (normalize_name(match['office'])==office and person_name(match['name'])
                    and not any(other.start<match.end() and match.start()<other.end for other in quotes))}
            if len(identities)!=1:
                continue
            identity, = identities.values()
            proof = witness(identity.start(),quote.end)
            if not proof:
                continue
        label = f"{identity['office'].title()} {identity['name']}"
        reports[quote] = {'actor':label,'verb':'replied','basis':'verified_cast_report','quote':quote,
                          'mention_start':identity.start('office'),'mention_end':identity.end('name'),
                          'reporting_start':quote.end,'reporting_end':quote.end,'introduction_witness':proof}
