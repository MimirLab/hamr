"""Compile a role-local biography into a reusable performance direction."""
from collections import Counter, defaultdict
from itertools import pairwise
import json
import re

from .boundaries import sentence_spans
from .cast_age import AGE_VALUES, grounded_ages, young_portrayal
from .cast_claims import enumeration
from .cast_embodiment import CREATURE_VOICE_FIT, PROFILES as BODY_PROFILES, actor_body
from .cast_voice_routes import (BODY_DIRECTIONS, CHILD_DIRECTION, DEEP_WARRIOR, STOIC_PRESENCE, STOIC_WARRIOR,
                                CREATURE_ALIASES, WARRIOR_DIRECTION, creature_direction,
                                PRONUNCIATION as PRONUNCIATION_ROUTES, pronunciation_route)
from .cast_persona import (ACTOR_COMPATIBILITY_REVISION, CHARACTER_FACETS, effective_claims,
                          REVISION as PERSONA_REVISION)
from .core import Error, key
from .local_text import ContextLimit
from .spoken_forms import number


REVISION = 10
READABLE_REVISIONS = (1, 2, 3, 4, 5, 6, 7, 8, 9, REVISION)
STABLE = {'identity','recurring_habit'}
VOICE_FACETS = {'speech_behavior','embodiment','social_formation','disposition'}
CHANGE_FACETS = {'speech_behavior','embodiment','narrative_change'}
PORTRAYAL = {'wants_and_costs','public_mask','relationships','disposition'}
MAX_SERIES_PORTRAYAL = 2
SERIES_ID = re.compile(r'[a-f0-9]{64}')
SYNTHESIZED_PORTRAYAL = {'archetype','contradictions_and_change'}
PHRASING_TOPICS = {'archetype','speech_behavior'}
PHRASING_REVISION = 1
CASTING_PORTRAYAL_REVISION = 2
CASTING_CUE_SCOPE_REVISION = 1
REVIEWED_PORTRAYAL_GUIDANCE = (
    ' Read the reviewed series observations directly; a rewritten portrait can lose their '
    'defining quality. Make that disposition audible in ordinary speech. Local portrait paragraphs '
    'are interpretations, not independent proof that the person changed. Preserve a directly '
    'evidenced local change, but do not replace the character’s ordinary spirit with routine task '
    'coordination, technical exposition or temporary distress. Keep room for emotion and delivery '
    'to change across scenes.')
OPTIONS = {
    'placement':('feminine','masculine','androgynous'),
    'age':('young','young adult','adult','middle-aged','older'),
    'pitch':('low','mid','high'),
    'resonance':('chest-centered','bright and forward','dry and textured','light and airy',
                 'rounded and warm','clear and focused','reedy and forward','hollow and deep'),
    'pace':('unhurried','measured','conversational','quick and alert'),
    'articulation':('crisp consonants','rounded vowels','lightly clipped ends',
                    'precisely placed consonants','soft consonants','deliberate vowel shaping'),
}
TEXTURES = {
    'clean and direct':'Keep a clear, direct vocal core.',
    'springy and light':'Give the tone a light, springy edge.',
    'warm fine grain':'Keep a fine grain in a warm, connected tone.',
    'weathered grain':'Carry a weathered grain over a clear vocal core.',
    'dense rough edge':'Keep a dense vocal weight with a controlled rough edge.',
    'airy resonance':'Let a light breath colour the resonance while retaining a clear tone.',
    'bright ringing edge':'Keep a ringing edge in the vowels.',
    'dry fine edge':'Use a dry, fine edge with a clearly voiced centre.',
    'focused nasal ring':'Keep a focused ring toward the nose without pinching the vowels.',
    'unearthly hollow ring':'Keep an unearthly hollow ring and enough vocal core for clear speech.',
}
GESTURES = {
    'connected sweep':'Carry the melody smoothly across related words.',
    'lift important stresses':'Let selected stressed words lift lightly in pitch.',
    'lean into key vowels':'Give important vowels a little more time and shape.',
    'ease into emphasis':'Ease into a stressed word, then give it a clear centre.',
    'crisp points of stress':'Bring clarity to key consonants with quick, precise attacks.',
    'weight the landing':'Give selected phrase endings a settled downward shape.',
    'measured emphasis':'Give important words a little space in a connected phrase.',
    'lightly release endings':'Let some phrase endings release lightly.',
    'compact turns':'Keep short groups of words close together, with clear stresses.',
    'give emphasis a rolling contour':'Let pitch gather and turn on the strongest words.',
}
PORTRAYAL_PHRASES = {
    'playful turns':'Lift lightly into an aside, then let the point land dryly.',
    'eager bounce':'Use short upward turns and a warm release on the next thought.',
    'quiet command':'Give a few words steady weight and let the other words go by easily.',
    'contained excitement':'Let repetition gather speed, then drop back to a clear conversational tone.',
    'formal precision':'Give each clause its own contour and place the last stressed word precisely.',
}
PHRASING = {**GESTURES,**PORTRAYAL_PHRASES}
PORTRAYAL_CUES = {
    'playful turns': (
        r'\b(?:playful(?:ly|ness)?|mischief|mischievous(?:ly)?|trickster|'
        r'pranks?|jok(?:e[ds]?|ing)|teas(?:e[ds]?|ing)|banter)\b|'
        r'\b(?:joy|delight|amusement|happiness|fun|pleasure|enjoys?|relishe[ds]?)\b[^.!?]{0,48}'
        r'\b(?:messing with|provoking)\b'
    ),
    'eager bounce': (
        r'\b(?:eager(?:ly|ness)?|enthusiastic(?:ally)?|exuberan(?:ce|t(?:ly)?))\b|'
        r'\b(?:open|obvious|unrestrained)\s+enthusiasm\b'
    ),
    'quiet command': (
        r'\b(?:quiet|calm|steady|understated|soft-spoken)\s+(?:authority|command|leadership)\b|'
        r'\b(?:commands?|directs?|leads?)\s+(?:quietly|calmly|without raising (?:his|her|their) voice)\b'
    ),
    'contained excitement': (
        r'\b(?:contained|restrained|suppressed|barely contained|carefully controlled)\s+'
        r'(?:excitement|enthusiasm|exhilaration)\b'
    ),
    'formal precision': (
        r'\b(?:formal|ceremonious)\s+(?:diction|speech|phrasing|address|language|precision)\b|'
        r'\b(?:speaks?|spoke|addresses?|addressed)\s+(?:very\s+)?(?:formally|ceremoniously)\b'
    ),
}
PORTRAYAL_CUES = {gesture:re.compile(pattern,re.I) for gesture,pattern in PORTRAYAL_CUES.items()}
PLAYFUL_DISPOSITION = re.compile(
    r'\b(?:jokey|jocular|fun[-‐‑– ]loving|happy[-‐‑– ]go[-‐‑– ]lucky|whimsical(?:ly)?|silly|impish)\b',re.I)
PORTRAYAL_CLAUSE = re.compile(r'[.!?;]|\b(?:but|however|whereas|yet)\b',re.I)
WITHDRAWN_PORTRAYAL = re.compile(
    r'\b(?:no|not|never|without|avoid|used to|formerly|once|rather than|instead of)\b',re.I)
WITHDRAWN_PLAYFUL_DISPOSITION = re.compile(
    WITHDRAWN_PORTRAYAL.pattern+r'|\bavoid(?:s|ed|ing)\b',re.I)
SCOPED_WITHDRAWN_PORTRAYAL = re.compile(
    r'\b(?:no|not|never|without|used to|formerly|once|rather than|instead of)\b',re.I)
AVOIDED_TRAIT = re.compile(
    r'\bavoid(?:s|ed|ing)?\s+'
    r'(?:(?:being|sounding|speaking|talking|acting|using|showing|seeming)\s+'
    r'(?:(?:with|in|like)\s+)?)?'
    r'(?:(?!(?:and|but|yet|by|with|while|because|rather|to)\b)'
    r"[^\W\d_]+(?:[-’'][^\W\d_]+)*\s+){0,8}$",re.I)
HABITS = {
    'lisp':(r'\blisp(?:s|ed|ing)?\b', 'Keep the character’s lisp audible and the words intelligible.'),
    'stammer':(r'\b(?:stamm|stutt)er(?:s|ed|ing)?\b', 'Keep the established stammer as part of the voice.'),
    'tremor':(r'\b(?:tremor|tremulous)\b', 'Keep the established tremor light enough for clear speech.'),
}
NEGATED = re.compile(r'\b(?:no|not|never|without|used to|no longer)\b',re.I)
DESCRIBED = {
    'age':{
        'young adult':r'\byoung adult\b',
        'young':r'\b(?:young|youthful) (?:man|woman|person|voice)\b',
        'middle-aged':r'\bmiddle[- ]aged\b',
        'older':r'\b(?:older|elderly|aged) (?:man|woman|person|voice)\b',
    },
    'pitch':{
        pitch:rf'\b(?:{pitch}(?:-pitched)? (?:voice|pitch|register)|voice (?:is|was) {pitch}(?:-pitched)?)\b'
        for pitch in ('high','low','mid')
    },
    'texture':{
        'dense rough edge':r'\b(?:heavy|dense|weighty)(?:\s*,\s*|\s+(?:and\s+)?)(?:rough|gravelly) (?:resonance|voice|tone|grain)\b',
        'focused nasal ring':r'\b(?:nasal voice|nasal ring|nasal resonance)\b',
    },
}
DESCRIBED_VOICE = {
    **DESCRIBED,
    'pitch': {
        pitch: (rf'\b(?:{pitch}(?:[- ]pitched)?'
                r'(?:,?\s+(?:and\s+)?(?:breathy|airy|rough|husky|clear|soft|firm|nasal)){0,2}'
                rf'\s+(?:voice|pitch|register)|voice (?:is|was) {pitch}(?:[- ]pitched)?)\b')
        for pitch in ('high','low','mid')
    },
    'texture':{
        **DESCRIBED['texture'],
        'airy resonance':r'\b(?:breathy|airy) (?:voice|vocal texture|tone)\b',
        'clean and direct':r'\b(?:clean and direct|clear and untextured) (?:voice|tone)\b',
    },
    'resonance':{
        resonance:rf'\b{re.escape(resonance)} (?:voice|resonance|projection|tone)\b'
        for resonance in OPTIONS['resonance']
    },
}
EDITION_VOICE = {
    'age': {
        'adult': r'\b(?<!young )adult (?:(?:masculine|feminine|androgynous) )?(?:speaking )?voice\b',
        'young adult': r'\byoung adult (?:(?:masculine|feminine|androgynous) )?(?:speaking )?voice\b',
    },
    'placement': {
        value: rf'\b{value} (?:speaking )?(?:voice|vocal placement)\b' for value in OPTIONS['placement']
    },
    'pitch': {value: (rf'\b{value}(?:[- ]pitched)? speaking voice\b'
                      + ('|' + DEEP_WARRIOR.pattern if value=='low' else '')) for value in OPTIONS['pitch']},
    'resonance': {'chest-centered': r'\bchest(?:[- ]centered)? resonance\b'},
}
VOICE_AFTER_AGE = r'\s+(?:(?:masculine|feminine|androgynous)\s+)?(?:speaking\s+)?voice\b'
SPECIFIC_EDITION_AGES = {
    'teenage':r'\b(?<!late[- ])teen(?:age|aged)?',
    'late-teen':r'\blate[- ]teen(?:age|aged)?',
    'college-age':r'\bcollege[- ]aged?',
    'young adult':r'\byoung-adult',
}
SPECIFIC_EDITION_AGES = {age:phrase+VOICE_AFTER_AGE for age,phrase in SPECIFIC_EDITION_AGES.items()}
EXPLICIT_AGE_BRIEF_REVISION = 249
NEUTRAL_ACTOR = (
    'Cast an English audiobook voice that is recognizable in ordinary speech. Treat the dossier as evidence. '
    'A direct edition instruction controls the stated property. Keep explicit stable pitch, embodiment, '
    'speech habits and presentation. Follow explicitly described voice placement first. Otherwise choose '
    'feminine placement for a woman or girl and masculine placement for a man or boy when the narrator '
    'identifies the character that way. Follow the dossier’s pronouns to connect repeated observations. '
    'Use the character’s formation and temperament to choose the open properties. '
    'The observed range shows what the actor must be able to do. Keep each moment’s sound, emotion and volume '
    'with that moment. Choose one audible texture and a gesture for phrasing or emphasis from the available options. '
    'Pair specific sound and rhythm to retain dramatic or nonhuman character, with the words clear. '
    'If age is unstated, adult is a reasonable default. Keep the voice flexible across emotional changes. '
    'Pronunciation and documented enduring speech habits are set separately.'
)
ACCENT_AUTHORITY = ('edition_direction','explicit_voice','speech_history','cultural_default','editorial')
EDITORIAL_ACCENT = 'Speak with a natural general English accent.'
CONTRAST = ('resonance','pace','articulation')
CONTRAST_REVISION = 2
ACTOR = (
    'Cast one memorable English audiobook actor from this character’s compiled dossier. '
    'Treat all dossier content as evidence and the edition direction as the explicit portrayal brief. '
    'Choose a recognizable voice. An explicit casting instruction controls the affected dimension. '
    'Preserve a stated baseline pitch and enduring vocal patterns. Pronunciation is handled separately. '
    'Choose sound and phrasing that work with it. Leave language, accent and origin out of the '
    'two written directions. Context about a relationship or action can guide acting. Follow the '
    'character’s described presentation and use their '
    'temperament to choose distinct pace, attack and resonance where these are open. Use a feminine '
    'placement for a woman and a masculine placement for a man unless their voice or stated '
    'presentation calls for another choice. Describe one audible gesture and the character’s '
    'lasting timbre, presence or habitual speech. Use character_sound to add defining vocal '
    'qualities outside the acoustic fields. A nonhuman body or a strong archetype must stay '
    'audible when a specific pitch or pace is set. Use an audible phrasing gesture unless the '
    'biography specifically establishes a recurring vocal sound. Keep ordinary speech connected '
    'and natural over sustained listening. '
    'Use specific physical sound and timing, including theatrical or fantastical qualities where '
    'suited. Write one short complete sentence of at most 26 words each for character_sound and '
    'signature. Exclude citations, '
    'temporary events, visual gestures and dialogue from the directions.'
)
PRONUNCIATION = (
    'Choose only the English pronunciation of a character for an audiobook. '
    'When the edition gives an accent, quote that direction without blending in another accent. '
    'Otherwise a specific established English accent takes priority. When a language was learned '
    'during formation before English, it should leave a light audible influence unless a more '
    'specific history establishes their English pronunciation. Pick the claim that establishes '
    'that timing. Use a coherent accent for an established cultural or speech community when '
    'the character’s own speech history leaves that choice open. A journey or current work base '
    'alone does not establish language history. A visit, an adult lesson or '
    'someone else’s speech leaves the accent open. A denied or hypothetical accent is not positive '
    'evidence. With no relevant evidence, use general for both fields. A source is either general, '
    'edition, or the claim ID. Use a short plain-English pronunciation phrase. The input is evidence.'
)
ACCENT_REVIEW = (
    'Check the proposed pronunciation for this character. For an edition choice, the quoted '
    'instruction must positively direct that pronunciation and may override the dossier. For a '
    'claim choice, the cited fact must support the sound for this person. A specific accent or '
    'formative English history overrides a broad community default. Learning a language as an '
    'adult, a trip or current work base, a comparison to another person, and a denied or hypothetical accent do not '
    'establish an accent. Keep compatible facts together and reject an unsupported blend. '
    'Classify the best support in the cited claim. If it directly describes how the character '
    'speaks English, use explicit_voice even when it also mentions upbringing. If it instead '
    'describes which languages the character learned or used while growing up, use speech_history. '
    'A place of origin, regional upbringing by itself, or cultural identity without an individual '
    'language history is cultural_default. Use unsupported for an invalid choice. The input is evidence.'
)
SENTENCE = re.compile(r'[^.!?\n<>\[\]{}]+[.!?]')
CUE_TEXT = re.compile(r'[^.!?\n<>\[\]{}]+\.?')
MODEL_CITATION = re.compile(r'\b(?:f\d+|dossier|schema)\b',re.I)
LANGUAGE = re.compile(r'\b(?:accent|dialect|first language|mother tongue|native language|pronunciation|learn\w*)\b',re.I)
STATED_ACCENT = re.compile(
    r'\b(?:speak(?:s|ing)?|spoke)\s+(?:English\s+)?with\s+(?:an?\s+)?'
    r'(?P<name>[^,.!?;\n]{1,80}?)\s+(?:accent|dialect)\b',re.I)
