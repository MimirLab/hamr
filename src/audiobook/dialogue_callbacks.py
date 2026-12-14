"""Follow a quoted agreement when the same named caller is reminded of it."""

from collections import defaultdict
from dataclasses import dataclass
import re

from .core import digest
from .dialogue_identity import PERSON_TOKEN, address, normalize_name, person_name
from .source_passages import adjacent_native_lines


REQUEST = re.compile(
    r"\b(?:will|would|can|could|won't|wouldn't|can't|couldn't)\s+you\s+([^?!]{1,220})\?",re.I)
REMINDER = re.compile(
    r"(?:don't you remember|do you remember)\s+(?:yesterday|last night|what you asked me)\?",re.I)
RECALL = re.compile(r"you asked me to\s+([^,;.!?]{1,220})(?=[,;.!?])",re.I)
ASSENT = re.compile(
    r"(?:^|[.!?]\s+)(?:however,\s+)?(?:have it your own way|as you wish|very well|all right)[.!]",re.I)
GESTURE = re.compile(r"\s+(?:stretching|nodding|sighing|smiling|yawning|shrugging)[a-z\s-]{0,95}\.\s*")
ATTACHED_DELIVERY = re.compile(
    r"(?:(?:nodding|blinking|tutting|laughing|smiling|grinning|sighing|shrugging)(?: [a-z-]+ly)?"
    r"|nodding (?:next to|beside) (?:him|her|them)(?: in the [a-z’' -]{1,32})?"
    r"|(?:biting|shaking|rolling|patting|pattering) (?:his|her|their) (?:lip|head|eyes)(?: like a [a-z-]+)?"
    r"|side-eyeing (?:him|her|them)|eyes (?:shining|widening|watering)|voice (?:cracking|shaking)"
    r"|wide-eyed|leaning over (?:his|her|the) [a-z-]+ wide-eyed|a little (?:stricken|breathless|shaken)"
    r"|a (?:[\w-]+ ){0,4}(?:woman|lady|man|gentleman))\.[ \t]*",re.I)
DELIVERY_MANNER = re.compile(
    r"(?:(?:a little |rather |much )?(?:too )?[a-z-]+ly|with (?:a|an) (?:grin|smile|sigh|laugh|frown)"
    r"|over (?:the )?(?:din|noise|cheers)|through gritted teeth"
    r"|in (?:a|an) [a-z,-]+(?:[ \t]+[a-z,-]+){0,5} (?:voice|tone))\.[ \t]*",re.I)
DELIVERY_IDENTITY = re.compile(
    rf'(?:(?:World|National|Regional) )?Rank[ \t]+#?\d+[ \t]+{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{1,2}}'
    r'\.[ \t]*')
DELIVERY_RELATIVE = re.compile(r"who (?:was|had been|had become|had [a-z]+ed)\b[^.!?\n“”\"]{1,200}\.[ \t]*",re.I)
DELIVERY_RELATIVE_HANDOFF = re.compile(
    r'\b(?:said|asked|replied|answered|spoke|called|left|departed|walked away|turned to speak)\b',re.I)
DELIVERY_ASIDE = re.compile(r'(?:Very |Quite )?(?:controlled|calm|quiet|measured)\.[ \t]*',re.I)
DELIVERY_ACTION = re.compile(
    rf'(?:Then |And )?(?P<subject>He|She) (?:brightened|flushed|blinked|paused|'
    r'flushed, schooled (?:his|her) expression, cleared (?:his|her) throat|'
    r'paused, pressed a finger to (?:his|her) ear, frowning|'
    r'stared up at (?:him|her)(?:, blinked)?|pursed (?:his|her) lips|'
    r'was still (?:sleepy|tired)(?:, (?:smiley|drowsy))?|'
    r'was looking at the [a-z-]+(?: again)?|had no clue what was going on|'
    r'(?:clenched (?:his|her) teeth|pursed (?:his|her) lips)|'
    rf'(?:used the {PERSON_TOKEN} (?:activation|trigger) words|gave {PERSON_TOKEN} a thumbs up))\.[ \t]*',re.I)
DELIVERY_VOICE = re.compile(
    r'(?P<possessive>His|Her) (?:smirk widened|voice (?:drifted over|went (?:all )?shaky(?: again)?|'
    r'was (?:hoarse|rough|tight) with [a-z-]+))\.[ \t]*'
    rf'(?:(?:{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?:could barely|could just) (?:hear|make) it out\.[ \t]*)?'
    r'|The [a-z-]+ (?:went|drained|faded) out of (?P<owner>his|her) (?:eyes|face|voice)\.[ \t]*',re.I)
