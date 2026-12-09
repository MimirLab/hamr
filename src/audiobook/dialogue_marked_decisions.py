"""Read an authored reaction when its speaker is established by the surrounding action."""

import re

from .core import digest
from .dialogue_analysis import visible_source
from .dialogue_context import addressed_owners, compatible, named_roles, narration_index, protected_ownership
from .dialogue_exchange import VISIT_BREAK
from .dialogue_explanations import Paragraph, _body_source, _paragraph_proof, _uninterrupted_proof
from .dialogue_identity import heading, person_name
from .dialogue_self_report import (
    ACTOR, action_ability_title, continuing_thought_subject, part, ranked_invocation_owner, skill_key, usable,
)
from .dialogue_visits import ENTRY


RETORT = re.compile(r'(?:heal|block|dodge) that\.[ \t]+(?:stupid|damned) [a-z]+[.!]',re.I)
GLARES = re.compile(rf'(?P<name>{ACTOR}) glared at (?:the|those) [a-z]+\.[ \t]*')
THEY_FLED = re.compile(r'They (?:flew|ran|fled) away (?:screaming|shrieking)\.')
THAT_IS_WHAT_I_THOUGHT = re.compile(r"that[’\x27]s what I thought[.!]",re.I)
TAKES_THE_CHANCE = re.compile(r"(?:ah[, ]+)?fuck it[.!]",re.I)
GATHERS_WORDS = re.compile(
    r'(?:he|she) paused\.[ \t]+(?:He|She) wasn[’\x27]t sure how to say this (?:either|yet)[—–][ \t]*$')
STARTS_TO_SPEAK = re.compile(rf'(?P<name>{ACTOR}) (?:frowned|hesitated)\.[ \t]+(?:He|She) wasn[’\x27]t sure how to say')
LET_GO = re.compile(r'let[’\x27]s go[.!]',re.I)
READIES_FISTS = re.compile(r'(?P<actor>He|She) put up (?P<possessive>his|her) fists\.[ \t]*')
MATCHING_FISTS = re.compile(
    rf'\b(?:fists|hands) of its own, [^.!?]{{3,40}} the size of (?P<name>{ACTOR})[’\x27]s[,.]')
ENCROACHES_ALONE = re.compile(
    r'(?P<actor>He|She) was (?:already )?(?:striding|walking|heading) [^.!?]{6,85}\.'
    r'[ \t]*["“]Don[’\x27]t interfere\.[”"][ \t]*')
OPPONENT_MEETS_APPROACH = re.compile(r'It (?:rose|turned|stepped forward) to meet (?P<other>him|her)\b')
CONTEMPLATES_APPROACH = re.compile(r'(?P<actor>He|She) (?:supposed|thought|decided)\b')
MARCHES = re.compile(r'(?:He|She) marched toward (?:the|those) (?:monsters|creatures|enemies)\.[ \t]*')
LIGHTS_FISTS = re.compile(r'[ \t]*(?:He|She) set (?:his|her) fists on fire\.')
LEADS = re.compile(rf'(?P<name>{ACTOR}) (?:smiled|grinned)\.[ \t]*["“]Don[’\x27]t interfere\.')
HESITATION = re.compile(r'["“](?:um|uh|er)[—–]["”]',re.I)
OATH = re.compile(r'(?:ah[, ]+)?(?:shit|damn)[.!]',re.I)
BAILS = re.compile(r'[ \t]*(?:alright|okay|all right)[.!][ \t]+time to (?:bail|go|leave)[.!]',re.I)
STRUGGLES_FREE = re.compile(rf'(?P<name>{ACTOR}) (?:flexed|strained), [^.!?]{{6,85}}\btrying to (?:force|pry) open')
HEALTH_READING = re.compile(r'(?:Warning! )?Health under \d+%[!.]?',re.I)
HIS_PLAN = re.compile(r'(?:So )?(?:his|her) plan was:[ \t]*',re.I)
NEEDS_A_PLAN = re.compile(r'\b(?P<actor>he|she) needed a plan\b',re.I)
IN_DANGER = re.compile(rf'(?P<name>{ACTOR}) was getting dangerously close to \d+%\.')
TRIES_AGAIN = re.compile(r"(?:(?:now[, ]+|okay[.!][ \t]+))?let[’\x27]s try again[.!]",re.I)
PUSHES_AWAY = re.compile(r'\b(?:he|she) shoved (?:himself|herself) right off\b[^.!?]{2,90}\.[ \t]*$')
LASHES_BACK = re.compile(r'[ \t]*(?:He|She) lashed it with (?:a|the) (?:chain|whip)\b')
SIGHS = re.compile(r'[ \t]+(?:sighed|groaned)\.[ \t]*')
WILLS_WEAPON = re.compile(r'\b(?P<actor>he|she) willed (?:the|his|her) [\w -]{3,30} away\.',re.I)
MEETS_ATTACK = re.compile(r'This time,[ \t]+when [^.!?]{6,90}\b(?:he|she) blasted it with (?:an?|the) [^.!?]{2,42}\.')
GAMBLES = re.compile(r'[ \t]*(?:He|She) had to go for it\.[ \t]+(?:He|She) rolled the dice\.')
FEELS_DANGER = re.compile(rf'\bAs a [^.!?,]{{4,80}}, (?P<name>{ACTOR}) felt (?:his|her) life\b')
ADVICE = re.compile(rf'(?P<name>{ACTOR}) wanted (?:him|her) to run if things got dire\.')
CLOSE = re.compile(r'(?:But )?(?:he|she) was so close\.',re.I)
STARTS_ATTACK = re.compile(r'(?:He|She) started up (?:an?|the) [A-Z][a-z-]+\.')
TOO_SLOW = re.compile(r'\b(?:he|she) was just too slow\.[ \t]*$',re.I)
STEPS_OUT = re.compile(rf'The instant (?P<name>{ACTOR}) stepped out of\b')
QUESTIONS_IMPOSSIBILITY = re.compile(r'Could (?:he|she) [^!?]{3,75}underwater\?[ \t.….]+Logically, the answer was no\.')
READIES_WEAPON = re.compile(r'(?:He|She) got out (?:his|her) [A-Z][a-z-]+\.')
NAMED_THEORY = re.compile(rf'(?P<name>{ACTOR}) had a theory\.')
REJECTS_LOGIC = re.compile(r'\bthrow all logic out the window\b',re.I)
CONTINUED_ACTION = re.compile(r'(?:His|Her) [A-Z][a-z-]+ began to spin\.[ \t]+Essence gushed through (?:him|her)\b')

COUNTS_FRUIT = re.compile(r'how many more (?:fruit|berries|apples|pears) are on this tree\?', re.I)
WALKS_AND_COUNTS = re.compile(r'[ \t]*He walked around the back of it, counting\.')
LEVEL_NOTICE = re.compile(r'Essence Level [0-9]+[ \t]*(?:->|→)[ \t]*[0-9]+')
LEVEL_AFTER_THE_LAST = re.compile(
    r'When he downed the last fruit, and saw his level rise to (?P<level>\d+), he got another pop-up\.')
