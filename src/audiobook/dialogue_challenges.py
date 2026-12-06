"""Attribute a public challenge, its rebuttal, and the resulting reprimand."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_explanations import FIRST_PERSON
from .dialogue_exchange import SECOND_PERSON
from .dialogue_role_exchanges import person


IDENTIFIED_OBJECTOR = re.compile(
    rf'[ \t]*An? (?:[a-z-]+ ){{1,4}}(?:man|woman|boy|girl) (?:snorted|scoffed)\.[ \t]+'
    rf'(?:His|Her) name was (?P<name>{REPORT_NAME}), and (?:he|she) was\b[^“”"\r\n]{{12,380}}[.!][ \t]*')
BIOGRAPHICAL_REFERENCE = re.compile(r"(?:[’\x27]s (?:retinue|staff|father|mother)| (?:losing|winning))\b")
DISMISSES = re.compile(r'(?:oh[, ]+)?(?:please|nonsense)[.!]',re.I)
KEEPS_SPEAKING = re.compile(r'\b(?:made|encouraged) (?:him|her) (?:want )?to keep (?:spouting|talking|speaking)\.[ \t]*$',re.I)
SCOFF = re.compile(r'[ \t]*(?:He|She) (?:snorted|scoffed)\.[ \t]*')
COUNTERS = re.compile(r'(?:really|is that so|you think so)\?',re.I)
SMIRKS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:smirked|scoffed)\.[ \t]*')
FROWNS = re.compile(rf'(?P<name>{REPORT_NAME}) (?:frowned|glared)\.[ \t]*')
STARTS_RESPONSE = re.compile(r'I[—–]',re.I)
SUPPLIES_ANSWER = re.compile(r"the answer(?:[’\x27]s| is) (?:simple|obvious)[.!]",re.I)
TURNS_TO_CROWD = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) turned from (?P<listener>{REPORT_NAME}), '
    r'(?:looking|turning) to (?:the crowd|the audience|the others)\b[^.!?]{0,80}\.[ \t]*')
SPLUTTERS = re.compile(rf'(?:Poor )?(?P<name>{REPORT_NAME}) was left there (?:spluttering|stammering)\b[^.!?]{{0,40}}\.[ \t]*')
DENIES = re.compile(r"(?:wouldn[’\x27]t|would never|that[’\x27]s (?:just )?not true)\b",re.I)

CUTS_OFF = re.compile(
    rf'(?P<listener>{REPORT_NAME}) tried (?:saying|to say|to speak) (?:more|again), but '
    rf'(?P<name>{REPORT_NAME}) cut (?:him|her) off\.[ \t]*')
SHRUGS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:shrugged|smirked)\.[ \t]*')
ATTRIBUTES_CLAIM = re.compile(r'\b(?:he|she) (?:told|said (?:it )?to) me\b',re.I)
SHAKES_HEAD = re.compile(rf'(?P<name>{REPORT_NAME}) was [^.!?]{{4,50}}[—–]then (?:he|she) shook (?:his|her) head\.')
CRIES = re.compile(r'[ \t]*(?:he|she) (?:cried|protested|wailed)\.[ \t]*',re.I)
TAKE_IT_BACK = re.compile(r'\btake that back[.!]',re.I)
EXPRESSION = re.compile(rf'Now a (?:sly|wicked|cunning) expression came over (?P<name>{REPORT_NAME})[’\x27]s face\.[ \t]*')
WAGER = re.compile(r"\bif\b[^.!?]{3,95},[ \t]+I[’\x27]ll take back\b.+\b(?:you give me|you owe me)\b",re.I)
ACCEPTS = re.compile(r'(?:deal|agreed)[.!]',re.I)
TRUSTS_ABSENT_PERSON = re.compile(
    rf'[.!][ \t]+(?:He|She) knew (?P<name>{REPORT_NAME}) would never let (?:him|her) down\.[ \t]*$')

VOICE_JOINS = re.compile(r'[ \t]*came a (?:cold|calm|deep|quiet),?[ \t]*(?:calm|cold|low|deep|quiet)?[ \t]*voice\.[ \t]*')
SEES_APPROACH = re.compile(
    rf'(?P<listener>{REPORT_NAME}) (?:blinked|looked up)\. So did (?P<name>{REPORT_NAME})\.[ \t]+'
    r'They turned[—–]and found (?:an? )?(?:man|woman|figure) (?:striding|walking|stepping) toward them\.')
GREETS_SUPERIOR = re.compile(rf'(?:Lord|Lady|Captain|Sir) (?P<name>{REPORT_NAME})[!.]')
CRITICIZES = re.compile(r"\b(?:what nonsense is this|what is the meaning of this|what are you doing)\?",re.I)
EYES_FLARE = re.compile(r'(?:His|Her) eyes (?:flared|flashed|narrowed)\.[ \t]*')
SPEAKS_FOR_LEADER = re.compile(r'\b(?:you represent (?:me|our)|my retinue|on my behalf)\b',re.I)
KEEPS_REBUKING = re.compile(rf'\bBut (?P<name>{REPORT_NAME}) (?:wasn[’\x27]t done|was not done|kept speaking)\.[ \t]*')
DEFENSE_FAILS = re.compile(rf'(?P<name>{REPORT_NAME}) couldn[’\x27]t even defend (?:himself|herself)\b')
PLEADS = re.compile(r'(?:my lord|my lady|captain)[!,.]',re.I)
I_FAILED = re.compile(r"\bI[’\x27]ve failed you\b",re.I)


def opens_challenge(sequence,pos,scene,row):
    left,right = row.parts
    reply = sequence.row(pos+1,scene,1)
    reiteration = sequence.row(pos+2,scene,2)
    role = person(sequence,scene,IDENTIFIED_OBJECTOR.fullmatch(row.text,left['end'],right['start']))
    listener = sequence.owner(reply)
    references = {owner for start,end,owner in sequence.subjects(pos,scene)
                  if left['end']<=start<end<right['start'] and BIOGRAPHICAL_REFERENCE.match(row.text,end)}
    if (role and listener and role!=listener and reiteration and not row.before.strip() and not row.after.strip()
            and reiteration.quotes[0]['speaker']==role and reiteration.quotes[0].get('basis')=='explicit_reporting_clause'
            and reply.quotes[0].get('basis')=='explicit_reporting_clause'
            and (proof:=sequence.proof(pos,pos+2,scene,{role,listener,*references}))):
        yield assignments(role,row),proof,()


def continues_challenge(sequence,pos,scene,row):
    previous = sequence.row(pos-2,scene,2)
    if not previous or not KEEPS_SPEAKING.search(sequence.text(pos-1) or ''):
        return
    left,right = row.parts
    source = previous.quotes[0]
    role = source['speaker']
    if (role and source.get('basis')=='explicit_reporting_clause' and not row.before.strip() and not row.after.strip()
            and SCOFF.fullmatch(row.text,left['end'],right['start'])
            and (proof:=sequence.proof(pos-2,pos,scene,{role}))):
        yield assignments(role,row),proof,()


def answers_own_question(sequence,pos,scene,row):
    earlier = sequence.row(pos-1,scene,1)
    stammer = sequence.row(pos+1,scene,1)
    resumption = sequence.row(pos+2,scene,2)
    defense = sequence.row(pos+4,scene,1)
    if (not earlier or not bare(stammer) or not STARTS_RESPONSE.fullmatch(stammer.words()) or not resumption
            or not SUPPLIES_ANSWER.fullmatch(resumption.words(0)) or not defense or not DENIES.search(defense.words())
            or not row.words().endswith('?') or not SECOND_PERSON.search(row.words())):
        return
    first,second = row.parts
    left,right = resumption.parts
    speaker = person(sequence,scene,SMIRKS.fullmatch(row.text,first['end'],second['start']))
    listener = person(sequence,scene,FROWNS.fullmatch(earlier.before))
    stage = TURNS_TO_CROWD.fullmatch(resumption.text,left['end'],right['start'])
    if (speaker and listener and speaker!=listener and speaker==person(sequence,scene,stage)
            and person(sequence,scene,{'name':stage['listener']})==listener
            and listener==person(sequence,scene,SPLUTTERS.fullmatch(defense.before))
            and (proof:=sequence.proof(pos-1,pos+4,scene,{speaker,listener}))):
        yield [*assignments(speaker,row,resumption),*assignments(listener,stammer,defense)],proof,()


def interrupted_denial(sequence,pos,scene,row):
    denial = sequence.row(pos+1,scene,2)
    terms = sequence.row(pos+2,scene,1)
    consent = sequence.row(pos+3,scene,1)
    interrupt = CUTS_OFF.fullmatch(sequence.text(pos-1) or '')
    if (not interrupt or not denial or not terms or not consent or not ATTRIBUTES_CLAIM.search(row.words())
            or not DENIES.search(denial.words(0)) or not TAKE_IT_BACK.search(denial.words())
            or not WAGER.search(terms.words()) or not ACCEPTS.fullmatch(consent.words())
            or consent.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    left,right = denial.parts
    speaker = person(sequence,scene,interrupt)
    listener = person(sequence,scene,SHAKES_HEAD.match(denial.before))
    reference = person(sequence,scene,TRUSTS_ABSENT_PERSON.search(consent.after))
    if (speaker and listener and speaker!=listener and consent.quotes[0]['speaker']==listener
            and speaker==person(sequence,scene,SHRUGS.fullmatch(row.after))
            and speaker==person(sequence,scene,EXPRESSION.fullmatch(terms.before))
            and person(sequence,scene,{'name':interrupt['listener']})==listener
            and CRIES.fullmatch(denial.text,left['end'],right['start'])
            and (proof:=sequence.proof(pos-1,pos+3,scene,{speaker,listener,reference}-{None}))):
        yield [*assignments(speaker,row,terms),*assignments(listener,denial)],proof,()


def arriving_superior(sequence,pos,scene,row):
    greeting = sequence.row(pos+2,scene,2)
    warning = sequence.row(pos+4,scene,2)
    entrance = SEES_APPROACH.match(sequence.text(pos+1) or '')
    if (not greeting or not warning or not entrance or not CRITICIZES.fullmatch(row.words())
            or not SPEAKS_FOR_LEADER.search(warning.words()) or not VOICE_JOINS.fullmatch(row.after)):
        return
    speaker = person(sequence,scene,GREETS_SUPERIOR.fullmatch(greeting.words(0)))
    listener = person(sequence,scene,entrance)
    other = person(sequence,scene,{'name':entrance['listener']})
    if (speaker and listener and other and len({speaker,listener,other})==3
            and warning.quotes[0]['speaker']==speaker and greeting.quotes[0]['speaker']==listener
            and all(q.get('basis')=='explicit_reporting_clause' for q in (warning.quotes[0],greeting.quotes[0]))
            and (proof:=sequence.proof(pos,pos+4,scene,{speaker,listener,other}))):
        yield assignments(speaker,row),proof,()


def continues_reprimand(sequence,pos,scene,row):
    earlier = sequence.row(pos-1,scene,2)
    protest = sequence.row(pos+1,scene,1)
    resumes = sequence.row(pos+2,scene,2)
    if (not earlier or not protest or not resumes or not SPEAKS_FOR_LEADER.search(row.words())
            or not EYES_FLARE.fullmatch(row.before)):
        return
    superior,attendant = earlier.quotes[0]['speaker'],protest.quotes[0]['speaker']
    if (superior and attendant and superior!=attendant and superior==resumes.quotes[0]['speaker']
            and superior==person(sequence,scene,KEEPS_REBUKING.search(protest.after))
            and all(q.get('basis')=='explicit_reporting_clause' for q in (earlier.quotes[0],protest.quotes[0],resumes.quotes[0]))
            and (proof:=sequence.proof(pos-1,pos+2,scene,{superior,attendant}))):
        yield assignments(superior,row),proof,()


def pleads_after_reprimand(sequence,pos,scene,row):
    response = sequence.row(pos+1,scene,2)
    second_plea = sequence.row(pos+2,scene,2)
    if (not response or not second_plea or not PLEADS.fullmatch(row.words(0)) or not I_FAILED.search(row.words())
            or not PLEADS.search(second_plea.words(0))):
        return
    first,last = row.parts
    attendant = person(sequence,scene,DEFENSE_FAILS.search(row.before))
    superior = response.quotes[0]['speaker']
    if (attendant and superior and attendant!=superior and second_plea.quotes[0]['speaker']==attendant
            and all(q.get('basis')=='explicit_reporting_clause' for q in (response.quotes[0],second_plea.quotes[0]))
            and CRIES.fullmatch(row.text,first['end'],last['start'])
            and (proof:=sequence.proof(pos,pos+2,scene,{attendant,superior}))):
        yield assignments(attendant,row),proof,()


def witnessed_challenges(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if (row:=sequence.row(pos,scene,2)):
            if DISMISSES.fullmatch(row.words(0)):
                yield from opens_challenge(sequence,pos,scene,row)
            elif COUNTERS.fullmatch(row.words(0)):
                yield from answers_own_question(sequence,pos,scene,row)
            elif PLEADS.fullmatch(row.words(0)):
                yield from pleads_after_reprimand(sequence,pos,scene,row)
            elif not row.before.strip():
                yield from continues_challenge(sequence,pos,scene,row)
        elif (row:=sequence.row(pos,scene,1)):
            if VOICE_JOINS.fullmatch(row.after):
                yield from arriving_superior(sequence,pos,scene,row)
            elif EYES_FLARE.fullmatch(row.before):
                yield from continues_reprimand(sequence,pos,scene,row)
            elif SHRUGS.fullmatch(row.after) and FIRST_PERSON.search(row.words()):
                yield from interrupted_denial(sequence,pos,scene,row)
