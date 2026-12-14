"""Attribute a public challenge, its rebuttal, and the resulting reprimand."""

import re

from .cast_sequence import assignments, bare
from .dialogue_actions import NAMED_NOD as CHALLENGER_NODS
from .dialogue_actions import REPORT_NAME
from .dialogue_context import compatible
from .dialogue_continuity import verified_parts
from .dialogue_explanations import FIRST_PERSON
from .dialogue_exchange import SECOND_PERSON
from .dialogue_reactions import gap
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
ASKS_WHO_IN_GROUP = re.compile(rf"[Ww]hich one of you (?:[a-z-]+ )?is (?P<name>{REPORT_NAME})[?!]+")
APPROACHES_GROUP = re.compile(
    r"(?P<subject>He|She) (?:marched|walked|strode) (?:straight )?(?:over |up )?to the "
    r"(?:civilians|crowd|group|others)\b[^.!?]{0,75}\.[ \t]*")
ASKER_REACTS = re.compile(rf"(?P<name>{REPORT_NAME}) (?:stared|frowned|glared) at (?:him|her)\.[ \t]*")
NAMES_BYSTANDER = re.compile(rf".*[—–-](?P<name>{REPORT_NAME})[—–-][.!?]?[ \t]*")
APPROACHES_BYSTANDER = re.compile(
    rf"\b(?P<name>{REPORT_NAME}) (?:remembered|realized)\.[^“”\"\r\n]{{0,120}}?"
    r"\b(?:He|She) (?:stomped|stepped|walked) (?:right )?up to (?:him|her)\b[^.!?]{0,40}\.[ \t]*$")
RELAYS_COMPLAINT = re.compile(rf"(?P<name>{REPORT_NAME}) (?:here )?(?:tells|told) me (?:that )?you\b")
ANGRY_TAG = re.compile(r"[ \t]*(?P<subject>he|she) (?:snarled|growled|snapped)\.[ \t]*")
ACKNOWLEDGES_SILENCE = re.compile(r"(?:yeah|yes|well)[,.!]",re.I)
REFUSES_TO_ANSWER = re.compile(
    r"The [a-z ]{3,25} (?:swallowed|went quiet|hesitated)\b[^“”\"\r\n]{0,210}"
    r"\bshook (?:his|her) head\.[ \t]*")
CONTINUES_THE_MARCH = re.compile(r"\bkeep (?:marching|moving|walking)!",re.I)
PRONOUN_SAID = re.compile(r"[ \t]*(?P<subject>he|she) said\.[ \t]*")
CATCHES_BREATH = re.compile(
    rf"(?:^|[.!?][ \t]+)(?P<name>{REPORT_NAME}) was (?:still )?(?:hyperventilating|out of breath|panting)\.[ \t]*$")
BREATHLESS_TAG = re.compile(r"[ \t]*(?P<subject>he|she) (?:gasped|panted),[ \t]*")
CALMS_THE_GROUP = re.compile(r"\bcalm (?:down,?[ \t]+everyone|everyone[ \t]+down)\b",re.I)
NERVOUS_LAUGH = re.compile(
    rf"(?P<name>{REPORT_NAME}) (?:swallowed|winced|flinched)\.[ \t]+Then (?P<subject>he|she) "
    r"(?:laughed|chuckled) nervously\.[ \t]*")
OFFERS_ITEM = re.compile(r"\b(?:you can (?:have|take) it|you have it|all yours)\b",re.I)
DESPONDENT_ACTOR = re.compile(rf"All (?P<name>{REPORT_NAME}) could do was (?:stand|sit|stare)\b")
DECIDES_TO_SPEAK = re.compile(
    r"Then (?:a|an) (?:great |new )?idea struck (?:him|her), and (?:slowly )?(?:he|she) began to smile\.[ \t]*")
FOUND_LOCATION = re.compile(r"\bwe (?:found|located) the (?:[a-z-]+[ \t]+){0,4}(?:lair|cave|entrance)\b",re.I)
CONFIRMS_DISCOVERY = re.compile(r"(?:you have|you did|you found it)\?",re.I)
LOCATES_DISCOVERY = re.compile(r"\b(?:in|down|through|inside) (?:this|that|the) (?:cave|passage|entrance)\b",re.I)
GETS_LISTENERS_ATTENTION = re.compile(
    r"Now (?P<subject>he|she) (?:got|had|caught) (?P<listener>[a-zA-Z -]{2,45})[’\x27]s attention\.")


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


