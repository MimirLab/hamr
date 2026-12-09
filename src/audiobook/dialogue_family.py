"""Attribute replies when the source names both sides of a family exchange."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import compatible
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_identity import normalize_name
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


THANKS_PARENT = re.compile(r"\bthank you,[ \t]+(?:mother|mom|father|dad)[.!]", re.I)
CORRECTS_PRACTICE = re.compile(r'\b(?:as opposed to|unlike) your (?:last|earlier|previous)\b', re.I)
SAGS = re.compile(rf'(?P<name>{REPORT_NAME}) (?:sagged|deflated)\.[ \t]*')
ACKNOWLEDGES = re.compile(r'(?:oh|yes|right|okay)[.!]', re.I)
PAUSES = re.compile(rf'(?P<name>{REPORT_NAME}) paused\.[ \t]*')
SIGHS = re.compile(r'[ \t]*(?:she|he) sighed\.[ \t]*')
CONFIRMS_IMPROVEMENT = re.compile(r'\b(?:improv\w*|progress)\b', re.I)
ANSWERS_PARENT = re.compile(r'yes,[ \t]+(?:mother|mom|father|dad)[.!]', re.I)
CONFIRMS_RELATION = re.compile(r'[ \t]*(?:Her|His) (?:daughter|son|child)\b')
TAKES_A_BREATH = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:pinched the bridge of (?:her|his) nose|closed (?:her|his) eyes) and sighed\.')
DECIDES_TO_CONTINUE = re.compile(
    rf'(?i:.*\b(?:her|his) (?:daughter|son|child)\b).*?\.[ \t]+(?P<name>{REPORT_NAME}) would (?:take|accept) it\.[ \t]*')
ASKS_TO_REPEAT = re.compile(r'(?:again|once more)!', re.I)
GRITS_TEETH = re.compile(
    r'[ \t]*(?P<subject>He|She) (?:clenched|gritted) (?:his|her) teeth\.[ \t]*')
BREAKS_OFF = re.compile(r'[ \t]*(?P<subject>he|she) flushed(?: [a-z]+){0,2} and broke off\.[ \t]*')
RECONSIDERS = re.compile(r"(?:…|\.{2,})[ \t]*never[ \t]*mind(?:[.!…]+)?", re.I)
DOES_NOT_UNDERSTAND = re.compile(
    rf"(?P<name>{REPORT_NAME}) didn[’\x27]t (?:get|understand|see) [^.!?]{{2,45}}\.[ \t]*")
FATHER_TURNS = re.compile(
    rf'His father,[ \t]+(?P<name>{REPORT_NAME}), (?:looked (?:over|back)|turned to him)\.')
ADDRESSES_SON = re.compile(r'(?:well|listen),[ \t]+son[,.!]', re.I)
AGREES_WITH_PARENT = re.compile(r'(?:yeah|yes)\.[ \t]+(?:like|for example)\b', re.I)
COMPARES_ATTEMPTS = re.compile(r'\b(?:tries|attempts|one try|one attempt)\b', re.I)
SHAKES_HEAD = re.compile(r'He shook his head\.')
REALIZES = re.compile(r'(?:…|\.{2,})[ \t]*(?:oh|right)\.', re.I)
REPORTS_DURATION = re.compile(r'\b(?:hours?|minutes?)\b', re.I)


def the_same_first_name(full, short):
    name = normalize_name(full).split()
    return bool(name and normalize_name(short) == name[0])


def praised_practice(sequence, pos, scene, thanks, *, include_confirmed_leads):
    opening, correction, reaction, encouragement, closing = (
        sequence.row(pos + shift, scene, count)
        for shift, count in ((-1, 1), (1, 1), (2, 1), (3, 2), (4, 1)))
    if not (opening and bare(correction) and reaction and encouragement and closing):
        return
    earlier_parent, child = (sequence.owner(row) for row in (opening, thanks))
    speaker = PAUSES.fullmatch(encouragement.before)
    parent = person(sequence, scene, speaker)
    if (not earlier_parent or not parent or not child or child in (earlier_parent, parent)
            or opening.quotes[0].get('basis') != 'explicit_reporting_clause'
            or thanks.quotes[0].get('basis') != 'explicit_reporting_clause'
            or not CORRECTS_PRACTICE.search(correction.words())
            or person(sequence, scene, SAGS.fullmatch(reaction.before)) != child
            or reaction.after.strip() or not ACKNOWLEDGES.fullmatch(reaction.words())
            or (earlier_parent != parent
                and not the_same_first_name(sequence.roles[earlier_parent]['label'], speaker['name']))
            or not SIGHS.fullmatch(gap(encouragement))
            or not CONFIRMS_IMPROVEMENT.search(encouragement.words())
            or closing.before.strip() or not ANSWERS_PARENT.fullmatch(closing.words())
            or not CONFIRMS_RELATION.match(closing.after)):
        return
    if proof := sequence.proof(pos - 1, pos + 4, scene, {earlier_parent, parent, child}):
        parent_rows = (correction, encouragement) if include_confirmed_leads else (correction,)
        yield [*assignments(parent, *parent_rows), *assignments(child, reaction, closing)], proof, ()


def order_to_repeat(sequence, pos, scene, command):
    parent = person(sequence, scene, TAKES_A_BREATH.fullmatch(sequence.text(pos - 1) or ''))
    if (parent and not command.after.strip()
            and person(sequence, scene, DECIDES_TO_CONTINUE.fullmatch(command.before)) == parent
            and (proof := sequence.proof(pos - 1, pos, scene, {parent}))):
        yield assignments(parent, command), proof, ()


def interrupted_reconsideration(sequence, pos, scene, row):
    first, second, third, last = row.quotes
    speaker = sequence.speaker(first)
    if (not speaker or row.before.strip() or row.after.strip()
            or any(q.get('basis') != 'explicit_reporting_clause' or sequence.speaker(q) != speaker
                   for q in (first, second))
            or not third.get('mixed_delimiters') or not last.get('mixed_delimiters')
            or not row.words(2).endswith(('—', '–')) or not RECONSIDERS.fullmatch(row.words(3))):
        return
    action = GRITS_TEETH.fullmatch(row.text, row.parts[1]['end'], row.parts[2]['start'])
    breaks = BREAKS_OFF.fullmatch(row.text, row.parts[2]['end'], row.parts[3]['start'])
    if (action and breaks and action['subject'].casefold() == breaks['subject']
            and compatible(sequence.roles[speaker], breaks['subject'])
            and (proof := sequence.proof(pos, pos, scene, {speaker}))):
        yield [(third, speaker), (last, speaker)], proof, ()


def replies_to_father(sequence, pos, scene, lead, *, include_confirmed_leads):
    asks, agrees, report, continues, concludes = (
        sequence.row(pos + shift, scene, 1) for shift in (-1, 1, 2, 4, 5))
    if (not asks or not bare(agrees) or not bare(report) or not bare(continues) or not bare(concludes)
            or not asks.words().endswith('?') or asks.after.strip()
            or not AGREES_WITH_PARENT.match(agrees.words()) or not REALIZES.fullmatch(concludes.words())
            or not all(COMPARES_ATTEMPTS.search(row.words()) and REPORTS_DURATION.search(row.words())
                       for row in (report, continues))
            or not SHAKES_HEAD.fullmatch(sequence.text(pos + 3) or '')):
        return
    parent = person(sequence, scene, FATHER_TURNS.match(lead.before))
    named_child = DOES_NOT_UNDERSTAND.fullmatch(asks.before)
    child = person(sequence, scene, named_child)
    earlier = []
    if parent and named_child and not child:
        child, earlier = earlier_child(sequence, pos, scene, parent, named_child['name'])
    if (parent and child and parent != child and sequence.owner(lead) == parent
            and sequence.owner(report) == sequence.owner(continues) == parent
            and (proof := sequence.proof(pos - 1, pos + 5, scene, {parent, child}))):
        child_rows = (asks, agrees, concludes) if include_confirmed_leads else (agrees, concludes)
        yield assignments(child, *child_rows), earlier + proof, ()


def earlier_child(sequence, pos, scene, parent, name):
    matches = {speaker for label, speaker in sequence.names(scene).items()
               if the_same_first_name(label, name)}
    if len(matches) != 1:
        return None, []
    child, = matches
    for index in range(pos - 2, max(-1, pos - 8), -1):
        if sequence.scenes.get(sequence.blocks[index].id) != scene:
            break
        row = sequence.row(index, scene, 1)
        if (row and sequence.owner(row) == child
                and row.quotes[0].get('basis') == 'explicit_reporting_clause'
                and (proof := sequence.proof(index, index, scene, {parent, child}))):
            return child, proof
    return None, []


def witnessed_family_dialogue(sequence, *, include_confirmed_leads=False):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if row := sequence.row(pos, scene, 2):
            if THANKS_PARENT.search(row.words()):
                yield from praised_practice(sequence, pos, scene, row, include_confirmed_leads=include_confirmed_leads)
            elif ADDRESSES_SON.fullmatch(row.words(0)):
                yield from replies_to_father(sequence, pos, scene, row, include_confirmed_leads=include_confirmed_leads)
        elif row := sequence.row(pos, scene, 4):
            yield from interrupted_reconsideration(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 1)) and ASKS_TO_REPEAT.fullmatch(row.words()):
            yield from order_to_repeat(sequence, pos, scene, row)


PARENT_REACTS_TO_CHILD = re.compile(
    r'(?P<parent>[A-Z][\w’\x27-]+) (?P<family>[A-Z][\w’\x27-]+) '
    r'(?:frowned (?:baffled )?at|looked (?:in surprise )?at) (?:her|his) (?P<child>daughter|son)\.[ \t]*')
HEARD_CHILD_CRY = re.compile(
    r'(?:A (?:similar |sudden )?sound|A cry|A scream)[^.!?]{0,85}\b(?:rang|echoed) out\b[^.!?]{0,95}\.[ \t]*')
CHILD_CRIES_OUT = re.compile(r'no{2,}[!.]', re.I)
PARENT_QUESTIONS_OUTCRY = re.compile(r'(?:what(?: is|[’\x27]s) wrong with you|what(?: is|[’\x27]s) the matter)\?', re.I)
NAMES_CHILD_WITH_PARENT = re.compile(
    r'\b(?P<parent>[A-Z][\w’\x27-]+) (?:bidding|waving) (?:her|his) (?P<child>daughter|son) '
    r'(?:goodbye|farewell)[—–:][ \t]*(?P<name>[A-Z][\w’\x27-]+) (?P<family>[A-Z][\w’\x27-]+)'
    r"(?:[’\x27]s|(?= was\b))")


def witnessed_parent_and_child_reactions(sequence):
    """Use a printed relationship and full shared surname to identify two scene voices."""
    family = {}
    for pos in range(len(sequence.blocks)):
        if sequence.turns.get(pos):
            continue
        if identify := NAMES_CHILD_WITH_PARENT.search(sequence.text(pos) or ''):
            if proof := _uninterrupted_proof((sequence.blocks[pos],), sequence.manual):
                entry = family.setdefault((identify['parent'], identify['family'], identify['child']), {})
                entry.setdefault(identify['name'], proof)
    if not family:
        return
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if not (question := sequence.row(pos, scene, 1)) or question.after.strip():
            continue
        if not PARENT_QUESTIONS_OUTCRY.fullmatch(question.words()):
            continue
        action = PARENT_REACTS_TO_CHILD.fullmatch(question.before)
        cry = sequence.row(pos - 1, scene, 1)
        if (not action or not cry or cry.after.strip()
                or not HEARD_CHILD_CRY.fullmatch(cry.before) or not CHILD_CRIES_OUT.fullmatch(cry.words())):
            continue
        relatives = family.get((action['parent'], action['family'], action['child']), {})
        if len(relatives) != 1:
            continue
        (child_name, relationship), = relatives.items()
        parent = person(sequence, scene, {'name': action['parent']})
        parent_full = person(sequence, scene, {'name': f"{action['parent']} {action['family']}"})
        child = person(sequence, scene, {'name': child_name})
        if (parent and child and child not in (parent, parent_full)
                and sequence.owner(question) in (None, parent, parent_full)
                and (proof := sequence.proof(pos - 1, pos, scene, {parent, child, parent_full} - {None}))):
            yield [*assignments(parent, question), *assignments(child, cry)], relationship + proof, (question.quotes[0]['id'],)
