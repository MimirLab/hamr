"""Keep source-backed voices through addressed replies and object handoffs."""
import re

from .cast_sequence import REPORT, SourceSequence, assignments, bare, tagged
from .dialogue_context import compatible, narration_index
from .dialogue_exchange import SECOND_PERSON
from .dialogue_explanations import FIRST_PERSON
from .dialogue_identity import PERSON_TOKEN


NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
ADDRESSED_ASIDE = re.compile(
    rf'[ \t]*(?:He|She|They) (?:said|directed) (?:that(?: last (?:bit|part|remark))?|the (?:remark|question)) to '
    rf'(?P<recipient>{NAME})\.[ \t]+(?P=recipient) (?:shrugged|nodded|smiled|laughed)(?: [a-z]+ly)?\.[ \t]*')
ACCEPTS_ASIDE = re.compile(r'(?:none taken|no offense taken|I don[’\x27]t mind|that[’\x27]s all right)[.!]',re.I)
NAMED_REACTION = re.compile(
    rf'[ \t]*(?P<actor>{NAME}) (?:blinked|raised an eyebrow|frowned|paused|smiled|shrugged)(?: [a-z]+ly)?\.'
    r'(?:[ \t]+(?:And then |Then )?(?:that |the |his |her )?(?:[a-z]+ )?(?:smile|grin|frown) '
    r'(?:came (?:up|back)|returned|faded)(?: again)?\.)?[ \t]*')
ECHOES_ASSERTION = re.compile(r'(?:do|did|can|will|have|are|were) you(?:,? (?:now|really|then))?\?',re.I)
ACKNOWLEDGES = re.compile(r'(?:I see|I understand|okay|all right|right|go on|very well|sure)[.!?,]',re.I)
EXTENDS_EXPLANATION = re.compile(r"(?:it(?:['’]s| is) not just|it (?:isn['’]t|is not) just|there(?:['’]s| is) more to)\b",re.I)
FOLLOWS_REACTION = re.compile(r'(?:well(?: then)?|then|in that case)[,.!]',re.I)
STATES_CAPABILITY = re.compile(r"\bI(?: have| can| did| am| made|['’]ve|['’]m)\b",re.I)

RECEIVES = re.compile(r'[ \t]+(?:caught|took|grabbed|snatched|accepted|picked up)\b',re.I)
HANDOFF = re.compile(r'[ \t]*(?:He|She) (?:tossed|handed|gave|passed|offered|threw) it(?: to (?:him|her|them))?[,. ]',re.I)
MONOLOGUE_PIVOT = re.compile(r'(?:speaking of|while we[’\x27]re at it|one more thing)[.!…]',re.I)
PRESENTS = re.compile(r'(?:here|take this|catch|try this)[.!]',re.I)
GIVES = re.compile(r"\b(?:it(?:['’]s| is) (?:a )?gift|something for you|I have (?:a gift|something) for you)\b",re.I)
GIFT_USE = re.compile(r"\b(?:for you|of use to you|help you|useful to you|you can use)\b",re.I)
GENERIC_REPORT = re.compile(
    r'[ \t]*(?:(?:said|asked|replied|answered|explained) the (?:man|woman|visitor|stranger)|'
    r'the (?:man|woman|visitor|stranger) (?:had )?(?:said|asked|replied|answered|explained))'
    r'(?:, [a-z]+ing)?[.,][ \t]*',re.I)
CONTAINER = r'(?:bag|satchel|sack|pouch|box|case|pocket)(?: of [a-z]+)?'
TAKES_FROM_CONTAINER = re.compile(
    rf"(?:He|She) (?:tapped|opened|reached into|unzipped|drew from|pulled [^.!?]+ from) (?:his|her|the) "
    rf"(?P<container>{CONTAINER})\b",re.I)
TOUCHES_CONTAINER = re.compile(
    rf'[ \t]*(?:He|She) (?:slapped|tapped|opened|reached into|unzipped) (?:his|her|the) '
    rf'(?P<container>{CONTAINER})\.[ \t]*',re.I)
ANOTHER_ITEM = re.compile(r'(?:Out came|From it came|Then out came) (?:a|an|the) [^.!?]{2,140}\.[ \t]*',re.I)
FIRST_OFFERS = re.compile(r'\b(?:I can|I could|let me) (?:make you|give you|offer you)\b',re.I)
RECIPIENT_REACTS = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:seemed surprised|looked surprised|blinked|frowned|raised an eyebrow)'
    r'(?: [a-z]+ly)?\.[ \t]*',re.I)
