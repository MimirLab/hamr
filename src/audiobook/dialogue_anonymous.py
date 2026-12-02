"""Identify speakers from locally anchored printed descriptions."""

import re

from .core import digest
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name
from .dialogue_interjections import plain_quote, report_from_match


PERSON = r'(?P<head>person|woman|man|girl|boy|child|teen|teenager|student|guard|soldier|worker|nurse|passenger)'
GROUP = r'[a-z][a-z-]{1,23}'
DESCRIBED = re.compile(
    rf'[ \t]+It (?P<verb>was) one of the (?P<group>{GROUP}),[ \t]+'
    rf'(?P<actor>(?:a|an)[ \t]+(?:[a-z]+(?:-[a-z]+)*[ \t]+){{1,4}}{PERSON})\.')
OBJECT_WORD = r'(?!(?:and|or|but|while|as|before|after|said|asked|replied|cried)\b)[a-z-]+'
SAME_ACTOR_ACTION = re.compile(
    rf'[ \t]+(?P<subject>He|She)[ \t]+(?:held up|raised|lifted|waved|showed|pointed to|glanced at|looked at)'
    rf'[ \t]+{OBJECT_WORD}(?:[ \t]+{OBJECT_WORD}){{0,12}}\.[ \t]*')
PERSONAL_WORD = re.compile(r'\b(?:I|me|my|mine|we|us|our|ours)\b',re.I)
NEXT_PARAGRAPH = re.compile(r'[ \t]*\n\n[ \t]*')
GENDERED = {'woman':'She','girl':'She','man':'He','boy':'He'}
PLURALS = {'children':'child','women':'woman','men':'man','people':'person'}
VOICE = r'(?P<verb>said|asked|replied|answered|added|mumbled|murmured|whispered|called|cried)'
DISTINCT = rf'(?P<actor>(?:another|a different)[ \t]+(?P<group>{GROUP}))'
OTHER_REPORTS = tuple(re.compile(rf'[ \t]+{clause}[ \t]*\.')
                      for clause in (rf'{VOICE}[ \t]+{DISTINCT}',rf'{DISTINCT}[ \t]+{VOICE}'))
ANONYMOUS_REPLY = re.compile(rf'[ \t]+{VOICE}[ \t]+(?P<actor>another)\.[ \t]*(?=\n\n|\Z)')
ONE_REPORT = re.compile(r'[ \t]+(?:said|asked|answered|cried|choked|murmured|whispered) one\.[ \t]*')
CONTINUING_DESCRIPTION = re.compile(
    r'[ \t]*(?P<label>the (?P<head>man|woman|person|boy|girl|speaker|guard|stranger)) '
    r'(?:continued|went on|resumed)(?: [a-z]+ly)?\.',re.I)
CONTINUATION_BEAT = re.compile(
    r'\s*(?:(?:There was (?:a|another)(?: short| brief)? pause|(?P<subject>He|She|They) paused'
    r'(?: briefly| for a moment)?)\.[ \t]*)?'
    r'(?:(?P<possessive>His|Her|Their) (?:lips|mouth|face) (?:curved|twisted|broke) '
    r'(?:into|in) (?:a|an) (?:sneer|smile|grin|frown|smirk)\.[ \t]*)?')
DESCRIPTOR_POSSESSIVES = {'man':'his','woman':'her','boy':'his','girl':'her'}
PAUSE_POSSESSIVES = {'He':'his','She':'her','They':'their'}
NAMED_TURN_BOUNDARY = re.compile(
    rf'[ \t]*(?:(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?:said|asked|replied|added)'
    rf'|(?:said|asked|replied|added) (?P<inverted>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}))'
    r'(?: [a-z]+ly)?[.!?][ \t]*')
SILENT_LISTENER_BEAT = re.compile(
    rf'[ \t]*(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) '
    r'(?:shrugged|nodded|blinked|flinched|frowned)(?: [a-z]+ly)?\.')
LOCATED_VOICE = re.compile(
    r'(?:The|A) voice(?:[^".!?\r\n]{1,80}\.(?: [^".!?\r\n]{1,100}\.){0,2} It)? '
    r'(?:came|floated|drifted|carried|rang|called) (?:out |over |in )?from '
    r'(?:the )?(?:right|left|behind|above|below|ahead|overhead|outside|inside|'
    r'doorway|entrance|hallway|trees?|window|door|stairwell|landing)\.')
NEWCOMER_HEAD = r'girl|woman|boy|man|child|person|stranger|visitor|figure'
NEWCOMER_POSTURE = r'(?:sat|stood|crouched|perched|waited|leaned|was)'
NEWCOMER_REVEAL = re.compile(
    rf'(?:(?:On|At|In|Above|Beside|Near|By|Behind|Beyond) [^.!?;:"“”\r\n]{{1,175}}? '
    rf'{NEWCOMER_POSTURE} (?:a|an) (?:[a-z-]+ ){{0,2}}(?P<inverted>{NEWCOMER_HEAD})\b|'
    rf'(?:A|An) (?:[a-z-]+ ){{0,2}}(?P<ordinary>{NEWCOMER_HEAD}) {NEWCOMER_POSTURE}\b)')
