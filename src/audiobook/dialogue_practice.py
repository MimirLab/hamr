"""Carry a witnessed partner through questions, practice, and narrated reactions."""

import re

from .cast_sequence import assignments, bare, tagged
from .character_review import QUESTIONED_ACTION_REPLY
from .dialogue_actions import REPORT_NAME
from .dialogue_lessons import explicit_owner
from .dialogue_reactions import gap
from .dialogue_role_exchanges import person


INVITES_PARTNER = re.compile(r"\byou can (?:come along|join me|come with me)\b",re.I)
ROLLS_EYES = re.compile(r'She rolled her eyes\.[ \t]*')
TEAMWORK = re.compile(r'\b(?:teamwork|working together|working with others)\b',re.I)
BEAMS = re.compile(r'She beamed\.[ \t]*')
PLEASED = re.compile(r'(?:awesome|excellent|great)[.!]',re.I)
AFFIRMS = re.compile(r'(?:yeah|yes|right)[,.!]',re.I)
MUTTERS = re.compile(r'[ \t]+he (?:muttered|murmured)\s*,[ \t]*')
HAD_VISITED = re.compile(rf'(?P<name>{REPORT_NAME}) had been to (?:an?|the)\b')
QUESTIONING_LOOK = re.compile(rf'(?P<name>{REPORT_NAME}) (?:shot|gave) her a questioning look\.')
CLOCK_ADVANCES = re.compile(
    r"[‘\x27](?P<echo>[A-Za-z][a-z ]{2,24})[’\x27] turned out to be (?:at least )?(?:\d+|[a-z]+) (?:minutes?|hours?)\b",re.I)
SQUIRMS = re.compile(r'She squirmed(?: a little)?\.[ \t]*')
ASKS_METHOD = re.compile(r'how (?:were|are|did|do) you\b',re.I)
OWNS_TECHNIQUE = re.compile(r"that[’\x27]s my (?:law|technique|skill|method)[.!]",re.I)
CONFIRMS_TERM = re.compile(r"that[’\x27]s right[,.!]",re.I)
AFFIRMS_PROUDLY = re.compile(r'[ \t]+she said proudly\.[ \t]*')
ASKS_LEARNING = re.compile(r"how(?:[’\x27]d| did) you (?:get|learn)\b",re.I)
DESCRIBES_LEARNING = re.compile(r'you (?:learn|practice|use)\b',re.I)
HAD_ADVANTAGE = re.compile(r"it[’\x27]s mostly my\b",re.I)
GIVES_EXAMPLE = re.compile(r"can[’\x27]t \w+\b[^.!?]{3,105}\bby\b",re.I)
COMPARES_RESULT = re.compile(r'(?:major|advanced|this|that) is much better\b',re.I)
OFFERS_PRACTICE = re.compile(r"\blet me show you\b.*\blet[’\x27]s have a spar\b",re.I)
LIMITS_PRACTICE = re.compile(r'\b(?:keep it to|at most|no more than) \d+%(?!\d)',re.I)
PRACTICE_INVITATION_REPORT = re.compile(r'[ \t]+she said(?:, grinning(?: playfully)?)?\.[ \t]*')
QUICK_REPORT = re.compile(r'[ \t]+she said quickly\.[ \t]*')
INTRODUCES_TRACKER = re.compile(
    rf'(?P<name>{REPORT_NAME}) might have her [^.!?]{{3,70}}, but (?P<partner>{REPORT_NAME}) was still yet to be convinced'
    r' she was worth much as a tracker\.')
SHAKES_HEAD = re.compile(r'She shook her head\.[ \t]*')
CHEWS_LIP = re.compile(r'She chewed her lip\.[ \t]*')
SEARCH_WORRY = re.compile(r"\bwe[’\x27]re missing something\b",re.I)


