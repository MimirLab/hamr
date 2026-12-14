"""Identify narratorial actions printed inside a quotation."""

from bisect import bisect_left, bisect_right
from itertools import pairwise
import re

from .boundaries import sentence_spans
from .core import digest
from .dialogue_context import (HANDOFF, REPORTING_HANDOFF, SUBJECT_CHANGE, addressed_owners, compatible,
                               continues_native_paragraph, named_roles, protected_ownership, vocative)
from .dialogue_identity import KINSHIP_HEADS, PERSON_TOKEN, TITLES, normalize_name, person_name
from .source_passages import adjacent_native_lines


PARENTHESES = re.compile(r'\(([^()]{1,150})\)')
LAUGH_BEFORE_SPEECH = re.compile(
    rf'[ \t]*(?:Then[ \t]+)?(?P<actor>(?:(?:The|the)[ \t]+)?{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
    r'[ \t]+(?:(?:began|started) to (?:laugh|giggle|chuckle)|laughed|giggled|chuckled)'
    r'(?:[ \t]+[a-z]+ly|,[ \t]+to (?:his|her|their|my) surprise)?\.'
    r'(?:[ \t]+(?:Laughter|Giggles|Chuckles)[ \t]+[a-z ,\t–—-]{1,100}\.)?[ \t]*')
NAMED_VOICE = rf'(?P<actor>(?:(?:The|the)[ \t]+)?{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
VOCAL_REACTION = re.compile(
    rf'[ \t]*(?:Then[ \t]+)?{NAMED_VOICE}'
    r'[ \t]+(?:hissed|gasped|groaned|grunted|snarled|cried out)\.[ \t]*')
NAMED_OUTCRY = re.compile(
    rf'[ \t]*(?:Then[ \t]+)?{NAMED_VOICE}[ \t]+(?:screamed|shrieked|yelled|cried out)\.[ \t]*')
SELF_DIRECTED_LOOK = re.compile(
    r'[ \t]*(?P<subject>He|She|They)[ \t]+(?:glared|looked|stared|glanced)[ \t]+at[ \t]+'
    r'(?P<possessive>his|her|their)[ \t]+(?:(?:own|left|right)[ \t]+)?'
    r'(?:forearms?|arms?|hands?|fists?|legs?|feet|shoulders?)\.[ \t]*')
DIRECTED_WATCH_ASIDE = re.compile(
    r'[ \t]+(?P<watcher>He|She|They|he|she|they)[ \t]+'
    r'(?:(?:was|were)[ \t]+(?:eyeing|watching|studying|looking at|glancing at)|(?:eyed|watched|studied|looked at|glanced at))'
    r'[ \t]+(?P<watched>his|her|their)[ \t]+'
    r'(?:(?:left|right|raised|outstretched)[ \t]+)?(?:hands?|wrists?|fists?|feet|grip|stance)'
    r'(?:[ \t]+[a-z]+ly)?\.[ \t]+')
DEMONSTRATION_ASIDE = re.compile(
    r'[ \t]+(?P<subject>[Hh]e|[Ss]he|[Tt]hey)[ \t]+'
    r'(?:(?:flexed|raised|lifted)[ \t]+(?P<possessive>his|her|their)[ \t]+'
    r'(?:[a-z-]+[ \t]+){0,2}(?:muscles|arms?|hands?|fists?)'
    r'(?:[ \t]+and[ \t]+(?:made a face|grinned|grimaced))?|(?:made|pulled) a face)'
    r'\.[ \t]+')
DEMONSTRATION_PICKUP = re.compile(r'["“][A-Z][a-z]{1,18}![ \t]+(?:…|\.\.\.)[ \t]+[a-z]')
REACTION_QUESTION = re.compile(
    r'(?:…|\.\.\.)?[ \t]*(?:what|why|how|where|when|who)\b[^.!?\r\n]{0,45}(?:\?!|!\?)', re.I)
PHYSICAL_FOLLOW_THROUGH = re.compile(
    r"(?P<subject>He|She|They)[ \t]+(?:slapped|swatted|brushed|wiped|grabbed|clutched|pressed|rubbed)\b"
    r"[^.!?\r\n]{1,70}?\b(?P<possessive>his|her|their)[ \t]+"
    r"(?:own[ \t]+)?(?:forearms?|arms?|hands?|legs?|feet|face|head|chest|shoulders?)\b")
POSSESSIVE_REACTION = re.compile(
    rf'[ \t]*{NAMED_VOICE}[\'’]s[ \t]+(?:nostrils|eyes|jaw|mouth|lips|brows|eyebrows|face|expression)'
    r'[ \t]+(?:flared|narrowed|widened|tightened|twitched|hardened|softened)'
    r'(?:[ \t]+[a-z]+ly)?\.[ \t]*')
RECIPIENT_ACTION = re.compile(
    r'(?:turning(?:\s+with\s+(?:a|an)\s+(?:[a-z-]+\s+){1,4}(?:air|expression))?\s+(?:to|towards?)'
    r'|looking\s+(?:at|towards?)|pointing\s+(?:at|to)|calling\s+to|addressing)\s+(?P<target>.+?)'
    r'(?:\s+in\s+(?:a|an)\s+(?:[a-z-]+\s+){1,4}(?:tone|voice))?',re.I)
