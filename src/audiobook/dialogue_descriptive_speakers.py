"""Resolve a descriptive speaker when the scene independently names the same participant."""
from collections import defaultdict
import re

from .character_review import descriptor_multiplicity
from .dialogue_continuity import verified_parts
from .dialogue_identity import PERSON_TOKEN, scene_scope
from .dialogue_visits import narrative


NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
DESCRIPTION = r'(?:[a-z-]+ ){0,3}(?:boy|girl|man|woman|gentleman|lady|visitor|guard|servant|waiter)'
REFERS_TO_PARTICIPANT = re.compile(rf'(?P<name>{NAME}) (?:tells|told) me\b')
ENTERS_IN_QUESTION = re.compile(
    rf'\b(?:in came|in walked|entered) the (?P<form>{DESCRIPTION}) in question\b',re.I)
PUTS_OFF = re.compile(rf'(?:Later|Wait|Not now),[ \t]+(?P<name>{NAME})[!.]')
INTERRUPTING_REPORT = re.compile(
    rf'[ \t]*(?:(?:snapped|said|called|interrupted|exclaimed) (?P<inverted>{NAME})|'
    rf'(?P<subject>{NAME}) (?:snapped|said|called|interrupted|exclaimed))\.[ \t]*')
ACKNOWLEDGES = re.compile(r"(?:oh,? )?(?:right\b|yes\b|of course\b)[^.!?]*(?:sorry|sir|ma[’\x27]am)[.!]",re.I)
LEAVES = re.compile(r'(?:walked|went|hurried|scurried|stepped|moved) (?:off|away|out)\.[ \t]*',re.I)
NAMED_ATTENTION = re.compile(
    r'[ \t]+(?:considered|regarded|studied|eyed|looked at|peered at) (?:him|her|them)\.[ \t]*')
DESCRIPTIVE_GESTURE = re.compile(
    rf'The (?P<form>{DESCRIPTION}) (?:shrugged|sighed|nodded|frowned|paused|shook (?:his|her) head)\.[ \t]*')
NAMED_LISTENER = re.compile(
    rf'(?P<name>{NAME}) (?:took a (?:sip|drink)|nodded|looked up|raised an eyebrow|leaned (?:forward|back))'
    r'[^.!?\n]{0,70}\.[ \t]*')
COPULA_DESCRIPTION = re.compile(r'[ \t]+was an?[ \t]+[a-z,-]+(?: [a-z,-]+){0,5}$',re.I)


def scoped_role(sequence,scene,label):
    roles = {role for form,role in sequence.names(scene).items()
             if form.casefold()==label and scene_scope(sequence.roles[role])==scene}
    if len(roles)==1:
        role, = roles
        return role


def competing_description(sequence,scene,label):
    pattern = descriptor_multiplicity((label,))
    for index,block in enumerate(sequence.blocks):
        if sequence.scenes[block.id]!=scene or not (text:=sequence.text(index)):
            continue
        prose = narrative(text,sequence.positions[block.id],0,len(text))
        if pattern.search(prose):
            return True
    return False


def addressed_returning_speakers(sequence, pos, scene):
    entrance = sequence.row(pos,scene,1)
    previous = sequence.row(pos-1,scene,2)
    correction = sequence.row(pos+3,scene,2)
    departure = sequence.row(pos+4,scene,1)
    if (not entrance or not previous or not correction or not departure or entrance.after.strip()
            or any(sequence.scenes[sequence.blocks[index].id]!=scene or sequence.text(index) is None
                   for index in (pos+1,pos+2))
            or not (arrives:=ENTERS_IN_QUESTION.search(entrance.before))
            or not (reference:=REFERS_TO_PARTICIPANT.match(previous.words()))
            or not (dismissal:=PUTS_OFF.fullmatch(correction.words(0)))
            or reference['name']!=dismissal['name'] or correction.before.strip() or departure.before.strip()
            or not ACKNOWLEDGES.fullmatch(departure.words())):
        return
    label = 'the '+arrives['form'].casefold()
    names = sequence.names(scene)
    named = names.get(reference['name'])
    descriptor = scoped_role(sequence,scene,label)
    first,second = correction.parts
    if (not descriptor or not named or scene_scope(sequence.roles[named]) is not None
            or not (tag:=INTERRUPTING_REPORT.fullmatch(correction.text,first['end'],second['start']))
            or not (interrupter:=names.get(tag['inverted'] or tag['subject']))
            or named==interrupter or sequence.speaker(previous.quotes[0])!=interrupter
            or previous.quotes[0].get('basis')!='explicit_reporting_clause'
            or not re.fullmatch(rf'[ \t]+{re.escape(label)} {LEAVES.pattern}',departure.after,re.I)):
        return
    anchors = []
    for index in range(max(0,pos-48),pos):
        group = sequence.turns.get(index)
        if not group or not any(q.get('basis')=='explicit_reporting_clause' and sequence.speaker(q)==descriptor
                                for q in group):
            continue
        row = sequence.row(index,scene,len(group))
        if not row or not any(who==named and start==0 and NAMED_ATTENTION.fullmatch(row.before,end)
                              for start,end,who in sequence.subjects(index,scene)):
            return
        anchors.append(sequence.blocks[index])
    if not competing_description(sequence,scene,label):
        proof = verified_parts([*anchors,*sequence.blocks[pos-1:pos+5]])
        yield descriptor,named,scene,proof,'addressed_returning_speaker'


