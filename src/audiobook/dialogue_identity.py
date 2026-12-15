"""Source-bound identities for naming variants and first-person reporting tags."""

from bisect import bisect_right
from collections import defaultdict
import re
import unicodedata

from .core import key


REVISION = 83
# Archived planner ranges. Identity advances once per planner revision except
# for releases that only changed readings, delivery, or other preparation.
# Explicit endpoints preserve the historical gaps and the unknown-rule fallback.
def _identity_history(first, last, identity, *, unchanged=()):
    for rule in range(first, last + 1):
        if rule != first and rule not in unchanged:
            identity += 1
        yield f'faithful-{rule}', identity


RULE_REVISIONS = dict([
    *_identity_history(40, 183, 2, unchanged=(
        42, 44, 46, 48, 51, 52, 55, 59, 60, 61, 62, 63, 82, 104, 105, 106,
        112, 119, 120, 125, 130, 131, 133, 134, 142, 143, 148, 153, 154,
        163, 164, 165, 166, 170,
    )),
    *_identity_history(206, 315, 112),
    *_identity_history(318, 329, 224),
    *_identity_history(331, 591, 236, unchanged=(
        337, 338, 345, 346, 347, 348, 349, 354, 359, 360, 362, 364, 365,
        366, 367, 368, 369, 370, 371, 372, 374, 396, 548, 558, 561, 562,
        564, 565, 566, 569, 570, 571, 572, 573, 577, 587, 591,
    )),
    *_identity_history(592, 597, 460, unchanged=(596,)),
    ('faithful-599',466),  # 465 belongs to the separate 598 history.
])


KINSHIP_PRESENTATION = {
    **dict.fromkeys(('mother','mama','mamma','mom','mum','grandmother','grandma','aunt','sister',
                     'daughter','niece','wife'),'feminine'),
    **dict.fromkeys(('father','papa','dad','grandfather','grandpa','uncle','brother',
                     'son','nephew','husband'),'masculine'),
}
KINSHIP_HEADS = '|'.join((*KINSHIP_PRESENTATION,'parent','child','cousin','sibling','spouse'))
POSSESSIVE_KINSHIP = rf"(?:['’]s|(?<=s)['’])[ \t]+(?i:{KINSHIP_HEADS})(?![\w'’-])"


def for_rules(rule_revision):
    return RULE_REVISIONS.get(rule_revision,1)


def scene_scope(role):
    return role.get('scope_scenes',role.get('scope_scene'))


def in_scene(scope, scene):
    if isinstance(scope,list):
        return scene in scope
    return scope is None or scope==scene


# The duel recognizer replays this vocabulary in older revisions.
VOCAL_TAG_VERBS_445 = r'(?:blustered|stammered)'
# Complements the shared pronoun and indefinite-reference vocabulary for bare subjects.
OTHER_DETERMINERS = re.compile(r'(?i:(?:some|any|every|no)(?:thing|body|one)|no-one|'
                               r'all|any|enough|few|fewer|least|less|little|many|more|most|much|neither|'
                               r'none|several|some|such|these|those|this|that|ours|theirs|mine|yours|hers)')
TITLES = frozenset(('mr','mrs','ms','miss','dr','prof','rev','capt','sgt','col','sir','lady'))
NON_NAMES = frozenset(('a','an','the','my','his','her','we','i','you','he','she','they',
                       'no','yes','oh','then','now','what','when','why','how'))
COURTESY_ADDRESSES = frozenset(("ma'am","maam","madam","madame","sir","miss","mister",
                               "monsieur","mademoiselle","your grace","your highness"))
CHAPTER = re.compile(r'(?i:chapter|book|part)\s+(?:\d+|[IVXLCDMivxlcdm]+|'
    r'(?i:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|'
    r'fifteen|sixteen|seventeen|eighteen|nineteen|twenty(?:[- ]\w+)?|thirty(?:[- ]\w+)?))(?!\w)')
POV_LABEL = re.compile(r'\s*(?:[·|]|[:—]\s*(?i:POV)\s*:?\s*)\s*(?P<name>\S.*?)\s*$')
NAME_WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*\.?")
FAMILY_TITLE = re.compile(r"\b(?P<title>Mr|Mrs|Ms|Miss)\.?[ \t]+"
                          r"(?P<name>[^\W\d_]+(?:[-'’][^\W\d_]+)*)\b")
