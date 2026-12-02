"""Attribute an explanation between independently established conversational partners."""

from dataclasses import dataclass
from itertools import groupby, pairwise
import re

from .core import Block, digest
from .dialogue_actions import DIRECTED_WATCH_ASIDE
from .dialogue_analysis import ADVERBIAL_PRONOUN_REPORT, visible_source
from .dialogue_context import compatible, named_roles, protected_ownership, vocative
from .dialogue_exchange import EMBARRASSED_BEAT, NEW_PARTICIPANT, SECOND_PERSON


SPEECH_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:said|asked|replied|answered|added|continued)'
    r'(?:(?: [a-z]+ly)|(?:, (?:smiling|grinning|nodding)(?: [a-z]+ly)?))?[,.][ \t]*',re.I)
VIEWPOINT_LEAD = re.compile(
    r'(?P<actor>he|she) (?:supposed|thought|reckoned|reflected|figured)\.[ \t]+'
    r'(?:Speaking of(?: that| it)?(?:,[ \t]+actually)?|Come to think of it)[—–][ \t]*$',re.I)
INQUIRY = re.compile(r"(?:how|what|where|when|why|which|who|is|are|was|were|can|could|would|"
                     r"do|does|did|has|have)\b",re.I)
QUESTION_FOCUS = re.compile(r'\b(?:you|your|this|that|it|there)\b',re.I)
ECHO_QUESTION = re.compile(r'[\w-]+(?: [\w-]+){1,4}\?',re.I)
FIRST_PERSON = re.compile(r'\b(?:I|my|me|we|our)\b',re.I)
CONFIRMATION = re.compile(r"(?:yes|no|right|exactly|correct|that['’]s right|that's correct)[.!?,]",re.I)
COMPARISON = re.compile(r'\b(?:different|difference|better|worse|easier|harder)\b',re.I)
COMPARATIVE_ANSWER = re.compile(
    r'[^.?!,:]{1,45} (?:is|was|are|were) (?:much |far |a lot )?(?:better|worse|easier|harder)\b',re.I)
POSSESSED_TOPIC = re.compile(r'\bmy[ \t]+([^\W\d_]+)',re.I)
SILENCE = re.compile(r'(?:…|\.{3})')
SILENT_REACTION = re.compile(r'(?P<actor>he|she)(?:[’\']d)?\b',re.I)
CUTOFF_REACTION = re.compile(r'[ \t]+(?P<actor>He|She) (?:stopped|paused|broke off)\b')
DEMONSTRATIVE_INVITATION = re.compile(r"(?:let me (?:show|demonstrate)|i(?:['’]ll| will) show)\b",re.I)
REACTION_QUESTION = re.compile(r'(?:really|truly|seriously|are you sure)\?',re.I)
REACTION_PREFIX = re.compile(r'(?P<actor>He|She) (?:frowned|blinked|hesitated|raised an eyebrow)\.[ \t]+')

CALL_TO_WAIT = re.compile(r'(?:wait(?:, wait)?|hold on|hang on|one moment)[.!?]',re.I)
RESTRICTION = re.compile(r"\b(?:no|not|without|only|just|don['’]t|keep|unless)\b",re.I)
CONDITIONAL_WARNING = re.compile(r'(?:if|otherwise|in case)\b',re.I)
COMMITMENT = re.compile(r"(?:…|\.\.\.)?[ \t]*I(?:['’]ll| will)\b",re.I)


@dataclass(frozen=True)
class Paragraph:
    block: Block
    text: str
    quotes: tuple

    @property
    def parts(self):
        return tuple(row['parts'][0] for row in self.quotes)

    @property
    def before(self):
        return self.text[:self.parts[0]['start']]

    @property
    def after(self):
        return self.text[self.parts[-1]['end']:]

    def words(self, index=-1):
        part = self.parts[index]
        return self.text[part['start']+1:part['end']-1].strip()

    def tag(self):
        if len(self.parts)==1:
            return SPEECH_TAG.fullmatch(self.after)
        if len(self.parts)==2:
            first,second = self.parts
            return SPEECH_TAG.fullmatch(self.text,first['end'],second['start'])
        return None


def _inquiry(words, previous):
    first = re.match(r'([^.!?]+)\?',words.lstrip(' ….'))
    if first and INQUIRY.match(first[1]) and QUESTION_FOCUS.search(first[1]):
        return True
    return bool(ECHO_QUESTION.fullmatch(words)
                and re.search(r'(?<!\w)'+re.escape(words[:-1])+r'(?!\w)',previous,re.I))


