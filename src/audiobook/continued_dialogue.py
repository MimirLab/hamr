"""Render one attributed thought and keep its original listening order."""
import re
import subprocess
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import accumulate, pairwise
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from . import full_cast, performance, quote_timing, speech_text
from .backend import validate_pcm, validate_request
from .boundaries import sentence_spans
from .core import Block, Error, RATE, atomic, digest, fault, key, loadjson, writejson
from .dialogue_actions import DASH_ASIDE
from .pronunciation import MASKED_LETTER, MASKED_LETTER_READINGS, words
from .source_projection import SpanProjection


REVISION = 28
QUIET_PEAK = 32
CUT_GUARD = RATE * 12 // 1000
TOKEN_WINDOW = RATE * 80 // 1000
VALLEY_PEAK = 128
VALLEY_RMS = 64
VALLEY_MAX_STEP = 32
VALLEY_FLANK = RATE // 10
FLOOR_RADIUS = RATE * 36 // 1000
FLOOR_PEAK = 64
FLOOR_RMS = 20
FLOOR_SEAM_PEAK = 4
REJECTED_SIGNAL = {'invalid_pcm','take_duration','silent_take','clipped_take','take_pacing'}
FRONTED_CLAUSE = re.compile(r'^(?:before|when|while|whenever|until|unless|if|once|after|as soon as|'
                            r'although|even though|even if|provided that)\s+\w',re.IGNORECASE)
FIRST_PERSON = re.compile(r"^[\"“]?I(?:\s|['’](?:m|d|ll|ve)\b)")
DEAR_ADDRESS = re.compile(r'(?i:(?:my )?dear)\s+(.+),')
POLITE_CONDITIONAL = re.compile(r'if you please,\s+(.+),',re.I)
SENTENCE_END = re.compile(r'''(?:[!?]|(?<!\.)\.)["”]?$''')
INTERRUPTING_DASH = r'(?:--|—|–)'
INTERRUPTED_END = re.compile(INTERRUPTING_DASH+r'$')
CONTINUED_START = re.compile(INTERRUPTING_DASH+r'\s*(?=[a-z])')
PRINTED_PICKUP = re.compile(INTERRUPTING_DASH+r'\s*(?=[^\W\d_])')
NARRATOR_PICKUP = re.compile(r'^(?:and|or|but|as|when|while|before|after|until|because)\s+\w')


def independently_directed(unit, *, require_complete=True):
    boundary = unit.get('delivery_boundary')
    return (any(unit.get(name) for name in ('performance','performance_candidate','performance_state',
                 'quote_timing','reaction','reactions_after','fragment_echo','literal_repeat',
                 'protected_counts','authored_pause_samples'))
            or boundary=='authored_lines' or require_complete and boundary=='incomplete'
            or unit['cast'].get('delivery') or unit['cast'].get('shared_dialogue'))


def bound_spoken_quote(unit, turns, quotes):
    cast = unit['cast']
    identifiers = cast.get('source_turns',())
    if len(identifiers)!=1 or not (turn:=turns.get(identifiers[0])) or turn['speaker']!=cast['speaker']:
        return None
    parts = [{field:part[field] for field in ('block','start','end')} for part in cast.get('evidence',())]
    if not parts:
        return None
    for identifier in turn['fragments']:
        quote = quotes.get(identifier,{})
        if (parts==quote.get('parts') and quote.get('speaker')==cast['speaker']
                and not any(quote.get(field) for field in ('continued','mixed_delimiters','shared_dialogue','spoken_form'))):
            return turn,quote
    return None


def direct_spoken_turn(unit, turns, quotes, *, attached=False):
    if (bound:=bound_spoken_quote(unit,turns,quotes)) and (attached or len(bound[0]['fragments'])==1):
        turn,quote = bound
        if quote.get('basis') in ('explicit_reporting_clause','direct_attribution'):
            return turn
    return None


def complete_quote_text(text, *, nested=False):
    """Use the source parser's paired delimiters and lexical apostrophes."""
    from .dialogue_analysis import DELIMITERS, quotations

    text = text.strip()
    if len(text)<3 or DELIMITERS.get(text[0])!=text[-1]:
        return ''
    scan = quotations(text)
    quotes = [quote for quote in scan.quotations if not nested or not quote.depth]
    if scan.unresolved or len(quotes)!=1:
        return ''
    quote, = quotes
    if quote.mixed_delimiters or quote.start!=0 or quote.end!=len(text):
        return ''
    return text[1:-1].strip()


def interrupted_text(first, second, revision, *, verified_pickup=False, resumed=False,
                     attached=False, continues_after_report=False):
    if revision>=10:
        left,right = (complete_quote_text(unit['text']) for unit in (first,second))
    else:
        left,right = (unit['text'].strip().strip('“”"').strip() for unit in (first,second))
        if any(mark in left+right for mark in '“”"'):
            return None
    if resumed:
        left = CONTINUED_START.sub('',left,count=1)
    pickup = PRINTED_PICKUP if attached else CONTINUED_START
    if not (INTERRUPTED_END.search(left) and (verified_pickup or pickup.match(right))):
        return None
    left = INTERRUPTED_END.sub('—',left)
    right = pickup.sub('',right,count=1)
    if (not words(left) or not words(right) or len(list(sentence_spans(left)))!=1
            or not attached and len(list(sentence_spans(right)))!=1):
        return None
    tail = INTERRUPTED_END.sub('—',right)
    return [left,tail[:-1]+'.' if tail.endswith(',') and not continues_after_report else tail]


def exchange_source(window, block_order):
    if (len({unit.get('chapter_id') or unit['chapter'] for unit in window})!=1
            or len({unit['language'] for unit in window})!=1
            or any(unit.get('cast',{}).get('shared_dialogue') for unit in window)):
        return None
    rows = [unit['cast'].get('reading_parts',()) for unit in window]
    source = [part for row in rows for part in row]
    if any(not row for row in rows) or any(p['block'] not in block_order or p['start']>=p['end'] for p in source):
        return None
    if any((block_order[a['block']],a['end'])>(block_order[b['block']],b['start'])
           or block_order[b['block']]-block_order[a['block']]>1 for a,b in pairwise(source)):
        return None
    return source


def parenthetical_links(plan, revision):
    """Bind source-proven replies to their printed ranges before slicing the actor take."""
    fragments = {row['id']:row for row in plan['full_cast']['quotation_fragments']}
    qualified = [row for row in fragments.values() if row.get('spoken_interruption')]
    if not qualified:
        return
    units = plan['utterances']
    block_order = {row['block']:index for index,row in enumerate(plan.get('decisions',()))}

    def locator(parts):
        return tuple((part['block'],part['start'],part['end']) for part in parts)

    located = defaultdict(list)
    for index,unit in enumerate(units):
        cast = unit['cast']
        if cast['kind']=='dialogue' and cast.get('evidence'):
            located[locator(cast['evidence'])].append((index,unit))
    for follow in qualified:
        relation = follow['spoken_interruption']
        lead = fragments[relation['from']]
        replies = [fragments[identifier] for identifier in relation['replies']]
        cited = [lead,*replies,follow]
        matches = [located.get(locator(fragment['parts']),[]) for fragment in cited]
        if any(len(match)!=1 for match in matches):
            continue
        ordered = [match[0] for match in matches]
        if any(before[0]>=after[0] for before,after in pairwise(ordered)):
            continue
        if any(unit['cast']['speaker']!=quote['speaker'] or unit['cast'].get('source_turns')!=[quote['turn']]
               for (_,unit),quote in zip(ordered,cited,strict=True)):
            continue
        (start,first),*inside,(stop,second) = ordered
        if independently_directed(first) or independently_directed(second):
            continue
        parts = interrupted_text(first,second,revision,verified_pickup=True,
                                 resumed=bool(lead.get('spoken_interruption')))
        if not parts or not (source:=exchange_source(units[start:stop+1],block_order)):
            continue
        inserted = {index for index,_ in inside}
        turns = {reply['turn'] for reply in replies}
        if any(unit['cast']['speaker']!=full_cast.NARRATOR
               or not set(unit['cast'].get('reported_turns',()))<=turns
               for index,unit in enumerate(units[start+1:stop],start+1) if index not in inserted):
            continue
        witnesses = [{'utterance':unit['id'],'turn':reply['turn'],'speaker':reply['speaker']}
                     for (_,unit),reply in zip(inside,replies,strict=True)]
        yield first,second,{'turn':lead['turn'],'actor_turns':[lead['turn'],follow['turn']],
                            'parts':parts,'source':source,
                            'interjections':[{**witnesses[0],'replies':witnesses,
                                'inserted_utterances':[unit['id'] for unit in units[start+1:stop]]}]}


