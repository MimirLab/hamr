"""Ground conversational turns in visible reactions and speaker introductions."""
import re

from .cast_sequence import ACKNOWLEDGMENT, ASKS_WHAT_HAPPENED, DIRECTIVE, REPORT, assignments, bare
from .dialogue_context import addressed_owners, compatible, vocative
from .dialogue_continuity import verified_parts
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name, scene_scope


NAME = rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}'
PERSON = r'boy|girl|man|woman|child|person'
FIRST_PERSON = re.compile(r"\b(?:I|my|me)\b")
SECOND_PERSON = re.compile(r'\byou\b', re.I)
IMPULSE = re.compile(r"\b(?:c['’]mon|come on|you can do (?:it|this)|you[’']ve got this)\b", re.I)
SELF_ADDRESS = re.compile(rf"(?:[Cc]['’]mon|[Cc]ome on), (?P<name>{NAME})[.!?]")
SELF_ENCOURAGEMENT = re.compile(
    rf'[ \t]+the (?P<kind>{PERSON}) (?:whispered|muttered|mumbled)(?: to (?:himself|herself))?\.[ \t]*')
SINGLE_PRONOUN_BEAT = re.compile(r'(?:He|She) [^"“”\n]{1,165}\.[ \t]*')
SPOKEN_DESCRIPTION = re.compile(
    r'[ \t]+(?:rumbled|grumbled|growled|said|muttered) (?:a|an|the) '
    r'(?:(?:[a-z-]+ ){0,4})(?:man|woman|boy|girl|guard|visitor) in (?:a|an|the) '
    r'(?P<garment>[a-z-]+(?: [a-z-]+){1,4})\.[ \t]*(?:[^"“”\n]{1,70}\.)?[ \t]*')
NAMED_APPOSITION = re.compile(
    rf'\AThe [^.!?—–"“”\n]{{3,85}} in (?:a|an|the) (?P<garment>[a-z-]+(?: [a-z-]+){{1,4}})'
    rf'[—–](?P<name>{NAME})(?:, [^.!?—–"“”\n]{{3,100}})?[—–]'
    r'(?:spoke up|said|called out|answered|replied)\b')
COORDINATED_WOMAN = re.compile(
    r'[ \t]+(?:said|cried|called|shouted) (?P<label>(?:a|an|the) [a-z-]+(?:, [a-z-]+){1,3} woman)\.')
WOMAN_GESTURE = re.compile(
    r'[ \t]*The woman (?:put up|raised|lifted|clenched) her (?:fists|hands|arms)\b[^.!?]{0,130}\.'
    r'(?:[ \t]+She [^.!?]{2,75}\.)?[ \t]*')
WOMAN_REPORT = re.compile(r'[ \t]+she (?:said|growled|cried|shouted|snapped)(?: [a-z]+ly)?\.[ \t]*')
DIRECTS_TO_WOMAN = re.compile(r'\b(?:stop|silence|help|ask|tell|take|shut) her\b', re.I)
INTERJECTION = re.compile(r'(?:h+m+ph|ugh|ah|oh|huh|psh)[.!?]',re.I)
TITLE_STARE = re.compile(
    rf'The {PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}} (?:nailed|fixed|pinned) (?P<target>{NAME}) '
    r'with (?:a|an) [a-z -]{0,30}(?:look|stare|gaze)\.[ \t]*')
ADDRESSES_ANOTHER = re.compile(r'(?:and|as for) you[,!.]', re.I)
REDIRECTS_GAZE = re.compile(
    rf'(?:He|She) turned (?:[a-z-]+ ){{0,4}}(?:gaze|attention|eyes) (?:on|to|toward) (?P<name>{NAME})\b')
TURNS_BACK = re.compile(r'[ \t]+(?:frowned, |paused, )?turned back\b[^.!?\n]{0,100}\.[ \t]*')
SEPARATE_REACTION = re.compile(
    r'[ \t]+(?:said|asked|replied|answered) the (?:man|woman|visitor|stranger)'
    r'(?:, (?:smiling|smirking|frowning|nodding)\b[^.!?\n]{0,95})?\.[ \t]*', re.I)
NAMED_SMILE = re.compile(r'[ \t]+(?:beamed|smiled|nodded)(?: [a-z]+ly)?\.[ \t]*')
CONFIRMS = re.compile(r'(?:exactly|that[’\x27]s right|yes, exactly)[.!]', re.I)
SPEAKS_OVER = re.compile(r'(?P<phrase>[^.!?]{8,95})\.[ \t]+(?:right|yes|I know)[.!]', re.I)
INVITES = re.compile(r'\b(?:anyone|anybody) (?:wants|would like|cares) to (?:join|come with) me\b', re.I)
NO_ACCEPTANCE = re.compile(
    r'(?:No one|Nobody) (?:took (?:him|her|them) up on it|accepted|answered|responded|joined (?:him|her|them))\.')
LEFT_ALONE = re.compile(
    r'[ \t]+(?:was (?:left|still) (?:standing|sitting|waiting)(?: there)? alone|'
    r'was left alone|stood (?:there )?alone)\.[ \t]*')
