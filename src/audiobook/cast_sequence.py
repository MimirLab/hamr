"""Source witnesses for short replies and speakers who continue across narration."""
from collections import defaultdict
from dataclasses import dataclass
from importlib import import_module
from itertools import chain
import re

from .cast_conversation import NOTICES_CHANGE, _tag
from .dialogue_context import compatible, named_roles, narration_index, unique_named_role, vocative
from .dialogue_identity import PERSON_TOKEN
from .dialogue_exchange import NEW_PARTICIPANT, SECOND_PERSON
from .dialogue_explanations import FIRST_PERSON, _body_source, _source_paragraph, _uninterrupted_proof
from .dialogue_visits import EXIT, narrative


SPEAKER_CHANGE = re.compile(
    r'\b(?:a(?:n)? (?:different|new|second)|another|some other)\s+'
    r"(?:[\w’'-]+\s+){1,4}(?:spoke|said|asked|replied|answered|interrupted|took over)\b",re.I)
INCIDENTAL_EVENT = re.compile(
    r'\banother\s+[\w-]+\s+(?:broke against|crashed (?:against|into)|fell (?:on|across)|'
    r'flashed (?:over|across)|rolled (?:by|past))\b',re.I)


REPORT = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:said|asked|replied|answered|added|croaked|whispered|breathed|insisted)'
    r'(?: [a-z]+ly)?[.,][ \t]*',re.I)
REPORT_WITH_GESTURE = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:said|replied|answered|added),[ \t]*(?:waving|smiling|shrugging|nodding)'
    r'(?: [a-z]+ly)?\.[ \t]*',re.I)
REACTS_TO_PERSON = re.compile(
    r'[ \t]+(?:looked|seemed|appeared) [^.!?]{2,55} (?:as|when) (?:he|she) (?:came|walked|stepped) back\.[ \t]*$')
INTENT = re.compile(r"\bI(?:['’]m (?:going|about) to|['’]ll| will| intend to| plan to)\b",re.I)
MOVES_TO_ACT = re.compile(
    r"(?P<actor>He|She) (?:(?:was|had been) )?(?:already )?(?:strid(?:ing|ed)|stepp(?:ing|ed)|"
    r"walk(?:ing|ed)|mov(?:ing|ed)|start(?:ing|ed)|head(?:ing|ed))\b[^.!?]{0,110}\.[ \t]*")
DIRECTIVE = re.compile(r"(?:please |and )?(?:don['’]t|do not|stay|wait|keep|stand|come|go|let)\b",re.I)
ACKNOWLEDGMENT = re.compile(r'(?:mm+|mh+m|hm+|yes|yeah|no|right|good|all right|okay|very well)[.!?]',re.I)
RISING_QUESTION = re.compile(r'(?:you(?:[’\x27]ll| will)?\s+[^.!?]{1,55}|what|how)[?]',re.I)
HUSH = re.compile(r'(?:sh+h+|hush|quiet)[.!]',re.I)
CUT_SHORT = re.compile(r'(?:what|wait|but|how|why)[ \t]*(?:—|–|--)',re.I)
ASKS_WHAT_HAPPENED = re.compile(r"(?:what|what (?:is it|happened|did you hear)|what['’]s wrong)\?",re.I)
WATCHES_REACTION = re.compile(
    r'(?P<actor>He|She) (?:stood|watched|stared|looked)\b[^.!?]{0,150}\b(?:watching|looking at|watched|saw) '
    r'(?:him|her|his|her)\b',re.I)
SENSORY_REPORT = re.compile(r"\b(?:hear|heard|see|saw|felt|feel|smell|smelled|sense|sensed|detected|noticed)\b",re.I)
VOICE_STATE = re.compile(r'[ \t]*(?:His|Her) voice (?:was|grew|became|sounded|shook|trembled)\b[^.!?]{0,85}\.[ \t]*',re.I)
WAKES = re.compile(r'[ \t]+(?:woke(?: up)?|awoke|stirred|opened (?:his|her) eyes)\.[ \t]*$',re.I)
EMERGES_FROM_SLEEP = re.compile(
    r'(?:She|He) (?:rubbed (?:her|his) eyes|blinked|squinted|groaned|stirred|sat up)\b[^.!?]{0,95}\.[ \t]*$',re.I)
WAKING_QUESTION = re.compile(r'(?:what (?:happened|was that)|where am I|how long (?:was I out|have I been asleep))\?',re.I)
AWAKE_ACKNOWLEDGMENT = re.compile(r"you(?:['’]re| are) (?:awake|back|all right|okay)[.!?]",re.I)
SELF_ASSESSMENT = re.compile(
    r"\bI(?:['’]m| am) (?:alive|fine|okay|all right|alright|still (?:alive|here|kicking))\b|"
    r"\bI feel (?:fine|okay|all right|alright|better)\b",re.I)
EMBARRASSED_ACTION = re.compile(
    r'(?P<actor>he|she) (?:blinked|flinched|blushed|hesitated|winced|scratched (?:his|her) head)'
    r'(?:,? (?:then |and )(?:blinked|flinched|blushed|hesitated|winced|scratched (?:his|her) head))?'
    r'(?: [a-z]+ly)?\.[ \t]*',re.I)