def explicit_interruption(speech, index, units, turns, quotes):
    """Verify a resumed A–B–A thought with a reported A and a named interruption by B."""
    if not 0<index<len(speech)-3:
        return None
    _,prior = speech[index-1]
    _,first = speech[index]
    middle,reply = speech[index+1]
    stop,second = speech[index+2]
    _,following = speech[index+3]
    spans = [bound_spoken_quote(unit,turns,quotes) for unit in (prior,first,reply,second,following)]
    if not all(spans):
        return None
    (named,anchor),(lead,start),(interrupting,inside),(pickup,end),(later,confirmation) = spans
    if (len({turn['scene'] for turn,_ in spans})!=1 or named!=lead
            or lead['speaker']!=pickup['speaker'] or interrupting['speaker']!=later['speaker']
            or len({lead['id'],interrupting['id'],pickup['id'],later['id']})!=4
            or any(quote.get('basis')!='explicit_reporting_clause' for quote in (anchor,inside,confirmation))
            or any(quote.get('basis')!='contextual_speaker' for quote in (start,end))):
        return None
    beginning = next((row for row in start.get('candidates',()) if row['speaker']==lead['speaker']),{})
    if not any(item['kind']=='continued_after_report' and item['turn']==anchor['id']
               for item in beginning.get('evidence',())):
        return None
    returning = next((row for row in end.get('candidates',()) if row['speaker']==pickup['speaker']),{})
    anchored = {(item['turn'],item['side']) for item in returning.get('evidence',())
                if item['kind']=='alternating_turn'
                and set(item['distinct_roles'])=={lead['speaker'],interrupting['speaker']}}
    if not {(inside['id'],'before'),(confirmation['id'],'after')}<=anchored or stop!=middle+2:
        return None
    tag = units[middle+1]
    mention = inside.get('mention')
    if (tag['cast'].get('reported_turns')!=[interrupting['id']] or not mention
            or not any(part['block']==mention['block'] and part['start']<=mention['start']<mention['end']<=part['end']
                       for part in tag['cast']['evidence'])):
        return None
    actor = words(inside.get('surface_label',''))
    report = words(tag['text'])
    if not actor or report not in (['interrupted',*actor],[*actor,'interrupted']):
        return None
    return lead,interrupting,pickup


def alternating_pickup(unit, reply, following, turns, quotes):
    """Confirm an unnamed pickup against the printed interrupter on both sides."""
    resume = bound_spoken_quote(unit,turns,quotes)
    interruption = bound_spoken_quote(reply,turns,quotes)
    anchor = bound_spoken_quote(following,turns,quotes)
    if (not (resume and interruption and anchor) or interruption[0]['speaker']!=anchor[0]['speaker']
            or anchor[0]['scene']!=resume[0]['scene'] or len(resume[0]['fragments'])!=1
            or anchor[1]['basis']!='explicit_reporting_clause' or resume[1]['basis']!='contextual_speaker'):
        return None
    roles = {resume[0]['speaker'],interruption[0]['speaker']}
    candidate = next((row for row in resume[1].get('candidates',()) if row['speaker']==unit['cast']['speaker']),{})
    evidence = {(item['turn'],item['side']) for item in candidate.get('evidence',())
                if item['kind']=='alternating_turn' and set(item['distinct_roles'])==roles}
    if {(interruption[1]['id'],'before'),(anchor[1]['id'],'after')}<=evidence:
        return resume[0]
    return None


def cross_speaker_links(plan, revision=REVISION, *, reports_before=(), reports_after=()):
    """Connect an explicitly broken thought while keeping the interjecting turn independent."""
    from .dialogue_interjections import completes_phrase

    cast = plan.get('full_cast',{})
    turns = {turn['id']:turn for turn in cast.get('dialogue_turns',())}
    quotes = {quote['id']:quote for quote in cast.get('quotation_fragments',())}
    completions = {quote['turn'] for quote in quotes.values() if quote.get('phrase_completion')}
    block_order = {row['block']:index for index,row in enumerate(plan.get('decisions',()))}
    units = plan['utterances']
    speech = [(index,unit) for index,unit in enumerate(units) if unit.get('cast',{}).get('kind')=='dialogue']
    for index,((start,first),(middle,reply),(stop,second)) in enumerate(zip(speech,speech[1:],speech[2:])):
        a,b,c = (unit['cast']['speaker'] for unit in (first,reply,second))
        if a!=c or a==b or independently_directed(first) or independently_directed(second):
            continue
        before = first['id'] in reports_before
        after = second['id'] in reports_after
        attached = before or after
        if not (parts:=interrupted_text(first,second,revision,attached=attached,continues_after_report=after)):
            continue
        if revision>=21 and (completions.intersection(second['cast'].get('source_turns',())) or completes_phrase(
                parts[0],complete_quote_text(reply['text']),complete_quote_text(second['text']))):
            continue
        verified = [direct_spoken_turn(unit,turns,quotes,attached=linked)
                    for unit,linked in ((first,before),(reply,False),(second,after))]
        if before and all(verified[:2]) and not verified[2] and index+3<len(speech):
            verified[2] = alternating_pickup(second,reply,speech[index+3][1],turns,quotes)
        if not all(verified) and not attached:
            verified = revision>=14 and explicit_interruption(speech,index,units,turns,quotes)
        if not verified or not all(verified) or len({turn['scene'] for turn in verified})!=1:
            continue
        lead,interruption,follow = (turn['id'] for turn in verified)
        if len({lead,interruption,follow})!=3:
            continue
        window = units[start:stop+1]
        if not (source:=exchange_source(window,block_order)):
            continue
        tags = [*((unit,{lead,interruption}) for unit in units[start+1:middle]),
                *((unit,{interruption,follow}) for unit in units[middle+1:stop])]
        if any(unit.get('cast',{}).get('kind')!='reporting_clause'
               or unit['cast']['speaker']!=full_cast.NARRATOR
               or not unit['cast'].get('reported_turns') or not set(unit['cast']['reported_turns'])<=allowed
               for unit,allowed in tags):
            continue
        yield first,second,{'turn':lead,'actor_turns':[lead,follow],'parts':parts,'source':source,
                            'interjections':[{'utterance':reply['id'],'turn':interruption,'speaker':b,
                                              'inserted_utterances':[unit['id'] for unit in window[1:-1]]}],
                            **({'requires_report_continuation':True} if attached else {})}


def shared_direction(first, second):
    """Reuse one bound delivery only when it has no fragment-local controls."""
    a,b = (unit.get('cast',{}).get('delivery') for unit in (first,second))
    if not a or a!=b:
        return None
    requests = []
    for unit in (first,second):
        if not unit.get('performance'):
            return None
        text,options = performance.request(unit)
        controls = {name:value for name,value in options.items() if name!='seed'}
        if text!=unit['text'] or not controls.get('instruction') or any(
                name not in ('instruction','cfg_scale','sampling') for name in controls):
            return None
        requests.append(controls)
    return requests[0] if requests[0]==requests[1] else None


def source_links(units, turns, revision):
    line_orders = {row['id']:{block:index for index,block in enumerate(row['native_continuation_blocks'])}
                   for row in turns if row.get('native_continuation_blocks')}
    for index,(first, tag, second) in enumerate(zip(units, units[1:], units[2:]),2):
        candidates = first, tag, second
        if any(unit.get('quote_timing') or unit.get('reaction') or unit.get('fragment_echo')
               or unit.get('authored_pause_samples')
               or unit.get('delivery_boundary') in ('authored_lines','incomplete')
               for unit in candidates):
            continue
        direction = shared_direction(first,second) if revision>=16 else None
        undirected = (tag,) if direction else candidates
        if any(unit.get('performance') or unit.get('performance_candidate') or unit.get('performance_state')
               or unit.get('cast',{}).get('delivery') for unit in undirected):
            continue
        a,b,c = (unit.get('cast',{}) for unit in candidates)
        if (a.get('kind'),b.get('kind'),c.get('kind'))!=('dialogue','reporting_clause','dialogue'):
            continue
        turn = a.get('source_turns',[])
        if (len(turn)!=1 or turn!=b.get('reported_turns') or turn!=c.get('source_turns')
                or a['speaker']!=c['speaker'] or a['speaker']==full_cast.NARRATOR
                or b['speaker']!=full_cast.NARRATOR
                or len({unit.get('chapter_id') or unit['chapter'] for unit in candidates})!=1
                or len({unit['language'] for unit in candidates})!=1
                or any(row.get('shared_dialogue') for row in (a,b,c))):
            continue
        parts = [row.get('reading_parts',()) for row in (a,b,c)]
        if any(not row or revision<4 and len(row)!=1 for row in parts):
            continue
        source = [part for row in parts for part in row]
        blocks = [part['block'] for part in source]
        order = {blocks[0]:0} if len(set(blocks))==1 else line_orders.get(turn[0],{})
        if any(block not in order for block in blocks):
            continue
        if any(part['start']>=part['end'] for part in source):
            continue
        if any((order[left['block']],left['end'])>(order[right['block']],right['start'])
               or revision>=4 and order[right['block']]-order[left['block']]>1
               for left,right in pairwise(source)):
            continue
        yield index,first,tag,second,turn[0],source,direction


