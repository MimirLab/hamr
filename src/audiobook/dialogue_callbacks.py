"""Follow exchanges that explicitly refer back to an earlier utterance."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
import re

from .core import digest
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name
from .pdf_layout import adjacent_native_lines


REQUEST = re.compile(
    r"\b(?:will|would|can|could|won't|wouldn't|can't|couldn't)\s+you\s+([^?!]{1,220})\?",re.I)
REMINDER = re.compile(
    r"(?:don't you remember|do you remember)\s+(?:yesterday|last night|what you asked me)\?",re.I)
RECALL = re.compile(r"you asked me to\s+([^,;.!?]{1,220})(?=[,;.!?])",re.I)
ASSENT = re.compile(
    r"(?:^|[.!?]\s+)(?:however,\s+)?(?:have it your own way|as you wish|very well|all right)[.!]",re.I)
GESTURE = re.compile(r"\s+(?:stretching|nodding|sighing|smiling|yawning|shrugging)[a-z\s-]{0,95}\.\s*")
WORD = re.compile(r"[a-z]+(?:'[a-z]+)?")
POINT_OF_VIEW = frozenset(('you','your','we','us','our','just'))
WORD_FORMS = {'wishes':'wish','happened':'happen','wherever':'where'}
REPORT_LABEL_HEAD = re.compile(r'\b(?:said|asked|replied|answered) the$')
REPORT_LABEL_TAIL = re.compile(rf'{PERSON_TOKEN}(?=[,.;:])')
GIVEN_RESULT = re.compile(r"\byou(?:'ve| have) (?:had|received) your ([a-z-]{3,36})[.!]$",re.I)
RECALL_RESULT = re.compile(r"\band you(?:'ve| have) (?:got|received) it[.!]$",re.I)
REQUESTER_SURPRISE = re.compile(r"i (?:didn't|did not) know (?:it|that)[,.!]",re.I)
RECIPIENT_SURPRISE = re.compile(r"(?:oh,\s+)?(?:have|did) (?:we|i)\?",re.I)
FORGOTTEN = re.compile(r"(?:so[, ]+)?you(?:'ve| have) forgotten\?",re.I)
DIRECTIONS_QUESTION = re.compile(
    r"\b(?:where (?:is|are) [^.!?]{3,96}|where [^.!?]{3,92} (?:is|are)"
    r"|how (?:can|do) (?:i|we) get to [^.!?]{3,96})\?",re.I)
RESUMED_DIRECTIONS = re.compile(r"(?:^|[.!?]\s+)about those directions[—–-]+$",re.I)
RESUMED_THOUGHT = re.compile(
    r"\s*(?:and\s+)?(?P<pronoun>he|she|they)\s+(?:would|could|should|wondered|thought)\b",re.I)
INTERRUPTION = re.compile(
    r"\s*(?:just\s+)?then,?\s+(?:a|an|the)\s+(?:[a-z-]+\s+){1,4}"
    r"(?:burst|ran|rushed|stumbled|came|called|cried|shouted|broke)\b[^.!?\n]{0,120}[.!?]?\s*",re.I)
PERCEIVER = re.compile(
    rf"\s*(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})\s+"
    r"(?i:heard|saw|felt|noticed)\b")


@dataclass(frozen=True)
class Exchange:
    frame: str
    scene: int
    caller: str
    form: str
    words: tuple[str,...]
    evidence: list
    accepted: bool
    assent: tuple | None
    reply: str


def words(text):
    return tuple(WORD_FORMS.get(word,word) for word in WORD.findall(text.casefold().replace('’',"'"))
                 if word not in POINT_OF_VIEW)


def matches(original, recall):
    if original[:3]!=recall[:3] or original[-4:]!=recall[-4:]:
        return False
    remaining = iter(original[3:-4])
    return all(word in remaining for word in recall[3:-4])


def own_report(quote, reports):
    fragment = quote['fragment']
    report = reports.get(fragment['id'])
    if (report and fragment.get('basis')=='explicit_reporting_clause'
            and not report.get('voice_source') and not report.get('standalone_report')):
        return report
    return None


def wrapped_report_label(left, right):
    return (REPORT_LABEL_HEAD.search(left.source.rstrip()) and REPORT_LABEL_TAIL.match(right.source.lstrip())
            and adjacent_native_lines(left,right))


def adjacent_blocks(quotes, report, locations, order):
    from .dialogue_context import continues_native_paragraph

    sequence = dict.fromkeys(p['block'] for p in (
        *quotes[0]['fragment']['parts'],*report['reporting_parts'],*quotes[1]['fragment']['parts']))
    blocks = [block for block,_,_ in locations if block.id in sequence]
    # Tagged paragraphs prove paragraph membership. An untagged PDF may wrap
    # an open sentence; line alignment alone cannot start a new quoted turn.
    for left,right in zip(blocks,blocks[1:]):
        if order[right.id]!=order[left.id]+1:
            return False
        if continues_native_paragraph(left,right) or wrapped_report_label(left,right):
            continue
        if (left.locator.get('tagged_paragraph') is not None
                or not left.source.rstrip().endswith((',', '”', '"'))
                or not adjacent_native_lines(left,right) or right.source.lstrip()[:1] in '"“‘'):
            return False
    return True


def spoken(text, quote):
    return ' '.join(text[quote['start']+1:quote['end']-1].split()).replace('’',"'")


def attested_continuation(first, following, report, text, locations, order, *, gesture=None):
    original,continuation = first['fragment'],following['fragment']
    if (any(q['mixed_delimiters'] or q['continued'] or q.get('narrative_use') or 'spoken_form' in q
            for q in (original,continuation))
            or not first['end']<=report['reporting_start']<report['reporting_end']<=following['start']
            or text[first['start']]!=text[following['start']]):
        return False
    gap = text[report['reporting_end']:following['start']]
    return (not gap.strip() or gesture and gesture.fullmatch(gap)) and adjacent_blocks(
        (first,following),report,locations,order)


def source_parts(text, locations, *ranges):
    return [{'block':block.id,'start':max(start,a)-start,'end':min(end,b)-start,
             'sha256':digest(text[max(start,a):min(end,b)].encode())}
            for a,b in ranges for block,start,end in locations if start<b and a<end]


def resumed_direction_requests(scenes, reports, bindings, roles, block_order):
    """Link a scoped visitor when their interrupted request resumes in the same encounter."""
    from .character_review import descriptor_multiplicity
    from .dialogue_context import compatible
    from .dialogue_visits import narrative

    for earlier,later in pairwise(scenes):
        frame,prior,previous,locations = earlier
        next_frame,text,quotes,following = later
        if frame!=next_frame or len(quotes)<4:
            continue
        first,answer,pickup,interrupt = quotes[:4]
        scope = previous[0]['fragment']['scene']
        if pickup['fragment']['scene']!=scope+1 or not RESUMED_DIRECTIONS.search(spoken(text,pickup)):
            continue
        offers = [index for index,row in enumerate(previous) if DIRECTIONS_QUESTION.search(spoken(prior,row))]
        if len(offers)!=1 or offers[0]==0:
            continue
        index, = offers
        lead,question = previous[index-1:index+1]
        if not (anchor:=own_report(lead,reports)):
            continue
        descriptor = normalize_name(anchor['actor'])
        visitor = lead['fragment']['speaker']
        if (not descriptor.startswith('the ') or roles.get(visitor,{}).get('scope_scene')!=scope
                or bindings.get((descriptor,scope))!=visitor or question['fragment']['speaker']!=visitor
                or len({part['block'] for row in (lead,question) for part in row['fragment']['parts']})!=1
                or descriptor_multiplicity((descriptor,)).search(narrative(prior,previous,0,len(prior)))):
            continue
        report = reports.get(first['fragment']['id'])
        if (not report or report.get('voice_source') or reports.get(answer['fragment']['id'])
                or reports.get(pickup['fragment']['id'])
                or not first['end']<=report['reporting_start']<report['reporting_end']<=answer['start']
                or text[report['reporting_end']:answer['start']].strip()
                or any(row['fragment']['speaker'] is not None or row['fragment']['continued']
                       or row['fragment'].get('narrative_use') for row in (first,answer,pickup))):
            continue
        thought = RESUMED_THOUGHT.match(text[answer['end']:pickup['start']])
        entrance = INTERRUPTION.fullmatch(text[pickup['end']:interrupt['start']])
        if not (thought and thought['pronoun'].casefold()==report['actor'].casefold() and entrance):
            continue
        entered = next((i for i,(_,start,end) in enumerate(following)
                        if start<=interrupt['start']<end),None)
        if entered is None or entered+1>=len(following):
            continue
        interrupt_block,interrupt_start,interrupt_end = following[entered]
        named_block,start,end = following[entered+1]
        answer_block = answer['fragment']['parts'][-1]['block']
        pickup_block = pickup['fragment']['parts'][0]['block']
        if (block_order[named_block.id]!=block_order[interrupt_block.id]+1
                or block_order[pickup_block]!=block_order[answer_block]+1
                or pickup['end']>interrupt_start
                or not (named:=PERCEIVER.match(narrative(text,quotes,start,end)))):
            continue
        name = normalize_name(named['name'])
        owner = bindings.get((name,None))
        if (owner not in roles or not compatible(roles[owner],thought['pronoun'].casefold())
                or any(row['fragment']['speaker']==owner for row in previous)
                or interrupt['fragment']['speaker']==owner
                or len({part['block'] for row in (first,answer) for part in row['fragment']['parts']})!=1):
            continue
        evidence = [
            *source_parts(prior,locations,(lead['start'],question['end'])),
            *source_parts(text,following,(first['start'],pickup['end']),
                          (interrupt_start,interrupt_end),(start,start+named.end()))]
        yield name,descriptor,scope,evidence,(first['fragment'],answer['fragment'],pickup['fragment']),report


def exchanges(scenes, reports, bindings, roles, order):
    for frame,text,quotes,locations in scenes:
        if 'you' not in text.casefold():
            continue
        for first,answer,tail in zip(quotes,quotes[1:],quotes[2:]):
            if not (asking:=own_report(first,reports)) or not (answering:=own_report(answer,reports)):
                continue
            scene = answer['fragment']['scene']
            named = asking['actor'].casefold()
            caller = bindings.get((named,None)) or bindings.get((named,scene))
            if not person_name(roles.get(caller,{}).get('label','')):
                continue
            form = normalize_name(answering['actor'])
            if (not form.startswith('the ') or bindings.get((form,scene)) in (None,caller)
                    or caller!=bindings.get((normalize_name(roles[caller]['label']),None))
                    or len(text[first['end']:answer['start']])>220):
                continue
            line = spoken(text,answer)
            request = REQUEST.search(spoken(text,first))
            recall = RECALL.match(spoken(text,tail)) if REMINDER.fullmatch(line) else None
            assent = None
            if request:
                body = words(request[1])
                accepted = bool(ASSENT.search(line))
                next_answer = (not accepted and tail['fragment']['id'] not in reports
                               and tail['fragment']['speaker'] in (None,answer['fragment']['speaker'])
                               and ASSENT.search(spoken(text,tail))
                               and attested_continuation(answer,tail,answering,text,locations,order,gesture=GESTURE))
                accepted = accepted or bool(next_answer)
                if next_answer and tail['fragment']['speaker'] is None:
                    assent = tail['fragment'],answering
            elif (recall and tail['fragment']['speaker']==answer['fragment']['speaker']
                  and tail['fragment'].get('mention')==answer['fragment'].get('mention')
                  and attested_continuation(answer,tail,answering,text,locations,order)):
                body = words(recall[1])
                accepted = next_answer = True
            else:
                continue
            if len(body)<7:
                continue
            origin = (min(first['start'],asking['reporting_start']),
                      tail['end'] if next_answer else max(answer['end'],answering['reporting_end']))
            yield not request,Exchange(
                frame,scene,caller,form,body,source_parts(text,locations,origin),accepted,assent,
                answer['fragment']['id'])


def repeated_result(scene, original, recall, reports, bindings):
    """Use both sides of a single outcome exchange to recognize its returning speaker."""
    text,quotes,locations = scene[1:]
    index = next(i for i,quote in enumerate(quotes) if quote['fragment']['id']==recall.reply)
    if index<2 or index+4>=len(quotes):
        return []
    opening,caller,_,statement,surprise,question,closing = quotes[index-2:index+5]
    # Two directly printed reports surround the recollection. Both other
    # participants react to the result. Keep a separate or new speaker distinct.
    head,tail = (reports.get(row['fragment']['id']) for row in (opening,closing))
    hearer = own_report(surprise,reports)
    if (not head or not tail or not hearer
            or any(row.get('voice_source') or row['basis']!='explicit_reporting_clause' for row in (head,tail))
            or any(normalize_name(row['actor'])!=original.form for row in (head,tail))
            or head['scene']!=tail['scene']):
        return []
    role = bindings.get((original.form,recall.scene))
    if (not role or role in (recall.caller,surprise['fragment']['speaker'])
            or surprise['fragment']['speaker']!=question['fragment']['speaker']
            or surprise['fragment'].get('mention')!=question['fragment'].get('mention')):
        return []
    result = GIVEN_RESULT.search(spoken(text,opening))
    if (not result or not (label:=words(result[1])) or not set(label)<=set(recall.words)
            or not REQUESTER_SURPRISE.fullmatch(spoken(text,caller))
            or not RECALL_RESULT.search(spoken(text,statement))
            or not RECIPIENT_SURPRISE.fullmatch(spoken(text,surprise))
            or spoken(text,question).casefold()!='what is it?'
            or not FORGOTTEN.fullmatch(spoken(text,closing))):
        return []
    return source_parts(text,locations,
        (min(opening['start'],head['reporting_start']),max(opening['end'],head['reporting_end'])),
        (surprise['start'],max(closing['end'],tail['reporting_end'])))


def recalled_agreements(scenes, reports, bindings, roles, order, glosses, fixed, *, exported, link_outcome=False):
    """Require a unique prior request and an independent witness for different labels."""
    from .character_review import descriptor_multiplicity
    from .dialogue_titles import interaction
    from .dialogue_visits import narrative

    requests = defaultdict(list)
    by_scene = {scene[2][0]['fragment']['scene']:scene for scene in scenes}
    gloss_pairs = {frozenset(forms):parts for forms,parts in glosses.items() if len(parts)>=2}
    for is_recall,event in exchanges(scenes,reports,bindings,roles,order):
        if not is_recall:
            requests[event.caller,event.words[:3],event.words[-4:]].append(event)
            continue
        possible = [earlier for earlier in requests[event.caller,event.words[:3],event.words[-4:]]
                    if matches(earlier.words,event.words)]
        if len(possible)!=1:
            continue
        prior, = possible
        earlier = bindings[prior.form,prior.scene]
        later = bindings[event.form,event.scene]
        saved_label = exported.get(earlier,{})
        replayed_label = (saved_label and saved_label.keys()<={'id','label','voice','brief'}
                          and normalize_name(saved_label['label'])==prior.form
                          and roles[earlier].get('scope_scene')==prior.scene)
        if (not prior.accepted or prior.frame==event.frame or earlier==later
                or later in fixed or (earlier in fixed and not replayed_label)
                or any(roles[actor].get('scope_scene') is None for actor in (earlier,later))):
            continue
        forms = (prior.form,event.form)
        independent = gloss_pairs.get(frozenset(forms),{})
        if prior.form!=event.form and not independent:
            continue
        multiple = descriptor_multiplicity(forms)
        separate = False
        for scope in (prior.scene,event.scene):
            _,text,quotes,_ = by_scene[scope]
            prose = narrative(text,quotes,0,len(text))
            by_label = defaultdict(list)
            for quote in quotes:
                if report:=own_report(quote,reports):
                    by_label[normalize_name(report['actor'])].append(report)
            if multiple.search(prose) or prior.form!=event.form and interaction(text,*forms,by_label):
                separate = True
                break
        if not separate:
            yield prior,event,[*prior.evidence,*event.evidence,
                               *(part for parts in independent.values() for part in parts)],(
                repeated_result(by_scene[event.scene],prior,event,reports,bindings) if link_outcome else [])


def recognized_visits(scenes,reports,bindings,roles,work_frames,viewpoints):
    """Reconcile two named reports through a witnessed earlier arrival."""
    from .character_review import descriptor_multiplicity
    from .dialogue_context import IDENTIFIED_LISTENER, RECOGNITION
    from .dialogue_visits import narrative

    groups = {frame:index for index,group in enumerate(work_frames) for frame in group}

    def viewpoint(frame):
        return groups[frame],viewpoints.get(frame,{}).get('speaker')

    parsed = {}
    for frame,text,quotes,locations in scenes:
        scope = quotes[0]['fragment']['scene']
        narrator = viewpoint(frame)
        prose = narrative(text,quotes,0,len(text))
        owners = {}
        for quote in quotes:
            if report:=own_report(quote,reports):
                form = normalize_name(report['actor'])
                if bindings.get((form,scope))==quote['fragment']['speaker'] and (form,scope) in bindings:
                    owners.setdefault(form,report)
        parsed[scope] = (narrator,text,prose,locations,owners)
        previous = 0
        for quote in quotes:
            start,stop = quote['start'],quote['end']
            begin = previous
            previous = stop
            fragment = quote['fragment']
            if (fragment['speaker'] not in (None,'narrator',narrator[1]) or fragment.get('narrative_use')
                    or fragment['continued'] or fragment['mixed_delimiters']):
                continue
            recognized = IDENTIFIED_LISTENER.fullmatch(spoken(text,quote))
            if not (recognized and (noticed:=RECOGNITION.search(prose[begin:start]))):
                continue
            form = normalize_name(recognized['label'])
            event = recognized['event'].casefold().split()
            if form not in owners or not form.startswith('the ') or len(event)<4 or 'my' not in event:
                continue
            event_phrase = r'\s+'.join(map(re.escape,event))
            introduction = re.compile(r'\b(?:a|an)\s+[a-z][a-z-]*(?:\s+[a-z]+){0,3}\s+'
                                      +event_phrase+r'(?=[.!?;,])',re.I)
            earlier = [(scene,match) for scene,(speaker,_,prior,_,_) in parsed.items()
                       if scene<scope and speaker==narrator for match in introduction.finditer(prior)]
            if len(earlier)!=1:
                continue
            (arrival,meeting), = earlier
            _,prior_text,prior_prose,prior_locations,_ = parsed[arrival]
            multiple = descriptor_multiplicity((form,))
            if multiple.search(prior_prose) or multiple.search(prose):
                continue
            named = re.compile(r'\b'+r'\s+'.join(map(re.escape,form.split()))+r'\b',re.I)
            mentioned = list(named.finditer(prior_prose,meeting.end()))
            paragraphs = {block.id:m for m in mentioned for block,left,right in prior_locations
                          if left<=m.start()<m.end()<=right}
            earlier_reports = [scene for scene in (arrival,arrival+1) if scene<scope and scene in parsed
                               and parsed[scene][0]==narrator and form in parsed[scene][4]]
            if len(paragraphs)<2 or len(earlier_reports)!=1:
                continue
            earlier_scope, = earlier_reports
            if (not all(roles[bindings[form,scene]].get('scope_scene')==scene
                        for scene in (earlier_scope,scope))
                    or multiple.search(parsed[earlier_scope][2])):
                continue
            _,named_text,_,named_locations,named_owners = parsed[earlier_scope]
            old_report,new_report = named_owners[form],owners[form]
            witness = [
                *source_parts(prior_text,prior_locations,meeting.span(),
                              *(match.span() for match in list(paragraphs.values())[:2])),
                *source_parts(named_text,named_locations,old_report['scene_mention']),
                *source_parts(text,locations,(begin+noticed.start(),begin+noticed.end()),(start,stop),
                              new_report['scene_mention'])]
            yield form,arrival,earlier_scope,scope,witness,{
                'arrival':(meeting.end(),mentioned[0].start()),
                'recognition':(stop,new_report['quote'].start),
                'recognition_fragment':fragment['id'],
                'viewpoint':narrator[1] or 'narrator',
                'pronoun':'he' if noticed['object']=='him' else 'she'}
