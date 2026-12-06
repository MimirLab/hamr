"""Attribute questions and answers through a witnessed lesson."""

import re

from .cast_sequence import ACKNOWLEDGMENT, assignments, bare, tagged
from .dialogue_context import compatible
from .dialogue_identity import PERSON_TOKEN
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


NAME = rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}'
TEACHER_ANNOUNCES = re.compile(r"I[’\x27]ve been teaching (?:him|her)\b",re.I)
TEACHER_QUIZZES = re.compile(
    rf'(?P<subject>He|She) turned to (?P<name>{NAME})(?:, who was (?:still )?[a-z ]{{7,75}})?\.[ \t]*')
PUPIL_EATS = re.compile(rf'(?P<name>{NAME}) swallowed (?:a bite|a bit|a piece) of [a-z ]{{3,30}}\.[ \t]*')
PROUD_ANSWER = re.compile(r'[ \t]*(?P<subject>He|She) said proudly\.[ \t]*')
CORRECT_AND_WHY = re.compile(r'(?:correct|right|exactly)![ \t]+why\?',re.I)
PUPIL_GIVES_REASON = re.compile(r"(?:(?:because|['’]cause)\b)",re.I)
CONFIRMS_REASON = re.compile(r'(?:exactly|correct|that[’\x27]s right)[.!]',re.I)
REASON_CONFIRMATION = re.compile(
    rf'[ \t]*\n\n(?:"(?:Exactly|Correct)[.!]"|“(?:Exactly|Correct)[.!]”)[ \t]*\n\n'
    rf'As a reward {NAME} gave (?:him|her)\b')
REWARD = re.compile(
    rf'As a reward (?P<teacher>{NAME}) gave (?:him|her) [^.!?]{{8,75}}, which (?P<pupil>{NAME}) accepted\b')
PUPIL_INFORMS = re.compile(rf'[ \t]+(?P<pupil>{NAME}) informed (?P<listener>{NAME})\.')
PUPIL_IS_LEARNING = re.compile(r"I[’\x27]m learning,",re.I)
LISTENER_IS_CONFUSED = re.compile(r'(?:…|\.{3})?what\?',re.I)
PUPIL_REMEMBERS = re.compile(
    rf'(?P<pupil>{NAME}) nodded, all excited\.[ \t]+Then (?:he|she) blinked at (?P<teacher>{NAME})\.[ \t]*')
QUESTIONS_THE_STORY = re.compile(r'wait(?:…|\.{3}|[,.!])[ \t]*you said\b',re.I)
ADMITS_HAVING_SAID = re.compile(r"(?:\.\.\.|…)?(?:huh|well)[.!]?\s*I did say that, didn[’\x27]t I\?",re.I)
AFFIRMATION = re.compile(r'(?:yes|yup|yep|yeah)[.!]',re.I)
ADMITS_THE_LIE = re.compile(r"you[’\x27]ve caught me in a lie\.",re.I)
NAMES_PUPIL_QUALITY = re.compile(rf"(?P<pupil>{NAME})[’\x27]s (?P<quality>[a-z-]+) now!")
PUPIL_ECHOES_QUALITY = re.compile(r"I[’\x27]m (?P<quality>[a-z-]+) now!",re.I)
PUPIL_BEAMS = re.compile(
    rf'(?P<name>{NAME}) blinked\.[ \t]+(?:He|She) seemed [^.!?]{{12,125}}\.[ \t]+'
    r'(?:He|She) ended up [^.!?]{10,62}[—–](?:he|she) beamed\.[ \t]*')
PUPIL_HESITATES = re.compile(
    rf'(?P<name>{NAME}) sat there [^.!?]{{10,85}}\.[ \t]+Then (?:he|she) blinked\.[ \t]*')
PUPIL_ADDRESSES_TEACHER = re.compile(
    rf'(?i:(?:Um|Uh)\.[ \t]+)(?P<name>{NAME})\?[ \t]+I have a question\.')
INVITES_QUESTION = re.compile(r'(?:shoot|go ahead|ask away)[.!]',re.I)
PUPIL_ASKS_HOW = re.compile(r'how (?:can|do|could|would) you\b',re.I)
APPROVES_QUESTION = re.compile(r"that[’\x27]s (?:a|an) (?:good|great|excellent) question\b",re.I)
PUPIL_CONSIDERS_ANSWER = re.compile(
    r'[ \t]*(?:He|She) chewed on that thought for a bit\.[ \t]+'
    r'(?:And also on (?:the|his|her) [a-z]{3,22}\.[ \t]+)?Then[—–][ \t]*')
TEACHER_FROWNS = re.compile(rf'(?P<name>{NAME}) frowned\.[ \t]*')
TEACHER_CHECKS_INFERENCE = re.compile(r"don[’\x27]t you ever (?:look|feel|think)\b",re.I)
LOOKS_AT_PUPIL = re.compile(rf'[ \t]*(?P<name>{NAME}) inspected (?:him|her) closely\.[ \t]*')
ASKS_FOR_OPINION = re.compile(r'\bwhat do you think of\b',re.I)
PUPIL_QUESTIONS_ANSWER = re.compile(
    rf'[ \t]*(?P<pupil>{NAME}) beamed\.[ \t]+Then (?:he|she) wilted(?: a little)? at the look on '
    rf'(?P<teacher>{NAME})[’\x27]s face[—–][ \t]*')