CHECKS_STATS = re.compile(r'He checked his stats:')
REREADS_NUMBERS = re.compile(rf'(?P<name>{ACTOR}) reread the numbers\.[ \t]+Then again\.')
COMPARES_BONUS = re.compile(r'He thought about\b[^.!?]{5,69}\bgranting a \d+% boost\b[^.!?]{5,60}\.[ \t]+')
NUMERICAL_SURPRISE = re.compile(r'(?P<thought>\d+%\?[ \t]+\d+%\?!)')
DISCOVERY_QUESTION = re.compile(r'what(?: the [a-z]+)? did I just get\?', re.I)
REELS = re.compile(r'[ \t]*He was reeling\.')
FIRST_THOUGHT_CUE = re.compile(r'His first thought was,[ \t]*')
SECOND_THOUGHT_CUE = re.compile(r'[ \t]*His second was[—–]')
WOULD_HELP = re.compile(r"this (?:sure )?would[’\x27]ve been useful before\b", re.I)
STILL_GRINNING = re.compile(r'He was still grinning as he got the notification\.')
SKILL_LEARNED = re.compile(r'Skill Learned!')
FIGHT_OVER = re.compile(r'[A-Z][\w -]{2,70} has been slain!')
LAST_ACTION = re.compile(r'The [a-z-]{2,40} bucked one last time\.')
FIGHTER_REACTS = re.compile(rf'\bso hard (?P<name>{ACTOR}) was shocked\b')
ENDS_THE_FIGHT = re.compile(r"let[’\x27]s end this[.!]", re.I)
MONSTER_PROFILE = re.compile(r'[A-Z][\w -]{2,60} \(Monster\)')
LEVEL_PROFILE = re.compile(r'Essence Level [0-9]+')
CHARGES = re.compile(r'He dashed straight for it\.')
LEAPS_AT_IT = re.compile(rf'(?P<name>{ACTOR}) leapt for one, swiped at it\.')
COUNTS_REVOLUTIONS = re.compile(r'Around the [a-z\d-]{2,18} revolution, he thought,[ \t]*')
APPROVES_PROGRESS = re.compile(r'good enough[.!]', re.I)
SPINS_ATTACK = re.compile(r'With a spin he got his [A-Z][a-z]+ sparking again\.')
ENTERS_LAIR = re.compile(r'He waded into the lair\.')
BORROWS_TACTIC = re.compile(rf'Maybe he could take a page out of {ACTOR}[’\x27]s book\.')
POCKETS_ITEM = re.compile(rf'(?P<name>{ACTOR}) pocketed it happily\.')
SELF_REMINDER = re.compile(
    r"(?P<thought>Best not to involve himself in other people[’\x27]s [a-z ]{3,38})"
    r',[ \t]+he told himself yet again, like a mantra\.')
LOOKS_AT_OTHER = re.compile(rf'(?:^|[.…!?] )(?P<name>{ACTOR}) looked at her\.')
FEELS_TORN = re.compile(r'He stood there, torn\.')
RESTLESS = re.compile(r'He was getting a little itchy, which was a bad sign\.')


TRIES_NEW_SKILL = re.compile(r"let[’\x27]s try (?:out )?(?:the|this) new (?:thing|skill|move)\.",re.I)
SKILL_TITLE_AFTER_DECISION = re.compile(r'[ \t]+(?P<title>[A-Z][\w’\x27-]*(?: [A-Z][\w’\x27-]*){0,4})\.')
THROWS_THE_WEAPON = re.compile(
    r'[ \t]*(?P<actor>He|She) (?:grabbed|gripped|took up) (?P<possessive>his|her) '
    r'(?:[Cc]hains|[Aa]xes|[Ss]word|[Ss]pear) and threw\b')
READIES_THE_WEAPON = re.compile(
    r'(?P<actor>He|She) (?:summoned|readied) (?P<possessive>his|her) (?:[Cc]hains|[Aa]xes|[Ss]word|[Ss]pear)\.')
CONFIRMED_TURN = re.compile(
    rf'[”"][ \t]+(?:repeated|answered|replied|said|grunted) (?P<name>{ACTOR})\b|'
    rf'[”"][ \t]+(?P<speaker>{ACTOR}) (?:repeated|answered|replied|said|grunted)\b')
SUFFOCATES_IN_SWARM = re.compile(
    r'^They were getting in (?P<possessive>his|her) nose\. They were getting in (?P=possessive) eyes, '
    r'(?P=possessive) ears,[^“”"\r\n]{5,150}\b(?P<actor>He|She) started to gag\.[ \t]*$')
CUTS_THROUGH_SWARM = re.compile(r'[ \t]*It (?:ripped|tore|burned|cut) out a chunk of them\.')
URGENT_SWARM = re.compile(r'Then they (?:rushed|swarmed) (?:him|her) all at once\.')
NAMED_SKILL_ELEMENT = re.compile(r'[ \t]*(?P<title>[A-Z][a-z]+)\.[ \t]*$')
SINGULAR_ACTOR = re.compile(r'\b(?:he|she)\b', re.I)
SOURCE_QUOTES = re.compile(r'["“”]')


def skill_dialogue_actor(text,names):
    if match := CONFIRMED_TURN.search(text):
        owners = addressed_owners(match['name'] or match['speaker'],names)
        if len(owners)==1:
            return next(iter(owners))


def applied_skill_cue(blocks,index,span,scene,scenes,names,roles,occupied,skill_notices):
    """Keep a visibly marked decision or call with the fighter whose action produces it."""
    start,end = span
    text = visible_source(blocks[index])
    cue = text[start:end]
    prefix,tail = text[:start],text[end:]

    def nearby(offset):
        n = index+offset
        if 0<=n<len(blocks) and scenes[blocks[n].id]==scene and usable(blocks[n]):
            return visible_source(blocks[n])
        return ''

    if not prefix and TRIES_NEW_SKILL.fullmatch(cue):
        skill = SKILL_TITLE_AFTER_DECISION.match(tail)
        action = THROWS_THE_WEAPON.match(tail,skill.end()) if skill else None
        ready = READIES_THE_WEAPON.match(nearby(-3))
        notice = skill_notices.get(skill_key(skill['title'])) if skill else None
        if not (notice and notice[1]<index and action and ready
                and action['actor']==ready['actor'] and action['possessive']==ready['possessive']):
            return None
        owner = skill_dialogue_actor(nearby(-5),names)
        first = index-5
        selected = (start,end+skill.end())
        pronoun = action['actor'].casefold()
    elif cue.endswith('!'):
        notice = skill_notices.get(skill_key(cue[:-1]))
        swarm = SUFFOCATES_IN_SWARM.fullmatch(prefix)
        if (not notice or notice[1]>=index or not swarm or not CUTS_THROUGH_SWARM.match(tail)
                or not URGENT_SWARM.match(nearby(-1))):
            return None
        owner = skill_dialogue_actor(nearby(-8),names)
        first = index-8
        selected = span
        pronoun = swarm['actor'].casefold()
        if swarm['possessive'] != ('his' if pronoun=='he' else 'her'):
            return None
    elif LET_GO.fullmatch(cue) and MARCHES.fullmatch(prefix):
        ignites = LIGHTS_FISTS.match(tail)
        element = NAMED_SKILL_ELEMENT.fullmatch(tail,ignites.end()) if ignites else None
        learned = action_ability_title(nearby(1),nearby(2))
        if not element or not learned or not learned.startswith(element['title']+' '):
            return None
        if not HESITATION.fullmatch(nearby(-1)):
            return None
        if owner := role(names,LEADS.match(nearby(-2))):
            return (owner,(end+element.start('title'),end+element.end()),index-2,index+2),()
        return None
    else:
        return None

    if not owner or not compatible(roles[owner],pronoun):
        return None
    for row in blocks[first+1:index]:
        source = visible_source(row)
        if (row.id in occupied or scenes[row.id]!=scene or not usable(row) or SOURCE_QUOTES.search(source)
                or any(match[0].casefold()!=pronoun for match in SINGULAR_ACTOR.finditer(source))
                or any(actor!=owner for _,_,actor in narration_index(source,(),names,protect_titles=True))):
            return None
    return (owner,selected,first,index),notice


def role(sequence,match):
    if match:
        owners = addressed_owners(match['name'],sequence)
        if len(owners)==1:
            return next(iter(owners))


def marked_parts(block,text):
    for style in block.locator.get('inline_semantics',()):
        if (style['kind']=='font_style' and style.get('style') in ('italic','oblique')
                or style['kind']=='emphasis' and style.get('element')=='em'):
            start,end = style['source_start'],style['source_end']
            start += len(text[start:end])-len(text[start:end].lstrip())
            end = start+len(text[start:end].rstrip())
            if end<len(text) and text[end] in '.!?':
                end += 1
            if start<end:
                yield start,end