def introduced_description(sequence, pos, scene, owner, description):
    for index in range(max(0,pos-48),pos):
        block = sequence.blocks[index]
        source = sequence.text(index)
        previous_scene = sequence.scenes[block.id]
        if (previous_scene not in (scene-1,scene) or not source or sequence.turns.get(index)):
            continue
        for start,end,role in sequence.subjects(index,previous_scene):
            if (start or role!=owner or not (mention:=re.search(
                    rf'\b{re.escape(description)}(?=[,.!?:—–]|[ \t]+(?:with|who)\b|$)',source[end:],re.I))):
                continue
            before = source[end:end+mention.start()].rstrip()
            if re.fullmatch(r'[ \t]+was an?',before,re.I) or COPULA_DESCRIPTION.fullmatch(before):
                return block


def described_conversation_speakers(sequence,pos,scene):
    gesture = sequence.row(pos,scene,1)
    if not gesture or gesture.after.strip() or not (beat:=DESCRIPTIVE_GESTURE.fullmatch(gesture.before)):
        return
    lead = sequence.row(pos-1,scene,2)
    prompt = sequence.row(pos+1,scene,1)
    response = sequence.row(pos+2,scene,2)
    if (not lead or not prompt or not response or not prompt.words().endswith('?')
            or not (questioner:=NAMED_LISTENER.fullmatch(prompt.before))
            or lead.quotes[0].get('basis')!='explicit_reporting_clause'
            or response.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    owner = sequence.speaker(lead.quotes[0])
    others = sequence.names(scene).get(questioner['name'])
    label = 'the '+beat['form'].casefold()
    descriptor = scoped_role(sequence,scene,label)
    if (not owner or not others or owner==others or not descriptor or owner==descriptor
            or scene_scope(sequence.roles[owner]) is not None or sequence.speaker(response.quotes[0])!=owner):
        return
    if ((introduced:=introduced_description(sequence,pos,scene,owner,beat['form']))
            and not competing_description(sequence,scene,label)):
        proof = verified_parts([introduced,*sequence.blocks[pos-1:pos+3]])
        yield descriptor,owner,scene,proof,'introduced_conversation_speaker'


PANEL_REPORTS_MAN = re.compile(
    r'[ \t]*said (?P<label>the man)\.[ \t]+He was red-faced\.[ \t]*')
PANEL_NAME = re.compile(rf'(?P<name>{PERSON_TOKEN}) {PERSON_TOKEN}(?: {PERSON_TOKEN})?')
PANEL_LEVEL = re.compile(r'Essence Level \d+')
SPEAKER_CALLS_FOR_ATTENTION = re.compile(
    r"Yeah, you![ \t]+I[’\x27]m talking to you!", re.I)
ADDRESSES_MAN_BY_NAME = re.compile(rf'Quiet, (?P<name>{PERSON_TOKEN})[,.!]')


def descriptor_named_by_identification_panel(sequence, pos, scene):
    call = sequence.row(pos, scene, 1)
    if not call or call.before.strip() or not SPEAKER_CALLS_FOR_ATTENTION.fullmatch(call.words()):
        return
    actor = call.quotes[0]
    report = PANEL_REPORTS_MAN.fullmatch(call.after)
    panel = PANEL_NAME.fullmatch(sequence.text(pos + 1) or '')
    interruption = sequence.row(pos + 4, scene, 2)
    if (actor.get('basis') != 'explicit_reporting_clause' or not report or not panel or not interruption
            or not PANEL_LEVEL.fullmatch(sequence.text(pos + 2) or '')):
        return
    address = ADDRESSES_MAN_BY_NAME.fullmatch(interruption.words(0))
    if not address or address['name'] != panel['name']:
        return
    descriptor = scoped_role(sequence, scene, report['label'])
    named = sequence.names(scene).get(panel['name'])
    interrupter = interruption.quotes[0]
    if (not descriptor or not named or descriptor != sequence.speaker(actor)
            or descriptor == named or scene_scope(sequence.roles[named]) is not None
            or interrupter.get('basis') != 'explicit_reporting_clause'
            or sequence.speaker(interrupter) in (None, descriptor, named)
            or competing_description(sequence, scene, report['label'])):
        return
    if proof := sequence.proof(pos, pos + 4, scene, {descriptor, named, sequence.speaker(interrupter)}):
        yield descriptor, named, scene, proof, 'identified_speaking_combatant'


def named_descriptive_speakers(sequence, *, identification_panels=False):
    matches = defaultdict(list)
    witnesses = [addressed_returning_speakers, described_conversation_speakers]
    if identification_panels:
        witnesses.append(descriptor_named_by_identification_panel)
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        for identify in witnesses:
            for link in identify(sequence,pos,scene):
                matches[link[0]].append(link)
    for links in matches.values():
        if len({link[1] for link in links})==1:
            yield links[0]