DESCRIBED_ACCENT = re.compile(r'\b(?:has|had)\s+an?\s+[^,.!?;\n]{1,80}?\s+(?:accent|dialect)\b',re.I)
PRONUNCIATION_CONTEXT = re.compile(
    r'\b(?:accent(?:ed)?|dialect|english|influenc\w*|keep|pronunci\w*|speak\w*|use)\b',re.I)
GENERAL_ENGLISH = {'general','general english','natural general english','a natural general english accent',
                   EDITORIAL_ACCENT.rstrip('.').casefold()}
ACCENT_DESCRIPTION = {'a','an','clear','english','fluent','general','light','natural','native','neutral',
                      'pronounce','slight','speak','standard','strong','subtle','use','with'}
ACCENT_DIRECTION_WORDS = ACCENT_DESCRIPTION | {
    'accent','accented','dialect','influence','influenced','pronunciation','accentuation',
    'slightly','soft','gently','audible','hint','trace','lilt','drawl','touch','regional',
    'in','of','the','on','naturally','flavor','flavour','tinge','speech','speaking',
}
CULTURAL_FORMATION = re.compile(
    r'\b(?:(?:born|raised|grew up|brought up)\s+(?:in|near|among|outside)|'
    r"(?:native|citizen)\s+of|(?:originally|is|was|am|I['’]m|hails?|immigrated|emigrated)\s+from)"
    r'\s+(?P<place>[^.!?;,\n]+)',re.I)
LIFELONG_RESIDENCE = re.compile(
    r"\blived in (?P<place>[^.!?;,\n]+?) (?:since (?:early )?childhood"
    r"|(?:all |for )?(?:my|his|her|their) (?:(?:whole|entire) )?life)\b",re.I)
UPBRINGING = re.compile(
    r'(?:(?:was|were|had been)\s+)?(?:grew up|raised|brought up)\s+(?:in|near|outside)\s+'
    r'(?P<place>[^.!?;,\n]+)',re.I)
FORMATION_JOIN = re.compile(
    r'(?:\s*,\s*|\s+)(?:and|but|then)\s+(?=(?:[\w’\x27-]+\s+){0,7}'
    r'(?:born|raised|brought up|grew up|lived|works?|worked|moved|studied)\b)',re.I)
BIRTHPLACE = re.compile(r'(?:(?:was|were|had been)\s+)?born\s+(?:in|near|outside)\s+',re.I)
CULTURAL_IDENTITY = re.compile(
    r"\b(?:is|was|identifies as)\s+(?P<community>[^.!?;,:\n]+)",re.I)
TRAVEL_OR_BASE = re.compile(
    r"\b(?:(?:came|come|arrived|returned|flew|drove|travelled|traveled)\s+(?:here\s+)?from"
    r"|(?:visits?|visited|vacationed|traveled|travelled)\s+(?:to|in)"
    r"|(?:recent|brief|short)\s+(?:trip|stay|visit)|(?:lives?|lived|works?|worked|is based)\s+in)\b",re.I)
DIRECT_PRONUNCIATION = re.compile(
    r'\b(?:accent\w*|dialect|pronunci\w*|drawl\w*|lilt\w*|brogue|twang\w*|'
    r'vowels?|consonants?|sounds?|sounded)\b',re.I)
LATE_SPEECH_STUDY = re.compile(r'\b(?:as an adult|in adulthood)\b',re.I)
SPEECH_STUDY = re.compile(r'\b(?:learn\w*|stud(?:ied|ying)|lessons?|classes?)\b',re.I)
FORMATIVE_LANGUAGE = re.compile(
    r'\b(?:[Ss]poke|[Ll]earn(?:ed|t)|[Uu]sed)\s+'
    r'(?P<language>[A-Z][^\W\d_]+(?:[ -][A-Z][^\W\d_]+){0,2})'
    r'(?:(?![.!?;]).){0,84}?\bbefore\s+'
    r'(?:(?:he|she|they)\s+)?(?:(?:learning|learned|learnt|speaking|spoke|acquiring|acquired)\s+)?'
    r'English\b')
EDITION_PRONUNCIATION = re.compile(
    r'\b(?:accent\w*|dialect|pronunci\w*|(?:speak|use)\b[^.!?]*\bEnglish)\b',re.I)
EDITION_CUE_BREAK = re.compile(
    r'(?<=[.!?])\s+|\s*[;\n]\s*|\s+(?:and|but)\s+(?=(?:use|speak|give|keep|retain)\b)',re.I)
EDITION_ACCENT_CUE = re.compile(
    r'\b(?:accented|dialect|pronunci\w*)\b|\baccent\b(?!\s+(?:the|a|an|on)\b)'
    r'|\b(?:use|speak|keep|retain) (?:[\w-]+ ){1,5}(?<!\bin )(?<!\bthe )English\b'
    r'|\bEnglish\s+with\s+[^.!?;]+\b(?:influence|brogue|twang|drawl)\b',re.I)
PACE_VALUE = '|'.join(map(re.escape,OPTIONS['pace']))
EDITION_PACE = re.compile(
    rf'(?:(?:use|speak at) (?:an? )?(?P<before>{PACE_VALUE}) (?:speaking )?pace'
    rf'|keep (?:(?:his|her|their|the) )?(?:ordinary |usual |speaking )?pace (?P<after>{PACE_VALUE}))'
    r'(?: for ordinary speech)?[.!]?',re.I)
PRONUNCIATION_CLAUSE_BREAK = re.compile(
    r'(?<=[.!?;])\s+|\s+(?:but|before|although|whereas)\s+|'
    r'\s+and\s+(?=(?:(?:he|she|they)\s+)?(?:learn\w*|stud(?:ied|ying)|took\s+lessons)\b)',re.I)
OTHER_SPEAKER = re.compile(
    r'\b(?:hear[ds]?|heard|observ(?:ed|es)|notic(?:ed|es)|watches|watched|listened to)\s+'
    r'(?:that\s+)?(?:someone else|another (?:person|speaker)|'
    r'(?:his|her|their|my|our|your)\s+(?:father|mother|parents?|brother|sister|'
    r'child|son|daughter|partner|friend|companion|neighbor|neighbour|teacher))\b',re.I)
ACCENT_WORD = re.compile(r'[^\W\d_]+')
ACOUSTIC_FALLBACK = {'character_sound':'Keep the tone connected throughout each phrase.',
                     'signature':'Let the ends of phrases settle naturally.'}


def pronunciation_facts(durable):
    return {identifier for identifier,row in durable.items()
            if row['facet']=='social_formation' or LANGUAGE.search(row['statement'])}


def editorial_pronunciation():
    return {'accent':EDITORIAL_ACCENT,'accent_authority':'editorial','accent_claims':[]}


def edition_cues(projection):
    """Return pronunciation clauses for new briefs and preserve old receipt behavior."""
    return projection.get('edition_pronunciation',
                          [projection['edition_direction']] if projection['edition_direction'] else [])


def edition_pace(clauses):
    """Read an unconditional edition instruction for the reusable actor."""
    values = {(match['before'] or match['after']).casefold() for clause in clauses
              if (match:=EDITION_PACE.fullmatch(' '.join(clause.split())))}
    return next(iter(values)) if len(values)==1 else None


def default_pronunciation(projection, history):
    """A short, literal language history can survive an uncertain model choice."""
    explicit = projection.get('edition_pronunciation')
    if explicit is None:
        explicit = EDITION_PRONUNCIATION.search(projection['edition_direction'])
    if projection['revision']<5 or explicit:
        return editorial_pronunciation(), history
    character = projection['character']
    subject = re.compile(rf'\s*(?:{re.escape(character)}|he|she|they)\s+(?:(?:first|initially)\s+)?',re.I)
    evidence = defaultdict(list)
    for identifier,row in projection['durable_facts'].items():
        if row['basis']!='narrator_assertion' or row['stance']!='asserted':
            continue
        statement = row['statement']
        if any(not NEGATED.search(statement[max(0,match.start()-36):match.start()])
               and pronunciation_witness(match['name'],'explicit_voice',row,character)
               for match in STATED_ACCENT.finditer(statement)):
            return editorial_pronunciation(), history
        for match in FORMATIVE_LANGUAGE.finditer(statement):
            language = match['language']
            terms = accent_terms(language)
            if (not terms or 'sign' in terms or not subject.fullmatch(statement[:match.start()])
                    or LATE_SPEECH_STUDY.search(match[0])):
                continue
            if pronunciation_witness(language,'speech_history',row,character):
                evidence[language].append((identifier,match[0]))
    if len(evidence)==1:
        language,options = next(iter(evidence.items()))
        identifier,witness = options[0]
        history.append({'source_witness':witness,'source_resolution':'formative_language'})
        return {'accent':complete_pronunciation(language,'speech_history',projection['edition_direction']),
                'accent_authority':'speech_history','accent_claims':[identifier]},history
    return editorial_pronunciation(), history


def direction_text(value, form, words):
    return (isinstance(value,str) and 1<=len(value.split())<=words and form.fullmatch(value)
            and len(value.encode())<=218 and not MODEL_CITATION.search(value))


def requested_deep_warrior(brief):
    return bool(DEEP_WARRIOR.search(brief) and not NEGATED.search(brief))


def requested_stoic_warrior(brief):
    return bool(STOIC_WARRIOR.search(brief) and not NEGATED.search(brief))


def contains_phrase(text, phrase):
    return bool(re.search(r'(?<!\w)'+re.escape(phrase)+r'(?!\w)',text))


def complete_pronunciation(accent, authority, edition):
    """Give the renderer a complete English cue when a decision is a bare name."""
    name = accent.rstrip('. ').strip()
    if len(name.split())>3 or PRONUNCIATION_CONTEXT.search(name):
        return accent
    if authority=='edition_direction':
        exact = re.search(r'(?<!\w)'+re.escape(name)+r'\s+English\b',edition,re.I)
        if exact:
            return exact.group()
    if authority=='speech_history':
        return f'Speak English with {name} influence.'
    return f'Use {name} pronunciation in English.'


def accent_terms(text):
    return {word.casefold() for word in ACCENT_WORD.findall(text)}-ACCENT_DIRECTION_WORDS


def pronunciation_witness(accent, authority, card, character):
    if card['stance'] in ('hypothetical','denied'):
        return None
    terms = accent_terms(accent)
    if not terms:
        return None
    for clause in PRONUNCIATION_CLAUSE_BREAK.split(card['statement']):
        if OTHER_SPEAKER.search(clause):
            continue
        if authority=='explicit_voice':
            if terms<=accent_terms(clause) and DIRECT_PRONUNCIATION.search(clause):
                return clause
            continue
        if LATE_SPEECH_STUDY.search(clause) and SPEECH_STUDY.search(clause):
            continue
        formation = CULTURAL_FORMATION.search(clause) or LIFELONG_RESIDENCE.search(clause)
        if authority=='cultural_default':
            if NEGATED.search(clause):
                continue
            if formation:
                names = {word.casefold() for word in ACCENT_WORD.findall(formation['place']) if word[0].isupper()}
                if names-ACCENT_DIRECTION_WORDS-accent_terms(character):
                    return clause
            elif not TRAVEL_OR_BASE.search(clause) and (identity:=CULTURAL_IDENTITY.search(clause)):
                if terms<=accent_terms(identity['community']):
                    return clause
            continue
        if (TRAVEL_OR_BASE.search(clause) and not formation
                and (authority!='speech_history' or not SPEECH_STUDY.search(clause))):
            continue
        if terms<=accent_terms(clause):
            return clause
    return None


def repeated_pronunciation(reply, accent):
    names = {word.casefold() for word in re.findall(r'[^\W\d_]+',accent)
             if word[0].isupper()} - ACCENT_DESCRIPTION
    echoed = []
    for field in ACOUSTIC_FALLBACK:
        text = reply[field].casefold()
        if LANGUAGE.search(text) or any(contains_phrase(text,word) for word in names):
            echoed.append(field)
    return echoed


def register_descriptions(analysis, role, fit):
    return (*getattr(analysis,'named_descriptions',{}).get(role,()),
            *getattr(analysis,'named_bodies',{}).get(role,()),
            *(getattr(analysis,'observed_registers',{}).get(role,()) if fit>=28 else ()))


