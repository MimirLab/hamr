"""Recognize a spoken interruption printed between parts of the same thought."""
from bisect import bisect_right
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
ARTICLE_CUTOFF = re.compile(rf'\b(?P<article>the|a|an)\s*{DASH}\s*$')
COMPLETION = re.compile(r'(?P<article>[Tt]he|[Aa]n?)\s+(?P<word>[^\W\d_]+(?:[-’\x27][^\W\d_]+)*)[!?.,]?')
CONTINUING_COMPLEMENT = re.compile(
    rf'{DASH}\s*(?:as\s+far|back\s+to|into|onto|towards?|past|through|from|over|under|until|before|after)\b')
POSTPOSED_MANNER = re.compile(r'\s*(?:with|in)\s+(?:a|an)\s+[a-z][a-z ’\x27-]{0,100}\.\s*')
SPOKEN_BEAT = re.compile(
    r'[ \t]+(?P<subject>(?i:he|she|they))[ \t]+'
    r'(?:said|asked|continued|added|murmured|croaked|stammered|stuttered|whispered)'
    r'(?:[ \t]+[a-z]+ly)?\.[ \t]*')
GESTURE_BEAT = re.compile(
    r'[ \t]+(?P<subject>(?i:he|she|they))[ \t]+'
    r'(?:gestured(?:[ \t]+(?:around|round))?|looked[ \t]+(?:around|round)|'
    r'waved[ \t]+(?:a|one|his|her|their)[ \t]+hand|paused|hesitated)\.[ \t]*')
NAMED_REACTION = re.compile(
    rf'[ \t]+(?P<actor>{NAME})[ \t]+'
    r'(?P<verb>fidgeted|shifted|sighed|hesitated|paused|swallowed)(?:[ \t]+[a-z]+ly)?\.[ \t]*')
TRAILING_REPORT = re.compile(
    rf'[ \t]*\n\n[ \t]*(?P<actor>{NAME})[ \t]+(?P<verb>trailed off)\.')
REACTION_CUTOFF = re.compile(r'(?:—|–|--|…|\.\.\.)[ \t]*$')
REACTION_SPEECH = re.compile(r'(?i:(?:I|we)\b)[^\r\n]+[.!?][ \t]*$')
STARTLED_ONSET = re.compile(
    rf'[ \t]*(?P<actor>{NAME})[ \t]+(?P<verb>choked|sputtered|gasped)\.[ \t]*')
STARTLED_QUESTION = re.compile(r'(?i:what|why|how|where|when|who)\b')
FOLLOWUP_QUESTION = re.compile(r'\?[!]*[ \t]+(?i:what|why|how|where|when|who)\b')
ADDRESSES_LISTENER = re.compile(r'\b(?:you|your|yours|yourself)\b',re.I)
REACTION_CONTINUES = re.compile(
    r"[ \t]+(?:He|She)[ \t]+(?:couldn['’]t (?:seem to )?stop|kept|was still)[ \t]+"
    r"(?:trembling|shaking|shivering|gasping|stammering)\.[ \t]*")
STRAINED_VOICE = frozenset(('croaked','gasped','choked','stammered','gritted out'))
PARAGRAPH_END = re.compile(r'[ \t]*(?=\n\n|\Z)')
APPOSITIVE = r',[ \t]+(?:the|a|an)(?:[ \t]+[a-z]+(?:-[a-z]+)*){1,6},'
SUBORDINATOR = r'(?i:after|although|as|because|before|if|once|since|though|unless|until|when|whenever|where|while|whilst)'
EXCLUDED_WORDS = {'no','not','yes','well','perhaps','maybe','really','was','were','is','are','be','can','could','will','would'}
STARTED_THOUGHT = re.compile(r'(?:I|we)\s+[^.!?]{3,100}',re.I)
REACTION_AFTER_CUTOFF = re.compile(
    r'[ \t]+(?:blinked|frowned|froze|flinched|paused|stilled|looked up|went still|'
    r'tilted (?:his|her|their) head)(?: [a-z]+ly)?\.'
    r'(?:[ \t]+(?:Then|And then) (?:blinked|frowned|froze|flinched|looked up|stilled)\.)?[ \t]*')
NOTICING_QUESTION = re.compile(
    r'(?:wait|hold on|hang on)(?:[ \t]*[,.!?…—–:-]+[ \t]*|[ \t]+)'
    r'(?:who|what|where)\b[^.!?]{2,65}\?',re.I)
FOCUSED_ATTENTION = re.compile(
    r"(?P<subject>he|she|they) (?:(?:was|were|wasn['’]t|weren['’]t) (?:looking|staring|listening)|"
    r"looked|stared|listened|peered|squinted|watched)\b[^.!?]{0,115}[.!?]",re.I)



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


