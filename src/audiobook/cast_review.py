"""Inspect and preview source-bound changes to a saved cast."""
from collections import defaultdict, deque
from pathlib import Path

from .core import Error, check_revision, digest, key, loadjson, writejson
from .full_cast import (NARRATOR, authored_ownership, effective_voice, export_assignments,
                        requires_direct_selection, selected_role_voice)
from .jobs import clip_key, repair, valid_take
from .source_projection import SpanProjection


FEEDBACK_AREAS = ('biography', 'direction', 'voice')


def book(job):
    cast = job['plan'].get('full_cast')
    if cast is None:
        raise Error('cast_required','This book uses a single narrator.',
                    'Open or queue a full-cast book to review its roles.')
    return cast


def reference_voice(job, role):
    if role == NARRATOR:
        return job.get('voice')
    try:
        return effective_voice(job, {'id':'voice reference', 'cast':{'speaker':role}})
    except Error as error:
        if error.code != 'cast_voice_missing':
            raise
        return None


def voice_audio(job, role):
    if not any(row['id'] == role for row in book(job)['roles']):
        raise Error('review_audio', 'This role is not in the saved cast.')
    voice = reference_voice(job, role)
    if voice is None:
        raise Error('review_audio', 'This role has no saved voice reference.')
    audio = Path(voice['reference']).read_bytes()
    if digest(audio) != voice['reference_sha256']:
        raise Error('review_audio', 'The saved reference no longer matches this voice.')
    return audio


def role_comments(store, job):
    path = store.path(job) / 'cast-feedback.json'
    return loadjson(path) if path.exists() else []


def role_feedback(store, job):
    """Read comments and active, exact-audition replacement requests together."""
    rejections = {}
    for entry in accepted_castings(store,job).values():
        rejected = entry.get('rejection')
        if (entry.get('accepted') is not False or not isinstance(rejected,dict)
                or not rejected.get('id') or rejected.get('job')!=job['id']
                or any(rejected.get(field)!=entry.get(field) for field in ('role','reference_sha256'))
                or entry.get('proposal') is not None and rejected.get('plan_sha256')!=entry['proposal']):
            continue
        rejections[rejected['id']] = {**rejected,'decision':'rejected'}
    comments = [rejections.pop(row['id'],row) for row in role_comments(store,job)]
    return [*comments,*rejections.values()]


def accepted_castings(store, job):
    path = store.path(job) / 'cast-acceptances.json'
    return loadjson(path) if path.exists() else {}


def acceptance_key(role, reference, proposal):
    return key([role,reference] if proposal is None else [role,reference,proposal])


def casting_accepted(acceptances, role, reference, *, proposal=None):
    return bool(reference and acceptances.get(acceptance_key(role,reference,proposal),{}).get('accepted'))


def accept_casting(store, job, role, reference, accepted, *, proposal=None):
    if not isinstance(role,str) or not isinstance(reference,str) or type(accepted) is not bool:
        raise Error('cast_feedback', 'Choose a cast voice to review.')
    actor = next((row for row in book(job)['roles'] if row['id']==role),None)
    voice = reference_voice(job,role) if actor else None
    if voice is None or voice['reference_sha256']!=reference:
        raise Error('cast_feedback', 'Reload the character to review its current voice.')
    voice_audio(job,role)
    entry = {'role':role,'label':actor['label'],'reference_sha256':reference,
             'revision':job['revision'],'accepted':accepted}
    if proposal is not None:
        entry['proposal'] = proposal
    with store.lock('cast-acceptances',wait=True):
        entries = accepted_castings(store,job)
        identifier = acceptance_key(role,reference,proposal)
        if entries.get(identifier,{}).get('accepted')!=accepted:
            entries[identifier] = entry
            store.path(job).mkdir(mode=0o700,exist_ok=True)
            writejson(store.path(job) / 'cast-acceptances.json',entries)
    return entry


def comment(store, jid, revision, role, area, message):
    if type(revision) is not int:
        raise Error('cast_feedback', 'Reload the cast review before saving a comment.')
    if area not in FEEDBACK_AREAS or not isinstance(message, str) or not 0 < len(message.strip()) <= 1800:
        raise Error('cast_feedback', 'Choose what you reviewed and enter a comment of up to 1,800 characters.')
    with store.lock('cast-feedback'):
        job = store.get(jid)
        check_revision(job, revision)
        actor = next((row for row in book(job)['roles'] if row['id'] == role), None)
        if actor is None:
            raise Error('cast_feedback', 'Choose a character or the narrator from this cast.')
        voice = reference_voice(job, role)
        entry = {'job': jid, 'revision': revision, 'plan_sha256': job['plan']['plan_sha256'],
                 'role': role, 'label': actor['label'], 'area': area, 'comment': message.strip(),
                 'reference_sha256': voice['reference_sha256'] if voice else None}
        entry = {'id': key(entry), **entry}
        # The merged read view contains retractable replacement requests.
        # Persist only comments, so undoing a rejection removes it from that view.
        entries = role_comments(store, job)
        if not any(row['id'] == entry['id'] for row in entries):
            writejson(store.path(job) / 'cast-feedback.json', [*entries, entry])
        return entry


