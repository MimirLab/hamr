"""Identify speakers from locally anchored printed descriptions."""

import re
from itertools import groupby

from .core import digest
from .dialogue_identity import PERSON_TOKEN, courtesy_address, normalize_name, person_name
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
CHECK_IN = re.compile(
    r'\b(?P<actor>(?:a|an) (?:[a-z-]+ ){0,4}(?P<job>concierge|receptionist|(?:front )?desk clerk)) '
    r'(?P<verb>checked) (?:me|him|her|us|them) (?:in|(?:into|in to) (?:a|an|the|my|his|her|our|their) '
    r'(?:[a-z0-9-]+ ){0,5}(?:room|suite))[ \t]*(?:—|–|--)[ \t]*\Z',re.I)
SERVICE_COURTESY = re.compile(
    r'(?i:courtesy of|compliments of) (?P<patron>[^,!?;:“”"\n]{1,60}), '
    r"(?P<salutation>[a-z'’ ]{2,24})[.!]",re.I)
CONDITIONAL_CHECK_IN = re.compile(r'(?:^|[.!?;])[ \t]*(?:if|unless|suppose|imagine)\b',re.I)
PRINTED_COURTESY = re.compile(
    r'[ \t]+(?:read|said) (?:the|a) (?:card|sign|note|placard)\b|'
    r'[ \t]+(?:was|were) (?:printed|written|engraved)\b',re.I)
STAFF_TITLE = r'(?:attendant|concierge|receptionist|(?:front )?desk clerk)'
INDIRECT_STAFF_REPORT = re.compile(
    rf',[ \t]+(?P<actor>the {STAFF_TITLE}) '
    r'(?P<verb>said|explained|added)(?: [a-z]+ly)?\.[ \t]*\Z',re.I)
STAFF_PRONOUN_REPORT = re.compile(
    r'[ \t]+(?P<subject>she|he) (?:said|explained|added)(?: [a-z]+ly)?\.[ \t]*',re.I)
STAFF_CONTINUATION_BEAT = re.compile(
    r"(?P<subject>She|He) (?:nodded|shrugged|smiled|sighed|wrung (?:her|his) hands)\.[ \t]*")

STAFF_APOLOGY_LEAD = re.compile(
    rf'\b(?P<actor>the {STAFF_TITLE})[ \t]+was[ \t]+(?:(?:quite|very|visibly|rather)[ \t]+)?'
    r'apologetic[ \t]*[–—][ \t]*\Z',re.I)
RETURNED_TO_STAFF = re.compile(r'[.!?]?[ \t]*\n\n[ \t]*(?:He|She|They) (?:came back|returned)\b')
OTHER_STAFF = re.compile(rf'\b(?:another|(?:a|the) (?:other|new|different)) {STAFF_TITLE}\b',re.I)

ONE_REPORT = re.compile(r'[ \t]+(?P<verb>said|asked|answered|cried|choked|murmured|whispered) (?P<actor>one)\.[ \t]*')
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



DOOR_KNOCK = re.compile(
    r'\b(?:(?:knock(?:ed|ing)?|rap(?:ped)?|tap(?:ped)?)\s+(?:at|on|against)\s+'
    r'[^.!?;:“”"]{0,65}\b(?:doors?|gates?|hatches?|entrances?)|doorbell (?:rang|chimed))\.[ \t]*\Z',re.I)
VOICE_BETWEEN_QUOTES = re.compile(
    r'[ \t]*(?:(?:came|called|asked|said|rang out) (?:a|the) voice'
    r'|(?:a|the) voice (?:called|asked|said|rang out))'
    r'(?:[, \t—–]+[^.!?;:“”"\r\n]{1,105})?\.[ \t]*',re.I)
ADMITS_VISITOR = re.compile(r'(?:please[, \t]+)?(?:come (?:in|inside|through)|enter|you may come in)[.!]',re.I)
VISITOR_KIND = r'(?:person|visitor|recruit|messenger|courier|stranger|boy|girl|man|woman|guard|attendant|student)'
VISITOR_ENTERS = re.compile(
    r'(?:(?:The )?(?:door|gate|hatch) (?:opened|cracked open|swung open|slid open),?[ \t]+and[ \t]+)?'
    rf'(?:a|an|the) (?:[a-z-]+ ){{0,3}}{VISITOR_KIND} (?:stepped|walked|came|slipped) '
    r'(?:through|inside|in\b|into (?:the|our) [a-z-]+)\.[ \t]*',re.I)
COMPETING_VISITOR = re.compile(
    rf'\b(?:(?:another|a second|a different|the other) (?:[a-z-]+ ){{0,3}}{VISITOR_KIND}|'
    r'(?:someone|somebody) else (?:arrived|entered|spoke|called))\b',re.I)
ADMITTED_INTRODUCTION = re.compile(
    rf"""[ \t]*(?:(?i:sir|ma['’]am|hello|hi|good (?:morning|evening)),[ \t]+)?"""
    rf"""(?i:my name is|I am|I['’]m) (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})(?=[,.!?;:])""")
ACKNOWLEDGES_VISITOR = re.compile(
    rf'[ \t]*(?i:thank you|thanks|welcome|hello|good to meet you|pleased to meet you),[ \t]+'
    rf'(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[,.!?]')
HOST_ACTION = re.compile(
    rf'(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) '
    r'(?:smiled|nodded|stood|stood up|turned|looked up|gestured)\.[ \t]*')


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