def restates_speaker(text, quote, report, subject=None):
    """An attached pronoun tag can restate an earlier named subject."""
    if report is None:
        return True
    if report['reporting_start']<quote.end:
        return False
    beat = SPOKEN_BEAT.fullmatch(text,quote.end,report['reporting_end'])
    return bool(beat and beat['subject'].casefold()==report['actor'].casefold()
                and subject in (None,beat['subject'].casefold()))


def appositive_speech(text, outer, reports, witness, cues, *, embedded_appositive=False):
    """Follow a named speech onset through attached reporting and a brief gesture."""
    from .cast_quotation_use import witness as prose_witness

    onset = re.compile(
        rf'(?:^|(?<=[.!?])|(?<=\n\n))[ \t]*(?:(?:Then|Finally|Presently)[ \t]+)?'
        rf'(?!{SUBORDINATOR}\b)(?P<actor>{NAME}){APPOSITIVE}[ \t]+'
        rf'(?P<verb>piped up|spoke|{cues})[ \t]*(?:{DASH}|:)[ \t]*$')
    named_description = re.compile(
        r'(?:^|(?<=[.!?])|(?<=\n\n))[ \t]*(?:The|Their|Our|Her|His|Its) [a-z-]+(?: [a-z-]+){0,3},'
        r'[ \t]+(?:a|an) (?:[a-z-]+ ){1,6}(?:named|called) '
        rf'(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})'
        r'(?:[ \t]+(?:in|with|wearing) [a-z][a-z’\x27 -]{0,70})?,[ \t]+'
        r'(?:(?:took (?:one|a) look at (?:him|her|them|me|us)|smiled|nodded|shrugged)'
        r'[ \t]+and[ \t]+)?'
        r'(?P<verb>said|asked|answered|replied|added|called)[ \t]*[, :][ \t]*$')
    lead = previous = subject = None
    for quote in outer:
        before = previous
        previous = quote
        words = text[quote.start+1:quote.end-1].rstrip()
        if not plain_quote(quote) or not re.search(r'\w',words):
            lead = subject = None
            continue
        prefix_start = max(before.end if before else 0,quote.start-220)
        attached = reports.get(quote)
        start = onset.search(text,prefix_start,quote.start)
        if not start and embedded_appositive:
            start = named_description.search(text,prefix_start,quote.start)
        if start and person_name(start['actor']) and restates_speaker(text,quote,attached):
            if proof:=witness(start.start(),quote.end):
                lead = report_from_match(quote,start)
                reports[quote] = {**lead,'introduction_witness':proof}
                subject = None
                continue
        if (lead is None or text[before.start]!=text[quote.start]
                or quote.start-before.end>120 or quote.start-lead['reporting_start']>1200
                or not restates_speaker(text,quote,attached,subject)
                or not words.endswith((',','.','!','?','—','–','…','--'))
                or prose_witness(text,quote.start,quote.end,reported_phrases=True)):
            lead = subject = None
            continue
        spoken = text[before.start+1:before.end-1].rstrip()
        beat = SPOKEN_BEAT.fullmatch(text,before.end,quote.start) if spoken.endswith((',', '?','!','…')) else None
        if not beat and subject and CUTOFF.search(spoken):
            beat = GESTURE_BEAT.fullmatch(text,before.end,quote.start)
        if (not beat or subject not in (None,beat['subject'].casefold())
                or not (proof:=witness(lead['reporting_start'],quote.end))):
            lead = subject = None
            continue
        subject = beat['subject'].casefold()
        reports[quote] = {**lead,'quote':quote,'reporting_start':beat.start('subject'),
                          'reporting_end':len(beat[0].rstrip())+beat.start(),'introduction_witness':proof}


def named_trailing_report(text, outer, reports, witness):
    '''Use the named source report directly after a speaker breaks off.'''
    for lead,last in zip(outer,outer[1:]):
        if (not (plain_quote(lead) and plain_quote(last)) or last in reports
                or text[lead.end-2:lead.end-1]!=','
                or not REACTION_CUTOFF.search(text,last.start+1,last.end-1)
                or not (bridge:=SPOKEN_BEAT.fullmatch(text,lead.end,last.start))
                or not (end:=TRAILING_REPORT.match(text,last.end))):
            continue
        actor = end['actor']
        old = reports.get(lead)
        if (not person_name(actor) or not restates_speaker(text,lead,old,bridge['subject'].casefold())
                or not (proof:=witness(lead.start,end.end()))):
            continue
        for quote in (lead,last):
            report = report_from_match(quote,end)
            reports[quote] = {**report,'introduction_witness':proof}


