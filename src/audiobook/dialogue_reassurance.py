"""Attribute reciprocal reassurance once both speakers address one another."""

import re

from .cast_conversation import _tag
from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners, compatible
from .dialogue_identity import SELF_NAME
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


NAMED_WORRY = re.compile(
    rf'(?P<name>{REPORT_NAME}) spent (?:most of )?(?:the|her|his) (?:day|morning|evening|afternoon) '
    r'(?:stressing|worrying|fretting) over it\.')
WORRIED_ACTION = re.compile(r'(?P<actor>He|She) bit (?:his|her) lip\.[ \t]*',re.I)
WISH = re.compile(r'I wish (?:I|we) had\b',re.I)
ASSURES = re.compile(r'[ \t]*(?P<actor>he|she) assured (?P<listener>him|her)\.[ \t]*')
FINE = re.compile(r"(?:it|you)(?:[’\x27]ll| will) be (?:just )?(?:fine|all right|okay)[,.!]",re.I)
UNPREPARED = re.compile(r"\bI should(?:[’\x27]ve| have) (?:tested|practiced|trained|prepared)\b",re.I)
GOOD_START = re.compile(r'(?:this|that) (?:will|should) be a good (?:place|time|way) to start[.!]',re.I)
ADDRESSES_DURING_QUESTION = re.compile(rf'\?[ \t]+(?P<name>{REPORT_NAME}),[ \t]+I\b')
WHAT_IF = re.compile(r'what if\b',re.I)
READS_REACTION = re.compile(
    r'[ \t]*(?P<actor>he|she) said, (?:since|because) [^.!?"“”]{8,145}\.[ \t]+'
    r'(?P<listener>He|She) (?:blinked|looked) up at (?:him|her)\b[^.!?"“”]{5,95}\.[ \t]*')
STATES_ROLES = re.compile(r'(?:I will|I[’\x27]ll)\b',re.I)
PARTNER_ROLE = re.compile(r'you (?:will|can)\b',re.I)
DOES_NOT_WANT_TO_FAIL = re.compile(r"I (?:just )?don[’\x27]t want to let you down[.!]",re.I)
REPEATS_ADDRESS = re.compile(r'[ \t]*(?P<actor>he|she) said again\.[ \t]+',re.I)
HOLDS_GAZE = re.compile(r'[ \t]*(?P<actor>he|she) told (?:him|her), looking (?:him|her) straight in the eyes\.[ \t]*')
IS_THE_PLAN = re.compile(r'I am the (?:plan|strategy)[,.!]',re.I)
PLEDGES_SUPPORT = re.compile(r'\byou have me\b',re.I)
SETTLES = re.compile(r'(?P<listener>He|She) (?:just )?stared at (?:him|her) wide[ -]?eyed\.')
CONCLUDES = re.compile(r'[ \t]*(?P<actor>he|she) (?:concluded|finished)\.[ \t]*',re.I)


def witness_reassurance(sequence,pos,scene,reassurance):
    worry,answer,practice,begin = (sequence.row(pos-i,scene,n) for i,n in ((5,1),(4,1),(3,2),(2,1)))
    concern = sequence.row(pos-1,scene,1)
    refuses_to_fail,repeat,pledge,last = (sequence.row(pos+i,scene,n) for i,n in ((1,2),(2,1),(4,2),(7,2)))
    if (not worry or not answer or not practice or not bare(begin) or not bare(concern)
            or not refuses_to_fail or not repeat or not pledge or not last
            or not WISH.match(worry.words()) or not FINE.fullmatch(answer.words())
            or not UNPREPARED.match(practice.words(0)) or not GOOD_START.fullmatch(begin.words())
            or not WHAT_IF.match(concern.words()) or not concern.words().endswith(('—','–'))
            or not STATES_ROLES.match(reassurance.words(1)) or not PARTNER_ROLE.match(reassurance.words(2))
            or not DOES_NOT_WANT_TO_FAIL.fullmatch(refuses_to_fail.words(0)) or not WHAT_IF.search(refuses_to_fail.words())
            or not IS_THE_PLAN.fullmatch(pledge.words(0)) or not PLEDGES_SUPPORT.search(pledge.words())
            or not PLEDGES_SUPPORT.fullmatch(last.words(0).rstrip(',.!'))):
        return
    first,second,_ = reassurance.parts
    tag = READS_REACTION.fullmatch(reassurance.text,first['end'],second['start'])
    assures = ASSURES.fullmatch(answer.after)
    start_worry = WORRIED_ACTION.fullmatch(worry.before)
    resumes_worry = WORRIED_ACTION.fullmatch(gap(refuses_to_fail).strip())
    returns_to_name = REPEATS_ADDRESS.match(repeat.after)
    gaze = HOLDS_GAZE.fullmatch(gap(pledge))
    aftermath = SETTLES.fullmatch(sequence.text(pos+6) or '')
    closes = CONCLUDES.fullmatch(gap(last))
    practicing = _tag(practice)
    if not all((tag,assures,start_worry,resumes_worry,returns_to_name,gaze,aftermath,closes,practicing)):
        return
    actor,listener = tag['actor'],tag['listener'].casefold()
    if (actor==listener or assures['listener']!={'he':'him','she':'her'}[listener]
            or any(m['actor'].casefold()!=actor for m in (assures,returns_to_name,gaze,closes))
            or any(m['actor'].casefold()!=listener for m in (start_worry,resumes_worry,practicing))
            or aftermath['listener'].casefold()!=listener):
        return
    concerned = person(sequence,scene,NAMED_WORRY.match(sequence.text(pos-7) or ''))
    speaker = person(sequence,scene,ADDRESSES_DURING_QUESTION.search(concern.words()))
    address = reassurance.words(0).rstrip(',.!')
    if (not concerned or not speaker or speaker==concerned
            or addressed_owners(address,sequence.names(scene))!={concerned}
            or repeat.words().rstrip(',.!')!=address
            or not compatible(sequence.roles[speaker],actor) or not compatible(sequence.roles[concerned],listener)
            or not (proof:=sequence.proof(pos-7,pos+7,scene,{speaker,concerned}))):
        return
    yield [*assignments(concerned,worry,practice,concern,refuses_to_fail),
           *assignments(speaker,answer,begin,reassurance,repeat,pledge,last)],proof,()