def following_sentence(first, tag, second):
    """A complete first-person main clause following its fronted dependent clause."""
    left = first['text'].strip('“”" ')
    right = second['text']
    if (not left.endswith(',') or not FRONTED_CLAUSE.match(left)
            or not tag['text'].endswith(',') or not FIRST_PERSON.match(right)):
        return None
    head = next(sentence_spans(right),None)
    if head and SENTENCE_END.search(head['text']):
        return head
    return None


def narrator_quotation(unit):
    """Locate the spoken text within an owned quote or its projected fragment."""
    text = unit['text']
    first = len(text)-len(text.lstrip())
    last = len(text.rstrip())
    if first==last:
        return None
    opening = text[first]
    paired = complete_quote_text(text,nested=True)
    projected_head = unit['cast'].get('unpartitioned_occurrence')
    projected_end = unit['cast'].get('projected_quote_end')
    if paired:
        first += 1
        last -= 1
    elif opening in "‘'«‹":
        if not projected_head:
            return None
        first += 1
    elif opening in '“"':
        # Source-owned fragments can span native PDF lines or an earlier
        # verified sentence boundary, and so lack the closing mark here.
        first += 1
        if text[last-1] in '”"':
            last -= 1
    elif text[last-1] in '”"' or text[last-1]==projected_end:
        last -= 1
    inner = text[first:last]
    if not inner.strip() or not (paired or projected_head or projected_end) and any(mark in inner for mark in '“”"'):
        return None
    start = first+len(inner)-len(inner.lstrip())
    return start,first+len(inner.rstrip())


def narrator_sentences(text, bounds):
    """Keep a quoted sentence inside the actor's own surrounding sentence."""
    from .dialogue_analysis import quotations

    start,end = bounds
    inner = text[start:end]
    spans = list(sentence_spans(inner))
    if len(spans)<=1:
        yield from spans
        return
    nested = [(q.start-start,q.end-start) for q in quotations(text).quotations if start<=q.start<q.end<=end]
    first = 0
    for row in spans:
        last = row['end']
        printed_end = len(inner[:last].rstrip())
        if any(a<last<b or printed_end==b and inner[last:last+1].islower() for a,b in nested):
            continue
        yield {'start':first,'end':last,'text':inner[first:last].strip()}
        first = last


def narrator_thought(first, tag, second, *, polite_pickups=False, parenthetical_notes=False, names=None):
    """Read the continuing clause and locate the exact end in the original quote."""
    left_range,right_range = (narrator_quotation(unit) for unit in (first,second))
    if not left_range or not right_range:
        return None
    left = first['text'][slice(*left_range)]
    right = second['text'][slice(*right_range)]
    dash = DASH_ASIDE.fullmatch(tag['text'])
    note = False
    if parenthetical_notes and tag['cast']['kind']=='reporting_clause':
        from .dialogue_actions import parenthetical_pickup

        note = parenthetical_pickup(left,tag['text'],right,{'label':first['cast']['label']})
    if not (left.endswith(',') or dash or note) or not words(left) or not words(right):
        return None
    *_,tail = narrator_sentences(first['text'],left_range)
    left = tail['text']
    upper = not (note or right[:1].islower())
    if upper:
        person_clause = left.endswith(',') and FRONTED_CLAUSE.match(left) and FIRST_PERSON.match(right)
        named = named_addressee(left,first['cast']['speaker'],names) and FIRST_PERSON.match(right)
        polite = False
        if polite_pickups and (address:=POLITE_CONDITIONAL.fullmatch(left)):
            from .dialogue_identity import courtesy_address, person_name

            polite = courtesy_address(address[1]) or person_name(address[1])
        if not (tag['text'].endswith(',') and (person_clause or polite or named)):
            return None
    head = next(narrator_sentences(second['text'],right_range),None)
    if not head or upper and not SENTENCE_END.search(head['text']):
        return None
    if dash and not left.endswith((',', '—', '--')):
        left += '—'
    start = left_range[0]+tail['start'] if tail['start'] else 0
    end = right_range[0]+head['end'] if head['end']<len(right) else len(second['text'])
    return [left,head['text']],start,end


def named_addressee(text, speaker, names):
    from .dialogue_identity import normalize_name

    if names and text.endswith(','):
        owners = names.get(normalize_name(text[:-1]),())
        if len(owners)==1 and speaker not in owners:
            return owners
    return ()


def direct_address_names(roles):
    from .dialogue_identity import TITLES, normalize_name, person_name

    names = defaultdict(set)
    for role in roles:
        if role['id']==full_cast.NARRATOR:
            continue
        for label in (role['label'],*role.get('aliases',())):
            if person_name(label):
                form = normalize_name(label)
                names[form].add(role['id'])
                title,_,surname = form.partition(' ')
                if title in TITLES and surname and ' ' not in surname:
                    names[surname].add(role['id'])
    return names


def direct_address_thought(first, tag, second, names=None):
    """Attach a short direct address to the actor's existing complete request."""
    from .dialogue_identity import courtesy_address, person_name

    left = complete_quote_text(first['text'])
    if not (left.endswith(',') and tag['text'].endswith(',')):
        return None
    if address:=DEAR_ADDRESS.fullmatch(left):
        if not (courtesy_address(address[1]) or person_name(address[1])):
            return None
    elif not named_addressee(left,first['cast']['speaker'],names):
        return None
    right = complete_quote_text(second['text'],nested=True)
    if not (right and FIRST_PERSON.match(right) and SENTENCE_END.search(right)):
        return None
    # Keep a second sentence already in the actor's request intact. Adding
    # the address should never add a new generation break within that take.
    return [left,right]


def partition_following_sentences(units, turns, readings, *, whole_thought=False, polite_pickups=False,
                                  parenthetical_notes=False, names=None):
    """Keep the owned thought and neighboring sentences in separate source ranges."""
    boundaries = defaultdict(set)
    notes = set()
    for index,first,tag,second,_,_,direction in source_links(units,turns,REVISION):
        if direction:
            continue
        if any(unit.get('reactions_after') or unit.get('literal_repeat')
               or unit.get('protected_counts') for unit in (first,tag,second)):
            continue
        if whole_thought:
            if thought := narrator_thought(first,tag,second,polite_pickups=polite_pickups,
                                            parenthetical_notes=parenthetical_notes,names=names):
                _,start,end = thought
                if parenthetical_notes and tag['text'].lstrip().startswith('('):
                    notes.add(index-1)
                if start:
                    boundaries[index-2].add(start)
                if end < len(second['text']):
                    boundaries[index].add(end)
        else:
            head = following_sentence(first,tag,second)
            if head and words(second['text'][head['end']:]):
                boundaries[index].add(head['end'])
    prepared = []
    for index,unit in enumerate(units):
        if index in notes:
            unit = {**unit,'cast':{**unit['cast'],'narrator_parenthesis':True}}
        if index in boundaries:
            prepared.extend(partition_passage(unit,readings,sorted(boundaries[index]),whole_thought))
        else:
            prepared.append(unit)
    return prepared


def partition_passage(unit, readings, cuts, whole_thought):
    text = unit['text']
    cast = unit['cast']
    slices = [(part,readings[part['block']][part['start']:part['end']]) for part in cast['reading_parts']]
    joined = ' '.join(value for _,value in slices)
    if joined.split()!=text.split():
        return (unit,)
    projection = SpanProjection(text,joined)
    segments = []
    offsets = []
    for first,last in pairwise([0,*cuts,len(text)]):
        segment = text[first:last]
        start = first+len(segment)-len(segment.lstrip())
        span = projection.span(start,first+len(segment.rstrip()))
        if not span or not words(segment):
            return (unit,)
        segments.append(segment.strip())
        offsets.append(span)
    if any(joined[left[1]:right[0]].strip() for left,right in pairwise(offsets)):
        return (unit,)
    edges = [[] for _ in offsets]
    offset = 0
    for part,value in slices:
        for target,(start,end) in zip(edges,offsets,strict=True):
            a,b = max(start,offset),min(end,offset+len(value))
            if a<b:
                target.append({**part,'start':part['start']+a-offset,'end':part['start']+b-offset})
        offset += len(value)+1
    if not all(edges):
        return (unit,)
    sections = [{**unit,'text':segment,'sources':list(dict.fromkeys(row['block'] for row in edge)),
                 'cast':{**cast,'reading_parts':edge,'occurrence':key([cast['occurrence'],edge])[:24]}}
                for segment,edge in zip(segments,edges,strict=True)]
    sections[0]['cast']['unpartitioned_occurrence'] = cast['occurrence']
    if whole_thought and complete_quote_text(text,nested=True):
        sections[-1]['cast']['projected_quote_end'] = text[-1]
    for section in sections[:-1]:
        section['pause_samples'] = RATE*180//1000
    return sections