def explicitly_cued_spans(text):
    if reminder := SELF_REMINDER.match(text):
        yield reminder.span('thought')
    if (lead := COMPARES_BONUS.match(text)) and (surprise := NUMERICAL_SURPRISE.match(text, lead.end())):
        yield surprise.span('thought')


def witnessed_reaction(blocks, index, span, scene, scenes, names):
    start,end = span
    text = visible_source(blocks[index])
    lead,speech,tail = text[:start],text[start:end],text[end:]

    def nearby(offset):
        pos = index + offset
        if 0 <= pos < len(blocks) and scenes[blocks[pos].id] == scene and usable(blocks[pos]):
            return visible_source(blocks[pos])
        return ''

    if not lead and COUNTS_FRUIT.fullmatch(speech) and WALKS_AND_COUNTS.match(tail) and LEVEL_NOTICE.fullmatch(nearby(-1)):
        profile = nearby(11)
        last = LEVEL_AFTER_THE_LAST.fullmatch(nearby(3))
        if (last and CHECKS_STATS.fullmatch(nearby(10)) and profile and person_name(profile) == profile
                and nearby(16) == 'Essence Level ' + last['level']):
            actor = ranked_invocation_owner(profile,profile.split()[0],names)
            return actor,span,index-1,index+16

    if (COUNTS_REVOLUTIONS.fullmatch(lead) and APPROVES_PROGRESS.fullmatch(speech)
            and SPINS_ATTACK.match(nearby(-1)) and ENTERS_LAIR.fullmatch(nearby(1))
            and BORROWS_TACTIC.fullmatch(nearby(-3))):
        if actor := role(names,POCKETS_ITEM.match(nearby(-11))):
            return actor,span,index-11,index+1

    if COMPARES_BONUS.fullmatch(lead) and NUMERICAL_SURPRISE.fullmatch(speech):
        if DISCOVERY_QUESTION.match(nearby(1)):
            return role(names,REREADS_NUMBERS.fullmatch(nearby(-2))),span,index-2,index+1
    if not lead and DISCOVERY_QUESTION.fullmatch(speech) and REELS.match(tail):
        if (comparison := COMPARES_BONUS.match(nearby(-1))) and NUMERICAL_SURPRISE.match(nearby(-1),comparison.end()):
            return role(names,REREADS_NUMBERS.fullmatch(nearby(-3))),span,index-3,index
    if not lead and not tail and ENDS_THE_FIGHT.fullmatch(speech):
        if (MONSTER_PROFILE.fullmatch(nearby(-2)) and LEVEL_PROFILE.fullmatch(nearby(-1))
                and CHARGES.match(nearby(1))):
            return role(names,LEAPS_AT_IT.search(nearby(2))),span,index-2,index+2
    if (reminder := SELF_REMINDER.match(text)) and reminder.span('thought') == span:
        if FEELS_TORN.fullmatch(nearby(-2)) and RESTLESS.fullmatch(nearby(-1)):
            return role(names,LOOKS_AT_OTHER.search(nearby(-3))),span,index-3,index
    return None


def considers_the_new_skill(blocks, index, span, scenes, names):
    if index < 17:
        return None
    start,end = span
    text = visible_source(blocks[index])
    if (not FIRST_THOUGHT_CUE.fullmatch(text,0,start) or not WOULD_HELP.match(text,start,end)
            or not SECOND_THOUGHT_CUE.match(text,end)):
        return None
    fight = blocks[index-17:index-9]
    chapter = blocks[index-9]
    notice = blocks[index-8:index+1]
    title,viewpoint = heading(chapter)
    if (not (title or chapter.chapter==visible_source(chapter)) or viewpoint or chapter.issue
            or protected_ownership(chapter,part(chapter,0,len(chapter.source)))
            or not LAST_ACTION.fullmatch(visible_source(fight[-2]))
            or not FIGHT_OVER.fullmatch(visible_source(notice[0]))
            or not STILL_GRINNING.fullmatch(visible_source(notice[3]))
            or not SKILL_LEARNED.fullmatch(visible_source(notice[4]))):
        return None
    actor = role(names,FIGHTER_REACTS.search(visible_source(fight[0])))
    if (actor and len({scenes[b.id] for b in fight}) == 1 and len({scenes[b.id] for b in notice}) == 1
            and (earlier := _uninterrupted_proof(fight,None)) and (later := _uninterrupted_proof(notice,None))):
        return actor,[*earlier,*_paragraph_proof((Paragraph(chapter,visible_source(chapter),()),)),*later]


def choice(blocks,index,span,scene,scenes,names,roles,occupied):
    start,end = span
    text = visible_source(blocks[index])
    prefix,speech,suffix = text[:start],text[start:end],text[end:]
    def nearby(offset):
        pos = index+offset
        if 0<=pos<len(blocks) and scenes[blocks[pos].id]==scene and usable(blocks[pos]):
            return visible_source(blocks[pos])
        return ''

    if RETORT.fullmatch(speech) and THEY_FLED.fullmatch(nearby(1)):
        return role(names,GLARES.fullmatch(prefix)),span,index,index+1
    if THAT_IS_WHAT_I_THOUGHT.fullmatch(speech) and not prefix.strip() and THEY_FLED.fullmatch(nearby(-1)):
        previous = nearby(-2)
        if (glare:=GLARES.match(previous)) and RETORT.fullmatch(previous,glare.end()):
            return role(names,glare),span,index-2,index
    if TAKES_THE_CHANCE.fullmatch(speech) and GATHERS_WORDS.search(prefix):
        return role(names,STARTS_TO_SPEAK.match(prefix)),span,index,index
    if LET_GO.fullmatch(speech):
        if ((ready:=READIES_FISTS.fullmatch(prefix)) and (arrives:=ENCROACHES_ALONE.fullmatch(nearby(-3)))
                and (opponent:=OPPONENT_MEETS_APPROACH.match(nearby(-2)))
                and (contemplates:=CONTEMPLATES_APPROACH.match(nearby(-1)))):
            pronoun = ready['actor']
            if (arrives['actor']==contemplates['actor']==pronoun
                    and (ready['possessive'],opponent['other'])=={'He':('his','him'),'She':('her','her')}[pronoun]):
                return role(names,MATCHING_FISTS.search(nearby(1))),span,index-3,index+1
        if MARCHES.fullmatch(prefix) and LIGHTS_FISTS.match(suffix) and HESITATION.fullmatch(nearby(-1)):
            return role(names,LEADS.match(nearby(-2))),span,index-2,index
    if OATH.fullmatch(speech) and not prefix and BAILS.fullmatch(suffix) and HEALTH_READING.fullmatch(nearby(-1)):
        return role(names,STRUGGLES_FREE.match(nearby(1))),(start,len(text)),index-1,index+1
    if TAKES_THE_CHANCE.fullmatch(speech) and HIS_PLAN.fullmatch(prefix) and NEEDS_A_PLAN.search(nearby(-1)):
        return role(names,IN_DANGER.match(nearby(-2))),span,index-2,index
    if TRIES_AGAIN.fullmatch(speech):
        if PUSHES_AWAY.search(prefix) and LASHES_BACK.match(suffix):
            reply = nearby(3)
            people = {owner for _,finish,owner in narration_index(reply,(),names) if SIGHS.match(reply,finish)}
            if len(people)==1:
                return next(iter(people)),span,index,index+3
        if not prefix.strip() and not suffix.strip() and MEETS_ATTACK.match(nearby(1)):
            if ((willed:=WILLS_WEAPON.search(nearby(-1))) and (owner:=continuing_thought_subject(
                    blocks,index,scene,scenes,names,roles,occupied,willed['actor'].casefold(),21))):
                first_id = owner[1][0]['block']
                first = next(i for i in range(index-1,max(-1,index-22),-1) if blocks[i].id==first_id)
                return owner[0],span,first,index+1
    if TAKES_THE_CHANCE.fullmatch(speech) and not prefix.strip():
        if GAMBLES.fullmatch(suffix) and CLOSE.fullmatch(nearby(-1)) and ADVICE.match(nearby(-2)):
            return role(names,FEELS_DANGER.search(nearby(-3))),span,index-3,index
        if not suffix.strip() and TOO_SLOW.search(nearby(-1)) and STARTS_ATTACK.match(nearby(1)):
            for offset in range(-2,-14,-1):
                preceding = nearby(offset)
                if not preceding or '"' in preceding or '“' in preceding:
                    break
                if (entry:=STEPS_OUT.match(preceding)):
                    return role(names,entry),span,index+offset,index+1


