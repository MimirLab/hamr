"""Pipeline lifecycle controls use tones/substitute ASR, not voice certification."""
import json
from pathlib import Path
import numpy as np
import pytest
from test_media import prepared
from test_listening_findings import matching_observations
from audiobook import jobs,pipeline
from audiobook.core import RATE,Error
from audiobook.backend import validate_pcm
from audiobook.qa import flag


def observer(monkeypatch):
    matching_observations(monkeypatch)
    monkeypatch.setattr('audiobook.qa_cache.observer_identity',lambda *a:{'model_files':{'control':'Substitute ASR control only'}})


@pytest.mark.parametrize(('second_reads_original','verify_replacement','expected_seeds','status'),[
    ('Not.',True,[42,43,44],'ready'),
    ('That.',True,[42],'needs_review'),
    ('Not.',False,[42,43],'needs_review'),
])
def test_directed_negation_retake_keeps_words_and_checks_each_replacement(
    tmp_path,monkeypatch,second_reads_original,verify_replacement,expected_seeds,status,
):
    from audiobook import qa, qa_cache
    from audiobook.core import digest, filehash, key, loadjson

    source = tmp_path/'passage.md'
    source.write_text('That.',encoding='utf-8')
    store, job = prepared(tmp_path,source)
    [unit] = job['plan']['utterances']
    direction = {'synthesis':unit['text'],'instruction':'Give the words stronger projection.','cfg_scale':1}
    unit['performance'] = direction
    job['plan']['performance']['bound'] = True
    job['plan']['plan_sha256'] = key({k:v for k,v in job['plan'].items() if k!='plan_sha256'})
    store.save(job)
    primary,secondary = Path('/fixture-primary'),Path('/fixture-secondary')
    requests = []
    seeds_by_pcm = {}

    def identity(_python,model,_worker):
        return {'model_files':{'model.bin':model.name}}

    def reading(seed,model,seconds):
        if seed==42:
            heard = 'Not.' if model==primary else second_reads_original
        elif seed==43 and model==secondary:
            heard = ''
        else:
            heard = 'That.'
        return {'text':heard,'seconds':seconds,
                'segments':[{'start':0,'end':seconds,'text':heard,'avg_logprob':0}] if heard else []}

    def observe(state,current,units,python,model):
        rows = []
        for item in units:
            receipt = jobs.valid_take(state,current,item,jobs.clip_key(item,current))
            raw = reading(seeds_by_pcm[receipt['sha256']],model,receipt['seconds'])
            rows.append({**raw,'utterance':item['id'],'pcm_sha256':receipt['sha256'],
                         'audio_seconds':receipt['seconds'],'audio_samples':receipt['samples']})
        return rows,identity(python,model,None),{}

    def recognize(_python,model,clips):
        rows = []
        for clip in clips:
            pcm = Path(clip['path'])
            seed = seeds_by_pcm[filehash(pcm)]
            if seed!=42 and not verify_replacement:
                raise Error('asr_failed','No independent replacement observation.')
            rows.append(reading(seed,model,pcm.stat().st_size/(2*RATE)))
        return rows

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42,instruction=None,cfg_scale=1):
            requests.append((text,seed,instruction))
            pcm = (10000*np.sin(np.arange(RATE)*2*np.pi*(220+seed)/RATE)).astype('<i2').tobytes()
            seeds_by_pcm[digest(pcm)] = seed
            return validate_pcm(pcm)

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(qa_cache,'observer_identity',identity)
    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'recognize',recognize)
    result = pipeline.run(store,job['id'],Path('/fixture'),primary,secondary,max_retakes=2)
    saved = store.get(job['id'])
    assert result['status']==status
    assert requests==[('That.',seed,direction['instruction']) for seed in expected_seeds]
    assert saved['plan']['utterances'][0]['text']==unit['text']
    assert saved['plan']['utterances'][0]['performance']==direction
    assert not saved.get('audio_acceptances')
    if len(expected_seeds)>1:
        original = saved['automatic_retakes'][0]
        assert original['reasons']==['negation'] and original['previous_pcm_sha256']
        report = loadjson(store.path(saved)/f'qa-r{saved["revision"]}.json')
        [reviewed] = report['rows']
        if status=='ready':
            assert saved['automatic_retakes'][1]['reasons']==[qa.DIRECTED_NEGATION_RETRY]
            assert reviewed['replacement_negation_confirmation']['matches_reading']
            assert jobs.verify_publication(jobs.final_path(saved),saved)
        else:
            assert reviewed['flags']==[qa.RETAKEN_NEGATION_REVIEW]


