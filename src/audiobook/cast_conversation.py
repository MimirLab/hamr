"""Resolve pronoun-led dialogue inside a witnessed two-person conversation."""
from collections import defaultdict
from itertools import groupby, pairwise
import re

from .dialogue_context import compatible, named_roles, narration_index, vocative
from .dialogue_exchange import NEW_PARTICIPANT, SECOND_PERSON
from .dialogue_explanations import CONFIRMATION, FIRST_PERSON, _body_source, _source_paragraph, _uninterrupted_proof
from .dialogue_visits import EXIT, narrative


RECIPROCAL_REACTION = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:grinned|smiled|laughed|frowned|looked|glared) at (?P<other>him|her)\.[ \t]*',re.I)
REFLECTIVE_BEAT = re.compile(
    r"(?P<actor>he|she) (?:wasn['’]t sure|was not sure|paused|thought|considered|realized|decided|"
    r"wondered|hesitated|looked|nodded|shrugged|smiled)\b[^.!?]{0,150}[.!?][ \t]*",re.I)
NAMED_BEAT = re.compile(
    r'[ \t]+(?:hummed|sighed|smiled|laughed|nodded|looked up|turned back)(?: [a-z]+ly)?\.[ \t]*$')
FINAL_PRONOUN_SENTENCE = re.compile(r'(?:^|(?<=[.!?]))[ \t]*(?P<actor>he|she)\b[^.!?]+[.!?][ \t]*$',re.I)
PRONOUN_REPORT = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:said|asked|replied|answered|added)'
    r'(?: [a-z]+ly|,[ \t]+[a-z]+ing (?:his|her|their) [a-z]+)?\.[ \t]*',re.I)
SPEAKER_CHANGE = re.compile(r'\b(?:he|she|they|someone|somebody) (?:said|asked|answered|replied|called out)\b',re.I)
ASKS_FOR_DETAILS = re.compile(
    r'(?:so[, ]+|well[, ]+)?(?:tell me\b|I (?:want|need) to know\b|(?:how|what|where)\b[^?]{1,150}\?)',re.I)
REFINES_QUESTION = re.compile(r'(?:no[, ]+|well[, ]+)?(?:I (?:mean|meant)|what I meant was)\b',re.I)
INVITATION = re.compile(r'(?:well[, ]+)?you (?:can|could|may|should)\b',re.I)
REFUSAL = re.compile(
    r"\bI(?:['’]m not| am not| won['’]t| will not| would rather not| don['’]t want to| do not want to)\b"
    r"|^(?:no[,!] (?:thanks|thank you)|no thanks)[.!]?",re.I)
JOINT_MOVEMENT = re.compile(
    r'(?:They|The two of them) (?:were (?:passing|walking|moving|heading)|passed|walked|moved|'
    r'went|headed|continued|made their way)\b[^.!?]{1,170}\.')
SELF_INTERRUPTION = re.compile(
    r"(?:I[ \t]*(?:—|–|--|…|\.\.\.)[ \t]*)?(?:wait(?: a (?:minute|second|moment))?|hold on)[.!?]",re.I)
HALTING_BEAT = re.compile(
    r'(?P<actor>he|she) (?:stilled|froze|stopped(?: short| walking| talking)?|'
    r'grew still|went still|fell silent|broke off)\.[ \t]*',re.I)
NOTICES_CHANGE = re.compile(
    r'(?:something (?:feels|seems|looks|sounds|is)|(?:did|can) you (?:hear|see|feel|smell))\b',re.I)


def _matches_actor(pattern, wording, actor):
    return bool((match:=pattern.fullmatch(wording)) and match['actor'].casefold()==actor)


def _tag(row):
    if len(row.parts)==1:
        return PRONOUN_REPORT.fullmatch(row.after)
    if len(row.parts)==2:
        return PRONOUN_REPORT.fullmatch(row.text,row.parts[0]['end'],row.parts[1]['start'])


