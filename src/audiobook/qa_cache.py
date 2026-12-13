"""Raw ASR observations belong to exact PCM and an explicit observer identity.

Store them beside the pinned clip so normal clip GC also removes its observations.
Never cache expected text, review decisions or a speech-quality pass.
"""
from __future__ import annotations
from . import scratch as runtime_scratch
import contextlib,json,math,shutil,subprocess,sys,time
from pathlib import Path
from tempfile import TemporaryDirectory
from .asr_fluid import Recipe, observe_many
from .core import Error,RATE,digest,filehash,key,loadjson,writejson,fault
from .jobs import clip_key,valid_take

BATCH_SIZE=32
ENDING_PAD_SAMPLES=RATE*240//1000

def observer_identity(python,model,worker):
    if isinstance(model,Recipe):
        return model.identity()
    model=Path(model).absolute()
    files={p.name:filehash(p) for p in sorted(model.iterdir()) if p.is_file()}
    # Probe the explicitly chosen isolated environment, not the app environment.
    probe="""import hashlib,importlib.metadata as m,json,platform,sys
versions={n:m.version(n) for n in ('faster-whisper','ctranslate2','numpy')}
code={}
for name in ('faster-whisper','ctranslate2'):
 d=m.distribution(name)
 for entry in d.files or []:
  s=str(entry)
  if s.endswith('.py') or '.so' in s:
   p=d.locate_file(entry)
   if p.is_file():
    with p.open('rb') as f: code[s]=hashlib.file_digest(f,'sha256').hexdigest()
print(json.dumps({'python':sys.version,'machine':platform.machine(),'packages':versions,'code_sha256':code}))
"""
    ffmpeg=shutil.which('ffmpeg')
    if not ffmpeg:
        raise Error('missing_dependency','FFmpeg is needed to check saved speech.','Install FFmpeg and repeat the command.')
    try:
        environment=json.loads(subprocess.check_output([str(python),'-c',probe],stderr=subprocess.PIPE,timeout=60, env=runtime_scratch.environment()))
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        raise Error('asr_environment',f'Could not run the speech checker with Python at {python}.',
                    'Use a Python environment with faster-whisper installed, or run hamr setup --checks-only to repair the default checker.') from e
    try:
        ffmpeg_version=subprocess.check_output([ffmpeg,'-version'],stderr=subprocess.PIPE,timeout=10, env=runtime_scratch.environment()).decode()
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        raise Error('asr_environment',f'Could not run FFmpeg at {ffmpeg}.','Check the FFmpeg installation and repeat the command.') from e
    return {'schema_version':1,'worker_sha256':filehash(worker),'model_files':files,
            'environment':environment,'ffmpeg_sha256':filehash(Path(ffmpeg)),'ffmpeg_version':ffmpeg_version,
            'device':'cpu','compute_type':'int8','cpu_threads':2,'prompt':None,
            'language':'en','beam_size':5,'condition_on_previous_text':False,'vad_filter':False,
            'input_format':'s16le mono 24000; FFmpeg f32le mono 16000'}

def raw_observation(row):
    raw={k:row[k] for k in ('text','segments','seconds')}
    if not isinstance(raw['text'],str) or not isinstance(raw['segments'],list): raise ValueError('Invalid ASR text/segments')
    if not isinstance(raw['seconds'],(int,float)) or not math.isfinite(raw['seconds']) or raw['seconds']<0: raise ValueError('Invalid ASR time')
    if row.get('timing_kind')=='unavailable':
        if raw['segments']: raise ValueError('Observer without timing returned segments')
        return {**raw,'timing_kind':'unavailable'}
    for s in raw['segments']:
        if not isinstance(s['text'],str): raise ValueError('Invalid segment text')
        for k in ('start','end','avg_logprob'):
            if not isinstance(s[k],(int,float)) or not math.isfinite(s[k]): raise ValueError('Invalid segment value')
    if ' '.join(s['text'].strip() for s in raw['segments'])!=raw['text']: raise ValueError('ASR text differs from segments')
    return raw