PUPIL_ASKS_IF_WRONG = re.compile(r"(?:…|\.\.\.)?I got it wrong(?: again)?, didn[’\x27]t I\?",re.I)
TEACHER_RESPONDS_WITH_GESTURE = re.compile(
    rf'[ \t]*sighed (?P<name>{NAME})\.[ \t]+(?:He|She) put (?:his|her) hands on (?:his|her) hips\.[ \t]*')
TEACHER_ENCOURAGES = re.compile(r'(?:not to worry|do not worry|don[’\x27]t worry)\b',re.I)
PUPIL_REJOICES = re.compile(
    rf'(?P<name>{NAME}) gasped\.[ \t]+Then (?:his|her) eyes started shining\.[ \t]+'
    r'(?:All )?(?:his|her) sadness washed away; suddenly (?:he|she) was [a-z ]{6,60}\.[ \t]*')
AFFIRMS_MENTORSHIP = re.compile(r"That[’\x27]s right![^\r\n]{8,130}\bI[’\x27]ll be your [a-z ]*mentor\b",re.I)
ASKS_FOR_RULE = re.compile(r"What(?:[’\x27]s| is) rule (?:number )?(?:one|1)\?",re.I)
HANDS_ON_HIPS = re.compile(r"(?P<subject>He|She) put (?:his|her) hands on (?:his|her) hips\.[ \t]*")
HOLDS_BACK_PUPIL = re.compile(rf"\b(?P<teacher>{NAME}) (?:grabbed|caught|held) (?:him|her) by\b")
BEAMS = re.compile(rf"(?P<pupil>{NAME}) (?:beamed|grinned|smiled)\.")
TEACHER_CORRECTS_EXCITEMENT = re.compile(r"don[’\x27]t get too (?:happy|excited) yet\b",re.I)
POINTS_TO_SUBJECT = re.compile(r"[ \t]*(?P<subject>He|She) pointed (?:to|at) the [a-z ]{3,32}\.[ \t]*")
FROWNS_AT_PUPIL = re.compile(rf"[ \t]*(?P<teacher>{NAME}) frowned at (?:him|her)\.[ \t]*")
ASKS_FOR_HINT = re.compile(r"(?:…|\.{3})?[ \t]*(?:can|could|may) I have a hint\?",re.I)
DIRECTS_ATTENTION = re.compile(
    r"(?:okay|all right)[, ]+(?:fine|then)[.!][ \t]+look (?:at|around|near) the (?P<item>[a-z ]{3,32})[.!]",re.I)
ASKS_TO_TRY_ITEM = re.compile(r"(?:can|could|may) I (?:maybe )?(?:eat|try|take) the (?P<item>[a-z ]{3,32}) first\?",re.I)
HOPEFUL_TAG = re.compile(r"[ \t]*(?P<subject>he|she) (?:said|asked)(?: all)? hopeful(?:ly)?\.[ \t]*",re.I)
HELPS_WITH_LESSON = re.compile(r"it(?:[’\x27]ll| will) help me (?:think|concentrate|guess)[.!]",re.I)
TEACHER_DECLINES = re.compile(r"(?:no|nope)[.!]",re.I)
PUPIL_DISAPPOINTED = re.compile(r"aww+(?:…|\.{3}|[.!])",re.I)
PUPIL_WORKS = re.compile(
    rf"(?:A few (?:more )?(?:seconds|moments) passed\.[ \t]+)?(?P<pupil>{NAME}) "
    r"was (?:working|trying|thinking) as hard as (?:he|she) could\.[ \t]+Then[—–][ \t]*")
PUPIL_GASPS = re.compile(r"[ \t]*(?P<subject>he|she) (?:gasped|exclaimed)\.[ \t]*")
REALIZES = re.compile(r"(?:oh+h*|ah+h*)[.!]",re.I)
PUPIL_LOOKS_FOR_GRADE = re.compile(rf"\blooked at (?P<teacher>{NAME}) hopefully(?: again)?\.")
REWARDS_THE_PUPIL = re.compile(
    rf"[ \t]*said {NAME}\.[ \t]+(?:She|He) rewarded (?:him|her) with [^.!?]{{5,55}}\.[ \t]+"
    rf"(?P<pupil>{NAME}) was (?:beaming|smiling|grinning) again\.")
PROUD_LEARNER = re.compile(
    rf"[ \t]*(?P<subject>he|she) said to (?P<listener>{NAME})\.[ \t]+"
    r"(?:He|She) was (?:very |so )?proud of (?:himself|herself)\.")
