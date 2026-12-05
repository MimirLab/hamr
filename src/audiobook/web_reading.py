"""Read public address spelling from the visible source text."""

import re

from .spoken_forms import identifier


LABEL = r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?'
WEB_ADDRESS = re.compile(
    rf'(?P<scheme>https?)://(?P<host>{LABEL}(?:\.{LABEL})+)'
    r'(?P<tail>(?::[0-9]{1,5})?(?:[/?#][a-z0-9._~:/?#\[\]@!$&()*+,;=%\x27-]*)?)',
    re.I | re.ASCII,
)
COMPACT_OBSERVATION = re.compile(r'(?<![\w@])https?://[^\s<>"“”‘’]+', re.I)
PART = re.compile(r'[A-Za-z]+|[0-9]+|.', re.ASCII)
PUNCTUATION = {
    '.': 'dot', '/': 'slash', ':': 'colon', '-': 'hyphen', '_': 'underscore',
    '?': 'question mark', '=': 'equals', '&': 'ampersand', '#': 'hash',
    '%': 'percent', '+': 'plus', '~': 'tilde', '@': 'at', '!': 'exclamation mark',
    '$': 'dollar sign', '(': 'open parenthesis', ')': 'close parenthesis',
    '[': 'open bracket', ']': 'close bracket', '*': 'asterisk', ',': 'comma',
    ';': 'semicolon', "'": 'apostrophe',
}
DIAMOND_DIVIDER = re.compile(r'(?:◆(?:\s*◆){2,}|◇(?:\s*◇){2,})')


def component(text):
    for token in PART.findall(text):
        if token in PUNCTUATION:
            yield PUNCTUATION[token]
        elif token.isdecimal():
            yield identifier(token)
        elif token.isalpha() and not token.islower():
            for letter in token:
                yield f'capital {letter}' if letter.isupper() else letter.upper()
        else:
            yield token


def spoken_address(text):
    if not (match := WEB_ADDRESS.fullmatch(text)):
        return None
    scheme = ' '.join(match['scheme'].upper())
    host = ' dot '.join('W W W' if label == 'www' else ' '.join(component(label))
                        for label in match['host'].lower().split('.'))
    return ' '.join((scheme, 'colon slash slash', host, *component(match['tail'])))


def source_addresses(block, occupied):
    """Use visible hyperlink spans or a plain address on its own line."""
    if block.role not in ('body', 'heading', 'reference') or block.issue:
        return ()
    spans = block.locator.get('inline_semantics', ())
    blocked = [*occupied, *(span for span in spans if span['kind'] not in ('hyperlink', 'display_case', 'emphasis'))]
    visible = {(span['source_start'], span['source_end']) for span in spans if span['kind'] == 'hyperlink'}
    text = block.source.strip()
    if spoken_address(text):
        start = len(block.source) - len(block.source.lstrip())
        visible.add((start, start + len(text)))
    readings = []
    for start, end in sorted(visible):
        raw = block.source[start:end]
        if not (0 <= start < end <= len(block.source) and (spoken := spoken_address(raw))):
            continue
        if any(span['source_start'] < end and start < span['source_end'] for span in (*blocked, *readings)):
            continue
        readings.append({'kind': 'typed_reading', 'source_start': start, 'source_end': end, 'source': raw,
                         'reading': spoken, 'origin': 'Printed web address'})
    return readings


def decorative_divider(block):
    return (block.role == 'body' and not block.issue and not block.locator.get('inline_semantics')
            and DIAMOND_DIVIDER.fullmatch(block.source.strip()) is not None)


def compact_observation(expected, observed):
    """Recover only a compact URL spelling that already matches the planned words."""
    planned = expected.casefold()
    if 'colon slash slash' not in planned or '://' not in observed:
        return observed

    def expand(match):
        raw = match[0]
        for address in dict.fromkeys((raw, raw.rstrip('.,;!?'))):
            spoken = spoken_address(address)
            if spoken and re.search(r'(?<!\w)' + re.escape(spoken.casefold()) + r'(?!\w)', planned):
                return spoken + raw.removeprefix(address)
        return raw

    return COMPACT_OBSERVATION.sub(expand, observed)
