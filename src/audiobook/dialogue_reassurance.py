"""Attribute reciprocal reassurance once both speakers address one another."""

import re

from .cast_conversation import _tag
from .cast_sequence import (
    BUYS_TIME, HESITATION, NEGATIVE_OUTLOOK, REASSURANCE, REFINES, REPORT,
    TIME_LIMIT, TRUST_REPLY, TRUST_REQUEST, assignments, bare, tagged,
)
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners, compatible
from .dialogue_identity import SELF_NAME
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


NAMED_WORRY = re.compile(
    rf'(?P<name>{REPORT_NAME}) spent (?:most of )?(?:the|her|his) (?:day|morning|evening|afternoon) '
    r'(?:stressing|worrying|fretting) over it\.')
WORRIED_ACTION = re.compile(r'(?P<actor>He|She) bit (?:his|her) lip\.[ \t]*',re.I)
WISH = re.compile(r'I wish (?:I|we) had\b',re.I)
ASSURES = re.compile(r'[ \t]*(?P<actor>he|she) assured (?P<listener>him|her)\.[ \t]*')
FINE = re.compile(r"(?:it|you)(?:[’\x27]ll| will) be (?:just )?(?:fine|all right|okay)[,.!]",re.I)
UNPREPARED = re.compile(r"\bI should(?:[’\x27]ve| have) (?:tested|practiced|trained|prepared)\b",re.I)
GOOD_START = re.compile(r'(?:this|that) (?:will|should) be a good (?:place|time|way) to start[.!]',re.I)
ADDRESSES_DURING_QUESTION = re.compile(rf'\?[ \t]+(?P<name>{REPORT_NAME}),[ \t]+I\b')
WHAT_IF = re.compile(r'what if\b',re.I)
READS_REACTION = re.compile(
    r'[ \t]*(?P<actor>he|she) said, (?:since|because) [^.!?"“”]{8,145}\.[ \t]+'
    r'(?P<listener>He|She) (?:blinked|looked) up at (?:him|her)\b[^.!?"“”]{5,95}\.[ \t]*')
STATES_ROLES = re.compile(r'(?:I will|I[’\x27]ll)\b',re.I)
PARTNER_ROLE = re.compile(r'you (?:will|can)\b',re.I)
DOES_NOT_WANT_TO_FAIL = re.compile(r"I (?:just )?don[’\x27]t want to let you down[.!]",re.I)
REPEATS_ADDRESS = re.compile(r'[ \t]*(?P<actor>he|she) said again\.[ \t]+',re.I)
HOLDS_GAZE = re.compile(r'[ \t]*(?P<actor>he|she) told (?:him|her), looking (?:him|her) straight in the eyes\.[ \t]*')
IS_THE_PLAN = re.compile(r'I am the (?:plan|strategy)[,.!]',re.I)
PLEDGES_SUPPORT = re.compile(r'\byou have me\b',re.I)
SETTLES = re.compile(r'(?P<listener>He|She) (?:just )?stared at (?:him|her) wide[ -]?eyed\.')
CONCLUDES = re.compile(r'[ \t]*(?P<actor>he|she) (?:concluded|finished)\.[ \t]*',re.I)


def witness_reassurance(sequence,pos,scene,reassurance):
    worry,answer,practice,begin = (sequence.row(pos-i,scene,n) for i,n in ((5,1),(4,1),(3,2),(2,1)))
    concern = sequence.row(pos-1,scene,1)
    refuses_to_fail,repeat,pledge,last = (sequence.row(pos+i,scene,n) for i,n in ((1,2),(2,1),(4,2),(7,2)))
    if (not worry or not answer or not practice or not bare(begin) or not bare(concern)
            or not refuses_to_fail or not repeat or not pledge or not last
            or not WISH.match(worry.words()) or not FINE.fullmatch(answer.words())
            or not UNPREPARED.match(practice.words(0)) or not GOOD_START.fullmatch(begin.words())
            or not WHAT_IF.match(concern.words()) or not concern.words().endswith(('—','–'))
            or not STATES_ROLES.match(reassurance.words(1)) or not PARTNER_ROLE.match(reassurance.words(2))
            or not DOES_NOT_WANT_TO_FAIL.fullmatch(refuses_to_fail.words(0)) or not WHAT_IF.search(refuses_to_fail.words())
            or not IS_THE_PLAN.fullmatch(pledge.words(0)) or not PLEDGES_SUPPORT.search(pledge.words())
            or not PLEDGES_SUPPORT.fullmatch(last.words(0).rstrip(',.!'))):
        return
    first,second,_ = reassurance.parts
    tag = READS_REACTION.fullmatch(reassurance.text,first['end'],second['start'])
    assures = ASSURES.fullmatch(answer.after)
    start_worry = WORRIED_ACTION.fullmatch(worry.before)
    resumes_worry = WORRIED_ACTION.fullmatch(gap(refuses_to_fail).strip())
    returns_to_name = REPEATS_ADDRESS.match(repeat.after)
    gaze = HOLDS_GAZE.fullmatch(gap(pledge))
    aftermath = SETTLES.fullmatch(sequence.text(pos+6) or '')
    closes = CONCLUDES.fullmatch(gap(last))
    practicing = _tag(practice)
    if not all((tag,assures,start_worry,resumes_worry,returns_to_name,gaze,aftermath,closes,practicing)):
        return
    actor,listener = tag['actor'],tag['listener'].casefold()
    if (actor==listener or assures['listener']!={'he':'him','she':'her'}[listener]
            or any(m['actor'].casefold()!=actor for m in (assures,returns_to_name,gaze,closes))
            or any(m['actor'].casefold()!=listener for m in (start_worry,resumes_worry,practicing))
            or aftermath['listener'].casefold()!=listener):
        return
    concerned = person(sequence,scene,NAMED_WORRY.match(sequence.text(pos-7) or ''))
    speaker = person(sequence,scene,ADDRESSES_DURING_QUESTION.search(concern.words()))
    address = reassurance.words(0).rstrip(',.!')
    if (not concerned or not speaker or speaker==concerned
            or addressed_owners(address,sequence.names(scene))!={concerned}
            or repeat.words().rstrip(',.!')!=address
            or not compatible(sequence.roles[speaker],actor) or not compatible(sequence.roles[concerned],listener)
            or not (proof:=sequence.proof(pos-7,pos+7,scene,{speaker,concerned}))):
        return
    yield [*assignments(concerned,worry,practice,concern,refuses_to_fail),
           *assignments(speaker,answer,begin,reassurance,repeat,pledge,last)],proof,()


def witnessed_reassurances(sequence):
    for pos,quotes in sequence.turns.items():
        if len(quotes)!=3:
            continue
        scene = quotes[0]['scene']
        row = sequence.row(pos,scene,3)
        if row and STATES_ROLES.match(row.words(1)) and PARTNER_ROLE.match(row.words(2)):
            yield from witness_reassurance(sequence,pos,scene,row)


OFFERS_SAFETY = re.compile(
    r"\byou(?:['’]re| are) safe(?: now| here| with me)?[.!]", re.I)
