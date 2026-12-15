"""Rank source-linked speaker evidence without recycling guessed turns."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from functools import cache
from itertools import pairwise
from pathlib import Path
import re

from .cast_spoken_forms import WRITING_ACTION, WRITTEN_REPORT, writing_subject
from .core import digest, loadjson
from .dialogue_identity import PERSON_TOKEN, SELF_NAME, TITLES, address, in_scene, normalize_name, scene_scope, source_at
from .source_passages import adjacent_native_lines, compact_soft_wraps, reading_evidence


NARRATED_ACTION = re.compile(
    r'''\s*(?P<subject>He|She|They)\s+[a-z]+\b(?:[^.!?;:"“”‘’]|(?<=\w)’(?=\w)){0,175}\.\s*''')
UNADDRESSED_LISTENER = re.compile(
    rf'\s*\ufeff?[—–]\s*(?P<pronoun>he|she|they)\s+(?:did not|didn[’\']t)\s+address\s+'
    rf'(?P<listener>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})\s*\ufeff?[—–]\s*')
HANDOFF = re.compile(r'\b(?:listened|listening|waited|waiting|fell silent|said no more)\b',re.I)
APPEAL_OUTCOME = re.compile(
    r'\s*(?:(?:but|yet|still)\s+)?the\s+(?:appeal|argument|plea|protest|objection|request|warning)\s+'
    r'(?:went home|took effect|made an impression|'
    r'(?:had|seemed to have) (?:gone home|taken effect|made an impression))\.\s*', re.I)
OTHER_SUBJECT = re.compile(r"\b(?:as|while|but|and)\s+(?P<subject>[A-Z][\w’'-]*|he|she|they)\s+")
SHORT_REPLY = re.compile(r'\s*(?:yes|no|thanks|thank you|of course|certainly)[.!?…]*\s*',re.I)
REPORT_MODIFIER = re.compile(
    r"(?:['’]s\s+(?:ghost|spirit|apparition))?\s*,\s*"
    r"(?:(?:still|clearly|visibly|rather|a little|plainly)\s+)?"
    r"(?:afraid|alarmed|amazed|amused|angry|apologetic|ashamed|baffled|concerned|confused|"
    r"curious|embarrassed|exasperated|frightened|impatient|indignant|nervous|puzzled|"
    r"relieved|startled|surprised|thoughtful|worried|frowning|smiling|shivering|trembling|"
    r"(?:leaning|settling|sitting|standing)\s+(?:near|beside|by|against)\s+(?:a|the)\s+"
    r"[a-z-]+(?:\s+[a-z-]+){0,2})\.\s*")
CONTINUATION_MANNER = re.compile(
    r"\s*(?:(?:(?:rather|quite|very|still|more|most|less)\s+)?[a-z-]+ly"
    r"|after\s+a\s+(?:(?:moment|instant)['’]s|brief|short)\s+consideration"
    r"|in\s+(?:a|an|his|her)\s+(?:[a-z-]+\s+){0,4}(?:tone|tones|voice)"
    r"(?:\s+of\s+(?:[a-z-]+\s+){0,2}[a-z-]+)?)\s*\.\s*")
CONTINUATION_VOICE_LOCATION = re.compile(
    r'\s*(?:coming|proceeding|issuing)\s+from\s+(?:the|a|an)\s+[^,.!?;:]{1,160}\.\s*')
CONTINUATION_PAUSE = re.compile(
    r'\s*then\s+(?P<subject>he|she|they)\s+paused'
    r'(?:\s*:\s*(?P=subject)\s+(?:found|noticed|saw)\s+[^,.!?;:]{1,110})?\.\s*')
PERSONAL_APPOSITION = re.compile(r'\s*(?:my|our)\s+[a-z-]+(?:\s+[a-z-]+){0,3}\.\s+')
POSSESSIVE_DESCRIPTION = re.compile(
    r'\s*(?:(?:Sweat|Tears|Blood)\s+[a-z\s-]+?\s+)?'
    r'(?P<owner>His|Her|Their|his|her|their)\s+'
    r'(?:[a-z-]+\s+){0,2}(?:eyes?|brows?|face|cheeks?|lips?|chin|jaw|forehead|'
    r'hands?|fingers?|arms?|shoulders?|head|hat|collar|hair)\b[a-z\s,-]*\.\s*')
ANOTHER_PERSON = re.compile(r'\b(?:I|me|we|us|she|he|they|him|her|them|hers|his|their|theirs|'
                            r'someone|anyone|another)\b',re.I)
COMMAND = re.compile(
    r'(?:please\s+)?(?:line up|stay|wait|stand|come|sit|keep|follow|listen|take|tell|bring|go|'
    r'get|hold|put|look|open|close|move|run|turn)(?:\s|[.!…]|$)',re.I)
INWARD_REACTION = re.compile(r'[ \t]+(?:felt|thought|wondered|remembered|realized)\b')
INSPECTS_OWN_OBJECT = re.compile(
    r'[ \t]+(?:(?:had to|needed to|stopped to)[ \t]+)?'
    r'(?:(?:double-)?check(?:ed)?|look(?:ed)? at|examin(?:e|ed)|inspect(?:ed)?|'
    r'glanc(?:e|ed) at|(?:re)?read|stud(?:y|ied))[ \t]+(?P<possessive>his|her)\b')
ELLIPTICAL_OBSERVATION = re.compile(
    r'[ \t]*(?P<summary>(?:[\w’\x27-]+[ \t]+){0,4}[\w’\x27-]+),[ \t]*'
    r'(?:(?:but|and)[ \t]+)?(?:with|without|except for)[ \t]+[^.!?;:…\r\n“”"]{1,90}'
    r'(?:…|\.{3})[ \t]*')
QUIET_REACTION_VERBS = frozenset(('muttered','murmured','whispered','breathed'))
IMPERSONAL_REFLECTION = re.compile(r'[ \t]*(?:It was|It seemed|It felt)\b')
REFLECTION_HANDOFF = re.compile(r'\b(?:he|she|they|his|her|their)\b',re.I)
NARRATION_LEAD = re.compile(r'\s*(?:(?:After|Before|For|At|In) (?:[a-z-]+[ \t]+){0,6}[a-z-]+,\s*)?')
NEUTER_REFUSAL = re.compile(
    r"\bwhen\s+(?:they|he|she|we|I)\s+(?:found|met|reached|approached)\s+"
    r"(?P<subject>[^,.!?;:“”\"]{1,72}),\s*it\s+"
    r"(?:wouldn['’]t|would\s+not|refused(?:\s+to\s+(?:answer|reply|listen|obey))?)\.\s*$",re.I)
NEUTER_REACTION = re.compile(
    r'(?:^|\bwhen)\s*(?P<subject>[^,.!?;:“”"]{1,72})\s+'
    r'(?:shuddered|shivered|nodded|shrugged|flinched|sighed|leaped\s+back|stepped\s+back)\.\s*$',re.I)
NEUTER_ACTOR = rf'(?:the(?:\s+[a-z][a-z-]*){{1,4}}?|(?-i:{PERSON_TOKEN}(?:\s+{PERSON_TOKEN}){{0,2}}))'
NEUTER_SELF_ACTION = re.compile(
    rf'(?:^|(?<=[.!?]))\s*(?P<subject>{NEUTER_ACTOR})\s+(?:(?:had|has)\s+)?'
    r'(?:blown|braced|curled|drew|drawn|gathered|lifted|pulled|raised|rolled|shook|shaken|'
    r'straightened|stretched|turned)\s+itself\b(?P<rest>[^.!?;:“”"]{0,350})\.\s*$',re.I)
NEUTER_SELF_CONTINUATION = re.compile(r'\band\s+(?:(?:now|then)\s+)?it\s+[a-z]+\b',re.I)
NEUTER_SUBJECT_CHANGE = re.compile(
    r'\b(?:while|as|when|before|after|but)\b|\band\s+(?:(?:now|then)\s+)?'
    r'(?:he|she|they|we|I|the|a|an|someone|somebody|another|[A-Z][a-z]+)\b')
NEUTER_BODY_BEAT = re.compile(
    rf'(?:^|(?<=[.!?]))\s*(?P<subject>{NEUTER_ACTOR})\s+'
    r'(?:sat|stood|got|turned|looked)\s+(?:up|down|round|around|back)\s+and\s+'
    r'(?:shook|brushed|wiped|rubbed)(?:\s+(?:the|some|an?)\s+[a-z-]+'
    r'(?:\s+[a-z-]+){0,3}\s+(?:off|out\s+of|from))?\s+its\s+'
    r'(?:fur|coat|tail|whiskers?|face|ears?|eyes?|head)\.\s*',re.I)
PERSONAL_WELLBEING = re.compile(
    r"\s*how(?:[’']s| (?:is|are))\s+your\s+(?:[a-z-]+\s+){0,3}"
    r"(?:fur|coat|tail|whiskers?|face|ears?|eyes?|head|hands?|feet|legs?|arms?|nose)\b"
    r"[^,.!?;:“”\"]{0,50}\?\s*",re.I)
THANKS_FOR_ASKING = re.compile(r"\bthank(?:s|\s+you)\s+for\s+asking\b",re.I)
SUBJECT_CHANGE = re.compile(r'\b(?:and|but|while|when|then)\s+(?:[A-Z][\w’-]*|he|she|they|I)\b')
REACTION_NARRATION_LEAD = re.compile(r'[ \t]*(?:(?:And )?[Ss]uddenly )?')
ATTACHED_STIFFENING = re.compile(r'[ \t]+stiffened\.[ \t]*')
ATTACHED_WORRY = re.compile(r'[ \t]+(?:was|looked) (?:worried|alarmed|startled)\.[ \t]*')
ATTACHED_LOOK_AROUND = re.compile(r'[ \t]+(?:began|started) (?:looking|glancing) (?:around|round)[—–][ \t]*')
DIRECTED_LOOK_AT_LISTENER = re.compile(
    r'[ \t]+(?:peered|leaned|glanced|looked)(?: (?:over|down|back))? at (?P<listener>him|her)\.[ \t]*')
RESULTING_LOOK = re.compile(
    r'[ \t]*Which meant (?P<speaker>he|she) (?:had|needed) to [^.!?;:—–]{3,95}'
    r'\b(?:look|looked|peer|peered|glance|glanced) at (?P<listener>him|her)\b[^.!?;:—–]{0,45}\.[ \t]*')
REPORTING_HANDOFF = re.compile(r'\b(?:said|asked|answered|replied|shouted|whispered|interrupted)\b',re.I)
PERSON_OBJECT = re.compile(r'\b(?:at|to|with|before|towards?|about|behind|beside)\s*$',re.I)
PARENT_ADDRESS = re.compile(r'\s*(?:oh,\s*)?my (father|mother)!\s*',re.I)
PARENT_SELF_DESCRIPTION = re.compile(
    r"(?:^|[.!?;:]\s+)I(?:\s+am|['’]m)\s+(?:a|an)\s+(?:[a-z-]+\s+){0,5}"
    r"(man|woman|father|mother)(?=[\s,.;:!?—–]|$)",re.I)
PARENT_CONTACT = re.compile(
    r'\s*(?:[a-z]+ly\s+)?(?:taking|clasping|grasping) (his|her) hand\s*,\s*',re.I)
SELF_ACTION = re.compile(
    r'\s+(?:(?:had|has)\s+)?(?:'
    r'(?:lifted|raised|lowered|opened|closed|shut|rubbed|wiped|shook|tilted|bowed|turned)\s+'
    r'(his|her)\s+(?:[a-z-]+\s+){0,3}(?:eyes|eyelids|lids|head|chin|'
    r'eyebrows|hand|hands|shoulders|face|mouth)\b'
    r'|(?:pulled|took|drew)\s+out\s+(his|her)\s+(?:watch|handkerchief|'
    r'notebook|spectacles|glasses|pipe|wallet)\b'
    r'|(?:turned|rolled|lay)\s+on\s+(his|her)\s+(?:side|face|back)\b)')
COMMUNICATION = re.compile(
    r'\s+(?:(?:introduced|greeted|addressed|turned to)\s+[^,.;!?:“”"—]{1,64},?\s+and\s+)?'
    r'(?:explained|clarified|described|told)\s+[^.;!?:“”"—]{1,150}\.\s*$')
VOICE_TRANSITION = re.compile(
    r'\s*(?:(?:Suddenly|Then|Now|At once|Just then)(?:,\s+however,|,)?\s+)?')
VOICE_INTERRUPTION = re.compile(
    r"(?P<genitive>['’]s|[ \t]+s|['’])\s+voice\s+"
    r"(?:broke in|cut in|interrupted)(?:\s+(?:(?:on|upon)\s+)?"
    r"(?:us|me|them|our conversation|our talk|the conversation))?\.\s*$")
NARRATED_TURN = re.compile(
    r'\s+(?:(?:made|cracked)\s+(?:a|another)\s+(?:joke|remark)'
    r'|told\s+(?:(?:me|us)\s+)?(?:a|another)\s+(?:joke|story)'
    r'|asked\s+(?:a|another)\s+question)\.\s*$')
FIRST_PERSON_COORDINATION = re.compile(
    r'\s*(?:We|I)\s+[^,.;!?:“”"]{1,120},?\s+and\s+')
RECIPROCAL_BEAT = re.compile(
    r'\s*(?P<pronoun>He|She)\s+(?:smiled|grinned|laughed|nodded|shrugged)\b'
    r'(?P<action>[^,.!?;:“”"]{0,130}),\s+and\s+we\s+(?:both\s+)?'
    r'(?:(?:touched|clinked|raised)\s+(?:our\s+)?glasses'
    r'|shook hands|exchanged\s+(?:a glance|smiles))\.\s*$')
PERSON_WORDS = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
RECOGNITION = re.compile(r'\bI\s+recogni[sz]ed\s+(?P<object>him|her)'
                         r'(?:\s+(?:at once|at the same moment|immediately|again))?\.\s*\Z')
IDENTIFIED_LISTENER = re.compile(r"You\s+(?:are|were)\s+(?P<label>[^,.!?]+?)\s+who\s+(?P<event>[^!?]+)\.\s*\Z")
DIRECTED_REMARK = re.compile(
    r'\bI\s+(?:(?:said|replied|remarked|observed|answered|explained|spoke)\s+to|(?:told|asked))\s+')
ANSWER_OPENING = re.compile(r'(?:(?:oh\s*,?\s*)?(?:yes|no)|certainly|of course)\b',re.I)
EXCHANGE_MOVEMENT = re.compile(
    r'(?P<subject>He|She)\s+(?:put\s+out|looked|nodded|smiled|turned|held\s+out)\b'
    r'[^.!?;:,“”"]*(?:(?:,?\s+and\s+I\s+(?:took|held|looked|turned|nodded))\b[^.!?;:,“”"]*)?\.\s*')
TURN_TO_LISTENER = re.compile(
    rf'(?<![\w’\x27-])(?P<actor>(?i:he|she)|{PERSON_WORDS})\s+'
    r'(?:(?:stared|frowned|smiled|hesitated|paused)(?:\s+in\s+[a-z]+)?,?\s+and\s+)?'
    r'(?:(?:at last|then|finally)\s+)?(?:turned|looked|glanced)\s+(?:to|at|towards?)\s+'
    rf'(?P<listener>{PERSON_WORDS})(?:\s+with\s+a\s+(?:look|smile|nod|glance)'
    r'(?:\s+of\s+[a-z-]+)?)?\.\s*$')
READING_BEFORE_TURN = re.compile(
    r'[\s,]*(?P<pronoun>he|she)\s+read(?:\s+(?:aloud|out))?\s+(?:the|its)\s+'
    r'(?:legend|inscription|label|words|message|line|note|letter|address|title),?\s+'
    r'(?:and\s+)?then(?:,\s+(?:looking|glancing)\s+at\s+(?:the|its)\s+'
    r'[^,.!?;:“”"\d]{1,64})?,?\s+',re.I)
PICKS_UP_READING = re.compile(
    rf'(?:^|(?<=[.!?])\s+|[,;]\s+(?:and|but)\s+)(?P<actor>{PERSON_WORDS})\s+'
    r'(?:picked up|took up|took|examined|studied|unfolded|opened)\s+'
    r'(?:it(?:\s+up)?|(?:the|a|an)\s+(?:coin|card|note|letter|label|paper|book|sign|tablet))'
    r'(?:\s+and\s+(?:examined|studied|unfolded|opened)\s+it)?'
    r'(?:\s+(?:closely|carefully|thoughtfully))?\.\s*$')
NAME_TITLE = re.compile(r'(?<![\w’\x27-])(?:'+
    '|'.join(title.title() for title in sorted(TITLES))+r')\.?[ \t]+$')
ACKNOWLEDGES_CALL = re.compile(
    rf'\s*(?P<name>{PERSON_WORDS})\s+(?:nodded|bowed)(?:\s+[a-z]+ly)?'
    r'\s+(?:back\s+)?(?:at|to)\s+(?:him|her|them)\.\s*')
QUESTION_LISTENER_NOD = re.compile(
    r'\s*(?P<listener>he|she)\s+nodded\b[^.!?;:“”"\r\n]{0,120}\.\s*',re.I)
QUESTION_VOICE = re.compile(
    r'[ \t]*(?P<speaker>he|she)[ \t]+(?:had to|was forced to)[ \t]+'
    r'(?:ask|call(?: out)?|shout|yell|speak(?: up)?|raise (?:his|her) voice)\b[^.!?;:“”"\r\n]{0,120}\.',re.I)
REPEATED_LISTENER_NOD = re.compile(
    r'[ \t]*(?:(?:it (?:was|had been|seemed)[ \t]+(?:almost )?'
    r'(?:hard|difficult|impossible)[ \t]+[^.!?;:“”"\r\n]{1,115},[ \t]+but[ \t]+)'
    r'|(?:still|nevertheless),[ \t]+)?'
    r'(?:again[ \t]+(?P<early>he|she)[ \t]+nodded|(?P<late>he|she)[ \t]+nodded again)'
    r'[ \t]*\.[ \t]*',re.I)
SECOND_PERSON_QUESTION = re.compile(r'\b(?:you|your)\b[^!?]{0,160}(?:\?!?)[”"]$',re.I)
DIRECTS_CHECK = re.compile(
    r"(?:^|[,;:]\s*)(?:you\s+)?(?:look\s+to\s+see|see|check)\s+"
    r"(?:if|whether)\s+(?P<state>[^,.!?;:“”\"]{1,110})[,.!?]?\s*$",re.I)
FOLLOWS_CHECK = re.compile(
    rf"\s*(?P<name>{PERSON_WORDS})\s+(?:looked|checked|turned)\s+to\s+see\s+"
    r"(?:if|whether)\s+(?P<state>[^,.!?;:“”\"]{1,110})(?=[,.!?;:]|$)")
DO_TENSE = re.compile(r"\b(?:do|does|did)(?P<negative>n['’]t)?\b",re.I)
DESCRIPTION_NAME = re.compile(
    rf'(?P<name>{PERSON_WORDS})(?:\s+is|[’\x27]s|\s+s)\s+(?:our|the)\s+'
    r'(?P<description>[a-z][a-z-]{2,})[.!](?=\s|$)')
INTERRUPTED_ACTION = re.compile(
    rf'\s*(?P<subject>[Tt]he\s+[a-z][a-z-]+|{PERSON_WORDS})\s+'
    r'(?:looked|glanced|turned)\s+(?:(?:[a-z]+ly|for\s+a\s+(?:moment|second))\s+)?'
    rf'(?:at|towards?|to)\s+(?P<recipient>{PERSON_WORDS})\s*(?P<dash>—|--)'
    r'(?:(?!--)[^.!?;:“”‘"—]){1,140}(?P=dash)\s*and\s+then'
    r'(?:,\s+(?:[a-z]+ly|with\s+a\s+(?:bow|nod|smile|grin|sigh|shrug))){0,2},\s*')


@cache
def policy():
    return loadjson(Path(__file__).with_suffix('.json'))


def named_roles(roles, scene):
    labels = defaultdict(set)
    for speaker, role in roles.items():
        if speaker == 'narrator' or not in_scene(scene_scope(role),scene):
            continue
        for label in [role['label'], *role.get('aliases',[])]:
            labels[' '.join(label.split())].add(speaker)
    return {label:next(iter(owners)) for label,owners in labels.items() if len(owners)==1}


def addressed_role(line, names, *, greeting=False, leading_greeting=False, interior_commands=False,
                   interior_sentence=False):
    """Resolve a printed form when the complete or titled name has one owner."""
    if interior_sentence and not re.search(r'["“”‘:;]|(?<!\w)\x27|\b(?:said|called|named|signed|asked|wrote|told|replied)\b',line,re.I):
        # A first-person statement with an explicit object can end in a
        # vocative even when another sentence follows inside the same turn.
        match = re.match(r"^[^.!?,]*\bI\s+(?:[a-z’']+\s+){1,5}(?:him|her|them|it|you|that|this),\s*"
                         r"([^,.!?]+)[.!?]\s+(?=[A-Z])",line)
        if match and not address(line[match.end():]):
            return unique_named_role(match[1],names)
    if not (named:=address(line,greeting=greeting,leading_greeting=leading_greeting,
                           command=COMMAND if interior_commands else None)):
        return None
    return unique_named_role(named[0],names)


def addressed_owners(name, names):
    spoken = normalize_name(name)
    owners = set()
    for label,role in names.items():
        form = normalize_name(label)
        title, _, surname = form.partition(' ')
        if form==spoken or (' ' not in spoken and title in TITLES and surname==spoken):
            owners.add(role)
    return owners


def unique_named_role(name, names):
    """Return the role only when this printed form has a single match."""
    owners = addressed_owners(name, names)
    if len(owners) == 1:
        return next(iter(owners))


def acknowledged_replies(text, quotes, locations, roles, reports, block_order):
    """Join the address, acknowledgment and a literal follow-through by the caller."""
    names = named_roles(roles,quotes[0]['fragment']['scene'])
    blocks = {block.id:i for i,(block,_,_) in enumerate(locations)}

    def state_words(state):
        reduced = DO_TENSE.sub(lambda match:'do not' if match['negative'] else 'do',state.casefold())
        return re.findall(r"[^\W_]+(?:['’][^\W_]+)?",reduced)

    for previous,row in pairwise(quotes):
        call,reply = previous['fragment'],row['fragment']
        caller = call['speaker']
        before,after = reports.get(call['id']),reports.get(reply['id'])
        if (caller is None or call.get('basis')!='explicit_reporting_clause'
                or not before or not after or before.get('voice_source')
                or reply.get('basis') not in (None,'contextual_speaker')
                or reply.get('narrative_use') or 'spoken_form' in reply
                or len(call['parts'])!=1 or len(reply['parts'])!=1):
            continue
        pronoun = after['actor'].casefold()
        line = text[previous['start']+1:previous['end']-1]
        owner = addressed_role(line,names) or vocative(line,names)
        if (not owner or owner==caller or reply['speaker'] not in (None,owner)
                or pronoun not in ('he','she') or not compatible(roles[owner],pronoun)):
            continue
        i = blocks[reply['parts'][0]['block']]
        if i==0 or i+1==len(locations):
            continue
        call_block,call_start,call_end = locations[i-1]
        reply_block,reply_start,reply_end = locations[i]
        follow_block,follow_start,follow_end = locations[i+1]
        if (call_block.id!=call['parts'][0]['block']
                or block_order[call_block.id]+1!=block_order[reply_block.id]
                or block_order[reply_block.id]+1!=block_order[follow_block.id]
                or not previous['end']<=before['reporting_start']<before['reporting_end']<=call_end
                or text[before['reporting_end']:call_end].strip()
                or not row['end']<=after['reporting_start']<after['reporting_end']<=reply_end
                or text[after['reporting_end']:reply_end].strip()):
            continue
        acknowledgment = ACKNOWLEDGES_CALL.fullmatch(text,reply_start,row['start'])
        directive = DIRECTS_CHECK.search(text[row['start']+1:row['end']-1])
        reaction = FOLLOWS_CHECK.match(text,follow_start,follow_end)
        if (not (acknowledgment and directive and reaction)
                or names.get(acknowledgment['name'])!=owner or names.get(reaction['name'])!=caller):
            continue
        requested = state_words(directive['state'])
        if len(requested)<2 or requested!=state_words(reaction['state']):
            continue
        parts = ((call_block,call_start,previous['start'],call_end),
                 (reply_block,reply_start,reply_start,acknowledgment.end()),
                 (follow_block,follow_start,follow_start,reaction.end()))
        yield reply,owner,[{'block':block.id,'start':start-origin,'end':end-origin,
                            'visible_sha256':digest(text[start:end].encode())}
                           for block,origin,start,end in parts]


def acknowledged_neuter_replies(text, quotes, locations, roles, reports, block_order):
    """Resolve a neuter answer that explicitly acknowledges the preceding question."""
    names = {label.casefold():role for label,role in named_roles(roles,quotes[0]['fragment']['scene']).items()}
    positions = {block.id:i for i,(block,_,_) in enumerate(locations)}
    for index,(call,reply,continuation) in enumerate(zip(quotes,quotes[1:],quotes[2:])):
        question,answer,tail = (row['fragment'] for row in (call,reply,continuation))
        before,after = reports.get(question['id']),reports.get(answer['id'])
        if (question.get('basis')!='explicit_reporting_clause' or not before or before.get('voice_source')
                or not after or after['actor'].casefold()!='it' or tail['id'] in reports
                or tail['speaker'] is not None or answer.get('basis') not in (None,'contextual_speaker')
                or any(len(row['parts'])!=1 or row['continued'] or row['mixed_delimiters']
                       or row.get('narrative_use') or row.get('spoken_form') for row in (question,answer,tail))):
            continue
        i = positions[question['parts'][0]['block']]
        j = positions[answer['parts'][0]['block']]
        if j not in (i,i+1) or answer['parts'][0]['block']!=tail['parts'][0]['block']:
            continue
        caller,call_start,call_end = locations[i]
        response,response_start,_ = locations[j]
        stop = after['reporting_end']
        call_end = min(call_end,reply['start'])
        if (block_order[response.id]-block_order[caller.id]!=j-i
                or not call['end']<=before['reporting_start']<before['reporting_end']<=call_end
                or text[before['reporting_end']:call_end].strip()
                or not reply['end']<=after['reporting_start']<stop<=continuation['start']
                or text[stop-1]!=';' or text[stop:continuation['start']].strip()
                or not text[continuation['start']+1:continuation['start']+2].islower()
                or not PERSONAL_WELLBEING.fullmatch(text,call['start']+1,call['end']-1)
                or not THANKS_FOR_ASKING.search(text,continuation['start']+1,continuation['end']-1)):
            continue
        beat,beat_start,last = caller,call_start,call['start']
        if not text[beat_start:last].strip():
            if not i or block_order[locations[i-1][0].id]+1!=block_order[caller.id]:
                continue
            beat,beat_start,last = locations[i-1]
        first = max(beat_start,quotes[index-1]['end']) if index else beat_start
        action = NEUTER_BODY_BEAT.search(text[first:last])
        owner = names.get(' '.join(action['subject'].casefold().split())) if action else None
        if not owner or owner==question['speaker'] or answer['speaker'] not in (None,owner):
            continue
        spans = [(beat,beat_start,first+action.start('subject'),last),
                 (caller,call_start,call['start'],before['reporting_end']),
                 (response,response_start,continuation['start'],continuation['end'])]
        yield answer,owner,[{'block':block.id,'start':start-offset,'end':end-offset,
                             'visible_sha256':digest(text[start:end].encode())}
                            for block,offset,start,end in spans]


def continued_speech_subject(prose, sentences, names, pronoun):
    """Read a named voice onset or a narrated turn continued by its speaker."""
    last = sentences[-1]
    start,end = last['start'],last['end']
    lead = VOICE_TRANSITION.match(prose,start,end)
    mention = names.match(prose,lead.end(),end)
    if mention and (voice:=VOICE_INTERRUPTION.fullmatch(prose,mention.end(),end)):
        if voice['genitive'] not in ("'",'’') or mention[0].casefold().endswith('s'):
            return mention,start

    beat = RECIPROCAL_BEAT.fullmatch(prose,start,end)
    if (len(sentences)<2 or not beat or beat['pronoun'].casefold()!=pronoun
            or OTHER_SUBJECT.search(beat['action']) or names.search(beat['action'])):
        return None
    previous = sentences[-2]
    start,end = previous['start'],previous['end']
    for mention in names.finditer(prose,start,end):
        lead = prose[start:mention.start()]
        if ((not lead.strip() or FIRST_PERSON_COORDINATION.fullmatch(lead) and not names.search(lead))
                and NARRATED_TURN.fullmatch(prose,mention.end(),end)):
            return mention,start
    return None


def protected_ownership(block, part):
    return block.locator.get('speech_owner') or any(
        span['kind'] in ('hidden','speech_owner') and span['source_start']<part['end']
        and part['start']<span['source_end'] for span in block.locator.get('inline_semantics',()))


def acknowledged_parent_reports(text, quotes, locations, roles, reports, ambiguous_names, *, unified=False):
    """Resolve a shared surname through an immediate, witnessed family reply."""
    from .dialogue_identity import KINSHIP_PRESENTATION

    offsets = [start for _,start,_ in locations]
    blocks = {block.id:block for block,_,_ in locations}
    names = None
    for left,right,call,reply in zip(quotes,quotes[1:],quotes[2:],quotes[3:]):
        first,last,child,answer = (row['fragment'] for row in (left,right,call,reply))
        tag,tail,child_tag = (reports.get(row['id']) for row in (first,last,child))
        if (first['speaker'] or last['speaker'] or not tag or not tail or not child_tag
                or tag['scene_mention']!=tail['scene_mention']
                or child.get('basis')!='explicit_reporting_clause'
                or any(row.get('narrative_use') or row.get('spoken_form') or row.get('continued')
                       or row.get('mixed_delimiters') for row in (first,last,child,answer))):
            continue
        forms = first.get('ambiguous_name') or ambiguous_names.get(tag['actor'].casefold(),())
        if len(forms)<2:
            continue
        start,stop = tag['reporting_start'],tag['reporting_end']
        if (not left['end']<=start<stop<=right['start']
                or text[left['end']-2:left['end']-1]!=','
                or text[left['end']:start].strip() or text[stop:right['start']].strip()
                or not text[start:stop].rstrip().endswith(',')
                or not text[right['start']+1:right['start']+2].islower()
                or text[left['start']]!=text[right['start']]
                or text[right['end']:call['start']]!='\n\n'
                or not call['end']<=child_tag['reporting_start']<child_tag['reporting_end']<=reply['start']
                or text[call['end']:child_tag['reporting_start']].strip(' ,\t')
                or not (parent:=PARENT_ADDRESS.fullmatch(text[call['start']+1:call['end']-1]))):
            continue
        if names is None:
            names = defaultdict(set)
            for label,role in named_roles(roles,first['scene']).items():
                names[normalize_name(label)].add(role)
        if any(len(names[form])!=1 for form in forms):
            continue
        family = {next(iter(names[form])) for form in forms}
        if len(family)<2 or child['speaker'] not in family:
            continue
        presentation = KINSHIP_PRESENTATION[parent[1].casefold()]
        titles = ('mr','sir') if presentation=='masculine' else ('mrs','ms','lady')
        owners = {next(iter(names[form])) for form in forms if form.split()[0] in titles} - {child['speaker']}
        descriptions = {'man':'masculine','woman':'feminine',**KINSHIP_PRESENTATION}
        self_descriptions = {descriptions[match[1].casefold()] for match in PARENT_SELF_DESCRIPTION.finditer(
            text[right['start']+1:right['end']-1])}
        contact = PARENT_CONTACT.fullmatch(text,child_tag['reporting_end'],reply['start'])
        if (len(owners)!=1 or self_descriptions!={presentation} or not contact
                or contact[1].casefold()!=('his' if presentation=='masculine' else 'her')):
            continue
        contact_part = source_at(locations,offsets,call['start'],reply['start'])
        if not contact_part:
            continue
        first_line = bisect_right(offsets,left['start'])-1
        last_line = bisect_right(offsets,right['end']-1)-1
        lines = locations[first_line:last_line+1]
        if any(not continues_native_paragraph(a,b) for (a,_,_),(b,_,_) in pairwise(lines)):
            continue
        end_block = lines[-1][0]
        if (reading_evidence(end_block,unified=unified).printed_layout
                and not adjacent_native_lines(end_block,blocks[contact_part['block']],same_paragraph=False)):
            continue
        parts = [*first['parts'],*tag['reporting_parts'],*last['parts'],contact_part]
        if any(protected_ownership(blocks[part['block']],part) for part in parts):
            continue
        starts = {block.id:a for block,a,_ in (*lines,locations[bisect_right(offsets,call['start'])-1])}
        tag['parent_subject'] = True
        owner, = owners
        yield first,owner,[{**part,'visible_sha256':digest(text[starts[part['block']]+part['start']:
                         starts[part['block']]+part['end']].encode())} for part in parts]


def resumed_report_subjects(text, quotes, locations, roles, reports, block_order):
    """Link a continuation through prose that retains the independently named subject."""
    from .dialogue_identity import person_name

    if len(quotes)<2:
        return
    names = named_roles(roles,quotes[0]['fragment']['scene'])
    offsets = [start for _,start,_ in locations]
    by_block = {block.id:(block,start) for block,start,_ in locations}

    def addressee(line):
        return vocative(line.rstrip().removesuffix(','),names) or addressed_role(line,names)

    for left,right in pairwise(quotes):
        anchor,fragment = left['fragment'],right['fragment']
        owner = anchor['speaker']
        before,after = reports.get(anchor['id']),reports.get(fragment['id'])
        if (owner not in roles or anchor.get('basis')!='explicit_reporting_clause'
                or not before or not after or fragment['speaker'] or fragment.get('narrative_use')
                or after['verb'] not in ('continued','resumed')
                or after['actor'].casefold() not in ('he','she','they')
                or any(row.get('spoken_form') or row.get('mixed_delimiters') or row.get('continued')
                       for row in (anchor,fragment))
                or not person_name(before['actor']) or before.get('kinship_report')
                or not left['end']<=before['reporting_start']<before['reporting_end']<=right['start']
                or after['reporting_start']<right['end']
                or not re.fullmatch(r'[\s,]*',text[right['end']:after['reporting_start']])):
            continue
        pronoun = after['actor'].casefold()
        first,last = before['reporting_start'],right['start']
        stop = before['reporting_end']
        gap = text[stop:last]
        if len(gap)>240 or not gap.strip() or not compatible(roles[owner],pronoun):
            continue
        prior = text[left['start']+1:left['end']-1]
        line = text[last+1:right['end']-1]
        if (SELF_NAME.search(line) or addressee(line)==owner or prior.rstrip().endswith('?')
                or REPORTING_HANDOFF.search(gap) or HANDOFF.search(gap)):
            continue
        index = bisect_left(offsets,first+1)-1
        end = bisect_left(offsets,last+1)
        between = locations[index:end]
        if any(block_order[a.id]+1!=block_order[b.id] for (a,_,_),(b,_,_) in pairwise(between)):
            continue
        paragraph_breaks = sum(not adjacent_native_lines(a,b) for (a,_,_),(b,_,_) in pairwise(between))
        punctuation = text[stop-1]
        if punctuation==';':
            pause = CONTINUATION_PAUSE.fullmatch(gap)
            if (not pause or pause['subject']!=pronoun or paragraph_breaks>1
                    or addressee(prior) or OTHER_SUBJECT.search(gap)
                    or any(word.casefold()!=pronoun for word in ANOTHER_PERSON.findall(gap))):
                continue
        elif (punctuation!=',' or paragraph_breaks
              or not (CONTINUATION_MANNER.fullmatch(gap)
                      or before.get('voice_source') and CONTINUATION_VOICE_LOCATION.fullmatch(gap)
                      and not ANOTHER_PERSON.search(gap) and not OTHER_SUBJECT.search(gap))):
            continue
        parts = []
        for part in anchor['parts']:
            _,base = by_block[part['block']]
            reading = text[base+part['start']:base+part['end']]
            parts.append({**part,'visible_sha256':digest(reading.encode())})
        for block,start,stop in between:
            a,b = max(start,first),min(stop,last)
            if a<b:
                parts.append({'block':block.id,'start':a-start,'end':b-start,
                              'visible_sha256':digest(text[a:b].encode())})
        checked = (*parts,*fragment['parts'],*after['reporting_parts'])
        if not any(protected_ownership(by_block[part['block']][0],part) for part in checked):
            yield fragment,owner,parts


def account_aside(text, joined_end, aside_start, aside_end, resumed_start, pronoun):
    listener = UNADDRESSED_LISTENER.fullmatch(text,joined_end,aside_start)
    beat = NARRATED_ACTION.fullmatch(text,aside_end,resumed_start)
    if (listener and beat and listener['pronoun']==beat['subject'].casefold()==pronoun
            and not (HANDOFF.search(beat[0]) or REPORTING_HANDOFF.search(beat[0]) or SUBJECT_CHANGE.search(beat[0]))):
        return listener['listener'],beat[0]


def paragraph_report_witness(text, locations, offsets, start, end, block_order):
    lines = locations[bisect_right(offsets,start)-1:bisect_left(offsets,end)]
    if any(block_order[a.id]+1!=block_order[b.id] or not continues_native_paragraph(a,b)
           for (a,_,_),(b,_,_) in pairwise(lines)):
        return None
    parts = [{'block':block.id,'start':max(start,left)-left,'end':min(end,right)-left,
              'visible_sha256':digest(text[max(start,left):min(end,right)].encode())}
             for block,left,right in lines]
    if not any(protected_ownership(block,part) for (block,_,_),part in zip(lines,parts,strict=True)):
        return parts


def identified_reply_subjects(text, quotes, locations, roles, reports, block_order):
    """Bind replies to the named recipient of the immediately preceding address."""
    if len(quotes)<2:
        return
    candidates = defaultdict(set)
    for label,owner in named_roles(roles,quotes[0]['fragment']['scene']).items():
        candidates[label.casefold()].add(owner)
    names = {label:next(iter(owners)) for label,owners in candidates.items() if len(owners)==1}
    if not names:
        return
    offsets = [start for _,start,_ in locations]

    def witness(start,end):
        return paragraph_report_witness(text,locations,offsets,start,end,block_order)

    active = None
    previous_end = 0
    for left,right in pairwise(quotes):
        first,second = left['fragment'],right['fragment']
        before,after = reports.get(first['id']),reports.get(second['id'])
        start,stop = left['end'],right['start']
        begin = bisect_right(offsets,start-1)-1
        finish = bisect_right(offsets,stop)-1
        if any(block_order[b.id]!=block_order[a.id]+1
               for (a,_,_),(b,_,_) in pairwise(locations[begin:finish+1])):
            active = None
            previous_end = start
            continue
        speech = text[left['start']+1:left['end']-1].strip()
        gap_start = start
        if before and start<=before['reporting_start']<before['reporting_end']<=stop:
            gap_start = before['reporting_end']
        gap = text[gap_start:stop].strip()
        if active:
            owner,pronoun,evidence = active
            movement = EXCHANGE_MOVEMENT.fullmatch(gap) if gap else None
            continued = not gap or (movement and movement['subject'].casefold()==pronoun
                         and all(cue['subject']=='I' for cue in OTHER_SUBJECT.finditer(gap))
                         and not REPORTING_HANDOFF.search(gap))
            if (not continued or first['speaker'] not in (None,'narrator',owner)
                    or before and before['actor'].casefold() not in (pronoun,'i')
                       and first['speaker']!=owner):
                active = None
        if (not gap and not before and first['speaker'] in (None,'narrator')
                and (identity:=IDENTIFIED_LISTENER.fullmatch(speech))
                and (owner:=names.get(' '.join(identity['label'].casefold().split())))
                and (recognition:=RECOGNITION.search(text,previous_end,left['start']))):
            pronoun = 'he' if recognition['object']=='him' else 'she'
            noticed = witness(recognition.start(),recognition.end())
            addressed = witness(left['start'],left['end'])
            if noticed and addressed and compatible(roles[owner],pronoun):
                active = owner,pronoun,noticed+addressed
        previous_end = start
        if (second['speaker'] is not None and second.get('basis')!='contextual_speaker'
                or second.get('narrative_use') or second.get('mixed_delimiters')
                or 'spoken_form' in second or second.get('continued') or not after
                or after['actor'].casefold() not in ('he','she') or after['verb'] not in ('said','answered','replied')
                or after['reporting_start']<right['end'] or text[right['end']:after['reporting_start']].strip(' ,\n\t')):
            continue
        pronoun = after['actor'].casefold()
        if active and active[1]==pronoun and second['speaker'] in (None,active[0]):
            yield second,active[0],active[2]
        elif (finish>begin and not text[offsets[finish]:stop].strip()
                and ANSWER_OPENING.match(text[stop+1:right['end']-1])):
            # A narrator's complete remark to a named listener can occur
            # just before that listener's short quoted answer.
            paragraph = finish-1
            while paragraph>begin and continues_native_paragraph(locations[paragraph-1][0],locations[paragraph][0]):
                paragraph -= 1
            first_word = max(gap_start,offsets[paragraph])
            end = locations[finish-1][2]
            remarks = list(DIRECTED_REMARK.finditer(text,first_word,end))
            if not remarks:
                continue
            latest = remarks[-1]
            recipient = next((identifier for name,identifier in names.items()
                              if re.match(re.escape(name)+r'\s*,?\s+(?:that|whether|why|if)\b',
                                          ' '.join(text[latest.end():end].casefold().split()))),None)
            if (recipient and second['speaker'] in (None,recipient) and compatible(roles[recipient],pronoun)
                    and (source:=witness(latest.start(),end))):
                yield second,recipient,source


def directed_question_subjects(text, quotes, locations, roles, reports, block_order):
    """Distinguish the actor who turns and asks from the named person who answers."""
    if len(quotes)<2:
        return
    names = named_roles(roles,quotes[0]['fragment']['scene'])
    offsets = [start for _,start,_ in locations]

    def paragraph_start(index):
        while index and continues_native_paragraph(locations[index-1][0],locations[index][0]):
            index -= 1
        return index

    for i,(question,answer) in enumerate(pairwise(quotes)):
        ask,reply = question['fragment'],answer['fragment']
        before,after = reports.get(ask['id']),reports.get(reply['id'])
        if (not before or not after or ask.get('basis') not in (None,'contextual_speaker')
                or not reply['speaker'] or reply.get('basis')!='explicit_reporting_clause' or after.get('kinship_report')
                or any(row['continued'] or row['mixed_delimiters'] or row.get('narrative_use')
                       or row.get('spoken_form') for row in (ask,reply))):
            continue
        pronoun = before['actor'].casefold()
        if (pronoun not in ('he','she') or before['verb'] not in ('said','asked','inquired')
                or before.get('voice_source') or after.get('voice_source')
                or not question['end']<=before['reporting_start']<before['reporting_end']<=answer['start']
                or after['reporting_start']<answer['end']
                or not re.fullmatch(r'[\s,]*',text[question['end']:before['reporting_start']])
                or text[before['reporting_end']:answer['start']].strip()
                or not re.fullmatch(r'[\s,]*',text[answer['end']:after['reporting_start']])):
            continue
        words = text[question['start']+1:question['end']-1]
        if not words.rstrip().endswith('?') or SELF_NAME.search(words):
            continue
        first = question['start']
        block_index = bisect_right(offsets,first)-1
        if text[offsets[block_index]:first].strip()=='':
            block_index -= 1
        if block_index<0:
            continue
        opening = paragraph_start(block_index)
        start = offsets[opening]
        motion = TURN_TO_LISTENER.search(text,max(start,first-320),first)
        if not motion or names.get(' '.join(motion['listener'].split()))!=reply['speaker']:
            continue
        actor = motion['actor']
        lead = text[start:motion.start()].rstrip()
        evidence = []
        if actor.casefold()==pronoun:
            if (not i or not opening or quotes[i-1]['start']!=start
                    or not (read:=READING_BEFORE_TURN.fullmatch(text,quotes[i-1]['end'],motion.start()))
                    or read['pronoun'].casefold()!=pronoun):
                continue
            earlier = paragraph_start(opening-1)
            earlier_start,earlier_end = offsets[earlier],locations[opening-1][2]
            prepare = PICKS_UP_READING.search(text[earlier_start:earlier_end])
            if not prepare or not (evidence:=paragraph_report_witness(
                    text,locations,offsets,earlier_start+prepare.start('actor'),earlier_end,block_order)):
                continue
            actor = prepare['actor']
        elif lead and not lead.endswith(('.','!','?')):
            continue
        owner = names.get(' '.join(actor.split()))
        if (not owner or owner==reply['speaker'] or ask['speaker'] not in (None,owner,reply['speaker'])
                or addressed_role(words,names)==owner or not compatible(roles[owner],pronoun)):
            continue
        read_start = start if evidence else motion.start()
        source = paragraph_report_witness(text,locations,offsets,read_start,
                                          min(locations[block_index][2],first),block_order)
        if not source:
            continue
        witnesses = evidence+source
        last = after['reporting_end']
        nearby = locations[bisect_right(offsets,read_start)-1:bisect_left(offsets,last)]
        if any(block_order[a.id]+1!=block_order[b.id] for (a,_,_),(b,_,_) in pairwise(nearby)):
            continue
        if evidence and block_order[evidence[-1]['block']]+1!=block_order[source[0]['block']]:
            continue
        asking = paragraph_report_witness(text,locations,offsets,first,before['reporting_end'],block_order)
        response = paragraph_report_witness(text,locations,offsets,answer['start'],last,block_order)
        if asking and response:
            yield ask,owner,before,witnesses+asking+response


def nodded_question_followups(text, quotes, locations, reports, block_order):
    """Keep the questioner through a listener's repeated nonverbal answer."""
    offsets = [start for _,start,_ in locations]
    for first,second,last in zip(quotes,quotes[1:],quotes[2:]):
        opening,question,closing = (row['fragment'] for row in (first,second,last))
        anchor,tag = reports.get(opening['id']),reports.get(closing['id'])
        owner = opening['speaker']
        if (not owner or opening.get('basis')!='explicit_reporting_clause'
                or not anchor or not anchor.get('hesitant_question') or not tag
                or closing['speaker'] not in (None,owner)
                or question.get('basis') not in (None,'contextual_speaker') or question['id'] in reports
                or any(len(row['parts'])!=1 or row['continued'] or row.get('narrative_use')
                       or row.get('spoken_form') for row in (opening,question,closing))):
            continue
        a,b,c = (bisect_right(offsets,row['start'])-1 for row in (first,second,last))
        if (b!=a+2 or b!=c or text[offsets[b]:second['start']].strip()
                or any(block_order[x.id]+1!=block_order[y.id]
                       for (x,_,_),(y,_,_) in pairwise(locations[a:b+1]))):
            continue
        first_end,listener_start,listener_end = locations[a][2],locations[a+1][1],locations[a+1][2]
        if (text[first['end']:first_end].strip()
                or not SECOND_PERSON_QUESTION.search(text,first['start'],first['end'])
                or not SECOND_PERSON_QUESTION.search(text,second['start'],second['end'])
                or not (nod:=QUESTION_LISTENER_NOD.fullmatch(text,listener_start,listener_end))
                or OTHER_SUBJECT.search(nod[0]) or REPORTING_HANDOFF.search(nod[0])):
            continue
        voice = QUESTION_VOICE.match(text,second['end'],last['start'])
        repeated = voice and REPEATED_LISTENER_NOD.fullmatch(text,voice.end(),last['start'])
        if not repeated:
            continue
        speaker,listener = voice['speaker'].casefold(),nod['listener'].casefold()
        if (any(change['subject'].casefold()!=speaker for change in OTHER_SUBJECT.finditer(voice[0]))
                or (repeated['early'] or repeated['late']).casefold()!=listener or speaker==listener
                or tag['actor'].casefold()!=speaker
                or tag['verb'] not in ('said','asked','shouted','called')
                or not last['end']<=tag['reporting_start']<tag['reporting_end']<=locations[b][2]
                or text[last['end']:tag['reporting_start']].strip()):
            continue
        source = [paragraph_report_witness(text,locations,offsets,start,end,block_order)
                  for start,end in ((anchor['reporting_start'],first['end']),(listener_start,listener_end),
                                    (second['start'],tag['reporting_end']))]
        if all(source):
            yield question,owner,None,[part for parts in source for part in parts]


