"""Recover a short exchange whose replies use the same printed neuter tag."""
from bisect import bisect_right
from itertools import pairwise
import re

from .core import digest
from .dialogue_context import protected_ownership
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
            start = anchor['start']
            end = right['reporting_end']
            covered = locations[bisect_right(offsets,start)-1:bisect_right(offsets,end-1)]
            if any(block_order[a.id]+1!=block_order[b.id] for (a,_,_),(b,_,_) in pairwise(covered)):
                continue
            evidence = []
            for block,begin,last in covered:
                a,b = max(begin,start),min(last,end)
                part = {'block':block.id,'start':a-begin,'end':b-begin}
                if protected_ownership(block,part):
                    break
                evidence.append({**part,'visible_sha256':digest(text[a:b].encode())})
            else:
                yield participants,evidence
