"""Attribute auction speech from witnessed bids, announcements, and replies."""

import re

from .cast_sequence import REPORT, assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_role, compatible
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_identity import in_scene, normalize_name, scene_scope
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

SUITS_BIDDER = re.compile(
    rf'(?:^|(?<=[.!?])[’\x27”"]?[ \t]+)It(?:[’\x27]d| would) be (?:perfect|ideal) for (?P<name>{REPORT_NAME})\.')
OTHER_ASKS_ABOUT_BID = re.compile(
    rf'(?P<name>{REPORT_NAME}) asked if (?:he|she) wanted to (?:win|bid (?:on|for)) it[—–]'
    r'(?:he|she) shook (?:his|her) head\.[ \t]*$')
FAVORS_ANOTHER_PURCHASE = re.compile(r"\bI[’\x27]m getting you\b[^.!?]{4,85}\bfirst[,.!]", re.I)
FIRM_REPORT = re.compile(r'[ \t]*(?P<actor>he|she) said (?:firmly|decisively)\.[ \t]*', re.I)
CLARIFIES_OWN_WORDS = re.compile(
    r'(?:Then )?(?P<actor>he|she) blinked, like (?P=actor) realized what (?P=actor) was saying, '
    r'and (?:flushed|blushed)(?: a little)?\.[ \t]*', re.I)
ADDS_CLARIFICATION = re.compile(r'[ \t]*(?P<actor>he|she) added\.[ \t]*', re.I)
RETURNS_TO_BIDDING = re.compile(r'(?P<actor>he|she) went (?:right )?back to bidding\.', re.I)
HOST_NEXT_ITEM = re.compile(r'\b(?:first up|next up|our next)\b', re.I)
SHOWS_ITEM = re.compile(r'[ \t]*(?:He|She) (?:touted|held up|displayed|raised)\b')
EXPLAINS_ITEM = re.compile(r'(?:drinking|using|wearing|holding) this\b', re.I)
OPENS_BIDDING = re.compile(r'bidding starts(?:…|\.{3}|[,.!])[ \t]*at\b', re.I)
SELLS_ITEM = re.compile(rf'(?P<name>{REPORT_NAME}) had done a good job of selling it\.')
CHECKS_READINESS = re.compile(r'(?:are you )?ready\?', re.I)
ACKNOWLEDGES_BID = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:bit (?:his|her) lip|hesitated)\b[^“”"]{{8,180}}'
    r'(?:He|She) nodded\.[ \t]*$')
FOLLOWS_WITH_BIDS = re.compile(r'(?:And )?(?:a flurry of|more) bids (?:poured|came) in\.', re.I)
RECOGNIZES_BIDDER = re.compile(
    rf'[ \t]*said (?P<description>a [a-z -]{{3,40}} voice)\.[ \t]+'
    rf'(?P<observer>{REPORT_NAME}) (?:frowned|looked) at [^.!?]{{8,115}}\.[ \t]+'
    r'(?:He|She) knew who that was\.[ \t]+'
    rf'It had to be (?P<name>{REPORT_NAME})\.[ \t]*')
COUNTERBID = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:countered|bid again)\.[ \t]*')
ANOTHER_BID = re.compile(r'[ \t]*said another voice\.[ \t]*')
RETURNS_WITH_FUNDS = re.compile(
    rf'\b(?P<name>{REPORT_NAME}) (?:was off to|went to|headed to) [^.!?]{{3,65}}\.[ \t]+'
    r'(?P<actor>She|He) returned with \d')
BRIEFS_BIDDER = re.compile(
    r'(?P<actor>She|He) (?:gave (?P<other>him|her) (?:a|the) briefing|briefed (?P<recipient>him|her))'
    r'\b[^.!?]{0,115}\b(?:[Aa]uction|bidding)\b')
REPORTS_ENTRY_RULE = re.compile(r'\b(?P<actor>she|he) said\.', re.I)
HANDS_ENTRY_ITEM = re.compile(
    r'[ \t]*(?P<actor>she|he) said, and handed (?P<other>him|her) [^.!?]{3,75}\.'
    r'(?:[ \t]+(?:She|He) had one for (?:herself|himself) too\.)?[ \t]*')