def added_report_subjects(text, quotes, locations, roles, reports, block_order):
    """Carry the named speaker through an impersonal outcome and two additions."""
    from .dialogue_identity import person_name

    if len(quotes)<3 or not APPEAL_OUTCOME.search(text):
        return
    offsets = [start for _,start,_ in locations]
    names = named_roles(roles,quotes[0]['fragment']['scene'])
    for lead,first,second in zip(quotes,quotes[1:],quotes[2:]):
        anchor,left,right = (row['fragment'] for row in (lead,first,second))
        owner = anchor['speaker']
        named,added,continued = (reports.get(row['id']) for row in (anchor,left,right))
        if (owner not in roles or anchor.get('basis')!='explicit_reporting_clause'
                or left['speaker'] or right['speaker'] or not (named and added and continued)
                or any(row.get('spoken_form') or row.get('narrative_use') or row['continued']
                       or row['mixed_delimiters'] for row in (anchor,left,right))
                or named.get('kinship_report') or named.get('voice_source') or not person_name(named['actor'])
                or any(report['verb'].partition(' ')[0]!='added' for report in (added,continued))):
            continue
        pronoun = added['actor'].casefold()
        if (pronoun not in ('he','she') or continued['actor'].casefold()!=pronoun
                or not compatible(roles[owner],pronoun)
                or not lead['end']<=named['reporting_start']<named['reporting_end']<=first['start']
                or not first['end']<=added['reporting_start']<added['reporting_end']<=second['start']
                or not second['end']<=continued['reporting_start']<continued['reporting_end']
                or text[named['reporting_end']-1]!='.' or text[added['reporting_end']-1]!='.'
                or not APPEAL_OUTCOME.fullmatch(text,named['reporting_end'],first['start'])
                or text[added['reporting_end']:second['start']].strip()
                or text[first['end']:added['reporting_start']].strip()
                or text[second['end']:continued['reporting_start']].strip()
                or len({text[row['start']] for row in (lead,first,second)})!=1):
            continue
        leading = text[lead['start']+1:lead['end']-1].rstrip()
        replies = (text[quote['start']+1:quote['end']-1] for quote in (first,second))
        if leading.endswith('?') or any(SELF_NAME.search(line) or addressed_role(line,names)==owner for line in replies):
            continue
        parts = paragraph_report_witness(text,locations,offsets,lead['start'],
                                         continued['reporting_end'],block_order)
        if parts:
            yield left,owner,added,parts
            continued['added_subject'] = True
            yield right,owner,continued,parts


