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


def test_opening_loss_requires_two_matching_observations_of_the_complete_remaining_text():
    source = 'At sunrise Nora drew a line in the ledger.'
    shortened = 'Nora drew a line in the ledger.'

    assert pipeline.corroborated(source,shortened,shortened)=={'opening_loss'}
    for other in (source,'Sunrise, Nora drew a line in the ledger.',
                  'Nora drew a word in the ledger.', 'Drew a line in the ledger.'):
        assert 'opening_loss' not in pipeline.corroborated(source,shortened,other)
    assert 'opening_loss' not in pipeline.critical('The sky is clear. The ship is home.', 'The ship is home.')
    for source,shortened in [('I spent the morning beside the old gate.','Spent the morning beside the old gate.'),
                             ('Oh – and we took the long road home.','And we took the long road home.'),
                             ('1901 to 1974','To seventy four')]:
        assert pipeline.corroborated(source,shortened,shortened)
        assert not pipeline.corroborated(source,shortened,source)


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


@pytest.mark.parametrize('case',['verified','rejected_cut','one_reader','scene_boundary','name_dispute'])
def test_short_narration_context_uses_a_verified_slice_without_replacing_its_neighbor(tmp_path,monkeypatch,case):
    from copy import deepcopy
    from audiobook import continued_dialogue, narration_retake, qa_cache, quote_timing
    from audiobook.core import Store,loadjson

    source = tmp_path/'scene.txt'
    preceding,short = "Avery's words finally sank in.","They'd won."
    last_reading = 'The banner was gone.'
    cast = {}
    if case=='name_dispute':
        from audiobook.intake import inspect_source
        from audiobook.planner import plan

        short,last_reading = 'Reina spoke softly.','“I will wait,” said Reina.'
    separator = '\n\n***\n\n' if case=='scene_boundary' else '\n\n'
    source.write_text(preceding+separator+short+'\n\n***\n\n'+last_reading,encoding='utf-8')
    if case=='name_dispute':
        roles = plan(inspect_source(source),{'full_cast':{}})['full_cast']['roles']
        reina, = (role['id'] for role in roles if role['label']=='Reina')
        cast['roles'] = {reina:'cast:cave-johnson'}
    output = tmp_path/'books'
    output.mkdir()
    store = Store(tmp_path/'state')
    jid = jobs.create(store,source,voice='cast:james-burke',output=output,
                      policy={'full_cast':cast,'performance':'off'})['job']
    job = store.get(jid)
    job['backend'] = {'fixture':'transport-only control'}
    store.save(job)
    first,target,*remaining = job['plan']['utterances']
    original = {u['id']:jobs.clip_key(u,job) for u in (first,target,*remaining)}
    primary,secondary = Path('/primary'),Path('/secondary')
    requests = []
    observations = []

    def identity(_python,model,_worker):
        return {'model_files':{'model.bin':model.name}}

    def observe(store,current,units,python,model):
        rows = []
        for unit in units:
            clip = jobs.clip_key(unit,current)
            take = jobs.valid_take(store,current,unit,clip)
            heard = unit['text']
            if unit['id']==target['id'] and not take.get('narration_context'):
                if case=='name_dispute':
                    heard = 'Raina spoke softly.'
                elif model==primary:
                    heard = 'I had one.'
                elif case!='one_reader':
                    heard = 'I had won.'
            observations.append((unit['id'],model,clip,heard))
            rows.append({'utterance':unit['id'],'text':heard,'pcm_sha256':take['sha256'],
                         'audio_seconds':take['seconds'],'audio_samples':take['samples'],
                         'segments':[{'start':0,'end':take['seconds'],'text':heard}]})
        return rows,identity(python,model,None),{}

    def verify_subset(store,current,targets,python,model,_excluded,**options):
        rows,checker,_ = observe(store,current,[unit for unit,_ in targets],python,model)
        return checker,{row['utterance']:row for row in rows}

    def tone(frames,frequency):
        return (10000*np.sin(np.arange(frames)*2*np.pi*frequency/RATE)).astype('<i2').tobytes()

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42):
            requests.append((text,seed))
            signal = (tone(RATE,220)+bytes(RATE//2)+tone(RATE,280) if '\n\n' in text
                      else tone(RATE,220+seed))
            return validate_pcm(signal)

    def sound_parts(path,receipt,parts,recipe,**options):
        assert parts==[preceding,short] and options['corroborate_fragments']
        if case=='rejected_cut':
            return {'split':None,'reason':'unconfirmed_fragment_words','sha256':receipt['sha256']}
        return {'split':RATE+3000,'quiet':[RATE,RATE+6000],'sha256':receipt['sha256']}

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(qa_cache,'observer_identity',identity)
    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'observe_subset',verify_subset)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda _: {'fluid':{'observer_sha256':'fixture'}})
    monkeypatch.setattr(quote_timing,'verified_models',lambda _: True)
    monkeypatch.setattr(continued_dialogue,'sound_parts',sound_parts)
    result = pipeline.run(store,jid,Path('/unused'),primary,secondary,max_retakes=1)
    saved = store.get(jid)
    assert [(u['id'],u['text'],u['pause_samples'],u['cast']['reading_parts']) for u in job['plan']['utterances']]==[
        (u['id'],u['text'],u['pause_samples'],u['cast']['reading_parts']) for u in saved['plan']['utterances']]
    assert not saved.get('audio_acceptances')
    assert all(saved['clips'][unit['id']]==original[unit['id']] for unit in (first,*remaining))
    if case in ('verified','rejected_cut'):
        [entry] = saved['automatic_retakes']
        assert entry['reasons']==[narration_retake.REASON] and entry['previous_clip']==original[target['id']]
        assert entry['narration_context']
        assert (target['id'],primary,original[target['id']],'I had one.') in observations
        assert (target['id'],secondary,original[target['id']],'I had won.') in observations
        assert requests.count((preceding+'\n\n'+short,42))==1
        receipt = jobs.valid_clip(store,saved['clips'][target['id']],fresh=True)
        changed = deepcopy(saved)
        changed['plan']['utterances'][0]['text'] = 'A different neighbor drew closer.'
        assert narration_retake.selection(changed,changed['plan']['utterances'][1]) is None
        if case=='verified':
            assert result['status']=='ready' and jobs.verify_publication(jobs.final_path(saved),saved)
            context = receipt['narration_context']
            assert context['sample_range']==[RATE+3000,2*RATE+6000]
            assert (short,43) not in requests
            report = loadjson(jobs.final_path(saved)/'report.json')
            assert report['narration_context_retakes']==[{'utterance':target['id'],**context}]
        else:
            assert result['status']=='needs_review' and 'narration_context' not in receipt
            assert (short,43) in requests
    elif case=='name_dispute':
        report = loadjson(store.path(saved)/f'qa-r{saved["revision"]}.json')
        row = next(row for row in report['rows'] if row['utterance']==target['id'])
        assert row['cast_name_dispute']['printed']=='Reina'
        assert saved['status']=='needs_review' and not saved.get('narration_retake_contexts')
        assert all('\n\n' not in text for text,_ in requests)
    else:
        assert saved['status']=='needs_review' and not saved.get('automatic_retakes')
        assert all('\n\n' not in text for text,_ in requests)


