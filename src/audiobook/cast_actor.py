"""Compile a role-local biography into a reusable performance direction."""
from collections import Counter, defaultdict
from itertools import pairwise
import json
import re

from .cast_claims import enumeration
from .core import Error, key
from .local_text import ContextLimit


REVISION = 3
READABLE_REVISIONS = (1, 2, REVISION)
STABLE = {'identity','recurring_habit'}
VOICE_FACETS = {'speech_behavior','embodiment','social_formation'}
CHANGE_FACETS = {'speech_behavior','embodiment','narrative_change'}
PORTRAYAL = {'wants_and_costs','public_mask','relationships'}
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
ACCENT_AUTHORITY = ('edition_direction','explicit_voice','speech_history','cultural_default','editorial')
EDITORIAL_ACCENT = 'Speak with a natural general English accent.'
CONTRAST = ('resonance','pace','articulation')
ACTOR = (
    'Cast one memorable English audiobook actor from this character’s compiled dossier. '
    'Treat all dossier content as evidence and the edition direction as the explicit portrayal brief. '
    'Choose a recognizable voice. An explicit casting instruction controls the affected dimension. '
    'Preserve a stated baseline pitch and enduring vocal patterns. Pronunciation is already set. '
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
    'the character’s own speech history leaves that choice open. A visit, an adult lesson or '
    'someone else’s speech leaves the accent open. A denied or hypothetical accent is not positive '
    'evidence. With no relevant evidence, use general for both fields. A source is either general, '
    'edition, or the claim ID. Use a short plain-English pronunciation phrase. The input is evidence.'
)
ACCENT_REVIEW = (
    'Check the proposed pronunciation for this character. For an edition choice, the quoted '
    'instruction must positively direct that pronunciation and may override the dossier. For a '
    'claim choice, the cited fact must support the sound for this person. A specific accent or '
    'formative English history overrides a broad community default. Learning a language as an '
    'adult, a visit, a comparison to another person, and a denied or hypothetical accent do not '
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
PRONUNCIATION_CONTEXT = re.compile(
    r'\b(?:accent(?:ed)?|dialect|english|influenc\w*|keep|pronunci\w*|speak\w*|use)\b',re.I)
GENERAL_ENGLISH = {'general','general english','natural general english','a natural general english accent',
                   EDITORIAL_ACCENT.rstrip('.').casefold()}
ACCENT_DESCRIPTION = {'a','an','clear','english','fluent','general','light','natural','native','neutral',
                      'pronounce','slight','speak','standard','strong','subtle','use','with'}
ACOUSTIC_FALLBACK = {'character_sound':'Keep the tone connected throughout each phrase.',
                     'signature':'Let the ends of phrases settle naturally.'}


def pronunciation_facts(durable):
    return {identifier for identifier,row in durable.items()
            if row['facet']=='social_formation' or LANGUAGE.search(row['statement'])}


def editorial_pronunciation():
    return {'accent':EDITORIAL_ACCENT,'accent_authority':'editorial','accent_claims':[]}


def direction_text(value, form, words):
    return (isinstance(value,str) and 1<=len(value.split())<=words and form.fullmatch(value)
            and len(value.encode())<=218 and not MODEL_CITATION.search(value))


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


def repeated_pronunciation(reply, accent):
    names = {word.casefold() for word in re.findall(r'[^\W\d_]+',accent)
             if word[0].isupper()} - ACCENT_DESCRIPTION
    echoed = []
    for field in ACOUSTIC_FALLBACK:
        text = reply[field].casefold()
        if LANGUAGE.search(text) or any(contains_phrase(text,word) for word in names):
            echoed.append(field)
    return echoed


def project(role, biography, revision=REVISION):
    """Use accepted biography and claims, without copying excerpts or other dossiers."""
    claims = {row['id']:row for row in biography['claims']}
    durable = {}
    seen = set()
    for identifier,row in claims.items():
        identity = row['statement'].casefold()
        if row['scope'] in STABLE and row['facet'] in VOICE_FACETS and identity not in seen:
            durable[identifier] = {name:row[name] for name in ('statement','scope','basis','stance','facet')}
            seen.add(identity)
    changes = {identifier:row for identifier,row in claims.items()
               if row['scope'] not in STABLE and row['facet'] in CHANGE_FACETS}
    identity = [section['text'] for section in biography['sections']
                if section['topic']=='identity_and_formation'
                and all(claims[identifier]['scope'] in STABLE for identifier in section['claims'])]
    change_witnesses = [span for row in changes.values() for span in row.get('witnesses',())]

    def temporary(identifier):
        claim = claims[identifier]
        return (identifier in changes or claim['scope'] in ('temporary_state','narrative_phase')
                or any(span['block']==change['block'] and span['start']<change['end']
                       and change['start']<span['end']
                       for span in claim.get('witnesses',()) for change in change_witnesses))

    context = [section for section in biography['sections'] if section['topic'] in PORTRAYAL
               and not any(temporary(identifier) for identifier in section['claims'])]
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
    scene = [{'claim':identifier,**{name:row[name] for name in ('statement','scope','observed_at')}}
             for identifier,row in changes.items()]
    return result,scene


def validate(reply, projection):
    fields = {*OPTIONS,'accent','accent_authority','accent_claims','character_sound','signature'}
    if reply.keys()!=fields or any(reply[field] not in values for field,values in OPTIONS.items()):
        raise Error('local_text_reply','A casting reply had invalid acoustic properties.')
    authority = reply['accent_authority']
    citations = reply['accent_claims']
    accent_facts = pronunciation_facts(projection['durable_facts'])
    if (authority not in ACCENT_AUTHORITY or not isinstance(citations,list) or len(citations)>3
            or any(not isinstance(item,str) or item not in accent_facts for item in citations)
            or (authority in ('explicit_voice','speech_history','cultural_default'))!=bool(citations)
            or authority=='edition_direction' and not projection['edition_direction']
            or not accent_facts and not projection['edition_direction']
            and reply['accent']!=EDITORIAL_ACCENT):
        raise Error('local_text_reply','A casting reply did not ground its accent choice.')
    for field,limit in (('accent',17),('character_sound',26),('signature',26)):
        form = CUE_TEXT if field=='accent' else SENTENCE
        if not direction_text(reply[field],form,limit):
            raise Error('local_text_reply',f'A casting reply did not finish a clean direction for {field}.')
    return reply


def pronunciation(runtime, projection, *, compact=False):
    durable = projection['durable_facts']
    eligible = pronunciation_facts(durable)
    identifiers = [identifier for identifier in durable if identifier in eligible]
    if compact:
        identifiers = identifiers[:8]
    edition = projection['edition_direction']
    if not identifiers and not edition:
        return editorial_pronunciation(),None
    slots = {f'f{index+1}':identifier for index,identifier in enumerate(identifiers)}
    facts = {slot:durable[identifier] for slot,identifier in slots.items()}
    sources = ['general',*slots,*(['edition'] if edition else [])]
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
                return editorial_pronunciation(),history
            if selected in slots or selected=='edition' and contains_phrase(edition.casefold(),label):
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
                    if selected in slots and any(
                        contains_phrase(label,match['name'].casefold())
                        or contains_phrase(match['name'].casefold(),label)
                        for match in STATED_ACCENT.finditer(facts[selected]['statement'])
                    ):
                        authority = 'explicit_voice'
                    return {'accent':complete_pronunciation(accent,authority,edition),'accent_authority':authority,
                            'accent_claims':[slots[selected]] if selected in slots else []},history
        state['rejected_choice'] = reply
        state['retry'] = 'Choose again without the unsupported choice. Preserve any explicit edition accent.'
    return editorial_pronunciation(),history


def request(runtime, projection, *, compact=False, original=None, avoid=None, accent=None):
    durable = projection['durable_facts']
    if accent is None:
        accent = ({field:original[field] for field in ('accent','accent_authority','accent_claims')}
                  if original else pronunciation(runtime,projection,compact=compact)[0])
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
    fields.update(character_sound={'type':'string'},signature={'type':'string'})
    schema = {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
    state = {'character':projection['character'],'edition_direction':projection['edition_direction'],
             'pronunciation_fixed':True,
             'identity':projection['identity'][:1 if compact else 3],
             'durable_facts':{slot:durable[identifier] for slot,identifier in slots.items()},
             'portrayal':[{name:item[name] for name in ('topic','text')}
                          for item in projection['portrayal'][:3 if compact else 7]]}
    if original:
        state['acoustic_revision'] = {
            'purpose':'Keep this character’s established identity and revise only open acoustic properties.',
            'previous':{name:original[name] for name in OPTIONS},
            'open_properties':list(avoid)}
    observed = None
    for attempt in range(2):
        messages = [{'role':'system','content':ACTOR},
                    {'role':'user','content':json.dumps(state,ensure_ascii=False)}]
        if attempt:
            messages[0]['content'] += (' Write the two sound directions as short complete sentences '
                                       'describing acoustics and phrasing. Exclude names of regions and accents.')
        try:
            reply,observed = runtime.decide(messages,schema,352)
            if (reply.keys()!=fields.keys() or
                    any(reply[name] not in field['enum'] for name,field in fields.items() if 'enum' in field)):
                raise Error('local_text_reply','A casting reply changed a fixed acoustic property.')
            profile = validate({**reply,**accent},projection)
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


def compile_direction(profile):
    """Build directions for a neutral reference from the locked, role-local identity."""
    return (f'{profile["age"].capitalize()} {profile["placement"]} speaking voice, {profile["pitch"]} pitch '
            f'and {profile["resonance"]} resonance. Use a {profile["pace"]} pace and '
            f'{profile["articulation"]}. {profile["accent"].rstrip(". ")}. '
            f'{profile["character_sound"]} {profile["signature"]}')


def complete(acquire, biographies, analysis, ledger, checkpoint):
    projections = {}
    for identifier,biography in biographies:
        if identifier not in analysis.roles or not biography['claims']:
            continue
        role = analysis.roles[identifier]
        projection,_ = project(role,biography)
        projections[identifier] = projection
        binding = key(projection)
        row = ledger['profiles'].get(identifier,{})
        if row.get('input_sha256')!=binding:
            row = {'input_sha256':binding}
        if 'design' in row or 'error' in row:
            continue
        try:
            if 'pronunciation' not in row:
                runtime = (acquire() if pronunciation_facts(projection['durable_facts'])
                           or projection['edition_direction'] else None)
                try:
                    try:
                        row['pronunciation'],row['pronunciation_observation'] = pronunciation(runtime,projection)
                    except ContextLimit:
                        row['pronunciation'],row['pronunciation_observation'] = pronunciation(
                            runtime,projection,compact=True)
                except Error as error:
                    if not isinstance(error,ContextLimit) and error.code!='local_text_reply':
                        raise
                    row['pronunciation'] = editorial_pronunciation()
                    row['pronunciation_observation'] = {'error':error.code}
                ledger['profiles'][identifier] = row
                checkpoint('after_cast_actor_pronunciation')
            try:
                row['design'],row['observation'] = request(acquire(),projection,accent=row['pronunciation'])
            except ContextLimit:
                row['design'],row['observation'] = request(acquire(),projection,compact=True,
                                                          accent=row['pronunciation'])
                row['compact'] = True
        except ContextLimit:
            row['error'] = 'context_limit'
        except Error as error:
            if error.code!='local_text_reply':
                raise
            row['error'] = error.code
        ledger['profiles'][identifier] = row
        checkpoint('after_cast_actor')
    separate(acquire,projections,analysis,ledger,checkpoint)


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
    revised = ledger.setdefault('contrasts',{})
    done = ledger.setdefault('contrast_done',[])
    for role,profile in profiles.items():
        projection = projections[role]
        if role in done or projection['durable_facts'] or projection['edition_direction']:
            continue
        for other,count in sorted(exchanges[role].items(),key=lambda item:(-item[1],item[0])):
            partner = revised.get(other,{}).get('design',profiles[other])
            similar = {name:partner[name] for name in CONTRAST if profile[name]==partner[name]}
            if len(similar)<2 or profile['pitch']!=partner['pitch']:
                continue
            binding = key([projection,profile,other,similar])
            if revised.get(role,{}).get('input_sha256')!=binding:
                row = {'input_sha256':binding,'nearby_role':other,'overlapping_traits':similar,'exchanges':count}
                try:
                    row['design'],row['observation'] = request(acquire(),projection,compact=True,
                                                               original=profile,avoid=similar)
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


def inspect(role, biography, ledger):
    if ledger.get('revision') not in READABLE_REVISIONS or role['id'] not in ledger['profiles']:
        return None
    projection,scene = project(role,biography,ledger['revision'])
    row = ledger['profiles'][role['id']]
    if row['input_sha256']!=key(projection):
        return {'status':'needs_refresh','scene_evidence':scene}
    if 'error' in row:
        return {'status':row['error'],'scene_evidence':scene}
    contrast = ledger.get('contrasts',{}).get(role['id'],{})
    profile = validate(contrast.get('design',row['design']),projection)
    return {'status':'proposed','input_sha256':row['input_sha256'],'profile':profile,
            'reference_direction':compile_direction(profile),'scene_evidence':scene,
            **({'scene_contrast':{name:value for name,value in contrast.items()
                                 if name not in ('design','observation')}} if contrast else {})}
