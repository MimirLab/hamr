"""Identify direct reactions whose speaker is named in the surrounding prose."""

import re

from .dialogue_analysis import visible_source
from .dialogue_context import addressed_owners
from .dialogue_identity import PERSON_TOKEN


NAME = rf"{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}"
SHOWS_GOAL_LIST = re.compile(r"\d+\.[ \t]+(?:Slay|Defeat|Find)\b")
RECALLS_GOALS = re.compile(
    r"(?P<first>Weren[’\x27]t there (?:three|four|five|\d+) bosses\?)[ \t]+(?:He|She) frowned\.[ \t]+"
    r"(?P<second>What were they, again\?)[ \t]+(?:He|She) tried remembering, and the box popped back up[—–]")
GOAL_HERE = re.compile(rf"\bwhere (?P<name>{NAME}) was\.")
ASKS_FOR_A_FIGHT = re.compile(
    r"(?:He|She) walked up front-on\.[ \t]+(?:He|She) let them get a good long look at (?:him|her)\.[ \t]+"
    r"(?P<thought>Please\.[ \t]+Please, give me a fight!)")
DRAWS_EYE = re.compile(rf"\bwhat caught (?P<name>{NAME})[’\x27]s eye\b",re.I)
TRIES_TO_FIGHT_BACK = re.compile(r"They tried, to be sure\.[ \t]+The [a-z-]+ (?:scored|landed)\b")
BRACES_TO_STRIKE = re.compile(
    r"(?:His|Her) arm burned white-hot, (?:his|her) fist steaming with essence\.[ \t]+"
    r"(?P<thought>Here goes nothing\.)[ \t]+(?:His|Her) arm moved\b")
AFTER_IMPACT = re.compile(rf"Then silence\.[ \t]+(?P<name>{NAME}) knelt in\b")
FACES_THE_CHALLENGE = re.compile(rf"Time for (?P<name>{NAME}) to uphold (?:his|her) end of the bargain\.")
WEIGHS_AN_OPPONENT = re.compile(
    r"The [A-Za-z ]{3,50} was (?:bigger|stronger) than (?:him|her), and (?:higher|better) [Ll]eveled than (?:him|her),")
BRACES_FOR_FIGHT = re.compile(r"Here goes nothing(?:[….]+)")
RECOGNIZES_TACTIC = re.compile(r"That[’\x27]s my trick\.")
STARES_IN_DISBELIEF = re.compile(rf"(?P<name>{NAME}) stared in disbelief\.")
ASKS_ABOUT_TACTIC = re.compile(r'Then (?:snorted|asked)\.[ \t]+["“]You planned that\?["”]')
EXPLAINS_TACTIC = re.compile(r'["“]It[’\x27]s insurance!["”][ \t]+said\b')
PRIVATE_VOW = re.compile(
    r"\bbeating to the tune of (?:one|a) anthem[—–](?P<thought>I will not [a-z ]{3,30}!)$")
HAS_NOTHING_LEFT = re.compile(rf"(?P<name>{NAME}) had nothing left\.")
REACTS_TO_INJURY = re.compile(
    rf"(?:He|She|And he|And she) caught (?:him|her) by the throat\b[^.!?]{{5,65}}\.[ \t]+"
    rf"And all (?P<name>{NAME}) knew was fear\.")
STRUGGLES = re.compile(r"(?:He|She) (?:thrashed|choked|struggled)\.[ \t]+(?:He|She) (?:choked|gasped|struggled)\.")
SOUNDLESS_CRY = re.compile(
    rf"(?P<name>{NAME}) opened (?:his|her) mouth and let out a (?:soundless|silent) (?:scream|cry)\.")
CHALLENGES_THE_BIRDS = re.compile(
    r"Time to get to work\.[ \t]+(?P<thought>I[’\x27]ll show you\.[ \t]+Stupid birds\.)")
RECOVERS_SCROLL = re.compile(r"This Skill Scroll contains\b")
READING_PREREQUISITE = re.compile(r"Prerequisite:[ \t]+\d+ (?:Minor|Major) Laws\b")
IMAGINES_ABSENT_FRIEND = re.compile(r"(?:…|\.{3})?If [A-Z][\w’-]+ were here, (?:he|she)[’\x27]d be\b")
ENTERED_ALONE = re.compile(rf"(?P<name>{NAME}) peered in, scratching (?:his|her) head\.")
CHANGES_ESCAPE_PLAN = re.compile(r"New plan\.[ \t]+Time to bail\.")
NEAR_CRITICAL = re.compile(r"(?:He|She) was dropping dangerously close to Critical\.")
PREPARES_ESCAPE = re.compile(
    r"(?:He|She) had to get (?:the hell )?out\b[^.!?]{12,85}\.[ \t]+(?:He|She) readied a "
    r"[A-Z][a-z]+ [A-Z][a-z]+[—–]")