SELF_NAME = re.compile(r'(?<!\w)[Mm]y name (?:is|was)\s+(?P<name>[^.!?;:\n]+?)(?=[.!?;,:\n]|$)')
SELF_NAME_REASSURANCE = re.compile(
    r'[ \t]*(?P<report>(?P<actor>he|she|they)[ \t]+'
    r'(?P<verb>(?:re)?assur(?:ed|es))[ \t]+(?:her|him|them|me|us)\.)[ \t]*',re.I
)
PERSON_TOKEN = r"[A-Z][^\W\d_]*(?:[-'’][^\W\d_]+)*"
# Keep the honorific and surname together in an explicit report, even when
# a lowercase particle separates them.
TITLED_PARTICLE_NAME = (
    r"(?:Mr|Mrs|Ms|Dr|Prof|Rev|Capt|Sgt|Col)\.[ \t]+"
    r"(?:(?:van|von)[ \t]+d(?:e|en|er)|de[ \t]+l(?:a|as|os)|"
    rf"da|das|de|del|di|dos|du|ten|ter|van|von)[ \t]+{PERSON_TOKEN}(?![\w'’-])")
UNREPORTED_SELF_NAME = re.compile(
    rf"\b(?:[Mm]y name (?:is|was)\s+|I (?:am|was)\s+|I['’]m\s+|[Yy]our servant,\s+)"
    rf"(?P<name>{PERSON_TOKEN}(?:[ \t]+[A-Z]\.)?[ \t]+{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN})?)"
    r"(?=[,.!?;:…]|$)")
SELF_ADDRESS = re.compile(r'[ \t]*I (?:told|asked|reminded|said to|kept telling|was telling) '
                          r'myself\b',re.I)
FIRST_PERSON = re.compile(r"\b(?:I|me|my|myself)\b")
TO_ME = re.compile(r"\b(?:turned|looked|spoke|said|cried|replied|added|whispered|called)\s+to me"
                   r"(?:\s+[a-z]+ly)?\s*[.!?:,]\s*$")
CONTACT = re.compile(r"(?:^|(?<=[.!?\n]))\s*(?:[Hh]e|[Ss]he|[Tt]hey)\s+(?:patted|tapped|touched)\s+me"
                     r"\s+on the (?:shoulder|arm)\s*[.!?:,]\s*$")
NAME_QUESTION = re.compile(r"(?:what(?: is|['’]s) your (?:full )?name|(?:your )?name(?:,? please)?)\s*\?",re.I)
IDENTITY_QUESTION = re.compile(r'(?:…|\.\.\.)?\s*who are you\?',re.I)
NAME_PREFIX = re.compile(r"^(?:I am|I['’]m)\s+",re.I)
SHORT_SELF_NAME = re.compile(rf"(?:I am|I['’]m)[ \t]+(?P<name>{PERSON_TOKEN})[,!.]")
RESTATED_FULL_NAME = re.compile(
    rf'(?P<name>{PERSON_TOKEN})[ \t]+{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN})?\.(?:[ \t]|$)')
VOICE_ASIDE = re.compile(r"(?:his|her|their) voice\s+[^.!?;:“”‘’\"\n]{1,160}[.!?]",re.I)
GREETING = re.compile(r"^\s*(?:hey|hello|hi|oh|ah|er|well|look|listen)\s*,\s*",re.I)
GREETING_ADDRESSEE = re.compile(
    r'^\s*(?i:hello|hi|(?:good[ \t]+)?(?:morning|afternoon|evening)|good[ \t]+(?:day|night))\s*,\s*'
    rf'(?P<name>(?:(?:{"|".join(title.title() for title in sorted(TITLES))})\.?[ \t]+)?'
    rf'{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})(?=[ \t]*(?:[,.;:!?…]|$))')
SUPPLEMENT = re.compile(r'(?:about (?:the )?author|acknowledg[e]?ments|'
                        r'(?:a )?(?:preview|excerpt) (?:of|from) [^.!?]+)',re.I)


