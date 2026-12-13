"""Ground negotiations and contract gifts in the printed counterparty's actions."""

import re

from .cast_sequence import assignments
from .dialogue_actions import REPORT_NAME
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


FLINCHES_AT_TERMS = re.compile(
    rf'At the sight of (?:it|that|the [a-z]+), (?P<name>{REPORT_NAME}) '
    r'(?:twitched|flinched|winced)(?: a little)?\.[ \t]*')
PROTEST_TAG = re.compile(
    r'[ \t]+(?:he|she) said\. There was that [^.!?]{2,40} grin again\.[ \t]*', re.I)
PROTESTS = re.compile(r'oh[, ]+come on,', re.I)
QUESTIONS_TACTICS = re.compile(r'\bmust we resort to\b[^!?]{3,100}\?', re.I)
INSISTS_ON_TERMS = re.compile(r'\b(?:you will|I will only) negotiate\b', re.I)
GLARES_AT_TERMS = re.compile(
    rf"The twitch on (?P<name>{REPORT_NAME})['’]s face turned into a spasm\. "
    r"(?P<actor>He|She) glowered\.[ \t]*")
TRIES_TO_INTERRUPT = re.compile(rf"(?P<name>{REPORT_NAME}) opened (?:his|her) mouth[—–]")
RELUCTANTLY_ACCEPTS = re.compile(r'\bfine[, .]+(?:then[,. ]+)?have it your way[.!]', re.I)
WHISPERS_BEFORE_CONSENT = re.compile(
    r'[ \t]+(?P<actor>he|she) whispered\. (?P=actor) thought about it for [^.!?]{3,60}\.[ \t]+Then[—–][ \t]*',
    re.I)

UNOFFENDED = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:didn[’\x27]t|did not) look offended\b[^.!?]{{0,45}}\.[ \t]*")
BUSINESS = re.compile(r'\bjust business\b[^?]{0,80}\bdo we have a deal\?', re.I)
REFUSES_FRIENDSHIP = re.compile(r'we are not friends[.!]', re.I)
EXTENDS_HAND = re.compile(r'(?:He|She) held out (?:a|his|her) hand\.')
SHAKES_HAND = re.compile(rf'(?P<name>{REPORT_NAME}) shook it\.')

GIVES_TREASURE = re.compile(
    rf'[ \t]+said (?P<name>{REPORT_NAME})\.[ \t]+(?:He|She) handed (?P<recipient>{REPORT_NAME}) '
    r'(?:a|the) (?:[a-z-]+ ){0,2}(?:crystal|stone|scroll|tome)\.[ \t]*')
LOOKS_AT_TREASURE = re.compile(r'(?:He|She) glanced at it fondly\.[ \t]*')
LIMITED_USES = re.compile(r'\b(?:viewings|uses|charges) left, before it crumbles\?', re.I)

LAST_ITEM = re.compile(r'and (?:lastly|finally)[,. ]+here[.!]', re.I)
PRODUCES_VIAL = re.compile(
    r"[ \t]+(?:He|She) produced (?:an?|the) [^.!?]{3,65}\bvial from (?:his|her) bag of holding"
    r"[^.!?]{0,65}\.[ \t]*")
GRADES_VIAL = re.compile(r'\b[A-Z][ -]grade essence vial\.', re.I)
COUNTS_OUT_STONES = re.compile(r'(?:He|She) counted out \d+ [^.!?]{0,80}\bessence stones\b')
STONES_ARE_WORTH = re.compile(r'\b(?:each|each one of these)\b[^.!?]{6,90}\bworth\b', re.I)
COMPLETES_GIFTS = re.compile(r'(?:and )?that should be it[.!]', re.I)
CLAPS_HANDS = re.compile(rf'[ \t]+(?P<name>{REPORT_NAME}) clapped (?:his|her) hands\.[ \t]*')
TO_PARTNERSHIP = re.compile(r'to a long and fruitful partnership[.!]', re.I)
STORES_ITEMS = re.compile(rf'(?P<name>{REPORT_NAME}) put (?:them|it) all in (?:his|her) bag of holding\.')
OFFERS_HIGH_FIVE = re.compile(r'\bheld out a hand for a high[ -]five\b', re.I)


def objects_to_conditions(sequence, pos, scene, row):
    named = person(sequence, scene, FLINCHES_AT_TERMS.fullmatch(row.before))
    respondent = sequence.row(pos + 1, scene, 2)
    other = explicit_owner(respondent)
    if (named and other and named != other and not row.after.strip()
            and QUESTIONS_TACTICS.search(row.words()) and PROTEST_TAG.fullmatch(gap(row))
            and INSISTS_ON_TERMS.search(respondent.words(0))
            and (proof := sequence.proof(pos, pos + 1, scene, {named, other}))):
        yield assignments(named, row), proof, set()


