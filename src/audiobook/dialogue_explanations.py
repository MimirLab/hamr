"""Attribute an explanation between independently established conversational partners."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import groupby, pairwise
import re

from .core import Block, digest
from .dialogue_actions import DIRECTED_WATCH_ASIDE, REPORT_NAME
from .dialogue_analysis import ADVERBIAL_PRONOUN_REPORT, ALTERED_VOICE_REPORT, OUTCRY_AND_RECOIL, visible_source
from .dialogue_context import addressed_owners, compatible, named_roles, protected_ownership, vocative
from .dialogue_exchange import EMBARRASSED_BEAT, NEW_PARTICIPANT, OBJECTION, SECOND_PERSON, VISIT_BREAK
from .dialogue_identity import PERSON_TOKEN, heading, normalize_name
from .dialogue_visits import ENTRY, narrative


SPEECH_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:said|asked|replied|answered|added|continued)'
    r'(?:(?: [a-z]+ly)|(?:, (?:smiling|grinning|nodding)(?: [a-z]+ly)?))?[,.][ \t]*',re.I)
VIEWPOINT_LEAD = re.compile(
    r'(?P<actor>he|she) (?:supposed|thought|reckoned|reflected|figured)\.[ \t]+'
    r'(?:Speaking of(?: that| it)?(?:,[ \t]+actually)?|Come to think of it)[—–][ \t]*$',re.I)
INQUIRY = re.compile(r"(?:how|what|where|when|why|which|who|is|are|was|were|can|could|would|"
                     r"do|does|did|has|have)\b",re.I)
QUESTION_FOCUS = re.compile(r'\b(?:you|your|this|that|it|there)\b',re.I)
ECHO_QUESTION = re.compile(r'[\w-]+(?: [\w-]+){1,4}\?',re.I)
FIRST_PERSON = re.compile(r'\b(?:I|my|me|we|our)\b',re.I)
CONFIRMATION = re.compile(r"(?:yes|no|right|exactly|correct|that['’]s right|that's correct)[.!?,]",re.I)
COMPARISON = re.compile(r'\b(?:different|difference|better|worse|easier|harder)\b',re.I)
COMPARATIVE_ANSWER = re.compile(
    r'[^.?!,:]{1,45} (?:is|was|are|were) (?:much |far |a lot )?(?:better|worse|easier|harder)\b',re.I)
POSSESSED_TOPIC = re.compile(r'\bmy[ \t]+([^\W\d_]+)',re.I)
SILENCE = re.compile(r'(?:…|\.{3})')
SILENT_REACTION = re.compile(r'(?P<actor>he|she)(?:[’\']d)?\b',re.I)
CUTOFF_REACTION = re.compile(r'[ \t]+(?P<actor>He|She) (?:stopped|paused|broke off)\b')
DEMONSTRATIVE_INVITATION = re.compile(r"(?:let me (?:show|demonstrate)|i(?:['’]ll| will) show)\b",re.I)
REACTION_QUESTION = re.compile(r'(?:really|truly|seriously|are you sure)\?',re.I)
REACTION_PREFIX = re.compile(r'(?P<actor>He|She) (?:frowned|blinked|hesitated|raised an eyebrow)\.[ \t]+')

CALL_TO_WAIT = re.compile(r'(?:wait(?:, wait)?|hold on|hang on|one moment)[.!?]',re.I)
RESTRICTION = re.compile(r"\b(?:no|not|without|only|just|don['’]t|keep|unless)\b",re.I)
CONDITIONAL_WARNING = re.compile(r'(?:if|otherwise|in case)\b',re.I)
COMMITMENT = re.compile(r"(?:…|\.\.\.)?[ \t]*I(?:['’]ll| will)\b",re.I)

CONTACT_REQUEST = re.compile(
    r'(?:(?:just|please|go ahead and) )?(?:hit|strike|tap|push|pull|touch|grab|poke|shove) me[!.,]',re.I)
HALTED_ACTION = re.compile(
    r'(?P<actor>He|She) (?:halted|stopped|checked|held) (?P<possessive>his|her) '
    r'(?:fist|hand|arm|foot|leg) [^.!?;:\r\n]{1,65}\b(?P<target>his|her) '
    r'(?:nose|face|head|chest|shoulder|arm)\.')
AVOID_CONTACT = re.compile(r'(?:duck|dodge|move|step back|get back|watch out)[.!]',re.I)
PROTEST = re.compile(r"(?:no, )?(?:don['’]t stop|keep going|carry on|go on)[.!?,]",re.I)
INTERRUPTED_REQUEST = re.compile(r"(?:keep|go on|do it|don[’']t stop)\b.*(?:—|–|--)",re.I)
IMPACT = re.compile(r'(?P<actor>He|She) (?:hit|punched|struck|slapped|kicked|pushed|shoved) '
                    r'(?P<target>him|her)(?: [^.!?;:\r\n]{1,95})?\.')
POSSESSIVE = {'he':'his','she':'her'}
SUBJECT = {'his':'he','her':'she','him':'he'}
NAMED_TAG = re.compile(rf'[ \t]+(?:said|replied|answered|added) (?P<name>{REPORT_NAME})\.[ \t]+')
SUSTAINED_REACTION = re.compile(
    r'(?P<subject>He|She) (?:looked|sounded|seemed|was) [^.!?;:“”"\r\n]{1,160}\.[ \t]+'
    r'(?P=subject) (?:was |kept )?(?:holding|clutching|covering|cradling|rubbing|wiping|breathing|pressing) '
    r'[^.!?;:“”"\r\n]{1,120}\.[ \t]+')
BODY_POSSESSOR = re.compile(r"\b(his|her) (?:nose|mouth|face|eyes?|hands?|arms?|head|chest)\b",re.I)

REASSURING_OPENER = re.compile(r'(?:okay|ok|all right|right|well|yes)[,.!]',re.I)
REASSURANCE = re.compile(
    r"(?:I(?:['’]m| am) (?:fine|good|ready|okay|all right)|it(?:['’]s| is) (?:fine|okay|all right))[.!]",re.I)
REASSURING_REACTION = re.compile(
    r'[ \t]+(?P<actor>He|She) (?:gave|flashed) (?P<target>him|her) (?:a|an) '
    r'(?:[a-z-]+ ){0,4}(?:smile|grin|nod|wink) as (?:if|though) to prove it\.[ \t]+')
RENEWED_OFFER = re.compile(
    r"(?:let['’]s|let me|can we|could we) [^.!?—–]{1,60}\b(?:again|once more|another go)\b",re.I)
REFUSES_TO_CONTINUE = re.compile(
    r"(?:we(?:['’]re| are) (?:done|finished)|that(?:['’]s| is) enough|no more)[.!]",re.I)
SHORT_PROTEST = re.compile(r'(?:seriously|really|come on|please)[!?]',re.I)
DEPARTING_PARTNER = re.compile(
    r'(?P<actor>He|She) (?:(?:started|began) (?:walking|moving|turning)|walked|moved|turned) '
    r'(?:away|to leave)\b')
ADDRESSEE_LOOK = re.compile(
    r'(?:^|(?<=[.!?]))[ \t]*(?P<actor>He|She) (?:stared|glared|looked) '
    r'(?:(?:up|back|down) )?at (?P<target>him|her)\.[ \t]*$')
RETRY = re.compile(r'(?:try|go|do it)[.,!]?[ \t]+(?:again|once more)[.!?]',re.I)

CONTINUE_URGE = re.compile(r"(?:keep going|go on|keep at it|carry on|don[’']t stop)[,.!]",re.I)
REPEATED_ATTEMPT = re.compile(
    r'(?P<actor>He|She) (?:tried again|had another go|(?:pressed|went) on|made another attempt)\b')
REQUEST_TO_SELF = re.compile(r'(?:please )?(?P<verb>[a-z]{3,})(?: [a-z-]+){0,3} me[.!?]',re.I)
REQUEST_FOR_DIRECTNESS = re.compile(
    r"(?:(?:just|please) |you can )?(?:ask|tell) me to (?P<action>[a-z]+(?: [a-z-]+){0,5}) "
    r"if that(?:['’]s| is) what you (?:mean|want)[.!?]",re.I)
ACKNOWLEDGED_REQUEST = re.compile(r'(?:then|please) (?P<action>[a-z]+(?: [a-z-]+){0,5})[.!?]',re.I)
AGREES_TO_REPHRASE = re.compile(r'(?:okay|ok|fine|right|all right)(?:, (?:okay|fine|right))?[,.!]',re.I)
REPLY_REACTION = re.compile(r'(?P<actor>He|She) (?:sighed|frowned|paused|exhaled|hesitated)\.[ \t]+')

REQUEST_MODIFIER = re.compile(r"\b(harder|softer|faster|slower|lighter|higher|lower|louder|more|less)[.!]$",re.I)
OPPOSITE_ACTOR_LEAD = re.compile(r'(He|She|His|Her)\b')
LOOK_AT_PARTNER = re.compile(
    r'\b(?P<actor>he|she) (?:was )?(?:grinned|grinning|smiled|smiling|looked|looking|stared|staring|glared|glaring)'
    r'(?: [a-z]+ly)? at (?P<target>him|her)\.[ \t]*$',re.I)
OPTIONAL_INSTRUCTION = re.compile(
    r'(?:add|include|try|use|bring|turn|put|take|keep)\b[^.!?]{1,80} if you (?:want|like|wish|can)[,.!]',re.I)
GUIDANCE_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:said|added|continued|purred|murmured|insisted|called)'
    r'(?: [a-z]+ly)?\.[ \t]*')
FOLLOWED_INSTRUCTION = re.compile(r'So (?P<actor>he|she) did\.[ \t]*')
SHORT_REACTION = re.compile(
    r'(?P<actor>He|She) (?:groaned|sighed|laughed|paused|frowned|grimaced|blinked)\.[ \t]+')
APOLOGY = re.compile(r"(?:sorry|I(?:[’']m| am) sorry|my apologies)[,.!]",re.I)
APOLOGY_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:said|added|replied)(?:, (?:cringing|blushing|flinching|smiling))?\.[ \t]+')
DISPLAY_BEAT = re.compile(
    r'(?P<actor>He|She) (?:spread|raised|opened|held up) (?P<possessive>his|her) (?:arms|hands) '
    r'(?:as though|as if) to say,[ \t]+look at me(?: now)?\.(?:[ \t]+(?P=actor) looked [a-z ]{2,40}\.)?')
ADDITIONAL_ABILITY = re.compile(
    r'(?:fair enough|all right|okay|right|I see)[,.!] What else (?:can|could|do) you [^.!?]{1,42}\?',re.I)
CONSIDERED_DISPLAY = re.compile(
    r'(?P<actor>He|She) (?:thought about it|considered that|paused to think|considered it)\.[ \t]+')
AMOUNT_TO_SHOW = re.compile(
    r'(?:how much|what|which [a-z]+) (?:do|would) you (?:want|like) (?:to see|me to show(?: you)?)\?',re.I)

ASK_TO_DEMONSTRATE = re.compile(
    r'(?:(?:can|could|would) you (?:show|demonstrate)|what else (?:can|could|do) you (?:do|show|demonstrate))'
    r'\b[^.!?]{0,52}\?',re.I)
DISPLAY_AMOUNT_RESPONSE = re.compile(
    r'(?:give me|show me|let me see) (?:(?:just|only|about) )?'
    r'(?:\d{1,3}(?:[.,]\d+)?(?:[ \t]*%|[ \t]+percent|[ \t]+per cent)'
    r'|half|(?:a|one) (?:half|third|quarter)|three quarters)'
    r'(?: of it)?[.!](?:[ \t]+(?:at least at first|at first|for now|to start(?: with)?)[.!])?',re.I)
BEGIN_DEMONSTRATION = re.compile(
    r'(?P<actor>he|she) (?:grinned|smiled|nodded)(?: [a-z]+ly)? (?:at|to) (?P<target>him|her)\.'
    r'[ \t]+(?:then )?(?P=actor) (?:snapped|raised|spread|lifted|held up|clapped)'
    r' (?P<possessive>his|her) (?:fingers|hands?|arms?)\.',re.I)

EXIT_MOTION = (r'(?:(?:got|came|flew|climbed|crawled|rolled|stepped|ran|jumped|burst|stumbled|staggered|walked)'
               r'(?: (?:tumbling|stumbling|staggering|running|rolling))? out|escaped|emerged)')
NARRATED_EXIT = re.compile(rf'(?P<actor>He|She) {EXIT_MOTION}\b')
EXIT_ADDRESSEE = re.compile(rf'\byou (?:already )?{EXIT_MOTION}\b',re.I)
FACED_ONLOOKER = re.compile(
    rf'(?P<actor>He|She) (?:turned to face|turned to look at|turned towards?|faced) (?P<name>{REPORT_NAME})'
    r'(?:,)? (?:standing )?with (?P<possessive>his|her) arms (?:crossed|folded)\.[ \t]+')
SHARED_ASSESSMENT = re.compile(r'(?P<topic>it|that) (?:was|felt|looked|seemed|sounded|worked|had been)\b',re.I)
BRIEF_CONFIRMATION = re.compile(
    r"(?:pretty much|more or less|basically|exactly|yes|that[’']s right|I suppose so)[.!]",re.I)

STARTS_TO_TRANSFORM = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:(?:snapped (?P<possessive>his|her) fingers|clapped),? and (?P=actor) )?'
    r'(?:started|began) to (?:warp|shift|transform|change|grow|shrink)\.[ \t]*',re.I)
TRANSFORMED_APPEARANCE = re.compile(r'(?P<possessive>his|her) (?:skin|body|face|shape|height|eyes|hair|features)\b',re.I)
DESCRIBED_ILLUSION = re.compile(r'\b(?:an|the) (?:illusion|mirage|glamour|disguise|projection)\b',re.I)
ALTERED_FORM_REACTION = re.compile(
    r'[ \t]*The(?: [a-z-]+){1,4} (?:sounded|looked|seemed) (?:[a-z-]+ ){0,3}[a-z-]+\.[ \t]*',re.I)
RESPONSE_TAG = re.compile(r'[ \t]+(?P<actor>he|she) (?:said|offered|admitted|observed|remarked)\.[ \t]*',re.I)
RETURNS_TO_FORM = re.compile(
    r'(?P<actor>He|She) (?:shrank|grew|changed|transformed|shifted|warped|returned) back (?:to|into) '
    r'(?:(?P<possessive>his|her) (?:normal|usual|original|own) (?:size|shape|form|self)'
    r'|normal(?: (?:human )?(?:size|shape|form))?)\b')

RECALLED_CONTEST = re.compile(
    r"you (?:said|mentioned|told me) (?:that )?you(?:[’']d| had)? "
    r"(?:fought|faced|raced|challenged|competed with|trained with|sparred with|played against|went up against)"
    r" (?P<opponent>[^,.!?]{2,90})[,.?]",re.I)
OUTCOME_BASE = {
    'beat':'beat','defeated':'defeat','bested':'best','overpowered':'overpower',
    'outmatched':'outmatch','outpaced':'outpace','outplayed':'outplay','won against':'win against',
}
PAST_OUTCOME = '|'.join(OUTCOME_BASE)
PREDICTED_OUTCOME = '|'.join(OUTCOME_BASE.values())
RECALLED_OUTCOME = re.compile(
    rf"(?i:yeah|yes|right|sure|that[’']s right),[ \t]+(?P<name>{REPORT_NAME}),[ \t]+"
    rf"(?P<subject>he|she|they) (?P<verb>{PAST_OUTCOME})\b[^.!?]{{0,80}}\bme\b")
ASKS_COMPARISON = re.compile(
    r'how (?:strong|fast|good|skilled|tough|dangerous) (?:is|was|are|were) (?P<subject>he|she|they)'
    r'(?P<relative> (?:compared to|relative to|next to|against) me)?\?',re.I)
COMPARED_TO_ASKER = re.compile(r'(?:compared to|relative to|next to|against) me[.?]',re.I)
REQUESTS_CANDOR = re.compile(r'(?:honest|honestly|do you want the truth|you want the truth)\?',re.I)
INVITES_CANDOR = re.compile(r'(?:yes|go ahead|be honest|please do|I do)[.!]',re.I)
PREDICTS_OUTCOME = re.compile(
    rf'(?P<subject>he|she|they) (?:can|could|would|will|might) (?:(?:probably|easily|likely|definitely) )?'
    rf'(?P<verb>{PREDICTED_OUTCOME})\b[^.!?]{{0,50}}\byou\b',re.I)

PERCEPTION_VERB = r'(?:feel|sense|see|hear|detect|notice|smell|spot|locate|find)'
MISSING_PERCEPTION = re.compile(
    rf"\bwhy (?:can[’']t|cannot|couldn[’']t|don[’']t|didn[’']t) we (?P<sense>{PERCEPTION_VERB})\b[^!?]{{1,62}}\?$",re.I)
EXPECTED_PERCEPTION = re.compile(
    rf'\bI (?:can|could) (?:usually |normally |typically |almost always )?(?P<sense>{PERCEPTION_VERB})\b',re.I)
HEAD_SHAKE = re.compile(r'(?P<actor>He|She) shook (?P<possessive>his|her) head\.[ \t]+')
THOUGHTFUL_BITE = re.compile(r'(?P<actor>He|She) (?:chewed|bit) (?P<possessive>his|her) (?:lower )?lip\.[ \t]+')
SELF_CORRECTION = re.compile(
    r"(?:we(?:[’']re| are)? )(?P<verb>missing|overlooking|forgetting|missed|overlooked|forgot) "
    r"(?P<object>[^.!?]{1,38})[.!][ \t]+(?:no, )?I(?:[’']m| am)? (?P=verb) (?P=object)[.!]",re.I)
FOLLOWS_GAZE = re.compile(
    rf'(?P<actor>{REPORT_NAME}) (?:followed|tracked) (?P<possessive>his|her) (?:gaze|look|line of sight)'
    r'(?:, and|, then)?[ \t]*(?:…|\.{3}|—)[ \t]*')
NOTICES_CLUE = re.compile(r'(?:wait|hold on|hang on|of course|wait a second)[,.!?]',re.I)
PERCEPTION_EXPECTATION = r'(?:should|must|ought to)'
PERCEPTION_INABILITY = r"(?:can[’']t|cannot|couldn[’']t)"
PREDICTS_PERCEPTION = re.compile(rf'\b{PERCEPTION_EXPECTATION}\b',re.I)
FAILED_PERCEPTION = re.compile(
    rf'\b(?:{PERCEPTION_INABILITY} (?:ever |even |quite )?{PERCEPTION_VERB}\b'
    rf'|{PERCEPTION_EXPECTATION} (?:be able to )?{PERCEPTION_VERB}\b[^.!?…]{{1,85}}'
    rf' (?:but|yet) (?:I|we) {PERCEPTION_INABILITY}\b)',re.I)
SELF_REPROACH = re.compile(
    r"\b(?:I(?:[’']m| am) not usually|I should have (?:noticed|seen|known)|I can[’']t believe I|how did I miss)\b",re.I)
EMBARRASSED_GESTURE = re.compile(
    r'(?P<actor>He|She) (?:groaned|sighed|winced), (?:palming|covering|rubbing|holding) '
    r'(?P<possessive>his|her) (?:face|eyes|forehead|head)\.[ \t]+')
RECOGNIZES_INFERENCE = re.compile(
    r'(?P<actor>He|She) (?:caught|got|followed|understood) (?P<possessive>his|her) '
    r'(?:drift|point|meaning|train of thought)\.[ \t]+')
INTERRUPTED_INFERENCE = re.compile(
    r"(?:wait[.!?,] )?you(?:[’']re (?:saying|thinking)| are (?:saying|thinking)| mean)[^.!?—–]{0,60}(?:—|–|--)",re.I)
REVEALS_LOCATION = re.compile(
    r"(?:they(?:[’']re| are)|it(?:[’']s| is)) (?:down there|up there|underneath|above|beneath|below|behind|inside|under|in)"
    r"\b[^.!?]{0,40}[.!]",re.I)
EXCHANGES_A_LOOK = re.compile(
    r'[ \t]*They (?:(?:stared|looked|glanced|gazed) at (?:each other|one another)|exchanged (?:a|one) (?:glance|look))\.')

INSPECTS_SURFACE = re.compile(rf'(?:^|(?<=[.!?]))[ \t]*(?P<name>{REPORT_NAME}) (?:knelt|crouched|stooped|bent down)\b')
CONTACTS_SURFACE = re.compile(
    r"\b(?P<possessive>his|her) (?:palm|hand|fingers) (?:against|onto|on) "
    r"(?:the|a) (?:ground|wall|stone|floor|rock|surface)\b")
FINISHES_INSPECTION = re.compile(r'(?P<actor>He|She) nodded\.[ \t]*$')
CONFIRMS_OPENING = re.compile(r"(?:yes|yep|here it is|there it is|I found it|I see it)[,.!]",re.I)
FOUND_PASSAGE = re.compile(
    r'\b(?:tunnel|passage|shaft|doorway|stairwell|opening|vent)\b[^.!?]{0,55}\b(?:opens|leads|down|under|through|ahead)\b',re.I)
PARTNER_LOOKS = re.compile(
    rf'[ \t]+(?P<name>{REPORT_NAME}) (?:tried (?:to )?(?:find(?:ing)?|see(?:ing)?|look(?:ing)? for)'
    r'|looked for|checked|searched for) it\b')
CARRIED_GUIDE = re.compile(
    r'(?:something|someone|somebody) (?:was )?(?:climbing|scrambling|crawling) (?:up|onto|on) '
    r'(?P<possessive>his|her) back\.',re.I)
RECOGNIZES_GUIDE = re.compile(
    r'\b(?P<actor>he|she) (?:realized|realised|recognized|recognised|saw|noticed)(?: that)? it was (?P<guide>him|her)\.',re.I)
GUIDE_POINTS = re.compile(
    r'(?P<actor>He|She) (?:pointed|gestured|nodded) (?:at|to|toward|towards|down) (?:the|a) '
    r'[^.!?:“”"\r\n]{1,50}\.[ \t]*$')
DESCENT_COMMAND = re.compile(
    r'(?:(?:okay|ok|right|all right|now),? )?(?:you (?:can|may|should|have to|need to) |just |go ahead and )?'
    r'(?:go|climb|head|lower us|carry me|take us) down\b',re.I)
CARRIER_DESCENDS = re.compile(
    r'(?P<actor>He|She)\b[^"“”\r\n]{1,235}\b(?:climbed|scrambled|slid|stepped|descended'
    r'|(?:hauled|hauling|lowered|lowering) (?P<reflexive>himself|herself)) down\b')
DESCENT_DISTANCE = re.compile(r'how (?:much (?:farther|further|longer|is left)|far(?:ther|ther still| left)?)\?',re.I)
EFFORT_TAG = re.compile(r'[ \t]+(?P<actor>he|she) (?:grunted|gasped|asked|managed|said)\.[ \t]*',re.I)
NEAR_THE_END = re.compile(r'(?:almost there|nearly there|not far now|not much farther|just a little farther)[.!]',re.I)
REACHES_LANDING = re.compile(
    r'\b(?P<actor>he|she) (?:(?:reached|found|hit|landed on) (?:the )?(?:floor|ground|bottom|ledge)'
    r'|let (?P<reflexive>himself|herself) drop)\b',re.I)

TAKES_A_TURN = re.compile(r"(?:my turn|now it(?:['’]s| is) my turn|here goes)[.!][ \t]+",re.I)
HOLDING_WARNING = re.compile(
    r'(?:hold|hang) (?:on(?: tight| to me)?|tight)|(?:keep holding on|stay close)',re.I)
NAMED_WARNING_RECIPIENT = re.compile(
    rf'[ \t]+(?P<actor>he|she) (?:told|warned|said to|called to) (?P<name>{REPORT_NAME})\.[ \t]*')
PREPARES_TO_ACT = re.compile(
    r'(?P<actor>He|She) (?:(?:narrowed|closed) (?P<possessive>his|her) eyes|braced (?:himself|herself)'
    r'|took a breath|squared (?:his|her) shoulders|set (?:his|her) jaw)\.[ \t]*$')
ACTOR_CONTINUES = re.compile(
    r'(?P<actor>He|She) (?:set|took|tightened|gripped|adjusted|swung|grasped|pulled|shifted|raised) '
    r'(?P<possessive>his|her)\b')
TAKES_HOLD = re.compile(
    r'^(?:(?:instantly|then|at once|without thinking),? )?(?P<actor>he|she) '
    r'(?:grabbed|caught|pulled|gathered) (?P<recipient>her|him)\b',re.I)
SHIELDS_PARTNER = re.compile(
    r'\b(?:blocking|blocked|shielding|shielded|covering|covered|sheltering|sheltered) '
    r'(?P<recipient>her|him)(?: off)? with (?P<possessive>his|her) (?:back|arms?|body|coat|shield)\b',re.I)
LEAVES_PROTECTION = re.compile(
    rf'(?:^|(?<=[.!?]))[ \t]*(?P<name>{REPORT_NAME}) (?:stepped out|pulled away|moved away|emerged) '
    r'from (?:behind )?(?P<protector>him|her)\b')
RECALLS_RESCUE = re.compile(
    r'\bI (?:(?:saved|rescued|shielded|protected) you|(?:managed to )?get you out|got you out'
    r'|put [^.!?]{1,55} into (?:saving|shielding|protecting) you)\b',re.I)

SHOWS_DISTRESS = re.compile(r'\b(?:tottering|swaying|staggering|dizzy|lightheaded|light-headed|pale|shaking)\b',re.I)
DISTRESSED_TAG = re.compile(r'[ \t]+(?P<actor>he|she) (?:gasped|stammered|murmured|whispered|managed)\.[ \t]+')
INCOMPLETE_WARNING = re.compile(r"\bI (?:think|feel|might|may|can[’']t)\b[^\r\n]{0,90}(?:—|–|--|…|\.{3})",re.I)
LOSES_CONSCIOUSNESS = re.compile(
    r'(?:(?:then|suddenly) )?(?P<actor>he|she) (?:(?:fainted|blacked out|passed out)'
    r'|(?:slumped|collapsed|sagged|crumpled) [^.!?\r\n]{1,60},? and (?P<possessive>his|her) eyes '
    r'(?:rolled back|closed|fluttered shut))\.',re.I)
WAITS_FOR_RECOVERY = re.compile(r'(?P<actor>He|She)\b[^.!?\r\n]{0,90}\bwaited[^.!?\r\n]{0,25}\.')
REGAINS_CONSCIOUSNESS = re.compile(
    r'(?:(?:eventually|at last|soon|a moment later|after a while) )?(?P<actor>he|she)'
    r' (?:woke(?: up)?|came (?:to|round|around)|opened (?P<possessive>his|her) eyes)\.[ \t]+',re.I)
LOOKS_AT_WITNESS = re.compile(
    r'(?P<actor>he|she) (?:blinked|looked|stared|glanced) at (?P<witness>him|her)'
    r'(?:,? [^.!?\r\n]{1,80})?\.[ \t]+',re.I)
RECOVERY_QUESTION = re.compile(r'(?:did I|was I|have I|what did I|how long was I|what happened to me)\b',re.I)
WITNESS_REPLY = re.compile(
    r"(?:don[’']t (?:die|move|stand|worry)|are you (?:all right|okay|hurt|with me)|take it easy"
    r"|easy|you[’']re all right|you (?:passed out|fainted))[.!?,]",re.I)


SPEAKER_REACTION = re.compile(
    r'[ \t]*(?P<actor>he|she) (?:made a face|rolled (?:his|her) eyes|shook (?:his|her) head|'
    r'smiled|grinned|sighed|shrugged|frowned|grimaced|winced)(?: [a-z]+ly)?\.[ \t]*',re.I)
DISMISSES_CLAIM = re.compile(
    r"(?:(?:oh|ah),[ \t]*)?(?:p(?:s+)h+|pish|please|nonsense|hardly|come (?:on|now))[.!]",re.I)
CLAIMS_SELF_RELIANCE = re.compile(
    r"\bI (?:can (?:manage|handle (?:it|this)|take care of myself)|"
    r"could(?: have|[’']ve) (?:managed|handled (?:it|this))|"
    r"would(?: have|[’']ve) been (?:fine|all right|okay)|(?:didn[’']t|don[’']t) need (?:your )?help)\b",re.I)
RECOUNTS_COLLAPSE = re.compile(r'\bI (?:fainted|passed out|blacked out|lost consciousness)\b',re.I)
DIRECTED_INDEPENDENCE = re.compile(
    r"(?:^|(?<=[.!?]))\s*(?:you (?:just )?(?:do you|do your own thing|do what you need to do)|"
    r"(?:just )?(?:do your own thing|do what you need to do|look after yourself|focus on yourself)|"
    r"(?:just )?(?:let me (?:handle|deal with) (?:it|this)|leave (?:it|this) to me))"
    r"(?:, (?:all right|alright|okay))?[.!?]$",re.I)
ACCEPTS_DIRECTION = re.compile(
    r"(?:will do|I will|I(?:[’']ll| will) do that|I can do that|you got it|understood)[.!]",re.I)
RESUME_TOGETHER = re.compile(
    r'They (?:[^.!?\r\n]{1,65} and )?(?:went|headed|walked|moved|set off|carried on)\b[^.!?\r\n]*\.')

PROMPTS_REPETITION = re.compile(
    r"(?:come on, )?(?:say (?:the thing|it(?: again)?|what I said)|repeat (?:it|after me))[,!.]",re.I)
APPROVES_REPETITION = re.compile(
    r"(?:hell yeah|that's it|that’s it|now we[’']re talking|that[’']s more like it|there you go)[.!]",re.I)
AWAITS_RESPONSE = re.compile(
    r'(?P<actor>he|she) (?:(?:seemed to be|was) waiting|waited) for (?P<partner>him|her)\.[ \t]+'
    r'(?:(?:finally|reluctantly|after a pause),[ \t]+)?(?P<respondent>he|she) [^.!?\r\n]{1,85}\.$',re.I)
PARTNER_HESITATES = re.compile(
    r'(?P<actor>He|She) (?:(?:started|stopped|began) (?:to )?[a-z]+|hesitated|waited|paused|'
    r'shook (?:his|her) head)\b[^.!?\r\n]*\.'
    r'(?:[ \t]+[^.!?\r\n]{1,75}\.)?[ \t]+(?P=actor) (?:sighed|relented|looked back|gave in)\.')
ECHO_WORDS = re.compile(r"[^\W\d_]+(?:[’'-][^\W\d_]+)*")

DIRECTED_DISCLOSURE = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:told|said to) (?P<listener>him|her)\.[ \t]+',re.I)
QUESTIONS_KNOWLEDGE = re.compile(r'\b(?:guess(?:ing)?|know|see|tell|sure|certain|think|estimat\w*)\b',re.I)
POSSESSED_EXPERTISE = re.compile(r'\bMy [^,.!?]{1,80},',re.I)
CLAIMS_PERCEPTION = re.compile(
    r"\bI (?:can|could|will) (?:also )?(?:tell|see|sense|detect|measure|read|spot|make out) "
    r"(?P<topic>[^.!?]{3,100})[.!?]",re.I)
ASKS_DISCLOSURE = re.compile(
    r"(?:ooh, )?(?:do tell|tell me(?: more)?|what (?:can|do) you (?:see|tell|sense|make out))[.!?]",re.I)
HEARS_DISCLOSURE = re.compile(r'(?P<actor>He|She) (?:nodded|agreed|assented)\.')
NAMED_OBSERVER_MOVE = re.compile(
    rf'(?P<name>{REPORT_NAME}), [a-z]+ing (?P<object>him|her) (?:as|while) (?P<actor>he|she) '
    r'(?:ran|walked|went|moved|climbed|turned|stepped|stood)\b')

NAMED_POSSESSIVE_ACTION = re.compile(
    rf'(?:(?:Then|Finally|At last)[ \t]+)?(?P<name>{REPORT_NAME})[ \t]+'
    r'(?:[a-z]+[ \t]+){1,4}(?P<possessive>his|her)[ \t]+[^.!?\r\n]{1,100}\.')
MUTUAL_LOOK = re.compile(
    rf'(?P<actor>He|She) (?:looked|glanced|turned) (?:over |back )?(?:at|to|towards?) (?P<name>{REPORT_NAME})\.'
    rf'[ \t]+(?P<returned>{REPORT_NAME}) (?:looked|glanced) (?:right |straight )?back at (?P<target>him|her)\.')
NAMED_PUZZLED_LOOK = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:only |just )?(?:blinked|stared|frowned|looked blankly) at (?P<target>him|her)\.[ \t]+')
PUZZLED_REPLY = re.compile(r'(?:huh|what|pardon|what do you mean)\?',re.I)
DIFFICULTY_RESULT = re.compile(
    r'(?:that|this|it) (?:was|felt|seemed) (?:[a-z]+ ){0,3}(?P<degree>easy|simple|hard|difficult)\.',re.I)
DIFFICULTY_CONTRAST = {'easy':{'harder','more difficult'},'simple':{'harder','more difficult'},
                       'hard':{'easier','simpler'},'difficult':{'easier','simpler'}}
CONFIRMS_COMPARISON = re.compile(r'(?:yes|yeah|yep|right|exactly)[.!?]',re.I)
ACKNOWLEDGING_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:said|answered|replied|grunted|murmured|nodded)\.[ \t]+',re.I)
RECEIVES_CONFIRMATION = re.compile(r'(?:good|right|okay|fine|all right)[,.!]',re.I)

EXPECTS_A_RESULT = re.compile(
    r"(?:we(?:[’']ll| will) see|we(?:[’']ll| will) find out|I guess we(?:[’']ll| will) see|time will tell)[.!]",re.I)
MOVES_ON = re.compile(
    r'(?:^|(?<=[.!?])[ \t]+)(?:(?:So|Then|Finally) )?(?P<actor>he|she)\b[^.!?\r\n]{0,90}?'
    r'\b(?:moved|walked|went|turned|headed|stepped) (?:away|off|towards?|to)\b[^.!?\r\n]*\.',re.I)
CALLS_AFTER_PARTNER = re.compile(r'[ \t]+(?P<actor>he|she) (?:called|called out|shouted)(?: after (?:him|her))?\.[ \t]*')
QUESTIONS_DIFFICULTY = re.compile(
    r'\byou (?:really )?(?:want|prefer)(?: it| things?)? (?:to be )?(?:harder|easier|more difficult|simpler)\b',re.I)
RENEWS_ADDRESS = re.compile(
    r"\b(?:wrong with you|you know that|are you (?:serious|sure)|you (?:really|actually) (?:mean|want))\b",re.I)
EXPECTATION_CONFIRMED = re.compile(r"(?:I knew it|I thought so|that[’']s what I thought|I was right)[,.!]",re.I)
EXPANDS_EXPECTATION = re.compile(
    r"\bI (?:knew|was sure|expected|thought|had a (?:good |strong )?feeling)\b",re.I)
NAMED_INSPECTION = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:was )?(?:picking|sorting|sifting|looking|digging|rummaging) through '
    r'[^.!?\r\n]{1,120}\.[ \t]+'
    r'When (?P<actor>he|she) (?:inspected|examined|checked|looked at) (?:them|it),[ \t]+'
    r'(?P=actor) (?:saw|realized|realised|noticed|found)\b')
NAMED_UNDERSTANDING = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:knew|understood|realized|realised) what (?P<actor>he|she) meant[.!]')

NAMED_THOUGHTFUL_BITE = re.compile(
    rf'[ \t]+(?P<name>{REPORT_NAME}) (?:chewed|bit|nibbled)(?: on)? (?P<possessive>his|her) (?:lower )?lip\.[ \t]+')
RHETORICAL_REJOINDER = re.compile(
    r"\b(?:(?:doesn[’']t|isn[’']t|wouldn[’']t|wasn[’']t) (?:it|that)|don[’']t you think)\?$",re.I)
RECONSIDERS_ANSWER = re.compile(
    r"\bI (?:bet|think|reckon|suspect|suppose|doubt|imagine|figure)\b",re.I)
REACHES_INTO_CONTAINER = re.compile(
    r'(?P<actor>He|She) (?:reached(?: down)? into|rummaged (?:in|through)|groped in) '
    r'(?:the|a|his|her) (?:[a-z-]+ ){0,2}(?:bag|box|pocket|drawer|case|container|basket|chest)\.')
ANNOUNCES_CONTENTS = re.compile(
    r"(?:there(?:[’']s| is| are) [^.!?\r\n]{1,55} in here|I (?:found|can feel|feel) something)"
    r'[ \t]*(?:—|–|--|…|\.\.\.)',re.I)
TAKES_CONTENTS_OUT = re.compile(
    r'(?P<actor>He|She) (?:pulled|lifted|drew|took|fished|yanked|brought) [^.!?\r\n]{1,85} out\.')
NAMED_STARTLED_BEAT = re.compile(
    rf'[ \t]+(?P<name>{REPORT_NAME}) (?:blinked|flinched|frowned|froze|stared)\.[ \t]+')
NAMED_INFORMED_REACTION = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:looked|stared|glanced) at (?P<target>him|her)'
    r'(?: [a-z]+(?: [a-z]+)?)?\.[ \t]+')
AFFIRMS_KNOWLEDGE = re.compile(r'(?:of course|yes|obviously|certainly|everyone knows that)[,.!]',re.I)
ECHOED_SOURCE_TERM = re.compile(
    r"(?P<term>[A-Z][^\W_]*(?:[ \t]+[^\W_]+(?:[’'-][^\W_]+)*){0,4})\?")

UNSURE_REPLY = re.compile(r"(?:(?:I )?don[’']t know|(?:I[’']m )?not sure|no idea)[,.!]",re.I)
SHARED_INABILITY = re.compile(
    r"\b(?:neither of us (?:can|could|knows how to)|we (?:can[’']t|cannot|couldn[’']t))\b",re.I)
ASKS_CAPABILITY = re.compile(
    r"(?:(?:do )?you (?:know|have|use)|can you (?:use|read|operate|handle)|(?:are|were) you able to)"
    r" [^.!?]{2,100}\?",re.I)
CONSIDERS_TRADE = re.compile(
    r"\bI wonder\b[^.!?]{1,100}\b(?:sell|pay|buy|trade|offer|cost|fetch|be worth)\b",re.I)
DECLINES_SHARED_OFFER = re.compile(
    r'(?P<offerer>He|She) offered to [^.!?\r\n]{1,95}\b(?:split|share)\b[^.!?\r\n]{1,65},'
    r' but (?P<listener>he|she) shook (?P<possessive>his|her) head\.[ \t]*$')
REMEMBERS_MEMBERSHIP = re.compile(
    r"\bI(?:[’']m| am) (?:one of yours|part of (?:your|the) (?:team|group|faction|guild|crew)|with you now)\b",re.I)
REQUESTS_MEMBERSHIP = re.compile(
    r"\b(?:forgot to (?:request|ask|apply)|(?:let me|I(?:[’']ll| will)) (?:send|make|submit) (?:the|a|my) request)\b",re.I)
REMEMBERING_GESTURE = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:slapped|tapped|smacked) (?P<possessive>his|her) (?:head|forehead)\.[ \t]+',re.I)
MEMBERSHIP_REQUEST = re.compile(
    rf'(?P<name>{REPORT_NAME}) requests to join (?:the )?(?P<group>[^\W\d_][\w’ -]{{1,75}}?)'
    r'(?: \([A-Za-z0-9+-]+\))?')
ACCEPTS_REQUEST_PROMPT = re.compile(r'Accept\? \((?:Y/N|Yes/No)\)',re.I)
ACCEPTS_REQUEST_ACTION = re.compile(r'(?P<actor>He|She) (?:did|accepted(?: it)?|approved(?: it)?|confirmed(?: it)?)\.')
GROUP_STATUS = re.compile(r'(?:Faction|Group|Team|Guild|Crew|Membership):[ \t]+(?P<group>[^\r\n]+)',re.I)
PROFILE_FIELD = re.compile(r'(?:(?:Essence )?Level:?[ \t]+\d+|(?:Class|Rank|Status):[ \t]+[^.!?\r\n]+)',re.I)
CELEBRATES_JOINING = re.compile(r"(?:all right|alright|great|yes|I[’']m in|excellent)[.!]",re.I)
MEMBERSHIP_PICKUP = re.compile(
    r"\b(?:now you[’']re stuck with me|I(?:[’']m| am) in|we(?:[’']re| are) on the same (?:team|side)|"
    r"now we can work together|now I[’']m officially (?:in|one of you))\b",re.I)
JOINS_WITH_A_SMILE = re.compile(
    r'[ \t]+(?P<actor>he|she) (?:grinned|smiled)(?: (?:his|her) (?:[a-z]+ )?(?:grin|smile)| [a-z]+ly)?\.[ \t]+',re.I)

NAMED_APPROACH_TO_HELP = re.compile(
    rf'[ \t]+(?P<name>{REPORT_NAME}) (?:came over|walked over|stepped closer|approached|moved closer)\.[ \t]+')
FOCUSES_ON_AN_OBJECT = re.compile(
    r'(?P<actor>He|She) (?:(?:turned (?:his|her) (?:attention|sights|gaze) to)|looked (?:closely )?at|'
    r'focused on|took (?:another|a closer) look at) (?:the|a|an)\b')
INSPECTS_SAME_OBJECT = re.compile(
    r'(?P<actor>He|She) (?:scanned|examined|inspected|studied|checked|looked at) it\b')
ASKS_FOR_USE = re.compile(
    r'how (?:do I|do you|can I|can you|should I|am I supposed to) (?:use|apply|handle|operate) (?:it|this|that)\?',re.I)
NECESSARY_STEP = re.compile(r'\byou (?:have to|need to|must|should)\b',re.I)
REPEATS_NECESSARY_STEP = re.compile(
    r'you (?:have to|need to|must|should) (?P<step>[a-z]+)\b',re.I)
QUERIES_NECESSARY_STEP = re.compile(
    r'(?:so|then),? I (?:have to|need to|must|should)[ \t]*(?:…|\.\.\.|—)?[ \t]+'
    r'(?P<step>[a-z]+)(?: [a-z]+){0,3}\?',re.I)
CONFUSED_THOUGHT = re.compile(
    r'[ \t]+(?:What did (?:that|it) (?:even )?mean|How was (?:he|she) supposed to do that|'
    r'Was (?:he|she) missing something)\?')
MENTOR_NODS = re.compile(r'[ \t]+(?P<actor>He|She) (?:nodded|gave (?:him|her) a nod)\.')
CONSIDERS_INSTRUCTION = re.compile(r'(?:hm+|huh|right|okay|I see)[,.!]',re.I)
UNUSUAL_EXPRESSION = re.compile(
    r'(?P<actor>He|She) had (?:a|an) (?:odd|weird|strange|funny|puzzled|worried) look '
    r'on (?P<possessive>his|her) face\.')
ADMITS_RESTRAINT = re.compile(r"\bI(?:[’']m| am) trying(?: very hard)?[, ]*$",re.I)
RESTRAINS_SPEECH = re.compile(r'(?:not to|to avoid) (?:say(?:ing)?|mak(?:e|ing)|tell(?:ing)?)\b',re.I)

DIRECTED_SAID_TAG = re.compile(rf'[ \t]+(?P<actor>he|she) said to (?P<listener>{REPORT_NAME})\.[ \t]+',re.I)
NAMES_FIRST_SPEAKER = re.compile(rf'(?P<name>{REPORT_NAME}) spoke first\.')
REFERS_TO_OWN_WORDS = re.compile(r'(?P<actor>He|She) (?:spoke|forced out|said) the words\b')
CONTINUES_NAMED_SPEECH = re.compile(
    rf'[ \t]+(?:(?P<first>{REPORT_NAME}) continued|continued (?P<last>{REPORT_NAME}))[,.;][ \t]+')
PRESENTS_TERMS = re.compile(r'\b(?:I have|I bring|I can make|let me make) (?:an?|the) (?:offer|proposal)\b',re.I)
ACKNOWLEDGES_TERMS = re.compile(r'(?:I see|I understand|right|okay|yes)[,.!]',re.I)
FINISHES_PHRASE = re.compile(
    r'(?P<actor>He|She) (?:spat|forced|choked|ground|got) out (?:that|the) last (?:phrase|word|sentence)\.')
RECALLS_LISTENER_ASIDE = re.compile(
    rf'[ \t]+said (?P<name>{REPORT_NAME}), (?:blinking|frowning) (?:as if|as though|like) '
    r"(?P<actor>he|she)(?:[’']d| had)? (?:just )?(?:remembered|noticed|realized) "
    r'(?P<listener>he|she) was (?:still )?(?:there|present)\.[ \t]+')
ADDITIONAL_POINT = re.compile(
    r'(?:this (?:raises|brings up) (?:a|one) (?:final|last|additional|further) point|one (?:last|more) (?:thing|point))[.!]',re.I)
POINTS_AT_LISTENER = re.compile(rf'(?P<actor>He|She) pointed (?:straight |directly )?at {REPORT_NAME}\.[ \t]+')
DEFIES_OFFER = re.compile(r"(?:then )?I (?:refuse(?: (?:that|it|too))*|won[’']t accept(?: (?:that|it))?)[.!]",re.I)
NAMED_DISBELIEF = re.compile(
    rf'(?P<name>{REPORT_NAME}) (?:twitched|flinched|froze|stiffened)\.[ \t]+'
    r"(?P<actor>He|She) (?:stared|looked) in disbelief, (?:as if|as though) (?:he|she) couldn[’']t believe "
    rf'(?P<opponent>{REPORT_NAME}) had [^.!?\r\n]{{1,60}}\.[ \t]+')
CHALLENGES_REFUSAL = re.compile(r'(?:do you (?:understand|know|realize) what|how can you|you would dare)\b',re.I)


FORMAL_REPORT_REQUEST = re.compile(
    r"\b(?:begin|start|give|present|deliver|read|let['’]s hear)\s+(?:us\s+)?(?:your|the)\s+report\b",re.I)
REPORT_ADDRESSEE = re.compile(
    r'(?:(?:general|captain|commander|chief|colonel|lieutenant|director|minister|chair|inspector|sergeant) )?'
    r'(?P<name>[^,.!?;:]+),',re.I)
BRIEF_REPORT_APPROVAL = re.compile(
    r'(?:very good|good|excellent|well done|thank you|understood|indeed|quite right)[,.!]',re.I)
REPORT_ADDENDUM = re.compile(
    r"(?:ah|oh|right)?(?:[—–,-][ \t]*)?"
    r"(?:and (?:by (?:now|this time)|one more thing|we also|I should add)|also|I should (?:add|mention)|"
    r"one more thing)\b",re.I)
REPORT_PERSON = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
NAMED_REPORT_PAUSE = re.compile(
    rf'(?P<name>{REPORT_PERSON}) (?:trailed off|fell silent|stopped speaking|hesitated|paused|swallowed)\.')
NAMED_REPORT_RESTART = re.compile(
    rf'(?P<name>{REPORT_PERSON}) (?:started to (?:sweat|shake|tremble|fidget)|'
    r'swallowed|paused|hesitated|took (?:a|another) breath|looked (?:up|down|away))\.[ \t]+'
    r'(?:(?:But|Then|Still|Nevertheless),?[ \t]+)?(?P<actor>(?i:he|she)) '
    r'(?:said|added|continued|resumed|insisted)(?: [a-z]+ly)?,[ \t]*')
NAMED_REPORT_LEAD = re.compile(
    rf'[ \t]*(?P<name>{REPORT_PERSON}) (?:paused|hesitated|nodded|sighed|'
    r'took (?:a|another) breath|looked (?:up|down|away|back|over (?P<possessive>his|her) shoulder))'
    r'\.[ \t]*')
PHYSICAL_SPEECH_ONSET = re.compile(
    rf'(?:Then )?(?P<name>{REPORT_PERSON}) opened (?P<possessive>his|her) mouth\.[ \t]*')
DELIVERY_DESCRIPTION = re.compile(
    r'(?:Each|Every) word (?:came out|was spoken|was enunciated) [a-z ,]{6,95}\.[ \t]+'
    r'(?:Carefully enunciated(?:, with [a-z ]{4,50})?\.[ \t]+)?')
VOCAL_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she) (?P<verb>said|mused|murmured|whispered|shrieked|screamed|yelled|cried)'
    r'(?: [a-z]+ly)?[,.][ \t]*')
NAMED_ADVANCE = re.compile(
    rf'(?:Before (?:he|she) could (?:think|react|move)(?: [a-z]+){{0,4}} )?'
    rf'(?P<name>{REPORT_PERSON}) (?:came at (?:him|her) like (?:a|an) [a-z ]{{4,35}}'
    r'|came (?:roaring|shouting|screaming) out of [a-z ]{3,65}(?:, frothing at the mouth)?)\.[ \t]*')
ADVANCE_CRY = re.compile(r'(?P<actor>He|She) (?:screamed|yelled|shouted) with each (?:slash|strike|blow)[—–][ \t]*')
LOUD_TAGS = frozenset(('shrieked','screamed','yelled','cried'))
NAMED_SIZING_UP = re.compile(rf'(?P<name>{REPORT_PERSON}) (?:studied|eyed|sized up) (?P<listener>him|her)\.[ \t]*')
NAMED_RECIPROCAL_REPLY = re.compile(
    rf'(?P<name>{REPORT_PERSON}) (?:grunted|nodded|sighed|smiled|shrugged)\.[ \t]+'
    r'(?P=name) (?:could|would) say (?:much )?the same (?:of|about) (?:him|her)\.')
NAMED_EXPRESSION = re.compile(
    rf"(?P<name>{REPORT_PERSON})['’]s expression (?:turned|grew) [a-z]+\. "
    r'(?P<subject>He|She) felt [a-z ]{3,48}\.[ \t]*')
SAME_SPEAKER_CHUCKLE = re.compile(
    rf'(?:^|[.!?][ \t]+)(?:But )?(?P<name>{REPORT_PERSON}) (?:stared|looked|glanced) [a-z ]{{0,16}}'
    r'at (?P<possessive>his|her) (?:hands?|fingers?|face)(?:…|\.\.\.)[ \t]*'
    r'and then (?:he|she) (?:began|started) to (?:smile|laugh|chuckle)\.[ \t]+'
    r'(?P<subject>He|She) (?:began|started) (?:laughing|chuckling)\.[ \t]*$')
SAME_SPEAKER_ACCEPTANCE = re.compile(
    rf'[ \t]+said (?P<name>{REPORT_PERSON}) [a-z]+ly\.[ \t]+'
    r'(?:And )?(?P<subject>he|she) (?:walked|stepped) (?:back )?in(?:to)? the (?:ring|arena)'
    r'(?:, eyes [a-z]+ing)?\.[ \t]*')
ACCEPTS_CHALLENGE = re.compile(
    rf'{REPORT_PERSON}, I accept your (?:challenge|offer|invitation)[.!]')
LOCAL_VOCAL_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she) (?P<verb>said|breathed|croaked|explained|gasped)'
    r'(?: (?:at last|[a-z]+ly)|(?P<catching>, scrambling to catch up))?\.[ \t]*')
TURNING_TO_SOMEONE = re.compile(
    rf'(?P<name>{REPORT_PERSON}) (?:blinked|sighed|shrugged), (?:shrugged|sighed|smiled), and '
    rf'turned (?:back )?to (?P<listener>{REPORT_PERSON})\.[ \t]*')
VOICE_WITH_GRIN = re.compile(
    rf'(?P<name>{REPORT_PERSON}) shook (?P<possessive>his|her) head, (?:sighed|coughed)\.[ \t]+'
    r'A (?:wry|weak|faint) (?:grin|smile) came on (?P=possessive) (?:pale |tired )?face\.[ \t]*')
CONSIDERS_AND_NODS = re.compile(
    rf'(?P<name>{REPORT_PERSON}) (?:chewed|thought|mulled) it over\.[ \t]+'
    r'Then(?:, [a-z]+ly,)? (?P<subject>he|she) nodded[—–][ \t]*')
RECOGNIZES_THE_SITUATION = re.compile(
    rf'[A-Z][^.!?"“”\r\n]{{9,110}}\.[ \t]+(?:Even |Then )?(?P<name>{REPORT_PERSON}) '
    r'took a moment to (?:clock|place|recognize|understand) it[—–][ \t]*')
REACHES_FOR_THE_LISTENER = re.compile(
    rf'[A-Z][^.!?"“”\r\n]{{10,95}}\.[ \t]+(?P<receiver>He|She) was (?:just )?(?:running|reaching|leaning) '
    rf'[^.!?"“”\r\n]{{5,65}}\bwhen (?P<name>{REPORT_PERSON}) grabbed (?P<object>him|her) by '
    r'(?:the back of (?:the|his|her) shirt|the (?:arm|shoulder|sleeve))\.[ \t]*')
HEARS_THE_TRAILING_CALLER = re.compile(
    rf'(?P<receiver>He|She) kept (?:walking|moving); (?P<heard>he|she) heard (?P<name>{REPORT_PERSON}) '
    r'(?:wheeze|pant|gasp) behind (?P<object>him|her)\.[ \t]*')
CALLER_REQUEST = re.compile(r'(?:wait(?:, wait)?|hold on)!',re.I)
INTERCEPTS_WITH_WORDS = re.compile(r'(?:not so fast|hold on|wait|slow down|stop)[.!]',re.I)
INTERVIEW_INSTRUCTION = re.compile(r'(?:^|[.!?][ \t]+)(?:just |please )?answer\b',re.I)
OFFERS_MORE_HELP = re.compile(
    rf'{REPORT_PERSON} started struggling again, so (?P<name>{REPORT_PERSON}) '
    r'tried to (?:give a bit more|explain it again|explain a little more)[—–][ \t]*')
REFUSES_THE_SUGGESTION = re.compile(
    rf'[A-Z][^.!?"“”\r\n]{{10,105}}, but (?P<name>{REPORT_PERSON}) shook (?P<possessive>his|her) head\.[ \t]*')
ASSESSMENT_ASIDE = re.compile(
    rf'[ \t]*{REPORT_PERSON} sensed (?:his|her) (?:disappointment|surprise|unease)\.[ \t]+'
    rf'(?P<name>{REPORT_PERSON}) thought (?:it[’\x27]d|it would) be (?:higher|lower|better|worse)\.[ \t]*')
ATTACHED_PRONOUN_ACTIONS = (TURNING_TO_SOMEONE,VOICE_WITH_GRIN,CONSIDERS_AND_NODS,
                            RECOGNIZES_THE_SITUATION,REACHES_FOR_THE_LISTENER,HEARS_THE_TRAILING_CALLER,
                            OFFERS_MORE_HELP,REFUSES_THE_SUGGESTION,ASSESSMENT_ASIDE)


@dataclass(frozen=True)
class Paragraph:
    block: Block
    text: str
    quotes: tuple

    @property
    def parts(self):
        return tuple(row['parts'][0] for row in self.quotes)

    @property
    def before(self):
        return self.text[:self.parts[0]['start']]

    @property
    def after(self):
        return self.text[self.parts[-1]['end']:]

    def words(self, index=-1):
        part = self.parts[index]
        start = part['start'] + (not self.quotes[index].get('missing_opening'))
        return self.text[start:part['end']-1].strip()

    def tag(self):
        if len(self.parts)==1:
            return SPEECH_TAG.fullmatch(self.after)
        if len(self.parts)==2:
            first,second = self.parts
            return SPEECH_TAG.fullmatch(self.text,first['end'],second['start'])
        return None


def _inquiry(words, previous):
    first = re.match(r'([^.!?]+)\?',words.lstrip(' ….'))
    if first and INQUIRY.match(first[1]) and QUESTION_FOCUS.search(first[1]):
        return True
    return bool(ECHO_QUESTION.fullmatch(words)
                and re.search(r'(?<!\w)'+re.escape(words[:-1])+r'(?!\w)',previous,re.I))


def _kind(row, previous_kind, previous, prior_question, actor, partner):
    words = row.words()
    tag = row.tag()
    if row.before.strip():
        if (previous_kind=='opening' and len(row.quotes)==1
                and (lead:=VIEWPOINT_LEAD.search(row.before)) and lead['actor'].casefold()==partner
                and not NEW_PARTICIPANT.search(row.before) and not row.after.strip()
                and _inquiry(words,previous)):
            return 'question'
        if (previous_kind=='answer' and len(row.quotes)==1 and SILENCE.fullmatch(words)
                and not row.after.strip() and not NEW_PARTICIPANT.search(row.before)
                and any(m[1].casefold()==partner for m in SILENT_REACTION.finditer(row.before))
                and not any(m[1].casefold()==actor for m in SILENT_REACTION.finditer(row.before))):
            return 'silence'
        if (previous_kind=='invitation' and len(row.quotes)==1 and not row.after.strip()
                and (reaction:=REACTION_PREFIX.fullmatch(row.before)) and reaction['actor'].casefold()==partner
                and REACTION_QUESTION.fullmatch(words.strip(' ….'))):
            return 'question'
        return None
    if len(row.quotes)>1 and not tag:
        return None
    tagged = tag['actor'].casefold() if tag else None
    tail = row.after
    if tail.strip() and not (tag and len(row.quotes)==1):
        cutoff = CUTOFF_REACTION.match(tail)
        if not (cutoff and cutoff['actor'].casefold()==actor and words.endswith(('—','–','--'))):
            return None
    if previous_kind in ('opening','answer','confirmation') and tagged in (None,partner) and _inquiry(words,previous):
        return 'question'
    if previous_kind=='question' and tagged in (None,actor):
        if CONFIRMATION.fullmatch(words) and tagged==actor:
            return 'confirmation'
        if (len(row.quotes)==1 and (FIRST_PERSON.search(words) and not INQUIRY.match(words)
                                  or COMPARISON.search(prior_question) and COMPARATIVE_ANSWER.match(words))):
            return 'answer'
    if previous_kind=='silence' and not tagged and len(row.quotes)==1:
        topics = {match[1].casefold() for match in POSSESSED_TOPIC.finditer(previous)}
        if any(match[1].casefold() in topics for match in POSSESSED_TOPIC.finditer(words)):
            return 'answer'
    if previous_kind=='answer' and len(row.quotes)==2 and tagged==actor and DEMONSTRATIVE_INVITATION.match(words):
        return 'invitation'
    return None


def _body_source(block, manual):
    text = visible_source(block)
    part = {'block':block.id,'start':0,'end':len(text)}
    if block.role=='body' and not block.issue and not protected_ownership(block,part) and not (manual and manual.get(block.id)):
        return text


def _source_paragraph(group, scene, blocks, order, manual):
    if any(len(q['parts'])!=1 or q['scene']!=scene or q['continued']
           or any(q.get(k) for k in ('narrative_use','spoken_form','shared_dialogue','first_person_report'))
           for q in group):
        return None
    block = blocks[order[group[0]['parts'][0]['block']]]
    if text:=_body_source(block,manual):
        return Paragraph(block,text,group)


def _paragraph_proof(paragraphs):
    return [{'block':row.block.id,'start':0,'end':len(row.text),
             'visible_sha256':digest(row.text.encode())} for row in paragraphs]


def _uninterrupted_proof(blocks, manual, *, dialogue_parts=None):
    context = [(block,_body_source(block,manual)) for block in blocks]
    for block, text in context:
        if text is None:
            return None
        prose = text if dialogue_parts is None else narrative(text,dialogue_parts.get(block.id,()),0,len(text))
        if ENTRY.search(prose) or VISIT_BREAK.search(prose):
            return None
    return _paragraph_proof(Paragraph(block,text,()) for block,text in context)


def witnessed_commissioned_report_resumption(groups, roles, blocks, order, speaker, *, manual=None):
    """Continue a named person’s report after the chair briefly acknowledges it."""
    from .dialogue_context import narration_index

    for call,initial,approval,supplement,closing in zip(groups,groups[1:],groups[2:],groups[3:],groups[4:]):
        if len(call)!=2 or not 1<=len(initial)<=3 or tuple(map(len,(approval,supplement,closing)))!=(1,1,1):
            continue
        chair,reporter = speaker(call[0]),speaker(initial[0])
        if (not chair or not reporter or chair==reporter or speaker(closing[0])!=chair
                or any(row.get('basis')!='explicit_reporting_clause' for row in (call[0],initial[0],closing[0]))
                or call[-1].get('speaker')!=chair or any(q.get('speaker')!=reporter for q in initial)
                or speaker(approval[0]) not in (None,chair) or speaker(supplement[0]) is not None
                or reporter in supplement[0].get('excluded_speakers',())):
            continue
        scene = initial[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual)
                for group in (call,initial,approval,supplement,closing)]
        if any(row is None for row in rows):
            continue
        request,report,praise,addition,conclusion = rows
        a,b,c,d,e = (order[row.block.id] for row in rows)
        if (b-a not in (1,2) or (c,d,e)!=(b+1,b+2,b+3)
                or any(row.before.strip() for row in rows) or any(row.after.strip() for row in rows[:-1])):
            continue
        addressee = REPORT_ADDRESSEE.fullmatch(request.words(0))
        if (not addressee or not FORMAL_REPORT_REQUEST.search(request.words())
                or not BRIEF_REPORT_APPROVAL.fullmatch(praise.words())
                or not BRIEF_REPORT_APPROVAL.fullmatch(conclusion.words())
                or not REPORT_ADDENDUM.match(addition.words())):
            continue
        names = named_roles(roles,scene)
        if (addressed_owners(request.words(0).rstrip(','),names) or addressed_owners(addressee['name'],names))!={reporter}:
            continue
        if b==a+2:
            transition = _body_source(blocks[a+1],manual)
            if (not transition or not any(start==0 and owner==reporter
                                          for start,_,owner in narration_index(transition,(),names))):
                continue
        topic = {word.removesuffix('s') for n in range(len(initial)) for word in
                 ECHO_WORDS.findall(report.words(n).casefold()) if len(word)>=6}
        added = {word.removesuffix('s') for word in ECHO_WORDS.findall(addition.words().casefold()) if len(word)>=6}
        if topic.isdisjoint(added):
            continue
        if proof:=_uninterrupted_proof(blocks[a:e+1],manual):
            yield [(supplement[0],reporter)],proof


def witnessed_named_report_after_pause(groups, roles, blocks, order, speaker, *, manual=None):
    """Resume a source-identified speaker after their named pause and a matching pronoun tag."""
    for opening,next_turn in pairwise(groups):
        if len(opening) not in (1,2) or len(next_turn)!=1:
            continue
        origin = opening[0]
        resumed = next_turn[0]
        who = speaker(origin)
        if (not who or origin.get('basis')!='explicit_reporting_clause' or any(speaker(q)!=who for q in opening)
                or speaker(resumed) is not None or who in resumed.get('excluded_speakers',())):
            continue
        scene = origin['scene']
        first = _source_paragraph(opening,scene,blocks,order,manual)
        second = _source_paragraph(next_turn,scene,blocks,order,manual)
        if first is None or second is None:
            continue
        a,b = (order[row.block.id] for row in (first,second))
        if b-a not in (1,2) or second.after.strip():
            continue
        tag = first.tag()
        restart = NAMED_REPORT_RESTART.fullmatch(second.before)
        if not tag or not restart or tag['actor'].casefold()!=restart['actor'].casefold():
            continue
        names = named_roles(roles,scene)
        if addressed_owners(restart['name'],names)!={who}:
            continue
        if b==a+2:
            transition = _body_source(blocks[a+1],manual)
            pause = NAMED_REPORT_PAUSE.match(transition) if transition else None
            if not pause or addressed_owners(pause['name'],names)!={who}:
                continue
        if proof:=_uninterrupted_proof(blocks[a:b+1],manual):
            yield [(resumed,who)],proof


def witnessed_local_reporting_subjects(sequence, reports):
    """Bind a pronoun speech tag to the only named actor in its opening beat."""
    for group in sequence.turns.values():
        if len(group) not in (1,2):
            continue
        first = group[0]
        owner = first.get('speaker')
        if not owner or first.get('basis')!='contextual_speaker':
            continue
        observed = reports.get(first['id'])
        if not observed:
            continue
        row = _source_paragraph(tuple(group),first['scene'],sequence.blocks,sequence.order,sequence.manual)
        if (not row or len(group)==2 and row.after.strip() or any(q.get('mixed_delimiters') for q in group)
                or not (lead:=NAMED_REPORT_LEAD.fullmatch(row.before)) or not (tag:=row.tag())):
            continue
        pronoun = tag['actor'].casefold()
        names = named_roles(sequence.roles,first['scene'])
        if (observed['actor'].casefold()!=pronoun or lead['possessive'] not in (None,POSSESSIVE[pronoun])
                or addressed_owners(lead['name'],names)!={owner}
                or not compatible(sequence.roles[owner],pronoun) or vocative(row.words(0),names)==owner):
            continue
        yield [(first,owner)],_paragraph_proof((row,)),()


def witnessed_vocal_actions(sequence,reports):
    """Keep attached speech with the named actor who physically starts the turn."""
    for index,group in sequence.turns.items():
        if len(group) not in (1,2):
            continue
        scene = group[0]['scene']
        row = sequence.row(index,scene,len(group))
        if not row or any(q.get('mixed_delimiters') or q.get('missing_opening') for q in group):
            continue
        first = row.parts[0]
        report_end = row.parts[1]['start'] if len(group)==2 else len(row.text)
        tag = VOCAL_TAG.match(row.text,first['end'],report_end)
        previous = sequence.text(index-1) if index else None
        if index and sequence.scenes.get(sequence.blocks[index-1].id)!=scene:
            previous = None
        lead, pronoun, preceding = None, tag['actor'] if tag else None, False
        reciprocal = None
        selected = list(group)
        if (advance:=NAMED_ADVANCE.match(row.before)):
            cue = ADVANCE_CRY.fullmatch(row.before,advance.end())
            if (row.words(0).isupper() and row.words(0).endswith('!') and len(group)==1
                    and (cue and not row.after.strip()
                         or tag and tag['verb'] in LOUD_TAGS and tag.end()==report_end
                         and advance.end()==len(row.before))):
                lead = advance
                pronoun = cue['actor'].casefold() if cue else pronoun
        elif (tag and tag.end()==report_end and len(group)==2 and not row.after.strip()
              and (SECOND_PERSON.search(row.words()) or FIRST_PERSON.search(row.words()))):
            if size_up:=NAMED_SIZING_UP.fullmatch(row.before):
                if index+1<len(sequence.blocks):
                    following = sequence.blocks[index+1]
                    if (sequence.scenes[following.id]==scene and not sequence.positions[following.id]
                            and (response:=sequence.text(index+1))
                            and (reciprocal:=NAMED_RECIPROCAL_REPLY.match(response))):
                        lead = size_up
            elif ((expression:=NAMED_EXPRESSION.fullmatch(row.before)) and tag['verb']=='mused'
                  and expression['subject'].casefold()==pronoun):
                lead = expression
            elif previous and not row.before.strip():
                chuckle = SAME_SPEAKER_CHUCKLE.search(previous)
                if (chuckle and tag['verb'] in ('said','murmured','whispered')
                        and chuckle['subject'].casefold()==pronoun
                        and chuckle['possessive']==POSSESSIVE[pronoun]):
                    lead, preceding = chuckle, True
        elif (tag and previous and len(group)==2 and not row.before.strip() and not row.after.strip()
              and tag['verb']=='said' and DELIVERY_DESCRIPTION.fullmatch(row.text,tag.end(),report_end)
              and (mouth:=PHYSICAL_SPEECH_ONSET.fullmatch(previous))
              and mouth['possessive']==POSSESSIVE[pronoun]):
            lead, preceding = mouth, True
        elif (len(group)==2 and not row.before.strip() and not row.after.strip()
              and ACCEPTS_CHALLENGE.fullmatch(row.words())
              and (acceptance:=SAME_SPEAKER_ACCEPTANCE.fullmatch(row.text,first['end'],report_end))):
            lead, pronoun, selected = acceptance, acceptance['subject'], [group[1]]
        if not lead or not pronoun:
            continue
        names = sequence.names(scene)
        owners = addressed_owners(lead['name'],names)
        if len(owners)!=1:
            continue
        owner, = owners
        if (not compatible(sequence.roles[owner],pronoun)
                or lead.re is SAME_SPEAKER_ACCEPTANCE and group[0]['speaker']!=owner
                or any(vocative(row.words(i),names)==owner for i in range(len(group)))
                or any((observed:=reports.get(q['id'])) and observed['actor'].casefold()!=pronoun
                       for q in selected)):
            continue
        proof = ([Paragraph(sequence.blocks[index-1],previous,())] if preceding else [])+[row]
        if reciprocal:
            listeners = addressed_owners(reciprocal['name'],names)
            if len(listeners)!=1 or owner in listeners:
                continue
            proof.append(Paragraph(following,response,()))
        yield [(q,owner) for q in selected],_paragraph_proof(proof),()


def witnessed_attached_pronoun_actions(sequence,reports):
    """Retain a pronoun report and its continuation after a single identified action."""
    for index,group in sequence.turns.items():
        if len(group)<2:
            continue
        scene = group[0]['scene']
        row = sequence.row(index,scene,len(group))
        if not row or row.after.strip() or any(q.get('mixed_delimiters') or q.get('missing_opening') for q in group):
            continue
        first,last = row.parts[-2:]
        tag = LOCAL_VOCAL_TAG.fullmatch(row.text,first['end'],last['start'])
        if not tag:
            continue
        opening = 0 if len(group)==2 else row.parts[-3]['end']
        lead = next((hit for pattern in ATTACHED_PRONOUN_ACTIONS
                     if (hit:=pattern.fullmatch(row.text,opening,first['start']))),None)
        if not lead:
            continue
        words = row.words()
        if not (FIRST_PERSON.search(words) or SECOND_PERSON.search(words)
                or lead.re is REACHES_FOR_THE_LISTENER and tag['verb']=='said' and INTERCEPTS_WITH_WORDS.fullmatch(words)
                or lead.re is RECOGNIZES_THE_SITUATION and tag['verb']=='explained' and INTERVIEW_INSTRUCTION.search(words)):
            continue
        pronoun = tag['actor']
        cue = lead.groupdict()
        if (cue.get('possessive',POSSESSIVE[pronoun])!=POSSESSIVE[pronoun]
                or cue.get('subject',pronoun)!=pronoun):
            continue
        if receiver := cue.get('receiver'):
            receiver = receiver.casefold()
            object_pronoun = 'him' if receiver == 'he' else 'her'
            if cue['object'] != object_pronoun or cue.get('heard', receiver) != receiver:
                continue
        names = sequence.names(scene)
        owners = addressed_owners(lead['name'],names)
        if len(owners)!=1:
            continue
        owner, = owners
        if (not compatible(sequence.roles[owner],pronoun)
                or cue.get('listener') and addressed_owners(cue['listener'],names)&owners
                or tag['catching'] and lead.re is not HEARS_THE_TRAILING_CALLER
                or lead.re is HEARS_THE_TRAILING_CALLER and (
                    not tag['catching'] or tag['verb']!='gasped' or not CALLER_REQUEST.fullmatch(row.words(-2)))
                or lead.re is ASSESSMENT_ASIDE and not any(
                    q['speaker']==owner and q.get('basis')=='explicit_reporting_clause' for q in group[:-2])
                or any(vocative(row.words(i),names)==owner for i in (-2,-1))):
            continue
        if any((observed:=reports.get(q['id'])) and observed['actor'].casefold()!=pronoun for q in group[-2:]):
            continue
        yield [(q,owner) for q in group[-2:]],_paragraph_proof((row,)),()


def witnessed_acknowledged_warnings(sequence, reports):
    """Resolve a reported outcry when the warned character has just answered by name."""
    for pos, group in sequence.turns.items():
        if len(group) != 2:
            continue
        first, second = group
        scene = first['scene']
        warning = sequence.row(pos-2, scene, 1)
        answer = sequence.row(pos-1, scene, 1)
        turn = sequence.row(pos, scene, 2)
        if not (warning and answer and turn) or turn.before.strip() or turn.after.strip():
            continue
        if any(q.get('mixed_delimiters') or q.get('missing_opening') for row in (warning,answer,turn) for q in row.quotes):
            continue
        caller = warning.quotes[0]['speaker']
        if not caller or warning.quotes[0].get('basis') != 'explicit_reporting_clause':
            continue
        warned = reports.get(warning.quotes[0]['id'])
        spoken = reports.get(first['id'])
        if not warned or warned['verb'] not in ('warned','cautioned') or not spoken or second['id'] in reports:
            continue
        first_span,second_span = turn.parts
        tag = VOCAL_TAG.fullmatch(turn.text,first_span['end'],second_span['start'])
        nod = NAMED_REPORT_LEAD.fullmatch(answer.after)
        if (not tag or tag['verb'] not in LOUD_TAGS or spoken['actor'].casefold() != tag['actor']
                or not turn.words(0).endswith('!') or not nod or answer.before.strip()
                or not re.fullmatch(r'(?:un+|mm+|mhm|yes|right|okay|got it|understood)[.!]',answer.words(),re.I)):
            continue
        names = sequence.names(scene)
        warned_roles = addressed_owners(warning.words().rstrip(',.!?'), names)
        if len(warned_roles) != 1 or warned_roles != addressed_owners(nod['name'],names):
            continue
        owner, = warned_roles
        if owner == caller or not compatible(sequence.roles[owner],tag['actor']):
            continue
        if proof := sequence.proof(pos-2,pos,scene,{caller,owner}):
            yield [(first,owner)],proof,()


def witnessed_conditions(groups, roles, blocks, order, speaker, *, manual=None):
    """Keep an invitation's conditions with the inviter through a glance at the listener."""
    for invitation,question,conditions,reply in zip(groups,groups[1:],groups[2:],groups[3:]):
        if len(invitation) not in (1,2) or tuple(map(len,(question,conditions,reply)))!=(1,3,1):
            continue
        inviter,listener = speaker(invitation[-1]),speaker(question[0])
        if not inviter or not listener or inviter==listener:
            continue
        scene = invitation[-1]['scene']
        indexes = [order[group[0]['parts'][0]['block']] for group in (invitation,question,conditions,reply)]
        if indexes!=list(range(indexes[0],indexes[0]+4)):
            continue
        paragraphs = [_source_paragraph(group,scene,blocks,order,manual)
                      for group in (invitation,question,conditions,reply)]
        if any(row is None for row in paragraphs):
            continue
        offer,query,restrictions,answer = paragraphs
        if (not (offer_tag:=offer.tag()) or not DEMONSTRATIVE_INVITATION.match(offer.words())
                or offer.before.strip() or len(invitation)==2 and offer.after.strip()
                or not (reaction:=REACTION_PREFIX.fullmatch(query.before))
                or query.after.strip() or not REACTION_QUESTION.fullmatch(query.words().lstrip(' .…'))
                or not (answer_tag:=answer.tag()) or not COMMITMENT.match(answer.words())
                or answer.before.strip() or restrictions.before.strip() or restrictions.after.strip()):
            continue
        actor,partner = offer_tag['actor'].casefold(),reaction['actor'].casefold()
        if (actor==partner or answer_tag['actor'].casefold()!=partner
                or not (compatible(roles[inviter],actor) and compatible(roles[listener],partner))):
            continue
        first,middle,last = restrictions.parts
        tag = ADVERBIAL_PRONOUN_REPORT.fullmatch(restrictions.text,first['end'],middle['start'])
        glance = DIRECTED_WATCH_ASIDE.fullmatch(restrictions.text,middle['end'],last['start'])
        if (not tag or tag['report_actor'].casefold()!=actor or not glance or glance['watcher'].casefold()!=actor
                or glance['watched']!=('his' if partner=='he' else 'her')
                or not CALL_TO_WAIT.fullmatch(restrictions.words(0)) or not RESTRICTION.search(restrictions.words(1))
                or not CONDITIONAL_WARNING.match(restrictions.words()) or not SECOND_PERSON.search(restrictions.words())
                or not FIRST_PERSON.search(restrictions.words())):
            continue
        names = named_roles(roles,scene)
        if (any(speaker(q) not in (None,inviter) or inviter in q.get('excluded_speakers',())
                for q in (*invitation,*conditions))
                or speaker(reply[0]) not in (None,listener)
                or any(vocative(restrictions.words(i),names) not in (None,listener) for i in range(3))):
            continue
        yield [(q,inviter) for q in conditions if speaker(q) is None],_paragraph_proof(paragraphs)


