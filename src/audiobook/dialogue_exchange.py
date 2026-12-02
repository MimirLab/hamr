"""Recover short exchanges from independent narrative and reporting witnesses."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from itertools import pairwise
import re

from .core import digest
from .dialogue_callbacks import attested_continuation, own_report, source_parts, spoken
from .dialogue_context import NEUTER_ACTOR, addressed_owners, compatible, named_roles, protected_ownership
from .dialogue_identity import PERSON_TOKEN, address, normalize_name, person_name, source_at, summons
from .dialogue_visits import ENTRY, OBJECT, narrative, weak_owner
from .pdf_layout import adjacent_native_lines


OBJECTION = re.compile(r"\s*(?:but\s+)?(?:I thought|you (?:just )?said)\b", re.I)
SECOND_PERSON = re.compile(r"\byou(?:r|rself|rs)?\b", re.I)
ECHO = re.compile(r"\s*([^\W\d_]{4,})\?\s*")
TURN_BREAK = re.compile(r"\s*(?:--|[—–])?\s*")
REFLECTION = re.compile(r"\s*(?:had\s+)?(?:meant|wanted|intended)\s+to\s+(?:say|ask)\b",re.I)
NEW_PARTICIPANT = re.compile(
    r"\b(?:another\s+(?!to\b)[a-z-]+|someone|somebody|stranger|arrived|entered|came in|joined)\b",re.I)
SEES_VISITOR = re.compile(r'\bI\s+(?:looked\s+(?:down|up|back|around)\s+and\s+)?'
                         r'(?:saw|watched|noticed|recognised|recognized)\s+(?P<object>him|her)\b')
VISIT_BREAK = re.compile(r'\b(?:we\s+parted|(?:he|she)\s+(?:departed|left (?:the|my) '
                         r'(?:room|house)|went away)|(?:another|someone|somebody)\b'
                         r'[^.!?;:]{0,65}\b(?:spoke|said|asked|entered|joined|stepped in))\b',re.I)
QUESTION_ECHO = re.compile(r"what\s+(?P<verb>has|have|had|is|was|were|do|does|did)n['’]t\?").fullmatch
VIEWED_GESTURE = re.compile(
    r'\bI\s+(?:(?:could\s+)?see|saw)\s+(?:that\s+)?(?P<subject>he|she)\s+'
    r'(?:made|gave)\s+(?:a|an)\s+gesture[^.!?;:]{0,75}\.\s*\Z',re.I)
HEARD_VISITOR = re.compile(r'\b(?:as soon as|so soon as)\s+(?P<subject>he|she)\s+spoke\b',re.I)
PASSIVE_CUES = {'alternating_turn','nearby_name'}
REPLY_CUES = PASSIVE_CUES | {'local_reported_turn'}
BODY_PART = r'(?:breath|face|eyes?|feet|hands?|head|legs?|arms?|skin|tail|whiskers?|wings?|fur)'
BODY_TRANSITION = re.compile(
    rf'(?:^|(?<=[.!?])|\bwhen\s+)\s*(?P<subject>{NEUTER_ACTOR})'
    r'(?:,\s*after\s+[^,.!?;:"“”]{1,135},)?\s+(?:[a-z]+ly\s+)?'
    rf'(?:let out|caught|held|lowered|raised|shook|wiped|rubbed)\s+its\s+{BODY_PART}\b'
    r'(?:\s+and\s+[a-z][^,.!?;:"“”]{0,90})?\.\s*$',re.I)
BODY_MANNER = re.compile(r'\s+(?:panting|gasping|breathing|wheezing)(?:\s+[a-z]+ly)?\.\s*')
HURT_QUESTION = re.compile(r'\s*(?:did (?:it|that) hurt(?: much)?|are you hurt)\?\s*',re.I)
OWN_HURT = re.compile(rf"\bmy\s+(?:[a-z-]+\s+){{0,2}}{BODY_PART},\s*(?:thanks|thank you)\s*[,!.]?\s*$",re.I)
NEUTER_DEPARTURE = re.compile(
    rf'\s*It\s+(?:scratched|rubbed|shook|wiped|brushed)\s+[^,.!?;:"“”]{{0,72}}\bits\s+{BODY_PART}\b'
    r'[^,.!?;:"“”]{0,36},?\s+and\s+(?:left|went|ran|walked|disappeared|vanished)\b[^,.!?;:"“”]{0,72}\.')
PAIR_ENTRY = re.compile(
    r'\btwo\s+(?:men|women|gentlemen|ladies|boys|girls|companions|friends|strangers)'
    r'(?:,\s*[^.!?;:“”"]{1,125},)?\s+'
    r'(?:approached|arrived|entered|drew near|came|stood|sat)\b[^.!?;:“”"]{0,160}\.',re.I)
PAIR_REPORT_COMPLEMENT = re.compile(
    r'(?:(?:as|while) they (?:drew|walked|came|went|stood|sat|moved|rode|advanced|approached)'
    r'\b[a-z -]{0,65}|and (?:\(it (?:must|should|may) be said\) )?'
    r'the (?:more|less) [a-z-]+ of the two)?\s*,', re.I)
PAIR_REPLY_ROLES = {'the other','the elder','the younger'}
CLARIFY_OBJECT = re.compile(r'([^\W\d_]+) whom\?',re.I)
POSSESSIVE_ANSWER = re.compile(r'your(?: [^\W\d_]+){1,5}[.!]',re.I)
CALLED_BACK = re.compile(
    r'[,\s]*(?P<actor>he|she) (?:called|cried|shouted) back'
    r'(?: (?:over (?:his|her) shoulder|from [a-z -]{1,45}))?\.\s*',re.I)
DEPARTING = re.compile(
    r',\s*(?:at once |then )?(?:(?:starting|setting) off|walking|hurrying|stepping|turning|striding)'
    r'(?: [a-z-]+){0,14}\.\s*',re.I)
EAR_REPORT = re.compile(
    r"\b(?P<actor>he|she) was (?P<verb>murmuring|whispering|speaking),\s*"
    r"(?P<lips>his|her) (?:lips|mouth) (?:at|on|by) (?P<ear>his|her) ear,\s*$",re.I)
REPLY_SUBJECT = re.compile(r'\s*(?:(?:but|and|then|yet)\s+)?(he|she)\b',re.I)
OTHER_SPEECH_PARTICIPANT = re.compile(
    r'(?:^|,)\s*(?:(?:and|but|for|while)\s+)?(?:a|an|the)\s+'
    r'(?:[a-z-]+\s+){0,2}(?:man|woman|boy|girl|lady|gentleman|maid|guest|servant|visitor)\b',re.I)
CALL_VERBS = {'asked','called','cried','exclaimed','shouted'}
POSSESSIVE = {'he':'his','she':'her'}
PROGRESSIVE_VOICE = {'murmuring':'murmured','whispering':'whispered','speaking':'said'}
ACRONYM_ECHO = re.compile(r'([A-Z]{2,8})\?')
DESCRIBED_GREETING = re.compile(
    r'[ \t]*(?:The|A) (?:man|woman|guide|host|usher|attendant) '
    r'(?:smiled|nodded|waved)(?: [a-z]+ly)?\.[ \t]*')
ACRONYM_DEFINITION = re.compile(
    rf"(?:That['’]s short for|That stands for|It stands for)\s+"
    rf"(?P<expansion>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{1,7}})[.!]")
VISITOR_ASSENT = re.compile(r'(?:^|[.!?]\s+)(?:yes|certainly|of course)[,.!]?$', re.I)
HOST_INTRODUCTION = re.compile(
    rf"(?:Great|Excellent|Wonderful|Perfect|Welcome|Very well)[!.]\s+"
    rf"(?:I['’]m|I am|My name is)\s+(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[.!](?:\s|$)")
OWNED_ACTION_REPORT = re.compile(
    r'[ \t]*\.[ \t]*(?P<report>(?P<actor>He|She) '
    r'(?:lowered|raised|lifted|put down|picked up) (?P<possessive>his|her) '
    r'(?:lantern|torch|lamp|hand|head|cup) and '
    r'(?P<verb>said|added|continued|whispered|murmured)(?: [a-z]+ly)?[,:])[ \t]*')
SHORT_SELF_QUESTION = re.compile(r'(?:(?:oh|well|wait),? )?(?:did|do|had|have|was|am) I\?',re.I)
PLAYS_OFF_REPLY = re.compile(
    rf'[ \t]+(?P<report>(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) '
    r'(?P<verb>tried|attempted) to play it off(?: [a-z]+ly)?)(?=[.!?—–])')
DENIAL = re.compile(r'[.… ]*no[.!?…]+',re.I)
DENIAL_FOLLOWUP = re.compile(r'then (?:how|why)\?+!?',re.I)
EXCHANGE_NAME = rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}'
CLAIM_TAG = re.compile(
    rf'[ \t,]*(?:said|asked|croaked|rasped|cried|shouted) (?P<actor>{EXCHANGE_NAME})\.')
CLAIM_REACTION = re.compile(
    r"\s*(?:(?:He|She|They) (?:didn[’']t|couldn[’']t) (?:understand|believe it|see why)\.\s*)?")
DENIAL_ACTION = re.compile(
    rf'\s*(?P<actor>{EXCHANGE_NAME}) (?:blinked|frowned|stared|hesitated)(?:, [a-z]+)?\.\s*')
DENIAL_REFLECTION = re.compile(
    rf"\s*(?:Did|Could|Was|Had) [^!?.\r\n“”\"]{{1,115}}\?[ \t]+"
    rf"But (?P<actor>{EXCHANGE_NAME}) (?:would|could)(?:[’']ve| have) [^!?.\r\n“”\"]{{1,90}}\.")


def exchange_witnesses(text, locations, offsets, block_order, start, end):
    covered = locations[bisect_right(offsets,start)-1:bisect_right(offsets,end-1)]
    if any(block_order[a.id]+1!=block_order[b.id] for (a,_,_),(b,_,_) in pairwise(covered)):
        return []
    evidence = []
    for block,begin,last in covered:
        a,b = max(begin,start),min(last,end)
        part = {'block':block.id,'start':a-begin,'end':b-begin}
        if protected_ownership(block,part):
            return []
        evidence.append({**part,'visible_sha256':digest(text[a:b].encode())})
    return evidence


def acronym_introductions(text, quotes, locations, reports, block_order):
    """Follow an unreported host through a repeated acronym and a printed self-name."""
    offsets = [start for _,start,_ in locations]
    for opening,question,answer,confirmation,introduction in zip(
            quotes,quotes[1:],quotes[2:],quotes[3:],quotes[4:]):
        if not (echo:=ACRONYM_ECHO.fullmatch(spoken(text,question))):
            continue
        exchange = (opening,question,answer,confirmation,introduction)
        fragments = [row['fragment'] for row in exchange]
        if any(len(row['parts'])!=1 or row.get('continued') or row.get('narrative_use')
               or row.get('spoken_form') for row in fragments):
            continue
        blocks = [row['parts'][0]['block'] for row in fragments]
        if any(block_order[left]+1!=block_order[right] for left,right in pairwise(blocks)):
            continue
        if any(row['id'] in reports for row in (fragments[0],fragments[2],fragments[4])):
            continue
        paragraphs = [locations[bisect_right(offsets,row['start'])-1] for row in exchange]
        _,begin,end = paragraphs[0]
        if (not DESCRIBED_GREETING.fullmatch(text,begin,opening['start'])
                or text[opening['end']:end].strip()
                or not re.search(r'\b'+re.escape(echo[1])+r'\?$',spoken(text,opening))):
            continue
        if any(text[left:row['start']].strip() or text[row['end']:right].strip()
               for row,(_,left,right) in ((answer,paragraphs[2]),(introduction,paragraphs[4]))):
            continue
        participants = []
        for row,(block,left,right) in ((question,paragraphs[1]),(confirmation,paragraphs[3])):
            report = reports.get(row['fragment']['id'])
            if (not report or report['block']!=block.id or not (actor:=person_name(report['actor']))
                    or report['verb'] not in ('said','asked','answered','replied') or report.get('voice_source')
                    or not row['end']<=report['reporting_start']<report['reporting_end']<=right
                    or text[left:row['start']].strip() or text[row['end']:report['reporting_start']].strip(' ,\t')
                    or text[report['reporting_end']:right].strip(' .\t')):
                break
            participants.append(actor.casefold())
        if len(participants)!=2:
            continue
        definition = ACRONYM_DEFINITION.fullmatch(spoken(text,answer))
        if not definition or ''.join(word[0] for word in definition['expansion'].split())!=echo[1]:
            continue
        if not VISITOR_ASSENT.search(spoken(text,confirmation)):
            continue
        name = HOST_INTRODUCTION.match(text,introduction['start']+1,introduction['end']-1)
        if not name or not (label:=person_name(name['name'])) or label.casefold() in participants:
            continue
        witness = exchange_witnesses(text,locations,offsets,block_order,begin,introduction['end'])
        source = source_at(locations,offsets,*name.span('name'))
        if witness and source:
            yield label,fragments,witness,source


def short_source_quote(quote):
    fragment = quote['fragment']
    return (len(fragment['parts'])==1 and not any(fragment.get(field) for field in
            ('continued','mixed_delimiters','narrative_use','spoken_form')))


def owned_action_replies(text, quotes, locations, reports, roles, block_order):
    """Keep a tagged speaker through their immediately attached action and next speech cue."""
    offsets = [start for _,start,_ in locations]
    for left,right in pairwise(quotes):
        earlier,reply = left['fragment'],right['fragment']
        if (reply['speaker'] is not None or reply['id'] in reports
                or not all(short_source_quote(row) for row in (left,right))
                or not (owner:=earlier['speaker']) or owner not in roles
                or not (prior:=own_report(left,reports))):
            continue
        block,start,_ = locations[bisect_right(offsets,left['start'])-1]
        if (prior['block']!=block.id or reply['parts'][0]['block']!=block.id
                or text[start:left['start']].strip() or prior['reporting_start']<left['end']
                or not prior['reporting_start']<prior['reporting_end']<=right['start']):
            continue
        start = prior['reporting_end']
        if text[start-1]=='.':
            start -= 1
        if not (report:=OWNED_ACTION_REPORT.fullmatch(text,start,right['start'])):
            continue
        pronoun = report['actor'].casefold()
        if POSSESSIVE[pronoun]!=report['possessive'] or not compatible(roles[owner],pronoun):
            continue
        evidence = exchange_witnesses(text,locations,offsets,block_order,left['start'],right['end'])
        tag = source_at(locations,offsets,*report.span('report'))
        subject = source_at(locations,offsets,*report.span('actor'))
        if evidence and tag and subject:
            yield reply,owner,{'actor':report['actor'],'verb':report['verb'],'block':block.id,
                                'mention_start':subject['start'],'mention_end':subject['end'],
                                'reporting_parts':[tag]},evidence


def played_off_replies(text, quotes, locations, reports, roles, block_order):
    """Connect a short question about the speaker's own words to the named response."""
    offsets = [start for _,start,_ in locations]
    starts = [row['start'] for row in quotes]
    for index in range(2,len(quotes)):
        left,right = quotes[index-1:index+1]
        earlier,reply = left['fragment'],right['fragment']
        if (reply['speaker'] is not None or reply['id'] in reports or not short_source_quote(right)
                or not SHORT_SELF_QUESTION.fullmatch(spoken(text,right))
                or not own_report(left,reports) or not earlier['speaker']):
            continue
        position = bisect_right(offsets,right['start'])-1
        block,start,end = locations[position]
        if position<2 or text[start:right['start']].strip():
            continue
        previous = locations[position-1][0]
        before,begin,finish = locations[position-2]
        if earlier['parts'][-1]['block']!=previous.id or not (
                report:=PLAYS_OFF_REPLY.match(text,right['end'],end)):
            continue
        names = named_roles(roles,reply['scene'])
        matches = addressed_owners(report['actor'],names)
        if len(matches)!=1 or earlier['speaker'] in matches:
            continue
        owner, = matches
        preceding = quotes[bisect_left(starts,begin):bisect_left(starts,finish)]
        anchor = next((row for row in reversed(preceding) if row['fragment']['speaker']==owner
                       and row['fragment']['parts'][-1]['block']==before.id and own_report(row,reports)),None)
        if anchor is None:
            continue
        evidence = exchange_witnesses(text,locations,offsets,block_order,anchor['start'],report.end('report'))
        tag = source_at(locations,offsets,*report.span('report'))
        actor = source_at(locations,offsets,*report.span('actor'))
        if evidence and tag and actor:
            yield reply,owner,{'actor':report['actor'],'verb':report['verb'],'block':block.id,
                                'mention_start':actor['start'],'mention_end':actor['end'],
                                'reporting_parts':[tag]},evidence