GENTLE_REPORT = re.compile(
    r'[ \t]*(?P<speaker>he|she) said, (?:crouching|kneeling|bending down)'
    r'(?:, speaking (?:gently|softly|as gently as (?:he|she) could))?\.[ \t]*')
DISTRESSED_LISTENER = re.compile(
    r'(?P<listener>He|She) (?:(?:looked like (?:he|she) was about to |began to )'
    r'cry(?: again)?|began to shake|was still shaking)\.[ \t]*')
REACTION = re.compile(
    r'(?P<listener>He|She) (?:wiped (?:at )?(?:his|her) (?:face|eyes)|sniffed|looked up)\.[ \t]*')
ECHO_REPORT = re.compile(
    r'[ \t]*(?P<speaker>he|she) assured (?P<listener>him|her)\.[ \t]*')
NAME_QUESTION = re.compile(r"(?:what(?:['’]s| is) your name|may I know your name)\?", re.I)
NAME_REPLY = re.compile(r'[ \t]*(?P<listener>he|she) (?:said|answered|replied)\.[ \t]*')


def reassurance_before_introductions(sequence, pos, scene, offer):
    """Ground a two-person reassurance in the introductions that follow it."""
    doubt, echo, question, answer = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((1, 1), (2, 2), (4, 1), (5, 1))
    )
    if (not (distress := DISTRESSED_LISTENER.fullmatch(offer.before))
            or offer.after.strip() or not doubt or doubt.after.strip()
            or not (reaction := REACTION.fullmatch(doubt.before))
            or not echo or echo.before.strip() or echo.after.strip()
            or not bare(question) or not NAME_QUESTION.fullmatch(question.words())
            or not answer or answer.before.strip()
            or not (answer_report := NAME_REPLY.fullmatch(answer.after))):
        return
    repeated = doubt.words().removesuffix('?').casefold()
    if repeated not in {'really', 'truly'} or doubt.words()[-1:] != '?':
        return
    tag = GENTLE_REPORT.fullmatch(gap(offer))
    confirms = ECHO_REPORT.fullmatch(gap(echo))
    introduction = SELF_NAME.match(echo.words())
    listener_pronoun = answer_report['listener']
    if (not tag or not confirms or not introduction
            or echo.words(0).rstrip(',.!').casefold() != repeated
            or tag['speaker'] != confirms['speaker'] or tag['speaker'] == listener_pronoun
            or confirms['listener'] != {'he': 'him', 'she': 'her'}[listener_pronoun]
            or any(beat['listener'].casefold() != listener_pronoun for beat in (distress, reaction))
            or sequence.turns.get(pos + 3)):
        return
    protector = person(sequence, scene, introduction)
    listener = person(sequence, scene, {'name': answer.words().rstrip(',.!')})
    if (not protector or not listener or protector == listener
            or not compatible(sequence.roles[protector], tag['speaker'])
            or not compatible(sequence.roles[listener], listener_pronoun)):
        return
    if proof := sequence.proof(pos, pos + 5, scene, {protector, listener}):
        yield [*assignments(protector, offer), *assignments(listener, doubt)], proof, ()


def witnessed_reassurance_introductions(sequence):
    for pos, group in sequence.turns.items():
        if len(group) != 2:
            continue
        scene = group[0]['scene']
        row = sequence.row(pos, scene, 2)
        if row and OFFERS_SAFETY.search(row.words()):
            yield from reassurance_before_introductions(sequence, pos, scene, row)


BARGAINING = re.compile(r"and you[’\x27]re (?:fighting|bargaining|haggling) this hard over\b", re.I)
DAILY_INCOME = re.compile(r"you must (?:make|earn)\b[^.!?]{4,110}\ba day[,.!]", re.I)
CORRECTS_INCOME = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) corrected\.[ \t]*')
DENIES_MOTIVE = re.compile(rf'^[“"]It[’\x27]s not about the money,[”"][ \t]+said (?P<name>{REPORT_NAME})(?=[,.])')
LOOKS_FOR_ABSENT_PERSON = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:suddenly )?froze,[ \t]+paled,[ \t]+looked over (?:his|her) shoulder\.[ \t]*')
ASKS_IF_PRESENT = re.compile(r"(?:…|\.{3})?[ \t]*(?:she|he)[’\x27]s not here, is (?:she|he)\?", re.I)
BREATHES_WITH_RELIEF = re.compile(rf'(?P<name>{REPORT_NAME}) let out a relieved breath\.')
NOTICES_RELIEF = re.compile(
    rf'It was (?:kind of |rather )?funny to (?P<name>{REPORT_NAME}) how (?:he|she) treated '
    rf'(?P<subject>{REPORT_NAME}) like\b')
REQUESTS_IMPACT = re.compile(r'let it hit me[,.!]', re.I)
REQUESTS_HEALING = re.compile(r"\bI (?:want|need) to see your healing[.!]", re.I)
SHIELD_ABSORBS = re.compile(rf"(?P<name>{REPORT_NAME})[’\x27]s shield (?:could barely hold|was barely holding) it off\.")
LOWERS_SHIELD = re.compile(r'(?:He|She) hesitated but nodded\.[ \t]+The shield (?:fell|dropped|went down)[.—–]')
TAKES_IMPACT = re.compile(r'(?:He|She) took it point[- ]blank\b')
HEALER_USES_SKILL = re.compile(rf"\bIt was (?P<name>{REPORT_NAME})[’\x27]s (?:Signature )?Skill\b")
EXPERIMENT_ENDS = re.compile(r'(?:That was that|The) experiment (?:was )?over\.')
LATER_NAMED_PATIENT = re.compile(rf'(?P<name>{REPORT_NAME}) had (?:seen|noticed)\b')
LEAVE_TOGETHER = re.compile(rf'(?:He|She) and (?P<name>{REPORT_NAME}) went on\b')
FEELS_WELL = re.compile(r'I feel (?:good|fine|all right|okay)[,.!]', re.I)
REVISES_HEALTH = re.compile(r'(?:great|fine), actually[.!]', re.I)
FINISHES_OPPONENT = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:raised|lifted) (?:his|her) [a-z -]{{3,35}}\.[ \t]+'
    r'And (?:laid waste to it|finished it off)\b')
RUSHES_TO_HEAL = re.compile(
    rf'(?:By the time )?(?P<name>{REPORT_NAME}) (?:rushed|hurried) over to heal (?:him|her)\b')
CHECKS_WOUNDS = re.compile(r'(?:He|She) checked over (?:his|her) body\b')


def questions_the_bargain(sequence, pos, scene, comment):
    introduction, correction = sequence.row(pos - 2, scene, 1), sequence.row(pos - 1, scene, 2)
    buyer = explicit_owner(introduction)
    broker = person(sequence, scene, CORRECTS_INCOME.fullmatch(gap(correction))) if correction else None
    if (buyer and broker and buyer != broker and bare(comment) and DAILY_INCOME.match(introduction.words())
            and person(sequence, scene, DENIES_MOTIVE.match(sequence.text(pos + 1) or '')) == broker
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {buyer, broker}, narrated_transitions=True))):
        yield assignments(buyer, comment), proof, ()