def model_fingerprint(identity):
    return identity.get('model_sha256') or identity.get('model_files',{}).get('model.bin')


def independent_pair(store):
    """Choose two distinct installed speech observers for a local comparison."""
    from .checks_setup import observer

    try:
        python, primary, secondary = observer(store)
        if not secondary:
            return None
        worker = Path(__file__).with_name('qa_worker.py')
        fingerprints = [model_fingerprint(observer_identity(python, model, worker))
                        for model in (primary, secondary)]
    except (Error, OSError, ValueError, subprocess.SubprocessError):
        return None
    if all(fingerprints) and fingerprints[0] != fingerprints[1]:
        return python, (primary, secondary), fingerprints


def audible_text(row, seconds):
    if row.get('timing_kind')=='unavailable':
        return row['text']
    return ' '.join(s['text'].strip() for s in row['segments'] if s['start']<seconds+.1)


def reading(unit,row,raw,role_names,identity,*,printed_title_ranks=()):
    from .qa_title_notation import title_number_observation
    from .speech_compare import comparison_tokens, mathematical_disagreement, notation_observation

    text = audible_text(raw,row['audio_seconds'])
    timing_valid = not any(seg['start']>=row['audio_seconds']+.1 or seg['end']>row['audio_seconds']+1
                           for seg in raw['segments'])
    compared,_ = title_number_observation(text,printed_title_ranks)
    compared = notation_observation(unit['text'],compared,name_roles=role_names)
    exact = (timing_valid and comparison_tokens(compared)==comparison_tokens(unit['text'])
             and not mathematical_disagreement(unit['text'],compared))
    return {'observer_sha256':key(identity),'text':text,'matches_reading':exact,'timing_valid':timing_valid}


def observation_path(store,k,pcm_sha256,identity):
    return store.root/'clips'/k/('asr-'+key({'identity':identity,'pcm_sha256':pcm_sha256})+'.json')

def read_observation(store,k,receipt,identity):
    p=observation_path(store,k,receipt['sha256'],identity)
    if p.is_symlink(): raise Error('unsafe_path','ASR observation cannot be a symlink.')
    return _read_saved_observation(p,receipt['sha256'],key(identity))


def write_verification_progress(store, job, phase, *, supplemental=None):
    """Keep the completed primary counts beside the current verification phase."""
    path = store.path(job)/'qa-progress.json'
    binding = {'job':job['id'],'revision':job['revision'],'plan_sha256':job['plan']['plan_sha256']}
    try:
        progress = loadjson(path)
    except (OSError,ValueError):
        progress = {}
    if not isinstance(progress,dict) or any(progress.get(key)!=value for key,value in binding.items()):
        progress = {}
    progress.update(binding,schema_version=1,phase=phase,eta_seconds=None,updated=time.time(),
                    meaning='Last durable QA checkpoint. Worker activity and audio approval are tracked separately.')
    if supplemental is not None:
        progress['supplemental'] = supplemental
    else:
        progress.pop('supplemental',None)
    with contextlib.suppress(OSError):
        writejson(path,progress)


