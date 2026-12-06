"""Follow the printed speakers in a pair of scouts' shared observation."""

import re

from .cast_sequence import assignments, bare
from .character_review import witness
from .dialogue_actions import REPORT_NAME
from .dialogue_context import protected_ownership
from .dialogue_identity import PERSON_TOKEN, normalize_name
from .dialogue_role_exchanges import person
from .dialogue_visits import narrative


# An inverted speech report between two excited questions can witness both
# delimiters even if the first closing mark is curved and the second opens bare.
SPLUTTERED_QUESTION = re.compile(
    rf'[ \t]+spluttered (?P<name>{REPORT_NAME})\.[ \t]+'
    r'(?P<quote>(?:At|With|After) [^"“”.!?\r\n—–]{2,75}[—–]'
    r'[^"“”.!?\r\n]{3,110}\?!")(?=[ \t]*(?:\n\n|\Z))')
GAME_PARTNER = re.compile(rf"\bplaying (?P<piece>[a-z]{{3,16}})s with (?P<titled>Scout (?P<short>{PERSON_TOKEN}))[—–]")
PLAYED_MOVE = r'(?:smiled as (?:he|she) )?played a move\b'
PLAYS_MOVE = re.compile(rf'(?P<name>{REPORT_NAME}) {PLAYED_MOVE}')
SETS_PIECE = re.compile(rf'(?P<name>Scout {PERSON_TOKEN}) set down (?:a|the) (?P<piece>[a-z]{{3,16}})\b')
PAUSES = re.compile(rf'(?P<name>{REPORT_NAME}) paused\.[ \t]*')
PAUSE_ADMISSION = re.compile(r'[ \t]+(?:he|she) (?:admitted|acknowledged)\.[ \t]*')
OPPOSING_LOOK = re.compile(rf'(?P<name>{REPORT_NAME}) gave (?:him|her) a look\.[ \t]*')
COUNTERS = re.compile(r"(?:I['’]m|I am) being [a-z]+[.!]", re.I)
REPEATS_QUESTION = re.compile(r'\bwhen[’\x27]s the last time\b', re.I)
SHRUGS_TO_LOOK = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) shrugged\. Then (?:he|she) (?:peered|looked) over\b[^.!?]{{1,80}}\.[ \t]*')
OLD_PARTNER_TAG = re.compile(
    rf'[ \t]+(?:said|muttered) (?P<description>the old (?:man|woman))\. But '
    rf'(?P<name>{REPORT_NAME}) could tell (?:he|she) was [^.!?]{{1,55}}\.')
NAMES_OLD_PARTNER = re.compile(
    rf'\b(?:impress|surprise) an old (?:fart|veteran|hand) like (?P<name>{REPORT_NAME})\.')
TURNS_TO_PARTNER = re.compile(
    rf"(?P<name>{REPORT_NAME}) turned to (?:his|her) partner\. (?P<partner>{REPORT_NAME})['’]s "
    r"(?:lined )?face was [^.!?]{2,65}\.[ \t]+(?:One|A) trembling arm pointed\b")
PARTNER_REACTION = re.compile(
    rf"[ \t]+(?P<name>{REPORT_NAME})['’]s eyes looked about to bulge\b")
NERVOUS_CHUCKLE = re.compile(
    r'[ \t]*(?:He|She) chuckled at the thought(?:, [^.!?]{3,55})?\.[ \t]*')
FUTURE_OFFER = re.compile(r"(?:we(?:['’]ll| will)|I(?:['’]ll| will)) offer\b", re.I)
VIEWING_OTHER_SCOUTS = re.compile(
    r"(?:He|She) was looking (?:across |around )?at (?:all )?the other scouts[’'] booths\.")


def scouting_partner_aliases(scenes, bindings):
    """Connect a title and bare name through the same game and uninterrupted reply."""
    for _, text, quotes, locations in scenes:
        if not GAME_PARTNER.search(text):
            continue
        prose = narrative(text, quotes, 0, len(text))
        offsets = [start for _, start, _ in locations]
        blocks = {block.id: block for block, _, _ in locations}

        for lead in GAME_PARTNER.finditer(prose):
            short, titled = (normalize_name(lead[key]) for key in ('short', 'titled'))
            if not all((form, None) in bindings for form in (short, titled)):
                continue
            # Match a game move, its answer with the same game piece, then a
            # reply by the named partner before the game scene changes.
            follow = re.compile(
                rf"(?m)^(?P<played>(?P<player>{REPORT_NAME}) {PLAYED_MOVE})[^\n]*\n\n"
                rf"^(?P<placed>{re.escape(lead['titled'])} set down (?:a|the) {re.escape(lead['piece'])})\b"
                rf"[^\n]*\n\n^(?P=player) gave (?:him|her) a look\.[^\n]*\n\n[^\n]*\n\n[^\n]*\n\n"
                rf"^(?P<bare>{re.escape(lead['short'])} paused\.)")
            finish = follow.search(prose, lead.end(), min(len(prose), lead.end() + 1900))
            if finish is None or normalize_name(finish['player']) in {short, titled}:
                continue
            spans = (lead.span(), *(finish.span(key) for key in ('played', 'placed', 'bare')))
            evidence = [witness(locations, offsets, text, start, end) for start, end in spans]
            if all(part and not protected_ownership(blocks[part['block']], part) for part in evidence):
                yield (short, titled), (evidence, 'narrated_scouting_partner')