def block_map(job):
    return {block['id']:block for block in job['document']['blocks']}


def source_parts(parts, blocks):
    for part in parts:
        start,end = part['start'],part['end']
        block = blocks[part['block']]
        source = block['source'][start:end]
        yield {'block':part['block'],'start':start,'end':end,
               'sha256':digest(source.encode()),'text':source,'chapter':block['chapter']}


def span_id(parts):
    return key([(p['block'],p['start'],p['end']) for p in parts])[:24]


def targets(job):
    """Yield independently addressable printed occurrences in source order."""
    cast = book(job)
    blocks = block_map(job)
    redirects = {row['from_role']:row['role'] for row in cast.get('identity_links',())
                 if row['kind']=='reader_merge'}
    discovered = []
    attribution = cast.get('analysis',{}).get('attribution_flags',())
    changed = {flag['fragment'] for flag in attribution if flag['verdict']=='witness_changed'}
    roles = {row['id'] for row in cast.get('roles',())}
    challenges = {span_id(c['parts']):c for c in cast.get('analysis',{}).get('speaker_challenges',())
                  if c['alternative'] in roles and c['incumbent'] in roles and c['fragment'] not in changed
                  and not redirects.keys() & {c['incumbent'], c['alternative']}
                  and c['parts'] == [{k:p[k] for k in ('block','start','end','sha256')}
                                     for p in source_parts(c['parts'],blocks)]}
    suggestions = {span_id(flag['parts']):flag['suggested_speaker'] for flag in attribution
                   if flag.get('suggested_speaker') in roles and flag['fragment'] not in changed}
    shared_names = {span_id(flag['parts']):flag['family_report'] for flag in attribution
                    if 'family_report' in flag and flag['fragment'] not in changed}
    for fragment in cast.get('quotation_fragments',[]):
        parts = list(source_parts(fragment['parts'],blocks))
        discovered.append((span_id(parts),parts,fragment.get('speaker'),fragment.get('basis'),
                           fragment.get('candidates',[])))
    reviewed = {}
    authoritative = defaultdict(set)
    units = job['plan']['utterances']
    associated = defaultdict(set)
    reading_ranges = defaultdict(list)
    for unit in units:
        for part in unit['cast'].get('reading_parts',[]):
            reading_ranges[part['block']].append((part['start'],part['end'],unit['id']))
        for part in unit['cast'].get('evidence',[]):
            identity = span_id([part])
            authoritative[identity].add(unit['cast']['speaker'])
            associated[identity].add(unit['id'])
            if unit['cast']['speaker']!=NARRATOR:
                reviewed[identity] = list(source_parts([part],blocks))
    quote_anchors = {span_id([part]) for _,parts,*_ in discovered for part in parts}
    additional = {identity:(parts,None,'source_owned') for identity,parts in reviewed.items()}
    if job['plan']['policy'].get('chapters'):
        # Keep authored lines editable outside the saved render selection.
        manual = defaultdict(list)
        config = job['plan']['policy'].get('full_cast',{})
        for span in config.get('spans',[]) if isinstance(config,dict) else ():
            manual[span['block']].append({**span,'basis':'manual'})
        for speaker,role in config.get('roles',{}).items() if isinstance(config,dict) else ():
            if isinstance(role,dict):
                for span in role.get('displayed_spans',()):
                    manual[span['block']].append({**span,'speaker':speaker,'basis':'displayed_speech'})
        for block_id,block in blocks.items():
            if block_id in reading_ranges:
                continue
            hidden = [span for span in block['locator'].get('inline_semantics',[]) if span['kind']=='hidden']
            for span in (*authored_ownership(block['source'],block['locator']),*manual[block_id]):
                if not 0<=span['start']<span['end']<=len(block['source']) or any(
                    h['source_start']<=span['start'] and span['end']<=h['source_end'] for h in hidden
                ):
                    continue
                parts = list(source_parts([{**span,'block':block_id}],blocks))
                identity = span_id(parts)
                speaker = redirects.get(span['speaker'],span['speaker'])
                additional[identity] = (parts,speaker,span.get('basis','authored'))
                if span.get('basis') in ('manual','displayed_speech'):
                    authoritative[identity].add(speaker)
    discovered.extend((identity,*row,[]) for identity,row in additional.items() if identity not in quote_anchors)
    rank = {identifier:index for index,identifier in enumerate(blocks)}
    readings = {row['block']:(row['spoken'],len(row.get('spoken_prefix','')))
                for row in job['plan']['decisions'] if row['spoken']}
    projections = {}
    discovered.sort(key=lambda row:(rank[row[1][0]['block']],row[1][0]['start']))
    seen = set()
    for identity,parts,provisional,basis,candidates in discovered:
        if identity in seen:
            continue
        seen.add(identity)
        covered = [span_id([part]) for part in parts]
        actual = set().union(*(authoritative[item] for item in covered))
        speaker = next(iter(actual)) if len(actual)==1 else provisional if not actual else None
        hits = set().union(*(associated[item] for item in covered))
        if not hits:
            # An unassigned quote can still have a narrator recording. Locate
            # it by its source range rather than searching for repeated text.
            for part in parts:
                block = part['block']
                if block not in readings or block not in reading_ranges:
                    continue
                spoken,offset = readings[block]
                if block not in projections:
                    projections[block] = SpanProjection(blocks[block]['source'],spoken)
                if span:=projections[block].span(part['start'],part['end']):
                    hits.update(uid for first,last,uid in reading_ranges[block]
                                if first<offset+span[1] and offset+span[0]<last)
        yield {'id':identity,'parts':parts,'speaker':speaker,'basis':basis,'candidates':candidates,
               **({'speaker_challenge':lead} if (lead:=challenges.get(identity))
                  and lead['incumbent']==speaker==provisional and len(actual)<=1
                  and basis!='manual' else {}),
               **({'shared_surname':family} if (family:=shared_names.get(identity)) else {}),
               **({'suggested_speaker':suggestions[identity]}
                  if identity in suggestions and not actual and speaker is None else {}),
               'mixed':len(actual)>1,'utterances':sorted(hits)}