SENSES_ENEMY_REACT = re.compile(rf"(?P<name>{NAME}) felt the [A-Za-z -]{{3,35}}[’\x27]s disbelief\.")
ALLY_STANDS_OVER_FIGHTER = re.compile(
    rf"(?:But |Then )?(?P<name>{NAME}) was there (?:too, )?standing over (?:him|her)\b")
ADDRESSES_BRAWLER = re.compile(
    rf"(?P<name>{NAME}) snorted\.[ \t]+(?P<thought>So you[’\x27]re a brawler now\.)")
RELATES_TO_BRAWLER = re.compile(
    r"(?:He|She) clenched (?:his|her) fists too\.[ \t]+Well\.[ \t]+(?P<thought>So am I\.)")
ROARS_BACK = re.compile(rf"\bAnd (?P<name>{NAME}) roared right back\b")
SPEECHLESS_QUESTIONS = re.compile(
    rf"(?P<name>{NAME}) was speechless\.[ \t]+"
    r"(?P<thought>Weren[’\x27]t they supposed to be [a-z ]{8,55}\?[ \t…]+Should they be doing that\?)")
OTHER_OBSERVES = re.compile(rf"To the side, (?P<name>{NAME}) looked on\b")


def witnessed_direct_reactions(blocks,index,scene,scenes,names,text,marked):
    def nearby(offset):
        pos = index + offset
        if 0 <= pos < len(blocks) and scenes[blocks[pos].id] == scene:
            return visible_source(blocks[pos])
        return ''

    def owner(match):
        if match:
            actors = addressed_owners(match['name'],names)
            if len(actors)==1:
                return next(iter(actors))

    if recall:=RECALLS_GOALS.fullmatch(text):
        actor = owner(GOAL_HERE.search(nearby(4)))
        if actor and all(SHOWS_GOAL_LIST.match(nearby(offset)) for offset in (1,2,3)):
            for group in ('first','second'):
                yield actor,recall.span(group),index,index+4
    if (plea:=ASKS_FOR_A_FIGHT.fullmatch(text)) and TRIES_TO_FIGHT_BACK.match(nearby(1)):
        if actor:=owner(DRAWS_EYE.search(nearby(-6))):
            yield actor,plea.span('thought'),index-6,index+1
    if strike:=BRACES_TO_STRIKE.match(text):
        if actor:=owner(AFTER_IMPACT.match(nearby(1))):
            yield actor,strike.span('thought'),index,index+1
    if BRACES_FOR_FIGHT.fullmatch(text) and WEIGHS_AN_OPPONENT.match(nearby(-1)):
        if actor:=owner(FACES_THE_CHALLENGE.fullmatch(nearby(-2))):
            yield actor,(0,len(text)),index-2,index
    if (RECOGNIZES_TACTIC.fullmatch(text) and ASKS_ABOUT_TACTIC.fullmatch(nearby(-1))
            and EXPLAINS_TACTIC.match(nearby(1))):
        if actor:=owner(STARES_IN_DISBELIEF.fullmatch(nearby(-2))):
            yield actor,(0,len(text)),index-2,index+1
    if vow:=PRIVATE_VOW.search(text):
        if actor:=owner(HAS_NOTHING_LEFT.fullmatch(nearby(-3))):
            yield actor,vow.span('thought'),index-3,index
    if text=='NO!' and (0,len(text)) in marked and STRUGGLES.match(nearby(1)):
        actor = owner(REACTS_TO_INJURY.fullmatch(nearby(-1)))
        if actor and actor==owner(SOUNDLESS_CRY.match(nearby(2))):
            yield actor,(0,len(text)),index-1,index+2
    if ((birds:=CHALLENGES_THE_BIRDS.fullmatch(text)) and READING_PREREQUISITE.match(nearby(-1))
            and RECOVERS_SCROLL.match(nearby(-2)) and IMAGINES_ABSENT_FRIEND.match(nearby(1))):
        for offset in range(-15,-24,-1):
            if actor:=owner(ENTERED_ALONE.match(nearby(offset))):
                yield actor,birds.span('thought'),index+offset,index+1
                break
    if (CHANGES_ESCAPE_PLAN.fullmatch(text) and NEAR_CRITICAL.fullmatch(nearby(-1))
            and PREPARES_ESCAPE.fullmatch(nearby(1))):
        allies = {owner(ALLY_STANDS_OVER_FIGHTER.match(nearby(offset))) for offset in range(3,8)} - {None}
        for offset in range(3,10):
            actor = owner(SENSES_ENEMY_REACT.match(nearby(offset)))
            if actor and len(allies)==1 and actor not in allies:
                yield actor,(0,len(text)),index-1,index+offset
                break
    if (challenge:=ADDRESSES_BRAWLER.fullmatch(text)) and RELATES_TO_BRAWLER.fullmatch(nearby(1)):
        actor = owner(challenge)
        if actor and actor==owner(ROARS_BACK.search(nearby(2))):
            yield actor,challenge.span('thought'),index,index+2
    if (parallel:=RELATES_TO_BRAWLER.fullmatch(text)) and (actor:=owner(ADDRESSES_BRAWLER.fullmatch(nearby(-1)))):
        if actor==owner(ROARS_BACK.search(nearby(1))):
            yield actor,parallel.span('thought'),index-1,index+1
    if (questions:=SPEECHLESS_QUESTIONS.fullmatch(text)) and (actor:=owner(questions)):
        if (observer:=owner(OTHER_OBSERVES.match(nearby(1)))) and observer!=actor:
            yield actor,questions.span('thought'),index,index+1