def accepts_a_companion(sequence,pos,scene,invitation):
    host = explicit_owner(invitation)
    complaint,reaction = (sequence.row(pos+i,scene,1) for i in (-1,1))
    if (not host or not complaint or not reaction or complaint.after.strip() or reaction.after.strip()
            or not ROLLS_EYES.fullmatch(complaint.before) or not TEAMWORK.search(complaint.words())
            or not BEAMS.fullmatch(reaction.before) or not PLEASED.fullmatch(reaction.words())):
        return
    for index in range(pos-2,max(-1,pos-9),-1):
        group = sequence.turns.get(index,())
        if not group:
            continue
        companion = explicit_owner(sequence.row(index,scene,len(group)))
        if companion and companion!=host:
            if proof:=sequence.proof(index,pos+1,scene,{host,companion}):
                yield assignments(companion,complaint,reaction),proof,()
            return


def acknowledges_an_observation(sequence,pos,scene,reply):
    prompt = sequence.row(pos-1,scene,2)
    observer = explicit_owner(prompt)
    if not observer or not prompt.words(0).endswith('?'):
        return
    first,second = reply.parts
    if (reply.before.strip() or reply.after.strip()
            or not MUTTERS.fullmatch(reply.text,first['end'],second['start'])):
        return
    visitor = person(sequence,scene,HAD_VISITED.match(sequence.text(pos-7) or ''))
    if visitor and visitor!=observer and (proof:=sequence.proof(pos-7,pos,scene,{visitor,observer})):
        yield [(reply.quotes[0],visitor)],proof,()


def partners_after_a_delay(sequence,pos,scene,advance):
    if pos<13 or not re.fullmatch(r'(?:\*\s*){3,}',sequence.blocks[pos-1].source.strip()):
        return
    earlier = sequence.scenes[sequence.blocks[pos-2].id]
    last = sequence.row(pos-2,earlier,1)
    announcement = sequence.row(pos-4,earlier,2)
    teacher = explicit_owner(announcement)
    learner = person(sequence,earlier,QUESTIONING_LOOK.fullmatch(sequence.text(pos-13) or ''))
    if (earlier==scene or not last or not teacher or not learner or teacher==learner
            or advance['echo'].casefold() not in last.words().casefold()
            or not (proof:=sequence.proof(pos-13,pos-2,earlier,{teacher,learner}))):
        return
    return teacher,learner,proof


def explains_a_practice_skill(sequence,pos,scene,advance):
    pair = partners_after_a_delay(sequence,pos,scene,advance)
    if not pair:
        return
    teacher,learner,opening = pair
    modest,asks,explains,echo,confirms,learns,lesson,reacts,answer = (
        sequence.row(pos+i,scene,count) for i,count in ((2,1),(3,1),(4,1),(5,1),(6,1),(7,1),(8,1),(9,2),(10,1)))
    if (not modest or not asks or not confirms or not reacts or not asks.before.strip()
            or not all(bare(row) for row in (explains,echo,learns,lesson,answer))
            or not SQUIRMS.fullmatch(modest.before) or not ASKS_METHOD.match(asks.words())
            or not OWNS_TECHNIQUE.match(explains.words()) or not echo.words().endswith('?')
            or echo.words()[:-1].casefold() not in explains.words().casefold()
            or not CONFIRMS_TERM.fullmatch(confirms.words()) or not AFFIRMS_PROUDLY.fullmatch(confirms.after)
            or not ASKS_LEARNING.match(learns.words()) or not DESCRIBES_LEARNING.match(lesson.words())
            or not (report:=tagged(reacts)) or report['actor'].casefold()!='he'
            or not ASKS_LEARNING.match(reacts.words()) or not HAD_ADVANTAGE.match(answer.words())
            or not (proof:=sequence.proof(pos,pos+10,scene,{teacher,learner}))):
        return
    yield [*assignments(teacher,modest,explains,confirms,lesson,answer),
           *assignments(learner,asks,echo,learns,reacts)],opening+proof,()

    example,compare,invite,limits = (sequence.row(pos+i,scene,count) for i,count in ((12,1),(14,1),(15,2),(17,3)))
    if (bare(example) and compare and invite and limits and GIVES_EXAMPLE.match(example.words())
            and COMPARES_RESULT.match(compare.words()) and OFFERS_PRACTICE.search(invite.words())
            and PRACTICE_INVITATION_REPORT.fullmatch(gap(invite))
            and LIMITS_PRACTICE.search(limits.words(1))
            and QUICK_REPORT.fullmatch(limits.text,limits.parts[0]['end'],limits.parts[1]['start'])
            and (ending:=sequence.proof(pos+11,pos+17,scene,{teacher,learner}))):
        yield assignments(teacher,example,compare,invite,limits),opening+proof+ending,()


