"""Recognize a reported update and the listener's independently tagged replies."""

import re

from .dialogue_context import compatible
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name


NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
WORDS = r'[^"“”\r\n]'
PROSE = r'[^.!?"“”\r\n]'
BREAK = r'[ \t]*\n\n[ \t]*'
PAIRS = {'"': '"', '“': '”'}
ASK_FOR_UPDATE = r"(?:what (?:is it|was that|happened|did you hear)|what[’']s (?:wrong|the news)|any news)\?"

# The named listener asks for the news, reacts to it, and answers the
# informant's follow-up. Both written speech tags name the same listener.
REPORTED_UPDATE = re.compile(
    rf'(?:(?<=\n\n)|\A)[ \t]*'
    rf'(?P<inquiry>["“](?i:{ASK_FOR_UPDATE})["”])'
    rf'[ \t]+(?P<listener>{NAME}) (?:asked|said)\.'
    rf'{BREAK}(?P<opening>["“]{WORDS}{{4,145}}[—–…]["”])[ \t]+'
    rf'(?P<informant>{NAME}) (?:paused|stopped|hesitated),?[ \t]+(?:then )?'
    rf'(?:listened|listened again|listened for|checked|looked up)\b{PROSE}{{0,95}}\.[ \t]+'
    rf'(?P<details>["“]{WORDS}{{4,145}}[.!?]["”])[ \t]+'
    rf'(?P<subject>She|He) (?:noted|noticed|saw|watched) (?:how |that )?(?P=listener) '
    rf'(?:flinched|froze|started|blinked|blushed|winced)\b{PROSE}{{0,120}}\.'
    rf'(?:[ \t]+{PROSE}{{2,36}}\.)?'
    rf'{BREAK}(?P<update>["“]{WORDS}{{8,220}}[.!]["”])'
    rf'{BREAK}(?P=listener) (?:gasped|exclaimed|blurted|cried)\.'
    rf'(?:[ \t]+(?:His|Her) {PROSE}{{3,75}}\.)?[ \t]+'
    rf'(?P<reaction>["“]{WORDS}{{4,165}}[!?]["”])'
    rf'{BREAK}(?P<followup>["“](?i:who (?:is|was) (?:he|she|that)|who (?:are|were) they)\?["”])'
    rf'{BREAK}(?P<answer>["“](?i:no[ -]?one|nobody|nothing|never mind)[.!]["”])'
    rf'[ \t]+(?:said|replied|answered) (?P=listener)(?=[ \t,.;!?]|\Z)'
)
SPEECH_BLOCKS = (('inquiry',), ('opening', 'details'), ('update',), ('reaction',), ('followup',), ('answer',))


def reported_updates(text):
    for match in REPORTED_UPDATE.finditer(text):
        informant = person_name(match['informant'])
        listener = person_name(match['listener'])
        if (informant and listener and normalize_name(informant) != normalize_name(listener)
                and all(PAIRS[match[name][0]] == match[name][-1]
                        for name in ('inquiry', 'opening', 'update', 'followup', 'answer'))):
            yield match


def mixed_news_closers(text):
    """Return the original closing offsets for the two corroborated turns."""
    return {match.start(name): match.end(name) - 1
            for match in reported_updates(text) for name in ('details', 'reaction')
            if PAIRS[match[name][0]] != match[name][-1]}


def news_handoffs(sequence):
    for pos, group in sequence.turns.items():
        head = group[0]
        if len(group) != 1 or head.get('basis') != 'explicit_reporting_clause':
            continue
        scene = head['scene']
        inquiry = sequence.row(pos, scene, 1)
        if not inquiry or not re.fullmatch(ASK_FOR_UPDATE, inquiry.words(), re.I):
            continue
        # The last paragraph can contain further dialogue. Only its first
        # quotation and the adjacent reporting tag close this exchange.
        rows = [inquiry]
        rows.extend(sequence.row(pos + index, scene, len(groups))
                    for index, groups in enumerate(SPEECH_BLOCKS[1:-1], 1))
        close = sequence.turns.get(pos + 5)
        tail = sequence.row(pos + 5, scene, len(close)) if close else None
        if not all(rows) or not tail:
            continue
        rows.append(tail)
        match = next(reported_updates('\n\n'.join(row.text for row in rows)), None)
        if match is None or match.start() != 0:
            continue
        names = sequence.names(scene)
        informant = names.get(match['informant'])
        listener = names.get(match['listener'])
        answer = tail.quotes[0]
        if (not informant or not listener or informant == listener or head['speaker'] != listener
                or answer['speaker'] != listener or answer.get('basis') != 'explicit_reporting_clause'
                or not compatible(sequence.roles[informant], match['subject'].casefold())):
            continue
        offset = 0
        for row, groups in zip(rows, SPEECH_BLOCKS, strict=True):
            if any((part['start'] + offset, part['end'] + offset) != match.span(group)
                   for part, group in zip(row.parts, groups)):
                break
            offset += len(row.text) + 2
        else:
            if proof := sequence.proof(pos, pos + 5, scene, {informant, listener}):
                yield [(rows[index].quotes[-1], owner)
                       for index, owner in ((1, informant), (2, informant), (3, listener), (4, informant))], proof, ()
