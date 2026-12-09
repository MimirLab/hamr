"""Source witnesses for speakers identified after a change of scene or viewpoint."""
import re

from .cast_sequence import REPORT, SourceSequence
from .core import digest
from .dialogue_analysis import ADVERBIAL_PRONOUN_RESTART, visible_source
from .dialogue_identity import PERSON_TOKEN, heading, person_name, scene_scope


PLACE = rf'{PERSON_TOKEN}(?:[ \t]+(?:(?:of|the|in|at|and|on)[ \t]+)*{PERSON_TOKEN}){{1,5}}'
ASKS_LOCATION = re.compile(
    rf'\b(?:[Dd]o (?:any of )?you know where|[Cc]an you tell me where) (?:the )?[‘\x27]?'
    rf'(?P<place>{PLACE})[’\x27]? is\?')
NEEDS_DIRECTIONS = re.compile(
    rf"\bI (?:need|want) (?:the )?directions to (?:the )?[‘\x27]?(?P<place>{PLACE})(?=[’\x27,.!?])")
INTRODUCES_ORIGIN = re.compile(r"\bI(?:(?: came| come| am)|['’]m) from\b",re.I)
PASSING_TRAVELER = re.compile(r"\bI(?: am|['’]m) (?:just )?(?:passing (?:by|through)|not from here|visiting)\b",re.I)
ANONYMOUS_VISITOR = {'the man','the woman','the stranger','the visitor','the traveler','the traveller'}
ANNOUNCES_PERFORMANCE = re.compile(
    r'\bI (?:am here to|will|shall|am going to) give (?:a|an) '
    r'(?P<form>address|demonstration|lecture|lesson|presentation|reading|recital|sermon|speech)\b',re.I)
RESUMES_PERFORMANCE = re.compile(r'(?:(?:So|Now),?[ \t]+)?Here is my (?P<form>[a-z]+)\b',re.I)
STAGE_PAUSE = re.compile(r'(?:He|She) paused\.[ \t]+[^.!?\n]{1,100}\.[ \t]*')
SOLE_PERFORMER = re.compile(r'(?:A single|One)\b[^.!?\n]{1,120}\b(?:stage|dais|platform|podium)\b',re.I)
NUMBERED_SECTION = re.compile(r'\d+\.[ \t]+[^.!?\r\n]{1,100}')
AUTHOR_CREDIT = re.compile(rf'(?:Primary )?Author:[ \t]+(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{1,2}})')
PROFILED_SELF_NAME = re.compile(rf'My name is (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{1,2}})\.')
SELF_INTRODUCTION_BOW = re.compile(
    r'[ \t]+(?P<actor>He|She) bowed(?: deeply)?(?:,? to (?:his|her) waist)?\.[ \t]*')
GROUP_INTRODUCTION = re.compile(r'\b(?:And )?[Tt]hese are my [^.!?"“”]{2,60}\.')
PROFILE_TITLE = re.compile(r'(?:Signature Title|Class):[ \t]+[^"“”\r\n]{1,100}')
INTRODUCTION_GESTURE = re.compile(
    r'(?P<actor>He|She) gestured to (?:the|his|her) (?P<group>men|women|people|guards|companions)'
    r' behind (?P<position>him|her)\b')
REPORTED_INTRODUCTION = re.compile(r'[ \t]+(?P<actor>he|she) said(?: [a-z]+ly)?\.[ \t]*',re.I)
REPORTER_LABEL = re.compile(rf'Reporter {PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,1}}')
REPORTER_PRONOUN = re.compile(r'\b(?:he|him|his|she|her)\b',re.I)
REPORTER_PAUSE = re.compile(
    r'(?:It took (?:him|her) a few seconds to find (?:his|her) next words\. '
    r'(?:His|Her) voice was (?:trembling|shaking)\.|(?:He|She) took a breath\.|Another long silence\.)')
REPORTER_BREATHING = re.compile(r'(?:His|Her) breathing grew heavier\.[ \t]*')
REPORTER_CHOKES = re.compile(r'[ \t]+(?:he|she) choked up\.[ \t]*')
RESUMING_PRONOUN = re.compile(r'[ \t]+(?P<actor>he|she) (?:said|asked|replied|answered) [a-z]+ly\.[ \t]*')
REFLECTS_ON_SPOKEN_INTENT = re.compile(
    rf'It said a lot about (?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) that '
    r'that was what (?P<possessive>his|her) mind (?:instantly|immediately) went to\.')
REPORTS_TO_LISTENER = re.compile(
    rf'(?P<speaker>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) told '
    rf'(?P<listener>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) about [^.!?"“”]{{2,105}}\.[ \t]+'
    r'(?P<actor>He|She) listened [^.!?"“”]{2,105}\.')
LISTENER_PREPARATION = re.compile(r'(?P<actor>He|She) was silent [^"“”\r\n]{8,155}\. Then[—–][ \t]*')
REPLY_BEWILDERMENT = re.compile(r'Something seemed to baffle (?P<object>him|her)\.[ \t]*')
RECORDING_CLOSED = re.compile(
    r'\b(?:the|this|that) (?:recording|projection|playback|lesson|broadcast|presentation) '
    r'(?:(?:had|finally|then) )?(?:ended|stopped|cut out|went silent|faded (?:out|away))\b',re.I)