@pytest.mark.parametrize('case',['confirmed','one_reader','bad_replacement','second_attempt'])
def test_automatic_copula_recovery_preserves_source_and_uses_two_readers(tmp_path,monkeypatch,case):
    from audiobook import qa,qa_cache
    from audiobook.core import Store,loadjson
    from audiobook.intake import inspect_source
    from audiobook.planner import plan

    source = tmp_path/'dialogue.txt'
    source.write_text('“I think he’s sorry he missed the ferry,” said Mira.',encoding='utf-8')
    roster = plan(inspect_source(source),{'full_cast':{}})['full_cast']['roles']
    role, = (row['id'] for row in roster if row['id']!='narrator')
    store = Store(tmp_path/'state')
    output = tmp_path/'books'
    output.mkdir()
    jid = jobs.create(store,source,voice='cast:james-burke',output=output,
                      policy={'full_cast':{'roles':{role:'cast:cave-johnson'}}})['job']
    job = store.get(jid)
    job['backend'] = {'fixture':'transport-only control'}
    store.save(job)
    unit, = (u for u in job['plan']['utterances'] if u['cast']['speaker']==role)
    original = unit['text']
    expanded = original.replace('he’s sorry','he is sorry')
    assert expanded!=original
    missing = original.replace('he’s sorry','he sorry')
    requests = []
    primary,secondary = Path('/fixture-one'),Path('/fixture-two')

    def identity(_python,model,_worker):
        return {'model_files':{'model.bin':model.name}}

    def observe(store,current,units,python,model):
        rows = []
        for item in units:
            receipt = jobs.valid_take(store,current,item,jobs.clip_key(item,current))
            heard = item['text']
            if item['id']==unit['id']:
                seed = item.get('seed',42)
                if seed==42:
                    heard = missing if model==primary or case!='one_reader' else original
                elif seed==43 and model==secondary and case in ('bad_replacement','second_attempt'):
                    heard = missing
                else:
                    heard = expanded
            rows.append({'utterance':item['id'],'text':heard,'pcm_sha256':receipt['sha256'],
                         'audio_seconds':receipt['seconds'],'audio_samples':receipt['samples'],
                         'segments':[{'start':0,'end':receipt['seconds'],'text':heard}]})
        return rows,identity(python,model,None),{}

    def subset(store,current,targets,python,model,_excluded,**options):
        rows,checker,_ = observe(store,current,[item for item,_ in targets],python,model)
        return checker,{row['utterance']:row for row in rows}

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42):
            requests.append((text,voice['reference_sha256'],seed))
            pcm = (10000*np.sin(np.arange(RATE)*2*np.pi*(220+seed)/RATE)).astype('<i2').tobytes()
            return validate_pcm(pcm)

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(qa_cache,'observer_identity',identity)
    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'observe_subset',subset)
    result = pipeline.run(store,jid,Path('/unused'),primary,secondary,max_retakes=2 if case=='second_attempt' else 1)
    saved = store.get(jid)
    final, = (u for u in saved['plan']['utterances'] if u['id']==unit['id'])
    assert final['text']==original and final['cast']==unit['cast']
    voice = saved['cast_voices'][role]['reference_sha256']
    assert (original,voice,42) in requests
    if case=='one_reader':
        assert not saved['automatic_retakes'] and all(seed==42 for _,_,seed in requests)
        return
    attempts = [(text,reference,seed) for text,reference,seed in requests if seed!=42]
    assert attempts==[(expanded,voice,seed) for seed in ((43,44) if case=='second_attempt' else (43,))]
    assert saved['automatic_retakes'][0]['word_disagreement']['copula_spans']
    new_voice = {**saved['cast_voices'][role],'reference_sha256':'f'*64}
    assert jobs.planned_request(saved,final,new_voice)[0]==original
    report = loadjson(store.path(saved)/f'qa-r{saved["revision"]}.json')
    row = next(row for row in report['rows'] if row['utterance']==unit['id'])
    if case=='bad_replacement':
        assert result['status']=='needs_review' and qa.RETAKEN_COPULA_REVIEW in row['flags']
    else:
        assert result['status']=='ready' and jobs.verify_publication(jobs.final_path(saved),saved)
        assert row['replacement_copula_confirmation']['matches_reading']


