"""Source-preserving observations for whole-book speaker attribution."""

from bisect import bisect_right
from dataclasses import dataclass, field
from itertools import chain, pairwise
import re

from .boundaries import DAYS
from .core import digest, key
from .dialogue_anonymous import ANONYMOUS_REPLY
from .dialogue_identity import PERSON_TOKEN, TITLES, VOCAL_TAG_VERBS_445, bare_reporting_name, normalize_name, person_name
from .dialogue_live_speech import AUCTION_BID_CONTINUATION, INVERTED_WEAPON_REPORT, closes_postposed_delivery


DELIMITERS = {'“':'”', '‘':'’', '«':'»', '‹':'›', '"':'"', "'":"'"}
SPACED_CONTRACTION = re.compile(r"(?:s|d|t|m|re|ve|ll)\b(?!')", re.I)
LEADING_ELISION = r"(?:t(?:is|was|were|will|would|had)(?:n['’]t)?\b|em\b|change\b|at-a-boy\b|a(?=\s+(?:course|did)\b))"
LEADING_CONTRACTION = re.compile("'"+LEADING_ELISION,re.I)
CAUSAL_ELISION = re.compile(r"(?<=[ \t])'cause(?=[ \t]+\w)")
CURLY_CONTRACTION = re.compile("‘"+LEADING_ELISION,re.I)
ELIDED_UNTIL = re.compile(r"till?[ \t]+(?:he|she|they|we|I|you|it)[ \t]+[a-z]",re.I)
UNTIL_ACTION = re.compile(
    r"\b(?P<verb>[a-z]+(?:ed|ing)|held|kept|ran|sat|stood|wait)(?:[ \t]+(?:him|her|me|them|us|it|you))?[ \t]+$",
    re.I)
UNTIL_QUOTING_VERBS = frozenset(('asked','answered','called','continued','imagined','ordered','promised','quoted',
                               'recited','recorded','remembered','suggested','thought','whispered','wrote',
                               'asking','calling','quoting','remembering','telling','thinking','writing'))
INLINE_SINGLE_CLOSER = re.compile(r"(?<=[\w.!?,])'(?![\w’'])")
RECIPIENT_PREFIX = re.compile(r'\bto[ \t]+$',re.I)
ELIDED_RECIPIENT = re.compile(r"[A-Z][^\W\d_]*(?:-[A-Z][^\W\d_]*)*(?=[.!?]+(?![.!?'’]))")
CAPITALIZED_DETERMINER = re.compile(r'(?:The|An?)\b')
NOMINAL_HEAD = re.compile(r'[ \t]+(?:bloke|fellow|man|woman|boy|girl)\b(?=[ \t]*[,.!?;:—–]|[ \t]*$)')
VOCAL_MANNER = re.compile(r'\s+(hoarsely|huskily|tremulously|breathlessly|faintly)\s*[,.;:!?…—–]*\s*$')
REPORTING_ADVERB = re.compile(r'\s+(?:[a-z]+ly|right now|now)(?:\s+(?:[a-z]+ly|now))*$')
REPORTING_COMPLEMENT_SUBJECT = re.compile(r'that\s+(?P<subject>he|she|they|it|we|you|I)')
PRONOUN_DELIVERY_AFTER_FINAL_ADJUNCT = re.compile(
    r'(?:^|(?<=[.!?])[ \t]+)In the end,?[ \t]+(?P<actor>he|she|they|I|we)[ \t]+'
    r'(?:just|finally|simply)[ \t]+(?P<verb>said|asked|answered|replied)'
    r'(?:[ \t]+[a-z]+ly)?[,:][ \t]*$')
WRAPPED_REPORT_ONSET = re.compile(r'\s*[a-z]+ly\s*[:,]\s*')
REPORTING_MANNER_PHRASE = re.compile(
    r'\s+(?:in\s+an?\s+(?:[a-z-]+\s+){1,3}(?:manner|tone|voice)|with\s+(?:enthusiasm|sobriety|decision))$')
REPORTING_SUBJECT_HEADS = frozenset((
    'chief','commissioner','creature','editor','electrician','footman','groom','inspector',
    'leader','listener','member','minister','secretary',
))
UNAMBIGUOUS_MANNER = re.compile(
    r'(?:[ \t]+(?:slowly|softly|quietly|loudly|gently|calmly|firmly|sadly|angrily|sharply|coldly))+')
REPORTING_SUBJECT_PRONOUN = re.compile(r'\s+(he|she|they|we|I|it)$')
COMPARATIVE_REPORTING_MANNER = re.compile(
    r'\s*,\s+(?:(?:still|even|much|rather)\s+)?(?:more|less)\s+[a-z]+ly\.\s*')
PARAGRAPH_SEPARATOR = re.compile(r'(?:\r?\n){2}')
INTERPOSED_COMPARATIVE_TAG = re.compile(
    r'[ \t]+(?P<actor>he|she|they) (?P<verb>said|asked|repeated) '
    r'(?:(?:even|still|much|rather) )?(?:more|less) [a-z]+ly(?=,[ \t]*$)')
MIXED_QUOTE_REPORT = re.compile(
    rf"[ \t]+(?:(?:he|she|they|(?:the|a) (?:[a-z-]+ ){{0,2}}"
    rf"(?:man|woman|girl|boy|child))|{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})"
    r"(?:[ \t]+(?:finally|[a-z]+ly)){0,2}[ \t]+"
    r"(?:got out|managed|said|asked|answered|replied|whispered)(?=[ \t]*[,.!?])")
OUTCRY_AND_RECOIL = re.compile(
    r'[ \t]+(?P<actor>he|she)[ \t]+(?:screamed|shrieked|cried out|yelled),[ \t]+'
    r'(?:(?:doubling|bending) over|reeling(?: back)?|staggering(?: back)?|flinching),[ \t]+'
    r'(?:clutching(?: at)?|holding|covering)[ \t]+(?P<possessive>his|her)[ \t]+'
    r'(?:face|nose|mouth|head|arm|hand|side|chest|stomach)\.')
ALTERED_VOICE_REPORT = re.compile(
    r'[ \t]+it (?:said|asked|replied|whispered|growled|roared) in a voice '
    r'(?:like|as if) [^.!?;:"“”\r\n]{1,85}\.[ \t]+',re.I)
ALTERED_VOICE_PICKUP = re.compile(r'(?:"[^"“”\r\n]+[.!?…]"|“[^"“”\r\n]+[.!?…]”)')
ADVERBIAL_PRONOUN_REPORT = re.compile(
    r'[ \t]+(?P<report_actor>he|she|they)[ \t]+(?:said|asked|answered|replied|added|whispered)'
    r'[ \t]+[a-z]+ly\.[ \t]+')
POSTPOSED_MIXED_REPORT = re.compile(
    rf"[ \t]+(?:(?:said|asked|answered|replied|shouted|cried|muttered|whispered)"
    rf"[ \t]+{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}|(?:he|she|they)[ \t]+muttered)"
    r"(?:[ \t]+(?P<manner>[a-z]+ly))?(?=[ \t]*[,.!?])")
GROUP_MIXED_REPORT = re.compile(
    r"[ \t]+(?:said|asked|replied|answered|called|muttered)[ \t]+(?:another(?: one)?|one) of "
    rf"(?:the|his|her|their|{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}['’]s) "
    r"(?:[a-z-]+ ){0,2}[a-z-]+(?=[ \t]*[,.!?;:—–])")
GRUMBLED_REPORT = re.compile(
    rf"[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[ \t]+(?P<verb>grumbled)(?=[ \t]*[,.!?])")
VOCAL_REPORT_SUBJECT = rf'(?P<actor>he|she|they|I|we|{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
VOCAL_REPORT_VERB = r'(?P<verb>groaned|grunted|rasped)'
VOCAL_EFFORT_REPORTS = tuple(re.compile(rf'[ \t]+{tag}(?=[ \t]*[,.!?])') for tag in (
    rf'{VOCAL_REPORT_SUBJECT}[ \t]+{VOCAL_REPORT_VERB}',
    rf'{VOCAL_REPORT_VERB}[ \t]+{VOCAL_REPORT_SUBJECT}',
))
RUMBLED_SUBJECT = rf'(?P<actor>(?:the[ \t]+)?{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
RUMBLED_REPORTS = tuple(re.compile(rf'[ \t]+{tag}(?=[ \t]*\.)') for tag in (
    rf'{RUMBLED_SUBJECT}[ \t]+(?P<verb>rumbled)',
    rf'(?P<verb>rumbled)[ \t]+{RUMBLED_SUBJECT}',
))
COORDINATED_REPORTING_SUBJECT = re.compile(
    r'[ \t]+(?P<verb>said|asked|replied|called|cried|shouted|whispered) '
    r'(?P<actor>(?:a|an|the) [a-z-]+(?:, [a-z-]+){1,3} (?:man|woman|boy|girl|child|person))(?=\.)')
NAMED_EFFORTFUL_COMPLETION = re.compile(
    rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[ \t]+(?P<verb>got out)(?=[ \t]*\.)')
STRAINED_VOICE_TAIL = re.compile(
    r'(?:He|She|They) sounded (?:a little |a bit |rather |slightly )?'
    r'(?:strangled|hoarse|breathless|strained|choked|faint|shaken)\.')
RECEIVER_WORD = r"(?!(?:to|that|which|when|where|why|how|what|if|whether|as|and|but|or|while)\b)[a-z-]+"
REPORT_RECEIVER = (
    rf"(?:him|her|them|me|us|you|{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}|"
    rf"(?:the|his|her|their|my|our|your) (?:{RECEIVER_WORD} ){{0,2}}{RECEIVER_WORD})")
DIRECTED_REPORT_GESTURE = (
    rf'(?:pointing|gesturing|nodding|looking|turning)[ \t]+(?:to|toward|towards|at)[ \t]+{REPORT_RECEIVER}')
SELF_ADDRESS = re.compile(
    rf'[ \t]*(?:(?i:please)[ \t]+)?(?i:call me)[ \t]+(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[.!][ \t]*')
SELF_ADDRESS_MANNER = re.compile(
    r'[ \t]*with[ \t]+an?[ \t]+(?:[a-z-]+[ \t]+){0,2}(?:smile|grin|nod|grimace|shrug)\.[ \t]*')
PARAGRAPH_TAIL = re.compile(r'[ \t]*(?=\n\n|\Z)')
REVEALED_SPEAKER = re.compile(
    rf'[ \t]+(?P<subject>someone|somebody|a voice)[ \t]+'
    rf'(?P<verb>said|asked|replied|answered|called|whispered)(?:[ \t]+[a-z]+ly)?'
    rf'[ \t]*\.[ \t]+It was[ \t]+(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[ \t]*\.')
VISUALLY_REVEALED_SPEAKER = re.compile(
    r'[ \t]+(?:(?P<verb>said|called(?: out)?|cried|shouted|yelled|whispered)[ \t]+'
    r'(?P<subject>someone|somebody|a voice))[ \t]*\.[ \t]+'
    r'(?:He|She|I) (?:turned(?: around)?|looked (?:up|back|around))[ \t]*[—–][ \t]*it was[ \t]+'
    rf'(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
    r'(?:,[ \t]+(?:approaching|running|dashing|rushing|walking|hurrying|coming)'
    r'(?: (?:up to|towards?|over to) (?:him|her|me|us)| over)?)?[ \t]*\.')
TERMINAL_REPORT = re.compile(r'[ \t]*\.[ \t]*(?=\n\n|\Z)')
HESITANT_QUESTION = re.compile(
    rf'[ \t]*(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[ \t]+'
    r'(?:hesitated to|was reluctant to|hated to|'
    r'felt (?:[a-z]+ ){0,3}(?:bad|awkward|uncomfortable|uneasy|guilty|nervous))'
    r'[ \t]+(?P<verb>ask(?:ing)?)(?:[ \t]+[^,.!?;:“”"\r\n—]{1,48})?'
    r'(?:,[ \t]+[^,.!?;:“”"\r\n—]{1,48})?,[ \t]+but[ \t]*(?:—|--)[ \t]*')
DELIBERATIVE_QUESTION = re.compile(
    rf'[ \t]*(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[ \t]+'
    r'(?:considered|studied|regarded|eyed|looked at)[ \t]+(?P<object>him|her|them|it)'
    r'(?:,[ \t]+then[ \t]+(?P<other>him|her|them|it))?'
    r'(?:,[ \t]+(?:as if|as though|like)[ \t]+(?P<thought>he|she)[ \t]+'
    r'(?:was wondering|was deciding|was weighing|could not decide)[ \t]+[^.!?;:“”"\r\n]{1,85})?\.'
    r'[ \t]+(?:Then[ \t]+)?(?P<subject>he|she|He|She)[ \t]+(?P<verb>shrugged|sighed|smiled|nodded),[ \t]*')
NAMED_DELIVERY_REPORT = re.compile(
    rf'[ \t]+(?P<verb>laughed|gushed)[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})\b'
    r'(?=[ \t]*\.)')
# A free-standing named vocal tag is sufficient on its own. More elaborate
# report-plus-action constructions continue through their existing evidence paths.
SIMPLE_VOCAL_SUBJECT = rf'(?P<actor>{PERSON_TOKEN})'
SIMPLE_VOCAL_VERB = rf'(?P<verb>{VOCAL_TAG_VERBS_445})'
SIMPLE_VOCAL_GAP = r'(?:[ \t]*\n[ \t]*|[ \t]+)'
SIMPLE_VOCAL_BEFORE = re.compile(rf'[ \t]*{SIMPLE_VOCAL_SUBJECT}{SIMPLE_VOCAL_GAP}{SIMPLE_VOCAL_VERB},[ \t]*')
SIMPLE_VOCAL_AFTER = tuple(
    re.compile(rf'{SIMPLE_VOCAL_GAP}{tag}\.[ \t]*')
    for tag in (rf'{SIMPLE_VOCAL_SUBJECT}{SIMPLE_VOCAL_GAP}{SIMPLE_VOCAL_VERB}',
                rf'{SIMPLE_VOCAL_VERB}{SIMPLE_VOCAL_GAP}{SIMPLE_VOCAL_SUBJECT}')
)
CONFIRMING_REPLY_REPORT = re.compile(
    rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?P<verb>confirmed)\.')
NAMED_BREATHLESS_DELIVERY = re.compile(
    rf'[ \t]+(?P<verb>laughed|gasped)[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}),[ \t]+'
    r'breathless(?: and (?:grinning|smiling|gasping))?\.')
SPOKEN_INTO_RECEIVER = re.compile(
    rf'[ \t]+(?P<verb>choked|gasped|rasped)[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) '
    r'into (?P<receiver_owner>his|her|their|the|a) (?:microphone|radio|handset|communicator|'
    r'(?:listening|transmission|speaking) crystal)\.')
DELIVERY_REACTION = re.compile(
    r'[ \t]*(?P<subject>He|She|They) (?:looked|sounded) [a-z-]+(?:, [a-z-]+)?'
    r'(?:; (?:all )?(?P<possessive>his|her|their) [a-z-]+ (?:was gone|had faded|had vanished))?\.[ \t]*')
DELIVERY_POSSESSIVE = {'He':'his','She':'her','They':'their'}
MIXED_VOCAL_BRIDGE = re.compile(
    rf'[ \t]+(?:(?:he|she|they|{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})'
    r'[ \t]+(?:gasped|gushed|laughed|mocked)|'
    rf'(?:gasped|gushed|laughed|mocked)[ \t]+{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})'
    r'(?=[,.][ \t]+["“]\S)')
NAMED_SPAT_REPORT = re.compile(
    rf'[ \t]+(?P<verb>spat)[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})(?=[ \t]*\.)')
NAMED_REPORT_SUBJECT = rf'(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
NAMED_REMINDER_REPORT = re.compile(
    rf'[ \t]+{NAMED_REPORT_SUBJECT}[ \t]+(?P<verb>reminded) (?:him|her|them|me|us|you)(?=[ \t]*[,.!?])')
HEARD_NAMED_OUTCRY = re.compile(
    rf'[ \t]*(?:(?:Then|Instantly|Suddenly)[ \t]+)?(?i:he|she|they|I|we) heard[ \t]+'
    rf'{NAMED_REPORT_SUBJECT}[ \t]+(?P<verb>cry out|shout|yell|scream)[ \t]*[—–:][ \t]*')
INVERTED_VOCAL_REPORT = re.compile(
    rf'[ \t]+(?P<verb>chirped|chuckled|chortled|grumbled|snapped)[ \t]+'
    rf'{NAMED_REPORT_SUBJECT}(?=[ \t]*\.)')
NAMED_RESPONSE_REPORT = re.compile(
    rf'[ \t]+{NAMED_REPORT_SUBJECT}[ \t]+(?P<verb>countered|pointed out|suggested|elaborated|spat)(?=[ \t]*\.)')
INVERTED_CONCLUSION_REPORT = re.compile(
    rf'[ \t]+(?P<verb>concluded)[ \t]+{NAMED_REPORT_SUBJECT}'
    r'(?:,[ \t]+(?:nodding|smiling)(?:[ \t]+[a-z]+ly)?)?(?=[ \t]*\.)')
NAMED_CUTOFF_REPORT = re.compile(
    rf'[ \t]+{NAMED_REPORT_SUBJECT}[ \t]+(?P<verb>began)[ \t]*\.[ \t]*$')
NAMED_OUTCRY_REPORT = re.compile(
    rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[ \t]+'
    r'(?P<verb>screeched|shrieked)(?=[ \t]*[,.!?])')
DRAWLED_REPORTS = tuple(re.compile(rf'[ \t]+{tag}(?=[ \t]*\.)') for tag in (
    rf'(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?P<verb>drawled)',
    rf'(?P<verb>drawled) (?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})',
))
PURRED_REPORTS = tuple(re.compile(rf'[ \t]+{tag}(?=[ \t]*[,.])') for tag in (
    rf'(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?P<verb>purred)',
    rf'(?P<verb>purred) (?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})',
))
APOSTROPHIZED_NAME_PART = r"[A-Z][a-z]*(?:['’][A-Z][a-z]+)+"
PLAIN_NAME_PART = r'[A-Z][a-z]+'
APOSTROPHIZED_REPORT_NAME = (
    rf'(?:{APOSTROPHIZED_NAME_PART}(?:[ \t-]{PLAIN_NAME_PART}){{0,2}}'
    rf'|{PLAIN_NAME_PART}[ \t-]{APOSTROPHIZED_NAME_PART}(?:[ \t-]{PLAIN_NAME_PART})?'
    rf'|{PLAIN_NAME_PART}[ \t-]{PLAIN_NAME_PART}[ \t-]{APOSTROPHIZED_NAME_PART})')
APOSTROPHIZED_VOCAL_REPORTS = tuple(
    re.compile(rf'[ \t]+{tag}(?=[ \t]*\.)') for tag in (
        rf'(?P<actor>{APOSTROPHIZED_REPORT_NAME})[ \t]+(?P<verb>sighed|snorted)',
        rf'(?P<verb>sighed|snorted)[ \t]+(?P<actor>{APOSTROPHIZED_REPORT_NAME})',
    ))

NAMED_VOCAL_SIGH = re.compile(
    rf'[ \t]+(?P<verb>sighed)[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})(?=[ \t]*\.)')
FACIAL_REPORTING_MANNER = re.compile(
    r',[ \t]+(?:(?:wryly|faintly|slightly|broadly)[ \t]+)?'
    r'(?:smiling|smirking|grinning|wincing|frowning|scowling|grimacing)\.[ \t]*')
AFFECTIVE_REPORTING_MANNER = re.compile(
    r',[ \t]+(?:(?:faintly|slightly|mildly|visibly)[ \t]+)?(?:amused|alarmed)\.[ \t]*')
NAMED_INSISTENCE = re.compile(
    rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[ \t]+(?P<verb>insisted)\.[ \t]*')
REPORTED_QUOTE_RESUMPTION = re.compile(
    rf'["”][ \t]+(?:said|asked|replied|answered)[ \t]+{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}'
    r'(?:,[ \t]+(?:the|a|an)[ \t]+[a-z -]{1,70})?\.[ \t]*$')
NARRATED_QUOTE_RESTART = re.compile(
    r'[ \t]*\n\n[ \t]*[^\W\d_][^"“”\n]*[.!?][ \t]+"[^"“”\n]+[.!?…—–]"[ \t]*(?=\n\n|\Z)')
REPORTED_QUOTE_RESTART = re.compile(
    rf'[ \t]*\n\n[ \t]*"[^"“”\n]+[,.!?…—–]"[ \t]+(?:said|asked|replied|answered)[ \t]+'
    rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}(?=[ \t]*[,.!?])')
REPORTED_CURLY_QUOTE_RESTART = re.compile(
    rf'[ \t]*\n\n[ \t]*(?P<quote>“[^"“”\n]+[,.!?…—–]”)[ \t]+(?:said|asked|replied|answered)[ \t]+'
    rf'(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})(?=[ \t]*[,.!?])')
ADVERBIAL_REPORTED_QUOTE_RESTART = re.compile(
    r'[ \t]*\n\n[ \t]*"[^"“”\n]+[,.!?…—–]"[ \t]+(?:said|asked|replied|answered)[ \t]+'
    rf'(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})[ \t]+[a-z]+ly\.[ \t]*(?=\n\n|\Z)')
# A named action between complete quotations confirms an independent next paragraph.
NAMED_GAZE_QUOTE_RESTART = re.compile(
    r'[ \t]*\n\n[ \t]*"[^"“”\n]+[,.!?…—–]"[ \t]+'
    rf'(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[ \t]+'
    r'(?:turned|shifted|fixed|directed|cast)[ \t]+(?:his|her|their)[ \t]+'
    r'(?:[a-z-]+[ \t]+){0,3}(?:gaze|attention|eyes)[ \t]+(?:at|on|to|towards?)[ \t]+'
    rf'{REPORT_RECEIVER}\.[ \t]+"[^"“”\n]+[,.!?…—–]"')
DERISIVE_TAG = rf'(?P<verb>mocked|taunted|jeered)[ \t]+(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
DERISIVE_REPORT = re.compile(rf'[ \t]+{DERISIVE_TAG}(?=[ \t]*\.[ \t]*$)')
INTRODUCED_ACTOR = re.compile(
    rf'[ \t]*(?:Then came|Next came|There was) (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})'
    r',[ \t]+(?:a|an|the)\b')
INTRODUCTION_SUBJECT = re.compile(
    r'(?:(?:At|In|On|By) [^.!?;:,\r\n“”"]{1,65},[ \t]+)?(?P<subject>He|She|he|she)[ \t]+')
WIELDED_ACTOR = re.compile(
    rf'(?:A|The) (?:[a-z-]+[ \t]+){{1,5}}(?:wielded|held) by (?:one )?'
    rf'(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}),[ \t]+'
    r'(?:(?P<possessive>his|her) )?eyes (?:narrowed|fixed|trained) (?:at|on) (?:him|her|them)\.[ \t]*')
REPORTING_CONNECTIVE = re.compile(r'(?:And|But|Now|Presently|Then)[ \t]+')
FRONTED_REPORT_SUBJECT = re.compile(r'(?:this|that)[ \t]+(?P<subject>he|she|they|i|we)',re.I)
REPORTING_NAME_END = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*")
REPEATED_WORD_REPORT = re.compile(
    r'\b(?P<actor>(?i:i|we|he|she|they))\s+(?:(?:had|has|have)\s+)?'
    r'(?P<verb>repeated)\s+(?:my|our|his|her|their)\s+(?:own\s+)?words\s*(?P<separator>[:,])\s*')
TITLED_EPITHET = re.compile(
    r'\s*,?\s*(?P<verb>said|asked|replied|remarked|answered|cried|murmured|continued|'
    r'whispered|exclaimed|screamed|returned|added)\s+(?P<described>the\s+'
    r'(?P<descriptor>[a-z]+(?:-[a-z]+)*)\s+'
    r'(?P<actor>(?P<title>Mr|Mrs|Miss|Ms|Dr|Sir|Lady|Lord|Colonel|Captain|Professor)\.?\s+'
    rf'{PERSON_TOKEN}(?:\s+{PERSON_TOKEN}){{0,2}}))(?=\s*(?:[.,;:!?]|$))')
TITLE_QUALIFIERS = frozenset(('elder','older','younger','other','former','latter','first','second','third',
                              'senior','junior','new'))
CONTINUATION_ARTIFACT = re.compile(r'\b(?:chant|song|voice|message|recitation|refrain|letter|speech|story)$',re.I)
TEMPORARY_NAME_MODIFIER = re.compile(r'(?i:the now)\s+[a-z-]+\s+')
REPORTING_HEAD = re.compile(
    r'\b(?:man|woman|boy|girl|lady|gentleman|child|person|fellow|bloke|stranger|companion|friend|'
    r'father|mother|brother|sister|son|daughter|husband|wife|servant|maid|porter|clerk|detective|'
    r'guard|soldier|priest|officer|nurse|teacher|tutor|croupier|chaplain|innkeeper|landlord|'
    r'waiter|speaker|voice|baroness|count|countess|duke|duchess|prince|princess)$',re.I)
REPORTING_GESTURE = re.compile(
    r'\s+(?:fingering|stroking|twirling|smoothing|touching)\s+(?:the|his|her|their)\s+'
    r'(?:(?:little|long|short|black|white|gr[ae]y|brown|curled)\s+){0,3}'
    r'(?:mo?ustache|beard|chin|whiskers)\.\s*')
REPORTING_BREATH_OR_GAZE = re.compile(
    r'[ \t]+(?:panting(?: (?:hard|heavily|softly))?|watching (?:him|her|them))\.[ \t]*')
REPORTING_EYE_REACTION = re.compile(
    r'[ \t]+(?P<owner>his|her) eyes (?:fluttered|(?:started|began) (?:misting|watering)'
    r'(?: a little)?)\.[ \t]*',re.I)
REPORTING_COORDINATED_STEP = re.compile(
    r'[ \t]+and (?P<actor>he|she|they) stepped (?:forward|back|aside)\.[ \t]*',re.I)
CONTINUING_ACTION = re.compile(
    r'\s*(?:beginning|starting)\s+to\s+(?:burrow|pace|nod|shrug|smile|walk|yawn)\.\s*')
ATTACHED_REPORT_ACTION = re.compile(
    r'\s*(?P<departure>at\s+parting,\s+)?(?:[a-z]+ly\s+)?'
    r'(?:(?:taking|holding|grasping|clasping)\s+(?:his|her|their)\s+hand|'
    r'grasping\s+(?:his|her|their)\s+meaning)(?:\s+[a-z]+ly)?\s*,\s*')
RESUMED_REPORT_ASIDE = re.compile(
    r"\s*(?:rising|standing|sitting|smiling|nodding|sighing|after\s+a\s+(?:brief\s+)?pause),\s*")
FIRST_PERSON_WORD = re.compile(r'\bI\b')
SPEECH_SOUND_ASIDE = re.compile(
    r'\s*(?:every|each)\s+(?:word|syllable)\s+(?:was\s+)?(?:a|an)\s+'
    r'[a-z][a-z -]{1,110}\.\s*')
SINCERITY_ASIDE = re.compile(
    rf'\s*\ufeff?[—–]\s*(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})\s+was\s+'
    r'(?:quite |perfectly |entirely |wholly |completely )?(?:sincere|in earnest)\.\s*')
VIEWPOINT_ASIDE = re.compile(
    r"\s*I(?:['’](?:d|m|ve))?\s+(?P<action>[^.!?;:“”\"\n]{1,180})\.\s*")
ASIDE_OTHER_ACTOR = re.compile(
    r"\b(?:[A-Z][a-z]+|he|she|they|we|him|her|them|his|their|another|someone|anyone)\b")
ASIDE_TURN_CUE = re.compile(
    r"\b(?:wait(?:ed|ing)?|listen(?:ed|ing)?|silent|silence|reply|replies|answer|uttered|spoke)\b",re.I)
VOICE_LOCATION_WORDS = (
    r"(?:(?!(?:and|or|but|while|as|before|after|until|when|who|that|"
    r"said|asked|replied|called)\b)[a-z]+(?:[ \t]+|(?=\.))){1,12}\.")
VOICE_LOCATION = re.compile(r"[ \t]+(?:from|through|over)\s+"+VOICE_LOCATION_WORDS+r"(?=[ \t]*$)")
POSSESSIVE_VOICE_BEAT = re.compile(
    rf"[ \t]+(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})['’]s[ \t]+"
    rf"(?:(?:disembodied|muffled|familiar|faint|clear|quiet|distant|hoarse)[ \t]+)?voice[ \t]+"
    rf"(?P<verb>came|drifted|rang|echoed|sounded)[ \t]+(?:from|through|over|out of)[ \t]+{VOICE_LOCATION_WORDS}[ \t]+")
BARE_REPLIED_QUESTION = re.compile(
    r'[ \t]*(?:Are you|Do you|Did you|Have you|Can you|Could you|Would you|'
    r'How (?:can|could|do|did|would) you|What (?:makes you|do you|did you))\b'
    r'(?:[^"“”.!?\r\n]|\.\.\.){1,145}\?')
COMPLETE_QUOTED_REPLY = r'(?:"[^"“”\r\n]+[.!?…]"|“[^"“”\r\n]+[.!?…]”)'
REPORTED_FIRST_PERSON_REPLY = re.compile(
    r'[ \t]*\n\n[ \t]*["“](?:My|I)\b[^"“”\r\n]{1,145},["”][ \t]+(?:he|she) '
    rf'(?:said|answered|replied)\.[ \t]+{COMPLETE_QUOTED_REPLY}[ \t]*(?=\n\n|\Z)')
INDEPENDENT_QUOTED_PARAGRAPH = re.compile(rf'[ \t]*\n\n[ \t]*{COMPLETE_QUOTED_REPLY}[ \t]*(?=\n\n|\Z)')

NARRATIVE_SUBJECT = (
    rf"(?:He|She|They|The (?:man|woman|boy|girl)|(?!(?:I|We|You)\b){PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})")
REPORT_VERB = r'(?:said|asked|answered|replied|called|insisted|snarled|growled|shouted|whispered|breathed)'
REPORT_SUBJECT = rf'(?:he|she|they|{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})'
REPORT_TAIL = (
    rf'(?:{REPORT_SUBJECT} {REPORT_VERB}|{REPORT_VERB} {REPORT_SUBJECT})'
    r'(?: through (?:gritted|clenched) teeth|, so [a-z]+ly (?:he|she|they) [^.!?:"“”\r\n]{1,70})?')
MOTION_TAIL = (
    rf'{NARRATIVE_SUBJECT} (?:winked|shrugged|nodded|grabbed|pointed|put up|raised|smiled)\b'
    r'[^.!?:"“”\r\n]{0,160}'
    rf'(?:\.[ \t]+{NARRATIVE_SUBJECT} (?:grabbed|pointed|raised|smacked|smashed|clapped)\b'
    r'[^.!?:"“”\r\n]{0,100})?')
SPEAKER_REVEAL_TAIL = (
    rf'It was (?P<name>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}), '
    r'(?:running|rushing|hurrying|coming) (?:over|up|towards? (?:him|her|them))')
CLOSING_REACTION = (
    rf'{NARRATIVE_SUBJECT} (?:gestured[ \t]+(?:at|to|towards?)[ \t]+[^.!?:"“”\r\n]{{1,100}}'
    r'|dabbed at (?:his|her|their) eyes'
    r'|seemed (?:surprised|startled|confused|unsettled|amused|relieved))')
REACTION_QUOTE_TAIL = re.compile(
    rf'[ \t]+{CLOSING_REACTION}\.'
    r'(?:[ \t]*(?=\n\n|\Z)|[ \t]+(?P<quote>["“][^"“”\r\n]{1,700}[.!?…—–]["”]))')
AFTER_QUOTED_SENTENCE = (
    r'(?:He|She|They)(?:[’\x27]d[ \t]+(?:never[ \t]+|always[ \t]+)?(?:been|thought|known|seen)'
    r'|[ \t]+(?:[a-z]+ed|sat|stood|left|saw|had|took))\b'
    r'[^.!?:"“”\r\n]{0,160}\.[ \t]+')
VOICE_MANNER_TAIL = (
    rf'(?:{REPORT_SUBJECT} {REPORT_VERB}|{REPORT_VERB} {REPORT_SUBJECT})'
    r'[ \t]+in[ \t]+(?:a|an|his|her|their)[ \t]+(?:[a-z-]+[ \t]+){0,4}(?:voice|tone|whisper)\.')
BOUNDED_QUOTED_SENTENCE = r'["“][^"“”\r\n]{1,700}[.!?…—–]["”]'
BOUNDED_NARRATIVE_TAIL = re.compile(
    rf'[ \t]+(?:{AFTER_QUOTED_SENTENCE}(?={BOUNDED_QUOTED_SENTENCE})|{VOICE_MANNER_TAIL}[ \t]*)'
    rf'(?:(?P<quote>{BOUNDED_QUOTED_SENTENCE})|(?=\n\n|\Z))')
DASHED_GESTURE = re.compile(
    r'[ \t]+(?:he|she|they)[ \t]+(?:waved|raised|lifted|held up|pointed to|tapped)[ \t]+'
    r'[^.!?:"“”\r\n—–]{1,85}[—–][ \t]*["“](?=[^"“”\r\n])')
NOMINAL_VOICE_REPORT = re.compile(
    r'[ \t]+(?:(?:he|she|they)[ \t]+(?:spat|cried|gasped|hissed)|'
    r'(?:spat|cried|gasped|hissed|shouted)[ \t]+(?:a|an|the)[ \t]+'
    r'(?:[a-z-]+[ \t]+){0,3}(?:man|woman|boy|girl|child|guard|stranger|soldier)'
    r'(?:[ \t]+(?:in|with|wearing)[ \t]+[a-z][a-z -]{0,65})?)\.'
    rf'[ \t]*(?:(?P<quote>{BOUNDED_QUOTED_SENTENCE})|(?=\n\n|\Z|(?:His|Her|Their|He|She|They)\b))')
AUDIBLE_QUOTE_ASIDE = (
    r'[ \t]+(?:Explosions|Gunfire|Crashes|A grunt|A cough|A howl|A crack)'
    r'[ \t]+(?:in the background|over the line|through the speaker)\.[ \t]+')
AUDIBLE_QUOTE_AFTER_CUTOFF = re.compile(AUDIBLE_QUOTE_ASIDE+BOUNDED_QUOTED_SENTENCE)
REPORTED_QUOTE_WITH_SOUND = re.compile(
    r'[ \t]+it (?:said|asked|replied)\.[ \t]+Followed by (?:a|an) '
    r'(?:grunt|cough|groan|crackle|hiss)\.[ \t]+'
    r'"[^"“”\r\n]{1,350}[—–]“'+AUDIBLE_QUOTE_ASIDE+BOUNDED_QUOTED_SENTENCE)
NARRATED_REVERSED_CUTOFF = re.compile(
    r'[ \t]*\n\n(?:[A-Z][a-z]+ (?:paces|steps|yards|feet|metres|meters|seconds|minutes) '
    r'(?:away|ahead|behind|later)|From|Across|Near|Over|Under|After)\b'
    r'[^"“”\r\n]{1,320}\.[ \t]*\n\n'
    rf'[A-Z][^"“”\r\n]{{1,520}}\.[ \t]+{COMPLETE_QUOTED_REPLY}[ \t]*(?=\n\n|\Z)')
CORROBORATING_QUOTE_TAIL = re.compile(
    rf'[ \t]+(?:{REPORT_TAIL}|{MOTION_TAIL}|{SPEAKER_REVEAL_TAIL})'
    r'(?:\.[ \t]*(?=\n\n|\Z)|[.,][ \t]+(?P<quote>["“][^"“”\r\n]{1,700}[.!?…—–]["”]))')
VOICE_APPOSITION = re.compile(
    r'[ \t]*,[ \t]*an?[ \t]+[^,.!?;:\r\n]+?\bwith[ \t]+'
    r'(?:an?|the|his|her|their)[ \t]+(?:\w+[ \t]+){0,3}'
    r'(?:accent|brogue|drawl|tone|voice)\b'
    r'(?![^.]*\b(?:and|but|while|said|asked|answered|replied|added|whispered|shouted)\b)'
    r'[^,.!?;:\r\n]*\.[ \t]*$')


def source_turn_id(source_sha256, parts):
    """An original occurrence keeps its identity when readings are normalized."""
    return key([source_sha256,parts])[:24]


def visible_source(block):
    """Exclude hidden spans from attribution while retaining native offsets."""
    text = block.source
    for span in block.locator.get('inline_semantics',[]):
        if span['kind']=='hidden':
            start,end = span['source_start'],span['source_end']
            text = text[:start]+re.sub(r'[^\r\n]',' ',text[start:end])+text[end:]
    return text


@dataclass(frozen=True)
class Quotation:
    start: int
    end: int
    depth: int
    parent_start: int | None
    continued_at: tuple[int, ...] = ()
    mixed_delimiters: bool = False
    missing_opening: bool = False

    @property
    def content_start(self):
        return self.start if self.missing_opening else self.start+1


@dataclass
class QuoteScan:
    quotations: list[Quotation] = field(default_factory=list)
    unresolved: list[dict] = field(default_factory=list)


SINGLE_SPEECH_SIBLING = re.compile(
    rf'[ \t]+(?:he|she|they|{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[ \t]+'
    r'(?:said|asked|answered|replied|continued|added)(?:[ \t]+[a-z]+ly)?\.[ \t]+'
    r"(?P<quote>'(?:[^'\r\n“”\"]|(?<=\w)'(?=\w))+[.!?…]')"
    r'[ \t]*(?=\n\n|\Z)')


def split_speech_report(cues, *, addressed=False, announcements=False, gesture=False, derisive_reports=False,
                        addressed_resumption=False):
    """Recognize a speech tag between independently bounded quotes."""
    actor = rf"(?:he|she|they|I|we|{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})"
    verb = rf"(?:{cues}|snarled|growled|barked|snapped)"
    report = rf"{actor}[ \t]+{verb}|{verb}[ \t]+{actor}"
    if announcements:
        manner = r"(?:[ \t]+[a-z]+ly)?"
        report += rf"|(?:{actor}[ \t]+announced|announced[ \t]+{actor}){manner}"
    quoted = r'"[^"“”\r\n]+[.!?…—–]"'
    if addressed:
        report += rf"|{actor}[ \t]+told[ \t]+{REPORT_RECEIVER}"
        quoted += r'|“[^"“”\r\n]+[.!?…—–](?:”|"(?=[^"“”\r\n]*(?:\r?\n|\Z)))'
    attachment = rf",[ \t]+{DIRECTED_REPORT_GESTURE}" if gesture else ""
    report = rf"(?:{report}){attachment}"
    if derisive_reports:
        # A second complete quote corroborates the inverted reporting clause.
        report += rf"|{DERISIVE_TAG}(?=[ \t]*\.[ \t]+(?:{quoted})[ \t]*(?:\n\n|\Z))"
    if addressed_resumption:
        addressed_tail = rf"{actor}[ \t]+said[ \t]+to[ \t]+{REPORT_RECEIVER}"
        complete = r'(?:"[^"“”\r\n]+[.!?…—–]["”]|“[^"“”\r\n]+[.!?…—–]”)'
        report += rf"|{addressed_tail}(?=\.[ \t]+{complete}[ \t]*(?:\n\n|\Z))"
        quoted += r'|"[^"“”\r\n]+[.!?…—–]”(?=[ \t]*(?:\n\n|\Z))'
    return re.compile(rf"[ \t]+(?:{report})[ \t]*(?P<stop>[,.;])[ \t]+(?:{quoted})")


def mixed_sibling_report(cues, *, interrupted_gestures=False, balanced_siblings=False, demonstration_asides=False,
                         adverbial_pronoun_asides=False):
    """Locate a complete adjacent quotation after a speech tag or interrupted gesture."""
    actor = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
    report = (
        rf'[ \t]+(?:{actor}[ \t]+(?:{cues})|(?:{cues})[ \t]+{actor})'
        r'(?:[ \t]+[a-z]+ly)?[ \t]*[,.][ \t]+')
    mixed = r'(?:"[^"“”\r\n]+[.!?…]”|“[^"“”\r\n]+[.!?…]")'
    complete = r'(?:"[^"“”\r\n]+[.!?…]"|“[^"“”\r\n]+[.!?…]”)'
    balanced = complete+r'[ \t]*(?=\n\n|\Z)'
    if balanced_siblings:
        mixed = rf'(?:{mixed}|{balanced})'
    if not (interrupted_gestures or demonstration_asides or adverbial_pronoun_asides):
        return re.compile(rf'{report}(?P<quote>{mixed})')
    siblings = [rf'{report}(?={mixed})']
    if interrupted_gestures:
        gesture = (
            r'[ \t]+(?P<gesture>he|she|they)[ \t]+(?:gestured|pointed|nodded)[ \t]+'
            r'(?:at|to|towards?)[ \t]+(?:him|her|them|us|me),[ \t]+')
        pickup = r'["“](?:\.\.\.|…)[^"“”\r\n]+[.!?…]["”]'
        siblings.append(rf'{gesture}(?={pickup})')
    if demonstration_asides:
        from .dialogue_actions import DEMONSTRATION_ASIDE

        siblings.append(rf'(?P<demonstration>{DEMONSTRATION_ASIDE.pattern})(?={balanced})')
    if adverbial_pronoun_asides:
        from .dialogue_actions import DIRECTED_WATCH_ASIDE

        siblings.append(rf'{ADVERBIAL_PRONOUN_REPORT.pattern}(?={complete}{DIRECTED_WATCH_ASIDE.pattern}{balanced})')
    return re.compile(rf'(?:{"|".join(siblings)})(?P<quote>["“][^"“”\r\n]+[.!?…]["”])')


def quotations(text, *, elided_recipients=False, repeated_nested_closer=False, recover_orphan_apostrophes=False,
               mixed_top_level=False, interrupted_quote_beats=False, postposed_mixed_reports=False,
               narrated_quote_restarts=False, adverbial_mixed_reports=False, split_report=None,
               gesture_report=None, named_cutoff_beats=False, supplemental_mixed_reports=False,
               vocal_effort_reports=False,sibling_report=None,paragraph_cutoff_restarts=False,
               mixed_elision_closers=False,anonymous_replies=False,mixed_single_siblings=False,
               adverbial_cutoff_restarts=False,postposed_outcries=False,altered_voice_reports=False,
               possessive_voice_beats=False,orphaned_double_marks=False,elided_until=False,
               corroborated_double_closers=False,reaction_double_closers=False,structured_mixed_quotes=False,
               interrupted_mixed_speech=False, malformed_speech_boundaries=False, interrupted_exclamations=False,
               mixed_quote_bridges=False, causal_elisions=False, audible_quote_asides=False,
               curly_reported_restart=False, live_speech=False, office_replies=False, witnessed_restarts=False,
               silent_restarts=False, vocal_restarts=False,named_voice_restarts=False,scene_cutoffs=False,
               printed_quote_boundaries=False,discussion_restarts=False,quiz_replies=False,news_replies=False,
               postposed_delivery=False, spluttered_questions=False):
    """Observe nested and continuing quotes at original Unicode offsets.

    This recognizes punctuation. Speaker evidence establishes whether a range
    represents dialogue, a cited title, a term, or somebody quoting earlier words.
    """
    scan = scan_quotations(text,elided_recipients,repeated_nested_closer,mixed_top_level=mixed_top_level,
                           interrupted_quote_beats=interrupted_quote_beats,postposed_mixed_reports=postposed_mixed_reports,
                           narrated_quote_restarts=narrated_quote_restarts,
                           adverbial_mixed_reports=adverbial_mixed_reports, split_report=split_report,
                           gesture_report=gesture_report,named_cutoff_beats=named_cutoff_beats,
                           supplemental_mixed_reports=supplemental_mixed_reports,
                           vocal_effort_reports=vocal_effort_reports,sibling_report=sibling_report,
                           paragraph_cutoff_restarts=paragraph_cutoff_restarts,
                           mixed_elision_closers=mixed_elision_closers,anonymous_replies=anonymous_replies,
                           mixed_single_siblings=mixed_single_siblings,adverbial_cutoff_restarts=adverbial_cutoff_restarts,
                           postposed_outcries=postposed_outcries,altered_voice_reports=altered_voice_reports,
                           possessive_voice_beats=possessive_voice_beats,orphaned_double_marks=orphaned_double_marks,
                           elided_until=elided_until,corroborated_double_closers=corroborated_double_closers,
                           reaction_double_closers=reaction_double_closers,structured_mixed_quotes=structured_mixed_quotes,
                           interrupted_mixed_speech=interrupted_mixed_speech,
                           malformed_speech_boundaries=malformed_speech_boundaries,
                           interrupted_exclamations=interrupted_exclamations,mixed_quote_bridges=mixed_quote_bridges,
                           audible_quote_asides=audible_quote_asides,curly_reported_restart=curly_reported_restart,
                           live_speech=live_speech,office_replies=office_replies,
                           witnessed_restarts=witnessed_restarts,silent_restarts=silent_restarts,
                           vocal_restarts=vocal_restarts,named_voice_restarts=named_voice_restarts,
                           scene_cutoffs=scene_cutoffs,printed_quote_boundaries=printed_quote_boundaries,
                           discussion_restarts=discussion_restarts,quiz_replies=quiz_replies,news_replies=news_replies,
                           postposed_delivery=postposed_delivery,spluttered_questions=spluttered_questions)
    if not recover_orphan_apostrophes:
        return scan
    contractions = {row['start'] for row in scan.unresolved if LEADING_CONTRACTION.match(text,row['start'])}
    if causal_elisions:
        for row in scan.unresolved:
            start = row['start']
            if CAUSAL_ELISION.match(text,start):
                lead = text[text.rfind('\n',0,start)+1:start].rstrip(' \t,')
                if lead and lead[-1].isalnum():
                    contractions.add(start)
    if not contractions:
        return scan
    # A straight apostrophe at the start of 'tis can be a printed quote.
    # Only revisit openings that never acquired a closing mark.
    recovered = scan_quotations(text,elided_recipients,repeated_nested_closer,contractions,
                                mixed_top_level=mixed_top_level,interrupted_quote_beats=interrupted_quote_beats,
                                postposed_mixed_reports=postposed_mixed_reports,narrated_quote_restarts=narrated_quote_restarts,
                                adverbial_mixed_reports=adverbial_mixed_reports, split_report=split_report,
                                gesture_report=gesture_report,named_cutoff_beats=named_cutoff_beats,
                                supplemental_mixed_reports=supplemental_mixed_reports,
                                vocal_effort_reports=vocal_effort_reports,sibling_report=sibling_report,
                                paragraph_cutoff_restarts=paragraph_cutoff_restarts,
                                mixed_elision_closers=mixed_elision_closers,anonymous_replies=anonymous_replies,
                                mixed_single_siblings=mixed_single_siblings,adverbial_cutoff_restarts=adverbial_cutoff_restarts,
                                postposed_outcries=postposed_outcries,altered_voice_reports=altered_voice_reports,
                                possessive_voice_beats=possessive_voice_beats,orphaned_double_marks=orphaned_double_marks,
                                elided_until=elided_until,corroborated_double_closers=corroborated_double_closers,
                                reaction_double_closers=reaction_double_closers,structured_mixed_quotes=structured_mixed_quotes,
                                interrupted_mixed_speech=interrupted_mixed_speech,
                                malformed_speech_boundaries=malformed_speech_boundaries,
                                interrupted_exclamations=interrupted_exclamations,mixed_quote_bridges=mixed_quote_bridges,
                                audible_quote_asides=audible_quote_asides,curly_reported_restart=curly_reported_restart,
                                live_speech=live_speech,office_replies=office_replies,
                                witnessed_restarts=witnessed_restarts,silent_restarts=silent_restarts,
                                vocal_restarts=vocal_restarts,named_voice_restarts=named_voice_restarts,
                                scene_cutoffs=scene_cutoffs,printed_quote_boundaries=printed_quote_boundaries,
                                discussion_restarts=discussion_restarts,quiz_replies=quiz_replies,news_replies=news_replies,
                                postposed_delivery=postposed_delivery,spluttered_questions=spluttered_questions)
    closed = {quote.start for quote in scan.quotations}
    ranges = {(quote.start,quote.end):quote for quote in recovered.quotations}
    for quote in scan.quotations:
        same = ranges.get((quote.start,quote.end))
        if (not same or (quote.continued_at,quote.mixed_delimiters,quote.missing_opening)!=
                (same.continued_at,same.mixed_delimiters,same.missing_opening)):
            return scan
        if (quote.parent_start is None or quote.parent_start in closed) and same.parent_start!=quote.parent_start:
            return scan
    return recovered


def mixed_double_closer(text, character, position, quote, before, *, postposed_mixed_reports=False,
                        narrated_quote_restarts=False, adverbial_mixed_reports=False, split_report=None,
                        gesture_report=None, supplemental_mixed_reports=False,vocal_effort_reports=False,
                        anonymous_replies=False,postposed_outcries=False,altered_voice_reports=False,
                        possessive_voice_beats=False,mixed_quote_bridges=False):
    if character not in ('“', '”'):
        return False
    opening = quote['start']
    spanning = '\n' in text[opening:position]
    if spanning and (not postposed_mixed_reports or character!='”' or not quote['continued_at']):
        return False
    if (not spanning and character=='”' and before in ',.!?…—–'
            and any(pattern and pattern.match(text,position+1) for pattern in (split_report,gesture_report))):
        return True
    report = MIXED_QUOTE_REPORT.match(text,position+1)
    if character == '“':
        # A reversed mark can end interrupted speech. A separate next quote
        # with introductory prose or an explicit tag corroborates the boundary.
        return bool(before in '—–' and (report or narrated_quote_restarts and (
            NARRATED_QUOTE_RESTART.match(text,position+1) or REPORTED_QUOTE_RESTART.match(text,position+1))))
    if postposed_mixed_reports and (postposed:=POSTPOSED_MIXED_REPORT.match(text,position+1)):
        if not postposed['manner'] or (
                adverbial_mixed_reports and TERMINAL_REPORT.match(text,postposed.end())):
            report = report or postposed
    if narrated_quote_restarts:
        report = report or NAMED_DELIVERY_REPORT.match(text,position+1)
    if supplemental_mixed_reports and not spanning:
        # A possessive names the group, not the person speaking for it.
        # Use it only to locate the closing delimiter.
        report = report or GROUP_MIXED_REPORT.match(text,position+1) or GRUMBLED_REPORT.match(text,position+1)
    if vocal_effort_reports and not spanning and not report:
        report = next((tag for pattern in VOCAL_EFFORT_REPORTS if (tag:=pattern.match(text,position+1))),None)
    if mixed_quote_bridges and not spanning:
        report = report or MIXED_VOCAL_BRIDGE.match(text,position+1)
    if anonymous_replies and not spanning and not report:
        report = ANONYMOUS_REPLY.match(text,position+1)
    if postposed_outcries and not spanning and before in '!?':
        report = report or OUTCRY_AND_RECOIL.match(text,position+1)
    if (altered_voice_reports and not spanning and before in ',.!?'
            and (altered:=ALTERED_VOICE_REPORT.match(text,position+1)) and ALTERED_VOICE_PICKUP.match(text,altered.end())):
        return True
    if (possessive_voice_beats and not spanning and before in '.!?…'
            and (voice:=POSSESSIVE_VOICE_BEAT.match(text,position+1)) and person_name(voice['actor'])
            and (pickup:=ALTERED_VOICE_PICKUP.match(text,voice.end())) and PARAGRAPH_TAIL.match(text,pickup.end())):
        return True
    if not spanning and report and before in ',.!?…—–':
        return True
    if before not in '.!?…—–':
        return False
    paragraph_end = text.find('\n\n', position+1)
    paragraph_end = len(text) if paragraph_end < 0 else paragraph_end
    if text[position+1:paragraph_end].strip():
        return False
    if not spanning:
        return True
    paragraph_start = text.rfind('\n\n', 0, opening)
    paragraph_start = 0 if paragraph_start < 0 else paragraph_start + 2
    return REPORTED_QUOTE_RESUMPTION.search(text,paragraph_start,opening) is not None


CUTOFF_ACTION = (r'[A-Z][\w’-]*[ \t]+(?:[a-z]+ly[ \t]+)?'
                 r'(?:flinched|blinked|froze|paused|caught (?:himself|herself))\.')
PARAGRAPH_CUTOFF_ACTION = re.compile(r'[ \t]*\n\n[ \t]*'+CUTOFF_ACTION+r'[ \t]*\n\n[ \t]*["“][—–]')
INLINE_CUTOFF_ACTION = re.compile(r'[ \t]+'+CUTOFF_ACTION+r'[ \t]+["“]')
INLINE_CUTOFF_REACTION = re.compile(
    r'[ \t]+(?P<subject>He|She|They) (?:had )?got (?:too )?carried away'
    r'(?:;[^"“”\n]{1,240})?\.[ \t]+“')
INLINE_INTERRUPTED_PROSE = re.compile(
    rf'[ \t]+(?:He|She|They|{PERSON_TOKEN}) (?:had )?got (?:too |a little )?carried away'
    r'(?:;[^.!?;"“”\r\n]{1,140})?\.[ \t]+(?=“[^“”\s][^“”\r\n]{0,380}”)')


CUTOFF_BEFORE_COMPLETE_QUOTE = re.compile(
    rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})[ \t]+'
    r'(?:flinched|blinked|froze|paused|(?:looked|seemed|appeared) [^\W\d_]+(?: [^\W\d_]+)?)'
    r'(?:,[ \t]+(?:as if|as though|like)[ \t]+[^.!?;:“”"\r\n]{1,110})?\.'
    r'[ \t]+(?P<quote>“[^“”"\r\n]{1,240}[.!?…—–]”)[ \t]*(?=\n\n|\Z)')