INSTRUCTOR_PAUSE = re.compile(r'(?:He|She) (?:paused|took a breath)\.[ \t]*')
INSTRUCTOR_REACTION = re.compile(r'(?:His|Her) nostrils flared\.[ \t]*')
SELF_REFERENCED_RECORDING = re.compile(r'\bthis (?:[a-z]+ ){0,2}recording\b',re.I)
PLAYBACK_SKIP = re.compile(
    rf'(?P<viewer>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) skipped past (?:that|it)(?: too)?'
    r'(?: since (?:he|she|they) had it already)?\.[ \t]+Then[—–][ \t]*')
PERFORMS = re.compile(
    r'(?P<actor>He|She) (?:(?:breathed (?:out|in)|took a breath) and )?'
    r'(?:raised|held out|held up|opened) (?:his|her) (?P<gesture>hands|palms)\b')
TITLE = rf'[Tt]he {PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN})?'
PERFORMERS_HANDS = re.compile(rf"\b(?P<title>{TITLE})['’]s (?:hands|palms)\b")
CONTINUES_GESTURE = re.compile(
    rf'(?P<title>{TITLE})\b[^.!?\n]{{1,90}}\b(?:clapped|opened|spread|raised|lowered) '
    r'(?:his|her) (?:hands|palms)\b')
NAMED_SENSE = re.compile(rf'(?P<actor>{PERSON_TOKEN}) (?:heard|noticed|felt|saw)\b')
FOLLOW_UP_DIRECTIONS = re.compile(r'\babout (?:those|the) directions[—–…]',re.I)
PRIVATE_INTENT = re.compile(r'(?:And )?(?:he|she) would\b[^.!?\n]{2,100}\.[ \t]*(?:Just in case\.[ \t]*)?',re.I)
REASSURES_GROUP = re.compile(r"\bI(?:['’]ll| will) (?:let|tell|ask|warn|inform|notify)\b",re.I)
RECOGNIZES_ACCOUNT = re.compile(r"I['’]ve heard of (?:that|them)[.!]",re.I)
DESCRIPTOR_PUZZLEMENT = r'(?:looked|sounded|seemed) (?:baffled|surprised|puzzled|confused)\.'
RECOGNIZES_TITLE = re.compile(rf"You(?: are|['’]re) (?P<title>{TITLE})!",re.I)
POSSESSIVE_VOICE_REPORT = re.compile(
    r'[ \t]+(?:said|replied|answered|called) (?P<title>the [^.!?\n]{1,50})\.[ \t]+'
    r'(?:His|Her) voice (?:was|sounded) [^.!?\n]{1,70}\.[ \t]*')
PAUSES_TO_RESPOND = re.compile(
    r'(?:He|She) (?:raised an? (?:eye)?brow|nodded|tilted (?:his|her) head|smiled)\.')
TAKES_ACTION = re.compile(
    rf'(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}) '
    r'(?:raised|lifted|held up|extended) (?:an?|his|her) (?:arm|hand)\.')
PARENT_TITLES = {'dad':'father','father':'father','papa':'father',
                 'mom':'mother','mum':'mother','mother':'mother','mama':'mother'}
REMEMBERED_PARENT = re.compile(
    r'[ \t]*(?P<title>Dad|Father|Papa|Mom|Mum|Mother|Mama) had '
    r'(?:said|replied|answered|insisted|warned)[.!?](?:[ \t]+[^"“”\n]{1,70}[.!?])?[ \t]*',re.I)
CHILD_RECALLS_REQUEST = re.compile(
    r'[ \t]+had (?:offered|asked|wanted|hoped|begged|tried|proposed|promised)\b',re.I)
REFUSED_REQUEST = re.compile(
    r'[ \t]+(?:never let|never allowed|wouldn[’\x27]t let|refused to let) (?:him|her|them)\b',re.I)
PARENT_REACTS = re.compile(
    r'\b(?:his|her) (?:(?:[a-z-]+, )[ \t]*)?(?:shaking|trembling|shuddering) (?P<kind>father|mother)\.[ \t]*',re.I)
SHAKES = re.compile(r'\b(?:trembl\w*|shudder\w*|shook|shaking)\b',re.I)


def verified_parts(blocks):
    return [{'block':b.id,'start':0,'end':len(b.source),'visible_sha256':digest(visible_source(b).encode())}
            for b in blocks]


