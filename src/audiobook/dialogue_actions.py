"""Identify narratorial actions printed inside a quotation."""

from bisect import bisect_left, bisect_right
from itertools import pairwise
import re

from .dialogue_context import protected_ownership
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
