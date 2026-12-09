"""Keep a named speaker's turns attached to a witnessed conversation."""

import re

from .cast_sequence import ACKNOWLEDGMENT, assignments, bare
from .dialogue_context import addressed_owners
from .dialogue_exchange import ASKING_PURPOSE, SECOND_PERSON
from .dialogue_identity import PERSON_TOKEN, address
from .dialogue_reactions import gap


NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
RECOGNITION = re.compile(
    rf"(?i:you(?:['’]re| are)) (?P<name>{NAME}),[ \t]+(?i:aren['’]t you|is that right)\?"
    r"(?:[ \t]+(?P=name)[,.!])?")
NAMED_FACE = re.compile(
    rf'[ \t]+(?P<name>{NAME}) (?:said|asked|murmured|purred|replied)'
    r'(?:[ ,]+[^.!?;:“”"\n]{2,95})?\.[ \t]+(?:Then )?(?P<actor>he|she) '
    r'(?:smirked|smiled|grinned|frowned)\.[ \t]*')
CLAIMS_LINE = re.compile(
    r'(?P<actor>He|She) (?:came up with|thought of|had come up with) '
    r'(?:that (?:one|line|reply|retort)|the (?:line|reply|retort|remark))'
    r'(?: (?:on the spot|just then|right there))?'
    r'(?:,[ \t]+[^.!?;:“”"\n]{2,65})?\.[ \t]*')
FROWNING_QUESTION = re.compile(
    r'(?P<actor>He|She) (?:(?:started|began) (?:frowning|scowling)|frowned|scowled)\.[ \t]*')
TWO_PERSON_REPORT = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:said|asked|answered|replied|snarled|snapped|murmured)'
    r'(?: (?:[a-z]+ly|with (?:a|an) (?:smile|smirk|laugh|sigh|frown))'
    r'|,[ \t]+(?:grinning|frowning|smiling|sighing))?\.[ \t]*',re.I)
FACIAL_GESTURE = re.compile(
    r'(?P<actor>He|She) (?:waggled|raised|arched|lifted) (?P<own>his|her) eyebrows?'
    r'(?:, (?:just )?in case (?P<partner>he|she) [^.!?;:“”"\n]{3,85})?\.[ \t]*')
FOLLOWS = re.compile(
    r'(?:So )?(?P<actor>[Hh]e|[Ss]he) (?:(?:plastered on|put on|forced) '
    r'(?P<own>his|her|a) (?:[a-z-]+ ){0,2}(?:smile|grin)(?: again)? and )?'
    r'(?:ran|walked|hurried|went|strode) after (?P<object>him|her)\.[ \t]*')
CATCHES_UP = re.compile(
    r'(?P<actor>He|She) (?:ran|hurried|moved|walked) to catch up\.[ \t]*')
RELATIONSHIP = r'boyfriend|girlfriend|husband|wife|partner|fianc[eé]e?'
NAMES_RELATION = re.compile(
    rf"\bI[ \t]+(?:already )?have[ \t]+(?:a|an)[ \t]+(?P<relation>{RELATIONSHIP})\b",re.I)
RELATION_ECHO = re.compile(rf'\b(?:your|a|the) (?:[a-z0-9-]+ ){{0,2}}(?P<relation>{RELATIONSHIP})\b',re.I)
NAMED_REFLECTION = re.compile(
    rf'(?:Now |Still |Then )?(?P<name>{NAME}) (?:hoped|wished|thought|wondered) '
    rf'(?P<possessive>his|her) (?P<relation>{RELATIONSHIP})\b')