@pytest.mark.parametrize('case',['confirmed','one_reader','bad_replacement','second_attempt'])
@pytest.mark.parametrize(('printed','expected','alternate','omitted','different'),[
    ('Glacier Bite (Active) [Epic]', 'Glacier Bite (Active), Epic.', 'Glacier Bite, Active. Epic.',
     'Glacier Bite, Active.', 'Glacier Bite, Passive.'),
    ('Yui Urabe (S)', 'Yui Urabe (S)', 'Yui Urabe. S.', 'Yui Urabe.', 'Yui Uribe.'),
])
def test_interface_rarity_recovery_keeps_the_source_and_checks_both_readers(
        tmp_path,monkeypatch,case,printed,expected,alternate,omitted,different):
    from audiobook import qa,qa_cache,speech_text
    from audiobook.cast_displays import ROLE
    from audiobook.core import Store,digest,loadjson
    from audiobook.intake import inspect_source

    source = tmp_path/'ability.txt'
    source.write_text(printed,encoding='utf-8')
    doc = inspect_source(source)
    block, = doc.blocks
    store = Store(tmp_path/'state')
    output = tmp_path/'books'
    output.mkdir()
    spans = [{'block':block.id,'start':0,'end':len(block.source),
              'expected_source_sha256':digest(block.source.encode()),'reason':'Printed ability heading'}]
    jid = jobs.create(store,source,voice='cast:james-burke',output=output,
                      policy={'full_cast':{'source_sha256':doc.source_sha256,'roles':{
                          ROLE:{'label':'Interface','voice':'cast:hal-9000','displayed_spans':spans}}}})['job']
    job = store.get(jid)
    job['backend'] = {'fixture':'transport-only control'}
    store.save(job)
    unit, = (candidate for candidate in job['plan']['utterances'] if candidate['cast']['speaker']==ROLE)
    assert unit['text']==expected
    assert not speech_text.interface_rarity_recovery(job,unit,different)
    assert not speech_text.interface_rarity_recovery(job,unit,expected)
    assert not speech_text.interface_rarity_recovery(job,{**unit,'cast':{**unit['cast'],'speaker':'narrator'}},omitted)
    primary,secondary = Path('/fixture-one'),Path('/fixture-two')
    requests = []

    def identity(_python,model,_worker):
        return {'model_files':{'model.bin':model.name}}

    def observe(store,current,units,python,model):
        rows = []
        for item in units:
            receipt = jobs.valid_take(store,current,item,jobs.clip_key(item,current))
            seed = item.get('seed',42)
            if seed==42:
                heard = omitted if case!='one_reader' or model==primary else expected
            elif seed==43 and case in ('bad_replacement','second_attempt') and model==secondary:
                heard = omitted
            else:
                heard = alternate
            rows.append({'utterance':item['id'],'text':heard,'pcm_sha256':receipt['sha256'],
                         'audio_seconds':receipt['seconds'],'audio_samples':receipt['samples'],
                         'segments':[{'start':0,'end':receipt['seconds'],'text':heard}]})
        return rows,identity(python,model,None),{}

    def subset(store,current,targets,python,model,_excluded,**options):
        rows,checker,_ = observe(store,current,[item for item,_ in targets],python,model)
        return checker,{row['utterance']:row for row in rows}

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42):
            requests.append((text,voice['reference_sha256'],seed))
            pcm = (10000*np.sin(np.arange(RATE)*2*np.pi*(220+seed)/RATE)).astype('<i2').tobytes()
            return validate_pcm(pcm)

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(qa_cache,'observer_identity',identity)
    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'observe_subset',subset)
    result = pipeline.run(store,jid,Path('/unused'),primary,secondary,max_retakes=2 if case=='second_attempt' else 1)
    saved = store.get(jid)
    final, = (item for item in saved['plan']['utterances'] if item['id']==unit['id'])
    assert final['text']==expected and final['cast']==unit['cast']
    voice = saved['cast_voices'][ROLE]
    assert (expected,voice['reference_sha256'],42) in requests
    attempts = [(text,reference,seed) for text,reference,seed in requests if seed!=42]
    if case=='one_reader':
        assert not any('interface_rarity_loss' in row['reasons'] for row in saved['automatic_retakes'])
        assert all(text!=alternate for text,_,_ in attempts)
        return
    assert attempts==[(alternate,voice['reference_sha256'],seed)
                      for seed in ((43,44) if case=='second_attempt' else (43,))]
    assert saved['automatic_retakes'][0]['word_disagreement']['interface_rarity']['block']==block.id
    assert jobs.planned_request(saved,final,{**voice,'reference_sha256':'f'*64})[0]==expected
    report = loadjson(store.path(saved)/f'qa-r{saved["revision"]}.json')
    row = next(row for row in report['rows'] if row['utterance']==unit['id'])
    if case=='bad_replacement':
        assert result['status']=='needs_review' and qa.RETAKEN_INTERFACE_RARITY_REVIEW in row['flags']
    else:
        assert result['status']=='ready' and jobs.verify_publication(jobs.final_path(saved),saved)
        assert row['replacement_interface_rarity_confirmation']['matches_reading']