def _kind(row, previous_kind, previous, prior_question, actor, partner):
    words = row.words()
    tag = row.tag()
    if row.before.strip():
        if (previous_kind=='opening' and len(row.quotes)==1
                and (lead:=VIEWPOINT_LEAD.search(row.before)) and lead['actor'].casefold()==partner
                and not NEW_PARTICIPANT.search(row.before) and not row.after.strip()
                and _inquiry(words,previous)):
            return 'question'
        if (previous_kind=='answer' and len(row.quotes)==1 and SILENCE.fullmatch(words)
                and not row.after.strip() and not NEW_PARTICIPANT.search(row.before)
                and any(m[1].casefold()==partner for m in SILENT_REACTION.finditer(row.before))
                and not any(m[1].casefold()==actor for m in SILENT_REACTION.finditer(row.before))):
            return 'silence'
        if (previous_kind=='invitation' and len(row.quotes)==1 and not row.after.strip()
                and (reaction:=REACTION_PREFIX.fullmatch(row.before)) and reaction['actor'].casefold()==partner
                and REACTION_QUESTION.fullmatch(words.strip(' ….'))):
            return 'question'
        return None
    if len(row.quotes)>1 and not tag:
        return None
    tagged = tag['actor'].casefold() if tag else None
    tail = row.after
    if tail.strip() and not (tag and len(row.quotes)==1):
        cutoff = CUTOFF_REACTION.match(tail)
        if not (cutoff and cutoff['actor'].casefold()==actor and words.endswith(('—','–','--'))):
            return None
    if previous_kind in ('opening','answer','confirmation') and tagged in (None,partner) and _inquiry(words,previous):
        return 'question'
    if previous_kind=='question' and tagged in (None,actor):
        if CONFIRMATION.fullmatch(words) and tagged==actor:
            return 'confirmation'
        if (len(row.quotes)==1 and (FIRST_PERSON.search(words) and not INQUIRY.match(words)
                                  or COMPARISON.search(prior_question) and COMPARATIVE_ANSWER.match(words))):
            return 'answer'
    if previous_kind=='silence' and not tagged and len(row.quotes)==1:
        topics = {match[1].casefold() for match in POSSESSED_TOPIC.finditer(previous)}
        if any(match[1].casefold() in topics for match in POSSESSED_TOPIC.finditer(words)):
            return 'answer'
    if previous_kind=='answer' and len(row.quotes)==2 and tagged==actor and DEMONSTRATIVE_INVITATION.match(words):
        return 'invitation'
    return None


def _source_paragraph(group, scene, blocks, order, manual):
    if any(len(q['parts'])!=1 or q['scene']!=scene or q['continued']
           or any(q.get(k) for k in ('narrative_use','spoken_form','shared_dialogue','first_person_report'))
           for q in group):
        return None
    block = blocks[order[group[0]['parts'][0]['block']]]
    text = visible_source(block)
    part = {'block':block.id,'start':0,'end':len(text)}
    if block.issue or block.role!='body' or protected_ownership(block,part) or manual and manual.get(block.id):
        return None
    return Paragraph(block,text,group)


def _paragraph_proof(paragraphs):
    return [{'block':row.block.id,'start':0,'end':len(row.text),
             'visible_sha256':digest(row.text.encode())} for row in paragraphs]


