"""Keep a live interview's printed speakers through its introduction and sign-off."""

import re

from .cast_sequence import REPORT, assignments, bare
from .core import digest
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners, compatible
from .dialogue_exchange import NEW_PARTICIPANT
from .dialogue_explanations import _paragraph_proof, _uninterrupted_proof
from .dialogue_identity import PERSON_TOKEN, normalize_name
from .dialogue_lessons import explicit_owner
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


OFFERS_QUICK_INTERVIEW = re.compile(r"\bare you free for (?:a quick |an )?interview\?",re.I)
PASSES_TO_COLLEAGUE = re.compile(rf"(?:passing (?:it )?off to you|over to you), (?P<name>{REPORT_NAME})[.!]$")
REPORTER_BEGINS = re.compile(
    r"\bthe (?:panting |nervous |breathless )?reporter (?:started|began) (?:stammering|talking|speaking) at (?:him|her)\.")
SHRUGS = re.compile(rf"(?P<name>{REPORT_NAME}) shrugged\.")
ASKS_ABOUT_COMPOSURE = re.compile(r"\bhow(?:[’\x27]d| did) you stay (?:so )?calm\b",re.I)
CONSIDERS_FAMILIAR_QUESTION = re.compile(rf"(?P<name>{REPORT_NAME}) got this kind of question\b")
DENIES_COMPOSURE = re.compile(r"I (?:wasn[’\x27]t|was not) calm[,.!]",re.I)
EXPLAINS_CALMLY = re.compile(r"[ \t]*(?P<subject>he|she) explained\.[ \t]*")
SURPRISED_INTERVIEWER = re.compile(r"[ \t]*(?P<subject>He|She) didn[’\x27]t seem to expect that answer\.[ \t]*")
LAUGHS_BRIEFLY = re.compile(r"[ \t]*(?P<subject>He|She) gave a (?:little|short) laugh\.[ \t]*")
ASKS_ABOUT_DOUBT = re.compile(r"\bdid you have any doubts\b",re.I)
DENIES_DOUBT = re.compile(r"No[.!]",re.I)
REASSURES = re.compile(r"Don[’\x27]t be[.!]",re.I)
RATTLED_INTERVIEWER = re.compile(r"\bwe were getting (?:nervous|worried)\b",re.I)
ANSWERS_AT_A_LOSS = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:wasn[’\x27]t sure|didn[’\x27]t know) what to say to that(?: either)?\.[ \t]*")
COMPANION_INTERVENES = re.compile(r"(?:Thankfully, )?(?:[A-Z][\w’-]* )+jumped in\b")
SHEEPISH_GESTURE = re.compile(
    r"[ \t]*(?P<subject>He|She) looked (?:a little |a bit )?sheepish\.[ \t]+"
    r"(?P=subject) puffed out (?:his|her) cheeks\.[ \t]*")
REFLECTS_ON_OWN_WORK = re.compile(
    r"I mean[—–][^.!?]{15,150}\bI (?:definitely )?(?:coulda|could have|could’ve) done better\b",re.I)

def accepts_a_reporters_questions(sequence,pos,scene,row):
    handoff,consent,question,reaction = (sequence.row(pos+i,scene,n) for i,n in ((-5,2),(1,1),(2,1),(4,2)))
    if (not bare(row) or not handoff or not bare(consent) or not AGREES.fullmatch(consent.words())
            or not bare(question) or not ASKS_ABOUT_COMPOSURE.search(question.words())
            or not bare(reaction) or not DENIES_COMPOSURE.fullmatch(reaction.words(0))
            or not (explanation:=EXPLAINS_CALMLY.fullmatch(gap(reaction)))
            or not REPORTER_BEGINS.search(sequence.text(pos-1) or '')):
        return
    reporter = person(sequence,scene,PASSES_TO_COLLEAGUE.search(handoff.words()))
    guest = person(sequence,scene,SHRUGS.fullmatch(sequence.text(pos-2) or ''))
    adviser = sequence.row(pos-3,scene,2)
    if (not reporter or not guest or guest==reporter or not adviser
            or 'interview' not in adviser.words(0).casefold()
            or guest!=person(sequence,scene,CONSIDERS_FAMILIAR_QUESTION.match(sequence.text(pos+3) or ''))
            or not compatible(sequence.roles[guest],explanation['subject'])):
        return
    guide = {owner for _,_,owner in sequence.subjects(pos-3,scene)}-{guest,reporter}
    if len(guide)!=1:
        return
    anchor = sequence.speaker(handoff.quotes[0])
    actors = {reporter,guest,*guide,anchor}-{None}
    if proof:=sequence.proof(pos-5,pos+4,scene,actors):
        yield assignments(reporter,row,question)+assignments(guest,consent,reaction),proof,()
    surprise,more,no = (sequence.row(pos+i,scene,n) for i,n in ((5,2),(7,1),(8,1)))
    if (not surprise or surprise.before.strip() or not (turned:=SURPRISED_INTERVIEWER.fullmatch(gap(surprise)))
            or not (laugh:=LAUGHS_BRIEFLY.fullmatch(surprise.after)) or turned['subject']!=laugh['subject']
            or not compatible(sequence.roles[reporter],turned['subject'].casefold())
            or guest!=person(sequence,scene,SHRUGS.match(sequence.text(pos+6) or ''))
            or not bare(more) or not ASKS_ABOUT_DOUBT.search(more.words())
            or not bare(no) or not DENIES_DOUBT.fullmatch(no.words())):
        return
    if proof:=sequence.proof(pos-5,pos+8,scene,actors):
        yield assignments(reporter,surprise,more),proof,()


def reassures_a_reporter(sequence,pos,scene,row):
    guest = person(sequence,scene,ANSWERS_AT_A_LOSS.fullmatch(row.before))
    previous,following = (sequence.row(pos+i,scene,2) for i in (-1,1))
    if (not guest or row.after.strip() or not previous or not following
            or not RATTLED_INTERVIEWER.search(previous.words())
            or not COMPANION_INTERVENES.match(following.before)):
        return
    reporter = sequence.speaker(previous.quotes[0])
    companion = {owner for _,_,owner in sequence.subjects(pos+1,scene)}-{guest,reporter}
    if reporter and reporter!=guest and len(companion)==1:
        if proof:=sequence.proof(pos-1,pos+1,scene,{guest,reporter,*companion}):
            yield assignments(guest,row),proof,()


def assesses_own_contribution(sequence,pos,scene,row):
    middle,last = row.parts[1:]
    action = SHEEPISH_GESTURE.fullmatch(row.text,middle['end'],last['start'])
    speaker = row.quotes[0]['speaker']
    if (not bare(row) or not action or not speaker or row.quotes[0].get('basis')!='explicit_reporting_clause'
            or sequence.speaker(row.quotes[1]) not in (None,speaker)
            or not compatible(sequence.roles[speaker],action['subject'].casefold())
            or not REFLECTS_ON_OWN_WORK.match(row.words())):
        return
    if proof:=sequence.proof(pos,pos,scene,{speaker}):
        yield [(row.quotes[2],speaker)],proof,()


