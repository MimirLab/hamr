"""Keep speaking companions through a witnessed action or change in topic."""

import re

from .cast_conversation import (ASKS_FOR_DETAILS, _decline_after, _opening_before,
                                reciprocal_reply)
from .cast_sequence import (ACKNOWLEDGMENT, AWAKE_ACKNOWLEDGMENT, DIRECTIVE, EMERGES_FROM_SLEEP, INTENT,
                            MOVES_TO_ACT, REACTS_TO_PERSON, REPORT, RISING_QUESTION, WAKING_QUESTION,
                            assignments, bare, tagged, warning_sequence)
from .core import digest
from .dialogue_actions import REPORT_NAME
from .dialogue_context import addressed_owners, compatible, vocative
from .dialogue_explanations import FIRST_PERSON, _source_paragraph
from .dialogue_exchange import SECOND_PERSON
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


JOINT_APPROACH = re.compile(rf'(?:^|(?<=[.!?]) )(?P<name>{REPORT_NAME}) checked (?:it|him|her) out as they got close\.$')
INSPECTION = re.compile(r'(?:\([^)]{2,36}\)|(?:Essence )?Level \d+|\[(?:Rare|Common|Uncommon|Epic)\])\s*$')
NAMED_REPORT = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:said|asked|was saying|called|shouted)\.[ \t]*')
HUMS_WHILE_WALKING = re.compile(rf'(?<=\. )(?P<name>{REPORT_NAME}) hummed(?: [a-z]+ly)?\.$')
ENCOUNTER = re.compile(rf'(?:Instantly, )?(?P<name>{REPORT_NAME}) (?:drew|raised|readied) (?:his|her) [\w -]{{2,24}}\.[ \t]*')
TAUNT_LAUGH = re.compile(rf'(?P<name>{REPORT_NAME}) (?:cackled|guffawed|sneered)\.[ \t]*')
LICKS_LIPS = re.compile(r'(?P<actor>He|She) licked (?:his|her) lips\.[ \t]*')
SWEEPS_ARMS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) swept (?:his|her) arms? (?:over|across|around) [^.!?]{{3,100}}\.[ \t]*')
PURSING_REPORT = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME}), lips pursed\.[ \t]*')
REACTION_ASIDE = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME}), grinning [^.!?]{{2,65}}\.[ \t]*')
SHOWS_TOKEN = re.compile(r'[ \t]*(?:He|She) (?:ripped open|opened|undid) [^.!?]{4,65} and showed [^.!?]{3,75}\.[ \t]*')
WATCHING = re.compile(r'\b(?:boss|master|captain|commander) is watching[.!]',re.I)


def plans_action(sequence,pos,scene,question):
    asker = sequence.owner(question)
    reply,echo,acts = (sequence.row(pos+i,scene,1) for i in range(1,4))
    if (not asker or question.quotes[0].get('basis')!='explicit_reporting_clause'
            or not question.words().endswith('?') or not reply or reply.before.strip()
            or not (report:=tagged(reply)) or not INTENT.match(reply.words())
            or not bare(echo) or not RISING_QUESTION.fullmatch(echo.words())
            or not acts or acts.after.strip() or not (move:=MOVES_TO_ACT.fullmatch(acts.before))
            or move['actor'].casefold()!=report['actor'].casefold() or not DIRECTIVE.match(acts.words())):
        return
    for anchor in range(pos-2,max(-1,pos-13),-1):
        if sequence.turns.get(anchor):
            return
        text = sequence.text(anchor) or ''
        if match:=JOINT_APPROACH.search(text):
            actor = person(sequence,scene,match)
            seen_inspection = any(INSPECTION.search(sequence.text(i) or '') for i in range(anchor+1,pos))
            if (actor and actor!=asker and seen_inspection and compatible(sequence.roles[actor],report['actor'].casefold())
                    and (proof:=sequence.proof(anchor,pos+3,scene,{asker,actor}))):
                yield [*assignments(actor,reply,acts),*assignments(asker,echo)],proof,()
            return


def reacts_to_return(sequence,pos,scene,line):
    answer,react = (sequence.row(pos+i,scene,1) for i in (1,2))
    stage = sequence.text(pos-1) or ''
    if (line.before.strip() or line.after.strip() or not FIRST_PERSON.search(line.words(0))
            or not SECOND_PERSON.search(line.words()) or not (tag:=tagged(line))
            or not bare(answer) or not ACKNOWLEDGMENT.fullmatch(answer.words())
            or not bare(react) or not FIRST_PERSON.search(react.words()) or not SECOND_PERSON.search(react.words())):
        return
    observers = {role for _,end,role in sequence.subjects(pos-1,scene) if REACTS_TO_PERSON.match(stage,end)}
    if len(observers)!=1:
        return
    observer, = observers
    if not compatible(sequence.roles[observer],tag['actor'].casefold()):
        return
    for anchor in range(pos-2,max(-1,pos-14),-1):
        if not sequence.turns.get(anchor):
            continue
        earlier = sequence.row(anchor,scene,1)
        if earlier and observer==person(sequence,scene,NAMED_REPORT.fullmatch(earlier.after)):
            listener = vocative(earlier.words().rstrip('—–'),sequence.names(scene))
            if listener and listener!=observer and (proof:=sequence.proof(anchor,pos+2,scene,{observer,listener})):
                yield [*assignments(observer,line,react),*assignments(listener,answer)],proof,()
        return


def talks_while_walking(sequence,pos,scene):
    companion = person(sequence,scene,HUMS_WHILE_WALKING.search(sequence.text(pos-1) or ''))
    answer,remark,offer = (sequence.row(pos+i,scene,1) for i in (4,5,6))
    response = sequence.row(pos+21,scene,1)
    if not companion or not answer or not remark or not offer or not response:
        return
    guide = person(sequence,scene,ENCOUNTER.fullmatch(response.before))
    if (not guide or guide==companion or not DIRECTIVE.match(response.words())
            or not (speakers:=reciprocal_reply(answer,remark,offer))
            or not compatible(sequence.roles[companion],speakers[0]) or not compatible(sequence.roles[guide],speakers[1])
            or not (proof:=sequence.proof(pos-1,pos+21,scene,{companion,guide}))):
        return
    groups = [sequence.turns[pos+i] for i in range(11) if sequence.turns.get(pos+i)]
    if len(groups)!=10 or groups[4]!=list(answer.quotes):
        return

    def row(group):
        return sequence.row(sequence.order[group[0]['parts'][0]['block']],scene,len(group))

    opening = _opening_before(groups,4,row,*speakers,sequence.order)
    ending = _decline_after(groups,4,row,sequence.blocks,sequence.order,speakers[0])
    if opening and opening[0]==pos and ending:
        _,request,explanation,clarification = opening
        warning_pos,decline,_ = ending
        yield [*((q,companion) for q in (*request,*clarification,*decline)),
               *((q,guide) for q in explanation),*assignments(companion,remark),
               *assignments(guide,answer,offer)],proof,()
        for turns,_,replaceable in warning_sequence(sequence,warning_pos,scene,witnessed_pair=(companion,guide)):
            yield turns,proof,replaceable


def continues_taunt(sequence,pos,scene,line):
    reply = sequence.row(pos+1,scene,1)
    resumes = sequence.row(pos+3,scene,2)
    if (not reply or not resumes or not LICKS_LIPS.fullmatch(reply.before)
            or not all(SECOND_PERSON.search(row.words()) for row in (line,reply,resumes))
            or not resumes.words().endswith('?')):
        return
    speaker = person(sequence,scene,TAUNT_LAUGH.fullmatch(line.before))
    a,b = resumes.parts
    if (speaker and speaker==person(sequence,scene,SWEEPS_ARMS.fullmatch(resumes.text,a['end'],b['start']))
            and (proof:=sequence.proof(pos,pos+3,scene,{speaker}))):
        yield assignments(speaker,line,reply,resumes),proof,()


def continues_challenge(sequence,pos,scene,line):
    first,second,*last = line.parts
    report = (REACTION_ASIDE if last else PURSING_REPORT).fullmatch(line.text,first['end'],second['start'])
    speaker = person(sequence,scene,report)
    if (not speaker or speaker!=line.quotes[0]['speaker']
            or line.quotes[0].get('basis')!='explicit_reporting_clause'
            or not FIRST_PERSON.search(line.words(0)) and not FIRST_PERSON.search(line.words(1))):
        return
    if last:
        if (not line.words(1).endswith(('—','–')) or not SHOWS_TOKEN.fullmatch(line.text,second['end'],last[0]['start'])
                or not WATCHING.search(line.words(2))):
            return
    elif not line.words(1).endswith('?'):
        return
    if proof:=sequence.proof(pos,pos,scene,{speaker}):
        yield assignments(speaker,line),proof,()


