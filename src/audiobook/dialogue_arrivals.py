"""Identify the parties in a cautionary exchange and its interrupted arrival."""

import re

from .cast_sequence import REPORT, assignments, bare
from .core import digest
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners, addressed_role, compatible
from .dialogue_identity import PERSON_TOKEN, address, normalize_name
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


CALLS_QUIETLY = re.compile(r'(?:psst|hey)[.!][ \t]+[^.!?]{2,65}\?', re.I)
TURNS_TOWARD_GREETER = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) turned (?:and saw|to (?:find|see)) '
    r'(?:a|an) [^.!?]{3,85}waving at (?:him|her)\.')
FAN_ASIDE = re.compile(r'\bmeeting (someone|somebody) like this\b', re.I)
SHY_GREETING = re.compile(r'(?:hi|hello)[,.!]', re.I)
TRIES_AGAIN = re.compile(
    r'[ \t]*(?P<subject>he|she) said\.[ \t]+(?:His|Her) voice cracked(?: a little)?\.[ \t]+'
    r'(?P=subject) cleared (?:his|her) throat(?:,| and) tried again\.[ \t]*', re.I)
INTRODUCES_AS_FAN = re.compile(
    rf"(?i:I['’]m|I am) (?P<name>{REPORT_NAME})[—–][ \t]*"
    r"(?i:I['’]m|I am) (?:a|an) (?:[a-z]+ )?fan[.!]")
SWALLOWS = re.compile(rf'(?P<name>{REPORT_NAME}) (?:swallowed|hesitated)\.[ \t]*')
ASKS_ABOUT_PLANS = re.compile(r"\bcan I ask what\b[^.!?]{1,85}\?", re.I)
EXCITED = re.compile(rf'(?:Suddenly )?(?P<name>{REPORT_NAME}) (?:was excited|lit up|brightened)\.[ \t]*')
ASKS_TO_TELL_FRIENDS = re.compile(r'can I (?:let my friends know|tell my friends)\?', re.I)
LEAVES_TO_TELL_FRIENDS = re.compile(
    rf'(?P<listener>{REPORT_NAME}) (?:shrugged|nodded)\.[ \t]+'
    rf'(?P<name>{REPORT_NAME}) (?:ran|hurried|rushed) off\b')


def introduced_fan(sequence, pos, scene, row):
    call = sequence.row(pos - 1, scene, 1)
    self_name = INTRODUCES_AS_FAN.fullmatch(row.words())
    if (not call or not SHY_GREETING.fullmatch(row.words(0)) or not self_name
            or not TRIES_AGAIN.fullmatch(gap(row)) or not CALLS_QUIETLY.fullmatch(call.words())):
        return
    actor = person(sequence, scene, self_name)
    listener = person(sequence, scene, TURNS_TOWARD_GREETER.match(call.after))
    confirmation = sequence.row(pos + 2, scene, 2)
    aside = sequence.row(pos + 1, scene, 1)
    if not actor or not listener or actor == listener or actor != explicit_owner(confirmation) or not aside:
        return
    participants = {actor, listener}
    description = FAN_ASIDE.search(aside.after)
    ordinary_reference = (description[1].casefold(),) if description else ()
    if ((opening := sequence.proof(pos - 1, pos, scene, participants))
            and (bridge := sequence.proof(pos + 1, pos + 1, scene, participants,
                                          nonparticipants=ordinary_reference))
            and (ending := sequence.proof(pos + 2, pos + 2, scene, participants))):
        yield assignments(actor, call, row), [*opening, *bridge, *ending], set()


def fan_follows_up(sequence, pos, scene, question):
    surprise, request = (sequence.row(pos + offset, scene, count) for offset, count in ((2, 2), (4, 1)))
    outcome = sequence.text(pos + 5) or ''
    departure = LEAVES_TO_TELL_FRIENDS.match(outcome)
    if not request or not departure or not ASKS_TO_TELL_FRIENDS.match(request.words()):
        return
    actor = person(sequence, scene, SWALLOWS.fullmatch(question.before))
    listener = person(sequence, scene, {'name': departure['listener']})
    block = sequence.blocks[pos + 5]
    if (actor and listener and actor != listener and actor == explicit_owner(surprise)
            and actor == person(sequence, scene, EXCITED.fullmatch(request.before))
            and actor == person(sequence, scene, departure)
            and sequence.scenes.get(block.id) == scene
            and (proof := sequence.proof(pos, pos + 4, scene, {actor, listener}))):
        proof.append({'block': block.id, 'start': 0, 'end': departure.end(),
                      'visible_sha256': digest(outcome[:departure.end()].encode())})
        yield assignments(actor, question, request), proof, set()


def witnessed_fan_introductions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 2 and (row := sequence.row(pos, scene, 2)) and INTRODUCES_AS_FAN.fullmatch(row.words()):
            yield from introduced_fan(sequence, pos, scene, row)
        elif len(group) == 1 and (row := sequence.row(pos, scene, 1)) and ASKS_ABOUT_PLANS.search(row.words()):
            yield from fan_follows_up(sequence, pos, scene, row)


ASSESSOR_GESTURE = re.compile(
    rf'(?:And )?(?P<name>{REPORT_NAME}) held up (?:his|her) hands\b')
GLANCES_AT_CANDIDATE = re.compile(
    rf'(?:He|She) paused, then gave (?P<name>{REPORT_NAME}) (?:a little |a brief )?(?:side-eye|glance)\.')
FAMILY_RELATION = re.compile(r"\byou(?:['’]re| are) related\b|\b(?:cousin|brother|sister) of yours\?", re.I)
STIFFENS = re.compile(rf'(?P<name>{REPORT_NAME}) stiffened\.[ \t]*')
OFFER_OF_ASSESSMENT = re.compile(
    r"\bhow(?:['’]d| would) you like to know how you (?:measure up|compare|stack up)\?", re.I)
