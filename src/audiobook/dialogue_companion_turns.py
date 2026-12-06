"""Keep speaking companions through a witnessed action or change in topic."""

import re

from .cast_conversation import (ASKS_FOR_DETAILS, _decline_after, _opening_before,
                                reciprocal_reply)
from .cast_sequence import (ACKNOWLEDGMENT, DIRECTIVE, INTENT, MOVES_TO_ACT, REACTS_TO_PERSON,
                            RISING_QUESTION, assignments, bare, tagged, warning_sequence)
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners, compatible, vocative
from .dialogue_explanations import FIRST_PERSON
from .dialogue_exchange import SECOND_PERSON
from .dialogue_role_exchanges import person


JOINT_APPROACH = re.compile(rf'(?:^|(?<=[.!?]) )(?P<name>{REPORT_NAME}) checked (?:it|him|her) out as they got close\.$')
INSPECTION = re.compile(r'(?:\([^)]{2,36}\)|(?:Essence )?Level \d+|\[(?:Rare|Common|Uncommon|Epic)\])\s*$')
NAMED_REPORT = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:said|asked|was saying|called|shouted)\.[ \t]*')
HUMS_WHILE_WALKING = re.compile(rf'(?<=\. )(?P<name>{REPORT_NAME}) hummed(?: [a-z]+ly)?\.$')
ENCOUNTER = re.compile(rf'(?:Instantly, )?(?P<name>{REPORT_NAME}) (?:drew|raised|readied) (?:his|her) [\w -]{{2,24}}\.[ \t]*')
TAUNT_LAUGH = re.compile(rf'(?P<name>{REPORT_NAME}) (?:cackled|guffawed|sneered)\.[ \t]*')
LICKS_LIPS = re.compile(r'(?P<actor>He|She) licked (?:his|her) lips\.[ \t]*')
SWEEPS_ARMS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) swept (?:his|her) arms? (?:over|across|around) [^.!?]{{3,100}}\.[ \t]*')
PURSING_REPORT = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME}), lips pursed\.[ \t]*')
REACTION_ASIDE = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME}), grinning [^.!?]{{2,65}}\.[ \t]*')
SHOWS_TOKEN = re.compile(r'[ \t]*(?:He|She) (?:ripped open|opened|undid) [^.!?]{4,65} and showed [^.!?]{3,75}\.[ \t]*')
WATCHING = re.compile(r'\b(?:boss|master|captain|commander) is watching[.!]',re.I)


def plans_action(sequence,pos,scene,question):
    asker = sequence.owner(question)
    reply,echo,acts = (sequence.row(pos+i,scene,1) for i in range(1,4))
    if (not asker or question.quotes[0].get('basis')!='explicit_reporting_clause'
            or not question.words().endswith('?') or not reply or reply.before.strip()
            or not (report:=tagged(reply)) or not INTENT.match(reply.words())
            or not bare(echo) or not RISING_QUESTION.fullmatch(echo.words())
            or not acts or acts.after.strip() or not (move:=MOVES_TO_ACT.fullmatch(acts.before))
            or move['actor'].casefold()!=report['actor'].casefold() or not DIRECTIVE.match(acts.words())):
        return
    for anchor in range(pos-2,max(-1,pos-13),-1):
        if sequence.turns.get(anchor):
            return
        text = sequence.text(anchor) or ''
        if match:=JOINT_APPROACH.search(text):
            actor = person(sequence,scene,match)
            seen_inspection = any(INSPECTION.search(sequence.text(i) or '') for i in range(anchor+1,pos))
            if (actor and actor!=asker and seen_inspection and compatible(sequence.roles[actor],report['actor'].casefold())
                    and (proof:=sequence.proof(anchor,pos+3,scene,{asker,actor}))):
                yield [*assignments(actor,reply,acts),*assignments(asker,echo)],proof,()
            return


