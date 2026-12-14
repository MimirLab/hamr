"""Synthesize and verify the conditioning recording for a book's automatic actors."""
from collections import defaultdict
from contextlib import ExitStack
from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import wave

from . import qa_cache
from .backend import validate_pcm
from .core import Error, RATE, atomic, digest, fault, key, loadjson, writejson
from .speech_compare import comparison_tokens, residual_edits


REVISION = 1
TRANSCRIPT_REVIEW = 3
DETERMINERS = {'a','an','the','this','that'}
SCRIPT_OPENING = 'The window is open. We can talk when the others arrive.'
SCRIPT = SCRIPT_OPENING + ' Bring the small wooden chair over here and close the door behind you.'
VERIFIED_PREFIX = 'verified_sentence_prefix'
SEEDS = (42, 43)
SIGNAL_REJECTIONS = {'invalid_pcm', 'take_duration', 'silent_take', 'clipped_take', 'take_pacing',
                     'cast_reference_duration'}


def automatic(job, role):
    """Deferrals and repairs must honor every explicit casting constraint."""
    from .full_cast import requires_direct_selection, saved_voice_palette, selected_role_voice

    policy = job['plan']['policy'].get('full_cast', {})
    if job['plan'].get('full_cast',{}).get('identity_revision',0)>=17:
        return role!='narrator' and not selected_role_voice(policy,role)
    authored = job['document'].get('metadata', {}).get('authored_speakers', [])
    palette = saved_voice_palette(policy.get('palette')) if isinstance(policy,dict) else None
    return (role != 'narrator'
            and palette is None
            and not selected_role_voice(policy,role)
            and not any(entry['id']==role and entry.get('voice')
                        and not requires_direct_selection(policy,role,entry['voice']) for entry in authored))


def proposed(job, role):
    from .cast_actor import EDITORIAL_ACCENT

    proposal = job['plan'].get('full_cast', {}).get('dossiers', {}).get(role, {}).get('actor_proposal', {})
    if proposal.get('status')!='proposed':
        return None
    # A saved plan can still be awaiting its first reference recording.
    if proposal.get('profile',{}).get('accent_authority')=='editorial':
        direction = proposal['reference_direction'].replace(' ' + EDITORIAL_ACCENT, '', 1)
        if direction!=proposal['reference_direction']:
            return {**proposal,'reference_direction':direction}
    return proposal


def stale_roles(job):
    """Find automatic speakers that need a fresh design before using the narrator binding."""
    cast = job['plan'].get('full_cast',{})
    dossiers = cast.get('dossiers',{})
    speaking = {unit['cast']['speaker'] for unit in job['plan']['utterances'] if 'cast' in unit}
    narrator = (job.get('voice') or {}).get('reference_sha256')
    voices = job.get('cast_voices',{})
    return sorted(role for role in speaking
                  if dossiers.get(role,{}).get('actor_proposal',{}).get('status')=='needs_refresh'
                  and automatic(job,role)
                  and (voices.get(role) or {}).get('reference_sha256') in (None,narrator))


def casting_readiness(plan, job=None):
    """Count speaking roles only. An unbound plan can only predict pending choices."""
    pending = stale_roles(job if job is not None else {'plan':plan})
    policy = plan.get('policy',{}).get('full_cast')
    return {'pending_roles':pending, 'count':len(pending), 'preview':job is None,
            'has_analysis':isinstance(policy,dict) and bool(policy.get('analysis'))}


def require_current_actors(job):
    if stale_roles(job):
        raise Error('cast_actor_refresh', 'Some character voice designs need to be refreshed.',
                    'Resume the book to refresh the character voices before rendering.')


def discard_edited_references(job, prior_cast):
    """Release only automatic bindings explicitly redirected by a role brief."""
    previous = {role['id']:role.get('brief','') for role in prior_cast.get('roles',())}
    refreshed = set()
    for role in job['plan'].get('full_cast',{}).get('roles',()):
        identifier = role['id']
        if (identifier in previous and previous[identifier]!=role.get('brief','')
                and automatic(job,identifier)):
            job.get('actor_references',{}).pop(identifier,None)
            job.get('cast_voices',{}).pop(identifier,None)
            job.get('cast_voice_selections',{}).pop(identifier,None)
            refreshed.add(identifier)
    return refreshed