RELUCTANT_AGREEMENT = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:knew|suspected) (?:he|she) was being baited\.[ \t]+Even so[—–][ \t]*')
HANDS_OVER_TEST = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) handed (?:him|her) the \w+ \w+\b')
COUNTS_ABILITIES = re.compile(r"\bhow many [a-z][a-z ]{1,30} do you have(?: again)?\?", re.I)
LOOKS_CURIOUSLY = re.compile(rf'(?:He|She) gave (?P<name>{REPORT_NAME}) a curious look\.[ \t]*')
UNSURE_NUMBER = re.compile(rf"(?P<name>{REPORT_NAME}) wasn['’]t even sure\.[ \t]*")
SAYS_A_NUMBER = re.compile(r'(?:[0-9]{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\?', re.I)
KINSHIP_REPLY = re.compile(r'(?:brother|sister|cousin)[.!?,]', re.I)
SURPRISED_EMPHASIS = re.compile(r"(?:I['’]ll be damned|well, well|what do you know)[!.?]", re.I)
BRIGHTENS_AT_REPLY = re.compile(
    rf'[ \t]*There was a new light in (?:his|her) eyes as (?:he|she) looked at (?P<name>{REPORT_NAME}) again\.[ \t]*')
RESUMES_OFFER = re.compile(rf'(?P<name>{REPORT_NAME}) rubbed (?:his|her) hands\b')
NEGOTIATION_HAND_GESTURE = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) raised a finger\b[^.!?]{{0,70}}\.[ \t]*')
RESETS_AS_INVESTMENT = re.compile(r"\bit(?:['’]s| is) an investment\b", re.I)
RETURNS_INVESTMENT = re.compile(r"\byou['’]ll pay me back\b|\byou will pay me back\b", re.I)
SNAPS_AND_LEAVES = re.compile(
    r'(?:He|She) snapped (?:his|her) fingers, and\b[^.!?]{10,95}\b(?:opened up|appeared) behind (?:him|her)\.'
    r'[ \t]+[^.!?]{0,75}\b(?:stepped|walked) (?:on )?through\b', re.I)


def offers_an_assessment(sequence, pos, scene, consent):
    previous, relation, reply, offer, handoff = (
        sequence.row(pos + offset, scene, 1) for offset in (-4, -3, -2, -1, 1))
    candidate = person(sequence, scene, RELUCTANT_AGREEMENT.fullmatch(consent.before))
    if (not candidate or not previous or not relation or not reply or not bare(offer) or not handoff
            or not KINSHIP_REPLY.fullmatch(reply.words()) or not FAMILY_RELATION.search(relation.words())
            or not OFFER_OF_ASSESSMENT.search(offer.words())):
        return
    assessor = person(sequence, scene, ASSESSOR_GESTURE.match(previous.before))
    if (assessor and assessor != candidate and assessor == person(sequence, scene, HANDS_OVER_TEST.match(handoff.after))
            and candidate == person(sequence, scene, GLANCES_AT_CANDIDATE.match(relation.before))
            and candidate == person(sequence, scene, STIFFENS.fullmatch(reply.before))
            and (proof := sequence.proof(pos - 4, pos + 1, scene, {assessor, candidate}))):
        yield [*assignments(assessor, relation), *assignments(candidate, consent)], proof, set()


def reacts_to_assessment_count(sequence, pos, scene, answer):
    opening, question, reaction, resume = (
        sequence.row(pos + offset, scene, count) for offset, count in ((-2, 2), (-1, 1), (1, 2), (3, 1)))
    assessor = explicit_owner(opening)
    candidate = person(sequence, scene, UNSURE_NUMBER.fullmatch(answer.before))
    if (not assessor or not candidate or assessor == candidate or not question or not reaction or not resume
            or not COUNTS_ABILITIES.search(question.words()) or not SURPRISED_EMPHASIS.search(reaction.words())
            or candidate != person(sequence, scene, LOOKS_CURIOUSLY.fullmatch(question.before))
            or candidate != person(sequence, scene, BRIGHTENS_AT_REPLY.fullmatch(gap(reaction)))
            or assessor != person(sequence, scene, RESUMES_OFFER.match(resume.before))):
        return
    if proof := sequence.proof(pos - 2, pos + 3, scene, {assessor, candidate}):
        yield [*assignments(candidate, answer), (reaction.quotes[1], assessor)], proof, set()


def closes_the_investment_offer(sequence, pos, scene, closing):
    counterparty, investment, first_silence, explanation, next_silence = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((-5, 1), (-4, 2), (-3, 1), (-2, 1), (-1, 1)))
    investor = (person(sequence, scene, NEGOTIATION_HAND_GESTURE.fullmatch(gap(investment)))
                if investment else None)
    listener = explicit_owner(counterparty)
    if (investor and listener and investor != listener
            and RESETS_AS_INVESTMENT.search(investment.words()) and bare(explanation)
            and all(bare(row) and row.words() in ('…', '...') for row in (first_silence, next_silence))
            and SNAPS_AND_LEAVES.match(sequence.text(pos + 1) or '')
            and (proof := sequence.proof(pos - 5, pos + 1, scene, {investor, listener}))):
        yield assignments(investor, closing), proof, set()


def witnessed_assessment_exchanges(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) != 1 or not (row := sequence.row(pos, scene, 1)):
            continue
        if row.words().casefold() in ('fine.', 'all right.'):
            yield from offers_an_assessment(sequence, pos, scene, row)
        elif SAYS_A_NUMBER.fullmatch(row.words()):
            yield from reacts_to_assessment_count(sequence, pos, scene, row)
        elif bare(row) and RETURNS_INVESTMENT.search(row.words()):
            yield from closes_the_investment_offer(sequence, pos, scene, row)


ASKS_DURATION = re.compile(r'how long does (?:a|one|each) (?:run|session|trial) take\?', re.I)
CUTS_SHORT = re.compile(r'can I (?:cut (?:a|the) (?:run|session|trial) short|end (?:it|the session) early)\?', re.I)
SHORT_ON_TIME = re.compile(rf"(?P<name>{REPORT_NAME}) (?:did not|didn['’]t) have that long\.")
ATTENDANT_SURPRISED = re.compile(r'The (operator|attendant|clerk) blinked, surprised\.')
TIME_LIMIT_REQUEST = re.compile(r'\bdid you have a time limit in mind\?', re.I)
LIMIT_INSTRUCTION = re.compile(r'\b(?:pull me out|end it|stop the run) after\b', re.I)
INITIATES_RUN = re.compile(r"understood[.!][ \t]+I['’]ll (?:fire up|start|activate) (?:the|your)\b", re.I)
OPERATES_DEVICE = re.compile(
    r'A (?:staff|rod|wand) appeared in (?:her|his) (?:gloved )?hands\.[ \t]+'
    r'(?:She|He) closed (?:her|his) eyes and held it out\.')