def test_opening_loss_requires_two_matching_observations_of_the_complete_remaining_text():
    source = 'At sunrise Nora drew a line in the ledger.'
    shortened = 'Nora drew a line in the ledger.'

    assert pipeline.corroborated(source,shortened,shortened)=={'opening_loss'}
    for other in (source,'Sunrise, Nora drew a line in the ledger.',
                  'Nora drew a word in the ledger.', 'Drew a line in the ledger.'):
        assert 'opening_loss' not in pipeline.corroborated(source,shortened,other)
    assert 'opening_loss' not in pipeline.critical('The sky is clear. The ship is home.', 'The ship is home.')


def test_short_opening_variant_keeps_speaker_source_and_delivery_constraints():
    from audiobook import speech_text

    job = {'speech_text_revision':speech_text.REVISION}
    part = {'block':'dialogue','start':0,'end':12}
    cast = {'speaker':'character:reader','kind':'dialogue','reading_parts':[part],
            'evidence':[{**part,'turn':'quoted-turn'}]}
    unit = {'text':'“All right,”','cast':cast}
    assert speech_text.short_opening_variant(job,unit,'Right.') == (
        'unwrapped_quote_voice_sha256','All right,')
    for heard in ('All right.', 'Wrong.', 'I am right.'):
        assert speech_text.short_opening_variant(job,unit,heard) is None
    assert speech_text.short_opening_variant(job,{**unit,'cast':{**cast,'speaker':'narrator'}},'Right.') is None
    assert speech_text.short_opening_variant(job,{**unit,'performance':{'style':'whisper'}},'Right.') is None
    assert speech_text.short_opening_variant(job,{**unit,'text':'“Me—me!”'},'Me.') is None


