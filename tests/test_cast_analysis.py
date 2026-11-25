"""Cast analysis decisions must stay attached to the occurrences they reviewed."""
from dataclasses import replace
import json
from types import SimpleNamespace

import pytest

from audiobook import cast_analysis, cast_setup, cli, jobs, local_text
from audiobook.core import Store
from audiobook.intake import inspect_source
from audiobook.planner import plan


@pytest.fixture
def source(tmp_path):
    path = tmp_path/'beacon.txt'
    path.write_text(
        'Mira asked, “Are you ready?”\n\nJon asked, “Are you ready?”\n\n'
        'The clock ticked twice on the landing.\n\n“Yes.”\n\n'
        'Another bell rang near the stairs.\n\n“Yes.”\n',encoding='utf-8')
    return path


@pytest.fixture
def local_model(monkeypatch):
    events = []
    identity = {'profile':'source-control','context':2048}
    monkeypatch.setattr(cast_setup,'active',lambda store:{'identity':identity})
    monkeypatch.setattr(cast_setup,'verified_recipe',
                        lambda store:(SimpleNamespace(context=2048,cache_key='f16',cache_value='f16',
                                                      draft=None,draft_cache_key='f16',draft_cache_value='f16'),identity))

    class Model:
        placement = {'device':'cpu','context':2048}
        allocation = {'cache':[{'key':'f16','value':'f16'}],'structured_cache':[]}

        def __init__(self,recipe,directory):
            pass

        def __enter__(self):
            events.append('started')
            return self

        def __exit__(self,*exc):
            events.append('closed')

        def decide(self,messages,schema,limit):
            payload = json.loads(messages[1]['content'])
            events.append(payload)
            picks = {role['name']:slot for slot,role in payload['roles'].items()}
            return {slot:picks[name] for slot,name in zip(payload['requested'],('Mira','Jon'))},{'preflight_tokens':125}

    monkeypatch.setattr(local_text,'LocalTextRuntime',Model)
    return events


def actor_rows(result,text):
    return [u['cast']['label'] for u in result['utterances'] if u['text']==text]


def test_plan_routes_identical_quotes_by_source_and_preserves_confirmed_actors(source,tmp_path,local_model,capsys):
    arguments = ['--home',str(tmp_path/'store'),'plan',str(source),'--full-cast','--offline','--json']
    assert cli.main(arguments)==0
    baseline = json.loads(capsys.readouterr().out)
    assert not local_model
    assert cli.main([*arguments,'--cast-analysis','enhanced'])==0
    enhanced = json.loads(capsys.readouterr().out)
    assert actor_rows(enhanced,'“Are you ready?”')==actor_rows(baseline,'“Are you ready?”')==['Mira','Jon']
    assert actor_rows(enhanced,'“Yes.”')==['Mira','Jon']
    assert ' '.join(u['text'] for u in enhanced['utterances'])==' '.join(u['text'] for u in baseline['utterances'])
    assert local_model[0]=='started' and local_model[-1]=='closed'
    assert len(local_model[1]['requested'])==len(local_model[1]['fixed'])==2
    assert len(enhanced['full_cast']['analysis']['applied'])==2
    assert 'full_cast' not in enhanced['decisions'][0]['section_policy']


def test_queue_resumes_committed_analysis_without_loading_the_model_again(source,tmp_path,local_model,monkeypatch):
    store = Store(tmp_path/'store')

    def interrupt(point):
        if point=='after_cast_analysis_batch':
            raise InterruptedError('after checkpoint')

    monkeypatch.setattr(cast_analysis,'fault',interrupt)
    with pytest.raises(InterruptedError):
        jobs.create(store,source,'cast:nigel-thornberry',{'full_cast':{}},cast_analysis=True)
    job, = store.jobs()
    assert job['intake']['state']=='pending' and job['plan']['utterances']==[]
    assert local_model[-1]=='closed'
    monkeypatch.setattr(cast_setup,'verified_recipe',lambda store:pytest.fail('The batch was already saved.'))
    result = jobs.finish_intake(store,job['id'])
    job = store.get(job['id'])
    assert result['status']=='queued' and actor_rows(job['plan'],'“Yes.”')==['Mira','Jon']
    jobs.repair(store,job['id'],alias='landing=stairwell',expect_revision=1)
    repaired = store.get(job['id'])
    assert repaired['revision']==2
    assert actor_rows(repaired['plan'],'“Yes.”')==['Mira','Jon']
    assert local_model.count('started')==1


