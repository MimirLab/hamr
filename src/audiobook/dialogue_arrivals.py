"""Identify the parties in a cautionary exchange and its interrupted arrival."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_role
from .dialogue_identity import address, normalize_name
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


CAUTION = re.compile(r'(?:be careful|watch yourself)[,.!]', re.I)
ASKS_MEANING = re.compile(r'what do you mean\?', re.I)
DECLINES_OFFERS = re.compile(
    r'if (?:someone|anyone) offers you (?:an? )?(?:deal|contract)\b[^.!?]{1,75}\b'
    r'(?:do not|don[’\x27]t) take it[.!]', re.I)
ASKS_FOR_REFERRAL = re.compile(r'\bcome to me[.!][ \t]+I will handle it[.!]', re.I)
REALIZES = re.compile(r'oh[.!]', re.I)
AGREES = re.compile(r'(?:okay|all right)[.!]', re.I)
NAMED_BLINK = re.compile(rf'[ \t]+(?P<name>{REPORT_NAME}) blinked\.[ \t]*')

REACHES_THROUGH_PORTAL = re.compile(
    rf"(?:Then )?a (?:maw|tear|rift) of [a-z]+ opened up in front of (?:them|him|her)\."
    rf"[ \t]+An outstretched hand from (?P<name>{REPORT_NAME}),[^.!?]{{4,75}}\."
    r"[ \t]+(?:He|She) flashed [a-z -]{3,40} teeth\.[ \t]*")
GREETS_AGAIN = re.compile(r"\b(?:far, far too long|been (?:too long|a long time))\b", re.I)
SHRUGS_NAMED = re.compile(rf'(?P<name>{REPORT_NAME}) shrugged\.')
CHECKS_ENTRY_NAME = re.compile(
    rf'(?P<name>{REPORT_NAME})![ \t]+(?:One moment(?: please)?|Please wait)\b')
ASKS_FOR_PARTNER = re.compile(
    r"your (?:girlfriend|boyfriend|partner)(?:[’\x27]s not| is not| isn[’\x27]t) with you\?", re.I)
PARTNER_IS_BUSY = re.compile(r"(?:she|he)(?:[’\x27]s| is) (?:too )?busy[.!]", re.I)
NOTICES_RELIEF = re.compile(
    rf'(?:He|She) (?:noticed|noted) how relieved (?P<name>{REPORT_NAME}) felt at that\.[ \t]*')
WINKS_AND_PAUSES = re.compile(r'(?:He|She) winked\. Then paused\.[ \t]*')
BEFORE_LEAVING = re.compile(r'\bbefore I go\b', re.I)
PREPARES_TO_LEAVE = re.compile(
    r"\bI[’\x27]ll get out of your hair\b|\bit was nice seeing you again\b", re.I)
SIGHS_THEN_SMILES = re.compile(
    rf'[ \t]+(?P<name>{REPORT_NAME}) sighed\. (?:He|She) smiled [a-z]+ly\.[ \t]*')
REVEALS_OBJECTS = re.compile(
    r'\b(?:two|three) (?:treasures|objects|items) appeared in (?:his|her) hands\.', re.I)
OFFERS_TEST = re.compile(r"\b(?:know|see) how your talent stacks up\b", re.I)


def warns_against_offers(sequence, pos, scene, meaning):
    observation, caution, instruction, agrees = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-2, 1), (-1, 1), (1, 1), (2, 2)))
    listener, speaker = explicit_owner(observation), explicit_owner(caution)
    if (listener and speaker and listener != speaker and CAUTION.fullmatch(caution.words())
            and bare(meaning) and bare(instruction) and DECLINES_OFFERS.match(instruction.words())
            and ASKS_FOR_REFERRAL.search(instruction.words()) and agrees and REALIZES.fullmatch(agrees.words(0))
            and AGREES.fullmatch(agrees.words()) and listener == person(sequence, scene, NAMED_BLINK.fullmatch(gap(agrees)))
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {listener, speaker}))):
        yield [*assignments(listener, meaning), *assignments(speaker, instruction)], proof, set()


def visitor_asks_about_partner(sequence, pos, scene, greeting):
    entrance = REACHES_THROUGH_PORTAL.fullmatch(greeting.before)
    asks, response, reaction, refusal = (sequence.row(pos + offset, scene, count)
                                          for offset, count in ((2, 1), (3, 1), (4, 1), (5, 2)))
    if (not entrance or not GREETS_AGAIN.search(greeting.words()) or not bare(asks) or not bare(response)
            or not reaction or not ASKS_FOR_PARTNER.fullmatch(asks.words()) or not PARTNER_IS_BUSY.fullmatch(response.words())):
        return
    listener = person(sequence, scene, SHRUGS_NAMED.fullmatch(sequence.text(pos + 1) or ''))
    relief = NOTICES_RELIEF.fullmatch(reaction.before)
    if not relief:
        return
    visitor = person(sequence, scene, relief)
    # The narration index can recognize the established short name inside the
    # full name at the entrance, even when the cast has only the short form.
    owners = {owner for left, right, owner in sequence.subjects(pos, scene)
              if left == entrance.start('name') and right <= entrance.end('name')}
    if not listener or not visitor or listener == visitor or owners != {visitor} or explicit_owner(refusal) != listener:
        return
    start = pos
    if addressed_role(greeting.words(), sequence.names(scene)) != listener:
        # The attendant previously said the same full name, and the person
        # she addressed answered under an explicit shorter name.
        greeting_name = address(greeting.words())
        check = sequence.row(pos - 4, scene, 1)
        confirmation = CHECKS_ENTRY_NAME.search(check.words()) if check else None
        if (not greeting_name or not confirmation
                or normalize_name(greeting_name[0]) != normalize_name(confirmation['name'])
                or explicit_owner(sequence.row(pos - 2, scene, 1)) != listener):
            return
        start = pos - 4
    if proof := sequence.proof(start, pos + 5, scene, {listener, visitor}):
        yield [*assignments(visitor, greeting, asks), *assignments(listener, response)], proof, set()


def delays_leaving(sequence, pos, scene, row):
    farewell, offer = (sequence.row(pos + offset, scene, count) for offset, count in ((-1, 2), (2, 1)))
    if (not farewell or not PREPARES_TO_LEAVE.search(farewell.words()) or row.after.strip()
            or not WINKS_AND_PAUSES.fullmatch(row.before) or not bare(offer) or not OFFERS_TEST.search(offer.words())
            or not REVEALS_OBJECTS.search(sequence.text(pos + 1) or '')):
        return
    visitor = person(sequence, scene, SIGHS_THEN_SMILES.fullmatch(gap(farewell)))
    if visitor and (proof := sequence.proof(pos - 1, pos + 2, scene, {visitor})):
        yield assignments(visitor, row), proof, set()


SHAKES_GREETERS_HAND = re.compile(
    rf'[^.!?]*\.[ \t]+(?:He|She) (?:held out|offered) (?:a|his|her) hand'
    rf'[^.!?]*\.[ \t]+(?P<name>{REPORT_NAME}) shook it\.[ \t]*')
ASKS_ABOUT_COMPANION = re.compile(
    r"(?:and )?(?:this is|is this) your (?:[a-z]+ )?(?:partner|companion|guest)\?", re.I)
GREETS_INTRODUCED_PERSON = re.compile(
    rf'(?i:Well met|Pleased to meet you|Nice to meet you),[ \t]+{REPORT_NAME}[.!]')
DECLINES_HAND = re.compile(
    rf'(?P<greeter>{REPORT_NAME}) (?:held out|offered) (?:a|his|her) hand\.[ \t]+'
    rf'(?P<introduced>{REPORT_NAME}) (?:did not take it|declined it)\b')
ANNOUNCES_INTENTION = re.compile(r"\bI will\b", re.I)
INTENDS_THE_SAME = re.compile(r"I (?:intend|plan) to do (?:that|the same) too[,.!]", re.I)
DISPLEASED_PAUSE = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) (?:wrinkled (?:his|her) nose|made a face|grimaced)\.[ \t]*')
ENCOURAGES_OTHER = re.compile(r"I look forward to (?:it|that)[.!]", re.I)
SMILES = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:smiled|grinned|nodded)\.[ \t]*')


def introduces_companion(sequence, pos, scene, question):
    greeting, name, salutation = (sequence.row(pos + offset, scene, 1) for offset in (-1, 1, 2))
    greeter = explicit_owner(greeting)
    if not greeter or not bare(question) or not bare(name) or not bare(salutation):
        return
    listener = person(sequence, scene, SHAKES_GREETERS_HAND.fullmatch(greeting.after))
    introduction = DECLINES_HAND.match(sequence.text(pos + 3) or '')
    if not listener or not introduction or not GREETS_INTRODUCED_PERSON.fullmatch(salutation.words()):
        return
    introduced = person(sequence, scene, {'name': introduction['introduced']})
    if (not introduced or len({greeter, listener, introduced}) != 3
            or person(sequence, scene, {'name': introduction['greeter']}) != greeter
            or person(sequence, scene, {'name': name.words().rstrip('.!?')}) != introduced):
        return
    if proof := sequence.proof(pos - 1, pos + 3, scene, {greeter, listener, introduced}):
        yield [*assignments(greeter, question, salutation), *assignments(listener, name)], proof, set()


def announces_shared_intention(sequence, pos, scene, reply):
    announcement, encouragement = (sequence.row(pos + offset, scene, 2) for offset in (-1, 1))
    respondent = explicit_owner(reply)
    if (not respondent or not announcement or not encouragement
            or not announcement.words(0).endswith(('…', '...'))
            or not ANNOUNCES_INTENTION.search(announcement.words())
            or not ENCOURAGES_OTHER.fullmatch(encouragement.words(0))):
        return
    speaker = person(sequence, scene, DISPLEASED_PAUSE.fullmatch(gap(announcement)))
    if (speaker and speaker != respondent and speaker == person(sequence, scene, SMILES.fullmatch(gap(encouragement)))
            and (proof := sequence.proof(pos - 1, pos + 1, scene, {speaker, respondent}))):
        yield [*assignments(speaker, announcement), (encouragement.quotes[0], speaker)], proof, set()


def witnessed_introductions_and_intentions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) != 1 or not (row := sequence.row(pos, scene, 1)):
            continue
        if ASKS_ABOUT_COMPANION.fullmatch(row.words()):
            yield from introduces_companion(sequence, pos, scene, row)
        elif INTENDS_THE_SAME.fullmatch(row.words()):
            yield from announces_shared_intention(sequence, pos, scene, row)


def witnessed_arrival_warning(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) != 1 or not (row := sequence.row(pos, scene, 1)):
            continue
        if ASKS_MEANING.fullmatch(row.words()):
            yield from warns_against_offers(sequence, pos, scene, row)
        elif GREETS_AGAIN.search(row.words()):
            yield from visitor_asks_about_partner(sequence, pos, scene, row)
        elif BEFORE_LEAVING.search(row.words()):
            yield from delays_leaving(sequence, pos, scene, row)
