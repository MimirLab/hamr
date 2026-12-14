"""Recover short exchanges from independent narrative and reporting witnesses."""
from bisect import bisect_right
from collections import defaultdict
from itertools import pairwise
import re

from .core import digest
from .dialogue_callbacks import attested_continuation, own_report, spoken
from .dialogue_context import (COMMAND, NEUTER_ACTOR, REPORTING_HANDOFF, addressed_owners, addressed_role, compatible, named_roles,
                               protected_ownership)
from .dialogue_identity import PERSON_TOKEN, name_answer, normalize_name, person_name
from .dialogue_visits import ENTRY, OBJECT, narrative, weak_owner
from .source_passages import adjacent_native_lines


OBJECTION = re.compile(r"\s*(?:but\s+)?(?:I thought|you (?:just )?said)\b", re.I)
SECOND_PERSON = re.compile(r"\byou(?:r|rself|rs)?\b", re.I)
ECHO = re.compile(r"\s*([^\W\d_]{4,})\?\s*")
NAMED_REACTION_TO_PARTNER = re.compile(
    rf'(?:^|(?<=[.!?]))[ \t]*(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) '
    r'(?:was|looked|seemed) (?:amused|delighted|glad|impressed|pleased|relieved|surprised) '
    r'(?:when|whenever) (?P<partner>he|she) (?:did|helped|tried|agreed|volunteered)[—–][ \t]*$')
ABILITY_QUESTION = re.compile(
    r"(?:[ \t]*(?:…|\.\.\.))?[ \t]*(?:"
    r"you (?:can(?:['’]t| not)|could(?:n['’]t| not))|(?:can(?:['’]t)?|could(?:n['’]t)?) you)"
    r" [^.!?:“”\"\r\n]{2,115}\?",re.I)
EMBARRASSED_BEAT = re.compile(
    r'(?P<subject>He|She) (?:blushed|flinched|hesitated|squirmed|winced)'
    r'(?: (?:a little|slightly|briefly|for a moment))?\.[ \t]+')
CONTRASTED_ABILITY = re.compile(
    r"\b(?:isn['’]t|is not|wasn['’]t|was not) my (?:forte|strength|specialty|speciality|job|thing)\."
    r"[ \t]+(?:That['’]s|That is|It['’]s|It is) "
    r"(?:yours|your (?:forte|strength|specialty|speciality|job|thing))[.!?]",re.I)
DISPLAYED_REQUEST = re.compile(
    rf'[ \t]*\n\n[ \t]*(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) did(?: so)?\.'
    r'[ \t]+(?:A|An|The) (?:[a-z-]+ ){1,5}(?:appeared|popped up|lit up|flashed|opened)\.[ \t]*\n\n'
    r'[ \t]*(?:Would you (?:like|prefer) to|Do you (?:want|wish) to) (?P<action>[a-z]{3,})'
    r'[^?!:"“”\r\n]{0,130}\?[ \t]*\n\n')
NO_REPLY = re.compile(
    r'[ \t]*\n\n[ \t]*(?:Silence|(?:Nobody|No one) (?:answered|replied|spoke)|There was no (?:answer|reply))\.[ \t]*')
RESUME_OTHERWISE = re.compile(r'(?:all right|alright|okay|fine|very well|well then)(?:, fine| then)?[,!.…]?',re.I)
RESUME_REPORT = re.compile(
    r'(?P<actor>he|she|they)[ \t]+(?:said|added|continued|murmured|muttered)\.[ \t]*',re.I)
TURN_TO_GROUP = re.compile(
    rf'[ \t]*(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[ \t]+'
    r'(?:(?:turned|looked)(?: back)? (?:to|towards?)|faced) '
    r'(?:the (?:rest of them|others|group|crowd)|everyone|everybody|'
    r'(?:his|her|their) (?:friends|companions))'
    r'(?:,[ \t]+[a-z]+ing)?\.[ \t]*')
GROUP_ACKNOWLEDGMENT = re.compile(
    r'[ \t]*(?:They(?: all)?|The (?:others|group|crowd)|Everyone|Everybody)[ \t]+'
    r'(?:nodded|shook (?:their|his|her) heads?|murmured in agreement)\.')
SENTENCE_BREAK = re.compile(r'[.!?][ \t]+')
TURN_BREAK = re.compile(r"\s*(?:--|[—–])?\s*")
REFLECTION = re.compile(r"\s*(?:had\s+)?(?:meant|wanted|intended)\s+to\s+(?:say|ask)\b",re.I)
ACKNOWLEDGED_NAME = re.compile(
    rf"(?i:all right|alright|okay|right|well|yes|thank you),[ \t]+"
    rf"(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[,.!]?")
NAMED_REACTION_ANSWER = re.compile(
    rf"[ \t]*(?:(?P<echo>{PERSON_TOKEN})\?[ \t]+)?"
    rf"(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) "
    r"(?:frowned|blinked|flinched|hesitated|paused)"
    r"(?:;[ \t]+(?:he|she) [^.?!:\r\n“”\"]{1,110})?\.[ \t]*")
AFFIRMATIVE_ANSWER = re.compile(r"(?:yes|no)[.!?,]", re.I)
CLARIFYING_QUESTION = re.compile(r"(?:what|what do you mean)\?",re.I)
FIRST_PERSON_REPLY = re.compile(r"\bI\b")
ATTACHED_LAUGH = re.compile(r"[ \t]*forcing (?:a|an) (?:awkward |nervous |short )?laugh\.[ \t]*")
RETRACTION = re.compile(r"(?:no,\s*){1,2}(?:it (?:wasn't|was not) like that|that's not what i meant)[.!]",re.I)
RELATION_REVEAL = re.compile(
    rf"It was (?:his|her|their) (?:ex-)?(?P<relation>girlfriend|boyfriend) "
    rf"(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})\.[ \t]*")
RELATION_RECOLLECTION = re.compile(r"\s*They(?:['’]d| had)? met\b")
LAUGHING_ACTOR = re.compile(rf"(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) laughed [a-z]+ly\.[ \t]*")
RECIPROCAL_GREETING = re.compile(rf"(?i:hey|hi|hello)[ \t]+(?P<name>{PERSON_TOKEN})[ \t]*,")
BOSS_CALL = re.compile(r"boss[.…]*[?!]",re.I)
BOSS_REPLY = re.compile(r",\s*boss[.!?…]+$",re.I)
TURN_TO_CALLER = re.compile(
    rf"(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?:whirled|turned) (?:on|toward|to) "
    r"(?:him|her)(?: [^.!?\r\n“”\"]{1,100})?\.[ \t]*")
ASKING_PURPOSE = re.compile(r"what (?:do you (?:want|need)|is it)\?",re.I)
RECALLED_FIRST = re.compile(
    rf"(?:^|(?<=\n\n)|(?<=[.!?]))[ \t]*First, it was {PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}} "
    r"questioning [^.!?;:\r\n“”\"—]{1,95}[—–][ \t]*$")
RECALLED_ALTERNATIVE = re.compile(
    rf"[ \t]+Or (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?:saying|asking) "
    r"[^.!?;:\r\n“”\"]{1,140};[ \t]*")
RECALLED_OUTBURST = re.compile(
    rf"[ \t]+(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) had had enough(?: by then)?\. "
    r"(?P<subject>He|She)(?:['’]d| had) exploded[—–][ \t]*")
RETURNED_CALLER = re.compile(
    rf"(?:^|(?<=[.!?]))[ \t]*(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) "
    r"(?:was coming back|came back|returned)(?:, [^.!?\r\n“”\"]{1,52})?\.[ \t]*$")
HESITANT_ADDRESS = re.compile(r"(?:uh,[ \t]*)?boss[.…]*[?]",re.I)
QUIET_REPORT = re.compile(r"[ \t]*(?P<subject>he|she) (?:mumbled|murmured|whispered)\.[ \t]*",re.I)
NAMED_STARE = re.compile(rf"(?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) stared at (?:him|her)\.[ \t]*")
REPEAT_REQUEST = re.compile(r"(?:say (?:that|it) again|what did you say)[.!?]",re.I)
REACTION_REPORT = re.compile(r"[ \t]*(?P<subject>he|she) (?:breathed|muttered)\.",re.I)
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


EXCHANGE_NAME = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
ELABORATION_QUESTION = re.compile(
    r'(?:(?:yes|yeah|yep|right|sure|okay|ok|all right|well)[,.][ \t]+)?'
    r'(?:and(?: then(?: what)?| what)?|so(?: what)?|then what|how so|what for|what do you mean)\?',re.I)
ADJACENT_NAMED_REPORT = re.compile(
    rf'[ \t]*(?:(?:said|asked|answered|replied|added|explained) {EXCHANGE_NAME}'
    rf'|{EXCHANGE_NAME} (?:said|asked|answered|replied|added|explained))[.,:][ \t]*')
PERSONAL_QUESTION = re.compile(r'(?:(?:do|did|have|can|could|would) )?you\b[^.!?]{3,100}\?',re.I)
BRIEF_QUALIFIED_ANSWER = re.compile(
    r'(?:a little|a bit|once or twice|sometimes|occasionally|not (?:much|often|really)|yes|yeah|no)[.?!]',re.I)
FAMILIARITY_QUESTION = re.compile(
    r'(?:have you (?:ever )?heard (?:of|about)|ever heard (?:of|about)|'
    r'do you know (?:about|what)|are you familiar with)\b[^.!?]{3,100}\?',re.I)
RECOGNITION_REACTION = re.compile(r'(?:oh(?: my (?:god|goodness)| no)?|good grief|of course|I see)[.!]',re.I)
FACE_COVERING_REACTION = re.compile(
    r'[ \t]*(?P<subject>he|she|they) (?:buried|hid|covered) '
    r'(?P<possessive>his|her|their) face (?:in|with|behind) (?P=possessive) (?:palms|hands)\.[ \t]*',re.I)