def witnessed_action_exchange(groups, roles, blocks, order, speaker, *, manual=None):
    """Follow a reciprocal instruction and its immediate outcry using printed subjects."""
    for i in range(2,len(groups)-1):
        opening,question,answer = groups[i-1:i+2]
        if tuple(map(len,(opening,question,answer)))!=(1,2,2) or not (requester:=speaker(opening[0])):
            continue
        scene = opening[0]['scene']
        paragraphs = [_source_paragraph(group,scene,blocks,order,manual) for group in (opening,question,answer)]
        if any(not row for row in paragraphs):
            continue
        request,response,insistence = paragraphs
        a,b,c = [order[row.block.id] for row in paragraphs]
        if not (a<b-1 and c==b+1 and (request_tag:=request.tag()) and CONTACT_REQUEST.fullmatch(request.words())
                and (response_tag:=response.tag()) and (answer_tag:=insistence.tag())
                and not any(row.before.strip() or row.after.strip() for row in (response,insistence))
                and response.words(0).endswith('?') and SECOND_PERSON.search(response.words(0))
                and AVOID_CONTACT.fullmatch(response.words()) and PROTEST.fullmatch(insistence.words(0))
                and INTERRUPTED_REQUEST.fullmatch(insistence.words())):
            continue
        actor,partner = request_tag['actor'].casefold(),response_tag['actor'].casefold()
        if actor not in POSSESSIVE or partner not in POSSESSIVE or actor==partner or answer_tag['actor'].casefold()!=actor:
            continue
        action = _body_source(blocks[b-1],manual)
        if not (action and (halt:=HALTED_ACTION.match(action)) and halt['actor'].casefold()==partner
                and halt['possessive']==POSSESSIVE[partner] and halt['target']==POSSESSIVE[actor]):
            continue
        # The other role must have its own accepted speech and an exact conflicting pronoun tag nearby.
        anchor = None
        for group in reversed(groups[max(0,i-5):i-1]):
            if len(group)!=1 or not (candidate:=speaker(group[0])) or candidate==requester:
                continue
            witness = _source_paragraph(group,scene,blocks,order,manual)
            if witness and (tag:=witness.tag()) and tag['actor'].casefold()==partner:
                anchor,respondent = witness,candidate
                break
        if not anchor:
            continue
        names = named_roles(roles,scene)
        resolved = [(q,respondent) for q in question]+[(q,requester) for q in answer]
        if (not compatible(roles[requester],actor) or not compatible(roles[respondent],partner)
                or any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',())
                       for q,owner in resolved)
                or any(vocative(row.words(j),names) not in (None,listener)
                       for row,listener in ((response,requester),(insistence,respondent)) for j in range(2))):
            continue
        origin = order[anchor.block.id]
        context = [(block,_body_source(block,manual)) for block in blocks[origin:c+1]]
        if (any(text is None or NEW_PARTICIPANT.search(text) for _,text in context)
                or any(row['scene']!=scene or speaker(row) not in (None,requester,respondent)
                       for group in groups[max(0,i-5):i-1] for row in group
                       if origin<order[row['parts'][0]['block']]<a)):
            continue
        proof = _paragraph_proof(Paragraph(block,text,()) for block,text in context)
        yield [(q,owner) for q,owner in resolved if speaker(q) is None],proof

        if i+2>=len(groups) or len(groups[i+2])!=1:
            continue
        outcry = _source_paragraph(groups[i+2],scene,blocks,order,manual)
        if not outcry or order[outcry.block.id]!=c+2 or outcry.before.strip() or not outcry.words().endswith('!'):
            continue
        action = _body_source(blocks[c+1],manual)
        report = OUTCRY_AND_RECOIL.match(outcry.after)
        quote, = outcry.quotes
        if (action and (impact:=IMPACT.match(action)) and impact['actor'].casefold()==partner
                and SUBJECT[impact['target']]==actor and report and report['actor']==actor
                and report['possessive']==POSSESSIVE[actor] and speaker(quote) is None
                and requester not in quote.get('excluded_speakers',())):
            yield [(quote,requester)],proof+_paragraph_proof((Paragraph(blocks[c+1],action,()),outcry))