def admitted_voice_exchanges(scenes, reports, roles, block_order):
    """Link a voice outside a door to the single entrant who gives their name."""
    from .dialogue_context import addressed_owners, named_roles
    from .dialogue_exchange import exchange_witnesses
    from .dialogue_identity import source_at
    from .dialogue_visits import ENTRY

    for _,text,quotes,locations in scenes:
        positions = {block.id:index for index,(block,_,_) in enumerate(locations)}
        offsets = [start for _,start,_ in locations]
        groups = [tuple(group) for _,group in groupby(quotes,key=lambda row:row['fragment']['parts'][0]['block'])]
        for call,permission,identity,response in zip(groups,groups[1:],groups[2:],groups[3:]):
            if len(call)!=2 or len(permission) not in (1,2) or len(identity)!=1:
                continue
            first,second = call
            introduce = identity[0]
            answer = response[0]
            opening = tuple(row['fragment'] for row in call)
            named = introduce['fragment']
            scene = named['scene']
            host = permission[0]['fragment']
            if (not host['speaker'] or host.get('basis')!='explicit_reporting_clause'
                    or any(row['fragment']['speaker'] not in (None,host['speaker']) for row in permission)):
                continue
            if (any(q.get('narrative_use') or q.get('spoken_form') or q['continued']
                    or q.get('shared_dialogue') or len(q['parts'])!=1 for q in (*opening,named))
                    or any(q['speaker'] is not None or (observed:=reports.get(q['id'])) and not observed.get('voice_source')
                           for q in opening)):
                continue
            a,b,c,d = (positions[row['fragment']['parts'][0]['block']]
                       for row in (first,permission[0],introduce,answer))
            if not a or b!=a+1 or not a+3<=c<=a+11 or d!=c+1:
                continue
            _,prior,end_prior = locations[a-1]
            knock = DOOR_KNOCK.search(text,prior,end_prior)
            _,start_call,end_call = locations[a]
            call_words = text[first['start']+1:first['end']-1].strip()
            invitation = text[permission[-1]['start']+1:permission[-1]['end']-1].strip()
            if (not knock or text[start_call:first['start']].strip() or text[second['end']:end_call].strip()
                    or not call_words.endswith(('?','!')) or len(call_words.split())>5
                    or not VOICE_BETWEEN_QUOTES.fullmatch(text,first['end'],second['start'])
                    or NEW_VOICE_COMPETITION.search(text,first['end'],second['start'])
                    or not PERSONAL_WORD.search(text,second['start']+1,second['end']-1)
                    or not ADMITS_VISITOR.fullmatch(invitation)):
                continue
            _,entry_start,entry_end = locations[b+1]
            entered = VISITOR_ENTERS.match(text,entry_start,entry_end)
            _,intro_start,_ = locations[c]
            if not entered or text[intro_start:introduce['start']].strip():
                continue
            between = text[entered.end():intro_start]
            if (NEW_VOICE_COMPETITION.search(between) or COMPETING_VISITOR.search(between)
                    or VOICE_SCENE_BREAK.search(between)
                    or any(ENTRY.search(text[left:right]) for _,left,right in locations[b+2:c])):
                continue
            start_name = introduce['start']+1
            intro = ADMITTED_INTRODUCTION.match(text,start_name,introduce['end']-1)
            echoed = ACKNOWLEDGES_VISITOR.match(text,answer['start']+1,answer['end']-1)
            if not intro or not echoed or not (label:=person_name(intro['name'])):
                continue
            name = normalize_name(label)
            reply_name = normalize_name(echoed['name'])
            if reply_name not in (name,name.split()[0]):
                continue
            responder = answer['fragment']['speaker']
            if responder is None:
                _,response_start,_ = locations[d]
                action = HOST_ACTION.fullmatch(text,response_start,answer['start'])
                if not action or addressed_owners(action['name'],named_roles(roles,scene))!={host['speaker']}:
                    continue
            elif responder!=host['speaker']:
                continue
            proof = exchange_witnesses(text,locations,offsets,block_order,knock.start(),answer['end'])
            if proof and (source:=source_at(locations,offsets,*intro.span('name'))):
                yield (*opening,named),named,label,source,proof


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


def service_courtesy(text, quote, previous, witness):
    """Use a check-in action and its attached form of address to identify the clerk."""
    if not plain_quote(quote) or PRINTED_COURTESY.match(text,quote.end):
        return
    address = SERVICE_COURTESY.fullmatch(text[quote.content_start:quote.end-1])
    if not address or not person_name(address['patron']) or not courtesy_address(address['salutation']):
        return
    separator = text.rfind('\n\n',0,quote.start)
    paragraph = separator+2 if separator>=0 else 0
    start = max(paragraph,previous.end if previous else 0)
    match = CHECK_IN.search(text,start,quote.start)
    if not match:
        return
    lead = text[start:match.start()].rstrip()
    if (lead and lead[-1] not in ',.!?;:' or CONDITIONAL_CHECK_IN.search(text,paragraph,match.start())):
        return
    if (proof:=witness(match.start(),quote.end)) and len(proof)==1:
        return {**report_from_match(quote,match),'actor':f"the {match['job'].casefold()}",
                'surface_actor':match['actor'],'basis':'verified_cast_report','source_scoped_role':True,
                'introduction_witness':proof}


def earlier_staff_report(text, earlier, reply, lead, report, reports, witness):
    """Carry a staff role back to the preceding service exchange after a printed return."""
    answer = reports.get(reply)
    if (earlier in reports or not plain_quote(earlier) or not plain_quote(reply)
            or not answer or answer['basis']!='explicit_reporting_clause' or not person_name(answer['actor'])
            or not NEXT_PARAGRAPH.fullmatch(text,earlier.end,reply.start)):
        return
    start = max(0,earlier.start-100)
    paragraph = text.rfind('\n\n',start,earlier.start)
    if paragraph>=0:
        start = paragraph+2
    opening = STAFF_APOLOGY_LEAD.search(text,start,earlier.start)
    bridge_start = answer['reporting_end']
    if (not opening or opening['actor'].casefold()!=report['actor'].casefold()
            or not 0<lead.start()-bridge_start<=240
            or not RETURNED_TO_STAFF.match(text,bridge_start,lead.start())
            or OTHER_STAFF.search(text,bridge_start,lead.start())):
        return
    proof = witness(opening.start(),report['reporting_end'])
    if len(proof)==3:
        reports[earlier] = {**report,'quote':earlier,'reporting_start':opening.start(),
                            'reporting_end':opening.end(),'introduction_witness':proof}


def indirect_staff_report(text, quote, previous, following, reports, witness, *, earlier=None):
    """Tie a pronoun's direct quote to the staff member in the attached indirect report."""
    if not plain_quote(quote) or text[quote.end-2]!=',':
        return
    tag = STAFF_PRONOUN_REPORT.match(text,quote.end)
    existing = reports.get(quote)
    if not tag or (existing and existing['actor'].casefold()!=tag['subject'].casefold()):
        return
    start = max(previous.end if previous else 0,quote.start-140)
    paragraph = text.rfind('\n\n',start,quote.start)
    if not (lead:=INDIRECT_STAFF_REPORT.search(text,max(start,paragraph+2),quote.start)):
        return
    proof = witness(lead.start(),tag.end())
    if len(proof)!=1:
        return
    report = {**report_from_match(quote,lead),'reporting_start':tag.start(),'reporting_end':tag.end(),
              'basis':'verified_cast_report','source_scoped_role':True,'introduction_witness':proof}
    reports[quote] = report
    if earlier:
        earlier_staff_report(text,earlier,previous,lead,report,reports,witness)
    if following and following not in reports and plain_quote(following):
        beat = STAFF_CONTINUATION_BEAT.fullmatch(text,tag.end(),following.start)
        if beat and beat['subject'].casefold()==tag['subject'].casefold():
            continued = witness(lead.start(),following.end)
            if len(continued)==1:
                reports[following] = {**report,'quote':following,'reporting_start':beat.start(),
                                      'reporting_end':beat.end(),'introduction_witness':continued}


