"""Find candidate aliases from the narrator's account of how names are used."""

from collections import defaultdict
from itertools import pairwise
import re

from .character_review import PRINTED_PERSON, TEMPORARY_GLOSS, question, witness
from .dialogue_context import protected_ownership
from .dialogue_identity import PERSON_TOKEN, TITLES, normalize_name, person_name
from .dialogue_titles import interaction
from .dialogue_visits import narrative


SIGNATURE = re.compile(rf"\s*(?P<name>{PERSON_TOKEN}(?:[^\S\n]+{PERSON_TOKEN}){{1,2}})\.?\s*")
CORRESPONDENCE = r"(?:letter|note|message|telegram)"
LETTER = re.compile(rf"\s*(?P<possessive>Her|His) {CORRESPONDENCE}\b"
                    r"[^.!?;]{0,130}\b(?:lay|rested|was lying|had been left)\b")
OTHER_NOTE = re.compile(rf"\b(?:his|her|their) (?:mother|father|sister|brother|son|daughter|friend|"
                        rf"secretary|colleague|companion)[’']s {CORRESPONDENCE}\b",re.I)
DEPARTURE = re.compile(r"\s*(?P<subject>She|He)\s+[^.!?;]{0,90}?"
                       r"\b(?:left|departed|went away|went out)\b")
TITLED_SUBJECT = re.compile(rf"\s*(?P<name>(?:Mr|Mrs|Ms|Miss|Dr)\.?[^\S\n]+{PERSON_TOKEN})\s")
FAMILIAR_NAMES = re.compile(
    rf"\b(?P<left>she|he|{PRINTED_PERSON})\s+and\s+(?P<right>{PRINTED_PERSON})"
    rf"\s+(?:had\s+)?become\s+(?P<first>{PERSON_TOKEN})\s+and\s+(?P<second>{PERSON_TOKEN})"
    r"\s+to each other\b")
THINKER = re.compile(rf"(?<![\w'’-])(?P<name>{PRINTED_PERSON})\s+(?:thought|wondered|reflected)\b"
                     r"(?!\s+(?:of|about|that)\b)")
NAMED_PARTICIPANT = re.compile(PRINTED_PERSON)
QUESTIONED = re.compile(r"\b(?:if|whether|perhaps|maybe|supposed|pretended|seemed)\b", re.I)
ELAPSED_SECOND = re.compile(r"(?:^|[.!?;]|\n\n)\s*(?:then\s+)?(?:in|for|within)\s+"
                            r"(?:(?:just|about|half|under|over)\s+)?a\s+$", re.I)


def letter_pair(rows, given_form, bound):
    """Use a signed letter only when narration follows its writer leaving."""
    titled, departure, signature, note = rows
    name = SIGNATURE.fullmatch(signature)
    letter = LETTER.match(note)
    visitor = DEPARTURE.match(departure)
    role = TITLED_SUBJECT.match(titled)
    if not (name and letter and visitor and role):
        return None
    if {'She':'Her','He':'His'}[visitor['subject']]!=letter['possessive']:
        return None
    first,last = name['name'].split()[0],name['name'].split()[-1]
    if last.casefold()!=role['name'].split()[-1].casefold() or not person_name(name['name']):
        return None
    # If the signed name is already a participant in the arrival or exit,
    # the titled visitor can be handling someone else's correspondence.
    other_writer = r"(?<![\w'’-])"+re.escape(first)+r"(?![\w-])"
    transition = titled[role.end():]+'\n'+departure
    if re.search(other_writer,transition) or OTHER_NOTE.search(transition):
        return None
    return (bound(name['name']) or given_form(first),bound(role['name']))


def familiar_pairs(prose, given_form, bound):
    """Read a narrated change in reciprocal address as a pair of identity questions."""
    for match in FAMILIAR_NAMES.finditer(prose):
        before = prose[:match.start()]
        clause = re.split(r"[.!?;]",before)[-1]
        if QUESTIONED.search(clause) or TEMPORARY_GLOSS.search(clause):
            continue
        left = bound(match['left'])
        if match['left'] in ('she','he'):
            thinkers = [(row,role) for row in THINKER.finditer(before) if (role:=bound(row['name']))]
            if thinkers:
                anchor,actor = thinkers[-1]
                active = {role for _,role in thinkers}
                active.update(role for name in NAMED_PARTICIPANT.finditer(before,anchor.end())
                              if (role:=bound(name[0])))
                if len(active)==1:
                    left = actor
        right = bound(match['right'])
        first,second = (given_form(match[field]) for field in ('first','second'))
        if (not left or not right or left==right or left==second or right==first
                or match['first'].casefold()==match['second'].casefold()):
            continue
        if first:
            yield (first,left)
        if second:
            yield (second,right)