def denied_claim_replies(text, quotes, locations, reports, roles, block_order):
    """Follow a named claimant's question after a separate actor denies the claim."""
    offsets = [start for _,start,_ in locations]
    for anchor,claim,denial,reply in zip(quotes,quotes[1:],quotes[2:],quotes[3:]):
        fragment = reply['fragment']
        if (fragment['speaker'] or fragment['id'] in reports
                or not DENIAL_FOLLOWUP.fullmatch(spoken(text,reply))
                or not DENIAL.fullmatch(spoken(text,denial))
                or not SECOND_PERSON.search(spoken(text,claim))
                or not all(short_source_quote(row) for row in (anchor,claim,denial,reply))):
            continue
        position = bisect_right(offsets,reply['start'])-1
        if position<2:
            continue
        (earlier,_,earlier_end),(response,response_start,response_end),(current,start,end) = locations[position-2:position+1]
        blocks = [row['fragment']['parts'][0]['block'] for row in (anchor,claim,denial,reply)]
        if (blocks!=[earlier.id,earlier.id,response.id,current.id]
                or text[claim['end']:earlier_end].strip() or text[denial['end']:response_end].strip()
                or text[start:reply['start']].strip()):
            continue
        tag = CLAIM_TAG.match(text,anchor['end'],claim['start'])
        action = DENIAL_ACTION.fullmatch(text,response_start,denial['start'])
        reflection = DENIAL_REFLECTION.match(text,reply['end'],end)
        if (not tag or not CLAIM_REACTION.fullmatch(text,tag.end(),claim['start'])
                or not action or not reflection
                or normalize_name(tag['actor'])!=normalize_name(reflection['actor'])):
            continue
        names = named_roles(roles,fragment['scene'])
        claimants = addressed_owners(tag['actor'],names)
        respondents = addressed_owners(action['actor'],names)
        if len(claimants)!=1 or len(respondents)!=1 or claimants==respondents:
            continue
        owner, = claimants
        respondent, = respondents
        if any(row['fragment']['speaker'] not in (None,expected)
               for row,expected in ((anchor,owner),(claim,owner),(denial,respondent))):
            continue
        if evidence:=exchange_witnesses(text,locations,offsets,block_order,anchor['start'],reflection.end()):
            yield fragment,owner,None,evidence