def carries_out_the_plan_after_a_heading(blocks,index,start,end,scenes,names):
    if not index or index+9>=len(blocks):
        return None
    before,after = blocks[index-1:index+2],blocks[index+3:index+10]
    chapter = blocks[index+2]
    title = visible_source(chapter)
    is_heading,viewpoint = heading(chapter)
    if (start or end!=len(blocks[index].source) or not TAKES_THE_CHANCE.fullmatch(visible_source(blocks[index]))
            or not QUESTIONS_IMPOSSIBILITY.fullmatch(visible_source(before[0]))
            or not READIES_WEAPON.fullmatch(visible_source(before[-1]))
            or chapter.issue or not (is_heading or chapter.chapter==title) or viewpoint
            or not re.fullmatch(r'\d+\.[ \t]+[^.!?]{3,85}\((?:II|III|IV|V|VI)\)',title)
            or protected_ownership(chapter,part(chapter,0,len(title)))
            or not REJECTS_LOGIC.search(visible_source(after[2]))
            or not CONTINUED_ACTION.match(visible_source(after[-1]))):
        return None
    if (len({scenes[b.id] for b in before})!=1 or len({scenes[b.id] for b in after})!=1
            or not (actor:=role(names,NAMED_THEORY.fullmatch(visible_source(after[0]))))
            or not (lead:=_uninterrupted_proof(before,None)) or not (tail:=_uninterrupted_proof(after,None))):
        return None
    return actor,[*lead,*_paragraph_proof((Paragraph(chapter,title,()),)),*tail]


def continuing_combat_proof(blocks, *, entry_exceptions=()):
    paragraphs = []
    for block in blocks:
        source = _body_source(block, None)
        if (source is None or VISIT_BREAK.search(source)
                or any(match['actor'].casefold() not in ('the next time it','this time it')
                       for match in ENTRY.finditer(source))
                and not any(exception.fullmatch(source) for exception in entry_exceptions)):
            return None
        paragraphs.append(Paragraph(block, source, ()))
    return _paragraph_proof(paragraphs)


CHANGES_PLAN_UNDER_PRESSURE = re.compile(r'Okay, (?:a )?change of plans[.!]', re.I)
REALIZES_DANGER = re.compile(
    r'If (?:he|she) wasn[’\x27]t careful(?: here)?, they might(?: actually)? kill (?:him|her), (?:he|she) realized\.')
STUMBLES_ON_INJURED_LEG = re.compile(
    r'(?:He|She) gasped; (?:he|she) stumbled forward\.[ \t]+(?:His|Her) blackened leg gave out on (?:him|her)[.;]')
HEADS_FARTHER_ALONE = re.compile(r'(?:He|She) headed (?:off )?to the deeper woods\b')
SOLO_FIGHTER_RECOVERS = re.compile(
    rf'(?:Then silence\.[ \t]+)?(?P<name>{ACTOR}) knelt in the middle of a smoking crater\b')
HEALTH_WARNING = re.compile(r'Warning[!:][ \t]+Health under \d+%!?', re.I)
CONNECTS_SKILL_AND_SETTING = re.compile(
    r"I(?:[’\x27]m| am) in the woods\.[ \t]+And I have a fire skill[.!]", re.I)
REMEMBERS_UNTESTED_SKILL = re.compile(
    r"\b(?:he|she)[’\x27]d just gotten that new skill\.[ \t]+(?:He|She) hadn[’\x27]t even tested it\b", re.I)
NOTICES_FLAMMABLE_WOOD = re.compile(
    r'Not even just woods\.[ \t]+These were the most flammable kind of wood\b', re.I)
SURVEYS_CLEARED_WOODS = re.compile(
    rf'(?P<name>{ACTOR}) stood there in the middle of it and surveyed (?:his|her) work, satisfied\.')
NEW_INFORMATION_REACTION = re.compile(r'Hold on\.[ \t]+(?P<term>[A-Z][a-z-]{3,35})\?')
SHOP_RESULTS_SINK_IN = re.compile(r'The implications were a little mind-boggling\.')
SHOPPER_SIGHS = re.compile(rf'No one answered (?:him|her)\.[ \t]+(?P<name>{ACTOR}) sighed\.')
TRIES_ANOTHER_MENU_OPTION = re.compile(
    r'(?:He|She) directed (?:his|her) attention to the map option\b')
WILL_KEEP_WARNING_IN_MIND = re.compile(r"Thanks\.[ \t]+I(?:[’\x27]ll| will) keep it in mind[.!]", re.I)
READS_PAINTED_WARNING = re.compile(r'\bthe word [“"]warning[”"] was wrapped around its chest\b', re.I)
COUNTERS_GOLEM = re.compile(rf'\b[Tt]he golem tried wrenching out its arm, but once (?P<name>{ACTOR}) had a bite,')
THINKS_DURING_DISASSEMBLY = re.compile(
    rf'\b(?P<name>{ACTOR}) thought\.[ \t]+Poor thing hadn[’\x27]t even gotten to fire off a skill\.')
ASKS_NOT_TO_MAKE_IT_HARDER = re.compile(r"Don[’\x27]t make this harder than it needs to be[.!]", re.I)
ANNOUNCES_DUTY = re.compile(
    rf'(?P<name>{ACTOR}) sighed\.[ \t]+[“"]Someone needs to look after the rest\b')
URGES_TO_STAY = re.compile(r'[“"]Don[’\x27]t go,[”"][ \t]+(?:she|he) urged (?:him|her)\.', re.I)
NEEDS_TO_GO = re.compile(r'[”"][ \t]+(?:he|she) said\.[ \t]+[“"][^\r\n“”"]+\bI have to go[.!][”"]', re.I)
ASKS_TO_COME_ALONG = re.compile(r'[“"]Then let me go with you![”"]', re.I)
ANSWERS_THE_OFFER = re.compile(
    r'[“"]Don[’\x27]t be silly\.[ \t]+I[’\x27]m only one person,[”"][ \t]+(?:he|she) said\b', re.I)


def solo_reflection_after_a_divider(blocks, index, scenes, names, quotations, *,
                                    earliest=29, latest=17, followthrough=1):
    bounds = range(max(index - earliest, 0), index - latest)
    chapter = blocks[index].chapter
    for split in bounds:
        divider = blocks[split]
        source = visible_source(divider)
        if divider.chapter != chapter or source not in ('***', '* * *'):
            continue
        if not HEADS_FARTHER_ALONE.match(visible_source(blocks[split + 1])):
            continue
        for pos in range(max(split - 8, 0), split):
            anchor = blocks[pos]
            speaker = role(names, SOLO_FIGHTER_RECOVERS.match(visible_source(anchor)))
            if not speaker or anchor.chapter != chapter or scenes[anchor.id] == scenes[divider.id]:
                continue
            lead, tail = blocks[pos:split], blocks[split + 1:index + followthrough + 1]
            if len({scenes[block.id] for block in lead}) != 1 or len({scenes[block.id] for block in tail}) != 1:
                continue
            if any(quotations.get(block.id) or any(
                other != speaker for _, _, other in narration_index(visible_source(block), (), names)
            ) for block in (*lead, *tail)):
                continue
            if (prior := _uninterrupted_proof(lead, None)) and (current := _uninterrupted_proof(tail, None)):
                return speaker, [*prior, *_paragraph_proof((Paragraph(divider, source, ()),)), *current]