def reported_account_subjects(text, quotes, locations, roles, reports, block_order):
    """Follow a named speaker through an aside about whom they did not address."""
    if len(quotes)<4 or ' address ' not in text:
        return
    offsets = [start for _,start,_ in locations]
    names = named_roles(roles,quotes[0]['fragment']['scene'])
    name_pattern = re.compile(r'\b(?:'+'|'.join(map(re.escape,names))+r')\b') if names else None
    for lead,joined,aside,resumed in zip(quotes,quotes[1:],quotes[2:],quotes[3:]):
        first,second,third,fourth = (row['fragment'] for row in (lead,joined,aside,resumed))
        owner = first['speaker']
        before,after = reports.get(first['id']),reports.get(fourth['id'])
        if (owner not in roles or owner!=second['speaker'] or first.get('basis')!='explicit_reporting_clause'
                or third['speaker'] or fourth['speaker'] or reports.get(third['id'])
                or not before or before.get('kinship_report') or before.get('voice_source')
                or not after or after['verb'] not in ('went on','continued','resumed')
                or any(part.get('spoken_form') or part.get('narrative_use') or part['mixed_delimiters']
                       or part['continued'] for part in (first,second,third,fourth))):
            continue
        if (not lead['end']<=before['reporting_start']<before['reporting_end']<=joined['start']
                or text[before['reporting_end']-1]!=',' or text[before['reporting_end']:joined['start']].strip()
                or not resumed['end']<=after['reporting_start']<after['reporting_end']
                or not re.fullmatch(r'[\s,]*',text[resumed['end']:after['reporting_start']])
                or len({text[row['start']] for row in (lead,joined,aside,resumed)})!=1):
            continue
        pronoun = after['actor'].casefold()
        bridge = account_aside(text,joined['end'],aside['start'],aside['end'],resumed['start'],pronoun)
        if (not bridge or not compatible(roles[owner],pronoun) or names.get(bridge[0]) in (None,owner)
                or name_pattern and name_pattern.search(bridge[1])):
            continue
        words = [text[row['start']+1:row['end']-1] for row in (aside,resumed)]
        if any(not re.search(r'\bI\b',line) or SELF_NAME.search(line) or addressed_role(line,names)==owner
               for line in words):
            continue
        parts = paragraph_report_witness(text,locations,offsets,lead['start'],after['reporting_end'],block_order)
        if parts is not None:
            yield third,owner,None,parts
            yield fourth,owner,after,parts