REACTS_BEFORE_SPEAKING = re.compile(
    r'[ \t]+(?:looked up|looked down|blinked|flinched|winced|hesitated|nodded|smiled)(?: [a-z]+ly)?\.[ \t]*')
REPORT_AND_SMILE = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:said|muttered|mumbled|answered|replied), '
    r'(?:putting up|giving|managing|forcing) (?:a|his|her) (?:[a-z-]+ )?(?:smile|grin)\.[ \t]*', re.I)
ANSWERS_HOW = re.compile(r'how did you\b[^?]{1,80}\?(?:[ \t]+[^.!?]{2,45}\.)?', re.I)
BAFFLED_LOOK = re.compile(
    r'[ \t]+(?:blinked|hesitated|frowned)\.[ \t]+Then (?:he|she) (?:looked|glanced|stared) '
    r'at [^.!?\n]{3,135}\b(?:baffled|confused|puzzled|surprised)\.[ \t]*(?:[^"“”\n]{1,75})?', re.I)
QUESTIONER_DECIDES = re.compile(r"[ \t]+thought about [^.!?]{2,100}\.[ \t]+(?:He|She) gave up\.[ \t]*")
PRONOUN_PREAMBLE = re.compile(r'(?:He|She) turned back to\b[^"“”\n]{1,165}\.[ \t]*')
OBSERVES_PARTNER = re.compile(
    r'\A(?:He|She) (?:found|saw|noticed)[ \t]+$')
PARTNER_REACTION = re.compile(
    r'[ \t]+(?:staring|looking|gazing) at (?:him|her), '
    r'(?:eyes|face|mouth) [^.!?\n]{2,60}\.[ \t]*(?:(?:Not|Only) [^.!?\n]{2,55}\.[ \t]*)?')
EXCLAMATION = re.compile(r'[\w]+(?:[ \t]+[\w]+){0,2}(?:[!?]+|…|\.{3})')
THANKS = re.compile(r'(?:…|\.{3})?[ \t]*(?:thanks|thank you)[.!?]', re.I)
REFLECTIVE_BEAT = re.compile(
    rf'[ \t]*(?P<actor>{NAME}) (?:licked (?:his|her|their) lips|hesitated|paused)'
    r'(?: briefly| for a moment)?\.[ \t]*')
RECONSIDERS = re.compile(r'(?:(?:or|well)[ ,]+)?(?:maybe|perhaps|possibly) not[.!?]',re.I)
SPECULATION = re.compile(r'\b(?:I (?:think|suspect|suppose|guess)|may|might|perhaps|maybe|probably)\b',re.I)


def gap(row):
    return row.text[row.parts[0]['end']:row.parts[1]['start']]


NOTICE_ONLOOKERS = re.compile(
    rf'(?:Then )?(?P<name>{NAME}) blinked, looked around[—–][^.!?]{{5,70}}\b(?:gaping|staring) at (?:him|her)\b')
NOTICES_WITH_INTERJECTION = re.compile(r'oh[,.!]', re.I)
SCRATCHES_HEAD_AFTER_CONFUSION = re.compile(
    r'[ \t]*(?P<actor>he|she) said\.[ \t]+(?:He|She) scratched (?:his|her) head (?:looking|seeming) baffled\b')
SECOND_SHORT_GREETING = re.compile(r'hey[,.!]', re.I)
UNANSWERED_GREETING = re.compile(
    r'(?P<actor>He|She) stood there, (?:as though|as if|apparently) waiting for someone to say something\.'
    r'[ \t]+No one did\.')
RESTARTS_WITH_UM = re.compile(r'(?:uh|um|er)[,.!]', re.I)
NAMED_NO_RESPONSE_TAG = re.compile(rf'[ \t]*said (?P<name>{NAME})\.[ \t]*')
ANNOUNCES_NEXT_TASK = re.compile(r"I[’\x27]m going to get the\b", re.I)


def witnessed_unanswered_greetings(sequence):
    for pos, fragments in sequence.turns.items():
        scene = fragments[0]['scene']
        first = sequence.row(pos, scene, 1)
        if not first or first.before.strip() or not NOTICES_WITH_INTERJECTION.fullmatch(first.words()):
            continue
        notice = NOTICE_ONLOOKERS.match(sequence.text(pos - 1) or '')
        response = SCRATCHES_HEAD_AFTER_CONFUSION.match(first.after)
        greeting, restart = sequence.row(pos + 1, scene, 1), sequence.row(pos + 3, scene, 2)
        waits = UNANSWERED_GREETING.fullmatch(sequence.text(pos + 2) or '')
        if (not notice or not response or not greeting or not waits or not restart or greeting.before.strip()
                or not SECOND_SHORT_GREETING.fullmatch(greeting.words()) or not RESTARTS_WITH_UM.fullmatch(restart.words(0))
                or not ANNOUNCES_NEXT_TASK.match(restart.words())):
            continue
        owners = addressed_owners(notice['name'], sequence.names(scene))
        tag = NAMED_NO_RESPONSE_TAG.fullmatch(gap(restart))
        spoken = REPORT.fullmatch(greeting.after)
        if (len(owners)!=1 or not tag or owners!=addressed_owners(tag['name'],sequence.names(scene)) or not spoken
                or response['actor']!=spoken['actor'].casefold() or response['actor']!=waits['actor'].casefold()):
            continue
        actor, = owners
        if (compatible(sequence.roles[actor], response['actor'])
                and (proof := sequence.proof(pos - 1, pos + 3, scene, {actor},
                                             nonparticipants={'someone'}, narrated_transitions=True))):
            yield assignments(actor, first, greeting), proof, ()