def reciprocal_reply(text, question, reply, reports, roles, locations, offsets):
    """Resolve the addressed person's reply when a reciprocal speech tag names their action."""
    call = reports.get(question['fragment']['id'])
    if (not call or call['actor'].casefold() not in POSSESSIVE or call['verb'] not in CALL_VERBS
            or call.get('voice_source') or not question['end']<=call['reporting_start']
            or text[question['end']:call['reporting_start']].strip(' ,\t')):
        return None
    block,begin,_ = locations[bisect_right(offsets,reply['start'])-1]
    leading = text[begin:reply['start']]
    if (not (subject:=REPLY_SUBJECT.match(leading)) or not (report:=EAR_REPORT.search(leading))
            or any(mark in leading for mark in '.!?;“”‘"')
            or OTHER_SPEECH_PARTICIPANT.search(leading)):
        return None
    caller,actor = call['actor'].casefold(),report['actor'].casefold()
    if caller==actor or subject[1].casefold()!=actor or (report['lips'].casefold(),report['ear'].casefold()) != (
            POSSESSIVE[actor],POSSESSIVE[caller]):
        return None
    names = named_roles(roles,reply['fragment']['scene'])
    owners = {owner for label,_,_ in summons(spoken(text,question)) for owner in addressed_owners(label,names)}
    if len(owners)!=1:
        return None
    owner, = owners
    if (owner==question['fragment']['speaker'] or NEW_PARTICIPANT.search(leading)
            or names_another_actor(leading,names,owner)):
        return None
    part = {'block':block.id,'start':report.start(),'end':len(leading.rstrip())}
    return owner, {'actor':report['actor'],'verb':PROGRESSIVE_VOICE[report['verb'].casefold()],
                   'block':block.id,'mention_start':report.start('actor'),'mention_end':report.end('actor'),
                   'reporting_parts':[part]}


