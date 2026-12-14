"""Join source names through a speaker's directly witnessed self-identification."""

from bisect import bisect_right
from collections import Counter,defaultdict
import re

from .core import digest
from .dialogue_identity import PERSON_TOKEN, normalize_name, person_name, source_role_id


REPORTED_NAME = re.compile(
    rf"(?i:(?:my (?:friends|parents|family) call|(?:my )?(?:mother|father) calls|"
    rf"it['’]s (?:mother|father) (?:as|who) calls) me) (?P<alias>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})"
    r"(?:, (?i:sir|ma['’]am))?[,!.]?"
)
NARRATED_NAME = re.compile(
    rf"(?P<subject>[^.?!“”\"\n]{{1,80}}?) (?:was|is) (?P<neg>not |never )?"
    rf"(?:also )?known as (?P<alias>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})\."
)


def later_declaration(speech):
    # A later self-introduction is a claim, never an alias by itself.
    if re.search(r'''["“”‘«»]|(?<!\w)'|['’](?!\w)''',speech):
        return None
    claims = [match for boundary in re.finditer(r'[.?!]\s+',speech)
              if (match:=SELF_NAME.match(speech,boundary.end()))]
    if len(claims)==1:
        claim, = claims
        if not claim[0].startswith('I am ') or len(claim['name'].split())>=2:
            return claim.span('name')


def reported_names(analysis):
    """Retain scoped naming claims without promoting aliases or changing a reader."""
    from .dialogue_analysis import visible_source
    from .dialogue_context import protected_ownership
    from .dialogue_identity import in_scene, scene_scope

    graph,roles = analysis.discovery,analysis.roles
    blocks = analysis.blocks
    quoted = {part['block'] for row in graph['quotation_fragments'] for part in row['parts']}
    reviewed = {span.get('block') for span in analysis.config.get('spans',())}
    names = defaultdict(list)
    for owner,role in roles.items():
        if owner!='narrator':
            for form in (role['label'],*role.get('aliases',())):
                names[normalize_name(form)].append((owner,scene_scope(role)))

    def matching(label,scene):
        return sorted({owner for owner,scope in names.get(normalize_name(label),()) if in_scene(scope,scene)})

    def eligible(block):
        return (block.role=='body' and not block.issue and block.id not in reviewed
                and not analysis.manual.get(block.id) and not block.locator.get('inline_semantics')
                and not protected_ownership(block,{'block':block.id,'start':0,'end':len(block.source)}))

    def witness(block,start,end):
        return {'block':block.id,'start':start,'end':end,
                'visible_sha256':digest(visible_source(block)[start:end].encode())}

    found,speakers = [],defaultdict(set)
    for fragment in graph['quotation_fragments']:
        owner = fragment['speaker']
        if (owner not in roles or owner=='narrator' or fragment.get('basis')!='explicit_reporting_clause'
                or len(fragment['parts'])!=1 or any(fragment.get(key) for key in
                    ('continued','missing_opening','narrative_use','spoken_form','shared_dialogue','first_person_report'))):
            continue
        part, = fragment['parts']
        block = blocks[part['block']]
        mention = fragment.get('mention') or {}
        if not eligible(block) or mention.get('block')!=block.id:
            continue
        text = visible_source(block)
        start,end = part['start'],part['end']
        if (matching(text[mention['start']:mention['end']],fragment['scene'])!=[owner]
                or text[start:start+1] not in ('“','"','‘','«') or text[end-1:end] not in ('”','"','’','»')):
            continue
        speech = text[start+1:end-1]
        match = REPORTED_NAME.fullmatch(speech)
        if match:
            first,last = match.span('alias')
        elif graph['identity_revision']>=462 and (span:=later_declaration(speech)):
            first,last = span
        else:
            continue
        if not (alias:=person_name(speech[first:last])):
            continue
        speakers[fragment['scene'],normalize_name(alias)].add(owner)
        found.append({'claim':'speaker_says_they_are_called','target':fragment['id'],
                      'owner':owner,'claimant':owner,'subject':owner,'scene':fragment['scene'],'alias':alias,
                      'edition':analysis.document.source_sha256,'statement':witness(block,start,end),
                      'name':witness(block,start+1+first,start+1+last),
                      'reporter':witness(block,mention['start'],mention['end'])})
    if not found:
        return []
    independent = defaultdict(list)
    for block in blocks.values():
        if block.id in quoted or not eligible(block):
            continue
        match = NARRATED_NAME.fullmatch(visible_source(block))
        scene = graph['block_scenes'].get(block.id)
        if not match or scene is None or not person_name(match['alias']):
            continue
        owners = matching(match['subject'],scene)
        if owners:
            independent[scene,normalize_name(match['alias'])].append({
                'owners':owners,'denied':bool(match['neg']),'statement':witness(block,0,len(block.source)),
                'subject':witness(block,*match.span('subject')),'name':witness(block,*match.span('alias'))})
    for claim in found:
        owner,scene,alias = claim['owner'],claim['scene'],normalize_name(claim['alias'])
        attestations = independent[scene,alias]
        candidates = matching(alias,scene)
        status = 'provisional'
        if (len(speakers[scene,alias])!=1 or len(candidates)>1
                or any(row['denied'] or row['owners']!=[owner] for row in attestations)):
            status = 'conflict'
        elif candidates==[owner]:
            status = 'already_in_roster'
        elif attestations:
            status = 'candidate_to_link_roles' if candidates else 'candidate_to_add_scoped_alias'
        claim.update(status=status,strength='narrator_corroborated' if attestations and status!='conflict' else 'reported',
                     independent_statements=attestations,alias_roles=candidates)
    return found