def attached_reaction_subject(prose, sentences, names, pronoun, verb, quoted):
    """Recover the named subject of an action immediately attached to a pronoun tag."""
    sentence = sentences[-1]
    lead = REACTION_NARRATION_LEAD.match(prose, sentence['start'], sentence['end'])
    name = names.match(prose, lead.end(), sentence['end'])
    if name:
        tail = prose[name.end():]
        if ((verb=='said' and ATTACHED_STIFFENING.fullmatch(tail))
                or (verb=='cried' and quoted.endswith('!') and ATTACHED_WORRY.fullmatch(tail))
                or (verb in ('said','asked') and quoted.endswith('?') and ATTACHED_LOOK_AROUND.fullmatch(tail))):
            return name, sentence['start']
    if len(sentences)!=2 or verb not in ('said','asked'):
        return None
    earlier, latter = sentences
    name = names.match(prose, earlier['start'], earlier['end'])
    if not name:
        return None
    first = DIRECTED_LOOK_AT_LISTENER.fullmatch(prose, name.end(), earlier['end'])
    result = RESULTING_LOOK.fullmatch(prose, latter['start'], len(prose))
    listener = {'he':'her','she':'him'}[pronoun]
    if (first and result and first['listener']==result['listener']==listener
            and result['speaker']==pronoun and not names.search(prose, name.end())
            and not SUBJECT_CHANGE.search(prose, result.start())
            and not REPORTING_HANDOFF.search(prose, result.start())):
        return name, earlier['start']