def witnessed_companions(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if (line:=sequence.row(pos,scene,1)):
            if line.words().endswith('?'):
                yield from plans_action(sequence,pos,scene,line)
            elif TAUNT_LAUGH.fullmatch(line.before):
                yield from continues_taunt(sequence,pos,scene,line)
        elif (line:=sequence.row(pos,scene,2)):
            if ASKS_FOR_DETAILS.match(line.words(0)):
                yield from talks_while_walking(sequence,pos,scene)
            else:
                yield from reacts_to_return(sequence,pos,scene,line)
                yield from continues_challenge(sequence,pos,scene,line)
        elif (line:=sequence.row(pos,scene,3)):
            yield from continues_challenge(sequence,pos,scene,line)



PROMISES_CAUTION = re.compile(
    rf'(?:Still,[ \t]+)?(?P<name>{REPORT_NAME}) told (?P<partner>{REPORT_NAME}) (?:he|she) would be careful\.')
SUPPORT_DIFFICULTY = re.compile(r'\bmakes it harder for us to (?:support|heal|help) you\b',re.I)
CONTINUES_HEALING = re.compile(
    r'[ \t]+she said\.[ \t]+She was still (?:holding him and )?(?:healing|treating) him\.')
DISTANCE_PROBLEM = re.compile(r"we (?:can[’\x27]t|cannot) get close\b.*\b(?:heal|treat|help) you\b",re.I)
OFFERS_BACKUP = re.compile(r'let us (?:back you up|help you)[,.!]',re.I)
WORK_TOGETHER = re.compile(r'\bwe work (?:closer )?together\b',re.I)
EARNEST_REPORT = re.compile(r'[ \t]+she said(?: earnestly)?\.[ \t]*')
ACCEPTS_HELP = re.compile(r'(?:sure|okay|all right)[,.!]',re.I)
ACCEPTANCE_REPORT = re.compile(r'[ \t]+he said\.[ \t]*')
THEORIST = re.compile(rf'(?P<name>{REPORT_NAME})(?:,[ \t]+as always,)? had (?:a few |some |two )?theories\.')
FIRST_THEORY = re.compile(r'\bThe first was that\b')
SECOND_THEORY = re.compile(r'The second[—–:][ \t]*')
COUNTS_THEORIES = re.compile(r'[ \t]+she said, holding up (?:a|another|two) fingers?\.[ \t]*')


def asks_to_work_together(sequence,pos,scene,row):
    promise = PROMISES_CAUTION.match(sequence.text(pos-1) or '')
    listener = person(sequence,scene,promise)
    if not listener or not CONTINUES_HEALING.match(row.after):
        return
    helpers = addressed_owners(promise['partner'],sequence.names(scene))
    if len(helpers)!=1 or listener in helpers:
        return
    helper, = helpers
    reason,offer,accepts = (sequence.row(pos+i,scene,count) for i,count in ((1,1),(2,2),(3,1)))
    if (not bare(reason) or not offer or not accepts or offer.before.strip() or offer.after.strip()
            or not DISTANCE_PROBLEM.match(reason.words()) or not OFFERS_BACKUP.fullmatch(offer.words(0))
            or not WORK_TOGETHER.search(offer.words()) or not ACCEPTS_HELP.fullmatch(accepts.words())
            or accepts.before.strip() or not ACCEPTANCE_REPORT.fullmatch(accepts.after)):
        return
    first,second = offer.parts
    if EARNEST_REPORT.fullmatch(offer.text,first['end'],second['start']):
        if proof:=sequence.proof(pos-1,pos+3,scene,{helper,listener}):
            yield assignments(helper,row,reason,offer)+assignments(listener,accepts),proof,()


def gives_second_theory(sequence,pos,scene,row):
    previous = sequence.text(pos-1) or ''
    theory = THEORIST.search(previous)
    thinker = person(sequence,scene,theory)
    first,second = row.parts
    if (thinker and FIRST_THEORY.search(previous,theory.end())
            and COUNTS_THEORIES.fullmatch(row.text,first['end'],second['start'])
            and not row.after.strip()
            and (proof:=sequence.proof(pos-1,pos,scene,{thinker}))):
        yield assignments(thinker,row),proof,()


def witnessed_companion_explanations(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if len(quotes)==1 and (row:=sequence.row(pos,scene,1)) and SUPPORT_DIFFICULTY.search(row.words()):
            yield from asks_to_work_together(sequence,pos,scene,row)
        if len(quotes)==2 and (row:=sequence.row(pos,scene,2)) and SECOND_THEORY.fullmatch(row.before):
            yield from gives_second_theory(sequence,pos,scene,row)


GIVES_AWAY_SURPRISE = re.compile(
    rf"\b(?P<name>{REPORT_NAME}) blew (?:his|her|their) cover by (?:coming|walking|running) up to "
    r"(?:him|her) and saying,[ \t]*$")
TELLS_THE_PLAN = re.compile(r"\b[A-Z][\w’-]+ wants me to distract you\b")
REVEALED_BY_LOST_ILLUSION = re.compile(
    rf"\b(?:there was|revealed) (?P<name>{REPORT_NAME}) looking (?:grumpy|annoyed|disappointed)\.")
RECOVERS_COMPOSURE = re.compile(r"(?P<subject>He|She) quickly recovered\.")
ANNOUNCES_BREAKTHROUGH = re.compile(r"I (?:broke through|did it) too[.!]",re.I)
SHOWS_PROOF = re.compile(
    r"[ \t]*(?P<subject>he|she) said, (?:grinning|smiling)\.[ \t]+(?:He|She) "
    r"(?:tossed|held|lifted|showed|raised) [^.!?]{6,70}\bas proof\.[ \t]*")
HEARS_A_FAVORITE = re.compile(
    rf"(?P<name>{REPORT_NAME}) had zoned out up until then; (?P<subject>he|she) was too busy "
    r"(?:staring at|watching|looking at) [^.!?]{3,65}\.[ \t]+Then (?P=subject) heard the word "
    r"['‘](?P<term>[a-z-]+),?['’],?[ \t]+gasped, and (?:instantly )?snapped back\.[ \t]*")
EXPRESSES_A_FAVORITE = re.compile(r"I love (?P<term>[a-z-]+)!",re.I)
THINKS_IT_OVER = re.compile(r"(?:ah+h*|oh+h*)[.!][ \t]+(?:hm+|hmm+)[.!]",re.I)
PAUSES = re.compile(rf"[ \t]*(?P<name>{REPORT_NAME}) paused\.[ \t]*")
OFFERS_A_COMPROMISE = re.compile(r"hey,?[ \t]+how about this\?",re.I)
AGREES_TO_COMPROMISE = re.compile(r"(?:sure|okay|all right)[.!][ \t]+that works\.",re.I)
BRAGS_WHILE_RIDING = re.compile(
    rf"(?P<name>{REPORT_NAME}), meanwhile, was eating it up\.[ \t]+(?:He|She) waved cheerfully\.[ \t]*")
CLAIMS_MOUNT = re.compile(r"\bclaimed (?:him|her) as my loyal mount\b",re.I)
PULLS_DOWN_RIDER = re.compile(
    rf"(?P<name>{REPORT_NAME}) grabbed (?:him|her) by the leg and was now dangling (?:him|her) upside down "
    r"in front of (?:him|her)\.[ \t]+(?:He|She) gave (?:him|her) a dry look\.")
WARNS_A_RIDER = re.compile(r"Don[’\x27]t push it\.",re.I)
NODS_SLOWLY = re.compile(r"(?P<subject>He|She) nodded slowly\.[ \t]*")
PROTESTS_BEING_PUT_DOWN = re.compile(r"\bputting me (?:back )?down\b",re.I)
ENDS_A_RIDE = re.compile(r"\byou have lost your (?:piggyback )?riding privileges[.!]",re.I)
REGRETS_LOSS = re.compile(r"(?:…|\.{3})?(?:drat|rats)[.!]",re.I)

def reveals_a_friends_surprise(sequence,pos,scene,row):
    actor = person(sequence,scene,GIVES_AWAY_SURPRISE.search(row.before))
    if actor and not row.after.strip() and (proof:=sequence.proof(pos,pos,scene,{actor})):
        yield assignments(actor,row),proof,()


def announces_progress_after_being_revealed(sequence,pos,scene,row):
    actor = person(sequence,scene,REVEALED_BY_LOST_ILLUSION.search(sequence.text(pos-2) or ''))
    recovers,report = RECOVERS_COMPOSURE.fullmatch(sequence.text(pos-1) or ''),SHOWS_PROOF.fullmatch(row.after)
    if (actor and not row.before.strip() and recovers and report
            and recovers['subject'].casefold()==report['subject']
            and compatible(sequence.roles[actor],report['subject'])
            and (proof:=sequence.proof(pos-2,pos,scene,{actor}))):
        yield assignments(actor,row),proof,()


def reacts_to_a_favorite_subject(sequence,pos,scene,row,favorite):
    reaction = HEARS_A_FAVORITE.fullmatch(row.before)
    actor = person(sequence,scene,reaction)
    previous = sequence.row(pos-1,scene,2)
    previous_actor = sequence.speaker(previous.quotes[0]) if previous else None
    if (not actor or not previous_actor or actor==previous_actor or row.after.strip()
            or not compatible(sequence.roles[actor],reaction['subject'])
            or not re.fullmatch(re.escape(reaction['term'])+r"s?",favorite['term'],re.I)
            or not re.search(rf"\b{re.escape(favorite['term'])}\b",previous.words(),re.I)):
        return
    if len(sequence.turns[pos])==2:
        mention = sequence.turns[pos][0]
        if len(mention['parts'])!=1:
            return
        printed = mention['parts'][0]
        start,end = reaction.span('term')
        if printed['block']!=row.block.id or not printed['start']<start<end<printed['end']:
            return
    if proof:=sequence.proof(pos-1,pos,scene,{actor,previous_actor}):
        yield assignments(actor,row),proof,()


def accepts_a_compromise(sequence,pos,scene,idea):
    if not bare(idea) or not OFFERS_A_COMPROMISE.match(idea.words()):
        return
    proposer = person(sequence,scene,PAUSES.fullmatch(gap(idea)))
    plan,consent = (sequence.row(pos+i,scene,1) for i in (-1,1))
    if (not proposer or not plan or plan.quotes[0].get('basis')!='explicit_reporting_clause'
            or not bare(consent) or not AGREES_TO_COMPROMISE.fullmatch(consent.words())):
        return
    partner = sequence.speaker(plan.quotes[0])
    if partner and proposer!=partner and (proof:=sequence.proof(pos-1,pos+1,scene,{proposer,partner})):
        yield [(idea.quotes[0],proposer),*assignments(partner,consent)],proof,()


def stops_carrying_a_companion(sequence,pos,scene,warning):
    brag = sequence.row(pos-2,scene,2)
    rider = person(sequence,scene,BRAGS_WHILE_RIDING.fullmatch(brag.before)) if brag else None
    carrier = person(sequence,scene,PULLS_DOWN_RIDER.fullmatch(sequence.text(pos-1) or ''))
    protest,loss,regret = (sequence.row(pos+i,scene,1) for i in (1,2,3))
    if (not rider or not carrier or rider==carrier or not bare(warning) or not CLAIMS_MOUNT.search(brag.words())
            or not protest or protest.after.strip() or not (nod:=NODS_SLOWLY.fullmatch(protest.before))
            or not compatible(sequence.roles[rider],nod['subject'].casefold())
            or not PROTESTS_BEING_PUT_DOWN.search(protest.words()) or not bare(loss) or not ENDS_A_RIDE.search(loss.words())
            or not bare(regret) or not REGRETS_LOSS.fullmatch(regret.words())):
        return
    if proof:=sequence.proof(pos-2,pos+3,scene,{rider,carrier}):
        yield assignments(carrier,warning,loss)+assignments(rider,protest,regret),proof,()


def witnessed_reunions(sequence):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        if row:=sequence.row(pos,scene,1):
            if TELLS_THE_PLAN.search(row.words()):
                yield from reveals_a_friends_surprise(sequence,pos,scene,row)
            elif ANNOUNCES_BREAKTHROUGH.fullmatch(row.words()):
                yield from announces_progress_after_being_revealed(sequence,pos,scene,row)
            elif favorite:=EXPRESSES_A_FAVORITE.fullmatch(row.words()):
                yield from reacts_to_a_favorite_subject(sequence,pos,scene,row,favorite)
            elif WARNS_A_RIDER.fullmatch(row.words()):
                yield from stops_carrying_a_companion(sequence,pos,scene,row)
        elif (row:=sequence.row(pos,scene,2)) and THINKS_IT_OVER.fullmatch(row.words(0)):
            yield from accepts_a_compromise(sequence,pos,scene,row)
        elif len(quotes)==2 and quotes[0].get('narrative_use',{}).get('kind')=='mention':
            row = _source_paragraph((quotes[1],),scene,sequence.blocks,sequence.order,sequence.manual)
            if row and (favorite:=EXPRESSES_A_FAVORITE.fullmatch(row.words())):
                yield from reacts_to_a_favorite_subject(sequence,pos,scene,row,favorite)


GREETS_WITH_HUG = re.compile(
    rf'(?P<name>{REPORT_NAME})(?:, meanwhile,)? (?:gave (?:him|her) a (?:big |quick )?hug|hugged (?:him|her))\.')
CELEBRATES_SUCCESS = re.compile(r"you (?:did it|won|made it)[.!]", re.I)
BEAMS_WITH_EXCITEMENT = re.compile(
    r'[ \t]*(?P<speaker>He|She) beamed\.[ \t]+(?P=speaker) was (?:all |so |very )?excited\.[ \t]*')
PRAISES_THE_FEAT = re.compile(r'\byou (?:saved|rescued|won|defeated|beat)\b', re.I)
RETELLS_FIGHT = re.compile(
    rf'(?P<listener>{REPORT_NAME}) (?:asked|wanted to know)\b[^.!?]{{3,95}}, '
    rf'so (?P<name>{REPORT_NAME}) told (?:him|her)(?:[;,.][^.!?]{{6,125}})?\.')
LAUGHS_AT_ACCOUNT = re.compile(
    rf'(?:^|[.!?][ \t]+)(?P<name>{REPORT_NAME})(?:, meanwhile,)? [^.!?]{{3,100}}'
    r'\blaugh(?:ing|ed) when (?:he|she) (?:said|told|described)\b')
FROWNS_AT_LISTENER = re.compile(r'\b(?P<storyteller>He|She) frowned at (?P<listener>him|her)\.[ \t]*$')
MENTIONED_OPPONENT = re.compile(
    rf'\b(?:hitting|tripping|knocking down) (?P<name>{REPORT_NAME})\.')
ASKS_WHY_LAUGH = re.compile(r'(?:what|what is it|why are you laughing)\?', re.I)
APOLOGIZES_FOR_LAUGHING = re.compile(
    rf'[ \t]*(?:gasped|said|stammered) (?P<name>{REPORT_NAME})\.[ \t]*')


def cheered_after_hug(sequence, pos, scene, congratulations):
    supporter = person(sequence, scene, GREETS_WITH_HUG.fullmatch(sequence.text(pos - 1) or ''))
    beat = BEAMS_WITH_EXCITEMENT.fullmatch(gap(congratulations))
    if (not supporter or not beat or congratulations.before.strip() or congratulations.after.strip()
            or not compatible(sequence.roles[supporter], beat['speaker'].casefold())
            or not PRAISES_THE_FEAT.search(congratulations.words())):
        return
    if proof := sequence.proof(pos - 1, pos, scene, {supporter}):
        yield assignments(supporter, congratulations), proof, ()


def storyteller_questions_laughter(sequence, pos, scene, question):
    reaction = sequence.row(pos + 1, scene, 2)
    account = RETELLS_FIGHT.match(question.before)
    if (not reaction or not account or question.after.strip()
            or reaction.before.strip() or reaction.after.strip()
            or reaction.words(0).rstrip(',!.').casefold() != 'sorry'):
        return
    storyteller = person(sequence, scene, account)
    entertained = person(sequence, scene, LAUGHS_AT_ACCOUNT.search(question.before))
    listener = person(sequence, scene, {'name': account['listener']})
    posture = FROWNS_AT_LISTENER.search(question.before)
    if (not storyteller or not entertained or not listener or not posture
            or len({storyteller, entertained, listener}) != 3
            or entertained != person(sequence, scene, APOLOGIZES_FOR_LAUGHING.fullmatch(gap(reaction)))
            or not compatible(sequence.roles[storyteller], posture['storyteller'].casefold())
            or not compatible(sequence.roles[entertained], {'him':'he','her':'she'}[posture['listener']])):
        return
    participants = {storyteller, entertained, listener}
    if referenced := person(sequence, scene, MENTIONED_OPPONENT.search(question.before)):
        participants.add(referenced)
    if proof := sequence.proof(pos, pos + 1, scene, participants):
        yield assignments(storyteller, question), proof, ()


def witnessed_celebrations(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 2:
            row = sequence.row(pos, scene, 2)
            if row and CELEBRATES_SUCCESS.fullmatch(row.words(0)):
                yield from cheered_after_hug(sequence, pos, scene, row)
        elif len(group) == 1:
            row = sequence.row(pos, scene, 1)
            if row and ASKS_WHY_LAUGH.fullmatch(row.words()):
                yield from storyteller_questions_laughter(sequence, pos, scene, row)


CRIES_WITH_TEARS = re.compile(r'(?:wa+h+|a+h+)!', re.I)
OVERWHELMED_COMPANION = re.compile(
    rf'It was (?:just )?too much for (?:poor )?(?P<name>{REPORT_NAME})\.[ \t]+'
    r'(?P<actor>He|She) experienced\b[^“”"]{10,120}[—–](?i:(?P=actor)) went[ \t]*')
BURSTS_INTO_TEARS = re.compile(r'(?:\.[ \t]*)?And (?:promptly |immediately )?burst into tears\.[ \t]*')
HESITATES_TO_DISAGREE = re.compile(r'(?:um|uh|well)[,.!]', re.I)
NAMED_HESITATION = re.compile(
    rf'[ \t]*(?:squeaked|muttered|stammered) (?P<name>{REPORT_NAME})\.[ \t]+'
    rf'Who was (?:still )?there, and (?:still )?(?:rooting|cheering)(?: hard)? for (?P<support>{REPORT_NAME})\.[ \t]*')
DISAGREES = re.compile(r"I think you(?:[’\x27]re| are) wrong[.!]", re.I)
LOOKS_AT_DISSENTER = re.compile(
    rf'(?P<respondent>{REPORT_NAME}) paused,[ \t]+blinked,[ \t]+looked (?:down |over )?at '
    rf'(?P<name>{REPORT_NAME})\.[ \t]+(?:He|She) gave a little smile\.[ \t]*')
ANSWERS_DISSENT = re.compile(r"Then I(?:[’\x27]ll| will) be (?:pleasantly )?surprised[.!]", re.I)
NODS_AFTER_WARNING = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) nodded\.[ \t]*')
ACKNOWLEDGES_WARNING = re.compile(r'(?:un|yes|right|okay)[.!]', re.I)
WARNS_BY_NAME = re.compile(rf'(?P<name>{REPORT_NAME}),')
PRONOUN_CRIES = re.compile(r'[ \t]*(?P<actor>he|she) (?:cried|shouted)\.[ \t]*', re.I)
CALLS_SKILL = re.compile(r'(?:[A-Z][a-z-]+[ \t]+){1,4}[A-Z][a-z-]+!')
FASTER_THAN_SEEN = re.compile(
    rf'(?P<actor>He|She) moved faster than (?P<observer>{REPORT_NAME}) had ever seen (?:him|her)\.'
    rf'[ \t]+Which was (?:really )?saying something for (?P<name>{REPORT_NAME})\.')
CALLS_TO_WATCH = re.compile(r'(?:look|watch)[.!]', re.I)
FINDS_PLAYING = re.compile(rf'(?:^|(?<=[.!?])[ \t]+)(?:He|She) found (?P<name>{REPORT_NAME}) playing outside\.')
CRASHES = re.compile(rf'(?:Eventually |Then )?(?P<name>{REPORT_NAME}) ran into [^.!?]{{3,55}} and crashed\.[ \t]*$')
EXCLAIMS_AT_IMPACT = re.compile(r'(?:ow|ouch)(?:…|\.{3}|[!?])', re.I)
POPS_BACK_UP = re.compile(r'The (?:boy|girl|child) popped up a second later, eyes wide\.[ \t]*')
ASKS_FOR_ASSESSMENT = re.compile(r"so what(?:[’\x27]d| did) you think\?", re.I)
PRAISES_DEMONSTRATION = re.compile(r'(?:good job|well done|nice work)[.!]', re.I)
RUFFLES_HAIR = re.compile(
    rf'(?P<name>{REPORT_NAME}) ruffled (?:his|her) hair\.[ \t]+(?P<companion>{REPORT_NAME}) beamed\.')


def cries_after_surprise(sequence, pos, scene, cry):
    lead = OVERWHELMED_COMPANION.fullmatch(cry.before)
    actor = person(sequence, scene, lead)
    if (actor and compatible(sequence.roles[actor], lead['actor'].casefold())
            and BURSTS_INTO_TEARS.fullmatch(cry.after)
            and (proof := sequence.proof(pos, pos, scene, {actor}))):
        yield assignments(actor, cry), proof, ()


def finishes_disagreement(sequence, pos, scene, objection):
    hesitation = NAMED_HESITATION.fullmatch(gap(objection))
    actor = person(sequence, scene, hesitation)
    reply = sequence.row(pos + 1, scene, 1)
    addressing = LOOKS_AT_DISSENTER.fullmatch(reply.before) if reply else None
    if not actor or not addressing or objection.before.strip() or objection.after.strip() or reply.after.strip():
        return
    respondent = person(sequence, scene, {'name': addressing['respondent']})
    supported = person(sequence, scene, {'name': hesitation['support']})
    if (respondent and respondent != actor and person(sequence, scene, addressing) == actor
            and ANSWERS_DISSENT.fullmatch(reply.words())
            and (proof := sequence.proof(pos, pos + 1, scene, {actor, respondent, supported} - {None}))):
        yield [(objection.quotes[-1], actor)], proof, ()


def nods_to_a_warning(sequence, pos, scene, acknowledgment):
    warning, strike = sequence.row(pos - 1, scene, 1), sequence.row(pos + 1, scene, 2)
    warner = explicit_owner(warning)
    listener = person(sequence, scene, NODS_AFTER_WARNING.fullmatch(acknowledgment.after))
    action = FASTER_THAN_SEEN.match(sequence.text(pos + 2) or '')
    if (not warner or not listener or warner == listener or not strike or not action
            or acknowledgment.before.strip()
            or person(sequence, scene, WARNS_BY_NAME.fullmatch(warning.words())) != listener
            or person(sequence, scene, action) != listener or not CALLS_SKILL.fullmatch(strike.words(0))):
        return
    observer = person(sequence, scene, {'name': action['observer']})
    vocal = PRONOUN_CRIES.fullmatch(gap(strike))
    if (observer and vocal and vocal['actor'].casefold() == action['actor'].casefold()
            and compatible(sequence.roles[listener], vocal['actor'].casefold())
            and (proof := sequence.proof(pos - 1, pos + 2, scene, {warner, listener, observer},
                                         narrated_transitions=True))):
        yield assignments(listener, acknowledgment), proof, ()


def demonstrates_and_crashes(sequence, pos, scene, demonstration):
    question, praise = sequence.row(pos + 1, scene, 1), sequence.row(pos + 2, scene, 1)
    approach = sequence.text(pos - 2) or ''
    finds = FINDS_PLAYING.search(approach)
    contact = RUFFLES_HAIR.fullmatch(sequence.text(pos + 3) or '')
    actor = person(sequence, scene, finds)
    observer = person(sequence, scene, contact)
    bridge = gap(demonstration)
    if (not actor or not observer or observer == actor or not question or not bare(praise)
            or not EXCLAIMS_AT_IMPACT.fullmatch(demonstration.words())
            or demonstration.before.strip() or demonstration.after.strip()
            or not PRONOUN_CRIES.match(bridge) or person(sequence, scene, CRASHES.search(bridge)) != actor
            or person(sequence, scene, {'name': contact['companion']}) != actor
            or not POPS_BACK_UP.fullmatch(question.before) or question.after.strip()
            or not ASKS_FOR_ASSESSMENT.fullmatch(question.words()) or not PRAISES_DEMONSTRATION.fullmatch(praise.words())):
        return
    block = sequence.blocks[pos - 2]
    if (sequence.scenes.get(block.id) == scene
            and (proof := sequence.proof(pos - 1, pos + 3, scene, {actor, observer}, narrated_transitions=True))):
        named_discovery = {'block':block.id, 'start':finds.start(), 'end':finds.end(),
                           'visible_sha256':digest(finds[0].encode())}
        yield assignments(actor, demonstration, question), [named_discovery, *proof], ()
        yield assignments(observer, praise), [named_discovery, *proof], ()


def witnessed_companion_reactions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 2 and (row := sequence.row(pos, scene, 2)):
            if HESITATES_TO_DISAGREE.fullmatch(row.words(0)) and DISAGREES.fullmatch(row.words()):
                yield from finishes_disagreement(sequence, pos, scene, row)
            elif CALLS_TO_WATCH.fullmatch(row.words(0)):
                yield from demonstrates_and_crashes(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 1):
            if CRIES_WITH_TEARS.fullmatch(row.words()):
                yield from cries_after_surprise(sequence, pos, scene, row)
            elif ACKNOWLEDGES_WARNING.fullmatch(row.words()):
                yield from nods_to_a_warning(sequence, pos, scene, row)


TALENT_ELAPSED = re.compile(
    r"It(?: has|[’\x27]s) been (?:like |only )?(?:half an hour|an hour|a few minutes)[!.]", re.I)
TALENT_COMPLETED = re.compile(r"(?:(?:I[’\x27]ve|I have) finished|I finished) it[,.!]", re.I)
TALENT_BAFFLED = re.compile(
    rf'(?:But if anything )?(?P<name>{REPORT_NAME}) (?:still )?looked (?:more )?(?:baffled|confused|puzzled)\.[ \t]*')
TALENT_BAFFLED_REPLY = re.compile(r'(?:heh|huh|what)[!?]{1,2}', re.I)
TALENT_EXPLAINS_CONFUSION = re.compile(
    rf"(?P<name>{REPORT_NAME}) didn[’\x27]t understand\.[ \t]+Then[—–]oh\.[ \t]+"
    r'(?:He|She) could see the confusion\.[ \t]*')
TALENT_CORRECTING_REPORT = re.compile(r'[ \t]*(?:he|she) said\.[ \t]*')
TALENT_NOT_AT_ONCE = re.compile(
    r"I didn[’\x27]t learn (?:the |that )whole (?P<skill>[A-Za-z -]{2,36}) at once[.!]", re.I)
TALENT_ECHOES_LEARNING = re.compile(
    r'You learned (?:a |the |that )whole (?P<skill>[A-Za-z -]{2,36}) just now\?', re.I)
TALENT_PROMPTS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) prompted\.[ \t]*')
TALENT_AFFIRMS = re.compile(r'(?:yes|right|yeah)\?', re.I)
TALENT_PAUSE = re.compile(r'["“][.… ]+["”]')
TALENT_ABSORBS_REPLY = re.compile(
    rf'(?P<name>{REPORT_NAME}) scratched (?:his|her) head\.[ \t]+'
    r'(?:He|She) looked like (?:he|she) was realizing\b')


def explains_unexpected_learning(sequence, pos, scene, elapsed):
    opening, initial, asks, explains, baffled, repeats, prompt = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((-3, 2), (-2, 1), (-1, 1), (1, 2), (3, 1), (5, 1), (8, 1)))
    if (not opening or not TALENT_COMPLETED.fullmatch(opening.words(0))
            or not initial or not TALENT_BAFFLED_REPLY.fullmatch(initial.words())
            or not bare(asks) or not TALENT_BAFFLED_REPLY.fullmatch(asks.words())
            or not explains or explains.after.strip() or not TALENT_CORRECTING_REPORT.fullmatch(gap(explains))
            or explains.words(0).rstrip(',!.').casefold() != 'no'
            or not (explanation := TALENT_NOT_AT_ONCE.match(explains.words()))
            or not baffled or baffled.after.strip() or not TALENT_BAFFLED_REPLY.fullmatch(baffled.words())
            or not TALENT_PAUSE.fullmatch(sequence.text(pos + 4) or '')
            or not bare(repeats) or not (echo := TALENT_ECHOES_LEARNING.fullmatch(repeats.words()))
            or explanation['skill'].casefold() != echo['skill'].casefold()
            or not prompt or prompt.before.strip() or not TALENT_AFFIRMS.fullmatch(prompt.words())):
        return
    teacher = person(sequence, scene, TALENT_EXPLAINS_CONFUSION.fullmatch(explains.before))
    student = person(sequence, scene, TALENT_BAFFLED.fullmatch(initial.before))
    anchor = opening.quotes[0]
    if (not teacher or not student or teacher == student or anchor.get('basis') != 'explicit_reporting_clause'
            or anchor['speaker'] != teacher
            or person(sequence, scene, TALENT_PROMPTS.fullmatch(prompt.after)) != teacher
            or person(sequence, scene, TALENT_BAFFLED.fullmatch(baffled.before)) != student
            or person(sequence, scene, TALENT_ABSORBS_REPLY.match(sequence.text(pos + 7) or '')) != student):
        return
    if proof := sequence.proof(pos - 3, pos + 8, scene, {teacher, student}):
        yield [*assignments(student, elapsed, baffled, repeats), *assignments(teacher, explains, prompt)], proof, ()


