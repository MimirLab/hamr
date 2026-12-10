"""Identify turns whose speaker is established by the exchange around them."""
import re

from .boundaries import sentence_spans
from .cast_attribution import REPORTING_WITNESS
from .cast_sequence import ACKNOWLEDGMENT, ASKS_WHAT_HAPPENED, REPORT, assignments, bare
from .dialogue_actions import NAMED_OUTCRY
from .dialogue_context import addressed_owners, compatible
from .dialogue_continuity import verified_parts
from .dialogue_identity import PERSON_TOKEN, scene_scope
from .dialogue_reactions import gap, started_by
from .spoken_forms import number


NAME = rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}'
SEES_REMAINS = re.compile(
    rf'(?:Then )?(?P<name>{NAME}) saw where (?:he|she|they) (?:was|were) looking[—–]and turned\.[ \t]+'
    r'(?P<subject>He|She) saw the (?:first|nearest) pile of (?:ash|dust),? and gasped\.[ \t]*')
GRIEF_WHISPER = re.compile(r'[ \t]*(He|She) whispered\.[ \t]*')
GRIEF_PAUSE = re.compile(r'For a (?:second|moment) (he|she) just stood there in shock\.[ \t]+'
                         r'Then (?:he|she) sank (?:slowly )?to (?:his|her) knees\.')
GATHERS_REMAINS = re.compile(r'(He|She) reached out a trembling hand, grasped a handful of (?:dust|ash)'
                            r'[—–]it slipped between (?:his|her) fingers\.[ \t]*')
MORE_REMAINS = re.compile(
    r'[ \t]*(He|She) croaked\.[ \t]+\1 turned[—–]and saw the next (?:ash|dust) pile\.'
    r'[ \t]+\1 choked\.[ \t]*')
CALLS_NAMES = re.compile(r"(?:[A-Z][A-Za-z’'-]+![ \t]*){1,6}")
HEARD_PAIN = re.compile(
    r'(?:Sure enough, |Then )?(?P<listener>he|she) heard a (?:sharp |pained )?(?:cry|howl)[—–][ \t]*')
REPEATED_CRIES = re.compile(r'(?:And (?:he|she) did\.[ \t]+)?Again and again[—–]cries of[ \t]*')
CRY_ECHO = re.compile(r'[ \t]+echoed (?:down|over|across|through) [a-z ]{3,50}\.')
PAIN_SOUND = re.compile(r'(?:A+R*G?H+|G+A+H+|H+R*N+G+|U+R*G+H+|O+W+)!')
HURTS_OPPONENT = re.compile(
    rf'Now that (?:he|she) was hurting (?:the (?:guy|man|woman)|him|her)'
    rf'(?:[—–][^"“”\r\n.!?]{{6,85}}[—–]|,[ \t]+)(?:he|she)[’\x27]d expected (?P<name>{NAME}) to '
    r'(?:slow down|back off|retreat|pull back)\b')
LOUD_PAIN_RESPONSE = re.compile(
    rf'But (?P<injured>{NAME}) was (?:just )?too (?:angry|furious) to care\.[ \t]+'
    rf'(?P<listener>{NAME}) watched (?:the (?:guy|man|woman)|him|her) [^"“”\r\n.!?]{{10,135}}\.[ \t]+'
    r'(?P<victim>He|She) [a-z ]{3,32}with pain, let out a (?:howl|cry|shriek)[—–]')
INJURED_SPEAKER = re.compile(
    rf'(?:^|[.!?][ \t]+)(?P<name>{NAME}) goggled; (?:his|her) eyes bulged; (?:his|her) mouth hung open, '
    r'choking,[^"“”\r\n.!?]{0,80}\b(?:he|she) went (?:shriek|scream)ing, flying\b')
INJURED_STOPS = re.compile(r'(He|She) (?:flopped|slid|rolled|tumbled) to a halt\b[^.!?\r\n]{0,60}\.')
INJURED_RISES = re.compile(
    rf'(?P<opponent>{NAME}) (?:marched|strode|walked) after (?:him|her)\.[ \t]+'
    r'Somehow, (?P<subject>he|she) managed to prop (?:himself|herself) up (?:to|on) (?:his|her) elbows[—–]')
INJURED_CROAK = re.compile(
    r'[ \t]*(he|she) croaked, blood (?:dribbling|dripping|running) out (?:of )?[^"“”\r\n]{10,145}\.'
    r'[ \t]+But \1 clung onto hope\.[ \t]*')
OPPONENT_STRIKES = re.compile(
    rf'(?P<name>{NAME}) (?:punted|kicked|struck|hit) (?:him|her) in the head again\.[ \t]+'
    r'(?:He|She) (?:shrieked|screamed|cried out)\.')
REPORTER = r'(?:said|asked|called|cried|whispered|mumbled|muttered|replied|answered)'
DESCRIPTION = r'boy|girl|man|woman|child|stranger'
DESCRIBED_REPORT = re.compile(
    rf'[ \t]+(?:the (?P<subject>{DESCRIPTION}) {REPORTER}|{REPORTER} the (?P<inverted>{DESCRIPTION}))'
    r'(?:, [a-z -]{3,40})?\.[ \t]*',re.I)
NAMED_TAG = re.compile(rf'[ \t]+(?i:{REPORTER}) (?P<name>{NAME})(?: [a-z]+ly)?\.[ \t]*')
NAME_AWAKES = re.compile(
    r'[ \t]+(?:yawned and got up|woke up|stirred|sat up)(?:, [^.!?]{3,60})?\.[ \t]+'
    rf'(?:He|She) [^.!?]{{0,50}}\b(?:saw|noticed|spotted) (?P<listener>{NAME})[^.!?]{{0,40}}\.[ \t]+'
    r'(?:He|She) (?:beamed|smiled|grinned)\.')
WELLBEING = re.compile(r"(?:are )?you (?:okay|ok|all right|alright)\?",re.I)
RELIEF = re.compile(r"you(?:['’]re| are) (?:okay|ok|all right|alright|safe|alive)!",re.I)
AFFIRMS = re.compile(r'(?:yes|yeah|yep|yup|mhm+|mm+h?m*|of course|okay|all right)[,.!…]',re.I)
NODS = re.compile(r'[ \t]+(?:(?:swallowed|sighed) and )?nodded(?: [a-z]+ly)?(?:, still [a-z]+ing)?\.[ \t]*')
SHAKES = re.compile(
    rf'(?:But )?[Tt]he (?P<kind>{DESCRIPTION}) (?:just )?shook (?:his|her) head'
    r'(?: and [a-z]+ed)?(?:, and (?:when|then) [^.!?]{3,85})?\.[ \t]*')
PRESS_ON = re.compile(r'\bwe (?:have|need|ought) to (?:keep|go|carry|move|press|continue)\b',re.I)
DETERMINATION = re.compile(r'[ \t]*(?:And )?(?:he|she) (?:was|looked|seemed) '
                           r'(?:full of determination|determined|resolved)(?: again)?\.[ \t]*',re.I)
STARES = re.compile(r'[ \t]+(?:had been|was) (?:staring|looking|gazing) at (?:him|her)'
                     r'[^.!?]{0,70}\.[ \t]+(?:The (?:boy|girl|man|woman)|He|She) '
                     r'(?:flinched|blinked|started|jumped)\.[ \t]*')
LOOKS_OVER = re.compile(r'\b(?:looked over|glanced over|turned to look)\.[ \t]*$',re.I)
DISMISSES = re.compile(r'(?:it[’\x27]s )?(?:nothing|never mind)[.!]',re.I)
FINDS = re.compile(r'\b(?:it was|(?:came back and )?found|spotted|saw|noticed)[ \t]+$',re.I)
FOUND_AT_WORK = re.compile(
    r'(?:, (?:tugging|pulling|working|digging|reaching|straining|pushing)\b[^.!?]{2,100}\.'
    r'| in (?:a bit of )?a daze\.)'
    r'(?:[ \t]+(?:It|He|She|Nothing)\b[^.!?]{1,115}\.){0,3}[ \t]*')
READINESS = re.compile(r'(?:are )?you ready\?',re.I)
READY_REPLY = re.compile(r"\b(?:(?:I['’]ll |I will )?be right there|I['’]m coming|ready|let['’]s go)[.!]",re.I)
PROCEEDS_TOGETHER = re.compile(r'They (?:kept on|continued|walked on|set off|went on)\b[^.!?]{0,90}\.')
INSTRUCTS_TO_LEAVE = re.compile(r"\b(?:I need you to|please|you have to|you must) (?:run|leave|go)\b",re.I)
REJECTS_LEAVING = re.compile(r"\bI (?:won['’]t|can['’]t|will not) leave you\b|\bI['’]m staying too\b",re.I)
REFUSES = re.compile(r'[ \t]+(?:He|She) shook (?:his|her) head(?: [a-z]+ly)?\.[ \t]*')
BAFFLED = re.compile(r'[ \t]+(?:still )?(?:looked|seemed|was) (?:baffled|puzzled|confused|perplexed)\.[ \t]*')
PUZZLED_SOUND = re.compile(r'(?:huh|heh|eh|hmm)\?',re.I)
REPEATED_REACTION = re.compile(r'[ \t]+(?:He|She) (?:said|asked) again\.[ \t]*')
PRESSES_FOR_CLARITY = re.compile(r'(?:(?:…|\.\.\.)[ \t]*)?what\?',re.I)
ECHOED_REPLY = re.compile(r'[ \t]+(?P<subject>he|she) (?:said (?:it )?again|repeated(?: it)?)\.[ \t]*',re.I)
REACTS_TO_REPEAT = re.compile(r'[ \t]+(?:blinked|stared|gaped|looked) at (?P<other>him|her)'
                             r'(?:, (?:stunned|startled|surprised|baffled|puzzled))?\.',re.I)