def interviews_after_a_return(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if row:=sequence.row(pos,scene,1):
            if OFFERS_QUICK_INTERVIEW.search(row.words()):
                yield from accepts_a_reporters_questions(sequence,pos,scene,row)
            elif REASSURES.fullmatch(row.words()):
                yield from reassures_a_reporter(sequence,pos,scene,row)
        elif row:=sequence.row(pos,scene,3):
            yield from assesses_own_contribution(sequence,pos,scene,row)


SIGN_OFF = re.compile(r"stay safe(?:,[ \t]*(?:okay|all right))?[.!?]",re.I)
SAW_OFF = re.compile(r"She saw him off(?: (?:at|in|by) (?:the )?[a-z ]{2,45})?\.")
ARRANGED_TRANSPORT = re.compile(
    rf"(?P<name>{REPORT_NAME}) had (?:gotten|arranged|secured) (?:him|her) (?:transportation|a passage|a ride)\b")
ARRANGES_PASSAGE = re.compile(
    rf"(?P<name>{REPORT_NAME}) was to take\b[^.!?]+\.[ \t]+From there, she[’\x27]d (?:gotten|arranged)\b")
MURMURED_GOODBYE = re.compile(r"[ \t]+she (?:murmured|whispered)\.")
LIVE_INTRO = re.compile(
    rf"This is (?P<name>{REPORT_NAME}) from [A-Z][A-Za-z0-9 &'’-]+?,[ \t]+(?:coming at you |reporting )live from\b")
REPORTING_ON_LOCATION = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:had to shout|shouted|spoke up)\b[^.!?]{{0,130}}"
    r"\b(?:recording crystal|microphone|camera)\b")
REPORTER_POINTS = re.compile(rf"(?P<name>{REPORT_NAME}) pointed (?:down below|down|ahead|toward)\b[^.!?]+\.[ \t]*")
LOOK_CLOSER = re.compile(r"\blet[’\x27]s (?:get|take) a closer look\b",re.I)
DESCENDS_FOR_REPORT = re.compile(r"The [A-Za-z -]{2,40} (?:swooped|dipped|descended) down\b[^.!?]*\.[ \t]*")
SHUDDERED = re.compile(rf"[ \t]+(?P<name>{REPORT_NAME}) (?:shuddered|shivered)\.[ \t]*")
COHOST_COMMENT = re.compile(r"She pursed her lips\.[ \t]*")
REPORTER_ADDRESS = re.compile(rf"\b(?P<name>{REPORT_NAME})[—–,!.]")
NARRATED_SHAKE = re.compile(r"He shook his head\.[ \t]*")
REPORTS_DANGER = re.compile(r"\b(?:dungeon|rank|danger|threat|minions?|monsters?)\b",re.I)
COHOST_GASPS = re.compile(r"She (?:frantically )?scanned her (?:mini[- ]map|monitor|screen)\. Then gasped\.[ \t]*")
ON_AIR_ASIDE = re.compile(r"for (?:the )?(?:viewers|listeners) at home,",re.I)
FIELD_REPORT = re.compile(
    rf"[ \t]+said (?P<name>{REPORT_NAME})(?:,[ \t]+sounding (?:a little |rather )?"
    r"(?:strangled|breathless|shaken|dazed)|,[ \t]+nodding)?\.[ \t]*")


def interposed_speaker(sequence,scene,row):
    if row:
        first,second = row.parts
        name = FIELD_REPORT.fullmatch(row.text,first['end'],second['start'])
        return person(sequence,scene,name)


def goodbyes_before_departure(sequence,pos,scene,row):
    witness = sequence.text(pos-4) or ''
    arranger = person(sequence,scene,ARRANGED_TRANSPORT.search(witness))
    traveler = person(sequence,scene,ARRANGES_PASSAGE.search(sequence.text(pos-2) or ''))
    if (arranger and traveler and arranger!=traveler and not row.before.strip()
            and SAW_OFF.fullmatch(sequence.text(pos-1) or '') and MURMURED_GOODBYE.match(row.after)
            and (proof:=sequence.proof(pos-4,pos,scene,{arranger,traveler}))):
        yield assignments(arranger,row),proof,()


def follows_live_introduction(sequence,pos,scene,row):
    introduction = LIVE_INTRO.match(row.words())
    reporter = person(sequence,scene,introduction)
    if (not reporter or not bare(row)
            or reporter!=person(sequence,scene,REPORTING_ON_LOCATION.match(sequence.text(pos+1) or ''))):
        return
    if proof:=sequence.proof(pos,pos+1,scene,{reporter}):
        yield assignments(reporter,row),proof,()

    points,report = sequence.row(pos+4,scene,1),sequence.row(pos+5,scene,2)
    if (not points or not report or not LOOK_CLOSER.search(points.words())
            or person(sequence,scene,REPORTER_POINTS.fullmatch(points.before))!=reporter
            or not DESCENDS_FOR_REPORT.fullmatch(report.before)):
        return
    first,second = report.parts
    reaction = SHUDDERED.fullmatch(report.text,first['end'],second['start'])
    if person(sequence,scene,reaction)==reporter:
        if proof:=sequence.proof(pos+4,pos+5,scene,{reporter}):
            yield assignments(reporter,points,report),proof,()


def continues_field_reporting(sequence,pos,scene,row):
    previous = sequence.row(pos-1,scene,2)
    reporter = interposed_speaker(sequence,scene,previous)
    if not reporter or row.after.strip():
        return
    if NARRATED_SHAKE.fullmatch(row.before):
        if not REPORTS_DANGER.search(previous.words()) or not REPORTS_DANGER.search(row.words()):
            return
        actors = {reporter}
    elif COHOST_COMMENT.fullmatch(row.before):
        addressed = person(sequence,scene,REPORTER_ADDRESS.search(row.words()))
        if not addressed or addressed==reporter:
            return
        actors = {reporter,addressed}
    elif (COHOST_GASPS.fullmatch(row.before) and row.words().casefold() in ('look!','look there!')
          and not previous.before.strip() and not previous.after.strip()):
        if proof:=sequence.proof(pos,pos,scene,{reporter}):
            # The previous quoted report may describe the arrival of people in
            # the shot. Its only narration is the host's interposed name.
            yield assignments(reporter,row),_paragraph_proof((previous,))+proof,()
        return
    else:
        return
    if proof:=sequence.proof(pos-1,pos,scene,actors):
        yield assignments(reporter,row),proof,()


def completes_live_update(sequence,pos,scene,row):
    reporter = interposed_speaker(sequence,scene,row)
    if (reporter and not row.before.strip() and not row.after.strip()
            and (proof:=sequence.proof(pos,pos,scene,{reporter}))):
        yield [(row.quotes[1],reporter)],proof,()


