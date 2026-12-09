"""Identify a speaker through a reported introduction or resumed personal account."""

import re

from .cast_sequence import ACKNOWLEDGMENT, assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


OPENS_MOUTH = re.compile(rf'(?:Then )?(?P<name>{REPORT_NAME}) opened (?:his|her) mouth\.')
THIRD_PERSON_INTRODUCTION = re.compile(r'\b(?:has told|told) me (?:of|about) you\b',re.I)
BLINKS = re.compile(rf'(?P<name>{REPORT_NAME}) (?:blinked|frowned)\.[ \t]*')
ASKS_WHO = re.compile(r'(?:what|who|who was that)\?',re.I)
FULL_NAME = re.compile(rf'{REPORT_NAME}\.')
RECOGNITION = re.compile(r'(?:ah|oh)[.!]',re.I)
EXPLAINS_ACQUAINTANCE = re.compile(r'(?:She|He) (?:said|told me)\b.+\b(?:you|your)\b')
CONSIDERS_PARTNER = re.compile(
    rf'(?P<listener>{REPORT_NAME}) (?:shrugged|nodded), and for a moment (?P<name>{REPORT_NAME}) '
    r'was silent, (?:considering|watching) (?:him|her)\.[ \t]+Then (?:a hint of )?a smile came on (?:his|her) face\.[ \t]*')
WISH_TO_FIGHT = re.compile(r'you (?:wish|want) to (?:fight|challenge|spar with) me[.!?]',re.I)
TAPS_HEART = re.compile(
    rf'(?P<name>{REPORT_NAME}) was (?:surprised|startled)[—–][^.!?]{{4,80}}\?[ \t]+'
    r'Then the (?:man|woman) tapped a fist to (?:his|her) heart\.[ \t]*')
RECOGNIZES_INTENT = re.compile(r'\bI see it in your eyes\b',re.I)
HONESTY = re.compile(rf'\b(?P<name>{REPORT_NAME})[’\x27]s feelings came through clear again\.')
OFFERS_RETRY = re.compile(r'\bseek me out\.[ \t]+I will give you\b',re.I)
OFFERS_HAND = re.compile(r'(?:He|She) stepped closer, held out a hand\.')
SHAKES_HAND = re.compile(rf'(?:And )?(?P<name>{REPORT_NAME}) shook it (?:firmly|warmly)\.')

CATCHES_UP = re.compile(
    rf'(?:Then )?(?P<name>{REPORT_NAME}) (?:started |began )?catching (?P<listener>{REPORT_NAME}) up on\b')
ANNOUNCES_PROGRESS = re.compile(r'\bguess who has\b',re.I)
POINTS_TO_SELF = re.compile(r'[ \t]*(?:And )?(?:she|he) jabbed a thumb at (?:herself|himself)\.')
CHECKS_CLAIM = re.compile(rf'(?P<name>{REPORT_NAME}) blinked\b[^.!?]{{4,75}}\b(?:inspected|checked) (?:her|him) and found it was true\.')
BROKE_THROUGH = re.compile(r'(?:I )?just broke through\b',re.I)
EMBARRASSED_REPORT = re.compile(r'[ \t]*(?:He|She) said\.[ \t]+Then (?:he|she) felt [^.!?]{3,60}\b(?:embarrassed|ashamed)\b[^.!?]{0,30}\.[ \t]*')
ENCOURAGES = re.compile(r'you can do it[.!]',re.I)
THANKS = re.compile(r'\bthank you\b',re.I)
PATS_CHILD = re.compile(
    rf'[ \t]*(?:said|chirped) (?P<name>{REPORT_NAME})(?: [a-z]+ly)?\.[ \t]+'
    rf'This earned (?:him|her) another head pat, which (?P<child>{REPORT_NAME}) was very pleased about\.[ \t]*')

RESUMES_ACCOUNT = re.compile(r'where was I\?[ \t]+(?:right|yes|oh yes)[!.]',re.I)
POINTS_AT_PARTNER = re.compile(rf'[ \t]*(?:Then )?(?:she|he) jabbed a finger right at (?P<name>{REPORT_NAME})[’\x27]s chest\b')
CHALLENGES = re.compile(r'\bI (?:hereby )?challenge you to\b',re.I)
ASKS_TO_WAIT = re.compile(r'let me (?:break through|finish|prepare|train) first[,.!]',re.I)
YAWNS = re.compile(r'[ \t]*(?:He|She) yawned\.[ \t]*')
CONCEDES = re.compile(r'(?:grr[.… ]+)?fine[.!]',re.I)
RETURNS_TO_TOPIC = re.compile(r'(?:well[, ]+)?anyway\b',re.I)