RECIPROCAL_GAZE = re.compile(
    rf'(?P<observer>{EXCHANGE_NAME}) (?:glared|looked|stared|frowned) (?:at|toward) '
    rf'(?:the (?P<head>girl|woman|boy|man|person|stranger|visitor)|(?P<observed>{EXCHANGE_NAME}))\. '
    rf'(?P<responder>{EXCHANGE_NAME}) (?:stared|looked|glared) (?:right |straight )?back\. '
    r'(?:(?P<subject>He|She|They) (?:looked|seemed|appeared) [^.!?;:"“”\r\n]{1,110}\. )?')
QUIET_ANSWER_BEAT = re.compile(r'(?P<subject>He|She|They) (?:winked|nodded|shrugged|smiled)(?: [a-z]+ly)?\. ')
GAZE_SUBJECT = {'girl':'She','woman':'She','boy':'He','man':'He'}
WALKING_COMPANIONS = re.compile(
    rf'(?:(?:By now|At last|Then|After a moment) [, ]*)?(?P<walker>{EXCHANGE_NAME}) '
    r'[^.!?;:"“”\r\n]{0,95}\b(?:walked|walking|turned|turning|moved|moving|headed|heading) '
    r'(?:away|off|out|on)\b[^.!?;:"“”\r\n]{0,70}\. '
    rf'(?P<companion>{EXCHANGE_NAME}) (?:walked (?:along )?with|followed|went with|fell into step beside) '
    r'(?P<object>him|her|them)(?:, [^.!?;:"“”\r\n]{1,65})?\.')
QUESTION_STARTER = re.compile(r'(?:so|well|now|then|look|listen),?',re.I)
SILENCE_BOUNDARY = re.compile(
    r'(?:A silence(?:, [^.!?;:"“”\r\n]{1,130})?|There was silence|Silence followed|'
    r'(?:Nobody|No one) (?:answered|replied)|There was no (?:reply|answer))\.')
NAMED_VOCAL_PREPARATION = re.compile(
    rf'(?P<actor>{EXCHANGE_NAME}) cleared (?P<possessive>his|her|their) throat\.[ \t]*')
QUESTION_RESPONSE_BEAT = re.compile(
    rf'(?P<subject>He|She|They) (?:just )?(?:kept staring|stared|kept looking|looked) at (?P<listener>{EXCHANGE_NAME})'
    rf'(?: [^.!?;:"“”\r\n]{{1,75}}?)? until (?P<reactor>{EXCHANGE_NAME}) '
    r'(?:got|became|grew|looked) (?:uncomfortable|uneasy|nervous|embarrassed|restless)\.')
QUESTION_SELF_REPLY = re.compile(r'(?:(?:…|\.\.\.)\s*)?(?:I|we)\b',re.I)
UNQUOTED_PUZZLEMENT = re.compile(r'(?:…|\.\.\.)\s*(?:what|why|huh)\?',re.I)
CONTINUING_CONVERSATION = re.compile(
    r'(?P<subject>He|She|They) (?:talked|spoke|kept talking|went on talking) (?:as|while) they walked\.')
DIRECTION_WARNING = re.compile(r'(?:no, )?(?:wait|stop|hold on)[,!] (?:not that way|wrong way)[.!?]',re.I)
IGNORED_WARNING = re.compile(
    rf"(?P<name>{EXCHANGE_NAME}) (?:didn['’]t stop|kept going|continued walking)\. "
    r'(?:(?:Then )?(?:He|She|They|he|she|they) [^.!?;:"“”\r\n]{1,140}\. ){0,2}'
    r'(?P<subject>He|She|They) turned (?:around|back)(?:, [^.!?;:"“”\r\n]{1,45})?\. ')
CORRECTION_QUESTION = re.compile(r'(?:(?:…|\.\.\.)\s*)?did you just\b[^.!?]{1,65}\bme\?',re.I)
REAFFIRMED_WARNING = re.compile(r"(?:and )?I(?:['’]m| am) serious\.",re.I)
GUIDE_DIRECTIVE = re.compile(
    r'(?:here[,!]|come on[,!]|now,)?\s*(?:follow|come with) me(?:\b[^.!?;:"“”\r\n]{0,65})?[.!]',re.I)
TURN_TO_LEAD = re.compile(
    rf'(?P<actor>He|She|They|{EXCHANGE_NAME}) turned(?: around| away| back| to go)?\.')
NAMED_REACTION_CUE = re.compile(
    rf'(?P<actor>{EXCHANGE_NAME}) (?:grinned|smiled|nodded|looked up|laughed)(?: [a-z]+ly)?\.[ \t]*')
NAMED_LEADING_MOVEMENT = re.compile(
    rf'(?P<actor>{EXCHANGE_NAME}) (?:walked|stepped ahead|set off|took the lead|led the way|'
    r'(?:started|began) (?:walking|moving|heading|leading the way))\b[^.!?;:"“”\r\n]{0,135}\.')
NAMED_FOLLOWER = re.compile(
    rf'(?:Feeling [^,.!?;:"“”\r\n]{{1,50}}, |(?:Then|Reluctantly|Finally) )?'
    rf'(?P<actor>{EXCHANGE_NAME}) followed (?P<guide>him|her|them)(?: [^.!?;:"“”\r\n]{{1,55}})?\.')
LEADER_RECHECK = re.compile(
    rf'(?P<subject>He|She|They) (?:stopped and turned back|turned back|paused and looked back)\. '
    rf"(?:(?P<listener>{EXCHANGE_NAME}) (?:hadn['’]t moved|had not moved|was still standing there)\. )?"
    r'["“](?i:(?:are )?you coming)\?["”]')
OFFER_OF_HELP = re.compile(
    r"\b(?:I(?:['’]m| am) offering (?:you )?(?:my )?(?:help|services)|"
    r"I (?:can|could|will|want to) (?:help|join (?:you|in)|come (?:with you|along)|tag along|lend a hand))\b",re.I)
INTERRUPTED_APPEAL_BEAT = re.compile(
    r'(?P<subject>He|She|They) (?:rolled (?P<possessive>his|her|their) eyes|sighed|frowned|grimaced)\.[ \t]*')
PERMISSION_TO_JOIN = re.compile(
    r'(?:(?:ok(?:ay)?|fine|well|all right)[,!.][ \t]*){0,3}you (?:can|may) '
    r'(?:come(?: along| with (?:me|us))?|tag along|join (?:me|us)|help)[,!.]',re.I)
PERMISSION_REPORT = re.compile(
    rf'[ \t]+(?:said|replied|agreed|answered) (?P<actor>{EXCHANGE_NAME})(?: [a-z]+ly)?\.[ \t]*')
RELIEF_BEAT = re.compile(r'(?P<subject>He|She|They) (?:beamed|brightened|smiled|grinned)\.[ \t]*')
HAPPY_RESPONSE = re.compile(r'(?:awesome|great|excellent|wonderful|fantastic|perfect|thanks|thank you|hooray)!',re.I)
SILENT_CONSIDERATION = re.compile(
    r'[ \t]*(?:(?:He|She|They) (?:thought|supposed|wondered|considered|hesitated)\b[^.!?;:"“”\r\n]{0,125}'
    r'[.!?…—–])?[ \t]*')


INSPECTING_REACTION = re.compile(
    rf"\.?[ \t]+(?:Then[ \t]+)?(?P<actor>{EXCHANGE_NAME}) "
    r"(?:squinted|looked closer|leaned in), (?:inspecting|examining|studying) "
    rf"(?P<target>{EXCHANGE_NAME}), and "
    r"(?P<possessive>his|her|their) eyes widened\.[ \t]*")
SURPRISED_FOLLOWUP = re.compile(r"wait[,.!]\s+.*\byou(?:r|['’]re|['’]ve)?\b",re.I)
RECOGNITION_ACTION = re.compile(
    rf"\s*(?P<actor>{EXCHANGE_NAME}) "
    r"(?:(?:must have|had|seemed to) )?(?:recognized|recognised|noticed) (?:him|her|them)(?: too)?; "
    rf"when (?P<subject>he|she) saw (?P<target>{EXCHANGE_NAME}),? "
    r"(?P=subject) (?:stopped cold|froze|went still)\.[ \t]*")
RECOGNITION_GREETING = re.compile(rf"(?i:is that you)\? (?P<name>{EXCHANGE_NAME})[!?.]?")
ASK_ACCOUNT = re.compile(r"(?:(?:i need you to|can you|could you|would you) )?tell me\b",re.I)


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


def inspection_followups(text, quotes, locations, reports, roles, block_order, offsets):
    """Keep the named speaker's reaction to inspecting their addressee."""
    for previous,reply in pairwise(quotes):
        first,second = previous['fragment'],reply['fragment']
        actor = first['speaker']
        if (actor not in roles or first.get('basis')!='explicit_reporting_clause'
                or second['speaker'] is not None or second.get('mixed_delimiters')
                or any(row.get('continued') or row.get('narrative_use') or row.get('spoken_form')
                       or len(row['parts'])!=1 for row in (first,second))
                or first['parts'][0]['block']!=second['parts'][0]['block']
                or reports.get(second['id']) or spoken(text,previous).endswith('?')
                or not SURPRISED_FOLLOWUP.match(spoken(text,reply))):
            continue
        report = own_report(previous,reports)
        if (not report or not previous['end']<=report['reporting_start']<report['reporting_end']<=reply['start']
                or text[previous['end']:report['reporting_start']].strip()
                or not (action:=INSPECTING_REACTION.fullmatch(text,report['reporting_end'],reply['start']))):
            continue
        names = named_roles(roles,first['scene'])
        targets = addressed_owners(action['target'],names)
        pronoun = {'his':'he','her':'she','their':'they'}[action['possessive']]
        if (addressed_owners(action['actor'],names)!={actor} or len(targets)!=1
                or actor in targets or not compatible(roles[actor],pronoun)):
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,previous['start'],reply['end']):
            yield [(second,None)],actor,proof


