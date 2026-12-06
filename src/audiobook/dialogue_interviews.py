"""Keep a live interview's printed speakers through its introduction and sign-off."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners
from .dialogue_exchange import NEW_PARTICIPANT
from .dialogue_explanations import _uninterrupted_proof
from .dialogue_identity import normalize_name
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


NAMED_INTERVIEW_GREETING = re.compile(
    rf"[ \t]+(?:beamed|chirped|said) (?P<name>{REPORT_NAME})\.[ \t]*")
HELLO = re.compile(r"(?:hi|hello|hey)[.!]",re.I)
ASKS_PERMISSION = re.compile(r"(?:can|may|could) I (?:give you an interview|interview you)\?",re.I)
MICROPHONE = re.compile(
    rf"It was (?P<name>{REPORT_NAME}), holding (?:an? )?(?:[a-z-]+ ){{0,3}}microphone\.")
CALLS_OUT = re.compile(rf"(?P<name>{REPORT_NAME})[!,][ \t]*(?:wait up|wait|hold on)[.!]",re.I)
FAMILIAR_VOICE = re.compile(r"[ \t]+cried (?P<label>a familiar (?:little |young )?voice)\.[ \t]*")
TURNS_AROUND = re.compile(
    r"(?:He|She) felt a tug on (?:the back of )?(?:his|her) (?:shirt|coat|sleeve)\.[ \t]+(?:He|She) turned\.")
BLINKS = re.compile(rf"(?P<name>{REPORT_NAME}) blinked\.[ \t]*")
AGREES = re.compile(r"(?:sure|okay|of course|yes)[.!]",re.I)
MUTUAL_BLINK = re.compile(
    rf"(?P<name>{REPORT_NAME}) blinked at (?P<guest>{REPORT_NAME})\.[ \t]+(?P=guest) blinked back\.")
HESITATES = re.compile(r"(?:um+|uh+|er+)[,.!]",re.I)

ADDRESSED_QUESTION = re.compile(rf"(?:so|well),?[ \t]+(?P<name>{REPORT_NAME})[!,][ \t]*$",re.I)
FEELINGS_QUESTION = re.compile(r"how(?:[’\x27]re| are) you feeling\?",re.I)
FEELINGS_REPLY = re.compile(r"(?:fine|good|all right|great|okay)[.!]",re.I)
POSITIVE_REACTION = re.compile(r"(?:awesome|great|wonderful|good)[.!]",re.I)
STRUGGLES_FOR_QUESTION = re.compile(
    rf"There was (?:another|a) silence as (?P<name>{REPORT_NAME}) struggled to come up with a question\.")
ASKS_ABILITY = re.compile(r"\bhow (?:come you[’\x27]re|are you|can you)\b[^.!?]{4,85}\?",re.I)
CONSIDERS = re.compile(rf"(?P<name>{REPORT_NAME}) thought about it, shrugged\.[ \t]*")
EXTENDS_ANSWER = re.compile(
    rf"(?P<name>{REPORT_NAME}) started struggling again, so (?P<guest>{REPORT_NAME}) tried to give a bit more[—–][ \t]*")
ADDS_CAVEAT = re.compile(r"\b(?:he|she) added (?:a bit|something) at the end[—–]")
CAVEAT = re.compile(r"unless\b",re.I)
SOUNDS_WISE = re.compile(r"\bthat was (?:really |very )?wise\b",re.I)

RETURNS_ON_AIR = re.compile(r"(?:okay[,!.][ \t]+)?back to you (?:guys|all|both)[.!]",re.I)
CAMERA_AWAY = re.compile(
    rf"The camera(?:-thing)? turned away and (?P<name>{REPORT_NAME}) let out a (?:big |long )?breath(?: of air)?\.[ \t]*")
RELIEF = re.compile(r"phew[.!]",re.I)
WIPES_BROW = re.compile(r"[ \t]+(?:He|She) wiped (?:his|her) brow\.[ \t]*")
AFTERWARD = re.compile(r"They started walking back together\.")
ANNOUNCES_JOB = re.compile(rf"(?P<name>{REPORT_NAME}),[ \t]+I got a job[.!]",re.I)
BEAMING_REPORT = re.compile(rf"[ \t]*beamed (?P<name>{REPORT_NAME})\.[ \t]*")
CONGRATULATES = re.compile(r"good job[,.!]",re.I)

BREATH_BEAT = re.compile(r"(?P<subject>He|She) let out a shaky breath\.")
YOU_AGREE = re.compile(rf"I don[’\x27]t know about you, (?P<name>{REPORT_NAME})[,!.]",re.I)
RELATIVE_REPORT = re.compile(r"[ \t]+(?P<subject>he|she) (?:said|went on)\.[ \t]*",re.I)
PROJECTS_OVER_CROWD = re.compile(
    rf"[ \t]+(?:screamed|shouted|yelled) (?P<name>{REPORT_NAME})\.[ \t]+"
    r"(?:He|She) was struggling to make (?:himself|herself) heard over the crowd\.[ \t]*")
COMPARES_SHOWINGS = re.compile(r"last time\b[^.!?]{6,110}\.[ \t]+this time\b",re.I)
NEXT_COMMENTATOR = re.compile(r"\b(?:listen to|look at) (?:this|the) crowd\b",re.I)
ANNOUNCER_AT_ARRAY = re.compile(
    r"(?P<actor>The (?:technician|operator|examiner)) cleared (?:his|her) throat and "
    r"(?P<verb>announced?)(?: [a-z]+ly)?,[ \t]*")
REPORT_TIME = re.compile(rf"(?P<name>{REPORT_NAME})[—–][ \t]*final (?:run[ -]time|time)[—–][ \t]*[^.!?]{{3,60}}[.!]",re.I)

SOUNDS_GOOD = re.compile(rf"That (?:all )?sounded (?:pretty )?good to (?P<name>{REPORT_NAME})\.[ \t]*")
PAYMENT_QUESTION = re.compile(rf"how much is (?P<name>{REPORT_NAME}) (?:giving|paying) us\?",re.I)
NEGOTIATED = re.compile(rf"Apparently, (?:she|he)[’\x27]d been negotiating[—–]with (?P<name>{REPORT_NAME})\.")
COULD_NOT_AGREE = re.compile(r"we couldn[’\x27]t come to (?:a deal|an agreement)[,.!]",re.I)


def starts_interview(sequence,pos,scene,row):
    camera = MICROPHONE.match(sequence.text(pos-1) or '')
    caller = sequence.row(pos-3,scene,1)
    response,ack,thinking = (sequence.row(pos+i,scene,1) for i in (1,2,4))
    if (not camera or not caller or not (voice:=FAMILIAR_VOICE.fullmatch(caller.after))
            or not TURNS_AROUND.fullmatch(sequence.text(pos-2) or '')
            or not response or not AGREES.fullmatch(response.words()) or not bare(ack) or not AGREES.fullmatch(ack.words())
            or not thinking or not HESITATES.fullmatch(thinking.words())
            or thinking.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    first,second = row.parts
    reporter = person(sequence,scene,NAMED_INTERVIEW_GREETING.fullmatch(row.text,first['end'],second['start']))
    guest = person(sequence,scene,BLINKS.fullmatch(response.before))
    gesture = MUTUAL_BLINK.fullmatch(sequence.text(pos+3) or '')
    if (reporter and guest and reporter!=guest and reporter==person(sequence,scene,camera)
            and guest==person(sequence,scene,CALLS_OUT.fullmatch(caller.words()))
            and thinking.quotes[0]['speaker']==reporter and gesture
            and reporter==person(sequence,scene,gesture)
            and addressed_owners(gesture['guest'],sequence.names(scene))=={guest}):
        fragment = caller.quotes[0]
        description = fragment['speaker']
        temporary = sequence.roles.get(description,{})
        people = {reporter,guest}
        replaceable = set()
        if temporary.get('scope_scene')==scene and temporary.get('label','').casefold()==voice['label']:
            people.add(description)
            replaceable.add(fragment['id'])
        if proof:=sequence.proof(pos-3,pos+4,scene,people):
            yield [*assignments(reporter,caller,row,ack),*assignments(guest,response)],proof,replaceable


def answers_interview(sequence,pos,scene,row):
    reply,reaction,more_question,gives_answer = (sequence.row(pos+i,scene,n)
                                              for i,n in ((1,1),(2,1),(4,2),(5,1)))
    elaborates,qualifies,reacts = (sequence.row(pos+i,scene,2) for i in (6,8,9))
    if (not bare(reply) or not FEELINGS_REPLY.fullmatch(reply.words())
            or not bare(reaction) or not POSITIVE_REACTION.fullmatch(reaction.words())
            or not more_question or not ASKS_ABILITY.search(more_question.words())
            or not gives_answer or not elaborates or not qualifies or not CAVEAT.match(qualifies.words(0))
            or not ADDS_CAVEAT.search(sequence.text(pos+7) or '') or not reacts or not SOUNDS_WISE.search(reacts.words())
            or row.quotes[0].get('basis')!='explicit_reporting_clause' or reacts.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    reporter = row.quotes[0]['speaker']
    guest = person(sequence,scene,ADDRESSED_QUESTION.fullmatch(row.words(0)))
    extends = EXTENDS_ANSWER.fullmatch(elaborates.before)
    silence = sequence.text(pos+3) or ''
    pause = STRUGGLES_FOR_QUESTION.match(silence)
    first,second = qualifies.parts
    if (reporter and guest and reporter!=guest and reacts.quotes[0]['speaker']==reporter and extends
            and reporter==person(sequence,scene,extends)
            and addressed_owners(extends['guest'],sequence.names(scene))=={guest}
            and reporter==person(sequence,scene,pause)
            and guest==person(sequence,scene,CONSIDERS.fullmatch(gives_answer.before))
            and RELATIVE_REPORT.fullmatch(qualifies.text,first['end'],second['start'])):
        people = {reporter,guest}
        proof = sequence.proof(pos,pos+9,scene,people)
        if (not proof and not NEW_PARTICIPANT.search(silence,pause.end())
                and all(owner in people for _,_,owner in sequence.subjects(pos+3,scene))
                and (opening:=sequence.proof(pos,pos+2,scene,people))
                and (ending:=sequence.proof(pos+4,pos+9,scene,people))
                and (pause_proof:=_uninterrupted_proof((sequence.blocks[pos+3],),sequence.manual))):
            proof = opening+pause_proof+ending
        if proof:
            yield [*assignments(guest,reply,gives_answer),*assignments(reporter,reaction),(qualifies.quotes[0],guest)],proof,()


def ends_interview(sequence,pos,scene,row):
    return_to_studio = sequence.row(pos-1,scene,1)
    job = sequence.row(pos+2,scene,1)
    praise = sequence.row(pos+3,scene,1)
    if (not bare(return_to_studio) or not RETURNS_ON_AIR.fullmatch(return_to_studio.words())
            or not AFTERWARD.fullmatch(sequence.text(pos+1) or '')
            or not job or not praise or not CONGRATULATES.fullmatch(praise.words())
            or praise.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    first,second = row.parts
    reporter = person(sequence,scene,CAMERA_AWAY.fullmatch(row.before))
    guest = sequence.owner(praise)
    if (reporter and guest and reporter!=guest and reporter==person(sequence,scene,BEAMING_REPORT.fullmatch(job.after))
            and guest==person(sequence,scene,ANNOUNCES_JOB.fullmatch(job.words()))
            and WIPES_BROW.fullmatch(row.text,first['end'],second['start'])
            and (proof:=sequence.proof(pos-1,pos+3,scene,{reporter,guest}))):
        yield assignments(reporter,return_to_studio,row,job),proof,()


def resumes_commentary(sequence,pos,scene,row):
    prior,responds = sequence.row(pos-2,scene,2),sequence.row(pos+2,scene,1)
    addressed = person(sequence,scene,YOU_AGREE.fullmatch(row.words(0)))
    breath = BREATH_BEAT.fullmatch(sequence.text(pos-1) or '')
    a,b = row.parts
    report = RELATIVE_REPORT.fullmatch(row.text,a['end'],b['start'])
    if (not prior or not responds or not addressed or not breath or not report
            or breath['subject'].casefold()!=report['subject'].casefold()
            or prior.quotes[0].get('basis')!='explicit_reporting_clause'
            or responds.quotes[0].get('basis') not in ('explicit_reporting_clause','verified_cast_report')):
        return
    speaker = prior.quotes[0]['speaker']
    if (speaker and speaker!=addressed and sequence.owner(responds)==addressed
            and (proof:=sequence.proof(pos-2,pos+2,scene,{speaker,addressed}))):
        yield [(row.quotes[0],speaker)],proof,()


def continues_call(sequence,pos,scene,row):
    before,after = sequence.row(pos-1,scene,1),sequence.row(pos+1,scene,2)
    if not before or not after or not NEXT_COMMENTATOR.search(after.words(0)):
        return
    speaker = person(sequence,scene,PROJECTS_OVER_CROWD.fullmatch(before.after))
    other = after.quotes[0]['speaker']
    if (speaker and other and speaker!=other and after.quotes[0].get('basis')=='explicit_reporting_clause'
            and (proof:=sequence.proof(pos-1,pos+1,scene,{speaker,other}))):
        yield assignments(speaker,row),proof,()


def asks_about_payment(sequence,pos,scene,row):
    reply = sequence.row(pos+1,scene,2)
    other = person(sequence,scene,PAYMENT_QUESTION.fullmatch(row.words()))
    viewer = person(sequence,scene,SOUNDS_GOOD.fullmatch(row.before))
    if (not other or not viewer or not reply or not COULD_NOT_AGREE.fullmatch(reply.words(0))
            or reply.quotes[0].get('basis')!='explicit_reporting_clause'
            or person(sequence,scene,NEGOTIATED.match(sequence.text(pos-3) or ''))!=other):
        return
    negotiator = reply.quotes[0]['speaker']
    if (negotiator and len({viewer,other,negotiator})==3
            and (proof:=sequence.proof(pos-3,pos+1,scene,{viewer,other,negotiator}))):
        yield assignments(viewer,row),proof,()


def witnessed_interviews(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if len(quotes)==1 and (row:=sequence.row(pos,scene,1)):
            if bare(row) and COMPARES_SHOWINGS.match(row.words()):
                yield from continues_call(sequence,pos,scene,row)
            elif row.before and PAYMENT_QUESTION.fullmatch(row.words()):
                yield from asks_about_payment(sequence,pos,scene,row)
        if len(quotes)==2 and (row:=sequence.row(pos,scene,2)):
            if HELLO.fullmatch(row.words(0)) and ASKS_PERMISSION.match(row.words()):
                yield from starts_interview(sequence,pos,scene,row)
            elif ADDRESSED_QUESTION.fullmatch(row.words(0)) and FEELINGS_QUESTION.fullmatch(row.words()):
                yield from answers_interview(sequence,pos,scene,row)
            elif CAMERA_AWAY.fullmatch(row.before) and RELIEF.fullmatch(row.words(0)):
                yield from ends_interview(sequence,pos,scene,row)
            elif YOU_AGREE.fullmatch(row.words(0)):
                yield from resumes_commentary(sequence,pos,scene,row)



REQUESTS_MICROPHONE = re.compile(r'\b(?:hand|pass|give) (?:over[ \t]+)?(?:me[ \t]+)?the (?:mic|microphone)\b',re.I)
REPORTER_HANDS_IT_OVER = re.compile(r'The reporter did(?:,[ \t]+[a-z]+ing)?\.')
FACES_CAMERA = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:grabbed|took|caught) it\.[ \t]+(?:And |He |She )?looked '
    r'straight into the (?:recording crystal|camera|lens)\.')
GRINS_TO_AUDIENCE = re.compile(
    r'[ \t]+(?:he|she) said, and grinned[^.!?]*\.[ \t]*(?:Baring [^.!?]+\.[ \t]*)?')
GREETS_RELATIVE = re.compile(r'(?:brother|sister)[.!][ \t]+how are you\?',re.I)
VIEWER_REACTS = re.compile(rf'(?P<name>{REPORT_NAME}) (?:went very still|sat very still|froze)\.')
VIEWER_SILENT = re.compile(rf'(?P<name>{REPORT_NAME}) (?:stayed|remained) silent\.')
SPEAKER_LOOK = re.compile(rf'(?P<name>{REPORT_NAME})[’\x27]s eyes (?:stayed|looked|were) [^.!?]+\.[ \t]*')
CONTINUES_TO_CAMERA = re.compile(rf'[ \t]+continued (?P<name>{REPORT_NAME})\.[ \t]+(?:He|She) [^.!?]+\.[ \t]*')
TILTS_HEAD = re.compile(r'(?:He|She) (?:cocked|tilted) (?:his|her) head\.[ \t]*')
RAISES_FINGER = re.compile(r'(?:He|She) held up (?:one|a) finger\.[ \t]*')
GRIN_WIDENS = re.compile(r'(?:His|Her) grin widened(?:,[ \t]+[^.!?]+)?\.[ \t]*')
WINKS_TO_VIEWER = re.compile(r'(?:He|She) winked\.[ \t]*')
HANDS_BACK_CAMERA = re.compile(
    r'(?:He|She) (?:tossed|handed|passed) (?:the )?(?:crystal|mic|microphone) (?:back )?to the reporter\b')


def addresses_a_viewer(sequence,pos,scene,row):
    speaker = row.quotes[0]['speaker']
    if (not speaker or row.quotes[0].get('basis')!='explicit_reporting_clause'
            or not REPORTER_HANDS_IT_OVER.fullmatch(sequence.text(pos+1) or '')
            or person(sequence,scene,FACES_CAMERA.fullmatch(sequence.text(pos+2) or ''))!=speaker):
        return
    greeting,followup,continues = (sequence.row(pos+i,scene,n) for i,n in ((3,2),(5,1),(7,2)))
    if (not greeting or not followup or not continues or not GREETS_RELATIVE.match(greeting.words())
            or not greeting.words(0).endswith('!') or greeting.before.strip() or greeting.after.strip()
            or not GRINS_TO_AUDIENCE.fullmatch(gap(greeting))
            or person(sequence,scene,SPEAKER_LOOK.fullmatch(followup.before))!=speaker
            or person(sequence,scene,CONTINUES_TO_CAMERA.fullmatch(gap(continues)))!=speaker):
        return
    audience = addressed_owners(greeting.words(0).rstrip('!'),sequence.names(scene))
    if (len(audience)!=1 or speaker in audience
            or audience!={person(sequence,scene,VIEWER_REACTS.match(sequence.text(pos+4) or ''))}
            or audience!={person(sequence,scene,VIEWER_SILENT.match(sequence.text(pos+6) or ''))}
            or sequence.turns.get(pos+4) or sequence.turns.get(pos+6)):
        return
    thinking,makes_offer,waits,concludes = (sequence.row(pos+i,scene,1) for i in range(8,12))
    if (not all((thinking,makes_offer,waits,concludes)) or not all(
            pattern.fullmatch(current.before) and not current.after.strip()
            for pattern,current in ((TILTS_HEAD,thinking),(RAISES_FINGER,makes_offer),
                                    (GRIN_WIDENS,waits),(WINKS_TO_VIEWER,concludes)))):
        return
    returns = pos+12
    if (not HANDS_BACK_CAMERA.match(sequence.text(returns) or '') or sequence.turns.get(returns)
            or sequence.scenes.get(sequence.blocks[returns].id)!=scene
            or not (end:=_uninterrupted_proof((sequence.blocks[returns],),sequence.manual))
            or not (proof:=sequence.proof(pos,pos+11,scene,{speaker}|audience))):
        return
    yield assignments(speaker,greeting,followup,thinking,makes_offer,waits,concludes),proof+end,()


def witnessed_camera_handoffs(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if (row:=sequence.row(pos,scene,2)) and REQUESTS_MICROPHONE.search(row.words()):
            yield from addresses_a_viewer(sequence,pos,scene,row)



FIELD_CORRESPONDENT = re.compile(
    r'[ \t]+(?:shouted|called|said) (?P<label>(?:an?|the) (?:[a-z-]+ ){1,4}(?P<gender>man|woman))\.')
LOCATION_GREETING = re.compile(r"I(?:[’\x27]m| am) coming to you (?:live )?from\b",re.I)
FIELD_SELF_INTRO = re.compile(rf"This is {REPORT_NAME},[ \t]+(?:your )?(?:field|local) reporter[.!]")
BROADCAST_CUT = re.compile(r'The (?:scene|picture|broadcast) (?:shifted|changed|cut away)\.')
CORRESPONDENT_POINTS = re.compile(
    r'[ \t]+(?P<subject>He|She) pointed (?:into|to|toward) (?:the )?(?:distance|horizon|scene)\b[^.!?]*\.[ \t]*')
CORRESPONDENT_NODS = re.compile(r'The (?:reporter|correspondent) nodded\.')
LOOKS_AT_THE_SCENE = re.compile(r'(?:look|look there|look here)[.!]',re.I)
REPORTS_LIVE = re.compile(r"I(?:[’\x27]m| am) reporting (?:to you )?live from\b",re.I)
REPORTS_ON_SITE = re.compile(r'[ \t]+(?P<subject>he|she) said\.[ \t]*')
GESTURES_AT_THE_SCENE = re.compile(r'(?:He|She) gestured (?:right )?(?:above|toward|behind|around)\b')
REPORTER_VISIBLE = re.compile(r'The (?:reporter|correspondent) was (?:hunched|standing|crouching|sitting)\b')
POINTS_FOR_VIEWERS = re.compile(
    r'[ \t]+(?P<subject>he|she) (?:cried|called|said), pointing (?:into|to|toward)\b[^.!?]+\.[ \t]*')


def correspondent_role(sequence,row,description):
    if description and row.quotes[0].get('basis')=='explicit_reporting_clause':
        owner = sequence.owner(row)
        if owner and (role:=sequence.roles.get(owner)):
            forms = {normalize_name(label) for label in (role['label'],*role.get('aliases',()))}
            if normalize_name(description['label']) in forms:
                return owner


def describes_the_scene(sequence,pos,scene,reporter,pronoun):
    explains,invites = sequence.row(pos+1,scene,2),sequence.row(pos+3,scene,1)
    if (not explains or not bare(invites) or explains.before.strip() or explains.after.strip()
            or not CORRESPONDENT_NODS.fullmatch(sequence.text(pos+2) or '')
            or not LOOKS_AT_THE_SCENE.match(invites.words())):
        return
    first,second = explains.parts
    action = CORRESPONDENT_POINTS.fullmatch(explains.text,first['end'],second['start'])
    if action and action['subject'].casefold()==pronoun:
        if proof:=sequence.proof(pos,pos+3,scene,{reporter}):
            yield assignments(reporter,explains,invites),proof,()


def reports_from_the_field(sequence,pos,scene,reporter,pronoun):
    location,followup = sequence.row(pos+1,scene,2),sequence.row(pos+4,scene,2)
    if (not location or not followup or location.before.strip() or location.after.strip()
            or followup.before.strip() or followup.after.strip()
            or not REPORTS_LIVE.match(location.words(0)) or not LOOKS_AT_THE_SCENE.fullmatch(followup.words(0))
            or not GESTURES_AT_THE_SCENE.match(sequence.text(pos+2) or '')
            or not REPORTER_VISIBLE.match(sequence.text(pos+3) or '')):
        return
    begins,continues = location.parts
    look,details = followup.parts
    report = REPORTS_ON_SITE.fullmatch(location.text,begins['end'],continues['start'])
    points = POINTS_FOR_VIEWERS.fullmatch(followup.text,look['end'],details['start'])
    if (report and points and report['subject']==points['subject']==pronoun
            and (proof:=sequence.proof(pos,pos+4,scene,{reporter}))):
        yield assignments(reporter,location,followup),proof,()


def witnessed_correspondents(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if not (row:=sequence.row(pos,scene,1)) or row.before.strip():
            continue
        description = FIELD_CORRESPONDENT.match(row.after)
        reporter = correspondent_role(sequence,row,description)
        if not reporter:
            continue
        pronoun = {'man':'he','woman':'she'}[description['gender']]
        if (LOCATION_GREETING.match(row.words()) and pos>0
                and BROADCAST_CUT.fullmatch(sequence.text(pos-1) or '')):
            yield from describes_the_scene(sequence,pos,scene,reporter,pronoun)
        elif FIELD_SELF_INTRO.fullmatch(row.words()):
            yield from reports_from_the_field(sequence,pos,scene,reporter,pronoun)