ASKS_TERMS = re.compile(r"(?:what(?:['’]s| is) the catch|what do you want in return|what do I owe you)\?",re.I)

SIGNING_QUESTION = re.compile(r'(?:do )?you want me to sign\b[^.!?]{0,60}\?',re.I)
EXPLAINS_DOCUMENT = re.compile(r'(?:just|only|it[’\x27]s) (?:a|an|the) [^.!?]{0,45}\b(?:contract|agreement|form)\b',re.I)
DELIBERATE = re.compile(r"(?:let us|let['’]s|can we) (?:talk|think|discuss|consider)\b[^.!?]{0,60}[,.!]",re.I)
EXCHANGES_A_LOOK = re.compile(r'\b(?:exchanged|shared) a look\b',re.I)
DEPARTS = re.compile(r'[ \t]+(?:walked|stepped|moved|went) away\b',re.I)
RETURNS_OFFER = re.compile(r'\b(?:take|keep|have) (?:back )?your (?:gifts?|money|offer|things)\b',re.I)
DECLINES_OFFER = re.compile(r'\b(?:we|I) (?:decline|refuse|cannot accept|will not accept)\b',re.I)
OBJECT_TRANSFER = re.compile(r'[ \t]+(?:gave|handed|passed|offered|brought) (?:the|a|an|his|her) [^.!?]{1,100}\.',re.I)
INDIRECT_CONTINUATION = re.compile(r'[ \t]*(?P<actor>He|She) (?:said|explained|told him|told her) [^.!?]{5,120}\.[ \t]*')
ADDS_REASON = re.compile(r'(?:and )?(?:besides|also|furthermore)(?:[ \t]+|[—–.,])',re.I)
SAME_ACTOR_GESTURE = re.compile(r'[ \t]*(?P<actor>He|She) (?:winked|smiled|shrugged|nodded)\.[ \t]*')
RECALLED_ASKING = re.compile(r'\b(?:had )?asked (?:him|her|me|us) (?:if|whether|why|what|how|where)\b',re.I)
ASIDE_IN_REPORT = re.compile(r'[ \t]*,[ \t]+[^!.?]{3,90}?,[ \t]*')

DEMONSTRATES = re.compile(
    r"[ \t]*(?:(?:snapped|clicked) (?:his|her) fingers|clapped (?:his|her) hands|"
    r"pressed (?:the|a) (?:button|switch)|raised (?:his|her) hands)\b",re.I)
ASKS_DIFFERENCE = re.compile(
    r"(?:what(?:['’]s| is) (?:the difference|different)|how is (?:it|this|that) different)\?",re.I)
CAN_DO = re.compile(r'\bI (?:can|could|am able to)\b',re.I)
NAMED_OUTCRY = re.compile(
    rf'[ \t]*(?P<actor>{NAME}) (?:bellowed|roared|shouted|cried|screamed|yelled) '
    r'(?P<possessive>his|her) (?:outrage|protest|anger|fury|alarm|dismay|disbelief|'
    r'defiance|surprise|frustration|grief)\.[ \t]*')
SHORT_OUTCRY = re.compile(r'[\w’\x27-]+(?: [\w’\x27-]+){0,4}[!?]+')
TURNS_TOWARD = re.compile(
    rf'(?:^|(?<=[.!?]))[ \t]*(?P<actor>He|She) (?:whirled on|turned to|turned toward|looked at|'
    rf'faced) (?P<listener>{NAME})\.[ \t]*$')
URGENT_QUESTION = re.compile(r'(?:where|what|which way|why|how)\b[^.!?]{1,80}[!?]+',re.I)
LISTENER_REACTS = re.compile(
    r'[ \t]+(?:held up (?:his|her) hands|stepped back|blinked|flinched|looked (?:shocked|startled))\b',re.I)
LEAD_IN = re.compile(r'(?:so|well|now|then)[,.…]',re.I)
NAMED_FACIAL_BEAT = re.compile(
    rf'[ \t]+(?:said (?P<inverted>{NAME})|(?P<subject>{NAME}) said)\.[ \t]+'
    r'(?P<owner>His|Her) (?:smile|grin|frown) (?:was|looked|grew|became) '
    r'(?:(?:a little|rather|slightly|very) )?[a-z-]+\.[ \t]*')