@pytest.mark.parametrize('corroborates',[False,True])
def test_short_actor_opening_runs_through_retake_and_required_publication_checks(tmp_path,monkeypatch,corroborates):
    from audiobook import qa_cache
    from audiobook.asr_fluid import Recipe
    from audiobook.cast_name_qa import name_roles
    from audiobook.core import Store, loadjson
    from audiobook.intake import inspect_source
    from audiobook.planner import plan

    source = tmp_path/'scene.txt'
    source.write_text('“Hold fast,” said Mira.',encoding='utf-8')
    draft = plan(inspect_source(source),{'full_cast':{}})
    role = next(row['id'] for row in draft['full_cast']['roles'] if row['id']!='narrator')
    store = Store(tmp_path/'state')
    output = tmp_path/'books'
    output.mkdir()
    jid = jobs.create(store,source,voice='cast:james-burke',output=output,
                      policy={'full_cast':{'roles':{role:'cast:cave-johnson'}}})['job']
    job = store.get(jid)
    assert name_roles(job)['mira']=={role}
    job['backend'] = {'fixture':'transport-only control'}
    store.save(job)
    before = {unit['id']:unit['text'] for unit in job['plan']['utterances']}
    reply = next(unit['id'] for unit in job['plan']['utterances'] if unit['cast']['speaker']==role)
    primary = Recipe('/unused','/fixture-model')
    secondary = Path('/fixture-secondary')
    requests = []

    def identity(_python,model,_worker):
        return ({'profile':'fluid-int8','model_files':{'model.bin':'primary'}} if model==primary
                else {'model_files':{'model.bin':'secondary'}})

    def observe(store,current,units,python,model):
        rows = []
        for unit in units:
            receipt = jobs.valid_take(store,current,unit,jobs.clip_key(unit,current))
            omitted = (unit['id']==reply and unit.get('seed',42)==42 and (model==primary or corroborates))
            heard = 'Fast.' if omitted else unit['text']
            rows.append({'utterance':unit['id'],'text':heard,'pcm_sha256':receipt['sha256'],
                         'audio_seconds':receipt['seconds'],'audio_samples':receipt['samples'],
                         'segments':[{'start':0,'end':receipt['seconds'],'text':heard}]})
        return rows,identity(python,model,None),{}

    def verify_subset(store,current,targets,python,model,_excluded,**options):
        rows,checker,_ = observe(store,current,[unit for unit,_ in targets],python,model)
        return checker,{row['utterance']:row for row in rows}

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42):
            requests.append((text,seed))
            pcm = (10000*np.sin(np.arange(RATE)*2*np.pi*(220+seed)/RATE)).astype('<i2').tobytes()
            return validate_pcm(pcm)

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(qa_cache,'observer_identity',identity)
    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'observe_subset',verify_subset)
    result = pipeline.run(store,jid,Path('/unused'),primary,secondary,max_retakes=1)
    saved = store.get(jid)
    assert {unit['id']:unit['text'] for unit in saved['plan']['utterances']}==before
    assert not saved.get('audio_acceptances')
    if corroborates:
        assert result['status']=='ready' and jobs.verify_publication(jobs.final_path(saved),saved)
        assert [request for request in requests if request[1]!=42]==[('Hold fast,',43)]
        [retake] = saved['automatic_retakes']
        assert retake['reasons']==['short_opening_loss']
        report = loadjson(store.path(saved)/f'qa-r{saved["revision"]}.json')
        row = next(row for row in report['rows'] if row['utterance']==reply)
        assert row['replacement_opening_confirmation']['matches_reading']
    else:
        assert result['status']=='needs_review' and not saved['automatic_retakes']


def test_cached_pipeline_runs_required_qa_before_real_ffmpeg_publication(tmp_path,monkeypatch):
    source=tmp_path/'book.md';source.write_text('First complete source sentence.\n\nLast complete source sentence.')
    s,j=prepared(tmp_path,source);observer(monkeypatch)
    def forbidden(*a):raise AssertionError('Cached completion must not start an engine.')
    monkeypatch.setattr(jobs,'Engine',forbidden)
    result=pipeline.run(s,j['id'],Path('/unused'),Path('/unused'))
    assert result['status']=='ready' and s.get(j['id'])['audio_gate_approved_takes']==jobs.take_signature(s,s.get(j['id']))
    assert result['metrics']['semantic_qa']=='passed'
    report=json.loads((Path(result['output'])/'report.json').read_text())
    assert report['metrics']['semantic_qa']=='passed' and 'offline speech checks passed' in report['qa']
    assert report['metrics']==result['metrics']
    assert result['metrics']['clips_rendered']==0 and result['metrics']['clips_reused']==result['utterances']
    assert result['pipeline_progress']['phase']=='complete' and result['pipeline_progress']['remaining_unique_takes']==0
    state=json.loads((s.path(j)/'pipeline.json').read_text());assert state['phase']=='complete' and not state['retakes']
    assert state['remaining_unique_takes']==0 and state['pending_unique_observations']==0