def recognition_greetings(text, quotes, locations, reports, roles, block_order, offsets):
    """Bind an exclamation and greeting to the subject who recognizes the listener."""
    for start,followup in pairwise(quotes):
        first,second = start['fragment'],followup['fragment']
        if (any(row['speaker'] is not None or row.get('mixed_delimiters') or row.get('continued')
                or row.get('narrative_use') or row.get('spoken_form') or len(row['parts'])!=1
                for row in (first,second))
                or first['parts'][0]['block']!=second['parts'][0]['block']
                or not (greeting:=RECOGNITION_GREETING.fullmatch(spoken(text,followup)))
                or not spoken(text,start).endswith(',')
                or len(spoken(text,start).split())>6 or reports.get(second['id'])):
            continue
        report = reports.get(first['id'])
        if (not report or report.get('voice_source') or report['verb']!='said'
                or not start['end']<=report['reporting_start']<report['reporting_end']<=followup['start']
                or text[start['end']:report['reporting_start']].strip()
                or text[report['reporting_end']:followup['start']].strip() not in ('','.')):
            continue
        begin = offsets[bisect_right(offsets,start['start'])-1]
        action = RECOGNITION_ACTION.fullmatch(text,begin,start['start'])
        if not action or report['actor'].casefold()!=action['subject']:
            continue
        names = named_roles(roles,first['scene'])
        owners = addressed_owners(action['actor'],names)
        targets = addressed_owners(action['target'],names)
        if len(owners)!=1 or len(targets)!=1 or owners==targets:
            continue
        actor, = owners
        if addressed_owners(greeting['name'],names)!=targets or not compatible(roles[actor],action['subject']):
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,begin,followup['end']):
            yield [(first,report),(second,None)],actor,proof


def addressed_name_followups(text, quotes, locations, reports, roles, block_order, offsets):
    """A questioner repeats the answerer's name and continues through a reporting clause."""
    own = [reports.get(quote['fragment']['id']) for quote in quotes]
    for i in range(1,len(quotes)-2):
        question,answer,lead,tail = quotes[i-1:i+3]
        asked,answered,first,last = (row['fragment'] for row in (question,answer,lead,tail))
        if (first['speaker'] or last['speaker'] or first['parts'][0]['block']!=last['parts'][0]['block']
                or not ASK_ACCOUNT.match(spoken(text,tail))
                or any(q.get('narrative_use') or q.get('continued') or q.get('spoken_form')
                       or len(q['parts'])!=1 for q in (asked,answered))
                or not (ack:=ACKNOWLEDGED_NAME.fullmatch(spoken(text,lead)))
                or not (named:=name_answer(text,quotes,own,i))):
            continue
        caller,listener = asked['speaker'],answered['speaker']
        start = question['start']
        turns = [(first,own[i+1]),(last,None)]
        if not caller and i>=2 and not own[i-1]:
            intro = quotes[i-2]
            if (intro['fragment'].get('basis')!='self_introduction'
                    or text[intro['end']:question['start']].strip()):
                continue
            caller = intro['fragment']['speaker']
            start = intro['start']
            turns.insert(0,(asked,None))
        elif asked.get('basis') not in ('explicit_reporting_clause','verified_cast_report'):
            continue
        reply,report,repeated = own[i:i+3]
        if (caller not in roles or listener not in roles or caller==listener
                or answered.get('basis') not in ('self_introduction','verified_cast_report','explicit_reporting_clause')
                or not reply or not report or reply.get('voice_source') or report.get('voice_source')
                or report['verb'].split()[0]!='said' or {reply['actor'].casefold(),report['actor'].casefold()}!={'he','she'}
                or repeated and any(repeated[k]!=report[k] for k in ('actor','reporting_start'))
                or not compatible(roles[caller],report['actor'].casefold())
                or not answer['end']<=reply['reporting_start']<reply['reporting_end']<=lead['start']
                or not lead['end']<=report['reporting_start']<report['reporting_end']<=tail['start']
                or text[lead['end']:report['reporting_start']].strip()
                or text[report['reporting_end']:tail['start']].strip(' ,\t')):
            continue
        names = named_roles(roles,asked['scene'])
        if any(addressed_owners(name,names)!={listener} for name in (named[0],ack['name'])):
            continue
        between = text[reply['reporting_end']:lead['start']]
        if (len(between)>360 or NEW_PARTICIPANT.search(between) or REPORTING_HANDOFF.search(between)
                or re.search(r'\b(?:a|an|the) (?:man|woman|stranger|guard|officer|visitor)\b',between,re.I)
                or any(actor not in (caller,listener) and re.search(r'\b'+re.escape(label)+r'\b',between)
                       for label,actor in names.items())):
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,start,tail['end']):
            yield turns,caller,proof


def witnessed_followups(scenes, reports, roles, block_order):
    for _,text,quotes,locations in scenes:
        if len(quotes)<2:
            continue
        offsets = [start for _,start,_ in locations]
        for rule in (inspection_followups,recognition_greetings,addressed_name_followups):
            for turns,owner,proof in rule(text,quotes,locations,reports,roles,block_order,offsets):
                if any(row['speaker'] or row.get('continued') or row.get('narrative_use')
                       or row.get('spoken_form') or row.get('mixed_delimiters') or len(row['parts'])!=1
                       or owner in row.get('excluded_speakers',()) for row,_ in turns):
                    continue
                yield turns,owner,proof


def reciprocal_gaze_replies(scenes, reports, roles, block_order):
    """Trace a visible response to the named person who returns the other actor's gaze."""
    from .dialogue_actions import SPEECH_ANCHOR

    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        ends = [row['end'] for row in quotes]
        for i,current in enumerate(quotes):
            reply = current['fragment']
            if (reply['speaker'] is not None or reply['id'] in reports or len(reply['parts'])!=1
                    or reply['continued'] or reply.get('narrative_use') or reply.get('spoken_form')
                    or not SPEECH_ANCHOR.search(text,current['start']+1,current['end']-1)):
                continue
            c = bisect_right(offsets,current['start'])-1
            _,begin,end = locations[c]
            if (text[current['end']:end].strip()
                    or not (gaze:=RECIPROCAL_GAZE.fullmatch(text,begin,current['start']))):
                continue
            names = named_roles(roles,reply['scene'])
            responders = addressed_owners(gaze['responder'],names)
            observers = addressed_owners(gaze['observer'],names)
            if len(responders)!=1 or len(observers)!=1 or responders==observers:
                continue
            owner, = responders
            expected_subject = GAZE_SUBJECT.get(gaze['head'])
            subject = gaze['subject'] or expected_subject
            if (gaze['observed'] and addressed_owners(gaze['observed'],names)!=responders
                    or expected_subject and subject!=expected_subject
                    or subject and not compatible(roles[owner],subject.casefold())
                    or addressed_role(spoken(text,current),names)==owner):
                continue
            if proof:=exchange_witnesses(text,locations,offsets,block_order,begin,current['end']):
                yield reply,owner,proof

            if i<3 or c<3:
                continue
            previous,counter = quotes[i-1],quotes[i-2]
            response = previous['fragment']
            p,s = (bisect_right(offsets,row['start'])-1 for row in (previous,counter))
            if ((p,s)!=(c-1,c-2) or response['speaker'] is not None or response['id'] in reports
                    or len(response['parts'])!=1 or response['continued'] or response.get('narrative_use')
                    or response.get('spoken_form') or counter['fragment']['speaker'] not in observers
                    or text[previous['end']:locations[p][2]].strip()
                    or not (beat:=QUIET_ANSWER_BEAT.fullmatch(text,offsets[p],previous['start']))
                    or subject and beat['subject']!=subject
                    or not SPEECH_ANCHOR.search(text,previous['start']+1,previous['end']-1)
                    or not SECOND_PERSON.search(text,counter['start']+1,counter['end']-1)):
                continue
            before_counter = bisect_right(ends,offsets[s],hi=i-1)-1
            if before_counter<0:
                continue
            earlier = quotes[before_counter]
            if (earlier['fragment']['speaker']!=owner or earlier['fragment']['parts'][-1]['block']!=locations[s-1][0].id):
                continue
            if proof:=exchange_witnesses(text,locations,offsets,block_order,earlier['start'],current['end']):
                yield response,owner,proof


def companion_identity_questions(scenes, reports, roles, block_order):
    """Confirm a name question through the newly identified speaker and the named companion."""
    from .dialogue_identity import IDENTITY_QUESTION, NAME_QUESTION

    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for earlier,question,answer,restatement in zip(quotes,quotes[1:],quotes[2:],quotes[3:]):
            before,prompt,first,second = (row['fragment'] for row in (earlier,question,answer,restatement))
            if (not question['bare'] or prompt['speaker'] is not None or prompt['id'] in reports
                    or not first.get('identity_evidence') or first.get('basis')!='self_introduction'
                    or second.get('basis')!='self_introduction' or not first['speaker']
                    or any(q['speaker']!=first['speaker'] for q in (before,second))
                    or any(len(q['parts'])!=1 or q['continued'] or q.get('spoken_form') or q.get('narrative_use')
                           for q in (before,prompt,first,second))):
                continue
            query = spoken(text,question)
            if not (IDENTITY_QUESTION.fullmatch(query) or NAME_QUESTION.fullmatch(query)):
                continue
            a,b,c,d = (bisect_right(offsets,row['start'])-1 for row in (earlier,question,answer,restatement))
            if ((b,c,d)!=(a+1,a+2,a+2) or c+1>=len(locations)
                    or text[earlier['end']:locations[a][2]].strip()
                    or text[restatement['end']:locations[c][2]].strip()
                    or not (motion:=WALKING_COMPANIONS.fullmatch(text,offsets[c+1],locations[c+1][2]))):
                continue
            names = named_roles(roles,prompt['scene'])
            walkers = addressed_owners(motion['walker'],names)
            if (len(walkers)!=1 or first['speaker'] in walkers
                    or addressed_owners(motion['companion'],names)!={first['speaker']}):
                continue
            owner, = walkers
            if proof:=exchange_witnesses(text,locations,offsets,block_order,offsets[a],locations[c+1][2]):
                yield prompt,owner,proof


