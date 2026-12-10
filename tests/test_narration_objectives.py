"""Software contracts for the existing managed scene stage; not acting-quality tests."""
from copy import deepcopy
import pytest

from audiobook import cast_analysis,cast_scene,full_cast,planner
from audiobook.core import Block,Document,Error,digest,key
from test_local_vocal_actions import source_readers


def fixture():
 text='The crates went on forever. Every day felt like the last.'
 doc=Document('The shift','text','shift-source',[Block('body',text,{}),Block('reply','“Stop,” said Mira.',{})])
 start=text.index('Every')
 request={'block':'body','start':start,'end':len(text),'sha256':digest(text[start:].encode())}
 config={'narration_requests':[request]}
 return doc,config


def receipt(doc,ledger):
 value={'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
        'identity':{},'decisions':{},'runs':[],'oversized':[],'scenes':ledger}
 return {**value,'sha256':key(value)}


def interpret(doc,config,judgment='compatible_choice',instruction='Let the reflection feel quietly weary.'):
 analysis=full_cast.Analysis(doc,config)
 ledger={'revision':cast_scene.REVISION,'roles':{}}
 class Runtime:
  calls=0
  def decide(self,messages,schema,limit):
   self.calls+=1
   return {'judgment':judgment,'instruction':instruction,'witnesses':['w1'],
           'rationale':'A source-bound software fixture, not a model-quality judgment.'},{'fixture':True}
 runtime=Runtime();checkpoints=[]
 cast_scene.complete(lambda:runtime,[],analysis,ledger,checkpoints.append)
 cast_scene.complete(lambda:runtime,[],analysis,ledger,checkpoints.append)
 assert runtime.calls==1 and checkpoints==['after_cast_narration_objective']
 assert cast_scene.narration_complete(analysis,ledger)
 return ledger


def test_normal_scene_completion_projects_exact_narrator_words_without_manual_instruction():
 doc,config=fixture();before=planner.plan(doc,{'full_cast':config})
 assert before['full_cast']['scene_direction']['narration_reviews'][0]['state']=='pending'
 ledger=interpret(doc,config)
 policy={'full_cast':{**config,'analysis':receipt(doc,ledger)}}
 after=planner.plan(doc,policy)
 directed=[u for u in after['utterances'] if u.get('performance_candidate',{}).get('passage_instruction')]
 assert len(directed)==1
 unit,=directed
 assert unit['text']=='Every day felt like the last.' and unit['cast']['speaker']=='narrator'
 assert unit['performance_candidate']['instruction']=='Let the reflection feel quietly weary.'
 assert unit['performance_candidate']['synthesis']==unit['text']
 assert source_readers(before,doc)==source_readers(after,doc)
 assert ''.join(''.join(u['text'].split()) for u in before['utterances'])==''.join(''.join(u['text'].split()) for u in after['utterances'])
 assert before['full_cast']['roles']==after['full_cast']['roles']
 assert 'document' not in after['policy']  # Generated prose must not become an authored source rule.
 assert not any(u.get('reactions_after') for u in after['utterances'])


@pytest.mark.parametrize('judgment',['no_extra_effect','uncertain'])
def test_no_effect_and_uncertainty_keep_existing_delivery_instead_of_forcing_neutral(judgment):
 doc,config=fixture();ledger=interpret(doc,config,judgment,None)
 before=planner.plan(doc,{'full_cast':config})
 after=planner.plan(doc,{'full_cast':{**config,'analysis':receipt(doc,ledger)}})
 assert [u.get('performance_candidate') for u in after['utterances']]==[u.get('performance_candidate') for u in before['utterances']]
 assert after['full_cast']['scene_direction']['narration_reviews'][0]['state']==judgment


def test_authored_source_direction_retains_precedence_and_off_mode_stays_off():
 doc,config=fixture();ledger=interpret(doc,config)
 request=config['narration_requests'][0]
 policy={'full_cast':{**config,'analysis':receipt(doc,ledger)},'document':{'source_sha256':doc.source_sha256,
  'performance':{'passage_instructions':{'body':{'source':{k:v for k,v in request.items() if k!='block'},
                                               'speaker':'narrator','instruction':'Keep the phrasing gentle.'}}}}}
 result=planner.plan(doc,policy)
 directed=[u['performance_candidate']['instruction'] for u in result['utterances'] if u.get('performance_candidate',{}).get('passage_instruction')]
 assert directed==['Keep the phrasing gentle.']
 off=planner.plan(doc,{**policy,'performance':'off'})
 assert not any(u.get('performance_candidate') for u in off['utterances'])


def test_changed_context_requires_new_interpretation_and_removing_request_removes_generated_cue():
 doc,config=fixture();ledger=interpret(doc,config)
 changed=deepcopy(doc);changed.source_sha256='changed-context';changed.blocks[-1].source='“Welcome,” said Mira.'
 graph=full_cast.Analysis(changed,config)
 assert not cast_scene.narration_complete(graph,ledger)
 after=planner.plan(doc,{'full_cast':{'analysis':receipt(doc,ledger)}})
 assert not any(u.get('performance_candidate',{}).get('passage_instruction') for u in after['utterances'])


@pytest.mark.parametrize('alteration',['hash','reader','overlap','hidden'])
def test_source_hash_reader_overlap_and_hidden_text_are_checked_before_a_model_call(alteration):
 doc,config=fixture();request=config['narration_requests'][0]
 if alteration=='hash':request['sha256']='wrong'
 elif alteration=='reader':
  part=doc.blocks[-1];request.update(block=part.id,start=0,end=6,sha256=digest(part.source[:6].encode()))
 elif alteration=='overlap':config['narration_requests'].append(dict(request))
 else:doc.blocks[0].locator['inline_semantics']=[{'kind':'hidden','source_start':request['start'],'source_end':request['end']}]
 with pytest.raises(Error):list(cast_scene.narration_targets(full_cast.Analysis(doc,config)))


def test_tampered_reply_cannot_be_projected_to_the_book():
 doc,config=fixture();ledger=interpret(doc,config)
 next(iter(ledger['narration'].values()))['reply']['instruction']='Changed after review.'
 with pytest.raises(Error,match='different source or context'):
  planner.plan(doc,{'full_cast':{**config,'analysis':receipt(doc,ledger)}})
