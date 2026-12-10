"""Routing/ownership contracts; actual acting quality needs native listening."""
from copy import deepcopy
import json

import pytest

from audiobook import performance, planner, prompt_banks
from audiobook.core import Error, digest, key
from audiobook.full_cast import voice_identity
from audiobook.importers import inspect


VOICE = {'reference_sha256':'a'*64,'transcript':'A reference in the accepted voice.'}


def backend():
    runtime,models,archives = performance.pinned_backends()
    return {'profile':'cpu-q8','runtime_revision':runtime,'runtime_platform':'linux_x86_64',
            'runtime_archive_sha256':archives['linux_x86_64'],'model_sha256':models['cpu-q8'],
            'settings':{'device':'cpu'}}


def bank(mode='speech', **changes):
    return {'id':'enduring-pain','revision':1,'intent':'sustained_agony','mode':mode,
            'backend_sha256':key(backend()),'reference_identity':key(voice_identity(VOICE)),
            **({'event_kind':'scream'} if mode=='vocal' else {}),
            'variants':[{'id':name,'instruction':direction,'approval':'Explicitly authored software fixture; no acoustic claim.',
                         **({'synthesis':sound} if mode=='vocal' else {})}
                        for name,direction,sound in [
                            ('endure','Fight through pain to reassure the person beside you.','GAHHHH!'),
                            ('defy','You are hurt but refuse to show your opponent weakness.','Ah...'),
                            ('steady','Pain catches your breath; gather yourself and keep going.','Nngh...')]],
            **changes}


def speech_plan(seed=42, count=40, selected=None):
    return {'source_sha256':'b'*64,'policy':{'document':{'performance':{'prompt_banks':[selected or bank()]}}},
            'performance':{},'utterances':[{'id':f'u{index+1:05d}','text':'I can continue.',
                'seed':seed,'cast':{'speaker':'actor','occurrence':str(index)},
                'performance':{'recipe':'passage_instruction','revision':1,'synthesis':'I can continue.',
                               'instruction':'The original source-owned direction.','cfg_scale':1,
                               'prompt_bank':'sustained_agony'}} for index in range(count)]}


def routed_requests(plan):
    prompt_banks.bind(plan,backend(),VOICE,{'actor':VOICE})
    return [performance.request(unit) for unit in plan['utterances']]


def test_seeded_variety_retains_words_and_avoids_immediate_repeats():
    plan = speech_plan()
    requests = routed_requests(plan)
    choices = [unit['performance']['prompt_bank_selection']['variant'] for unit in plan['utterances']]
    assert len(set(choices))==3
    assert all(left!=right for left,right in zip(choices,choices[1:]))
    assert all(text=='I can continue.' for text,_ in requests)
    assert all(0<=options['seed']<2**32 for _,options in requests)
    assert len({options['seed'] for _,options in requests})>1
    assert requests==routed_requests(speech_plan())
    assert requests!=routed_requests(speech_plan(seed=91))
    restored = json.loads(json.dumps(plan))
    assert requests==routed_requests(restored)
    assert [performance.request_identity(u) for u in plan['utterances']]==[
        performance.request_identity(u) for u in restored['utterances']]
    unit = restored['utterances'][0]
    chosen = deepcopy(unit['performance']['prompt_bank_selection'])
    prior_seed = performance.request(unit)[1]['seed']
    unit['seed'] = (prior_seed+1)%(2**32)
    assert performance.request(unit)[1]['seed']==unit['seed']!=prior_seed
    assert unit['performance']['prompt_bank_selection']==chosen


