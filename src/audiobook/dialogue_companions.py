"""Unify descriptions within an encounter using the people named at its turning point."""
from collections import defaultdict
from dataclasses import dataclass
import re

from .character_review import descriptor_multiplicity
from .dialogue_analysis import nominal_report_end
from .dialogue_continuity import verified_parts
from .dialogue_identity import PERSON_TOKEN, scene_scope
from .dialogue_visits import narrative


NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
RUNNER = re.compile(r'\bIt was the (?P<trait>[a-z-]+) one\b',re.I)
FALLS = re.compile(r'\b(?:went|fell|dropped) down\b',re.I)
SHOCKED_OBSERVER = re.compile(
    r'\ba (?P<description>(?:[a-z-]+ ){0,2}(?:girl|woman|boy|man)),? (?:gasped|cried|shouted)[,:][ \t]*$',re.I)
STILL_DOWN = re.compile(
    r'The (?P<head>girl|woman|boy|man)\b[^\n]{0,330}\b(?:on one knee|on the ground|unable to (?:stand|get up))\b',re.I)
CALLS_IN_DISTRESS = re.compile(r'(?:no|oh no|stop|wait)[!?]',re.I)
COMES_TO_AID = re.compile(
    rf'(?P<helper>{NAME}) (?:knelt|crouched|dropped to (?:his|her) knees) (?:by|beside|at) '
    rf"(?P<patient>{NAME})(?:['’]s side)?(?=,|\.)")
URGES_RECOVERY = re.compile(r"\b(?:get up|stay with me|are you (?:okay|all right)|you['’]re okay)\b",re.I)
RELATION = r'boyfriend|girlfriend|fianc[ée]e?|husband|wife|partner'
NAMES_PARTNER = re.compile(rf"My (?P<relation>{RELATION}),?[ \t]+(?P<name>{NAME}),")
RECALLS_PARTNER = re.compile(
    rf"\b(?P<name>{NAME}), (?:his|her) (?:[a-z-]+ ){{0,6}}(?P<relation>{RELATION})\b")
RETURNS_TO_DESCRIPTION = re.compile(
    r"\b(?:explain(?:ed)?|answer(?:ed)?|tell|told|say|said) to the (?P<head>girl|woman|boy|man)\b",re.I)


@dataclass(frozen=True)
class Encounter:
    rescue: int
    speaker: str
    patient: str
    description: str
    patient_head: str
    patient_trait: str
    outcry: dict
    proof: list


def injury_encounters(sequence):
    """Use the immediate named continuation to identify the victim and the caller."""
    blocks = sequence.blocks
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        outcry = sequence.row(pos,scene,1)
        before,after = sequence.text(pos-1) or '',sequence.text(pos+1) or ''
        if (not outcry or outcry.after.strip() or not CALLS_IN_DISTRESS.fullmatch(outcry.words())
                or not (runner:=RUNNER.search(before)) or not FALLS.search(outcry.before)
                or not (observer:=SHOCKED_OBSERVER.search(outcry.before)) or not (victim:=STILL_DOWN.match(after))):
            continue
        rescue = pos+3
        if rescue>=len(blocks) or blocks[pos+2].issue or not (
                blocks[pos+2].role=='scene_break' or re.fullmatch(r'(?:\*\s*){3,}',blocks[pos+2].source.strip())):
            continue
        named = sequence.row(rescue,scene+1,1)
        if not named or not (aid:=COMES_TO_AID.match(named.before)) or not URGES_RECOVERY.search(named.words()):
            continue
        names = sequence.names(scene+1)
        helper,patient = names.get(aid['helper']),names.get(aid['patient'])
        if (helper and patient and helper!=patient
                and all(scene_scope(sequence.roles[role]) is None for role in (helper,patient))
                and sequence.speaker(named.quotes[0]) in (None,helper)):
            yield Encounter(rescue,helper,patient,observer['description'].casefold(),victim['head'].casefold(),
                            runner['trait'].casefold(),outcry.quotes[0],verified_parts(blocks[pos-1:rescue+1]))


