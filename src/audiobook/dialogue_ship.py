"""Use the printed trainee and ship exchanges to name the participating voices."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_identity import in_scene, normalize_name, scene_scope
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


QUIET_INSTRUCTOR = re.compile(
    rf"(?P<name>{REPORT_NAME}) wasn[’\x27]t (?:a very|an especially) (?:talkative|chatty) (?:guy|person)(?: (?:himself|herself))?\."
    r"[ \t]+(?:Which meant|That made) [^.!?]{10,90}awkward\.[ \t]+He just grunted\.[ \t]*")
LETS_START = re.compile(r"(?:right|all right)\.[ \t]+let[’\x27]s (?:get on with it|get started)\.", re.I)
TRAINEES_AGREE = re.compile(r'They all nodded(?: quickly)?\.[ \t]*')
YES_SIR = re.compile(r'(?:y[-–—])?yes[,]?[ \t]+sir[.!]', re.I)
ASKS_PERMISSION = re.compile(r'\bcould you let us (?:handle|take care of) it\?', re.I)
PIPES_UP = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) piped up(?:,[ \t]+[a-z-]+)?\.[ \t]*')
CONSIDERS_AND_SHRUGS = re.compile(rf'(?P<name>{REPORT_NAME}) thought about it\.[ \t]+Then shrugged\.[ \t]*')
APPROVES = re.compile(r'(?:sure|all right|okay)[.!]', re.I)
ASKS_FOR_FEEDBACK = re.compile(r"so what(?:[’\x27]d| did) you think\?", re.I)
WEIGHS_FEEDBACK = re.compile(
    rf"(?P<name>{REPORT_NAME}) wasn[’\x27]t sure what to say\.[ \t]+They were all looking to "
    r"(?:him|her) like [^.!?]{4,85}\b(?:grade|approval)\.")
PRAISES_WORK = re.compile(r'(?:good|nice) work[,.!]', re.I)
OFFERS_PRAISE = re.compile(r'[ \t]*(?:he|she) offered, and they beamed\.[ \t]*')

INSPECTS = re.compile(rf'(?P<name>{REPORT_NAME}) (?:eyed|studied|looked at) (?:the|a) [\w -]+\.[ \t]*')
BACKS_THE_SHIP = re.compile(r'back (?:the|this) (?:ship|boat) up[,.!]', re.I)
DIRECTS_CAPTAIN = re.compile(r'[ \t]*(?:he|she) (?:said|called) to the captain\.[ \t]*')
CAPTAIN_ACK = re.compile(r'\b(?:of course|right away),?[ \t]+sir[.!]', re.I)
MOVES_BACK = re.compile(r'(?:They|The ship|The boat) (?:puttered|moved|backed) (?:back|astern)\b')
CHECKS_DISTANCE = re.compile(r'is this enough\?', re.I)
ORDERS_CONTINUATION = re.compile(r'keep going until I say stop[.!]', re.I)
CAPTAIN_BLINKS = re.compile(r'The captain (?:blinked|nodded)(?:,[ \t]+[a-z]+)?\.[ \t]*')
GO_FARTHER = re.compile(r'(?:farther|further)[,.!]', re.I)
CAPTAIN_SLOWS = re.compile(r'The captain(?:,[ \t]+[a-z]+,)? started slowing the (?:ship|boat)\.')
REMINDS_CAPTAIN = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) reminded him, and he flinched\.[ \t]*')
ASSESSES_DISTANCE = re.compile(
    rf'\b(?P<name>{REPORT_NAME}) thought\.[ \t]+(?:He|She) just wanted to get them out of the (?:splash|blast) radius\.')
WARNS_PASSENGERS = re.compile(r'brace yourselves[,.!]', re.I)
ENDS_WARNING = re.compile(r'[ \t]*was all (?:he|she) said\.[ \t]*')
PASSENGERS_REACT = re.compile(r'Everyone on board (?:tensed|braced)\.')


def starts_training(sequence, pos, scene, opening):
    reply = sequence.row(pos + 1, scene, 1)
    instructor = person(sequence, scene, QUIET_INSTRUCTOR.fullmatch(opening.before))
    if (instructor and not opening.after.strip() and reply and not reply.after.strip()
            and TRAINEES_AGREE.fullmatch(reply.before) and YES_SIR.fullmatch(reply.words())
            and (proof := sequence.proof(pos, pos + 1, scene, {instructor}))):
        yield assignments(instructor, opening), proof, ()


def grants_permission(sequence, pos, scene, approval, *, witnessed_replies):
    request = sequence.row(pos - 1, scene, 2)
    instructor = person(sequence, scene, CONSIDERS_AND_SHRUGS.fullmatch(approval.before))
    if (instructor and request and not request.before.strip() and not request.after.strip()
            and request.words(0).casefold() == 'sir!' and ASKS_PERMISSION.search(request.words())
            and (trainee := person(sequence, scene, PIPES_UP.fullmatch(gap(request))))
            and trainee != instructor and not approval.after.strip()
            and (proof := sequence.proof(pos - 1, pos, scene, {instructor, trainee}))):
        yield assignments(instructor, approval), proof, ()
        if witnessed_replies:
            yield assignments(trainee, request), proof, ()


def appraises_training(sequence, pos, scene, praise):
    question = sequence.row(pos - 2, scene, 2)
    instructor = person(sequence, scene, WEIGHS_FEEDBACK.fullmatch(sequence.text(pos - 1) or ''))
    if (instructor and question and ASKS_FOR_FEEDBACK.fullmatch(question.words())
            and question.quotes[0].get('basis') == 'explicit_reporting_clause'
            and (trainee := sequence.owner(question)) and trainee != instructor
            and not praise.before.strip() and OFFERS_PRAISE.fullmatch(praise.after)
            and (proof := sequence.proof(pos - 2, pos, scene, {instructor, trainee}))):
        yield assignments(instructor, praise), proof, ()


def local_captain(sequence, scene):
    eligible = [identifier for identifier, role in sequence.roles.items()
                if normalize_name(role['label']) == 'the captain'
                and (scope := scene_scope(role)) is not None and in_scene(scope, scene)]
    if len(eligible) == 1:
        return eligible[0]


def directs_the_ship(sequence, pos, scene, order, *, witnessed_replies):
    speaker = person(sequence, scene, INSPECTS.match(sequence.text(pos - 1) or ''))
    captain = local_captain(sequence, scene)
    reply, checks, continues, agrees = (sequence.row(pos + i, scene, 1) for i in (1, 3, 4, 5))
    if (speaker and captain and speaker != captain and not order.before.strip()
            and DIRECTS_CAPTAIN.fullmatch(order.after) and bare(reply) and CAPTAIN_ACK.search(reply.words())
            and MOVES_BACK.match(sequence.text(pos + 2) or '') and bare(checks) and CHECKS_DISTANCE.fullmatch(checks.words())
            and bare(continues) and ORDERS_CONTINUATION.fullmatch(continues.words()) and agrees
            and CAPTAIN_BLINKS.fullmatch(agrees.before) and CAPTAIN_ACK.search(agrees.words())
            and not agrees.after.strip()
            and (proof := sequence.proof(pos - 1, pos + 5, scene, {speaker, captain}))):
        yield assignments(speaker, order, continues), proof, ()
        if witnessed_replies:
            yield assignments(captain, agrees), proof, ()


def warns_from_the_ship(sequence, pos, scene, order):
    speaker = person(sequence, scene, REMINDS_CAPTAIN.fullmatch(gap(order)))
    captain = local_captain(sequence, scene)
    warning = sequence.row(pos + 2, scene, 1)
    if (speaker and captain and speaker != captain and not order.before.strip() and not order.after.strip()
            and order.quotes[0].get('basis') == 'explicit_reporting_clause'
            and sequence.speaker(order.quotes[0]) == speaker
            and YES_SIR.fullmatch(order.words())
            and CAPTAIN_SLOWS.fullmatch(sequence.text(pos - 1) or '')
            and person(sequence, scene, ASSESSES_DISTANCE.search(sequence.text(pos + 1) or '')) == speaker
            and warning and not warning.before.strip() and WARNS_PASSENGERS.fullmatch(warning.words())
            and ENDS_WARNING.fullmatch(warning.after)
            and PASSENGERS_REACT.fullmatch(sequence.text(pos + 3) or '')
            and (proof := sequence.proof(pos - 1, pos + 3, scene, {speaker, captain}))):
        yield [(order.quotes[1], captain), *assignments(speaker, warning)], proof, ()


def witnessed_trainee_and_ship_dialogue(sequence, *, witnessed_replies=False):
    for pos, quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if row := sequence.row(pos, scene, 1):
            words = row.words()
            if LETS_START.fullmatch(words):
                yield from starts_training(sequence, pos, scene, row)
            elif APPROVES.fullmatch(words):
                yield from grants_permission(sequence, pos, scene, row, witnessed_replies=witnessed_replies)
            elif PRAISES_WORK.fullmatch(words):
                yield from appraises_training(sequence, pos, scene, row)
            elif BACKS_THE_SHIP.fullmatch(words):
                yield from directs_the_ship(sequence, pos, scene, row, witnessed_replies=witnessed_replies)
        elif (row := sequence.row(pos, scene, 2)) and GO_FARTHER.fullmatch(row.words(0)):
            yield from warns_from_the_ship(sequence, pos, scene, row)
