"""Printed names and reporting clauses for live comments and calls."""

import re
from itertools import pairwise

from .core import digest
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name


NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{1,2}}'
RADIO_LEAD = re.compile(
    rf'(?P<name>{NAME}) (?:was )?(?:shouted|shouting|spoke|speaking|called|calling)'
    r' into (?:his|her|their|the|a) (?:transmission crystal|speaking crystal|radio|handset|communicator)[—–][ \t]*')
RADIO_REPORTED_HANDOFF = re.compile(
    rf'[ \t]*\n\n[ \t]*(?:In|At|From) (?:the )?{NAME}[’\x27]s (?:booth|station|channel)[—–][ \t]*'
    r'(?P<first>["“][^"“”\r\n]{3,150}[,!?]["”])'
    rf'(?P<tag>[ \t]+(?:said|reported) (?P<role>a (?:{PERSON_TOKEN} ){{1,4}}(?:Scout|Lookout|Observer)),'
    r'[ \t]+(?:all )?(?:frantic|breathless|alarmed|excited)\.[ \t]+)'
    r'(?P<last>["“][^"“”\r\n]{3,225}[.!?]["”])[ \t]*(?=\n\n|$)')
FEED = re.compile(r'(?:A|Another) voice (?:cut|broke) into the (?:feed|broadcast)[—–][ \t]*')
SELF = re.compile(
    rf'(?P<name>(?:Field Reporter|Correspondent|Reporter) {PERSON_TOKEN}(?: {PERSON_TOKEN})?) '
    r'here[—–,][ \t]*')
DAIS = re.compile(
    r'\b[Aa]n? (?:[A-Za-z-]+ ){0,3}(?P<role>woman|man) on (?:a|the) (?:dais|stage|platform|podium)'
    r' was (?:speaking|lecturing)(?:,[ \t]+[^.!?]{1,55})?\.[ \t]*$')
BANNER = re.compile(
    rf'A banner above (?P<person>her|him) read [‘\x27](?:Lecture|Talk|Seminar) on [^’\x27"“”\n]{{3,90}},[ \t]+'
    rf'by (?:(?:World |National |City )?Rank #\d+,[ \t]+)?(?P<name>{NAME})\.[’\x27][ \t]*')
CREATURE_IDENTIFICATION = re.compile(
    rf'["“](?:It(?:[—–]it)? (?:says|reads),[ \t]+)?(?P<name>{PERSON_TOKEN}) the '
    rf'(?P<kind>{PERSON_TOKEN})[—–]classification[—–](?P<classification>{PERSON_TOKEN})'
    r'(?: [A-Z][a-z-]+){0,2}(?=[.!?])')
CREATURE_SPEAKS = re.compile(r'(?:Then )?[Tt]he (?P<kind>[a-z-]+) opened its mouth\.',re.I)
CREATURE_LAUGHS = re.compile(
    r'The (?P<kind>[a-z-]+) laughed\.(?:[ \t]+It [^"“”\r\n.!?]{4,80}\.)?',re.I)
CREATURE_EXPRESSION = re.compile(r'It (?:smiled|grinned)(?: [a-z]+ly)?\.[ \t]+')
ARENA_CROWD_ADDRESS = re.compile(r'(?:Good evening,[ \t]+)?ladies and gentlemen[.!]', re.I)
ARENA_PRESENTER = re.compile(
    r'(?:It was|There stood|There was) (?P<actor>an? (?:[a-z-]+ ){0,3}?'
    r'(?:(?P<appearance>[a-z]+-haired|masked|hooded) )?(?P<person>man|woman|person)) '
    r'(?:(?:standing|stood) )?in the (?:middle|cent(?:er|re)) of the (?:arena|ring)\.'
    r'(?:[ \t]+(?:He|She|His|Her) [^.!?"“”\r\n]{1,100}\.){0,3}[ \t]*', re.I)
ARENA_OPENING = re.compile(
    r"(?:It[’\x27]s time|Welcome)\b[^\r\n]{0,100}\b(?:fight|bout|match|duel)\b"
    r"[^\r\n]{0,85}\bare you ready[?!]+", re.I)
ARENA_FIRST_CORNER = re.compile(
    r'(?:The (?:fighters|contestants) are entering the (?:ring|arena)[.…][ \t]+)?'
    r'first[,.…][ \t]+in the (?P<corner>blue|red) corner\b', re.I)
ARENA_SECOND_CORNER = re.compile(
    r'(?:And )?second[,.…][ \t]+in the (?P<corner>blue|red) corner\b', re.I)
ARENA_READY_CALL = re.compile(r'(?:Fighters|Contestants),[ \t]+are you ready\?', re.I)
ARENA_READY_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she) (?P<verb>called|asked)(?: out)?[.!][ \t]*(?=\n\n|\Z)', re.I)
ARENA_PRESENTER_LEAVES = re.compile(
    r'\bThe announcer (?:stepped|walked|backed) (?:out|away)\b[^.!?"“”\r\n]{0,160}\.[ \t]*\Z', re.I)