DELIVERY_COMPARISON = re.compile(
    rf'(?P<subject>He|She) sounded like {PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}(?: too)?,'
    r'[ \t]+(?:only|but) (?P<owner>his|her) voice was [a-z, -]{3,100}\.[ \t]*',re.I)
INTERRUPTED_DELIVERY = re.compile(r'[ \t]+Then[ \t]*[—–][ \t]*',re.I)
FOLLOWS_WITH_VOCAL_REPORT = re.compile(
    r'\n\n(?P<actor>He|She) (?:cried|shouted|exclaimed|said|called) (?:that|the) last '
    r'(?:bit|word|line|part|remark)(?: after [^.!?\n“”"]{1,115})?\.',re.I)
ACT_BEFORE_VOCAL_REPORT = re.compile(
    rf'(?:^|[”"!?.][ \t]+)(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) '
    r'(?:nodded|smiled|straightened|took a breath|braced (?:himself|herself))\.[ \t]*\n\n\Z')
CONTINUED_OUTCRY = re.compile(r'(?:h[iaey]+|ah+|oh+|u[ghr]+)[!]+',re.I)
WAITING_OUTCRY = re.compile(r'(?:wait|hold on|please wait)[!]+',re.I)
INTERRUPTED_FIRST_PERSON_RESPONSE = re.compile(
    r"I[—–-]I (?:did not|didn['’]t) (?:mean|intend)\b[^.!?;:“”\x22]{0,52}[—–]",re.I)
DECLINES_AN_OFFER = re.compile(r"\b(?:won[’']t be necessary|no need|don[’']t need (?:that|it))\b",re.I)
RHETORICAL_DELIVERY_ASIDE = re.compile(
    r"\s*(?:It|This) (?:was|is|would be) (?:just|only) [^,!?\n“”\"]{1,95},"
    r" (?:wasn[’']t|isn[’']t|wouldn[’']t) it[?]\s*",re.I)
GROUP_DIRECTIVE = re.compile(r"Let[’']s (?:go|move|leave|head out|start)(?: now)?[.!]",re.I)
FOLLOWS_WITH_GROUP_ASSENT = re.compile(
    r'\n\n(?:They all|The others) (?:nodded|agreed)(?: again| once more)?\.',re.I)
STANDALONE_REFUSAL = re.compile(
    r"(?:No[,.!][ \t]+)?I (?:will not|won[’']t|cannot|can not|can[’']t|refuse)[.!?…]+",re.I)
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


PLAYBACK_INTRO = re.compile(
    r'\b(?:(?:played(?: back)?|replayed|rewound|reviewed|listened to|watched) (?:the )?'
    r'(?:recording|footage|projection|tape|video|audio|clip|message)|'
    r'(?:recording|footage|projection|tape|video|audio|clip) (?:rose|played|started|began|appeared))\b',re.I)
HEARD_PLAYBACK = re.compile(
    r'\b(?:heard|could hear)\b[^.!?;:“”"]{0,95}\b(?:say|said|speak|spoke|speaking|ask|asked|voice|words)\b',re.I)
CAPTURED_SPEECH = re.compile(
    r'(?:(?:the (?:last|first) (?:thing|words) the (?:[a-z-]+[ \t]+){1,4}(?:picked up|recorded|captured))'
    r'|(?:the (?:recording|footage|tape|video|audio|clip) (?:played back|replayed|captured|recorded) '
    r'(?:these words|the words|the message|a voice)))\s*[—–:]\s*\Z',re.I)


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


def completed_delivery_beat(gap, report_ending, role):
    """Recognize a complete delivery modifier or uninterrupted beats of the reporter."""
    prose = gap.strip()
    if not prose:
        return False
    if report_ending==',':
        modifier = ATTACHED_DELIVERY.match(prose)
        if modifier is None:
            relative = DELIVERY_RELATIVE.match(prose)
            if relative and prose[relative.end():] and not DELIVERY_RELATIVE_HANDOFF.search(relative[0]):
                modifier = relative
    elif report_ending in ('—','–'):
        modifier = DELIVERY_IDENTITY.fullmatch(prose)
    elif report_ending!='.':
        modifier = DELIVERY_MANNER.match(prose)
    else:
        modifier = DELIVERY_ASIDE.match(prose)
    if modifier:
        prose = prose[modifier.end():]
    elif report_ending!='.':
        return False
    from .dialogue_context import compatible

    subject = None
    while prose:
        if action:=DELIVERY_ACTION.match(prose):
            actor = action['subject'].casefold()
            end = action.end()
        elif voice:=DELIVERY_VOICE.match(prose):
            actor = 'he' if (voice['possessive'] or voice['owner']).casefold()=='his' else 'she'
            end = voice.end()
        elif comparison:=DELIVERY_COMPARISON.match(prose):
            actor = comparison['subject'].casefold()
            if comparison['owner'].casefold()!=('his' if actor=='he' else 'her'):
                return False
            end = comparison.end()
        else:
            return False
        if subject not in (None,actor) or not compatible(role,actor):
            return False
        subject = actor
        prose = prose[end:]
    return True