def test_seed_qualified_methods_vary_without_unreviewed_native_seed_draws():
    methods = bank()
    reviewed = dict(zip(('endure','defy','steady'),(0,42,45),strict=True))
    for method in methods['variants']:
        method['seed'] = reviewed[method['id']]
    plan = speech_plan(selected=methods)
    requests = routed_requests(plan)
    variants = [u['performance']['prompt_bank_selection']['variant'] for u in plan['utterances']]
    assert set(variants)==set(reviewed)
    assert all(a!=b for a,b in zip(variants,variants[1:]))
    assert [options['seed'] for _,options in requests]==[reviewed[v] for v in variants]
    assert all(performance.request_identity(u)['prompt_bank_sampling']['reviewed_seed_retained']
               for u in plan['utterances'])
    resumed = json.loads(json.dumps(plan))
    assert routed_requests(resumed)==requests
    unit = resumed['utterances'][0]
    recorded = deepcopy(unit['performance']['prompt_bank_selection'])
    unit['seed'] = (unit['seed']+1)%(2**32)
    rerender = performance.request(unit)
    identity = performance.request_identity(unit)
    assert rerender[1]['seed']==unit['seed']!=recorded['reviewed_seed']
    assert identity['prompt_bank_selection']==recorded
    assert identity['prompt_bank_sampling']=={'reviewed_seed':recorded['reviewed_seed'],
        'requested_seed':unit['seed'],'reviewed_seed_retained':False}
    assert routed_requests(resumed)[0]==rerender


@pytest.mark.parametrize('seed',(-1,2**32,42.0,True,'42'))
def test_reviewed_native_seed_requires_a_valid_integer(seed):
    invalid = bank()
    invalid['variants'][0]['seed'] = seed
    with pytest.raises(Error,match='reviewed variant seed'):
        prompt_banks.definitions({'prompt_banks':[invalid]})


@pytest.mark.parametrize('change',('voice','transcript','backend','intent'))
def test_reviewed_method_does_not_leak_to_another_voice_backend_or_state(change):
    plan = speech_plan(count=1)
    voices = {'actor':dict(VOICE)}
    target = backend()
    if change=='voice':
        voices['actor']['reference_sha256']='c'*64
    elif change=='transcript':
        voices['actor']['transcript']='Different conditioning words.'
    elif change=='backend':
        target['model_sha256']='d'*64
    else:
        plan['utterances'][0]['performance']['prompt_bank']='intense_pleasure'
    with pytest.raises(Error,match='No reviewed bank matches'):
        prompt_banks.bind(plan,target,VOICE,voices)


def test_withdrawn_variant_is_retained_in_history_but_not_new_selections():
    original = speech_plan()
    requests = routed_requests(original)
    amended = bank(revision=2)
    amended['variants'][0]['active']=False
    updated = speech_plan(selected=amended)
    routed_requests(updated)
    assert all(u['performance']['prompt_bank_selection']['variant']!='endure' for u in updated['utterances'])
    assert requests==[performance.request(u) for u in json.loads(json.dumps(original))['utterances']]


def test_speech_bank_cannot_replace_words_with_a_synthetic_vocalization():
    invalid = bank()
    invalid['variants'][0]['synthesis']='GAHHHH!'
    with pytest.raises(Error,match='only vocal actions supply synthetic text'):
        prompt_banks.definitions({'prompt_banks':[invalid]})


def test_normal_passage_policy_freezes_the_bank_choice_and_invalidates_changed_methods(tmp_path):
    source=tmp_path/'book.txt'
    source.write_text('I can continue.\n\nThe door closed.',encoding='utf-8')
    document=inspect(source)
    block=next(b for b in document.blocks if b.source=='I can continue.')
    config={'prompt_banks':[bank()], 'passage_instructions':{
        block.id:{'text':block.source,'instruction':'Reassure your companion.','prompt_bank':'sustained_agony'}}}
    policy={'document':{'source_sha256':document.source_sha256,'performance':config}}
    plan=planner.plan(document,policy)
    assert performance.bind(plan,backend(),VOICE)
    unit=next(u for u in plan['utterances'] if u['text']==block.source)
    assert performance.request(unit)[0]==block.source
    assert 'prompt_bank_selection' in performance.request_identity(unit)
    before=json.loads(json.dumps(plan))
    assert not performance.bind(plan,backend(),VOICE)
    assert plan==before
    retained=planner.plan(document,policy)
    assert performance.bind(retained,backend(),VOICE,previous={unit['performance_candidate']['id']:unit})
    replayed=next(u for u in retained['utterances'] if u['text']==block.source)
    assert performance.request(replayed)==performance.request(unit)
    assert performance.request_identity(replayed)==performance.request_identity(unit)
    config2=deepcopy(config)
    config2['prompt_banks'][0]['revision']=2
    config2['prompt_banks'][0]['variants'][0]['instruction']='A newly reviewed interpretation.'
    changed=planner.plan(document,{'document':{'source_sha256':document.source_sha256,'performance':config2}})
    assert performance.bind(changed,backend(),VOICE,previous={unit['performance_candidate']['id']:unit})
    current=next(u for u in changed['utterances'] if u['text']==block.source)
    assert current['performance_candidate']['id']!=unit['performance_candidate']['id']
    assert performance.request_identity(current)!=performance.request_identity(unit)
    assert [u['text'] for u in changed['utterances']]==[u['text'] for u in plan['utterances']]