def spells_out_the_search_problem(sequence,pos,scene,row, *, scouting_followups=False):
    lead = INTRODUCES_TRACKER.match(sequence.text(pos-4) or '')
    tracker = person(sequence,scene,lead)
    repeats = sequence.row(pos+1,scene,1)
    if not tracker or not repeats or not CHEWS_LIP.fullmatch(repeats.before) or not SEARCH_WORRY.search(repeats.words()):
        return
    partner = sequence.names(scene).get(lead['partner'])
    if partner and partner!=tracker and (proof:=sequence.proof(pos-4,pos+1,scene,{tracker,partner})):
        yield assignments(tracker,row,repeats),proof,()
        if scouting_followups:
            yield from tracker_finds_the_entrance(sequence,pos+5,scene,tracker,partner)



MISSES_THE_OPENING = re.compile(r"wasn[’\x27]t ready[,.!]",re.I)
DODGE = re.compile(r'dodge[.!]',re.I)
KEEPS_GOING = re.compile(r"(?:no,[ \t]*)?don[’\x27]t stop[,.!]",re.I)
CRIES_OUT = re.compile(r'[ \t]+she (?:screamed|cried out), (?:doubling over|clutching)\b')
FEELS_READY = re.compile(r"I[’\x27]m (?:good|ready)[.!]",re.I)
ASKS_TO_RETRY = re.compile(r"let[’\x27]s go again\b",re.I)
FEMALE_REPORT = re.compile(r'[ \t]+she said,[ \t]*')
MALE_REPORT = re.compile(r'[ \t]+he said,[ \t]*')
ENDS_PRACTICE = re.compile(r"we[’\x27]re done[.!]",re.I)
RETRY = re.compile(r'try[.!]?[ \t]+again[.!]',re.I)
CLINGS_TO_PARTNER = re.compile(r'It was her\.[ \t]+She[’\x27]d\b')
PRACTICE_CONTINUES = re.compile(r'keep going[,.!]',re.I)
GRINNING_REPORT = re.compile(r'[ \t]+she said, grinning\.[ \t]*')
TAUNTS_PARTNER = re.compile(r'\bscared to hit a girl\?',re.I)
ASKS_FOR_CLARITY = re.compile(r'just ask me to hit harder\b',re.I)
SIGH = re.compile(r'He sighed\.[ \t]*')
REPLIES_IN_FRUSTRATION = re.compile(r'She threw him an exasperated look\.[ \t]*')
ASKS_FOR_FORCE = re.compile(r'(?:then hit )?harder[,.!]',re.I)
GRINS_AT_PARTNER = re.compile(r'\bshe was grinning at him\.[ \t]*$')
INVITES_TECHNIQUE = re.compile(r'add in (?:laws?|skills?) if you want[,.!]',re.I)
AIRY_REPORT = re.compile(r'[ \t]+she said airily\.')
PURRS = re.compile(r'[ \t]+she purred\.[ \t]*')
QUESTIONS_DELIVERY = re.compile(r'why are you saying it like that\?',re.I)
APOLOGIZES = re.compile(r'[.… \t]*sorry[,.!]',re.I)
CRINGING_REPORT = re.compile(r'[ \t]+she said, cringing\.[ \t]*')
ASKS_OTHER_SKILL = re.compile(r'\bwhat else can you do\?',re.I)
CONSIDERS = re.compile(r'She thought about it\.[ \t]*')
OFFERS_AMOUNT = re.compile(r'how much do you want to see\?',re.I)
SPECIFIES_AMOUNT = re.compile(r'give me \d+%[.!]',re.I)