FAMILY_CALL = re.compile(rf'(?:his|her|their)\s+(?:{KINSHIP_HEADS})s?',re.I)
SPEECH_ANCHOR = re.compile(r'\b(?:I|me|my|we|us|our|you|your|thou|thee|thy)\b',re.I)
AUDIENCE_LOOK = re.compile(
    r"looking\s+(?:round|around)\s+with\s+(?:the|a|an)\s+[a-z -]+(?:['’]s\s+assent)?",re.I)
SPOKEN_COMPLEMENT = re.compile(
    r'(?:is|was|were|are|be|been|being|sounds?|looks?|seems?|makes?|can|could|will|would)\b',re.I)
SPEECH_COMMENT = re.compile(
    r'\(\s*(?P<subject>he|she)\s+(?:(?:might|could|would)\s+)?(?:well\s+)?'
    r'(?:say|said)\s+(?:this|that|so)\s*\)',re.I)
FIXED_GAZE = re.compile(r'fixing\s+(?:his|her|its|their)\s+eyes\s+(?:on|upon)\s+(?P<target>.+)',re.I)
SPEAKER_GESTURE = re.compile(
    r'(?:smiling|nodding|waving\s+(?:his|her|its|the)\s+(?:(?:left|right|other)\s+)?'
    r'(?:hand|paw)(?:\s+(?:round|around))?|'
    r'(?:(?:gently|immediately)\s+)?(?:taking\s+(?:his|her|their)\s+hand|'
    r'drawing\s+(?:his|her|their)\s+arm\s+within\s+(?:his|hers|theirs)))',re.I)
REPORTING_GESTURE = re.compile(
    r'(?:(?:poking|stirring|tending) the (?:fire|coals|embers)|'
    r'(?:shaking|bowing|raising|lowering|inclining|turning) (?:his|her|their) head|'
    r'(?:rubbing|wiping|closing|opening) (?:his|her|their) eyes|'
    r'(?:raising|lifting|lowering|extending) (?:his|her|their) (?:hand|arm))'
    r'(?: [a-z]+ly)?',re.I)
RELATIVE_REPORT_ASIDE = re.compile(
    r'(?:who|whose|(?:to|at|on|towards?|with|of|in) whom)\s+[^,.!?;:"“”«»]+',re.I)
RELATIVE_SPEECH_CUE = re.compile(
    r'\b(?:added|called|continued|declared|murmured|remarked|repeated|retorted|spoke|told|uttered|'
    r'was silent|wondered aloud)\b',re.I)
RELATIVE_DIRECT_REPORT = re.compile(
    r'who\s+(?P<verb>asked|answered|told|said)\s+(?P<to>to\s+)?(?P<recipient>.+)',re.I)
DASH_ASIDE = re.compile(r'[\s\ufeff]*(?P<dash>—|--)(?P<aside>.+?)(?P=dash)[\s\ufeff]*',re.S)
DASH_SPEECH = re.compile(
    r"(?P<name>.+?)(?:\s+(?:said|spoke|continued|went on|replied|asked|answered)(?:\s+[a-z]+ly)?|"
    r"['’]s voice (?:shook|trembled|rose|fell)(?: a little)?|"
    r"\s+(?:examin(?:es|ed)|look(?:s|ed) at|check(?:s|ed)) it as (?:he|she) (?:speaks?|spoke))")
DASH_GESTURE = re.compile(
    r'(?P<name>.+?) (?:nodded|turned|pointed|gestured|jerked (?:his|her|their) head) '
    r'(?:toward(?:s)?|at|to|in the direction of) (?P<target>.+?)(?: and laughed)?')
DASH_SPEAKER_ACTION = re.compile(
    r"(?P<name>.+?) (?:smiled|nodded|laughed|paused(?: (?:a|for a) moment)?|"
    r"(?:shook|hung) (?:his|her|their) head|looked at (?:his|her|their) watch|"
    r"scratched (?:his|her|their) palm)")
DASH_REFERENCE = re.compile(r'\b(?:here|there|this|that|these|those)\b',re.I)
PARENTHETICAL_TAG = re.compile(r'''\s*\((?P<aside>(?:[^()“”‘’'"\[\]]|(?<=\w)[’'](?=\w))+)\)\s*,?\s*''')
PARENTHETICAL_ACTION = re.compile(
    r'(?P<subject>he|she|they)\s+(?P<action>smiled|nodded|paused|'
    r'counted\s+on\s+(?P<possessive>his|her|their)\s+fingers)',re.I)
PARENTHETICAL_EXPLANATION = re.compile(r'(?:that|this)\s+(?:was|is)\s+(?:our|my|the)\s+[^.!?;:]+',re.I)
CLAUSE_PICKUP = re.compile(r'(?:and|or|but|so|which|because|for|yet|nor|that)\b')
DURATION_PICKUP = re.compile(r'(?:for\s+)?(?:about\s+|nearly\s+|almost\s+)?'
                            r'(?P<number>[a-z0-9][a-z0-9\s-]*?)\s+'
                            r'(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?)\b')