SELF_NAME = re.compile(
    rf"(?:I am|My name is|The name(?: is|[’']s)) "
    rf"(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}})(?=[.,!])")
OCCUPATION = re.compile(
    r', (?:a|an) (?P<occupation>[A-Za-z]+(?: [A-Za-z]+){0,2}) of (?:the )?')
VOCAL_LEAD = re.compile(
    rf'(?P<name>{PERSON_TOKEN}(?:[ \t]+{PERSON_TOKEN}){{0,2}}) '
    r'cleared (?:his|her|their) throat\.[ \t]+')


def aliases(scenes, reports, bindings):
    """Require an own-name statement and a separately named, local vocal lead."""
    from .character_review import witness
    from .dialogue_context import protected_ownership
    from .dialogue_titles import interaction

    full_forms = defaultdict(set)
    for form,scope in bindings:
        if scope is None and ' ' in form:
            full_forms[form.split()[0]].add(form)
    links = {}
    spoken_scenes = []
    for _,text,quotes,_ in scenes:
        by_label = defaultdict(list)
        for row in quotes:
            if report:=reports.get(row['fragment']['id']):
                by_label[normalize_name(report['actor'])].append(report)
        spoken_scenes.append((text,by_label))
    for _,text,quotes,locations in scenes:
        offsets = [start for _,start,_ in locations]
        blocks = {block.id:block for block,_,_ in locations}

        def exact(start,end):
            part = witness(locations,offsets,text,start,end)
            if (part and not protected_ownership(blocks[part['block']],part)
                    and digest(blocks[part['block']].source[part['start']:part['end']].encode())==part['sha256']):
                return part
            return None

        for index,row in enumerate(quotes):
            fragment = row['fragment']
            if (len(fragment['parts'])!=1 or fragment.get('continued')
                    or fragment.get('narrative_use') or fragment.get('spoken_form')):
                continue
            declaration = SELF_NAME.match(text,row['start']+1,row['end']-1)
            if not declaration or not person_name(declaration['name']):
                continue
            full = normalize_name(declaration['name'])
            short = full.split()[0]
            block_index = bisect_right(offsets,row['start'])-1
            _,start,_ = locations[block_index]
            lead = VOCAL_LEAD.fullmatch(text,start,row['start'])
            evidence = []
            if lead and normalize_name(lead['name'])==short:
                evidence.append(exact(*lead.span()))
            elif index:
                previous = quotes[index-1]
                previous_index = bisect_right(offsets,previous['start'])-1
                if previous_index!=block_index-1:
                    continue
                _,earlier,_ = locations[previous_index]
                lead = VOCAL_LEAD.fullmatch(text,earlier,previous['start'])
                after = re.match(rf'[ \t]+{re.escape(declaration["name"])} '
                                 r'(?:gave (?:a |an )?[^.!?;“”"\n]{1,45}|bowed|nodded|smiled)\.',
                                 text[row['end']:locations[block_index][2]])
                if not lead or normalize_name(lead['name'])!=short or not after:
                    continue
                evidence.extend((exact(*lead.span()),
                                 exact(row['end']+after.start(),row['end']+after.end())))
            else:
                continue
            if (short,None) not in bindings:
                continue
            if ' ' in full:
                if full_forms[short]!={full} or (full,None) not in bindings:
                    continue
                pair,basis = (short,full),'vocal_self_identified_name'
            else:
                occupation = OCCUPATION.match(text,declaration.end(),row['end']-1)
                if not occupation:
                    continue
                words = normalize_name(occupation['occupation']).split()
                # Use a title actually declared by this speaker, never a global
                # profession dictionary or a bare office from another scene.
                candidates = [f'{" ".join(words[n:])} {short}' for n in range(len(words))]
                candidates = [form for form in candidates if (form,None) in bindings]
                if len(candidates)!=1:
                    continue
                titled = candidates[0]
                replacement = re.compile(r'\b(?:another|new|former|next|acting|deputy|late)\s+'
                                         +re.escape(titled)+r'(?![\w’\x27-])',re.I)
                if any(replacement.search(scene_text) for scene_text,_ in spoken_scenes):
                    continue
                named = [report for report in reports.values()
                         if normalize_name(report['actor'])==titled
                         and report.get('scene')==fragment['scene']]
                if not named:
                    continue
                evidence.extend((exact(*occupation.span()),exact(*named[0]['scene_mention'])))
                pair,basis = (short,titled),'self_declared_occupation'
            if (bindings[pair[0],None]==bindings[pair[1],None]
                    or any(interaction(scene_text,*pair,by_label) for scene_text,by_label in spoken_scenes)):
                continue
            evidence.append(exact(*declaration.span()))
            if all(evidence):
                links.setdefault(pair,(evidence,basis))
    return links