PRONOUNS = {'he':('she','his','her','her'),'she':('he','her','his','him')}
MAX_EXCHANGE_BLOCKS = 24
CUTOFF = ('—','–','--')
HESITANT_CUTOFF = re.compile(r'(?:uh+|um+|ah+|er+)[ \t]*(?:—|–|--)',re.I)
CONTINUES_POINT = re.compile(r"\bI (?:told|reminded|asked|said to|mentioned to) you\b",re.I)
RESUMED_REPORT = re.compile(r'[ \t]*(?P<actor>he|she) (?:went on|continued)(?: [a-z]+ly)?\.[ \t]*',re.I)
HOLDS_TURN = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:said|continued)\.[ \t]+'
    r'(?P=actor) (?:held up|raised|lifted) (?:a|one|her|his) (?:finger|hand)\.[ \t]*'
    r'(?:(?P=actor) was (?:just getting started|not finished)\.[ \t]*)?',re.I)
STARTS_TO_EXPLAIN = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:let out (?:a|an) (?:[a-z-]+ )?sigh|sighed|took a breath)\.[ \t]*',re.I)


def _tag_subject(row):
    if len(row.parts)==1:
        tag = TWO_PERSON_REPORT.fullmatch(row.after)
    else:
        text = gap(row)
        tag = TWO_PERSON_REPORT.match(text)
        if tag and text[tag.end():]:
            movement = CATCHES_UP.fullmatch(text,tag.end())
            if not movement or movement['actor'].casefold()!=tag['actor'].casefold():
                return None
    return tag['actor'].casefold() if tag else None


def _actor_gesture(row, actor):
    partner,possessive,_,object_form = PRONOUNS[actor]
    if beat:=FACIAL_GESTURE.fullmatch(row.before):
        return (beat['actor'].casefold()==actor and beat['own']==possessive
                and beat['partner'] in (None,partner))
    if pursuit:=FOLLOWS.fullmatch(row.before):
        return (pursuit['actor'].casefold()==actor and pursuit['own'] in (None,possessive,'a')
                and pursuit['object']==object_form)
    return False


def _actor_rows(sequence, start, scene, names, speaker, actor):
    partner,_,partner_possessive,_ = PRONOUNS[actor]
    rows = []
    relation = None
    echoed = False
    heard_question = False
    for index in range(start+2,min(start+MAX_EXCHANGE_BLOCKS,len(sequence.blocks))):
        block = sequence.blocks[index]
        if sequence.scenes[block.id]!=scene or (text:=sequence.text(index)) is None:
            break
        fragments = sequence.turns.get(index,())
        if not fragments:
            if reflection:=NAMED_REFLECTION.match(text):
                if (rows and heard_question and echoed and index==rows[-1][0]+1
                        and addressed_owners(reflection['name'],names)=={speaker}
                        and reflection['possessive']==partner_possessive and reflection['relation']==relation):
                    return [row for _,row in rows],index
                break
            continue
        if (len(fragments) not in (1,2) or not (row:=sequence.row(index,scene,len(fragments)))
                or any(q.get('missing_opening') for q in fragments)):
            break
        tag = _tag_subject(row)
        if tag==partner and not row.before.strip() and (len(fragments)==1 or not row.after.strip()):
            match = NAMES_RELATION.search(row.words(0))
            if not match or not heard_question or relation:
                break
            relation = match['relation'].casefold()
        elif (len(fragments)==1 and not row.after.strip() and (reaction:=FROWNING_QUESTION.fullmatch(row.before))
                and reaction['actor'].casefold()==partner and ASKING_PURPOSE.fullmatch(row.words())
                and not heard_question):
            heard_question = True
        elif ((tag==actor and (len(fragments)==1 or not row.after.strip()))
              or (len(fragments)==1 and not row.after.strip() and _actor_gesture(row,actor))):
            if not heard_question or any(sequence.speaker(q) not in (None,speaker) for q in fragments):
                break
            echoed |= bool(relation and any(ref['relation'].casefold()==relation
                                           for ref in RELATION_ECHO.finditer(row.words())))
            rows.append((index,row))
        else:
            break
    return None


