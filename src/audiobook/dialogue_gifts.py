"""Identify a giver, recipient, and companion through a printed gift exchange."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners
from .dialogue_exchange import NEW_PARTICIPANT
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_role_exchanges import person
from .dialogue_visits import EXIT


PARTY_PROP = r"streamer|party horn|party blower|kazoo"
HELD_PROP = re.compile(
    rf"\b(?:a|an|one of those) (?:[a-z-]+ ){{0,4}}(?P<prop>{PARTY_PROP})\b"
    rf"[^.!?]{{0,25}}\bin (?P<name>{REPORT_NAME})[’\x27]s mouth\b",re.I)
PUT_DOWN_PROP = re.compile(
    rf"(?:Then )?(?:he|she) (?:bent over, )?put down the (?P<prop>{PARTY_PROP}),? "
    r"and picked up\b[^.!?]{3,105}\.[ \t]*",re.I)
MADE_FOR_YOU = re.compile(r"(?:look[.!][ \t]+)?I made (?:it|this|that) for you[.!]",re.I)
CELEBRATES = re.compile(r"you did it[.!]|congratulations[.!]",re.I)
GIFT_LETTERING = re.compile(r'\b(?:the lettering said|the inscription read|the tag read|the card said),?[ \t]+["“]',re.I)
SIGNATURE = re.compile(rf"[—–][ \t]*(?:your (?:friend|brother|sister) )?(?P<name>{REPORT_NAME})[.?!]?[”\"]")
RECIPIENT_REACTION = re.compile(
    rf"\b(?P<name>{REPORT_NAME}) knew (?P<giver>{REPORT_NAME}) meant (?:every word|all of it)\b")
IMAGINED_GIVER = re.compile(
    r"From someone else it might(?:[’\x27]ve| have) sounded [^.!?]{2,40}, but[ \t]*")
THANKS = re.compile(r"(?:thanks|thank you)[.!](?:[ \t]+I(?:[’\x27]ll| will)\b[^.!?]{3,60}[.!])?",re.I)
AFFIRMS = re.compile(r"(?:mhm+|mm+h?m+|yup|yes|yeah)[.!]",re.I)
PLAYFUL_COMPANION = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:wrinkled (?:his|her) nose|made a face|stuck out (?:his|her) tongue) "
    rf"at (?P<giver>{REPORT_NAME})\.[ \t]*")
JOKES_ABOUT_GIFT = re.compile(r"\b(?:making me look bad|all I brought was)\b",re.I)
ANXIOUS_GIVER = re.compile(
    rf"(?:And )?(?:suddenly )?(?P<name>{REPORT_NAME}) (?:was|looked|seemed) worried\.[ \t]*")
PLAYFUL_REBUKE = re.compile(r"p+s+h+[.!]+",re.I)
RUFFLES_HAIR = re.compile(r"[ \t]*(?:Grinning|Smiling), (?:he|she) ruffled (?:his|her) hair\.[ \t]*")
TEASING = re.compile(r"I(?:[’\x27]m| am) just (?:teasing(?: you)?|ragging on you|kidding)[.!]",re.I)
RELIEVED = re.compile(r"(?:oh|ah)[.!…]+",re.I)
PIVOT = re.compile(rf"(?:anyway[.!][ \t]+)?so, (?P<name>{REPORT_NAME})\.[ \t]+how (?:are|will) you\b",re.I)
THINKS_FIRST = re.compile(
    rf"(?P<name>{REPORT_NAME}) thought about (?:it|that)(?: for (?:a bit|a moment))?\.[ \t]+"
    r"Then (?:he|she) shrugged\.[ \t]*")
PLANS_OWN_DAY = re.compile(r"I(?:[’\x27]m gonna|[’\x27]ll| will| am going to)\b",re.I)
GUEST_PLAN = re.compile(r"[.!?][ \t]+we(?:[’\x27]re| are) going to\b",re.I)
ASSURES_HOST = re.compile(r"don[’\x27]t worry about (?:him|her)[,.!]",re.I)

GUESTS_LEAVE = re.compile(
    rf"(?P<companion>{REPORT_NAME}) gave a (?:[a-z]+ ){{0,3}}wave, (?P<name>{REPORT_NAME}) a salute\."
    r"[ \t]+They were (?:just )?about to (?:head off|leave|go) when (?:he|she) halted[—–]")
HOST_REACTION = re.compile(rf"(?P<name>{REPORT_NAME}) (?:cocked a brow|raised an eyebrow)\.")
OTHER_GUEST = re.compile(rf"Then again, (?P<name>{REPORT_NAME}) was a little too trusting\b")
REMEMBERS = re.compile(r"oh(?:,)? wait[!.][ \t]+I almost forgot[.!]",re.I)
OWES_HIGH_FIVE = re.compile(r"I owe you a high[ -]five[.!]",re.I)
HOLDS_HAND_UP = re.compile(r"[ \t]+(?P<actor>He|She) turned around and held up a hand, grinning\.[ \t]*")
HIGH_FIVES = re.compile(r"[ \t]+(?:He|She) high[ -]fived (?:him|her)\b")
JOKING_REQUEST = re.compile(
    rf"\blike (?P<name>{REPORT_NAME}) here and give me a [^.!?]{{2,45}}present[—–]",re.I)
FOLLOWS_WITH_GRIN = re.compile(r"[ \t]+(?P<actor>He|She) grinned\.[ \t]*")
DECLINES = re.compile(r"no[.!]",re.I)
PLEADS = re.compile(r"[aA]ww+[.…, ]+please\?")
DOOR_CLOSES = re.compile(r"(?:He|She) closed the door in (?:his|her) face\.")


def thanks_for_gift(sequence,pos,scene,row):
    greeting = sequence.row(pos-1,scene,1)
    card = sequence.text(pos+1) or ''
    thanks,confirmation,tease = (sequence.row(pos+i,scene,1) for i in (2,3,4))
    if (not greeting or not CELEBRATES.fullmatch(greeting.words())
            or not (prop:=HELD_PROP.search(greeting.before)) or not (placed:=PUT_DOWN_PROP.fullmatch(row.before))
            or prop['prop'].casefold()!=placed['prop'].casefold() or not GIFT_LETTERING.search(card)
            or not thanks or not THANKS.fullmatch(thanks.words()) or not bare(confirmation)
            or not AFFIRMS.fullmatch(confirmation.words()) or not tease or not JOKES_ABOUT_GIFT.search(tease.words())):
        return
    known = sequence.names(scene)
    signed = SIGNATURE.search(card)
    reaction = RECIPIENT_REACTION.search(thanks.before)
    playful = PLAYFUL_COMPANION.fullmatch(tease.before)
    giver = person(sequence,scene,prop)
    host = person(sequence,scene,reaction)
    friend = person(sequence,scene,playful)
    if (not giver or not host or not friend or len({giver,host,friend})!=3
            or not signed or person(sequence,scene,signed)!=giver
            or any(addressed_owners(beat['giver'],known)!={giver} for beat in (reaction,playful))):
        return
    people = {giver,host,friend}
    proof = sequence.proof(pos-1,pos+4,scene,people)
    if not proof and IMAGINED_GIVER.fullmatch(thanks.before,0,reaction.start()):
        remaining = thanks.before[reaction.start():]+thanks.after
        if (not NEW_PARTICIPANT.search(remaining) and not EXIT.search(remaining)
                and all(owner in people for _,_,owner in sequence.subjects(pos+2,scene))
                and (opening:=sequence.proof(pos-1,pos+1,scene,people))
                and (ending:=sequence.proof(pos+3,pos+4,scene,people))
                and (recipient:=_uninterrupted_proof((thanks.block,),sequence.manual))):
            proof = opening+recipient+ending
    if proof:
        yield [*assignments(giver,row,confirmation),*assignments(host,thanks)],proof,()


def reassures_giver(sequence,pos,scene,row):
    alarm = sequence.row(pos+1,scene,2)
    tease = sequence.row(pos+2,scene,2)
    reaction,question,answer,plans,assent = (sequence.row(pos+i,scene,1) for i in range(3,8))
    reassurance = sequence.row(pos+8,scene,2)
    if (not alarm or not tease or not PLAYFUL_REBUKE.fullmatch(tease.words(0)) or not TEASING.fullmatch(tease.words())
            or not bare(reaction) or not RELIEVED.fullmatch(reaction.words())
            or not bare(question) or not bare(plans) or not GUEST_PLAN.search(plans.words())
            or not answer or not PLANS_OWN_DAY.match(answer.words())
            or not assent or not AFFIRMS.fullmatch(assent.words().rstrip(',.!?')+'.')
            or not reassurance or not ASSURES_HOST.match(reassurance.words(0))):
        return
    first,second = tease.parts
    named = PLAYFUL_COMPANION.fullmatch(row.before)
    friend = person(sequence,scene,named)
    giver = person(sequence,scene,ANXIOUS_GIVER.fullmatch(alarm.before))
    host = person(sequence,scene,PIVOT.match(question.words()))
    if (not friend or not giver or not host or len({giver,host,friend})!=3
            or addressed_owners(named['giver'],sequence.names(scene))!={giver}
            or host!=person(sequence,scene,THINKS_FIRST.fullmatch(answer.before))
            or not RUFFLES_HAIR.fullmatch(tease.text,first['end'],second['start'])
            or assent.quotes[0].get('basis')!='explicit_reporting_clause' or sequence.owner(assent)!=giver
            or reassurance.quotes[0].get('basis')!='explicit_reporting_clause' or reassurance.quotes[0]['speaker']!=friend):
        return
    if proof:=sequence.proof(pos,pos+8,scene,{giver,host,friend}):
        yield [*assignments(friend,row,tease,question,plans),*assignments(giver,reaction),*assignments(host,answer)],proof,()


def farewell_gift(sequence,pos,scene,row):
    said = sequence.row(pos-4,scene,2)
    stage = GUESTS_LEAVE.fullmatch(sequence.text(pos-1) or '')
    thanks,request,refusal,plea = (sequence.row(pos+i,scene,n) for i,n in ((1,1),(2,2),(3,1),(4,1)))
    if (not said or said.quotes[0].get('basis')!='explicit_reporting_clause'
            or not ASSURES_HOST.match(said.words(0)) or not stage
            or not thanks or not THANKS.fullmatch(thanks.words().lstrip('… .')) or not HIGH_FIVES.match(thanks.after)
            or not request or not (requests:=JOKING_REQUEST.search(request.words(0)))
            or not bare(refusal) or not DECLINES.fullmatch(refusal.words())
            or not bare(plea) or not PLEADS.match(plea.words())
            or not DOOR_CLOSES.fullmatch(sequence.text(pos+5) or '')):
        return
    guest = person(sequence,scene,stage)
    host = person(sequence,scene,HOST_REACTION.match(sequence.text(pos-3) or ''))
    companion = person(sequence,scene,OTHER_GUEST.match(sequence.text(pos-2) or ''))
    first,second = row.parts
    a,b = request.parts
    gesture = HOLDS_HAND_UP.fullmatch(row.text,first['end'],second['start'])
    grin = FOLLOWS_WITH_GRIN.fullmatch(request.text,a['end'],b['start'])
    if (guest and host and companion and len({guest,host,companion})==3 and said.quotes[0]['speaker']==guest
            and addressed_owners(stage['companion'],sequence.names(scene))=={companion}
            and person(sequence,scene,requests)==companion
            and gesture and grin and gesture['actor']==grin['actor']
            and (proof:=sequence.proof(pos-4,pos+5,scene,{guest,host,companion}))):
        yield [*assignments(guest,row,request,plea),*assignments(host,thanks,refusal)],proof,()


def witnessed_gift_exchanges(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group)==1 and (row:=sequence.row(pos,scene,1)):
            if MADE_FOR_YOU.fullmatch(row.words()):
                yield from thanks_for_gift(sequence,pos,scene,row)
            elif JOKES_ABOUT_GIFT.search(row.words()):
                yield from reassures_giver(sequence,pos,scene,row)
        if len(group)==2 and (row:=sequence.row(pos,scene,2)):
            if REMEMBERS.fullmatch(row.words(0)) and OWES_HIGH_FIVE.fullmatch(row.words()):
                yield from farewell_gift(sequence,pos,scene,row)


ASKS_ABOUT_GIFT = re.compile(r"what(?:[’\x27]s| is) (?:this|that)\?", re.I)
NAMES_GIFT_MATERIAL = re.compile(r'it was (?:a|an) [^.!?]{3,38},', re.I)
MAKES_THE_GIFT = re.compile(
    r'I (?:melted|cut|shaped) it (?:down|out)\.[ \t]+And(?:\.{3}|…)?[ \t]+'
    r'made (?:this|it)\.[ \t]+For you\.', re.I)
WORKS_BY_HAND = re.compile(
    r'(?:He|She) (?:melted|cut|shaped) it (?:down|out) by hand, and (?:molded|shaped|formed) it by hand\b')
RECIPIENT_AND_GIVER_WAIT = re.compile(
    r'(?P<recipient>He|She) (?:just |still )?stared quietly\.[ \t]+'
    r'(?P<giver>He|She) felt (?:he|she) should say something\.[ \t]*')
EXPLAINS_RECIPIENT_NAME = re.compile(
    rf'You know,[ \t]+[\x27‘](?P<name>{REPORT_NAME})[.!]?[\x27’]\s+'
    r'It means [a-z -]{2,28}(?:…|\.{3})\s+right\?', re.I)
QUIET_RECIPIENT = re.compile(r'(?P<actor>He|She) was so quiet, still staring\.[ \t]*')
WHISPERS_NAME = re.compile(rf'(?P<name>{REPORT_NAME})(?:…|\.{{3}})')
HESITANT_WHISPER = re.compile(r'[ \t]+(?P<actor>he|she) whispered\.[ \t]*')
EXPLAINS_ENHANCEMENT = re.compile(
    r'I put (?:[a-z]+|\d+) (?:major |minor )?(?:laws|runes|enchantments) into (?:it|this),', re.I)
CONTINUES_THE_EXPLANATION = re.compile(r'[ \t]+(?P<actor>he|she) said\.[ \t]*')
EXPLAINS_DURABILITY = re.compile(r'\bso it should never (?:break|rust|wear out)\b', re.I)


def witnessed_handmade_gifts(sequence):
    from .dialogue_context import compatible
    from .dialogue_lessons import explicit_owner
    from .dialogue_reactions import gap

    for pos, group in sequence.turns.items():
        if len(group) != 1:
            continue
        scene = group[0]['scene']
        explanation = sequence.row(pos, scene, 1)
        if not explanation or explanation.after.strip():
            continue
        name = EXPLAINS_RECIPIENT_NAME.match(explanation.words())
        pause = RECIPIENT_AND_GIVER_WAIT.fullmatch(explanation.before)
        if not name or not pause or pause['giver'] == pause['recipient']:
            continue
        inquiry, offer, reply, detail = (
            sequence.row(pos + offset, scene, count)
            for offset, count in ((-3, 2), (-2, 2), (4, 1), (5, 2))
        )
        giver, recipient = explicit_owner(offer), explicit_owner(inquiry)
        if (not giver or not recipient or giver == recipient or not reply or not detail
                or not ASKS_ABOUT_GIFT.fullmatch(inquiry.words(0)) or not NAMES_GIFT_MATERIAL.fullmatch(offer.words(0))
                or not MAKES_THE_GIFT.fullmatch(offer.words(1))
                or not WORKS_BY_HAND.match(sequence.text(pos - 1) or '')
                or not EXPLAINS_ENHANCEMENT.fullmatch(detail.words(0))
                or not EXPLAINS_DURABILITY.search(detail.words(1))):
            continue
        names = sequence.names(scene)
        whispered = WHISPERS_NAME.fullmatch(reply.words())
        waits = QUIET_RECIPIENT.fullmatch(reply.before)
        reacts = HESITANT_WHISPER.fullmatch(reply.after)
        confirms = CONTINUES_THE_EXPLANATION.fullmatch(gap(detail))
        if not whispered or not waits or not reacts or not confirms:
            continue
        if (addressed_owners(name['name'], names) != {recipient}
                or addressed_owners(whispered['name'], names) != {giver}
                or waits['actor'] != pause['recipient'] or reacts['actor'] != pause['recipient'].casefold()
                or confirms['actor'] != pause['giver'].casefold()
                or not compatible(sequence.roles[giver], confirms['actor'])
                or not compatible(sequence.roles[recipient], reacts['actor'])):
            continue
        if proof := sequence.proof(pos - 3, pos + 5, scene, {giver, recipient}, narrated_transitions=True):
            yield [*assignments(giver, explanation), *assignments(recipient, reply), (detail.quotes[0], giver)], proof, set()