def adjacent_reading_parts(source, readings, native_blocks):
    """Keep every intervening source character or verify the physical line wrap."""
    from .pdf_layout import adjacent_native_lines

    for left,right in pairwise(source):
        a,b = left['block'],right['block']
        if a==b:
            if readings[a][left['end']:right['start']].strip():
                return False
        elif (readings[a][left['end']:].strip() or readings[b][:right['start']].strip()
                or a not in native_blocks or b not in native_blocks
                or not adjacent_native_lines(Block(**native_blocks[a]),Block(**native_blocks[b]))):
            return False
    return True


def narrator_pickups(plan, document=None):
    """Follow one printed narrator sentence around its independently spoken quotation."""
    cast = plan['full_cast']
    turns = {turn['id']:turn for turn in cast.get('dialogue_turns',())}
    quotes = {quote['id']:quote for quote in cast.get('quotation_fragments',())}
    decisions = {row['block']:row for row in plan.get('decisions',())}
    block_order = {block:index for index,block in enumerate(decisions)}
    readings = {bid:row.get('spoken_prefix','')+row['spoken'] for bid,row in decisions.items()
                if row.get('action')=='speak'}
    native_blocks = ({block['id']:block for block in document['blocks']}
                     if document and document.get('format')=='pdf' else {})
    units = plan['utterances']
    for first,spoken,last in zip(units,units[1:],units[2:]):
        a,b,c = (unit.get('cast',{}) for unit in (first,spoken,last))
        if (a.get('speaker')!=full_cast.NARRATOR or c.get('speaker')!=full_cast.NARRATOR
                or a.get('kind') not in ('narration','reporting_clause') or c.get('kind')!='narration'
                or c.get('reported_turns') or b.get('kind')!='dialogue'
                or independently_directed(first) or independently_directed(last)):
            continue
        if (not first['text'].endswith(',') or not NARRATOR_PICKUP.match(last['text'])
                or not (inner:=complete_quote_text(spoken['text'])) or not words(inner)
                or len(list(sentence_spans(inner)))!=1):
            continue
        if (not (turn:=direct_spoken_turn(spoken,turns,quotes))
                or a.get('reported_turns')!=[turn['id']]
                or a.get('exit',{}).get('reported_turns')!=[turn['id']]):
            continue
        window = (first,spoken,last)
        source = exchange_source(window,block_order)
        if (not source or not all(part['block'] in readings for part in source)
                or not adjacent_reading_parts(source,readings,native_blocks)):
            continue
        if any(' '.join(readings[p['block']][p['start']:p['end']] for p in unit['cast']['reading_parts']).split()
               !=unit['text'].split() for unit in window):
            continue
        yield first,last,{'turn':turn['id'],'parts':[first['text'],last['text']],'source':source,
                          'narrator_pickup':{'utterance':spoken['id'],'turn':turn['id'],'speaker':b['speaker']}}


def narration_spans(text):
    return list(narrator_sentences(text,(0,len(text))))


def partition_narrator_pickups(units, cast, decisions, document):
    """Isolate the interrupted sentence without moving words or source authority."""
    plan = {'utterances':units,'full_cast':cast,'decisions':decisions}
    candidates = list(narrator_pickups(plan,document))
    if not candidates:
        return units
    readings = {row['block']:row.get('spoken_prefix','')+row['spoken'] for row in decisions}
    sources = {row['id']:row['source'] for row in document['blocks']}
    projected = {}
    for first,last,_ in candidates:
        lead = narration_spans(first['text'])[-1]['start']
        stop = narration_spans(last['text'])[0]['end']
        left = partition_passage(first,readings,[lead],False) if lead else (first,)
        right = partition_passage(last,readings,[stop],False) if stop<len(last['text']) else (last,)
        if len(left)==2:
            head,report = left
            tags = first['cast']['evidence']
            def covered(part):
                bid,start,end = (part[field] for field in ('block','start','end'))
                text = sources[bid]
                end = start+len(text[start:end].rstrip())
                span = SpanProjection(text,readings[bid]).span(start,end)
                return span and any(p['block']==bid and p['start']<=span[0]<span[1]<=p['end']
                                    for p in report['cast']['reading_parts'])
            if not tags or not all(covered(part) for part in tags):
                continue
            entry,exit = (first['cast'][field] for field in ('entry','exit'))
            head['cast'].update(evidence=[],source_turns=[],reported_turns=[],entry=entry,exit=entry)
            report['cast'].update(kind='reporting_clause',entry=exit,exit=exit)
        if len(left)==(2 if lead else 1) and len(right)==(2 if stop<len(last['text']) else 1):
            projected.update({first['id']:left,last['id']:right})
    return [part for unit in units for part in projected.get(unit['id'],(unit,))]


def source_turns(plan, revision=REVISION, *, document=None):
    """Find source-owned continuations around narration or independently owned replies."""
    from .pronunciation import name_spelling_groups

    turns = plan.get('full_cast',{}).get('dialogue_turns',())
    names = direct_address_names(plan.get('full_cast',{}).get('roles',())) if revision>=27 else None
    reports_before,reports_after = set(),set()
    for _,first,tag,second,turn,source,direction in source_links(plan['utterances'],turns,revision):
        if revision>=12:
            if any(unit.get('reactions_after') or unit.get('literal_repeat') or unit.get('protected_counts')
                   for unit in (first,tag,second)):
                continue
            thought = narrator_thought(first,tag,second,polite_pickups=revision>=19,parenthetical_notes=revision>=24,
                                       names=names if revision>=28 else None)
            parts = None
            if thought and direction and thought[1]==0:
                parts = [complete_quote_text(unit['text'],nested=True) for unit in (first,second)]
            elif thought and thought[1:]==(0,len(second['text'])):
                parts = thought[0]
            elif revision>=15 and not thought:
                parts = direct_address_thought(first,tag,second,names)
            if parts and all(parts):
                edge = {'turn':turn,'reporter':tag['id'],'source':source,'parts':parts}
                if revision>=28 and (owners:=named_addressee(parts[0],first['cast']['speaker'],names)):
                    tokens = words(parts[0])
                    if len(tokens)==1:
                        printed, = tokens
                        variants = [form for form in name_spelling_groups().get(printed,())
                                    if form!=printed and not names.get(form,set())-owners]
                        if variants:
                            edge['address_forms'] = [printed,*variants]
                if revision>=24 and tag['text'].lstrip().startswith('('):
                    edge['narrator_notes'] = [tag['id']]
                if direction:
                    edge['synthesis_options'] = direction
                elif revision>=20:
                    reports_before.add(second['id'])
                    reports_after.add(first['id'])
                yield first,second,edge
            continue
        left,right = (unit['text'].strip().strip('“”"').strip() for unit in (first,second))
        dash = revision>=5 and DASH_ASIDE.fullmatch(tag['text'])
        upper = revision>=6 and not right[:1].islower() and following_sentence(first,tag,second)
        if upper and (upper['end']!=len(second['text']) or any(
                unit.get('reactions_after') or unit.get('literal_repeat') for unit in (first,tag,second))):
            upper = None
        if (not (left.endswith(',') or dash) or not (right[:1].islower() or upper)
                or any(mark in left+right for mark in '“”"')
                or not words(left) or not words(right)):
            continue
        if dash and not left.endswith((',', '—', '--')):
            left += '—'
        yield first,second,{'turn':turn,'reporter':tag['id'],'source':source,'parts':[left,right]}
    if revision>=9:
        yield from cross_speaker_links(plan,revision,reports_before=reports_before,reports_after=reports_after)
    if revision>=13 and plan.get('full_cast'):
        yield from parenthetical_links(plan,revision)
    if revision>=17 and plan.get('full_cast'):
        for first,last,edge in narrator_pickups(plan,document):
            if all(len(narration_spans(unit['text']))==1 for unit in (first,last)):
                yield first,last,edge


def cross_speaker_groups(pairs):
    """Carry compatible pickup fragments through more than one interjection."""
    after = {first['id']:(first,second,edge) for first,second,edge in pairs}
    joined = {second['id'] for _,second,edge in pairs
              if (following:=after.get(second['id'])) and edge['parts'][-1]==following[2]['parts'][0]}
    for first,second,edge in pairs:
        if first['id'] in joined:
            continue
        members = [first,second]
        while second['id'] in joined:
            first,second,next_edge = after[second['id']]
            members.append(second)
            shared = len(first['cast']['reading_parts'])
            edge = {**edge,'parts':[*edge['parts'],next_edge['parts'][-1]],
                    'actor_turns':[*edge['actor_turns'],next_edge['actor_turns'][-1]],
                    'interjections':[*edge['interjections'],*next_edge['interjections']],
                    'source':[*edge['source'],*next_edge['source'][shared:]]}
        yield members,edge


