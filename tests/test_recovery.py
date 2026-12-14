import json,os,subprocess,sys
from pathlib import Path
import numpy as np,pytest
from audiobook.core import Store,Error,RATE,atomic,key,writejson,digest
from audiobook.jobs import create,render,repair,cleanup,rename_new,timeline,clip_key,valid_clip,take_signature
from audiobook.backend import validate_pcm

@pytest.fixture
def job(tmp_path):
    s=Store(tmp_path/'state'); source=tmp_path/'book.md'; source.write_text('# First\n\nKeep 0.08 mg. Do not restart.\n\n# Last\n\nThe final passage remains unchanged.\n')
    output=tmp_path/'outputs'; output.mkdir(); r=create(s,source,output=output,policy={'document':{'source_sha256':digest(source.read_bytes()),'delivery':{'flow':'segmented'}}}); j=s.get(r['job']); j['backend']={'test':'signal-control-flow-only'}; j['voice']={'name':'synthetic-control-flow','test':'no real voice'};j['audio_gate']=False; s.save(j)
    for u in j['plan']['utterances']:
        k=clip_key(u,j); p=s.root/'clips'/k; p.mkdir(exist_ok=True)
        samples=np.sin(np.arange(RATE*3)*2*np.pi*200/RATE)*10000; data=samples.astype('<i2').tobytes(); _,receipt=validate_pcm(data)
        receipt.update(key=k); atomic(p/'audio.pcm',data); writejson(p/'receipt.json',receipt)
    return s,j,source

def test_snapshot_path_replacement(job):
    s,j,source=job; source.write_text('Replaced source at same path'); assert Path(j['snapshot']).read_text().startswith('# First')