OUTCRY_CONNECTIVE = re.compile(r'[ \t]*(?:(?:And|But) [ \t]*)?')
STARTLED_MOVEMENT = re.compile(
    r'[ \t]*(?:Then[ \t]+)?(?P<subject>he|she) (?:flinched|flailed|recoiled|'
    r'staggered|stumbled|jerked back|fell)'
    r'(?: (?:backward|sideways|back|down)|(?: and (?:fell|staggered|stumbled))?'
    r' (?:into|onto|over|on|against|off) [^.!?;“”"\n]{1,65})?\.[ \t]*',re.I)
DIRECTED_REACTION = re.compile(r'[ \t]*(?:Then[ \t]+)?(?P<subject>he|she) '
                               r'(?:pouted|scowled|glared|frowned|grinned|smiled) at (?P<other>him|her)\.[ \t]*',re.I)
OCCURRENCE_QUESTION = re.compile(
    r"(?:[^!.?\n]{1,25}![ \t]+)?how(?:['’]d| (?:did|could)) you (?:know|hear|see|notice|spot|find)\b"
    r"[^.!?\n]{0,55}\b(?:I|me|my)\b[^.!?\n]{0,55}\?",re.I)
QUIET_REPLY = re.compile(r'(?:…|\.{3})')
GREETING_INTERJECTION = re.compile(r'(?:pfft|hmph|hmm|ugh|ah)[.!]',re.I)
GREETING_GESTURE = re.compile(
    r'[ \t]*(?P<subject>he|she) (?:blew|brushed|pushed|swept|tucked) (?:a (?:strand|lock) of )?hair '
    r'(?:out of|away from|behind) (?P<possessive>his|her) (?:face|eyes|ear)'
    r'(?: and (?:grinned|smiled|frowned|smirked))?\.[ \t]*',re.I)
GREETING_RESUMPTION = re.compile(r'(?:(?:…|\.{3})[ \t]*)?(?:anyway|well|so)[.,!][ \t]+',re.I)
GREETING_QUESTION = re.compile(r"\bhow(?:['’]ve| have| are) you(?: been| doing)?\b[^.!?\n]{0,50}\?$",re.I)
RETURNED_GREETING = re.compile(r'(?:mm+\.[ \t]+)?(?:me too|so have I|I have too)[.!]',re.I)
INTERRUPTING_ARRIVAL = re.compile(
    rf'(?:At that (?:point|moment)|Just then|Then),?[ \t]+(?P<entrant>{NAME}) '
    r'(?:emerged|stepped|came) from behind (?P<other>him|her)\.[ \t]+'
    rf'(?:And |Then )?(?P<actor>{NAME}) (?:gasped|blinked|started|turned|stiffened)\.')
GREETING_PERSPECTIVE = re.compile(
    r"[ \t]+(?:(?:was|wasn['’]t) (?:especially |particularly )?interested|wanted|planned|thought|considered)\b"
    r'[^.!?\n]{1,110}[.!?][^\n]{0,360}',re.I)
GREETING_ASIDE = re.compile(r'After that,[ \t]+[^\n]{1,160}',re.I)
TURNS_TO_GREETER = re.compile(
    r'(?P<focus>he|she) (?:stilled|paused|stopped)\.[ \t]*\n'
    r'(?P=focus) (?:felt|sensed|heard) something (?:coming|moving|creeping|approaching) (?:up )?behind '
    r'(?P<other>him|her)\.[^\n]{0,130}\n'
    r'(?P=focus) (?:whirled|spun|turned) around(?:, [^.!?\n]{1,55})?\.',re.I)
INSPECTS_ENTRANT = re.compile(
    rf'(?i:[ \t]*(?P<speaker>he|she) said\.[ \t]+(?P=speaker) (?:came up close and )?'
    rf'(?:looked at|inspected|examined) (?P<other>him|her)(?:, [a-z]+ing)?,? and )'
    rf'(?P<entrant>{NAME}) (?i:blinked|flinched|shifted|stared)\.[ \t]*')
ASKS_ABOUT_ENTRANT = re.compile(
    rf'(?i:[ \t]*(?P<speaker>he|she) (?:looked|glanced) (?:up |back |over )?at )'
    rf'(?P<listener>{NAME})\.[ \t]*')
WHERE_FROM = re.compile(r"where(?:['’]d| did) you (?:get|find|meet) (?P<other>him|her)\?",re.I)
TEASES_THE_ENTRANT = re.compile(rf'(?P<subject>He|She) winked (?:back )?at (?P<name>{NAME})\.[ \t]*')
SELF_INTRODUCES = re.compile(rf'(?i:I[’\x27]m|I am) (?P<name>{NAME})[.!]')
INTRODUCTORY_GESTURE = re.compile(
    rf'[ \t]*said (?P<name>{NAME})(?: [a-z]+ly)?\.[ \t]+(?P<subject>He|She) '
    r'(?:held out|put out|offered|extended) (?P<possessive>a|his|her) hand\.[ \t]*')
ASKS_TO_BORROW = re.compile(rf'(?P<subject>He|She) turned (?:back )?to (?P<name>{NAME})\.[ \t]*')
BORROWING_REQUEST = re.compile(r'Can I (?:have|take|borrow) (?P<object>him|her)(?: for (?:a while|the day))?\?',re.I)
AGREES_TO_BORROWING = re.compile(r'(?:…|\.{3})?(?:sure|okay|all right)[.!?]',re.I)
TURNS_TO_THE_COMPANION = re.compile(
    rf'[ \t]*(?P<possessive>His|Her) (?:grin|smile) turned (?:mischievous|playful)\. '
    rf'To (?P<name>{NAME})[—–][ \t]*')
INVITES_ALONG = re.compile(r'You[’\x27]re coming with me\.|Why don[’\x27]t you come with me\?',re.I)
INTENDED_CARE = re.compile(
    rf'(?P<listener>{NAME}) sensed (?P<subject>he|she) wanted to take (?P<companion>{NAME}) under (?P<possessive>his|her) wing\b')
UNCERTAIN_CONSENT = re.compile(
    rf'(?P<name>{NAME}) still wasn[’\x27]t sure what was going on, but (?P<subject>he|she) '
    r'just went with it\.[ \t]*')
PUTS_AN_ARM_AROUND = re.compile(
    r'(?P<subject>He|She) (?:looped|put|wrapped) an arm (?:over|around) '
    r'the (?:boy|girl|child)[’\x27]s shoulders?\.[ \t]*')
ADDRESSES_OTHER = re.compile(rf'To (?P<name>{NAME})[—–][ \t]*')
PROMISES_TO_RETURN = re.compile(r"\bI[’\x27]ll (?:give|bring|take) (?P<object>him|her) back\b",re.I)
SEES_THEM_OFF = re.compile(rf'(?P<name>{NAME}) (?:shrugged|nodded)\.')
LEAVES_WITH_COMPANION = re.compile(
    rf'[ \t]+(?P<subject>He|She) (?:dragged|led|took) (?P<name>{NAME}) (?:off|away)\.')
PARTING_GREETING = re.compile(r'(?:see ?ya|see you|bye|goodbye)(?: then| later)?[.!]',re.I)
SURPRISED_ELAPSED = re.compile(r"It(?:['’]s| has) been (?:like |only |just )?[^.!?\n]{4,60}[.!]",re.I)
RECOGNIZES_CONFUSION = re.compile(r"[ \t]+didn['’]t understand\.[ \t]+[^“”\"\n]{3,90}\bconfusion\.[ \t]*",re.I)
COST_REPORT = re.compile(
    rf'[ \t]+(?i:said|admitted|conceded) (?P<seller>{NAME})'
    r'(?:, (?:coughing|sighing|shrugging|frowning|wincing))?\.[ \t]*')
PRICE_REVISION = re.compile(
    r"(?:^|[.!?][ \t]+)(?:it(?:['’]s| is) (?:really |actually )?(?:only|just)|make it) "
    r'(?P<amount>[^.!?\n]{1,38})\.$',re.I)
PRICE_CONCESSION = re.compile(
    r"(?:fine|all right)(?:, (?:fine|then))?[.!][ \t]+you (?:caught|got) me\.[ \t]+"
    r'(?P<amount>[^.!?\n]{1,38})\.',re.I)
WATCHES_SELLER = re.compile(r'[ \t]+(?:stared|looked|gazed) at (?:him|her)\.')
KEEPS_WATCHING_SELLER = re.compile(r'[ \t]+kept (?:staring|looking|gazing) at (?:him|her)\.')
SETTLED_PRICE = re.compile(
    r'(?:(?:Eventually|Finally),?[ \t]+they[ \t]+|They[ \t]+(?:(?:eventually|finally)[ \t]+)?)'
    r'(?:settled|agreed) on (?P<amount>[^.!?\n]{1,38})\.')
PRICE_WORDS = re.compile(r'\b(?:price|cost)\b',re.I)
PRICE_VALUES = {number(value):value for value in range(1,1000)}
LOOKS_WORRIED = re.compile(r'[ \t]+(?:looked|glanced|stared) at (?:him|her), '
                            r'(?:worried|anxious|nervous|afraid)\.[ \t]*')
OFFERS_SUPPORT = re.compile(r"\byou(?:['’]ve| have) got this\b|\bgood luck\b|\bI believe in you\b",re.I)
THUMBS_UP = re.compile(rf'[ \t]*(?:He|She) gave (?P<listener>{NAME}) a thumbs[ -]up\.'
                       r'(?:[ \t]+(?:He|She) (?:was|seemed|looked) [^.!?]{3,100}\.)?[ \t]*')
PAUSE = re.compile(r'[ \t]*(?:A (?:short |brief )?pause|A moment passed)\.[ \t]*')
THINKS_IT_OVER = re.compile(r'[ \t]+(?:chewed on (?:the|that) thought|thought (?:it|that) over|'
                             r'considered (?:it|that))(?: [a-z]+ly)?\.[ \t]*')