APPROVES_PERFORMANCE = re.compile(r'\bI must congratulate you\b',re.I)
BUSY = re.compile(r'are you busy(?:, by chance)?\?',re.I)
INVITES_TO_SIT = re.compile(r'shall we sit\b',re.I)
REACTS_BRIEFLY = re.compile(rf'(?P<name>{NAME}) (?:grunted|nodded|shrugged)\.[ \t]*')
GESTURES_TO_SEAT = re.compile(rf'(?P<name>{NAME}) gestured over to [^.!?]{{5,125}}\.[ \t]*')
SITS = re.compile(rf'(?P<name>{NAME}) made it look effortless\b[^.!?]{{5,105}}\.[ \t]+(?:He|She) crossed\b')
ASSUMES = re.compile(r'I assume[,!.]',re.I)
ASKS_ABOUT_TECHNIQUE = re.compile(r'tell me[—–:,][ \t]*what\b[^!?]{4,110}\byou seek\b',re.I)
EXPLAINS_NAME = re.compile(rf'(?P<name>{NAME}) saw no harm in telling (?:him|her)\.[ \t]*')
PRESENTS_EXAMPLE = re.compile(r'\btake, for instance\b',re.I)
MUSES_OVER_EXAMPLE = re.compile(
    rf'[ \t]*(?:mused|said) (?P<name>{NAME})\.[ \t]+(?:He|She) tapped a finger to (?:his|her) lip\.[ \t]*')
ANOTHER_EXAMPLE = re.compile(r'or (?:say|take)[—–:,][ \t]*\S',re.I)
STUDY_REACTION = re.compile(r'(?:huh|hm+|oh|ah)[.!?]',re.I)
ASKS_KNOWLEDGE = re.compile(r'how do you know all this\?',re.I)
DESCRIBES_RESEARCH = re.compile(r'I (?:research|study|read)[,.!]',re.I)
KNOWS_NAMES = re.compile(r"you(?:[’\x27]ve| have) seen the names[.!]",re.I)
NODS = re.compile(rf'(?P<name>{NAME}) (?:just )?nodded\.[ \t]*')
DESCRIBES_TOME = re.compile(r'\bI have the advantage of an Inheritance\b',re.I)
SIPS = re.compile(r'(?:He|She) took a sip of [a-z -]{3,36}\.')
TOME_REFERENCE = re.compile(r'this first tome alone makes reference to\b',re.I)
LISTENS = re.compile(rf'(?P<name>{NAME}) (?:just )?listened and nodded\b[^.!?]{{0,75}}\.')
TOME_CLAIMS = re.compile(r'the tome claims[,!.]',re.I)
NAMES_TECHNIQUE = re.compile(r"it[’\x27]s called\b.{2,50}\byes\?",re.I)
SHAKES_HEAD = re.compile(rf'[ \t]*(?P<name>{NAME}) shook (?:his|her) head\.[ \t]*')
ASKS_HOW = re.compile(r'[.… \t]*how\?',re.I)
LUCK = re.compile(r'luck[.!]',re.I)
SHRUGS = re.compile(rf'[ \t]*(?P<name>{NAME}) shrugged\.[ \t]*')
STANDS_SMILING = re.compile(rf'(?P<name>{NAME}) stood, gave a little smile\.[ \t]*')
PREPARES_NEXT = re.compile(r'on that note[.!][ \t]+I have\b',re.I)
PAUSES = re.compile(r'(?P<actor>He|She) paused\.')
SUSPECTS = re.compile(r'I suspect[,!.]',re.I)
WARNS_COMPLACENCY = re.compile(r"don[’\x27]t (?:get|be) complacent\b",re.I)
PROMISES = re.compile(r"don[’\x27]t worry[.!][ \t]+I won[’\x27]t be[.!]",re.I)
DEPARTS = re.compile(rf'(?:Then )?(?P<name>{NAME}) left, and (?P<listener>{NAME}) sat there\.')


def explicit_owner(row):
    if row and row.quotes[0].get('basis')=='explicit_reporting_clause':
        return row.quotes[0]['speaker']
    return None


def closes_quiz_reason(text,start,end):
    """Use the preceding prompt and the separate grade to resolve a mixed closing mark."""
    paragraph = text.rfind('\n\n',0,start)
    if paragraph<0 or text[paragraph+2:start].strip():
        return False
    preceding = text.rfind('\n\n',0,paragraph)
    prompt = text[preceding+2 if preceding>=0 else 0:paragraph].strip()
    return (prompt.startswith(('"','“')) and prompt.endswith(('"','”'))
            and CORRECT_AND_WHY.fullmatch(prompt[1:-1]) is not None
            and end-start<280 and '\n' not in text[start:end] and PUPIL_GIVES_REASON.match(text,start+1,end) is not None
            and REASON_CONFIRMATION.match(text,end+1) is not None)