REPORT_TITLE = r'(?:[A-Z]\.|(?:'+'|'.join(sorted(title.capitalize() for title in TITLES))+r')\.?)\s+'
REPORT_NAME = rf'(?:{REPORT_TITLE})?{PERSON_TOKEN}(?:\s+{PERSON_TOKEN}){{0,2}}'
INVERTED_SAID_NAME = re.compile(rf'[ \t]*said (?P<name>{REPORT_NAME})\.[ \t]*')
NAMED_NOD = re.compile(rf'(?P<name>{REPORT_NAME}) nodded\.')
DEMONSTRATION_REPORT = re.compile(
    rf'[ \t]+(?P<actor>[Hh]e|[Ss]he|[Tt]hey|{REPORT_NAME})[ \t]+'
    r'(?:said|explained|answered|added|continued|went on|replied|muttered),[ \t]+')
INTERPRETING_REACTION = re.compile(
    r"[ \t]*(?P<subject>He|She|They) (?:(?:must|might|may|could) have |had |apparently )?"
    r"(?:taken|took|mistaken|mistook|interpreted|read|understood) "
    rf"(?P<listener>{REPORT_NAME})['’]s "
    r"(?:words|reply|answer|silence|tone|calmness|hesitation|remark|expression|reaction)"
    r"(?:, (?:his|her|their) (?:[a-z-]+ ){0,2}[a-z-]+,)? (?:as|for) (?:[a-z-]+ ){0,5}[a-z-]+\.[ \t]+"
    r"(?P<possessive>His|Her|Their) (?:smile|grin|smirk|expression|face|eyes) "
    r"(?:grew|widened|brightened|darkened|softened|hardened|changed|faded)(?: [a-z-]+){0,4}\.[ \t]*")
REPORT_WORD = r"[^\W\d_]+(?:[-'’][^\W\d_]+)*"
REPORT_PHRASE = rf'(?:{REPORT_TITLE}{PERSON_TOKEN}|{REPORT_WORD}|\d+)'
PAST_ACTION = r'(?:[a-z]{2,}ed|came|gave|got|had|held|let|put|rose|sat|shook|stood|took|went)'
SPEECH_GESTURE = (r'(?:drawing|fixing|glancing|looking|nodding|pointing|raising|rising|shaking|'
                  r'sitting|smiling|standing|turning|waving)')
PREPOSED_COORDINATOR = re.compile(r'\s*,?\s+\b(?:and|but)(?:\s+then)?(?:\s+|$)')
PREPOSED_CONNECTIVE = re.compile(r'\s*(?:(?:and|but|then|again|here|now|presently)\s+)?',re.I)
FRONTED_ACTION = re.compile(
    rf'\s*(?:After|Before|On|While)\s+[a-z]+ing\s+(?:{REPORT_PHRASE}\s+)*?'
    rf'(?:,\s*|(?:{REPORT_TITLE}{PERSON_TOKEN})\s+)')
TEMPORAL_ONSET = re.compile(
    r'\bwhen\s+(?:(?:one|that|the)\s+(?:day|morning|evening|afternoon|night)\s+)?'
    r'(?:at\s+(?:breakfast|lunch|dinner|supper)\s+)?(?='+REPORT_TITLE+')')
PREPOSED_SUBJECT = re.compile(rf'(?P<actor>{REPORT_NAME})(?=\s|,)')
FINITE_ACTION = re.compile(rf'(?:had\s+)?{PAST_ACTION}(?:\s+{REPORT_PHRASE})*')
NONFINITE_ACTION = re.compile(rf'{SPEECH_GESTURE}(?:\s+{REPORT_PHRASE})*')
VOICE_MANNER = (rf'\s*,?\s+(?:with|in)\s+(?:{REPORT_PHRASE}\s+){{0,15}}'
                rf'(?:voices?|tones?|whisper|utterance|emphasis|drawl)(?:\s+{REPORT_PHRASE})*')


def preposed_reporting_pattern(verb, adverb):
    return re.compile(rf'(?<!\w){verb}{adverb}(?P<manner>{VOICE_MANNER})?'
                      r'\s*[:,]?\s*(?:(?:--+|[—–])\s*)?\Z')


REPORT_ADJUNCT = re.compile(
    r'\b(?:after\s+(?:a|an|the)\s+(?:[a-z-]+\s+){0,2}(?:moment|pause|silence|interval|delay|time)'
    r'|in\s+an?\s+(?:[a-z-]+\s+){0,3}(?:manner|tone|voice|whisper)'
    r'|while\s+[a-z]+ing\s+(?:her|his|their|the|a|an)\s+(?:[a-z-]+\s+){0,2}[a-z-]+),?$',re.I)


def attached_preposed_report(text, previous, quote, wraps, pattern, *, adjuncts=False):
    start = quote.start
    while (break_at := text.rfind('\n\n',previous,start)) >= 0:
        if break_at not in wraps:
            start = break_at+2
            break
        start = break_at
    else:
        start = previous
    prefix = text[start:quote.start].replace('\n\n','  ')
    if parsed := _preposed_subject(prefix,pattern,adjuncts=adjuncts):
        subject,spoken = parsed
        first,last = (start+offset for offset in subject.span('actor'))
        return {'quote':quote,'actor':' '.join(subject['actor'].split()),
                'verb':' '.join(spoken['verb'].split()),'mention_start':first,'mention_end':last,
                'reporting_start':first,'reporting_end':start+len(prefix.rstrip()),
                'basis':'explicit_reporting_clause',
                **({'wrapped_action_subject':True} if '\n\n' in text[first:last] else {})}
    return None