def reporter_monologues(sequence,reports):
    """Continue a named reporter through explicitly narrated breath and pauses."""
    def pronouns(prose):
        return {'he' if word.casefold() in ('he','him','his') else 'she'
                for word in REPORTER_PRONOUN.findall(prose)}

    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if not sequence.row(pos,scene,len(group)):
            continue
        owners = {sequence.speaker(q) for q in group if (tag:=reports.get(q['id']))
                  and tag.get('basis')=='explicit_reporting_clause' and REPORTER_LABEL.fullmatch(tag['actor'])}
        if len(owners)!=1 or not (owner:=next(iter(owners))) or any(
                sequence.speaker(q) not in (None,owner) for q in group):
            continue
        had_pause = False
        subjects = set()
        for index in range(pos+1,min(pos+9,len(sequence.blocks))):
            block = sequence.blocks[index]
            if sequence.scenes[block.id]!=scene or not (source:=sequence.text(index)):
                break
            if REPORTER_PAUSE.fullmatch(source) and not sequence.turns.get(index):
                subjects.update(pronouns(source))
                if len(subjects)>1:
                    break
                had_pause = True
                continue
            row = sequence.row(index,scene,1)
            if (not row or len(row.words())<40 or sequence.speaker(row.quotes[0]) not in (None,owner)
                    or row.before.strip() and not REPORTER_BREATHING.fullmatch(row.before)
                    or row.after.strip() and not REPORTER_CHOKES.fullmatch(row.after)
                    or not (had_pause or row.before.strip())):
                break
            subjects.update(pronouns(row.before),pronouns(row.after))
            if len(subjects)!=1:
                break
            fragment = row.quotes[0]
            if fragment['speaker'] is None:
                yield [(fragment,owner)],verified_parts(sequence.blocks[pos:index+1]),set()
            had_pause = False


def witnessed_pronoun_restarts(sequence):
    """Identify a repaired pronoun report through its printed listener or reflection."""
    from .dialogue_context import compatible

    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        row = sequence.row(pos,scene,2)
        if not row or pos<2 or row.after.strip() or not group[0]['mixed_delimiters']:
            continue
        first,last = row.parts
        if not ADVERBIAL_PRONOUN_RESTART.match(row.text,first['end']):
            continue
        tag = RESUMING_PRONOUN.fullmatch(row.text,first['end'],last['start'])
        if not tag:
            continue
        names = sequence.names(scene)
        pronoun = tag['actor']
        after = sequence.text(pos+1)
        prior = sequence.text(pos-1)
        if (after and (reflection:=REFLECTS_ON_SPOKEN_INTENT.fullmatch(after))
                and reflection['possessive']==('his' if pronoun=='he' else 'her')
                and re.match(rf'{pronoun}\b',row.before,re.I)
                and (owner:=names.get(reflection['actor']))
                and any(speaker==owner for _,_,speaker in sequence.subjects(pos-1,scene))
                and all(sequence.scenes[sequence.blocks[i].id]==scene for i in (pos-1,pos+1))
                and compatible(sequence.roles[owner],pronoun)):
            yield [(q,owner) for q in group],verified_parts(sequence.blocks[pos-1:pos+2]),set()
            continue
        setup = sequence.text(pos-2)
        if (row.before.strip() or not (setup and prior)
                or not (listeners:=REPORTS_TO_LISTENER.fullmatch(setup))
                or not (preparing:=LISTENER_PREPARATION.fullmatch(prior))
                or any(m['actor'].casefold()!=pronoun for m in (listeners,preparing))
                or not (owner:=names.get(listeners['listener']))
                or names.get(listeners['speaker'])==owner
                or any(speaker!=owner for _,_,speaker in sequence.subjects(pos-1,scene))
                or not compatible(sequence.roles[owner],pronoun)):
            continue
        question = sequence.row(pos+1,scene,1)
        if (not question or question.after.strip() or '?' not in question.words()
                or not re.search(r'\byou\b',question.words(),re.I)
                or not (reaction:=REPLY_BEWILDERMENT.fullmatch(question.before))
                or reaction['object']!=('him' if pronoun=='he' else 'her')):
            continue
        blocks = sequence.blocks[pos-2:pos+2]
        if any(sequence.scenes[block.id]!=scene for block in blocks):
            continue
        yield [(q,owner) for q in (*group,*question.quotes)],verified_parts(blocks),set()