def checks_a_lesson(sequence,pos,scene):
    opening = sequence.row(pos,scene,2)
    if not (teacher:=explicit_owner(opening)) or not TEACHER_ANNOUNCES.match(opening.words(0)):
        return
    question,answer,grade,reason,confirm = (sequence.row(pos+i,scene,1) for i in range(1,6))
    if (not question or question.after.strip() or not question.words().casefold().startswith('what do you do if ')
            or not answer or not bare(grade) or not bare(reason) or not bare(confirm)
            or not CORRECT_AND_WHY.fullmatch(grade.words()) or not PUPIL_GIVES_REASON.match(reason.words())
            or not CONFIRMS_REASON.fullmatch(confirm.words())):
        return
    names = sequence.names(scene)
    addressed = TEACHER_QUIZZES.fullmatch(question.before)
    reaction = PUPIL_EATS.fullmatch(answer.before)
    spoken = PROUD_ANSWER.fullmatch(answer.after)
    reward = REWARD.match(sequence.text(pos+6) or '')
    if not all((addressed,reaction,spoken,reward)):
        return
    pupil = names.get(addressed['name'])
    if (not pupil or pupil==teacher or names.get(reaction['name'])!=pupil
            or names.get(reward['teacher'])!=teacher or names.get(reward['pupil'])!=pupil
            or not compatible(sequence.roles[pupil],spoken['subject'].casefold())):
        return
    if proof:=sequence.proof(pos,pos+6,scene,{teacher,pupil}):
        yield assignments(teacher,grade,confirm)+assignments(pupil,answer,reason),proof,()
    announced, reply = (sequence.row(pos+i,scene,1) for i in (7,8))
    context = sequence.row(pos+9,scene,2)
    if (not announced or announced.before.strip() or not bare(reply)
            or not PUPIL_IS_LEARNING.fullmatch(announced.words()) or not LISTENER_IS_CONFUSED.fullmatch(reply.words())
            or not (informed:=PUPIL_INFORMS.fullmatch(announced.after)) or names.get(informed['pupil'])!=pupil
            or not (listener:=names.get(informed['listener'])) or listener in (teacher,pupil)
            or explicit_owner(context)!=teacher):
        return
    if proof:=sequence.proof(pos+6,pos+9,scene,{teacher,pupil,listener}):
        yield assignments(pupil,announced)+assignments(listener,reply),proof,()


def corrects_a_teacher(sequence,pos,scene):
    correction = sequence.row(pos,scene,1)
    if not correction or correction.after.strip() or not QUESTIONS_THE_STORY.match(correction.words()):
        return
    reminder = PUPIL_REMEMBERS.fullmatch(correction.before)
    admission,agreement,confession,echo = (sequence.row(pos+i,scene,1) for i in range(1,5))
    if (not reminder or not (teacher:=explicit_owner(admission)) or not ADMITS_HAVING_SAID.fullmatch(admission.words())
            or not bare(agreement) or not AFFIRMATION.fullmatch(agreement.words()) or not bare(confession)
            or not ADMITS_THE_LIE.search(confession.words()) or not echo or echo.after.strip()):
        return
    names = sequence.names(scene)
    pupil = names.get(reminder['pupil'])
    new_quality = NAMES_PUPIL_QUALITY.search(confession.words())
    repeated = PUPIL_ECHOES_QUALITY.fullmatch(echo.words())
    beams = PUPIL_BEAMS.fullmatch(echo.before)
    if (not pupil or pupil==teacher or names.get(reminder['teacher'])!=teacher or not new_quality or not repeated
            or not beams or names.get(beams['name'])!=pupil or names.get(new_quality['pupil'])!=pupil
            or new_quality['quality'].casefold()!=repeated['quality'].casefold()):
        return
    if proof:=sequence.proof(pos,pos+4,scene,{teacher,pupil}):
        yield assignments(pupil,correction,agreement,echo)+assignments(teacher,confession),proof,()


def answers_a_pupils_question(sequence,pos,scene):
    request = sequence.row(pos,scene,1)
    if not request or request.after.strip() or not (address:=PUPIL_ADDRESSES_TEACHER.fullmatch(request.words())):
        return
    hesitate = PUPIL_HESITATES.fullmatch(request.before)
    prompt,question,answer = (sequence.row(pos+i,scene,count) for i,count in ((1,1),(2,1),(3,2)))
    if (not hesitate or not bare(prompt) or not INVITES_QUESTION.fullmatch(prompt.words()) or not bare(question)
            or not PUPIL_ASKS_HOW.match(question.words()) or not (teacher:=explicit_owner(answer))
            or not APPROVES_QUESTION.match(answer.words(0))):
        return
    names = sequence.names(scene)
    pupil = names.get(hesitate['name'])
    if not pupil or pupil==teacher or names.get(address['name'])!=teacher:
        return
    if proof:=sequence.proof(pos,pos+3,scene,{teacher,pupil}):
        yield assignments(pupil,request,question)+assignments(teacher,prompt)+[(answer.quotes[1],teacher)],proof,()
    follow_up,checks,no = (sequence.row(pos+i,scene,count) for i,count in ((4,2),(5,1),(6,1)))
    if (not follow_up or not bare(follow_up) or not PUPIL_CONSIDERS_ANSWER.fullmatch(gap(follow_up))
            or follow_up.words(0).casefold() not in ('oh!','ah!','oh.')
            or not re.search(r'\bhow can you tell\b',follow_up.words(),re.I)
            or not checks or checks.after.strip() or not TEACHER_CHECKS_INFERENCE.match(checks.words())
            or not (frown:=TEACHER_FROWNS.fullmatch(checks.before)) or names.get(frown['name'])!=teacher
            or explicit_owner(no)!=pupil):
        return
    if proof:=sequence.proof(pos+3,pos+6,scene,{teacher,pupil}):
        yield assignments(pupil,follow_up)+assignments(teacher,checks),proof,()