def adjacent_named_report(paragraph):
    return ((not paragraph.before.strip() and ADJACENT_NAMED_REPORT.fullmatch(paragraph.after))
            or (not paragraph.after.strip() and ADJACENT_NAMED_REPORT.fullmatch(paragraph.before)))


def elaboration_questions(fragments, blocks, order, speaker, *, manual=None):
    """Identify the listener's short follow-up between a statement and its elaboration."""
    from .dialogue_explanations import FIRST_PERSON, _source_paragraph, _uninterrupted_proof

    for opening,statement,question,reply in zip(fragments,fragments[1:],fragments[2:],fragments[3:]):
        if (opening.get('basis')!='explicit_reporting_clause' or statement.get('basis')!='explicit_reporting_clause'
                or not weak_owner(question,PASSIVE_CUES) or question.get('reporting_parts')
                or question.get('ambiguous_name')):
            continue
        asker,respondent = opening['speaker'],statement['speaker']
        if (not asker or not respondent or asker==respondent or speaker(reply)!=respondent
                or question['speaker'] not in (None,asker)):
            continue
        turns = opening,statement,question,reply
        if any(turn.get('missing_opening') or turn.get('mixed_delimiters') for turn in turns):
            continue
        rows = [_source_paragraph((turn,),opening['scene'],blocks,order,manual) for turn in turns]
        if any(row is None for row in rows):
            continue
        first,answer,follow_up,elaboration = rows
        start = order[first.block.id]
        if ([order[row.block.id] for row in rows]!=list(range(start,start+4))
                or not first.words().endswith('?') or not answer.words().endswith(('.',',','!'))
                or not adjacent_named_report(first) or not adjacent_named_report(answer)
                or follow_up.before.strip() or follow_up.after.strip()
                or not ELABORATION_QUESTION.fullmatch(follow_up.words())
                or not FIRST_PERSON.search(elaboration.words()) or not elaboration.words().endswith(('.',',','!'))):
            continue
        if ((elaboration.before.strip() or elaboration.after.strip())
                and not (reply.get('basis')=='explicit_reporting_clause' and adjacent_named_report(elaboration))):
            continue
        if proof:=_uninterrupted_proof(blocks[start:start+4],manual):
            yield question,asker,respondent,proof


def questions_after_addressed_interruption(fragments, roles, blocks, order, speaker, *, manual=None):
    """Trace two questions and their intervening reply through a named interruption."""
    from .dialogue_context import narration_index, vocative
    from .dialogue_explanations import FIRST_PERSON, _source_paragraph, _uninterrupted_proof
    from .dialogue_interjections import CUTOFF, SUBJECT

    for prior,cutoff,question,answer,follow,reaction in zip(
            fragments,fragments[1:],fragments[2:],fragments[3:],fragments[4:],fragments[5:]):
        asker,listener = speaker(prior),speaker(cutoff)
        if not asker or not listener or asker==listener or speaker(reaction)!=listener:
            continue
        turns = prior,cutoff,question,answer,follow,reaction
        unresolved = (question,answer,follow)
        if any(turn.get('missing_opening') or turn.get('mixed_delimiters') for turn in turns):
            continue
        if (any(row.get('reporting_parts') or row.get('ambiguous_name') for row in unresolved)
                or not any(row['speaker'] is None or row.get('basis')=='contextual_speaker' for row in unresolved)):
            continue
        rows = [_source_paragraph((turn,),prior['scene'],blocks,order,manual) for turn in turns]
        if any(row is None for row in rows):
            continue
        lead,interrupted,first,short_reply,second,response = rows
        start = order[lead.block.id]
        if ([order[row.block.id] for row in rows]!=list(range(start,start+len(rows)))
                or any(row.before.strip() or row.after.strip() for row in rows[2:5])
                or '?' not in lead.words() or not FIRST_PERSON.search(lead.words())
                or not SECOND_PERSON.search(lead.words()) or not CUTOFF.search(interrupted.words())
                or not SECOND_PERSON.search(interrupted.words())
                or not PERSONAL_QUESTION.fullmatch(first.words())
                or not BRIEF_QUALIFIED_ANSWER.fullmatch(short_reply.words())
                or not FAMILIARITY_QUESTION.fullmatch(second.words())
                or not RECOGNITION_REACTION.fullmatch(response.words().lstrip(' ….'))):
            continue
        if any((row.before.strip() or row.after.strip())
               and not (turn.get('basis')=='explicit_reporting_clause' and adjacent_named_report(row))
               for row,turn in ((lead,prior),(interrupted,cutoff))):
            continue
        names = named_roles(roles,prior['scene'])
        if (vocative(interrupted.words(),names)!=asker or any(vocative(row.words(),names) for row in rows[2:5])):
            continue
        gesture = FACE_COVERING_REACTION.fullmatch(response.after)
        if reaction.get('basis')!='explicit_reporting_clause' or not adjacent_named_report(response):
            if (response.before.strip() or not gesture
                    or SUBJECT[gesture['possessive'].casefold()]!=gesture['subject'].casefold()
                    or not compatible(roles[listener],gesture['subject'].casefold())):
                continue
        pair = {asker,listener}
        if (proof:=_uninterrupted_proof(blocks[start:start+len(rows)],manual)):
            source = '\n\n'.join(row.text for row in rows)
            if any(owner not in pair for _,_,owner in narration_index(source,(),names)):
                continue
            yield tuple(zip(unresolved,(asker,listener,asker),strict=True)),pair,proof


def questions_repeated_after_silence(scenes, reports, roles, block_order):
    """Use the printed speaker and the repeated question to resolve the earlier turn and reply."""
    from .dialogue_interjections import SUBJECT

    def question_line(text, row):
        words = spoken(text,row).casefold().split()
        if words and QUESTION_STARTER.fullmatch(words[0]):
            words = words[1:]
        return words if len(words)>=3 and words[-1].endswith('?') else []

    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for i,(first,marker,repeated) in enumerate(zip(quotes,quotes[1:],quotes[2:])):
            original,opening,restated = (row['fragment'] for row in (first,marker,repeated))
            if (not first['bare'] or any(len(q['parts'])!=1 or q['continued'] or q.get('spoken_form')
                    or q.get('narrative_use') or q.get('shared_dialogue') for q in (original,opening,restated))
                    or original['id'] in reports or restated['id'] in reports
                    or not QUESTION_STARTER.fullmatch(spoken(text,marker))
                    or not (question:=question_line(text,repeated)) or question_line(text,first)!=question):
                continue
            a,b,c = (bisect_right(offsets,row['start'])-1 for row in (first,marker,repeated))
            if ((b,c)!=(a+2,a+2) or text[repeated['end']:locations[b][2]].strip()
                    or not (report:=reports.get(opening['id']))
                    or not marker['end']<=report['reporting_start']<report['reporting_end']<=repeated['start']
                    or text[marker['end']:report['reporting_start']].strip()
                    or text[report['reporting_end']:repeated['start']].strip()):
                continue
            _,silence_start,silence_end = locations[a+1]
            if (not SILENCE_BOUNDARY.fullmatch(text[silence_start:silence_end].strip())
                    or not (preparation:=NAMED_VOCAL_PREPARATION.fullmatch(text,offsets[b],marker['start']))):
                continue
            pronoun = SUBJECT[preparation['possessive']]
            names = named_roles(roles,original['scene'])
            owners = addressed_owners(preparation['actor'],names)
            if len(owners)!=1 or report['actor'].casefold()!=pronoun or report['verb'] not in ('said','asked','repeated'):
                continue
            owner, = owners
            if not compatible(roles[owner],pronoun) or any(q['speaker'] not in (None,owner)
                                                           for q in (original,opening,restated)):
                continue
            proof = exchange_witnesses(text,locations,offsets,block_order,first['start'],repeated['end'])
            if not proof:
                continue
            yield original,owner,None,proof
            yield opening,owner,report,proof
            yield restated,owner,None,proof

            if i+3>=len(quotes) or b+2>=len(locations):
                continue
            following = quotes[i+3]
            answer = following['fragment']
            if (not following['bare'] or len(answer['parts'])!=1 or answer['continued']
                    or answer.get('narrative_use') or answer.get('spoken_form') or answer.get('shared_dialogue')
                    or answer['id'] in reports or answer['speaker'] is not None
                    or following['start']!=offsets[b+2] or not QUESTION_SELF_REPLY.match(spoken(text,following))
                    or not (beat:=QUESTION_RESPONSE_BEAT.fullmatch(text,offsets[b+1],locations[b+1][2]))
                    or beat['subject'].casefold()!=pronoun):
                continue
            listeners = addressed_owners(beat['listener'],names)
            if len(listeners)!=1 or owner in listeners or addressed_owners(beat['reactor'],names)!=listeners:
                continue
            if proof:=exchange_witnesses(text,locations,offsets,block_order,first['start'],following['end']):
                listener, = listeners
                yield answer,listener,None,proof


