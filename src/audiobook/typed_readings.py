"""Small, explicit written forms with exact offsets into the text they edit."""
import re

from .spoken_forms import ABILITY_RARITY, identifier, number, roman

LEFT = r'(?<![\w./:@#$+-])(?<![0-9],)'
RIGHT = r'(?!\w|[./:@-]\w|\$)'
AMOUNT = r'[+-]?(?:[1-9][0-9]{0,2}(?:,[0-9]{3}){1,2}\.[0-9]{1,12}|[0-9]{1,9}(?:\.[0-9]{1,12})?)'
UNITS = {'mL': 'milliliter', '°C': 'degree Celsius', '°F': 'degree Fahrenheit'}
CLOCK_LABEL = r'(?:departure|arrival)(?: time)?|clock reads'
CLOCK = r'(?i:' + CLOCK_LABEL + r')(?:\s*:\s*|\s+)(?:[01]?[0-9]|2[0-3]):[0-5][0-9]'
CLOCK_END = RIGHT + r'(?!\s+(?:UTC|GMT|ratio|seconds?|minutes?|milliseconds?|hours?)\b)'
CLOCK_SPACE = r'[ \t\u00a0\u202f]'
CLOCK_DESIGNATOR = re.compile(rf"{CLOCK_SPACE}+o['’]clock(?!\w)",re.I)
# A recognizer can put a sentence stop between an explicit clock label and
# its value. The cue must be immediately adjacent to the value in its text.
CLOCK_OBSERVATION = re.compile(r'\b((?i:departure time|arrival time|clock reads)(?:[,:]\s*|\.\s+|\s+))'
                               r'([01]?[0-9]|2[0-3])[.:]?([0-5][0-9])' + CLOCK_END)
ARROW = r'[ \t]*(?:->|→)[ \t]*'
ROW_END = r'(?=[ \t]*[.!?]?[ \t]*(?:\n|$))'
ROMAN_VALUE = r'[IVXLCDM]{1,8}'
LABELLED_COUNT = r'(?:0|[1-9][0-9]{0,8})[ \t]+[a-z]{2,24}'
RARITY_TAG = rf'\[{ABILITY_RARITY}\]'
PROGRESSIONS = (
    ('rank_transition', LEFT + ROMAN_VALUE + ARROW + ROMAN_VALUE + ROW_END),
    ('count_transition', LEFT + LABELLED_COUNT + ARROW + LABELLED_COUNT + ROW_END),
    ('rarity_transition',
     rf"(?<=\w)[ \t]+{RARITY_TAG}{ARROW}[^\W\d_][\w’'() \t-]{{0,79}}?{RARITY_TAG}" + ROW_END),
)
PROGRESSION_KINDS = {kind for kind,_ in PROGRESSIONS}
FORMS = (
    ('room_identifier', r'\b[Rr]oom\s+0[0-9]{1,11}' + RIGHT),
    ('clock_time', r'\b' + CLOCK + CLOCK_END),
    ('literal_clock', LEFT + r'(?:[01][0-9]|2[0-3]):[0-5][0-9]' + RIGHT),
    ('currency_symbol', LEFT + r'\$' + AMOUNT + RIGHT + r'(?![,.][0-9])'),
    ('measurement', LEFT + AMOUNT + r'[^\S\n]*(?:mL|°[CF])' + RIGHT),
    ('decimal_precision', LEFT + r'[+-]?[0-9]{1,9}\.[0-9]{0,11}0' + RIGHT + r'(?!,[0-9])'),
    ('task_label', LEFT + r'TODO' + RIGHT),
)
READINGS = re.compile('|'.join(f'(?P<{kind}>{pattern})' for kind,pattern in FORMS))
PROGRESSION_READINGS = re.compile('|'.join(f'(?P<{kind}>{pattern})' for kind,pattern in (*PROGRESSIONS,*FORMS)))


def decimal(raw):
    sign = 'minus ' if raw.startswith('-') else 'plus ' if raw.startswith('+') else ''
    whole, dot, fraction = raw.lstrip('+-').replace(',', '').partition('.')
    if len(whole) > 1 and whole.startswith('0'):
        spoken = identifier(whole)
    else:
        value = int(whole)
        parts = []
        for scale, label in ((10**9, 'billion'), (10**6, 'million'), (10**3, 'thousand')):
            group, value = divmod(value, scale)
            if group:
                parts.append(number(group) + ' ' + label)
        if value or not parts:
            parts.append(number(value))
        spoken = ' '.join(parts)
    return sign + spoken + (' point ' + identifier(fraction) if dot else '')