def asks_about_time_limit(sequence, pos, scene, duration):
    cutoff, reaction, accepts, asks, limit, starts = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((3, 1), (4, 1), (6, 1), (7, 2), (8, 1), (9, 1)))
    if (not bare(cutoff) or not CUTS_SHORT.fullmatch(cutoff.words()) or not reaction
            or not asks or not TIME_LIMIT_REQUEST.search(asks.words()) or not limit
            or not LIMIT_INSTRUCTION.search(limit.words()) or not bare(starts) or not INITIATES_RUN.match(starts.words())
            or not OPERATES_DEVICE.match(sequence.text(pos + 10) or '')):
        return
    listener = explicit_owner(accepts)
    operator = explicit_owner(asks)
    confirmation = SHORT_ON_TIME.match(sequence.text(pos + 2) or '')
    attendant = ATTENDANT_SURPRISED.match(reaction.before)
    if (not operator or not listener or operator == listener or not attendant
            or normalize_name(sequence.roles[operator]['label']) != 'the ' + attendant[1]
            or listener != person(sequence, scene, confirmation)):
        return
    if proof := sequence.proof(pos, pos + 10, scene, {operator, listener}):
        yield [*assignments(listener, duration, cutoff), *assignments(operator, starts)], proof, set()


def witnessed_timing_questions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 1 and (row := sequence.row(pos, scene, 1)) and ASKS_DURATION.fullmatch(row.words()):
            yield from asks_about_time_limit(sequence, pos, scene, row)


CONCEDES_SPECULATION = re.compile(r"\bI(?:['’]m| am) just speculating\b", re.I)
THINKS_UNSURE = re.compile(rf"(?P<name>{REPORT_NAME}) wasn['’]t really sure what to think\.")
SPEAKS_AND_GETS_NOD = re.compile(r'He told her so, and she nodded\.[ \t]*$')
REASSURES_WITH_GESTURE = re.compile(r'[ \t]*she said and took a deep breath\b[^.!?]{2,85}\.[ \t]*')
NAMED_CONTINUATION = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:went on|continued)\.[ \t]*')
WILL_RETURN = re.compile(r"we(?:['’]ll| will) be back (?:soon|in a few (?:hours|minutes))[.!]", re.I)
WAIT_HERE = re.compile(r'(?:stay|wait) here[,.!]', re.I)
TELLS_CAPTAIN = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) told the (?:Captain|captain), who nodded\.[ \t]*')
RECOGNIZES_ORDER = re.compile(r'(?:y[-–])?yes[,]? sir[.!]', re.I)
DEPARTS_WITH_PARTNER = re.compile(rf'(?:He|She) and (?P<name>{REPORT_NAME}) set off\.')
FIRST_GREETING = re.compile(
    rf'(?P<name>{REPORT_NAME})![ \t]+(?:It[’\x27]s|It is) (?:so )?(?:good|nice) to see you again[.!]')
WORE_IT_BEFORE = re.compile(r'\bwas wearing (?:his|her) favorite\b[^.!?]{3,65}\bshirt\b')
STOPS_TO_SPEAK = re.compile(r'when (?:she|he) stopped and said,[ \t]*$')
SMILES_AT_GREETING = re.compile(r'[ \t]*(?:She|He) gave (?:him|her) a (?:soft |warm )?smile\.[ \t]*')
MENTIONS_SHIRT = re.compile(r'\byou (?:really )?like that shirt\b', re.I)
BLUSHES_NAMED = re.compile(rf'(?P<name>{REPORT_NAME}) blushed\.')
ENTERS_AND_DRAWS_NOTICE = re.compile(r'came into a room, everyone paid attention\.')
NAMED_COMPANION = re.compile(rf'\bEveryone knew (?P<name>{REPORT_NAME}) was with (?P<other>{REPORT_NAME})\.')
WONDERS_ABOUT_ATTENTION = re.compile(r'\bpay attention to (someone|somebody) like (?:him|her)\?')
TITLE_TO_CAPTAIN = re.compile(
    rf'[ \t]*the (?P<title>{REPORT_NAME}) (?:rumbled|said|called) to (?:Captain|captain) '
    rf'(?P<name>{REPORT_NAME})\.[ \t]*')
PARTNERS_OBSERVED = re.compile(
    rf'(?P<name>{REPORT_NAME}) and (?P<other>{REPORT_NAME}) just looked right together(?:, side by side)?\.')
OBSERVES_TITLED_ROOM = re.compile(rf'\bcoming out of the (?P<title>{REPORT_NAME})[’\x27]s room\b')
ON_PARTNERS_ARM = re.compile(rf'\b(?:she|he) was on (?P<name>{REPORT_NAME})[’\x27]s arm\b')
NODS_TO_ORDER = re.compile(r'The (?:Captain|captain) snapped to attention[—–]')


def qualifies_speculation(sequence, pos, scene, response):
    prior = sequence.row(pos - 1, scene, 3)
    listener = person(sequence, scene, THINKS_UNSURE.match(response.before))
    if not prior or not listener or not SPEAKS_AND_GETS_NOD.search(response.before):
        return
    left, right, _ = prior.parts
    speaker = person(sequence, scene, NAMED_CONTINUATION.fullmatch(prior.text, left['end'], right['start']))
    if (speaker and speaker != listener and compatible(sequence.roles[speaker], 'she')
            and REASSURES_WITH_GESTURE.fullmatch(gap(response))
            and (proof := sequence.proof(pos - 1, pos, scene, {speaker, listener}))):
        yield assignments(speaker, response), proof, set()


def tells_captain_when_returning(sequence, pos, scene, return_time):
    instruction = sequence.row(pos - 1, scene, 2)
    companion = person(sequence, scene, DEPARTS_WITH_PARTNER.fullmatch(sequence.text(pos + 1) or ''))
    if not instruction or not companion or not WAIT_HERE.fullmatch(instruction.words(0)):
        return
    speaker = person(sequence, scene, TELLS_CAPTAIN.fullmatch(gap(instruction)))
    captain = sequence.owner(instruction)
    if (speaker and speaker != companion and RECOGNIZES_ORDER.fullmatch(instruction.words())
            and (proof := sequence.proof(pos - 1, pos + 1, scene, {speaker, companion, captain}))):
        yield assignments(speaker, return_time), proof, set()