def witnessed_field_reports(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if len(quotes)==1 and (row:=sequence.row(pos,scene,1)):
            if SIGN_OFF.fullmatch(row.words()):
                yield from goodbyes_before_departure(sequence,pos,scene,row)
            elif LIVE_INTRO.match(row.words()):
                yield from follows_live_introduction(sequence,pos,scene,row)
            elif row.before.startswith(('He shook','She pursed','She scanned','She frantically scanned')):
                yield from continues_field_reporting(sequence,pos,scene,row)
        elif len(quotes)==2 and (row:=sequence.row(pos,scene,2)) and ON_AIR_ASIDE.fullmatch(row.words(0)):
            yield from completes_live_update(sequence,pos,scene,row)


CROWD_GASPS = re.compile(rf'The crowd gasped\.[ \t]+So did (?P<name>{REPORT_NAME})\.')
CHEERS_ON = re.compile(r"c[’\x27]mon[,.][ \t]+[^.!?]{2,45}[.!]", re.I)
CRIES_AT_PROJECTION = re.compile(
    r'[ \t]*she cried, glued to the projection\.[ \t]+For a second it was like she forgot '
    r'she was supposed to be commentating\.[ \t]*')
KNOWS_YOU_CAN = re.compile(r"you[’\x27]ve got this[.!]", re.I)
JAW_DROPS = re.compile(rf'(?P<name>{REPORT_NAME})[’\x27]s jaw hung slack\.[ \t]*')
CURSES_IN_SURPRISE = re.compile(r'(?:holy [a-z-]+|damn)[.!]', re.I)
OTHER_COMMENTATOR_LAUGHS = re.compile(
    rf'[ \t]*laughed (?P<name>{REPORT_NAME}), breathless and grinning\.[ \t]*')
REMEMBERS_BROADCAST = re.compile(r'\bthey seemed to remember there was supposed to be commentating\.')
ASKS_HOW_MANY = re.compile(r'how many (?:fighters|opponents|people) was that[!?]+', re.I)
GUESSES_COUNT = re.compile(r'[a-z-]{2,20}\?[ \t]+[a-z-]{2,20}, even\?', re.I)
NEARS_RECORD = re.compile(r'\bhe must be getting close to\b[^.!?]{4,65}\brecord\b', re.I)
ASSISTANT_UPDATE = re.compile(
    rf'An assistant ran up to (?P<name>{REPORT_NAME}), whispered something in his ear, and he nodded\.[ \t]*')
ANNOUNCES_COUNT = re.compile(r"I[’\x27]m hearing we[’\x27]re (?:just )?(?:around|at|near)\b", re.I)
CITES_SHOWING = re.compile(r'\b(?:after|given) that last showing\b', re.I)
NAMED_FERVENT_REPLY = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME}) fervently\.[ \t]*')
NEW_COMMENTATOR = re.compile(
    r'\b(?:(?:another|a new|a third) (?:announcer|presenter|commentator|host)|'
    r'(?:took over|joined) the (?:broadcast|commentary))\b', re.I)
VOICE_GONE_HOARSE = re.compile(
    rf'[ \t]*By now (?P<name>{REPORT_NAME}) had gone hoarse\.[ \t]+His hair was in disarray\.[ \t]*')
BEFORE_SKEPTIC = re.compile(rf"He[’\x27]d been a firm (?P<name>{REPORT_NAME}) skeptic before\b")
PRAISES_FORCE = re.compile(r'\bforce of nature[.!]', re.I)
NAMED_GASP = re.compile(rf'(?P<name>{REPORT_NAME}) gasped\.')
POINTS_OUT_DETAIL = re.compile(r'look[—–:,][ \t]*over his shoulder[.!]', re.I)
DETAIL_REPORT = re.compile(r'[ \t]*she cried\.[ \t]*')
NOTICES_CHAIN = re.compile(r"it[’\x27]s the chain[.!]", re.I)
PROTECTS_THE_FIGHTER = re.compile(
    rf'\b[Ww]here it protected, (?P<name>{REPORT_NAME}) was only (?:smashed|bruised|hurt)\.')
PLANNED_DETAIL = re.compile(r'he planned that too[!?]+', re.I)
YANKS_HAIR = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) looked ready to yank out his hair\.')
NAMED_QUESTION = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})\.[ \t]*')

def cheers_during_broadcast(sequence, pos, scene, row):
    speaker = person(sequence, scene, CROWD_GASPS.fullmatch(sequence.text(pos - 1) or ''))
    if (speaker and CRIES_AT_PROJECTION.fullmatch(gap(row)) and KNOWS_YOU_CAN.fullmatch(row.words())
            and (proof := sequence.proof(pos - 1, pos, scene, {speaker}))):
        yield assignments(speaker, row), proof, ()


def reacts_to_a_turnaround(sequence, pos, scene, row):
    remark = sequence.row(pos + 1, scene, 2)
    if not remark or not REMEMBERS_BROADCAST.search(sequence.text(pos + 2) or ''):
        return
    speaker = person(sequence, scene, JAW_DROPS.fullmatch(row.before))
    other = person(sequence, scene, OTHER_COMMENTATOR_LAUGHS.fullmatch(gap(remark)))
    if speaker and other and speaker != other and (proof := sequence.proof(pos, pos + 2, scene, {speaker, other})):
        yield assignments(speaker, row), proof, ()


def repeats_an_address(sequence, pos, scene, row):
    inquiry, estimate = (sequence.row(pos + i, scene, 1) for i in (-2, -1))
    cohost = person(sequence, scene, YOU_AGREE.search(row.words()))
    if (not cohost or not bare(inquiry) or not ASKS_HOW_MANY.fullmatch(inquiry.words())
            or not bare(estimate) or not GUESSES_COUNT.fullmatch(estimate.words())):
        return
    for end in range(pos + 1, min(len(sequence.blocks), pos + 25)):
        text = sequence.text(end)
        if not text or sequence.scenes[sequence.blocks[end].id] != scene or NEW_COMMENTATOR.search(text):
            return
        later = sequence.row(end, scene, 2)
        if not later or not CITES_SHOWING.search(later.words(0)):
            continue
        update = sequence.row(end - 1, scene, 1)
        speaker = person(sequence, scene, NAMED_FERVENT_REPLY.fullmatch(gap(later)))
        if (not update or not ANNOUNCES_COUNT.match(update.words()) or not speaker or speaker == cohost
                or person(sequence, scene, YOU_AGREE.match(later.words(0))) != cohost
                or person(sequence, scene, ASSISTANT_UPDATE.fullmatch(update.before)) != cohost):
            return
        if any(q.get('basis') == 'explicit_reporting_clause' and q['speaker'] not in {speaker, cohost}
               for index in range(pos + 1, end) for q in sequence.turns.get(index, ())):
            return
        if proof := _uninterrupted_proof(sequence.blocks[pos - 2:end + 1], sequence.manual):
            yield assignments(speaker, row), proof, ()
        return


def relays_the_count(sequence, pos, scene, row):
    speaker = person(sequence, scene, ASSISTANT_UPDATE.fullmatch(row.before))
    reply = sequence.row(pos + 1, scene, 2)
    if not speaker or not reply or person(sequence, scene, YOU_AGREE.match(reply.words(0))) != speaker:
        return
    other = person(sequence, scene, NAMED_FERVENT_REPLY.fullmatch(gap(reply)))
    if other and other != speaker and (proof := sequence.proof(pos, pos + 1, scene, {speaker, other})):
        yield assignments(speaker, row), proof, ()


