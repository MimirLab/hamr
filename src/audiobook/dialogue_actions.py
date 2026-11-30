"""Identify narratorial actions printed inside a quotation."""

from bisect import bisect_left, bisect_right
from itertools import pairwise
import re

from .dialogue_context import compatible, continues_native_paragraph, protected_ownership
from .dialogue_identity import KINSHIP_HEADS, person_name
from .pdf_layout import adjacent_native_lines


PARENTHESES = re.compile(r'\(([^()]{1,150})\)')
RECIPIENT_ACTION = re.compile(
    r'(?:turning(?:\s+with\s+(?:a|an)\s+(?:[a-z-]+\s+){1,4}(?:air|expression))?\s+(?:to|towards?)'
    r'|looking\s+(?:at|towards?)|pointing\s+(?:at|to)|calling\s+to|addressing)\s+(?P<target>.+?)'
    r'(?:\s+in\s+(?:a|an)\s+(?:[a-z-]+\s+){1,4}(?:tone|voice))?',re.I)
FAMILY_CALL = re.compile(rf'(?:his|her|their)\s+(?:{KINSHIP_HEADS})s?',re.I)
SPEECH_ANCHOR = re.compile(r'\b(?:I|me|my|we|us|our|you|your|thou|thee|thy)\b',re.I)
AUDIENCE_LOOK = re.compile(
    r"looking\s+(?:round|around)\s+with\s+(?:the|a|an)\s+[a-z -]+(?:['’]s\s+assent)?",re.I)
SPOKEN_COMPLEMENT = re.compile(
    r'(?:is|was|were|are|be|been|being|sounds?|looks?|seems?|makes?|can|could|will|would)\b',re.I)
SPEECH_COMMENT = re.compile(
    r'\(\s*(?P<subject>he|she)\s+(?:(?:might|could|would)\s+)?(?:well\s+)?'
    r'(?:say|said)\s+(?:this|that|so)\s*\)',re.I)
FIXED_GAZE = re.compile(r'fixing\s+(?:his|her|its|their)\s+eyes\s+(?:on|upon)\s+(?P<target>.+)',re.I)
SPEAKER_GESTURE = re.compile(
    r'(?:smiling|nodding|waving\s+(?:his|her|its|the)\s+(?:(?:left|right|other)\s+)?'
    r'(?:hand|paw)(?:\s+(?:round|around))?|'
    r'(?:(?:gently|immediately)\s+)?(?:taking\s+(?:his|her|their)\s+hand|'
    r'drawing\s+(?:his|her|their)\s+arm\s+within\s+(?:his|hers|theirs)))',re.I)


def is_action(words, before, after):
    if not before or before[-1] not in ',.!?;:—–-' or not re.search(r'\w',after):
        return False
    if SPOKEN_COMPLEMENT.match(after.lstrip()):
        return False
    if directed := RECIPIENT_ACTION.fullmatch(words):
        target = directed['target']
        if words.casefold().startswith('calling to ') and before.endswith('!') and FAMILY_CALL.fullmatch(target):
            return True
        return bool(person_name(target) and SPEECH_ANCHOR.search(before[-130:]+' '+after[:110]))
    return bool(before.endswith('?') and '?' in after[:140] and AUDIENCE_LOOK.fullmatch(words))


def attached_aside(clause, role):
    """Recognize a subjectless gesture or a narrator's comment on the same speech."""
    words = ' '.join(clause.split()).strip(', ')
    if comment:=SPEECH_COMMENT.fullmatch(words):
        return compatible(role,comment['subject'].casefold())
    if directed := RECIPIENT_ACTION.fullmatch(words) or FIXED_GAZE.fullmatch(words):
        target = directed['target']
        return bool(person_name(target) or FAMILY_CALL.fullmatch(target))
    return bool(SPEAKER_GESTURE.fullmatch(words))


def aside_wrap(left, right):
    return continues_native_paragraph(left,right) or (
        left.source.rstrip().endswith((',',',”',',"'))
        and right.source.lstrip().startswith(('(','“','"'))
        and adjacent_native_lines(left,right))


def continuations(scenes, reports, roles, order):
    """Link two parts of a printed sentence across an attached narrator aside."""
    from .dialogue_callbacks import source_parts

    for _,text,quotes,locations in scenes:
        offsets = [first for _,first,_ in locations]
        for left,right in pairwise(quotes):
            first,second = left['fragment'],right['fragment']
            speaker = first['speaker']
            if (speaker is None or second['speaker'] not in (None,speaker)
                    or second['id'] in reports
                    or not (first.get('aside_anchor') or first.get('mention') and first.get('basis') in
                            ('explicit_reporting_clause','verified_cast_report'))
                    or any(q.get('continued') or q.get('mixed_delimiters') or q.get('narrative_use')
                           or q.get('ambiguous_name') or q.get('shared_dialogue') or 'spoken_form' in q
                           for q in (first,second))
                    or text[left['end']-2:left['end']-1]!=','
                    or text[left['start']]!=text[right['start']]
                    or not text[right['start']+1:right['end']-1].lstrip()[:1].islower()):
                continue
            start,stop = left['end'],right['start']
            report = reports.get(first['id'])
            if (report and start<=report['reporting_start']<report['reporting_end']<=stop
                    and not text[start:report['reporting_start']].strip()):
                start = report['reporting_end']
            if not attached_aside(text[start:stop],roles[speaker]):
                continue
            lines = locations[bisect_right(offsets,left['start'])-1:bisect_left(offsets,right['end'])]
            if any(order[a.id]+1!=order[b.id] or not aside_wrap(a,b)
                   for (a,_,_),(b,_,_) in pairwise(lines)):
                continue
            blocks = {block.id:block for block,_,_ in lines}
            aside = source_parts(text,lines,(start,stop))
            if not aside or any(protected_ownership(blocks[part['block']],part)
                                for part in (*aside,*second['parts'])):
                continue
            proof = source_parts(text,lines,(left['start'],right['end']))
            yield first,second,aside,proof


def observe(scenes, block_order):
    """Retain exact source coordinates across ordinary native PDF wrapping."""
    for _,text,quotes,locations in scenes:
        if '(' not in text:
            continue
        offsets = [first for _,first,_ in locations]
        for row in quotes:
            fragment = row['fragment']
            if any(fragment.get(field) for field in ('spoken_form','narrative_use','shared_dialogue','mixed_delimiters')):
                continue
            for match in PARENTHESES.finditer(text,row['start']+1,row['end']-1):
                first,last = match.span()
                before = text[row['start']+1:first].rstrip()
                after = text[last:row['end']-1].lstrip(' \t\r\n,.—–')
                words = ' '.join(match[1].split()).rstrip(',.')
                if not is_action(words,before,after):
                    continue
                lines = locations[bisect_right(offsets,first)-1:bisect_left(offsets,last)]
                if any(block_order[a.id]+1!=block_order[b.id] or not adjacent_native_lines(a,b)
                       for (a,_,_),(b,_,_) in pairwise(lines)):
                    continue
                parts = [{'block':block.id,'start':max(first,a)-a,'end':min(last,b)-a}
                         for block,a,b in lines]
                if parts and not any(protected_ownership(block,part) for (block,_,_),part in zip(lines,parts,strict=True)):
                    yield fragment,parts