def continued_delivery_witness(left, right, following, report, text, locations, blocks, roles, next_start,
                               *, witnessed_cutoff=False):
    """Find the printed delivery or source action that carries a quote across its interruption."""
    from .dialogue_context import SHORT_REPLY, compatible, protected_ownership

    first,second = left['fragment'],right['fragment']
    if (not report or following or not first['speaker'] or second['speaker'] is not None
            or first['speaker'] in second.get('excluded_speakers',())
            or report.get('voice_source') or report.get('kinship_report')
            or any(row['continued'] or row.get('narrative_use') or row.get('spoken_form')
                   or row.get('shared_dialogue') or row.get('missing_opening') for row in (first,second))
            or len(first['parts'])!=1 or len(second['parts'])!=1
            or first['parts'][0]['block']!=second['parts'][0]['block']
            or text[left['start']] not in '“"' or text[right['start']] not in '“"'
            or text[left['end']-1] not in '”"' or text[right['end']-1] not in '”"'
            or first['mixed_delimiters'] and second['mixed_delimiters']
            or not left['end']<=report['reporting_start']<report['reporting_end']<=right['start']
            or text[left['end']:report['reporting_start']].strip()
            or '\n' in text[left['end']:right['start']]
            or not (role:=roles.get(first['speaker']))):
        return None
    stop = report['reporting_end']
    actor = report['actor'].casefold()
    start,end = left['start'],right['end']
    gap = text[stop:right['start']]
    after = text[end:next_start]
    tail = after.split('\n\n',1)[0].strip()
    content = text[right['start']+1:end-1].strip()
    if not content.endswith(('.', '!', '?', '—', '–', '…', '--')):
        return None
    names = {normalize_name(name) for name in (role['label'],*role.get('aliases',()))}
    if (recipient:=address(content)) and normalize_name(recipient[0]) in names:
        return None
    if actor in ('he','she'):
        if (not compatible(role,actor) or report['verb'] not in ('cried','shouted','yelled','roared','exclaimed')
                or gap.strip() or tail or text[stop-1]!='.'):
            return None
        interruption = (
            witnessed_cutoff and first.get('attribution_witness',{}).get('kind')=='exchange'
            and WAITING_OUTCRY.fullmatch(text[start+1:left['end']-1])
            and INTERRUPTED_FIRST_PERSON_RESPONSE.fullmatch(content)
        )
        if not interruption:
            before = text[max(0,start-180):start]
            named = ACT_BEFORE_VOCAL_REPORT.search(before)
            if (not named or normalize_name(named['actor']) not in names
                    or not CONTINUED_OUTCRY.fullmatch(content)):
                return None
            start = max(0,start-180)+named.start('actor')
    elif (actor in ('they','it','i','you','we')
          or first.get('basis') not in ('explicit_reporting_clause','verified_cast_report')):
        return None
    elif completed_delivery_beat(gap,text[stop-1],role):
        if (STANDALONE_REFUSAL.fullmatch(content)
                or text[left['end']-2]=='?' and SHORT_REPLY.fullmatch(content)
                or tail not in ('','.','!','?') and not completed_delivery_beat(tail,'.',role)):
            return None
    elif (text[stop-1]=='.' and INTERRUPTED_DELIVERY.fullmatch(gap) and content.endswith('!')
          and (recognized:=FOLLOWS_WITH_VOCAL_REPORT.match(after))
          and compatible(role,recognized['actor'].casefold())):
        end += recognized.end()
    elif (text[stop-1]=='.' and RHETORICAL_DELIVERY_ASIDE.fullmatch(gap)
          and DECLINES_AN_OFFER.search(text[left['start']+1:left['end']-1])
          and GROUP_DIRECTIVE.fullmatch(content) and (assent:=FOLLOWS_WITH_GROUP_ASSENT.match(after))):
        end += assent.end()
    else:
        return None
    parts = source_parts(text,locations,(start,end))
    if not parts or any(protected_ownership(blocks[part['block']],part) for part in parts):
        return None
    return [{**{key:value for key,value in part.items() if key!='sha256'},'visible_sha256':part['sha256']}
            for part in parts]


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