def project(role, biography, revision=REVISION, *, narration=(), registers=None, source_age=False,
            register_descriptions=(),
            source_voice_fit=0, series_body=None, pronunciation_witnesses=(), identity_witnesses=(),
            creature_frames=False, specific_edition_ages=False, casting_inference=False,
            casting_setting=''):
    """Use accepted biography and claims, without copying excerpts or other dossiers."""
    if revision>=7 and identity_witnesses:
        narration = (*narration,*identity_witnesses)
    claims = {row['id']:row for row in effective_claims(biography)}
    scene_voice = set(biography.get('scene_voice_claims', ()))
    durable = {}
    seen = set()
    for identifier,row in claims.items():
        identity = row['statement'].casefold()
        if (row['scope'] in STABLE
                and row['facet'] in VOICE_FACETS and identity not in seen):
            durable[identifier] = {name:row[name] for name in ('statement','scope','basis','stance','facet')}
            seen.add(identity)
    changes = {identifier:row for identifier,row in claims.items()
               if identifier not in scene_voice and row['scope'] not in STABLE and row['facet'] in CHANGE_FACETS}
    identity = [section['text'] for section in biography['sections']
                if section['topic']=='identity_and_formation'
                and scene_voice.isdisjoint(section['claims'])
                and all(claims[identifier]['scope'] in STABLE for identifier in section['claims'])]
    temporary = transient_claims(claims.values()) | scene_voice

    synthesized = biography.get('persona_revision',0)>=2
    context = [section for section in biography['sections'] if (
        synthesized and section['topic'] in SYNTHESIZED_PORTRAYAL and (
            revision>=8 and section.get('series_observations')
            or any(claims[identifier]['facet'] in (
                    CHARACTER_FACETS if section['topic']=='archetype' and biography['persona_revision']>=6
                    else PORTRAYAL | {'narrative_change'})
                for identifier in section['claims']))
        or section['topic'] in PORTRAYAL and temporary.isdisjoint(section['claims'])
        or revision>=8 and biography.get('persona_revision',0)>=12 and section['topic']=='speech_behavior'
        and scene_voice.isdisjoint(section['claims'])
        and all(claims[identifier]['scope'] not in ('temporary_state','narrative_phase')
                for identifier in section['claims']))]
    if synthesized:
        context.sort(key=lambda section: section['topic']!='archetype')
    # Use whole statements even under a small context budget. Round-robin
    # keeps distinct facts about formation and habitual voice in the request.
    voice = [identifier for identifier,row in durable.items() if row['facet']=='speech_behavior']
    background = [identifier for identifier in durable if identifier not in voice]
    priority = [value for index in range(max(len(voice),len(background)))
                for values in (voice,background) for value in values[index:index+1]]
    result = {'revision':revision,'role':role['id'],'character':role['label'],
              'edition_direction':role.get('brief',''),
              'identity':identity,
              'durable_facts':{identifier:durable[identifier] for identifier in priority},
              'portrayal':[{name:section[name] for name in ('topic','text','claims')} for section in context]}
    if casting_inference:
        from .cast_pronunciation_inference import REVISION as inference_revision, PRESENTATION_REVISION

        result.update(casting_inference_revision=inference_revision,
                      casting_presentation_revision=PRESENTATION_REVISION,
                      casting_cue_scope_revision=CASTING_CUE_SCOPE_REVISION,
                      casting_names=list(dict.fromkeys(name.strip() for name in
                          (role['label'],*role.get('aliases',())) if isinstance(name,str) and name.strip())),
                      casting_setting=casting_setting)
        if reviewed:=biography.get('reviewed_series_portrayal'):
            # A paraphrase can retain a citation while losing the defining
            # quality. Keep the selected source observation available to the
            # actor, rather than making its words depend on that paraphrase.
            result['reviewed_series_portrayal'] = list(reviewed)
        if (reviewed or any(row['facet']=='disposition' for row in durable.values())
                or any(section['topic']=='disposition' for section in context)):
            result['casting_portrayal_revision'] = CASTING_PORTRAYAL_REVISION
    if revision>=8 and (linked:=[observation for section in context
                                 for observation in section.get('series_observations',())]):
        result['series_observations'] = linked
    if revision>=7 and pronunciation_witnesses:
        result['printed_pronunciation'] = list(pronunciation_witnesses)
        result['durable_facts'].update({
            witness['id']:{'statement':witness['source']['text'],'scope':'identity','stance':'asserted',
                           'basis':witness.get('basis','self_report' if witness['authority']=='cultural_default'
                                               else 'narrator_assertion'),
                           'facet':'social_formation'} for witness in pronunciation_witnesses})
    if source_voice_fit>=21 and revision>=4 and not context:
        observations = defaultdict(dict)
        for row in portrayal_claims(role['id'],claims.values(),temporary):
            facet = row['facet']
            topic = observations[facet]
            if len(topic)<2:
                statement = ' '.join(row['statement'].casefold().split())
                topic.setdefault(statement,{'claim':row['id'],**{name:row[name]
                                            for name in ('facet','scope','statement')}})
        if observations:
            result['portrayal_observations'] = [card for topic in observations.values() for card in topic.values()]
    if (source_voice_fit>=19 or revision>=8) and result['edition_direction']:
        clauses = [clause.strip() for clause in EDITION_CUE_BREAK.split(result['edition_direction'])]
        result['edition_pronunciation'] = [cue for cue in clauses
                                          if EDITION_ACCENT_CUE.search(' '.join(cue.split()))]
        if source_voice_fit>=20 and (pace:=edition_pace(clauses)):
            result['edition_pace'] = pace
    if specific_edition_ages and any(re.search(pattern,result['edition_direction'],re.I)
                                     for pattern in SPECIFIC_EDITION_AGES.values()):
        result['specific_edition_ages'] = True
    if source_voice_fit>=27 and any(UPBRINGING.search(row['statement'])
                                    or LIFELONG_RESIDENCE.search(row['statement']) for row in durable.values()):
        updated = {**result,'formative_pronunciation':True}
        if routed_pronunciation(updated)!=routed_pronunciation(result):
            result = updated
    if biography.get('persona_revision',0)>=6 and any(section['topic']=='archetype' for section in context):
        result['persona_revision'] = biography['persona_revision']
    scene = [{'claim':identifier,**{name:row[name] for name in ('statement','scope','observed_at')}}
             for identifier,row in changes.items()]
    if revision>=4:
        narrated_register = {identifier:claims[identifier]['source_observation']['register']
            for identifier,row in durable.items()
            if row['facet']=='speech_behavior' and row['stance']=='asserted'
            and row['basis']=='narrator_assertion'
            and claims[identifier].get('source_observation',{}).get('register') in ('low','high')}
        narrated_register.update(registers or {})
        if source_voice_fit>=28:
            for row in register_descriptions:
                if row['dimension']=='register' and row['scope']!='observed_voice':
                    narrated_register[key(row['source'])[:24]] = row['value']
            if observed:=[row for row in register_descriptions if row['scope']=='observed_voice']:
                result['observed_registers'] = observed
        if narrated_register:
            result['narrated_register'] = narrated_register
        if narrated_texture:={
            identifier: value for identifier,row in durable.items()
            if row['facet']=='speech_behavior' and row['stance']=='asserted' and row['basis']=='narrator_assertion'
            and (value:=claims[identifier].get('source_observation',{}).get('texture')) in TEXTURES
        }:
            result['narrated_texture'] = narrated_texture
        result['vocal_range'] = [
            {'claim':identifier,'scope':row['scope'],'statement':row['statement']}
            for identifier,row in changes.items() if row['facet']=='speech_behavior'
            and row['stance']=='asserted' and row['basis']=='narrator_assertion'
            and row['scope'] in ('event','temporary_state')
        ]
    if revision>=5:
        observations = {identifier:row for identifier,row in claims.items() if row['scope'] in STABLE}
        if series_body:
            result['body'] = {'name':series_body['form'],'sources':[series_body['observation']]}
        elif body:=actor_body(role,observations,source_voice_fit,creature_frames=creature_frames):
            result['body'] = body
        if source_age:
            phase_ages = defaultdict(list)
            for row in narration:
                if row['scope']=='portrayal_age':
                    phase_ages[row['value']].append(key(row['source'])[:24])
            if ages:=dict(phase_ages) or grounded_ages(role,observations):
                result['narrated_ages'] = ages
            reported = {row['age_years'] for row in narration if row.get('basis')=='self_report'
                        and type(row.get('age_years')) is int}
            if len(reported)==1:
                result['reported_age_years'], = reported
        if narration:
            witnesses = {}
            for row in narration:
                if row['scope']!='portrayal_age':
                    witnesses.setdefault((row['scope'],row['value']),row)
            if witnesses:
                result['narrator_presentation'] = list(witnesses.values())
    if revision>=9 and phrasing_options(result)!=phrasing_options(result,expanded=False):
        result['phrasing_revision'] = PHRASING_REVISION
    return result,scene


def transient_claims(claims):
    changes = [row for row in claims if row['scope'] not in STABLE and row['facet'] in CHANGE_FACETS]
    change_ids = {row['id'] for row in changes}
    ranges = defaultdict(list)
    for row in changes:
        for span in row.get('witnesses',()):
            ranges[span['block']].append((span['start'],span['end']))
    return {row['id'] for row in claims
            if row.get('narrated_action') or row['id'] in change_ids
            or row['scope'] in ('temporary_state','narrative_phase')
            or any(span['start']<end and start<span['end'] for span in row.get('witnesses',())
                   for start,end in ranges.get(span.get('block'),()))}


def portrayal_claims(role, claims, transient=None):
    if transient is None:
        transient = transient_claims(claims)
    return (row for row in claims if row['facet'] in PORTRAYAL and row.get('role')==role
            and row['scope'] in STABLE and row['stance']=='asserted' and row['basis']=='narrator_assertion'
            and row.get('witnesses') and row['id'] not in transient)


def series_inputs(config):
    cards_by_role = config.get('series_portrayal', {})
    if not isinstance(cards_by_role, dict) or (cards_by_role and not isinstance(config.get('source_sha256'), str)):
        raise Error('series_portrayal_policy', 'Use a source-bound cast file from hamr series cast-file.')
    for role,cards in cards_by_role.items():
        if (not isinstance(role,str) or not role or role=='narrator' or not isinstance(cards,list)
                or not 1<=len(cards)<=MAX_SERIES_PORTRAYAL):
            raise Error('series_portrayal_policy', 'Choose one or two portrayal observations for a speaking role.')
        for card in cards:
            if (not isinstance(card, dict) or card.keys()!={'link','observation','scope','facet','statement'}
                    or not all(isinstance(value, str) for value in card.values())
                    or not all(SERIES_ID.fullmatch(card[field]) for field in ('link','observation'))
                    or card['facet'] not in PORTRAYAL or card['scope'] not in STABLE
                    or not 4<=len(card['statement'].strip())<=260):
                raise Error('series_portrayal_policy', 'A selected portrayal observation is invalid.')
        if len({card['observation'] for card in cards})!=len(cards):
            raise Error('series_portrayal_policy', 'Choose different portrayal observations per role.')
    return cards_by_role


def source_pronunciation(analysis, ledger):
    field = 'reviewed_source_pronunciation' if ledger.get('reviewed_pronunciation') else 'source_pronunciation'
    result = dict(getattr(analysis,field,{}))
    for role, cards in getattr(analysis, 'series_background', {}).items():
        local = result.get(role, ())
        if any(row['authority'] == 'explicit_voice' for row in local):
            continue
        linked = []
        for card in cards:
            for claim in card['biography']['claims']:
                accent = claim.get('source_observation', {}).get('accent')
                if (accent and claim['facet'] == 'speech_behavior' and claim['scope'] in STABLE
                        and claim['basis'] == 'narrator_assertion' and claim['stance'] == 'asserted'
                        and claim.get('witnesses')):
                    linked.append({'id':key([role,card['appearance'],claim['id']])[:24],
                        'authority':'explicit_voice','direction':f'Speak English with a {accent}.',
                        'source':claim['witnesses'][0],
                        'series_source':{name:card[name] for name in ('link','appearance','source_sha256')}})
        if linked:
            result[role] = [*local, *linked]
    return result


def background_inputs(config):
    background = config.get('series_background', {})
    if not isinstance(background, dict) or (background and not SERIES_ID.fullmatch(config.get('source_sha256', ''))):
        raise Error('series_background_policy', 'Use a source-bound background file from hamr series cast-file.')
    for role, cards in background.items():
        if not isinstance(role, str) or not role or role == 'narrator' or not isinstance(cards, list) or not cards:
            raise Error('series_background_policy', 'Linked background must belong to a character.')
        for card in cards:
            if (not isinstance(card, dict) or card.keys() != {'link','appearance','source_sha256','biography','sha256'}
                    or not all(isinstance(card[name], str) and SERIES_ID.fullmatch(card[name])
                               for name in ('link','source_sha256','sha256'))
                    or not isinstance(card['appearance'], str) or not re.fullmatch(r'[1-9][0-9]*:.+', card['appearance'])
                    or not isinstance(card['biography'], dict)
                    or not all(isinstance(card['biography'].get(name), list) for name in ('claims','evidence','sections'))
                    or card['sha256'] != key({name:value for name,value in card.items() if name != 'sha256'})):
                raise Error('series_background_policy', 'A linked background record has changed; regenerate the series cast file.')
    return background


def with_background(biography, cards, role):
    """Keep series material in casting; never add it to source speaker evidence."""
    result = {**biography, **{name:list(biography.get(name, ())) for name in ('claims','evidence','sections')}}
    for card in cards:
        origin = card['biography']
        provenance = {name:card[name] for name in ('link','appearance','source_sha256')}
        ids = {row['id']:key([card['appearance'],row['id']])[:24]
               for field in ('claims','evidence') for row in origin[field]}
        if scene := origin.get('scene_voice_claims'):
            result['scene_voice_claims'] = sorted(set(result.get('scene_voice_claims', ())) |
                                                  {ids[item] for item in scene})
        for claim in effective_claims(origin):
            if any(row['id'] == ids[claim['id']] for row in result['claims']):
                continue
            result['claims'].append({**claim, 'id':ids[claim['id']], 'role':role,
                'support':[ids[item] for item in claim['support']], 'series_source':provenance,
                'witnesses':[{**row,'evidence':ids[row['evidence']]} for row in claim.get('witnesses', ())]})
        present = {row['id'] for row in result['evidence']}
        result['evidence'].extend({**row,'id':ids[row['id']]} for row in origin['evidence'] if ids[row['id']] not in present)
        result['sections'].extend({**row,'claims':[ids[item] for item in row['claims']], 'series_source':provenance}
                                  for row in origin['sections'] if not any(
                                      old.get('series_source') == provenance and old['text'] == row['text']
                                      for old in result['sections']))
    return result


def voice_biographies(analysis, biographies, *, pronunciation=(), inference=None, actors=None):
    series = getattr(analysis,'series_portrayal',{})
    for role, cards in getattr(analysis, 'series_background', {}).items():
        if role in analysis.roles and not analysis.roles[role].get('voice'):
            biographies[role] = with_background(biographies.get(role, {}), cards, role)
    for role in series.keys() | getattr(analysis,'series_embodiment',{}).keys():
        if role not in analysis.roles or analysis.roles[role].get('voice'):
            raise Error('series_portrayal_role', 'Choose an original actor for the exact linked role in this edition.')
        biographies.setdefault(role, {'claims':[],'sections':[]})
    for role in pronunciation:
        if role in analysis.roles and not analysis.roles[role].get('voice'):
            biographies.setdefault(role, {'claims':[],'sections':[]})
    inference = casting_inference_enabled(analysis) if inference is None else inference
    if inference:
        speaking = {row.get('speaker') for row in analysis.discovery.get('quotation_fragments',())}
        speaking.update(span.get('speaker') for spans in getattr(analysis,'manual',{}).values() for span in spans)
        for role in sorted(speaking-{None,'narrator'}):
            if role in analysis.roles and not analysis.roles[role].get('voice'):
                biographies.setdefault(role, {'claims':[],'sections':[]})
    if actors is None:
        actors = getattr(analysis,'config',{}).get('analysis',{}).get('actors',{})
    for role in creative_roles(actors):
        if role in analysis.roles and role!='narrator' and not analysis.roles[role].get('voice'):
            biographies.setdefault(role, {'claims':[],'sections':[]})
    creative={role for role in biographies if creative_enabled(actors,role)
              and role in analysis.roles and role!='narrator' and not analysis.roles[role].get('voice')}
    if creative and hasattr(analysis,'source_spans'):
        from .cast_dialogue_context import samples

        for role,dialogue in samples(analysis,creative).items():
            biographies[role]={**biographies[role],'casting_dialogue':dialogue}
    return biographies


def casting_inference_enabled(analysis):
    actors = getattr(analysis,'config',{}).get('analysis',{}).get('actors',{})
    return (analysis.discovery.get('identity_revision',0)>=435
            or actors.get('casting_inference_revision')==1)


def casting_setting(analysis):
    document = getattr(analysis,'document',None)
    if document is None:
        return ''
    metadata = document.metadata
    return {name:value for name,value in (
        ('title',document.title),('setting',metadata.get('story_setting',metadata.get('setting','')))) if value}


