"""Recognize a spoken interruption printed between parts of the same thought."""
import re

from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name


NAME = rf'(?i:the\s+)?{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
DASH = r'(--|—|–)'
CUTOFF = re.compile(rf'{DASH}\s*$')
PICKUP = re.compile(rf'\s*(?P<dash>{DASH})?\s*(?:and|or|but|so|which|because|for|yet|nor)\b')
PARENTHETICAL_OPEN = re.compile(r'\s*(?P<mark>[([])')
PARENTHETICAL_CLOSE = re.compile(rf'\s*\)\s*(?P<dash>{DASH})?\s*')
RESUMED_SPEECH = re.compile(
    rf'(?:^|(?<=[.!?]))\s*(?:(?:At last|Then|Finally|Presently)\s+)?(?P<actor>{NAME})\s+'
    r'(?:recovered|regained|found)\s+(?P<possessive>his|her|their)\s+voice\s*,?\s*and\s*,?\s*'
    r'(?:with\s+[^.!?;,:“”"]{1,160},\s*)?(?:(?P<subject>he|she|they)\s+)?'
    rf'(?P<verb>went\s+on|resumed|continued)(?:\s+again)?\s*:\s*{DASH}?\s*$')
OWNED_REPLY = re.compile(rf'\s*(?P<actor>{NAME})\s+(?P<verb>(?:began|started)\s+to\s+say)\s*')
CLOSING_REPLY = re.compile(rf'\s*,?\s*(?P<verb>said|asked|replied)\s+(?P<actor>{NAME})(?=\s*\))')
SELF_CORRECTION = re.compile(
    r'\s*(?:but|then)\s+checked\s+(?:himself|herself|themself|themselves)(?:\s+[a-z]+ly)?'
    r'\s*,?\s+and\s+(?P<verb>said|added|replied)\s*')
SUBJECT = {'his':'he','her':'she','their':'they'}


def named_report(report):
    return (report and report['basis'] in ('explicit_reporting_clause','parenthetical_continuation')
            and not any(report.get(field) for field in ('spoken_form','voice_source','kinship_report','rejoinder'))
            and person_name(re.sub(r'(?i)^the\s+','',report['actor'])))


def report_from_match(quote, match):
    first,last = match.span('actor')
    return {'quote':quote,'actor':match['actor'],'verb':' '.join(match['verb'].split()),
            'mention_start':first,'mention_end':last,'reporting_start':match.start(),
            'reporting_end':len(match[0].rstrip())+match.start(),'basis':'explicit_reporting_clause'}


def plain_quote(quote):
    return not (quote.mixed_delimiters or quote.continued_at)


def interruption(text, outer, index, reports, opening, lead):
    """Find the end of this parenthesis, preserving every quoted reply inside it."""
    left = outer[index]
    previous = opening.end()
    replies = []
    for position in range(index+1,len(outer)):
        quote = outer[position]
        if quote.start-opening.end()>400 or not plain_quote(quote):
            return None
        report = replies[-1] if replies else None
        end = previous
        if (report and previous<=report['reporting_start']<report['reporting_end']<=quote.start
                and not text[previous:report['reporting_start']].strip()):
            end = report['reporting_end']
        if replies and (closing:=PARENTHETICAL_CLOSE.fullmatch(text,end,quote.start)):
            pickup = PICKUP.match(text,quote.start+1,quote.end-1)
            if (opening['mark']=='[' and (len(replies)!=1 or end==previous or not closing['dash'])
                    or quote in reports or text[quote.start]!=text[left.start]
                    or not pickup or not (closing['dash'] or pickup['dash'])):
                return None
            return quote,replies
        if any(mark in text[previous:quote.start] for mark in '()[]'):
            return None
        reply = reports.get(quote)
        if reply is None and (start:=OWNED_REPLY.fullmatch(text,previous,quote.start)
                              or CLOSING_REPLY.match(text,quote.end,quote.end+150)):
            reply = report_from_match(quote,start)
        if (reply is None and report and CUTOFF.search(text,report['quote'].start+1,previous-1)
                and (correction:=SELF_CORRECTION.fullmatch(text,previous,quote.start))):
            reply = {**report,'quote':quote,'verb':correction['verb'],'reporting_start':previous,
                     'reporting_end':quote.start}
        if (not named_report(reply) or normalize_name(reply['actor'])==normalize_name(lead['actor'])
                or not ((previous<=reply['reporting_start']<reply['reporting_end']<=quote.start)
                        or reply['reporting_start']>=quote.end)):
            return None
        replies.append(reply)
        previous = quote.end
    return None


def observe(text, quotes, direct, witness):
    outer = [quote for quote in quotes if not quote.depth]
    reports = {row['quote']:row for row in direct}
    for index,(left,reply) in enumerate(zip(outer,outer[1:])):
        if (not plain_quote(left) or not CUTOFF.search(text,left.start+1,left.end-1)
                or not (opening:=PARENTHETICAL_OPEN.match(text,left.end,reply.start))):
            continue
        lead = reports.get(left)
        if not named_report(lead):
            previous = outer[index-1].end if index else 0
            cue = RESUMED_SPEECH.search(text,previous,left.start)
            if not cue or cue['subject'] not in (None,SUBJECT[cue['possessive']]):
                continue
            if (lead and (lead['actor']!=cue['subject'] or not
                          cue.start()<=lead['reporting_start']<lead['reporting_end']<=left.start)):
                continue
            lead = report_from_match(left,cue)
        if (not named_report(lead) or opening['mark']=='[' and
                lead['verb'] not in ('went on','resumed','continued')):
            continue
        if not (result:=interruption(text,outer,index,reports,opening,lead)):
            continue
        follow,replies = result
        if not witness(min(left.start,lead['mention_start']),follow.end):
            continue
        reports[left] = lead
        reports.update((row['quote'],row) for row in replies)
        reports[follow] = {'quote':follow,'actor':lead['actor'],'verb':lead['verb'],
                           'mention_start':lead['mention_start'],'mention_end':lead['mention_end'],
                           'reporting_start':follow.start,'reporting_end':follow.start,
                           'basis':'parenthetical_continuation',
                           'interrupted_from':left,'interruption_quotes':tuple(row['quote'] for row in replies)}
    return sorted(reports.values(),key=lambda row:row['quote'].start)