EXPLAINS_ENTRY = re.compile(r'[ \t]*(?P<actor>she|he) explained\.[ \t]*')
PASSES_TRADING_FUNDS = re.compile(
    r'(?P<actor>She|He) (?:pressed|slipped|put) [^.!?]{4,100} into (?P<other>his|her) (?:palm|hand)\.')
EXPLAINS_EXCHANGE_RATE = re.compile(r'\b(?:converts?|is (?:equal to|worth)|equals)\b[^.!?]{3,85}\.', re.I)
ESTIMATES_AMOUNT = re.compile(rf'\b(?:sounded|seemed|looked) like (?:a lot|enough) to (?P<name>{REPORT_NAME})\.')
CONSIDERS_FUNDS = re.compile(r'(?P<actor>She|He) (?:nodded|hesitated)(?:, bit (?:her|his) lip)?\.[ \t]*')
IS_ENOUGH = re.compile(r'\b(?:should|will|might) be enough[.!]', re.I)
WORRIES_ABOUT_PREPARATION = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:was concerned|looked worried), but (?P<listener>{REPORT_NAME})\b')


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


def explains_preferred_purchase(sequence, pos, scene, opening):
    correction = sequence.row(pos + 1, scene, 2)
    context = sequence.text(pos - 1) or ''
    buyer = person(sequence, scene, SUITS_BIDDER.search(context))
    listener = person(sequence, scene, OTHER_ASKS_ABOUT_BID.search(context))
    report = FIRM_REPORT.fullmatch(gap(opening))
    if (not buyer or not listener or buyer == listener or not report or not correction
            or opening.before.strip() or opening.after.strip() or correction.after.strip()):
        return
    actor = report['actor'].casefold()
    followups = (CLARIFIES_OWN_WORDS.fullmatch(correction.before), ADDS_CLARIFICATION.fullmatch(gap(correction)),
                 RETURNS_TO_BIDDING.fullmatch(sequence.text(pos + 2) or ''))
    if (all(cue and cue['actor'].casefold() == actor for cue in followups)
            and compatible(sequence.roles[buyer], actor)
            and (proof := sequence.proof(pos - 1, pos + 2, scene, {buyer, listener}, narrated_transitions=True))):
        yield assignments(buyer, opening, correction), proof, ()


def describes_catalogue_item(sequence, pos, scene, pitch):
    previous = sequence.row(pos - 1, scene, 2)
    host = explicit_owner(previous)
    if (host and bare(pitch) and HOST_NEXT_ITEM.search(previous.words())
            and SHOWS_ITEM.match(previous.after)
            and (proof := sequence.proof(pos - 1, pos, scene, {host}, narrated_transitions=True))):
        yield assignments(host, pitch), proof, ()


def opens_item_bidding(sequence, pos, scene, announcement):
    pitch, ready = sequence.row(pos - 4, scene, 2), sequence.row(pos - 2, scene, 1)
    host, listener = explicit_owner(pitch), explicit_owner(ready)
    buyer = person(sequence, scene, ACKNOWLEDGES_BID.fullmatch(sequence.text(pos - 1) or ''))
    if (host and listener and buyer and len({host, listener, buyer}) == 3 and bare(announcement)
            and CHECKS_READINESS.fullmatch(ready.words())
            and person(sequence, scene, SELLS_ITEM.match(sequence.text(pos - 3) or '')) == host
            and FOLLOWS_WITH_BIDS.fullmatch(sequence.text(pos + 1) or '')
            and (proof := sequence.proof(pos - 4, pos + 1, scene, {host, listener, buyer},
                                         narrated_transitions=True))):
        yield assignments(host, announcement), proof, ()


def identifies_bidding_voice(sequence, pos, scene, bid):
    report = RECOGNIZES_BIDDER.fullmatch(bid.after)
    actor = person(sequence, scene, report)
    if not actor or bid.before.strip() or bid.quotes[0].get('basis') != 'explicit_reporting_clause':
        return
    spoken_as = sequence.speaker(bid.quotes[0])
    description = sequence.roles.get(spoken_as, {})
    scope = scene_scope(description)
    observer = person(sequence, scene, {'name': report['observer']})
    interjection = sequence.row(pos + 2, scene, 1)
    counter = sequence.row(pos + 3, scene, 1)
    if (observer and observer != actor and scope is not None and in_scene(scope, scene)
            and normalize_name(description['label']) == normalize_name(report['description'])
            and interjection and ANOTHER_BID.fullmatch(interjection.after)
            and counter and explicit_owner(counter) == actor
            and person(sequence, scene, COUNTERBID.fullmatch(counter.after)) == actor
            and (proof := sequence.proof(pos, pos + 3, scene, {actor, observer, spoken_as},
                                         nonparticipants=('another voice',),
                                         narrated_transitions=True))):
        yield assignments(actor, bid), proof, (bid.quotes[0]['id'],)