SPAR_PROMISE = re.compile(r'\bI promised you a spar\b', re.I)
REFUSES_SPAR = re.compile(r'(?:not today|not this time)[.!]', re.I)
SHAKES_OFF_SPAR = re.compile(
    rf'[ \t]+(?P<name>{REPORT_NAME}) (?:pursed (?:his|her) lips|sighed)\. '
    r'(?:Then )?(?:shook|Shook) (?:his|her) head\.[ \t]*')
NAMED_SURPRISE = re.compile(rf'(?P<name>{REPORT_NAME}) (?:blinked|stared)\.[ \t]*')
SURPRISED_QUESTION = re.compile(r'what\?', re.I)
DECLARES_NO_FIGHT = re.compile(r'\b(?:no longer|not) interested in fighting\b', re.I)

CHALLENGES_DEPARTURE = re.compile(r"\bI think I can beat you[,.!]", re.I)
STOPS_IN_PLACE = re.compile(rf'(?P<name>{REPORT_NAME}) (?:went very still|stopped short)\.[ \t]*')
TURNS_BACK = re.compile(r'(?:He|She) frowned\. (?:He|She) turned, eyes narrowed\.', re.I)
QUESTIONS_BOAST = re.compile(r'(?:do you|you think so)[.?]', re.I)
CAUGHT_UNPREPARED = re.compile(
    rf'(?:Honestly, )?(?P<name>{REPORT_NAME}) hadn[’\x27]t thought that would work\.'
    rf'[^“”"\r\n]{{0,150}}\bwhen (?P<other>{REPORT_NAME}) turned (?:he|she) was caught\b')
FINDS_REPLY = re.compile(r'\b(?:He|She) ended up saying[—–][ \t]*$')
AFFIRMS = re.compile(r"(?:[.…]+|(?:uh|um)[,.!][ \t]+)?yes[.!]", re.I)

DRAWS_ATTENTION = re.compile(
    rf'(?P<name>{REPORT_NAME}) frowned\. (?P<challenger>{REPORT_NAME}) had (?:his|her) attention\.')
RECOGNIZES_BOAST = re.compile(r"\bnot an empty boast\b", re.I)
BELIEVES_BOAST = re.compile(r'you (?:truly|really) believe that[.!]', re.I)
CONSIDERS_OPPONENT = re.compile(rf'(?P<name>{REPORT_NAME}) considered (?:him|her)\.')
SAW_THE_CONTEST = re.compile(r'you saw my (?:battle|fight|duel)\b', re.I)
CONFIRMS_SEEING = re.compile(r'I did[.!]', re.I)
ASKS_ABOUT_FEAR = re.compile(r'and you[.… ]*are not afraid of me[.?!]', re.I)
INTERESTED_IN_OPPONENT = re.compile(
    rf'[ \t]*(?:Suddenly )?(?:he|she) was (?:very )?interested in (?P<name>{REPORT_NAME})\.[ \t]*')
CONSIDERS_DENIAL = re.compile(
    rf'(?P<name>{REPORT_NAME}) was going to say [‘\x27]No,?[’\x27],? but (?:he|she) paused\.')
THINKS_OF_EXAMPLE = re.compile(rf'\bwhat might (?P<name>{REPORT_NAME}) say\?[ \t]*$')
SHRUGS_OFF_FEAR = re.compile(r"(?:what[’\x27]s|what is) there to be afraid of\?", re.I)
SHRUG_WITHOUT_NAME = re.compile(r'(?:He|She) shrugged\.[ \t]*')


def declined_spar(sequence, pos, scene, surprise):
    refusal, explanation = (sequence.row(pos + offset, scene, 2) for offset in (-1, 1))
    if (not refusal or not explanation or not SPAR_PROMISE.search(refusal.words(0))
            or not REFUSES_SPAR.fullmatch(refusal.words()) or not DECLARES_NO_FIGHT.search(explanation.words())
            or surprise.after.strip() or explanation.quotes[0].get('basis') != 'explicit_reporting_clause'):
        return
    left, right = refusal.parts
    duelist = person(sequence, scene, SHAKES_OFF_SPAR.fullmatch(refusal.text, left['end'], right['start']))
    opponent = person(sequence, scene, NAMED_SURPRISE.fullmatch(surprise.before))
    if (duelist and opponent and duelist != opponent and sequence.owner(explanation) == duelist
            and (proof := sequence.proof(pos - 1, pos + 1, scene, {duelist, opponent}))):
        yield [*assignments(duelist, refusal), *assignments(opponent, surprise)], proof, set()


