"""Recognize alternate transcript notation at exact Game Interface transitions."""
import re

from .cast_displays import LABEL_PROTECTED, ROLE
from .core import digest
from .interface_readings import detailed_progression, progression
from .speech_compare import comparison_tokens
from .typed_readings import PROGRESSION_KINDS, expand


RANK_DASH = re.compile(r'(?<=[0-9])[ \t]*[-–—][ \t]*(?=[0-9])')


def transition_sources(job):
    if not job['plan'].get('full_cast'):
        return {}
    return {block['id']:block['source'] for block in job['document']['blocks']
            if block['role']=='body' and not block.get('issue')
            and ('->' in block['source'] or '→' in block['source'])
            and not any(span['kind'] in LABEL_PROTECTED
                        for span in block['locator'].get('inline_semantics',()))}


def printed_transition(source):
    """Return the spoken connector's position in a complete typed reading."""
    prepared,edits = expand(source,kinds=PROGRESSION_KINDS,progression=True)
    if len(edits)==1:
        edit = edits[0]
        start,reading,kind = edit['input_start'],edit['spoken'],edit['kind']
    elif not edits and (display:=progression(source) or detailed_progression(source)):
        match,reading = display
        start,kind = match.start(),'display_progression'
        prepared = source[:start]+reading+source[match.end():]
    else:
        return None
    left,connector,_ = reading.partition(' to ')
    if connector:
        return prepared,len(comparison_tokens(source[:start]+left)),kind
    return None


def transition_observation(unit, observed, sources):
    """Keep both endpoints and the complete printed reading at the connector."""
    cast = unit.get('cast',{})
    spans = cast.get('evidence',())
    if cast.get('speaker')!=ROLE or len(spans)!=1:
        return observed,None
    span, = spans
    block = span['block']
    if block not in sources:
        return observed,None
    source = sources[block]
    printed = source.strip()
    if (span.get('start')!=len(source)-len(source.lstrip()) or span.get('end')!=len(source.rstrip())
            or span.get('sha256')!=digest(printed.encode())):
        return observed,None
    if not (reading:=printed_transition(printed)):
        return observed,None
    prepared,index,kind = reading
    expected = comparison_tokens(unit['text'])
    if expected!=comparison_tokens(prepared) or expected[index:index+1]!=['to']:
        return observed,None
    heard = comparison_tokens(observed)
    if kind in ('rarity_transition','display_progression') and heard==expected[:index]+['#2']+expected[index+1:]:
        form = 'numeral_at_connector'
    elif (kind=='rank_transition' and heard==expected[:index]+expected[index+1:]
          and comparison_tokens(RANK_DASH.sub(' to ',observed))==expected):
        form = 'dash_between_ranks'
    else:
        return observed,None
    return unit['text'],{'block':block,'source_sha256':span['sha256'],
                         'kind':kind,'transcribed_form':form}