def witnessed_auction_catalogue(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if len(fragments) == 2:
            if (row := sequence.row(pos, scene, 2)) and FAVORS_ANOTHER_PURCHASE.search(row.words(0)):
                yield from explains_preferred_purchase(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 1):
            words = row.words()
            if EXPLAINS_ITEM.match(words):
                yield from describes_catalogue_item(sequence, pos, scene, row)
            elif OPENS_BIDDING.match(words):
                yield from opens_item_bidding(sequence, pos, scene, row)
            elif words.endswith(',') and BID.fullmatch(words[:-1] + '.'):
                yield from identifies_bidding_voice(sequence, pos, scene, row)


def witnessed_auction_briefings(sequence):
    """Follow the person who brings the funds through an uninterrupted buyer briefing."""
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        entry = sequence.row(pos, scene, 1)
        if not entry or not (handoff := HANDS_ENTRY_ITEM.fullmatch(entry.after)):
            continue
        if not ((indirect := REPORTS_ENTRY_RULE.search(entry.before))
                and (funds := RETURNS_WITH_FUNDS.search(sequence.text(pos - 3) or ''))
                and (briefing := BRIEFS_BIDDER.match(sequence.text(pos - 1) or ''))):
            continue
        explanation = sequence.row(pos + 1, scene, 2)
        terms = sequence.row(pos + 3, scene, 1)
        closing = sequence.row(pos + 5, scene, 1)
        if (not explanation or explanation.before.strip() or explanation.after.strip()
                or not (tag := EXPLAINS_ENTRY.fullmatch(gap(explanation))) or not bare(terms)
                or not EXPLAINS_EXCHANGE_RATE.search(terms.words()) or not closing or closing.after.strip()
                or not IS_ENOUGH.search(closing.words())
                or not (reaction := CONSIDERS_FUNDS.fullmatch(closing.before))
                or not (transfer := PASSES_TRADING_FUNDS.fullmatch(sequence.text(pos + 2) or ''))):
            continue
        actor = person(sequence, scene, funds)
        listener = person(sequence, scene, ESTIMATES_AMOUNT.search(sequence.text(pos + 4) or ''))
        ending = WORRIES_ABOUT_PREPARATION.match(sequence.text(pos + 6) or '')
        if (not actor or not listener or listener == actor or not ending
                or person(sequence, scene, ending) != actor
                or person(sequence, scene, {'name': ending['listener']}) != listener):
            continue
        cues = (funds, briefing, indirect, handoff, tag, transfer, reaction)
        pronouns = {cue['actor'].casefold() for cue in cues}
        other = briefing['other'] or briefing['recipient']
        if (len(pronouns) == 1 and compatible(sequence.roles[actor], handoff['actor'])
                and other == handoff['other'] and transfer['other'] == {'him': 'his', 'her': 'her'}[other]
                and (proof := sequence.proof(pos - 3, pos + 6, scene, {actor, listener}, narrated_transitions=True))):
            yield assignments(actor, entry, explanation, terms, closing), proof, ()


AUCTION_REACTION = re.compile(
    rf'This was news to (?P<partner>{REPORT_NAME})\.[ \t]+(?P<name>{REPORT_NAME}) (?:stiffened|froze)\.')
QUERIES_AUCTION_WARNING = re.compile(r"(?:what(?:[’\x27]s| is) that supposed to|what does that)\b[^.!?]*[—–]", re.I)
RESUMES_ANNOUNCEMENTS = re.compile(r'(?:and )?(?:lastly|finally)[,.!]', re.I)
AUCTIONEER_CONTINUES = re.compile(rf'[ \t]*(?:continued|said) (?P<name>{REPORT_NAME})\.[ \t]*')
REASSURES_AUCTION_PARTNER = re.compile(
    rf'(?P<name>{REPORT_NAME}) was still [^.!?—–]{{8,125}}[—–](?P<partner>{REPORT_NAME}) '
    r'reached out, held (?:her|his) hand\.[ \t]*')
REFLECTS_ON_ANNOUNCEMENT = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:wasn[’\x27]t|was not) sure what to make of (?:it|any of it)\.")
REGAINS_FOCUS = re.compile(
    rf'(?P<name>{REPORT_NAME}) hesitated\.[ \t]+(?:He|She) met (?:his|her) eyes\.[ \t]+'
    r'(?:He|She) felt (?:him|her) settle(?: a little)?\.[ \t]+(?:He|She) nodded, took a deep breath\.[ \t]*')