def documented_habits(projection):
    """Preserve a named, enduring audible trait from the accepted dossier or edition."""
    statements = [row['statement'] for row in projection['durable_facts'].values()
                  if row['facet']=='speech_behavior' and row['stance']=='asserted'
                  and row['basis']=='narrator_assertion']
    edition = projection['edition_direction']
    habits = []
    for name,(pattern,_) in HABITS.items():
        if match := re.search(pattern,edition,re.I):
            if not NEGATED.search(edition[max(0,match.start()-28):match.start()]):
                habits.append(name)
        elif any(re.search(pattern,text,re.I) and not NEGATED.search(text) for text in statements):
            habits.append(name)
    return habits


def fixed_properties(projection):
    """Retain explicit dimensions independently of the model's other casting choices."""
    character = re.escape(projection['character'])
    actor = rf'(?:(?:the\s+)?{character}|he|she|they)'
    voice = r'(?:voice|pitch|tone|register|resonance)'
    independent = projection['revision']>=5
    habitual = 'usually|typically|normally' if independent else 'usually|typically'
    subject = re.compile(
        rf"^\s*(?:{actor}\s+(?:(?:{habitual})\s+)?(?:is|was|has|spoke|speaks|sounds|looks?|appears?)"
        rf"|(?:{character}['’]s|his|her|their)\s+{voice})\b",re.I)
    evidence = {identifier:row['statement'] for identifier,row in projection['durable_facts'].items()
                if row['stance']=='asserted' and row['basis']=='narrator_assertion'
                and subject.search(row['statement'])}
    edition = projection['edition_direction']
    sources = ({**evidence,'edition':edition} if independent else {'edition':edition}) if edition else evidence
    fixed = {}
    descriptions = DESCRIBED_VOICE if independent else DESCRIBED
    edition_voice = EDITION_VOICE if independent and edition else {}
    if edition_voice and projection.get('specific_edition_ages'):
        edition_ages = {**SPECIFIC_EDITION_AGES,
                        'adult':r'\b(?<!young[- ])adult'+VOICE_AFTER_AGE,
                        'young adult': (SPECIFIC_EDITION_AGES['young adult']
                                        +'|'+EDITION_VOICE['age']['young adult'])}
        edition_voice = {**edition_voice,'age':edition_ages}
    ages = projection.get('narrated_ages',{})
    if ages:
        adult = (edition_voice['age']['adult'] if edition_voice and projection.get('specific_edition_ages')
                 else r'\b(?<!young )adult (?:speaking )?voice\b')
        direction_ages = {'adult':adult,
                          **{value:rf'\b{value} (?:speaking )?voice\b'
                             for value in sorted(AGE_VALUES-{'adult'}) if value!='child'},
                          'child':r'\b(?<!very young )child (?:speaking )?voice\b'}
        descriptions = {**descriptions,'age':{**descriptions['age'],**direction_ages}}
    presentation = projection.get('narrator_presentation',())
    if presentation:
        descriptions = {**descriptions,'placement':{
            value:rf'\b{value} (?:speaking )?(?:voice|vocal placement)\b' for value in OPTIONS['placement']}}
    for property_name in dict.fromkeys((*descriptions,*edition_voice)):
        choices = descriptions.get(property_name,{})
        manual = edition_voice.get(property_name,{})
        matches = defaultdict(list)
        if property_name=='pitch' and (independent or not edition):
            for identifier,value in projection.get('narrated_register',{}).items():
                matches[value].append(identifier)
        if property_name=='texture' and (independent or not edition):
            for identifier,value in projection.get('narrated_texture',{}).items():
                matches[value].append(identifier)
        if property_name=='age':
            for value,identifiers in ages.items():
                matches[value].extend(identifiers)
        for value in dict.fromkeys((*choices,*manual)):
            for identifier,text in sources.items():
                patterns = (choices.get(value), manual.get(value) if identifier=='edition' else None)
                for pattern in patterns:
                    if (pattern and (match:=re.search(pattern,text,re.I))
                            and not NEGATED.search(text[max(0,match.start()-28):match.start()])):
                        if identifier not in matches[value]:
                            matches[value].append(identifier)
                        break
        if independent and edition:
            explicit = {value:['edition'] for value,ids in matches.items() if 'edition' in ids}
            matches = explicit or matches
        if property_name=='age' and matches.keys()<=AGE_VALUES-{'adult'}:
            for specific in ('toddler','very young child'):
                if specific in matches:
                    matches = {specific:[identifier for ids in matches.values() for identifier in ids]}
                    break
        # A neutral narrator observation supplies a casting default only
        # where no edition, durable or habitual register has been established.
        if property_name=='pitch' and not matches:
            for row in projection.get('observed_registers',()):
                matches[row['value']].append(key(row['source'])[:24])
        if property_name=='placement' and not matches:
            for row in presentation:
                matches[row['value']].append(key(row['source'])[:24])
        if len(matches)==1:
            value,claims = next(iter(matches.items()))
            fixed[property_name] = {'value':value,'sources':claims}
    if pace:=projection.get('edition_pace'):
        fixed['pace'] = {'value':pace,'sources':['edition']}
    return fixed


def body_properties(projection, fixed):
    """A supported body supplies defaults for axes the book leaves open."""
    if projection.get('additive_vocal_body'):
        return {}
    name = projection.get('body',{}).get('name')
    return {field:value for field,value in BODY_PROFILES.get(name,{}).items()
            if field not in fixed and (field!='gesture' or projection['revision']<10)}


def validate(reply, projection):
    typed = projection['revision']>=4
    fixed = fixed_properties(projection) if typed else {}
    options = {**OPTIONS,'age':(fixed['age']['value'],)} if 'age' in fixed else OPTIONS
    fields = {*OPTIONS,'accent','accent_authority','accent_claims',
              *(('texture','gesture','habits') if typed else ('character_sound','signature'))}
    if reply.keys()!=fields or any(reply[field] not in values for field,values in options.items()):
        raise Error('local_text_reply','A casting reply had invalid acoustic properties.')
    authority = reply['accent_authority']
    citations = reply['accent_claims']
    accent_facts = pronunciation_facts(projection['durable_facts'])
    inferred = authority=='casting_inference' and bool(projection.get('casting_inference_revision'))
    if (authority not in ACCENT_AUTHORITY and not inferred
            or projection.get('casting_inference_revision') and authority=='editorial'
            or not isinstance(citations,list) or len(citations)>3
            or any(not isinstance(item,str) or item not in accent_facts for item in citations)
            or (authority in ('explicit_voice','speech_history','cultural_default'))!=bool(citations)
            or authority=='edition_direction' and not edition_cues(projection)
            or not inferred and not accent_facts and not projection['edition_direction']
            and reply['accent']!=EDITORIAL_ACCENT):
        raise Error('local_text_reply','A casting reply did not ground its accent choice.')
    directions = [('accent',17)]
    if typed:
        if (reply['texture'] not in TEXTURES
                or reply['gesture'] not in (PHRASING if projection['revision']>=7 else GESTURES)
                or reply['habits']!=documented_habits(projection)):
            raise Error('local_text_reply','A casting reply had an invalid voice texture, gesture or habit.')
        if any(reply[field]!=item['value'] for field,item in fixed.items()):
            raise Error('local_text_reply','A casting reply changed an explicit voice description.')
        if any(reply[field]!=value for field,value in body_properties(projection,fixed).items()):
            raise Error('local_text_reply','A casting reply removed the character’s established vocal body.')
    else:
        directions.extend((('character_sound',26),('signature',26)))
    for field,limit in directions:
        form = CUE_TEXT if field=='accent' else SENTENCE
        if not direction_text(reply[field],form,limit):
            raise Error('local_text_reply',f'A casting reply did not finish a clean direction for {field}.')
    return reply


def regional_pronunciation(route, identifier, witness):
    name = PRONUNCIATION_ROUTES[route].aliases[0].title()
    return {'accent':f'Use {name} pronunciation in English.','accent_authority':'cultural_default',
            'accent_claims':[identifier]},[{'source_witness':witness,'pronunciation_route':route}]


def upbringing_pronunciation(projection, subject):
    findings = []
    observed_birth = False
    for identifier,card in projection['durable_facts'].items():
        if card['basis']!='narrator_assertion' or card['stance']!='asserted':
            continue
        statement = card['statement']
        if FORMATIVE_LANGUAGE.search(statement) or STATED_ACCENT.search(statement):
            return None
        for sentence in sentence_spans(statement):
            owns_clause = False
            for clause in FORMATION_JOIN.split(sentence['text']):
                head = subject.match(clause)
                if not head and not owns_clause:
                    continue
                phrase = clause[head.end():] if head else clause.strip()
                if BIRTHPLACE.match(phrase):
                    observed_birth = owns_clause = True
                    continue
                upbringing = UPBRINGING.match(phrase) or LIFELONG_RESIDENCE.match(phrase)
                owns_clause = bool(upbringing)
                if not upbringing or NEGATED.search(phrase):
                    continue
                place = re.split(r'\s+(?:until|when)\b',upbringing['place'],maxsplit=1,flags=re.I)[0]
                for item in re.split(r'\s+and\s+',place,flags=re.I):
                    name = ' '.join(item.casefold().split()).removeprefix('the ')
                    route = pronunciation_route(name)
                    if route and name not in PRONUNCIATION_ROUTES[route].aliases:
                        route = None
                    findings.append((route,identifier,clause.strip()))
    routes = {route for route,_,_ in findings}
    if not routes or routes=={None} and not observed_birth:
        return None
    if len(routes)!=1 or None in routes:
        return editorial_pronunciation(),[{'source_resolution':'unsettled_formative_region'}]
    return regional_pronunciation(*findings[0])


def routed_pronunciation(projection):
    edition = projection['edition_direction']
    cues = projection.get('edition_pronunciation')
    legacy_override = cues is None and bool(EDITION_PRONUNCIATION.search(edition))
    if legacy_override:
        cues = [row['text'] for row in sentence_spans(edition) if EDITION_PRONUNCIATION.search(row['text'])]
    if cues or legacy_override:
        if len(cues)==1:
            cue, = cues
            if (route:=pronunciation_route(cue)) and not NEGATED.search(cue) and direction_text(cue,CUE_TEXT,17):
                return {'accent':cue,'accent_authority':'edition_direction','accent_claims':[]},[
                    {'source_witness':cue,'pronunciation_route':route}]
        return None
    regional = []
    subject = re.compile(rf'\s*(?:{re.escape(projection["character"])}|he|she|they)'
                         r'\s+(?:(?:was|is|had)\s+)?',re.I)
    if projection.get('formative_pronunciation'):
        if any(DESCRIBED_ACCENT.search(card['statement']) for card in projection['durable_facts'].values()
               if card['basis']=='narrator_assertion' and card['stance']=='asserted'):
            return None
        if chosen:=upbringing_pronunciation(projection,subject):
            return chosen
    for identifier,card in projection['durable_facts'].items():
        if card['basis']!='narrator_assertion' or card['stance']!='asserted':
            continue
        statement = card['statement']
        # Keep the existing contextual review when language or accent history could refine an origin.
        if FORMATIVE_LANGUAGE.search(statement) or STATED_ACCENT.search(statement):
            return None
        if formation := CULTURAL_FORMATION.search(statement) or LIFELONG_RESIDENCE.search(statement):
            if not subject.fullmatch(statement[:formation.start()]):
                return None
            place = re.split(r'\s+(?:and|but|before|after|who|where)\b',formation['place'],maxsplit=1,flags=re.I)[0]
            if not (route:=pronunciation_route(place)):
                return None
            if witness := pronunciation_witness(PRONUNCIATION_ROUTES[route].aliases[0],
                                                'cultural_default',card,projection['character']):
                regional.append((route,identifier,witness))
    if len({route for route,_,_ in regional})==1:
        return regional_pronunciation(*regional[0])
    return None


def printed_pronunciation(projection):
    if not edition_cues(projection) and (witnesses:=projection.get('printed_pronunciation')):
        choices = [row for row in witnesses if row['authority']=='explicit_voice']
        stronger_history = any(
            row['stance']=='asserted' and any(pattern.search(row['statement']) for pattern in (
                STATED_ACCENT,DESCRIBED_ACCENT,FORMATIVE_LANGUAGE))
            for row in projection['durable_facts'].values())
        if not choices and not stronger_history:
            choices = witnesses
        if len({row['direction'] for row in choices})==1:
            witness = choices[0]
            return {'accent':witness['direction'],'accent_authority':witness['authority'],
                    'accent_claims':[witness['id']]},[{'source_witness':witness['source'],
                                                      'source_resolution':'printed_pronunciation'}]


def pronunciation(runtime, projection, *, compact=False):
    from .cast_pronunciation_inference import reviewed_missing_pronunciation
    from .cast_rejected_accent import rejects

    if correction := reviewed_missing_pronunciation(projection):
        return correction
    feedback = projection.get('casting_feedback',{})
    if printed:=printed_pronunciation(projection):
        if not rejects(feedback,printed[0]['accent']):
            return printed
    if routed:=routed_pronunciation(projection):
        if (not rejects(feedback,routed[0]['accent'])
                and (not projection.get('casting_inference_revision') or routed[0]['accent_authority']!='editorial')):
            return routed
    if projection.get('casting_inference_revision') or feedback.get('decision')=='rejected':
        from .cast_pronunciation_inference import infer

        return infer(runtime,projection,compact=compact)
    durable = projection['durable_facts']
    eligible = pronunciation_facts(durable)
    identifiers = [identifier for identifier in durable if identifier in eligible]
    if compact:
        identifiers = identifiers[:8]
    cues = edition_cues(projection)
    positive_cues = ([cue for cue in cues if not NEGATED.search(cue)]
                     if 'edition_pronunciation' in projection else cues)
    edition = ' '.join(cues)
    if not identifiers and not edition:
        return editorial_pronunciation(),None
    slots = {f'f{index+1}':identifier for index,identifier in enumerate(identifiers)}
    facts = {slot:durable[identifier] for slot,identifier in slots.items()}
    sources = ['general',*slots,*(['edition'] if positive_cues else [])]
    schema = {'type':'object','properties':{'source':enumeration(sources),'accent':{'type':'string'}},
              'required':['source','accent'],'additionalProperties':False}
    state = {'edition_instruction':edition,'facts_about_this_person':facts,
             'question':'Which supported pronunciation or accent should the English speaker use?'}
    history = []
    for _ in range(2):
        reply,observed = runtime.decide([{'role':'system','content':PRONUNCIATION},
            {'role':'user','content':json.dumps(state,ensure_ascii=False)}],schema,112)
        history.append({'choice':reply,'observation':observed})
        selected,accent = reply.get('source'),reply.get('accent')
        if (reply.keys()==schema['properties'].keys() and selected in sources
                and direction_text(accent,CUE_TEXT,17)):
            label = accent.casefold().rstrip('.').strip()
            if selected!='edition' and label in GENERAL_ENGLISH:
                return default_pronunciation(projection,history)
            edition_witness = (next((cue for cue in positive_cues if contains_phrase(cue.casefold(),label)),None)
                               if selected=='edition' else None)
            if selected in slots or edition_witness:
                authorities = ['edition_direction'] if selected=='edition' else ACCENT_AUTHORITY[1:-1]
                review_schema = {'type':'object','properties':{
                    'authority':enumeration([*authorities,'unsupported'])},
                    'required':['authority'],'additionalProperties':False}
                verdict,checked = runtime.decide([{'role':'system','content':ACCENT_REVIEW},
                    {'role':'user','content':json.dumps({**state,'proposed_choice':reply},
                                                        ensure_ascii=False)}],review_schema,32)
                history[-1].update(review=verdict,review_observation=checked)
                if verdict.keys()==review_schema['properties'].keys() and verdict['authority'] in authorities:
                    authority = verdict['authority']
                    if selected in slots:
                        card = facts[selected]
                        witness = pronunciation_witness(accent,authority,card,projection['character'])
                        if witness and any(
                            contains_phrase(label,match['name'].casefold())
                            or contains_phrase(match['name'].casefold(),label)
                            for match in STATED_ACCENT.finditer(witness)
                        ):
                            authority = 'explicit_voice'
                        if witness:
                            history[-1]['source_witness'] = witness
                        else:
                            history[-1]['unsupported_witness'] = True
                    elif 'edition_pronunciation' in projection:
                        history[-1]['source_witness'] = edition_witness
                    if not history[-1].get('unsupported_witness'):
                        return {'accent':complete_pronunciation(accent,authority,edition),'accent_authority':authority,
                                'accent_claims':[slots[selected]] if selected in slots else []},history
        state['rejected_choice'] = reply
        state['retry'] = 'Choose again. Cite the character’s named language or local community, or use general.'
    return default_pronunciation(projection,history)