def refresh_actor_references(job, prior_cast, rendered_roles, *, unrecorded_only=False):
    """Preserve voice allocations across a neighbor's dossier refresh."""
    if not (cast := job['plan'].get('full_cast')):
        return
    direction_fields = ('reference_direction','reference_guidance','reference_pitch_open')
    retained = {}
    for role,record in tuple(job.get('actor_references',{}).items()):
        if record['status']!='verified' or not automatic(job,role):
            continue
        previous = prior_cast.get('dossiers',{}).get(role,{}).get('actor_proposal',{})
        current = proposed(job,role)
        if unrecorded_only:
            if previous.get('status')=='proposed':
                retained[role]=(previous,(record.get('take') or {}).get('seed'))
            continue
        direction_changed = current and any(previous.get(field)!=current.get(field) for field in direction_fields)
        if direction_changed and role not in rendered_roles:
            job['actor_references'].pop(role)
            job.get('cast_voices',{}).pop(role,None)
            job.get('cast_voice_selections',{}).pop(role,None)
            continue
        if previous.get('status')!='proposed':
            continue
        retained[role] = (previous,(record.get('take') or {}).get('seed'))
        if current and not direction_changed and (
                previous.get('reference_seed_offset',0)!=current.get('reference_seed_offset',0)):
            proposal = cast['dossiers'][role]['actor_proposal']
            restore_seed_allocation(proposal,previous)
    # A pending neighbor must not reshuffle an unchanged actor that has not yet
    # recorded a reference. Reserve its already planned allocation as well.
    for role,dossier in prior_cast.get('dossiers',{}).items():
        previous=dossier.get('actor_proposal',{})
        current=proposed(job,role)
        if (role in retained or not automatic(job,role) or previous.get('status')!='proposed' or not current
                or any(previous.get(field)!=current.get(field) for field in direction_fields)):
            continue
        old,new=previous['input_sha256'],current['input_sha256']
        base=seed_allocation_base(previous)
        same=(old==new or isinstance(base,str) and base==seed_allocation_base(current)
              or key([new,previous.get('reference_seed_offset',0)])==old
              or key([old,current.get('reference_seed_offset',0)])==new)
        if same:
            restore_seed_allocation(cast['dossiers'][role]['actor_proposal'],previous)
            retained[role]=(previous,None)
    if retained:
        separate_identical_directions(cast['dossiers'],{row['id']:row for row in cast['roles']},retained=retained)


def seed_allocation_base(proposal):
    allocation=proposal.get('reference_seed_allocation')
    if allocation is None:
        return proposal['input_sha256']
    if (isinstance(allocation,dict) and set(allocation)=={'base_sha256','offset'}
            and allocation['offset']==proposal.get('reference_seed_offset',0)
            and key([allocation['base_sha256'],allocation['offset']])==proposal['input_sha256']):
        return allocation['base_sha256']
    return None


def restore_seed_allocation(current,previous):
    for field in ('reference_seed_offset','reference_seed_allocation'):
        if field in previous:
            current[field]=deepcopy(previous[field])
        else:
            current.pop(field,None)
    current['input_sha256']=previous['input_sha256']