ARENA_PRESENTER_HANDOFF = re.compile(
    r'\b(?:(?:another|a (?:new|different|second)|the (?:other|new|second)) '
    r'(?:announcer|presenter|commentator|referee)|(?:announcer|presenter) (?:was replaced|handed over))\b', re.I)
ARENA_PARAGRAPH_END = re.compile(r'[ \t]*(?=\n\n|\Z)')
CAPITAL_SPEECH = re.compile(r"[A-Z][A-Z0-9'’—–,;: .!?-]{7,420}[.!?]")
BID_CALLER = rf'(?P<verb>roared|called|announced) (?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})\.[ \t]+'
REPEATED_BID_CALL = (
    r'(?P<quote>Would anyone like to (?:match|raise|beat) (?:it|that)\?[ \t]+'
    r'I[’\x27]m hearing (?P<bid>[0-9][0-9,]*)(?P<pause>[—–])(?P=bid),? from [Bb]ooth [0-9]+!)'
    r'(?=”[ \t]*(?:\n\n|\Z))')
AUCTION_BID_CONTINUATION = re.compile(rf'[ \t]+{BID_CALLER}{REPEATED_BID_CALL}')
WITNESSED_BID_CALL = re.compile(rf'(?<=”)[ \t]+{BID_CALLER}“?{REPEATED_BID_CALL}')
INVERTED_WEAPON_REPORT = re.compile(
    r'[ \t]+(?P<verb>laughed|cried|shouted) the (?P<weapon>[a-z]+)-(?:wielder|bearer)\.'
    r'[ \t]+(?:He|She|They) (?:was|were|had|looked)\b')
CHAMPION_ATTACK = re.compile(
    rf'\b(?:as|while) (?P<name>{PERSON_TOKEN}) (?:stabbed|slashed|thrust|struck|swung)\b[^"“”\r\n]{{0,85}}\.')
DEFEATED_CHALLENGER = re.compile(
    rf'Challenger: (?P<loser>{NAME}), (?:World |National |City )?Rank #\d+, has been defeated!')
CHAMPION_APPLAUSE = re.compile(
    rf'The challenger [^"“”\r\n]{{12,110}}(?:left|ducked out of|walked out of) the (?:ring|arena)\.'
    rf'[ \t]+The crowd [^"“”\r\n.!?]{{3,60}}(?:applause|cheers)\.'
    rf'[ \t]+(?P<name>{PERSON_TOKEN}) (?:soaked in it|took it in|bowed)\b[^"“”\r\n]{{0,75}}\.')
SPEAKER_VOICE_PICKUP = re.compile(r'[ \t]+(?P<report>he|she) said\.[ \t]+'
                                  r'(?:He|She) had a [a-z ,]{3,45} voice\.[ \t]+')
THANKS = re.compile(r'(?i:Thank you|Thanks)(?:[,.!][ \t]*| everyone[,.!][ \t]*)')
PRONOUN_OUTCRY = re.compile(r'[ \t]+(?P<actor>he|she) (?P<verb>cried|cried out|shouted|exclaimed)\.')
ECHOED_REMARK = re.compile(
    rf'(?:"…|“…)\s*(?P<words>[^"“”\r\n]{{18,145}})[.!?]["”]'
    rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) '
    r'(?:harrumphed|muttered|said|grumbled)\.')
ECHO_PERSPECTIVE = {'he':'i','she':'i','his':'my','her':'my','took':'take','got':'get','won':'win',
                    'held':'hold','could':'can','was':'am','would':'will'}
DISCUSSION_LEAD = re.compile(
    r'(?P<subject>He|She) (?:pursed|pressed) (?P<possessive>his|her) lips(?: together)?\.[ \t]+')
SUBJECT_POSSESSIVES = {'he': 'his', 'she': 'her'}
RESUMED_DISCUSSION = re.compile(
    r'(?P<opening>"I was thinking [^"“”\r\n]{35,310}\.)[ \t]*\n\n'
    rf'(?P<listener>{PERSON_TOKEN}) nodded(?: again)?\.[ \t]+(?:He|She) liked that\.[ \t]+'
    rf'(?P<speaker>{PERSON_TOKEN}) kept (?:rambling|talking|explaining|speaking)\b'
    r'[^"“”\r\n.!?]{10,190}\bas (?P<speaking_subject>she|he) spoke\.[^"“”\r\n]{0,170}\n\n'
    r'(?P<first>“[^"“”\r\n]{15,310}[.!?…]”)[ \t]*\n\n'
    r'(?P<second>“[^"“”\r\n]{15,310}[.!?…]”)[ \t]+(?P<pronoun>She|He) '
    r'(?:frowned|winced|shrugged) at that\.[ \t]*\n\n'
    rf'(?P<answer>“[^"“”\r\n]{{10,175}}[.!?]”)[ \t]+said (?P=listener)\.')