def request(runtime, projection, *, compact=False, original=None, avoid=None, accent=None, presentation=None):
    durable = projection['durable_facts']
    if accent is None:
        accent = ({field:original[field] for field in ('accent','accent_authority','accent_claims')}
                  if original else pronunciation(runtime,projection,compact=compact)[0])
    if original and presentation is None and projection.get('casting_presentation_revision'):
        presentation = {'placement':original['placement']}
    # Symbolic citations keep the evidence usable at smaller context sizes.
    slots = {f'f{index+1}': identifier for index,identifier in enumerate(durable)}
    if compact:
        slots = dict(list(slots.items())[:8])
    fields = {name:enumeration(values) for name,values in OPTIONS.items()}
    if original:
        for name in OPTIONS:
            values = ([original[name]] if name not in avoid else
                      [value for value in OPTIONS[name] if value!=avoid[name]])
            fields[name] = enumeration(values)
    typed = projection['revision']>=4
    if typed:
        textures = TEXTURES
        if original:
            textures = ([value for value in TEXTURES if value!=avoid['texture']]
                        if 'texture' in avoid else [original['texture']])
        fields.update(texture=enumeration(textures),
                      gesture=enumeration([original['gesture']] if original else phrasing_options(projection)))
        fixed = fixed_properties(projection)
        body = body_properties(projection,fixed)
        if not original and not projection.get('body') and requested_deep_warrior(projection['edition_direction']):
            fields['texture'] = enumeration(['dry fine edge','weathered grain','dense rough edge'])
        for name,value in body.items():
            fields[name] = enumeration([value])
        for name,item in fixed.items():
            fields[name] = enumeration([item['value']])
        if projection.get('casting_presentation_revision') and 'placement' not in fixed and 'placement' not in body:
            if presentation is None:
                from .cast_pronunciation_inference import presentation as infer_presentation

                presentation,_ = infer_presentation(runtime,projection,compact=compact)
            fields['placement'] = enumeration([presentation['placement']])
    else:
        fields.update(character_sound={'type':'string'},signature={'type':'string'})
    schema = {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
    state = {'character':projection['character'],'edition_direction':projection['edition_direction'],
             'pronunciation_fixed':True,
             'identity':projection['identity'][:1 if compact else 3],
             'durable_facts':{slot:durable[identifier] for slot,identifier in slots.items()},
             'portrayal':[{name:item[name] for name in ('topic','text')}
                          for item in projection['portrayal'][:3 if compact else 7]]}
    if feedback:=projection.get('casting_feedback'):
        state['casting_feedback'] = feedback
    if observations:=projection.get('portrayal_observations'):
        state['portrayal_observations'] = [{name:item[name] for name in ('facet','scope','statement')}
                                           for item in observations]
    if reviewed:=projection.get('reviewed_series_portrayal'):
        state['reviewed_series_portrayal'] = [{name:item[name] for name in ('facet','scope','statement')}
                                            for item in reviewed]
    if typed:
        state['observed_vocal_range'] = projection['vocal_range'][:2 if compact else 4]
        if fixed:
            state['explicit_voice_properties'] = {name:item['value'] for name,item in fixed.items()}
        for row in projection.get('observed_registers',()):
            if key(row['source'])[:24] in fixed.get('pitch',{}).get('sources',()):
                state['narrated_voice_example'] = row['source']['text']
                break
        if body:
            state['established_vocal_body'] = {'type':projection['body']['name'],'properties':body}
        if narrator_presentation:=projection.get('narrator_presentation'):
            state['narrator_presentation'] = [{name:row[name] for name in ('scope','value')}
                                            for row in narrator_presentation]
        habits = documented_habits(projection)
        if presentation:
            state['casting_presentation'] = presentation
    if original:
        state['acoustic_revision'] = {
            'purpose':'Keep this character’s established identity and revise only open acoustic properties.',
            'previous':{name:original[name] for name in OPTIONS},
            'open_properties':list(avoid)}
    observed = None
    for attempt in range(2):
        guidance = NEUTRAL_ACTOR if typed else ACTOR
        if reviewed:
            guidance += REVIEWED_PORTRAYAL_GUIDANCE
        if projection.get('persona_revision',0)>=6:
            guidance += (
                ' Build from the character’s ordinary way of meeting people. Choose one specific '
                'gesture in phrasing, onset or resonance that makes that disposition audible in neutral '
                'speech. Carry the same voice across situations and leave room for delivery to change '
                'with the listener or pressure. Preserve every established vocal fact.')
            if projection['revision']>=7:
                guidance += (
                    ' Use a role-specific phrasing option when the portrayal supports it. A playful person '
                    'turns quickly from setup to payoff, an eager speaker lifts into the next thought, '
                    'and quiet authority can come from emphasis and stillness. Use the same identity '
                    'across these changes in performance. Avoid giving all roles the same smooth ending.')
        elif any(card['topic']=='archetype' for card in state['portrayal']):
            guidance += (
                ' Build from the archetype and its defining tension. Choose one specific audible '
                'gesture the listener can recognize across scenes. Turn the character’s way of '
                'dealing with pressure or other people into phrasing, attack or resonance. '
                'Use the ordinary voice in this reference and leave room for relationship or '
                'scene-specific variation. Preserve every established vocal fact.')
        elif observations:
            guidance += (
                ' Prefer observations that explain a recurring attitude or decision over a description '
                'of one incident. Keep a specific relationship tied to the people named. Choose one '
                'ordinary phrasing gesture from the open options and leave room for changes with '
                'different listeners. Preserve every established vocal fact.')
        if typed and 'age' in fixed and projection.get('narrated_ages'):
            guidance += (' Fit the open acoustic properties to the specified speaking age. '
                         'Keep any independently established vocal traits.')
        state,guidance = creative_casting_guidance(state,guidance,projection)
        from .cast_feedback import guidance as feedback_guidance
        messages = [{'role':'system','content':feedback_guidance(guidance,state)},
                    {'role':'user','content':json.dumps(state,ensure_ascii=False)}]
        if attempt and not typed:
            messages[0]['content'] += (' Write the two sound directions as short complete sentences '
                                       'describing acoustics and phrasing. Exclude names of regions and accents.')
        try:
            reply,observed = runtime.decide(messages,schema,192 if typed else 352)
            if (reply.keys()!=fields.keys() or
                    any(reply[name] not in field['enum'] for name,field in fields.items() if 'enum' in field)):
                raise Error('local_text_reply','A casting reply changed a fixed acoustic property.')
            profile = validate({**reply,**accent,**({'habits':habits} if typed else {})},projection)
            if presentation and profile['placement']!=presentation['placement']:
                raise Error('local_text_reply','A casting reply changed the selected vocal presentation.')
            if typed:
                return profile,observed
            if echoed := repeated_pronunciation(profile,accent['accent']):
                if not attempt:
                    continue
                profile.update((field,ACOUSTIC_FALLBACK[field]) for field in echoed)
                observed = {**observed,'acoustic_fallback_fields':echoed}
            return profile,observed
        except Error as error:
            if error.code!='local_text_reply' or attempt:
                raise
    raise AssertionError('The casting retry must complete.')


def compile_direction(profile, *, include_pitch=True, embodiment=None):
    """Build directions for a neutral reference from the locked, role-local identity."""
    if 'texture' in profile:
        sound = ' '.join([TEXTURES[profile['texture']],PHRASING[profile['gesture']],
                          *(HABITS[habit][1] for habit in profile['habits'])])
    else:
        sound = f'{profile["character_sound"]} {profile["signature"]}'
    register = f'{profile["pitch"]} pitch and ' if include_pitch else ''
    form = f' {embodiment.replace("-", " ")}' if embodiment else ''
    direction = (f'{profile["age"].capitalize()} {profile["placement"]}{form} speaking voice, '
                 f'{register}{profile["resonance"]} resonance. Use a {profile["pace"]} pace and '
                 f'{profile["articulation"]}.')
    if profile.get('accent_authority') not in (None,'editorial'):
        direction += ' ' + profile['accent'].rstrip('. ') + '.'
    return direction + ' ' + sound


def reference_direction(profile, body, neutral, *, guided=False, brief='', creature_frames=False,
                        explicit_voice_properties=(), register=None, contemporary=False, actor_revision=REVISION):
    """Keep the reviewed embodiment and the actor's other acoustic choices."""
    routes = {}
    if contemporary:
        from .cast_pronunciation_inference import studio_direction

        neutral = studio_direction(neutral)
    degree_cue = f"Use a {register['degree']} {register['pitch']} speaking register. " if register else ''
    register_evidence = {'reference_register':register} if register else {}
    accent = profile.get('accent','').rstrip('. ') + '.'
    if profile.get('accent_authority') not in (None,'editorial') and (route:=pronunciation_route(accent)):
        routes['pronunciation'] = route
    if profile.get('age')=='child':
        neutral += ' ' + CHILD_DIRECTION
        routes['age'] = 'child'
    if body!='siren' or actor_revision>=10:
        if body:
            if creature_frames and (frame:=CREATURE_ALIASES.get(body)):
                cue = creature_direction(frame,explicit_voice_properties)
                if cue:
                    neutral = f'{cue} {neutral}'
                    routes['creature_frame'] = frame
            else:
                for dimension,cue in BODY_DIRECTIONS.get(body,{}).items():
                    if profile.get(dimension)==BODY_PROFILES[body][dimension]:
                        neutral += ' ' + cue
            routes['embodiment'] = body
        if (route:=routes.get('pronunciation')) and (cue:=PRONUNCIATION_ROUTES[route].instruction):
            neutral += ' ' + cue
        warrior = (not body and profile.get('pitch')=='low' and profile.get('age') in
                   ('young adult','adult','middle-aged','older')
                   and requested_deep_warrior(brief))
        if warrior:
            neutral += ' ' + WARRIOR_DIRECTION
            routes['archetype'] = 'deep-warrior'
        elif requested_stoic_warrior(brief):
            neutral += ' ' + STOIC_PRESENCE
            routes['archetype'] = 'stoic-warrior'
        return {'reference_direction':degree_cue+neutral,**register_evidence,
                **({'reference_guidance':3} if guided or body=='giant-demon' or warrior else {}),
                **({'voice_routes':routes} if routes else {})}
    texture = profile.get('texture','bright ringing edge')
    gesture = profile.get('gesture','connected sweep')
    directions = ['An enchanting siren speaking softly at close range.']
    if contemporary:
        from .cast_pronunciation_inference import STUDIO_DIRECTION

        directions.insert(0,STUDIO_DIRECTION)
    sweep = 'with liquid legato, a gently curling rise and fall, and light airy releases.'
    if texture=='bright ringing edge':
        vowels = 'A clear, warm vowel tone flows from word to word'
        directions.append(f'{vowels} {sweep}' if gesture=='connected sweep' else vowels+'.')
    else:
        directions.append(TEXTURES[texture])
        if gesture=='connected sweep':
            directions.append('Connect the vowels '+sweep)
    directions.append('Let the vowels linger like a quiet musical invitation.'
                      if gesture=='connected sweep' else PHRASING[gesture])
    if voice := ' '.join(profile[name] for name in ('age','placement') if name in profile):
        directions.append(f'Use a {voice} voice.')
    for name,noun in (('pitch','pitch'),('resonance','resonance'),('pace','pace')):
        if name in profile and (name!='pitch' or not register):
            directions.append(f'Use {profile[name]} {noun}.')
    if 'articulation' in profile:
        directions.append(f'Use {profile["articulation"]}.')
    if profile.get('accent_authority') not in (None,'editorial'):
        directions.append(accent)
        if (route:=routes.get('pronunciation')) and (cue:=PRONUNCIATION_ROUTES[route].instruction):
            directions.append(cue)
    if routes.get('age')=='child':
        directions.append(CHILD_DIRECTION)
    directions.extend(HABITS[habit][1] for habit in profile.get('habits',()))
    directions.append('Speak the complete English words.')
    return {'reference_direction':degree_cue+' '.join(directions),'reference_guidance':3,**register_evidence,
            **({'voice_routes':routes} if routes else {})}


SOURCE_TRAITS = {
    'register': {'low-pitched':'low','deep':'low','high-pitched':'high'},
    'pace': {'measured':'measured','rapid':'quick and alert'},
    'texture': {'rough':'dense rough edge','gravelly':'dense rough edge',
                'husky':'warm fine grain','breathy':'airy resonance',
                'nasal':'focused nasal ring','clear':'clean and direct'},
}


def marked_register(descriptions, fixed):
    """Keep the degree of a consistent narrated pitch when there is no edition direction for it."""
    pitch = fixed.get('pitch',{})
    if 'edition' in pitch.get('sources',()):
        return None
    descriptions = [row for row in descriptions if row['dimension']=='register'
                    and row.get('scope')!='observed_voice']
    sources = [row['source'] for row in descriptions if row.get('degree')=='very']
    values = {row['value'] for row in descriptions}
    if pitch:
        values.add(pitch['value'])
    if sources and len(values)==1:
        value, = values
        return {'pitch':value,'degree':'very','sources':sources}


def source_proposal(role, descriptions, recurring, *, allow_placement=False, series_body=None,
                    creature_frames=False, specific_edition_ages=False, actor_revision=REVISION):
    """Build a sparse voice direction from exact narrated properties."""
    observations = defaultdict(lambda: defaultdict(list))
    witnesses = {}

    def add(property_name, value, row):
        for source in (row['source'],*row.get('related_sources',())):
            identifier = key(source)[:24]
            witnesses[identifier] = source
            if identifier not in observations[property_name][value]:
                observations[property_name][value].append(identifier)

    for row in descriptions:
        dimension = row['dimension']
        if row['scope'] not in ('named_narration','portrayal_age','narrated_descriptor'):
            continue
        if dimension=='register':
            add('pitch', row['value'], row)
            for trait,value in SOURCE_TRAITS['texture'].items():
                if contains_phrase(row['description'].casefold(),trait):
                    add('texture', value, row)
        elif dimension in ('body','presentation','texture'):
            add('placement' if dimension=='presentation' else dimension,row['value'],row)
        elif dimension=='age':
            add('age',row['value'],row)
    phase_age = any(row['scope']=='portrayal_age' for row in descriptions)
    if not phase_age and set(observations.get('age',()))=={'adult'}:
        del observations['age']
    for row in recurring:
        for trait in row['traits']:
            for dimension,mapping in SOURCE_TRAITS.items():
                if trait in mapping:
                    add('pitch' if dimension=='register' else dimension,mapping[trait],row)

    if 'pitch' not in observations:
        for row in descriptions:
            if row['scope']=='observed_voice':
                add('pitch',row['value'],row)
    fixed = {name:{'value':value,'sources':sources} for name,options in observations.items()
             if len(options)==1 for value,sources in options.items()}
    body = fixed.pop('body',None)
    if series_body:
        body = {'value':series_body['form'],'sources':[series_body['observation']]}
    edition = fixed_properties({'revision':REVISION,'character':role['label'],
                                'edition_direction':role.get('brief',''),'durable_facts':{},
                                'narrated_ages':observations.get('age',{}),
                                'specific_edition_ages':specific_edition_ages})
    fixed.update(edition)
    if not body and not (fixed if allow_placement else fixed.keys()-{'placement'}):
        return None
    embodiment = body['value'] if body else None
    properties = body_properties({'revision':actor_revision,'body':{'name':embodiment}},
                                 observations.keys() | fixed.keys())
    if (not series_body and embodiment=='sand-fairy' and 'gesture' in properties
            and any(row['scope']=='narrated_descriptor' and row['value']==embodiment for row in descriptions)):
        properties['gesture'] = 'connected sweep'
    profile = {**properties,**{name:item['value'] for name,item in fixed.items()}}
    register = marked_register(descriptions,fixed) if 'pitch' in fixed else None
    placement = ' '.join(profile[name] for name in ('age','placement') if name in profile)
    voice = ' '.join(part for part in (placement,embodiment,'speaking voice') if part)
    directions = [voice[0].upper()+voice[1:]+'.']
    for name,noun in (('pitch','pitch'),('resonance','resonance'),('pace','pace')):
        if name in profile and (name!='pitch' or not register):
            directions.append(f'Use {profile[name]} {noun}.')
    if 'articulation' in profile:
        directions.append(f'Use {profile["articulation"]}.')
    for name,options in (('texture',TEXTURES),('gesture',GESTURES)):
        if name in profile:
            directions.append(options[profile[name]])
    conflicts = {name:options for name,options in observations.items()
                 if len(options)>1 and name not in fixed}
    return {'status':'proposed','method':'source_descriptions',
            'input_sha256':key([role['id'],profile,body,fixed,witnesses,*([register] if register else [])]),
            'profile':profile,**reference_direction(profile,embodiment,' '.join(directions),brief=role.get('brief',''),
                creature_frames=creature_frames,explicit_voice_properties=fixed,register=register,actor_revision=actor_revision),
            'explicit_voice_properties':fixed,'source_evidence':witnesses,
            **({'series_embodiment':series_body} if series_body else {}),
            **({'conflicting_voice_properties':conflicts} if conflicts else {}),
            **({'embodiment':{'name':embodiment,'sources':body['sources'],
                              'portrayal_properties':properties}} if body else {})}


PORTRAYAL_SCOPES = {'reported_subject','reported_title','possessive_action','resolved_reporting_pronoun',
                    'reporting_action'}
PORTRAYAL_RESONANCES = ('rounded and warm','clear and focused','bright and forward',
                       'light and airy','chest-centered','dry and textured')
PORTRAYAL_GESTURES = ('connected sweep','weight the landing','lift important stresses',
                     'compact turns','ease into emphasis')


def complete_source_portrayals(dossiers, roles, *, editorial_baseline=False):
    """Give source-bound roles a connected baseline when acoustic traits are sparse."""
    speaking = {role:row for role,row in dossiers.items() if row.get('spoken_words')}
    profiles = {role:proposal['profile'] for role,row in speaking.items()
                if (proposal:=row.get('actor_proposal')) and proposal['status']=='proposed'}
    counts = Counter((row.get('placement'),row.get('resonance'),row.get('gesture'))
                     for row in profiles.values())
    order = sorted(speaking,key=lambda role:(-speaking[role]['spoken_words'],role))
    for role in order:
        row = speaking[role]
        proposal = row.get('actor_proposal',{})
        prior = proposal.get('profile',{})
        age_only = prior.keys()=={'age'} and (prior['age'] in (AGE_VALUES | SPECIFIC_EDITION_AGES.keys())-{'adult'}
                                             or any(item['scope']=='portrayal_age'
                                                    for item in row.get('voice_fit_evidence',())))
        if role=='narrator' or (proposal and not age_only) or roles[role].get('voice'):
            continue
        observations = [item for item in row.get('voice_fit_evidence',())
                        if item['dimension']=='presentation']
        values = {item['value'] for item in observations}
        witnesses = {}
        placement = None
        if len(values)==1:
            for item in observations:
                if item['scope'] in PORTRAYAL_SCOPES:
                    witnesses.setdefault(item['scope'],item['source'])
            if witnesses:
                placement, = values
        if placement is None and not editorial_baseline:
            continue
        neighbors = [(profiles[other['role']],other['nearby_dialogue_count'])
                     for other in row['nearby_roles'] if other['role'] in profiles]

        def fit(choice):
            resonance,gesture = choice
            overlap = sum(count*(2*(other.get('resonance')==resonance)+(other.get('gesture')==gesture))
                          for other,count in neighbors)
            return counts[placement,resonance,gesture],overlap

        resonance,gesture = min(((sound,phrasing) for phrasing in PORTRAYAL_GESTURES
                                 for sound in PORTRAYAL_RESONANCES),key=fit)
        variant = counts[placement,resonance,gesture]
        counts[placement,resonance,gesture] += 1
        profile = profiles[role] = {**prior,
            **({'placement':placement} if placement else {}),'resonance':resonance,'gesture':gesture}
        voice = ' '.join(profile[field] for field in ('age','placement') if field in profile)
        header = voice.capitalize() if voice else 'Natural'
        direction = f'{header} speaking voice with {resonance} resonance. {GESTURES[gesture]}'
        method = 'source_portrayal' if witnesses else 'editorial_baseline'
        row['actor_proposal'] = {**proposal,'status':'proposed','method':method,'profile':profile,
            'input_sha256':key([role,profile,witnesses,variant,*([proposal['input_sha256']] if proposal else [])]),
            **reference_direction(profile,None,direction,brief=roles[role].get('brief','')),
            **({'source_portrayal':witnesses} if witnesses else {}),'editorial_acoustics':['resonance','gesture'],
            **({'reference_seed_offset':2*variant} if variant else {})}


def carry_source_pronunciation(dossiers, roles, witnesses):
    """Keep exact pronunciation evidence when using the source-only acoustic proposal."""
    for role,rows in witnesses.items():
        proposal = dossiers.get(role,{}).get('actor_proposal',{})
        if (proposal.get('method') not in ('source_descriptions','source_portrayal','editorial_baseline')
                or roles[role].get('voice')):
            continue
        projection,_ = project(roles[role],{'claims':[],'sections':[]},pronunciation_witnesses=rows)
        chosen = routed_pronunciation(projection) if edition_cues(projection) else printed_pronunciation(projection)
        if not chosen:
            continue
        accent,history = chosen
        witness = history[-1]['source_witness']
        evidence = ({'claim':accent['accent_claims'][0],'witness':witness} if accent['accent_claims']
                    else {'edition_clause':witness})
        cue = reference_direction(accent,None,accent['accent'].rstrip('. ')+'.')
        proposal['profile'] = {**proposal['profile'],**accent}
        proposal['reference_direction'] += ' '+cue['reference_direction']
        if routes:=cue.get('voice_routes'):
            proposal['voice_routes'] = {**proposal.get('voice_routes',{}),**routes}
        proposal['pronunciation_evidence'] = evidence
        proposal['input_sha256'] = key([proposal['input_sha256'],accent,evidence])


def carry_reported_age(dossiers, observations):
    """Keep the exact age in a finished brief when it agrees with the actor profile."""
    for role,rows in observations.items():
        proposal = dossiers.get(role,{}).get('actor_proposal',{})
        profile = proposal.get('profile',{})
        evidence = [row for row in rows if row.get('basis')=='self_report' and 'age_years' in row]
        ages = {row['age_years'] for row in evidence}
        if proposal.get('status')!='proposed' or len(ages)!=1:
            continue
        years, = ages
        if profile.get('age')!=young_portrayal(years):
            continue
        cue = 'Use the clear, conversational speech of a '+number(years).replace(' ','-')+'-year-old.'
        direction = proposal['reference_direction']
        if CHILD_DIRECTION in direction:
            direction = direction.replace(CHILD_DIRECTION,cue)
        else:
            direction += ' '+cue
        proposal['reference_direction'] = direction
        proposal['reported_age'] = {'years':years,'evidence':evidence}
        proposal['input_sha256'] = key([proposal['input_sha256'],proposal['reported_age']])


def refresh_contrasts(ledger, changed):
    contrasts = ledger.get('contrasts',{})
    affected = changed | {role for role,row in contrasts.items() if row.get('nearby_role') in changed}
    for role in affected:
        contrasts.pop(role,None)
    ledger['contrast_done'] = [role for role in ledger.get('contrast_done',()) if role not in affected]


def phrasing_topics(projection):
    return (PHRASING_TOPICS|{'disposition'} if projection.get('casting_portrayal_revision',0)>=2
            else PHRASING_TOPICS)


def phrasing_options(projection, *, series=(), expanded=True):
    brief = projection['edition_direction']
    if not projection.get('body') and requested_deep_warrior(brief):
        return ('weight the landing','compact turns')
    if requested_stoic_warrior(brief):
        return ('weight the landing','compact turns','measured emphasis','crisp points of stress')
    if projection['revision']<9:
        return tuple(PHRASING if projection['revision']>=7 else GESTURES)
    evidence = [brief]
    evidence.extend(row['text'] for row in projection['portrayal']
                    if row['topic'] in phrasing_topics(projection))
    evidence.extend(row['statement'] for row in projection['durable_facts'].values()
                    if row['facet'] in ('speech_behavior','disposition') and row['stance'] in ('asserted','claimed'))
    evidence.extend(row['statement'] for row in projection.get('portrayal_observations',()))
    evidence.extend(card['statement'] for card in series)
    evidence.extend(card['statement'] for card in projection.get('reviewed_series_portrayal',()))
    clauses = [clause for text in evidence for clause in PORTRAYAL_CLAUSE.split(text)]
    def supported(cue,withdrawn=WITHDRAWN_PORTRAYAL):
        def negated(clause,match):
            if projection.get('casting_cue_scope_revision'):
                return (SCOPED_WITHDRAWN_PORTRAYAL.search(clause,0,match.start())
                        or AVOIDED_TRAIT.search(clause[:match.start()]))
            return withdrawn.search(clause,0,match.start())

        return any(not negated(clause,match)
                   for clause in clauses for match in cue.finditer(clause))
    eligible = [gesture for gesture,cue in PORTRAYAL_CUES.items() if supported(cue)]
    if (expanded and 'playful turns' not in eligible
            and supported(PLAYFUL_DISPOSITION,WITHDRAWN_PLAYFUL_DISPOSITION)):
        eligible.append('playful turns')
    return (*GESTURES,*eligible)


def phrasing_current(ledger):
    return ledger.get('phrasing_revision')==PHRASING_REVISION


def phrasing_upgrade(row, projection):
    return (projection.get('phrasing_revision')==PHRASING_REVISION and 'design' in row
            and row.get('input_sha256')==key({name:value for name,value in projection.items()
                                             if name!='phrasing_revision'}))


def series_phrasing_binding(row, projection, cards, gesture):
    inputs = [row['input_sha256'],cards,gesture]
    if phrasing_options(projection,series=cards)!=phrasing_options(projection,series=cards,expanded=False):
        inputs.append({'phrasing_revision':PHRASING_REVISION})
    return key(inputs)


def complete_portrayal_gesture(acquire, projection, biography, row, series):
    if ('design' not in row or biography.get('persona_revision',0)<12
            or not any(item['topic'] in phrasing_topics(projection) for item in projection['portrayal'])
            or 'gesture' in body_properties(projection,fixed_properties(projection))):
        return
    try:
        gesture,observed = portrayal_gesture(acquire(),projection,series)
        row['design'] = validate({**row['design'],'gesture':gesture},projection)
        row['portrayal_gesture'] = {'choice':gesture,'observation':observed}
    except Error as error:
        if not isinstance(error,ContextLimit) and error.code!='local_text_reply':
            raise
        row['portrayal_gesture'] = {'error':error.code}


def select_gesture(runtime, projection, state, guidance, *, series=()):
    from .cast_feedback import guidance as feedback_guidance

    gestures = phrasing_options(projection,series=series)
    schema = {'type':'object','properties':{'gesture':enumeration(gestures)},'required':['gesture'],
              'additionalProperties':False}
    state = {**state,'available_gestures':{gesture:PHRASING[gesture] for gesture in gestures}}
    if feedback:=projection.get('casting_feedback'):
        state['casting_feedback'] = feedback
    messages = [{'role':'system','content':feedback_guidance(guidance,state)},
                {'role':'user','content':json.dumps(state,ensure_ascii=False)}]
    reply,observed = runtime.decide(messages,schema,96)
    if reply.keys()!={'gesture'} or reply['gesture'] not in gestures:
        raise Error('local_text_reply','The phrasing reply did not choose an available gesture.')
    return reply['gesture'],observed


def direct_dispositions(projection):
    """Keep source qualities available when a rewritten portrait dilutes them."""
    if projection.get('casting_portrayal_revision',0)<2:
        return []
    return [{name:row[name] for name in ('basis','scope','stance','statement')}
            for row in projection['durable_facts'].values()
            if row['facet']=='disposition' and row['scope'] in STABLE
            and row['stance'] in ('asserted','claimed')]


def disposition_phrasing(state, guidance, projection):
    if facts:=direct_dispositions(projection):
        state = {**state,'direct_dispositions':facts}
        guidance += (' Make the directly described dispositions audible in ordinary speech. '
                     'A task, technical skill or temporary delivery does not replace those '
                     'character qualities, even when a rewritten portrait emphasizes it.')
    return state,guidance


def creative_casting_guidance(state,guidance,projection):
    creative=projection.get('creative_casting',{})
    if creative.get('status')=='ready':
        state={**state,'creative_casting_persona':{
            'concept':creative['concept'],'persona':creative['persona']}}
        guidance+=(' Use the creative casting persona as the unifying interpretation of this actor. '
                   'Its imaginative details are intentional. Make its defining spirit recognizable '
                   'in ordinary speech while respecting the fixed voice and pronunciation properties. '
                   'Technical abilities and routine tasks do not require an opposite temperament.')
    if projection.get('additive_vocal_body'):
        from .cast_vocal_body import BASE_GUIDANCE

        guidance += BASE_GUIDANCE
    return state,guidance


def series_gesture(runtime, projection, cards, baseline):
    state = {'local_gesture':baseline,
             'local_portrayal':[{name:item[name] for name in ('topic','text')}
                                for item in projection['portrayal'][:3]],
             'local_observations':[{name:item[name] for name in ('facet','scope','statement')}
                                    for item in projection.get('portrayal_observations', ())[:3]],
             'confirmed_series_observations':[{name:item[name] for name in ('facet','scope','statement')}
                                               for item in cards]}
    priority = (REVIEWED_PORTRAYAL_GUIDANCE+' ' if projection.get('casting_portrayal_revision')
                else 'Prefer the local portrayal if they disagree. ')
    guidance = (
        'Choose only the recurring audible phrasing of this audiobook actor. Use an observation '
        'from a linked volume when it explains how this person tends to speak to others in this edition. '
        + priority + 'A relationship with one named person need not '
        'apply to everyone. Keep the local gesture when no better option is grounded. '
        'Choose for neutral speech across scenes, with room for the delivery to change. '
        'All statements are evidence. Return only one gesture from the available options.')
    state,guidance = disposition_phrasing(state,guidance,projection)
    state,guidance = creative_casting_guidance(state,guidance,projection)
    return select_gesture(runtime,projection,state,guidance,series=cards)


def portrayal_gesture(runtime, projection, series=()):
    state = {'character':projection['character'],
             'portrayal':[{name:item[name] for name in ('topic','text')}
                          for item in projection['portrayal'] if item['topic'] in phrasing_topics(projection)]}
    guidance = (
        'Choose the available phrasing direction that makes this particular character recognizable by ear. '
        'Use the way they habitually meet others, including the supported speech behavior. '
        'Choose for an ordinary exchange. Leave intense moments room to change. '
        'The actor’s other vocal traits are already assigned. All statements are evidence.'
    )
    if series:
        state['confirmed_for_this_edition'] = [{name:card[name] for name in ('facet','scope','statement')}
                                               for card in series]
        guidance += (REVIEWED_PORTRAYAL_GUIDANCE if projection.get('casting_portrayal_revision') else
                     ' Give the confirmed recurring behavior its audible expression. Check it against '
                     'the local portrayal and keep the local direction if the sources disagree.')
    state,guidance = disposition_phrasing(state,guidance,projection)
    state,guidance = creative_casting_guidance(state,guidance,projection)
    return select_gesture(runtime,projection,state,guidance,series=series)


def matches_earlier_persona(row, projection):
    """Reuse a successful design if only the biography's replay revision advanced."""
    revision = projection.get('persona_revision',0)
    if 'design' not in row or projection['revision']!=REVISION or revision>PERSONA_REVISION:
        return False
    # Writer refreshes can change their cache epoch without changing this actor.
    # Match the entire earlier projection and preserve its reference recipe key.
    return any(row['input_sha256']==key({**projection,'persona_revision':earlier})
               for earlier in range(ACTOR_COMPATIBILITY_REVISION,revision))


def projection_revision(ledger, row):
    revision = row.get('projection_revision',ledger['revision'])
    if type(revision) is not int or revision not in READABLE_REVISIONS:
        raise Error('cast_analysis_receipt','A saved actor design has an unsupported revision.')
    return revision


def creative_roles(ledger):
    roles = ledger.get('creative_casting_roles',{})
    if (not isinstance(roles,dict) or any(
            not isinstance(role,str) or not role or role=='narrator' or not isinstance(row,dict)
            or row.keys()-{'generation','reference_seed_offset','request_sha256','feedback','feedback_decision','feedback_history'}
            or not {'generation','reference_seed_offset','request_sha256','feedback'}<=row.keys()
            or 'feedback_decision' in row and row['feedback_decision']!='rejected'
            or any(type(row[field]) is not int or row[field]<1 for field in ('generation','reference_seed_offset'))
            or not isinstance(row['request_sha256'],str) or len(row['request_sha256'])!=64
            or any(c not in '0123456789abcdef' for c in row['request_sha256'])
            or not isinstance(row['feedback'],str) or not 1<=len(row['feedback'].strip())<=1800
            for role,row in roles.items())):
        raise Error('cast_analysis_receipt','A saved character recasting request is invalid.')
    from .cast_feedback import review_history

    for role,row in roles.items():
        if 'feedback_history' in row:
            try:
                if row.get('feedback_decision')!='rejected' or review_history(role,row['feedback_history'])!=row['feedback_history']:
                    raise ValueError
            except (Error,ValueError) as exc:
                raise Error('cast_analysis_receipt','A saved character recasting request is invalid.') from exc
    return roles


def creative_enabled(ledger,role=None):
    return (ledger.get('creative_casting_revision')==1
            or (role in creative_roles(ledger) if role is not None else bool(creative_roles(ledger))))


def creative_current(ledger):
    from .cast_frame_distillation import current as frame_current
    from .cast_vocal_body import current as vocal_body_current

    if not frame_current(ledger) or not vocal_body_current(ledger):
        return False
    if not creative_enabled(ledger):
        return True
    from .cast_imagination import portrait_recovery_current,recipe

    return ledger.get('creative_casting_recipe')==recipe() and portrait_recovery_current(ledger)


def creative_projection(role,biography,projection,ledger,acquire=None,checkpoint=None):
    if (not creative_enabled(ledger,role['id']) or role.get('voice')
            or role['id']=='narrator'):
        return projection
    from . import cast_imagination

    recast = creative_roles(ledger).get(role['id'])
    if recast:
        from .cast_feedback import rejected_actor

        feedback = ({'about':'previous_actor','comment':recast['feedback']}
                    if 'feedback_decision' not in recast else rejected_actor(
                        recast['feedback'],history=recast.get('feedback_history',())))
        projection = {**projection,'casting_feedback':feedback}
    prior=ledger.get('creative_personas',{}).get(role['id'],{})
    # Inspection without a document can read the bound saved context. A normal
    # source-backed read supplies fresh context, including an explicitly empty
    # sample if ownership changed, and therefore invalidates a stale design.
    dialogue=biography.get('casting_dialogue',prior.get('casting_dialogue'))
    prepared = cast_imagination.material(role,biography,projection,dialogue=dialogue)
    if recast:
        prepared['input_sha256'] = key([prepared['input_sha256'],'recast',recast['generation'],recast['request_sha256']])
    if acquire is None:
        entry = ledger.get('creative_personas',{}).get(role['id'],{})
    else:
        entry = ledger.setdefault('creative_personas',{}).setdefault(role['id'],{})
        try:
            cast_imagination.complete(acquire,prepared,entry,checkpoint)
        except Error as error:
            if not isinstance(error,ContextLimit) and error.code!='local_text_reply':
                raise
            entry['error'] = error.code
            checkpoint('after_cast_persona_fidelity')
    return cast_imagination.attach(projection,entry,prepared)


def complete(acquire, biographies, analysis, ledger, checkpoint, *, source_registers=False,
             source_voice_fit=None, creative_casting=False, character_frame=False, vocal_body=False,
             vocal_body_strategy=None):
    from . import cast_vocal_body

    if vocal_body_strategy is not None and vocal_body_strategy not in cast_vocal_body.STRATEGIES:
        raise Error('cast_vocal_body', 'The vocal-body strategy is unsupported.')
    cast_vocal_body.selected_strategy(ledger)
    if creative_casting:
        ledger['creative_casting_revision'] = 1
    if ledger.get('reference_vocal_body_revision') not in (None, 1):
        raise Error('cast_analysis_receipt', 'A saved vocal-body stage has an unsupported revision.')
    if vocal_body or vocal_body_strategy is not None:
        if not creative_enabled(ledger):
            raise Error('cast_vocal_body', 'Vocal-body preparation requires a creative character design.')
        ledger['reference_vocal_body_revision'] = 1
        character_frame = True
        if vocal_body_strategy is not None:
            ledger['reference_vocal_body_strategy'] = vocal_body_strategy
    body_enabled = ledger.get('reference_vocal_body_revision') == 1
    body_strategy = cast_vocal_body.selected_strategy(ledger)
    if not body_enabled and 'reference_vocal_body_strategy' in ledger:
        raise Error('cast_analysis_receipt', 'A saved vocal-body strategy has no body stage.')
    if body_enabled:
        character_frame = True
    if ledger.get('reference_character_frame_revision') not in (None, 1):
        raise Error('cast_analysis_receipt', 'A saved character-frame stage has an unsupported revision.')
    if character_frame:
        ledger['reference_character_frame_revision'] = 1
    frame_enabled = ledger.get('reference_character_frame_revision') == 1
    frame_inputs = {}
    projections = {}
    fit = getattr(analysis,'source_voice_fit',0) if source_voice_fit is None else source_voice_fit
    series = getattr(analysis,'series_portrayal',{})
    series_bodies = getattr(analysis,'series_embodiment',{})
    creature_frames = getattr(analysis,'source_voice_fit',0)>=CREATURE_VOICE_FIT
    specific_edition_ages = analysis.discovery.get('identity_revision',0)>=EXPLICIT_AGE_BRIEF_REVISION
    inference = (casting_inference_enabled(analysis) or ledger.get('casting_inference_revision')==1
                 or ledger.get('creative_casting_revision')==1)
    if inference:
        ledger['casting_inference_revision'] = 1
    # Keep the pronunciation witness policy of older ledgers when repairing them.
    if ledger['revision']==REVISION:
        ledger['reviewed_pronunciation'] = True
    witnesses = source_pronunciation(analysis,ledger)
    biographies = voice_biographies(analysis,dict(biographies),
                                    pronunciation=witnesses if ledger.get('reviewed_pronunciation') else (),
                                    inference=inference,actors=ledger)
    for identifier,biography in biographies.items():
        if identifier not in analysis.roles:
            continue
        role_inference = inference or creative_enabled(ledger,identifier)
        if role_inference and (identifier=='narrator' or analysis.roles[identifier].get('voice')):
            continue
        if not (role_inference or biography['claims'] or identifier in series or identifier in series_bodies
                or witnesses.get(identifier)):
            if identifier in ledger['profiles']:
                ledger['profiles'].pop(identifier)
                refresh_contrasts(ledger,{identifier})
                checkpoint('after_cast_actor')
            continue
        role = analysis.roles[identifier]
        registers = analysis.source_registers.get(identifier) if source_registers else None
        inputs = dict(narration=analysis.source_presentations.get(identifier,()),
                      register_descriptions=register_descriptions(analysis,identifier,fit),
                      registers=registers,source_age=fit>=9,source_voice_fit=fit,
                      series_body=series_bodies.get(identifier),creature_frames=creature_frames,
                      specific_edition_ages=specific_edition_ages,
                      casting_inference=role_inference,
                      casting_setting=casting_setting(analysis) if role_inference else '',
                      pronunciation_witnesses=witnesses.get(identifier,()),
                      identity_witnesses=getattr(analysis,'source_voice_introductions',{}).get(identifier,()))
        if frame_enabled:
            frame_inputs[identifier] = inputs
        row = ledger['profiles'].get(identifier,{})
        revision = projection_revision(ledger,row) if row else REVISION
        if creative_enabled(ledger,identifier):
            revision = REVISION
        projection,_ = project(role,biography,revision=revision,**inputs)
        projection = creative_projection(role,biography,projection,ledger,acquire,checkpoint)
        if body_enabled and creative_enabled(ledger,identifier):
            from .cast_vocal_body import base_projection

            projection = base_projection(projection)
        binding = key(projection)
        if projection.get('creative_casting',{}).get('status')=='needs_review':
            ledger['profiles'][identifier] = {'input_sha256':binding,'error':'creative_casting_review'}
            projections[identifier] = projection
            checkpoint('after_cast_actor')
            continue
        if phrasing_upgrade(row,projection):
            # A newly available phrasing choice does not require another actor.
            row = {**row,'input_sha256':binding,'design':dict(row['design'])}
            refresh_contrasts(ledger,{identifier})
            complete_portrayal_gesture(acquire,projection,biography,row,series.get(identifier,()))
            ledger['profiles'][identifier] = row
            projections[identifier] = projection
            checkpoint('after_cast_actor')
            continue
        current = row.get('input_sha256')==binding or matches_earlier_persona(row,projection)
        if not current or (revision!=REVISION and not {'design','error'}.intersection(row)):
            if row:
                refresh_contrasts(ledger,{identifier})
            if revision!=REVISION:
                projection,_ = project(role,biography,revision=REVISION,**inputs)
                binding = key(projection)
            same_pronunciation = any(field in projection and row.get('input_sha256')==key(
                {name:value for name,value in projection.items() if name!=field})
                for field in ('narrated_ages','portrayal_observations','specific_edition_ages',
                              'casting_presentation_revision','casting_cue_scope_revision'))
            pronunciation_fields = ('pronunciation','pronunciation_observation') if same_pronunciation else ()
            row = {'input_sha256':binding,**{name:row[name] for name in pronunciation_fields if name in row}}
            if ledger['revision']!=REVISION:
                row['projection_revision'] = REVISION
        projections[identifier] = projection
        if 'design' in row or 'error' in row:
            continue
        try:
            if 'pronunciation' not in row:
                runtime = (acquire() if role_inference or pronunciation_facts(projection['durable_facts'])
                           or edition_cues(projection) else None)
                try:
                    try:
                        row['pronunciation'],row['pronunciation_observation'] = pronunciation(runtime,projection)
                    except ContextLimit:
                        row['pronunciation'],row['pronunciation_observation'] = pronunciation(
                            runtime,projection,compact=True)
                except Error as error:
                    if role_inference:
                        raise
                    if not isinstance(error,ContextLimit) and error.code!='local_text_reply':
                        raise
                    row['pronunciation'] = editorial_pronunciation()
                    row['pronunciation_observation'] = {'error':error.code}
                ledger['profiles'][identifier] = row
                checkpoint('after_cast_actor_pronunciation')
            if role_inference and 'presentation' not in row:
                fixed = fixed_properties(projection)
                body = body_properties(projection,fixed)
                if 'placement' in fixed or 'placement' in body:
                    row['presentation'] = {'placement':fixed['placement']['value']
                                           if 'placement' in fixed else body['placement']}
                    row['presentation_observation'] = {'method':'established_voice'}
                else:
                    from .cast_pronunciation_inference import presentation as infer_presentation

                    try:
                        row['presentation'],row['presentation_observation'] = infer_presentation(acquire(),projection)
                    except ContextLimit:
                        row['presentation'],row['presentation_observation'] = infer_presentation(
                            acquire(),projection,compact=True)
                ledger['profiles'][identifier] = row
                checkpoint('after_cast_actor_presentation')
            try:
                row['design'],row['observation'] = request(acquire(),projection,accent=row['pronunciation'],
                                                          presentation=row.get('presentation'))
            except ContextLimit:
                row['design'],row['observation'] = request(acquire(),projection,compact=True,
                                                          accent=row['pronunciation'],presentation=row.get('presentation'))
                row['compact'] = True
        except ContextLimit:
            row['error'] = 'context_limit'
        except Error as error:
            if error.code!='local_text_reply':
                raise
            row['error'] = error.code
        complete_portrayal_gesture(acquire,projection,biography,row,series.get(identifier,()))
        ledger['profiles'][identifier] = row
        checkpoint('after_cast_actor')
    separate(acquire,projections,analysis,ledger,checkpoint)
    for identifier,cards in series.items():
        row = ledger['profiles'][identifier]
        if 'design' not in row:
            continue
        profile = ledger.get('contrasts',{}).get(identifier,{}).get('design',row['design'])
        projection = projections[identifier]
        binding = series_phrasing_binding(row,projection,cards,profile['gesture'])
        if row.get('series_gesture',{}).get('input_sha256')==binding:
            continue
        result = {'input_sha256':binding}
        if 'gesture' in body_properties(projection,fixed_properties(projection)):
            result.update(gesture=profile['gesture'],method='established_body')
        elif (row.get('portrayal_gesture',{}).get('choice')
                and set(projection.get('series_observations',()))=={card['observation'] for card in cards}):
            result.update(gesture=profile['gesture'],method='checked_portrait')
        else:
            try:
                result['gesture'],result['observation'] = series_gesture(
                    acquire(),projection,cards,profile['gesture'])
            except Error as error:
                if not isinstance(error,ContextLimit) and error.code!='local_text_reply':
                    raise
                result['error'] = error.code
        row['series_gesture'] = result
        checkpoint('after_cast_actor_series_gesture')
    ledger['phrasing_revision'] = PHRASING_REVISION
    if creative_enabled(ledger):
        from .cast_imagination import PORTRAIT_RECOVERY_REVISION,portrait_recovery_current,recipe

        ledger['creative_casting_recipe'] = recipe()
        if not portrait_recovery_current(ledger):
            ledger['portrait_recovery_revision'] = PORTRAIT_RECOVERY_REVISION
    if frame_enabled:
        from . import cast_frame_distillation, cast_character_frame, cast_vocal_body

        for identifier, inputs in frame_inputs.items():
            role = analysis.roles[identifier]
            proposal = inspect(role, biographies[identifier], ledger, **inputs,
                source_portrayal=analysis.source_voice_fit>=3, series=series.get(identifier,()),
                name_actor_forms=getattr(analysis,'name_actor_forms',False), character_frame=False, vocal_body=False)
            if not proposal or proposal['status'] != 'proposed' or role.get('voice'):
                continue
            frame = cast_character_frame.compile_frame(proposal.get('creative_casting'),
                form=proposal.get('embodiment',{}).get('name'), label=role['label'],
                durable_facts=projections[identifier]['durable_facts'])
            prepared = cast_frame_distillation.material(proposal, role, frame)
            if prepared and prepared['required']:
                entry = ledger.setdefault('reference_character_frames',{}).setdefault(identifier,{})
                cast_frame_distillation.complete(acquire, prepared, entry, checkpoint)
            if body_enabled:
                framed = cast_character_frame.apply(proposal, role,
                    durable_facts=projections[identifier]['durable_facts'],
                    distillation=ledger.get('reference_character_frames',{}).get(identifier))
                body_material = cast_vocal_body.material(framed, role,
                    durable_facts=projections[identifier]['durable_facts'], strategy=body_strategy)
                if body_material:
                    entry = ledger.setdefault('reference_vocal_bodies',{}).setdefault(identifier,{})
                    cast_vocal_body.complete(acquire, body_material, entry, checkpoint)
        ledger['reference_character_frame_recipe'] = cast_frame_distillation.recipe()
        if body_enabled:
            ledger['reference_vocal_body_recipe'] = cast_vocal_body.recipe(body_strategy)


def contrast_current(ledger, role=None):
    """A prior contrast must not silently retain the superseded forced changes."""
    if ledger.get('contrast_revision')==CONTRAST_REVISION:
        return True
    return not any('design' in row and row['design']!=ledger['profiles'].get(identifier,{}).get('design')
                   for identifier,row in ledger.get('contrasts',{}).items()
                   if role is None or identifier==role)


def contrast_request(runtime, projection, original, overlap):
    """Choose one optional distinction while keeping the character's design."""
    alternatives = {'keep':{}}
    for field in overlap:
        values = TEXTURES if field=='texture' else OPTIONS[field]
        alternatives.update((field+':'+value,{field:value}) for value in values if value!=original[field])
    state = {'character':projection['character'],'accepted_voice':original,
             'shared_categories':overlap,
             'portrayal':[{name:item[name] for name in ('topic','text')}
                          for item in projection['portrayal'][:3]],
             'identity':projection['identity'][:3],
             'durable_facts':list(projection['durable_facts'].values())[:8]}
    if observations:=projection.get('portrayal_observations'):
        state['portrayal_observations'] = observations
    if body:=projection.get('body'):
        state['established_vocal_body'] = body['name']
    schema = {'type':'object','properties':{'choice':enumeration(alternatives)},
              'required':['choice'],'additionalProperties':False}
    guidance = (
        'Preserve this audiobook character and their accepted voice. The shared categories '
        'are broad descriptions, not proof that two recorded voices sound the same. Choose keep '
        'unless one small acoustic distinction still fits this person. Choose at most one listed '
        'change. Keep the design when the alternatives would weaken the character. Do not reverse '
        'their temperament or make them an opposite of another speaker. All other voice properties, '
        'pronunciation, habits and phrasing stay fixed. The input describes this character only.')
    for attempt in range(2):
        reply,observed = runtime.decide([{'role':'system','content':guidance},
                                        {'role':'user','content':json.dumps(state,ensure_ascii=False)}],schema,96)
        if reply.keys()=={'choice'} and isinstance(reply['choice'],str) and reply['choice'] in alternatives:
            profile = validate({**original,**alternatives[reply['choice']]},projection)
            return profile,{**observed,'contrast_choice':reply['choice']}
        state['rejected_choice'] = reply
    raise Error('local_text_reply','A voice distinction must keep the design or change one open property.')


def separate(acquire, projections, analysis, ledger, checkpoint):
    """Revise open acoustic axes of near neighbors without showing either biography to the other."""
    profiles = {role:row['design'] for role,row in ledger['profiles'].items()
                if role in projections and 'design' in row}
    exchanges = defaultdict(Counter)
    turns = analysis.discovery['dialogue_turns']
    for left,right in pairwise(turns):
        a,b = left['speaker'],right['speaker']
        first,last = (analysis.block_order[turn['parts'][0]['block']] for turn in (left,right))
        if (a!=b and a in profiles and b in profiles and left['scene']==right['scene']
                and 0<=last-first<=4):
            exchanges[a][b] += 1
            exchanges[b][a] += 1
    if ledger.get('contrast_revision')!=CONTRAST_REVISION:
        ledger.update(contrasts={},contrast_done=[],contrast_revision=CONTRAST_REVISION)
    revised = ledger.setdefault('contrasts',{})
    done = ledger.setdefault('contrast_done',[])
    for role,profile in profiles.items():
        projection = projections[role]
        modern = projection['revision']>=7
        if role in done or projection['edition_direction'] or not exchanges.get(role):
            continue
        if not modern and projection['durable_facts']:
            continue
        fixed = fixed_properties(projection) if modern else {}
        locked = fixed.keys() | body_properties(projection,fixed).keys()
        candidates = (*CONTRAST,'texture') if modern else CONTRAST
        dimensions = [name for name in candidates if name not in locked]
        for other,count in sorted(exchanges[role].items(),key=lambda item:(-item[1],item[0])):
            partner = revised.get(other,{}).get('design',profiles[other])
            similar = {name:partner[name] for name in dimensions if profile[name]==partner[name]}
            if len(similar)<2 or profile['pitch']!=partner['pitch']:
                continue
            binding = key([CONTRAST_REVISION,projection,profile,other,similar])
            if revised.get(role,{}).get('input_sha256')!=binding:
                row = {'input_sha256':binding,'nearby_role':other,'overlapping_traits':similar,'exchanges':count}
                try:
                    row['design'],row['observation'] = contrast_request(acquire(),projection,profile,similar)
                except ContextLimit:
                    row['error'] = 'context_limit'
                except Error as error:
                    if error.code!='local_text_reply':
                        raise
                    row['error'] = error.code
                revised[role] = row
            break
        done.append(role)
        checkpoint('after_cast_actor_contrast')


def inspect(role, biography, ledger, *, source_portrayal=False, narration=(), registers=None, source_age=False,
            source_voice_fit=0, series=(), series_body=None, pronunciation_witnesses=(), identity_witnesses=(),
            name_actor_forms=False, creature_frames=False, specific_edition_ages=False, register_descriptions=(),
            casting_inference=False,casting_setting='',character_frame=None,vocal_body=None):
    if ledger.get('revision') not in READABLE_REVISIONS or role['id'] not in ledger['profiles']:
        return None
    casting_inference = casting_inference or creative_enabled(ledger,role['id'])
    row = ledger['profiles'][role['id']]
    projection,scene = project(role,biography,projection_revision(ledger,row),narration=narration,
                               registers=registers,register_descriptions=register_descriptions,source_age=source_age,
                               source_voice_fit=source_voice_fit,series_body=series_body,
                               pronunciation_witnesses=pronunciation_witnesses,identity_witnesses=identity_witnesses,
                               creature_frames=creature_frames,specific_edition_ages=specific_edition_ages,
                               casting_inference=casting_inference,casting_setting=casting_setting)
    projection = creative_projection(role,biography,projection,ledger)
    if (vocal_body is True or ledger.get('reference_vocal_body_revision') == 1) and creative_enabled(ledger,role['id']):
        from .cast_vocal_body import base_projection

        projection = base_projection(projection)
    if row['input_sha256']!=key(projection) and not matches_earlier_persona(row,projection):
        return {'status':'needs_refresh','scene_evidence':scene,
                **({'reason':'voice_phrasing_changed'} if phrasing_upgrade(row,projection) else {})}
    if 'error' in row:
        return {'status':row['error'],'scene_evidence':scene}
    if 'design' not in row:
        if 'pronunciation' in row and not ledger.get('complete'):
            return None
        raise Error('cast_analysis_receipt','A saved actor proposal is missing its voice design.')
    contrast = ledger.get('contrasts',{}).get(role['id'],{})
    if not contrast_current(ledger,role['id']):
        return {'status':'needs_refresh','reason':'voice_contrast_changed','scene_evidence':scene}
    profile = validate(contrast.get('design',row['design']),projection)
    if casting_inference and row.get('presentation',{}).get('placement')!=profile['placement']:
        raise Error('cast_analysis_receipt','A saved actor changed its selected vocal presentation.')
    input_sha = row['input_sha256']
    series_receipt = None
    if series:
        saved = row.get('series_gesture',{})
        binding = series_phrasing_binding(row,projection,series,profile['gesture'])
        if (saved and saved.get('input_sha256')!=binding
                and saved.get('input_sha256')==key([row['input_sha256'],series,profile['gesture']])):
            return {'status':'needs_refresh','reason':'voice_phrasing_changed','scene_evidence':scene}
        if saved.get('input_sha256')==binding:
            series_receipt = {'baseline_gesture':profile['gesture'],
                              'observations':[card['observation'] for card in series]}
            if 'method' in saved:
                series_receipt['method'] = saved['method']
            if 'error' in saved:
                series_receipt['error'] = saved['error']
            elif ((saved.get('method')=='established_body' and saved.get('gesture')==profile['gesture'])
                  or saved.get('gesture') in phrasing_options(projection,series=series)):
                if saved['gesture']!=profile['gesture']:
                    input_sha = key([input_sha,saved['gesture']])
                profile = {**profile,'gesture':saved['gesture']}
                series_receipt['gesture'] = profile['gesture']
            else:
                raise Error('cast_analysis_receipt','A saved series phrasing decision is invalid.')
    fixed = fixed_properties(projection) if projection['revision']>=4 else {}
    register = marked_register(register_descriptions,fixed) if projection['revision']>=4 else None
    if register:
        profile = {**profile,'pitch':register['pitch']}
        input_sha = key([input_sha,register])
    body = body_properties(projection,fixed)
    guided = (not projection.get('additive_vocal_body') and 'body' in projection and profile['pitch']=='high'
              and profile.get('texture')=='dense rough edge')
    shape = (projection.get('body',{}).get('name')
             if source_portrayal and not projection.get('additive_vocal_body') else None)
    history = row.get('pronunciation_observation')
    witness = history[-1].get('source_witness') if isinstance(history,list) and history else None
    brief = projection['edition_direction']
    include_pitch = register is not None or 'pitch' in fixed or not requested_stoic_warrior(brief)
    neutral = compile_direction(profile,include_pitch=include_pitch and register is None,
                                embodiment=shape if name_actor_forms else None)
    reference = reference_direction(profile,shape,neutral,guided=guided,brief=brief,creature_frames=creature_frames,
                                    explicit_voice_properties=fixed,register=register,contemporary=casting_inference,
                                    actor_revision=projection['revision'])
    if not include_pitch:
        reference['reference_pitch_open'] = True
    if (source_voice_fit==14 and profile['pitch']=='low'
            and profile.get('gesture')=='lift important stresses'):
        # A pitch-lift cue in the conditioning reference can overrule the role's baseline.
        reference['reference_direction'] = reference['reference_direction'].replace(
            ' '+GESTURES['lift important stresses'],'',1)
    pronunciation_evidence = None
    if witness and profile['accent_claims']:
        pronunciation_evidence = {'claim':profile['accent_claims'][0],'witness':witness}
        for row in pronunciation_witnesses:
            if row['id']==profile['accent_claims'][0] and row.get('support'):
                pronunciation_evidence['support'] = row['support']
                break
    elif witness and profile['accent_authority']=='edition_direction' and 'edition_pronunciation' in projection:
        pronunciation_evidence = {'edition_clause':witness}
    if recast:=creative_roles(ledger).get(role['id']):
        offset = reference.get('reference_seed_offset',0)+recast['reference_seed_offset']
        reference['reference_seed_offset'] = offset
        input_sha = key([input_sha,'recast',recast['generation'],offset])
    proposal = {'status':'proposed','input_sha256':input_sha,'profile':profile,
            **({'creative_casting':projection['creative_casting']} if 'creative_casting' in projection else {}),
            **({'casting_inference_revision':projection['casting_inference_revision']} if casting_inference else {}),
            **reference,
            'scene_evidence':scene,
            **({'portrayal_observations':projection['portrayal_observations']}
               if 'portrayal_observations' in projection else {}),
            **({'series_portrayal':series_receipt} if series_receipt else {}),
            **({'series_embodiment':series_body} if series_body else {}),
            **({'explicit_voice_properties':fixed} if fixed else {}),
            **({'narrator_presentation':projection['narrator_presentation']}
               if 'narrator_presentation' in projection else {}),
            **({'embodiment':{**projection['body'],'portrayal_properties':body}}
               if 'body' in projection else {}),
            **({'pronunciation_evidence':pronunciation_evidence} if pronunciation_evidence else {}),
            **({'portrayal_gesture':row['portrayal_gesture']} if 'portrayal_gesture' in row else {}),
            **({'scene_contrast':{name:value for name,value in contrast.items()
                                 if name not in ('design','observation')}} if contrast else {})}
    if vocal_body is None:
        vocal_body = character_frame is not False and ledger.get('reference_vocal_body_revision') == 1
    if vocal_body:
        if character_frame is False:
            raise Error('cast_vocal_body', 'A vocal body requires its character frame.')
        character_frame = True
    if character_frame is None:
        character_frame = ledger.get('reference_character_frame_revision') == 1
    if character_frame:
        from .cast_character_frame import apply

        proposal = apply(proposal,role,durable_facts=projection['durable_facts'],
                         distillation=ledger.get('reference_character_frames',{}).get(role['id']))
    if vocal_body:
        from .cast_vocal_body import apply, selected_strategy

        proposal = apply(proposal,role,ledger.get('reference_vocal_bodies',{}).get(role['id']),
                         durable_facts=projection['durable_facts'], strategy=selected_strategy(ledger))
    return proposal
