"""Keep the two characters’ voices distinct inside their narrated duel."""

import re

from .cast_sequence import assignments
from .dialogue_actions import REPORT_NAME
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


IDENTIFIES_DUELIST = re.compile(
    rf'It was (?P<name>{REPORT_NAME})\. (?:He|She) was glowing too[—–]'
    r'and (?:his|her) soul form\b')
NAMED_SHOCK = re.compile(rf'(?P<name>{REPORT_NAME}) seemed (?:rather |visibly )?in shock\.')
FACE_TWISTS = re.compile(r"Then the (?:guy|woman|man)[’\x27]s face twisted in fury\.[ \t]*")
FALTERING_REPORT = re.compile(r'[ \t]+(?:he|she) (?:choked|spluttered)\.[ \t]*')
SOUL_ADVANTAGE = re.compile(r'you have the edge in soul[.!]', re.I)
DISPUTES_WIN = re.compile(r"\bif you think you[’\x27]ve won\b", re.I)
HEARS_FALSETTO = re.compile(
    rf"(?P<name>{REPORT_NAME}) wasn[’\x27]t sure\b[^.!?\r\n]{{5,160}}\bit came out as a little squeaky sound\.")
REFERS_TO_SMALL_SIZE = re.compile(r'\bnot the size\b', re.I)
GAINS_CONFIDENCE = re.compile(
    r'[ \t]+(?:He|She) was trembling a little\.[^“”"\r\n]{5,270}'
    r'(?:He|She) was gaining confidence even as (?:he|she) spoke\.[ \t]*')
BROTHERS_STAY = re.compile(r'\bmy brothers stay with me in spirit\b', re.I)
OBSERVES_RESOLVE = re.compile(rf'(?P<name>{REPORT_NAME}) felt (?:him|her) swell up with fighting spirit\.[ \t]*')
NAMED_CHARGE = re.compile(rf'Then (?P<name>{REPORT_NAME}) charged, (?:squeaking|screaming) a battle cry\b')

SHOWS_PAIN = re.compile(rf"Then (?P<name>{REPORT_NAME})[’\x27]s face changed\.[ \t]*")
GRUNT = re.compile(r'[Hh](?:[Rr]+)?[Nn]+[Gg]+[!.]')
CHANGES_TACK = re.compile(rf'Because (?P<name>{REPORT_NAME}) gave up\b')
REALIZES_LIMIT = re.compile(rf'(?P<name>{REPORT_NAME}) found out\b[^.!?]{{5,100}}\bsoul\.')


def defiant_duelist(sequence, pos, scene, opening):
    frame = IDENTIFIES_DUELIST.match(sequence.text(pos - 3) or '')
    reaction = NAMED_SHOCK.search(sequence.text(pos - 2) or '')
    charge = NAMED_CHARGE.match(sequence.text(pos + 4) or '')
    threatens, outcry = (sequence.row(pos + offset, scene, count) for offset, count in ((2, 2), (3, 1)))
    if (not frame or not reaction or not charge or not threatens or not outcry
            or not FACE_TWISTS.fullmatch(opening.before) or not FALTERING_REPORT.fullmatch(gap(opening))
            or not DISPUTES_WIN.search(opening.words()) or not REFERS_TO_SMALL_SIZE.search(threatens.words(0))
            or not GAINS_CONFIDENCE.fullmatch(gap(threatens)) or not BROTHERS_STAY.search(threatens.words())):
        return
    named = person(sequence, scene, reaction)
    listener = person(sequence, scene, HEARS_FALSETTO.match(sequence.text(pos + 1) or ''))
    pictured = {owner for left, right, owner in sequence.subjects(pos - 3, scene)
                if left == frame.start('name') and right <= frame.end('name')}
    if (named and listener and named != listener and pictured == {named}
            and named == person(sequence, scene, charge)
            and listener == person(sequence, scene, OBSERVES_RESOLVE.fullmatch(outcry.before))
            and (proof := sequence.proof(pos - 3, pos + 4, scene, {named, listener}))):
        yield assignments(named, opening, threatens, outcry), proof, set()


def vocalizes_pain(sequence, pos, scene, row):
    reactor = person(sequence, scene, SHOWS_PAIN.fullmatch(row.before))
    rival = person(sequence, scene, CHANGES_TACK.match(sequence.text(pos + 1) or ''))
    recognizes = person(sequence, scene, REALIZES_LIMIT.fullmatch(sequence.text(pos + 2) or ''))
    if (reactor and rival and reactor != rival and recognizes == reactor and not row.after.strip()
            and (proof := sequence.proof(pos, pos + 2, scene, {reactor, rival}))):
        yield assignments(reactor, row), proof, set()


def witnessed_astral_duel(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 2 and (row := sequence.row(pos, scene, 2)) and SOUL_ADVANTAGE.search(row.words(0)):
            yield from defiant_duelist(sequence, pos, scene, row)
        elif len(group) == 1 and (row := sequence.row(pos, scene, 1)) and GRUNT.fullmatch(row.words()):
            yield from vocalizes_pain(sequence, pos, scene, row)