REVERSED_SPEECH_PREFIX = re.compile(
    rf'[ \t]+(?:he|she|I) (?:said|called|whispered|replied)\.[ \t]+'
    rf'{PERSON_TOKEN} (?:froze|flinched|blinked|paused|started)\.[ \t]*')
REVERSED_SPEECH_TAIL = re.compile(r'[A-Z][^"“”\r\n]{1,110}[.!?]"[ \t]*(?=\n\n|\Z)')
ECHO_PARAGRAPH = re.compile(
    r'"(?P<echo>[^\W\d_]{2,24})\?"[ \t]*\n\n[ \t]*“(?:Oh[,. ]+)?(?:yes|yeah|right)[.,!]',re.I)
INTERRUPTED_EXCLAMATION = re.compile(
    rf'\w+(?: \w+){{0,2}}(?:…|\.{{3}})"[ \t]*\n\n[ \t]*["“]'
    r'(?:What|What is it|What happened)\?["”][ \t]*\n\n[ \t]*["“]'
    rf'{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}, [^"“”\n]{{3,150}}[!?]["”]'
    r'[ \t]+(?:he|she) (?:said|answered|replied)(?: [a-z]+ly)?\.[ \t]*(?=\n\n|\Z)')


def unclosed_speech_before_echo(text,position,opening):
    """Close the preceding paragraph at its printed end when the next two turns echo and answer it."""
    if opening['opening']!='“' or not (echo:=ECHO_PARAGRAPH.match(text,position)):
        return None
    end = position-2
    if text[end:position]!='\n\n' or '\n' in text[opening['start']:end] or text[end-1] not in '.!?':
        return None
    word = re.escape(echo['echo'])
    if re.search(rf'\b{word}\b[^"“”\n.!?]{{0,42}}[.!?]$',text[opening['start']:end],re.I):
        return end



POSTPOSED_RESTART_VERB = rf'(?:{REPORT_VERB}|gasped|rasped|muttered|cried|groaned|hissed)'
RESTART_REPORT = rf'[ \t]+(?:{REPORT_SUBJECT} {POSTPOSED_RESTART_VERB}|{POSTPOSED_RESTART_VERB} {REPORT_SUBJECT})'
REPORTED_RESTART_BEAT = re.compile(
    RESTART_REPORT+r'(?:[,;][ \t]+[^.!?;:“”"\r\n]{1,90}|[ \t]+(?:rushing|turning|looking|nodding|pointing|waving|gesturing|leaning)'
    r'\b[^.!?;:“”"\r\n]{0,70})?\.'
    r'(?:[ \t]+(?:He|She|They|His|Her|Their|[A-Z][a-z]+ly)\b[^.!?;:“”"\r\n]{2,135}\.){0,2}'
    rf'[ \t]+(?P<quote>{BOUNDED_QUOTED_SENTENCE})')
CONTINUING_RESTART_BEAT = re.compile(
    RESTART_REPORT+
    r'(?:, (?:shaking (?:his|her|their) head|nodding|blinking|frowning|wincing|(?:a little |faintly )?[a-z]+ed)'
    r'| (?:rushing|turning|looking|nodding|pointing|waving|gesturing|leaning)\b[^.!?;:“”"\r\n]{0,70}'
    r'|; (?:his|her|their) voice (?:sounded|was|came out) [^.!?;:“”"\r\n]{1,65})?\.'
    r'(?:[ \t]+(?:He|She|They) (?:swam|walked|stepped|moved|turned|leaned)\b[^.!?;:“”"\r\n]{1,100}\.'
    r'|[ \t]+(?:His|Her|Their) (?:hair|hands|clothes|cheeks) (?:had |had gone |was |were )'
    r'[^.!?;:“”"\r\n]{1,100}\.)?'
    rf'[ \t]+{BOUNDED_QUOTED_SENTENCE}')
RESTART_REACTION = re.compile(
    rf'[ \t]*\n\n[ \t]*(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) '
    r'(?:(?:just|only|merely|[a-z]+ly) )?(?:blinked|flinched|froze|paused)'
    r'(?: at (?:him|her|them|me))?\.')
SILENT_RESTART = re.compile(
    r'[ \t]*\n\n[ \t]*[^"“”\r\n.!?]{1,180}\b(?:in silence|without speaking|without a word)\.')
COMPLETE_NAMED_RESTART = re.compile(
    r'[ \t]*\n\n[ \t]*(?P<quote>"[^"“”\r\n]{1,180}[,.!?…]"|“[^"“”\r\n]{1,180}[,.!?…]”)'
    rf'[ \t]+(?:said|asked|replied|answered)[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})'
    r'\.[ \t]*(?=\n\n|\Z)')
VOCAL_OPENING = re.compile(r'(?P<subject>He|She|They) (?:chuckled|laughed|gasped|started to speak)\.[ \t]*')
NAMED_THROAT_CLEAR = (
    rf'[ \t]*(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?P<verb>cleared) '
    r'(?:his|her|their) throat')
NAMED_VOCAL_PREPARATION = re.compile(NAMED_THROAT_CLEAR+r'[—–][ \t]*')
NAMED_INTRODUCTION_PREPARATION = re.compile(NAMED_THROAT_CLEAR+r'\.[ \t]*')
PREPARED_SELF_INTRODUCTION = re.compile(
    rf"(?:I am|I[’\x27]m) (?P<given>{PERSON_TOKEN}) (?P<surname>{PERSON_TOKEN}(?: {PERSON_TOKEN})?)[.!]")
VOCAL_CUTOFF = re.compile(r'[ \t]*\n\n[ \t]*(?:(?:Then|But) )?(?P<subject>he|she|they) '
                          r'(?:choked|broke off|stopped short|fell silent)\.[ \t]*(?=\n\n|\Z)',re.I)
RESTART_PROSE = re.compile(
    r'\n\n(?![ \t]*["“”*#])[ \t]*[^"“”\r\n]{11,359}[.!?…][ \t]*(?=\n\n|\Z)')
RESTART_ADDRESSEE = re.compile(
    r'\n\n[ \t]*(?P<quote>"[^"“”\r\n]{1,180}[,.!?…]"|“[^"“”\r\n]{1,180}[,.!?…]”)'
    rf'[ \t]+{POSTPOSED_RESTART_VERB}[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})\.')
NAMED_VOICE_RESTART = re.compile(
    rf'[ \t]+(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})'
    r'[ \t]+(?:struggled|was struggling|tried|was trying) to (?:find|steady) (?:his|her|their) voice\.'
    r'[ \t]+(?P<quote>“[^"“”\r\n]{1,180}[.!?]”)[ \t]*(?=\n\n|\Z)')
NAMED_QUESTION_LEAD = re.compile(
    rf'[ \t]*(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}}) (?P<verb>asked) the question'
    r'(?: on (?:everyone|everybody)[’\x27]s mind)?'
    r'[—–]the question [^"“”\r\n.!?—–]{4,130}[—–][ \t]*')
HALTING_SPEECH_RESTART = re.compile(
    r'[ \t]+(?:he|she) (?:choked up|lost (?:his|her) voice|trailed off)\.[ \t]*\n\n'
    r'[ \t]*(?:(?:Another|A) (?:long|brief) silence|Silence)\.[ \t]*\n\n'
    r'[ \t]*(?P<quote>"[^"“”\r\n]{5,500}[.!?]["”]|“[^"“”\r\n]{5,500}[.!?]”)[ \t]*(?=\n\n|\Z)')
ADVERBIAL_PRONOUN_RESTART = re.compile(
    r'[ \t]+(?:he|she) (?:said|asked|replied|answered) [a-z]+ly\.[ \t]+'
    r'(?P<quote>"[^"“”\r\n]{5,500}[.!?]"|“[^"“”\r\n]{5,500}[.!?]”)[ \t]*(?=\n\n|\Z)')
INTERRUPTING_LAUGH = re.compile(
    r'\n\n[ \t]*The [a-z-]+ (?:laughed|bellowed|roared)\.'
    r'(?:[ \t]+It [^"“”\r\n.!?]{4,80}\.)?[ \t]*\n\n'
    r'[ \t]*[A-Z][A-Z0-9\x27’ ,—–]{8,130}[!?][ \t]*(?=\n\n|\Z)')
COMMAND_BEFORE_REPLY = re.compile(
    rf'“[^"“”\r\n]{{1,60}}!”[ \t]+(?:growled|said|shouted|called) '
    rf'(?P<actor>{PERSON_TOKEN}(?: {PERSON_TOKEN}){{0,2}})\.'
    r'[ \t]+(?:Her|His) [^"“”\r\n]{12,200}\.[ \t]*$')


def vocal_quote_restart(text, start, position):
    """Corroborate a cut-off voice with a separately tagged reply from the addressee."""
    p = text.rfind('\n\n',0,start)
    opening = VOCAL_OPENING.fullmatch(text,0 if p<0 else p+2,start)
    cutoff = VOCAL_CUTOFF.match(text,position+1)
    if not (opening and cutoff and opening['subject'].casefold()==cutoff['subject'].casefold()):
        return None
    cursor = cutoff.end()
    for _ in range(4):
        if reply:=RESTART_ADDRESSEE.match(text,cursor):
            if (name:=person_name(reply['actor'])) and re.search(
                    rf',[ \t]+{re.escape(name)}[ \t]*[,!?]',text[start+1:position],re.I):
                return reply
            return None
        if not (prose:=RESTART_PROSE.match(text,cursor)):
            break
        cursor = prose.end()
    return None


def named_voice_restart(text,start,position):
    """Use a named vocal struggle and the repeated opening words to close a cutoff."""
    if text[start]!='“' or text[position]!='“' or text[position-1] not in '—–':
        return None
    paragraph = text.rfind('\n\n',0,start)
    if text[paragraph+2 if paragraph>=0 else 0:start].strip():
        return None
    if (restart:=NAMED_VOICE_RESTART.match(text,position+1)) and person_name(restart['actor']):
        interrupted = text[start+1:position-1].strip().casefold().replace('’',"'")
        resumed = restart['quote'][1:-1].lstrip().casefold().replace('’',"'")
        if (re.fullmatch(r"[a-z][a-z' -]{0,40}[a-z]",interrupted)
                and re.match(rf'{re.escape(interrupted)}\b',resumed)):
            return restart
    return None


def witnessed_quote_restart(text,position,opening, *, silent_restarts=False,vocal_restarts=False,
                            named_voice_restarts=False,scene_cutoffs=False):
    """Find the independent reply that corroborates a mismatched closing mark."""
    start = opening['start']
    character = text[position]
    if opening['continued_at'] or '\n' in text[start:position]:
        return None
    if ((opening['opening'],character) in (('"','”'),('“','"'))
            and text[position-1] in ',.!?…'):
        if sibling:=REPORTED_RESTART_BEAT.match(text,position+1):
            return sibling
        if scene_cutoffs and (sibling:=ADVERBIAL_PRONOUN_RESTART.match(text,position+1)):
            return sibling
        if ((reaction:=CUTOFF_BEFORE_COMPLETE_QUOTE.match(text,position+1))
                and person_name(reaction['actor'])):
            return reaction
    if (opening['opening']==character=='“'
            and text[max(start+1,position-8):position].rstrip(' \t').endswith(('…','...','—','–'))
            and (beat:=RESTART_REACTION.match(text,position+1)) and person_name(beat['actor'])):
        report = REPORTED_CURLY_QUOTE_RESTART.match(text,beat.end())
        if report and person_name(report['actor']):
            return report
    if (silent_restarts and opening['opening']==character=='“' and text[position-1] in '—–'
            and (silence:=SILENT_RESTART.match(text,position+1))
            and (first:=COMPLETE_NAMED_RESTART.match(text,silence.end()))
            and (second:=COMPLETE_NAMED_RESTART.match(text,first.end()))
            and (speaker:=person_name(first['actor'])) and (other:=person_name(second['actor']))
            and set(normalize_name(speaker).split()).isdisjoint(normalize_name(other).split())):
        return first
    if (vocal_restarts and opening['opening']=='“' and character=='"' and text[position-1] in '—–'):
        if (restart:=vocal_quote_restart(text,start,position)) or (
                scene_cutoffs and (restart:=HALTING_SPEECH_RESTART.match(text,position+1))):
            return restart
    if named_voice_restarts:
        return named_voice_restart(text,start,position)
    return None


def interrupted_before_reply(text,position,opening):
    if (text[position]!='“' or opening['opening']!='"' or text[position-1] not in '—–'
            or opening['continued_at'] or '\n' in text[opening['start']:position]
            or not INTERRUPTING_LAUGH.match(text,position+1)):
        return False
    paragraph = text.rfind('\n\n',0,opening['start'])
    lead = text[paragraph+2 if paragraph>=0 else 0:opening['start']]
    return bool((tag:=COMMAND_BEFORE_REPLY.search(lead)) and person_name(tag['actor']))


def closes_before_action(text, position, opening, *, narrated_quote_restarts=False, named_cutoff_beats=False,
                         paragraph_cutoff_restarts=False,adverbial_cutoff_restarts=False,mixed_quote_bridges=False,
                         curly_reported_restart=False):
    cutoff = text[position-1] in '—–' or named_cutoff_beats and text.endswith('--',opening,position)
    if not cutoff or '\n' in text[opening:position]:
        return False
    character = text[position]
    if character == '“':
        if named_cutoff_beats and (reaction:=CUTOFF_BEFORE_COMPLETE_QUOTE.match(text,position+1)):
            return bool(person_name(reaction['actor']))
        return PARAGRAPH_CUTOFF_ACTION.match(text,position+1) is not None
    if character=='"' and paragraph_cutoff_restarts:
        next_turn = NAMED_GAZE_QUOTE_RESTART.match(text,position+1)
        if REPORTED_QUOTE_RESTART.match(text,position+1) or next_turn and person_name(next_turn['actor']):
            return True
        if (curly_reported_restart and (next_report:=REPORTED_CURLY_QUOTE_RESTART.match(text,position+1))
                and person_name(next_report['actor'])):
            return True
        if (adverbial_cutoff_restarts and (next_report:=ADVERBIAL_REPORTED_QUOTE_RESTART.match(text,position+1))
                and person_name(next_report['actor'])):
            return True
    if character != '"':
        return False
    if INLINE_CUTOFF_ACTION.match(text,position+1):
        return True
    if mixed_quote_bridges:
        return INLINE_INTERRUPTED_PROSE.match(text,position+1) is not None
    return narrated_quote_restarts and INLINE_CUTOFF_REACTION.match(text,position+1) is not None