def names_another_actor(prose, names, owner):
    return any(role!=owner and re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',prose)
               for name,role in names.items())


def clarified_object(text, anchor, departure, request, question, reply, reports, roles):
    """Follow an echoed request to its speaker when the reply supplies the missing object."""
    asked = own_report(question,reports)
    directed = own_report(anchor,reports)
    if (not asked or not directed or asked['verb']!='asked' or not person_name(asked['actor'])
            or not (owner:=anchor['fragment']['speaker']) or not person_name(directed['actor'])
            or not question['fragment']['speaker'] or owner==question['fragment']['speaker']
            or not reply['bare'] or not POSSESSIVE_ANSWER.fullmatch(spoken(text,reply))):
        return None
    if not (echo:=CLARIFY_OBJECT.fullmatch(spoken(text,question))):
        return None
    if (not re.search(r'\b'+re.escape(echo[1])+r'\b',spoken(text,request),re.I)
            or not CALLED_BACK.fullmatch(text,departure['end'],request['start'])
            or not anchor['end']<=directed['reporting_start']<directed['reporting_end']<=departure['start']
            or not question['end']<=asked['reporting_start']<asked['reporting_end']<=reply['start']
            or any(row['fragment']['speaker']!=owner and not weak_owner(row['fragment'],PASSIVE_CUES)
                   for row in (departure,request))
            or any(row['fragment']['id'] in reports for row in (departure,request))):
        return None
    end = directed['reporting_end']
    prose = text[end-int(text[end-1]==','):departure['start']]
    if (not DEPARTING.fullmatch(prose)
            or names_another_actor(prose,named_roles(roles,reply['fragment']['scene']),owner)):
        return None
    return owner