def cast_roles(store, job):
    from .cast_actor import READABLE_REVISIONS
    from .cast_dossier import inspect as dossiers
    from .installation import command

    book(job)
    envelope = dossiers(job,None,lambda uid: command(store.root,'preview',job['id'],'--utterance',uid,'--play'))
    policy = job['plan']['policy'].get('full_cast')
    approvals = accepted_castings(store,job)
    feedback = defaultdict(list)
    for entry in role_feedback(store,job):
        feedback[entry['role']].append(entry)
    examples = {}
    for unit in job['plan']['utterances']:
        if unit['id'] in job.get('clips',{}):
            examples.setdefault(unit['cast']['speaker'], unit['id'])
    for role in envelope['roles']:
        identifier = role['id']
        role['configured_voice'] = selected_role_voice(policy,identifier)
        settings = (policy or {}).get('roles',{}).get(identifier,{})
        role['recast_available'] = (identifier!=NARRATOR
            and (policy or {}).get('analysis',{}).get('actors',{}).get('revision') in READABLE_REVISIONS
            and not (isinstance(settings,dict) and 'displayed_spans' in settings))
        if voice := reference_voice(job,identifier):
            role['saved_voice'] = {'name': voice['name'], 'audio': f'voice/{job["revision"]}/{identifier}.wav'}
            role['saved_voice']['reference_sha256'] = voice['reference_sha256']
            role['casting_accepted'] = casting_accepted(approvals,identifier,voice['reference_sha256'])
        if identifier in examples:
            role['saved_example'] = examples[identifier]
        role['feedback'] = feedback[identifier]
    return envelope


def passage(job, unit):
    return {'id':unit['id'],'text':unit['text'],'speaker':unit['cast']['speaker'],
            'label':unit['cast']['label'],'chapter':unit['chapter'],
            'audio':f'audio/{job["revision"]}/{unit["id"]}.wav'}


def character_snapshot(store, job):
    """Return just the cast and one playable example per role."""
    envelope = cast_roles(store, job)
    recorded = defaultdict(list)
    for unit in job['plan']['utterances']:
        if unit['id'] in job.get('clips',{}):
            recorded[unit['cast']['speaker']].append(unit)
    for role in envelope['roles']:
        if 'saved_voice' not in role:
            continue
        # Prefer a sentence-length example over a first appearance of a word or two.
        candidates = sorted(recorded[role['id']], key=lambda unit: abs(len(unit['text'].split()) - 18))
        for unit in candidates:
            if valid_take(store, job, unit, clip_key(unit, job)):
                role['rendered_sample'] = passage(job, unit)
                break
    return envelope