def pending(job, only=None):
    from .full_cast import requires_direct_selection

    records = job.get('actor_references', {})
    existing = {role for role,row in records.items()
                if row['status']=='verified' or row.get('transcript_review')==TRANSCRIPT_REVIEW}
    roles = {unit['cast']['speaker'] for unit in job['plan']['utterances'] if 'cast' in unit}
    designs = {role:proposal for role in sorted(roles)
               if (only is None or role in only) and automatic(job,role) and (proposal:=proposed(job,role))}
    recorded = {unit['cast']['speaker'] for unit in job['plan']['utterances']
                if 'cast' in unit and unit['id'] in job.get('clips', {})}
    if job.get('status')!='ready':
        policy = job['plan']['policy'].get('full_cast',{})
        recorded = {role for role in recorded if not requires_direct_selection(
            policy,role,job.get('cast_voice_selections',{}).get(role),job.get('cast_voices',{}).get(role))}
        recorded = {role for role in recorded if not (
            job.get('cast_voice_selections',{}).get(role)=='narrator'
            and designs.get(role,{}).get('method')=='editorial_baseline')}
        failed = {role:proposal for role,proposal in designs.items()
                  if (previous:=records.get(role,{})).get('status')=='palette_fallback' and previous.get('recipe_sha256')}
        if failed and (backend:=job.get('backend')):
            _,_,recipes = reference_recipes(backend,failed)
            changed = {role for role,recipe in recipes.items() if records[role]['recipe_sha256']!=recipe}
            # A failed recipe does not own the role. Keep the old references
            # and audio in their caches while the new recipe is checked.
            existing.difference_update(changed)
            recorded.difference_update(changed)
    return {role:proposal for role,proposal in designs.items() if role not in recorded and role not in existing}


def separate_identical_directions(dossiers, roles, *, retained=None):
    """Allocate separate seeds while reserving the ones bound to verified voices."""
    retained = retained or {}

    def direction(proposal):
        return proposal['reference_direction'],proposal.get('reference_guidance',1)

    def seeds(proposal):
        return {seed+proposal.get('reference_seed_offset',0) for seed in SEEDS}

    held = defaultdict(set)
    for previous,take_seed in retained.values():
        pool = held[direction(previous)]
        pool.update(seeds(previous))
        if type(take_seed) is int:
            pool.add(take_seed)

    groups = defaultdict(list)
    for role,dossier in sorted(dossiers.items()):
        proposal = dossier.get('actor_proposal',{})
        if (role not in retained and role!='narrator' and dossier.get('spoken_words') and not roles[role].get('voice')
                and proposal.get('status')=='proposed'):
            groups[direction(proposal)].append(proposal)
    for group_direction,group in groups.items():
        selected = set(held.get(group_direction,()))
        if len(group)<2 and not selected:
            continue
        reserved = selected | set().union(*(seeds(proposal) for proposal in group))
        for proposal in group:
            choices = seeds(proposal)
            if choices & selected:
                offset = max(reserved)-min(SEEDS)+1
                base=seed_allocation_base(proposal)
                if not isinstance(base,str):
                    raise Error('cast_analysis_receipt','A character reference seed allocation is invalid.')
                proposal['reference_seed_offset'] = offset
                proposal['reference_seed_allocation']={'base_sha256':base,'offset':offset}
                proposal['input_sha256'] = key([base,offset])
                choices = seeds(proposal)
                reserved.update(choices)
            selected.update(choices)


def reference_recipes(backend, designs):
    settings = {role:{'cfg_scale':proposal['reference_guidance'],'parallel':1}
                for role,proposal in designs.items() if proposal.get('reference_guidance',1)!=1}
    streams = backend.get('settings',{})
    serial = backend
    if settings and streams.get('parallel',1)!=1:
        serial = {**backend,'settings':{**streams,'parallel':1}}
    recipes = {role:key([REVISION,role,serial if role in settings else backend,
                         proposal['input_sha256'],proposal['reference_direction'],SCRIPT,
                         *([settings[role]] if role in settings else [])])
               for role,proposal in designs.items()}
    return serial,settings,recipes


def actor_report(record):
    if record['status']=='verified':
        verification=record.get('transcript_verification')
        return {'status':'verified','name':record['voice']['name'],
                'reference_sha256':record['voice']['reference_sha256'],
                **({'reference_settings':record['reference_settings']} if 'reference_settings' in record else {}),
                **({'transcript_verification':verification}
                   if verification in ('consensus_determiner',VERIFIED_PREFIX) else {})}
    return {'status':'palette_fallback','reason':record['reason']}


def request_report(record, reference_sha256):
    take = record.get('take',{})
    if not isinstance(take,dict) or not reference_sha256 or take.get('wav_sha256')!=reference_sha256:
        return {'status':'unavailable'}
    if 'request' not in take and 'request_sha256' not in take:
        return {'status':'not_recorded'}
    request = take.get('request')
    if not isinstance(request,dict) or key(request)!=take.get('request_sha256'):
        return {'status':'unavailable'}
    fields = request.get('fields')
    if not isinstance(fields,dict) or not isinstance(fields.get('instruction'),str):
        return {'status':'unavailable'}
    return {'status':'recorded','instruction':fields['instruction'],
            'seed':fields.get('seed'),'guidance':fields.get('cfg_scale'),
            'device':take.get('actual_device'),'request_sha256':take['request_sha256']}


