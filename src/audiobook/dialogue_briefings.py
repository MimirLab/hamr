"""Follow named speakers through briefings and the reactions they prompt."""

import re

from .cast_sequence import ACKNOWLEDGMENT, assignments, bare
from .dialogue_identity import PERSON_TOKEN
from .dialogue_reactions import gap
from .dialogue_lessons import explicit_owner
from .dialogue_role_exchanges import person


NAME = rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}'
NAMES_SPEAKER = re.compile(rf'[ \t]*(?:said|asked|replied) (?P<name>{NAME})(?=[,.])')
RESUMES = re.compile(r'actually[,.!]', re.I)
RESUMPTION_TAG = re.compile(r'[ \t]*she said after they pulled apart\.[ \t]*')
BRIEFING = re.compile(r'\bwe got a message from\b[^.!?]{2,90}\b(?:guild|group|team)\b', re.I)
NAMES_PARTNER = re.compile(rf'\b(?:back to being|back to her old self as) (?:[A-Z][a-z]+ )?(?P<name>{NAME}) again\.')
FURROWS = re.compile(r'She (?:frowned|furrowed her brow)\.[ \t]*')
BITES_LIP = re.compile(r'She (?:bit|chewed) her lip\.[ \t]*')
ESCALATES = re.compile(r'\b(?:starting|beginning) to (?:leak|break|fail)\b', re.I)
WARNING = re.compile(r'\b(?:might|may|could) (?:even )?spread\b', re.I)
NODS = re.compile(r'She nodded\.[ \t]*')
CONTINUES_AFTER_THOUGHT = re.compile(r'[ \t]*she felt\b[^.!?]{6,90}\bas she said it[—–][ \t]*')
FUTURE_RISK = re.compile(r'\bbut what happens when\b', re.I)
PROMISE = re.compile(r'[ \t]*he promised her\.[ \t]+He said it\b')
LOOKS_AROUND = re.compile(r'(?:Then )?he (?:finally )?looked around\.', re.I)
ASKS_LOCATION = re.compile(r'(?:where are we|what (?:room|place) is this)\?', re.I)
NEW_ROOM = re.compile(r"\bit[’\x27]s your new (?:room|suite)\b", re.I)
ROOM_REACTION = re.compile(r'(?:huh|oh|ah)[.!?]', re.I)
NOTES_FANS = re.compile(r'\byou have (?:a lot of|quite a few|some) new fans[.!]', re.I)
BLINKS = re.compile(r'[ \t]*he blinked\.[ \t]*', re.I)
ECHOES_FANS = re.compile(r'I[ .…]+have fans\?', re.I)
CONFIRMS_FANS = re.compile(r'of course you have fans[,.!]', re.I)
RECOGNIZES_VISITOR = re.compile(
    rf'[ \t]*said (?P<name>{NAME})\.[ \t]+There was (?P<companion>{NAME}) with her too\.')
GREETING = re.compile(r"you[’\x27]re alive[.!]", re.I)
PRAISES = re.compile(r'\bI thought your (?:fight|match|performance) was\b', re.I)
THANKS = re.compile(r'thanks[.!]', re.I)
ANTICIPATES_NEXT = re.compile(r"he[’\x27]s making the final push[.!]", re.I)
NODS_TO_COMPANION = re.compile(
    rf'[ \t]*(?P<name>{NAME}) told (?:the (?:boy|girl|child)|him|her), nodding\.[ \t]*')


def explicit_name(row):
    if row and (match := NAMES_SPEAKER.match(gap(row))):
        return match['name']


def briefing_roles(sequence, pos, scene, first, confirmed):
    agrees = sequence.row(first, scene, 2)
    names = sequence.names(scene)
    named = NAMES_PARTNER.search(sequence.text(pos - 1) or '')
    adviser = names.get(explicit_name(confirmed))
    listener = names.get(explicit_name(agrees))
    if (adviser and listener and adviser != listener and named and names.get(named['name']) == adviser
            and (proof := sequence.proof(first, pos + 14, scene, {adviser, listener}, narrated_transitions=True))):
        return adviser, listener, proof