def addressed_conversation_turns(sequence):
    """Follow the reporting subject through tags and actions with a named closing witness."""
    for pos,fragments in sequence.turns.items():
        first = fragments[0]
        if len(fragments)!=2 or first.get('basis')!='explicit_reporting_clause' or not (speaker:=sequence.speaker(first)):
            continue
        scene = first['scene']
        row = sequence.row(pos,scene,2)
        claim = sequence.text(pos+1)
        if (not row or row.before.strip() or row.after.strip() or not claim or sequence.turns.get(pos+1)
                or not (recognition:=RECOGNITION.fullmatch(row.words(0)))
                or not (tag:=NAMED_FACE.fullmatch(gap(row)))
                or not (invented:=CLAIMS_LINE.fullmatch(claim))
                or invented['actor'].casefold()!=tag['actor']):
            continue
        names = sequence.names(scene)
        partners = addressed_owners(recognition['name'],names)
        if (len(partners)!=1 or speaker in partners or addressed_owners(tag['name'],names)!={speaker}
                or sequence.speaker(row.quotes[1]) not in (None,speaker)):
            continue
        if result:=_actor_rows(sequence,pos,scene,names,speaker,tag['actor']):
            rows,last = result
            if proof:=sequence.proof(pos,last,scene,{speaker,*partners}):
                yield [(row.quotes[1],speaker),*assignments(speaker,*rows)],proof,set()


def repeated_address_interruptions(sequence):
    """Resolve interrupted turns from repeated direct address and a named closing reply."""
    for pos,group in sequence.turns.items():
        if len(group)!=2 or group[0].get('basis')!='explicit_reporting_clause':
            continue
        scene = group[0]['scene']
        closing = sequence.row(pos,scene,2)
        listener = sequence.speaker(group[0])
        if not listener or not bare(closing) or not ACKNOWLEDGMENT.fullmatch(closing.words()):
            continue
        names = sequence.names(scene)
        addressed = address(closing.words(0))
        partners = addressed_owners(addressed[0],names) if addressed else set()
        if len(partners)!=1 or listener in partners:
            continue
        interrupted, = partners
        resumed,first_cutoff,held,second_cutoff,answer = (
            sequence.row(pos-offset,scene,count) for offset,count in ((5,2),(4,1),(3,2),(2,1),(1,1)))
        if (not bare(resumed) or not (resume:=RESUMED_REPORT.fullmatch(gap(resumed)))
                or not bare(held) or not (holding:=HOLDS_TURN.fullmatch(gap(held)))
                or resume['actor'].casefold()!=holding['actor'].casefold()
                or not held.words().endswith(CUTOFF) or not SECOND_PERSON.search(held.words())
                or not bare(answer) or not answer.words().endswith(CUTOFF)
                or not (recipient:=address(answer.words()))
                or addressed_owners(recipient[0],names)!={listener}):
            continue
        if not all(bare(row) and row.words().endswith(CUTOFF)
                   and addressed_owners(row.words().rstrip('—–-').rstrip(),names)=={interrupted}
                   for row in (first_cutoff,second_cutoff)):
            continue
        actors = {listener,interrupted}
        if not (proof:=sequence.proof(pos-5,pos,scene,actors)):
            continue
        yield [*assignments(listener,first_cutoff,second_cutoff),
               *assignments(interrupted,resumed,held,answer)],proof,set()

        opening,stammer,recall,second_stammer = (
            sequence.row(pos-offset,scene,count) for offset,count in ((9,2),(8,1),(7,1),(6,1)))
        if (not bare(opening) or not (opens:=STARTS_TO_EXPLAIN.fullmatch(gap(opening)))
                or opens['actor'].casefold()!=resume['actor'].casefold()
                or not SECOND_PERSON.search(opening.words())
                or not bare(recall) or not CONTINUES_POINT.match(recall.words())
                or not all(bare(row) and HESITANT_CUTOFF.fullmatch(row.words())
                           for row in (stammer,second_stammer))
                or not any(start==0 and owner==listener for start,_,owner in sequence.subjects(pos-10,scene))):
            continue
        if proof:=sequence.proof(pos-10,pos,scene,actors):
            yield [*assignments(listener,stammer,second_stammer),*assignments(interrupted,recall)],proof,set()