ANNOUNCES_NEWS = re.compile(r"\bI (?:actually |really )?have something(?: [a-z]+)? to (?:say|tell you)\b",re.I)
ASKS_FOR_NEWS = re.compile(r"(?:what is it|what['’]s (?:that|up)|what do you want to tell me)\?",re.I)
ECHO_ACKNOWLEDGMENT = re.compile(r'(?:oh[,. ]+)?(?:yes|yeah|right)[.,!]',re.I)
RECOGNITION_REPORT = re.compile(
    rf'[ \t]*(?:(?:said|called|whispered|answered|replied|chuckled|laughed) (?P<inverted>{NAME})|'
    rf'(?P<actor>{NAME}) (?:said|called|whispered|answered|replied|chuckled|laughed))\.[ \t]*')
PERCEPTION_CALL = re.compile(r'\bI (?:can|could) (?:see|hear) you\b',re.I)
NOTICES_CALL = re.compile(
    rf'[ \t]*(?P<pronoun>he|she) (?:said|called|whispered)\.[ \t]+'
    rf'(?P<listener>{NAME}) (?:froze|flinched|blinked|paused|started)\.[ \t]*')
OBEYS_CALL = re.compile(r'(?:They|He|She) (?:did|obeyed)(?:[,.]|\s)',re.I)
ARMED_WARNING = re.compile(
    rf'[ \t]*(?:said|ordered|warned) (?P<actor>{NAME})[^.!?\n]{{0,110}}\.[ \t]+'
    r'(?P<pronoun>He|She) (?:held (?:out|up)|raised|lowered|pointed|lifted) (?:his|her) '
    r'[a-z-]+ (?:as a warning|warningly)\.[ \t]*')
SPOKEN_AGREEMENT = re.compile(r'[ \t]*(?:he|she) agreed\.[ \t]*',re.I)
REACTION_TO_COMMENT = re.compile(
    rf"At (?P<listener>{NAME})['’]s "
    r'(?:indignant|offended|hurt|angry|disapproving|outraged) (?:expression|look|frown|glare)[ \t]*[—–][ \t]*')
DISCLAIMS_INSULT = re.compile(
    r"(?:this is (?:no|not an) insult|that (?:is|was) (?:no|not an) insult|"
    r"no (?:offen[cs]e|insult) (?:meant|intended)|I (?:mean no offen[cs]e|didn['’]t mean to offend))[.!]",re.I)
NAMED_CONTINUATION = re.compile(
    rf'[ \t]+(?:continued (?P<inverted>{NAME})|(?P<actor>{NAME}) continued)[.,][ \t]*')
SHOWS_EVIDENCE = re.compile(
    r'(?P<actor>He|She) (?:held up|raised|lifted|displayed) '
    r'(?:a|an|his|her|one) [a-z-]+(?: [a-z-]+){0,3}\.')


NAMED_REPLY_GESTURE = re.compile(
    rf'[ \t]*(?P<actor>{NAME}) (?P<gesture>nodded|shook (?P<possessive>his|her) head|shrugged)\.[ \t]*')
GESTURE_REPLIES = {
    'nodded': re.compile(r'(?:yes|yeah|yup|right|okay|all right|sure)[.!]',re.I),
    'shook': re.compile(r'(?:no|nope|not yet|no thanks)[.!]',re.I),
    'shrugged': re.compile(r'(?:okay|all right|fine|no thanks|(?:then )?no deal)[.!]',re.I),
}


def _gap(row,index):
    left,right = row.parts[index:index+2]
    return row.text[left['end']:right['start']]


def _named_roles(text, sequence, scene, predicate):
    names = sequence.names(scene)
    if not names:
        return set()
    return {role for start,end,role in narration_index(text,(),names) if predicate(start,end)}


def _named_reaction(text, sequence, scene):
    match = NAMED_REACTION.fullmatch(text)
    return sequence.names(scene).get(match['actor']) if match else None