NAMED_REACTION = re.compile(r'[ \t]+(?:flinched|looked up|turned|blinked|nodded)(?: [a-z]+ly)?\.[ \t]*$',re.I)
NEWS_QUESTION = re.compile(r'(?:any (?:news|word|updates?)|what (?:has|have|happened)|what[’\x27]s (?:new|happened))\b[^.!?]{0,95}\?',re.I)
RESUMES = re.compile(r'(?:yes|right|well|anyway)(?:,[ \t]+(?:well|yes|right))?[,.!]\s+\S',re.I)
SELF_REFERENCE = re.compile(r'\b(?:I|me|my|we|us|our)\b',re.I)
HESITATION = re.compile(
    r'[ \t]*(?P<actor>He|She) (?:sighed|took a breath|nodded|paused|hesitated)\.',re.I)
NEGATIVE_OUTLOOK = re.compile(r"\bwe (?:can['’]t|cannot|won['’]t|are not able to)\b",re.I)
REASSURANCE = re.compile(r"(?:we|you) (?:will|can|shall)[.!]",re.I)
REFINES = re.compile(r"(?:(?:no|wait)[,.!][ \t]*)?I (?:mean|meant)\b",re.I)
TIME_LIMIT = re.compile(r"\b(?:there(?:['’]s| is) no time|(?:I|we) (?:need|don['’]t have|do not have) (?:more )?time)\b",re.I)
BUYS_TIME = re.compile(r"\bI(?:['’]ll| will| can) (?:give you (?:more )?time|hold|stop|slow|delay|distract)\b",re.I)
TRUST_REQUEST = re.compile(r'(?:please )?trust me[.!?]',re.I)
TRUST_REPLY = re.compile(r'(?:yes[,.][ \t]+)?I trust you[.!]',re.I)
REQUESTS_PROOF = re.compile(
    r"\bI(?:['’]ll| will| would)? (?:need|want|have) to (?:see|hear|test|check|verify)\b|"
    r'\bI need (?:more |some )?(?:proof|evidence)\b',re.I)
ASKS_TERMS = re.compile(r'(?:what[, ]+then|what (?:do you (?:propose|suggest)|would you (?:propose|suggest)))\?',re.I)
STATES_TERMS = re.compile(r"\byou [^.!?]{1,75},?[ \t]+I(?:['’]ll| will| would| can)\b",re.I)
CONSIDERS = re.compile(r'[ \t]+(?:thought about it|considered it|weighed (?:that|it|the offer)|pondered it)\.',re.I)
VISITING = re.compile(
    r'[ \t]+(?:herself |himself )?(?:came to visit|came over|stopped by|came to see (?:him|her))\b',re.I)
JOINS = re.compile(r'(?:can|may|could) I (?:join you|sit (?:with|beside|by) you)\?',re.I)
LEANS_CLOSE = re.compile(
    r'(?P<actor>He|She) (?:leaned (?:his|her) head against|rested (?:his|her) head on|settled (?:beside|against)) '
    r'(?P<other>his|her|him)\b[^.!?]{0,60}\.',re.I)
ACKNOWLEDGES_FEELING = re.compile(r'(?:I know|I understand|I remember|I heard you)[,.!]',re.I)
QUIET_BREAK = re.compile(
    r'(?:(?:For a while|For a (?:moment|minute|long time)),[ \t]+they|They) '
    r'(?:sat|stood|waited)(?: there)?(?: quietly| in silence)(?: for a while)?\.',re.I)
RETROSPECTION = re.compile(r'(?:earlier(?: today)?|yesterday|last night|this morning|before)[,.!]',re.I)
REFLECTS_BEFORE_SPEAKING = re.compile(
    r'(?P<actor>He|She) (?:felt|thought|wanted|wondered|wished|couldn[’\x27]t stop thinking)\b',re.I)
TEMPERED_REPLY = re.compile(
    r"(?:it|that)(?: won['’]t| will not| may not| might not) (?:always|every time|next time)[.!]",re.I)
CONFIDENT_REPLY = re.compile(r"(?:yes|of course),[ \t]*(?:it|that) will[.!?,]",re.I)
QUIET_QUESTION = re.compile(
    r'(?P<actor>He|She) (?:was quiet|stayed quiet|looked away)\.[ \t]+'
    r'(?:Then )?(?P=actor) (?:said|asked)[—–:][ \t]*',re.I)
AFFECTIONATE_LOOK = re.compile(
    r'(?P<actor>He|She) (?:looked up|glanced up|looked back|looked) at (?P<other>him|her)\b'
    r'[^.!?]{0,100}[.!?][ \t]*',re.I)
REASSURING_REPORT = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:said|replied|answered)(?: [a-z]+ly)?'
    r'(?:,[ \t]+(?:yet |but )?[a-z]+ly)?(?:,?[ \t]+with [a-z ]{3,50})?\.[ \t]*',re.I)
QUIET_VISIT_HOST = re.compile(
    r"(?:(?:Around|Near) (?:early |late )?(?:evening|dawn|noon|sunset),[ \t]+)?"
    r"(?P<host>[A-Z][\w’'-]*(?:[ \t]+[A-Z][\w’'-]*){0,2}) found "
    r"(?P<other>[A-Z][\w’'-]*(?:[ \t]+[A-Z][\w’'-]*){0,2}) (?:asleep|blacked out)\b")
AVOIDS_CROWD = re.compile(r'(?P<host>He|She) (?:tried staying|stayed) out of the public eye\b')
WITHDRAWS_FROM_CROWD = re.compile(
    r"\b(?P<host>He|She) excused (?:himself|herself) and made for\b[^.!?]{6,170}\."
    r"[ \t]+There (?:he|she) sat\b")