def continued_conversation_after_puzzlement(scenes, reports, roles, block_order):
    """Confirm the original speaker when unquoted puzzlement interrupts a narrated conversation."""
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for lead,previous,current in zip(quotes,quotes[1:],quotes[2:]):
            anchor,prior,target = (row['fragment'] for row in (lead,previous,current))
            owner = anchor['speaker']
            if (not owner or owner!=prior['speaker'] or anchor.get('basis')!='explicit_reporting_clause'
                    or target['speaker'] is not None or target['id'] in reports or not current['bare']
                    or any(len(q['parts'])!=1 or q['continued'] or q.get('narrative_use') or q.get('spoken_form')
                           for q in (anchor,prior,target))):
                continue
            a,b,c = (bisect_right(offsets,row['start'])-1 for row in (lead,previous,current))
            if ((b,c)!=(a,a+2) or c+1>=len(locations) or text[previous['end']:locations[b][2]].strip()
                    or not UNQUOTED_PUZZLEMENT.fullmatch(text[offsets[b+1]:locations[b+1][2]].strip())
                    or not (talk:=CONTINUING_CONVERSATION.match(text,offsets[c+1],locations[c+1][2]))
                    or not compatible(roles[owner],talk['subject'].casefold())):
                continue
            if proof:=exchange_witnesses(text,locations,offsets,block_order,lead['start'],talk.end()):
                yield target,owner,proof


def reaffirmed_direction_warnings(scenes, reports, roles, block_order):
    """Resolve a warning and the listener's reply using the named correction and reaffirmation."""
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for warning,question,correction,reaffirmed in zip(quotes,quotes[1:],quotes[2:],quotes[3:]):
            first,second,third,last = (row['fragment'] for row in (warning,question,correction,reaffirmed))
            if (not warning['bare'] or first['id'] in reports or second['id'] in reports
                    or any(q['speaker'] is not None for q in (first,second))
                    or any(len(q['parts'])!=1 or q['continued'] or q.get('spoken_form') or q.get('narrative_use')
                           for q in (first,second,third,last))
                    or not DIRECTION_WARNING.fullmatch(spoken(text,warning))
                    or not CORRECTION_QUESTION.fullmatch(spoken(text,question))
                    or not REAFFIRMED_WARNING.match(spoken(text,reaffirmed))):
                continue
            a,b,c,d = (bisect_right(offsets,row['start'])-1 for row in (warning,question,correction,reaffirmed))
            if ((b,c,d)!=(a+1,a+2,a+2) or text[question['end']:locations[b][2]].strip()
                    or not (beat:=IGNORED_WARNING.fullmatch(text,offsets[b],question['start']))
                    or not (tag:=reports.get(third['id'])) or tag['verb']!='clarified'
                    or not correction['end']<=tag['reporting_start']<tag['reporting_end']<=reaffirmed['start']
                    or text[correction['end']:tag['reporting_start']].strip()
                    or text[tag['reporting_end']:reaffirmed['start']].strip()
                    or not (owner:=third['speaker'])):
                continue
            names = named_roles(roles,first['scene'])
            listeners = addressed_owners(beat['name'],names)
            if len(listeners)!=1 or owner in listeners:
                continue
            listener, = listeners
            if not compatible(roles[listener],beat['subject'].casefold()):
                continue
            if proof:=exchange_witnesses(text,locations,offsets,block_order,warning['start'],reaffirmed['end']):
                yield first,owner,proof
                yield second,listener,proof


def followed_guidance(scenes, reports, roles, block_order):
    """Identify the guide when an invitation to follow is carried out in the narration."""
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for i,row in enumerate(quotes):
            fragment = row['fragment']
            if (not row['bare'] or fragment['speaker'] is not None or fragment['id'] in reports
                    or len(fragment['parts'])!=1 or fragment['continued'] or fragment.get('spoken_form')
                    or fragment.get('narrative_use') or fragment.get('shared_dialogue')
                    or not GUIDE_DIRECTIVE.match(spoken(text,row))):
                continue
            index = bisect_right(offsets,row['start'])-1
            if not index:
                continue
            _,turn_start,turn_end = locations[index-1]
            if not (turn:=TURN_TO_LEAD.fullmatch(text,turn_start,turn_end)):
                continue
            names = named_roles(roles,fragment['scene'])
            pronoun = turn['actor'].casefold()
            start = turn_start
            if pronoun in OBJECT:
                if not i or index<2:
                    continue
                previous = quotes[i-1]
                earlier = previous['fragment']
                block,start,end = locations[index-2]
                guide = earlier['speaker']
                if (not guide or len(earlier['parts'])!=1 or earlier['parts'][0]['block']!=block.id
                        or earlier.get('narrative_use') or earlier.get('spoken_form')):
                    continue
                if earlier.get('basis')!='explicit_reporting_clause':
                    cue = NAMED_REACTION_CUE.fullmatch(text,start,previous['start'])
                    if (not cue or text[previous['end']:end].strip()
                            or addressed_owners(cue['actor'],names)!={guide}):
                        continue
            else:
                candidates = addressed_owners(turn['actor'],names)
                if len(candidates)!=1:
                    continue
                guide, = candidates
            for lead_index in range(index+1,min(index+5,len(locations)-1)):
                _,lead_start,lead_end = locations[lead_index]
                between = [q for q in quotes[i+1:i+5] if q['start']<lead_start]
                if (any(not q['bare'] or GUIDE_DIRECTIVE.match(spoken(text,q)) for q in between)
                        or narrative(text,between,row['end'],lead_start).strip()):
                    break
                if not (movement:=NAMED_LEADING_MOVEMENT.fullmatch(text,lead_start,lead_end)):
                    continue
                if addressed_owners(movement['actor'],names)!={guide}:
                    break
                for follower_index in range(lead_index+1,min(lead_index+3,len(locations))):
                    _,follow_start,follow_end = locations[follower_index]
                    if not (follow:=NAMED_FOLLOWER.fullmatch(text,follow_start,follow_end)):
                        continue
                    followers = addressed_owners(follow['actor'],names)
                    subject = next(subject for subject,obj in OBJECT.items() if obj==follow['guide'])
                    if (len(followers)!=1 or guide in followers or not compatible(roles[guide],subject)
                            or pronoun in OBJECT and pronoun!=subject):
                        continue
                    if follower_index!=lead_index+1:
                        _,check_start,check_end = locations[lead_index+1]
                        check = LEADER_RECHECK.fullmatch(text,check_start,check_end)
                        if (not check or check['subject'].casefold()!=subject
                                or check['listener'] and addressed_owners(check['listener'],names)!=followers):
                            continue
                    if proof:=exchange_witnesses(text,locations,offsets,block_order,start,follow_end):
                        yield fragment,guide,proof
                    break
                break


def contrasted_ability_replies(fragments, roles, blocks, order, speaker, *, manual=None):
    """Trace a reply that contrasts the abilities of two established interlocutors."""
    from .dialogue_analysis import visible_source
    from .dialogue_context import vocative

    for lead,question,reply in zip(fragments,fragments[1:],fragments[2:]):
        if reply.get('reporting_parts') or not (asker:=speaker(question)):
            continue
        if any(len(row['parts'])!=1 or row['scene']!=reply['scene'] or row['continued'] or row['mixed_delimiters']
               or any(row.get(k) for k in ('narrative_use','spoken_form','shared_dialogue','first_person_report'))
               for row in (lead,question,reply)):
            continue
        first,asked,answered = (row['parts'][0] for row in (lead,question,reply))
        a,b,c = (order[part['block']] for part in (first,asked,answered))
        if (b,c)!=(a+1,a+2):
            continue
        prior,prompt,answer = texts = [visible_source(block) for block in blocks[a:c+1]]
        start,end = first['start'],first['end']
        reply_start,reply_end = answered['start'],answered['end']
        if (prior[end:].strip() or not (anchor:=NAMED_REACTION_TO_PARTNER.search(prior[:start]))
                or not FIRST_PERSON_REPLY.search(prior,start+1,end-1)
                or not ABILITY_QUESTION.fullmatch(prompt,asked['start']+1,asked['end']-1)
                or answer[reply_end:].strip() or not (reaction:=EMBARRASSED_BEAT.fullmatch(answer,0,reply_start))
                or not CONTRASTED_ABILITY.search(answer,reply_start+1,reply_end-1)):
            continue
        beat = reaction['subject'].casefold()
        partner = anchor['partner']
        names = named_roles(roles,reply['scene'])
        owners = addressed_owners(anchor['actor'],names)
        if len(owners)!=1 or beat==partner or not compatible(roles[asker],partner):
            continue
        owner, = owners
        if (owner==asker or speaker(lead) not in (None,owner) or speaker(reply) not in (None,owner)
                or not compatible(roles[owner],beat) or owner in reply.get('excluded_speakers',())
                or vocative(answer[reply_start+1:reply_end-1],names)==owner):
            continue
        proof = []
        for block,text,left,right in zip(blocks[a:c+1],texts,(anchor.start('actor'),0,0),
                                         (end,len(prompt),reply_end),strict=True):
            part = {'block':block.id,'start':left,'end':right}
            if block.issue or block.role!='body' or protected_ownership(block,part) or manual and manual.get(block.id):
                break
            proof.append({**part,'visible_sha256':digest(text[left:right].encode())})
        else:
            yield reply,owner,proof