RESPONDENT_SIGH = re.compile(
    r'[^"“”\r\n]{10,350}\n\n(?:Gingerly )?(?:[Hh]e|[Ss]he) (?:lay|laid|rested) '
    r'(?:his|her) head (?:back )?down on (?P<lap>her|his) lap\.[ \t]*\n\n'
    rf'(?P<sigh>“Oh (?P<name>{PERSON_TOKEN}),”)[ \t]+(?P<subject>she|he) sighed\.')
NAMED_VOICE_QUALITY = re.compile(
    rf'[ \t]+(?P<verb>screamed|shouted|yelled) (?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}),'
    r'[ \t]+(?:his |her )?voice (?:hoarse|ragged|cracking|unsteady)\.[ \t]*')
COMMENTARY_HEADSHAKE = re.compile(r'[ \t]*\n\n(?P<subject>He|She) shook (?P<head>his|her) head\.[ \t]*')
COMMENTARY_CRACK = re.compile(r'[ \t]*\n\n(?P<possessive>His|Her) voice cracked as (?P<subject>he|she) '
                              r'(?:yelled|shouted|cried)\.[ \t]*')
REPORTING_RESUMPTION = re.compile(rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) went on\.[ \t]*')
RESUMPTION_UNCERTAINTY = re.compile(r'[ \t]+(?P<subject>He|She) shook (?P<head>his|her) head\.[ \t]*')
SPOKEN_UNCERTAINTY = re.compile(r"I(?: don[’\x27]t know|[’\x27]m not sure)\.")
POSTPOSED_DELIVERY = re.compile(
    rf'[ \t]+(?P<verb>breathed|choked|roared|yelped) (?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})\.')
POSTPOSED_AGREEMENT = re.compile(
    rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?P<verb>agreed)\.')
SWAYING_MOUNT = re.compile(
    r'[ \t]+The force of (?:its|the) (?:bellow|roar|cry) knocked (?:her|his) mount (?:askew|sideways); '
    r'(?:she|he) had to struggle to stay upright\.[ \t]*')
DISBELIEVING_RESTART = re.compile(r'[ \t]+Then[—–][ \t]*')
DISBELIEVING_QUESTION = re.compile(r'(?:what|how) (?:is|are|did|could|can)\b',re.I)

CAPITAL_CONVERSATION = re.compile(r'^(?:SO|GREETINGS|HELLO)\b|\b(?:I|ME|MY|WE|OUR|YOU|YOUR)\b')


def paragraph_start(text, offset):
    boundary = text.rfind('\n\n',0,offset)
    return boundary+2 if boundary>=0 else 0


def arena_ready_call(text, quote):
    start = paragraph_start(text, quote.start)
    if (start < 2 or quote.start != start
            or not ARENA_READY_CALL.fullmatch(text, quote.content_start, quote.end - 1)
            or not (tag := ARENA_READY_TAG.match(text, quote.end))):
        return None
    prior_end = start - 2
    prior_start = paragraph_start(text, prior_end)
    if ARENA_PRESENTER_LEAVES.search(text[prior_start:prior_end]):
        return tag
    return None


def closed_arena_quote(text, quote):
    # A complete printed turn may mix straight and curly double quotes.
    return (not (quote.continued_at or quote.missing_opening)
            and text[quote.start] in '"“' and text[quote.end - 1] in '"”')