def reassures_about_presence(sequence, pos, scene, answer):
    earlier, question = sequence.row(pos - 2, scene, 1), sequence.row(pos - 1, scene, 1)
    listener = explicit_owner(earlier)
    asks = person(sequence, scene, LOOKS_FOR_ABSENT_PERSON.fullmatch(question.before)) if question else None
    aftermath = sequence.text(pos + 1) or ''
    reaction = NOTICES_RELIEF.search(aftermath)
    if (listener and asks and asks != listener and reaction and bare(answer)
            and ASKS_IF_PRESENT.fullmatch(question.words())
            and asks == person(sequence, scene, BREATHES_WITH_RELIEF.match(aftermath))
            and listener == person(sequence, scene, reaction)):
        mentioned = person(sequence, scene, {'name': reaction['subject']})
        if proof := sequence.proof(pos - 2, pos + 1, scene, {listener, asks, mentioned} - {None},
                                   narrated_transitions=True):
            yield assignments(listener, answer), proof, ()


def requests_a_healing_demonstration(sequence, pos, scene, request):
    healer = person(sequence, scene, SHIELD_ABSORBS.match(sequence.text(pos - 2) or ''))
    patient = person(sequence, scene, LATER_NAMED_PATIENT.match(sequence.text(pos + 12) or ''))
    report = _tag(request)
    if (healer and patient and healer != patient and report
            and compatible(sequence.roles[patient], report['actor'].casefold())
            and not request.before.strip() and not request.after.strip() and REQUESTS_HEALING.search(request.words())
            and LOWERS_SHIELD.match(sequence.text(pos + 1) or '') and TAKES_IMPACT.match(sequence.text(pos + 2) or '')
            and person(sequence, scene, HEALER_USES_SKILL.search(sequence.text(pos + 3) or '')) == healer
            and EXPERIMENT_ENDS.match(sequence.text(pos + 8) or '')
            and person(sequence, scene, LEAVE_TOGETHER.match(sequence.text(pos + 13) or '')) == healer
            and (proof := sequence.proof(pos - 2, pos + 13, scene, {healer, patient}, narrated_transitions=True))):
        yield assignments(patient, request), proof, ()


def reports_feeling_well(sequence, pos, scene, reply):
    patient = person(sequence, scene, FINISHES_OPPONENT.match(sequence.text(pos - 4) or ''))
    healer = person(sequence, scene, RUSHES_TO_HEAL.match(sequence.text(pos - 1) or ''))
    assurance = ASSURES.fullmatch(gap(reply))
    if (patient and healer and patient != healer and assurance
            and compatible(sequence.roles[patient], assurance['actor'])
            and compatible(sequence.roles[healer], {'him': 'he', 'her': 'she'}[assurance['listener']])
            and not reply.before.strip() and not reply.after.strip() and REVISES_HEALTH.fullmatch(reply.words())
            and CHECKS_WOUNDS.match(sequence.text(pos + 1) or '')
            and (proof := sequence.proof(pos - 4, pos + 1, scene, {patient, healer}, narrated_transitions=True))):
        yield assignments(patient, reply), proof, ()


def witnessed_contract_and_healing_replies(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 2 and (row := sequence.row(pos, scene, 2)):
            if REQUESTS_IMPACT.fullmatch(row.words(0)):
                yield from requests_a_healing_demonstration(sequence, pos, scene, row)
            elif FEELS_WELL.fullmatch(row.words(0)):
                yield from reports_feeling_well(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 1):
            if BARGAINING.match(row.words()):
                yield from questions_the_bargain(sequence, pos, scene, row)
            elif row.words().casefold() == 'no.':
                yield from reassures_about_presence(sequence, pos, scene, row)


DEFENDER_IN_SHOCK = re.compile(
    r'\b(?P<label>The (?:Archer|Swordsman|Spearman|Knight|Guard)) stared (?:in (?:dumb )?shock|in disbelief)\.$')
CORNERED_DEFENDER = re.compile(
    rf'(?P<actor>He|She) ran screaming\.[ \t]+(?:He|She) ran up against the edge of [^.!?]{{4,95}}\.[ \t]+'
    rf'All (?P<name>{REPORT_NAME}) felt from (?:him|her) was naked horror\.[ \t]+'
    r'(?:He|She) could see it stark on (?:his|her) face\.[ \t]*')
CALLS_FOR_AID = re.compile(r'Help me!', re.I)
PLEADS_FOR_AID = re.compile(r'Please!', re.I)
CRIES_WHILE_PLEADING = re.compile(r'[ \t]+(?P<actor>He|She) (?:sobbed|cried)\.[ \t]*')
ANSWERS_CALL_FOR_AID = re.compile(r"Hold on![ \t]+I[’\x27]m coming!", re.I)
HELD_BACK = re.compile(
    rf'\bb(?:ut|efore) (?P<name>{REPORT_NAME}) (?:held|pulled|dragged) (?:him|her) back\b', re.I)
FIGHTS_RESTRAINT = re.compile(r'Let me go!', re.I)
DEFENDER_BEGINNING_TO_CHOKE = re.compile(
    r'(?P<label>The (?:Archer|Swordsman|Spearman|Knight|Guard)) choked\.')
DOUBTS_DURING_REASSURANCE = re.compile(r'But[—–]but what if[—–]', re.I)
DOUBTS_AGAIN = re.compile(r'But[—–]', re.I)
NO_OBJECTION = re.compile(r'No\.', re.I)
PROMISES_VICTORY = re.compile(r'No buts\.[ \t]+We are going to win\.[ \t]+I promise\.', re.I)
CALMS_BY_EXAMPLE = re.compile(
    rf"(?P<name>{REPORT_NAME}) didn[’\x27]t (?:even )?have [a-z ]{{3,25}} like (?P<other>{REPORT_NAME})\. "
    rf"Weirdly though, something about (?P=other)[’\x27]s calmness seemed to be infecting (?:him|her) too\.")
NODS_NAMED = re.compile(rf'(?P<name>{REPORT_NAME}) swallowed and nodded\.[ \t]*')
ACCEPTS_REASSURANCE = re.compile(r'Okay[.!]', re.I)
ASKS_TO_REPEAT = re.compile(r'Say it[.!]', re.I)
SAYS_IS_SURE = re.compile(r'Of course\.[ \t]+I am sure of it,', re.I)


def defender_calls_for_aid(sequence, pos, scene, row):
    defender = DEFENDER_IN_SHOCK.search(sequence.text(pos - 1) or '')
    cornered = CORNERED_DEFENDER.fullmatch(row.before)
    sob = CRIES_WHILE_PLEADING.fullmatch(gap(row))
    if (not defender or not cornered or not sob or sob['actor'] != cornered['actor']
            or row.after.strip() or not CALLS_FOR_AID.fullmatch(row.words(0))
            or not PLEADS_FOR_AID.fullmatch(row.words(1))):
        return
    ending = DEFENDER_BEGINNING_TO_CHOKE.match(sequence.text(pos + 3) or '')
    if not ending or ending['label'] != defender['label']:
        return
    rescue, protest = (sequence.row(pos + offset, scene, 1) for offset in (1, 2))
    rescuer = explicit_owner(rescue)
    observer = person(sequence, scene, cornered)
    if (not rescuer or not observer or rescuer == observer or not protest
            or not ANSWERS_CALL_FOR_AID.fullmatch(rescue.words())
            or not FIGHTS_RESTRAINT.fullmatch(protest.words())
            or person(sequence, scene, HELD_BACK.search(rescue.after)) != observer):
        return
    candidates = {role for role, data in sequence.roles.items()
                  if data['label'].casefold() == defender['label'].casefold()
                  and data.get('scope_scene') == scene}
    if len(candidates) != 1:
        return
    speaker, = candidates
    if (speaker not in (rescuer, observer)
            and (proof := sequence.proof(pos - 1, pos + 3, scene, {speaker, rescuer, observer},
                                        narrated_transitions=True))):
        yield assignments(speaker, row), proof, set()


def doubts_before_repeating_the_plan(sequence, pos, scene, first):
    if not bare(first) or not DOUBTS_DURING_REASSURANCE.fullmatch(first.words()):
        return
    steadies, dismissal, doubt, promise, accepts, repeat = (
        sequence.row(pos + offset, scene, 1) for offset in (-2, 1, 2, 3, 4, 5)
    )
    if (not steadies or not bare(dismissal) or not bare(doubt) or not bare(promise)
            or not accepts or not bare(repeat) or not SAYS_IS_SURE.fullmatch(steadies.words())
            or not NO_OBJECTION.fullmatch(dismissal.words()) or not DOUBTS_AGAIN.fullmatch(doubt.words())
            or not PROMISES_VICTORY.fullmatch(promise.words()) or not ACCEPTS_REASSURANCE.fullmatch(accepts.words())
            or not ASKS_TO_REPEAT.fullmatch(repeat.words())):
        return
    lead = explicit_owner(steadies)
    calm = CALMS_BY_EXAMPLE.match(sequence.text(pos - 1) or '')
    nervous = person(sequence, scene, calm)
    if (not lead or not nervous or lead == nervous or not calm
            or addressed_owners(calm['other'], sequence.names(scene)) != {lead}
            or person(sequence, scene, NODS_NAMED.fullmatch(accepts.before)) != nervous):
        return
    nonparticipants = {'someone'} if 'calmness of someone who was sure' in steadies.after else set()
    if proof := sequence.proof(pos - 2, pos + 5, scene, {lead, nervous}, nonparticipants=nonparticipants,
                               narrated_transitions=True):
        yield assignments(nervous, first, doubt, accepts), proof, set()


def witnessed_defender_and_companion_reactions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 2)):
            yield from defender_calls_for_aid(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 1)):
            yield from doubts_before_repeating_the_plan(sequence, pos, scene, row)