NEWCOMER_INTRO = re.compile(
    rf'(?:^|(?<=[.!?]))[ \t]*(?:(?:Hi|Hello|Hey),[ \t]+)?'
    rf'(?:My name is|I am|I[\'’]m)[ \t]+(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[.!]')
NEW_VOICE_COMPETITION = re.compile(r'\b(?:another|a different|a second|a new) voice\b',re.I)
VOICE_SCENE_BREAK = re.compile(
    r'\b(?:much later|hours later|the next day|(?:she|he|they) (?:walked away|vanished|disappeared|went away))\b',re.I)


def continuing_descriptions(fragments, roles, document_blocks, block_order, speaker, *, fixed=(), manual=None):
    """Resolve a generic continuation through two already attributed portions of the same speech."""
    from .dialogue_analysis import visible_source
    from .dialogue_context import REPORTING_HANDOFF, addressed_owners, named_roles, protected_ownership
    from .dialogue_exchange import NEW_PARTICIPANT

    for previous,lead,tail in zip(fragments,fragments[1:],fragments[2:]):
        former = lead['speaker']
        role = roles.get(former,{})
        if (former in fixed or lead.get('basis')!='explicit_reporting_clause'
                or role.get('scope_scene')!=lead['scene']):
            continue
        owner = speaker(tail)
        if (not owner or owner==former or speaker(previous)!=owner or not person_name(roles[owner]['label'])
                or any(q['scene']!=lead['scene'] or len(q['parts'])!=1 or q['continued']
                       or any(q.get(k) for k in ('narrative_use','spoken_form','shared_dialogue','first_person_report'))
                       for q in (previous,lead,tail))):
            continue
        left,first,last = (q['parts'][0] for q in (previous,lead,tail))
        if last['block']!=first['block']:
            continue
        a,b = (block_order[p['block']] for p in (left,first))
        if b-a not in (1,2):
            continue
        blocks = document_blocks[a:b+1]
        texts = [visible_source(block) for block in blocks]
        before,text = texts[0],texts[-1]
        start,stop = first['start'],first['end']
        resume,end = last['start'],last['end']
        if (text[:start].strip() or text[start] not in ('"','“') or text[resume] not in ('"','“')
                or text[stop-2]!=',' or not (tag:=CONTINUING_DESCRIPTION.match(text,stop,resume))
                or normalize_name(tag['label'])!=normalize_name(role['label'])
                or not (beat:=CONTINUATION_BEAT.fullmatch(text,tag.end(),resume))):
            continue
        possessives = {value for value in (DESCRIPTOR_POSSESSIVES.get(tag['head'].casefold()),
                       PAUSE_POSSESSIVES.get(beat['subject']),(beat['possessive'] or '').casefold()) if value}
        if len(possessives)>1:
            continue
        names = named_roles(roles,lead['scene'])
        for suffix in (before[left['end']:],text[end:]):
            if suffix.strip():
                report = NAMED_TURN_BOUNDARY.fullmatch(suffix)
                if not report or addressed_owners(report['name'] or report['inverted'],names)!={owner}:
                    break
        else:
            if len(blocks)==3:
                bridge = texts[1]
                listener = SILENT_LISTENER_BEAT.match(bridge)
                if (not listener or len(bridge)>145 or any(mark in bridge for mark in ('"','“','”'))
                        or REPORTING_HANDOFF.search(bridge) or NEW_PARTICIPANT.search(bridge)):
                    continue
                listeners = addressed_owners(listener['name'],names)
                if len(listeners)!=1 or owner in listeners:
                    continue
            proof = []
            for block,reading in zip(blocks,texts,strict=True):
                begin = left['start'] if block.id==left['block'] else 0
                part = {'block':block.id,'start':begin,'end':len(reading)}
                if (block.issue or block.role!='body' or protected_ownership(block,part)
                        or manual and manual.get(block.id)):
                    break
                proof.append({**part,'visible_sha256':digest(reading[begin:].encode())})
            else:
                yield lead,owner,proof