def profiled_self_introductions(sequence, reports):
    """Follow an identified arrival through a greeting and a formal introduction."""
    from .cast_displays import ESSENCE_LEVEL_ROW
    from .dialogue_context import compatible

    blocks = sequence.blocks
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        row = sequence.row(pos,scene,2)
        if (not row or row.before.strip() or row.after.strip()
                or not (self_name:=PROFILED_SELF_NAME.fullmatch(row.words(0)))
                or not GROUP_INTRODUCTION.search(row.words())):
            continue
        chosen = self_name['name']
        first_name = chosen.split()[0]
        names = sequence.names(scene)
        if (not (owner:=names.get(first_name)) or scene_scope(sequence.roles[owner]) is not None
                or any(label.startswith(first_name+' ') and label!=chosen and who!=owner
                       for label,who in names.items())):
            continue
        left,right = row.parts
        bow = SELF_INTRODUCTION_BOW.fullmatch(row.text,left['end'],right['start'])
        if not bow or not compatible(sequence.roles[owner],pronoun:=bow['actor'].casefold()):
            continue
        profile = next((index for index in range(max(0,pos-10),pos-3)
                        if sequence.text(index)==chosen
                        and ESSENCE_LEVEL_ROW.fullmatch(sequence.text(index+1) or '')
                        and PROFILE_TITLE.fullmatch(sequence.text(index+2) or '')
                        and all(sequence.scenes[block.id]==scene and not sequence.positions[block.id]
                                for block in blocks[index:index+3])),None)
        if profile is None or not any(start==0 and who==owner for start,_,who in sequence.subjects(profile+3,scene)):
            continue
        proof = verified_parts([*blocks[profile:profile+4],blocks[pos]])
        yield [(fragment,owner) for fragment in row.quotes],proof,set()

        greeting = sequence.row(pos-2,scene,2)
        if (greeting and not greeting.after.strip() and greeting.words(0).endswith(',')
                and (addressed:=person_name(greeting.words(0).removesuffix(',')))
                and addressed.split()[0]!=first_name and names.get(addressed)!=owner
                and {who for start,_,who in sequence.subjects(pos-2,scene)
                     if start<len(greeting.before)}=={owner}):
            head,tail = greeting.parts
            tag = REPORTED_INTRODUCTION.fullmatch(greeting.text,head['end'],tail['start'])
            between = sequence.text(pos-1)
            if tag and tag['actor'].casefold()==pronoun and between and not sequence.turns.get(pos-1):
                yield [(fragment,owner) for fragment in greeting.quotes],[
                    *proof,*verified_parts(blocks[pos-2:pos])],set()

        following = sequence.row(pos+3,scene,1)
        motion = sequence.text(pos+1)
        aside = sequence.text(pos+2)
        later = sequence.turns.get(pos+5,())
        if (following and not (following.before.strip() or following.after.strip()) and motion and aside
                and (gesture:=INTRODUCTION_GESTURE.match(motion)) and gesture['actor'].casefold()==pronoun
                and gesture['position']==('him' if pronoun=='he' else 'her')
                and not any(sequence.turns.get(index) for index in (pos+1,pos+2,pos+4))
                and re.match(rf"I(?:['’]ve| have) known (?:each|all) of these {gesture['group']}\b",following.words())
                and any(q['scene']==scene and (tag:=reports.get(q['id'])) and tag['actor']==first_name
                        and tag['basis']=='explicit_reporting_clause' for q in later)):
            yield [(following.quotes[0],owner)],[
                *proof,*verified_parts(blocks[pos+1:pos+6])],set()


def recorded_lesson_boundaries(blocks):
    """Keep bare titles inside a credited recording when the source closes it."""
    active = None
    previous_chapter = None
    for index,block in enumerate(blocks):
        chapter = block.locator.get('chapter_id') or block.chapter
        if chapter!=previous_chapter:
            active = None
        previous_chapter = chapter
        if block.role!='body' or block.issue:
            continue
        text = visible_source(block).strip()
        if AUTHOR_CREDIT.fullmatch(text):
            active = index
        elif active is not None and index-active<=80 and RECORDING_CLOSED.match(text):
            yield block.id
            active = None


def credited_continuation(sequence, pos, scene, recorded_actors, report):
    """Keep the established voice after a stage direction or a playback skip."""
    row = sequence.row(pos,scene,1)
    if not row or row.after.strip() or sequence.speaker(row.quotes[0]) or report(row.quotes[0]):
        return None
    preceding = sequence.turns.get(pos-1,())
    earlier_speakers = {tag['actor'].casefold() for q in preceding if (tag:=report(q))}
    if not earlier_speakers or not earlier_speakers<=recorded_actors or not sequence.row(pos-1,scene,len(preceding)):
        return None
    if (INSTRUCTOR_PAUSE.fullmatch(row.before)
            or INSTRUCTOR_REACTION.fullmatch(row.before) and SELF_REFERENCED_RECORDING.search(row.words())):
        return row.quotes[0],sequence.blocks[pos-1:pos+1]
    if (not (skip:=PLAYBACK_SKIP.fullmatch(row.before)) or skip['viewer'].casefold() in recorded_actors
            or skip['viewer'] not in sequence.names(scene)):
        return None
    for idx in (pos+1,pos+2):
        other = sequence.turns.get(idx,())
        if other:
            reports = {tag['actor'].casefold() for q in other if (tag:=report(q))}
            following = sequence.row(idx,scene,len(other))
            if following and not RECORDING_CLOSED.search(following.before) and reports and reports<=recorded_actors:
                return row.quotes[0],sequence.blocks[pos-1:idx+1]
            return None
        if (not (reaction:=sequence.text(idx)) or len(reaction)>35 or RECORDING_CLOSED.search(reaction)
                or sequence.scenes[sequence.blocks[idx].id]!=scene):
            return None
    return None