RECOLLECTS_OPPONENT = re.compile(
    r"(?P<other>[A-Z][\w’'-]*(?:[ \t]+[A-Z][\w’'-]*){0,2}) still lived\."
    r"[ \t]+Every time (?P<host>he|she) thought about how\b")
SITS_WITH_HOST = re.compile(
    r"(?:He|She) shrugged\.[ \t]+(?:He|She) sat down beside (?:him|her), looking at (?:him|her)\.")
NOTICES_TENSION = re.compile(r'\byou seem[ .…]+(?:tense|upset|worried)\b',re.I)

REPORTED_INTERVIEW = re.compile(r'(?:(?:When|Once) )?(?P<asker>he|she) asked (?P<respondent>him|her),[ \t]*',re.I)
REPORTED_ANSWER = re.compile(r'[ \t]*(?P<actor>he|she) (?:said|answered|replied)(?: [a-z]+ly)?,[ \t]*',re.I)
NEXT_REPORTED_QUESTION = re.compile(r'[ \t]*(?:And )?to the (?:next )?question,[ \t]*',re.I)

NEGOTIATING_DEFINITIONS = re.compile(
    rf"\bwatch (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) work[—–]"
    r"(?P<speaker>he|she) asked (?P<other>him|her) to define\b[^.!?]{6,160}\bcontract\b")
REACTS_TO_LAST_QUESTION = re.compile(
    rf"That last (?:one|question) had (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) "
    r"(?:cringing|wincing)\b")
EVALUATES_BARGAIN = re.compile(
    rf"\b(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) thought (?:he|she) would leave\b")
CAUGHT_IN_A_LIE = re.compile(
    rf"\b(?:he|she) caught (?:him|her) sneaking in a lie\b[^“”\"\r\n]{{0,240}}"
    rf"\b(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) was sent rolling around\b")



@dataclass(frozen=True)
class SourceRoute:
    """One versioned registration in the existing ordered handoff pass."""
    since: int
    sources: tuple[str, ...]
    append: bool = False
    reports: bool = False
    flags: tuple[tuple[str, int | None], ...] = ()


def combine_handoffs(handoffs, sequence, reports, revision, routes):
    """Construct lazy providers in registration order without consuming their proof.

    A provider may inspect ownership changed by an earlier yielded handoff. Keep
    construction order, prepend/append order and evidence barriers independent;
    callers still collect special title/parent/descriptor evidence at each barrier.
    """
    for route in routes:
        if revision < route.since:
            continue
        providers = []
        for source in route.sources:
            module, name = source.rsplit('.', 1)
            providers.append(getattr(import_module('.'+module, __package__), name))
        args = (sequence, reports) if route.reports else (sequence,)
        flags = {name: revision if threshold is None else revision >= threshold
                 for name, threshold in route.flags}
        streams = [provider(*args, **flags) for provider in providers]
        handoffs = chain(handoffs, *streams) if route.append else chain(*streams, handoffs)
    return handoffs


def named_participant(sequence, scene, match):
    """Resolve a matched name only when it identifies one role in this scene."""
    if match:
        return unique_named_role(match['name'], sequence.names(scene))


def first_reported_speaker(row):
    """Return the opening quotation's speaker when the text explicitly reports it."""
    if row and row.quotes[0].get('basis') == 'explicit_reporting_clause':
        return row.quotes[0]['speaker']


class SourceSequence:
    """Keep the exact paragraphs, scene boundaries, and source protections for an exchange."""

    def __init__(self, blocks, order, scenes, roles, fragments, *, manual=None,
                 speaker=None, contenders=None, grounded=None, scoped_transitions=False, revision=0):
        self.revision = revision
        self.scoped_transitions = scoped_transitions
        self.blocks = blocks
        self.order = order
        self.scenes = scenes
        self.roles = roles
        self.manual = manual
        self.turns = defaultdict(list)
        self.positions = defaultdict(list)
        self.speaker = speaker or (lambda fragment: fragment['speaker'])
        self.contenders = contenders
        self.grounded = grounded
        for fragment in fragments:
            self.turns[order[fragment['parts'][0]['block']]].append(fragment)
            for part in fragment['parts']:
                self.positions[part['block']].append(part)

    def text(self, index):
        if 0<=index<len(self.blocks):
            return _body_source(self.blocks[index],self.manual)

    def row(self, index, scene, count):
        group = self.turns.get(index,())
        if len(group)==count:
            return _source_paragraph(tuple(group),scene,self.blocks,self.order,self.manual)

    def paragraphs(self, *counts):
        """Yield eligible paragraphs in source order, observing current ownership."""
        for pos, group in self.turns.items():
            count = len(group)
            if count in counts:
                scene = group[0]['scene']
                if row := self.row(pos, scene, count):
                    yield pos, scene, row

    def match_rows(self, handlers_by_count):
        """Run the ordered rules for this paragraph's exact quotation count."""
        for pos, scene, row in self.paragraphs(*handlers_by_count):
            for handler in handlers_by_count[len(row.quotes)]:
                yield from handler(self, pos, scene, row)

    def owner(self, row):
        if row:
            owners = {self.speaker(q) for q in row.quotes}
            if len(owners)==1:
                return next(iter(owners))

    def pair(self, row, known):
        if row and known:
            candidates = [set(self.contenders(q['id'])) for q in row.quotes]
            if candidates and all(known in pair and len(pair)==2 for pair in candidates):
                alternative = set.intersection(*candidates)-{known}
                if len(alternative)==1:
                    return next(iter(alternative))

    def names(self, scene):
        return named_roles(self.roles,scene)

    def subjects(self, index, scene):
        text = self.text(index)
        if text and (names:=self.names(scene)):
            return list(narration_index(text,self.positions[self.blocks[index].id],names))
        return []

    def proof(self, first, last, scene, actors, *, nonparticipants=(), narrated_transitions=False):
        scoped = self.scoped_transitions and narrated_transitions
        if first<0 or last>=len(self.blocks):
            return None
        blocks = self.blocks[first:last+1]
        if any(self.scenes.get(block.id)!=scene for block in blocks):
            return None
        proof = _uninterrupted_proof(
            blocks,self.manual,dialogue_parts=self.positions if narrated_transitions else None)
        if not proof:
            return None
        names = self.names(scene)
        for block in blocks:
            source = _body_source(block,self.manual)
            quotes = self.positions[block.id]
            if names and any(owner not in actors for _,_,owner in narration_index(source,quotes,names)):
                return None
            prose = narrative(source,quotes,0,len(source))
            if scoped and SPEAKER_CHANGE.search(prose):
                return None
            if any(match[0].casefold() not in nonparticipants and not (
                    scoped and INCIDENTAL_EVENT.match(prose,match.start()))
                   for match in NEW_PARTICIPANT.finditer(prose)) or EXIT.search(prose):
                return None
        return proof


