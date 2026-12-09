"""Read structured labels and progressions inside game-interface passages."""
import re

from .spoken_forms import ABILITY_RARITY, roman
from .typed_readings import ARROW, ROMAN_VALUE, decimal


RARITY = rf'(?:{ABILITY_RARITY}|Mythic\+?)'
DOMAIN = r'(?:Earth|Mortal)'
QUALIFIED = rf'(?:{DOMAIN}[ \t]*[–—-][ \t]*)?{RARITY}(?:[ \t]+\([A-Z]\))?'
LABEL = rf'(?:{QUALIFIED}|Active|Passive|Signature)'
START = r'(?<=[\w)\]])[ \t]+'
END = r'(?=[ \t]*[.!?]?[ \t]*$)'
BEFORE = rf'\[(?P<before>{QUALIFIED})\]'
AFTER = rf'\[(?P<after>{QUALIFIED})\]'
OLD_RANK = rf'[ \t]+(?P<old_rank>{ROMAN_VALUE})'
NEW_RANK = rf'[ \t]+(?P<new_rank>{ROMAN_VALUE})'
NAMED = re.compile(START + BEFORE + rf'(?:{OLD_RANK})?' + ARROW +
                   rf"(?P<title>[^\W\d_][\w’'() \t-]{{0,119}}?)[ \t]+{AFTER}" +
                   rf'(?:{NEW_RANK})?' + END)
INLINE = re.compile(START + rf'\[(?P<before>{QUALIFIED}){ARROW}(?P<after>{QUALIFIED})\]' + END)
RANKED = re.compile(START + BEFORE + OLD_RANK + ARROW + rf'(?P<new_rank>{ROMAN_VALUE})' + END)
STANDALONE = re.compile(START + rf'\[(?P<label>{LABEL})\](?:{OLD_RANK}{END})?' +
                        r'(?P<colon>:)?(?=[ \t,.!?;…]|$)')
MASTERY = r'(?:[A-Z][a-z]+[ \t]+){1,2}Mastery'
DETAILED_LABEL = rf'{QUALIFIED}(?:[ \t]*[-–—][ \t]*{MASTERY})?(?:[ \t]+{ROMAN_VALUE})?'
DETAILED_PARTS = re.compile(rf'(?P<label>{QUALIFIED})(?:[ \t]*[-–—][ \t]*(?P<mastery>{MASTERY}))?'
                            rf'(?:[ \t]+(?P<rank>{ROMAN_VALUE}))?')
DETAILED_BEFORE = rf'\[[ \t]*(?P<before>{DETAILED_LABEL})[ \t]*'
DETAILED_AFTER = rf'(?P<after>{DETAILED_LABEL})[ \t]*\]'
PADDED_BRACKETS = re.compile(r'\[[ \t]|[ \t]\]')
DETAILED_CHANGES = (
    re.compile(START + DETAILED_BEFORE + ARROW + DETAILED_AFTER + END),
    re.compile(START + DETAILED_BEFORE + r'\]' + ARROW +
               rf"(?P<title>[^\W\d_][\w’'() \t-]{{0,119}}?)[ \t]+\[[ \t]*" +
               DETAILED_AFTER + END),
)
DETAILED_STANDALONE = re.compile(START + rf'\[[ \t]*(?P<label>{DETAILED_LABEL}|{LABEL}|Signature Skill)[ \t]*\]'
                                 rf'(?:{OLD_RANK}{END})?(?P<colon>:)?(?=[ \t,.!?;…]|$)')
CLAIM_STATUS = re.compile(r'^[ \t]*(?:(?:You have entered(?: a)? safe zone)(?P<gap>[ \t]+)|'
                          r'Faction:[ \t]*)(?P<value>\[unclaimed\])(?=[ \t]*[.!?]?[ \t]*$)',re.I)
EMPTY_LABEL = r'(?:Class|Spirit (?:Tool|Weapon)|Titles?|Laws?)'
EMPTY_FIELD = re.compile(rf'^[ \t]*(?P<label>{EMPTY_LABEL}):[ \t]*'
                         r'(?P<value>N/A)(?=[ \t]*[.!?]?[ \t]*$)',re.I)
PARTS = re.compile(rf'(?:(?P<domain>{DOMAIN})[ \t]*[–—-][ \t]*)?'
                   rf'(?P<rarity>{RARITY})(?:[ \t]+\((?P<grade>[A-Z])\))?')
ANNOUNCEMENT = re.compile(r'Skill (?:learned|evolved|up)!',re.I)
EVOLUTION_REQUIREMENTS = re.compile(r'Skill evolution requirements met!',re.I)
TITLE = re.compile(r"[^\W\d_][\w’'() \t-]{0,119}")
TITLE_WORD = r"[A-Z][\w’'\-]*"
TITLE_NAME = rf"{TITLE_WORD}(?:[ \t]+(?:of|the|and|for|in|to|{TITLE_WORD})){{0,8}}"
ABILITY_RARITY_HEADING = re.compile(
    rf'(?P<title>{TITLE_NAME})[ \t]+\((?P<mode>Active|Passive)\)[ \t]+\[(?P<rarity>{RARITY})\]')