def observe_subset(store, job, targets, python, model, existing, *, label, saved=None, recheck=False,
                   stage=None, worker=None, cache_only=()):
    """Observe selected takes. IDs in cache_only never request fresh recognition."""
    if not targets or (model is None and saved is None):
        return None, {}
    try:
        identity = saved if saved is not None else observer_identity(
            python, model, worker or Path(__file__).with_name('qa_worker.py'))
    except (Error, OSError, ValueError):
        return None, {}
    if not isinstance(identity, dict):
        return None, {}
    fingerprint = model_fingerprint(identity)
    if not fingerprint or None in existing or fingerprint in existing:
        return None, {}

    observations, pending, requested = {}, {}, {}
    for unit, row in targets:
        k = clip_key(unit, job)
        receipt = valid_take(store, job, unit, k)
        if not receipt or receipt['sha256'] != row['pcm_sha256']:
            raise Error('qa_clip_changed', 'PCM changed during supplemental speech checking.')
        if k not in observations and k not in pending:
            if raw := read_observation(store, k, receipt, identity):
                observations[k] = raw
            elif unit['id'] in cache_only:
                continue
            elif not recheck:
                pending[k] = ({'utterance': unit['id'], 'path': str(store.root/'clips'/k/'audio.pcm')}, receipt, unit)
        requested[unit['id']] = k
    work = list(pending.items())
    total = len(set(requested.values()))
    reused = len(observations)

    def checkpoint(phase='supplemental_checks'):
        if stage is not None:
            write_verification_progress(store,job,phase,supplemental={
                'stage':stage,'label':label,'observer_sha256':key(identity),
                'completed_unique_takes':len(observations),'total_unique_takes':total,
                'reused_observations':reused})

    checkpoint()
    try:
        batch_size = 4 if worker else BATCH_SIZE
        for offset in range(0,len(work),batch_size):
            batch = work[offset:offset+batch_size]
            try:
                inputs = [clip for _,(clip,_,_) in batch]
                recognized = recognize(python,model,inputs,worker=worker) if worker else recognize(python,model,inputs)
            except Error as error:
                if worker:
                    print(f'{label}: {error}',file=sys.stderr,flush=True)
                break
            for (k, (_, receipt, unit)), raw in zip(batch, recognized, strict=True):
                latest = valid_take(store, job, unit, k)
                if not latest or latest['sha256'] != receipt['sha256']:
                    raise Error('qa_clip_changed', 'PCM changed during supplemental speech checking.')
                write_observation(store, k, latest, identity, raw)
                observations[k] = raw
            checkpoint()
            print(f'{label}: {len(observations)}/{total} saved takes.', file=sys.stderr,flush=True)
    except BaseException:
        checkpoint('interrupted_or_failed')
        raise
    return identity, {uid:observations[k] for uid,k in requested.items() if k in observations}


def _read_saved_observation(path,pcm_sha256,observer_sha256):
    try:
        if path.stat().st_size>1024*1024: return None
        r=loadjson(path)
        if r['schema_version']!=1 or r['observer_sha256']!=observer_sha256 or r['pcm_sha256']!=pcm_sha256: return None
        if not isinstance(r['observation'],dict): return None
        raw=raw_observation(r['observation'])
        if key(raw)!=r['observation_sha256']: return None
        return raw
    except (OSError,ValueError,KeyError,TypeError): return None

def saved_transcript(store,k,pcm_sha256,observer_sha256):
    """Find the recorded observer's raw text without loading its installation."""
    folder=store.root/'clips'/k
    transcripts=set()
    for p in folder.glob('asr-*.json'):
        if p.is_symlink() or not p.is_file():
            continue
        if (raw:=_read_saved_observation(p,pcm_sha256,observer_sha256)) is not None:
            transcripts.add(raw['text'])
    return next(iter(transcripts)) if len(transcripts)==1 else None

def write_observation(store,k,receipt,identity,row,provenance='fresh unprompted ASR'):
    p=observation_path(store,k,receipt['sha256'],identity)
    if p.is_symlink(): raise Error('unsafe_path','ASR observation cannot be a symlink.')
    raw=raw_observation(row)
    writejson(p,{'schema_version':1,'observer_sha256':key(identity),'pcm_sha256':receipt['sha256'],
                 'observation':raw,'observation_sha256':key(raw),'provenance':provenance,'recorded':time.time()})