def scan_quotations(text, elided_recipients, repeated_nested_closer, lexical_openings=(), *,
                    mixed_top_level=False, interrupted_quote_beats=False, postposed_mixed_reports=False,
                    narrated_quote_restarts=False, adverbial_mixed_reports=False, split_report=None,
                    gesture_report=None,named_cutoff_beats=False,supplemental_mixed_reports=False,
                    vocal_effort_reports=False,sibling_report=None,paragraph_cutoff_restarts=False,
                    mixed_elision_closers=False,anonymous_replies=False,mixed_single_siblings=False,
                    adverbial_cutoff_restarts=False,postposed_outcries=False,altered_voice_reports=False,
                    possessive_voice_beats=False,orphaned_double_marks=False,elided_until=False,
                    corroborated_double_closers=False,reaction_double_closers=False,structured_mixed_quotes=False,
                    interrupted_mixed_speech=False, malformed_speech_boundaries=False, interrupted_exclamations=False,
                    mixed_quote_bridges=False, audible_quote_asides=False, curly_reported_restart=False,
                    live_speech=False, office_replies=False, witnessed_restarts=False,silent_restarts=False,
                    vocal_restarts=False,named_voice_restarts=False,scene_cutoffs=False,
                    printed_quote_boundaries=False,discussion_restarts=False,quiz_replies=False,news_replies=False,
                    postposed_delivery=False, spluttered_questions=False):
    if office_replies:
        from .dialogue_live_speech import unclosed_office_reply

    if live_speech:
        from .dialogue_live_speech import radio_handoff
    if printed_quote_boundaries:
        from .cast_quotation_use import inscription_label
    if discussion_restarts:
        from .dialogue_live_speech import resumed_discussion
    if quiz_replies:
        from .dialogue_lessons import closes_quiz_reason

    if spluttered_questions:
        from .dialogue_scouting import SPLUTTERED_QUESTION

    result = QuoteScan()
    stack = []
    sibling_ends = {}
    bare_question_ends = {}
    if news_replies:
        from .dialogue_news import mixed_news_closers

        sibling_ends.update(mixed_news_closers(text))
    line_has_text = False
    backslashes = 0
    for position, character in enumerate(text):
        escaped = bool(backslashes % 2)
        backslashes = backslashes + 1 if character == '\\' else 0
        if character == '\n':
            line_has_text = False
            continue
        at_line_start = not line_has_text
        line_has_text = line_has_text or not character.isspace()
        if escaped or position in lexical_openings:
            continue
        before = text[position-1] if position else ''
        after = text[position+1] if position+1 < len(text) else ''
        if (spluttered_questions and character=='”' and before in '!?'
                and len(stack)==1 and stack[0]['opening']=='"' and not stack[0]['continued_at']
                and '\n' not in text[stack[0]['start']:position]
                and (pickup:=SPLUTTERED_QUESTION.match(text,position+1))
                and person_name(pickup['name'])):
            result.quotations.append(Quotation(stack.pop()['start'],position+1,0,None,mixed_delimiters=True))
            bare_question_ends[pickup.end('quote')-1] = pickup.start('quote')
            continue
        if not stack and position in bare_question_ends:
            result.quotations.append(Quotation(bare_question_ends[position],position+1,0,None,missing_opening=True))
            continue
        if (quiz_replies and character=='”' and before in '.!?' and stack and stack[0]['opening']=='"'
                and (len(stack)==1 or len(stack)==2 and stack[1]['start']==stack[0]['start']+1
                     and stack[1]['opening'] in ("'",'‘'))
                and closes_quiz_reason(text,stack[0]['start'],position)):
            result.quotations.append(Quotation(stack[0]['start'],position+1,0,None,mixed_delimiters=True))
            stack.clear()
            continue
        if (discussion_restarts and at_line_start and character=='“' and len(stack)==1
                and stack[0]['opening']=='"' and not stack[0]['continued_at']
                and (discussion:=resumed_discussion(text,stack[0]['start']))
                and discussion.start('first')==position):
            opening = stack.pop()
            result.quotations.append(Quotation(opening['start'],discussion.end('opening'),0,None,mixed_delimiters=True))
        if malformed_speech_boundaries:
            if (character=='"' and at_line_start and len(stack)==1
                    and (end:=unclosed_speech_before_echo(text,position,stack[-1]))):
                opening = stack.pop()
                result.quotations.append(Quotation(opening['start'],end,0,None,mixed_delimiters=True))
            if (character=='”' and not stack and result.quotations and (last:=result.quotations[-1]).depth==0
                    and REVERSED_SPEECH_PREFIX.fullmatch(text,last.end,position)
                    and REVERSED_SPEECH_TAIL.match(text,position+1)):
                stack.append({'opening':'”','closing':'"','start':position,'continued_at':[]})
                continue
        if (office_replies and not stack and character=='“'
                and (end:=unclosed_office_reply(text,position))):
            result.quotations.append(Quotation(position,end,0,None,mixed_delimiters=True))
            continue
        if (printed_quote_boundaries and character=='”' and not stack and result.quotations
                and not (last:=result.quotations[-1]).depth
                and (bid:=AUCTION_BID_CONTINUATION.match(text,last.end)) and bid.end()==position
                and person_name(bid['actor'])):
            result.quotations.append(Quotation(bid.start('quote'),position+1,0,None,missing_opening=True))
            continue
        if orphaned_double_marks and not stack:
            if (character in ('"','”') and before=='?' and result.quotations
                    and (last:=result.quotations[-1]).depth==0
                    and REPORTED_FIRST_PERSON_REPLY.match(text,position+1)):
                start = text.rfind('\n\n',last.end,position)
                if (start>=0 and not text[last.end:start].strip()
                        and BARE_REPLIED_QUESTION.fullmatch(text,start+2,position)):
                    start += 2
                    while text[start] in ' \t':
                        start += 1
                    result.quotations.append(Quotation(start,position+1,0,None,missing_opening=True))
                    continue
            if character=='“' and before in '—–' and INDEPENDENT_QUOTED_PARAGRAPH.match(text,position+1):
                paragraph = text.rfind('\n\n',0,position)
                prose = text[paragraph+2 if paragraph>=0 else 0:position]
                if not any(mark in prose for mark in '"“”'):
                    continue
        if character in ("'", '’'):
            if before.isalnum() and after.isalnum():
                continue
            if character == "'" and before.isspace() and SPACED_CONTRACTION.match(text, position+1):
                continue
            if (elided_until and character=="'" and not stack and before in ' \t'
                    and ELIDED_UNTIL.match(text,position+1)):
                paragraph_start = text.rfind('\n',0,position)+1
                paragraph_end = text.find('\n',position)
                action = UNTIL_ACTION.search(text,paragraph_start,position)
                if (action and action['verb'].casefold() not in UNTIL_QUOTING_VERBS
                        and not INLINE_SINGLE_CLOSER.search(text,position+1,len(text) if paragraph_end<0 else paragraph_end)):
                    continue
            if (elided_recipients and not stack and character=="'" and before.isspace()
                    and RECIPIENT_PREFIX.search(text,max(0,position-12),position)
                    and (recipient:=ELIDED_RECIPIENT.match(text,position+1))
                    and recipient[0].casefold() not in TITLES):
                continue
        # A dialect apostrophe may have looked like a nested single quote.
        # Close its enclosing double quotation at the real printed delimiter.
        if (len(stack) >= 2 and stack[-1]['opening'] in ("'", '‘') and not after.isalnum()
                and character in ('"', '”') and character == stack[-2]['closing']):
            stack.pop()
        elif (mixed_elision_closers and len(stack)==2 and stack[-2]['opening']=='“'
              and character=='"' and before in '.!?'
              and CURLY_CONTRACTION.match(text,stack[-1]['start'])
              and '\n' not in text[stack[-2]['start']:position]
              and PARAGRAPH_TAIL.match(text,position+1)):
            # The unpaired single mark starts a lexical elision. The complete
            # sentence and paragraph edge corroborate the outer closing mark.
            stack.pop()
        elif (interrupted_mixed_speech and len(stack)==2 and stack[-1]['opening'] in ('‘',"'")
              and (stack[0]['opening'],character) in (('"','”'),('“','"'))
              and before in '.!?' and '\n' not in text[stack[0]['start']:position]
              and PARAGRAPH_TAIL.match(text,position+1)
              and (CURLY_CONTRACTION.match(text,stack[-1]['start'])
                   or ELIDED_UNTIL.match(text,stack[-1]['start']+1))):
            stack.pop()
        if (stack and at_line_start and character == stack[-1]['opening']
                and (character not in ('"', "'") or after and not after.isspace())):
            stack[-1]['continued_at'].append(position)
            continue
        closes = bool(stack and character == stack[-1]['closing'])
        mixed = False
        if (repeated_nested_closer and len(stack)>=2 and character=='“' and stack[-1]['opening']=='“'
                and after!='”' and after==stack[-2]['closing']
                and (before in '.!?,;:—–…' or text.endswith('--',0,position))):
            # The parent closes at the following mark. This repeated opener
            # closes the child while its printed glyph and offsets stay intact.
            closes = mixed = True
        elif (structured_mixed_quotes and len(stack)>=2
              and (stack[-1]['opening'],character) in (('‘',"'"),("'",'’'))
              and stack[-2]['closing']==after and '\n' not in text[stack[-1]['start']:position]
              and (before.isalnum() or before in '.!?,;:…—–')):
            # The following delimiter closes the surrounding quotation.
            closes = mixed = True
        elif (printed_quote_boundaries and len(stack)==1 and before in '.!?'
              and ((stack[-1]['opening'],character)==('‘',"'")
                   and inscription_label(text,stack[-1]['start'],position+1)
                   or (stack[-1]['opening'],character)==('"','”')
                   and '\n' not in text[stack[-1]['start']:position]
                   and INVERTED_WEAPON_REPORT.match(text,position+1))):
            closes = mixed = True
        elif (audible_quote_asides and len(stack)==1 and stack[-1]['opening']=='"'
              and '\n' not in text[stack[-1]['start']:position]
              and (character=='”' and before in ',.!?…' and REPORTED_QUOTE_WITH_SOUND.match(text,position+1)
                   or character=='“' and before in '—–' and AUDIBLE_QUOTE_AFTER_CUTOFF.match(text,position+1))):
            closes = mixed = True
        elif (postposed_delivery and len(stack)==1 and before in '!?'
              and (stack[-1]['opening'],character) in (('“','"'),('"','”'))
              and not stack[-1]['continued_at'] and closes_postposed_delivery(text,stack[-1]['start'],position)):
            closes = mixed = True
        elif (interrupted_mixed_speech and len(stack)==1 and before in '—–'
              and '\n' not in text[stack[0]['start']:position]
              and ((stack[0]['opening'],character) in (('“','"'),('"','”'))
                   and DASHED_GESTURE.match(text,position+1)
                   or character=='“' and NARRATED_REVERSED_CUTOFF.match(text,position+1))):
            closes = mixed = True
        elif (interrupted_exclamations and len(stack)==1 and stack[-1]['opening']=='“' and character=='"'
              and (before=='…' or text.endswith('...',0,position))
              and INTERRUPTED_EXCLAMATION.match(text,stack[-1]['start']+1)):
            # A complete question and an addressed answer confirm the turn break.
            closes = mixed = True
        elif len(stack)==1 and sibling_ends.get(stack[-1]['start'])==position:
            mixed = character!=stack[-1]['closing']
            closes = True
        elif (live_speech and len(stack)==1 and character=='“' and before in '.!?'
              and not stack[-1]['continued_at'] and (handoff:=radio_handoff(text,stack[-1]['start'],position+1))):
            for turn in ('first','last'):
                sibling_ends[handoff.start(turn)] = handoff.end(turn)-1
            closes = mixed = True
        elif (mixed_single_siblings and len(stack)==1 and stack[-1]['opening']=="'" and character=='”'
              and before in ',!?…' and '\n' not in text[stack[-1]['start']:position]
              and not stack[-1]['continued_at']
              and (sibling:=SINGLE_SPEECH_SIBLING.match(text,position+1))):
            sibling_ends[sibling.start('quote')] = sibling.end('quote')-1
            closes = mixed = True
        elif (sibling_report and len(stack)==1 and before in ',.!?…—–'
              and (stack[-1]['opening'],character) in (('"','”'),('“','"'))
              and '\n' not in text[stack[-1]['start']:position]
              and (sibling:=sibling_report.match(text,position+1))
              and (not (sibling.groupdict().get('gesture') or sibling.groupdict().get('demonstration'))
                   or text.endswith(('...','…'),0,position))):
            # The adjacent quote supplies a second verified boundary. Its
            # speaker remains independent of this punctuation recovery.
            sibling_ends[sibling.start('quote')] = sibling.end('quote')-1
            closes = mixed = True
        elif (corroborated_double_closers and len(stack)==1 and before in ',.!?…—–'
              and (stack[-1]['opening'],character) in (('"','”'),('“','"'))
              and '\n' not in text[stack[-1]['start']:position]
              and (tail:=CORROBORATING_QUOTE_TAIL.match(text,position+1) or
                   reaction_double_closers and REACTION_QUOTE_TAIL.match(text,position+1) or
                   structured_mixed_quotes and before in ',.!?'
                   and BOUNDED_NARRATIVE_TAIL.match(text,position+1) or
                   interrupted_mixed_speech and NOMINAL_VOICE_REPORT.match(text,position+1))
              and (not (name:=tail.groupdict().get('name')) or person_name(name))):
            if tail['quote']:
                sibling_ends[tail.start('quote')] = tail.end('quote')-1
            closes = mixed = True
        elif (witnessed_restarts and len(stack)==1
              and (restart:=witnessed_quote_restart(text,position,stack[-1],silent_restarts=silent_restarts,
                                                   vocal_restarts=vocal_restarts,named_voice_restarts=named_voice_restarts,
                                                   scene_cutoffs=scene_cutoffs))):
            sibling_ends[restart.start('quote')] = restart.end('quote')-1
            closes = mixed = True
        elif scene_cutoffs and len(stack)==1 and interrupted_before_reply(text,position,stack[-1]):
            closes = mixed = True
        elif stack and character == '"' and stack[-1]['closing'] == '”' and before in '.!?,;:':
            paragraph_end = text.find('\n\n', position)
            paragraph_end = len(text) if paragraph_end < 0 else paragraph_end
            # A closing curly quote may belong to a complete next turn.
            enclosed = text.find('”', position+1, paragraph_end) >= 0
            mixed = not enclosed or bool(
                gesture_report and len(stack)==1 and '\n' not in text[stack[-1]['start']:position]
                and gesture_report.match(text,position+1))
            closes = closes or mixed
        elif (mixed_top_level and len(stack) == 1 and stack[-1]['opening'] == '"'
              and mixed_double_closer(text,character,position,stack[-1],before,
                                      postposed_mixed_reports=postposed_mixed_reports,
                                      narrated_quote_restarts=narrated_quote_restarts,
                                      adverbial_mixed_reports=adverbial_mixed_reports, split_report=split_report,
                                      gesture_report=gesture_report,
                                      supplemental_mixed_reports=supplemental_mixed_reports,
                                      vocal_effort_reports=vocal_effort_reports,anonymous_replies=anonymous_replies,
                                      postposed_outcries=postposed_outcries,altered_voice_reports=altered_voice_reports,
                                      possessive_voice_beats=possessive_voice_beats,mixed_quote_bridges=mixed_quote_bridges)):
            closes = mixed = True
        elif (interrupted_quote_beats and len(stack) == 1 and stack[-1]['opening'] == '“'
              and character in ('"', '“') and closes_before_action(text,position,stack[-1]['start'],
                  narrated_quote_restarts=narrated_quote_restarts,named_cutoff_beats=named_cutoff_beats,
                  paragraph_cutoff_restarts=paragraph_cutoff_restarts,
                  adverbial_cutoff_restarts=adverbial_cutoff_restarts,mixed_quote_bridges=mixed_quote_bridges,
                  curly_reported_restart=curly_reported_restart)):
            closes = mixed = True
        if closes:
            opening = stack.pop()
            result.quotations.append(Quotation(
                opening['start'], position+1, len(stack), stack[-1]['start'] if stack else None,
                tuple(opening['continued_at']), mixed or opening['opening']=='”'))
            continue
        if character not in DELIMITERS:
            continue
        if character in ('"', "'") and (before.isalnum() or before in ('′', '″')):
            # Word apostrophes and measurement marks do not open speech.
            continue
        stack.append({'opening':character, 'closing':DELIMITERS[character], 'start':position,
                      'continued_at':[]})
    result.quotations.sort(key=lambda quote:(quote.start, -quote.end))
    result.unresolved = [{'start':opening['start'], 'end':len(text), 'reason':'unclosed_quotation'}
                         for opening in stack]
    return result


def additional_report_patterns(adverb):
    from .performance import ATTRIBUTION, ROLE_DETERMINER, ROLE_TAIL, ROLE_WORD

    # The first viable role boundary leaves an adverb like "smugly" with
    # the narrator's reporting clause, outside the character's printed name.
    actor = rf'(?P<actor>{ATTRIBUTION}|{ROLE_DETERMINER}\s+(?:{ROLE_WORD}\s+){{0,3}}?{ROLE_TAIL}{ROLE_WORD})'
    verb = r'(?P<verb>intoned|interrupted|called(?:\s+out)?)(?!\w)'
    origin = r'(?:[ \t]+(?:from|on seeing|on hearing|on receiving)[ \t]+[^,.!?;:\r\n“”"]{1,96})?'
    profession = rf'(?:[ \t]+the[ \t]+(?:{ROLE_WORD}[ \t]+){{0,2}}{ROLE_WORD})?'
    end = r'(?=[ \t]*[,.;!?…:—–]|\s*$)'
    normal = rf'{actor}{adverb}\s+{verb}{adverb}{origin}'
    inverted = rf'{verb}\s+{actor}{profession}{adverb}{origin}'
    return (
        re.compile(rf'(?<!\w){normal}\s*[:,]\s*$'),
        re.compile(rf'\s*,?\s*{normal}{end}'),
        re.compile(rf'\s*,?\s*{inverted}{end}'),
        re.compile(rf'\s*,?\s*(?P<verb>went)\s+{actor}{adverb}{end}'),
    )


def vocal_inversion(actor):
    from .dialogue_identity import person_name
    from .dialogue_titles import OFFICES

    head = actor.casefold().split()[-1]
    return bool(person_name(actor) or head in OFFICES or head in {
        'man','woman','person','child','boy','girl','priest','pastor','monk','nun','guard',
        'teacher','tutor','soldier','narrator','voice','speaker','stranger','waiter','singer',
    })


def isolated_vocal_tag(prefix, suffix):
    """Return an explicit, one-name reporting clause on exactly one side."""
    after = bool(suffix.strip())
    if after and prefix.strip():
        return None,None
    if after:
        match = next((found for pattern in SIMPLE_VOCAL_AFTER if (found:=pattern.fullmatch(suffix))),None)
    else:
        match = SIMPLE_VOCAL_BEFORE.fullmatch(prefix)
    if not match:
        return None,None
    actor = match['actor']
    if not bare_reporting_name(actor):
        return None,None
    return (None,match) if after else (match,None)


def reporting_actor(match):
    if not match:
        return None
    from .dialogue_titles import ABBREVIATIONS

    actor = ' '.join(match['actor'].casefold().split())
    if (actor in ('a voice','another voice','some voice') or actor.split()[-1].rstrip('.') in ABBREVIATIONS
            or re.search(r'\b(?:some\s*one|somebody|anyone)\b',actor)):
        return None
    return match


def nominal_report_end(actor, *, household_roles=False, established=frozenset(), plain_manner=False):
    from .dialogue_identity import person_name
    from .dialogue_titles import OFFICES
    from .performance import ROLE_DETERMINER

    if (not (determiner:=re.match(rf'{ROLE_DETERMINER}\s+',actor))
            or not (adverb := REPORTING_ADVERB.search(actor))):
        return len(actor)
    subject = actor[:adverb.start()]
    if re.search(rf'\s{ROLE_DETERMINER}\s',subject):
        return len(actor)
    head = subject.split()[-1].casefold()
    distinct_name = (established and head not in ('other','lad','one')
                     and ' '.join(subject.casefold().split()) in established
                     and person_name(subject[determiner.end():]))
    if (distinct_name or REPORTING_HEAD.search(subject) or head in OFFICES
            or household_roles and head.rsplit('-',1)[-1] in ('master','mistress')
            or plain_manner and UNAMBIGUOUS_MANNER.fullmatch(actor,adverb.start())):
        return adverb.start()
    return len(actor)


def reporting_subject(actor, inverted):
    """Locate the subject inside a broad capture of a reporting clause."""
    from .dialogue_identity import person_name
    from .performance import ROLE_DETERMINER

    determiner = re.match(rf'{ROLE_DETERMINER}\s+',actor)
    adverb = REPORTING_ADVERB.search(actor)
    if determiner is None or adverb is None or determiner.end()>=adverb.start():
        return 0,len(actor)
    subject = actor[determiner.end():adverb.start()]
    if inverted:
        # Existing nominal rules resolve these roles after nearby speech is attributed.
        # Moving those bindings earlier can give a neighboring pronoun the wrong speaker.
        if nominal_report_end(actor,household_roles=True)!=len(actor):
            return 0,len(actor)
        if not re.search(rf'\s{ROLE_DETERMINER}\s',subject) and (
                subject.split()[-1].casefold() in REPORTING_SUBJECT_HEADS
                or subject.casefold() not in ('other','one','former','latter') and person_name(subject)):
            return 0,adverb.start()
    elif pronoun:=REPORTING_SUBJECT_PRONOUN.search(actor[:adverb.start()]):
        return pronoun.span(1)
    return 0,len(actor)


def separate_reporting_manner(turns, roles, spans, mentions, bindings, blocks, fixed, source_sha,
                             *, household_roles=False, known_forms=False, manner_phrases=False, plain_manner=False):
    """Correct the name of an owned role without changing who owns a quotation."""
    from .dialogue_identity import bind_names

    def subject_end(text, established):
        end = nominal_report_end(text,household_roles=household_roles,established=established,
                                 plain_manner=plain_manner)
        if manner_phrases and (phrase:=REPORTING_MANNER_PHRASE.search(text[:end])):
            return phrase.start()
        return end

    replacements = {}
    names_by_scene = {}
    if known_forms:
        for name,scope in bindings:
            names_by_scene.setdefault(scope,set()).add(name)
    for role,row in list(roles.items()):
        label,scene = row['label'],row.get('scope_scene')
        if role in fixed or scene is None:
            continue
        established = names_by_scene.get(scene,())
        end = subject_end(label,established)
        if end==len(label):
            continue
        name = label[:end]
        form = name.casefold(),scene
        target = bindings.get(form)
        if target not in roles:
            learned,_ = bind_names({form:name},roles,source_sha)
            target = learned.get(form)
            bindings.update(learned)
        if target and target!=role:
            replacements[role] = target,name,established
    if not replacements:
        return

    shortened = {}
    for fragment in turns.values():
        if replacement:=replacements.get(fragment['speaker']):
            fragment['speaker'],name,established = replacement
            if part:=fragment.get('mention'):
                block,start,end = part['block'],part['start'],part['end']
                raw = blocks[block].source[start:end]
                limit = subject_end(raw,established)
                if ' '.join(raw[:limit].split()).casefold()==name.casefold():
                    shortened[block,start,end] = start+limit
                    fragment['mention'] = {**part,'end':start+limit}
                    fragment['surface_label'] = name
        if candidates:=fragment.get('candidates'):
            unique = {}
            for candidate in candidates:
                role = candidate['speaker']
                speaker = replacements.get(role,(role,None))[0]
                unique.setdefault(speaker,{**candidate,'speaker':speaker})
            fragment['candidates'] = list(unique.values())
    for owned in spans.values():
        for span in owned:
            if replacement:=replacements.get(span['speaker']):
                span['speaker'],name,_ = replacement
                span['presentation_label'] = name
    for mention in mentions:
        if replacement:=replacements.get(mention['entity']):
            location = mention['block'],mention['start'],mention['end']
            mention.update(entity=replacement[0],end=shortened.get(location,mention['end']))
    for role in replacements:
        roles.pop(role)


def interrupted_beginnings(text, outer, found, actor_pattern):
    """A named onset inside one sentence owns both halves of the quotation."""
    from .dialogue_identity import person_name

    actor = rf'(?P<actor>{actor_pattern})'
    onset = r'(?P<verb>began)\b'
    modifier = r"(?:\s*[a-z]+ing\b[^.?!;:“”\"\r]{0,135},)?"
    reports = [re.compile(rf'\s*,?\s*{clause}\s*,{modifier}\s*')
               for clause in (rf'{actor}\s+{onset}',rf'{onset}\s+{actor}')]
    anchored = {(row['quote'].start,row['quote'].end) for row in found}
    for first,second in pairwise(outer):
        if (first.end>=second.start or second.start-first.end>185
                or (first.start,first.end) in anchored or (second.start,second.end) in anchored
                or text[first.start]!=text[second.start]
                or text[first.end-2:first.end-1]!=',' or not text[second.start+1:second.start+2].islower()):
            continue
        gap = text[first.end:second.start]
        if '\n\n' in gap or re.search(
            r'\b(?:said|asked|replied|answered|interrupted|shouted|cried|murmured|whispered|'
            r'listening|waiting|fell silent)\b|\b(?:while|but|and)\s+(?:[A-Z]\w*|he|she|they|I)\b',gap):
            continue
        match = next((match for report in reports if (match:=report.fullmatch(gap))),None)
        if not match or not person_name(match['actor']):
            continue
        start,end = match.span('actor')
        report = {'actor':match['actor'],'verb':'began','basis':'explicit_reporting_clause',
                  'mention_start':first.end+start,'mention_end':first.end+end,
                  'reporting_start':first.end+min(start,match.start('verb')),
                  'reporting_end':first.end+len(gap.rstrip())}
        for quote in (first,second):
            anchored.add((quote.start,quote.end))
            yield {**report,'quote':quote}


def attached_report_continuations(text, quotes, observed, recipes, bridge_blocks, native_wraps, *,
                                  relative_asides=False, gesture_report=None, scoped_self_names=False):
    """Let a complete modified report own both sides of a comma-continued turn."""
    from .dialogue_actions import relative_reporting_verb, report_gesture, report_relative
    from .dialogue_identity import person_name

    reports = {row['quote']:row for row in observed}
    for first,second in pairwise(quote for quote in quotes if quote.depth==0):
        lead = reports.get(first)
        if (lead and lead.get('completed_delivery') and second not in reports
                and not first.continued_at and not second.continued_at and not first.mixed_delimiters
                and (not second.mixed_delimiters or lead['verb']=='confirmed')
                and (lead['verb']!='confirmed' or text[second.end-2] in '.!')
                and text[first.start]==text[second.start] and PARAGRAPH_TAIL.match(text,second.end)
                and first.end<=lead['reporting_start']<lead['reporting_end']<=second.start
                and '\n' not in text[first.end:second.start]):
            gap = text[lead['reporting_end']:second.start]
            beat = DELIVERY_REACTION.fullmatch(gap)
            owner = lead.get('receiver_owner')
            if (not gap.strip() or beat and owner==DELIVERY_POSSESSIVE[beat['subject']]
                    and (not beat['possessive'] or beat['possessive']==owner)):
                if bridge_blocks(first.start,second.end):
                    reports[second] = {**lead,'quote':second}
                    continue
        if (not lead or lead['basis']!='explicit_reporting_clause'
                or any(lead.get(flag) for flag in ('voice_source','kinship_report','standalone_report'))
                or first.continued_at or second.continued_at
                or text[first.end-2:first.end-1]!=','
                or text[second.end-2:second.end-1] not in ('.','!','?',',',';','…','—','–')
                or not first.end<=lead['reporting_start']<lead['reporting_end']<=second.start
                or second.start-first.end>160):
            continue
        if (scoped_self_names and lead['actor'].casefold().startswith('the ') and second not in reports
                and (claim:=SELF_ADDRESS.fullmatch(text,second.start+1,second.end-1))
                and person_name(claim['name'])):
            stop = lead['reporting_end']
            gap = text[stop:second.start]
            if (('\n' not in text[first.end:second.start]
                 and (text[stop-1]=='.' and not gap.strip() or SELF_ADDRESS_MANNER.fullmatch(gap)))
                    and bridge_blocks(first.start,second.end)):
                tag = {**lead,'reporting_end':stop+len(gap.rstrip())}
                reports[first] = tag
                reports[second] = {**tag,'quote':second,'scoped_self_name':(
                    ' '.join(claim['name'].split()),*claim.span('name'))}
                continue
        if not person_name(' '.join(lead['actor'].split())):
            continue
        if (gesture_report and (boundary:=gesture_report.match(text,first.end))
                and boundary.end()==second.end and bridge_blocks(first.start,second.end)
                and lead['reporting_end']<=boundary.end('stop')):
            tag = {**lead,'reporting_end':boundary.end('stop')}
            reports[first] = tag
            if second not in reports and PARAGRAPH_TAIL.match(text,second.end):
                reports[second] = {**tag,'quote':second}
            continue
        if first.mixed_delimiters or second.mixed_delimiters or text[first.start]!=text[second.start]:
            continue
        start,end = lead['reporting_start'],second.start
        while end>start and text[end-1].isspace():
            end -= 1
        if end<=start or text[end-1]!=',':
            continue
        folds = [mark.start() for mark in PARAGRAPH_SEPARATOR.finditer(text,first.end,second.start)]
        if any(mark not in native_wraps for mark in folds):
            continue
        stop = lead['reporting_end']
        tail = ' '.join(text[stop:end-1].split()).strip() if stop<end else ''
        relative_speech = (relative_asides and tail and text[stop-1:stop]==','
                           and relative_reporting_verb(tail))
        if (previous:=reports.get(second)) and any(
                previous[field]!=lead[field] for field in ('reporting_start','mention_start','mention_end')):
            if not (relative_speech and stop<=previous['reporting_start']<second.start):
                continue
        if relative_speech:
            if bridge_blocks(first.start,second.end):
                reports[second] = {**lead,'quote':second,'verb':relative_speech,'reporting_start':stop,
                                   'reporting_end':end,'relative_speech_report':True}
            continue
        cue = lead['verb']
        aside = tail and text[stop-1:stop]==',' and (report_gesture(tail) or relative_asides and report_relative(tail))
        if not aside:
            if not tail and text[start:lead['mention_start']].strip()==cue:
                tail = ' '.join(text[lead['mention_end']:end-1].split())
            extended = f'{cue} {tail}' if tail else cue
            if ' ' not in extended or extended not in recipes:
                continue
            cue = extended
        blocks = bridge_blocks(first.start,second.end)
        if not blocks:
            continue
        tag = {**lead,'verb':cue,'reporting_end':end,
               **({'attached_report_blocks':blocks} if folds else {})}
        reports[first] = tag
        reports[second] = {**tag,'quote':second}
    return sorted(reports.values(),key=lambda row:row['quote'].start)


def introduced_subject(text, quote_start, previous_quote_end, pronoun, *, passive_subjects=False):
    """Find the named subject of an introduction followed by same-subject prose."""
    from .boundaries import sentence_spans
    from .dialogue_context import OTHER_SUBJECT
    from .dialogue_identity import person_name

    boundary = text.rfind('\n\n',0,quote_start)
    start = boundary+2 if boundary>=0 else 0
    if passive_subjects and not text[start:quote_start].strip() and boundary>=0:
        # An adjacent paragraph may introduce the agent of a passive action.
        # The attached gaze keeps that agent as the following speech subject;
        # ownership of an object by itself is not speaker evidence.
        prior = text.rfind('\n\n',0,boundary)
        earlier = prior+2 if prior>=0 else 0
        prose = text[earlier:boundary]
        if previous_quote_end<=earlier and len(prose)<=700 and (sentences:=list(sentence_spans(prose))):
            last = sentences[-1]
            if ((agent:=WIELDED_ACTOR.fullmatch(prose,last['start'],last['end'])) and person_name(agent['name'])
                    and agent['possessive'] in (None,'his' if pronoun=='he' else 'her')
                    and not re.search(r'\b(?:once|formerly|previously|not|never|might|could|would|should|may|if|that|which)\b',
                                      prose[last['start']:agent.start('name')])):
                return agent['name'],earlier+agent.start('name'),earlier+agent.end('name'),earlier+last['start']
    if previous_quote_end>start or quote_start-start>700:
        return None
    prose = text[start:quote_start].rstrip()
    if not prose.endswith('.') or not (intro:=INTRODUCED_ACTOR.match(prose)) or not person_name(intro['name']):
        return None
    sentences = list(sentence_spans(prose))
    if len(sentences)<2:
        return None
    for sentence in sentences[1:]:
        words = prose[sentence['start']:sentence['end']].lstrip()
        subject = INTRODUCTION_SUBJECT.match(words)
        if (not subject or subject['subject'].casefold()!=pronoun
                or any(change['subject'].casefold()!=pronoun for change in OTHER_SUBJECT.finditer(words,subject.end()))):
            return None
    return intro['name'],start+intro.start('name'),start+intro.end('name'),start


def continued_vocal_delivery(text, quote, prefix, outer, index, found):
    """Bind a vocal cutoff to the immediately preceding named commentary."""
    if (not found or index<1 or not quote.mixed_delimiters or quote.continued_at
            or not VOCAL_OPENING.fullmatch(prefix) or text[quote.end-1]!='"' or text[quote.end-2] not in '—–'):
        return None
    report = found[-1]
    name = person_name(report['actor'])
    restart = vocal_quote_restart(text,quote.start,quote.end-1)
    if (report['basis']!='explicit_reporting_clause' or not name or not restart
            or normalize_name(name)==normalize_name(restart['actor'])):
        return None
    earlier = outer[index-1]
    anchor = report['quote']
    start = quote.start-len(prefix)
    if not (anchor==earlier or index>=2 and outer[index-2]==anchor and anchor.end<=report['reporting_end']<=earlier.start
            and not text[report['reporting_end']:earlier.start].strip()):
        return None
    stop = max(earlier.end,report['reporting_end'])
    if ('\n\n' in text[anchor.start:stop] or not re.fullmatch(r'[ \t]*\n\n[ \t]*',text[stop:start])):
        return None
    return {'quote':quote,'actor':name,'verb':report['verb'],'basis':'verified_cast_report',
            'reporting_start':start,'reporting_end':quote.start,
            'mention_start':report['mention_start'],'mention_end':report['mention_end'],
            'introduced_subject':(name,report['mention_start'],report['mention_end'],anchor.start)}