def narrated_reporting_subjects(text, quotes, locations, roles, reports, block_order, *,
                                communicative_report=False, continued_speech=False, neuter_context=False,
                                neuter_reactions=False, neuter_self_actions=False, reflected_subject=False,
                                observed_reactions=False,named_laughter=False,attached_reactions=False,
                                directed_response=False, check_witnesses=False):
    """Find an attached pronoun tag whose preceding prose keeps one subject."""
    from .boundaries import sentence_spans
    from .core import digest
    from .dialogue_identity import person_name

    if named_laughter:
        from .dialogue_actions import LAUGH_BEFORE_SPEECH
    if observed_reactions:
        from .dialogue_actions import PAST_ACTION

        note_action = re.compile(rf'\b{PAST_ACTION}\b')
    scene_names = named_roles(roles,quotes[0]['fragment']['scene'])
    labels = defaultdict(set)
    for label,speaker in scene_names.items():
        bare = label[4:] if label.casefold().startswith('the ') else label
        if person_name(bare):
            labels[label.casefold()].add(speaker)
    if not (labels or neuter_context and scene_names):
        return
    names = re.compile(r"(?<![\w’'])("+ '|'.join(
        r'\s+'.join(map(re.escape,label.split())) for label in sorted(labels,key=lambda name:(-len(name),name))
    )+r')(?!\w)',re.I) if labels else None
    offsets = [start for _,start,_ in locations]
    subjects = ('he','she','it') if neuter_context else ('he','she')
    for index,row in enumerate(quotes):
        fragment = row['fragment']
        report = reports.get(fragment['id'])
        first,last = row['start'],row['end']
        if (fragment['speaker'] and fragment.get('basis')!='contextual_speaker'
                or fragment.get('narrative_use') or 'spoken_form' in fragment
                or not report or report['actor'].casefold() not in subjects
                or report['reporting_start']<last
                or not re.fullmatch(r'[\s,]*',text[last:report['reporting_start']])):
            continue
        pronoun = report['actor'].casefold()
        block_index = bisect_left(offsets,first+1)-1
        block,start,block_end = locations[block_index]
        end = first
        if not text[start:first].strip() and block_index:
            previous,start,end = locations[block_index-1]
            if block_order[previous.id]+1!=block_order[block.id]:
                continue
            block_index -= 1
            block = previous
        block_start = start
        lower = quotes[index-1]['end'] if index else 0
        start = max(start,lower)
        if end<=start or end-start>900:
            continue
        prose = text[start:end]
        observation = (observed_reactions and end==first and pronoun in ('he','she')
                       and report['reporting_end']<=block_end and len(fragment['parts'])==1
                       and report['verb'] in QUIET_REACTION_VERBS and prose.rstrip().endswith(('…','...')))
        finished = prose.rstrip().endswith('.')
        attached = (attached_reactions and end==first and pronoun in ('he','she')
                    and len(fragment['parts'])==1 and report['reporting_end']<=block_end)
        if not observation and not finished and not attached:
            continue
        if pronoun=='it':
            anchor = NEUTER_REFUSAL.search(prose)
            if anchor is None and neuter_reactions:
                anchor = NEUTER_REACTION.search(prose)
            earliest = block_index
            if anchor is None and neuter_self_actions:
                while earliest:
                    previous,begin,_ = locations[earliest-1]
                    current = locations[earliest][0]
                    if (begin<lower or end-begin>900 or block_order[previous.id]+1!=block_order[current.id]
                            or not continues_native_paragraph(previous,current)):
                        break
                    start = begin
                    earliest -= 1
                if action:=NEUTER_SELF_ACTION.search(text[start:end]):
                    trail = action['rest']
                    if (NEUTER_SELF_CONTINUATION.search(trail) and not NEUTER_SUBJECT_CHANGE.search(trail)
                            and not REPORTING_HANDOFF.search(trail) and not (names and names.search(trail))):
                        anchor = action
            if anchor:
                name = ' '.join(anchor['subject'].casefold().split())
                owners = {role for label,role in scene_names.items() if label.casefold()==name}
                if len(owners)==1:
                    owner, = owners
                    if addressed_role(text[first+1:last-1],scene_names)!=owner:
                        first_source = start+anchor.start()
                        parts = []
                        for item,begin,last_source in locations[earliest:block_index+1]:
                            left,right = max(begin,first_source),min(last_source,end)
                            if left<right:
                                parts.append({'block':item.id,'start':left-begin,'end':right-begin,
                                              'visible_sha256':digest(text[left:right].encode())})
                        yield fragment,owner,parts
            continue
        if names is None:
            continue
        # A pronoun tag between a named turn toward someone and that same
        # listener reacting distinguishes the speaker from the nearest name.
        if (directed_response and finished and first>end and not fragment['continued'] and not fragment['mixed_delimiters']
                and report['verb'] in ('said','asked','ordered') and not report.get('voice_source')
                and (motion:=TURN_TO_LISTENER.search(prose))
                and (listener:=scene_names.get(' '.join(motion['listener'].split())))
                and (response:=re.match(r'[\s,;.]*and\s+(' + PERSON_WORDS + r')\s+'
                                        r'(?:stood up|rose|nodded|obeyed|bowed|left|turned away)\b',
                                        text[report['reporting_end']:block_end]))
                and scene_names.get(' '.join(response[1].split()))==listener):
            actor = next((m for m in names.finditer(prose,0,motion.end('actor'))
                          if m.end()==motion.end('actor')),None)
            if (actor and re.search(r'(?:^|[.!?;]\s*(?:and\s+)?)\Z',prose[:actor.start()])
                    and (owner:=scene_names.get(' '.join(actor[0].split()))) and owner!=listener
                    and fragment['speaker'] in (None,owner) and compatible(roles[owner],pronoun)
                    and addressed_role(text[first+1:last-1],scene_names) in (None,listener)):
                prior = paragraph_report_witness(text,locations,offsets,start+actor.start(),end,block_order)
                reaction = paragraph_report_witness(text,locations,offsets,report['reporting_end'],
                                                    report['reporting_end']+response.end(),block_order)
                if prior and reaction:
                    yield fragment,owner,prior+reaction
                    continue
        sentences = list(sentence_spans(prose))
        if not sentences:
            continue
        sentence = sentences[-1]
        supported = continued_speech and continued_speech_subject(prose,sentences,names,pronoun)
        if not supported and attached:
            supported = attached_reaction_subject(
                prose,sentences,names,pronoun,report['verb'],text[first+1:last-1].rstrip())
        if (not supported and named_laughter and end==first and len(fragment['parts'])==1
                and report['reporting_end']<=block_end
                and (laugh:=LAUGH_BEFORE_SPEECH.fullmatch(prose))
                and (name:=names.match(prose,*laugh.span('actor'))) and name.end()==laugh.end('actor')
                and not protected_ownership(block,{'start':start-block_start,'end':report['reporting_end']-block_start})):
            supported = name,laugh.start('actor')
        if not supported and reflected_subject and len(sentences)==2:
            opening = sentences[0]
            first_name = names.match(prose,opening['start'],opening['end'])
            if (first_name and INWARD_REACTION.match(prose,first_name.end(),opening['end'])
                    and IMPERSONAL_REFLECTION.match(prose,sentence['start'],sentence['end'])
                    and not names.search(prose,first_name.end())
                    and not REPORTING_HANDOFF.search(prose,first_name.end())
                    and not REFLECTION_HANDOFF.search(prose,sentence['start'],sentence['end'])):
                supported = first_name,opening['start']
        if observation and len(sentences)==2:
            opening = sentences[0]
            observer = names.match(prose,opening['start'],opening['end'])
            note = ELLIPTICAL_OBSERVATION.fullmatch(prose,sentence['start'],sentence['end'])
            if (note and not note_action.search(note['summary']) and observer
                    and (inspection:=INSPECTS_OWN_OBJECT.match(prose,observer.end(),opening['end']))
                    and inspection['possessive']==('his' if pronoun=='he' else 'her')
                    and not names.search(prose,observer.end()) and not REPORTING_HANDOFF.search(prose,observer.end())
                    and not SUBJECT_CHANGE.search(prose,inspection.end())
                    and not REFLECTION_HANDOFF.search(prose,sentence['start'],sentence['end'])
                    and not protected_ownership(block,{'start':start-block_start,'end':report['reporting_end']-block_start})):
                supported = observer,opening['start']
        if not supported and not finished:
            continue
        if supported:
            mention,witness_start = supported
        else:
            witness_start = sentence['start']
            beginning = NARRATION_LEAD.match(prose,witness_start)
            mention = names.match(prose,beginning.end(),sentence['end'])
        if mention is None:
            continue
        owners = labels[' '.join(mention[0].casefold().split())]
        if len(owners)!=1:
            continue
        owner = next(iter(owners))
        if fragment['speaker'] not in (None,owner) or not compatible(roles[owner],pronoun):
            continue
        trail = prose[mention.end():]
        possessive = 'his' if pronoun=='he' else 'her'
        action = SELF_ACTION.match(trail)
        if check_witnesses and conflicting_subject(trail,pronoun):
            continue
        line = text[first+1:last-1]
        witness = [{'block':block.id,'start':start+witness_start-block_start,
                    'end':end-block_start,'visible_sha256':digest(prose[witness_start:].encode())}]
        if supported:
            if addressed_role(line,scene_names)==owner:
                continue
            yield fragment,owner,witness
            continue
        continuation = (communicative_report and report['verb'] in ('added','continued')
                        and COMMUNICATION.fullmatch(trail)
                        and re.search(r'\byou(?:r|rs|rself)?\b',line,re.I)
                        and addressed_role(line,scene_names))
        if (not (continuation or action and possessive in action[0].split())
                or continuation==owner
                or SUBJECT_CHANGE.search(trail) or REPORTING_HANDOFF.search(trail) or ';' in trail
                or any(any(char.isupper() for char in other[0])
                       and labels[' '.join(other[0].casefold().split())]!={owner}
                       and not PERSON_OBJECT.search(trail[:other.start()])
                       for other in names.finditer(trail))):
            continue
        if vocative(line,scene_names)!=owner:
            yield fragment,owner,witness