def direct_handoffs(sequence,pos,scene):
    """Attribute a response or continuation when the printed paragraph names its actor."""
    trio = sequence.row(pos,scene,3)
    pair = sequence.row(pos,scene,2)
    single = sequence.row(pos,scene,1)
    names = sequence.names(scene)
    if trio and trio.quotes[0].get('basis')=='explicit_reporting_clause':
        first = sequence.speaker(trio.quotes[0])
        beat = ADDRESSED_ASIDE.fullmatch(_gap(trio,1))
        owner = names.get(beat['recipient']) if beat else None
        if first and owner and owner!=first and ACCEPTS_ASIDE.fullmatch(trio.words()):
            if proof:=sequence.proof(pos,pos,scene,{owner,first}):
                yield [(trio.quotes[-1],owner)],proof,set()

    if pair and pair.quotes[0].get('basis')=='explicit_reporting_clause' and not pair.after.strip():
        owner = sequence.speaker(pair.quotes[0])
        if (owner and re.fullmatch(r'[ \t]+(?:said|replied) [^,.!?]{1,75},[ \t]+[a-z]+ly\.[ \t]*',_gap(pair,0))
                and RETURNS_OFFER.search(pair.words(0)) and DECLINES_OFFER.search(pair.words())):
            allowed = {owner,*[role for _,_,role in sequence.subjects(pos,scene)]}
            if proof:=sequence.proof(pos,pos,scene,allowed):
                yield [(pair.quotes[-1],owner)],proof,set()

    if not single:
        return
    given = list(sequence.subjects(pos,scene))
    if ADDS_REASON.match(single.words()) and (gesture:=SAME_ACTOR_GESTURE.fullmatch(single.after)):
        for start,end,owner in given:
            transfer = OBJECT_TRANSFER.match(single.before,end)
            if not transfer or not (report:=INDIRECT_CONTINUATION.fullmatch(single.before,transfer.end())):
                continue
            if report['actor'].casefold()!=gesture['actor'].casefold() or not compatible(sequence.roles[owner],report['actor'].casefold()):
                continue
            if proof:=sequence.proof(pos,pos,scene,{role for _,_,role in given}):
                yield assignments(owner,single),proof,set()
            break
    if GENERIC_REPORT.match(single.after) and SECOND_PERSON.search(single.words()):
        prior = RECALLED_ASKING.search(single.before)
        if not prior:
            return
        candidates = {owner for start,end,owner in given if end<prior.start()
                      and ASIDE_IN_REPORT.fullmatch(single.before,end,prior.start())}
        if len(candidates)==1:
            owner, = candidates
            if proof:=sequence.proof(pos,pos,scene,{role for _,_,role in given}):
                yield assignments(owner,single),proof,{single.quotes[0]['id']}


def carried_explanation(sequence,pos,scene):
    reaction = sequence.row(pos,scene,2)
    prompt = sequence.row(pos-1,scene,1)
    if not reaction or not prompt or prompt.quotes[0].get('basis')!='explicit_reporting_clause':
        return
    owner = _named_reaction(_gap(reaction,0),sequence,scene)
    respondent = sequence.owner(prompt)
    if (not owner or not respondent or owner==respondent or reaction.before.strip() or reaction.after.strip()
            or not ECHOES_ASSERTION.fullmatch(reaction.words(0)) or not STATES_CAPABILITY.search(prompt.words())
            or not FOLLOWS_REACTION.match(reaction.words())):
        return
    if proof:=sequence.proof(pos-1,pos,scene,{owner,respondent}):
        yield assignments(owner,reaction),proof,set()

    prior = sequence.row(pos-4,scene,2)
    acknowledgment = sequence.row(pos-3,scene,1)
    explanation = sequence.row(pos-2,scene,1)
    listener = sequence.owner(acknowledgment)
    if (not prior or not listener or listener in (owner,respondent) or not bare(explanation)
            or not ACKNOWLEDGES.fullmatch(acknowledgment.words()) or not EXTENDS_EXPLANATION.match(explanation.words())
            or not SECOND_PERSON.search(explanation.words()) or _named_reaction(_gap(prior,0),sequence,scene)!=owner):
        return
    if proof:=sequence.proof(pos-4,pos,scene,{owner,listener,respondent}):
        yield assignments(owner,explanation),proof,set()