def remembered_partner(sequence,event,claim):
    for index in range(max(1,event.rescue-128),event.rescue):
        paragraph = sequence.text(index)
        if not paragraph or sequence.turns.get(index) or sequence.turns.get(index-1):
            continue
        if not any(match.groupdict()==claim.groupdict() for match in RECALLS_PARTNER.finditer(paragraph)):
            continue
        scene = sequence.scenes[sequence.blocks[index].id]
        prior = sequence.subjects(index-1,scene)
        if prior and prior[0][0]==0 and {role for _,_,role in prior}=={event.speaker}:
            yield index


def recovered_companions(sequence,event):
    """Carry each participant into the immediately following view of the same group."""
    blocks = sequence.blocks
    scene = sequence.scenes[blocks[event.rescue].id]+1
    stop = min(len(blocks),event.rescue+96)
    positions = [i for i in range(event.rescue+1,stop) if sequence.scenes[blocks[i].id]==scene]
    if not positions:
        return
    description = event.description
    head = description.split()[-1]
    if head==event.patient_head:
        return
    rich_forms = re.compile(rf'\bthe (?:[a-z-]+ ){{0,2}}{re.escape(description)}\b',re.I)
    boy_form = 'the '+event.patient_head
    short_form = 'the '+head
    scoped = defaultdict(list)
    for role,data in sequence.roles.items():
        if scene_scope(data)==scene:
            label = data['label']
            end = nominal_report_end(label,household_roles=True,plain_manner=True)
            scoped[label[:end].casefold()].append(role)
    participants = scoped.get('the '+description)
    if not participants or not (patients:=scoped.get(boy_form)):
        return
    patient_reminder = re.compile(
        rf'\bone of the {event.patient_head}s, (?:this|that) {event.patient_trait}\b[^.!?\n]{{0,85}}, {boy_form}\b',re.I)
    injury_echo = [i for i in positions if patient_reminder.search(sequence.text(i) or '')]
    if len(injury_echo)!=1:
        return
    anchor = injury_echo[0]
    nearby_reporters = [(i,assignment) for i in positions if anchor<i<=anchor+10 for assignment in sequence.turns.get(i,())
                        if assignment.get('basis')=='explicit_reporting_clause']
    matching_claims = []
    for index,quote in nearby_reporters:
        if sequence.speaker(quote) not in participants:
            continue
        group = sequence.turns[index]
        row = sequence.row(index,scene,len(group))
        if row and (claim:=NAMES_PARTNER.match(row.words(group.index(quote)))):
            matching_claims.extend((index,earlier) for earlier in remembered_partner(sequence,event,claim))
    if len(matching_claims)!=1:
        return
    claim,earlier = matching_claims[0]
    companion_forms = {label for label in scoped if label.startswith('the ') and label.endswith(' '+head)}
    rich = {label for label in companion_forms if rich_forms.fullmatch(label)}
    forms = rich|{short_form,boy_form}
    multiple = descriptor_multiplicity(forms)
    if any(multiple.search(narrative(sequence.text(i) or '',sequence.positions[blocks[i].id],
                                     0,len(sequence.text(i) or ''))) for i in positions):
        return
    proof = [*verified_parts(blocks[earlier-1:earlier+1]),*event.proof,*
             verified_parts([blocks[anchor],blocks[claim]])]
    for patient in patients:
        yield patient,event.patient,scene,proof
    for label in sorted(rich):
        for participant in scoped[label]:
            yield participant,event.speaker,scene,proof
    if short_form in scoped and companion_forms<=rich|{short_form}:
        narrowed = [i for i in positions if i>claim and (p:=sequence.text(i))
                    and (match:=RETURNS_TO_DESCRIPTION.search(p)) and match['head'].casefold()==head
                    and any(rich_forms.search(sequence.text(j) or '') and sequence.turns.get(j)
                            for j in range(max(claim,i-2),i))]
        if narrowed:
            proof = [*proof,*verified_parts(blocks[narrowed[0]-2:narrowed[0]+1])]
            for participant in scoped[short_form]:
                yield participant,event.speaker,scene,proof