def greets_remembered_deckhand(sequence, pos, scene, greeting):
    recalled = greeting.before
    name = FIRST_GREETING.match(greeting.words(0))
    blush = BLUSHES_NAMED.match(sequence.text(pos - 1) or '')
    observed = sequence.text(pos - 3) or ''
    enters = ENTERS_AND_DRAWS_NOTICE.search(observed)
    if (not name or not blush or name['name'] != blush['name'] or not enters or not WORE_IT_BEFORE.search(recalled)
            or not STOPS_TO_SPEAK.search(recalled) or not SMILES_AT_GREETING.fullmatch(gap(greeting))
            or not MENTIONS_SHIRT.search(greeting.words())):
        return
    speakers = {role for _, end, role in sequence.subjects(pos - 3, scene) if end <= enters.start()}
    relationship = NAMED_COMPANION.search(sequence.text(pos + 4) or '')
    confirmed = person(sequence, scene, relationship)
    if not confirmed or speakers != {confirmed} or not compatible(sequence.roles[confirmed], 'she'):
        return
    listener = person(sequence, scene, blush)
    partner = person(sequence, scene, {'name': relationship['other']})
    participants = {confirmed, listener, partner}
    aside = WONDERS_ABOUT_ATTENTION.search(sequence.text(pos - 1) or '')
    reference = (aside[1].casefold(),) if aside else ()
    if ((opening := sequence.proof(pos - 3, pos - 2, scene, participants))
            and (bridge := sequence.proof(pos - 1, pos - 1, scene, participants, nonparticipants=reference))
            and (ending := sequence.proof(pos, pos + 4, scene, participants))):
        yield assignments(confirmed, greeting), [*opening, *bridge, *ending], set()


def repeats_titled_departure_order(sequence, pos, scene, order):
    report = TITLE_TO_CAPTAIN.fullmatch(gap(order))
    if (not report or not NODS_TO_ORDER.match(sequence.text(pos + 1) or '')
            or any(sequence.turns.get(index) for index in range(pos - 5, pos))):
        return
    together = PARTNERS_OBSERVED.match(sequence.text(pos - 5) or '')
    glimpse = sequence.text(pos - 4) or ''
    cabin = OBSERVES_TITLED_ROOM.search(glimpse)
    partner = ON_PARTNERS_ARM.search(glimpse)
    if (not together or not cabin or not partner or cabin['title'] != report['title']
            or partner['name'].split()[0] != together['name']):
        return
    speaker = person(sequence, scene, together)
    companion = person(sequence, scene, {'name': together['other']})
    captain = person(sequence, scene, report)
    names = sequence.names(scene)
    title_roles = addressed_owners(report['title'], names) | addressed_owners('the ' + report['title'], names)
    if len(title_roles) > 1:
        return
    title = next(iter(title_roles), None)
    on_deck = {role for index in range(pos - 5, pos + 2) for _, _, role in sequence.subjects(index, scene)}
    if (speaker and companion and speaker != companion
            and (proof := sequence.proof(pos - 5, pos + 1, scene, {speaker, companion, captain, title} | on_deck))):
        replacements = {q['id'] for q in order.quotes if q.get('speaker') == title and title is not None}
        yield assignments(speaker, order), proof, replacements