MILD_AGREEMENT = re.compile(r"(?:I guess so|I suppose so|perhaps|maybe)(?:[.!…]|\.{3})",re.I)
THINKING_VERB = r'(?i:supposed|thought|figured|reasoned|reckoned)'
APPROVING_THOUGHT = re.compile(
    rf'(?:(?i:yeah|yes|well)(?:[,.]|…|\.{3})[ \t]+)?(?P<name>{NAME}) (?P<verb>{THINKING_VERB}) '
    r'(?i:(?:it|that|this) (?:did make|makes|made) sense)\.[ \t]*')
HYPOTHETICAL_THOUGHT = re.compile(
    r"(?P<subject>he|she)(?:['’]d| would) (?:be|feel|have) [^.!?;:“”\"\n]{1,65}?"
    r'\bif [^.!?;:“”\"\n]{4,110}\.[ \t]*',re.I)
RESUMED_THOUGHT = re.compile(
    rf'[ \t]*[^.!?;:…“”"\n]{{4,80}},[ \t]+(?P<name>{NAME}) (?P<verb>{THINKING_VERB})(?=[,.;…]|$)')
CONCEDES = re.compile(
    r'(?:…|\.{3})?[ \t]*(?:all right|alright|okay|fair enough|I understand)[ \t]*(?:\.|!|…|\.{3})',re.I)
ADDRESSED_APPEAL = re.compile(
    r'(?:(?:how (?:can|could|do)|can|could|would) you (?:ask|expect|want) me to '
    r'[^.!?;:“”"\n]{3,100})\?',re.I)
APPEALER_REACTION = re.compile(
    rf'(?:(?i:but at that|at that|but then|then),?[ \t]+)?(?P<name>{NAME})[’\x27]s '
    r'(?:anger|grief|frustration|voice) (?:spiked|flared|surged|rose|shook|broke)\.')
NAMED_QUESTION = re.compile(r'[ \t]+(?:frowned|blinked|paused|raised an eyebrow|looked surprised)\.[ \t]*')
REPRISES_QUESTION = re.compile(r'(?:you do|you are|you can|you will|you did|is that so|really)\?',re.I)
SELF_COMPARISON = re.compile(r"\b(?:I'm|I’m|I am) not [^.!?]{2,45}\b(?:like you|as you)\b",re.I)
REASSURES = re.compile(r'\b(?:you (?:can|could|will)|you[’\x27]ll be able to)\b',re.I)
GASPS = re.compile(r'[ \t]+(?:gasped|coughed|choked|took a breath)\b[^.!?]{0,125}\.[ \t]+'
                   r'(?:He|She) (?:just )?felt (?:pure |a rush of |a surge of )?(?:joy|relief)\.[ \t]*')
CRIES_OUT = re.compile(r'[ \t]+(?P<actor>he|she) (?:cried|called|shouted|yelled|exclaimed)'
                        r'(?:[,.!]|\b)',re.I)
COMES_BEHIND = re.compile(r'[ \t]+(?:came|ran|stepped|stood|moved) (?:up )?behind'
                            r'(?: (?:him|her|them))?(?:, [^.!?]{2,60})?\.[ \t]*')
CHEERS = re.compile(r'[ \t]+(?:got the drill|understood|caught the hint)\.[ \t]+'
                     r'(?:He|She) (?:moved|went|stepped|scampered|walked) off to the side\.[ \t]+'
                     r'(?:There |Then )?(?:he|she) gave (?:a little |a brief )?wave, '
                     r'(?:ready|about|eager) to cheer(?:lead)?\.[ \t]*',re.I)
CHEERING = re.compile(r"(?:go|come on|you show|show (?:him|her|them|['’]em)|you can do)\b[^!?]{1,75}!",re.I)
REPEATED_VOICE = re.compile(
    r'[ \t]+(?:hyperventilating|panting|gasping|shivering)(?:, [^.!?]{1,90})?\.[ \t]+'
    r'(?:He|She) (?:was going|kept saying|was repeating)[ \t]*')
REPEATED_WORD = re.compile(r'([^\W\d_][^\W\d_]{1,16})(?:[ \t]*\1){2,}[.!?]?',re.I)
OVER_AND_OVER = re.compile(r'[ \t]+(?:over and over|again and again|repeatedly)\.[ \t]*')
SELF_WHISPER = re.compile(r'[ \t]+(?:he|she) (?:whispered|muttered|mumbled) to (?:himself|herself)\.[ \t]*')
REQUESTS_TRUST = re.compile(r'\b(?:need you to|want you to|please) trust me\b',re.I)
BREATH_CUE = re.compile(r'\b(?:close your eyes|slowly|deep breaths?)\b',re.I)
BREATH_RHYTHM = re.compile(r'\bin[.!… ]+[ \t]*out\b',re.I)
VOICED_COMFORT = re.compile(r"\bvoice was (?:wrapping|washing|flowing) [^.!?]{1,80}\.[ \t]+"
                            rf'[^.!?]{{1,70}}\b(?P<name>{NAME})[’\x27]s\b')
SAY_IT = re.compile(r'(?:say (?:it|that)|repeat (?:it|that|after me)(?: again)?)[.!]',re.I)
SAY_IT_AGAIN = re.compile(r'(?:say it (?:again|like you mean it)|(?:say it )?louder|again)[.!]',re.I)
TAG_QUESTION = re.compile(r"(?P<statement>[^.!?]{5,90}),[ \t]+(?:won['’]t|don['’]t|aren['’]t|can['’]t|will) we\?",re.I)
LOOKS_UP_EMOTIONAL = re.compile(r'[ \t]+When [ \t]*$')
EMOTIONAL_LOOK = re.compile(r'[ \t]+looked up(?: again)?, (?:his|her) eyes were (?:a little |still )?(?:watery|wet|full of tears)\.')
GIVES_REST = re.compile(r'\b(?:you can rest|go to sleep|(?:get|take) some rest)\b',re.I)
NODS_AND_SAGS = re.compile(
    rf'[ \t]+[Tt]he (?P<kind>{DESCRIPTION}) nodded\.[ \t]+Then (?:he|she) (?:slumped|collapsed|sagged)\b'
    r'[^.!?]{0,75}\.[ \t]*',re.I)
NAMED_REACTION = re.compile(r'[ \t]+(?:beamed|smiled|grinned|blinked|nodded)\b',re.I)


def named_before(sequence,pos,scene,row,pattern,*,lead=None):
    if row:
        for start,end,role in sequence.subjects(pos,scene):
            at_onset = start==0 if lead is None else lead.search(row.before,0,start)
            if at_onset and pattern.fullmatch(row.before,end):
                return role


def reported_name(sequence,scene,row):
    if row and (tag:=NAMED_TAG.fullmatch(row.after)):
        return sequence.names(scene).get(tag['name'])


