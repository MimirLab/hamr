"""Keep the named training partners’ questions and responses with their speakers."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


TRAINING_PAIR = re.compile(
    rf"An hour before they left, (?P<name>{REPORT_NAME}) and (?P<partner>{REPORT_NAME}) "
    r"had (?:a|one) final training session\.")
COMPLETED_BRIEFING = re.compile(rf"(?P<name>{REPORT_NAME}) had just briefed (?:him|her) on the plan\.")
PUNCHES_SHOULDER = re.compile(
    rf"\bThen (?P<name>{REPORT_NAME}) came out of nowhere and punched (?:him|her) on the shoulder\.")
CALLS_HELLO = re.compile(r'(?:yo[, ]+){1,3}yo[.!]', re.I)
RETURNS_HELLO = re.compile(r'(?:hello|hey|hi)[.!]', re.I)
ASKS_WHAT_HAPPENED = re.compile(r"\bwhat[’\x27]ve you been up to\?", re.I)
STUDYING = re.compile(r'studying laws[.!]', re.I)
ASKS_PROGRESS = re.compile(r'(?:did )?you make any progress\?', re.I)
NAMED_SHRUG = re.compile(rf'(?P<name>{REPORT_NAME}) shrugged\.[ \t]*')
MORE_THAN_EARLIER = re.compile(r'\bmore than I did at the start of the day\b', re.I)
STARTLED_AT_RESULT = re.compile(r'you have what now\?', re.I)
REPEATS_SELF = re.compile(rf'(?P<name>{REPORT_NAME}) repeated (?:himself|herself)\.')
VERIFIES_COUNT = re.compile(r'\bso you have [a-z0-9]+ laws\?', re.I)
FLEXES = re.compile(r'(?:She|He) did a flex, and (?:he|she) winced\.[ \t]*')
OBJECTS_TO_MIMICRY = re.compile(r"you said you wouldn[’\x27]t do that[.!]", re.I)
SHEEPISH_APOLOGY = re.compile(r'[.… ]*sorry,', re.I)
SHEEPISH_REPORT = re.compile(r'[ \t]+(?:she|he) said, grinning sheepishly\.[ \t]*')
INTRODUCES_MIRAGE = re.compile(r'\bthis one[’\x27]s a field mirage\b', re.I)
ASKS_DIFFERENCE = re.compile(r"what[’\x27]s the difference\?", re.I)
NAMED_BLINK = re.compile(rf'(?P<name>{REPORT_NAME}) blinked\.[ \t]*')
APPRECIATES = re.compile(r'(?:neat|impressive)[.!]', re.I)
EXPLAINS_LIMITS = re.compile(r'\byou can[’\x27]t break out of this\b', re.I)


def exchanges_training_news(sequence, pos, scene, greeting):
    start = TRAINING_PAIR.fullmatch(sequence.text(pos - 3) or '')
    scene_lead = sequence.text(pos - 1) or ''
    arrival = PUNCHES_SHOULDER.search(scene_lead)
    briefer = person(sequence, scene, COMPLETED_BRIEFING.match(scene_lead))
    if not start or not arrival:
        return
    first, second = person(sequence, scene, start), person(sequence, scene, {'name': start['partner']})
    initiator = person(sequence, scene, arrival)
    if not first or not second or first == second or initiator not in (first, second):
        return
    recipient = second if first == initiator else first
    hello, asks, study, question, describes, reacts, repeats = (
        sequence.row(pos + i, scene, count) for i, count in ((1,1),(2,1),(3,1),(4,1),(5,1),(6,1),(8,2)))
    if (not bare(greeting) or not bare(hello) or not RETURNS_HELLO.fullmatch(hello.words())
            or not bare(asks) or not ASKS_WHAT_HAPPENED.search(asks.words())
            or not bare(study) or not STUDYING.fullmatch(study.words())
            or not bare(question) or not ASKS_PROGRESS.fullmatch(question.words())
            or not describes or person(sequence, scene, NAMED_SHRUG.fullmatch(describes.before)) != recipient
            or not MORE_THAN_EARLIER.search(describes.words()) or not bare(reacts)
            or not STARTLED_AT_RESULT.fullmatch(reacts.words())
            or recipient != person(sequence, scene, REPEATS_SELF.fullmatch(sequence.text(pos + 7) or ''))
            or initiator != explicit_owner(repeats) or not VERIFIES_COUNT.search(repeats.words())):
        return
    # The earlier briefing is mentioned as completed before the training begins.
    others = {owner for _, _, owner in sequence.subjects(pos - 1, scene)} - {first, second}
    if briefer and others == {briefer} and (proof := sequence.proof(pos - 3, pos + 8, scene, {first, second, briefer})):
        yield [*assignments(initiator, greeting, reacts), *assignments(recipient, hello, study)], proof, set()


def objects_to_mimicry(sequence, pos, scene, row):
    previous = sequence.row(pos - 3, scene, 2)
    apology = sequence.row(pos + 1, scene, 2)
    initiator = explicit_owner(previous)
    partner = person(sequence, scene, REPEATS_SELF.fullmatch(sequence.text(pos - 4) or ''))
    if (initiator and partner and initiator != partner and FLEXES.fullmatch(row.before) and apology
            and SHEEPISH_APOLOGY.fullmatch(apology.words(0)) and SHEEPISH_REPORT.fullmatch(gap(apology))
            and (proof := sequence.proof(pos - 4, pos + 1, scene, {initiator, partner}))):
        yield assignments(partner, row), proof, set()


def reacts_to_new_mirage(sequence, pos, scene, row):
    introduction = sequence.row(pos - 3, scene, 2)
    question = sequence.row(pos - 2, scene, 1)
    constraints = sequence.row(pos + 1, scene, 2)
    demonstrator, observer = explicit_owner(introduction), explicit_owner(question)
    if (demonstrator and observer and demonstrator != observer and demonstrator == explicit_owner(constraints)
            and observer == person(sequence, scene, NAMED_BLINK.fullmatch(row.before))
            and INTRODUCES_MIRAGE.search(introduction.words()) and ASKS_DIFFERENCE.fullmatch(question.words())
            and EXPLAINS_LIMITS.search(constraints.words(0))
            and (proof := sequence.proof(pos - 3, pos + 1, scene, {demonstrator, observer}))):
        yield assignments(observer, row), proof, set()


def witnessed_training_before_battle(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) != 1 or not (row := sequence.row(pos, scene, 1)):
            continue
        if CALLS_HELLO.fullmatch(row.words()):
            yield from exchanges_training_news(sequence, pos, scene, row)
        elif OBJECTS_TO_MIMICRY.fullmatch(row.words()):
            yield from objects_to_mimicry(sequence, pos, scene, row)
        elif APPRECIATES.fullmatch(row.words()):
            yield from reacts_to_new_mirage(sequence, pos, scene, row)


RETURNS_TO_ARRAY = re.compile(
    r'(?:He|She) turned back to the (?:Array|course|test),? and studied it in silence\.[ \t]*')
ARRAY_HESITATION = re.compile(r'hm+\.', re.I)
REFLECTS_ON_REPUTATION = re.compile(rf'(?P<name>{REPORT_NAME}) had been told (?:he|she) could be\b')
ARRAY_REFLECTION_BEGINS = re.compile(r'Then[—–][ \t]*')
ARRAY_PRIVATE_ASSESSMENT = re.compile(r"\bI(?:[’\x27]ve| have) made (?:great )?strides\b", re.I)
ARRAY_MUSES = re.compile(r'[ \t]*(?:he|she) mused\.[ \t]*')
ARRAY_PREDICTS_FINISH = re.compile(r"^I(?:[’\x27]ve| have) mastered\b.+\bno further[.!]", re.I)
ARRAY_INTERRUPTS = re.compile(rf'[ \t]*squeaked (?P<name>{REPORT_NAME})\.')
ARRAY_DISAGREES = re.compile(r"\bI think you[’\x27]re wrong[.!]", re.I)
ARRAY_LOOKS_AT_PARTNER = re.compile(
    rf'(?P<name>{REPORT_NAME}) paused, blinked, looked (?:down|over|up) at (?P<other>{REPORT_NAME})\.'
    r'[ \t]+(?:He|She) gave a little smile\.[ \t]*')
ARRAY_WELCOMES_SURPRISE = re.compile(r"then I(?:[’\x27]ll| will) be pleasantly surprised[.!]", re.I)


def assesses_the_array(sequence, pos, scene, hesitation):
    assessment, objection, reply = (
        sequence.row(pos + offset, scene, count) for offset, count in ((1, 2), (2, 2), (3, 1)))
    earlier = REFLECTS_ON_REPUTATION.match(sequence.text(pos - 3) or '')
    if (not earlier or hesitation.after.strip() or not assessment or not objection or not reply
            or assessment.after.strip() or objection.after.strip()
            or not ARRAY_REFLECTION_BEGINS.fullmatch(assessment.before)
            or not ARRAY_PRIVATE_ASSESSMENT.search(assessment.words(0))
            or not ARRAY_MUSES.fullmatch(gap(assessment)) or not ARRAY_PREDICTS_FINISH.fullmatch(assessment.words())
            or not ARRAY_DISAGREES.fullmatch(objection.words())
            or not ARRAY_WELCOMES_SURPRISE.fullmatch(reply.words())
            or not (looks := ARRAY_LOOKS_AT_PARTNER.fullmatch(reply.before)) or reply.after.strip()):
        return
    assessor = person(sequence, scene, looks)
    observer = person(sequence, scene, ARRAY_INTERRUPTS.match(gap(objection)))
    if (not assessor or not observer or assessor == observer or assessor != person(sequence, scene, earlier)
            or observer != person(sequence, scene, {'name': looks['other']})
            or any(sequence.scenes.get(block.id) != scene for block in sequence.blocks[pos - 3:pos + 4])):
        return
    if proof := _uninterrupted_proof(sequence.blocks[pos - 3:pos + 4], sequence.manual,
                                     dialogue_parts=sequence.positions):
        yield assignments(assessor, hesitation, assessment, reply), proof, ()


def witnessed_array_assessments(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if ((row := sequence.row(pos, scene, 1)) and ARRAY_HESITATION.fullmatch(row.words())
                and RETURNS_TO_ARRAY.fullmatch(row.before)):
            yield from assesses_the_array(sequence, pos, scene, row)