def direct_evidence(text, quotes, cue_pattern, actor_pattern, *,
                    quoted_onset=False, exclaimed=False, spoken_forms=False, reporting_cues=False,
                    extended_reporting=False, vocal_manners=False, voice_sources=False,
                    named_onsets=False, standalone_report=False, reporting_names=False, kinship_reports=False,
                    named_relatives=False, interjection_reports=False, complete_reporting=False,
                    reported_turn_onset=False, named_speech_opening=False, continued_turn_reports=False,
                    comparative_reporting_manner=False, native_report_wraps=(), extended_neuter=False,
                    attached_speech_verbs=False, fronted_report=False, voice_origins=False,
                    coordinated_voice_origins=False, leading_reporting_manner=False,
                    wrapped_leading_manner=False, native_label_wraps=(), descriptive_onsets=False,
                    pronoun_resumptions=False, keep_reporting_subject=None, rejoinder_reports=False,
                    wrapped_pronoun_reports=False, vocal_outcry_reports=False, titled_epithets=False,
                    native_title_wraps=(), wrapped_preposed_reports=False, inline_title_wraps=False,
                    action_reports=False, interposed_reports=False, repeated_word_reports=False,
                    named_speech_cues=False, split_vocal_reports=False, introduced_speakers=False, addressed_reports=False,
                    addressed_assurances=False,
                    announcements=False, revealed_speakers=False, strained_reports=False, croaked_reports=False,
                    hesitant_questions=False,grumbled_reports=False,vocal_effort_reports=False,
                    deliberative_questions=False,derisive_reports=False,effortful_completion=False,
                    interposed_comparatives=False,clarification_reports=False,possessive_voice_beats=False,
                    named_insistence=False,addressed_resumption=False,delivery_asides=False,named_spat=False,
                    named_drawled=False, visual_speaker_reveals=False, rumbled_reports=False,
                    coordinated_reporting_subjects=False, affective_reporting_manner=False,
                    named_outcry_reports=False, apostrophized_reports=False, relative_object_reports=False,
                    named_purred_reports=False, responsive_delivery=False, narrated_vocal_leads=False,
                    named_question_leads=False, adjacent_named_reports=False, results_announcements=False,
                    direct_vocal_witnesses=False, final_adjunct_reports=False, prepared_self_introductions=False,
                    passive_speaker_introductions=False, isolated_vocal_tags=None):
    """Link a quote to an adjacent authored reporting mention, outside quotes."""
    from .dialogue_context import OTHER_SUBJECT, REPORTING_HANDOFF, account_aside
    from .dialogue_titles import fold_title_wraps
    if results_announcements:
        from .dialogue_interviews import ANNOUNCER_AT_ARRAY, REPORT_TIME

    cue_pattern = '|'.join(sorted(cue_pattern.split('|'),key=len,reverse=True))
    if kinship_reports:
        from .dialogue_identity import POSSESSIVE_KINSHIP
        from .performance import ATTRIBUTION

        actor_pattern = rf'(?:{ATTRIBUTION}{POSSESSIVE_KINSHIP}|{actor_pattern})'
        relation = re.compile(rf'{ATTRIBUTION}{POSSESSIVE_KINSHIP}')
    if named_relatives:
        title = r'(?:(?:Mr|Mrs|Ms|Miss|Dr|Sir|Lady)\.?[ \t]+)?'
        appositive_name = re.compile(rf'(?:,\s+|[ \t]+)(?P<name>{title}{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
                                     r'(?=[ \t]*[,.;:!?—–]|\s*$)')
    speaker = r'(?P<actor>'+actor_pattern+r')'
    relative_object = None
    if relative_object_reports:
        from .performance import ROLE_DETERMINER, ROLE_WORD

        relative_object = re.compile(
            rf'[ \t]+(?P<verb>said|asked|answered|replied)[ \t]+'
            rf'(?P<actor>{ROLE_DETERMINER}(?:[ \t]+{ROLE_WORD}){{1,4}}?)'
            r'[ \t]+(?:he|she|they|I|we) (?:was|were|am) (?:talking|speaking|sitting|standing) '
            r'(?:to|with|beside|next to)(?=[ \t]*\.)')
    aux = r'(?:(?:had|has|have)\s+)?'
    continuous = r'(?:was|were|is|are)\s+(?:saying|asking|replying|answering|responding)'
    extra = r'cried|spoke|questioned|mused|responded|explained|broke in'
    if exclaimed:
        extra += '|exclaimed'
    if reporting_cues:
        extra += '|hissed'
    if interposed_reports:
        extra += '|interposed'
    first_person_onset = re.compile(r'\s*,?\s*(?P<actor>I)\s+(?P<verb>began)(?=\s*(?:[,;.!?—–]|$))')
    verb = rf'(?P<verb>{continuous}|{cue_pattern}|{extra})(?!\w)'
    adverb = r'(?:\s+(?:[a-z]+ly|once more))?'
    if action_reports:
        from .dialogue_actions import attached_preposed_report, preposed_reporting_pattern

        action_report = preposed_reporting_pattern(verb,adverb)
    forward = rf'{speaker}\s+{aux}{verb}{adverb}'
    reverse = rf'{verb}\s+{speaker}{adverb}'
    split_vocal = re.compile(
        rf'[ \t]+{speaker}[ \t]+(?P<verb>snarled|growled|barked|huffed|snapped)(?=[.,][ \t]*$)')
    before = re.compile(rf'(?<!\w){forward}\s*[:,]\s*$')
    wrapped_before = (re.compile(before.pattern.replace(r'\ ',r'\s+')) if wrapped_preposed_reports else None)
    before_inverted = re.compile(rf'(?<!\w){reverse}\s*[:,]\s*$')
    repeated_words = re.compile(REPEATED_WORD_REPORT.pattern+r'$') if repeated_word_reports else None
    # The named subject can reach a speech verb through a relative clause,
    # as in “by Lydia, who, flying to her, cried in a half whisper”.
    relative = r',\s+who(?:,\s+[^,.!?;:\r\n]{1,160},)?\s+'
    manner = r'(?:\s+in\s+(?:a|an)\s+(?:[a-z]+[ -]){0,3}(?:voice|tone|whisper))?'
    before_relative = re.compile(rf'(?<!\w){speaker}{relative}{aux}{verb}{adverb}{manner}\s*[:,]\s*$')
    turn_onset = re.compile(rf'\b(?i:whereupon)\s+{speaker}\s+(?P<verb>spoke)\.\s*$') if reported_turn_onset else None
    if named_speech_opening:
        opens_turn = re.compile(rf'(?<!\w){speaker}\s+(?P<verb>spoke)(?:\s+again)?\s*:\s*$')
        rises_to_speak = re.compile(rf'(?<!\w){speaker}\s+(?P<verb>rose to say)'
                                    r'(?:\s+with\s+(?:[a-z-]+\s+){0,2}'
                                    r'(?:elegance|dignity|solemnity|confidence))?\s*[:,]\s*$')
    if named_speech_cues:
        interjection = re.compile(rf'[ \t]*{speaker}[ \t]+(?P<verb>piped up)[ \t]*[.:][ \t]*')
    if standalone_report:
        from .performance import ATTRIBUTION

        colon_report = re.compile(rf'\s*(?:(?:And|But|Then|Now)\s+)?(?P<actor>{ATTRIBUTION})'
                                  r'(?:,[ \t]+[^,.!?;:\r\n]{1,140},)?\s+'
                                  r'(?P<verb>resumed|continued|replied|answered|asked|added|said|explained)'
                                  r'(?:[ \t]+[a-z]+ly)?\s*:\s*')
    if descriptive_onsets:
        from .performance import ATTRIBUTION

        adjective = r"[a-z]+(?:[-’\x27][a-z]+)?"
        descriptive_report = re.compile(
            rf'(?:^|(?<=[.!?]))\s*(?:(?:For|And|But|Then|Now)\s+)?'
            rf'(?P<actor>(?:the\s+)?{ATTRIBUTION}),\s+(?:who|which)\s+'
            rf'(?:was|were|had been)\s+{adjective}(?:\s+{adjective}){{0,9}},\s+'
            r'(?P<verb>resumed|continued|replied|answered|asked|added|said|explained)'
            r'(?:\s+[a-z]+ly)?\s*(?::|--|[—–])\s*$')
    after = re.compile(rf'\s*,?\s*{forward}')
    inverted = re.compile(rf'\s*,?\s*{reverse}')
    if continued_turn_reports:
        boundary = r'(?=[ \t]*[,.;!?…:—–]|\s*$)'
        neuter_actor = r'(?P<actor>[Ii]t)\b'
        neuter_verb = r'(?P<verb>said|asked|answered|replied|continued)\b'
        neuter_tail = adverb + (manner if extended_neuter else '') + boundary
        neuter = re.compile(rf'\s*,?\s*{neuter_actor}\s+{neuter_verb}{neuter_tail}')
        if extended_neuter:
            neuter_inverted = re.compile(rf'\s*,?\s*{neuter_verb}\s+{neuter_actor}{neuter_tail}')
        went_on = re.compile(rf'\s*,?\s*{speaker}\s+(?P<verb>went[ \t]+on){adverb}{boundary}')
    complete_tags = []
    closing = r'(?=[ \t]*[.!?;:]|\s*$)'
    if interjection_reports:
        complete_tags.append(re.compile(rf'\s*,?\s*{speaker}\s+(?P<verb>put in){closing}'))
    if complete_reporting:
        cue = r'(?P<verb>demanded|intimated)'
        complete_tags.extend(re.compile(rf'\s*,?\s*{tag}{closing}')
                             for tag in (rf'{speaker}\s+{cue}',rf'{cue}\s+{speaker}'))
    if introduced_speakers:
        cue = r'(?P<verb>promised|vowed)'
        complete_tags.extend(re.compile(rf'[ \t]+{tag}{adverb}(?=[ \t]*[,.;!?]|$)')
                             for tag in (rf'{speaker}\s+{cue}',rf'{cue}\s+{speaker}'))
    if addressed_reports:
        complete_tags.append(re.compile(rf'[ \t]+{speaker}[ \t]+(?P<verb>told)[ \t]+'
                                        rf'{REPORT_RECEIVER}(?=[ \t]*[,.;!?…]|$)'))
    if addressed_assurances:
        name = rf'(?P<actor>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
        complete_tags.append(re.compile(rf'[ \t]+{name}[ \t]+(?P<verb>assured|informed)[ \t]+'
                                        rf'{REPORT_RECEIVER}(?=[ \t]*\.)'))
    if addressed_resumption:
        complete_tags.append(re.compile(rf'[ \t]+{speaker}[ \t]+(?P<verb>said)[ \t]+to[ \t]+'
                                        rf'{REPORT_RECEIVER}(?=[ \t]*[.!?]|$)'))
    if announcements:
        cue = r'(?P<verb>announced)'
        complete_tags.extend(re.compile(rf'[ \t]+{tag}{adverb}(?=[ \t]*[,.;!?]|$)')
                             for tag in (rf'{speaker}[ \t]+{cue}',rf'{cue}[ \t]+{speaker}'))
    if strained_reports:
        extra = '|croaked' if croaked_reports else ''
        cue = rf'(?P<verb>gritted[ \t]+out|growled|snarled{extra})'
        subject = rf'(?P<actor>he|she|they|I|we|{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})'
        complete_tags.extend(re.compile(rf'[ \t]+{tag}{adverb}{closing}')
                             for tag in (rf'{subject}[ \t]+{cue}',rf'{cue}[ \t]+{subject}'))
    if grumbled_reports:
        complete_tags.append(GRUMBLED_REPORT)
    if vocal_effort_reports:
        complete_tags.extend(VOCAL_EFFORT_REPORTS)
    if clarification_reports:
        complete_tags.append(re.compile(rf'[ \t]+{speaker}\s+(?P<verb>clarified){adverb}{closing}'))
    if vocal_outcry_reports:
        cue = r'(?P<verb>screamed)\b'
        complete_tags.extend(re.compile(rf'\s*,?\s*{tag}{adverb}{closing}')
                             for tag in (rf'{speaker}\s+{cue}',rf'{cue}\s+{speaker}'))
    if leading_reporting_manner:
        manner_verb = r'(?P<verb>said|asked|answered|replied|demanded|cried|exclaimed|whispered|murmured)'
        manner_boundary = r'(?=[ \t]*(?:[,.;!?…:—–]|(?:from|through|over)\b|$))'
        manner_inversion = re.compile(rf'\s*,?\s*(?P<manner>[a-z]+ly)[ \t]+'
                                      rf'{manner_verb}[ \t]+{speaker}{manner_boundary}')
    if attached_speech_verbs:
        complete_tags.append(re.compile(
            rf'\s*,?\s*{speaker}\s+(?P<verb>admitted|hazarded|boomed){adverb}'
            r'(?=[ \t]*[,.;:!?—–]|\s*$)'))
    rejoinder_patterns = ()
    if rejoinder_reports:
        # In prose “rejoined” can also mean returning to a place or group.
        # Require a complete adjacent report, or a clause introducing the quote.
        rejoinder = r'(?P<verb>(?i:rejoined|retorted))\b'
        rejoinder_manner = r'(?:\s+(?:(?:a little|rather|very|quite)\s+)?[a-z]+ly)?'
        subordinator = r'(?i:after|although|as|because|before|if|once|since|though|unless|until|when|whenever|where|while|whilst)\b'
        subject = rf'(?!{subordinator}){speaker}'
        rejoinders = (rf'{subject}\s+{rejoinder}{rejoinder_manner}',
                      rf'{rejoinder}\s+{subject}{rejoinder_manner}')
        rejoinder_closings = tuple(re.compile(rf'\s*,?\s*{tag}(?=[ \t]*[,.;:!?…—–]|\s*$)')
                                  for tag in rejoinders)
        rejoinder_openings = tuple(
            re.compile(rf'(?:^|(?<=[.!?;]))\s*(?:(?:And|But|Then|So)\s+)?{tag}\s*[:,]\s*$')
            for tag in rejoinders)
        complete_tags.extend(rejoinder_closings)
        rejoinder_patterns = (*rejoinder_closings,*rejoinder_openings)
    voice_of = re.compile(rf'\s*,?\s*(?P<verb>came\s+the\s+voice\s+of)\s+{speaker}') if reporting_cues else None
    if voice_sources:
        from .performance import ATTRIBUTION

        voice_quality = r'(?:(?:muffled|faint|soft|quiet|loud|familiar|hoarse|distant|low|high)\s+){0,2}'
        boundary = r'(?=[ \t]*(?:[,.!?;:—–]|(?:from|through|over)\b|$))'
        possessive_voice = re.compile(rf"\s*,?\s*(?P<verb>came)\s+(?P<actor>{ATTRIBUTION})['’]s\s+"
                                      rf'{voice_quality}voice\b{boundary}')
        modified_voice_of = re.compile(rf'\s*,?\s*(?P<verb>came\s+the\s+{voice_quality}voice\s+of)'
                                       rf'\s+(?P<actor>{ATTRIBUTION}){boundary}')
    if voice_origins:
        origin_verb = r'(?P<verb>said|cried|asked|replied|answered|called|shouted|whispered|murmured|hissed|exclaimed)'
        origin_end = r'(?=\s*(?:[,.!?;:—–]|(?:to|from|through|over|who|whom|whose)\b|$))'
        voice_modifier = r'(?:[a-z-]+,?\s+){0,3}'
        if coordinated_voice_origins:
            # Keep a single modified noun. A comma can instead separate an
            # already printed speaker from an adjoining manner of speech.
            coordinated = r'[a-z-]+\s+(?:and|but)\s+(?:rather|very|quite|almost|slightly|still)\s+[a-z-]+\s+'
            voice_modifier = rf'(?:{voice_modifier}|{coordinated})'
        origin_report = re.compile(rf'\s*,?\s*{origin_verb}\s+the\s+{voice_modifier}voice\s+of\s+'
                                   rf'{speaker}{origin_end}')
    indirect = re.compile(
        r'\s+(?:that(?!\s+(?:day|morning|afternoon|evening|night|week|month|year|time|moment)\b)'
        r'|whether|if)\s+',re.IGNORECASE)
    if spoken_forms:
        from .cast_spoken_forms import CONTINUATION, form, reporting_patterns
        reading_before,reading_after = reporting_patterns(actor_pattern)
    if extended_reporting:
        extra_before,extra_after,extra_inverted,went = additional_report_patterns(adverb)
    outer = [quote for quote in quotes if quote.depth==0]
    found = []
    for index,quote in enumerate(outer):
        previous = outer[index-1].end if index else 0
        following = outer[index+1].start if index+1<len(outer) else len(text)
        intervening = text[previous:quote.start]
        paragraphs = intervening.rsplit('\n\n',2)
        prefix = paragraphs[-1]
        suffix = text[quote.end:following].split('\n\n',1)[0]
        seam = quote.end+len(suffix)
        if inline_title_wraps:
            prefix,suffix = fold_title_wraps(prefix),fold_title_wraps(suffix)
        if seam in native_label_wraps and seam<following and re.fullmatch(
                r'\s*(?:said|asked|replied|answered) the',suffix):
            # Spaces retain the two source offsets across the checked PDF wrap.
            suffix += '  '+text[seam+2:following].split('\n\n',1)[0]
        if (wrapped_pronoun_reports and seam in native_report_wraps and not suffix.strip()
                and text[quote.end-2:quote.end-1]==','):
            continuation = text[seam+2:following].split('\n\n',1)[0]
            if re.fullmatch(r'\s*(?:(?:he|she)\s+(?:said|added|continued)|(?:said|added|continued)\s+(?:he|she))'
                            r'\s*[,.;]\s*',continuation,re.I):
                suffix += '  '+continuation
        prefix_match = before.search(prefix) or (repeated_words and repeated_words.search(prefix))
        prefix_match = prefix_match or before_inverted.search(prefix) or before_relative.search(prefix)
        if (prefix_match is None and prepared_self_introductions and not (quote.continued_at or quote.missing_opening)
                and (lead:=NAMED_INTRODUCTION_PREPARATION.fullmatch(prefix))
                and (name:=PREPARED_SELF_INTRODUCTION.match(text,quote.content_start,quote.end-1))
                and lead['actor'] in (name['given'],f"{name['given']} {name['surname']}")):
            prefix_match = lead
        if (prefix_match is None and results_announcements and not (quote.continued_at or quote.missing_opening)
                and REPORT_TIME.fullmatch(text[quote.content_start:quote.end-1].strip())):
            prefix_match = ANNOUNCER_AT_ARRAY.fullmatch(prefix)
        if prefix_match is None and rejoinder_reports:
            prefix_match = next((candidate for pattern in rejoinder_openings
                                 if (candidate:=reporting_actor(pattern.search(prefix)))),None)
        if prefix_match is None and turn_onset is not None:
            prefix_match = turn_onset.search(prefix)
        if prefix_match is None and named_speech_opening:
            candidate = rises_to_speak.search(prefix) or opens_turn.search(prefix)
            if candidate and person_name(candidate['actor']):
                prefix_match = candidate
        if prefix_match is None and named_speech_cues:
            candidate = interjection.fullmatch(prefix)
            if candidate and person_name(candidate['actor']):
                prefix_match = candidate
        if (prefix_match is None and hesitant_questions and not quote.continued_at
                and '?' in text[quote.end-3:quote.end-1]
                and (candidate:=HESITANT_QUESTION.fullmatch(prefix)) and person_name(candidate['actor'])
                and not OTHER_SUBJECT.search(prefix,candidate.end('verb'))
                and not REPORTING_HANDOFF.search(prefix,candidate.end('verb'))):
            prefix_match = candidate
        if (prefix_match is None and deliberative_questions and not quote.continued_at
                and '?' in text[quote.end-3:quote.end-1]
                and (candidate:=DELIBERATIVE_QUESTION.fullmatch(prefix)) and person_name(candidate['actor'])
                and (candidate['thought']==(pronoun:=candidate['subject'].casefold())
                     or candidate['thought'] is None
                     and ('him' if pronoun=='he' else 'her') not in (candidate['object'],candidate['other']))
                and not OTHER_SUBJECT.search(prefix,candidate.end('actor'),candidate.start('subject'))
                and not REPORTING_HANDOFF.search(prefix,candidate.end('actor'),candidate.start('subject'))):
            prefix_match = candidate
        if (prefix_match is None and named_question_leads and not (quote.continued_at or quote.missing_opening)
                and '?' in text[quote.end-3:quote.end-1]
                and (candidate:=NAMED_QUESTION_LEAD.fullmatch(prefix))
                and person_name(candidate['actor'])):
            prefix_match = candidate
        if (prefix_match is None and direct_vocal_witnesses and not (quote.continued_at or quote.missing_opening)
                and text[quote.end-2:quote.end-1]=='!'
                and (candidate:=reporting_actor(HEARD_NAMED_OUTCRY.fullmatch(prefix)))):
            prefix_match = candidate
        if (prefix_match is None and wrapped_before and len(paragraphs)>1
                and WRAPPED_REPORT_ONSET.fullmatch(prefix)
                and quote.start-len(prefix)-2 in native_title_wraps):
            prior = paragraphs[-2]
            joined = prior+'  '+prefix
            if ((candidate:=wrapped_before.search(joined)) and candidate.end('actor')<=len(prior)
                    and candidate.start('verb')<len(prior)):
                prefix,prefix_match = joined,candidate
        suffix_match = (relative_object.match(suffix) if relative_object and text[quote.end-2] in ',!?…'
                        else None)
        suffix_match = suffix_match or after.match(suffix) or inverted.match(suffix)
        if (coordinated_reporting_subjects and text[quote.end-2] in ',?!'
                and (coordinated:=COORDINATED_REPORTING_SUBJECT.match(suffix))):
            suffix_match = coordinated
        if titled_epithets:
            titled_suffix = suffix
            named = TITLED_EPITHET.match(suffix)
            if not named and seam in native_title_wraps and seam<following:
                joined = suffix+'  '+text[seam+2:following].split('\n\n',1)[0]
                if ((wrapped:=TITLED_EPITHET.match(joined))
                        and wrapped.start('verb')<len(suffix)<wrapped.end('actor')):
                    named,titled_suffix = wrapped,joined
            if (named and
                    (suffix_match is None or (
                        suffix_match.start('verb')==named.start('verb')
                        and named.start('actor')<=suffix_match.end('actor')<=named.end('actor')))):
                suffix_match = named
                suffix = titled_suffix
        voice_source = False
        account_resumption = False
        wrapped_manner = False
        if reporting_cues:
            quote_words = text[quote.content_start:quote.end-1].rstrip()
            attached = re.search(r'\w',quote_words) and (
                quote_words.endswith((',', '?', '!', '…')) or suffix.lstrip().startswith(','))
            if adjacent_named_reports and suffix_match is None and not (quote.continued_at or quote.missing_opening):
                if attached:
                    named_report = (INVERTED_VOCAL_REPORT.match(suffix) or NAMED_RESPONSE_REPORT.match(suffix)
                                    or INVERTED_CONCLUSION_REPORT.match(suffix))
                # A cutoff can carry a complete speech tag without closing punctuation.
                elif quote_words.endswith(('—','–')) and re.search(r'\w',quote_words):
                    named_report = NAMED_CUTOFF_REPORT.match(suffix)
                else:
                    named_report = None
                if named_report and named_report['actor'] not in DAYS and person_name(named_report['actor']):
                    suffix_match = named_report
            if (interposed_comparatives and quote_words.endswith(',') and seam==following
                    and index+1<len(outer) and text[following] in ('"','“')
                    and text[outer[index+1].end-2]=='?'
                    and (candidate:=INTERPOSED_COMPARATIVE_TAG.match(suffix))):
                suffix_match = candidate
            if (revealed_speakers and attached and not (prefix_match or quote.continued_at)
                    and (revealed := REVEALED_SPEAKER.match(suffix) or (
                        visual_speaker_reveals and VISUALLY_REVEALED_SPEAKER.match(suffix)))
                    and revealed['actor'] not in DAYS and person_name(revealed['actor'])):
                suffix_match = revealed
            if (voice_origins and attached and (origin:=reporting_actor(origin_report.match(suffix)))
                    and not origin['actor'].casefold().startswith('its ')):
                # The voice is the grammatical subject. Its printed owner is
                # the speaking character and the reporting prose stays with the narrator.
                suffix_match = origin
                voice_source = True
            elif suffix_match and suffix_match['verb']=='hissed':
                if not attached or CAPITALIZED_DETERMINER.match(suffix_match['actor']):
                    suffix_match = None
            if (suffix_match is None and attached and split_vocal_reports and seam==following
                    and index+1<len(outer) and text[quote.start]==text[following]):
                suffix_match = reporting_actor(split_vocal.match(suffix))
            if (suffix_match is None and derisive_reports and attached and quote_words.endswith(',')
                    and not quote.continued_at and seam==following and index+1<len(outer)
                    and text[following] in ('"', '“') and text[outer[index+1].end-2] in '.!?…—–'
                    and PARAGRAPH_TAIL.match(text,outer[index+1].end)
                    and (candidate:=DERISIVE_REPORT.match(suffix))
                    and person_name(candidate['actor'])):
                suffix_match = candidate
            if suffix_match is None and attached:
                suffix_match = next((candidate for pattern in complete_tags
                                     if (candidate:=reporting_actor(pattern.match(suffix)))),None)
                if (suffix_match is None and direct_vocal_witnesses and quote_words.endswith(',')
                        and not (quote.continued_at or quote.missing_opening)):
                    suffix_match = reporting_actor(NAMED_REMINDER_REPORT.match(suffix))
                if (suffix_match is None and named_outcry_reports and quote_words.endswith('!')
                        and (candidate:=NAMED_OUTCRY_REPORT.match(suffix))
                        and person_name(candidate['actor']) and candidate['actor'] not in DAYS):
                    suffix_match = candidate
                if suffix_match is None and named_drawled and quote_words.endswith(('!','?',',')):
                    suffix_match = next((tag for pattern in DRAWLED_REPORTS
                                         if (tag:=pattern.match(suffix)) and person_name(tag['actor'])),None)
                if suffix_match is None and named_purred_reports and quote_words.endswith(','):
                    suffix_match = next((tag for pattern in PURRED_REPORTS
                                         if (tag:=pattern.match(suffix)) and person_name(tag['actor'])),None)
                if suffix_match is None and rumbled_reports and quote_words.endswith(','):
                    suffix_match = next((tag for pattern in RUMBLED_REPORTS
                                         if (tag:=pattern.match(suffix))
                                         and person_name(tag['actor'].removeprefix('the '))),None)
                if (suffix_match is None and named_spat and quote_words.endswith(('!','?',','))
                        and (candidate:=NAMED_SPAT_REPORT.match(suffix))
                        and person_name(candidate['actor']) and candidate['actor'] not in DAYS
                        and re.fullmatch(r'[ \t]*\.[ \t]*',suffix[candidate.end():])):
                    suffix_match = candidate
                if suffix_match is None and apostrophized_reports and quote_words.endswith((',', '?', '!')):
                    suffix_match = next((tag for pattern in APOSTROPHIZED_VOCAL_REPORTS
                                         if (tag:=pattern.match(suffix))),None)
                if (suffix_match is None and delivery_asides and quote_words.endswith(',')
                        and (candidate:=NAMED_VOCAL_SIGH.match(suffix))
                        and person_name(candidate['actor']) and candidate['actor'] not in DAYS
                        and re.fullmatch(r'[ 	]*\.[ 	]*',suffix[candidate.end():])):
                    suffix_match = candidate
                if (suffix_match is None and named_insistence and (candidate:=NAMED_INSISTENCE.fullmatch(suffix))
                        and candidate['actor'] not in DAYS and person_name(candidate['actor'])):
                    suffix_match = candidate
                if (suffix_match is None and effortful_completion and quote_words.endswith(',')
                        and text[quote.start] in ('"','“')
                        and (candidate:=reporting_actor(NAMED_EFFORTFUL_COMPLETION.match(suffix)))):
                    suffix_match = candidate
                if (suffix_match is None and named_speech_cues and (candidate:=NAMED_DELIVERY_REPORT.match(suffix))
                        and person_name(candidate['actor'])
                        and re.fullmatch(r'[ \t]*\.[ \t]*',suffix[candidate.end():])):
                    suffix_match = candidate
                if suffix_match is None and responsive_delivery and text[quote.start] in ('"','“'):
                    if quote_words.endswith(','):
                        candidate = CONFIRMING_REPLY_REPORT.match(suffix)
                    else:
                        candidate = None
                    if candidate is None and quote_words.endswith((',', '!', '?', '…')):
                        candidate = SPOKEN_INTO_RECEIVER.match(suffix) or NAMED_BREATHLESS_DELIVERY.match(suffix)
                    if candidate and (name:=person_name(candidate['actor'])) and name not in DAYS:
                        suffix_match = candidate
                if suffix_match is None and leading_reporting_manner:
                    manner_suffix = suffix
                    seam = quote.end+len(suffix)
                    if wrapped_leading_manner and seam in native_report_wraps and seam<following:
                        # Preserve source offsets across a verified native line wrap.
                        manner_suffix += '  '+text[seam+2:following].split('\n\n',1)[0]
                    if ((candidate:=reporting_actor(manner_inversion.match(manner_suffix)))
                            and vocal_inversion(candidate['actor'])):
                        suffix_match = candidate
                        wrapped_manner = candidate.end()>len(suffix)
                        suffix = manner_suffix
                if suffix_match is None and continued_turn_reports:
                    suffix_match = neuter.match(suffix)
                    if suffix_match is None and extended_neuter:
                        suffix_match = neuter_inverted.match(suffix)
                    if suffix_match is None and quote_words.endswith(',') and (continuation:=went_on.match(suffix)):
                        subject = continuation['actor']
                        account_resumption = (pronoun_resumptions and index>=3
                                  and index+1<len(outer) and text[following+1:following+2].islower()
                                  and re.fullmatch(r'[ \t]*,[ \t]*',suffix[continuation.end():])
                                  and account_aside(text,outer[index-2].end,outer[index-1].start,
                                                    outer[index-1].end,quote.start,subject.casefold()))
                        if (account_resumption or subject.casefold() not in ('i','we','he','she','they','it')
                                and not CONTINUATION_ARTIFACT.search(subject)):
                            suffix_match = continuation
                if suffix_match is None and voice_sources:
                    suffix_match = possessive_voice.match(suffix) or modified_voice_of.match(suffix)
                    voice_source = bool(suffix_match)
                suffix_match = suffix_match or voice_of.match(suffix)
            if extended_reporting:
                if prefix_match is None:
                    prefix_match = reporting_actor(extra_before.search(prefix))
                if suffix_match is None and attached:
                    suffix_match = reporting_actor(extra_after.match(suffix) or extra_inverted.match(suffix))
                    if suffix_match is None and len(quote_words.split())>1:
                        candidate = went.match(suffix)
                        if candidate and vocal_inversion(candidate['actor']):
                            suffix_match = candidate
        if suffix_match is None and quoted_onset:
            suffix_match = first_person_onset.match(suffix)
        new_report = (repeated_words and index+1<len(outer) and seam==following
                      and repeated_words.fullmatch(suffix.lstrip()))
        if suffix_match and (new_report or indirect.match(suffix,suffix_match.end())):
            suffix_match = None
        prior_paragraph = False
        if standalone_report and not (prefix_match or suffix_match or prefix.strip()) and '\n\n' in intervening:
            previous_paragraph = intervening.rsplit('\n\n',2)[-2]
            candidate = colon_report.fullmatch(previous_paragraph)
            if candidate is None and named_speech_opening:
                candidate = opens_turn.search(previous_paragraph)
            if candidate is None and narrated_vocal_leads and not (quote.continued_at or quote.missing_opening):
                candidate = NAMED_VOCAL_PREPARATION.fullmatch(previous_paragraph)
            named = candidate and person_name(candidate['actor'])
            if not named and descriptive_onsets:
                beginning = quote.start-len(prefix)-2-len(previous_paragraph)
                for _ in range(2):
                    wrap = beginning-2
                    if wrap not in native_report_wraps or wrap<previous:
                        break
                    prior = text.rfind('\n\n',previous,wrap)
                    beginning = previous if prior<0 else prior+2
                    previous_paragraph = text[beginning:wrap]+'  '+previous_paragraph
                candidate = descriptive_report.search(previous_paragraph)
                named = candidate and person_name(candidate['actor'].removeprefix('the '))
            if named:
                prior_paragraph = True
                prefix_match = candidate
                prefix = previous_paragraph+'\n\n'+prefix
        if final_adjunct_reports:
            adjunct_report = PRONOUN_DELIVERY_AFTER_FINAL_ADJUNCT.search(prefix)
            if adjunct_report is not None:
                prefix_match = adjunct_report
        # Postposed reporting owns the preceding quote. A new preposed clause
        # immediately before the next quote supplies that next turn's anchor.
        if (isolated_vocal_tags is not None and prefix_match is None and suffix_match is None
                and not quote.missing_opening and not quote.continued_at and not quote.mixed_delimiters
                and (not index or '\n\n' in intervening)
                and (following==len(text) or seam<following)
                and text[quote.end-2:quote.end-1] in (',','.','!','?')):
            prefix_match,suffix_match = isolated_vocal_tag(prefix,suffix)
        match = suffix_match or prefix_match
        if match is None and narrated_vocal_leads and (delivery:=continued_vocal_delivery(
                text,quote,prefix,outer,index,found)):
            found.append(delivery)
            continue
        speaking_form = None
        if spoken_forms and match is None and re.search(r'\w',text[quote.content_start:quote.end-1]):
            if not prefix.strip() and '\n\n' in intervening:
                prefix = '\n\n'.join(intervening.rsplit('\n\n',2)[-2:])
            for candidate,postposed in ((reading_after.match(suffix),True),(reading_before.search(prefix),False)):
                if (candidate is not None and '\n\n' not in candidate[0].strip()
                        and (speaking_form:=form(candidate))):
                    match = candidate
                    suffix_match = candidate if postposed else None
                    break
            if match is None and found:
                preceding = found[-1]
                start = preceding['reporting_end']
                if (preceding['quote'].end==previous and previous<=start<quote.start
                        and 'spoken_form' not in preceding
                        and (continuation:=CONTINUATION.fullmatch(text[start:quote.start]))
                        and (speaking_form:=form(continuation))):
                    found.append({**preceding,'quote':quote,'verb':' '.join(continuation['verb'].split()),
                                  'basis':'performed_text','spoken_form':speaking_form,
                                  'reporting_end':start+len(continuation[0].rstrip())})
        if match is None:
            if action_reports and (attached := attached_preposed_report(
                    text,previous,quote,native_title_wraps,action_report)):
                found.append(attached)
            continue
        offset = quote.end if suffix_match else quote.start-len(prefix)
        titled_name = match.re is TITLED_EPITHET
        actor_field = 'described' if titled_name and match['descriptor'] in TITLE_QUALIFIERS else 'actor'
        first,last = match.span(actor_field)
        actor = match[actor_field]
        if (action_reports and not suffix_match
                and (complement := REPORTING_COMPLEMENT_SUBJECT.fullmatch(actor))):
            first += complement.start('subject')
            actor = complement['subject']
        if fronted_report and suffix_match and (fronted:=FRONTED_REPORT_SUBJECT.fullmatch(actor)):
            first += fronted.start('subject')
            actor = fronted['subject']
        if (continued_turn_reports and ' '.join(match['verb'].split())=='went on'
                and (modifier:=TEMPORARY_NAME_MODIFIER.match(actor)) and person_name(actor[modifier.end():])):
            first += modifier.end()
            actor = actor[modifier.end():]
        if (reporting_names and not suffix_match and (cue:=REPORTING_CONNECTIVE.match(actor))
                and person_name(actor[cue.end():])):
            first += cue.end()
            actor = actor[cue.end():]
        if (reporting_names and suffix_match and last==match.end() and suffix[last:last+1].isupper()
                and (tail:=REPORTING_NAME_END.match(suffix,last)) and person_name(actor+tail[0])):
            # An internal capital is part of the printed name, as in McBryde.
            actor += tail[0]
            last = tail.end()
        if vocal_manners and (manner_cue:=VOCAL_MANNER.search(actor)):
            actor = actor[:manner_cue.start()]
            last = first+len(actor)
        if keep_reporting_subject is not None and not titled_name:
            start,end = reporting_subject(actor,match.start('verb')<match.start('actor'))
            if (start or end!=len(actor)) and not keep_reporting_subject(actor):
                actor = actor[start:end]
                last = first+end
                first += start
        report_first = min(match.start('actor'),match.start('verb'))
        if match.re in (REVEALED_SPEAKER,VISUALLY_REVEALED_SPEAKER):
            report_first = min(match.start('subject'),match.start('verb'))
        if leading_reporting_manner and match.re is manner_inversion:
            report_first = match.start('manner')
        report_last = max(last,match.end())
        kinship = kinship_reports and relation.fullmatch(actor)
        kinship_name = None
        if suffix_match:
            if (named_relatives and kinship and match.start('verb')<first and last==report_last
                    and (named:=appositive_name.match(suffix,last)) and person_name(named['name'])):
                label = named['name']
                kinship_name = {'label':label,'start':offset+named.start('name'),'end':offset+named.end('name')}
                report_last = named.end()
            if voice_source and (location:=VOICE_LOCATION.match(suffix,report_last)):
                report_last = location.end()
            if reporting_cues and last==report_last and match['actor'].casefold().startswith('the '):
                if head:=NOMINAL_HEAD.match(suffix,last):
                    # Keep the established actor label and finish the narrator's tag.
                    report_last = head.end()
            attachment = None
            if reporting_cues and index+1<len(outer):
                if '\n\n' not in text[quote.end:following]:
                    attachment = VOICE_APPOSITION.fullmatch(suffix,report_last)
                if (delivery_asides and not (attachment or voice_source or speaking_form)
                        and match['verb'] in ('said','answered','replied','added','continued')
                        and person_name(actor) and text[quote.end-2]==','
                        and seam==following and text[following]==text[quote.start]
                        and text[outer[index+1].end-2] in '.!?'
                        and PARAGRAPH_TAIL.match(text,outer[index+1].end)):
                    attachment = FACIAL_REPORTING_MANNER.fullmatch(suffix,report_last)
                    if not attachment and affective_reporting_manner:
                        attachment = AFFECTIVE_REPORTING_MANNER.fullmatch(suffix,report_last)
                if comparative_reporting_manner and not (attachment or voice_source or speaking_form):
                    start = offset+report_last
                    if manner_attachment:=COMPARATIVE_REPORTING_MANNER.fullmatch(text,start,following):
                        separators = [match.start() for match in PARAGRAPH_SEPARATOR.finditer(text,start,following)]
                        if all(boundary in native_report_wraps for boundary in separators):
                            attachment = manner_attachment
                            wrapped_manner = wrapped_manner or bool(separators)
            if attachment:
                report_last += len(attachment[0].rstrip())
            else:
                report_last += len(re.match(r'\s*[,.;:!?—–]*',suffix[report_last:])[0])
            if voice_source:
                report_last = len(suffix[:report_last].rstrip())
        introduced = {}
        if (introduced_speakers and suffix_match and not voice_source and not speaking_form
                and actor.casefold() in ('he','she') and not quote.continued_at
                and not quote.mixed_delimiters and text[quote.end:offset+report_first].strip(' ,\t')==''
                and (subject:=introduced_subject(text,quote.start,previous,actor.casefold(),
                                                passive_subjects=passive_speaker_introductions))):
            introduced = {'introduced_subject':subject}
        isolated = match.re is SIMPLE_VOCAL_BEFORE or match.re in SIMPLE_VOCAL_AFTER
        destination = isolated_vocal_tags if isolated else found
        destination.append({'quote':quote, 'actor':actor, 'verb':' '.join(match['verb'].split()),
                      'mention_start':offset+first, 'mention_end':offset+last,
                      'reporting_start':offset+report_first,'reporting_end':offset+report_last,
                      **introduced,
                      **({'isolated_vocal_tag':'inverted' if match.start('verb')<match.start('actor') else 'subject_first'}
                         if isolated else {}),
                      'basis':'performed_text' if speaking_form else 'explicit_reporting_clause',
                      **({'completed_delivery':True} if match.re in (
                          CONFIRMING_REPLY_REPORT,NAMED_BREATHLESS_DELIVERY,SPOKEN_INTO_RECEIVER) else {}),
                      **({'adjacent_named_report':True} if match.re in (
                          INVERTED_VOCAL_REPORT,NAMED_RESPONSE_REPORT,INVERTED_CONCLUSION_REPORT,NAMED_CUTOFF_REPORT) else {}),
                      **({'receiver_owner':match['receiver_owner']} if match.re is SPOKEN_INTO_RECEIVER else {}),
                      **({'hesitant_question':True} if match.re is HESITANT_QUESTION else {}),
                      **({'deliberative_question':True} if match.re is DELIBERATIVE_QUESTION else {}),
                      **({'rejoinder':True} if match.re in rejoinder_patterns else {}),
                      **({'wrapped_reporting_manner':True} if wrapped_manner else {}),
                      **({'standalone_report':True} if prior_paragraph else {}),
                      **({'voice_source':True} if voice_source else {}),
                      **({'voice_origin':True} if voice_origins and match.re is origin_report else {}),
                      **({'account_resumption':True} if account_resumption else {}),
                      **({'kinship_report':True} if kinship else {}),
                      **({'kinship_name':kinship_name} if kinship_name else {}),
                      **({'titled_epithet':{'word':match['descriptor'],'title':match['title'],
                          'source':[offset+match.start('described'),offset+match.end('described')]}}
                         if titled_name else {}),
                      **({'spoken_form':speaking_form} if speaking_form else {})})
    if named_onsets:
        found.extend(interrupted_beginnings(text,outer,found,actor_pattern))
    if possessive_voice_beats:
        found.extend(possessive_voice_pair_reports(text,outer,found))
    if named_onsets or possessive_voice_beats:
        found.sort(key=lambda row:row['quote'].start)
    return found


def possessive_voice_pair_reports(text, quotes, reports):
    """Attach a named voice between complete same-paragraph utterances."""
    reported = {row['quote'].start for row in reports}
    for first,last in pairwise(quotes):
        if (first.start in reported or last.start in reported or first.continued_at or last.continued_at
                or text[first.end-2] not in '.!?…' or text[last.end-2] not in '.!?…'
                or '\n' in text[first.start:last.end] or not PARAGRAPH_TAIL.match(text,last.end)):
            continue
        start = text.rfind('\n\n',0,first.start)
        if text[start+2 if start>=0 else 0:first.start].strip():
            continue
        beat = POSSESSIVE_VOICE_BEAT.fullmatch(text,first.end,last.start)
        if not beat or beat['actor'] in DAYS or not person_name(beat['actor']):
            continue
        for quote in (first,last):
            yield {'quote':quote,'actor':beat['actor'],'verb':beat['verb'],
                   'mention_start':beat.start('actor'),'mention_end':beat.end('actor'),
                   'reporting_start':beat.start('actor'),'reporting_end':first.end+len(beat[0].rstrip()),
                   'basis':'explicit_reporting_clause','voice_source':True}


def named_voice_restart_reports(text, quotes, reports):
    reported = {row['quote'].start for row in reports}
    for first,last in pairwise(quote for quote in quotes if not quote.depth):
        if (first.start in reported or last.start in reported or first.continued_at or last.continued_at
                or not (restart:=named_voice_restart(text,first.start,first.end-1))
                or last.start!=restart.start('quote') or last.end!=restart.end('quote')):
            continue
        for quote in (first,last):
            yield {'quote':quote,'actor':restart['actor'],'verb':'said',
                   'mention_start':restart.start('actor'),'mention_end':restart.end('actor'),
                   'reporting_start':restart.start('actor'),'reporting_end':last.start,
                   'basis':'explicit_reporting_clause'}


