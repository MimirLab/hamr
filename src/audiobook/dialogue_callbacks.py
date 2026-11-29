"""Follow a quoted agreement when the same named caller is reminded of it."""

from collections import defaultdict
from dataclasses import dataclass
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


def attested_continuation(first, following, report, text, locations, order, *, gesture=False):
    original,continuation = first['fragment'],following['fragment']
    if (any(q['mixed_delimiters'] or q['continued'] or q.get('narrative_use') or 'spoken_form' in q
            for q in (original,continuation))
            or not first['end']<=report['reporting_start']<report['reporting_end']<=following['start']
            or text[first['start']]!=text[following['start']]):
        return False
    gap = text[report['reporting_end']:following['start']]
    return (not gap.strip() or gesture and GESTURE.fullmatch(gap)) and adjacent_blocks(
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
                               and attested_continuation(answer,tail,answering,text,locations,order,gesture=True))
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
                frame,scene,caller,form,body,source_parts(text,locations,origin),accepted,assent)


def recalled_agreements(scenes, reports, bindings, roles, order, glosses, fixed, *, exported):
    """Require a unique prior request and an independent witness for different labels."""
    from .character_review import descriptor_multiplicity
    from .dialogue_titles import interaction
    from .dialogue_visits import narrative

    requests = defaultdict(list)
    scene_text = {quotes[0]['fragment']['scene']:(text,quotes) for _,text,quotes,_ in scenes}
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
            text,quotes = scene_text[scope]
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
                               *(part for parts in independent.values() for part in parts)]
