"""Exercise creative casting through ordinary preparation and saved-edition recovery."""
from copy import deepcopy
import json

import pytest

from audiobook import cast_actor,cast_analysis,cast_dossier_repair,cast_feedback,cast_imagination,cast_recast,cast_setup
from audiobook.core import Store,key,loadjson,writejson
from audiobook.full_cast import Analysis
from audiobook.intake import inspect_source
from audiobook.planner import CAST_SOURCE_VOICE_FIT,RULES,plan
from audiobook.dialogue_identity import for_rules
from test_cast_analysis import local_model


@pytest.fixture
def preparation(tmp_path,local_model):
    path=tmp_path/'quay.txt'
    path.write_text('“The boat is ready,” said Mira.\n\n“Wait for me,” said Jon.',encoding='utf-8')
    doc=inspect_source(path);store=Store(tmp_path/'state');checkpoint=tmp_path/'analysis.json'
    policy={'full_cast':{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon','voice':'narrator'}}}}
    def prepare():
        return cast_analysis.prepare(store,doc,policy,'enhanced',checkpoint)
    return doc,store,policy,checkpoint,prepare,local_model


def test_fresh_normal_preparation_builds_an_original_creative_actor(preparation):
    doc,_,policy,_,prepare,events=preparation
    result=prepare();actors=result['full_cast']['analysis']['actors']
    assert actors['creative_casting_revision']==1 and cast_actor.creative_current(actors)
    assert actors['creative_casting_recipe']==cast_imagination.recipe()
    assert set(actors['creative_personas'])=={'mira'}
    prepared=plan(doc,result);original=plan(doc,policy)
    assert [(u['text'],u['cast']['speaker']) for u in prepared['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in original['utterances']]
    proposal=prepared['full_cast']['dossiers']['mira']['actor_proposal']
    assert proposal['status']=='proposed' and proposal['creative_casting']['status']=='ready'
    dialogue=actors['creative_personas']['mira']['casting_dialogue']
    assert dialogue['occurrences'] and any('boat is ready' in row['words'] for row in dialogue['samples'])
    assert prepared['full_cast']['dossiers']['mira']['biography']['casting_dialogue']==dialogue
    assert 'observant traveler' in proposal['creative_casting']['persona']['portrait']
    assert 'jon' not in actors['profiles']
    assert events.count('started')==events.count('closed')==1
    before=deepcopy(events)
    assert prepare()==result and events==before


@pytest.mark.parametrize('stage',['after_cast_concept','after_cast_persona_imagination','after_cast_persona_fidelity'])
def test_normal_preparation_resumes_each_creative_stage_without_repeating_it(preparation,monkeypatch,stage):
    _,_,_,checkpoint,prepare,events=preparation
    def interrupt(current):
        if current==stage:raise InterruptedError
    with monkeypatch.context() as temporary:
        temporary.setattr(cast_analysis,'fault',interrupt)
        with pytest.raises(InterruptedError):prepare()
    saved=loadjson(checkpoint)
    assert not saved['complete']
    assert saved['receipt']['actors']['creative_casting_revision']==1
    result=prepare();assert cast_actor.creative_current(result['full_cast']['analysis']['actors'])
    requests=[event for event in events if isinstance(event,dict)]
    assert len([r for r in requests if 'character_material' in r and 'proposed_casting' not in r
                and 'casting_concept' not in r])==1
    assert len([r for r in requests if 'casting_concept' in r])==1
    assert len([r for r in requests if 'proposed_casting' in r])==1


def legacy_preparation(preparation):
    """Build a valid saved receipt with the pre-creative actor contract."""
    doc,_,policy,checkpoint,prepare,_=preparation
    prepare();saved=loadjson(checkpoint);receipt=saved['receipt']
    graph=Analysis(doc,policy['full_cast'],identity_revision=for_rules(RULES),
                   source_voice_fit=CAST_SOURCE_VOICE_FIT[RULES])
    actors={'revision':cast_actor.REVISION,'profiles':{},'casting_inference_revision':1}
    class Reader:
        def decide(self,messages,schema,budget):
            fields=schema['properties']
            if set(fields)=={'culture','basis','cue'}:
                return {'culture':'General American','basis':'setting','cue':'Legacy test setting.'},{}
            if set(fields)=={'placement','cue'}:
                return {'placement':'feminine','cue':'Legacy test actor.'},{}
            return {name:spec['enum'][0] for name,spec in fields.items()},{}
    cast_actor.complete(Reader,[('mira',{'claims':[],'sections':[]})],graph,actors,lambda *_:None,
                        source_registers=True,source_voice_fit=graph.source_voice_fit)
    actors['complete']=True;receipt['actors']=actors
    writejson(checkpoint,{**saved,'receipt':receipt,'sha256':key(receipt)})
    return deepcopy(receipt)


def test_a_completed_legacy_preparation_keeps_its_recipe_and_voices(preparation):
    _,_,_,_,prepare,events=preparation
    legacy=legacy_preparation(preparation);before=deepcopy(events)
    result=prepare()['full_cast']['analysis']
    assert result=={**legacy,'sha256':key(legacy)}
    assert events==before and 'creative_casting_revision' not in result['actors']


@pytest.mark.parametrize('completed',[True,False])
def test_model_profile_change_does_not_opt_a_legacy_edition_into_new_casting(preparation,monkeypatch,completed):
    _,store,_,checkpoint,prepare,events=preparation
    legacy=legacy_preparation(preparation);events.clear()
    if not completed:
        saved=loadjson(checkpoint);saved['complete']=False;writejson(checkpoint,saved)
    recipe,_=cast_setup.verified_recipe(store)
    profile={'profile':'replacement-control','context':2048}
    monkeypatch.setattr(cast_setup,'active',lambda _:{'identity':profile})
    monkeypatch.setattr(cast_setup,'verified_recipe',lambda _:(recipe,profile))
    result=prepare()['full_cast']['analysis']
    assert result['profile']==(legacy['profile'] if completed else profile)
    assert 'creative_casting_revision' not in result['actors']
    assert not any('character_material' in e for e in events if isinstance(e,dict))


@pytest.mark.parametrize('creative',[False,True])
def test_targeted_repair_inherits_the_saved_creative_recipe(preparation,creative):
    doc,store,policy,checkpoint,prepare,events=preparation
    if not creative:legacy_preparation(preparation)
    current=prepare();before=deepcopy(current['full_cast']['analysis']);events.clear()
    repaired=cast_dossier_repair.refresh(store,doc,current['full_cast'],RULES,
                                         checkpoint.with_name('repair.json'),actor_roles=['mira'])
    actors=repaired['analysis']['actors']
    assert (actors.get('creative_casting_revision')==1)==creative
    assert actors['profiles']==before['actors']['profiles']
    assert actors.get('creative_personas')==before['actors'].get('creative_personas')
    assert not events


def test_creative_prompt_change_refreshes_a_completed_preparation_without_source_reanalysis(preparation,monkeypatch):
    doc,_,_,_,prepare,events=preparation
    first=prepare();before=deepcopy(first['full_cast']['analysis']);events.clear()
    monkeypatch.setattr(cast_imagination,'FIT',cast_imagination.FIT+' Check ordinary presence carefully.')
    assert not cast_actor.creative_current(before['actors'])
    second=prepare();after=second['full_cast']['analysis']
    assert cast_actor.creative_current(after['actors'])
    assert after['dossier']==before['dossier'] and after['decisions']==before['decisions']
    assert after['actors']['creative_personas']['mira']['previous_generations']==[
        before['actors']['creative_personas']['mira']]
    assert not any('requested' in e or 'permitted_facets' in e for e in events if isinstance(e,dict))
    assert plan(doc,first)['utterances']==plan(doc,second)['utterances']


def test_context_recipe_refresh_reuses_unchanged_character_material(preparation,monkeypatch):
    _,_,_,_,prepare,events=preparation
    first=prepare();before=deepcopy(first['full_cast']['analysis']);events.clear()
    monkeypatch.setattr(cast_imagination,'CONTEXT_REVISION',cast_imagination.CONTEXT_REVISION+1)
    assert not cast_actor.creative_current(before['actors'])
    second=prepare()['full_cast']['analysis']
    assert cast_actor.creative_current(second['actors'])
    assert second['actors']['creative_personas']==before['actors']['creative_personas']
    assert second['dossier']==before['dossier'] and second['decisions']==before['decisions']
    assert not events


@pytest.mark.parametrize('frame_enabled', [False, True])
def test_profile_replacement_preserves_the_explicit_character_frame_stage(preparation,monkeypatch,frame_enabled):
    from audiobook import cast_frame_distillation

    _,store,_,checkpoint,prepare,_=preparation
    prepare();saved=loadjson(checkpoint)
    if frame_enabled:
        saved['receipt']['actors'].update(reference_character_frame_revision=1,
            reference_character_frame_recipe=cast_frame_distillation.recipe())
    saved.update(complete=False,sha256=key(saved['receipt']));writejson(checkpoint,saved)
    recipe,_=cast_setup.verified_recipe(store)
    profile={'profile':'replacement-frame-control','context':2048}
    monkeypatch.setattr(cast_setup,'active',lambda _:{'identity':profile})
    monkeypatch.setattr(cast_setup,'verified_recipe',lambda _:(recipe,profile))
    actors=prepare()['full_cast']['analysis']['actors']
    assert (actors.get('reference_character_frame_revision')==1)==frame_enabled
    if frame_enabled:
        assert actors['reference_character_frame_recipe']==cast_frame_distillation.recipe()


def test_targeted_repair_keeps_an_opted_in_fitting_frame_without_model_work(preparation):
    from audiobook import cast_frame_distillation

    doc,store,_,checkpoint,prepare,events=preparation
    prepare();saved=loadjson(checkpoint)
    saved['receipt']['actors'].update(reference_character_frame_revision=1,
        reference_character_frame_recipe=cast_frame_distillation.recipe())
    saved['sha256']=key(saved['receipt']);writejson(checkpoint,saved)
    current=prepare();before=deepcopy(current['full_cast']['analysis']['actors']);events.clear()
    repaired=cast_dossier_repair.refresh(store,doc,current['full_cast'],RULES,
        checkpoint.with_name('frame-repair.json'),actor_roles=['mira'])
    assert repaired['analysis']['actors']==before and not events


@pytest.mark.parametrize('recovery', ['profile_change', 'new_checkpoint'])
@pytest.mark.parametrize('strategy', ['prose', 'techniques'])
def test_recovery_keeps_the_explicit_vocal_body_stage_and_selected_neighbor(preparation,monkeypatch,recovery,strategy):
    from audiobook import cast_frame_distillation, cast_vocal_body

    doc,store,_,checkpoint,prepare,events=preparation
    current=prepare();saved=loadjson(checkpoint)
    actors=saved['receipt']['actors']
    actors.update(reference_character_frame_revision=1, reference_character_frame_recipe=cast_frame_distillation.recipe(),
                  reference_vocal_body_revision=1, reference_vocal_body_recipe=cast_vocal_body.recipe(strategy))
    if strategy=='techniques':
        actors['reference_vocal_body_strategy']=strategy
    saved.update(complete=False,sha256=key(saved['receipt']));writejson(checkpoint,saved)
    if recovery=='profile_change':
        recipe,_=cast_setup.verified_recipe(store)
        profile={'profile':'replacement-vocal-body-control','context':2048}
        monkeypatch.setattr(cast_setup,'active',lambda _:{'identity':profile})
        monkeypatch.setattr(cast_setup,'verified_recipe',lambda _:(recipe,profile))
        result=prepare()
    else:
        specified={**current['full_cast'],'analysis':saved['receipt']}
        result=cast_analysis.prepare(store,doc,{'full_cast':specified},'enhanced',checkpoint.with_name('body-import.json'))
    actors=result['full_cast']['analysis']['actors']
    assert actors['reference_vocal_body_revision']==1
    assert actors['reference_vocal_body_recipe']==cast_vocal_body.recipe(strategy)
    assert actors.get('reference_vocal_body_strategy','prose')==strategy
    assert actors['reference_character_frame_revision']==1 and cast_actor.creative_current(actors)
    assert 'jon' not in actors['profiles']
    assert result['full_cast']['roles']['jon']==current['full_cast']['roles']['jon']
    before=deepcopy(events)
    assert cast_actor.creative_current(actors) and events==before


@pytest.mark.parametrize('strategy', ['prose', 'techniques'])
def test_vocal_body_prepares_a_person_before_siren_effects_and_resumes_without_new_calls(preparation,monkeypatch,strategy):
    from audiobook import cast_vocal_body,local_text

    doc,_,_,_,prepare,events=preparation
    current=prepare();actors=deepcopy(current['full_cast']['analysis']['actors'])
    graph=Analysis(doc,current['full_cast'],identity_revision=for_rules(RULES),
                   source_voice_fit=CAST_SOURCE_VOICE_FIT[RULES])
    biography=deepcopy(plan(doc,current)['full_cast']['dossiers']['mira']['biography'])
    biography['claims'].append({'id':'body','statement':'Mira is a siren.','scope':'identity',
        'facet':'embodiment','basis':'narrator_assertion','stance':'asserted'})
    biography['claims'].append({'id':'construction','statement':'Mira has crystalline vocal membranes.',
        'scope':'identity','facet':'embodiment','basis':'narrator_assertion','stance':'asserted'})
    cue='Let the vowels carry a light, layered ring while preserving the individual phrasing.'
    if strategy=='techniques':
        from audiobook import cast_vocal_techniques

        cue=' '.join(cast_vocal_techniques.CATALOGUE[name] for name in ('glass_shimmer','granular_edge'))
    Runtime=local_text.LocalTextRuntime;previous=Runtime.decide
    captured={};body_options={};schemas=[]
    original_material=cast_vocal_body.material
    def material(proposal,role,**options):
        value=original_material(proposal,role,**options)
        if value:
            captured[role['id']]=deepcopy(proposal)
            body_options[role['id']]=deepcopy(options)
            assert 'crystalline vocal membranes' in json.dumps(value['state']['physical'])
        return value
    def decide(self,messages,schema,limit):
        fields=set(schema['properties'])
        payload=json.loads(messages[1]['content'])
        if fields=={'form','direction'}:
            events.append(payload)
            return {'form':'nonstandard','direction':cue},{}
        if fields=={'form'}:
            events.append(payload)
            assert payload.keys()=={'physical'}
            return {'form':'nonstandard'},{}
        if fields=={'techniques','needs_research'}:
            events.append(payload)
            return {'techniques':['glass_shimmer','granular_edge'],'needs_research':False},{}
        if fields=={'audible','phrases'}:
            events.append(payload)
            return {'audible':True,'phrases':[payload['direction']]},{}
        if fields=={'verdict'}:
            events.append(payload)
            return {'verdict':'preserved'},{}
        if payload.get('pronunciation_fixed'):schemas.append(deepcopy(schema))
        return previous(self,messages,schema,limit)
    monkeypatch.setattr(cast_vocal_body,'material',material)
    monkeypatch.setattr(Runtime,'decide',decide)
    model=Runtime(None,None)
    options=({'vocal_body_strategy':'techniques'} if strategy=='techniques' else {'vocal_body':True})
    cast_actor.complete(lambda:model,[('mira',biography)],graph,actors,lambda _:None,**options)
    assert actors['reference_vocal_body_revision']==actors['reference_character_frame_revision']==1
    assert actors['reference_vocal_bodies']['mira']['status']=='ready'
    assert actors.get('reference_vocal_body_strategy','prose')==strategy
    assert body_options['mira']['strategy']==strategy
    assert cast_actor.creative_current(actors) and 'jon' not in actors['profiles']
    base=captured['mira']
    assert base['reference_character_frame']['form']['value']=='siren'
    assert 'An enchanting siren speaking softly' not in base['reference_direction']
    assert schemas and schemas[-1]['properties']['gesture']['enum']!=['connected sweep']
    result=cast_vocal_body.apply(base,graph.roles['mira'],actors['reference_vocal_bodies']['mira'],
                               **body_options['mira'])
    assert result['reference_direction']==base['reference_direction']+' '+cue
    assert result['profile']==base['profile']
    before=deepcopy(events)
    cast_actor.complete(lambda:model,[('mira',biography)],graph,actors,lambda _:None)
    assert events==before


@pytest.mark.parametrize('legacy',[False,True])
@pytest.mark.parametrize('recovery',['profile_change','new_checkpoint'])
def test_recovery_preserves_scoped_listener_intent_and_selected_voices(preparation,monkeypatch,legacy,recovery):
    doc,store,_,checkpoint,prepare,events=preparation
    if legacy:
        legacy_preparation(preparation)
    current=prepare()
    operation={'action':'recast','role':'mira','reason':'Rejected: UK pronunciation and room echo.'}
    job={'plan':{'utterances':[{'cast':{'speaker':'mira'}}],'full_cast':{'dossiers':{}}}}
    recast=cast_recast.edit(job,current['full_cast'],operation)
    original=deepcopy(recast)
    expected=deepcopy(recast['analysis']['actors']['creative_casting_roles'])
    if recovery=='profile_change':
        saved=loadjson(checkpoint)
        saved['receipt']['actors']=recast['analysis']['actors']
        saved.update(complete=False,sha256=key(saved['receipt']))
        writejson(checkpoint,saved)
        recipe,_=cast_setup.verified_recipe(store)
        profile={'profile':'scoped-recast-replacement-control','context':2048}
        monkeypatch.setattr(cast_setup,'active',lambda _:{'identity':profile})
        monkeypatch.setattr(cast_setup,'verified_recipe',lambda _:(recipe,profile))
        resume=prepare
    else:
        resume=lambda:cast_analysis.prepare(store,doc,{'full_cast':recast},'enhanced',
                                            checkpoint.with_name('imported-recast.json'))
    events.clear()
    result=resume();actors=result['full_cast']['analysis']['actors']
    assert actors['creative_casting_roles']==expected and recast==original
    assert (actors.get('creative_casting_revision')==1)==(not legacy)
    assert set(actors['creative_personas'])=={'mira'}
    assert result['full_cast']['roles']['jon']==current['full_cast']['roles']['jon']
    assert 'jon' not in actors['profiles']
    prepared=plan(doc,result)
    proposal=prepared['full_cast']['dossiers']['mira']['actor_proposal']
    assert proposal['reference_seed_offset']==expected['mira']['reference_seed_offset']
    assert proposal['creative_casting']['status']=='ready'
    assert [(u['text'],u['cast']['speaker']) for u in prepared['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in plan(doc,current)['utterances']]
    feedback=cast_feedback.rejected_actor(operation['reason'])
    requests=[e for e in events if isinstance(e,dict)]
    assert len([e for e in requests if e.get('casting_feedback')==feedback])>=7
    assert any(e.get('casting_feedback')==feedback and 'character_material' in e for e in requests)
    before=deepcopy(events)
    assert resume()==result and events==before


@pytest.mark.parametrize('legacy',[False,True])
@pytest.mark.parametrize('replace_profile',[False,True])
def test_current_recast_recipe_takes_precedence_over_an_older_completed_checkpoint(preparation,monkeypatch,legacy,replace_profile):
    doc,store,_,checkpoint,prepare,events=preparation
    if legacy:
        legacy_preparation(preparation)
    current=prepare()
    job={'plan':{'utterances':[{'cast':{'speaker':'mira'}}],'full_cast':{'dossiers':{}}}}
    first=cast_recast.edit(job,current['full_cast'],
        {'action':'recast','role':'mira','reason':'Rejected: UK pronunciation and room echo.'})
    recovered=checkpoint.with_name('current-intent.json')
    previous=cast_analysis.prepare(store,doc,{'full_cast':first},'enhanced',recovered)
    second=cast_recast.edit(job,previous['full_cast'],
        {'action':'recast','role':'mira','reason':'The replacement sounds distant and still has an echo.'})
    expected=deepcopy(second['analysis']['actors']['creative_casting_roles'])
    assert expected['mira']['generation']==2
    if replace_profile:
        recipe,_=cast_setup.verified_recipe(store)
        profile={'profile':'latest-scoped-intent-control','context':2048}
        monkeypatch.setattr(cast_setup,'active',lambda _:{'identity':profile})
        monkeypatch.setattr(cast_setup,'verified_recipe',lambda _:(recipe,profile))
    events.clear()
    result=cast_analysis.prepare(store,doc,{'full_cast':second},'enhanced',recovered)
    actors=result['full_cast']['analysis']['actors']
    assert actors['creative_casting_roles']==expected
    assert (actors.get('creative_casting_revision')==1)==(not legacy)
    assert 'jon' not in actors['profiles']
    assert result['full_cast']['roles']['jon']==current['full_cast']['roles']['jon']
    if not replace_profile:
        assert result['full_cast']['analysis']['dossier']==previous['full_cast']['analysis']['dossier']
        assert actors['creative_personas']['mira']['previous_generations']==[
            previous['full_cast']['analysis']['actors']['creative_personas']['mira']]
    history=expected['mira']['feedback_history']
    assert any(row['comment']=='Rejected: UK pronunciation and room echo.' for row in history)
    feedback=cast_feedback.rejected_actor(expected['mira']['feedback'],history=history)
    assert feedback['comment']=='The replacement sounds distant and still has an echo.'
    assert len([e for e in events if isinstance(e,dict) and e.get('casting_feedback')==feedback])>=7
    prepared=plan(doc,result)
    assert prepared['full_cast']['dossiers']['mira']['actor_proposal']['reference_seed_offset']==expected['mira']['reference_seed_offset']
    assert [(u['text'],u['cast']['speaker']) for u in prepared['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in plan(doc,current)['utterances']]
    before=deepcopy(events)
    assert cast_analysis.prepare(store,doc,{'full_cast':second},'enhanced',recovered)==result
    assert events==before