def loses_composure(sequence, pos, scene, row):
    speaker = person(sequence, scene, VOICE_GONE_HOARSE.fullmatch(gap(row)))
    following = sequence.text(pos + 1) or ''
    earlier_skepticism = BEFORE_SKEPTIC.match(following)
    athlete = person(sequence, scene, earlier_skepticism)
    if (speaker and athlete and speaker != athlete and PRAISES_FORCE.search(row.words())
            and (proof := sequence.proof(pos, pos, scene, {speaker}))
            and sequence.scenes[sequence.blocks[pos + 1].id] == scene):
        evidence = {'block':sequence.blocks[pos + 1].id, 'start':0, 'end':earlier_skepticism.end(),
                    'visible_sha256':digest(earlier_skepticism[0].encode())}
        yield assignments(speaker, row), [*proof, evidence], ()


def points_out_the_protection(sequence, pos, scene, row):
    question, reply = (sequence.row(pos + i, scene, 1) for i in (-2, 2))
    if (not question or not reply or not DETAIL_REPORT.fullmatch(gap(row))
            or not NOTICES_CHAIN.fullmatch(row.words()) or not PLANNED_DETAIL.fullmatch(reply.words())):
        return
    speaker = person(sequence, scene, NAMED_GASP.fullmatch(sequence.text(pos - 1) or ''))
    other = person(sequence, scene, NAMED_QUESTION.fullmatch(question.after))
    athlete = person(sequence, scene, PROTECTS_THE_FIGHTER.search(sequence.text(pos + 1) or ''))
    if (speaker and other and athlete and len({speaker, other, athlete}) == 3
            and other == person(sequence, scene, YANKS_HAIR.fullmatch(reply.after))
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {speaker, other, athlete}))):
        yield [*assignments(speaker, row), *assignments(other, reply)], proof, ()


def witnessed_broadcast_reactions(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 1)):
            if CURSES_IN_SURPRISE.fullmatch(row.words()):
                yield from reacts_to_a_turnaround(sequence, pos, scene, row)
            elif NEARS_RECORD.search(row.words()):
                yield from repeats_an_address(sequence, pos, scene, row)
            elif ANNOUNCES_COUNT.match(row.words()):
                yield from relays_the_count(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)):
            if CHEERS_ON.fullmatch(row.words(0)):
                yield from cheers_during_broadcast(sequence, pos, scene, row)
            elif POINTS_OUT_DETAIL.fullmatch(row.words(0)):
                yield from points_out_the_protection(sequence, pos, scene, row)
            elif PRAISES_FORCE.search(row.words()):
                yield from loses_composure(sequence, pos, scene, row)


EXPEDITION_INTRO = re.compile(r'[—–-]?[ \t]*on the scene with\b.+\bexpedition[.!]', re.I)
ONSCREEN_REPORTER = re.compile(
    r'\b(?:scene|picture) began to play[—–:][ \t]*an? (?P<feature>[a-z]+-haired) '
    r'(?:old |young )?(?P<gender>man|woman)\b.*?\b(?:talking|speaking)\b.*?\binto the (?:screen|camera)\.')
EXPEDITION_LISTING = re.compile(r'[ \t]*(?:called|said) the reporter\.[ \t]*')
EXPEDITION_PROFILE = re.compile(r'\bWorld Rank[ \t]+#?\d+\b', re.I)
EXPEDITION_FINAL_PROFILE = re.compile(r'\band finally[.…]+$', re.I)
EXPEDITION_LEADER = re.compile(r'\bWorld Rank[ \t]+#?\d+,? .+?[—–][ \t]*(?P<title>The [A-Z][\w-]*(?: [A-Z][\w-]*){1,3}),')
EXPEDITION_DEPARTURE = re.compile(r'(?:and[ \t]+)?off they went[,.!]', re.I)
EXPEDITION_SENDOFF = re.compile(r'(?:there they go|off they go)[.!]', re.I)
EXPEDITION_SENDOFF_TAG = re.compile(r'[ \t]*said the reporter(?: [a-z]+ly)?\.[ \t]*')
EXPEDITION_PROGRESS = re.compile(r'they[’\x27]re (?:moving|advancing|heading) onto the \w+ floor now[,.!]', re.I)
EXPEDITION_REPORT = re.compile(r'[ \t]*said (?P<label>the [a-z]+-haired reporter)\.[ \t]*')
EXPEDITION_COLLEAGUE = re.compile(r'[ \t]*said (?:his|her) co-commentator\b')
EXPEDITION_STILL_LEADING = re.compile(r'\b(?P<title>the [a-z]+(?: [a-z]+){1,3}) leading the way\b', re.I)


def credited_expedition_reporter(sequence, first, feature, title):
    for pos in range(first + 1, min(len(sequence.blocks) - 2, first + 160)):
        quotes = sequence.turns.get(pos, ())
        if len(quotes) != 2 or quotes[0].get('basis') != 'explicit_reporting_clause':
            continue
        scene = quotes[0]['scene']
        report = sequence.row(pos, scene, 2)
        if not report or not EXPEDITION_PROGRESS.fullmatch(report.words(0)):
            continue
        credit = EXPEDITION_REPORT.fullmatch(gap(report))
        reporter = sequence.speaker(quotes[0])
        if not credit or not reporter or normalize_name(credit['label']) != f'the {feature} reporter':
            return
        role = sequence.roles[reporter]
        if normalize_name(role['label']) != normalize_name(credit['label']):
            return
        colleague = sequence.row(pos + 1, scene, 2)
        answer = sequence.row(pos + 2, scene, 1)
        leading = answer and EXPEDITION_STILL_LEADING.search(answer.words())
        if (colleague and EXPEDITION_COLLEAGUE.match(gap(colleague)) and bare(answer)
                and leading and normalize_name(leading['title']) == normalize_name(title)):
            proof = _uninterrupted_proof(sequence.blocks[pos:pos + 3], sequence.manual)
            if proof:
                return reporter, proof
        return


def expedition_sendoff(sequence, first, scene):
    for index in range(first, len(sequence.blocks)):
        if sequence.scenes.get(sequence.blocks[index].id) != scene or sequence.text(index) is None:
            return
        if not sequence.turns.get(index):
            continue
        row = sequence.row(index, scene, 2)
        if (row and not row.before.strip() and not row.after.strip()
                and EXPEDITION_DEPARTURE.match(sequence.text(index - 1) or '')
                and EXPEDITION_SENDOFF.match(row.words(0))
                and EXPEDITION_SENDOFF_TAG.fullmatch(gap(row))):
            proof = _uninterrupted_proof(sequence.blocks[first:index + 1], sequence.manual,
                                         dialogue_parts=sequence.positions)
            if proof:
                return row, proof
        return


