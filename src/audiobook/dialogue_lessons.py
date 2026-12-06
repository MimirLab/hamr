"""Attribute questions and answers through a witnessed lesson."""

import re

from .cast_sequence import assignments, bare
from .dialogue_context import compatible
from .dialogue_identity import PERSON_TOKEN
from .dialogue_reactions import gap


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