def witnessed_private_reflection(blocks, index, scene, scenes, names, text, marks, quotations):
    if (not marks or marks[0][0] != 0 or marks[-1][1] != len(text)
            or any(text[left[1]:right[0]].strip() for left, right in zip(marks, marks[1:]))):
        return None

    def nearby(offset):
        pos = index + offset
        if 0 <= pos < len(blocks) and scenes[blocks[pos].id] == scene and usable(blocks[pos]):
            return visible_source(blocks[pos])
        return ''

    if (CHANGES_PLAN_UNDER_PRESSURE.fullmatch(text) and REALIZES_DANGER.fullmatch(nearby(-1))
            and HEALTH_WARNING.fullmatch(nearby(-2)) and STUMBLES_ON_INJURED_LEG.match(nearby(1))):
        return solo_reflection_after_a_divider(blocks, index, scenes, names, quotations)

    if (CONNECTS_SKILL_AND_SETTING.fullmatch(text) and REMEMBERS_UNTESTED_SKILL.search(nearby(-1))
            and NOTICES_FLAMMABLE_WOOD.match(nearby(1))):
        for offset in range(14, 22):
            if speaker := role(names, SURVEYS_CLEARED_WOODS.match(nearby(offset))):
                scope = blocks[index - 1:index + offset + 1]
                if not any(quotations.get(block.id) for block in scope):
                    if proof := continuing_combat_proof(scope):
                        return speaker, proof

    if (surprise := NEW_INFORMATION_REACTION.fullmatch(text)) and SHOP_RESULTS_SINK_IN.fullmatch(nearby(1)):
        term = surprise['term']
        if (re.search(rf'\b{re.escape(term)}[ \t]+Teleportation Gateway\b', nearby(-1))
                and 'Locked were' in nearby(-2) and TRIES_ANOTHER_MENU_OPTION.match(nearby(6))
                and (speaker := role(names, SHOPPER_SIGHS.fullmatch(nearby(5))))):
            if proof := _uninterrupted_proof(blocks[index - 2:index + 7], None):
                return speaker, proof

    if (WILL_KEEP_WARNING_IN_MIND.fullmatch(text) and READS_PAINTED_WARNING.search(nearby(-1))
            and nearby(1) == 'Skills:'):
        for offset in range(7, 15):
            speaker = role(names, COUNTERS_GOLEM.search(nearby(offset)))
            if speaker and speaker == role(names, THINKS_DURING_DISASSEMBLY.search(nearby(offset + 5))):
                scope = blocks[index - 1:index + offset + 6]
                if not any(s not in (None, speaker) for block in scope for _, s in quotations.get(block.id, ())):
                    if proof := continuing_combat_proof(scope):
                        return speaker, proof

    if (ASKS_NOT_TO_MAKE_IT_HARDER.fullmatch(text) and URGES_TO_STAY.match(nearby(-2))
            and NEEDS_TO_GO.search(nearby(-1)) and ASKS_TO_COME_ALONG.fullmatch(nearby(1))
            and ANSWERS_THE_OFFER.match(nearby(2))):
        speaker = role(names, ANNOUNCES_DUTY.match(nearby(-7)))
        turn = quotations.get(blocks[index - 1].id, ())
        response = quotations.get(blocks[index + 2].id, ())
        if speaker and turn and response and {role for _, role in (*turn, *response)} <= {None, speaker}:
            if proof := _uninterrupted_proof(blocks[index - 7:index + 3], None):
                return speaker, proof


IDENTIFIES_MISSING_PERSON = re.compile(rf"So there[’\x27]s that (?P<name>{ACTOR}), I guess\.")
NOTICES_SCOUTING_BLIP = re.compile(r'\bpopped up on the edge of (?:his|her) mini[ -]map[—–](?:he|she) crept closer, into a clearing\.')
SUSPECTS_MISSING_PERSON_DIED = re.compile(rf'And if (?P<name>{ACTOR}) had died here(?:…|\.{3})')
PROMISES_TO_BE_CAREFUL = re.compile(rf'[”"][ \t]+said (?P<name>{ACTOR})\.[ \t]+[“"]I[’\x27]ll be careful\.[”"]$')
DEPARTS_AFTER_A_WAVE = re.compile(r'(?:He|She) gave them all a wave before (?:he|she) set off\.')

IS_SURPRISED_BY_SPEED = re.compile(r"Shit[,]? that thing[’\x27]s fast\.", re.I)
FREES_SELF_FROM_RESTRAINT = re.compile(r'\b(?:He|She) wriggled out, panting, twitching all over, but free\.')
FENDS_OFF_ADDITIONAL_LASHES = re.compile(
    r'[ \t]*Maybe (?:he|she) should have seen it coming, lightning and all\..+\b(?:he|she) fended them off one by one[—–]')
IS_LASHED_IN_CHEST = re.compile(r'Then a coil slipped right through (?:his|her) web of parries and lashed (?:him|her) in the chest\.')
OBSERVES_LIGHTNING_CABLES = re.compile(rf"\bFour thick steel cables.+?caught (?P<name>{ACTOR})[’\x27]s attention\.")

EVENS_THE_ODDS = re.compile(r"Let[’\x27]s even the odds\.", re.I)
SAVES_LAW_TREASURES = re.compile(r'(?:He|She) was going to save all (?:his|her) Law stuff for one big binge(?:, too)?\.')
CONSUMES_LAW_FRUIT = re.compile(r'(?:He|She) took out the two [A-Z][a-z]+ Law Fruit (?:he|she)[’\x27]d got and downed them\b')
EXAMINES_THE_CAVERN = re.compile(r'(?P<name>'+ACTOR+r') peered in, scratching (?:his|her) head\.')

CHUCKS_AXE_AT_FLYING_TARGET = re.compile(r'\b(?:He|She) chucked an Axe after it, and another\.[ \t]*$')
USES_SLASH = re.compile(r'[A-Z][a-z]+ [A-Z][a-z]+ Slash!')
MISSES_THE_STRIKE = re.compile(r'(?:He|She) missed\.')
MISSES_AGAIN = re.compile(r'(?:…|\.{3})(?:He|She) missed again\.')
POCKETS_THE_TREASURE = re.compile(rf'(?P<name>{ACTOR}) pocketed it happily\.')
LENDS_INSPIRATION = re.compile(rf'Maybe (?:he|she) could take a page out of {ACTOR}[’\x27]s book\.')

WEAPON_CYCLONE = re.compile(r'[A-Z][a-z]+ Cyclone!')
LETS_AXES_FLY = re.compile(r'[ \t]*(?:He|She) let (?:his|her) axes fly\.[ \t]*$')
ATTACKED_FROM_FOUR_SIDES = re.compile(r'They had (?:him|her) from four sides at once\..+[—–]$')
REVOLUTIONS_MAKE_GALE = re.compile(r'The first revolution picked up a strong gust\b.+\bgale\.')
DUNGEON_JOURNEY_CONTINUES = re.compile(
    r'(?:[A-Z][a-z]+|\d+) dungeons and (?:[a-z]+|\d+) hours later, (?:he|she) saw the edge of the final dungeon[—–]')
BRINGS_AXE_BACK = re.compile(rf'\bSo (?P<name>{ACTOR}) brought (?:his|her) Axe back around, looped it wide, and threw\b')
ENDS_WITH_INTENDED_DESTINATION = re.compile(r'(?:He|She) was ready for [A-Z][^.!?]{4,60}\.')
DUNGEON_ENTRY_DISPLAY = re.compile(r'You have entered:[ \t]+Dungeon:[ \t]+[^.!?]+ \([A-Z]\)')
TRAVEL_PROOF_ENTRY_EXCEPTIONS = (
    re.compile(r'Then (?:his|her) other (?:Axe|Blade) came in from the opposite side and finished the job\.'),
    DUNGEON_ENTRY_DISPLAY,
)