def mixed_groups(pairs, revision=REVISION):
    """Keep mutually proven reporting and spoken interruptions in one take."""
    outgoing,incoming = defaultdict(list),defaultdict(list)
    for pair in pairs:
        first,second,edge = pair
        if 'reporter' in edge or 'interjections' in edge:
            outgoing[first['id']].append(pair)
            incoming[second['id']].append(pair)
    links = {}
    for middle in incoming.keys() & outgoing.keys():
        if len(incoming[middle])!=1 or len(outgoing[middle])!=1:
            continue
        earlier,unit,left = incoming[middle][0]
        _,_,right = outgoing[middle][0]
        width = len(unit['cast']['reading_parts'])
        if (len(outgoing[earlier['id']])==1 and width and left['source'][-width:]==right['source'][:width]
                and words(left['parts'][-1])==words(right['parts'][0])
                and not any(row.get('synthesis_options') for row in (left,right))):
            links[earlier['id']] = middle
    roots = links.keys()-links.values()
    for start in outgoing:
        if start not in roots:
            continue
        first,second,edge = outgoing[start][0]
        members = [first,second]
        reporters = [edge['reporter']] if 'reporter' in edge else []
        interjections = list(edge.get('interjections',()))
        interruption_boundaries = [0] if interjections else []
        parts,source = edge['parts'].copy(),edge['source'].copy()
        while (middle:=links.get(members[-2]['id']))==members[-1]['id']:
            shared,following,next_edge = outgoing[middle][0]
            members.append(following)
            if 'interjections' in next_edge:
                interruption_boundaries.append(len(parts)-1)
                if INTERRUPTED_END.search(parts[-1]):
                    parts[-1] = next_edge['parts'][0]
            parts.append(next_edge['parts'][-1])
            source.extend(next_edge['source'][len(shared['cast']['reading_parts']):])
            if 'reporter' in next_edge:
                reporters.append(next_edge['reporter'])
            interjections.extend(next_edge.get('interjections',()))
        if reporters and interjections:
            yield members,{'turn':edge['turn'],'parts':parts,'source':source,'reporter':reporters[0],
                           'reporters':reporters,'interjections':interjections,'mixed_interruptions':True,
                           **({'interruption_boundaries':interruption_boundaries} if revision>=22 else {}),
                           'actor_turns':list(dict.fromkeys(unit['cast']['source_turns'][0] for unit in members))}


REPORT_POSITION_FIELDS = ('reporter','reporters','narrator_notes')


def reporting_checkpoint(turn):
    """Identify the same source-owned report across passage renumbering."""
    if not (turn.get('reporter') and turn.get('source')) or turn.get('interjections'):
        return None
    reporters = turn.get('reporters',[turn['reporter']])
    slots = {reporter:index for index,reporter in enumerate(reporters)}
    notes = turn.get('narrator_notes',[])
    if (not reporters or reporters[0]!=turn['reporter'] or len(slots)!=len(reporters)
            or any(note not in slots for note in notes)):
        return None
    positions = {field:turn[field] for field in REPORT_POSITION_FIELDS if field in turn}
    shape = {field:value for field,value in turn.items() if field not in positions}
    return key([shape,list(positions),len(reporters),[slots[note] for note in notes]]),positions


def previous_reporting_checkpoints(units):
    checkpoints = {}
    for unit in units.values():
        for selection in (unit,unit.get('fallback',{})):
            if selection.get('side')!=0:
                continue
            turn = {field:value for field,value in selection.items()
                    if field not in ('binding','checkpoint','fallback','revision','side')}
            if report := reporting_checkpoint(turn):
                shape,positions = report
                checkpoints[selection['revision'],shape] = selection.get('checkpoint') or {
                    'binding':selection['binding'],'positions':positions}
    return checkpoints


def bind(store, job):
    revision = job.get('continued_dialogue_contract')
    if revision not in range(1,REVISION+1) or 'full_cast' not in job['plan']:
        return
    possible = list(source_turns(job['plan'],revision,document=job.get('document')))
    if not possible:
        job.pop('continued_dialogue',None)
        return
    previous = job.get('continued_dialogue', {})
    recipe = previous.get('observers') or quote_timing.alignment_models(store)
    previous_units = previous.get('units', {})
    if not recipe or 'fluid' not in recipe:
        return
    speech_revision = job.get('speech_text_revision')
    checkpoints = (previous_reporting_checkpoints(previous_units)
                   if previous.get('speech_text_revision',speech_revision)==speech_revision else {})
    utterances = {unit['id']:unit for unit in job['plan']['utterances']}
    units = {}
    if revision>=9:
        mixed = list(mixed_groups(possible,revision)) if revision>=20 else []
        local = list(linked_groups(pair for pair in possible if 'interjections' not in pair[2]))
        occupied = {unit['id'] for members,_ in local for unit in members}
        cross = [pair for pair in possible if 'interjections' in pair[2]
                 and not pair[2].get('requires_report_continuation')
                 and all(unit['id'] not in occupied for unit in pair[:2])]
        groups = [*mixed,*local,*cross_speaker_groups(cross)]
    elif revision>=3:
        groups = linked_groups(possible)
    else:
        occurrences = Counter(unit['id'] for first,second,_ in possible for unit in (first,second))
        groups = [((first,second),turn) for first,second,turn in possible
                  if all(occurrences[unit['id']]==1 for unit in (first,second))]
    for members,turn in groups:
        assigned = [units[unit['id']] for unit in members if unit['id'] in units]
        fallback = (len(assigned)==len(members) and 'reporter' in turn and 'interjections' not in turn
                    and all(row.get('mixed_interruptions') and row['binding']==assigned[0]['binding']
                            for row in assigned))
        if revision>=9 and assigned and not fallback:
            continue
        voice = full_cast.effective_voice(job,members[0])
        if not voice or not voice.get('reference_sha256'):
            continue
        reference = full_cast.voice_identity(voice)
        if any(reference!=full_cast.voice_identity(full_cast.effective_voice(job,unit)) for unit in members[1:]):
            continue
        if pickup:=turn.get('narrator_pickup'):
            inserted = full_cast.effective_voice(job,utterances[pickup['utterance']])
            if not inserted or full_cast.voice_identity(inserted)==reference:
                continue
        turn = {**turn,'parts':[speech_text.clean(job,part) for part in turn['parts']]}
        try:
            validate_request(' '.join(turn['parts']),voice,turn.get('synthesis_options',{}).get('instruction'))
        except Error as error:
            if error.code!='speech_input_limit':
                raise
            continue
        # Revision 6 shared the earlier acoustic recipe on lowercase continuations.
        # Revisions 12 and 13 only change source eligibility.
        contract = min(revision,11)
        if revision==6 and all(part[:1].islower() for part in turn['parts'][1:]):
            contract = 5
        if 9<=revision<=10:
            contract = 9 if 'interjections' in turn else 8
        if revision>=14 and interruption_ellipsis(turn):
            contract = 14
        if turn.get('synthesis_options'):
            contract = 16
        if turn.get('narrator_pickup'):
            contract = 17
        if turn.get('mixed_interruptions'):
            contract = min(revision,23) if revision>=22 and turn.get('interruption_boundaries') else 20
        if turn.get('narrator_notes'):
            contract = 24
            if revision>=25 and (alternate:=masked_letter_pause(turn)):
                try:
                    validate_request(alternate,voice,turn.get('synthesis_options',{}).get('instruction'))
                except Error as error:
                    if error.code!='speech_input_limit':
                        raise
                else:
                    contract = 25
        if revision>=26 and any(reporting_pause(turn,index) for index in range(len(turn['parts'])-1)):
            contract = 26
        if turn.get('address_forms'):
            contract = 28
        if revision>=18:
            turn = {**turn,'late_token_check':True}
        if revision>=19 and (contract<16 or turn.get('mixed_interruptions')):
            turn = {**turn,'verify_settled_floor':True}
        binding = key([contract,turn,reference,job['backend'],recipe])
        checkpoint = None
        if checkpoints and (report:=reporting_checkpoint(turn)):
            if candidate:=checkpoints.get((contract,report[0])):
                prior = {**turn,**candidate['positions']}
                if (candidate['binding']!=binding and key([contract,prior,reference,job['backend'],recipe])
                        ==candidate['binding']):
                    checkpoint = candidate
        existing = [previous_units.get(unit['id'],{}) for unit in members]
        if fallback:
            existing = [row.get('fallback',{}) for row in existing]
        if (revision>=15 and any(unit.get('seed',42)!=42 for unit in members)
                and any(row.get('binding')!=binding for row in existing)):
            # A scoped retake may replace one piece of an established group.
            # A new group cannot start halfway through a saved performance.
            continue
        for index,unit in enumerate(members):
            selection = {**turn,'binding':binding,'side':index,'revision':contract}
            if checkpoint:
                selection['checkpoint'] = checkpoint
            if fallback:
                units[unit['id']]['fallback'] = selection
            else:
                units[unit['id']] = selection
    job['continued_dialogue'] = {'observers':recipe,'units':units,'speech_text_revision':speech_revision}