FACES_COMPANION = re.compile(rf'He turned to face (?P<name>{REPORT_NAME}) with her arms crossed\.[ \t]*')
REACTS_TO_ESCAPE = re.compile(r'\byou got out of that (?:way )?too fast[.!]',re.I)
PRAISES_TRICK = re.compile(r'it was a good trick[,.!]',re.I)
EXPLAINS_MIRAGE = re.compile(r'\bthat was a pocket mirage\b',re.I)
BEGINS_TO_CHANGE = re.compile(r'\bShe snapped her fingers, and she started to warp\.')
SEES_ILLUSION = re.compile(r'Her skin\b.*\bhe knew it was an illusion\b',re.I)
ILLUSION_SPEAKS = re.compile(r'[ \t]+it said in a voice like [^.!?]+\.[ \t]*')
BACK_TO_NORMAL = re.compile(r'She shrank back to normal human size and sighed\.[ \t]*')
OFFERED_REPORT = re.compile(r'[ \t]+he offered\.[ \t]*')
RECALLS_FIGHT = re.compile(r'you said you fought\b',re.I)
DESCRIBES_DEFEAT = re.compile(r'\bhe (?:beat|defeated)\b[^.!?]{0,30}\bme\b',re.I)
ASKS_STRENGTH = re.compile(r'how strong is he\?',re.I)


def practises_after_an_injury(sequence,pos,scene,reply):
    teacher = explicit_owner(reply)
    if not teacher or not MISSES_THE_OPENING.fullmatch(reply.words(1)):
        return
    for anchor in range(pos-1,max(-1,pos-45),-1):
        if advance:=CLOCK_ADVANCES.match(sequence.text(anchor) or ''):
            pair = partners_after_a_delay(sequence,anchor,scene,advance)
            break
    else:
        return
    if not pair or pair[0]!=teacher:
        return
    _,learner,lead = pair
    people = {teacher,learner}
    why,continue_,cry,ready,stops,retry = (sequence.row(pos+i,scene,count)
                                         for i,count in ((-8,2),(-7,2),(-5,1),(4,3),(5,2),(7,1)))
    if (not all((why,continue_,cry,ready,stops,retry)) or not DODGE.fullmatch(why.words())
            or not (asks:=tagged(why)) or asks['actor'].casefold()!='he'
            or not KEEPS_GOING.fullmatch(continue_.words(0))
            or not (answers:=tagged(continue_)) or answers['actor'].casefold()!='she'
            or not CRIES_OUT.match(cry.after) or not FEELS_READY.fullmatch(ready.words(1))
            or not ASKS_TO_RETRY.match(ready.words()) or not ENDS_PRACTICE.fullmatch(stops.words())
            or not FEMALE_REPORT.fullmatch(ready.text,ready.parts[0]['end'],ready.parts[1]['start'])
            or not MALE_REPORT.fullmatch(gap(stops))
            or not RETRY.fullmatch(retry.words()) or not CLINGS_TO_PARTNER.search(retry.before)
            or not (proof:=sequence.proof(anchor,pos+7,scene,people))):
        return
    yield [*assignments(learner,why,stops),*assignments(teacher,continue_,cry,ready,retry)],lead+proof,()

    go,taunt,asks,answers,harder,invites,challenge = (sequence.row(pos+i,scene,count)
                                                    for i,count in ((15,2),(17,1),(18,1),(19,2),(20,1),(22,1),(24,1)))
    if (not all((go,taunt,asks,answers,harder,invites,challenge))
            or not PRACTICE_CONTINUES.fullmatch(go.words(0)) or not GRINNING_REPORT.fullmatch(gap(go))
            or not bare(taunt) or not TAUNTS_PARTNER.search(taunt.words())
            or not SIGH.fullmatch(asks.before) or not ASKS_FOR_CLARITY.match(asks.words())
            or not REPLIES_IN_FRUSTRATION.fullmatch(answers.before) or not ASKS_FOR_FORCE.fullmatch(answers.words())
            or not GRINS_AT_PARTNER.search(harder.before) or not ASKS_FOR_FORCE.fullmatch(harder.words())
            or not INVITES_TECHNIQUE.match(invites.words()) or not AIRY_REPORT.match(invites.after)
            or not ASKS_FOR_FORCE.fullmatch(challenge.words()) or not PURRS.fullmatch(challenge.after)
            or not (during:=sequence.proof(pos+8,pos+24,scene,people,nonparticipants={'another way'}))):
        return
    yield [*assignments(teacher,go,taunt,answers,harder,invites,challenge),
           *assignments(learner,asks)],lead+proof+during,()

    queries = sequence.row(pos+25,scene,1)
    apology = sequence.row(pos+26,scene,2)
    if (queries and apology and QUESTIONS_DELIVERY.fullmatch(queries.words())
            and APOLOGIZES.fullmatch(apology.words(0)) and CRINGING_REPORT.fullmatch(gap(apology))
            and (response:=sequence.proof(pos+25,pos+26,scene,people))):
        yield assignments(teacher,apology),lead+proof+during+response,()

    asks,offer,amount = (sequence.row(pos+i,scene,1) for i in (28,29,30))
    if (bare(asks) and offer and bare(amount) and ASKS_OTHER_SKILL.search(asks.words())
            and CONSIDERS.fullmatch(offer.before) and OFFERS_AMOUNT.fullmatch(offer.words())
            and SPECIFIES_AMOUNT.match(amount.words())
            and (ending:=sequence.proof(pos+25,pos+30,scene,people))):
        yield [*assignments(learner,asks,amount),*assignments(teacher,offer)],lead+proof+during+ending,()


