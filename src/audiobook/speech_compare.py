"""Conservative speech comparison; keep literal source/raw ASR separately.

Bounded cardinal, negation and contextual abbreviation readings are
canonicalized. Decimal/version strings and leading zeros remain distinct.
Counts and negation retain their distinct comparison tokens.
"""
from calendar import monthrange
from decimal import Decimal
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from collections import Counter
from difflib import SequenceMatcher
import re,unicodedata
from .abbreviations import EMAIL_HEAD, OBSERVED_TITLES
from .context_forms import (SCALE_WORDS, CALENDAR_DAY, MONTH_PATTERN, MONTHS, PERCENTAGE_RANGE, PERCENTAGE_RANGE_TAIL,
                            duration_pair, masked_year_words, money_words)
from .keyboard_readings import observation as keyboard_observation
from .planner import SMALL,TENS
from .pronunciation import SOURCE_WORD, masked_letter_spellings, name_observation_spellings, pronunciation_roles, words
from .rank_modifiers import letter_rank_offsets, spoken_notation as rank_notation
from .spoken_forms import ABILITY_RARITY, identifier, roman
from .typed_readings import CLOCK_DESIGNATOR, CLOCK_SPACE, clock_words, decimal

POLICY='advisory-speech-evidence-v149'
COPYRIGHT_ACCOUNT = re.compile(r'(?:Copyright[ .,:]+){1,2}[0-9]{4}[ \t]+'
                               r'(?P<name>[A-Za-z]{2,})(?P<digits>[0-9]{1,9})[.!? \t]*',re.I)
LEX=re.compile(r"(?<!\w)[+-]?\d+(?:[.,]\d+)*|[\w]+(?:[.'’][\w]+)*")
SMALL_VALUES={s:n for n,s in enumerate(SMALL)}
TENS_VALUES={s:n*10 for n,s in enumerate(TENS) if s}
ROMAN_PART = r'(?P<roman>[IVXLCDM]{1,8})'
HEADING_PART = re.compile(
    rf"[ \t]*(?:Number[ \t]+[^,.\n!?]{{1,76}},|[0-9]{{1,4}}[.)])[ \t]+"
    rf"[A-Z][^()\n!?]{{1,110}}[ \t]+\({ROMAN_PART}\)")
RANK_PART = re.compile(rf"\b(?i:tier|phase|stage)[ \t]+{ROMAN_PART}"
                       r"(?=[ \t]*(?:[.,;:—–!?]|$)|[ \t]+Powers[ \t]*:)")
RANK_LEAD = re.compile(r"(?<![\w'’\-])([^\W\d_]+)[ \t,–—]+(tier|phase|stage)[ \t]+$",re.I)
ABILITY_PART = re.compile(rf"\b{ROMAN_PART}(?=[ \t]+\((?:Active|Passive)\)[ \t]+\[[A-Z][a-z]+\])")
RARITY_PART = re.compile(rf"\b(?:[A-Z][a-z]+[ \t]+){{2,5}}{ROMAN_PART}"
                         rf"(?=[ \t]+(?:\({ABILITY_RARITY}\)|\[{ABILITY_RARITY}\])(?:[.,;:!?]|[ \t]+[A-Z]|$))")
TITLE_TIER_PART = re.compile(
    rf"^[ \t]*(?:[A-Z][a-z]+[ \t]+){{2,5}}{ROMAN_PART}"
    rf"(?=[ \t]+Tier[ \t]*:[ \t]*{ABILITY_RARITY}\b)",re.M)
PART_NUMBERS = {**{word:value for word,value in SMALL_VALUES.items() if 0<value<20},
                'twenty':20,**{str(value):value for value in range(1,21)}}
OBSERVED_PART = re.compile(r"(?<![\w.'’])(?<![0-9][.,])(?:"
                           +'|'.join(PART_NUMBERS)+r")(?![\w'’]|[.,][0-9])",re.I)
