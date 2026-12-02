"""Model residency/lifecycle controls use tone speech and substitute ASR."""
import json
from pathlib import Path
from threading import Event
import numpy as np
import pytest
from audiobook import jobs,pipeline,qa_cache
from audiobook.asr_fluid import Recipe
from audiobook.backend import ResidentEngineSession,validate_pcm
from audiobook.core import Error,RATE,writejson
from test_media import prepared
from test_pipeline import observer


def pending_book(tmp_path,monkeypatch):
    source=tmp_path/'book.md'
    source.write_text('\n\n'.join(f'Chapter {name}.\n\nThis is the complete {name} passage.' for name in ('Alpha','Beta','Gamma','Delta')))
    store,job=prepared(tmp_path,source)
    for k in {jobs.clip_key(u,job) for u in job['plan']['utterances']}:store.safe_remove(store.root/'clips'/k)
    observer(monkeypatch)
    return store,job


def engine_control(monkeypatch,fail_after=None):
    events=[];state={'live':False,'calls':0}
    class Engine:
        def __init__(self,*a):pass
        def __enter__(self):
            assert not state['live'];state['live']=True;events.append('start');return self
        def __exit__(self,*a):
            assert state['live'];state['live']=False;events.append('exit')
        def speech(self,text,voice,seed=42):
            assert state['live'];state['calls']+=1
            if fail_after is not None and state['calls']>fail_after:raise Error('controlled_failure','Resident test generation failed.')
            data=(np.sin(np.arange(RATE)*2*np.pi*440/RATE)*10000).astype('<i2').tobytes()
            return validate_pcm(data)
    monkeypatch.setattr(jobs,'Engine',Engine)
    return events,state


def test_model_stays_resident_across_batches_observations_and_rest(tmp_path,monkeypatch):
    store,job=pending_book(tmp_path,monkeypatch);events,state=engine_control(monkeypatch)
    observe=pipeline.qa_cache.observe;write=pipeline.writejson;rests=[]
    def observation(*args,**kwargs):
        assert state['live'];events.append('observe');return observe(*args,**kwargs)
    def checkpoint(path,data):
        if data['phase']=='resident_rest':
            assert state['live'];rests.append(data['new_takes_this_run'])
        write(path,data)
    monkeypatch.setattr(pipeline.qa_cache,'observe',observation)
    monkeypatch.setattr(pipeline,'writejson',checkpoint)
    result=pipeline.run(store,job['id'],Path('/unused'),Path('/unused'),batch_takes=2,resident=True,batch_rest_seconds=.01)
    assert result['status']=='ready' and events.count('start')==events.count('exit')==1
    assert events[0]=='start' and events[-1]=='exit' and len(rests)>=1 and not state['live']
    assert len(store.get(job['id'])['clips'])==len(job['plan']['utterances'])
    saved=json.loads((store.path(job)/'pipeline.json').read_text())
    assert saved['resident_engine_starts']==1 and saved['resident_model'] is True


def test_cached_resident_pipeline_never_starts_a_model(tmp_path,monkeypatch):
    source=tmp_path/'book.md';source.write_text('Entirely cached complete source.')
    store,job=prepared(tmp_path,source);observer(monkeypatch)
    def forbidden(*a):pytest.fail('Cached resident completion must remain model-free.')
    monkeypatch.setattr(jobs,'Engine',forbidden)
    assert pipeline.run(store,job['id'],Path('/unused'),Path('/unused'),resident=True)['status']=='ready'