REFUSES_TO_BACK_DOWN = re.compile(r"Okay, (?:fuck|damn) this thing\.", re.I)
RECOVERS_FROM_WOUND = re.compile(
    r'(?P<actor>He|She) scrambled up, and the next strike cut a burning line down (?:his|her) chest\.')
DODGES_AND_RETALIATES = re.compile(
    r'The next time it came in [^.!?]{6,55} charge, (?:he|she) ducked the [a-z]+ and '
    r'(?:clobbered|struck|hit) it in the face\.')
COUNTERATTACKER = re.compile(
    rf'(?:^|[.!?][ \t]+)It (?:jabbed|lunged|struck), and when (?P<name>{NAME}) '
    r'(?:grabbed|swiped|lunged) at it, it (?:hastily )?backed out of range\.')
RELUCTANT_FIRST_PERSON = re.compile(r"Don[’\x27]t tell me I(?:[’\x27]ll| will) have to(?:…|\.{3})", re.I)
SIGH_OF_RESIGNATION = re.compile(
    rf'[ \t]+(?P<name>{NAME}) sighed\.[ \t]+Oh, well![ \t]+(?:He|She) was in this deep already\.')
PREPARES_ANOTHER_RESPONSE = re.compile(
    r'It was coming at (?:him|her) with another [^.!?]{4,65}, but (?:he|she) probably couldn[’\x27]t take another')
ANTICIPATES_TROUBLE = re.compile(r'This is about to get interesting!', re.I)
LAUGHS_UNDER_PRESSURE = re.compile(r'(?:He|She) (?:wheezed|let) out a laugh\.[ \t]*')
RECALLS_OPPONENT_SKILL = re.compile(
    rf'(?P<name>{NAME}) (?:blinked|frowned), then the thought flooded back to (?:him|her), that skill[—–]')
SKILL_DISPLAY_HEADLINE = re.compile(r'[A-Z][\w’\x27 -]{2,65} \(Active\) \[[A-Z][a-z]+\]')
SKILL_EFFECT_DESCRIPTION = re.compile(r'When its health falls below\b')
REACTS_TO_OPPONENT = re.compile(
    rf'\b(?:so hard|so violently) (?P<name>{NAME}) was shocked (?:his|her)\b')
INVITES_ATTACK = re.compile(r'Come (?:and )?get me!', re.I)
READY_FOR_ATTACK = re.compile(
    r'(?:He|She) wrapped (?:his|her) [A-Z][a-z]+ around one arm,[^“”"\r\n]{20,165}'
    r'\b(?:He|She) grinned a challenge at them all\.[ \t]*')
PLAN_UNDER_PRESSURE = re.compile(
    rf'(?P<name>{NAME}) was getting dangerously close to \d+%\.[ \t]+This wouldn[’\x27]t do\.')
TAKES_UP_CHALLENGE = re.compile(r'And like [^.!?]{8,60}, they lunged for (?:him|her)\.')
CHANGES_TO_A_SIMPLE_PLAN = re.compile(r"Fine\.[ \t]+Let[’\x27]s make this simple\.", re.I)
BECOMES_ANNOYED = re.compile(r'\b(?:He|She) was starting to get annoyed\.[ \t]*$')
DISMANTLES_THE_ATTACKER = re.compile(
    r'The next time it came for (?:him|her), (?:he|she) chopped clean through one of its legs\.')