def witnessed_reassurances(sequence):
    for pos,quotes in sequence.turns.items():
        if len(quotes)!=3:
            continue
        scene = quotes[0]['scene']
        row = sequence.row(pos,scene,3)
        if row and STATES_ROLES.match(row.words(1)) and PARTNER_ROLE.match(row.words(2)):
            yield from witness_reassurance(sequence,pos,scene,row)


OFFERS_SAFETY = re.compile(
    r"\byou(?:['’]re| are) safe(?: now| here| with me)?[.!]", re.I)
GENTLE_REPORT = re.compile(
    r'[ \t]*(?P<speaker>he|she) said, (?:crouching|kneeling|bending down)'
    r'(?:, speaking (?:gently|softly|as gently as (?:he|she) could))?\.[ \t]*')
DISTRESSED_LISTENER = re.compile(
    r'(?P<listener>He|She) (?:(?:looked like (?:he|she) was about to |began to )'
    r'cry(?: again)?|began to shake|was still shaking)\.[ \t]*')
REACTION = re.compile(
    r'(?P<listener>He|She) (?:wiped (?:at )?(?:his|her) (?:face|eyes)|sniffed|looked up)\.[ \t]*')
ECHO_REPORT = re.compile(
    r'[ \t]*(?P<speaker>he|she) assured (?P<listener>him|her)\.[ \t]*')
NAME_QUESTION = re.compile(r"(?:what(?:['’]s| is) your name|may I know your name)\?", re.I)
NAME_REPLY = re.compile(r'[ \t]*(?P<listener>he|she) (?:said|answered|replied)\.[ \t]*')


def reassurance_before_introductions(sequence, pos, scene, offer):
    """Ground a two-person reassurance in the introductions that follow it."""
    doubt, echo, question, answer = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((1, 1), (2, 2), (4, 1), (5, 1))
    )
    if (not (distress := DISTRESSED_LISTENER.fullmatch(offer.before))
            or offer.after.strip() or not doubt or doubt.after.strip()
            or not (reaction := REACTION.fullmatch(doubt.before))
            or not echo or echo.before.strip() or echo.after.strip()
            or not bare(question) or not NAME_QUESTION.fullmatch(question.words())
            or not answer or answer.before.strip()
            or not (answer_report := NAME_REPLY.fullmatch(answer.after))):
        return
    repeated = doubt.words().removesuffix('?').casefold()
    if repeated not in {'really', 'truly'} or doubt.words()[-1:] != '?':
        return
    tag = GENTLE_REPORT.fullmatch(gap(offer))
    confirms = ECHO_REPORT.fullmatch(gap(echo))
    introduction = SELF_NAME.match(echo.words())
    listener_pronoun = answer_report['listener']
    if (not tag or not confirms or not introduction
            or echo.words(0).rstrip(',.!').casefold() != repeated
            or tag['speaker'] != confirms['speaker'] or tag['speaker'] == listener_pronoun
            or confirms['listener'] != {'he': 'him', 'she': 'her'}[listener_pronoun]
            or any(beat['listener'].casefold() != listener_pronoun for beat in (distress, reaction))
            or sequence.turns.get(pos + 3)):
        return
    protector = person(sequence, scene, introduction)
    listener = person(sequence, scene, {'name': answer.words().rstrip(',.!')})
    if (not protector or not listener or protector == listener
            or not compatible(sequence.roles[protector], tag['speaker'])
            or not compatible(sequence.roles[listener], listener_pronoun)):
        return
    if proof := sequence.proof(pos, pos + 5, scene, {protector, listener}):
        yield [*assignments(protector, offer), *assignments(listener, doubt)], proof, ()


def witnessed_reassurance_introductions(sequence):
    for pos, group in sequence.turns.items():
        if len(group) != 2:
            continue
        scene = group[0]['scene']
        row = sequence.row(pos, scene, 2)
        if row and OFFERS_SAFETY.search(row.words()):
            yield from reassurance_before_introductions(sequence, pos, scene, row)
