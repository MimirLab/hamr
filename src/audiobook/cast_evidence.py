"""Retrieve literal whole-edition evidence for character interpretation."""
from collections import defaultdict
from itertools import pairwise
from math import isqrt
import re

from .boundaries import sentence_spans
from .cast_dossier import source_part
from .core import key


EVIDENCE_CHARS = 760
ROLE_EVIDENCE_REVISION = 71
NON_FACTUAL_SPEECH = {'performed_text','unverified_dialogue'}
INDEFINITE_REFERENCE = re.compile(
    r'(?:one|another|other|others|someone|somebody|anyone|anybody|everyone|everybody|'
    r'each|either|neither|both)(?=\s|$)',re.I)
EXCHANGE_SPEECH = 'cast_exchange'
EXPLANATION_SPEECH = 'attested_explanation_continuation'
REACTION_SPEECH = 'attested_reaction_and_reply'
EXPLANATION_REPORT = re.compile(r'\s*(?:said|added|explained|continued)\s+',re.I)
EXPLANATION_TAG_END = re.compile(r'\s*(?:,\s*(?:laughing|giggling|chuckling|smiling|grinning))?\.\s*',re.I)
OWN_GESTURE = re.compile(
    r'\s*(?P<actor>he|she) (?:licked|tapped|rubbed|scratched|touched|pressed) '
    r'(?P<possessor>his|her) (?:lips|skull|head|chin|temple|forehead|hands?)\.\s*',re.I)
EXPLANATION_PICKUP = re.compile(r"that(?:['’]s| is) (?:the thing|the point|why)\b",re.I)
COMPLETED_ACTION = re.compile(
    r"(?P<actor>He|She)(?:['’]d| had) (?:finished|stopped) [a-z]+ing (?:off |up |down |out )?"
    r"(?:the|his|her) (?:[a-z-]+ ){0,5}[a-z-]+\.")
PUT_AWAY = re.compile(
    r'(?P<actor>He|She) (?:[a-z]+ly )?(?:pocketed|sheathed|put away|set aside|folded) '
    r'(?P<possessive>his|her) (?:[a-z-]+ ){0,4}[a-z-]+\.')
SELF_REFERENCE = re.compile(r'\b(?:I|me|my|we|us|our)\b',re.I)
FORMATION_CONTEXT = re.compile(
    r'\b(?:born|grew up|years? old|older than|younger than|learning English|'
    r'learned to (?:speak|read)|came from|brought up|raised)\b', re.I)
NAMED_FORMATION = re.compile(
    r'\s*(?:,\s*who\s+)?(?:'
    r'(?:trained\s+as|speciali[sz]ed\s+in)\b'
    r'|(?:(?:is|was|had been)(?:,\s*as (?:has been|had been|was) '
    r'(?:said|mentioned|hinted|noted),)?\s+|,\s*)'
    r'an?\s+(?:(?:former\s+)?(?:student|pupil|scholar|apprentice|disciple|graduate)'
    r'\s+(?:of|at|in|under|to|from)\b'
    r'|(?:man|woman|person|gentleman|lady)\s+of\s+'
    r'(?:[^\W\d_]+[ -]){1,4}(?:tastes|interests|learning)\b))', re.I)
PLACE_START = r"(?=[A-Z][^\W\d_])"
REPORTED_FORMATION = re.compile(
    r"\bI(?: (?:was (?:born|raised|brought up)|grew up) (?:in|near|on)"
    r"|(?: am|['’]m) (?:originally )?from) "+PLACE_START)
REPORTED_ORIGIN = re.compile(r"\bI (?:come|came) from (?:(?:up|down|over|back) in )?"+PLACE_START)
REPORTED_CONNECTION = re.compile(
    r"\bI (?:live|work|run|own|teach)\b[^.!?\n]{0,80}\b(?:there|back home)\b")
FORMATION_CLAUSE_JOIN = re.compile(r'(?:[,;…]|\.{2,})\s*(?:(?:and|but|also)\s+)?$',re.I)
FORMATION_ACCOUNT_LEAD = re.compile(
    r"^(?:(?:well|look|so|actually|anyway|let['’]s see)[,;… ]+)?I(?:['’]m| am| was)\b",re.I)
FORMATION_ACCOUNT_FRAME = re.compile(
    r'(?P<condition>\b(?:if|unless|suppos\w*|pretend\w*|wish\w*|imagin\w*)\b)'
    r'|[“”"‘]|(?<!\w)\x27',re.I)
REPORTING_NOUN = re.compile(r'the (?P<head>[^\W\d_]+)',re.I)
PLURALS = {'man':'men','woman':'women','person':'people','child':'children'}
SUBJECT_LEAVES = re.compile(
    r"\b(?:she|he|they)\s+(?:(?:then|finally)\s+)?(?:left|departed|disappeared|"
    r"(?:walked|went|turned|stepped|moved)\s+(?:away|out|aside|off))\b",re.I)
PARTICIPANT_CHANGE = re.compile(
    r'\b(?:someone else|another (?:\w+ )?|a different \w+)\s*(?:then\s+)?'
    r'(?:entered|arrived|came in|stepped forward|took (?:his|her|their) place)\b',re.I)
APPOSITIVE_SUBJECT = re.compile(r'\s*(?:a|an|the|his|her|their)\s+(?:[^\W\d_]+\s*){1,4},\s*',re.I)
AGE_BOUND = re.compile(
    r"\s+who\s+(?:(?P<estimate>(?:couldn['’]t|could not) have been older than)|"
    r"(?P<looks>looked|seemed|appeared)(?: to be)? no older than)\s+(?P<years>\d{1,3})"
    r"(?: years old)?(?:(?P<death>,? when (?:she|he|they) (?:had )?died\b)"
    r"|(?=\s*(?:[,.;!?]|$|\b(?:stood|sat|waited|smiled)\b)))",re.I)
AGE_STATED = re.compile(
    r"\s+who\s+(?:(?P<stated>was)|(?:looked|seemed|appeared)(?: to be)?(?: about)?)"
    r"\s+(?P<years>\d{1,3}) years old(?:(?P<death>,? when (?:she|he|they) (?:had )?died\b)"
    r"|(?=\s*(?:[,.;!?]|$|\b(?:stood|sat|waited|smiled)\b)))",re.I)
DIRECT = {'explicit_reporting_clause', 'direct_attribution', 'first_person_viewpoint', 'self_introduction', 'manual',
          'authored', 'tei_speech', 'epub_speech', 'docx_speech', 'html_speech','shared_reporting_clause',
          'verified_cast_report', 'narrated_monologue_continuation', 'parenthetical_continuation',
          EXPLANATION_SPEECH, REACTION_SPEECH}
QUESTIONS = {
    'formation': (
        ('embodiment', 'social_formation'),
        r'\b(?:born|grew up|years old|learned|tongue|came from|worked|trained|brought up|raised)\b',
        'Where did this person come from, what formed their speech or social identity, and who '
        'or what are they? Prioritize explicit origin, upbringing, species, age and learned languages.'),
    'voice_and_phases': (
        ('speech_behavior', 'narrative_change', 'embodiment'),
        r'\b(?:voice|accent|stammer\w*|speech|spoke|healed|recovered|again|no longer|at first|by summer)\b',
        'How do their voice and speech ordinarily behave? Identify any separately evidenced onset '
        'and recovery after injury, disguise, age or a major event. Preserve stable voice traits '
        'alongside episode-specific changes.'),
    'disposition': (
        ('wants_and_costs', 'public_mask', 'knowledge'),
        r'\b(?:wanted?|wished?|refused?|dared?|feared?|pretended?|laughed?|promised?|believed?|swore|rather)\b',
        'What do they pursue or protect and what does it cost them? What do they know, deny, '
        'pretend or fear? Find evidence of the behavior and its cause when present.'),
    'relationships': (
        ('relationships', 'public_mask', 'wants_and_costs'),
        r'\b(?:protect\w*|owe\w*|trust\w*|betray\w*|gave|told|toward|apprentice|aunt|father|mother)\b',
        'How does their behavior change with distinct people? Consider the recipient of each action '
        'and who made a charged claim. Preserve an accusation or joke as reported speech.'),
}


PORTRAYAL_QUESTIONS = {
    **QUESTIONS,
    'disposition': (
        ('wants_and_costs', 'public_mask', 'knowledge'),
        r'\b(?:wanted?|wished?|refused?|feared?|pretended?|promised?|cherished|what mattered|'
        r'would rather|couldn[’\']t care|would (?:die|risk|give up)|wanted no part)\b',
        'What matters enough for this character to make a difficult choice? Retrieve a recurring '
        'pursuit, a refusal, a sacrifice or a stated reason. Explain the choice and its cost '
        'when the source supports them. Skip routine actions.'),
    'relationships': (
        ('relationships', 'public_mask', 'wants_and_costs'),
        r'\b(?:protect\w*|owe\w*|trust\w*|betray\w*|loyal\w*|afraid for|friend\w*|'
        r'disappoint\w*|would die for|couldn[’\']t bear|looked up to)\b',
        'With whom does this character behave differently, and why does the difference matter? '
        'Find trust, rivalry, obligation, intimacy or a change in loyalty. Quote ownership and '
        'named recipients must survive. Skip routine exchanges and gifts.'),
    'turning_points': (
        ('narrative_change', 'relationships', 'wants_and_costs', 'public_mask'),
        r'\b(?:for the first time|until then|no longer|used to|always been|never before|'
        r'before (?:he|she|they) (?:learned|took up)|realized that|taught (?:him|her|them)|'
        r'(?:whole|entire) life|was no longer the)\b',
        'What actually changes in the character or how the story lets us understand them? '
        'Find a before and after or the source that establishes both. Distinguish an enduring '
        'change, an earlier fact revealed late, and an emotion confined to one scene.'),
}