def interrupted_departure(sequence, pos, scene, challenge):
    if challenge.quotes[0].get('basis') != 'explicit_reporting_clause':
        return
    challenger = sequence.owner(challenge)
    opponent = person(sequence, scene, STOPS_IN_PLACE.fullmatch(sequence.text(pos + 1) or ''))
    counter, answer = (sequence.row(pos + offset, scene, 1) for offset in (3, 5))
    reflection = CAUGHT_UNPREPARED.match(sequence.text(pos + 4) or '')
    if (challenger and opponent and opponent != challenger and TURNS_BACK.match(sequence.text(pos + 2) or '')
            and bare(counter) and QUESTIONS_BOAST.fullmatch(counter.words()) and answer and not answer.after.strip()
            and FINDS_REPLY.search(answer.before) and AFFIRMS.fullmatch(answer.words())
            and person(sequence, scene, reflection) == challenger
            and person(sequence, scene, {'name': reflection['other']}) == opponent
            and (proof := sequence.proof(pos, pos + 5, scene, {challenger, opponent}))):
        yield [*assignments(opponent, counter), *assignments(challenger, answer)], proof, set()


def questions_challenger(sequence, pos, scene, boast):
    attention = DRAWS_ATTENTION.search(sequence.text(pos - 1) or '')
    listener = person(sequence, scene, attention)
    if (not listener or not BELIEVES_BOAST.fullmatch(boast.words()) or sequence.owner(boast) != listener
            or boast.quotes[0].get('basis') != 'explicit_reporting_clause'):
        return
    opponent = person(sequence, scene, {'name': attention['challenger']})
    agreement, asks, confirms, fear, answers = (
        sequence.row(pos + offset, scene, 1) for offset in (1, 2, 3, 4, 6))
    reconsideration = sequence.text(pos + 5) or ''
    if (not opponent or opponent == listener or not bare(agreement) or not AFFIRMS.fullmatch(agreement.words())
            or not asks or person(sequence, scene, CONSIDERS_OPPONENT.match(asks.before)) != listener
            or not SAW_THE_CONTEST.match(asks.words()) or not bare(confirms)
            or not CONFIRMS_SEEING.fullmatch(confirms.words()) or not fear or fear.before.strip()
            or not ASKS_ABOUT_FEAR.fullmatch(fear.words())
            or person(sequence, scene, INTERESTED_IN_OPPONENT.fullmatch(fear.after)) != opponent
            or person(sequence, scene, CONSIDERS_DENIAL.match(reconsideration)) != opponent
            or not answers or not SHRUG_WITHOUT_NAME.fullmatch(answers.before)
            or not SHRUGS_OFF_FEAR.fullmatch(answers.words())):
        return
    reference = person(sequence, scene, THINKS_OF_EXAMPLE.search(reconsideration))
    if proof := sequence.proof(pos - 1, pos + 6, scene, {listener, opponent, reference} - {None}):
        yield [*assignments(listener, asks, fear), *assignments(opponent, agreement, confirms, answers)], proof, set()


def witnessed_spar_challenges(sequence):
    """Resolve speech when a refused spar is reopened by a direct challenge."""
    for pos, quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if len(quotes) == 1 and (row := sequence.row(pos, scene, 1)):
            if SURPRISED_QUESTION.fullmatch(row.words()):
                yield from declined_spar(sequence, pos, scene, row)
            elif CHALLENGES_DEPARTURE.search(row.words()):
                yield from interrupted_departure(sequence, pos, scene, row)
        elif len(quotes) == 2 and (row := sequence.row(pos, scene, 2)) and RECOGNIZES_BOAST.search(row.words(0)):
            yield from questions_challenger(sequence, pos, scene, row)