def test_repeated_clip_checks_reuse_only_the_same_verified_files(job, monkeypatch):
    import audiobook.jobs as module
    from audiobook.core import filehash, loadjson

    store, saved, _ = job
    clip = clip_key(saved['plan']['utterances'][0],saved)
    directory = store.root/'clips'/clip
    receipt_path, pcm = directory/'receipt.json', directory/'audio.pcm'
    receipt = {**loadjson(receipt_path),'voice_sha256':'voice-a','metadata':{'checked':True}}
    writejson(receipt_path,receipt)
    hashed = []

    def record_hash(path):
        hashed.append(path)
        return filehash(path)

    monkeypatch.setattr(module,'filehash',record_hash)
    first = valid_clip(store,clip,voice_sha256='voice-a')
    assert first==receipt
    first['metadata']['checked'] = False
    assert valid_clip(store,clip,voice_sha256='voice-a')==receipt
    assert valid_clip(store,clip,voice_sha256='voice-b') is None
    assert hashed==[pcm]
    assert valid_clip(store,clip,fresh=True)==receipt
    assert hashed==[pcm,pcm]

    writejson(receipt_path,{**receipt,'voice_sha256':'voice-b'})
    assert valid_clip(store,clip,voice_sha256='voice-a') is None
    assert valid_clip(store,clip,voice_sha256='voice-b')['voice_sha256']=='voice-b'
    stamp = pcm.stat()
    with pcm.open('r+b') as audio:
        audio.write(b'\xff\xff')
    os.utime(pcm,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
    assert valid_clip(store,clip,voice_sha256='voice-b') is None


def test_equivalent_state_path_reuses_existing_job_and_pinned_asset_root(job):
    original, saved, _ = job
    reopened = Store(original.root/'runtime'/'..')
    assert reopened.root == original.root
    assert reopened.get(saved['id']) == saved

def test_publish_and_idempotent_resume(job):
    s,j,_=job; a=render(s,j['id']); assert a['status']=='ready'; b=render(s,j['id']); assert b['output']==a['output']; assert b['metrics']['clips_rendered']==0
    companion=json.loads((Path(a['output'])/'companion.json').read_text()); assert companion['chapters'][1]['start_sample']>companion['chapters'][0]['start_sample']


def test_removing_a_pronunciation_restores_the_saved_reading_and_take(job):
    store,original,_ = job
    expected = [clip_key(unit,original) for unit in original['plan']['utterances']]
    repair(store,original['id'],alias='Keep=Retain',expect_revision=1)
    revised = store.get(original['id'])
    assert revised['plan']['aliases']=={'Keep':'Retain'}
    assert clip_key(revised['plan']['utterances'][0],revised) not in expected

    repair(store,original['id'],alias='Keep=',expect_revision=2)
    restored = store.get(original['id'])
    assert restored['plan']['aliases']=={}
    assert restored['plan']['utterances']==original['plan']['utterances']
    assert [clip_key(unit,restored) for unit in restored['plan']['utterances']]==expected
    result = render(store,original['id'],allow_synthesis=False)
    assert result['status']=='ready' and result['metrics']['clips_rendered']==0

def test_cpu_only_resume_refuses_missing_take_before_engine(job,monkeypatch):
    import audiobook.jobs as module
    s,j,_=job;k=clip_key(j['plan']['utterances'][0],j);s.safe_remove(s.root/'clips'/k)
    def forbidden(*args):raise AssertionError('CPU-only path must never initialize the speech backend')
    monkeypatch.setattr(module,'Engine',forbidden)
    with pytest.raises(Error,match='skipped speech synthesis'):
        render(s,j['id'],allow_synthesis=False)
    error = s.get(j['id'])['error']
    assert error['code']=='synthesis_required'
    from audiobook.installation import command
    assert command(s.root,'resume',j['id']) in error['action']
    assert 'saved speech profile' in error['action']

def test_cpu_only_resume_assembles_cached_speech_without_engine(job,monkeypatch):
    import audiobook.jobs as module
    s,j,_=job
    def forbidden(*args):raise AssertionError('CPU-only path must never initialize the speech backend')
    monkeypatch.setattr(module,'Engine',forbidden)
    assert render(s,j['id'],allow_synthesis=False)['status']=='ready'


def test_oversized_missing_request_is_located_before_backend_initialization(job,monkeypatch):
    import audiobook.jobs as module
    s,j,_=job;kept=clip_key(j['plan']['utterances'][-1],j);before=valid_clip(s,kept)['sha256']
    target=j['plan']['utterances'][0];target['text']='x'*6000;s.save(j)
    def forbidden(*args):raise AssertionError('Input guard must run before GPU startup')
    monkeypatch.setattr(module,'Engine',forbidden)
    with pytest.raises(Error) as error:render(s,j['id'])
    assert error.value.code=='speech_input_limit'
    assert s.get(j['id'])['failed_take']['utterance']==target['id']
    assert valid_clip(s,kept)['sha256']==before


def test_render_budget_closes_engine_and_resumes_without_repeating_completed_takes(job,monkeypatch):
    import audiobook.jobs as module
    s,j,_=job
    cached=next((s.root/'clips').iterdir());data=(cached/'audio.pcm').read_bytes();receipt=json.loads((cached/'receipt.json').read_text())
    for k in {clip_key(u,j) for u in j['plan']['utterances']}:s.safe_remove(s.root/'clips'/k)
    events=[]
    class Fake:
        def __init__(self,*args):pass
        def __enter__(self):events.append('enter');return self
        def __exit__(self,*args):events.append('exit')
        def speech(self,text,voice,seed=42):events.append(text);return data,dict(receipt)
    monkeypatch.setattr(module,'Engine',Fake)
    first=render(s,j['id'],max_new_takes=1)
    assert first['status']=='paused' and first['error']['code']=='render_batch_complete'
    import shlex
    recovery=shlex.split(first['error']['action'])
    assert '--home' in recovery and recovery[recovery.index('--home')+1]==str(s.root)
    assert recovery[-4:]==['resume',j['id'],'--max-new-takes','1']
    assert first['progress']['unique_takes_rendered_this_run']==1
    assert events[0]=='enter' and events[-1]=='exit'
    kept={k:valid_clip(s,k)['sha256'] for k in s.get(j['id'])['clips'].values()}
    second=render(s,j['id'],max_new_takes=1)
    assert second['status']=='ready' and second['metrics']['clips_rendered']==1
    assert all(valid_clip(s,k)['sha256']==sha for k,sha in kept.items())
    assert events.count('enter')==events.count('exit')==2


def test_render_eta_reuses_recent_measurements_and_counts_distinct_takes(job,monkeypatch,tmp_path):
    from types import SimpleNamespace
    from audiobook import jobs

    store, fixture, _ = job
    saved_clip = clip_key(fixture['plan']['utterances'][0],fixture)
    pcm = (store.root/'clips'/saved_clip/'audio.pcm').read_bytes()
    _, receipt = validate_pcm(pcm)
    source = tmp_path/'repeat.md'
    source.write_text(''.join(f'# Chapter {i}\n\nThe same words.\n\n' for i in range(1,21)))
    result = create(store,source,output=tmp_path/'outputs')
    book = store.get(result['job'])
    book['backend'] = {'test':'eta-profile'}
    book['voice'] = fixture['voice']
    store.save(book)
    unique = len({clip_key(unit,book) for unit in book['plan']['utterances']})
    assert 13<unique<len(book['plan']['utterances'])
    elapsed = 0
    startup_delay = 0
    beginnings = []

    def synthesize(store, book, selected, parallel, session, *, record_timing):
        nonlocal elapsed
        beginnings.append(jobs.render_progress(store.path(book),book)['eta_seconds'])
        elapsed += startup_delay
        for unit,clip in selected:
            elapsed += 4
            yield unit,clip,pcm,dict(receipt),0

    monkeypatch.setattr(jobs,'time',SimpleNamespace(monotonic=lambda:elapsed,time=jobs.time.time))
    monkeypatch.setattr(jobs,'generate_with_timing',synthesize)
    first = render(store,book['id'],max_new_takes=12)['progress']
    assert first['completed_utterances']>12
    assert first['eta_seconds']==4*(unique-12)
    assert first['synthesis_rate']['observed_takes']==12

    startup_delay = 24
    next_batch = render(store,book['id'],max_new_takes=1)['progress']
    assert beginnings==[None,first['eta_seconds']]
    assert next_batch['unique_takes_rendered_this_run']==1
    assert next_batch['synthesis_rate']['remaining_takes']==unique-13
    assert next_batch['eta_seconds']==pytest.approx((48+28)/13*(unique-13))

    changed = store.get(book['id'])
    changed['backend'] = {'test':'different-eta-profile'}
    store.save(changed)
    fresh = render(store,book['id'],max_new_takes=1)['progress']
    assert beginnings[-1] is None and fresh['eta_seconds'] is None
    assert fresh['synthesis_rate']['observed_takes']==1


def test_live_render_progress_wakes_watch_and_survives_interruption(job, monkeypatch):
    from contextlib import closing
    from audiobook import jobs, operator_cli

    store, original, _ = job
    jid = original['id']
    first,second = original['plan']['utterances']
    first_key,second_key = (clip_key(unit,original) for unit in (first,second))
    cache = store.root/'clips'
    pcm = (cache/first_key/'audio.pcm').read_bytes()
    _,receipt = validate_pcm(pcm)
    store.safe_remove(cache/first_key)
    store.safe_remove(cache/second_key)

    class WorkerExit(BaseException):
        pass

    def interrupted(store, job, selected, parallel, engine_session, *, record_timing):
        with closing(operator_cli.connect(store.root)) as reader:
            token = operator_cli.watch_token(reader,store.root,jid)
            unit,identity = selected[0]
            yield unit,identity,pcm,dict(receipt),0
            update = operator_cli.watch_token(reader,store.root,jid)
            assert update[0]==token[0] and update!=token
            database = operator_cli.read_job(reader,jid)
            assert database['progress']['completed_utterances']==0 and not database['clips']
            assert operator_cli.snapshot(store.root,database)['progress']['completed_utterances']==1
            raise WorkerExit

    monkeypatch.setattr(jobs,'RENDER_PROGRESS_INTERVAL',0)
    monkeypatch.setattr(jobs,'generate_with_timing',interrupted)
    with pytest.raises(WorkerExit):
        render(store,jid)
    outcome = jobs.summary(store,store.get(jid))
    assert outcome['status']=='paused' and outcome['verified_clips']==1
    assert outcome['progress']['completed_utterances']==1

    def resume(store, job, selected, parallel, engine_session, *, record_timing):
        assert selected==[(second,second_key)]
        assert jobs.render_progress(store.path(job),job)['unique_takes_rendered_this_run']==0
        yield second,second_key,pcm,dict(receipt),0

    monkeypatch.setattr(jobs,'generate_with_timing',resume)
    result = render(store,jid)
    assert result['status']=='ready' and result['progress']['completed_utterances']==2
    assert result['metrics']['clips_reused']==1
    assert valid_clip(store,first_key,fresh=True)['sha256']==receipt['sha256']


@pytest.mark.parametrize('interrupt',[False,True])
def test_watch_shows_dialogue_timing_until_take_commits_or_worker_stops(job,monkeypatch,interrupt):
    from contextlib import closing
    from audiobook import jobs, operator_cli

    store,original,_ = job
    jid = original['id']
    unit = original['plan']['utterances'][0]
    clip = store.root/'clips'/clip_key(unit,original)
    pcm = (clip/'audio.pcm').read_bytes()
    _,receipt = validate_pcm(pcm)
    option = {'binding':'source-checked-turn','side':0}
    original['continued_dialogue'] = {'units':{unit['id']:option}}
    store.save(original)
    checkpoints = []

    class WorkerExit(BaseException):
        pass

    def check_timing(active_store, rendering, selected, synthesize):
        assert selected==option and active_store is store
        with closing(operator_cli.connect(store.root)) as reader:
            token = operator_cli.watch_token(reader,store.root,jid)
            assert token[-1] is not None
            checkpoints.append(token)
            saved = operator_cli.read_job(reader,jid)
            assert 'timing' not in saved['progress']
            live = operator_cli.snapshot(store.root,saved)['progress']
            assert live['completed_utterances']==1
            assert live['timing']['stage']=='continued_dialogue'
            assert live['timing']['utterance']==unit['id'] and live['timing']['started']>0
        if interrupt:
            raise WorkerExit
        return pcm,dict(receipt)

    monkeypatch.setattr(jobs.continued_dialogue,'render',check_timing)
    if interrupt:
        with pytest.raises(WorkerExit):
            render(store,jid)
        result = jobs.summary(store,store.get(jid))
        assert result['status']=='paused' and result['progress']['completed_utterances']==1
    else:
        result = render(store,jid)
        assert result['status']=='ready' and result['progress']['completed_utterances']==2
        with closing(operator_cli.connect(store.root)) as reader:
            assert operator_cli.watch_token(reader,store.root,jid)[-1]!=checkpoints[0][-1]
    assert 'timing' not in result['progress']
    assert len(checkpoints)==1


def test_invalid_render_budget_does_not_change_job(job):
    s,j,_=job;before=s.db.execute('SELECT payload FROM jobs WHERE id=?',(j['id'],)).fetchone()[0]
    with pytest.raises(Error,match='new takes'):render(s,j['id'],max_new_takes=0)
    assert s.db.execute('SELECT payload FROM jobs WHERE id=?',(j['id'],)).fetchone()[0]==before

@pytest.mark.parametrize('point',['during_assembly','before_publish_rename','after_publish_rename','before_ready_db','after_ready_db'])
def test_crash_commit_boundaries(job,point):
    s,j,_=job
    code='from audiobook.core import Store; from audiobook.jobs import render; import sys; render(Store(sys.argv[1]),sys.argv[2])'
    r=subprocess.run([sys.executable,'-c',code,str(s.root),j['id']],env={**os.environ,'AUDIOBOOK_FAULT':point}); assert r.returncode==86
    result=render(s,j['id']); assert result['status']=='ready'
    assert len(list(Path(j['output_parent']).glob(j['id']+'-r*')))==1

def test_corrupt_ready_does_not_stay_ready(job):
    from audiobook.jobs import summary
    s,j,_=job; a=render(s,j['id']); (Path(a['output'])/'book.m4b').unlink(); assert summary(s,s.get(j['id']))['status']=='failed'

def test_no_clobber_directory_race(tmp_path):
    a=tmp_path/'a'; b=tmp_path/'b'; a.mkdir(); b.mkdir()
    with pytest.raises(Error,match='exists'): rename_new(a,b)
    assert a.exists() and b.exists()

def test_repair_reuses_unaffected_clip(job):
    s,j,_=job; render(s,j['id']); old=[clip_key(u,j) for u in j['plan']['utterances']]
    repaired = repair(s,j['id'],alias='0.08=zero point zero eight')
    new=s.get(j['id']); newkeys=[clip_key(u,new) for u in new['plan']['utterances']]
    assert old[0]!=newkeys[0] and old[-1]==newkeys[-1] and valid_clip(s,newkeys[-1])
    assert new['clips']=={} and valid_clip(s,old[0]) and not valid_clip(s,newkeys[0])
    assert repaired['verified_clips']==1 and repaired['total_unique_takes']==2
    command = [sys.executable,'-m','hamr','--home',str(s.root),'status',j['id']]
    plain = subprocess.check_output(command,text=True)
    assert 'Saved audio matches 1 of 2 takes in the current plan.' in plain
    status = json.loads(subprocess.check_output(command+['--json'],text=True))
    assert (status['verified_clips'],status['total_unique_takes'])==(1,2)
    assert s.get(j['id'])==new


def test_abbreviation_upgrade_changes_only_affected_keys_and_invalidates_qa(job):
    from audiobook.planner import plan,RULES
    from audiobook.jobs import document
    s,j,_=job
    doc=document(j);doc.blocks[0].source='Dr. Henry spoke.'
    j['document']=doc.json();j['plan']=plan(doc,j['plan']['policy'],rule_revision='faithful-4')
    j['audio_gate']=True;j['audio_gate_checked_plan']=j['plan']['plan_sha256']
    j['audio_gate_approved_plan']=j['plan']['plan_sha256'];j['audio_gate_approved_takes']='old'
    j['audio_review']=[{'utterance':'u00001','flags':['old positional review']}]
    data=next((s.root/'clips').glob('*/audio.pcm')).read_bytes()
    for u in j['plan']['utterances']:
        k=clip_key(u,j);_,receipt=validate_pcm(data);receipt['key']=k
        atomic(s.root/'clips'/k/'audio.pcm',data);writejson(s.root/'clips'/k/'receipt.json',receipt)
    oldkeys=[clip_key(u,j) for u in j['plan']['utterances']];s.save(j)
    repaired = repair(s,j['id'],upgrade_rules=True)
    new=s.get(j['id']);newkeys=[clip_key(u,new) for u in new['plan']['utterances']]
    assert new['plan']['rule_revision']==RULES
    assert oldkeys[0]!=newkeys[0] and oldkeys[-1]==newkeys[-1]
    assert valid_clip(s,newkeys[-1]) and not valid_clip(s,newkeys[0])
    assert new['document']==j['document'] and new['voice']==j['voice']
    assert new['audio_gate'] and new['audio_gate_approved_plan'] is None
    assert new['audio_gate_approved_takes'] is None and new['audio_review']==[]
    assert repaired['verified_clips']==1 and repaired['total_unique_takes']==2

def test_cleanup_protects_symlink_and_pins(job,tmp_path):
    s,j,_=job; outside=tmp_path/'sentinel'; outside.mkdir(); (outside/'keep').write_text('keep'); (s.root/'clips'/'symlink').symlink_to(outside,target_is_directory=True)
    cleanup(s,apply=True); assert (outside/'keep').read_text()=='keep'; assert (s.root/'clips'/'symlink').is_symlink()
    assert all(valid_clip(s,clip_key(u,j)) for u in j['plan']['utterances'])

def test_duplicate_writer_and_gc(job):
    s,j,_=job
    with s.lock():
        with pytest.raises(Error,match='writer'): cleanup(s,apply=True)

def test_long_book_64bit_samples():
    us=[{'id':'x','text':'x','sources':['b'],'chapter':'day one','pause_samples':0},{'id':'y','text':'y','sources':['c'],'chapter':'day two','pause_samples':0}]
    rows,chapters,total=timeline(us,[{'samples':RATE*3600*30},{'samples':RATE*3600*30}]); assert total==RATE*3600*60 and total>2**32 and rows[1]['start']==108000

@pytest.mark.parametrize('data',[b'',b'\x00',b'\x00\x00'*24000,b'\xff\x7f'*24000])
def test_bad_pcm(data):
    with pytest.raises(Error): validate_pcm(data)

def test_missing_output_mount_is_recoverable(job):
    s,j,_=job; output=Path(j['output_parent']); output.rename(output.with_name('disconnected'))
    with pytest.raises(Error,match='unavailable') as failure: render(s,j['id'])
    assert str(output) in failure.value.message
    assert s.get(j['id'])['status']=='failed' and not output.exists()
    output.with_name('disconnected').rename(output); assert render(s,j['id'])['status']=='ready'

def test_enospc_after_clip_checkpoint(job,monkeypatch):
    import audiobook.jobs as module
    s,j,_=job; original=module.publish
    def fail(*args,**kwargs): raise OSError(28,'No space left on device',j['output_parent'])
    monkeypatch.setattr(module,'publish',fail)
    with pytest.raises(Error,match='No space left on device') as failure: render(s,j['id'])
    assert j['output_parent'] in failure.value.message
    assert s.get(j['id'])['status']=='failed'
    assert all(valid_clip(s,clip_key(u,j)) for u in j['plan']['utterances'])
    monkeypatch.setattr(module,'publish',original); assert render(s,j['id'])['status']=='ready'

def test_newer_state_rejected(job):
    s,j,_=job
    s.db.execute('PRAGMA user_version=999'); s.db.commit()
    with pytest.raises(Error,match='newer'): Store(s.root)

def test_persisted_edits_voice_and_schema_reopen(job):
    s,j,_=job; repair(s,j['id'],alias='mg=milligrams'); s.db.close(); reopened=Store(s.root); saved=reopened.get(j['id']); assert saved['plan']['aliases']=={'mg':'milligrams'} and saved['voice']==j['voice']

def test_oom_failure_retains_completed_work(job,monkeypatch):
    import audiobook.jobs as module
    s,j,_=job; k=clip_key(j['plan']['utterances'][-1],j); s.safe_remove(s.root/'clips'/k)
    class OOM:
        def __init__(self,*args): pass
        def __enter__(self): raise Error('device_oom','Device out of memory.','Free GPU memory and resume.')
        def __exit__(self,*args): pass
    monkeypatch.setattr(module,'Engine',OOM)
    with pytest.raises(Error,match='memory'): render(s,j['id'])
    assert s.get(j['id'])['error']['code']=='device_oom'; assert valid_clip(s,clip_key(j['plan']['utterances'][0],j))

def test_targeted_retake_changes_one_conditioning_key(job):
    s,j,_=job; old=[clip_key(u,j) for u in j['plan']['utterances']]
    repair(s,j['id'],retake='u00001'); changed=s.get(j['id']); keys=[clip_key(u,changed) for u in changed['plan']['utterances']]
    assert old[0]!=keys[0] and old[1:]==keys[1:]
    assert changed['plan']['utterances'][0]['seed']==43
    repair(s,j['id'],alias='absent=unrelated'); again=s.get(j['id']); assert again['plan']['utterances'][0]['seed']==43

def test_companion_links_resolve_and_source_matches(job):
    from bs4 import BeautifulSoup
    from audiobook.core import filehash
    s,j,_=job; result=render(s,j['id']); out=Path(result['output']); companion=json.loads((out/'companion.json').read_text()); soup=BeautifulSoup((out/'source.html').read_text(),'html.parser')
    assert filehash(out/companion['original_source'])==j['document']['source_sha256']
    for d in companion['decisions']: assert soup.find(id=d['destination'].split('#')[1]) is not None
    for row in companion['segments']: assert soup.find(id=row['destination'].split('#')[1]) is not None

def test_cleanup_preserves_unowned_file(job):
    s,j,_=job; sentinel=s.root/'clips'/'unrelated-sentinel.txt'; sentinel.write_text('protected'); result=cleanup(s,apply=True); assert sentinel.read_text()=='protected'; assert str(sentinel) in result['skipped_unowned_or_symlink']

def test_safe_remove_refuses_symlink_ancestor(job,tmp_path):
    s,j,_=job; outside=tmp_path/'outside'; outside.mkdir(); (outside/'keep').write_text('protected'); (s.root/'jobs'/'other').symlink_to(outside,target_is_directory=True)
    with pytest.raises(Error): s.safe_remove(s.root/'jobs'/'other'/'keep')
    assert (outside/'keep').read_text()=='protected'

def test_stale_diagnostic_cannot_overwrite_newer_job(job):
    s,j,_=job; stale=s.get(j['id']); repair(s,j['id'],alias='mg=milligrams'); current=s.get(j['id']); stale['status']='failed'
    assert not s.save_if_current(stale,stale['updated'])
    assert s.get(j['id'])['revision']==current['revision'] and s.get(j['id'])['status']=='queued'

def test_cleanup_crash_after_first_item_is_recoverable(job):
    s,j,_=job; orphan=s.root/'clips'/('f'*64); orphan.mkdir(); atomic(orphan/'audio.pcm',b'\x00\x00'); writejson(orphan/'receipt.json',{'key':'f'*64}); scratch=s.path(j)/'scratch'; scratch.mkdir(); (scratch/'owned-attempt').write_text('attempt')
    code='from audiobook.core import Store; from audiobook.jobs import cleanup; import sys; cleanup(Store(sys.argv[1]),apply=True)'
    r=subprocess.run([sys.executable,'-c',code,str(s.root)],env={**os.environ,'AUDIOBOOK_FAULT':'after_cleanup_item'}); assert r.returncode==86
    cleanup(s,apply=True); assert not orphan.exists() and not scratch.exists(); assert all(valid_clip(s,clip_key(u,j)) for u in j['plan']['utterances'])

def test_explicit_reimport_preserves_saved_verified_edit(job):
    s,j,_=job; b=j['document']['blocks'][1]
    repair(s,j['id'],block_id=b['id'],text='Keep the verified zero point zero eight milligrams.'); repair(s,j['id'],reimport=True)
    saved=s.get(j['id']); assert any(x['source']=='Keep the verified zero point zero eight milligrams.' for x in saved['document']['blocks']); assert saved['voice']==j['voice']


def test_retake_keeps_the_saved_plan_even_when_its_context_reader_changed(job):
    from copy import deepcopy
    from audiobook.core import key

    store,original,_ = job
    original['plan']['policy']['context_implementation'] = 'previous-context-reader'
    original['plan']['plan_sha256'] = key({k:v for k,v in original['plan'].items() if k!='plan_sha256'})
    store.save(original)
    selected = original['plan']['utterances'][0]
    repair(store,original['id'],retake=selected['id'],expect_revision=original['revision'])
    revised = store.get(original['id'])
    expected = deepcopy(original['plan'])
    expected['utterances'][0]['seed'] = selected.get('seed',42)+1
    expected['plan_sha256'] = key({k:v for k,v in expected.items() if k!='plan_sha256'})
    assert revised['plan']==expected and revised['document']==original['document']
    assert revised['backend']==original['backend'] and revised['voice']==original['voice']


def test_reimport_rebases_retaken_source_and_cleanup_keeps_the_new_audio_pin(job,monkeypatch):
    from copy import deepcopy
    from audiobook import jobs

    store,original,_=job
    target=original['plan']['utterances'][1]
    repair(store,original['id'],retake=target['id'])
    selected=store.get(original['id'])
    retaken=selected['plan']['utterances'][1]
    keep=clip_key(retaken,selected)
    pcm=store.root/'clips'/clip_key(target,original)/'audio.pcm'
    data=pcm.read_bytes()
    atomic(store.root/'clips'/keep/'audio.pcm',data)
    writejson(store.root/'clips'/keep/'receipt.json',{'key':keep,**validate_pcm(data)[1]})
    malformed=store.root/'clips'/('a'*64)
    writejson(malformed/'receipt.json',[])
    fresh=jobs.document(deepcopy(original))
    changed=next(b for b in fresh.blocks if b.id==target['sources'][0])
    changed.id='reimported-'+changed.id
    monkeypatch.setattr(jobs,'cached_inspect',lambda *args:deepcopy(fresh))
    repair(store,original['id'],reimport=True)
    saved=store.get(original['id'])
    matching=next(u for u in saved['plan']['utterances'] if changed.id in u['sources'])
    assert matching['seed']==43 and clip_key(matching,saved)==keep
    cleanup(store,apply=True)
    assert valid_clip(store,keep) and malformed.is_dir()

    # A split or moved occurrence could no longer recover this exact selected take.
    changed.source+=' Additional source sentence.'
    snapshot=store.get(original['id'])
    with pytest.raises(Error) as conflict:
        repair(store,original['id'],reimport=True)
    assert conflict.value.code=='repair_rebase_conflict'
    assert store.get(original['id'])==snapshot and valid_clip(store,keep)

@pytest.mark.parametrize('legacy',[True,False])
def test_reimport_retires_obsolete_automatic_takes_and_keeps_reusable_selections(job,monkeypatch,legacy):
    from copy import deepcopy
    from audiobook import jobs

    store,original,_ = job
    changed,unchanged = original['plan']['utterances'][0],original['plan']['utterances'][-1]
    automatic = {'limit':8,'reasons':['critical_word']}
    repair(store,original['id'],retake=changed['id'],automatic=automatic)
    repair(store,original['id'],retake=unchanged['id'],automatic=automatic)
    if not legacy:
        repair(store,original['id'],retake=unchanged['id'])
    saved = store.get(original['id'])
    if legacy:
        for record in saved['automatic_retakes']:
            record.pop('seed')
        store.save(saved)
    selected = saved['plan']['utterances'][-1]
    fresh = jobs.document(deepcopy(original))
    old = next(block for block in fresh.blocks if block.id==changed['sources'][0])
    old.source = 'The dose is zero point zero eight milligrams.'
    stable = next(block for block in fresh.blocks if block.id==unchanged['sources'][0])
    stable.id = 'reimported-'+stable.id
    monkeypatch.setattr(jobs,'cached_inspect',lambda *args:deepcopy(fresh))

    repair(store,original['id'],reimport=True)
    final = store.get(original['id'])
    new = next(unit for unit in final['plan']['utterances'] if 'The dose' in unit['text'])
    retained = next(unit for unit in final['plan']['utterances'] if stable.id in unit['sources'])
    assert new.get('seed',42)==42
    assert retained['seed']==selected['seed'] and clip_key(retained,final)==clip_key(selected,saved)
    assert jobs.take_selection(changed) not in final['retakes']
    assert final['automatic_retakes'][0]==saved['automatic_retakes'][0]


def test_reimport_protects_a_manual_retake_after_an_automatic_one(job,monkeypatch):
    from copy import deepcopy
    from audiobook import jobs

    store,original,_ = job
    selected = original['plan']['utterances'][1]
    repair(store,original['id'],retake=selected['id'],automatic={'limit':8,'reasons':['critical_word']})
    repair(store,original['id'],retake=selected['id'])
    fresh = jobs.document(deepcopy(original))
    next(block for block in fresh.blocks if block.id==selected['sources'][0]).source = 'A revised passage.'
    monkeypatch.setattr(jobs,'cached_inspect',lambda *args:deepcopy(fresh))
    previous = store.get(original['id'])
    with pytest.raises(Error) as error:
        repair(store,original['id'],reimport=True)
    assert error.value.code=='repair_rebase_conflict'
    assert store.get(original['id'])==previous


@pytest.mark.parametrize('direction',['automatic','fallback','manual'])
def test_reimport_rebases_automatic_directions_and_protects_authored_policy(tmp_path,direction):
    from audiobook import jobs,performance,planner

    source = tmp_path/'dialogue.rtf'
    source.write_bytes(br'{\rtf1\ansi\u8220?Did {\i you} see the {\deleted cold}{\revised warm} lantern?'
                       br'\u8221? she asked.\par}')
    store = Store(tmp_path/'state')
    saved = store.get(create(store,source,output=tmp_path)['job'])
    old = jobs.document(saved)
    block, = old.blocks
    block.source = block.source.replace('the warm lantern','the coldwarm lantern')
    policy = saved['plan']['policy']
    if direction=='manual':
        document_policy = policy.setdefault('document',{'source_sha256':old.source_sha256})
        document_policy['performance'] = {'passage_instructions':{
            block.id:{'text':block.source,'instruction':'Put stress on “you”.'},
        }}
    saved['document'] = old.json()
    saved['plan'] = planner.plan(old,policy)
    runtime,models,archives = performance.pinned_backends()
    saved['backend'] = {'profile':'cpu-q8','runtime_revision':runtime,'runtime_platform':'linux_x86_64',
                        'runtime_archive_sha256':archives['linux_x86_64'],'model_sha256':models['cpu-q8'],
                        'settings':{'device':'cpu'}}
    saved['voice'] = {'name':'Control','reference_sha256':'e'*64,'transcript':'Reference words.'}
    candidate = next(u['performance_candidate'] for u in saved['plan']['utterances'] if 'performance_candidate' in u)
    history = [{**candidate,'candidate':candidate['id']}] if direction=='fallback' else []
    saved['performance_fallbacks'] = history
    performance.bind(saved['plan'],saved['backend'],saved['voice'],fallbacks=history)
    store.save(saved)

    if direction=='manual':
        previous = store.get(saved['id'])
        with pytest.raises(Error) as error:
            repair(store,saved['id'],reimport=True)
        assert error.value.code=='repair_rebase_conflict'
        assert store.get(saved['id'])==previous
        return
    repair(store,saved['id'],reimport=True)
    final = store.get(saved['id'])
    current = next(u for u in final['plan']['utterances'] if 'lantern' in u['text'])
    assert current['text']=='“Did you see the warm lantern?” she asked.'
    assert current['performance']['recipe']=='contrastive_emphasis'
    assert current['performance']['evidence'][0]['target_span']==[5,8]
    assert current['performance_candidate']['id']!=candidate['id']
    if history:
        assert final['performance_fallbacks']==[{**history[0],'retired_after_reimport':True}]


def test_repair_pins_old_rule_until_explicit_upgrade(job):
    from audiobook.jobs import document
    from audiobook.planner import plan
    s,j,_=job; j['plan']=plan(document(j),rule_revision='faithful-1'); s.save(j)
    repair(s,j['id'],alias='mg=milligrams'); assert s.get(j['id'])['plan']['rule_revision']=='faithful-1'
    from audiobook.planner import RULES
    repair(s,j['id'],upgrade_rules=True); assert s.get(j['id'])['plan']['rule_revision']==RULES

def test_advisory_speech_review_is_durable_and_resume_does_not_clear_it(job):
    s,j,_=job; render(s,j['id']); j=s.get(j['id']); j.update(audio_gate=True,audio_gate_approved_plan=None,audio_gate_checked_plan=j['plan']['plan_sha256'],audio_gate_checked_takes=take_signature(s,j),audio_review=[{'utterance':'u00001','clip_key':j['clips']['u00001'],'pcm_sha256':valid_clip(s,j['clips']['u00001'])['sha256'],'sources':j['plan']['utterances'][0]['sources'],'flags':['Negation disagreement requires listening.'],'report':'qa.json'}]); s.save(j)
    from audiobook.qa import accept
    from audiobook.speech_compare import POLICY
    with pytest.raises(Error,match='comparison policy changed'):accept(s,j['id'],'u00001','A stale comparison cannot approve this signal fixture.')
    j=s.get(j['id']);j['audio_gate_checked_comparison_policy']=POLICY;s.save(j)
    ready=render(s,j['id'])
    assert ready['status']=='ready' and ready['speech_review']['first_passages']==['u00001']
    assert not s.get(j['id']).get('audio_acceptances')
    assert 'exact' not in ready['speech_alerts'][0]['location'][0]
    from audiobook.qa import accept
    approved=accept(s,j['id'],'u00001','Synthetic control-flow test approval, not human release evidence.'); assert approved['status']=='ready'


def test_changed_review_cannot_be_accepted_without_new_qa(job):
    from audiobook.qa import accept
    s,j,_=job; render(s,j['id']); j=s.get(j['id']); j.update(audio_gate=True,audio_gate_approved_plan=None,audio_review=[{'utterance':'u00001','clip_key':j['clips']['u00001'],'sources':j['plan']['utterances'][0]['sources'],'flags':['Check reading.'],'report':'qa.json'}]); s.save(j); repair(s,j['id'],retake='u00001')
    with pytest.raises(Error,match='changed'): accept(s,j['id'],'u00001','Checked previous take only.')

@pytest.mark.parametrize('previous_schema',range(1,13))
def test_prerelease_schemas_migrate_without_changing_payload(job,previous_schema):
    from audiobook.core import SCHEMA
    s,j,_=job; original=s.db.execute('SELECT payload FROM jobs WHERE id=?',(j['id'],)).fetchone()[0]; s.db.execute(f'PRAGMA user_version={previous_schema}');s.db.commit();s.db.close()
    migrated=Store(s.root);assert migrated.db.execute('PRAGMA user_version').fetchone()[0]==SCHEMA;assert migrated.db.execute('SELECT payload FROM jobs WHERE id=?',(j['id'],)).fetchone()[0]==original

def test_current_store_opens_without_taking_a_writer_lock(job):
    from contextlib import closing

    writer,saved,_ = job
    writer.db.execute('BEGIN IMMEDIATE')
    try:
        with closing((review:=Store(writer.root)).db):
            assert review.get(saved['id'])==saved
    finally:
        writer.db.rollback()


def test_current_schema_repairs_missing_ticket_table(tmp_path):
    from contextlib import closing

    with closing((store:=Store(tmp_path/'state')).db):
        store.db.execute('DROP TABLE cast_tickets')
        store.db.commit()
    with closing((repaired:=Store(tmp_path/'state')).db):
        assert repaired.db.execute('SELECT count(*) FROM cast_tickets').fetchone()==(0,)


def test_accepting_unchanged_old_review_cannot_approve_a_changed_other_take(job):
    from audiobook.qa import accept
    s,j,_=job;render(s,j['id']);j=s.get(j['id']);first=j['plan']['utterances'][0];last=j['plan']['utterances'][-1]
    j.update(audio_gate=True,audio_gate_approved_plan=None,audio_gate_checked_plan=j['plan']['plan_sha256'],audio_review=[{'utterance':first['id'],'clip_key':j['clips'][first['id']],'sources':first['sources'],'flags':['Check reading.'],'report':'old-report.json'}]);s.save(j)
    repair(s,j['id'],retake=last['id'])
    with pytest.raises(Error,match='plan changed'):accept(s,j['id'],first['id'],'Old unchanged reading does not qualify a changed different take.')
    assert s.get(j['id'])['audio_gate_approved_plan'] is None

def test_interrupt_with_closed_stdout_keeps_meaningful_exit(tmp_path):
    code='import os,sys; import audiobook.cli as c\ndef stop(_): raise KeyboardInterrupt\nc.doctor=stop\nos.close(1)\nsys.exit(c.main(["--home",sys.argv[1],"doctor"]))'
    r=subprocess.run([sys.executable,'-c',code,str(tmp_path/'closed-output')],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    assert r.returncode==130 and not r.stderr

def test_parallel_checkpoint_deduplicates_identical_missing_takes(job,monkeypatch):
    import audiobook.jobs as module
    import copy,threading,time
    s,j,_=job
    for p in (s.root/'clips').iterdir(): s.safe_remove(p)
    original=j['plan']['utterances'][0];duplicate=copy.deepcopy(original);duplicate['id']='u00003';duplicate['chapter']='Repeated'
    j['plan']['utterances'].append(duplicate);j['backend']['settings']={'parallel':2};s.save(j)
    calls=[];lock=threading.Lock();active=[0,0]
    class Fake:
        def __init__(self,*args):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def speech(self,text,voice,seed=42):
            with lock: calls.append(text);active[0]+=1;active[1]=max(active)
            time.sleep(.03)
            with lock:active[0]-=1
            data=(np.sin(np.arange(RATE*3)*2*np.pi*200/RATE)*10000).astype('<i2').tobytes()
            return validate_pcm(data)
    monkeypatch.setattr(module,'Engine',Fake)
    monkeypatch.setattr(module,'RENDER_PROGRESS_INTERVAL',60)
    saves = []
    save = s.save

    def record_save(state, **options):
        saves.append((state['status'], len(state['clips'])))
        save(state, **options)

    monkeypatch.setattr(s,'save',record_save)
    result=render(s,j['id']);saved=s.get(j['id'])
    assert result['status']=='ready' and len(calls)==2 and active[1]==2
    assert saved['clips']['u00001']==saved['clips']['u00003']
    assert saved['progress']['completed_utterances']==3
    assert all(count==0 for status,count in saves if status=='rendering')
    assert ('ready',3) in saves
    companion=json.loads((Path(result['output'])/'companion.json').read_text())
    assert [u['id'] for u in companion['segments']]==['u00001','u00002','u00003']

def test_parallel_interrupt_stops_requests_before_join():
    from audiobook.jobs import generate_takes
    import threading
    stopped=threading.Event();both=threading.Barrier(2)
    class Fake:
        def speech(self,text,voice,seed=42):
            both.wait(timeout=2)
            if text=='interrupt':raise KeyboardInterrupt
            assert stopped.wait(2),'joining a live stream would block recovery'
            raise Error('stopped','Stopped own stream.')
        def __exit__(self,*args):stopped.set()
    todo=[({'id':'u1','text':'interrupt'},'a'),({'id':'u2','text':'waiting'},'b')]
    with pytest.raises(KeyboardInterrupt):list(generate_takes(Fake(),{'voice':{}},todo,2))
    assert stopped.is_set()

def test_publication_label_does_not_invalidate_speech(job):
    s,j,_=job;keys=[clip_key(u,j) for u in j['plan']['utterances']]
    j['publication_label']='AI-generated comparison';s.save(j)
    assert keys==[clip_key(u,j) for u in j['plan']['utterances']]
    result=render(s,j['id']);probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_format','-of','json',str(Path(result['output'])/'book.m4b')]))
    assert probe['format']['tags']['title'].endswith('AI-generated comparison')

def test_voice_clone_can_preserve_saved_default(tmp_path):
    import wave
    from audiobook.cli import main
    s=Store(tmp_path/'state');writejson(s.root/'preferences.json',{'voice':'existing','other_preference':'protected'})
    audio=tmp_path/'reference.wav';text=tmp_path/'transcript.txt';text.write_text('A reference for a control-flow test, not a qualified narrator.')
    with wave.open(str(audio),'wb') as w:
        w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE);w.writeframes((np.sin(np.arange(RATE*3)*2*np.pi*200/RATE)*10000).astype('<i2').tobytes())
    assert main(['--home',str(s.root),'voice','clone','isolated','--reference',str(audio),'--transcript-file',str(text),'--no-default'])==0
    assert json.loads((s.root/'preferences.json').read_text())=={'voice':'existing','other_preference':'protected'}
    assert (s.root/'voices/isolated/voice.json').exists()

def test_cached_excerpt_preserves_consecutive_passages_without_waiting_for_writer(job,tmp_path):
    from audiobook.jobs import excerpt
    import wave
    s,j,_=job;original=s.get(j['id'])
    # The source has two completed sequential utterances. An active writer must not block listening.
    with s.lock():result=excerpt(s,j['id'],'u00001',2,tmp_path/'listen')
    receipt=json.loads(Path(result['receipt']).read_text())
    assert result['utterances']==[u['id'] for u in j['plan']['utterances']]
    assert [u['text'] for u in receipt['utterances']]==[u['text'] for u in j['plan']['utterances']]
    assert receipt['seconds']==6.3 and receipt['ready_publication'] is False
    with wave.open(result['audio']) as w:assert w.getnframes()==RATE*6+7200
    assert s.get(j['id'])==original
    with pytest.raises(Error,match='already exists'):excerpt(s,j['id'],'u00001',2,tmp_path/'listen')
    k=clip_key(j['plan']['utterances'][1],j);s.safe_remove(s.root/'clips'/k)
    with pytest.raises(Error,match='u00002'):excerpt(s,j['id'],'u00001',2,tmp_path/'must-not-skip')
    assert not (tmp_path/'must-not-skip').exists()

def test_status_reconciles_a_real_killed_writer_without_losing_audio(job):
    from audiobook.jobs import summary
    s,j,_=job
    j['clips']={u['id']:clip_key(u,j) for u in j['plan']['utterances']};s.save(j);before=dict(j['clips'])
    code='from audiobook.core import Store; import sys; s=Store(sys.argv[1]);\nwith s.lock():\n j=s.get(sys.argv[2]);j["status"]="rendering";s.save(j);print("locked",flush=True);sys.stdin.read()'
    p=subprocess.Popen([sys.executable,'-c',code,str(s.root),j['id']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    try:
        assert p.stdout.readline().strip()=='locked'
        assert summary(s,s.get(j['id']))['status']=='rendering'
        p.kill();p.wait(5)
        result=summary(s,s.get(j['id']))
        assert result['status']=='paused' and result['error']['code']=='worker_interrupted'
        saved=s.get(j['id']);assert saved['clips']==before and all(valid_clip(s,k) for k in before.values())
        assert render(s,j['id'])['status']=='ready'
    finally:
        if p.poll() is None:p.kill();p.wait()

def test_stale_pid_file_cannot_keep_an_orphaned_assembly_active(job):
    from audiobook.jobs import summary
    s,j,_=job;j['status']='assembling';s.save(j)
    (s.root/'runtime/writer.lock').write_text(str(os.getpid()))
    result=summary(s,s.get(j['id']))
    assert result['status']=='paused' and result['error']['code']=='worker_interrupted'





def test_unknown_future_rules_refuse_repair_without_changing_saved_payload(job):
    s,j,source=job;j['plan']['rule_revision']='faithful-999';j['plan'].pop('plan_sha256');j['plan']['plan_sha256']=key(j['plan']);s.save(j)
    before=s.db.execute('select payload from jobs where id=?',(j['id'],)).fetchone()[0];original=Path(j['snapshot']).read_bytes()
    with pytest.raises(Error,match='not supported') as error:repair(s,j['id'],alias='mg=milligrams')
    assert error.value.code=='newer_rules'
    assert s.db.execute('select payload from jobs where id=?',(j['id'],)).fetchone()[0]==before
    assert Path(j['snapshot']).read_bytes()==original
    assert all(valid_clip(s,clip_key(u,j)) for u in j['plan']['utterances'])


def test_upgrading_saved_reader_keeps_reviewed_speaker_and_unchanged_clip_keys(tmp_path):
    from audiobook.jobs import document,finalize_intake

    store = Store(tmp_path/'state')
    path = tmp_path/'harbor.txt'
    path.write_text('Project Gutenberg’s The Coast, by Jane Doe\n\n'
                    '*** START OF THIS PROJECT GUTENBERG EBOOK THE COAST ***\n\n'
                    '“Stay,” said Iris.\n\n“Come back,” said Maya.\n\n“Of course.”\n\n'
                    'It is due at Oxford at 11:30.\n\nThe last lantern was still glowing.\n\n'
                    'End of Project Gutenberg’s The Coast, by Jane Doe\n\n'
                    '*** END OF THIS PROJECT GUTENBERG EBOOK THE COAST ***\n',encoding='utf-8')
    jid = create(store,path,policy={'full_cast':{}},output=tmp_path)['job']
    saved = store.get(jid)
    doc = document(saved)
    block = next(b for b in doc.blocks if 'Of course' in b.source)
    role = next(r['id'] for r in saved['plan']['full_cast']['roles'] if r['label']=='Maya')
    span = dict(block=block.id,start=0,end=len(block.source),speaker=role,reviewed=True,
                reason='Reviewed dialogue.',expected_source_sha256=digest(block.source.encode()))
    config = {'source_sha256':doc.source_sha256,'roles':{role:{'label':'Maya'}},'spans':[span]}
    saved['backend'] = {'test':'request identities only'}
    saved['voice'] = {'name':'control','reference_sha256':'0'*64,'transcript':'Control.'}
    finalize_intake(store,saved,doc,{'full_cast':config},None,None,rule_revision='faithful-594')

    def keys():
        job = store.get(jid)
        units = job['plan']['utterances']
        assert job['document']==doc.json()
        assert any(u['cast']['label']=='Maya' and u['text']==block.source for u in units)
        return {u['text']:clip_key(u,job) for u in units}

    original = keys()
    repair(store,jid,reimport=True)
    assert keys()==original
    repair(store,jid,upgrade_rules=True)
    changed = keys()
    assert 'It is due at Oxford at eleven thirty.' in changed
    assert all('End of Project Gutenberg' not in text for text in changed)
    assert {text for text in original if text not in changed}=={
        'It is due at Oxford at one one colon three zero.', 'End of Project Gutenberg’s The Coast, by Jane Doe'}
    assert all(original[text]==changed[text] for text in original.keys() & changed.keys())
    take = next(u for u in store.get(jid)['plan']['utterances'] if u['text']==block.source)
    repair(store,jid,retake=take['id'])
    retaken = keys()
    assert [text for text in changed if changed[text]!=retaken[text]]==[block.source]
    repair(store,jid,reimport=True)
    assert keys()==retaken