def credited_speaker_handoffs(sequence, reports, *, continuations=False):
    """Follow a printed author who identifies himself in an illustrated or recorded lesson."""
    def explicit(fragment):
        report = reports.get(fragment['id'])
        return (report if report and report['basis']=='explicit_reporting_clause'
                and not report.get('voice_source') else None)

    def named_owner(index, scene, introduction, name):
        group = sequence.turns.get(index,())
        if not group or group[0]['scene'] not in (scene,scene+1):
            return None
        row = sequence.row(index,group[0]['scene'],len(group))
        if row and any(introduction.search(row.words(part)) for part in range(len(group))):
            owners = {sequence.speaker(q) for q in group if (tag:=explicit(q)) and tag['actor']==name}
            if len(owners)==1:
                return next(iter(owners))
        return None

    blocks = sequence.blocks
    for credit_index,credit in enumerate(blocks):
        if (not (match:=AUTHOR_CREDIT.fullmatch(credit.source)) or not sequence.text(credit_index)
                or sequence.positions[credit.id]):
            continue
        name = person_name(match['name'])
        if not name:
            continue
        scene = sequence.scenes[credit.id]
        introduction = re.compile(rf'(?<!\w)I, {re.escape(name)},[ \t]+[a-z]')
        title = 'the '+name.split()[0]
        reminder = re.compile(rf'\b(?:this|that) (?:man|woman|person) was {re.escape(title)}\b')
        end = next((pos for pos in range(credit_index+1,min(credit_index+80,len(blocks)))
                    if (source:=sequence.text(pos)) and
                    (RECORDING_CLOSED.match(source) or AUTHOR_CREDIT.fullmatch(source))),len(blocks))
        for index in range(credit_index+2,min(credit_index+25,end)):
            if sequence.scenes[blocks[index].id]!=scene:
                break
            row = sequence.row(index,scene,1)
            earlier = sequence.turns.get(index-1,())
            if not (row and not (row.before.strip() or row.after.strip())
                    and introduction.search(row.words()) and not explicit(row.quotes[0])
                    and earlier and (lead:=explicit(earlier[0])) and lead['actor'].startswith('the ')
                    and sequence.row(index-1,scene,len(earlier))
                    and (descriptor:=sequence.speaker(earlier[0]))
                    and scene_scope(sequence.roles[descriptor])==scene):
                continue
            restatement = re.compile(rf'(?<!\w)I, {re.escape(name)}(?:, [a-z]|\.(?:\s|$))')
            confirmation = next(((pos,owner) for pos in range(index+1,min(index+14,end))
                                 if (owner:=named_owner(pos,scene,restatement,name))),None)
            if confirmation is None:
                continue
            proof_index,owner = confirmation
            if scene_scope(sequence.roles[owner]) is not None:
                continue
            opening = [q for pos in range(credit_index+1,index) for q in sequence.turns.get(pos,())]
            if any((tag:=explicit(q)) and tag['actor']!=lead['actor'] for q in opening):
                continue
            alternate = re.compile(
                rf'\b(?:another|the (?:other|new|next)) {re.escape(lead["actor"][4:])}\b',re.I)
            if any(alternate.search(sequence.text(pos) or '') for pos in range(credit_index+1,index)):
                continue
            shared_proof = [credit,blocks[index-1],blocks[index],blocks[proof_index]]
            for fragment in (*opening,row.quotes[0]):
                pos = sequence.order[fragment['parts'][0]['block']]
                pair = sequence.row(pos,scene,2)
                voice_aside = (pair and fragment is pair.quotes[1] and not pair.after.strip()
                               and sequence.speaker(pair.quotes[0])==descriptor
                               and POSSESSIVE_VOICE_REPORT.fullmatch(pair.text,pair.parts[0]['end'],pair.parts[1]['start']))
                if fragment is row.quotes[0] or sequence.speaker(fragment)==descriptor or voice_aside:
                    yield [(fragment,owner)],verified_parts(
                        {b.id:b for b in (*shared_proof,blocks[pos])}.values()),{fragment['id']}

            # The title belongs to this recording only. A title in a later
            # scene needs the full, independently reported self-identification.
            short = title.casefold()
            actors = {short,name.casefold()}
            rival = re.compile(rf'\b(?:another|the (?:other|new|next|former)) {re.escape(title[4:])}\b',re.I)
            continued_report = re.compile(
                rf' [ \t]*(?:said|snapped|proclaimed) {re.escape(title)}'
                r'(?:, (?:nostrils flaring|(?:frowning|nodding|smiling)(?: [a-z]+ly)?))?\.[ \t]*',re.I)
            for scope,first,last in ((scene,index+2,proof_index),
                                    (sequence.scenes[blocks[proof_index].id],proof_index+1,
                                     min(proof_index+40,end))):
                if first<proof_index and not reminder.search(sequence.text(index+1) or ''):
                    continue
                for pos in range(first,last):
                    block = blocks[pos]
                    if sequence.scenes[block.id]!=scope or not (prose:=sequence.text(pos)):
                        break
                    group = sequence.turns.get(pos,())
                    if any((tag:=explicit(q)) and tag['actor'].casefold() not in actors
                           for q in group):
                        break
                    if rival.search(prose):
                        break
                    current = {sequence.speaker(q) for q in group
                               if (tag:=explicit(q)) and tag['actor'].casefold()==short}
                    if len(current)>1:
                        continue
                    old = next(iter(current),None)
                    pair = sequence.row(pos,scope,2)
                    continuous = (pair and not pair.after.strip() and continued_report.fullmatch(
                        pair.text,pair.parts[0]['end'],pair.parts[1]['start']))
                    witnesses = [*shared_proof,block]
                    if pos<proof_index:
                        witnesses.append(blocks[index+1])
                    if continuations and (resumption:=credited_continuation(sequence,pos,scope,actors,explicit)):
                        fragment,proof = resumption
                        yield [(fragment,owner)],verified_parts(
                            {b.id:b for b in (*witnesses,*proof)}.values()),set()
                    for fragment in group:
                        speaker = sequence.speaker(fragment)
                        if speaker!=owner and (old and speaker==old or continuous and speaker is None):
                            yield [(fragment,owner)],verified_parts(
                                {b.id:b for b in witnesses}.values()),{fragment['id']}
            break


