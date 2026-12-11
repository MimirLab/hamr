"""Prepare the speech payload while retaining the source's typography."""
from bisect import bisect_left
from difflib import SequenceMatcher
import re

from .core import Error


REVISION = 3
QUOTE_RETAKE_FIELDS = ('unwrapped_quote_voice_sha256','narrated_repeat_voice_sha256')
COUNT_RETAKE_FIELD = 'counted_beat_voice_sha256'
COPULA_RETAKE_FIELD = 'predicative_copula_voice_sha256'
INTERFACE_RARITY_RETAKE_FIELD = 'interface_rarity_voice_sha256'
PARENTHETICAL_RETAKE_FIELD = 'parenthetical_voice_sha256'
WORD_JOINERS = "\ufeff\u2060"
PUNCTUATION_LAYOUT = re.compile(r'(?<![\ufeff\u2060 \u200a])[\ufeff\u2060 \u200a]++[—…]')
DROP_JOINERS = str.maketrans('', '', WORD_JOINERS)


def clean(job, text):
    if job.get('speech_text_revision') not in (1,2,3) or not any(mark in text for mark in WORD_JOINERS):
        return text
    return PUNCTUATION_LAYOUT.sub(lambda match: match[0].translate(DROP_JOINERS), text)


def attach_counted_beats(units, decisions):
    """Bind source-marked counts to ordinary narration without changing its first reading."""
    owned = {row['block']: row for row in decisions if row.get('source_counted_beats')}
    if not owned:
        return
    for unit in units:
        cast = unit.get('cast')
        if cast and (cast.get('speaker') != 'narrator' or cast.get('kind') != 'narration'):
            continue
        spans = {}
        ambiguous = set()
        text = unit['text']
        for source in unit['sources']:
            row = owned.get(source)
            if row is None:
                continue
            reading = row.get('spoken_prefix', '') + row['spoken']
            for span in row['source_counted_beats']:
                printed = span['source']
                if reading.count(printed) != 1 or text.count(printed) != 1:
                    continue
                if cast and not any(part['block'] == source
                                    and printed in reading[part['start']:part['end']]
                                    for part in cast.get('reading_parts', ())):
                    continue
                start = text.index(printed)
                location = (start, start + len(printed))
                if location in spans:
                    ambiguous.add(location)
                spans[location] = span['reading']
        if selected := [[start, end, spans[start, end]] for start, end in sorted(spans.keys()-ambiguous)]:
            unit['counted_beat_spans'] = selected


def counted_beat_losses(unit, first, second):
    """Find source count values that both readers missed at the same anchored position."""
    from .speech_compare import comparison_tokens, notation_observation

    spans = unit.get('counted_beat_spans')
    if not spans or unit.get('performance'):
        return []
    text = unit['text']
    expected = comparison_tokens(text)

    def missing(observation):
        heard = comparison_tokens(notation_observation(text, observation))
        edits = SequenceMatcher(None, expected, heard, autojunk=False).get_opcodes()
        positions = set()
        for index, (operation, start, end, first, last) in enumerate(edits):
            if operation not in ('replace', 'delete') or any(not token.startswith('#') for token in expected[start:end]):
                continue
            left = edits[index-1] if index else None
            right = edits[index+1] if index+1 < len(edits) else None
            before = left[2]-left[1] if left and left[0] == 'equal' else 0
            after = right[2]-right[1] if right and right[0] == 'equal' else 0
            if before+after < 2 or (start > 0 and not before) or (end < len(expected) and not after):
                continue
            positions.update(i for i in range(start, end) if expected[i] not in heard[first:last])
        return positions

    shared = missing(first) & missing(second)
    if not shared:
        return []
    result = []
    for start, end, _ in spans:
        before = comparison_tokens(text[:start])
        values = comparison_tokens(text[start:end])
        after = comparison_tokens(text[end:])
        if expected == before+values+after and shared.intersection(range(len(before),len(before)+len(values))):
            result.append([start,end])
    return result


