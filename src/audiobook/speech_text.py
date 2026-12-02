"""Prepare the speech payload while retaining the source's typography."""
from bisect import bisect_left
import re

from .core import Error


REVISION = 3
QUOTE_RETAKE_FIELDS = ('unwrapped_quote_voice_sha256','narrated_repeat_voice_sha256')
WORD_JOINERS = "\ufeff\u2060"
PUNCTUATION_LAYOUT = re.compile(r'(?<![\ufeff\u2060 \u200a])[\ufeff\u2060 \u200a]++[—…]')
DROP_JOINERS = str.maketrans('', '', WORD_JOINERS)
NEGATIVE_CONTRACTION = re.compile(r"\b(?P<auxiliary>was|had)n['’]t\b",re.I)
THOUGHT_OPENING = re.compile(r"(?P<word>[^\W\d_]+)…[ \t]+(?P<pronoun>he|she|they)\b")
NUMBERED_HEADING = re.compile(r"(?P<number>[1-9][0-9]{0,2})\.[ \t]+(?=\S)")


def clean(job, text):
    if job.get('speech_text_revision') not in (1,2,3) or not any(mark in text for mark in WORD_JOINERS):
        return text
    return PUNCTUATION_LAYOUT.sub(lambda match: match[0].translate(DROP_JOINERS), text)


def numbered_chapter(unit):
    """Read the opening number and separate a whole printed title from its prose."""
    chapter = unit.get('chapter')
    cast = unit.get('cast') or {}
    sources = unit.get('sources',())
    parts = cast.get('reading_parts',())
    if (not chapter or not unit.get('chapter_id') or len(sources)<2 or len(parts)<2
            or cast.get('speaker')!='narrator' or cast.get('kind')!='narration'
            or unit.get('language','').casefold().split('-')[0]!='en'
            or unit.get('performance') or unit.get('quote_timing') or unit.get('fragment_echo')):
        return None
    text = unit['text']
    if (not (number:=NUMBERED_HEADING.match(chapter)) or not text.startswith(chapter+' ')
            or parts[0] != {'block':sources[0],'start':0,'end':len(chapter)}
            or parts[1]['block']!=sources[1] or parts[1]['start']!=0):
        return None
    from .speech_compare import comparison_tokens
    from .typed_readings import decimal

    label = decimal(number['number']).capitalize()+'. '+chapter[number.end():]
    if not label.endswith(('.', '!', '?', '…')):
        label += '.'
    reading = label+' '+text[len(chapter):].lstrip()
    return reading if comparison_tokens(reading)==comparison_tokens(text) else None


def actor_quote(unit):
    """Return the spoken interior of one whole, source-owned actor quote."""
    from .continued_dialogue import complete_quote_text, independently_directed

    cast = unit.get('cast',{})
    parts = cast.get('reading_parts')
    if cast.get('kind')!='dialogue' or not parts or independently_directed(unit,require_complete=False):
        return ''
    evidence = [{field:part[field] for field in ('block','start','end')} for part in cast.get('evidence',())]
    if parts!=evidence:
        return ''
    return complete_quote_text(unit['text'])


def narrator_parenthesis(unit):
    """Expose the narrator's wording without the printed wrapper."""
    if not unit.get('cast',{}).get('narrator_parenthesis'):
        return ''
    from .dialogue_actions import PARENTHETICAL_TAG

    text = unit['text'].strip()
    if note:=PARENTHETICAL_TAG.fullmatch(text):
        return note['aside'].strip()+(',' if text.endswith(',') else '')
    return ''


def narrated_repeat(unit):
    """Use a sentence break before one complete quotation read by the narrator."""
    from .continued_dialogue import complete_quote_text, independently_directed
    from .dialogue_analysis import REPEATED_WORD_REPORT

    cast = unit.get('cast',{})
    if (cast.get('speaker')!='narrator' or cast.get('kind')!='narration'
            or independently_directed(unit)):
        return ''
    text = unit['text'].strip()
    if not (report:=REPEATED_WORD_REPORT.match(text)):
        return ''
    quote = complete_quote_text(text[report.end():])
    if not quote.endswith('.') or quote.endswith('..'):
        return ''
    return text[:report.start('separator')].rstrip()+'. '+quote