def started_by(sequence, pos, scene, pattern):
    text = sequence.text(pos)
    if text:
        for start, end, role in sequence.subjects(pos, scene):
            if start == 0 and pattern.fullmatch(text, end):
                return role


def self_encouragement(sequence, pos, scene):
    row = sequence.row(pos, scene, 2)
    if not row or row.after.strip() or not IMPULSE.search(row.words(0)):
        return
    report = SELF_ENCOURAGEMENT.fullmatch(gap(row))
    address = SELF_ADDRESS.match(row.words())
    name = sequence.names(scene).get(address['name']) if address else None
    former = sequence.speaker(row.quotes[0])
    if (not report or not name or not former or former == name
            or sequence.roles[former]['label'].casefold() != 'the '+report['kind']
            or not IMPULSE.search(row.words()) or row.quotes[0].get('basis') != 'explicit_reporting_clause'
            or not re.match(rf'It was (?:a|an) [^.!?]{{0,100}}\b{report["kind"]}\b',row.before)):
        return
    for reveal in (pos+1, pos+2):
        if reveal >= len(sequence.blocks) or sequence.scenes[sequence.blocks[reveal].id] != scene:
            break
        text = sequence.text(reveal)
        full_name = person_name(text or '')
        label = sequence.roles[name]['label']
        if not full_name or full_name.split()[0] != label or len(full_name.split()) < 2:
            continue
        if reveal == pos+2:
            bridge = sequence.row(pos+1, scene, 1)
            if not bridge or bridge.after.strip() or not SINGLE_PRONOUN_BEAT.fullmatch(bridge.before):
                break
        proof = verified_parts(sequence.blocks[pos:reveal+1])
        yield assignments(name,row),proof,{q['id'] for q in row.quotes}
        break


def distinctive_clothing(sequence, pos, scene, *, exact_named_reveals=False):
    row = sequence.row(pos, scene, 1)
    if not row or row.before.strip() or not row.words().endswith(','):
        return
    report = SPOKEN_DESCRIPTION.fullmatch(row.after)
    if not report or len(report['garment'].split())<3 or row.quotes[0]['speaker'] is not None:
        return
    matches = {}
    for index in range(pos+1, min(pos+145,len(sequence.blocks)-1)):
        block = sequence.blocks[index]
        later = sequence.scenes[block.id]
        if not scene <= later <= scene+1:
            break
        text = sequence.text(index)
        if not text or not (reveal:=NAMED_APPOSITION.match(text)) or reveal['garment']!=report['garment']:
            continue
        names = sequence.names(later)
        first = reveal['name'].split()[0]
        neighbors = sequence.turns.get(index+1,())
        owners = {q['speaker'] for q in neighbors}
        # A printed full name distinguishes people who share a given name.
        # Keep the established short role when no full-name role exists.
        full = names.get(reveal['name'])
        owner = full if exact_named_reveals and full else names.get(first) or full
        if (owner and scene_scope(sequence.roles[owner]) is None and neighbors and neighbors[0]['scene']==later
                and owners <= {None, owner, names.get(reveal['name'])}):
            matches[reveal['name']] = owner,index
    if len(matches)==1:
        (owner,index), = matches.values()
        proof = verified_parts([sequence.blocks[pos],*sequence.blocks[index:index+2]])
        yield assignments(owner,row),proof,set()


def challenged_woman(sequence, pos, scene):
    row = sequence.row(pos, scene, 2)
    if (not row or row.before.strip()
            or not (EXCLAMATION.fullmatch(row.words(0)) or INTERJECTION.fullmatch(row.words(0)))
            or not WOMAN_GESTURE.fullmatch(gap(row)) or not WOMAN_REPORT.fullmatch(row.after)
            or not row.words().endswith('!')):
        return
    for index in range(pos-1,max(-1,pos-11),-1):
        if sequence.scenes[sequence.blocks[index].id]!=scene:
            break
        opening = sequence.row(index,scene,1)
        if not opening or not COORDINATED_WOMAN.fullmatch(opening.after):
            continue
        owner = sequence.owner(opening)
        if not owner or opening.quotes[0].get('basis')!='explicit_reporting_clause':
            break
        interventions = [q for between in range(index+1,pos) for q in sequence.turns.get(between,())]
        interveners = {q['speaker'] for q in interventions}
        if (len(interveners)==1 and not ({None,owner} & interveners)
                and any(DIRECTS_TO_WOMAN.search(sequence.row(between,scene,len(turns)).words())
                        for between in range(index+1,pos) if (turns:=sequence.turns.get(between))
                        and sequence.row(between,scene,len(turns)))):
            yield assignments(owner,row),verified_parts(sequence.blocks[index:pos+1]),set()
        break