def confronts_a_bystander(sequence, pos, scene, query):
    addressed = ASKS_WHO_IN_GROUP.fullmatch(query.words())
    confirms = APPROACHES_GROUP.fullmatch(query.before)
    if not addressed or not confirms or query.after.strip():
        return
    opening,names_bystander,complaint,response = (
        sequence.row(pos+i,scene,n) for i,n in ((-4,1),(-3,2),(2,2),(3,2)))
    if not opening or not names_bystander or not bare(complaint) or not response or response.after.strip():
        return
    source = NAMES_BYSTANDER.fullmatch(names_bystander.words())
    witness = names_bystander.quotes[0]
    named = ASKER_REACTS.fullmatch(opening.before)
    approach = APPROACHES_BYSTANDER.search(sequence.text(pos+1) or '')
    role = person(sequence,scene,named)
    messenger = person(sequence,scene,RELAYS_COMPLAINT.match(complaint.words(0)))
    tags = [ANGRY_TAG.fullmatch(gap(complaint)),PRONOUN_SAID.fullmatch(gap(response))]
    if (not role or not messenger or role==messenger or messenger!=witness['speaker']
            or witness.get('basis')!='explicit_reporting_clause' or not source or source['name']!=addressed['name']
            or not approach or person(sequence,scene,approach)!=role
            or not SECOND_PERSON.search(complaint.words())
            or not ACKNOWLEDGES_SILENCE.fullmatch(response.words(0))
            or not REFUSES_TO_ANSWER.fullmatch(response.before) or not CONTINUES_THE_MARCH.search(response.words())
            or not all(tag and compatible(sequence.roles[role],tag['subject'].casefold()) for tag in [confirms,*tags])):
        return
    if proof:=sequence.proof(pos-4,pos+3,scene,{role,messenger}):
        yield [*assignments(role,query,response),(complaint.quotes[1],role)],proof,()


def conflicting_reported_pronoun(sequence, pos, scene, role, pronoun):
    """Protect an earlier named speech tag followed directly by He or She."""
    for index in range(max(0,pos-4),pos):
        prior = sequence.row(index,scene,1)
        if (not prior or prior.quotes[0]['speaker']!=role
                or prior.quotes[0].get('basis')!='explicit_reporting_clause'):
            continue
        for start,end,subject in sequence.subjects(index,scene):
            if subject!=role or start<prior.parts[0]['end']:
                continue
            left,right = prior.text[prior.parts[0]['end']:start],prior.text[end:]
            if not left.strip():
                report = re.match(r'[ \t]+(?:said|asked|replied|answered)\.[ \t]+(?P<pronoun>He|She)\b',right)
            elif re.fullmatch(r'[ \t]*(?:said|asked|replied|answered)[ \t]+',left):
                report = re.match(r'\.[ \t]+(?P<pronoun>He|She)\b',right)
            else:
                continue
            if report and report['pronoun'].casefold()!=pronoun:
                return True
    return False


def catches_breath_before_a_command(sequence, pos, scene, row, *, include_opening=False):
    if row.before.strip() or not (tag:=BREATHLESS_TAG.fullmatch(gap(row))):
        return
    # A speaker restarting their own phrase across a comma-bound report
    # need not be giving a particular instruction.
    restart = (sequence.revision>=463 and not row.after.strip()
               and re.fullmatch(r"[^\W\d_]+(?: [^\W\d_]+){0,2},",row.words(0))
               and row.words().casefold().startswith(row.words(0).casefold()+' '))
    order = CALMS_THE_GROUP.search(row.words())
    if not restart and not order:
        return
    role = person(sequence,scene,CATCHES_BREATH.search(sequence.text(pos-1) or ''))
    if (role and compatible(sequence.roles[role],tag['subject'].casefold())
            and (proof:=sequence.proof(pos-1,pos,scene,{role}))):
        opening = include_opening and not conflicting_reported_pronoun(sequence,pos,scene,role,tag['subject'])
        if not opening and not order:
            return
        yield (assignments(role,row) if opening else [(row.quotes[1],role)]),proof,()


def laughs_before_offering_item(sequence, pos, scene, row):
    reaction = NERVOUS_LAUGH.fullmatch(row.before)
    role = person(sequence,scene,reaction)
    if (role and not row.after.strip() and OFFERS_ITEM.search(row.words())
            and compatible(sequence.roles[role],reaction['subject'])
            and (proof:=sequence.proof(pos,pos,scene,{role}))):
        yield assignments(role,row),proof,()