def arena_announcer_reports(text, quotes, reports, witness):
    """Keep one local presenter through a printed bout's introductions and starting call."""
    for index in range(1, len(quotes) - 3):
        address, opening, first, second = quotes[index - 1:index + 3]
        appearance_start = paragraph_start(text, opening.start)
        if (not ARENA_OPENING.fullmatch(text, opening.content_start, opening.end - 1)
                or not (presenter := ARENA_PRESENTER.fullmatch(text, appearance_start, opening.start))
                or address.start != paragraph_start(text, address.start)
                or text[address.end:appearance_start].strip()
                or not ARENA_CROWD_ADDRESS.fullmatch(text, address.content_start, address.end - 1)
                or not (first_corner := ARENA_FIRST_CORNER.match(text, first.content_start, first.end - 1))
                or not (second_corner := ARENA_SECOND_CORNER.match(text, second.content_start, second.end - 1))
                or first_corner['corner'].casefold() == second_corner['corner'].casefold()):
            continue
        if (any(not closed_arena_quote(text, quote) for quote in (address, opening, first, second))
                or any(quote in reports or not ARENA_PARAGRAPH_END.match(text, quote.end)
                       for quote in (address, opening, first, second))
                or any(quote.start != paragraph_start(text, quote.start) for quote in (first, second))):
            continue
        closings = [(quote, tag) for quote in quotes[index + 3:index + 8]
                    if closed_arena_quote(text, quote) and quote.start - address.start <= 4500
                    and (tag := arena_ready_call(text, quote))]
        if len(closings) != 1:
            continue
        ready, tag = closings[0]
        pronoun = tag['actor'].casefold()
        expected = {'man': 'he', 'woman': 'she'}.get(presenter['person'].casefold(), pronoun)
        existing = reports.get(ready)
        if (expected != pronoun or (existing and existing['actor'].casefold() != pronoun)
                or ARENA_PRESENTER_HANDOFF.search(text, opening.end, ready.start)
                or not (proof := witness(address.start, tag.end()))):
            continue
        style = (presenter['appearance'].casefold() + ' ') if presenter['appearance'] else ''
        role = {'actor': f'Unnamed {style}arena announcer', 'surface_actor': presenter['actor'],
                'mention_start': presenter.start('actor'), 'mention_end': presenter.end('actor'),
                'basis': 'verified_cast_report', 'source_scoped_role': True, 'introduction_witness': proof}
        for quote in (address, opening, first, second):
            reports[quote] = {**role, 'quote': quote, 'verb': 'said',
                              'reporting_start': quote.end, 'reporting_end': quote.end}
        reports[ready] = {**role, 'quote': ready, 'verb': tag['verb'].casefold(),
                          'reporting_start': tag.start(), 'reporting_end': tag.end()}


def closes_postposed_delivery(text,opening,closing):
    """Confirm a mixed double close with a named speech tag and a fresh quote."""
    if opening!=paragraph_start(text,opening) or '\n' in text[opening:closing]:
        return False
    report = POSTPOSED_DELIVERY.match(text,closing+1)
    return bool(report and person_name(report['actor'])
                and re.match(r'[ \t]+["“](?=\S)',text[report.end():report.end()+12]))


def resumed_discussion(text,opening):
    lead = DISCUSSION_LEAD.fullmatch(text, paragraph_start(text, opening), opening)
    if not lead or lead['possessive'] != SUBJECT_POSSESSIVES[lead['subject'].casefold()]:
        return None
    discussion = RESUMED_DISCUSSION.match(text, opening)
    if (discussion and person_name(discussion['listener']) and person_name(discussion['speaker'])
            and normalize_name(discussion['listener']) != normalize_name(discussion['speaker'])
            and lead['subject'] == discussion['pronoun']
            and lead['subject'].casefold() == discussion['speaking_subject']):
        return discussion
    return None


def bid_readback_pauses(block, occupied):
    """Project only a witnessed repeated bid's separator into its spoken reading."""
    readings = []
    for match in WITNESSED_BID_CALL.finditer(block.source):
        if not person_name(match['actor']):
            continue
        start, end = match.span('pause')
        if any(span['source_start'] < end and start < span['source_end'] for span in occupied):
            continue
        readings.append({'kind': 'layout_reading', 'source_start': start, 'source_end': end,
                         'source': match['pause'], 'reading': ', ', 'origin': 'Repeated bid call'})
    return readings


