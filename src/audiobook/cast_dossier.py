"""Summarize actual dialogue ownership and source-linked evidence for casting."""
from collections import Counter, defaultdict
import re
from statistics import median

from .core import Error, digest, key


NARRATOR = 'narrator'
VOICE_TRAITS = r'low-pitched|high-pitched|deep|bright|rough|husky|smooth|measured|rapid|breathy|nasal'
RECURRING_VOICE = re.compile(
    rf'\s*(?:(?:said|asked|replied|continued|answered)\s+)?in\s+(?:her|his|their)\s+'
    rf'(?:usual|familiar)\s+(?P<traits>(?:{VOICE_TRAITS})(?:(?:,\s*|\s+and\s+|\s+)'
    rf'(?:{VOICE_TRAITS})){{0,2}})\s+voice\b', re.IGNORECASE)
TRAITS = re.compile(rf'\b(?:{VOICE_TRAITS})\b', re.IGNORECASE)
TRAIT_GROUPS = {
    'register':{'low-pitched','deep','high-pitched'},
    'pace':{'measured','rapid'},
}
REPORT_OWNERS = ('explicit_reporting_clause','direct_attribution','first_person_viewpoint','self_introduction')
PITCH = {'deep':'low','low-pitched':'low','high-pitched':'high'}
PITCH_WORD = r'(?P<pitch>low-pitched|high-pitched|deep)'
REPORT_TONE = re.compile(
    rf'\s+(?:(?:said|asked|replied|continued|answered|exclaimed)\s+)?'
    rf'(?:in|with)\s+an?\s+(?:very\s+)?{PITCH_WORD}\s+voice\b', re.I)
POSSESSIVE_TONE = re.compile(
    rf'\s*(?:(?:said|asked|replied|answered|exclaimed)\s*)?,\s*'
    rf'(?:his|her|their)\s+voice\s+(?:was\s+)?'
    rf'(?:(?:loud|soft|quiet|clear|firm|thin)\s+and\s+)?(?:very\s+)?{PITCH_WORD}\b'
    rf'(?!\s+(?:and|but|or)\s+(?:low-pitched|high-pitched|deep)\b)', re.I)
DESCRIBED_SUBJECT = re.compile(
    r'(?:the|this|that)\s+(?:(?:young|old|little|elderly)\s+)?'
    r'(?P<noun>girl|woman|lady|boy|man|gentleman)', re.I)
EXACT_PORTRAYAL_REVISION = 253
EXACT_REPORT_BASIS = 'exact_owned_report'
DESCRIBED_REPORTER = re.compile(
    r'(?:a|an|the|this|that)\s+(?:(?:young|old|little|elderly|tall|short|[a-z]+-looking)\s+){0,2}'
    r'(?P<noun>girl|woman|lady|boy|man|gentleman)',re.I)
DESCRIBED_PRESENTATION_REVISION = 431
PERSON_DESCRIPTION = re.compile(
    r'(?:a|an|the|this|that)\s+(?P<words>[a-z]+(?:-[a-z]+)*(?:\s+[a-z]+(?:-[a-z]+)*){0,5})',re.I)
DESCRIPTION_RELATION = {'and','or','of','to','for','from','with','without','like','as','who','whose',
                        'whom','that','which','wearing','carrying','beside','behind','near','not'}
DESCRIBED_PRESENTATION = {
    **dict.fromkeys(('male','man','boy','gentleman'),'masculine'),
    **dict.fromkeys(('female','woman','girl','lady'),'feminine'),
}
OWNED_REPORTING_PRONOUN = re.compile(
    r'\s+(?P<pronoun>he|she)\s+'
    r'(?:said|asked|replied|whispered|murmured|cried|sobbed|screamed|answered|rasped|stammered)'
    r'(?:\s+(?:quietly|softly|quickly|gruffly|loudly))?(?=[ \t]*[,.!?…—]|[ \t]*$)',re.I)
TITLED_PRESENTATION = {'mr':'masculine','sir':'masculine','monsieur':'masculine',
                       'mrs':'feminine','ms':'feminine','miss':'feminine',
                       'lady':'feminine','madame':'feminine'}