def offered_objects(sequence,pos,scene):
    """Follow the named giver as an introductory offer becomes two physical handoffs."""
    gift = sequence.row(pos,scene,3)
    if not gift or gift.quotes[0].get('basis')!='explicit_reporting_clause':
        return
    giver = sequence.speaker(gift.quotes[0])
    if (not giver or not GIVES.search(gift.words(0)) or not MONOLOGUE_PIVOT.fullmatch(gift.words())
            or not (same_source:=TOUCHES_CONTAINER.fullmatch(_gap(gift,1)))):
        return
    for distance in range(2,7):
        earlier = sequence.row(pos-distance,scene,1)
        if earlier and PRESENTS.fullmatch(earlier.words()):
            site = pos-distance
            break
    else:
        return
    intro = sequence.row(site-2,scene,2)
    retrieved = sequence.text(site-1) or ''
    origin = TAKES_FROM_CONTAINER.match(retrieved)
    if (not intro or not origin or origin['container'].casefold()!=same_source['container'].casefold()
            or not GENERIC_REPORT.fullmatch(_gap(intro,0)) or not FIRST_PERSON.search(intro.words(0))
            or not GIFT_USE.search(intro.words()) or not HANDOFF.match(earlier.after)
            or any(sequence.turns.get(index) for index in range(site+1,pos))):
        return
    recipients = _named_roles(earlier.after,sequence,scene,lambda _,end: RECEIVES.match(earlier.after,end))
    if len(recipients)!=1 or giver in recipients:
        return
    recipient, = recipients
    # The generic reporting mention is the identity this chain is checking.
    scoped = {quote['speaker'] for quote in intro.quotes
              if sequence.roles.get(quote['speaker'],{}).get('scope_scene')==scene}
    if proof:=sequence.proof(site-2,pos,scene,{giver,recipient}|scoped):
        yield [*assignments(giver,intro,earlier),(gift.quotes[-1],giver)],proof,{q['id'] for q in intro.quotes}

    next_offer = sequence.row(pos+1,scene,1)
    reply = sequence.row(pos+2,scene,3)
    closing = sequence.row(pos+3,scene,2)
    if (not next_offer or not reply or not closing or not ANOTHER_ITEM.fullmatch(next_offer.before)
            or not GIFT_USE.match(next_offer.words()) or not HANDOFF.match(next_offer.after)
            or not closing.quotes[0].get('basis')=='explicit_reporting_clause'
            or sequence.speaker(closing.quotes[0])!=giver or not ASKS_TERMS.fullmatch(reply.words())
            or reply.before.strip() or reply.after.strip()):
        return
    voice = REPORT.fullmatch(_gap(reply,0))
    reaction = RECIPIENT_REACTS.fullmatch(_gap(reply,1))
    if (not voice or not reaction or voice['actor'].casefold()!=reaction['actor'].casefold()
            or not re.search(r'\b(?:and|then) (?:she|he) (?:caught|took|grabbed|snatched)\b',next_offer.after,re.I)):
        return
    for start in range(site-3,max(-1,site-9),-1):
        addressed = sequence.row(start,scene,1)
        deferred_offer = sequence.row(start+1,scene,2)
        if not addressed or not deferred_offer or addressed.quotes[0].get('basis')!='explicit_reporting_clause':
            continue
        next_recipient = sequence.owner(addressed)
        if (not next_recipient or next_recipient in (giver,recipient)
                or not STATES_CAPABILITY.search(addressed.words())
                or _named_reaction(_gap(deferred_offer,0),sequence,scene)!=giver
                or not compatible(sequence.roles[next_recipient],voice['actor'].casefold())
                or not FIRST_OFFERS.search(deferred_offer.words())):
            continue
        if proof:=sequence.proof(start,pos+3,scene,{giver,recipient,next_recipient}|scoped):
            yield [*assignments(giver,next_offer),*assignments(next_recipient,reply)],proof,set()
        break


def deliberates(sequence,pos,scene):
    asks = sequence.row(pos-1,scene,1)
    explains = sequence.row(pos,scene,1)
    glance = sequence.text(pos+1)
    reply = sequence.row(pos+2,scene,1)
    leaves = sequence.row(pos+3,scene,1)
    if (not asks or not bare(explains) or not glance or not reply or not leaves
            or not SIGNING_QUESTION.fullmatch(asks.words()) or not EXPLAINS_DOCUMENT.match(explains.words())
            or not EXCHANGES_A_LOOK.search(glance) or not DELIBERATE.fullmatch(reply.words())
            or reply.before.strip() or not tagged(reply) or not ACKNOWLEDGES.match(leaves.words())):
        return
    requesters = _named_roles(asks.before,sequence,scene,
                             lambda start,end: not asks.before[:start].strip() and
                             re.match(r'[ \t]+(?:frowned|looked|glanced|turned|stared)\b',asks.before[end:]))
    providers = _named_roles(leaves.after,sequence,scene,lambda _,end: DEPARTS.match(leaves.after,end))
    actors = {owner for _,_,owner in sequence.subjects(pos+1,scene)}
    if len(requesters)!=1 or len(providers)!=1 or not requesters<=actors or providers & actors or len(actors)!=2:
        return
    requester, = requesters
    provider, = providers
    if proof:=sequence.proof(pos-1,pos+3,scene,actors|providers):
        yield [*assignments(provider,explains),*assignments(requester,reply)],proof,set()


