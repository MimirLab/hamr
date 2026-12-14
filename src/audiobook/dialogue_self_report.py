"""Locate explicitly reported unquoted speech and marked direct thought."""

from collections import defaultdict
import re

from .boundaries import sentence_spans
from .cast_displays import (
    CLASS_FIELD, ESSENCE_LEVEL_ROW, LAW_FIELD, LAW_HEADING, NUMERIC_STAT, PAPER_READING, SIGNATURE_FIELD,
)
from .core import digest
from .dialogue_analysis import visible_source
from .dialogue_anonymous import PERSON
from .dialogue_context import COMMAND, addressed_owners, compatible, named_roles, narration_index, protected_ownership
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name
from .interface_readings import (
    ABILITY_RARITY_HEADING, ANNOUNCEMENT, NAMED as NAMED_SKILL_PROGRESSION, RANK_TITLE, RARITY, TITLE_NAME,
)
from .spoken_forms import roman
from .typed_readings import ARROW, ROMAN_VALUE


ACTOR = rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}'
SELF_ECHO = re.compile(
    rf'(?P<lead>[^"“”\n,.!?]{{1,52}}),[ \t]+(?P<actor>(?i:he|she)|{ACTOR}) '
    r'(?P<verb>(?i:said|screamed|shouted|yelled|whispered|muttered|reminded))'
    r'(?i: (?:to|at))? (?P<reflexive>(?i:himself|herself)),[ \t]+(?P<echo>[^"“”\n]{1,60})')
THOUGHT_REPORT = re.compile(
    r'\b(?:told|reminded) (?P<self>himself|herself|his body|her body),[ \t]*$',re.I)
PRONOUN_SUBJECT = re.compile(r'\b(he|she|they)\b',re.I)
INDIRECT_THOUGHT = re.compile(r'\s*(?:that|of|whether)\b',re.I)
EMBEDDED_QUESTION = re.compile(r'(?:how|what|who|whom|whose|where|when|why|which)\b|if\b(?![ \t]+only\b)',re.I)
OTHER_PERSON = re.compile(rf'\b(?:an?|the|another)[ \t]+(?:[a-z-]+[ \t]+){{0,3}}{PERSON}\b',re.I)
SUBJECT_OPENING = re.compile(r'[ \t]*(?:(?:But|And|Then)[ \t]+)?')
SUBJECT_OF_INFINITIVE = re.compile(r'\bfor[ \t]+$')
DISPLAY_ALERT = re.compile(r'(?:Warning|Alert)[!:][ \t]+[A-Z][^.!?\n]{1,80}[.!]',re.I)
PRONOUN_OF_SELF = {'himself':'he','herself':'she','his body':'he','her body':'she'}
FIRST_PERSON_REACTION = re.compile(
    r"(?:(?:okay|oh|well|right)[,.!][ \t]+)?(?:I(?=[ \t]+[a-z]|['’](?:m|d|ll|ve)\b)|let['’]s\b)",re.I)
SHORT_REACTION = re.compile(r'(?:no|stop|wait|please)[.!?…]+',re.I)
FIRST_PERSON_NARRATION = re.compile(r'\b(?:I|me|my|myself|we|our|us|ourselves)\b',re.I)
REACTION_BEAT = re.compile(
    r"(?:\s+(?:blinked|frowned|flinched|gasped|winced|shuddered|shivered|sighed"
    r"|(?:licked|pressed|pursed) (?:his|her|their) lips)"
    r"|['’]s (?:heart|breath|stomach|pulse) (?:lurched|caught|thudded|raced|tightened|sank))[.!?]")
COGNITIVE_SUBJECT = re.compile(r'(he|she) (?:thought|wondered|realized|remembered|understood)\b',re.I)
COGNITIVE_OPENING = re.compile(r'\s+(?:thought|wondered|realized|remembered|understood|felt|found|knew)\b')
MEDIATED_WORDS = re.compile(
    r"\b(?:read|unfolded|opened|played|started|saw|watched|studied|listened to|looked at)\b[ \t]+"
    r"(?:[\w’'-]+[ \t]+){0,5}(?:letter|note|sign|inscription|message|recording|voicemail|transcript|caption)\b",
    re.I)
QUESTION = (r'(?P<thought>(?:(?:…|\.\.\.)[ \t]*)?(?i:how|what|when|where|why|who|which|can|could|will|would|should'
            r'|am|is|are|was|were|do|did|does|have|has|had|may|might)\b[^!?\n"“”]{1,140}\?)')
TAGGED_QUESTION = re.compile(QUESTION+
    rf'[ \t]+(?P<actor>{ACTOR})[ \t]+thought'
    r'(?=\.|,(?![ \t]+(?:and|or|but|then)\b)|[ \t]+as[ \t]+(?:he|she|they)\b|$)')
DIRECT_QUESTION = re.compile(r'[ \t]*'+QUESTION)
NAMED_WONDERED = re.compile(rf'(?P<actor>{ACTOR}) wondered[ \t]+'
                            r'(?:how|what|who|where|when|why|whether|if)\b[^.!?"“”\n]{1,140}\.[ \t]+')
CROSSED_MIND = re.compile(rf'(?:A|Another) (?:(?:sudden|strange|odd|new) )?thought crossed '
                          rf'(?P<actor>{ACTOR})[’\x27]s mind\.')
TWO_THOUGHTS = re.compile(rf'(?P<actor>{ACTOR}) had two thoughts(?: then| at once| in quick succession)?[.:]')
THOUGHT_REACTION = r'(?P<thought>(?i:ow|ouch|oh|ah|hmm|no|yes|right|well)(?:,[ \t]+[^.!?"“”\n]{1,60})?[.!?])'
FIRST_THOUGHT = re.compile(r'First,[ \t]+'+THOUGHT_REACTION)
SECOND_THOUGHT = re.compile(r'(?:(?:And )?[Tt]hen[ \t]*[—–]|Second,)[ \t]*'+THOUGHT_REACTION)
ACTION_SUBJECT = re.compile(r'[ \t]*(?:(?:[A-Z]\w*ing [^,.!?]{1,55},|And|But|Then)[ \t]+)?')
INVOCATION_ACTION = re.compile(r' (?:pounced|lunged|traced a (?:line|circle|arc))\.')
RANKED_INVOCATION_ACTION = re.compile(rf'(?P<actor>{ACTOR}) (?:struck|attacked) first\.[ \t]+')
PREPARATION = re.compile(r' (?:took|drew|let out) (?:a|one) (?:[a-z]+ )?breath\.')
RELEASE = re.compile(r'(He|She) let (?:it|them) (?:go|loose)\.')
POSSESSIVE_ACTION = re.compile(r'(His|Her) (?:arm|hand|fist|fingers) [a-z][^.!?]*\.')
RESULT_ACTION = re.compile(r'(?:But )?[Ii]t (?:still )?(?:came|rushed|flew|shot) out\b[^.!?]*\.')
QUOTE_MARK = re.compile(r'["“”]')
PRONOUN_THOUGHT_TAG = re.compile(r'(?P<thought>[A-Z][^,.!?;:"“”\n]{1,60},)[ \t]+(?P<actor>he|she) thought\.')
SEPARATE_REMINDER = re.compile(
    r"(?P<thought>Don['’]t [a-z][^.!?\n\"“”]{2,60}[.!])[ \t]+(?P<actor>He|She) told (?P<self>himself|herself)(?=[,.])")
SKILL_RANK_TRANSITION = re.compile(rf'{TITLE_NAME}[ \t]+(?P<first>{ROMAN_VALUE}){ARROW}(?P<last>{ROMAN_VALUE})')
COORDINATE_SUBJECT = re.compile(r'[,;][ \t]+(?:and|but|so)(?:[ \t]+[a-z-]+)?[ \t]+$')
CLEAR_SUBJECT_VERB = re.compile(r'[ \t]+(?:was|had|could|did|thought|wondered|felt|looked|stepped)\b')
THOUGHT_BEFORE_DASH = re.compile(r'All (?P<actor>he|she) could think(?: at that moment| at the time| now)? was[—–]')
THOUGHT_RECEIVED = re.compile(
    r'The (?:oddest|strangest|same|same old) thought (?:came|occurred) to (?P<actor>him|her)\.')
THOUGHT_WISH = re.compile(r"(?:If only (?:he|she|I)|(?:He|She) (?:really |still |just |only )?(?:wanted|wished|hoped))\b")
MARKED_THOUGHT_REACTION = re.compile(
    r'(?<!\w)(?P<actor>he|she) thought,[ \t]+(?P<thought>(?P<word>eh|ah|oh|hm+|well|right)[.!?])',re.I)
REFLECTED_SPEECH = re.compile(
    r'It sounded (?:[a-z-]+ ){1,6}(?:when|once|after) it came out of (?P<possessive>his|her) mouth\.')
SPEECH_PREFACE = re.compile(r'(?P<actor>He|She) (?:(?:just|finally) )?said what (?P=actor) meant\.[ \t]*$',re.I)
THOUGHT_PRONOUNS = {'he':'he','she':'she','him':'he','her':'she','his':'he'}
RECURRING_THOUGHT = re.compile(
    rf'(?P<actor>{ACTOR}) had (?:seen|watched|noticed|heard) (?P<other>him|her)\b[^.!?"“”]{{3,100}}\.'
    r'[ \t]+(?:A lot\.[ \t]+)?'
    r'(?P<subject>He|She)[’\x27]d had a (?:certain|particular|specific) thought\b[^.!?"“”]{6,140}\.[ \t]+'
    r'(?P=subject) was struck with it now\.[ \t]*')
RECALLED_JUDGMENT = re.compile(r'^[A-Z][\w’\x27-]+(?: [a-z][\w’\x27-]+){0,3} (?:really|truly|surely) '
                               r'(?:was|were|seemed|felt)\b')
SUDDEN_THOUGHT = re.compile(
    r'(?P<actor>He|She) (?:was (?:just )?about to|had (?:just )?started to) [^.!?"“”]{6,105} '
    r'when (?i:(?P=actor)) had a (?:sudden|new) thought\.')
WONDERED_THOUGHT = re.compile(
    r'(?P<actor>He|She) wondered[ \t]+(?:how|what|who|where|when|why|whether|if)\b[^.!?"“”\n]{3,130}\.[ \t]+')
DIRECT_PROPOSAL = re.compile(r'(?:(?:…|\.{3})[ \t]*)?(?:let me|I(?:[’\x27]ll| will)) [^.!?"“”]{3,90}[.!?]',re.I)
OPPOSING_SINGULAR_PRONOUN = {'he':re.compile(r'\b(?:she|herself)\b',re.I), 'she':re.compile(r'\b(?:he|himself)\b',re.I)}
ENDED_CONVERSATION = re.compile(r'(?:They|The two of them) left\.[ \t]+(?P<actor>'+ACTOR+r') kept (?:going|walking)\b')
SAW_MARKER = re.compile(
    r"\b(?P<possessive>his|her) mini[ -]?map\b[^\r\n]{1,300}"
    r"\b(?P<actor>he|she) (?:hadn[’\x27]t|didn[’\x27]t) expect(?:ed)? to see\b",re.I)
