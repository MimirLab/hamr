"""Keep explicitly introduced local workers separate from their named listeners."""

import re
from collections import Counter

from .dialogue_identity import PERSON_TOKEN,normalize_name
from .dialogue_interjections import plain_quote


PERSON = r'(?:person|woman|man|girl|boy|guard|soldier|worker|attendant|clerk|receptionist|concierge)'
GREETER = re.compile(
    rf'(?:^|[.!?][ \t]+)(?P<actor>[Aa]n? (?:[a-z-]+ ){{0,4}}{PERSON}) greeted '
    r'(?:me|him|her|us|them)(?: with (?:a|an) [a-z-]+(?: [a-z-]+){0,3} smile)?\.')
GREETING = re.compile(r'(?:Welcome|Hello|Good (?:morning|afternoon|evening))\b')
NAME_CALL = re.compile(rf'(?:^|(?<=[.!?—–])[ \t]+)(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[!?]')
SAME_GREETER_TAIL = re.compile(
    r'(?:[ \t]+(?P<actor>She|He|They) [^.!?;:“”"\n]{1,110}\.)?'
    r'(?:[ \t]+(?:Almost everyone|Everyone|Everybody|Most people) [^.!?;:“”"\n]{1,100}\.)?[ \t]*')
OTHER_PERSON = re.compile(
    rf'\b(?:[Aa]nother|[Aa] (?:second|different|new)) (?:[a-z-]+ ){{0,4}}{PERSON}\b')
OTHER_VOICE = re.compile(r'\b(?:said|asked|replied|called|shouted|greeted|answered)\b',re.I)
COMMUNICATES = re.compile(
    r'(?P<actor>She|He|They) (?:got|took|brought|pulled) out (?:a|his|her|their) '
    r'(?:crystal|radio|phone|communicator|handset), '
    r'(?:whispered|spoke|murmured) into it, and nodded\.[ \t]*')
CLARIFICATION = re.compile(r'(?:What|What is it|What[’\x27]s (?:that|wrong))[?!]')
PERSONAL_REPLY = re.compile(r'\b(?:I|we|our)\b',re.I)
GROUPS = r'(?:guards|soldiers|workers|attendants|officers|sentinels|sentries|escorts|passengers|students)'
GROUP_LEAD = re.compile(rf'(?P<group>{GROUPS}) (?!and\b)[^.!?;:“”"\n]{{1,150}}\.[ \t]*',re.I)
GROUP_AMBIGUITY = re.compile(rf'\b(?:and|or|beside|behind|with) (?:the |some )?{GROUPS}\b',re.I)
GROUP_REPORT = re.compile(
    r'[ \t]+(?P<verb>shouted|called|cried|yelled|said|announced)(?: out)? '
    r'(?P<actor>one of them)(?:,[ \t]+[a-z][^.!?;:“”"\n]{0,110})?\.[ \t]*')
ANNOUNCER = re.compile(
    r'(?:(?:When|As) (?:they|we|he|she) arrived,[ \t]+)?'
    r'(?P<actor>(?:[Aa]n?|[Tt]he) (?:[A-Za-z-]+ ){0,4}'
    r'(?:official|announcer|herald|guard|attendant|steward|clerk)) '
    r'(?P<verb>blared|boomed|voiced|shouted|called) (?:an? |the )announcement[.:—–][ \t]*')


def paragraph_start(text,offset):
    return text.rfind('\n\n',0,offset)+2 if '\n\n' in text[:offset] else 0


def previous_paragraph(text,offset):
    first = paragraph_start(text,offset)
    end = first
    while end and text[end-1].isspace():
        end -= 1
    return paragraph_start(text,end),end