def accepted_offers(fragments, roles, blocks, order, attributed_name, *, manual=None):
    """Keep an interrupted appeal and its celebration with the person who offered to help."""
    from .dialogue_analysis import visible_source
    from .dialogue_interjections import SUBJECT

    source = {}
    for i,(appeal,permission,relief) in enumerate(zip(fragments,fragments[1:],fragments[2:])):
        listener = permission['speaker']
        if (not i or not listener or permission.get('basis')!='explicit_reporting_clause'
                or not person_name(roles[listener]['label'])
                or any(q['speaker'] is not None for q in (appeal,relief))
                or any(len(q['parts'])!=1 or q['continued'] or q['scene']!=appeal['scene']
                       or q.get('narrative_use') or q.get('spoken_form') or q.get('shared_dialogue')
                       for q in (appeal,permission,relief))):
            continue
        appeal_part,permission_part,relief_part = (q['parts'][0] for q in (appeal,permission,relief))
        a,b,c = (order[p['block']] for p in (appeal_part,permission_part,relief_part))
        if (b,c)!=(a+1,a+2):
            continue
        for index in (a,b,c):
            if index not in source:
                source[index] = visible_source(blocks[index])
        appeal_text,permission_text,relief_text = (source[index] for index in (a,b,c))
        appeal_words = appeal_text[appeal_part['start']+1:appeal_part['end']-1].strip()
        permission_words = permission_text[permission_part['start']+1:permission_part['end']-1].strip()
        relief_words = relief_text[relief_part['start']+1:relief_part['end']-1].strip()
        if (appeal_text[appeal_part['end']:].strip() or relief_text[relief_part['end']:].strip()
                or permission_text[:permission_part['start']].strip()
                or not (named_report:=PERMISSION_REPORT.fullmatch(permission_text,permission_part['end']))
                or not appeal_words.endswith(('—','–','--')) or not SECOND_PERSON.search(appeal_words)
                or not PERMISSION_TO_JOIN.fullmatch(permission_words) or not HAPPY_RESPONSE.fullmatch(relief_words)
                or not (requester:=INTERRUPTED_APPEAL_BEAT.fullmatch(appeal_text,0,appeal_part['start']))
                or not (reaction:=RELIEF_BEAT.fullmatch(relief_text,0,relief_part['start']))
                or requester['subject']!=reaction['subject']):
            continue
        pronoun = requester['subject'].casefold()
        if requester['possessive'] and SUBJECT[requester['possessive']]!=pronoun:
            continue
        earlier = fragments[i-1]
        if (len(earlier['parts'])!=1 or earlier['scene']!=appeal['scene'] or earlier['continued']
                or earlier.get('narrative_use') or earlier.get('spoken_form')):
            continue
        pre = earlier['parts'][0]
        start_index = order[pre['block']]
        if start_index not in source:
            source[start_index] = visible_source(blocks[start_index])
        prior = source[start_index]
        if start_index==a-1 and prior[pre['start']+1:pre['end']-1].strip() in ('…','...'):
            if (i<2 or prior[:pre['start']].strip()
                    or not SILENT_CONSIDERATION.fullmatch(prior,pre['end'])):
                continue
            earlier = fragments[i-2]
            if len(earlier['parts'])!=1 or earlier['scene']!=appeal['scene'] or earlier['continued']:
                continue
            pre = earlier['parts'][0]
            start_index = order[pre['block']]
            if start_index!=a-2:
                continue
            if start_index not in source:
                source[start_index] = visible_source(blocks[start_index])
            prior = source[start_index]
        elif start_index!=a-1:
            continue
        offered = attributed_name(earlier)
        names = named_roles(roles,appeal['scene'])
        if (not offered or offered==listener or not person_name(roles[offered]['label'])
                or addressed_owners(named_report['actor'],names)!={listener}
                or earlier.get('narrative_use') or earlier.get('spoken_form')
                or not compatible(roles[offered],pronoun)
                or not OFFER_OF_HELP.search(prior,pre['start']+1,pre['end']-1)
                or prior[pre['end']:].strip() and earlier.get('basis')!='explicit_reporting_clause'):
            continue
        proof = []
        for index in range(start_index,c+1):
            block = blocks[index]
            value = source[index]
            start = pre['start'] if index==start_index else 0
            part = {'block':block.id,'start':start,'end':len(value)}
            if (block.issue or block.role!='body' or protected_ownership(block,part)
                    or manual and manual.get(block.id)):
                break
            proof.append({**part,'visible_sha256':digest(value[start:].encode())})
        else:
            yield (appeal,relief),offered,proof


def answers_with_witnesses(text, quotes, locations, reports, roles, block_order, *, repeated_questions=False,
                           reported_reactions=False, reciprocal_addresses=False, reported_exchanges=False,
                           returning_exchanges=False, displayed_questions=False, silent_resumptions=False,
                           group_questions=False):
    """Resolve a source-owned response using a named action or a confirmed name answer."""
    offsets = [start for _,start,_ in locations]
    own = [reports.get(quote['fragment']['id']) for quote in quotes]
    for i in range(1,len(quotes)):
        question,reply = quotes[i-1:i+1]
        fragment = reply['fragment']
        if (fragment['speaker'] is not None or len(fragment['parts'])!=1 or fragment.get('continued')
                or fragment.get('narrative_use') or fragment.get('spoken_form')):
            continue
        names = named_roles(roles,fragment['scene'])
        caller = question['fragment']['speaker']
        if identity:=name_answer(text,quotes,own,i):
            if i+1 == len(quotes):
                continue
            report, witness = own[i:i+2]
            next_quote = quotes[i+1]
            name, *_ = identity
            owners = addressed_owners(name,names)
            acknowledgement = ACKNOWLEDGED_NAME.fullmatch(spoken(text,next_quote))
            if (len(owners)!=1 or not acknowledgement or not report or not witness
                    or addressed_owners(acknowledgement['name'],names)!=owners
                    or {report['actor'].casefold(),witness['actor'].casefold()}!={'he','she'}
                    or report['verb'] not in ('said','answered','replied')
                    or reply['end']>report['reporting_start']
                    or text[reply['end']:report['reporting_start']].strip(' ,\t')
                    or not next_quote['end']<=witness['reporting_start']
                    or next_quote['start']-report['reporting_end']>360
                    or NEW_PARTICIPANT.search(text,report['reporting_end'],next_quote['start'])):
                continue
            owner, = owners
            acknowledged_by = next_quote['fragment']['speaker']
            if (owner in (caller,acknowledged_by) or caller and acknowledged_by and caller!=acknowledged_by
                    or not compatible(roles[owner],report['actor'].casefold())):
                continue
            proof = exchange_witnesses(text,locations,offsets,block_order,question['start'],report['reporting_end'])
            confirmation = exchange_witnesses(text,locations,offsets,block_order,
                                               next_quote['start'],witness['reporting_end'])
            if proof and confirmation:
                yield fragment,owner,report,[*proof,*confirmation]
            continue

        asked = spoken(text,question)
        if own[i] or not asked.endswith('?') or not AFFIRMATIVE_ANSWER.match(spoken(text,reply)):
            continue
        index = bisect_right(offsets,reply['start'])-1
        if index==0:
            continue
        (previous,_,previous_end),(current,begin,_) = locations[index-1:index+1]
        if (question['fragment']['parts'][-1]['block']!=previous.id
                or fragment['parts'][0]['block']!=current.id
                or text[question['end']:previous_end].strip()):
            continue
        reaction = NAMED_REACTION_ANSWER.fullmatch(text,begin,reply['start'])
        if not reaction or reaction['echo'] and not re.search(
                r'\b'+re.escape(reaction['echo'])+r'\b',asked,re.I):
            continue
        owners = addressed_owners(reaction['actor'],names)
        if len(owners)==1 and caller not in owners:
            owner, = owners
            if proof:=exchange_witnesses(text,locations,offsets,block_order,question['start'],reply['end']):
                yield fragment,owner,None,proof
    if repeated_questions:
        yield from answers_after_clarification(text,quotes,locations,reports,roles,block_order,offsets)
    if reported_reactions:
        yield from reactions_with_witnesses(text,quotes,locations,reports,roles,block_order,offsets)
    if reciprocal_addresses:
        yield from reciprocal_address_replies(text,quotes,locations,reports,roles,block_order,offsets)
    if reported_exchanges:
        yield from answered_summons(text,quotes,locations,reports,roles,block_order,offsets)
        yield from recalled_responses(text,quotes,locations,reports,roles,block_order,offsets)
    if returning_exchanges:
        yield from returning_caller_exchanges(text,quotes,locations,reports,roles,block_order,offsets)
    if displayed_questions:
        yield from questions_after_displayed_requests(text,quotes,locations,reports,roles,block_order,offsets)
    if silent_resumptions:
        yield from resumes_after_silence(text,quotes,locations,reports,roles,block_order,offsets)
    if group_questions:
        yield from addressed_group_questions(text,quotes,locations,reports,roles,block_order,offsets)


def addressed_group_questions(text, quotes, locations, reports, roles, block_order, offsets):
    """Link a turn toward a group to its question and the group's immediate response."""
    for quote in quotes:
        fragment = quote['fragment']
        if (fragment.get('basis') not in (None,'contextual_speaker') or fragment['id'] in reports
                or len(fragment['parts'])!=1 or fragment.get('continued') or fragment.get('narrative_use')
                or fragment.get('spoken_form')):
            continue
        line = spoken(text,quote)
        if not line.endswith('?') or not SECOND_PERSON.search(line):
            continue
        i = bisect_right(offsets,quote['start'])-1
        if i+1==len(locations):
            continue
        _,start,end = locations[i]
        _,reply_start,reply_end = locations[i+1]
        if (text[quote['end']:end].strip() or text[end:reply_start]!='\n\n'
                or not (turn:=TURN_TO_GROUP.fullmatch(text,start,quote['start']))
                or not (response:=GROUP_ACKNOWLEDGMENT.match(text,reply_start,reply_end))):
            continue
        names = named_roles(roles,fragment['scene'])
        actors = addressed_owners(turn['actor'],names)
        if len(actors)!=1:
            continue
        owner, = actors
        if fragment['speaker'] not in (None,owner) or addressed_role(line,names)==owner:
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,turn.start(),response.end()):
            yield fragment,owner,None,proof