QUOTED_MARKER = re.compile(r"[‘\x27][A-Z][’\x27](?: on it)?\.[ \t]*$")
MARKER_QUESTION = re.compile(rf'An? (?P<status>{ACTOR})\?')
SAME_PERSON = re.compile(r'(?:were|are|could) they (?:be )?the same (?:person|one)\?',re.I)
LOOKS_BACK_ON_THOUGHTS = re.compile(r'These thoughts (?:drifted|passed|ran)\b[^.!?]{3,60}\bas (?P<actor>he|she)\b',re.I)
REPEATS_SELF_COMMAND = re.compile(
    r"[,.][ \t]*[^.!?\r\n]{2,65}\.[ \t]+A [^.!?\r\n]{3,75}[—–](?P<thought>don[’\x27]t [^.!?\r\n]{3,50}!)$",re.I)
FIRST_PERSONAL_THOUGHT = re.compile(r'\b(?P<actor>His|Her) (?:first|immediate) thought was,[ \t]*$')
PERSONAL_WELCOME = re.compile(rf'Welcome, (?P<name>{ACTOR})!')
ENTERS_AREA = re.compile(r'You have entered: (?:Dungeon|Safe Zone|Area):[ \t]+\S',re.I)
VISUAL_NOTICES = re.compile(r'\b(?:notification|pop[ -]?up) boxes\b',re.I)
COMPARATIVE_PERSON = re.compile(r"\b(?:was|felt|seemed) like an? (?:normal|ordinary|average) person[’\x27]s\b",re.I)
MARKED_HESITATION = re.compile(r'(?P<actor>He|She) thought[—–][ \t]*(?P<mark>(?P<thought>wait)[.!])',re.I)
MOVING_AWAY = re.compile(r'\b(?:dot|marker)\b[^.!?]{2,65}\b(?:mini[ -]?map|map)\b',re.I)
REQUESTS_TURN = re.compile(r'(?i)turn around, close your eyes, and count to (?:ten|\d+)[.!]')
ASKS_REASON = re.compile(r'\b(?P<actor>he|she) said,[ \t]*["“](?:What is it|What for)\?["”]')
SEES_PARTNER_TURN = re.compile(r'(?P<actor>He|She) froze\.[ \t]+Then (?:slowly )?turned to look (?:up )?at (?P<target>him|her)\.')
COUNTS_THEN_LOOKS = re.compile(r'\b(?P<actor>He|She) finished counting and opened (?:his|her) eyes\.')
LEARNED_RARE_SKILL = re.compile(rf'(?P<title>{TITLE_NAME}) \[{RARITY}\]')
MARKED_SKILL_NAME = re.compile(rf'{TITLE_NAME}!')
CHAIN_PLACEMENT = re.compile(
    rf'(?:As (?:the )?[^.!?]{{3,45}}, )?(?P<actor>{ACTOR}) (?:snaked|wrapped) (?:a|one) [Cc]hain around its '
    r'(?:leg|arm|ankle)\.(?: It [a-z][^.!?]{4,65}\.)? Then (?P<subject>he|she) '
    r'(?:snaked|wrapped) the other around its (?:throat|neck)\.')
NAMED_PUNCH_COUNTER = re.compile(
    rf'(?:^|[.!?] )And (?P<actor>{ACTOR}) (?:ducked|dodged) it\.[ \t]+'
    r'(?P<subject>He|She) (?:uncorked|launched) (?:his|her) answer[—–]and (?:his|her) fist landed clean\.$')
PUNCH_IMPACT = re.compile(r'It sank into the (?:belly|side|chest) of the (?:beast|monster|creature)\b')
NAMED_SURPRISED_TARGET = re.compile(
    rf'(?P<actor>{ACTOR}) caught the (?:surprise|shock) on the (?:man|woman)[’\x27]s face\.[ \t]+Then[—–]')
COUNTER_IMPACT = re.compile(
    r'A [a-z ]{3,28} (?:blasted|swept|knocked) (?:his|her) (?:knives|blades|weapons|arrows) aside;')
RETURNS_FIRE = re.compile(
    r'(?:A|An|The) [a-z ]{3,28} (?:beam|bolt|ray) shot out at (?:him|her)\.[ \t]+'
    r'(?:And )?(?P<subject>he|she) returned fire:[ \t]*')
NAMED_COUNTERFIRE = re.compile(
    rf'[A-Z][a-z ,]{{10,90}} met [a-z ,]{{5,75}}\.[ \t]+(?P<actor>{ACTOR})[’\x27]s (?:[Aa]xes|[Bb]lades) rose\b')
FOCUSES_ON_SOUL = re.compile(
    r'(?P<subject>He|She) breathed out deeply\.[ \t]+And closed (?:his|her) eyes\.[ \t]+'
    r'Vision was too much noise right now[—–][ \t]*(?:he|she) reached out at the level of the soul\.[ \t]*')
FOCUS_FOLLOWS = re.compile(r'(He|She) poured all of (?:his|her) concentration on this one moment\.')
NAMED_VIRTUAL_CONFINEMENT = re.compile(
    rf'(?:^|[.!?] )(?P<actor>{ACTOR}) imagined (?:he|she) was falling [^.!?]{{10,115}}\.[ \t]+'
    r'(?P<subject>He|She) had maybe (?:[0-9]+|[a-z]+) seconds\.$')
AXES_RELEASED = re.compile(r'(His|Her) [Aa]xes (?:shrieked|shot|swept|flew) out\.')
SPOKEN_ARMING = re.compile(
    rf'(?:"[^"“”\r\n]{{8,150}},"|“[^"“”\r\n]{{8,150}},”)[ \t]+said (?P<actor>{ACTOR})\.'
    r'[ \t]+(?:His|Her) [Aa]xes burst into being\.[ \t]+["“]I[’\x27]ll (?:clear|take|handle)\b')
SKILL_ACTION = re.compile(
    r"\b(?:axes?|chains?|blades?|fists?|hands?|essence|power|lightning|fire|winds?|lights?)\b"
    r"[^.!?;]{0,110}\b(?:lit|flared|flew|burned|gathered|hurtled|swept|flashed|pierced|spun|"
    r"threw|tumbled|shot|howled|carv\w*|cl(?:eft|ove|eav\w*)|ripped|burst)\b"
    r"|\b(?:drew|yanked|loosed|let|pulled|whipped|chucked|coated|wrapped|readied|swung|launched|gripped|grabbed|got out)"
    r"\b[^.!?;]{0,70}\b(?:axes?|chains?|blades?|fists?|hands?|essence|power|lightning|fire)\b",re.I)
SKILL_FLIGHT = re.compile(
    r"\b(?:flew|shot|swung|hurtled|sped|skidded|ducked|charged|crouched|lunged|flung|"
    r"whirled|drove|stomped|jumped|blasted|rip(?:ped)?|cut|slic(?:e|ed)|struck)\b",re.I)
SKILL_SUBJECT = re.compile(
    r"(?:^|[.!?;][ \t]+|\b(?:and|but|once|as)[ \t]+|\bat last,[ \t]+)"
    r"(?:(?:Then|Now)[ \t]+|[A-Z][a-z]+ing [^,.!?]{2,45},[ \t]+)?$")
SKILL_SUBJECT_ACTION = re.compile(
    r"[ \t]+(?:got|caught|had|yanked|grinned|would grin|drew|loosed|struck|lunged|charged|"
    r"wrapped|prepared|let|readied|threw|saw|thought|kept|winced|stood|fell|was falling|traced)\b")
RELEASES_LOADED_WEAPON = re.compile(
    r'(?:Then )?(?P<actor>he|she) (?:loosed|released|threw) (?P<possessive>his|her) '
    r'loaded (?:axe|blade|arrow|weapon)\.', re.I)
REACTS_TO_RELEASE = re.compile(
    r"(?:He|She) (?:wasn't|wasn’t|was not) ready for (?:how|what)\b[^.!?]{5,100}\.[ \t]+"
    r'It took (?:his|her) breath away\.', re.I)
SETS_FOOTING = re.compile(
    r'[ \t]+(?:stomped|braced)\.[ \t]+(?:He|She) (?:got|planted) (?:his|her) feet\b')
SKILL_BREAK = re.compile(
    r"\b(?:hours? later|after the fight|the next morning|earlier that day|"
    r"(?:another|someone|somebody) (?:stepped|entered|arrived|spoke)|"
    r"(?:began|started) (?:reading|reciting|listing|repeating))\b",re.I)


UNQUOTED_OUTCRY = re.compile(r'(?:NO|YES|STOP|WAIT|RUN|GO|HELP|LOOK OUT)[.!]+')
OUTCRY_POSITION = re.compile(
    rf'(?:Then )?(?P<subject>[Hh]e|[Ss]he) (?:felt|saw|heard|noticed) (?P<possessive>his|her) '
    rf'(?:friends|companions|allies) (?:right |just )?(?:behind|beside|ahead of) (?P<object>him|her)'
    rf'[^.!?;:“”\x22]{{0,100}}\.[ \t]+(?P<listeners>{PERSON_TOKEN}(?:(?:, |,? and ){PERSON_TOKEN}){{1,3}})(?:…|\.{{3}})')
OUTCRY_REPORT = re.compile(
    r'(?P<subject>He|She) (?P<verb>bellowed|yelled|shouted|roared)\.[ \t]+(?P=subject) '
    r'(?:staggered|stumbled|braced|lurched|turned)\b[^.!?;:“”\x22]{0,90}\b(?P<possessive>his|her)\b'
    r'[^.!?;:“”\x22]{1,90}\.')


def usable(block):
    return (block.role=='body' and not block.issue
            and not protected_ownership(block,{'start':0,'end':len(block.source)}))


def part(block, start, end):
    return {'block':block.id,'start':start,'end':end}


def named_subject(text, names):
    mentions = list(narration_index(text,(),names,protect_titles=True))
    if len({actor for _,_,actor in mentions})!=1:
        return None
    for start,end,actor in mentions:
        prefix,suffix = text[:start],text[end:]
        if (SUBJECT_OPENING.fullmatch(prefix) and re.match(r'[ \t]+[a-z]',suffix)
                or SUBJECT_OF_INFINITIVE.search(prefix) and re.match(r'[ \t]+to[ \t]+[a-z]',suffix)):
            return start,end,actor


