"""Attribute auction speech from witnessed bids, announcements, and replies."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_role, compatible
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


BID = re.compile(r'[0-9][0-9,]* (?:credits?|coins?|gold)[.!]', re.I)
ENTERS_BIDDING = re.compile(rf'(?:Then )?(?P<name>{REPORT_NAME}) (?:jumped|chimed) in\.[ \t]*')
CALLS_LOUDLY = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:called|said) (?:out loud|loud and clear|clearly)\.[ \t]*', re.I)
AUDIENCE_HEARS_BIDS = re.compile(r'\b(?:hear|heard) (?:only |the |their )*bids\b', re.I)
OBSERVES_AUCTION = re.compile(rf',[ \t]+(?P<name>{REPORT_NAME}) (?:thought|guessed|noticed)\.')
VOICE_CARRIES = re.compile(rf"(?P<name>{REPORT_NAME})[’\x27]s voice (?:echoed|carried|rang)\b")

ANNOUNCES_WIN = re.compile(rf'(?P<name>{REPORT_NAME}),[ \t]+we won[.!]')
TURNS_TO_PARTNER = re.compile(rf'(?P<name>{REPORT_NAME}) turned to (?:him|her)\b')
DESCRIBES_RELIEF = re.compile(r'\b(?:filled with|showed|felt) relief\b')
CONGRATULATES = re.compile(r'(?:great job|well done|nice work)[,.!]', re.I)

ANNOUNCES_SET = re.compile(r'\b(?:two|three|[23])-item set\b', re.I)
HOST_REPORT = re.compile(rf'[ \t]*(?:boomed|cried|announced|called|said) (?P<name>{REPORT_NAME})\.[ \t]*')
WATCHES_CROWD = re.compile(rf'(?P<name>{REPORT_NAME}) (?:saw|watched) (?:folk|people|the crowd)\b')
FIRST_ITEM = re.compile(r'(?:the first|first up)(?:…|\.{3}|[—–])', re.I)
ITEM_APPEARS = re.compile(r'\b(?:popped up|appeared|rose|materialized) (?:on|above) the podium\b', re.I)

COMMITS_TO_PURCHASE = re.compile(r"(?:we[’\x27]re getting this|we[’\x27]ll buy it)[,.!]", re.I)
BLINKS = re.compile(rf'(?P<name>{REPORT_NAME}) (?:blinked|looked up)\.[ \t]*')
CHECKS_INTENT = re.compile(r'are you (?:quite |really )?sure\?', re.I)
GROWS_SERIOUS = re.compile(
    rf'(?:^|(?<=[.!?])[ \t]+)(?:But |Then )?(?P<name>{REPORT_NAME}) looked (?:(?:very|deadly) )?serious\b')
CONSIDERED_RECIPIENTS = re.compile(rf'(?:^|(?<=[.!?])[ \t]+)Or {REPORT_NAME} or {REPORT_NAME}\.')
REPEATS_VIEW = re.compile(
    r'[ \t]*(?P<actor>he|she) said\.[ \t]+And (?P=actor) meant it\.[ \t]*', re.I)
FRETS_ABOUT_HARM = re.compile(r'I hate it when they (?:hit|hurt|attack) you[,.!]', re.I)
EXPLAINS_PROTECTION = re.compile(r'But if you have to get (?:hit|hurt|attacked)\b', re.I)


def calls_a_bid(sequence, pos, scene, bid):
    actor = person(sequence, scene, ENTERS_BIDDING.fullmatch(bid.before))
    report = CALLS_LOUDLY.fullmatch(bid.after)
    explanation = sequence.text(pos + 1) or ''
    spectator = person(sequence, scene, OBSERVES_AUCTION.search(explanation))
    witnesses = {actor, spectator} - {None}
    if (actor and report and compatible(sequence.roles[actor], report['actor'].casefold())
            and AUDIENCE_HEARS_BIDS.search(explanation)
            and person(sequence, scene, VOICE_CARRIES.match(sequence.text(pos + 2) or '')) == actor
            and (proof := sequence.proof(pos, pos + 2, scene, witnesses))):
        yield assignments(actor, bid), proof, ()


def announces_a_win(sequence, pos, scene, announcement):
    reply = sequence.row(pos + 1, scene, 1)
    listener = explicit_owner(reply)
    reaction = sequence.text(pos - 2) or ''
    winner = person(sequence, scene, TURNS_TO_PARTNER.match(reaction))
    if (winner and listener and winner != listener and bare(announcement)
            and addressed_role(announcement.words(), sequence.names(scene)) == listener
            and CONGRATULATES.fullmatch(reply.words()) and DESCRIBES_RELIEF.search(reaction)
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {winner, listener}))):
        yield assignments(winner, announcement), proof, ()


def introduces_the_first_item(sequence, pos, scene, introduction):
    opening, resumed = sequence.row(pos - 2, scene, 1), sequence.row(pos + 3, scene, 2)
    actor = person(sequence, scene, HOST_REPORT.fullmatch(opening.after)) if opening else None
    spectator = person(sequence, scene, WATCHES_CROWD.match(sequence.text(pos - 1) or ''))
    if (actor and spectator and actor != spectator and resumed and bare(introduction)
            and resumed.quotes[0].get('basis') == 'explicit_reporting_clause'
            and sequence.speaker(resumed.quotes[0]) == actor and ANNOUNCES_SET.search(opening.words())
            and ITEM_APPEARS.search(sequence.text(pos + 1) or '')
            and (proof := sequence.proof(pos - 2, pos + 3, scene, {actor, spectator}))):
        yield assignments(actor, introduction), proof, ()


def clarifies_a_purchase(sequence, pos, scene, question):
    offer, explanation = sequence.row(pos - 1, scene, 1), sequence.row(pos + 3, scene, 2)
    buyer = explicit_owner(offer)
    partner = person(sequence, scene, BLINKS.fullmatch(question.before))
    if (not buyer or not partner or buyer == partner or not explanation or question.after.strip()
            or not COMMITS_TO_PURCHASE.fullmatch(offer.words()) or explanation.before.strip()
            or explanation.after.strip() or not FRETS_ABOUT_HARM.fullmatch(explanation.words(0))
            or not EXPLAINS_PROTECTION.match(explanation.words())
            or not (report := REPEATS_VIEW.fullmatch(gap(explanation)))):
        return
    context = sequence.text(pos + 2) or ''
    if buyer != person(sequence, scene, GROWS_SERIOUS.search(context)):
        return
    participants = {buyer, partner}
    if considered := CONSIDERED_RECIPIENTS.search(context):
        for start, end, actor in sequence.subjects(pos + 2, scene):
            if considered.start() <= start < end <= considered.end():
                participants.add(actor)
    if (compatible(sequence.roles[buyer], report['actor'].casefold())
            and (proof := sequence.proof(pos - 1, pos + 3, scene, participants))):
        yield assignments(partner, question), proof, ()
        yield assignments(buyer, explanation), proof, ()


def witnessed_auction_dialogue(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if not (row := sequence.row(pos, scene, 1)):
            continue
        words = row.words()
        if BID.fullmatch(words):
            yield from calls_a_bid(sequence, pos, scene, row)
        elif ANNOUNCES_WIN.fullmatch(words):
            yield from announces_a_win(sequence, pos, scene, row)
        elif FIRST_ITEM.fullmatch(words):
            yield from introduces_the_first_item(sequence, pos, scene, row)
        elif CHECKS_INTENT.fullmatch(words):
            yield from clarifies_a_purchase(sequence, pos, scene, row)
