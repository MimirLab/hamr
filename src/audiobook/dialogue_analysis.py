"""Source-preserving observations for whole-book speaker attribution."""

from dataclasses import dataclass, field
import re

from .core import key


DELIMITERS = {'“':'”', '‘':'’', '«':'»', '‹':'›', '"':'"', "'":"'"}


def source_turn_id(source_sha256, parts):
    """An original occurrence keeps its identity when readings are normalized."""
    return key([source_sha256,parts])[:24]


@dataclass(frozen=True)
class Quotation:
    start: int
    end: int
    depth: int
    parent_start: int | None
    continued_at: tuple[int, ...] = ()
    mixed_delimiters: bool = False


@dataclass
class QuoteScan:
    quotations: list[Quotation] = field(default_factory=list)
    unresolved: list[dict] = field(default_factory=list)


def quotations(text):
    """Observe nested and continuing quotes at original Unicode offsets.

    This recognizes punctuation. Speaker evidence establishes whether a range
    represents dialogue, a cited title, a term, or somebody quoting earlier words.
    """
    result = QuoteScan()
    stack = []
    line_has_text = False
    backslashes = 0
    for position, character in enumerate(text):
        escaped = bool(backslashes % 2)
        backslashes = backslashes + 1 if character == '\\' else 0
        if character == '\n':
            line_has_text = False
            continue
        at_line_start = not line_has_text
        line_has_text = line_has_text or not character.isspace()
        if escaped:
            continue
        before = text[position-1] if position else ''
        after = text[position+1] if position+1 < len(text) else ''
        if character in ("'", '’') and before.isalnum() and after.isalnum():
            continue
        closes = bool(stack and character == stack[-1]['closing'])
        mixed = False
        if stack and character == '"' and stack[-1]['closing'] == '”' and before in '.!?,;:':
            paragraph_end = text.find('\n\n', position)
            paragraph_end = len(text) if paragraph_end < 0 else paragraph_end
            # A real closing curly quote distinguishes a nested straight quote.
            mixed = text.find('”', position+1, paragraph_end) < 0
            closes = closes or mixed
        if closes:
            opening = stack.pop()
            result.quotations.append(Quotation(
                opening['start'], position+1, len(stack), stack[-1]['start'] if stack else None,
                tuple(opening['continued_at']), mixed))
            continue
        if character not in DELIMITERS:
            continue
        if character in ('"', "'") and (before.isalnum() or before in ('′', '″')):
            # Word apostrophes and measurement marks do not open speech.
            continue
        if stack and at_line_start and character == stack[-1]['opening'] and character not in ('"', "'"):
            stack[-1]['continued_at'].append(position)
            continue
        stack.append({'opening':character, 'closing':DELIMITERS[character], 'start':position,
                      'continued_at':[]})
    result.quotations.sort(key=lambda quote:(quote.start, -quote.end))
    result.unresolved = [{'start':opening['start'], 'end':len(text), 'reason':'unclosed_quotation'}
                         for opening in stack]
    return result


def direct_evidence(text, quotes, cue_pattern, actor_pattern):
    """Link a quote to an adjacent authored reporting mention, outside quotes."""
    before = re.compile(r'(?<!\w)(?P<actor>'+actor_pattern+r')\s+(?P<verb>'+cue_pattern+r')\s*[:,]\s*$')
    after = re.compile(r'\s*,?\s*(?P<actor>'+actor_pattern+r')\s+(?P<verb>'+cue_pattern+r')(?!\w)')
    inverted = re.compile(r'\s*,?\s*(?P<verb>'+cue_pattern+r')\s+(?P<actor>'+actor_pattern+r')(?!\w)')
    outer = [quote for quote in quotes if quote.depth==0]
    found = []
    for index,quote in enumerate(outer):
        previous = outer[index-1].end if index else 0
        following = outer[index+1].start if index+1<len(outer) else len(text)
        prefix = text[previous:quote.start].rsplit('\n\n',1)[-1]
        suffix = text[quote.end:following].split('\n\n',1)[0]
        prefix_match = before.search(prefix)
        suffix_match = after.match(suffix) or inverted.match(suffix)
        # Postposed reporting owns the preceding quote. A new preposed clause
        # immediately before the next quote supplies that next turn's anchor.
        match = suffix_match or prefix_match
        if match is None:
            continue
        offset = quote.end if suffix_match else quote.start-len(prefix)
        first,last = match.span('actor')
        report_first = min(match.start('actor'),match.start('verb'))
        report_last = match.end()
        if suffix_match:
            report_last += len(re.match(r'\s*[,.;:!?—–]*',suffix[report_last:])[0])
        found.append({'quote':quote, 'actor':match['actor'], 'verb':match['verb'],
                      'mention_start':offset+first, 'mention_end':offset+last,
                      'reporting_start':offset+report_first,'reporting_end':offset+report_last,
                      'basis':'explicit_reporting_clause'})
    return found