def witnessed_named_resumption(groups, roles, blocks, order, speaker, *, manual=None):
    """Carry a named speaker through their own repeated physical reaction and resumed speech."""
    for quotes in groups:
        if len(quotes)!=3 or not (owner:=speaker(quotes[0])) or quotes[0].get('basis')!='explicit_reporting_clause':
            continue
        scene = quotes[0]['scene']
        row = _source_paragraph(quotes,scene,blocks,order,manual)
        if not row or row.before.strip() or row.after.strip():
            continue
        named,first,last = row.parts
        named_tag = NAMED_TAG.match(row.text,named['end'],first['start'])
        resumed = SPEECH_TAG.fullmatch(row.text,first['end'],last['start'])
        if not named_tag or not resumed or not FIRST_PERSON.search(row.words()):
            continue
        reaction = SUSTAINED_REACTION.fullmatch(row.text,named_tag.end(),first['start'])
        names = named_roles(roles,scene)
        actor = resumed['actor'].casefold()
        if (actor not in POSSESSIVE or not reaction or reaction['subject'].casefold()!=actor
                or {m[1].casefold() for m in BODY_POSSESSOR.finditer(reaction[0])}!={POSSESSIVE[actor]}
                or addressed_owners(named_tag['name'],names)!={owner} or not compatible(roles[owner],actor)
                or any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',()) for q in quotes[1:])):
            continue
        yield [(q,owner) for q in quotes[1:] if speaker(q) is None],_paragraph_proof((row,))


def _attached_pronoun(row):
    names = set()
    for q in row.quotes:
        for part in q.get('reporting_parts',()):
            if part['block']!=row.block.id:
                return None
            tag = SPEECH_TAG.fullmatch(' '+row.text[part['start']:part['end']].strip())
            if not tag:
                return None
            names.add(tag['actor'].casefold())
    if len(names)==1:
        return names.pop()


def witnessed_renewed_offer(groups, roles, blocks, order, speaker, *, manual=None):
    """Link a renewed offer and its refusal through written actions and two known voices."""
    for i,group in enumerate(groups):
        if len(group)!=3 or not (proposer:=speaker(group[-1])):
            continue
        scene = group[-1]['scene']
        opening = _source_paragraph(group,scene,blocks,order,manual)
        if not opening or opening.before.strip() or opening.after.strip():
            continue
        first,middle,last = opening.parts
        tag = SPEECH_TAG.fullmatch(opening.text,first['end'],middle['start'])
        reaction = REASSURING_REACTION.fullmatch(opening.text,middle['end'],last['start'])
        if (not tag or not reaction or not REASSURING_OPENER.fullmatch(opening.words(0))
                or not REASSURANCE.fullmatch(opening.words(1)) or not RENEWED_OFFER.match(opening.words())
                or any(speaker(q) not in (None,proposer) or proposer in q.get('excluded_speakers',()) for q in group[:2])):
            continue
        actor,partner = tag['actor'].casefold(),SUBJECT[reaction['target']]
        if actor==partner or actor!=reaction['actor'].casefold() or not compatible(roles[proposer],actor):
            continue
        a = order[opening.block.id]
        yield [(q,proposer) for q in group[:2] if speaker(q) is None],_paragraph_proof((opening,))

        if i+2>=len(groups) or len(groups[i+1])!=2:
            continue
        refusal = _source_paragraph(groups[i+1],scene,blocks,order,manual)
        if (not refusal or order[refusal.block.id]!=a+1 or refusal.before.strip() or refusal.after.strip()
                or not (reply_tag:=refusal.tag()) or reply_tag['actor'].casefold()!=partner
                or refusal.words(0).casefold() not in ('no,','no.','no!') or not REFUSES_TO_CONTINUE.fullmatch(refusal.words())):
            continue
        j = i+2
        retry = _source_paragraph(groups[j],scene,blocks,order,manual)
        if (retry and len(retry.quotes)==1 and not retry.before.strip() and not retry.after.strip()
                and order[retry.block.id]==a+2 and SHORT_PROTEST.fullmatch(retry.words())
                and speaker(retry.quotes[0]) in (None,proposer) and j+1<len(groups)):
            j += 1
            retry = _source_paragraph(groups[j],scene,blocks,order,manual)
        if (not retry or len(retry.quotes)!=1 or order[retry.block.id]!=a+j-i or retry.after.strip()
                or not (departure:=DEPARTING_PARTNER.match(retry.before)) or departure['actor'].casefold()!=partner
                or not (look:=ADDRESSEE_LOOK.search(retry.before)) or look['actor'].casefold()!=actor
                or SUBJECT[look['target']]!=partner or not RETRY.fullmatch(retry.words())):
            continue
        if speaker(retry.quotes[0]) not in (None,proposer) or proposer in retry.quotes[0].get('excluded_speakers',()):
            continue
        for k in range(j+1,len(groups)):
            follow = _source_paragraph(groups[k],scene,blocks,order,manual)
            if not follow or order[follow.block.id]>order[retry.block.id]+8:
                break
            actors = [speaker(q) for q in follow.quotes]
            established = set(actors)-{None}
            if established=={proposer}:
                if None in actors and _attached_pronoun(follow)!=actor:
                    break
                continue
            if len(established)!=1 or _attached_pronoun(follow)!=partner:
                break
            listener, = established
            names = named_roles(roles,scene)
            if (not compatible(roles[listener],partner)
                    or any(speaker(q) not in (None,listener) or listener in q.get('excluded_speakers',())
                           or vocative(refusal.words(j),names) not in (None,proposer)
                           for j,q in enumerate(refusal.quotes))
                    or vocative(retry.words(),names) not in (None,listener)):
                break
            context = [(block,_body_source(block,manual)) for block in blocks[a:order[follow.block.id]+1]]
            if any(text is None or NEW_PARTICIPANT.search(text) for _,text in context):
                break
            proof = _paragraph_proof(Paragraph(block,text,()) for block,text in context)
            assignments = [(q,listener) for q in refusal.quotes if speaker(q) is None]
            assignments.extend((q,proposer) for q in retry.quotes if speaker(q) is None)
            yield assignments,proof
            break


def witnessed_rephrased_request(groups, roles, blocks, order, speaker, *, manual=None):
    """Assign a paired exchange when a demand is explicitly clarified and repeated."""
    for i in range(2,len(groups)-3):
        before,other,urging,demand,response,agreement = groups[i-2:i+4]
        if tuple(map(len,(urging,demand,response,agreement)))!=(2,1,1,2):
            continue
        actors = [{owner for q in group if (owner:=speaker(q))} for group in (before,other)]
        if any(len(owners)!=1 for owners in actors) or actors[0]==actors[1]:
            continue
        proposer,listener = (next(iter(owners)) for owners in actors)
        scene = urging[0]['scene']
        runs = (before,other,urging,demand,response,agreement)
        indexes = [order[group[0]['parts'][0]['block']] for group in runs]
        first,previous,start,ask,reply,last = indexes
        if not 0<previous-first<=8 or (start,ask,reply,last)!=(previous+1,previous+3,previous+4,previous+5):
            continue
        paragraphs = [_source_paragraph(group,scene,blocks,order,manual) for group in runs]
        if any(row is None for row in paragraphs):
            continue
        lead,partner,urge,request,answer,confirmation = paragraphs
        actor,other_actor = _attached_pronoun(lead),_attached_pronoun(partner)
        if (actor not in POSSESSIVE or other_actor not in POSSESSIVE or actor==other_actor
                or not compatible(roles[proposer],actor) or not compatible(roles[listener],other_actor)):
            continue
        rows = (urge,request,answer,confirmation)
        if (any(row.after.strip() for row in rows) or request.before.strip()
                or not (start_tag:=urge.tag()) or start_tag['actor'].casefold()!=actor
                or not (end_tag:=confirmation.tag()) or end_tag['actor'].casefold()!=actor
                or not (attempt:=REPEATED_ATTEMPT.match(urge.before)) or attempt['actor'].casefold()!=other_actor
                or not (reaction:=REPLY_REACTION.fullmatch(answer.before)) or reaction['actor'].casefold()!=other_actor
                or not CONTINUE_URGE.fullmatch(urge.words(0)) or not urge.words().endswith('?')
                or not SECOND_PERSON.search(urge.words()) or not AGREES_TO_REPHRASE.fullmatch(confirmation.words(0))):
            continue
        final_request = re.split(r'[.!?]+[ \t]+',request.words())[-1]
        imperative = REQUEST_TO_SELF.fullmatch(final_request)
        clarification = REQUEST_FOR_DIRECTNESS.match(answer.words())
        repeated = ACKNOWLEDGED_REQUEST.fullmatch(confirmation.words())
        if (not imperative or not clarification or not repeated
                or clarification['action'].casefold()!=repeated['action'].casefold()
                or clarification['action'].split()[0].casefold()!=imperative['verb'].casefold()):
            continue
        action = _body_source(blocks[ask-1],manual)
        pronoun = 'him' if actor=='he' else 'her'
        if (not action or not action.casefold().startswith(other_actor+' ')
                or not re.search(r'\b'+re.escape(imperative['verb'])+rf' {pronoun}\b',action,re.I)):
            continue
        names = named_roles(roles,scene)
        assignments = []
        for row,owner,opposite in ((urge,proposer,listener),(request,proposer,listener),
                                   (answer,listener,proposer),(confirmation,proposer,listener)):
            if any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',())
                   or vocative(row.words(j),names) not in (None,opposite) for j,q in enumerate(row.quotes)):
                break
            assignments.extend((q,owner) for q in row.quotes if speaker(q) is None)
        else:
            if proof:=_uninterrupted_proof(blocks[first:last+1],manual):
                yield assignments,proof