PROFILE_ROLE = r'(?P<role>man|woman|boy|girl|guard|attendant|soldier|worker|traveler|traveller)'
PROFILE_INTRODUCTION = re.compile(
    rf'\b(?:a|an)[ \t]+(?:[a-z-]+(?:,[ \t]*|[ \t]+)){{0,6}}{PROFILE_ROLE}\b'
    r'[^.!?\"“”\n]{0,120}?\b(?:came out to greet|scrambled out to catch|stepped out to greet|'
    r'stepped forward to greet|approached)\b',re.I)
NAMED_CHARACTER_PROFILE = re.compile(
    rf'(?:^|\n\n)(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{1,2}})[ \t]*\n\n'
    r'Essence Level[ \t]*:?[ \t]+[1-9][0-9]{0,3}[ \t]*\n\n'
    r'Class:[ \t]+[A-Za-z][^.!?\"“”\n]{1,65}\n\n'
    r'Faction:[ \t]+[A-Za-z][^.!?\"“”\n]{1,65}\.?[ \t]*\n\n')
PROFILE_SPEAKER_BEAT = re.compile(
    rf'[ \t]*(?:The|the)[ \t]+(?:old[ \t]+|young[ \t]+)?{PROFILE_ROLE}[ \t]+'
    r'(?:smiled|grinned|frowned|nodded)(?:[ \t]+[a-z]+ly)?\.[ \t]*')
PROFILE_GENDER = {'man':'he','boy':'he','woman':'she','girl':'she'}
ADMISSION_ATTENDANT = r'(?:(?:ticketing|gate|door) )?(?:official|attendant|guard|clerk)|ticketer'
PROFILE_ADMISSION = re.compile(
    rf'\b(?:a|an) (?P<description>[a-z-]+) {PROFILE_ROLE} was (?:arguing with|complaining to) '
    rf'(?:one of the |(?:the|an?) )(?:{ADMISSION_ATTENDANT})s?\.[ \t]*',re.I)
ADMISSION_COMPLAINT = re.compile(
    r"\b(?:I['’]ve got|I have) (?:a|an) (?:[A-Z]+ )?(?:pass|permit|invitation)\b",re.I)
ADMISSION_TAG = re.compile(
    r'[ \t]+(?P<subject>she|he) (?:cried|protested|insisted|said)'
    r'(?: [a-z]+ly|,[ \t]+(?:waving|holding up) [^.!?;:“”"\n]{4,100})?\.[ \t]*',re.I)
ATTENDANT_TAG = re.compile(
    r'[ \t]+(?:he|she) (?:tried explaining|explained|replied|said)\.[ \t]*',re.I)
ADMISSION_WAIT = re.compile(
    r"\b(?:you(?:['’]ll| will) have to|you (?:must|need to)) wait (?:until |for )",re.I)
ASKS_WAIT_TIME = re.compile(
    r'(?:and )?how long (?:will|would) (?:that|it) take[?!]+',re.I)
ATTENDANT_ADMITS_VISITOR = re.compile(
    rf'\bthe (?:{ADMISSION_ATTENDANT}) (?:took one look|looked|glanced) at (?:him|her|them), '
    r'(?:[^.!?;:“”"\n]{3,65}, and )?(?:bowed|nodded|gestured (?:toward|to) the entrance)'
    r'(?: (?:his|her|their) head)?\.[ \t]*\n\n[ \t]*',re.I)
ADMISSION_GREETING = re.compile(r'(?:ah[!.][ \t]+)?(?:right )?this way, (?:sir|miss|madam)[.!]',re.I)
ADMISSION_PROTEST = re.compile(
    r'(?:For a (?:second|moment)[, ]+)?the (?P<description>[a-z-]+) '
    r'(?P<role>girl|lady|woman|boy|man) (?:was|looked|seemed) (?:furious|outraged|angry)[—–][ \t]*',re.I)
ADMISSION_FALTERS = re.compile(
    r'[ \t]*\n\nThen (?P<subject>she|he) (?:seemed to identify|recognized|recognised) (?:him|her|them)\. '
    r'(?:And )?(?:cut off|stopped) mid-sentence[^.!?]{0,55}\. (?P=subject) (?:flushed|blinked|paused)\.[ \t]*',re.I)
BRIEF_SURPRISE = re.compile(r'(?:…|\.\.\.)?[ \t]*(?:oh|ah)[.!]',re.I)
PROFILE_INITIALISM = r'(?:[A-Z](?:\.?[A-Z]){1,7})'
PROFILE_OPEN_QUESTION = re.compile(rf'(?<![\w.])(?P<term>{PROFILE_INITIALISM})\.?\?$')
PROFILE_ABBREVIATION_QUESTION = re.compile(rf'(?P<term>{PROFILE_INITIALISM})\.?\?')
PROFILE_DEFINITION = re.compile(
    rf"(?i:That['’]s short for|That is short for|(?:That|It) stands for|Short for)[ \t]+"
    rf'(?P<expansion>{PERSON_TOKEN}(?:(?:[ \t]+(?:of|the|and|for|in|on|to)){{0,2}}'
    rf'[ \t]+{PERSON_TOKEN}){{1,7}})[.!]')
PROFILE_ACCEPTANCE = re.compile(
    r"(?i:Yes(?:[, ][^.!?]{1,70})?|We(?:['’]re| are|['’]ll| will) "
    r"(?:going|headed|go) (?:there|that way)[.!?][ \t]+Yes)[,.!?]")
PROFILE_AFFIRMATION = re.compile(r'(?i:Good|Great|Excellent|Wonderful|Perfect|Welcome|All right)[!.]')
PROFILE_POINT = re.compile(
    r'(?P<subject>He|She) (?:pointed|gestured) (?:ahead|(?:out )?into the distance|'
    r'(?:at|towards?|across) the [a-z-]+(?: [a-z-]+){0,4})\.[ \t]*')
PROFILE_PLACE = re.compile(
    r'(?i:(?:(?:This|That|The|A) (?:[a-z-]+ ){0,2}(?:shore|beach|bay|room|gate|yard|street|city|'
    r'campus|building|courtyard|hall|harbor|safe zone)\b|Beyond it\b|Across the\b))')
PROFILE_GUIDE = re.compile(r"(?i:That(?:['’]s| is)|This is|It(?:['’]s| is)|Over there)[ \t]+")
PROFILE_THANKS = re.compile(r'(?i:Thank you|Thanks)(?: very much| a lot)?[!.]')
HONORED_QUESTION = re.compile(
    rf'(?P<title>(?:Master|Captain|Commander|Doctor|Professor|Lady|Sir) {PERSON_TOKEN}'
    rf'(?: {PERSON_TOKEN})?)[!.][ \t]+Did you (?:defeat|beat|fight|face) {PERSON_TOKEN}'
    rf'(?: {PERSON_TOKEN}){{0,2}}\?')