def linked_groups(pairs):
    members = []
    turn = None
    for first,second,edge in pairs:
        if members and (members[-1]['id']!=first['id'] or turn['turn']!=edge['turn']
                        or turn.get('synthesis_options')!=edge.get('synthesis_options')):
            yield members,turn
            members = []
        if not members:
            turn = edge
            members = [first,second]
            continue
        members.append(second)
        shared_ranges = len(first['cast']['reading_parts'])
        turn = {**turn,'parts':[*turn['parts'],edge['parts'][-1]],
                'source':[*turn['source'],*edge['source'][shared_ranges:]],
                'reporters':[*turn.get('reporters',[turn['reporter']]),edge['reporter']]}
        if edge.get('narrator_notes'):
            turn['narrator_notes'] = [*turn.get('narrator_notes',()),*edge['narrator_notes']]
    if members:
        yield members,turn


def selection(job, unit):
    if unit.get('seed',42)==42:
        return job.get('continued_dialogue',{}).get('units',{}).get(unit.get('id'))
    # A targeted retake can vary just the reported phrase.
    return None


def quiet_intervals(pcm, begin, end, ceiling):
    if not 0<=begin<end<=len(pcm):
        return []
    loud = (np.flatnonzero(np.abs(pcm[begin:end])>ceiling)+begin).tolist()
    return [(a+1,b) for a,b in zip([begin-1,*loud],[*loud,end]) if b-a-1>=2*CUT_GUARD]


def quiet_boundary(pcm, begin, end):
    gaps = quiet_intervals(pcm,begin,end,QUIET_PEAK)
    if gaps:
        return list(max(gaps,key=lambda interval:interval[1]-interval[0]))
    return None


def token_edge_boundary(pcm, begin, end, left, right, corroborating):
    """Recover a strict quiet interval truncated at an early token timestamp."""
    spoken_end = round(left['end']*RATE)
    onset = round(right['start']*RATE)
    second_onset = round(corroborating['start']*RATE)
    if not (spoken_end<=end<onset and abs(second_onset-end)<=2*TOKEN_WINDOW):
        return None
    # The token timestamp is quantized. Search only as far as the next
    # plausible onset, and only in the quiet stretch that crosses the token.
    for low,high in quiet_intervals(pcm,max(begin,spoken_end),min(onset,end+TOKEN_WINDOW),QUIET_PEAK):
        if low<end<high:
            return [low,high]
    return None


def late_token_boundary(pcm, end, left, right):
    """Check a quiet run just after an early timestamp, before a later observed onset."""
    begin = max(end,*(round(word['end']*RATE) for word in left))
    onsets = [round(word['start']*RATE) for word in right]
    stops = [onset for onset in onsets if begin<onset<=end+TOKEN_WINDOW]
    if stops:
        return quiet_boundary(pcm,begin,min(stops))
    return None


def low_level_boundary(pcm, begin, end):
    """Check for a bounded, near-silent valley between independently observed words."""
    accepted = []
    for start,stop in quiet_intervals(pcm,begin,end,VALLEY_PEAK):
        cut = (start+stop)//2
        a,b = cut-CUT_GUARD,cut+CUT_GUARD
        if a<VALLEY_FLANK or b+VALLEY_FLANK>len(pcm) or abs(pcm[cut]-pcm[cut-1])>VALLEY_MAX_STEP:
            continue
        before,center,after = (np.mean(np.square(section.astype(np.float64))) for section in
                               (pcm[a-VALLEY_FLANK:a],pcm[a:b],pcm[b:b+VALLEY_FLANK]))
        if center<=VALLEY_RMS**2 and 9*center<=min(before,after):
            accepted.append((center,a,b))
    if accepted:
        # The evidence covers this particular point. Do not treat the wider
        # low-level run as interchangeable when retrying other boundaries.
        _,a,b = min(accepted)
        return [a,b]
    return None