def reported_continuations(scenes, reports, blocks, antecedents, *, semicolon_continuations=False,
                           gestural_continuations=False, native_order=None, viewpoint_asides=False,
                           resumed_asides=False, action_continuations=False, participial_continuations=False,
                           parenthetical_roles=None, mixed_closing=False, split_report=None,
                           effortful_completion=False,witnessed_restarts=False,named_report_beats=False,
                           scene_cutoffs=False,completed_delivery_beats=False,witnessed_delivery_cutoffs=False,
                           coordinated_report_beats=False):
    """Fill an unowned final quote after a same-paragraph postposed report."""
    from .dialogue_context import (HANDOFF, REPORTING_HANDOFF, SHORT_REPLY, compatible,
                                   continues_native_paragraph, protected_ownership)
    from .dialogue_callbacks import attested_continuation, continued_delivery_witness, source_parts
    from .dialogue_actions import parenthetical_pickup
    from .pdf_layout import adjacent_native_lines

    for _,text,context,locations in scenes:
        offsets = [start for _,start,_ in locations] if parenthetical_roles else ()
        for index,(left,right) in enumerate(pairwise(context)):
            first,second = left['fragment'],right['fragment']
            narrated = first['id'] in antecedents
            report = reports.get(first['id'])
            following = reports.get(second['id'])
            viewpoint = (viewpoint_asides and first.get('basis')=='first_person_viewpoint'
                         and report and report['actor']=='I')
            mixed_head = (split_report and first['mixed_delimiters']
                          and len(first['parts'])==len(second['parts'])==1
                          and first['parts'][0]['block']==second['parts'][0]['block'] and not following
                          and text[left['start']]=='"' and text[left['end']-1]=='”'
                          and (boundary:=split_report.match(text,left['end'])) and boundary.end()==right['end'])
            mixed_tail = (mixed_closing and second['mixed_delimiters'] and not first['mixed_delimiters']
                          and first['parts'][-1]['block']==second['parts'][0]['block']
                          and text[right['start']]=='"' and text[right['end']-1]=='”'
                          and len(second['parts'])==1 and not following)
            resumed_mixed = (witnessed_restarts and not following and report
                             and first.get('basis')=='explicit_reporting_clause'
                             and person_name(report['actor'])
                             and (first['mixed_delimiters'] or second['mixed_delimiters'])
                             and len(first['parts'])==len(second['parts'])==1
                             and first['parts'][0]['block']==second['parts'][0]['block']
                             and CONTINUING_RESTART_BEAT.fullmatch(text,left['end'],right['end']))
            if (scene_cutoffs and not following and report and first.get('basis')=='explicit_reporting_clause'
                    and first['speaker'] and not second['speaker'] and not second.get('narrative_use')
                    and not second.get('spoken_form') and len(first['parts'])==len(second['parts'])==1
                    and first['parts'][0]['block']==second['parts'][0]['block']
                    and (command:=COMMAND_BEFORE_REPLY.fullmatch(text,left['start'],right['start']))
                    and report['actor']==command['actor']
                    and interrupted_before_reply(text,right['end']-1,{'start':right['start'],
                        'opening':text[right['start']],'continued_at':second['continued']})
                    and not protected_ownership(blocks[second['parts'][0]['block']],second['parts'][0])):
                exact = source_parts(text,locations,(left['start'],right['end']))
                proof = [{**{k:v for k,v in part.items() if k!='sha256'},'visible_sha256':part['sha256']} for part in exact]
                yield second,first,{**report,'continuation_witness':proof}
                continue
            if completed_delivery_beats:
                next_quote = context[index+2] if index+2<len(context) else None
                later = next_quote['start'] if next_quote else len(text)
                if proof:=continued_delivery_witness(left,right,following,report,text,locations,blocks,
                                                     parenthetical_roles or {},later,
                                                     witnessed_cutoff=witnessed_delivery_cutoffs):
                    yield second,first,{**report,'continuation_witness':proof}
                    continue
            if (not (first.get('basis')=='explicit_reporting_clause' or narrated or viewpoint)
                    or second['speaker'] is not None
                    or not report or report.get('voice_source') or report.get('kinship_report')
                    or second.get('narrative_use') or 'spoken_form' in second
                    or first['mixed_delimiters'] and not (mixed_head or resumed_mixed)
                    or second['mixed_delimiters'] and not (mixed_head or mixed_tail or resumed_mixed)
                    or first['continued'] or second['continued']):
                continue
            if resumed_mixed:
                if not protected_ownership(blocks[second['parts'][0]['block']],second['parts'][0]):
                    yield second,first,report
                continue
            resumed = resumed_asides and narrated and (
                report['verb'] in ('continued','resumed') or report.get('account_resumption'))
            stop = report['reporting_end']
            punctuation = text[stop-1]
            words = text[right['start']+1:right['end']-1].strip()
            gap = text[stop:right['start']]
            next_quote = context[index+2] if index+2<len(context) else None
            later = next_quote['start'] if next_quote else len(text)
            after_quote = text[right['end']:later]
            if (named_report_beats and not following and first.get('basis')=='explicit_reporting_clause'
                    and person_name(report['actor']) and len(first['parts'])==len(second['parts'])==1
                    and first['parts'][0]['block']==second['parts'][0]['block']
                    and not (first['mixed_delimiters'] or second['mixed_delimiters'])
                    and text[left['start']]==text[right['start']]
                    and left['end']<=report['reporting_start']<stop<=right['start']
                    and words and words[-1] in '.!?' and not SHORT_REPLY.fullmatch(words)
                    and after_quote.split('\n\n',1)[0].strip() in ('','.','!','?')):
                eye = REPORTING_EYE_REACTION.fullmatch(gap) if punctuation in '.;' else None
                role = (parenthetical_roles or {}).get(first['speaker'])
                step = REPORTING_COORDINATED_STEP.fullmatch(gap) if coordinated_report_beats and punctuation==',' else None
                # A repeated first-person opening corroborates continuity across
                # the named speaker's coordinated movement, not a new turn.
                opening = re.match(r'I [A-Za-z]+\b',text[left['start']+1:left['end']-1]) if step else None
                stepped = (step and role and compatible(role,step['actor'].casefold()) and opening
                           and words.startswith(opening[0])
                           and (len(words)==len(opening[0]) or not words[len(opening[0])].isalpha()))
                if (punctuation==',' and REPORTING_BREATH_OR_GAZE.fullmatch(gap)
                        or eye and role and compatible(role,'he' if eye['owner'].casefold()=='his' else 'she')
                        or stepped):
                    if not protected_ownership(blocks[second['parts'][0]['block']],second['parts'][0]):
                        exact = source_parts(text,locations,(left['start'],right['end']))
                        proof = [{**{k:v for k,v in part.items() if k!='sha256'},'visible_sha256':part['sha256']}
                                 for part in exact]
                        yield second,first,{**report,'continuation_witness':proof}
                    continue
            before_note = False
            if (parenthetical_roles and next_quote and not following and not gap.strip()
                    and punctuation in '.,;' and next_quote['fragment']['id'] not in reports
                    and next_quote['fragment']['speaker'] in (None,first['speaker'])
                    and parenthetical_pickup(words,after_quote,text[later+1:next_quote['end']-1].lstrip(),
                                             parenthetical_roles[first['speaker']])):
                first_line = bisect_right(offsets,left['start'])-1
                last_line = bisect_right(offsets,next_quote['end']-1)
                before_note = all(native_order[a.id]+1==native_order[b.id] and adjacent_native_lines(a,b)
                    for (a,_,_),(b,_,_) in pairwise(locations[first_line:last_line]))
            action = None
            if native_order and first.get('basis')=='explicit_reporting_clause' and not following:
                if (action_continuations and punctuation==',' and FIRST_PERSON_WORD.search(words)
                        and CONTINUING_ACTION.fullmatch(gap)):
                    action = CONTINUING_ACTION
                elif (participial_continuations and words[:1].islower() and text[left['end']-2] in ',?!'
                      and (attached:=ATTACHED_REPORT_ACTION.fullmatch(gap))
                      and (punctuation==',' or attached['departure'])):
                    action = ATTACHED_REPORT_ACTION
            same_subject_action = action and attested_continuation(
                left,right,report,text,locations,native_order,gesture=action)
            native_resume = False
            native_title = (report.get('titled_epithet') and punctuation==','
                            and text[left['end']-2]==',' and words[:1].islower()
                            and not following and not gap.strip())
            if (resumed or report.get('added_subject') or native_title) and native_order:
                line_ids = dict.fromkeys(p['block'] for p in (
                    *first['parts'],*report['reporting_parts'],*second['parts']))
                lines = [blocks[block] for block in line_ids]
                native_resume = len(lines)>1 and all(native_order[a.id]+1==native_order[b.id]
                    and adjacent_native_lines(a,b) for a,b in pairwise(lines))
            if not (native_resume or same_subject_action or before_note):
                if len(first['parts'])!=1 or first['parts'][0]['block']!=second['parts'][0]['block']:
                    continue
                if len(second['parts'])!=1:
                    if not (native_order and narrated and (report['actor'].casefold()=='it' or report.get('parent_subject'))):
                        continue
                    lines = [blocks[part['block']] for part in second['parts']]
                    if any(native_order[a.id]+1!=native_order[b.id]
                           or not continues_native_paragraph(a,b) for a,b in pairwise(lines)):
                        continue
            if following and (not narrated or following['scene_mention']!=report['scene_mention']):
                continue
            bridge = text[left['end']:right['start']]
            tail = after_quote.split('\n\n',1)[0].strip()
            effort_tail = effortful_completion and report['verb']=='got out' and STRAINED_VOICE_TAIL.fullmatch(tail)
            ordered_aside = (report.get('ordered_subject') and punctuation in ',;'
                             and text[left['end']-2]==',')
            resumed = resumed and punctuation==','
            resumed_aside = resumed and RESUMED_REPORT_ASIDE.fullmatch(gap)
            gesture = (gestural_continuations and not following and punctuation==','
                       and FIRST_PERSON_WORD.search(text[left['start']+1:left['end']-1])
                       and FIRST_PERSON_WORD.match(words) and REPORTING_GESTURE.fullmatch(gap))
            aside = False
            if viewpoint and not following:
                if punctuation==',':
                    aside = bool(SPEECH_SOUND_ASIDE.fullmatch(gap))
                elif punctuation=='.' and (owned := VIEWPOINT_ASIDE.fullmatch(gap)):
                    action = owned['action']
                    aside = not (ASIDE_OTHER_ACTOR.search(action) or ASIDE_TURN_CUE.search(action)
                                 or HANDOFF.search(action) or REPORTING_HANDOFF.search(action))
            if (not left['end']<=report['reporting_start']<stop<=right['start']
                    or '\n\n' in bridge and not (native_resume or same_subject_action or before_note)
                    or not (gesture or aside or resumed_aside or same_subject_action) and gap.strip()
                    or not mixed_head and text[left['start']]!=text[right['start']]
                    or not words or (words[-1] not in '.!?' and not before_note and not (
                        (resumed or ordered_aside) and words.endswith(('—','–','--','…'))))
                    or not (mixed_head or gesture or ordered_aside or (aside or same_subject_action or punctuation=='.') and words[0].isupper()
                            or same_subject_action and action is ATTACHED_REPORT_ACTION
                            or native_title and native_resume
                            or narrated and punctuation==',' and words[0].islower()
                            or semicolon_continuations and punctuation==';' and words[0].islower())
                    or not (before_note or mixed_head or effort_tail) and tail not in ('','.','!','?')):
                continue
            if any(protected_ownership(blocks[part['block']],part) for part in second['parts']):
                continue
            yield second,first,report


def repeated_pronoun_reports(scenes, reports, blocks, roles, native_order=None):
    """Follow a comma continuation when its next reporting subject is a bare pronoun."""
    from .dialogue_callbacks import source_parts
    from .dialogue_context import compatible, continues_native_paragraph, protected_ownership
    from .dialogue_identity import person_name, source_at

    for _,text,context,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for left,right in pairwise(context):
            first,second = left['fragment'],right['fragment']
            prior = reports.get(first['id'])
            following = reports.get(second['id'])
            if (not prior or not following or first['speaker'] is None or second['speaker'] is not None
                    or first.get('basis') not in ('explicit_reporting_clause','verified_cast_report')
                    or any(q.get('continued') or q.get('mixed_delimiters') or q.get('narrative_use')
                           or q.get('ambiguous_name') or 'spoken_form' in q or len(q['parts'])!=1
                           for q in (first,second))):
                continue
            actor = prior['actor']
            pronoun = following['actor'].casefold()
            anchor = first.get('repeated_report_anchor')
            if (pronoun not in ('he','she') or not compatible(roles[first['speaker']],pronoun)
                    or prior.get('voice_source') or following.get('voice_source')
                    or following.get('kinship_report')
                    or (actor.casefold()!=pronoun if anchor else not person_name(actor))
                    or prior['verb'] not in ('said','continued','added','went on')
                    or following['verb'] not in ('said','continued','added','went on')):
                continue
            start,end = prior['reporting_start'],prior['reporting_end']
            report_start,report_end = following['reporting_start'],following['reporting_end']
            bridge = text[left['end']:right['start']]
            words = text[right['start']+1:right['end']-1].strip()
            if (text[left['end']-2:left['end']-1]!=',' or not bridge.rstrip().endswith(',')
                    or not words[:1].islower() or text[left['start']]!=text[right['start']]
                    or not left['end']<=start<end<=right['start']
                    or not right['end']<=report_start<report_end
                    or text[left['end']:start].strip() or text[right['end']:report_start].strip()):
                continue
            reflexive = 'himself' if pronoun=='he' else 'herself'
            extra = text[end:right['start']]
            verb = re.escape(following['verb'])
            if (not re.fullmatch(rf'\s*(?:to\s+{reflexive}\s*)?,?\s*',extra,re.I)
                    or not re.fullmatch(rf'(?:{pronoun}\s+{verb}|{verb}\s+{pronoun})\s*[,.;]?\s*',
                                        text[report_start:report_end],re.I)):
                continue
            if protected_ownership(blocks[second['parts'][0]['block']],second['parts'][0]):
                continue
            whole = source_at(locations,offsets,left['start'],report_end)
            if whole:
                proof = [{**whole,'sha256':digest(text[left['start']:report_end].encode())}]
            elif native_order:
                proof = source_parts(text,locations,(left['start'],report_end))
                sequence = [blocks[part['block']] for part in proof]
                if len(sequence)<2 or any(native_order[a.id]+1!=native_order[b.id]
                    or not continues_native_paragraph(a,b) for a,b in pairwise(sequence)):
                    continue
            else:
                continue
            tail = source_parts(text,locations,(end,right['start'])) if extra.strip() else ()
            witnesses = [{'block':part['block'],'start':part['start'],'end':part['end'],
                          'visible_sha256':part['sha256']} for part in proof]
            yield first,second,following,tail,witnesses


def narrated_speaker_continuations(scenes, reports, bindings, blocks):
    """Resume a source-owned first-person turn after a comment on the speaker's sincerity."""
    from .character_review import witness
    from .dialogue_context import protected_ownership

    for _,text,context,locations in scenes:
        offsets = [start for _,start,_ in locations]
        for index,(left,right) in enumerate(pairwise(context)):
            first,second = left['fragment'],right['fragment']
            if (not first['speaker'] or second['speaker'] or reports.get(second['id'])
                    or second.get('narrative_use') or 'spoken_form' in second
                    or any(f['continued'] or f['mixed_delimiters'] for f in (first,second))
                    or len(first['parts'])!=1 or len(second['parts'])!=1
                    or first['parts'][0]['block']!=second['parts'][0]['block']
                    or text[left['start']]!=text[right['start']]):
                continue
            aside = SINCERITY_ASIDE.fullmatch(text,left['end'],right['start'])
            if not aside or '\n\n' in aside[0] or bindings.get((aside['actor'].casefold(),None))!=first['speaker']:
                continue
            previous = text[left['start']+1:left['end']-1].strip()
            words = text[right['start']+1:right['end']-1].strip()
            if (not FIRST_PERSON_WORD.search(previous) or not FIRST_PERSON_WORD.match(words)
                    or words[-1:] not in '.!?'):
                continue
            anchor = left
            if first.get('basis')!='explicit_reporting_clause':
                if not index or not previous[:1].islower():
                    continue
                anchor = context[index-1]
                origin = anchor['fragment']
                report = reports.get(origin['id'])
                if (origin.get('basis')!='explicit_reporting_clause' or origin['speaker']!=first['speaker']
                        or not report or report.get('voice_source') or report.get('kinship_report')
                        or not anchor['end']<=report['reporting_start']<report['reporting_end']<=left['start']
                        or text[report['reporting_end']-1]!=',' or text[report['reporting_end']:left['start']].strip()):
                    continue
            if protected_ownership(blocks[second['parts'][0]['block']],second['parts'][0]):
                continue
            evidence = witness(locations,offsets,text,*aside.span())
            if evidence:
                yield second,first,anchor['fragment'],evidence


def collapses_pair(fact, redirected):
    if pair:=fact.get('distinct_roles'):
        left,right = (redirected.get(role,(role,None))[0] for role in pair)
        return left==right
    return False