def normalize_name(label):
    words = label.casefold().split()
    if words and words[0].rstrip('.') in TITLES:
        words[0] = words[0].rstrip('.')
    return ' '.join(words)


def courtesy_address(label):
    return normalize_name(label).replace('’',"'").removeprefix('dear ') in COURTESY_ADDRESSES


def person_name(label):
    label = label.strip().removesuffix('.')
    words = label.split()
    if (not 1<=len(words)<=3 or normalize_name(label).split()[0] in NON_NAMES
            or any(not word[0].isupper() or not NAME_WORD.fullmatch(word) for word in words)
            or len(words)==1 and normalize_name(label) in TITLES):
        return None
    return ' '.join(words)


def bare_reporting_name(label):
    from .boundaries import DAYS
    from .cast_dossier import SUBJECT_PRONOUNS
    from .cast_evidence import INDEFINITE_REFERENCE

    return (person_name(label) and label not in DAYS and label.casefold() not in SUBJECT_PRONOUNS
            and not INDEFINITE_REFERENCE.fullmatch(label) and not OTHER_DETERMINERS.fullmatch(label))


def bare_name_candidates(name, roles, scene):
    """Keep every plausible scoped owner, including colliding exact labels and surnames."""
    target = normalize_name(name)
    matches = {}
    for owner,role in roles.items():
        if owner=='narrator' or not in_scene(scene_scope(role),scene):
            continue
        for printed in (role['label'],*role.get('aliases',())):
            form = normalize_name(printed)
            if form==target:
                matches[owner] = True
            else:
                tokens = printed.split()
                if tokens and normalize_name(tokens[0]).rstrip('.') in TITLES:
                    tokens = tokens[1:]
                if (tokens and person_name(tokens[0]) and person_name(tokens[-1])
                        and not any(word.casefold() in ('and','&') for word in tokens)
                        and target in (normalize_name(tokens[0]),normalize_name(tokens[-1]))):
                    matches.setdefault(owner,False)
    return matches


def nominal_reference(label):
    return label[:1].islower() or label.casefold().startswith(
        ('the ','a ','an ','my ','your ','his ','her ','our ','their ','this ','that ','its '))


def narrated_family_members(text, name, start, stop):
    """Find distinct named relatives in the prose immediately before a report."""
    if not person_name(name) or any(char.isspace() for char in name):
        return ()
    surname = name.casefold()
    members = {}
    for match in FAMILY_TITLE.finditer(text,start,stop):
        name = re.sub(r"['’]s$","",match['name'],flags=re.I)
        if name.casefold()!=surname or not person_name(name):
            continue
        end = match.start('name')+len(name)
        label = text[match.start():end]
        members.setdefault(normalize_name(label),(label,match.start(),end))
    if len({form.split()[0]=='mr' for form in members})==2:
        return tuple(members.values())
    return ()


def heading(block):
    """Return whether a block starts a story section, plus a printed POV label."""
    lines = block.source.strip().splitlines()
    line = lines[0] if lines else ''
    if len(lines)==2 and line.strip().casefold() in {'chapter','book','part'}:
        line += ' '+lines[1].strip()
    match = CHAPTER.match(line.strip())
    if not match:
        return False, None
    rest = line.strip()[match.end():]
    if labelled := POV_LABEL.fullmatch(rest):
        name = person_name(labelled['name'])
        if name and len(block.source.splitlines())==1:
            start = block.source.index(labelled['name'])
            return True, {'label':name,'kind':'named_viewpoint_heading',
                          'source':{'block':block.id,'start':start,'end':start+len(labelled['name'])}}
    subtitle = len(lines)==1 and rest.lstrip().startswith((':','—','·','|'))
    return bool(re.fullmatch(r'\s*[.]?\s*',rest) or subtitle or block.role=='heading'), None


def source_role_id(source_sha, label, scope):
    return 'character:'+key([source_sha,label.casefold(),scope])[:24]


def spelling_key(label):
    # Keep accents and the original mention. Only fold equivalent spellings.
    return unicodedata.normalize('NFC',normalize_name(label)).translate(
        str.maketrans({'’':"'",'ʼ':"'",'‐':'-','‑':'-'}))