def recognize(python, model, clips, *, worker=None):
    """Decode supplied PCM without sending the worker the expected words."""
    if isinstance(model,Recipe):
        requests=[]
        for clip in clips:
            path=Path(clip['path'])
            receipt=clip.get('receipt') or {'samples':path.stat().st_size//2,'sha256':filehash(path)}
            requests.append({'pcm':str(path),'samples':receipt['samples'],'pcm_sha256':receipt['sha256']})
        return [raw_observation({**row,'segments':[]}) for row in observe_many(model,requests)]
    # Word alignment and a larger optional model both add CPU work.
    timeout = 120+len(clips)*60 if worker else max(120,len(clips)*30)
    worker=worker or Path(__file__).with_name('qa_worker.py')
    request={'model':str(Path(model).absolute()),'clips':clips}
    try:
        result=subprocess.run([str(python),str(worker)],input=json.dumps(request).encode(),
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=timeout, env=runtime_scratch.environment())
        observed=json.loads(result.stdout)
    except (OSError,ValueError,subprocess.SubprocessError) as e:
        raise Error('asr_failed','Isolated CPU ASR failed; completed observation checkpoints are retained.',
                    'Repeat with the same speech checker. No ASR download occurs.') from e
    rows=observed.get('rows',[]) if isinstance(observed,dict) else []
    if not isinstance(rows,list) or len(rows)!=len(clips):
        raise Error('asr_contract','ASR result count differs from requested clips.')
    checked=[]
    for clip,row in zip(clips,rows):
        if not isinstance(row,dict) or row.get('utterance')!=clip['utterance']:
            raise Error('asr_contract','ASR returned an unexpected utterance identity.')
        try: checked.append(raw_observation(row))
        except (ValueError,KeyError,TypeError) as e:
            raise Error('asr_contract','ASR returned an invalid observation.') from e
    return checked


def ending_padding(store,j,selected,python,model,identity):
    """Measure decoder sensitivity without changing or approving saved audio."""
    worker=Path(__file__).with_name('qa_worker.py')
    if observer_identity(python,model,worker)!=identity:
        raise Error('asr_environment_changed','The speech checker changed before the ending probe.')
    results = {}
    for start in range(0,len(selected),BATCH_SIZE):
        with TemporaryDirectory(dir=store.root/'runtime',prefix='ending-check-') as folder:
            inputs = []
            for unit,original in selected[start:start+BATCH_SIZE]:
                clip = clip_key(unit,j)
                receipt = valid_take(store,j,unit,clip)
                if not receipt or receipt['sha256']!=original:
                    raise Error('qa_clip_changed','The saved speech changed before the ending probe.')
                data = (store.root/'clips'/clip/'audio.pcm').read_bytes()
                if digest(data)!=original:
                    raise Error('qa_clip_changed','The saved speech changed during the ending probe.')
                data += bytes(ENDING_PAD_SAMPLES*2)
                path = Path(folder)/str(len(inputs))
                path.write_bytes(data)
                padded = {'samples':len(data)//2,'sha256':digest(data)}
                inputs.append({'utterance':unit['id'],'path':str(path),'receipt':padded})
            for item,raw in zip(inputs,recognize(python,model,inputs),strict=True):
                receipt = item['receipt']
                results[item['utterance']] = {
                    'pad_samples':ENDING_PAD_SAMPLES,'padded_pcm_sha256':receipt['sha256'],
                    'observed':audible_text(raw,receipt['samples']/RATE),
                }
    return results

def report_observations(rows):
    """Recover raw observations from an older report by exact audio identity."""
    observations, ambiguous = {}, set()
    for row in rows:
        try:
            take = row.get('clip_key'),row['pcm_sha256'],row['audio_samples']
            raw = raw_observation(row)
            if take in observations and observations[take]!=raw:
                ambiguous.add(take)
            observations[take]=raw
        except (AttributeError,KeyError,TypeError,ValueError):
            continue
    return {take:row for take,row in observations.items() if take not in ambiguous}


def observe(store,j,utterances,python,model,*,saved_observer=None,saved_rows=()):
    from .installation import command

    worker=Path(__file__).with_name('qa_worker.py')
    identity=saved_observer if saved_observer is not None else observer_identity(python,model,worker)
    # A unique verified take is recognized once, even if it occurs repeatedly in the plan.
    takes={}; mapping={}; raw={}; reused=0; recognized=0; started=time.monotonic()
    archived=None
    restored=0
    progress_path=store.path(j)/'qa-progress.json'
    for u in utterances:
        k=clip_key(u,j); mapping[u['id']]=k
        if k in takes: continue
        receipt=valid_take(store,j,u,k)
        if not receipt: raise Error('qa_missing_clip','Speech QA requires verified PCM.','Render the job first, then run qa.')
        takes[k]={'receipt':receipt,'unit':u,'path':str(store.root/'clips'/k/'audio.pcm')}
        old=read_observation(store,k,receipt,identity)
        if old is None and saved_observer is not None and saved_rows:
            if archived is None:
                archived = report_observations(saved_rows)
            pcm,samples = receipt['sha256'],receipt['samples']
            old = archived.get((k,pcm,samples),archived.get((None,pcm,samples)))
            restored += old is not None
        if old is not None: raw[k]=old;reused+=1
    todo=[k for k in takes if k not in raw]
    if saved_observer is not None and todo:
        raise Error('qa_observations_missing',
                    f'{len(todo)} current take(s) lack an exact saved transcript from the previous verifier.',
                    'Check the existing recordings to fill in the missing transcripts. This does not render speech.\n'
                    + command(store.root,'qa',j['id'],'--all','--require-review'))
    def progress(phase):
        elapsed=time.monotonic()-started
        done=sum(k in raw for k in mapping.values())
        writejson(progress_path,{'schema_version':1,'job':j['id'],'revision':j['revision'],
            'plan_sha256':j['plan']['plan_sha256'],'observer_sha256':key(identity),'observer_profile':identity.get('profile','whisper'),'phase':phase,
            'completed_utterances':done,'total_utterances':len(utterances),'completed_unique_takes':len(raw),
            'total_unique_takes':len(takes),'reused_observations':reused,'recognized_this_run':recognized,
            'maximum_uncheckpointed_takes':BATCH_SIZE,'elapsed_seconds':elapsed,
            'eta_seconds':elapsed/recognized*(len(todo)-recognized) if recognized else (0 if not todo else None),
            'updated':time.time(),'resume':command(store.root,'resume',j['id']),
            'meaning':'Last durable QA checkpoint; this file alone does not establish a live worker or quality acceptance.'})
    progress('checking')
    try:
        for offset in range(0,len(todo),BATCH_SIZE):
            batch=todo[offset:offset+BATCH_SIZE]
            clips=[{'utterance':takes[k]['unit']['id'],'path':takes[k]['path']} for k in batch]
            if isinstance(model,Recipe):
                for clip,k in zip(clips,batch):clip['receipt']=takes[k]['receipt']
            for k,row in zip(batch,recognize(python,model,clips)):
                # Revalidate the actual PCM before attaching an observation to it.
                receipt=valid_take(store,j,takes[k]['unit'],k)
                if not receipt or receipt['sha256']!=takes[k]['receipt']['sha256']: raise Error('qa_clip_changed','Speech changed during ASR; run QA on the current verified take.')
                write_observation(store,k,receipt,identity,row)
                raw[k]=row;recognized+=1
            progress('checking')
            fault('after_asr_batch')
            print(f'Speech QA: {sum(k in raw for k in mapping.values())}/{len(utterances)} passages; {reused} saved observations reused.',file=sys.stderr,flush=True)
    except BaseException:
        with contextlib.suppress(OSError): progress('interrupted_or_failed')
        raise
    progress('observations_complete')
    rows=[{'utterance':u['id'],'clip_key':mapping[u['id']],'audio_seconds':takes[mapping[u['id']]]['receipt']['seconds'],'audio_samples':takes[mapping[u['id']]]['receipt']['samples'],'pcm_sha256':takes[mapping[u['id']]]['receipt']['sha256'],**raw[mapping[u['id']]]} for u in utterances]
    return rows,identity,{'reused_unique_observations':reused,'recognized_unique_takes':recognized,
                          'observations_recovered_from_report':restored,
                          'maximum_uncheckpointed_takes':BATCH_SIZE,'progress_file':str(progress_path)}