def preceding_subject(blocks, index, scene, scenes, names, pronoun, occupied, *, marked):
    prior = index-1
    if prior>=0 and DISPLAY_ALERT.fullmatch(blocks[prior].source.strip()):
        if not marked:
            return None
        prior -= 1
    if prior<1:
        return None
    named,echo = blocks[prior-1:prior+1]
    if any(not usable(block) or scenes[block.id]!=scene or block.id in occupied for block in blocks[prior-1:index]):
        return None
    text = visible_source(echo)
    if (not re.match(rf'{pronoun}\b',text,re.I)
            or not re.search(r'\b(?:his|himself)\b' if pronoun=='he' else r'\b(?:her|herself)\b',text,re.I)
            or OTHER_PERSON.search(text)
            or any(match[0].casefold()!=pronoun for match in PRONOUN_SUBJECT.finditer(text))):
        return None
    named_text = visible_source(named)
    if (OTHER_PERSON.search(named_text)
            or any(match[0].casefold()!=pronoun for match in PRONOUN_SUBJECT.finditer(named_text))):
        return None
    if (subject:=named_subject(named_text,names)):
        start,end,actor = subject
        if not any(other!=actor for _,_,other in narration_index(text,(),names)):
            return actor,[part(named,start,end),part(echo,0,len(text))]


def direct_thought(text, pronoun):
    text = text.strip()
    return (not INDIRECT_THOUGHT.match(text) and not re.match(rf'{pronoun}\b',text,re.I)
            and (not EMBEDDED_QUESTION.match(text) or text.endswith('?')))


def marked_reaction_subject(text, start, names, roles, *, allow_short_reaction):
    """Tie a formatted direct reaction to a named perspective in its paragraph."""
    if not text.endswith(('.', '?', '!', '…')):
        return None
    if not (FIRST_PERSON_REACTION.match(text,start)
            or allow_short_reaction and SHORT_REACTION.fullmatch(text,start)):
        styled = list(sentence_spans(text[start:]))
        if len(styled)!=2 or not styled[0]['text'].endswith('?'):
            return None
        start += styled[1]['start']
        if not FIRST_PERSON_REACTION.match(text,start):
            return None
    if FIRST_PERSON_NARRATION.search(text,0,start):
        return None
    sentences = list(sentence_spans(text[:start]))
    if not sentences or not sentences[-1]['text'].endswith(('.', '?', '!')):
        return None
    beat = sentences[-1]
    wording = beat['text']
    mentions = list(narration_index(wording,(),names,protect_titles=True))
    if len(mentions)==1:
        first,last,actor = mentions[0]
        if SUBJECT_OPENING.fullmatch(wording[:first]) and REACTION_BEAT.fullmatch(wording,last):
            return beat['start'],start,actor
    if not re.match(r'I\b',text[start:],re.I) or len(sentences)<2:
        return None
    if not (perspective:=named_subject(text[:start],names)):
        return None
    opening,edge,actor = perspective
    if (edge>=sentences[0]['end'] or not COGNITIVE_OPENING.match(text,edge,sentences[0]['end'])
            or OTHER_PERSON.search(text,0,start)
            or not (cue:=COGNITIVE_SUBJECT.match(sentences[1]['text']))
            or not compatible(roles[actor],cue[1].casefold())
            or any(not row['text'].endswith('?') for row in sentences[2:])):
        return None
    return opening,start,actor


def nearby_mediated_words(blocks, index, text, start, scene, scenes):
    if MEDIATED_WORDS.search(text, max(0,start-240), start):
        return True
    if index:
        previous = blocks[index-1]
        if scenes[previous.id]==scene and usable(previous):
            return bool(MEDIATED_WORDS.search(visible_source(previous)[-240:]))
    return False


def introduced_question(blocks, index, text, scenes, occupied):
    """Find a direct question immediately following a named thought cue."""
    if not text.endswith('?'):
        return None
    current = blocks[index]
    if (report:=NAMED_WONDERED.match(text)) and (question:=DIRECT_QUESTION.fullmatch(text,report.end())):
        if nearby_mediated_words(blocks,index,text,question.start('thought'),scenes[current.id],scenes):
            return None
        return report['actor'],question.span('thought'),[part(current,0,len(text))]
    if not index or not (question:=DIRECT_QUESTION.fullmatch(text)):
        return None
    prior = blocks[index-1]
    if (prior.id in occupied or not usable(prior) or scenes[prior.id]!=scenes[current.id]
            or not (report:=CROSSED_MIND.fullmatch(visible_source(prior)))):
        return None
    return report['actor'],question.span('thought'),[part(prior,0,len(prior.source)),part(current,0,len(text))]


def introduced_reaction_pair(blocks, index, text, scenes, occupied):
    """Require both short reactions promised by the named two-thought cue."""
    if not (reaction:=FIRST_THOUGHT.fullmatch(text)):
        if not (reaction:=SECOND_THOUGHT.fullmatch(text)):
            return None
        first = index-1
    else:
        first = index
    if first<1 or first+1>=len(blocks):
        return None
    cue,one,two = blocks[first-1:first+2]
    scope = (cue,one,two)
    if (any(block.id in occupied or scenes[block.id]!=scenes[one.id] or not usable(block) for block in scope)
            or not (report:=TWO_THOUGHTS.fullmatch(visible_source(cue)))
            or not FIRST_THOUGHT.fullmatch(visible_source(one)) or not SECOND_THOUGHT.fullmatch(visible_source(two))):
        return None
    return report['actor'],reaction.span('thought'),[part(block,0,len(block.source)) for block in scope]


def pronoun_thought_subject(blocks, index, scene, scenes, names, roles, occupied, pronoun, *, emphatic=False):
    """Resolve an explicit thought tag through a nearby named subject and its continuing action."""
    preceding = index-1
    if preceding>=1 and ANNOUNCEMENT.fullmatch(visible_source(blocks[preceding-1])):
        progression = SKILL_RANK_TRANSITION.fullmatch(visible_source(blocks[preceding]))
        if progression and all(roman(progression[side]) is not None for side in ('first','last')):
            preceding -= 2
    for candidate in range(preceding,max(-1,preceding-2),-1):
        scope = blocks[candidate:index]
        if any(not usable(block) or block.id in occupied or scenes[block.id]!=scene for block in scope):
            return None
        context = [visible_source(block) for block in blocks[candidate:preceding+1]]
        if any(QUOTE_MARK.search(text) or OTHER_PERSON.search(text) or MEDIATED_WORDS.search(text)
               or any(match[0].casefold()!=pronoun for match in PRONOUN_SUBJECT.finditer(text)) for text in context):
            return None
        mentions = [row for text in context for row in narration_index(text,(),names,protect_titles=True)]
        if not mentions:
            continue
        if len({owner for _,_,owner in mentions})!=1:
            return None
        named = context[0]
        for beat in reversed(list(sentence_spans(named))):
            words = beat['text']
            start_of_name = len('Even ') if emphatic and words.startswith('Even ') else 0
            if found:=named_subject(words[start_of_name:],names):
                start,_,actor = found
                start += start_of_name
            else:
                found = next(((start,end,actor) for start,end,actor in narration_index(words,(),names,protect_titles=True)
                              if COORDINATE_SUBJECT.search(words,0,start) and CLEAR_SUBJECT_VERB.match(words,end)),None)
                if not found:
                    continue
                start,_,actor = found
            if compatible(roles[actor],pronoun):
                proof = [part(block,0,len(block.source)) for block in scope]
                proof[0]['start'] = beat['start']+start
                return actor,proof
        return None
    return None


def introduced_pronoun_thought(blocks, index, scenes, occupied):
    if index<2:
        return None
    cue,current = blocks[index-1:index+1]
    if cue.id in occupied or not usable(cue) or scenes[cue.id]!=scenes[current.id]:
        return None
    text = visible_source(current)
    if not THOUGHT_WISH.match(text) or not text.endswith(('.', '!', '?')) or len(list(sentence_spans(text)))!=1:
        return None
    source = visible_source(cue)
    if lead:=THOUGHT_BEFORE_DASH.fullmatch(source) or THOUGHT_RECEIVED.fullmatch(source):
        actor = THOUGHT_PRONOUNS[lead['actor']]
        if re.match(r'(?:If only )?(?:[Hh]e|[Ss]he)\b',text) and not re.match(
                rf'(?:If only )?{actor}\b',text,re.I):
            return None
        return actor


def continuing_thought_subject(blocks,index,scene,scenes,names,roles,occupied,pronoun,limit):
    """Carry a locally named perspective only through uninterrupted narration."""
    for start in range(index-1,max(-1,index-limit-1),-1):
        block = blocks[start]
        if not usable(block) or scenes[block.id]!=scene or block.id in occupied:
            break
        source = visible_source(block)
        if (QUOTE_MARK.search(source) or MEDIATED_WORDS.search(source) or OTHER_PERSON.search(source)
                or SKILL_BREAK.search(source) or OPPOSING_SINGULAR_PRONOUN[pronoun].search(source)):
            break
        mentions = {owner for _,_,owner in narration_index(source,(),names,protect_titles=True)}
        if not mentions:
            continue
        if len(mentions)==1:
            for sentence in reversed(list(sentence_spans(source))):
                if (subject:=named_subject(sentence['text'],names)) and compatible(roles[subject[2]],pronoun):
                    return subject[2],[part(prior,0,len(prior.source)) for prior in blocks[start:index]]
        break


def witnessed_marker_reflection(blocks,index,text,scenes,occupied):
    """Tie a question about an observed marker to the ensuing explicitly recalled thoughts."""
    if MARKER_QUESTION.fullmatch(text):
        question,closing = index,index+3
    elif SAME_PERSON.fullmatch(text):
        question,closing = index-3,index
    else:
        return None
    if question<2 or closing+1>=len(blocks):
        return None
    scope = blocks[question-2:closing+2]
    scene = scenes[blocks[index].id]
    if any(scenes[b.id]!=scene or not usable(b) for b in scope):
        return None
    exit_beat,inspection,first,reference,other,last,summary = map(visible_source,scope)
    if any(block.id in occupied for block in [scope[0],*scope[2:]]):
        return None
    if scope[1].id in occupied:
        mark = QUOTED_MARKER.search(inspection)
        if not mark or QUOTE_MARK.search(inspection,0,mark.start()):
            return None
    if ((departed:=ENDED_CONVERSATION.match(exit_beat)) and (marker:=SAW_MARKER.search(inspection))
            and MARKER_QUESTION.fullmatch(first) and SAME_PERSON.fullmatch(last)
            and DIRECT_QUESTION.match(reference) and DIRECT_QUESTION.fullmatch(other)
            and (observer:=LOOKS_BACK_ON_THOUGHTS.match(summary))
            and marker['actor'].casefold() == observer['actor'].casefold()
            == THOUGHT_PRONOUNS[marker['possessive'].casefold()]):
        return departed['actor'],(0,len(text)),[part(block,0,len(block.source)) for block in scope]