def witnessed_learning_explanations(sequence):
    for pos, group in sequence.turns.items():
        if len(group) != 1:
            continue
        scene = group[0]['scene']
        elapsed = sequence.row(pos, scene, 1)
        if bare(elapsed) and TALENT_ELAPSED.fullmatch(elapsed.words()):
            yield from explains_unexpected_learning(sequence, pos, scene, elapsed)


COMPANION_KISS = re.compile(
    r'\bAs they stood before the (?:entrance|door|gate), (?P<actor>she|he) gave (?:him|her) a kiss\.'
    r'[ \t]+(?:He|She) pulled away\b[^.!?]*\.[ \t]*$')
COMPANION_FOLLOWS = re.compile(r"I(?:[’\x27]m| am) (?:right )?behind you[,.!]", re.I)
COMPANION_SAYS_NODDING = re.compile(r'[ \t]*(?P<actor>she|he) said, nodding\b[^.!?]*\.')
COMPANION_COUNTS_FLOORS = re.compile(r'\b(?:first|second|third|fourth|fifth) floor\b', re.I)
COMPANION_FORECAST = re.compile(rf'[ \t]*murmured (?P<name>{REPORT_NAME})\.')
COMPANIONS_ENTER = re.compile(r'They (?:went on|stepped|walked) through\.')
COMPANION_PLAN = re.compile(r"what(?:[’\x27]ll| will) our battle plan be\?", re.I)
COMPANION_ANSWERS_NERVOUSLY = re.compile(r'[ \t]*(?:he|she) said, chewing on (?:a|his|her) lip\.[ \t]*')
COMPANION_OFFERS_IDEAS = re.compile(r'I have (?:a few|some) ideas[—–.…]+', re.I)
COMPANION_CLINGS = re.compile(
    rf'(?P<name>{REPORT_NAME}) tensed at the sight of it\.[ \t]+(?:He|She) held (?:him|her) tighter\.')