def introduces_the_expedition(sequence, pos, scene, intro, *, include_tagged_turns):
    screen = ONSCREEN_REPORTER.search(sequence.text(pos - 2) or '')
    spoken = REPORTS_ON_SITE.fullmatch(intro.after)
    if (not screen or intro.before.strip() or not spoken
            or spoken['subject'] != {'man': 'he', 'woman': 'she'}[screen['gender']]):
        return
    tagged, second, third, fourth, last = (sequence.row(pos + offset, scene, 1)
                                        for offset in (4, 6, 8, 9, 11))
    if (not tagged or tagged.before.strip() or not EXPEDITION_LISTING.fullmatch(tagged.after)
            or not EXPEDITION_PROFILE.search(tagged.words()) or not bare(second) or not bare(third)
            or not fourth or not fourth.before.strip() or fourth.after.strip()
            or not EXPEDITION_PROFILE.search(fourth.words()) or not EXPEDITION_FINAL_PROFILE.search(fourth.words())
            or not bare(last) or not (leader := EXPEDITION_LEADER.search(last.words()))
            or any(sequence.scenes.get(block.id) != scene for block in sequence.blocks[pos - 2:pos + 12])
            or any(sequence.turns.get(pos + i) for i in (-2, -1, 1, 2, 3, 5, 7, 10))):
        return
    proof = _uninterrupted_proof(sequence.blocks[pos - 2:pos + 12], sequence.manual,
                                 dialogue_parts=sequence.positions)
    if proof and (credit := credited_expedition_reporter(sequence, pos + 11, screen['feature'], leader['title'])):
        reporter, evidence = credit
        yield assignments(reporter, intro, second, third, fourth, last), proof + evidence, ()
        if include_tagged_turns:
            yield assignments(reporter, tagged), proof + evidence, (tagged.quotes[0]['id'],)
            if sendoff := expedition_sendoff(sequence, pos + 12, scene):
                row, departure = sendoff
                yield assignments(reporter, row), proof + departure + evidence, tuple(q['id'] for q in row.quotes)


def witnessed_expedition_broadcasts(sequence, *, include_tagged_turns=False):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 1)) and EXPEDITION_INTRO.fullmatch(row.words()):
            yield from introduces_the_expedition(sequence, pos, scene, row, include_tagged_turns=include_tagged_turns)


COMMENTATORS_APPEAR = re.compile(r'\bflickered to two reporters\b.*\bprojector\b', re.I)
COMMENTATOR_EXCLAIMS = re.compile(r'heavens[.!]', re.I)
COMMENTATOR_HAS_MUSTACHE = re.compile(
    r'[ \t]*cried one of the men, a (?:mustached|moustached) (?:guy|man)\.[ \t]*')
COMMENTATOR_CITES_MOMENTUM = re.compile(r'look at (?:him|her) go[!.]', re.I)
COMMENTATOR_ASSESSES_PACE = re.compile(r'\bsetting a blistering pace\b', re.I)
COMMENTATOR_HAS_NO_HAIR = re.compile(
    r'[ \t]*went the other reporter, a (?:short )?bald (?:guy|man)\.[ \t]*')
COMMENTATOR_COMPARES_TIMES = re.compile(r'\bmuch faster than\b.+\bpace last time\b', re.I)
COMMENTATOR_CALLS_THE_BOSS = re.compile(r'\bhere comes the boss[.!]', re.I)
COMMENTATOR_IS_NAMED = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})\.[ \t]*')
COMMENTATOR_ANNOUNCES_DURATION = re.compile(r'\b(?:layers|rounds|laps) in [\w -]+ minutes[!.]', re.I)
COMMENTATOR_ROARS = re.compile(rf'[ \t]*roared (?P<name>{REPORT_NAME}), voice strangled\.')


def recognizes_commentators_by_appearance(sequence, pos, scene, enthusiasm):
    pace, boss, time, summary = (sequence.row(pos + i, scene, count) for i, count in ((4, 2), (5, 2), (10, 2), (11, 1)))
    if (enthusiasm.before.strip() or enthusiasm.after.strip()
            or not COMMENTATORS_APPEAR.search(sequence.text(pos - 1) or '')
            or not COMMENTATOR_HAS_MUSTACHE.fullmatch(gap(enthusiasm))
            or not COMMENTATOR_CITES_MOMENTUM.match(enthusiasm.words())
            or not pace or pace.before.strip() or pace.after.strip()
            or not COMMENTATOR_ASSESSES_PACE.search(pace.words(0)) or not COMMENTATOR_HAS_NO_HAIR.fullmatch(gap(pace))
            or not COMMENTATOR_COMPARES_TIMES.search(pace.words())
            or not boss or not COMMENTATOR_CALLS_THE_BOSS.search(boss.words())
            or not time or not COMMENTATOR_ANNOUNCES_DURATION.search(time.words(0)) or not summary):
        return
    mustached = COMMENTATOR_IS_NAMED.fullmatch(gap(boss))
    bald = COMMENTATOR_ROARS.match(gap(time))
    mustache_speaker = person(sequence, scene, mustached)
    bald_speaker = person(sequence, scene, bald)
    if (not mustache_speaker or not bald_speaker or mustache_speaker == bald_speaker
            or normalize_name(mustached['name']) not in ('mustache', 'moustache')
            or normalize_name(bald['name']) != 'baldy'
            or mustache_speaker != person(sequence, scene, COMMENTATOR_IS_NAMED.fullmatch(summary.after))
            or any(sequence.scenes.get(block.id) != scene for block in sequence.blocks[pos - 1:pos + 12])):
        return
    blocks = [*sequence.blocks[pos - 1:pos + 1], *sequence.blocks[pos + 4:pos + 6],
              *sequence.blocks[pos + 10:pos + 12]]
    if proof := _uninterrupted_proof(blocks, sequence.manual, dialogue_parts=sequence.positions):
        yield [(enthusiasm.quotes[1], mustache_speaker), *assignments(bald_speaker, pace)], proof, ()


def witnessed_commentator_nicknames(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 2)) and COMMENTATOR_EXCLAIMS.fullmatch(row.words(0)):
            yield from recognizes_commentators_by_appearance(sequence, pos, scene, row)


FIELD_REPORTING_NAME = re.compile(
    rf'\b(?:[Ff]ield|[Ll]ocal) reporter (?P<given>{REPORT_NAME}) (?P<family>[A-Z][\w’\x27-]+),'
    r'[ \t]+(?:who was covering|covering|reporting on)\b')
FIELD_REPORTING_PARTNER = re.compile(
    rf'(?:Field|Local) Reporter (?P<family>[A-Z][\w’\x27-]+) was (?:out |already )?there with '
    rf'(?P<possessive>his|her) (?:camera operator|cameraman|camerawoman) (?P<name>{REPORT_NAME}),')
FIELD_REPORTER_QUERIES = re.compile(
    r'[ \t]*(?:muttered|asked|said) reporter (?P<family>[A-Z][\w’\x27-]+)\.')
FIELD_REPORTER_GASPS = re.compile(
    r'(?P<actor>He|She) crossed (?:his|her) arms(?:, frowning)?\.[ \t]+'
    r'Then (?P=actor) gasped[—–:][ \t]*', re.I)
FIELD_REPORTER_EXCHANGES_GLANCE = re.compile(
    rf'(?P<actor>He|She) and (?P<name>{REPORT_NAME}) exchanged a glance\.[ \t]+'
    r'(?:He|She) turned to the camera(?:, [^.!?—–:]{4,65})?[—–:][ \t]*')