def reacts_to_return(sequence,pos,scene,line):
    answer,react = (sequence.row(pos+i,scene,1) for i in (1,2))
    stage = sequence.text(pos-1) or ''
    if (line.before.strip() or line.after.strip() or not FIRST_PERSON.search(line.words(0))
            or not SECOND_PERSON.search(line.words()) or not (tag:=tagged(line))
            or not bare(answer) or not ACKNOWLEDGMENT.fullmatch(answer.words())
            or not bare(react) or not FIRST_PERSON.search(react.words()) or not SECOND_PERSON.search(react.words())):
        return
    observers = {role for _,end,role in sequence.subjects(pos-1,scene) if REACTS_TO_PERSON.match(stage,end)}
    if len(observers)!=1:
        return
    observer, = observers
    if not compatible(sequence.roles[observer],tag['actor'].casefold()):
        return
    for anchor in range(pos-2,max(-1,pos-14),-1):
        if not sequence.turns.get(anchor):
            continue
        earlier = sequence.row(anchor,scene,1)
        if earlier and observer==person(sequence,scene,NAMED_REPORT.fullmatch(earlier.after)):
            listener = vocative(earlier.words().rstrip('—–'),sequence.names(scene))
            if listener and listener!=observer and (proof:=sequence.proof(anchor,pos+2,scene,{observer,listener})):
                yield [*assignments(observer,line,react),*assignments(listener,answer)],proof,()
        return


def talks_while_walking(sequence,pos,scene):
    companion = person(sequence,scene,HUMS_WHILE_WALKING.search(sequence.text(pos-1) or ''))
    answer,remark,offer = (sequence.row(pos+i,scene,1) for i in (4,5,6))
    response = sequence.row(pos+21,scene,1)
    if not companion or not answer or not remark or not offer or not response:
        return
    guide = person(sequence,scene,ENCOUNTER.fullmatch(response.before))
    if (not guide or guide==companion or not DIRECTIVE.match(response.words())
            or not (speakers:=reciprocal_reply(answer,remark,offer))
            or not compatible(sequence.roles[companion],speakers[0]) or not compatible(sequence.roles[guide],speakers[1])
            or not (proof:=sequence.proof(pos-1,pos+21,scene,{companion,guide}))):
        return
    groups = [sequence.turns[pos+i] for i in range(11) if sequence.turns.get(pos+i)]
    if len(groups)!=10 or groups[4]!=list(answer.quotes):
        return

    def row(group):
        return sequence.row(sequence.order[group[0]['parts'][0]['block']],scene,len(group))

    opening = _opening_before(groups,4,row,*speakers,sequence.order)
    ending = _decline_after(groups,4,row,sequence.blocks,sequence.order,speakers[0])
    if opening and opening[0]==pos and ending:
        _,request,explanation,clarification = opening
        warning_pos,decline,_ = ending
        yield [*((q,companion) for q in (*request,*clarification,*decline)),
               *((q,guide) for q in explanation),*assignments(companion,remark),
               *assignments(guide,answer,offer)],proof,()
        for turns,_,replaceable in warning_sequence(sequence,warning_pos,scene,witnessed_pair=(companion,guide)):
            yield turns,proof,replaceable


def continues_taunt(sequence,pos,scene,line):
    reply = sequence.row(pos+1,scene,1)
    resumes = sequence.row(pos+3,scene,2)
    if (not reply or not resumes or not LICKS_LIPS.fullmatch(reply.before)
            or not all(SECOND_PERSON.search(row.words()) for row in (line,reply,resumes))
            or not resumes.words().endswith('?')):
        return
    speaker = person(sequence,scene,TAUNT_LAUGH.fullmatch(line.before))
    a,b = resumes.parts
    if (speaker and speaker==person(sequence,scene,SWEEPS_ARMS.fullmatch(resumes.text,a['end'],b['start']))
            and (proof:=sequence.proof(pos,pos+3,scene,{speaker}))):
        yield assignments(speaker,line,reply,resumes),proof,()


def continues_challenge(sequence,pos,scene,line):
    first,second,*last = line.parts
    report = (REACTION_ASIDE if last else PURSING_REPORT).fullmatch(line.text,first['end'],second['start'])
    speaker = person(sequence,scene,report)
    if (not speaker or speaker!=line.quotes[0]['speaker']
            or line.quotes[0].get('basis')!='explicit_reporting_clause'
            or not FIRST_PERSON.search(line.words(0)) and not FIRST_PERSON.search(line.words(1))):
        return
    if last:
        if (not line.words(1).endswith(('—','–')) or not SHOWS_TOKEN.fullmatch(line.text,second['end'],last[0]['start'])
                or not WATCHING.search(line.words(2))):
            return
    elif not line.words(1).endswith('?'):
        return
    if proof:=sequence.proof(pos,pos,scene,{speaker}):
        yield assignments(speaker,line),proof,()