def witnessed_repeated_instruction(groups, roles, blocks, order, speaker, *, manual=None):
    """Keep repeated instructions with the established requester when both actors are witnessed."""
    for i in range(len(groups)-4):
        request,first,extra,repeated,reaction = groups[i:i+5]
        if tuple(map(len,(first,extra,repeated,reaction)))!=(1,1,1,1):
            continue
        requester,listener = speaker(request[-1]),speaker(reaction[0])
        if not requester or not listener or requester==listener:
            continue
        scene = request[-1]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in groups[i:i+5]]
        if any(row is None for row in rows):
            continue
        opening,command,added,repeat,reply = rows
        start = order[opening.block.id]
        if [order[row.block.id] for row in rows[1:]]!=[start+1,start+3,start+5,start+6]:
            continue
        actor = _attached_pronoun(opening)
        response = SHORT_REACTION.fullmatch(reply.before)
        if (actor not in POSSESSIVE or not response or not (mode:=REQUEST_MODIFIER.search(opening.words()))
                or reply.after.strip() or not reply.words().endswith('?') or not SECOND_PERSON.search(reply.words())):
            continue
        partner = response['actor'].casefold()
        if actor==partner or not (compatible(roles[requester],actor) and compatible(roles[listener],partner)):
            continue
        viewpoint = OPPOSITE_ACTOR_LEAD.match(command.before)
        look = LOOK_AT_PARTNER.search(command.before)
        if (not viewpoint or SUBJECT.get(viewpoint[1].casefold(),viewpoint[1].casefold())!=partner
                or not look or look['actor'].casefold()!=actor or SUBJECT[look['target'].casefold()]!=partner
                or command.after.strip() or command.words().rstrip(',.!?').casefold()!=mode[1].casefold()):
            continue
        inserted_tag = GUIDANCE_TAG.match(added.after)
        repeated_tag = GUIDANCE_TAG.fullmatch(repeat.after)
        if (added.before.strip() or repeat.before.strip() or not OPTIONAL_INSTRUCTION.fullmatch(added.words())
                or not inserted_tag or inserted_tag['actor']!=actor or not repeated_tag or repeated_tag['actor']!=actor
                or not (followed:=FOLLOWED_INSTRUCTION.match(added.after,inserted_tag.end()))
                or followed['actor']!=partner or repeat.words().rstrip(',.!?').casefold()!=mode[1].casefold()):
            continue
        quotes = (*first,*extra,*repeated)
        if any(speaker(q) not in (None,requester) or requester in q.get('excluded_speakers',()) for q in quotes):
            continue
        if proof:=_uninterrupted_proof(blocks[start:start+7],manual):
            yield [(q,requester) for q in quotes if speaker(q) is None],proof