@pytest.mark.parametrize('reviewed_seed',(None,0,45))
def test_source_vocal_bank_keeps_the_actor_separate_from_narration(tmp_path,reviewed_seed):
    source=tmp_path/'book.txt'
    source.write_text('“Stay here,” Mira said. “I will,” Jon said.\n\nMira screamed.',encoding='utf-8')
    document=inspect(source)
    baseline=planner.plan(document,{'full_cast':{}})
    role=next(r['id'] for r in baseline['full_cast']['roles'] if r['label']=='Mira')
    block=next(b for b in document.blocks if b.source=='Mira screamed.')
    config={'prompt_banks':[bank('vocal')], 'vocal_reactions':[{
        'source':{'block':block.id,'start':0,'end':len(block.source),'sha256':digest(block.source.encode())},
        'speaker':role,'kind':'scream','instruction':'Source reports this actor screaming.',
        'prompt_bank':'sustained_agony'}]}
    if reviewed_seed is not None:
        for method in config['prompt_banks'][0]['variants']:
            method['seed'] = reviewed_seed
    plan=planner.plan(document,{'full_cast':{},'document':{'source_sha256':document.source_sha256,'performance':config}})
    assert performance.bind(plan,backend(),VOICE,voices={role:VOICE})
    actions=[u for u in plan['utterances'] if u.get('reaction',{}).get('prompt_bank_selection')]
    assert len(actions)==1
    action,=actions
    assert action['cast']['speaker']==role and action['text']==''
    assert action['reaction']['context']['block']==block.id
    assert action['reaction']['execution_state']=='reviewed_prompt_bank'
    assert performance.request(action)[0] in ('GAHHHH!','Ah...','Nngh...')
    if reviewed_seed is not None:
        assert performance.request(action)[1]['seed']==reviewed_seed
        assert performance.request_identity(action)['prompt_bank_sampling']=={
            'reviewed_seed':reviewed_seed,'requested_seed':reviewed_seed,'reviewed_seed_retained':True}
    assert [u['text'] for u in plan['utterances'] if 'reaction' not in u]==[
        u['text'] for u in baseline['utterances']]
    narrator=next(u for u in plan['utterances'] if u['text']=='Mira screamed.')
    assert narrator['cast']['speaker']=='narrator'


def test_source_scoped_speech_bank_follows_the_selected_character():
    from test_performance_scopes import direction, fixture, policy, readings

    document=fixture('The hinge rattled. “I can continue,” Mira said. The steps creaked.')
    baseline=planner.plan(document,{'full_cast':{}})
    mira=next(r['id'] for r in baseline['full_cast']['roles'] if r['label']=='Mira')
    entry={**direction(document,'I can continue',mira),'prompt_bank':'sustained_agony'}
    selected=policy(document,entry)
    selected['document']['performance']['prompt_banks']=[bank()]
    plan=planner.plan(document,selected)
    narrator={'reference_sha256':'f'*64,'transcript':'A separate narrator.'}
    assert performance.bind(plan,backend(),narrator,voices={mira:VOICE})
    assert readings(plan)==readings(baseline)
    routed=[u for u in plan['utterances'] if u.get('performance',{}).get('prompt_bank_selection')]
    assert len(routed)==1 and routed[0]['cast']['speaker']==mira
    assert performance.request(routed[0])[0]=='“I can continue,”'