CHECKS_THE_GROUP = re.compile(r'Are (?:all of you|you all|you lot|everyone) (?:all right|alright|okay)\?', re.I)
TURNS_TO_CHECK = re.compile(r'(?P<actor>He|She) turned around, (?:all )?(?:frantic|worried)[—–][ \t]*')
STRUGGLES_TO_SPEAK = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:got out|managed to say)\.[ \t]+'
    r'(?:He|She) couldn[’\x27]t even hear (?:himself|herself) talk\.')
PARTY_ACKNOWLEDGES = re.compile(
    rf'(?P<first>{REPORT_NAME}) and (?P<second>{REPORT_NAME}) and (?P<third>{REPORT_NAME}) all nodded\.')
HEALTH_WARNING = re.compile(r'Health under \d+%', re.I)
NAMED_VIEWPOINT_AFTER_BLAST = re.compile(
    rf'\bfor a second (?P<name>{REPORT_NAME}) thought a new stampede\b')
NAMED_FEELS_DANGER = re.compile(
    rf"(?P<name>{REPORT_NAME})[’\x27]s heart dropped to (?:his|her) stomach\.")
STAYS_CALM_FOR_OTHERS = re.compile(
    rf'(?:But )?(?P<name>{REPORT_NAME}) stayed as calm as possible\.[ \t]+'
    r'(?:He|She) made sure they could see (?:him|her) doing it\.')
DISTRESSED_CALL = re.compile(r'(?:um|oh|damn|shit|no)[,.!]', re.I)
INTERRUPTED_ADDRESS = re.compile(rf'(?P<name>{REPORT_NAME})[—–]')
STARTS_TO_ADDRESS = re.compile(rf'[ \t]+(?P<name>{REPORT_NAME}) began\.[ \t]*')
REAFFIRMS_THE_PLAN = re.compile(r'We can do this,', re.I)
REASSURES_FIRMLY = re.compile(r'[ \t]+(?P<actor>he|she) said firmly\.[ \t]*')
PROMISES_TO_PROTECT = re.compile(r'\bI will hold them\b', re.I)
KEEPS_FAITH = re.compile(r'I would never fail you,', re.I)
REPEATS_THE_PROMISE = re.compile(r'[ \t]+(?P<actor>he|she) promised them\.')


def checks_after_taking_the_blast(sequence, pos, scene, question):
    asks = TURNS_TO_CHECK.fullmatch(question.before)
    report = STRUGGLES_TO_SPEAK.match(question.after)
    if (not CHECKS_THE_GROUP.fullmatch(question.words()) or not asks or not report
            or asks['actor'].casefold() != report['actor']
            or not HEALTH_WARNING.fullmatch(sequence.text(pos - 1) or '')):
        return
    response = PARTY_ACKNOWLEDGES.match(sequence.text(pos + 1) or '')
    viewpoint = person(sequence, scene, NAMED_VIEWPOINT_AFTER_BLAST.search(sequence.text(pos + 2) or ''))
    before = person(sequence, scene, NAMED_FEELS_DANGER.fullmatch(sequence.text(pos - 10) or ''))
    if not response or not viewpoint or viewpoint != before or not compatible(sequence.roles[viewpoint], report['actor']):
        return
    names = sequence.names(scene)
    acknowledgments = [addressed_owners(response[key], names) for key in ('first', 'second', 'third')]
    party = set().union(*acknowledgments)
    if len(party) != 3 or any(len(role) != 1 for role in acknowledgments) or viewpoint in party:
        return
    if proof := sequence.proof(pos - 10, pos + 2, scene, party | {viewpoint}, narrated_transitions=True):
        yield assignments(viewpoint, question), proof, set()


def leader_reassures_the_group(sequence, pos, scene, response):
    if response.before.strip() or not REAFFIRMS_THE_PLAN.fullmatch(response.words(0)):
        return
    alarm, distress, address, promise = (
        sequence.row(pos + offset, scene, 1) for offset in (-4, -3, -1, 1))
    calm = person(sequence, scene, STAYS_CALM_FOR_OTHERS.match(sequence.text(pos - 2) or ''))
    if not calm or not alarm or not distress or not address or not promise:
        return
    if (not all(DISTRESSED_CALL.fullmatch(row.words()) for row in (alarm, distress))
            or not KEEPS_FAITH.fullmatch(promise.words()) or not PROMISES_TO_PROTECT.search(response.words())):
        return
    addressed = person(sequence, scene, INTERRUPTED_ADDRESS.fullmatch(address.words()))
    caller = person(sequence, scene, STARTS_TO_ADDRESS.fullmatch(address.after))
    speech = REASSURES_FIRMLY.fullmatch(gap(response))
    repeated = REPEATS_THE_PROMISE.match(promise.after)
    others = {explicit_owner(alarm), explicit_owner(distress), caller} - {None}
    if (addressed != calm or len(others) != 3 or calm in others
            or not speech or not repeated or speech['actor'] != repeated['actor']
            or not compatible(sequence.roles[calm], speech['actor'])):
        return
    if proof := sequence.proof(pos - 4, pos + 1, scene, others | {calm}, narrated_transitions=True):
        yield [(response.quotes[0], calm)], proof, set()