FIELD_REPORTER_TEASES = re.compile(r'stay tuned, (?:folks|everyone)[!.]', re.I)
FIELD_REPORTER_CALLS_SIGHTING = re.compile(rf'[ \t]*(?:cried|called) (?P<name>{REPORT_NAME})\.[ \t]*')


def returns_to_credited_field_reporter(sequence, pos, scene, question, report):
    partner = FIELD_REPORTING_PARTNER.match(sequence.text(pos - 3) or '')
    full_credit = FIELD_REPORTING_NAME.search(sequence.text(pos - 7) or '')
    look, camera, sighting = (sequence.row(pos + step, scene, 1) for step in (1, 5, 7))
    if (not partner or not full_credit or partner['family'] != full_credit['family']
            or report['family'] != full_credit['family'] or not look or not camera or not sighting
            or not LOOKS_AT_THE_SCENE.fullmatch(look.words()) or look.after.strip()
            or not (gasp := FIELD_REPORTER_GASPS.fullmatch(look.before))
            or not FIELD_REPORTER_TEASES.match(camera.words()) or camera.after.strip()
            or not (to_camera := FIELD_REPORTER_EXCHANGES_GLANCE.fullmatch(camera.before))
            or to_camera['name'] != partner['name']
            or not (reprise := FIELD_REPORTER_CALLS_SIGHTING.fullmatch(sighting.after))
            or reprise['name'] not in (full_credit['given'], f"{full_credit['given']} {full_credit['family']}")):
        return
    reporter = person(sequence, scene, reprise)
    camera_operator = person(sequence, scene, partner)
    actor_pronoun = {'his': 'he', 'her': 'she'}[partner['possessive']]
    actors = {reporter, camera_operator} - {None}
    if (reporter and reporter != camera_operator
            and gasp['actor'].casefold() == to_camera['actor'].casefold() == actor_pronoun
            and compatible(sequence.roles[reporter], actor_pronoun)
            and (proof := sequence.proof(pos - 7, pos + 7, scene, actors, narrated_transitions=True))):
        yield assignments(reporter, question, look, camera), proof, ()


def witnessed_named_field_reports(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if (row := sequence.row(pos, scene, 1)) and not row.before.strip():
            if report := FIELD_REPORTER_QUERIES.match(row.after):
                yield from returns_to_credited_field_reporter(sequence, pos, scene, row, report)



STUDIO_INTRODUCES_GUEST = re.compile(
    rf'[—–](?P<full>{REPORT_NAME})![ \t]+Let[’\x27]s kick it off with you, (?P<name>{PERSON_TOKEN})[.!?]')
STUDIO_GREETS_HOST = re.compile(rf"Thanks, (?P<name>{REPORT_NAME})[—–][ \t]*I[’\x27]m (?:delighted|glad|happy) to be here\.", re.I)
STUDIO_GUEST_TO_CAMERA = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) smiled, turned to look (?:directly|straight) into the camera\.[ \t]*')
STUDIO_GUEST_NODS = re.compile(rf'(?P<name>{REPORT_NAME}) nodded\.[ \t]*')
STUDIO_GUEST_SHAKES_HEAD = re.compile(rf'(?P<name>{REPORT_NAME}) shook (?:his|her) head\.[ \t]*')
STUDIO_HOST_REACTS = re.compile(rf'(?P<name>{REPORT_NAME}) whistled\.[ \t]*')
STUDIO_ADDRESSES_GUEST = re.compile(
    rf'(?i:the way you[’\x27]re putting it sounds like)\b[^.!?]{{4,120}}, (?P<name>{REPORT_NAME})[.!?]$')
STUDIO_GUEST_ANSWERS = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})(?:,[ \t]+chuckling)?\.[ \t]*')