TITLE_PREFIX = r'(?:(?:Soul Weapon|Class Skill|Skill Learned|(?P<affliction>You have been afflicted by)):[ \t]+)?'
RANK_TITLE = re.compile(
    rf'^[ \t]*{TITLE_PREFIX}{TITLE_NAME}(?:,?[ \t]+(?P<volume>Vol\.?))?(?P<rank_gap>[ \t]+)(?P<rank>[IVXL]{{1,8}})'
    rf'(?P<suffix>[ \t]+\((?P<value>{LABEL}|[A-Z])\))?(?:[ \t]+\[{LABEL}\])?{END}')
CLASS_RANK = re.compile(rf'^[ \t]*Class:[ \t]+{TITLE_NAME}(?P<field>[ \t]+\((?P<rank>{ROMAN_VALUE})\)){END}')
LEVEL_RANK = re.compile(rf'\b(?i:level)[ \t]+(?P<rank>{ROMAN_VALUE})'
                        r'(?=[ \t]*(?:[.!?,;:]|$)|[ \t]+or[ \t]+(?:above|below|higher|lower)\b)')
PRINTED_MARK = re.compile(r'\b[Aa] single[ \t]+(?P<mark>!)[ \t]+(?:denotes|indicates|marks)\b')
COUNT_PAIR = r'(?P<done>0|[1-9][0-9]{0,5})[ \t]*/[ \t]*(?P<total>[1-9][0-9]{0,5})'
COMPLETION_COUNTER = re.compile(
    r'[ \t]*(?P<parenthesis>\()?(?:(?:objectives?|prerequisites?)[ \t]+'
    r'(?:met|complete[d]?|fulfilled)[ \t]*:[ \t]*|clearance objectives?(?:[ \t]*:[ \t]*|[ \t]+)|'
    r'(?P<suffix>objectives?[ \t]*:[ \t]*))'
    rf'(?P<count>{COUNT_PAIR})(?(suffix)[ \t]+met)(?(parenthesis)\))[.!]?[ \t]*',re.I)
BARE_COUNTER = re.compile(rf'[ \t]*\((?P<count>{COUNT_PAIR})\)[.!]?[ \t]*')
CLEARANCE_TASK = re.compile(r'[ \t]*(?:clearance (?:conditions?|objectives?):[ \t]*|'
                            r'(?:slay|defeat|kill)[ \t]+)[^\W\d_][^\n\r]{0,159}',re.I)


def label_words(label):
    match = PARTS.fullmatch(label)
    if not match:
        return label
    value = match['rarity']
    if value.endswith('+'):
        value = value[:-1] + ' plus'
    return ', '.join(part for part in (match['domain'],value,match['grade']) if part)


def detailed_words(label):
    if not (parts := DETAILED_PARTS.fullmatch(label)):
        return label
    rank = roman(parts['rank']) if parts['rank'] else None
    if parts['rank'] and rank is None:
        return None
    return ', '.join(value for value in (
        label_words(parts['label']),parts['mastery'],decimal(str(rank)) if rank is not None else None) if value)


def progression(line):
    """Match one complete progression, leaving unrecognized arrows in place."""
    if line.count('->')+line.count('→')!=1:
        return None
    for pattern in (NAMED,INLINE,RANKED):
        if not (match:=pattern.search(line)):
            continue
        fields = match.groupdict()
        ranks = {name:roman(raw) for name in ('old_rank','new_rank') if (raw:=fields.get(name))}
        if None in ranks.values():
            return None
        if (pattern is NAMED and not ranks and re.fullmatch(ABILITY_RARITY,fields['before'])
                and re.fullmatch(ABILITY_RARITY,fields['after'])):
            return None  # The existing written-form reader handles simple pairs.
        left = label_words(fields['before'])
        if 'old_rank' in ranks:
            left += ', '+decimal(str(ranks['old_rank']))
        right = ', '.join(value for value in (fields.get('title','').strip(),
                          label_words(fields['after']) if 'after' in fields else '',
                          decimal(str(ranks['new_rank'])) if 'new_rank' in ranks else '') if value)
        return match, f', {left} to {right}'
    return None


def detailed_progression(line):
    if line.count('->')+line.count('→')!=1:
        return None
    for pattern in DETAILED_CHANGES:
        if match := pattern.search(line):
            fields = (match['before'],match['after'])
            if not PADDED_BRACKETS.search(match[0]) and not any(
                    DETAILED_PARTS.fullmatch(field).group('mastery','rank')!=(None,None) for field in fields):
                return None
            left,right = map(detailed_words,fields)
            if left is None or right is None:
                return None
            title = match.groupdict().get('title')
            if title:
                right = f'{title}, {right}'
            return match,f', {left} to {right}'
    return None