IDENTIFIES = re.compile(r'\bthat[’\x27]s the other .{2,35} I told you about\b',re.I)
RECOGNIZES_NAME = re.compile(rf'(?P<name>{REPORT_NAME}) had a feeling (?:he|she) knew who (?:she|he) was talking about\.[ \t]*')
PERKS_UP = re.compile(rf'(?P<name>{REPORT_NAME}) perked up[;,.][ \t]+[^.!?]{{4,75}}\.[ \t]*')
CONFIRMS = re.compile(r"\bthat[’\x27]s right\b[^.!?]{0,20}[.!?][ \t]+how[’\x27]d you know\?",re.I)
HEARS_ENCOUNTER = re.compile(
    rf'(?:And )?(?P<name>{REPORT_NAME}) talked about the (?:encounter|meeting) (?:he|she)[’\x27]d just had\.[ \t]+'
    rf'(?P<listener>{REPORT_NAME}) listened\b[^.!?]{{2,65}}\.[ \t]*')
SURPRISED = re.compile(r'no way[!.]',re.I)
LEAVES = re.compile(r"(?:well[, ]+)?I[’\x27]m off[.!]",re.I)
SALUTES = re.compile(r'[ \t]*(?:He|She) gave (?:him|her|them) a salute\.[ \t]*')


def promised_duel(sequence,pos,scene,opening):
    responds,reference,agrees,explains,recognizes,relates = (sequence.row(pos+i,scene,1) for i in range(1,7))
    offer = sequence.row(pos+8,scene,1)
    if (not responds or not bare(reference) or not FULL_NAME.fullmatch(reference.words())
            or not bare(agrees) or not (ACKNOWLEDGMENT.fullmatch(agrees.words().lstrip('… .'))
                                      or RECOGNITION.fullmatch(agrees.words().lstrip('… .')))
            or not bare(explains) or not EXPLAINS_ACQUAINTANCE.match(explains.words())
            or not recognizes or not WISH_TO_FIGHT.fullmatch(recognizes.words())
            or not relates or not RECOGNIZES_INTENT.search(relates.words())
            or not bare(offer) or not OFFERS_RETRY.search(offer.words())
            or not ASKS_WHO.fullmatch(responds.words()) or not OFFERS_HAND.fullmatch(sequence.text(pos+9) or '')):
        return
    listener = person(sequence,scene,BLINKS.fullmatch(responds.before))
    speaker = person(sequence,scene,OPENS_MOUTH.fullmatch(sequence.text(pos-1) or ''))
    gesture = CONSIDERS_PARTNER.fullmatch(recognizes.before)
    if (not speaker or not listener or speaker==listener or not gesture
            or speaker!=person(sequence,scene,gesture) or listener!=person(sequence,scene,{'name':gesture['listener']})
            or listener!=person(sequence,scene,TAPS_HEART.fullmatch(relates.before))
            or speaker!=person(sequence,scene,HONESTY.search(sequence.text(pos+7) or ''))
            or listener!=person(sequence,scene,SHAKES_HAND.match(sequence.text(pos+10) or ''))):
        return
    if (opening.quotes[0]['speaker'] in (None,speaker)
            and (proof:=sequence.proof(pos-1,pos+10,scene,{speaker,listener}))):
        yield [*assignments(speaker,reference,explains,recognizes,relates,offer),*assignments(listener,agrees)],proof,()


def gratitude_proof(sequence,scene,thanks,speaker,child):
    report = PATS_CHILD.fullmatch(thanks.after)
    if (report and speaker==person(sequence,scene,report)
            and addressed_owners(report['child'],sequence.names(scene))=={child}):
        return _uninterrupted_proof((thanks.block,),sequence.manual)


def reports_breakthrough(sequence,pos,scene,row):
    elaborates = sequence.row(pos+2,scene,2)
    encouragement = sequence.row(pos+3,scene,1)
    thanks = sequence.row(pos+4,scene,1)
    talk = CATCHES_UP.match(sequence.text(pos-1) or '')
    if (not talk or not elaborates or not encouragement or not thanks
            or not POINTS_TO_SELF.match(row.after) or not BROKE_THROUGH.match(elaborates.words(0))
            or not EMBARRASSED_REPORT.fullmatch(gap(elaborates)) or not ENCOURAGES.fullmatch(encouragement.words())
            or not THANKS.search(thanks.words())):
        return
    speaker = person(sequence,scene,talk)
    listener = person(sequence,scene,{'name':talk['listener']})
    child = sequence.owner(encouragement)
    if (speaker and listener and child and len({speaker,listener,child})==3
            and speaker==sequence.owner(thanks) and listener==person(sequence,scene,CHECKS_CLAIM.match(sequence.text(pos+1) or ''))
            and all(q.get('basis')=='explicit_reporting_clause' for q in (thanks.quotes[0],encouragement.quotes[0]))):
        actors = {speaker,listener,child}
        if proof:=sequence.proof(pos-1,pos+4,scene,actors):
            yield assignments(speaker,row,elaborates),proof,()
        elif (opening:=sequence.proof(pos-1,pos+3,scene,actors)) and (ending:=gratitude_proof(sequence,scene,thanks,speaker,child)):
            yield assignments(speaker,row,elaborates),[*opening,*ending],()