def interrupted_reporting_subjects(text, quotes, locations, roles, reports):
    """Recover a reporting subject when a parenthetical describes another person."""
    if not quotes or not ('—' in text or '--' in text):
        return
    from .dialogue_identity import person_name

    names = named_roles(roles,quotes[0]['fragment']['scene'])
    labels = defaultdict(set)
    for label,role in names.items():
        if person_name(label):
            labels[normalize_name(label)].add(role)
    offsets = [start for _,start,_ in locations]
    descriptions = defaultdict(dict)
    previous_reports = {}

    def source(start,end):
        if part:=source_at(locations,offsets,start,end):
            return {**part,'visible_sha256':digest(text[start:end].encode())}
        return None

    for row in quotes:
        fragment = row['fragment']
        first,last = row['start'],row['end']
        form = fragment.get('spoken_form') or fragment.get('narrative_use') or fragment.get('continued')
        if not form and (claim:=DESCRIPTION_NAME.match(text,first+1,last-1)):
            if witness:=source(*claim.span()):
                descriptions[claim['description']][normalize_name(claim['name'])] = witness
        report = reports.get(fragment['id'])
        if report and fragment.get('basis')=='explicit_reporting_clause':
            previous_reports[fragment['speaker']] = report
        if (form or fragment.get('mixed_delimiters') or fragment.get('ambiguous_name')
                or fragment['speaker'] and fragment.get('basis')!='contextual_speaker'
                or not report or report['actor'].casefold() not in ('he','she')
                or report['reporting_start']<last
                or not re.fullmatch(r'[\s,]*',text[last:report['reporting_start']])):
            continue
        _,start,stop = locations[bisect_left(offsets,first+1)-1]
        if report['reporting_end']>stop or first-start>420:
            continue
        match = INTERRUPTED_ACTION.fullmatch(text,start,first)
        if not match or not (narration:=source(start,first)):
            continue
        subject = normalize_name(match['subject'])
        evidence = [narration]
        if subject.startswith('the '):
            declarations = descriptions.get(subject[4:],{})
            if len(declarations)!=1:
                continue
            subject,identity = next(iter(declarations.items()))
            evidence.insert(0,identity)
        candidates = labels.get(subject,set())
        if len(candidates)!=1:
            continue
        owner, = candidates
        if len(evidence)>1:
            settled = previous_reports.get(owner)
            if (not settled or not 0<=first-settled['reporting_end']<=400
                    or not (known:=source(settled['reporting_start'],settled['reporting_end']))):
                continue
            evidence.insert(1,known)
        if (owner not in labels.get(normalize_name(match['recipient']),set())
                and compatible(roles[owner],report['actor'].casefold())
                and vocative(text[first+1:last-1],names)!=owner):
            yield fragment,owner,evidence


def narration_index(text, quotes, names, *, protect_titles=False):
    """Index known names in visible narration with original offsets."""
    pattern = re.compile(r'(?<![\w’\'])('+'|'.join(r'\s+'.join(map(re.escape,label.split()))
        for label in sorted(names,key=lambda label:(-len(label),label)))+r')(?!\w)')
    cursor = 0
    for start,end in [*((row['start'],row['end']) for row in quotes),(len(text),len(text))]:
        for match in pattern.finditer(text,cursor,start):
            # An unmatched honorific belongs to the printed name and cannot
            # start a separate sentence or establish a bare surname as its subject.
            if protect_titles and NAME_TITLE.search(text,max(cursor,match.start()-32),match.start()):
                continue
            yield match.start(),match.end(),names[' '.join(match[0].split())]
        cursor = end


ORDERED_REFERENCE = re.compile(
    r'(?i:the)\s+(former|latter)(?:\s+(?:(?!(?:ally|assembly|family|lily|rally)\b)[a-z]+ly|then|now))*')
ORDERED_PAIR_JOIN = re.compile(r'\s+and\s+')
ORDERED_PAIR_ACTION = re.compile(r'\s+[a-z][^.!?;:“”"\n]{0,130}[.!?]\s*')
COORDINATED_LIST = re.compile(r'(?:\band|\bor|\b[A-Z][\w’\x27-]*,)[ \t]+$')


def ordered_reporting_subjects(text, quotes, locations, roles, reports, references):
    """Resolve a reference when the immediately preceding prose names its pair."""
    if not any(row['fragment']['id'] in references for row in quotes):
        return
    from .dialogue_analysis import visible_source

    names = named_roles(roles,quotes[0]['fragment']['scene'])
    if not names:
        return
    offsets = [start for _,start,_ in locations]
    blocks = {block.id:block for block,_,_ in locations}
    # This adjectival form describes a parliamentary member already introduced
    # as the orator. Retain the earlier report as evidence for that local form.
    descriptor = 'the oratorical member'
    orator = names.get('the orator')
    orator_proofs = {}
    if orator and descriptor not in names and descriptor in text:
        orator_proofs = {row['end']:row['fragment']['mention'] for row in quotes
                         if row['fragment']['speaker']==orator and row['fragment'].get('mention')
                         and row['fragment'].get('basis')=='explicit_reporting_clause'}
        if orator_proofs:
            names[descriptor] = orator
    mentions = list(narration_index(text,quotes,names,protect_titles=True))
    edges = [start for start,_,_ in mentions]
    previous_end = 0
    for row in quotes:
        fragment = row['fragment']
        index = references.get(fragment['id'])
        if index is not None and fragment['speaker'] is None:
            report = reports[fragment['id']]
            end = min(row['start'],report['reporting_start'])
            start = max(previous_end,end-325)
            preceding = mentions[bisect_left(edges,start):bisect_left(edges,end)]
            if len(preceding)>=2:
                left,right = pair = preceding[-2:]
                if (left[2]!=right[2] and ORDERED_PAIR_JOIN.fullmatch(text[left[1]:right[0]])
                        and ORDERED_PAIR_ACTION.fullmatch(text[right[1]:end])
                        and not COORDINATED_LIST.search(text[start:left[0]])
                        and (source:=source_at(locations,offsets,left[0],right[1]))):
                    supporting = [source]
                    if any(text[a:b]==descriptor for a,b,_ in pair) and orator_proofs:
                        old = [offset for offset in orator_proofs if offset<left[0]]
                        if not old:
                            previous_end = row['end']
                            continue
                        supporting.insert(0,orator_proofs[max(old)])
                    yield fragment,pair[index][2],[
                        {**part,'visible_sha256':digest(visible_source(blocks[part['block']])[
                            part['start']:part['end']].encode())}
                        for part in supporting]
        previous_end = row['end']