def tests_a_pupils_judgment(sequence,pos,scene):
    question,response,correction = (sequence.row(pos+i,scene,2) for i in range(3))
    if (not question or not response or not correction or not bare(question) or not bare(response)
            or not bare(correction) or not ASKS_FOR_OPINION.search(question.words())
            or not PUPIL_ASKS_IF_WRONG.fullmatch(response.words())):
        return
    inspection = LOOKS_AT_PUPIL.fullmatch(gap(question))
    reaction = PUPIL_QUESTIONS_ANSWER.fullmatch(gap(response))
    hands = TEACHER_RESPONDS_WITH_GESTURE.fullmatch(gap(correction))
    if not inspection or not reaction or not hands:
        return
    names = sequence.names(scene)
    teacher,pupil = names.get(inspection['name']),names.get(reaction['pupil'])
    prior = sequence.row(pos-1,scene,1)
    if (not teacher or not pupil or teacher==pupil or names.get(reaction['teacher'])!=teacher
            or names.get(hands['name'])!=teacher or explicit_owner(prior)!=pupil):
        return
    if proof:=sequence.proof(pos-1,pos+2,scene,{teacher,pupil}):
        yield assignments(teacher,question,correction)+assignments(pupil,response),proof,()


def confirms_the_mentorship(sequence,pos,scene):
    opening = sequence.row(pos,scene,2)
    if not (teacher:=explicit_owner(opening)) or not TEACHER_ENCOURAGES.match(opening.words(0)):
        return
    learner,pledge = (sequence.row(pos+i,scene,1) for i in (1,2))
    if (not learner or learner.after.strip() or not bare(pledge) or not AFFIRMS_MENTORSHIP.match(pledge.words())
            or not (excited:=PUPIL_REJOICES.fullmatch(learner.before)) or not learner.words().startswith(('I’m','I\'m'))):
        return
    pupil = sequence.names(scene).get(excited['name'])
    if pupil and pupil!=teacher and (proof:=sequence.proof(pos,pos+2,scene,{teacher,pupil})):
        yield assignments(pupil,learner)+assignments(teacher,pledge),proof,()


def checks_a_rule(sequence, pos, scene):
    question = sequence.row(pos,scene,1)
    if (not question or question.after.strip() or not ASKS_FOR_RULE.fullmatch(question.words())
            or not (stance:=HANDS_ON_HIPS.fullmatch(question.before))):
        return
    surprise,grade = (sequence.row(pos+i,scene,1) for i in (-1,3))
    pupil,teacher = explicit_owner(surprise),explicit_owner(grade)
    restraint = sequence.row(pos-2,scene,2)
    entrance = restraint and HOLDS_BACK_PUPIL.search(restraint.before)
    names = sequence.names(scene)
    if (not teacher or not pupil or teacher==pupil or not entrance or names.get(entrance['teacher'])!=teacher
            or not CONFIRMS_REASON.fullmatch(grade.words())
            or not compatible(sequence.roles[teacher],stance['subject'].casefold())):
        return
    if proof:=sequence.proof(pos-2,pos+3,scene,{teacher,pupil}):
        yield assignments(teacher,question),proof,()
    beaming = BEAMS.fullmatch(sequence.text(pos+4) or '')
    instructions = sequence.row(pos+5,scene,2)
    if (not beaming or names.get(beaming['pupil'])!=pupil or not bare(instructions)
            or not TEACHER_CORRECTS_EXCITEMENT.match(instructions.words(0))
            or not (gesture:=POINTS_TO_SUBJECT.fullmatch(gap(instructions)))
            or not compatible(sequence.roles[teacher],gesture['subject'].casefold())
            or explicit_owner(sequence.row(pos+6,scene,1))!=pupil):
        return
    if proof:=sequence.proof(pos+3,pos+6,scene,{teacher,pupil}):
        yield assignments(teacher,instructions),proof,()


def guides_a_pupils_search(sequence, pos, scene):
    feedback,request = (sequence.row(pos+i,scene,2) for i in (0,1))
    if (not bare(feedback) or not (frown:=FROWNS_AT_PUPIL.fullmatch(gap(feedback)))
            or not request or not ASKS_FOR_HINT.fullmatch(request.words())):
        return
    names = sequence.names(scene)
    teacher,pupil = names.get(frown['teacher']),explicit_owner(request)
    hint,plea,refusal,complaint = (sequence.row(pos+i,scene,n) for i,n in ((2,1),(3,2),(4,1),(5,1)))
    if (not teacher or not pupil or teacher==pupil
            or not bare(hint) or not (direction:=DIRECTS_ATTENTION.fullmatch(hint.words()))
            or not bare(plea) or not (food:=ASKS_TO_TRY_ITEM.fullmatch(plea.words(0)))
            or not (report:=HOPEFUL_TAG.fullmatch(gap(plea)))
            or not compatible(sequence.roles[pupil],report['subject'].casefold())
            or direction['item'].casefold()!=food['item'].casefold()
            or not HELPS_WITH_LESSON.fullmatch(plea.words())
            or not bare(refusal) or not TEACHER_DECLINES.fullmatch(refusal.words())
            or not bare(complaint) or not PUPIL_DISAPPOINTED.fullmatch(complaint.words())):
        return
    if proof:=sequence.proof(pos,pos+5,scene,{teacher,pupil}):
        yield ([(feedback.quotes[0],teacher),(plea.quotes[1],pupil)]
               + assignments(teacher,hint,refusal)+assignments(pupil,complaint)),proof,()
    discovery = sequence.row(pos+6,scene,2)
    grade = sequence.row(pos+8,scene,1)
    looked = not sequence.turns.get(pos+7) and PUPIL_LOOKS_FOR_GRADE.search(sequence.text(pos+7) or '')
    if (not discovery or discovery.after.strip() or not (effort:=PUPIL_WORKS.fullmatch(discovery.before))
            or names.get(effort['pupil'])!=pupil or not REALIZES.fullmatch(discovery.words(0))
            or not (gasp:=PUPIL_GASPS.fullmatch(gap(discovery)))
            or not compatible(sequence.roles[pupil],gasp['subject'].casefold())
            or not looked or names.get(looked['teacher'])!=teacher or explicit_owner(grade)!=teacher
            or not CONFIRMS_REASON.fullmatch(grade.words())):
        return
    if proof:=sequence.proof(pos+5,pos+8,scene,{teacher,pupil}):
        yield assignments(pupil,discovery),proof,()