def reviews_the_risk(sequence, pos, scene, briefing):
    if not RESUMPTION_TAG.fullmatch(gap(briefing)) or not BRIEFING.search(briefing.words()):
        return
    escalation, warning, future = (
        sequence.row(pos + offset, scene, count) for offset, count in ((1, 1), (2, 1), (4, 2)))
    promise = sequence.row(pos + 6, scene, 1)
    if (not all((escalation, warning, future, promise)) or not FURROWS.fullmatch(escalation.before)
            or not ESCALATES.search(escalation.words()) or not BITES_LIP.fullmatch(warning.before)
            or not WARNING.search(warning.words()) or not NODS.fullmatch(future.before)
            or not CONTINUES_AFTER_THOUGHT.fullmatch(gap(future)) or not FUTURE_RISK.search(future.words())
            or not PROMISE.match(promise.after)):
        return
    question, room, reacts, publicity, looks, confirmed = (
        sequence.row(pos + offset, scene, count) for offset, count in ((8, 1), (9, 2), (10, 1), (11, 2), (12, 2), (14, 2)))
    if not confirmed or not CONFIRMS_FANS.fullmatch(confirmed.words(0)):
        return
    if not (witness := briefing_roles(sequence, pos, scene, pos - 9, confirmed)):
        return
    adviser, listener, proof = witness
    yield assignments(adviser, briefing, escalation, warning, future), proof, ()
    if (not all((question, room, reacts, publicity, looks)) or not bare(question) or not bare(reacts)
            or not LOOKS_AROUND.match(sequence.text(pos + 7) or '') or not ASKS_LOCATION.fullmatch(question.words())
            or not NEW_ROOM.search(room.words()) or not ROOM_REACTION.fullmatch(reacts.words())
            or not NOTES_FANS.search(publicity.words()) or not BLINKS.fullmatch(gap(looks))
            or not ECHOES_FANS.fullmatch(looks.words())):
        return
    yield assignments(listener, question, reacts, looks), proof, ()


def takes_the_door(sequence, pos, scene):
    opened = sequence.row(pos - 1, scene, 1)
    recognized = RECOGNIZES_VISITOR.match(opened.after) if opened else None
    if not recognized:
        return
    reply, praise, thanks, plan, agreement, update, encouragement = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((1, 1), (2, 1), (3, 1), (4, 2), (5, 1), (6, 1), (8, 2)))
    if (not all((reply, praise, thanks, plan, agreement, update, encouragement)) or not bare(reply)
            or not ACKNOWLEDGMENT.fullmatch(reply.words()) or not PRAISES.search(praise.words()) or not bare(thanks)
            or not THANKS.fullmatch(thanks.words()) or not bare(update) or not ANTICIPATES_NEXT.match(update.words())):
        return
    names = sequence.names(scene)
    greeter, companion = (names.get(recognized[field]) for field in ('name', 'companion'))
    addressee_tag = NODS_TO_COMPANION.fullmatch(gap(encouragement))
    addressee = names.get(addressee_tag['name']) if addressee_tag else None
    if (not all((greeter, companion, addressee)) or len({greeter, companion, addressee}) != 3
            or any(row.quotes[0].get('basis') != 'explicit_reporting_clause'
                   or sequence.owner(row) != companion for row in (praise, agreement))
            or not re.search(r'\b'+re.escape(recognized['companion'])+r' and I are off to\b', plan.words())):
        return
    if proof := sequence.proof(pos - 1, pos + 8, scene, {greeter, companion, addressee}):
        yield [*assignments(addressee, reply, thanks), *assignments(greeter, update)], proof, ()


def witnessed_briefings(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 2)):
            if RESUMES.fullmatch(row.words(0)):
                yield from reviews_the_risk(sequence, pos, scene, row)
            elif GREETING.fullmatch(row.words(0)):
                yield from takes_the_door(sequence, pos, scene)


GESTURES_TO_GROUP = re.compile(r'(He|She) gestured (?:around|to|at) (?:them|the group)\.[ \t]*')
HESITATES = re.compile(r'[ \t]*(He|She) (?:chewed|bit) (?:his|her) lips?\.[ \t]*')
TURNS_TO_COLLEAGUES = re.compile(r'(He|She) turned to (?:his|her) (?:friends|colleagues|companions)\.[ \t]*')
ASKS_COLLEAGUES = re.compile(
    r"(?:do you|you (?:guys|all)) (?:have a clue|know(?: anything| more| what happened)?)\?", re.I)