REFLEXIVE_ACTION = re.compile(
    r'\s+(?:bowed\s+(his|her)\s+assent|(?:seated|found|asked|told|reminded)\s+(himself|herself))\b')


def conflicting_subject(trail,pronoun):
    if pronoun not in ('he','she'):
        return False
    # A later object ("turned her eyes to his face") cannot own the action.
    match = SELF_ACTION.match(trail) or REFLEXIVE_ACTION.match(trail)
    return bool(match and (next(w for w in match.groups() if w) in ('his','himself'))!=(pronoun=='he'))


def compatible(role, pronoun):
    label = role['label']
    if pronoun == 'he':
        return not re.match(r'(?:Mrs|Ms|Miss|Lady|Madame|Mme)\b',label)
    if pronoun == 'she':
        return not re.match(r'(?:Mr|Sir|Monsieur)\b',label)
    return True


def vocative(line, names):
    first, _, tail = line.partition(',')
    last = line.rpartition(',')[2].strip().rstrip('.?!:;')
    if tail:
        for label in (first.strip(),last):
            if speaker := names.get(label.removeprefix('my dear ').removeprefix('My dear ')):
                return speaker
    return None


def action_continuation(gap, prior_quote, following_quote):
    if '\n\n' in gap or HANDOFF.search(gap) or SELF_NAME.search(following_quote):
        return None
    match = NARRATED_ACTION.fullmatch(gap)
    if match is None or (prior_quote.rstrip().endswith('?') and SHORT_REPLY.fullmatch(following_quote)):
        return None
    subject = match['subject'].casefold()
    if any(cue['subject'].casefold()!=subject for cue in OTHER_SUBJECT.finditer(gap)):
        return None
    return subject


def description_continuation(gap, prior_quote, following_quote, punctuation, actor, verb, names):
    """Resolve a call followed by an instruction after the caller's description."""
    addressee = prior_quote.strip()
    if (verb not in ('called','called out','cried','shouted') or not addressee.endswith('!')
            or not (listener:=names.get(addressee[:-1])) or listener==actor
            or '\n\n' in gap or HANDOFF.search(gap)
            or following_quote.rstrip().endswith('?') or not COMMAND.match(following_quote.strip())):
        return None
    if punctuation==',':
        if not (apposition:=PERSONAL_APPOSITION.match(gap)):
            return None
        gap = gap[apposition.end():]
    elif punctuation!='.':
        return None
    match = POSSESSIVE_DESCRIPTION.fullmatch(gap)
    if match and len(gap)<=175 and not ANOTHER_PERSON.search(
            gap[:match.start('owner')]+gap[match.end('owner'):]):
        return {'his':'he','her':'she','their':'they'}[match['owner'].casefold()]
    return None


def continues_native_paragraph(left, right):
    if not adjacent_native_lines(left,right):
        return False
    if left.locator.get('tagged_paragraph') is not None:
        return True
    # An untagged line must wrap within the action's sentence. A new quoted
    # line after a completed sentence may instead be the next speaker.
    return left.source.rstrip()[-1:] not in '.?!…' and right.source.lstrip()[:1].islower()


def requested_restatement(text, group):
    """Require the same clause after a request to repeat, allowing a change of addressee."""
    if any(text[a['end']:b['start']]!='\n\n' for a,b in pairwise(group)):
        return False
    if any(q['fragment'].get(kind) for q in group for kind in (
            'continued','mixed_delimiters','narrative_use','spoken_form','first_person_report','shared_dialogue')):
        return False
    statement,request,answer = (text[q['start']+1:q['end']-1] for q in group[:3])
    if not re.fullmatch(r'(?:(?:say|repeat) (?:it|that)|what did you say)'
                        r'(?: to me| again)?[?!.](?:\s+Not to [^.!?]+[.!])?',request,re.I):
        return False
    previous = re.findall(r"[\w']+",statement.casefold().replace('’',"'"))
    repeat = re.findall(r"[\w']+",answer.casefold().replace('’',"'"))
    if repeat[:2]!=['i','said'] or len(repeat)<6 or answer.rstrip().endswith('?'):
        return False
    if previous==repeat[2:]:
        return True
    if previous[:2] in (['i','think'],['i','believe']):
        previous = previous[2:]
    return (len(repeat)>=7 and previous[1:]==repeat[3:] and previous[0] in ("he'll","she'll","they'll")
            and repeat[2] in ("you'll","you'd"))