def thought_after_identification(blocks,index,scene,scenes,names,roles,prior_quotes,pronoun):
    """The interface names the person whose immediate experience the prose follows."""
    for start in range(index-1,max(0,index-25),-1):
        block = blocks[start]
        if not usable(block) or scenes[block.id]!=scene:
            break
        source = visible_source(block)
        if (welcome:=PERSONAL_WELCOME.fullmatch(source)):
            previous,entered = blocks[start-1],blocks[start+1]
            owners = addressed_owners(welcome['name'],names)
            owner = next(iter(owners)) if len(owners)==1 else ranked_invocation_owner(
                welcome['name'],welcome['name'].split()[0],names)
            if (owner and scenes[previous.id]==scene and usable(previous)
                    and VISUAL_NOTICES.search(visible_source(previous)) and ENTERS_AREA.match(visible_source(entered))):
                if compatible(roles[owner],pronoun) and all(
                        quote['speaker'] in (None,owner) for prior in blocks[start+1:index]
                        for quote in prior_quotes.get(prior.id,())):
                    return owner,[part(prior,0,len(prior.source)) for prior in blocks[start-1:index]]
            break
        if (OPPOSING_SINGULAR_PRONOUN[pronoun].search(source) or OTHER_PERSON.search(COMPARATIVE_PERSON.sub('',source))
                or SKILL_BREAK.search(source) or any(narration_index(source,(),names,protect_titles=True))):
            break


def thought_after_other_person_leaves(blocks,index,text,scene,scenes,occupied,prior_quotes,styles):
    """Link a realization to the person who follows a named exchange's request."""
    if (pause:=MARKED_HESITATION.search(text)) and pause.end()==len(text):
        if pause.span('thought') not in styles and pause.span('mark') not in styles:
            return None
        start,span = index,pause.span('mark')
    elif DIRECT_QUESTION.fullmatch(text) and index:
        previous = visible_source(blocks[index-1])
        pause = MARKED_HESITATION.search(previous)
        if not pause or pause.end()!=len(previous):
            return None
        first,last = pause.span('thought')
        if not any(inline.get('style') in ('italic','oblique') and inline['source_start']==first
                   and inline['source_end'] in (last,pause.end()) for inline in blocks[index-1].locator.get('inline_semantics',())):
            return None
        start,span = index-1,(0,len(text))
    else:
        return None
    if start<5:
        return None
    pronoun = pause['actor'].casefold()
    asks,direction,action,counts,leaves = map(visible_source,blocks[start-5:start])
    if (not (report:=ASKS_REASON.search(asks)) or report['actor'].casefold()!=pronoun
            or not REQUESTS_TURN.search(direction) or action.casefold()!=pronoun+' did.'
            or not (counted:=COUNTS_THEN_LOOKS.search(counts)) or counted['actor'].casefold()!=pronoun
            or not MOVING_AWAY.search(leaves)):
        return None
    for anchor in range(start-6,max(-1,start-16),-1):
        window = blocks[anchor:index+1]
        if any(not usable(row) or scenes[row.id]!=scene for row in window):
            return None
        parts = prior_quotes.get(window[0].id,())
        if not parts or parts[0].get('basis')!='explicit_reporting_clause':
            continue
        response = SEES_PARTNER_TURN.fullmatch(visible_source(window[1]))
        if (not response or window[1].id in occupied or THOUGHT_PRONOUNS[response['target'].casefold()]!=pronoun
                or response['actor'].casefold()==pronoun):
            return None
        owner = parts[0]['speaker']
        if owner:
            return owner,span,[part(row,0,len(row.source)) for row in window]
        return None


def reflected_thought_subject(blocks, index, scenes, names, roles, preceding_quotes, report):
    from .dialogue_visits import narrative

    if not index:
        return None
    prior,current = blocks[index-1:index+1]
    if not preceding_quotes or not usable(prior) or scenes[prior.id]!=scenes[current.id]:
        return None
    pronoun = report['actor'].casefold()
    beginning = visible_source(current)[:report.start()]
    if (not (reflection:=REFLECTED_SPEECH.match(beginning))
            or THOUGHT_PRONOUNS[reflection['possessive']]!=pronoun or OTHER_PERSON.search(beginning)
            or any(m[0].casefold()!=pronoun for m in PRONOUN_SUBJECT.finditer(beginning))):
        return None
    text = visible_source(prior)
    prefix = text[:preceding_quotes[0]['parts'][0]['start']].rstrip()
    if (not (speech:=SPEECH_PREFACE.search(prefix)) or speech['actor'].casefold()!=pronoun
            or not (speaker:=named_subject(prefix,names)) or OTHER_PERSON.search(prefix)
            or any(m[0].casefold()!=pronoun for m in PRONOUN_SUBJECT.finditer(prefix))):
        return None
    start,_,owner = speaker
    if (not compatible(roles[owner],pronoun)
            or any(q['speaker'] not in (None,owner) or q.get('narrative_use') or q.get('continued')
                   for q in preceding_quotes)):
        return None
    prose = narrative(text,[q['parts'][0] for q in preceding_quotes],0,len(text))
    if (QUOTE_MARK.search(prose) or OTHER_PERSON.search(prose)
            or any(m[0].casefold()!=pronoun for m in PRONOUN_SUBJECT.finditer(prose))
            or any(other!=owner for _,_,other in narration_index(prose,(),names,protect_titles=True))):
        return None
    return owner,[part(prior,start,len(text)),part(current,0,report.end())]


def ability_title(announcement, text):
    if not ANNOUNCEMENT.fullmatch(announcement.removeprefix('Class ')):
        return None
    if heading := ABILITY_RARITY_HEADING.fullmatch(text):
        return heading['title'] if heading['mode']=='Active' else None
    if (heading:=RANK_TITLE.fullmatch(text)) and roman(heading['rank']) is not None:
        title = text[:heading.start('rank_gap')]
        if heading['value'] not in ('Passive','Signature') and re.fullmatch(TITLE_NAME,title):
            return title
    return None


def ranked_skill_panel(blocks, index, scenes, occupied):
    """Read a named status panel with stats followed by a contiguous skill list."""
    scene = scenes[blocks[index].id]
    start = max(0,index-24)
    stop = min(len(blocks),index+12)
    nearby = {i:visible_source(block).strip() for i,block in enumerate(blocks[start:stop],start)
              if scenes[block.id]==scene and block.id not in occupied and usable(block)}
    header = index-1
    stats = set()
    while stat:=NUMERIC_STAT.fullmatch(nearby.get(header,'')):
        stats.add(stat[1].casefold())
        header -= 1
    if len(stats)<3 or nearby.get(header,'').casefold()!='stats:':
        return None
    level = header-1
    while any(kind.fullmatch(nearby.get(level,'')) for kind in (CLASS_FIELD,SIGNATURE_FIELD,LAW_HEADING,LAW_FIELD)):
        level -= 1
    name = nearby.get(level-1,'')
    if (not ESSENCE_LEVEL_ROW.fullmatch(nearby.get(level,'')) or not person_name(name)
            or any(PAPER_READING.search(visible_source(blocks[i])) for i in range(max(0,level-4),level-1)
                   if scenes[blocks[i].id]==scene)):
        return None
    entries = {}
    for row in range(index+1,stop):
        text = nearby.get(row,'')
        match = RANK_TITLE.fullmatch(text)
        if not match or roman(match['rank']) is None:
            break
        title = text[:match.start('rank_gap')]
        if not re.fullmatch(TITLE_NAME,title) or title in entries:
            return None
        entries[title] = (row,(match['value'] or '').casefold())
    if len(entries)<3:
        return None
    indices = (level-1,level,*range(header,index+1),*(row for row,_ in entries.values()))
    proof = [part(blocks[i],0,len(blocks[i].source)) for i in indices]
    skills = [title for title,(_,mode) in entries.items() if mode not in ('passive','signature')]
    return name,skills,proof


def ranked_invocation_owner(profile_name, action_name, names):
    owners = addressed_owners(action_name,names)
    if len(owners)!=1:
        return None
    printed = normalize_name(profile_name)
    action = normalize_name(action_name)
    if printed==action:
        return next(iter(owners))
    first = printed.split()[0]
    forms = {owner for label,owner in names.items() if normalize_name(label).partition(' ')[0]==first}
    if action==first and forms==owners:
        return next(iter(owners))
    if addressed_owners(profile_name,names)==owners:
        return next(iter(owners))
    return None


def ranked_invocation(text, start, names, ranked_skills):
    if not start or not text.endswith('!'):
        return None
    panels = ranked_skills.get(text[start:-1])
    action = RANKED_INVOCATION_ACTION.fullmatch(text,0,start)
    if not panels or not action:
        return None
    matches = [(actor,proof) for name,proof in panels.items()
               if (actor:=ranked_invocation_owner(name,action['actor'],names))]
    if len(matches)==1:
        return matches[0]
    return None


def action_ability_title(announcement,text):
    if not ANNOUNCEMENT.fullmatch(announcement):
        return None
    if (heading:=ABILITY_RARITY_HEADING.fullmatch(text)) and heading['mode']=='Active':
        base,_,rank = heading['title'].rpartition(' ')
        if base and roman(rank) is not None:
            return base
    if announcement.casefold()=='skill learned!' and (learned:=LEARNED_RARE_SKILL.fullmatch(text)):
        return learned['title']
    if announcement.casefold()=='skill up!' and (transition:=SKILL_RANK_TRANSITION.fullmatch(text)):
        if roman(transition['first']) is not None and roman(transition['last']) is not None:
            return text[:transition.start('first')].rstrip()
    return None


def witnessed_invocation_action(blocks,index,start,styles,scene,scenes,names,roles,occupied):
    """Use the printed actor and the immediate effect of an invoked skill."""
    current = blocks[index]
    prefix = visible_source(current)[:start]
    marked = (start,len(current.source)) in styles or (start,len(current.source)-1) in styles

    def adjacent(offset):
        pos = index+offset
        if 0<=pos<len(blocks):
            block = blocks[pos]
            if usable(block) and scenes[block.id]==scene and block.id not in occupied:
                return block,visible_source(block)
        return None,''

    before,previous = adjacent(-1)
    after,following = adjacent(1)
    if start:
        if not marked or QUOTE_MARK.search(prefix):
            return None
        if ((counter:=RETURNS_FIRE.fullmatch(prefix)) and (impact:=NAMED_COUNTERFIRE.match(following))):
            named, pronoun, support = impact['actor'],counter['subject'],[after]
        elif ((counter:=NAMED_SURPRISED_TARGET.fullmatch(prefix)) and COUNTER_IMPACT.match(following)):
            named, pronoun, support = counter['actor'],None,[after]
        elif ((focus:=FOCUSES_ON_SOUL.fullmatch(prefix)) and (later:=FOCUS_FOLLOWS.match(following))
              and focus['subject']==later[1] and (owner:=named_subject(previous,names))
              and compatible(roles[owner[2]],focus['subject'].casefold())):
            return owner[2],[part(before,owner[0],len(previous)),part(current,0,len(current.source)),
                             part(after,0,len(following))]
        else:
            return None
    elif ((punch:=NAMED_PUNCH_COUNTER.search(previous)) and PUNCH_IMPACT.match(following)):
        named, pronoun, support = punch['actor'],punch['subject'],[before,after]
    elif marked and (chain:=CHAIN_PLACEMENT.fullmatch(previous)):
        named, pronoun, support = chain['actor'],chain['subject'],[before]
    elif (marked and (plan:=NAMED_VIRTUAL_CONFINEMENT.search(previous))
          and (axes:=AXES_RELEASED.match(following)) and THOUGHT_PRONOUNS[axes[1].casefold()]==plan['subject'].casefold()
          and index>=2 and (speech:=blocks[index-2]) and usable(speech) and scenes[speech.id]==scene
          and (arming:=SPOKEN_ARMING.match(visible_source(speech)))
          and addressed_owners(arming['actor'],names)==addressed_owners(plan['actor'],names)):
        named, pronoun, support = plan['actor'],plan['subject'],[speech,before,after]
    else:
        return None
    owners = addressed_owners(named,names)
    if len(owners)==1:
        owner, = owners
        if not pronoun or compatible(roles[owner],pronoun.casefold()):
            return owner,[part(block,0,len(block.source)) for block in (*support,current)]
    return None