def test_pipeline_saves_new_continuation_before_counting_cached_takes(tmp_path,monkeypatch):
    from audiobook import continued_dialogue, full_cast, quote_timing
    from audiobook.book_flow import finish_book
    from audiobook.core import Store
    from audiobook.intake import inspect_source
    from audiobook.planner import plan

    source = tmp_path/'scene.txt'
    source.write_text('“I could bring the lantern,” said Mira, “and light the way down.”', encoding='utf-8')
    draft = plan(inspect_source(source),{'full_cast':{}})
    role = next(row['id'] for row in draft['full_cast']['roles'] if row['id']!='narrator')
    store = Store(tmp_path/'state')
    output = tmp_path/'books'
    output.mkdir()
    created = jobs.create(store,source,voice='cast:james-burke',output=output,
                          policy={'full_cast':{'roles':{role:'cast:cave-johnson'}}})
    jid = created['job']
    job = store.get(jid)
    job['backend'] = {'fixture':'transport-only control'}
    store.save(job)
    original = {unit['id']:jobs.clip_key(unit,job) for unit in job['plan']['utterances']}
    first,report,second = job['plan']['utterances']
    pcm,receipt = validate_pcm((10000*np.sin(np.arange(RATE)*2*np.pi*220/RATE)).astype('<i2').tobytes())

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,*args,**options): return pcm,dict(receipt)

    observer(monkeypatch)
    monkeypatch.setattr('audiobook.book_flow.observer',lambda *_:(Path('/unused'),Path('/unused'),None))
    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:None)
    assert finish_book(store,jid)['status']=='ready'
    assert store.get(jid)['clips']==original
    narrator = jobs.valid_clip(store,original[report['id']])
    jobs.repair(store,jid,upgrade_rules=True)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    sides = []

    def render_continuation(_store,current,option,_synthesize):
        assert _store.get(jid)['continued_dialogue']==current['continued_dialogue']
        sides.append(option['side'])
        return pcm,dict(receipt)

    monkeypatch.setattr(continued_dialogue,'render',render_continuation)
    outcome = finish_book(store,jid)
    assert outcome['status']=='ready' and sides==[0,1]
    changed = store.get(jid)['clips']
    assert all(changed[unit['id']]!=original[unit['id']] for unit in (first,second))
    assert changed[report['id']]==original[report['id']]
    assert jobs.valid_clip(store,changed[report['id']])==narrator


def test_pipeline_replaces_take_with_a_different_cast_voice_receipt(tmp_path,monkeypatch):
    from audiobook.core import Store, atomic, key, writejson
    from audiobook.full_cast import effective_voice, voice_identity
    from audiobook.intake import inspect_source
    from audiobook.planner import plan

    source = tmp_path/'scene.txt'
    source.write_text('“Stay here,” said Mira.\n\n“Bring the lantern,” replied Jon.\n')
    draft = plan(inspect_source(source),{'full_cast':{}})
    roles = {role['id']:'cast:cave-johnson' for role in draft['full_cast']['roles']
             if role['id']!='narrator'}
    store = Store(tmp_path/'state')
    output = tmp_path/'books'
    output.mkdir()
    created = jobs.create(store,source,voice='cast:james-burke',output=output,
                          policy={'full_cast':{'roles':roles}})
    job = store.get(created['job'])
    job['backend'] = {'fixture':'transport-only control'}
    store.save(job)
    units = job['plan']['utterances']
    suspect = next(unit for unit in units if unit['cast']['speaker'] in roles)
    previous = {}
    for unit in units:
        clip = jobs.clip_key(unit,job)
        tone = (10000*np.sin(np.arange(RATE)*2*np.pi*220/RATE)).astype('<i2').tobytes()
        _, receipt = validate_pcm(tone)
        voice = key(voice_identity(effective_voice(job,unit)))
        path = store.root/'clips'/clip/'audio.pcm'
        atomic(path,tone)
        writejson(path.with_name('receipt.json'),{**receipt,'key':clip,
                  'voice_sha256':key('wrong actor') if unit is suspect else voice})
        previous[clip] = receipt['sha256']
    observer(monkeypatch)
    calls = []

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,**options):
            calls.append((text,voice['reference_sha256']))
            repaired = (10000*np.sin(np.arange(RATE)*2*np.pi*330/RATE)).astype('<i2').tobytes()
            return validate_pcm(repaired)

    monkeypatch.setattr(jobs,'Engine',Engine)
    outcome = pipeline.run(store,job['id'],Path('/unused'),Path('/unused'))
    assert outcome['status']=='ready' and outcome['metrics']['clips_rendered']==1
    assert calls==[(suspect['text'],effective_voice(job,suspect)['reference_sha256'])]
    changed = jobs.clip_key(suspect,job)
    assert jobs.valid_clip(store,changed)['sha256']!=previous.pop(changed)
    assert all(jobs.valid_clip(store,k)['sha256']==sha for k,sha in previous.items())