def title_reused(pattern, text, *, distinguish_elapsed):
    for match in pattern.finditer(text):
        if (distinguish_elapsed and match['qualifier'].casefold()=='second'
                and ELAPSED_SECOND.search(text[max(0,match.start()-80):match.start()])):
            continue
        return True
    return False


def narrated_name_links(scenes, reports, bindings, roles, fixed, block_order, *, distinct=None,
                        distinguish_elapsed=False):
    forms = defaultdict(set)
    given = defaultdict(set)
    for form,scope in bindings:
        if scope is not None or not person_name(roles[bindings[form,scope]]['label']):
            continue
        normalized = normalize_name(form)
        forms[normalized].add(form)
        words = normalized.split()
        # A title followed by a single given name and a bare given name can
        # stand in the reciprocal naming statement. Letter checks use an
        # independently printed full name and surname.
        if len(words)==1 or len(words)==2 and words[0] in ('lady','sir','lord'):
            given[words[-1]].add(form)

    def unique(options):
        return next(iter(options)) if len(options)==1 else None

    def bound(label):
        return unique(forms.get(normalize_name(label),()))

    def given_form(label):
        return unique(given.get(normalize_name(label),()))

    candidates = {}
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        prose = narrative(text,quotes,0,len(text))

        def add(pair, context, kind):
            a,b = pair
            if not a or not b:
                return
            actor,alternate = bindings[a,None],bindings[b,None]
            if actor==alternate or actor in fixed and alternate in fixed or distinct and distinct(actor,alternate):
                return
            parts = [witness(locations,offsets,text,lo,hi) for _,lo,hi in context]
            if all(part and not protected_ownership(block,part)
                   for part,(block,_,_) in zip(parts,context,strict=True)):
                candidates.setdefault(frozenset(pair),question('alias',
                    [roles[actor]['label'],roles[alternate]['label']],parts,
                    [text[lo:hi] for _,lo,hi in context],names=[a,b],narrated_name_use=kind))

        for block,lo,hi in locations:
            for pair in familiar_pairs(prose[lo:hi],given_form,bound):
                add(pair,[(block,lo,hi)],'familiar_address')
        for index in range(len(locations)-3):
            context = locations[index:index+4]
            if any(block_order[a.id]+1!=block_order[b.id] for (a,_,_),(b,_,_) in pairwise(context)):
                continue
            if pair:=letter_pair([prose[lo:hi] for _,lo,hi in context],given_form,bound):
                add(pair,context,'signed_writer')

    label_counts = defaultdict(int)
    for pair in candidates:
        for form in pair:
            label_counts[form] += 1
    if not candidates:
        return {},[]
    replacements = {}
    for pair,row in candidates.items():
        titles = [r"\s+".join(map(re.escape,form.split())) for form in row['names']
                  if normalize_name(form).split()[0] in TITLES]
        if titles:
            replacements[pair] = re.compile(r"\b(?P<qualifier>another|new|former|first|second|next)\s+(?:"
                                             +"|".join(titles)+r")(?![\w'’-])",re.I)
    conflict = set()
    for _,text,quotes,_ in scenes:
        by_label = defaultdict(list)
        for quote in quotes:
            if report:=reports.get(quote['fragment']['id']):
                by_label[report['actor'].casefold()].append(report)
        for pair,row in candidates.items():
            if pair not in conflict and (interaction(text,*row['names'],by_label)
                    or pair in replacements and title_reused(replacements[pair],text,
                                                            distinguish_elapsed=distinguish_elapsed)):
                conflict.add(pair)
    supported = [row for pair,row in candidates.items()
                 if pair not in conflict and all(label_counts[form]==1 for form in pair)]
    links = {tuple(row['names']):(row['evidence'],'narrated_familiar_name')
             for row in supported if row['narrated_name_use']=='familiar_address'}
    return links,[row for row in supported if row['narrated_name_use']=='signed_writer']