def bind_names(names, roles, source_sha, *, replay_scoped=False, keep_printed_scopes=False, unicode_names=False):
    """Keep scoped roles separate and reject ambiguous short family names."""
    lookup = spelling_key if unicode_names else normalize_name
    entries = defaultdict(set)
    for (surface,scope),label in names.items():
        entries[lookup(label),scope].add(surface)
    if keep_printed_scopes:
        for (_,scope),surfaces in entries.items():
            if scope is None:
                continue
            label = min(names[surface,scope] for surface in surfaces)
            identifier = source_role_id(source_sha,label,scope)
            if identifier in roles:
                roles[identifier].setdefault('scope_scene',scope)
    role_names = defaultdict(set)
    for ident,role in roles.items():
        if ident!='narrator':
            for label in (role['label'],*role.get('aliases',[])):
                role_names[lookup(label),role.get('scope_scene')].add(ident)

    families = defaultdict(set)
    for normalized,scope in entries.keys()|role_names.keys():
        words = normalized.split()
        if scope is None and len(words)>=2:
            families[words[-1]].add(normalized)

    bindings, ambiguities = {}, {}
    for (normalized,scope),surfaces in sorted(entries.items(),key=lambda row:(row[0][1] is not None,row[0][0],str(row[0][1]))):
        if scope is None and ' ' not in normalized and len(families.get(normalized,()))>1:
            ambiguities[normalized] = sorted(families[normalized])
            continue
        labels = sorted(names[surface,scope] for surface in surfaces)
        printed_role = source_role_id(source_sha,labels[0],scope)
        ids = role_names.get((normalized,scope),set())
        # An authored role can be addressed by its exact label in any scene.
        if not ids and scope is not None:
            if (replay_scoped and printed_role in roles
                    and roles[printed_role].get('scope_scene',scope)==scope):
                # Exported settings keep the source-derived ID. A second
                # scene's identical display label cannot shadow this role.
                ids = {printed_role}
            else:
                ids = role_names.get((normalized,None),set())
        if len(ids)>1:
            continue
        ident = next(iter(ids)) if ids else printed_role
        role = roles.setdefault(ident,{'id':ident,'label':labels[0]})
        if role.get('label')==ident:
            role['label'] = labels[0]
        role['aliases'] = list(dict.fromkeys([*role.get('aliases',[]),*labels]))
        role.setdefault('discovery','explicit_reporting_clause')
        role.setdefault('scope_scene',scope)
        for surface in surfaces:
            bindings[surface,scope] = ident
    return bindings, ambiguities


def source_at(locations, offsets, start, end):
    i = bisect_right(offsets,start)-1
    block,first,last = locations[i]
    if first<=start<end<=last:
        return {'block':block.id,'start':start-first,'end':end-first}
    return None


def address(line, *, greeting=False, leading_greeting=False, command=None):
    """Read a printed vocative and identify its offset in the quote interior."""
    candidates = []
    opening = re.match(r"\s*(?:(?i:my dear|listen|look|well|oh)\s*,?\s+)?([^,!?;:]+?),",line)
    end_address = re.compile(r",\s*((?:(?i:my dear)\s+)?[^,;:!?]+)[.!?]?\s*$")
    closing = end_address.search(line.rstrip().removesuffix(','))
    middle = re.finditer(r",\s*([^,!?;:]+?),\s*(?=[^.!?;]*(?:\byou\b|\byour\b))",line)
    greeted = GREETING_ADDRESSEE.match(line) if leading_greeting else None
    command_addresses = (() if command is None else
                         (end_address.search(line,clause.start(),clause.end())
                          for clause in re.finditer(r'[^!?]+[!?](?=\s+\S)',line)
                          if command.match(clause[0].lstrip())))
    for match in (greeted or opening,closing,*middle,*command_addresses):
        if match:
            raw = match[1].strip()
            if greeting and match is opening and raw.casefold() in ('hello','hi','good morning','good evening'):
                continue
            label = person_name(re.sub(r'^(?i:my dear)\s+','',raw))
            if label:
                start = match.start(1)+match[1].index(label) if label in match[1] else match.start(1)
                candidates.append((label,start))
    if len({normalize_name(label) for label,_ in candidates})==1:
        return candidates[0]
    return None