def witnessed_replies(scenes,reports,roles,block_order):
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for index,(question,reply) in enumerate(pairwise(quotes)):
            target = reply['fragment']
            if (target['id'] in reports or not weak_owner(target,PASSIVE_CUES)
                    or not all(map(short_source_quote,(question,reply)))):
                continue
            before,after = (row['fragment']['parts'][0]['block'] for row in (question,reply))
            if block_order[before]+1!=block_order[after]:
                continue
            if resolved:=reciprocal_reply(text,question,reply,reports,roles,locations,offsets):
                owner,report = resolved
                first,parts = question,(reply,)
            else:
                if index<3:
                    continue
                anchor,departure,request = quotes[index-3:index]
                if (not all(map(short_source_quote,(anchor,departure,request)))
                        or len({row['fragment']['parts'][0]['block'] for row in (anchor,departure,request)})!=1
                        or block_order[request['fragment']['parts'][0]['block']]+1!=block_order[before]
                        or text[request['end']:question['start']].strip()
                        or not (owner:=clarified_object(text,anchor,departure,request,question,reply,reports,roles))):
                    continue
                first,parts,report = anchor,(departure,request,reply),None
            if proof:=exchange_witnesses(text,locations,offsets,block_order,first['start'],reply['end']):
                for row in parts:
                    fragment = row['fragment']
                    if fragment['speaker']!=owner:
                        yield fragment,owner,report,proof


def paired_report_tail(text, quotes, index, report, reports, locations, offsets):
    """Find speech resumed by a comma attached to this speaker's report."""
    if index+1==len(quotes):
        return None
    left,right = quotes[index:index+2]
    fragment = right['fragment']
    end = report['reporting_end']
    if (fragment['id'] in reports or fragment.get('narrative_use') or 'spoken_form' in fragment
            or fragment['speaker'] not in (None,left['fragment']['speaker'])
            or fragment.get('mixed_delimiters') or text[left['start']]!=text[right['start']]
            or not left['end']<=report['reporting_start']<end<=right['start']
            or text[left['end']-2]!=','):
        return None
    bridge = text[end-int(text[end-1]==','):right['start']]
    if not PAIR_REPORT_COMPLEMENT.fullmatch(' '.join(bridge.split())):
        return None
    covered = locations[bisect_right(offsets,left['end']-1)-1:bisect_right(offsets,right['start'])]
    if any(not adjacent_native_lines(a,b) for (a,_,_),(b,_,_) in pairwise(covered)):
        return None
    stop = right['start']-len(bridge)+len(bridge.rstrip())
    parts = source_parts(text,locations,(report['reporting_start'],stop))
    return fragment,{**report,'reporting_end':stop,'reporting_parts':parts}