def owned_dir(path):
    if path.is_symlink() or path.is_junction() or path.exists() and not path.is_dir():
        raise Error('unsafe_path','An actor reference must have an owned job directory.')
    path.mkdir(exist_ok=True, mode=0o700)
    return path


def owned_file(path):
    if path.is_symlink() or path.is_junction() or path.exists() and not path.is_file():
        raise Error('unsafe_path','An actor reference must use an owned regular file.')
    return path


def wav_bytes(pcm):
    file = BytesIO()
    with wave.open(file,'wb') as output:
        output.setparams((1,2,RATE,0,'NONE','not compressed'))
        output.writeframes(pcm)
    return file.getvalue()


def read_take(path, receipt):
    owned_file(path)
    if (('request' in receipt or 'request_sha256' in receipt)
            and (not isinstance(receipt.get('request'),dict)
                 or key(receipt['request'])!=receipt.get('request_sha256'))):
        raise ValueError('Actor reference synthesis request digest mismatch')
    if path.stat().st_size>60*RATE+256:
        raise ValueError('Oversized reference WAV')
    content = path.read_bytes()
    if digest(content)!=receipt['wav_sha256']:
        raise ValueError('Actor reference digest mismatch')
    with wave.open(BytesIO(content),'rb') as audio:
        if (audio.getnchannels(),audio.getsampwidth(),audio.getframerate()) != (1,2,RATE):
            raise ValueError('Actor reference WAV format')
        data=audio.readframes(audio.getnframes())
    if len(data)!=receipt['samples']*2 or digest(data)!=receipt['pcm_sha256']:
        raise ValueError('Actor reference PCM digest mismatch')
    return data


def reference_fields(proposal, seed):
    return {'instruction':proposal['reference_direction'],'text':SCRIPT,'seed':str(seed),
            'cfg_scale':format(proposal.get('reference_guidance',1),'g')}


def saved_take(directory, seed, expected, reference_sha256=None):
    path = owned_file(directory/f'{seed}.wav')
    receipt = loadjson(owned_file(directory/f'{seed}.json'))
    if receipt['seed']!=seed:
        raise ValueError('Wrong reference seed')
    if receipt.get('error'):
        return receipt,None
    if not request_matches(receipt,expected,reference_sha256):
        raise ValueError('Saved actor audio was generated with a different or unrecorded request')
    read_take(path,receipt)
    return receipt,path


def candidate(directory, seed, synthesize, expected, *, reference_sha256=None, minimum=2):
    try:
        return saved_take(directory,seed,expected,reference_sha256)
    except (FileNotFoundError, ValueError, TypeError, KeyError, wave.Error, EOFError):
        pass

    path = owned_file(directory/f'{seed}.wav')
    stamp = owned_file(directory/f'{seed}.json')
    try:
        data,synthesis = synthesize()
        require_request(directory,synthesis,seed,expected,reference_sha256)
        data,check = validate_pcm(data,expected['text'])
        if not minimum <= check['seconds'] <= 30:
            raise Error('cast_reference_duration','Casting audio has a duration outside the expected range.')
    except Error as error:
        if error.code not in SIGNAL_REJECTIONS:
            raise
        receipt = {'seed':seed,'error':error.code}
        writejson(stamp,receipt)
        return receipt,None
    wav = wav_bytes(data)
    receipt = {'seed':seed,'seconds':check['seconds'],'samples':check['samples'],
               'wav_sha256':digest(wav),'pcm_sha256':check['sha256']}
    receipt.update({field:synthesis[field] for field in
                    ('request','request_sha256','actual_device','completion') if field in synthesis})
    atomic(path,wav)
    writejson(stamp,receipt)
    fault('after_cast_reference_take')
    return receipt,path