def distinct_holder(title, name, forms, speech, text, observations):
    """A title can refer to a colleague or successor of the named character."""
    from .dialogue_context import vocative
    from .dialogue_titles import interaction

    label = 'the '+title
    # A repeated surname can conceal a different person absent from the cast.
    given = {m[1].split()[-2] for _,m in forms if ' ' in m[1]}
    for _,m in observations(re.compile(rf'\b([A-Z][a-z]+) {name}\b')):
        # Sentence connectives followed by a surname are not given names.
        if m[1].lower() not in (title,'and','but','or','nor','for','so','yet') and person_name(m[0]):
            given.add(m[1])
    if len(given)>1:
        return True
    separated = re.compile(
        rf'\b(?:(?:{name}|{label}) (?:resigned|retired|stepped down|was replaced|died)|'
        rf'{name}[’\x27]s (?:successor|replacement)|(?:succeeded|replaced) {name} as (?:the )?{title}|'
        rf'(?:{label} (?:said|called|replied|spoke|turned)|(?:said|called|replied) {label}) to {name})\b',re.I)
    if any(separated.search(raw) or interaction(raw,label,name,{}) for raw in text.values()):
        return True
    for q in speech:
        line = ' '.join(text[p['block']][p['start']:p['end']] for p in q['parts'])
        words = line[1:-1].strip().removesuffix(',')
        if re.fullmatch(r"[^,]+,\s*(?:sir|madam|miss|ma['’]am)[.!?…]?",words,re.I):
            continue
        if (vocative(words,{name:name}) or
                re.search(rf',\s*{name},\s*(?i:you|your)\b',words)):
            return True
    return False


def titled_readers(roles, fragments, scenes, text, reserved, *, check_holder=True):
    """Resolve a local title only with a unique book-wide and repeated scene witness."""
    spoken, quoted, names = defaultdict(list), defaultdict(list), defaultdict(set)
    for q in fragments:
        if q.get('speaker'):
            spoken[q['speaker']].append(q)
        for part in q['parts']:
            quoted[part['block']].append((part['start'],part['end']))
    for u,role in roles.items():
        for form in (role['label'], *role.get('aliases',())):
            names[form].add(u)
    candidates = defaultdict(list)
    for u,role in roles.items():
        scene = role.get('scope_scene')
        title = re.fullmatch(r'the ([a-z]{3,})',role['label'])
        if (not title or scene is None or u in reserved or not spoken[u] or role.get('voice')
                or role.get('brief') or role.get('scope_scenes')
                or set(role.get('aliases',()))-{role['label']}
                or any(q['scene']!=scene or q.get('basis')=='manual' for q in spoken[u])):
            continue
        candidates[title[1]].append((u,scene))

    def observations(pattern, include_quoted=False):
        for block,raw in text.items():
            for m in pattern.finditer(raw):
                if include_quoted or not any(a<m.end() and m.start()<z for a,z in quoted[block]):
                    yield block,m

    def witness(block,m):
        return dict(block=block,start=m.start(),end=m.end(),visible_sha256=digest(m[0].encode()))

    for title,local in candidates.items():
        rival = re.compile(rf'\b(?:(?:another|other|second|new|different|former|next) {title}|{title}s)\b',re.I)
        if any(rival.search(raw) for raw in text.values()):
            continue
        pair = re.compile(rf'\b{title.capitalize()}[ \t]+((?:[A-Z][a-z]+[ \t]+){{0,2}}([A-Z][a-z]+))\b')
        forms = list(observations(pair,True))
        surnames = {m[2] for _,m in forms}
        if len(surnames)!=1 or len({m[1] for _,m in forms if ' ' in m[1]})>1:
            continue
        name, = surnames
        if len(names[name])!=1:
            continue
        dst, = names[name]
        role = roles[dst]
        if (dst=='narrator' or dst in reserved or role.get('scope_scene') is not None
                or role.get('scope_scenes') or role['label'].split()[-1]!=name):
            continue
        printed = {k:witness(k,m) for k,m in forms
                   if not any(a<m.end() and m.start()<z for a,z in quoted[k])}
        if len(printed)<2:
            continue
        near = defaultdict(dict)
        for k,m in observations(re.compile(rf'\b{name}\b')):
            if k not in printed:
                near[scenes.get(k)][k] = witness(k,m)
        for src,scene in local:
            if len(near[scene])>=2 and not (check_holder and distinct_holder(
                    title,name,forms,spoken[src],text,observations)):
                evidence = [*list(printed.values())[:2],*list(near[scene].values())[:2]]
                yield src,dst,dict(kind='alias',basis='reported_title',role=dst,from_role=src,
                                   forms=[role['label'],roles[src]['label']],evidence=evidence)


