"""Compile a role-local biography into a reusable performance direction."""
from collections import Counter, defaultdict
from itertools import pairwise
import json
import re

from .cast_claims import enumeration
from .core import Error, key
from .local_text import ContextLimit


REVISION = 1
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
    'Preserve a stated baseline pitch, speech history, region and enduring vocal patterns. Where the '
    'dossier establishes a national or cultural identity, select a coherent corresponding accent and '
    'strength. More specific learned speech or upbringing refines that default. Cite the role’s own '
    'durable facts when using them for accent. Use editorial when choosing an accent for missing '
    'history. Context about a relationship or action can guide acting and contains no new facts about '
    'the character’s speech history. Follow the character’s described presentation and use their '
    'temperament to choose distinct pace, attack and resonance where these are open. Use a feminine '
    'placement for a woman and a masculine placement for a man unless their voice or stated '
    'presentation calls for another choice. Describe one audible gesture and the character’s '
    'lasting timbre, presence or habitual speech. Use character_sound to add defining vocal '
    'qualities outside the acoustic fields. A nonhuman body or a strong archetype must stay '
    'audible when a specific pitch or pace is set. Use an audible phrasing gesture unless the '
    'biography specifically establishes a recurring vocal sound. Keep ordinary speech connected '
    'and natural over sustained listening. '
    'Use specific physical sound and timing, including theatrical or fantastical qualities where '
    'suited. Give a short accent name or pronunciation phrase. Write one short complete sentence '
    'each for character_sound and signature. Use at most 17 words for accent and 26 words each '
    'for character_sound and signature. Choose the accent source in accent_cue. Exclude citations, '
    'temporary events, visual gestures and dialogue from the directions.'
)
SENTENCE = re.compile(r'[^.!?\n<>\[\]{}]+[.!?]')
CUE_TEXT = re.compile(r'[^.!?\n<>\[\]{}]+\.?')
MODEL_CITATION = re.compile(r'\b(?:f\d+|dossier|schema)\b',re.I)
LANGUAGE = re.compile(r'\b(?:accent|dialect|first language|mother tongue|native language|pronunciation|learn\w*)\b',re.I)


def pronunciation_facts(durable):
    return {identifier for identifier,row in durable.items()
            if row['facet']=='social_formation' or LANGUAGE.search(row['statement'])}


def project(role, biography):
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
    result = {'revision':REVISION,'role':role['id'],'character':role['label'],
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
        value = reply[field]
        form = CUE_TEXT if field=='accent' else SENTENCE
        if (not isinstance(value,str) or not 1<=len(value.split())<=limit
                or not form.fullmatch(value) or len(value.encode())>218 or MODEL_CITATION.search(value)):
            raise Error('local_text_reply',f'A casting reply did not finish a clean direction for {field}.')
    return reply


def request(runtime, projection, *, compact=False, original=None, avoid=None):
    durable = projection['durable_facts']
    # Symbolic citations keep the evidence usable at smaller context sizes.
    slots = {f'f{index+1}': identifier for index,identifier in enumerate(durable)}
    if compact:
        slots = dict(list(slots.items())[:8])
    accent_slots = [slot for slot,identifier in slots.items() if identifier in pronunciation_facts(durable)]
    cues = ['editorial']
    if projection['edition_direction']:
        cues.append('edition_direction')
    cues.extend(f'{authority}:{slot}' for authority in ACCENT_AUTHORITY[1:-1] for slot in accent_slots)
    fields = {name:enumeration(values) for name,values in OPTIONS.items()}
    if original:
        for name in OPTIONS:
            values = ([original[name]] if name not in avoid else
                      [value for value in OPTIONS[name] if value!=avoid[name]])
            fields[name] = enumeration(values)
    accent = {'type':'string'} if accent_slots or projection['edition_direction'] else enumeration([EDITORIAL_ACCENT])
    fields.update(accent=accent,accent_cue=enumeration(cues),character_sound={'type':'string'},
                  signature={'type':'string'})
    schema = {'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}
    state = {'character':projection['character'],'edition_direction':projection['edition_direction'],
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
            messages[0]['content'] += (' Use only the declared accent cue values. Keep the pronunciation '
                                       'phrase short and write the two sound directions as short sentences.')
        try:
            reply,observed = runtime.decide(messages,schema,352)
            if (reply.keys()!=fields.keys() or
                    any(reply[name] not in field['enum'] for name,field in fields.items() if 'enum' in field)):
                raise Error('local_text_reply','A casting reply changed a fixed acoustic property.')
            authority,_,slot = reply.pop('accent_cue').partition(':')
            reply['accent_authority'] = authority
            reply['accent_claims'] = [slots[slot]] if slot else []
            if authority=='editorial':
                reply['accent'] = EDITORIAL_ACCENT
            return validate(reply,projection),observed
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
        if ledger['profiles'].get(identifier,{}).get('input_sha256')==binding:
            continue
        row = {'input_sha256':binding}
        try:
            try:
                row['design'],row['observation'] = request(acquire(),projection)
            except ContextLimit:
                row['design'],row['observation'] = request(acquire(),projection,compact=True)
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
    if ledger.get('revision')!=REVISION or role['id'] not in ledger['profiles']:
        return None
    projection,scene = project(role,biography)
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