CHARACTERIZATION = (
    ('public_mask', 'relationships', 'speech_behavior', 'narrative_change'),
    'What makes this person recognizable across different situations? Find explicit descriptions '
    'of a habitual disposition, outward behavior that differs from what the narrator reveals, '
    'and interactions that show how the person changes with the listener or under pressure. '
    'Prefer independent episodes, especially where a later cue complicates an earlier impression. '
    'Use at most one claim about the same incident unless two sides of a contrast appear there. '
    'Describe the observed behavior and attribute any other character’s opinion to its speaker.'
)
NARRATED_DESCRIPTION_QUESTION = (
    'What does the narrator directly describe about this character’s disposition, values or '
    'ordinary way of meeting people? Retain the actual descriptive qualities even when they '
    'appear in an introduction or recap. An explicit enduring narrated trait does not require '
    'a second incident or a difficult choice. Keep negation and qualifications. A rank, age, '
    'species or relationship alone does not establish temperament. Do not invent a private '
    'cause, concealed motive or public mask. Treat quotations and hypothetical descriptions '
    'according to their actual source and scope.'
)
NAME_CONTINUATION = re.compile(r"\s+([^\W\d_]+(?:[-’'][^\W\d_]+)*)")
DESCRIPTION_APPOSITION = re.compile(r'\s*,\s*(?:a|an|the)\s+',re.I)
CHARACTERIZATION_SIGNALS = (
    r'\b(?:usually|habitually|always been|kind of (?:person|man|woman)|used to|every time|never before)\b',
    r'\b(?:tried to (?:sound|look|act)|pretend\w*|played .{1,18} off|forced (?:a|the) (?:smile|laugh)|'
    r'as (?:though|if)|really felt|deep down)\b',
    r'\b(?:scoff\w*|mock\w*|glared?|smirk\w*|dismiss\w*|sulk\w*|fuming|bristl\w*|'
    r'whimper\w*|flinch\w*|backed down|shrunk|stiffen\w*|relent\w*)\b',
    r'\b(?:casual\w*|composure|confiden\w*|indignan\w*|eager\w*|genuinely|'
    r'(?:couldn[’\']t|could not) hide|overplayed|overestimated)\b',
)
PRESENTATION_SIGNALS = (
    r'\b(?:fa[cç]ade|outwardly|public (?:face|mask|persona)|on the outside)\b',
    r'\b(?:under(?:neath)? the surface|deep down|at heart|'
    r'behind (?:the|that|his|her|their) (?:appearance|smile|jokes?|demeanor|demeanour))\b',
)
CONTINUITY_SIGNALS = (
    r'\b(?:is|was|were|are) still\b[^.!?\r\n]{1,125}\b(?:but (?:now|this time)|as ever)\b',
    r'\b(?:overjoyed|lit up|brightened|came alive|wouldn[’\']t back down)\b',
)
OUTLOOK_SIGNALS = (
    r'\b(?:true|real) (?:happiness|freedom|courage|loyalty|fulfillment|fulfilment)\b',
    r'\b(?:what (?:really )?mattered (?:most )?to|what gave [^.!?]{1,35} meaning|'
    r'what [^.!?]{1,25} lived for|most important thing in [^.!?]{1,25} life)\b',
    r'\bfrom (?:now|then|that (?:day|night|point)) on, [^.!?]{1,65}\b(?:decided|resolved|vowed)\b',
)
OWNED_PRINCIPLE = re.compile(
    r'\b(?:my (?:guiding principle|motto|rule in life) (?:is|has always been)|'
    r'I (?:live by|have always lived by) (?:one|a|this) (?:rule|principle|motto))\b',re.I)
PRINCIPLE_FRAME = re.compile(
    r"(?:that['’]s|that is) the (?:thing|point) about (?:being|us|(?:\w+ ){1,4}like (?:us|me))\b",re.I)
GENERAL_ADVICE = re.compile(r"\b(?:you|we)(?:['’]ve)? (?:have to|got to|gotta|must)\b",re.I)
OUTLOOK_QUESTION = (
    ' Keep a stated principle or source of satisfaction when it makes their choices '
    'in other situations intelligible. A new resolution establishes their intention '
    'at that point. Look for separate conduct before calling it a habit.'
)
FOCUSED_OUTLOOK_QUESTION = (
    'What does this person say or think makes life worthwhile, satisfying, or meaningful? '
    'Find an expressly stated value, source of enjoyment, or guiding principle. Preserve what they '
    'say it consists of and whether it is an enduring outlook or a newly adopted resolution.'
)
CONTINUITY_QUESTION = (
    ' Preserve an explicit lasting trait when the narrator contrasts what stayed the same with '
    'what changed. Include the character’s own reaction or choice if it shows that trait in this '
    'scene. Record what they were eager or reluctant to do when the source says so. '
    'Give those details priority over ranks, physical changes, or routine events.'
)

CHOICE_SIGNALS = tuple(re.compile(pattern, re.I) for pattern in (
    r'\b(?:chose|decided|deliberately|made up (?:his|her|their) mind|insist\w*|refus\w*|'
    r'would rather|made a point of|wouldn[’\']t let)\b',
    r'\b(?:sacrific\w*|risk\w*|wager\w*|bet(?:ting)?|borrow\w*|saved up|'
    r'spent(?! (?:time|the (?:rest|next|last)))|pawn\w*|sold|gave up|put .{1,25} on the line)\b',
    r'\b(?:set out to|kept trying|went out of (?:his|her|their) way|'
    r'hoped? to|wanted? to|figured .{1,35} could|the plan was)\b',
    r'\b(?:stood up for|stood by|stuck with|looked after|'
    r'offer\w*|helped|shared|reassur\w*|defied|dared)\b',
))
RESPONSE_SIGNALS = tuple(re.compile(pattern, re.I) for pattern in (
    r'\b(?:shock\w*|astonish\w*|surpris\w*|startl\w*|stunn\w*|'
    r'in disbelief|couldn[’\']t believe|stared|confus\w*|puzzl\w*|dubious)\b',
    r'\b(?:laugh\w*|grin\w*|chuckl\w*|amused|smil\w*|'
    r'proudly|showed .{1,15} off|to (?:his|her|their|everyone[’\']s) (?:delight|consternation))\b',
    r'\b(?:didn[’\']t actually|instead|even though|even if|despite|'
    r'could have|would have|the rest|the cost|all (?:of )?(?:his|her|their)|entire)\b',
    r'\b(?:relie\w*|comfort\w*|grateful|disappoint\w*|resent\w*|'
    r'stopped arguing|fell quiet|backed down|stepped back)\b',
))
CHOICE_QUESTION = (
    'What does this character deliberately do when they have another option? '
    'Find a distinctive decision, the cost or alternative, and an effect on others when the source shows one. '
    'A nearby mention or utterance is a search clue. Check who actually acts, knows, or reacts. '
    'An action in one episode is evidence for a possible pattern. Record the observed choice at its own scope '
    'and keep another person’s reaction or the narrator’s knowledge attached to its actual source.'
)


# Several kinds of evidence in a paragraph make it a stronger reading
# candidate than a single thematic keyword. The model still checks scope.
PORTRAYAL_SIGNALS = {
    'formation': (
        r'\b(?:childhood|as a child|(?:as|was) (?:a|an) (?:\w+ ){0,4}(?:kid|boy|girl|child)|parents?)\b',
        r'\b(?:before (?:he|she|they) (?:learned|took up|could)|grew up|used to|once was)\b',
        r'\b(?:trained|raised|taught|learned to|took up|education|apprentice)\b',
    ),
    'disposition': (
        r'\b(?:wanted no part|had no interest|never wanted|would rather|refused|couldn[’\']t care)\b',
        r'\b(?:values?|freedom|follow|power|fight|chose|choice|sacrific\w*|risk\w*)\b',
        r'\b(?:what mattered|whole life|wanted to|dreamed of|felt alive|reminded .{1,25} why)\b',
        r'\b(?:because|instead|even if|nor did|as long as|no matter)\b',
    ),
    'relationships': (
        r'\b(?:friend\w*|mentor|pupil|father|mother|parents?|family|brother|sister|partner)\b',
        r'\b(?:protect\w*|owe\w*|trust\w*|shield\w*|betray\w*|would die for|let .{1,28} down)\b',
        r'\b(?:feared?|furious|afraid|felt|care[ds]?|love[ds]?|hate[ds]?|couldn[’\']t bear)\b',
        r'\b(?:for the first time|but not|rather|had never|always been|until)\b',
    ),
    'turning_points': (
        r'\b(?:for the first time|always been|used to|no longer|before (?:he|she|they) (?:learned|took up))\b',
        r'\b(?:realized|recognized|discovered|felt|learned|understood|intuition)\b',
        r'\b(?:alone|friend\w*|family|parents?|child|kid|trust\w*|afraid|furious)\b',
        r'\b(?:whole life|what mattered|from then on|until then|for years|any more)\b',
        r'\b(?:but not|instead|by the end|never knew|changed)\b',
    ),
}


REFLECTION = re.compile(
    r'\b(?:for the first time|always been|used to|never (?:known|felt|thought)|'
    r'never knew|from now on|whole life|any more|no longer|until then)\b', re.I)
SUBJECT_FOLLOW = re.compile(r'[ \t]+[^\W\d_]')
SUBJECT_LEAD = re.compile(r'\s*(?:(?:before today|until then|now|then|later|but|and)[, ]+)?',re.I)
EPISODE_TIME_LEAD = re.compile(
    r'^\W*(?:from (?:now|then|that (?:day|night|point)) on|at (?:first|last)|'
    r'by then|in the end|before long|once again)\s*,?\s+', re.I)
EXPERIENCE_LEAD = re.compile(
    r'\s*(?:(?:a|an|the|this|that|another)\s+)?'
    r'(?:thought|idea|realization|realisation|notion|memory|possibility)\s+'
    r'(?:struck|hit|occurred to|came to|dawned on)\s+',re.I)


def narrative_subjects(row, *, timed=False, experiences=False):
    text = row['source']['text']
    starts = [sentence['start'] for sentence in sentence_spans(text)]
    blocked = [*row['speech'], *row.get('reporting',())]
    def anchor(start, mark):
        lead = text[start:mark['start']]
        if experiences and EXPERIENCE_LEAD.fullmatch(lead):
            return True
        return (bool(SUBJECT_FOLLOW.match(text,mark['end']))
                and (SUBJECT_LEAD.fullmatch(lead) or timed and EPISODE_TIME_LEAD.fullmatch(lead)))

    return {mark['role'] for mark in row['mentions']
            if any(start<=mark['start'] and anchor(start,mark) for start in starts)
            and not any(span['start']<mark['end'] and mark['start']<span['end'] for span in blocked)}