def _preposed_subject(prefix, pattern, *, adjuncts=False):
    """Keep a named subject through its own action into direct speech."""
    if not (spoken := pattern.search(prefix)):
        return None
    starts = [row['start'] for row in sentence_spans(prefix)]
    # Periods in honorifics remain inside the sentence. Within that sentence
    # a semicolon or a temporal onset can supply a separate subject.
    start = starts[-1] if starts else 0
    start = max(start,prefix.rfind(';',start,spoken.start())+1)
    start = PREPOSED_CONNECTIVE.match(prefix,start).end()
    if adjuncts and (onset:=re.match(r'(?i:at length|at last|afterwards|eventually)\s+',prefix[start:])):
        start += onset.end()
    starts = [start]
    head = prefix[start:spoken.start()]
    if fronted := FRONTED_ACTION.match(head):
        starts.append(start+fronted.end())
    starts.extend(start+cue.end() for cue in TEMPORAL_ONSET.finditer(head))
    for first in starts:
        if not (subject := PREPOSED_SUBJECT.match(prefix,first)):
            continue
        if not person_name(' '.join(subject['actor'].split())):
            continue
        action = prefix[subject.end():spoken.start()].strip()
        if not action and spoken['manner']:
            return subject,spoken
        if action.startswith(',') and action.endswith(',') and _preposed_gesture(action[1:-1].strip()):
            return subject,spoken
        if adjuncts and (adjunct:=REPORT_ADJUNCT.search(action)):
            lead = ' '.join(action[:adjunct.start()].split())
            if lead.endswith((' and',' but')):
                action_head = lead.rsplit(None,1)[0].rstrip(',')
                state = re.fullmatch(r'(?:was|stood|sat) (?:again )?(?:deep |lost )?in (?:thought|silence)',action_head)
                if state or action_head=='spoke' or FINITE_ACTION.fullmatch(action_head):
                    return subject,spoken
        if coordinated_preposed_action(action):
            return subject,spoken
    return None


def _preposed_gesture(words):
    return all(NONFINITE_ACTION.fullmatch(part.strip()) for part in PREPOSED_COORDINATOR.split(words))


def coordinated_preposed_action(action):
    start = 0
    for cue in PREPOSED_COORDINATOR.finditer(action):
        if not FINITE_ACTION.fullmatch(action[start:cue.start()].strip()):
            return False
        start = cue.end()
        rest = action[start:].strip()
        if not rest or (rest.endswith(',') and _preposed_gesture(rest[:-1].strip())):
            return True
    return False


def is_action(words, before, after):
    if not before or before[-1] not in ',.!?;:—–-' or not re.search(r'\w',after):
        return False
    if SPOKEN_COMPLEMENT.match(after.lstrip()):
        return False
    if directed := RECIPIENT_ACTION.fullmatch(words):
        target = directed['target']
        if words.casefold().startswith('calling to ') and before.endswith('!') and FAMILY_CALL.fullmatch(target):
            return True
        return bool(person_name(target) and SPEECH_ANCHOR.search(before[-130:]+' '+after[:110]))
    return bool(before.endswith('?') and '?' in after[:140] and AUDIENCE_LOOK.fullmatch(words))


def attached_aside(clause, role):
    """Recognize a subjectless gesture or a narrator's comment on the same speech."""
    words = ' '.join(clause.split()).strip(', ')
    if comment:=SPEECH_COMMENT.fullmatch(words):
        return compatible(role,comment['subject'].casefold())
    if directed := RECIPIENT_ACTION.fullmatch(words) or FIXED_GAZE.fullmatch(words):
        target = directed['target']
        return bool(person_name(target) or FAMILY_CALL.fullmatch(target))
    return bool(SPEAKER_GESTURE.fullmatch(words))


def report_gesture(words):
    """Recognize a subjectless physical action attached to a speech report."""
    return bool(SPEAKER_GESTURE.fullmatch(words) or REPORTING_GESTURE.fullmatch(words))


def report_relative(words):
    """Accept an enclosed relative aside that supplies no new speech cue."""
    return bool(RELATIVE_REPORT_ASIDE.fullmatch(words) and not (HANDOFF.search(words)
                or REPORTING_HANDOFF.search(words) or RELATIVE_SPEECH_CUE.search(words)))


def relative_reporting_verb(words):
    """The head of a subject relative speaks. The named object receives the speech."""
    report = RELATIVE_DIRECT_REPORT.fullmatch(words)
    if not report:
        return None
    verb = report['verb'].casefold()
    recipient = report['recipient']
    if (verb!='said' or report['to']) and (person_name(recipient) or recipient in ('him','her','them','me','us')):
        return verb
    return None


def aside_wrap(left, right):
    return continues_native_paragraph(left,right) or (
        left.source.rstrip().endswith((',',',”',',"'))
        and right.source.lstrip().startswith(('(','“','"'))
        and adjacent_native_lines(left,right))