PRONOUN_PRESENTATION = {'he':'masculine','she':'feminine'}
SUBJECT_PRONOUNS = {'he','she','they','it','i','we','you','him','her','them'}
POSSESSIVE_PRESENTATION = {'his':'masculine','her':'feminine'}
REPORTING_ACTION = re.compile(
    r'\s*,\s*(?:(?:nodding|shaking|bowing)\s+(?P<head>his|her)\s+head'
    r'|(?:closing|opening|rolling|blinking)\s+(?P<eyes>his|her)\s+eyes'
    r'|(?:clenching|setting)\s+(?P<jaw>his|her)\s+jaw'
    r'|gritting\s+(?P<teeth>his|her)\s+teeth'
    r'|raising\s+(?P<brows>his|her)\s+eyebrows'
    r'|(?:putting|thrusting|tucking|shoving)\s+(?P<hands>his|her)\s+hands?'
    r'\s+(?:in|into)\s+(?P=hands)\s+pockets?)\b',re.I)


def source_part(blocks, part):
    block = blocks.get(part['block'])
    if block is None:
        return None
    start,end = part['start'],part['end']
    if not 0<=start<end<=len(block.source):
        return None
    text = block.source[start:end]
    sha256 = digest(text.encode())
    if part.get('sha256',sha256)!=sha256:
        return None
    return {'block':block.id,'start':start,'end':end,'sha256':sha256,'text':text}


def occurrence(unit, blocks):
    cast = unit['cast']
    seen = set()
    parts = []
    for part in cast.get('evidence',[]):
        identity = part['block'],part['start'],part['end']
        if identity not in seen and (anchor:=source_part(blocks,part)):
            parts.append(anchor)
            seen.add(identity)
    return {'occurrence':cast['occurrence'],'speaker':cast['speaker'],'chapter':unit['chapter'],
            **({'spoken_forms':cast['spoken_forms']} if 'spoken_forms' in cast else {}),
            'spoken':unit['text'],'parts':parts,'delivery':cast.get('delivery')}


def recurring_traits(blocks, fragments, effective_turns):
    evidence = defaultdict(list)
    seen = set()
    for fragment in fragments:
        part = fragment.get('mention')
        speaker = fragment.get('speaker')
        turn = fragment.get('turn')
        if not part or speaker is None or effective_turns.get(turn)!= {speaker}:
            continue
        if fragment.get('basis') not in REPORT_OWNERS:
            continue
        block = blocks.get(part['block'])
        if block is None:
            continue
        match = RECURRING_VOICE.match(block.source,part['end'],part['end']+100)
        if not match or (part['block'],part['start'],match.end()) in seen:
            continue
        source = source_part(blocks,{**part,'end':match.end()})
        if source:
            seen.add((part['block'],part['start'],match.end()))
            evidence[speaker].append({'traits':TRAITS.findall(match['traits'].lower()),'chapter':block.chapter,
                                      'scope':'recurring_voice_description','source':source})
    return evidence


def described_presentation(label):
    """Read a short literal person description without borrowing a dependent person's traits."""
    if not (match:=PERSON_DESCRIPTION.fullmatch(label)):
        return None
    words = match['words'].casefold().split()
    if DESCRIPTION_RELATION.intersection(words):
        return None
    values = {DESCRIBED_PRESENTATION[word] for word in words if word in DESCRIBED_PRESENTATION}
    return next(iter(values)) if len(values)==1 else None