def verify(python, model, roles, takes, scratch, expected=SCRIPT):
    if not roles:
        return {}
    from .qa_cache import observer_identity
    identity = key(observer_identity(python,model,Path(__file__).with_name('qa_worker.py')))
    checked = {}
    for start in range(0,len(roles),16):
        batch = roles[start:start+16]
        inputs = []
        for role in batch:
            receipt,path = takes[role]
            pcm = scratch/(key(role)+'.pcm')
            atomic(pcm,read_take(path,receipt))
            inputs.append({'utterance':role,'path':str(pcm)})
        for role,row in zip(batch,qa_cache.recognize(python,model,inputs),strict=True):
            heard = qa_cache.audible_text(row,takes[role][0]['seconds'])
            checked[role] = {'observer_sha256':identity,'text':heard,
                             'matched':comparison_tokens(heard)==comparison_tokens(expected)}
    return checked


def reference_observations(store, python, model, second_model, takes, *, expected=SCRIPT, confirm_all=False):
    roles = [role for role,(_,path) in takes.items() if path is not None]
    if not roles:
        return {}
    with TemporaryDirectory(dir=store.root/'runtime',prefix='cast-reference-check-') as folder:
        primary = verify(python,model,roles,takes,Path(folder),expected)
        disputed = roles if confirm_all else [role for role in roles if not primary[role]['matched']]
        secondary = verify(python,second_model,disputed,takes,Path(folder),expected) if second_model is not None else {}
    return {role:[primary[role]]+([secondary[role]] if role in secondary else []) for role in roles}


def request_matches(trace, expected, reference_sha256):
    request = trace.get('request')
    fields = request.get('fields') if isinstance(request,dict) else None
    return (isinstance(fields,dict) and trace.get('request_sha256')==key(request)
            and request.get('reference_audio_sha256')==reference_sha256
            and all(fields.get(field)==value for field,value in expected.items()))


def require_request(directory, trace, seed, expected, reference_sha256):
    if request_matches(trace,expected,reference_sha256):
        return
    report = directory/f'{seed}-request-mismatch.json'
    writejson(report,{'expected':expected,'expected_reference_sha256':reference_sha256,
                      'actual':trace.get('request'),'request_sha256':trace.get('request_sha256')})
    raise Error('cast_reference_request','The Breeze receipt did not confirm the request used during actor preparation.',
                f'Inspect {report}, then resume.')


def verified_transcript(evidence):
    """Keep the audio's words if two independent checkers agree on one neutral substitution."""
    reference=comparison_tokens(SCRIPT)
    hearings=[comparison_tokens(check['text']) for check in evidence]
    if reference in hearings:
        return SCRIPT,'script'
    if (len(hearings)!=2 or hearings[0]!=hearings[1]
            or evidence[0]['observer_sha256']==evidence[1]['observer_sha256']):
        return None
    edits=residual_edits(reference,hearings[0])
    if len(edits)!=1:
        return None
    edit,=edits
    if (edit['operation']!='replace' or len(edit['expected'])!=1 or len(edit['observed'])!=1
            or not set(edit['expected']+edit['observed'])<=DETERMINERS):
        return None
    return ' '.join(evidence[0]['text'].split()),'consensus_determiner'


def both_read(evidence, expected):
    return (len(evidence)==2 and evidence[0]['observer_sha256']!=evidence[1]['observer_sha256']
            and all(comparison_tokens(row['text'])==expected for row in evidence))