def test_bounded_pipeline_resumes_cached_work_and_observations_without_resetting_budget_history(tmp_path,monkeypatch):
    source=tmp_path/'book.md';source.write_text('First complete source sentence.\n\nLast complete source sentence.')
    s,j=prepared(tmp_path,source);observer(monkeypatch)
    for k in {jobs.clip_key(u,j) for u in j['plan']['utterances']}:s.safe_remove(s.root/'clips'/k)
    calls=[]
    class Engine:
        def __init__(self,*a):pass
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def speech(self,text,voice,seed=42):
            calls.append(text);data=(np.sin(np.arange(RATE)*2*np.pi*440/RATE)*10000).astype('<i2').tobytes();return validate_pcm(data)
    monkeypatch.setattr(jobs,'Engine',Engine)
    first=pipeline.run(s,j['id'],Path('/unused'),Path('/unused'),max_new_takes=1)
    assert first['status']=='paused' and len(calls)==1 and not jobs.final_path(s.get(j['id'])).exists()
    assert first['metrics']['clips_rendered']==1 and first['metrics']['clips_reused']==0
    first_pcm={k:jobs.valid_clip(s,k)['sha256'] for k in s.get(j['id'])['clips'].values()}
    second=pipeline.run(s,j['id'],Path('/unused'),Path('/unused'),max_new_takes=1)
    assert second['status']=='ready' and len(calls)==2
    assert second['metrics']['clips_rendered']==1 and second['metrics']['clips_reused']==1
    report=json.loads((Path(second['output'])/'report.json').read_text())
    assert report['metrics']==second['metrics']==jobs.summary(s,s.get(j['id']))['metrics']
    assert 0 < second['metrics']['wall_seconds_this_run'] <= second['pipeline_progress']['elapsed_seconds_this_run']
    assert all(jobs.valid_clip(s,k)['sha256']==sha for k,sha in first_pcm.items())
    state=json.loads((s.path(j)/'pipeline.json').read_text())
    assert len(state['runs'])==2 and state['remaining_unique_takes']==0