def test_older_game_ranking_repairs_bind_the_printed_block():
    from audiobook.speech_text import interface_rarity_recovery
    from audiobook.cast_displays import ROLE
    from audiobook.core import digest

    source = '6. Yui Urabe (S)'
    text = 'Number six, Yui Urabe (S)'
    block = {'id':'rank', 'source':source, 'role':'body', 'locator':{}}
    unit = {'text':text, 'sources':['rank'], 'cast':{
        'speaker':ROLE, 'kind':'displayed_speech',
        'reading_parts':[{'block':'rank','start':0,'end':len(text)}]}}
    job = {'document':{'blocks':[block]}}
    proof, alternate = interface_rarity_recovery(job,unit,'Number six, Yui Urabe.')
    assert proof['source_sha256']==digest(source.encode())
    assert alternate=='Number six, Yui Urabe. S.'
    assert interface_rarity_recovery(job,unit,'Number six, Yui Uribe.') is None
    assert interface_rarity_recovery(job,unit,'Number six, Yui Urabe. A.') is None
    assert interface_rarity_recovery(job,{**unit,'sources':['elsewhere']},'Number six, Yui Urabe.') is None
    block['source'] = '7. Yui Urabe (S)'
    assert interface_rarity_recovery(job,unit,'Number six, Yui Urabe.') is None


