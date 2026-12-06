"""Keep a recovered patient's dialogue and the other speakers' replies distinct."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


SUMMONS_HELP = re.compile(r'\btell (?:her|him)\b[^.!?]{2,75}\bneeds (?:her|him), now[.!]', re.I)
ARRIVES_AFTER_MESSAGE = re.compile(
    rf'(?:An|One) hour later, (?P<name>{REPORT_NAME}) arrived, (?:flushed|breathless) and (?:gasping|panting)\b')
RESPONDS_TO_MESSAGE = re.compile(r'I came as soon as I got the message,', re.I)
ASKS_WHERE = re.compile(r'where is (?:she|he|the patient)\?', re.I)
MESSAGE_REPORT = re.compile(r'[ \t]+(?:she|he) said\.[ \t]*')

NOTICES_WORRY = re.compile(r'\byou look worried sick\b', re.I)
NEARLY_DIED = re.compile(r'you (?:almost|nearly) died[.!]', re.I)
SHRUGS_OFF_INJURY = re.compile(r'it happens,', re.I)
DISMISSIVE_REPORT = re.compile(r'[ \t]+(?:she|he) said, waving dismissively\.[ \t]*')
SERIOUS = re.compile(r'this is serious[.!]', re.I)
BLINKS_AND_SCRATCHES = re.compile(r'(?:She|He) blinked, then scratched (?:her|his) head sheepishly\.[ \t]*')
FEELS_ALIVE = re.compile(r"\bI[’\x27]m alive, aren[’\x27]t I\?", re.I)

FACE_TWITCHES = re.compile(rf"(?P<name>{REPORT_NAME})['’]s face twitched\.[ \t]*")
INTRODUCES_SELF = re.compile(rf"[.… \t]*(?P<name>{REPORT_NAME})\.[ \t]+It[’\x27]s a pleasure[.!]")
SHAKES_EXTENDED_HAND = re.compile(
    rf'[ \t]+(?:She|He) extended (?:her|his) hand, and (?P<name>{REPORT_NAME}) shook it\.[ \t]*')
REPEATS_NAME = re.compile(rf'(?P<name>{REPORT_NAME})!')

REDDENING_REPORT = re.compile(rf'[ \t]+said (?P<name>{REPORT_NAME}), reddening\.[ \t]*')
STARTLED_QUESTION = re.compile(r'what[!?]{1,2}', re.I)
DENIES_UNDERSTANDING = re.compile(r"I[—–]I don[’\x27]t understand what you[’\x27]re saying[.!]", re.I)
CHANGES_SUBJECT = re.compile(r'anyway,', re.I)
ASKS_LISTENER = re.compile(rf'\.[ \t]+(?P<name>{REPORT_NAME})\?[ \t]*$')
FLINCHES = re.compile(rf'(?P<name>{REPORT_NAME}) flinched\.')
NEWS = re.compile(r"any news since I[’\x27]ve been gone\?", re.I)
COLLECTS_SELF = re.compile(
    rf'It took (?P<name>{REPORT_NAME}) a moment to collect (?:herself|himself)\.'
    r'[ \t]+(?:She|He) took a deep breath\.[ \t]+(?:Her|His) face was [^.!?]{4,65}\.[ \t]*')
HESITATES = re.compile(r'(?:uh|um|err),', re.I)
UNUSUAL_HESITATION = re.compile(
    r'[ \t]+(?:she|he) said, which was a word (?:she|he) usually never said\.[ \t]*')
HEARD_NEWS = re.compile(r'\bI[’\x27]ve been hearing\b', re.I)
AGREES_FROM_EXPERIENCE = re.compile(r"they[’\x27]re probably true[,.!]", re.I)
RETURNS_TO_NEWS = re.compile(r'yes, well\.[ \t]+in the past\b[^.!?]{10,160}\bcontacted us\b', re.I)


def answers_summons(sequence, pos, scene, row):
    visitor = person(sequence, scene, ARRIVES_AFTER_MESSAGE.match(sequence.text(pos - 1) or ''))
    call = sequence.row(pos - 2, scene, 2)
    caller = explicit_owner(call)
    if (visitor and caller and visitor != caller and SUMMONS_HELP.search(call.words())
            and ASKS_WHERE.fullmatch(row.words()) and not row.before.strip() and not row.after.strip()
            and MESSAGE_REPORT.fullmatch(gap(row))
            and (proof := sequence.proof(pos - 2, pos, scene, {visitor, caller}, nonparticipants={'arrived'}))):
        yield assignments(visitor, row), proof, set()


def patient_reassures(sequence, pos, scene, row):
    opener, warning, shrug, serious = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-5, 1), (-3, 1), (-2, 2), (-1, 1)))
    patient = explicit_owner(opener)
    if (patient and NOTICES_WORRY.search(opener.words()) and bare(warning) and NEARLY_DIED.fullmatch(warning.words())
            and shrug and SHRUGS_OFF_INJURY.fullmatch(shrug.words(0)) and DISMISSIVE_REPORT.fullmatch(gap(shrug))
            and bare(serious) and SERIOUS.fullmatch(serious.words()) and BLINKS_AND_SCRATCHES.fullmatch(row.before)
            and not row.after.strip() and (proof := sequence.proof(pos - 5, pos, scene, {patient}))):
        yield assignments(patient, row), proof, set()


def introduces_visitor(sequence, pos, scene, row):
    visitor = person(sequence, scene, FACE_TWITCHES.fullmatch(row.before))
    introduced = person(sequence, scene, INTRODUCES_SELF.fullmatch(row.words(0)))
    other = person(sequence, scene, SHAKES_EXTENDED_HAND.fullmatch(gap(row)))
    previous = sequence.row(pos - 1, scene, 2)
    if (visitor and visitor == introduced and other and other != visitor and explicit_owner(previous) == other
            and visitor == person(sequence, scene, REPEATS_NAME.match(row.words()))
            and (proof := sequence.proof(pos - 1, pos, scene, {visitor, other}))):
        yield [(row.quotes[0], visitor)], proof, set()


def stays_with_startled_speaker(sequence, pos, scene, row):
    speaker = explicit_owner(row)
    report = REDDENING_REPORT.fullmatch(gap(row))
    if (speaker and report and speaker == person(sequence, scene, report)
            and STARTLED_QUESTION.fullmatch(row.words(0)) and not row.after.strip()
            and (proof := sequence.proof(pos, pos, scene, {speaker}))):
        yield [(row.quotes[1], speaker)], proof, set()


def reports_news_with_interruption(sequence, pos, scene, question):
    earlier = sequence.row(pos - 2, scene, 2)
    news = sequence.row(pos + 1, scene, 2)
    comment = sequence.row(pos + 2, scene, 1)
    resumed = sequence.row(pos + 3, scene, 1)
    ask = explicit_owner(earlier)
    destination = person(sequence, scene, FLINCHES.fullmatch(sequence.text(pos - 1) or ''))
    interrupts = explicit_owner(comment)
    if (not ask or not destination or not interrupts or len({ask, destination, interrupts}) != 3
            or not CHANGES_SUBJECT.fullmatch(earlier.words(0))
            or person(sequence, scene, ASKS_LISTENER.search(earlier.words())) != destination
            or not bare(question) or not news or person(sequence, scene, COLLECTS_SELF.fullmatch(news.before)) != destination
            or not HESITATES.fullmatch(news.words(0)) or not UNUSUAL_HESITATION.fullmatch(gap(news))
            or not HEARD_NEWS.search(news.words()) or not AGREES_FROM_EXPERIENCE.fullmatch(comment.words())
            or not bare(resumed) or not RETURNS_TO_NEWS.search(resumed.words())):
        return
    if proof := sequence.proof(pos - 2, pos + 3, scene, {ask, destination, interrupts}):
        yield [*assignments(ask, question), *assignments(destination, news, resumed)], proof, set()


def witnessed_healer_reunion(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) not in (1, 2) or not (row := sequence.row(pos, scene, len(group))):
            continue
        if len(group) == 1:
            if FEELS_ALIVE.search(row.words()):
                yield from patient_reassures(sequence, pos, scene, row)
            elif NEWS.fullmatch(row.words()):
                yield from reports_news_with_interruption(sequence, pos, scene, row)
        elif RESPONDS_TO_MESSAGE.fullmatch(row.words(0)):
            yield from answers_summons(sequence, pos, scene, row)
        elif INTRODUCES_SELF.fullmatch(row.words(0)):
            yield from introduces_visitor(sequence, pos, scene, row)
        elif DENIES_UNDERSTANDING.fullmatch(row.words()):
            yield from stays_with_startled_speaker(sequence, pos, scene, row)


TAKES_INJURED_PERSON_BY_ARM = re.compile(
    rf'(?:(?:Then )?(?:he|she) felt [^.!?]{{3,55}}\btug on (?:his|her) arm[—–]'
    rf'it turned out to be (?P<name>{REPORT_NAME}))\.[ \t]*', re.I)
SPEAKS_WHILE_GUIDING = re.compile(r'[ \t]*(?:he|she) said, guiding (?:him|her) along\.[ \t]*')
ENCOURAGES_INJURED = re.compile(r"\b(?:stay with me|I[’\x27]ve got you)\b", re.I)
WOOZY_ACKNOWLEDGMENT = re.compile(rf'(?P<name>{REPORT_NAME}) nodded (?:blearily|dazedly|groggily)\.')
NAMED_COMPANION_HUGS = re.compile(
    rf'\bit was (?P<name>{REPORT_NAME}), wrapping (?:him|her) in a hug\.')
GUIDE_STOPS = re.compile(
    rf'(?:Then )?(?P<name>{REPORT_NAME}) (?:stopped|halted) (?:right )?in the middle of the (?:road|street|hall)\.')
NAMES_THE_PERSON_IN_THE_WAY = re.compile(
    rf'Standing there, blocking the way, was [^.!?]{{4,60}}\.[ \t]+'
    rf'(?P<name>{REPORT_NAME}) (?:grinned|smiled|blinked)(?: [a-z]+ly)?\.')
SLURS_GREETING = re.compile(
    r'[ \t]*(?:he|she) slurred\.[ \t]+(?:He|She) (?:stumbled|staggered) toward (?:him|her)\.[ \t]*')


def guide_escorts_injured_companion(sequence, pos, scene, escort):
    hesitation = sequence.row(pos + 4, scene, 1)
    greeting = sequence.row(pos + 5, scene, 1)
    guide = person(sequence, scene, TAKES_INJURED_PERSON_BY_ARM.fullmatch(escort.before))
    injured = person(sequence, scene, WOOZY_ACKNOWLEDGMENT.match(sequence.text(pos + 1) or ''))
    if (not guide or not injured or guide == injured or escort.after.strip()
            or not SPEAKS_WHILE_GUIDING.fullmatch(gap(escort))
            or guide != person(sequence, scene, GUIDE_STOPS.fullmatch(sequence.text(pos + 3) or ''))
            or not hesitation or hesitation.before.strip() or not HESITATES.fullmatch(hesitation.words())
            or not MESSAGE_REPORT.fullmatch(hesitation.after)
            or not greeting or injured != person(sequence, scene, NAMES_THE_PERSON_IN_THE_WAY.match(greeting.before))
            or not SLURS_GREETING.fullmatch(greeting.after)):
        return
    greeted = person(sequence, scene, {'name': greeting.words().rstrip(',.!')})
    if not greeted or greeted in (guide, injured):
        return
    companions = {guide, injured, greeted}
    start = pos
    if companion := person(sequence, scene, NAMED_COMPANION_HUGS.search(sequence.text(pos - 1) or '')):
        companions.add(companion)
        start -= 1
    if proof := sequence.proof(start, pos + 5, scene, companions):
        yield [*assignments(guide, escort, hesitation), *assignments(injured, greeting)], proof, ()


def witnessed_injured_escorts(sequence):
    for pos, group in sequence.turns.items():
        if len(group) != 2:
            continue
        scene = group[0]['scene']
        escort = sequence.row(pos, scene, 2)
        if escort and ENCOURAGES_INJURED.search(escort.words()):
            yield from guide_escorts_injured_companion(sequence, pos, scene, escort)