def witnessed_conditions(fragments, roles, blocks, order, speaker, *, manual=None):
    """Keep an invitation's conditions with the inviter through a glance at the listener."""
    groups = [tuple(group) for _,group in groupby(fragments,key=lambda q:q['parts'][0]['block'])]
    for invitation,question,conditions,reply in zip(groups,groups[1:],groups[2:],groups[3:]):
        if len(invitation) not in (1,2) or tuple(map(len,(question,conditions,reply)))!=(1,3,1):
            continue
        inviter,listener = speaker(invitation[-1]),speaker(question[0])
        if not inviter or not listener or inviter==listener:
            continue
        scene = invitation[-1]['scene']
        indexes = [order[group[0]['parts'][0]['block']] for group in (invitation,question,conditions,reply)]
        if indexes!=list(range(indexes[0],indexes[0]+4)):
            continue
        paragraphs = [_source_paragraph(group,scene,blocks,order,manual)
                      for group in (invitation,question,conditions,reply)]
        if any(row is None for row in paragraphs):
            continue
        offer,query,restrictions,answer = paragraphs
        if (not (offer_tag:=offer.tag()) or not DEMONSTRATIVE_INVITATION.match(offer.words())
                or offer.before.strip() or len(invitation)==2 and offer.after.strip()
                or not (reaction:=REACTION_PREFIX.fullmatch(query.before))
                or query.after.strip() or not REACTION_QUESTION.fullmatch(query.words().lstrip(' .…'))
                or not (answer_tag:=answer.tag()) or not COMMITMENT.match(answer.words())
                or answer.before.strip() or restrictions.before.strip() or restrictions.after.strip()):
            continue
        actor,partner = offer_tag['actor'].casefold(),reaction['actor'].casefold()
        if (actor==partner or answer_tag['actor'].casefold()!=partner
                or not (compatible(roles[inviter],actor) and compatible(roles[listener],partner))):
            continue
        first,middle,last = restrictions.parts
        tag = ADVERBIAL_PRONOUN_REPORT.fullmatch(restrictions.text,first['end'],middle['start'])
        glance = DIRECTED_WATCH_ASIDE.fullmatch(restrictions.text,middle['end'],last['start'])
        if (not tag or tag['report_actor'].casefold()!=actor or not glance or glance['watcher'].casefold()!=actor
                or glance['watched']!=('his' if partner=='he' else 'her')
                or not CALL_TO_WAIT.fullmatch(restrictions.words(0)) or not RESTRICTION.search(restrictions.words(1))
                or not CONDITIONAL_WARNING.match(restrictions.words()) or not SECOND_PERSON.search(restrictions.words())
                or not FIRST_PERSON.search(restrictions.words())):
            continue
        names = named_roles(roles,scene)
        if (any(speaker(q) not in (None,inviter) or inviter in q.get('excluded_speakers',())
                for q in (*invitation,*conditions))
                or speaker(reply[0]) not in (None,listener)
                or any(vocative(restrictions.words(i),names) not in (None,listener) for i in range(3))):
            continue
        yield [(q,inviter) for q in conditions if speaker(q) is None],_paragraph_proof(paragraphs)


def witnessed_explanations(fragments, roles, blocks, order, speaker, *, manual=None):
    """Use complementary speech tags and confirmed questions to constrain a local exchange."""
    rows = [tuple(group) for _,group in groupby(fragments,key=lambda q:q['parts'][0]['block'])]

    def load(group, scene):
        row = _source_paragraph(group,scene,blocks,order,manual)
        if row and any(q['mixed_delimiters'] for q in group):
            if len(group)!=2 or not row.tag() or row.after.strip():
                return None
        return row

    for i,(question,opening) in enumerate(pairwise(rows)):
        if len(question)!=1 or len(opening)!=1:
            continue
        asker,answerer = speaker(question[0]),speaker(opening[0])
        if not asker or not answerer or asker==answerer:
            continue
        scene = opening[0]['scene']
        start,first = load(question,scene),load(opening,scene)
        if (not start or not first or order[first.block.id]!=order[start.block.id]+1
                or start.before.strip() or start.after.strip() or not start.words().endswith('?')
                or not SECOND_PERSON.search(start.words()) or not (reaction:=EMBARRASSED_BEAT.fullmatch(first.before))
                or first.after.strip() or not FIRST_PERSON.search(first.words())):
            continue
        actor = reaction['subject'].casefold()
        partner = 'she' if actor=='he' else 'he'
        if not (compatible(roles[answerer],actor) and compatible(roles[asker],partner)):
            continue
        names = named_roles(roles,scene)
        if vocative(start.words(),names) not in (None,answerer):
            continue
        previous_kind,previous,prior_question = 'opening',first.words(),start.words()
        blocks_seen = [start,first]
        assignments = []
        tags = set()
        confirmed = 0
        for j in range(i+2,len(rows)):
            group = rows[j]
            row = load(group,scene)
            if not row or order[row.block.id]!=order[blocks_seen[-1].block.id]+1:
                break
            if not (kind:=_kind(row,previous_kind,previous,prior_question,actor,partner)):
                break
            owner,listener = (asker,answerer) if kind=='question' else (answerer,asker)
            chosen = [speaker(q) for q in group]
            if any(current not in (None,owner) or owner in q.get('excluded_speakers',())
                   or vocative(row.words(i),names) not in (None,listener)
                   for i,(q,current) in enumerate(zip(group,chosen,strict=True))):
                break
            blocks_seen.append(row)
            if tag:=row.tag():
                tags.add(tag['actor'].casefold())
            if kind!='silence':
                assignments.extend((q,owner) for q in group if speaker(q) is None)
                previous = row.words()
            if kind=='question':
                prior_question = previous
                if asker in chosen and tags=={actor,partner} and len(assignments)>confirmed:
                    yield assignments[confirmed:],_paragraph_proof(blocks_seen)
                    confirmed = len(assignments)
            previous_kind = kind
