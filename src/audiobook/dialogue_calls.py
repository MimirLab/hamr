"""Verify the remote speaker in a call that follows a source-stated intention."""

from collections import defaultdict
from dataclasses import dataclass
import re

from .character_review import CALL_VOICE
from .core import digest
from .dialogue_anonymous import NEXT_PARAGRAPH
from .dialogue_context import protected_ownership
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name


DEVICE = r'(?:phone|telephone|radio|handset|receiver|communicator|transmission crystal)'
RANKED_CALLER = (rf'(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{1,2}}), '
                 r'(?P<ranking>(?:[A-Z][a-z]+ )?Rank) #?(?P<rank>\d+)')
HOLDS_DEVICE = re.compile(
    rf'\b(?:One[ \t]+)?{RANKED_CALLER}, had (?:a|his|her) (?P<device>{DEVICE}) (?:held|clutched)\b')
INTENDED_CONTACT = re.compile(
    rf'\b(?P<possessive>his|her) (?:boss|master|commander)[—–]the (?:[A-Z][a-z]+ )?Rank #?\d+[ \t]+'
    rf'(?P<callee>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{1,2}}),[^.!?";\n—–]{{3,65}}[—–]would (?:like|want) to know\.')
CALL_START = re.compile(
    rf'(?:\*(?:[ \t]*\*){{2}}[ \t]*\n\n)?{RANKED_CALLER}(?: and [^,.!?;\n"]{{4,85}})?, '
    rf'(?:was (?:trembling|hesitating|shaking|waiting) as (?:he|she) )?'
    rf'(?:activated|keyed|picked up|opened) (?P<possessive>his|her) (?P<device>{DEVICE})\.')
URGENCY = re.compile(r'(?:this|it) (?:had better be|must be|better be) (?P<cue>important|urgent)[,!.?]',re.I)
FIRST_REMOTE_REPORT = re.compile(
    r'(?P<report>[ \t]+it said\.)[ \t]+Followed by (?:a|an) (?:grunt|groan|sigh)\.[ \t]*',re.I)
FIRST_BACKGROUND_SOUND = re.compile(r'[ \t]*(?:Explosions|Gunfire|Noise|Rumbling) in the background\.[ \t]*',re.I)
CALLER_ADDRESS = re.compile(
    r'(?:it|this) is (?P<cue>important|urgent),[ \t]+(?P<title>Master|Captain|Commander),?',re.I)
CALLER_REPORT = re.compile(rf'[ \t]+(?:said|answered|replied) (?P<name>{PERSON_TOKEN})\.[ \t]*')
SECOND_BACKGROUND_SOUND = re.compile(
    r'[ \t]*There was (?:a|an) (?:[a-z-]+ )?(?:cracking|thudding|rattling) sound\.[ \t]+'
    r'Then (?:a|an) (?:howl|groan|roar)(?:,[^.!?;"\n]{4,105})?\.[ \t]*',re.I)
REMOTE_PROMPT = re.compile(r'(?:speak|go on|tell me|keep going)[!.]',re.I)
CALLER_PREAMBLE = re.compile(r'(?P<title>Master|Captain|Commander)[ \t]*(?:—|–|--|,)',re.I)
MAX_INTENT_DISTANCE = 40


@dataclass(frozen=True)
class ContactIntent:
    position: int
    short_name: str
    recipient: str
    possessive: str
    parts: tuple


def _caller_key(match, work):
    # Narration can print either order of the same name. The rank, device,
    # and the later short reporting name corroborate that link.
    return (work,tuple(sorted(normalize_name(match['name']).split())),
            normalize_name(match['ranking']),match['rank'],match['device'])


def _witness_part(block, visible):
    part = {'block':block.id,'start':0,'end':len(block.source)}
    if block.role=='body' and not block.issue and not protected_ownership(block,part):
        return {**part,'visible_sha256':digest(visible(block).encode())}


def planned_contacts(blocks, block_scenes, block_works, visible):
    """Index contact intentions and intervening activations within the same work."""
    intents = defaultdict(list)
    activations = defaultdict(list)
    for index,block in enumerate(blocks):
        if block.role!='body' or block.issue or 'Rank ' not in block.source:
            continue
        text = visible(block)
        work = block_works[block.id]
        if opening:=CALL_START.fullmatch(text):
            activations[_caller_key(opening,work)].append(index)
        holder = HOLDS_DEVICE.search(text)
        if not holder or index+2>=len(blocks) or not person_name(holder['name']):
            continue
        thought,intention = blocks[index+1:index+3]
        if not block_scenes[block.id]==block_scenes[thought.id]==block_scenes[intention.id]:
            continue
        target = INTENDED_CONTACT.search(visible(intention))
        if not target or not (recipient:=person_name(target['callee'])):
            continue
        words = normalize_name(holder['name']).split()
        candidates = {name for name in words if re.search(
            rf'\b{re.escape(name)}[ \t]+(?:supposed|thought|realized)\b',visible(thought),re.I)}
        if len(candidates)!=1:
            continue
        parts = tuple(_witness_part(part,visible) for part in (block,thought,intention))
        if all(parts):
            short_name, = candidates
            intents[_caller_key(holder,work)].append(ContactIntent(
                index+2,short_name,recipient,target['possessive'],parts))
    return intents,activations