def accepts_conditions(sequence, pos, scene, row):
    reaction = GLARES_AT_TERMS.fullmatch(row.before)
    whisper = WHISPERS_BEFORE_CONSENT.fullmatch(gap(row))
    if not reaction or not whisper or reaction['actor'].casefold() != whisper['actor'].casefold():
        return
    named = person(sequence, scene, reaction)
    counter = sequence.row(pos - 1, scene, 2)
    other = explicit_owner(counter)
    opening = TRIES_TO_INTERRUPT.fullmatch(sequence.text(pos - 2) or '')
    if (named and other and named != other and named == person(sequence, scene, opening)
            and not row.after.strip() and (proof := sequence.proof(pos - 2, pos, scene, {named, other}))):
        yield assignments(named, row), proof, set()


def accepts_business_only(sequence, pos, scene, row):
    named = person(sequence, scene, UNOFFENDED.fullmatch(row.before))
    declines = sequence.row(pos - 1, scene, 2)
    other = explicit_owner(declines)
    shakes = SHAKES_HAND.fullmatch(sequence.text(pos + 2) or '')
    if (named and other and named != other and other == person(sequence, scene, shakes)
            and REFUSES_FRIENDSHIP.fullmatch(declines.words())
            and EXTENDS_HAND.fullmatch(sequence.text(pos + 1) or '')
            and (proof := sequence.proof(pos - 1, pos + 2, scene, {named, other}))):
        yield assignments(named, row), proof, set()


def explains_remaining_uses(sequence, pos, scene, row):
    gift = sequence.row(pos - 1, scene, 2)
    donor = explicit_owner(gift)
    if not donor or not LOOKS_AT_TREASURE.fullmatch(row.before):
        return
    witnessed = GIVES_TREASURE.fullmatch(gap(gift))
    if not witnessed or donor != person(sequence, scene, witnessed):
        return
    recipient = sequence.names(scene).get(witnessed['recipient'])
    if (recipient and recipient != donor and not row.after.strip()
            and (proof := sequence.proof(pos - 1, pos, scene, {donor, recipient}))):
        yield assignments(donor, row), proof, set()


def offers_last_vial(sequence, pos, scene, row):
    earlier = sequence.row(pos - 1, scene, 2)
    follows = sequence.row(pos + 2, scene, 1)
    donor = explicit_owner(earlier)
    if (donor and donor == explicit_owner(follows) and not row.before.strip() and not row.after.strip()
            and PRODUCES_VIAL.fullmatch(gap(row)) and GRADES_VIAL.search(row.words())
            and COUNTS_OUT_STONES.match(sequence.text(pos + 1) or '') and STONES_ARE_WORTH.search(follows.words())
            and (proof := sequence.proof(pos - 1, pos + 2, scene, {donor}))):
        yield assignments(donor, row), proof, set()


def signs_off_contract(sequence, pos, scene, row):
    donor = person(sequence, scene, CLAPS_HANDS.fullmatch(gap(row)))
    recipient = person(sequence, scene, STORES_ITEMS.match(sequence.text(pos - 1) or ''))
    if (donor and recipient and donor != recipient and donor == explicit_owner(sequence.row(pos - 2, scene, 1))
            and TO_PARTNERSHIP.match(row.words()) and OFFERS_HIGH_FIVE.search(sequence.text(pos + 1) or '')
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {donor, recipient},
                                       narrated_transitions=sequence.scoped_transitions))):
        yield assignments(donor, row), proof, set()


def witnessed_contract_exchange(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if not (row := sequence.row(pos, scene, len(group))):
            continue
        if len(group) == 1:
            if BUSINESS.search(row.words()):
                yield from accepts_business_only(sequence, pos, scene, row)
            elif LIMITED_USES.search(row.words()):
                yield from explains_remaining_uses(sequence, pos, scene, row)
        elif len(group) == 2:
            if PROTESTS.fullmatch(row.words(0)):
                yield from objects_to_conditions(sequence, pos, scene, row)
            elif RELUCTANTLY_ACCEPTS.search(row.words()):
                yield from accepts_conditions(sequence, pos, scene, row)
            elif LAST_ITEM.fullmatch(row.words(0)):
                yield from offers_last_vial(sequence, pos, scene, row)
            elif COMPLETES_GIFTS.fullmatch(row.words(0)):
                yield from signs_off_contract(sequence, pos, scene, row)
