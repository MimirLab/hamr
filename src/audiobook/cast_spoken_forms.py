"""Recognize performed quotations without mistaking their writer for the reader."""

import re
from functools import cache


SPACE = r'(?:[ \t]|\n(?!\n))+'
AUDIBLE = rf'(?:aloud|out(?:{SPACE}loud)?)'
DETERMINER = rf"the|an?|this|that|his|her|their|my|our|[\w’'-]+(?:{SPACE}[\w’'-]+){{0,2}}['’]s"
OBJECT = rf"(?:(?:from{SPACE})?(?:it|them|(?:{DETERMINER}){SPACE}[\w’'-]+(?:{SPACE}[\w’'-]+){{0,7}}))"
READ = rf'read{SPACE}(?:{AUDIBLE}(?:{SPACE}{OBJECT})?|{OBJECT}{SPACE}{AUDIBLE})'
CONTINUATION = re.compile(rf'^\s*and{SPACE}(?:then{SPACE})?(?P<verb>{READ})\s*[.:]\s*$', re.I)
INAUDIBLE = re.compile(r'\b(?:silently|inaudibly|to (?:himself|herself|themselves)|in (?:his|her|their) head)\b', re.I)
LETTER = re.compile(r'\b(?:letter|note|enclosure|telegram|dispatch|message)\b', re.I)
VERSE = re.compile(r'\b(?:verse|poem|stanza|rhyme|lines of poetry)\b', re.I)
WRITTEN_REPORT = re.compile(r'\bas (he|she|they) wrote[,.!?;]*\s*$', re.I)
WRITING_ACTION = re.compile(
    r'\s+(?:(?:wrote|scribbled|scrawled|penned|jotted)|(?:was|were)\s+'
    r'(?:(?:sitting|seated|standing|leaning|bent)\b[^,.!?;]{0,65},\s*)?'
    r'(?:writing|scribbling|scrawling|penning|jotting))\b[^.!?;\n]*[.!?]\s*')
WRITER_ASIDE = re.compile(
    r"(?:The (?:man|woman|person|writer|scribe)['’]s|His|Her|Their) [^.!?;\n]+[.!?]\s*")
NEW_PARTICIPANT = re.compile(
    r'\b(?:while|before|after|when|until|but|although|then|someone|somebody|another|anyone)\b', re.I)


def writing_subject(text):
    """Recognize a writing beat that reaches the quote with no new participant."""
    writing = WRITING_ACTION.match(text)
    if not writing or NEW_PARTICIPANT.search(writing[0]):
        return False
    aside = text[writing.end():]
    return not aside or bool(WRITER_ASIDE.fullmatch(aside) and not NEW_PARTICIPANT.search(aside))


@cache
def reporting_patterns(actor):
    conditional = r'(?!(?i:if|unless|when|while|before|after|suppose|did|had|would|could|should)\b)'
    inanimate = r'(?![Tt]he[ \t]+(?:letter|sign|page|inscription|dispatch|book|writing)\b)'
    subject = rf'{conditional}{inanimate}(?P<actor>{actor})'
    intent = rf'(?:,{SPACE}to{SPACE}[^,.!?:;\r]{{1,70}},)?'
    recite = rf'(?:recited|chanted)(?:{SPACE}(?:{OBJECT}|from memory))?'
    performed = rf'(?P<verb>{READ}|{recite})'
    return (
        re.compile(rf'(?:^|(?<=[.!?;]))\s*(?:[Tt]hen{SPACE})?{subject}{intent}{SPACE}{performed}\s*[:,]\s*$'),
        re.compile(rf'[ \t]*,?{SPACE}{subject}{SPACE}{performed}'
                   rf'(?:{SPACE}as{SPACE}(?:he|she|I|they){SPACE}wrote)?(?=\s*[,.;!?—–]|\s*$)'),
    )


def form(match):
    reading = ' '.join(match['verb'].split())
    if INAUDIBLE.search(reading):
        return None
    if VERSE.search(reading):
        return 'recited_verse'
    if LETTER.search(reading):
        return 'spoken_letter'
    return 'reading_aloud' if reading.casefold().startswith('read ') else 'recitation'