def named_invocation_action(text, names, roles, *, releasing=None):
    if QUOTE_MARK.search(text) or MEDIATED_WORDS.search(text):
        return None
    sentences = list(sentence_spans(text))
    for index,beat in enumerate(sentences[-3:],max(0,len(sentences)-3)):
        wording = beat['text']
        mentions = list(narration_index(wording,(),names,protect_titles=True))
        if len(mentions)!=1:
            continue
        start,end,actor = mentions[0]
        if not ACTION_SUBJECT.fullmatch(wording[:start]):
            continue
        tail = [row['text'] for row in sentences[index+1:]]
        if releasing:
            if not PREPARATION.fullmatch(wording,end) or len(tail)!=1:
                continue
            match = POSSESSIVE_ACTION.fullmatch(tail[0])
            if (not match or match[1]!=('His' if releasing=='he' else 'Her')
                    or not compatible(roles[actor],releasing)
                    or any(m[0].casefold()!=releasing for m in PRONOUN_SUBJECT.finditer(tail[0]))
                    or OTHER_PERSON.search(tail[0]) or list(narration_index(tail[0],(),names,protect_titles=True))):
                continue
        elif (not INVOCATION_ACTION.fullmatch(wording,end)
              or not all(RESULT_ACTION.fullmatch(sentence) for sentence in tail)):
            continue
        return beat['start'],actor
    return None


def invocation_subject(blocks, index, start, scene, scenes, names, roles, occupied):
    current = blocks[index]
    if start:
        if match:=named_invocation_action(visible_source(current)[:start],names,roles):
            return match[1],[part(current,match[0],len(current.source))]
        return None
    if index==0:
        return None
    prior = blocks[index-1]
    if not usable(prior) or scenes[prior.id]!=scene or prior.id in occupied:
        return None
    text = visible_source(prior)
    if match:=named_invocation_action(text,names,roles):
        return match[1],[part(prior,match[0],len(text)),part(current,0,len(current.source))]
    release = RELEASE.fullmatch(text)
    if not release or index<2:
        return None
    setup = blocks[index-2]
    if not usable(setup) or scenes[setup.id]!=scene or setup.id in occupied:
        return None
    if match:=named_invocation_action(visible_source(setup),names,roles,releasing=release[1].lower()):
        return match[1],[part(setup,match[0],len(setup.source)),part(prior,0,len(text)),part(current,0,len(current.source))]
    return None


def skill_key(title):
    return title.casefold().replace('’',"'")


def evolved_skill_title(announcement,text):
    if announcement.casefold()!='skill evolved!':
        return None
    if (change:=NAMED_SKILL_PROGRESSION.search(text)) and re.fullmatch(TITLE_NAME,text[:change.start()]):
        if all(value is None or roman(value) is not None for value in change.group('old_rank','new_rank')):
            return change['title']


def marked_skill_use(text, styles):
    exact = set()
    for start,end in styles:
        word = text[start:end].strip()
        start += len(text[start:end])-len(text[start:end].lstrip())
        end = start+len(word)
        if not word.endswith('!') and text[end:end+1]=='!':
            word += '!'
            end += 1
        if (word.endswith('!') and re.fullmatch(r'[A-Z][\w’\x27-]*(?: [\w’\x27-]+){0,7}',word[:-1])
                and (not start or text[:start].rstrip().endswith(('.', '!', '?', '…', '—', '–')))):
            exact.add((start,end))
    return next(iter(exact)) if len(exact)==1 else None


def witnessed_skill_use(blocks,index,span,scenes,names,roles,occupied,notice,*,unmarked_release=False):
    """Bind a styled skill call to its surrounding action and one printed actor."""
    block = blocks[index]
    text = visible_source(block)
    start,end = span
    if nearby_mediated_words(blocks,index,text,start,scenes[block.id],scenes):
        return None

    def prose_at(offset):
        pos = index+offset
        if 0<=pos<len(blocks):
            row = blocks[pos]
            if row.id not in occupied and scenes[row.id]==scenes[block.id] and usable(row):
                source = visible_source(row)
                if not (QUOTE_MARK.search(source) or SKILL_BREAK.search(source) or MEDIATED_WORDS.search(source)):
                    return row,source
        return None,''

    before,lead = prose_at(-1)
    after,follow = prose_at(1)
    if unmarked_release:
        release = RELEASES_LOADED_WEAPON.fullmatch(lead)
        if (not notice or not release or not REACTS_TO_RELEASE.match(follow)
                or THOUGHT_PRONOUNS[release['possessive'].casefold()] != release['actor'].casefold()):
            return None
    opening,closing = text[:start],text[end:]
    use = f'{opening}\n{closing}'
    immediate = f'{lead}\n{use}\n{follow}'
    title = re.escape(text[start:end-1])
    recurring = re.compile(
        rf"\b(?:(?:had to|needed to|tried to) {title} again|(?:charging|using|invoking) (?:his|her) {title})\b",re.I)
    if (QUOTE_MARK.search(use) or SKILL_BREAK.search(use)
            or not (unmarked_release or notice and (SKILL_ACTION.search(immediate) or SKILL_FLIGHT.search(immediate))
                    or recurring.search(follow) and SKILL_FLIGHT.search(immediate))):
        return None

    anchors = []
    for offsets in (range(7),range(-1,-9,-1)):
        context = set()
        for offset in offsets:
            found,source = (block,use) if offset==0 else prose_at(offset)
            if not found:
                break
            mentions = list(narration_index(source,(),names,protect_titles=True))
            context.update(owner for _,_,owner in mentions)
            if len(context)>1:
                break
            actors = {owner for a,b,owner in mentions if SKILL_SUBJECT.search(source,0,a)
                      and (SKILL_SUBJECT_ACTION.match(source,b) or unmarked_release and SETS_FOOTING.match(source,b))}
            if len(actors)==1:
                anchors.append((next(iter(actors)),offset))
                break
    if len({owner for owner,_ in anchors})!=1:
        return None
    owner,_ = anchors[0]
    earliest = min(0,*(offset for _,offset in anchors))
    latest = max(0,*(offset for _,offset in anchors))
    if before and (unmarked_release or SKILL_ACTION.search(lead)):
        earliest = min(earliest,-1)
    if after and (unmarked_release or SKILL_ACTION.search(follow) or SKILL_FLIGHT.search(follow) or recurring.search(follow)):
        latest = max(latest,1)
    scope = [prose_at(off) if off else (block,use) for off in range(earliest,latest+1)]
    pronouns = {token[0].casefold() for _,source in scope for token in PRONOUN_SUBJECT.finditer(source)
                if token[0].casefold() in ('he','she')}
    if len(pronouns)>1 or any(not compatible(roles[owner],pronoun) for pronoun in pronouns):
        return None
    if any(not row or OTHER_PERSON.search(source)
           or any(other!=owner for _,_,other in narration_index(source,(),names,protect_titles=True))
           for row,source in scope):
        return None
    return owner,[*(notice or ()),*(part(row,0,len(row.source)) for row,_ in scope)]


def witnessed_unquoted_outcry(blocks,index,scene,scenes,names,roles,occupied):
    """Find a reported shout by the established focal character."""
    if index<3 or index+1>=len(blocks):
        return None
    approach,spoken,report = blocks[index-1:index+2]
    if any(not usable(block) or scenes[block.id]!=scene or block.id in occupied for block in (approach,report)):
        return None
    before = OUTCRY_POSITION.fullmatch(visible_source(approach))
    after = OUTCRY_REPORT.match(visible_source(report))
    if not before or not after or before['subject'].casefold()!=after['subject'].casefold():
        return None
    pronoun = after['subject'].casefold()
    possessive,listener_pronoun = ('his','him') if pronoun=='he' else ('her','her')
    if before['possessive']!=possessive or after['possessive']!=possessive or before['object']!=listener_pronoun:
        return None
    evidence = preceding_subject(blocks,index-1,scene,scenes,names,pronoun,occupied,marked=False)
    if not evidence:
        return None
    actor,witness = evidence
    listeners = {owner for _,_,owner in narration_index(before['listeners'],(),names,protect_titles=True)}
    if len(listeners)<2 or actor in listeners or not compatible(roles[actor],pronoun):
        return None
    return actor,[*witness,part(approach,0,len(approach.source)),part(spoken,0,len(spoken.source)),
                  part(report,0,after.end())]


TURNS_TO_ACT = re.compile(r'My turn\.', re.I)
STEADIES_COMPANION = re.compile(r'hold on(?: tight)?[,.!]', re.I)
TELLS_COMPANION = re.compile(rf'[ \t]*(?P<speaker>he|she) told {ACTOR}\.[ \t]*')
QUESTIONS_COMPARISON = re.compile(r"I(?:['’]m| am) like a what now\?", re.I)
COMPARES_PARTNER = re.compile(r"\byou(?:['’]re| are) like (?:a|an)\b", re.I)
DECLINES_HELP = re.compile(r"I (?:do not|don['’]t) need your help[.!]", re.I)
STOPS_OPPONENT = re.compile(r"No,[ \t]+you (?:do not|don['’]t)\.", re.I)
CALLS_NEXT_ROUND = re.compile(r'round (?:two|three|four|[2-4])[.!]', re.I)
OPPONENT_TRIES_TO_RISE = re.compile(
    r'\bIt (?:tried|struggled) to get up\b[^.!?]{0,95}\.[ \t]*$')
ATTACK_FOLLOWS = re.compile(
    r'(He|She) took a step\b[^.!?]{2,135}\b(?:blasted|struck|hit|punched|slashed)\b')


def italic_ranges(block):
    return {(row['source_start'],row['source_end']) for row in block.locator.get('inline_semantics', ())
            if (row['kind']=='font_style' and row.get('style') in ('italic','oblique')
                or row['kind']=='emphasis' and row.get('element')=='em')}


def reported_owner(quotes):
    speakers = {q['speaker'] for q in quotes if q.get('basis')=='explicit_reporting_clause'}
    if len(speakers)==1:
        return next(iter(speakers))