def witnessed_party_reassurance(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 1)):
            yield from checks_after_taking_the_blast(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)):
            yield from leader_reassures_the_group(sequence, pos, scene, row)


REMAIN_TWO = re.compile(r'Which left just the two of them standing there\.')
BEAMING_ADDRESS = re.compile(
    rf'(?P<name>{REPORT_NAME}) turned to (?P<listener>{REPORT_NAME}) beaming\.[ \t]*')
PROUD_SELF_DESCRIPTION = re.compile(r"I(?:[’\x27]m| am) a good (?:boy|girl)[!.]", re.I)
HESITANT_AGREEMENT = re.compile(r'(?:…|\.{3})[ \t]*Sure[.]', re.I)
INTERRUPTED_PROPOSAL = re.compile(r'\bproposed an? [\w-]+ team, but(?:…|\.{3}|[—–])$', re.I)
EXPECTED_THE_NEWS = re.compile(
    rf'Somehow (?P<name>{REPORT_NAME}) knew what (?:he|she)[’\x27]d say before (?:he|she) said it\.')
FAMILY_MEMBER_VETOED_PROPOSAL = re.compile(
    rf'(?:{REPORT_NAME})[—–]your (?:brother|sister)[—–](?:he|she) vetoed it[.!]', re.I)
GRUNTS_AT_NEWS = re.compile(rf'(?P<name>{REPORT_NAME}) grunted\.')
RETELLS_THE_WORDS = re.compile(r'\b(?:he|she) said (?:he|she)[’\x27]d see you at the top[.!]', re.I)
RETURNS_TO_HOTEL = re.compile(rf'It took (?P<name>{REPORT_NAME}) a while to extricate (?:himself|herself)\..+\bback in the hotel\.')
FINDS_SURPRISE_VISITOR = re.compile(r'(?:He|She) found a surprise visitor waiting for (?:him|her) in (?:his|her) room\.')
VISITOR_IS_NAMED = re.compile(rf'It was (?P<name>{REPORT_NAME})\. (?:He|She) was feeling a lot of intense things\.')
INTERRUPTED_GREETING = re.compile(r'(?:Oh|Ah)\.[ \t]+(?:Hey|Hi)[—–]', re.I)
GREETING_CUT_SHORT = re.compile(
    r'[ \t]+was all (?P<actor>he|she) got out\.[ \t]+Then (?P<visitor>he|she) was all over (?:him|her)\.')
HOW_WAS_I = re.compile(r'How was I\?', re.I)
CLEAR_APPROVAL = re.compile(r'Perfect[,.!]', re.I)
APPROVAL_TO_PARTNER = re.compile(
    r'[ \t]+(?P<actor>he|she) told (?P<listener>him|her) honestly\.[ \t]+(?:He|She) blinked, then blushed\b')
FIGHTER_AVOIDS_HITS = re.compile(
    rf'It was almost never the case that (?P<name>{REPORT_NAME}) could go through a fight without getting hit once\.')
STANDS_IN_SNOW = re.compile(r'By the end of it, (?:he|she) stood in a little sheet of fake snow\.')
SPEAKS_WHILE_WAKING = re.compile(rf'[ \t]*breathed (?P<name>{REPORT_NAME})\.[ \t]+(?:He|She) was still sleepy\b')
ASSURES_OF_WELLBEING = re.compile(r'Fine[,.!]', re.I)
YAWNS_AND_STRETCHES = re.compile(
    r'(?P<actor>He|She) yawned, did a full-body stretch like a cat, smiled at (?:him|her)\.[ \t]*')
SUGGESTS_BREAKFAST = re.compile(r'We should get breakfast[.!]', re.I)
NODS_AT_SUGGESTION = re.compile(rf'(?P<name>{REPORT_NAME}) nodded\.')
SINGLE_FIGHTER_REMAINS = re.compile(rf'Then it was just (?P<name>{REPORT_NAME}) there, panting\b')
CLIMBS_ABOARD = re.compile(
    r'(?:He|She) swam back to the ship, leaped up, and landed in a crouch on the deck still dripping wet\.')
SIGNALS_THE_CREW = re.compile(
    r'(?:He|She) nodded to the captain and the crew, who were still busy gaping at (?:him|her)\.[ \t]*')
ORDERS_DEPARTURE = re.compile(r"Let[’\x27]s go[.!]", re.I)
CREW_OBEYS = re.compile(r'Y-yes, (?:[A-Z][\w’-]+[ \t]+){1,4}(?:sir|ma[’\x27]am)!')


def acknowledges_a_companion_alone(sequence, pos, scene, row):
    if not bare(row) or not HESITANT_AGREEMENT.fullmatch(row.words()):
        return
    boast = sequence.row(pos - 1, scene, 1)
    if not boast or not PROUD_SELF_DESCRIPTION.fullmatch(boast.words()) or not REMAIN_TWO.fullmatch(sequence.text(pos - 2) or ''):
        return
    turning = BEAMING_ADDRESS.fullmatch(boast.before)
    speaker = person(sequence, scene, turning)
    listeners = addressed_owners(turning['listener'], sequence.names(scene)) if turning else set()
    if speaker and len(listeners) == 1 and speaker not in listeners:
        if proof := sequence.proof(pos - 2, pos, scene, {speaker, *listeners}):
            yield assignments(next(iter(listeners)), row), proof, ()


def reports_a_family_members_veto(sequence, pos, scene, row):
    if not bare(row) or not FAMILY_MEMBER_VETOED_PROPOSAL.fullmatch(row.words()):
        return
    earlier = sequence.row(pos - 2, scene, 1)
    closing = sequence.row(pos + 2, scene, 2)
    speaker = explicit_owner(closing)
    if (not earlier or not speaker or not INTERRUPTED_PROPOSAL.search(earlier.words())
            or not RETELLS_THE_WORDS.search(closing.words())):
        return
    listener = person(sequence, scene, EXPECTED_THE_NEWS.fullmatch(sequence.text(pos - 1) or ''))
    if (listener and speaker != listener
            and listener == person(sequence, scene, GRUNTS_AT_NEWS.fullmatch(sequence.text(pos + 1) or ''))
            and (proof := sequence.proof(pos - 2, pos + 2, scene, {speaker, listener}))):
        yield assignments(speaker, row), proof, ()