def demonstrates_an_illusion(sequence,pos,scene,reaction):
    illusionist = person(sequence,scene,FACES_COMPANION.fullmatch(reaction.before))
    responds = sequence.row(pos+1,scene,2)
    considers = sequence.row(pos+15,scene,2)
    listener = explicit_owner(considers)
    if (not illusionist or not listener or illusionist==listener or not responds
            or not REACTS_TO_ESCAPE.search(reaction.words()) or not PRAISES_TRICK.fullmatch(responds.words(0))
            or not ASKS_STRENGTH.fullmatch(considers.words(0))
            or not (reply:=tagged(responds)) or reply['actor'].casefold()!='he'
            or not (proof:=sequence.proof(pos,pos+15,scene,{illusionist,listener}))):
        return
    yield [*assignments(illusionist,reaction),(responds.quotes[0],listener)],proof,()
    first_form,changes,voice,replies,returns = (
        sequence.row(pos+i,scene,count) for i,count in ((4,2),(5,1),(6,2),(7,1),(9,1)))
    if (first_form and voice and replies and returns and changes is None
            and EXPLAINS_MIRAGE.search(first_form.words())
            and BEGINS_TO_CHANGE.search(first_form.after)
            and SEES_ILLUSION.match(sequence.text(pos+5) or '')
            and ILLUSION_SPEAKS.fullmatch(gap(voice)) and OFFERED_REPORT.fullmatch(replies.after)
            and BACK_TO_NORMAL.fullmatch(returns.before)):
        yield [*assignments(illusionist,voice),*assignments(listener,replies)],proof,()
    asks,answer = (sequence.row(pos+i,scene,1) for i in (13,14))
    if bare(asks) and bare(answer) and RECALLS_FIGHT.match(asks.words()) and DESCRIBES_DEFEAT.search(answer.words()):
        yield assignments(illusionist,answer),proof,()