def ascribed_outlook_bases(row,role,cue, *, verify_reports=False):
    text = row['source']['text']
    narrates = role==row.get('viewpoint',{}).get('speaker') or role in narrative_subjects(row,timed=True)
    bases = set()
    for match in cue.finditer(text):
        if verify_reports and any(part['start']<match.end() and match.start()<part['end']
                                  for part in row.get('unresolved_reports',())):
            continue
        spans = [part for part in row['speech'] if part['start']<match.end() and match.start()<part['end']]
        if not spans and narrates:
            bases.add('narrator_assertion')
        if any(part['speaker']==role and part['basis'] in DIRECT
               and part['start']<=match.start()<match.end()<=part['end'] for part in spans):
            bases.add('self_report')
    return sorted(bases)


def spoken_outlook_sources(rows, role, block_order):
    """Find owned statements of principle and the immediately attached explanation."""
    sources = set()
    previous = None
    for row,weight in rows:
        text = row['source']['text']
        speech = row['speech']
        marks = [mark for mark in speech if weight>=2 and mark['speaker']==role and mark['basis'] in DIRECT]
        owned = [text[mark['start']:mark['end']].strip(' “\"”') for mark in marks]
        if any(OWNED_PRINCIPLE.search(line) for line in owned):
            sources.add(row['id'])
        if (previous and marks and marks[0] is speech[0]
                and row['scene']==previous['scene'] and row['chapter']==previous['chapter']
                and block_order[row['source']['block']]==block_order[previous['source']['block']]+1
                and len(GENERAL_ADVICE.findall(owned[0]))>=2):
            sources.update((previous['id'],row['id']))
        # A general introduction can carry into the very next paragraph. A directive on its own cannot.
        previous = row if marks and marks[-1] is speech[-1] and PRINCIPLE_FRAME.match(owned[-1]) else None
    return sources


def reflection_context(corpus, block_order, *, experiences=False):
    """Retrieve pronoun-led reflections between two named narrative anchors."""
    linked = defaultdict(list)
    subjects = [narrative_subjects(row,experiences=experiences) for row in corpus]

    def nearby(index, step):
        row = corpus[index]
        current = block_order[row['source']['block']]
        for offset in range(1,7):
            candidate = index + offset*step
            if not 0<=candidate<len(corpus):
                break
            neighbor = corpus[candidate]
            if (neighbor['scene']!=row['scene'] or neighbor['chapter']!=row['chapter']
                    or abs(block_order[neighbor['source']['block']]-current)>6):
                break
            if subjects[candidate]:
                return candidate
        return None

    for index,row in enumerate(corpus):
        if subjects[index] or row.get('viewpoint') or not REFLECTION.search(row['source']['text']):
            continue
        left,right = nearby(index,-1),nearby(index,1)
        if left is None or right is None or subjects[left]!=subjects[right] or len(subjects[left])!=1:
            continue
        role, = subjects[left]
        link = {'role':role,'anchors':[corpus[i]['id'] for i in (left,right)]}
        marked = {**row,'narrative_link':link,'id':key([row['id'],link])[:24]}
        linked[role].append((row['id'],marked))
    return linked


def choice_episodes(corpus, block_order):
    """Keep a few independent decisions with the exact narration around each one."""
    candidates = defaultdict(dict)
    subjects = [narrative_subjects(row) for row in corpus]
    speakers = [{mark['speaker'] for mark in row['speech'] if mark['basis'] in DIRECT} for row in corpus]
    signals = []
    for row in corpus:
        source = row['source']['text']
        masked = list(source)
        for span in (*row['speech'], *row.get('reporting',()), *row.get('unresolved_reports',())):
            masked[span['start']:span['end']] = ' '*(span['end']-span['start'])
        narration = ''.join(masked)
        signals.append(tuple({i for i,pattern in enumerate(patterns) if pattern.search(narration)}
                             for patterns in (CHOICE_SIGNALS, RESPONSE_SIGNALS)))
    witnessed = defaultdict(set)
    for index, anchor in enumerate(corpus):
        site = anchor['chapter'], anchor['scene']
        participants = subjects[index] | speakers[index]
        if not participants:
            continue
        for role in participants:
            witnessed[role].add(site)
        position = block_order[anchor['source']['block']]
        neighbors = [i for i in range(max(0,index-5), min(len(corpus),index+6))
                     if (corpus[i]['chapter'],corpus[i]['scene'])==site
                     and abs(block_order[corpus[i]['source']['block']]-position)<=5]
        for center in neighbors:
            choices,_ = signals[center]
            if not choices:
                continue
            window = [i for i in neighbors
                      if min(center-1,index)<=i<=max(center+1,index)]
            responses = set().union(*(signals[i][1] for i in window))
            if not responses:
                continue
            # Do not borrow a named decision from a different actor.
            # An unmarked decision stays unassigned for the source reviewer.
            for role in participants:
                if subjects[center] and role not in subjects[center]:
                    continue
                if any(subjects[i] and role not in subjects[i]
                       for i in range(min(center,index)+1,max(center,index))):
                    continue
                score = (len(choices)+len(responses), len(choices), role in subjects[index],
                         -abs(center-index), -center)
                prior = candidates[role].get(site)
                if prior is None or score>prior[0]:
                    candidates[role][site] = score, [corpus[i] for i in window]
    return {role: [window for _,window in sorted(episodes.values(),key=lambda entry:entry[0],reverse=True)
                   [:min(5, 1+isqrt(len(witnessed[role])))]] for role,episodes in candidates.items()}


def literal_ranges(block):
    """Keep windows contiguous and exclude hidden source rather than shipping it to the worker."""
    hidden = sorted((span['source_start'],span['source_end'])
                    for span in block.locator.get('inline_semantics',()) if span['kind']=='hidden')
    start = 0
    for first,last in [*hidden,(len(block.source),len(block.source))]:
        if start < first:
            text = block.source[start:first]
            edges = [row['end'] for row in sentence_spans(text)] if len(text)>EVIDENCE_CHARS else []
            left = 0
            while len(text)-left > EVIDENCE_CHARS:
                target = left+EVIDENCE_CHARS
                end = max((edge for edge in edges if left<edge<=target),default=left)
                if end==left:
                    blank = text.rfind(' ',left,target)
                    end = blank+1 if blank>left else target
                yield start+left,start+end
                left = end
            if text[left:].strip():
                yield start+left,first
        start = max(start,last)


def attested_explanations(analysis, fragments):
    """Yield the source-owned continuations of a named speaker’s explanation."""
    from .dialogue_context import addressed_owners, compatible, named_roles
    from .dialogue_explanations import _source_paragraph
    from .dialogue_identity import address, normalize_name

    blocks = analysis.document.blocks
    order = analysis.block_order
    for opening,account,pickup,closing in zip(fragments,fragments[1:],fragments[2:],fragments[3:]):
        continuation = account,pickup,closing
        if (opening.get('basis')!='explicit_reporting_clause' or not (speaker:=opening['speaker'])
                or not (mention:=opening.get('mention'))
                or any(row.get('basis')!='enhanced_cast' or row['speaker']!=speaker for row in continuation)):
            continue
        scene = opening['scene']
        head = _source_paragraph((opening,account,pickup),scene,blocks,order,analysis.manual)
        tail = _source_paragraph((closing,),scene,blocks,order,analysis.manual)
        if (not head or not tail or order[tail.block.id]!=order[head.block.id]+1
                or head.before.strip() or head.after.strip() or tail.after.strip()
                or mention['block']!=head.block.id or any(part['block']!=head.block.id for part in head.parts)):
            continue
        first,second,third = head.parts
        if (not first['end']<=mention['start']<mention['end']<=second['start']
                or not EXPLANATION_REPORT.fullmatch(head.text,first['end'],mention['start'])
                or not EXPLANATION_TAG_END.fullmatch(head.text,mention['end'],second['start'])):
            continue
        within = OWN_GESTURE.fullmatch(head.text,second['end'],third['start'])
        across = OWN_GESTURE.fullmatch(tail.before)
        if not within or not across:
            continue
        actor = within['actor'].casefold()
        possessive = {'he':'his','she':'her'}[actor]
        if (across['actor'].casefold()!=actor or any(row['possessor'].casefold()!=possessive for row in (within,across))
                or not compatible(analysis.roles[speaker],actor) or not SELF_REFERENCE.search(head.words(1))
                or not EXPLANATION_PICKUP.match(head.words()) or not SELF_REFERENCE.search(head.words())):
            continue
        names = named_roles(analysis.roles,scene)
        addresses = {normalize_name(name[0]) for row in sentence_spans(tail.words()) if (name:=address(row['text']))}
        if len(addresses)!=1:
            continue
        addressee, = addresses
        listeners = addressed_owners(addressee,names)
        if not listeners and len(addressee.split())==2:
            first = addressee.split()[0]
            # A printed full address can disambiguate the turn without registering a new alias.
            if any(normalize_name(label)==first for label in names):
                listeners = {role for label,role in names.items() if normalize_name(label).split()[:1]==[first]}
        if len(listeners)==1 and speaker not in listeners:
            yield speaker,continuation


def explanation_owners(analysis, fragments):
    return {row['id']:speaker for speaker,continuation in attested_explanations(analysis,fragments)
            for row in continuation}


