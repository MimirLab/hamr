"""Derive an actor's durable vocal body from source-backed descriptions."""
import re

from .cast_voice_routes import CREATURE_ALIASES, CREATURE_SPELLINGS, creature_key
from .core import Error


# These are casting choices. The dossier establishes the body, while the
# director chooses an audible realization for properties the book leaves open.
PROFILES = {
    'orc': {'resonance':'chest-centered','texture':'dense rough edge'},
    'giant-demon': {'resonance':'hollow and deep','texture':'unearthly hollow ring'},
    'minotaur': {'resonance':'chest-centered','texture':'warm fine grain','articulation':'deliberate vowel shaping'},
    'lich': {'resonance':'hollow and deep','texture':'dry fine edge','articulation':'precisely placed consonants'},
    'siren': {'texture':'bright ringing edge','gesture':'connected sweep'},
    'dragon': {'resonance':'hollow and deep','texture':'bright ringing edge'},
    'banshee': {'texture':'unearthly hollow ring','gesture':'give emphasis a rolling contour'},
    'oni': {'resonance':'chest-centered','articulation':'deliberate vowel shaping'},
    'vampire': {'articulation':'precisely placed consonants','gesture':'measured emphasis'},
    'golem': {'resonance':'dry and textured','articulation':'deliberate vowel shaping'},
    'sand-fairy': {'texture':'weathered grain','gesture':'compact turns'},
}
BODY_ALIASES = {'gigantic-demon':'giant-demon'}
BODY = r'(?:'+'|'.join(name.replace('-',r'[-\u2011 ]') for name in (*PROFILES,*BODY_ALIASES))+r')'
CREATURE_VOICE_FIT = 18
CREATURE_BODY = r'(?:'+'|'.join(re.escape(name).replace(r'\-',r'[-\u2011 ]') for name in
    sorted(PROFILES.keys() | BODY_ALIASES.keys() | CREATURE_ALIASES.keys(), key=lambda name:(-len(name),name)))+r')'
BODY_ADJECTIVES = (
    r'(?:(?:old|older|young|ancient|enormous|large|small|tall|stocky|burly|slender|'
    r'weathered|scarred|fearsome|gentle|quiet|grizzled)(?:,\s*|\s+)){0,4}'
)
FORM_END = r')\b(?=\s*(?:[.!?;,]|$|and\b|from\b))'

def form_patterns(body):
    description = re.compile(rf'\s+(?:is|was)\s+(?P<description>an?\s+{BODY_ADJECTIVES}(?P<body>{body})'
                             +FORM_END,re.I)
    series = re.compile(rf'\s+(?:is|was|had always been|has always been)\s+(?P<description>'
        rf'(?:an?\s+{BODY_ADJECTIVES}(?P<body>{body})|(?:an?\s+)?(?P<human>human)(?:\s+being)?)'
        r'(?:\s+all along)?'+FORM_END,re.I)
    return description,series,re.compile(rf'\b(?:{body}|human)\b',re.I)


DESCRIPTION,SERIES_FORM,FORM_WORD = form_patterns(BODY)
CREATURE_DESCRIPTION,CREATURE_SERIES_FORM,CREATURE_FORM_WORD = form_patterns(CREATURE_BODY)
LIMITED_BODY = re.compile(
    r"\b(?:only (?:a|an)|once (?:a|an)|in (?:the|a|that|his|her|their) "
    r"(?:play|disguise|dream|vision|portrait|story|costume)|as a child|"
    r"wasn't|was not|never|used to|until|pretend\w*|or so (?:I|we|he|she|they) thought|"
    r"turned (?:back )?into|transformed|no longer)\b",re.I)
OBSERVATION_ID = re.compile(r'[a-f0-9]{64}')


def series_forms(config):
    forms = config.get('series_embodiment',{})
    if not isinstance(forms,dict) or (forms and not config.get('source_sha256')):
        raise Error('series_embodiment_policy','Use a source-bound cast file from hamr series cast-file.')
    for role, form in forms.items():
        if (not isinstance(role,str) or not role or role=='narrator' or not isinstance(form,dict)
                or form.keys()!={'link','observation','form'} or not all(isinstance(item,str) for item in form.values())
                or body_name(form['form'],CREATURE_VOICE_FIT,creature_frames=True)!=form['form']
                or not all(OBSERVATION_ID.fullmatch(form[name]) for name in ('link','observation'))):
            raise Error('series_embodiment_policy','A selected form observation is invalid.')
    return forms


def body_name(value, source_voice_fit, *, creature_frames=False):
    if not isinstance(value,str):
        return None
    name = value.casefold().replace(' ','-').replace('\u2011','-')
    if creature_frames and (creature:=creature_key(value)) in CREATURE_ALIASES:
        return CREATURE_SPELLINGS.get(creature,BODY_ALIASES.get(creature,creature))
    name = BODY_ALIASES.get(name,name)
    return name if name in PROFILES and (name!='sand-fairy' or source_voice_fit>=13) else None


def actor_body(role, claims, source_voice_fit=0, *, creature_frames=False):
    """Use unambiguous, sustained body evidence belonging to this role."""
    names = [re.escape(name) for name in dict.fromkeys((role['label'],*role.get('aliases',()))) if name]
    subject = re.compile(r'\s*(?:'+'|'.join(names)+r')\b',re.I) if names else None
    description = CREATURE_DESCRIPTION if creature_frames else DESCRIPTION
    found = {}
    for identifier,row in claims.items():
        if (row['facet']!='embodiment' or row['basis']!='narrator_assertion'
                or row['stance']!='asserted'):
            continue
        text = row['statement']
        body = body_name(row.get('source_observation',{}).get('body'),source_voice_fit,creature_frames=creature_frames)
        if body is None and subject and (named:=subject.match(text)):
            if (match:=description.match(text,named.end())) and not LIMITED_BODY.search(text,match.end()):
                body = body_name(match['body'],source_voice_fit,creature_frames=creature_frames)
        if body:
            found.setdefault(body,[]).append(identifier)
    if len(found)==1:
        name,sources = next(iter(found.items()))
        return {'name':name,'sources':sources}