def witnessed_companions(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if (line:=sequence.row(pos,scene,1)):
            if line.words().endswith('?'):
                yield from plans_action(sequence,pos,scene,line)
            elif TAUNT_LAUGH.fullmatch(line.before):
                yield from continues_taunt(sequence,pos,scene,line)
        elif (line:=sequence.row(pos,scene,2)):
            if ASKS_FOR_DETAILS.match(line.words(0)):
                yield from talks_while_walking(sequence,pos,scene)
            else:
                yield from reacts_to_return(sequence,pos,scene,line)
                yield from continues_challenge(sequence,pos,scene,line)
        elif (line:=sequence.row(pos,scene,3)):
            yield from continues_challenge(sequence,pos,scene,line)



PROMISES_CAUTION = re.compile(
    rf'(?:Still,[ \t]+)?(?P<name>{REPORT_NAME}) told (?P<partner>{REPORT_NAME}) (?:he|she) would be careful\.')
SUPPORT_DIFFICULTY = re.compile(r'\bmakes it harder for us to (?:support|heal|help) you\b',re.I)
CONTINUES_HEALING = re.compile(
    r'[ \t]+she said\.[ \t]+She was still (?:holding him and )?(?:healing|treating) him\.')
DISTANCE_PROBLEM = re.compile(r"we (?:can[’\x27]t|cannot) get close\b.*\b(?:heal|treat|help) you\b",re.I)
OFFERS_BACKUP = re.compile(r'let us (?:back you up|help you)[,.!]',re.I)
WORK_TOGETHER = re.compile(r'\bwe work (?:closer )?together\b',re.I)
EARNEST_REPORT = re.compile(r'[ \t]+she said(?: earnestly)?\.[ \t]*')
ACCEPTS_HELP = re.compile(r'(?:sure|okay|all right)[,.!]',re.I)
ACCEPTANCE_REPORT = re.compile(r'[ \t]+he said\.[ \t]*')
THEORIST = re.compile(rf'(?P<name>{REPORT_NAME})(?:,[ \t]+as always,)? had (?:a few |some |two )?theories\.')
FIRST_THEORY = re.compile(r'\bThe first was that\b')
SECOND_THEORY = re.compile(r'The second[—–:][ \t]*')
COUNTS_THEORIES = re.compile(r'[ \t]+she said, holding up (?:a|another|two) fingers?\.[ \t]*')


def asks_to_work_together(sequence,pos,scene,row):
    promise = PROMISES_CAUTION.match(sequence.text(pos-1) or '')
    listener = person(sequence,scene,promise)
    if not listener or not CONTINUES_HEALING.match(row.after):
        return
    helpers = addressed_owners(promise['partner'],sequence.names(scene))
    if len(helpers)!=1 or listener in helpers:
        return
    helper, = helpers
    reason,offer,accepts = (sequence.row(pos+i,scene,count) for i,count in ((1,1),(2,2),(3,1)))
    if (not bare(reason) or not offer or not accepts or offer.before.strip() or offer.after.strip()
            or not DISTANCE_PROBLEM.match(reason.words()) or not OFFERS_BACKUP.fullmatch(offer.words(0))
            or not WORK_TOGETHER.search(offer.words()) or not ACCEPTS_HELP.fullmatch(accepts.words())
            or accepts.before.strip() or not ACCEPTANCE_REPORT.fullmatch(accepts.after)):
        return
    first,second = offer.parts
    if EARNEST_REPORT.fullmatch(offer.text,first['end'],second['start']):
        if proof:=sequence.proof(pos-1,pos+3,scene,{helper,listener}):
            yield assignments(helper,row,reason,offer)+assignments(listener,accepts),proof,()


def gives_second_theory(sequence,pos,scene,row):
    previous = sequence.text(pos-1) or ''
    theory = THEORIST.search(previous)
    thinker = person(sequence,scene,theory)
    first,second = row.parts
    if (thinker and FIRST_THEORY.search(previous,theory.end())
            and COUNTS_THEORIES.fullmatch(row.text,first['end'],second['start'])
            and not row.after.strip()
            and (proof:=sequence.proof(pos-1,pos,scene,{thinker}))):
        yield assignments(thinker,row),proof,()


def witnessed_companion_explanations(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if len(quotes)==1 and (row:=sequence.row(pos,scene,1)) and SUPPORT_DIFFICULTY.search(row.words()):
            yield from asks_to_work_together(sequence,pos,scene,row)
        if len(quotes)==2 and (row:=sequence.row(pos,scene,2)) and SECOND_THEORY.fullmatch(row.before):
            yield from gives_second_theory(sequence,pos,scene,row)