def voice_fit_evidence(blocks, fragments, owners, recurring, *, titled_portrayal=False,
                       narrated_subjects=None, reporting_actions=False, exact_portrayal=False,
                       described_presentations=False, possessive_kinship=False):
    from .dialogue_analysis import visible_source
    from .dialogue_identity import KINSHIP_PRESENTATION, person_name

    evidence = defaultdict(list)
    proposed = defaultdict(list)
    seen = set()
    visible = {}

    def add(role, dimension, value, scope, part, basis=None):
        identity = role,dimension,value,scope,part['block'],part['start'],part['end']
        if identity not in seen and (source:=source_part(blocks,part)):
            seen.add(identity)
            evidence[role].append({'dimension':dimension,'value':value,'scope':scope,'source':source,
                                   **({'basis':basis} if basis else {})})

    for fragment in fragments:
        part = fragment.get('mention')
        role = fragment.get('speaker')
        direct = fragment.get('basis') in REPORT_OWNERS
        if (exact_portrayal and role and owners.get(fragment.get('turn'))=={role}
                and fragment['kind']=='dialogue' and len(fragment['parts'])==1
                and fragment['basis'] in (*REPORT_OWNERS,'enhanced_cast','verified_cast_report')):
            quote, = fragment['parts']
            block = blocks.get(quote['block'])
            if block is not None:
                if block.id not in visible:
                    visible[block.id] = visible_source(block)
                text = visible[block.id]
                start,end = quote['start'],quote['end']
                if (text[start:end].startswith(('"','“')) and text[start:end].endswith(('"','”'))
                        and (report:=OWNED_REPORTING_PRONOUN.match(text,end))
                        and text[start:report.end()]==block.source[start:report.end()]):
                    first,last = report.span('pronoun')
                    value = PRONOUN_PRESENTATION[report['pronoun'].casefold()]
                    proposed[role].append((value,'resolved_reporting_pronoun',
                                           {'block':block.id,'start':first,'end':last}))
        linked = (fragment.get('basis')=='cast_exchange' and narrated_subjects
                  and narrated_subjects.get(fragment['id'])==role)
        if (not part or owners.get(fragment.get('turn'))!={role}
                or not (direct or linked)):
            continue
        block = blocks.get(part['block'])
        if block is None:
            continue
        if block.id not in visible:
            visible[block.id] = visible_source(block)
        text = visible[block.id]
        start,end = part['start'],part['end']
        # A projected or hidden label cannot supply an authored voice clue.
        label = text[start:end]
        if label != block.source[start:end]:
            continue
        if linked and (value:=PRONOUN_PRESENTATION.get(label.casefold())):
            add(role,'presentation',value,'resolved_reporting_pronoun',part)
        if not direct:
            continue
        if subject := DESCRIBED_SUBJECT.fullmatch(label):
            noun = subject['noun'].casefold()
            value = 'feminine' if noun in ('girl','woman','lady') else 'masculine'
            add(role,'presentation',value,'reported_subject',part)
        elif exact_portrayal and (subject:=DESCRIBED_REPORTER.fullmatch(label)):
            noun = subject['noun'].casefold()
            value = 'feminine' if noun in ('girl','woman','lady') else 'masculine'
            proposed[role].append((value,'reported_subject',part))
        elif described_presentations and (value:=described_presentation(label)):
            proposed[role].append((value,'reported_subject',part))
        relative = possessive_kinship and re.fullmatch(r'(?:his|her|my|our|their|your)\s+\w+',label,re.I)
        if (fragment.get('kinship_report') or relative) and (value:=KINSHIP_PRESENTATION.get(label.split()[-1].casefold())):
            add(role,'presentation',value,'reported_subject',part)
        if titled_portrayal and (name:=person_name(label)):
            title,_,surname = name.partition(' ')
            if surname and (value:=TITLED_PRESENTATION.get(title.casefold().rstrip('.'))):
                add(role,'presentation',value,'reported_title',part)
        if (reporting_actions and fragment['basis'] in ('explicit_reporting_clause','direct_attribution')
                and label.strip().casefold() not in SUBJECT_PRONOUNS
                and (action:=REPORTING_ACTION.match(text,end))
                and text[start:action.end()]==block.source[start:action.end()]):
            possessive = next(word for word in action.groups() if word)
            add(role,'presentation',POSSESSIVE_PRESENTATION[possessive.casefold()],
                'reporting_action',{**part,'end':action.end()})
        match = REPORT_TONE.match(text,end,end+100) or POSSESSIVE_TONE.match(text,end,end+100)
        if match and text[start:match.end()]==block.source[start:match.end()]:
            add(role,'register',PITCH[match['pitch'].casefold()],'reporting_clause',{**part,'end':match.end()})

    for role,rows in recurring.items():
        for row in rows:
            part = row['source']
            block = blocks[part['block']]
            text = visible.get(block.id)
            if text is None or text[part['start']:part['end']]!=part['text']:
                continue
            for trait in row['traits']:
                if trait in PITCH:
                    add(role,'register',PITCH[trait],row['scope'],part)
    for role,observations in proposed.items():
        known = {row['value'] for row in evidence.get(role,()) if row['dimension']=='presentation'}
        if len(known|{value for value,_,_ in observations})==1:
            for value,scope,part in observations:
                add(role,'presentation',value,scope,part,EXACT_REPORT_BASIS)
    return evidence