def game_replies(sequence, pos, scene, first, second):
    first_actor = person(sequence, scene, PLAYS_MOVE.match(first.before))
    move = SETS_PIECE.match(second.before)
    second_actor = person(sequence, scene, move)
    if not first_actor or not second_actor or first_actor == second_actor:
        return
    look, retort, echo, pause, question, reply = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((2, 1), (3, 1), (4, 1), (5, 2), (6, 2), (7, 2))
    )
    if (not look or person(sequence, scene, OPPOSING_LOOK.fullmatch(look.before)) != first_actor
            or not bare(retort) or not COUNTERS.fullmatch(retort.words())
            or not bare(echo) or not REPEATS_QUESTION.search(echo.words())
            or not pause or person(sequence, scene, PAUSES.fullmatch(pause.before)) != second_actor
            or not PAUSE_ADMISSION.fullmatch(pause.text, pause.parts[0]['end'], pause.parts[1]['start'])
            or sequence.owner(question) != first_actor
            or not reply or person(sequence, scene, SHRUGS_TO_LOOK.fullmatch(
                reply.text, reply.parts[0]['end'], reply.parts[1]['start'])) != second_actor):
        return
    if proof := sequence.proof(pos, pos + 7, scene, {first_actor, second_actor}):
        yield [*assignments(second_actor, second, retort, pause, reply),
               *assignments(first_actor, echo)], proof, set()


def observed_partner(sequence, pos, scene, row):
    next_text = sequence.text(pos + 1) or ''
    previous = sequence.row(pos - 1, scene, 2)
    partner_tag = OLD_PARTNER_TAG.match(row.after) if not row.before.strip() else None
    if (previous and partner_tag and previous.quotes[0].get('basis') == 'explicit_reporting_clause'
            and (actor := sequence.speaker(previous.quotes[0]))
            and actor == person(sequence, scene, partner_tag)):
        owner = person(sequence, scene, NAMES_OLD_PARTNER.search(next_text))
        descriptor = sequence.speaker(row.quotes[0])
        role = sequence.roles.get(descriptor, {})
        if (owner and actor != owner and role.get('label', '').casefold() == partner_tag['description']
                and role.get('scope_scene') == scene
                and (proof := sequence.proof(pos - 1, pos + 1, scene, {actor, owner, descriptor}))):
            yield assignments(owner, row), proof, {row.quotes[0]['id']}

    reaction = PARTNER_REACTION.match(row.after)
    if ((actor := sequence.owner(previous)) and reaction and not row.before.strip() and (owner := person(sequence, scene, reaction))
            and actor != owner and (proof := sequence.proof(pos - 1, pos, scene, {actor, owner}))):
        yield assignments(owner, row), proof, set()


def repeated_call(sequence, pos, scene, row):
    turn = TURNS_TO_PARTNER.match(sequence.text(pos + 1) or '')
    if not turn:
        return
    earlier, answer, exclamation = (sequence.row(pos + offset, scene, 1) for offset in (-2, -1, 2))
    resident = person(sequence, scene, turn)
    partner = sequence.names(scene).get(turn['partner'])
    if (not resident or not partner or resident == partner or sequence.owner(earlier) != partner
            or earlier.quotes[0].get('basis') != 'explicit_reporting_clause'
            or normalize_name(earlier.words().rstrip(',!?')) != normalize_name(turn['name'])
            or normalize_name(row.words().rstrip(',!?')) != normalize_name(turn['name'])
            or not bare(answer) or not bare(row) or not bare(exclamation)
            or not exclamation.words().endswith('?!')):
        return
    if proof := sequence.proof(pos - 2, pos + 2, scene, {resident, partner}):
        yield assignments(partner, row, exclamation), proof, set()


def witnessed_scouting(sequence):
    """Keep turn ownership through named actions, repeated address and a preview."""
    for pos, quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        row = sequence.row(pos, scene, len(quotes))
        if not row:
            continue
        if len(quotes) == 1:
            yield from observed_partner(sequence, pos, scene, row)
            yield from repeated_call(sequence, pos, scene, row)
            if PLAYS_MOVE.match(row.before) and (reply := sequence.row(pos + 1, scene, 2)):
                yield from game_replies(sequence, pos, scene, row, reply)
            if bare(row) and REPEATS_QUESTION.match(row.words()) and VIEWING_OTHER_SCOUTS.fullmatch(
                    sequence.text(pos - 1) or ''):
                lead = sequence.row(pos - 2, scene, 2)
                speaker = sequence.owner(lead)
                if (speaker and lead.quotes[0].get('basis') == 'explicit_reporting_clause'
                        and (proof := sequence.proof(pos - 2, pos, scene, {speaker}))):
                    yield assignments(speaker, row), proof, set()
        elif len(quotes) == 2:
            first, last = row.parts
            beat = SPLUTTERED_QUESTION.match(row.text, first['end'])
            if (beat and beat.span('quote') == (last['start'], last['end'])
                    and (speaker := person(sequence, scene, beat))
                    and (proof := sequence.proof(pos, pos, scene, {speaker}))):
                yield assignments(speaker, row), proof, set()
        elif len(quotes) == 3 and FUTURE_OFFER.match(row.words(2)):
            _, middle, last = row.parts
            first_speaker = sequence.speaker(quotes[0])
            reply = sequence.row(pos + 1, scene, 2)
            partner = sequence.owner(reply)
            if (first_speaker and partner and first_speaker != partner
                    and quotes[0].get('basis') == 'explicit_reporting_clause'
                    and sequence.speaker(quotes[1]) == first_speaker
                    and NERVOUS_CHUCKLE.fullmatch(row.text, middle['end'], last['start'])
                    and (proof := sequence.proof(pos, pos + 1, scene, {first_speaker, partner}))):
                yield [(quotes[2], first_speaker)], proof, set()