CONFIRMS_ACCOUNT = re.compile(r'(?:uh[.!,][ \t]+)?(?:yes|yeah|I did)[,.!]',re.I)
CUT_OFF_DISCOVERY = re.compile(r'(?:…|\.\.\.)?[ \t]*how did you[—–]',re.I)
WISHES_TO_HAVE_SEEN = re.compile(
    r"(?:incredible|amazing|remarkable|wonderful)[!.][ \t]+I wish I could(?:['’]ve| have) seen "
    r'(?:the (?:fight|battle|duel)|it)\b',re.I)
VISITOR_LOOKS = re.compile(
    rf'[ \t]*\n\n(?:For a moment[, ]+)?[Tt]he (?:old |young )?{PROFILE_ROLE} (?:just )?'
    r'(?:goggled|stared|looked|peered) at (?:him|her)\.[ \t]+'
    r'(?:Looking|Studying) (?:him|her)(?: up and down)?(?:,[ \t]+[^.!?]{1,40})?\.[ \t]*\n\n[ \t]*')
EXPLAINS_LOOK = re.compile(
    r'(?:ah[!.][ \t]+)?(?:pardon|sorry)[.!,][ \t]+(?:simply[—–]simply |simply |just )?'
    r'(?:taking you in|looking at you)\b',re.I)
ANNOUNCES_DEPARTURE = re.compile(r"\bI(?:['’]m| am) (?:going to|about to) (?:go|leave) now[.!]",re.I)
HEARS_VISITOR = re.compile(
    r'[ \t]*\n\n(?P<hearer>He|She) heard the (?P<role>man|guy|woman|boy|girl)[’\x27]s '
    r'(?:[a-z-]+ )?voice (?:ring|call|carry) out behind (?P<object>him|her)[—–][ \t]*')
PARTING_HONOR = re.compile(
    rf'(?:it was an? )?honou?r (?:meeting|to meet) you,[ \t]+'
    rf'(?P<title>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{1,2}})[.!]',re.I)
NAMED_PARENT = re.compile(
    rf'(?:His|Her) (?P<relation>father|mother),[ \t]+(?P<name>{PERSON_TOKEN}), '
    r'(?:looked|turned) (?:over|around|to (?:him|her))\.')
PARENT_TAG = re.compile(
    r'[ \t]*(?P<subject>he|she) (?:said|replied|asked)(?: in a [a-z -]{3,30} voice)?\.[ \t]*',re.I)
PARENT_ADDRESS = re.compile(r'(?:well|yes|no|listen|look),[ \t]+(?:son|daughter)[,.!]',re.I)
PARENT_QUESTION = re.compile(r'\b(?:you (?:know|remember)|have you heard)\b[^?]{3,110}\?',re.I)
CHILD_GIVES_EXAMPLE = re.compile(r'(?:yes|yeah|right|sure)\.[ \t]+(?:like|for example)\b',re.I)
PARENT_FOLLOWS_EXAMPLE = re.compile(r'(?:well|right|yes),[ \t]+(?:he|she|they)\b',re.I)
PARENT_PAUSE = re.compile(r'[ \t]*\n\n(?P<subject>He|She) shook (?P<possessive>his|her) head\.[ \t]*\n\n[ \t]*')
COMPARISON_UNITS = re.compile(
    r'\b(?:(?P<time>hours?|minutes?|days?)|(?P<attempts>tr(?:y|ies)|attempts?))\b',re.I)
RANKED_OBSERVER = re.compile(
    rf'[ \t]*(?:[A-Z][^,.!?\n]{{4,55}},[ \t]+)?(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{1,2}}),[ \t]+'
    r'(?:[A-Z][a-z]+ )?Rank #?\d+,[ \t]+(?:sat|stood|knelt|crouched|waited)\b[^.!?\n]{5,115}\.')
RANKED_PERCEPTION = re.compile(r'[ \t]*(?P<subject>He|She) (?:felt|sensed|noticed)\b[^\n]*[.!?…][ \t]*')
OBSERVER_WHISPER = re.compile(r'[ \t]+(?P<subject>he|she) whispered\.[ \t]*')
SUBORDINATE_REPORT = re.compile(
    r'\b(?P<possessive>His|Her) (?:deputy|second-in-command|lieutenant|assistant) '
    r'(?:piped up|called|spoke up) (?:behind|beside) (?P<object>him|her)\.[ \t]*$')
SUBORDINATE_ADDRESS = re.compile(r"(?i:sir|ma[’']am|captain|commander)[,!?.]")
OBSERVER_TURNS = re.compile(rf'(?P<name>{PERSON_TOKEN}) (?:whirled|turned|spun) (?:around|round)\.[ \t]*')
OBSERVER_REALIZATION = re.compile(r"(?:it|this)(?: is|[’']s) (?:happening|starting)[!.]",re.I)
OBSERVER_DIRECTIVE = re.compile(r'(?:pay attention|listen(?: closely)?|watch(?: closely)?|look)[!.]',re.I)
OBSERVER_REPORT = re.compile(
    r'[ \t]+(?P<subject>he|she) said,[ \t]+(?:his |her )?heart '
    r'(?:thumping|pounding|racing)(?: [a-z]+ly)?\.[ \t]*')
OBSERVER_GROUP_RESPONSE = re.compile(
    rf'[ \t]*\n\n[ \t]*(?:They(?: all)?|The others) (?:nodded|agreed)\.[ \t]+'
    rf'(?:And |Then )?(?P<name>{PERSON_TOKEN}) (?:turned|looked) back(?: too)?\.')
RANKED_LEADER_REVEAL = re.compile(
    rf'\b(?P<subject>He|She) was (?:[A-Z][a-z]+ )?Rank #?\d+,[ \t]+'
    rf'(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{1,2}})\.'
    r'(?:[ \t]+The [A-Z][A-Za-z -]{3,60}\.)?[ \t]*$')
LEADER_OUTCRY = re.compile(
    r'(?P<report>[ \t]+(?P<subject>he|she) (?P<verb>boomed|bellowed|cried)\.)[ \t]+'
    r'(?P<reaction>He|She) (?:slapped|patted|clutched) (?:his|her) (?:belly|chest|knee|thigh)\.[ \t]*')
ADVISER_QUESTION = re.compile(r'\b(?:you|your)\b[^,.!?]{1,120},[ \t]+(?:Master|Captain|Commander)\?',re.I)
ADVISER_REVEAL = re.compile(
    rf'[ \t]+It was (?P<possessive>his|her) (?:advis(?:er|or)|deputy|lieutenant),[ \t]+'
    rf'(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[ \t]*[—–][^.!?;:“”"\n]{{3,90}}\.[ \t]*\n\n[ \t]*')