def witnessed_launch_and_visit(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        row = sequence.row(pos, scene, len(group))
        if not row:
            continue
        if len(group) == 1 and bare(row) and WILL_RETURN.fullmatch(row.words()):
            yield from tells_captain_when_returning(sequence, pos, scene, row)
        elif len(group) == 2:
            if CONCEDES_SPECULATION.search(row.words()):
                yield from qualifies_speculation(sequence, pos, scene, row)
            elif FIRST_GREETING.match(row.words(0)):
                yield from greets_remembered_deckhand(sequence, pos, scene, row)
            elif WAIT_HERE.fullmatch(row.words(0)) and WILL_RETURN.fullmatch(row.words()):
                yield from repeats_titled_departure_order(sequence, pos, scene, row)


CAPTAIN_IN_ALARM = re.compile(
    rf'[ \t]*(?:croaked|cried|shouted) (?P<description>(?:a|an) [^.!?]{{3,65}}\bmustached\b[^.!?]{{3,70}})\.[ \t]+'
    rf'(?:He|She) was (?P<name>{REPORT_NAME}), the (?:Captain|captain) of the (?:defense|guard|watch)\b')
CAPTAIN_REPORTS = re.compile(
    rf'[ \t]*said (?P<name>{REPORT_NAME})(?: through gritted teeth)?\.[ \t]*')
ARRIVAL_ACKNOWLEDGMENT = re.compile(r'(?:thank heavens you came|thank goodness you came|you made it), sir[.!]', re.I)
RETURNS_TO_THANKS = re.compile(
    r'[ \t]*(?:he|she) (?:croaked|said|gasped)\.[ \t]+(?:He|She) was stammering(?: a little)?\.[ \t]*')
DEFENDER_APPROACHES = re.compile(
    r'A [^.!?]{2,80}\bmustached (?:man|woman)\b[^.!?]{3,110}'
    r'\b(?:strode|walked|stepped|hurried) up to them\.')
RELIEVED_SMILE = re.compile(r'The (?:man|woman) gave a (?:trembling|shaky|relieved) smile\.[ \t]*')
THANKS_NAMED_CAPTAIN = re.compile(rf'Thank you for your work, (?:Captain|captain) (?P<name>{REPORT_NAME})[,.!]')
NAMES_SPEAKER_OF_THANKS = re.compile(
    rf'[ \t]*said (?P<name>{REPORT_NAME})(?:, nodding)?\.[ \t]*')
CONFIRMS_SUPERIOR = re.compile(r'Yes, (?:Vice Leader|Commander|Chief|General)[.!]', re.I)
SALUTES_AND_LEAVES = re.compile(
    r'[ \t]*(?:gasped|said|answered) (?:the man|the woman)\.[ \t]+(?:He|She) '
    r'gave a salute and (?:shuffled|walked|hurried|strode) (?:off|away)\.[ \t]*')
RESCUER_REACTS_TO_DEFENDERS = re.compile(rf'\b(?P<name>{REPORT_NAME}) (?:scratched (?:his|her) head|looked around)\.$')


def witnessed_defense_identity(sequence, pos, scene, alarm, introduction):
    """Ground the printed full name in a separate report using the short name."""
    first, space, _ = introduction['name'].partition(' ')
    report = sequence.row(pos + 2, scene, 2)
    if not space or not report:
        return None
    captain = person(sequence, scene, {'name': first})
    if (not captain or person(sequence, scene, CAPTAIN_REPORTS.fullmatch(gap(report))) != captain
            or report.quotes[0].get('basis') != 'explicit_reporting_clause'):
        return None
    target, = alarm.quotes
    current = sequence.roles.get(target['speaker'], {})
    label = current.get('label', '').casefold()
    description = introduction['description'].casefold()
    actors = {captain}
    replaceable = ()
    if (label.startswith(('a ', 'an ')) and (label == description or description.startswith(label + ' '))
            and current.get('scope_scene') == scene):
        actors.add(target['speaker'])
        replaceable = {target['id']}
    proof = sequence.proof(pos, pos, scene, actors)
    named_report = sequence.proof(pos + 2, pos + 2, scene, {captain})
    if proof and named_report:
        return captain, proof + named_report, replaceable
    return None


def defense_captain_after_rescue(sequence, pos, scene, arrival):
    relief = sequence.row(pos + 1, scene, 1)
    thanks, salute = (sequence.row(pos + offset, scene, count) for offset, count in ((3, 2), (4, 1)))
    if (not DEFENDER_APPROACHES.fullmatch(sequence.text(pos - 1) or '') or arrival.before.strip()
            or arrival.after.strip() or not RETURNS_TO_THANKS.fullmatch(gap(arrival))
            or not relief or relief.after.strip() or not RELIEVED_SMILE.fullmatch(relief.before)
            or not thanks or not (address := THANKS_NAMED_CAPTAIN.fullmatch(thanks.words(0)))
            or not salute or salute.before.strip() or not CONFIRMS_SUPERIOR.fullmatch(salute.words())
            or not SALUTES_AND_LEAVES.fullmatch(salute.after)):
        return
    leader = person(sequence, scene, NAMES_SPEAKER_OF_THANKS.fullmatch(gap(thanks)))
    rescuer = person(sequence, scene, RESCUER_REACTS_TO_DEFENDERS.search(sequence.text(pos + 2) or ''))
    if not leader or not rescuer:
        return
    possible = []
    chapter = arrival.block.chapter
    suffix = address['name'].casefold()
    for earlier in range(pos - 2, max(-1, pos - 41), -1):
        block = sequence.blocks[earlier]
        if block.chapter != chapter:
            break
        earlier_scene = sequence.scenes.get(block.id)
        alarm = sequence.row(earlier, earlier_scene, 1)
        intro = CAPTAIN_IN_ALARM.match(alarm.after) if alarm else None
        if intro and intro['name'].split()[-1].casefold() == suffix:
            if evidence := witnessed_defense_identity(sequence, earlier, earlier_scene, alarm, intro):
                possible.append(evidence)
    if len(possible) != 1:
        return
    captain, prior_proof, _ = possible[0]
    if captain in (rescuer, leader):
        return
    fragment, = salute.quotes
    current = sequence.roles.get(fragment['speaker'], {})
    actors = {captain, rescuer, leader}
    replaceable = ()
    if current.get('label', '').casefold() in {'the man', 'the woman'} and current.get('scope_scene') == scene:
        actors.add(fragment['speaker'])
        replaceable = {fragment['id']}
    if proof := sequence.proof(pos - 1, pos + 4, scene, actors):
        yield assignments(captain, arrival, relief, salute), prior_proof + proof, replaceable


def witnessed_defense_captains(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 1:
            alarm = sequence.row(pos, scene, 1)
            if alarm and (intro := CAPTAIN_IN_ALARM.match(alarm.after)):
                if evidence := witnessed_defense_identity(sequence, pos, scene, alarm, intro):
                    captain, proof, replaceable = evidence
                    yield assignments(captain, alarm), proof, replaceable
        elif len(group) == 2:
            arrival = sequence.row(pos, scene, 2)
            if arrival and ARRIVAL_ACKNOWLEDGMENT.fullmatch(arrival.words(0)):
                yield from defense_captain_after_rescue(sequence, pos, scene, arrival)


FAN_PRAISE = re.compile(r'\b(?:wish I could have seen|wish I could[’\x27]ve seen|spectacular (?:fight|affair|match))\b', re.I)
BRIEF_THANKS = re.compile(r'(?:thanks|thank you)[.!]', re.I)
STARES_AFTER_PRAISE = re.compile(
    r'(?:For a moment )?[Tt]he (?:old )?(?:man|woman|fan) (?:just )?(?:goggled|stared) at (?:him|her)\.[ \t]+'
    r'Looking (?:him|her) up and down, (?:wide-eyed|speechless)\.')
ASKS_ABOUT_STARING = re.compile(r'(?:what are you doing|why are you staring)\?', re.I)
PARDONS_STARING = re.compile(
    r"\b(?:sorry|pardon)[.,!][ \t]+(?:simply[—– -]+|just )*(?:taking|looking) (?:you in|at you)\b", re.I)
DISBELIEVES_STATUS = re.compile(
    rf'Since when was (?P<name>{REPORT_NAME}) (?:a|an) (?:top |famous )?[^.!?]{{3,35}}\?')
ENTHUSIASTIC_FAREWELL = re.compile(
    r"\b(?:it was an honou?r meeting you|what an honou?r to meet you)\b",re.I)
STARTS_LEAVING = re.compile(
    r"\bI(?:[’\x27]m| am) (?:going to go|going to leave|leaving) now[.!]", re.I)
FIRST_REPLY_TO_REPORT = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})\.[ \t]*')


def praised_visitor_questions_and_leaves(sequence, pos, scene, question):
    answer = sequence.row(pos - 4, scene, 2)
    praise, thanks, apology, departure, farewell = (
        sequence.row(pos + offset, scene, 1) for offset in (-3, -2, 1, 3, 4))
    if (not answer or not answer.words().endswith(('—','–')) or not bare(praise)
            or not FAN_PRAISE.search(praise.words()) or not bare(thanks) or not BRIEF_THANKS.fullmatch(thanks.words())
            or not STARES_AFTER_PRAISE.fullmatch(sequence.text(pos - 1) or '')
            or not bare(apology) or not PARDONS_STARING.search(apology.words())
            or not bare(departure) or not STARTS_LEAVING.search(departure.words())
            or not farewell or not ENTHUSIASTIC_FAREWELL.search(farewell.words())):
        return
    visitor = person(sequence, scene, FIRST_REPLY_TO_REPORT.fullmatch(gap(answer)))
    thinks = person(sequence, scene, DISBELIEVES_STATUS.fullmatch(sequence.text(pos + 2) or ''))
    if visitor and visitor == thinks and (proof := sequence.proof(pos - 4, pos + 4, scene, {visitor})):
        yield assignments(visitor, thanks, question, departure), proof, ()


