"""Attribute questions and reactions during a witnessed two-person demonstration."""

import re

from .cast_displays import CLASS_FIELD, NUMERIC_STAT, SIGNATURE_FIELD
from .cast_sequence import ASKS_WHAT_HAPPENED, assignments, bare, tagged
from .dialogue_identity import PERSON_TOKEN, person_name
from .dialogue_reactions import gap
from .dialogue_self_report import ranked_invocation_owner
from .interface_readings import RANK_TITLE


NAME = rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}'
ACTING_UNDER_PRESSURE = re.compile(
    rf'(?:^|[.!?] )(?P<name>{NAME}) (?:was flailing|struggled|was struggling)\b[^.!?]{{0,65}}\.'
    r' +He (?:could hardly|could barely|couldn[’\x27]t) (?:see|distinguish|make out)\b')
PROTECTS_COMPANION = re.compile(
    rf'(?P<name>{NAME}) (?:walked|stepped|moved) in front of him\.[ \t]+She\b.{{20,450}}\bfor him\b')
NOTICES_THE_LOOK = re.compile(
    rf'He (?:took off|removed) his shirt, [^.!?]{{10,125}}\.[ \t]+He found (?P<name>{NAME}) '
    r'(?:looking|staring) at him\b[^.!?]{0,45}\.[ \t]*')
STARTLED = re.compile(r'She (?:blinked|flinched)(?: and (?:jerked|looked) up)?\.[ \t]*')
GESTURES_AT_HIM = re.compile(r'[ \t]*she (?:flapped|waved) (?:a|her) hand at him\.[ \t]*')
BLUSHES = re.compile(r'[ \t]*she (?:said|asked), blushing\.[ \t]*')
DECLINES = re.compile(r"[.… \t]*let[’\x27]s not[.!]", re.I)
WAVES_OVER = re.compile(rf'He stood and waved to (?P<name>{NAME})\.[ \t]+He had to share this\.[ \t]*')
INVITES_TO_TRY = re.compile(r'(?:try it|give it a try)[,.!]', re.I)
SURPRISED = re.compile(r'(?:oh, )?(?:really|wow)[.!?]', re.I)
EXPLAINS_RISK = re.compile(r"it (?:won[’\x27]t|will not) (?:hurt|damage) you\b", re.I)
IS_SKEPTICAL = re.compile(r'She came over and (?:frowned|looked) skeptically\b[^.!?]{0,70}\.[ \t]*')
FOLLOWS_INSTRUCTION = re.compile(r'So she did\.[ \t]+(?:The instant|As soon as) she sat down[—–][ \t]*')
REASSURES_HER = re.compile(r'[ \t]*he told her\.[ \t]*')
GRITS_TEETH = re.compile(r'[ \t]*she (?:said|replied) through gritted teeth\.[ \t]*')
STOPS_DEMONSTRATION = re.compile(r'[^.!?]{0,45}\bshe shot to her feet\.[ \t]*')
DECLINES_TO_CONTINUE = re.compile(r"(?:nope,[ \t]*)?I[’\x27]m done[.!]", re.I)
EXPLAINS_LIMIT = re.compile(r"I (?:can|could) feel when I[’\x27]m about to\b", re.I)
DESCRIBES_LIMIT = re.compile(r"\bit feels different\b", re.I)
RETURNS_TO_OTHER_METHOD = re.compile(r"anyway[—–,.][ \t]*I[’\x27]m happy sticking to\b", re.I)
WAKES_TO_LEVEL = re.compile(
    rf'(?P<name>{NAME}) was waking up\b[^.!?]{{0,65}}\.[ \t]+She (?:blinked|looked) at him\.[ \t]*')
LEVEL_SURPRISE = re.compile(r'(?:^|[.!?][ \t]+)level (?P<level>[\d,]+)[!?]+', re.I)
TOO_MUCH = re.compile(r'was it too much\?', re.I)
EXPLAINS = re.compile(r'[ \t]*he explained\.[ \t]*')
TOO_EASY = re.compile(r"what if it(?:[’\x27]s| is) too easy\b", re.I)
RETORT = re.compile(r"[.… \t]*I[’\x27]m going to punch you[.!]", re.I)


def companion_witness(sequence, scene, pos, companion, through):
    names = sequence.names(scene)
    for shield in range(pos - 1, max(-1, pos - 37), -1):
        action = PROTECTS_COMPANION.match(sequence.text(shield) or '')
        if not action or names.get(action['name']) != companion:
            continue
        for start in range(shield - 1, max(-1, shield - 10), -1):
            struggle = ACTING_UNDER_PRESSURE.search(sequence.text(start) or '')
            actor = names.get(struggle['name']) if struggle else None
            if actor and actor != companion and (proof := sequence.proof(
                    start, through, scene, {actor, companion}, nonparticipants={'another clump'})):
                return actor, proof
        return None