def reaction_owners(analysis, fragments):
    """Corroborate tentative speech through its narrated actor and separately named reply."""
    from .dialogue_actions import LAUGH_BEFORE_SPEECH, REPORT_NAME
    from .dialogue_analysis import REPORT_VERB
    from .dialogue_context import addressed_owners, compatible, named_roles
    from .dialogue_exchange import SECOND_PERSON
    from .dialogue_explanations import _source_paragraph

    actor = rf'(?P<actor>{REPORT_NAME})'
    tags = [re.compile(rf'[ \t]+{tag}(?:, (?:smiling|grinning|nodding))?\.[ \t]*(?=["“]|$)')
            for tag in (rf'{REPORT_VERB} {actor}',rf'{actor} {REPORT_VERB}')]
    owners = {}
    blocks,order = analysis.document.blocks,analysis.block_order
    for fragment,reply in pairwise(fragments):
        speaker,listener = fragment['speaker'],reply['speaker']
        if (fragment.get('basis')!='enhanced_cast' or fragment.get('reporting_parts')
                or reply.get('basis') not in ('explicit_reporting_clause','enhanced_cast')
                or not speaker or not listener or speaker==listener):
            continue
        scene = fragment['scene']
        lead = _source_paragraph((fragment,),scene,blocks,order,analysis.manual)
        answer = _source_paragraph((reply,),scene,blocks,order,analysis.manual)
        if (not lead or not answer or order[answer.block.id]!=order[lead.block.id]+1
                or lead.after.strip() or answer.before.strip() or '?' not in lead.words()
                or '?' not in answer.words() or not SECOND_PERSON.search(lead.words())):
            continue
        beats = [row['text'].strip() for row in sentence_spans(lead.before)]
        if (len(beats)!=3 or not (laugh:=LAUGH_BEFORE_SPEECH.fullmatch(beats[0]))
                or not (done:=COMPLETED_ACTION.fullmatch(beats[1]))
                or not (stowed:=PUT_AWAY.fullmatch(beats[2]))):
            continue
        pronoun = done['actor'].casefold()
        if (stowed['actor']!=done['actor'] or stowed['possessive']!={'he':'his','she':'her'}[pronoun]
                or not compatible(analysis.roles[speaker],pronoun)):
            continue
        if not (tag:=next((match for pattern in tags if (match:=pattern.match(answer.after))),None)):
            continue
        names = named_roles(analysis.roles,scene)
        if (addressed_owners(laugh['actor'],names)=={speaker}
                and addressed_owners(tag['actor'],names)=={listener}):
            owners[fragment['id']] = speaker
    return owners


def scan(analysis, whole_edition=False, *, viewpoint_evidence=False, exact_named_subjects=False,
         authored_quotations=False, verify_ownership=False, verify_reporting=False, scope_actions=False,
         verify_explanations=False, verify_reactions=False, bind_indefinite_references=False):
    from .cast_analysis import weak_context
    from .dialogue_identity import in_scene, nominal_reference, scene_scope
    from .full_cast import NARRATOR

    roles = analysis.roles
    discovery = analysis.discovery
    uncertain = ({fragment['id'] for fragment in discovery['quotation_fragments'] if weak_context(fragment)}
                 if verify_ownership else set())
    by_name = defaultdict(set)
    indefinite = set()
    for role,row in roles.items():
        if role!=NARRATOR:
            for name in {row['label'],*row.get('aliases',())}-{role}:
                by_name[name.casefold()].add(role)
                if bind_indefinite_references and nominal_reference(name) and INDEFINITE_REFERENCE.match(name):
                    indefinite.add((role,name.casefold()))
    references = {(mark['entity'],mark['block'],mark['start'],mark['end'])
                  for mark in discovery['mentions']} if indefinite else set()
    names = sorted(by_name,key=lambda name:(-len(name),name))
    pattern = re.compile(r'(?<!\w)(?:'+'|'.join(map(re.escape,names))+r')(?!\w)',re.I) if names else None
    proper = set()
    if exact_named_subjects:
        from .dialogue_identity import person_name

        proper = {name.casefold() for row in roles.values() for name in (row['label'],*row.get('aliases',()))
                  if person_name(name) and len(name.split())==1}
    if not whole_edition and not pattern and not analysis.manual and not analysis.document.metadata.get('authored_speakers'):
        return {}, []

    quotes = defaultdict(list)
    unresolved_reports = defaultdict(set)
    action_context = defaultdict(list)
    fragments = discovery['quotation_fragments']
    explanations = explanation_owners(analysis,fragments) if verify_ownership and verify_explanations else {}
    reactions = reaction_owners(analysis,fragments) if verify_ownership and verify_reactions else {}
    action_turns = {row['turn'] or row['id'] for row in fragments if row.get('narrated_actions')} if scope_actions else set()
    for fragment in fragments:
        if use:=fragment.get('narrative_use'):
            if use['kind']=='unconfirmed_report':
                for part in fragment['parts']:
                    quotes[part['block']].append({'start':part['start'],'end':part['end'],
                        'speaker':None,'basis':'unverified_dialogue'})
            continue
        turn = fragment['turn'] or fragment['id']
        if turn in action_turns:
            for part in (*fragment['parts'],*fragment.get('reporting_parts',())):
                action_context[part['block']].append({'start':part['start'],'end':part['end'],'turn':turn})
        basis = ('performed_text' if 'spoken_form' in fragment else
                 'unverified_dialogue' if verify_ownership else 'unassigned_quotation')
        for part in fragment['parts']:
            quotes[part['block']].append({'start':part['start'],'end':part['end'],
                'speaker':None,'basis':basis})
        if verify_reporting and (fragment['speaker'] is None or fragment.get('basis')=='enhanced_cast'
                                 and fragment['id'] not in explanations
                                 or fragment['id'] in uncertain):
            for part in fragment.get('reporting_parts',()):
                unresolved_reports[part['block']].add((part['start'],part['end']))
    index = defaultdict(dict)
    corpus = []
    previous = None
    previous_targets = set()
    for block in analysis.document.blocks:
        if block.issue or block.role!='body':
            previous,previous_targets = None,set()
            continue
        scene = discovery['block_scenes'][block.id]
        viewpoint = (discovery['viewpoints'].get(discovery['frames_by_scene'][scene])
                     if viewpoint_evidence else None)
        original = block.source
        spans = [*quotes.get(block.id,()),*analysis.source_spans(block)]
        performed = [row for row in quotes.get(block.id,()) if row['basis']=='performed_text']
        citations = []
        if authored_quotations:
            if origin:=block.locator.get('tei_quotation'):
                citations.append({'start':0,'end':len(original),'source':origin})
            else:
                citations.extend({'start':span['source_start'],'end':span['source_end'],
                                  'source':span['quotation_source']}
                                 for span in block.locator.get('inline_semantics',())
                                 if span['kind']=='tei_quotation')
        performed.extend(citations)
        reporting = [row for row in spans if row['basis']=='reporting_clause'] if exact_named_subjects else []
        # Use the same precedence as the spoken projection. Narrator reporting
        # clauses may overlap unknown quotation ranges but cannot turn them into facts.
        edges = sorted({value for row in (*spans,*citations) for value in (row['start'],row['end'])})
        speech = []
        actions = []
        for left,right in zip(edges,edges[1:]):
            owner = next((row for row in reversed(spans) if row['start']<=left<right<=row['end']
                          and (row.get('speaker')!=NARRATOR or row.get('basis') in ('manual','narrated_action'))),None)
            if owner and owner.get('basis')=='narrated_action':
                if scope_actions and owner.get('action_turn'):
                    actions.append({'start':left,'end':right,'turn':owner['action_turn'],
                                    'actor':owner['action_actor']})
                continue
            quoted = any(row['start']<=left<right<=row['end'] for row in performed)
            if owner is not None or quoted:
                speaker = owner.get('speaker') if owner else None
                basis = 'performed_text' if quoted else owner.get('basis','authored')
                if basis=='enhanced_cast' and speaker is not None and explanations.get(owner.get('fragment'))==speaker:
                    basis = EXPLANATION_SPEECH
                if basis=='enhanced_cast' and speaker is not None and reactions.get(owner.get('fragment'))==speaker:
                    basis = REACTION_SPEECH
                if verify_ownership and (basis=='enhanced_cast' or owner and owner.get('fragment') in uncertain):
                    speaker,basis = None,'unverified_dialogue'
                if authored_quotations and basis=='tei_who':
                    basis = 'tei_speech'
                if owner and (shared:=owner.get('shared_dialogue')):
                    speech.extend({'start':left,'end':right,'speaker':member['speaker'],'basis':basis}
                                  for member in shared['members'])
                    continue
                if speech and speech[-1]['end']==left and (speech[-1]['speaker'],speech[-1]['basis'])==(speaker,basis):
                    speech[-1]['end'] = right
                else:
                    speech.append({'start':left,'end':right,'speaker':speaker,'basis':basis})
        windows = []
        targets = set()
        for start,end in literal_ranges(block):
            part = source_part(analysis.blocks,{'block':block.id,'start':start,'end':end})
            if not part or not part['text'].strip():
                continue
            markings = [{**mark,'start':max(mark['start'],start)-start,'end':min(mark['end'],end)-start}
                        for mark in speech if mark['start']<end and start<mark['end']]
            mentions = []
            for match in pattern.finditer(part['text']) if pattern else ():
                if match[0].islower() and match[0].casefold() in proper:
                    continue
                if verify_ownership and any(mark['basis']=='unverified_dialogue'
                    and mark['start']<match.end() and match.start()<mark['end'] for mark in markings):
                    continue
                eligible = [role for role in by_name.get(match[0].casefold(),())
                            if in_scene(scene_scope(roles[role]),scene)
                            # An indefinite reporting label identifies its exact
                            # source participant, not every later use of the word.
                            # Reuse the existing identity graph; "one by one"
                            # and "another day" do not introduce that speaker.
                            and ((role,match[0].casefold()) not in indefinite
                                 or (role,block.id,start+match.start(),start+match.end()) in references)]
                if len(eligible)==1:
                    mentions.append({'role':eligible[0],'start':match.start(),'end':match.end()})
            row = {'source':part,'chapter':block.locator.get('chapter_id') or block.chapter,
                   'scene':scene,'mentions':mentions,'speech':markings}
            for name,spans_in_block in (('narrated_actions',actions),('action_context',action_context.get(block.id,()))):
                if scoped := [{**mark,'start':max(start,mark['start'])-start,'end':min(end,mark['end'])-start}
                              for mark in spans_in_block if mark['start']<end and start<mark['end']]:
                    row[name] = scoped
            reports = [{'start':max(first,start)-start,'end':min(last,end)-start}
                       for first,last in sorted(unresolved_reports.get(block.id,()))
                       if first<end and start<last]
            if reports:
                row['unresolved_reports'] = reports
            if sources := [item['source'] for item in citations if item['start']<end and start<item['end']]:
                row['quotation_sources'] = sources
            if reporting:
                row['reporting'] = [{'start':max(mark['start'],start)-start,'end':min(mark['end'],end)-start}
                                    for mark in reporting if mark['start']<end and start<mark['end']]
            if viewpoint:
                row['viewpoint'] = {'speaker':viewpoint['speaker'],'source':viewpoint['evidence'][0]['source']}
            row['id'] = key(row)[:24]
            windows.append(row)
            if whole_edition:
                corpus.append(row)
            named = {mark['role'] for mark in mentions}
            narrated_names = {mark['role'] for mark in mentions if not any(
                span['start']<mark['end'] and mark['start']<span['end'] for span in markings)
            } if exact_named_subjects else named
            owned = {mark['speaker'] for mark in markings if mark['speaker'] in roles}-{NARRATOR}
            direct = {mark['speaker'] for mark in markings if mark['basis'] in DIRECT}&owned
            for role in named|owned:
                index[role][row['id']] = (row,3 if role in direct else 2 if role in narrated_names else 1)
            targets.update(named|direct)
        if previous and windows and previous[-1]['scene']==scene:
            # Keep neighboring narration available as context when the author
            # carries on with pronouns. It carries no automatic ownership.
            for role in targets:
                row = previous[-1]
                index[role].setdefault(row['id'],(row,0))
            for role in previous_targets:
                row = windows[0]
                index[role].setdefault(row['id'],(row,0))
        previous,previous_targets = windows,targets
    return index,corpus