@pytest.mark.parametrize('case',['confirmed','one_reader','bad_replacement','later_retry','uncertain_retry'])
def test_epub_count_recovery_checks_the_same_value_and_both_new_readings(tmp_path,monkeypatch,case):
    from audiobook import qa,qa_cache
    from audiobook.core import Store,loadjson
    from test_upstream_epub import book

    source = tmp_path/'counts.epub'
    text = '<p><i>5… 6… 7…</i> Her boat was already at the crossing.</p>'
    source.write_bytes(book({'c':text},['c']))
    output = tmp_path/'books'
    output.mkdir()
    store = Store(tmp_path/'state')
    jid = jobs.create(store,source,voice='cast:james-burke',output=output)['job']
    job = store.get(jid)
    target, = (unit for unit in job['plan']['utterances'] if unit.get('counted_beat_spans'))
    job['backend'] = {'fixture':'transport-only control'}
    store.save(job)
    requests = []
    primary, secondary = Path('/fixture-one'), Path('/fixture-two')

    def identity(_python,model,_worker):
        return {'model_files':{'model.bin':model.name}}

    def observe(store,current,units,python,model):
        rows = []
        for unit in units:
            receipt = jobs.valid_take(store,current,unit,jobs.clip_key(unit,current))
            heard = unit['text']
            if unit['id']==target['id']:
                if model==primary and unit.get('seed',42)==42:
                    heard = 'Sev six seven. Her boat was already at the crossing.'
                elif model==secondary and (case!='one_reader' and unit.get('seed',42)==42
                                           or case=='bad_replacement' and unit.get('seed')==43):
                    heard = 'Seven six seven. Her boat was already at the crossing.'
                elif (unit.get('seed')==43 and
                      (case=='later_retry' or case=='uncertain_retry' and model==primary)):
                    heard = 'Five six seven. Her boat was already at the coast.'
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
    retry = case in ('later_retry','uncertain_retry')
    result = pipeline.run(store,jid,Path('/unused'),primary,secondary,max_retakes=2 if retry else 1)
    saved = store.get(jid)
    assert next(unit['text'] for unit in saved['plan']['utterances'] if unit['id']==target['id'])==target['text']
    assert (target['text'],42) in requests
    if case=='one_reader':
        assert result['status']=='needs_review' and not saved['automatic_retakes']
        assert all(seed==42 for _,seed in requests)
        return
    retake = saved['automatic_retakes'][0]
    assert retake['word_disagreement']['counted_beat_spans']
    assert len(saved['automatic_retakes'])==(2 if retry else 1)
    assert [text for text,seed in requests if seed==43]==['Five… six… seven… Her boat was already at the crossing.']
    report = loadjson(store.path(saved)/f'qa-r{saved["revision"]}.json')
    row = next(row for row in report['rows'] if row['utterance']==target['id'])
    if case=='confirmed' or retry:
        assert result['status']=='ready' and jobs.verify_publication(jobs.final_path(saved),saved)
        assert row['replacement_count_confirmation']['matches_reading']
        if retry:
            assert [
                text for text,seed in requests if seed==44
            ]==['Five… six… seven… Her boat was already at the crossing.']
        if case=='uncertain_retry':
            assert saved['automatic_retakes'][1]['reasons']==['count_replacement_unconfirmed']
    else:
        assert result['status']=='needs_review' and qa.RETAKEN_COUNT_REVIEW in row['flags']