def marked_thought_before_dialogue(blocks,index,scenes,quotes,names,roles,occupied):
    block = blocks[index]
    local = quotes[block.id]
    if len(local)!=1:
        return None
    quote, = local
    printed, = quote['parts']
    text = visible_source(block)
    left,right = printed['start'],printed['end']
    if text[left:left+1] not in ('"', '“') or text[right-1:right] not in ('"', '”'):
        return None
    end = len(text[:left].rstrip())
    candidates = {start for start,stop in italic_ranges(block)
                  if start<end and stop<=left and text[stop:end].strip() in ('', '.', '?', '!', '…')}
    if len(candidates)!=1:
        return None
    start, = candidates
    thought,spoken = text[start:end],text[left+1:right-1]
    scene = scenes[block.id]
    witness = part(block,0,len(text))
    marked = part(block,start,end)

    if (not start and TURNS_TO_ACT.fullmatch(thought) and STEADIES_COMPANION.fullmatch(spoken)
            and TELLS_COMPANION.fullmatch(text[right:]) and (actor := quote.get('speaker'))
            and quote.get('basis') in ('explicit_reporting_clause','verified_cast_report')):
        earlier = quote.get('attribution_witness', {}).get('parts', ())
        if earlier or quote['basis']=='explicit_reporting_clause':
            return actor,marked,[*earlier,witness]

    if (not start and index>=2 and QUESTIONS_COMPARISON.fullmatch(thought)
            and DECLINES_HELP.fullmatch(spoken) and not text[right:].strip()):
        prior,beat = blocks[index-2:index]
        if all(usable(row) and scenes[row.id]==scene for row in (prior,beat)):
            actor,partner = reported_owner(quotes[prior.id]),reported_owner(quotes[beat.id])
            answered = any(q['speaker']==partner and COMPARES_PARTNER.search(
                               visible_source(beat)[q['parts'][0]['start']:q['parts'][0]['end']])
                           for q in quotes[beat.id])
            if actor and partner and actor!=partner and answered and quote.get('speaker') in (None,actor):
                return actor,marked,[part(prior,0,len(prior.source)),part(beat,0,len(beat.source)),witness]

    if (start and 3<=index<len(blocks)-1 and STOPS_OPPONENT.fullmatch(thought)
            and CALLS_NEXT_ROUND.fullmatch(spoken) and OPPONENT_TRIES_TO_RISE.search(text[:start])):
        before,after = blocks[index-3:index],blocks[index+1]
        if not all(usable(row) and scenes[row.id]==scene and row.id not in occupied for row in (*before,after)):
            return None
        actions = [visible_source(row) for row in before]
        attack = ATTACK_FOLLOWS.match(visible_source(after))
        if (attack and not any(QUOTE_MARK.search(row) or MEDIATED_WORDS.search(row) for row in actions)
                and (anchor := named_subject(actions[0],names))):
            actor = anchor[2]
            pronoun = attack[1].casefold()
            if (compatible(roles[actor],pronoun) and quote.get('speaker') in (None,actor)
                    and all(owner==actor for row in actions for _,_,owner in narration_index(row,(),names))):
                return actor,marked,[*(part(row,0,len(row.source)) for row in before),witness,
                                     part(after,0,len(after.source))]
    return None


ADJUSTS_WEAPON_AND_ATTACKS = re.compile(
    r'(?P<speaker>He|She) (?:set|adjusted|shortened|lengthened|gripped) (?P<possessive>his|her) '
    r'(?:chains?|axes?|blades?|staff|weapon)\b[^.!?]{3,130}\b(?:spun|swung|struck|lunged|threw)\b',
    re.I)


def skill_after_steadying_companion(blocks,index,span,scenes,quotes,names,roles,occupied,notice):
    block = blocks[index]
    if not notice or span != (0,len(block.source)) or not 0<index<len(blocks)-1:
        return None
    previous, after = blocks[index-1], blocks[index+1]
    scene = scenes[block.id]
    if (not all(usable(row) and scenes[row.id]==scene for row in (previous,after))
            or not quotes.get(previous.id) or after.id in occupied
            or nearby_mediated_words(blocks,index,visible_source(block),0,scene,scenes)):
        return None
    previous_report = marked_thought_before_dialogue(
        blocks,index-1,scenes,quotes,names,roles,occupied)
    if not previous_report:
        return None
    actor, thought, proof = previous_report
    previous_text = visible_source(previous)
    if not TURNS_TO_ACT.fullmatch(previous_text[thought['start']:thought['end']]):
        return None
    printed, = quotes[previous.id][0]['parts']
    tag = TELLS_COMPANION.fullmatch(previous_text,printed['end'])
    follow = visible_source(after)
    action = ADJUSTS_WEAPON_AND_ATTACKS.match(follow)
    if (not tag or not action or action['speaker'].casefold()!=tag['speaker']
            or THOUGHT_PRONOUNS[action['possessive'].casefold()]!=tag['speaker']
            or QUOTE_MARK.search(follow) or SKILL_BREAK.search(follow) or MEDIATED_WORDS.search(follow)
            or any(owner!=actor for _,_,owner in narration_index(follow,(),names,protect_titles=True))):
        return None
    return actor,[*notice,*proof,part(block,*span),part(after,0,len(after.source))]


FIST_PREPARATION = re.compile(r'\b(?P<actor>He|She) wound (?:his|her) fist all the way back\.', re.I)
FIST_REUSES_TECHNIQUE = re.compile(r'\b(?P<actor>He|She) dodged, turned, and brushed off an old trick\b')
FIST_CONTACT = re.compile(r'(?P<actor>He|She) caught it near the chin\b')
FIST_WARNING_ADDRESS = re.compile(rf',[ \t]+(?P<name>{ACTOR})[—–!?.]$')
CHARGED_BREATH = re.compile(rf'(?P<name>{ACTOR}) breathed out\.[ \t]+To (?:his|her) surprise, '
                             r'(?:he|she) saw (?:his|her) breath crackling\b[^.!?]*\belectricity\b')
CHARGED_BODY = re.compile(r'(?P<actor>He|She) coated (?:his|her) body with Fire Laws\.')
CHARGED_STOMP = re.compile(r'Then (?P<actor>he|she) stomped\.')
EVADES_AT_LAST_INSTANT = re.compile(r'(?P<actor>He|She) had a split-second to react\.[ \t]*')
EVADES_IMMEDIATE_STRIKE = re.compile(r'(?P<actor>He|She) skidded out of the way\b')
HOLDS_ATTENTION_FOR_ALLY = re.compile(
    rf'(?P<name>{ACTOR}) just had to survive\.[ \t]+Survive and do what damage (?:he|she) could\.[ \t]+'
    rf'(?:He|She) had to keep its attention on (?:him|her) so (?P<other>{ACTOR}) could chip away in the background\.')


def uninterrupted_skill_action(blocks, scene, scenes, names, owner, occupied):
    for block in blocks:
        if not usable(block) or scenes.get(block.id) != scene or block.id in occupied:
            return False
        source = visible_source(block)
        if (QUOTE_MARK.search(source) or SKILL_BREAK.search(source) or MEDIATED_WORDS.search(source)
                or any(actor != owner for _, _, actor in narration_index(source, (), names, protect_titles=True))):
            return False
    return True


def skill_after_an_addressed_warning(blocks, index, span, scenes, quotes, names, roles, occupied, notice):
    block = blocks[index]
    if not notice or span != (0, len(block.source)) or not 5 <= index < len(blocks) - 1:
        return None
    warning, preparation, approach, contact = (blocks[index + j] for j in (-5, -3, -2, 1))
    initial = FIST_PREPARATION.search(visible_source(preparation))
    turns = FIST_REUSES_TECHNIQUE.search(visible_source(approach))
    impact = FIST_CONTACT.match(visible_source(contact))
    warning_quotes = quotes.get(warning.id, ())
    reporter = reported_owner(warning_quotes)
    if not initial or not turns or not impact or not reporter:
        return None
    addresses = set()
    for quote in warning_quotes:
        if quote['speaker'] != reporter or len(quote['parts']) != 1:
            continue
        speech, = quote['parts']
        spoken = visible_source(warning)[speech['start']:speech['end']].strip('"“”')
        if addressed := FIST_WARNING_ADDRESS.search(spoken):
            addresses.update(addressed_owners(addressed['name'], names))
    if len(addresses) != 1:
        return None
    owner, = addresses
    scene = scenes[block.id]
    actors = {match['actor'].casefold() for match in (initial, turns, impact)}
    if (owner == reporter or scenes.get(warning.id) != scene or not usable(warning)
            or len(actors) != 1 or not compatible(roles[owner], next(iter(actors)))
            or not uninterrupted_skill_action(blocks[index - 3:index + 2], scene, scenes, names, owner, occupied)):
        return None
    return owner, [*notice, part(warning, 0, len(warning.source)),
                   *(part(row, 0, len(row.source)) for row in blocks[index - 3:index + 2])]


def skill_with_repeated_named_action(blocks, index, span, scenes, names, roles, occupied, notice):
    block = blocks[index]
    scene = scenes[block.id]
    if not 0 < index < len(blocks) - 2:
        return None
    start, end = span
    text = visible_source(block)
    title = re.escape(text[start:end - 1])
    before, after, next_action = (visible_source(blocks[index + offset]) for offset in (-1, 1, 2))
    action = EVADES_AT_LAST_INSTANT.fullmatch(text[:start])
    step = EVADES_IMMEDIATE_STRIKE.match(after)
    repeated = re.match(rf'(?:No time\.[ \t]+)?(?P<actor>He|She) had to {title} again\.', next_action, re.I)
    if action and step and repeated:
        pronouns = {match['actor'].casefold() for match in (action, step, repeated)}
        anchor_pattern = HOLDS_ATTENTION_FOR_ALLY
    else:
        charge = CHARGED_BODY.fullmatch(before)
        stomp = CHARGED_STOMP.fullmatch(next_action)
        recalled = re.match(
            rf'(?P<actor>He|She) would later realize charging (?P<possessive>his|her) {title} for\b', after, re.I)
        if not (charge and stomp and recalled and not start and end == len(text)):
            return None
        pronouns = {match['actor'].casefold() for match in (charge, stomp, recalled)}
        pronouns.add('he' if recalled['possessive'].casefold() == 'his' else 'she')
        anchor_pattern = CHARGED_BREATH
    if len(pronouns) != 1:
        return None
    pronoun, = pronouns
    for first in range(index - 1, max(-1, index - 22), -1):
        anchor = blocks[first]
        if scenes.get(anchor.id) != scene or not usable(anchor) or anchor.id in occupied:
            return None
        if not (cue := anchor_pattern.match(visible_source(anchor))):
            continue
        owners = addressed_owners(cue['name'], names)
        if len(owners) != 1:
            return None
        owner, = owners
        if 'other' in cue.groupdict():
            associates = addressed_owners(cue['other'], names)
            if len(associates) != 1 or owner in associates:
                return None
        if (not compatible(roles[owner], pronoun)
                or not uninterrupted_skill_action(blocks[first + 1:index + 3], scene, scenes, names, owner, occupied)):
            return None
        return owner, [*(notice or ()), *(part(row, 0, len(row.source)) for row in blocks[first:index + 3])]