def preceding_narration(corpus,block_order):
    """Retain one neighboring source window, without assigning its subject."""
    result={}
    for prior,row in zip(corpus,corpus[1:]):
        if (prior['chapter']!=row['chapter'] or prior['scene']!=row['scene']
                or block_order[row['source']['block']]-block_order[prior['source']['block']] not in (0,1)):
            continue
        if any(not any(s['start']<mark['end'] and mark['start']<s['end'] for s in prior['speech'])
               for mark in prior['mentions']):
            result[row['id']]=prior
    return result


def contextual_narration(evidence,preceding):
    """Keep context attached to its passage even when claim windows split."""
    result=[]
    for row in evidence:
        source=row['source']['text']
        masked=list(source)
        for span in (*row['speech'],*row.get('unresolved_reports',())):
            masked[span['start']:span['end']]=' '*(span['end']-span['start'])
        if (prior:=preceding.get(row['id'])) and re.search(r'\b(?:he|she|his|her|they|their|them|it|its)\b',
                                                          ''.join(masked),re.I):
            row={**row,'preceding_narration':prior,'id':key([row['id'],prior])[:24]}
        result.append(row)
    return result


def evidence_index(analysis):
    return scan(analysis)[0]


def occurrence_id(row):
    source = row['source']
    return key([source[field] for field in ('block','start','end','sha256')])


def introductory_context(rows,role,block_order, *, require_formation=True):
    """Keep identity evidence next to the first strongly owned introduction."""
    for index,(row,_) in enumerate(rows):
        if not any(mark['speaker']==role and mark['basis']=='self_introduction' for mark in row['speech']):
            continue
        if index:
            prior,weight = rows[index-1]
            if (not weight and row['scene']==prior['scene']
                    and block_order[row['source']['block']]-block_order[prior['source']['block']]==1
                    and (not require_formation or FORMATION_CONTEXT.search(prior['source']['text']))):
                return index-1
        break
    return None


def narrated_introduction(analysis,role,prior,anchor):
    """Resolve one adjacent narrated subject through the source-owned name reveal."""
    from .dialogue_analysis import quotations, visible_source

    previous = prior['source']
    current = anchor['source']
    initial = anchor['speech'][0]
    if (current['start'] or initial['speaker']!=role or initial['basis']!='self_introduction'
            or current['text'][:initial['start']].strip()):
        return None
    fragment = next((row for row in analysis.discovery['quotation_fragments']
                     if row['speaker']==role and row.get('basis')=='self_introduction'
                     and row['parts'][0]['block']==current['block']
                     and row['parts'][0]['start']==initial['start']),None)
    if not fragment or not (nominal := REPORTING_NOUN.fullmatch(fragment['surface_label'])):
        return None
    report = fragment['mention']
    identity = fragment['identity_evidence']['source']
    if any(part['block']!=current['block'] or not current['start']<=part['start']<part['end']<=current['end']
           for part in (report,identity)):
        return None
    text = visible_source(analysis.blocks[previous['block']])
    quoted = quotations(text)
    if quoted.quotations or quoted.unresolved or prior['speech']:
        return None
    noun = nominal['head'].casefold()
    head = re.escape(noun)
    plural = re.escape(PLURALS.get(noun,noun+'s'))
    mentions = list(re.finditer(rf'\b(?:{head}|{plural})\b',text,re.I))
    if len(mentions)!=1:
        return None
    modifier = r"(?!and\b|or\b|the\b|a\b|an\b|his\b|her\b|their\b|its\b|my\b|our\b|your\b)[^\W\d_]+(?:[-’'][^\W\d_]+)*"
    description = re.compile(rf'\ban? (?:{modifier} ){{0,3}}{head}\b',re.I)
    if not (named := description.search(text)):
        return None
    sentence = next((row for row in sentence_spans(text) if row['start']<=named.start()<row['end']),None)
    if sentence is None:
        return None
    prefix = text[sentence['start']:named.start()]
    if (prefix.strip() and not APPOSITIVE_SUBJECT.fullmatch(prefix)
            or SUBJECT_LEAVES.search(text,named.end()) or PARTICIPANT_CHANGE.search(text,named.end())):
        return None
    if not previous['start']<=named.start()<named.end()<=previous['end']:
        return None
    relative = previous['start']
    link = {'role':role,'report':report,'name':identity,'start':named.start()-relative,'end':named.end()-relative}
    if (age := AGE_BOUND.match(text,named.end())) and age.end()<=previous['end'] and not (age['looks'] and age['death']):
        link.update(end=age.end()-relative,
                    age={'upper_bound':int(age['years']),'at':'death' if age['death'] else 'introduction',
                         'basis':'appearance' if age['looks'] else 'estimate'})
    elif (age := AGE_STATED.match(text,named.end())) and age.end()<=previous['end'] and (age['stated'] or not age['death']):
        link.update(end=age.end()-relative,
                    age={'years':int(age['years']),'at':'death' if age['death'] else 'introduction',
                         'basis':'stated' if age['stated'] else 'appearance_estimate'})
    return link


def authored_formation(row, role):
    """Find an explicit formation cue governed by the target's narrated name."""
    text = row['source']['text']
    protected = (*row['speech'], *row.get('reporting', ()), *row.get('unresolved_reports', ()))
    for mention in row['mentions']:
        if mention['role']!=role:
            continue
        if found := NAMED_FORMATION.match(text,mention['end']):
            if not any(part['start']<found.end() and mention['start']<part['end']
                       for part in protected):
                return True
    return False


def reported_formation(row, role, *, coordinated=False):
    """Return exact witnesses for explicitly owned background accounts."""
    source = row['source']['text']
    reports = []
    for mark in row['speech']:
        if mark['speaker']!=role or mark['basis'] not in DIRECT:
            continue
        words = source[mark['start']:mark['end']]
        arrival = None
        for sentence in sentence_spans(words):
            line = sentence['text'].lstrip('“”" ')
            span = {'start':mark['start']+sentence['start'],'end':mark['start']+sentence['end']}
            if REPORTED_FORMATION.match(line):
                reports.append({**span,'scope':'identity'})
            elif REPORTED_ORIGIN.match(line):
                arrival = {**span,'scope':'event'}
            elif arrival and REPORTED_CONNECTION.match(line):
                reports.extend((arrival,{**span,'scope':'narrative_phase'}))
                arrival = None
            elif coordinated and FORMATION_ACCOUNT_LEAD.match(line):
                from .cast_origin import specific_place

                for match in REPORTED_FORMATION.finditer(line):
                    prefix = line[:match.start()]
                    if (not FORMATION_CLAUSE_JOIN.search(prefix)
                            or FORMATION_ACCOUNT_FRAME.search(prefix) or '?' in line):
                        continue
                    if place:=specific_place(line,match.end()):
                        if any(frame.lastgroup=='condition' for frame in
                               FORMATION_ACCOUNT_FRAME.finditer(line[place[1]:])):
                            continue
                        # Keep the exact volunteered clause. Other facts in the
                        # same passage still belong to ordinary extraction.
                        offset = span['start']+words[sentence['start']:sentence['end']].index(line)
                        reports.append({'start':offset+match.start(),'end':offset+place[1],
                                        'scope':'identity','partial':True})
    return reports