def discover(document, initial_roles, reporting_rules, identity=None, *, identity_revision=None,
             shared_speech=False, source_bound_roles=False, saved_merge_roles=(), reviewed_roles=()):
    """Discover speaking identities and resolve local evidence over a source edition."""
    from .dialogue_context import (ORDERED_REFERENCE, acknowledged_neuter_replies, acknowledged_parent_reports,
                                   acknowledged_replies, added_report_subjects, continues_native_paragraph,
                                   directed_question_subjects, identified_reply_subjects, interrupted_reporting_subjects,
                                   narrated_reporting_subjects, nodded_question_followups, ordered_reporting_subjects, policy,
                                   reported_account_subjects, resolve_scene, resumed_report_subjects)
    from .dialogue_identity import (REVISION, SUPPLEMENT, TITLED_PARTICLE_NAME, bind_names, heading,
                                    narrated_family_members, normalize_name, printed_self_names,
                                    self_introductions, source_role_id, viewpoints)
    from .performance import CONTEXT_VERSION, attribution_actor

    identity_revision = REVISION if identity_revision is None else identity_revision
    mail_quotes = {}
    if identity_revision>=58:
        from .text_evidence import mail_headers

        mail_quotes = {block.id:(match.start('opening'),*match.span('ending'))
                       for block,match,_,_,_ in mail_headers(document.blocks)}
    recipes,cue_pattern,_ = reporting_rules
    split_report = (split_speech_report(cue_pattern,addressed=identity_revision>=130,
                                       announcements=identity_revision>=131,addressed_resumption=identity_revision>=197)
                    if identity_revision>=125 else None)
    gesture_report = (split_speech_report(cue_pattern,addressed=True,announcements=True,gesture=True,
                                           derisive_reports=identity_revision>=152)
                      if identity_revision>=133 else None)
    sibling_report = (mixed_sibling_report(cue_pattern,interrupted_gestures=identity_revision>=151,
                                          balanced_siblings=identity_revision>=167,
                                          demonstration_asides=identity_revision>=171,
                                          adverbial_pronoun_asides=identity_revision>=174)
                      if identity_revision>=150 else None)
    actor_pattern = attribution_actor(CONTEXT_VERSION)
    if identity_revision>=31:
        actor_pattern = rf'(?:{TITLED_PARTICLE_NAME}|{actor_pattern})'
    if identity_revision>=261:
        actor_pattern = rf'(?:{APOSTROPHIZED_REPORT_NAME}|{actor_pattern})'
    roles = {identifier:dict(role) for identifier,role in initial_roles.items()}
    protected_subjects = {' '.join(label.casefold().split()) for role in initial_roles.values()
                          for label in (role['label'],*role.get('aliases',()))}

    def keep_reporting_subject(actor):
        label = ' '.join(actor.casefold().split())
        return label in protected_subjects or any(
            source_role_id(document.source_sha256,label,scope) in initial_roles for scope in (scene,None))

    observations = []
    vocal_tags = []
    portrayal_witnesses = []
    interruption_links = []
    local_families = {}
    scenes = []
    turns = {}
    unresolved = []
    groups = []
    pending = []
    shared = []
    source_positions = ({block.id:i for i,block in enumerate(document.blocks)}
                        if shared_speech or identity_revision>=25 else {})
    work_frames = [{}]
    frames_by_scene = {}
    frame = None
    block_scenes = {}
    scene = 0
    previous_chapter = None
    recording_boundaries = set()
    if identity_revision>=299:
        from .dialogue_continuity import recorded_lesson_boundaries

        recording_boundaries.update(recorded_lesson_boundaries(document.blocks))
    for block in document.blocks:
        chapter = block.locator.get('chapter_id') or block.chapter
        printed_boundary, viewpoint = heading(block)
        standalone = block.source.strip()
        supplement = identity_revision>=2 and (
            chapter!=previous_chapter and SUPPLEMENT.fullmatch(block.chapter.strip())
            or len(standalone)<=140 and '\n' not in standalone and SUPPLEMENT.fullmatch(standalone))
        new_frame = frame is None or printed_boundary or chapter!=previous_chapter or supplement
        boundary = (new_frame or block.role in ('scene_break','heading')
                    or bool(re.fullmatch(r'(?:\*\s*){3,}',block.source.strip())))
        if boundary:
            if pending:
                groups.append((scene,pending))
                pending = []
            scene += 1
        if new_frame:
            frame = block.id
            if supplement and work_frames[-1]:
                work_frames.append({})
            work_frames[-1][frame] = viewpoint
        frames_by_scene[scene] = frame
        block_scenes[block.id] = scene
        previous_chapter = chapter
        if block.role!='body' or block.issue or printed_boundary and len(block.source.splitlines())==1:
            continue
        pending.append(block)
    if pending:
        groups.append((scene,pending))
    if identity_revision>=276:
        from .dialogue_calls import apply_planned_call, planned_contacts

        works_by_frame = {frame:index for index,frames in enumerate(work_frames) for frame in frames}
        works_by_scene = {scene:works_by_frame[frame] for scene,frame in frames_by_scene.items()}
        works_by_block = {block:works_by_scene[scene] for block,scene in block_scenes.items()}
        contacts = planned_contacts(document.blocks,block_scenes,works_by_block,visible_source)
    for scene,blocks in groups:
        visible = {block.id:visible_source(block) for block in blocks}
        for block_id in visible.keys() & mail_quotes.keys():
            first,start,end = mail_quotes[block_id]
            reading = visible[block_id]
            visible[block_id] = reading[:first]+' '+reading[first+1:start]+' '*(end-start)+reading[end:]
        text = '\n\n'.join(visible[block.id] for block in blocks)
        locations = []
        position = 0
        for block in blocks:
            locations.append((block,position,position+len(block.source)))
            position += len(block.source)+2
        scan = quotations(text,elided_recipients=identity_revision>=47,
                          repeated_nested_closer=identity_revision>=96,
                          recover_orphan_apostrophes=identity_revision>=104,
                          mixed_top_level=identity_revision>=112,interrupted_quote_beats=identity_revision>=115,
                          postposed_mixed_reports=identity_revision>=116,narrated_quote_restarts=identity_revision>=117,
                          adverbial_mixed_reports=identity_revision>=120,
                          split_report=split_report,gesture_report=gesture_report,
                          named_cutoff_beats=identity_revision>=144,supplemental_mixed_reports=identity_revision>=145,
                          vocal_effort_reports=identity_revision>=146,sibling_report=sibling_report,
                          paragraph_cutoff_restarts=identity_revision>=152,
                          mixed_elision_closers=identity_revision>=154,anonymous_replies=identity_revision>=155,
                          mixed_single_siblings=identity_revision>=163,adverbial_cutoff_restarts=identity_revision>=169,
                          postposed_outcries=identity_revision>=175,altered_voice_reports=identity_revision>=181,
                          possessive_voice_beats=identity_revision>=188,orphaned_double_marks=identity_revision>=189,
                          elided_until=identity_revision>=196,corroborated_double_closers=identity_revision>=198,
                          reaction_double_closers=identity_revision>=201,structured_mixed_quotes=identity_revision>=202,
                          interrupted_mixed_speech=identity_revision>=205,
                          malformed_speech_boundaries=identity_revision>=226,
                          interrupted_exclamations=identity_revision>=233,mixed_quote_bridges=identity_revision>=241,
                          causal_elisions=identity_revision>=262,audible_quote_asides=identity_revision>=265,
                          curly_reported_restart=identity_revision>=272,live_speech=identity_revision>=279,
                          office_replies=identity_revision>=281,witnessed_restarts=identity_revision>=283,
                          silent_restarts=identity_revision>=290,vocal_restarts=identity_revision>=294,
                          named_voice_restarts=identity_revision>=305,
                          scene_cutoffs=identity_revision>=306,
                          printed_quote_boundaries=identity_revision>=309,
                          discussion_restarts=identity_revision>=313,
                          quiz_replies=identity_revision>=316,news_replies=identity_revision>=318,
                          postposed_delivery=identity_revision>=320,
                          spluttered_questions=identity_revision>=349)
        native_title_wraps = ()
        if identity_revision>=99 and document.format=='pdf':
            from .pdf_layout import adjacent_native_lines

            native_title_wraps = {end for (left,_,end),(right,_,_) in pairwise(locations)
                                  if source_positions[right.id]==source_positions[left.id]+1
                                  and adjacent_native_lines(left,right)}
        questioned = {}
        if identity_revision>=102:
            from .cast_quotation_use import questioned_speech

            questioned = dict(questioned_speech(text,scan.quotations,native_title_wraps))
        context = []
        def source_parts(first,last):
            if identity_revision>=285 and first>=last:
                # An attribution can identify a speaker without enclosing a
                # reporting clause. There is no narrator range to project.
                return []
            return [{'block':block.id,'start':max(start,first)-start,'end':min(end,last)-start}
                    for block,start,end in locations if start<last and first<end]
        turn_ids = {}
        local_quotes = {}
        protected = {}
        for quote in scan.quotations:
            if quote.depth:
                continue
            parts = source_parts(quote.start,quote.end)
            identifier = source_turn_id(document.source_sha256,parts)
            turn_ids[quote.start,quote.end] = identifier
            turns[identifier] = {'id':identifier,'scene':scene,'parts':parts,'speaker':None,
                                 'kind':'quotation','continued':bool(quote.continued_at),
                                 'mixed_delimiters':quote.mixed_delimiters}
            if quote.missing_opening:
                turns[identifier]['missing_opening'] = True
            scope = questioned.get((quote.start,quote.end))
            if scope:
                proof = source_parts(*scope)
                turns[identifier]['narrative_use'] = {'kind':'unconfirmed_report','source':proof[0],
                    **({'parts':proof} if len(proof)>1 else {}),'visible_sha256':digest(text[slice(*scope)].encode())}
            part = parts[0]
            raw = visible[part['block']]
            bare = len(parts)==1 and not (raw[:part['start']].strip() or raw[part['end']:].strip())
            if shared_speech and len(parts)==1 and not scope:
                local_quotes.setdefault(part['block'],[]).append((part['start'],part['end'],identifier))
            if shared_speech:
                for hit in parts:
                    protected.setdefault(hit['block'],[]).append((hit['start'],hit['end']))
            context.append({'start':quote.start,'end':quote.end,'fragment':turns[identifier],'bare':bare})
        if shared_speech:
            from .shared_dialogue import observes
            for issue in scan.unresolved:
                for hit in source_parts(issue['start'],issue['end']):
                    protected.setdefault(hit['block'],[]).append((hit['start'],hit['end']))
            previous = None
            for block in blocks:
                prior = ((previous,visible[previous]) if previous and
                         source_positions[previous]+1==source_positions[block.id] else None)
                for observed in observes(visible[block.id],local_quotes.get(block.id,()),
                                          protected.get(block.id,()),prior):
                    shared.append({**observed,'block':block,'scene':scene})
                previous = block.id
        if context:
            scenes.append((frames_by_scene[scene],text,context,locations))
        for issue in scan.unresolved:
            for block,start,end in locations:
                if start<=issue['start']<end:
                    unresolved.append({'block':block.id,'start':issue['start']-start,'end':len(block.source),
                                       'reason':issue['reason']})
        native_report_wraps = {end for (left,_,end),(right,_,_) in pairwise(locations)
                               if identity_revision>=56 and source_positions[left.id]+1==source_positions[right.id]
                               and continues_native_paragraph(left,right)}
        native_label_wraps = ()
        if identity_revision>=77 and document.format=='pdf':
            from .dialogue_callbacks import wrapped_report_label

            native_label_wraps = {end for (left,_,end),(right,_,_) in pairwise(locations)
                                  if source_positions[right.id]==source_positions[left.id]+1
                                  and wrapped_report_label(left,right)}
        scene_vocal_tags = []
        direct = direct_evidence(text,scan.quotations,cue_pattern,actor_pattern,
                                 quoted_onset=identity_revision>=2,exclaimed=identity_revision>=3,
                                 spoken_forms=identity_revision>=5,reporting_cues=identity_revision>=7,
                                 extended_reporting=identity_revision>=9,vocal_manners=identity_revision>=12,
                                 voice_sources=identity_revision>=13,named_onsets=identity_revision>=21,
                                 standalone_report=identity_revision>=25,reporting_names=identity_revision>=26,
                                 kinship_reports=identity_revision>=36,named_relatives=identity_revision>=37,
                                 interjection_reports=identity_revision>=40,complete_reporting=identity_revision>=41,
                                 reported_turn_onset=identity_revision>=43,named_speech_opening=identity_revision>=44,
                                 continued_turn_reports=identity_revision>=50,
                                 comparative_reporting_manner=identity_revision>=55,
                                 native_report_wraps=native_report_wraps,
                                 extended_neuter=identity_revision>=57,
                                 attached_speech_verbs=identity_revision>=59,
                                 fronted_report=identity_revision>=62,
                                 voice_origins=identity_revision>=64,
                                 coordinated_voice_origins=identity_revision>=65,
                                 leading_reporting_manner=identity_revision>=69,
                                 wrapped_leading_manner=identity_revision>=70,
                                 native_label_wraps=native_label_wraps,descriptive_onsets=identity_revision>=78,
                                 pronoun_resumptions=identity_revision>=84,
                                 keep_reporting_subject=keep_reporting_subject if identity_revision>=88 else None,
                                 rejoinder_reports=identity_revision>=89,
                                 wrapped_pronoun_reports=identity_revision>=92,
                                 vocal_outcry_reports=identity_revision>=98,
                                 titled_epithets=identity_revision>=99,native_title_wraps=native_title_wraps,
                                 wrapped_preposed_reports=identity_revision>=101,inline_title_wraps=identity_revision>=105,
                                 action_reports=identity_revision>=107,interposed_reports=identity_revision>=108,
                                 repeated_word_reports=identity_revision>=109,
                                 named_speech_cues=identity_revision>=117,
                                 split_vocal_reports=identity_revision>=124, introduced_speakers=identity_revision>=127,
                                 addressed_reports=identity_revision>=130, announcements=identity_revision>=131,
                                 addressed_assurances=identity_revision>=325,
                                 revealed_speakers=identity_revision>=131,strained_reports=identity_revision>=137,
                                 croaked_reports=identity_revision>=140, hesitant_questions=identity_revision>=143,
                                 grumbled_reports=identity_revision>=145,vocal_effort_reports=identity_revision>=146,
                                 deliberative_questions=identity_revision>=149,derisive_reports=identity_revision>=152,
                                 effortful_completion=identity_revision>=166,
                                 interposed_comparatives=identity_revision>=167,
                                 clarification_reports=identity_revision>=167,possessive_voice_beats=identity_revision>=188,
                                 named_insistence=identity_revision>=188,addressed_resumption=identity_revision>=197,
                                 delivery_asides=identity_revision>=199,named_spat=identity_revision>=203,
                                 named_drawled=identity_revision>=205,visual_speaker_reveals=identity_revision>=225,
                                 rumbled_reports=identity_revision>=229,
                                 coordinated_reporting_subjects=identity_revision>=233,
                                 affective_reporting_manner=identity_revision>=250,
                                 named_outcry_reports=identity_revision>=251,
                                 apostrophized_reports=identity_revision>=261,
                                 relative_object_reports=identity_revision>=262,
                                 named_purred_reports=identity_revision>=267,
                                 responsive_delivery=identity_revision>=295,
                                 narrated_vocal_leads=identity_revision>=296,named_question_leads=identity_revision>=305,
                                 adjacent_named_reports=identity_revision>=327,results_announcements=identity_revision>=334,
                                 direct_vocal_witnesses=identity_revision>=339,
                                 final_adjunct_reports=identity_revision>=408,
                                 prepared_self_introductions=identity_revision>=416,
                                 passive_speaker_introductions=identity_revision>=437,
                                 isolated_vocal_tags=scene_vocal_tags if identity_revision>=445 else None)
        if identity_revision>=305:
            direct.extend(named_voice_restart_reports(text,scan.quotations,direct))
            direct.sort(key=lambda row:row['quote'].start)
        if questioned:
            direct = [row for row in direct if (row['quote'].start,row['quote'].end) not in questioned]
        if identity_revision>=100:
            from .dialogue_context import protected_ownership

            def bridge_blocks(start,end):
                parts = source_parts(start,end)
                indices = [source_positions[part['block']] for part in parts]
                if (any(a+1!=b for a,b in pairwise(indices))
                        or any(protected_ownership(document.blocks[i],part) for i,part in zip(indices,parts))):
                    return []
                return [part['block'] for part in parts]

            direct = attached_report_continuations(text,scan.quotations,direct,recipes,bridge_blocks,native_title_wraps,
                                                   relative_asides=identity_revision>=103,
                                                   gesture_report=gesture_report,scoped_self_names=identity_revision>=137)
        if identity_revision>=25:
            for observed in direct[:]:
                if observed.get('standalone_report'):
                    anchor = (observed['reporting_end']-1 if identity_revision>=78 else
                              observed['mention_start'])
                    tagged, = source_parts(anchor,anchor+1)
                    opened = source_parts(observed['quote'].start,observed['quote'].end)[0]
                    if source_positions[opened['block']]!=source_positions[tagged['block']]+1:
                        direct.remove(observed)
        if identity_revision>=97:
            from .dialogue_exchange import exchange_witnesses
            from .dialogue_interjections import observe as observe_interjections

            offsets = [start for _,start,_ in locations]
            def exchange_source(first,last):
                return exchange_witnesses(text,locations,offsets,source_positions,first,last)

            if identity_revision>=309:
                from .dialogue_live_speech import echoed_outcry_report, repaired_public_speech

                direct = repaired_public_speech(text,scan.quotations,direct,exchange_source,
                                                discussion_restarts=identity_revision>=313,
                                                postposed_delivery=identity_revision>=320)
                if len(after:=document.blocks[source_positions[blocks[-1].id]+1:][:2])==2:
                    divider,following = after
                    if (re.fullmatch(r'(?:\*\s*){3,}',divider.source.strip()) and following.role=='body'
                            and not following.issue and frames_by_scene[block_scenes[following.id]]==frames_by_scene[scene]):
                        echoed_outcry_report(text,scan.quotations,direct,exchange_source,following)
                        direct.sort(key=lambda row:row['quote'].start)
            direct = observe_interjections(text,scan.quotations,direct,exchange_source,
                                           appositive_cues=cue_pattern if identity_revision>=132 else None,
                                           named_reactions=identity_revision>=134,startled=identity_revision>=140,
                                           embedded_appositive=identity_revision>=203,
                                           trailing_reports=identity_revision>=204)
        if identity_revision>=136:
            from .dialogue_anonymous import observations as described_speakers

            direct = described_speakers(text,scan.quotations,direct,exchange_source,
                                        anonymous_replies=identity_revision>=155,service_exchanges=identity_revision>=244,
                                        first_anonymous_reply=identity_revision>=258,
                                        indirect_staff_reports=identity_revision>=259,
                                        returning_staff_reports=identity_revision>=260,
                                        profiled_speakers=identity_revision>=264,
                                        profiled_exchanges=identity_revision>=270,
                                        ranked_exchanges=identity_revision>=274,
                                        adviser_exchanges=identity_revision>=275,
                                        profiled_conversations=identity_revision>=278,
                                        parent_comparisons=identity_revision>=278,
                                        live_speech=identity_revision>=279,office_replies=identity_revision>=281,
                                        arena_announcers=identity_revision>=414,
                                        service_speakers=identity_revision>=433,
                                        audience_voices=identity_revision>=434)
        if identity_revision>=276 and contacts[0]:
            direct = apply_planned_call(text,scan.quotations,direct,exchange_source,contacts,
                                        source_positions,works_by_scene[scene])
        block_offsets = [start for _,start,_ in locations] if identity_revision>=19 else ()
        quote_ends = [quote.end for quote in scan.quotations if quote.depth==0] if block_offsets else ()
        open_quote = min((row['start'] for row in scan.unresolved),default=len(text))
        if identity_revision>=53:
            from .dialogue_portrayals import witnesses

            portrayal_witnesses.extend(witnesses(text,context,locations,open_quote,scene))
        if identity_revision>=9:
            from .cast_quotation_use import embedded_prose, printed_quotation, witness

            spoken = {(row['quote'].start,row['quote'].end) for row in direct}
            group_turns = {row['turn'] for row in shared if row['scene']==scene}
            embedded = set()
            for row in context:
                first,last = row['start'],row['end']
                fragment = row['fragment']
                if (fragment['id'] in group_turns or len(fragment['parts'])!=1
                        or fragment.get('narrative_use')):
                    continue
                use = (printed_quotation(text,first,last,mixed_inscriptions=identity_revision>=309)
                       if identity_revision>=282 else None)
                if not use and identity_revision>=200:
                    use = embedded_prose(text,first,last)
                if not use and (first,last) not in spoken:
                    use = witness(text,first,last,reported_phrases=identity_revision>=120,
                                  recalled_sayings=identity_revision>=159,
                                  written_message_closings=identity_revision>=232)
                if use:
                    kind,start,end = use
                    parts = source_parts(start,end)
                    spanning_label = kind=='written_message' or (identity_revision>=282 and kind=='quoted_label')
                    if len(parts)==1 or (spanning_label and len(parts)==2
                                         and source_positions[parts[1]['block']]==source_positions[parts[0]['block']]+1):
                        fragment['narrative_use'] = {'kind':kind,'source':parts[0],
                                                     **({'parts':parts} if len(parts)>1 else {}),
                                                     'visible_sha256':digest(text[start:end].encode())}
                        if kind in ('unspoken','quoted_label'):
                            embedded.add((first,last))
            if embedded:
                direct = [row for row in direct if (row['quote'].start,row['quote'].end) not in embedded]
        for row in scene_vocal_tags:
            quote = row['quote']
            witness = source_parts(row['mention_start'],row['mention_end'])
            report = source_parts(row['reporting_start'],row['reporting_end'])
            parts = source_parts(quote.start,quote.end)
            if len(parts)!=1 or len(witness)!=1 or len(report)!=1:
                continue
            mention, = witness
            if mention['block']==parts[0]['block']==report[0]['block']:
                vocal_tags.append({**row,'turn':turn_ids[quote.start,quote.end],'scene':scene,'parts':parts,
                                   'block':mention['block'],'mention_start':mention['start'],'mention_end':mention['end'],
                                   'reporting_parts':report})
        for observed in direct:
            if intro:=observed.pop('introduced_subject',None):
                label,mention_start,mention_end,start = intro
                end = observed['reporting_end']
                if bridge_blocks(start,end):
                    observed.update(actor=label,mention_start=mention_start,mention_end=mention_end,
                                    introduction_witness=[
                        {**part,'visible_sha256':digest(visible[part['block']][part['start']:part['end']].encode())}
                        for part in source_parts(start,end)])
            quote = observed['quote']
            if ((observed.get('hesitant_question') or observed.get('deliberative_question'))
                    and len(bridge_blocks(observed['reporting_start'],quote.end))!=1):
                continue
            parts = source_parts(quote.start,quote.end)
            mention_start,mention_end = observed['mention_start'],observed['mention_end']
            mention = next(((block,start) for block,start,end in locations
                            if start<=mention_start and mention_end<=end),None)
            if mention is None and mention_start+3 in native_label_wraps and text[mention_start:mention_start+3]=='the':
                # Anchor the entity on the printed label. The report below
                # retains the article and label as two exact source spans.
                mention_start += 5
                mention = next(((block,start) for block,start,end in locations
                                if start==mention_start and mention_end<=end),None)
            if mention is None and (observed.get('titled_epithet') or observed.get('wrapped_action_subject')):
                name_parts = source_parts(mention_start,mention_end)
                if len(name_parts)==2:
                    # The report retains the full title. The name anchor
                    # uses its final printed part across the verified wrap.
                    mention = next(((block,start) for block,start,end in locations
                                    if block.id==name_parts[-1]['block']
                                    and start-2 in native_title_wraps and mention_end<=end),None)
                    if mention is not None:
                        mention_start = mention[1]
            if not parts or mention is None:
                continue
            block,start = mention
            if claim:=observed.pop('kinship_name',None):
                phrase = source_parts(observed['mention_start'],claim['end'])
                exact = text[observed['mention_start']:claim['end']]
                if len(phrase)==1 and block.source[phrase[0]['start']:phrase[0]['end']]==exact:
                    observed['kinship_name'] = {'label':claim['label'],'evidence':[{**phrase[0],
                        'sha256':digest(exact.encode())}]}
            turn = turn_ids[quote.start,quote.end]
            if block_offsets and quote.start<=open_quote:
                index = bisect_right(block_offsets,quote.start)-1
                preceding = bisect_right(quote_ends,quote.start)
                start_context = max(block_offsets[max(0,index-1)],quote_ends[preceding-1] if preceding else 0)
                members = narrated_family_members(text,' '.join(observed['actor'].split()),start_context,quote.start)
                if members:
                    local_families[turn] = [(label,source_parts(first,last)[0]) for label,first,last in members]
            if prior:=observed.get('interrupted_from'):
                replies = observed['interruption_quotes']
                interruption_links.append((turn,turn_ids[prior.start,prior.end],
                                           [turn_ids[q.start,q.end] for q in replies]))
                report = []
            else:
                report = source_parts(observed['reporting_start'],observed['reporting_end'])
            if form:=observed.get('spoken_form'):
                sources = {item.id:item.source for item,_,_ in locations if any(p['block']==item.id for p in report)}
                witness = [{**part,'sha256':digest(sources[part['block']][part['start']:part['end']].encode())}
                           for part in report]
                turns[turn]['spoken_form'] = {'kind':form,'source':witness}
            if claim:=observed.get('scoped_self_name'):
                label,a,z = claim
                witness, = source_parts(a,z)
                observed['scoped_self_name'] = {'label':label,'source':witness}
            if earlier:=observed.get('distinct_from'):
                observed['distinct_from'] = [turn_ids[q.start,q.end] for q in earlier]
            observations.append({**observed,'block':block.id,'scene':scene,'parts':parts,
                                 'turn':turn,'reporting_parts':report,
                                 'actor':' '.join(observed['actor'].split()),
                                 'scene_mention':(observed['mention_start'],observed['mention_end']),
                                 'mention_start':mention_start-start,'mention_end':mention_end-start})

    portrayals = []
    if portrayal_witnesses:
        from .dialogue_portrayals import reconcile as reconcile_portrayals

        portrayals = reconcile_portrayals(observations,portrayal_witnesses,document.blocks,
                                          initial_roles,document.source_sha256,REPORTING_ADVERB)
    names = {}
    voice_names = {}
    deferred_exclaim_names = set()
    ordered_references = {}
    pronouns = {'he','she','they','i','we','you','it'}
    deferred_rejoinders = {}
    scoped_speakers = {}

    def reported_name(observed):
        label = observed['actor']
        folded = label.casefold()
        nominal = label[:1].islower() or folded.startswith(('the ','a ','an ','my ','your ','his ','her ','our ','their '))
        scope = observed.get('portrayal_scope',observed['scene'] if nominal or observed.get('kinship_report') else None)
        return folded,scope

    aliases_by_scene = {}
    for observed in observations:
        if claim:=observed.get('scoped_self_name'):
            form = claim['label'].casefold(),observed['scene']
            aliases_by_scene.setdefault(form,set()).add(reported_name(observed))
    scoped_aliases = {form:next(iter(anchors)) for form,anchors in aliases_by_scene.items() if len(anchors)==1}

    for observed in observations:
        if observed.get('rejoinder'):
            deferred_rejoinders[observed['turn']] = observed
            continue
        label = observed['actor']
        folded = label.casefold()
        if observed.get('source_scoped_role'):
            anchor = {'block':observed['block'],'start':observed['mention_start'],'end':observed['mention_end']}
            identifier = source_role_id(document.source_sha256,label,anchor)
            role = roles.setdefault(identifier,{'id':identifier,'label':label})
            if role['label']==identifier:
                role['label'] = label
            role['aliases'] = list(dict.fromkeys([*role.get('aliases',()),label]))
            role['scope_scene'] = observed['scene']
            role['discovery'] = 'described_speaker'
            if observed.get('audience_voice'):
                from .dialogue_audience import BRIEF as audience_brief

                role['discovery'] = 'audience_voice'
                role.setdefault('brief',audience_brief)
            scoped_speakers[observed['turn']] = identifier
            for earlier in observed.get('distinct_from',()):
                turns[earlier].setdefault('excluded_speakers',[]).append(identifier)
            continue
        if (identity_revision>=71 and not observed.get('voice_source')
                and (ordinal:=ORDERED_REFERENCE.fullmatch(label))
                and not any(folded in (role['label'].casefold(),*(form.casefold() for form in role.get('aliases',())))
                            for role in initial_roles.values())):
            ordered_references[observed['turn']] = int(ordinal[1]=='latter')
            continue
        if (folded in pronouns or observed['turn'] in local_families
                or (folded,observed['scene']) in scoped_aliases):
            continue
        name = reported_name(observed)
        discovered_names = voice_names if 'voice_origin' in observed else names
        discovered_names.setdefault(name,label)
        if claim:=observed.get('kinship_name'):
            full = claim['label']
            names.setdefault((full.casefold(),None),full)
        if observed['verb']=='exclaimed':
            deferred_exclaim_names.add(name)
    for observed in shared:
        for label,_,_ in observed['names']:
            names.setdefault((label.casefold(),None),label)

    reports = {row['turn']:row for row in observations if not row.get('rejoinder')}
    identity_reports = {turn:row for turn,row in reports.items() if 'spoken_form' not in row}
    context_reports = {turn:row for turn,row in reports.items() if row['verb'] not in ('began','exclaimed')
                       and not row.get('account_resumption')
                       and not row.get('bounded_service_speaker')
                       and not row.get('bounded_source_speaker')} if identity_revision>=2 else reports
    for row in context_reports.values():
        name = row['actor'].casefold()
        deferred_exclaim_names.difference_update(((name,None),(name,row.get('portrayal_scope',row['scene']))))
    def find_viewpoints(revision, source_reports):
        return {frame:evidence for group in work_frames for frame,evidence in viewpoints(
            [row for row in scenes if row[0] in group],source_reports,group,revision=revision).items()}

    viewpoint_evidence = find_viewpoints(identity_revision,identity_reports)
    independent_reports = {turn:row for turn,row in context_reports.items() if turn in identity_reports}
    prior_viewpoints = (find_viewpoints(1,independent_reports)
                        if identity_revision>=2 and viewpoint_evidence else viewpoint_evidence)
    prior_names = {rows[0]['label'].casefold() for rows in prior_viewpoints.values()}
    for evidence in viewpoint_evidence.values():
        label = evidence[0]['label']
        names.setdefault((label.casefold(),None),label)
    known_names = set(names)
    introductions = {}
    if identity_revision>=3:
        for _,text,context,locations in scenes:
            introductions.update(self_introductions(text,context,locations,identity_reports,
                                                    reassurance=identity_revision>=113,
                                                    name_restatements=source_positions if identity_revision>=166 else None))
        for label,_,_ in introductions.values():
            names.setdefault((label.casefold(),None),label)
    call_names = {}
    if identity_revision>=266:
        from .character_review import named_call_replies

        call_names = named_call_replies(scenes,identity_reports,names,source_positions)
        for label,_ in call_names.values():
            names.setdefault((label.casefold(),None),label)
    framed_names = {}
    if identity_revision>=268:
        from .character_review import framed_self_introductions

        framed_names = framed_self_introductions(scenes,identity_reports,names,source_positions)
        for short,(label,_,greetings,report,source) in framed_names.items():
            names.setdefault((label.casefold(),None),label)
            for turn in greetings:
                introductions.setdefault(turn,(names[short,None],report,{'kind':'spoken_self_name','source':source}))
    epithet_exchanges = ()
    if identity_revision>=269:
        from .dialogue_titles import declared_epithet_exchanges

        epithet_exchanges = tuple(declared_epithet_exchanges(scenes,identity_reports,source_positions))
        for label,*_ in epithet_exchanges:
            names.setdefault((label.casefold(),None),label)
    bindings, ambiguous_names = bind_names(names,roles,document.source_sha256,
                                           replay_scoped=identity_revision>=48 or source_bound_roles,
                                           keep_printed_scopes=identity_revision>=77 and source_bound_roles)
    scoped_alias_roles = {}
    for form,anchor in scoped_aliases.items():
        if owner:=bindings.get(anchor):
            scoped_alias_roles[form] = owner
            bindings[form] = owner
    for observed in observations:
        if (claim:=observed.get('scoped_self_name')) and (
                owner:=scoped_alias_roles.get((claim['label'].casefold(),observed['scene']))):
            aliases = roles[owner]['aliases']
            if claim['label'] not in aliases:
                aliases.append(claim['label'])
    origin_roles = set()
    if new_voices:={form:label for form,label in voice_names.items() if form not in names}:
        # A newly heard title can name this speaker without making an independently
        # printed earlier short name ambiguous elsewhere in the edition.
        known_roles = set(roles)
        heard,_ = bind_names(new_voices,roles,document.source_sha256,replay_scoped=True)
        bindings.update(heard)
        known_names.update(heard)
        origin_roles = set(heard.values())-known_roles
    from .shared_dialogue import distinct_speakers, visible_event

    distinct = distinct_speakers(shared,bindings) if identity_revision>=54 and shared else None
    family_names = {(label.casefold(),None):label for members in local_families.values() for label,_ in members}
    already_bound = set(roles)
    family_bindings,_ = bind_names(family_names,roles,document.source_sha256) if family_names else ({},{})
    block_order = {b.id:index for index,b in enumerate(document.blocks)}
    identity_questions = []
    approved = []
    if portrayals:
        from .dialogue_portrayals import bind as bind_portrayals

        approved.extend(bind_portrayals(portrayals,bindings,roles,observations))
    source_aliases = {}
    if identity_revision>=16:
        from .character_review import witnessed_aliases

        source_aliases = witnessed_aliases(scenes,identity_reports,bindings)
    if identity_revision>=32:
        from .character_review import addressed_first_names

        witnessed_forms = {name for pair in source_aliases for name in pair}
        for pair,proof in addressed_first_names(scenes,identity_reports,bindings,block_order).items():
            if witnessed_forms.isdisjoint(pair):
                source_aliases[pair] = proof
    if identity_revision>=195:
        from .character_review import self_identified_first_names

        for pair,proof in self_identified_first_names(scenes,identity_reports,bindings).items():
            source_aliases.setdefault(pair,proof)
    if identity_revision>=263:
        from .character_review import introduced_first_names

        for pair,proof in introduced_first_names(scenes,identity_reports,bindings,block_order).items():
            source_aliases.setdefault(pair,proof)
    if identity_revision>=273:
        from .character_review import gesture_addressed_first_names

        for pair,proof in gesture_addressed_first_names(scenes,identity_reports,bindings,block_order).items():
            source_aliases.setdefault(pair,proof)
    if identity_revision>=321:
        from .character_review import introduced_host_aliases

        for pair,proof in introduced_host_aliases(scenes,identity_reports,bindings,block_order).items():
            source_aliases.setdefault(pair,proof)
    if identity_revision>=349:
        from .dialogue_scouting import scouting_partner_aliases

        for pair,proof in scouting_partner_aliases(scenes,bindings):
            source_aliases.setdefault(pair,proof)
    if identity_revision>=423:
        from .character_review import witnessed_surname_replies

        for pair,proof in witnessed_surname_replies(scenes,identity_reports,bindings,block_order).items():
            source_aliases.setdefault(pair,proof)
    declared_names = []
    if identity_revision>=432:
        from .dialogue_declared_names import aliases as declared_name_aliases

        for (short,long),(evidence,basis) in declared_name_aliases(scenes,identity_reports,bindings).items():
            pair = (bindings[short,None],bindings[long,None])
            if not (distinct and distinct(*pair)):
                declared_names.append({'roles':list(pair),'forms':[short,long],'evidence':evidence,'basis':basis})
    for short,(label,evidence) in call_names.items():
        full = label.casefold()
        if (short,None) in bindings and (full,None) in bindings:
            source_aliases.setdefault((short,full),(evidence,'introduced_full_name'))
    for short,(label,evidence,*_) in framed_names.items():
        full = label.casefold()
        if (short,None) in bindings and (full,None) in bindings:
            source_aliases.setdefault((short,full),(evidence,'introduced_full_name'))
    contractions = {}
    if identity_revision>=87:
        from .dialogue_titles import title_contractions

        contractions = title_contractions(scenes,identity_reports,bindings,block_order,distinct=distinct)
    if identity is not None:
        from .character_review import name_questions, resolve, viewpoint_questions

        identity_questions = name_questions(names,reports,scenes,bindings,initial_roles,distinct=distinct)
        identity_questions = [row for row in identity_questions if tuple(row['names']) not in source_aliases
                              and tuple(row['names']) not in contractions]
        identity_questions.extend(viewpoint_questions(scenes,reports,viewpoint_evidence,names))
        approved.extend(resolve(identity_questions,identity,bindings,roles,initial_roles,viewpoint_evidence,
                                distinct=distinct))
        for rows in viewpoint_evidence.values():
            label = rows[0]['label']
            binding = (label.casefold(),None)
            if binding not in bindings:
                added,_ = bind_names({binding:label},roles,document.source_sha256)
                bindings.update(added)
    viewpoint_roles = {}
    explicit_names = {row['actor'].casefold() for row in observations}
    for frame,evidence in viewpoint_evidence.items():
        if identifier := bindings.get((evidence[0]['label'].casefold(),None)):
            viewpoint_roles[frame] = {'speaker':identifier,'evidence':evidence}
            prior = prior_viewpoints.get(frame)
            if (identity_revision>=2 and evidence[0]['kind']!='local_viewpoint_address'
                    and (prior is None or prior[0]['label']!=evidence[0]['label'])):
                viewpoint_roles[frame]['reveal'] = min(
                    (row['source'] for row in evidence),key=lambda row:(block_order[row['block']],row['start']))
            aliases = [source['label'] for row in evidence for source in row.get('aliases',[])]
            roles[identifier]['aliases'] = list(dict.fromkeys([*roles[identifier]['aliases'],*aliases]))
            if evidence[0]['label'].casefold() not in explicit_names:
                roles[identifier]['discovery'] = 'narrator_identity'

    spans = {}
    mentions = []
    for turn,members in local_families.items():
        turns[turn]['ambiguous_name'] = sorted({normalize_name(label) for label,_ in members})
        for label,source in members:
            if role:=family_bindings.get((label.casefold(),None)):
                mentions.append({**source,'entity':role})
                if role not in already_bound:
                    roles[role]['discovery'] = 'narrated_family_member'

    def attribute(fragment, identifier, basis, observed=None):
        if fragment.get('narrative_use',{}).get('kind') in ('unconfirmed_report','unspoken','quoted_label','written_message'):
            return
        turn = fragment['id']
        delivery = recipes.get(observed['verb']) if observed else None
        if 'spoken_form' in fragment:
            basis = 'performed_text'
        fragment.update(kind='dialogue',speaker=identifier,basis=basis,delivery=delivery)
        for part in fragment['parts']:
            spans.setdefault(part['block'],[]).append({
                'start':part['start'],'end':part['end'],'speaker':identifier,'basis':basis,
                'delivery':delivery,'turn':turn})
        if not observed:
            return
        mention = {'block':observed['block'],'start':observed['mention_start'],'end':observed['mention_end']}
        fragment.update(surface_label=observed.get('surface_actor',observed['actor']),mention=mention)
        if observed.get('relative_speech_report'):
            fragment['relative_speech_report'] = True
        if proof:=observed.get('introduction_witness'):
            fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
        if lines:=observed.get('attached_report_blocks'):
            fragment['native_continuation_blocks'] = lines
            fragment['wrapped_reporting_attachment'] = True
        if observed.get('kinship_report'):
            fragment['kinship_report'] = True
        for part in observed['reporting_parts']:
            spans.setdefault(part['block'],[]).append({
                'start':part['start'],'end':part['end'],'speaker':'narrator','basis':'reporting_clause',
                'reported_turns':[turn]})
        mentions.append({**mention,'entity':identifier})
        if claim:=observed.get('scoped_self_name'):
            fragment['identity_evidence'] = {'kind':'spoken_self_name','source':claim['source']}
            mentions.append({**claim['source'],'entity':identifier})

    def remove_owned_span(fragment, observed=None):
        turn = fragment['id']
        for block in {part['block'] for part in fragment['parts']}:
            spans[block] = [span for span in spans[block] if span.get('turn')!=turn]
        if observed:
            for block in {part['block'] for part in observed['reporting_parts']}:
                spans[block] = [span for span in spans[block] if turn not in span.get('reported_turns',())]
            if mention:=fragment.get('mention'):
                former = {**mention,'entity':fragment['speaker']}
                mentions[:] = [row for row in mentions if row!=former]

    deferred_viewpoints = {}
    deferred_exclaims = {}
    self_named = {}
    new_names = set()
    replaced_roles = set()
    for turn,(label,observed,evidence) in introductions.items():
        name = (label.casefold(),None)
        if identifier := bindings.get(name):
            self_named[turn] = identifier,observed,evidence
            original = bindings.get((observed['actor'].casefold(),observed['scene']))
            if original and original!=identifier:
                replaced_roles.add(original)
            if name not in known_names and identifier not in initial_roles:
                new_names.add(identifier)
                roles[identifier]['discovery'] = 'spoken_self_name'
    for turn,observed in reports.items():
        if turn in self_named or turn in local_families or turn in ordered_references:
            continue
        folded = observed['actor'].casefold()
        identifier = (scoped_speakers.get(turn) or scoped_alias_roles.get((folded,observed['scene']))
                      or bindings.get((folded,None))
                      or bindings.get((folded,observed.get('portrayal_scope',observed['scene']))))
        if identifier not in initial_roles and (claim:=observed.get('kinship_name')):
            identifier = bindings.get((claim['label'].casefold(),None),identifier)
        if identifier is not None:
            if observed['verb']=='exclaimed':
                deferred_exclaims[turn] = identifier
            else:
                attribute(turns[turn],identifier,observed['basis'],observed)
        elif folded=='i' and (viewpoint := viewpoint_roles.get(frames_by_scene[observed['scene']])):
            if 'reveal' in viewpoint or observed['verb']=='exclaimed':
                deferred_viewpoints[turn] = viewpoint['speaker']
            else:
                attribute(turns[turn],viewpoint['speaker'],'first_person_viewpoint',observed)
                turns[turn]['viewpoint'] = frames_by_scene[observed['scene']]
    # A name inferred for the narrator can settle a printed first-person tag.
    # Preserve the independent evidence used to resolve neighboring dialogue.
    introduced = {role for role in deferred_viewpoints.values() if roles[role].get('discovery')=='narrator_identity'
                  and role not in initial_roles and roles[role]['label'].casefold() not in prior_names}
    new_report_roles = {bindings[name] for name in deferred_exclaim_names if name in bindings}-initial_roles.keys()
    bounded_service_roles = {bindings.get(reported_name(row)) for row in reports.values()
                             if row.get('bounded_service_speaker') or row.get('bounded_source_speaker')}
    if identity_revision>=434:
        bounded_service_roles.update(scoped_speakers[row['turn']] for row in reports.values()
                                     if row.get('audience_voice') and row['turn'] in scoped_speakers)
    context_roles = {role:value for role,value in roles.items()
                     if role not in introduced|new_names|new_report_roles|bounded_service_roles
                     and value.get('discovery')!='narrated_family_member'}
    context_descriptions = {role:value for role,value in roles.items() if role not in bounded_service_roles}
    antecedents = set()
    narrated_subjects = {}
    source_blocks = {block.id:block for block in document.blocks} if identity_revision>=63 else None
    for scene in scenes:
        frame,text,context,locations = scene
        if ordered_references:
            for fragment,owner,evidence in ordered_reporting_subjects(
                    text,context,locations,roles,reports,ordered_references):
                turn = fragment['id']
                if turn in self_named or turn in local_families:
                    continue
                observed = reports[turn]
                attribute(fragment,owner,'cast_exchange',observed)
                observed['ordered_subject'] = True
                antecedents.add(turn)
                fragment['attribution_witness'] = {'kind':'exchange','parts':[
                    *evidence,*({**part,'visible_sha256':digest(visible_source(source_blocks[part['block']])[
                        part['start']:part['end']].encode())}
                        for part in (*fragment['parts'],*observed['reporting_parts']))]}
        anonymous = identity_revision>=61 and frame not in viewpoint_roles
        continuations = ()
        if source_blocks is not None and anonymous:
            continuations = {fragment['id'] for fragment,_,report in reported_continuations(
                (scene,),context_reports,source_blocks,(),semicolon_continuations=True)
                if text[report['reporting_end']-1:report['reporting_end']]==';'}
        ranked = resolve_scene(text,context,locations,context_roles,context_reports,
                               performer_context=identity_revision>=6,action_context=identity_revision>=8,
                               description_roles=context_descriptions if identity_revision>=10 else None,
                               report_modifiers=identity_revision>=11,trace_alternation=identity_revision>=17,
                               count_report_continuations=identity_revision>=27,protect_titles=identity_revision>=42,
                               anonymous_viewpoint=anonymous,corroborate_anonymous=identity_revision>=62,
                               semicolon_continuations=identity_revision==62,anonymous_continuations=continuations)
        for turn,candidates in ranked.items():
            if turn in deferred_viewpoints or turn in self_named or turn in deferred_exclaims or turn in local_families:
                continue
            fragment = turns[turn]
            fragment['candidates'] = candidates
            best = candidates[0]
            if best['score'] >= policy()['minimum_score']:
                observed = reports.get(turn)
                if observed is None:
                    continuation = next((e['turn'] for e in best['evidence'] if e['kind']=='continued_after_report'),None)
                    observed = reports.get(continuation)
                exchange = any(e['kind']=='continued_after_description'
                               or e['kind']=='continued_after_report' and 'source' in e
                               for e in best['evidence'])
                attribute(fragment,best['speaker'],'cast_exchange' if exchange else 'contextual_speaker',observed)
        if identity_revision>=22:
            visible = {block.id:visible_source(block) for block,_,_ in locations}
            subjects = narrated_reporting_subjects(
                        text,context,locations,context_roles,context_reports,block_order,
                        communicative_report=identity_revision>=32,continued_speech=identity_revision>=33,
                        neuter_context=identity_revision>=50,neuter_reactions=identity_revision>=51,
                        neuter_self_actions=identity_revision>=57,reflected_subject=identity_revision>=137,
                        observed_reactions=identity_revision>=138,named_laughter=identity_revision>=160,
                        attached_reactions=identity_revision>=329)
            if identity_revision>=30:
                subjects = chain(subjects,interrupted_reporting_subjects(
                    text,context,locations,context_roles,context_reports))
            if identity_revision>=34:
                subjects = chain(subjects,acknowledged_replies(
                    text,context,locations,context_roles,context_reports,block_order))
            if identity_revision>=57:
                subjects = chain(subjects,acknowledged_neuter_replies(
                    text,context,locations,context_roles,context_reports,block_order))
            if identity_revision>=66:
                subjects = chain(subjects,resumed_report_subjects(
                    text,context,locations,context_roles,context_reports,block_order))
            if identity_revision>=82:
                subjects = chain(subjects,acknowledged_parent_reports(
                    text,context,locations,roles,context_reports,ambiguous_names))
            if identity_revision>=108:
                subjects = chain(identified_reply_subjects(text,context,locations,context_roles,context_reports,block_order),
                                 subjects)
            for fragment,owner,evidence in subjects:
                turn = fragment['id']
                observed = context_reports[turn]
                if fragment['speaker']:
                    remove_owned_span(fragment,observed)
                attribute(fragment,owner,'cast_exchange',observed)
                antecedents.add(turn)
                if identity_revision>=35:
                    narrated_subjects[turn] = owner
                fragment['attribution_witness'] = {'kind':'exchange','parts':[
                    *evidence,*({**part,'visible_sha256':digest(visible[part['block']][
                        part['start']:part['end']].encode())}
                        for part in (*fragment['parts'],*observed['reporting_parts']))]}
    for turn,identifier in deferred_viewpoints.items():
        observed = reports[turn]
        attribute(turns[turn],identifier,'first_person_viewpoint',observed)
        turns[turn]['viewpoint'] = frames_by_scene[observed['scene']]
    for turn,identifier in deferred_exclaims.items():
        observed = reports[turn]
        attribute(turns[turn],identifier,observed['basis'],observed)
    for turn,(identifier,observed,evidence) in self_named.items():
        attribute(turns[turn],identifier,'self_introduction',observed)
        turns[turn]['identity_evidence'] = evidence
        mentions.append({**evidence['source'],'entity':identifier})
    redirected = {}
    receipt_aliases = set()
    identified_visitors = {}
    companion_outcries = []
    if identity_revision>=4:
        from .dialogue_titles import reconcile_titles

        fixed = (set(initial_roles)|replaced_roles|{row['speaker'] for row in viewpoint_roles.values()}
                 |{row['role'] for row in approved if 'role' in row})
        saved_merges = set()
        if identity_revision>=273:
            saved_merges = set(saved_merge_roles)
            fixed.update(saved_merges)
        # A newly discovered title can add an alias to a reviewed speaker's existing role.
        title_roles = fixed.union(reviewed_roles) if identity_revision>=320 else fixed
        titled,redirected,local_titles = reconcile_titles(scenes,reports,bindings,roles,title_roles,distinct=distinct,
                                             origin_roles=origin_roles,bracketed_names=identity_revision>=104,
                                             elder_title=identity_revision>=203,source_stops=recording_boundaries)
        approved.extend(titled)
        for report,owner,evidence in local_titles:
            fragment = turns[report['turn']]
            old = fragment['speaker']
            owner = redirected.get(owner,(owner,None))[0]
            bare = roles.get(old,{}).get('label','').casefold()
            if old==owner or old in fixed or old and bare!=report['actor'].casefold():
                continue
            if old:
                remove_owned_span(fragment,report)
                replaced_roles.add(old)
            attribute(fragment,owner,'verified_cast_report',report)
            fragment.pop('candidates',None)
            witnesses = [
                {'block':row['block'],'start':row['start'],'end':row['end'],'visible_sha256':row['sha256']}
                for row in evidence]
            witnesses.extend({**part,'visible_sha256':digest(visible_source(source_blocks[part['block']])[
                part['start']:part['end']].encode())} for part in (*report['reporting_parts'],*fragment['parts']))
            fragment['attribution_witness'] = {'kind':'exchange','parts':witnesses}
        if source_aliases:
            from .character_review import merge_alias

            for (short,long),(evidence,basis) in source_aliases.items():
                preferred,alternate = ((long,short) if basis in ('addressed_full_name','self_identified_full_name',
                                                                  'introduced_full_name','guest_identified_host')
                                       else (short,long))
                original_roles = (bindings[preferred,None],bindings[alternate,None])
                if not saved_merges.isdisjoint(original_roles):
                    continue
                if link:=merge_alias(bindings,roles,fixed,preferred,alternate,evidence,
                                     basis=basis,redirected=redirected,distinct=distinct):
                    approved.append(link)
                    if basis in ('self_identified_full_name','guest_identified_host','narrated_scouting_partner',
                                 'witnessed_surname_reply'):
                        receipt_aliases.update(role for role in original_roles if role!=link['role'])
        if contractions:
            from .character_review import merge_alias

            for (short,titled),(printed,evidence) in contractions.items():
                if link:=merge_alias(bindings,roles,fixed,short,titled,evidence,
                                     basis='narrated_title_contraction',redirected=redirected,distinct=distinct):
                    role = link['role']
                    if printed not in roles[role]['aliases']:
                        roles[role]['aliases'].append(printed)
                    bindings[normalize_name(printed),None] = role
                    link['forms'].append(printed)
                    approved.append(link)
        if identity_revision>=72:
            from .character_review import merge_alias, narrated_name_signs

            for last,first,full_name,evidence in list(narrated_name_signs(scenes,identity_reports,bindings)):
                if link:=merge_alias(bindings,roles,fixed,last,first,evidence,basis='narrated_name_sign',
                                     redirected=redirected,distinct=distinct):
                    owner = link['role']
                    if full_name not in roles[owner]['aliases']:
                        roles[owner]['aliases'].append(full_name)
                    bindings[normalize_name(full_name),None] = owner
                    link['forms'].append(full_name)
                    approved.append(link)
        if identity_revision>=37:
            from .character_review import merge_alias, witnessed_kinship_names

            for label,relative,scope,evidence in witnessed_kinship_names(identity_reports,bindings):
                if link:=merge_alias(bindings,roles,fixed,label,relative,evidence,
                                     basis='kinship_apposition',redirected=redirected,scope=scope,distinct=distinct):
                    approved.append(link)
        if identity_revision>=45:
            from .character_review import narrated_kinship_names

            for label,relative,scope,evidence in narrated_kinship_names(scenes,identity_reports,bindings):
                if link:=merge_alias(bindings,roles,fixed,label,relative,evidence,
                                     basis='narrated_kinship_name',redirected=redirected,scope=scope,distinct=distinct):
                    approved.append(link)
        if identity_revision>=52:
            from .character_review import merge_alias, narrated_reporting_epithets

            for name,description,scope,evidence in narrated_reporting_epithets(scenes,identity_reports,bindings):
                if bindings[description,scope] in fixed:
                    continue
                if link:=merge_alias(bindings,roles,fixed,name,description,evidence,
                                     basis='narrated_reporting_epithet',redirected=redirected,scope=scope,distinct=distinct):
                    approved.append(link)
        if identity_revision>=99:
            from .character_review import merge_alias, narrated_titled_descriptions

            for name,description,scope,evidence in narrated_titled_descriptions(scenes,identity_reports,bindings):
                if bindings[description,scope] not in fixed and (link:=merge_alias(
                        bindings,roles,fixed,name,description,evidence,basis='titled_description_exchange',
                        redirected=redirected,scope=scope,distinct=distinct)):
                    approved.append(link)
        if identity_revision>=206:
            from .character_review import addressed_epithets, merge_alias

            for name,description,scope,evidence in list(addressed_epithets(scenes,identity_reports,bindings)):
                if bindings[description,scope] not in fixed and (link:=merge_alias(
                        bindings,roles,fixed,name,description,evidence,basis='addressed_epithet',
                        redirected=redirected,scope=scope,distinct=distinct)):
                    approved.append(link)
        if identity_revision>=73:
            from .character_review import interrupted_monologues, merge_alias

            for name,label,scope,evidence,first,last in interrupted_monologues(
                    scenes,identity_reports,bindings,block_order):
                owner = bindings[name,None]
                if name!=label and bindings[label,scope]!=owner:
                    if bindings[label,scope] in fixed:
                        continue
                    link = merge_alias(bindings,roles,fixed,name,label,evidence,
                                       basis='narrated_monologue_epithet',redirected=redirected,
                                       scope=scope,distinct=distinct)
                    if not link:
                        continue
                    approved.append(link)
                for fragment in (first,last):
                    if fragment['speaker'] is not None:
                        if fragment.get('basis')!='contextual_speaker':
                            continue
                        remove_owned_span(fragment)
                    attribute(fragment,owner,'narrated_monologue_continuation')
                    fragment['attribution_witness'] = {'kind':'exchange','parts':[
                        {**{key:value for key,value in part.items() if key!='sha256'},
                         'visible_sha256':part['sha256']} for part in evidence]}
        if identity_revision>=74:
            from .character_review import (confirmed_descriptor, descriptor_glosses, merge_alias,
                                           narrated_descriptor_glosses)

            glosses = descriptor_glosses(scenes,native_wraps=identity_revision>=77,
                                         lasting_descriptions=identity_revision>=79)

            def record_descriptor(link, forms):
                if descriptor:=confirmed_descriptor(glosses[2],forms):
                    link['narrated_descriptor'] = descriptor
                approved.append(link)

            for name,description,scope,evidence in narrated_descriptor_glosses(glosses,identity_reports,bindings):
                if link:=merge_alias(bindings,roles,fixed,name,description,evidence,
                                     basis='narrated_descriptor_gloss',redirected=redirected,
                                     scope=scope,preferred_scope=scope,distinct=distinct):
                    record_descriptor({**link,'scene':scope},(name,description))
        if identity_revision>=77:
            from .dialogue_callbacks import recalled_agreements

            for earlier,later,evidence,local_proof in recalled_agreements(
                    scenes,identity_reports,bindings,roles,block_order,glosses[0],fixed,
                    exported=initial_roles if source_bound_roles else {},link_outcome=identity_revision>=78):
                retired = bindings[later.form,later.scene]
                if link:=merge_alias(bindings,roles,fixed,earlier.form,later.form,evidence,
                                     basis='recalled_agreement',redirected=redirected,
                                     scope=later.scene,preferred_scope=earlier.scene,distinct=distinct,
                                     join_scopes=True):
                    record_descriptor({**link,'scenes':[earlier.scene,later.scene]},(earlier.form,later.form))
                    replaced = {retired}
                    local_role = bindings.get((earlier.form,later.scene))
                    if local_proof and local_role not in fixed:
                        local = merge_alias(
                            bindings,roles,fixed,earlier.form,earlier.form,[*evidence,*local_proof],
                            basis='restated_agreement_outcome',redirected=redirected,scope=later.scene,
                            preferred_scope=earlier.scene,distinct=distinct,join_scopes=True)
                        if local:
                            approved.append({**local,'from_role':local_role,'scene':later.scene})
                            replaced.add(local_role)
                    for turn,speaker in narrated_subjects.items():
                        if speaker in replaced:
                            narrated_subjects[turn] = link['role']
                    if earlier.assent:
                        fragment,report = earlier.assent
                        attribute(fragment,link['role'],'verified_cast_report',report)
                        fragment.pop('candidates',None)
                        fragment['attribution_witness'] = {'kind':'exchange','parts':[
                            {**{key:value for key,value in part.items() if key!='sha256'},
                             'visible_sha256':part['sha256']} for part in evidence]}
        if identity_revision>=110:
            from .dialogue_callbacks import recognized_visits

            recognized = []
            for form,arrival,earlier,later,evidence,visit in recognized_visits(
                    scenes,identity_reports,bindings,roles,work_frames,viewpoint_roles):
                if link:=merge_alias(bindings,roles,fixed,form,form,evidence,
                                     basis='recognized_visit',redirected=redirected,scope=later,
                                     preferred_scope=earlier,distinct=distinct,join_scopes=True):
                    role = roles[link['role']]
                    role['scope_scenes'] = sorted({arrival,*role['scope_scenes']})
                    approved.append({**link,'scenes':sorted({arrival,earlier,later})})
                    recognized.append((arrival,later,link['role'],visit,evidence))
        if identity_revision>=221:
            from .character_review import merge_alias
            from .dialogue_replay import repeated_memories

            for form,earlier,later,evidence,repeated in repeated_memories(
                    scenes,identity_reports,bindings,roles,block_order):
                retired = bindings[form,later]
                if link:=merge_alias(bindings,roles,fixed,form,form,evidence,
                                     basis='repeated_memory',redirected=redirected,scope=later,
                                     preferred_scope=earlier,distinct=distinct,join_scopes=True):
                    approved.append({**link,'from_role':retired,'scenes':[earlier,later]})
                    for fragment in repeated:
                        fragment['attribution_witness'] = {'kind':'exchange','parts':[
                            {**{key:value for key,value in part.items() if key!='sha256'},
                             'visible_sha256':part['sha256']} for part in evidence]}
        if identity_revision>=360:
            from .dialogue_confrontation import confrontations_continued_at_a_chapter_break

            for title,earlier,later,evidence in confrontations_continued_at_a_chapter_break(
                    document.blocks,block_scenes,identity_reports,bindings,visible_source):
                retired = bindings[title,later]
                if link:=merge_alias(bindings,roles,fixed,title,title,evidence,
                                     basis='continued_confrontation',redirected=redirected,scope=later,
                                     preferred_scope=earlier,distinct=distinct,join_scopes=True):
                    approved.append({**link,'from_role':retired,'scenes':[earlier,later]})
                    for turn,identifier in narrated_subjects.items():
                        if identifier==retired:
                            narrated_subjects[turn] = link['role']
        if identity_revision>=226:
            from .cast_sequence import SourceSequence
            from .character_review import merge_alias
            from .dialogue_continuity import visitors_traveling_to_same_place

            sequence = SourceSequence(document.blocks,block_order,block_scenes,roles,list(turns.values()),
                                      speaker=lambda fragment: redirected.get(fragment['speaker'],
                                                                              (fragment['speaker'],None))[0])
            aliases = [(*link,'repeated_named_destination') for link in visitors_traveling_to_same_place(sequence)]
            if identity_revision>=228:
                from .dialogue_companions import injury_encounters, recovered_companions

                for encounter in injury_encounters(sequence):
                    companion_outcries.append(([(encounter.outcry,encounter.speaker)],encounter.proof,
                                               {encounter.outcry['id']}))
                    aliases.extend((*link,'continued_injured_group') for link in recovered_companions(sequence,encounter))
            if identity_revision>=230:
                from .dialogue_descriptive_speakers import named_descriptive_speakers

                aliases.extend(named_descriptive_speakers(sequence, identification_panels=identity_revision>=413,
                                                        continued_threats=identity_revision>=420))
            for earlier,later,scope,proof,basis in aliases:
                if earlier in fixed or earlier not in roles or later not in roles:
                    continue
                label,canonical = roles[earlier]['label'],roles[later]['label']
                form,name = normalize_name(label),normalize_name(canonical)
                if bindings.get((form,scope))!=earlier or bindings.get((name,None))!=later:
                    continue
                evidence = [{**part,'sha256':part['visible_sha256']} for part in proof]
                if link:=merge_alias(bindings,roles,fixed,name,form,evidence,scope=scope,
                                     distinct=distinct,redirected=redirected,basis=basis):
                    roles[later]['aliases'] = [alias for alias in roles[later]['aliases'] if alias!=label]
                    receipt_aliases.add(earlier)
                    if basis=='repeated_named_destination':
                        identified_visitors[scope] = later,label
                    approved.append({**link,'from_role':earlier,'scene':scope})
        visits = []
        if identity_revision>=18:
            from .dialogue_visits import exchanges, reconcile

            guest_links,visits = reconcile(scenes,identity_reports,bindings,roles,fixed,redirected)
            approved.extend(guest_links)
        for fragment in turns.values():
            if replacement:=redirected.get(fragment['speaker']):
                fragment['speaker'] = replacement[0]
            if redirected and (candidates:=fragment.get('candidates')):
                ranked = {}
                invalidated = False
                for candidate in candidates:
                    speaker,_ = redirected.get(candidate['speaker'],(candidate['speaker'],None))
                    evidence = [fact for fact in candidate['evidence'] if not collapses_pair(fact,redirected)]
                    if len(evidence)!=len(candidate['evidence']):
                        score = sum(fact['weight'] for fact in evidence)
                        if speaker==fragment['speaker'] and score<policy()['minimum_score']:
                            invalidated = True
                        if not evidence:
                            continue
                        candidate = {**candidate,'score':score,'evidence':evidence}
                    ranked.setdefault(speaker,{**candidate,'speaker':speaker})
                fragment['candidates'] = list(ranked.values())
                if invalidated and fragment.get('basis')=='contextual_speaker':
                    fragment.update(kind='quotation',speaker=None)
                    fragment.pop('basis')
                    fragment.pop('delivery',None)
                    remove_owned_span(fragment)
        for owned in spans.values():
            for span in owned:
                if replacement:=redirected.get(span['speaker']):
                    span['speaker'],label = replacement
                    surface = turns.get(span.get('turn'),{}).get('surface_label',label)
                    if identity_revision<32 or surface.casefold() not in pronouns:
                        span['presentation_label'] = surface
        for mention in mentions:
            if replacement:=redirected.get(mention['entity']):
                mention['entity'] = replacement[0]
        if identity_revision>=111 and recognized:
            from .dialogue_exchange import witnessed_visit_speech

            by_scope = {scene[2][0]['fragment']['scene']:scene for scene in scenes}
            for arrival,later,owner,visit,evidence in recognized:
                role = redirected.get(owner,(owner,None))[0]
                recognition = turns[visit['recognition_fragment']]
                if recognition['speaker'] is None:
                    attribute(recognition,visit['viewpoint'],'verified_cast_report')
                    recognition.pop('candidates',None)
                    recognition['attribution_witness'] = {'kind':'exchange','parts':[
                        {**{key:value for key,value in part.items() if key!='sha256'},
                         'visible_sha256':part['sha256']} for part in evidence]}
                for scope,window in ((arrival,'arrival'),(later,'recognition')):
                    for fragment,speaker,report,parts in witnessed_visit_speech(
                            by_scope[scope],identity_reports,roles,role,visit['viewpoint'],visit['pronoun'],
                            visit[window],evidence,block_order,arrival=scope==arrival):
                        if fragment['speaker']==speaker:
                            continue
                        if fragment['speaker'] is not None:
                            remove_owned_span(fragment,report)
                        attribute(fragment,speaker,'verified_cast_report',report)
                        fragment.pop('candidates',None)
                        fragment['attribution_witness'] = {'kind':'exchange','parts':parts}
                        if report:
                            antecedents.add(fragment['id'])
        if visits:
            for fragment,role,observed,source in exchanges(visits,identity_reports):
                if fragment['speaker']==role:
                    continue
                if fragment['speaker'] is not None:
                    remove_owned_span(fragment,observed)
                attribute(fragment,role,'cast_exchange',observed)
                fragment['attribution_witness'] = {'kind':'exchange','parts':source}
    for observed in shared:
        if not visible_event(observed):
            continue
        block = observed['block']
        start,end = observed['start'],observed['end']
        report_start,report_end = observed['report_start'],observed['report_end']
        name_block = observed['name_block'] or block.id
        members = {}
        owned_names = []
        for label,first,last in observed['names']:
            identifier = bindings.get((label.casefold(),None))
            identifier = redirected.get(identifier,(identifier,None))[0]
            if identifier is None:
                break
            members[identifier] = {'speaker':identifier,'label':label}
            owned_names.append({'block':name_block,'start':first,'end':last,'entity':identifier})
        else:
            if len(members)<2:
                continue
            part = {'block':block.id,'start':start,'end':end}
            report = {'block':block.id,'start':report_start,'end':report_end}
            turn = observed['turn'] or source_turn_id(document.source_sha256,[part])
            fragment = turns.setdefault(turn,{
                'id':turn,'scene':observed['scene'],'parts':[part],'speaker':None,
                'kind':'reported_reply','quoted':False,'continued':False,'mixed_delimiters':False,
            })
            owned = spans.setdefault(block.id,[])
            owned[:] = [entry for entry in owned if entry.get('turn')!=turn
                        and turn not in entry.get('reported_turns',())]
            primary = next(iter(members))
            attribute(fragment,primary,'shared_reporting_clause')
            delivery = recipes.get(observed['verb'])
            shared_turn = {'id':turn,'members':list(members.values()),'edition_sha256':document.source_sha256,
                           'simultaneous':observed['simultaneous'],
                           'witness':{**report,'sha256':digest(block.source[report_start:report_end].encode())},
                           'subjects':owned_names}
            fragment.update(speakers=list(members),shared_dialogue=shared_turn,
                            delivery=delivery,reporting_parts=[report])
            owned[-1].update(shared_dialogue=shared_turn,delivery=delivery)
            owned.append({'start':report_start,'end':report_end,'speaker':'narrator',
                          'basis':'reporting_clause','reported_turns':[turn]})
            mentions.extend(owned_names)
    if identity_revision>=84:
        for _,text,context,locations in scenes:
            subjects = reported_account_subjects(text,context,locations,roles,reports,block_order)
            if identity_revision>=85:
                subjects = chain(subjects,added_report_subjects(text,context,locations,roles,reports,block_order))
            if identity_revision>=86:
                subjects = chain(subjects,directed_question_subjects(
                    text,context,locations,roles,reports,block_order))
            if identity_revision>=143:
                subjects = chain(subjects,nodded_question_followups(text,context,locations,reports,block_order))
            for fragment,owner,report,parts in subjects:
                if identity_revision>=86 and fragment['speaker'] is not None:
                    remove_owned_span(fragment,report)
                    fragment.pop('candidates',None)
                attribute(fragment,owner,'verified_cast_report',report)
                fragment['attribution_witness'] = {'kind':'exchange','parts':parts}
                if report:
                    antecedents.add(fragment['id'])
    if deferred_rejoinders:
        # Attach these explicit reports after resolving established names and
        # contextual turns, keeping their title bindings and evidence intact.
        additional_names = {}
        for observed in deferred_rejoinders.values():
            name = reported_name(observed)
            if name[0] not in pronouns and name not in bindings:
                additional_names.setdefault(name,observed['actor'])
        added,ambiguities = bind_names(additional_names,roles,document.source_sha256,
                                       replay_scoped=True,keep_printed_scopes=source_bound_roles)
        bindings.update(added)
        ambiguous_names.update(ambiguities)
        unresolved_rejoinders = set()
        for turn,observed in deferred_rejoinders.items():
            name,scope = reported_name(observed)
            fragment = turns[turn]
            if fragment.get('shared_dialogue') or fragment.get('attribution_witness'):
                continue
            if name in pronouns:
                if not fragment['speaker']:
                    reports[turn] = observed
                    if name=='i' and (viewpoint:=viewpoint_roles.get(frames_by_scene[observed['scene']])):
                        attribute(fragment,viewpoint['speaker'],'first_person_viewpoint',observed)
                        fragment['viewpoint'] = frames_by_scene[observed['scene']]
                    else:
                        unresolved_rejoinders.add(turn)
                continue
            if owner:=bindings.get((name,None)) or bindings.get((name,scope)):
                if fragment['speaker']:
                    remove_owned_span(fragment,observed)
                fragment.pop('candidates',None)
                attribute(fragment,owner,observed['basis'],observed)
                reports[turn] = observed
        if unresolved_rejoinders:
            for _,text,context,locations in scenes:
                targets = unresolved_rejoinders.intersection(row['fragment']['id'] for row in context)
                if not targets:
                    continue
                ranked = resolve_scene(text,context,locations,roles,reports,protect_titles=True,targets=targets)
                for turn,candidates in ranked.items():
                    fragment = turns[turn]
                    fragment['candidates'] = candidates
                    winner = candidates[0]
                    if (winner['score']>=policy()['minimum_score'] and any(
                            evidence['kind'] in ('local_reporting_subject','speaking_action')
                            for evidence in winner['evidence'])):
                        attribute(fragment,winner['speaker'],'contextual_speaker',reports[turn])
    for label,epithet,question,report,proof,listener,resumed in epithet_exchanges:
        specified = bindings.get((label.casefold(),None))
        owner = redirected.get(specified,(specified,None))[0]
        if (not owner or listener['speaker']==owner or 'attribution_witness' in question
                or question.get('shared_dialogue') or question['speaker'] not in (None,owner)
                and question.get('basis')!='contextual_speaker'):
            continue
        if question['speaker']:
            remove_owned_span(question,reports.get(question['id']))
        question.pop('candidates',None)
        reports[question['id']] = report
        attribute(question,owner,'verified_cast_report',report)
        witnesses = [{**part,'visible_sha256':part['sha256']} for part in proof]
        question['attribution_witness'] = {'kind':'exchange','parts':witnesses}
        antecedents.add(question['id'])
        approved.append({'kind':'alias','role':owner,'forms':[roles[owner]['label'],epithet],
                         'basis':'declared_epithet','scene':question['scene'],'evidence':[proof[0]]})
        if resumed:
            utterances,tail = resumed
            if any('attribution_witness' in fragment or fragment.get('shared_dialogue')
                   or fragment['speaker'] not in (None,owner) and fragment.get('basis')!='contextual_speaker'
                   for fragment in utterances):
                continue
            evidence = [*witnesses,*({**part,'visible_sha256':part['sha256']} for part in tail)]
            for fragment in utterances:
                if fragment['speaker']:
                    remove_owned_span(fragment)
                fragment.pop('candidates',None)
                attribute(fragment,owner,'verified_cast_report')
                fragment['attribution_witness'] = {'kind':'exchange','parts':evidence}
    if identity_revision>=14:
        blocks = {block.id:block for block in document.blocks}
        for fragment,anchor,report in reported_continuations(
            scenes,reports,blocks,antecedents,semicolon_continuations=identity_revision>=51,
            gestural_continuations=identity_revision>=53,
            native_order=block_order if identity_revision>=57 else None,
            viewpoint_asides=identity_revision>=59,
            resumed_asides=identity_revision>=66,
            action_continuations=identity_revision>=78,
            participial_continuations=identity_revision>=83,
            parenthetical_roles=roles if identity_revision>=108 else None,
            mixed_closing=identity_revision>=124,split_report=split_report,effortful_completion=identity_revision>=166,
            witnessed_restarts=identity_revision>=283,named_report_beats=identity_revision>=302,
            scene_cutoffs=identity_revision>=306,completed_delivery_beats=identity_revision>=324,
            witnessed_delivery_cutoffs=identity_revision>=335,
            coordinated_report_beats=identity_revision>=442,
        ):
            attribute(fragment,anchor['speaker'],anchor['basis'],report)
            if report.get('titled_epithet'):
                from .pdf_layout import adjacent_native_lines

                ids = list(dict.fromkeys(p['block'] for p in (
                    *anchor['parts'],*report['reporting_parts'],*fragment['parts'])))
                if len(ids)>1 and all(block_order[b]==block_order[a]+1
                                      and adjacent_native_lines(blocks[a],blocks[b]) for a,b in pairwise(ids)):
                    fragment['native_continuation_blocks'] = ids
                    fragment['wrapped_titled_report'] = True
            if 'viewpoint' in anchor:
                fragment['viewpoint'] = anchor['viewpoint']
            if proof:=report.get('continuation_witness'):
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
            if anchor['id'] in antecedents:
                fragment['attribution_witness'] = {'kind':'exchange','parts':[
                    *anchor['attribution_witness']['parts'],*(
                        {**part,'visible_sha256':digest(visible_source(blocks[part['block']])[
                            part['start']:part['end']].encode())} for part in fragment['parts'])]}
    if identity_revision>=72:
        for fragment,previous,anchor,aside in narrated_speaker_continuations(scenes,reports,bindings,blocks):
            attribute(fragment,previous['speaker'],'narrated_speaker_continuation')
            parts = [*anchor['parts'],*previous['parts'],*fragment['parts']]
            if report:=reports.get(anchor['id']):
                parts.extend(report['reporting_parts'])
            unique = {(part['block'],part['start'],part['end']):part for part in parts}
            witnesses = []
            for (block,start,end),part in unique.items():
                visible = visible_source(blocks[block])[start:end]
                witnesses.append({**part,'visible_sha256':digest(visible.encode())})
            witnesses.append({**aside,'visible_sha256':aside['sha256']})
            fragment['attribution_witness'] = {'kind':'exchange','parts':witnesses}
    if identity_revision>=15:
        separate_reporting_manner(turns,roles,spans,mentions,bindings,blocks,
                                  set(initial_roles)|replaced_roles,document.source_sha256,
                                  household_roles=identity_revision>=49,known_forms=identity_revision>=51,
                                  manner_phrases=identity_revision>=90,plain_manner=identity_revision>=201)
    if identity_revision>=75:
        from .dialogue_exchange import bodily_replies, echoed_neuter_exchanges

        basis = 'verified_cast_report' if identity_revision>=76 else 'cast_exchange'
        exchanges = echoed_neuter_exchanges(scenes,reports,block_order)
        if identity_revision>=80:
            exchanges = chain(exchanges,bodily_replies(scenes,reports,roles,block_order))
        for exchange,evidence in exchanges:
            for quote,owner in exchange:
                fragment = quote['fragment']
                report = reports.get(fragment['id'])
                if fragment['speaker'] is not None:
                    remove_owned_span(fragment,report)
                attribute(fragment,owner,basis,report)
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':evidence}
    if identity_revision>=91:
        for first,second,report,tail,proof in repeated_pronoun_reports(
                scenes,reports,blocks,roles,block_order if identity_revision>=92 else None):
            attribute(second,first['speaker'],'verified_cast_report',report)
            second['reporting_parts'] = report['reporting_parts']
            second['repeated_report_anchor'] = first.get('repeated_report_anchor',first['id'])
            second['attribution_witness'] = {'kind':'exchange','parts':proof}
            if len(proof)>1:
                second['native_continuation_blocks'] = [part['block'] for part in proof]
            for part in tail:
                spans.setdefault(part['block'],[]).append({
                    'start':part['start'],'end':part['end'],'speaker':'narrator','basis':'reporting_clause',
                    'reported_turns':[first['id']]})
    if identity_revision>=93:
        from .dialogue_actions import continuations, reaction_continuations

        linked_asides = continuations(scenes,reports,roles,block_order,parenthetical_notes=identity_revision>=108)
        if identity_revision>=153:
            linked_asides = chain(linked_asides,reaction_continuations(scenes,reports,roles,block_order))
        for first,second,aside,proof in linked_asides:
            if second['speaker'] is None:
                attribute(second,first['speaker'],'verified_cast_report')
                second.pop('candidates',None)
            anchor = first.get('aside_anchor',first['id'])
            if 'attribution_witness' not in second:
                mention = turns[anchor]['mention']
                visible = visible_source(blocks[mention['block']])[mention['start']:mention['end']]
                second['attribution_witness'] = {'kind':'exchange','parts':[
                    {**mention,'visible_sha256':digest(visible.encode())},
                    *({'block':part['block'],'start':part['start'],'end':part['end'],
                                'visible_sha256':part['sha256']} for part in proof)]}
            second['aside_anchor'] = anchor
            if len(proof)>1:
                second['native_continuation_blocks'] = [part['block'] for part in proof]
            for part in aside:
                spans.setdefault(part['block'],[]).append({
                    'start':part['start'],'end':part['end'],'speaker':'narrator','basis':'narrated_action',
                    'reported_turns':[first['id']]})
    if identity_revision>=95:
        from .dialogue_actions import dashed_continuations

        for first,second,speaker,label,aside,proof,extra in dashed_continuations(
                scenes,reports,roles,block_order):
            if speaker is None:
                name = (label.casefold(),None)
                named,_ = bind_names({name:label},roles,document.source_sha256)
                if not (speaker:=named.get(name)):
                    continue
            evidence = {'kind':'exchange','parts':[
                {'block':part['block'],'start':part['start'],'end':part['end'],
                 'visible_sha256':part['sha256']} for part in (*proof,*extra)]}
            for fragment in (first,second):
                if fragment['speaker'] is None:
                    attribute(fragment,speaker,'verified_cast_report')
                    fragment.pop('candidates',None)
                    fragment['attribution_witness'] = evidence
            second['aside_anchor'] = first['id']
            if len(proof)>1:
                second['native_continuation_blocks'] = [part['block'] for part in proof]
            for part in aside:
                spans.setdefault(part['block'],[]).append({
                    'start':part['start'],'end':part['end'],'speaker':'narrator','basis':'narrated_action',
                    'reported_turns':[first['id']]})
    if identity_revision>=106:
        from .dialogue_interjections import completed_phrases

        for lead,reply,pickup,evidence in completed_phrases(scenes,reports,block_order):
            if pickup['speaker'] is None:
                attribute(pickup,lead['speaker'],'verified_cast_report')
                pickup.pop('candidates',None)
                pickup['attribution_witness'] = {'kind':'exchange','parts':evidence}
            pickup['phrase_completion'] = {'lead':lead['id'],'contribution':reply['id']}
    if identity_revision>=114:
        from .dialogue_exchange import answers_with_witnesses

        for _,text,context,locations in scenes:
            for fragment,owner,report,proof in answers_with_witnesses(
                    text,context,locations,reports,roles,block_order,repeated_questions=identity_revision>=118,
                    reported_reactions=identity_revision>=119,reciprocal_addresses=identity_revision>=121,
                    reported_exchanges=identity_revision>=122,returning_exchanges=identity_revision>=123,
                    displayed_questions=identity_revision>=134,silent_resumptions=identity_revision>=135,
                    group_questions=identity_revision>=139):
                attribute(fragment,owner,'verified_cast_report',report)
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=116:
        from .dialogue_exchange import exchange_witnesses

        for _,text,context,locations in scenes:
            offsets = [start for _,start,_ in locations]
            for first,current in pairwise(context):
                prior,fragment = first['fragment'],current['fragment']
                if (fragment['speaker'] is not None or not fragment['continued']
                        or not fragment['mixed_delimiters'] or fragment.get('narrative_use')
                        or prior.get('basis')!='explicit_reporting_clause' or prior['speaker'] is None
                        or prior['parts'][-1]['block']!=fragment['parts'][0]['block']
                        or not REPORTED_QUOTE_RESUMPTION.fullmatch(text,first['end']-1,current['start'])):
                    continue
                proof = exchange_witnesses(text,locations,offsets,block_order,first['start'],current['start']+1)
                if proof:
                    attribute(fragment,prior['speaker'],'verified_cast_report')
                    fragment.pop('candidates',None)
                    fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=161:
        from .dialogue_actions import voiced_reaction_pairs

        for first,second,speaker,proof in voiced_reaction_pairs(scenes,reports,roles):
            for fragment in (first,second):
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':[proof]}
    if identity_revision>=162:
        from .dialogue_actions import isolated_outcries

        for fragment,speaker,proof in isolated_outcries(scenes,reports,roles,block_order):
            attribute(fragment,speaker,'verified_cast_report')
            fragment.pop('candidates',None)
            fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=164:
        from .dialogue_anonymous import continuing_descriptions

        def attributed_name(fragment):
            if fragment.get('basis') in ('explicit_reporting_clause','verified_cast_report','cast_exchange'):
                return fragment['speaker']

        for fragment,speaker,proof in continuing_descriptions(
                list(turns.values()),roles,document.blocks,block_order,attributed_name,fixed=initial_roles):
            report = reports[fragment['id']]
            remove_owned_span(fragment,report)
            attribute(fragment,speaker,'verified_cast_report',report)
            fragment.pop('candidates',None)
            fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=165:
        from .dialogue_actions import possessive_reaction_followups
        from .dialogue_anonymous import admitted_voice_exchanges, introduced_voice_exchanges
        from .dialogue_identity import in_scene, scene_scope

        for fragment,speaker,proof in possessive_reaction_followups(
                list(turns.values()),roles,document.blocks,block_order,attributed_name):
            if fragment['id'] not in reports:
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
        voice_introductions = (((first,second),second,label,source,proof) for first,second,label,source,proof
                         in introduced_voice_exchanges(scenes,reports,block_order))
        if identity_revision>=215:
            voice_introductions = chain(voice_introductions,admitted_voice_exchanges(scenes,reports,roles,block_order))
        for spoken,introduction,label,source,proof in voice_introductions:
            scene = introduction['scene']
            form = normalize_name(label)
            owners = {identifier for identifier,role in roles.items()
                      if identifier!='narrator' and in_scene(scene_scope(role),scene)
                      and any(normalize_name(name)==form for name in (role['label'],*role.get('aliases',())))}
            if introduction['speaker'] is not None and introduction['speaker'] not in owners:
                continue
            if not owners:
                added,_ = bind_names({(label.casefold(),None):label},roles,document.source_sha256)
                if speaker:=added.get((label.casefold(),None)):
                    roles[speaker]['discovery'] = 'spoken_self_name'
                    owners.add(speaker)
            if len(owners)!=1:
                continue
            speaker, = owners
            if any(speaker in fragment.get('excluded_speakers',()) or fragment['speaker'] not in (None,speaker)
                   for fragment in spoken):
                continue
            for fragment in spoken:
                if fragment['speaker'] is None:
                    attribute(fragment,speaker,'verified_cast_report')
                    fragment.pop('candidates',None)
                    fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
            introduction['identity_evidence'] = {'kind':'spoken_self_name','source':source}
            mentions.append({**source,'entity':speaker})
    if identity_revision>=166:
        from .dialogue_exchange import companion_identity_questions, reciprocal_gaze_replies

        exchanges = chain(reciprocal_gaze_replies(scenes,reports,roles,block_order),
                          companion_identity_questions(scenes,reports,roles,block_order))
        for fragment,speaker,proof in exchanges:
            if speaker not in fragment.get('excluded_speakers',()):
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=167:
        from .dialogue_exchange import (continued_conversation_after_puzzlement, questions_repeated_after_silence,
                                        reaffirmed_direction_warnings)

        for fragment,speaker,report,proof in questions_repeated_after_silence(scenes,reports,roles,block_order):
            if speaker in fragment.get('excluded_speakers',()):
                continue
            if fragment['speaker'] is None:
                attribute(fragment,speaker,'verified_cast_report',report)
                fragment.pop('candidates',None)
            fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
        exchanges = chain(continued_conversation_after_puzzlement(scenes,reports,roles,block_order),
                          reaffirmed_direction_warnings(scenes,reports,roles,block_order))
        for fragment,speaker,proof in exchanges:
            if speaker not in fragment.get('excluded_speakers',()):
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=168:
        from .dialogue_exchange import followed_guidance

        for fragment,speaker,proof in followed_guidance(scenes,reports,roles,block_order):
            if speaker not in fragment.get('excluded_speakers',()):
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=169:
        from .dialogue_exchange import accepted_offers

        for fragments,speaker,proof in accepted_offers(list(turns.values()),roles,document.blocks,block_order,attributed_name):
            for fragment in fragments:
                if fragment['id'] not in reports and speaker not in fragment.get('excluded_speakers',()):
                    attribute(fragment,speaker,'verified_cast_report')
                    fragment.pop('candidates',None)
                    fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=171:
        from .dialogue_actions import demonstrated_continuations

        for pair,speaker,proof in demonstrated_continuations(
                list(turns.values()),roles,document.blocks,block_order,attributed_name):
            for fragment in pair:
                if attributed_name(fragment) is None:
                    attribute(fragment,speaker,'verified_cast_report')
                    fragment.pop('candidates',None)
                    fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=172:
        from .dialogue_exchange import contrasted_ability_replies

        for fragment,speaker,proof in contrasted_ability_replies(
                list(turns.values()),roles,document.blocks,block_order,attributed_name):
            if attributed_name(fragment) is None and fragment['id'] not in reports:
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=173:
        from .dialogue_explanations import (witnessed_action_exchange, witnessed_conditions,
                                            witnessed_explanations, witnessed_named_resumption, witnessed_renewed_offer,
                                            witnessed_rephrased_request, witnessed_repeated_instruction,
                                            witnessed_question_after_display, witnessed_display_amount,
                                            witnessed_exchange_after_exit, witnessed_altered_form_dialogue,
                                            witnessed_recalled_outcome, witnessed_search_realization, witnessed_guided_descent,
                                            witnessed_rescue_warning, witnessed_fainting_dialogue,
                                            witnessed_recovery_exchange, witnessed_prompted_repetition,
                                            witnessed_perception_exchange, witnessed_difficulty_question,
                                            witnessed_difficulty_followup, witnessed_clarified_expectation,
                                            witnessed_considered_reply, witnessed_echoed_term_questions,
                                            witnessed_capability_exchange, witnessed_membership_request,
                                            witnessed_object_instruction, witnessed_negotiation_dialogue,
                                            witnessed_commissioned_report_resumption, witnessed_named_report_after_pause)

        recoveries = (witnessed_explanations,)
        if identity_revision>=174:
            recoveries += (witnessed_conditions,)
        if identity_revision>=175:
            recoveries += (witnessed_action_exchange,witnessed_named_resumption)
        if identity_revision>=176:
            recoveries += (witnessed_renewed_offer,)
        if identity_revision>=177:
            recoveries += (witnessed_rephrased_request,)
        if identity_revision>=178:
            recoveries += (witnessed_repeated_instruction,witnessed_question_after_display)
        if identity_revision>=179:
            recoveries += (witnessed_display_amount,)
        if identity_revision>=180:
            recoveries += (witnessed_exchange_after_exit,)
        if identity_revision>=181:
            recoveries += (witnessed_altered_form_dialogue,)
        if identity_revision>=182:
            recoveries += (witnessed_recalled_outcome,)
        if identity_revision>=183:
            recoveries += (witnessed_search_realization,)
        if identity_revision>=184:
            recoveries += (witnessed_guided_descent,)
        if identity_revision>=185:
            recoveries += (witnessed_rescue_warning,)
        if identity_revision>=186:
            recoveries += (witnessed_fainting_dialogue,)
        if identity_revision>=187:
            recoveries += (witnessed_recovery_exchange,)
        if identity_revision>=188:
            recoveries += (witnessed_prompted_repetition,)
        if identity_revision>=189:
            recoveries += (witnessed_perception_exchange,)
        if identity_revision>=190:
            recoveries += (witnessed_difficulty_question,)
        if identity_revision>=191:
            recoveries += (witnessed_difficulty_followup,witnessed_clarified_expectation)
        if identity_revision>=192:
            recoveries += (witnessed_considered_reply,witnessed_echoed_term_questions)
        if identity_revision>=193:
            recoveries += (witnessed_capability_exchange,witnessed_membership_request)
        if identity_revision>=194:
            recoveries += (witnessed_object_instruction,)
        if identity_revision>=197:
            recoveries += (witnessed_negotiation_dialogue,)
        if identity_revision>=214:
            recoveries += (witnessed_commissioned_report_resumption,witnessed_named_report_after_pause)
        for recover in recoveries:
            allow_pronoun_tags = recover in (witnessed_action_exchange,witnessed_named_resumption,
                                             witnessed_renewed_offer,witnessed_rephrased_request,
                                             witnessed_repeated_instruction,witnessed_question_after_display,
                                             witnessed_exchange_after_exit,witnessed_altered_form_dialogue,
                                             witnessed_search_realization,witnessed_guided_descent,witnessed_rescue_warning,
                                             witnessed_fainting_dialogue,witnessed_perception_exchange,
                                             witnessed_difficulty_followup,witnessed_clarified_expectation,witnessed_capability_exchange,
                                             witnessed_object_instruction, witnessed_negotiation_dialogue,
                                             witnessed_named_report_after_pause)
            for assignments,proof in recover(list(turns.values()),roles,document.blocks,block_order,attributed_name):
                observations = [reports.get(q['id']) for q,_ in assignments]
                pronouns = ('he','she','it') if recover is witnessed_altered_form_dialogue else ('he','she')
                if all(not row or allow_pronoun_tags and row['actor'].casefold() in pronouns for row in observations):
                    for (fragment,speaker),observed in zip(assignments,observations,strict=True):
                        attribute(fragment,speaker,'verified_cast_report',observed)
                        fragment.pop('candidates',None)
                        fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=216:
        from .cast_analysis import combined_source_proof
        from .dialogue_callbacks import recorded_quote_links, uncredited_recorded_reply_owner

        recording_source = None

        for origin,playback,original,proof in recorded_quote_links(
                list(turns.values()),document.blocks,block_order,block_scenes):
            speaker = attributed_name(origin)
            origin_evidence = origin.get('attribution_witness', {}).get('parts', ())
            if not speaker and identity_revision>=420 and playback['speaker'] is None:
                if recording_source is None:
                    from .cast_sequence import SourceSequence

                    recording_source = SourceSequence(document.blocks, block_order, block_scenes, roles,
                                                      list(turns.values()))
                if named := uncredited_recorded_reply_owner(origin, recording_source):
                    speaker, origin_evidence = named
            if (speaker and playback['speaker'] is None and playback['id'] not in reports
                    and speaker not in playback.get('excluded_speakers',())):
                attribute(playback,speaker,'verified_cast_report')
                playback.pop('candidates',None)
                playback['attribution_witness'] = combined_source_proof(
                    block_order,origin_evidence,(original,),proof)
    if identity_revision>=217:
        from .dialogue_exchange import elaboration_questions

        for fragment,speaker,_,proof in elaboration_questions(
                list(turns.values()),document.blocks,block_order,attributed_name):
            if fragment['id'] not in reports and speaker not in fragment.get('excluded_speakers',()):
                if fragment['speaker'] is not None:
                    remove_owned_span(fragment)
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=218:
        from .dialogue_exchange import questions_after_addressed_interruption

        for assignments,_,proof in questions_after_addressed_interruption(
                list(turns.values()),roles,document.blocks,block_order,attributed_name):
            if any(q['speaker'] not in (None,owner) or q['id'] in reports
                   or owner in q.get('excluded_speakers',()) for q,owner in assignments):
                continue
            for fragment,speaker in assignments:
                if fragment['speaker'] is None or fragment.get('basis')=='contextual_speaker':
                    if fragment['speaker'] is not None:
                        remove_owned_span(fragment)
                    attribute(fragment,speaker,'verified_cast_report')
                    fragment.pop('candidates',None)
                    fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=221:
        from .dialogue_replay import retold_start_signals

        for fragment,speaker,proof in retold_start_signals(
                list(turns.values()),document.blocks,block_order,block_scenes,roles):
            if (fragment['id'] in reports or fragment.get('basis') not in (None,'contextual_speaker')
                    or speaker in fragment.get('excluded_speakers',())):
                continue
            if fragment['speaker'] is not None:
                remove_owned_span(fragment)
            attribute(fragment,speaker,'verified_cast_report')
            fragment.pop('candidates',None)
            fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    if identity_revision>=222:
        from .dialogue_interjections import self_interrupted_questions

        for fragments,speaker,proof in self_interrupted_questions(
                list(turns.values()),roles,document.blocks,block_order,block_scenes):
            if any(fragment['id'] in reports or fragment.get('basis') not in (None,'contextual_speaker')
                   for fragment in fragments):
                continue
            for fragment in fragments:
                if fragment['speaker'] is not None:
                    remove_owned_span(fragment)
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    reassigned_titles = set()
    if identity_revision>=223:
        from .dialogue_handoffs import named_source_handoffs

        indefinite_descriptions = {identifier for _,_,ids in companion_outcries for identifier in ids}
        parent_fragments = set()
        # Exact local title evidence also applies to retained production roles.
        recognized_title_fragments = set()

        def supports_handoff(fragment, speaker, replaceable):
            current = fragment['speaker']
            if (speaker in fragment.get('excluded_speakers',()) or fragment.get('narrative_use')
                    or fragment.get('spoken_form') or fragment.get('shared_dialogue')):
                return False
            if current in (None,speaker):
                return True
            if fragment.get('basis')=='contextual_speaker' and not fragment.get('attribution_witness'):
                return True
            role = roles[current]
            prefixes = ('the ','a ','an ') if fragment['id'] in indefinite_descriptions else ('the ',)
            return (fragment['id'] in replaceable
                    and (current not in initial_roles or identity_revision>=444
                         and fragment['id'] in recognized_title_fragments)
                    and (fragment['id'] in parent_fragments or (
                        role.get('scope_scene')==fragment['scene'] and role['label'].casefold().startswith(prefixes))))

        handoffs = named_source_handoffs(
                list(turns.values()),roles,document.blocks,block_order,block_scenes,
                outbursts=identity_revision>=224,facial_beats=identity_revision>=225,
                clarified_turns=identity_revision>=226,identified_visitors=identified_visitors,
                reaction_reassurances=identity_revision>=231,witnessed_gesture_replies=identity_revision>=304)
        if identity_revision>=226:
            from .dialogue_continuity import source_continuity

            handoffs = chain(handoffs,source_continuity(list(turns.values()),roles,document.blocks,
                                                       block_order,block_scenes,identified_visitors))
        title_fragments = set()
        if identity_revision>=227:
            from .cast_sequence import SourceSequence
            from .dialogue_continuity import recognized_title_speakers

            sequence = SourceSequence(document.blocks,block_order,block_scenes,roles,list(turns.values()))
            title_handoffs = list(recognized_title_speakers(sequence))
            recognized_title_fragments.update(identifier for _,_,identifiers in title_handoffs for identifier in identifiers)
            title_fragments.update(recognized_title_fragments)
            handoffs = chain(handoffs,title_handoffs,companion_outcries)
        if identity_revision>=299:
            from .dialogue_continuity import credited_speaker_handoffs

            credits = list(credited_speaker_handoffs(sequence,reports,continuations=identity_revision>=300))
            title_fragments.update(identifier for _,_,identifiers in credits for identifier in identifiers)
            handoffs = chain(credits,handoffs)
        if identity_revision>=303:
            from .dialogue_continuity import profiled_self_introductions

            handoffs = chain(profiled_self_introductions(sequence,reports),handoffs)
        if identity_revision>=306:
            from .dialogue_continuity import reporter_monologues,witnessed_pronoun_restarts

            handoffs = chain(witnessed_pronoun_restarts(sequence),reporter_monologues(sequence,reports),handoffs)
        if identity_revision>=229:
            from .dialogue_continuity import remembered_parent_speakers

            parent_handoffs = list(remembered_parent_speakers(sequence))
            parent_fragments.update(identifier for _,_,identifiers in parent_handoffs for identifier in identifiers)
            handoffs = chain(handoffs,parent_handoffs)
        if identity_revision>=233:
            from .dialogue_reactions import source_reactions

            handoffs = chain(handoffs,source_reactions(sequence,exact_named_reveals=identity_revision>=441))
        if identity_revision>=234:
            from .dialogue_witnessed_turns import witnessed_turns

            handoffs = chain(handoffs,witnessed_turns(sequence,identity_revision=identity_revision))
        if identity_revision>=235:
            from .dialogue_identified_exchanges import identified_exchanges

            handoffs = chain(handoffs,identified_exchanges(sequence))
        if identity_revision>=271:
            from .dialogue_identified_exchanges import companion_reaction_turns

            handoffs = chain(handoffs,companion_reaction_turns(sequence))
        if identity_revision>=273:
            from .dialogue_reactions import named_reconsiderations

            handoffs = chain(handoffs,named_reconsiderations(sequence))
        if identity_revision>=277:
            from .dialogue_addressed import addressed_conversation_turns

            handoffs = chain(handoffs,addressed_conversation_turns(sequence))
        if identity_revision>=284:
            from .dialogue_explanations import witnessed_local_reporting_subjects

            handoffs = chain(handoffs,witnessed_local_reporting_subjects(sequence,reports))
        if identity_revision>=310:
            from .dialogue_explanations import witnessed_vocal_actions

            handoffs = chain(witnessed_vocal_actions(sequence,reports),handoffs)
        if identity_revision>=314:
            from .dialogue_explanations import witnessed_attached_pronoun_actions

            handoffs = chain(witnessed_attached_pronoun_actions(sequence,reports),handoffs)
        if identity_revision>=316:
            from .dialogue_lessons import lessons

            handoffs = chain(lessons(sequence),handoffs)
        if identity_revision>=318:
            from .dialogue_news import news_handoffs

            handoffs = chain(news_handoffs(sequence),handoffs)
        if identity_revision>=319:
            from .dialogue_explanations import witnessed_acknowledged_warnings

            handoffs = chain(witnessed_acknowledged_warnings(sequence,reports),handoffs)
        if identity_revision>=322:
            from .dialogue_identified_exchanges import paired_greeting_turns

            handoffs = chain(paired_greeting_turns(sequence),handoffs)
        if identity_revision>=323:
            from .dialogue_addressed import repeated_address_interruptions

            handoffs = chain(repeated_address_interruptions(sequence),handoffs)
        if identity_revision>=325:
            from .dialogue_bargaining import bargaining_turns

            handoffs = chain(bargaining_turns(sequence),handoffs)
        if identity_revision>=326:
            from .dialogue_role_exchanges import witnessed_role_exchanges

            handoffs = chain(witnessed_role_exchanges(sequence),handoffs)
        if identity_revision>=330:
            from .dialogue_role_exchanges import witnessed_situated_dialogue

            handoffs = chain(witnessed_situated_dialogue(sequence),handoffs)
        if identity_revision>=331:
            from .dialogue_gifts import witnessed_gift_exchanges

            handoffs = chain(witnessed_gift_exchanges(sequence),handoffs)
        if identity_revision>=337:
            from .dialogue_challenges import witnessed_challenges

            handoffs = chain(witnessed_challenges(sequence),handoffs)
        if identity_revision>=338:
            from .dialogue_reassurance import witnessed_reassurances

            handoffs = chain(witnessed_reassurances(sequence),handoffs)
        if identity_revision>=340:
            from .dialogue_acquaintances import witnessed_acquaintances

            handoffs = chain(witnessed_acquaintances(sequence),handoffs)
        if identity_revision>=341:
            from .dialogue_lessons import study_conversations

            handoffs = chain(study_conversations(sequence),handoffs)
        if identity_revision>=342:
            from .dialogue_demonstrations import witnessed_demonstrations

            handoffs = chain(witnessed_demonstrations(sequence),handoffs)
        if identity_revision>=333:
            from .dialogue_commands import witnessed_commands

            handoffs = chain(witnessed_commands(sequence),handoffs)
        if identity_revision>=334:
            from .dialogue_interviews import witnessed_interviews

            interviews = list(witnessed_interviews(sequence))
            indefinite_descriptions.update(identifier for _,_,ids in interviews for identifier in ids)
            handoffs = chain(interviews,handoffs)
        if identity_revision>=336:
            from .dialogue_companion_turns import witnessed_companions

            handoffs = chain(witnessed_companions(sequence),handoffs)
        if identity_revision>=343:
            from .dialogue_briefings import witnessed_briefings

            handoffs = chain(witnessed_briefings(sequence),handoffs)
        if identity_revision>=344:
            from .dialogue_offers import witnessed_offers

            offers = witnessed_offers(sequence, investment_visits=identity_revision>=388)
            handoffs = chain(offers,handoffs)
        if identity_revision>=345:
            from .dialogue_duels import witnessed_duel_dialogue

            duel_turns = witnessed_duel_dialogue(sequence, recognizes_survival=identity_revision>=387,
                                                 voices_surprise=identity_revision>=424)
            handoffs = chain(duel_turns, handoffs)
        if identity_revision>=346:
            from .dialogue_practice import witnessed_practice_dialogue

            practice_dialogue = witnessed_practice_dialogue(sequence,scouting_followups=identity_revision>=352,
                                                            explains_preparation=identity_revision>=424)
            handoffs = chain(practice_dialogue,handoffs)
        if identity_revision>=347:
            from .dialogue_duel_replies import witnessed_duelist_replies

            handoffs = chain(witnessed_duelist_replies(sequence),handoffs)
        if identity_revision>=348:
            from .dialogue_interviews import witnessed_camera_handoffs

            handoffs = chain(witnessed_camera_handoffs(sequence),handoffs)
        if identity_revision>=349:
            from .dialogue_scouting import witnessed_scouting

            handoffs = chain(witnessed_scouting(sequence),handoffs)
        if identity_revision>=350:
            from .dialogue_interviews import witnessed_correspondents

            handoffs = chain(witnessed_correspondents(sequence),handoffs)
        if identity_revision>=351:
            from .dialogue_companion_turns import witnessed_companion_explanations
            from .dialogue_lessons import witnessed_safety_lessons

            handoffs = chain(witnessed_companion_explanations(sequence),witnessed_safety_lessons(sequence),handoffs)
        if identity_revision>=353:
            from .dialogue_challenges import witnessed_spar_challenges

            handoffs = chain(witnessed_spar_challenges(sequence),handoffs)
        if identity_revision>=354:
            from .dialogue_report_reading import witnessed_report_readings

            handoffs = chain(witnessed_report_readings(sequence),handoffs)
        if identity_revision>=355:
            from .dialogue_challenges import witnessed_group_orders

            handoffs = chain(witnessed_group_orders(sequence,include_opening=identity_revision>=430),handoffs)
        if identity_revision>=356:
            from .cast_sequence import witnessed_quiet_visit

            visits = (handoff for pos,group in sequence.turns.items() if len(group)==2
                      for handoff in witnessed_quiet_visit(sequence,pos,group[0]['scene']))
            handoffs = chain(visits,handoffs)
        if identity_revision>=357:
            from .cast_sequence import witnessed_negotiation_questions

            hearings = (handoff for pos,group in sequence.turns.items() if len(group)==4
                        for handoff in witnessed_negotiation_questions(sequence,pos,group[0]['scene']))
            handoffs = chain(hearings,handoffs)
        if identity_revision>=358:
            from .dialogue_contract_exchange import witnessed_contract_exchange

            handoffs = chain(witnessed_contract_exchange(sequence),handoffs)
        if identity_revision>=359:
            from .dialogue_arrivals import witnessed_arrival_warning

            handoffs = chain(witnessed_arrival_warning(sequence),handoffs)
        if identity_revision>=360:
            from .dialogue_confrontation import witnessed_confrontations

            handoffs = chain(witnessed_confrontations(sequence),handoffs)
        if identity_revision>=361:
            from .dialogue_interviews import interviews_after_a_return

            handoffs = chain(interviews_after_a_return(sequence),handoffs)
        if identity_revision>=362:
            from .dialogue_interviews import witnessed_field_reports

            handoffs = chain(witnessed_field_reports(sequence),handoffs)
        if identity_revision>=363:
            from .dialogue_companion_turns import witnessed_reunions

            handoffs = chain(witnessed_reunions(sequence),handoffs)
        if identity_revision>=364:
            from .dialogue_training import witnessed_training_before_battle

            handoffs = chain(witnessed_training_before_battle(sequence),handoffs)
        if identity_revision>=365:
            from .dialogue_reunions import witnessed_healer_reunion

            handoffs = chain(witnessed_healer_reunion(sequence),handoffs)
        if identity_revision>=366:
            from .dialogue_astral_duel import witnessed_astral_duel

            handoffs = chain(witnessed_astral_duel(sequence),handoffs)
        if identity_revision>=367:
            from .dialogue_interviews import witnessed_broadcast_reactions

            handoffs = chain(witnessed_broadcast_reactions(sequence),handoffs)
        if identity_revision>=368:
            from .dialogue_family import witnessed_family_dialogue

            family_replies = witnessed_family_dialogue(sequence, include_confirmed_leads=identity_revision>=373)
            handoffs = chain(family_replies,handoffs)
        if identity_revision>=369:
            from .dialogue_arrivals import witnessed_introductions_and_intentions

            handoffs = chain(witnessed_introductions_and_intentions(sequence),handoffs)
        if identity_revision>=370:
            from .dialogue_briefings import witnessed_briefing_handoffs

            handoffs = chain(witnessed_briefing_handoffs(sequence),handoffs)
        if identity_revision>=371:
            from .dialogue_travel import witnessed_travelling_companions

            handoffs = chain(witnessed_travelling_companions(sequence),handoffs)
        if identity_revision>=372:
            from .dialogue_commands import witnessed_field_orders

            handoffs = chain(witnessed_field_orders(sequence),handoffs)
        if identity_revision>=374:
            from .dialogue_ship import witnessed_trainee_and_ship_dialogue

            ship_replies = witnessed_trainee_and_ship_dialogue(sequence, witnessed_replies=identity_revision>=375)
            handoffs = chain(ship_replies,handoffs)
        if identity_revision>=376:
            from .dialogue_arrivals import (
                witnessed_assessment_exchanges, witnessed_fan_introductions, witnessed_timing_questions,
            )
            from .dialogue_news import witnessed_family_updates

            handoffs = chain(witnessed_fan_introductions(sequence), witnessed_assessment_exchanges(sequence),
                             witnessed_timing_questions(sequence), witnessed_family_updates(sequence), handoffs)
        if identity_revision>=378:
            from .dialogue_arrivals import witnessed_launch_and_visit
            from .dialogue_commands import witnessed_nickname_exchanges
            from .dialogue_report_reading import witnessed_claim_menu_speech

            handoffs = chain(witnessed_launch_and_visit(sequence), witnessed_nickname_exchanges(sequence),
                             witnessed_claim_menu_speech(sequence), handoffs)
        if identity_revision>=379:
            from .dialogue_auction import witnessed_auction_dialogue

            handoffs = chain(witnessed_auction_dialogue(sequence), handoffs)
        if identity_revision>=380:
            from .dialogue_commands import witnessed_encouraged_commands
            from .dialogue_reassurance import witnessed_reassurance_introductions

            handoffs = chain(witnessed_encouraged_commands(sequence),
                             witnessed_reassurance_introductions(sequence), handoffs)
        if identity_revision>=381:
            from .dialogue_auction import witnessed_auction_catalogue

            auctions = list(witnessed_auction_catalogue(sequence))
            indefinite_descriptions.update(identifier for _, _, identifiers in auctions for identifier in identifiers)
            handoffs = chain(auctions, handoffs)
        if identity_revision>=382:
            from .dialogue_challenges import witnessed_arena_challenges
            from .dialogue_companion_turns import witnessed_celebrations

            arena_challenges = list(witnessed_arena_challenges(sequence,announces_next=identity_revision>=424))
            indefinite_descriptions.update(identifier for _, _, identifiers in arena_challenges for identifier in identifiers)
            handoffs = chain(arena_challenges, witnessed_celebrations(sequence), handoffs)
        if identity_revision>=383:
            from .dialogue_news import witnessed_message_reactions

            handoffs = chain(witnessed_message_reactions(sequence), handoffs)
        if identity_revision>=384:
            from .dialogue_arrivals import witnessed_defense_captains

            defense_captains = list(witnessed_defense_captains(sequence))
            indefinite_descriptions.update(identifier for _, _, identifiers in defense_captains
                                           for identifier in identifiers)
            handoffs = chain(defense_captains, handoffs)
        if identity_revision>=385:
            from .dialogue_companion_turns import witnessed_companion_reactions

            handoffs = chain(witnessed_companion_reactions(sequence), handoffs)
        if identity_revision>=386:
            from .dialogue_arrivals import witnessed_departures_after_praise
            from .dialogue_companion_turns import witnessed_learning_explanations
            from .dialogue_reunions import witnessed_injured_escorts

            handoffs = chain(witnessed_departures_after_praise(sequence), witnessed_learning_explanations(sequence),
                             witnessed_injured_escorts(sequence), handoffs)
        if identity_revision>=387:
            from .dialogue_confrontation import witnessed_cult_warnings
            from .dialogue_reassurance import witnessed_contract_and_healing_replies

            handoffs = chain(witnessed_cult_warnings(sequence), witnessed_contract_and_healing_replies(sequence), handoffs)
        if identity_revision>=388:
            from .dialogue_duels import witnessed_arena_reactions

            handoffs = chain(witnessed_arena_reactions(sequence),handoffs)
        if identity_revision>=389:
            from .dialogue_auction import witnessed_auction_briefings
            from .dialogue_reunions import witnessed_duel_rescues

            handoffs = chain(witnessed_auction_briefings(sequence), witnessed_duel_rescues(sequence), handoffs)
        if identity_revision>=390:
            from .dialogue_duels import witnessed_duel_aftermath
            from .dialogue_interviews import witnessed_expedition_broadcasts

            expedition = witnessed_expedition_broadcasts(sequence, include_tagged_turns=identity_revision>=421)
            handoffs = chain(witnessed_duel_aftermath(sequence), expedition, handoffs)
        if identity_revision>=391:
            from .dialogue_confrontation import witnessed_stronghold_guides
            from .dialogue_family import witnessed_parent_and_child_reactions
            from .dialogue_interviews import witnessed_named_field_reports
            from .dialogue_training import witnessed_array_assessments

            reactions = list(witnessed_parent_and_child_reactions(sequence))
            parent_fragments.update(identifier for _, _, identifiers in reactions for identifier in identifiers)
            handoffs = chain(reactions, witnessed_stronghold_guides(sequence), witnessed_named_field_reports(sequence),
                             witnessed_array_assessments(sequence), handoffs)
        if identity_revision>=393:
            from .dialogue_auction import witnessed_anonymous_auction_bidders, witnessed_auction_partner_replies
            from .dialogue_confrontation import witnessed_interrupted_demonstrations

            handoffs = chain(witnessed_anonymous_auction_bidders(sequence), witnessed_auction_partner_replies(sequence),
                             witnessed_interrupted_demonstrations(sequence), handoffs)
        if identity_revision>=395:
            from .dialogue_companion_turns import witnessed_battle_partners
            from .dialogue_duels import witnessed_duel_challenges
            from .dialogue_replay import witnessed_vision_speakers
            from .dialogue_scouting import witnessed_expedition_scouts

            handoffs = chain(witnessed_duel_challenges(sequence), witnessed_battle_partners(sequence),
                             witnessed_expedition_scouts(sequence), witnessed_vision_speakers(sequence), handoffs)
        if identity_revision>=398:
            from .dialogue_commands import witnessed_protection_and_departure
            from .dialogue_companion_turns import witnessed_gala_and_match_partners
            from .dialogue_duels import accepts_a_speechless_opponents_challenge
            from .dialogue_interviews import witnessed_commentator_nicknames
            from .dialogue_reunions import witnessed_recovery_dialogue

            handoffs = chain(witnessed_recovery_dialogue(sequence), witnessed_gala_and_match_partners(sequence),
                             accepts_a_speechless_opponents_challenge(sequence),
                             witnessed_protection_and_departure(sequence), witnessed_commentator_nicknames(sequence),
                             handoffs)
        if identity_revision>=399:
            from .dialogue_bargaining import witnessed_refusals_and_counteroffers
            from .dialogue_companion_turns import witnessed_gift_greetings
            from .dialogue_reactions import witnessed_unanswered_greetings
            from .dialogue_replay import witnessed_workshop_demonstrations

            handoffs = chain(witnessed_workshop_demonstrations(sequence),
                             witnessed_gift_greetings(sequence), witnessed_refusals_and_counteroffers(sequence),
                             witnessed_unanswered_greetings(sequence), handoffs)
        if identity_revision>=401:
            from .dialogue_companion_turns import witnessed_training_feedback
            from .dialogue_interviews import witnessed_studio_guest_dialogue
            from .dialogue_reactions import witnessed_breakthrough_reactions

            handoffs = chain(witnessed_breakthrough_reactions(sequence), witnessed_training_feedback(sequence),
                             witnessed_studio_guest_dialogue(sequence), handoffs)
        if identity_revision>=403:
            from .dialogue_arrivals import witnessed_pursuit_and_apology
            from .dialogue_duel_replies import witnessed_grief_outcries
            from .dialogue_interviews import witnessed_anchorman_updates

            handoffs = chain(witnessed_pursuit_and_apology(sequence), witnessed_grief_outcries(sequence),
                             witnessed_anchorman_updates(sequence), handoffs)
        if identity_revision>=404:
            from .dialogue_gifts import witnessed_handmade_gifts

            handoffs = chain(witnessed_handmade_gifts(sequence), handoffs)
        if identity_revision>=405:
            from .dialogue_reassurance import witnessed_defender_and_companion_reactions, witnessed_party_reassurance

            handoffs = chain(witnessed_defender_and_companion_reactions(sequence),
                             witnessed_party_reassurance(sequence), handoffs)
        if identity_revision>=406:
            from .dialogue_arrivals import witnessed_initiated_actions
            from .dialogue_interviews import witnessed_array_announcements

            handoffs = chain(witnessed_initiated_actions(sequence), witnessed_array_announcements(sequence), handoffs)
        if identity_revision>=407:
            from .dialogue_companion_turns import witnessed_companion_celebrations

            handoffs = chain(witnessed_companion_celebrations(sequence), handoffs)
        if identity_revision>=408:
            from .dialogue_companion_turns import witnessed_companion_planning_and_care
            from .dialogue_confrontation import witnessed_negotiation_confrontations

            handoffs = chain(witnessed_companion_planning_and_care(sequence),
                             witnessed_negotiation_confrontations(sequence), handoffs)
        if identity_revision>=409:
            from .dialogue_reactions import witnessed_dialogue_followthrough

            handoffs = chain(witnessed_dialogue_followthrough(sequence), handoffs)
        if identity_revision>=410:
            from .dialogue_arrivals import witnessed_introduced_leader_greetings
            from .dialogue_companion_turns import witnessed_shared_success_reactions
            from .dialogue_continuity import witnessed_shortened_lesson_titles

            handoffs = chain(witnessed_introduced_leader_greetings(sequence),
                             witnessed_shared_success_reactions(sequence),
                             witnessed_shortened_lesson_titles(sequence), handoffs)
        if identity_revision>=411:
            from .dialogue_interviews import witnessed_broadcast_remarks

            handoffs = chain(witnessed_broadcast_remarks(sequence), handoffs)
        if identity_revision>=412:
            from .dialogue_companion_plans import witnessed_companion_conversations
            from .dialogue_companion_turns import witnessed_companion_questions
            from .dialogue_lessons import practical_lessons
            from .dialogue_reassurance import witnessed_companion_and_crew_replies

            handoffs = chain(witnessed_companion_conversations(sequence), practical_lessons(sequence),
                             witnessed_companion_and_crew_replies(sequence),
                             witnessed_companion_questions(sequence), handoffs)
        if identity_revision>=413:
            from .dialogue_confrontation import witnessed_continued_reported_turns
            from .dialogue_identified_exchanges import witnessed_warehouse_dialogue

            handoffs = chain(witnessed_continued_reported_turns(sequence),
                             witnessed_warehouse_dialogue(sequence), handoffs)
        if identity_revision>=415:
            from .dialogue_confrontation import witnessed_encounter_dialogue

            handoffs = chain(witnessed_encounter_dialogue(sequence), handoffs)
        if identity_revision>=417:
            from .dialogue_companion_turns import witnessed_cavern_and_training_dialogue, witnessed_companion_check_ins
            from .dialogue_confrontation import witnessed_confrontation_with_onlookers, witnessed_threats_and_safety_appeals

            handoffs = chain(witnessed_cavern_and_training_dialogue(sequence), witnessed_companion_check_ins(sequence),
                             witnessed_confrontation_with_onlookers(sequence),
                             witnessed_threats_and_safety_appeals(sequence), handoffs)
        if identity_revision>=420:
            from .dialogue_confrontation import witnessed_named_confrontation_continuations
            from .dialogue_hospitality import witnessed_hospitality
            from .dialogue_identified_exchanges import witnessed_survivor_and_winter_replies
            from .dialogue_reassurance import witnessed_escape_plans, witnessed_rescuer_and_companion_replies

            handoffs = chain(witnessed_named_confrontation_continuations(sequence),
                             witnessed_hospitality(sequence), witnessed_survivor_and_winter_replies(sequence),
                             witnessed_escape_plans(sequence), witnessed_rescuer_and_companion_replies(sequence),
                             handoffs)
        if identity_revision>=428:
            from .dialogue_commands import witnessed_orders_to_followers

            handoffs = chain(witnessed_orders_to_followers(sequence), handoffs)
        caption_owners = {}
        if identity_revision>=236:
            from .dialogue_identified_exchanges import screen_caption_handoffs

            captions = list(screen_caption_handoffs(sequence))
            indefinite_descriptions.update(identifier for _,_,identifiers in captions for identifier in identifiers)
            if identity_revision>=238:
                caption_owners = {fragment['id']:speaker for assignments,_,_ in captions
                                  for fragment,speaker in assignments}
            handoffs = chain(captions,handoffs)
        for assignments,proof,replaceable in handoffs:
            if not all(supports_handoff(fragment,speaker,replaceable) for fragment,speaker in assignments):
                continue
            for fragment,speaker in assignments:
                current = fragment['speaker']
                if current==speaker and fragment.get('basis')!='contextual_speaker':
                    continue
                report = reports.get(fragment['id'])
                if current is not None:
                    remove_owned_span(fragment,report)
                    if current!=speaker and fragment['id'] in replaceable and fragment['id'] not in parent_fragments:
                        replaced_roles.add(current)
                        if fragment['id'] in title_fragments:
                            reassigned_titles.add(current)
                attribute(fragment,speaker,'verified_cast_report',report)
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
                if caption_owners.get(fragment['id'])==speaker:
                    fragment['attribution_witness']['identity'] = 'screen_caption'
        if identity_revision>=439:
            from .dialogue_confrontation import witnessed_interrupted_questions

            recoveries=witnessed_interrupted_questions(sequence)
            if identity_revision>=440:
                from .dialogue_reactions import witnessed_blocked_departure

                recoveries=chain(recoveries,witnessed_blocked_departure(sequence))
            for fragment,speaker,proof in recoveries:
                if (fragment.get('basis') not in (None,'contextual_speaker','enhanced_cast')
                        or speaker in fragment.get('excluded_speakers',())):
                    continue
                if fragment['speaker'] is not None:
                    remove_owned_span(fragment,reports.get(fragment['id']))
                attribute(fragment,speaker,'verified_cast_report')
                fragment.pop('candidates',None)
                fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
    narrated_action_groups = {}
    if identity_revision>=67:
        from .dialogue_actions import observe

        for fragment,parts in observe(scenes,block_order):
            fragment.setdefault('narrated_actions',[]).extend(parts)
            narrated_action_groups.setdefault(fragment['id'],[]).append(parts)
    if replaced_roles:
        used_roles = {fragment['speaker'] for fragment in turns.values()}
        for role in reassigned_titles & used_roles:
            # A short title may still belong to a different speaker in
            # another scene. Preserve that role where it still has speech.
            retained = sorted({fragment['scene'] for fragment in turns.values() if fragment['speaker']==role})
            original_scope = roles[role].get('scope_scene')
            if original_scope not in retained:
                roles[role]['scope_scene'] = retained[0]
                if len(retained)>1:
                    roles[role]['scope_scenes'] = retained
        for role in replaced_roles-used_roles-initial_roles.keys():
            roles.pop(role)
    for turn,observed in reports.items():
        if turns[turn]['speaker'] is None:
            fragment = turns[turn]
            fragment.update(delivery=recipes.get(observed['verb']),
                            reporting_parts=observed['reporting_parts'])
            if observed['actor'].casefold()=='i':
                fragment['first_person_report'] = True
            alternatives = ambiguous_names.get(observed['actor'].casefold())
            if alternatives and not fragment.get('ambiguous_name'):
                fragment['ambiguous_name'] = alternatives
            unresolved.extend({**part,'reason':'unresolved_reporting_mention','mention':observed['actor']}
                              for part in observed['parts'])
    if identity_revision>=28:
        known_forms = {normalize_name(form) for role in roles.values()
                       for form in (role['label'],*role.get('aliases',()))}
        candidate_names = {}
        candidate_sources = []
        for _,text,context,locations in scenes:
            for label,source in printed_self_names(text,context,locations):
                if normalize_name(label) not in known_forms:
                    name = (label.casefold(),None)
                    candidate_names.setdefault(name,label)
                    candidate_sources.append((name,source))
        # These names broaden local model choices after source ownership is settled.
        # They cannot shadow an established full name or short reporting form.
        offered,_ = bind_names(candidate_names,roles,document.source_sha256)
        for name,source in candidate_sources:
            if role:=offered.get(name):
                roles[role]['discovery'] = 'printed_name_candidate'
                mentions.append({**source,'entity':role})
    if identity_revision>=287:
        from .dialogue_self_report import printed_self_reports

        reaction_scenes = {scene for scene,frame in frames_by_scene.items()
                           if identity_revision>=288 and frame not in viewpoint_roles}
        recovered = False
        reports_without_quotes = printed_self_reports(
                document,roles,block_scenes,list(turns.values()),reaction_scenes=reaction_scenes,
                tagged_questions=identity_revision>=289,ability_invocations=identity_revision>=291,
                thought_introductions=identity_revision>=292,allow_short_reaction=identity_revision<293,
                pronoun_thought_tags=identity_revision>=297,ranked_skill_invocations=identity_revision>=298,
                pronoun_thought_introductions=identity_revision>=301,action_invocations=identity_revision>=312,
                witnessed_skill_invocations=identity_revision>=328,
                unquoted_vocal_reports=identity_revision>=332,mixed_thoughts=identity_revision>=377,
                unmarked_skill_releases=identity_revision>=377,
                skill_after_companion_instruction=identity_revision>=384,witnessed_thoughts=identity_revision>=392,
                marked_decisions=identity_revision>=394,cued_reactions=identity_revision>=396,
                direct_reactions=identity_revision>=397,witnessed_battle_skills=identity_revision>=400,
                applied_skill_reactions=identity_revision>=402,combat_reactions=identity_revision>=404,
                private_reflections=identity_revision>=411,encounter_reactions=identity_revision>=415,
                solo_actions=identity_revision>=418,narrated_decisions=identity_revision>=419,
                health_alert_reactions=identity_revision>=427)
        creature_turns = set()
        if identity_revision>=307:
            from .dialogue_live_speech import CREATURE_SPEECH_IDENTITY, named_creature_speech

            creatures = list(named_creature_speech(document,block_scenes,turns.values()))
            creature_labels = {(label.casefold(),None):label for _,label,_,_ in creatures}
            creature_roles,_ = bind_names(creature_labels,roles,document.source_sha256)
            if identity_revision>=308:
                creature_turns.update(source_turn_id(document.source_sha256,parts) for _,_,parts,_ in creatures)
            reports_without_quotes = chain(reports_without_quotes,(
                (scene,owner,parts,None,proof) for scene,label,parts,proof in creatures
                if (owner:=creature_roles.get((label.casefold(),None)))))
        for scene,speaker,parts,observed,proof in reports_without_quotes:
            identifier = source_turn_id(document.source_sha256,parts)
            fragment = {'id':identifier,'scene':scene,'parts':parts,'speaker':None,'quoted':False,
                        'kind':'reported_reply','continued':False,'mixed_delimiters':False}
            attribute(fragment,speaker,'verified_cast_report',observed)
            fragment['attribution_witness'] = {'kind':'exchange','parts':proof}
            if identifier in creature_turns:
                fragment['attribution_witness']['identity'] = CREATURE_SPEECH_IDENTITY
            turns[identifier] = fragment
            recovered = True
        if recovered:
            turns = dict(sorted(turns.items(),key=lambda item:(
                block_order[item[1]['parts'][0]['block']], item[1]['parts'][0]['start'])))
    if vocal_tags:
        from .dialogue_identity import bare_name_candidates

        # All legacy proofs and role merges have finished. Resolve only open occurrences.
        # The post-verbal name has independent capitalization and can introduce a role.
        for observed in sorted(vocal_tags,key=lambda row:row['isolated_vocal_tag']!='inverted'):
            fragment = turns[observed['turn']]
            if (fragment['speaker'] is not None or fragment.get('narrative_use') or fragment.get('spoken_form')
                    or fragment.get('shared_dialogue') or fragment.get('ambiguous_name')):
                continue
            actor = observed['actor']
            candidates = bare_name_candidates(actor,roles,observed['scene'])
            if len(candidates)==1 and all(candidates.values()):
                owner, = candidates
            elif not candidates and observed['isolated_vocal_tag']=='inverted':
                form = (actor.casefold(),None)
                bound,_ = bind_names({form:actor},roles,document.source_sha256,replay_scoped=True)
                owner = bound.get(form)
            else:
                owner = None
            if owner:
                attribute(fragment,owner,observed['basis'],observed)
                continue
            mention = {'block':observed['block'],'start':observed['mention_start'],'end':observed['mention_end']}
            fragment.update(surface_label=actor,mention=mention,reporting_parts=observed['reporting_parts'])
            if candidates:
                fragment['ambiguous_name'] = sorted({normalize_name(roles[role]['label']) for role in candidates})
            unresolved.extend({**part,'reason':'unresolved_reporting_mention','mention':actor,
                               'candidate_roles':sorted(candidates)} for part in fragment['parts'])

    for viewpoint in viewpoint_roles.values():
        mentions.extend({**row['source'],'entity':viewpoint['speaker']}
                        for row in viewpoint['evidence'])
        mentions.extend({**alias['source'],'entity':viewpoint['speaker']}
                        for row in viewpoint['evidence'] for alias in row.get('aliases',[]))
    mentions = list({(row['block'],row['start'],row['end'],row['entity']):row for row in mentions}.values())
    for follow,lead,replies in interruption_links:
        fragment = turns[follow]
        actor = fragment['speaker']
        if (fragment.get('basis')=='parenthetical_continuation' and actor and turns[lead]['speaker']==actor
                and all(turns[reply]['speaker'] and turns[reply]['speaker']!=actor for reply in replies)):
            fragment['spoken_interruption'] = {'from':lead,'replies':replies}
    # A reporting mention between two quotation fragments can own one logical
    # turn. Keep that relationship separate from the narrator's intervening
    # words and from each immutable quotation occurrence.
    grouped = {}
    anchors = {}
    for fragment in turns.values():
        fragment['turn'] = None
        if fragment['speaker'] is None:
            continue
        mention = fragment.get('mention')
        anchor = ((fragment['scene'],mention['block'],mention['start'],mention['end'],fragment['speaker'])
                  if mention and not (fragment.get('relative_speech_report') or 'spoken_form' in fragment)
                  else (fragment['id'],))
        if parent:=fragment.get('aside_anchor') or fragment.get('repeated_report_anchor'):
            anchor = anchors[parent]
        anchors[fragment['id']] = anchor
        grouped.setdefault(anchor,[]).append(fragment)
    dialogue_turns = []
    for fragments in grouped.values():
        parts = [part for fragment in fragments for part in fragment['parts']]
        line_order = list(dict.fromkeys(block for fragment in fragments
                                       for block in fragment.get('native_continuation_blocks',())))
        if identity_revision>=94 and len(fragments)>1 and any(len(f['parts'])>1 for f in fragments):
            from .pdf_layout import adjacent_native_lines

            covered = set(line_order)|{part['block'] for part in parts}
            ordered = sorted(covered,key=block_order.__getitem__)
            if len(ordered)>1 and all(
                    block_order[a]+1==block_order[b] and adjacent_native_lines(blocks[a],blocks[b])
                    for a,b in pairwise(ordered)):
                line_order = ordered
        identifier = source_turn_id(document.source_sha256,parts)
        for fragment in fragments:
            fragment['turn'] = identifier
        dialogue_turns.append({'id':identifier,'speaker':fragments[0]['speaker'],'scene':fragments[0]['scene'],
                               'fragments':[fragment['id'] for fragment in fragments],'parts':parts,
                               **({'native_continuation_blocks':line_order} if line_order else {}),
                               **({'wrapped_titled_report':True}
                                  if any(fragment.get('wrapped_titled_report') for fragment in fragments) else {}),
                               **({'wrapped_reporting_attachment':True}
                                  if any(fragment.get('wrapped_reporting_attachment') for fragment in fragments) else {}),
                               **({'speakers':fragments[0]['speakers']} if 'speakers' in fragments[0] else {})})
    for owned in spans.values():
        for span in owned:
            if 'turn' in span:
                span['fragment'] = span['turn']
                span['turn'] = turns[span['fragment']]['turn']
            if 'reported_turns' in span:
                span['reported_turns'] = list(dict.fromkeys(turns[item]['turn'] for item in span['reported_turns']))
    return {'roles':roles,'spans':spans,'mentions':mentions,'unresolved':unresolved,
            **({'declared_name_links':declared_names} if declared_names else {}),
            **({'source_role_aliases':{role:target for role,(target,_) in redirected.items() if target in roles}}
               if identity_revision>=273 and redirected else {}),
            **({'receipt_role_aliases':{role:redirected[role][0] for role in receipt_aliases}}
               if receipt_aliases else {}),
            **({'narrated_action_groups':narrated_action_groups} if narrated_action_groups else {}),
            'viewpoints':viewpoint_roles,
            'identity_questions':identity_questions,'identity_links':approved,
            'frames_by_scene':frames_by_scene,'narrated_subjects':narrated_subjects,
            'block_scenes':block_scenes,
            'identity_revision':identity_revision,
            'context_revision':policy()['revision'],
            'quotation_fragments':list(turns.values()),'dialogue_turns':dialogue_turns}
