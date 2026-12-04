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
PARTS = re.compile(rf'(?:(?P<domain>{DOMAIN})[ \t]*[–—-][ \t]*)?'
                   rf'(?P<rarity>{RARITY})(?:[ \t]+\((?P<grade>[A-Z])\))?')
ANNOUNCEMENT = re.compile(r'Skill (?:learned|evolved|up)!',re.I)
TITLE = re.compile(r"[^\W\d_][\w’'() \t-]{0,119}")


def label_words(label):
    match = PARTS.fullmatch(label)
    if not match:
        return label
    value = match['rarity']
    if value.endswith('+'):
        value = value[:-1] + ' plus'
    return ', '.join(part for part in (match['domain'],value,match['grade']) if part)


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


def readings(source):
    offset = 0
    for piece in source.splitlines(keepends=True):
        line = piece.rstrip('\r\n')
        if '->' in line or '→' in line:
            pairs = [change] if (change:=progression(line)) else []
        else:
            pairs = []
            for match in STANDALONE.finditer(line):
                value = label_words(match['label'])
                if match['old_rank']:
                    rank = roman(match['old_rank'])
                    if rank is None:
                        continue
                    value += ', '+decimal(str(rank))
                tail = line[match.end():].lstrip()
                punctuation = '.' if match['colon'] or not tail else ('' if tail[0] in ',.!?;…[' else ',')
                pairs.append((match,', '+value+punctuation))
        for match,value in pairs:
            start,end = match.span()
            yield offset+start,offset+end,value
        offset += len(piece)


def is_skill_announcement(source):
    """Recognize a printed announcement followed by a complete, typed display row."""
    lines = source.strip().splitlines()
    if len(lines)!=2 or not ANNOUNCEMENT.fullmatch(lines[0].strip()):
        return False
    row = lines[1].strip()
    edits = list(readings(row))
    return bool(edits and TITLE.fullmatch(row[:edits[0][0]])
                and not row[edits[-1][1]:].strip(' .!?'))