def introduced_voice_exchanges(scenes, reports, block_order):
    """Follow a newly located voice to the same person's printed self-introduction."""
    from .dialogue_analysis import quotations
    from .dialogue_exchange import exchange_witnesses
    from .dialogue_identity import source_at

    for _,text,quotes,locations in scenes:
        positions = {block.id:i for i,(block,_,_) in enumerate(locations)}
        offsets = [start for _,start,_ in locations]
        for left,right in zip(quotes,quotes[1:]):
            first,second = left['fragment'],right['fragment']
            if (not left['bare'] or not left['end']<right['start']<=left['end']+1850
                    or any(q['speaker'] is not None or q['id'] in reports or len(q['parts'])!=1
                           or q['continued'] or q['mixed_delimiters']
                           or any(q.get(k) for k in ('narrative_use','spoken_form','shared_dialogue','first_person_report'))
                           for q in (first,second))):
                continue
            a,b = (positions[q['parts'][0]['block']] for q in (first,second))
            if not 3<=b-a<=15:
                continue
            _,voice_start,voice_end = locations[a+1]
            _,body_start,body_end = locations[a+2]
            _,intro_start,_ = locations[b]
            if (not LOCATED_VOICE.fullmatch(text[voice_start:voice_end].strip())
                    or not (reveal:=NEWCOMER_REVEAL.match(text,body_start,body_end))
                    or not PERSONAL_WORD.search(text,left['start']+1,left['end']-1)):
                continue
            head = reveal['inverted'] or reveal['ordinary']
            arrival = re.compile(
                rf'The {head} (?:approached|came|walked|stepped|strolled|strode|drew nearer|moved closer)'
                r'\b[^.!?;:"“”\r\n]{0,95}\.[ \t]*')
            competing = re.compile(
                rf'\b(?:(?:a|an|another) (?:[a-z-]+ ){{0,2}}|the (?:other|second|new) ){head}\b',re.I)
            between = text[reveal.end():intro_start]
            line = text[right['start']+1:right['end']-1]
            matches = list(NEWCOMER_INTRO.finditer(line))
            if (not arrival.fullmatch(text,intro_start,right['start'])
                    or competing.search(between) or NEW_VOICE_COMPETITION.search(between) or VOICE_SCENE_BREAK.search(between)
                    or len(matches)!=1 or quotations(line).quotations
                    or not (label:=person_name(matches[0]['name']))):
                continue
            proof = exchange_witnesses(text,locations,offsets,block_order,left['start'],right['end'])
            at = right['start']+1
            if proof and (source:=source_at(locations,offsets,at+matches[0].start('name'),at+matches[0].end('name'))):
                yield first,second,label,source,proof


def earlier_anonymous_turn(text, outer, index, reports):
    if not index:
        return None
    previous,reply = outer[index-1:index+1]
    if previous in reports:
        return None
    if ((tag:=ONE_REPORT.match(text,previous.end,reply.start))
            and NEXT_PARAGRAPH.fullmatch(text,tag.end(),reply.start)):
        return (previous,)
    if index>=2 and NEXT_PARAGRAPH.fullmatch(text,previous.end,reply.start):
        first = outer[index-2]
        if first not in reports and ONE_REPORT.fullmatch(text,first.end,previous.start):
            return first,previous
    return None


def observations(text, quotes, direct, witness, *, anonymous_replies=False):
    """Expose newly described people and explicitly different members of their group."""
    outer = [quote for quote in quotes if not quote.depth]
    reports = {row['quote']:row for row in direct}
    introduced = {}
    for index,quote in enumerate(outer):
        if quote in reports or text[quote.end-2] not in ',?!…':
            continue
        if (anonymous_replies and not quote.continued_at
                and (match:=ANONYMOUS_REPLY.match(text,quote.end))
                and (earlier:=earlier_anonymous_turn(text,outer,index,reports))
                and (proof:=witness(earlier[0].start,match.end()))):
            reports[quote] = {**report_from_match(quote,match),'source_scoped_role':True,
                              'introduction_witness':proof,'distinct_from':earlier}
            continue
        if not plain_quote(quote):
            continue
        following = outer[index+1] if index+1<len(outer) else None
        limit = following.start if following else len(text)
        if (reveal:=DESCRIBED.match(text,quote.end,limit)) and (
                proof:=witness(quote.start,reveal.end())):
            report = {**report_from_match(quote,reveal),'source_scoped_role':True,'introduction_witness':proof}
            group = reveal['group']
            introduced[quote] = PLURALS.get(group,group.removesuffix('s'))
            reports[quote] = report
            if (following and following not in reports and plain_quote(following)
                    and (action:=SAME_ACTOR_ACTION.fullmatch(text,reveal.end(),following.start))
                    and action['subject']==GENDERED.get(reveal['head'],action['subject'])
                    and PERSONAL_WORD.search(text,following.start+1,following.end-1)
                    and (expanded:=witness(quote.start,following.end))):
                reports[following] = {**report,'quote':following,'reporting_end':action.end(),
                                      'introduction_witness':expanded}
                introduced[following] = introduced[quote]
            continue
        previous = outer[index-1] if index else None
        if previous not in introduced:
            continue
        anchor = reports[previous]
        if not NEXT_PARAGRAPH.fullmatch(text,max(previous.end,anchor['reporting_end']),quote.start):
            continue
        for pattern in OTHER_REPORTS:
            match = pattern.match(text,quote.end,limit)
            if match and match['group']==introduced[previous] and (
                    proof:=witness(min(previous.start,anchor['reporting_start']),match.end())):
                reports[quote] = {**report_from_match(quote,match),'source_scoped_role':True,
                                  'introduction_witness':proof}
                break
    return sorted(reports.values(),key=lambda row:row['quote'].start)