def resolve_scene(text, quotes, locations, roles, reports, *, performer_context=False,
                  action_context=False, description_roles=None, report_modifiers=False,
                  trace_alternation=False, count_report_continuations=False, protect_titles=False,
                  anonymous_viewpoint=False, corroborate_anonymous=False, semicolon_continuations=False,
                  anonymous_continuations=(), targets=None, restatements=False, check_participants=False,
                  action_wraps=False, separate_questions=False, check_witnesses=False, distinct=None):
    """Return scored alternatives for unowned fragments in one source scene."""
    if not quotes:
        return {}
    config = policy()
    weights = config['weights']
    names = named_roles(roles,quotes[0]['fragment']['scene'])
    if not names:
        return {}
    # A printed name can identify the person being called even when the
    # viewpoint is too uncertain to offer that person as a speaker.
    addressees = named_roles(description_roles,quotes[0]['fragment']['scene']) if description_roles else {}
    mentions = list(narration_index(text,quotes,names,protect_titles=protect_titles))
    mention_starts = [row[0] for row in mentions]
    confirmed = [row['fragment']['speaker'] for row in quotes]
    offsets = [start for _,start,_ in locations]
    actions = '|'.join(map(re.escape,config['action_verbs']))
    speaking = '|'.join(map(re.escape,config['speaking_actions']))
    results = {}

    def source(start,end):
        i = max(0,bisect_left(offsets,start+1)-1)
        block,a,b = locations[i]
        return {'block':block.id,'start':start-a,'end':min(end,b)-a}

    def action_source(quote_end, quote_start, start, end):
        left = bisect_left(offsets,quote_end)-1
        right = bisect_left(offsets,quote_start+1)-1
        lines = locations[left:right+1]
        if any(not continues_native_paragraph(a[0],b[0]) for a,b in zip(lines,lines[1:])):
            return None
        parts = [source(max(start,a),min(end,b)) for _,a,b in lines if a<end and start<b]
        if not parts:
            return None
        # Retain exact per-block ranges while the action matcher sees a
        # physical line wrap as a newline within the same paragraph.
        reading = '\n'.join(text[max(start,a):min(end,b)] for _,a,b in lines if a<end and start<b)
        return reading, {'source':parts[0],**({'parts':parts} if len(parts)>1 else {})}

    def linked(left, right):
        a,b = quotes[left],quotes[right]
        start,end = a['end'],b['start']
        # Remove only supported adjacent reporting clauses before judging the gap.
        outer = []
        for row in (a,b):
            if report := reports.get(row['fragment']['id']):
                first,last = report['reporting_start'],report['reporting_end']
                if start<=first<last<=end:
                    outer.append((first,last))
        remaining = []
        for first,last in sorted(set(outer)):
            remaining.append(text[start:first])
            start = last
        remaining.append(text[start:end])
        return not re.search(r'\w',''.join(remaining))

    links = [linked(i,i+1) for i in range(len(quotes)-1)]

    def continues_report(left, right, report):
        stop = report['reporting_end']
        gap = text[stop:right['start']]
        interior = text[right['start']+1:right['end']-1]
        if (report.get('voice_source') and text[left['start']+1:left['end']-1].rstrip().endswith('?')
                and SHORT_REPLY.fullmatch(interior)):
            return False
        between = (text[stop-1:stop]+gap).strip()
        joined = between==',' or semicolon_continuations and between==';'
        return between=='.' or joined and interior[:1].islower()

    def same_report_paragraph(left, right, report):
        return report.get('wrapped_reporting_manner') or '\n\n' not in text[left['end']:right['start']]

    logical_positions = []
    prior_anchor = None
    position = -1
    for index,(row,speaker) in enumerate(zip(quotes,confirmed,strict=True)):
        fragment = row['fragment']
        report = reports.get(fragment['id'])
        if count_report_continuations and index and not (report or speaker or fragment.get('narrative_use')):
            left = quotes[index-1]
            prior = reports.get(left['fragment']['id'])
            if (prior and confirmed[index-1] and left['fragment'].get('basis')=='explicit_reporting_clause'
                    and left['end']<=prior['reporting_start']<prior['reporting_end']<=row['start']
                    and links[index-1] and same_report_paragraph(left,row,prior)
                    and continues_report(left,row,prior)):
                # The reporting clause connects both quotations to a single turn.
                logical_positions.append(position)
                continue
        anchor = (speaker,report['block'],report['mention_start'],report['mention_end']) if report and speaker else None
        if anchor is None or anchor!=prior_anchor:
            position += 1
        logical_positions.append(position)
        prior_anchor = anchor

    @cache
    def ambiguous_pair(pair):
        # Two reporting labels can be short and full forms of one name.
        # Preserve both roles and direct reports. Withhold only turn parity.
        if not pair.issubset(roles):
            return False
        left,right = sorted(pair,key=lambda role:len(roles[role]['label'].split()))
        short,full = (normalize_name(roles[role]['label']).split() for role in (left,right))
        if (len(short)!=2 or len(full)<3 or short[0] not in TITLES
                or short!=[full[0],full[-1]] or distinct and distinct(left,right)):
            return False
        a,b = (re.escape(roles[role]['label']) for role in (left,right))
        return not re.search(rf'\b(?:{a}\s+and\s+{b}|{b}\s+and\s+{a})\b',text,re.I)

    def participants_conflict(index, pair, neighbors):
        if check_witnesses and ambiguous_pair(frozenset(pair)):
            return True
        # Two reports can bracket a conversation without identifying its
        # participants. A third addressee weakens parity, never assigns a turn.
        left = max((i for i,_,_ in neighbors if i<index),default=index)
        right = min((i for i,_,_ in neighbors if i>index),default=index)
        if left==index or right==index:
            return False
        while right+1<len(quotes) and logical_positions[right+1]==logical_positions[right]:
            right += 1
        for i in range(left,right+1):
            entry = quotes[i]
            line = ' '.join(text[entry['start']+1:entry['end']-1].split())
            if (listener:=vocative(line,names)) and listener not in pair:
                return True
            # An introductory word may itself look like a name. Check for
            # a complete titled address after it, with a second-person clause.
            tail = line.partition(',')[2].strip()
            for candidate in (line,tail if re.search(r',\s.*\b(?:you|your)\b',tail) else ''):
                if called:=address(candidate):
                    label = called[0]
                    if normalize_name(label).partition(' ')[0] in TITLES and not addressed_owners(label,names)&pair:
                        return True
            # A direct question to an unbound title can be the second
            # half of a split report. Do not guess the respondent.
            if (logical_positions[i]==logical_positions[index]+1
                    and (title:=re.search(r",\s*(sir|madam|ma['’]am)\?$",line,re.I))
                    and not any(normalize_name(name).startswith(title[1].lower()+' ')
                                for name,role in names.items() if role in pair)):
                return True
        return False

    anonymous_positions = logical_positions
    if anonymous_continuations:
        anonymous_positions = []
        merged = 0
        for row,position in zip(quotes,logical_positions,strict=True):
            merged += row['fragment']['id'] in anonymous_continuations
            anonymous_positions.append(position-merged)

    for index,row in enumerate(quotes):
        if confirmed[index] or row['fragment'].get('narrative_use'):
            continue
        fragment = row['fragment']
        if targets is not None and fragment['id'] not in targets:
            continue
        first,last = row['start'],row['end']
        observed = reports.get(fragment['id'])
        pronoun = observed['actor'].casefold() if observed else None
        if pronoun and pronoun not in {'he','she','they'}:
            continue
        previous = max(0,index-1)
        next_index = min(index+1,len(quotes)-1)
        lower = max(quotes[previous]['end'] if index else 0, first-config['nearby_characters'])
        higher = min(quotes[next_index]['start'] if next_index!=index else len(text),last+config['nearby_characters'])
        votes = defaultdict(dict)

        def add(speaker, kind, evidence, attenuation=0):
            # A resolved viewpoint can own a printed tag but be deliberately
            # absent from the independent contextual candidate pool.
            if speaker not in roles:
                return
            role = roles[speaker]
            # A description identifies its printed occurrence. Reusing that
            # role in later dialogue requires an independent source witness.
            if speaker==addressee or role.get('discovery')=='described_speaker' or not compatible(role,pronoun):
                return
            weight = max(1,weights[kind]-attenuation)
            if kind not in votes[speaker] or votes[speaker][kind]['weight']<weight:
                votes[speaker][kind] = {'kind':kind,'weight':weight,**evidence}

        line = text[first+1:last-1]
        addressee = vocative(line,names)
        if (check_witnesses and pronoun and not addressee and line.endswith(',')
                and re.search(r'\b(?:you|your)\b',line,re.I)):
            addressee = addressed_role(line,names)
        prior_mentions = mentions[bisect_left(mention_starts,lower):bisect_left(mention_starts,first)]
        written = (WRITTEN_REPORT.search(text,observed['reporting_start'],observed['reporting_end'])
                   if performer_context and observed and 'spoken_form' in observed else None)
        writer_report = written and written[1].casefold()==pronoun
        writers = []
        if writer_report:
            paragraph = text.rfind('\n\n',0,first)
            paragraph = paragraph+2 if paragraph>=0 else 0
            for start,end,speaker in prior_mentions:
                lead = text[paragraph:start].rstrip()
                if (start>=paragraph and (not lead or lead[-1] in '.!?')
                        and WRITING_ACTION.match(text,end,first)):
                    writers.append((start,end,speaker))
        conflicting = set()
        for start,end,speaker in prior_mentions:
            lead = text[lower:start].rstrip()
            trail = text[end:first]
            if action_wraps and '  ' in trail and not writer_report:
                block,offset,limit = locations[bisect_right(offsets,end)-1]
                if first<=limit:
                    trail = compact_soft_wraps(block,end-offset,trail)
            # A name used as an object is weak proximity evidence only.
            subject = not lead or bool(re.search(r'[.!?;:]\s*$',lead))
            if check_witnesses and subject and conflicting_subject(trail,pronoun):
                conflicting.add(speaker)
            speaking_beat = re.match(rf'\s+(?:(?:{actions})\b[^.?!;]{{0,84}}?\band\s+)?(?:{speaking})\b[^.!?;]{{0,22}}[.!?:,]\s*$',trail)
            action = re.match(rf'\s+(?:{actions})\b[^.!?;]{{0,84}}[.!?:,]\s*$',trail)
            same_block = text[end:first].count('\n\n')==0
            witness = {'source':source(start,end)}
            if writer_report:
                if (writers==[(start,end,speaker)] and writing_subject(trail)
                        and not any(other!=speaker for a,_,other in prior_mentions if a>end)):
                    add(speaker,'writing_subject',{'source':source(start,first)})
                else:
                    add(speaker,'nearby_name',witness,int(first-end>120))
            elif subject and speaking_beat:
                add(speaker,'speaking_action',witness)
            elif subject and action and (same_block or pronoun):
                add(speaker,'local_reporting_subject' if pronoun else 'adjacent_action',witness)
            elif pronoun:
                # The subject of a question tag is not an independent
                # nearby mention for a reply in another paragraph.
                if (separate_questions and not same_block and index and confirmed[previous]==speaker
                        and observed.get('verb') not in ('added','continued','resumed')
                        and text[quotes[previous]['end']-2:quotes[previous]['end']-1]=='?'
                        and (question:=reports.get(quotes[previous]['fragment']['id']))
                        and question['reporting_start']<=start<end<=question['reporting_end']):
                    continue
                add(speaker,'nearby_name',witness,int(first-end>120))

        neighbors = []
        for direction in (-1,1):
            for steps in range(1,config['turn_window']+1):
                near = index+steps*direction
                if not 0<=near<len(quotes) or not links[min(near,near-direction)]:
                    break
                if role := confirmed[near]:
                    distance = abs(logical_positions[near]-logical_positions[index])
                    neighbors.append((near,role,distance))
                    if pronoun and not writer_report:
                        anchor = quotes[near]
                        turn = anchor['fragment']['id']
                        report = reports.get(turn,{})
                        # The next paragraph can introduce a different speaker.
                        # These tags identify their own quote, not the preceding pronoun.
                        reply = report.get('verb')=='screamed' or report.get('adjacent_named_report')
                        if direction<0 or not reply or same_report_paragraph(row,anchor,report):
                            add(role,'local_reported_turn',{'turn':turn},distance-1)

        if not observed and row['bare']:
            pair = {speaker for _,speaker,_ in neighbors}
            anonymous_pair = False
            # An unnamed narrator only corroborates a close, independently
            # reported turn by the candidate. Distant reports can belong to
            # another participant in a larger conversation.
            if anonymous_viewpoint and len(pair)==1:
                origin = anonymous_positions[index]
                local = [(near,role,abs(anonymous_positions[near]-origin)) for near,role,_ in neighbors]
                if not corroborate_anonymous or any(distance==2 for _,_,distance in local):
                    for near in (index-1,index+1):
                        if not 0<=near<len(quotes) or not links[min(index,near)] or confirmed[near]:
                            continue
                        nearby = quotes[near]['fragment']
                        report = reports.get(nearby['id'])
                        if (report and report['actor'].casefold()=='i' and 'spoken_form' not in report
                                and not nearby.get('narrative_use')):
                            local.append((near,'narrator',abs(anonymous_positions[near]-origin)))
                            anonymous_pair = True
                    if anonymous_pair:
                        neighbors = local
                        pair.add('narrator')
            if len(pair)==2 and not (check_participants and not anonymous_pair
                                     and participants_conflict(index,pair,neighbors)):
                # A proposal must have support on both sides or corroboration
                # from two confirmed relatives in the same local exchange.
                proof = {'distinct_roles':sorted(pair)} if trace_alternation else {}
                for near,speaker,distance in neighbors:
                    expected = next(iter(pair-{speaker})) if distance%2 else speaker
                    edge = 'before' if near<index else 'after'
                    evidence = {'turn':quotes[near]['fragment']['id'],'side':edge}
                    if expected not in roles or expected==addressee or anonymous_pair and expected=='narrator':
                        continue
                    by_side = votes[expected].setdefault('alternation',{})
                    score = max(1,weights['alternating_turn']-int(distance>2))
                    if edge not in by_side or by_side[edge]['weight']<score:
                        by_side[edge] = {'kind':'alternating_turn','weight':score,**evidence,**proof}
                if (restatements and not anonymous_pair and index>=2 and index+1<len(quotes)
                        and not confirmed[index-1] and quotes[index-1]['bare']
                        and not reports.get(quotes[index-1]['fragment']['id'])
                        and quotes[index+1]['fragment'].get('basis')=='explicit_reporting_clause'
                        and requested_restatement(text,quotes[index-2:index+2])):
                    for near,owner,distance in neighbors:
                        if (near>=index or distance!=2 or logical_positions[near]!=logical_positions[index-2]
                                or owner==confirmed[index+1] or owner not in votes
                                or quotes[near]['fragment'].get('basis')!='explicit_reporting_clause'):
                            continue
                        sides = votes[owner].get('alternation',{})
                        if (set(sides)=={'before','after'} and sides['before']['turn']==quotes[near]['fragment']['id']
                                and sides['after']['turn']==quotes[index+1]['fragment']['id']):
                            sides['before'].update(kind='requested_restatement',
                                statement=quotes[index-2]['fragment']['id'],request=quotes[index-1]['fragment']['id'])
                for evidence in votes.values():
                    for side,value in evidence.pop('alternation',{}).items():
                        evidence['alternation_'+side] = value

        if not observed and index and confirmed[previous]:
            anchor = quotes[previous]
            witness = {'turn':anchor['fragment']['id']}
            line = text[anchor['start']+1:anchor['end']-1]
            if links[previous] and row['bare']:
                role = vocative(line,names)
                if role and role!=confirmed[previous]:
                    add(role,'addressed_reply',witness)
            if ((previous_report := reports.get(anchor['fragment']['id'])) and not previous_report.get('kinship_report')
                    and anchor['end']<=previous_report['reporting_start']<previous_report['reporting_end']<=first):
                start = previous_report['reporting_end']
                gap = text[start:first]
                if (report_modifiers and not links[previous] and not votes
                        and anchor['fragment'].get('basis')=='explicit_reporting_clause'):
                    # A comma followed by the reported speaker's condition can
                    # finish the tag without introducing another speaker.
                    modifier_start = start-int(text[start-1:start]==',')
                    modifier = text[modifier_start:first]
                    following = text[first+1:last-1]
                    if ('\n\n' not in modifier and REPORT_MODIFIER.fullmatch(modifier)
                            and not SELF_NAME.search(following)
                            and not (line.rstrip().endswith('?') and SHORT_REPLY.fullmatch(following))
                            and (proof:=action_source(anchor['end'],first,modifier_start,
                                                      modifier_start+len(modifier.rstrip())))):
                        add(confirmed[previous],'continued_after_report',{**witness,**proof[1]})
                if links[previous] and same_report_paragraph(anchor,row,previous_report):
                    if continues_report(anchor,row,previous_report):
                        add(confirmed[previous],'continued_after_report',witness)
                elif (action_context and confirmed[previous] in roles and gap.strip() and not votes
                        and (text[start-1:start]=='.' or addressees)
                        and anchor['fragment'].get('basis')=='explicit_reporting_clause'):
                    action_start = first-len(gap.lstrip())
                    action_end = start+len(gap.rstrip())
                    action = action_source(anchor['end'],first,action_start,action_end)
                    if action:
                        actor = confirmed[previous]
                        following = text[first+1:last-1]
                        end = text[previous_report['reporting_start']:start].rstrip()[-1:]
                        if text[start-1:start]=='.' and (subject:=action_continuation(action[0],line,following)):
                            if compatible(roles[actor],subject):
                                add(actor,'continued_after_action',{**witness,**action[1]})
                        elif addressees and (subject:=description_continuation(
                                action[0],line,following,end,actor,previous_report['verb'],addressees)):
                            if compatible(roles[actor],subject):
                                add(actor,'continued_after_description',{**witness,**action[1]})

        if votes:
            ranked = [{'speaker':speaker,'score':sum(v['weight'] for v in evidence.values()),
                       'evidence':list(evidence.values())} for speaker,evidence in votes.items()]
            ranked.sort(key=lambda r:(-r['score'],r['speaker']))
            if ranked[0]['speaker'] not in conflicting:
                results[fragment['id']] = ranked
    return results