def witnessed_question_after_display(groups, roles, blocks, order, speaker, *, manual=None):
    """Identify a listener’s follow-up question after the other speaker's printed display."""
    for i in range(len(groups)-4):
        lead,question,apology,followup,interest = groups[i:i+5]
        if tuple(map(len,(lead,question,apology,followup,interest)))!=(1,1,2,1,1):
            continue
        demonstrator,listener = speaker(lead[0]),speaker(question[0])
        if not demonstrator or not listener or demonstrator==listener:
            continue
        scene = lead[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in groups[i:i+5]]
        if any(row is None for row in rows):
            continue
        opening,prompt,reply,asked,answer = rows
        start = order[opening.block.id]
        if [order[row.block.id] for row in rows[1:]]!=[start+1,start+2,start+4,start+5]:
            continue
        anchor = GUIDANCE_TAG.fullmatch(opening.after)
        reaction = SHORT_REACTION.fullmatch(prompt.before)
        if not anchor or not reaction or not SECOND_PERSON.search(prompt.words()) or not prompt.words().endswith('?'):
            continue
        actor,partner = anchor['actor'],reaction['actor'].casefold()
        if actor==partner or not (compatible(roles[demonstrator],actor) and compatible(roles[listener],partner)):
            continue
        first,last = reply.parts
        apology_tag = APOLOGY_TAG.fullmatch(reply.text,first['end'],last['start'])
        body = _body_source(blocks[start+3],manual)
        display = DISPLAY_BEAT.fullmatch(body) if body else None
        thinking = CONSIDERED_DISPLAY.fullmatch(answer.before)
        if (not apology_tag or apology_tag['actor']!=actor or not APOLOGY.fullmatch(reply.words(0).lstrip(' .…'))
                or not re.search(r'\b(?:see(?: it)?|look(?: at me)?)\?$',reply.words(),re.I)
                or not display or display['actor'].casefold()!=actor or display['possessive']!=POSSESSIVE[actor]
                or not thinking or thinking['actor'].casefold()!=actor
                or not ADDITIONAL_ABILITY.fullmatch(asked.words().lstrip(' .…'))
                or not AMOUNT_TO_SHOW.fullmatch(answer.words()) or reply.before.strip() or asked.before.strip()
                or any(row.after.strip() for row in (reply,asked,answer))):
            continue
        assignments = [(q,demonstrator) for q in (*apology,*interest)]+[(followup[0],listener)]
        if any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',()) for q,owner in assignments):
            continue
        if proof:=_uninterrupted_proof(blocks[start:start+6],manual):
            yield [(q,owner) for q,owner in assignments if speaker(q) is None],proof


def witnessed_display_amount(groups, roles, blocks, order, speaker, *, manual=None):
    """Attribute a quantified answer to the listener when the demonstrator acts on it."""
    for opening,question,answer in zip(groups,groups[1:],groups[2:]):
        if any(len(group)!=1 for group in (opening,question,answer)):
            continue
        listener,demonstrator = speaker(opening[0]),speaker(question[0])
        if not listener or not demonstrator or listener==demonstrator or speaker(answer[0]) is not None:
            continue
        scene = question[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (opening,question,answer)]
        if any(row is None for row in rows):
            continue
        prompt,asked,reply = rows
        a,b,c = [order[row.block.id] for row in rows]
        if (b,c)!=(a+1,a+2) or c+1>=len(blocks):
            continue
        if (prompt.before.strip() or reply.before.strip() or any(row.after.strip() for row in rows)
                or not (thinking:=CONSIDERED_DISPLAY.fullmatch(asked.before))
                or not AMOUNT_TO_SHOW.fullmatch(asked.words()) or not DISPLAY_AMOUNT_RESPONSE.fullmatch(reply.words())
                or not any(pattern.fullmatch(prompt.words().lstrip(' .…'))
                           for pattern in (ADDITIONAL_ABILITY,ASK_TO_DEMONSTRATE))):
            continue
        body = _body_source(blocks[c+1],manual)
        if not body or not (movement:=BEGIN_DEMONSTRATION.fullmatch(body)):
            continue
        actor,partner = thinking['actor'].casefold(),SUBJECT[movement['target'].casefold()]
        if (actor==partner or movement['actor'].casefold()!=actor or movement['possessive'].casefold()!=POSSESSIVE[actor]
                or listener in answer[0].get('excluded_speakers',())
                or not (compatible(roles[demonstrator],actor) and compatible(roles[listener],partner))):
            continue
        if proof:=_uninterrupted_proof(blocks[a:c+2],manual):
            yield [(answer[0],listener)],proof


def witnessed_exchange_after_exit(groups, roles, blocks, order, speaker, *, manual=None):
    """Follow a named onlooker’s comment and the exiting character’s response."""
    for remark,response,agreement in zip(groups,groups[1:],groups[2:]):
        if tuple(map(len,(remark,response,agreement)))!=(1,2,1):
            continue
        exiting,onlooker = speaker(response[-1]),speaker(agreement[0])
        if not exiting or not onlooker or exiting==onlooker:
            continue
        scene = remark[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (remark,response,agreement)]
        if any(row is None for row in rows):
            continue
        opening,reply,confirmation = rows
        a,b,c = [order[row.block.id] for row in rows]
        if not a or (b,c)!=(a+1,a+2):
            continue
        action = _body_source(blocks[a-1],manual)
        if (not action or not (arrival:=NARRATED_EXIT.match(action))
                or not (facing:=FACED_ONLOOKER.fullmatch(opening.before)) or not EXIT_ADDRESSEE.search(opening.words())
                or not (tag:=reply.tag()) or reply.before.strip() or confirmation.before.strip()
                or any(row.after.strip() for row in rows)
                or not BRIEF_CONFIRMATION.fullmatch(confirmation.words().lstrip(' .…'))):
            continue
        actor = tag['actor'].casefold()
        observer = SUBJECT[facing['possessive']]
        names = named_roles(roles,scene)
        if (actor==observer or actor!=arrival['actor'].casefold() or actor!=facing['actor'].casefold()
                or addressed_owners(facing['name'],names)!={onlooker}
                or not (compatible(roles[exiting],actor) and compatible(roles[onlooker],observer))):
            continue
        head,tail = SHARED_ASSESSMENT.match(reply.words(0)),SHARED_ASSESSMENT.match(reply.words())
        if (not head or not tail or head['topic'].casefold()!=tail['topic'].casefold()
                or not reply.words(0).endswith(',') or not reply.words().endswith('?')
                or not FIRST_PERSON.search(reply.words())):
            continue
        assignments = [(remark[0],onlooker),(response[0],exiting)]
        if any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',()) for q,owner in assignments):
            continue
        if proof:=_uninterrupted_proof(blocks[a-1:c+1],manual):
            yield [(q,owner) for q,owner in assignments if speaker(q) is None],proof


def witnessed_altered_form_dialogue(groups, roles, blocks, order, speaker, *, manual=None):
    """Keep a character’s voice through a witnessed change of appearance and return."""
    for i in range(1,len(groups)-4):
        prior,opening,performed,response,additional,reverted = groups[i-1:i+5]
        if tuple(map(len,(performed,response,additional,reverted)))!=(2,1,1,1):
            continue
        observer,performer = speaker(prior[-1]),speaker(opening[-1])
        if (not observer or not performer or observer==performer
                or speaker(additional[0])!=performer or speaker(reverted[0])!=performer):
            continue
        scene = opening[-1]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in groups[i-1:i+5]]
        if any(row is None for row in rows):
            continue
        earlier,lead,voice,reply,look,returning = rows
        start = order[lead.block.id]
        if [order[row.block.id] for row in rows]!=[start-1,start,start+2,start+3,start+4,start+5]:
            continue
        actor,partner = _attached_pronoun(lead),_attached_pronoun(earlier)
        if (actor not in POSSESSIVE or partner not in POSSESSIVE or actor==partner
                or not (compatible(roles[performer],actor) and compatible(roles[observer],partner))):
            continue
        transition = lead.after
        if tag:=SPEECH_TAG.match(transition):
            if tag['actor'].casefold()!=actor:
                continue
            transition = transition[tag.end():]
        transform = STARTS_TO_TRANSFORM.fullmatch(transition)
        actual_return = RETURNS_TO_FORM.match(returning.before)
        description = _body_source(blocks[start+1],manual)
        if (not transform or transform['actor'].casefold()!=actor
                or transform['possessive'] not in (None,POSSESSIVE[actor])
                or not actual_return or actual_return['actor'].casefold()!=actor
                or actual_return['possessive'] not in (None,POSSESSIVE[actor])
                or not description or not DESCRIBED_ILLUSION.search(description)
                or not (appearance:=TRANSFORMED_APPEARANCE.match(description))
                or appearance['possessive'].casefold()!=POSSESSIVE[actor]):
            continue
        other_pronouns = r'he|him|his' if partner=='he' else r'she|her|hers'
        shift = re.search(rf'\b(?:{other_pronouns})\b',description,re.I)
        body = description[:shift.start()] if shift else description
        if sum(m[1].casefold()==POSSESSIVE[actor] for m in BODY_POSSESSOR.finditer(body))<2:
            continue
        first,last = voice.parts
        if (voice.before.strip() or reply.before.strip() or not ALTERED_VOICE_REPORT.fullmatch(voice.text,first['end'],last['start'])
                or not ALTERED_FORM_REACTION.fullmatch(voice.after) or not ALTERED_FORM_REACTION.fullmatch(look.before)
                or not (tag:=RESPONSE_TAG.fullmatch(reply.after)) or tag['actor'].casefold()!=partner
                or not FIRST_PERSON.search(reply.words())):
            continue
        assignments = [(q,performer) for q in performed]+[(response[0],observer)]
        if any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',()) for q,owner in assignments):
            continue
        if proof:=_uninterrupted_proof(blocks[start-1:start+6],manual):
            yield [(q,owner) for q,owner in assignments if speaker(q) is None],proof


def witnessed_recalled_outcome(groups, roles, blocks, order, speaker, *, manual=None):
    """Connect a recalled first-person outcome to the named speaker who compares it."""
    for i in range(len(groups)-3):
        prompt,answer,comparison = groups[i:i+3]
        if len(prompt)!=1 or len(answer)!=1 or len(comparison) not in (1,2):
            continue
        asker = speaker(prompt[0])
        if (not asker or speaker(answer[0]) is not None or speaker(comparison[0])!=asker
                or comparison[0].get('basis')!='explicit_reporting_clause'):
            continue
        scene = prompt[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (prompt,answer,comparison)]
        if any(row is None for row in rows):
            continue
        opening,reply,relative = rows
        start = order[opening.block.id]
        if [order[row.block.id] for row in rows[1:]]!=[start+1,start+2]:
            continue
        recall = RECALLED_CONTEST.fullmatch(opening.words())
        outcome = RECALLED_OUTCOME.match(reply.words().lstrip(' .…'))
        question = ASKS_COMPARISON.fullmatch(relative.words(0))
        if (not recall or not outcome or not question or outcome['subject']!=question['subject'].casefold()
                or opening.before.strip() or reply.before.strip() or reply.after.strip() or relative.before.strip()
                or opening.after.strip() and prompt[0].get('basis')!='explicit_reporting_clause'):
            continue
        if len(comparison)==2:
            if (question['relative'] or relative.after.strip() or speaker(comparison[-1]) not in (None,asker)
                    or not COMPARED_TO_ASKER.fullmatch(relative.words())):
                continue
        elif not question['relative']:
            continue
        if re.fullmatch(REPORT_NAME,recall['opponent']) and recall['opponent'].casefold()!=outcome['name'].casefold():
            continue
        end_index = i+3
        if len(groups[end_index])!=1:
            continue
        closing = _source_paragraph(groups[end_index],scene,blocks,order,manual)
        candor_role = None
        if closing and REQUESTS_CANDOR.fullmatch(closing.words()) and i+5<len(groups):
            permission_group,following = groups[i+4:i+6]
            if len(permission_group)!=1 or len(following)!=1:
                continue
            candor_role = speaker(closing.quotes[0])
            permission = _source_paragraph(permission_group,scene,blocks,order,manual)
            if (not candor_role or not permission or permission.before.strip() or permission.after.strip()
                    or not INVITES_CANDOR.fullmatch(permission.words()) or speaker(permission_group[0])!=asker
                    or order[closing.block.id]!=start+3 or order[permission.block.id]!=start+4):
                continue
            end_index = i+5
            closing = _source_paragraph(following,scene,blocks,order,manual)
        if not closing or order[closing.block.id]!=start+end_index-i:
            continue
        assessor, = closing.quotes
        owner = speaker(assessor)
        forecast = PREDICTS_OUTCOME.match(closing.words().lstrip(' .…'))
        if (not owner or owner==asker or candor_role not in (None,owner)
                or assessor.get('basis')!='explicit_reporting_clause' or not forecast
                or forecast['subject'].casefold()!=outcome['subject']
                or forecast['verb'].casefold()!=OUTCOME_BASE[outcome['verb']]
                or owner in answer[0].get('excluded_speakers',())
                or addressed_owners(outcome['name'],named_roles(roles,scene)) & {asker,owner}):
            continue
        if proof:=_uninterrupted_proof(blocks[start:order[closing.block.id]+1],manual):
            yield [(answer[0],owner)],proof