def observations(text,quotes,reports,witness):
    """Require a printed worker, a vocal act and a directly bounded quotation."""
    greeters = Counter(match['actor'].casefold() for paragraph in text.split('\n\n')
                       for match in GREETER.finditer(paragraph))
    groups = Counter(match['group'].casefold() for paragraph in text.split('\n\n')
                     if (match:=GROUP_LEAD.fullmatch(paragraph)))
    announcers = Counter(match['actor'].casefold() for paragraph in text.split('\n\n')
                         if (match:=ANNOUNCER.fullmatch(paragraph)))
    def assign(quote,actor,mention,proof,verb='said',reporting=None):
        low,high = reporting or (quote.end,quote.end)
        reports[quote] = {'quote':quote,'actor':actor,'surface_actor':text[slice(*mention)],
                         'mention_start':mention[0],'mention_end':mention[1],
                         'reporting_start':low,'reporting_end':high,'verb':verb,
                         'basis':'verified_cast_report','source_scoped_role':True,
                         'bounded_service_speaker':True,
                         'introduction_witness':proof}

    for index,quote in enumerate(quotes):
        if (not plain_quote(quote) or quote.depth or quote.missing_opening
                or quote.start!=paragraph_start(text,quote.start)):
            continue
        low,high = previous_paragraph(text,quote.start)
        previous = text[low:high]
        if not previous or quote in reports:
            continue
        announcement = ANNOUNCER.fullmatch(previous)
        if (announcement and announcers[announcement['actor'].casefold()]==1
                and (proof:=witness(low,quote.end))
                and not text[quote.end:paragraph_end(text,quote.end)].strip()):
            assign(quote,announcement['actor'],tuple(low+n for n in announcement.span('actor')),proof,
                   'shouted' if announcement['verb'] in ('blared','boomed','shouted') else 'called',
                   (low,high))
            continue
        group = GROUP_LEAD.fullmatch(previous)
        tag = GROUP_REPORT.match(text,quote.end)
        if (group and groups[group['group'].casefold()]==1 and tag
                and not GROUP_AMBIGUITY.search(previous) and (proof:=witness(low,tag.end()))):
            actor = 'one of the '+group['group'].casefold()
            mention = tuple(low+n for n in group.span('group'))
            assign(quote,actor,mention,proof,tag['verb'],tag.span())
            if index+1<len(quotes):
                continuation = quotes[index+1]
                if (plain_quote(continuation) and not continuation.depth and continuation not in reports
                        and not text[tag.end():continuation.start].strip()
                        and '\n' not in text[tag.end():continuation.start]
                        and (expanded:=witness(low,continuation.end))):
                    assign(continuation,actor,mention,expanded,tag['verb'],tag.span())
            continue
        greeted = list(GREETER.finditer(previous))
        if (len(greeted)!=1 or not GREETING.match(text,quote.content_start,quote.end-1)
                or OTHER_PERSON.search(previous)):
            continue
        greeter, = greeted
        if greeters[greeter['actor'].casefold()]!=1:
            continue
        suffix = previous[greeter.end():]
        gender = ('She' if greeter['actor'].endswith(('woman','girl'))
                  else 'He' if greeter['actor'].endswith(('man','boy')) else None)
        tail = SAME_GREETER_TAIL.fullmatch(suffix)
        if (not tail or gender and tail['actor'] and tail['actor']!=gender
                or OTHER_VOICE.search(suffix) or not (proof:=witness(low+greeter.start(),quote.end))):
            continue
        actor = greeter['actor'].lower()
        mention = tuple(low+n for n in greeter.span('actor'))
        assign(quote,actor,mention,proof,reporting=(low+greeter.start(),low+greeter.end()))
        if index+2>=len(quotes):
            continue
        question,reply = quotes[index+1:index+3]
        spoken = reports.get(question)
        signal_low,signal_high = previous_paragraph(text,question.start)
        signal = COMMUNICATES.fullmatch(text,signal_low,signal_high)
        addressed = {normalize_name(call['name']).split()[0] for call in
                     NAME_CALL.finditer(text[quote.content_start:quote.end-1])}
        if (spoken and signal and (gender is None or signal['actor']==gender)
                and normalize_name(spoken['actor']).split()[0] in addressed
                and signal_low==paragraph_start(text,quote.end+2)
                and CLARIFICATION.fullmatch(text,question.content_start,question.end-1)
                and reply not in reports and plain_quote(reply) and not reply.depth
                and question.start==paragraph_start(text,question.start)
                and reply.start==paragraph_start(text,reply.start)
                and paragraph_start(text,reply.start)==paragraph_end(text,question.end)+2
                and PERSONAL_REPLY.search(text,reply.content_start,reply.end-1)
                and (expanded:=witness(low+greeter.start(),reply.end))):
            assign(reply,actor,mention,expanded)


def paragraph_end(text,offset):
    end = text.find('\n\n',offset)
    return end if end>=0 else len(text)