def parenthetical_pickup(left, aside, right, role):
    """Recognize an unquoted narrator comment inside an unfinished actor clause."""
    if (not left.rstrip().endswith((',', '—', '–', '--'))
            or not (wrapped:=PARENTHETICAL_TAG.fullmatch(aside.strip()))):
        return False
    words = ' '.join(wrapped['aside'].split())
    if not (HANDOFF.search(words) or REPORTING_HANDOFF.search(words)) and PARENTHETICAL_EXPLANATION.fullmatch(words):
        return bool(CLAUSE_PICKUP.match(right))
    if not (action:=PARENTHETICAL_ACTION.fullmatch(words)):
        return False
    subject = action['subject'].casefold()
    if not compatible(role,subject):
        return False
    if possessive:=action['possessive']:
        if (possessive.casefold()!={'he':'his','she':'her','they':'their'}[subject]
                or not (duration:=DURATION_PICKUP.match(right))):
            return False
        from .speech_compare import comparison_tokens

        number = duration['number']
        tokens = comparison_tokens(number)
        return number in ('a','an','half a','half an','several') or len(tokens)==1 and tokens[0].startswith('#')
    return bool(CLAUSE_PICKUP.match(right))


def continuations(scenes, reports, roles, order, *, parenthetical_notes=False):
    """Link two parts of a printed sentence across an attached narrator aside."""
    from .dialogue_callbacks import source_parts

    for _,text,quotes,locations in scenes:
        offsets = [first for _,first,_ in locations]
        for left,right in pairwise(quotes):
            first,second = left['fragment'],right['fragment']
            speaker = first['speaker']
            if (speaker is None or second['speaker'] not in (None,speaker)
                    or second['id'] in reports
                    or any(q.get('continued') or q.get('mixed_delimiters') or q.get('narrative_use')
                           or q.get('ambiguous_name') or q.get('shared_dialogue') or 'spoken_form' in q
                           for q in (first,second))
                    or text[left['start']]!=text[right['start']]):
                continue
            start,stop = left['end'],right['start']
            report = reports.get(first['id'])
            if (report and start<=report['reporting_start']<report['reporting_end']<=stop
                    and not text[start:report['reporting_start']].strip()):
                start = report['reporting_end']
            role = roles[speaker]
            pickup = text[right['start']+1:right['end']-1].lstrip()
            anchor = (first.get('aside_anchor') or first.get('mention') and first.get('basis') in
                      ('explicit_reporting_clause','verified_cast_report'))
            note = False
            if parenthetical_notes and parenthetical_pickup(
                    text[left['start']+1:left['end']-1],text[start:stop],pickup,role):
                note = anchor or first.get('mention') and (first.get('attribution_witness') or any(
                    item['kind']=='continued_after_report' for candidate in first.get('candidates',())
                    if candidate['speaker']==speaker for item in candidate.get('evidence',())))
            if not note and not (anchor and text[left['end']-2:left['end']-1]==',' and pickup[:1].islower()
                                 and attached_aside(text[start:stop],role)):
                continue
            lines = locations[bisect_right(offsets,left['start'])-1:bisect_left(offsets,right['end'])]
            if any(order[a.id]+1!=order[b.id] or not (aside_wrap(a,b) or note and adjacent_native_lines(a,b))
                   for (a,_,_),(b,_,_) in pairwise(lines)):
                continue
            blocks = {block.id:block for block,_,_ in lines}
            aside = source_parts(text,lines,(start,stop))
            if not aside or any(protected_ownership(blocks[part['block']],part)
                                for part in (*aside,*second['parts'])):
                continue
            proof = source_parts(text,lines,(left['start'],right['end']))
            yield first,second,aside,proof


def reaction_continuations(scenes, reports, roles, order):
    """Follow a named turn through its reaction to the independently named listener."""
    from .dialogue_callbacks import source_parts

    for scene,text,quotes,locations in scenes:
        positions = {block.id:(block,start,end) for block,start,end in locations}
        names = None
        for left,right,reply in zip(quotes,quotes[1:],quotes[2:]):
            first,second,answer = (row['fragment'] for row in (left,right,reply))
            report,answer_report = (reports.get(q['id']) for q in (first,answer))
            speaker,listener = first['speaker'],answer['speaker']
            if (speaker not in roles or listener not in roles or listener==speaker or not report or not answer_report
                    or not first.get('mention')
                    or any(q.get('basis')!='explicit_reporting_clause' for q in (first,answer))
                    or second['speaker'] not in (None,speaker) or second['id'] in reports
                    or any(len(q['parts'])!=1 or q['continued'] or q.get('narrative_use')
                           or q.get('shared_dialogue') or q.get('ambiguous_name') or 'spoken_form' in q
                           for q in (first,second,answer))
                    or any(q.get('voice_source') or q.get('kinship_report') or not person_name(q['actor'])
                           for q in (report,answer_report))):
                continue
            block,start,end = positions[first['parts'][0]['block']]
            answer_block,answer_start,answer_end = positions[answer['parts'][0]['block']]
            beat = report['reporting_end']
            if (second['parts'][0]['block']!=block.id or order[answer_block.id]!=order[block.id]+1
                    or not left['end']<=report['reporting_start']<beat<right['start']<right['end']<=end
                    or not reply['end']<=answer_report['reporting_start']<answer_report['reporting_end']<=answer_end
                    or text[beat-1]!='.' or text[right['end']:end].strip() or text[answer_start:reply['start']].strip()
                    or text[left['start']] not in ('"', '“') or text[right['start']] not in ('"', '“')
                    or text[right['end']-2] not in '.!?'
                    or not (reaction:=INTERPRETING_REACTION.fullmatch(text,beat,right['start']))):
                continue
            pronoun = reaction['subject'].casefold()
            if (reaction['possessive'].casefold()!={'he':'his','she':'her','they':'their'}[pronoun]
                    or not compatible(roles[speaker],pronoun)
                    or HANDOFF.search(reaction[0]) or REPORTING_HANDOFF.search(reaction[0])):
                continue
            if names is None:
                names = named_roles(roles,first['scene'])
            if (addressed_owners(reaction['listener'],names)!={listener}
                    or vocative(text[right['start']+1:right['end']-1],names)==speaker):
                continue
            lines = ((block,start,end),(answer_block,answer_start,answer_end))
            proof = source_parts(text,lines,(left['start'],right['end']),
                                 (reply['start'],answer_report['reporting_end']))
            blocks = {block.id:block,answer_block.id:answer_block}
            if any(protected_ownership(blocks[part['block']],part) for part in proof):
                continue
            yield first,second,source_parts(text,lines,(beat,right['start'])),proof