def status_fields(line):
    if claim := CLAIM_STATUS.match(line):
        start,end = claim.span('value')
        boundary = ', ' if claim['gap'] else ''
        punctuation = '' if line[end:].strip() else '.'
        yield claim.start('gap') if claim['gap'] else start,end,boundary+line[start+1:end-1]+punctuation
    if empty := EMPTY_FIELD.match(line):
        yield *empty.span('value'),'N A'+('' if line[empty.end():].strip() else '.')


def heading_fields(line, *, affliction_ranks=False):
    def close(end):
        return '' if line[end:].strip() else '.'

    class_heading = CLASS_RANK.match(line)
    title_heading = RANK_TITLE.match(line) if class_heading is None else None
    if class_heading:
        if (rank:=roman(class_heading['rank'])) is not None:
            start,end = class_heading.span('field')
            yield start,end,', '+decimal(str(rank))+close(end)
    elif title_heading:
        if (rank:=roman(title_heading['rank'])) is not None:
            if title_heading['volume']:
                yield *title_heading.span('volume'),'Volume'
            start,end = title_heading.span('rank')
            if affliction_ranks and title_heading['affliction'] and not title_heading['volume']:
                yield title_heading.start('rank_gap'),end,', rank '+decimal(str(rank))+close(end)
            else:
                yield start,end,decimal(str(rank))+close(end)
            if title_heading['suffix']:
                start,end = title_heading.span('suffix')
                yield start,end,', '+label_words(title_heading['value'])+close(end)
    for match in LEVEL_RANK.finditer(line):
        if (not title_heading or match.span('rank')!=title_heading.span('rank')) and (rank:=roman(match['rank'])) is not None:
            yield *match.span('rank'),decimal(str(rank))
    for match in PRINTED_MARK.finditer(line):
        yield *match.span('mark'),'exclamation mark'


def completion_counts(source, *, after_task=False, explicit_total=False):
    """Read completed and total counts from an identified objective display."""
    offset = 0
    separator = ' out of ' if explicit_total else ' of '
    for piece in source.splitlines(keepends=True):
        line = piece.rstrip('\r\n')
        counter = COMPLETION_COUNTER.fullmatch(line)
        if counter is None and after_task:
            counter = BARE_COUNTER.fullmatch(line)
        if counter and int(counter['done'])<=int(counter['total']):
            start,end = counter.span('count')
            yield offset+start,offset+end,decimal(counter['done'])+separator+decimal(counter['total'])
        after_task = bool(CLEARANCE_TASK.fullmatch(line))
        offset += len(piece)


def readings(source, *, headings=False, details=False, affliction_ranks=False):
    offset = 0
    for piece in source.splitlines(keepends=True):
        line = piece.rstrip('\r\n')
        has_arrow = '->' in line or '→' in line
        if has_arrow:
            change = progression(line)
            if change is None and details:
                change = detailed_progression(line)
            pairs = [change] if change else []
        else:
            pairs = []
            pattern = DETAILED_STANDALONE if details else STANDALONE
            for match in pattern.finditer(line):
                value = detailed_words(match['label']) if details else label_words(match['label'])
                if value is None:
                    continue
                if match['old_rank']:
                    rank = roman(match['old_rank'])
                    if rank is None:
                        continue
                    value += ', '+decimal(str(rank))
                tail = line[match.end():].lstrip()
                punctuation = '.' if match['colon'] or not tail else ('' if tail[0] in ',.!?;…[' else ',')
                pairs.append((match,', '+value+punctuation))
        changes = [(*match.span(),value) for match,value in pairs]
        if headings and not has_arrow:
            changes.extend(heading_fields(line,affliction_ranks=affliction_ranks))
        if details and not has_arrow:
            changes.extend(status_fields(line))
        for start,end,value in sorted(changes):
            yield offset+start,offset+end,value
        offset += len(piece)


def is_skill_announcement(source, *, details=False):
    """Recognize a printed announcement followed by a complete, typed display row."""
    lines = source.strip().splitlines()
    if len(lines)!=2 or not ANNOUNCEMENT.fullmatch(lines[0].strip()):
        return False
    row = lines[1].strip()
    edits = list(readings(row,details=details))
    return bool(edits and TITLE.fullmatch(row[:edits[0][0]])
                and not row[edits[-1][1]:].strip(' .!?'))


def is_detailed_skill_change(header, source):
    """Recognize an announcement and a complete upgrade printed on distinct rows."""
    header = header.strip()
    row = source.strip()
    if not (ANNOUNCEMENT.fullmatch(header) or EVOLUTION_REQUIREMENTS.fullmatch(header)):
        return False
    change = detailed_progression(row)
    return bool(change and re.fullmatch(TITLE_NAME,row[:change[0].start()])
                and not row[change[0].end():].strip(' .!?'))