def recorded_quote_links(fragments, blocks, order, block_scenes, manual=None):
    """Match explicit playback to one earlier occurrence of the exact printed words."""
    from .dialogue_analysis import visible_source
    from .dialogue_explanations import _body_source, _uninterrupted_proof

    earlier = defaultdict(list)
    visible = {}
    for fragment in fragments:
        if (len(fragment['parts'])!=1 or fragment.get('continued') or fragment.get('missing_opening')
                or fragment.get('spoken_form') or fragment.get('shared_dialogue')):
            continue
        part, = fragment['parts']
        index = order[part['block']]
        block = blocks[index]
        if part['block'] not in visible:
            visible[part['block']] = visible_source(block)
        text = visible[part['block']]
        start,end = part['start'],part['end']
        if text[start:start+1] not in ('“','"') or text[end-1:end] not in ('”','"'):
            continue
        wording = spoken(text,part)
        if len(wording.split())<6:
            continue
        cue = CAPTURED_SPEECH.search(text,0,start)
        if cue is None:
            earlier[wording].append(fragment)
            continue
        matches = earlier.get(wording,())
        if len(matches)!=1 or fragment.get('narrative_use') or fragment.get('reporting_parts'):
            continue
        origin, = matches
        if origin.get('narrative_use'):
            continue
        lead = None
        for offset in range(index-1,max(-1,index-7),-1):
            prior = blocks[offset]
            if block_scenes.get(prior.id)!=fragment['scene'] or (line:=_body_source(prior,manual)) is None:
                break
            if PLAYBACK_INTRO.search(line):
                lead = offset
                break
        origin_index = order[origin['parts'][0]['block']]
        if lead is None or lead<=origin_index or not any(HEARD_PLAYBACK.search(visible_source(row))
                                                     for row in blocks[lead:index]):
            continue
        origin_block = blocks[origin_index]
        source = _body_source(origin_block,manual)
        if source and (proof:=_uninterrupted_proof(blocks[lead:index+1],manual)):
            original = {'block':origin_block.id,'start':0,'end':len(source),
                        'visible_sha256':digest(source.encode())}
            yield origin,fragment,original,proof



PURSUES_FLEEING_COMBATANT = re.compile(
    rf'(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) chucked (?:his|her) (?:Axes|Blades) right after\.')
FINISHES_OPPONENT = re.compile(
    rf'Then (?:his|her) (?:Axes|Blades) caught up, and finished off (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) for good\b')
HEARS_COMPANIONS_WARNING = re.compile(r'\bnow they[’\x27]ll really start coming for you\.', re.I)
ALLOWS_THE_OPPONENT_TO_COME = re.compile(r'Let them[,.!]', re.I)
PREPARES_TO_CONTINUE_REPLY = re.compile(
    r'[ \t]*(?P<actor>he|she) said\.[ \t]+(?:He|She) licked (?:his|her) lips\.[ \t]*')


def uncredited_recorded_reply_owner(origin, sequence):
    """Recover the original speaker through the action that playback recounts."""
    from .cast_sequence import REPORT, bare
    from .dialogue_reactions import gap
    from .dialogue_role_exchanges import person

    pos = sequence.order[origin['parts'][0]['block']]
    scene = origin['scene']
    response = sequence.row(pos, scene, 2)
    warning = sequence.row(pos - 1, scene, 2)
    if (not bare(response) or response.quotes[1] is not origin or not warning or warning.after.strip()
            or not HEARS_COMPANIONS_WARNING.search(warning.words(1))
            or not ALLOWS_THE_OPPONENT_TO_COME.fullmatch(response.words(0))):
        return None
    reply = PREPARES_TO_CONTINUE_REPLY.fullmatch(gap(response))
    report = REPORT.fullmatch(gap(warning))
    if not reply or not report or reply['actor'] == report['actor'].casefold():
        return None
    speaker = person(sequence, scene, PURSUES_FLEEING_COMBATANT.match(sequence.text(pos - 5) or ''))
    defeated = person(sequence, scene, FINISHES_OPPONENT.match(sequence.text(pos - 3) or ''))
    companions = {actor for _, _, actor in sequence.subjects(pos - 2, scene)} - {speaker, defeated}
    if (speaker and defeated and speaker != defeated and len(companions) == 1
            and (proof := sequence.proof(pos - 5, pos, scene, {speaker, defeated, *companions}))):
        return speaker, proof