def reports_learning_to_an_observer(sequence, pos, scene):
    boast = sequence.row(pos,scene,1)
    if (not boast or boast.before.strip() or not re.fullmatch(r"I[’\x27]m learning!",boast.words(),re.I)
            or not (reported:=PROUD_LEARNER.fullmatch(boast.after))):
        return
    grade = sequence.row(pos-1,scene,1)
    if (not (teacher:=explicit_owner(grade)) or not CONFIRMS_REASON.fullmatch(grade.words())
            or not (reward:=REWARDS_THE_PUPIL.fullmatch(grade.after))):
        return
    names = sequence.names(scene)
    pupil,listener = names.get(reward['pupil']),names.get(reported['listener'])
    if (pupil and listener and len({teacher,pupil,listener})==3
            and compatible(sequence.roles[pupil],reported['subject'].casefold())
            and (proof:=sequence.proof(pos-1,pos,scene,{teacher,pupil,listener}))):
        yield assignments(pupil,boast),proof,()


def practical_lessons(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group)==1:
            yield from checks_a_rule(sequence,pos,scene)
            yield from reports_learning_to_an_observer(sequence,pos,scene)
        elif len(group)==2:
            yield from guides_a_pupils_search(sequence,pos,scene)


def lessons(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group)==1:
            yield from corrects_a_teacher(sequence,pos,scene)
            yield from answers_a_pupils_question(sequence,pos,scene)
        elif len(group)==2:
            yield from checks_a_lesson(sequence,pos,scene)
            yield from tests_a_pupils_judgment(sequence,pos,scene)
            yield from confirms_the_mentorship(sequence,pos,scene)


def study_owner(sequence,scene,source):
    if source:
        return sequence.names(scene).get(source['name'])


def accepts_study_invitation(sequence,pos,scene,congratulates):
    previous = sequence.row(pos-1,scene,1)
    thanks,question,answer,invite = (sequence.row(pos+i,scene,1) for i in range(1,5))
    if (not previous or not invite or not bare(thanks) or thanks.words().casefold()!='thanks.'
            or not bare(question) or not BUSY.fullmatch(question.words())
            or not bare(answer) or answer.words().casefold()!='no.' or not INVITES_TO_SIT.match(invite.words())):
        return
    learner = study_owner(sequence,scene,REACTS_BRIEFLY.fullmatch(previous.before))
    tutor = study_owner(sequence,scene,REACTS_BRIEFLY.fullmatch(congratulates.before))
    if (learner and tutor and learner!=tutor and tutor==study_owner(sequence,scene,GESTURES_TO_SEAT.fullmatch(invite.before))
            and (proof:=sequence.proof(pos-1,pos+4,scene,{learner,tutor}))):
        yield assignments(learner,thanks,answer),proof,()


def names_the_technique(sequence,pos,scene,assumes):
    invites = sequence.row(pos-2,scene,1)
    question,answer = (sequence.row(pos+i,scene,1) for i in (2,3))
    echo = sequence.row(pos+4,scene,2)
    if (not invites or not INVITES_TO_SIT.match(invites.words()) or not bare(question)
            or not ASKS_ABOUT_TECHNIQUE.match(question.words()) or not answer or not echo
            or answer.words().casefold().rstrip(',!.')!=echo.words(0).casefold().rstrip(',!.')
            or not tagged(assumes)):
        return
    tutor = explicit_owner(echo)
    learner = study_owner(sequence,scene,REACTS_BRIEFLY.fullmatch(sequence.text(pos+1) or ''))
    if (tutor and learner and tutor!=learner
            and tutor==study_owner(sequence,scene,GESTURES_TO_SEAT.fullmatch(invites.before))
            and tutor==study_owner(sequence,scene,SITS.search(sequence.text(pos-1) or ''))
            and learner==study_owner(sequence,scene,EXPLAINS_NAME.fullmatch(answer.before))
            and (proof:=sequence.proof(pos-2,pos+4,scene,{learner,tutor}))):
        yield [*assignments(tutor,assumes,question),*assignments(learner,answer)],proof,()