def counted_beat_variant(unit, sites):
    """Spell out the count at each supported source span while preserving canonical words."""
    from .speech_compare import comparison_tokens

    readings = {(start,end): text for start,end,text in unit.get('counted_beat_spans',())}
    if not sites or any(tuple(site) not in readings for site in sites):
        return ''
    original = text = unit['text']
    right = len(original)
    for start, end in sorted(sites,reverse=True):
        if not 0 <= start < end <= right:
            return ''
        text = text[:start] + readings[start,end] + text[end:]
        right = start
    return text if text != original and comparison_tokens(text)==comparison_tokens(original) else ''


def copula_losses(unit, missing):
    """Locate a contracted copula omitted at the same word site by both readers."""
    from .speech_compare import PREDICATIVE_COPULA, comparison_tokens

    if not missing or unit.get('performance') or unit.get('reaction') or unit.get('fragment_echo'):
        return []
    text = unit['text']
    expected = comparison_tokens(text)
    spans = []
    for match in PREDICATIVE_COPULA.finditer(text):
        before = comparison_tokens(text[:match.end(1)])
        after = comparison_tokens(text[match.end():])
        site = (len(before),len(before)+1,())
        if before and after and site in missing and expected==[*before,'is',*after]:
            spans.append(list(match.span()))
    return spans


def copula_variant(unit, spans):
    """Expand only selected, unambiguous copulas in the synthesis request."""
    from .speech_compare import PREDICATIVE_COPULA, comparison_tokens

    original = unit['text']
    planned = {match.span():match[1]+' is' for match in PREDICATIVE_COPULA.finditer(original)}
    sites = [tuple(span) for span in spans]
    if not sites or len(set(sites))!=len(sites) or any(site not in planned for site in sites):
        return ''
    text = original
    for start,end in sorted(sites,reverse=True):
        text = text[:start]+planned[start,end]+text[end:]
    return text if comparison_tokens(text)==comparison_tokens(original) else ''


def standalone_interface_grade(unit, part, span, printed, observed):
    from .cast_displays import RANKING_ENTRY
    from .speech_compare import comparison_tokens, notation_observation
    from .spoken_forms import number

    entry = RANKING_ENTRY.fullmatch(printed)
    grade = re.search(r' \(([A-Z])\)$', printed)
    if not entry or not grade or part['start']<span['start'] or part['end']!=span['end']:
        return None
    text = unit['text']
    piece = printed[part['start']-span['start']:]
    name = entry['name'].strip()
    named_grade = f'{name} ({grade[1]})'
    expected = {named_grade} if piece==named_grade else set()
    if piece==printed and entry['ordinal']:
        expected.add(f"Number {number(int(entry['ordinal']))}, {named_grade}")
    if text not in expected:
        return None
    heading = text[:-len(grade[0])]
    before = comparison_tokens(heading)
    field = comparison_tokens(grade[1])
    alternate = f'{heading}. {grade[1]}.'
    if (not field or comparison_tokens(text)!=before+field
            or comparison_tokens(alternate)!=before+field):
        return None
    if observed is not None and comparison_tokens(notation_observation(text,observed))!=before:
        return None
    return {'block':span['block'],'source_sha256':span['sha256'],
            'token_range':[len(before),len(before)+len(field)]},alternate