def clock_words(hour, minute, *, has_designator=False):
    minutes = int(minute)
    if minutes == 0:
        return number(int(hour)) + ('' if has_designator else ' o’clock')
    return number(int(hour)) + (' oh ' if minutes < 10 else ' ') + number(minutes)


def clock_seconds_words(hour, minute, seconds):
    count = int(seconds)
    unit = 'second' if count==1 else 'seconds'
    return f'{clock_words(hour,minute)} and {number(count)} {unit}'


def clock_observation(text):
    return CLOCK_OBSERVATION.sub(lambda m: m[1] + clock_words(m[2],m[3]), text)


def arrow_transition(kind, raw):
    before,after = re.split(ARROW,raw,maxsplit=1)
    if kind=='rarity_transition':
        label,later = after.rsplit('[',1)
        earlier,later = before.strip()[1:-1],later[:-1]
        return f', {earlier}, to {label.rstrip()}, {later}', {'from':earlier,'to':later}
    if kind=='count_transition':
        left,first_unit = before.split()
        right,last_unit = after.split()
        singular,plural = sorted((first_unit,last_unit),key=len)
        if first_unit!=last_unit and plural not in (singular+'s',singular+'es'):
            return None
        return (f'{decimal(left)} {first_unit} to {decimal(right)} {last_unit}',
                {'from':int(left),'to':int(right),'from_unit':first_unit,'to_unit':last_unit})
    left,right = roman(before),roman(after)
    if left is None or right is None or len(before)==len(after)==1:
        return None
    return f'{decimal(str(left))} to {decimal(str(right))}', {'from':left,'to':right}


def render(kind, raw):
    if kind in PROGRESSION_KINDS:
        return arrow_transition(kind,raw)
    if kind == 'room_identifier':
        label, digits = raw.split()
        return label + ' ' + identifier(digits), {'digits': digits}
    if kind == 'clock_time':
        label, hour, minute = re.fullmatch(r'(.*?)([0-9]{1,2}):([0-9]{2})', raw).groups()
        cue = label.rstrip(' :')
        if cue.lower() in ('departure','arrival'):
            cue += ' time'
        return cue + (' ' if cue.lower()=='clock reads' else ', ') + clock_words(hour,minute), {'hour': hour, 'minute': minute}
    if kind == 'literal_clock':
        hour, minute = raw.split(':')
        return identifier(hour) + ' colon ' + identifier(minute), {'hour_field': hour, 'minute_field': minute}
    if kind == 'currency_symbol':
        return 'dollar sign ' + decimal(raw[1:]), {'amount': raw[1:], 'symbol': '$'}
    if kind == 'measurement':
        amount, unit = re.fullmatch(r'(' + AMOUNT + r')\s*(mL|°[CF])', raw).groups()
        first, space, rest = UNITS[unit].partition(' ')
        plural = '' if amount.lstrip('+-') == '1' else 's'
        return decimal(amount) + ' ' + first + plural + space + rest, {'amount': amount, 'unit': unit}
    if kind == 'task_label':
        return 'to-do', {'label': raw}
    return decimal(raw), {'number': raw}


def expand(text, protected=(), kinds=None, *, task_label=False, progression=False):
    protected = [*protected, *(match.span() for match in re.finditer(r'(?i)\b(?:https?://|www\.)\S+', text))]
    out, edits = [], []
    cursor = output_pos = 0
    patterns = PROGRESSION_READINGS if progression else READINGS
    for match in patterns.finditer(text):
        a, b = match.span()
        if (kinds is not None and match.lastgroup not in kinds or
                match.lastgroup=='task_label' and not task_label or
                any(a < end and b > start for start, end in protected)):
            continue
        if match.lastgroup in PROGRESSION_KINDS:
            line_end = text.find('\n',b)
            line = text[text.rfind('\n',0,a)+1:line_end if line_end>=0 else len(text)]
            if line.count('->')+line.count('→')!=1:
                continue
        if (reading:=render(match.lastgroup,match[0])) is None:
            continue
        value,fields = reading
        out.extend((text[cursor:a], value))
        start = output_pos + (a - cursor)
        output_pos = start + len(value)
        edits.append({'kind': match.lastgroup, 'input_start': a, 'input_end': b,
                      'output_start': start, 'output_end': output_pos, 'source': match[0], 'spoken': value,
                      'fields': fields})
        cursor = b
    out.append(text[cursor:])
    return ''.join(out), edits