LEADER_REACTION = re.compile(
    rf'[ \t]+(?P<name>{PERSON_TOKEN}) (?:scrunched (?:his|her) face|frowned|scowled)\.[ \t]+'
    rf'(?P<subject>He|She) [^.!?;:“”"\n]{{2,115}}?;[ \t]+[^.!?;:“”"\n]{{1,90}}'
    rf'\b(?P<adviser>{PERSON_TOKEN})[’\x27]s [a-z -]{{3,40}}\.[ \t]*')
ADVISER_APOLOGY = re.compile(
    rf'(?P<report>[ \t]+(?P<verb>winced|mumbled|murmured) (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})),[ \t]+'
    r'(?:rubbing|touching|feeling)[^.!?;:“”"\n]{3,58}\.[ \t]*\n\n[ \t]*')
LEADER_CONSIDERS = re.compile(
    rf'(?P<name>{PERSON_TOKEN}) (?:tongued (?:his|her) cheek|rubbed (?:his|her) chin|'
    r'scratched (?:his|her) head)(?:,[ \t]+and (?:frowned|sighed|smiled))?\.[ \t]*')
LEADER_DRINKS = re.compile(
    r'[ \t]+Smiling,[ \t]+(?P<subject>he|she) took (?:another|a) (?:swig|sip|drink)\.[ \t]*')
LEADER_LAUGHS = re.compile(
    r'[ \t]+(?P<subject>He|She) let out (?:another|a) (?:booming|roaring|hearty) laugh[.!]')


def profiled_new_speaker(text, quote, previous, following, reports, witness, *, profiled_admissions=False):
    """Use a printed identity panel between an arrival or discussion and the first reply."""
    if not plain_quote(quote):
        return
    gap_start = max(0,quote.start-750,previous.end if previous else 0)
    profiles = list(NAMED_CHARACTER_PROFILE.finditer(text,gap_start,quote.start))
    if len(profiles)!=1:
        return
    profile, = profiles
    if not person_name(profile['actor']):
        return
    prior_end = profile.start()
    prior_start = text.rfind('\n\n',gap_start,prior_end)
    prior_start = prior_start+2 if prior_start>=0 else gap_start
    arrived = list(PROFILE_INTRODUCTION.finditer(text,prior_start,prior_end))
    if profiled_admissions and ADMISSION_COMPLAINT.search(text,quote.start+1,quote.end-1):
        arrived.extend(PROFILE_ADMISSION.finditer(text,prior_start,prior_end))
    if len(arrived)!=1:
        return
    arrival, = arrived
    role = arrival['role'].lower()
    leading = PROFILE_SPEAKER_BEAT.fullmatch(text,profile.end(),quote.start)
    tag_pattern = ADMISSION_TAG if arrival.re is PROFILE_ADMISSION else STAFF_PRONOUN_REPORT
    tag = tag_pattern.match(text,quote.end)
    existing = reports.get(quote)
    if existing and (not tag or existing['actor'].casefold()!=tag['subject'].casefold()):
        return
    if leading and leading['role']!=role:
        return
    if not leading and (text[profile.end():quote.start].strip() or not tag
                        or PROFILE_GENDER.get(role)!=tag['subject'].casefold()):
        return
    if tag and role in PROFILE_GENDER and PROFILE_GENDER[role]!=tag['subject'].casefold():
        return
    report_start = leading.start() if leading else tag.start()
    report_end = tag.end() if tag else quote.start
    proof = witness(arrival.start(),max(report_end,quote.end))
    if len(proof)!=6:
        return
    report = {'quote':quote,'actor':profile['actor'],'verb':'said',
              'mention_start':profile.start('actor'),'mention_end':profile.end('actor'),
              'reporting_start':report_start,'reporting_end':report_end,'basis':'verified_cast_report',
              'introduction_witness':proof}
    reports[quote] = report
    if (tag and following and following not in reports and plain_quote(following)
            and not text[tag.end():following.start].strip()
            and '\n' not in text[tag.end():following.start]
            and len(all_proof:=witness(arrival.start(),following.end))==6):
        reports[following] = {**report,'quote':following,'introduction_witness':all_proof}
    return report,arrival.start(),role


def profiled_admission_dialogue(text, opening, following, reports, witness, profile):
    """Follow the profiled applicant through the wait and an interrupted objection."""
    if len(following)!=6:
        return
    anchor,arrival,role = profile
    subject = PROFILE_GENDER.get(role)
    introduced = PROFILE_ADMISSION.match(text,arrival)
    address,hold,wait,admitted,protest,reaction = following
    if (not introduced or not subject or any(not plain_quote(q) for q in following)
            or not ADMISSION_COMPLAINT.search(text,opening.start+1,opening.end-1)
            or text[address.start+1:address.end-1].casefold().rstrip(',!.') not in ('miss','madam','sir')
            or not NEXT_PARAGRAPH.fullmatch(text,anchor['reporting_end'],address.start)
            or not ATTENDANT_TAG.fullmatch(text,address.end,hold.start)
            or not ADMISSION_WAIT.search(text,hold.start+1,hold.end-1)
            or not NEXT_PARAGRAPH.fullmatch(text,hold.end,wait.start)
            or not ASKS_WAIT_TIME.fullmatch(text,wait.start+1,wait.end-1)
            or not ADMISSION_GREETING.fullmatch(text,admitted.start+1,admitted.end-1)):
        return
    admitted_by = ATTENDANT_ADMITS_VISITOR.search(text,wait.end,admitted.start)
    start_protest = NEXT_PARAGRAPH.match(text,admitted.end,protest.start)
    if not admitted_by or admitted_by.end()!=admitted.start or not start_protest:
        return
    stage = ADMISSION_PROTEST.fullmatch(text,start_protest.end(),protest.start)
    falters = ADMISSION_FALTERS.fullmatch(text,protest.end,reaction.start)
    if (not stage or stage['description'].casefold()!=introduced['description'].casefold()
            or PROFILE_GENDER.get(stage['role'].casefold().replace('lady','woman'))!=subject
            or not re.match(r'(?i:why (?:does|did|can) (?:he|she|they)\b)',text[protest.start+1:protest.end-1])
            or text[protest.end-2] not in '—–'
            or not falters or falters['subject'].casefold()!=subject
            or not BRIEF_SURPRISE.fullmatch(text,reaction.start+1,reaction.end-1)):
        return
    turns = (wait,protest,reaction)
    if any(quote in reports for quote in turns):
        return
    if (proof:=witness(arrival,reaction.end)) and len(proof)<=24:
        for quote in turns:
            reports[quote] = {**anchor,'quote':quote,'reporting_start':quote.end,'reporting_end':quote.end,
                              'introduction_witness':proof}


def named_profile_listener(text, quote, reports, following=None):
    observed = reports.get(quote)
    if not observed or observed['basis']!='explicit_reporting_clause':
        return None
    printed = NAMED_TURN_BOUNDARY.match(text,quote.end)
    if not printed or (following and not NEXT_PARAGRAPH.fullmatch(text,printed.end(),following.start)):
        return None
    label = person_name(printed['name'] or printed['inverted'])
    if label and normalize_name(label)==normalize_name(observed['actor']):
        return label,printed.end()
    return None