def tagged(row):
    if len(row.quotes)==1:
        return REPORT.fullmatch(row.after)
    if len(row.quotes)==2:
        left,right = row.parts
        return _tag(row) or REPORT_WITH_GESTURE.fullmatch(row.text,left['end'],right['start'])


def bare(row):
    return row and not row.before.strip() and not row.after.strip()


def assignments(role, *rows):
    return [(q,role) for row in rows for q in row.quotes]


def short_exchange(sequence, pos, scene):
    """Use a named questioner or an observed returning partner to ground a short turn."""
    ask = sequence.row(pos,scene,1)
    reply = sequence.row(pos+1,scene,1)
    react = sequence.row(pos+2,scene,1)
    finish = sequence.row(pos+3,scene,1)
    asker = sequence.owner(ask)
    partner = sequence.pair(reply,asker)
    if (partner and ask.quotes[0].get('basis')=='explicit_reporting_clause'
            and ask.words().endswith('?') and not reply.before.strip() and tagged(reply)
            and INTENT.search(reply.words()) and bare(react) and sequence.owner(react)==asker
            and RISING_QUESTION.fullmatch(react.words()) and finish and not finish.after.strip()
            and (motion:=MOVES_TO_ACT.fullmatch(finish.before))
            and motion['actor'].casefold()==tagged(reply)['actor'].casefold()
            and DIRECTIVE.match(finish.words()) and sequence.pair(finish,asker)==partner
            and (proof:=sequence.proof(pos,pos+3,scene,{asker,partner}))):
        yield assignments(partner,reply,finish),proof,set()

    observation = sequence.row(pos,scene,2)
    observer = sequence.owner(observation)
    partner = sequence.pair(reply,observer)
    stage = sequence.text(pos-1)
    if (partner and stage and observation and _tag(observation) and not observation.after.strip()
            and FIRST_PERSON.search(observation.words(0)) and SECOND_PERSON.search(observation.words())
            and bare(reply) and ACKNOWLEDGMENT.fullmatch(reply.words()) and bare(react)
            and FIRST_PERSON.search(react.words()) and SECOND_PERSON.search(react.words())
            and any(role==observer and REACTS_TO_PERSON.match(stage,end)
                    for _,end,role in sequence.subjects(pos-1,scene))
            and (proof:=sequence.proof(pos-1,pos+2,scene,{observer,partner}))):
        yield [*assignments(partner,reply),*assignments(observer,react)],proof,set()


def warning_sequence(sequence,pos,scene,*,witnessed_pair=None):
    """Keep the person who notices a disturbance through the listener's questions."""
    first,question,hush,whisper,repeat,report = (
        sequence.row(pos+offset,scene,count)
        for offset,count in ((0,1),(1,1),(2,1),(4,2),(5,1),(6,1)))
    if witnessed_pair is None:
        observer = sequence.owner(first)
        listener = sequence.owner(question)
    else:
        observer,listener = witnessed_pair
    observed = sequence.text(pos+3) or ''
    if (not first or not observer or not listener or listener==observer
            or witnessed_pair is None and not sequence.grounded(first.quotes[0])
            or not NOTICES_CHANGE.match(first.words()) or not bare(question) or not CUT_SHORT.fullmatch(question.words())
            or not bare(hush) or not HUSH.fullmatch(hush.words()) or not WATCHES_REACTION.match(observed)
            or not whisper or whisper.before.strip() or whisper.after.strip()
            or not (tag:=_tag(whisper)) and not REPORT.fullmatch(whisper.text,whisper.parts[0]['end'],whisper.parts[1]['start'])
            or not bare(repeat) or witnessed_pair is None and sequence.owner(repeat)!=listener
            or not ASKS_WHAT_HAPPENED.fullmatch(repeat.words())
            or not bare(report) or not FIRST_PERSON.search(report.words()) or not SENSORY_REPORT.search(report.words())):
        return
    tag = tag or REPORT.fullmatch(whisper.text,whisper.parts[0]['end'],whisper.parts[1]['start'])
    for offset in range(8,12):
        end = sequence.row(pos+offset,scene,2)
        if not end:
            if sequence.turns.get(pos+offset):
                break
            continue
        close = sequence.row(pos+offset+1,scene,1)
        if (not close or sequence.owner(close) not in ((None,listener) if witnessed_pair else (listener,))
                or end.after.strip()
                or not end.before.startswith(('He ', 'She '))
                or any(sequence.turns.get(i) for i in range(pos+7,pos+offset))):
            break
        left,right = end.parts
        first_report = REPORT.match(end.text,left['end'],right['start'])
        if (not first_report or first_report['actor'].casefold()!=tag['actor'].casefold()
                or not VOICE_STATE.fullmatch(end.text,first_report.end(),right['start'])):
            break
        if proof:=sequence.proof(pos,pos+offset+1,scene,{observer,listener}):
            if witnessed_pair is not None:
                yield [*assignments(observer,first,hush,whisper,report,end),
                       *assignments(listener,question,repeat)],proof,set()
            else:
                yield assignments(observer,hush,whisper,report,end),proof,{q['id'] for row in (hush,whisper) for q in row.quotes}
        break