def repaired_public_speech(text,quotes,observations,witness,*,discussion_restarts=False,postposed_delivery=False):
    """Corroborate recovered turns with a named bid caller or a named contestant."""
    reports = {row['quote']:row for row in observations}
    outer = [quote for quote in quotes if not quote.depth]

    def assign(quote,name,mention,tag,verb,proof,pronouns=()):
        prior = reports.get(quote)
        if prior and normalize_name(prior['actor']) not in (normalize_name(name),*pronouns):
            return
        if not prior or prior['actor'].casefold() in pronouns:
            reports[quote] = {'actor':name,'verb':verb,'basis':'verified_cast_report','quote':quote,
                              'mention_start':mention[0],'mention_end':mention[1],
                              'reporting_start':tag[0],'reporting_end':tag[1],
                              'introduction_witness':proof}

    for first,last in pairwise(outer):
        if (last.missing_opening and not first.continued_at
                and (bid:=AUCTION_BID_CONTINUATION.match(text,first.end))
                and bid.span('quote')==(last.start,last.end-1)
                and (name:=person_name(bid['actor']))
                and (first not in reports or normalize_name(reports[first]['actor'])==normalize_name(name))
                and len(proof:=witness(first.start,last.end))==1):
            assign(first,name,bid.span('actor'),(bid.start('verb'),last.start),bid['verb'],proof)
            assign(last,name,bid.span('actor'),(last.end,last.end),bid['verb'],proof)

    for first,thanks,last in zip(outer,outer[1:],outer[2:]):
        if (not first.mixed_delimiters or first.continued_at or first.start!=paragraph_start(text,first.start)
                or not (weapon:=INVERTED_WEAPON_REPORT.match(text,first.end))
                or thanks.start!=paragraph_start(text,thanks.start)
                or not THANKS.fullmatch(text,thanks.start+1,thanks.end-1)
                or not THANKS.match(text,last.start+1,last.end-1)
                or not (voice:=SPEAKER_VOICE_PICKUP.fullmatch(text,thanks.end,last.start))):
            continue
        paragraph = text[paragraph_start(text,thanks.start-2):thanks.start-2]
        if not (crowd:=CHAMPION_APPLAUSE.fullmatch(paragraph)):
            continue
        last_challenger = paragraph_start(text,first.start-2)
        if not (defeat:=DEFEATED_CHALLENGER.fullmatch(text,last_challenger,first.start-2)):
            continue
        preceding = paragraph_start(text,last_challenger-2)
        start = paragraph_start(text,max(0,preceding-2))
        attack = CHAMPION_ATTACK.search(text,start,last_challenger)
        if (not attack or crowd['name']!=attack['name'] or attack['name'] in defeat['loser'].split()
                or last_challenger-start>450 or any(mark in text[start:last_challenger] for mark in '"“”')
                or not re.search(rf'\b{re.escape(weapon["weapon"])}\b',text[start:attack.start()],re.I)
                or not (name:=person_name(attack['name'])) or not (proof:=witness(start,last.end))):
            continue
        assign(first,name,attack.span('name'),(weapon.start('verb'),text.index('.',weapon.start('verb'))+1),
               weapon['verb'],proof)
        assign(thanks,name,attack.span('name'),(voice.start('report'),text.index('.',voice.start('report'))+1),
               'said',proof,('he','she'))
        assign(last,name,attack.span('name'),(last.end,last.end),'said',proof)
    if discussion_restarts:
        by_span = {(quote.start,quote.end):quote for quote in outer}
        for first,middle,last in zip(outer,outer[1:],outer[2:]):
            if first.continued_at or middle.continued_at or last.continued_at:
                continue
            resume = REPORTING_RESUMPTION.fullmatch(text,first.end,middle.start)
            if (resume and (name:=person_name(resume['actor'])) and text[first.end-2]=='?'
                    and (shake:=RESUMPTION_UNCERTAINTY.fullmatch(text,middle.end,last.start))
                    and shake['head']==SUBJECT_POSSESSIVES[shake['subject'].casefold()]
                    and SPOKEN_UNCERTAINTY.fullmatch(text,last.start+1,last.end-1)
                    and len(proof:=witness(first.start,last.end))==1):
                pronoun = shake['subject'].casefold()
                for turn in first,middle,last:
                    tag = (resume.start('actor'),middle.start) if turn==first else (turn.end,turn.end)
                    assign(turn,name,resume.span('actor'),tag,'went on',proof,(pronoun,))
            voice = NAMED_VOICE_QUALITY.fullmatch(text,first.end,middle.start)
            if (voice and (name:=person_name(voice['actor'])) and text[first.end-2]==','
                    and person_name(text[first.start+1:first.end-2])
                    and text[middle.end-2]=='!'
                    and (shake:=COMMENTARY_HEADSHAKE.fullmatch(text,middle.end,last.start))):
                subject = shake['subject'].casefold()
                after = next((q for q in outer if q.start>=last.end),None)
                if (not after or not (crack:=COMMENTARY_CRACK.fullmatch(text,last.end,after.start))
                        or shake['head']!=SUBJECT_POSSESSIVES[subject]
                        or crack['subject']!=subject or crack['possessive'].casefold()!=SUBJECT_POSSESSIVES[subject]
                        or text[after.end-2]!='!' or last.end-last.start<100
                        or not (proof:=witness(first.start,after.end)) or len(proof)!=3):
                    continue
                for turn in first,middle,last,after:
                    tag = (voice.start('verb'),middle.start) if turn==first else (turn.end,turn.end)
                    assign(turn,name,voice.span('actor'),tag,voice['verb'],proof,(subject.casefold(),))
        for quote in outer:
            if (not quote.mixed_delimiters or not (discussion:=resumed_discussion(text,quote.start))
                    or quote.end!=discussion.end('opening')):
                continue
            turns = [by_span.get(discussion.span(key)) for key in ('first','second','answer')]
            if any(turn is None for turn in turns) or len(proof:=witness(quote.start,discussion.end()))!=5:
                continue
            first,second,answer = turns
            name = discussion['speaker']
            subject = discussion['pronoun'].casefold()
            for turn in quote,first,second:
                assign(turn,name,discussion.span('speaker'),(turn.end,turn.end),'continued',proof,(subject,))
            if ((sigh:=RESPONDENT_SIGH.match(text,discussion.end()))
                    and sigh['subject']==subject and sigh['lap']==SUBJECT_POSSESSIVES[subject]
                    and sigh['name']==discussion['listener']
                    and (reaction:=by_span.get(sigh.span('sigh'))) and (support:=witness(quote.start,sigh.end()))):
                assign(reaction,name,discussion.span('speaker'),(reaction.end,sigh.end()),'sighed',support,(subject,))
    if postposed_delivery:
        for index,quote in enumerate(outer):
            mark = text[quote.end-2]
            if (quote.continued_at or quote.missing_opening or mark not in ',!?'
                    or quote.start!=paragraph_start(text,quote.start)):
                continue
            delivery = POSTPOSED_DELIVERY.match(text,quote.end)
            if not delivery and mark==',':
                delivery = POSTPOSED_AGREEMENT.match(text,quote.end)
            if not delivery or not (name:=person_name(delivery['actor'])):
                continue
            stop = text.find('\n\n',delivery.end())
            stop = len(text) if stop<0 else stop
            next_quote = outer[index+1] if index+1<len(outer) else None
            last = quote
            if (next_quote and not next_quote.continued_at and not next_quote.missing_opening
                    and next_quote.end<=stop and not text[next_quote.end:stop].strip()):
                gap = text[delivery.end():next_quote.start]
                if (not gap.strip() or delivery['verb']=='yelped' and SWAYING_MOUNT.fullmatch(gap)
                        or delivery['verb']=='agreed' and DISBELIEVING_RESTART.fullmatch(gap)
                        and DISBELIEVING_QUESTION.match(text,next_quote.content_start,next_quote.end-1)
                        and text[next_quote.end-2] in '!?'):
                    last = next_quote
            if last==quote and text[delivery.end():stop].lstrip().startswith((',', ';')):
                continue
            if len(proof:=witness(quote.start,max(delivery.end(),last.end)))!=1:
                continue
            mention = delivery.span('actor')
            assign(quote,name,mention,delivery.span(),delivery['verb'],proof)
            if last!=quote:
                assign(last,name,mention,(last.end,last.end),delivery['verb'],proof)
    return sorted(reports.values(),key=lambda row:row['quote'].start)