def printed_self_reports(document, roles, scenes, fragments, *, reaction_scenes=(), tagged_questions=False,
                         ability_invocations=False, thought_introductions=False, allow_short_reaction=True,
                         pronoun_thought_tags=False, ranked_skill_invocations=False,
                         pronoun_thought_introductions=False, action_invocations=False,
                         witnessed_skill_invocations=False,unquoted_vocal_reports=False,mixed_thoughts=False,
                         unmarked_skill_releases=False,skill_after_companion_instruction=False,witnessed_thoughts=False,
                         marked_decisions=False,cued_reactions=False,direct_reactions=False,witnessed_battle_skills=False,
                         applied_skill_reactions=False,combat_reactions=False,private_reflections=False,
                         encounter_reactions=False,solo_actions=False,narrated_decisions=False,
                         health_alert_reactions=False):
    """Require the printed self-report and an independently established subject."""
    occupied = {part['block'] for fragment in fragments for part in fragment['parts']}
    cached_names = {}
    skill_notices = {}
    ranked_skills = {}
    action_skill_notices = {}
    skill_evidence = {}
    applied_skill_notices = {}
    blocks = document.blocks
    raw_source = {block.id:block.source for block in blocks}
    prior_quotes = defaultdict(list)
    seen = defaultdict(list)
    if pronoun_thought_introductions or mixed_thoughts or witnessed_thoughts or witnessed_battle_skills:
        for fragment in fragments:
            if len(fragment['parts'])==1 and fragment.get('quoted',True) and not fragment.get('spoken_form'):
                prior_quotes[fragment['parts'][0]['block']].append(fragment)
    def witnesses(proof):
        return [{**row,'visible_sha256':digest(raw_source[row['block']][row['start']:row['end']].encode())}
                for row in proof]

    for index,block in enumerate(blocks):
        if block.id in occupied:
            if mixed_thoughts and prior_quotes.get(block.id) and usable(block):
                scene = scenes[block.id]
                if scene not in cached_names:
                    cached_names[scene] = named_roles(roles,scene)
                if marked := marked_thought_before_dialogue(
                        blocks,index,scenes,prior_quotes,cached_names[scene],roles,occupied):
                    actor,span,proof = marked
                    if marked_decisions:
                        seen[block.id].append((span['start'],span['end']))
                    yield scene,actor,[span],None,witnesses(proof)
            continue
        if not usable(block):
            continue
        text = visible_source(block)
        if ranked_skill_invocations and text.strip().casefold()=='key skills:':
            if panel:=ranked_skill_panel(blocks,index,scenes,occupied):
                name,titles,proof = panel
                for title in titles:
                    ranked_skills.setdefault(title,{})[name] = proof
        if ability_invocations and index:
            previous = blocks[index-1]
            if previous.id not in occupied and usable(previous) and scenes[previous.id]==scenes[block.id]:
                introduction = visible_source(previous).strip()
                title = ability_title(introduction,text.strip())
                extended = action_ability_title(introduction,text.strip()) if action_invocations else None
                if title or extended:
                    proof = (part(previous,0,len(previous.source)),part(block,0,len(text)))
                    if title:
                        skill_notices.setdefault(title,proof)
                    if extended and extended!=title:
                        action_skill_notices.setdefault(extended,proof)
                    if witnessed_skill_invocations:
                        for printed in (title,extended):
                            if printed:
                                key = skill_key(printed)
                                skill_evidence[key] = proof
                                if applied_skill_reactions:
                                    applied_skill_notices.setdefault(key,(index-1,index))
                if applied_skill_reactions and introduction.casefold()=='skill learned:':
                    announced = ability_title(introduction[:-1]+'!',text.strip())
                    if announced:
                        base,_,rank = announced.rpartition(' ')
                        if base and roman(rank) is not None:
                            applied_skill_notices.setdefault(skill_key(base),(index-1,index))
                if witnessed_skill_invocations:
                    evolved = evolved_skill_title(introduction,text.strip())
                    if evolved:
                        key = skill_key(evolved)
                        skill_evidence[key] = (part(previous,0,len(previous.source)),part(block,0,len(text)))
                        if applied_skill_reactions:
                            applied_skill_notices.setdefault(key,(index-1,index))
        echo = SELF_ECHO.fullmatch(text)
        tagged = TAGGED_QUESTION.match(text) if tagged_questions else None
        pronoun_tag = (PRONOUN_THOUGHT_TAG.match(text) or SEPARATE_REMINDER.match(text)) if pronoun_thought_tags else None
        if pronoun_tag and pronoun_tag.re is SEPARATE_REMINDER and (
                PRONOUN_OF_SELF[pronoun_tag['self']]!=pronoun_tag['actor'].casefold()):
            pronoun_tag = None
        introduced = (introduced_question(blocks,index,text,scenes,occupied)
                      or introduced_reaction_pair(blocks,index,text,scenes,occupied)) if thought_introductions else None
        styles = italic_ranges(block)
        thought_starts = {start for start,end in styles if end==len(text)}
        thought_start = next(iter(thought_starts)) if len(thought_starts)==1 else None
        recurring = sudden = wondered = marker = personal = departed = None
        if witnessed_thoughts:
            if index:
                prior = blocks[index-1]
                if prior.id not in occupied and usable(prior) and scenes[prior.id]==scenes[block.id]:
                    if thought_start==0 and DIRECT_PROPOSAL.fullmatch(text):
                        sudden = SUDDEN_THOUGHT.fullmatch(visible_source(prior))
                    if (len(text)<=140 and RECALLED_JUDGMENT.match(text) and not QUOTE_MARK.search(text)
                            and (remembered:=RECURRING_THOUGHT.fullmatch(visible_source(prior)))
                            and THOUGHT_PRONOUNS[remembered['other']] != remembered['subject'].casefold()
                            and len(list(sentence_spans(text)))==1):
                        recurring = remembered
            if lead:=WONDERED_THOUGHT.match(text):
                if question:=DIRECT_QUESTION.match(text,lead.end()):
                    wondered = lead,question
            marker = witnessed_marker_reflection(blocks,index,text,scenes,occupied)
            if recurring:
                introduced = (recurring['actor'],(0,len(text)),[part(prior,0,len(prior.source)),part(block,0,len(text))])
            if marker:
                introduced = marker
            if thought_start is not None:
                personal = FIRST_PERSONAL_THOUGHT.search(text,0,thought_start)
            if MARKED_HESITATION.search(text) or index and text.endswith('?'):
                departed = thought_after_other_person_leaves(
                    blocks,index,text,scenes[block.id],scenes,occupied,prior_quotes,styles)
        action_start = None
        if action_invocations and text.endswith('!'):
            for start in sorted({0}|{a for a,b in styles if b in (len(text),len(text)-1)},reverse=True):
                title = text[start:-1]
                if (title in skill_notices or title in action_skill_notices) and MARKED_SKILL_NAME.fullmatch(text,start):
                    action_start = start
                    break
        pronoun_intro = None
        reflection = None
        if pronoun_thought_introductions:
            pronoun_intro = introduced_pronoun_thought(blocks,index,scenes,occupied)
            reflection = next((tag for tag in MARKED_THOUGHT_REACTION.finditer(text)
                               if tag.span('word') in styles or tag.span('thought') in styles),None)
        skill_use = marked_skill_use(text,styles) if witnessed_skill_invocations else None
        unmarked_release = (unmarked_skill_releases and skill_use is None and MARKED_SKILL_NAME.fullmatch(text)
                            and skill_key(text[:-1]) in skill_evidence)
        if unmarked_release:
            skill_use = (0,len(text))
        skill_notice = skill_evidence.get(skill_key(text[skill_use[0]:skill_use[1] - 1])) if skill_use else None
        outcry = unquoted_vocal_reports and UNQUOTED_OUTCRY.fullmatch(text)
        if (not any((echo,tagged,introduced,pronoun_tag,pronoun_intro,reflection,skill_use,outcry,sudden,wondered,departed))
                and thought_start is None and action_start is None):
            continue
        scene = scenes[block.id]
        if scene not in cached_names:
            cached_names[scene] = named_roles(roles,scene)
        names = cached_names[scene]
        if not names:
            continue
        if (tagged and len(owners:=addressed_owners(tagged['actor'],names))==1
                and not nearby_mediated_words(blocks,index,text,0,scene,scenes)):
            actor, = owners
            parts = [part(block,*tagged.span('thought'))]
            proof = [part(block,0,tagged.end())]
            report = part(block,tagged.start('actor'),tagged.end())
            observed = {'verb':'thought','actor':tagged['actor'],'block':block.id,
                        'mention_start':tagged.start('actor'),'mention_end':tagged.end('actor'),
                        'reporting_parts':[report]}
        elif introduced and len(owners:=addressed_owners(introduced[0],names))==1:
            actor, = owners
            _,span,proof = introduced
            parts = [part(block,*span)]
            observed = None
        elif sudden and (owner:=continuing_thought_subject(
                blocks,index-1,scene,scenes,names,roles,occupied,sudden['actor'].casefold(),20)):
            actor,prior_parts = owner
            parts = [part(block,0,len(text))]
            prior = blocks[index-1]
            proof = [*prior_parts,part(prior,0,len(prior.source)),*parts]
            observed = None
        elif wondered and (owner:=continuing_thought_subject(
                blocks,index,scene,scenes,names,roles,occupied,wondered[0]['actor'].casefold(),10)):
            actor,prior_parts = owner
            parts = [part(block,*wondered[1].span('thought'))]
            proof = [*prior_parts,part(block,0,parts[0]['end'])]
            observed = None
        elif personal and (owner:=thought_after_identification(
                blocks,index,scene,scenes,names,roles,prior_quotes,THOUGHT_PRONOUNS[personal['actor'].casefold()])):
            actor,prior_parts = owner
            parts = [part(block,thought_start,len(text))]
            proof = [*prior_parts,part(block,0,len(text))]
            observed = None
        elif departed:
            actor,span,proof = departed
            parts = [part(block,*span)]
            observed = None
        elif pronoun_tag and (owner:=pronoun_thought_subject(
                blocks,index,scene,scenes,names,roles,occupied,pronoun_tag['actor'].casefold())):
            actor,prior = owner
            parts = [part(block,*pronoun_tag.span('thought'))]
            proof = [*prior,part(block,0,pronoun_tag.end())]
            observed = None
        elif pronoun_intro and (owner:=pronoun_thought_subject(
                blocks,index-1,scene,scenes,names,roles,occupied,pronoun_intro,emphatic=True)):
            actor,prior = owner
            parts = [part(block,0,len(text))]
            cue = blocks[index-1]
            proof = [*prior,part(cue,0,len(cue.source)),*parts]
            observed = None
        elif reflection and index and (owner:=reflected_thought_subject(
                blocks,index,scenes,names,roles,prior_quotes.get(blocks[index-1].id,()),reflection)):
            actor,proof = owner
            parts = [part(block,*reflection.span('thought'))]
            observed = None
        elif echo and echo['lead'].strip().casefold()==echo['echo'].strip().rstrip('!?… .').casefold():
            pronoun = PRONOUN_OF_SELF[echo['reflexive'].casefold()]
            lead = echo.start('lead')+len(echo['lead'])-len(echo['lead'].lstrip())
            parts = [part(block,lead,echo.end('lead')),part(block,*echo.span('echo'))]
            actor,proof = None,[]
            if echo['actor'].casefold()==pronoun:
                marked = all(any(start<=row['start'] and end>=row['end'] for start,end in styles)
                             for row in parts)
                if result:=preceding_subject(blocks,index,scene,scenes,names,pronoun,occupied,marked=marked):
                    actor,proof = result
            elif len(owners:=addressed_owners(echo['actor'],names))==1:
                actor, = owners
            if not actor or not compatible(roles[actor],pronoun):
                continue
            report = part(block,echo.end('lead'),echo.start('echo'))
            proof = [*proof,part(block,lead,len(text))]
            observed = {'verb':echo['verb'].casefold(),'actor':echo['actor'],'block':block.id,
                        'mention_start':echo.start('actor'),'mention_end':echo.end('actor'),'reporting_parts':[report]}
        elif thought_start is not None and (tag:=THOUGHT_REPORT.search(text,0,thought_start)):
            pronoun = PRONOUN_OF_SELF[tag['self'].casefold()]
            if not direct_thought(text[thought_start:],pronoun):
                continue
            prefix = text[:tag.start()]
            if not (subject:=named_subject(prefix,names)):
                continue
            start,_,actor = subject
            if (not compatible(roles[actor],pronoun)
                    or any(match[0].casefold()!=pronoun for match in PRONOUN_SUBJECT.finditer(prefix))):
                continue
            parts = [part(block,thought_start,len(text))]
            proof = [part(block,start,len(text))]
            observed = None
        elif (scene in reaction_scenes and thought_start
              and (reaction:=marked_reaction_subject(text,thought_start,names,roles,
                                                     allow_short_reaction=allow_short_reaction))
              and not nearby_mediated_words(blocks,index,text,thought_start,scene,scenes)):
            start,reaction_start,actor = reaction
            parts = [part(block,reaction_start,len(text))]
            proof = [part(block,start,len(text))]
            observed = None
        elif (ability_invocations and thought_start is not None and text.endswith('!')
              and (notice:=skill_notices.get(text[thought_start:-1]))
              and (invocation:=invocation_subject(blocks,index,thought_start,scene,scenes,names,roles,occupied))):
            actor,invocation_proof = invocation
            parts = [part(block,thought_start,len(text))]
            proof = [*notice,*invocation_proof]
            observed = None
        elif (ranked_skill_invocations and (invocation:=ranked_invocation(text,thought_start,names,ranked_skills))
              and not nearby_mediated_words(blocks,index,text,thought_start,scene,scenes)):
            actor,panel_proof = invocation
            parts = [part(block,thought_start,len(text))]
            proof = [*panel_proof,part(block,0,len(text))]
            observed = None
        elif (action_start is not None
              and not nearby_mediated_words(blocks,index,text,action_start,scene,scenes)
              and (invocation:=witnessed_invocation_action(
                    blocks,index,action_start,styles,scene,scenes,names,roles,occupied))):
            actor,invocation_proof = invocation
            parts = [part(block,action_start,len(text))]
            title = text[action_start:-1]
            notice = skill_notices.get(title) or action_skill_notices[title]
            proof = [*notice,*invocation_proof]
            observed = None
        elif outcry and (attribution:=witnessed_unquoted_outcry(
                blocks,index,scene,scenes,names,roles,occupied)):
            actor,proof = attribution
            parts = [part(block,0,len(text))]
            observed = None
        elif skill_use and (invocation:=witnessed_skill_use(
                blocks,index,skill_use,scenes,names,roles,occupied,
                skill_notice,unmarked_release=unmarked_release)
                or skill_after_companion_instruction and not unmarked_release and skill_after_steadying_companion(
                    blocks,index,skill_use,scenes,prior_quotes,names,roles,occupied,skill_notice)
                or witnessed_battle_skills and not unmarked_release and not nearby_mediated_words(
                    blocks,index,text,skill_use[0],scene,scenes) and (
                    skill_after_an_addressed_warning(
                        blocks,index,skill_use,scenes,prior_quotes,names,roles,occupied,skill_notice)
                    or skill_with_repeated_named_action(
                        blocks,index,skill_use,scenes,names,roles,occupied,skill_notice))):
            actor,proof = invocation
            parts = [part(block,*skill_use)]
            observed = None
        else:
            continue
        if marked_decisions:
            for row in parts:
                seen[row['block']].append((row['start'],row['end']))
        yield scene,actor,parts,observed,witnesses(proof)
        if (witnessed_thoughts and pronoun_tag and pronoun_tag.re is SEPARATE_REMINDER
                and parts==[part(block,*pronoun_tag.span('thought'))]
                and (repeat:=REPEATS_SELF_COMMAND.fullmatch(text,pronoun_tag.end()))
                and repeat.span('thought') in styles):
            repeated = [part(block,*repeat.span('thought'))]
            witness = [*proof[:-1],part(block,0,len(text))]
            if marked_decisions:
                seen[block.id].append(repeat.span('thought'))
            yield scene,actor,repeated,None,witnesses(witness)
    if marked_decisions:
        from .dialogue_marked_decisions import witnessed_marked_decisions

        yield from witnessed_marked_decisions(blocks,scenes,roles,fragments,occupied,seen,
                                              cued_reactions=cued_reactions,direct_reactions=direct_reactions,
                                              applied_skills=applied_skill_notices if applied_skill_reactions else None,
                                              combat_reactions=combat_reactions,private_reflections=private_reflections,
                                              encounter_reactions=encounter_reactions,solo_actions=solo_actions,
                                              narrated_decisions=narrated_decisions,
                                              health_alert_reactions=health_alert_reactions)