def source_presentation(analysis):
    """Keep exact narrator cues separate from the model's interpretation of a role."""
    from .cast_age import SPOKEN_AGE_REVISION, scoped_numeric_ages, spoken_ages

    discovery = analysis.discovery
    if discovery['identity_revision']<35:
        return {}
    owners = {row['id']:{row['speaker']} for row in discovery['dialogue_turns']}
    rows = voice_fit_evidence(analysis.blocks,discovery['quotation_fragments'],owners,{},
                              titled_portrayal=True,narrated_subjects=discovery['narrated_subjects'],
                              reporting_actions=analysis.source_voice_fit>=10,
                              exact_portrayal=discovery['identity_revision']>=EXACT_PORTRAYAL_REVISION,
                              described_presentations=discovery['identity_revision']>=DESCRIBED_PRESENTATION_REVISION,
                              possessive_kinship=discovery['identity_revision']>=462)
    from .cast_descriptions import NAMED_APPOSITION_REVISION, named_descriptions

    appositives = discovery['identity_revision']>=NAMED_APPOSITION_REVISION
    for role,descriptions in named_descriptions(analysis,possessives=True,
                                               ages=appositives,appositives=appositives).items():
        rows[role].extend(descriptions)
    for link in discovery['identity_links']:
        if link['kind']!='temporary_portrayal':
            continue
        for role,age,anchor in ((link['of_role'],'very young child',link['evidence'][0]),
                                (link['role'],'adult',link['evidence'][2])):
            if proof:=source_part(analysis.blocks,anchor):
                rows[role].append({'dimension':'age','value':age,'scope':'portrayal_age','source':proof})
    if analysis.source_voice_fit>=12:
        for role,observation in scoped_numeric_ages(analysis):
            rows[role].append(observation)
    if discovery['identity_revision']>=SPOKEN_AGE_REVISION:
        for role,observation in spoken_ages(analysis):
            rows[role].append(observation)
    if discovery['identity_revision']>=EXACT_PORTRAYAL_REVISION:
        for role,evidence in rows.items():
            if len({row['value'] for row in evidence if row['dimension']=='presentation'})>1:
                rows[role] = [row for row in evidence if row.get('basis')!=EXACT_REPORT_BASIS]
    return {role:[row for row in evidence
                  if row['dimension']=='presentation' or row['scope']=='portrayal_age']
            for role,evidence in rows.items()}


def source_registers(analysis):
    """Return only habitual pitch from verified reporting clauses."""
    from .dialogue_analysis import visible_source

    discovery = analysis.discovery
    owners = {row['id']:{row['speaker']} for row in discovery['dialogue_turns']}
    descriptions = recurring_traits(analysis.blocks,discovery['quotation_fragments'],owners)
    visible = {}
    registers = defaultdict(dict)
    for role,rows in descriptions.items():
        for row in rows:
            source = row['source']
            block = source['block']
            if block not in visible:
                visible[block] = visible_source(analysis.blocks[block])
            if visible[block][source['start']:source['end']]!=source['text']:
                continue
            for trait in row['traits']:
                if trait in PITCH:
                    registers[role][key([source,trait])[:24]] = PITCH[trait]
    return registers