def echoed_outcry_report(text,quotes,observations,witness,following):
    """Link a pronoun outcry to its speaker's near-verbatim remark after a divider."""
    from .dialogue_context import protected_ownership

    if not quotes:
        return
    visible = following.source
    echo = ECHOED_REMARK.fullmatch(visible)
    next_part = {'block':following.id,'start':0,'end':len(visible)}
    if not echo or not (name:=person_name(echo['actor'])) or protected_ownership(following,next_part):
        return
    quote = quotes[-1]
    if (quote.depth or quote.continued_at or quote.mixed_delimiters or quote.missing_opening
            or '\n' in text[quote.start:] or not (report:=PRONOUN_OUTCRY.match(text,quote.end))):
        return
    raw = re.findall(r"[a-z]+(?:['’][a-z]+)?",text[report.end():].casefold())
    words = re.findall(r"[a-z]+(?:['’][a-z]+)?",echo['words'].casefold())
    tail = raw[-len(words):]
    actor = report['actor']
    possessive = 'his' if actor=='he' else 'her'
    other = {'she','her'} if actor=='he' else {'he','his'}
    if (len(words)<8 or not {'i','my'}<=set(words) or not {actor,possessive}<=set(tail)
            or other.intersection(tail)
            or [ECHO_PERSPECTIVE.get(word,word) for word in tail]!=words
            or not (proof:=witness(quote.start,len(text)))):
        return
    name_match = re.compile(rf'\b{re.escape(name)}(?: {PERSON_TOKEN}){{0,2}}(?=[.!?])')
    local_name = next((match for match in reversed(tuple(name_match.finditer(text,max(0,quote.start-1400),quote.start)))
                       if not any(q.start<=match.start()<q.end for q in quotes)),None)
    if not local_name or not (context:=witness(local_name.start(),local_name.end())):
        return
    prior = next((row for row in observations if row['quote']==quote),None)
    if prior and prior['actor'].casefold()!=report['actor']:
        return
    if prior:
        observations.remove(prior)
    observations.append({'actor':name,'verb':report['verb'],'basis':'verified_cast_report','quote':quote,
                         'mention_start':local_name.start(),'mention_end':local_name.start()+len(name),
                         'reporting_start':quote.end+1,'reporting_end':report.end(),
                         'introduction_witness':[*context,*proof,{**next_part,
                             'visible_sha256':digest(visible.encode())}]})


def radio_paragraph(text, start):
    lead = RADIO_LEAD.fullmatch(text,paragraph_start(text,start),start)
    if lead and person_name(lead['name']):
        return lead


def radio_handoff(text, start, end):
    """Match a named transmission followed by a separate, fully reported exchange."""
    if (text[start] in '"“' and text[end-2] in '.!?' and text[end-1] in '"“”'
            and '\n' not in text[start:end] and radio_paragraph(text,start)):
        return RADIO_REPORTED_HANDOFF.match(text,end)