def waking_speech(sequence,pos,scene):
    """Connect a named waking or returning person to their attached report or action."""
    waking = sequence.text(pos-2)
    stirred = sequence.text(pos-1)
    question = sequence.row(pos,scene,2)
    reply = sequence.row(pos+1,scene,1)
    if (waking and stirred and question and not question.before.strip() and not question.after.strip()
            and WAKING_QUESTION.fullmatch(question.words(0)) and FIRST_PERSON.search(question.words())
            and (tag:=REPORT.fullmatch(question.text,question.parts[0]['end'],question.parts[1]['start']))
            and (waking_action:=EMERGES_FROM_SLEEP.search(stirred))
            and waking_action[0].casefold().startswith(tag['actor'].casefold()+' ')
            and reply and AWAKE_ACKNOWLEDGMENT.fullmatch(reply.words()) and (listener:=sequence.owner(reply))):
        names = {role for _,end,role in sequence.subjects(pos-2,scene) if WAKES.match(waking,end)}
        if len(names)==1 and listener not in names:
            revived, = names
            if proof:=sequence.proof(pos-2,pos+1,scene,{revived,listener}):
                yield assignments(revived,question),proof,set()

    stated = sequence.row(pos,scene,1)
    prior = sequence.row(pos-1,scene,1)
    report = sequence.row(pos-2,scene,2)
    later = sequence.row(pos+2,scene,2)
    subject = sequence.owner(report)
    other = sequence.owner(prior)
    if (subject and other and subject!=other and stated and not stated.after.strip()
            and (beat:=EMBARRASSED_ACTION.fullmatch(stated.before)) and SELF_ASSESSMENT.search(stated.words())
            and bare(prior) and (tag:=tagged(report)) and tag['actor'].casefold()==beat['actor'].casefold()
            and later and sequence.speaker(later.quotes[0])==subject
            and later.quotes[0].get('basis')=='explicit_reporting_clause'
            and (proof:=sequence.proof(pos-2,pos+1,scene,{subject,other}))
            and (named:=_uninterrupted_proof((later.block,),sequence.manual))):
        yield assignments(subject,stated),[*proof,*named],set()


def handoff(sequence,pos,scene):
    """Identify a question after a named handoff and a return after an attributed aside."""
    lead = sequence.row(pos-2,scene,2)
    named_beat = sequence.text(pos-1)
    question = sequence.row(pos,scene,1)
    response = sequence.row(pos+1,scene,2)
    prior = sequence.speaker(lead.quotes[0]) if lead else None
    respondent = sequence.owner(response)
    if (lead and question and response and prior and respondent and prior!=respondent and named_beat
            and lead.quotes[0].get('basis')=='explicit_reporting_clause'
            and lead.quotes[1]['speaker'] in (None,prior)
            and sequence.speaker(lead.quotes[1]) in (None,prior)
            and bare(question) and NEWS_QUESTION.fullmatch(question.words()) and FIRST_PERSON.search(question.words())
            and any(role==respondent and NAMED_REACTION.match(named_beat,end)
                    for _,end,role in sequence.subjects(pos-1,scene))
            and lead.words().endswith('?')
            and any(owner==respondent and lead.words().endswith(' '+name+'?')
                    for name,owner in sequence.names(scene).items())
            and any(role==respondent and end<response.parts[0]['start']
                    for _,end,role in sequence.subjects(pos+1,scene))
            and (proof:=sequence.proof(pos-2,pos+1,scene,{prior,respondent}))):
        yield assignments(prior,question),proof,set()

    response = sequence.row(pos-2,scene,2)
    aside = sequence.row(pos-1,scene,1)
    resumed = sequence.row(pos,scene,1)
    respondent = sequence.owner(response)
    third = sequence.owner(aside)
    if (respondent and third and respondent!=third and bare(resumed)
            and aside.quotes[0].get('basis')=='explicit_reporting_clause'
            and response.words().count('?')>=1 and SECOND_PERSON.search(response.words())
            and SELF_REFERENCE.search(response.words()) and RESUMES.match(resumed.words())
            and SELF_REFERENCE.search(resumed.words()) and not resumed.words().endswith('?')
            and any(role==respondent and end<response.parts[0]['start']
                    for _,end,role in sequence.subjects(pos-2,scene))
            and (proof:=sequence.proof(pos-2,pos,scene,{respondent,third}))):
        yield assignments(respondent,resumed),proof,set()

    question = sequence.row(pos-2,scene,1)
    nod = sequence.text(pos-1)
    reply = sequence.row(pos,scene,1)
    asker = sequence.owner(question)
    if (asker and question.quotes[0].get('basis')=='explicit_reporting_clause' and question.words().endswith('?')
            and nod and reply and not reply.before.strip() and ACKNOWLEDGMENT.fullmatch(reply.words().rstrip(',.!?')+'.')
            and (report:=REPORT.match(reply.after)) and (motion:=HESITATION.match(reply.after,report.end()))
            and report['actor'].casefold()==motion['actor'].casefold()):
        nodders = {role for _,end,role in sequence.subjects(pos-1,scene)
                   if re.fullmatch(r' nodded(?: [a-z]+ly)?\.',nod[end:])}
        if len(nodders)==1 and asker not in nodders and (proof:=sequence.proof(pos-2,pos,scene,nodders|{asker})):
            yield assignments(asker,reply),proof,set()