TRANSCRIBED_CHAPTER_PART = re.compile(r'\b(?i:part)[ \t]+'+ROMAN_PART+r'(?=[.!? \t]*$)')
LEVEL_ROMAN_PREFIX = r'\b(?i:level)[ \t]+'
SKILL_LEVEL_TAIL = rf'(?=[ \t]+(?i:{ABILITY_RARITY})[ \t]+(?i:skills?|abilit(?:y|ies))\b|[ \t]+(?i:or above|or below)\b)'
ROMAN_LEVEL_WORD = re.compile(LEVEL_ROMAN_PREFIX+ROMAN_PART+SKILL_LEVEL_TAIL)
TERMINAL_ROMAN_LEVEL = re.compile(LEVEL_ROMAN_PREFIX+r'(?P<roman>[IVX]{2,8})' + r'(?=[ \t]*(?:[.!?;:—–]|$))')
WORLD_RANK = r'\b(?i:(?:world|global|regional)[ \t]+rank)[ \t]+'
RANK_CARDINAL = re.compile(WORLD_RANK+r'(?P<value>[1-9][0-9]?)(?![\w/]|[.,][0-9])')
TRANSCRIBED_RANK = re.compile(WORLD_RANK+ROMAN_PART+r"(?![\w/'’])")
MASKED_YEAR_DECADES={'oh':0,'ten':1,**{word:value//10 for word,value in TENS_VALUES.items()}}
MASKED_YEAR_WORDS=re.compile(r'\b[a-z]+(?:-[a-z]+)+-something\b',re.I)
MASKED_YEAR_MONTH=re.compile(rf'\b({MONTH_PATTERN})(?:[ \t]+{CALENDAR_DAY})?[, \t]*\Z',re.I)
MASKED_YEAR_TRANSCRIPT=re.compile(
    r'(?<![\w.])(?:(?P<prefix>[1-9][0-9]{2})|(?P<century>[1-9][0-9])[ \t.,…-]+'
    rf'(?P<decade>{"|".join(MASKED_YEAR_DECADES)}))[ \t.,…-]+something\b',re.I)
PENCE_COMPOUND=re.compile(r'\b('+'|'.join((*SMALL[2:11],'twelve'))+r')pence\b',re.I)
# These forms have the same spoken words in the observed source phrases.
# Keep the neighboring-word check and leave ambiguous splits such as "look out" alone.
BOUNDARY_COMPOUNDS=(
    ('ante','room'),('any','one'),('arm','chair'),('artillery','man'),('artillery','men'),
    ('bake','house'),('crystal','back'),('every','one'),
    ('farm','hand'),('first','rate'),('foot','long'),('good','night'),('harbor','master'),('harbor','masters'),
    ('iron','work'),('jelly','fish'),('letter','press'),('man','servant'),
    ('mid','air'),('mid','day'),('mini','map'),('motor','car'),('note','paper'),('pen','holder'),
    ('pigeon','holes'),('pin','cushion'),('plain','clothes'),('plain','spoken'),
    ('pocket','book'),('port','cullis'),('pow','wow'),('rain','water'),
    ('re','summon'),('re','summoned'),('re','summoning'),('re','summons'),('school','books'),('second','hand'),
    ('spy','glasses'),('stable','yard'),('table','cloth'),('tea','pot'),('title','page'),
    ('trades','people'),('trap','door'),('tree','line'),('two','score'),('waste','paper'),('window','sill'),
)
ACKNOWLEDGMENT_FORM = r'mhm|mm[-‐‑]hm{1,2}'
ACKNOWLEDGMENT = re.compile(r'(?<![\w‐‑-])(?:'+ACKNOWLEDGMENT_FORM+r')(?![\w‐‑-])',re.I)
ISOLATED_HESITATION = re.compile(r'''[\s"'“”‘’]*hmm+[\s,.?!…—"'“”‘’]*''',re.I)
ISOLATED_MM = re.compile(r'''[\s"'“”‘’]*mm[\s,.?!…—"'“”‘’]*''',re.I)
ISOLATED_VOCALIZATION = re.compile(
    r'''[\s"'“”‘’]*(?:''' + ACKNOWLEDGMENT_FORM + r'''|hmm+|oo+h|ar+gh)[\s,.?!…—"'“”‘’]*''', re.I)
QUOTED_MM = re.compile(r'''\s*(?:“Mm[,.?!…]+”|"Mm[,.?!…]+"|‘Mm[,.?!…]+’|'Mm[,.?!…]+')\s*''')
# The historical adverb is hyphenated. A space can begin a different
# reading, as in “from morning to night”.
COMPOUND_GAP = r'(?:[^\S\r\n]+|[-‐‑])?'
COMPOUND_SPELLINGS_AT_BOUNDARY = {'harbor':r'harbou?r'}
COMPOUND_FORMS=re.compile(r"(?<![\w'’\-‐‑])(?<!\w[./\\])(?:"
    r'(?P<tonight>to[-‐‑]?night)|(?P<bigwig>big[-‐‑]?wig)|(?P<onramp>on[-‐‑]?ramp)|'
    r'(?P<acknowledgment>'+ACKNOWLEDGMENT_FORM+r')|'+'|'.join(
    rf'(?P<{first}{last}>{COMPOUND_SPELLINGS_AT_BOUNDARY.get(first,first)}{COMPOUND_GAP}{last})'
    for first,last in BOUNDARY_COMPOUNDS
)+r")(?![\w'’\-‐‑])(?![./\\]\w)",re.I)
# Cambridge /ˈhɔːrs.li/ and CMUdict HH AO1 R S L IY0 describe the same
# speech. A recognizer may choose the surname after a speaker name.
HOARSE_REPORT=re.compile(r"\b(?:said|asked|answered|spoke|replied|added|continued)"
                        r"(?:[ \t,]+[\w'’\-]+){0,3}[ \t,]+(?P<adverb>hoarsely)(?![\w'’\-])",re.I)
HORSLEY=re.compile(r"(?<![\w'’\-])horsley(?![\w'’\-])",re.I)
SPECIAL_NEGATIVES={"can't":'can',"won't":'will',"shan't":'shall'}
FIRST_PERSON_DUNNO = re.compile(r"(?<![\w./'’\-‐‑])([Ii])[ \t]+dunno(?![\w/'’\-‐‑]|\.\w)")
COME_ON_REDUCTION = re.compile(r"(?<![\w./'’\-‐‑])c['’]mon(?![\w/'’\-‐‑]|\.\w)",re.I)
YOU_KNOW_REDUCTION = re.compile(r"(?<![\w./'’\-‐‑])y['’]know(?![\w/'’\-‐‑]|\.\w)",re.I)
COLLOQUIAL_PHRASE = re.compile(
    r"(?<![\w./'’\-‐‑])(?:(?P<qualifier>kind[ \t]+of|kinda)|(?P<prospective>going[ \t]+to|gonna)"
    r"|(?P<brief_negation>dunno|don['’]t[ \t]+know|do[ \t]+not[ \t]+know)|(?P<additive>too|two|2))"
    r"(?![\w/'’\-‐‑]|\.\w)",re.I)
BRIEF_NEGATION_START = re.compile(r"""(?:\A|[.!?…\n"“‘])[ \t]*$""")
BRIEF_NEGATION_END = re.compile(r"""[ \t]*(?:[,.;!?…—"”’]|$)""")
ADVERB_END = re.compile(r'(?![.,]\d)[ \t]*(?:[.!?,;…—–]|$)')
PROSPECTIVE_AUXILIARY = re.compile(
    r"\b(?:am|is|are|was|were|be|been|(?:I|you|he|she|it|we|they)['’](?:m|s|re))"
    r"(?:[ \t]+(?:not|just|probably|really)){0,2}[ \t]+$",re.I)
PROSPECTIVE_VERB = re.compile(
    r"[ \t]+(?:ask|be|call|claim|come|do|fall|find|get|give|go|help|hold|leave|lose|make|"
    r"meet|move|rain|rile|save|see|stay|stop|take|tell|try|use|wait|walk|win)"
    r"(?![\w/'’\-‐‑]|\.\w)",re.I)
PRESENT_PERFECT_ARRIVAL = re.compile(
    r"(?<![\w./'’\-‐‑])([^\W\d_]+)['’]s"
    r"(?=[ \t]+(?:(?:already|just|never)[ \t]+)?come[ \t]+to"+PROSPECTIVE_VERB.pattern+r")",re.I)
OBJECT_PRONOUN_REDUCTION = re.compile(
    r"(?<![\w./'’\-‐‑])((?i:among|for|in|of|to|with|without)[ \t]+)['‘’]em(?![\w/'’\-‐‑]|\.\w)")
TAKE_OBJECT_REDUCTION = re.compile(
    r"(?<![\w./'’\-‐‑])((?i:take|takes|taken|taking|took)[ \t]+)['‘’]em"
    r"(?=[ \t]+(?i:away|back|down|in|off|out|up)\b)")
PREDICATIVE_COPULA = re.compile(
    r"(?<![\w./'’\-‐‑])([^\W\d_]+)['’]s"
    r"(?=[ \t]+(?:(?i:not)[ \t]+)?"
    r"(?:(?i:afraid|alive|asleep|awake|aware|ready|sorry)"
    r"(?:[ \t]+(?i:about|for|he|I|it|of|she|that|they|to|we|you)\b|[ \t]*(?:[!?;]|\.(?!\w)|$))"
    r"|the[ \t]+(?:depth|height|length|size|weight|width)[ \t]+of[ \t]+))")
PARALLEL_DONE_COPULA = re.compile(
    r"(?P<cue>(?<![\w'’])(?i:am|are|is|i['’]m|(?:you|we|they)['’]re)"
    r"[ \t]+done[ \t]*[.!?][ \t]+"
    r"(?i:the|this|that|my|your|his|her|our|their|its)[ \t]+(?:[^\W\d_]+[ \t]+){0,3})"
    r"(?P<noun>[^\W\d_]+)['’]s(?=[ \t]+done[ \t]*(?:[!?]|\.(?!\w)|$))")
OBLIGATION_REDUCTION = re.compile(
    r"(?<![\w./'’\-‐‑])((?:I|you|we|they)(?:['’]ve|[ \t]+have)[ \t]+)gotta"
    r"(?=[ \t]+(?:ask|call|find|get|give|help|leave|let|show|take|tell|warn)"
    r"[ \t]+(?:her|him|it|me|them|us|you)\b)",re.I)
COLLOQUIAL_WHOOPING = re.compile(
    r"(?<![\w./'’\-‐‑])(ass(?:[ \t]+|[-‐‑]))whoopin['’](?![\w/'’\-‐‑]|\.\w)",re.I)
HAVE_CONTRACTIONS = {word+"'ve":(word,'have') for word in
                     ('i','you','we','they','could','should','would','might','must')}
PAST_PERFECT_CONTRACTION = re.compile(
    r"(?<![\w./'’\-‐‑])(I|you|he|she|it|we|they)['’]d"
    r"(?=[ \t]+(?:(?:already|just|never)[ \t]+)?"
    r"(?:been|done|gone|had|helped|known|seen|taken|won|written)(?![\w/'’\-‐‑]|\.\w))",re.I)
SPELLING_VARIANTS={'harbour':'harbor','harbours':'harbors','harboured':'harbored','harbouring':'harboring',
                   'flavour':'flavor','flavours':'flavors','flavoured':'flavored','flavouring':'flavoring',
                   'centre':'center','centres':'centers','centred':'centered','centring':'centering',
                   'labour':'labor','labours':'labors','laboured':'labored','labouring':'laboring',
                   'labourer':'laborer','labourers':'laborers',
                   'pasteurise':'pasteurize','pasteurises':'pasteurizes','pasteurised':'pasteurized',
                   'pasteurising':'pasteurizing','pasteurisation':'pasteurization',
                   'organise':'organize','organises':'organizes','organised':'organized',
                   'organising':'organizing','organisation':'organization','organisations':'organizations',
                   'café':'cafe','cafés':'cafes','cádiz':'cadiz','señor':'senor',
                   'fulfilment':'fulfillment','fulfilments':'fulfillments',
                   'colour':'color','colours':'colors','coloured':'colored','colouring':'coloring',
                   'dialogue':'dialog','dialogues':'dialogs',
                   'behaviour':'behavior','behaviours':'behaviors',
                   'defence':'defense','defences':'defenses',
                   'favour':'favor','favours':'favors','favourable':'favorable',
                   'grey':'gray','blonde':'blond',
                   'gonorrhoea':'gonorrhea','mould':'mold','moulds':'molds',
                   'odour':'odor','odours':'odors',
                   'maximise':'maximize','recognise':'recognize','recognised':'recognized',
                   'recognises':'recognizes','recognising':'recognizing',
                   'marvellous':'marvelous','marvellously':'marvelously','moralise':'moralize',
                   'moralised':'moralized','moralises':'moralizes','moralising':'moralizing',
                   'traveller':'traveler','travellers':'travelers',
                   'travelled':'traveled','travelling':'traveling',
                   'syphon':'siphon','syphons':'siphons','syphoned':'siphoned','syphoning':'siphoning',
                   'gipsy':'gypsy','gipsies':'gypsies','moustache':'mustache','armour':'armor',
                   # CMUdict gives both surname spellings the phones R IY1 D.
                   'reid':'reed'}
COMPOUND_SPELLINGS={'dustbowl':('dust','bowl'),'mathml':('math','ml'),'dtbook':('dt','book'),
                    'cheesemaking':('cheese','making'),'cheesemaker':('cheese','maker'),
                    'cheesemakers':('cheese','makers'),'cheeseboard':('cheese','board'),
                    'cheeseboards':('cheese','boards'),'cheesemonger':('cheese','monger'),
                    'cheesemongers':('cheese','mongers'),
                    'textbox':('text','box'),'textboxes':('text','boxes'),
                    'shortname':('short','name'),'shortnames':('short','names'),
                    'reflog':('ref','log'),'reflogs':('ref','logs'),
                    'wordstar':('word','star'),'touchtypable':('touch','typable'),
                    'filename':('file','name'),'dockhand':('dock','hand'),
                    'dockhands':('dock','hands'),'stonemason':('stone','mason'),
                    'stonemasons':('stone','masons'),
                    'everybody':('every','body'),"everybody's":('every',"body's"),
                    'today':('to','day'),'tomorrow':('to','morrow'),'forever':('for','ever'),
                    'daresay':('dare','say'),'onto':('on','to'),'someday':('some','day'),
                    'goodbye':('good','bye'),'goldfish':('gold','fish'),
                    'sandpit':('sand','pit'),'gatehouse':('gate','house')}
# Normalize productive verb suffixes, including prefixes, without collapsing
# short roots such as prise/prize, rise or seize into different words.
OUR_STEMS = frozenset(('colour','flavour','labour','neighbour','favour','honour','humour',
                      'savour','odour','parlour','armour','behaviour'))
SPELLING_SUFFIX = re.compile(r'(?P<stem>[a-z]+?)(?P<suffix>isations?|ising|ised|ises?|ization(?:s)?|izing|ized|izes?)$')


def spelling_token(token):
    if token in SPELLING_VARIANTS:
        return SPELLING_VARIANTS[token]
    if match := SPELLING_SUFFIX.fullmatch(token):
        stem = match['stem']
        if len(stem)>=4:
            return stem+match['suffix'].replace('is','iz',1)
    for stem in OUR_STEMS:
        if token.startswith(stem) and token[len(stem):] in ('','s','ed','ing','able','ably','ite','ites','y'):
            return stem.replace('our','or')+token[len(stem):]
    return {'learnt':'learned','dreamt':'dreamed','spelt':'spelled','spoilt':'spoiled'}.get(token,token)
ORDINALS={word:i for i,word in enumerate(['zeroth','first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth','eleventh','twelfth','thirteenth','fourteenth','fifteenth','sixteenth','seventeenth','eighteenth','nineteenth','twentieth'])}
ORDINALS.update(thirtieth=30,fortieth=40,fiftieth=50,sixtieth=60,seventieth=70,eightieth=80,ninetieth=90)
SCALES={'thousand':1000,'million':10**6,'billion':10**9}
UNPARSED_SCALES={'hundred',*SCALES,'trillion','quadrillion','quintillion','sextillion','septillion','octillion','nonillion','decillion'}
FRACTIONS={'half','halves','quarter','quarters',*(word for word in ORDINALS if 3<=ORDINALS[word]<=20),*(word+'s' for word in ORDINALS if 3<=ORDINALS[word]<=20)}
MONTH_LIMITS={name.lower():monthrange(2000,index)[1] for index,name in enumerate(MONTHS) if name}
LITERAL_DIGIT_RUN=re.compile(
    r'\b((?:dollar|euro|pound) sign)\s*,?\s+followed by\s+'
    r'([3-9]|1[012]|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+'
    r'([0-9][’\']?s|zero(?:e)?s|ones|twos|threes|fours|fives|sixes|sevens|eights|nines)\b',re.I)
DIGIT_PLURALS={'zeroes':'0','sixes':'6',**{word+'s':str(i) for i,word in enumerate(SMALL[:10])}}
PRINTED_AMOUNT=r'(?:[1-9][0-9]{0,2}(?:,[0-9]{3}){1,3}|[0-9]{1,12})(?:\.[0-9]{1,12})?'
PRINTED_CURRENCY=re.compile(rf'(?<![\w$£€¥])([+−-]?)([£¥])[ \t]*({PRINTED_AMOUNT})(?!\w|[.,][0-9]|[$£€¥])')
PRINTED_PRICE=re.compile(
    rf'(?<![\w./$£€¥])([+−-]?)([$£€])[ \t]*({PRINTED_AMOUNT})'
    rf'(?:[ \t]+({"|".join(SCALE_WORDS)}))?(?!\w|[.,][0-9]|[$£€¥])',re.I)
GLUED_DOLLAR=re.compile(rf'(?<=[^\W\d_])\$[ \t]*{PRINTED_AMOUNT}(?!\w|[.,][0-9]|[$£€¥])')
DOLLAR_BEFORE_YEN=re.compile(rf'(?<![\w$£€¥])\$[ \t]*({PRINTED_AMOUNT})(?=[ \t]+yen\b)',re.I)
ELAPSED_PAIR=re.compile(r'(\belapsed?[ \t]+time[ \t]*[:,]?[ \t]+)([0-9]{1,3})[.:]([0-5][0-9])(?!\w|[.:][0-9])',re.I)
ISBN=re.compile(r'\bisbn(?:-1[03])?[\s:]+((?:[0-9][ -]?){9,12}[0-9x])(?!\w|[ -][0-9])',re.I)
REVISION_VALUE=r'(?=[0-9a-f]{0,39}[0-9])(?=[0-9a-f]{0,39}[a-f])[0-9a-f]{7,40}(?![\w-])'
REVISION_ID=re.compile(rf'\brevision[ \t]+({REVISION_VALUE})',re.I)
COMPARISON_LEX=re.compile(rf'(?P<revision>(?<=\brevision ){REVISION_VALUE})|{LEX.pattern}')
EBOOK=re.compile(r'\be[-‐‑]book\b',re.I)
AMENDMENT_LABEL=re.compile(r'([\[(](?i:amendment)[ \t]+)([IVXLCDM]{1,15})(?=[ \t]*(?:[\])]|[-–—][ \t]+))')
YEAR_TEXT=re.compile(r'(?<!\w)(?:1[1-9]|20)\d{2}s?(?!\w)',re.I)
YEAR_PREFIX='|'.join(SMALL[11:20]+['twenty'])
YEAR_TENS=('twenty','thirty','forty','fifty','sixty','seventy','eighty','ninety')
YEAR_DECADES=('twenties','thirties','forties','fifties','sixties','seventies','eighties','nineties')
LEVEL_DECADES={word:10*index for index,word in enumerate(YEAR_DECADES,2)}
SPOKEN_RANKING_DECADE=re.compile(
    rf"(?P<prefix>\b(?:levels?|top)[ \t]+)(?P<decade>{'|'.join(LEVEL_DECADES)})(?![\w'’\-])",re.I)
PLURAL_CARDINAL_WORDS = {
    **LEVEL_DECADES,
    **{word+'s':value for word,value in SMALL_VALUES.items() if 10 <= value < 20},
    **{f'{tens} {digit}':value+int(last)
       for tens,value in TENS_VALUES.items() for digit,last in DIGIT_PLURALS.items() if last!='0'},
}
PLURAL_NUMBER_WORDS = '|'.join(PLURAL_CARDINAL_WORDS).replace(' ',r'(?:[ \t]+|[-‐‑])')
PLURAL_NUMBER = re.compile(
    r"(?:(?<![\w+−./\\\-‐‑])|(?<=\bmid[-‐‑])|(?<=\bsub[-‐‑]))"
    rf"(?:(?P<written>[1-9][0-9])['’]?s|(?P<spoken>(?i:{PLURAL_NUMBER_WORDS})))"
    r"(?![\w'’+/\-‐‑\\]|[.,][0-9])")
PLURAL_NUMBER_CUE = re.compile(
    r'\b(?:the|their|his|her|my|your|our|its|few|both|early|mid|late|low|high|top|levels?|ranks?)'
    r'(?:[ \t]+sub)?[ \t\-‐‑]*\Z',re.I)
PLURAL_NUMBER_LIST = re.compile(r'(?:[ \t]*,[ \t]*(?:(?:and|or)[ \t]+)?|[ \t]+(?:and|or|to)[ \t]+)',re.I)
DURATION_AFTER_NUMBER = re.compile(r'[ \t]+(?:delays?|intervals?|pauses?|timeouts?|timers?|waits?)\b',re.I)
YEAR_ONES='|'.join(SMALL[1:10])
YEAR_TAIL='|'.join(SMALL[10:20])+r'|(?:'+ '|'.join(YEAR_TENS)+r')(?:[ -]+(?:'+YEAR_ONES+r'))?|oh[ -]+(?:'+YEAR_ONES+r')'
SPOKEN_YEAR=re.compile(r'\b('+YEAR_PREFIX+r')[ -]+('+ '|'.join(YEAR_DECADES)+r'|'+YEAR_TAIL+r')\b',re.I)
DOMAIN_START=r'(?<![\w@.])'
DOMAIN_END=r'(?![\w-]|\.[a-z0-9])'
WWW_DOMAIN=re.compile(DOMAIN_START+r'www\.(?:[a-z0-9-]+\.){1,6}[a-z]{2,20}'+DOMAIN_END,re.I)
WRITTEN_EMAIL=re.compile(EMAIL_HEAD+r'(?:[a-z0-9-]+\.)+[a-z]{2,20}'+DOMAIN_END,re.I)
FILENAME_START = r'(?<![\w@./\\:+-])'
FILENAME_END = r'(?![\w@/\\+-]|\.[\w.]|:[0-9]|[?#][\w=])'
WRITTEN_FILENAME = re.compile(FILENAME_START+r'([a-z0-9_-]+(?:\.[a-z0-9_-]+)*)\.([a-z0-9]{2,8})'+FILENAME_END,re.I)
SPLIT_FILENAME_LABEL = re.compile(r'\bfile[ \t]+name\W*\Z',re.I)
SPOKEN_PADDED_CODE=re.compile(r'\bzero(?:[ \t]+(?:'+'|'.join(SMALL[:10])+r')){1,7}\b',re.I)
PRINTED_PADDED_CODE=re.compile(r'(?<![\w/.:+−-])0[0-9]{1,7}(?![\w/:-]|\.\d)')
SPOKEN_DIGIT='(?:'+'|'.join(SMALL[:10])+')'
SPOKEN_CODE_PAIR=re.compile(
    rf'\b({SPOKEN_DIGIT}(?: {SPOKEN_DIGIT}){{0,3}}) ([A-Z](?: [A-Z]){{1,5}}), '
    rf'({SPOKEN_DIGIT}(?: {SPOKEN_DIGIT}){{1,7}}), (and|or) '
    rf'({SPOKEN_DIGIT}(?: {SPOKEN_DIGIT}){{1,7}})\b')
CODENAME_LABEL = r'(?i:\bcodename(?:d)?)(?:[ \t]*:[ \t]*|[ \t]+)'
CODENAME_END = r"(?![\w/'’‑–—-]|[.:,][0-9])"
COMPACT_CODENAME = re.compile(CODENAME_LABEL+r'(?P<code>[A-Z]{2,8}[0-9]{1,9})'+CODENAME_END)
SPLIT_CODENAME = re.compile(CODENAME_LABEL+r'(?P<letters>[A-Za-z]{2,8})[ \t]+'
                            r'(?P<digits>[0-9]{1,9})'+CODENAME_END)
LETTER_NUMBER_START = r'(?<![\w/.+−-])'
PRINTED_LETTER_NUMBER = re.compile(LETTER_NUMBER_START+r'[A-Z][0-9]'+CODENAME_END)
SPLIT_LETTER_NUMBER = re.compile(LETTER_NUMBER_START+rf'(?P<letter>[A-Z])[ \t]+'
                                  rf'(?P<number>[0-9]|{SPOKEN_DIGIT})'+CODENAME_END,re.I)
SYSTEM_NAME = re.compile(r'\bSymPy\b')
DIALECT_FORMS = {
    'alvays': 'always', 'bloo': 'blew', 'bordy': 'body', 'chust': 'just',
    'coom': 'come', "dat's": "that's", 'dey': 'they', "dere's": "there's",
    'haff': 'have', 'joo': 'you', 'noos': 'news', 'orl': 'all',
    'tinking': 'thinking', 'troo': 'true', 've': 'we', 'vorks': 'works',
    'vy': 'why', "yoo'd": "you'd",
}
DIALECT_CONTEXT_FORMS = {'de': ('the',), 'ja': ('yeah', 'yah', 'ya'), 'ya': ('yeah', 'yah')}
LEGACY_POSSESSIVE = re.compile(r"(?<=[A-Za-z])\u0313(?=[sS](?!\w))")
APOSTROPHE_S = re.compile(r"(?P<stem>[a-z]{2,})(?P<mark>['’]?)s", re.I)
DOTTED_US = re.compile(r'(?<![\w.])U\.S\.(?!\w)')
PERIODLESS_HONORIFIC = re.compile(r'(?<![\w.@/\-])(?:mr|mrs|dr)(?=\s)',re.I)
SECONDS_MERIDIEM = re.compile(r'(\bseconds?[ \t]+)([AP])[. \t]+M\.?(?!\w)',re.I)
SHA_LABEL = re.compile(r'(?<!\w)sha[-‐‑– \t]?(1|2|3(?:-(?:224|256|384|512))?|224|256|384|512(?:/(?:224|256))?)'
                       r'(s?)(?!\w|[-/][0-9])',re.I)
SPOKEN_SHA_FAMILY = re.compile(r'(?<!\w)SHA[ \t]+(one|two|three)(s?)(?!\w|[/-][0-9])')
PRINTED_PERCENT = re.compile(r'(?<=[0-9])[ \t]*%(?![\w%]|[ \t]*[+−-]?[0-9])')
SPOKEN_PERCENT = re.compile(r'\bper[ \t]+cent\b',re.I)
SPOKEN_PARENTHESIS = re.compile(r'\b(open|close)[ \t]+parentheses\b',re.I)


def isbn_notation(text):
    def joined(match):
        digits = re.sub(r'[ -]','',match[1])
        canonical = re.fullmatch(r'(?:[0-9]{13}|[0-9]{9}[0-9x])',digits,re.I)
        if canonical:
            return match[0][:match.start(1)-match.start()]+digits
        return match[0]

    return ISBN.sub(joined,text)


def word_context(text,start,end):
    def adjacent(value,last):
        items = LEX.findall(value)
        return re.sub(r'\W','',items[-1 if last else 0]).casefold() if items else ''

    return adjacent(text[max(0,start-90):start],True),adjacent(text[end:end+90],False)


def colloquial_phrase_observation(expected, observed, *, brief_negation_evidence=None):
    """Match a supported spoken reduction at the same printed phrase."""
    def sites(text):
        for match in COLLOQUIAL_PHRASE.finditer(text):
            start,end = match.span()
            if match.lastgroup=='prospective' and (
                    not PROSPECTIVE_AUXILIARY.search(text,max(0,start-50),start)
                    or not PROSPECTIVE_VERB.match(text,end)):
                continue
            if match.lastgroup=='brief_negation' and (
                    not BRIEF_NEGATION_START.search(text,max(0,start-32),start)
                    or not BRIEF_NEGATION_END.match(text,end)):
                continue
            if match.lastgroup=='additive' and not ADVERB_END.match(text,end):
                continue
            if any(anchor := word_context(text,start,end)) or match.lastgroup=='brief_negation':
                yield (match.lastgroup,anchor),match

    planned = list(sites(expected))
    if not planned:
        return observed
    received = list(sites(observed))
    source_counts = Counter(site for site,_ in planned)
    heard_counts = Counter(site for site,_ in received)
    spellings = {site:match[0] for site,match in planned if source_counts[site]==1
                 and (site[0]!='additive' or match[0]=='too')}
    for site,match in reversed(received):
        if heard_counts[site]==1 and (printed := spellings.get(site)):
            if (brief_negation_evidence is not None and site[0]=='brief_negation'
                    and (printed.casefold()=='dunno')!=(match[0].casefold()=='dunno')):
                brief_negation_evidence.setdefault('reductions',[]).append({
                    'printed':printed,'observed':match[0],'neighbors':site[1]})
            observed = observed[:match.start()]+printed+observed[match.end():]
    return observed


def plural_number_observation(expected,observed):
    """Recover the same plural value at the corresponding printed site."""
    sources = []
    for match in PLURAL_NUMBER.finditer(expected):
        start,end = match.span()
        if not match['written'] or DURATION_AFTER_NUMBER.match(expected,end):
            continue
        following_list = sources and PLURAL_NUMBER_LIST.fullmatch(expected[sources[-1].end():start])
        if following_list or PLURAL_NUMBER_CUE.search(expected[max(0,start-90):start]):
            sources.append(match)
    if not sources:
        return observed

    def value(match):
        return int(match['written']) if match['written'] else PLURAL_CARDINAL_WORDS[
            re.sub(r'[ \t\-‐‑]+',' ',match['spoken'].casefold())]

    def context(text,match):
        # Adjacent plural numbers can also appear in different notation.
        def marker(neighbor):
            return f'pluralnumber{value(neighbor)}'

        left = PLURAL_NUMBER.sub(marker,text[max(0,match.start()-90):match.start()])
        right = PLURAL_NUMBER.sub(marker,text[match.end():match.end()+90])
        return word_context(left+' '+right,len(left),len(left)+1)

    intended = {}
    for match in sources:
        neighbors = context(expected,match)
        if any(neighbors):
            intended.setdefault((value(match),neighbors),set()).add(match[0])

    def recover(match):
        forms = intended.get((value(match),context(observed,match)),())
        return next(iter(forms)) if len(forms)==1 else match[0]

    return PLURAL_NUMBER.sub(recover,observed)


def roman_part_observation(expected,observed):
    """Read an observed number as the same printed part or ability tier."""
    transcribed = TRANSCRIBED_CHAPTER_PART.search(observed)
    if transcribed and (value:=roman(transcribed['roman'])):
        cardinal_words = decimal(str(value))
        if re.search(rf'\bpart[ \t]+(?:{cardinal_words}|{value})[ .!?\t]*\Z',expected,re.I):
            start,end = transcribed.span('roman')
            observed = observed[:start]+cardinal_words+observed[end:]
    intended = {}
    heading = HEADING_PART.match(expected)
    # Only the final part of a numbered heading can be rendered as
    # "the second" etc. Preserve the title, chapter number and any extra words.
    if heading and heading.end()==len(expected.rstrip()):
        suffix = re.search(r'\bthe[ \t]+([a-z]+)[.!? \t]*\Z',observed,re.I)
        if (suffix and (value:=roman(heading['roman'])) and value<=20
                and ORDINALS.get(suffix[1].casefold())==value
                and word_context(expected,*heading.span('roman'))==word_context(observed,*suffix.span())):
            observed = observed[:suffix.start()]+heading['roman']+observed[suffix.end(1):]
    ranks = tuple(RANK_PART.finditer(expected))
    for match in (*((heading,) if heading else ()),*ranks,
                  *ABILITY_PART.finditer(expected),*RARITY_PART.finditer(expected),
                  *TITLE_TIER_PART.finditer(expected)):
        label = match['roman']
        if (value:=roman(label)) and 1<=value<=20:
            context = word_context(expected,*match.span('roman'))
            intended.setdefault((value,context),set()).add(label)
    if not intended:
        return observed

    def lead(text, point):
        match = RANK_LEAD.search(text[max(0,point-90):point])
        return tuple(word.casefold() for word in match.groups()) if match else None

    # A unique explicit tier or stage still identifies its number when the
    # reader changes the word immediately after it. Keep that word in review.
    source_leads = Counter(lead(expected,match.start('roman')) for match in ranks)
    alternate = {}
    if source_leads.keys()-{None}:
        heard_leads = Counter(lead(observed,match.start()) for match in OBSERVED_PART.finditer(observed))
        for match in ranks:
            label = match['roman']
            value = roman(label)
            anchor = lead(expected,match.start('roman'))
            if anchor and value and 1<value<=20 and source_leads[anchor]==heard_leads[anchor]==1:
                alternate[value,anchor] = label

    def part(match):
        value = PART_NUMBERS[match[0].casefold()]
        forms = intended.get((value,word_context(observed,*match.span())),())
        if len(forms)==1:
            return next(iter(forms))
        return alternate.get((value,lead(observed,match.start())),match[0]) if alternate else match[0]

    return OBSERVED_PART.sub(part,observed)


def roman_rank_observation(expected,observed):
    """Resolve either decimal or Roman rank notation at the same reading site."""
    levels = {}
    for pattern in (ROMAN_LEVEL_WORD,TERMINAL_ROMAN_LEVEL):
        for match in pattern.finditer(expected):
            label = match['roman']
            if (value:=roman(label)) and value in PART_NUMBERS.values():
                neighbors = word_context(expected,*match.span('roman'))
                levels.setdefault((value,neighbors),set()).add(label)
    ranks = {(int(m['value']),word_context(expected,*m.span('value')))
             for m in RANK_CARDINAL.finditer(expected)}

    def to_roman(match):
        value = PART_NUMBERS[match[0].casefold()]
        forms = levels.get((value,word_context(observed,*match.span())),())
        return next(iter(forms)) if len(forms)==1 else match[0]

    if levels:
        observed = OBSERVED_PART.sub(to_roman,observed)
    if not ranks:
        return observed

    def to_decimal(match):
        value = roman(match['roman'])
        span = match.span('roman')
        if (value,word_context(observed,*span)) in ranks:
            return match[0][:span[0]-match.start()]+str(value)
        return match[0]

    return TRANSCRIBED_RANK.sub(to_decimal,observed)


def saint_place_observation(expected,observed):
    pattern = re.compile(r"\b(?P<saint>Saint|St\.?)\s+(?P<name>[A-Z][a-z]+)\b")
    intended = {word_context(expected,*match.span('saint')):match['saint']
                for match in pattern.finditer(expected)
                if not re.search(r'\b[0-9]+\s+\S+\s*$',expected[:match.start()])}
    return re.sub(r'\b(?:Saint|St\.?)(?=\s+[A-Za-z])',
                  lambda match:intended.get(word_context(observed,*match.span()),match[0]),
                  observed,flags=re.I)


def compound_observation(expected,observed,protected_compounds=()):
    intended={}
    for match in COMPOUND_FORMS.finditer(expected):
        neighbors=word_context(expected,*match.span())
        if any(neighbors) or match.lastgroup=='acknowledgment':
            intended.setdefault((match.lastgroup,neighbors),set()).add(match[0].casefold())
    def match_form(match):
        forms=intended.get((match.lastgroup,word_context(observed,*match.span())),())
        return next(iter(forms)) if len(forms)==1 and match[0].casefold() not in forms else match[0]

    observed = COMPOUND_FORMS.sub(match_form,observed) if intended else observed
    written = list(LEX.finditer(expected))
    heard = list(LEX.finditer(observed))
    reference = [spelling_token(row[0].casefold()) for row in written]
    transcript = [spelling_token(row[0].casefold()) for row in heard]
    edits = SequenceMatcher(None,reference,transcript,autojunk=False).get_opcodes()
    replacements = []
    for index,(operation,a,b,c,d) in enumerate(edits):
        if operation!='replace' or sorted((b-a,d-c))!=[1,2]:
            continue
        left,right = edits[index-1] if index else None,edits[index+1] if index+1<len(edits) else None
        if not ((a==c==0 or left and left[0]=='equal') and
                (b==len(reference) and d==len(transcript) or right and right[0]=='equal')):
            continue
        tokens = reference[a:b]+transcript[c:d]
        joined = ''.join(reference[a:b])
        if (not all(word.isalpha() for word in tokens) or
                any(len(word)<3 for word in tokens) or 'the' in tokens or
                joined in protected_compounds or
                b-a==2 and all(row[0].istitle() for row in written[a:b]) or
                # Only the authored compound can explain this apparent negation.
                (reference[a:b]!=['nevermore'] and any(word in ('not','no','never','can','cannot') for word in tokens))
                or ''.join(reference[a:b])!=''.join(transcript[c:d])):
            continue
        first,last = written[a].start(),written[b-1].end()
        start,end = heard[c].start(),heard[d-1].end()
        if (re.search(r'[/\\@:]|(?<=\w)\.(?=\w)',
                      expected[max(0,first-1):last+2]+' '+observed[max(0,start-1):end+2])
                or any(not expected[written[i].end():written[i+1].start()].isspace() for i in range(a,b-1))
                or any(not observed[heard[i].end():heard[i+1].start()].isspace() for i in range(c,d-1))):
            continue
        if any(word in ('nowhere','apart','into','onto','maybe','already','anymore',
                        'onramp','bigwig','tonight','lookout') for word in tokens):
            continue
        replacements.append((start,end,expected[first:last]))
    for start,end,reading in reversed(replacements):
        observed = observed[:start]+reading+observed[end:]
    return observed


def reporting_adverb_observation(expected,observed):
    sites = {word_context(expected,*match.span('adverb')) for match in HOARSE_REPORT.finditer(expected)}
    if not sites or not HORSLEY.search(observed):
        return observed
    candidate = HORSLEY.sub(lambda match:'hoarsely' if word_context(observed,*match.span()) in sites
                            else match[0],observed)
    return candidate if candidate!=observed and comparison_tokens(candidate)==comparison_tokens(expected) else observed


def contextual_years(expected,observed):
    written = {}
    for match in YEAR_TEXT.finditer(expected):
        context = word_context(expected,*match.span())
        if any(context):
            written.setdefault(match[0].lower(),set()).add(context)
    if not written:
        return observed

    def year(match):
        first,second = match[1].lower(),match[2].lower()
        century = TENS_VALUES.get(first) or SMALL_VALUES.get(first)
        if second in YEAR_DECADES:
            year = f'{century}{20+10*YEAR_DECADES.index(second):02d}s'
        else:
            parts = second.replace('-',' ').split()
            value = sum(TENS_VALUES.get(part,SMALL_VALUES.get(part,0)) for part in parts)
            year = f'{century}{value:02d}'
        context = word_context(observed,*match.span())
        return year if context in written.get(year,()) else match[0]

    return SPOKEN_YEAR.sub(year,observed)


def contextual_masked_years(expected,observed):
    def site(text,match):
        month=MASKED_YEAR_MONTH.search(text[max(0,match.start()-72):match.start()])
        return (month[1].lower(),word_context(text,*match.span())[1]) if month else None

    intended={(key,match[0].lower()) for match in MASKED_YEAR_WORDS.finditer(expected)
              if (key:=site(expected,match)) is not None}
    if not intended:
        return observed

    def match_prefix(match):
        prefix=match['prefix'] or f'{match["century"]}{MASKED_YEAR_DECADES[match["decade"].lower()]}'
        words=masked_year_words(prefix)
        return words if (site(observed,match),words) in intended else match[0]

    return MASKED_YEAR_TRANSCRIPT.sub(match_prefix,observed)


def domain_notation(expected,observed):
    separator = r'(?:\s*\.\s*|\s+(?:dot\s+)?)'
    for spelling in dict.fromkeys(WWW_DOMAIN.findall(expected)):
        # Recognizers sometimes separate the letters and digits inside a domain
        # label. Recover precisely the printed spelling, including leading zeros.
        labels = [r'\s*'.join(map(re.escape,re.findall(r'[a-z]+|[0-9]+|-',label,re.I)))
                  for label in spelling.split('.')]
        observed = re.sub(DOMAIN_START+separator.join(labels)+DOMAIN_END,lambda _:spelling,observed,flags=re.I)
    return observed


def email_notation(expected,observed):
    dot = r'(?:\.|[ \t]+dot[ \t]+)'
    equal_at = r'(?:@|[ \t]+at[ \t]+)'
    for address in dict.fromkeys(WRITTEN_EMAIL.findall(expected)):
        local,host = address.split('@',1)
        parts = lambda part: dot.join(map(re.escape,part.split('.')))
        spoken = r'(?<![\w@.+-])'+parts(local)+equal_at+parts(host)+DOMAIN_END
        sites = {word_context(expected,*match.span()) for match in re.finditer(re.escape(address),expected)}
        observed = re.sub(spoken,lambda match:address if word_context(observed,*match.span()) in sites else match[0],
                          observed,flags=re.I)
    return observed


def filename_notation(expected, observed):
    """Read a compact transcript spelling back as its exact planned filename."""
    if ' dot ' not in expected.casefold():
        return observed

    def context_at(text, start, end):
        left, right = word_context(text, start, end)
        if left == 'name' and SPLIT_FILENAME_LABEL.search(text[max(0, start-90):start]):
            left = 'filename'
        return left, right

    def exact_spelling(match):
        stem, extension = match.groups()
        spelled = r'[ \t]+'.join(map(re.escape, (stem, 'dot', *extension)))
        pattern = FILENAME_START + spelled + FILENAME_END
        context = context_at(observed, *match.span())
        for site in re.finditer(pattern, expected, re.I):
            if context_at(expected, *site.span()) == context:
                return site[0]
        return match[0]

    return WRITTEN_FILENAME.sub(exact_spelling, observed)


def dialect_spelling_matches(reference, index, observed):
    printed = reference[index]
    if printed in DIALECT_CONTEXT_FORMS:
        return observed in DIALECT_CONTEXT_FORMS[printed]
    if DIALECT_FORMS.get(printed) != observed:
        return False
    before = reference[index-1] if index else ''
    after = reference[index+1] if index+1<len(reference) else ''
    # These spellings can also represent the word half or a ringing sound.
    if printed == 'haff':
        return before in ('alvays', 'always', 'better') or (
            after == 'to' and before in ('dey', 'he', 'i', 'she', 'they', 've', 'we', 'yoo', 'you'))
    if printed == 'tinking':
        return before == 'stop' and after == 'about'
    return True


LEXICAL_HOMOPHONES = {left:right for pair in (
    # Each member has one identical reading in CMUdict 74790861.
    ('axe','ax'),('beetles','beatles'),('bite','bight'),('boar','bore'),('grizzly','grisly'),
    ('hoard','horde'),('hoards','hordes'),('motes','moats'),('roc','rock'),
    ('ranker','rancor'),('raze','raise'),
    ('soul','sole'),('steel','steal'),('sync','sink'),('threw','through'),('vise','vice'),
    # Cambridge gives the same stem pronunciation for meet and mete.
    ('meting','meeting'),
    # Bite and bight retain the same voiceless plural ending.
    ('bites','bights'),
) for left,right in (pair,pair[::-1])}
RANK_LETTER_SPELLINGS = {'C':{'sea','see'},'D':{'dee'}}
HYPHENATED_RANKED = re.compile(r'[-‐‑](?i:ranked)\b')
OPENING_HESITATION = re.compile(
    r"^[ \t\"'“‘«…]*(?:\.{3}[ \t]*)?(?P<sound>(?i:uhh+|err+))(?=[ \t]*(?:…|\.{3}|[—–]))")
QUOTED_SENTENCE_HESITATION = re.compile(
    r"[.!?][ \t]+(?P<sound>(?i:uhh+))(?=[ \t]*,[ \t]+[a-z])")
HESITATION_CLAUSE_OPENERS = {"i","i'm","i've","he","he's","it","it's","she","she's","they",
                             "they're","we","we're","you","you're","there","there's"}


def standalone_word(text, match):
    sides = text[match.start()-1:match.start()] if match.start() else '',text[match.end():match.end()+1]
    return not any(char and (char.isalnum() or char in "_/@+-‐‑") for char in sides)


def homophone_sites(expected, observed, expected_words, heard_words, reference, heard, roles):
    rank_offsets = (set(letter_rank_offsets(expected))
                    if RANK_LETTER_SPELLINGS.keys() & {match[0] for match in expected_words} else set())
    protected = {word for name in roles for word in words(name)}
    for index,(printed,recognized) in enumerate(zip(reference,heard)):
        source,recovered = expected_words[index],heard_words[index]
        # The /diː/ spelling "de-" can represent the printed D only when
        # both readings join it to "ranked". De- is also a productive prefix.
        joined_d_rank = (source[0]=='D' and recognized=='de'
                         and HYPHENATED_RANKED.match(expected,source.end())
                         and HYPHENATED_RANKED.match(observed,recovered.end()))
        rank = source.start() in rank_offsets and (
            recognized in RANK_LETTER_SPELLINGS.get(source[0],()) or joined_d_rank)
        # The past tense of win and written-out one share a pronunciation.
        # Keep name and currency contexts in the review.
        before = reference[index-1] if index else ''
        win_homophone = (source[0]=='won' and recognized=='one' and before
                         and before not in ('korean','the')
                         and not quantities(comparison_tokens(' '.join(reference[max(0,index-5):index]))[-1:]))
        same_sound = ((LEXICAL_HOMOPHONES.get(printed)==recognized or win_homophone) and printed not in protected
                      and recognized not in protected and standalone_word(expected,source)
                      and standalone_word(observed,recovered))
        if not (rank or same_sound):
            continue
        start = max(0,index-1)
        if (reference[start:index]==heard[start:index] and reference[index+1:index+2]==heard[index+1:index+2]
                and len(reference)>1):
            yield index


def name_sites_with_have_contractions(reference, heard, spellings, competing_name):
    """Map a dictionary name site through an already supported contraction."""
    def expand(tokens):
        result,positions = [],[]
        for token in tokens:
            positions.append(len(result))
            result.extend(HAVE_CONTRACTIONS.get(token,(token,)))
        return result,positions

    left,left_positions = expand(reference)
    right,right_positions = expand(heard)
    observation_index = {position:index for index,position in enumerate(right_positions)}
    candidates = {}
    for index,other,name in spellings:
        position = left_positions[index]
        observed = observation_index.get(position)
        if observed is not None and heard[observed]==other and not competing_name(name,other):
            candidates[position] = (index,observed)
    if not candidates or not any(a==b for a,b in zip(left,right)):
        return []
    return [candidates[position] for position in stable_replacement_sites(left,right,candidates)]


def source_spelling_observation(expected, observed, name_roles=None):
    """Resolve known phonetic renderings only at their printed word sites."""
    from .dialogue_analysis import quotations

    def surface(match):
        return match[0].lower().replace('’', "'")

    expected_words = list(SOURCE_WORD.finditer(expected))
    heard_words = list(SOURCE_WORD.finditer(observed))
    reference = list(map(surface, expected_words))
    heard = list(map(surface, heard_words))
    if reference == heard:
        return observed
    roles = pronunciation_roles(name_roles or {})
    def competing_name(name, other):
        left, right = (roles.get(form.removesuffix("'s")) for form in (name,other))
        return left and right and left!=right

    spellings = name_observation_spellings(expected)
    candidates = {i for i, other, name in spellings
                  if i < len(heard) and heard[i] == other
                  and not competing_name(name,other)}
    candidates.update(i for i,other,_ in masked_letter_spellings(expected)
                      if i<len(heard) and heard[i]==other)
    if len(reference)>1 and heard and (pause:=OPENING_HESITATION.match(expected)):
        sound = pause['sound'].lower()
        if ((sound.startswith('uh') and heard[0]=='uh')
                or (sound.startswith('er') and heard[0]=='er' and reference[1] in HESITATION_CLAUSE_OPENERS)):
            candidates.add(0)
    if len(reference)>2 and 'uh' in heard:
        for quote in quotations(expected).quotations:
            for pause in QUOTED_SENTENCE_HESITATION.finditer(expected,quote.start+1,quote.end):
                start,end = pause.span('sound')
                for index,word in enumerate(expected_words):
                    if (word.span()==(start,end) and index<len(heard) and heard[index]=='uh'
                            and reference[index] not in roles and 'uh' not in roles):
                        candidates.add(index)
    if ('won' in reference or LEXICAL_HOMOPHONES.keys() & set(reference)
            or any(match[0] in RANK_LETTER_SPELLINGS for match in expected_words)):
        candidates.update(homophone_sites(expected,observed,expected_words,heard_words,reference,heard,roles))
    if DIALECT_FORMS.keys() & set(reference):
        for quote in quotations(expected).quotations:
            sites = [i for i, match in enumerate(expected_words)
                     if quote.start < match.start() and match.end() < quote.end]
            # Accept written dialect evidence inside one printed quotation.
            # A lone spelling also occurs in names, headings and other languages.
            if len(DIALECT_FORMS.keys() & {reference[i] for i in sites}) < 2:
                continue
            candidates.update(i for i in sites if i < len(heard)
                              and dialect_spelling_matches(reference, i, heard[i]))
    replacements = {}
    if candidates and any(a == b for a, b in zip(reference, heard)):
        replacements.update((i,i) for i in stable_replacement_sites(reference,heard,candidates))
    if spellings and any(word in HAVE_CONTRACTIONS for word in reference+heard):
        for printed,transcribed in name_sites_with_have_contractions(reference,heard,spellings,competing_name):
            replacements.setdefault(transcribed,printed)
    for transcribed,printed in sorted(replacements.items(),reverse=True):
        start, end = heard_words[transcribed].span()
        observed = observed[:start] + expected_words[printed][0] + observed[end:]
    return observed


def name_observation(expected, observed, name_roles=None):
    contexts = {context for match in SYSTEM_NAME.finditer(expected)
                if any(context := word_context(expected, *match.span()))}
    if contexts:
        observed = re.sub(r'\bsimpy\b', lambda match: 'SymPy' if
                          word_context(observed, *match.span()) in contexts else match[0], observed, flags=re.I)
    return source_spelling_observation(expected, observed, name_roles)


def honorific_observation(expected, observed):
    """Match a recognizer's abbreviated title before the same printed name."""
    if not PERIODLESS_HONORIFIC.search(observed):
        return observed

    written = list(LEX.finditer(expected))
    spoken = list(LEX.finditer(observed))
    reference = [match[0].casefold().replace('’',"'") for match in written]
    heard = [match[0].casefold().replace('’',"'") for match in spoken]
    candidates = set()
    for index,(title,other) in enumerate(zip(written[:-1],spoken[:-1])):
        if (OBSERVED_TITLES.get(heard[index]) != reference[index]
                or reference[index+1] != heard[index+1]
                or not PERIODLESS_HONORIFIC.match(observed,other.start())):
            continue
        name = written[index+1]
        if (len(name[0])>1 and name[0][0].isupper()
                and expected[title.end():name.start()].isspace()
                and observed[other.end():spoken[index+1].start()].isspace()):
            candidates.add(index)
    if candidates:
        for index in sorted(stable_replacement_sites(reference,heard,candidates),reverse=True):
            start,end = spoken[index].span()
            observed = observed[:start]+written[index][0]+observed[end:]
    return observed


def apostrophe_s_observation(expected, observed):
    """Match a written apostrophe at the same spoken stem and s suffix."""
    expected = LEGACY_POSSESSIVE.sub("'", expected)
    if not any(mark in expected or mark in observed for mark in ("'", '’')):
        return observed
    spellings = {}
    for token in LEX.finditer(expected):
        suffix = APOSTROPHE_S.fullmatch(token[0])
        if suffix and any(context := word_context(expected, *token.span())):
            key = (suffix['stem'].lower(), context)
            spellings.setdefault(key, {})[bool(suffix['mark'])] = token[0]

    def match_spelling(token):
        suffix = APOSTROPHE_S.fullmatch(token[0])
        if suffix:
            key = (suffix['stem'].lower(), word_context(observed, *token.span()))
            forms = spellings.get(key, {})
            if len(forms) == 1:
                return forms.get(not bool(suffix['mark']), token[0])
        return token[0]

    return LEX.sub(match_spelling, observed)


def code_pair_observation(expected,observed):
    def digits(words):
        return ''.join(str(SMALL_VALUES[word]) for word in words.split())

    for match in SPOKEN_CODE_PAIR.finditer(expected):
        series,letters,first,join,second=match.groups()
        prefix=r'\s*'.join(letters.split())
        printed=(r'(?<![\w.+−-])'+digits(series)+r'(?:[ \t,]+)?'+prefix+
                 r'(?:[ \t]*-[ \t]*|[ \t]+)'+digits(first)+
                 r'[ \t,]+'+join+r'[ \t]+'+digits(second)+r'(?!\w|[.,:-]\d)')
        observed=re.sub(printed,lambda _:match[0],observed,flags=re.I)
    return observed


def revision_id_observation(expected, observed):
    for spelling in dict.fromkeys(REVISION_ID.findall(expected)):
        runs = re.findall(r'[0-9]+|[a-f]+',spelling,re.I)
        printed = r'(\brevision[ \t]+)' + r'[ \t]*'.join(runs) + r'(?![\w-])'
        observed = re.sub(printed,lambda match:match[1]+spelling,observed,flags=re.I)
    return observed


def codename_observation(expected, observed):
    """Recover transcript spacing at an exact labelled alphanumeric site."""
    sites = {(match['code'].casefold(),word_context(expected,*match.span('code'))[1]):match['code']
             for match in COMPACT_CODENAME.finditer(expected)}
    if not sites:
        return observed

    def join_code(match):
        right = word_context(observed,match.start('letters'),match.end('digits'))[1]
        spelling = sites.get((match['letters'].casefold()+match['digits'],right))
        if spelling:
            return match[0][:match.start('letters')-match.start()]+spelling
        return match[0]

    return SPLIT_CODENAME.sub(join_code,observed)


def letter_number_observation(expected, observed):
    """Recover the spoken letter and digit at a matching printed site."""
    sites = {}
    for match in PRINTED_LETTER_NUMBER.finditer(expected):
        context = word_context(expected,*match.span())
        if all(context):
            sites[match[0].casefold(),context] = match[0]
    if not sites:
        return observed

    def joined(match):
        number = match['number'].casefold()
        code = match['letter'].casefold()+str(SMALL_VALUES.get(number,number))
        return sites.get((code,word_context(observed,*match.span())),match[0])

    return SPLIT_LETTER_NUMBER.sub(joined,observed)


REFERENCE_LABELS = r'lines|pages|paragraphs|verses|chapters'
RANGE_WORDS = '|'.join((*SMALL, *filter(None,TENS), 'hundred', 'thousand'))
RANGE_CONNECTIVE = r'(?:(?<=hundred)|(?<=thousand)) and '
RANGE_ENDPOINT = rf'(?:[1-9][0-9]{{0,5}}|(?:{RANGE_WORDS})(?:(?:[ -]|{RANGE_CONNECTIVE})(?:{RANGE_WORDS})){{0,7}})'
REFERENCE_RANGE = re.compile(
    rf'\b(?P<label>{REFERENCE_LABELS})[ \t]+(?P<start>{RANGE_ENDPOINT})'
    rf'(?P<join>[ \t]*[-–—][ \t]*|[ \t]+(?:to|through)[ \t]+)(?P<end>{RANGE_ENDPOINT})'
    r'(?!\w|[.,:/][0-9]|[ \t]*[-–—][ \t]*[0-9])', re.I)
POINT_DIGITS = '|'.join(SMALL[:10])
PERCENTAGE_NUMBER_WORDS = RANGE_WORDS + '|million'
PERCENTAGE_ENDPOINT = (rf'(?:[0-9]{{1,9}}(?:\.[0-9]{{1,12}})?|'
                       rf'(?:{PERCENTAGE_NUMBER_WORDS})'
                       rf'(?:(?:[ -]|{RANGE_CONNECTIVE})(?:{PERCENTAGE_NUMBER_WORDS})){{0,15}}'
                       rf'(?: point(?: (?:{POINT_DIGITS})){{1,12}})?)')
SPOKEN_PERCENTAGE_RANGE = re.compile(
    rf'(?<![\w.])({PERCENTAGE_ENDPOINT})[ \t]+to[ \t]+({PERCENTAGE_ENDPOINT})'
    r'(?:[ \t]*%(?!\w)|[ \t]+per[ \t]*cent\b)', re.I)
WRITTEN_PERCENTAGE_RANGE = re.compile(
    r'(?<![\w./:@#$£€+−–-])(?<![0-9],)' + PERCENTAGE_RANGE.pattern
    + PERCENTAGE_RANGE_TAIL + r'(?!\w|[.,:/@-]\w)')
WRITTEN_CLOCK = re.compile(
    rf'(?<![\w.:/+−-])(?<![0-9],)([01]?[0-9]|2[0-3])([.:]?)([0-5][0-9])'
    rf'(?:{CLOCK_SPACE}*([AP])\.?{CLOCK_SPACE}*M)?(?!\w|[.:/][0-9])',re.I)


WRITTEN_YEAR_RANGE = re.compile(r'(?<![\w+./−-])((?:1[5-9]|20)[0-9]{2})\s*[-–—]\s*((?:1[5-9]|20)[0-9]{2})(?!\w|[.\-/][0-9])')


def contextual_year_range(expected, observed):
    from .context_forms import year_words

    def match_range(match):
        first,second = match.groups()
        context = word_context(observed,*match.span())
        words = f'{year_words(first)} through {year_words(second)}'
        pattern = r'\b'+r'[ \t-]+'.join(map(re.escape,words.replace('-',' ').split()))+r'\b'
        for site in re.finditer(pattern,expected,re.I):
            if word_context(expected,*site.span())==context:
                return site[0]
        return match[0]

    return WRITTEN_YEAR_RANGE.sub(match_range,observed)


def reference_range_observation(expected, observed):
    def identity(match):
        start, end = (comparison_tokens(match[name]) for name in ('start','end'))
        if (len(start)==len(end)==1 and re.fullmatch(r'#[1-9]\d{0,5}',start[0])
                and re.fullmatch(r'#[1-9]\d{0,5}',end[0]) and int(start[0][1:])<=int(end[0][1:])):
            return match['label'].casefold(),start[0],end[0]
        return None

    def printed(match):
        return match['join'].strip() in ('-', '–', '—') and match['start'].isdigit() and match['end'].isdigit()

    forms = {}
    for match in REFERENCE_RANGE.finditer(expected):
        if site:=identity(match):
            forms.setdefault(site,set()).add((match[0].casefold(),printed(match)))
    if not forms:
        return observed

    def matching_range(match):
        options = forms.get(identity(match),set())
        if len(options)==1:
            planned, written = next(iter(options))
            if written!=printed(match):
                return planned
        return match[0]

    return REFERENCE_RANGE.sub(matching_range,observed)


def percentage_range_observation(expected, observed):
    if '%' not in observed:
        return observed

    def site(text, match):
        return word_context(text,*match.span()), tuple(tuple(comparison_tokens(value)) for value in match.groups())

    ranges = Counter(site(expected,match) for match in SPOKEN_PERCENTAGE_RANGE.finditer(expected))
    if not ranges:
        return observed
    written = Counter(site(observed,match) for match in WRITTEN_PERCENTAGE_RANGE.finditer(observed))

    def expand(match):
        location = site(observed,match)
        if ranges[location] == written[location] == 1:
            first,last = match.groups()
            return f'{first} to {last} percent'
        return match[0]

    return WRITTEN_PERCENTAGE_RANGE.sub(expand,observed)


def contextual_clock_observation(expected, observed):
    def context(text, start, end):
        before = comparison_tokens(text[max(0,start-90):start])
        after = comparison_tokens(text[end:end+90])
        return (before[-1] if before else '',after[0] if after else '')

    def matching_time(match):
        hour,separator,minute,period = match.groups()
        designator = bool(CLOCK_DESIGNATOR.match(observed,match.end()))
        if ((period and not 1<=int(hour)<=12) or (not period and not separator)
                or (separator=='.' and not (period or designator))):
            return match[0]
        spoken = clock_words(hour,minute,has_designator=designator)
        if period:
            spoken += f' {period.upper()} M'
        pattern = r'\b' + r'[ \-]+'.join(map(re.escape,spoken.split())).replace('’',"[’']") + r'\b'
        sites = list(re.finditer(pattern,expected,re.I))
        if not sites:
            return match[0]
        neighbors = context(observed,*match.span())
        if (period or any(neighbors)) and any(context(expected,*site.span())==neighbors for site in sites):
            return spoken
        return match[0]

    return WRITTEN_CLOCK.sub(matching_time,observed)


def copyright_account_observation(expected, observed):
    """Keep the exact owner and digit sequence across transcript formatting."""
    if not (account:=COPYRIGHT_ACCOUNT.fullmatch(expected)):
        return observed
    digits = account['digits']
    spoken = r'[ \t-]+'.join(map(re.escape,identifier(digits).split()))
    split = r"(?<![\w'’])"+re.escape(account['name'])+rf"[ \t]+(?:{digits}|{spoken})(?![\w'’])"
    joined = re.sub(split,account['name']+account['digits'],observed,flags=re.I)
    if joined!=observed and comparison_tokens(joined)==comparison_tokens(expected):
        return joined
    return observed


DECIMAL_BODY = r'(?P<whole>[+-]?[0-9]{1,12})'
DECIMAL_END = r'(?![\w]|\.[0-9]|,[0-9])'
DECIMAL_START = r'(?<![\w.,+-])'
PRINTED_DECIMAL = re.compile(DECIMAL_START+DECIMAL_BODY+r'\.(?P<fraction>[0-9]{1,12})'+DECIMAL_END)
SPACED_DECIMAL = re.compile(DECIMAL_START+DECIMAL_BODY+r'[ \t]+\.(?P<fraction>[0-9]{1,12})'+DECIMAL_END)


def decimal_spacing_observation(expected, observed):
    """Join a recognizer's split decimal only when the complete printed reading agrees."""
    printed = {match[0] for match in PRINTED_DECIMAL.finditer(expected)}
    if not printed:
        return observed

    def compact(match):
        written = f"{match['whole']}.{match['fraction']}"
        return written if written in printed else match[0]

    revised = SPACED_DECIMAL.sub(compact,observed)
    if (revised!=observed and comparison_tokens(revised)==comparison_tokens(expected)
            and mathematical_markers(revised)==mathematical_markers(expected)):
        return revised
    return observed


def notation_observation(expected, observed, *, name_roles=None, rank_evidence=None, brief_negation_evidence=None,
                         protected_compounds=()):
    """Resolve ASR formatting that represents the chosen spoken reading."""
    from .web_reading import compact_observation

    # A recognizer may recover a single reading of an obvious duplicated
    # function word/comparator in the source. Keep emphatic repetitions intact.
    deduplicated = re.sub(r'\b(?P<words>less than|more than|at least|up to|the|a|an|of|to|into|from|with|for|at|by|on|in)'
                         r'\s+(?P=words)\b',r'\g<words>',expected,flags=re.I)
    if deduplicated!=expected and comparison_tokens(deduplicated)==comparison_tokens(observed):
        return expected

    if 'equals' in expected.casefold().split():
        observed=spoken_equation(observed)
    observed=compact_observation(expected,observed)
    if ISOLATED_HESITATION.fullmatch(expected) and ISOLATED_MM.fullmatch(observed):
        return expected
    observed=spoken_currency_observation(expected,observed)
    observed=compound_observation(expected,observed,protected_compounds)
    observed=colloquial_phrase_observation(expected,observed,brief_negation_evidence=brief_negation_evidence)
    observed=saint_place_observation(expected,observed)
    observed=roman_part_observation(expected,observed)
    ranked=roman_rank_observation(expected,observed)
    if rank_evidence is not None and ranked!=observed:
        rank_evidence['observed_rank_text'] = observed
    observed=ranked
    observed=contextual_masked_years(expected,observed)
    if 'through' in expected.casefold():
        observed=contextual_year_range(expected,observed)
    observed=contextual_years(expected,observed)
    observed=plural_number_observation(expected,observed)
    observed=domain_notation(expected,observed)
    observed=email_notation(expected,observed)
    observed=filename_notation(expected,observed)
    observed=name_observation(expected,observed,name_roles)
    observed=honorific_observation(expected,observed)
    observed=apostrophe_s_observation(expected,observed)
    observed=keyboard_observation(expected,observed,word_context)
    observed=code_pair_observation(expected,observed)
    observed=revision_id_observation(expected,observed)
    observed=codename_observation(expected,observed)
    observed=letter_number_observation(expected,observed)
    observed=reference_range_observation(expected,observed)
    observed=article_measurement_observation(expected,observed)
    observed=percentage_range_observation(expected,observed)
    observed=contextual_clock_observation(expected,observed)
    observed=reporting_adverb_observation(expected,observed)
    observed=copyright_account_observation(expected,observed)
    families = {match[1]+match[2].lower() for match in SHA_LABEL.finditer(expected)}
    if families:
        spellings = {'one':'1','two':'2','three':'3'}

        def hash_family(match):
            value = spellings[match[1]]+match[2]
            return 'SHA'+value if value in families else match[0]

        observed = SPOKEN_SHA_FAMILY.sub(hash_family,observed)
    # Uppercase initials are a written equivalent at the same occurrence.
    # The lowercase pronoun remains different even in matching context.
    us = {word_context(expected,*match.span()) for match in DOTTED_US.finditer(expected)}
    if us:
        observed = re.sub(r'\bUS\b',lambda match:'U.S.' if word_context(observed,*match.span()) in us else match[0],observed)
    # Recognizers write spoken identifiers as digits. Keep every leading zero
    # and only recover a spelling that the planned request actually uses.
    forms = {''.join(str(SMALL_VALUES[word]) for word in match[0].casefold().split()):match[0]
             for match in SPOKEN_PADDED_CODE.finditer(expected)}
    if forms:
        observed=PRINTED_PADDED_CODE.sub(lambda match:forms.get(match[0],match[0]),observed)
    observed=decimal_spacing_observation(expected,observed)
    if 'elapsed time' not in expected.casefold():return observed

    def elapsed(match):
        spoken=duration_pair(match[2],match[3])
        if re.search(r'\belapsed time[ \t]*:[ \t]*'+re.escape(spoken)+r'(?=[ \t]*[.,;!?]|[ \t]*$)',expected,re.I):
            return 'elapsed time '+spoken
        return match[0]

    return ELAPSED_PAIR.sub(elapsed,observed)


def printed_prices(text, *, natural_pounds=False):
    """Bind the scale before the generic currency-symbol comparison."""
    if not any(sign in text for sign in '$£€'):
        return text
    def read(match):
        sign,symbol,written,scale=match.groups()
        if not scale and ',' not in written:
            return match[0]
        amount=sign.replace('−','-')+written.replace(',','')
        if symbol=='£' and natural_pounds and not scale:
            return money_words(amount,'GBP')
        unit={'$':'dollars','£':'pounds' if natural_pounds else 'British pounds','€':'euros'}[symbol]
        return ' '.join(filter(None,(amount,scale,unit)))
    return PRINTED_PRICE.sub(read,text)


def spoken_currency_observation(expected, observed):
    """Resolve ASR currency glyphs using the rendering they describe."""
    sterling = set()
    for match in PRINTED_CURRENCY.finditer(expected):
        if match[2]!='£':
            continue
        amount = comparison_tokens(money_words(match[1]+match[3].replace(',',''),'GBP'))
        if len(amount)==2 and amount[-1] in ('pound','pounds'):
            before = comparison_tokens(expected[:match.start()])+amount[:-1]
            after = comparison_tokens(expected[match.end():])
            sterling.add((tuple(before[-3:]),tuple(after[:1])))
    if sterling:
        def pounds(match):
            site = (tuple(comparison_tokens(observed[:match.start()])[-3:]),
                    tuple(comparison_tokens(observed[match.end():])[:1]))
            return 'British '+match[0] if site in sterling else match[0]
        observed = re.sub(r'\bpounds?\b',pounds,observed,flags=re.I)
    if '$' in observed and re.search(r'\bdollars?\b',expected,re.I):
        # A recognizer can omit the space before a complete printed amount.
        # Bound the repair to a reading that still matches all planned words.
        spaced = GLUED_DOLLAR.sub(r' \g<0>',observed)
        if spaced!=observed and comparison_tokens(spaced)==comparison_tokens(expected):
            return spaced
    labels={}
    if '£' in observed and re.search(r'\bpounds?\b',expected,re.I) and not re.search(r'\bbritish\s+pounds?\b',expected,re.I):
        labels['£']='GBP'
        observed=printed_prices(observed,natural_pounds=True)
    if ('¥' in observed or '$' in observed) and re.search(r'\byen\b',expected,re.I) and not re.search(r'\byuan\b',expected,re.I):
        if '¥' in observed:labels['¥']='JPY'
        # ASR may insert a currency glyph alongside the spoken unit, as in $700 yen.
        observed=DOLLAR_BEFORE_YEN.sub(r'\1',observed)
    if not labels:return observed

    def read(match):
        sign,symbol,amount=match.groups()
        return money_words(sign+amount.replace(',',''),labels[symbol]) if symbol in labels else match[0]

    return PRINTED_CURRENCY.sub(read,observed)


def literal_digit_run(match):
    sign,count,surface=match.groups()
    count=count.lower()
    width=int(count) if count.isdigit() else SMALL_VALUES[count]
    surface=surface.lower()
    digit=surface[0] if surface[0].isdigit() else DIGIT_PLURALS[surface]
    return sign+' '+' '.join([digit]*width)


def numeric_literal(token):
    if not re.fullmatch(r'[+-]?\d+(?:[.,]\d+)*',token):return None
    # This comparator is for English narration. Accept conventional groups,
    # not decimal commas, irregular groups, or leading-zero identifiers.
    if re.fullmatch(r'[+-]?[1-9][0-9]{0,2}(?:,[0-9]{3})+(?:\.[0-9]+)?',token):token=token.replace(',','')
    return token.removeprefix('+')


def integer_value(token):
    # Longer strings can be identifiers; keep them opaque and avoid an
    # unbounded conversion on document/recognizer input.
    return int(token) if len(token)<=12 and re.fullmatch(r'0|[1-9][0-9]*',token) else None


def ordinal(ts,i,previous=None):
    # A numeric measurement's singular second/third is not an ordinal.
    if ts[i]=='second' and i and ts[i-1] in ('per','square','cubic'):
        return None
    if ts[i] in ORDINALS and not (previous or '').startswith('#'):return ORDINALS[ts[i]],i+1
    if i+1<len(ts) and ts[i] in TENS_VALUES and ts[i+1] in ORDINALS and 0<ORDINALS[ts[i+1]]<10:return TENS_VALUES[ts[i]]+ORDINALS[ts[i+1]],i+2
    if i+1<len(ts) and ts[i+1] in ('st','nd','rd','th') and len(ts[i])<=12 and re.fullmatch(r'(?:0|[1-9]\d*)',ts[i]):
        value=int(ts[i]);suffix='th' if 10<=value%100<=20 else {1:'st',2:'nd',3:'rd'}.get(value%10,'th')
        if ts[i+1]==suffix:return value,i+2
    return None


def repeated_decimal_digit(ts,i):
    if i+1>=len(ts) or ts[i] not in ('double','triple'):
        return None
    token=ts[i+1]
    digit=SMALL_VALUES.get(token,integer_value(token))
    if digit is None or digit>9:
        return None
    return str(digit)*(2 if ts[i]=='double' else 3)


def cardinal(ts,i,*,financial=False):
    if i>=len(ts):return None
    literal=numeric_literal(ts[i]);negative=bool(literal and literal.startswith('-'))
    if literal is not None and integer_value(literal.removeprefix('-')) is None:
        if re.fullmatch(r'-?[0-9]+\.[0-9]+',literal) and (repeat:=repeated_decimal_digit(ts,i+1)):
            return literal+repeat,i+3
        return literal,i+1
    def small(at,first=False,hundreds=True):
        if at>=len(ts):return None
        token=ts[at]
        number=numeric_literal(token)
        if number is not None:
            if ordinal(ts,at):return None
            n=integer_value(number.removeprefix('-') if first and negative else number)
            if n is None:return None
        elif token=='hundred' and hundreds:n=100
        elif token=='a' and at+1<len(ts) and ts[at+1] in ('hundred',*SCALES):n=1
        elif token in SMALL_VALUES:n=SMALL_VALUES[token]
        elif token in TENS_VALUES:n=TENS_VALUES[token]
        else:return None
        end=at+1
        if token in TENS_VALUES and end<len(ts) and ts[end] in SMALL_VALUES and 0<SMALL_VALUES[ts[end]]<10:n+=SMALL_VALUES[ts[end]];end+=1
        # Includes the bounded English year-style form "eleven hundred".
        if hundreds and (token=='hundred' or 0<n<100 and end<len(ts) and ts[end]=='hundred'):
            if token!='hundred':n*=100;end+=1
            rest=end+1 if end<len(ts) and ts[end]=='and' else end
            if rest<len(ts):
                tail=small(rest,hundreds=False)
                if tail and tail[0]<100 and not (tail[1]<len(ts) and ts[tail[1]]=='hundred'):n+=tail[0];end=tail[1]
        return n,end
    def coefficient(at,first=False):
        # Half-scale phrases have an exact integer value. Unscaled fractions
        # remain separate mathematical markers rather than guessed decimals.
        if at<len(ts) and ts[at]=='half':
            end=at+1
            if end<len(ts) and ts[end]=='a':end+=1
            if end<len(ts) and ts[end] in SCALES:return 0,True,end
        group=small(at,first)
        if group is None:return None
        n,end=group;rest=end
        if rest<len(ts) and ts[rest]=='and':
            rest+=1
            if rest<len(ts) and ts[rest] in ('a','one'):rest+=1
            if rest+1<len(ts) and ts[rest]=='half' and ts[rest+1] in SCALES:return n,True,rest+1
        return n,False,end
    first=coefficient(i,True)
    if first is None:return None
    n,half,end=first;total=0;last_scale=10**15 if financial else 10**12
    def scale_at(at):
        # A conventional English composed scale, not a general permission to
        # multiply arbitrary adjacent magnitude words or a numeric list.
        if ts[at:at+2]==['thousand','million']:return 10**9,at+2
        if at<len(ts) and ts[at] in SCALES:return SCALES[ts[at]],at+1
        if financial and ts[at:at+1]==['trillion']:return 10**12,at+1
        return None
    while (scale:=scale_at(end)) and (n>0 or half) and scale[0]<last_scale:
        last_scale,end=scale;total+=n*last_scale+(last_scale//2 if half else 0)
        rest=end+1 if end<len(ts) and ts[end]=='and' else end
        tail=coefficient(rest)
        # Repeated/ascending scales name another quantity; do not swallow its
        # coefficient or the separating conjunction into this one.
        if tail is None or (tail_scale:=scale_at(tail[2])) and tail_scale[0]>=last_scale:n=0;break
        n,half,end=tail
    value=('-' if negative else '')+str(total+n)
    if end<len(ts) and ts[end]=='point':
        position=end+1;digits=[]
        while position<len(ts):
            if ts[position] in SMALL_VALUES and SMALL_VALUES[ts[position]]<10:
                digits.append(str(SMALL_VALUES[ts[position]]));position+=1
            elif digits and (repeat:=repeated_decimal_digit(ts,position)):
                digits.append(repeat);position+=2
            else:break
        if digits:value+='.'+''.join(digits);end=position
    return value,end


def calendar_date(tokens,start):
    """Align a named calendar date's date words and ASR date notation."""
    if start+2>=len(tokens):
        return None
    read_day=ordinal(tokens,start+1)
    if read_day is None:
        plain=integer_value(tokens[start+1])
        if plain is None or tokens[start+2]!='|number-boundary|':
            return None
        read_day=plain,start+2
    day,index=read_day
    if not 1<=day<=MONTH_LIMITS[tokens[start]]:
        return None
    if tokens[index:index+1]==['|number-boundary|']:
        index+=1
    if tokens[index:index+1]==['oh'] and index+1<len(tokens) and tokens[index+1] in SMALL_VALUES:
        digit=SMALL_VALUES[tokens[index+1]]
        if digit<10:return [tokens[start],'#ordinal:'+str(day),'#0'+str(digit)],index+2
    year=cardinal(tokens,index)
    if not year or not year[0].isdigit():
        return None
    value,end=year
    if 11<=int(value)<=20 and (tokens[index] in SMALL_VALUES or tokens[index]=='twenty'):
        tail=end+1 if tokens[end:end+1]==['oh'] else end
        remainder=cardinal(tokens,tail)
        if remainder and remainder[0].isdigit() and int(remainder[0])<100:
            value+=remainder[0].zfill(2)
            end=remainder[1]
    if len(value) not in (2,4):
        return None
    return [tokens[start],'#ordinal:'+str(day),'#'+value],end


MONEY_UNITS = {
    ('us','dollar'): ('us','dollars'),
    ('canadian','dollar'): ('canadian','dollars'),
    ('australian','dollar'): ('australian','dollars'),
    ('new','zealand','dollar'): ('new','zealand','dollars'),
    ('british','pound'): ('british','pounds'),
    ('euro',): ('euros',),
    ('dollar',): ('dollars',),
}
MONEY_AMOUNT=re.compile(r'#-?[0-9]{1,12}(?:\.[0-9]{1,12})?')


def spoken_amount(tokens,start):
    """Fold decimal scales and trillions only with an adjacent currency unit."""
    result=cardinal(tokens,start)
    if not result:
        return None
    value,end=result
    if end>=len(tokens) or tokens[end] not in SCALE_WORDS:
        return result
    if re.fullmatch(r'-?(?:0|[1-9]\d{0,11})\.\d{1,12}',value):
        amount=format(Decimal(value)*SCALE_WORDS[tokens[end]],'f').rstrip('0').rstrip('.')
        extended=(amount,end+1)
    elif tokens[end]=='trillion':
        extended=cardinal(tokens,start,financial=True)
    else:
        return result
    at=extended[1]
    if tokens[at:at+1] in (['pound'],['pounds'],['yen']) or any(
            tuple(tokens[at:at+len(unit)]) in (unit,plural) for unit,plural in MONEY_UNITS.items()):
        return extended
    return result


def money_tokens(tokens):
    """Compare monetary notation and major/minor wording at equal value."""
    comparable=[]
    i=0
    while i<len(tokens):
        amount_at=i+2 if tokens[i:i+2]==['dollar','sign'] else i
        if amount_at>=len(tokens) or not MONEY_AMOUNT.fullmatch(tokens[amount_at]):
            comparable.append(tokens[i]);i+=1
            continue
        amount=tokens[amount_at]
        end=amount_at+1
        currency=('dollars',) if amount_at>i else None
        for unit,canonical in MONEY_UNITS.items():
            spelling=tuple(tokens[end:end+len(unit)])
            if currency is None and spelling in (unit,canonical):
                currency=canonical
                end+=len(unit)
                break
        if currency is None:
            comparable.append(tokens[i]);i+=1
            continue
        tail=tokens[end:end+3]
        small=('penny','pence') if currency==('british','pounds') else ('cent','cents')
        if '.' not in amount and len(tail)==3 and tail[0]=='and' and re.fullmatch(r'#[0-9]{1,2}',tail[1]) and tail[2] in small:
            amount+='.'+tail[1][1:].zfill(2)
            end+=3
        comparable.extend((amount.rstrip('0').rstrip('.') if '.' in amount else amount,*currency))
        i=end
    return comparable


def extra_final_words(reference, observed):
    """Find words after an otherwise complete planned token sequence."""
    if reference and observed[:len(reference)]==reference:
        ending = tuple(observed[len(reference):])
        if any(letter.isalpha() for word in ending for letter in word):
            return ending
    return ()


_token_cache = ContextVar('comparison_tokens', default=None)


@contextmanager
def comparison_session():
    """Reuse only immutable lexical work within this QA invocation."""
    cache = lru_cache(maxsize=8)(lambda text: tuple(_comparison_tokens(text)))
    token = _token_cache.set(cache)
    try:
        yield
    finally:
        _token_cache.reset(token)
        cache.cache_clear()


def comparison_tokens(text):
    cache = _token_cache.get()
    return list(cache(text)) if cache is not None else _comparison_tokens(text)


def _comparison_tokens(text):
    from .abbreviations import ADDRESS, OBSERVED_TITLES, PROTECTED, expand
    from .linguistic import comparison_text
    def amendment(match):
        value = roman(match[2])
        return match[1]+str(value) if value is not None else match[0]

    text=rank_notation(LEGACY_POSSESSIVE.sub("'",text))
    text=SPOKEN_RANKING_DECADE.sub(lambda match:f"{match['prefix']}{LEVEL_DECADES[match['decade'].casefold()]}s",text)
    text=AMENDMENT_LABEL.sub(amendment,text)
    text=EBOOK.sub('ebook',text)
    text=printed_prices(text)
    text=comparison_text(LITERAL_DIGIT_RUN.sub(literal_digit_run,isbn_notation(text)))
    text,_,_=expand(text)
    # Recognizers often omit punctuation and capitalization from honorifics.
    # Keep address Dr. distinct from Doctor; St. remains context-dependent.
    protected=[match.span() for match in PROTECTED.finditer(text)]
    def title_reading(match):
        if any(first<=match.start()<last for first,last in protected):return match[0]
        return ('drive' if match[1].casefold()=='dr' and ADDRESS.search(text[:match.start()])
                else OBSERVED_TITLES[match[1].casefold()])+' '
    text=re.sub(r'(?<![\w.@/\-])([Mm]r|[Mm]rs|[Dd]r)\.?\s+(?=[^\W\d_])',title_reading,text)
    text=SECONDS_MERIDIEM.sub(lambda match:match[1]+match[2]+'M',text)
    text=SHA_LABEL.sub(lambda match:'sha'+match[1].replace('-','_').replace('/','_')+match[2],text)
    text=SPOKEN_PERCENT.sub('percent',PRINTED_PERCENT.sub(' percent',text))
    text=SPOKEN_PARENTHESIS.sub(r'\1 parenthesis',text)
    text=PENCE_COMPOUND.sub(r'\1 pence',text)
    # Preserve the explicit subject and negation of this reduced spoken form.
    text=FIRST_PERSON_DUNNO.sub(r'\1 do not know',text)
    text=COME_ON_REDUCTION.sub('come on',text)
    text=YOU_KNOW_REDUCTION.sub('you know',text)
    text=OBJECT_PRONOUN_REDUCTION.sub(r'\1them',text)
    text=TAKE_OBJECT_REDUCTION.sub(r'\1them',text)
    text=PREDICATIVE_COPULA.sub(r'\1 is',text)
    # A repeated terminal predicate inherits the explicit copula from the adjacent clause.
    text=PARALLEL_DONE_COPULA.sub(r'\g<cue>\g<noun> is',text)
    text=PAST_PERFECT_CONTRACTION.sub(r'\1 had',text)
    text=PRESENT_PERFECT_ARRIVAL.sub(r'\1 has',text)
    text=OBLIGATION_REDUCTION.sub(r'\1got to',text)
    text=COLLOQUIAL_WHOOPING.sub(r'\1whooping',text)
    text=text.lower().replace('’',"'").replace('±',' plus or minus ')
    ts=[];end=0
    for match in COMPARISON_LEX.finditer(text):
        # Ignore punctuation in the final comparison but keep it as a barrier
        # while parsing a number phrase. A list is not one large quantity.
        gap=text[end:match.start()];token=match[0]
        # Composed scales require adjacent words separated only by whitespace;
        # a slash, dash or operator between them is not multiplication syntax.
        if re.search(r'[.!?;:,]',gap) or (ts and ts[-1]=='thousand' and token=='million' and gap.strip()):ts.append('|number-boundary|')
        end=match.end()
        if match['revision']:ts.append('#revision:'+token)
        elif token.endswith('fold') and token[:-4] in (*SMALL_VALUES,*TENS_VALUES,'hundred',*SCALES):ts.extend((token[:-4],'fold'))
        else:ts.append(token)
    out=[];i=0
    while i<len(ts):
        t=ts[i]
        if t=='|number-boundary|':i+=1;continue
        date=calendar_date(ts,i) if t in MONTH_LIMITS else None
        if date:out.extend(date[0]);i=date[1];continue
        ordered=ordinal(ts,i,out[-1] if out else None)
        if ordered:out.append('#ordinal:'+str(ordered[0]));i=ordered[1];continue
        if t in ('minus','negative','plus','positive'):
            number=spoken_amount(ts,i+1)
            if number and not number[0].startswith('-'):
                out.append('#'+('-' if t in ('minus','negative') else '')+number[0]);i=number[1];continue
        number=spoken_amount(ts,i)
        if number:out.append('#'+number[0]);i=number[1];continue
        if t in SPECIAL_NEGATIVES:out.extend([SPECIAL_NEGATIVES[t],'not'])
        elif t=='cannot':out.extend(['can','not'])
        elif t.endswith("n't") and t!="ain't":out.extend([t[:-3],'not'])
        elif t=="ain't":out.append(t)
        elif t in HAVE_CONTRACTIONS:out.extend(HAVE_CONTRACTIONS[t])
        elif t=="it's":out.append('its')
        elif t=='alright':out.extend(('all','right'))
        elif t in COMPOUND_SPELLINGS:out.extend(COMPOUND_SPELLINGS[t])
        elif re.fullmatch('n+o+',t):out.append('no')
        else:out.append(spelling_token(t))
        i+=1
    return money_tokens(out)

def quantities(ts):return [t[1:] for t in ts if t.startswith('#')]
def negations(ts):return sum(t in ('not','never','no',"ain't") for t in ts)


def residual_edits(expected, observed):
    """Locate differences after applying the established spoken equivalences."""
    return [
        {'operation':operation, 'expected_token_range':[start,end],
         'observed_token_range':[first,last], 'expected':expected[start:end],
         'observed':observed[first:last]}
        for operation,start,end,first,last in
        SequenceMatcher(None,expected,observed,autojunk=False).get_opcodes()
        if operation!='equal'
    ]


def shared_residual_sites(expected, first, second):
    """Both unprompted observations must dispute the same bounded source site."""
    reference = comparison_tokens(expected)

    def sites(observation):
        heard = comparison_tokens(notation_observation(expected,observation))
        result = set()
        alignment = SequenceMatcher(None,reference,heard,autojunk=False).get_opcodes()
        for index,(operation,start,end,first,last) in enumerate(alignment):
            if operation=='insert':
                extra = heard[first:last]
                repeated = (1<=len(extra)<=3 and all(word.isalpha() for word in extra)
                            and (extra==reference[start:start+len(extra)]
                                 or start>=len(extra) and extra==reference[start-len(extra):start]))
                marks = {'quote':'“”‘’"', 'unquote':'“”‘’"', 'slash':'/'}
                labelled = (len(extra)==1 and extra[0] in marks and any(
                    len(comparison_tokens(expected[:m.start()]))==start
                    for m in re.finditer('['+re.escape(marks[extra[0]])+']',expected)))
                if not (repeated or labelled):
                    continue
            elif operation not in ('replace','delete'):
                continue
            left = alignment[index-1] if index else None
            right = alignment[index+1] if index+1<len(alignment) else None
            anchors = ((left[2]-left[1] if left and left[0]=='equal' else 0)
                       + (right[2]-right[1] if right and right[0]=='equal' else 0))
            if anchors>=2:
                result.add((start,end,tuple(heard[first:last])))
        return result

    return sites(first)&sites(second)


def aligned_substitutions(expected, observed):
    """Find equal-length replacement runs bounded by matching source words."""
    reference = comparison_tokens(expected)
    heard = comparison_tokens(notation_observation(expected,observed))
    if len(reference)!=len(heard):
        return None
    edits = SequenceMatcher(None,reference,heard,autojunk=False).get_opcodes()
    if any(action not in ('equal','replace') or i!=k or j!=l for action,i,j,k,l in edits):
        return None
    spans = [(i,j) for action,i,j,_,_ in edits if action=='replace'
             and ((i and reference[i-1]==heard[i-1]) or (j<len(reference) and reference[j]==heard[j]))]
    return (reference,heard,spans) if spans else None


def isolated_substitutions(alignment):
    return {start for start,end in alignment[2] if end==start+1} if alignment else set()


def stable_replacement_sites(reference, heard, candidates):
    """Keep a positional replacement only if every shortest edit path uses it."""
    wanted = sum(1<<index for index in candidates)
    costs = list(range(len(heard)+1))
    witnesses = [0]*len(costs)
    for i,word in enumerate(reference,1):
        next_costs,next_witnesses = [i],[0]
        for j,other in enumerate(heard,1):
            diagonal = costs[j-1]+(word!=other)
            deletion = costs[j]+1
            insertion = next_costs[-1]+1
            best = min(diagonal,deletion,insertion)
            # Intersect the witnesses from all equally good predecessor paths.
            shared = wanted
            if diagonal==best:
                positional = wanted & (1<<(i-1)) if i==j and word!=other else 0
                shared &= witnesses[j-1]|positional
            if deletion==best:
                shared &= witnesses[j]
            if insertion==best:
                shared &= next_witnesses[-1]
            next_costs.append(best)
            next_witnesses.append(shared)
        costs,witnesses = next_costs,next_witnesses
    return {index for index in candidates if witnesses[-1] & (1<<index)}


def shared_adjacent_substitutions(first, second):
    """Require both recognizers to agree on a word within a replacement run."""
    reference,heard,left = first
    _,other,right = second
    first_sites = {i for start,end in left for i in range(start,end)}
    second_sites = {i for start,end in right for i in range(start,end)}
    adjacent = {i for start,end in (*left,*right) if end>start+1 for i in range(start,end)}
    candidates = {i for i in first_sites & second_sites & adjacent if heard[i]==other[i]}
    if candidates:
        candidates = stable_replacement_sites(reference,heard,candidates)
    if candidates:
        candidates = stable_replacement_sites(reference,other,candidates)
    return {(i,i+1,(heard[i],)) for i in candidates}


UNITS=r'(?:centi|milli|kilo)?met(?:er|re)s?|milligrams?|kilograms?|grams?|pounds?|yards?|seconds?|degrees?|inch(?:es)?|feet|foot|cm|mm|mg|kg|lbs?|(?:milli|micro)?volts?|kilopascals?|megabytes?|megabits?|kilobytes?|kilobits?|cups?|teaspoons?|tablespoons?|lit(?:er|re)s?|millilit(?:er|re)s?|celsius|fahrenheit|kelvin|ounces?|hours?|minutes?|pence'
UNIT_WORD=re.compile(UNITS)
ARTICLE_MEASUREMENT_SCALES = {'hundred':100,**SCALES}
ARTICLE_MEASUREMENT = re.compile(
    rf"(?<![\w./'’\-‐‑])a[ \t]+(?P<scale>{'|'.join(ARTICLE_MEASUREMENT_SCALES)}"
    rf"|[1-9][0-9]{{0,2}}(?:,[0-9]{{3}}){{1,3}}|[1-9][0-9]{{0,9}})"
    rf"(?:[ \t]+|[-‐‑])(?P<unit>{UNITS})(?![\w/'’\-‐‑]|[.,][0-9])",re.I)


def article_measurement_observation(expected, observed):
    """Match an article and the same measured value at the printed site."""
    def sites(text):
        for match in ARTICLE_MEASUREMENT.finditer(text):
            scale = match['scale'].lower()
            value = int(scale.replace(',','')) if scale[0].isdigit() else ARTICLE_MEASUREMENT_SCALES[scale]
            identity = value,match['unit'].lower(),word_context(text,*match.span())
            yield identity,match

    planned = list(sites(expected))
    if not planned:
        return observed
    received = list(sites(observed))
    planned_counts = Counter(identity for identity,_ in planned)
    received_counts = Counter(identity for identity,_ in received)
    spellings = {identity:match['scale'] for identity,match in planned if planned_counts[identity]==1}
    for identity,match in reversed(received):
        source = spellings.get(identity)
        if source and received_counts[identity]==1 and source[0].isdigit()!=match['scale'][0].isdigit():
            start,end = match.span('scale')
            observed = observed[:start]+source+observed[end:]
    return observed

ELECTRICAL_CONTEXT = {'charge','circuit','coulomb','coulombs','electric','electrical','electricity',
                      'joule','joules','millivolt','millivolts','potential','voltage','voltages',
                      'voltmeter','voltmeters','volts'}
VOLTAGE_MEASUREMENT_BOUNDARY = re.compile(r'[,;:\n](?=\s|$)')


def unit_name(word):
    word=word.replace('metre','meter').replace('litre','liter')
    return {'cm':'centimeter','mm':'millimeter','mg':'milligram','kg':'kilogram','lb':'pound',
            'lbs':'pound','inches':'inch','feet':'foot','celsius':'celsius'}.get(word,word.rstrip('s'))


def unit_sites(ref,hyp):
    """Bind a measured value to its adjacent unit and rate denominator."""
    if quantities(ref)!=quantities(hyp):return set()

    def readings(tokens):
        def unit(index):
            power=tokens[index] if index<len(tokens) and tokens[index] in ('square','cubic') else ''
            index+=bool(power)
            if index<len(tokens) and UNIT_WORD.fullmatch(tokens[index]):return (power,unit_name(tokens[index])),index+1
            return (),index

        for index,token in enumerate(tokens):
            if not token.startswith('#'):continue
            numerator,end=unit(index+1)
            denominator=unit(end+1)[0] if numerator and tokens[end:end+1]==['per'] else ()
            yield index,token,(numerator,denominator)

    return {(index,value,expected,observed) for (index,value,expected),(_,_,observed) in zip(readings(ref),readings(hyp))
            if expected!=observed}


def singular_voltage_units(tokens):
    """Count singular volt only with quantity or electrical context."""
    count = 0
    for index, word in enumerate(tokens):
        if word != 'volt':
            continue
        before = tokens[index-1] if index else ''
        after = tokens[index+1] if index+1<len(tokens) else ''
        adjacent = tokens[max(0,index-3):index]+tokens[index+1:index+4]
        electrical = ELECTRICAL_CONTEXT.intersection(adjacent)
        if (electrical or before.startswith('#') or before=='per' or after=='per'
                or before in ('a','the') and after in ('','is','was','equals','of','in','at')):
            count += 1
    return count


EQUATION_SYMBOLS = {'+':'plus','-':'minus','−':'minus','×':'times','÷':'divided by','=':'equals'}
OPERATION_WORDS = re.compile(r'\b(?:plus|minus|times|divided by|equals)\b',re.I)


def spoken_equation(text):
    return re.sub(r'(?<=\d)\s*([+−×÷=-])\s*(?=[+-]?\d)',
                  lambda m:' '+EQUATION_SYMBOLS[m[1]]+' ',text)


def mathematical_disagreement(expected, observed):
    if 'equals' in expected.casefold().split():
        observed=spoken_equation(observed)
        if OPERATION_WORDS.findall(expected.casefold())!=OPERATION_WORDS.findall(observed.casefold()):
            return True

    # A recognizer can write a standalone vocal sound as “Mm.”.
    # The printed vocalization supplies the context. Keep the word comparison independent.
    if ISOLATED_VOCALIZATION.fullmatch(expected) or QUOTED_MM.fullmatch(expected):
        return not ISOLATED_MM.fullmatch(observed) and bool(mathematical_markers(observed))
    return mathematical_markers(expected)!=mathematical_markers(observed)


def mathematical_markers(text):
    """Extra inspection guard; never interpret a marker match as a quality pass.

    A lost fractional word, uncertainty operator or unit exponent can change a
    scientific claim while keeping all ordinary numbers and a low overall WER.
    Equivalent decimal/fraction spellings may remain flagged ASR uncertainty.
    """
    from collections import Counter
    from .abbreviations import expand
    from .linguistic import comparison_text
    text=PENCE_COMPOUND.sub(r'\1 pence',comparison_text(printed_prices(text)))
    text=ACKNOWLEDGMENT.sub(' ',text)
    # Observers often transcribe a dimension's “by” as x. A written
    # length unit and two complete values own this equivalence.
    span=r'(?<![\w.])[0-9]{1,9}(?:\.[0-9]+)?(?:\s*[x×]\s*[0-9]{1,9}(?:\.[0-9]+)?){1,2}(?=\s*(?:mm|cm|km|m|(?:milli|centi|kilo)?met(?:er|re)s?)\b)'
    text=re.sub(span,lambda match:re.sub(r'\s*[x×]\s*',' by ',match[0]),text)
    text,_,_=expand(text)
    text=text.lower().replace('²',' squared ').replace('³',' cubed ').replace('°',' degrees ')
    text=text.replace('½',' half ').replace('¼',' quarter ').replace('¾',' three quarters ')
    markers=[];ts=comparison_tokens(text)
    markers += ['plus-or-minus']*len(re.findall(r'plus\s+(?:or\s+)?minus|±|\+\s*/\s*-',text))
    markers += ['last-digit-uncertainty']*len(re.findall(
        r'\buncertainty (?:of )?(?:#[0-9]+ )+in (?:the )?(?:final|last) digits?\b',' '.join(ts)))
    markers += ['fraction:'+a+'/'+b for a,b in re.findall(r'\bnumerator #([0-9]+) and denominator #([0-9]+)\b',' '.join(ts))]
    # A half already included in an exact scaled quantity must be compared by
    # that value. Independent fractional words/measurements stay protected.
    markers += ['fraction:'+('half' if w=='halves' else w.rstrip('s')) for w in ts if w in FRACTIONS]
    # An unsupported compound scale remains consequential. A low lexical WER
    # and matching parsed coefficient cannot clear a dropped magnitude word.
    markers += ['unparsed-scale:'+w for w in ts if w in UNPARSED_SCALES or w.endswith('s') and w[:-1] in UNPARSED_SCALES]
    markers += ['exponent:2']*len(re.findall(r'\bsquare(?:d)?\b',text))
    markers += ['exponent:3']*len(re.findall(r'\bcubic\b|\bcubed\b',text))
    for name,pattern in [('divide',r'\bdivided by\b'),('sine',r'\bsine\b'),('cosine',r'\bcosine\b')]:
        markers += [name]*len(re.findall(pattern,text))
    units=re.findall(r'\b('+UNITS+r')\b',text)
    markers += ['unit:'+unit_name(w) for w in units if w not in ('second','volt')]
    if 'second' in units or 'volt' in units:
        from .boundaries import sentence_parts

        # The number at the end of one sentence cannot own the ordinal
        # at the start of the next one.
        for sentence in sentence_parts(text):
            if 'second' in units:
                markers += ['unit:second']*comparison_tokens(sentence).count('second')
            if 'volt' in units and re.search(r'\bvolt\b',sentence):
                voltages = sum(singular_voltage_units(comparison_tokens(clause))
                               for clause in VOLTAGE_MEASUREMENT_BOUNDARY.split(sentence))
                markers += ['unit:volt']*voltages
    markers += ['denominator:'+unit_name(w) for w in re.findall(r'\bper\s+(?:square\s+|cubic\s+)?('+UNITS+r')\b',text)]
    rates={'percent':r'\b(?:percent|per cent)\b|%', 'per_mille':r'\bper\s+mille\b|‰', 'basis_point':r'\bbasis\s+points?\b'}
    for label,pattern in rates.items():markers += ['rate:'+label]*len(re.findall(pattern,text))
    financial={'dollar sign':'unassigned-dollar','us dollar':'usd','canadian dollar':'cad','australian dollar':'aud',
               'new zealand dollar':'nzd','euro':'eur','british pound':'gbp','dollar':'unassigned-dollar',
               'yen':'jpy','yuan':'cny','penny':'gbp-minor','pence':'gbp-minor'}
    markers += ['currency:'+financial[m[1]] for m in re.finditer(r'\b('+'|'.join(financial)+r')s?\b',text)]
    # Inspect operators independently of matching numbers or aggregate WER.
    phrases={'greater than or equal to':'ge','less than or equal to':'le','greater than':'gt','less than':'lt'}
    operators=re.compile('|'.join(phrases))
    markers += ['comparison:'+phrases[m[0]] for m in operators.finditer(text)]
    for i,t in enumerate(ts):
        if t=='power' and i+1<len(ts) and ts[i+1].startswith('#'):markers.append('exponent:'+ts[i+1][1:])
        if t in ('subscript','subscripts','superscript','superscripts') and i+1<len(ts):
            value=ts[i+1]
            role=t.removesuffix('s')
            if value.startswith('#') or re.fullmatch('[a-z]',value):markers.append(role+':'+value.removeprefix('#'))
            if value=='capital' and i+2<len(ts) and re.fullmatch('[a-z]',ts[i+2]):markers.append(role+':capital:'+ts[i+2])
        if t=='bar' and i and i+1<len(ts) and ts[i+1] in ('slash','subscript','subscripts','superscript','superscripts'):
            markers.append('bar:'+ts[i-1])
        if t=='to' and i and i+1<len(ts) and ts[i-1].startswith('#') and ts[i+1].startswith('#'):markers.append('numeric-range')
        if t=='by' and i and i+2<len(ts) and ts[i-1].startswith('#') and ts[i+1].startswith('#') and UNIT_WORD.fullmatch(ts[i+2]):markers.append('dimension-axis')
        period=t[0] if t in ('am','pm') or t in ('a','p') and ts[i+1:i+2]==['m'] else None
        if period and i:
            previous=ts[i-1]
            if i>=2 and previous in ("o'clock",'second','seconds'):
                previous=ts[i-2]
            if previous.startswith('#'):markers.append('meridiem:'+period)
    return dict(sorted(Counter(markers).items()))