def discover(document, initial_roles, reporting_rules):
    """Discover explicit speaking identities over the entire source edition."""
    from .performance import CONTEXT_VERSION, attribution_actor

    recipes,cue_pattern,_ = reporting_rules
    roles = {identifier:dict(role) for identifier,role in initial_roles.items()}
    observations = []
    turns = {}
    unresolved = []
    groups = []
    pending = []
    scene = 0
    previous_chapter = None
    for block in document.blocks:
        chapter = block.locator.get('chapter_id') or block.chapter
        boundary = (chapter!=previous_chapter or block.role in ('scene_break','heading')
                    or bool(re.fullmatch(r'(?:\*\s*){3,}',block.source.strip())))
        if boundary:
            if pending:
                groups.append((scene,pending))
                pending = []
            scene += 1
        previous_chapter = chapter
        if block.role!='body' or block.issue:
            continue
        pending.append(block)
    if pending:
        groups.append((scene,pending))
    for scene,blocks in groups:
        text = '\n\n'.join(block.source for block in blocks)
        locations = []
        position = 0
        for block in blocks:
            locations.append((block,position,position+len(block.source)))
            position += len(block.source)+2
        scan = quotations(text)
        def parts_for(quote):
            return [{'block':block.id,'start':max(start,quote.start)-start,'end':min(end,quote.end)-start}
                    for block,start,end in locations if start<quote.end and quote.start<end]
        turn_ids = {}
        for quote in scan.quotations:
            if quote.depth:
                continue
            parts = parts_for(quote)
            identifier = source_turn_id(document.source_sha256,parts)
            turn_ids[quote.start,quote.end] = identifier
            turns[identifier] = {'id':identifier,'scene':scene,'parts':parts,'speaker':None,
                                 'kind':'quotation','continued':bool(quote.continued_at),
                                 'mixed_delimiters':quote.mixed_delimiters}
        for issue in scan.unresolved:
            for block,start,end in locations:
                if start<=issue['start']<end:
                    unresolved.append({'block':block.id,'start':issue['start']-start,'end':len(block.source),
                                       'reason':issue['reason']})
        for observed in direct_evidence(text,scan.quotations,cue_pattern,attribution_actor(CONTEXT_VERSION)):
            quote = observed['quote']
            parts = parts_for(quote)
            mention = next(((block,start) for block,start,end in locations
                            if start<=observed['mention_start'] and observed['mention_end']<=end),None)
            if not parts or mention is None:
                continue
            block,start = mention
            observations.append({**observed,'block':block.id,'scene':scene,'parts':parts,
                                 'turn':turn_ids[quote.start,quote.end],
                                 'reporting_parts':[{'block':item.id,
                                    'start':max(first,observed['reporting_start'])-first,
                                    'end':min(last,observed['reporting_end'])-first}
                                    for item,first,last in locations
                                    if first<observed['reporting_end'] and observed['reporting_start']<last],
                                 'actor':' '.join(observed['actor'].split()),
                                 'mention_start':observed['mention_start']-start,
                                 'mention_end':observed['mention_end']-start})

    names = {}
    pronouns = {'he','she','they','i','we','you','it'}
    for observed in observations:
        label = observed['actor']
        folded = label.casefold()
        if folded in pronouns:
            continue
        nominal = label[:1].islower() or folded.startswith(('the ','a ','an ','my ','your ','his ','her ','our ','their '))
        scope = observed['scene'] if nominal else None
        names.setdefault((folded,scope),label)

    bindings = {}
    for (folded,scope),label in sorted(names.items(),key=lambda item:(item[0][0],str(item[0][1]))):
        candidates = [identifier for identifier,role in roles.items() if folded in {
            value.casefold() for value in [role['label'],*role.get('aliases',[])]}]
        if len(candidates)==1:
            identifier = candidates[0]
        else:
            identifier = 'character:'+key([document.source_sha256,folded,scope])[:24]
            role = roles.setdefault(identifier,{'id':identifier,'label':label})
            if role.get('label')==identifier:
                role['label'] = label
            role['aliases'] = list(dict.fromkeys([*role.get('aliases',[]),label]))
            role.setdefault('discovery','explicit_reporting_clause')
            role.setdefault('scope_scene',scope)
        bindings[folded,scope] = identifier

    spans = {}
    mentions = []
    for observed in observations:
        folded = observed['actor'].casefold()
        identifier = bindings.get((folded,None)) or bindings.get((folded,observed['scene']))
        if identifier is None:
            for part in observed['parts']:
                unresolved.append({**part,'reason':'unresolved_reporting_mention','mention':observed['actor']})
            continue
        for part in observed['parts']:
            spans.setdefault(part['block'],[]).append({
                'start':part['start'],'end':part['end'],'speaker':identifier,'basis':observed['basis'],
                'delivery':recipes.get(observed['verb']),
                'turn':observed['turn'],
                'mention':{'block':observed['block'],'start':observed['mention_start'],'end':observed['mention_end']}})
        turns[observed['turn']].update(kind='dialogue',speaker=identifier,basis=observed['basis'],
            surface_label=observed['actor'],delivery=recipes.get(observed['verb']),
            mention={'block':observed['block'],'start':observed['mention_start'],'end':observed['mention_end']})
        for part in observed['reporting_parts']:
            spans.setdefault(part['block'],[]).append({
                'start':part['start'],'end':part['end'],'speaker':'narrator','basis':'reporting_clause',
                'reported_turns':[observed['turn']]})
        mentions.append({'block':observed['block'],'start':observed['mention_start'],
                         'end':observed['mention_end'],'entity':identifier})
    mentions = list({(row['block'],row['start'],row['end'],row['entity']):row for row in mentions}.values())
    # A reporting mention between two quotation fragments can own one logical
    # turn. Keep that relationship separate from the narrator's intervening
    # words and from each immutable quotation occurrence.
    grouped = {}
    for fragment in turns.values():
        fragment['turn'] = None
        if fragment['speaker'] is None:
            continue
        mention = fragment['mention']
        anchor = (fragment['scene'],mention['block'],mention['start'],mention['end'],fragment['speaker'])
        grouped.setdefault(anchor,[]).append(fragment)
    dialogue_turns = []
    for fragments in grouped.values():
        parts = [part for fragment in fragments for part in fragment['parts']]
        identifier = source_turn_id(document.source_sha256,parts)
        for fragment in fragments:
            fragment['turn'] = identifier
        dialogue_turns.append({'id':identifier,'speaker':fragments[0]['speaker'],'scene':fragments[0]['scene'],
                               'fragments':[fragment['id'] for fragment in fragments],'parts':parts})
    for owned in spans.values():
        for span in owned:
            if 'turn' in span:
                span['fragment'] = span['turn']
                span['turn'] = turns[span['fragment']]['turn']
            if 'reported_turns' in span:
                span['reported_turns'] = list(dict.fromkeys(turns[item]['turn'] for item in span['reported_turns']))
    return {'roles':roles,'spans':spans,'mentions':mentions,'unresolved':unresolved,
            'quotation_fragments':list(turns.values()),'dialogue_turns':dialogue_turns}