@pytest.mark.parametrize('max_new_takes',[None,0])
def test_cached_pipeline_runs_required_qa_before_real_ffmpeg_publication(tmp_path,monkeypatch,max_new_takes):
    source=tmp_path/'book.md';source.write_text('First complete source sentence.\n\nLast complete source sentence.')
    s,j=prepared(tmp_path,source);observer(monkeypatch)
    def forbidden(*a):raise AssertionError('Cached completion must not start an engine.')
    monkeypatch.setattr(jobs,'Engine',forbidden)
    result=pipeline.run(s,j['id'],Path('/unused'),Path('/unused'),max_new_takes=max_new_takes)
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


@pytest.mark.parametrize(('reason','partial'),[
    ('tail',False),('tail',True),('quantity',False),('negation',False),
    ('quote_tail',False),('bracket_tail',False),('parenthetical',False)])
def test_zero_new_takes_queues_corroborated_speech_faults_with_evidence(tmp_path,monkeypatch,reason,partial):
    from audiobook import cast_reference, qa_cache
    from audiobook.core import key

    complete = ('They reached the far bank with the climbing rope still looped over the rear rail, '
                'and pulled the small boat up onto the shore.')
    heard = 'They reached the far bank with the climbing rope still looped over the rear rail.'
    if reason=='quantity':
        complete,heard = ('She counted eight birds near the bridge.','She counted nine birds near the bridge.')
    elif reason=='negation':
        complete,heard = ('She did not cross the narrow bridge.','She did cross the narrow bridge.')
    elif reason=='quote_tail':
        complete,heard=('He turned to the waiting porter and said: ‘Bring the basket back before the market closes.’',
                        'He turned to the waiting porter and said')
    elif reason=='bracket_tail':
        complete,heard=('We slept in the room (our bedroom).','We slept in the room our')
    elif reason=='parenthetical':
        complete,heard=('They called him (a French Tommy) around the village.',
                        'They called him around the village.')
    expected_reason={'quote_tail':'tail','bracket_tail':'tail','parenthetical':'internal_gap'}.get(reason,reason)
    source = tmp_path/'book.md'
    source.write_text(complete+'\n\nThe pilot waited beside the stone steps.')
    store,job = prepared(tmp_path,source)
    passage,other = job['plan']['utterances']
    clip,other_clip = (jobs.clip_key(unit,job) for unit in (passage,other))
    original = jobs.valid_clip(store,clip)['sha256']
    if partial:
        store.safe_remove(store.root/'clips'/other_clip)
    primary,secondary = Path('/primary'),Path('/secondary')

    def observe(store,job,units,python,model):
        rows = []
        for unit in units:
            receipt = jobs.valid_take(store,job,unit,jobs.clip_key(unit,job))
            spoken = heard if unit['id']==passage['id'] else unit['text']
            rows.append({'utterance':unit['id'],'pcm_sha256':receipt['sha256'],'text':spoken,
                         'audio_seconds':receipt['seconds'],'timing_kind':'unavailable','segments':[]})
        return rows,{'model_files':{'model.bin':model.name}},{}

    def unexpected(*args,**kwargs):
        raise AssertionError('Checking committed takes must use the saved speech preparation.')

    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'observer_identity',lambda _python,model,_worker:{'model_files':{'model.bin':model.name}})
    monkeypatch.setattr(jobs,'prepare_for_speech',unexpected)
    monkeypatch.setattr(cast_reference,'prepare',unexpected)
    monkeypatch.setattr(jobs,'Engine',unexpected)
    if partial:
        checked = pipeline.run(store,job['id'],Path('/unused'),primary,max_retakes=0,max_new_takes=0)
        assert checked['pipeline_progress']['observed_unique_takes']==1
        assert not store.get(job['id'])['automatic_retakes']
    result = pipeline.run(store,job['id'],Path('/unused'),primary,secondary,max_retakes=2,max_new_takes=0,resident=True)
    staged = store.get(job['id'])
    [repair] = staged['automatic_retakes']
    assert repair['utterance']==passage['id'] and expected_reason in repair['reasons']
    assert repair['previous_clip']==clip and repair['previous_pcm_sha256']==original
    evidence = repair['word_disagreement']
    assert evidence['pcm_sha256']==original
    assert evidence['observer_sha256']==[key({'model_files':{'model.bin':model.name}}) for model in (primary,secondary)]
    if reason=='tail':
        assert evidence['sites']==[[15,25,[]]]
    replacement,control = staged['plan']['utterances']
    assert replacement['seed']==passage.get('seed',42)+1
    assert replacement['text']==passage['text'] and control==other
    assert result['metrics']['clips_rendered']==0 and result['output'] is None
    assert result['pipeline_progress']['phase']=='paused_at_run_limit'
    assert result['pipeline_progress']['remaining_unique_takes']==1+int(partial)
    assert jobs.valid_clip(store,clip)['sha256']==original
    assert (jobs.valid_clip(store,other_clip) is not None)==(not partial)