def witnessed_studio_guest_dialogue(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        if not (greeting := sequence.row(pos, scene, 2)) or greeting.before.strip():
            continue
        host_address = STUDIO_GREETS_HOST.fullmatch(greeting.words(0))
        if not host_address or not (turn := STUDIO_GUEST_TO_CAMERA.fullmatch(gap(greeting))):
            continue
        opening, introduction, next_turn, aside, elaboration, inquiry, answer = (
            sequence.row(pos+offset, scene, count)
            for offset, count in ((-3, 1), (-1, 1), (1, 1), (3, 2), (4, 1), (5, 1), (6, 2)))
        if not (opening and bare(introduction) and next_turn and aside and elaboration and inquiry and answer
                and 'recording crystal' in opening.after and not inquiry.after.strip()):
            continue
        host = person(sequence, scene, host_address)
        guest = person(sequence, scene, turn)
        credit = STUDIO_INTRODUCES_GUEST.search(introduction.words())
        if not (host and guest and host != guest
                and opening.quotes[0].get('basis') == 'explicit_reporting_clause'
                and sequence.speaker(opening.quotes[0]) == host
                and host == person(sequence, scene, STUDIO_HOST_REACTS.fullmatch(inquiry.before))
                and credit and normalize_name(credit['full'].split()[0]) == normalize_name(credit['name'])
                and guest == person(sequence, scene, credit)
                and guest == person(sequence, scene, STUDIO_ADDRESSES_GUEST.fullmatch(inquiry.words()))
                and guest == person(sequence, scene, STUDIO_GUEST_NODS.fullmatch(next_turn.before))
                and guest == person(sequence, scene, STUDIO_GUEST_ANSWERS.fullmatch(gap(aside)))
                and guest == person(sequence, scene, STUDIO_GUEST_SHAKES_HEAD.fullmatch(elaboration.before))
                and guest == person(sequence, scene, STUDIO_GUEST_ANSWERS.fullmatch(gap(answer)))):
            continue
        analyst = sequence.row(pos + 2, scene, 2)
        if not analyst or analyst.quotes[0].get('basis') != 'explicit_reporting_clause':
            continue
        participants = {host, guest, sequence.speaker(analyst.quotes[0])}
        opening_proof = _paragraph_proof((opening,))
        if proof := sequence.proof(pos - 1, pos + 6, scene, participants, narrated_transitions=True):
            yield [(greeting.quotes[0], guest), *assignments(host, inquiry)], opening_proof + proof, ()



ANCHORMAN_LEAD = re.compile(r'breaking news[!.]', re.I)
ANCHORMAN_IDENTIFIER = r'(?:(?:serious|stern)-looking )?gr[ae]y-haired (?:anchorman|presenter)'
ANCHORMAN_CREDIT = re.compile(rf'[ \t]*said (?:a|the) {ANCHORMAN_IDENTIFIER}\.')
ANCHORMAN_FIRST_REPORT = re.compile(r'an evacuation order has been issued\b[^.!?]+!', re.I)
ANCHORMAN_ACKNOWLEDGMENT = re.compile(rf'that[’\x27]s right, (?P<name>{PERSON_TOKEN}),', re.I)
ANCHORMAN_CONTINUES_ALERT = re.compile(r'\b(?:Faction Head|regional authorities|authorities)\b[^.!?]+\bas we speak\b')
ANCHORMAN_INDICATES = re.compile(r'see that\?', re.I)
ANCHORMAN_IMMEDIATE_GESTURE = re.compile(r'[ \t]+(?:He|She) gestured (?:toward|at)\b')
ANCHORMAN_IDENTIFIES_THREAT = re.compile(
    r'those are\b[^.!?]+[—–]all in the (?:Level|rank) \d+s[.!]', re.I)
ANCHORMAN_DIRECTS_ATTENTION = re.compile(r'look there[—–,.!]\s*one of them\b', re.I)


def witnessed_anchorman_updates(sequence):
    for pos, fragments in sequence.turns.items():
        scene=fragments[0]['scene']
        update = sequence.row(pos, scene, 1)
        if bare(update) and ANCHORMAN_FIRST_REPORT.fullmatch(update.words()):
            opening, cohost, followup = (sequence.row(pos+offset,scene,count)
                                        for offset,count in ((-1,1),(1,2),(2,2)))
            if not (opening and cohost and followup and ANCHORMAN_LEAD.fullmatch(opening.words())
                    and ANCHORMAN_CREDIT.match(opening.after)
                    and ANCHORMAN_ACKNOWLEDGMENT.fullmatch(cohost.words(0))
                    and ANCHORMAN_CREDIT.fullmatch(gap(followup).strip())
                    and ANCHORMAN_CONTINUES_ALERT.search(followup.words(0))
                    and all(row.quotes[0].get('basis')=='explicit_reporting_clause'
                            for row in (opening,cohost,followup))):
                continue
            speaker, analyst, later_anchor = (sequence.speaker(row.quotes[0]) for row in (opening,cohost,followup))
            if speaker and analyst and later_anchor and analyst not in {speaker,later_anchor}:
                if proof := sequence.proof(pos-1,pos+2,scene,{speaker,analyst,later_anchor},narrated_transitions=True):
                    yield assignments(speaker, update), proof, ()
        elif (pair := sequence.row(pos,scene,2)) and ANCHORMAN_IDENTIFIES_THREAT.fullmatch(pair.words(0)):
            lead = sequence.row(pos-1,scene,1)
            if not (lead and not pair.before.strip() and not pair.after.strip()
                    and ANCHORMAN_INDICATES.fullmatch(lead.words())
                    and (credit := ANCHORMAN_CREDIT.match(lead.after))
                    and ANCHORMAN_IMMEDIATE_GESTURE.match(lead.after,credit.end())
                    and ANCHORMAN_DIRECTS_ATTENTION.match(pair.words())
                    and lead.quotes[0].get('basis')=='explicit_reporting_clause'
                    and (report := REPORT.fullmatch(gap(pair)))):
                continue
            speaker = sequence.speaker(lead.quotes[0])
            if speaker and compatible(sequence.roles[speaker],report['actor'].casefold()):
                if proof := sequence.proof(pos-1,pos,scene,{speaker},narrated_transitions=True):
                    yield assignments(speaker, pair), proof, ()


RANKED_LAYER_PROGRESS = re.compile(
    r'(?P<title>The [A-Z][\w-]+(?: [A-Z][\w-]+){0,3}) has (?P<action>cleared|entered) the '
    r'(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d+(?:st|nd|rd|th)) layer!', re.I)
TECHNICIAN_ANNOUNCES = re.compile(r'[ \t]*(?P<label>The technician) announced\.[ \t]*', re.I)
ARRAY_OPERATOR_CALL = re.compile(r'[ \t]*The operator called (?:out|over)[—–][ \t]*', re.I)
ARRAY_AND_PROJECTOR = re.compile(r'\b(?:the )?array\b[^“”"\r\n]{0,90}\bprojector\b|'
                                 r'\bprojector\b[^“”"\r\n]{0,90}\barray\b', re.I)
ARRAY_CLEARED = re.compile(r'[A-Z][\w-]+(?: [A-Z][\w-]+){0,4} Array has been cleared!', re.I)
RUNNER_EMERGES = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:staggered|walked|stepped) out\b')
READS_SCOREBOARD = re.compile(r'(?:Then )?(?:[A-Z][\w-]+|he|she) looked to the scoreboard\.')
RECORDS_SCORE = re.compile(rf'(?P<name>{REPORT_NAME}),[ \t]+[\d,]+ kills\.', re.I)


def prior_technician_announcement(sequence, pos, scene, row):
    from .dialogue_lessons import explicit_owner

    report = TECHNICIAN_ANNOUNCES.fullmatch(row.after)
    progress = RANKED_LAYER_PROGRESS.fullmatch(row.words())
    technician = explicit_owner(row) if report and progress else None
    if not technician or progress['action'].casefold() != 'cleared':
        return None
    if sequence.roles[technician]['label'].casefold() != report['label'].casefold():
        return None
    live_feed = sequence.text(pos + 2) or ''
    if (not ARRAY_AND_PROJECTOR.search(live_feed)
            or sequence.scenes.get(sequence.blocks[pos + 2].id) != scene):
        return None
    proof = _uninterrupted_proof((row.block, sequence.blocks[pos + 2]), sequence.manual,
                                 dialogue_parts=sequence.positions)
    if proof:
        return technician, progress['title'].casefold(), proof


def array_result_announcement(sequence, pos, scene, row):
    report = ANNOUNCER_AT_ARRAY.fullmatch(row.before)
    outcome = REPORT_TIME.fullmatch(row.words())
    if not report or not outcome or report['actor'].casefold() != 'the technician':
        return None
    clearance = sequence.text(pos - 4) or ''
    arrival = RUNNER_EMERGES.match(sequence.text(pos - 1) or '')
    record = RECORDS_SCORE.fullmatch(sequence.text(pos + 3) or '')
    if (not ARRAY_CLEARED.fullmatch(clearance) or not arrival or not record
            or not READS_SCOREBOARD.fullmatch(sequence.text(pos + 1) or '')):
        return None
    if len({normalize_name(m['name']) for m in (outcome, arrival, record)}) != 1:
        return None
    for offset in (-1, 1, 3):
        if sequence.scenes.get(sequence.blocks[pos + offset].id) != scene:
            return None
    return _uninterrupted_proof(
        (sequence.blocks[pos - 4], sequence.blocks[pos - 1], row.block,
         sequence.blocks[pos + 1], sequence.blocks[pos + 3]), sequence.manual,
        dialogue_parts=sequence.positions)