def voiced_reaction_pairs(scenes, reports, roles):
    """Keep a startled follow-up with the named voice through a self-directed look."""
    from .dialogue_callbacks import source_parts
    from .dialogue_interjections import ADDRESSES_LISTENER, SUBJECT

    for _,text,quotes,locations in scenes:
        positions = {block.id:(block,start,end) for block,start,end in locations}
        names = None
        for left,right in pairwise(quotes):
            first,second = left['fragment'],right['fragment']
            if any(q['speaker'] is not None or q['id'] in reports or len(q['parts'])!=1
                   or q['mixed_delimiters'] or q['continued'] or q.get('narrative_use')
                   or q.get('shared_dialogue') or q.get('ambiguous_name') or 'spoken_form' in q
                   for q in (first,second)):
                continue
            block,start,end = positions[first['parts'][0]['block']]
            if (second['parts'][0]['block']!=block.id or block.issue or text[right['end']:end].strip()
                    or text[left['start']] not in ('"', '“') or text[right['start']]!=text[left['start']]):
                continue
            exclamation = text[left['start']+1:left['end']-1].rstrip()
            question = text[right['start']+1:right['end']-1].rstrip()
            if (not exclamation.endswith('!') or len(exclamation.split())>4
                    or not REACTION_QUESTION.fullmatch(question)
                    or any(ADDRESSES_LISTENER.search(line) for line in (exclamation,question))
                    or not (onset:=VOCAL_REACTION.fullmatch(text,start,left['start']))
                    or not (look:=SELF_DIRECTED_LOOK.fullmatch(text,left['end'],right['start']))):
                continue
            if names is None:
                names = named_roles(roles,first['scene'])
            owners = addressed_owners(onset['actor'],names)
            if len(owners)!=1:
                continue
            owner, = owners
            subject = look['subject'].casefold()
            if (subject!=SUBJECT[look['possessive']] or not compatible(roles[owner],subject)
                    or any(owner in q.get('excluded_speakers',()) for q in (first,second))
                    or any(vocative(line,names) for line in (exclamation,question))):
                continue
            proof, = source_parts(text,((block,start,end),),(start,right['end']))
            if not protected_ownership(block,proof):
                proof['visible_sha256'] = proof.pop('sha256')
                yield first,second,owner,proof


def isolated_outcries(scenes, reports, roles, order):
    """Use a named outcry and the same subject's physical reaction around a brief question."""
    from .dialogue_callbacks import source_parts
    from .dialogue_interjections import SUBJECT

    for _,text,quotes,locations in scenes:
        positions = {block.id:index for index,(block,_,_) in enumerate(locations)}
        names = None
        for row in quotes:
            fragment = row['fragment']
            if (not row['bare'] or fragment['speaker'] is not None or fragment['id'] in reports
                    or fragment['continued'] or fragment['mixed_delimiters'] or fragment.get('narrative_use')
                    or fragment.get('shared_dialogue') or 'spoken_form' in fragment
                    or text[row['start']] not in ('"', '“')
                    or not REACTION_QUESTION.fullmatch(text[row['start']+1:row['end']-1].strip())):
                continue
            index = positions[fragment['parts'][0]['block']]
            if not 0<index<len(locations)-1:
                continue
            lines = locations[index-1:index+2]
            (previous,start,end),(block,_,_),(following,begin,stop) = lines
            if (order[previous.id]+1!=order[block.id] or order[block.id]+1!=order[following.id]
                    or not (action:=PHYSICAL_FOLLOW_THROUGH.match(text,begin,stop))):
                continue
            prefix = text[start:end]
            sentences = list(sentence_spans(prefix))
            if not sentences:
                continue
            sentence = sentences[-1]
            if not (outcry:=NAMED_OUTCRY.fullmatch(prefix,sentence['start'],sentence['end'])):
                continue
            if names is None:
                names = named_roles(roles,fragment['scene'])
            owners = addressed_owners(outcry['actor'],names)
            if len(owners)!=1:
                continue
            owner, = owners
            subject = action['subject'].casefold()
            question = text[row['start']+1:row['end']-1]
            if (subject!=SUBJECT[action['possessive']] or not compatible(roles[owner],subject)
                    or owner in fragment.get('excluded_speakers',()) or vocative(question,names)==owner
                    or SUBJECT_CHANGE.search(action[0]) or REPORTING_HANDOFF.search(action[0])
                    or any(re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',action[0],re.I)
                           for name in names)):
                continue
            proof = source_parts(text,lines,(start+sentence['start'],action.end()))
            if any(protected_ownership(item,part) for (item,_,_),part in zip(lines,proof,strict=True)):
                continue
            for part in proof:
                part['visible_sha256'] = part.pop('sha256')
            yield fragment,owner,proof