def reciprocal_addresses(scene, reports, roles, block_order):
    """Identify the speakers when a narrated pair explicitly addresses each other."""
    _,text,quotes,locations = scene
    if 'two' not in text.casefold():
        return
    scope = quotes[0]['fragment']['scene']
    offsets = [start for _,start,_ in locations]
    names = {label:actor for label,actor in named_roles(roles,scope).items() if person_name(label)}
    for index,first in enumerate(quotes[:-1]):
        lead = own_report(first,reports)
        if not lead or normalize_name(lead['actor'])!='the one' or lead['verb'] not in ('said','asked','cried'):
            continue
        start = first['start']
        lower = max(quotes[index-1]['end'] if index else 0,start-650)
        arrivals = list(PAIR_ENTRY.finditer(text,lower,start))
        if len(arrivals)!=1:
            continue
        after_arrival = text[arrivals[0].end():start].lstrip()
        if NEW_PARTICIPANT.search(after_arrival) or ENTRY.search(after_arrival):
            continue
        tail = paired_report_tail(text,quotes,index,lead,reports,locations,offsets)
        reply_index = index+1+bool(tail)
        if reply_index>=len(quotes):
            continue
        reply = quotes[reply_index]
        answer = own_report(reply,reports)
        seam = quotes[reply_index-1]['end'] if tail else lead['reporting_end']
        if (not answer or normalize_name(answer['actor']) not in PAIR_REPLY_ROLES
                or answer['verb'] not in ('replied','answered','responded','rejoined')
                or not reply['end']<=answer['reporting_start']<answer['reporting_end']
                or text[seam:reply['start']].strip(' \t\r\n.')):
            continue
        calls = [address(spoken(text,row)) for row in (first,reply)]
        if not all(calls):
            continue
        owners = [addressed_owners(call[0],names) for call in calls]
        if any(len(group)!=1 for group in owners):
            continue
        listener,caller = (next(iter(group)) for group in owners)
        if caller==listener or {caller,listener}&{row['fragment']['speaker'] for row in (first,reply)}:
            continue
        answer_tail = paired_report_tail(text,quotes,reply_index,answer,reports,locations,offsets)
        end = quotes[reply_index+1]['end'] if answer_tail else answer['reporting_end']
        evidence = exchange_witnesses(text,locations,offsets,block_order,arrivals[0].start(),end)
        if evidence:
            yield ((first['fragment'],caller,lead,tail),
                   (reply['fragment'],listener,answer,answer_tail)),evidence