def reveals_a_location_after_deliberating(sequence, pos, scene, row):
    if row.after.strip() or not DECIDES_TO_SPEAK.fullmatch(row.before) or not FOUND_LOCATION.search(row.words()):
        return
    tag = PRONOUN_SAID.fullmatch(gap(row))
    role = person(sequence,scene,DESPONDENT_ACTOR.match(sequence.text(pos-1) or ''))
    reaction,followup = (sequence.row(pos+i,scene,n) for i,n in ((1,1),(3,2)))
    attention = GETS_LISTENERS_ATTENTION.fullmatch(sequence.text(pos+2) or '')
    if (not role or not tag or not compatible(sequence.roles[role],tag['subject'].casefold())
            or not bare(reaction) or not CONFIRMS_DISCOVERY.fullmatch(reaction.words()) or not followup
            or followup.quotes[0]['speaker']!=role or followup.quotes[0].get('basis')!='explicit_reporting_clause'
            or not LOCATES_DISCOVERY.search(followup.words(0))
            or not attention or attention['subject']!=tag['subject'].casefold()):
        return
    listeners = {owner for start,end,owner in sequence.subjects(pos+2,scene)
                 if (start,end)==attention.span('listener')}
    if role not in listeners and (proof:=sequence.proof(pos-1,pos+3,scene,{role,*listeners})):
        yield assignments(role,row),proof,()


def witnessed_group_orders(sequence, *, include_opening=False):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if row:=sequence.row(pos,scene,1):
            yield from confronts_a_bystander(sequence,pos,scene,row)
            yield from laughs_before_offering_item(sequence,pos,scene,row)
        elif row:=sequence.row(pos,scene,2):
            yield from catches_breath_before_a_command(sequence,pos,scene,row,include_opening=include_opening)
            yield from reveals_a_location_after_deliberating(sequence,pos,scene,row)


TAKES_VICTORY_LAP = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:was loving it; he |grinned[.,][ \t]+(?:he |then )?)'
    r'took (?:a little |a )victory lap\.')
CALLS_NEXT_CHALLENGER = re.compile(r"(?:who(?:['’]s| is) next|any other challenger)[!?]", re.I)
ROARS_AND_BEATS_CHEST = re.compile(
    r'[ \t]*(?:He|She) (?:roared|bellowed|shouted)\.[ \t]+'
    r'(?:He|She) (?:even )?beat (?:his|her) chest\.[ \t]*')
BOASTS_HE_CAN_WIN = re.compile(r'\bI could beat (?:any|every)\b', re.I)
PUBLIC_CHALLENGE_VOICE = re.compile(
    r'[ \t]*said (?P<label>a (?:deep|low|clear|quiet))(?:, [a-z-]+)? voice\.[ \t]*')
CHALLENGE_FROM_CROWD = re.compile(
    rf"\bthose words had (?:hardly|just) left (?P<name>{REPORT_NAME})[’\x27]s mouth\b"
    r'[^.!?]{3,180}\b(?:other side|edge|back) of the crowd\b')
STEPS_OUT_FROM_CROWD = re.compile(
    r'A (?:man|woman|figure) (?:strode|stepped|walked) (?:in |forward )?from the (?:edge|back|side) of the crowd\.')
IDENTITY_LEVEL = re.compile(r'(?:Essence )?Level [0-9]+')
TAKES_POSITION = re.compile(
    rf'(?P<name>{REPORT_NAME})[—– ](?:leapt|stepped|walked|strode)(?:[—–]and landed| into| onto)'
    r'[^.!?]{3,70}\b(?:ring|arena)\.')
ADDRESSES_CHAMPION = re.compile(
    rf'Then (?:he|she) (?:leveled (?:his|her) eyes at|looked at|faced) (?P<name>{REPORT_NAME})\.[ \t]+'
    r'And spoke\.')
DECLARES_NEXT = re.compile(r"I(?:['’]m| am) next[.!]", re.I)

ARENA_SECTION = re.compile(r'[0-9]+\.[ \t]+[A-Z][^.!?\r\n]{3,90}')
RECOGNIZES_CHALLENGER = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})\.')