def decisions_under_pressure(sequence,pos,scene):
    """Resolve a reassurance, a request for time, and its recipient's follow-up."""
    declared = sequence.row(pos,scene,1)
    companion = sequence.row(pos-2,scene,1)
    brief = sequence.row(pos+1,scene,1)
    clarified = sequence.row(pos+2,scene,1)
    proposer = sequence.owner(declared)
    partner = sequence.owner(companion)
    if (proposer and partner and proposer!=partner and declared.quotes[0].get('basis')=='explicit_reporting_clause'
            and NEGATIVE_OUTLOOK.search(declared.words()) and companion.words().endswith('?')
            and bare(brief) and REASSURANCE.fullmatch(brief.words()) and bare(clarified)
            and sequence.owner(clarified)==proposer and REFINES.match(clarified.words())
            and (proof:=sequence.proof(pos-2,pos+2,scene,{proposer,partner}))):
        yield assignments(partner,brief),proof,{brief.quotes[0]['id']}
        for offset in (3,4,5):
            requests = sequence.row(pos+offset,scene,2)
            offer = sequence.row(pos+offset+1,scene,2)
            if (requests and offer and _tag(requests) and not requests.before.strip()
                    and not requests.after.strip() and TIME_LIMIT.search(requests.words(0))
                    and TIME_LIMIT.search(requests.words()) and sequence.owner(offer)==proposer
                    and BUYS_TIME.search(offer.words(0))):
                if proof:=sequence.proof(pos-2,pos+offset+1,scene,{proposer,partner}):
                    yield assignments(partner,requests),proof,set()
                break

    offered = sequence.row(pos-1,scene,2)
    short = sequence.row(pos,scene,1)
    detail = sequence.row(pos+1,scene,2)
    helper = sequence.owner(offered)
    listener = sequence.pair(short,helper)
    if (listener and bare(short) and short.words().casefold() in ('how?','how so?')
            and sequence.owner(detail)==helper and BUYS_TIME.search(offered.words(0))
            and BUYS_TIME.search(detail.words()) and SECOND_PERSON.search(detail.words())
            and detail.parts[0]['end']<detail.parts[1]['start']
            and re.match(r'[ \t]*(?:he|she) (?:pointed|gestured|motioned)\b',
                         detail.text[detail.parts[0]['end']:detail.parts[1]['start']],re.I)
            and (proof:=sequence.proof(pos-1,pos+1,scene,{helper,listener}))):
        yield assignments(listener,short),proof,set()

    invitation = sequence.row(pos-1,scene,2)
    accepts = sequence.row(pos,scene,1)
    asks = sequence.row(pos+1,scene,1)
    answers = sequence.row(pos+2,scene,1)
    trusting = sequence.owner(invitation)
    trusted = sequence.owner(answers)
    if (trusting and trusted and trusting!=trusted and accepts and bare(asks) and sequence.owner(asks)==trusting
            and TRUST_REQUEST.fullmatch(invitation.words(0)) and TRUST_REPLY.fullmatch(accepts.words())
            and not accepts.after.strip() and (motion:=HESITATION.match(accepts.before))
            and asks.words().endswith('?')
            and re.search(rf"\b{motion['actor']}\b",answers.after,re.I)
            and (proof:=sequence.proof(pos-1,pos+2,scene,{trusting,trusted}))):
        yield assignments(trusted,accepts),proof,set()


def negotiation(sequence,pos,scene):
    prior_turns = sequence.turns.get(pos-1,())
    if not 1<=len(prior_turns)<=3:
        return
    asks = sequence.row(pos,scene,1)
    terms = sequence.row(pos+1,scene,2)
    response = sequence.row(pos+2,scene,1)
    offerer,listener = sequence.owner(terms),sequence.owner(response)
    if (not offerer or not listener or offerer==listener or not bare(asks)
            or not ASKS_TERMS.fullmatch(asks.words()) or not _tag(terms)
            or not STATES_TERMS.search(terms.words()) or not response.words().endswith('?')):
        return
    prior = sequence.row(pos-1,scene,len(prior_turns))
    if (not prior or sequence.speaker(prior.quotes[0])!=offerer
            or not REQUESTS_PROOF.search(prior.words()) or prior.after.strip()
            or any(sequence.speaker(q) not in (None,offerer) or q['speaker'] not in (None,offerer) for q in prior.quotes)):
        return
    if any(owner==listener and end<response.parts[0]['start'] and CONSIDERS.match(response.text,end)
           for _,end,owner in sequence.subjects(pos+2,scene)):
        if proof:=sequence.proof(pos-1,pos+2,scene,{offerer,listener}):
            yield assignments(listener,asks),proof,set()