def printed_speaker(text, quote):
    start = paragraph_start(text,quote.start)
    if radio := radio_paragraph(text,quote.start):
        return radio.start(),radio.span('name')
    if FEED.fullmatch(text,start,quote.start) and (identity:=SELF.match(text,quote.start+1,quote.end-1)):
        return start,identity.span('name')
    for banner in BANNER.finditer(text,start,quote.start):
        if banner.end()!=quote.start:
            continue
        speech = DAIS.search(text,start,banner.start())
        if speech and banner['person']==('her' if speech['role']=='woman' else 'him'):
            return speech.start(),banner.span('name')


def live_speech_reports(text, quotes, reports, witness):
    by_start = {quote.start:quote for quote in quotes}
    for quote in quotes:
        if quote.depth or quote.continued_at or quote.missing_opening or text[quote.start] not in '"“':
            continue
        evidence = printed_speaker(text,quote)
        if not evidence:
            continue
        start,(left,right) = evidence
        name = person_name(text[left:right])
        if not name:
            continue
        existing = reports.get(quote)
        if existing and normalize_name(existing['actor'])!=normalize_name(name):
            continue
        if not existing and len(proof:=witness(start,quote.end))==1:
            reports[quote] = {'actor':name,'verb':'said','basis':'verified_cast_report','quote':quote,
                              'mention_start':left,'mention_end':right,'reporting_start':quote.end,
                              'reporting_end':quote.end,'introduction_witness':proof}
        follow = radio_handoff(text,quote.start,quote.end)
        if not follow:
            continue
        first,last = (by_start.get(follow.start(part)) for part in ('first','last'))
        if (not first or not last or first.end!=follow.end('first') or last.end!=follow.end('last')
                or any((known:=reports.get(turn)) and normalize_name(known['actor'])!=normalize_name(follow['role'])
                       for turn in (first,last))):
            continue
        proof = witness(start,last.end)
        if len(proof)!=2:
            continue
        anchor = {'actor':follow['role'],'verb':'said','basis':'verified_cast_report','source_scoped_role':True,
                  'mention_start':follow.start('role'),'mention_end':follow.end('role'),'introduction_witness':proof}
        reports[first] = {**anchor,'quote':first,'reporting_start':first.end,'reporting_end':last.start}
        reports[last] = {**anchor,'quote':last,'reporting_start':last.end,'reporting_end':last.end}


CREATURE_SPEECH_IDENTITY = 'named_creature_speech'


def named_creature_speech(document,scenes,fragments):
    """Find capitalized speech after a creature is named and visibly starts speaking."""
    from .cast_displays import GAME_CUE
    from .dialogue_context import protected_ownership

    blocks = document.blocks
    occupied = {p['block'] for q in fragments for p in q['parts']}

    def body(block):
        return (block.role=='body' and not block.issue and not protected_ownership(
            block,{'start':0,'end':len(block.source)}))

    def speech(block,start=0):
        text = block.source[start:]
        return (block.id not in occupied and body(block) and CAPITAL_SPEECH.fullmatch(text)
                and len(text.split())>=3 and CAPITAL_CONVERSATION.search(text) and not GAME_CUE.match(text))

    def source(block,start=0):
        return {'block':block.id,'start':start,'end':len(block.source)}

    def witness(parts):
        return [{**source(block,start),'visible_sha256':digest(block.source[start:].encode())}
                for block,start in parts]

    for index,header in enumerate(blocks):
        if header.id not in occupied or not body(header) or not (named:=CREATURE_IDENTIFICATION.match(header.source)):
            continue
        name = person_name(named['name'])
        kind = named['kind'].casefold()
        scene = scenes[header.id]
        if not name:
            continue
        opening = next((i for i in range(index+1,min(index+4,len(blocks)-1))
                        if (opens:=CREATURE_SPEAKS.fullmatch(blocks[i].source))
                        and opens['kind'].casefold()==kind and body(blocks[i]) and speech(blocks[i+1])
                        and all(scenes[block.id]==scene for block in blocks[index:i+2])),None)
        if opening is None:
            continue
        head = [(header,0),(blocks[opening],0),(blocks[opening+1],0)]
        yield scene,name,[source(blocks[opening+1])],witness(head)

        return_terms = {kind,named['classification'].casefold()}
        named_creature = re.compile(rf'\bthe {re.escape(kind)}\b',re.I)
        for pos in range(opening+3,min(opening+31,len(blocks)-1)):
            laugh,first,last = blocks[pos-1:pos+2]
            if any(scenes[block.id]!=scene for block in (laugh,first,last)):
                break
            if CREATURE_IDENTIFICATION.match(first.source):
                break
            if (not (cue:=CREATURE_LAUGHS.fullmatch(laugh.source)) or cue['kind'].casefold() not in return_terms
                    or not body(laugh) or blocks[pos-2].id not in occupied or not speech(first)
                    or not (beat:=CREATURE_EXPRESSION.match(last.source)) or not speech(last,beat.end())):
                continue
            recent = next((block for block in reversed(blocks[max(opening+2,pos-9):pos-2])
                           if block.id not in occupied and body(block) and named_creature.search(block.source)),None)
            if recent is None:
                continue
            facts = witness([*head,(recent,0),(laugh,0),(first,0),(last,0)])
            yield scene,name,[source(first)],facts
            yield scene,name,[source(last,beat.end())],facts
            break