def quote_variant(job,unit):
    revision = job.get('speech_text_revision')
    if revision==3 and (repeat:=narrated_repeat(unit)):
        return QUOTE_RETAKE_FIELDS[1],repeat
    if revision in (2,3) and (quote:=actor_quote(unit)):
        return QUOTE_RETAKE_FIELDS[0],quote
    return None


def short_opening_variant(job, unit, observed):
    """Match a missing first word in an otherwise exact, short actor quote."""
    from .speech_compare import comparison_tokens

    speaker = unit.get('cast',{}).get('speaker')
    if not speaker or speaker=='narrator' or unit.get('performance'):
        return None
    if not (variant:=quote_variant(job,unit)) or variant[0]!=QUOTE_RETAKE_FIELDS[0]:
        return None
    planned = comparison_tokens(unit['text'])
    if (2<=len(planned)<=6 and planned[0]!=planned[1] and planned[0].isalpha()
            and comparison_tokens(variant[1])==planned and comparison_tokens(observed)==planned[1:]):
        return variant
    return None


def expanded_negation(unit, token_index, *, auxiliary=None):
    """Open one corroborated contraction at its exact comparison-token position."""
    from .speech_compare import comparison_tokens

    if (type(token_index) is not int or token_index < 1 or unit.get('performance')
            or unit.get('reaction') or unit.get('fragment_echo')):
        return None
    text = unit['text']
    expected = comparison_tokens(text)
    if token_index >= len(expected) or expected[token_index] != 'not':
        return None
    for match in NEGATIVE_CONTRACTION.finditer(text):
        spoken = match['auxiliary']
        if (spoken.casefold() != expected[token_index-1]
                or auxiliary is not None and spoken.casefold() != auxiliary
                or len(comparison_tokens(text[:match.start()]))+1 != token_index):
            continue
        replacement = spoken+(' NOT' if match[0].isupper() else ' not')
        expanded = text[:match.start()]+replacement+text[match.end():]
        if (unit.get('cast',{}).get('kind','narration') == 'narration'
                and (opening:=THOUGHT_OPENING.match(expanded))):
            # Give a printed one-word thought its own synthesis sentence.
            expanded = f"{opening['word']}. {opening['pronoun'].capitalize()}"+expanded[opening.end():]
        if comparison_tokens(expanded) == expected:
            return expanded
    return None


def negation_expansion_index(unit, site):
    """Identify the contracted negation behind a specific corroborated substitution."""
    start,end,heard = site
    if end == start+1 and tuple(heard) == ('an',):
        index,auxiliary = start,'was'
    elif end == start+2 and tuple(heard) == ('and',):
        index,auxiliary = start+1,'had'
    else:
        return None
    return index if expanded_negation(unit,index,auxiliary=auxiliary) else None


def request(job, text, options):
    cleaned = clean(job, text)
    scopes = options.get('quote_guidance')
    if cleaned == text or scopes is None:
        return cleaned, options
    if (not isinstance(scopes,list) or not 1<=len(scopes)<=8
            or any(not isinstance(span,list) or len(span)!=2 for span in scopes)):
        raise Error('quote_guidance','Supply an ordered list of quote byte ranges.')

    # The planner still uses printed character coordinates. Convert the
    # decoder's UTF-8 boundaries to the exact payload it will receive.
    original = text.encode('utf-8')
    removed = [match.start()+i for match in PUNCTUATION_LAYOUT.finditer(text)
               for i,char in enumerate(match[0]) if char in WORD_JOINERS]

    def project(point):
        if type(point) is not int or not 0 <= point <= len(original):
            raise Error('quote_guidance','Supply ordered quote ranges on UTF-8 boundaries.')
        try:
            characters = len(original[:point].decode('utf-8'))
        except UnicodeDecodeError as exc:
            raise Error('quote_guidance','Supply ordered quote ranges on UTF-8 boundaries.') from exc
        return point - 3*bisect_left(removed, characters)

    converted = [[project(start), project(end)] for start,end in scopes]
    return cleaned, {**options,'quote_guidance':converted}