def interface_rarity_recovery(job, unit, observed=None):
    """Separate a missing grade or rarity from its exact printed interface label."""
    from .cast_displays import LABEL_PROTECTED, ROLE
    from .core import digest
    from .display_speech_qa import full_source
    from .interface_readings import ABILITY_RARITY_HEADING, label_words
    from .speech_compare import comparison_tokens, notation_observation

    cast = unit.get('cast',{})
    if (cast.get('speaker')!=ROLE or not cast.get('reading_parts')
            or any(unit.get(flag) for flag in ('performance','reaction','fragment_echo','quote_timing'))):
        return None
    part = cast['reading_parts'][0]
    block = next((row for row in job['document']['blocks'] if row['id']==part['block']),None)
    if (not block or block['role']!='body' or block.get('issue') or any(
            row['kind'] in LABEL_PROTECTED for row in block['locator'].get('inline_semantics',()))):
        return None
    evidence = cast.get('evidence')
    if not evidence:
        source = block['source']
        if (cast.get('kind')!='displayed_speech' or len(cast['reading_parts'])!=1
                or unit.get('sources')!=[block['id']] or part['start']
                or part['end'] not in (len(source),len(unit['text']))):
            return None
        # Older targeted repairs recorded offsets in the normalized reading.
        # Rebuild the whole span only when the literal field yields that reading.
        printed = source.strip()
        start = len(source)-len(source.lstrip())
        end = len(source.rstrip())
        span = {'block':block['id'],'start':start,'end':end,'sha256':digest(printed.encode())}
        return standalone_interface_grade(unit,span,span,printed,observed)
    span = evidence[0]
    if span['block']!=part['block']:
        return None
    printed = full_source(span,{block['id']:block['source']})
    if not printed:
        return None
    if len(cast['reading_parts'])==len(cast['evidence'])==1 and (
            grade:=standalone_interface_grade(unit,part,span,printed,observed)):
        return grade
    if part['start'] or not (match:=ABILITY_RARITY_HEADING.fullmatch(printed)):
        return None
    text = unit['text']
    heading = text[:part['end']]
    if not heading or text[len(heading):len(heading)+1] not in ('',' '):
        return None
    title, mode, rarity = (match[name] for name in ('title','mode','rarity'))
    rarity = label_words(rarity)
    if heading not in (printed,f'{title} ({mode}), {rarity}.'):
        return None
    tail = text[len(heading):]
    before = comparison_tokens(f'{title} {mode}')
    field = comparison_tokens(rarity)
    after = comparison_tokens(tail)
    alternate = f'{title}, {mode}. {rarity}.'+tail
    if (after[:len(field)]==field or comparison_tokens(text)!=before+field+after
            or comparison_tokens(alternate)!=before+field+after):
        return None
    if observed is not None and comparison_tokens(notation_observation(text,observed))!=before+after:
        return None
    return {'block':span['block'],'source_sha256':span['sha256'],
            'token_range':[len(before),len(before)+len(field)]},alternate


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


def parenthetical_losses(unit, first, second):
    """Locate an entire bracketed aside missed by both independent observations."""
    from .qa import content_gaps
    from .speech_compare import comparison_tokens

    text = unit['text']
    shared = {tuple(row['expected_token_range']) for row in content_gaps(text,first)} & {
        tuple(row['expected_token_range']) for row in content_gaps(text,second)}
    spans = []
    for match in re.finditer(r'\([^()\n]+\)|\[[^\[\]\n]+\]',text):
        before = len(comparison_tokens(text[:match.start()]))
        end = before+len(comparison_tokens(match[0]))
        if (before,end) in shared:
            spans.append(list(match.span()))
    return spans


def parenthetical_variant(unit, spans):
    """Use spoken comma boundaries at verified aside locations in the TTS request."""
    from .speech_compare import comparison_tokens

    text = original = unit['text']
    valid = {match.span() for match in re.finditer(r'\([^()\n]+\)|\[[^\[\]\n]+\]',text)}
    sites = [tuple(span) for span in spans]
    if not sites or len(set(sites))!=len(sites) or any(site not in valid for site in sites):
        return ''
    for start,end in sorted(sites,reverse=True):
        text = text[:start]+', '+text[start+1:end-1].strip()+', '+text[end:]
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\s+,', ',', text)
    text = re.sub(r',\s*([,.;:!?])',r'\1',text)
    return text if comparison_tokens(original)==comparison_tokens(text) else ''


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

    if not unit.get('cast',{}).get('speaker','').startswith('character:') or unit.get('performance'):
        return None
    if not (variant:=quote_variant(job,unit)) or variant[0]!=QUOTE_RETAKE_FIELDS[0]:
        return None
    planned = comparison_tokens(unit['text'])
    if (2<=len(planned)<=6 and planned[0]!=planned[1] and planned[0].isalpha()
            and comparison_tokens(variant[1])==planned and comparison_tokens(observed)==planned[1:]):
        return variant
    return None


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