TURNS_TOWARD_PODIUM = re.compile(r'(?:He|She) turned (?:toward|towards|to) the podium\.')


def questions_the_auction_warning(sequence, pos, scene, reaction):
    announcement, continuation = sequence.row(pos - 2, scene, 1), sequence.row(pos + 1, scene, 2)
    action = AUCTION_REACTION.fullmatch(sequence.text(pos - 1) or '')
    tag = REPORT.fullmatch(gap(reaction))
    if (not announcement or not continuation or not action or not tag
            or reaction.before.strip() or reaction.after.strip() or not QUERIES_AUCTION_WARNING.fullmatch(reaction.words())
            or not RESUMES_ANNOUNCEMENTS.fullmatch(continuation.words(0))):
        return
    repeated = reaction.words(0).strip("‘’'\x22“”?,.! ")
    if len(repeated) < 15 or repeated.casefold() not in announcement.words().casefold():
        return
    actor = person(sequence, scene, action)
    partner = person(sequence, scene, {'name': action['partner']})
    host = person(sequence, scene, AUCTIONEER_CONTINUES.fullmatch(gap(continuation)))
    if (actor and partner and host and len({actor, partner, host}) == 3
            and compatible(sequence.roles[actor], tag['actor'].casefold())
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {actor, partner, host}))):
        yield assignments(actor, reaction), proof, ()


def echoes_auction_partners_focus(sequence, pos, scene, acknowledgment):
    encouragement = sequence.row(pos - 2, scene, 2)
    steadies = encouragement and REASSURES_AUCTION_PARTNER.fullmatch(encouragement.before)
    resumes = REGAINS_FOCUS.fullmatch(acknowledgment.before)
    if (not steadies or not resumes or not (tag := REPORT.fullmatch(acknowledgment.after))
            or acknowledgment.words() != encouragement.words(0) or not TURNS_TOWARD_PODIUM.match(sequence.text(pos + 1) or '')):
        return
    actor = person(sequence, scene, resumes)
    partner = person(sequence, scene, {'name': steadies['partner']})
    if (actor and partner and actor != partner and actor == person(sequence, scene, steadies)
            and partner == person(sequence, scene, REFLECTS_ON_ANNOUNCEMENT.match(sequence.text(pos - 1) or ''))
            and compatible(sequence.roles[actor], tag['actor'].casefold())
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {actor, partner}))):
        yield assignments(actor, acknowledgment), proof, ()


def witnessed_auction_partner_replies(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 2)) and QUERIES_AUCTION_WARNING.fullmatch(row.words()):
            yield from questions_the_auction_warning(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 1)) and REGAINS_FOCUS.fullmatch(row.before):
            yield from echoes_auction_partners_focus(sequence, pos, scene, row)


NUMBERED_BID = re.compile(r'[0-9][0-9,]*(?: credits?)?[,.!]', re.I)
NUMBERED_BOOTH_TAG = re.compile(r'[ \t]*said [Bb]ooth (?P<number>\d+)(?: [a-z]+ly)?\.[ \t]*')
VOICE_FROM_BOOTH = re.compile(
    r'[ \t]*came the (?:deep |low |familiar )?voice from [Bb]ooth (?P<number>\d+)'
    r'(?:, but it sounded [a-z ]{2,35})?\.[ \t]*')