GRABS_THE_FIGHTER = re.compile(r'Then its arms clamped down around (?:him|her)\b')
FIGHTER_FEELS_CRUSHED = re.compile(rf'\b[Aa]nd in that moment, (?P<name>{NAME}) experienced a force like\b')


def witnessed_combat_reactions(blocks,index,scene,scenes,names,text,marks,*,encounter_reactions=False):
    """Use a printed reaction and the named viewpoint before or after the related action."""
    from .dialogue_self_report import usable

    def nearby(offset):
        position = index + offset
        if 0 <= position < len(blocks):
            block = blocks[position]
            if scenes[block.id] == scene and usable(block):
                return visible_source(block)
        return ''

    def owner(cue):
        if cue:
            actors = addressed_owners(cue['name'], names)
            if len(actors) == 1:
                return next(iter(actors))

    for start,end in marks:
        if encounter_reactions and (witness := witnessed_encounter_reaction(text, start, end, nearby, owner)):
            fighter, first, last = witness
            yield fighter,(start,end),index+first,index+last
            continue
        speech = text[start:end]
        if (not start and end == len(text) and REFUSES_TO_BACK_DOWN.fullmatch(speech)
                and RECOVERS_FROM_WOUND.fullmatch(nearby(-1)) and DODGES_AND_RETALIATES.match(nearby(1))):
            if fighter := owner(COUNTERATTACKER.search(nearby(2))):
                yield fighter,(start,end),index-1,index+2
        elif (not start and RELUCTANT_FIRST_PERSON.fullmatch(speech)
                and PREPARES_ANOTHER_RESPONSE.match(nearby(1))):
            if fighter := owner(SIGH_OF_RESIGNATION.match(text,end)):
                yield fighter,(start,end),index,index+1
        elif (ANTICIPATES_TROUBLE.fullmatch(speech) and LAUGHS_UNDER_PRESSURE.fullmatch(text,0,start)
                and SKILL_DISPLAY_HEADLINE.fullmatch(nearby(-2)) and SKILL_EFFECT_DESCRIPTION.match(nearby(-1))):
            if ((fighter := owner(RECALLS_OPPONENT_SKILL.fullmatch(nearby(-3))))
                    and fighter == owner(REACTS_TO_OPPONENT.search(nearby(1)))):
                yield fighter,(start,end),index-3,index+1
        elif (INVITES_ATTACK.fullmatch(speech) and READY_FOR_ATTACK.fullmatch(text,0,start)
                and TAKES_UP_CHALLENGE.match(nearby(1))):
            if fighter := owner(PLAN_UNDER_PRESSURE.match(nearby(-4))):
                yield fighter,(start,end),index-4,index+1
        elif (CHANGES_TO_A_SIMPLE_PLAN.fullmatch(speech) and BECOMES_ANNOYED.search(text,0,start)
                and DISMANTLES_THE_ATTACKER.match(nearby(1)) and GRABS_THE_FIGHTER.match(nearby(2))):
            if fighter := owner(FIGHTER_FEELS_CRUSHED.search(nearby(3))):
                yield fighter,(start,end),index,index+3


QUESTIONS_A_LEARNED_WEAPON_SKILL = re.compile(r'[A-Z][a-z]+ Combat [IVXLCDM]+, eh\?')
HANDLES_THE_FALLEN_SPEAR = re.compile(
    r"(?:He|She) picked up the fallen [\w-]+[’\x27]s spear\..+\bknew just where to grip it to keep it balanced\.[ \t]*")
SPEAR_THRUST_AT_FIGHTER = re.compile(
    r'The [a-z-]+ launched itself at (?:him|her)\.[ \t]+Its spear shot for (?:his|her) throat\.')
RETURNS_TO_FALLEN_ENEMY = re.compile(rf'(?P<name>{NAME}) turned back to the [a-z-]+ on the ground\.')
ANSWERS_THE_BITE = re.compile(r"Oh, is that what we[’\x27]re doing\?", re.I)
IS_BITTEN = re.compile(r'It bit at (?:him|her)\.[ \t]*')
BITES_AND_TAKES_HOLD = re.compile(
    rf'[ \t]*So (?:he|she) bit back, latched onto a flap of ear, .+?\bwith one last jerk (?P<name>{NAME}) tore it clean off')
LOCKS_THE_ENEMY_IN_PLACE = re.compile(r'(?:He|She) got (?:his|her) arms around its throat and firmed a chokehold\.')
HEALTH_DROP_NOTICE = re.compile(r'Warning[!:][ \t]+Health under \d+%!?')
KEEPS_DISTANCE = re.compile(r"Yeah, I(?:[’\x27]m| am) not getting close to that thing[.!]", re.I)
WAITS_WITH_CHAINS = re.compile(
    r'[ \t]*So (?:he|she) drew out (?:his|her) chains and waited for it to circle back around\b')
