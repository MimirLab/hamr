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
SPEECH_SEPARATOR = r'[ \t,.:]+'
PARTIAL_SEPARATOR = re.compile(SPEECH_SEPARATOR + 'slash' + SPEECH_SEPARATOR, re.I)
SPOKEN_DOT = SPEECH_SEPARATOR + 'dot' + SPEECH_SEPARATOR
HOST_DOT = re.compile(SPOKEN_DOT, re.I)
PARTIAL_ADDRESS = re.compile(
    rf'(?<![\w@])(?P<scheme>https?|h[- \t]t[- \t]t[- \t]p(?:[- \t]s)?)'
    rf'{SPEECH_SEPARATOR}colon{SPEECH_SEPARATOR}slash{SPEECH_SEPARATOR}slash{SPEECH_SEPARATOR}'
    rf'(?P<host>{LABEL}(?:(?:\.|{SPOKEN_DOT}){LABEL})+)'
    rf'(?P<tail>(?:{SPEECH_SEPARATOR}slash{SPEECH_SEPARATOR}[a-z0-9._~%-]+(?:[ \t]+[0-9]+)?)*)'
    r'(?![\w-])',
    re.I | re.ASCII,
)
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


DIGITS = {identifier(str(digit)):str(digit) for digit in range(10)}
DIGIT_WORD = '(?:'+'|'.join(DIGITS)+')'
STANDALONE_NUMBERED_ADDRESS = re.compile(
    rf'(?P<scheme>h t t p(?: s)?) colon slash slash (?P<host>(?:w w w|{LABEL})(?: dot {LABEL})+) '
    rf'slash (?P<slug>[a-z]{{1,64}}) (?P<spoken_digits>{DIGIT_WORD}(?: {DIGIT_WORD}){{0,11}})')


def numbered_address_observation(expected, observed):
    planned = re.sub(r'\W+', ' ', expected.casefold()).strip()
    match = STANDALONE_NUMBERED_ADDRESS.fullmatch(planned)
    if match is None:
        return observed

    scheme = match['scheme'].replace(' ','')
    scheme_pattern = '(?:'+scheme+'|'+r'[- \t]+'.join(scheme)+')'
    host_parts = [r'(?:www|w[- \t]+w[- \t]+w)' if label=='w w w' else re.escape(label)
                  for label in match['host'].split(' dot ')]
    host_pattern = (rf'(?:[ \t]*\.[ \t]*|{SPOKEN_DOT})').join(host_parts)
    digit_words = match['spoken_digits'].split()
    numeral = ''.join(DIGITS[word] for word in digit_words)
    suffix = '(?:'+numeral+'|'+r'[ \t-]+'.join(digit_words)+')'
    label = r'(?P<label>[a-z]{1,64}(?:[ \t]+[a-z]{1,64})?)'
    heard = re.fullmatch(
        rf'{scheme_pattern}{SPEECH_SEPARATOR}colon{SPEECH_SEPARATOR}slash{SPEECH_SEPARATOR}'
        rf'slash{SPEECH_SEPARATOR}{host_pattern}{SPEECH_SEPARATOR}slash{SPEECH_SEPARATOR}'
        rf'{label}[ \t]+{suffix}[ \t.,!?]*',observed.strip(),re.I | re.ASCII)
    if heard and ''.join(heard['label'].lower().split())==match['slug']:
        return expected
    return observed


def compact_observation(expected, observed):
    """Recover compact address spellings with every planned component present."""
    formatted = numbered_address_observation(expected,observed)
    if formatted!=observed:
        return formatted
    planned = re.sub(r'\W+', ' ', expected.casefold())
    if 'colon slash slash' not in planned:
        return observed

    def exact_reading(raw):
        for address in dict.fromkeys((raw, raw.rstrip('.,;!?'))):
            spoken = spoken_address(address)
            if spoken and re.search(r'(?<!\w)' + re.escape(spoken.casefold()) + r'(?!\w)', planned):
                return spoken + raw.removeprefix(address)
        return None

    def partial_readback(match):
        scheme = re.sub(r'[- \t]', '', match['scheme'])
        host = HOST_DOT.sub('.', match['host'])
        path = re.sub(r'[ \t]+(?=[0-9])', '', PARTIAL_SEPARATOR.sub('/', match['tail']))
        return exact_reading(f'{scheme}://{host}{path}') or match[0]

    observed = COMPACT_OBSERVATION.sub(lambda match: exact_reading(match[0]) or match[0], observed)
    return PARTIAL_ADDRESS.sub(partial_readback, observed)
