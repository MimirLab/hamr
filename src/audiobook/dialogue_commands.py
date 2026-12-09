"""Trace an identified speaker through orders, objections, and repeated commands."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_role_exchanges import person
from .core import digest
from .dialogue_reactions import gap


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

APPROACH_AND_RETREAT = re.compile(
    rf'(?P<approacher>{REPORT_NAME}) (?:stepped|took a step) toward (?P<object>him|her), '
    rf'and (?P<name>{REPORT_NAME}) (?:stumbled|staggered|recoiled) back\.[ \t]*')
ORDER_TO_SEIZE = re.compile(r'(?:get|stop|seize|grab|catch) (?:him|her|them)!',re.I)
STARTLED_ORDER_REPORT = re.compile(r'[ \t]*(?P<subject>he|she) (?:shrieked|screeched|yelled|shouted)\.[ \t]*',re.I)
FOLLOWERS_CHARGE = re.compile(
    rf"(?P<name>{REPORT_NAME})[’\x27]s (?:men|guards|soldiers|followers) "
    r'(?:charged|rushed forward|lunged)\.')


def witnessed_orders_to_followers(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        row = sequence.row(pos, scene, 1)
        if (not row or sequence.speaker(row.quotes[0]) is not None or row.before.strip()
                or not ORDER_TO_SEIZE.fullmatch(row.words())):
            continue
        tag = STARTLED_ORDER_REPORT.fullmatch(row.after)
        retreat = APPROACH_AND_RETREAT.fullmatch(sequence.text(pos - 1) or '')
        charge = FOLLOWERS_CHARGE.match(sequence.text(pos + 1) or '')
        if not (tag and retreat and charge):
            continue
        if tag['subject'].casefold() != {'him': 'he', 'her': 'she'}[retreat['object']]:
            continue
        leader = person(sequence, scene, retreat)
        approachers = addressed_owners(retreat['approacher'], sequence.names(scene))
        if (not leader or leader != person(sequence, scene, charge)
                or len(approachers) != 1 or leader in approachers):
            continue
        if proof := sequence.proof(pos - 1, pos + 1, scene, approachers | {leader}):
            yield assignments(leader, row), proof, ()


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


APPROVES_REPORT = re.compile(r"very good[.!]",re.I)
REPORTS_CAMPAIGN = re.compile(r"\bthe [a-z-]+ campaign goes\b",re.I)
WHISPERS_REPORT = re.compile(rf"[ \t]*whispered (?P<name>{REPORT_NAME})\.[ \t]+He giggled\.[ \t]*")
RESUMES_CAMPAIGN = re.compile(r"ah[—–][ \t]*and by this time\b",re.I)
APPROVES_AGAIN = re.compile(r"excellent[,.!]",re.I)
STATES_NAME_AND_RANK = re.compile(rf"\b(?:I[’\x27]m|I am) (?P<name>{REPORT_NAME}), sir\.",re.I)
SMILES_AT_MESSENGER = re.compile(rf"(?P<name>{REPORT_NAME}) smiled\.[ \t]*")
ASKS_FOR_MESSAGE = re.compile(r"\bwhat[’\x27]s this message you have for me\?",re.I)
STARTLED_MESSENGER = re.compile(
    rf"[ \t]*(?P<name>{REPORT_NAME}) seemed to remember he[’\x27]d come as a messenger\b[^.!?]{{3,65}}\.[ \t]*")
REMEMBERS_MESSAGE = re.compile(r"oh[.!]",re.I)
SUMMONS_SUBORDINATE = re.compile(rf"(?P<name>{REPORT_NAME})[,!]")
GROWLS_ORDER = re.compile(r"[ \t]*he snarled\.[ \t]*")
ALLOCATES_FORCES = re.compile(r"\btake your men, all of them\b",re.I)
HESITATES_ON_ORDER = re.compile(rf"(?P<name>{REPORT_NAME})(?:, [a-z ]{{3,32}},)? hesitated\.[ \t]*")
QUESTIONS_DEPLOYMENT = re.compile(r"[.… \t]*sir, all (?:two|three|four|five|\d+) divisions\?",re.I)
ADVANCES_ON_SUBORDINATE = re.compile(
    rf"(?P<name>{REPORT_NAME}) started advancing on him and (?P<subordinate>{REPORT_NAME}) "
    r"fell off his seat, stammering,[ \t]*")
COMPLIES_IMMEDIATELY = re.compile(r"\bimmediately, sir\b",re.I)
ASKS_PLAN = re.compile(r"what[’\x27]s the plan\?",re.I)
REPORTS_LEVEL = re.compile(r"it[’\x27]s only level \d+[,.!]",re.I)
SAID_BY_NAME = re.compile(rf"[ \t]*said (?P<name>{REPORT_NAME})\.[ \t]*")
WHATS_THE_POINT = re.compile(r"yeah, and\?",re.I)
ASKS_TO_TRY_ALONE = re.compile(r"let me try it on my own\.[ \t]+don[’\x27]t interfere[.!]",re.I)
INSULTED_LOOK = re.compile(r"She looked at him like he was stupid\.[ \t]*")
NAMES_IMPULSIVENESS = re.compile(r"you[’\x27]re stupid[,.!]",re.I)
AGREES_WITH_INSULT = re.compile(r"I know[.!]",re.I)
INSISTS_ON_TRYING = re.compile(r"\blet me be stupid once in a while\b",re.I)
GIVES_IN_WITH_SIGH = re.compile(r"[ \t]*she sighed\.[ \t]*")
RELENTS = re.compile(r"[.… \t]*fine[,.!]",re.I)
WILL_PULL_OUT = re.compile(r"but if you[’\x27]re\b[^.!?]{5,65}\bI will pull you out[.!]",re.I)
NODS = re.compile(r"He nodded\.[ \t]*")
DROPS_COVER = re.compile(r"drop the (?:smoke|cover|shield)[.!]",re.I)
ADVANCES = re.compile(r"Then he waded straight in\.")

def receives_message(sequence, pos, scene, row):
    introduction = sequence.row(pos - 2, scene, 1)
    asks = sequence.row(pos - 1, scene, 1)
    if not introduction or not asks or not ASKS_FOR_MESSAGE.search(asks.words()):
        return
    messenger = person(sequence, scene, STARTLED_MESSENGER.fullmatch(gap(row)))
    commander = person(sequence, scene, SMILES_AT_MESSENGER.fullmatch(asks.before))
    if (messenger and commander and messenger != commander
            and messenger == person(sequence, scene, STATES_NAME_AND_RANK.search(introduction.words()))
            and (proof := sequence.proof(pos - 2, pos, scene, {messenger, commander}))):
        yield [(row.quotes[0], messenger)], proof, ()


def approves_the_report(sequence, pos, scene, row):
    begins = sequence.row(pos - 1, scene, 2)
    resumes, agrees = (sequence.row(pos + i, scene, 1) for i in (1, 2))
    if (not begins or not bare(resumes) or not agrees or not REPORTS_CAMPAIGN.search(begins.words(0))
            or not RESUMES_CAMPAIGN.match(resumes.words()) or not APPROVES_AGAIN.fullmatch(agrees.words())):
        return
    reported = SAID_BY_NAME.match(agrees.after)
    commander = person(sequence, scene, reported)
    subordinate = person(sequence, scene, WHISPERS_REPORT.fullmatch(gap(begins)))
    if (commander and subordinate and commander != subordinate
            and (proof := sequence.proof(pos - 1, pos + 1, scene, {commander, subordinate}))):
        end = agrees.parts[0]['end'] + reported.end()
        witness = {'block':agrees.block.id, 'start':0, 'end':end,
                   'visible_sha256':digest(agrees.text[:end].encode())}
        yield assignments(commander, row), [*proof, witness], ()


def demands_deployment(sequence, pos, scene, row):
    hesitation, complies = (sequence.row(pos + i, scene, 1) for i in (1, 2))
    if (not hesitation or not complies or not GROWLS_ORDER.fullmatch(gap(row))
            or not QUESTIONS_DEPLOYMENT.match(hesitation.words()) or not COMPLIES_IMMEDIATELY.search(complies.words())):
        return
    advances = ADVANCES_ON_SUBORDINATE.fullmatch(complies.before)
    if not advances:
        return
    commander = person(sequence, scene, advances)
    subordinate = person(sequence, scene, HESITATES_ON_ORDER.fullmatch(hesitation.before))
    if (commander and subordinate and commander != subordinate
            and subordinate == sequence.names(scene).get(advances['subordinate'])
            and subordinate == person(sequence, scene, SUMMONS_SUBORDINATE.fullmatch(row.words(0)))
            and (proof := sequence.proof(pos, pos + 2, scene, {commander, subordinate}))):
        yield [(row.quotes[1], commander), *assignments(subordinate, hesitation, complies)], proof, ()


def agrees_to_cover(sequence, pos, scene, row):
    asks, level, alone, insult, order = (
        sequence.row(pos + i, scene, 1) for i in (-6, -5, -3, -2, 1))
    skeptical = sequence.row(pos - 4, scene, 1)
    insists = sequence.row(pos - 1, scene, 2)
    if (not all((asks, level, alone, insult, order, skeptical, insists)) or not ASKS_PLAN.fullmatch(asks.words())
            or not REPORTS_LEVEL.fullmatch(level.words()) or not bare(skeptical) or not WHATS_THE_POINT.fullmatch(skeptical.words())
            or not ASKS_TO_TRY_ALONE.fullmatch(alone.words()) or not INSULTED_LOOK.fullmatch(insult.before)
            or not NAMES_IMPULSIVENESS.fullmatch(insult.words()) or not AGREES_WITH_INSULT.fullmatch(insists.words(0))
            or not INSISTS_ON_TRYING.search(insists.words()) or not GIVES_IN_WITH_SIGH.fullmatch(gap(row))
            or not WILL_PULL_OUT.fullmatch(row.words()) or not NODS.fullmatch(order.before)
            or not DROPS_COVER.fullmatch(order.words()) or not ADVANCES.match(sequence.text(pos + 2) or '')):
        return
    companion = person(sequence, scene, SAID_BY_NAME.fullmatch(asks.after))
    fighter = person(sequence, scene, SAID_BY_NAME.fullmatch(level.after))
    if companion and fighter and companion != fighter:
        if proof := sequence.proof(pos - 6, pos + 2, scene, {companion, fighter}):
            yield [*assignments(companion, skeptical, insult, row), *assignments(fighter, order)], proof, ()


def witnessed_field_orders(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 1)):
            if bare(row) and APPROVES_REPORT.fullmatch(row.words()):
                yield from approves_the_report(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)):
            if REMEMBERS_MESSAGE.fullmatch(row.words(0)):
                yield from receives_message(sequence, pos, scene, row)
            elif ALLOCATES_FORCES.search(row.words()):
                yield from demands_deployment(sequence, pos, scene, row)
            elif RELENTS.fullmatch(row.words(0)):
                yield from agrees_to_cover(sequence, pos, scene, row)


IDENTIFIES_VOICE = re.compile(rf'It was (?P<name>{REPORT_NAME})\.')
USES_NICKNAME = re.compile(r"(?P<nickname>[A-Z][\w’\x27-]+),[ \t]+I['’]m talking to you[.!]")
REJECTS_NICKNAME = re.compile(r"don['’]t call me (?P<nickname>[\w’\x27-]+)[,.!]", re.I)
PRONOUN_REJOINDER = re.compile(r'[ \t]*(?:he|she) said(?: [a-z]+ly)?\.[ \t]*', re.I)
FRIGHT_AND_BLUSTER = re.compile(
    rf'(?P<listener>{REPORT_NAME}) took a step, and (?:he|she) saw a flash of uncertainty in '
    rf'(?P<name>{REPORT_NAME})[’\x27]s eyes\.[ \t]+Still, (?:he|she) put up a brave face\.[ \t]*')
REQUESTS_RELEASE = re.compile(r'(?:untie|release|unhand) me (?:this instant|right now)[.!]', re.I)
INTERRUPTED_THREAT = re.compile(r'I swear[—–]', re.I)
ACTOR_KNEELS = re.compile(rf'(?:^|(?<=[.!?]))[ \t]*(?:Then )?(?P<name>{REPORT_NAME}) knelt\b')
CAPTIVE_NODS = re.compile(rf'(?:Sniveling, |Whimpering, )?(?P<name>{REPORT_NAME}) nodded\.')


def responds_to_a_nickname(sequence, pos, scene, correction, nickname):
    warns, demands = (sequence.row(pos + offset,scene,2) for offset in (-4,-3))
    if (not warns or not demands or correction.before.strip() or not PRONOUN_REJOINDER.fullmatch(correction.after)
            or not REQUESTS_RELEASE.fullmatch(demands.words(0)) or not INTERRUPTED_THREAT.fullmatch(demands.words())):
        return
    address = USES_NICKNAME.search(warns.words())
    faces = FRIGHT_AND_BLUSTER.fullmatch(demands.before)
    if not address or address['nickname'].casefold()!=nickname.casefold() or not faces:
        return
    captive = person(sequence,scene,IDENTIFIES_VOICE.match(sequence.text(pos - 5) or ''))
    listener = person(sequence,scene,{'name':faces['listener']})
    posture = ACTOR_KNEELS.search(sequence.text(pos - 1) or '')
    if (not captive or not listener or captive==listener or person(sequence,scene,faces)!=captive
            or person(sequence,scene,posture)!=listener
            or person(sequence,scene,CAPTIVE_NODS.fullmatch(sequence.text(pos + 1) or ''))!=captive):
        return
    if proof := sequence.proof(pos - 5,pos + 1,scene,{captive,listener}):
        yield [(warns.quotes[1],captive),*assignments(captive,demands),*assignments(listener,correction)],proof,set()


def witnessed_nickname_exchanges(sequence):
    for pos,group in sequence.turns.items():
        if len(group)!=1:
            continue
        scene = group[0]['scene']
        row = sequence.row(pos,scene,1)
        if row and (correction := REJECTS_NICKNAME.fullmatch(row.words())):
            yield from responds_to_a_nickname(sequence,pos,scene,row,correction['nickname'])


CALLS_ATTENTION = re.compile(r'(?:hey|listen|look)[,.!]', re.I)
CALL_REPORT = re.compile(r'[ \t]*(?P<speaker>he|she) (?:said|called)\.[ \t]*')
LOOKS_TO_LISTENER = re.compile(
    rf'(?P<speaker>He|She) (?:looked over|looked|turned) to (?P<name>{REPORT_NAME})'
    r'(?:, (?:who|still) [^.!?]{3,90})?\.[ \t]*(?:(?:He|She) had an idea\.)?')
TURNS_TO_CALLER = re.compile(
    rf'[ \t]*said (?P<name>{REPORT_NAME}), (?:blinking|looking|glancing) (?:up )?at (?:him|her)\.[ \t]*')
PROMPTS_ACTION = re.compile(r'I (?:want|need) you to\b', re.I)
REFERS_TO_PRIOR_EQUIPMENT = re.compile(
    r"(?:use|try) the (?:skill|tool|spell|weapon|technique) I (?:gave|taught|showed) you[.!]", re.I)
POINTS_TO_TARGET = re.compile(
    r'[ \t]*(?P<speaker>he|she) said\.[ \t]+(?P=speaker) pointed (?:at|toward|to)\b[^.!?]{2,65}\.[ \t]*',
    re.I)
HESITANT_REPLY = re.compile(r'(?:uh+|um+|er+)(?:[.…]+|[—–])', re.I)
NAMED_ENCOURAGEMENT = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})\.')
ASSURES_LISTENER = re.compile(r'\bI believe in you\.[ \t]+You can do (?:it|this)[.!]', re.I)
LISTENER_ACKNOWLEDGES = re.compile(rf'(?P<name>{REPORT_NAME}) (?:gasped|nodded|straightened)\.')
ACCEPTS_DIRECTION = re.compile(r'(?:yes|un|okay|all right|I can do (?:it|this))[.!]', re.I)


def command_with_encouragement(sequence, pos, scene, order):
    call, answer, hesitation, encouragement, acceptance = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((-2, 1), (-1, 1), (1, 1), (2, 2), (3, 1))
    )
    if (not call or call.before.strip() or not CALLS_ATTENTION.fullmatch(call.words())
            or not answer or answer.before.strip() or not answer.words().endswith('?')
            or not bare(hesitation) or not HESITANT_REPLY.fullmatch(hesitation.words())
            or not encouragement or encouragement.before.strip() or encouragement.after.strip()
            or not ASSURES_LISTENER.search(encouragement.words())
            or not acceptance or not ACCEPTS_DIRECTION.fullmatch(acceptance.words())
            or order.before.strip() or order.after.strip() or not PROMPTS_ACTION.match(order.words(0))):
        return
    glance = LOOKS_TO_LISTENER.fullmatch(sequence.text(pos - 3) or '')
    caller = CALL_REPORT.fullmatch(call.after)
    points = POINTS_TO_TARGET.fullmatch(gap(order))
    speaker = person(sequence, scene, NAMED_ENCOURAGEMENT.match(gap(encouragement)))
    listener = person(sequence, scene, TURNS_TO_CALLER.fullmatch(answer.after))
    if (not glance or not caller or not points or not speaker or not listener or speaker == listener
            or caller['speaker'] != glance['speaker'].casefold() or caller['speaker'] != points['speaker'].casefold()
            or listener != person(sequence, scene, glance)
            or listener != person(sequence, scene, LISTENER_ACKNOWLEDGES.match(acceptance.before))
            or addressed_owners(encouragement.words(0).rstrip(',!'), sequence.names(scene)) != {listener}):
        return
    if proof := sequence.proof(pos - 3, pos + 3, scene, {speaker, listener}):
        yield [*assignments(speaker, call, order), *assignments(listener, hesitation)], proof, ()


def witnessed_encouraged_commands(sequence):
    for pos, group in sequence.turns.items():
        if len(group) != 2:
            continue
        scene = group[0]['scene']
        row = sequence.row(pos, scene, 2)
        if row and REFERS_TO_PRIOR_EQUIPMENT.fullmatch(row.words()):
            yield from command_with_encouragement(sequence, pos, scene, row)


PROTECTS_PARTNER = re.compile(
    rf'\b[Jj]ust enough time for (?P<name>{REPORT_NAME}) to get there, and throw (?:his|her) body in front of\b')
RETURNS_FOR_PARTNER = re.compile(r'you came back for me[,.!]', re.I)
TRACKS_OPPONENT = re.compile(
    r'[ \t]*(?:he|she) grunted, still tracking (?:its|the [\w’\x27 -]{2,45}) limbs\.[ \t]*')
ASKS_FOR_HEALING_IN_COMBAT = re.compile(r'\bheal me,? and let me focus on tracking (?:this thing|it)\b', re.I)
PARTNER_HEALS = re.compile(
    r'(?:She|He) did(?:, [a-z]+)?\.[ \t]+Soon (?:she|he) gathered enough essence to throw another spell on\b')
PATIENT_NEARLY_RESTORED = re.compile(r'\buntil (?:he|she) was nearly full health again\.')
COMMAND_READY = re.compile(r'(?:all right|alright)[,.!]', re.I)
PATIENT_SAYS = re.compile(r'[ \t]*(?:he|she) said\.[ \t]*')
ADVISES_STAYING_BEHIND = re.compile(r'\bstay behind me\b', re.I)
PARTNER_UNDERSTANDS = re.compile(r'got it[,.!]', re.I)
PARTNER_REPORT = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})\.[ \t]*')
COMMANDER_PREVIOUS_REPORT = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})(?: casually)?[,.][ \t]*')
COMMANDER_REFUSES_TO_JUSTIFY = re.compile(r'\b(?:last|final) time I justify myself\b', re.I)
COMMANDER_SUGGESTS_JOINING = re.compile(r"\bwe[’\x27]re going\b.+\bto meet up with the others\b", re.I)
COMMANDER_GESTURES = re.compile(r'(?:He|She) gestured\.[ \t]*')
COMMANDER_REQUESTS_CARRYING = re.compile(r"\bwe[’\x27]ll need to haul (?:that|the) chest with us\b", re.I)
GROUP_HEEDS_OTHER_COMMANDER = re.compile(rf'\bwhen (?P<name>{REPORT_NAME}) commanded them\.')


def resumes_after_shielding_a_partner(sequence, pos, scene, response):
    thanks, request, decision, agrees = (sequence.row(pos + i, scene, count)
                                         for i, count in ((-1, 2), (3, 1), (8, 2), (9, 1)))
    if (response.before.strip() or not thanks or not RETURNS_FOR_PARTNER.fullmatch(thanks.words(0))
            or not bare(request) or not ASKS_FOR_HEALING_IN_COMBAT.search(request.words())
            or not PARTNER_HEALS.match(sequence.text(pos + 4) or '')
            or not PATIENT_NEARLY_RESTORED.search(sequence.text(pos + 7) or '')
            or not decision or not COMMAND_READY.fullmatch(decision.words(0))
            or not PATIENT_SAYS.fullmatch(gap(decision)) or not ADVISES_STAYING_BEHIND.search(decision.words())
            or not agrees or not PARTNER_UNDERSTANDS.fullmatch(agrees.words())):
        return
    partner = person(sequence, scene, PARTNER_REPORT.fullmatch(agrees.after))
    protectors = []
    for index in range(max(0, pos - 22), pos - 7):
        protection = PROTECTS_PARTNER.search(sequence.text(index) or '')
        if (protection and sequence.scenes.get(sequence.blocks[index].id) == scene
                and (protector := person(sequence, scene, protection))):
            protectors.append((sequence.blocks[index], protector))
    if partner and len(protectors) == 1:
        (source, patient), = protectors
        blocks = [source, *sequence.blocks[pos - 1:pos + 5], *sequence.blocks[pos + 7:pos + 10]]
        if (patient != partner and all(sequence.scenes.get(block.id) == scene for block in blocks)
                and (proof := _uninterrupted_proof(blocks, sequence.manual, dialogue_parts=sequence.positions))):
            yield [*assignments(patient, response, request), (decision.quotes[0], patient)], proof, ()


def directs_the_group_to_leave(sequence, pos, scene, directions):
    rebuke, haul = sequence.row(pos - 2, scene, 2), sequence.row(pos + 1, scene, 1)
    if (not rebuke or not haul or not COMMANDER_REFUSES_TO_JUSTIFY.search(rebuke.words())
            or not COMMAND_READY.fullmatch(directions.words(0)) or not PATIENT_SAYS.fullmatch(gap(directions))
            or not COMMANDER_GESTURES.fullmatch(haul.before) or not COMMANDER_REQUESTS_CARRYING.search(haul.words())):
        return
    leader = person(sequence, scene, COMMANDER_PREVIOUS_REPORT.fullmatch(gap(rebuke)))
    other = person(sequence, scene, GROUP_HEEDS_OTHER_COMMANDER.search(sequence.text(pos + 2) or ''))
    if (leader and other and leader != other and rebuke.quotes[0].get('basis') == 'explicit_reporting_clause'
            and sequence.speaker(rebuke.quotes[0]) == leader
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {leader, other}))):
        yield [(directions.quotes[1], leader), *assignments(leader, haul)], proof, ()


def witnessed_protection_and_departure(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 1)) and TRACKS_OPPONENT.fullmatch(row.after):
            yield from resumes_after_shielding_a_partner(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)) and COMMANDER_SUGGESTS_JOINING.search(row.words()):
            yield from directs_the_group_to_leave(sequence, pos, scene, row)