def named_reaction_speech(text, outer, reports, witness):
    """Attach first-person speech to a named reaction inside an interrupted paragraph."""
    for before,quote in zip(outer,outer[1:]):
        if (quote in reports or not plain_quote(before) or quote.continued_at
                or text[before.start]!=text[quote.start]
                or not REACTION_CUTOFF.search(text,before.start+1,before.end-1)
                or not REACTION_SPEECH.fullmatch(text,quote.start+1,quote.end-1)
                or not PARAGRAPH_END.match(text,quote.end)):
            continue
        if (beat:=NAMED_REACTION.fullmatch(text,before.end,quote.start)) and person_name(beat['actor']):
            if proof:=witness(before.start,quote.end):
                reports[quote] = {**report_from_match(quote,beat),'introduction_witness':proof}


def startled_questions(text, outer, reports, witness):
    """Associate short, consecutive questions with a printed reaction or speech tag."""
    for index,quote in enumerate(outer):
        if quote in reports or quote.continued_at or not PARAGRAPH_END.match(text,quote.end):
            continue
        words = text[quote.start+1:quote.end-1].strip()
        if not (question:=STARTLED_QUESTION.match(words)) or '?' not in words[-2:]:
            continue
        if '\n\n' in words or ADDRESSES_LISTENER.search(words):
            continue
        previous = outer[index-1] if index else None
        before = previous.end if previous else 0
        seam = text.rfind('\n\n',before,quote.start)
        if (beat:=STARTLED_ONSET.fullmatch(text,seam+2 if seam>=0 else before,quote.start)):
            if person_name(beat['actor']) and FOLLOWUP_QUESTION.search(words):
                if proof:=witness(beat.start(),quote.end):
                    reports[quote] = {**report_from_match(quote,beat),'introduction_witness':proof}
            continue
        if not previous or not plain_quote(previous) or text[previous.start]!=text[quote.start]:
            continue
        lead = reports.get(previous)
        if (not named_report(lead) or lead['verb'] not in STRAINED_VOICE
                or not previous.end<=lead['reporting_start']<lead['reporting_end']<=quote.start
                or text[previous.end:lead['reporting_start']].strip(' \t')
                or '\n' in text[previous.end:quote.start]):
            continue
        earlier = text[previous.start+1:previous.end-1].strip()
        if (earlier.rstrip('?!').casefold()!=question[0].casefold()
                or '?' not in earlier[-2:] or not (reaction:=REACTION_CONTINUES.fullmatch(
                    text,lead['reporting_end'],quote.start))):
            continue
        if proof:=witness(previous.start,quote.end):
            reports[quote] = {**lead,'quote':quote,'reporting_end':reaction.end(),
                              'introduction_witness':proof}


def self_interrupted_questions(fragments, roles, blocks, order, block_scenes):
    """Link a broken-off thought to a question answered by its named actor's reaction."""
    from .dialogue_context import compatible, named_roles, narration_index
    from .dialogue_explanations import _body_source, _source_paragraph, _uninterrupted_proof

    for lead,follow in zip(fragments,fragments[1:]):
        scene = lead['scene']
        if any(row.get('missing_opening') or row.get('mixed_delimiters') or row.get('reporting_parts')
               for row in (lead,follow)):
            continue
        first,second = (_source_paragraph((row,),scene,blocks,order,None) for row in (lead,follow))
        if (not first or not second or first.before.strip() or second.before.strip() or second.after.strip()
                or not CUTOFF.search(first.words()) or not STARTED_THOUGHT.fullmatch(first.words())
                or not NOTICING_QUESTION.fullmatch(second.words()) or ADDRESSES_LISTENER.search(second.words())):
            continue
        start = order[first.block.id]
        if order[second.block.id]!=start+1 or start+2>=len(blocks):
            continue
        action = blocks[start+2]
        text = _body_source(action,None)
        if not text or block_scenes.get(action.id)!=scene or not (attention:=FOCUSED_ATTENTION.match(text)):
            continue
        names = named_roles(roles,scene)
        candidates = {owner for begin,end,owner in narration_index(first.after,(),names)
                      if not first.after[:begin].strip() and REACTION_AFTER_CUTOFF.fullmatch(first.after,end)}
        if len(candidates)!=1:
            continue
        owner, = candidates
        if (not compatible(roles[owner],attention['subject'].casefold())
                or any(row['speaker'] not in (None,owner) or owner in row.get('excluded_speakers',())
                       for row in (lead,follow))
                or any(other!=owner for _,_,other in narration_index(text,(),names))):
            continue
        if proof:=_uninterrupted_proof(blocks[start:start+3],None):
            yield (lead,follow),owner,proof