def witnessed_marked_solo_action(blocks, index, scene, scenes, names, text, span, quotations):
    start, end = span
    words = text[start:end]

    def nearby(offset):
        position = index + offset
        if 0 <= position < len(blocks):
            block = blocks[position]
            if scenes[block.id] == scene and usable(block):
                return visible_source(block)
        return ''

    def prove(owner, first, last, *, referents=None):
        if not owner or not nearby(first) or not nearby(last):
            return None
        scope = blocks[index + first:index + last + 1]
        if any(scenes[block.id] != scene for block in scope):
            return None
        for block in scope:
            if any(speaker not in (None, owner) for _, speaker in quotations.get(block.id, ())):
                return None
            if referents:
                source = visible_source(block)
                if not referents.fullmatch(source) and any(
                        participant != owner for _, _, participant in narration_index(source, (), names)):
                    return None
        if proof := _uninterrupted_proof(scope, None):
            return owner, proof

    if ((missing := IDENTIFIES_MISSING_PERSON.fullmatch(words)) and end == len(text)
            and text[:start].rstrip().endswith('A bare clearing with nothing around.')
            and NOTICES_SCOUTING_BLIP.search(nearby(-1))
            and (speculates := SUSPECTS_MISSING_PERSON_DIED.fullmatch(nearby(1)))
            and missing['name'] == speculates['name']):
        for offset in range(-3, -14, -1):
            cue = PROMISES_TO_BE_CAREFUL.search(nearby(offset))
            if cue and DEPARTS_AFTER_A_WAVE.match(nearby(offset + 1)):
                return prove(role(names, cue), offset, 1)

    if (not start and IS_SURPRISED_BY_SPEED.fullmatch(words)
            and FENDS_OFF_ADDITIONAL_LASHES.match(text, end)
            and FREES_SELF_FROM_RESTRAINT.search(nearby(-2))
            and HEALTH_WARNING.fullmatch(nearby(-1)) and IS_LASHED_IN_CHEST.match(nearby(1))
            and HEALTH_WARNING.fullmatch(nearby(2))):
        for offset in range(-3, -18, -1):
            if speaker := role(names, OBSERVES_LIGHTNING_CABLES.search(nearby(offset))):
                return prove(speaker, offset, 2)

    if (span == (0, len(text)) and EVENS_THE_ODDS.fullmatch(words)
            and SAVES_LAW_TREASURES.match(nearby(-1)) and CONSUMES_LAW_FRUIT.match(nearby(1))):
        for offset in range(-2, -17, -1):
            if speaker := role(names, EXAMINES_THE_CAVERN.match(nearby(offset))):
                return prove(speaker, offset, 1)

    if (end == len(text) and USES_SLASH.fullmatch(words)
            and CHUCKS_AXE_AT_FLYING_TARGET.search(text, 0, start)
            and MISSES_THE_STRIKE.fullmatch(nearby(1)) and MISSES_AGAIN.fullmatch(nearby(2))):
        for offset in range(-2, -38, -1):
            if speaker := role(names, POCKETS_THE_TREASURE.match(nearby(offset))):
                return prove(speaker, offset, 2, referents=LENDS_INSPIRATION)

    if (not start and WEAPON_CYCLONE.fullmatch(words) and LETS_AXES_FLY.fullmatch(text, end)
            and ATTACKED_FROM_FOUR_SIDES.fullmatch(nearby(-1)) and REVOLUTIONS_MAKE_GALE.match(nearby(1))):
        return axe_wielder_across_travel_divider(blocks, index, scenes, names, quotations)


def axe_wielder_across_travel_divider(blocks, index, scenes, names, quotations):
    chapter = blocks[index].chapter
    for split in range(max(index - 34, 1), index - 20):
        divider = blocks[split]
        if (divider.chapter != chapter or visible_source(divider) not in ('***', '* * *')
                or not ENDS_WITH_INTENDED_DESTINATION.fullmatch(visible_source(blocks[split - 1]))
                or not DUNGEON_JOURNEY_CONTINUES.match(visible_source(blocks[split + 1]))):
            continue
        for anchor in range(max(0, split - 11), split):
            speaker = role(names, BRINGS_AXE_BACK.search(visible_source(blocks[anchor])))
            lead, tail = blocks[anchor:split], blocks[split + 1:index + 2]
            if (not speaker or blocks[anchor].chapter != chapter or scenes[blocks[anchor].id] == scenes[blocks[index].id]
                    or len({scenes[block.id] for block in lead}) != 1 or len({scenes[block.id] for block in tail}) != 1):
                continue
            if any(quotations.get(block.id) or any(
                    participant != speaker for _, _, participant in narration_index(visible_source(block), (), names)
            ) for block in (*lead, *tail)):
                continue
            if ((prior := continuing_combat_proof(lead, entry_exceptions=TRAVEL_PROOF_ENTRY_EXCEPTIONS))
                    and (after := continuing_combat_proof(tail, entry_exceptions=TRAVEL_PROOF_ENTRY_EXCEPTIONS))):
                middle = _paragraph_proof((Paragraph(divider, visible_source(divider), ()),))
                return speaker, [*prior, *middle, *after]


STOPS_DELIBERATING = re.compile(
    r"(?:He|She) stopped thinking about it\.[ \t]+(?P<thought>Fuck it\.[ \t]+Just this once\.)[ \t]+"
    r"If it [a-z]+ (?:him|her) up,[^.!?]+\.[ \t]+Just this once,[^.!?]+(?:he|she) swore it[—–]")
LIKES_THE_FIGHT_MORE_THAN_WINNING = re.compile(
    rf'\b(?P<name>{ACTOR}) cared less about winning than having a good fight\.')
REALIZES_SOMETHING_ABOUT_SELF = re.compile(r'(?:He|She) blinked\.[ \t]+(?:He|She) just had a startling realization about (?:himself|herself)\.')

NOTICES_WOUNDS_AND_POISON = re.compile(
    r'(?P<thought>Right, right, the bleeding and the poison[—–])(?:he|she) should probably get on that\.[ \t]+'
    r'First (?:he|she) yanked the spears out of (?:him|her)\.')
IS_FULLY_HEALED = re.compile(r'There was a brilliant white flash, and like that, (?:he|she) was fully healed\.')
ANNOUNCES_A_MEAL = re.compile(
    r'(?:He|She) took stock of the rest of the tree\.[ \t]+The boughs were heaving with [^.!?]+\.[ \t]+'
    r'(?P<thought>Time for lunch\.)$')
BEGINS_EATING_FRUIT = re.compile(r'This [A-Z][a-z]+ Tree had (?:[a-z]+|\d+) fruits, and each soothed (?:his|her) throat going down\b')

QUESTIONS_WHETHER_CHARACTER_COUNTS = re.compile(
    rf"\b(?:He|She) never played characters that fought with chains before\.[ \t]+"
    rf"(?P<thought>Did {ACTOR} count\?)[ \t]+(?:He|She) was skeptical\b")
SUMMONS_NEW_WEAPONS = re.compile(r'(?:He|She) could feel them there, like a new limb, waiting\.')
FIRST_IMPRESSION_OF_CHAINS = re.compile(rf"\bthe blackest thing (?P<name>{ACTOR}) had ever seen[;.]")

QUESTIONS_LEARNED_MASTERY = re.compile(
    r"And it came so easily too, as though (?:he|she)[’\x27]d been practicing for years\.[ \t]+"
    r'(?P<thought>[A-Z][a-z]+ Mastery did this\?)[ \t]+(?:He|She) lashed it up and down\b')
TRIED_TO_CONTROL_MIND = re.compile(r'Could (?:he|she) move it around with (?:his|her) mind too\?')
THROWS_WITH_FULL_WEIGHT = re.compile(
    r'Then (?:he|she) put all the weight back and threw it casually to the side\b')
CHANGES_MIND_ABOUT_WEAPON = re.compile(
    rf'(?P<name>{ACTOR}) was quickly changing (?:his|her) mind\.[ \t]+Yeah[—–](?:he|she) could see how these things could be useful')

MAKES_RULE_FROM_LESSON = re.compile(
    r"(?P<thought>Lesson learned![ \t]+Don[’\x27]t throw naked lunges at its arms\.)[ \t]+"
    r'If they tried grappling (?:his|her) head, (?:he|she) imagined')