def picks_up_challenge(sequence,pos,scene,row):
    thanks,reply = (sequence.row(pos+i,scene,1) for i in (-1,1))
    continues = sequence.row(pos+2,scene,2)
    if (not thanks or not reply or not continues or not THANKS.search(thanks.words())
            or not CHALLENGES.search(row.words()) or not ASKS_TO_WAIT.fullmatch(reply.words())
            or not CONCEDES.fullmatch(continues.words(0)) or not RETURNS_TO_TOPIC.match(continues.words())
            or not YAWNS.fullmatch(gap(continues))):
        return
    speaker,listener = sequence.owner(thanks),sequence.owner(reply)
    if (speaker and listener and speaker!=listener and listener==person(sequence,scene,POINTS_AT_PARTNER.match(gap(row)))
            and all(q.get('basis')=='explicit_reporting_clause' for q in (thanks.quotes[0],reply.quotes[0]))):
        actors = {speaker,listener}
        if proof:=sequence.proof(pos-1,pos+2,scene,actors):
            yield assignments(speaker,row,continues),proof,()
        elif (encouragement:=sequence.row(pos-2,scene,1)) and ENCOURAGES.fullmatch(encouragement.words()):
            child = sequence.owner(encouragement)
            if (child and child not in actors and encouragement.quotes[0].get('basis')=='explicit_reporting_clause'
                    and (earlier:=sequence.proof(pos-2,pos-2,scene,actors|{child}))
                    and (opening:=gratitude_proof(sequence,scene,thanks,speaker,child))
                    and (ending:=sequence.proof(pos,pos+2,scene,actors))):
                yield assignments(speaker,row,continues),[*earlier,*opening,*ending],()


def names_the_other_fighter(sequence,pos,scene,row):
    previously = sequence.row(pos-1,scene,1)
    confirm, reacts = (sequence.row(pos+i,scene,1) for i in (1,2))
    goodbye = sequence.row(pos+3,scene,2)
    child_reply = sequence.row(pos+4,scene,1)
    if (not bare(previously) or not IDENTIFIES.match(previously.words()) or not confirm or not reacts
            or not goodbye or not child_reply or not FULL_NAME.fullmatch(row.words())
            or not CONFIRMS.search(confirm.words()) or not SURPRISED.match(reacts.words())
            or not LEAVES.match(goodbye.words(0)) or not SALUTES.fullmatch(gap(goodbye))):
        return
    listener = person(sequence,scene,RECOGNIZES_NAME.fullmatch(row.before))
    speaker = person(sequence,scene,PERKS_UP.fullmatch(confirm.before))
    encounter = HEARS_ENCOUNTER.fullmatch(reacts.before)
    child = sequence.owner(child_reply)
    if (listener and speaker and child and len({listener,speaker,child})==3 and encounter
            and listener==person(sequence,scene,encounter)
            and speaker==person(sequence,scene,{'name':encounter['listener']})
            and child_reply.quotes[0].get('basis')=='explicit_reporting_clause'
            and (proof:=sequence.proof(pos-1,pos+4,scene,{listener,speaker,child}))):
        yield [*assignments(listener,row),*assignments(speaker,previously,confirm,reacts,goodbye)],proof,()


def witnessed_acquaintances(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if (row:=sequence.row(pos,scene,2)):
            if THIRD_PERSON_INTRODUCTION.search(row.words()):
                yield from promised_duel(sequence,pos,scene,row)
            elif RESUMES_ACCOUNT.match(row.words(0)):
                yield from picks_up_challenge(sequence,pos,scene,row)
        elif (row:=sequence.row(pos,scene,1)):
            if ANNOUNCES_PROGRESS.search(row.words()):
                yield from reports_breakthrough(sequence,pos,scene,row)
            elif FULL_NAME.fullmatch(row.words()) and RECOGNIZES_NAME.fullmatch(row.before):
                yield from names_the_other_fighter(sequence,pos,scene,row)