def witnessed_departures_after_praise(sequence):
    for pos, group in sequence.turns.items():
        if len(group) != 1:
            continue
        scene = group[0]['scene']
        question = sequence.row(pos, scene, 1)
        if bare(question) and ASKS_ABOUT_STARING.fullmatch(question.words()):
            yield from praised_visitor_questions_and_leaves(sequence, pos, scene, question)


CALLS_FOR_LISTENER = re.compile(
    rf'(?:hey(?: there)?|hello)![ \t]+(?P<first>{REPORT_NAME})![ \t]+'
    rf'(?P<full>{REPORT_NAME})![ \t]+(?:wait up|hold on|wait for me)!', re.I)
RECOGNIZES_VOICE = re.compile(
    rf'(?P<name>{REPORT_NAME}) recognized (?:that|the) voice\.[ \t]+(?:He|She) kept walking\.')
VOICE_PERSISTS = re.compile(
    r'The voice kept (?:shouting|calling)\.[ \t]+(?:He|She) still kept walking\.')
CALLER_CATCHES_UP = re.compile(
    rf"It (?:wasn['’]t|was not) until (?P<name>{REPORT_NAME}) "
    r'(?:skidded to a halt|came to a stop) (?:right )?in front of (?:him|her) that (?:he|she) stopped\.')
COMPLAINS_ABOUT_COST = re.compile(r'\bhow much (?:this|you)[^.!?]{3,75}\bcost\b', re.I)
PANTING_REPORT = re.compile(rf'[ \t]+said (?P<name>{REPORT_NAME}), (?:gasping|panting)\b')
LIMITED_RUNS = re.compile(
    r'(?:even so[.!][ \t]+)?(?:one|two|three|four|five|\d+) more (?:runs|sessions|attempts) for you, '
    r'(?:tops|maximum|at most)!', re.I)
GRUMBLES_BEFORE_LIMIT = re.compile(r'(?:He|She) shook (?:his|her) head, grumbling\.[ \t]*')
CLEARS_THROAT = re.compile(rf'(?P<name>{REPORT_NAME}) cleared (?:his|her) throat\.[ \t]*')
RESUMES_COST_COMPLAINT = re.compile(r'\b(?:how expensive|how much)\b[^.!?]{4,110}\b(?:cost|run)\b', re.I)
ACCEPTS_WITH_RESERVATION = re.compile(r'(?:fine|all right|okay)[.!]', re.I)

APOLOGIZES = re.compile(r'(?:…|\.{3})?[ \t]*sorry[.!]', re.I)
ACCEPTS_APOLOGY = re.compile(r"(?:(?:it)?['’]s|it is) fine,", re.I)
WHEEZED_REPLY = re.compile(r'[ \t]+(?P<actor>she|he) (?:gasped|wheezed)\.[ \t]*')
WAKES_ON_PARTNER = re.compile(
    rf'(?P<sleeper>He|She) woke up (?:some time later )?to find (?P<name>{REPORT_NAME}) '
    r'(?:squished|pinned|trapped) (?:flat )?underneath (?P<object>him|her)\.')
GETS_OFF_PARTNER = re.compile(
    r'(?:Wincing|Startled|Embarrassed), (?P<actor>he|she) got off (?P<object>him|her)\.')
NAMED_SLEEPERS = re.compile(
    rf'(?:That evening|That night),?[ \t]+(?P<first>{REPORT_NAME}) and (?P<second>{REPORT_NAME}) '
    r'[^“”".!?\n]{3,90}\band (?P<sleeper>he|she) (?:went to sleep|fell asleep)\.')
OBJECT_OF = {'he': 'him', 'she': 'her'}


def caller_pursues_a_listener(sequence, pos, scene, row):
    call = CALLS_FOR_LISTENER.fullmatch(row.words())
    if not call or row.after.strip():
        return
    listener = person(sequence, scene, RECOGNIZES_VOICE.fullmatch(sequence.text(pos + 1) or ''))
    caller = person(sequence, scene, CALLER_CATCHES_UP.match(sequence.text(pos + 3) or ''))
    if (not listener or not caller or listener == caller
            or not VOICE_PERSISTS.fullmatch(sequence.text(pos + 2) or '')):
        return
    names = sequence.names(scene)
    first, full = (normalize_name(call[key]) for key in ('first', 'full'))
    if (addressed_owners(call['first'], names) != {listener}
            or full != first and not full.startswith(first + ' ')
            or caller in addressed_owners(call['full'], names)):
        return
    followup = sequence.row(pos + 4, scene, 2)
    if (not followup or explicit_owner(followup) != caller or not COMPLAINS_ABOUT_COST.search(followup.words())
            or person(sequence, scene, PANTING_REPORT.match(gap(followup))) != caller):
        return
    if proof := sequence.proof(pos, pos + 4, scene, {caller, listener},
                               nonparticipants={'another stint'}, narrated_transitions=True):
        yield assignments(caller, row), proof, set()


def listener_accepts_a_limit(sequence, pos, scene, row):
    question = sequence.row(pos - 3, scene, 1)
    offer = sequence.row(pos - 2, scene, 1)
    limit = sequence.row(pos - 1, scene, 1)
    complaint = sequence.row(pos + 1, scene, 2)
    if (not bare(row) or not ACCEPTS_WITH_RESERVATION.fullmatch(row.words()) or not limit or not complaint
            or not offer or not GRUMBLES_BEFORE_LIMIT.fullmatch(limit.before)
            or not LIMITED_RUNS.match(limit.words()) or not RESUMES_COST_COMPLAINT.search(complaint.words(0))):
        return
    listener = explicit_owner(question)
    caller = person(sequence, scene, CLEARS_THROAT.fullmatch(offer.before))
    if (not listener or not caller or listener == caller or explicit_owner(complaint) != caller
            or sequence.speaker(limit.quotes[0]) not in (None, caller)
            or (offer.quotes[0]['speaker'] not in (None, caller))):
        return
    if proof := sequence.proof(pos - 3, pos + 1, scene, {caller, listener}, narrated_transitions=True):
        yield assignments(listener, row), proof, set()