TRIES_THE_LEGS_INSTEAD = re.compile(
    r"(?P<thought>Can[’\x27]t go for its head, might as well try its legs\.)[ \t]+"
    r"It moved less, and it was closer too\.[ \t]+But when (?:he|she) tried throwing (?:his|her) Chain around")
LOOKS_FOR_A_NEW_COMBAT_PLAN = re.compile(r'Now (?:he|she) had to come up with a new one on the fly as the brute stomped after (?:him|her)\b')
CONSIDERS_GUARDED_WEAK_POINT = re.compile(rf'\bbut (?P<name>{ACTOR}) had a strong suspicion it[—–].+?honey trap\.')
CHECKED_BY_THE_SENTINEL = re.compile(r'No time to check on (?:her|him), no time to think on it\.[ \t]+The Sentinel was stomping at (?:him|her) again\.')
ASKS_FOR_DISORIENTATION = re.compile(
    rf'(?P<name>{ACTOR}) felt a little bad asking now, of all times, but[—–][“"]You said you had a disorientation skill\b')

ACCEPTS_THE_DETOUR = re.compile(
    r"(?:He|She) could feel a detour coming on\.[ \t]+And at this point, (?:he|she) was pretty much committed\.[ \t]+(?P<thought>Fuck it\.)$")
ORDERS_THE_SURVIVORS_TO_STAND = re.compile(
    r'[“"]Stand up,[”"][ \t]+(?:he|she) said,[ \t]+[“"]All of you\.[”"]')
ASKS_ABOUT_LEADERS_LEVEL = re.compile(r'[“"]What Level is their leader, this [^“”\"?]+\?[”"]')
DETOUR_ENDS_WITH_NAMED_QUERY = re.compile(rf'(?P<name>{ACTOR}) nodded\.[ \t]+[“"]And they[’\x27]re the strongest\?[”"]')


def witnessed_narrated_decision(blocks, index, scene, scenes, names, text, marks, quotations):
    def nearby(offset):
        pos = index + offset
        if 0 <= pos < len(blocks) and scenes[blocks[pos].id] == scene and usable(blocks[pos]):
            return visible_source(blocks[pos])
        return ''

    def with_named_viewpoint(cue, actor, first, last, *, rejects_other_speakers=False):
        if not actor or not nearby(first) or not nearby(last):
            return None
        scope = blocks[index + first:index + last + 1]
        if any(scenes[block.id] != scene for block in scope):
            return None
        if rejects_other_speakers and any(
                speaker not in (None, actor) for block in scope for _, speaker in quotations.get(block.id, ())):
            return None
        if proof := _uninterrupted_proof(scope, None):
            return cue.span('thought'), actor, proof
        return None

    if (cue := STOPS_DELIBERATING.fullmatch(text)) and REALIZES_SOMETHING_ABOUT_SELF.match(nearby(1)):
        for offset in range(-11, -18, -1):
            if actor := role(names, LIKES_THE_FIGHT_MORE_THAN_WINNING.search(nearby(offset))):
                return with_named_viewpoint(cue, actor, offset, 1, rejects_other_speakers=True)

    if (cue := NOTICES_WOUNDS_AND_POISON.match(text)) and re.fullmatch(r'Warning[!:] Critical health!', nearby(-1)):
        resolved = solo_reflection_after_a_divider(blocks, index, scenes, names, quotations,
                                                   earliest=39, latest=30, followthrough=0)
        if resolved:
            actor, proof = resolved
            return cue.span('thought'), actor, proof
    if (cue := ANNOUNCES_A_MEAL.fullmatch(text)) and IS_FULLY_HEALED.fullmatch(nearby(-1)) and index + 2 < len(blocks):
        title, aftermath = blocks[index + 1:index + 3]
        if (re.fullmatch(r'\d+\.[ \t]+[^.!?\r\n]+', visible_source(title)) and scenes[title.id] == scenes[aftermath.id] != scene
                and BEGINS_EATING_FRUIT.match(visible_source(aftermath))):
            resolved = solo_reflection_after_a_divider(blocks, index, scenes, names, quotations,
                                                       earliest=45, latest=35, followthrough=0)
            if resolved:
                actor, proof = resolved
                after = _paragraph_proof(Paragraph(block, visible_source(block), ()) for block in (title, aftermath))
                return cue.span('thought'), actor, [*proof, *after]

    if (cue := QUESTIONS_WHETHER_CHARACTER_COUNTS.search(text)) and SUMMONS_NEW_WEAPONS.match(nearby(1)):
        actor = role(names, FIRST_IMPRESSION_OF_CHAINS.search(nearby(2)))
        return with_named_viewpoint(cue, actor, 0, 2, rejects_other_speakers=True)
    if ((cue := QUESTIONS_LEARNED_MASTERY.match(text)) and TRIED_TO_CONTROL_MIND.match(nearby(-1))
            and THROWS_WITH_FULL_WEIGHT.match(nearby(1))):
        actor = role(names, CHANGES_MIND_ABOUT_WEAPON.match(nearby(3)))
        if actor and actor == role(names, FIRST_IMPRESSION_OF_CHAINS.search(nearby(-5))):
            return with_named_viewpoint(cue, actor, -5, 3, rejects_other_speakers=True)

    lesson_end = 'Lesson learned!'
    if ((cue := MAKES_RULE_FROM_LESSON.match(text)) and (0, len(lesson_end)) in marks
            and CHECKED_BY_THE_SENTINEL.match(nearby(-1)) and LOOKS_FOR_A_NEW_COMBAT_PLAN.match(nearby(1))
            and TRIES_THE_LEGS_INSTEAD.match(nearby(3))):
        actor = role(names, CONSIDERS_GUARDED_WEAK_POINT.search(nearby(-12)))
        if actor and actor == role(names, ASKS_FOR_DISORIENTATION.match(nearby(10))):
            return with_named_viewpoint(cue, actor, -12, 10, rejects_other_speakers=True)
    if ((cue := TRIES_THE_LEGS_INSTEAD.match(text)) and LOOKS_FOR_A_NEW_COMBAT_PLAN.match(nearby(-2))
            and MAKES_RULE_FROM_LESSON.match(nearby(-3))
            and (0, len(lesson_end)) in tuple(marked_parts(blocks[index - 3], nearby(-3)))):
        actor = role(names, CONSIDERS_GUARDED_WEAK_POINT.search(nearby(-15)))
        if actor and actor == role(names, ASKS_FOR_DISORIENTATION.match(nearby(7))):
            return with_named_viewpoint(cue, actor, -15, 7, rejects_other_speakers=True)

    if ((cue := ACCEPTS_THE_DETOUR.fullmatch(text)) and ORDERS_THE_SURVIVORS_TO_STAND.match(nearby(-1))
            and ASKS_ABOUT_LEADERS_LEVEL.match(nearby(1))):
        actor = role(names, DETOUR_ENDS_WITH_NAMED_QUERY.match(nearby(5)))
        return with_named_viewpoint(cue, actor, -1, 5)


HEALTH_ALERT_REACTION = re.compile(r'(?:Wait|Hold on|Hang on)[ \t,.…—–]+what\?', re.I)
PERSONAL_DISPLAY_GREETING = re.compile(rf'Welcome,[ \t]+(?P<name>{ACTOR})!')
OBJECTIVE_PROGRESS = re.compile(r'Objectives met:[ \t]+\d{1,2}/(?P<total>[1-9]\d?)')
PERSONAL_DISPLAY_FOLLOWS = re.compile(
    r'\b(?:followed|moved with) (?P<possessive>his|her) head when (?P<subject>he|she) (?:turned|moved)\b', re.I)
HEALTH_ALARM = re.compile(
    r'(?P<subject>He|She) (?:felt|was feeling) (?:[a-z]+ ){0,5}(?:panic|alarm|fear|dizzy|faint)\b')
INSPECTS_INJURY = re.compile(
    r'(?P<subject>He|She) (?:glanced|looked) down\.[ \t]+(?P<possessive>His|Her) '
    r'(?:leg|arm|wrist|ankle|hand|foot) (?:was|looked) '
    r'(?:bent|broken|dislocated|bleeding|swollen)\b')


