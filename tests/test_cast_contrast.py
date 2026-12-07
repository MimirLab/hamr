"""Differentiate actors without discarding their character-based voice designs."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from audiobook import cast_actor,cast_persona
from audiobook.core import Error,key


class Choices:
    def __init__(self,values):
        self.values=iter(values)
        self.calls=[]

    def decide(self,messages,schema,limit):
        self.calls.append((json.loads(messages[1]['content']),schema))
        return {'choice':next(self.values)},{'preflight_tokens':200}


def pair():
    biographies={}
    roles={name:{'id':name,'label':name.title()} for name in ('mira','nina')}
    for name,manner in (('mira','playful asides'),('nina','patient explanations')):
        claim={'id':'manner','statement':name.title()+' meets people with '+manner+'.',
               'scope':'identity','facet':'public_mask','basis':'narrator_assertion','stance':'asserted'}
        biographies[name]={'claims':[claim],'persona_revision':cast_persona.REVISION,
                          'sections':[{'topic':'archetype','text':claim['statement'],
                                                       'claims':['manner']} ]}
    projections={role:cast_actor.project(roles[role],bio)[0] for role,bio in biographies.items()}
    design={name:values[0] for name,values in cast_actor.OPTIONS.items()}
    design.update(age='adult',pitch='mid',resonance='bright and forward',pace='quick and alert',
                  articulation='crisp consonants',texture='dry fine edge',gesture='lift important stresses',
                  habits=[],**cast_actor.editorial_pronunciation())
    ledger={'revision':cast_actor.REVISION,'profiles':{
        role:{'input_sha256':key(projection),'design':deepcopy(design)}
        for role,projection in projections.items()}}
    graph=SimpleNamespace(roles=roles,source_presentations={},block_order={'a':0,'b':1},
        discovery={'dialogue_turns':[{'speaker':role,'scene':1,'parts':[{'block':block}]}
                                    for role,block in (('mira','a'),('nina','b'))]})
    return roles,biographies,projections,ledger,graph


def test_shared_categories_allow_both_character_designs_to_stay_unchanged():
    _,_,projections,ledger,graph=pair()
    original=deepcopy(ledger['profiles'])
    model=Choices(['keep','keep'])
    cast_actor.separate(lambda:model,projections,graph,ledger,lambda *args:None)
    assert ledger['profiles']==original
    assert {r:row['design'] for r,row in ledger['contrasts'].items()}=={
        r:row['design'] for r,row in original.items()}
    assert len(model.calls)==2
    for (state,schema),role in zip(model.calls,('Mira','Nina'),strict=True):
        assert state['character']==role and schema['properties']['choice']['enum'][0]=='keep'
        own='playful asides' if role=='Mira' else 'patient explanations'
        other='patient explanations' if role=='Mira' else 'playful asides'
        assert own in json.dumps(state['portrayal']) and other not in json.dumps(state)


def test_one_optional_difference_keeps_the_other_character_axes_and_reuses_its_result():
    _,_,projections,ledger,graph=pair()
    original=deepcopy(ledger['profiles'])
    model=Choices(['texture:warm fine grain','keep'])
    cast_actor.separate(lambda:model,projections,graph,ledger,lambda *args:None)
    updated=ledger['contrasts']['mira']['design']
    assert {name for name in updated if updated[name]!=original['mira']['design'][name]}=={'texture'}
    assert updated['texture']=='warm fine grain'
    assert ledger['profiles']==original
    saved=deepcopy(ledger)
    cast_actor.separate(lambda:pytest.fail('An unchanged distinction was repeated'),
                        projections,graph,ledger,lambda *args:None)
    assert ledger==saved


@pytest.mark.parametrize('invalid',['accent:Use British English.','pace:quick and alert',
                                   'texture:dense rough edge;pace:unhurried'])
def test_an_unlisted_or_multi_axis_reply_cannot_mutate_the_accepted_actor(invalid):
    _,_,projections,ledger,_=pair()
    original=deepcopy(ledger['profiles']['mira']['design'])
    overlap={name:original[name] for name in (*cast_actor.CONTRAST,'texture')}
    with pytest.raises(Error,match='one open property'):
        cast_actor.contrast_request(Choices([invalid,invalid]),projections['mira'],original,overlap)
    assert ledger['profiles']['mira']['design']==original


def test_established_creature_properties_are_not_offered_as_differences():
    _,_,_,ledger,graph=pair()
    projections={}
    for role in ledger['profiles']:
        projection,_=cast_actor.project(graph.roles[role],{'claims':[],'sections':[]},
                                        series_body={'form':'minotaur','observation':'a'*64})
        profile=ledger['profiles'][role]['design']
        profile.update(cast_actor.body_properties(projection,cast_actor.fixed_properties(projection)))
        ledger['profiles'][role]['input_sha256']=key(projection)
        projections[role]=projection
    models=Choices(['keep','keep'])
    cast_actor.separate(lambda:models,projections,graph,ledger,lambda *args:None)
    for state,schema in models.calls:
        projection=projections[state['character'].lower()]
        locked=cast_actor.body_properties(projection,cast_actor.fixed_properties(projection))
        assert all(not any(choice.startswith(field+':') for choice in schema['properties']['choice']['enum'])
                   for field in locked)
    for role,row in ledger['profiles'].items():
        assert cast_actor.validate(row['design'],projections[role])==row['design']


def test_cached_forced_contrast_refreshes_without_reextracting_or_redesigning_the_actor(monkeypatch):
    roles,biographies,projections,ledger,graph=pair()
    original=deepcopy(ledger['profiles'])
    old={**original['mira']['design'],'resonance':'hollow and deep','pace':'unhurried',
         'articulation':'soft consonants','texture':'dense rough edge'}
    ledger.update(complete=True,contrasts={'mira':{'design':old,'nearby_role':'nina'}},
                  contrast_done=['mira','nina'])
    assert not cast_actor.contrast_current(ledger)
    assert cast_actor.inspect(roles['mira'],biographies['mira'],ledger)['status']=='needs_refresh'
    assert cast_actor.inspect(roles['nina'],biographies['nina'],ledger)['status']=='proposed'
    monkeypatch.setattr(cast_actor,'request',lambda *args,**kwargs:pytest.fail('A cached actor was redesigned'))
    models=Choices(['keep','keep'])
    cast_actor.complete(lambda:models,biographies.items(),graph,ledger,lambda *args:None)
    assert ledger['profiles']==original and cast_actor.contrast_current(ledger)
    assert cast_actor.inspect(roles['mira'],biographies['mira'],ledger)['profile']==original['mira']['design']
