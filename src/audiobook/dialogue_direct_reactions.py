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