COMPANION_NAMED_AS_FORMER_THOUGHT = re.compile(rf'\balso known as (?P<name>{REPORT_NAME})\.')
COMPANION_ASKS_TO_BE_HEALED = re.compile(r'heal me[,!.]', re.I)
COMPANION_COMMITS_TO_ACT = re.compile(r'and I will (?:destroy|stop|fight) it[.!]', re.I)
COMPANION_GIVES_ORDER = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) said simply\.[ \t]*')
COMPANION_STARES_BACK = re.compile(
    rf'(?:He|She) looked up at (?P<name>{REPORT_NAME}), who was staring at (?:him|her), '
    r'mouth (?:a little )?open\.[ \t]*')
COMPANION_CALLS_NAME = re.compile(rf'[.… \t]*(?P<name>{REPORT_NAME})\?')
COMPANION_SNAPS_OUT = re.compile(r'Which snapped (?:him|her) out of it\.')


def reassures_at_the_entrance(sequence, pos, scene, row):
    kiss = COMPANION_KISS.search(row.before)
    tag = COMPANION_SAYS_NODDING.match(row.after)
    previous = sequence.row(pos - 2, scene, 2)
    if (not kiss or not tag or kiss['actor'] != tag['actor'] or not previous
            or not COMPANION_COUNTS_FLOORS.search(previous.words(0))
            or not COMPANION_COUNTS_FLOORS.search(previous.words())
            or not COMPANIONS_ENTER.fullmatch(sequence.text(pos + 1) or '') or sequence.turns.get(pos - 1)):
        return
    companion = person(sequence, scene, COMPANION_FORECAST.match(gap(previous)))
    if companion and companion == explicit_owner(previous) and (proof := sequence.proof(pos - 2, pos + 1, scene, {companion})):
        yield assignments(companion, row), proof, ()


def proposes_a_battle_plan(sequence, pos, scene, row):
    answer = sequence.row(pos + 1, scene, 2)
    if (row.before.strip() or row.after.strip() or not answer
            or not COMPANION_ANSWERS_NERVOUSLY.fullmatch(gap(row)) or not COMPANION_OFFERS_IDEAS.fullmatch(row.words())
            or not COMPANION_ASKS_TO_BE_HEALED.fullmatch(answer.words(0))
            or not COMPANION_COMMITS_TO_ACT.fullmatch(answer.words())):
        return
    companion = person(sequence, scene, COMPANION_CLINGS.match(sequence.text(pos - 3) or ''))
    fighter = person(sequence, scene, COMPANION_GIVES_ORDER.fullmatch(gap(answer)))
    if (companion and fighter and companion != fighter
            and companion == person(sequence, scene, COMPANION_NAMED_AS_FORMER_THOUGHT.search(sequence.text(pos - 1) or ''))
            and (proof := sequence.proof(pos - 3, pos + 1, scene, {companion, fighter}))):
        yield assignments(companion, row), proof, ()


def brings_the_fighter_back(sequence, pos, scene, row, address):
    companion = person(sequence, scene, COMPANION_STARES_BACK.fullmatch(row.before))
    fighter = person(sequence, scene, address)
    if (companion and fighter and companion != fighter and not row.after.strip()
            and COMPANION_SNAPS_OUT.fullmatch(sequence.text(pos + 1) or '')
            and (proof := sequence.proof(pos, pos + 1, scene, {companion, fighter}))):
        yield assignments(companion, row), proof, ()


def witnessed_battle_partners(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group) == 1 and (row := sequence.row(pos, scene, 1)):
            if COMPANION_FOLLOWS.fullmatch(row.words()):
                yield from reassures_at_the_entrance(sequence, pos, scene, row)
            elif row.before.strip() and (address := COMPANION_CALLS_NAME.fullmatch(row.words())):
                yield from brings_the_fighter_back(sequence, pos, scene, row, address)
        elif len(group) == 2 and (row := sequence.row(pos, scene, 2)) and COMPANION_PLAN.fullmatch(row.words(0)):
            yield from proposes_a_battle_plan(sequence, pos, scene, row)


ASKS_WHAT_VISITOR_WANTS = re.compile(r'what do you want\?', re.I)
STARTS_TO_FROWN = re.compile(r'(?P<actor>He|She) (?:started frowning|frowned)\.[ \t]*')
NAMES_AT_GATHERING = re.compile(rf"you[’\x27]re (?P<name>{REPORT_NAME}), aren[’\x27]t you\?", re.I)
FLIRTS_AFTER_ADDRESS = re.compile(rf'[ \t]*(?P<name>{REPORT_NAME}) (?:purred|drawled|said)\b')
DECLINES_FLIRT = re.compile(r'I have a (?:boyfriend|girlfriend|partner),', re.I)
WAITS_FOR_PARTNER = re.compile(r"I[’\x27]m waiting for (?:him|her|them) right now(?:, actually)?[.!]", re.I)
GIVES_A_WINK = re.compile(
    r'(?P<actor>He|She) gave (?P<other>him|her) (?:a|an) (?:roguish |playful |suggestive )?wink\.')
DISMISSES_DECLINED_FLIRT = re.compile(r"[ \t]*(?:he|she) said, grinning\.[ \t]*", re.I)
FLIRT_DISBELIEVES = re.compile(r"\byou don[’\x27]t have a\b[^.!?]{4,55}\b(?:boyfriend|girlfriend|partner)\b", re.I)
REPLIES_COLDLY = re.compile(r'[ \t]*(?P<actor>he|she) (?:said|replied) coldly\.[ \t]*')
WATCHES_FLIRT_LEAVE = re.compile(
    r'To (?:his|her) shock (?:he|she) didn[’\x27]t even bother responding\.[ \t]+'
    r'(?:He|She) turned up (?:his|her) chin\b')
EXPLAINS_OPPONENT_TACTICS = re.compile(
    rf'(?P<name>{REPORT_NAME}) was telling (?P<target>him|her) the kinds of tricks '
    rf'(?P<rival>{REPORT_NAME}) would go for\.')