def witnessed_visit_speech(scene,reports,roles,role,narrator,pronoun,bounds,source,block_order,*,arrival):
    """Resolve speech reports and bounded exchanges during an independently witnessed visit."""
    from .dialogue_analysis import REPEATED_WORD_REPORT

    _,text,quotes,locations = scene
    start,end = bounds
    offsets = [begin for _,begin,_ in locations]
    if not start<end or not compatible(roles[role],pronoun):
        return
    witnesses = [{key:value for key,value in part.items() if key!='sha256'}
                 | {'visible_sha256':part['sha256']} for part in source]
    prose = narrative(text,quotes,start,end)
    if arrival:
        seen = SEES_VISITOR.search(prose,0,min(len(prose),360))
        if not seen or seen['object']!=OBJECT[pronoun]:
            return
        sight = exchange_witnesses(text,locations,offsets,block_order,start+seen.start(),start+seen.end())
        if not sight:
            return
        witnesses = [*witnesses,*sight]
        start += seen.end()
        prose = narrative(text,quotes,start,end)
    participants = {pronoun,'i','we',normalize_name(roles[role]['label'])}
    new_actor = next((match for match in ENTRY.finditer(prose)
                      if normalize_name(match['actor']) not in participants),None)
    pause = VISIT_BREAK.search(prose)
    end = min([end,*(start+match.start() for match in (new_actor,pause) if match)])
    local = []
    anchored = {}
    for quote in quotes:
        if not start<=quote['start']<quote['end']<=end:
            continue
        fragment = quote['fragment']
        report = reports.get(fragment['id'])
        if report and (subject:=report['actor'].casefold()) not in ('i',pronoun):
            break
        if fragment['speaker'] not in (None,role,narrator) and not weak_owner(fragment,REPLY_CUES):
            break
        local.append((quote,report))
        if (report and quote['end']<=report['reporting_start']<report['reporting_end']<=end
                and not text[quote['end']:report['reporting_start']].strip(' ,\r\n\t')
                and not report.get('voice_source')):
            anchored[fragment['id']] = narrator if subject=='i' else role

    def choice(quote,owner,report,start,stop):
        fragment = quote['fragment']
        if (fragment['speaker'] not in (None,owner) and not weak_owner(fragment,REPLY_CUES)
                or any(fragment.get(field) for field in ('narrative_use','mixed_delimiters','continued','spoken_form'))):
            return None
        evidence = exchange_witnesses(text,locations,offsets,block_order,start,stop)
        if evidence:
            return fragment,owner,report,[*witnesses,*evidence]
        return None

    for quote,report in local:
        owner = anchored.get(quote['fragment']['id'])
        if owner and (result:=choice(quote,owner,report,quote['start'],report['reporting_end'])):
            yield result
    for index,(quote,report) in enumerate(local):
        if index+4<len(local):
            batch = local[index:index+5]
            ask,reply,follow,answer,closing = [row for row,_ in batch]
            if (anchored.get(ask['fragment']['id'])==anchored.get(closing['fragment']['id'])==narrator
                    and not any(after for _,after in batch[1:4])
                    and all(not text[(preceding['reporting_end'] if preceding else left['end']):right['start']].strip()
                            for (left,preceding),(right,_) in pairwise(batch))
                    and all(spoken(text,row).endswith('?') and SECOND_PERSON.search(spoken(text,row))
                            for row in (ask,follow))
                    and all(spoken(text,row).endswith('.') and len(spoken(text,row).split())<=12
                            for row in (reply,answer))
                    and len({row['fragment']['parts'][0]['block'] for row,_ in batch})==5):
                for target,owner in ((reply,role),(follow,narrator),(answer,role)):
                    if result:=choice(target,owner,None,ask['start'],batch[-1][1]['reporting_end']):
                        yield result
        if 0<index<len(local)-1 and not report:
            previous,before = local[index-1]
            following,after = local[index+1]
            echo = QUESTION_ECHO(spoken(text,quote).casefold())
            if (echo and anchored.get(previous['fragment']['id'])==narrator
                    and anchored.get(following['fragment']['id'])==role and after['verb']=='repeated'
                    and re.match(r'what\s+'+echo['verb']+r'\b',spoken(text,previous),re.I)
                    and not text[before['reporting_end']:quote['start']].strip()
                    and (gesture:=VIEWED_GESTURE.search(text[quote['end']:following['start']]))
                    and gesture['subject'].casefold()==pronoun):
                if result:=choice(quote,role,None,previous['start'],after['reporting_end']):
                    yield result
        if not arrival and index and report and report['actor'].casefold()==pronoun:
            previous,_ = local[index-1]
            clause = text[report['reporting_start']:quote['start']]
            suffix = spoken(text,quote).casefold().rstrip('.!?')
            subject = 'his' if pronoun=='he' else 'her'
            heard = HEARD_VISITOR.search(text[previous['end']:report['reporting_start']])
            if (suffix and REPEATED_WORD_REPORT.fullmatch(clause) and re.search(r'\b'+subject+r'\b',clause)
                    and re.search(r'(?<!\w)'+re.escape(suffix)+r'[.!?]*\s*\Z',spoken(text,previous).casefold())
                    and heard and heard['subject'].casefold()==pronoun):
                for target,attached in ((previous,None),(quote,report)):
                    if result:=choice(target,role,attached,previous['start'],quote['end']):
                        yield result


def bodily_replies(scenes, reports, roles, block_order):
    """Keep a witnessed speaker through a question about injury and its answer."""
    for _,text,quotes,locations in scenes:
        if len(quotes)<5:
            continue
        offsets = [start for _,start,_ in locations]
        names = defaultdict(set)
        for label,owner in named_roles(roles,quotes[0]['fragment']['scene']).items():
            names[normalize_name(label)].add(owner)
        for i in range(len(quotes)-4):
            opening,initial_tail,question,answer,answer_tail = quotes[i:i+5]
            query = question['fragment']
            caller = query['speaker']
            asked = reports.get(query['id'])
            if (not caller or query.get('basis')!='explicit_reporting_clause' or not asked
                    or asked.get('voice_source') or not person_name(asked['actor'])
                    or not HURT_QUESTION.fullmatch(text[question['start']+1:question['end']-1])
                    or not OWN_HURT.search(text[answer['start']+1:answer['end']-1])
                    or not SECOND_PERSON.search(text[answer_tail['start']+1:answer_tail['end']-1])):
                continue
            start = quotes[i-1]['end'] if i else offsets[0]
            after = quotes[i+5]['start'] if i+5<len(quotes) else len(text)
            departure = NEUTER_DEPARTURE.match(text,answer_tail['end'],after)
            lead = BODY_TRANSITION.search(text[start:opening['start']]) if opening['start']-start<600 else None
            if not departure or not lead or text[initial_tail['end']:question['start']].strip():
                continue
            owners = names[normalize_name(lead['subject'])]
            if len(owners)!=1 or caller in owners:
                continue
            owner, = owners
            pairs = [(opening,initial_tail,('it',)),(answer,answer_tail,('he','she','it'))]
            if any(not attached_bodily_reply(text,head,tail,pronouns,reports,locations,block_order,roles[owner])
                   for head,tail,pronouns in pairs):
                continue
            if (not question['end']<=asked['reporting_start']<asked['reporting_end']<=answer['start']
                    or text[question['end']:asked['reporting_start']].strip()
                    or text[asked['reporting_end']:answer['start']].strip()):
                continue
            participants = [(quote,owner) for quote in (opening,initial_tail,answer,answer_tail)]
            if any(fragment['speaker']!=owner and not weak_owner(fragment,REPLY_CUES)
                   for quote,_ in participants for fragment in (quote['fragment'],)):
                continue
            if evidence:=exchange_witnesses(text,locations,offsets,block_order,start+lead.start(),departure.end()):
                yield participants,evidence