def demonstrated_answer(sequence,pos,scene):
    opening = sequence.row(pos-2,scene,2)
    question = sequence.row(pos-1,scene,1)
    answer = sequence.row(pos,scene,2)
    setup = sequence.text(pos-3)
    if (not opening or not question or not answer or not setup or not ASKS_DIFFERENCE.fullmatch(question.words())
            or opening.quotes[0].get('basis')!='explicit_reporting_clause'
            or question.quotes[0].get('basis')!='explicit_reporting_clause'
            or answer.before.strip() or answer.after.strip()):
        return
    owner = sequence.speaker(opening.quotes[0])
    observer = sequence.owner(question)
    if not owner or not observer or observer==owner or not CAN_DO.search(answer.words(0)):
        return
    gap = _gap(answer,0)
    spoken_report = REPORT.match(gap)
    if not spoken_report:
        return
    gesture = re.match(r'(?P<actor>he|she)\b',gap[spoken_report.end():],re.I)
    if not gesture or gesture['actor'].casefold()!=spoken_report['actor'].casefold():
        return
    performed = DEMONSTRATES.match(gap,spoken_report.end()+gesture.end())
    prior = [DEMONSTRATES.match(setup,end) for _,end,actor in sequence.subjects(pos-3,scene) if actor==owner]
    if (performed and any(match and match[0].split()[:1]==performed[0].split()[:1] for match in prior)
            and (proof:=sequence.proof(pos-3,pos,scene,{owner,observer}))):
        yield assignments(owner,answer),proof,set()


def named_outburst(sequence,pos,scene):
    """An explicit outcry can anchor the same actor's immediate question."""
    cry = sequence.row(pos,scene,1)
    if (not cry or cry.after.strip() or not SHORT_OUTCRY.fullmatch(cry.words())
            or not (outcry:=NAMED_OUTCRY.fullmatch(cry.before))):
        return
    names = sequence.names(scene)
    owner = names.get(outcry['actor'])
    if not owner:
        return
    if proof:=sequence.proof(pos,pos,scene,{owner}):
        yield assignments(owner,cry),proof,set()

    question = sequence.row(pos+1,scene,1)
    reply = sequence.row(pos+2,scene,1)
    pronoun = {'his':'he','her':'she'}[outcry['possessive']]
    if (not question or not reply or not URGENT_QUESTION.fullmatch(question.words())
            or not (address:=TURNS_TOWARD.search(question.before))
            or not (report:=tagged(question)) or report['actor'].casefold()!=pronoun
            or address['actor'].casefold()!=pronoun or not question.before.casefold().startswith(pronoun+' ')):
        return
    listener = names.get(address['listener'])
    reacts = _named_roles(reply.before,sequence,scene,
                         lambda start,end: not reply.before[:start].strip() and LISTENER_REACTS.match(reply.before,end))
    if listener and listener!=owner and reacts=={listener}:
        if proof:=sequence.proof(pos,pos+2,scene,{owner,listener}):
            yield assignments(owner,question),proof,set()


def question_after_lead_in(sequence,pos,scene):
    """A named lead-in owns its follow-up across the speaker's facial expression."""
    row = sequence.row(pos,scene,2)
    if (not row or row.before.strip() or row.after.strip() or not LEAD_IN.fullmatch(row.words(0))
            or not row.words().endswith('?') or row.quotes[0].get('basis')!='explicit_reporting_clause'
            or not (beat:=NAMED_FACIAL_BEAT.fullmatch(_gap(row,0)))):
        return
    name = beat['inverted'] or beat['subject']
    owner = sequence.names(scene).get(name)
    pronoun = {'His':'he','Her':'she'}[beat['owner']]
    if (owner and sequence.speaker(row.quotes[0])==owner and compatible(sequence.roles[owner],pronoun)
            and (proof:=sequence.proof(pos,pos,scene,{owner}))):
        yield [(row.quotes[1],owner)],proof,set()