def low_floor_boundary(pcm, begin, end):
    """Find a nearly zero seam inside a sustained quiet span agreed by all readers."""
    if not 0<=begin<end<=len(pcm):
        return None
    best = None
    for center in range(begin+FLOOR_RADIUS,end-FLOOR_RADIUS+1,CUT_GUARD):
        window = pcm[center-FLOOR_RADIUS:center+FLOOR_RADIUS]
        if (np.max(np.abs(window))>FLOOR_PEAK or np.mean(np.square(window))>FLOOR_RMS**2):
            continue
        start = max(center-CUT_GUARD//2,begin+FLOOR_RADIUS)
        stop = min(center+CUT_GUARD//2,end-FLOOR_RADIUS+1)
        seams = np.maximum(np.abs(pcm[start:stop]),np.abs(pcm[start-1:stop-1]))
        if not len(seams) or (peak:=int(np.min(seams)))>FLOOR_SEAM_PEAK:
            continue
        offset = min(np.flatnonzero(seams==peak),key=lambda index:abs(start+index-center))
        cut = start+int(offset)
        actual = pcm[cut-FLOOR_RADIUS:cut+FLOOR_RADIUS]
        energy = float(np.mean(np.square(actual)))
        if energy<=FLOOR_RMS**2 and np.max(np.abs(actual))<=FLOOR_PEAK:
            score = energy,peak,abs(cut-center),cut
            if best is None or score<best:
                best = score
    if best:
        cut = best[-1]
        return [cut-CUT_GUARD,cut+CUT_GUARD]
    return None


def fragment_take(path, data, part, start, stop):
    quote_timing.owned_checkpoint(path)
    chunk,record = validate_pcm(data[2*start:2*stop],part)
    atomic(path/'audio.pcm',chunk)
    return path,record


def address_spelling_sites(part, forms):
    if forms and words(part)==[forms[0]]:
        return [[0,variant,forms[0]] for variant in forms[1:]]
    return []


def exact_fragment(part, observation, address_forms=()):
    if observation and (sites:=address_spelling_sites(part,address_forms)):
        observation = quote_timing.observation_spellings(observation,words(part),sites)
    return bool(observation and quote_timing.primary_word_groups(
        (part,),[word['word'] for word in observation]))


def timed_fragment(checks, part, take, *, corroborated=False, address_forms=()):
    readers = quote_timing.timed_transcripts(checks,*take,part,address_spelling_sites(part,address_forms))
    if len(readers)!=len(checks['models']):
        return False
    readings = [exact_fragment(part,row) for row in readers]
    return bool(all(readers) and any(readings)) if corroborated else all(readings)


def midpoint_verified(path, data, parts, checks, edges, *, corroborated=False, address_forms=()):
    takes = []
    for index,(part,start,stop) in enumerate(zip(parts,edges[:-1],edges[1:],strict=True)):
        take = fragment_take(path/str(index),data,part,start,stop)
        if not timed_fragment(checks,part,take,corroborated=corroborated,address_forms=address_forms):
            return False
        takes.append(take)
    independent = quote_timing.observe_fluid_many(checks['fluid'],takes)
    return all(exact_fragment(part,observed,address_forms) for part,observed in zip(parts,independent,strict=True))


def alternate_positions(quiet):
    begin,end = quiet
    first,last = begin+CUT_GUARD,end-CUT_GUARD
    inset = round((last-first)*.15)
    return tuple(dict.fromkeys((sum(quiet)//2,first+inset,last-inset)))


def verified_alternative(path, data, parts, checks, quiet, address_forms=()):
    """Find a chain of independently read slices, testing each boundary pair once."""
    samples = len(data)//2
    destinations = [*(alternate_positions(interval) for interval in quiet),(samples,)]
    if all(len(positions)==1 for positions in destinations):
        return None
    reachable = {0:(0,())}
    for part,positions in zip(parts,destinations,strict=True):
        # Each layer has at most nine slices. Keep temporary PCM and recognizer
        # outputs bounded to one layer even for a long multipart turn.
        with TemporaryDirectory(prefix='cut-check-',dir=path) as scratch:
            trials = []
            for start,(cost,prior) in reachable.items():
                for rank,stop in enumerate(positions):
                    try:
                        take = fragment_take(Path(scratch)/f'{start}-{stop}',data,part,start,stop)
                    except Error as error:
                        if error.code not in REJECTED_SIGNAL:
                            raise
                        continue
                    trials.append(((cost+bool(rank),(*prior,stop)),take))
            reachable = {}
            observed = quote_timing.observe_fluid_many(checks['fluid'],[take for _,take in trials])
            for (route,take),words in sorted(zip(trials,observed,strict=True),key=lambda pair:pair[0][0]):
                stop = route[1][-1]
                if (stop not in reachable and exact_fragment(part,words,address_forms)
                        and timed_fragment(checks,part,take,address_forms=address_forms)):
                    reachable[stop] = route
        if not reachable:
            return None
    return list(reachable[samples][1][:-1])


def silent_word(pcm, notes):
    """Find a whole observed word with no speech signal on the common time span."""
    left,right = notes
    labels = [[word['word'] for word in row] for row in notes]
    for first,last,count in SequenceMatcher(None,*labels,autojunk=False).get_matching_blocks():
        for a,b in zip(left[first:first+count],right[last:last+count],strict=True):
            begin = round(max(a['start'],b['start'])*RATE)
            end = round(min(a['end'],b['end'])*RATE)
            if 0<=begin and end<=len(pcm) and end-begin>=2*CUT_GUARD:
                if not np.any(np.abs(pcm[begin:end])>QUIET_PEAK):
                    return {'word':a['word'],'samples':[begin,end]}
    return None


def sound_parts(path, receipt, parts, recipe, *, retry_positions=False, quiet_valley=False,
                token_edge=False, quiet_floor=False, late_token=False, verify_floor=False,
                verify_all_fragments=False, corroborate_fragments=False, address_forms=()):
    """Require independent words and an ordered quiet cut at every narrator insertion."""
    data = (path/'audio.pcm').read_bytes()
    transcript = ' '.join(parts)
    sites = address_spelling_sites(parts[0],address_forms)
    notes = quote_timing.timed_transcripts(recipe,path,receipt,transcript,sites)
    word_groups = [quote_timing.primary_word_groups(parts,[word['word'] for word in row]) for row in notes]
    if len(notes)!=2 or not all(word_groups):
        return None
    emissions = quote_timing.observe_fluid(recipe['fluid'],path,receipt)
    if emissions and sites:
        emissions = quote_timing.observation_spellings(emissions,words(transcript),sites)
    if not (groups := quote_timing.primary_word_groups(
            parts,[word['word'] for word in emissions]) if emissions else None):
        return {'split':None,'reason':'unconfirmed_token_alignment','sha256':receipt['sha256']}
    pcm = np.frombuffer(data,dtype='<i2').astype(np.int32)
    if corroborate_fragments and (unsupported:=silent_word(pcm,notes)):
        return {'split':None,'reason':'silent_observed_word','sha256':receipt['sha256'],
                'unsupported_word':unsupported}
    quiet = []
    common = []
    splits = []
    valleys = []
    token_edges = []
    floors = []
    late_edges = []
    boundaries = [accumulate(map(len,group[:-1])) for group in (groups,*word_groups)]
    for edge,primary,secondary in zip(*boundaries,strict=True):
        begin = round(emissions[edge-1]['last']*RATE)
        end = round(emissions[edge]['first']*RATE)
        interval = quiet_boundary(pcm,begin,end)
        if not interval and quiet_valley:
            interval = low_level_boundary(pcm,begin,end)
            if interval:
                valleys.append(len(splits))
        if not interval and token_edge:
            interval = token_edge_boundary(pcm,begin,end,notes[0][primary-1],notes[0][primary],notes[1][secondary])
            if interval:
                token_edges.append(len(splits))
        if not interval and quiet_floor:
            begin = max(begin,round(notes[0][primary-1]['end']*RATE),round(notes[1][secondary-1]['end']*RATE))
            end = min(end,round(notes[0][primary]['start']*RATE),round(notes[1][secondary]['start']*RATE))
            interval = low_floor_boundary(pcm,begin,end)
            if interval:
                floors.append(len(splits))
        if not interval and late_token:
            interval = late_token_boundary(pcm,round(emissions[edge]['first']*RATE),
                                           (notes[0][primary-1],notes[1][secondary-1]),
                                           (notes[0][primary],notes[1][secondary]))
            if interval:
                late_edges.append(len(splits))
        if not interval or quiet and quiet[-1][1]>interval[0]:
            return {'split':None,'reason':'no_quiet_cut','sha256':receipt['sha256'],
                    'failed_boundary':len(splits)}
        quiet.append(interval)
        splits.append(sum(interval)//2)
        if corroborate_fragments:
            first = max(interval[0],round(notes[0][primary-1]['end']*RATE),round(notes[1][secondary-1]['end']*RATE))
            last = min(interval[1],round(notes[0][primary]['start']*RATE),round(notes[1][secondary]['start']*RATE))
            common.append(quiet_boundary(pcm,first,last))
    checks = (recipe if verify_all_fragments or late_edges or floors and verify_floor
              else {**recipe,'models':recipe['models'][:1]})
    edges = [0,*splits,len(pcm)]
    placement = {}
    if not midpoint_verified(path,data,parts,checks,edges,address_forms=address_forms):
        alternative = verified_alternative(path,data,parts,checks,quiet,address_forms) if retry_positions else None
        if alternative is not None:
            splits = alternative
            placement = {'placement':'verified_alternative'}
        elif common and all(common):
            candidate = [sum(interval)//2 for interval in common]
            local = path/'common'
            quote_timing.owned_checkpoint(local)
            if not midpoint_verified(local,data,parts,recipe,[0,*candidate,len(pcm)],corroborated=True,
                                     address_forms=address_forms):
                return {'split':None,'reason':'unconfirmed_fragment_words','sha256':receipt['sha256']}
            splits,quiet = candidate,common
            placement = {'placement':'corroborated_fragments'}
        else:
            return {'split':None,'reason':'unconfirmed_fragment_words','sha256':receipt['sha256']}
    if valleys:
        placement['low_level_cuts'] = valleys
    if token_edges:
        placement['token_edge_cuts'] = token_edges
    if floors:
        placement['low_floor_cuts'] = floors
    if late_edges:
        placement['late_token_cuts'] = late_edges
    if len(splits)==1:
        return {'split':splits[0],'quiet':quiet[0],'sha256':receipt['sha256'],**placement}
    return {'split':splits,'quiet':quiet,'sha256':receipt['sha256'],**placement}


def cut_geometry(cut, samples, part_count):
    splits,quiet = cut.get('split'),cut.get('quiet')
    if type(splits) is int:
        splits,quiet = [splits],[quiet]
    if (not isinstance(splits,list) or not isinstance(quiet,list)
            or len(splits)!=len(quiet) or len(splits)!=part_count-1):
        return None
    previous = 0
    for split,interval in zip(splits,quiet,strict=True):
        if (not isinstance(interval,list) or len(interval)!=2
                or not all(type(value) is int for value in [split,*interval])
                or not 0<=previous<=interval[0]<interval[0]+CUT_GUARD<=split
                <=interval[1]-CUT_GUARD<interval[1]<=samples):
            return None
        previous = interval[1]
    return [0,*splits,samples],quiet


def interruption_ellipsis(turn, boundary=0):
    """Try a pause cue at one source interruption while preserving all other punctuation."""
    if not turn.get('interjections'):
        return None
    *leading,last = turn['parts']
    if type(boundary) is not int or not 0<=boundary<len(leading) or not leading[boundary].endswith('—'):
        return None
    if not turn.get('mixed_interruptions') and any(not part.endswith('—') for part in leading):
        return None
    leading[boundary] = leading[boundary][:-1].rstrip()+'…'
    return ' '.join([*leading,last])


def pause_cue_boundary(option, cut, previous_boundary):
    if option.get('revision',1)<22:
        return previous_boundary
    eligible = [index for index in option.get('interruption_boundaries',()) if option['parts'][index].endswith('—')]
    failed = cut.get('failed_boundary')
    if failed is not None:
        return failed if failed in eligible else None
    return next(iter(eligible),None)


def combined_pause_cues(option):
    """Mark both the narration and spoken insertions in the same actor request."""
    *leading,last = option['parts']
    interruptions = set(option.get('interruption_boundaries',()))
    if not (0<len(interruptions)<len(leading)):
        return None
    for index,part in enumerate(leading):
        if not part.endswith('—' if index in interruptions else ','):
            return None
        leading[index] = part[:-1].rstrip()+'…'
    return ' '.join([*leading,last])


def masked_letter_pause(option):
    """Voice a printed place initial before the narrator's interruption."""
    notes = option.get('narrator_notes')
    if not notes:
        return None
    *leading,last = option['parts']
    reporters = option.get('reporters',(option['reporter'],))
    for index,(part,reporter) in enumerate(zip(leading,reporters,strict=True)):
        if reporter not in notes:
            continue
        for initial in MASKED_LETTER.finditer(part):
            if initial.end()==len(part):
                name = MASKED_LETTER_READINGS[initial['letter']][0].title()
                leading[index] = part[:initial.start('letter')]+name+'…'
    if leading!=option['parts'][:-1]:
        return ' '.join([*leading,last])
    return None


def reporting_pause(option, boundary):
    """Request a pause at a verified narrator reporting clause."""
    parts = option['parts']
    if (not option.get('reporter') or option.get('interjections') or type(boundary) is not int
            or not 0<=boundary<len(parts)-1 or not parts[boundary].endswith(',')):
        return None
    marked = parts[boundary][:-1].rstrip()+'…'
    return ' '.join([*parts[:boundary],marked,*parts[boundary+1:]])


def render_seed(path, option, recipe, seed, synthesize, *, synthesis_text=None):
    quote_timing.owned_checkpoint(path)
    identity = {'binding':option.get('checkpoint',option)['binding'],'parts':option['parts']}
    if synthesis_text is not None:
        identity['synthesis_text'] = synthesis_text
    text = identity.get('synthesis_text',' '.join(option['parts']))
    try:
        (data,receipt),_ = quote_timing.checkpoint_take(
            path,text,{**option.get('synthesis_options',{}),'seed':seed},synthesize,
            'after_continued_dialogue_synthesis',identity=identity)
    except Error as error:
        if error.code not in REJECTED_SIGNAL and not (synthesis_text is not None and error.code=='speech_input_limit'):
            raise
        return None,None,{'split':None,'reason':'signal'}
    state = path/'cut.json'
    try:
        cut = None if state.is_symlink() else loadjson(state)
        if not isinstance(cut,dict) or cut.get('sha256')!=receipt['sha256'] or 'split' not in cut:
            cut = None
        elif cut['split'] is not None and cut_geometry(cut,receipt['samples'],len(option['parts'])) is None:
            cut = None
    except (OSError,ValueError):
        cut = None
    if cut is None:
        try:
            if option.get('revision',1)>=8:
                checks = {'retry_positions':True,'quiet_valley':True,'token_edge':option.get('revision',1)>=11}
                if option.get('revision',1)>=16 or option.get('verify_settled_floor'):
                    checks['quiet_floor'] = True
                if option.get('verify_settled_floor'):
                    checks['verify_floor'] = True
                if option.get('late_token_check'):
                    checks['late_token'] = True
                if option.get('mixed_interruptions') or option.get('narrator_notes') or option.get('revision',1)>=26:
                    checks['verify_all_fragments'] = True
                if option.get('revision',1)>=23:
                    checks['corroborate_fragments'] = True
                if option.get('revision',1)>=28 and option.get('address_forms'):
                    checks['address_forms'] = option['address_forms']
                cut = sound_parts(path,receipt,option['parts'],recipe,**checks)
            elif option.get('revision',1)>=7:
                cut = sound_parts(path,receipt,option['parts'],recipe,retry_positions=True)
            else:
                cut = sound_parts(path,receipt,option['parts'],recipe)
        except (Error,OSError,ValueError,TypeError,KeyError,OverflowError,subprocess.SubprocessError):
            cut = None
        cut = cut or {'sha256':receipt['sha256'],'split':None}
        writejson(state,cut)
        fault('after_continued_dialogue_cut')
    return data,receipt,cut


def render(store, job, option, synthesize):
    recipe = job['continued_dialogue']['observers']
    root = store.path(job)/'continued-dialogue'
    if not quote_timing.verified_models(recipe):
        return None
    quote_timing.owned_checkpoint(root)
    group = root/option.get('checkpoint',option)['binding']
    revision = option.get('revision',1)
    used_ellipsis = False
    combined_cues = False
    spelled_initial = False
    reporting_boundary = None
    if revision>=2:
        quote_timing.owned_checkpoint(group)
        data,receipt,cut = render_seed(group/'42',option,recipe,42,synthesize)
        reason = cut.get('reason')
        boundary = cut.get('failed_boundary',0)
        report_anchor = cut.get('failed_boundary') if revision>=26 and reason=='no_quiet_cut' else None
        report_cue = reporting_pause(option,report_anchor) if report_anchor is not None else None
        tried_second = False
        if not report_cue and (revision>=14 and receipt and cut['split'] is None
                               or reason in ('no_quiet_cut','unconfirmed_token_alignment')
                               or revision>=3 and reason=='unconfirmed_fragment_words'):
            follow = render_seed(group/'43',option,recipe,43,synthesize)
            tried_second = True
            if revision<14 or follow[1] is not None or receipt is None:
                data,receipt,cut = follow
                boundary = cut.get('failed_boundary',boundary)
                if revision>=26 and cut.get('reason')=='no_quiet_cut':
                    report_anchor = cut.get('failed_boundary')
                    report_cue = reporting_pause(option,report_anchor)
        if (revision>=23 and receipt and cut['split'] is None and 'failed_boundary' not in cut
                and (combined:=combined_pause_cues(option))):
            marked = render_seed(group/'combined-pauses-42',option,recipe,42,synthesize,synthesis_text=combined)
            if marked[2]['split'] is not None:
                data,receipt,cut = marked
                combined_cues = True
        if revision>=14 and receipt and cut['split'] is None:
            boundary = pause_cue_boundary(option,cut,boundary)
            alternate = interruption_ellipsis(option,boundary)
        else:
            alternate = None
        if alternate:
            data,receipt,cut = render_seed(group/'ellipsis-42',option,recipe,42,synthesize,
                                          synthesis_text=alternate)
            if receipt and cut['split'] is None:
                data,receipt,cut = render_seed(group/'ellipsis-43',option,recipe,43,synthesize,
                                              synthesis_text=alternate)
            used_ellipsis = True
        if (revision>=25 and receipt and cut['split'] is None
                and (alternate:=masked_letter_pause(option))):
            data,receipt,cut = render_seed(group/'masked-initial-42',option,recipe,42,synthesize,
                                           synthesis_text=alternate)
            spelled_initial = cut['split'] is not None
        if report_cue and receipt and cut['split'] is None:
            marked = render_seed(group/'reporting-pause-42',option,recipe,42,synthesize,
                                 synthesis_text=report_cue)
            if marked[2]['split'] is not None:
                data,receipt,cut = marked
                reporting_boundary = report_anchor
            elif not tried_second:
                data,receipt,cut = render_seed(group/'43',option,recipe,43,synthesize)
    else:
        data,receipt,cut = render_seed(group,option,recipe,42,synthesize)
    if not (cut['split'] is not None and (geometry:=cut_geometry(cut,receipt['samples'],len(option['parts'])))):
        if option.get('mixed_interruptions') and (fallback:=option.get('fallback')):
            return render(store,job,fallback,synthesize)
        return None
    edges,_ = geometry
    total = receipt['samples']
    side = option['side']
    start,end = edges[side:side+2]
    fragment,audio = validate_pcm(data[2*start:2*end],option['parts'][side])
    origin = {'revision':revision,'binding':option['binding'],'native_pcm_sha256':receipt['sha256'],
              'native_samples':total,'sample_range':[start,end],'quiet_range':cut['quiet']}
    if checkpoint:=option.get('checkpoint'):
        origin['checkpoint_binding'] = checkpoint['binding']
    if pickup:=option.get('narrator_pickup'):
        origin['narrator_pickup'] = pickup
    else:
        origin['actor_turn'] = option['turn']
    if 'reporter' in option:
        origin['reporting_utterance'] = option['reporter']
    if reporters:=option.get('reporters'):
        origin['reporting_utterances'] = reporters
    if 'interjections' in option:
        origin.update(actor_turns=option['actor_turns'],interjections=option['interjections'])
    if used_ellipsis:
        origin['synthesis_variant'] = 'interruption_ellipsis'
        if revision>=22:
            origin['synthesis_cue_boundary'] = boundary
    if combined_cues:
        origin['synthesis_variant'] = 'combined_pause_cues'
    if spelled_initial:
        origin['synthesis_variant'] = 'masked_initial_pause'
    if reporting_boundary is not None:
        origin.update(synthesis_variant='reporting_pause',synthesis_cue_boundary=reporting_boundary)
    if cut.get('placement') in ('verified_alternative','corroborated_fragments'):
        origin['cut_placement'] = cut['placement']
    if valleys:=cut.get('low_level_cuts'):
        origin['low_level_cuts'] = valleys
    if token_edges:=cut.get('token_edge_cuts'):
        origin['token_edge_cuts'] = token_edges
    if floors:=cut.get('low_floor_cuts'):
        origin['low_floor_cuts'] = floors
    if late_edges:=cut.get('late_token_cuts'):
        origin['late_token_cuts'] = late_edges
    return fragment,{**receipt,**audio,'continued_dialogue':origin}