def witnessed_quiet_visit(sequence,pos,scene):
    """Link the visiting speaker to the named character who left the crowd."""
    comfort = sequence.row(pos+2,scene,2)
    if not comfort or comfort.quotes[0].get('basis')!='explicit_reporting_clause':
        return
    visitor = sequence.speaker(comfort.quotes[0])
    stage = sequence.text(pos-5) or ''
    host = QUIET_VISIT_HOST.match(sequence.text(pos-10) or '')
    avoid = AVOIDS_CROWD.match(sequence.text(pos-9) or '')
    departs = WITHDRAWS_FROM_CROWD.search(sequence.text(pos-7) or '')
    recalls = RECOLLECTS_OPPONENT.match(sequence.text(pos-6) or '')
    if (not visitor or not host or not avoid or not departs or not recalls
            or len({match['host'].casefold() for match in (avoid,departs,recalls)})!=1
            or not any(owner==visitor and VISITING.match(stage,end)
                       for _,end,owner in sequence.subjects(pos-5,scene))):
        return
    names = sequence.names(scene)
    character = names.get(host['host'])
    bystander = names.get(host['other'])
    references = {owner for start,end,owner in sequence.subjects(pos-6,scene)
                  if start==recalls.start('other') and end<=recalls.end('other')}
    if (character and bystander and character!=visitor and bystander not in (character,visitor)
            and len(references)==1 and not references.intersection({character,visitor})
            and (proof:=sequence.proof(pos-10,pos-6,scene,{character,visitor,bystander,*references}))):
        yield from quiet_conversation(sequence,pos,scene,witnessed_pair=(character,visitor,avoid['host'].casefold(),proof))


def quiet_conversation(sequence,pos,scene, *, witnessed_pair=None):
    """Keep a pronoun-led exchange inside a witnessed visit by two participants."""
    visit = sequence.text(pos-5)
    joins = sequence.row(pos-4,scene,1)
    opening = sequence.row(pos,scene,2)
    comfort = sequence.row(pos+2,scene,2)
    character = sequence.speaker(opening.quotes[0]) if opening else None
    visitor = sequence.speaker(comfort.quotes[0]) if comfort else None
    if witnessed_pair:
        character,visitor,viewpoint,lead = witnessed_pair
        visitor_turn = (None,visitor)
    else:
        viewpoint,lead = None,[]
        visitor_turn = (visitor,)
    if (not character or not visitor or character==visitor or not visit or not bare(joins) or not opening or not comfort
            or not JOINS.fullmatch(joins.words()) or sequence.owner(joins) not in visitor_turn
            or comfort.quotes[0].get('basis')!='explicit_reporting_clause'
            or not any(owner==visitor and VISITING.match(visit,end)
                       for _,end,owner in sequence.subjects(pos-5,scene))
            or opening.before.strip() or opening.after.strip() or not (anchor:=tagged(opening))
            or viewpoint and anchor['actor'].casefold()!=viewpoint
            or not FIRST_PERSON.search(opening.words(0)) or not FIRST_PERSON.search(opening.words())):
        return
    pair = {character,visitor}
    if proof:=sequence.proof(pos-5,pos+2,scene,pair):
        if witnessed_pair:
            yield [*assignments(character,opening), *assignments(visitor,joins)],lead+proof,set()
            concern = sequence.row(pos-2,scene,1)
            if (bare(concern) and NOTICES_TENSION.search(concern.words())
                    and SITS_WITH_HOST.fullmatch(sequence.text(pos-3) or '')):
                yield assignments(visitor,concern),lead+proof,set()
        else:
            yield [(opening.quotes[1],character)],proof,set()

    embrace = sequence.text(pos+3)
    address = sequence.row(pos+4,scene,1)
    response = sequence.row(pos+5,scene,1)
    if (not embrace or not (lean:=LEANS_CLOSE.fullmatch(embrace)) or not address or not response
            or address.before.strip() or response.before.strip() or not (speaker_tag:=tagged(address))
            or not (listener_tag:=tagged(response)) or sequence.owner(response) not in visitor_turn
            or not ACKNOWLEDGES_FEELING.fullmatch(response.words())
            or sequence.names(scene).get(address.words().rstrip('—–-…').strip())!=visitor):
        return
    subject = anchor['actor'].casefold()
    other = lean['actor'].casefold()
    if (subject==other or speaker_tag['actor'].casefold()!=subject or listener_tag['actor'].casefold()!=other
            or (subject=='he' and lean['other'].casefold() not in ('his','him'))
            or (subject=='she' and lean['other'].casefold()!='her')):
        return
    if proof:=sequence.proof(pos-5,pos+5,scene,pair):
        yield assignments(character,address),lead+proof,set()
        if witnessed_pair:
            yield assignments(visitor,response),lead+proof,set()

    pause = sequence.text(pos+6)
    recalls = sequence.row(pos+7,scene,2)
    continues = sequence.row(pos+8,scene,1)
    if (not pause or not QUIET_BREAK.fullmatch(pause) or not recalls or not continues
            or recalls.before.strip() or recalls.after.strip() or not (recalling_tag:=tagged(recalls))
            or recalling_tag['actor'].casefold()!=subject or not RETROSPECTION.match(recalls.words(0))
            or not SECOND_PERSON.search(recalls.words()) or not FIRST_PERSON.search(recalls.words())
            or continues.after.strip() or not (thought:=REFLECTS_BEFORE_SPEAKING.match(continues.before))
            or thought['actor'].casefold()!=subject or vocative(continues.words(),sequence.names(scene))!=visitor):
        return
    if proof:=sequence.proof(pos-5,pos+8,scene,pair):
        yield assignments(character,recalls,continues),lead+proof,set()

    question = sequence.row(pos+9,scene,1)
    concern = sequence.row(pos+10,scene,1)
    assurance = sequence.row(pos+11,scene,2)
    if (not question or sequence.owner(question) not in visitor_turn
            or not (question_tag:=QUIET_QUESTION.fullmatch(question.before))
            or question_tag['actor'].casefold()!=other or not question.words().endswith('?')
            or not bare(concern) or not TEMPERED_REPLY.fullmatch(concern.words())
            or not assurance or sequence.speaker(assurance.quotes[0]) not in visitor_turn
            or not (look:=AFFECTIONATE_LOOK.fullmatch(assurance.before))
            or look['actor'].casefold()!=other or look['other'].casefold()!={'he':'him','she':'her'}[subject]
            or not CONFIDENT_REPLY.fullmatch(assurance.words(0))
            or not SECOND_PERSON.search(assurance.words())):
        return
    left,right = assurance.parts
    tag = REASSURING_REPORT.fullmatch(assurance.text,left['end'],right['start'])
    if not tag or tag['actor'].casefold()!=other:
        return
    if proof:=sequence.proof(pos-5,pos+11,scene,pair):
        if witnessed_pair:
            yield [*assignments(character,concern), *assignments(visitor,question,assurance)],lead+proof,set()
        else:
            yield assignments(character,concern),proof,set()