def profiled_parting_exchange(text, opening, following, reports, witness, profile):
    """Keep the profiled visitor's reaction, apology, and call after the listener leaves."""
    if len(following)!=9:
        return
    anchor,arrival,role = profile
    request,answer,cutoff,admiration,thanks,query,apology,departure,call = following
    recognized = HONORED_QUESTION.fullmatch(text,request.start+1,request.end-1)
    listener = named_profile_listener(text,answer,reports)
    if (not recognized or not listener or anchor['actor']==listener[0]
            or reports.get(request,{}).get('actor')!=anchor['actor']
            or '\n' in text[opening.end:request.start]
            or not NEXT_PARAGRAPH.fullmatch(text,request.end,answer.start)
            or not CONFIRMS_ACCOUNT.fullmatch(text,answer.start+1,answer.end-1)
            or text[listener[1]:cutoff.start].strip() or '\n' in text[listener[1]:cutoff.start]
            or not CUT_OFF_DISCOVERY.fullmatch(text,cutoff.start+1,cutoff.end-1)
            or not WISHES_TO_HAVE_SEEN.match(text,admiration.start+1,admiration.end-1)
            or not PROFILE_THANKS.fullmatch(text,thanks.start+1,thanks.end-1)):
        return
    watch = VISITOR_LOOKS.fullmatch(text,thanks.end,query.start)
    heard = HEARS_VISITOR.fullmatch(text,departure.end,call.start)
    honor = PARTING_HONOR.match(text,call.start+1,call.end-1)
    if (not watch or watch['role']!=role or not heard or heard['role'].replace('guy','man')!=role
            or heard['object']!=('him' if heard['hearer']=='He' else 'her') or not honor
            or normalize_name(honor['title'])!=normalize_name(recognized['title'])
            or text[query.start+1:query.end-1].casefold()!='what are you doing?'
            or not EXPLAINS_LOOK.match(text,apology.start+1,apology.end-1)
            or not ANNOUNCES_DEPARTURE.search(text,departure.start+1,departure.end-1)
            or not all(NEXT_PARAGRAPH.fullmatch(text,left.end,right.start) for left,right in (
                (cutoff,admiration),(admiration,thanks),(query,apology)))
            or NEW_VOICE_COMPETITION.search(text,cutoff.end,call.end)):
        return
    turns = (admiration,apology,call)
    if any(quote in reports or quote.continued_at or quote.missing_opening for quote in turns):
        return
    if (proof:=witness(arrival,call.end)) and len(proof)<=22:
        for quote in turns:
            reports[quote] = {**anchor,'quote':quote,'reporting_start':quote.end,'reporting_end':quote.end,
                              'introduction_witness':proof}


def profiled_exchange(text, opening, following, reports, witness, profile):
    """Follow a profiled greeter through a clarification and a spoken name."""
    if len(following)<4:
        return
    anchor,arrival,role = profile
    echoed,definition,accepted,identified = following[:4]
    line = text[opening.start+1:opening.end-1]
    question = PROFILE_OPEN_QUESTION.search(line)
    echo = PROFILE_ABBREVIATION_QUESTION.fullmatch(text,echoed.start+1,echoed.end-1)
    expansion = PROFILE_DEFINITION.fullmatch(text,definition.start+1,definition.end-1)
    if not (question and echo and expansion):
        return
    term = question['term'].replace('.','')
    initials = ''.join(word[0] for word in expansion['expansion'].split() if word[0].isupper())
    if (echo['term'].replace('.','')!=term or initials!=term or definition in reports or identified in reports
            or any(not plain_quote(quote) for quote in (echoed,definition,accepted))
            or identified.continued_at or identified.missing_opening
            or text[identified.start] not in '"“' or text[identified.end-1] not in '"”'
            or not NEXT_PARAGRAPH.fullmatch(text,max(opening.end,anchor['reporting_end']),echoed.start)
            or not NEXT_PARAGRAPH.fullmatch(text,definition.end,accepted.start)
            or not PROFILE_ACCEPTANCE.fullmatch(text,accepted.start+1,accepted.end-1)):
        return
    first_listener = named_profile_listener(text,echoed,reports,definition)
    second_listener = named_profile_listener(text,accepted,reports,identified)
    owner = normalize_name(anchor['actor'])
    if not (first_listener and second_listener) or any(
            normalize_name(item[0]).split()[0]==owner.split()[0] for item in (first_listener,second_listener)):
        return
    identity = text[identified.start+1:identified.end-1]
    spoken_name = NEWCOMER_INTRO.search(identity)
    if (not spoken_name or normalize_name(spoken_name['name']) not in (owner,owner.split()[0])
            or (prefix:=identity[:spoken_name.start()].strip()) and not PROFILE_AFFIRMATION.fullmatch(prefix)):
        return
    proof = witness(arrival,identified.end)
    if len(proof)!=10:
        return

    def add(quote, evidence):
        reports[quote] = {**anchor,'quote':quote,'reporting_start':quote.end,'reporting_end':quote.end,
                          'introduction_witness':evidence}

    add(definition,proof)
    add(identified,proof)
    if len(following)<6 or not re.search(r'(?i)\b(?:see|notice|look at) that\?$',identity):
        return
    directions,thanks = following[4:6]
    if (directions in reports or not plain_quote(directions)
            or not PROFILE_GUIDE.match(text,directions.start+1,directions.end-1)
            or not NEXT_PARAGRAPH.fullmatch(text,directions.end,thanks.start)
            or not PROFILE_THANKS.fullmatch(text,thanks.start+1,thanks.end-1)):
        return
    beat_start = NEXT_PARAGRAPH.match(text,identified.end,directions.start)
    beat_end = text.rfind('\n\n',identified.end,directions.start)
    if not beat_start or beat_end<beat_start.end() or text[beat_end:directions.start].strip():
        return
    beat = PROFILE_POINT.match(text,beat_start.end(),beat_end)
    if not beat or beat['subject'].casefold()!=PROFILE_GENDER.get(role):
        return
    setting = text[beat.end():beat_end]
    if setting and ('\n' in setting or not PROFILE_PLACE.match(setting)
                    or NEW_VOICE_COMPETITION.search(setting) or VOICE_SCENE_BREAK.search(setting)):
        return
    last_listener = named_profile_listener(text,thanks,reports)
    if not last_listener or normalize_name(last_listener[0]) not in {
            normalize_name(item[0]) for item in (first_listener,second_listener)}:
        return
    guided_proof = witness(arrival,last_listener[1])
    if len(guided_proof)==13:
        add(directions,guided_proof)