CHARGES_PAST_FIGHTER = re.compile(
    r'Its enormous arms struck a tree, swiped clean through it\b')
GOLEM_TRIES_TO_BREAK_HOLD = re.compile(
    rf'\b[Tt]he golem tried wrenching out its arm, but once (?P<name>{NAME}) had a bite,')
APPRECIATES_OPPONENT = re.compile(r'Oh, this thing is good[.!]', re.I)
ANTICIPATES_HYDRAULIC_PUNCH = re.compile(r'\ba Hydraulic Punch was coming\.[ \t]*$')
SUSPECTS_A_TRAP = re.compile(rf'\bbut (?P<name>{NAME}) had a strong suspicion it[—–].+?honey trap\.')
BRACES_FOR_PUNCH = re.compile(
    r'All (?:he|she) could do was throw up (?:his|her) arms and grit (?:his|her) teeth\.[ \t]+The fist shot out')
COUNTS_REMAINING_ATTACKERS = re.compile(r'Shit, but there are still so many of them[.!]', re.I)
HURT_BY_AXE = re.compile(rf'Then an axe scored a gash in (?P<name>{NAME})[’\x27]s side\.')
NEARS_HALF_HEALTH = re.compile(
    rf'(?P<name>{NAME}) was getting dangerously close to 50%\.[ \t]+This wouldn[’\x27]t do\.')
ACKNOWLEDGES_AN_OPPONENT = re.compile(r'Okay\.[ \t]+I see you[.!]', re.I)
LICKS_BLOODIED_LIPS = re.compile(
    r'It marched after (?:him|her), and (?:he|she) licked (?:his|her) bloodied lips\.[ \t]*$')
GOLEM_RAISES_FISTS = re.compile(
    rf'The [Gg]olem raised fists of its own, three times the size of (?P<name>{NAME})[’\x27]s,')
DODGES_AND_COUNTERS = re.compile(
    r'This time, it came straight for (?:his|her) head, .+?\b(?:he|she) ducked, smashing an elbow into its chin\.')


def witnessed_encounter_reaction(text, start, end, nearby, owner):
    speech = text[start:end]
    if (QUESTIONS_A_LEARNED_WEAPON_SKILL.fullmatch(speech)
            and HANDLES_THE_FALLEN_SPEAR.fullmatch(text, 0, start)
            and SPEAR_THRUST_AT_FIGHTER.match(nearby(1))):
        if fighter := owner(RETURNS_TO_FALLEN_ENEMY.match(nearby(3))):
            return fighter, 0, 3
    if (ANSWERS_THE_BITE.fullmatch(speech) and IS_BITTEN.fullmatch(text, 0, start)
            and HEALTH_DROP_NOTICE.fullmatch(nearby(-1)) and LOCKS_THE_ENEMY_IN_PLACE.match(nearby(1))):
        if fighter := owner(BITES_AND_TAKES_HOLD.match(text, end)):
            return fighter, -1, 1
    if (not start and KEEPS_DISTANCE.fullmatch(speech) and WAITS_WITH_CHAINS.match(text, end)
            and CHARGES_PAST_FIGHTER.search(nearby(-1))):
        if fighter := owner(GOLEM_TRIES_TO_BREAK_HOLD.search(nearby(3))):
            return fighter, -1, 3
    if (APPRECIATES_OPPONENT.fullmatch(speech) and ANTICIPATES_HYDRAULIC_PUNCH.search(text, 0, start)
            and BRACES_FOR_PUNCH.match(nearby(1))):
        if fighter := owner(SUSPECTS_A_TRAP.search(nearby(-3))):
            return fighter, -3, 1
    if not start and COUNTS_REMAINING_ATTACKERS.fullmatch(speech) and HEALTH_DROP_NOTICE.fullmatch(nearby(-1)):
        fighter = owner(HURT_BY_AXE.match(nearby(-2)))
        if fighter and fighter == owner(NEARS_HALF_HEALTH.match(nearby(1))):
            return fighter, -2, 1
    if (ACKNOWLEDGES_AN_OPPONENT.fullmatch(speech) and LICKS_BLOODIED_LIPS.search(text, 0, start)
            and DODGES_AND_COUNTERS.match(nearby(1))):
        if fighter := owner(GOLEM_RAISES_FISTS.match(nearby(-4))):
            return fighter, -4, 1