def test_resume_keeps_context_windows_when_a_batch_was_split(source,tmp_path,local_model,monkeypatch):
    with source.open('a',encoding='utf-8') as stream:
        for index in range(18):
            stream.write(f'\nThe signal flickered at point {index}.\n\n“I hear the radio.”\n')
    doc = inspect_source(source)
    store = Store(tmp_path/'store')

    def small_context(self,messages,schema,limit):
        if len(schema['properties'])>8:
            raise local_text.ContextLimit('The prompt is too large.')
        template = json.loads(messages[1]['content'])
        local_model.append(template['source'])
        role = next(iter(template['roles']))
        return dict.fromkeys(template['requested'],role),{}

    monkeypatch.setattr(local_text.LocalTextRuntime,'decide',small_context)
    ordinary = cast_analysis.enhanced_policy(store,doc,{'full_cast':{}})
    assert [len(run['targets']) for run in ordinary['full_cast']['analysis']['runs']]==[8,8,4]
    checkpoint = tmp_path/'recovery.json'

    def interrupt(point):
        if point=='after_cast_analysis_batch':
            raise InterruptedError

    with monkeypatch.context() as controls:
        controls.setattr(cast_analysis,'fault',interrupt)
        with pytest.raises(InterruptedError):
            cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    resumed = cast_analysis.enhanced_policy(store,doc,{'full_cast':{}},checkpoint)
    assert resumed==ordinary


def test_repairs_preserve_exact_anchors_and_manual_ownership_wins(source,tmp_path,local_model):
    doc = inspect_source(source)
    policy = cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}})
    first = plan(doc,policy)
    config = policy['full_cast']
    row = next(v for v in config['analysis']['decisions'].values() if v['speaker'] is not None)
    part, = row['parts']
    claimed = {k:v for k,v in part.items() if k!='sha256'} | {
        'expected_source_sha256':part['sha256'],'speaker':'narrator','reason':'Direct editorial assignment'}
    manual = plan(doc,{'full_cast':{**config,'spans':[claimed]}})
    assert len(manual['full_cast']['analysis']['applied'])==1
    assert len(manual['full_cast']['analysis']['stale'])==1

    blocks = [replace(block,source=block.source.replace('twice','once!')) for block in doc.blocks]
    revised = plan(replace(doc,blocks=blocks),policy)
    assert revised['full_cast']['analysis']['applied']==first['full_cast']['analysis']['applied']
    assert revised['full_cast']['analysis']['context_changed']==first['full_cast']['analysis']['applied']

    blocks = [replace(block,source='“No!”') if block.id==part['block'] else block for block in doc.blocks]
    revised = plan(replace(doc,blocks=blocks),policy)
    assert len(revised['full_cast']['analysis']['applied'])==1
    assert len(revised['full_cast']['analysis']['stale'])==1


def test_missing_setup_explains_command_without_downloading(source,tmp_path,capsys):
    state = str(tmp_path/'store')
    code = cli.main(['--home',state,'plan',str(source),'--full-cast','--cast-analysis','enhanced','--json'])
    error = json.loads(capsys.readouterr().out)['error']
    assert code==2 and error['code']=='cast_analysis_setup'
    assert state in error['action'] and 'setup --cast-analysis' in error['action']
    assert not list((tmp_path/'store'/'assets').iterdir())


def test_speaker_resolution_preserves_a_printed_whisper(source,tmp_path,local_model):
    text = source.read_text(encoding='utf-8').replace('“Yes.”','“Yes,” she whispered.',1)
    source.write_text(text,encoding='utf-8')
    doc = inspect_source(source)
    result = plan(doc,cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}}))
    line = next(u for u in result['utterances'] if u['text']=='“Yes,”')
    assert line['cast']['label']=='Mira'
    assert line['performance_candidate']['recipe']=='whisper'
    tag = next(u for u in result['utterances'] if 'she whispered.' in u['text'])
    assert tag['cast']['speaker']=='narrator'
    assert 'performance_candidate' not in tag


def test_an_unnamed_first_person_speaker_is_distinct_from_named_roles(source,tmp_path,local_model):
    text = source.read_text(encoding='utf-8').replace('“Yes.”','“Yes,” I said.',1)
    source.write_text(text,encoding='utf-8')
    doc = inspect_source(source)
    result = plan(doc,cast_analysis.enhanced_policy(Store(tmp_path/'store'),doc,{'full_cast':{}}))
    prompt = local_model[1]
    assert 'viewpoint' in prompt['fixed'].values()
    assert len(prompt['requested'])==1
    quoted = next(row for row in result['full_cast']['quotation_fragments'] if row.get('first_person_report'))
    assert quoted['speaker'] is None
    reading = next(u for u in result['utterances'] if '“Yes,” I said.' in u['text'])
    assert reading['cast']['speaker']=='narrator'
