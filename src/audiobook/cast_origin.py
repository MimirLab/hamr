"""Keep a specific place claim with the character whose origin is described."""
import re

from .boundaries import sentence_spans
from .cast_evidence import DIRECT


RELATION = re.compile(
    r"\b(?:(?P<birth>(?:(?:was|were|been)\s+)?born(?:\s+and\s+raised)?\s+(?:in|on|near|outside)|"
    r"birthplace\s+(?:is|was|being)(?:\s+(?:in|on))?)"
    r"|(?P<upbringing>(?:(?:was|were|been)\s+)?(?:raised|brought up|grew up)\s+(?:in|on|near|outside))"
    r"|(?P<origin>(?:(?:am|are|is|was|were|['’][ms]|['’]re)\s+(?:originally\s+)?|"
    r"(?:originally|hail(?:s|ed)?|come|came|comes)\s+)from)"
    r"|(?P<home>(?:homeland|hometown|(?:origin|home|native)\s+"
    r"(?:planet|world|country|city|town|region|place))\s+(?:is|was|being)(?:\s+(?:in|on))?))\s+",re.I)
PLACE_LEAD = re.compile(
    r"(?:(?:up|down|back)\s+(?:in|on)\s+)?(?:(?:a|an|the)\s+)?"
    r"(?:(?:city|town|province|state|village|planet|world|farm)\s+(?:of|in|on|near)\s+)?",re.I)
RANKED_PLACE = re.compile(r'(?P<rank>[a-z])[-– ]rank(?:ed)?\b',re.I)
WORD = re.compile(r"[^\W\d_]\w*(?:[’'\-]\w+)*")
NAME_PARTICLES = {'de','del','of','the','van','von'}
PRONOUN = re.compile(r'\b(?:I|we|he|she|they|my|our|his|her|their)\s*$',re.I)
FIRST_PERSON = {'i','we','my','our'}
NEGATION = re.compile(r'\b(?:not|never|neither|if|suppose|pretend)\b',re.I)
ARRIVAL = re.compile(r'\b(?:came|come|comes) from\b',re.I)
TRIP_TIME = re.compile(r'\b(?:this morning|today|yesterday|last night|just now|on this trip)\b',re.I)
JOIN = re.compile(r'\s*(?:,\s*)?(?:and|then|but)\s*$',re.I)


def specific_place(text, start):
    start = PLACE_LEAD.match(text,start).end()
    if rank:=RANKED_PLACE.match(text,start):
        return rank['rank'].casefold()+'-ranked',rank.end()
    first = WORD.match(text,start)
    if not first or not first[0][0].isupper():
        return None
    end = first.end()
    for word in WORD.finditer(text,end):
        if not text[end:word.start()].isspace():
            break
        if word[0] in NAME_PARTICLES:
            next_start = word.end()+len(text[word.end():])-len(text[word.end():].lstrip())
            following = WORD.match(text,next_start)
            if not following or not following[0][0].isupper():
                break
        elif not word[0][0].isupper():
            break
        end = word.end()
    return ' '.join(text[start:end].casefold().split()),end


def clauses(text, names):
    """Yield exact, local subjects and places. A bare travel preposition supplies no origin."""
    inherited = None
    for match in RELATION.finditer(text):
        place = specific_place(text,match.end())
        if not place:
            continue
        value,end = place
        prefix = text[:match.start()]
        subject = next((actor for name,actor in names if re.search(
            r"(?<!\w)"+re.escape(name)+r"(?:['’]s)?\s*$",prefix,re.I)),None)
        if subject is None and (pronoun:=PRONOUN.search(prefix)):
            subject = pronoun[0].strip().casefold()
        if subject is None and inherited and JOIN.fullmatch(text[inherited[1]:match.start()]):
            subject = inherited[0]
        if subject is None:
            inherited = None
            continue
        kind = match.lastgroup
        modes = {'birth','upbringing'} if kind=='birth' and re.search(r'\band\s+raised\b',match[0],re.I) else {kind}
        inherited = subject,end
        yield subject,value,modes,match.start(),end,match[0]


def claimed_origins(claim, labels):
    target = claim['role']
    names = [(labels[target],target)] if target in labels else []
    for sentence in sentence_spans(claim['statement']):
        for subject,place,modes,_,_,cue in clauses(sentence['text'],names):
            if subject==target or PRONOUN.fullmatch(subject):
                if claim['scope']=='event' and ARRIVAL.search(cue):
                    continue
                yield from ((mode,place) for mode in modes)


def witnessed_origins(claim, proof, evidence, labels):
    from .cast_claims import crosses_unverified_evidence, narrated_pronoun_anchors

    role = claim['role']
    for part in proof:
        row = evidence[part['evidence']]
        start,end = part['start'],part['end']
        if crosses_unverified_evidence(row,start,end):
            continue
        source = row['source']['text']
        subjects = {}
        for mark in row['mentions']:
            name = source[mark['start']:mark['end']].casefold()
            owner = mark['role']
            subjects[name] = owner if subjects.get(name,owner)==owner else None
        names = sorted(subjects.items(),key=lambda item:-len(item[0]))
        for sentence in sentence_spans(source[start:end]):
            line = sentence['text']
            line_start = start+sentence['start']
            for subject,place,modes,cue_start,place_end,cue in clauses(line,names):
                if NEGATION.search(line[:cue_start]) or ARRIVAL.search(cue) and TRIP_TIME.search(line):
                    continue
                left,right = line_start+cue_start,line_start+place_end
                speech = [mark for mark in row['speech'] if mark['start']<right and left<mark['end']]
                if speech:
                    owners = {mark['speaker'] for mark in speech if mark['basis'] in DIRECT
                              and mark['start']<=left<right<=mark['end']}
                    if not owners or subject!=role and not (subject in FIRST_PERSON and owners=={role}):
                        continue
                elif subject!=role:
                    viewpoint = row.get('viewpoint',{}).get('speaker')
                    if subject in FIRST_PERSON:
                        if viewpoint!=role:
                            continue
                    else:
                        anchor = narrated_pronoun_anchors(row,line_start,line,labels,follow_subject=True)
                        if not anchor or anchor[0]!=role:
                            continue
                yield from ((mode,place) for mode in modes)
                yield 'origin',place
                yield 'home',place


def has_unwitnessed_origin(claim, proof, evidence, labels):
    if claim['stance'] in ('denied','hypothetical'):
        return False
    required = set(claimed_origins(claim,labels))
    return bool(required and not required.issubset(witnessed_origins(claim,proof,evidence,labels)))