def summons(line):
    """A string of calls can print the short and long form of the same name."""
    matches = list(re.finditer(r'(?:^|(?<=!))\s*(?:I say,\s*)?([^!]+)!',line))
    # Do not use a shout that names several different people.
    names = [(label,match.start(1),match.end(1)) for match in matches if (label := person_name(match[1]))]
    if not names or len(names)!=len(matches) or not line.rstrip().endswith('!'):
        return []
    forms = {normalize_name(label).split()[0] for label,_,_ in names
             if ' ' in label and normalize_name(label).split()[0] not in TITLES}
    if len(forms)>1 or len({normalize_name(label).split()[-1] for label,_,_ in names})!=1:
        return []
    return sorted(names,key=lambda row:(-len(row[0].split()),row[1]))


def name_answer(text, quotes, own, index):
    """Use the first-person answer to an immediately preceding name question."""
    if not index:
        return None
    question,reply = quotes[index-1:index+1]
    if 'spoken_form' in question['fragment']:
        return None
    if not NAME_QUESTION.fullmatch(text[question['start']+1:question['end']-1].strip()):
        return None
    start,stop = question['end'],reply['start']
    if text[start:stop].strip():
        report = own[index-1]
        if not report or not start<=report['reporting_start']<report['reporting_end']<=stop:
            return None
        if text[start:report['reporting_start']].strip(' \t\n,'):
            return None
        suffix = text[report['reporting_end']:stop].strip()
        ended = text[report['reporting_start']:report['reporting_end']].rstrip().endswith(('.', '!', '?'))
        if suffix and (ended or re.search(r'[.!?…]',suffix.rstrip('.!?…'))):
            return None
    raw = text[reply['start']+1:reply['end']-1]
    offset = len(raw)-len(raw.lstrip())
    if prefix:=NAME_PREFIX.match(raw[offset:]):
        offset += prefix.end()
    answer = raw[offset:].rstrip(' ,.…!?')
    label = person_name(answer)
    if label is None:
        return None
    start = reply['start']+1+offset
    return label,start,start+len(answer),question['start'],question['end']


def restated_name_answers(text, quotes, locations, offsets, reports, block_order):
    """Verify a short self-introduction when the same speech continues with the full name."""
    from .dialogue_exchange import exchange_witnesses

    for question,opening,restatement in zip(quotes,quotes[1:],quotes[2:]):
        prompt,first,last = (row['fragment'] for row in (question,opening,restatement))
        if (not question['bare'] or any(len(q['parts'])!=1 or q['continued'] or q['mixed_delimiters']
                or q.get('spoken_form') or q.get('narrative_use') for q in (prompt,first,last))
                or last['id'] in reports or prompt['parts'][0]['block']==first['parts'][0]['block']
                or first['parts'][0]['block']!=last['parts'][0]['block']
                or not (report:=reports.get(first['id']))
                or not nominal_reference(report['actor']) or report.get('voice_source')
                or text[question['end']:opening['start']].strip()
                or not opening['end']<=report['reporting_start']<report['reporting_end']<=restatement['start']
                or text[opening['end']:report['reporting_start']].strip()
                or text[report['reporting_end']:restatement['start']].strip()):
            continue
        query = text[question['start']+1:question['end']-1].strip()
        if not (IDENTITY_QUESTION.fullmatch(query) or NAME_QUESTION.fullmatch(query)):
            continue
        start = opening['start']+1
        if (not (short:=SHORT_SELF_NAME.fullmatch(text,start,opening['end']-1))
                or not (full:=RESTATED_FULL_NAME.match(text,restatement['start']+1,restatement['end']-1))
                or short['name']!=full['name'] or not (label:=person_name(short['name']))):
            continue
        proof = exchange_witnesses(text,locations,offsets,block_order,question['start'],restatement['end'])
        source = source_at(locations,offsets,*short.span('name'))
        if proof and source:
            observed = {**report,'introduction_witness':proof}
            evidence = {'kind':'spoken_self_name','source':source}
            yield first['id'],(label,observed,evidence)
            yield last['id'],(label,observed,evidence)