def starts_greeting_the_surprise_visitor(sequence, pos, scene, row):
    if row.before.strip() or not INTERRUPTED_GREETING.fullmatch(row.words()):
        return
    finish = GREETING_CUT_SHORT.fullmatch(row.after)
    if not finish or finish['actor'] == finish['visitor'] or not FINDS_SURPRISE_VISITOR.fullmatch(sequence.text(pos - 2) or ''):
        return
    speaker = person(sequence, scene, RETURNS_TO_HOTEL.fullmatch(sequence.text(pos - 3) or ''))
    visitor = person(sequence, scene, VISITOR_IS_NAMED.fullmatch(sequence.text(pos - 1) or ''))
    if (speaker and visitor and speaker != visitor and compatible(sequence.roles[speaker], finish['actor'])
            and compatible(sequence.roles[visitor], finish['visitor'])
            and (proof := sequence.proof(pos - 3, pos, scene, {speaker, visitor}))):
        yield assignments(speaker, row), proof, ()


def approves_of_a_training_partner(sequence, pos, scene, row):
    report = APPROVAL_TO_PARTNER.match(row.after)
    if row.before.strip() or not report or not CLEAR_APPROVAL.fullmatch(row.words()):
        return
    question = sequence.row(pos - 1, scene, 1)
    partner = explicit_owner(question)
    if (not partner or not HOW_WAS_I.fullmatch(question.words())
            or not STANDS_IN_SNOW.fullmatch(sequence.text(pos - 2) or '')):
        return
    for offset in range(4, 11):
        speaker = person(sequence, scene, FIGHTER_AVOIDS_HITS.match(sequence.text(pos - offset) or ''))
        if (speaker and speaker != partner and compatible(sequence.roles[speaker], report['actor'])
                and (proof := sequence.proof(pos - offset, pos, scene, {speaker, partner}))):
            yield assignments(speaker, row), proof, ()
            return


def suggests_breakfast_after_waking(sequence, pos, scene, row):
    stretch = YAWNS_AND_STRETCHES.fullmatch(row.before)
    if not stretch or row.after.strip() or not SUGGESTS_BREAKFAST.fullmatch(row.words()):
        return
    earlier = sequence.row(pos - 2, scene, 2)
    assurance = sequence.row(pos - 1, scene, 1)
    if not earlier or not assurance or not ASSURES_OF_WELLBEING.fullmatch(assurance.words()):
        return
    speaker = person(sequence, scene, SPEAKS_WHILE_WAKING.match(gap(earlier)))
    companion = explicit_owner(assurance)
    if (speaker and companion and speaker != companion and sequence.speaker(earlier.quotes[0]) == speaker
            and compatible(sequence.roles[speaker], stretch['actor'].casefold())
            and companion == person(sequence, scene, NODS_AT_SUGGESTION.fullmatch(sequence.text(pos + 1) or ''))
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {speaker, companion}))):
        yield assignments(speaker, row), proof, ()


def gives_the_crew_the_order_to_depart(sequence, pos, scene, row):
    if (row.after.strip() or not ORDERS_DEPARTURE.fullmatch(row.words()) or not SIGNALS_THE_CREW.fullmatch(row.before)
            or not CLIMBS_ABOARD.match(sequence.text(pos - 1) or '')):
        return
    assent = sequence.row(pos + 1, scene, 1)
    if not assent or not CREW_OBEYS.fullmatch(assent.words()):
        return
    for offset in range(3, 9):
        speaker = person(sequence, scene, SINGLE_FIGHTER_REMAINS.match(sequence.text(pos - offset) or ''))
        if speaker and (proof := sequence.proof(pos - offset, pos + 1, scene, {speaker})):
            yield assignments(speaker, row), proof, ()
            return


def witnessed_companion_and_crew_replies(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from acknowledges_a_companion_alone(sequence, pos, scene, row)
            yield from reports_a_family_members_veto(sequence, pos, scene, row)
            yield from starts_greeting_the_surprise_visitor(sequence, pos, scene, row)
            yield from approves_of_a_training_partner(sequence, pos, scene, row)
            yield from suggests_breakfast_after_waking(sequence, pos, scene, row)
            yield from gives_the_crew_the_order_to_depart(sequence, pos, scene, row)


FALTERS = re.compile(
    rf'(?P<name>{REPORT_NAME}) felt his (?:injured |bad )?leg (?:slowly )?(?:start to give out|give out|buckle)\b')
WOUNDED_COMPANION = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:staggered|stumbled) (?:out|away) from him\.')
OFFERS_COVER = re.compile(r'[ \t]+she (?:insisted|said|promised|offered)\.[ \t]*')
POINTS_OUT_COVER = re.compile(r'[ \t]+She (?:pointed|gestured|motioned)\b[^.!?]+\.[ \t]*')
URGES_TRUST = re.compile(r'[ \t]+she said, so [a-z]+ly he was taken aback\.[ \t]*')
ASKS_HOW_LONG = re.compile(r'how long do you need\?',re.I)
DURATION = re.compile(r'(?P<count>[\d]+|[a-z]+(?:-[a-z]+)?) (?:seconds?|minutes?|hours?)[.!]',re.I)
TIME_ASIDE = re.compile(r'[ \t]+(?P<count>[\d]+|[A-Za-z]+(?:-[a-z]+)?) was (?:cutting it close|barely enough)\b')
SENDS_ON = re.compile(rf'\b(?P<name>{REPORT_NAME}) nodded to him\.[ \t]*')
AFFIRMS = re.compile(r'(?:go|run|now)[.!]',re.I)


def needs_cover(sequence,pos,scene,warning):
    companion = sequence.owner(warning)
    runner = person(sequence,scene,FALTERS.match(sequence.text(pos-9) or ''))
    injuries = person(sequence,scene,WOUNDED_COMPANION.fullmatch(sequence.text(pos-3) or ''))
    retort,clarifies = (sequence.row(pos+i,scene,1) for i in (1,2))
    if (not companion or not runner or companion==runner or injuries!=companion
            or warning.quotes[0].get('basis')!='explicit_reporting_clause'
            or not bare(retort) or not bare(clarifies)
            or not REASSURANCE.fullmatch(retort.words()) or not REFINES.match(clarifies.words())):
        return
    people = {runner,companion}
    if not (anchor:=sequence.proof(pos-9,pos+2,scene,people)):
        return
    yield [*assignments(runner,retort),*assignments(companion,clarifies)],anchor,()

    needs_time,offer,short,points = (sequence.row(pos+i,scene,count)
                                     for i,count in ((5,2),(6,2),(7,1),(8,2)))
    if (not needs_time or not offer or not points or not bare(short)
            or short.words().casefold() not in ('how?','how so?')
            or not all(TIME_LIMIT.search(needs_time.words(i)) for i in (0,1))
            or not (asks:=tagged(needs_time)) or asks['actor'].casefold()!='he'
            or not OFFERS_COVER.fullmatch(gap(offer))
            or not BUYS_TIME.search(offer.words(0)) or not BUYS_TIME.search(points.words())
            or not POINTS_OUT_COVER.fullmatch(gap(points))
            or not (proof:=sequence.proof(pos+3,pos+8,scene,people))):
        return
    yield assignments(runner,needs_time,short),anchor+proof,()

    trust,accepts,asks,estimate,leaves = (sequence.row(pos+i,scene,count)
                                         for i,count in ((10,2),(11,1),(12,1),(13,1),(14,1)))
    if (not trust or not accepts or not estimate or not leaves or not bare(asks)
            or not TRUST_REQUEST.fullmatch(trust.words(0)) or not URGES_TRUST.fullmatch(gap(trust))
            or not TRUST_REPLY.fullmatch(accepts.words()) or not (motion:=HESITATION.match(accepts.before))
            or motion['actor'].casefold()!='he' or not ASKS_HOW_LONG.fullmatch(asks.words())
            or not (duration:=DURATION.fullmatch(estimate.words())) or not (aside:=TIME_ASIDE.match(estimate.after))
            or duration['count'].casefold()!=aside['count'].casefold()
            or not AFFIRMS.fullmatch(leaves.words())
            or companion!=person(sequence,scene,SENDS_ON.search(leaves.before))
            or not (ending:=sequence.proof(pos+9,pos+14,scene,people))):
        return
    yield assignments(runner,accepts,estimate),anchor+proof+ending,()


