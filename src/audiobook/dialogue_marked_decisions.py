"""Read an authored reaction when its speaker is established by the surrounding action."""

import re

from .core import digest
from .dialogue_analysis import visible_source
from .dialogue_context import addressed_owners, named_roles, narration_index, protected_ownership
from .dialogue_exchange import VISIT_BREAK
from .dialogue_explanations import Paragraph, _paragraph_proof, _uninterrupted_proof
from .dialogue_identity import heading
from .dialogue_self_report import ACTOR, continuing_thought_subject, part, usable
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


def witnessed_marked_decisions(blocks,scenes,roles,fragments,occupied,seen):
    quotations = {}
    for fragment in fragments:
        for p in fragment['parts']:
            quotations.setdefault(p['block'],[]).append((p,fragment['speaker']))
    labels = {}
    for index,block in enumerate(blocks):
        if not block.locator.get('inline_semantics') or not usable(block):
            continue
        text = visible_source(block)
        scene = scenes[block.id]
        if scene not in labels:
            labels[scene] = named_roles(roles,scene)
        for span in marked_parts(block,text):
            found = choice(blocks,index,span,scene,scenes,labels[scene],roles,occupied)
            if found:
                owner,(start,end),first,last = found
                scope = blocks[first:last+1]
                if any(scenes[b.id]!=scene for b in scope):
                    continue
                proof = _uninterrupted_proof(scope,None)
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
                if not resumed:
                    continue
                owner,proof = resumed
            if (not owner or any(start<p['end'] and p['start']<end for p,_ in quotations.get(block.id,()))
                    or any(start<right and left<end for left,right in seen.get(block.id,()))
                    or any(speaker not in (None,owner) for _,speaker in quotations.get(block.id,()))):
                continue
            yield scene,owner,[part(block,start,end)],None,proof