def _realization_exchange(reproach, inference, answer, actor, partner):
    emotion = EMBARRASSED_GESTURE.fullmatch(reproach.before)
    recognition = RECOGNIZES_INFERENCE.fullmatch(inference.before)
    return (emotion and emotion['actor'].casefold()==actor and emotion['possessive']==POSSESSIVE[actor]
            and not reproach.after.strip() and SELF_REPROACH.search(reproach.words())
            and recognition and recognition['actor'].casefold()==partner and recognition['possessive']==POSSESSIVE[actor]
            and not inference.after.strip() and INTERRUPTED_INFERENCE.fullmatch(inference.words())
            and not answer.before.strip() and REVEALS_LOCATION.fullmatch(answer.words())
            and EXCHANGES_A_LOOK.match(answer.after))


def witnessed_search_realization(groups, roles, blocks, order, speaker, *, manual=None):
    """Follow a searcher’s self-correction and the partner’s interrupted inference."""
    for i in range(len(groups)-4):
        other,opening,search,correction,realization = groups[i:i+5]
        if tuple(map(len,(other,opening,search,correction,realization)))!=(1,1,1,1,2):
            continue
        listener,searcher = speaker(other[0]),speaker(opening[0])
        if not listener or not searcher or listener==searcher:
            continue
        scene = opening[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in groups[i:i+5]]
        if any(row is None for row in rows):
            continue
        echo,lead,continued,corrected,discovery = rows
        a,b,c,d,e = [order[row.block.id] for row in rows]
        if (b,c,d)!=(a+1,a+2,a+3) or not 2<=e-d<=5:
            continue
        initial = MISSING_PERCEPTION.search(lead.words())
        expected = EXPECTED_PERCEPTION.search(continued.words())
        shake = HEAD_SHAKE.fullmatch(continued.before)
        bite = THOUGHTFUL_BITE.fullmatch(corrected.before)
        tag = discovery.tag()
        body = _body_source(blocks[e-1],manual)
        gaze = FOLLOWS_GAZE.fullmatch(body) if body else None
        if (not initial or not expected or initial['sense'].casefold()!=expected['sense'].casefold()
                or not shake or not bite or not tag or not gaze or not SELF_CORRECTION.fullmatch(corrected.words())
                or not echo.words().endswith('?') or any(row.after.strip() for row in rows)):
            continue
        actor,partner = tag['actor'].casefold(),SUBJECT[gaze['possessive']]
        names = named_roles(roles,scene)
        if (actor==partner or not (compatible(roles[searcher],actor) and compatible(roles[listener],partner))
                or addressed_owners(gaze['actor'],names)!={searcher}
                or any(beat['actor'].casefold()!=actor or beat['possessive']!=POSSESSIVE[actor] for beat in (shake,bite))
                or any(speaker(q) not in (None,searcher) or searcher in q.get('excluded_speakers',())
                       for q in (*search,*correction,*realization))):
            continue
        if not (proof:=_uninterrupted_proof(blocks[a:e+1],manual)):
            continue
        yield [(q,searcher) for q in (*search,*correction) if speaker(q) is None],proof

        words = discovery.words()
        if (i+7>=len(groups) or not NOTICES_CLUE.fullmatch(discovery.words(0).lstrip(' .…'))
                or discovery.before.strip() or not FIRST_PERSON.search(words) or not PREDICTS_PERCEPTION.search(words)
                or not FAILED_PERCEPTION.search(words) or not words.endswith(('…','...','—','–'))):
            continue
        reaction,inference,answer = groups[i+5:i+8]
        if tuple(map(len,(reaction,inference,answer)))!=(1,1,1):
            continue
        ending = [_source_paragraph(group,scene,blocks,order,manual) for group in (reaction,inference,answer)]
        if any(row is None for row in ending) or [order[row.block.id] for row in ending]!=[e+1,e+2,e+3]:
            continue
        if not _realization_exchange(*ending,actor,partner):
            continue
        assignments = [(q,searcher) for q in (*realization,*reaction,*answer)]+[(inference[0],listener)]
        if any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',()) for q,owner in assignments):
            continue
        if proof:=_uninterrupted_proof(blocks[a:e+4],manual):
            yield [(q,owner) for q,owner in assignments if speaker(q) is None],proof


def witnessed_guided_descent(groups, roles, blocks, order, speaker, *, manual=None):
    """Use the named inspector and carrier to route a guide’s instructions and a distance exchange."""
    for i,group in enumerate(groups):
        if len(group)!=1:
            continue
        scene = group[0]['scene']
        located = _source_paragraph(group,scene,blocks,order,manual)
        if not located or located.before.strip() or not CONFIRMS_OPENING.match(located.words()) or not FOUND_PASSAGE.search(located.words()):
            continue
        start = order[located.block.id]
        body = _body_source(blocks[start-1],manual) if start else None
        if (not body or not (inspection:=INSPECTS_SURFACE.search(body))
                or not (touch:=CONTACTS_SURFACE.search(body,inspection.end()))
                or not (nod:=FINISHES_INSPECTION.search(body,touch.end()))
                or not (checks:=PARTNER_LOOKS.match(located.after))):
            continue
        actor = nod['actor'].casefold()
        names = named_roles(roles,scene)
        guides = addressed_owners(inspection['name'],names)
        carriers = addressed_owners(checks['name'],names)
        if touch['possessive']!=POSSESSIVE[actor] or len(guides)!=1 or len(carriers)!=1 or guides==carriers:
            continue
        guide, = guides
        carrier, = carriers
        partner = 'he' if actor=='she' else 'she'
        if (not (compatible(roles[guide],actor) and compatible(roles[carrier],partner))
                or speaker(group[0]) not in (None,guide) or guide in group[0].get('excluded_speakers',())):
            continue
        if not (proof:=_uninterrupted_proof(blocks[start-1:start+1],manual)):
            continue
        if speaker(group[0]) is None:
            yield [(group[0],guide)],proof

        if i+1>=len(groups) or len(groups[i+1])!=1:
            continue
        instruction = _source_paragraph(groups[i+1],scene,blocks,order,manual)
        if not instruction or order[instruction.block.id]!=start+1 or instruction.after.strip():
            continue
        ridden = CARRIED_GUIDE.match(instruction.before)
        recognition = RECOGNIZES_GUIDE.search(instruction.before)
        gesture = GUIDE_POINTS.search(instruction.before)
        command, = instruction.quotes
        if (not ridden or ridden['possessive'].casefold()!=POSSESSIVE[partner] or not recognition
                or recognition['actor'].casefold()!=partner or SUBJECT[recognition['guide'].casefold()]!=actor
                or not gesture or gesture['actor'].casefold()!=actor or recognition.end()>gesture.start()
                or not DESCENT_COMMAND.match(instruction.words())
                or speaker(command) not in (None,guide) or guide in command.get('excluded_speakers',())):
            continue
        if not (proof:=_uninterrupted_proof(blocks[start-1:start+2],manual)):
            continue
        if speaker(command) is None:
            yield [(command,guide)],proof

        if i+3>=len(groups) or start+5>=len(blocks) or any(len(row)!=1 for row in groups[i+2:i+4]):
            continue
        distance,answer = [_source_paragraph(row,scene,blocks,order,manual) for row in groups[i+2:i+4]]
        if not distance or not answer or (order[distance.block.id],order[answer.block.id])!=(start+3,start+4):
            continue
        motion = _body_source(blocks[start+2],manual)
        landing = _body_source(blocks[start+5],manual)
        if (not motion or not (climb:=CARRIER_DESCENDS.match(motion)) or climb['actor'].casefold()!=partner
                or climb['reflexive'] not in (None,('himself' if partner=='he' else 'herself'))
                or not (tag:=EFFORT_TAG.fullmatch(distance.after)) or tag['actor'].casefold()!=partner
                or not DESCENT_DISTANCE.fullmatch(distance.words()) or not NEAR_THE_END.fullmatch(answer.words())
                or answer.before.strip() or answer.after.strip()
                or not landing or not (reached:=REACHES_LANDING.search(landing)) or reached['actor'].casefold()!=partner
                or reached['reflexive'] not in (None,('himself' if partner=='he' else 'herself'))):
            continue
        assignments = [(distance.quotes[0],carrier),(answer.quotes[0],guide)]
        if any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',()) for q,owner in assignments):
            continue
        if proof:=_uninterrupted_proof(blocks[start-1:start+6],manual):
            yield [(q,owner) for q,owner in assignments if speaker(q) is None],proof


def _protects_recipient(text, protector, recipient):
    grasp = TAKES_HOLD.match(text)
    shield = SHIELDS_PARTNER.search(text)
    return (grasp and shield and grasp['actor'].casefold()==protector
            and SUBJECT[grasp['recipient'].casefold()]==recipient and SUBJECT[shield['recipient'].casefold()]==recipient
            and shield['possessive'].casefold()==POSSESSIVE[protector])


def witnessed_rescue_warning(groups, roles, blocks, order, speaker, *, manual=None):
    """Resolve a warning through the named recipient and the other character’s account of rescuing them."""
    for i in range(1,len(groups)-1):
        previous,current = groups[i-1:i+1]
        if len(previous)!=1 or len(current)!=1 or speaker(current[0]) is not None:
            continue
        listener = speaker(previous[0])
        if not listener or previous[0].get('basis')!='explicit_reporting_clause':
            continue
        scene = current[0]['scene']
        warning = _source_paragraph(current,scene,blocks,order,manual)
        if not warning or previous[0]['scene']!=scene or not TAKES_A_TURN.fullmatch(warning.before):
            continue
        holding = warning.words().rstrip(',.!?')
        tag = NAMED_WARNING_RECIPIENT.fullmatch(warning.after)
        if not HOLDING_WARNING.fullmatch(holding) or not tag:
            continue
        actor = tag['actor']
        recipient = 'he' if actor=='she' else 'she'
        names = named_roles(roles,scene)
        if addressed_owners(tag['name'],names)!={listener} or not compatible(roles[listener],recipient):
            continue
        anchor,start = order[previous[0]['parts'][0]['block']],order[warning.block.id]
        if not 2<=start-anchor<=16:
            continue
        before = _body_source(blocks[start-1],manual)
        setup = PREPARES_TO_ACT.search(before) if before else None
        if (not setup or setup['actor'].casefold()!=actor
                or setup['possessive'] not in (None,POSSESSIVE[actor])):
            continue
        if not any((text:=_body_source(block,manual)) and _protects_recipient(text,actor,recipient)
                   for block in blocks[anchor+1:start]):
            continue
        if not any((text:=_body_source(block,manual)) and (motion:=ACTOR_CONTINUES.match(text))
                   and motion['actor'].casefold()==actor and motion['possessive']==POSSESSIVE[actor]
                   for block in blocks[start+1:start+3]):
            continue
        for group in groups[i+1:i+5]:
            recount = _source_paragraph(group,scene,blocks,order,manual)
            if not recount or order[recount.block.id]>start+20:
                break
            established = {owner for row in group if (owner:=speaker(row))}
            if established and listener not in established:
                if (len(established)!=1 or group[0].get('basis')!='explicit_reporting_clause'
                        or len(group)>2 or not RECALLS_RESCUE.search(recount.words())):
                    break
                protector, = established
                if not compatible(roles[protector],actor) or protector in current[0].get('excluded_speakers',()):
                    break
                end = order[recount.block.id]
                if not any((text:=_body_source(block,manual)) and (emerged:=LEAVES_PROTECTION.search(text))
                           and SUBJECT[emerged['protector']]==actor and addressed_owners(emerged['name'],names)=={listener}
                           for block in blocks[start+1:end]):
                    break
                if proof:=_uninterrupted_proof(blocks[anchor:end+1],manual):
                    yield [(current[0],protector)],proof
                break
            if len(established)>1:
                break