def demonstrated_continuations(fragments, roles, blocks, order, speaker, *, manual=None):
    """Continue a reported turn through a mimed action and its voiced pickup."""
    from .dialogue_analysis import visible_source

    cached = {}
    for lead,middle,tail in zip(fragments,fragments[1:],fragments[2:]):
        if not middle['mixed_delimiters'] or tail['mixed_delimiters'] or tail.get('reporting_parts'):
            continue
        if any(len(q['parts'])!=1 or q['scene']!=lead['scene'] or q['continued']
               or q.get('narrative_use') or q.get('spoken_form') or q.get('shared_dialogue')
               or q.get('first_person_report') for q in (lead,middle,tail)):
            continue
        first,second,last = (q['parts'][0] for q in (lead,middle,tail))
        block_id = first['block']
        if second['block']!=block_id or last['block']!=block_id or not (owner:=speaker(lead)):
            continue
        block = blocks[order[block_id]]
        part = {**first,'end':last['end']}
        if block.role!='body' or block.issue or protected_ownership(block,part) or manual and manual.get(block_id):
            continue
        if block_id not in cached:
            cached[block_id] = visible_source(block)
        text = cached[block_id]
        start,end = first['end'],second['start']
        if (text[start-2]!=',' or not (tag:=DEMONSTRATION_REPORT.fullmatch(text,start,end))
                or not text.endswith(('…','...'),end,second['end']-1)
                or not (gesture:=DEMONSTRATION_ASIDE.fullmatch(text,second['end'],last['start']))
                or not DEMONSTRATION_PICKUP.match(text,last['start'],last['end'])
                or text[last['end']:].strip()):
            continue
        pronoun = gesture['subject'].casefold()
        actor = tag['actor']
        if (not compatible(roles[owner],pronoun)
                or gesture['possessive'] not in (None,{'he':'his','she':'her','they':'their'}[pronoun])
                or any(not start<=p['start']<p['end']<=end or p['block']!=block_id
                       for p in middle.get('reporting_parts',()))
                or any(owner in q.get('excluded_speakers',()) or speaker(q) not in (None,owner)
                       for q in (middle,tail))):
            continue
        if actor.casefold() in ('he','she','they'):
            if actor.casefold()!=pronoun:
                continue
        elif addressed_owners(actor,named_roles(roles,lead['scene']))!={owner}:
            continue
        yield (middle,tail),owner,[{**part,'visible_sha256':digest(text[part['start']:part['end']].encode())}]


def possessive_reaction_followups(fragments, roles, blocks, order, speaker, *, manual=None):
    """Continue direct address after the already speaking character's printed reaction."""
    from .dialogue_analysis import visible_source
    from .dialogue_exchange import SECOND_PERSON

    for previous,current in pairwise(fragments):
        owner = speaker(previous)
        if (not owner or current['speaker'] is not None or current.get('reporting_parts')
                or current['scene']!=previous['scene']
                or any(len(q['parts'])!=1 or q['continued'] or q.get('narrative_use') or q.get('spoken_form')
                       or q.get('shared_dialogue') or q.get('first_person_report') for q in (previous,current))):
            continue
        left,right = previous['parts'][0],current['parts'][0]
        a,b = order[left['block']],order[right['block']]
        if b!=a+1:
            continue
        prior,follow = blocks[a:b+1]
        before,after = visible_source(prior),visible_source(follow)
        if (before[left['end']:].strip() or after[right['end']:].strip()
                or after[right['start']] not in ('"','“')
                or not SECOND_PERSON.search(before,left['start']+1,left['end']-1)
                or not SECOND_PERSON.search(after,right['start']+1,right['end']-1)
                or not (reaction:=POSSESSIVE_REACTION.fullmatch(after,0,right['start']))):
            continue
        names = named_roles(roles,current['scene'])
        if (addressed_owners(reaction['actor'],names)!={owner} or owner in current.get('excluded_speakers',())
                or vocative(after[right['start']+1:right['end']-1],names)==owner):
            continue
        proof = []
        for block,part,text in ((prior,left,before),(follow,{**right,'start':0},after)):
            if block.role!='body' or block.issue or protected_ownership(block,part) or manual and manual.get(block.id):
                break
            proof.append({**part,'visible_sha256':digest(text[part['start']:part['end']].encode())})
        else:
            yield current,owner,proof