def destination_words(place):
    return tuple(word for word in place.casefold().split() if word!='the')


def visitors_traveling_to_same_place(sequence):
    """Reconcile a scoped visitor with the named person who still needs the same directions."""
    requests = []
    for pos,group in sequence.turns.items():
        row = sequence.row(pos,group[0]['scene'],len(group))
        if not row:
            continue
        for index,quote in enumerate(row.quotes):
            who = sequence.speaker(quote)
            words = row.words(index)
            if (who in sequence.roles and quote.get('basis')=='explicit_reporting_clause'
                    and scene_scope(sequence.roles[who]) is None and PASSING_TRAVELER.search(words)
                    and (match:=NEEDS_DIRECTIONS.search(words))):
                requests.append((pos,who,destination_words(match['place'])))
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        row = sequence.row(pos,scene,2)
        if not row or row.before.strip() or row.after.strip() or not INTRODUCES_ORIGIN.search(row.words(0)):
            continue
        visitor = sequence.speaker(row.quotes[0])
        role = sequence.roles.get(visitor,{})
        if (role.get('scope_scene')!=scene or role['label'].casefold() not in ANONYMOUS_VISITOR
                or row.quotes[0].get('basis')!='explicit_reporting_clause'
                or sequence.speaker(row.quotes[1])!=visitor
                or not (earlier:=ASKS_LOCATION.search(row.words())) or len(earlier['place'].split())<3):
            continue
        matches = [(i,who) for i,who,place in requests if 0<i-pos<=64 and place==destination_words(earlier['place'])
                   and sequence.scenes[sequence.blocks[i].id]==scene+1]
        if len(matches)==1:
            index,named = matches[0]
            boundary = next((block for block in sequence.blocks[pos+1:index+1]
                             if sequence.scenes[block.id]!=scene),None)
            if boundary and not boundary.issue and (boundary.role=='scene_break'
                    or re.fullmatch(r'(?:\*\s*){3,}',boundary.source.strip())):
                proof = verified_parts([sequence.blocks[pos],boundary,sequence.blocks[index]])
                yield visitor,named,scene,proof


def demonstrated_performance(sequence,pos,scene):
    first = sequence.row(pos,scene,1)
    second = sequence.row(pos+1,scene,1)
    if (not first or not second or first.after.strip() or second.after.strip()
            or not SOLE_PERFORMER.match(sequence.text(pos-2) or '')
            or sequence.turns.get(pos-2) or sequence.turns.get(pos-1)
            or not re.fullmatch(r'(?:Then )?(?:he|she) said,[ \t]*',first.before,re.I)
            or not STAGE_PAUSE.fullmatch(second.before)
            or not (start:=ANNOUNCES_PERFORMANCE.search(first.words()))
            or not (resume:=RESUMES_PERFORMANCE.match(second.words()))
            or start['form'].casefold()!=resume['form'].casefold()):
        return
    action = sequence.text(pos+2) or ''
    if not PERFORMS.match(action):
        return
    blocks = sequence.blocks
    index = pos+3
    if index<len(blocks) and not blocks[index].issue and (blocks[index].role=='heading' or heading(blocks[index])[0] or (
            sequence.scenes[blocks[index].id]==scene+1 and NUMBERED_SECTION.fullmatch(blocks[index].source))):
        index += 1
    hands,confirmation = sequence.text(index),sequence.text(index+1)
    if (not hands or not confirmation or not (first_title:=PERFORMERS_HANDS.search(hands))
            or not (confirmed:=CONTINUES_GESTURE.match(confirmation))
            or first_title['title'].casefold()!=confirmed['title'].casefold()):
        return
    owners = {role for role,data in sequence.roles.items()
              if data['label'].casefold()==confirmed['title'].casefold()}
    if len(owners)==1:
        owner, = owners
        yield [(first.quotes[0],owner),(second.quotes[0],owner)],verified_parts(blocks[pos-2:index+2]),set()


