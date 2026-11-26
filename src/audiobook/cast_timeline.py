"""Source-time anchors for applying delivery state without reordering the book."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
import re

from .core import digest


MONTHS = {name:number for number,name in enumerate(
    'january february march april may june july august september october november december'.split(),1)}
MONTH = '|'.join(MONTHS)
ISO_DAY = re.compile(r'\d{4}-\d{2}-\d{2}')
MONTH_DAY = re.compile(rf'(?P<month>{MONTH}) (?P<day>\d{{1,2}}),? (?P<year>\d{{4}})',re.I)
DAY_MONTH = re.compile(rf'(?P<day>\d{{1,2}}) (?P<month>{MONTH}) (?P<year>\d{{4}})',re.I)
CHAPTER_PREFIX = re.compile(r'^chapter\s+[\w ]{1,30}?\s*[:—–]\s*',re.I)
NUMBERS = {name:number for number,name in enumerate(
    'one two three four five six seven eight nine ten eleven twelve'.split(),1)} | {'a':1,'an':1}
RELATIVE_DAY = re.compile(
    rf"(?P<count>[0-9]{{1,6}}|{'|'.join(NUMBERS)}) (?P<unit>days?|weeks?) "
    r'(?P<relation>before|after) (?P<event>.+)',re.I)
EVENT_DAY = re.compile(
    r'(?:(?:on|at|during) )?(?:the )?(?:day|night|morning|afternoon|evening|dawn) of (?P<event>.+)',re.I)
AGO = re.compile(
    r'(?:(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten|several|many|few) )?'
    r'(?:moments?|hours?|days?|weeks?|months?|years?|decades?) '
    r'(?:earlier|before(?: .+)?|ago)',re.I)
FLASHBACK = re.compile(r'flashback(?:\s*[:—–]\s*(?P<caption>.+))?',re.I)
PRESENT = re.compile(r'(?:back (?:in|to)|return to) (?:the )?(?:present|now)',re.I)
EVENT_LABEL = re.compile(r"[\w][\w’' -]*")
FORWARD_DURATION = (
    rf'for the (?:next|following) (?P<count>\d{{1,6}}|{"|".join(NUMBERS)}|several|many|few|couple of) '
    r'(?P<unit>days?|weeks?|months?|years?)\b'
)
# In a fallback rule the duration must govern the spoken condition itself.
# A duration of work, travel, or an earlier memory is not a vocal direction.
SPEAKER = r"(?:she|he|they|(?-i:[A-Z][\w’'-]*)(?:\s+(?-i:[A-Z][\w’'-]*))*)"
CONDITION = (
    rf"(?:{SPEAKER}\s+(?:stammered|stuttered|could (?:barely|hardly) speak|"
    r'(?P<onset>stumbled at the (?:start|beginning) of (?:her|his|their) (?:words|sentences)))|'
    rf"(?:(?:her|his|their)|{SPEAKER}(?:’s|'s)) (?:voice|speech|throat) "
    r'(?:was|stayed|remained|grew|sounded) (?:hoarse|strained|unsteady|shaky|breathless|faint))\b'
)
FRONTED_DURATION = re.compile(rf'^\s*{FORWARD_DURATION},?\s+{CONDITION}',re.I)
TRAILING_DURATION = re.compile(rf'^\s*{CONDITION}\s+{FORWARD_DURATION}',re.I)


@dataclass(frozen=True)
class Moment:
    # An undated earlier sequence has no established position against the
    # surrounding scenes. Its own witnessed changes still have an order.
    sequence: str = ''
    day: int = 0
    marker: str = ''
    absolute: bool = False


def calendar_day(title):
    try:
        if ISO_DAY.fullmatch(title):
            return date.fromisoformat(title).toordinal()
        found = MONTH_DAY.fullmatch(title) or DAY_MONTH.fullmatch(title)
        if found:
            return date(int(found['year']),MONTHS[found['month'].casefold()],int(found['day'])).toordinal()
    except ValueError:
        pass
    return None


def event_name(match):
    return match['event'].casefold().removeprefix('the ')


def vocal_duration(witness):
    """Return an explicit forward vocal interval, with days where exact."""
    for clause in re.split(r'(?<=[.!?;])\s+', witness):
        found = FRONTED_DURATION.match(clause) or TRAILING_DURATION.match(clause)
        if not found or re.match(r'\s+(?:only )?once\b',clause[found.end():],re.I):
            continue
        count,unit = found['count'].casefold(),found['unit'].casefold()
        length = int(count) if count.isdecimal() else NUMBERS.get(count)
        if length == 0 or unit.startswith('day') and length == 1:
            continue
        multiplier = 7 if unit.startswith('week') else 1
        days = length*multiplier if length and unit.startswith(('day','week')) else None
        remainder=clause[found.end():].strip()
        onset_only=bool(found['onset'] and re.fullmatch(
            r'(?:,\s*whenever (?:she|he|they) spoke)?[.!?]?',remainder,re.I))
        return {'sha256':digest(found[0].strip().encode()),'days':days,**(
            {'changes':{'initiation':'blocked_start'}} if onset_only else {})}
    return None


def temporal_labels(analysis):
    """Corroborate unstyled named cues through another label citing the same event."""
    from .dialogue_analysis import visible_source

    quoted = {part['block'] for row in analysis.discovery['quotation_fragments'] for part in row['parts']}
    labels = {}
    events = defaultdict(set)
    named = {}
    returns = set()
    for block in analysis.document.blocks:
        if block.issue or block.role not in ('heading','body') or block.id in quoted:
            continue
        text = visible_source(block)
        if text != block.source:
            continue
        title = CHAPTER_PREFIX.sub('', ' '.join(text.split())).rstrip('.')
        labels[block.id] = title
        label = title.casefold()
        if match := EVENT_DAY.fullmatch(label) or RELATIVE_DAY.fullmatch(label):
            event = event_name(match)
            if block.role=='heading' or EVENT_LABEL.fullmatch(event):
                events[event].add(label)
                named[block.id] = event
        elif label.startswith('back '):
            returns.add(label.removeprefix('back '))
    linked = {identifier for identifier,event in named.items()
              if len(events[event])>1 or labels[identifier].casefold() in returns}
    return labels,linked


def source_time(analysis, *, unstyled=True):
    """Map each source block to a time sequence and record the transition witnesses."""
    frames = {}
    transitions = []
    previous_heading = ''
    suspended = []
    dates_by_event = {}
    active = Moment()
    labels,linked = temporal_labels(analysis) if unstyled else ({},set())
    for block in analysis.document.blocks:
        title = (labels.get(block.id) if unstyled else
                 CHAPTER_PREFIX.sub('', ' '.join(block.source.split())).rstrip('.'))
        heading = block.role=='heading'
        label = title.casefold() if title is not None else ''
        kind = None
        reference = None
        if title is not None and not block.issue and block.role in ('heading','body'):
            flash = FLASHBACK.fullmatch(label) if heading or unstyled else None
            dated = (flash['caption'] or title) if flash else title
            if (heading or unstyled) and (day:=calendar_day(dated)) is not None:
                kind = 'calendar_day'
                if flash:
                    suspended.append((previous_heading,active))
                active = Moment(day=day,marker=block.id,absolute=True)
            elif suspended and PRESENT.fullmatch(label):
                kind = 'return'
                _,parent = suspended[0]
                active = Moment(parent.sequence,parent.day,block.id,parent.absolute)
                suspended.clear()
            elif (heading or unstyled) and suspended and label.startswith('back ') and (
                match:=next((index for index in range(len(suspended)-1,-1,-1)
                             if suspended[index][0]==label.removeprefix('back ')),None)
            ) is not None:
                kind = 'return'
                _,parent = suspended[match]
                active = Moment(parent.sequence,parent.day,block.id,parent.absolute)
                del suspended[match:]
            elif (heading or block.id in linked) and (named:=EVENT_DAY.fullmatch(label)):
                kind = 'named_time'
                base = dates_by_event.setdefault(event_name(named),
                    Moment(active.sequence,active.day,block.id,active.absolute))
                active = Moment(base.sequence,base.day,block.id,base.absolute)
                reference = base.marker
            elif (heading or block.id in linked) and (relative:=RELATIVE_DAY.fullmatch(label)):
                kind = 'relative_day'
                name = event_name(relative)
                base = dates_by_event.setdefault(name,Moment(block.id,marker=block.id))
                count = relative['count']
                days = int(count) if count.isdecimal() else NUMBERS[count]
                if relative['unit'].startswith('week'):
                    days *= 7
                day = base.day + (days if relative['relation']=='after' else -days)
                if base.sequence!=active.sequence or day<active.day:
                    suspended.append((previous_heading,active))
                active = Moment(base.sequence,day,block.id,base.absolute)
                reference = base.marker
            elif (flash if heading or unstyled else label=='flashback') or (
                AGO.fullmatch(label) and (heading or len(label.split())<=4 and
                                         (not unstyled or label.endswith((' earlier',' ago',' before'))))
            ):
                kind = 'earlier_sequence'
                suspended.append((previous_heading,active))
                active = Moment(block.id,marker=block.id)
        frames[block.id] = active
        if kind:
            transitions.append({'kind':kind,'block':block.id,'sha256':digest(block.source.encode()),
                                **({'ordinal':active.day} if kind=='calendar_day' else {}),
                                **({'reference_block':reference} if reference and reference!=block.id else {})})
        if heading or unstyled and kind:
            previous_heading = label
    return frames,transitions
