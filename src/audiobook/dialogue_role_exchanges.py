"""Resolve short turns through a printed relationship or a repeated report."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners
from .dialogue_continuity import verified_parts


ATTENDANT = re.compile(
    rf'(?:His|Her|Their) (?:butler|assistant|aide|secretary|steward) (?P<name>{REPORT_NAME}) '
    r'(?:nodded|paused|hesitated)\.[ \t]*')
MASTER_ACTION = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) (?:harrumphed|grumbled|sighed|snorted)\.[ \t]*')
HONORIFIC = re.compile(r', (?:sir|ma[’\x27]am|madam)\b',re.I)
HESITATES = re.compile(rf'(?P<name>{REPORT_NAME}) hesitated(?:, [^.!?]{{5,85}})?\.[ \t]*')
MASTER_QUESTION = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:chuckled|asked)\.[ \t]*')
AGREES = re.compile(r'(?:seems so|I think so|it seems so|it appears so)[.!]',re.I)
DISAGREES = re.compile(r"I (?:don[’\x27]t know|am not sure), (?:sir|ma[’\x27]am|madam)\.",re.I)
STARTS_REPLY = re.compile(r'(?:err?|um+|uh+)[—–.…]+',re.I)
ASKS_AGAIN = re.compile(r'(?:you think so|do you (?:really )?think so), (?:sir|ma[’\x27]am|madam)\?',re.I)
BLUSTERS = re.compile(r'[ \t]+(?:He|She) (?:blustered|scoffed|snorted)\.[ \t]*')
DISMISSES = re.compile(r'(?:of course not|certainly not|no)[.!]',re.I)

SILENCE = re.compile(
    rf'(?:He|She) (?:chuckled|sighed|paused)\.[ \t]+(?P<name>{REPORT_NAME}) '
    r'(?:stayed|remained|was) silent\.[ \t]+(?:His|Her) heart sank\.[ \t]*')
EXPLAINS = re.compile(r'\b(?:another|a different) explanation\b',re.I)
PROMPTS = re.compile(r'(?:oh|yes|what is it)\?',re.I)
OFFERED_ACCOUNT = re.compile(r'I (?:hear|heard|think|believe)\b',re.I)
REACTS = re.compile(rf'(?P<name>{REPORT_NAME}) stared at (?:him|her)\.')
ACKNOWLEDGES_ACCOUNT = re.compile(r"\bnow you(?:[’\x27]ve| have) (?:said|explained|mentioned)\b",re.I)

OPERATOR_ACTION = re.compile(
    r'(?P<title>The (?:operator|examiner|attendant)) cleared (?:his|her) throat\.[ \t]*')
RESULTS_REQUEST = re.compile(r'\bas requested\b.+\bI (?:ended|stopped|paused) your (?:run|test|session)\b',re.I)
STARTLED = re.compile(rf'(?P<name>{REPORT_NAME}) (?:froze|stiffened|started)\.')
TOTALS = re.compile(r'your (?:final )?(?:run |test |session )?(?:statistics|results|score) (?:are|is):',re.I)
METRIC = re.compile(r'\b(\d+) (kills|points|wins|hours|minutes|seconds)\b',re.I)
AFTER_SILENCE = re.compile(r'There was (?:a |an )?(?:[a-z]+,? ){0,3}(?:silence|pause)\.',re.I)
MISHEARD = re.compile(r'\b(?:misheard|heard you say|did you say)\b',re.I)
REITERATES = re.compile(r'I (?:did say that|said that|did say so)[,.!]',re.I)
CONFIRMS = re.compile(r"(?:that[’\x27]s right|correct|yes)[.!]",re.I)

TURNS_AWAY = re.compile(r'\b(?:He|She) turned to (?:walk|go|leave)\b')
HALTS = re.compile(r'(?:wait|halt|stop)[.!]',re.I)
DOES_NOT_UNDERSTAND = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:didn[’\x27]t seem to understand|looked (?:bewildered|confused))\.[ \t]*")
WHAT = re.compile(r'what\?',re.I)
SECOND_PERSON_CHARGE = re.compile(r"you(?:[’\x27](?:ve|re)| have| are| did| took)\b",re.I)
ASKS_HOW = re.compile(r'how did you\b[^.!?]{4,100}\?+!*',re.I)
FIRST_PERSON_ANSWER = re.compile(r'[.… ]*I\b',re.I)
PAUSE = re.compile(r'A (?:[a-z]+,? ){0,3}(?:silence|pause)\.',re.I)
ABSORBS_ANSWER = re.compile(
    rf'(?:Then )?(?P<name>{REPORT_NAME}) (?:got a (?:very )?familiar feeling|looked (?:dazed|stunned))\.')
QUIET_ACK = re.compile(r'[.… ]*(?:ah|oh|I see)[.!]',re.I)


def person(sequence, scene, match):
    if match:
        owners = addressed_owners(match['name'],sequence.names(scene))
        if len(owners)==1:
            return next(iter(owners))


def attendant_greeting(sequence,pos,scene,row):
    attendant = person(sequence,scene,ATTENDANT.fullmatch(row.before))
    previous = sequence.row(pos-1,scene,1)
    master = person(sequence,scene,MASTER_ACTION.fullmatch(previous.after)) if previous else None
    if attendant and master and attendant!=master:
        if proof:=sequence.proof(pos-1,pos,scene,{attendant,master}):
            yield assignments(attendant,row),proof,()


def attendant_replies(sequence,pos,scene,row):
    first,agreement,question,hesitation,comment,uncertain = (
        sequence.row(pos+i,scene,1) for i in range(-6,0))
    starts,denial,check = (sequence.row(pos+i,scene,1) for i in range(1,4))
    if (not first or not first.words().endswith('?') or not bare(agreement) or not AGREES.fullmatch(agreement.words())
            or not bare(question) or not question.words().endswith('?') or not hesitation
            or not HONORIFIC.search(hesitation.words()) or not bare(comment)
            or not bare(uncertain) or not DISAGREES.fullmatch(uncertain.words())
            or not bare(starts) or not STARTS_REPLY.fullmatch(starts.words())
            or not denial or not DISMISSES.match(denial.words()) or not BLUSTERS.fullmatch(denial.after)
            or not bare(check) or not ASKS_AGAIN.fullmatch(check.words())):
        return
    earlier,later = row.parts
    master = person(sequence,scene,MASTER_QUESTION.fullmatch(row.text,earlier['end'],later['start']))
    attendant = person(sequence,scene,HESITATES.fullmatch(hesitation.before))
    if master and attendant and master!=attendant:
        if proof:=sequence.proof(pos-6,pos+3,scene,{master,attendant}):
            yield assignments(attendant,agreement,uncertain,starts,check),proof,()


def requests_explanation(sequence,pos,scene,row):
    call,interest,account,react = (sequence.row(pos+i,scene,1) for i in (-1,1,2,3))
    if (not call or not bare(interest) or not PROMPTS.fullmatch(interest.words())
            or not bare(account) or not OFFERED_ACCOUNT.match(account.words())
            or not react or not ACKNOWLEDGES_ACCOUNT.search(react.words())
            or row.quotes[0].get('basis')!='explicit_reporting_clause' or not HONORIFIC.search(row.words())):
        return
    attendant = person(sequence,scene,SILENCE.fullmatch(call.before))
    called = addressed_owners(call.words().strip(' .…?'),sequence.names(scene))
    master = person(sequence,scene,REACTS.match(react.before))
    if (attendant and called=={attendant} and attendant==row.quotes[0]['speaker'] and master and master!=attendant
            and (proof:=sequence.proof(pos-1,pos+3,scene,{master,attendant}))):
        yield [*assignments(master,call,interest),*assignments(attendant,account)],proof,()


def metrics(words):
    return METRIC.findall(words.casefold())


def repeats_report(sequence,pos,scene,row):
    totals = sequence.row(pos+2,scene,1)
    question = sequence.row(pos+4,scene,2)
    confirmation,echo,agrees,repeat,closes = (sequence.row(pos+i,scene,1) for i in range(5,10))
    title = OPERATOR_ACTION.fullmatch(row.before)
    if (not title or not bare(totals) or not TOTALS.match(totals.words()) or not question
            or not MISHEARD.search(question.words()) or not confirmation or not REITERATES.fullmatch(confirmation.words())
            or not all(bare(line) for line in (echo,agrees,repeat,closes))
            or not all(CONFIRMS.fullmatch(line.words()) for line in (agrees,closes))
            or not AFTER_SILENCE.fullmatch(sequence.text(pos+3) or '')):
        return
    operator = sequence.owner(confirmation)
    listener = person(sequence,scene,STARTLED.fullmatch(sequence.text(pos+1) or ''))
    detail = metrics(totals.words())
    if (not operator or not listener or operator==listener or question.quotes[0].get('speaker')!=listener
            or not all(part.get('basis')=='explicit_reporting_clause' for part in (confirmation.quotes[0],question.quotes[0]))
            or len(detail)!=2 or any(metrics(line.words())!=detail for line in (question,echo))
            or metrics(repeat.words())!=detail[-1:]):
        return
    label = sequence.roles[operator]['label'].casefold()
    if label.removesuffix(' lady').removesuffix(' man')!=title['title'].casefold():
        return
    if proof:=sequence.proof(pos,pos+9,scene,{operator,listener}):
        yield [*assignments(operator,row,totals,agrees,closes),*assignments(listener,echo,repeat)],proof,()


def challenges_departing_guest(sequence,pos,scene,row):
    challenge = sequence.row(pos+1,scene,2)
    first,accusation,second,asks = (sequence.row(pos+i,scene,1) for i in range(2,6))
    answer = sequence.row(pos+6,scene,2)
    assent = sequence.row(pos+8,scene,1)
    if (not challenge or not HALTS.fullmatch(challenge.words(0)) or not challenge.words().rstrip('!').endswith('?')
            or not bare(first) or not WHAT.fullmatch(first.words())
            or not accusation or not SECOND_PERSON_CHARGE.match(accusation.words())
            or not second or not WHAT.fullmatch(second.words())
            or not bare(asks) or not ASKS_HOW.fullmatch(asks.words())
            or not answer or not FIRST_PERSON_ANSWER.match(answer.words(0))
            or not PAUSE.fullmatch(sequence.text(pos+7) or '') or not bare(assent) or not QUIET_ACK.fullmatch(assent.words())):
        return
    guest = sequence.owner(row)
    challenger = sequence.owner(challenge)
    if (guest and challenger and guest!=challenger and answer.quotes[0]['speaker']==guest
            and all(part.get('basis')=='explicit_reporting_clause'
                    for part in (row.quotes[0],challenge.quotes[0],answer.quotes[0]))
            and guest==person(sequence,scene,DOES_NOT_UNDERSTAND.fullmatch(second.before))
            and challenger==person(sequence,scene,ABSORBS_ANSWER.fullmatch(sequence.text(pos+9) or ''))
            and (proof:=sequence.proof(pos,pos+9,scene,{guest,challenger}))):
        yield [*assignments(guest,first,second),*assignments(challenger,asks,assent)],proof,()


def witnessed_role_exchanges(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if len(quotes)==1 and (row:=sequence.row(pos,scene,1)):
            words = row.words()
            if row.before and HONORIFIC.search(words):
                yield from attendant_greeting(sequence,pos,scene,row)
            elif row.before and RESULTS_REQUEST.search(words):
                yield from repeats_report(sequence,pos,scene,row)
            elif row.after and TURNS_AWAY.search(row.after):
                yield from challenges_departing_guest(sequence,pos,scene,row)
        if len(quotes)==2 and (row:=sequence.row(pos,scene,2)):
            if EXPLAINS.search(row.words()):
                yield from requests_explanation(sequence,pos,scene,row)
            elif row.words(0).endswith('?') and row.words().endswith('?'):
                yield from attendant_replies(sequence,pos,scene,row)


CALLER_ANNOUNCED = re.compile(
    rf"\b(?:a (?:surprise |special )?caller)[—–: ]+(?:it[’\x27]s |this is )?"
    rf"(?P<name>{REPORT_NAME})(?=[,.!])[^\n]{{0,200}}\b(?:putting (?:him|her|them) through|on the line)\b")
CALLER_APPEARS = re.compile(
    rf"The (?:newsroom|studio|screen) (?:dissolved|faded)[—–;, ]+and up came "
    rf"(?P<name>{REPORT_NAME})[’\x27]s (?:smiling |grinning )?face\.")
SECTION_TITLE = re.compile(r'\d+\.\s+[A-Z].{1,105}')
INTRO_MESSAGE = re.compile(r'this is a message (?:to|for) my\b',re.I)
ON_SCREEN_REPORT = re.compile(r'[ \t]+(?P<subject>he|she) said\.[ \t]+',re.I)
ON_SCREEN_BEAT = re.compile(r'(?P<subject>He|She) (?:shrugged|paused|smirked|nodded|smiled|sighed)\.[ \t]*')
ON_SCREEN_END = re.compile(r'(?P<subject>He|She) (?:winked|waved|smiled)\.')
FADE_OUT = re.compile(r'The (?:scene|feed|image|screen) faded (?:out|to black)\.')

HOLDING = re.compile(
    rf"(?P<listener>{REPORT_NAME}) would(?:[’\x27]ve| have) [^.!?]{{5,65}} if "
    rf"(?P<speaker>{REPORT_NAME}) (?:hadn[’\x27]t been|wasn[’\x27]t) there holding (?P<object>him|her), calming (?P=object)\.")
QUIET_REASSURANCE = re.compile(
    r"[ \t]+(?P<subject>he|she) whispered, pressing (?:his|her) head to (?:his|hers)\b[^.!?]{2,90}\.")
NODS_SLOWLY = re.compile(rf'(?P<name>{REPORT_NAME}) nodded(?: slowly)?\.(?: Let out a tight breath\.)?')
CHEEK_TOUCH = re.compile(r"[ \t]*(?:He|She) rested a hand on (?:his|her) cheek\.[ \t]*")
REASSURING_INSTRUCTION = re.compile(r'\b(?:follow|stick to) the plan\b',re.I)
REASSURING_ACCEPTANCE = re.compile(r"I (?:won[’\x27]t|will|can|shall)[,.!]",re.I)

AFTER_PRACTICE = re.compile(
    rf'After (?:their|the) (?:last |final )?(?:session|practice|round) (?P<name>{REPORT_NAME}) '
    r'(?:shook (?:his|her) head|bent double)(?:, bent double)?, panting\.')
READY = re.compile(r"you(?:[’\x27]re| are) ready[,.!]",re.I)
NAMED_SAID = re.compile(rf'[ \t]*(?:said|asked|laughed) (?P<name>{REPORT_NAME})(?: [a-z]+ly)?(?=[,.;!?])[ \t]*')
WATCHING_REPORT = re.compile(
    rf'[ \t]+said (?P<name>{REPORT_NAME})(?: [a-z]+ly)?, watching (?:him|her)\.[ \t]*')
EYES_NARROW = re.compile(rf'(?P<name>{REPORT_NAME})[’\x27]s eyes narrowed\.')
SIMPLY_SAID = re.compile(r'[ \t]+(?P<subject>he|she) said simply\.[ \t]*')
DISMISSES_WORRY = re.compile(r"I (?:don[’\x27]t need to|am ready|know)[,.!]",re.I)

PAST = re.compile(r'(?:\d+|[A-Z][a-z]+) years? (?:ago|earlier)[.….]*')
REPEATED_CALL = re.compile(rf'(?P<name>{REPORT_NAME}),[ \t]+(?P=name)[!.]?[ \t]+(?:what|where|are|can)\b',re.I)
SURPRISE = re.compile(r'\bit[’\x27]s a surprise\b',re.I)
YOUNGER_COMPANION = re.compile(r'\bBeside (?:him|her) ran a (?:boy|girl) who (?:looked|resembled)\b',re.I)
CONTINUED_LESSON = re.compile(r'\b(?:working on your|teaching you|practicing)\b',re.I)
ASKS_ABOUT_GAME = re.compile(
    r"remember (?:(?:that|the) (?:little |old )?game|the second part of (?:our|the) [^.!?]{0,45}game)\b",re.I)
GAME_DETAILS = re.compile(r'\b(?:walking|standing|running) (?:along |on )?(?:the|a) (?:painted )?line\?',re.I)
HESITANT_ANSWER = re.compile(r'(?:um+|uh+|er+)[.,—–…]+',re.I)
CONFIRMING_ANSWER = re.compile(r'(?:yes|yeah|I remember)[.,!]',re.I)
CALLS_DOWN = re.compile(r"(?:c[’\x27]mon|please),? get down(?: from there)?[!.]",re.I)
RUNS_TOWARDS = re.compile(rf'[ \t]+(?P<name>{REPORT_NAME}) ran up to (?:him|her) and froze\b')
AFRAID = re.compile(r"you(?:[’\x27]re| are) (?:scaring|frightening) me\b",re.I)
PALES = re.compile(rf'(?P<name>{REPORT_NAME}) went pale\.[ \t]+(?:His|Her) smile dropped\.[ \t]*')
SHOWS_BALLS = re.compile(
    rf'(?P<name>{REPORT_NAME}) produced (?:some |a few )?[^.!?]{{0,35}}balls from (?:his|her) [^.!?]{{0,25}}pocket\.'
    r'[ \t]+Started juggling them\.[ \t]*')
LINE_GAME = re.compile(r'\b(?:dodgeball|catch|juggling) on (?:a|the) line\b',re.I)
NAMED_SCOLDING = re.compile(rf'[ \t]+(?:snapped|scolded) (?P<name>{REPORT_NAME})\.[ \t]*')
STILL_RANTING = re.compile(r'(?:His|Her) hand (?:motions|gestures)\b[^.!?]{0,60}\bas (?:he|she) ranted\.')
PURSES_LIPS = re.compile(rf'[ \t]+(?P<name>{REPORT_NAME}) pursed (?:his|her) lips\.[ \t]*')
QUIET_LISTENER = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:just )?(?:kept|stayed|remained) quiet[.,]')
WALKS_BACKWARD = re.compile(r'(?:He|She) turned around, started walking backward\.[ \t]+Closed (?:his|her) eyes\.')

CHECKS_IN = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:popped in|came in|stopped by) to check (?:up )?on (?P<object>him|her)\b')
CONCERNED_TAG = re.compile(
    r'[ \t]+(?P<subject>he|she) said\.[ \t]+(?P=subject) looked (?:a little )?worried\.[ \t]*',re.I)
CHECKS_WELLBEING = re.compile(r'(?:are )?you doing (?:okay|all right)(?: there)?\?',re.I)
REASSURING_NOD = re.compile(rf'(?P<name>{REPORT_NAME}) blinked, nodded\.[ \t]*')
CONFIDENT_REPLY = re.compile(r'I know you (?:will|can)\b',re.I)
REASSURING_PAT = re.compile(r'(?P<subject>He|She) gave (?:him|her) a pat on the (?:head|shoulder)\.[ \t]*')
ENCOURAGES = re.compile(r'(?:you )?(?:go get|go show|give)\b[^.!?]{2,38}[.!]',re.I)


def voiced_screen_message(sequence,pos,scene,row):
    if row.before.strip() or not INTRO_MESSAGE.match(row.words(0)):
        return
    face = sequence.text(pos-1) or ''
    if not (appearance:=CALLER_APPEARS.fullmatch(face)):
        return
    header = sequence.text(pos-2) or ''
    announcer = pos-3 if SECTION_TITLE.fullmatch(header) else pos-2
    announced = sequence.turns.get(announcer,())
    if not announced:
        return
    host_scene = announced[0]['scene']
    host = sequence.row(announcer,host_scene,len(announced))
    if not host or not (notice:=CALLER_ANNOUNCED.search(host.words())):
        return
    owner = person(sequence,scene,appearance)
    caller = person(sequence,scene,notice)
    short = appearance['name'].casefold()
    if not owner or (caller!=owner and not (caller is None and notice['name'].casefold().startswith(short+' '))):
        return
    first,second = row.parts
    if not (tag:=ON_SCREEN_REPORT.match(row.text,first['end'],second['start'])):
        return
    speech = [sequence.row(pos+i,scene,1) for i in range(1,4)]
    subject = tag['subject'].casefold()
    if any(not line or line.after.strip() or not (beat:=ON_SCREEN_BEAT.fullmatch(line.before))
           or beat['subject'].casefold()!=subject for line in speech):
        return
    end = ON_SCREEN_END.fullmatch(sequence.text(pos+4) or '')
    if (not end or end['subject'].casefold()!=subject
            or not FADE_OUT.fullmatch(sequence.text(pos+5) or '')):
        return
    if proof:=sequence.proof(pos-1,pos+5,scene,{owner}):
        yield assignments(owner,row,*speech),verified_parts((sequence.blocks[announcer],))+proof,()


def close_support(sequence,pos,scene,row):
    holding = HOLDING.fullmatch(sequence.text(pos-1) or '')
    encouragement = sequence.row(pos+1,scene,1)
    later = sequence.row(pos+3,scene,2)
    response = sequence.row(pos+4,scene,1)
    if (not holding or not QUIET_REASSURANCE.match(row.after)
            or not bare(encouragement) or not REASSURING_INSTRUCTION.search(encouragement.words())
            or not later or not response or not REASSURING_ACCEPTANCE.fullmatch(response.words())
            or not all(q.get('basis')=='explicit_reporting_clause' for q in (later.quotes[0],response.quotes[0]))):
        return
    giver,listener = later.quotes[0]['speaker'],sequence.owner(response)
    if (not giver or not listener or giver==listener
            or addressed_owners(holding['speaker'],sequence.names(scene))!={giver}
            or addressed_owners(holding['listener'],sequence.names(scene))!={listener}
            or listener!=person(sequence,scene,NODS_SLOWLY.fullmatch(sequence.text(pos+2) or ''))):
        return
    start,end = later.parts
    if CHEEK_TOUCH.search(later.text,start['end'],end['start']):
        if proof:=sequence.proof(pos-1,pos+4,scene,{giver,listener}):
            yield assignments(giver,row),proof,()


def coaching_feedback(sequence,pos,scene,row):
    coach = person(sequence,scene,AFTER_PRACTICE.fullmatch(sequence.text(pos-1) or ''))
    question = sequence.row(pos+3,scene,2)
    answer = sequence.row(pos+5,scene,2)
    trainee = person(sequence,scene,NODS_SLOWLY.fullmatch(sequence.text(pos+1) or ''))
    if (not coach or not trainee or coach==trainee or not question or not answer
            or not READY.fullmatch(row.words(0)) or row.before.strip()
            or not DISMISSES_WORRY.fullmatch(answer.words(0)) or 'fear' not in answer.words().casefold()
            or not question.words().endswith('.') or 'prepared' not in question.words().casefold()
            or trainee!=person(sequence,scene,EYES_NARROW.fullmatch(sequence.text(pos+4) or ''))):
        return
    q1,q2 = question.parts
    a1,a2 = answer.parts
    first,second = row.parts
    opening = ON_SCREEN_REPORT.fullmatch(row.text,first['end'],second['start'])
    closing = SIMPLY_SAID.fullmatch(answer.text,a1['end'],a2['start'])
    if (opening and closing and coach==person(sequence,scene,WATCHING_REPORT.fullmatch(question.text,q1['end'],q2['start']))
            and (proof:=sequence.proof(pos-1,pos+5,scene,{coach,trainee}))):
        yield [*assignments(coach,row),*assignments(trainee,answer)],proof,()


def check_on_guest(sequence,pos,scene,row):
    visit = CHECKS_IN.match(sequence.text(pos-1) or '')
    response = sequence.row(pos+1,scene,1)
    support = sequence.row(pos+3,scene,1)
    farewell = sequence.row(pos+4,scene,1)
    if (not visit or not CHECKS_WELLBEING.fullmatch(row.words())
            or not response or response.quotes[0].get('basis')!='explicit_reporting_clause'
            or not support or not CONFIDENT_REPLY.match(support.words())
            or not farewell or not ENCOURAGES.match(farewell.words())
            or (sequence.text(pos+2) or '') not in ('That was all.','He said no more.','She said no more.')):
        return
    visitor = person(sequence,scene,visit)
    guest = sequence.owner(response)
    first,second = row.parts
    tag = CONCERNED_TAG.fullmatch(row.text,first['end'],second['start'])
    farewell_beat = REASSURING_PAT.fullmatch(farewell.before)
    if (visitor and guest and visitor!=guest and visitor==person(sequence,scene,REASSURING_NOD.fullmatch(support.before))
            and tag and farewell_beat and tag['subject'].casefold()==farewell_beat['subject'].casefold()
            and (proof:=sequence.proof(pos-1,pos+4,scene,{visitor,guest}))):
        yield assignments(visitor,row,support,farewell),proof,()


def lesson_speaker(sequence,scene,row):
    if row:
        first,second = row.parts
        return person(sequence,scene,NAMED_SAID.match(row.text,first['end'],second['start']))


def starts_past_lesson(sequence,pos,scene,row):
    address = REPEATED_CALL.match(row.words())
    promise = sequence.row(pos+1,scene,1)
    instruction = sequence.row(pos+4,scene,2)
    question = sequence.row(pos+5,scene,1)
    if (not address or not PAST.fullmatch(sequence.text(pos-1) or '')
            or not bare(promise) or not SURPRISE.search(promise.words())
            or not YOUNGER_COMPANION.search(sequence.text(pos+2) or '')
            or not instruction or not CONTINUED_LESSON.search(instruction.words())
            or not question or question.quotes[0].get('basis')!='explicit_reporting_clause'
            or not question.words().endswith('?')):
        return
    coach = person(sequence,scene,address)
    learner = sequence.owner(question)
    if coach and learner and coach!=learner and coach==lesson_speaker(sequence,scene,instruction):
        if proof:=sequence.proof(pos,pos+5,scene,{coach,learner}):
            yield assignments(learner,row),verified_parts((sequence.blocks[pos-1],))+proof,()


def clarifies_game(sequence,pos,scene,row):
    reminder = sequence.row(pos-2,scene,2)
    hesitant,confirmation = (sequence.row(pos+i,scene,1) for i in (-1,1))
    if (not reminder or not ASKS_ABOUT_GAME.match(reminder.words())
            or not hesitant or not HESITANT_ANSWER.fullmatch(hesitant.words())
            or not confirmation or not CONFIRMING_ANSWER.fullmatch(confirmation.words())):
        return
    learner = sequence.owner(confirmation)
    coach = lesson_speaker(sequence,scene,reminder)
    if (coach and learner and coach!=learner and sequence.owner(hesitant)==learner
            and all(q['basis']=='explicit_reporting_clause' for q in (hesitant.quotes[0],confirmation.quotes[0]))
            and (proof:=sequence.proof(pos-2,pos+1,scene,{coach,learner}))):
        yield assignments(coach,row),proof,()


def calls_from_below(sequence,pos,scene,row):
    caution = sequence.row(pos-3,scene,1)
    response = sequence.row(pos-2,scene,2)
    first,second = row.parts
    if (not caution or caution.quotes[0].get('basis')!='explicit_reporting_clause'
            or not response or not response.words().endswith('?')
            or not WALKS_BACKWARD.fullmatch(sequence.text(pos-1) or '')
            or not AFRAID.match(row.words())):
        return
    learner = person(sequence,scene,RUNS_TOWARDS.match(row.text,first['end'],second['start']))
    coach = lesson_speaker(sequence,scene,response)
    if (learner and coach and learner!=coach and sequence.owner(caution)==learner
            and (proof:=sequence.proof(pos-3,pos,scene,{coach,learner}))):
        yield [(row.quotes[0],learner)],proof,()


def demonstrates_game(sequence,pos,scene,row):
    reminder = sequence.row(pos-1,scene,2)
    demonstration = sequence.row(pos+1,scene,1)
    starts_answer = sequence.row(pos+2,scene,2)
    if (not reminder or not ASKS_ABOUT_GAME.search(reminder.words())
            or not demonstration or not LINE_GAME.search(demonstration.words())
            or not starts_answer or starts_answer.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    learner = person(sequence,scene,PALES.fullmatch(row.before))
    coach = person(sequence,scene,SHOWS_BALLS.fullmatch(demonstration.before))
    if (learner and coach and learner!=coach and starts_answer.quotes[0]['speaker']==learner
            and coach==lesson_speaker(sequence,scene,reminder)
            and (proof:=sequence.proof(pos-1,pos+2,scene,{learner,coach}))):
        yield [*assignments(learner,row),*assignments(coach,demonstration)],proof,()


def continues_reprimand(sequence,pos,scene,row):
    earlier = sequence.row(pos-2,scene,2)
    silence = sequence.text(pos+1) or ''
    if (not earlier or not STILL_RANTING.fullmatch(sequence.text(pos-1) or '')
            or not (quiet:=QUIET_LISTENER.match(silence))
            or not re.search(r"\b(?:didn[’\x27]t|did not) say a word\b",silence,re.I)):
        return
    first,second = row.parts
    e1,e2 = earlier.parts
    reprimands = person(sequence,scene,NAMED_SCOLDING.fullmatch(earlier.text,e1['end'],e2['start']))
    actor = person(sequence,scene,PURSES_LIPS.fullmatch(row.text,first['end'],second['start']))
    listener = person(sequence,scene,quiet)
    if actor and actor==reprimands and listener and listener!=actor:
        if proof:=sequence.proof(pos-2,pos+1,scene,{actor,listener}):
            yield assignments(actor,row),proof,()


def witnessed_situated_dialogue(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if len(quotes)==1 and (row:=sequence.row(pos,scene,1)):
            if row.after and QUIET_REASSURANCE.match(row.after):
                yield from close_support(sequence,pos,scene,row)
            elif row.before and HESITANT_ANSWER.fullmatch(row.words()):
                yield from demonstrates_game(sequence,pos,scene,row)
            elif bare(row) and REPEATED_CALL.match(row.words()):
                yield from starts_past_lesson(sequence,pos,scene,row)
            elif bare(row) and GAME_DETAILS.search(row.words()):
                yield from clarifies_game(sequence,pos,scene,row)
        if len(quotes)==2 and (row:=sequence.row(pos,scene,2)):
            if INTRO_MESSAGE.match(row.words(0)):
                yield from voiced_screen_message(sequence,pos,scene,row)
            elif READY.fullmatch(row.words(0)):
                yield from coaching_feedback(sequence,pos,scene,row)
            elif CHECKS_WELLBEING.fullmatch(row.words()):
                yield from check_on_guest(sequence,pos,scene,row)
            elif CALLS_DOWN.fullmatch(row.words(0)):
                yield from calls_from_below(sequence,pos,scene,row)
            elif row.words(0).count('!') and row.words().startswith(('We','I')):
                yield from continues_reprimand(sequence,pos,scene,row)