@pytest.mark.parametrize('case',[
    'first batch','second batch','later source loss','unconfirmed priority',
    'later quantity','unconfirmed quantity','downgraded quantity','later negation',
])
def test_final_secondary_observations_stop_after_filling_the_retake_budget(tmp_path,monkeypatch,case):
    from audiobook import qa_cache

    passages = [f'The {color} flag remained clear in the daylight.' for color in
                ('red','pink','white','green','blue')]
    if case in ('later source loss','unconfirmed priority'):
        passages[-1] = 'At sunrise Nora drew a line in the ledger.'
    elif case in ('later quantity','unconfirmed quantity','downgraded quantity'):
        passages[-1] = 'Nora recorded seven gray birds in the ledger.'
    elif case == 'later negation':
        passages[-1] = 'Nora did not enter the old house this morning.'
    source = tmp_path/'book.md'
    source.write_text('\n\n'.join(passages))
    store,job = prepared(tmp_path,source)
    primary, secondary = Path('/primary'), Path('/secondary')
    calls = []
    generated = []
    earlier = {unit['id'] for unit in job['plan']['utterances'][:2]}
    last = job['plan']['utterances'][-1]['id']
    final_review = False
    original_check = pipeline.qa.check

    def check_final(*args, **kwargs):
        nonlocal final_review
        final_review = True
        return original_check(*args, **kwargs)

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
                (case=='second batch' and unit['id'] in earlier) or
                (case in ('unconfirmed priority','unconfirmed quantity') and unit['id']==last))
            if unit.get('seed',42) == 42 and not agrees_with_source:
                heard = heard.removeprefix('At sunrise ').replace('remained','looked').replace('did not','did')
                if case=='downgraded quantity':
                    heard = heard.replace('gray birds','blue birds')
                if case!='downgraded quantity' or model==primary:
                    heard = heard.replace('seven gray','six gray').replace('seven blue','six blue')
            if unit['id']==last and not final_review and case in (
                    'later quantity','unconfirmed quantity','downgraded quantity','later negation'):
                heard = unit['text']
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

    monkeypatch.setattr(pipeline.qa,'check',check_final)
    monkeypatch.setattr(qa_cache,'BATCH_SIZE',2)
    monkeypatch.setattr(qa_cache,'observer_identity',identity)
    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'observe_subset',confirm_replacements)
    monkeypatch.setattr(jobs,'Engine',Engine)
    result = pipeline.run(store,job['id'],Path('/unused'),primary,secondary,max_retakes=1)
    units = job['plan']['utterances']
    if case in ('later source loss','later quantity','later negation'):
        selected = units[-1]
        expected_calls = [[selected['id']]]
    else:
        selected = units[2] if case == 'second batch' else units[0]
        expected_calls = [[unit['id'] for unit in units[:2]]]
        if case == 'second batch':
            expected_calls.append([unit['id'] for unit in units[2:4]])
        if case in ('unconfirmed priority','unconfirmed quantity','downgraded quantity'):
            expected_calls[:0] = [[last]]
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


