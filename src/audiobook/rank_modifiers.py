"""Spell the modifier on a contextually identified letter rank."""
import re


RANK = re.compile(r'(?<![\w+])(?P<letter>[A-Za-z])(?P<mark>[+−-])(?![\w+])')
RANK_WORD = r'(?i:rank(?:s|ed)?|grade(?:s|d)?|tier(?:s|ed)?)\b'
DIVIDER = r'(?:[ \t]*[-‐‑–—][ \t]*|[ \t]+)'
RANK_TAIL = re.compile(DIVIDER+rf'(?={RANK_WORD})')
RANK_FIELD = re.compile(r'(?i:\b(?:rank|grade|tier))[ \t]*:[ \t]*$')
RANK_PREFIX = re.compile(rf'\b{RANK_WORD}[ \t]+$')
RANK_OBJECT = re.compile(r'[ \t]+(?i:treasures?|dungeons?|boss(?:es)?|safe[ \t]+zones?|inheritances?)\b')
COORDINATED_RANK = re.compile(rf'[ \t]+(?i:and|or)[ \t]+[A-Z]\+?{DIVIDER}{RANK_WORD}')
GRADE_END = re.compile(r'[ \t]*(?:[.!?])?[ \t]*$')
RANK_LETTER = re.compile(r'(?<![\w/@.+-])[A-Z](?!\w|\+\+)')
LETTER_RANK_TAIL = re.compile(rf'(?:[+−-]|[ \t]+(?i:plus|minus))?{DIVIDER}(?={RANK_WORD})')


def letter_rank_offsets(text):
    """Locate printed uppercase letters with an explicit rank, grade, or tier cue."""
    for match in RANK_LETTER.finditer(text):
        if (LETTER_RANK_TAIL.match(text,match.end())
                or RANK_PREFIX.search(text[:match.start()]) or RANK_FIELD.search(text[:match.start()])):
            yield match.start()


def readings(text, *, display=False, observation=False):
    """Return the edits with an explicit rank cue or a terminal display grade."""
    for match in RANK.finditer(text):
        letter = match['letter']
        if not observation and not letter.isupper():
            continue
        start,end = match.span()
        mark = match['mark']
        tail = RANK_TAIL.match(text,end)
        prefix = text[:start]
        if tail and (mark!='-' or not tail[0].isspace()):
            yield start,tail.end(),letter+(' plus ' if mark=='+' else ' minus ')
            continue
        explicit = RANK_FIELD.search(prefix) or (
            mark=='+' and (RANK_PREFIX.search(prefix) or RANK_OBJECT.match(text,end)
                           or COORDINATED_RANK.match(text,end)))
        terminal_grade = (display and prefix.endswith('(') and prefix[:-1].rstrip()
                          and text[end:end+1]==')' and GRADE_END.fullmatch(text,end+1))
        if explicit or terminal_grade:
            yield start,end,letter+(' plus' if mark=='+' else ' minus')


def spoken_notation(text):
    """Use the same explicit grade grammar for recognizer notation."""
    for start,end,words in reversed(list(readings(text,observation=True))):
        text = text[:start]+words+text[end:]
    return text


def source_spans(block, assignments, occupied):
    from .cast_displays import LABEL_PROTECTED, ROLE

    exact_displays = [(row['start'],row['end']) for row in assignments if row['speaker']==ROLE]
    protected = [(row['source_start'],row['source_end']) for row in block.locator.get('inline_semantics',())
                 if row['kind'] in LABEL_PROTECTED]
    protected.extend((row['source_start'],row['source_end']) for row in occupied)
    edits = set(readings(block.source))
    if exact_displays:
        edits.update((start,end,spoken) for start,end,spoken in readings(block.source,display=True)
                     if any(left<=start and end<=right for left,right in exact_displays))
    return [{'kind':'typed_reading','source_start':a,'source_end':b,
             'source':block.source[a:b],'reading':spoken,'origin':'Printed letter rank modifier'}
            for a,b,spoken in sorted(edits) if not any(left<b and a<right for left,right in protected)]
