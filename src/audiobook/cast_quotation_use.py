"""Recognize quoted material that belongs to the surrounding prose."""
import re

from .dialogue_identity import person_name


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
