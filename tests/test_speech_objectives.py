"""Scoped character-goal software contracts; mock replies do not qualify acting."""
from copy import deepcopy
import pytest
from audiobook import cast_analysis,cast_scene,cast_listener,full_cast,planner
from audiobook.core import Block,Document,Error,key


def fixture():
 doc=Document('The door','text','source',[
  Block('a','Mira wanted the child to remain close while she checked the door.',{}),
  Block('b','“Stay here,” said Mira hoarsely.',{}),
  Block('c','The child nodded.',{})])
 graph=full_cast.Analysis(doc,{})
 target,=cast_listener.targets(graph)
 return doc,{'speech_requests':[target['parts'][0]]}


def apply(doc,config,judgment='compatible_choice',instruction='Keep the child close through a gently firm request.'):
 graph=full_cast.Analysis(doc,config);saved={'revision':cast_scene.REVISION,'roles':{}}
 class Model:
  calls=0
  def decide(self,messages,schema,budget):
   self.calls+=1
   assert messages[0]['content']==cast_scene.SPEECH_OBJECTIVE_PROMPT
   return {'judgment':judgment,'instruction':instruction,'witnesses':['c1'],
           'rationale':'Software fixture, not a model judgment.'},{}
 model=Model();events=[]
 for _ in range(2):cast_scene.complete(lambda:model,[],graph,saved,events.append)
 assert model.calls==1 and events==['after_cast_speech_objective']
 assert cast_scene.objectives_complete(graph,saved)
 receipt={'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
          'identity':{},'decisions':{},'runs':[],'oversized':[],'scenes':saved}
 return planner.plan(doc,{'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}}),saved


def test_local_objective_appends_to_hoarseness_without_replacing_words_or_actors():
 doc,config=fixture();before=planner.plan(doc,{'full_cast':config});after,_=apply(doc,config)
 old,= [u for u in before['utterances'] if u['cast']['kind']=='dialogue']
 new,= [u for u in after['utterances'] if u['cast']['kind']=='dialogue']
 base=old['performance_candidate']['instruction']
 assert 'hoarse' in base
 assert new['performance_candidate']['instruction']==base+' Keep the child close through a gently firm request.'
 assert new['performance_candidate']['synthesis']==new['text']==old['text']
 assert new['cast']['speaker']==old['cast']['speaker']
 assert [(u['text'],u['cast']['speaker'],u['cast']['reading_parts']) for u in before['utterances']]==[(u['text'],u['cast']['speaker'],u['cast']['reading_parts']) for u in after['utterances']]
 assert before['full_cast']['roles']==after['full_cast']['roles']
 assert [u.get('reactions_after') for u in before['utterances']]==[u.get('reactions_after') for u in after['utterances']]
 assert all(not u['cast'].get('speech_objective') for u in after['utterances'] if u['cast']['speaker']=='narrator')


@pytest.mark.parametrize('judgment',['no_extra_effect','uncertain'])
def test_abstention_keeps_the_existing_baseline_not_a_neutral_replacement(judgment):
 doc,config=fixture();before=planner.plan(doc,{'full_cast':config});after,_=apply(doc,config,judgment,None)
 assert [u.get('performance_candidate') for u in before['utterances']]==[u.get('performance_candidate') for u in after['utterances']]
 assert after['full_cast']['scene_direction']['speech_reviews'][0]['state']==judgment


@pytest.mark.parametrize('bad',['hash','narrator','partial','overlap'])
def test_source_guards_run_before_any_scene_model_call(bad):
 doc,config=fixture();part=config['speech_requests'][0]
 if bad=='hash':part['sha256']='wrong'
 elif bad=='narrator':
  from audiobook.core import digest
  part.update(block='a',start=0,end=len(doc.blocks[0].source),sha256=digest(doc.blocks[0].source.encode()))
 elif bad=='partial':part['start']+=1
 else:config['speech_requests'].append(dict(part))
 with pytest.raises(Error):
  cast_scene.complete(lambda:pytest.fail('Invalid scope reached model'),[],full_cast.Analysis(doc,config),{'roles':{}},lambda _:None)


def test_authored_instruction_and_off_mode_keep_precedence():
 doc,config=fixture();after,saved=apply(doc,config)
 receipt=after['policy']['full_cast']['analysis'];request=config['speech_requests'][0]
 authored={'full_cast':{**config,'analysis':receipt},'document':{'source_sha256':doc.source_sha256,
  'performance':{'passage_instructions':{'b':{'source':{k:v for k,v in request.items() if k!='block'},
  'speaker':next(u['cast']['speaker'] for u in after['utterances'] if u['cast']['kind']=='dialogue'),
  'instruction':'Keep this exact authored direction.'}}}}}
 plan=planner.plan(doc,authored)
 directed=[u['performance_candidate']['instruction'] for u in plan['utterances'] if u.get('performance_candidate',{}).get('passage_instruction')]
 assert directed==['Keep this exact authored direction.']
 off=planner.plan(doc,{**authored,'performance':'off'})
 assert not any(u.get('performance_candidate') for u in off['utterances'])


def test_context_and_tamper_cannot_reuse_a_local_goal_and_request_removal_restores_baseline():
 doc,config=fixture();after,saved=apply(doc,config)
 changed=deepcopy(doc);changed.source_sha256='changed';changed.blocks[-1].source='The child ran away.'
 assert not cast_scene.objectives_complete(full_cast.Analysis(changed,config),saved)
 stale=deepcopy(after['policy']);stale['full_cast'].pop('speech_requests')
 restored=planner.plan(doc,stale);baseline=planner.plan(doc,{'full_cast':{}})
 assert [u.get('performance_candidate') for u in restored['utterances']]==[u.get('performance_candidate') for u in baseline['utterances']]
 next(iter(saved['speech_objectives'].values()))['reply']['instruction']='Changed after review.'
 with pytest.raises(Error):cast_scene.objectives_complete(full_cast.Analysis(doc,config),saved)


def test_goal_without_old_texture_uses_existing_scene_scope_for_plain_native_instruction():
 from audiobook import performance
 from test_prompt_banks import cuda_recipe
 doc,config=fixture();doc.blocks[1].source='“Stay here,” said Mira.'
 # Rebuild the exact source request after the reporting-only fixture change.
 target,=cast_listener.targets(full_cast.Analysis(doc,{}));config['speech_requests']=[target['parts'][0]]
 after,_=apply(doc,config)
 unit,=[u for u in after['utterances'] if u['cast']['kind']=='dialogue']
 assert unit['performance_candidate']['recipe']=='cast_scene'
 assert unit['performance_candidate']['scene_score']['role']==unit['cast']['speaker']
 # Catalogue-derived software identity; real accepted-reference bindings are qualified separately.
 backend=cuda_recipe()
 voice={'reference_sha256':'e'*64,'transcript':'A software conditioning fixture.'}
 performance.bind(after,backend,voice)
 text,options=performance.request(unit)
 assert text==unit['text'] and options['instruction']=='Keep the child close through a gently firm request.'
 assert options.get('cfg_scale',1)==1