@pytest.mark.parametrize('mode', ['overlap', 'low_memory', 'cpu', 'retry'])
def test_resident_fluid_checks_committed_pcm_while_synthesis_continues(tmp_path,monkeypatch,mode):
    observe = qa_cache.observe
    store, job = pending_book(tmp_path,monkeypatch)
    monkeypatch.setattr(qa_cache, 'observe', observe)
    monkeypatch.setattr(qa_cache, 'BATCH_SIZE', 2)
    events, engine = engine_control(monkeypatch)
    monkeypatch.setattr(pipeline, 'memory_available', lambda: pipeline.BOOK_RAM_HEADROOM
                        if mode != 'low_memory' or engine['calls'] >= 4 else 0)
    started = Event()
    speech = jobs.Engine.speech
    words = {unit['id']:unit['text'] for unit in job['plan']['utterances']}
    words.update({jobs.clip_key(unit, job):unit['text'] for unit in job['plan']['utterances']})
    checked = []

    def synthesize(self, *args, **kwargs):
        if engine['calls'] == 2 and mode in ('overlap','retry'):
            assert started.wait(5), 'The observer must start before the third take is rendered.'
        data, receipt = speech(self, *args, **kwargs)
        return data, {**receipt, 'actual_device':'cpu' if mode == 'cpu' else 'Vulkan0'}

    def recognize(_python, _model, clips):
        during_render = clips[0]['utterance'] == Path(clips[0]['path']).parent.name
        checked.append(during_render)
        if during_render:
            assert engine['live']
            for clip in clips:
                assert Path(clip['path']).is_file() and Path(clip['path']).with_name('receipt.json').is_file()
            started.set()
            if mode == 'retry':
                raise Error('fixture_asr', 'Controlled staging failure.')
        return [{'text':words[clip['utterance']], 'segments':[], 'seconds':1, 'timing_kind':'unavailable'}
                for clip in clips]

    monkeypatch.setattr(jobs.Engine, 'speech', synthesize)
    monkeypatch.setattr(qa_cache, 'recognize', recognize)
    result = pipeline.run(store, job['id'], Path('/unused'), Recipe('/unused', '/unused'),
                          batch_takes=4, max_new_takes=4, resident=True)
    state = json.loads((store.path(job)/'pipeline.json').read_text())
    assert state['observed_unique_takes'] == 4
    assert state['overlapped_observations'] == (2 if mode == 'overlap' else 0)
    assert state['observation_overlap_failures'] == (1 if mode == 'retry' else 0)
    assert checked == {'overlap':[True,False], 'low_memory':[False,False], 'cpu':[False,False],
                       'retry':[True,False,False]}[mode]
    assert result['status'] == 'paused' and not jobs.final_path(job).exists()
    assert events.count('start') == events.count('exit') == 1


def test_staged_observation_cannot_attach_to_replaced_pcm(tmp_path,monkeypatch):
    source = tmp_path/'book.md'
    source.write_text('A complete source sentence.')
    store, job = prepared(tmp_path,source)
    take = job['plan']['utterances'][0]
    clip = jobs.clip_key(take, job)
    receipt = {**jobs.valid_take(store, job, take, clip), 'voice_sha256':'fixture-voice'}
    writejson(store.root/'clips'/clip/'receipt.json', receipt)
    identity = {'profile':'substitute'}
    monkeypatch.setattr(qa_cache, 'observer_identity', lambda *_: identity)

    def replace(_python, _model, clips):
        path = Path(clips[0]['path'])
        path.write_bytes(bytes(path.stat().st_size))
        return [{'text':take['text'], 'segments':[], 'seconds':1, 'timing_kind':'unavailable'}]

    monkeypatch.setattr(qa_cache, 'recognize', replace)
    with pytest.raises(Error, match='Speech changed during ASR'):
        qa_cache.cache_committed(store.root, [(clip,receipt)], '/unused', '/unused', identity)
    assert not qa_cache.observation_path(store, clip, receipt['sha256'], identity).exists()


def test_large_resident_batch_stages_multiple_groups_before_required_review(tmp_path,monkeypatch):
    from concurrent.futures import Future

    observe = qa_cache.observe
    store, job = pending_book(tmp_path,monkeypatch)
    monkeypatch.setattr(qa_cache, 'observe', observe)
    monkeypatch.setattr(qa_cache, 'BATCH_SIZE', 2)
    monkeypatch.setattr(pipeline, 'memory_available', lambda: pipeline.BOOK_RAM_HEADROOM)
    events, engine = engine_control(monkeypatch)
    speech = jobs.Engine.speech
    lines = {unit['id']:unit['text'] for unit in job['plan']['utterances']}
    lines.update({jobs.clip_key(unit, job):unit['text'] for unit in job['plan']['utterances']})
    dispatched_at = []

    class AvailableExecutor:
        def __init__(self, max_workers):
            assert max_workers==1

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def submit(self, task, *args):
            dispatched_at.append(engine['calls'])
            completed = Future()
            completed.set_result(task(*args))
            return completed

    def synthesize(self, *args, **kwargs):
        data, receipt = speech(self, *args, **kwargs)
        return data, {**receipt,'actual_device':'Vulkan0'}

    def recognize(_python, _model, clips):
        return [{'text':lines[clip['utterance']], 'segments':[], 'seconds':1, 'timing_kind':'unavailable'}
                for clip in clips]

    monkeypatch.setattr(pipeline, 'ThreadPoolExecutor', AvailableExecutor)
    monkeypatch.setattr(jobs.Engine, 'speech', synthesize)
    monkeypatch.setattr(qa_cache, 'recognize', recognize)
    result = pipeline.run(store, job['id'], Path('/unused'), Recipe('/unused','/unused'),
                          batch_takes=8, resident=True)
    state = json.loads((store.path(job)/'pipeline.json').read_text())
    assert dispatched_at==[2,4,6]
    assert state['overlapped_observations']==6 and state['observed_unique_takes']==8
    assert state['observation_overlap_failures']==0 and result['status']=='ready'
    assert events==['start','exit']