def apologizes_after_waking(sequence, pos, scene, row):
    if not bare(row) or not APOLOGIZES.fullmatch(row.words()):
        return
    waking = WAKES_ON_PARTNER.match(sequence.text(pos - 2) or '')
    moves = GETS_OFF_PARTNER.fullmatch(sequence.text(pos - 1) or '')
    reply = sequence.row(pos + 1, scene, 1)
    if not waking or not moves or not reply or reply.before.strip() or not ACCEPTS_APOLOGY.fullmatch(reply.words()):
        return
    tag = WHEEZED_REPLY.fullmatch(reply.after)
    if not tag:
        return
    sleeper, partner = moves['actor'], tag['actor']
    if (sleeper == partner or waking['sleeper'].casefold() != sleeper
            or waking['object'] != OBJECT_OF[sleeper] or moves['object'] != OBJECT_OF[partner]):
        return
    partner_owner = person(sequence, scene, waking)
    if not partner_owner or not compatible(sequence.roles[partner_owner], partner):
        return
    names = sequence.names(scene)
    for index in range(pos - 3, max(-1, pos - 12), -1):
        source = sequence.text(index)
        block = sequence.blocks[index]
        if not source or sequence.scenes[block.id] != scene or sequence.positions[block.id]:
            return
        if pair := NAMED_SLEEPERS.fullmatch(source):
            if pair['sleeper'] != sleeper:
                return
            first, second = (addressed_owners(pair[key], names) for key in ('first', 'second'))
            known = first | second
            if len(first) != 1 or len(second) != 1 or len(known) != 2 or partner_owner not in known:
                return
            owner, = known - {partner_owner}
            if (compatible(sequence.roles[owner], sleeper)
                    and (proof := sequence.proof(index, pos + 1, scene, known, narrated_transitions=True))):
                yield [*assignments(owner, row), *assignments(partner_owner, reply)], proof, set()
            return


def witnessed_pursuit_and_apology(sequence):
    for pos, group in sequence.turns.items():
        if len(group) != 1:
            continue
        scene = group[0]['scene']
        row = sequence.row(pos, scene, 1)
        if row and not group[0].get('mixed_delimiters'):
            yield from caller_pursues_a_listener(sequence, pos, scene, row)
            yield from listener_accepts_a_limit(sequence, pos, scene, row)
            yield from apologizes_after_waking(sequence, pos, scene, row)


ANNOUNCES_DEPARTURE = re.compile(r"I(?:[’\x27]m| am) (?:going|leaving) now,", re.I)
TELLS_THE_GROUP = re.compile(r'[ \t]*(?P<actor>he|she) told them\.[ \t]*', re.I)
REFLECTS_ON_LESSON = re.compile(
    r'(?P<actor>He|She) scratched (?:his|her) head\.[ \t]+'
    r'(?:He|She) wasn[’\x27]t sure what\b[^.!?]+\bwanted them to learn\.')
GROUP_ANSWERS_IN_UNISON = re.compile(
    r'(?:s[—–-])?(?:sir|ma’am|ma[\x27]am)[!.]', re.I)
GROUP_STAMMERS = re.compile(r'[ \t]*They all (?:stammered|answered|replied)\.[ \t]*')
OFFERS_TO_PAY_FOR_DAMAGE = re.compile(r"I[’\x27]ll pay for (?:the )?(?:damage|damages)[,.!]", re.I)
CAPTAIN_ACKNOWLEDGES = re.compile(r"\bthanks to you\b", re.I)
WATCHED_CREW = re.compile(r'\b(?:defenders|crew|guards|companions) were still (?:staring|blinking)\b', re.I)
ACTOR_SITS_UP = re.compile(rf'(?P<name>{REPORT_NAME}) (?:started sitting|sat) up\.[ \t]*')
ACTOR_SETS_COMPANION_DOWN = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:gently )?set (?:him|her) down\.[ \t]*')
ASKS_WHATS_HAPPENING = re.compile(r"What[’\x27]s going on\?", re.I)
SPEAKER_STATES_NEED = re.compile(r"There[’\x27]s something I (?:need|have) to do,", re.I)
FROWNS = re.compile(rf'(?P<name>{REPORT_NAME}) frowned\.[ \t]*')
QUIET_NAMED_ADDRESS = re.compile(rf'(?P<name>{REPORT_NAME})[…]+')
TAKES_THE_LEAD = re.compile(r"I[’\x27]ve got it\.", re.I)
MEETS_DANGER = re.compile(r'It was time for (?P<actor>him|her) to meet them head-on\.[ \t]*')
ACTOR_FREES_HANDS = re.compile(rf'(?P<actor>He|She) set (?P<name>{REPORT_NAME}) down\.')
KNOWS_THE_TOOL = re.compile(rf'(?P<name>{REPORT_NAME}) (?:felt (?:he|she) )?knew just the tool to (?:handle|deal with) them\.')
EXPLAINS_RISKY_PLAN = re.compile(
    rf'(?P<actor>He|She) explained it to (?:his|her) (?:friends|companions)\.[ \t]+'
    rf'(?P<name>{REPORT_NAME}) was a little apprehensive;[^.!?]+\b(?:he|she) suggested something risky\.'
    r'[ \t]+But in the end (?:he|she) agreed it was the best course of action\.[ \t]*')
WARNS_COMPANIONS = re.compile(r'[ \t]*(?P<actor>he|she) warned\.[ \t]*')
KEEP_YOUR_DISTANCE = re.compile(r'(?:Stay|Keep) (?:at )?a safe distance,', re.I)
PREDICTS_DANGER = re.compile(r'This (?:could|might) get (?:messy|dangerous)\.', re.I)
NODS_IN_AGREEMENT = re.compile(r'They nodded\.[ \t]*')
WIELDS_THE_TOOL = re.compile(rf'(?P<name>{REPORT_NAME})[’\x27]s [A-Z][\w-]* would really be fighting (?:him|her) this time\b')


def leaves_the_group_after_taking_responsibility(sequence, pos, scene, departure):
    report = TELLS_THE_GROUP.fullmatch(departure.after)
    reflection = REFLECTS_ON_LESSON.match(sequence.text(pos - 1) or '')
    payer, captain, response = (sequence.row(pos + offset, scene, count)
                                for offset, count in ((-5, 1), (-4, 2), (1, 1)))
    leader = explicit_owner(payer)
    captain_role = explicit_owner(captain)
    if (departure.before.strip() or not report or not reflection or not leader or not captain_role
            or leader == captain_role or not response or not OFFERS_TO_PAY_FOR_DAMAGE.fullmatch(payer.words())
            or not CAPTAIN_ACKNOWLEDGES.search(captain.words())
            or not WATCHED_CREW.search(sequence.text(pos - 3) or '')
            or not GROUP_ANSWERS_IN_UNISON.fullmatch(response.words()) or not GROUP_STAMMERS.fullmatch(response.after)
            or report['actor'].casefold() != reflection['actor'].casefold()
            or not compatible(sequence.roles[leader], report['actor'].casefold())):
        return
    # The crew are addressed together. Earlier narration can name the subject of
    # the lesson and the crew without introducing a competing speaker.
    observers = {owner for j in (pos - 3, pos - 1) for _, _, owner in sequence.subjects(j, scene)}
    if proof := sequence.proof(pos - 5, pos + 1, scene, {leader, captain_role} | observers,
                               nonparticipants={'everyone'}, narrated_transitions=True):
        yield assignments(leader, departure), proof, ()