def witnessed_array_announcements(sequence):
    """Keep the Array's stage and result announcements with its established technician."""
    anchors = {}
    active_titles = set()
    for pos in sorted(sequence.turns):
        group = sequence.turns[pos]
        scene = group[0]['scene']
        row = sequence.row(pos, scene, 1)
        if not row:
            continue
        if anchor := prior_technician_announcement(sequence, pos, scene, row):
            role, title, proof = anchor
            anchors[role] = proof
            active_titles.add(title)
            continue
        if len(anchors) != 1 or row.after.strip():
            continue
        technician, = anchors
        replacement = set()
        if ARRAY_OPERATOR_CALL.fullmatch(row.before):
            progress = RANKED_LAYER_PROGRESS.fullmatch(row.words())
            target = sequence.text(pos + 2) or ''
            if (not progress or progress['action'].casefold() != 'entered'
                    or progress['title'].casefold() not in active_titles or not ARRAY_AND_PROJECTOR.search(target)
                    or sequence.scenes.get(sequence.blocks[pos + 2].id) != scene):
                continue
            proof = _uninterrupted_proof((row.block, sequence.blocks[pos + 2]), sequence.manual,
                                         dialogue_parts=sequence.positions)
        else:
            proof = array_result_announcement(sequence, pos, scene, row)
            fragment, = group
            local = sequence.roles.get(fragment['speaker'], {})
            if (local.get('scope_scene') == scene and local.get('label', '').casefold() == 'the technician'
                    and fragment['speaker'] != technician):
                replacement.add(fragment['id'])
        if proof:
            yield assignments(technician, row), [*anchors[technician], *proof], replacement


REPORTERS_RESUME = re.compile(r'The reporters were at it again\.[ \t]*')
CREDITED_SIGNOFF = re.compile(
    rf'\bThis is (?P<name>{REPORT_NAME}) for (?:[A-Z][\w’-]*[ \t]+){{1,5}}[A-Z][\w’-]*, stay tuned[.!]$')
GUEST_INTRODUCTION = re.compile(r'We have a special guest today[,.!]', re.I)
COHOST_PRESENTS_GUEST = re.compile(r'[ \t]*said (?:the (?:male|female|other) reporter|(?:his|her) cohost)\.[ \t]*')
INTERVIEWER_ASKS_HOW_THEY_MET = re.compile(
    r'Tell us (?:a little )?about how (?:the two of )?you met[.!]', re.I)
GUEST_ACCEPTS_QUESTION = re.compile(r'Okay[.!]', re.I)
GUEST_BEGINS_ANSWER = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) started going on and on\.[ \t]*')
NAMED_GUEST_CONCLUDES = re.compile(rf'[ \t]*concluded (?P<name>{REPORT_NAME})(?:,[^.!?]+)?\.[ \t]*')
ADDRESSES_COHOST = re.compile(rf', (?P<name>{PERSON_TOKEN})[!,.]')
ACKNOWLEDGES_CAUTION = re.compile(
    rf'(?i:Certainly\.[ \t]+But they (?:sure )?are getting close), (?P<name>{PERSON_TOKEN})[!.]')
RETURNS_TO_REPORTER = re.compile(
    r'(?:Sure enough,[ \t]+)?(?P<label>the reporter) said (?:moments? later|a moment later)[—–:][ \t]*')
REPORTER_NOTICES_STRENGTH = re.compile(r'Look at that [a-z-]+ strength[.!]', re.I)
REPORTER_FOLLOWS_UP = re.compile(r'[ \t]*(?:cried|called|said) (?P<label>the reporter)\.[ \t]*')
BROADCAST_TEASE = re.compile(r'\bstay tuned, (?:folks|everyone)\b', re.I)


def reporter_signs_off_before_guest(sequence, position, scene, row):
    credit = CREDITED_SIGNOFF.search(row.words())
    if not credit or not REPORTERS_RESUME.fullmatch(row.before):
        return
    introduction = sequence.row(position + 1, scene, 2)
    cohost = explicit_owner(introduction)
    if (not cohost or not GUEST_INTRODUCTION.fullmatch(introduction.words(0))
            or not COHOST_PRESENTS_GUEST.fullmatch(gap(introduction))):
        return
    names = sequence.names(scene)
    owners = addressed_owners(credit['name'], names)
    if not owners:
        first = normalize_name(credit['name']).split()[0]
        owners = {owner for label, owner in names.items() if normalize_name(label).split()[:1] == [first]}
    if len(owners) == 1 and cohost not in owners:
        if proof := sequence.proof(position, position + 1, scene, {*owners, cohost}):
            yield assignments(next(iter(owners)), row), proof, ()


def guest_responds_then_concludes(sequence, position, scene, row):
    if row.before.strip() or not GUEST_ACCEPTS_QUESTION.fullmatch(row.words()):
        return
    prompt = sequence.row(position - 1, scene, 1)
    conclusion = sequence.row(position + 1, scene, 2)
    if not bare(prompt) or not INTERVIEWER_ASKS_HOW_THEY_MET.fullmatch(prompt.words()):
        return
    guest = explicit_owner(conclusion)
    if (guest and guest == person(sequence, scene, GUEST_BEGINS_ANSWER.match(row.after))
            and guest == person(sequence, scene, NAMED_GUEST_CONCLUDES.fullmatch(gap(conclusion)))):
        if proof := _uninterrupted_proof(sequence.blocks[position - 1:position + 2], sequence.manual,
                                         dialogue_parts=sequence.positions):
            yield assignments(guest, row), proof, ()


def cohosts_exchange_caution_and_reassurance(sequence, position, scene, row):
    if not bare(row) or not (response := ACKNOWLEDGES_CAUTION.match(row.words())):
        return
    caller = sequence.row(position - 2, scene, 2)
    caution = sequence.row(position - 1, scene, 2)
    reporter, cohost = explicit_owner(caller), explicit_owner(caution)
    if (not reporter or not cohost or reporter == cohost
            or not EXPEDITION_PROGRESS.fullmatch(caller.words(0))
            or not (credit := EXPEDITION_REPORT.fullmatch(gap(caller)))
            or normalize_name(sequence.roles[reporter]['label']) != normalize_name(credit['label'])
            or not EXPEDITION_COLLEAGUE.match(gap(caution))
            or not EXPEDITION_STILL_LEADING.search(row.words())):
        return
    reverse = ADDRESSES_COHOST.search(caution.words(0))
    if (reverse and response['name'] != reverse['name']
            and (proof := sequence.proof(position - 2, position, scene, {reporter, cohost}))):
        yield assignments(reporter, row), proof, ()


def reporter_picks_up_unfolding_fight(sequence, position, scene, row):
    setup = RETURNS_TO_REPORTER.fullmatch(row.before)
    if not setup or row.after.strip() or not REPORTER_NOTICES_STRENGTH.match(row.words()):
        return
    followup = sequence.row(position + 3, scene, 2)
    reporter = explicit_owner(followup)
    if (reporter and (credit := REPORTER_FOLLOWS_UP.fullmatch(gap(followup)))
            and normalize_name(credit['label']) == normalize_name(setup['label'])
            and normalize_name(sequence.roles[reporter]['label']) == normalize_name(setup['label'])
            and BROADCAST_TEASE.search(followup.words())):
        if proof := _uninterrupted_proof(sequence.blocks[position:position + 4], sequence.manual,
                                         dialogue_parts=sequence.positions):
            yield assignments(reporter, row), proof, ()


def witnessed_broadcast_remarks(sequence):
    for position, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(position, scene, 1):
            yield from reporter_signs_off_before_guest(sequence, position, scene, row)
            yield from guest_responds_then_concludes(sequence, position, scene, row)
            yield from cohosts_exchange_caution_and_reassurance(sequence, position, scene, row)
            yield from reporter_picks_up_unfolding_fight(sequence, position, scene, row)