def retrieve(rows, cue_pattern, count, *, context_index=None, link_anchor=False, prefer_owned=False,
             formation_role=None, signals=(), retain_self_reports=False, coordinated_formation=False):
    """Mix early, late, relevant and nearby evidence across the actual edition."""
    anchors = [index for index,(_,weight) in enumerate(rows) if weight]
    if prefer_owned:
        anchors = [index for index in anchors if rows[index][1]>=2] or anchors
    seen = set()
    if not anchors:
        return []
    formation = []
    if formation_role is not None:
        formation = [i for i,(row,weight) in enumerate(rows)
                     if weight>=2 and authored_formation(row,formation_role)][:2]
    if formation:
        signals = ()
    preserve_opening = not signals or (context_index is None and formation_role is not None)
    chosen = [anchors[0]] if preserve_opening else []
    if not signals and anchors[-1]!=anchors[0]:
        chosen.append(anchors[-1])
    if context_index is not None:
        chosen.append(context_index)
        if link_anchor and context_index+1 not in chosen:
            chosen.append(context_index+1)
    if formation:
        # Keep exact authored background and its checkpoint binding.
        available = max(0,count-len(chosen))
        chosen.extend([i for i in formation if i not in chosen][:available])
    if retain_self_reports and len(chosen)<count:
        report = next((i for i,(row,weight) in enumerate(rows)
                       if i not in chosen and weight>=2 and reported_formation(
                           row,formation_role,coordinated=coordinated_formation)),None)
        if report is not None:
            chosen.append(report)
    for index in chosen:
        seen.add((rows[index][0]['chapter'],rows[index][0]['scene']))
    cue = re.compile(cue_pattern,re.I) if cue_pattern else None
    patterns = [re.compile(signal,re.I) for signal in signals]
    matching = [sum(bool(pattern.search(row['source']['text'])) for pattern in patterns)
                + bool(row.get('narrative_link')) for row,_ in rows] if patterns else None
    for _ in range(min(count,len(rows))-len(chosen)):
        index = max((i for i in range(len(rows)) if i not in chosen),key=lambda i:(
            matching[i] if matching is not None else bool(cue and cue.search(rows[i][0]['source']['text'])),
            (rows[i][0]['chapter'],rows[i][0]['scene']) not in seen,
            rows[i][1],min((abs(i-j) for j in chosen),default=0),-i))
        chosen.append(index)
        seen.add((rows[index][0]['chapter'],rows[index][0]['scene']))
    return [rows[index][0] for index in sorted(chosen)]


def source_card(analysis, source, mentions=()):
    block = analysis.blocks[source['block']]
    return {'source':source,'chapter':block.locator.get('chapter_id') or block.chapter,
            'scene':analysis.discovery['block_scenes'][block.id],'speech':[],'mentions':list(mentions)}


def described_actions(analysis):
    """Retain the exact observed action when the interrupted speaker is known."""
    groups = analysis.discovery.get('narrated_action_groups')
    if not groups:
        return {}
    found = defaultdict(list)
    for fragment in analysis.discovery['quotation_fragments']:
        role = fragment['speaker']
        if role not in analysis.roles or fragment.get('basis') not in DIRECT:
            continue
        for parts in groups.get(fragment['id'],()):
            if any(part['start']<row['end'] and row['start']<part['end']
                   for part in parts for row in analysis.manual.get(part['block'],())):
                continue
            cards = [source_card(analysis,source_part(analysis.blocks,part)) for part in parts]
            found[role].append([{**row,'id':key(row)[:24]} for row in cards])
    return found


def associated_voice_observations(analysis):
    """Keep a narrated voice observation with its independently owned utterance."""
    from .cast_descriptions import VOICE_WORDS
    from .dialogue_analysis import visible_source
    from .full_cast import authored_ownership

    lead = re.compile(rf'^\s*The voice (?:was|is|sounded) '
                      rf'(?:(?:very|so|rather|almost|quite) )?(?:high|low|{VOICE_WORDS})\b',re.I)
    reassigned = re.compile(r"\b(?:not|never|another|different|recording|imitat\w*|impersonat\w*|"
                            r"pretend\w*|wasn['’]t|isn['’]t)\b",re.I)
    by_block = defaultdict(list)
    for fragment in analysis.discovery['quotation_fragments']:
        for part in fragment['parts']:
            by_block[part['block']].append(fragment)
    found = defaultdict(list)
    scenes = analysis.discovery['block_scenes']
    for spoken,description in pairwise(analysis.document.blocks):
        fragments = by_block.get(spoken.id,())
        if (len(fragments)!=1 or description.role!='body' or spoken.role!='body'
                or description.issue or spoken.issue or len(spoken.source)>EVIDENCE_CHARS
                or scenes.get(spoken.id) is None or scenes[spoken.id]!=scenes.get(description.id)
                or (spoken.locator.get('chapter_id') or spoken.chapter)!=(
                    description.locator.get('chapter_id') or description.chapter)
                or description.id in analysis.manual or spoken.id in analysis.manual
                or by_block.get(description.id) or any(authored_ownership(description.source,description.locator))):
            continue
        fragment, = fragments
        role = fragment.get('speaker')
        if (role not in analysis.roles or role=='narrator' or fragment.get('kind')!='dialogue'
                or fragment.get('basis') not in ('explicit_reporting_clause','direct_attribution','verified_cast_report')
                or fragment.get('narrative_use') or fragment.get('spoken_form') or len(fragment['parts'])!=1):
            continue
        part, = fragment['parts']
        sentence = next(iter(sentence_spans(description.source)),None)
        if (part['end']!=len(spoken.source.rstrip()) or not sentence or not lead.match(sentence['text'])
                or len(sentence['text'])>EVIDENCE_CHARS or reassigned.search(sentence['text'])
                or visible_source(spoken)!=spoken.source or visible_source(description)!=description.source):
            continue
        if fragment['basis']=='verified_cast_report' and not any(
                witness['block']==description.id and witness['start']<=sentence['start']
                and sentence['end']<=witness['end']
                for witness in fragment.get('attribution_witness',{}).get('parts',())):
            continue
        start,end = sentence['start'],sentence['end']
        raw = description.source[start:end]
        start += len(raw)-len(raw.lstrip())
        end -= len(raw)-len(raw.rstrip())
        source = source_part(analysis.blocks,{'block':spoken.id,'start':0,'end':len(spoken.source)})
        anchor = source_card(analysis,source)
        anchor['speech'] = [{'speaker':role,'start':part['start'],'end':part['end'],'basis':fragment['basis']}]
        anchor['id'] = key(anchor)[:24]
        source = source_part(analysis.blocks,{'block':description.id,'start':start,'end':end})
        cue = source_card(analysis,source)
        cue['associated_speech'] = {'speaker':role,'turn':fragment['id'],'evidence':anchor['id'],
                                    'source':anchor['source'],'start':part['start'],'end':part['end']}
        cue['id'] = key(cue)[:24]
        found[role].append([anchor,cue])
    return found


def named_windows(analysis, role, group, descriptions):
    """Retain compact exact descriptions even in a crowded retrieval window."""
    dimensions = {'formation':{'presentation','body','age','age_years','accent'},
                  'voice_and_phases':{'register','texture','accent'},
                  'character':{'presentation','register','texture','body','age','age_years','accent'}}
    chosen = set()

    for clue in descriptions:
        if analysis.source_voice_fit>=11 and clue['scope']=='possessive_action':
            # The possessor helps establish vocal presentation. Its action is
            # already available in the narrative and supplies no lasting trait.
            continue
        dimension,value = clue['dimension'],clue['value']
        if dimension not in dimensions.get(group,()) or (dimension,value) in chosen:
            continue
        chosen.add((dimension,value))
        source = clue['source']
        row = source_card(analysis,source,[{'role':role,'start':0,'end':len(source['text'])}])
        fact = {field:clue[field] for field in ('dimension','value','description')}
        if related := clue.get('related_sources'):
            proof = [source_card(analysis,span) for span in related]
            fact['support'] = [key(span)[:24] for span in proof]
            for related_row,identifier in zip(proof,fact['support'],strict=True):
                yield {**related_row,'id':identifier}
        row['named_description'] = fact
        yield {**row,'id':key(row)[:24]}


def narrated_description_rows(rows, role):
    """Retain named descriptions as model evidence, independently of topic keywords.

    This is retrieval, not a typed character fact or a speaker assignment. The
    normal claim review still establishes the described subject and scope.
    """
    for row,weight in rows:
        if weight<2:
            continue
        text=row['source']['text']
        spoken=[*row['speech'],*row.get('unresolved_reports',())]
        for mark in row['mentions']:
            if mark['role']!=role or any(mark['start']<s['end'] and s['start']<mark['end'] for s in spoken):
                continue
            end=mark['end']
            for _ in range(3):
                if not (word:=NAME_CONTINUATION.match(text,end)) or not word[1][0].isupper():
                    break
                end=word.end()
            if DESCRIPTION_APPOSITION.match(text,end):
                yield row
                break


def dossier_questions(revision):
    """Share the extraction topics with semantic retrieval at the same evidence revision."""
    questions = PORTRAYAL_QUESTIONS if revision>=13 else QUESTIONS
    if revision>=16:
        facets,question = CHARACTERIZATION
        if revision>=21:
            question += CONTINUITY_QUESTION
        questions = {**questions,'characterization':(facets,None,question)}
    if revision>=54:
        questions = {group:((('disposition',*facets) if group in ('disposition','characterization') else facets),
                            cue,question) for group,(facets,cue,question) in questions.items()}
    return questions