SITS_SILENT_BEFORE_MATCH = re.compile(rf'\b(?P<name>{REPORT_NAME}) sat there silent\.')
GIVES_COMPANION_CONFIDENCE = re.compile(r'just be you[,.!]', re.I)
CONFIRMS_COMPANION_CONFIDENCE = re.compile(r"you[’\x27]ve got this(?:, okay)?[?.!]", re.I)
HOLDS_HAND_DURING_ASSURANCE = re.compile(r'[ \t]*(?P<actor>he|she) said, holding (?P<other>his|her) hand\.[ \t]*')
NAMED_COMPANION_NODS = re.compile(rf'(?P<name>{REPORT_NAME}) nodded\.')


def declines_the_named_galas_invitation(sequence, pos, scene, question):
    address, decline, pressure = (sequence.row(pos + step, scene, count)
                                  for step, count in ((-2,2), (4,2), (5,1)))
    questioner = STARTS_TO_FROWN.fullmatch(question.before)
    if (not address or not decline or not pressure or not questioner or question.after.strip()
            or not DECLINES_FLIRT.fullmatch(decline.words(0)) or not WAITS_FOR_PARTNER.fullmatch(decline.words())
            or decline.before.strip() or decline.after.strip()
            or not DISMISSES_DECLINED_FLIRT.fullmatch(pressure.after) or not FLIRT_DISBELIEVES.search(pressure.words())
            or not WATCHES_FLIRT_LEAVE.match(sequence.text(pos + 6) or '')):
        return
    visitor = person(sequence, scene, FLIRTS_AFTER_ADDRESS.match(gap(address)))
    recipient = person(sequence, scene, NAMES_AT_GATHERING.match(address.words(0)))
    reaction = REPLIES_COLDLY.fullmatch(gap(decline))
    wink = GIVES_A_WINK.fullmatch(sequence.text(pos + 3) or '')
    if (visitor and recipient and visitor != recipient and reaction and wink
            and reaction['actor'] == questioner['actor'].casefold() == {'him':'he','her':'she'}[wink['other']]
            and reaction['actor'] != wink['actor'].casefold()
            and compatible(sequence.roles[recipient], reaction['actor'])
            and (proof := sequence.proof(pos - 2, pos + 6, scene, {visitor, recipient}))):
        yield assignments(recipient, question, decline), proof, ()


def reassures_a_fighter_during_preparation(sequence, pos, scene, encouragement):
    tactics = EXPLAINS_OPPONENT_TACTICS.match(sequence.text(pos - 1) or '')
    hand = HOLDS_HAND_DURING_ASSURANCE.fullmatch(gap(encouragement))
    if (not tactics or not hand or encouragement.before.strip() or encouragement.after.strip()
            or not CONFIRMS_COMPANION_CONFIDENCE.fullmatch(encouragement.words())
            or hand['other'] != {'him':'his','her':'her'}[tactics['target']]):
        return
    speaker = person(sequence, scene, tactics)
    fighter = person(sequence, scene, SITS_SILENT_BEFORE_MATCH.search(sequence.text(pos - 3) or ''))
    rival = person(sequence, scene, {'name': tactics['rival']})
    if (speaker and fighter and rival and len({speaker, fighter, rival}) == 3
            and fighter == person(sequence, scene, NAMED_COMPANION_NODS.fullmatch(sequence.text(pos + 1) or ''))
            and compatible(sequence.roles[speaker], hand['actor'])
            and (proof := sequence.proof(pos - 3, pos + 1, scene, {speaker, fighter, rival}))):
        yield assignments(speaker, encouragement), proof, ()


def witnessed_gala_and_match_partners(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 1)) and ASKS_WHAT_VISITOR_WANTS.fullmatch(row.words()):
            yield from declines_the_named_galas_invitation(sequence, pos, scene, row)
        elif (row := sequence.row(pos, scene, 2)) and GIVES_COMPANION_CONFIDENCE.fullmatch(row.words(0)):
            yield from reassures_a_fighter_during_preparation(sequence, pos, scene, row)


OPENS_DOOR_TO_VISITORS = re.compile(rf'(?P<name>{REPORT_NAME}) went to open the door\.')
VISITORS_CONGRATULATE = re.compile(r'(?:congrats|congratulations)[!.]', re.I)
TWO_VISITORS_ARRIVE = re.compile(rf'There (?:were|stood) (?P<first>{REPORT_NAME}) and (?P<second>{REPORT_NAME})[;,.]')
REMOVES_PARTY_STREAMER = re.compile(
    rf'\b(?:streamer|party blower)\b[^.!?]{{2,55}}\bin (?P<name>{REPORT_NAME})[’\x27]s mouth\.'
    r'[ \t]+(?:He|She) was blowing on it\b[^.!?]{2,45}\.[ \t]+Then (?:he|she) took it out\.[ \t]*')
EXCLAIMS_CONGRATULATIONS = re.compile(r'[ \t]*(?P<actor>He|She) exclaimed\.[ \t]*')
CONFIRMS_FEAT = re.compile(r'you did it[.!]', re.I)
PRESENTS_OWN_GIFT = re.compile(r'\bI made it for you[.!]', re.I)
PUTS_STREAMER_DOWN = re.compile(r'(?:Then )?(?:he|she) bent over, put down the (?:streamer|party blower)\b')
GIFT_SIGNED_BY_VISITOR = re.compile(rf'[—–][ \t]*your friend (?P<name>{REPORT_NAME})[.!]?[”"]')


def congratulations_from_the_gift_bearer(sequence, pos, scene, congratulations):
    opening, gift = sequence.row(pos - 1, scene, 1), sequence.row(pos + 1, scene, 1)
    visitors = TWO_VISITORS_ARRIVE.match(congratulations.before)
    blower = REMOVES_PARTY_STREAMER.search(congratulations.before)
    if (not bare(opening) or not VISITORS_CONGRATULATE.fullmatch(opening.words())
            or not visitors or not blower or not gift or not EXCLAIMS_CONGRATULATIONS.fullmatch(congratulations.after)
            or not PUTS_STREAMER_DOWN.match(gift.before) or not PRESENTS_OWN_GIFT.search(gift.words())):
        return
    speaker = person(sequence, scene, blower)
    visitor_ids = {person(sequence, scene, {'name': visitors[key]}) for key in ('first','second')}
    listener = person(sequence, scene, OPENS_DOOR_TO_VISITORS.match(sequence.text(pos - 2) or ''))
    signed = GIFT_SIGNED_BY_VISITOR.search(sequence.text(pos + 2) or '')
    if (speaker and listener and speaker in visitor_ids and listener not in visitor_ids
            and len(visitor_ids - {None}) == 2 and speaker == person(sequence, scene, signed)
            and (proof := sequence.proof(pos - 2, pos + 2, scene, visitor_ids | {listener}, narrated_transitions=True))):
        yield assignments(speaker, congratulations), proof, ()


def witnessed_gift_greetings(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 1)) and CONFIRMS_FEAT.fullmatch(row.words()):
            yield from congratulations_from_the_gift_bearer(sequence, pos, scene, row)



COACH_FROWNS = re.compile(rf'(?P<name>{REPORT_NAME})[’\x27]s frown deepened\.')
SHIELD_COMMAND = re.compile(r'(?P<verb>shield|protect) yourself[,.!]', re.I)
SHIELD_ADDRESSEE = re.compile(rf'[ \t]*(?P<actor>he|she) (?:rumbled|said|called) to (?P<name>{REPORT_NAME})\.')
FINDS_TRAINING_PARTNER = re.compile(
    rf'(?P<actor>He|She) (?:went|came) back to (?P<name>{REPORT_NAME}), who[’\x27]d collapsed\b')
HELPS_PARTNER_UP = re.compile(
    r'(?P<actor>He|She) gave (?:her|him) a hand, helped (?:her|him) up\.[ \t]+Then asked (?:her|him)\.[ \t]*')
ASKS_WHAT_TO_DO = re.compile(r'what should you have done\?', re.I)
REFLECTS_ON_TRAINING = re.compile(r'\bI (?:need|have) to (?:train|practice|work on)\b', re.I)
EXPLAINS_TRAINING_GOAL = re.compile(r'so I can\b', re.I)
COACH_CORRECTS = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME}), shaking (?:his|her) head\.')
COACH_EXPLAINS_PROTECTION = re.compile(r"\bit[’\x27]s not a strength thing\.", re.I)


def witnessed_training_feedback(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        command = sequence.row(pos, scene, 1)
        if not command or command.before.strip() or not SHIELD_COMMAND.fullmatch(command.words()):
            continue
        prompt, reply, correction = (sequence.row(pos + offset, scene, count)
                                     for offset, count in ((3, 1), (4, 2), (5, 2)))
        target = SHIELD_ADDRESSEE.match(command.after)
        returns = FINDS_TRAINING_PARTNER.match(sequence.text(pos + 2) or '')
        if not (prompt and reply and correction and target and returns
                and (assist := HELPS_PARTNER_UP.fullmatch(prompt.before))
                and ASKS_WHAT_TO_DO.fullmatch(prompt.words()) and not prompt.after.strip()
                and not reply.before.strip() and not reply.after.strip()
                and (response := REPORT.fullmatch(gap(reply)))
                and REFLECTS_ON_TRAINING.search(reply.words(0)) and EXPLAINS_TRAINING_GOAL.match(reply.words())
                and correction.words(0).casefold() in {'no,', 'no.'}
                and COACH_EXPLAINS_PROTECTION.match(correction.words())):
            continue
        coach = person(sequence, scene, COACH_FROWNS.fullmatch(sequence.text(pos - 2) or ''))
        partner = person(sequence, scene, target)
        coach_pronoun = target['actor'].casefold()
        if (coach and partner and coach != partner and partner == person(sequence, scene, returns)
                and coach == person(sequence, scene, COACH_CORRECTS.match(gap(correction)))
                and coach == explicit_owner(correction)
                and coach_pronoun == returns['actor'].casefold() == assist['actor'].casefold()
                and compatible(sequence.roles[coach], coach_pronoun)
                and compatible(sequence.roles[partner], response['actor'].casefold())
                and (proof := sequence.proof(pos - 2, pos + 5, scene, {coach, partner}, narrated_transitions=True))):
            yield [*assignments(coach, command, prompt), *assignments(partner, reply)], proof, ()


NAMED_MORE_SURPRISED = re.compile(
    rf'(?:^|[.!?][ \t]+)(?P<name>{REPORT_NAME}) was even more stunned\.[ \t]+'
    r'(?P<actor>He|She) was staring wide-eyed at everything\.[ \t]*$')
WHISTLES_IN_APPROVAL = re.compile(
    rf'(?P<name>{REPORT_NAME}) whistled, hands on (?:his|her) hips, and inspected (?:his|her) work\.[ \t]*')
OTHER_LOOKS_STUNNED = re.compile(
    rf'(?P<name>{REPORT_NAME}) came over,[^.!?]{{6,115}}\blooked (?:faintly )?stunned\.[ \t]*')
ASSESSMENT_WOW = re.compile(r'(?:woah|whoa|wow)!', re.I)
ASSESSMENT_PRAISE = re.compile(r'Nice[.!]', re.I)
RETURNS_TO_THE_BOSS = re.compile(rf'(?P<name>{REPORT_NAME}) turned back to the (?:lair|den)\.')
COMPANIONS_RETURN_RELIEVED = re.compile(
    rf'(?P<first>{REPORT_NAME}) and (?P<second>{REPORT_NAME}) (?:paddled|hurried|came) over looking relieved\.[ \t]*')
SLAPS_THE_BACK = re.compile(
    rf'(?P<name>{REPORT_NAME}) gave (?:him|her) a hearty slap on the back\.[ \t]*')
HUGS_TO_CELEBRATE = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:tackled|caught|pulled) (?:him|her) in a hug\.[ \t]*')
CELEBRATES_TOGETHER = re.compile(r'We did it!', re.I)
HAILS_A_COMPANION = re.compile(rf'(?P<name>{REPORT_NAME})\?')
TAKES_RESPONSIBILITY = re.compile(r"I(?:['’]ll| will) handle it,", re.I)
FOCUSES_ON_THE_OPPONENT = re.compile(
    r'[ \t]+(?P<actor>he|she) said\.[ \t]+(?:He|She) didn[’\x27]t look back\.[ \t]+'
    r'(?:He|She) only had eyes for the (?:beast|monster|opponent)\.')