def self_introductions(text, quotes, locations, reports, *, reassurance=False, name_restatements=None):
    """Bind a printed name to one directly reported voice in the same paragraph."""
    from .dialogue_analysis import quotations

    offsets = [first for _,first,_ in locations]
    linked = {}
    for index,row in enumerate(quotes):
        fragment = row['fragment']
        if len(fragment['parts'])!=1 or 'spoken_form' in fragment:
            continue
        first,last = row['start']+1,row['end']-1
        line = text[first:last]
        if not (match := SELF_NAME.search(line)) or SELF_NAME.search(line,match.end()):
            continue
        before = line[:match.start()].rstrip()
        label = person_name(match['name'])
        if not label or (before and before[-1] not in '.!?') or quotations(line).quotations:
            continue
        if not (source := source_at(locations,offsets,first+match.start('name'),first+match.end('name'))):
            continue
        turn = fragment['id']
        report = reports.get(turn)
        earlier = None
        if report is None and index:
            previous = quotes[index-1]
            anchor = previous['fragment']
            if (len(anchor['parts'])==1 and anchor['parts'][0]['block']==source['block']
                    and not SELF_NAME.search(text,previous['start']+1,previous['end']-1)):
                candidate = reports.get(anchor['id'])
                if (reassurance and candidate is None and not before and not anchor.get('spoken_form')
                        and not anchor.get('narrative_use')
                        and (tag := SELF_NAME_REASSURANCE.fullmatch(text,previous['end'],row['start']))):
                    printed = source_at(locations,offsets,*tag.span('report'))
                    actor = source_at(locations,offsets,*tag.span('actor'))
                    if printed and actor and printed['block']==actor['block']==source['block']:
                        candidate = {**actor,'scene':anchor['scene'],'actor':tag['actor'],
                                     'mention_start':actor['start'],'mention_end':actor['end'],
                                     'verb':tag['verb'].casefold(),'reporting_parts':[printed],
                                     'reporting_start':tag.start('report'),'reporting_end':tag.end('report'),
                                     'self_name_reassurance':True}
                if (candidate and previous['end']<=candidate['reporting_start']
                        <candidate['reporting_end']<=row['start']
                        and (not (gap:=text[candidate['reporting_end']:row['start']].strip())
                             or VOICE_ASIDE.fullmatch(gap))):
                    earlier = anchor['id']
                    report = candidate
        if not report or report['block']!=source['block']:
            continue
        if not report.get('self_name_reassurance') and (
                not nominal_reference(report['actor']) or report['actor'].casefold() in {'he','she','they','i','we','you','it'}):
            continue
        evidence = {'kind':'spoken_self_name','source':source}
        linked[turn] = label,report,evidence
        if earlier:
            linked[earlier] = linked[turn]
    if name_restatements is not None:
        for identifier,evidence in restated_name_answers(text,quotes,locations,offsets,reports,name_restatements):
            linked.setdefault(identifier,evidence)
    return linked


def printed_self_names(text, quotes, locations):
    """Offer source-supported name candidates even when the quote has no reporting tag."""
    from .dialogue_analysis import quotations

    offsets = [start for _,start,_ in locations]
    for row in quotes:
        fragment = row['fragment']
        if (len(fragment['parts'])!=1 or fragment.get('speaker') is not None
                or fragment.get('spoken_form') or fragment.get('narrative_use')):
            continue
        start,end = row['start']+1,row['end']-1
        line = text[start:end]
        candidates = list(UNREPORTED_SELF_NAME.finditer(line))
        if len(candidates)!=1 or quotations(line).quotations:
            continue
        match, = candidates
        if (label:=person_name(match['name'])) and (source:=source_at(
                locations,offsets,start+match.start('name'),start+match.end('name'))):
            yield label,source