def build(blocks, units, block_scenes, fragments, *, fit_sources=False):
    """Collect bounded examples alongside whole-book counts of planned speech."""
    positions = defaultdict(list)
    dialogue_positions = []
    by_chapter = defaultdict(dict)
    turns = defaultdict(set)
    owners = defaultdict(set)
    relations = defaultdict(Counter)
    voice_proximity = defaultdict(set)
    exchanges = {}
    scenes = {}
    for index,unit in enumerate(units):
        cast = unit['cast']
        role = cast['speaker']
        positions[role].append(index)
        chapter_id = unit.get('chapter_id') or unit['chapter']
        chapter = by_chapter[role].setdefault(chapter_id,{
            'id':chapter_id,'chapter':unit['chapter'],'spoken_words':0,'requests':0,'delivery':Counter()})
        chapter['spoken_words'] += len(unit['text'].split())
        chapter['requests'] += 1
        if delivery:=cast.get('delivery'):
            chapter['delivery'][delivery] += 1
        if role==NARRATOR:
            continue
        for turn in cast.get('source_turns') or [cast['occurrence']]:
            turns[role].add(turn)
            owners[turn].add(role)
        if cast.get('kind') in ('displayed_speech','private_thought'):
            continue
        dialogue_positions.append(index)
        scenes[index] = {block_scenes[block] for block in unit['sources'] if block in block_scenes}
    for offset,left in enumerate(dialogue_positions[:-1]):
        a = units[left]['cast']['speaker']
        next_positions = dialogue_positions[offset+1:offset+(7 if fit_sources>=5 else 2)]
        for step,right in enumerate(next_positions):
            if right-left>6 or sum(len(unit['text'].split()) for unit in units[left+1:right])>48:
                break
            b = units[right]['cast']['speaker']
            if a==b or len(scenes[left])!=1 or scenes[left]!=scenes[right]:
                continue
            if step:
                voice_proximity[a].add(b)
                voice_proximity[b].add(a)
                continue
            relations[a][b] += 1
            relations[b][a] += 1
            pair = (min(a,b),max(a,b))
            if pair not in exchanges:
                exchanges[pair] = (left,right)
    traits = recurring_traits(blocks,fragments,owners)
    fit_evidence = (voice_fit_evidence(blocks,fragments,owners,traits,titled_portrayal=fit_sources>=7)
                    if fit_sources else {})
    results = {}
    for role,indices in positions.items():
        samples = [units[index] for index in indices]
        lengths = [len(unit['text'].split()) for unit in samples]
        midpoint = median(lengths)
        directions = Counter(unit['cast']['delivery'] for unit in samples if unit['cast'].get('delivery'))
        examples = []
        if role!=NARRATOR:
            ordinary = [unit for unit in samples if not unit['cast'].get('delivery')] or samples
            ordinary = [unit for unit in ordinary if 'spoken_forms' not in unit['cast']] or ordinary
            typical = min(ordinary,key=lambda unit:abs(len(unit['text'].split())-midpoint))
            examples.append({'reason':'representative',**occurrence(typical,blocks)})
            for delivery,_ in sorted(directions.items(),key=lambda item:(-item[1],item[0]))[:4]:
                unit = next(unit for unit in samples if unit['cast'].get('delivery')==delivery)
                if unit['cast']['occurrence']!=typical['cast']['occurrence']:
                    examples.append({'reason':'delivery_range',**occurrence(unit,blocks)})
        neighbors = []
        for other,count in sorted(relations[role].items(),key=lambda row:(-row[1],row[0])):
            pair = (min(role,other),max(role,other))
            neighbors.append({'role':other,'nearby_dialogue_count':count,
                              'exchange':[occurrence(units[index],blocks) for index in exchanges[pair]]})
        explicit = sorted({trait for row in traits[role] for trait in row['traits']})
        conflicts = []
        for group,tags in TRAIT_GROUPS.items():
            candidates = sorted(tags.intersection(explicit))
            opposing = len(candidates)>1 if group=='pace' else 'high-pitched' in candidates and len(candidates)>1
            if opposing:
                conflicts.append({'dimension':group,'descriptions':candidates})
        results[role] = {'spoken_words':sum(lengths),'requests':len(samples),
                         'owned_source_turns':len(turns[role]),'median_words_per_request':midpoint,
                         'delivery':dict(directions),'chapters':list(by_chapter[role].values()),
                         'nearby_roles':neighbors,'examples':examples,
                         'voice_descriptions':traits[role],'contrasting_descriptions':conflicts}
        if clues := fit_evidence.get(role):
            results[role]['voice_fit_evidence'] = clues
        if heard_together := voice_proximity.get(role):
            results[role]['voice_proximity'] = sorted(heard_together)
    return results