@pytest.mark.parametrize('case',['first batch','second batch','later source loss','unconfirmed priority'])
def test_final_secondary_observations_stop_after_filling_the_retake_budget(tmp_path,monkeypatch,case):
    from audiobook import qa_cache

    passages = [f'The {color} flag remained clear in the daylight.' for color in
                ('red','pink','white','green','blue')]
    if case in ('later source loss','unconfirmed priority'):
        passages[-1] = 'At sunrise Nora drew a line in the ledger.'
    source = tmp_path/'book.md'
    source.write_text('\n\n'.join(passages))
    store,job = prepared(tmp_path,source)
    primary, secondary = Path('/primary'), Path('/secondary')
    calls = []
    generated = []
    earlier = {unit['id'] for unit in job['plan']['utterances'][:2]}
    last = job['plan']['utterances'][-1]['id']

    def identity(python,model,worker):
        return {'model_files':{'model.bin':model.name}}

    def observe(store,job,units,python,model):
        if model == secondary:
            calls.append([unit['id'] for unit in units])
        rows = []
        for unit in units:
            receipt = jobs.valid_take(store,job,unit,jobs.clip_key(unit,job))
            heard = unit['text']
            agrees_with_source = model == secondary and (
                (case=='second batch' and unit['id'] in earlier) or (case=='unconfirmed priority' and unit['id']==last))
            if unit.get('seed',42) == 42 and not agrees_with_source:
                heard = heard.removeprefix('At sunrise ').replace('remained','looked')
            rows.append({'utterance':unit['id'],'text':heard,'pcm_sha256':receipt['sha256'],
                         'audio_seconds':receipt['seconds'],'audio_samples':receipt['samples'],
                         'segments':[{'start':0,'end':receipt['seconds'],'text':heard}]})
        return rows,identity(python,model,None),{}

    def confirm_replacements(store,job,targets,python,model,excluded,**options):
        return identity(python,model,None),{unit['id']:row for unit,row in targets}

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42):
            generated.append(text)
            pcm = (np.sin(np.arange(RATE)*2*np.pi*330/RATE)*10000).astype('<i2').tobytes()
            return validate_pcm(pcm)

    monkeypatch.setattr(qa_cache,'BATCH_SIZE',2)
    monkeypatch.setattr(qa_cache,'observer_identity',identity)
    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'observe_subset',confirm_replacements)
    monkeypatch.setattr(jobs,'Engine',Engine)
    result = pipeline.run(store,job['id'],Path('/unused'),primary,secondary,max_retakes=1)
    units = job['plan']['utterances']
    if case == 'later source loss':
        selected = units[-1]
        expected_calls = [[selected['id']]]
    else:
        selected = units[2] if case == 'second batch' else units[0]
        expected_calls = [[unit['id'] for unit in units[:2]]]
        if case == 'second batch':
            expected_calls.append([unit['id'] for unit in units[2:4]])
        if case == 'unconfirmed priority':
            # The loss-only scan is followed by the full candidate scan. The
            # real observer reuses the exact saved observation on the second call.
            expected_calls[:0] = [[last], [last]]
    assert generated == [selected['text']]
    assert calls == expected_calls
    assert result['status']=='needs_review'
    saved = store.get(job['id'])
    assert len(saved['audio_review'])==len(units)-1 and not saved.get('audio_acceptances')
    assert saved['automatic_retakes'][0]['identity']==jobs.take_selection(selected)


@pytest.mark.parametrize('prepare_clear',[False,True])
def test_incomplete_source_never_publishes_even_after_clear_work_is_prepared(tmp_path,monkeypatch,prepare_clear):
    source=tmp_path/'book.md';source.write_text('Clear source text.')
    s,j=prepared(tmp_path,source);j['plan']['issues']=[{'block':'unresolved','reason':'Missing essential source.'}];s.save(j);observer(monkeypatch)
    result=pipeline.run(s,j['id'],Path('/unused'),Path('/unused'),prepare_clear=prepare_clear)
    assert result['status']=='needs_review' and result['error']['code']=='source_review'
    assert not jobs.final_path(s.get(j['id'])).exists()


def test_perfect_substitute_asr_does_not_clear_a_recorded_listening_finding(tmp_path,monkeypatch):
    source=tmp_path/'book.md';source.write_text('The words can match despite an added sound.')
    s,j=prepared(tmp_path,source);observer(monkeypatch);flag(s,j['id'],j['plan']['utterances'][0]['id'],'Reported a nonverbal artifact.')
    result=pipeline.run(s,j['id'],Path('/unused'),Path('/unused'))
    assert result['status']=='needs_review' and s.get(j['id'])['listening_findings'][0]['status']=='open'
    assert not jobs.final_path(s.get(j['id'])).exists()


def test_model_configuration_change_invalidates_partial_observation_bookkeeping(tmp_path,monkeypatch):
    source=tmp_path/'book.md';source.write_text('Clear source text.')
    s,j=prepared(tmp_path,source);j['plan']['issues']=[{'block':'unresolved','reason':'Missing essential source.'}];s.save(j);observer(monkeypatch)
    path=s.path(j)/'pipeline.json';path.write_text(json.dumps({'retakes':[{'identity':'preserved-old-budget'}],'observed_pcm':{'fake':'stale'},'runs':[],'binding':pipeline.binding(j),'observer_sha256':'different-model','error':'Previous interrupted attempt'}))
    pipeline.run(s,j['id'],Path('/unused'),Path('/unused'))
    state=json.loads(path.read_text());assert not state['observed_pcm'] and state['retakes']==[{'identity':'preserved-old-budget'}]
    assert state['error'] is None