def continues_after_stare(sequence, pos, scene):
    row = sequence.row(pos,scene,2)
    if not row or row.after.strip() or not (stare:=TITLE_STARE.fullmatch(row.before)):
        return
    target = sequence.names(scene).get(stare['target'])
    answer = sequence.row(pos+1,scene,1)
    redirects = sequence.row(pos+2,scene,1)
    new_target = REDIRECTS_GAZE.match(sequence.text(pos+3) or '')
    other = sequence.names(scene).get(new_target['name']) if new_target else None
    if (not target or not other or target==other or not answer or not redirects or sequence.owner(answer)!=target
            or answer.quotes[0].get('basis')!='explicit_reporting_clause'
            or not ADDRESSES_ANOTHER.fullmatch(redirects.words())
            or redirects.quotes[0].get('basis')!='explicit_reporting_clause'
            or not REPORT.fullmatch(gap(row)) or not SECOND_PERSON.search(row.words())):
        return
    owner = sequence.owner(redirects)
    if owner and owner not in (target,other) and (proof:=sequence.proof(pos,pos+3,scene,{owner,target,other})):
        yield assignments(owner,row),proof,set()


def turns_back_to_answer(sequence,pos,scene):
    row = sequence.row(pos,scene,2)
    if (not row or row.before.strip() or row.after.strip() or not row.words(0).endswith('?')
            or not SEPARATE_REACTION.fullmatch(gap(row)) or not SECOND_PERSON.search(row.words())):
        return
    owner = started_by(sequence,pos-1,scene,TURNS_BACK)
    former = sequence.speaker(row.quotes[0])
    preceding = sequence.row(pos-2,scene,2)
    reply = sequence.row(pos+1,scene,1)
    if (not owner or not former or not preceding or not reply or not preceding.words().endswith('?')
            or preceding.quotes[0].get('basis')!='explicit_reporting_clause'
            or reply.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    listener = sequence.speaker(preceding.quotes[0])
    if (not listener or listener==owner or sequence.owner(reply)!=listener
            or scene_scope(sequence.roles[former])!=scene):
        return
    if proof:=sequence.proof(pos-2,pos+1,scene,{owner,listener,former}):
        yield assignments(owner,row),proof,{row.quotes[0]['id']}


def acknowledged_interruption(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if not bare(row) or not (words:=SPEAKS_OVER.fullmatch(row.words())):
        return
    unfinished = sequence.row(pos-1,scene,2)
    acknowledgment = sequence.row(pos+1,scene,2)
    if (not unfinished or not acknowledgment or not unfinished.words().endswith(('—','–','--'))
            or not CONFIRMS.fullmatch(acknowledgment.words(0))):
        return
    listener = sequence.row(pos-3,scene,1)
    repeated = sequence.row(pos-4,scene,1)
    if (not listener or not repeated or listener.quotes[0].get('basis')!='explicit_reporting_clause'
            or not repeated.words().rstrip('?!').casefold().endswith(' '+words['phrase'].casefold())):
        return
    owner = sequence.owner(listener)
    speakers = {role for _,end,role in sequence.subjects(pos+1,scene)
                if NAMED_SMILE.fullmatch(gap(acknowledgment),end-acknowledgment.parts[0]['end'])
                and end>acknowledgment.parts[0]['end'] and end<acknowledgment.parts[1]['start']}
    original = {role for start,_,role in sequence.subjects(pos-4,scene) if start==0}
    if (not owner or len(speakers)!=1 or speakers!=original or owner in speakers
            or any(sequence.turns.get(index) is None for index in (pos-2,pos-1))):
        return
    if proof:=sequence.proof(pos-4,pos+1,scene,{owner,*speakers}):
        yield assignments(owner,row),proof,set()


def unanswered_invitation(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if (not bare(row) or not INVITES.search(row.words()) or not row.words().endswith('?')
            or not NO_ACCEPTANCE.fullmatch(sequence.text(pos+1) or '')):
        return
    owner = started_by(sequence,pos+2,scene,LEFT_ALONE)
    if owner and (proof:=sequence.proof(pos,pos+2,scene,{owner})):
        yield assignments(owner,row),proof,set()


def reply_across_a_smile(sequence,pos,scene):
    row = sequence.row(pos,scene,2)
    if not row or row.after.strip() or not (report:=REPORT_AND_SMILE.fullmatch(gap(row))):
        return
    owners = {role for start,end,role in sequence.subjects(pos,scene)
              if (not start or re.fullmatch(r'[A-Z][a-z-]+ing,[ \t]+',row.before[:start]))
              and REACTS_BEFORE_SPEAKING.fullmatch(row.before,end)}
    if len(owners)==1:
        owner, = owners
        if compatible(sequence.roles[owner],report['actor'].casefold()):
            if proof:=sequence.proof(pos,pos,scene,{owner}):
                yield assignments(owner,row),proof,set()


def asks_about_an_action(sequence,pos,scene):
    question = sequence.row(pos,scene,1)
    if not bare(question) or not ANSWERS_HOW.fullmatch(question.words()):
        return
    answer = sequence.row(pos+2,scene,2)
    reactor = started_by(sequence,pos+1,scene,BAFFLED_LOOK)
    if (not reactor or not answer or answer.before.strip() or not (report:=REPORT.fullmatch(gap(answer)))
            or not FIRST_PERSON.search(answer.words(0)) or not FIRST_PERSON.search(answer.words())
            or not compatible(sequence.roles[reactor],report['actor'].casefold())):
        return
    prior = sequence.text(pos-1)
    if not prior:
        return
    observers = {role for _,end,role in sequence.subjects(pos-1,scene)
                 if QUESTIONER_DECIDES.fullmatch(prior,end)}
    if len(observers)!=1 or reactor in observers:
        return
    observer, = observers
    if proof:=sequence.proof(pos-1,pos+2,scene,{observer,reactor}):
        yield [*assignments(observer,question),*assignments(reactor,answer)],proof,set()
    direction = sequence.row(pos+5,scene,1)
    reply = sequence.row(pos+6,scene,1)
    if (direction and bare(reply) and not direction.after.strip() and DIRECTIVE.match(direction.words())
            and PRONOUN_PREAMBLE.fullmatch(direction.before) and ACKNOWLEDGMENT.fullmatch(reply.words())
            and FIRST_PERSON.search(answer.words()) and not any(sequence.turns.get(i) for i in (pos+3,pos+4))
            and observer in {role for _,_,role in sequence.subjects(pos+4,scene)}
            and (proof:=sequence.proof(pos-1,pos+6,scene,{observer,reactor}))):
        yield [*assignments(observer,direction),*assignments(reactor,reply)],proof,set()


def surprised_partner(sequence,pos,scene):
    remark = sequence.row(pos,scene,1)
    question = sequence.row(pos+1,scene,1)
    explanation = sequence.row(pos+2,scene,1)
    thanks = sequence.row(pos+3,scene,1)
    if (not remark or remark.after.strip() or not EXCLAMATION.fullmatch(remark.words())
            or not bare(question) or not ASKS_WHAT_HAPPENED.fullmatch(question.words())
            or not explanation or explanation.before.strip() or not (report:=REPORT.fullmatch(explanation.after))
            or not bare(thanks) or not THANKS.fullmatch(thanks.words())):
        return
    listener = vocative(explanation.words(),sequence.names(scene))
    reacting = {role for start,end,role in sequence.subjects(pos,scene)
                if OBSERVES_PARTNER.fullmatch(remark.before,0,start)
                and PARTNER_REACTION.fullmatch(remark.before,end)}
    if not listener or len(reacting)!=1 or listener in reacting:
        return
    owner, = reacting
    if compatible(sequence.roles[owner],report['actor'].casefold()):
        if proof:=sequence.proof(pos,pos+3,scene,{owner,listener}):
            yield [*assignments(owner,remark,explanation),*assignments(listener,question,thanks)],proof,set()


def source_reactions(sequence, *, exact_named_reveals=False):
    for pos, turns in sequence.turns.items():
        scene = turns[0]['scene']
        if len(turns)==1:
            yield from distinctive_clothing(sequence,pos,scene,exact_named_reveals=exact_named_reveals)
            yield from acknowledged_interruption(sequence,pos,scene)
            yield from unanswered_invitation(sequence,pos,scene)
            yield from asks_about_an_action(sequence,pos,scene)
            yield from surprised_partner(sequence,pos,scene)
        elif len(turns)==2:
            yield from self_encouragement(sequence,pos,scene)
            yield from challenged_woman(sequence,pos,scene)
            yield from continues_after_stare(sequence,pos,scene)
            yield from turns_back_to_answer(sequence,pos,scene)
            yield from reply_across_a_smile(sequence,pos,scene)


def named_reconsiderations(sequence):
    """Keep a named speaker's qualification with their immediately preceding speculation."""
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        resumed = sequence.row(pos,scene,1)
        if (not resumed or resumed.after.strip() or not RECONSIDERS.match(resumed.words())
                or not (beat:=REFLECTIVE_BEAT.fullmatch(resumed.before))):
            continue
        prior = sequence.row(pos-1,scene,1) or sequence.row(pos-1,scene,2)
        owner = sequence.owner(prior)
        if (not owner or prior.quotes[0].get('basis')!='explicit_reporting_clause'
                or not SPECULATION.search(prior.words())
                or addressed_owners(beat['actor'],sequence.names(scene))!={owner}):
            continue
        if proof:=sequence.proof(pos-1,pos,scene,{owner}):
            yield assignments(owner,resumed),proof,set()


NAMED_EMERGENCE = re.compile(rf'(?:^|[.!?][ \t]+)(?:And |Then )?(?P<name>{NAME}) (?:popped|sat|sprang) up grinning\.$')
CELEBRATES_ACHIEVEMENT = re.compile(r"(?:heck yeah|hell yeah|yes|I did it|finally)!", re.I)
MASTERED_ABILITY = re.compile(r"(?P<actor>He|She) must(?:['’]ve| have) mastered (?P<possessive>his|her)\b")
ENCOURAGING_REPORT = re.compile(r'[ \t]+(?P<actor>he|she) (?:said|exclaimed)[,.][ \t]*')
NAMED_NEXT = re.compile(rf'Next up was (?P<name>{NAME})\.')
RISES_IN_EXCITEMENT = re.compile(
    r'^(?:And )?(?P<actor>He|She|he|she) (?:started|began) to (?:crackle and tremble|tremble|shake)\.'
    r'[^“”"\r\n]{0,120}\b(?P<rises>He|She) (?:shot|jumped|sprang) to (?P<possessive>his|her) feet\.$')
REPORTS_BREAKTHROUGH = re.compile(r'I (?:did it|broke through|made it)!')
REPEATS_THE_NEWS = re.compile(
    rf'(?P<listener>{NAME}) (?:ruffled|tousled) (?P<possessive>his|her) hair\.[ \t]+'
    rf'(?P<actor>He|She) (?:beamed|grinned) at (?P<other>{NAME}), then told (?P=other) again\b')
ANNOUNCES_COMPLETION = re.compile(r"(?:it(?:['’]s| is)|I(?:['’]m| am)) (?:done|finished)[,.!]", re.I)
NODS_TO_LISTENER = re.compile(
    rf'\b(?P<actor>He|She) (?:breathed out|exhaled), nodded to (?P<listener>{NAME})\.$')
EXAMINES_PARTNER = re.compile(r'(?P<actor>He|She) looked (?P<object>him|her) over\b')
STRENGTH_QUESTION = re.compile(r'How (?:strong|powerful) are you now\?', re.I)
SOFT_QUESTION = re.compile(r'[ \t]+(?P<actor>he|she) (?:whispered|asked), (?:wide-eyed|eyes wide)\.')
CONSIDERS_STRENGTH = re.compile(
    rf"(?P<name>{NAME}) (?:wasn['’]t|was not) sure(?: exactly)?\.[ \t]+"
    r'But (?P<actor>he|she) did know[—–][ \t]*')
ANSWERS_LISTENER = re.compile(r'[ \t]+(?P<actor>he|she) told (?P<object>him|her)\.')
POSSESSIVE_BY_ACTOR = {'he': 'his', 'she': 'her'}
OBJECT_BY_ACTOR = {'he': 'him', 'she': 'her'}


def reaction_context(sequence, position, scene, *offsets):
    context = []
    for offset in offsets:
        index = position + offset
        if not (text := sequence.text(index)):
            return None
        block = sequence.blocks[index]
        if sequence.scenes.get(block.id) != scene or sequence.positions[block.id]:
            return None
        context.append(text)
    return context


def named_success_reaction(sequence, position, scene, row):
    if not CELEBRATES_ACHIEVEMENT.fullmatch(row.words()):
        return None
    context = reaction_context(sequence, position, scene, -1)
    if not context or not (entrance := NAMED_EMERGENCE.search(context[0])):
        return None
    tag = ENCOURAGING_REPORT.match(row.after)
    confirmation = MASTERED_ABILITY.match(row.after, tag.end()) if tag else None
    if not confirmation or tag['actor'] != confirmation['actor'].casefold():
        return None
    if confirmation['possessive'] != POSSESSIVE_BY_ACTOR[tag['actor']]:
        return None
    return entrance['name'], tag['actor'], sequence.blocks[position - 1:position + 1]


def named_breakthrough_exclamation(sequence, position, scene, row):
    if not all(REPORTS_BREAKTHROUGH.fullmatch(row.words(index)) for index in range(2)) or row.after.strip():
        return None
    context = reaction_context(sequence, position, scene, -2, -1, 1)
    if not context:
        return None
    introduction, movement, repeated = context
    next_actor = NAMED_NEXT.match(introduction)
    rises = RISES_IN_EXCITEMENT.fullmatch(movement)
    repeat = REPEATS_THE_NEWS.match(repeated)
    left, right = row.parts
    report = ENCOURAGING_REPORT.fullmatch(row.text, left['end'], right['start'])
    if not (next_actor and rises and repeat and report):
        return None
    pronoun = report['actor']
    if ({rises['actor'].casefold(), rises['rises'].casefold(), repeat['actor'].casefold()} != {pronoun}
            or {rises['possessive'], repeat['possessive']} != {POSSESSIVE_BY_ACTOR[pronoun]}):
        return None
    names = sequence.names(scene)
    owners = addressed_owners(next_actor['name'], names)
    others = addressed_owners(repeat['listener'], names) | addressed_owners(repeat['other'], names)
    if len(owners) != 1 or not others or owners & others:
        return None
    return next_actor['name'], pronoun, sequence.blocks[position - 2:position + 2]


def announced_completion(sequence, position, scene, row):
    report = ENCOURAGING_REPORT.fullmatch(row.after)
    if not report or not ANNOUNCES_COMPLETION.fullmatch(row.words()):
        return None
    context = reaction_context(sequence, position, scene, -1, 1)
    question = sequence.row(position + 2, scene, 1)
    answer = sequence.row(position + 3, scene, 2)
    if not context or not question or not answer or question.before.strip() or not STRENGTH_QUESTION.fullmatch(question.words()):
        return None
    nod = NODS_TO_LISTENER.search(context[0])
    examines = EXAMINES_PARTNER.match(context[1])
    asks = SOFT_QUESTION.fullmatch(question.after)
    thinks = CONSIDERS_STRENGTH.fullmatch(answer.before)
    if not (nod and examines and asks and thinks):
        return None
    left, right = answer.parts
    answers = ANSWERS_LISTENER.match(answer.text, left['end'], right['start'])
    actor = report['actor']
    listener = examines['actor'].casefold()
    if (not answers or actor == listener or asks['actor'] != listener
            or examines['object'] != OBJECT_BY_ACTOR[actor] or answers['object'] != OBJECT_BY_ACTOR[listener]
            or {nod['actor'].casefold(), thinks['actor'], answers['actor']} != {actor}):
        return None
    names = sequence.names(scene)
    owners = addressed_owners(thinks['name'], names)
    recipients = addressed_owners(nod['listener'], names)
    if (len(owners) != 1 or len(recipients) != 1 or owners & recipients
            or not compatible(sequence.roles[next(iter(recipients))], listener)
            or sequence.speaker(answer.quotes[0]) not in (None, next(iter(owners)))):
        return None
    return thinks['name'], actor, sequence.blocks[position - 1:position + 4]


def witnessed_breakthrough_reactions(sequence):
    """Tie reactions to the preceding named action or the witnessed reply."""
    for position, group in sequence.turns.items():
        if len(group) not in (1, 2) or any(quote.get('mixed_delimiters') for quote in group):
            continue
        scene = group[0]['scene']
        row = sequence.row(position, scene, len(group))
        if not row or row.before.strip():
            continue
        if len(group) == 2:
            witness = named_breakthrough_exclamation(sequence, position, scene, row)
        else:
            witness = (named_success_reaction(sequence, position, scene, row)
                       or announced_completion(sequence, position, scene, row))
        if not witness:
            continue
        name, pronoun, blocks = witness
        names = sequence.names(scene)
        owners = addressed_owners(name, names)
        if len(owners) != 1:
            continue
        owner, = owners
        if (not compatible(sequence.roles[owner], pronoun)
                or any(vocative(row.words(index), names) == owner for index in range(len(group)))):
            continue
        yield assignments(owner, row), verified_parts(blocks), set()


CHOKES_OFF = re.compile(r'(?P<actor>He|She) choked off\.[ \t]*')
FALTERING_EXCLAMATION = re.compile(r'(?:Oh|Ah)(?:…|\.{3}|[.!])', re.I)
NARROWS_EYES = re.compile(r'(?P<possessive>His|Her) eyes narrowed(?: (?:just )?(?:a tad|a little))?\.[ \t]*')
REPEATS_BEING_CAUGHT_OFF_GUARD = re.compile(
    r"I (?:do not|don[’\x27]t) like (?:being )?caught off guard[.!]", re.I)
RECALLS_CATCHING_OFF_GUARD = re.compile(r"\byou caught me off guard\b", re.I)
ASKS_ABOUT_MOTIVE = re.compile(
    rf"When (?P<listener>{NAME}) asked why (?:he|she)[’\x27]d done that, "
    rf"(?P<name>{NAME}) (?:frowned|scowled)\.[ \t]*")
HESITATES_AND_SNORTS = re.compile(rf"(?:Then )?(?P<name>{NAME}) hesitated\.[ \t]+Snorted\.[ \t]*")
DEPARTS_AFTER_SPEAKING = re.compile(rf"[ \t]+(?P<name>{NAME}) left\.[ \t]*")
PARTING_COMPLAINT = re.compile(r"You(?:[’\x27]re| are) such a pain to (?:fight|train with), ", re.I)


def resumes_after_choking_off(sequence, position, scene, row):
    action = CHOKES_OFF.fullmatch(row.before)
    if not action or not FALTERING_EXCLAMATION.fullmatch(row.words()):
        return
    from .dialogue_lessons import explicit_owner

    previous = sequence.row(position - 1, scene, 2)
    owner = explicit_owner(previous)
    if (owner and previous.words().endswith(('—', '–', '--'))
            and not previous.after.strip()
            and compatible(sequence.roles[owner], action['actor'].casefold())
            and (proof := sequence.proof(position - 1, position, scene, {owner}))):
        yield assignments(owner, row), proof, ()


def repeats_a_sparring_complaint(sequence, position, scene, row):
    reaction = NARROWS_EYES.fullmatch(row.before)
    if not reaction or not REPEATS_BEING_CAUGHT_OFF_GUARD.fullmatch(row.words()):
        return
    from .dialogue_lessons import explicit_owner

    introduction = sequence.row(position - 2, scene, 2)
    explanation = sequence.row(position - 1, scene, 2)
    owner = explicit_owner(introduction)
    if not owner or not explanation or not RECALLS_CATCHING_OFF_GUARD.search(explanation.words()):
        return
    question = ASKS_ABOUT_MOTIVE.fullmatch(explanation.before)
    report = REPORT.fullmatch(gap(explanation))
    if not question or not report:
        return
    pronoun = report['actor'].casefold()
    if reaction['possessive'].casefold() != POSSESSIVE_BY_ACTOR.get(pronoun):
        return
    short_name = normalize_name(question['name'])
    full_name = normalize_name(sequence.roles[owner]['label'])
    names = sequence.names(scene)
    reported = addressed_owners(question['name'], names)
    listener = addressed_owners(question['listener'], names)
    if (len(reported) == 1 and len(listener) == 1 and owner not in listener and not reported & listener
            and (reported == {owner} or full_name.endswith(' ' + short_name))
            and compatible(sequence.roles[owner], pronoun)
            and (proof := sequence.proof(position - 2, position, scene, {owner, *reported, *listener}))):
        yield assignments(owner, row), proof, ()


def snorts_before_leaving(sequence, position, scene, row):
    start = HESITATES_AND_SNORTS.fullmatch(row.before)
    finish = DEPARTS_AFTER_SPEAKING.fullmatch(row.after)
    if not start or not finish or start['name'] != finish['name'] or not PARTING_COMPLAINT.match(row.words()):
        return
    names = sequence.names(scene)
    owners = addressed_owners(start['name'], names)
    listener = vocative(row.words(), names)
    if (len(owners) == 1 and listener and listener not in owners
            and (proof := sequence.proof(position, position, scene, {*owners, listener}))):
        yield assignments(next(iter(owners)), row), proof, ()


REPEATED_BLOCK = re.compile(
    r'(?P<leaver>He|She) made to step around (?P<other>him|her) again, '
    r'and (?P<blocker>he|she) got in (?P<possessive>his|her) way again\.[ \t]*')
BLOCKS_FIRST = re.compile(
    r'\b(?P<leaver>He|She) tried stepping past (?P<other>him|her)\.[ \t]+'
    r'(?P<blocker>He|She) blocked (?P<object>him|her)\.[ \t]*$')
REPEATED_HALT = re.compile(r'I said,[ \t]*(?:wait|stop|hold on)[.!]',re.I)
FOLLOWTHROUGH_REPORT = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:said|asked|replied|answered|snarled|insisted)\.[ \t]*',re.I)


def witnessed_blocked_departure(sequence):
    """A repeated physical interception identifies the speaker who stops a departure."""
    for pos,group in sequence.turns.items():
        scene=group[0]['scene']
        row=sequence.row(pos,scene,1)
        if (not row or row.after.strip() or not REPEATED_HALT.fullmatch(row.words())
                or not (again:=REPEATED_BLOCK.fullmatch(row.before))):
            continue
        leaver,blocker=again['leaver'].casefold(),again['blocker'].casefold()
        if (leaver==blocker or again['other']!={'he':'him','she':'her'}[blocker]
                or again['possessive']!={'he':'his','she':'her'}[leaver]):
            continue
        first=pos
        while first and sequence.scenes.get(sequence.blocks[first-1].id)==scene:
            first-=1
        moves=[]
        for earlier in range(max(first,pos-6),pos):
            beat=sequence.row(earlier,scene,1)
            if (not beat or not (move:=BLOCKS_FIRST.search(beat.after))
                    or move['leaver'].casefold()!=leaver or move['blocker'].casefold()!=blocker
                    or move['other']!=again['other'] or move['object']!={'he':'him','she':'her'}[leaver]
                    or beat.quotes[0].get('basis')!='explicit_reporting_clause'):
                continue
            if owner:=sequence.owner(beat):
                moves.append((earlier,owner))
        if not moves:
            continue
        movement,departing=moves[-1]
        anchors=[]
        for earlier in range(first,movement):
            quotes=sequence.turns.get(earlier,())
            anchor=sequence.row(earlier,scene,len(quotes)) if len(quotes) in (1,2) else None
            if not anchor:
                continue
            report=anchor.after if len(quotes)==1 else anchor.text[anchor.parts[0]['end']:anchor.parts[1]['start']]
            tag=FOLLOWTHROUGH_REPORT.fullmatch(report)
            owner=sequence.owner(anchor)
            trusted=any(q.get('basis')=='explicit_reporting_clause' for q in quotes)
            if not trusted and not anchor.before.strip() and all(q.get('basis')=='contextual_speaker' for q in quotes):
                prior=sequence.row(earlier-1,scene,1)
                trusted=bool(prior and sequence.owner(prior)==owner
                             and prior.quotes[0].get('basis')=='explicit_reporting_clause')
            if trusted and tag and tag['actor'].casefold()==blocker and owner and owner!=departing:
                anchors.append((earlier,owner))
        if len({owner for _,owner in anchors})!=1:
            continue
        beginning,stopping=anchors[0]
        actors={departing,stopping}
        confirmed={q['speaker'] for quotes in sequence.turns.values() for q in quotes
                   if q['scene']==scene and sequence.order[q['parts'][0]['block']]<=pos
                   and q.get('basis')=='explicit_reporting_clause' and q.get('speaker')}
        if confirmed!=actors:
            continue
        if proof:=sequence.proof(max(first,beginning-1),pos,scene,actors):
            yield row.quotes[0],stopping,proof


def witnessed_dialogue_followthrough(sequence):
    for position, group in sequence.turns.items():
        scene = group[0]['scene']
        if row := sequence.row(position, scene, 1):
            if not row.after.strip():
                yield from resumes_after_choking_off(sequence, position, scene, row)
                yield from repeats_a_sparring_complaint(sequence, position, scene, row)
            else:
                yield from snorts_before_leaving(sequence, position, scene, row)