FOLLOWS_GAZE = re.compile(rf'(?P<name>{REPORT_NAME}) followed (?:his|her) gaze(?:,? and)?[.… \t]+')
NOTICES_CLUE = re.compile(r'[.… \t]*wait,', re.I)
CONNECTS_TREMORS = re.compile(r'\bI should be able to sense the tremors\b', re.I)
PALMS_FACE = re.compile(r'(?:She|He) groaned, palming (?:her|his) face\.[ \t]*')
SELF_REPROACH = re.compile(r"\bI[’\x27]m not usually this (?:thick|slow|dense)\b", re.I)
FOLLOWS_REASONING = re.compile(r'(?:He|She) caught (?:her|his) drift\.[ \t]*')
INFERS_ANSWER = re.compile(r"wait[.!][ \t]+you[’\x27]re saying[—–]", re.I)
INDICATES_BELOW = re.compile(r"they[’\x27]re down there[.!]", re.I)
MOVES_TOGETHER = re.compile(r'[ \t]+They stared at each other\. Then together\b')
TAKES_FIRST_STEP = re.compile(rf'First thing (?P<name>{REPORT_NAME}) did was\b')

WARNS_DESTRUCTION = re.compile(r'\byou have to (?:destroy|break)\b', re.I)
ADDRESSES_URGENTLY = re.compile(rf'(?P<name>{REPORT_NAME})[!,]')
WALKS_BACK = re.compile(r'Then (?:he|she) started walking back to (?:her|him)\.')
ASKS_TO_HAND_ITEM = re.compile(r'hand me\b', re.I)
ITEM_REQUEST_REPORT = re.compile(r'[ \t]+he said[,.][ \t]*')
ADDRESSEE_OBJECTS = re.compile(rf'(?P<name>{REPORT_NAME}),[ \t]+what the hell are you[—–]')
ASKS_ABOUT_GAMES = re.compile(r'(?:do )?you play video games\?', re.I)
KNOWS_A_LITTLE = re.compile(r'a little\?', re.I)
EXPLAINS_FARMING = re.compile(r'have you heard about this thing called farming\?', re.I)
FACE_IN_HANDS = re.compile(r'[ \t]+(?:She|He) buried (?:her|his) face in (?:her|his) palms\.[ \t]*')


def tracker_finds_the_entrance(sequence, pos, scene, tracker, partner):
    explains, reproach, interruption, conclusion = (
        sequence.row(pos + offset,scene,count) for offset,count in ((0,2),(1,1),(2,1),(3,1)))
    gaze = FOLLOWS_GAZE.fullmatch(sequence.text(pos - 1) or '')
    lead = TAKES_FIRST_STEP.match(sequence.text(pos + 4) or '')
    if (not explains or person(sequence,scene,gaze) != tracker or person(sequence,scene,lead) != partner
            or explains.before.strip() or explains.after.strip() or not NOTICES_CLUE.fullmatch(explains.words(0))
            or not FEMALE_REPORT.fullmatch(gap(explains)) or not CONNECTS_TREMORS.search(explains.words())
            or not reproach or not PALMS_FACE.fullmatch(reproach.before) or not SELF_REPROACH.search(reproach.words())
            or not interruption or not FOLLOWS_REASONING.fullmatch(interruption.before)
            or not INFERS_ANSWER.fullmatch(interruption.words()) or not conclusion or conclusion.before.strip()
            or not INDICATES_BELOW.fullmatch(conclusion.words()) or not MOVES_TOGETHER.match(conclusion.after)):
        return
    if proof := sequence.proof(pos - 1,pos + 4,scene,{tracker,partner}):
        yield [*assignments(tracker,explains,reproach,conclusion), *assignments(partner,interruption)],proof,()


def fighters_consider_farming(sequence,pos,scene,ask):
    greeting, warning, takes_item, protest, reply, explains, reacts = (
        sequence.row(pos+offset,scene,count) for offset,count in ((-12,2),(-8,2),(-4,2),(-1,1),(1,1),(2,1),(3,1)))
    companion = explicit_owner(warning)
    if (not companion or not greeting or explicit_owner(greeting)!=companion
            or not WARNS_DESTRUCTION.search(warning.words(0))
            or not WALKS_BACK.fullmatch(sequence.text(pos-6) or '') or not takes_item
            or not ASKS_TO_HAND_ITEM.match(takes_item.words(0)) or not ITEM_REQUEST_REPORT.fullmatch(gap(takes_item))
            or not bare(protest) or not bare(ask) or not bare(reply) or not KNOWS_A_LITTLE.fullmatch(reply.words())
            or not bare(explains) or not EXPLAINS_FARMING.fullmatch(explains.words())
            or not reacts or not FACE_IN_HANDS.fullmatch(reacts.after)):
        return
    actor = person(sequence,scene,ADDRESSES_URGENTLY.fullmatch(greeting.words(0)))
    if (actor and actor!=companion and person(sequence,scene,ADDRESSEE_OBJECTS.fullmatch(protest.words()))==actor
            and (proof:=sequence.proof(pos-12,pos+3,scene,{actor,companion}))):
        yield [*assignments(actor,ask,explains), *assignments(companion,reply)], proof, ()