def interrupted_gesture(clause, reference, tail, followers, reports, text, names):
    """Require a cut-off reply that addresses the person in the gesture."""
    gesture = DASH_GESTURE.fullmatch(clause)
    if not (gesture and DASH_REFERENCE.search(reference)
            and tail.rstrip(' \ufeff').endswith(('—','--')) and followers
            and all(person_name(gesture[part]) for part in ('name','target'))):
        return None
    reply = followers[0]
    report = reports.get(reply['fragment']['id'])
    speaker = reply['fragment']['speaker']
    if not (speaker and report and report['verb']=='interrupted'):
        return None
    actor, target = gesture['name'],gesture['target']
    if speaker in addressed_owners(actor,names) or normalize_name(actor)==normalize_name(report['actor']):
        return None
    # The following fragment can resume the same reply after its own report.
    if len(followers)>1 and followers[1]['fragment']['speaker']==speaker and text[
            report['reporting_end']:followers[1]['start']].strip(' ,\t')=='':
        reply = followers[1]
    spoken = text[reply['start']+1:reply['end']-1]
    targets = addressed_owners(target,names)
    if (targets and targets!={speaker}
            or not re.search(rf'\b(?:you|thou)\s+[^,.;:!?]{{1,32}},\s*{re.escape(actor)}(?=\s*[,;.!?]|\s*$)',spoken)):
        return None
    return actor, (followers[0]['start'],reply['end'])


def dashed_continuations(scenes, reports, roles, order):
    """Keep authored quote ranges while identifying the owner of one broken sentence."""
    from .dialogue_callbacks import source_parts

    for scene,text,quotes,locations in scenes:
        if '—' not in text and '--' not in text:
            continue
        offsets = [first for _,first,_ in locations]
        names = None
        for i,(left,right) in enumerate(pairwise(quotes)):
            first,second = left['fragment'],right['fragment']
            start,stop = left['end'],right['start']
            if (stop-start>190 or not (aside:=DASH_ASIDE.fullmatch(text[start:stop]))
                    or any(q.get('continued') or q.get('mixed_delimiters') or q.get('narrative_use')
                           or q.get('ambiguous_name') or q.get('shared_dialogue') or 'spoken_form' in q
                           for q in (first,second))
                    or second.get('aside_anchor') or second.get('repeated_report_anchor')
                    or text[left['start']]!=text[right['start']]):
                continue
            lead,tail = (text[row['start']+1:row['end']-1].strip() for row in (left,right))
            if not lead or lead.rstrip(' \ufeff')[-1:] in '.!?;:' or not tail[:1].islower():
                continue
            lines = locations[bisect_right(offsets,left['start'])-1:bisect_left(offsets,right['end'])]
            if any(order[a.id]+1!=order[b.id] or not adjacent_native_lines(a,b)
                   for (a,_,_),(b,_,_) in pairwise(lines)):
                continue
            proof = source_parts(text,lines,(left['start'],right['end']))
            blocks = {block.id:block for block,_,_ in lines}
            if any(protected_ownership(blocks[part['block']],part) for part in proof):
                continue
            clause = ' '.join(aside['aside'].replace('\ufeff','').split()).strip(' ,')
            if names is None:
                names = named_roles(roles,scene)
            owners = {q['speaker'] for q in (first,second) if q['speaker']}
            if len(owners)>1 or any(q['id'] in reports and not q['speaker'] for q in (first,second)):
                continue
            speech = DASH_SPEECH.fullmatch(clause)
            label = speech['name'] if speech and person_name(speech['name']) else None
            extra = []
            if not label and owners:
                gesture = DASH_SPEAKER_ACTION.fullmatch(clause) or DASH_GESTURE.fullmatch(clause)
                if not (gesture and person_name(gesture['name'])):
                    continue
                label = gesture['name']
            if not label:
                if not (witness:=interrupted_gesture(clause,lead,tail,quotes[i+2:i+4],reports,text,names)):
                    continue
                label,(begin,end) = witness
                extra = source_parts(text,locations[bisect_right(offsets,begin)-1:bisect_left(offsets,end)],
                                     (begin,end))
            named = addressed_owners(label,names)
            if len(named)>1 or owners and owners!=named:
                continue
            owners.update(named)
            yield first,second,next(iter(owners),None),label,source_parts(text,lines,(start,stop)),proof,extra


def observe(scenes, block_order):
    """Retain exact source coordinates across ordinary native PDF wrapping."""
    for _,text,quotes,locations in scenes:
        if '(' not in text:
            continue
        offsets = [first for _,first,_ in locations]
        for row in quotes:
            fragment = row['fragment']
            if any(fragment.get(field) for field in ('spoken_form','narrative_use','shared_dialogue','mixed_delimiters')):
                continue
            for match in PARENTHESES.finditer(text,row['start']+1,row['end']-1):
                first,last = match.span()
                before = text[row['start']+1:first].rstrip()
                after = text[last:row['end']-1].lstrip(' \t\r\n,.—–')
                words = ' '.join(match[1].split()).rstrip(',.')
                if not is_action(words,before,after):
                    continue
                lines = locations[bisect_right(offsets,first)-1:bisect_left(offsets,last)]
                if any(block_order[a.id]+1!=block_order[b.id] or not adjacent_native_lines(a,b)
                       for (a,_,_),(b,_,_) in pairwise(lines)):
                    continue
                parts = [{'block':block.id,'start':max(first,a)-a,'end':min(last,b)-a}
                         for block,a,b in lines]
                if parts and not any(protected_ownership(block,part) for (block,_,_),part in zip(lines,parts,strict=True)):
                    yield fragment,parts