MEANS_THE_COMMITMENT = re.compile(r'(?:He|She) meant it\.')
READIES_TO_SHIELD = re.compile(r'(?:He|She) clenched (?:his|her) fists\.')


def companion_reacts_to_the_test_run(sequence, pos, scene, surprise):
    if surprise.after.strip() or not ASSESSMENT_WOW.fullmatch(surprise.words()):
        return
    watching = NAMED_MORE_SURPRISED.search(surprise.before)
    other = OTHER_LOOKS_STUNNED.match(surprise.before)
    praise = sequence.row(pos + 1, scene, 1)
    if not watching or not other or not praise or praise.after.strip() or not ASSESSMENT_PRAISE.fullmatch(praise.words()):
        return
    surprised = person(sequence, scene, watching)
    witness = person(sequence, scene, other)
    pleased = person(sequence, scene, WHISTLES_IN_APPROVAL.fullmatch(praise.before))
    leader = person(sequence, scene, RETURNS_TO_THE_BOSS.match(sequence.text(pos + 2) or ''))
    people = {surprised, witness, pleased, leader}
    if (None not in people and len(people) == 4 and compatible(sequence.roles[surprised], watching['actor'].casefold())
            and (proof := sequence.proof(pos, pos + 2, scene, people, narrated_transitions=True))):
        yield [*assignments(surprised, surprise), *assignments(pleased, praise)], proof, set()


def companions_celebrate_together(sequence, pos, scene, praise):
    if praise.after.strip() or not ASSESSMENT_PRAISE.fullmatch(praise.words()):
        return
    approach = COMPANIONS_RETURN_RELIEVED.match(praise.before)
    slap = SLAPS_THE_BACK.fullmatch(praise.before, approach.end()) if approach else None
    cheers = sequence.row(pos + 1, scene, 1)
    if not slap or not cheers or cheers.after.strip() or not CELEBRATES_TOGETHER.fullmatch(cheers.words()):
        return
    first = person(sequence, scene, slap)
    second = person(sequence, scene, HUGS_TO_CELEBRATE.fullmatch(cheers.before))
    if not first or not second or first == second:
        return
    names = sequence.names(scene)
    if {frozenset(addressed_owners(approach[key], names)) for key in ('first', 'second')} != {
            frozenset((first,)), frozenset((second,))}:
        return
    if proof := sequence.proof(pos, pos + 1, scene, {first, second}, narrated_transitions=True):
        yield [*assignments(first, praise), *assignments(second, cheers)], proof, set()


def accepts_the_challenge_at_an_address(sequence, pos, scene, response):
    if response.before.strip() or not TAKES_RESPONSIBILITY.fullmatch(response.words()):
        return
    address = sequence.row(pos - 1, scene, 1)
    speaker = explicit_owner(address)
    committed = FOCUSES_ON_THE_OPPONENT.match(response.after)
    if (not speaker or not committed or not MEANS_THE_COMMITMENT.match(sequence.text(pos + 1) or '')
            or not READIES_TO_SHIELD.fullmatch(sequence.text(pos + 2) or '')):
        return
    owner = person(sequence, scene, HAILS_A_COMPANION.fullmatch(address.words()))
    if (owner and owner != speaker and compatible(sequence.roles[owner], committed['actor'])
            and (proof := sequence.proof(pos - 1, pos + 2, scene, {owner, speaker}, narrated_transitions=True))):
        yield assignments(owner, response), proof, set()


def witnessed_companion_celebrations(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if (row := sequence.row(pos, scene, 1)):
            yield from companion_reacts_to_the_test_run(sequence, pos, scene, row)
            yield from companions_celebrate_together(sequence, pos, scene, row)
            yield from accepts_the_challenge_at_an_address(sequence, pos, scene, row)


SKETCHES_A_PLAN = re.compile(
    rf'(?:At first )?(?P<name>{REPORT_NAME}) (?:had a plan sketched out|had sketched out a plan)\.')
EXPLAINS_FORMATIONS = re.compile(
    r'(?:^|[.!?][ \t]+)(?P<actor>He|She) had\b[^.!?]+\bformations?\b[^.!?]+'
    r'\bwanted them (?:all )?to (?:memorize|learn)\.[ \t]*$')
BUILDS_ON_THE_PLAN = re.compile(r'We can build from there,', re.I)
LOOKS_AT_THE_PLAN = re.compile(rf'(?P<name>{REPORT_NAME}) (?:squinted|looked) at it\.')
CONTINUES_THE_EXPLANATION = re.compile(r'(?P<actor>He|She) thought about it\.[ \t]*')
COMPANION_IS_SPECIAL = re.compile(r"\bThere[’\x27]s something special about you\.", re.I)
QUIET_PAUSE = re.compile(r'["“]?(?:…|\.{3})["”]?')
REASSURES_ABOUT_TEAM_ROLE = re.compile(
    r"It[’\x27]s a good thing![ \t]+It means you[’\x27]ll be an even better\b", re.I)
PATS_ON_THE_HEAD = re.compile(r'[ \t]*(?P<actor>He|She) had to\b[^.!?]+\bto pat (?:him|her) on the head\.[ \t]*')
CHECKS_WOUNDED_COMPANION = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:was still checking up on|went to check on) (?:him|her)\.[ \t]*')
ASKS_IF_ALL_RIGHT = re.compile(r'Are you (?:all right|alright|okay)\?', re.I)
HOLDS_WOUNDED_COMPANION = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:said|asked), holding (?:him|her) by the shoulders\.')
PRAISES_THE_COMBATANT = re.compile(r'You did well,', re.I)
PRAISES_SOFTLY = re.compile(
    r'(?P<actor>he|she) wanted to say something,?[^.!?]{0,85}\.[ \t]+'
    r'In the end,?[ \t]+(?P=actor)[ \t]+(?:just|finally|simply) said softly,[ \t]*', re.I)
KISSES_AFTER_PRAISE = re.compile(r'[ \t]*and gave (?:him|her) a kiss\.[ \t]*')
NAMES_WORRIED_COMPANION = re.compile(
    rf'\b(?P<name>{REPORT_NAME}) felt like [^.!?]+\baround (?:his|her) heart\.')
NAME_IN_SIGH = re.compile(rf'Oh, (?P<name>{REPORT_NAME}),')
SIGHS_AND_SOOTHES = re.compile(
    r'[ \t]*(?P<actor>he|she) sighed\.[ \t]+(?:He|She) ran a gentle hand down (?:his|her) face\.[ \t]*')
NAMED_TIRED_COMPANION = re.compile(
    rf'(?:At first )?(?P<name>{REPORT_NAME}) had been determined to (?:stick it through|see it through)\b')
NAMED_OBSERVES_COMPANION = re.compile(rf'(?P<name>{REPORT_NAME}) wondered if (?:he|she) had\b')
ASKS_TO_COME_CLOSER = re.compile(r'Come over here,', re.I)
TIRED_COMPANION_MURMURS = re.compile(
    r'[ \t]*(?P<actor>he|she) murmured\b[^.!?]+\bcouldn[’\x27]t feel (?:his|her) legs\.[ \t]+'
    r'(?:He|She) did\.[ \t]+(?:He|She) laid (?:his|her) head on (?:his|her) chest\b')


def presents_a_sketched_plan(sequence, pos, scene, line):
    preparation = SKETCHES_A_PLAN.match(line.before)
    speaker = person(sequence, scene, preparation)
    description = EXPLAINS_FORMATIONS.search(line.before)
    tag = REPORT.fullmatch(line.after)
    listener = person(sequence, scene, LOOKS_AT_THE_PLAN.match(sequence.text(pos + 1) or ''))
    if (speaker and listener and speaker != listener and description and tag
            and description['actor'].casefold() == tag['actor'].casefold()
            and compatible(sequence.roles[speaker], tag['actor'].casefold())
            and (proof := sequence.proof(pos, pos + 1, scene, {speaker, listener}, narrated_transitions=True))):
        yield assignments(speaker, line), proof, ()


def reassures_after_explaining_the_role(sequence, pos, scene, reply):
    opening, compares = sequence.row(pos - 3, scene, 2), sequence.row(pos - 2, scene, 1)
    speaker = explicit_owner(opening)
    gesture = PATS_ON_THE_HEAD.fullmatch(reply.after)
    thinking = CONTINUES_THE_EXPLANATION.fullmatch(compares.before) if compares else None
    if (not reply.before.strip() and speaker and gesture and thinking
            and COMPANION_IS_SPECIAL.search(opening.words()) and QUIET_PAUSE.fullmatch(sequence.text(pos - 1) or '')
            and thinking['actor'].casefold() == gesture['actor'].casefold()
            and compatible(sequence.roles[speaker], gesture['actor'].casefold())
            and (proof := sequence.proof(pos - 3, pos, scene, {speaker},
                                         nonparticipants={'everyone'}, narrated_transitions=True))):
        yield assignments(speaker, reply), proof, ()


def asks_how_the_wounded_companion_feels(sequence, pos, scene, question):
    speaker = person(sequence, scene, CHECKS_WOUNDED_COMPANION.fullmatch(sequence.text(pos - 1) or ''))
    report = HOLDS_WOUNDED_COMPANION.match(question.after)
    if (speaker and report and not question.before.strip()
            and compatible(sequence.roles[speaker], report['actor'])
            and (proof := sequence.proof(pos - 1, pos, scene, {speaker}, narrated_transitions=True))):
        yield assignments(speaker, question), proof, ()


def praises_and_soothes_the_wounded_companion(sequence, pos, scene, praise):
    admission = PRAISES_SOFTLY.fullmatch(praise.before)
    if not admission or not KISSES_AFTER_PRAISE.fullmatch(praise.after):
        return
    soothing = sequence.row(pos + 4, scene, 1)
    if not soothing or soothing.before.strip():
        return
    speaker = person(sequence, scene, NAMES_WORRIED_COMPANION.search(sequence.text(pos + 1) or ''))
    listener = person(sequence, scene, NAME_IN_SIGH.fullmatch(soothing.words()))
    sigh = SIGHS_AND_SOOTHES.fullmatch(soothing.after)
    actor = admission['actor'].casefold()
    if (speaker and listener and speaker != listener and sigh and sigh['actor'] == actor
            and compatible(sequence.roles[speaker], actor)
            and (proof := sequence.proof(pos, pos + 4, scene, {speaker, listener}, narrated_transitions=True))):
        yield [*assignments(speaker, praise), *assignments(speaker, soothing)], proof, ()


def calls_the_companion_closer(sequence, pos, scene, invitation):
    speaker = person(sequence, scene, NAMED_TIRED_COMPANION.match(sequence.text(pos - 4) or ''))
    listener = person(sequence, scene, NAMED_OBSERVES_COMPANION.match(sequence.text(pos - 2) or ''))
    report = TIRED_COMPANION_MURMURS.match(invitation.after)
    if (speaker and listener and speaker != listener and report and not invitation.before.strip()
            and compatible(sequence.roles[speaker], report['actor'])
            and (proof := sequence.proof(pos - 4, pos, scene, {speaker, listener}, narrated_transitions=True))):
        yield assignments(speaker, invitation), proof, ()