@pytest.mark.parametrize('mode', ['vulkan', 'low_memory', 'cpu', 'nonresident'])
def test_resident_timing_keeps_the_model_only_when_the_cpu_checks_fit(monkeypatch, mode):
    from audiobook import asr_fluid, continued_dialogue, full_cast, quote_timing

    events, engine = engine_control(monkeypatch)
    profile = 'cpu-q8' if mode=='cpu' else 'vulkan-f16'
    job = {'backend':{'profile':profile}}
    selected = [({'id':name},name) for name in ('opening','timed','closing')]
    keep_loaded = mode=='vulkan'
    monkeypatch.setattr(asr_fluid, 'memory_available', lambda: asr_fluid.BOOK_RAM_HEADROOM *
                        (1 if mode=='low_memory' else 2))
    monkeypatch.setattr(continued_dialogue, 'selection', lambda *_: None)
    monkeypatch.setattr(quote_timing, 'active', lambda _job, unit: unit['id']=='timed')
    monkeypatch.setattr(full_cast, 'effective_voice', lambda *_: None)

    def generate(engine_instance, _job, takes, parallel):
        for unit, clip in takes:
            data, receipt = engine_instance.speech(unit['id'], None)
            yield unit, clip, data, receipt, 0

    def render(_store, _job, unit, _clip, synthesize):
        for _ in range(2):
            data, receipt = synthesize(unit['id'], {})
            assert engine['live'] is keep_loaded
        return data, receipt

    monkeypatch.setattr(jobs, 'generate_takes', generate)
    monkeypatch.setattr(jobs, 'speak_text', lambda e, _j, text, voice, _options: e.speech(text, voice))
    monkeypatch.setattr(quote_timing, 'render', render)
    with ResidentEngineSession(None, factory=jobs.Engine) as session:
        records = list(jobs.generate_with_timing(None, job, selected, 1,
                                                 session if mode!='nonresident' else None))
    assert [unit['id'] for unit, *_ in records]==['opening','timed','closing']
    assert engine['calls']==4 and events==['start','exit'] * (1 if keep_loaded else 4)


def test_generation_failure_closes_resident_engine_and_retains_prior_commit(tmp_path,monkeypatch):
    store,job=pending_book(tmp_path,monkeypatch);events,state=engine_control(monkeypatch,fail_after=1)
    with pytest.raises(Error,match='Resident test generation failed'):
        pipeline.run(store,job['id'],Path('/unused'),Path('/unused'),batch_takes=1,resident=True)
    assert events.count('start')==events.count('exit')==1 and not state['live']
    current=store.get(job['id']);assert len(current['clips'])==1
    assert all(jobs.valid_clip(store,k) for k in current['clips'].values())
    assert not jobs.final_path(current).exists()


def test_user_pause_during_resident_rest_closes_engine_without_new_dispatch(tmp_path,monkeypatch):
    store,job=pending_book(tmp_path,monkeypatch);events,state=engine_control(monkeypatch)
    write=pipeline.writejson
    def checkpoint(path,data):
        write(path,data)
        if data['phase']=='resident_rest':
            current=store.get(job['id']);current.update(status='paused',error={'code':'user_paused'});store.save(current)
    monkeypatch.setattr(pipeline,'writejson',checkpoint)
    with pytest.raises(KeyboardInterrupt):
        pipeline.run(store,job['id'],Path('/unused'),Path('/unused'),batch_takes=1,resident=True,batch_rest_seconds=1)
    assert state['calls']==1 and not state['live'] and events.count('exit')==1
    current=store.get(job['id']);assert current['status']=='paused' and len(current['clips'])==1


def test_resident_session_rejects_backend_drift_and_cleans_once(monkeypatch):
    events,state=engine_control(monkeypatch)
    with ResidentEngineSession(None,factory=jobs.Engine) as session:
        with session.use({'model':'first'}):pass
        with session.use({'model':'first'}):pass
        with pytest.raises(Error,match='configuration changed'):
            with session.use({'model':'other'}):pytest.fail('Changed model must not be used.')
        assert session.starts==1 and state['live']
    assert events==['start','exit']
    with pytest.raises(Error,match='explicitly restart'):
        with session.use({'model':'first'}):pytest.fail('Closed session must not auto-restart.')


@pytest.mark.parametrize('kwargs',[{'batch_rest_seconds':1},{'resident':True,'batch_rest_seconds':float('nan')},{'resident':True,'batch_rest_seconds':-1}])
def test_invalid_resident_budget_is_rejected_before_state_access(kwargs):
    with pytest.raises(Error):pipeline.run(None,'unused',Path('/unused'),Path('/unused'),**kwargs)