def clarification(sequence,pos,scene):
    reply = sequence.row(pos,scene,1)
    if not bare(reply):
        return
    previous = sequence.turns.get(pos-1,())
    follow = sequence.row(pos+1,scene,2)
    if not follow or not previous:
        return
    if ASKS_FOR_NEWS.fullmatch(reply.words()):
        announcement = sequence.row(pos-1,scene,2)
        next_question = sequence.row(pos+2,scene,1)
        if (not announcement or not next_question or announcement.quotes[0].get('basis')!='explicit_reporting_clause'
                or next_question.quotes[0].get('basis')!='explicit_reporting_clause'
                or not ANNOUNCES_NEWS.search(announcement.words()) or not FIRST_PERSON.search(follow.words(0))
                or not SECOND_PERSON.search(follow.words()) or not next_question.words().endswith('?')
                or not (tag:=REPORT.fullmatch(_gap(follow,0)))):
            return
        speaker = sequence.speaker(announcement.quotes[0])
        listener = sequence.owner(next_question)
        if (speaker and listener and listener!=speaker and compatible(sequence.roles[speaker],tag['actor'].casefold())
                and (proof:=sequence.proof(pos-1,pos+2,scene,{speaker,listener}))):
            yield assignments(listener,reply),proof,set()
        return
    word = re.fullmatch(r'([^\W\d_]{2,24})\?',reply.words())
    if not word or not ECHO_ACKNOWLEDGMENT.match(follow.words(0)):
        return
    tag = RECOGNITION_REPORT.fullmatch(_gap(follow,0))
    speaker = sequence.names(scene).get(tag['actor'] or tag['inverted']) if tag else None
    lead = sequence.row(pos-1,scene,len(previous))
    if (not speaker or not lead or len(lead.quotes)<2 or not lead.quotes[-1]['mixed_delimiters']
            or lead.quotes[-2].get('basis')!='explicit_reporting_clause'
            or sequence.speaker(lead.quotes[-2])!=speaker
            or not re.search(r'\b'+re.escape(word[1])+r'\b',lead.words()[-65:],re.I)):
        return
    listeners = {actor for _,_,actor in sequence.subjects(pos-1,scene)}-{speaker}
    if len(listeners)==1:
        listener, = listeners
        if proof:=sequence.proof(pos-1,pos+1,scene,{speaker,listener}):
            yield [*assignments(listener,reply),*assignments(speaker,follow)],proof,set()


def commands_after_actions(sequence,pos,scene,identified_visitor):
    row = sequence.row(pos,scene,2)
    if not row or row.after.strip():
        return
    if (beat:=NOTICES_CALL.fullmatch(_gap(row,0))) and PERCEPTION_CALL.search(row.words(0)):
        listener = sequence.names(scene).get(beat['listener'])
        owner = sequence.speaker(row.quotes[0]) or identified_visitor
        if not owner:
            # A later explicit report can identify the lone unnamed person
            # already described in the prose immediately before this call.
            description = sequence.text(pos-1) or ''
            unnamed = {role for label,role in sequence.names(scene).items()
                       if label in ('the man','the woman','the stranger') and
                       re.search(r'\b(?:a|this) '+label[4:]+r'\b',description,re.I)}
            if len(unnamed)==1:
                owner, = unnamed
        if (row.quotes[1]['mixed_delimiters'] and listener and owner and owner!=listener
                and compatible(sequence.roles[owner],beat['pronoun'].casefold())
                and re.match(r'(?:come|step|walk|get) (?:on )?out\b',row.words(),re.I)
                and OBEYS_CALL.match(sequence.text(pos+1) or '')
                and (proof:=sequence.proof(pos-1,pos+1,scene,{owner,listener}))):
            yield assignments(owner,row),proof,set()
        return
    reply = sequence.row(pos+1,scene,2)
    if (row.quotes[0].get('basis')!='explicit_reporting_clause'
            or not (beat:=ARMED_WARNING.fullmatch(_gap(row,0))) or not reply
            or not SPOKEN_AGREEMENT.fullmatch(_gap(reply,0))
            or not row.words(0).endswith('!') or not row.words().casefold().startswith('no ')
            or row.words().casefold().rstrip('.!')!=reply.words(0).casefold().rstrip(',')
            or not (owner:=sequence.names(scene).get(beat['actor'])) or sequence.speaker(row.quotes[0])!=owner
            or not compatible(sequence.roles[owner],beat['pronoun'].casefold())):
        return
    if proof:=sequence.proof(pos,pos+1,scene,{owner}):
        yield [(row.quotes[1],owner)],proof,set()


