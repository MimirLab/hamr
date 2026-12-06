"""Attribute a guest's reception and the conversation that follows."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import compatible
from .dialogue_exchange import SECOND_PERSON
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


ASKED_ADVISER = re.compile(
    rf"\b(?:She|He)[’\x27]d asked (?P<name>{REPORT_NAME}), who[’\x27]d become one of "
    r"(?:his|her) (?:trusted )?[a-z ]{4,35}, and the [a-z-]+ (?:man|woman) shrugged\.[ \t]*$")
ASKS_PARDON = re.compile(r"Pardon, (?:sir|miss|madam),",re.I)
RECOLLECTED_REPLY = re.compile(r"[ \t]*(?P<subject>he|she)[’\x27]d said[.,][ \t]*")
SWALLOWS = re.compile(rf"[ \t]*(?P<name>{REPORT_NAME}) swallowed\.[ \t]*")
INVITES_GUEST = re.compile(r"\bplease come with us\b",re.I)
OFFERS_TEA = re.compile(r"\bmake you (?:some |a cup of )?tea\b",re.I)
ACCEPTS_GUIDANCE = re.compile(r"(?:Sure|Okay|All right)\.[ \t]+Lead the way\.",re.I)
GUIDES_GUEST = re.compile(r"They (?:led|guided|took) (?:him|her)\b")
REFERS_TO_HELPER = re.compile(rf"(?P<name>{REPORT_NAME}) tells me you\b")
BRINGS_TRAY = re.compile(
    r"The door(?: flaps)? opened, and in came the (?:boy|girl|man|woman) in question, "
    r"(?:juggling|carrying) a tray of (?:hot )?tea\.[ \t]+(?:He|She) set (?:it|them) down\.[ \t]*")
SERVES_GUEST = re.compile(r"For you, (?:sir|miss|madam)[—–][ \t]*fresh off the stove!",re.I)
THANKS = re.compile(r"Thank you[,.!]",re.I)
LINGERS = re.compile(r"Then the (?:boy|girl|man|woman) just stood there awkwardly\.")
HESITANT_ADDRESS = re.compile(r"(?:sir|miss|madam),",re.I)
REPEATS_ADDRESS = re.compile(r"[ \t]*(?P<subject>he|she) said again,[ \t]*")
ADMITS_EMBARRASSMENT = re.compile(r"Actually, this is (?:kind of |a little )?embarrassing\b",re.I)
FLUSHES = re.compile(r"[ \t]*(?P<subject>He|She) flushed\.[ \t]*")
REQUESTS_PRACTICE = re.compile(r"\b(?:could|can) we have a spar\?",re.I)
PUTS_OFF_HELPER = re.compile(rf"Later, (?P<name>{REPORT_NAME})!",re.I)
GUEST_DEMURS = re.compile(r"Don[’\x27]t believe everything you hear\.",re.I)
GUEST_IS_UNCOMFORTABLE = re.compile(rf"(?P<name>{REPORT_NAME}) felt (?:a little )?uncomfortable\.[ \t]*")
CHECKS_STORY = re.compile(r"\bYou did\b[^!?]{8,110}, didn[’\x27]t you\?",re.I)
AGREES = re.compile(r"(?:Well\.[ \t]+)?Yes\.",re.I)
ADDS_AN_ACHIEVEMENT = re.compile(r"And now you[’\x27]ve (?:cleared|driven|put|taken)\b",re.I)
CONFIRMS_ACHIEVEMENT = re.compile(r"That[’\x27]s right\.",re.I)
OWES_THANKS = re.compile(r"\b(?:we|I) owe you (?:a lot|so much|our thanks)\b",re.I)
ASKS_DIRECTIONS = re.compile(r"\bI need directions to\b",re.I)


def reported_owner(row):
    if row and row.quotes[0].get('basis')=='explicit_reporting_clause':
        return row.quotes[0]['speaker']


def adviser_replies_in_recollection(sequence,pos,scene,row):
    adviser = person(sequence,scene,ASKED_ADVISER.search(row.before))
    tag = RECOLLECTED_REPLY.fullmatch(gap(row))
    if (adviser and tag and not row.after.strip() and SECOND_PERSON.search(row.words())
            and compatible(sequence.roles[adviser],tag['subject'])
            and (proof:=sequence.proof(pos,pos,scene,{adviser}))):
        yield [(row.quotes[1],adviser)],proof,()


def guides_a_guest(sequence,pos,scene,offer):
    if not bare(offer) or not OFFERS_TEA.search(offer.words()):
        return
    inviter = person(sequence,scene,SWALLOWS.fullmatch(gap(offer)))
    guest = reported_owner(sequence.row(pos-1,scene,2))
    consent = sequence.row(pos+1,scene,1)
    if (inviter and guest and inviter!=guest and bare(consent) and ACCEPTS_GUIDANCE.fullmatch(consent.words())
            and GUIDES_GUEST.match(sequence.text(pos+2) or '')
            and (proof:=sequence.proof(pos-1,pos+2,scene,{inviter,guest}))):
        yield [(offer.quotes[1],inviter),*assignments(guest,consent)],proof,()


def serves_tea_and_requests_practice(sequence,pos,scene,service):
    if not BRINGS_TRAY.fullmatch(service.before) or service.after.strip():
        return
    conversation,thanks,request,interrupt = (
        sequence.row(pos+i,scene,count) for i,count in ((-1,2),(1,1),(2,3),(3,2)))
    host,guest = reported_owner(conversation),reported_owner(thanks)
    if (not host or not guest or host==guest or reported_owner(interrupt)!=host
            or not THANKS.fullmatch(thanks.words()) or not request or request.after.strip()
            or not LINGERS.match(request.before) or not HESITANT_ADDRESS.fullmatch(request.words(0))
            or not ADMITS_EMBARRASSMENT.match(request.words(1)) or not REQUESTS_PRACTICE.search(request.words())):
        return
    helper = person(sequence,scene,REFERS_TO_HELPER.match(conversation.words()))
    second,last = request.parts[1:]
    report = REPEATS_ADDRESS.fullmatch(gap(request))
    flush = FLUSHES.fullmatch(request.text,second['end'],last['start'])
    if (helper and helper not in (host,guest) and helper==person(sequence,scene,PUTS_OFF_HELPER.fullmatch(interrupt.words(0)))
            and report and flush and report['subject']==flush['subject'].casefold()
            and compatible(sequence.roles[helper],report['subject'])
            and (proof:=sequence.proof(pos-1,pos+3,scene,{helper,host,guest}))):
        yield assignments(helper,service,request),proof,()


def verifies_a_guests_reputation(sequence,pos,scene,confirmation):
    early,query,answer,achievement,gratitude,request = (
        sequence.row(pos+i,scene,count) for i,count in ((-4,1),(-3,1),(-2,1),(-1,1),(1,3),(2,1)))
    guest,host = reported_owner(request),reported_owner(gratitude)
    if (not guest or not host or guest==host or not early or not bare(query) or not bare(answer)
            or not bare(achievement) or not bare(confirmation)
            or guest!=person(sequence,scene,GUEST_IS_UNCOMFORTABLE.fullmatch(early.before))
            or not GUEST_DEMURS.fullmatch(early.words()) or not CHECKS_STORY.search(query.words())
            or not AGREES.fullmatch(answer.words()) or not ADDS_AN_ACHIEVEMENT.match(achievement.words())
            or not OWES_THANKS.search(gratitude.words(0)) or not ASKS_DIRECTIONS.search(request.words())):
        return
    if proof:=sequence.proof(pos-4,pos+2,scene,{guest,host}):
        yield assignments(guest,confirmation),proof,()


def witnessed_hospitality(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if row:=sequence.row(pos,scene,1):
            if SERVES_GUEST.fullmatch(row.words()):
                yield from serves_tea_and_requests_practice(sequence,pos,scene,row)
            elif CONFIRMS_ACHIEVEMENT.fullmatch(row.words()):
                yield from verifies_a_guests_reputation(sequence,pos,scene,row)
        elif row:=sequence.row(pos,scene,2):
            if ASKS_PARDON.fullmatch(row.words(0)):
                yield from adviser_replies_in_recollection(sequence,pos,scene,row)
            elif INVITES_GUEST.search(row.words()):
                yield from guides_a_guest(sequence,pos,scene,row)