def answers_after_setting_down_a_companion(sequence, pos, scene, reply):
    asked = sequence.row(pos - 1, scene, 1)
    questioner = explicit_owner(asked)
    reply_tag = REPORT.fullmatch(reply.after)
    if (reply.before.strip() or not questioner or not reply_tag
            or not ASKS_WHATS_HAPPENING.fullmatch(asked.words())):
        return
    actor = person(sequence, scene, ACTOR_SITS_UP.fullmatch(sequence.text(pos - 2) or ''))
    set_down = ACTOR_SETS_COMPANION_DOWN.search(asked.after)
    if (actor and actor != questioner and actor == person(sequence, scene, set_down)
            and compatible(sequence.roles[actor], reply_tag['actor'].casefold())
            and (proof := sequence.proof(pos - 2, pos, scene, {actor, questioner}, narrated_transitions=True))):
        yield assignments(actor, reply), proof, ()


def accepts_responsibility_when_addressed(sequence, pos, scene, reply):
    address = sequence.row(pos - 1, scene, 1)
    addresser = explicit_owner(address)
    if not addresser or not bare(reply):
        return
    leader = person(sequence, scene, FROWNS.fullmatch(sequence.text(pos - 2) or ''))
    undertaking = MEETS_DANGER.fullmatch(sequence.text(pos + 1) or '')
    freeing_hands = ACTOR_FREES_HANDS.match(sequence.text(pos + 2) or '')
    companion = person(sequence, scene, freeing_hands)
    if (leader and leader != addresser and leader == person(sequence, scene, QUIET_NAMED_ADDRESS.fullmatch(address.words()))
            and undertaking and freeing_hands and companion and companion not in {leader, addresser}
            and ((undertaking['actor'] == 'him') == (freeing_hands['actor'] == 'He'))
            and compatible(sequence.roles[leader], freeing_hands['actor'].casefold())
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {leader, addresser, companion},
                                         narrated_transitions=True))):
        yield assignments(leader, reply), proof, ()


def warns_others_before_using_the_plan(sequence, pos, scene, warning):
    if (warning.before.strip() or warning.after.strip() or not PREDICTS_DANGER.fullmatch(warning.words())
            or not NODS_IN_AGREEMENT.fullmatch(sequence.text(pos + 1) or '')):
        return
    knows = person(sequence, scene, KNOWS_THE_TOOL.fullmatch(sequence.text(pos - 2) or ''))
    explains = EXPLAINS_RISKY_PLAN.fullmatch(sequence.text(pos - 1) or '')
    uses = person(sequence, scene, WIELDS_THE_TOOL.match(sequence.text(pos + 2) or ''))
    report = WARNS_COMPANIONS.fullmatch(gap(warning))
    other = person(sequence, scene, explains)
    if (knows and knows == uses and other and knows != other and report
            and explains['actor'].casefold() == report['actor'].casefold()
            and compatible(sequence.roles[knows], report['actor'].casefold())
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {knows, other}, narrated_transitions=True))):
        yield assignments(knows, warning), proof, ()


def witnessed_initiated_actions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 1)):
            if ANNOUNCES_DEPARTURE.fullmatch(row.words()):
                yield from leaves_the_group_after_taking_responsibility(sequence, pos, scene, row)
            elif SPEAKER_STATES_NEED.fullmatch(row.words()):
                yield from answers_after_setting_down_a_companion(sequence, pos, scene, row)
            elif TAKES_THE_LEAD.fullmatch(row.words()):
                yield from accepts_responsibility_when_addressed(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)) and KEEP_YOUR_DISTANCE.fullmatch(row.words(0)):
            yield from warns_others_before_using_the_plan(sequence, pos, scene, row)


INTRODUCES_TEAM_LEADER = re.compile(
    rf"It(?:[’\x27]ll| will) be led by (?P<given>{PERSON_TOKEN}) {PERSON_TOKEN}(?: {PERSON_TOKEN})?"
    r" of the [A-Z][^.!?]{2,72}!")
GESTURES_TO_INTRODUCED_LEADER = re.compile(
    r'(?P<actor>He|She) gestured to (?:his|her) (?:left|right), (?:grinning|smiling)\.[ \t]*')
DESCRIBES_AND_ACKNOWLEDGES_INTRODUCTION = re.compile(
    rf'(?P<name>{REPORT_NAME}) was the only (?:guy|man|woman|person|one)\b[^"“”\r\n]{{6,230}}'
    r'(?:[.;][ \t]+)(?P<actor>he|she) (?:yawned and waved|waved|nodded)\.[ \t]*', re.I)
LEADERS_BRIEF_GREETING = re.compile(r'(?:yo|hey|hi|hello)[.!]', re.I)


def witnessed_introduced_leader_greetings(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        greeting = sequence.row(pos, scene, 1)
        if not greeting or greeting.after.strip() or not LEADERS_BRIEF_GREETING.fullmatch(greeting.words()):
            continue
        introduction, address = sequence.row(pos - 1, scene, 1), sequence.row(pos - 2, scene, 2)
        presenter = explicit_owner(address)
        if not presenter or not introduction or introduction.after.strip():
            continue
        named = INTRODUCES_TEAM_LEADER.fullmatch(introduction.words())
        gesture = GESTURES_TO_INTRODUCED_LEADER.fullmatch(introduction.before)
        acknowledgment = DESCRIBES_AND_ACKNOWLEDGES_INTRODUCTION.fullmatch(greeting.before)
        introduced = person(sequence, scene, acknowledgment)
        if (named and gesture and introduced and introduced != presenter
                and normalize_name(acknowledgment['name']) == normalize_name(named['given'])
                and compatible(sequence.roles[presenter], gesture['actor'].casefold())
                and compatible(sequence.roles[introduced], acknowledgment['actor'].casefold())
                and (proof := sequence.proof(pos - 2, pos, scene, {presenter, introduced}, narrated_transitions=True))):
            yield assignments(introduced, greeting), proof, ()