def interrupted_travel_question(sequence,pos,scene,visitor):
    first = sequence.row(pos,scene,2)
    second = sequence.row(pos+1,scene,1)
    interloper = sequence.row(pos+2,scene,2)
    sensory = NAMED_SENSE.match(sequence.text(pos+3) or '')
    if (not first or not second or not interloper or not sensory or first.before.strip() or first.after.strip()
            or second.after.strip() or not PRIVATE_INTENT.fullmatch(second.before)
            or not REASSURES_GROUP.search(first.words()) or not FOLLOW_UP_DIRECTIONS.search(second.words())
            or not re.match(r'Just then, (?:a|an) [a-z-]+ (?:burst|ran|rushed|came)\b',interloper.before)
            or sequence.names(scene).get(sensory['actor'])!=visitor):
        return
    initial,continuation = first.parts
    if REPORT.fullmatch(first.text,initial['end'],continuation['start']):
        yield [(q,visitor) for q in (*first.quotes,*second.quotes)],verified_parts(sequence.blocks[pos:pos+4]),set()


def visitor_recognizes_subject(sequence,pos,scene,visitor,form):
    opening = sequence.row(pos-2,scene,1)
    explanation = sequence.row(pos-1,scene,2)
    response = sequence.row(pos,scene,1)
    continuation = sequence.row(pos+1,scene,1)
    if (not opening or not explanation or not response or not continuation or response.before.strip()
            or response.after.strip() or not RECOGNIZES_ACCOUNT.match(response.words().lstrip('…. '))
            or not re.fullmatch(rf'[ \t]*{re.escape(form)} {DESCRIPTOR_PUZZLEMENT}[ \t]*',opening.after,re.I)
            or not opening.words().endswith('?') or not explanation.words().endswith('?')
            or not re.match(r'(?:They|He|She)\b',continuation.words())):
        return
    witness = explanation.quotes[0]
    instructor = sequence.speaker(witness)
    if (instructor and instructor!=visitor and witness.get('basis')=='explicit_reporting_clause'
            and (proof:=sequence.proof(pos-2,pos+1,scene,{instructor,visitor}))):
        yield [(response.quotes[0],visitor)],proof,set()


def recognized_title_speakers(sequence):
    """Resolve a shortened title for this exchange using the full title and the named continuation."""
    blocks = sequence.blocks
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        pair = sequence.row(pos,scene,2)
        reply = sequence.row(pos+2,scene,1)
        if (not pair or not reply or pair.before.strip() or pair.after.strip()
                or reply.before.strip() or reply.after.strip() or not reply.words().endswith('?')
                or not re.search(r'\byour\b',pair.words(),re.I)
                or not re.search(r'\bmine\?',reply.words(),re.I)
                or not PAUSES_TO_RESPOND.fullmatch(sequence.text(pos+1) or '')):
            continue
        first,second = pair.parts
        suffix = POSSESSIVE_VOICE_REPORT.fullmatch(pair.text,first['end'],second['start'])
        short = sequence.speaker(pair.quotes[0])
        if (not suffix or not short or pair.quotes[0].get('basis')!='explicit_reporting_clause'
                or scene_scope(sequence.roles[short])!=scene
                or sequence.roles[short]['label'].casefold()!=suffix['title'].casefold()):
            continue
        boundary = pos+3
        if (boundary>=len(blocks) or blocks[boundary].issue or sequence.scenes[blocks[boundary].id]!=scene+1
                or not (blocks[boundary].role=='heading' or heading(blocks[boundary])[0]
                        or NUMBERED_SECTION.fullmatch(blocks[boundary].source))):
            continue
        if not (action:=TAKES_ACTION.fullmatch(sequence.text(boundary+1) or '')):
            continue
        owner = sequence.names(scene+1).get(action['actor'])
        if not owner or owner==short or scene_scope(sequence.roles[owner]) is not None:
            continue
        confirmations = [index for index in range(boundary+2,min(boundary+6,len(blocks)))
                         if any(q['scene']==scene+1 and q.get('basis')=='explicit_reporting_clause'
                                and sequence.speaker(q)==owner for q in sequence.turns.get(index,()))]
        if not confirmations:
            continue
        aliases = {label.casefold() for label,speaker in sequence.names(scene).items()
                   if speaker==owner and label.casefold().endswith(' '+suffix['title'].casefold().removeprefix('the '))
                   and label.casefold()!=suffix['title'].casefold()}
        cues = []
        for index in range(max(0,pos-8),pos):
            candidates = sequence.turns.get(index,())
            earlier = sequence.row(index,scene,len(candidates)) if candidates else None
            if earlier and any((cue:=RECOGNIZES_TITLE.fullmatch(earlier.words(i)))
                               and cue['title'].casefold() in aliases
                               and sequence.speaker(quote) not in (short,owner)
                               for i,quote in enumerate(earlier.quotes)):
                cues.append(index)
        if len(cues)!=1:
            continue
        confirmed = confirmations[0]
        if any(sequence.text(i) is None for i in range(cues[0],confirmed+1) if i!=boundary):
            continue
        turns = (*pair.quotes,*reply.quotes)
        yield [(fragment,owner) for fragment in turns],verified_parts(blocks[cues[0]:confirmed+1]),{
            fragment['id'] for fragment in turns}


