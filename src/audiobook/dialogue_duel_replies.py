"""Keep voiced injuries and concessions with the duelist introduced in the source."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


PRESENTS_NAME = re.compile(rf"(?:The name[’\x27]s|My name is) (?P<name>{REPORT_NAME})\.")
CALLS_OUT = re.compile(rf'[ \t]+(?:cried|called|shouted) (?P<name>{REPORT_NAME})\.')
GETS_UP_AND_CRIES = re.compile(
    rf'(?P<name>{REPORT_NAME})(?:,[ \t]+meanwhile,)? had scrambled back up\.[ \t]+He cried out,[ \t]*')
ASKS_FOR_TIMEOUT = re.compile(r'time out![ \t]+I (?:quit|yield|give up)[.!]',re.I)
GLARES_AT_OPPONENT = re.compile(rf'He (?:shot|gave) (?P<name>{REPORT_NAME}) a scathing glare\.[ \t]*')
MISSES_HIS_CHANCE = re.compile(r"no fair[.!][ \t]+you didn[’\x27]t let me finish[.!]",re.I)
NAMED_FALL = re.compile(rf'(?P<name>{REPORT_NAME}) screamed, falling over\.')
LOOKS_AT_ATTACKER = re.compile(rf'\bThen he looked at (?P<name>{REPORT_NAME}),[^.!?]{{3,75}} and screeched,[ \t]*$')
HIT_REPROACH = re.compile(r'you hit me[.!]',re.I)
OUTRAGE = re.compile(r'how dare you[—–]',re.I)
STRUCK_AGAIN = re.compile(rf'(?P<name>{REPORT_NAME}) slapped him again\.')
STANDS_IN_TEARS = re.compile(rf'(?P<name>{REPORT_NAME}) scrambled up to his feet, tears in his eyes\.[ \t]*')
THATS_IT = re.compile(r"that[’\x27]s it[.!]",re.I)
SNIVELS = re.compile(r'[ \t]+He sniveled\.[ \t]*')
TRIES_AGAIN = re.compile(r"now you[’\x27]re in for it[—–]",re.I)
DODGES_AND_STRIKES = re.compile(rf'(?P<name>{REPORT_NAME}) ducked\b.*\bslapped\b')
SLAP = re.compile(r'Slap[.!]')
POINTED_AT_ATTACKER = re.compile(r'you\b[^.!?]+',re.I)
FALTERS = re.compile(r'I[—–]',re.I)

DISTRESSED_REPORT = re.compile(rf'[ \t]+(?P<verb>slobbered|slurred|sobbed) (?P<name>{REPORT_NAME})\.')
APPEALS_TO_FATHER = re.compile(r'once (?:dad|father) hears[,.!]',re.I)
APOLOGIZES = re.compile(r"I[’\x27]m sorry[.!]",re.I)
YIELDS = re.compile(r'I (?:yield|surrender)[,.!]',re.I)
AGREES = re.compile(r"that[’\x27]s right[,.!]",re.I)
RISES_SMUGLY = re.compile(r'[ \t]+The [a-z-]+ had gotten to his feet\.[ \t]+He was grinning smugly now\.[ \t]*')


def identified_duelist(sequence,pos,scene,actor):
    for index in range(pos-1,max(-1,pos-56),-1):
        if sequence.scenes.get(sequence.blocks[index].id)!=scene:
            break
        entry = sequence.row(index,scene,2)
        if not entry or not (name:=PRESENTS_NAME.match(entry.words())):
            continue
        if person(sequence,scene,name)!=actor or person(sequence,scene,CALLS_OUT.match(gap(entry)))!=actor:
            continue
        if proof:=sequence.proof(index,index,scene,{actor}):
            return proof


def objects_after_getting_up(sequence,pos,scene,timeout):
    actor = person(sequence,scene,GETS_UP_AND_CRIES.fullmatch(timeout.before))
    objection,fell = (sequence.row(pos+i,scene,1) for i in (1,4))
    if (not actor or not objection or not fell or timeout.after.strip() or objection.after.strip()
            or not MISSES_HIS_CHANCE.fullmatch(objection.words()) or not HIT_REPROACH.fullmatch(fell.words())
            or not (opponent:=person(sequence,scene,GLARES_AT_OPPONENT.fullmatch(objection.before)))
            or opponent==actor or not (introduction:=identified_duelist(sequence,pos,scene,actor))
            or person(sequence,scene,NAMED_FALL.match(fell.before))!=actor
            or person(sequence,scene,LOOKS_AT_ATTACKER.search(fell.before))!=opponent
            or not (opening:=sequence.proof(pos,pos+4,scene,{actor,opponent}))):
        return
    yield assignments(actor,timeout,objection,fell),introduction+opening,()

    protest = sequence.row(pos+6,scene,1)
    if (bare(protest) and OUTRAGE.fullmatch(protest.words())
            and person(sequence,scene,STRUCK_AGAIN.match(sequence.text(pos+7) or ''))==opponent
            and (interruption:=sequence.proof(pos+4,pos+7,scene,{actor,opponent}))):
        yield assignments(actor,protest),introduction+opening+interruption,()


def tries_again_in_tears(sequence,pos,scene,row):
    actor = person(sequence,scene,STANDS_IN_TEARS.fullmatch(row.before))
    if (not actor or not SNIVELS.fullmatch(gap(row)) or not TRIES_AGAIN.match(row.words())
            or not (intro:=identified_duelist(sequence,pos,scene,actor))
            or not (opponent:=person(sequence,scene,DODGES_AND_STRIKES.match(sequence.text(pos+1) or '')))
            or opponent==actor or not (proof:=sequence.proof(pos,pos+1,scene,{actor,opponent}))):
        return
    yield assignments(actor,row),intro+proof,()

    first,next_,last = (sequence.row(pos+i,scene,1) for i in (2,4,6))
    report = sequence.row(pos+8,scene,2)
    if (not all(bare(turn) for turn in (first,next_,last)) or not report
            or not all(turn.words().endswith(('—','–')) for turn in (first,next_,last))
            or not all(POINTED_AT_ATTACKER.match(turn.words()) for turn in (first,next_))
            or not FALTERS.fullmatch(last.words()) or not APPEALS_TO_FATHER.fullmatch(report.words(0))
            or not all(SLAP.fullmatch(sequence.text(pos+i) or '') for i in (3,5,7))
            or not (named:=DISTRESSED_REPORT.match(gap(report))) or named['verb']!='slobbered'
            or person(sequence,scene,named)!=actor
            or not (interrupted:=sequence.proof(pos+2,pos+8,scene,{actor,opponent}))):
        return
    yield assignments(actor,first,next_,last,report),intro+proof+interrupted,()


def names_the_distressed_voice(sequence,pos,scene,row):
    report = DISTRESSED_REPORT.match(gap(row))
    if not report:
        return
    if report['verb']=='slurred':
        if not AGREES.fullmatch(row.words(0)) or not RISES_SMUGLY.fullmatch(gap(row),report.end()):
            return
    elif report['verb']=='sobbed':
        if not APOLOGIZES.fullmatch(row.words(0)) or not YIELDS.match(row.words()) or report.end()!=len(gap(row).rstrip()):
            return
    else:
        return
    actor = person(sequence,scene,report)
    if (actor and not row.before.strip() and not row.after.strip()
            and (intro:=identified_duelist(sequence,pos,scene,actor))
            and (proof:=sequence.proof(pos,pos,scene,{actor}))):
        yield assignments(actor,row),intro+proof,()


def witnessed_duelist_replies(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if (row:=sequence.row(pos,scene,1)) and ASKS_FOR_TIMEOUT.fullmatch(row.words()):
            yield from objects_after_getting_up(sequence,pos,scene,row)
        elif row:=sequence.row(pos,scene,2):
            if THATS_IT.fullmatch(row.words(0)):
                yield from tries_again_in_tears(sequence,pos,scene,row)
            elif AGREES.fullmatch(row.words(0)) or APOLOGIZES.fullmatch(row.words(0)):
                yield from names_the_distressed_voice(sequence,pos,scene,row)



OUTCRY_TURNS_TO_OPPONENT = re.compile(
    rf'(?:Slowly, )?(?P<name>{REPORT_NAME}) turned\.[ \t]+(?:His|Her) face (?:twisted|contorted)\.'
    r'[ \t]+If (?:he|she)[’\x27]d been angry before, well[.…]+[ \t]*')
OUTCRY_GRIEVES = re.compile(
    rf'(?:After a while, )?(?P<name>{REPORT_NAME}) finished up\.[ \t]+'
    r'(?:He|She) looked up again, sniffling, eyes red\.')
OUTCRY_ACCUSATION = re.compile(
    r'YOU TOOK (?:ALL )?MY (?:BROTHERS|SISTERS|FAMILY|FRIENDS) FROM ME!')
OUTCRY_ADDRESSEE = re.compile(rf'(?P<name>{REPORT_NAME})!')
OUTCRY_HEARS_ACCUSATION = re.compile(r'uh[,.!]', re.I)
OUTCRY_ACKNOWLEDGES = re.compile(r'(?:yeah|yes)[.…]+', re.I)
OUTCRY_EXPLICIT_REPORT = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:screeched|shrieked|screamed)\b')
OUTCRY_THREAT = re.compile(r"I(?:[’\x27]LL| WILL) KILL YOU!")


def witnessed_grief_outcries(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        address = sequence.row(pos, scene, 1)
        if not address or address.after.strip() or not address.words().isupper():
            continue
        turning = OUTCRY_TURNS_TO_OPPONENT.fullmatch(address.before)
        if not turning or not (target := OUTCRY_ADDRESSEE.fullmatch(address.words())):
            continue
        hesitation, accusation, responds, threat = (sequence.row(pos + step, scene, 1) for step in range(1,5))
        if not (hesitation and bare(accusation) and responds and threat
                and OUTCRY_HEARS_ACCUSATION.fullmatch(hesitation.words())
                and hesitation.quotes[0].get('basis') == 'explicit_reporting_clause'
                and OUTCRY_ACCUSATION.fullmatch(accusation.words())
                and OUTCRY_ACKNOWLEDGES.fullmatch(responds.words())
                and not threat.before.strip() and OUTCRY_THREAT.fullmatch(threat.words())):
            continue
        grieves = OUTCRY_GRIEVES.fullmatch(sequence.text(pos - 1) or '')
        actor = person(sequence, scene, turning)
        listener = sequence.speaker(hesitation.quotes[0])
        # The immediately reported reply corroborates the first name in the cry.
        # The vocative is evidence for the exchange and does not alter either role.
        addressees = addressed_owners(target['name'].split()[0], sequence.names(scene))
        if (actor and listener and actor != listener and addressees == {listener}
                and actor == person(sequence, scene, grieves)
                and actor == person(sequence, scene, OUTCRY_EXPLICIT_REPORT.match(threat.after))
                and (proof := sequence.proof(pos - 1, pos + 4, scene, {actor, listener}, narrated_transitions=True))):
            yield assignments(actor, address, accusation), proof, ()