def _details_request(row, actor):
    return (not row.before.strip() and (len(row.parts)==1 or not row.after.strip())
            and (tag:=_tag(row)) and tag['actor'].casefold()==actor
            and ASKS_FOR_DETAILS.match(row.words(0)))


def _explanation(row, actor):
    if row.after.strip() or not _matches_actor(REFLECTIVE_BEAT,row.before,actor):
        return False
    for left,right in pairwise(row.parts):
        gap = row.text[left['end']:right['start']].strip()
        if (not (beat:=REFLECTIVE_BEAT.match(gap)) or beat['actor'].casefold()!=actor
                or SPEAKER_CHANGE.search(gap)):
            return False
        if (rest:=gap[beat.end():].strip()):
            last = FINAL_PRONOUN_SENTENCE.search(rest)
            if not last or last['actor'].casefold()!=actor:
                return False
    return True


def _opening_before(groups,index,get_row,actor,other,order):
    """Find a tagged request, its continuous answer, and the requester's clarification."""
    if index<3 or len(groups[index-1])!=1:
        return None
    clarification = get_row(groups[index-1])
    if (not clarification or clarification.before.strip() or clarification.after.strip()
            or not REFINES_QUESTION.match(clarification.words()) or not clarification.words().endswith('?')
            or order[clarification.block.id]!=order[groups[index][0]['parts'][0]['block']]-1):
        return None
    earlier = []
    previous = order[clarification.block.id]
    for group in reversed(groups[max(0,index-6):index-1]):
        row = get_row(group)
        if not row or order[row.block.id]!=previous-1:
            return None
        if (earlier and len(group)<=2 and _details_request(row,actor)
                and any(FIRST_PERSON.search(part.words(i)) for part in earlier for i in range(len(part.parts)))):
            return previous-1,group,tuple(q for part in reversed(earlier) for q in part.quotes),clarification.quotes
        if len(group)>3 or not _explanation(row,other):
            return None
        earlier.append(row)
        previous -= 1


def _decline_after(groups,index,get_row,blocks,order,actor):
    """Trace a refusal through the same speaker's interruption and immediate alert."""
    if index+5>=len(groups):
        return None
    refusal,reason,alert = groups[index+3:index+6]
    if tuple(map(len,(refusal,reason,alert)))!=(1,2,1):
        return None
    rows = [get_row(group) for group in (refusal,reason,alert)]
    if any(row is None for row in rows):
        return None
    decline,reasoning,warning = rows
    proposal = order[groups[index+2][0]['parts'][0]['block']]
    a,b,c = (order[row.block.id] for row in rows)
    if (a!=proposal+1 or b-a not in (1,2) or c!=b+1
            or decline.before.strip() or decline.after.strip() or not REFUSAL.search(decline.words())
            or reasoning.before.strip() or reasoning.after.strip()
            or not (tag:=_tag(reasoning)) or tag['actor'].casefold()!=actor
            or not FIRST_PERSON.search(reasoning.words(0)) or not SELF_INTERRUPTION.fullmatch(reasoning.words())
            or warning.after.strip() or not _matches_actor(HALTING_BEAT,warning.before,actor)
            or not NOTICES_CHANGE.match(warning.words())):
        return None
    if b==a+2 and not JOINT_MOVEMENT.fullmatch(blocks[a+1].source):
        return None
    return c,(*refusal,*reason,*alert),alert[0]['id']


def reciprocal_reply(answer,remark,offer):
    if (answer.before.strip() or answer.after.strip() or not CONFIRMATION.match(answer.words().lstrip(' ….'))
            or remark.before.strip() or not (reaction:=RECIPROCAL_REACTION.fullmatch(remark.after))
            or not FIRST_PERSON.search(remark.words()) or not SECOND_PERSON.search(remark.words())
            or offer.after.strip() or not INVITATION.match(offer.words())):
        return None
    actor = reaction['actor'].casefold()
    other = {'him':'he','her':'she'}[reaction['other'].casefold()]
    if actor!=other and _matches_actor(REFLECTIVE_BEAT,offer.before,other):
        return actor,other


