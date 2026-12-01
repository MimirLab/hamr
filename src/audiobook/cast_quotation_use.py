"""Recognize quoted material that belongs to the surrounding prose."""
import re

from .dialogue_identity import PERSON_TOKEN, person_name


MENTION = re.compile(
    r'\b(?:the|a|an|his|her|their|its)\s+'
    r'(?:word|term|phrase|name|nickname|title|label|caption|expression|initials|inscription)\s*$',
    re.I,
)
VOCAL = re.compile(
    r'\b(?:say|says|said|speak|spoke|read|repeat\w*|pronounc\w*|'
    r'utter\w*|recit\w*|call\w*|whisper\w*|shout\w*|murmur\w*)\b',
    re.I,
)
COMPARISON = re.compile(
    r'\b(?:as if|as though|in the way)\s+(?:[^.!?;,:“”"\n]{1,76}?)\s+'
    r'(?:would|might|could)\s+(?:say|ask|reply|whisper)\s*$', re.I,
)
NOUN_LEAD = re.compile(
    r'\b(?:that|with|of|to|at|from|beside|near|named|known as|saw|met|called|heard from|because|although)\s+$',
    re.I,
)
FIRST_NAME = re.compile(r"(?<![\w’'])([A-Z][\w’'-]*)\s+$")
LAST_NAME = re.compile(r"^\s+([A-Z][\w’'-]*)(?=\s|[’',.;!?:]|$)")
REPORT_WORD = r"[^\W\d_]+(?:[.’'-][^\W\d_]+)*\.?"
UNCERTAIN_REPORT = (
    rf'\bwhether\s+(?:{REPORT_WORD}\s+){{1,8}}?'
    r'(?:said|say|says|asked|ask|answered|answer|replied|reply|whispered|whisper|'
    r'murmured|murmur|cried|cry|shouted|shout|exclaimed|exclaim)'
    r'(?:\s+[a-z]+ly)?\s*[:,]?\s*'
)
QUESTIONED_SPEECH = re.compile(UNCERTAIN_REPORT+r'$',re.I)
QUOTED_ALTERNATIVE = re.compile(r'\s*[,;]?\s+or\s+(?:(?:only|just|simply)\s+|'+UNCERTAIN_REPORT+r')?',re.I)
HORIZONTAL = r'[ \t\u00a0]'
THINKER = (
    r'(?i:i|he|she|we|they)|'
    rf'(?:(?:Mr|Mrs|Miss|Ms|Dr|Sir|Lady|Lord)\.?{HORIZONTAL}+)?'
    rf'{PERSON_TOKEN}(?:{HORIZONTAL}+{PERSON_TOKEN}){{0,2}}'
)
THINKING = rf'(?i:(?:had{HORIZONTAL}+)?thought|(?:would|could){HORIZONTAL}+think)'
THOUGHT_MANNER = (
    rf'(?:{HORIZONTAL}+(?i:to{HORIZONTAL}+(?:himself|herself|myself|ourselves|themselves)'
    r'|silently|wistfully|privately|sadly|bitterly|wonderingly|ruefully))?'
)
THOUGHT_ONSET = re.compile(
    rf'(?<!\w)(?P<subject>{THINKER}){HORIZONTAL}+{THINKING}{THOUGHT_MANNER}{HORIZONTAL}*[:,]{HORIZONTAL}*$'
)
EMBEDDED_THOUGHT = re.compile(r'\b(?:what|as|than|whether)[ \t\u00a0]+$',re.I)
THOUGHT_CODA = re.compile(
    rf'^{HORIZONTAL}*,?{HORIZONTAL}*(?:'
    rf'(?P<subject>{THINKER}){HORIZONTAL}+{THINKING}'
    rf'|{THINKING}{HORIZONTAL}+(?P<inverted>{THINKER})){THOUGHT_MANNER}'
    rf'{HORIZONTAL}*(?P<stop>[.,;:]|$)'
)


