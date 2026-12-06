"""Trace an identified speaker through orders, objections, and repeated commands."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners
from .dialogue_role_exchanges import person


REMOVES_GAG = re.compile(
    r"(?:He|She) (?:ripped|tore|pulled|took) the gag (?:off|from) (?:the (?:man|woman)[’\x27]s|his|her) (?:face|mouth)\.[ \t]*")
INVITES_RETRACTION = re.compile(r"\blet you take back what you said\b",re.I)
DOES_NOT_MEAN_IT = re.compile(rf"(?P<name>{REPORT_NAME}) wouldn[’\x27]t, of course\.")
HEAR_QUESTION = re.compile(r"didn[’\x27]t you hear (?:what I said|me)\b.*\?",re.I)
SNAPS_AT_SILENCE = re.compile(r"[ \t]+(?:he|she) snapped\.[ \t]+But the (?:man|woman) just closed (?:his|her) eyes\b",re.I)
CONSIDERS = re.compile(rf"(?P<name>{REPORT_NAME}) thought about\b[^.!?]{{5,80}}, but it wouldn[’\x27]t be as fun\.")
REPEATS_ORDER = re.compile(r"(?:look|listen)[ .!]+(?:(?:at|to)[ .!]+)?me[.!]+",re.I)
SHRIEKS_AT = re.compile(
    rf"[ \t]+(?:he|she) (?:shrieked|shouted|yelled)\.[ \t]+(?P<name>{REPORT_NAME}) did nothing\.[ \t]*",re.I)
SILENT = re.compile(r"The (?:man|woman|prisoner) wouldn[’\x27]t do it\.",re.I)
OUTCRY = re.compile(r"(?:a+r+g+h*|a+h+h*|ugh+)[.!]+",re.I)
SCREAMS_IN_ACTION = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:just )?(?:started|kept) [^.!?]{{4,120}}[,;][ \t]*screaming,[ \t]*")

IN_CHARGE = re.compile(r"\bin the middle of something\b",re.I)
MASTER = re.compile(r"\bmaster\b",re.I)
COMING = re.compile(r"someone[’\x27]s coming[.!]",re.I)
ASKS_WHO = re.compile(r"(?:who|who is it)\?",re.I)
REPORTS_INTRUDER = re.compile(r"\bwe (?:think|believe) it could be (?P<subject>[^.!?,]{3,65})[.!?,]",re.I)
ECHOES_NAME = re.compile(r"(?:wait[.!][ \t]+)?did you just say (?P<subject>[^.!?]{3,65})\?",re.I)
PERKS_UP = re.compile(rf"(?P<name>{REPORT_NAME}) (?:perked up|straightened|looked up)\.[ \t]*")
EVACUATES = re.compile(r"\b(?:evacuate|retreat|withdraw)\b",re.I)
REFUSES_TO_LEAVE = re.compile(r"\bwe(?:[’\x27]re| are) not (?:running|leaving|retreating)\b",re.I)
STARTS_SMILING = re.compile(rf"(?P<name>{REPORT_NAME}) (?:started smiling|smiled|grinned)\.[ \t]*")
SURPRISED_GUARD = re.compile(r"what[?!]{1,3}",re.I)
SEES_OPPORTUNITY = re.compile(r"\byou(?:[’\x27]re| are) telling me I have the chance to\b",re.I)

COUNT = re.compile(r"\b(?:ten|twenty|thirty|forty|fifty|sixty|\d+)\b",re.I)
DISMISSES_COUNT = re.compile(r"\bwho cares\?",re.I)
ROLLS_EYES = re.compile(rf"[ \t]+(?P<name>{REPORT_NAME}) rolled (?:his|her) eyes\.[ \t]*")
CHALLENGES_AUTHORITY = re.compile(r"am I your (?:master|leader|commander), or not\?[!]*",re.I)
RAISES_VOICE = re.compile(r"[ \t]+(?P<subject>he|she) (?:shouted|yelled|bellowed)\.[ \t]*",re.I)
LOWERS_HEADS = re.compile(r"They hung their heads\.[ \t]*")
CONCEDES = re.compile(r"[.… ]*yes[.!]",re.I)
GIVES_ORDER = re.compile(r"then prepare for (?:battle|the fight|action)[.!]",re.I)
PRONOUN_ROARS = re.compile(r"[ \t]+(?P<subject>he|she) (?:roared|bellowed)\.[ \t]*",re.I)
NAMED_CACKLES = re.compile(rf"[ \t]*cackled (?P<name>{REPORT_NAME})\.[ \t]*")
SELF_NAMING = re.compile(r"\bthe name[’\x27]s\b",re.I)
NAMED_SCOFFS = re.compile(rf"[ \t]*scoffed (?P<name>{REPORT_NAME})\.[ \t]*")
NAMED_ROARS = re.compile(rf"[ \t]*roared (?P<name>{REPORT_NAME})\.[ \t]*")
SCOFFS = re.compile(r"so\?",re.I)
CLAIMS_CAPABILITY = re.compile(r"I could do that too[.!]",re.I)
RAISES_WEAPON = re.compile(rf"(?P<name>{REPORT_NAME}) raised (?:his|her) (?:staff|weapon|sword)\b")
DUEL_CALL = re.compile(r"en garde[.!]",re.I)
INJURED = re.compile(
    rf"(?P<name>{REPORT_NAME}) seemed baffled as to why (?P<observer>{REPORT_NAME}) hadn[’\x27]t been "
    r"[^.!?]{5,35}\.[ \t]+Then (?:he|she) looked down at the ground[—–]at (?:his|her) severed (?:arm|leg)\.")
REACTS_TO_INJURY = re.compile(
    r"(?:Then )?(?P<subject>he|she) shrieked, clutching at the (?:stump|wound), and dropped to (?:his|her) knees\.",re.I)
SCREAMS = re.compile(r"[ \t]+(?P<subject>he|she) screamed\.[ \t]*",re.I)


def permits_reply(sequence,pos,scene,row):
    previous = sequence.row(pos-1,scene,2)
    speaker = sequence.owner(previous)
    if (speaker and REMOVES_GAG.fullmatch(row.before)
            and speaker==person(sequence,scene,DOES_NOT_MEAN_IT.match(sequence.text(pos+1) or ''))):
        names = sequence.names(scene)
        people = {speaker}|addressed_owners('the man',names)|addressed_owners('the woman',names)
        if proof:=sequence.proof(pos-1,pos+1,scene,people):
            yield assignments(speaker,row),proof,()


def ignored_order(sequence,pos,scene,row):
    challenge = sequence.row(pos-2,scene,1)
    yell,action = (sequence.row(pos+i,scene,1) for i in (2,3))
    if (not challenge or not HEAR_QUESTION.fullmatch(challenge.words()) or not SNAPS_AT_SILENCE.match(challenge.after)
            or not SILENT.match(sequence.text(pos+1) or '') or not bare(yell) or not OUTCRY.fullmatch(yell.words())
            or not action or not REPEATS_ORDER.fullmatch(row.words()) or not REPEATS_ORDER.fullmatch(action.words())
            or len({tuple(re.findall(r'\w+',line.casefold())) for line in (row.words(0),row.words(),action.words())})!=1):
        return
    speaker = person(sequence,scene,SCREAMS_IN_ACTION.fullmatch(action.before))
    first,second = row.parts
    silent = SHRIEKS_AT.fullmatch(row.text,first['end'],second['start'])
    if not speaker or not silent or speaker!=person(sequence,scene,CONSIDERS.match(sequence.text(pos-1) or '')):
        return
    names = sequence.names(scene)
    name_start,name_end = silent.span('name')
    listener = {owner for start,end,owner in sequence.subjects(pos,scene)
                if start==name_start and end<=name_end}
    if len(listener)>1 or speaker in listener:
        return
    people = {speaker}|listener|addressed_owners('the man',names)|addressed_owners('the woman',names)
    if proof:=sequence.proof(pos-2,pos+3,scene,people):
        yield assignments(speaker,challenge,row,yell,action),proof,()


def rejects_evacuation(sequence,pos,scene,row):
    earlier,announcement = (sequence.row(pos+i,scene,2) for i in (-3,-1))
    incoming,echo,evacuate,reject,alarm,opportunity = (sequence.row(pos+i,scene,1) for i in range(1,7))
    if (not earlier or not IN_CHARGE.search(earlier.words()) or not announcement
            or not MASTER.search(announcement.words(0)) or not COMING.fullmatch(announcement.words())
            or not bare(incoming) or not (intruder:=REPORTS_INTRUDER.search(incoming.words()))
            or not echo or not (heard:=ECHOES_NAME.fullmatch(echo.words()))
            or intruder['subject'].casefold().removeprefix('the ')!=heard['subject'].casefold().removeprefix('the ')
            or not bare(evacuate) or not MASTER.search(evacuate.words()) or not EVACUATES.search(evacuate.words())
            or not reject or not REFUSES_TO_LEAVE.search(reject.words()) or not bare(alarm)
            or not SURPRISED_GUARD.fullmatch(alarm.words()) or not bare(opportunity)
            or not SEES_OPPORTUNITY.match(opportunity.words())
            or heard['subject'].casefold() not in opportunity.words().casefold()):
        return
    speaker,guard = sequence.owner(earlier),sequence.owner(announcement)
    if (speaker and guard and speaker!=guard
            and all(fragment.get('basis')=='explicit_reporting_clause' for fragment in (earlier.quotes[0],announcement.quotes[0]))
            and speaker==person(sequence,scene,PERKS_UP.fullmatch(echo.before))
            and speaker==person(sequence,scene,STARTS_SMILING.fullmatch(reject.before))
            and (proof:=sequence.proof(pos-3,pos+6,scene,{speaker,guard}))):
        yield assignments(speaker,row,echo,reject,opportunity),proof,()


def asserts_authority(sequence,pos,scene,row):
    warning = sequence.row(pos-1,scene,2)
    asks,concedes,orders = (sequence.row(pos+i,scene,1) for i in (2,3,4))
    numbers = COUNT.findall(row.words(0).casefold())
    if (not warning or not MASTER.search(warning.words()) or not EVACUATES.search(warning.words())
            or len(numbers)!=2 or not DISMISSES_COUNT.search(row.words(0))
            or COUNT.findall(warning.words().casefold())!=numbers
            or not asks or not CHALLENGES_AUTHORITY.fullmatch(asks.words())
            or not concedes or not LOWERS_HEADS.fullmatch(concedes.before) or not CONCEDES.fullmatch(concedes.words())
            or not orders or not GIVES_ORDER.fullmatch(orders.words())):
        return
    challenge,command = RAISES_VOICE.fullmatch(asks.after),PRONOUN_ROARS.fullmatch(orders.after)
    first,second = row.parts
    speaker = person(sequence,scene,ROLLS_EYES.fullmatch(row.text,first['end'],second['start']))
    if not speaker or not challenge or not command or challenge['subject'].casefold()!=command['subject'].casefold():
        return
    if proof:=sequence.proof(pos-1,pos+4,scene,{speaker}):
        yield assignments(speaker,row,asks,orders),proof,()


def cackling_challenger(sequence,pos,scene,row):
    previous = sequence.row(pos-2,scene,2)
    movement = sequence.text(pos+1) or ''
    speaker = person(sequence,scene,NAMED_CACKLES.fullmatch(row.after))
    if (speaker and previous and SELF_NAMING.search(previous.words())
            and speaker==sequence.owner(previous) and speaker==person(sequence,scene,RAISES_WEAPON.match(movement))
            and (proof:=sequence.proof(pos-2,pos,scene,{speaker}))):
        yield assignments(speaker,row),proof,()


def duel_call(sequence,pos,scene,row):
    first,second = row.parts
    speaker = person(sequence,scene,NAMED_ROARS.fullmatch(row.text,first['end'],second['start']))
    raised = person(sequence,scene,RAISES_WEAPON.match(sequence.text(pos-1) or ''))
    if speaker and raised==speaker:
        if proof:=sequence.proof(pos,pos,scene,{speaker}):
            yield assignments(speaker,row),proof,()


def injured_outcry(sequence,pos,scene,row):
    injury = INJURED.match(sequence.text(pos-2) or '')
    reaction = REACTS_TO_INJURY.fullmatch(sequence.text(pos-1) or '')
    report = SCREAMS.fullmatch(row.after)
    if (injury and reaction and report and reaction['subject'].casefold()==report['subject'].casefold()
            and (speaker:=person(sequence,scene,injury))):
        people = {speaker}|addressed_owners(injury['observer'],sequence.names(scene))
        if proof:=sequence.proof(pos-2,pos,scene,people):
            yield assignments(speaker,row),proof,()


def witnessed_commands(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group)==1 and (row:=sequence.row(pos,scene,1)):
            if INVITES_RETRACTION.search(row.words()):
                yield from permits_reply(sequence,pos,scene,row)
            elif bare(row) and ASKS_WHO.fullmatch(row.words()):
                yield from rejects_evacuation(sequence,pos,scene,row)
            elif row.after and NAMED_CACKLES.fullmatch(row.after):
                yield from cackling_challenger(sequence,pos,scene,row)
            elif row.after and SCREAMS.fullmatch(row.after):
                yield from injured_outcry(sequence,pos,scene,row)
        if len(group)==2 and (row:=sequence.row(pos,scene,2)):
            if REPEATS_ORDER.fullmatch(row.words(0)):
                yield from ignored_order(sequence,pos,scene,row)
            elif SCOFFS.fullmatch(row.words(0)) and CLAIMS_CAPABILITY.fullmatch(row.words()):
                first,second = row.parts
                speaker = person(sequence,scene,NAMED_SCOFFS.fullmatch(row.text,first['end'],second['start']))
                if speaker and (proof:=sequence.proof(pos,pos,scene,{speaker})):
                    yield assignments(speaker,row),proof,()
            elif DISMISSES_COUNT.search(row.words(0)):
                yield from asserts_authority(sequence,pos,scene,row)
            elif DUEL_CALL.fullmatch(row.words(0)):
                yield from duel_call(sequence,pos,scene,row)
