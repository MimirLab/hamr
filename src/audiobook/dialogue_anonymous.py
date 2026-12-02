"""Identify speakers from locally anchored printed descriptions."""

import re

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