def answers_a_stare(sequence, pos, scene, question):
    lead = NOTICES_THE_LOOK.fullmatch(sequence.text(pos - 1) or '')
    if not lead or not bare(question):
        return
    apology, protest = (sequence.row(pos + offset, scene, 2) for offset in (1, 3))
    decline = sequence.row(pos + 4, scene, 1)
    if (not apology or not protest or not bare(decline) or not DECLINES.fullmatch(decline.words())
            or not STARTLED.fullmatch(apology.before) or not GESTURES_AT_HIM.fullmatch(gap(apology))
            or not BLUSHES.fullmatch(gap(protest))):
        return
    companion = sequence.names(scene).get(lead['name'])
    if companion and (witness := companion_witness(sequence, scene, pos, companion, pos + 4)):
        actor, proof = witness
        yield [*assignments(actor, question, decline), *assignments(companion, apology, protest)], proof, ()


def tries_the_demonstration(sequence, pos, scene, invitation):
    lead = WAVES_OVER.fullmatch(invitation.before)
    if not lead or not tagged(invitation):
        return
    question, instructions, reaction, hesitation, follows, stops, limit, closes = (
        sequence.row(pos + offset, scene, 1) for offset in (1, 2, 3, 4, 6, 8, 11, 15))
    shared = sequence.row(pos + 7, scene, 3)
    elaboration = sequence.row(pos + 13, scene, 2)
    if not all((question, instructions, reaction, hesitation, follows, stops, limit, closes, shared, elaboration)):
        return
    first, second, third = shared.parts
    if (not bare(question) or not SURPRISED.fullmatch(question.words()) or not bare(instructions)
            or not EXPLAINS_RISK.match(instructions.words()) or not bare(reaction)
            or not SURPRISED.fullmatch(reaction.words()) or not IS_SKEPTICAL.fullmatch(hesitation.before)
            or not FOLLOWS_INSTRUCTION.fullmatch(follows.before)
            or not REASSURES_HER.fullmatch(shared.text, first['end'], second['start'])
            or not GRITS_TEETH.fullmatch(shared.text, second['end'], third['start'])
            or not STOPS_DEMONSTRATION.fullmatch(stops.before) or not DECLINES_TO_CONTINUE.fullmatch(stops.words())
            or not bare(limit) or not EXPLAINS_LIMIT.match(limit.words()) or not tagged(elaboration)
            or tagged(elaboration)['actor'].casefold() != 'she' or not DESCRIBES_LIMIT.search(elaboration.words(0))
            or not bare(closes) or not RETURNS_TO_OTHER_METHOD.match(closes.words())):
        return
    companion = sequence.names(scene).get(lead['name'])
    if companion and (witness := companion_witness(sequence, scene, pos, companion, pos + 15)):
        actor, proof = witness
        yield [
            *assignments(actor, invitation, instructions), (shared.quotes[0], actor),
            *assignments(companion, question, reaction, hesitation, follows, stops, limit, elaboration, closes),
            *((quote, companion) for quote in shared.quotes[1:]),
        ], proof, ()


def identifies_the_profile(sequence, pos, scene, level, companion):
    names = sequence.names(scene)
    if not all(RANK_TITLE.fullmatch(sequence.text(i) or '') for i in range(pos - 4, pos - 1)):
        return
    for index in range(pos - 5, max(0, pos - 38), -1):
        if (sequence.text(index) or '').casefold() != 'essence level ' + level:
            continue
        name = sequence.text(index - 1) or ''
        if not name or person_name(name) != name:
            return
        class_row = index + 1
        if SIGNATURE_FIELD.fullmatch(sequence.text(class_row) or ''):
            class_row += 1
        if (not CLASS_FIELD.fullmatch(sequence.text(class_row) or '')
                or (sequence.text(class_row + 1) or '').casefold() != 'stats:'
                or not all(NUMERIC_STAT.fullmatch(sequence.text(i) or '') for i in range(class_row + 2, class_row + 5))
                or not any((sequence.text(i) or '').casefold() == 'skills:' for i in range(class_row + 5, pos - 4))):
            return
        actor = ranked_invocation_owner(name, name.split()[0], names)
        if actor and actor != companion and (proof := sequence.proof(index - 1, pos + 6, scene, {actor, companion})):
            return actor, proof
        return


def reacts_to_the_level(sequence, pos, scene, wake):
    lead = WAKES_TO_LEVEL.fullmatch(wake.before)
    level = LEVEL_SURPRISE.search(wake.words())
    if not lead or not level:
        return
    follow, why, concern, retort = (sequence.row(pos + offset, scene, 1) for offset in (1, 4, 5, 6))
    explanation = sequence.row(pos + 3, scene, 2)
    if (not all(bare(row) for row in (follow, why, concern, retort)) or not TOO_MUCH.fullmatch(follow.words())
            or why.words().casefold() != 'why?' or not explanation or not EXPLAINS.fullmatch(gap(explanation))
            or not TOO_EASY.match(concern.words()) or not RETORT.fullmatch(retort.words())):
        return
    companion = sequence.names(scene).get(lead['name'])
    if companion and (witness := identifies_the_profile(sequence, pos, scene, level['level'], companion)):
        actor, proof = witness
        yield [*assignments(actor, follow, concern), *assignments(companion, wake, why, retort)], proof, ()


def witnessed_demonstrations(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 1)):
            if ASKS_WHAT_HAPPENED.fullmatch(row.words()):
                yield from answers_a_stare(sequence, pos, scene, row)
            elif LEVEL_SURPRISE.search(row.words()):
                yield from reacts_to_the_level(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)) and INVITES_TO_TRY.fullmatch(row.words(0)):
            yield from tries_the_demonstration(sequence, pos, scene, row)