def witnessed_companion_planning_and_care(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if not (row := sequence.row(pos, scene, 1)):
            continue
        words = row.words()
        if BUILDS_ON_THE_PLAN.fullmatch(words):
            yield from presents_a_sketched_plan(sequence, pos, scene, row)
        elif REASSURES_ABOUT_TEAM_ROLE.match(words):
            yield from reassures_after_explaining_the_role(sequence, pos, scene, row)
        elif ASKS_IF_ALL_RIGHT.fullmatch(words):
            yield from asks_how_the_wounded_companion_feels(sequence, pos, scene, row)
        elif PRAISES_THE_COMBATANT.fullmatch(words):
            yield from praises_and_soothes_the_wounded_companion(sequence, pos, scene, row)
        elif ASKS_TO_COME_CLOSER.fullmatch(words):
            yield from calls_the_companion_closer(sequence, pos, scene, row)


OBSERVERS_REACT_TOGETHER = re.compile(
    r'They both (?:perked up|looked up|sat up) at the same time\.[ \t]*')
GRINS_IN_APPROVAL = re.compile(rf'(?P<name>{REPORT_NAME}) grinned\.[ \t]*')
GASPS_AND_BEAMS = re.compile(rf'(?P<name>{REPORT_NAME}) gasped\.[ \t]+Then beamed\.[ \t]*')
CHEERS_FOR_ANOTHER = re.compile(r'(?:He|She|They) did it!', re.I)


def witnessed_shared_success_reactions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        cheer = sequence.row(pos, scene, 1)
        if not cheer or cheer.after.strip() or not CHEERS_FOR_ANOTHER.fullmatch(cheer.words()):
            continue
        speaker = person(sequence, scene, GASPS_AND_BEAMS.fullmatch(cheer.before))
        opening = sequence.row(pos - 1, scene, 1)
        companion = person(sequence, scene, GRINS_IN_APPROVAL.fullmatch(opening.before)) if opening else None
        if (speaker and companion and companion != speaker
                and OBSERVERS_REACT_TOGETHER.fullmatch(sequence.text(pos - 2) or '')
                and (proof := sequence.proof(pos - 2, pos, scene, {speaker, companion}, narrated_transitions=True))):
            yield assignments(speaker, cheer), proof, ()


COMPANION_NOTICES_LOOK = re.compile(rf'(?P<name>{REPORT_NAME}) noticed (?:him|her) looking, glanced over curiously\.')
HESITATES_OVER_WORDING = re.compile(
    rf'[ \t]*(?P<name>{REPORT_NAME}) wasn[’\x27]t even sure how to phrase it\.[ \t]*')
ASKS_ABOUT_FEELING = re.compile(r'Why are you so(?:…|\.{3}|[—–])', re.I)
ASKS_IF_HAPPY = re.compile(r'Happy\?', re.I)
POINTS_TO_SKY = re.compile(
    r'The (?:boy|girl) didn[’\x27]t seem to understand\.[ \t]+(?:He|She) just pointed at the sky, all excited\.[ \t]*')
SEES_SOMETHING_PRETTY = re.compile(r'Isn[’\x27]t it pretty\?', re.I)
ASKS_ABOUT_SHOUTED_SKILL = re.compile(r'Why did you shout your skill\?', re.I)
CONSIDERS_THE_COMPANION = re.compile(r'(?P<name>[A-Z][\w’-]*) usually felt a little uncomfortable about this\b')
BLINKS_IN_CONFUSION = re.compile(
    rf'(?P<name>{REPORT_NAME}) blinked\.[ \t]+(?:He|She) looked confused\.[ \t]*')
JUST_FELT_RIGHT = re.compile(r'\bI guess it just felt right\?', re.I)
OFFERS_EMPTY_VIALS = re.compile(
    rf'[ \t]*stammered (?P<name>{REPORT_NAME}), (?:thrusting|holding out) (?:some )?empty vials at (?:him|her)\.[ \t]*')
ASKS_ABOUT_VIALS = re.compile(r'Why do you have empty vials\?', re.I)
IS_A_SCOUT = re.compile(r'(?:I )?was a (?:[Bb]-)?[Bb]oy [Ss]cout[,.!]', re.I)
IS_PREPARED = re.compile(r'Always (?:p-)?prepared[.!]', re.I)
FEELS_SHIRT_TUG = re.compile(r'(?:[Aa]fter a while, )?(?:[Hh]e|[Ss]he) felt a little tug on the back of (?:his|her) shirt\.')
FEELS_REPEATED_SHIRT_TUG = re.compile(
    r'(?:He|She) felt (?P<description>another little) tug on the back of (?:his|her) shirt\.[ \t]*$')
HESITANT_ADDRESS = re.compile(rf'Um[ \t]+(?P<name>{REPORT_NAME})\?')
ASKS_IF_PAST_CLOUDS = re.compile(
    rf'Um[ \t]+(?P<name>{REPORT_NAME})\?[ \t]+Do you think we[’\x27]re past the clouds\?')
ASKS_ABOUT_BOSS = re.compile(r'Do you think that[’\x27]s the (?:Final )?Boss\?', re.I)
SAME_COMPANION_NERVOUS = re.compile(
    rf'[ \t]*It was (?P<name>{REPORT_NAME}) again, feeling nervous\.[ \t]+Even more than usual\.[ \t]*')


def describes_the_pretty_sky(sequence, pos, scene, row):
    if not POINTS_TO_SKY.fullmatch(row.before) or row.after.strip() or not SEES_SOMETHING_PRETTY.fullmatch(row.words()):
        return
    question = sequence.row(pos - 1, scene, 2)
    speaker = person(sequence, scene, COMPANION_NOTICES_LOOK.fullmatch(sequence.text(pos - 2) or ''))
    if not speaker or not question:
        return
    asker = person(sequence, scene, HESITATES_OVER_WORDING.fullmatch(gap(question)))
    if (asker and asker != speaker and ASKS_ABOUT_FEELING.fullmatch(question.words(0))
            and ASKS_IF_HAPPY.fullmatch(question.words())
            and (proof := sequence.proof(pos - 2, pos, scene, {speaker, asker}))):
        yield assignments(speaker, row), proof, ()


def asks_why_the_skill_was_shouted(sequence, pos, scene, row):
    if not bare(row) or not ASKS_ABOUT_SHOUTED_SKILL.fullmatch(row.words()):
        return
    praise = sequence.row(pos - 2, scene, 2)
    reply = sequence.row(pos + 1, scene, 1)
    asker = explicit_owner(praise)
    if not asker or not reply or not JUST_FELT_RIGHT.search(reply.words()):
        return
    responder = person(sequence, scene, BLINKS_IN_CONFUSION.fullmatch(reply.before))
    last = praise.quotes[-1]
    if (responder and responder != asker and last.get('basis') == 'explicit_reporting_clause'
            and last['speaker'] == responder
            and asker == person(sequence, scene, CONSIDERS_THE_COMPANION.match(sequence.text(pos - 1) or ''))
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {asker, responder}))):
        yield assignments(asker, row), proof, ()


def offers_supplies_to_a_companion(sequence, pos, scene, row):
    gesture = OFFERS_EMPTY_VIALS.fullmatch(row.after)
    if row.before.strip() or not gesture or row.words() not in ('Here!', 'Here.'):
        return
    question = sequence.row(pos + 1, scene, 1)
    explanation = sequence.row(pos + 2, scene, 2)
    giver = explicit_owner(explanation)
    if not giver or giver != person(sequence, scene, gesture) or not question:
        return
    recipient = person(sequence, scene, re.fullmatch(rf'(?P<name>{REPORT_NAME}) blinked\.[ \t]*', question.before))
    if (recipient and recipient != giver and ASKS_ABOUT_VIALS.fullmatch(question.words())
            and IS_A_SCOUT.fullmatch(explanation.words(0)) and IS_PREPARED.fullmatch(explanation.words())
            and (proof := sequence.proof(pos, pos + 2, scene, {giver, recipient}))):
        yield assignments(giver, row), proof, ()


def repeats_the_shirt_tug(sequence, pos, scene, row):
    tug = FEELS_REPEATED_SHIRT_TUG.search(row.before)
    if not tug or row.after.strip() or not ASKS_ABOUT_BOSS.fullmatch(row.words()):
        return
    previous = sequence.row(pos - 5, scene, 1)
    if not bare(previous) or not FEELS_SHIRT_TUG.fullmatch(sequence.text(pos - 6) or ''):
        return
    speaker = person(sequence, scene, SAME_COMPANION_NERVOUS.fullmatch(gap(row)))
    listener = person(sequence, scene, HESITANT_ADDRESS.fullmatch(row.words(0)))
    if (speaker and listener and speaker != listener
            and listener == person(sequence, scene, ASKS_IF_PAST_CLOUDS.fullmatch(previous.words()))
            and (proof := sequence.proof(pos - 6, pos, scene, {speaker, listener},
                                         nonparticipants=(tug['description'].casefold(),)))):
        yield assignments(speaker, previous, row), proof, ()