ANSWERS_COLLEAGUES = re.compile(r'(?:I think so|I do|I know some of it|I might)[,.!]', re.I)
UNCERTAIN = re.compile(r"\b(?:not (?:as |so )?sure|don't know|do not know)\b", re.I)
BRIEFING_RESUMPTION = re.compile(r'(?:again|as I said|to return to the point)[,.!]', re.I)
SHAKES_HEAD = re.compile(r'(?:He|She) shook (?:his|her) head\.[ \t]*')
ECHOED_TERM = re.compile(r'[A-Za-z][\w’\x27-]*(?: [a-z][\w’\x27-]*){0,3}\?', re.I)
REACTS_TO_QUESTION = re.compile(rf'(?P<name>{NAME}) (?:blinked|stared|looked) at (?:him|her)\.[ \t]*')
QUESTIONER = re.compile(
    rf'(?P<name>{NAME}) [^.!?]{{6,95}}\.[ \t]+'
    r'(?:Finally|Then),?[ \t]+(?:he|she) asked,[ \t]*')
QUESTION_GESTURE = re.compile(r'[ \t]*(?:he|she) gestured to them,[ \t]*')
LAUGHS = re.compile(rf'(?P<name>{NAME}) (?:let out (?:a|an) [a-z]+ laugh|laughed)\.[ \t]*')
DISAGREES = re.compile(r'(?:(?:oh|ah),[ \t]+)?(?:god[ \t]+)?(?:no|of course not|not at all|absolutely not)[,.!]', re.I)


def hands_briefing_to_colleagues(sequence, pos, scene, question):
    setup, continued, assessment = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-3, 3), (-2, 1), (-1, 2)))
    speaker = explicit_owner(setup)
    turns = TURNS_TO_COLLEAGUES.fullmatch(question.before)
    if (not speaker or not bare(continued) or not assessment or not turns or question.after.strip()
            or not UNCERTAIN.search(assessment.words())
            or assessment.after.strip()):
        return
    gesture = GESTURES_TO_GROUP.fullmatch(assessment.before)
    hesitation = HESITATES.fullmatch(gap(assessment))
    if not gesture or not hesitation or turns[1] != gesture[1] or gesture[1] != hesitation[1]:
        return
    response = sequence.turns.get(pos + 1, ())
    if not response or response[0].get('basis') != 'explicit_reporting_clause':
        return
    first = response[0]['parts'][0]
    source = sequence.text(pos + 1) or ''
    colleague = sequence.speaker(response[0])
    if (not colleague or colleague == speaker or source[:first['start']].strip()
            or not ANSWERS_COLLEAGUES.fullmatch(source[first['start'] + 1:first['end'] - 1])):
        return
    if proof := sequence.proof(pos - 3, pos + 1, scene, {speaker, colleague}):
        yield [(assessment.quotes[1], speaker), *assignments(speaker, question)], proof, set()


def clarifies_the_briefing(sequence, pos, scene, echo):
    resumed, assessment, explanation, question, answer = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-2, 2), (-1, 1), (1, 1), (2, 2), (3, 1)))
    briefing_speaker = explicit_owner(resumed)
    if (not briefing_speaker or not BRIEFING_RESUMPTION.fullmatch(resumed.words(0)) or not assessment
            or not SHAKES_HEAD.fullmatch(assessment.before)
            or not re.search(r'\b' + re.escape(echo.words()[:-1]) + r'\b', assessment.words(), re.I)
            or not explanation or not question or not answer or not QUESTION_GESTURE.fullmatch(gap(question))
            or not DISAGREES.match(answer.words())):
        return
    respondent = person(sequence, scene, REACTS_TO_QUESTION.fullmatch(explanation.before))
    questioner = person(sequence, scene, QUESTIONER.fullmatch(question.before))
    if (not respondent or not questioner or len({briefing_speaker, respondent, questioner}) != 3
            or respondent != person(sequence, scene, LAUGHS.fullmatch(answer.before))):
        return
    if proof := sequence.proof(pos - 2, pos + 3, scene, {briefing_speaker, respondent, questioner}):
        yield [*assignments(briefing_speaker, assessment), *assignments(respondent, explanation, answer)], proof, set()


def witnessed_briefing_handoffs(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) != 1 or not (row := sequence.row(pos, scene, 1)):
            continue
        if ASKS_COLLEAGUES.fullmatch(row.words()):
            yield from hands_briefing_to_colleagues(sequence, pos, scene, row)
        elif bare(row) and ECHOED_TERM.fullmatch(row.words()):
            yield from clarifies_the_briefing(sequence, pos, scene, row)