# A direct sentence with an explicit performer. Treat the attribution as
# narration and keep these events separate from spoken quotation exchanges.
MENTAL_TAG = re.compile(
    rf"(?:^|(?<=[.!?])\s+)(?P<body>[A-Z][^.!?;:\n“”\"«»]{{1,235}}?[,!?…])\s+"
    rf"(?:(?P<subject>{ACTOR}) (?:thought|wondered|mused)(?: to (?:himself|herself))?"
    rf"|(?:thought|wondered|mused) (?P<inverted>{ACTOR}))[.!?](?=\s|$)")
DIRECT_LEAD = re.compile(
    rf"(?:^|(?<=[.!?])\s+)(?P<subject>{ACTOR}) "
    r"(?:(?P<reading>read|reads|recited) (?:(?:the |a |her |his |their )?"
    r"(?:system |game |printed |written )?(?:letter|note|notice|message|alert|instructions?|sign|words) )?"
    rf"(?:aloud|out loud)(?: to {ACTOR})?"
    r"|(?P<thinking>thought|wondered|mused)(?: to (?:himself|herself))?(?P<silent> in silence| silently| inwardly)?)"
    r"(?P<mark>[.:])\s*")
DIRECT_ADDRESS = re.compile(
    r"(?:I|We|My|Our|You|Your|Please|Stop|Choose|Enter|Select|Don['’]t|Return|Quiet)\b")
INDIRECT = re.compile(r"\b(?:said|asked|shouted|thought|wondered|wrote|whispered|read|replied)\b")


def _direct_sentence(body):
    return DIRECT_ADDRESS.match(body) or COMMAND.match(body) or DIRECT_QUESTION.fullmatch(body)


def _direct_ranges(text, following):
    for tag in MENTAL_TAG.finditer(text):
        body = tag['body']
        if _direct_sentence(body) and not INDIRECT.search(body):
            yield tag['subject'] or tag['inverted'], 0, tag.span('body'), 'private_thought'
    for tag in DIRECT_LEAD.finditer(text):
        if tag['mark']=='.' and not (tag['reading'] or tag['silent']):
            continue
        offset = int(tag.end()==len(text))
        target,start = (following,0) if offset else (text,tag.end())
        if not target or not target[start].isupper():
            continue
        first = next(sentence_spans(target[start:]),None)
        if not first:
            continue
        body = first['text']
        if (len(body)>240 or re.search(r'["“”«»\n]',body) or INDIRECT.search(body)
                or not body.endswith(('.','?','!','…'))
                or not (_direct_sentence(body) or tag['mark']==':' and tag['reading'])):
            continue
        yield tag['subject'],offset,(start,start+len(body)),'read_aloud' if tag['reading'] else 'private_thought'


def explicit_readings(analysis):
    """Recover only named, direct thoughts and oral readings in unclaimed prose."""
    from .cast_displays import LABEL_PROTECTED
    from .dialogue_identity import bare_name_candidates, bare_reporting_name, bind_names

    blocks = analysis.document.blocks
    graph = analysis.discovery
    scenes = graph['block_scenes']
    quoted = {p['block'] for q in graph['quotation_fragments'] for p in q['parts']}
    def available(b):
        return (b.id not in quoted and usable(b) and not analysis.displayed.get(b.id)
                and not any(x['kind'] in LABEL_PROTECTED for x in b.locator.get('inline_semantics',()))
                and not analysis.source_spans(b))

    occupied = defaultdict(list)
    for i,lead in enumerate(blocks):
        if not re.search(r'\b(?:thought|wondered|mused|aloud|out loud)\b',lead.source) or not available(lead):
            continue
        scene = scenes.get(lead.id)
        if scene is None:
            continue
        text = visible_source(lead,unified=True)
        following = ''
        if i+1<len(blocks):
            next_block = blocks[i+1]
            if (next_block.chapter==lead.chapter and scenes.get(next_block.id)==scene
                    and available(next_block)):
                following = visible_source(next_block,unified=True)
        for label,offset,(start,end),kind in _direct_ranges(text,following):
            b = blocks[i+offset]
            if (not bare_reporting_name(label) or label.partition(' ')[0] in ('Then','And','But','If')
                    or any(start<hi and lo<end for lo,hi in occupied[b.id])):
                continue
            owners = bare_name_candidates(label,analysis.roles,scene)
            if len(owners)==1:
                actor = next(iter(owners))
            elif not owners and not any(label in (v['label'],*v.get('aliases',())) for v in analysis.roles.values()):
                bindings,_ = bind_names({(label,None):label},analysis.roles,analysis.document.source_sha256)
                actor = bindings.get((label,None))
            else:
                continue
            if not actor:
                continue
            occupied[b.id].append((start,end))
            yield {**part(b,start,end),'speaker':actor,'basis':kind,
                   'sha256':digest(b.source[start:end].encode()),
                   'witnesses':[{'block':v.id,'sha256':digest(v.source.encode())} for v in blocks[i:i+offset+1]]}
