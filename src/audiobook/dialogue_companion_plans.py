"""Use witnessed listeners and reporting clauses to ground a conversation among companions."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


NAMED_SAID = re.compile(rf'[ \t]*(?:said|promised) (?P<name>{REPORT_NAME})[,.]')
PROUD_OF_THE_LISTENER = re.compile(rf'(?P<name>{REPORT_NAME}) said it with a kind of fierce pride\.')
SIPS_DURING_REPORT = re.compile(
    rf'(?P<name>{REPORT_NAME}) nodded, still sipping from the vial\.[ \t]+He finished\.[ \t]+She brought out another one\.')
KEEPS_TALKING = re.compile(
    rf'(?P<listener>{REPORT_NAME}) nodded again\.[ \t]+He liked that\.[ \t]+(?P<name>{REPORT_NAME}) kept rambling\b')
RELICS_FOUND = re.compile(r'\bmore relics discovered\b', re.I)
PRONOUN_CONTINUES = re.compile(r'[ \t]*she continued\.[ \t]*')
EXPLAINS_FIND = re.compile(r'they give us a clearer picture\b', re.I)
PROPOSES_TEAM = re.compile(r'I was thinking we could have\b[^.!?]{2,90}\bon our team\b', re.I)
CLEAR_DUNGEON = re.compile(r"we[’\x27]ll have to clear the [A-Z]-rank soon[,.!]", re.I)
PRONOUN_SAID = re.compile(r'[ \t]*she said\.[ \t]*')
LEAKS = re.compile(r"it[’\x27]s starting to leak badly[.!]", re.I)
NODS = re.compile(r'She nodded\.[ \t]*')
PAUSES = re.compile(r'She paused\.[ \t]*')
HOPES_FOR_TREASURE = re.compile(r'if we could clear it and get all its treasures\b', re.I)
TREASURE_AT_AUCTION = re.compile(r'the best treasures at the auction were\b', re.I)
PROMISES = re.compile(r'I will get them[,.!]', re.I)

SPEAKS_TO_HIM = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) told him\.[ \t]*')
REALLY = re.compile(r'really[,.!]', re.I)
HE_SAID = re.compile(r'[ \t]*he said\.[ \t]*')
BLINKS = re.compile(rf'(?P<name>{REPORT_NAME}) blinked\.[ \t]*')
ASKS_ABOUT_TEAMWORK = re.compile(r'because[.… \t]+teamwork\?', re.I)
EXPRESSES_CONCERN = re.compile(r"because if you go down, we[’\x27]d be in danger[,.!]", re.I)
DISBELIEF = re.compile(r'[.… \t]*what\?', re.I)
THIRD_PERSON_NODS = re.compile(rf'(?P<name>{REPORT_NAME}) nodded\.[ \t]*')
CONFIRMS = re.compile(r'yup[.!]', re.I)
REFUSES_TO_LOSE = re.compile(r'\byou would just refuse to lose\b', re.I)
NODS_SAGELY = re.compile(r'[ \t]*She nodded sagely\.[ \t]*')
DOES_NOT_UNDERSTAND = re.compile(r"I don[’\x27]t get it either, honestly[.!]", re.I)
DOES_NOT_MAKE_SENSE = re.compile(r"that doesn[’\x27]t make sense[.!]", re.I)
SIGHS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) sighed\.[ \t]*')
DESCRIBES_OWN_SKILL = re.compile(rf'(?P<name>{REPORT_NAME}) had almost perfected her own\b')
PRESENTS_ITEM = re.compile(rf'\bshe and (?P<name>{REPORT_NAME}) had delved into\b')
SHOWS_ITEM = re.compile(r'\bShe brought out some special\b')
WALK_ON_WATER = re.compile(r'they let you move as well on water as you do on land[.!]', re.I)
EXPLAINS_LIMITATION = re.compile(r'[ \t]*she explained\.[ \t]+She wrinkled her nose\.[ \t]*')
OCEAN_LIMIT = re.compile(r"it can[’\x27]t help with the deep ocean\b", re.I)
WAKES_AFTER = re.compile(rf'(?P<name>{REPORT_NAME}) woke up a few hours later\b')


def revises_the_plan(sequence, pos, scene, row):
    after = sequence.row(pos + 1, scene, 1)
    reaction = SIPS_DURING_REPORT.fullmatch(sequence.text(pos - 1) or '')
    describes = KEEPS_TALKING.match(sequence.text(pos + 2) or '')
    if (not after or not reaction or not describes or not PRONOUN_CONTINUES.fullmatch(gap(row))
            or not EXPLAINS_FIND.match(row.words()) or not PROPOSES_TEAM.match(after.words())):
        return
    speaker = person(sequence, scene, PROUD_OF_THE_LISTENER.match(sequence.text(pos - 4) or ''))
    listener = person(sequence, scene, reaction)
    if (speaker and listener and speaker != listener and speaker == person(sequence, scene, describes)
            and listener == sequence.names(scene).get(describes['listener'])
            and (opening := sequence.proof(pos - 4, pos - 2, scene, {speaker, listener}))
            and (vial := _uninterrupted_proof((sequence.blocks[pos - 1],), sequence.manual))
            and (proof := sequence.proof(pos, pos + 2, scene, {speaker, listener}))):
        yield assignments(speaker, row), opening + vial + proof, ()


def explains_the_deadline(sequence, pos, scene, row):
    considers, pauses, promises = (sequence.row(pos + offset, scene, 1) for offset in (1, 2, 3))
    reassures = sequence.row(pos - 3, scene, 1)
    if (not all((considers, pauses, promises, reassures)) or not PRONOUN_SAID.fullmatch(gap(row))
            or not LEAKS.match(row.words()) or not NODS.fullmatch(considers.before)
            or not HOPES_FOR_TREASURE.match(considers.words()) or not PAUSES.fullmatch(pauses.before)
            or not TREASURE_AT_AUCTION.match(pauses.words()) or not PROMISES.fullmatch(promises.words())):
        return
    speaker = person(sequence, scene, KEEPS_TALKING.match(sequence.text(pos - 6) or ''))
    listener = person(sequence, scene, NAMED_SAID.match(promises.after))
    if (speaker and listener and speaker != listener and listener == person(sequence, scene, NAMED_SAID.match(reassures.after))
            and (proof := sequence.proof(pos - 6, pos + 3, scene, {speaker, listener}))):
        yield assignments(speaker, row, considers, pauses), proof, ()


def considers_the_other_companions(sequence, pos, scene, row):
    earlier, really, concern, one, support, two, answer, doubts, admits, sigh = (
        sequence.row(pos + offset, scene, count) for offset, count in
        ((-3, 1), (-2, 1), (1, 2), (2, 1), (4, 1), (5, 1), (6, 1), (7, 1), (8, 1), (9, 1)))
    says = sequence.row(pos + 3, scene, 2)
    if (not all((earlier, really, concern, one, support, two, answer, doubts, admits, sigh, says))
            or not REALLY.fullmatch(really.words()) or not HE_SAID.fullmatch(really.after)
            or not EXPRESSES_CONCERN.match(concern.words(0)) or not bare(one) or not DISBELIEF.fullmatch(one.words())
            or not bare(two) or not DISBELIEF.fullmatch(two.words()) or not CONFIRMS.fullmatch(support.words())
            or not REFUSES_TO_LOSE.search(answer.words()) or not NODS_SAGELY.fullmatch(answer.after)
            or not DOES_NOT_MAKE_SENSE.fullmatch(doubts.words()) or not DOES_NOT_UNDERSTAND.fullmatch(admits.words())):
        return
    listener = person(sequence, scene, BLINKS.fullmatch(row.before))
    companion = person(sequence, scene, SPEAKS_TO_HIM.fullmatch(earlier.after))
    third = person(sequence, scene, THIRD_PERSON_NODS.fullmatch(support.before))
    if (listener and companion and third and len({listener, companion, third}) == 3
            and listener == person(sequence, scene, SIGHS.fullmatch(sigh.after))
            and companion == person(sequence, scene, NAMED_SAID.match(gap(says)))
            and (proof := sequence.proof(pos - 3, pos + 9, scene, {listener, companion, third}))):
        yield [*assignments(listener, really, row, one, two), *assignments(companion, answer, admits)], proof, ()


def describes_equipment(sequence, pos, scene, row):
    presented = sequence.text(pos - 1) or ''
    if not OCEAN_LIMIT.match(row.words()) or not EXPLAINS_LIMITATION.fullmatch(gap(row)) or not SHOWS_ITEM.search(presented):
        return
    speaker = person(sequence, scene, DESCRIBES_OWN_SKILL.match(sequence.text(pos - 2) or ''))
    partner = person(sequence, scene, PRESENTS_ITEM.search(presented))
    sleeper = person(sequence, scene, WAKES_AFTER.match(sequence.text(pos + 1) or ''))
    if not speaker or not partner or not sleeper or len({speaker, partner, sleeper}) != 3:
        return
    scope = sequence.blocks[pos - 2:pos + 2]
    if all(sequence.scenes[block.id] == scene for block in scope):
        if proof := _uninterrupted_proof(scope, sequence.manual):
            yield assignments(speaker, row), proof, ()


def witnessed_companion_conversations(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 1)):
            if ASKS_ABOUT_TEAMWORK.fullmatch(row.words()):
                yield from considers_the_other_companions(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)):
            if RELICS_FOUND.search(row.words(0)):
                yield from revises_the_plan(sequence, pos, scene, row)
            elif CLEAR_DUNGEON.fullmatch(row.words(0)):
                yield from explains_the_deadline(sequence, pos, scene, row)
            elif WALK_ON_WATER.fullmatch(row.words(0)):
                yield from describes_equipment(sequence, pos, scene, row)