def witnessed_health_alert_reaction(blocks, index, scene, scenes, names, roles, text, quotations):
    """Tie a marked answer to the recipient of a personal display."""
    if not HEALTH_ALERT_REACTION.fullmatch(text) or index < 6 or index + 2 >= len(blocks):
        return None
    projection, warning, _, alarm, inspection = [visible_source(block) for block in blocks[index-2:index+3]]
    follows = PERSONAL_DISPLAY_FOLLOWS.search(projection)
    feels = HEALTH_ALARM.match(alarm)
    injury = INSPECTS_INJURY.match(inspection)
    if not (follows and HEALTH_WARNING.fullmatch(warning) and feels and injury):
        return None
    subject = follows['subject'].casefold()
    possessive = 'his' if subject == 'he' else 'her'
    if (feels['subject'].casefold() != subject or injury['subject'].casefold() != subject
            or follows['possessive'].casefold() != possessive or injury['possessive'].casefold() != possessive):
        return None

    for first in range(index-6, max(-1, index-17), -1):
        greeting = PERSONAL_DISPLAY_GREETING.fullmatch(visible_source(blocks[first]))
        if not greeting:
            continue
        display = [visible_source(block) for block in blocks[first+1:index-2]]
        if (len(display) < 4 or not DUNGEON_ENTRY_DISPLAY.fullmatch(display[0])
                or display[1] != 'Clearance objectives:' or not (progress := OBJECTIVE_PROGRESS.fullmatch(display[-1]))):
            return None
        objectives = display[2:-1]
        if (len(objectives) != int(progress['total'])
                or any(not re.fullmatch(rf'{number}\.[ \t]+[^.!?\n“”"]+', row)
                       for number, row in enumerate(objectives, start=1))):
            return None
        recipient = greeting['name']
        owners = addressed_owners(recipient, names)
        if not owners and ' ' in recipient:
            given = recipient.split()[0]
            owners = addressed_owners(given, names)
            if any(label.startswith(given + ' ') and person_name(label) and role not in owners
                   for label, role in names.items()):
                return None
        if len(owners) != 1:
            return None
        owner, = owners
        scope = blocks[first:index+3]
        if (not compatible(roles[owner], subject) or any(scenes[block.id] != scene for block in scope)
                or any(speaker not in (None, owner) for block in scope for _, speaker in quotations.get(block.id, ()))
                or any(role != owner and person_name(label)
                       and re.search(rf'(?<!\w){re.escape(label)}(?!\w)', paragraph)
                       for label, role in names.items() for paragraph in (projection, alarm, inspection))):
            return None
        if proof := continuing_combat_proof(scope, entry_exceptions=(DUNGEON_ENTRY_DISPLAY,)):
            return (0, len(text)), owner, proof
        return None


def witnessed_marked_decisions(blocks,scenes,roles,fragments,occupied,seen,*,cued_reactions=False,
                               direct_reactions=False,applied_skills=None,combat_reactions=False,
                               private_reflections=False,encounter_reactions=False,solo_actions=False,
                               narrated_decisions=False,health_alert_reactions=False):
    from .dialogue_direct_reactions import witnessed_combat_reactions, witnessed_direct_reactions

    quotations = {}
    for fragment in fragments:
        for p in fragment['parts']:
            quotations.setdefault(p['block'],[]).append((p,fragment['speaker']))
    labels = {}
    for index,block in enumerate(blocks):
        if (not (cued_reactions or direct_reactions) and not block.locator.get('inline_semantics')) or not usable(block):
            continue
        text = visible_source(block)
        marks = tuple(marked_parts(block,text))
        spans = marks
        if cued_reactions:
            spans += tuple(span for span in explicitly_cued_spans(text) if span not in spans)
        if not spans and not direct_reactions:
            continue
        scene = scenes[block.id]
        if scene not in labels:
            labels[scene] = named_roles(roles,scene)
        reactions = {}
        if direct_reactions:
            reactions = {span:(speaker,span,first,last) for speaker,span,first,last in
                         witnessed_direct_reactions(blocks,index,scene,scenes,labels[scene],text,marks)}
            spans += tuple(span for span in reactions if span not in spans)
        skill_witnesses = {}
        if applied_skills is not None:
            for marked in marks:
                if applied := applied_skill_cue(
                        blocks,index,marked,scene,scenes,labels[scene],roles,occupied,applied_skills):
                    reaction,notice = applied
                    reactions[reaction[1]] = reaction
                    skill_witnesses[reaction[1]] = notice
            spans += tuple(span for span in reactions if span not in spans)
        combat = set()
        if combat_reactions:
            for speaker,span,first,last in witnessed_combat_reactions(
                    blocks,index,scene,scenes,labels[scene],text,marks,encounter_reactions=encounter_reactions):
                if span not in reactions:
                    reactions[span] = (speaker,span,first,last)
                    combat.add(span)
        narrated = None
        full_span = (0, len(text))
        if narrated_decisions:
            narrated = witnessed_narrated_decision(
                blocks, index, scene, scenes, labels[scene], text, marks, quotations)
        if narrated is None and health_alert_reactions and full_span in marks:
            narrated = witnessed_health_alert_reaction(
                blocks, index, scene, scenes, labels[scene], roles, text, quotations)
        if narrated and narrated[0] not in spans:
            spans = (narrated[0], *spans)
        reflection = None
        if private_reflections and marks:
            reflection = witnessed_private_reflection(
                blocks,index,scene,scenes,labels[scene],text,marks,quotations)
            if reflection and full_span not in spans:
                spans = (full_span, *spans)
        for span in spans:
            found = choice(blocks,index,span,scene,scenes,labels[scene],roles,occupied)
            cued = False
            if not found and cued_reactions:
                found = witnessed_reaction(blocks,index,span,scene,scenes,labels[scene])
                cued = found is not None
            if not found:
                found = reactions.get(span)
            if found:
                owner,(start,end),first,last = found
                scope = blocks[first:last+1]
                if any(scenes[b.id]!=scene for b in scope):
                    continue
                proof = _uninterrupted_proof(scope,None)
                if not proof and span in combat:
                    proof = continuing_combat_proof(scope)
                if (not proof and last==index+1 and TRIES_AGAIN.fullmatch(text[start:end])
                        and (attack:=MEETS_ATTACK.match(visible_source(scope[-1])))
                        and not ENTRY.search(attack[0]) and not VISIT_BREAK.search(attack[0])
                        and (prior:=_uninterrupted_proof(scope[:-1],None))):
                    response = part(scope[-1],0,attack.end())
                    proof = [*prior,{**response,'visible_sha256':digest(attack[0].encode())}]
                if not proof:
                    continue
            else:
                start,end = span
                resumed = carries_out_the_plan_after_a_heading(blocks,index,start,end,scenes,labels[scene])
                if not resumed and cued_reactions:
                    resumed = considers_the_new_skill(blocks,index,span,scenes,labels[scene])
                    cued = resumed is not None
                if not resumed and span == full_span:
                    resumed = reflection
                if not resumed and solo_actions and span in marks:
                    resumed = witnessed_marked_solo_action(
                        blocks, index, scene, scenes, labels[scene], text, span, quotations)
                if not resumed and narrated and span == narrated[0]:
                    resumed = narrated[1:]
                if not resumed:
                    continue
                owner,proof = resumed
            if (cued or span in combat) and any(speaker not in (None,owner) for evidence in proof
                            for _,speaker in quotations.get(evidence['block'],())):
                continue
            if (not owner or any(start<p['end'] and p['start']<end for p,_ in quotations.get(block.id,()))
                    or any(start<right and left<end for left,right in seen.get(block.id,()))
                    or any(speaker not in (None,owner) for _,speaker in quotations.get(block.id,()))):
                continue
            notice = _paragraph_proof(Paragraph(blocks[pos],visible_source(blocks[pos]),())
                                      for pos in skill_witnesses.get(span,()))
            yield scene,owner,[part(block,start,end)],None,[*notice,*proof]