def test_user_pause_between_observation_and_publication_is_not_overwritten(tmp_path,monkeypatch):
    source=tmp_path/'book.md';source.write_text('Clear source text.')
    s,j=prepared(tmp_path,source);observer(monkeypatch);write=pipeline.writejson
    def after_observation(path,data):
        write(path,data)
        if data.get('phase')=='observations_checkpointed':
            with s.lock():
                current=s.get(j['id']);current['status']='paused';current['error']={'code':'user_paused'};s.save(current)
    monkeypatch.setattr(pipeline,'writejson',after_observation)
    with pytest.raises(KeyboardInterrupt):pipeline.run(s,j['id'],Path('/unused'),Path('/unused'))
    assert s.get(j['id'])['status']=='paused' and not jobs.final_path(s.get(j['id'])).exists()


def test_external_seed_repair_between_observation_and_publication_stops_the_run(tmp_path,monkeypatch):
    source=tmp_path/'book.md';source.write_text('Clear source text.')
    s,j=prepared(tmp_path,source);observer(monkeypatch);write=pipeline.writejson
    def after_observation(path,data):
        write(path,data)
        if data.get('phase')=='observations_checkpointed':jobs.repair(s,j['id'],retake='u00001')
    monkeypatch.setattr(pipeline,'writejson',after_observation)
    with pytest.raises(Error,match='changed outside this run'):pipeline.run(s,j['id'],Path('/unused'),Path('/unused'))
    assert not jobs.final_path(s.get(j['id'])).exists()


def test_real_writer_contention_between_rendering_and_observation_waits_and_preserves_pcm(tmp_path,monkeypatch):
    import threading,time
    source=tmp_path/'book.md';source.write_text('The committed source words remain intact.')
    s,j=prepared(tmp_path,source);observer(monkeypatch);write=pipeline.writejson
    before={k:jobs.valid_clip(s,k)['sha256'] for k in j['clips'].values()};held=threading.Event();threads=[];phases=[]
    def occupy():
        with s.lock():held.set();time.sleep(.3)
    def checkpoint(path,data):
        phases.append(data['phase']);write(path,data)
        if data['phase']=='observing' and data.get('pending_unique_observations') and not threads:
            t=threading.Thread(target=occupy);threads.append(t);t.start();assert held.wait(2)
    monkeypatch.setattr(pipeline,'writejson',checkpoint)
    def forbidden(*a):raise AssertionError('Writer contention must reuse committed speech.')
    monkeypatch.setattr(jobs,'Engine',forbidden)
    try:result=pipeline.run(s,j['id'],Path('/unused'),Path('/unused'))
    finally:
        for t in threads:t.join(2)
    assert result['status']=='ready' and 'waiting_for_writer' in phases
    assert all(jobs.valid_clip(s,k)['sha256']==sha for k,sha in before.items())


def test_repair_after_publication_before_return_cannot_report_stale_ready_state(tmp_path,monkeypatch):
    source=tmp_path/'book.md';source.write_text('Clear source text.')
    s,j=prepared(tmp_path,source);observer(monkeypatch);write=pipeline.writejson
    def checkpoint(path,data):
        write(path,data)
        if data['phase']=='complete':jobs.repair(s,j['id'],retake='u00001')
    monkeypatch.setattr(pipeline,'writejson',checkpoint)
    with pytest.raises(Error,match='changed outside this run'):pipeline.run(s,j['id'],Path('/unused'),Path('/unused'))
    current=s.get(j['id']);assert current['revision']==2 and current['status']=='queued'
    assert jobs.final_path(j).exists() and not jobs.final_path(current).exists()