def witnessed_negotiation_questions(sequence,pos,scene):
    """Name both pronouns in a reported exchange from the surrounding negotiation."""
    opening = sequence.text(pos-4) or ''
    definition = NEGOTIATING_DEFINITIONS.search(opening)
    reaction = REACTS_TO_LAST_QUESTION.match(sequence.text(pos-1) or '')
    caught = CAUGHT_IN_A_LIE.search(sequence.text(pos+1) or '')
    if not definition or not reaction or not caught:
        return
    names = sequence.names(scene)
    questioner,answerer,respondent = (names.get(match['name']) for match in (definition,reaction,caught))
    if not questioner or not answerer or questioner==answerer or respondent!=answerer:
        return
    bystander = EVALUATES_BARGAIN.search(opening)
    viewer = names.get(bystander['name']) if bystander else None
    pronouns = (definition['speaker'].casefold(), definition['other'].casefold())
    if proof:=sequence.proof(pos-4,pos+1,scene,{questioner,answerer,viewer}-{None}):
        yield from parallel_questions(sequence,pos,scene,witnessed=(questioner,answerer,pronouns,proof))


def parallel_questions(sequence,pos,scene, *, witnessed=None):
    """Keep the established interview roles through a second matched question and answer."""
    row = sequence.row(pos,scene,4)
    if not row or row.after.strip() or not (intro:=REPORTED_INTERVIEW.fullmatch(row.before)):
        return
    first,answer,second,last = row.parts
    initial_tag = REPORTED_ANSWER.fullmatch(row.text,first['end'],answer['start'])
    final_tag = REPORTED_ANSWER.fullmatch(row.text,second['end'],last['start'])
    asker = intro['asker'].casefold()
    respondent = {'him':'he','her':'she'}[intro['respondent'].casefold()]
    if (asker==respondent or not initial_tag or not final_tag
            or any(tag['actor'].casefold()!=respondent for tag in (initial_tag,final_tag))
            or not NEXT_REPORTED_QUESTION.fullmatch(row.text,answer['end'],second['start'])):
        return
    original,following = row.words(0),row.words(2)
    template = original.casefold().split()
    repeated = following.casefold().split()
    if (not all(line.endswith('?') for line in (original,following))
            or not all(row.words(i).endswith(('.', '!')) for i in (1,3))
            or len(template)!=len(repeated) or len(template)<5
            or sum(a!=b for a,b in zip(template,repeated))>1):
        return
    if witnessed:
        questioner,answerer,pronouns,proof = witnessed
        if ((asker,intro['respondent'].casefold())==pronouns
                and compatible(sequence.roles[questioner],asker)
                and compatible(sequence.roles[answerer],respondent)):
            yield [(quote,owner) for quote,owner in zip(row.quotes,(questioner,answerer)*2)],proof,set()
        return
    questioner,answerer = (sequence.speaker(q) for q in row.quotes[:2])
    if (questioner and answerer and questioner!=answerer
            and compatible(sequence.roles[questioner],asker) and compatible(sequence.roles[answerer],respondent)
            and (proof:=sequence.proof(pos,pos,scene,{questioner,answerer}))):
        yield [(row.quotes[2],questioner),(row.quotes[3],answerer)],proof,set()


def source_sequences(analysis,fragments,speaker,contenders,grounded):
    sequence = SourceSequence(analysis.document.blocks,analysis.block_order,analysis.discovery['block_scenes'],
                              analysis.roles,fragments,manual=analysis.manual,speaker=speaker,
                              contenders=contenders,grounded=grounded)
    for pos,turns in sequence.turns.items():
        scene = turns[0]['scene']
        yield from short_exchange(sequence,pos,scene)
        yield from warning_sequence(sequence,pos,scene)
        yield from decisions_under_pressure(sequence,pos,scene)
        yield from waking_speech(sequence,pos,scene)
        yield from handoff(sequence,pos,scene)
        if analysis.discovery['identity_revision']>=221:
            yield from negotiation(sequence,pos,scene)
        if analysis.discovery['identity_revision']>=224:
            yield from quiet_conversation(sequence,pos,scene)
        if analysis.discovery['identity_revision']>=225:
            yield from parallel_questions(sequence,pos,scene)