def witnessed_escape_plans(sequence):
    for pos,quotes in sequence.turns.items():
        if len(quotes)!=1 or quotes[0].get('basis')!='explicit_reporting_clause':
            continue
        scene = quotes[0]['scene']
        warning = sequence.row(pos,scene,1)
        if warning and NEGATIVE_OUTLOOK.search(warning.words()):
            yield from needs_cover(sequence,pos,scene,warning)


ASKS_IF_CROWD_UNDERSTANDS = re.compile(r'\bDo you understand me\?[ \t]+Hello\?', re.I)
CROWD_NODS_SLOWLY = re.compile(r'They all nodded, slowly\.')
CROWD_SHAKES_HEADS = re.compile(r'They shook their heads dumbly\.')
CLAIMS_DUNGEON_FOR_FACTION = re.compile(r'\bclaim this for my Faction\b', re.I)
DIRECTS_SURVIVORS_TO_SETTLEMENT = re.compile(r'\bsurvivors up north\..+\ba settlement\b', re.I)
LEAVES_SUPPLIES_FOR_SURVIVORS = re.compile(r"\bI[’\x27]ll leave a chest by the beacon\.", re.I)
ADDRESSES_CROWD = re.compile(r'[ \t]*(?P<actor>he|she) informed them\.[ \t]*')
SHRUGS_BEFORE_ADDING_DETAILS = re.compile(r'[ \t]*(?P<actor>He|She) shrugged\.[ \t]*')
WONDERS_ABOUT_DUNGEON = re.compile(rf'(?P<name>{REPORT_NAME}) wondered if this was the norm\.')

DECLINES_HELP_POLITELY = re.compile(r'(?:To be polite, )?(?P<actor>he|she) said,[ \t]*', re.I)
WORKS_BETTER_ALONE = re.compile(r'I do better on my own\.', re.I)
OFFERS_TO_TAG_ALONG = re.compile(r'\blet me tag along[.!]', re.I)
APPRECIATES_THE_OFFER = re.compile(r'Appreciate the offer,', re.I)
HAS_NO_NEED_FOR_HELP = re.compile(r"But there[’\x27]s no need\.", re.I)
WHY_NOT = re.compile(r'Why not\?', re.I)
ASKS_AFTER_DISAPPOINTMENT = re.compile(r'What is it\?', re.I)
DISAPPOINTMENT_SHOWS = re.compile(r'A flash of disappointment crossed (?:her|his) face\.')
POINTS_OUT_LOCATION = re.compile(rf'(?:He|She) pointed it out to (?P<name>{REPORT_NAME})\.[ \t]*')
DOES_NOT_NEED_A_LOWER_RANK = re.compile(r"\bdon[’\x27]t do it for me anymore,", re.I)
QUESTIONS_RANK = re.compile(r"\bisn[’\x27]t it [A-Z]-rank\?", re.I)
ADDRESSES_COMPANION_ABOUT_HELP = re.compile(r'\bis there anything I can do to help\?', re.I)
EXPLAINS_OFFER_TO_COMPANION = re.compile(
    rf'\bWhen (?:he|she) said this all to (?P<companion>{REPORT_NAME}) (?:she|he) gave (?:him|her) the oddest look\.')
NAMES_COMPANION_WITH_CONCERN = re.compile(r'Oh (?P<name>'+REPORT_NAME+r')(?:…|\.{3})')
CAN_HANDLE_THE_CHALLENGE = re.compile(r'\bI[’\x27]ll need to see it for myself\.', re.I)
ASKS_WHAT_IS_PROPOSED = re.compile(r'What, then\?', re.I)
PROPOSES_FRIENDLY_DUEL = re.compile(r'\bFriendly duel\.', re.I)
CONSIDERS_AND_SETS_TIME = re.compile(
    rf'(?P<name>{REPORT_NAME}) thought about it\.[ \t]+(?:He|She) supposed it was reasonable\.[ \t]*')

AFFIRMS_RESCUE = re.compile(r"Yes\.[ \t]+You[’\x27]re safe now\.", re.I)
ASKS_ABOUT_DEFEATED_ATTACKER = re.compile(r'Is that (?:madman|man|attacker) dead\?', re.I)
CROAKS_A_QUESTION = re.compile(r'[ \t]*croaked a [a-z-]+ (?:woman|man)\.')
NAMED_PERSON_WALKS_OUT_TO_PUBLIC = re.compile(
    rf'As (?P<name>{REPORT_NAME}) walked out onto the streets, (?:he|she) saw the frightened citizens\b')
CROWD_RELIEVED = re.compile(r'The relief on their faces was palpable\.')
HESITATES = re.compile(r'Uh[,.!]', re.I)
SIGHING_COMPANION = re.compile(rf'(?P<name>{REPORT_NAME}) just sighed\.')
STRUGGLES_TO_EXPLAIN = re.compile(r"[ \t]*(?:he|she) said for reasons (?:he|she) couldn[’\x27]t fully understand\.")
SNIFFLING_COMPANION = re.compile(rf'Sniffling, (?P<name>{REPORT_NAME}) looked up\.[ \t]*')
INVITES_TO_JOIN = re.compile(r'\byou can come with me\.', re.I)


def adds_directions_for_survivors(sequence, pos, scene, row):
    if not bare(row) or not DIRECTS_SURVIVORS_TO_SETTLEMENT.search(row.words(1)) or not LEAVES_SUPPLIES_FOR_SURVIVORS.search(row.words(2)):
        return
    first, second, third = row.parts
    speech = ADDRESSES_CROWD.fullmatch(row.text, first['end'], second['start'])
    shrug = SHRUGS_BEFORE_ADDING_DETAILS.fullmatch(row.text, second['end'], third['start'])
    address = sequence.row(pos - 4, scene, 2)
    claim = sequence.row(pos - 2, scene, 1)
    if (not speech or not shrug or speech['actor'] != shrug['actor'].casefold() or not bare(address) or not bare(claim)
            or not ASKS_IF_CROWD_UNDERSTANDS.search(address.words(1)) or not CLAIMS_DUNGEON_FOR_FACTION.search(claim.words())
            or not CROWD_NODS_SLOWLY.fullmatch(sequence.text(pos - 3) or '')
            or not CROWD_SHAKES_HEADS.fullmatch(sequence.text(pos - 1) or '')):
        return
    for offset in range(pos - 5, max(-1, pos - 19), -1):
        speaker = person(sequence, scene, WONDERS_ABOUT_DUNGEON.search(sequence.text(offset) or ''))
        if speaker:
            if proof := sequence.proof(offset, pos, scene, {speaker}):
                yield [(row.quotes[2], speaker)], proof, ()
            return