def named_parent_reply(text, quotes, reports, witness):
    """Keep a named parent's comparison with them around a child's example."""
    for index in range(len(quotes)-7):
        child_opening,question,greeting,prompt,example,account,result,ack = quotes[index:index+8]
        child = reports.get(child_opening)
        if (not child or child.get('basis')!='explicit_reporting_clause'
                or not (child_name:=person_name(child['actor']))
                or not PARENT_ADDRESS.fullmatch(text,greeting.start+1,greeting.end-1)
                or text[question.end-2]!='?'):
            continue
        paragraph = NEXT_PARAGRAPH.match(text,question.end,greeting.start)
        parent = NAMED_PARENT.match(text,paragraph.end(),greeting.start) if paragraph else None
        spoken = PARENT_TAG.fullmatch(text,greeting.end,prompt.start)
        if not parent or not spoken:
            continue
        name = person_name(parent['name'])
        short = child_name.split()[0]
        previous_paragraph = text.rfind('\n\n',child_opening.end,question.start)
        if (not name or normalize_name(name) in normalize_name(child_name).split() or previous_paragraph<0
                or not re.match(re.escape(short)+r'\b',text[previous_paragraph+2:question.start])
                or not re.search(r'[.!?][ \t]+'+re.escape(name)+r'\b',text[parent.end()-1:greeting.start])):
            continue
        subject,possessive = ('he','his') if parent['relation']=='father' else ('she','her')
        pause = PARENT_PAUSE.fullmatch(text,account.end,result.start)
        if (spoken['subject'].casefold()!=subject or not pause or pause['subject'].casefold()!=subject
                or pause['possessive']!=possessive
                or any(quote.continued_at or quote.missing_opening or text[quote.start] not in '"“'
                       for quote in (greeting,prompt,account,result))
                or not PARENT_QUESTION.search(text,prompt.start+1,prompt.end-1)
                or not CHILD_GIVES_EXAMPLE.match(text,example.start+1,example.end-1)
                or not PARENT_FOLLOWS_EXAMPLE.match(text,account.start+1,account.end-1)
                or not BRIEF_SURPRISE.fullmatch(text,ack.start+1,ack.end-1)
                or not all(NEXT_PARAGRAPH.fullmatch(text,left.end,right.start) for left,right in (
                    (prompt,example),(example,account),(result,ack)))):
            continue
        if (any(quote in reports for quote in (prompt,account,result))
                or (old:=reports.get(greeting)) and old['actor'].casefold()!=subject):
            continue
        units = [{match.lastgroup for match in COMPARISON_UNITS.finditer(text,quote.start+1,quote.end-1)}
                 for quote in (account,result)]
        if len(units[0]&units[1])!=2:
            continue
        if (proof:=witness(child_opening.start,ack.end)) and len(proof)<=12:
            anchor = {'actor':name,'verb':'said','mention_start':parent.start('name'),
                      'mention_end':parent.end('name'),'basis':'verified_cast_report','introduction_witness':proof}
            for quote in (greeting,prompt,account,result):
                reports[quote] = {**anchor,'quote':quote,'reporting_start':quote.end,
                                  'reporting_end':spoken.end() if quote==greeting else quote.end}


def ranked_observer_exchange(text, quotes, reports, witness):
    """Bind a ranked observer to an exchange with their separately reported subordinate."""
    if len(quotes)<5:
        return
    whisper,question,realization,directive,explanation = quotes[:5]
    if any(not plain_quote(quote) or quote.missing_opening or text[quote.start] not in '"“'
           for quote in (whisper,question,realization,directive,explanation)):
        return
    introduction_end = text.rfind('\n\n',0,whisper.start)
    if introduction_end<0:
        return
    preceding_break = text.rfind('\n\n',0,introduction_end)
    start = preceding_break+2 if preceding_break>=0 else 0
    profile = RANKED_OBSERVER.match(text,start,introduction_end)
    perception = RANKED_PERCEPTION.fullmatch(text,introduction_end+2,whisper.start)
    whisper_tag = OBSERVER_WHISPER.match(text,whisper.end,question.start)
    if (not profile or not perception or not whisper_tag
            or not (actor:=person_name(profile['actor']))
            or whisper_tag['subject']!=perception['subject'].casefold()
            or not (break_after_whisper:=NEXT_PARAGRAPH.match(text,whisper_tag.end(),question.start))
            or not SUBORDINATE_ADDRESS.match(text,question.start+1,question.end-1)):
        return
    subject = whisper_tag['subject']
    aide = SUBORDINATE_REPORT.search(text,break_after_whisper.end(),question.start)
    relative = ('His','him') if subject=='he' else ('Her','her')
    addressed = NEXT_PARAGRAPH.match(text,question.end,realization.start)
    turn = OBSERVER_TURNS.fullmatch(text,addressed.end(),realization.start) if addressed else None
    if (not aide or (aide['possessive'],aide['object'])!=relative or not turn
            or '\n' in text[break_after_whisper.end():question.start]
            or not OBSERVER_REALIZATION.fullmatch(text,realization.start+1,realization.end-1)
            or not OBSERVER_DIRECTIVE.fullmatch(text,directive.start+1,directive.end-1)):
        return
    aftermath = text[realization.end:directive.start].rstrip(' \t')
    report = OBSERVER_REPORT.fullmatch(text,directive.end,explanation.start)
    response = OBSERVER_GROUP_RESPONSE.match(text,explanation.end)
    first_name = normalize_name(actor).split()[0]
    if (not aftermath.endswith('\n\n') or '\n' in aftermath[:-2]
            or NEW_VOICE_COMPETITION.search(aftermath) or VOICE_SCENE_BREAK.search(aftermath)
            or not report or report['subject']!=subject or not response
            or any(normalize_name(name)!=first_name for name in (turn['name'],response['name']))):
        return
    if any((old:=reports.get(quote)) and normalize_name(old['actor']) not in acceptable
           for quote,acceptable in ((whisper,{subject}), (realization,set()),
                                    (directive,{subject}), (explanation,set()))):
        return
    proof = witness(start,response.end())
    if len(proof)!=6:
        return
    anchor = {'actor':actor,'mention_start':profile.start('actor'),'mention_end':profile.end('actor'),
              'basis':'verified_cast_report','introduction_witness':proof}
    for quote,verb,end in ((whisper,'whispered',whisper_tag.end()),(realization,'said',realization.end),
                           (directive,'said',report.end()),(explanation,'said',explanation.end)):
        reports[quote] = {**anchor,'quote':quote,'verb':verb,'reporting_start':quote.end,'reporting_end':end}