def witnessed_companion_questions(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from describes_the_pretty_sky(sequence, pos, scene, row)
            yield from asks_why_the_skill_was_shouted(sequence, pos, scene, row)
            yield from offers_supplies_to_a_companion(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 2):
            yield from repeats_the_shirt_tug(sequence, pos, scene, row)


ASKS_WHAT_TO_DO_NOW = re.compile(r"What am I supposed to do\?$", re.I)
SUGGESTS_WAITING = re.compile(r'Wait\?', re.I)
SHRUGS_AT_THE_QUESTION = re.compile(r'(?:He|She) shrugged\.[ \t]*')
MAKES_A_FACE = re.compile(r'(?P<actor>He|She) made a face\.[ \t]*')
TAKES_A_NAP = re.compile(r"I(?:[’\x27]ll| will) take a nap[,.!]", re.I)
SETTLES_TO_NAP = re.compile(
    r'[ \t]*(?P<actor>he|she) said\.[ \t]+(?:He|She) sat down against the cave wall, drew up the cords of (?:her|his) hoodie\b')
RETURNS_WITH_BURNED_HOOD = re.compile(
    rf"(?P<name>{REPORT_NAME}) wasn[’\x27]t there, so (?:he|she) waited by the entrance\.[ \t]+"
    r'About an hour later (?P<actor>he|she) came back, looking cranky\.[ \t]+The top of (?:her|his) hoodie was singed black\b')
ASKS_WHAT_HAPPENED_TO_HOOD = re.compile(r'What happened\?', re.I)
WAS_BORED = re.compile(r'I got bored[,.!]', re.I)
GOES_TO_LAVA = re.compile(r'\bI found this patch of lava\b', re.I)
OFFERS_TO_ACCOMPANY = re.compile(r'Do you want someone to go with you\?', re.I)
NEAT_RIGHT = re.compile(r'Neat, right\?', re.I)
AGREES_IT_IS_NEAT = re.compile(r'That is neat[.!]', re.I)
CHALLENGES_COMPANION = re.compile(r'\bone day I[’\x27]ll beat you up\.[ \t]+You just wait[.!]$', re.I)
HESITATES_TO_AGREE = re.compile(r'(?:…|\.{3})[ \t]*Sure[.!]', re.I)
SEES_THE_OTHER_AROUND = re.compile(r'\bguess I[’\x27]ll see you around, you [a-z-]+ [a-z-]+[.!]', re.I)


def decides_to_wait_by_napping(sequence, pos, scene, row):
    reaction = MAKES_A_FACE.fullmatch(row.before)
    followthrough = SETTLES_TO_NAP.match(row.after)
    if (not reaction or not followthrough or reaction['actor'].casefold() != followthrough['actor']
            or not TAKES_A_NAP.fullmatch(row.words())):
        return
    question = sequence.row(pos - 2, scene, 2)
    suggestion = sequence.row(pos - 1, scene, 1)
    speaker = explicit_owner(question)
    if (not speaker or not suggestion or not ASKS_WHAT_TO_DO_NOW.search(question.words())
            or not SUGGESTS_WAITING.fullmatch(suggestion.words()) or not SHRUGS_AT_THE_QUESTION.fullmatch(suggestion.before)):
        return
    if (compatible(sequence.roles[speaker], followthrough['actor'])
            and (proof := sequence.proof(pos - 2, pos, scene, {speaker}))):
        yield assignments(speaker, row), proof, ()


def explains_the_scorched_hoodie(sequence, pos, scene, row):
    report = REPORT.fullmatch(gap(row))
    if (not bare(row) or not report or not WAS_BORED.fullmatch(row.words(0))
            or not GOES_TO_LAVA.search(row.words())):
        return
    entrance = RETURNS_WITH_BURNED_HOOD.match(sequence.text(pos - 2) or '')
    question = sequence.row(pos - 1, scene, 1)
    inquiry = REPORT.fullmatch(question.after) if question else None
    if (not entrance or entrance['actor'] != report['actor'] or not inquiry or inquiry['actor'] == report['actor']
            or not ASKS_WHAT_HAPPENED_TO_HOOD.fullmatch(question.words())):
        return
    speaker = person(sequence, scene, entrance)
    if (speaker and compatible(sequence.roles[speaker], report['actor'])
            and (proof := sequence.proof(pos - 2, pos, scene, {speaker}))):
        yield assignments(speaker, row), proof, ()


def responds_to_the_companions_demonstration(sequence, pos, scene, row):
    if not AGREES_IT_IS_NEAT.fullmatch(row.words()) or row.before.strip() != 'Huh.' or row.after.strip():
        return
    offer, demonstration, challenge, agreement, departure = (
        sequence.row(pos + offset, scene, count)
        for offset, count in ((-7, 1), (-1, 2), (1, 2), (2, 1), (3, 2)))
    speaker, demonstrator = explicit_owner(offer), explicit_owner(challenge)
    if (not speaker or not demonstrator or speaker == demonstrator or not demonstration
            or not bare(agreement) or demonstrator != explicit_owner(departure)
            or not OFFERS_TO_ACCOMPANY.fullmatch(offer.words()) or not NEAT_RIGHT.fullmatch(demonstration.words(0))
            or not CHALLENGES_COMPANION.search(challenge.words()) or not HESITATES_TO_AGREE.fullmatch(agreement.words())
            or not SEES_THE_OTHER_AROUND.search(departure.words())):
        return
    if proof := sequence.proof(pos - 7, pos + 3, scene, {speaker, demonstrator}):
        yield assignments(speaker, row, agreement), proof, ()


def witnessed_cavern_and_training_dialogue(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from decides_to_wait_by_napping(sequence, pos, scene, row)
            yield from responds_to_the_companions_demonstration(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 2):
            yield from explains_the_scorched_hoodie(sequence, pos, scene, row)



ASKS_AFTER_THE_OTHER = re.compile(r'you (?:all right|alright|okay)\?', re.I)
BOTH_EXHAUSTED_BY_HEAT = re.compile(
    rf'(?:He|She) came out sweating and panting\.[ \t]+(?:He|She) felt a little dizzy\.[ \t]+'
    rf'(?P<name>{REPORT_NAME}) was in pretty much the same shape[—–]')
FIRST_PERSON_RECOVERY = re.compile(r"I(?:[’\x27]m| am) good![ \t]+Just[.… ]+a little tender[.!]", re.I)
LOOKS_AT_THE_FLOW = re.compile(r'(?:He|She) looked out at the (?:lava )?falls? pouring over [^.!?]+\.[ \t]*')
INVITES_TO_TRY_FIRST = re.compile(r'(?:Do you )?want to try it first\?', re.I)
STOPS_AFTER_BURN = re.compile(r"\bI(?:[’\x27]m| am) done getting burnt\b", re.I)
AGREES_TO_LEAVE_COMPANION = re.compile(r'Suit yourself[.!]', re.I)
SHRUGS_AFTER_THE_OTHER_PREPARES = re.compile(
    r'[ \t]*(?:She|He) plucked out a handful of [^.!?]+\.[ \t]+(?P<actor>He|She) shrugged,[ \t]*')
GOES_ON_ALONE = re.compile(r'Which left (?:him|her) to try the (?:lava[- ]falls?|waterfall)\.')
STRUGGLES_TO_HOLD_THE_ATTACK = re.compile(
    rf'\b(?P<name>{REPORT_NAME}) was flailing a little\.[ \t]+(?:He|She) could hardly distinguish\b')

WAITS_FOR_OTHER_TO_WAKE = re.compile(
    rf'(?P<name>{REPORT_NAME}) was sitting against [^.!?]+ when '
    rf'(?P<patient>{REPORT_NAME}) (?:woke(?: up)?|awoke|stirred)\.')
RELIEF_AT_AWAKENING = re.compile(r'[ \t]*Relief flooded (?P<patient>him|her)\.')
REQUESTS_ROOM_FOR_OTHERS = re.compile(r'\bCan we (?:absorb|take in|accommodate) everyone who wants to come\?', re.I)
NODS_FIRMLY = re.compile(rf'(?P<name>{REPORT_NAME}) nodded firmly\.')
RESPONDS_TO_REASSURING_NOD = re.compile(r'[ \t]*(?P<actor>he|she) said\.[ \t]+(?:He|She) sighed\.')
EXPRESSES_BRIEF_APPROVAL = re.compile(r'Good[,.!]', re.I)
ASKS_TO_STAND_BESIDE_HER = re.compile(
    rf'(?P<name>{REPORT_NAME}) asked (?:him|her) to stand beside (?:her|him) as [^.!?]+\.[ \t]+'
    r'(?:She|He) said (?:he|she) didn[’\x27]t need to do anything[—–]just stand there\.')
PURSES_LIPS_BEFORE_GUIDANCE = re.compile(
    rf'(?P<name>{REPORT_NAME}) pursed (?:her|his) lips, considering (?:him|her)\.[ \t]*')
ADVISES_TO_LOOK_NATURAL = re.compile(r'^try to look\b.*\bjust look like yourself[.!]', re.I)
CLARIFIES_LOOK = re.compile(r'Like what\?', re.I)


def checks_a_companion_after_both_are_hurt(sequence, pos, scene, row):
    report = tagged(row)
    if not report or row.before.strip() or not ASKS_AFTER_THE_OTHER.fullmatch(row.words()):
        return
    tired = BOTH_EXHAUSTED_BY_HEAT.match(sequence.text(pos - 1) or '')
    companion = person(sequence, scene, tired)
    recovery, invitation, reluctance = (sequence.row(pos+i, scene, count) for i, count in ((1, 1), (2, 1), (3, 3)))
    if (not companion or not bare(recovery) or not invitation or not bare(reluctance)
            or not FIRST_PERSON_RECOVERY.fullmatch(recovery.words())
            or not LOOKS_AT_THE_FLOW.fullmatch(invitation.before)
            or invitation.after.strip() or not INVITES_TO_TRY_FIRST.fullmatch(invitation.words())
            or not STOPS_AFTER_BURN.search(reluctance.words(1)) or not AGREES_TO_LEAVE_COMPANION.fullmatch(reluctance.words(2))
            or not GOES_ON_ALONE.match(sequence.text(pos + 5) or '')):
        return
    previous, last = reluctance.parts[1:]
    shrug = SHRUGS_AFTER_THE_OTHER_PREPARES.fullmatch(reluctance.text[previous['end']:last['start']])
    if not shrug or report['actor'].casefold() != shrug['actor'].casefold():
        return
    for index in range(pos - 2, max(-1, pos - 17), -1):
        actor = person(sequence, scene, STRUGGLES_TO_HOLD_THE_ATTACK.search(sequence.text(index) or ''))
        if actor and actor != companion:
            # A clump of the attacking swarm is part of the same fight.
            proof = sequence.proof(index, pos + 5, scene, {actor, companion}, nonparticipants={'another clump'})
            if proof:
                yield assignments(actor, row, invitation) + [(reluctance.quotes[2], actor)], proof, ()
            return


def wakes_to_a_watching_companion(sequence, pos, scene, row):
    if not bare(row) or not WAKING_QUESTION.fullmatch(row.words(0)) or not FIRST_PERSON.search(row.words(1)):
        return
    report = REPORT.fullmatch(gap(row))
    action = EMERGES_FROM_SLEEP.search(sequence.text(pos - 1) or '')
    bedside = WAITS_FOR_OTHER_TO_WAKE.fullmatch(sequence.text(pos - 2) or '')
    observed = sequence.row(pos + 1, scene, 1)
    if (not report or not action or not bedside or not observed or observed.before.strip()
            or not action[0].casefold().startswith(report['actor'].casefold() + ' ')
            or not AWAKE_ACKNOWLEDGMENT.fullmatch(observed.words())
            or not RELIEF_AT_AWAKENING.fullmatch(observed.after)):
        return
    observer = person(sequence, scene, bedside)
    awakened = addressed_owners(bedside['patient'], sequence.names(scene))
    if observer and len(awakened) == 1 and observer not in awakened:
        if proof := sequence.proof(pos - 2, pos + 1, scene, {observer, *awakened}):
            yield assignments(next(iter(awakened)), row), proof, ()


def accepts_a_companions_reassuring_nod(sequence, pos, scene, row):
    if row.before.strip() or not EXPRESSES_BRIEF_APPROVAL.fullmatch(row.words()):
        return
    report = RESPONDS_TO_REASSURING_NOD.match(row.after)
    question = sequence.row(pos - 2, scene, 1)
    asker = explicit_owner(question)
    nodder = person(sequence, scene, NODS_FIRMLY.fullmatch(sequence.text(pos - 1) or ''))
    if (report and asker and nodder and asker != nodder and REQUESTS_ROOM_FOR_OTHERS.fullmatch(question.words())
            and compatible(sequence.roles[asker], report['actor'])
            and (proof := sequence.proof(pos - 2, pos, scene, {asker, nodder}))):
        yield assignments(asker, row), proof, ()


def coaches_a_companion_before_a_reception(sequence, pos, scene, row):
    if row.after.strip() or not ADVISES_TO_LOOK_NATURAL.fullmatch(row.words()):
        return
    speaker = person(sequence, scene, PURSES_LIPS_BEFORE_GUIDANCE.fullmatch(row.before))
    setup = person(sequence, scene, ASKS_TO_STAND_BESIDE_HER.fullmatch(sequence.text(pos - 2) or ''))
    clarification = sequence.row(pos + 1, scene, 1)
    if (speaker and setup == speaker and bare(clarification) and CLARIFIES_LOOK.fullmatch(clarification.words())
            and (proof := sequence.proof(pos - 2, pos + 1, scene, {speaker}))):
        yield assignments(speaker, row), proof, ()


def witnessed_companion_check_ins(sequence):
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(pos, scene, 1):
            yield from checks_a_companion_after_both_are_hurt(sequence, pos, scene, row)
            yield from accepts_a_companions_reassuring_nod(sequence, pos, scene, row)
            yield from coaches_a_companion_before_a_reception(sequence, pos, scene, row)
        elif row := sequence.row(pos, scene, 2):
            yield from wakes_to_a_watching_companion(sequence, pos, scene, row)
