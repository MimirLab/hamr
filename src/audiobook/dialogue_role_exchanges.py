"""Resolve short turns through a printed relationship or a repeated report."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners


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