OFFICE = r'(?i:captain|commander|lieutenant|colonel|general|sergeant|chief|director)'
OFFICER_NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN})?'
OFFICE_INTRODUCTION = re.compile(
    rf'\b(?:its|his|her|their|the) (?P<office>{OFFICE})[—–](?P<name>{OFFICER_NAME}),(?=[ \t])')
OFFICE_ACKNOWLEDGMENT = r'(?i:(?:[yn]-)?(?:yes|no)|aye|understood|of course)'
OFFICE_REPLY = re.compile(rf'{OFFICE_ACKNOWLEDGMENT}(?:,?[ \t]+(?i:sir|ma[’\x27]am))?[.!?]')
OFFICE_BEAT = r'(?i:nodded|saluted|snapped to attention|came to attention|stood at attention)'
OFFICE_REACTION = re.compile(rf'(?i:the) (?P<office>{OFFICE}) {OFFICE_BEAT}[—–:][ \t]*')
OFFICE_LISTENER = re.compile(
    rf'["”] (?:the )?{OFFICER_NAME} (?:told|asked|said to) the (?P<office>{OFFICE}), '
    rf'who {OFFICE_BEAT}\.[ \t]*')
NAMED_OFFICE_LISTENER = re.compile(
    rf'["”] (?:the )?{OFFICER_NAME}(?:[ \t]+{PERSON_TOKEN})? '
    rf'(?:told|asked|said to|rumbled to|called to|spoke to) '
    rf'(?P<office>{OFFICE}) (?P<name>{OFFICER_NAME})\.'
    r'(?:[ \t]+["“][^"“”\n]+["”])?[ \t]*')


def named_office_address(text, reply_start):
    """Bind an action beat to the officeholder addressed in the preceding paragraph."""
    start = paragraph_start(text,reply_start)
    beat = OFFICE_REACTION.fullmatch(text,start,reply_start)
    if not beat or not start:
        return None
    previous = paragraph_start(text,start-2)
    address = NAMED_OFFICE_LISTENER.search(text,previous,start-2)
    if (address and address.end()==start-2 and person_name(address['name'])
            and normalize_name(address['office'])==normalize_name(beat['office'])):
        return address
    return None


def unclosed_office_reply(text, start):
    """Recover a terminal acknowledgment only with an adjacent named addressee and reply beat."""
    stop = text.find('\n',start)
    if stop<0:
        stop = len(text)
    end = start + len(text[start:stop].rstrip(' \t'))
    if OFFICE_REPLY.fullmatch(text,start+1,end) and named_office_address(text,start):
        return end
    return None


def office_reply_reports(text, quotes, reports, witness):
    """Link an officeholder's immediate reply to printed identity evidence in the same scene."""
    for quote in quotes:
        if quote in reports or quote.continued_at or quote.missing_opening or text[quote.start] not in '"“':
            continue
        end = quote.end
        if text[end-1] in '"”':
            end -= 1
        if not OFFICE_REPLY.fullmatch(text,quote.start+1,end):
            continue
        identity = named_office_address(text,quote.start)
        if identity:
            proof = witness(identity.start(),quote.end)
            if len(proof)!=2:
                continue
        else:
            start = paragraph_start(text,quote.start)
            listener = OFFICE_LISTENER.search(text,start,quote.start)
            if not listener or listener.end()!=quote.start:
                continue
            office = normalize_name(listener['office'])
            identities = {normalize_name(match['name']):match for match in OFFICE_INTRODUCTION.finditer(
                text,max(0,start-1800),start)
                if (normalize_name(match['office'])==office and person_name(match['name'])
                    and not any(other.start<match.end() and match.start()<other.end for other in quotes))}
            if len(identities)!=1:
                continue
            identity, = identities.values()
            proof = witness(identity.start(),quote.end)
            if not proof:
                continue
        label = f"{identity['office'].title()} {identity['name']}"
        reports[quote] = {'actor':label,'verb':'replied','basis':'verified_cast_report','quote':quote,
                          'mention_start':identity.start('office'),'mention_end':identity.end('name'),
                          'reporting_start':quote.end,'reporting_end':quote.end,'introduction_witness':proof}