def witnessed_pronoun_conversation(analysis, fragments, speaker):
    """Bind opposing pronouns to a witnessed pair before propagating a turn."""
    order = analysis.block_order
    blocks = analysis.document.blocks
    scenes = analysis.discovery['block_scenes']
    groups = [tuple(group) for _,group in groupby(fragments,key=lambda q:q['parts'][0]['block'])]
    positions = defaultdict(list)
    for fragment in fragments:
        for part in fragment['parts']:
            positions[part['block']].append(part)

    for index,(confirmation,response,proposal) in enumerate(zip(groups,groups[1:],groups[2:])):
        if tuple(map(len,(confirmation,response,proposal)))!=(1,1,1):
            continue
        respondent,asker = speaker(confirmation[0]),speaker(response[0])
        if not respondent or not asker or respondent==asker or speaker(proposal[0])!=respondent:
            continue
        scene = confirmation[0]['scene']

        def get_row(group):
            return _source_paragraph(group,scene,blocks,order,analysis.manual)

        rows = [get_row(group) for group in (confirmation,response,proposal)]
        if any(row is None for row in rows):
            continue
        answer,remark,offer = rows
        start = order[answer.block.id]
        if ([order[row.block.id] for row in rows]!=list(range(start,start+3))
                or not (speakers:=reciprocal_reply(answer,remark,offer))):
            continue
        actor,other = speakers
        if not compatible(analysis.roles[asker],actor) or not compatible(analysis.roles[respondent],other):
            continue
        names = named_roles(analysis.roles,scene)
        pair = {asker,respondent}
        if not names:
            continue

        def nearby_name(first,last):
            for pos in range(last,first-1,-1):
                block = blocks[pos]
                text = _body_source(block,analysis.manual)
                if text is None or scenes.get(block.id)!=scene:
                    return None
                if any(owner==asker and NAMED_BEAT.match(text,end) and (not text[:begin].strip()
                       or text[:begin].rstrip().endswith(('.', '!', '?')))
                       for begin,end,owner in narration_index(text,positions[block.id],names)):
                    return pos

        def proof_through(first,last):
            selected = blocks[first:last+1]
            if any(scenes.get(block.id)!=scene for block in selected):
                return None
            proof = _uninterrupted_proof(selected,analysis.manual)
            if not proof:
                return None
            for block in selected:
                text = _body_source(block,analysis.manual)
                spans = positions[block.id]
                if any(owner not in pair for _,_,owner in narration_index(text,spans,names)):
                    return None
                prose = narrative(text,spans,0,len(text))
                if NEW_PARTICIPANT.search(prose) or EXIT.search(prose):
                    return None
            return proof

        def acceptable(assignments):
            return all(owner not in q.get('excluded_speakers',())
                       and vocative(get_row((q,)).words(),names) in (None,*(pair-{owner}))
                       for q,owner in assignments)

        if opening:=_opening_before(groups,index,get_row,actor,other,order):
            first,request,explanations,clarification = opening
            if first and nearby_name(first-1,first-1) is not None and (proof:=proof_through(first-1,start+2)):
                assignments = [(q,asker) for q in (*request,*clarification)]
                assignments.extend((q,respondent) for q in explanations)
                if acceptable(assignments):
                    yield assignments,pair,proof,None

        if ending:=_decline_after(groups,index,get_row,blocks,order,actor):
            last,decline,replaceable = ending
            first = nearby_name(max(0,start-12),start-1)
            if first is not None and (proof:=proof_through(first,last)):
                assignments = [(q,asker) for q in decline]
                if acceptable(assignments):
                    yield assignments,pair,proof,replaceable