def question_anchor(text, quote, reports, locations, offsets, names, owner):
    lead = quote['fragment']
    if report:=own_report(quote,reports):
        return min(quote['start'],report['reporting_start']),max(quote['end'],report['reporting_end'])
    if lead.get('basis')!='contextual_speaker':
        return None
    choices = lead.get('candidates',())
    if len(choices)!=1 or choices[0]['speaker']!=owner:
        return None
    for evidence in choices[0]['evidence']:
        if evidence['kind']!='adjacent_action':
            continue
        part = evidence['source']
        block,start,_ = locations[bisect_right(offsets,quote['start'])-1]
        a,b = start+part['start'],start+part['end']
        if (part['block']==block.id and b<quote['start']
                and addressed_owners(text[a:b],names)=={owner}):
            return a,quote['end']
    return None


def resumes_after_silence(text, quotes, locations, reports, roles, block_order, offsets):
    """Carry a questioner's voice into their answer after an explicit lack of reply."""
    for question,head,tail in zip(quotes,quotes[1:],quotes[2:]):
        lead,first,second = (row['fragment'] for row in (question,head,tail))
        owner = lead['speaker']
        if (not owner or first['speaker'] is not None or second['speaker'] is not None
                or second['id'] in reports
                or any(len(row['parts'])!=1 or row.get('continued') or row.get('narrative_use')
                       or 'spoken_form' in row for row in (lead,first,second))
                or first['parts'][0]['block']!=second['parts'][0]['block']
                or not spoken(text,question).endswith('?')
                or not RESUME_OTHERWISE.fullmatch(spoken(text,head))
                or spoken(text,tail)[-1:] not in ('.','?','!')):
            continue
        report = reports.get(first['id'])
        if (not report or not head['end']<=report['reporting_start']<report['reporting_end']<=tail['start']
                or text[head['end']:report['reporting_start']].strip(' \t')
                or not (tag:=RESUME_REPORT.fullmatch(text,report['reporting_start'],tail['start']))
                or not compatible(roles[owner],tag['actor'].casefold())):
            continue
        names = named_roles(roles,lead['scene'])
        anchor = question_anchor(text,question,reports,locations,offsets,names,owner)
        if not anchor or not NO_REPLY.fullmatch(text,anchor[1],head['start']):
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,anchor[0],tail['end']):
            yield first,owner,report,proof
            yield second,owner,report,proof


def questions_after_displayed_requests(text, quotes, locations, reports, roles, block_order, offsets):
    """Identify the person who acts on an instruction and asks about its displayed result."""
    for directive,question,answer,follow in zip(quotes,quotes[1:],quotes[2:],quotes[3:]):
        request,target,response,objection = (row['fragment'] for row in (directive,question,answer,follow))
        responder = response['speaker']
        if (not responder or request['speaker']!=responder or not own_report(directive,reports)
                or target['speaker'] is not None or target['id'] in reports or not question['bare']
                or any(len(row['parts'])!=1 or row.get('continued') or row.get('narrative_use')
                       or 'spoken_form' in row for row in (request,target,response,objection))
                or not COMMAND.match(spoken(text,directive))):
            continue
        if not (report:=own_report(answer,reports)) or not answer['end']<=report['reporting_start']:
            continue
        if (text[question['end']:answer['start']]!='\n\n'
                or text[answer['end']:report['reporting_start']].strip(' ,\t')
                or text[report['reporting_end']:follow['start']]!='\n\n'
                or not SECOND_PERSON.search(spoken(text,answer))):
            continue
        if not (display:=DISPLAYED_REQUEST.fullmatch(text,directive['end'],question['start'])):
            continue
        asked = spoken(text,question)
        action = display['action']
        forms = {action,action+'s',action+'ed',action+'ing'}
        if action.endswith('e'):
            forms.update((action+'d',action[:-1]+'ing'))
        if (not asked.endswith('?') or not SECOND_PERSON.search(asked)
                or forms.isdisjoint(re.findall(r'[a-z]+',asked.casefold()))):
            continue
        names = named_roles(roles,target['scene'])
        actors = addressed_owners(display['actor'],names)
        if len(actors)!=1 or responder in actors or objection['speaker'] not in (*actors,None):
            continue
        listeners = {owner for sentence in SENTENCE_BREAK.split(spoken(text,follow))
                     if (owner:=addressed_role(sentence,names))}
        if listeners!={responder}:
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,directive['start'],follow['end']):
            owner, = actors
            yield target,owner,None,proof


def returning_caller_exchanges(text, quotes, locations, reports, roles, block_order, offsets):
    """Use a named return and an explicit repeated report to preserve a two-person exchange."""
    for i in range(len(quotes)-5):
        call,detail,request,ack,resumed,reaction = quotes[i:i+6]
        rows = [row['fragment'] for row in (call,detail,request,ack,resumed,reaction)]
        if (any(len(row['parts'])!=1 or row['continued'] or row.get('narrative_use')
                or row.get('spoken_form') for row in rows)
                or not HESITANT_ADDRESS.fullmatch(spoken(text,call))
                or not REPEAT_REQUEST.fullmatch(spoken(text,request)) or not SECOND_PERSON.search(spoken(text,detail))
                or any(rows[index]['id'] in reports for index in (1,2))):
            continue
        testimony = own_report(ack,reports)
        respondent = rows[3]['speaker']
        if not testimony or not respondent or rows[4]['speaker']!=respondent:
            continue
        starts = [row['start']-fragment['parts'][0]['start']
                  for row,fragment in zip((call,detail,request,ack,resumed,reaction),rows,strict=True)]
        returned = RETURNED_CALLER.search(text,starts[0],call['start'])
        quiet = QUIET_REPORT.fullmatch(text,call['end'],detail['start'])
        stare = NAMED_STARE.fullmatch(text,starts[2],request['start'])
        breath = REACTION_REPORT.match(text,reaction['end'])
        if (not returned or not quiet or not stare or not breath or starts[0]!=starts[1] or starts[3]!=starts[4]
                or starts[5]!=reaction['start'] or text[detail['end']:starts[2]]!='\n\n'
                or text[request['end']:starts[3]]!='\n\n' or text[resumed['end']:starts[5]]!='\n\n'):
            continue
        names = named_roles(roles,rows[5]['scene'])
        subjects = addressed_owners(stare['name'],names)
        if (addressed_owners(returned['name'],names)!={respondent} or len(subjects)!=1
                or respondent in subjects or not compatible(roles[respondent],quiet['subject'].casefold())):
            continue
        subject, = subjects
        candidates = [(rows[0],respondent),(rows[1],respondent),(rows[2],subject),(rows[5],subject)]
        if (not compatible(roles[subject],breath['subject'].casefold())
                or any(fragment['speaker'] not in (None,owner) for fragment,owner in candidates)):
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,returned.start(),breath.end()):
            for fragment,owner in candidates:
                if fragment['speaker'] is None:
                    yield fragment,owner,None,proof


def answered_summons(text, quotes, locations, reports, roles, block_order, offsets):
    """Follow an explicitly tagged call and a named reaction into the caller's reply."""
    for call,challenge,answer in zip(quotes,quotes[1:],quotes[2:]):
        first,middle,last = (row['fragment'] for row in (call,challenge,answer))
        if (not first['speaker'] or last['speaker'] is not None or last['id'] in reports
                or not answer['bare'] or any(len(f['parts'])!=1 or f['continued'] or f.get('narrative_use')
                                           or f.get('spoken_form') for f in (first,middle,last))):
            continue
        tag = own_report(call,reports)
        if (not tag or not BOSS_CALL.fullmatch(spoken(text,call))
                or not ASKING_PURPOSE.fullmatch(spoken(text,challenge)) or not BOSS_REPLY.search(spoken(text,answer))):
            continue
        start = challenge['start']-middle['parts'][0]['start']
        turn = TURN_TO_CALLER.fullmatch(text,start,challenge['start'])
        if (not turn or not call['end']<=tag['reporting_start']<tag['reporting_end']<=start
                or text[call['end']:tag['reporting_start']].strip(' ,\t')
                or text[tag['reporting_end']:start]!='\n\n' or text[challenge['end']:answer['start']]!='\n\n'):
            continue
        names = named_roles(roles,last['scene'])
        owners = addressed_owners(turn['name'],names)
        if (len(owners)!=1 or first['speaker'] in owners or middle['speaker'] is not None and middle['speaker'] not in owners
                or NEW_PARTICIPANT.search(turn[0])
                or any(role not in owners and re.search(r'\b'+re.escape(name)+r'\b',turn[0])
                       for name,role in names.items())):
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,call['start'],answer['end']):
            yield last,first['speaker'],None,proof


def recalled_responses(text, quotes, locations, reports, roles, block_order, offsets):
    """Link quoted past speech to its named report and the following named outburst."""
    for first,middle,last in zip(quotes,quotes[1:],quotes[2:]):
        fragments = [row['fragment'] for row in (first,middle,last)]
        if (any(len(row['parts'])!=1 or row['continued'] or row.get('narrative_use')
                or row.get('spoken_form') for row in fragments)
                or len({row['parts'][0]['block'] for row in fragments})!=1
                or any(row['speaker'] is not None or row['id'] in reports for row in fragments[1:])):
            continue
        start = first['start']-fragments[0]['parts'][0]['start']
        recall = RECALLED_FIRST.search(text,start,first['start'])
        reported = RECALLED_ALTERNATIVE.fullmatch(text,first['end'],middle['start'])
        outburst = RECALLED_OUTBURST.fullmatch(text,middle['end'],last['start'])
        if (not recall or not reported or not outburst or not spoken(text,middle).endswith('?')
                or not FIRST_PERSON_REPLY.search(spoken(text,last))):
            continue
        names = named_roles(roles,fragments[-1]['scene'])
        owners = [addressed_owners(match['name'],names) for match in (reported,outburst)]
        if any(len(group)!=1 for group in owners) or owners[0]==owners[1]:
            continue
        outburst_owner, = owners[1]
        if not compatible(roles[outburst_owner],outburst['subject'].casefold()):
            continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,recall.start(),last['end']):
            for fragment,group in zip(fragments[1:],owners,strict=True):
                owner, = group
                yield fragment,owner,None,proof