def snapshot(store, job):
    from .cast import characters
    from .installation import command

    cast = book(job)
    envelope = cast_roles(store, job)
    saved = sorted(path.parent.name for path in (store.root/'voices').glob('*/voice.json')
                   if not path.parent.name.startswith('.'))
    inventory = [{'id':NARRATOR,'label':'Narrator'}]
    inventory.extend({'id':'cast:'+row['id'],'label':row['name']} for row in characters())
    inventory.extend({'id':name,'label':name} for name in saved)
    rows = [passage(job, unit) for unit in job['plan']['utterances']]
    disputes = list(targets(job))
    disputes.sort(key=lambda row:('speaker_challenge' not in row and 'suggested_speaker' not in row,
                                  row['speaker'] not in (None,NARRATOR),-len(row['candidates'])))
    return {**envelope,'plan_sha256':job['plan']['plan_sha256'],'inventory':inventory,
            'passages':rows,'occurrences':disputes,'allocation':cast.get('voice_allocation'),
            'resume':command(store.root,'resume',job['id'])}


def replace_spans(existing, parts, speaker, reason, blocks):
    """Replace only the selected interval and retain neighboring manual edits."""
    for part in parts:
        block,start,end = part['block'],part['start'],part['end']
        kept = []
        for span in existing:
            old_start,old_end = span['start'],span['end']
            if span['block']!=block or end<=old_start or old_end<=start:
                kept.append(span)
                continue
            for left,right in ((old_start,min(start,old_end)),(max(end,old_start),old_end)):
                if left<right:
                    kept.append({**span,'start':left,'end':right,'expected_source_sha256':
                                 digest(blocks[block]['source'][left:right].encode())})
        if speaker is not None:
            kept.append({'block':block,'start':start,'end':end,'speaker':speaker,'reason':reason,
                         'expected_source_sha256':part['sha256']})
        existing = kept
    return existing


def edited_recipe(job, operation, *, store=None):
    cast = book(job)
    recipe = export_assignments(job)
    if not isinstance(operation,dict):
        raise Error('cast_operation','Supply a cast edit as a JSON object.')
    action = operation.get('action')
    role = operation.get('role')
    available = {row['id'] for row in cast['roles']}-{NARRATOR}
    displayed = {identifier for identifier,row in recipe['roles'].items() if 'displayed_spans' in row}
    fields = {'label','voice','brief'}
    if action=='role':
        edits = {field:operation[field] for field in fields if field in operation}
        if not isinstance(role,str) or role not in available or not edits:
            raise Error('cast_operation','Choose a speaking role and enter a voice, label or brief.')
        if set(operation)-{'action','role',*fields}:
            raise Error('cast_operation','This role edit contains unsupported fields.')
        updated = {**recipe['roles'][role],**edits}
        if 'brief' in edits and edits['brief']=='':
            updated.pop('brief')
        if edits.get('voice')=='':
            updated.pop('voice')
        recipe['roles'][role] = updated
    elif action=='recast':
        from .cast_recast import edit

        feedback = ([row for row in role_comments(store,job) if row.get('role')==role]
                    if store is not None else ())
        recipe = edit(job,recipe,operation,feedback=feedback)
    elif action=='series':
        from .cast_series import pin

        if store is None or set(operation)!={'action','role','from_job','from_role'} or not all(
            isinstance(operation[field],str) and operation[field] for field in ('role','from_job','from_role')
        ) or role not in available or operation['from_job']==job['id']:
            raise Error('cast_operation','Choose a role in this edition and a source role from another saved book.')
        source = store.get(operation['from_job'])
        recipe['roles'][role]['voice'] = pin(store,source,operation['from_role'])
    elif action=='merge':
        target = operation.get('into')
        if (operation.keys()!={'action','role','into'} or not isinstance(role,str) or not isinstance(target,str)
                or role==target or role not in available or target not in available):
            raise Error('cast_operation','Choose two distinct speaking roles from this edition.')
        if displayed.intersection((role,target)):
            raise Error('cast_operation','Reassign the displayed source passages separately to change their role.')
        recipe['role_merges'] = {**recipe.get('role_merges',{}),role:target}
    elif action in ('reassign','split'):
        allowed = {'action','role','occurrence','reason'} | (fields if action=='split' else set())
        if operation.keys()-allowed:
            raise Error('cast_operation','This source edit contains unsupported fields.')
        target = next((row for row in targets(job) if row['id']==operation.get('occurrence')),None)
        reason = operation.get('reason')
        if target is None or not isinstance(reason,str) or not reason.strip():
            raise Error('cast_operation','Choose a printed occurrence and enter a reason.')
        if action=='split':
            label = operation.get('label')
            if not isinstance(label,str) or not label.strip():
                raise Error('cast_operation','Name the new speaking role.')
            speaker = 'character:'+key([cast['source_sha256'],target['id'],'editor-split',label])[:24]
            if speaker in recipe['roles']:
                raise Error('cast_operation','This split role is already present.')
            prior = recipe['roles'].get(target['speaker'],{})
            inherited = prior.get('voice',NARRATOR)
            binding = job.get('cast_voices',{}).get(target['speaker'])
            if requires_direct_selection({},speaker,inherited,binding):
                inherited = NARRATOR
            recipe['roles'][speaker] = {'label':label,'voice':operation.get('voice',inherited)}
            if 'brief' in operation:
                recipe['roles'][speaker]['brief'] = operation['brief']
        elif isinstance(role,str) and (role==NARRATOR or role in available):
            speaker = role
        else:
            raise Error('cast_operation','Choose the corrected speaker.')
        blocks = block_map(job)
        parts = target['parts']
        for identifier in displayed:
            fields = recipe['roles'][identifier]
            replacements = replace_spans(fields['displayed_spans'],parts,
                                         speaker if identifier==speaker else None,reason,blocks)
            fields['displayed_spans'] = [{name:value for name,value in row.items() if name!='speaker'}
                                         for row in replacements]
        recipe['spans'] = replace_spans(recipe.get('spans',[]),parts,
                                        None if speaker in displayed else speaker,reason,blocks)
    else:
        raise Error('cast_operation','Choose a role edit, recast, source reassignment, role merge, role split, or series link.')
    return recipe


