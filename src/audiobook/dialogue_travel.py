"""Ground spoken speculation and reactions in witnessed travelling companions."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_bargaining import participant
from .dialogue_reactions import gap


NAMED_SAID = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})(?=[,.])')
NAMED_TOLD = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) told her\.[ \t]*')
WONDERS = re.compile(r'\bI wonder what it[’\x27]s all for\b', re.I)
REASONS = re.compile(r'\bthere (?:has|must) to be a reason\b', re.I)
SPEAKER_HUMS = re.compile(r'hm+[.!?]', re.I)
HANDLES_MANUAL = re.compile(r'[ \t]*she waved around the [A-Z]-grade manual[—–][ \t]*')
READS_THE_LABEL = re.compile(r'says [\w .-]{2,60}\.', re.I)
UNBOTHERED = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) was (?:pretty )?happy with how things were going\.')
DISINTEREST = re.compile(r'eh[.!?]', re.I)
QUESTIONS_INTEREST = re.compile(r"\byou don[’\x27]t care, do you\?", re.I)
SHRUGS = re.compile(r'He shrugged\.[ \t]*')
PRETTY_MUCH = re.compile(r'pretty much[,.!]', re.I)
PLAYFUL_PUNCH = re.compile(r'She grinned, punching him playfully\.[ \t]*')
TEASES = re.compile(r'you big [a-z -]{2,24}[.!]', re.I)
SEES_IMPACT = re.compile(
    rf'(?P<name>{REPORT_NAME}) cried out\.[ \t]+They crashed (?:straight )?into him\.')
HEALTH = re.compile(r'Warning:[ \t]+Health under \d+%!?')
ASKS_IF_OK = re.compile(r'are you (?:ok(?:ay)?|all right|alright)\?', re.I)
PRONOUN_SAID = re.compile(r'[ \t]*he said\.[ \t]*')
HIDES_BEHIND_HIM = re.compile(
    rf'A few came for (?P<name>{REPORT_NAME}), and she [a-z ]{{0,40}}hid behind him\b')
COMPARES_INJURY = re.compile(r'it stings me too\.[ \t]+a lot[.!]', re.I)
REASSURES = re.compile(r"\byeah, but there[’\x27]s more of you\b", re.I)
PATS_BACK = re.compile(r'[ \t]*She patted him (?:encouragingly )?on the back\.[ \t]*')
CLIMBS_UP = re.compile(rf'(?P<name>{REPORT_NAME}) got curious about\b[^.!?]{{8,105}}\bclimbed to the top\b')
CHASES_HER = re.compile(r'They chased her all the way down\b')
CALLS_TO_ATTACK = re.compile(r'(kill|hit|stop) it(?:, \1 it){1,4}[.!]', re.I)
CRIES_AT_HIM = re.compile(r'[ \t]*she cried at him\.[ \t]+He did\.')
ADVISES = re.compile(r'you should learn an offensive skill[,.!]', re.I)


def speculates_along_the_way(sequence, pos, scene, manual):
    opening = sequence.row(pos - 7, scene, 3)
    reason, hum, dismisses, shrugs, teases = (sequence.row(pos + i, scene, 1) for i in (-2, -1, 1, 3, 4))
    retort = sequence.row(pos + 2, scene, 2)
    if (not all((opening, reason, hum, dismisses, shrugs, teases, retort)) or not WONDERS.search(opening.words(1))
            or not HANDLES_MANUAL.fullmatch(gap(manual)) or not READS_THE_LABEL.match(manual.words())
            or not bare(reason) or not REASONS.search(reason.words()) or not bare(hum)
            or not SPEAKER_HUMS.fullmatch(hum.words()) or not DISINTEREST.fullmatch(dismisses.words())
            or not QUESTIONS_INTEREST.search(retort.words(0)) or not SHRUGS.fullmatch(shrugs.before)
            or not PRETTY_MUCH.fullmatch(shrugs.words()) or not PLAYFUL_PUNCH.fullmatch(teases.before)
            or not TEASES.fullmatch(teases.words())):
        return
    explorer = participant(sequence, scene, NAMED_SAID.match(gap(retort)))
    companion = participant(sequence, scene, UNBOTHERED.match(dismisses.after))
    if (explorer and companion and explorer != companion
            and explorer == participant(sequence, scene, NAMED_SAID.match(gap(opening)))
            and (proof := sequence.proof(pos - 7, pos + 4, scene, {explorer, companion}))):
        yield [*assignments(explorer, reason, manual, teases), (retort.quotes[1], explorer),
               *assignments(companion, hum, dismisses, shrugs)], proof, ()


def reports_injury(sequence, pos, scene, question):
    answer, hides, stings, comfort = (sequence.row(pos + i, scene, 1) for i in (1, 3, 5, 6))
    advice = sequence.row(pos + 11, scene, 2)
    if (not all((answer, hides, stings, comfort, advice)) or not HEALTH.fullmatch(sequence.text(pos - 2) or '')
            or not PRETTY_MUCH.fullmatch(answer.words()) or not PRONOUN_SAID.fullmatch(answer.after)
            or not bare(stings) or not COMPARES_INJURY.fullmatch(stings.words())
            or not REASSURES.match(comfort.words()) or not PATS_BACK.fullmatch(comfort.after)
            or not ADVISES.fullmatch(advice.words(0))):
        return
    explorer = participant(sequence, scene, SEES_IMPACT.search(sequence.text(pos - 3) or ''))
    companion = participant(sequence, scene, NAMED_TOLD.match(gap(advice)))
    if (explorer and companion and explorer != companion
            and explorer == participant(sequence, scene, HIDES_BEHIND_HIM.match(hides.before))
            and (proof := sequence.proof(pos - 3, pos + 6, scene, {explorer, companion}))
            and (followup := sequence.proof(pos + 11, pos + 11, scene, {explorer, companion}))):
        yield [*assignments(explorer, question, comfort), (answer.quotes[0], companion)], proof + followup, ()


def calls_for_help(sequence, pos, scene, plea):
    advice = sequence.row(pos + 1, scene, 2)
    if (not advice or not CRIES_AT_HIM.match(plea.after)
            or not CHASES_HER.match(sequence.text(pos - 1) or '') or not ADVISES.fullmatch(advice.words(0))):
        return
    explorer = participant(sequence, scene, CLIMBS_UP.search(sequence.text(pos - 2) or ''))
    companion = participant(sequence, scene, NAMED_TOLD.match(gap(advice)))
    if (explorer and companion and explorer != companion
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {explorer, companion}))):
        yield assignments(explorer, plea), proof, ()


def witnessed_travelling_companions(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 1)):
            if bare(row) and ASKS_IF_OK.fullmatch(row.words()):
                yield from reports_injury(sequence, pos, scene, row)
            elif CALLS_TO_ATTACK.fullmatch(row.words()):
                yield from calls_for_help(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)) and READS_THE_LABEL.match(row.words()):
            yield from speculates_along_the_way(sequence, pos, scene, row)