def prefix_cuts(pcm):
    """Find quiet interior boundaries for a bounded check of complete sentences."""
    import numpy as np

    samples = np.frombuffer(pcm,dtype='<i2').astype(np.int32)
    quiet = np.abs(samples)<=round(32768*10**(-38/20))
    edges = np.flatnonzero(np.diff(np.pad(quiet,(1,1))))
    gaps = [(int(start),int(end)) for start,end in zip(edges[::2],edges[1::2],strict=True)
            if start>=2*RATE and end-start>=RATE*.1 and end<=len(samples)-RATE//2]
    gaps.sort(key=lambda gap:gap[1]-gap[0],reverse=True)
    return [start+min((end-start)//2,round(RATE*.16)) for start,end in gaps[:4]]


def recover_reference_prefix(store, directory, attempts, python, model, second_model, used):
    if second_model is None:
        return None
    expected = comparison_tokens(SCRIPT_OPENING)
    missing_ending = comparison_tokens(SCRIPT)[:-1]
    for attempt in reversed(attempts):
        full_readings = attempt['observations']
        if attempt.get('rejection') or not both_read(full_readings,missing_ending):
            continue
        full = {name:value for name,value in attempt.items() if name!='observations'}
        seed = full['seed']
        pcm = read_take(directory/f'{seed}.wav',full)
        with TemporaryDirectory(dir=store.root/'runtime',prefix='cast-prefix-check-') as folder:
            candidates = {}
            for cut in prefix_cuts(pcm):
                head = pcm[:cut*2]
                try:
                    _,signal = validate_pcm(head,SCRIPT_OPENING)
                except Error as error:
                    if error.code not in SIGNAL_REJECTIONS:
                        raise
                    continue
                wav = wav_bytes(head)
                if (wave_sha:=digest(wav)) in used:
                    continue
                path = Path(folder)/f'{cut}.wav'
                atomic(path,wav)
                take = {**full,'samples':cut,'seconds':signal['seconds'],
                        'pcm_sha256':signal['sha256'],'wav_sha256':wave_sha}
                candidates[str(cut)] = take,path
            verified = reference_observations(store,python,model,second_model,candidates,
                                              expected=SCRIPT_OPENING,confirm_all=True)
            for identifier,(take,path) in candidates.items():
                if not both_read(verified[identifier],expected):
                    continue
                saved = owned_file(directory/f'{seed}-prefix.wav')
                atomic(saved,path.read_bytes())
                return take,saved,verified[identifier],{'take':full,'observations':full_readings}
    return None


def read_reference(directory, role, recipe, settings, proposal):
    row = loadjson(owned_file(directory/'verified.json'))
    if (row['recipe_sha256']!=recipe or row['role']!=role or row.get('reference_settings')!=settings):
        raise ValueError('Wrong casting recipe')
    if row['status']=='verified':
        voice = row['voice']
        receipt = row['take']
        seed = receipt['seed']
        take = directory/f'{seed}.wav'
        verified = verified_transcript(row['observations'])
        seeds = {choice+proposal.get('reference_seed_offset',0) for choice in SEEDS}
        expected = reference_fields(proposal,seed)
        if row.get('transcript_verification')==VERIFIED_PREFIX:
            parent = row['prefix_source']
            full = read_take(take,parent['take'])
            take = directory/f'{seed}-prefix.wav'
            if (parent['take']['seed']!=seed or not request_matches(parent['take'],expected,None)
                    or not both_read(parent['observations'],comparison_tokens(SCRIPT)[:-1])
                    or not both_read(row['observations'],comparison_tokens(SCRIPT_OPENING))
                    or receipt['samples'] not in prefix_cuts(full)
                    or read_take(take,receipt)!=full[:receipt['samples']*2]):
                raise ValueError('Invalid derived actor reference')
            verified = SCRIPT_OPENING,VERIFIED_PREFIX
        if (seed not in seeds or not request_matches(receipt,expected,None)
                or receipt['wav_sha256']!=voice['reference_sha256'] or str(take)!=voice['reference']
                or verified!=(voice['transcript'],row.get('transcript_verification','script'))):
            raise ValueError('Incomplete voice provenance')
        read_take(take,receipt)
    elif row['status']!='palette_fallback' or row.get('transcript_review')!=TRANSCRIPT_REVIEW:
        raise ValueError('Unknown or outdated casting result')
    return row


def reference_recording(voice):
    """Identify the same 24 kHz mono samples even in a WAV with different tags."""
    try:
        path = Path(voice['reference'])
        if not path.is_file():
            return voice['reference_sha256']
        with wave.open(str(path),'rb') as audio:
            frames = audio.getnframes()
            if (audio.getnchannels(),audio.getsampwidth(),audio.getframerate())==(1,2,RATE) and 2*RATE<=frames<=30*RATE:
                pcm = audio.readframes(frames)
                if len(pcm)==2*frames:
                    return digest(wav_bytes(pcm))
    except (OSError, ValueError, TypeError, KeyError, wave.Error, EOFError):
        pass
    return voice['reference_sha256']


def occupied_references(job, replacing=()):
    """Protect the selected narrator, pinned roles and committed actor references."""
    occupied = {row['voice']['reference_sha256'] for row in job.get('actor_references',{}).values()
                if row['status']=='verified'}
    selected = [voice for role,voice in job.get('cast_voices',{}).items() if voice and role not in replacing]
    if voice:=job.get('voice'):
        selected.append(voice)
    for voice in selected:
        if voice['reference_sha256'] not in occupied:
            occupied.update((voice['reference_sha256'],reference_recording(voice)))
    return occupied


def saved_progress(store, job):
    """Report the current plan's committed reference files without starting a worker."""
    root = store.path(job)/'actor-references'
    if root.is_symlink() or root.is_junction() or not root.is_dir() or not job.get('backend'):
        return None
    designs = pending(job)
    if not designs:
        return None
    _,settings,recipes = reference_recipes(job['backend'],designs)
    used = occupied_references(job,designs)
    found = False
    attempted = recorded = verified = fallbacks = 0
    unusable = (OSError,ValueError,TypeError,KeyError,wave.Error,EOFError,Error)
    for role,recipe in recipes.items():
        directory = root/recipe
        if directory.is_symlink() or directory.is_junction() or not directory.is_dir():
            continue
        found = True
        try:
            saved = read_reference(directory,role,recipe,settings.get(role),designs[role])
        except unusable:
            saved = None
        if saved:
            if saved['status']=='verified':
                attempted += 1
                recorded += 1
                reference = saved['voice']['reference_sha256']
                if reference not in used:
                    used.add(reference)
                    verified += 1
                continue
            fallbacks += 1
        committed = []
        for choice in SEEDS:
            seed = choice+designs[role].get('reference_seed_offset',0)
            try:
                _,path = saved_take(directory,seed,reference_fields(designs[role],seed))
                committed.append(path is not None)
            except unusable:
                pass
        attempted += bool(committed)
        recorded += any(committed)
    if found:
        return {'total_roles':len(designs),'attempted_roles':attempted,'recorded_roles':recorded,
                'verified_roles':verified,'fallback_roles':fallbacks}
    return None


def prepare(store,job,python,model,second_model,engine_factory,*,only=None,guard=None):
    """Commit exact takes to job scratch while the caller owns the model lane."""
    designs = pending(job,only)
    if not designs:
        return False
    guard = guard or (lambda: None)
    root = owned_dir(store.path(job)/'actor-references')
    labels = {role['id']:role['label'] for role in job['plan']['full_cast']['roles']}
    records = job.setdefault('actor_references',{})
    backend = job['backend']
    eligible = dict(designs)
    serial,reference_settings,recipes = reference_recipes(backend,designs)
    cache = {role:owned_dir(root/recipe) for role,recipe in recipes.items()}
    used = occupied_references(job,designs)
    for role in tuple(designs):
        try:
            row=read_reference(cache[role],role,recipes[role],reference_settings.get(role),eligible[role])
            if row['status']=='verified':
                reference = row['voice']['reference_sha256']
                if reference in used:
                    continue
                used.add(reference)
        except (FileNotFoundError, ValueError, TypeError, KeyError, wave.Error, EOFError):
            continue
        records[role]=row
        del designs[role]

    def backend_groups(roles):
        if serial is backend:
            return [(backend,list(roles))]
        return [(backend,[role for role in roles if role not in reference_settings]),
                (serial,[role for role in roles if role in reference_settings])]

    def synthesize(engine, role, take_seed):
        style = eligible[role]['reference_direction']
        controls = {'cfg_scale':reference_settings[role]['cfg_scale']} if role in reference_settings else {}
        return engine.speech(SCRIPT,instruction=style,seed=take_seed,**controls)

    history={role:[] for role in designs}

    def commit(role, receipt, path, evidence, transcript, method, ancestry=None):
        used.add(receipt['wav_sha256'])
        row = {'role':role,'status':'verified','recipe_sha256':recipes[role],'take':receipt,
               'observations':evidence,'transcript_review':TRANSCRIPT_REVIEW,
               **({'reference_settings':reference_settings[role]} if role in reference_settings else {}),
               **({'prefix_source':ancestry} if ancestry else {}),
               'transcript_verification':method,'voice':{'origin':'book_actor','name':labels[role],
                   'reference':str(path),'reference_sha256':receipt['wav_sha256'],
                   'transcript':transcript,'seconds':receipt['seconds']}}
        writejson(cache[role]/'verified.json',row)
        records[role] = row
        del designs[role]
        fault('after_cast_reference_verified')

    for seed in SEEDS:
        if not designs:
            break
        takes={}
        # Stronger guidance needs one stream. Switch engines only when the
        # book's usual stream count differs, and release each before the next.
        for effective,roles in backend_groups(designs):
            with ExitStack() as stack:
                engine=None
                def generate(role, take_seed):
                    nonlocal engine
                    if engine is None:
                        engine=stack.enter_context(engine_factory(store,effective))
                    return synthesize(engine,role,take_seed)
                for role in roles:
                    guard()
                    take_seed = seed+designs[role].get('reference_seed_offset',0)
                    takes[role]=candidate(cache[role],take_seed,lambda: generate(role,take_seed),
                                          reference_fields(designs[role],take_seed))
        guard()
        # The engine is closed while the independent speech workers hold memory.
        distinct = {role:take for role,take in takes.items() if take[1] and take[0]['wav_sha256'] not in used}
        observations = reference_observations(store,python,model,second_model,distinct)
        guard()
        for role,(receipt,path) in takes.items():
            evidence=observations.get(role,[])
            duplicate = receipt.get('wav_sha256') in used
            history[role].append({**receipt,'observations':evidence,
                                  **({'rejection':'reference_in_use'} if duplicate else {})})
            if duplicate or (verified:=verified_transcript(evidence)) is None:
                continue
            commit(role,receipt,path,evidence,*verified)

    for role in tuple(designs):
        guard()
        recovered = recover_reference_prefix(store,cache[role],history[role],python,model,second_model,used)
        if recovered:
            take,path,evidence,parent = recovered
            guard()
            commit(role,take,path,evidence,SCRIPT_OPENING,VERIFIED_PREFIX,parent)
            continue
        row={'role':role,'status':'palette_fallback','recipe_sha256':recipes[role],
             'transcript_review':TRANSCRIPT_REVIEW,
             **({'reference_settings':reference_settings[role]} if role in reference_settings else {}),
             'reason':'The designed reference could not be verified as distinct, complete speech.',
             'attempts':history[role]}
        writejson(cache[role]/'verified.json',row)
        records[role]=row
    from .planner import CAST_SOURCE_VOICE_FIT, SPARSE_REGISTER_SCREEN_RULES

    rules = job['plan']['rule_revision']
    if CAST_SOURCE_VOICE_FIT.get(rules,0)>=15:
        from . import cast_register

        cast_register.qualify(store,job,records,eligible,cache,recipes,engine_factory,backend_groups,synthesize,
                              python,model,second_model,guard,sparse=rules in SPARSE_REGISTER_SCREEN_RULES)
    return True


def prepare_request(store,job,*,only=None):
    """Prepare an actor for a direct CLI audition or bounded render."""
    from . import jobs
    from .checks_setup import observer

    if job['status']=='cancelled' or not pending(job,only):
        return
    with store.lock('pipeline'):
        job=store.get(job['id'])
        if job['status']=='cancelled' or not pending(job,only):
            return
        stamp=job['updated']

        def guard():
            if store.get(job['id'])['updated']!=stamp:
                raise Error('pipeline_plan_changed','The saved job changed during actor preparation.',
                            'The completed voice references are retained for the next resume.')

        jobs.bind_speech(store,job)
        python,model,second=observer(store)
        prepare(store,job,python,model,second,jobs.Engine,only=only,guard=guard)
        jobs.bind_speech(store,job)
        with store.lock(wait=True):
            guard()
            writejson(store.path(job)/'plan.json',job['plan'])
            store.save(job)