def attached_bodily_reply(text, head, tail, pronouns, reports, locations, block_order, role):
    report = reports.get(head['fragment']['id'])
    following = reports.get(tail['fragment']['id'])
    if (not report or report.get('voice_source') or report['actor'].casefold() not in pronouns
            or report['verb'] not in ('said','answered','replied') or not compatible(role,report['actor'].casefold())
            or following and following['scene_mention']!=report['scene_mention']
            or text[head['end']:report['reporting_start']].strip()):
        return False
    return attested_continuation(head,tail,report,text,locations,block_order,gesture=BODY_MANNER)


def echoed_neuter_exchanges(scenes, reports, block_order):
    """Use named endpoints and a literal answer echo to recover two turns each."""
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        blocks = {block.id:block for block,_,_ in locations}

        def words(quote):
            return text[quote['start']+1:quote['end']-1]

        def explicit(fragment):
            report = reports.get(fragment['id'])
            return (report if fragment.get('basis')=='explicit_reporting_clause'
                    and report and not report.get('voice_source') else None)

        def tag_between(head,tail):
            fragment = head['fragment']
            report = reports.get(fragment['id'])
            if not report or report['actor'].casefold()!='it' or report.get('voice_source') or (
                    report['verb'] not in ('said','replied','answered') or tail['fragment']['id'] in reports):
                return None
            a,b = report['reporting_start'],report['reporting_end']
            if (not head['end']<=a<b<=tail['start'] or text[b-1]!='.'
                    or not re.fullmatch(r'[\s,]*',text[head['end']:a])
                    or text[b:tail['start']].strip()):
                return None
            before = blocks[report['reporting_parts'][-1]['block']]
            after = blocks[tail['fragment']['parts'][0]['block']]
            if before!=after and (before.locator.get('tagged_paragraph') is None
                                   or not adjacent_native_lines(before,after)):
                return None
            return report

        for index in range(2,len(quotes)-6):
            opening = quotes[index-1]
            question,answer,rest,follow,echo,reply,closing = quotes[index:index+7]
            lead,ending = opening['fragment'],closing['fragment']
            left,right = explicit(lead),explicit(ending)
            respondent,caller = lead['speaker'],ending['speaker']
            if (not left or not right or not respondent or not caller or respondent==caller
                    or not left['actor'].casefold().startswith('the ')
                    or not person_name(right['actor'])
                    or not TURN_BREAK.fullmatch(text[opening['end']:question['start']])
                    or not question['bare'] or not follow['bare']
                    or question['fragment']['id'] in reports or follow['fragment']['id'] in reports):
                continue
            first_line,second_line = map(words,(question,follow))
            repeated = ECHO.fullmatch(words(echo))
            if (not OBJECTION.match(first_line) or not SECOND_PERSON.search(first_line)
                    or not SECOND_PERSON.search(second_line) or not second_line.rstrip().endswith('?')
                    or not repeated or not re.search(r'\b'+re.escape(repeated[1])+r'\b',second_line,re.I)):
                continue
            if (not tag_between(answer,rest) or not tag_between(echo,reply)
                    or any(text[a['end']:b['start']].strip()
                           for a,b in ((question,answer),(rest,follow),(follow,echo),(reply,closing)))):
                continue
            # Confirm the caller through an independent nearby printed report.
            nearby = quotes[max(0,index-4):index-1]
            named = {}
            for quote in nearby:
                fragment = quote['fragment']
                if fragment['speaker']!=respondent and (report:=explicit(fragment)):
                    named.setdefault((fragment['speaker'], report['reporting_start']), (quote,report))
            if len(named)!=1:
                continue
            (anchor,caller_report), = named.values()
            if (anchor['fragment']['speaker']!=caller
                    or normalize_name(caller_report['actor'])!=normalize_name(right['actor'])):
                continue
            last_caller = max(caller_report['reporting_end'], *(quote['end'] for quote in nearby
                             if quote['fragment']['speaker']==caller))
            first_respondent = next((quote for quote in nearby if quote['start']>=last_caller
                                     and quote['fragment']['speaker']==respondent),opening)
            prose = text[last_caller:first_respondent['start']].strip()
            if prose:
                name = re.match(r'\s+'.join(map(re.escape,right['actor'].split()))+r'\b',prose,re.I)
                if (not name or not REFLECTION.match(prose,name.end())
                        or NEW_PARTICIPANT.search(prose)):
                    continue
            participants = [(question,caller),(answer,respondent),(rest,respondent),
                            (follow,caller),(echo,respondent),(reply,respondent)]
            if any((fragment['speaker']!=owner and not weak_owner(fragment,PASSIVE_CUES))
                   or fragment.get('narrative_use') or fragment.get('spoken_form')
                   or fragment['continued'] or fragment['mixed_delimiters']
                   for quote,owner in participants for fragment in (quote['fragment'],)):
                continue
            if evidence:=exchange_witnesses(text,locations,offsets,block_order,anchor['start'],right['reporting_end']):
                yield participants,evidence
