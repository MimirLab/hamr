"""Derive an actor's durable vocal body from source-backed descriptions."""
import re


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
DESCRIPTION = re.compile(
    r'\s+(?:is|was)\s+(?P<description>an?\s+'
    r'(?:(?:old|older|young|ancient|enormous|large|small|tall|stocky|burly|slender|'
    r'weathered|scarred|fearsome|gentle|quiet|grizzled)(?:,\s*|\s+)){0,4}'
    rf'(?P<body>{BODY}))\b(?=\s*(?:[.!?;,]|$|and\b|from\b))',re.I)
LIMITED_BODY = re.compile(
    r"\b(?:only (?:a|an)|once (?:a|an)|in (?:the|a|that|his|her|their) "
    r"(?:play|disguise|dream|vision|portrait|story|costume)|as a child|"
    r"wasn't|was not|never|used to|until|pretend\w*|or so (?:I|we|he|she|they) thought|"
    r"turned (?:back )?into|transformed|no longer)\b",re.I)


def body_name(value, source_voice_fit):
    name = value.casefold().replace(' ','-').replace('\u2011','-') if isinstance(value,str) else None
    name = BODY_ALIASES.get(name,name)
    return name if name in PROFILES and (name!='sand-fairy' or source_voice_fit>=13) else None


def actor_body(role, claims, source_voice_fit=0):
    """Use unambiguous, sustained body evidence belonging to this role."""
    names = [re.escape(name) for name in dict.fromkeys((role['label'],*role.get('aliases',()))) if name]
    subject = re.compile(r'\s*(?:'+'|'.join(names)+r')\b',re.I) if names else None
    found = {}
    for identifier,row in claims.items():
        if (row['facet']!='embodiment' or row['basis']!='narrator_assertion'
                or row['stance']!='asserted'):
            continue
        text = row['statement']
        body = body_name(row.get('source_observation',{}).get('body'),source_voice_fit)
        if body is None and subject and (named:=subject.match(text)):
            if (match:=DESCRIPTION.match(text,named.end())) and not LIMITED_BODY.search(text,match.end()):
                body = body_name(match['body'],source_voice_fit)
        if body:
            found.setdefault(body,[]).append(identifier)
    if len(found)==1:
        name,sources = next(iter(found.items()))
        return {'name':name,'sources':sources}