def reassures_reacting_listener(sequence,pos,scene):
    aside = sequence.row(pos,scene,1)
    if (not aside or aside.after.strip() or not DISCLAIMS_INSULT.fullmatch(aside.words())
            or not (reaction:=REACTION_TO_COMMENT.fullmatch(aside.before))):
        return
    earlier = sequence.row(pos-2,scene,2)
    comment = sequence.row(pos-1,scene,1)
    example = sequence.row(pos+2,scene,1)
    resumed = sequence.row(pos+4,scene,2)
    if (not earlier or not resumed or not bare(comment) or not bare(example)
            or sequence.turns.get(pos+1) or sequence.turns.get(pos+3)
            or not SECOND_PERSON.search(comment.words()) or not FIRST_PERSON.search(example.words())
            or not (gesture:=SHOWS_EVIDENCE.match(sequence.text(pos+1) or ''))
            or not (lead:=NAMED_CONTINUATION.fullmatch(_gap(earlier,0)))
            or not (follow:=NAMED_CONTINUATION.fullmatch(_gap(resumed,0)))):
        return
    names = sequence.names(scene)
    owner = names.get(lead['inverted'] or lead['actor'])
    listener = names.get(reaction['listener'])
    if (not owner or not listener or listener==owner or owner!=names.get(follow['inverted'] or follow['actor'])
            or not compatible(sequence.roles[owner],gesture['actor'].casefold())
            or any(q.get('basis')!='explicit_reporting_clause' or sequence.speaker(q)!=owner
                   for q in (earlier.quotes[0],resumed.quotes[0]))
            or any(sequence.owner(row) not in (None,owner) for row in (comment,example))):
        return
    if proof:=sequence.proof(pos-2,pos+4,scene,{owner,listener}):
        yield assignments(owner,aside),proof,set()


def gesture_reply(sequence,pos,scene):
    """Promote an already resolved reply when its named gesture matches its printed answer."""
    row = sequence.row(pos,scene,1)
    if (not row or row.after.strip() or not (beat:=NAMED_REPLY_GESTURE.fullmatch(row.before))
            or not GESTURE_REPLIES[beat['gesture'].split()[0]].fullmatch(row.words())):
        return
    quote, = row.quotes
    owner = sequence.speaker(quote)
    if (not owner or quote.get('basis')!='contextual_speaker' or quote['mixed_delimiters']
            or sequence.names(scene).get(beat['actor'])!=owner):
        return
    if (possessive:=beat['possessive']) and not compatible(sequence.roles[owner],'he' if possessive=='his' else 'she'):
        return
    candidates = quote.get('candidates',())
    if len(candidates)!=1 or candidates[0]['speaker']!=owner:
        return
    start,end = beat.span('actor')
    cue = {'block':row.block.id,'start':start,'end':end}
    if not any(evidence['kind']=='adjacent_action' and evidence['source']==cue
               for evidence in candidates[0]['evidence']):
        return
    if proof:=sequence.proof(pos,pos,scene,{owner}):
        yield [(quote,owner)],proof,set()


def named_source_handoffs(fragments,roles,blocks,order,scenes, *, outbursts=False, facial_beats=False,
                          clarified_turns=False, identified_visitors=None, reaction_reassurances=False,
                          witnessed_gesture_replies=False):
    sequence = SourceSequence(blocks,order,scenes,roles,fragments)
    for pos,turns in sequence.turns.items():
        scene = turns[0]['scene']
        yield from direct_handoffs(sequence,pos,scene)
        if witnessed_gesture_replies:
            yield from gesture_reply(sequence,pos,scene)
        yield from carried_explanation(sequence,pos,scene)
        yield from offered_objects(sequence,pos,scene)
        yield from deliberates(sequence,pos,scene)
        yield from demonstrated_answer(sequence,pos,scene)
        if outbursts:
            yield from named_outburst(sequence,pos,scene)
        if facial_beats:
            yield from question_after_lead_in(sequence,pos,scene)
        if clarified_turns:
            yield from clarification(sequence,pos,scene)
            visitor = (identified_visitors or {}).get(scene)
            yield from commands_after_actions(sequence,pos,scene,visitor[0] if visitor else None)
        if reaction_reassurances:
            yield from reassures_reacting_listener(sequence,pos,scene)
