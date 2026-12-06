"""Identify the visitor, recipient, and companion in a witnessed offer."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_bargaining import participant
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_reactions import gap
from .dialogue_self_report import ranked_invocation_owner


INTRODUCES_SELF = re.compile(rf"(?:the name[’\x27]s|my name is) (?P<name>{REPORT_NAME})[.,!]", re.I)
NAMED_REPORT = re.compile(rf'[ \t]*(?:said|asked|replied) (?P<name>{REPORT_NAME})(?=[,. !?]|$)')
CONTINUES = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) continued\.[ \t]*')
TWINKLES = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME})[’\x27]s eyes twinkled[,.]')
PURPOSE = re.compile(r'\bI[’\x27]ve been taking a tour\b', re.I)
FORMER_NAME = re.compile(rf'\bbefore I was (?P<name>{REPORT_NAME})\b', re.I)
GRINS_AND_CONTINUES = re.compile(r'He gave a [^.!?]{3,35} grin and carried on\.[ \t]*')
TALENT = re.compile(r'\b(?:spotting|recognizing|identifying) potential\b', re.I)
HEARD_DIFFERENT = re.compile(r"we[’\x27]ve heard different[.!]", re.I)
JERKS_UP = re.compile(rf'(?P<name>{REPORT_NAME}) (?:jerked|started|looked) up\.[ \t]*')
HEARD_OLD_NEWS = re.compile(r"then you[’\x27]ve heard old news[.!]", re.I)
SKEPTICAL_PAIR = re.compile(
    rf'(?:Both )?(?P<buyer>{REPORT_NAME}) and (?P<companion>{REPORT_NAME}) were looking '
    r'(?:suspiciously|skeptically) at him\b[^.!?]{0,65}\.[ \t]+He held up his (?:palms|hands)\.')
VERIFY_WARNING = re.compile(r"(?:look, )?believe me or don[’\x27]t[.!]", re.I)
FRIEND_ECHO = re.compile(r'friend, huh[,.!?]', re.I)
PRODUCES_GIFT = re.compile(
    r'He reached into (?:a|another|his) [a-z ]{3,30} pocket, pulled out (?:a|another|his) '
    r'[a-z ]{3,40}, and tapped it\.[ \t]+Out came (?:a|another) [a-z ]{3,25}[—–,.]')
INTRODUCES_GIFT = re.compile(r'now this[,.!]', re.I)
REGRETS_GIVING = re.compile(r"\bI[’\x27]m (?:frankly )?loath to give up\b", re.I)
PRONOUN_GIFT_TAG = re.compile(r'[ \t]*he said(?: [a-z]+ly)?[,.][ \t]*')
SHOWS_GIFT = re.compile(rf'He (?:waggled|waved|held up) it in (?P<name>{REPORT_NAME})[’\x27]s face\.[ \t]*')
SNAPS = re.compile(r'[ \t]*He snapped his fingers\.[ \t]*')
PAUSES_AND_SMILES = re.compile(r'He paused\.[ \t]+That [a-z -]{2,24} smile came back\.[ \t]*')
SETS_PRICE = re.compile(r"\bI can[’\x27]t just give (?:it |this |that )?out for free\b", re.I)
ASKS_PRICE = re.compile(r'what do you want\?', re.I)
PERCENTAGE = re.compile(r'\b\d+(?:\.\d+)?% stake\b', re.I)
SHOWS_PEN = re.compile(r'He whipped a [a-z -]{2,33} (?:pen|quill) out of nowhere\.[ \t]*')
ASKS_FOR_DECISION = re.compile(r'so what do you say\?', re.I)
SIGNING_QUESTION = re.compile(r'you want me to sign something\?', re.I)
DISCUSS_PRIVATELY = re.compile(r"(?:let (?:us|me)|let[’\x27]s) talk about this[,.!]", re.I)
STANDS_ASIDE = re.compile(r"I[’\x27]ll go stand by\b", re.I)
VISITOR_DEPARTS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:walked|stepped|moved) away\b')
DOUBTS = re.compile(r"I don[’\x27]t trust (?:him|her)[.!]", re.I)
NOSE_WRINKLE = re.compile(r'[ \t]*She wrinkled her nose\.[ \t]*')
AGREES = re.compile(r'agreed[,.!]', re.I)
THINKS_ABOUT_PRICE = re.compile(rf'(?P<name>{REPORT_NAME}) got the feeling\b[^.!?]{{5,115}}\bsigned a contract\b')
RETURNS = re.compile(rf'When (?P<name>{REPORT_NAME}) came back,')
REFUSES = re.compile(r'we decline your offer[.!]', re.I)
SMILES_AT_REFUSAL = re.compile(
    rf'But (?P<name>{REPORT_NAME}) seemed to take no offense\.[ \t]+He just smiled\.[ \t]*')
LEAVES_GIFTS = re.compile(r'\bdo keep the gifts\b', re.I)
CALLS_AFTER = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) piped up\.[ \t]*')
ASKS_ABOUT_GIFTS = re.compile(r"where[’\x27]d you get all these treasures\?", re.I)
ANSWERS_WITH_SMILE = re.compile(rf'(?P<name>{REPORT_NAME}) just smiled\.[ \t]*')


def named_report(sequence, scene, row):
    if row:
        report = gap(row) if len(row.quotes) > 1 else row.after
        return participant(sequence, scene, NAMED_REPORT.match(report))


def introduces_an_offer(sequence, pos, scene, introduction):
    introduced = INTRODUCES_SELF.fullmatch(introduction.words(0))
    visitor = participant(sequence, scene, introduced)
    inquiry, purpose, followup = (sequence.row(pos + i, scene, 1) for i in (1, 2, 3))
    resume = sequence.row(pos + 4, scene, 2)
    continuation = sequence.row(pos + 6, scene, 1)
    buyer, companion = (named_report(sequence, scene, row) for row in (inquiry, followup))
    full_name = FORMER_NAME.search(resume.words()) if resume else None
    if (not all((visitor, buyer, companion)) or len({visitor, buyer, companion}) != 3 or not bare(purpose)
            or not PURPOSE.match(purpose.words()) or not resume or not continuation
            or participant(sequence, scene, TWINKLES.match(gap(resume))) != visitor
            or not full_name or ranked_invocation_owner(full_name['name'], introduced['name'], sequence.names(scene)) != visitor
            or not GRINS_AND_CONTINUES.fullmatch(continuation.before) or not TALENT.search(continuation.words())):
        return
    if proof := sequence.proof(pos, pos + 6, scene, {visitor, buyer, companion}):
        yield assignments(visitor, purpose, resume, continuation), proof, ()


def defends_the_warning(sequence, pos, scene, disbelief):
    offered = sequence.row(pos - 1, scene, 2)
    rebuttal, verifies, echo = (sequence.row(pos + i, scene, 1) for i in (1, 3, 4))
    group = SKEPTICAL_PAIR.fullmatch(sequence.text(pos + 2) or '')
    if (not group or not bare(rebuttal) or not HEARD_OLD_NEWS.match(rebuttal.words())
            or not bare(verifies) or not VERIFY_WARNING.match(verifies.words()) or not echo
            or not FRIEND_ECHO.fullmatch(echo.words())):
        return
    names = sequence.names(scene)
    visitor = named_report(sequence, scene, offered)
    buyer = participant(sequence, scene, JERKS_UP.fullmatch(disbelief.before))
    companion = names.get(group['companion'])
    if (visitor and buyer and companion and len({visitor, buyer, companion}) == 3
            and names.get(group['buyer']) == buyer == named_report(sequence, scene, echo)
            and (proof := sequence.proof(pos - 1, pos + 4, scene, {visitor, buyer, companion}))):
        yield [(disbelief.quotes[0], buyer), *assignments(visitor, rebuttal, verifies)], proof, ()


def states_the_terms(sequence, pos, scene, display):
    earlier = sequence.row(pos - 2, scene, 2)
    shows = sequence.row(pos + 1, scene, 2)
    condition, question, price, decision, signing = (sequence.row(pos + i, scene, 1) for i in range(2, 7))
    if (not all((earlier, shows, condition, question, price, decision, signing))
            or not PRODUCES_GIFT.match(sequence.text(pos - 1) or '') or not PRONOUN_GIFT_TAG.fullmatch(gap(display))
            or not REGRETS_GIVING.search(display.words()) or not SNAPS.fullmatch(gap(shows))
            or not PAUSES_AND_SMILES.fullmatch(condition.before) or not SETS_PRICE.search(condition.words())
            or not ASKS_PRICE.fullmatch(question.words()) or not bare(price) or not PERCENTAGE.search(price.words())
            or not SHOWS_PEN.fullmatch(decision.before) or not ASKS_FOR_DECISION.fullmatch(decision.words())
            or not SIGNING_QUESTION.fullmatch(signing.words())):
        return
    seller = participant(sequence, scene, CONTINUES.fullmatch(gap(earlier)))
    buyer = participant(sequence, scene, SHOWS_GIFT.fullmatch(shows.before))
    if (seller and buyer and seller != buyer and buyer == named_report(sequence, scene, question)
            and (start := _uninterrupted_proof(sequence.blocks[pos - 2:pos], sequence.manual))
            and (proof := sequence.proof(pos, pos + 6, scene, {seller, buyer}))):
        yield assignments(seller, display, shows, condition, price, decision), start + proof, ()


def steps_aside(sequence, pos, scene, departure):
    request, doubt, objection, agreement = (
        sequence.row(pos + i, scene, count) for i, count in ((-1, 1), (1, 1), (2, 3), (3, 1)))
    if (not all((request, doubt, objection, agreement)) or not DISCUSS_PRIVATELY.fullmatch(request.words())
            or not DOUBTS.fullmatch(doubt.words()) or not AGREES.fullmatch(agreement.words())
            or not NOSE_WRINKLE.fullmatch(objection.text, objection.parts[1]['end'], objection.parts[2]['start'])):
        return
    seller = participant(sequence, scene, VISITOR_DEPARTS.match(departure.after))
    buyer = participant(sequence, scene, THINKS_ABOUT_PRICE.match(sequence.text(pos + 5) or ''))
    companion = named_report(sequence, scene, objection)
    if (seller and buyer and companion and len({seller, buyer, companion}) == 3
            and (proof := sequence.proof(pos - 1, pos + 3, scene, {seller, buyer, companion}))
            and (thought := sequence.proof(pos + 5, pos + 5, scene, {buyer}))):
        yield [(departure.quotes[0], seller), (objection.quotes[2], companion),
               (agreement.quotes[0], buyer)], proof + thought, ()


def accepts_refusal(sequence, pos, scene, farewell):
    refusal = sequence.row(pos - 2, scene, 2)
    called = sequence.row(pos + 2, scene, 2)
    answer = sequence.row(pos + 3, scene, 1)
    if (not refusal or not REFUSES.fullmatch(refusal.words()) or not called or not answer
            or not ASKS_ABOUT_GIFTS.fullmatch(called.words())):
        return
    seller = participant(sequence, scene, SMILES_AT_REFUSAL.fullmatch(farewell.before))
    companion = participant(sequence, scene, CALLS_AFTER.fullmatch(gap(called)))
    if (seller and companion and seller != companion and companion == named_report(sequence, scene, refusal)
            and seller == participant(sequence, scene, RETURNS.match(refusal.before))
            and seller == participant(sequence, scene, ANSWERS_WITH_SMILE.fullmatch(answer.before))
            and (before := _uninterrupted_proof((refusal.block,), sequence.manual))
            and (proof := sequence.proof(pos, pos + 3, scene, {seller, companion}))):
        yield [*assignments(seller, farewell, answer), (called.quotes[0], companion)], before + proof, ()


def witnessed_offers(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 2)):
            if INTRODUCES_SELF.fullmatch(row.words(0)):
                yield from introduces_an_offer(sequence, pos, scene, row)
            elif INTRODUCES_GIFT.fullmatch(row.words(0)):
                yield from states_the_terms(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 1)):
            if HEARD_DIFFERENT.fullmatch(row.words()):
                yield from defends_the_warning(sequence, pos, scene, row)
            elif STANDS_ASIDE.search(row.words()):
                yield from steps_aside(sequence, pos, scene, row)
            elif LEAVES_GIFTS.search(row.words()):
                yield from accepts_refusal(sequence, pos, scene, row)
