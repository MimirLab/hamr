"""Recover short exchanges from independent narrative and reporting witnesses."""
from bisect import bisect_right
from collections import defaultdict
from itertools import pairwise
import re

from .core import digest
from .dialogue_callbacks import attested_continuation
from .dialogue_context import NEUTER_ACTOR, compatible, named_roles, protected_ownership
from .dialogue_identity import normalize_name, person_name
from .dialogue_visits import weak_owner
from .pdf_layout import adjacent_native_lines


OBJECTION = re.compile(r"\s*(?:but\s+)?(?:I thought|you (?:just )?said)\b", re.I)
SECOND_PERSON = re.compile(r"\byou(?:r|rself|rs)?\b", re.I)
ECHO = re.compile(r"\s*([^\W\d_]{4,})\?\s*")
TURN_BREAK = re.compile(r"\s*(?:--|[—–])?\s*")
REFLECTION = re.compile(r"\s*(?:had\s+)?(?:meant|wanted|intended)\s+to\s+(?:say|ask)\b",re.I)
NEW_PARTICIPANT = re.compile(
    r"\b(?:another\s+(?!to\b)[a-z-]+|someone|somebody|stranger|arrived|entered|came in|joined)\b",re.I)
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