def remembered_parent_speakers(sequence):
    """Connect a child's recalled family tag to the parent named in the continuing story."""
    blocks = sequence.blocks
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        row = sequence.row(pos,scene,1)
        prior = sequence.text(pos-1)
        if (not row or not prior or row.before.strip() or not (report:=REMEMBERED_PARENT.fullmatch(row.after))
                or row.quotes[0].get('basis')!='explicit_reporting_clause'):
            continue
        title = report['title'].casefold()
        relative = sequence.roles.get(sequence.speaker(row.quotes[0]),{})
        if relative.get('label','').casefold()!=title:
            continue
        if not any(REFUSED_REQUEST.match(prior,ref.end())
                   for ref in re.finditer(rf'\b{title}\b',prior,re.I)):
            continue
        children = {who for _,end,who in sequence.subjects(pos-1,scene) if CHILD_RECALLS_REQUEST.match(prior,end)}
        if len(children)!=1:
            continue
        child, = children
        identified = {}
        for index in range(pos+1,min(pos+129,len(blocks)-1)):
            later_scene = sequence.scenes[blocks[index].id]
            if not scene<=later_scene<=scene+3:
                break
            event = sequence.text(index)
            response = sequence.text(index+1)
            if (not event or not response or sequence.turns.get(index) or sequence.turns.get(index+1)
                    or any(sequence.scenes[blocks[i].id]!=later_scene for i in (index-1,index+1))
                    or not (reaction:=PARENT_REACTS.search(event))
                    or reaction['kind'].casefold()!=PARENT_TITLES[title] or not SHAKES.search(response)):
                continue
            participants = sequence.subjects(index,later_scene)
            if ({who for _,_,who in participants}!={child}
                    or event[:participants[0][0]].strip() not in ('','Then')):
                continue
            witnesses = {who for _,_,who in sequence.subjects(index-1,later_scene)}
            responders = {who for a,_,who in sequence.subjects(index+1,later_scene) if a==0}
            if len(responders)==1:
                parent, = responders
                if child!=parent and {child,parent}<=witnesses and scene_scope(sequence.roles[parent]) is None:
                    identified.setdefault(parent,index)
        if len(identified)==1:
            (parent,index), = identified.items()
            proof = verified_parts([*blocks[pos-1:pos+1],*blocks[index-1:index+2]])
            quote = row.quotes[0]
            yield [(quote,parent)],proof,{quote['id']}


def source_continuity(fragments, roles, blocks, order, scenes, visitors):
    sequence = SourceSequence(blocks,order,scenes,roles,fragments)
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        yield from demonstrated_performance(sequence,pos,scene)
        if scene-1 in visitors:
            yield from interrupted_travel_question(sequence,pos,scene,visitors[scene-1][0])
        if scene in visitors:
            yield from visitor_recognizes_subject(sequence,pos,scene,*visitors[scene])


OUTLINES_THE_LESSON = re.compile(
    r'\b(?:was|is) divided into (?:[a-z-]+|[0-9]+) (?:parts|layers|stages),$', re.I)
LESSON_OUTLINE_TAG = re.compile(
    rf'[ \t]+said (?P<full>the {PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}} (?P<title>{PERSON_TOKEN}))'
    r'(?: in a [a-z -]{2,40} voice)?\.[ \t]*')
FIRST_LESSON_PART = re.compile(r'The first (?:layer|part|stage),', re.I)
FIRST_LESSON_ITEM = re.compile(rf'Is (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,3}})[.!]')
SHORTENED_INSTRUCTOR_TAG = re.compile(
    rf'[ \t]+said (?P<short>the (?P<title>{PERSON_TOKEN})),[ \t]+saying the words like '
    r'a (?:drill instructor|teacher|lecturer)\.[ \t]*')


def witnessed_shortened_lesson_titles(sequence):
    """Carry the full printed title through the first step of the same lesson."""
    for pos, group in sequence.turns.items():
        scene = group[0]['scene']
        first_step = sequence.row(pos, scene, 2)
        if not first_step or first_step.before.strip() or first_step.after.strip():
            continue
        if not FIRST_LESSON_PART.fullmatch(first_step.words(0)):
            continue
        outline = sequence.row(pos - 1, scene, 2)
        item = FIRST_LESSON_ITEM.fullmatch(first_step.words(1))
        if (not outline or not item or not OUTLINES_THE_LESSON.search(outline.words(0))
                or not outline.words(1).startswith(item['name'] + '.')):
            continue
        start, following = outline.parts
        full = LESSON_OUTLINE_TAG.fullmatch(outline.text, start['end'], following['start'])
        start, following = first_step.parts
        short = SHORTENED_INSTRUCTOR_TAG.fullmatch(first_step.text, start['end'], following['start'])
        fragment = first_step.quotes[0]
        owner = sequence.speaker(outline.quotes[0])
        incumbent = sequence.speaker(fragment)
        if (full and short and full['title'] == short['title'] and owner and incumbent and owner != incumbent
                and sequence.roles[owner]['label'].casefold() == full['full'].casefold()
                and sequence.roles[incumbent]['label'].casefold() == short['short'].casefold()
                and outline.quotes[0].get('basis') == 'explicit_reporting_clause'
                and (proof := sequence.proof(pos - 1, pos, scene, {owner, incumbent}, narrated_transitions=True))):
            yield [(part, owner) for part in first_step.quotes], proof, {fragment['id']}