def named_adviser_exchange(text, quotes, reports, witness):
    """Recognize the local short name of a ranked leader and identify their adviser."""
    if len(quotes)<8:
        return
    outcry,praise,question,reaction,rebuke,apology,reply,last = quotes[:8]
    if any(not plain_quote(quote) or quote.missing_opening or text[quote.start] not in '"“'
           for quote in quotes[:8]):
        return
    introduction_end = text.rfind('\n\n',0,outcry.start)
    if introduction_end<0 or text[introduction_end+2:outcry.start].strip():
        return
    seam = text.rfind('\n\n',0,introduction_end)
    leader = RANKED_LEADER_REVEAL.search(text,seam+2 if seam>=0 else 0,introduction_end)
    opening = LEADER_OUTCRY.fullmatch(text,outcry.end,praise.start)
    adviser = ADVISER_REVEAL.fullmatch(text,question.end,reaction.start)
    rebukes = LEADER_REACTION.fullmatch(text,reaction.end,rebuke.start)
    apologizes = ADVISER_APOLOGY.match(text,apology.end,reply.start)
    pauses = LEADER_DRINKS.fullmatch(text,reply.end,last.start)
    closure = LEADER_LAUGHS.match(text,last.end)
    if not all((leader,opening,adviser,rebukes,apologizes,pauses,closure)):
        return
    considers = LEADER_CONSIDERS.fullmatch(text,apologizes.end(),reply.start)
    if (not considers or not NEXT_PARAGRAPH.fullmatch(text,praise.end,question.start)
            or not NEXT_PARAGRAPH.fullmatch(text,rebuke.end,apology.start)
            or not ADVISER_QUESTION.search(text,question.start+1,question.end-1)):
        return
    leader_name = person_name(leader['name'])
    adviser_name = person_name(adviser['name'])
    if not leader_name or not adviser_name:
        return
    names = normalize_name(leader_name).split()
    short = normalize_name(rebukes['name'])
    associate = normalize_name(adviser_name)
    if (short not in (names[0],names[-1]) or normalize_name(considers['name'])!=short
            or associate in names or normalize_name(rebukes['adviser'])!=associate
            or normalize_name(apologizes['name'])!=associate):
        return
    subject = leader['subject'].casefold()
    if (any(cue.casefold()!=subject for cue in (opening['subject'],opening['reaction'],rebukes['subject'],
                                               pauses['subject'],closure['subject']))
            or adviser['possessive']!=('his' if subject=='he' else 'her')):
        return
    assignments = ((outcry,leader,leader_name,opening['verb'],opening.end('report')),
                   (praise,leader,leader_name,'said',praise.end),
                   (question,adviser,adviser_name,'asked',question.end),
                   (reaction,leader,leader_name,'said',reaction.end),
                   (rebuke,leader,leader_name,'said',rebuke.end),
                   (apology,adviser,adviser_name,apologizes['verb'],apologizes.end('report')),
                   (reply,leader,leader_name,'said',reply.end),
                   (last,leader,leader_name,'said',last.end))
    for quote,_,name,_,_ in assignments:
        if old:=reports.get(quote):
            allowed = {normalize_name(name)}
            if name==leader_name:
                allowed.add(subject if quote==outcry else short)
            if normalize_name(old['actor']) not in allowed:
                return
    proof = witness(leader.start(),closure.end())
    if len(proof)!=6:
        return
    for quote,mention,name,verb,end in assignments:
        reports[quote] = {'quote':quote,'actor':name,'mention_start':mention.start('name'),
                          'mention_end':mention.end('name'),'verb':verb,'reporting_start':quote.end,
                          'reporting_end':end,'basis':'verified_cast_report','introduction_witness':proof}


def observations(text, quotes, direct, witness, *, anonymous_replies=False, service_exchanges=False,
                 first_anonymous_reply=False, indirect_staff_reports=False, returning_staff_reports=False,
                 profiled_speakers=False, profiled_exchanges=False, ranked_exchanges=False,
                 adviser_exchanges=False, profiled_conversations=False, parent_comparisons=False, live_speech=False,
                 office_replies=False, arena_announcers=False, service_speakers=False, audience_voices=False):
    """Expose newly described people and explicitly different members of their group."""
    outer = [quote for quote in quotes if not quote.depth]
    reports = {row['quote']:row for row in direct}
    if service_speakers:
        from .dialogue_service_speakers import observations as service_reports

        service_reports(text,outer,reports,witness)
    if ranked_exchanges:
        ranked_observer_exchange(text,outer,reports,witness)
    if adviser_exchanges:
        named_adviser_exchange(text,outer,reports,witness)
    if parent_comparisons:
        named_parent_reply(text,outer,reports,witness)
    if live_speech:
        from .dialogue_live_speech import live_speech_reports

        live_speech_reports(text,outer,reports,witness)
    if office_replies:
        from .dialogue_live_speech import office_reply_reports

        office_reply_reports(text,outer,reports,witness)
    introduced = {}
    for index,quote in enumerate(outer):
        previous = outer[index-1] if index else None
        following = outer[index+1] if index+1<len(outer) else None
        if indirect_staff_reports:
            earlier = outer[index-2] if returning_staff_reports and index>=2 else None
            indirect_staff_report(text,quote,previous,following,reports,witness,earlier=earlier)
        if profiled_speakers:
            profile = profiled_new_speaker(text,quote,previous,following,reports,witness,
                                           profiled_admissions=profiled_conversations)
            if profile and profiled_exchanges:
                profiled_exchange(text,quote,outer[index+1:index+7],reports,witness,profile)
            if profile and profiled_conversations:
                profiled_admission_dialogue(text,quote,outer[index+1:index+7],reports,witness,profile)
                profiled_parting_exchange(text,quote,outer[index+1:index+10],reports,witness,profile)
        if quote in reports:
            continue
        if service_exchanges and (report:=service_courtesy(text,quote,previous,witness)):
            reports[quote] = report
            continue
        if text[quote.end-2] not in ',?!…':
            continue
        if (anonymous_replies and not quote.continued_at
                and (match:=ANONYMOUS_REPLY.match(text,quote.end))
                and (earlier:=earlier_anonymous_turn(text,outer,index,reports))
                and (proof:=witness(earlier[0].start,match.end()))):
            reports[quote] = {**report_from_match(quote,match),'source_scoped_role':True,
                              'introduction_witness':proof,'distinct_from':earlier}
            if first_anonymous_reply:
                tag = ONE_REPORT.match(text,earlier[0].end)
                for preceding in earlier:
                    reports[preceding] = {**report_from_match(preceding,tag),
                                          'source_scoped_role':True,'introduction_witness':proof}
            continue
        if not plain_quote(quote):
            continue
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
    if arena_announcers:
        from .dialogue_live_speech import arena_announcer_reports

        arena_announcer_reports(text, outer, reports, witness)
    if audience_voices:
        from .dialogue_audience import observations as audience_reports

        audience_reports(text,outer,reports,witness)
    return sorted(reports.values(),key=lambda row:row['quote'].start)