def arena_surname_confirmation(sequence, pos, full_name, challenger, opponent):
    """Confirm a separate stored surname role when the same opponent names the entrant."""
    if ' ' not in full_name or not ARENA_SECTION.fullmatch(sequence.text(pos + 11) or ''):
        return None
    group = sequence.turns.get(pos + 12, ())
    if len(group) != 2:
        return None
    next_scene = group[0]['scene']
    greeting = sequence.row(pos + 12, next_scene, 2)
    nod = CHALLENGER_NODS.match(sequence.text(pos + 14) or '')
    surname = full_name.rsplit(' ', 1)[-1]
    if (not greeting or greeting.words(0).rstrip(',.!') != full_name
            or person(sequence, next_scene, RECOGNIZES_CHALLENGER.match(gap(greeting))) != opponent
            or not nod or nod['name'] != surname or sequence.turns.get(pos + 13)):
        return None
    short_role = person(sequence, next_scene, nod)
    if short_role and short_role not in (challenger, opponent):
        proof = sequence.proof(pos + 12, pos + 14, next_scene, {challenger, short_role, opponent})
        if proof:
            return short_role, verified_parts(sequence.blocks[pos + 11:pos + 12]) + proof


def calls_for_next_challenger(sequence, pos, scene, call):
    champion = person(sequence, scene, TAKES_VICTORY_LAP.fullmatch(sequence.text(pos - 1) or ''))
    second_start = call.words().partition('?')[0] + '?'
    if (not champion or call.before.strip() or call.after.strip()
            or not CALLS_NEXT_CHALLENGER.fullmatch(second_start)
            or not ROARS_AND_BEATS_CHEST.fullmatch(gap(call))
            or not BOASTS_HE_CAN_WIN.search(call.words())):
        return
    if proof := sequence.proof(pos - 1, pos, scene, {champion}):
        yield assignments(champion, call), proof, ()


def challenger_emerges_from_crowd(sequence, pos, scene, reply, *, announces_next=False):
    origin = CHALLENGE_FROM_CROWD.search(sequence.text(pos - 2) or '')
    opponent = person(sequence, scene, origin)
    enters = sequence.text(pos + 3) or ''
    identity = sequence.text(pos + 4) or ''
    name = TAKES_POSITION.fullmatch(sequence.text(pos + 8) or '')
    addresses = ADDRESSES_CHAMPION.fullmatch(sequence.text(pos + 9) or '')
    declaration = sequence.row(pos + 10, scene, 1)
    if (not opponent or not STEPS_OUT_FROM_CROWD.match(enters) or not name
            or not IDENTITY_LEVEL.fullmatch(sequence.text(pos + 5) or '')
            or person(sequence, scene, addresses) != opponent
            or not bare(declaration) or not DECLARES_NEXT.fullmatch(declaration.words())
            or any(sequence.turns.get(p) for p in range(pos + 1, pos + 10))):
        return
    challenger = person(sequence, scene, {'name': identity})
    if (not challenger or challenger == opponent
            or name['name'] not in {identity, identity.split()[0], identity.split()[-1]}):
        return
    fragment, = reply.quotes
    current = sequence.roles.get(fragment['speaker'], {})
    voice = PUBLIC_CHALLENGE_VOICE.fullmatch(reply.after)
    participants = {opponent, challenger}
    replaceable = ()
    if current.get('label', '').casefold() == voice['label'] and current.get('scope_scene') == scene:
        participants.add(fragment['speaker'])
        replaceable = {fragment['id']}
    if proof := sequence.proof(pos - 2, pos + 10, scene, participants,
                               nonparticipants={'someone'}):
        canonical = arena_surname_confirmation(sequence, pos, identity, challenger, opponent)
        if canonical:
            challenger, confirmation = canonical
            proof.extend(confirmation)
        yield assignments(challenger, reply), proof, replaceable
        if announces_next:
            yield assignments(challenger, declaration), proof, ()


def witnessed_arena_challenges(sequence, *, announces_next=False):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 2:
            row = sequence.row(pos, scene, 2)
            if row and CALLS_NEXT_CHALLENGER.fullmatch(row.words(0)):
                yield from calls_for_next_challenger(sequence, pos, scene, row)
        elif len(group) == 1:
            row = sequence.row(pos, scene, 1)
            if row and not row.before.strip() and COUNTERS.fullmatch(row.words()) and PUBLIC_CHALLENGE_VOICE.fullmatch(row.after):
                yield from challenger_emerges_from_crowd(sequence, pos, scene, row, announces_next=announces_next)