def changes(before, after, recipe, *, reference_refresh=()):
    def describe(job, unit):
        voice = effective_voice(job,unit)
        return {'utterance':unit['id'],'speaker':unit['cast']['speaker'],'label':unit['cast']['label'],
                'text':unit['text'],'chapter':unit['chapter'],'voice':voice['name'] if voice else None,
                'request':clip_key(unit,job)}

    prior = defaultdict(deque)
    for unit in before['plan']['utterances']:
        identity = key(unit['cast'].get('reading_parts') or unit['sources'])
        prior[identity].append(describe(before,unit))
    affected = []
    reused = 0
    for unit in after['plan']['utterances']:
        identity = key(unit['cast'].get('reading_parts') or unit['sources'])
        previous = prior[identity].popleft() if prior[identity] else None
        current = describe(after,unit)
        if current['speaker'] in reference_refresh:
            current.update(voice=current['label'],request=None,reference_pending=True)
        if previous is not None:
            same = previous['request']==current['request']
            reused += same
            if {k:v for k,v in previous.items() if k!='utterance'}=={
                    k:v for k,v in current.items() if k!='utterance'}:
                continue
        affected.append({'before':previous,'after':current})
    affected.extend({'before':row,'after':None} for remaining in prior.values() for row in remaining)
    return {'schema_version':1,'job':before['id'],'revision':before['revision'],
            'preview_sha256':key([before['revision'],before['plan']['plan_sha256'],recipe,
                                  after['plan']['plan_sha256'],affected]),
            'affected':affected,'same_requests':reused,
            **({'cast_dossier_refresh':refresh} if (refresh:=after.get('cast_dossier_refresh')) else {}),
            'total_requests':len(after['plan']['utterances']),'cast_file':recipe}


def preview(store, jid, revision, operation):
    if type(revision) is not int:
        raise Error('cast_operation','Supply the saved job revision.')
    job = store.get(jid)
    check_revision(job,revision)
    recipe = edited_recipe(job,operation,store=store)
    return repair(store,jid,cast_policy=recipe,expect_revision=revision,cast_preview=True,cast_operation=operation)


def apply(store, jid, revision, operation, approval):
    if type(revision) is not int or not isinstance(approval,str):
        raise Error('cast_operation','Preview the exact change before applying it.')
    job = store.get(jid)
    check_revision(job,revision)
    recipe = edited_recipe(job,operation,store=store)
    return repair(store,jid,cast_policy=recipe,expect_revision=revision,expected_cast_preview=approval,
                  cast_operation=operation)