def thought_subject(match):
    label = match.groupdict().get('subject') or match['inverted']
    return label.casefold() in ('i','he','she','we','they') or person_name(label)


def private_thoughts(text, quotations, native_wraps):
    """Return exact local report ranges for explicitly thought quotations."""
    # Match printed line wrapping as whitespace without changing source offsets.
    text = re.sub(r'(?<!\n)\n(?!\n)',' ',text)
    if native_wraps:
        ends = [0,*sorted(native_wraps),len(text)]
        text = '  '.join(text[start+(2 if index else 0):end]
                         for index,(start,end) in enumerate(zip(ends,ends[1:])))
    quotes = [quote for quote in quotations if not quote.depth]
    prior_end = 0
    continuation = None
    for index,quote in enumerate(quotes):
        bound = quotes[index+1].start if index+1<len(quotes) else len(text)
        left = text[max(prior_end,quote.start-120):quote.start].rsplit('\n',1)[-1]
        right = text[quote.end:min(bound,quote.end+120)].split('\n',1)[0]
        start,end = quote.start,quote.end
        prior_end = end
        previous,continuation = continuation,None
        if quote.mixed_delimiters or quote.continued_at:
            continue
        if ((match:=THOUGHT_ONSET.search(left)) and thought_subject(match)
                and not EMBEDDED_THOUGHT.search(left[:match.start()])):
            yield (start,end),(start-len(left)+match.start(),end)
            continue
        if match:=THOUGHT_CODA.match(right):
            # After a complete quoted sentence, a capitalized subject may
            # start a separate event. A comma-bound tag is direct evidence.
            opening = right.lstrip()
            if thought_subject(match) and (not opening[:1].isupper()
                                           or text[end-2:end-1]==','):
                stop = end+match.end()
                yield (start,end),(start,stop)
                if match['stop'] in (',','.') and not text[stop:bound].strip(' \t\u00a0'):
                    continuation = start
                continue
        if previous is not None and not VOCAL.search(right):
            yield (start,end),(previous,end)


def witness(text, start, end):
    """Return the local clause that makes a quote a mention, comparison or name."""
    left = text[max(0,start-120):start].rsplit('\n\n',1)[-1]
    right = text[end:min(len(text),end+65)].split('\n\n',1)[0]
    words = text[start+1:end-1]
    if not words.strip():
        return None
    if comparison := COMPARISON.search(left):
        return 'comparison', start-len(left)+comparison.start(), end
    if mention := MENTION.search(left):
        clause = left[:mention.start()].rsplit('.',1)[-1]
        if not VOCAL.search(clause):
            return 'mention', start-len(left)+mention.start(), end
    surname = LAST_NAME.match(right)
    if surname and person_name(surname[1]) and not words.endswith('.') and person_name(words.removeprefix('The ')):
        lead = NOUN_LEAD.search(left) or FIRST_NAME.search(left)
        if lead and not VOCAL.search(left[max(0,lead.start()-28):]):
            return 'quoted_name', start-len(left)+lead.start(), end+surname.end()
    return None


def questioned_speech(text, quotations, native_wraps):
    """Anchor quoted possibilities to the actual interrogative or alternative in print."""
    previous_end = 0
    previous_start = None
    for quote in quotations:
        if quote.depth:
            continue
        lower = start = max(previous_end,quote.start-180)
        for boundary in re.finditer('\n\n',text[lower:quote.start]):
            # An exact native PDF line wrap may continue the same clause.
            if lower+boundary.start() not in native_wraps:
                start = lower+boundary.end()
        gap = text[start:quote.start]
        witness_start = None
        if not quote.mixed_delimiters and not quote.continued_at:
            if previous_start is not None and start==previous_end and QUOTED_ALTERNATIVE.fullmatch(gap):
                witness_start = previous_start
            elif match:=QUESTIONED_SPEECH.search(gap):
                witness_start = start+match.start()
        if witness_start is not None:
            yield (quote.start,quote.end),(witness_start,quote.end)
        previous_start,previous_end = witness_start,quote.end
