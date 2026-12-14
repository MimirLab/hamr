"""Keep a recovered patient's dialogue and the other speakers' replies distinct."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_explanations import _uninterrupted_proof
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
    for pos, scene, escort in sequence.paragraphs(2):
        if ENCOURAGES_INJURED.search(escort.words()):
            yield from guide_escorts_injured_companion(sequence, pos, scene, escort)


RESCUE_APPEARS_OVER_PATIENT = re.compile(
    rf'\bThere was (?P<name>{REPORT_NAME}), panting heavily, looking down\.')
RESCUE_CRIES_OUT = re.compile(r'no{2,}!', re.I)
RESCUE_CRADLES_PATIENT = re.compile(
    rf'[ \t]*(?:He|She) cried\.[ \t]+(?:He|She) cradled (?P<name>{REPORT_NAME})[’\x27]s head\.[ \t]*')
RESCUE_STAY_WITH_ME = re.compile(rf'(?i:stay with me), (?P<name>{REPORT_NAME})[!.]')
RESCUE_DENIES_DYING = re.compile(r'not[.… \t]+dying[,.!]', re.I)
RESCUE_PATIENT_CROAKS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) croaked\.[ \t]*')
RESCUE_POINTS_AT_TARGET = re.compile(r'(?:He|She) pointed at the (?:tree|monster|creature|enemy)\.[ \t]*')
RESCUE_BREATHLESS_INSTRUCTION = re.compile(r'You\.[ \t]+(?:Kill|Stop|Finish)\.[ \t]+[^.!?]{3,22}\.', re.I)
POINTED_OBJECT = re.compile(r'(?:He|She) pointed at the ([a-z]+(?:-[a-z]+)*)\.[ \t]*')


def rescue_instruction(row, revision):
    if not row or row.after.strip() or not (command:=RESCUE_BREATHLESS_INSTRUCTION.match(row.words())):
        return False
    if revision<462:
        return bool(RESCUE_POINTS_AT_TARGET.fullmatch(row.before))
    # The patient points to the same object they name. An unfamiliar noun
    # is no reason to change readers. A contradictory direction is.
    if not (pointed:=POINTED_OBJECT.fullmatch(row.before)):
        return False
    target = command[0].split('.')[2].strip().casefold()
    return target=='the '+pointed[1] or (
        not target.startswith('the ') and bool(RESCUE_POINTS_AT_TARGET.fullmatch(row.before)))


RESCUE_NEEDS_REST = re.compile(r'First[.… \t]+rest[.…!]+', re.I)
RESCUE_LIES_BACK = re.compile(r'(?:He|She) groaned, (?:laying|lying) back\.[ \t]*')
RESCUE_WIPES_TEARS = re.compile(rf'(?P<name>{REPORT_NAME}) wiped away tears(?:, sniffling)?\.[ \t]*')
RESCUE_ACKNOWLEDGES = re.compile(r'(?:okay|all right)[.…!]+', re.I)
RESCUE_COUNTS_ON_HELP = re.compile(r'Counting[.… \t]+on you[.!]', re.I)
RESCUE_NODS_TO_PATIENT = re.compile(rf'(?P<name>{REPORT_NAME}) nodded very quickly\.')
RESCUE_SIGNALS_TO_LEAVE = re.compile(r'go[.!]', re.I)
RESCUE_ACTS = re.compile(rf'(?:And )?(?P<name>{REPORT_NAME}) jumped up\b')


def speaks_during_duel_rescue(sequence, pos, scene, denial):
    comforts, instructs, rests, asks, encouragement, confirms, signal = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((-3, 2), (3, 1), (4, 1), (5, 1), (6, 1), (7, 1), (8, 1)))
    appeared = sequence.text(pos - 4) or ''
    patient = person(sequence, scene, RESCUE_PATIENT_CROAKS.match(denial.after))
    companion = person(sequence, scene, RESCUE_APPEARS_OVER_PATIENT.search(appeared))
    if (not patient or not companion or patient == companion or denial.before.strip()
            or not comforts or comforts.before.strip() or comforts.after.strip()
            or not RESCUE_CRIES_OUT.fullmatch(comforts.words(0))
            or person(sequence, scene, RESCUE_CRADLES_PATIENT.match(gap(comforts))) != patient
            or person(sequence, scene, RESCUE_STAY_WITH_ME.match(comforts.words())) != patient
            or not rescue_instruction(instructs,sequence.revision)
            or not rests or not RESCUE_LIES_BACK.fullmatch(rests.before) or rests.after.strip()
            or not RESCUE_NEEDS_REST.fullmatch(rests.words())
            or not asks or not RESCUE_ACKNOWLEDGES.fullmatch(asks.words()) or asks.after.strip()
            or person(sequence, scene, RESCUE_WIPES_TEARS.fullmatch(asks.before)) != companion
            or not bare(encouragement) or not RESCUE_COUNTS_ON_HELP.fullmatch(encouragement.words())
            or not confirms or not RESCUE_ACKNOWLEDGES.fullmatch(confirms.words())
            or person(sequence, scene, RESCUE_NODS_TO_PATIENT.match(confirms.before)) != companion
            or not bare(signal) or not RESCUE_SIGNALS_TO_LEAVE.fullmatch(signal.words())
            or person(sequence, scene, RESCUE_ACTS.match(sequence.text(pos + 9) or '')) != companion):
        return
    appearance_block = sequence.blocks[pos - 4]
    if (sequence.scenes.get(appearance_block.id) == scene
            and not sequence.positions.get(appearance_block.id)
            and (appearance := _uninterrupted_proof((appearance_block,), sequence.manual))
            and (proof := sequence.proof(pos - 3, pos + 9, scene, {patient, companion}))):
        yield [*assignments(companion, comforts, asks), *assignments(patient, instructs, rests, signal)], appearance + proof, ()


def witnessed_duel_rescues(sequence):
    for pos, scene, denial in sequence.paragraphs(1):
        if RESCUE_DENIES_DYING.fullmatch(denial.words()):
            yield from speaks_during_duel_rescue(sequence, pos, scene, denial)


RECOVERY_COMPANION_APPEARS = re.compile(
    rf'\b[Tt]here was (?P<name>{REPORT_NAME}), looking (?:a little )?pale[—–]but also ready\.')
RECOVERY_OFFERS_COVER = re.compile(r"\bwe[’\x27]ve got your back\b", re.I)
RECOVERY_THUMBS_UP = re.compile(r'[ \t]*(?:she|he) said, giving (?:him|her) a thumbs-up(?:on)?\.[ \t]*')
RECOVERY_RECOMMENDS_HEALING = re.compile(r'you just focus on healing up[.!]', re.I)
RECOVERY_COMPANIONS_ATTACK = re.compile(r'And the two of them ganged up on\b')
RECOVERY_ALLY_CRY = re.compile(rf'[ \t]*cried (?P<name>{REPORT_NAME})\.')
RECOVERY_PATIENT_READY = re.compile(r"I(?:[’\x27]m| am) ready[,.!]", re.I)
RECOVERY_PATIENT_RASPS = re.compile(r'[ \t]*(?:he|she) rasped\.[ \t]*')
RECOVERY_HEALER_HOLDS = re.compile(
    rf'(?:^|(?<=[.!?]) And )(?P<name>{REPORT_NAME}) was pouring all (?:her|his) powers on (?:him|her), holding\b')
RECOVERY_PATIENT_NAMED = re.compile(rf'Soon (?P<name>{REPORT_NAME}) had all (?:he|she) needed\.')
RECOVERY_HEALER_DOUBTS = re.compile(r'are you sure\?', re.I)
RECOVERY_HEALER_HESITATES = re.compile(
    r'[ \t]*(?:she|he) bit (?:her|his) lip\.[ \t]+(?:She|He) didn[’\x27]t want to let (?:him|her) go\.')
RECOVERY_PATIENT_INSISTS = re.compile(r'let me finish (?:the job|it)[,.!]', re.I)
RECOVERY_PATIENT_TELLS = re.compile(r'[ \t]*(?:he|she) told (?:her|him)\.[ \t]*')
RECOVERY_PATIENT_RETURNS = re.compile(r'(?:She|He) did\.[ \t]+(?:He|She) limped toward the fight\.')


def covers_the_patient(sequence, pos, scene, row):
    ally = sequence.row(pos + 3, scene, 1)
    helper = person(sequence, scene, RECOVERY_COMPANION_APPEARS.search(sequence.text(pos - 1) or ''))
    other_fighter = ally and person(sequence, scene, RECOVERY_ALLY_CRY.match(ally.after))
    if (not helper or not other_fighter or helper == other_fighter or row.before.strip() or row.after.strip()
            or not RECOVERY_THUMBS_UP.fullmatch(gap(row)) or not RECOVERY_RECOMMENDS_HEALING.fullmatch(row.words())
            or not RECOVERY_COMPANIONS_ATTACK.match(sequence.text(pos + 1) or '')
            or any(sequence.scenes.get(block.id) != scene for block in sequence.blocks[pos - 1:pos + 4])):
        return
    if proof := _uninterrupted_proof(sequence.blocks[pos - 1:pos + 4], sequence.manual,
                                     dialogue_parts=sequence.positions):
        yield assignments(helper, row), proof, ()


def returns_to_the_fight(sequence, pos, scene, ready):
    doubt, insists = (sequence.row(pos + offset, scene, 1) for offset in (1, 2))
    healer = person(sequence, scene, RECOVERY_HEALER_HOLDS.search(sequence.text(pos - 3) or ''))
    patient = person(sequence, scene, RECOVERY_PATIENT_NAMED.fullmatch(sequence.text(pos - 2) or ''))
    if (not healer or not patient or healer == patient or ready.before.strip()
            or not RECOVERY_PATIENT_RASPS.fullmatch(ready.after)
            or not doubt or doubt.before.strip() or not RECOVERY_HEALER_DOUBTS.fullmatch(doubt.words())
            or not RECOVERY_HEALER_HESITATES.match(doubt.after)
            or not insists or insists.before.strip() or not RECOVERY_PATIENT_INSISTS.fullmatch(insists.words())
            or not RECOVERY_PATIENT_TELLS.fullmatch(insists.after)
            or not RECOVERY_PATIENT_RETURNS.fullmatch(sequence.text(pos + 3) or '')):
        return
    if proof := sequence.proof(pos - 3, pos + 3, scene, {healer, patient}):
        yield [*assignments(patient, ready, insists), *assignments(healer, doubt)], proof, ()


def witnessed_recovery_dialogue(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 2)) and RECOVERY_OFFERS_COVER.search(row.words(0)):
            yield from covers_the_patient(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 1)) and RECOVERY_PATIENT_READY.fullmatch(row.words()):
            yield from returns_to_the_fight(sequence, pos, scene, row)