@pytest.mark.parametrize('case',['recovered','still_missing','one_reader'])
def test_parenthetical_retake_ladder_preserves_source_and_uses_existing_budget(tmp_path,monkeypatch,case):
    from audiobook import qa_cache
    from audiobook.core import Store

    text='The soldier (a French Tommy) waited beside the gate until dawn.'
    source=tmp_path/'book.txt';source.write_text(text)
    output=tmp_path/'books';output.mkdir()
    store=Store(tmp_path/'state')
    jid=jobs.create(store,source,voice='cast:james-burke',output=output)['job']
    job=store.get(jid);job['backend']={'fixture':'request transport only'};store.save(job)
    primary,secondary=Path('/first'),Path('/second')
    requests=[]
    def identity(_python,model,_worker):
        return {'model_files':{'model.bin':model.name}}
    def observe(store,current,units,python,model):
        rows=[]
        for u in units:
            take=jobs.valid_take(store,current,u,jobs.clip_key(u,current))
            omission=(u.get('seed',42)<44 or case=='still_missing') and not (case=='one_reader' and model==secondary)
            heard=u['text'].replace('(a French Tommy) ','') if omission else u['text']
            rows.append({'utterance':u['id'],'text':heard,'pcm_sha256':take['sha256'],
                         'audio_seconds':take['seconds'],'audio_samples':take['samples'],
                         'segments':[{'start':0,'end':take['seconds'],'text':heard}]})
        return rows,identity(python,model,None),{}
    def subset(store,current,targets,python,model,_excluded,**options):
        rows,who,_=observe(store,current,[u for u,_ in targets],python,model)
        return who,{r['utterance']:r for r in rows}
    class Engine:
        def __init__(self,*args):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def speech(self,text,voice,seed=42):
            requests.append((text,seed))
            return validate_pcm((10000*np.sin(np.arange(RATE)*2*np.pi*(220+seed)/RATE)).astype('<i2').tobytes())
    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(qa_cache,'observe',observe)
    monkeypatch.setattr(qa_cache,'observe_subset',subset)
    monkeypatch.setattr(qa_cache,'observer_identity',identity)
    result=pipeline.run(store,jid,Path('/unused'),primary,secondary,max_retakes=2)
    saved=store.get(jid)
    assert saved['plan']['utterances'][0]['text']==text
    if case=='one_reader':
        assert not saved['automatic_retakes'] and requests==[(text,42)]
    else:
        assert requests==[(text,42),(text,43),(text.replace(' (a French Tommy)',', a French Tommy,'),44)]
        assert len(saved['automatic_retakes'])==2
        assert saved['automatic_retakes'][1]['parenthetical_spans']
        assert result['status']==('ready' if case=='recovered' else 'needs_review')
        # Exhausted occurrence budgets survive an ordinary resume.
        pipeline.run(store,jid,Path('/unused'),primary,secondary,max_retakes=2)
        assert len(requests)==3