def asserts_preference_for_working_alone(sequence, pos, scene, row):
    if row.after.strip() or not DECLINES_HELP_POLITELY.fullmatch(row.before) or not WORKS_BETTER_ALONE.fullmatch(row.words()):
        return
    offer, decline, question = (sequence.row(pos + offset, scene, count)
                               for offset, count in ((-3, 2), (-2, 2), (-1, 1)))
    helper = explicit_owner(offer)
    if (not helper or not decline or not question or not OFFERS_TO_TAG_ALONG.search(offer.words())
            or not APPRECIATES_THE_OFFER.fullmatch(decline.words(0))
            or not HAS_NO_NEED_FOR_HELP.fullmatch(decline.words(1)) or not WHY_NOT.fullmatch(question.words())):
        return
    for offset in range(pos - 4, max(-1, pos - 24), -1):
        introduction = sequence.row(offset, scene, 1)
        if not bare(introduction):
            continue
        identity = re.fullmatch(rf'(?P<name>{REPORT_NAME})\.[ \t]+I told you\.', introduction.words())
        prompt = sequence.row(offset - 1, scene, 1)
        if not identity or not prompt or prompt.words().casefold() != 'who are you?':
            continue
        owners = addressed_owners(identity['name'], sequence.names(scene))
        if not owners:
            owners = addressed_owners(identity['name'].split()[0], sequence.names(scene))
        if len(owners) == 1 and helper not in owners:
            speaker, = owners
            # “Stranger” is part of the speaker's term for an effect in this exchange.
            if proof := sequence.proof(offset - 1, pos, scene, {speaker, helper}, nonparticipants={'stranger'}):
                yield assignments(speaker, row), proof, ()
            return


def notices_the_companions_disappointment(sequence, pos, scene, row):
    if (not bare(row) or not ASKS_AFTER_DISAPPOINTMENT.fullmatch(row.words())
            or not DISAPPOINTMENT_SHOWS.fullmatch(sequence.text(pos - 1) or '')):
        return
    destination, concern, insistence = (sequence.row(pos + offset, scene, count)
                                      for offset, count in ((-2, 2), (1, 2), (2, 2)))
    companion = person(sequence, scene, POINTS_OUT_LOCATION.fullmatch(destination.before)) if destination else None
    if (not companion or not bare(concern) or not bare(insistence)
            or not QUESTIONS_RANK.search(concern.words(1)) or not DOES_NOT_NEED_A_LOWER_RANK.search(insistence.words(0))
            or not REPORT.fullmatch(gap(concern)) or not REPORT.fullmatch(gap(insistence))):
        return
    for offset in range(pos - 3, max(-1, pos - 15), -1):
        earlier = sequence.row(offset, scene, 2)
        if (earlier and ADDRESSES_COMPANION_ABOUT_HELP.search(earlier.words(1))
                and (asked := EXPLAINS_OFFER_TO_COMPANION.match(earlier.before))
                and addressed_owners(asked['companion'], sequence.names(scene)) == {companion}):
            speaker = person(sequence, scene, NAMES_COMPANION_WITH_CONCERN.fullmatch(earlier.words(0)))
            if speaker and speaker != companion:
                participants = {owner for i in range(offset, pos + 3) for _, _, owner in sequence.subjects(i, scene)}
                if proof := sequence.proof(offset, pos + 2, scene, participants | {speaker, companion}):
                    yield assignments(speaker, row), proof, ()
                return


def asks_about_the_proposed_challenge(sequence, pos, scene, row):
    if not bare(row) or not ASKS_WHAT_IS_PROPOSED.fullmatch(row.words()):
        return
    request, offer, reflection, decision = (sequence.row(pos + offset, scene, count)
                                            for offset, count in ((-1, 3), (1, 2), (2, 1), (3, 1)))
    challenger = explicit_owner(request)
    speaker = person(sequence, scene, CONSIDERS_AND_SETS_TIME.fullmatch(reflection.before)) if reflection else None
    if (challenger and speaker and challenger != speaker and explicit_owner(decision) == challenger and bare(offer)
            and CAN_HANDLE_THE_CHALLENGE.search(request.words(2)) and PROPOSES_FRIENDLY_DUEL.search(offer.words(1))
            and (proof := sequence.proof(pos - 1, pos + 3, scene, {challenger, speaker}))):
        yield assignments(speaker, row), proof, ()


def assures_the_people_that_the_attack_is_over(sequence, pos, scene, row):
    if (row.before.strip() not in ('He nodded.', 'She nodded.') or row.after.strip()
            or not AFFIRMS_RESCUE.fullmatch(row.words()) or not CROWD_RELIEVED.match(sequence.text(pos + 1) or '')):
        return
    question = sequence.row(pos - 1, scene, 1)
    caller = sequence.row(pos + 2, scene, 2)
    speaker = person(sequence, scene, NAMED_PERSON_WALKS_OUT_TO_PUBLIC.match(sequence.text(pos - 2) or ''))
    friend = explicit_owner(caller)
    if (speaker and friend and speaker != friend and question
            and ASKS_ABOUT_DEFEATED_ATTACKER.fullmatch(question.words()) and CROAKS_A_QUESTION.fullmatch(question.after)
            and addressed_owners(caller.words(0).rstrip('!'), sequence.names(scene)) == {speaker}
            and (proof := sequence.proof(pos - 1, pos + 2, scene, {speaker, friend}))):
        from .dialogue_continuity import verified_parts

        entrance = verified_parts([sequence.blocks[pos - 2]])
        if entrance:
            yield assignments(speaker, row), [*entrance, *proof], ()


def hesitates_before_inviting_the_companion(sequence, pos, scene, row):
    if row.before.strip() or not HESITATES.fullmatch(row.words()) or not STRUGGLES_TO_EXPLAIN.fullmatch(row.after):
        return
    first, invitation = (sequence.row(pos + offset, scene, count) for offset, count in ((1, 2), (2, 1)))
    speaker = person(sequence, scene, SIGHING_COMPANION.fullmatch(sequence.text(pos - 1) or ''))
    friend = person(sequence, scene, SNIFFLING_COMPANION.fullmatch(first.before)) if first else None
    if (speaker and friend and speaker != friend and bare(invitation) and INVITES_TO_JOIN.search(invitation.words())
            and (proof := sequence.proof(pos - 1, pos + 2, scene, {speaker, friend}))):
        yield assignments(speaker, row), proof, ()


def witnessed_rescuer_and_companion_replies(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from asserts_preference_for_working_alone(sequence, pos, scene, row)
            yield from notices_the_companions_disappointment(sequence, pos, scene, row)
            yield from asks_about_the_proposed_challenge(sequence, pos, scene, row)
            yield from assures_the_people_that_the_attack_is_over(sequence, pos, scene, row)
            yield from hesitates_before_inviting_the_companion(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 3):
            yield from adds_directions_for_survivors(sequence, pos, scene, row)