def continues_the_example(sequence,pos,scene,example):
    prior = sequence.row(pos-2,scene,2)
    reacts = sequence.row(pos-1,scene,1)
    asks = sequence.row(pos+1,scene,2)
    tutoring = MUSES_OVER_EXAMPLE.fullmatch(gap(prior)) if prior else None
    tutor = explicit_owner(prior) or study_owner(sequence,scene,tutoring)
    learner = explicit_owner(asks)
    if (tutor and learner and tutor!=learner and prior.quotes[0]['speaker'] in (tutor,None)
            and PRESENTS_EXAMPLE.search(prior.words())
            and bare(reacts) and (ACKNOWLEDGMENT.fullmatch(reacts.words()) or STUDY_REACTION.fullmatch(reacts.words()))
            and ASKS_KNOWLEDGE.fullmatch(asks.words())
            and (proof:=sequence.proof(pos-2,pos+1,scene,{tutor,learner}))):
        yield assignments(tutor,example),proof,()


def echoes_subject(sequence,pos,scene,research):
    echo,names = (sequence.row(pos+i,scene,1) for i in (1,2))
    tutor = explicit_owner(research)
    asked = sequence.row(pos-1,scene,2)
    learner = explicit_owner(asked)
    if (tutor and learner and tutor!=learner and bare(echo) and bare(names)
            and KNOWS_NAMES.match(names.words()) and echo.words().rstrip('.!?').casefold() in research.words().casefold()
            and learner==study_owner(sequence,scene,NODS.fullmatch(sequence.text(pos+3) or ''))
            and (proof:=sequence.proof(pos-1,pos+3,scene,{tutor,learner}))):
        yield [*assignments(learner,echo),*assignments(tutor,names)],proof,()


def describes_the_tome(sequence,pos,scene,line):
    source = sequence.row(pos-3,scene,2)
    earlier = sequence.row(pos-2,scene,1)
    closes = sequence.row(pos+2,scene,2)
    tutor = explicit_owner(source)
    learner = study_owner(sequence,scene,LISTENS.fullmatch(sequence.text(pos+1) or ''))
    if (earlier and tutor and learner and tutor!=learner and tutor==explicit_owner(closes)
            and DESCRIBES_TOME.search(earlier.words()) and SIPS.fullmatch(sequence.text(pos-1) or '')
            and TOME_CLAIMS.fullmatch(closes.words(0)) and (proof:=sequence.proof(pos-3,pos+2,scene,{tutor,learner}))):
        yield assignments(tutor,line),proof,()


def confirms_and_asks(sequence,pos,scene,asks):
    confirms = sequence.row(pos-2,scene,1)
    earlier = sequence.row(pos-3,scene,2)
    nods = sequence.row(pos-1,scene,1)
    reply = sequence.row(pos+1,scene,2)
    learner = explicit_owner(asks)
    tutor = study_owner(sequence,scene,NODS.fullmatch(nods.before)) if nods else None
    if (learner and tutor and learner!=tutor and bare(confirms) and CONFIRMS_REASON.fullmatch(confirms.words())
            and earlier and NAMES_TECHNIQUE.search(earlier.words()) and reply and LUCK.fullmatch(reply.words(0))
            and tutor==study_owner(sequence,scene,SHAKES_HEAD.fullmatch(gap(earlier)))
            and tutor==study_owner(sequence,scene,SHRUGS.fullmatch(gap(reply)))
            and (proof:=sequence.proof(pos-3,pos+1,scene,{learner,tutor}))):
        yield [*assignments(learner,confirms),*assignments(tutor,reply)],proof,()


def prepares_to_leave(sequence,pos,scene,pledge):
    final = sequence.row(pos+2,scene,2)
    reassurance = sequence.row(pos+3,scene,1)
    departure = DEPARTS.match(sequence.text(pos+5) or '')
    tutor = study_owner(sequence,scene,STANDS_SMILING.fullmatch(pledge.before))
    pause = PAUSES.fullmatch(sequence.text(pos+1) or '')
    if (not tutor or not departure or not final or not bare(reassurance) or not pause
            or tutor!=study_owner(sequence,scene,departure) or not (report:=tagged(final))
            or report['actor'].casefold()!=pause['actor'].casefold() or not SUSPECTS.fullmatch(final.words(0))
            or not WARNS_COMPLACENCY.search(final.words()) or not PROMISES.fullmatch(reassurance.words())):
        return
    learner = sequence.names(scene).get(departure['listener'])
    if learner and learner!=tutor and (proof:=sequence.proof(pos,pos+5,scene,{tutor,learner})):
        yield [*assignments(tutor,pledge,final),*assignments(learner,reassurance)],proof,()


def study_conversations(sequence):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if (row:=sequence.row(pos,scene,1)):
            if APPROVES_PERFORMANCE.search(row.words()):
                yield from accepts_study_invitation(sequence,pos,scene,row)
            elif ANOTHER_EXAMPLE.match(row.words()):
                yield from continues_the_example(sequence,pos,scene,row)
            elif TOME_REFERENCE.match(row.words()):
                yield from describes_the_tome(sequence,pos,scene,row)
            elif PREPARES_NEXT.match(row.words()):
                yield from prepares_to_leave(sequence,pos,scene,row)
        elif (row:=sequence.row(pos,scene,2)):
            if ASSUMES.fullmatch(row.words(0)):
                yield from names_the_technique(sequence,pos,scene,row)
            elif DESCRIBES_RESEARCH.fullmatch(row.words(0)):
                yield from echoes_subject(sequence,pos,scene,row)
            elif ASKS_HOW.fullmatch(row.words()):
                yield from confirms_and_asks(sequence,pos,scene,row)