def observe(text, quotes, direct, witness, *, appositive_cues=None, named_reactions=False, startled=False,
            embedded_appositive=False, trailing_reports=False):
    outer = [quote for quote in quotes if not quote.depth]
    reports = {row['quote']:row for row in direct}
    if appositive_cues is not None:
        appositive_speech(text,outer,reports,witness,appositive_cues,embedded_appositive=embedded_appositive)
    if trailing_reports:
        named_trailing_report(text,outer,reports,witness)
    if named_reactions:
        named_reaction_speech(text,outer,reports,witness)
    if startled:
        startled_questions(text,outer,reports,witness)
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


def prior_speech(text, opening, lead, reports):
    """Use the quote that owns the exact attached named reporting clause."""
    start,end = lead['start'],lead['end']
    fragment = lead['fragment']
    if direct:=reports.get(fragment['id']):
        if (fragment['basis']=='explicit_reporting_clause' and named_report(direct)
                and (direct['reporting_end']<=start or end<=direct['reporting_start'])):
            return min(start,direct['reporting_start']),max(end,direct['reporting_end'])
    if opening is None:
        return None
    anchor = opening['fragment']
    report = reports.get(anchor['id'])
    if (fragment['basis']!='contextual_speaker' or fragment['speaker']!=anchor['speaker']
            or anchor['basis']!='explicit_reporting_clause' or not named_report(report)
            or not opening['end']<=report['reporting_start']<report['reporting_end']<=start
            or text[opening['end']:report['reporting_start']].strip()
            or text[report['reporting_end']:start].strip()):
        return None
    candidate = next((row for row in fragment.get('candidates',()) if row['speaker']==anchor['speaker']),{})
    if any(item['kind']=='continued_after_report' and item['turn']==anchor['id']
           for item in candidate.get('evidence',())):
        return opening['start'],end
    return None


def completes_phrase(lead, reply, pickup):
    """A noun supplied by the reply is needed for the resumed phrase."""
    return bool((cutoff:=ARTICLE_CUTOFF.search(lead)) and (phrase:=COMPLETION.fullmatch(reply))
                and cutoff['article']==phrase['article'].casefold()
                and phrase['word'].casefold() not in EXCLUDED_WORDS
                and CONTINUING_COMPLEMENT.match(pickup))


def completed_phrases(scenes, reports, block_order):
    """Find a return to the first voice when the reply supplies its missing object."""
    from .dialogue_exchange import exchange_witnesses

    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for index,(lead,reply,resume,confirmation) in enumerate(zip(quotes,quotes[1:],quotes[2:],quotes[3:])):
            left,middle,pickup,last = (row['fragment'] for row in (lead,reply,resume,confirmation))
            a,b = left['speaker'],middle['speaker']
            if (not a or not b or a==b or b!=last['speaker'] or pickup['speaker'] not in (None,a)
                    or pickup['id'] in reports or not resume['bare']
                    or any(row.get(key) for row in (left,middle,pickup,last)
                           for key in ('narrative_use','shared_dialogue','continued','mixed_delimiters','spoken_form'))
                    or not (text[lead['start']]==text[reply['start']]==text[resume['start']]==text[confirmation['start']])
                    or not completes_phrase(*(text[row['start']+1:row['end']-1] for row in (lead,reply,resume)))):
                continue
            opening = quotes[index-1] if index else None
            match = prior_speech(text,opening,lead,reports)
            if not match or not match[1]<=reply['start'] or text[match[1]:reply['start']].strip():
                continue
            answered,confirmed = (reports.get(fragment['id']) for fragment in (middle,last))
            if (any(fragment['basis']!='explicit_reporting_clause' for fragment in (middle,last))
                    or not named_report(answered) or not named_report(confirmed)
                    or normalize_name(answered['actor'])!=normalize_name(confirmed['actor'])
                    or not reply['end']<=answered['reporting_start']<answered['reporting_end']<=resume['start']
                    or not confirmation['end']<=confirmed['reporting_start']<confirmed['reporting_end']
                    or text[reply['end']:answered['reporting_start']].strip()
                    or text[resume['end']:confirmation['start']].strip()
                    or text[confirmation['end']:confirmed['reporting_start']].strip()):
                continue
            tail = text[answered['reporting_end']:resume['start']]
            if tail.strip() and (text[answered['reporting_end']-1]!=',' or not POSTPOSED_MANNER.fullmatch(tail)):
                continue
            if evidence:=exchange_witnesses(text,locations,offsets,block_order,match[0],confirmed['reporting_end']):
                yield left,middle,pickup,evidence