def clause_address(line):
    """Find an address in a greeting or at a clause boundary inside a quote."""
    candidates = []
    if greeting:=GREETING.match(line):
        candidates.append((greeting.end(), re.split(r'[,!?;:.…]',line[greeting.end():],maxsplit=1)[0]))
    candidates.extend((m.start(1),m[1]) for m in re.finditer(r',\s*([^,;:!?\n]+?)[.!?…](?=\s|$)',line))
    if line.strip().endswith(('!','?')):
        candidates.append((len(line)-len(line.lstrip()),line.strip()[:-1]))
    names = [(label,start+len(raw)-len(raw.lstrip())) for start,raw in candidates
             if (label:=person_name(raw)) and label==raw.strip()]
    if len({normalize_name(label) for label,_ in names})==1:
        return names[0]
    return None


def viewpoints(scenes, reports, frames, *, revision=REVISION):
    """Find a narrator per printed section or coherent, unnamed viewpoint."""
    narration = defaultdict(int)
    report_counts = defaultdict(int)
    exact = defaultdict(list)
    directed = defaultdict(list)
    addresses = defaultdict(list)
    for frame,text,quotes,locations in scenes:
        offsets = [first for _,first,_ in locations]

        def add(container,label,start,end,kind):
            if witness := source_at(locations,offsets,start,end):
                row = {'label':label,'kind':kind,'source':witness}
                container[frame].append(row)
                return row
            return None

        own = [reports.get(q['fragment']['id']) for q in quotes]
        is_i = [bool(report and report['actor']=='I') for report in own]
        report_counts[frame] += sum(is_i)
        cursor = 0
        for start,end in [*((q['start'],q['end']) for q in quotes),(len(text),len(text))]:
            narration[frame] += len(FIRST_PERSON.findall(text,cursor,start))
            for found in SELF_NAME.finditer(text,cursor,start):
                preceding = text[max(cursor,found.start()-32):found.start()].rstrip()
                if (not preceding or preceding[-1] in '.!?') and (label := person_name(found['name'])):
                    add(exact,label,*found.span('name'),'narrator_self_name')
            cursor = end
        for i,row in enumerate(quotes):
            if 'spoken_form' in row['fragment']:
                continue
            first,last = row['start'],row['end']
            line = text[first+1:last-1]
            if revision>=28 and (self_report:=SELF_ADDRESS.match(text,last)):
                name_text = line.strip().rstrip(',!?').rstrip()
                if named:=person_name(name_text):
                    start = first+1+line.index(name_text)
                    report = source_at(locations,offsets,self_report.start(),self_report.end())
                    if report and (evidence:=add(exact,named,start,start+len(name_text),'narrator_addresses_self')):
                        evidence['report'] = report
                        if not is_i[i]:
                            report_counts[frame] += 1
            if is_i[i]:
                for match in SELF_NAME.finditer(line):
                    if label := person_name(match['name']):
                        start,end = match.span('name')
                        add(exact,label,first+1+start,first+1+end,'spoken_self_name')
                if revision>=2 and (answer:=name_answer(text,quotes,own,i)):
                    label,start,end,qstart,qend = answer
                    row = add(exact,label,start,end,'narrator_answers_name_question')
                    if row and (source:=source_at(locations,offsets,qstart,qend)):
                        row['question'] = source
                continue
            if i+1<len(quotes) and is_i[i+1]:
                reply = quotes[i+1]
                response = text[reply['start']+1:reply['end']-1].strip()
                if (not text[last:reply['start']].strip() and re.fullmatch(
                        r"(?i)(?:it['’]s|that['’]s|there['’]s) [^.!?]{1,45} (?:calling|asking for) me[,.!?]?",response)):
                    calls = summons(line)
                    if calls and not (revision>=60 and any(courtesy_address(label) for label,_,_ in calls)):
                        label,start,end = calls[0]
                        call = add(exact,label,first+1+start,first+1+end,'narrator_answers_name_call')
                        aliases = []
                        for other,start,end in calls[1:]:
                            if witness := source_at(locations,offsets,first+1+start,first+1+end):
                                aliases.append({'label':other,'source':witness})
                        if call:
                            call['aliases'] = aliases
            named = address(line) or (clause_address(line) if revision>=2 else None)
            if not named or revision>=60 and courtesy_address(named[0]):
                continue
            label,relative = named
            start = first+1+relative
            nearby_narration = text[quotes[i-1]['end'] if i else 0:first]
            if (not re.search(r'[!?]|\.(?=\s)',line[:relative]) and
                    (TO_ME.search(nearby_narration) or revision>=2 and CONTACT.search(nearby_narration))):
                add(directed,label,start,start+len(label),'narrator_addressed_directly')
            # An immediately adjacent reply with an explicit “I” tag offers
            # weaker evidence. Multiple independent occurrences are required.
            for neighbor in (i-1,i+1):
                if not 0<=neighbor<len(quotes) or not is_i[neighbor]:
                    continue
                left,right = sorted((i,neighbor))
                a,b = quotes[left]['end'],quotes[right]['start']
                gap = text[a:b]
                for report in (own[left],own[right]):
                    if report and a<=report['reporting_start']<report['reporting_end']<=b:
                        p,q = report['reporting_start']-a,report['reporting_end']-a
                        gap = gap[:p]+' '*(q-p)+gap[q:]
                if not re.search(r'\w',gap) and len(gap)<180:
                    add(addresses,label,start,start+len(label),'repeated_address_next_to_i_tag')
                    break
            else:
                stop = quotes[i+1]['start'] if i+1<len(quotes) else len(text)
                report = own[i]
                after = report['reporting_end'] if report and last<=report['reporting_end']<=stop else last
                if re.match(r'\s*[.?!]?\s*I\s+(?:said|asked|replied|answered|nodded|shook|looked|rose|went|took|turned)\b',
                            text[after:stop]):
                    add(addresses,label,start,start+len(label),'address_before_first_person_response')

    chosen = {}
    def groups(rows):
        result = defaultdict(list)
        for row in rows:
            result[normalize_name(row['label'])].append(row)
        return result

    for frame,rows in directed.items():
        replies = groups(addresses[frame])
        for label,witnesses in groups(rows).items():
            locations = {(row['source']['block'],row['source']['start']) for row in (*witnesses,*replies[label])}
            if len(locations)>1:
                exact[frame].extend(witnesses)

    for frame,printed in frames.items():
        if not report_counts[frame] or not narration[frame]:
            continue
        if printed:
            chosen[frame] = [printed]
        elif len(identified := groups(exact[frame]))==1:
            chosen[frame] = next(iter(identified.values()))

    if not any(frames.values()):
        # A book-wide name requires repeated address in at least two printed
        # sections and a clear lead. Conflicting explicit names block carryover.
        by_name = defaultdict(dict)
        for frame,observed in addresses.items():
            if narration[frame]>=3 and report_counts[frame]:
                for label,rows in groups(observed).items():
                    by_name[label][frame] = rows
        ranked = sorted(by_name,key=lambda label:(-sum(map(len,by_name[label].values())),label))
        if ranked:
            label = ranked[0]
            support = by_name[label]
            total = sum(map(len,support.values()))
            runner = sum(map(len,by_name[ranked[1]].values())) if len(ranked)>1 else 0
            facts = {normalize_name(row['label']) for rows in exact.values() for row in rows}
            if len(facts)==1:
                fact = next(iter(facts))
                known = [row for rows in exact.values() for row in rows if normalize_name(row['label'])==fact]
                if any(row['kind'] in ('narrator_self_name','spoken_self_name','narrator_answers_name_call',
                                       'narrator_answers_name_question') for row in known):
                    aliases = {fact,*(normalize_name(a['label']) for row in known for a in row.get('aliases',[]))}
                    titled = {form for form in by_name if form.split()[0] in TITLES and
                              form.partition(' ')[2] in aliases}
                    if len(titled)==1:
                        aliases.update(titled)
                    matching_frames = {frame for form in aliases for frame in by_name.get(form,{})}
                    if len(matching_frames)>=2:
                        anchors = [*known,*(rows[0] for form in sorted(aliases)
                                            for rows in by_name.get(form,{}).values())]
                        for frame in frames:
                            if report_counts[frame] and narration[frame]:
                                chosen[frame] = anchors
                        return chosen
            if len(support)>=2 and total>=4 and total>2*runner and not facts-{label}:
                anchors = [rows[0] for rows in support.values()]
                for frame in frames:
                    if report_counts[frame] and narration[frame]:
                        chosen.setdefault(frame,anchors)
    return chosen
