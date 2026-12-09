"""Recognize a reported update and the listener's independently tagged replies."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import compatible
from .dialogue_identified_exchanges import COMPANION_REACTION
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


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


LISTENS_TO_MESSAGE = re.compile(
    rf'(?:But |Then )?(?P<name>{NAME})\b[^\n]{{4,275}}\b'
    r'(?:brought|raised|held|put)\b[^.!?]{4,105}\bto (?:his|her) ear\.[ \t]+'
    r'(?:He|She) listened\b')
ASKS_ABOUT_RELATIVE = re.compile(
    r'(?:do you remember|you know) (?:my|that) (?:little |younger |older )?'
    r'(?:brother|sister|cousin) I told you about\?', re.I)
BRIEF_REPLY_TAG = re.compile(rf'[ \t]*(?:snorted|said|replied) (?P<name>{PERSON_TOKEN})\.[ \t]*')
RELATIVE_PROGRESS = re.compile(
    r'(?:he|she|they) (?:just |finally )(?:broke through|advanced|made it)\b', re.I)
SIGHS_NAMED = re.compile(rf'[ \t]*(?P<name>{NAME}) (?:sighed|breathed out)\.[ \t]*')
CONSIDERS_COMPARISON = re.compile(
    rf'(?P<name>{NAME}) (?:cocked|tilted) (?:his|her) head\.[ \t]+'
    r'There was [a-z]+ in (?:his|her) eyes\.[ \t]*')
LIKENS_SELF = re.compile(r"\b(?:he|she)(?:['’]s| is) (?:very much |a lot )?like me[.!]", re.I)


def reports_relatives_progress(sequence, pos, scene, introduces):
    update, reaction, comparison = (sequence.row(pos + offset, scene, count)
                                    for offset, count in ((2, 2), (3, 2), (4, 1)))
    if (not bare(introduces) or not update or not comparison or not RELATIVE_PROGRESS.match(update.words(0))
            or not LIKENS_SELF.search(comparison.words())):
        return
    speaker = person(sequence, scene, LISTENS_TO_MESSAGE.match(sequence.text(pos - 2) or ''))
    listener = explicit_owner(reaction)
    start = pos - 2
    if not listener and reaction:
        nearby = sequence.row(pos - 3, scene, 1)
        full = COMPANION_REACTION.search(nearby.before) if nearby else None
        short = BRIEF_REPLY_TAG.fullmatch(gap(reaction))
        if not full or not short:
            return
        normalized = normalize_name(full['name']).replace('’', "'")
        forms = {owner for label, owner in sequence.names(scene).items()
                 if normalize_name(label).replace('’', "'") == normalized}
        if len(forms) != 1 or normalized.split()[-1] != normalize_name(short['name']):
            return
        listener, = forms
        if person(sequence, scene, short) not in (None, listener):
            return
        start = pos - 3
    if (speaker and listener and speaker != listener and speaker == person(sequence, scene, SIGHS_NAMED.fullmatch(gap(update)))
            and speaker == person(sequence, scene, CONSIDERS_COMPARISON.fullmatch(comparison.before))
            and (proof := sequence.proof(start, pos + 4, scene, {speaker, listener}))):
        yield [*assignments(speaker, introduces, comparison), (update.quotes[0], speaker)], proof, set()


def witnessed_family_updates(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 1 and (row := sequence.row(pos, scene, 1)) and ASKS_ABOUT_RELATIVE.fullmatch(row.words()):
            yield from reports_relatives_progress(sequence, pos, scene, row)


FOCAL_KNOWS = re.compile(rf'\b(?:told|warned) (?P<name>{REPORT_NAME}) that last (?:bit|claim) was\b')
WINKS = re.compile(rf'(?P<name>{REPORT_NAME}) winked\.[ \t]*')
MENTIONS_REQUEST = re.compile(r'\b(?:wants|asked) to meet you\b', re.I)
ACKNOWLEDGES_NEWS = re.compile(r'(?:huh|really)[.!?]', re.I)
EXPLAINS_SIGNIFICANCE = re.compile(r"you still (?:don[’\x27]t|do not) get it\b", re.I)
COUNTS_THE_REASONS = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) held up (?:his|her) hands?[.;][ \t]+'
    r'(?:He|She|he|she) (?:started|began) counting (?:them )?(?:down|off)\.[ \t]*')
ADDS_A_MESSAGE = re.compile(r'Your (?:girlfriend|boyfriend|partner|friend) has a message waiting for you\b', re.I)
CHUCKLES = re.compile(r'(?P<actor>He|She) chuckled\.[ \t]*')
EXPRESSES_SURPRISE = re.compile(r'(?:oh|ah)[.!?]', re.I)
RECALLS_WORKLOAD = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) had so much work already\b')
NAMED_REPORT_AND_DELIVERY = re.compile(
    rf'[ \t]*said (?P<reporter>{REPORT_NAME})\.[ \t]+(?:And )?(?:he|she|He|She) '
    rf'(?:tossed|handed|gave) (?P<recipient>{REPORT_NAME}) [^.!?]{{8,90}}\.[ \t]*')


def acknowledges_a_reported_message(sequence, pos, scene, initial_reaction):
    opening, lists, message, acknowledgment, finish = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-1,1),(1,2),(2,1),(3,1),(4,2)))
    if not all((opening, lists, message, acknowledgment, finish)) or not bare(initial_reaction):
        return
    listener = person(sequence, scene, FOCAL_KNOWS.search(sequence.text(pos - 2) or ''))
    reporter = person(sequence, scene, WINKS.fullmatch(opening.before))
    partner = person(sequence, scene, RECALLS_WORKLOAD.match(acknowledgment.after))
    delivery = NAMED_REPORT_AND_DELIVERY.fullmatch(gap(finish))
    count = person(sequence, scene, COUNTS_THE_REASONS.fullmatch(gap(lists)))
    chuckle = CHUCKLES.fullmatch(message.before)
    if (not listener or not reporter or not partner or len({listener, reporter, partner}) != 3
            or not delivery or person(sequence, scene, {'name':delivery['reporter']}) != reporter
            or person(sequence, scene, {'name':delivery['recipient']}) != listener or count != reporter
            or not chuckle or not compatible(sequence.roles[reporter], chuckle['actor'].casefold())
            or not MENTIONS_REQUEST.search(opening.words())
            or not EXPLAINS_SIGNIFICANCE.match(lists.words(0)) or not ADDS_A_MESSAGE.match(message.words())
            or acknowledgment.before.strip() or not EXPRESSES_SURPRISE.fullmatch(acknowledgment.words())):
        return
    if proof := sequence.proof(pos - 2, pos + 4, scene, {reporter, listener, partner}, narrated_transitions=True):
        yield assignments(listener, initial_reaction, acknowledgment), proof, ()


def witnessed_message_reactions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 1 and (row := sequence.row(pos, scene, 1)) and ACKNOWLEDGES_NEWS.fullmatch(row.words()):
            yield from acknowledges_a_reported_message(sequence, pos, scene, row)