PRACTICE_READER_REPORT = re.compile(
    rf"[ \t]*said (?P<name>{REPORT_NAME}),[ \t]+(?:polishing|adjusting|straightening|tightening)"
    r" (?P<possessive>his|her) [^.!?\"“”]{2,95}\.[ \t]*")
STUDIED_OPPONENT = re.compile(r"I(?:[’']ve| have) (?:studied|watched|reviewed)\b", re.I)
IMITATES_OPPONENT = re.compile(r"I can (?:emulate|imitate|reproduce) (?:his|her|their) style\b", re.I)
RECALLS_PRACTICE = re.compile(r"since we last (?:fought|sparred|trained),", re.I)


def explains_preparing_for_practice(sequence, pos, scene, opening):
    coach = explicit_owner(opening)
    reply = sequence.row(pos + 1, scene, 2)
    if (not coach or not reply or opening.before.strip() or opening.after.strip() or reply.after.strip()
            or not (report:=PRACTICE_READER_REPORT.fullmatch(gap(opening)))
            or person(sequence, scene, report)!=coach
            or not IMITATES_OPPONENT.match(opening.words(1))
            or not (reaction:=QUESTIONED_ACTION_REPLY.fullmatch(reply.before))
            or sequence.names(scene).get(reaction['speaker'])!=coach
            or not (partner:=sequence.names(scene).get(reaction['listener'])) or partner==coach
            or not (tag:=tagged(reply)) or tag['actor'].casefold()!={'his':'he','her':'she'}[report['possessive']]
            or not RECALLS_PRACTICE.match(reply.words(0))):
        return
    if proof := sequence.proof(pos, pos + 1, scene, {coach, partner}):
        yield [(opening.quotes[1], coach), *assignments(coach, reply)], proof, ()


def witnessed_practice_dialogue(sequence, *, scouting_followups=False, explains_preparation=False):
    for pos,quotes in sequence.turns.items():
        scene = quotes[0]['scene']
        source = sequence.text(pos) or ''
        if advance:=CLOCK_ADVANCES.match(source):
            yield from explains_a_practice_skill(sequence,pos,scene,advance)
        elif (row:=sequence.row(pos,scene,3)) and MISSES_THE_OPENING.fullmatch(row.words(1)):
            yield from practises_after_an_injury(sequence,pos,scene,row)
        elif row:=sequence.row(pos,scene,2):
            if AFFIRMS.fullmatch(row.words(0)):
                yield from acknowledges_an_observation(sequence,pos,scene,row)
            elif explains_preparation and STUDIED_OPPONENT.match(row.words(0)):
                yield from explains_preparing_for_practice(sequence,pos,scene,row)
        elif row:=sequence.row(pos,scene,1):
            if INVITES_PARTNER.search(row.words()):
                yield from accepts_a_companion(sequence,pos,scene,row)
            elif FACES_COMPANION.fullmatch(row.before):
                yield from demonstrates_an_illusion(sequence,pos,scene,row)
            elif SHAKES_HEAD.fullmatch(row.before):
                yield from spells_out_the_search_problem(sequence,pos,scene,row,scouting_followups=scouting_followups)
            elif scouting_followups and ASKS_ABOUT_GAMES.fullmatch(row.words()):
                yield from fighters_consider_farming(sequence,pos,scene,row)