NAMES_BOOTH_WINNER = re.compile(r'\b(?:from|to the party in) booth (?P<number>\d+)\b', re.I)
COMPLETES_ANOTHER_SALE = re.compile(r'\bonce again to the party in booth\b', re.I)
AUCTIONEER_CLOSES_SALE = re.compile(
    rf'[ \t]*(?:said|cried|called) (?P<title>Auctioneer )?(?P<name>{REPORT_NAME})\.[ \t]*')
CAT_EARED_BIDDER = re.compile(r'[ \t]*the (?:boy|lad) with the cat ears\.[ \t]*')
CAT_BOY_BID = re.compile(r'[ \t]*said the cat-boy\.[ \t]*')
WITHDRAWS_BID = re.compile(r'The boy gave them a look\b[^.!?]{3,70}\.[ \t]+But he cut off his bid\.')


def numbered_booth_seller(sequence, start, stop, *, repeat=False):
    for pos in range(start, min(stop, len(sequence.blocks))):
        quotes = sequence.turns.get(pos, ())
        if len(quotes) != 2:
            continue
        row = sequence.row(pos, quotes[0]['scene'], 2)
        if not row or not (host := AUCTIONEER_CLOSES_SALE.fullmatch(gap(row))):
            continue
        if repeat:
            winner = NAMES_BOOTH_WINNER.search(row.words())
            if winner and row.words(0).casefold() == 'sold!' and COMPLETES_ANOTHER_SALE.match(row.words()):
                return row, normalize_name(host['name']), winner['number']
        elif host['title'] and (winner := NAMES_BOOTH_WINNER.search(row.words(0))):
            if re.search(r'\bsold!', row.words(), re.I):
                return row, normalize_name(host['name']), winner['number']


def reprises_numbered_booth_bid(sequence, pos, scene, row, number):
    for start in range(pos - 1, max(-1, pos - 90), -1):
        quotes = sequence.turns.get(start, ())
        if len(quotes) != 1:
            continue
        original = sequence.row(start, quotes[0]['scene'], 1)
        if not original or not (report := NUMBERED_BOOTH_TAG.fullmatch(original.after)):
            continue
        owner = explicit_owner(original)
        if (not owner or report['number'] != number or not NUMBERED_BID.fullmatch(original.words())
                or normalize_name(sequence.roles[owner]['label']) not in ('booth', f'booth {number}')):
            continue
        witnesses = (original.block, row.block)
        if quotes[0]['scene'] != scene:
            sold = numbered_booth_seller(sequence, start + 1, pos)
            repeated = numbered_booth_seller(sequence, pos + 1, pos + 12, repeat=True)
            if not sold or not repeated or sold[1:] != repeated[1:]:
                return
            witnesses = (original.block, sold[0].block, row.block, repeated[0].block)
        if proof := _uninterrupted_proof(witnesses, sequence.manual, dialogue_parts=sequence.positions):
            yield assignments(owner, row), proof, ()
        return


def recognizes_cat_eared_bidder(sequence, pos, scene, row):
    credited = sequence.row(pos + 4, scene, 1)
    opponent = sequence.row(pos + 3, scene, 1)
    speaker, rival = explicit_owner(credited), explicit_owner(opponent)
    if (speaker and rival and speaker != rival and not row.before.strip()
            and normalize_name(sequence.roles[speaker]['label']) == 'the cat-boy'
            and CAT_BOY_BID.fullmatch(credited.after) and NUMBERED_BID.fullmatch(credited.words())
            and all(bare(bid := sequence.row(pos + offset, scene, 1)) and NUMBERED_BID.fullmatch(bid.words())
                    for offset in (1, 2))
            and WITHDRAWS_BID.fullmatch(sequence.text(pos + 6) or '')
            and (proof := sequence.proof(pos, pos + 6, scene, {speaker, rival}, narrated_transitions=True))):
        yield assignments(speaker, row), proof, ()


def witnessed_anonymous_auction_bidders(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if not (row := sequence.row(pos, scene, 1)) or not NUMBERED_BID.fullmatch(row.words()):
            continue
        if (report := VOICE_FROM_BOOTH.fullmatch(row.after)) and row.before.strip() in ('', 'Then—', 'Then–'):
            yield from reprises_numbered_booth_bid(sequence, pos, scene, row, report['number'])
        elif CAT_EARED_BIDDER.fullmatch(row.after):
            yield from recognizes_cat_eared_bidder(sequence, pos, scene, row)