def report_after_observation(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if (not row or row.before.strip() or not (tag:=DESCRIBED_REPORT.fullmatch(row.after))
            or row.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    former = sequence.owner(row)
    label = 'the '+(tag['subject'] or tag['inverted']).casefold()
    if not former or sequence.roles[former]['label'].casefold()!=label:
        return
    prior = sequence.text(pos-1)
    if not prior or sequence.turns.get(pos-1):
        return
    sighted = {role for start,end,role in sequence.subjects(pos-1,scene)
               if FINDS.search(prior,0,start) and FOUND_AT_WORK.fullmatch(prior,end)}
    if len(sighted)!=1 or former in sighted:
        return
    owner, = sighted
    if proof:=sequence.proof(pos-1,pos,scene,{owner,former}):
        yield assignments(owner,row),proof,{row.quotes[0]['id']}

    asks = sequence.row(pos+1,scene,1)
    reply = sequence.row(pos+2,scene,1)
    asker = reported_name(sequence,scene,asks) or sequence.owner(asks)
    if (asker and asker!=owner and READINESS.fullmatch(asks.words()) and bare(reply)
            and READY_REPLY.search(reply.words()) and PROCEEDS_TOGETHER.fullmatch(sequence.text(pos+3) or '')
            and (proof:=sequence.proof(pos-1,pos+3,scene,{owner,asker,former}))):
        yield assignments(owner,reply),proof,set()


def answers_wellbeing(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    asks = sequence.row(pos-1,scene,1)
    if not asks or not row or row.after.strip() or not WELLBEING.fullmatch(asks.words()) or not AFFIRMS.fullmatch(row.words()):
        return
    owner = named_before(sequence,pos,scene,row,NODS)
    asker = reported_name(sequence,scene,asks)
    if not owner or not asker or owner==asker:
        return
    if proof:=sequence.proof(pos-1,pos,scene,{owner,asker}):
        yield assignments(owner,row),proof,set()

    motion = SHAKES.fullmatch(sequence.text(pos+2) or '')
    resumed = sequence.row(pos+3,scene,2)
    if (motion and resumed and not resumed.before.strip() and REPORT.fullmatch(gap(resumed))
            and PRESS_ON.search(resumed.words(0)) and DETERMINATION.fullmatch(resumed.after)
            and not any(sequence.turns.get(i) for i in (pos+1,pos+2))):
        roles = sequence.names(scene)
        described = roles.get('the '+motion['kind'])
        if proof:=sequence.proof(pos-1,pos+3,scene,{owner,asker,described}):
            yield assignments(owner,resumed),proof,set()


def flinches_at_question(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    question = sequence.row(pos-1,scene,1)
    if (not row or row.after.strip() or not DISMISSES.fullmatch(row.words()) or not question
            or question.after.strip() or not ASKS_WHAT_HAPPENED.fullmatch(question.words())
            or not LOOKS_OVER.search(question.before)):
        return
    owner = named_before(sequence,pos,scene,row,STARES)
    asker = sequence.owner(question)
    if owner and owner!=asker and (proof:=sequence.proof(pos-1,pos,scene,{owner,asker})):
        yield assignments(owner,row),proof,set()


def refuses_addressed_instruction(sequence,pos,scene):
    row = sequence.row(pos,scene,2)
    if not row or row.before.strip() or row.after.strip() or row.words(0).casefold()!='no!':
        return
    former = sequence.speaker(row.quotes[0])
    if not former or scene_scope(sequence.roles[former])!=scene or not REJECTS_LEAVING.search(row.words()):
        return
    tag, gesture = gap(row).split('.',1) if '.' in gap(row) else ('','')
    if not DESCRIBED_REPORT.fullmatch(tag+'.') or not REFUSES.fullmatch(gesture):
        return
    command = sequence.row(pos-1,scene,2)
    if (not command or command.quotes[0].get('basis')!='explicit_reporting_clause'
            or not INSTRUCTS_TO_LEAVE.search(command.words())):
        return
    owner = sequence.names(scene).get(command.words(0).strip(',.!?'))
    commander = sequence.speaker(command.quotes[0])
    if owner and commander and owner not in (commander,former):
        if proof:=sequence.proof(pos-1,pos,scene,{owner,commander,former}):
            yield assignments(owner,row),proof,{q['id'] for q in row.quotes}


def asks_for_clarification(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if not bare(row) or not ASKS_WHAT_HAPPENED.fullmatch(row.words()):
        return
    baffled = sequence.row(pos-1,scene,1)
    explanation = sequence.row(pos+1,scene,1)
    corrected = sequence.row(pos+2,scene,2)
    lead = sequence.row(pos-2,scene,2)
    if (not baffled or not bare(explanation) or not corrected or not lead
            or not PUZZLED_SOUND.fullmatch(baffled.words()) or not REPEATED_REACTION.fullmatch(baffled.after)
            or not SURPRISED_ELAPSED.fullmatch(explanation.words())
            or corrected.words(0).casefold() not in ('no,','no.','no!')
            or lead.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    owner = sequence.speaker(lead.quotes[0])
    listener = named_before(sequence,pos-1,scene,baffled,BAFFLED)
    if (not owner or not listener or owner==listener
            or named_before(sequence,pos+2,scene,corrected,RECOGNIZES_CONFUSION)!=owner):
        return
    if proof:=sequence.proof(pos-2,pos+2,scene,{owner,listener}):
        yield assignments(owner,row),proof,set()


def answers_a_worried_partner(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if not row or row.after.strip() or not row.words().endswith('?'):
        return
    owner = named_before(sequence,pos,scene,row,LOOKS_WORRIED)
    answer = sequence.row(pos+1,scene,1)
    support = sequence.row(pos+2,scene,3)
    if (not owner or not bare(answer) or not AFFIRMS.fullmatch(answer.words()) or not support
            or support.before.strip() or not PAUSE.fullmatch(gap(support))
            or not ACKNOWLEDGMENT.fullmatch(support.words(1)) or not OFFERS_SUPPORT.search(support.words())):
        return
    a,b = support.parts[1:]
    gesture = THUMBS_UP.fullmatch(support.text,a['end'],b['start'])
    if not gesture or not re.fullmatch(r'[ \t]+(?:he|she) (?:called|said|shouted)\.[ \t]*',support.after):
        return
    listener = sequence.names(scene).get(gesture['listener'])
    if listener and listener!=owner and (proof:=sequence.proof(pos,pos+2,scene,{owner,listener})):
        yield [*assignments(owner,row,support),*assignments(listener,answer)],proof,set()


def wakes_and_recognizes(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    wake = sequence.text(pos-1)
    if not bare(row) or not wake or not RELIEF.fullmatch(row.words()) or sequence.turns.get(pos-1):
        return
    answer = sequence.row(pos+1,scene,2)
    if not answer or not AFFIRMS.fullmatch(answer.words(0)) or answer.quotes[0].get('basis')!='explicit_reporting_clause':
        return
    listener = sequence.speaker(answer.quotes[0])
    for start,end,owner in sequence.subjects(pos-1,scene):
        if (re.fullmatch(r'(?:Hours|Minutes|Moments|A little while) later,[ \t]*',wake[:start])
                and (beat:=NAME_AWAKES.fullmatch(wake,end))
                and sequence.names(scene).get(beat['listener'])==listener and listener!=owner
                and (proof:=sequence.proof(pos-1,pos+1,scene,{owner,listener}))):
            yield assignments(owner,row),proof,set()


def explains_own_comparison(sequence,pos,scene):
    row = sequence.row(pos,scene,2)
    if (not row or row.before.strip() or row.after.strip() or not REPORT.fullmatch(gap(row))
            or not AFFIRMS.fullmatch(row.words(0)) or not SELF_COMPARISON.search(row.words())):
        return
    reflect = sequence.row(pos+2,scene,1)
    reassurance = sequence.row(pos+1,scene,1)
    asking = sequence.row(pos-1,scene,1)
    lead = sequence.row(pos-2,scene,1)
    if (not reflect or reflect.before.strip() or not MILD_AGREEMENT.fullmatch(reflect.words())
            or not bare(reassurance) or not REASSURES.match(reassurance.words())
            or not asking or not REPRISES_QUESTION.fullmatch(asking.words()) or not bare(lead)):
        return
    listener = named_before(sequence,pos-1,scene,asking,NAMED_QUESTION)
    names = sequence.names(scene)
    owner = next((owner for start,end,owner in sequence.subjects(pos+2,scene)
                  if not reflect.after[:start-reflect.parts[-1]['end']].strip()
                  and THINKS_IT_OVER.fullmatch(reflect.text,end)),None)
    if (owner and listener and owner!=listener and names.get(re.split(r'[?!,.]',lead.words(),1)[0])==listener
            and (proof:=sequence.proof(pos-2,pos+2,scene,{owner,listener}))):
        yield [*assignments(owner,row,reflect),*assignments(listener,asking,reassurance)],proof,set()


def voice_after_action(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if not row or not row.before.strip() or not row.words().endswith('!'):
        return
    report = CRIES_OUT.match(row.after)
    if report:
        owner = named_before(sequence,pos,scene,row,GASPS)
        addressee = sequence.names(scene).get(row.words()[:-1])
        if owner and addressee and owner!=addressee:
            if proof:=sequence.proof(pos,pos,scene,{owner,addressee}):
                yield assignments(owner,row),proof,set()
            return

        owner = named_before(sequence,pos,scene,row,COMES_BEHIND,lead=re.compile(r'[.!?][ \t]+$'))
        if owner:
            names_before = {role for start,end,role in sequence.subjects(pos,scene)
                            if start<row.parts[0]['start'] and end<=len(row.before)}
            if (len(names_before)==2 and re.fullmatch(r'[ \t]+(?:he|she) (?:cried|shouted|called|yelled)\.',row.after)
                    and compatible(sequence.roles[owner],report['actor']) and
                    (proof:=sequence.proof(pos,pos,scene,names_before))):
                yield assignments(owner,row),proof,set()
    elif not row.after.strip() and CHEERING.fullmatch(row.words()):
        owner = named_before(sequence,pos,scene,row,CHEERS,lead=re.compile(r'(?:At this point |Then )?$'))
        if owner and (proof:=sequence.proof(pos,pos,scene,{owner})):
            yield assignments(owner,row),proof,set()


def repeats_out_loud(sequence,pos,scene):
    row = sequence.row(pos,scene,3)
    if (not row or row.after.strip() or not REPEATED_WORD.fullmatch(row.words(0))
            or not OVER_AND_OVER.fullmatch(gap(row))):
        return
    second,last = row.parts[1:]
    if not SELF_WHISPER.fullmatch(row.text,second['end'],last['start']):
        return
    owner = named_before(sequence,pos,scene,row,REPEATED_VOICE,lead=FINDS)
    call = sequence.row(pos+1,scene,2)
    if not owner or not call or call.quotes[0].get('basis')!='explicit_reporting_clause':
        return
    observer = sequence.speaker(call.quotes[0])
    if (observer and observer!=owner and sequence.names(scene).get(call.words(0).rstrip(',.!'))==owner
            and (proof:=sequence.proof(pos,pos+1,scene,{owner,observer}))):
        yield assignments(owner,row),proof,set()


def coaches_breathing(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if (not row or row.after.strip() or not BREATH_CUE.search(row.words()) or not BREATH_RHYTHM.search(row.words())):
        return
    listener = named_before(sequence,pos,scene,row,NODS)
    consent = sequence.row(pos-1,scene,1)
    hears = sequence.text(pos+1)
    if not listener or not bare(consent) or not REQUESTS_TRUST.search(consent.words()) or not hears:
        return
    voice = VOICED_COMFORT.search(hears)
    owner = sequence.names(scene).get(voice['name']) if voice else None
    if owner and owner!=listener and (proof:=sequence.proof(pos-1,pos+1,scene,{owner,listener})):
        yield assignments(owner,consent,row),proof,set()


def phrase(text):
    words = re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?",text.casefold())
    normalized = ' '.join(words).replace('’',"'").replace("we're","we are").replace('gonna','going to')
    return re.sub(r'^(we are) \1\b',r'\1',normalized)


def rehearses_affirmation(sequence,pos,scene):
    second_prompt = sequence.row(pos,scene,1)
    if not second_prompt or second_prompt.after.strip() or not SAY_IT_AGAIN.fullmatch(second_prompt.words()):
        return
    prompter = named_before(sequence,pos,scene,second_prompt,NAMED_QUESTION)
    opening,ready,prompt,first,second,challenge,yes,commitment,finish = (
        sequence.row(pos+delta,scene,1) for delta in (-4,-3,-2,-1,1,2,3,4,5))
    if (not prompter or not bare(opening) or not ready or ready.after.strip() or not AFFIRMS.fullmatch(ready.words())
            or not bare(prompt) or not SAY_IT.fullmatch(prompt.words()) or not bare(first) or not bare(second)
            or not bare(challenge) or not (ask:=TAG_QUESTION.fullmatch(challenge.words()))
            or not bare(yes) or not AFFIRMS.fullmatch(yes.words()) or not bare(commitment)
            or not finish or finish.before.strip() or not AFFIRMS.fullmatch(finish.words())
            or phrase(second.words()) not in {phrase(sentence) for sentence in re.split(r'[.!?]+',opening.words())}
            or not phrase(commitment.words()).startswith(phrase(ask['statement']))
            or phrase(first.words())!=phrase(second.words())):
        return
    listener = named_before(sequence,pos-3,scene,ready,NODS)
    if not listener or listener==prompter:
        return
    if not any(role==listener and LOOKS_UP_EMOTIONAL.search(finish.text,finish.parts[0]['end'],start)
               and EMOTIONAL_LOOK.match(finish.text,end) for start,end,role in sequence.subjects(pos+5,scene)):
        return
    if proof:=sequence.proof(pos-4,pos+5,scene,{prompter,listener}):
        yield [*assignments(listener,first,second,yes,finish),
               *assignments(prompter,prompt,challenge,commitment)],proof,set()


def accepts_rest(sequence,pos,scene):
    row = sequence.row(pos,scene,1)
    if (not row or row.before.strip() or not re.fullmatch(r'(?:un|uh-huh|mm+|mhm|okay|yeah|yes)[.!]',row.words(),re.I)):
        return
    beat = NODS_AND_SAGS.match(row.after)
    permission = sequence.row(pos-1,scene,1)
    reacts = sequence.row(pos-2,scene,1)
    if not beat or not bare(permission) or not GIVES_REST.search(permission.words()) or not reacts or reacts.before.strip():
        return
    owner = next((role for start,end,role in sequence.subjects(pos-2,scene)
                  if not reacts.text[reacts.parts[-1]['end']:start].strip() and NAMED_REACTION.match(reacts.text,end)),None)
    described = sequence.names(scene).get('the '+beat['kind'])
    others = {role for _,_,role in sequence.subjects(pos,scene) if role not in (owner,described)}
    if owner and len(others)<=1 and (proof:=sequence.proof(pos-2,pos,scene,{owner,described,*others})):
        yield assignments(owner,row),proof,set()


def replies_to_repeated_acknowledgment(sequence,pos,scene):
    """Hear the listener's question between two confirmed copies of the speaker's answer."""
    reaction = sequence.row(pos,scene,1)
    if not bare(reaction) or not PRESSES_FOR_CLARITY.fullmatch(reaction.words()):
        return
    lead = sequence.row(pos-1,scene,2)
    repeat = sequence.row(pos+1,scene,2)
    if (not lead or not repeat or lead.before.strip() or lead.after.strip() or repeat.before.strip()
            or lead.quotes[0].get('basis')!='explicit_reporting_clause' or not lead.words(0).endswith(',')
            or not ACKNOWLEDGMENT.fullmatch(lead.words()) or phrase(lead.words())!=phrase(repeat.words(0))):
        return
    speaker = sequence.speaker(lead.quotes[0])
    listener = sequence.names(scene).get(lead.words(0)[:-1].strip())
    tag = ECHOED_REPLY.fullmatch(gap(repeat))
    if (not speaker or not listener or listener==speaker or not tag
            or sequence.speaker(lead.quotes[1]) not in (None,speaker)
            or any(sequence.speaker(q) not in (None,speaker) for q in repeat.quotes)
            or not compatible(sequence.roles[speaker],tag['subject'].casefold())):
        return
    after = sequence.text(pos+2)
    other = {'he':'him','she':'her'}[tag['subject'].casefold()]
    if not after or not any(role==listener and not after[:start].strip()
                           and (beat:=REACTS_TO_REPEAT.match(after,end)) and beat['other'].casefold()==other
                           for start,end,role in sequence.subjects(pos+2,scene)):
        return
    if proof:=sequence.proof(pos-1,pos+2,scene,{speaker,listener}):
        yield assignments(listener,reaction),proof,set()


def questions_after_a_startled_outcry(sequence,pos,scene):
    """Attach a directed question to the actor whose startled motion precedes it."""
    row = sequence.row(pos,scene,1)
    if (not row or row.after.strip() or row.quotes[0]['mixed_delimiters']
            or not OCCURRENCE_QUESTION.fullmatch(row.words())):
        return
    sentences = [entry['text'] for entry in sentence_spans(row.before)]
    if not 2<=len(sentences)<=4:
        return
    opening = sentences[0]
    outcry = NAMED_OUTCRY.fullmatch(opening,OUTCRY_CONNECTIVE.match(opening).end())
    reaction = DIRECTED_REACTION.fullmatch(sentences[-1])
    if not outcry or not reaction:
        return
    subject = reaction['subject'].casefold()
    for sentence in sentences[1:-1]:
        movement = STARTLED_MOVEMENT.fullmatch(sentence)
        if not movement or movement['subject'].casefold()!=subject:
            return
    actor = sequence.names(scene).get(outcry['actor'])
    if actor and compatible(sequence.roles[actor],subject):
        if proof:=sequence.proof(pos,pos,scene,{actor}):
            yield assignments(actor,row),proof,set()


def greeting_after_silence(sequence,pos,scene,*,confirm_addressee=False,continue_introduction=False):
    """Follow the same speaker across the listener's silent beat and answered greeting."""
    row = sequence.row(pos,scene,2)
    if (not row or not bare(row) or not GREETING_INTERJECTION.fullmatch(row.words(0))
            or not GREETING_RESUMPTION.match(row.words()) or not GREETING_QUESTION.search(row.words())):
        return
    quiet = sequence.row(pos-1,scene,1)
    prior = sequence.row(pos-2,scene,1)
    if (not bare(quiet) or not QUIET_REPLY.fullmatch(quiet.words()) or not prior
            or prior.quotes[0].get('basis')!='verified_cast_report' or not prior.quotes[0].get('attribution_witness')):
        return
    speaker = sequence.owner(prior)
    final = list(sentence_spans(prior.before))
    motion = DIRECTED_REACTION.fullmatch(final[-1]['text']) if final else None
    bridge = GREETING_GESTURE.fullmatch(gap(row))
    if (not speaker or not motion or not bridge or motion['subject'].casefold()!=bridge['subject'].casefold()
            or bridge['possessive'].casefold()!={'he':'his','she':'her'}[motion['subject'].casefold()]):
        return
    if proof:=sequence.proof(pos-2,pos,scene,{speaker}):
        yield assignments(speaker,row),proof,set()
    if sequence.owner(row)!=speaker:
        return
    answer = sequence.row(pos+1,scene,1)
    continues = sequence.row(pos+2,scene,1)
    if (not bare(answer) or not ACKNOWLEDGMENT.fullmatch(answer.words()) or not bare(continues)
            or not RETURNED_GREETING.match(continues.words()) or not continues.words().rstrip().endswith(('—','–','--'))):
        return
    arrival = sequence.text(pos+3)
    if not arrival or sequence.scenes.get(sequence.blocks[pos+3].id)!=scene or sequence.turns.get(pos+3):
        return
    introduction = INTERRUPTING_ARRIVAL.match(arrival)
    names = sequence.names(scene)
    if (not introduction or names.get(introduction['actor'])!=speaker
            or not (entrant:=names.get(introduction['entrant'])) or entrant==speaker):
        return
    actors = {speaker,sequence.owner(answer)}
    if proof:=sequence.proof(pos-2,pos+2,scene,actors):
        yield assignments(speaker,continues),[*proof,*verified_parts((sequence.blocks[pos+3],))],set()
    if confirm_addressee and sequence.owner(continues)==speaker:
        yield from greeting_addressee(sequence,pos,scene,answer,speaker,entrant,motion,introduction,
                                       continue_introduction=continue_introduction)


def greeting_addressee(sequence,pos,scene,answer,speaker,entrant,motion,introduction,*,continue_introduction=False):
    """Bind the reply when the focal listener is also the person asked about the entrant."""
    beats = [sequence.text(index) for index in range(pos-5,pos-2)]
    if not all(beats) or any(sequence.turns.get(index) for index in range(pos-5,pos-2)):
        return
    reaction = TURNS_TO_GREETER.fullmatch('\n'.join(beat.strip() for beat in beats))
    if not reaction:
        return
    other = {'he':'him','she':'her'}[reaction['focus'].casefold()]
    if any(match['other'].casefold()!=other for match in (motion,introduction,reaction)):
        return
    first = pos-6
    if GREETING_ASIDE.fullmatch((sequence.text(first) or '').strip()) and not sequence.turns.get(first):
        first -= 1
    listener = started_by(sequence,first,scene,GREETING_PERSPECTIVE)
    if not listener or listener in (speaker,entrant) or sequence.turns.get(first):
        return
    if not sequence.proof(first,pos-3,scene,{listener}):
        return

    looks = sequence.row(pos+4,scene,1)
    asks = sequence.row(pos+5,scene,1)
    if not looks or looks.before.strip() or not asks or asks.after.strip():
        return
    inspection = INSPECTS_ENTRANT.fullmatch(looks.after)
    address = ASKS_ABOUT_ENTRANT.fullmatch(asks.before)
    question = WHERE_FROM.match(asks.words())
    if not inspection or not address or not question:
        return
    names = sequence.names(scene)
    if (names.get(inspection['entrant'])!=entrant or names.get(address['listener'])!=listener
            or inspection['other'].casefold()!=question['other'].casefold()
            or any(match['speaker'].casefold()!=motion['subject'].casefold() for match in (inspection,address))
            or not compatible(sequence.roles[listener],reaction['focus'].casefold())
            or not compatible(sequence.roles[entrant],{'him':'he','her':'she'}[question['other'].casefold()])
            or any(sequence.owner(row) not in (None,speaker) for row in (looks,asks))):
        return
    if proof:=sequence.proof(first,pos+5,scene,{speaker,listener,entrant}):
        yield assignments(listener,answer),proof,set()
        if continue_introduction:
            yield assignments(speaker,looks,asks),proof,()
            if (tease:=sequence.row(pos+6,scene,1)) and not tease.after.strip():
                if ((wink:=TEASES_THE_ENTRANT.fullmatch(tease.before)) and names.get(wink['name'])==entrant
                        and wink['subject'].casefold()==motion['subject'].casefold()
                        and tease.words().casefold() in ('just kidding.','only kidding.')
                        and (extra:=sequence.proof(pos+4,pos+6,scene,{speaker,listener,entrant}))):
                    yield assignments(speaker,tease),[*proof,*extra[-1:]],()


def borrows_an_introduced_companion(sequence,pos,scene):
    """Follow the listener changes specified by a greeting, a request and a promise to return."""
    request = sequence.row(pos,scene,1)
    if (not request or request.after.strip() or not (borrowed:=BORROWING_REQUEST.fullmatch(request.words()))
            or not (address:=ASKS_TO_BORROW.fullmatch(request.before))):
        return
    greeter = sequence.row(pos-2,scene,2)
    companion = sequence.row(pos-1,scene,1)
    assent = sequence.row(pos+1,scene,1)
    invitation = sequence.row(pos+2,scene,2)
    if (not greeter or not companion or not bare(assent) or not invitation or not bare(invitation)
            or not AGREES_TO_BORROWING.fullmatch(assent.words())
            or not INVITES_ALONG.match(invitation.words())
            or invitation.words(0).casefold() not in ('awesome.','great.','perfect.','awesome!','great!','perfect!')
            or not (greeter_name:=SELF_INTRODUCES.fullmatch(greeter.words()))
            or not (child_name:=SELF_INTRODUCES.fullmatch(companion.words()))
            or not (gesture:=INTRODUCTORY_GESTURE.fullmatch(gap(greeter)))
            or not (turn:=TURNS_TO_THE_COMPANION.fullmatch(gap(invitation)))):
        return
    names = sequence.names(scene)
    borrower = names.get(greeter_name['name'])
    child = names.get(child_name['name'])
    listener = names.get(address['name'])
    subject = address['subject'].casefold()
    possessive = 'his' if subject=='he' else 'her'
    companion_pronoun = 'he' if borrowed['object']=='him' else 'she'
    if (not all((borrower,child,listener)) or len({borrower,child,listener})!=3 or names.get(turn['name'])!=child
            or names.get(gesture['name'])!=borrower or gesture['subject'].casefold()!=subject
            or gesture['possessive'] not in ('a',possessive)
            or not compatible(sequence.roles[borrower],subject)
            or not compatible(sequence.roles[child],companion_pronoun)
            or turn['possessive'].casefold()!=possessive
            or greeter.quotes[0]['speaker']!=borrower or companion.quotes[0]['speaker']!=child
            or any(row.quotes[0].get('basis')!='explicit_reporting_clause' for row in (greeter,companion))):
        return
    care = INTENDED_CARE.match(sequence.text(pos+3) or '')
    agrees = sequence.row(pos+4,scene,1)
    arm = sequence.row(pos+5,scene,1)
    returns = sequence.row(pos+6,scene,1)
    parting = sequence.row(pos+8,scene,1)
    if (not care or names.get(care['listener'])!=listener or names.get(care['companion'])!=child
            or care['subject']!=subject or care['possessive']!=possessive
            or not agrees or not arm or not returns or not parting
            or not (consent:=UNCERTAIN_CONSENT.fullmatch(agrees.before)) or names.get(consent['name'])!=child
            or consent['subject']!=companion_pronoun
            or agrees.words().casefold() not in ('okay!','okay.','all right!','sure!')
            or not (contact:=PUTS_AN_ARM_AROUND.fullmatch(arm.before)) or contact['subject'].casefold()!=subject
            or not (turn_back:=ADDRESSES_OTHER.fullmatch(returns.before)) or names.get(turn_back['name'])!=listener
            or not (promise:=PROMISES_TO_RETURN.search(returns.words())) or promise['object']!=borrowed['object']
            or not PARTING_GREETING.fullmatch(parting.words())
            or any(row.after.strip() for row in (agrees,arm,returns)) or parting.before.strip()
            or not (depart:=LEAVES_WITH_COMPANION.fullmatch(parting.after)) or names.get(depart['name'])!=child
            or depart['subject'].casefold()!=subject
            or not (ack:=SEES_THEM_OFF.fullmatch(sequence.text(pos+7) or '')) or names.get(ack['name'])!=listener):
        return
    # The final movement is a departure, so verify its printed paragraph
    # after checking that the preceding exchange stays within the scene.
    if proof:=sequence.proof(pos-2,pos+7,scene,{borrower,child,listener}):
        yield (assignments(borrower,request,invitation,arm,returns,parting)
               +assignments(listener,assent)+assignments(child,agrees)),[*proof,*verified_parts((parting.block,))],()


def price_amount(text):
    amount = ' '.join(text.casefold().replace('-',' ').split())
    return int(amount) if re.fullmatch(r'[1-9][0-9]{0,5}',amount) else PRICE_VALUES.get(amount)


def lowers_price_after_silence(sequence,pos,scene):
    """Keep successive price concessions with the named seller."""
    concession = sequence.row(pos,scene,1)
    if not bare(concession) or not (lower:=PRICE_CONCESSION.fullmatch(concession.words())):
        return
    previous = sequence.row(pos-2,scene,2)
    if (not bare(previous) or previous.quotes[0].get('basis')!='explicit_reporting_clause'
            or not (report:=COST_REPORT.fullmatch(gap(previous)))
            or not (revision:=PRICE_REVISION.search(previous.words()))):
        return
    seller = sequence.names(scene).get(report['seller'])
    buyer = started_by(sequence,pos-1,scene,KEEPS_WATCHING_SELLER)
    if (not seller or not buyer or seller==buyer or buyer!=started_by(sequence,pos-3,scene,WATCHES_SELLER)
            or sequence.speaker(previous.quotes[0])!=seller
            or sequence.speaker(previous.quotes[1]) not in (None,seller)):
        return
    following = sequence.text(pos+1)
    if (not following or sequence.turns.get(pos+1) or not (settled:=SETTLED_PRICE.match(following))
            or not PRICE_WORDS.search(following,settled.end())
            or not any(owner==seller for _,_,owner in sequence.subjects(pos+1,scene))):
        return
    final, offer, earlier = map(price_amount,(settled['amount'],lower['amount'],revision['amount']))
    if (all(amount is not None for amount in (final,offer,earlier)) and final<=offer<earlier
            and (proof:=sequence.proof(pos-3,pos+1,scene,{buyer,seller}))):
        yield assignments(seller,concession),proof,set()


def answers_from_reflection(sequence,pos,scene):
    """Use the same named perspective on both sides of a spoken concession."""
    reply = sequence.row(pos,scene,1)
    if not reply or reply.before.strip() or not CONCEDES.fullmatch(reply.words()):
        return
    context = sequence.text(pos-1)
    if (not context or sequence.turns.get(pos-1) or not (lead:=APPROVING_THOUGHT.match(context))
            or not (coda:=RESUMED_THOUGHT.match(reply.after)) or lead['verb'].casefold()!=coda['verb'].casefold()):
        return
    names = sequence.names(scene)
    thinker = names.get(lead['name'])
    if not thinker or names.get(coda['name'])!=thinker:
        return
    tail = context[lead.end():]
    if tail and (not (hypothesis:=HYPOTHETICAL_THOUGHT.fullmatch(tail))
                 or not compatible(sequence.roles[thinker],hypothesis['subject'].casefold())):
        return

    count = len(sequence.turns.get(pos-2,()))
    appeal = sequence.row(pos-2,scene,count) if 1<=count<=3 else None
    if not appeal or not ADDRESSED_APPEAL.fullmatch(appeal.words()):
        return
    caller = sequence.speaker(appeal.quotes[-1])
    first = pos-2
    if caller is None:
        first = pos-3
        text = sequence.text(first)
        if not text or sequence.turns.get(first) or not (reaction:=APPEALER_REACTION.match(text)):
            return
        caller = names.get(reaction['name'])
    if (not caller or caller==thinker
            or any(sequence.speaker(quote) not in (None,caller) for quote in appeal.quotes)):
        return
    before = sequence.proof(first,pos-2,scene,{caller,thinker})
    after = sequence.proof(pos,pos,scene,{caller,thinker})
    if before and after and sequence.scenes.get(sequence.blocks[pos-1].id)==scene:
        yield assignments(thinker,reply),[*before,*verified_parts((sequence.blocks[pos-1],)),*after],set()



NAMED_LISTENER_BEAT = re.compile(
    rf'(?P<actor>{NAME}) (?:(?:just|merely|only) )?(?:blinked|stared|hesitated)'
    r'(?: at (?:him|her|them))?\.')
OBSERVES_LISTENER = re.compile(
    r"(?:(?:…|\.{3})[ \t]*)?you (?:don['’]t|do not|haven['’]t|have not) "
    r'(?:know|understand|recognize|recognise|realize|realise|remember)\b[^.!?]{1,95}[,.?]',re.I)
POLAR_REPLY = re.compile(r'(?:no|yes|yeah|nope|yep)[.!]',re.I)
GROUP_LOOKS = re.compile(r'They (?:all )?(?:stared|looked|gazed) (?:[a-z]+ly )?at (?P<listener>him|her)\.')
SPEAKER_RECOILS = re.compile(r'(?P<actor>He|She) (?:winced|flinched|hesitated)\.[ \t]*')
SELF_CORRECTION = re.compile(r'(?:(?:…|\.{3})[ \t]*)?(?:never[ \t]*mind|sorry|I mean)[.,!]',re.I)


def answers_after_a_witnessed_restart(sequence,pos,scene):
    """Read a short answer by the named listener whose reaction prompted the question."""
    reply = sequence.row(pos,scene,1)
    if not bare(reply) or not POLAR_REPLY.fullmatch(reply.words()):
        return
    question = sequence.row(pos-1,scene,1)
    count = len(sequence.turns.get(pos-3,()))
    cutoff = sequence.row(pos-3,scene,count) if count in (1,2) else None
    bridge = sequence.text(pos-2)
    if (not question or question.before.strip() or not cutoff or not bare(cutoff)
            or not cutoff.quotes[-1]['mixed_delimiters'] or not cutoff.text.rstrip().endswith('“')
            or sequence.turns.get(pos-2) or not bridge or not (motion:=NAMED_LISTENER_BEAT.fullmatch(bridge))
            or not OBSERVES_LISTENER.fullmatch(question.words())
            or question.quotes[0].get('basis')!='explicit_reporting_clause'):
        return
    listener = sequence.names(scene).get(motion['actor'])
    asker = sequence.owner(question)
    if (listener and asker and listener!=asker and sequence.owner(reply) in (None,listener)
            and all(sequence.speaker(q) in (None,asker) for q in cutoff.quotes)
            and (count==1 or cutoff.quotes[0].get('basis')=='explicit_reporting_clause'
                 and sequence.speaker(cutoff.quotes[0])==asker)
            and (proof:=sequence.proof(pos-3,pos,scene,{asker,listener}))):
        yield assignments(listener,reply),proof,set()


def corrects_own_words_after_a_group_reaction(sequence,pos,scene):
    """Resume a named speaker's words after listeners react to that speaker."""
    reply = sequence.row(pos,scene,1)
    if (not reply or reply.after.strip() or not reply.quotes[0]['mixed_delimiters']
            or not (beat:=SPEAKER_RECOILS.fullmatch(reply.before)) or not SELF_CORRECTION.match(reply.words())):
        return
    initial = sequence.row(pos-2,scene,2)
    bridge = sequence.text(pos-1)
    if (not initial or not bare(initial) or not any(quote['mixed_delimiters'] for quote in initial.quotes)
            or initial.quotes[0].get('basis')!='explicit_reporting_clause'
            or sequence.turns.get(pos-1) or not bridge or not (gaze:=GROUP_LOOKS.fullmatch(bridge))):
        return
    pronoun = {'him':'he','her':'she'}[gaze['listener']]
    speaker = sequence.owner(initial)
    if (speaker and pronoun==beat['actor'].casefold() and compatible(sequence.roles[speaker],pronoun)
            and sequence.owner(reply) in (None,speaker)
            and (proof:=sequence.proof(pos-2,pos,scene,{speaker}))):
        yield assignments(speaker,reply),proof,set()

def surrounding_tagged_turn(sequence, pos, step, scene):
    index = pos+step
    prose = set()
    if not sequence.turns.get(index):
        between = sequence.text(index)
        if not between or REPORTING_WITNESS.search(between):
            return None
        prose.update(actor for _,_,actor in sequence.subjects(index,scene))
        index += step
    group = sequence.turns.get(index,())
    if not group or any(q['scene']!=scene for q in group):
        return None
    closest = group[0] if step>0 else group[-1]
    actor = sequence.speaker(closest)
    if (actor and all(sequence.speaker(q) in (None,actor) for q in group)
            and any(sequence.speaker(q)==actor and q.get('basis') in
                    ('explicit_reporting_clause','verified_cast_report') for q in group)):
        return index,actor,prose


def answers_between_tagged_turns(sequence, pos, scene):
    """Use a named beat when the same reported speaker brackets the turn."""
    row = sequence.row(pos,scene,1)
    if not row or row.after.strip():
        return
    quote, = row.quotes
    actor = sequence.speaker(quote)
    candidates = quote.get('candidates',())
    if (not actor or quote.get('basis')!='contextual_speaker' or len(candidates)!=1
            or candidates[0]['speaker']!=actor):
        return
    start = len(row.before)-len(row.before.lstrip())
    if not row.before.rstrip().endswith('.') or re.search(r'[.!?]',row.before.rstrip()[:-1]):
        return
    if not any(evidence['kind']=='adjacent_action' and evidence['source']['block']==row.block.id
               and evidence['source']['start']==start for evidence in candidates[0]['evidence']):
        return
    before = surrounding_tagged_turn(sequence,pos,-1,scene)
    after = surrounding_tagged_turn(sequence,pos,1,scene)
    if (before and after and before[1]==after[1]
            and (proof:=sequence.proof(before[0],after[0],scene,{actor,before[1]}|before[2]|after[2]))):
        yield assignments(actor,row),proof,set()


def calls_out_to_fallen_companions(sequence,pos,scene):
    first = sequence.row(pos,scene,2)
    last = sequence.row(pos+2,scene,3)
    if (not first or not last or first.after.strip() or last.after.strip()
            or not (named:=SEES_REMAINS.fullmatch(first.before))
            or not all(re.fullmatch(r'no(?:\.{3}|…|!)',first.words(i),re.I) for i in range(2))
            or not (pause:=GRIEF_PAUSE.fullmatch(sequence.text(pos+1) or ''))
            or not (gather:=GATHERS_REMAINS.fullmatch(last.before))
            or not all(CALLS_NAMES.fullmatch(last.words(i)) for i in range(3))):
        return
    a,b = first.parts
    x,y,z = last.parts
    whisper = GRIEF_WHISPER.fullmatch(first.text,a['end'],b['start'])
    more = MORE_REMAINS.fullmatch(last.text,x['end'],y['start'])
    subject = named['subject'].casefold()
    if (not whisper or not more or any(m[1].casefold()!=subject for m in (whisper,pause,gather,more))
            or last.text[y['end']:z['start']].strip() not in ('Then the next, and the next—','Then the next—')):
        return
    owners = addressed_owners(named['name'],sequence.names(scene))
    if len(owners)==1:
        owner, = owners
        if compatible(sequence.roles[owner],subject) and (proof:=sequence.proof(pos,pos+2,scene,{owner})):
            yield assignments(owner,first,last),proof,()


def identifies_the_voice_in_pain(sequence,pos,scene):
    first,last = sequence.row(pos,scene,1),sequence.row(pos+4,scene,3)
    if (not first or not last or not (heard := HEARD_PAIN.fullmatch(first.before)) or first.after.strip()
            or any(sequence.turns.get(index) for index in range(pos+1, pos+4))
            or not REPEATED_CRIES.fullmatch(last.before) or not CRY_ECHO.fullmatch(last.after)
            or not PAIN_SOUND.fullmatch(first.words())
            or not all(PAIN_SOUND.fullmatch(last.words(i)) for i in range(3))
            or any(last.text[a['end']:b['start']].strip() for a,b in zip(last.parts,last.parts[1:]))
            or not (impact:=HURTS_OPPONENT.match(sequence.text(pos+5) or ''))
            or not (response:=LOUD_PAIN_RESPONSE.match(sequence.text(pos+6) or ''))):
        return
    names = sequence.names(scene)
    injured = addressed_owners(impact['name'],names)
    listener = addressed_owners(response['listener'],names)
    if len(injured)!=1 or len(listener)!=1 or injured&listener or addressed_owners(response['injured'],names)!=injured:
        return
    victim, = injured
    witness, = listener
    if (compatible(sequence.roles[victim], response['victim'])
            and compatible(sequence.roles[witness], heard['listener'])
            and (proof := sequence.proof(pos, pos+6, scene, injured | listener))):
        yield assignments(victim, first, last), proof, ()


def injured_supplication(sequence,pos,scene):
    row = sequence.row(pos,scene,2)
    if not row or not (rise := INJURED_RISES.fullmatch(row.before)) or row.after.strip():
        return
    first,last = row.parts
    if (not (tag:=INJURED_CROAK.fullmatch(row.text,first['end'],last['start']))
            or not (stops:=INJURED_STOPS.fullmatch(sequence.text(pos-1) or ''))
            or not (hurts:=INJURED_SPEAKER.search(sequence.text(pos-2) or ''))
            or not (strike:=OPPONENT_STRIKES.match(sequence.text(pos+1) or ''))
            or tag[1]!=rise['subject'] or stops[1].casefold()!=rise['subject']):
        return
    names = sequence.names(scene)
    injured = addressed_owners(hurts['name'],names)
    opponent = addressed_owners(rise['opponent'],names)
    if len(injured)!=1 or len(opponent)!=1 or injured&opponent or addressed_owners(strike['name'],names)!=opponent:
        return
    owner, = injured
    if compatible(sequence.roles[owner],tag[1]) and (proof:=sequence.proof(pos-2,pos+1,scene,injured|opponent)):
        yield assignments(owner,row),proof,()


def continued_named_beats(sequence,pos,scene):
    """Keep a completed named report through a self-directed continuation beat."""
    group=sequence.turns[pos]
    row=sequence.row(pos,scene,len(group))
    first=group[0];owner=sequence.speaker(first)
    if (not row or owner is None or first.get('basis')!='explicit_reporting_clause'
            or row.before.strip() or not (mention:=first.get('mention'))
            or mention['block']!=row.block.id):
        return
    name=row.text[mention['start']:mention['end']]
    if addressed_owners(name,sequence.names(scene))!={owner}:
        return
    if len(group)==2:
        bridge=gap(row)
        report=re.fullmatch(rf'\s*(?:said|replied|answered|whispered) {re.escape(name)}'
                            r'(?: [a-z]+ly)?, turning away\.\s*',bridge)
        if report:
            yield [(group[1],owner)],verified_parts([row.block]),()
    elif len(group)==3 and sequence.speaker(group[1])==owner:
        middle,last=row.parts[1:]
        beat=re.fullmatch(r'\s*(He|She) (?:caught|stopped) (himself|herself)\.\s*',
                          row.text[middle['end']:last['start']])
        if (beat and (beat[1].casefold(),beat[2]) in (('he','himself'),('she','herself'))
                and compatible(sequence.roles[owner],beat[1].casefold())
                and row.words(1).endswith(('—','–','--'))):
            yield [(group[2],owner)],verified_parts([row.block]),()


def approaching_named_speaker(sequence,pos,scene):
    row=sequence.row(pos,scene,3)
    if not row or row.before.strip():
        return
    first,second,third=row.parts
    introduction=row.text[first['end']:second['start']]
    cue=re.fullmatch(
        rf'\s*came a (?:cry|call|shout)\. (?P<observer>He|She) (?:glanced|looked) over '
        rf'(?P<possessive>his|her) shoulder and saw (?P<name>{NAME}) (?:running|hurrying|coming) over\. '
        r'(?P=observer) was about to ask (?P<object>him|her) what (?P<actor>he|she) wanted '
        r'when (?P=actor) (?:latched onto|grabbed) (?P=possessive) arm\.\s*',introduction)
    spoken=REPORT.fullmatch(row.text[second['end']:third['start']])
    response=sequence.row(pos+1,scene,1);confirmation=sequence.row(pos+2,scene,2)
    if not cue or not spoken or not response or not confirmation:
        return
    owners=addressed_owners(cue['name'],sequence.names(scene))
    if len(owners)!=1:
        return
    owner,=owners;listener=sequence.owner(response)
    if (listener and owner!=listener and sequence.owner(confirmation)==owner
            and confirmation.quotes[0].get('basis')=='explicit_reporting_clause'
            and cue['actor']==spoken['actor'].casefold()
            and cue['actor']!=cue['observer'].casefold()
            and cue['object']=={'he':'him','she':'her'}[cue['actor']]
            and cue['possessive']=={'he':'his','she':'her'}[cue['observer'].casefold()]
            and compatible(sequence.roles[owner],cue['actor'])
            and row.words(0).casefold() in ('wait!','stop!','hey!')
            and re.search(r'\blet go of me\b',response.words(),re.I)
            and (proof:=sequence.proof(pos,pos+2,scene,{owner,listener},narrated_transitions=True))):
        yield assignments(owner,row),proof,()


def named_child_account(sequence,pos,scene):
    row=sequence.row(pos,scene,2)
    if not row or row.before.strip() or row.after.strip():
        return
    cue=re.fullmatch(r'\s*the (?:little )?(girl|boy|child) (?:finally )?got out\. '
                     r'(She|He) gestured at [^.!?\r\n]{2,100}\.\s*',gap(row))
    prior=sequence.text(pos-1) or '';account=sequence.text(pos+1) or ''
    if not cue or not row.words(0).endswith(('—','–','--')) or not row.words(1).endswith(('—','–','--')):
        return
    pronoun=cue[2].casefold()
    possessive={'she':'her','he':'his'}[pronoun]
    candidates={owner for start,end,owner in sequence.subjects(pos-1,scene) if start==0
                and re.match(rf' shook {possessive} head quickly; {pronoun} started crying again\.',prior[end:])}
    if len(candidates)!=1:
        return
    owner,=candidates
    if (cue[1]=='girl' and pronoun!='she' or cue[1]=='boy' and pronoun!='he'
            or not compatible(sequence.roles[owner],pronoun)):
        return
    named={role for _,_,role in sequence.subjects(pos+1,scene)}
    if named!={owner} or not re.search(r'got separated from (?:her|his) (?:mom|mother|dad|father)\.',account):
        return
    if (sequence.scenes.get(sequence.blocks[pos-1].id)==scene
            and sequence.scenes.get(sequence.blocks[pos+1].id)==scene):
        proof=verified_parts(sequence.blocks[pos-1:pos+2])
        yield assignments(owner,row),proof,()
        question=sequence.row(pos+2,scene,2);reply=sequence.row(pos+3,scene,1)
        questioner=sequence.owner(question)
        if (questioner and questioner!=owner and question.quotes[0].get('basis')=='explicit_reporting_clause'
                and re.search(r"let['’]s go find your (?:mom|mother|dad|father), okay\?",question.words(),re.I)
                and bare(reply) and re.fullmatch(r'(?:okay|all right|yes)(?:…|\.{3}|[.!])',reply.words(),re.I)
                and sequence.scenes.get(sequence.blocks[pos+3].id)==scene):
            yield assignments(owner,reply),verified_parts(sequence.blocks[pos-1:pos+4]),()


def acknowledges_own_statement(sequence,pos,scene):
    row=sequence.row(pos,scene,1);previous=sequence.row(pos-1,scene,2);earlier=sequence.row(pos-2,scene,2)
    if row and not row.before.strip() and row.after.strip():
        cue=re.match(rf'\s*(?P<name>{NAME}) tried to play it off (?:casually|calmly|lightly)[—–]',row.after)
        names=addressed_owners(cue['name'],sequence.names(scene)) if cue else set()
        if len(names)!=1 or not previous or not earlier:
            return
        owner,=names;other=sequence.owner(previous)
        if (other and other!=owner and sequence.owner(earlier)==owner
                and earlier.quotes[0].get('basis')=='explicit_reporting_clause'
                and re.fullmatch(r'(?:oh, )?(?:did|have) I\?',row.words(),re.I)
                and re.search(r'you (?:told|said|mentioned)[^.!?]{0,65}already',previous.words(),re.I)
                and all(sequence.scenes.get(sequence.blocks[i].id)==scene for i in (pos-2,pos-1))):
            yield assignments(owner,row),verified_parts(sequence.blocks[pos-2:pos+1]),()


def warning_to_departing_listener(sequence,pos,scene):
    row=sequence.row(pos,scene,1);opening=sequence.row(pos-1,scene,1);answer=sequence.row(pos+1,scene,1)
    owner=sequence.owner(opening)
    candidates={role for start,end,role in sequence.subjects(pos+1,scene) if start==0 and answer
                and re.fullmatch(r" didn['’]t turn; (?:he|she) just kept walking\.\s*",answer.before[end:])}
    listener=next(iter(candidates)) if len(candidates)==1 else None
    if (not owner or not listener or owner==listener or not bare(row) or not answer
            or sequence.speaker(answer.quotes[0]) not in (None,listener)
            or opening.quotes[0].get('basis')!='explicit_reporting_clause'
            or not re.fullmatch(r'what\?',opening.words(),re.I)
            or not re.fullmatch(r"(?:dude|buddy|mate), (?:don['’]t|do not) be (?:stupid|foolish|reckless)! "
                                r"You (?:can['’]t|cannot) make it on your own\.",row.words(),re.I)
            or not re.fullmatch(r"I['’]ll take my chances\.",answer.words(),re.I)):
        return
    if all(sequence.scenes.get(sequence.blocks[i].id)==scene for i in (pos-1,pos+1)):
        yield assignments(owner,row),verified_parts(sequence.blocks[pos-1:pos+2]),()


def witnessed_turns(sequence, *, identity_revision=0):
    for pos,group in sequence.turns.items():
        scene = group[0]['scene']
        if len(group)==1:
            yield from report_after_observation(sequence,pos,scene)
            yield from answers_wellbeing(sequence,pos,scene)
            yield from flinches_at_question(sequence,pos,scene)
            yield from asks_for_clarification(sequence,pos,scene)
            yield from answers_a_worried_partner(sequence,pos,scene)
            yield from wakes_and_recognizes(sequence,pos,scene)
            yield from voice_after_action(sequence,pos,scene)
            yield from coaches_breathing(sequence,pos,scene)
            yield from rehearses_affirmation(sequence,pos,scene)
            yield from accepts_rest(sequence,pos,scene)
            if identity_revision>=242:
                yield from replies_to_repeated_acknowledgment(sequence,pos,scene)
                yield from questions_after_a_startled_outcry(sequence,pos,scene)
            if identity_revision>=245:
                yield from lowers_price_after_silence(sequence,pos,scene)
            if identity_revision>=246:
                yield from answers_from_reflection(sequence,pos,scene)
            if identity_revision>=283:
                yield from answers_after_a_witnessed_restart(sequence,pos,scene)
                yield from corrects_own_words_after_a_group_reaction(sequence,pos,scene)
            if identity_revision>=286:
                yield from answers_between_tagged_turns(sequence,pos,scene)
            if identity_revision>=311:
                yield from identifies_the_voice_in_pain(sequence,pos,scene)
            if identity_revision>=315:
                yield from borrows_an_introduced_companion(sequence,pos,scene)
        elif len(group)==2:
            yield from refuses_addressed_instruction(sequence,pos,scene)
            yield from explains_own_comparison(sequence,pos,scene)
            if identity_revision>=243:
                yield from greeting_after_silence(sequence,pos,scene,confirm_addressee=identity_revision>=247,
                                                   continue_introduction=identity_revision>=315)
            if identity_revision>=311:
                yield from calls_out_to_fallen_companions(sequence,pos,scene)
                yield from injured_supplication(sequence,pos,scene)
        elif len(group)==3:
            yield from repeats_out_loud(sequence,pos,scene)
        if identity_revision>=443:
            if len(group) in (2,3):
                yield from continued_named_beats(sequence,pos,scene)
            if len(group)==3:
                yield from approaching_named_speaker(sequence,pos,scene)
            elif len(group)==2:
                yield from named_child_account(sequence,pos,scene)
            elif len(group)==1:
                yield from acknowledges_own_statement(sequence,pos,scene)
                yield from warning_to_departing_listener(sequence,pos,scene)