def packets(analysis, context, semantic=None, *, role_evidence_revision=0):
    from .cast_claims import (PORTRAYAL_SCOPE_FACETS, claim_scope_needed, continued_qualities, has_role_narration,
                              motive_ownership_needed, narrated_followthrough_needed, narrated_subject_needed,
                              pronoun_bridge_needed, context_bridge_needed)
    from .dialogue_identity import in_scene, scene_scope

    questions = dossier_questions(role_evidence_revision)
    if role_evidence_revision>=16:
        characterization_signals = (CHARACTERIZATION_SIGNALS+CONTINUITY_SIGNALS
                                    if role_evidence_revision>=21 else CHARACTERIZATION_SIGNALS)
        if role_evidence_revision>=51:
            characterization_signals += PRESENTATION_SIGNALS
        characterization_cue = re.compile('|'.join(characterization_signals),re.I)
    outlook_cue = re.compile('|'.join(OUTLOOK_SIGNALS),re.I) if role_evidence_revision>=30 else None
    general_facets = tuple(dict.fromkeys(facet for group,_,_ in QUESTIONS.values() for facet in group))
    if role_evidence_revision>=54:
        general_facets = ('disposition',*general_facets)
    labels_by_role = {identifier:record['label'] for identifier,record in analysis.roles.items()}
    # Keep the evidence IDs of earlier saved dossiers stable during playback and repair.
    named_subjects = role_evidence_revision>=3
    actions = described_actions(analysis) if role_evidence_revision>=10 else {}
    voice_observations = associated_voice_observations(analysis) if role_evidence_revision>=70 else {}
    attached,corpus = scan(analysis, bool(semantic) or role_evidence_revision>=13,
                           viewpoint_evidence=named_subjects or bool(semantic and semantic.get('revision',0)>=3),
                           exact_named_subjects=named_subjects,authored_quotations=role_evidence_revision>=4,
                           verify_ownership=role_evidence_revision>=5,verify_reporting=role_evidence_revision>=6,
                           scope_actions=role_evidence_revision>=10,verify_explanations=role_evidence_revision>=35,
                           verify_reactions=role_evidence_revision>=39,
                           bind_indefinite_references=role_evidence_revision>=71)
    catalog = {occurrence_id(row):row for row in corpus}
    preceding = preceding_narration(corpus,analysis.block_order) if role_evidence_revision>=68 else {}
    contexts = (reflection_context(corpus,analysis.block_order,experiences=role_evidence_revision>=38)
                if role_evidence_revision>=13 else {})
    episodes = choice_episodes(corpus,analysis.block_order) if role_evidence_revision>=28 else {}
    context_cards = {row['id']:row for row in corpus} if contexts else {}
    if semantic:
        from .cast_embeddings import match_ranks
        ranked = match_ranks(analysis,semantic)
    else:
        ranked = {}
    descriptions = dict(analysis.named_descriptions) if role_evidence_revision>=3 else {}
    if role_evidence_revision>=8:
        for role,rows in analysis.named_bodies.items():
            descriptions[role] = [*descriptions.get(role,()),*rows]
    if role_evidence_revision>=65:
        from .cast_voice_evidence import REPORTED

        for role,rows in getattr(analysis,'reviewed_source_pronunciation',{}).items():
            for witness in rows:
                if witness['authority']=='explicit_voice' and (match:=REPORTED.match(witness['source']['text'])):
                    descriptions[role] = [*descriptions.get(role,()),{
                        'scope':'recurring_voice_description','dimension':'accent','value':match['accent'],
                        'description':match['accent'],'source':witness['source']}]
    role_ids = attached.keys() | ranked.keys() | descriptions.keys() | voice_observations.keys()
    discovery = bool(semantic and semantic.get('purpose')=='additional_evidence')
    ranked_owned_source = discovery and semantic.get('rank_revision',0)>=2
    for role in sorted(role_ids):
        entries = attached.get(role,{})
        rows = sorted(entries.values(),key=lambda entry:(analysis.block_order[entry[0]['source']['block']],
                                                       entry[0]['source']['start']))
        hits_by_group = ranked.get(role,{})
        linked_hits = {}
        if discovery:
            baseline = {occurrence_id(row) for row,weight in rows if weight}
            # A role already linked to the source can still have important
            # passages outside the lexical sample of a large edition.
            if ranked_owned_source:
                established = [row for row,weight in rows if weight>=2]
                if len({(row['chapter'],row['scene']) for row in established})>1:
                    witnessed = {occurrence_id(row) for row in established}
                    linked_hits = {group:[hit for hit in hits if hit.get('channel')=='linked'
                                          and hit['id'] in witnessed] for group,hits in hits_by_group.items()}
            hits_by_group = {group:[hit for hit in hits if hit.get('channel')=='open' and hit['id'] in catalog
                                   and hit['id'] not in baseline]
                             for group,hits in hits_by_group.items()}
        expanded = any(hits_by_group.values()) if discovery else role in ranked
        # Large roles get separate topical passes. Smaller ones can share a
        # single pass while whole-book retrieval still looks beyond their first line.
        count = min(8,max(4,context//960))
        groups = questions if expanded or len(rows)>min(5,count) else {'character':(general_facets,None,
            'What does the evidence establish about this person, their voice or their behavior with others?')}
        introduction = (introductory_context(rows,role,analysis.block_order,require_formation=role_evidence_revision<2)
                        if role_evidence_revision>=1 else None)
        link = (narrated_introduction(analysis,role,rows[introduction][0],rows[introduction+1][0])
                if role_evidence_revision>=2 and introduction is not None else None)
        if introduction is not None and not link and not FORMATION_CONTEXT.search(rows[introduction][0]['source']['text']):
            introduction = None
        groups = [(group, question, None) for group, question in groups.items()]
        outlook = [(row,weight) for row,weight in rows if weight>=2 and outlook_cue
                   and outlook_cue.search(row['source']['text'])
                   and has_role_narration(row,role,outside_dialogue=True)]
        if role_evidence_revision>=31:
            outlook_bases = {row['id']:bases for row,weight in rows if weight>=2
                             and outlook_cue.search(row['source']['text'])
                             and (bases:=ascribed_outlook_bases(
                                 row,role,outlook_cue,verify_reports=role_evidence_revision>=32))}
            if role_evidence_revision>=36:
                for identifier in spoken_outlook_sources(rows,role,analysis.block_order):
                    outlook_bases[identifier] = sorted(set(outlook_bases.get(identifier,()))|{'self_report'})
            ascribed = [(row,weight) for row,weight in rows if row['id'] in outlook_bases]
            if ascribed:
                groups.append(('outlook',(('wants_and_costs',),None,FOCUSED_OUTLOOK_QUESTION),None))
        groups.extend(('choices_and_responses',
                       (('wants_and_costs','relationships','public_mask'),None,CHOICE_QUESTION), window)
                      for window in episodes.get(role,()))
        if role_evidence_revision>=53:
            portrayal_descriptions=list(narrated_description_rows(rows,role))
            size=max(1,min(4,context//1400))
            facets = (('disposition',*CHARACTERIZATION[0]) if role_evidence_revision>=54 else CHARACTERIZATION[0])
            groups.extend(('characterization',(facets,None,NARRATED_DESCRIPTION_QUESTION),
                           portrayal_descriptions[start:start+size])
                          for start in range(0,len(portrayal_descriptions),size))
        groups.extend(('voice_and_phases',questions['voice_and_phases'],window)
                      for window in voice_observations.get(role,()))
        for group,(wanted,cue,prompt),episode in groups:
            # Preserve the raw observation and its owner as one compact source
            # window; the existing general packets already carry retrieved context.
            voice_observation = bool(episode and any(row.get('associated_speech') for row in episode))
            candidates = rows
            signals = PORTRAYAL_SIGNALS.get(group,()) if role_evidence_revision>=13 else ()
            if group=='characterization':
                outlook_ids = {row['id'] for row,_ in outlook}
                candidates = [(row,weight) for row,weight in rows
                              if weight>=2 and (row['id'] in outlook_ids or characterization_cue.search(row['source']['text']))]
                signals = characterization_signals
                if outlook:
                    signals += OUTLOOK_SIGNALS
                    prompt += OUTLOOK_QUESTION
            if group=='outlook':
                candidates,signals = ascribed,OUTLOOK_SIGNALS
            if group in ('relationships','turning_points') and role in contexts:
                additions = dict(contexts[role])
                candidates = [entry for entry in rows if entry[0]['id'] not in additions]
                candidates += [(row,0) for row in additions.values()]
                candidates.sort(key=lambda entry:(analysis.block_order[entry[0]['source']['block']],
                                                  entry[0]['source']['start']))
            context_index = introduction if group in ('formation','character') else None
            retain_self_reports = role_evidence_revision>=18 and group in ('formation','character')
            evidence = episode[:] if episode is not None else retrieve(
                candidates,cue,min(3,count) if group=='outlook' else count,
                context_index=context_index,link_anchor=bool(link),
                prefer_owned=named_subjects and group in ('formation','voice_and_phases'),
                formation_role=role if role_evidence_revision>=11
                and group in ('formation','character') else None,
                signals=signals,retain_self_reports=retain_self_reports,
                coordinated_formation=role_evidence_revision>=66)
            reported = {row['id']:witnesses for row in evidence if retain_self_reports
                        and not authored_formation(row,role) and (witnesses:=reported_formation(row,role))}
            existing = {row['id'] for row in evidence}
            for row in evidence[:]:
                for identifier in row.get('narrative_link',{}).get('anchors',()):
                    if identifier not in existing:
                        evidence.append(context_cards[identifier])
                        existing.add(identifier)
            remaining = max(3,context//768)
            owned_remaining = (remaining+1)//2
            for hit in (() if voice_observation else (*linked_hits.get(group,()),*hits_by_group.get(group,()))):
                if semantic and semantic.get('rank_revision') and remaining==0:
                    break
                if ranked_owned_source and hit.get('channel')=='linked' and not owned_remaining:
                    continue
                row = catalog.get(hit['id'])
                if row is None or row['id'] in existing:
                    continue
                named = {mark['role'] for mark in row['mentions']}
                spoken = {mark['speaker'] for mark in row['speech'] if mark['speaker'] in labels_by_role}
                if (not in_scene(scene_scope(analysis.roles[role]),row['scene'])
                        or role not in (named|spoken) and (named|spoken)-{'narrator'}):
                    continue
                existing.add(row['id'])
                remaining -= 1
                if hit.get('channel')=='linked':
                    owned_remaining -= 1
                evidence.append({**row,'retrieval':{
                    'channel':'semantic','rank':hit['rank'],
                    'character_link':'attached' if row['id'] in entries else 'candidate'}})
            evidence.sort(key=lambda row:(analysis.block_order[row['source']['block']],row['source']['start']))
            if context_index is not None and role_evidence_revision>=2:
                selected = rows[context_index][0]['id']
                note = {'narrated_introduction':link} if link else {'unresolved_narrated_subject':True}
                marked = {**rows[context_index][0],**note,'id':key([selected,link or note])[:24]}
                evidence = [marked if row['id']==selected else row for row in evidence]
            if role in descriptions and not voice_observation:
                evidence.extend(named_windows(analysis,role,group,descriptions[role]))
                evidence.sort(key=lambda row:(analysis.block_order[row['source']['block']],row['source']['start']))
            if role_evidence_revision>=68 and group in ('character','characterization'):
                evidence=contextual_narration(evidence,preceding)
            if retain_self_reports and role_evidence_revision>=66:
                # Semantic retrieval can supply a clear self-report too. Bind
                # it after all source additions, not only the lexical sample.
                reported = {row['id']:witnesses for row in evidence
                            if not authored_formation(row,role)
                            and (witnesses:=reported_formation(row,role,coordinated=True))}
            if evidence:
                contextual=[row['preceding_narration'] for row in evidence if 'preceding_narration' in row]
                seen = {mark['role'] for row in (*evidence,*contextual) for mark in row['mentions']}
                seen.update(mark['speaker'] for row in (*evidence,*contextual) for mark in row['speech'])
                seen.update(row['viewpoint']['speaker'] for row in (*evidence,*contextual) if 'viewpoint' in row)
                labels = {item:labels_by_role[item] for item in sorted((seen|{role})&labels_by_role.keys())}
                boundary = {'named_subject_witnesses':True} if named_subjects else {}
                if any(row.get('associated_speech') for row in evidence):
                    boundary.update(associated_voice_observation=True,claim_scope=True)
                if reported:
                    boundary['reported_formation'] = reported
                if role_evidence_revision>=4 and any(row.get('unresolved_reports') or any(
                    mark['basis'] in NON_FACTUAL_SPEECH or mark['basis']==EXCHANGE_SPEECH
                    for mark in row['speech']) for row in evidence):
                    boundary['source_role_witnesses'] = True
                observed = actions.pop(role,())
                packet_binding = [role,group,wanted,prompt,evidence,labels,*([observed] if observed else [])]
                previous = {}
                extraction_priors = []

                def retain_extraction(identifier):
                    prior = previous.get('extraction_packet')
                    if role_evidence_revision>=63 and prior and prior!=identifier:
                        extraction_priors.append(prior)
                    previous['extraction_packet'] = identifier

                if role_evidence_revision>=7 and any(claim_scope_needed(row,role) for row in evidence):
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    boundary = {**boundary,'claim_scope':True}
                if role_evidence_revision>=9 and any(
                    row.get('viewpoint',{}).get('speaker') not in (None,role) for row in evidence
                ):
                    # The same extracted claims and selected lines can be checked again.
                    previous['check_viewpoint_subject'] = True
                if role_evidence_revision>=12 and group in ('formation','character'):
                    formation = [row['id'] for row in evidence
                                 if not row['speech'] and authored_formation(row,role)][:2]
                    if formation:
                        previous['formation_prior_packet'] = key([*packet_binding,*([boundary] if boundary else [])])[:24]
                        boundary['formation_sources'] = formation
                if (role_evidence_revision>=14 and boundary.get('claim_scope')
                        and any(not row['speech'] and any(mark['role']==role for mark in row['mentions'])
                                for row in evidence)):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    previous.pop('formation_prior_packet',None)
                    boundary['repair_subject_witnesses'] = True
                if (role_evidence_revision>=15 and 'wants_and_costs' in wanted
                        and len({label.casefold() for label in labels.values()})>1
                        and any(motive_ownership_needed(row,role) for row in evidence)):
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    previous.pop('formation_prior_packet',None)
                    boundary['check_motive_owner'] = True
                if role_evidence_revision>=17 and (episode is not None or any(
                        row.get('retrieval',{}).get('channel')=='semantic' for row in evidence)):
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    previous.pop('formation_prior_packet',None)
                    boundary['check_portrayal_owner'] = True
                if role_evidence_revision>=19 and any(narrated_subject_needed(row,role) for row in evidence):
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    previous.pop('formation_prior_packet',None)
                    boundary['check_narrated_subject'] = True
                if (role_evidence_revision>=20 and boundary.get('claim_scope')
                        and any(pronoun_bridge_needed(row,role,labels) for row in evidence)):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    previous.pop('formation_prior_packet',None)
                    boundary['keep_pronoun_bridges'] = True
                if (role_evidence_revision>=21 and group in ('characterization','character')
                        and boundary.get('claim_scope')
                        and any(narrated_followthrough_needed(row,role,labels) for row in evidence)):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    previous.pop('formation_prior_packet',None)
                    boundary.update(follow_narrated_subject=True,keep_pronoun_bridges=True)
                if role_evidence_revision>=22 and group in ('characterization','character'):
                    continuity = {row['id']:cues for row in evidence
                                  if (cues:=list(continued_qualities(row,role,labels)))}
                    if continuity:
                        retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                        previous.pop('formation_prior_packet',None)
                        boundary['continued_qualities'] = continuity
                if (role_evidence_revision>=25
                        and group in ('characterization','character','disposition','relationships','turning_points')
                        and boundary.get('claim_scope')
                        and any(narrated_followthrough_needed(row,role,labels,description=True)
                                for row in evidence)):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    previous.pop('formation_prior_packet',None)
                    boundary['follow_narrated_description'] = True
                if (getattr(analysis,'source_voice_fit',0)>=22 and PORTRAYAL_SCOPE_FACETS.intersection(wanted)
                        and any(has_role_narration(row,role) for row in evidence)):
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    previous.pop('formation_prior_packet',None)
                    boundary['review_portrayal_scope'] = True
                if role_evidence_revision>=54 and prompt==NARRATED_DESCRIPTION_QUESTION:
                    boundary['narrated_disposition'] = True
                if (role_evidence_revision>=24 and len(labels)>1 and any(
                    mark['speaker']==role and mark['basis'] in DIRECT for row in evidence for mark in row['speech']
                )):
                    # Recheck existing exact witnesses without reacquiring their claims.
                    previous['check_dialogue_addressee'] = True
                if (role_evidence_revision>=26
                        and any(has_role_narration(row,role,outside_dialogue=True) for row in evidence)):
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    boundary['review_exact_witnesses'] = True
                # A bounded narrator-description window is not a choice episode.
                # Its named subject can be an apposition inside another actor's
                # sentence; the ordinary source/subject review still applies.
                if (role_evidence_revision>=29 and episode is not None
                        and not boundary.get('associated_voice_observation')):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    boundary['check_episode_actor'] = True
                    if role_evidence_revision>=55 and boundary.get('narrated_disposition'):
                        retain_extraction(key([*packet_binding,boundary])[:24])
                        boundary.pop('check_episode_actor')
                if group=='outlook':
                    boundary['check_episode_actor'] = True
                    if role_evidence_revision>=32:
                        boundary['outlook_bases'] = {row['id']:outlook_bases[row['id']] for row in evidence
                                                     if row['id'] in outlook_bases}
                    if role_evidence_revision>=33:
                        previous.pop('extraction_packet',None)
                        extraction_priors.clear()
                        boundary['outlook_commitment'] = True
                        boundary['review_outlook_time'] = True
                    if role_evidence_revision>=34:
                        retain_extraction(key([*packet_binding,boundary])[:24])
                        boundary['numbered_outlook_witness'] = True
                if role_evidence_revision>=56 and 'disposition' in wanted:
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    boundary['review_disposition_subject'] = True
                if role_evidence_revision>=57 and boundary.get('review_disposition_subject'):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    boundary['disposition_subject_revision'] = 2
                if role_evidence_revision>=58 and boundary.get('review_disposition_subject'):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    boundary['disposition_subject_revision'] = 3
                if role_evidence_revision>=59 and 'disposition' in wanted:
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    boundary['disposition_dimension_revision'] = 1
                if role_evidence_revision>=60 and any(
                        row.get('retrieval',{}).get('channel')=='semantic'
                        and row['retrieval'].get('character_link')=='candidate' for row in evidence):
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    boundary['check_retrieved_subject'] = True
                if role_evidence_revision>=61 and any(row['speech'] for row in evidence):
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    boundary['narrated_property_revision'] = 1
                if role_evidence_revision>=62 and boundary.get('narrated_property_revision'):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    boundary['narrated_property_revision'] = 2
                if (role_evidence_revision>=64 and boundary.get('claim_scope')
                        and any(context_bridge_needed(row,role,labels) for row in evidence)):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    boundary['keep_context_bridges'] = True
                if role_evidence_revision>=67 and not (
                        boundary.get('outlook_commitment') or boundary.get('narrated_disposition')):
                    # Reuse extraction, but never inherit a verdict that did not
                    # distinguish an expressed denial from a negative description.
                    retain_extraction(key([*packet_binding,*([boundary] if boundary else [])])[:24])
                    boundary['review_denial_status'] = True
                if (role_evidence_revision>=69 and 'speech_behavior' in wanted
                        and boundary.get('narrated_property_revision')):
                    retain_extraction(key([*packet_binding,boundary])[:24])
                    boundary['check_utterance_phase'] = True
                if extraction_priors:
                    current = key([*packet_binding,*([boundary] if boundary else [])])[:24]
                    aliases = list(dict.fromkeys(identifier for identifier in reversed(extraction_priors)
                        if identifier not in (current,previous.get('extraction_packet'))))
                    if aliases:
                        previous['extraction_prior_packets'] = aliases
                yield {'id':key([*packet_binding,*([boundary] if boundary else [])])[:24],'role':role,
                       'group':group,'facets':list(wanted),'question':prompt,'evidence':evidence,
                       'labels':labels,**boundary,**previous,
                       **({'printed_motives':True} if role_evidence_revision>=27 else {}),
                       **({'check_spoken_claim_basis':True} if role_evidence_revision>=40 else {}),
                       **({'check_turning_point_owner':True} if role_evidence_revision>=41
                           and 'narrative_change' in wanted and boundary.get('check_portrayal_owner') else {}),
                       **({'check_conditional_claim_basis':True} if role_evidence_revision>=42 else {}),
                       **({'check_reply_content':True} if role_evidence_revision>=43 else {}),
                       **({'check_speech_witness':True} if role_evidence_revision>=44
                           and 'speech_behavior' in wanted else {}),
                       **({'check_observer_witness':True} if role_evidence_revision>=45
                           and 'relationships' in wanted else {}),
                       **({'check_description_request':True} if role_evidence_revision>=46 else {}),
                       **({'check_portrayal_phase':True} if role_evidence_revision>=47
                           and (PORTRAYAL_SCOPE_FACETS.intersection(wanted)
                                or boundary.get('check_utterance_phase')) else {}),
                       **({'check_claim_participant':True} if role_evidence_revision>=48 else {}),
                       **({'described_actions':observed} if observed else {})}