def apply(analysis, saved_merge_roles=()):
    """Converge identities after source and saved-model attribution resolution.

    A roster change must not change which model decisions are eligible, remove
    disagreement flags, or feed a newly merged roster back into the guesser.
    """
    graph,roles = analysis.discovery,analysis.roles
    source = analysis.document.source_sha256
    redirects,links = {},{}
    reserved = set(saved_merge_roles)
    candidates = graph.get('declared_name_links',())
    uses = Counter(role for candidate in candidates for role in candidate['roles'])
    for candidate in candidates:
        pair = candidate['roles']
        if (pair[0]==pair[1] or any(role not in roles or role in reserved
                                  or uses[role]>1
                                  or role!=source_role_id(source,roles[role]['label'],None) for role in pair)):
            continue
        fields = ('voice','brief')
        if any(len({roles[role][field] for role in pair if roles[role].get(field)})>1 for field in fields):
            continue
        keep = next((role for role in pair if roles[role].get('voice')),
                    next((role for role in pair if roles[role].get('brief')),pair[0]))
        drop = next(role for role in pair if role!=keep)
        # Resolve disjoint witnessed pairs; leave overlapping chains for an
        # explicit identity decision instead of choosing an iteration order.
        for field in fields:
            if roles[drop].get(field):
                roles[keep].setdefault(field,roles[drop][field])
        redirects[drop] = keep
        links[drop] = {'kind':'alias','role':keep,'from_role':drop,
                       'forms':[roles[keep]['label'],roles[drop]['label']],
                       'evidence':candidate['evidence'],'basis':candidate['basis']}
    merge_links(analysis,redirects,links)


def apply_titles(analysis):
    """Link titles only after verification, so speaker menus stay unchanged."""
    from .dialogue_analysis import visible_source

    graph = analysis.discovery
    reserved = set(analysis.config.get('roles',{}))
    reserved.update(analysis.series_background)
    reserved.update(analysis.series_portrayal)
    reserved.update(analysis.series_embodiment)
    reserved.update(graph.get('source_role_aliases',{}).values())
    reserved.update(row['speaker'] for row in analysis.config.get('spans',()) if 'speaker' in row)
    merges = analysis.config.get('role_merges')
    if isinstance(merges,dict):
        reserved.update(merges)
        reserved.update(role for role in merges.values() if isinstance(role,str))
    text = {k:visible_source(b) for k,b in analysis.blocks.items() if not b.issue}
    redirects,links = {},{}
    for old,new,link in titled_readers(analysis.roles,graph['quotation_fragments'],graph['block_scenes'],text,reserved,
                                      check_holder=graph['identity_revision']>=460):
        redirects[old] = new
        links[old] = link
    merge_links(analysis,redirects,links)


def merge_links(analysis,redirects,links):
    from .cast_role_merge import apply as apply_merges

    graph = analysis.discovery
    if redirects:
        apply_merges(analysis,redirects,identity_links=links)
        aliases = graph.setdefault('source_role_aliases',{})
        aliases.update({old:redirects.get(target,target) for old,target in list(aliases.items())})
        aliases.update(redirects)