def witnessed_fainting_dialogue(groups, roles, blocks, order, speaker, *, manual=None):
    """Keep a named character’s dialogue through a printed collapse and recovery."""
    for i,group in enumerate(groups):
        if len(group)!=2:
            continue
        scene = group[0]['scene']
        warning = _source_paragraph(group,scene,blocks,order,manual)
        if not warning or warning.before.strip() or warning.after.strip():
            continue
        first,last = warning.parts
        tag = DISTRESSED_TAG.fullmatch(warning.text,first['end'],last['start'])
        if not tag or not INCOMPLETE_WARNING.fullmatch(warning.words()):
            continue
        start = order[warning.block.id]
        if not start or start+1>=len(blocks):
            continue
        prior = _body_source(blocks[start-1],manual)
        fall = _body_source(blocks[start+1],manual)
        departing = LEAVES_PROTECTION.search(prior) if prior else None
        collapse = LOSES_CONSCIOUSNESS.fullmatch(fall) if fall else None
        actor = tag['actor']
        if (not departing or not SHOWS_DISTRESS.search(prior,departing.end())
                or SUBJECT[departing['protector']]==actor or not collapse or collapse['actor'].casefold()!=actor
                or collapse['possessive'] not in (None,POSSESSIVE[actor])):
            continue
        names = named_roles(roles,scene)
        owners = addressed_owners(departing['name'],names)
        if len(owners)!=1:
            continue
        owner, = owners
        partner = SUBJECT[departing['protector']]
        if (not compatible(roles[owner],actor) or any(speaker(q) not in (None,owner)
                or q.get('speaker') not in (None,owner) or owner in q.get('excluded_speakers',()) for q in group)):
            continue
        if not (proof:=_uninterrupted_proof(blocks[start-1:start+2],manual)):
            continue
        if speaker(group[-1]) is None:
            yield [(group[-1],owner)],proof

        if i+2>=len(groups) or len(groups[i+1])!=2 or len(groups[i+2]) not in (1,2):
            continue
        waking = _source_paragraph(groups[i+1],scene,blocks,order,manual)
        witness = _source_paragraph(groups[i+2],scene,blocks,order,manual)
        if not waking or not witness or waking.after.strip():
            continue
        end = order[waking.block.id]
        if not 3<=end-start<=8 or order[witness.block.id]!=end+1:
            continue
        watching = _body_source(blocks[end-1],manual)
        waiting = WAITS_FOR_RECOVERY.fullmatch(watching) if watching else None
        awake = REGAINS_CONSCIOUSNESS.match(waking.before)
        look = LOOKS_AT_WITNESS.fullmatch(waking.before,awake.end()) if awake else None
        wake_tag = waking.tag()
        respondent = speaker(witness.quotes[0])
        if (not waiting or waiting['actor'].casefold()!=partner
                or not awake or awake['actor'].casefold()!=actor or awake['possessive'] not in (None,POSSESSIVE[actor])
                or not look or look['actor'].casefold()!=actor or SUBJECT[look['witness'].casefold()]!=partner
                or not wake_tag or wake_tag['actor'].casefold()!=actor
                or not RECOVERY_QUESTION.match(waking.words(0)) or not FIRST_PERSON.search(waking.words())
                or not respondent or respondent==owner or not compatible(roles[respondent],partner)
                or witness.quotes[0].get('basis')!='explicit_reporting_clause' or not WITNESS_REPLY.fullmatch(witness.words(0))
                or any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',()) for q in waking.quotes)):
            continue
        if proof:=_uninterrupted_proof(blocks[start-1:end+2],manual):
            yield [(q,owner) for q in waking.quotes if speaker(q) is None],proof


def witnessed_recovery_exchange(groups, roles, blocks, order, speaker, *, manual=None):
    """Resolve a rebuff and a later assent using the established parties to a rescue."""
    for i,(earlier,helped,rebuff) in enumerate(zip(groups,groups[1:],groups[2:]),2):
        if tuple(map(len,(earlier,helped,rebuff)))!=(2,2,2):
            continue
        recipient,rescuer = speaker(earlier[-1]),speaker(helped[0])
        if (not recipient or not rescuer or recipient==rescuer or speaker(earlier[0])!=recipient
                or helped[0].get('basis')!='explicit_reporting_clause'):
            continue
        scene = rebuff[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (earlier,helped,rebuff)]
        if any(row is None for row in rows):
            continue
        recovery,account,reply = rows
        start,middle,end = (order[row.block.id] for row in rows)
        if (middle,end)!=(start+1,start+2) or not (tag:=recovery.tag()) or any(row.after.strip() for row in rows):
            continue
        actor = tag['actor'].casefold()
        partner = 'he' if actor=='she' else 'she'
        if not compatible(roles[recipient],actor) or not compatible(roles[rescuer],partner):
            continue
        first,last = reply.parts
        aside = SPEAKER_REACTION.fullmatch(reply.text,first['end'],last['start'])
        if (not aside or aside['actor'].casefold()!=actor or reply.before.strip() or account.before.strip()
                or not RECALLS_RESCUE.search(account.words()) or not DISMISSES_CLAIM.fullmatch(reply.words(0))
                or not CLAIMS_SELF_RELIANCE.search(reply.words())
                or any(speaker(q) not in (None,recipient) or recipient in q.get('excluded_speakers',()) for q in rebuff)):
            continue
        earlier_proof = earlier[-1].get('attribution_witness',{}).get('parts',())
        first_witness = min((order[p['block']] for p in earlier_proof),default=start)
        if not (proof:=_uninterrupted_proof(blocks[first_witness:end+1],manual)):
            continue
        if claims:=[(q,recipient) for q in rebuff if q['speaker'] is None and speaker(q) is None]:
            yield claims,proof

        for j in range(i+1,min(i+4,len(groups)-1)):
            direction,acceptance = groups[j:j+2]
            if (tuple(map(len,(direction,acceptance)))!=(2,1) or acceptance[0]['speaker'] is not None
                    or speaker(acceptance[0]) is not None):
                continue
            directive = _source_paragraph(direction,scene,blocks,order,manual)
            assent = _source_paragraph(acceptance,scene,blocks,order,manual)
            if not directive or not assent:
                break
            a,b = order[directive.block.id],order[assent.block.id]
            if not end<a<=end+5 or b+1>=len(blocks):
                break
            if b!=a+1 or not DIRECTED_INDEPENDENCE.search(directive.words()):
                continue
            opening = SPEAKER_REACTION.fullmatch(directive.before)
            first,last = directive.parts
            between = SPEAKER_REACTION.fullmatch(directive.text,first['end'],last['start'])
            departure = _body_source(blocks[b+1],manual)
            if (not opening or not between or any(beat['actor'].casefold()!=actor for beat in (opening,between))
                    or directive.after.strip() or assent.before.strip() or assent.after.strip()
                    or not ACCEPTS_DIRECTION.fullmatch(assent.words())
                    or not departure or not RESUME_TOGETHER.fullmatch(departure)
                    or any(speaker(q) not in (None,recipient) for q in direction)
                    or rescuer in acceptance[0].get('excluded_speakers',())):
                break
            for group in groups[i+1:j]:
                if any(q['scene']!=scene or speaker(q) not in (None,recipient,rescuer) for q in group):
                    break
                if all(speaker(q) for q in group):
                    continue
                aside = _source_paragraph(group,scene,blocks,order,manual)
                if (len(group)!=1 or not aside or aside.before.strip()
                        or not (SILENCE.fullmatch(aside.words()) or RECOUNTS_COLLAPSE.search(aside.words()))):
                    break
            else:
                if proof:=_uninterrupted_proof(blocks[first_witness:b+2],manual):
                    yield [(acceptance[0],rescuer)],proof
            break


def witnessed_prompted_repetition(groups, roles, blocks, order, speaker, *, manual=None):
    """Keep a reaction to an exact prompted echo with the named prompter."""
    for opener,prompt,echo,reaction in zip(groups,groups[1:],groups[2:],groups[3:]):
        if tuple(map(len,(opener,prompt,echo,reaction)))!=(2,1,1,1):
            continue
        owner = speaker(prompt[0])
        if (not owner or not all(speaker(q)==owner for q in opener)
                or any(q.get('basis')!='explicit_reporting_clause' for q in (*opener,*prompt))
                or echo[0]['speaker']==owner or reaction[0]['speaker'] is not None or speaker(reaction[0]) is not None
                or owner in reaction[0].get('excluded_speakers',())):
            continue
        scene = prompt[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (opener,prompt,echo,reaction)]
        if any(row is None for row in rows):
            continue
        original,request,repetition,approval = rows
        a,b,c,d = (order[row.block.id] for row in rows)
        if (b,c,d)!=(a+2,a+4,a+5) or any(row.before.strip() for row in rows):
            continue
        if (any(row.after.strip() for row in (original,repetition,approval))
                or not PROMPTS_REPETITION.fullmatch(request.words())
                or not APPROVES_REPETITION.fullmatch(approval.words())):
            continue
        phrase = re.split(r'[.!?…]+[ \t]+',original.words())[-1]
        words = ECHO_WORDS.findall(phrase.casefold())
        if not 2<=len(words)<=8 or ECHO_WORDS.findall(repetition.words().casefold())!=words:
            continue
        cue = _body_source(blocks[a+1],manual)
        hesitation = _body_source(blocks[a+3],manual)
        waiting = AWAITS_RESPONSE.search(cue) if cue else None
        responds = PARTNER_HESITATES.fullmatch(hesitation) if hesitation else None
        if not waiting or not responds:
            continue
        actor = waiting['actor'].casefold()
        partner = SUBJECT[waiting['partner'].casefold()]
        if (actor==partner or waiting['respondent'].casefold()!=partner or responds['actor'].casefold()!=partner
                or not compatible(roles[owner],actor)):
            continue
        if proof:=_uninterrupted_proof(blocks[a:d+1],manual):
            yield [(reaction[0],owner)],proof


def witnessed_perception_exchange(groups, roles, blocks, order, speaker, *, manual=None):
    """Track a reported observation and its question through two named participants."""
    for index in range(len(groups)-5):
        exchange = groups[index:index+6]
        if tuple(map(len,exchange[:5]))!=(2,1,2,1,1) or len(exchange[-1]) not in (1,2):
            continue
        opener,question,answer,prompt,result,closing = exchange
        listener = speaker(closing[0])
        if not listener or closing[0].get('basis')!='explicit_reporting_clause':
            continue
        scene = closing[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in exchange]
        if any(row is None for row in rows):
            continue
        disclosure,inquiry,explanation,request,detail,reply = rows
        first = order[disclosure.block.id]
        if ([order[row.block.id]-first for row in rows]!=[0,1,2,3,5,6] or first+8>=len(blocks)
                or any(row.before.strip() for row in rows) or any(row.after.strip() for row in rows[:-1])):
            continue
        lead,tail = disclosure.parts
        directed = DIRECTED_DISCLOSURE.fullmatch(disclosure.text,lead['end'],tail['start'])
        tag = explanation.tag()
        if (not directed or not tag or tag['actor'].casefold()!=directed['actor'].casefold()
                or not SECOND_PERSON.search(inquiry.words()) or not QUESTIONS_KNOWLEDGE.search(inquiry.words())
                or not POSSESSED_EXPERTISE.fullmatch(explanation.words(0))
                or not (perception:=CLAIMS_PERCEPTION.fullmatch(explanation.words()))
                or not ASKS_DISCLOSURE.fullmatch(request.words())):
            continue
        actor = tag['actor'].casefold()
        companion = SUBJECT[directed['listener'].casefold()]
        if actor==companion or not compatible(roles[listener],companion):
            continue
        inspection = _body_source(blocks[first+4],manual)
        feedback = _body_source(blocks[first+7],manual)
        action = _body_source(blocks[first+8],manual)
        gesture = HEARS_DISCLOSURE.fullmatch(feedback) if feedback else None
        if (not inspection or not inspection.rstrip('“').endswith(('—','–')) or not gesture
                or gesture['actor'].casefold()!=actor or not action or not SECOND_PERSON.search(reply.words())):
            continue
        topics = {word for word in ECHO_WORDS.findall(perception['topic'].casefold()) if len(word)>=4}
        if not topics.intersection(ECHO_WORDS.findall(inspection.casefold())):
            continue
        names = named_roles(roles,scene)
        observers = set().union(*(addressed_owners(move['name'],names) for move in NAMED_OBSERVER_MOVE.finditer(action)
                                  if move['actor']==actor and SUBJECT[move['object']]==actor))
        if len(observers)!=1 or listener in observers:
            continue
        observer, = observers
        if not compatible(roles[observer],actor):
            continue
        assignments = [(q,observer) for q in (*opener,*answer,*result)]+[(q,listener) for q in (*question,*prompt)]
        if any(speaker(q) not in (None,owner) or q['speaker'] not in (None,owner)
               or owner in q.get('excluded_speakers',()) for q,owner in assignments):
            continue
        if proof:=_uninterrupted_proof(blocks[first:first+9],manual):
            yield [(q,owner) for q,owner in assignments if speaker(q) is None and q['speaker'] is None],proof


def witnessed_difficulty_question(groups, roles, blocks, order, speaker, *, manual=None):
    """Identify a comparative challenge and its confirmation from the surrounding speakers."""
    for i in range(len(groups)-4):
        exchange = groups[i:i+5]
        if tuple(map(len,exchange))!=(2,1,1,1,2):
            continue
        scene = exchange[0][0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in exchange]
        if any(row is None for row in rows):
            continue
        opening,reaction,question,answer,closing = rows
        start = order[opening.block.id]
        if (any(order[row.block.id]!=start+offset for offset,row in enumerate(rows))
                or any(row.after.strip() for row in rows)
                or any(row.before.strip() for row in (opening,question,answer,closing))):
            continue
        lead = opening.tag()
        first,last = closing.parts
        end = ACKNOWLEDGING_TAG.fullmatch(closing.text,first['end'],last['start'])
        puzzled = NAMED_PUZZLED_LOOK.fullmatch(reaction.before)
        if (not lead or not end or lead['actor'].casefold()!=end['actor'].casefold() or not puzzled
                or not PUZZLED_REPLY.fullmatch(reaction.words()) or not RECEIVES_CONFIRMATION.fullmatch(closing.words(0))):
            continue
        actor = lead['actor'].casefold()
        if SUBJECT[puzzled['target']]!=actor:
            continue
        assessment = DIFFICULTY_RESULT.fullmatch(opening.words())
        challenge = question.words()
        if (not assessment or not OBJECTION.match(challenge) or not SECOND_PERSON.search(challenge)
                or not challenge.endswith('?') or not CONFIRMS_COMPARISON.fullmatch(answer.words().lstrip(' .…'))
                or not any(re.search(r'\b'+term+r'\b',challenge,re.I)
                           for term in DIFFICULTY_CONTRAST[assessment['degree'].casefold()])):
            continue
        names = named_roles(roles,scene)
        listeners = addressed_owners(puzzled['name'],names)
        if len(listeners)!=1:
            continue
        listener, = listeners
        for focus in range(start-1,max(-1,start-7),-1):
            prose = _body_source(blocks[focus],manual)
            gaze = MUTUAL_LOOK.match(prose) if prose else None
            if gaze and (gaze['actor'].casefold()==actor and SUBJECT[gaze['target']]==actor
                         and all(addressed_owners(gaze[key],names)=={listener} for key in ('name','returned'))):
                break
        else:
            continue
        for anchor in range(focus-1,max(-1,focus-17),-1):
            prose = _body_source(blocks[anchor],manual)
            if not prose or NEW_PARTICIPANT.search(prose):
                break
            action = NAMED_POSSESSIVE_ACTION.match(prose)
            if action and (owners:=addressed_owners(action['name'],names)):
                if len(owners)!=1 or listener in owners or action['possessive']!=POSSESSIVE[actor]:
                    break
                observer, = owners
                assignments = [(question.quotes[0],observer),(answer.quotes[0],listener)]
                witnesses = [(q,observer) for q in (*opening.quotes,*closing.quotes)]+[(reaction.quotes[0],listener)]
                if (not compatible(roles[observer],actor)
                        or any(speaker(q) not in (None,owner) or owner in q.get('excluded_speakers',())
                               for q,owner in (*assignments,*witnesses))
                        or any(q['speaker'] not in (None,owner) for q,owner in assignments)):
                    break
                if proof:=_uninterrupted_proof(blocks[anchor:start+5],manual):
                    yield [(q,owner) for q,owner in assignments if speaker(q) is None and q['speaker'] is None],proof
                break


def witnessed_difficulty_followup(groups, roles, blocks, order, speaker, *, manual=None):
    """Preserve an immediate continuation and a called question across a silent beat."""
    for i in range(len(groups)-2):
        question,answer,closing = groups[i:i+3]
        if tuple(map(len,(question,answer,closing)))!=(1,1,2):
            continue
        asker,listener = speaker(question[0]),speaker(answer[0])
        witness = question[0].get('attribution_witness',{}).get('parts')
        if (not asker or not listener or asker==listener or not witness
                or question[0].get('basis')!='verified_cast_report' or answer[0].get('basis')!='verified_cast_report'):
            continue
        scene = question[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (question,answer,closing)]
        if any(row is None for row in rows):
            continue
        inquiry,affirmation,reply = rows
        a,b,c = (order[row.block.id] for row in rows)
        if (b,c)!=(a+1,a+2) or any(row.before.strip() or row.after.strip() for row in rows):
            continue
        first,last = reply.parts
        tag = ACKNOWLEDGING_TAG.fullmatch(reply.text,first['end'],last['start'])
        if (not tag or not OBJECTION.match(inquiry.words())
                or not CONFIRMS_COMPARISON.fullmatch(affirmation.words().lstrip(' .…'))
                or not RECEIVES_CONFIRMATION.fullmatch(reply.words(0)) or not EXPECTS_A_RESULT.fullmatch(reply.words())
                or any(speaker(q) not in (None,asker) or q['speaker'] not in (None,asker)
                       or asker in q.get('excluded_speakers',()) for q in closing)):
            continue
        start = min(order[p['block']] for p in witness)
        if not (proof:=_uninterrupted_proof(blocks[start:c+1],manual)):
            continue
        if closing[-1]['speaker'] is None and speaker(closing[-1]) is None:
            yield [(closing[-1],asker)],proof
        if i+5>=len(groups) or tuple(map(len,groups[i+3:i+6]))!=(1,1,1):
            continue
        rest = [_source_paragraph(group,scene,blocks,order,manual) for group in groups[i+3:i+6]]
        if any(row is None for row in rest):
            continue
        call,pause,renewal = rest
        if ([order[row.block.id]-c for row in rest]!=[2,3,4] or any(row.before.strip() for row in rest)
                or pause.after.strip() or renewal.after.strip()):
            continue
        other = 'he' if tag['actor'].casefold()=='she' else 'she'
        apart = _body_source(blocks[c+1],manual)
        movement = MOVES_ON.search(apart) if apart else None
        voice = CALLS_AFTER_PARTNER.fullmatch(call.after)
        if (not movement or not voice or not apart.casefold().startswith(other+' ')
                or movement['actor'].casefold()!=tag['actor'].casefold() or voice['actor']!=other
                or not QUESTIONS_DIFFICULTY.search(call.words()) or not call.words().endswith('?')
                or not SILENCE.fullmatch(pause.words()) or not RENEWS_ADDRESS.search(renewal.words())
                or any(speaker(q) not in (None,listener) or q['speaker'] not in (None,listener)
                       or listener in q.get('excluded_speakers',()) for q in (*call.quotes,*renewal.quotes))):
            continue
        if proof:=_uninterrupted_proof(blocks[start:c+5],manual):
            yield [(q,listener) for q in (*call.quotes,*renewal.quotes)
                   if q['speaker'] is None and speaker(q) is None],proof


def witnessed_clarified_expectation(groups, roles, blocks, order, speaker, *, manual=None):
    """Identify a recognition and its clarification from the named people in the same scene."""
    for i in range(len(groups)-3):
        lead,question,expanded = groups[i:i+3]
        if tuple(map(len,(lead,question,expanded)))!=(1,1,2):
            continue
        scene = lead[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (lead,question,expanded)]
        if any(row is None for row in rows):
            continue
        opening,prompt,reply = rows
        a,b,c = (order[row.block.id] for row in rows)
        if (not a or (b,c)!=(a+1,a+2) or any(row.before.strip() for row in rows)
                or prompt.after.strip() or reply.after.strip()):
            continue
        initial,resumed = opening.tag(),reply.tag()
        inspection = _body_source(blocks[a-1],manual)
        gaze = NAMED_INSPECTION.match(inspection) if inspection else None
        if (not initial or not resumed or not gaze
                or initial['actor'].casefold()!=resumed['actor'].casefold()
                or gaze['actor']==resumed['actor'].casefold()
                or not EXPECTATION_CONFIRMED.fullmatch(opening.words()) or not PUZZLED_REPLY.fullmatch(prompt.words())
                or not EXPANDS_EXPECTATION.search(reply.words(0)) or not SECOND_PERSON.search(reply.words(0))
                or not EXPANDS_EXPECTATION.search(reply.words())):
            continue
        names = named_roles(roles,scene)
        owners = addressed_owners(gaze['name'],names)
        if len(owners)!=1:
            continue
        owner, = owners
        for later in groups[i+3:i+7]:
            d = order[later[0]['parts'][0]['block']]
            if later[0]['scene']!=scene or d>c+9 or d+1>=len(blocks):
                break
            identified = speaker(later[0])
            if later[0].get('basis')!='explicit_reporting_clause':
                if identified not in (None,owner):
                    break
                continue
            if identified!=owner:
                break
            follow = _body_source(blocks[d+1],manual)
            understands = NAMED_UNDERSTANDING.match(follow) if follow else None
            if not understands or understands['actor']!=resumed['actor'].casefold():
                break
            partners = addressed_owners(understands['name'],names)
            if len(partners)!=1 or owner in partners:
                break
            partner, = partners
            assignments = [(lead[0],owner),(question[0],partner)]
            if (not compatible(roles[owner],resumed['actor'].casefold()) or not compatible(roles[partner],gaze['actor'])
                    or any(speaker(q) not in (None,who) or q['speaker'] not in (None,who)
                           or who in q.get('excluded_speakers',()) for q,who in assignments)
                    or any(speaker(q) not in (None,owner) for q in expanded)):
                break
            if proof:=_uninterrupted_proof(blocks[a-1:d+2],manual):
                yield [(q,who) for q,who in assignments if q['speaker'] is None and speaker(q) is None],proof
            break


def witnessed_considered_reply(groups, roles, blocks, order, speaker, *, manual=None):
    """Identify a considered reply and a discovery during the same speaker’s action."""
    for i,(question,rebuttal) in enumerate(pairwise(groups)):
        if (len(question),len(rebuttal))!=(2,2):
            continue
        scene = rebuttal[0]['scene']
        asked = _source_paragraph(question,scene,blocks,order,manual)
        reply = _source_paragraph(rebuttal,scene,blocks,order,manual)
        if not asked or not reply or any(row.before.strip() or row.after.strip() for row in (asked,reply)):
            continue
        a,b = order[asked.block.id],order[reply.block.id]
        if b!=a+1 or not asked.words(0).endswith('?') or not asked.words().endswith('?'):
            continue
        first,last = reply.parts
        named = NAMED_THOUGHTFUL_BITE.fullmatch(reply.text,first['end'],last['start'])
        tag = asked.tag()
        if (not named or not tag or POSSESSIVE[tag['actor'].casefold()]==named['possessive']
                or not RHETORICAL_REJOINDER.search(reply.words(0)) or not RECONSIDERS_ANSWER.search(reply.words())):
            continue
        owners = addressed_owners(named['name'],named_roles(roles,scene))
        if len(owners)!=1:
            continue
        owner, = owners
        actor = SUBJECT[named['possessive']]
        if (not compatible(roles[owner],actor) or any(speaker(q)==owner or q['speaker']==owner for q in question)
                or any(speaker(q) not in (None,owner) or q['speaker'] not in (None,owner)
                       or owner in q.get('excluded_speakers',()) for q in rebuttal)):
            continue
        if not (proof:=_uninterrupted_proof(blocks[a:b+1],manual)):
            continue
        if assignments:=[(q,owner) for q in rebuttal if speaker(q) is None and q['speaker'] is None]:
            yield assignments,proof
        if i+2>=len(groups) or len(groups[i+2])!=1 or b+3>=len(blocks):
            continue
        revealed = _source_paragraph(groups[i+2],scene,blocks,order,manual)
        if (not revealed or order[revealed.block.id]!=b+2 or revealed.before.strip() or revealed.after.strip()
                or not ANNOUNCES_CONTENTS.fullmatch(revealed.words())):
            continue
        search = _body_source(blocks[b+1],manual)
        extraction = _body_source(blocks[b+3],manual)
        reached = REACHES_INTO_CONTAINER.fullmatch(search) if search else None
        withdrew = TAKES_CONTENTS_OUT.match(extraction) if extraction else None
        found = revealed.quotes[0]
        if (not (reached and withdrew) or any(beat['actor'].casefold()!=actor for beat in (reached,withdrew))
                or speaker(found) is not None or found['speaker'] is not None or owner in found.get('excluded_speakers',())):
            continue
        if proof:=_uninterrupted_proof(blocks[a:b+4],manual):
            yield [(found,owner)],proof


def witnessed_echoed_term_questions(groups, roles, blocks, order, speaker, *, manual=None):
    """Keep a repeated printed term and the question it prompts with the named speaker."""
    for previous,questions,response in zip(groups,groups[1:],groups[2:]):
        if tuple(map(len,(previous,questions,response)))!=(1,2,1):
            continue
        listener = speaker(previous[0])
        if not listener or previous[0].get('basis')!='explicit_reporting_clause':
            continue
        scene = previous[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (previous,questions,response)]
        if any(row is None for row in rows):
            continue
        aside,inquiry,reply = rows
        a,b,c = (order[row.block.id] for row in rows)
        if ((b,c)!=(a+1,a+2) or inquiry.before.strip() or inquiry.after.strip() or reply.after.strip()
                or not inquiry.words().endswith('?') or not AFFIRMS_KNOWLEDGE.match(reply.words())):
            continue
        term = ECHOED_SOURCE_TERM.fullmatch(inquiry.words(0))
        first,last = inquiry.parts
        startled = NAMED_STARTLED_BEAT.fullmatch(inquiry.text,first['end'],last['start'])
        reaction = NAMED_INFORMED_REACTION.fullmatch(reply.before)
        if not term or not startled or not reaction or speaker(response[0]) not in (None,listener):
            continue
        echoed = {word.lower().removesuffix('s') for word in ECHO_WORDS.findall(term['term']) if len(word)>=4}
        elaborated = {word.lower().removesuffix('s') for word in ECHO_WORDS.findall(inquiry.words()) if len(word)>=4}
        if not echoed.intersection(elaborated):
            continue
        names = named_roles(roles,scene)
        owners = addressed_owners(startled['name'],names)
        if len(owners)!=1 or listener in owners or addressed_owners(reaction['name'],names)!={listener}:
            continue
        owner, = owners
        if (not compatible(roles[owner],SUBJECT[reaction['target']])
                or any(speaker(q) not in (None,owner) or q['speaker'] not in (None,owner)
                       or owner in q.get('excluded_speakers',()) for q in questions)):
            continue
        for start in range(a-1,max(-1,a-5),-1):
            source = _body_source(blocks[start],manual)
            if not source or any(mark in source for mark in '"“”'):
                break
            if re.search(r'\b'+re.escape(term['term'])+r'\b',source):
                if proof:=_uninterrupted_proof(blocks[start:c+1],manual):
                    yield [(q,owner) for q in questions if speaker(q) is None and q['speaker'] is None],proof
                break


def witnessed_capability_exchange(groups, roles, blocks, order, speaker, *, manual=None):
    """Keep the answer to a capability question with the previously named pair."""
    for i in range(len(groups)-3):
        questions,explanation,followup,answer = groups[i:i+4]
        if tuple(map(len,(questions,explanation,followup,answer)))!=(2,1,2,1):
            continue
        observer = speaker(questions[-1])
        prior = questions[-1].get('attribution_witness',{}).get('parts')
        if (not observer or not prior or any(speaker(q)!=observer or q.get('basis')!='verified_cast_report'
                                             for q in questions)):
            continue
        scene = questions[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (questions,explanation,followup,answer)]
        if any(row is None for row in rows):
            continue
        inquiry,initial_reply,capability,alternative = rows
        a,b,c,d = (order[row.block.id] for row in rows)
        if ((b,c,d)!=(a+1,a+2,a+3) or any(row.after.strip() for row in rows)
                or capability.before.strip()):
            continue
        informed = NAMED_INFORMED_REACTION.fullmatch(initial_reply.before)
        tag = capability.tag()
        shake = HEAD_SHAKE.fullmatch(alternative.before)
        last_question = re.split(r'[.!?]+[ \t]+',capability.words())[-1]
        if (not informed or not tag or not shake or not UNSURE_REPLY.fullmatch(capability.words(0))
                or not SHARED_INABILITY.search(capability.words()) or not ASKS_CAPABILITY.fullmatch(last_question)
                or not CONSIDERS_TRADE.search(alternative.words())):
            continue
        actor,partner = tag['actor'].casefold(),shake['actor'].casefold()
        if actor==partner or SUBJECT[informed['target']]!=actor or shake['possessive']!=POSSESSIVE[partner]:
            continue
        owners = addressed_owners(informed['name'],named_roles(roles,scene))
        if len(owners)!=1 or observer in owners:
            continue
        listener, = owners
        assignments = [(q,observer) for q in followup]+[(answer[0],listener)]
        if (not compatible(roles[observer],actor) or not compatible(roles[listener],partner)
                or speaker(explanation[0]) not in (None,listener)
                or any(speaker(q) not in (None,owner) or q['speaker'] not in (None,owner)
                       or owner in q.get('excluded_speakers',()) for q,owner in assignments)):
            continue
        start = min(order[p['block']] for p in prior)
        if proof:=_uninterrupted_proof(blocks[start:d+1],manual):
            yield [(q,owner) for q,owner in assignments if speaker(q) is None and q['speaker'] is None],proof


def witnessed_membership_request(groups, roles, blocks, order, speaker, *, manual=None):
    """Link an announced request and celebration using matching printed membership records."""
    for earlier,joining,celebrating in zip(groups,groups[1:],groups[2:]):
        if tuple(map(len,(earlier,joining,celebrating)))!=(1,2,2) or not (owner:=speaker(earlier[0])):
            continue
        scene = earlier[0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in (earlier,joining,celebrating)]
        if any(row is None for row in rows):
            continue
        alternative,announcement,accepted = rows
        a,b,c = (order[row.block.id] for row in rows)
        if (b!=a+2 or not 6<=c-b<=10 or announcement.before.strip() or announcement.after.strip()
                or accepted.before.strip()):
            continue
        shake = HEAD_SHAKE.fullmatch(alternative.before)
        offer = _body_source(blocks[a+1],manual)
        declined = DECLINES_SHARED_OFFER.search(offer) if offer else None
        first,last = announcement.parts
        gesture = REMEMBERING_GESTURE.fullmatch(announcement.text,first['end'],last['start'])
        if (not shake or not declined or not gesture or not REMEMBERS_MEMBERSHIP.search(announcement.words(0))
                or not REQUESTS_MEMBERSHIP.search(announcement.words()) or not announcement.words().endswith(('—','–','…','--'))):
            continue
        actor = shake['actor'].casefold()
        if (shake['possessive']!=POSSESSIVE[actor] or declined['listener']!=actor
                or declined['offerer'].casefold()==actor or declined['possessive']!=POSSESSIVE[actor]
                or gesture['actor'].casefold()!=actor or gesture['possessive']!=POSSESSIVE[actor]):
            continue
        records = [_body_source(block,manual) for block in blocks[b+1:c]]
        if any(text is None for text in records):
            continue
        request,prompt,decision,profile,*details,status = records
        membership = MEMBERSHIP_REQUEST.fullmatch(request)
        action = ACCEPTS_REQUEST_ACTION.fullmatch(decision)
        joined = GROUP_STATUS.fullmatch(status)
        if (not membership or not ACCEPTS_REQUEST_PROMPT.fullmatch(prompt) or not action
                or action['actor'].casefold()!=declined['offerer'].casefold() or profile!=membership['name']
                or not joined or normalize_name(joined['group'])!=normalize_name(membership['group'])
                or any(not PROFILE_FIELD.fullmatch(field) for field in details)):
            continue
        names = named_roles(roles,scene)
        requesters = addressed_owners(membership['name'],names)
        if not requesters:
            given = normalize_name(membership['name']).partition(' ')[0]
            requesters = {identifier for label,identifier in names.items() if normalize_name(label).partition(' ')[0]==given}
        if requesters!={owner}:
            continue
        first,last = accepted.parts
        smile = JOINS_WITH_A_SMILE.fullmatch(accepted.text,first['end'],last['start'])
        followthrough = accepted.after.strip().casefold()
        if (not smile or smile['actor'].casefold()!=actor
                or followthrough and not followthrough.startswith(actor+' ')
                or not CELEBRATES_JOINING.fullmatch(accepted.words(0)) or not MEMBERSHIP_PICKUP.search(accepted.words())
                or any(speaker(q) not in (None,owner) or q['speaker'] not in (None,owner)
                       or owner in q.get('excluded_speakers',()) for q in (*joining,*celebrating))):
            continue
        prior = earlier[0].get('attribution_witness',{}).get('parts',())
        start = min((order[p['block']] for p in prior),default=a)
        if proof:=_uninterrupted_proof(blocks[start:c+1],manual):
            yield [(q,owner) for q in (*joining,*celebrating) if speaker(q) is None and q['speaker'] is None],proof


def _continued_inspection_proof(blocks, start, stop, inspection, actor, manual):
    """Allow one chapter heading when a pronoun resumes inspection of the same object."""
    if any(block.role=='scene_break' or re.fullmatch(r'(?:\*\s*){3,}',block.source.strip())
           for block in blocks[start:stop]):
        return None
    seams = [i for i in range(start+1,stop)
             if blocks[i].chapter!=blocks[i-1].chapter or blocks[i].role=='heading' or heading(blocks[i])[0]]
    if not seams:
        return _uninterrupted_proof(blocks[start:stop],manual)
    if seams!=[inspection-1]:
        return None
    seam, = seams
    chapter = blocks[seam]
    text = visible_source(chapter)
    if (chapter.issue or heading(chapter)[1] or protected_ownership(chapter,{'start':0,'end':len(text)})
            or manual and manual.get(chapter.id)):
        return None
    for block in blocks[max(start,seam-3):seam]:
        body = _body_source(block,manual)
        focus = FOCUSES_ON_AN_OBJECT.match(body) if body else None
        if focus and focus['actor'].casefold()==actor:
            before = _uninterrupted_proof(blocks[start:seam],manual)
            after = _uninterrupted_proof(blocks[seam+1:stop],manual)
            if before and after:
                return before+_paragraph_proof((Paragraph(chapter,text,()),))+after
    return None


def witnessed_object_instruction(groups, roles, blocks, order, speaker, *, manual=None):
    """Track a named adviser and the observer asking what to do with an object."""
    for i in range(1,len(groups)-5):
        exchange = groups[i:i+6]
        if tuple(map(len,exchange))!=(2,1,1,1,1,1):
            continue
        scene = exchange[0][0]['scene']
        rows = [_source_paragraph(group,scene,blocks,order,manual) for group in exchange]
        if any(row is None for row in rows):
            continue
        arrival,question,instruction,echo,confirmation,acknowledgment = rows
        a = order[arrival.block.id]
        if ([order[row.block.id]-a for row in rows]!=list(range(6))
                or any(row.before.strip() for row in rows)
                or any(row.after.strip() for row in (arrival,question,instruction))):
            continue
        first,last = arrival.parts
        approach = NAMED_APPROACH_TO_HELP.fullmatch(arrival.text,first['end'],last['start'])
        step = QUERIES_NECESSARY_STEP.fullmatch(echo.words())
        persists = REPEATS_NECESSARY_STEP.match(confirmation.words())
        nod = MENTOR_NODS.fullmatch(confirmation.after)
        tag = acknowledgment.tag()
        if (not approach or not ASKS_FOR_USE.fullmatch(question.words()) or not NECESSARY_STEP.search(instruction.words())
                or not step or not persists or step['step'].casefold()!=persists['step'].casefold()
                or not CONFUSED_THOUGHT.fullmatch(echo.after) or not nod or not tag
                or not CONSIDERS_INSTRUCTION.fullmatch(acknowledgment.words())):
            continue
        verb = step['step'].casefold()
        stem = verb.removesuffix('e')
        related = {verb,stem+'ing',verb+'tion',verb+'ation',stem+'ion'}
        if not related.intersection(ECHO_WORDS.findall(instruction.words().casefold())):
            continue
        actor,partner = tag['actor'].casefold(),nod['actor'].casefold()
        owners = addressed_owners(approach['name'],named_roles(roles,scene))
        if actor==partner or len(owners)!=1:
            continue
        guide, = owners
        if not compatible(roles[guide],partner):
            continue
        for inspected in range(a-1,max(-1,a-7),-1):
            body = _body_source(blocks[inspected],manual)
            scan = INSPECTS_SAME_OBJECT.match(body) if body else None
            if scan and scan['actor'].casefold()==actor:
                break
        else:
            continue
        for prior in reversed(groups[max(0,i-7):i]):
            previous = order[prior[0]['parts'][0]['block']]
            if a-previous>27:
                break
            participants = {speaker(q) for q in prior}-{None,guide}
            if not participants:
                continue
            if len(participants)!=1:
                break
            asker, = participants
            anchor = next(q for q in prior if speaker(q)==asker)
            earlier = _source_paragraph(prior,anchor['scene'],blocks,order,manual)
            earlier_tag = earlier.tag() if earlier else None
            if (not compatible(roles[asker],actor) or anchor.get('basis')!='explicit_reporting_clause'
                    and (not earlier_tag or earlier_tag['actor'].casefold()!=actor)):
                break
            source = anchor.get('attribution_witness',{}).get('parts',())
            start = min((order[p['block']] for p in source),default=previous)
            proof = _continued_inspection_proof(blocks,start,a+6,inspected,actor,manual)
            if not proof:
                break
            assignments = [(row.quotes[0],who) for row,who in
                           ((question,asker),(instruction,guide),(echo,asker),(confirmation,guide),(acknowledgment,asker))]
            if (any(speaker(q) not in (None,guide) for q in arrival.quotes)
                    or any(speaker(q) not in (None,who) or q['speaker'] not in (None,who)
                           or who in q.get('excluded_speakers',()) for q,who in assignments)):
                break
            yield [(q,who) for q,who in assignments if speaker(q) is None and q['speaker'] is None],proof
            if i+7>=len(groups) or tuple(map(len,groups[i+6:i+8]))!=(1,2) or a+8>=len(blocks):
                break
            concern = _source_paragraph(groups[i+6],scene,blocks,order,manual)
            answer = _source_paragraph(groups[i+7],scene,blocks,order,manual)
            if (not concern or not answer or order[concern.block.id]!=a+7 or order[answer.block.id]!=a+8
                    or any(row.before.strip() or row.after.strip() for row in (concern,answer))):
                break
            face = _body_source(blocks[a+6],manual)
            expression = UNUSUAL_EXPRESSION.fullmatch(face) if face else None
            answered = answer.tag()
            turn = concern.quotes[0]
            if (not expression or expression['actor'].casefold()!=partner or expression['possessive']!=POSSESSIVE[partner]
                    or not answered or answered['actor'].casefold()!=partner
                    or not PUZZLED_REPLY.fullmatch(concern.words()) or not ADMITS_RESTRAINT.fullmatch(answer.words(0))
                    or not RESTRAINS_SPEECH.match(answer.words()) or any(speaker(q) not in (None,guide) for q in answer.quotes)
                    or speaker(turn) is not None or turn['speaker'] is not None or asker in turn.get('excluded_speakers',())):
                break
            if followthrough:=_uninterrupted_proof(blocks[a+6:a+9],manual):
                yield [(turn,asker)],proof+followthrough
            break


def witnessed_negotiation_dialogue(groups, roles, blocks, order, speaker, *, manual=None):
    """Use named reports and observed reactions to resolve the turns of an offer."""
    for before,current,after in zip(groups,groups[1:],groups[2:]):
        scene = current[0]['scene']
        lead,turn,reply = [_source_paragraph(group,scene,blocks,order,manual) for group in (before,current,after)]
        if not turn or not reply:
            continue
        a = order[lead.block.id] if lead else None
        b,c = (order[row.block.id] for row in (turn,reply))
        names = named_roles(roles,scene)
        owners = [(q,speaker(q)) for q in reply.quotes if q.get('basis')=='explicit_reporting_clause']
        verified_reply = {owner for _,owner in owners}-{None}
        if len(verified_reply)==1 and len(reply.quotes)==2:
            proposer, = verified_reply
            first,last = reply.parts
            next_tag = CONTINUES_NAMED_SPEECH.fullmatch(reply.text,first['end'],last['start'])
            if next_tag and addressed_owners(next_tag['first'] or next_tag['last'],names)=={proposer}:
                if (b>=3 and c==b+2 and len(turn.quotes)==2
                        and not turn.after.strip() and not turn.before.strip()):
                    first,last = turn.parts
                    tag = DIRECTED_SAID_TAG.fullmatch(turn.text,first['end'],last['start'])
                    spoken = _body_source(blocks[b+1],manual)
                    account = REFERS_TO_OWN_WORDS.match(spoken) if spoken else None
                    before_opening = _body_source(blocks[b-1],manual)
                    opener = NAMES_FIRST_SPEAKER.search(before_opening) if before_opening else None
                    introduction = _body_source(blocks[b-3],manual)
                    if tag and account and opener and introduction:
                        recipients = addressed_owners(tag['listener'],names)
                        first_name = normalize_name(opener['name'])
                        full = first_name+' '+normalize_name(roles[proposer]['label'])
                        if (len(recipients)==1 and proposer not in recipients and compatible(roles[proposer],tag['actor'].casefold())
                                and tag['actor'].casefold()==account['actor'].casefold()
                                and re.search(r'\b'+re.escape(full)+r'\b',introduction,re.I)
                                and all(speaker(q) in (None,proposer) and q['speaker'] in (None,proposer)
                                        and proposer not in q.get('excluded_speakers',()) for q in current)):
                            if proof:=_uninterrupted_proof(blocks[b-3:c+1],manual):
                                yield [(q,proposer) for q in current if speaker(q) is None and q['speaker'] is None],proof
                if (lead and (b,c)==(a+2,a+3) and len(lead.quotes)==len(turn.quotes)==1
                        and PRESENTS_TERMS.search(lead.words()) and ACKNOWLEDGES_TERMS.fullmatch(turn.words())):
                    acknowledgment = speaker(current[0])
                    ended = _body_source(blocks[a+1],manual)
                    if (acknowledgment and acknowledgment!=proposer and current[0].get('basis')=='explicit_reporting_clause'
                            and ended and (cadence:=FINISHES_PHRASE.fullmatch(ended))
                            and compatible(roles[proposer],cadence['actor'].casefold())
                            and speaker(before[0]) is None and before[0]['speaker'] is None
                            and proposer not in before[0].get('excluded_speakers',())):
                        if proof:=_uninterrupted_proof(blocks[a:c+1],manual):
                            yield [(before[0],proposer)],proof
        if (c==b+1 and len(turn.quotes)==2 and not turn.before.strip() and not turn.after.strip()
                and ADDITIONAL_POINT.fullmatch(turn.words()) and current[0].get('basis')=='explicit_reporting_clause'):
            proposer = speaker(current[0])
            first,last = turn.parts
            tag = RECALLS_LISTENER_ASIDE.fullmatch(turn.text,first['end'],last['start'])
            pointing = POINTS_AT_LISTENER.fullmatch(reply.before)
            continuation = current[-1]
            if (proposer and tag and pointing and tag['actor']!=tag['listener']
                    and tag['actor']==pointing['actor'].casefold() and addressed_owners(tag['name'],names)=={proposer}
                    and speaker(continuation) is None and continuation['speaker'] is None
                    and proposer not in continuation.get('excluded_speakers',())):
                if proof:=_uninterrupted_proof(blocks[b:c+1],manual):
                    yield [(continuation,proposer)],proof
        if (lead and (b,c)==(a+1,a+2) and len(lead.quotes)==len(turn.quotes)==1 and len(verified_reply)==1
                and DEFIES_OFFER.fullmatch(lead.words()) and CHALLENGES_REFUSAL.match(turn.words())
                and not turn.after.strip()):
            disbelief = NAMED_DISBELIEF.fullmatch(turn.before)
            opponent, = verified_reply
            if not disbelief or addressed_owners(disbelief['opponent'],names)!={opponent}:
                continue
            candidates = addressed_owners(disbelief['name'],names)
            if len(candidates)!=1 or opponent in candidates or speaker(before[0]) not in (None,opponent):
                continue
            proposer, = candidates
            if (not compatible(roles[proposer],disbelief['actor'].casefold()) or speaker(current[0]) is not None
                    or current[0]['speaker'] is not None or proposer in current[0].get('excluded_speakers',())):
                continue
            if proof:=_uninterrupted_proof(blocks[a:c+1],manual):
                yield [(current[0],proposer)],proof


def witnessed_explanations(groups, roles, blocks, order, speaker, *, manual=None):
    """Use complementary speech tags and confirmed questions to constrain a local exchange."""

    def load(group, scene):
        row = _source_paragraph(group,scene,blocks,order,manual)
        if row and any(q['mixed_delimiters'] for q in group):
            if len(group)!=2 or not row.tag() or row.after.strip():
                return None
        return row

    for i,(question,opening) in enumerate(pairwise(groups)):
        if len(question)!=1 or len(opening)!=1:
            continue
        asker,answerer = speaker(question[0]),speaker(opening[0])
        if not asker or not answerer or asker==answerer:
            continue
        scene = opening[0]['scene']
        start,first = load(question,scene),load(opening,scene)
        if (not start or not first or order[first.block.id]!=order[start.block.id]+1
                or start.before.strip() or start.after.strip() or not start.words().endswith('?')
                or not SECOND_PERSON.search(start.words()) or not (reaction:=EMBARRASSED_BEAT.fullmatch(first.before))
                or first.after.strip() or not FIRST_PERSON.search(first.words())):
            continue
        actor = reaction['subject'].casefold()
        partner = 'she' if actor=='he' else 'he'
        if not (compatible(roles[answerer],actor) and compatible(roles[asker],partner)):
            continue
        names = named_roles(roles,scene)
        if vocative(start.words(),names) not in (None,answerer):
            continue
        previous_kind,previous,prior_question = 'opening',first.words(),start.words()
        blocks_seen = [start,first]
        assignments = []
        tags = set()
        confirmed = 0
        for j in range(i+2,len(groups)):
            group = groups[j]
            row = load(group,scene)
            if not row or order[row.block.id]!=order[blocks_seen[-1].block.id]+1:
                break
            if not (kind:=_kind(row,previous_kind,previous,prior_question,actor,partner)):
                break
            owner,listener = (asker,answerer) if kind=='question' else (answerer,asker)
            chosen = [speaker(q) for q in group]
            if any(current not in (None,owner) or owner in q.get('excluded_speakers',())
                   or vocative(row.words(i),names) not in (None,listener)
                   for i,(q,current) in enumerate(zip(group,chosen,strict=True))):
                break
            blocks_seen.append(row)
            if tag:=row.tag():
                tags.add(tag['actor'].casefold())
            if kind!='silence':
                assignments.extend((q,owner) for q in group if speaker(q) is None)
                previous = row.words()
            if kind=='question':
                prior_question = previous
                if asker in chosen and tags=={actor,partner} and len(assignments)>confirmed:
                    yield assignments[confirmed:],_paragraph_proof(blocks_seen)
                    confirmed = len(assignments)
            previous_kind = kind


def group_fragments(fragments):
    """Group consecutive quotes without crossing their original paragraph boundaries."""
    return [tuple(group) for _, group in groupby(fragments, key=lambda quote: quote['parts'][0]['block'])]


@dataclass(frozen=True)
class ExchangeRule:
    since: int
    detect: Callable
    pronouns: tuple[str, ...] = ()
    source_only: bool = False


SUBJECT_PRONOUNS = ('he', 'she')
# Order is observable. The consumer can assign a speaker before the next
# proof checks the same fragments. Keep each caller's ownership policy there.
EXCHANGE_RULES = (
    ExchangeRule(173, witnessed_explanations),
    ExchangeRule(174, witnessed_conditions),
    ExchangeRule(175, witnessed_action_exchange, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(175, witnessed_named_resumption, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(176, witnessed_renewed_offer, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(177, witnessed_rephrased_request, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(178, witnessed_repeated_instruction, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(178, witnessed_question_after_display, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(179, witnessed_display_amount),
    ExchangeRule(180, witnessed_exchange_after_exit, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(181, witnessed_altered_form_dialogue, pronouns=(*SUBJECT_PRONOUNS, 'it')),
    ExchangeRule(182, witnessed_recalled_outcome),
    ExchangeRule(183, witnessed_search_realization, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(184, witnessed_guided_descent, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(185, witnessed_rescue_warning, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(186, witnessed_fainting_dialogue, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(187, witnessed_recovery_exchange),
    ExchangeRule(188, witnessed_prompted_repetition),
    ExchangeRule(189, witnessed_perception_exchange, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(190, witnessed_difficulty_question),
    ExchangeRule(191, witnessed_difficulty_followup, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(191, witnessed_clarified_expectation, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(192, witnessed_considered_reply),
    ExchangeRule(192, witnessed_echoed_term_questions),
    ExchangeRule(193, witnessed_capability_exchange, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(193, witnessed_membership_request),
    ExchangeRule(194, witnessed_object_instruction, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(197, witnessed_negotiation_dialogue, pronouns=SUBJECT_PRONOUNS),
    ExchangeRule(214, witnessed_commissioned_report_resumption, source_only=True),
    ExchangeRule(214, witnessed_named_report_after_pause, pronouns=SUBJECT_PRONOUNS, source_only=True),
)


def witnessed_exchanges(fragments, roles, blocks, order, speaker, revision, *, manual=None, saved_analysis=False):
    """Share paragraph grouping and expose each rule's lazy proofs in order."""
    groups = group_fragments(fragments)
    for rule in EXCHANGE_RULES:
        if revision >= rule.since and not (saved_analysis and rule.source_only):
            yield rule.pronouns, rule.detect(groups, roles, blocks, order, speaker, manual=manual)