RESTRAINS_PUPIL = re.compile(rf'(?P<name>{NAME}) grabbed (?P<pupil>{NAME}) by the (?:ear|shoulder|arm)\.[ \t]*')
STOPS_PUPIL = re.compile(r'(?:nope|stop|wait)[.!]',re.I)
BLINKS_CONFUSED = re.compile(rf'(?P<name>{NAME}) blinked (?:confused|in confusion|in surprise)\.[ \t]*')
SIGHS_AT_PUPIL = re.compile(rf'(?P<name>{NAME}) sighed\.[ \t]*')
PUZZLED_QUESTION = re.compile(r'(?:heh|huh|what)\?',re.I)
REVIEWS_RULE = re.compile(r"\bwhat(?:[’\x27]s| is) rule (?:number )?one\?",re.I)
RECOGNIZES_THREAT = re.compile(
    rf'(?P<name>{NAME}) (?:blinked|stared|frowned|looked) at [^.!?]{{2,32}}\.[ \t]+'
    r'(?:Frowned at it a bit\.[ \t]+)?Then gasped\.')
RECOGNITION = re.compile(r"\bthere(?:[’\x27]s| is) (?:a |an )?[^.!?]{2,34} behind it\b",re.I)
PRAISES_PROGRESS = re.compile(r'(?:very good|well done)[,.!].*\byou(?:[’\x27]re| are) improving\b',re.I)
GREETS_PRAISE = re.compile(
    rf'(?P<name>{NAME}) beamed\.[ \t]+(?:He|She) turned to (?P<listener>{NAME})\.[ \t]*')
OWN_PROGRESS = re.compile(r'I(?:[’\x27]m| am) improving[.!]',re.I)
LIGHT_REQUEST = re.compile(r'(?:now[ \t]+)?(?:throw|shine|cast) some light on it\b',re.I)
RAISES_LIGHT = re.compile(r'(?:He|She) raised (?:his|her) (?:sword|staff|hand)\b[^.!?]*\b(?:light|sunlight)\b')


def stops_a_distracted_pupil(sequence,pos,scene,row):
    gesture = RESTRAINS_PUPIL.fullmatch(row.before)
    teacher = person(sequence,scene,gesture)
    response,tease,echo = (sequence.row(pos+i,scene,1) for i in range(1,4))
    if (not teacher or not response or not tease or not bare(echo)
            or not PUZZLED_QUESTION.fullmatch(response.words()) or echo.words()!=response.words()):
        return
    pupil = person(sequence,scene,BLINKS_CONFUSED.fullmatch(response.before))
    names = sequence.names(scene)
    if (pupil and pupil!=teacher and names.get(gesture['pupil'])==pupil
            and teacher==person(sequence,scene,SIGHS_AT_PUPIL.fullmatch(tease.before))
            and tease.words().endswith('?')
            and (proof:=sequence.proof(pos,pos+3,scene,{teacher,pupil}))):
        yield assignments(teacher,row)+assignments(pupil,response,echo),proof,()


def applies_a_safety_lesson(sequence,pos,scene,row):
    teacher = explicit_owner(row)
    notices,approval,progress = (sequence.row(pos+i,scene,1) for i in (2,3,4))
    learner = person(sequence,scene,RECOGNIZES_THREAT.fullmatch(sequence.text(pos+1) or ''))
    if (not teacher or not learner or teacher==learner or not bare(notices) or not approval or not progress
            or not RECOGNITION.search(notices.words()) or not PRAISES_PROGRESS.match(approval.words())
            or not OWN_PROGRESS.fullmatch(progress.words()) or not (gesture:=GREETS_PRAISE.fullmatch(progress.before))
            or person(sequence,scene,gesture)!=learner):
        return
    listener = sequence.names(scene).get(gesture['listener'])
    if not listener or listener in (teacher,learner):
        return
    people = {teacher,learner,listener}
    if proof:=sequence.proof(pos,pos+4,scene,people):
        yield assignments(learner,notices,progress),proof,()
        command,accepts = (sequence.row(pos+i,scene,1) for i in (6,7))
        if (explicit_owner(command)==teacher and LIGHT_REQUEST.match(command.words()) and bare(accepts)
                and re.fullmatch(r'(?:um[,!.][ \t]*)?okay[.!]',accepts.words(),re.I)
                and RAISES_LIGHT.match(sequence.text(pos+8) or '')
                and (tail:=sequence.proof(pos+4,pos+8,scene,people))):
            yield assignments(learner,accepts),proof+tail,()


def witnessed_safety_lessons(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if len(quotes)==1 and (row:=sequence.row(pos,scene,1)) and STOPS_PUPIL.fullmatch(row.words()):
            yield from stops_a_distracted_pupil(sequence,pos,scene,row)
        if len(quotes)==2 and (row:=sequence.row(pos,scene,2)) and REVIEWS_RULE.search(row.words()):
            yield from applies_a_safety_lesson(sequence,pos,scene,row)