def suggested_brief(role, evidence, names):
    if role==NARRATOR:
        return 'Carry the prose and attribution steadily, with enough room for the dialogue changes.'
    if not evidence.get('requests'):
        return None
    clauses = []
    traits = sorted({trait for row in evidence['voice_descriptions'] for trait in row['traits']})
    conflicting = {trait for row in evidence['contrasting_descriptions'] for trait in row['descriptions']}
    stable = [trait for trait in traits if trait not in conflicting]
    if stable:
        clauses.append('Start with the documented '+', '.join(stable)+' voice qualities.')
    if conflicting:
        clauses.append('Review the differing voice descriptions in their source scenes.')
    if evidence['median_words_per_request']<=8:
        clauses.append('Keep the short replies clear and conversational.')
    if ranges:=evidence['delivery']:
        spoken = ['whispered' if name=='whisper' else name.replace('_',' ') for name in ranges]
        clauses.append('Follow the source cues for '+', '.join(spoken)+' delivery.')
    if neighbors:=evidence['nearby_roles']:
        clauses.append('Keep this voice distinguishable from '+names[neighbors[0]['role']]+
                       ' in their nearby dialogue.')
    return ' '.join(clauses) or 'Use a clear, consistent voice across this character’s dialogue.'


def inspect(job, name, preview):
    from .cast_reference import request_report
    from .core import Block

    cast = job['plan']['full_cast']
    roles = {role['id']:role for role in cast['roles']}
    names = {identifier:role['label'] for identifier,role in roles.items()}
    if name is not None:
        matches = [name] if name in roles else [
            identifier for identifier,role in roles.items()
            if name.casefold() in {value.casefold() for value in (role['label'],*role.get('aliases',[]))}]
        if len(matches)!=1:
            raise Error('cast_dossier_role','Choose a unique cast role by name or exact ID.',
                        'Run hamr cast dossier JOB to see the roles and their IDs.')
        selected = matches
    else:
        selected = list(roles)
    units = job['plan']['utterances']
    dossiers = cast.get('dossiers')
    scope = 'whole_book'
    if dossiers is None:
        scope = 'saved_selection' if job['plan']['policy'].get('chapters') else 'whole_book'
        blocks = {row['id']:Block(**row) for row in job['document']['blocks']}
        scenes = {part['block']:fragment['scene'] for fragment in cast.get('quotation_fragments',[])
                  for part in fragment['parts']}
        dossiers = build(blocks,units,scenes,cast.get('quotation_fragments',[]))
    current = {(u['cast']['occurrence'],u['cast']['speaker'],u['text']):u['id'] for u in units}
    first_sentences = {(parent,u['cast']['speaker']):u for u in units
                       if (parent:=u['cast'].get('unpartitioned_occurrence'))}

    def current_example(example):
        identity = example['occurrence'],example['speaker'],example['spoken']
        if identity in current:
            return {**example,'preview':preview(current[identity])}
        first = first_sentences.get(identity[:2])
        if first and example['spoken'].startswith(first['text']+' '):
            return {**example,'preview':preview(first['id']),'preview_spoken':first['text']}
        return example

    result = []
    for identifier in selected:
        role = roles[identifier]
        stats = dossiers.get(identifier,{})
        voice = job['voice']['name'] if identifier==NARRATOR and job.get('voice') else role.get('voice')
        actor = cast.get('actor_bindings',{}).get(identifier)
        row = {**role,**stats,'voice':voice,'suggested_brief':suggested_brief(identifier,stats,names),
               **({'actor_binding':actor} if actor else {})}
        if actor and actor['status']=='verified':
            record = job.get('actor_references',{}).get(identifier,{})
            row['reference_request'] = request_report(record,actor.get('reference_sha256'))
            comparison = record.get('register_comparison',{})
            if (comparison and record.get('take',{}).get('wav_sha256')==actor.get('reference_sha256')):
                row['reference_register_check'] = {
                    field:comparison[field] for field in
                    ('status','basis','baseline_hz','retry_hz','peer_count','candidate_range_hz','retry_attempt')
                    if field in comparison
                }
        if stats:
            row['examples'] = [current_example(example) for example in stats.get('examples',())]
            row['nearby_roles'] = [{**relation,'label':names[relation['role']],
                'exchange':[current_example(example) for example in relation['exchange']]}
                for relation in stats.get('nearby_roles',())]
        result.append(row)
    return {'schema_version':1,'job':job['id'],'revision':job['revision'],'title':job['document']['title'],
            'source_sha256':job['document']['source_sha256'],'scope':scope,'roles':result}