def reciprocal_address_replies(text, quotes, locations, reports, roles, block_order, offsets):
    """Corroborate a named actor's reply through the two printed addressees."""
    for left,right in pairwise(quotes):
        caller,reply = left['fragment'],right['fragment']
        if (not caller['speaker'] or reply['speaker'] is not None or reply['id'] in reports
                or any(len(f['parts'])!=1 or f['continued'] or f.get('narrative_use')
                       or f.get('spoken_form') or f.get('first_person_report') for f in (caller,reply))):
            continue
        spoken_reply = spoken(text,right)
        greeting = RECIPROCAL_GREETING.match(spoken_reply)
        if not greeting or not FIRST_PERSON_REPLY.match(spoken_reply[greeting.end():].lstrip()):
            continue
        a,b = (bisect_right(offsets,row['start'])-1 for row in (left,right))
        if b-a not in (1,2) or any(text[row['end']:locations[i][2]].strip()
                                   for i,row in ((a,left),(b,right))):
            continue
        start = offsets[a]
        reaction = NAMED_REACTION_ANSWER.fullmatch(text,start,left['start'])
        laugh = LAUGHING_ACTOR.fullmatch(text,offsets[b],right['start'])
        if not reaction or reaction['echo'] or not laugh:
            continue
        names = named_roles(roles,reply['scene'])
        owners = addressed_owners(laugh['name'],names)
        listeners = addressed_owners(reaction['actor'],names)
        if len(owners)!=1 or listeners!={caller['speaker']} or owners==listeners:
            continue
        owner, = owners
        first_sentence = re.split(r'(?<=[.!?])\s+',spoken(text,left),maxsplit=1)[0]
        if addressed_role(first_sentence,names)!=owner:
            continue
        addressees = addressed_owners(greeting['name'],names)
        short = normalize_name(greeting['name'])
        if not addressees and len(short)>=4:
            addressees = {role for name,role in names.items()
                          if person_name(name) and normalize_name(name).split()[0].startswith(short)}
        if addressees!=listeners:
            continue
        if b-a==2:
            _,begin,end = locations[a+1]
            bridge = text[begin:end]
            if (not re.match(re.escape(reaction['actor'])+r'\b',bridge)
                    or NEW_PARTICIPANT.search(bridge)
                    or any(actor not in listeners and re.search(r'\b'+re.escape(name)+r'\b',bridge)
                           for name,actor in names.items())):
                continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,start,right['end']):
            yield reply,owner,None,proof


def answers_after_clarification(text, quotes, locations, reports, roles, block_order, offsets):
    """Tie an answer to the named listener after the caller restates a question."""
    for i in range(len(quotes)-3):
        question,clarification,repeated,answer = quotes[i:i+4]
        caller,listener,restatement,reply = (row['fragment'] for row in (question,clarification,repeated,answer))
        if (reply['speaker'] is not None or not caller['speaker'] or not repeated['bare'] or not answer['bare']
                or any(row['id'] in reports for row in (listener,restatement,reply))
                or any(len(row['parts'])!=1 or row['continued'] or row.get('narrative_use')
                       or row.get('spoken_form') or row.get('first_person_report')
                       for row in (caller,listener,restatement,reply))):
            continue
        report = own_report(question,reports)
        asked = spoken(text,question).casefold()
        restated = spoken(text,repeated).casefold()
        answered = spoken(text,answer)
        if (not report or not asked.endswith('?') or not SECOND_PERSON.search(asked)
                or not CLARIFYING_QUESTION.fullmatch(spoken(text,clarification))
                or not restated.endswith(asked) or not FIRST_PERSON_REPLY.search(answered)
                or not SECOND_PERSON.search(answered)):
            continue
        extra = restated[:-len(asked)].rstrip()
        if not extra.endswith(('.', '?', '!', '…')) or not SECOND_PERSON.search(extra):
            continue
        reaction_start = clarification['start']-listener['parts'][0]['start']
        if (not question['end']<=report['reporting_start']<report['reporting_end']<=reaction_start
                or text[question['end']:report['reporting_start']].strip(' ,\t')
                or text[report['reporting_end']:reaction_start]!='\n\n'
                or text[clarification['end']:repeated['start']]!='\n\n'
                or text[repeated['end']:answer['start']]!='\n\n'):
            continue
        reaction = NAMED_REACTION_ANSWER.fullmatch(text,reaction_start,clarification['start'])
        if not reaction or reaction['echo']:
            continue
        owners = addressed_owners(reaction['actor'],named_roles(roles,reply['scene']))
        if len(owners)!=1 or caller['speaker'] in owners or restatement['speaker'] not in (None,caller['speaker']):
            continue
        owner, = owners
        if listener['speaker'] not in (None,owner):
            continue
        proof = exchange_witnesses(text,locations,offsets,block_order,question['start'],answer['end'])
        if [part['block'] for part in proof] == [
                row['parts'][0]['block'] for row in (caller,listener,restatement,reply)]:
            yield reply,owner,None,proof


def reactions_with_witnesses(text, quotes, locations, reports, roles, block_order, offsets):
    """Keep a proven speaker through a vocal action or a narrated self-correction."""
    from .dialogue_analysis import INLINE_CUTOFF_REACTION

    for index,(left,right) in enumerate(pairwise(quotes)):
        first,second = left['fragment'],right['fragment']
        if (second['speaker'] is not None or second['id'] in reports
                or any(len(f['parts'])!=1 or f['continued'] or f.get('narrative_use')
                       or f.get('spoken_form') or f.get('first_person_report') for f in (first,second))
                or first['parts'][0]['block']!=second['parts'][0]['block']
                or text[left['start']]!=text[right['start']]):
            continue
        owner = first['speaker']
        if owner is None or (first.get('basis')=='contextual_speaker'
                             and reports.get(first['id'],{}).get('verb')=='gasped'):
            if result:=revealed_speaker(text,left,right,quotes[index-1] if index else None,
                                        locations,offsets,roles,reports,block_order):
                speaker,report,proof = result
                if owner is None:
                    yield first,speaker,report,proof
                if owner in (None,speaker):
                    yield second,speaker,None,proof
            continue
        anchor = left
        if report:=own_report(left,reports):
            stop = report['reporting_end']
            if (not left['end']<=report['reporting_start']<stop<=right['start']
                    or text[left['end']:report['reporting_start']].strip(' \t,')
                    or text[left['end']-2]!=',' or text[stop-1]!=','
                    or not ATTACHED_LAUGH.fullmatch(text,stop,right['start'])):
                continue
        else:
            aside = INLINE_CUTOFF_REACTION.fullmatch(text,left['end'],right['start']+1)
            if (not index or not first['mixed_delimiters'] or not aside
                    or not compatible(roles[owner],aside['subject'].casefold())
                    or not RETRACTION.match(spoken(text,right))):
                continue
            anchor = quotes[index-1]
            prior = anchor['fragment']
            report = own_report(anchor,reports)
            if (not report or prior['speaker']!=owner or first.get('mention')!=prior.get('mention')
                    or prior['parts'][0]['block']!=first['parts'][0]['block']
                    or not anchor['end']<=report['reporting_start']<report['reporting_end']<=left['start']
                    or text[report['reporting_end']:left['start']].strip()):
                continue
        if proof:=exchange_witnesses(text,locations,offsets,block_order,anchor['start'],right['end']):
            yield second,owner,None,proof


def revealed_speaker(text, left, right, previous, locations, offsets, roles, reports, block_order):
    """Resolve a pronoun speech report after an immediately preceding named introduction."""
    first = left['fragment']
    report = reports.get(first['id'])
    if (not report or report['verb']!='gasped' or report['actor'].casefold() not in ('he','she')
            or not left['end']<=report['reporting_start']<report['reporting_end']<=right['start']
            or text[left['end']:report['reporting_start']].strip(' \t,')
            or text[report['reporting_end']:right['start']].strip()
            or not SECOND_PERSON.match(spoken(text,right))):
        return None
    index = bisect_right(offsets,left['start'])-1
    if not index or offsets[index]!=left['start']:
        return None
    _,begin,end = locations[index-1]
    if previous and previous['end']>begin:
        return None
    if not (reveal:=RELATION_REVEAL.match(text,begin,end)):
        return None
    pronoun = 'she' if reveal['relation']=='girlfriend' else 'he'
    if report['actor'].casefold()!=pronoun:
        return None
    name = reveal['name']
    repeated = re.match(rf"[^.!?\r\n]{{0,48}}\b{re.escape(name)}\.",text[reveal.end():end])
    if not repeated:
        return None
    background = text[reveal.end()+repeated.end():end]
    if not RELATION_RECOLLECTION.match(background) or NEW_PARTICIPANT.search(background):
        return None
    names = named_roles(roles,first['scene'])
    owners = addressed_owners(name,names)
    called = spoken(text,left)
    listeners = addressed_owners(called[:-1],names) if called.endswith('?') else set()
    if len(owners)!=1 or len(listeners)!=1 or owners==listeners:
        return None
    owner, = owners
    if not compatible(roles[owner],pronoun) or any(
            actor!=owner and re.search(r'\b'+re.escape(label)+r'\b',background) for label,actor in names.items()):
        return None
    proof = exchange_witnesses(text,locations,offsets,block_order,begin,right['end'])
    return (owner,report,proof) if proof else None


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