def apply_planned_call(text, quotes, direct, witness, contacts, positions, work):
    """Bind a remote reply and the local caller’s return through the printed contact."""
    opening = CALL_START.match(text)
    if not opening or not (caller_name:=person_name(opening['name'])):
        return direct
    outer = [quote for quote in quotes if not quote.depth]
    if len(outer)<8:
        return direct
    first,interrupted,aside,address,followup,exclamation,request,finish = outer[:8]
    if any(quote.missing_opening or quote.continued_at or text[quote.start] not in '"“'
           for quote in outer[:8]):
        return direct
    bridge = text[opening.end():first.start].rstrip(' \t')
    if (not bridge.startswith('\n\n') or not bridge.endswith('\n\n')
            or '\n\n' in bridge[2:-2] or not CALL_VOICE.match(bridge[2:])):
        return direct
    remote_intent = URGENCY.fullmatch(text,first.start+1,first.end-1)
    local_address = CALLER_ADDRESS.fullmatch(text,address.start+1,address.end-1)
    local_report = CALLER_REPORT.fullmatch(text,address.end,followup.start)
    honorific = CALLER_PREAMBLE.match(text,finish.start+1,finish.end-1)
    if (not remote_intent or not local_address or not local_report or not honorific
            or not REMOTE_PROMPT.fullmatch(text,request.start+1,request.end-1)
            or remote_intent['cue'].casefold()!=local_address['cue'].casefold()
            or local_address['title'].casefold()!=honorific['title'].casefold()):
        return direct
    first_tag = FIRST_REMOTE_REPORT.fullmatch(text,first.end,interrupted.start)
    if (not first_tag or not FIRST_BACKGROUND_SOUND.fullmatch(text,interrupted.end,aside.start)
            or not SECOND_BACKGROUND_SOUND.fullmatch(text,exclamation.end,request.start)
            or not all(NEXT_PARAGRAPH.fullmatch(text,left.end,right.start) for left,right in (
                (aside,address),(followup,exclamation),(request,finish)))):
        return direct
    local_parts = witness(opening.start('name'),finish.end)
    if len(local_parts)!=6:
        return direct
    position = positions[local_parts[0]['block']]
    key = _caller_key(opening,work)
    intents,activations = contacts
    preceding = max((index for index in activations.get(key,()) if index<position),default=-1)
    candidates = [intent for intent in intents.get(key,())
                  if preceding<intent.position<position and position-intent.position<=MAX_INTENT_DISTANCE
                  and intent.short_name==normalize_name(local_report['name'])
                  and intent.possessive==opening['possessive']]
    if len(candidates)!=1:
        return direct
    intent, = candidates
    if normalize_name(intent.recipient)==normalize_name(caller_name):
        return direct
    reports = {row['quote']:row for row in direct}
    if any(quote in reports for quote in (interrupted,aside,exclamation,request,finish)):
        return direct
    if (old:=reports.get(first)) and normalize_name(old['actor'])!='it':
        return direct
    if (caller:=reports.get(address)) and normalize_name(caller['actor']) not in {
            intent.short_name,normalize_name(caller_name)}:
        return direct
    proof = [*intent.parts,*local_parts]
    remote = {'actor':intent.recipient,'mention_start':local_address.start('title'),
              'mention_end':local_address.end('title'),'basis':'verified_cast_report',
              'introduction_witness':proof}
    for quote in (first,interrupted,aside,exclamation,request):
        end = first_tag.end('report') if quote==first else quote.end
        reports[quote] = {**remote,'quote':quote,'verb':'said','reporting_start':quote.end,'reporting_end':end}
    reports[finish] = {'actor':caller_name,'mention_start':opening.start('name'),'mention_end':opening.end('name'),
                       'quote':finish,'verb':'said','reporting_start':finish.end,'reporting_end':finish.end,
                       'basis':'verified_cast_report','introduction_witness':proof}
    return sorted(reports.values(),key=lambda row:row['quote'].start)
