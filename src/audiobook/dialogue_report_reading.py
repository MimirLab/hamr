"""Attribute exchanges around a recovered report and the companions who read it."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import compatible
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


CHECKS_WELLBEING = re.compile(r"Are you (?:okay|alright|all right)\?",re.I)
APPROACHES_TO_SOOTHE = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:rushed|hurried|ran) up to (?:him|her), "
    r"(?:stroked|held|embraced) (?:him|her)\b[^.!?]{0,80}\.[ \t]*")
LOOKS_AT_OBSERVER = re.compile(
    rf"(?:He|She) (?:looked up at|turned to) (?P<name>{REPORT_NAME}), who was (?:staring|looking) at "
    r"(?:him|her)\b[^.!?]{0,80}\.[ \t]*")
CALLS_NAME = re.compile(rf"(?:…|\.{3})?(?P<name>{REPORT_NAME})\?")
NODS = re.compile(r"(?P<subject>He|She) nodded\.[ \t]*")
AFFIRMS = re.compile(r"(?:yes|yeah|I am)[.!]",re.I)
REACTS_WITH_WARMTH = re.compile(
    rf"[ \t]*(?:For some reason )?(?P<name>{REPORT_NAME}) felt (?:a |the )?flush of warmth\b"
    r"[^.!?]{0,55}\.[ \t]*")
REACTION = re.compile(r"(?:oh|ah)[.!]",re.I)
HANDS_OFF_FOR_READING = re.compile(
    rf"(?P<sender>{REPORT_NAME}) handed (?:it|the [a-z ]{{3,27}}) (?:off )?to (?P<name>{REPORT_NAME})"
    r"(?:, [a-z ]{3,24})?\.[ \t]+(?P<subject>She|He) (?:flipped|leafed|went) through the pages\b")
PAUSE_BEFORE_COMMENT = re.compile(r"(?:After (?:a bit|a moment|a pause)|Eventually)[—–,][ \t]*")
WEIGHS_READING = re.compile(r"that[’\x27]s(?:[ \t…,.]*)interesting[.,!]",re.I)
CONTEMPLATES_READING = re.compile(
    r"[ \t]*(?P<subject>he|she) (?:said|murmured)(?: at last| finally)\.[ \t]+"
    r"(?P=subject) sounded (?:a little |rather )?(?:distant|thoughtful)\.[ \t]+"
    r"(?P=subject) bit (?:his|her) lip\.[ \t]*",re.I)
NEEDS_TIME_TO_THINK = re.compile(r"\b(?:need|have) to think about (?:this|it)\b",re.I)
GREETS_OFFICIAL = re.compile(r"(?:Mayor|Governor|Director) (?P<name>[A-Z][\w’\x27-]*)[!,]")
WELCOMING_GREETER = re.compile(
    rf"(?P<name>{REPORT_NAME})\b[^“”\"\r\n]{{12,280}}"
    r"\b(?:He|She) greeted (?:him|her|the man|the woman) with a smile\b[^.!?]{0,40}\.[ \t]*")
TURNS_TO_GUEST = re.compile(
    rf"(?P<subject>He|She) turned to (?P<name>{REPORT_NAME})(?:, [a-z ]{{4,35}})?\.[ \t]*")
THANKS_GUEST = re.compile(r"\b(?:must|want to|would like to) thank you[.!]",re.I)
GUEST_ACKNOWLEDGES = re.compile(rf"(?P<name>{REPORT_NAME}) nodded\.")
NOTICE_OF_RECRUITMENT = re.compile(r"\b(?:it[’\x27]s|it is) time for (?:[a-z ]{2,22} )?recruitment\b",re.I)
EXPLAINS_REPORT = re.compile(r"\bthat was (?:a|the) (?:scouting|field|survey) report\.",re.I)
SPEAKS_SUDDENLY = re.compile(r"[ \t]*(?P<subject>he|she) said (?:out of the blue|suddenly)\.[ \t]*")
SPEAKS_QUIETLY = re.compile(r"[ \t]*(?P<subject>he|she) (?:murmured|said quietly)\.[ \t]*")
REFERS_TO_REPORT_TIMELINE = re.compile(r"\bthis isn[’\x27]t the first time\b",re.I)


def reported_owner(row):
    if row and row.quotes[0].get('basis')=='explicit_reporting_clause':
        return row.quotes[0]['speaker']


def checks_a_distressed_companion(sequence, pos, scene, question):
    approach = APPROACHES_TO_SOOTHE.fullmatch(question.before)
    caregiver = person(sequence,scene,approach)
    if not caregiver or question.after.strip():
        return
    previous = next((index for index in range(pos-1,max(pos-9,-1),-1) if sequence.turns.get(index)),None)
    earlier = sequence.row(previous,scene,1) if previous is not None else None
    answer,reaction = (sequence.row(pos+i,scene,1) for i in (1,2))
    if (not earlier or not answer or answer.after.strip()
            or not reaction or reaction.before.strip() or not REACTION.fullmatch(reaction.words())):
        return
    partner = person(sequence,scene,CALLS_NAME.fullmatch(earlier.words()))
    observer = person(sequence,scene,LOOKS_AT_OBSERVER.fullmatch(earlier.before))
    warmed = person(sequence,scene,REACTS_WITH_WARMTH.fullmatch(reaction.after))
    nod = NODS.fullmatch(answer.before)
    if (not partner or partner==caregiver or observer!=caregiver or warmed!=caregiver
            or not AFFIRMS.match(answer.words()) or not nod
            or not compatible(sequence.roles[partner],nod['subject'].casefold())):
        return
    if proof:=sequence.proof(previous,pos+2,scene,{caregiver,partner}):
        yield assignments(caregiver,question,reaction)+assignments(partner,answer),proof,()


def considers_an_item_just_read(sequence, pos, scene, remarks):
    if (remarks.after.strip() or not PAUSE_BEFORE_COMMENT.fullmatch(remarks.before)
            or not WEIGHS_READING.fullmatch(remarks.words(0))
            or not NEEDS_TIME_TO_THINK.search(remarks.words())):
        return
    handoff = HANDS_OFF_FOR_READING.match(sequence.text(pos-1) or '')
    report = CONTEMPLATES_READING.fullmatch(gap(remarks))
    reader = person(sequence,scene,handoff)
    giver = person(sequence,scene,{'name':handoff['sender']}) if handoff else None
    if (not reader or not giver or reader==giver or not report
            or handoff['subject'].casefold()!=report['subject'].casefold()
            or not compatible(sequence.roles[reader],report['subject'].casefold())):
        return
    if proof:=sequence.proof(pos-1,pos,scene,{reader,giver}):
        yield assignments(reader,remarks),proof,()


def welcomes_an_official(sequence, pos, scene, greeting):
    greeter = person(sequence,scene,WELCOMING_GREETER.fullmatch(greeting.before))
    answer,thanks = (sequence.row(pos+i,scene,n) for i,n in ((1,2),(2,1)))
    official = reported_owner(answer)
    if (not greeter or not official or official==greeter or greeting.after.strip()
            or sequence.roles[official]['label'].casefold()!='the '+greeting.words().split()[0].casefold()):
        return
    if proof:=sequence.proof(pos,pos+1,scene,{greeter,official}):
        yield assignments(greeter,greeting),proof,()
    if not thanks or thanks.after.strip() or not THANKS_GUEST.search(thanks.words()):
        return
    turn = TURNS_TO_GUEST.fullmatch(thanks.before)
    guest = person(sequence,scene,turn)
    if (guest and guest not in (greeter,official)
            and compatible(sequence.roles[official],turn['subject'].casefold())
            and person(sequence,scene,GUEST_ACKNOWLEDGES.match(sequence.text(pos+3) or ''))==guest
            and (proof:=sequence.proof(pos+1,pos+3,scene,{official,guest}))):
        yield assignments(official,thanks),proof,()


def interprets_a_report(sequence, pos, scene, opening):
    if (not bare(opening) or not NOTICE_OF_RECRUITMENT.search(opening.words(0))
            or not EXPLAINS_REPORT.match(opening.words()) or not (starts:=SPEAKS_SUDDENLY.fullmatch(gap(opening)))):
        return
    explanation,ack,reflection,last = (sequence.row(pos+i,scene,n) for i,n in ((2,2),(3,1),(4,2),(5,1)))
    reader,listener = reported_owner(explanation),reported_owner(last)
    if (not reader or not listener or reader==listener or not ack or not AFFIRMS.fullmatch(ack.words())
            or person(sequence,scene,GUEST_ACKNOWLEDGES.match(ack.before))!=listener
            or not compatible(sequence.roles[reader],starts['subject'].casefold())):
        return
    if proof:=sequence.proof(pos,pos+3,scene,{reader,listener}):
        yield assignments(reader,opening),proof,()
    if (bare(reflection) and REFERS_TO_REPORT_TIMELINE.match(reflection.words())
            and (aside:=SPEAKS_QUIETLY.fullmatch(gap(reflection))) and aside['subject']==starts['subject']
            and (proof:=sequence.proof(pos+2,pos+5,scene,{reader,listener}))):
        yield assignments(reader,reflection),proof,()


def witnessed_report_readings(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if row:=sequence.row(pos,scene,1):
            if CHECKS_WELLBEING.fullmatch(row.words()):
                yield from checks_a_distressed_companion(sequence,pos,scene,row)
            elif GREETS_OFFICIAL.match(row.words()):
                yield from welcomes_an_official(sequence,pos,scene,row)
        elif row:=sequence.row(pos,scene,2):
            yield from considers_an_item_just_read(sequence,pos,scene,row)
            yield from interprets_a_report(sequence,pos,scene,row)
