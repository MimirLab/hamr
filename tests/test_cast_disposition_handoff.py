"""A neutral rewrite must not hide the original disposition from the last voice decisions."""
from copy import deepcopy
import json

import pytest

from audiobook import cast_actor
from audiobook.core import key


def inputs(*,sections=True):
    fact={'id':'trait','facet':'disposition','scope':'recurring_habit','basis':'narrator_assertion',
          'stance':'asserted','statement':'Mira is fun-loving and plays pranks.'}
    biography={'claims':[fact],'persona_revision':30,'sections':[
        {'topic':'archetype','text':'Mira plans routine tasks carefully.','claims':['trait']},
        {'topic':'disposition','text':'Mira is a fun-loving prankster.','claims':['trait']}]
        if sections else []}
    projection,_=cast_actor.project({'id':'mira','label':'Mira'},biography,casting_inference=True)
    return biography,projection


class Choice:
    def __init__(self,*,legacy=False):self.legacy=legacy;self.calls=[]

    def decide(self,messages,schema,tokens):
        state=json.loads(messages[1]['content']);self.calls.append(state)
        if self.legacy:
            assert 'direct_dispositions' not in state
            assert all(p['topic']!='disposition' for p in state.get('portrayal',[]))
            return {'gesture':'compact turns'},{}
        assert state['direct_dispositions'][0]['statement']=='Mira is fun-loving and plays pranks.'
        assert 'playful turns' in state['available_gestures']
        return {'gesture':'playful turns'},{}


def test_local_and_series_phrasing_receive_the_original_durable_quality():
    _,projection=inputs()
    local=Choice();series=Choice()
    assert cast_actor.portrayal_gesture(local,projection)[0]=='playful turns'
    assert any(p['topic']=='disposition' for p in local.calls[0]['portrayal'])
    assert cast_actor.series_gesture(series,projection,[],'compact turns')[0]=='playful turns'
    assert len(local.calls)==len(series.calls)==1


def test_a_disposition_paragraph_can_reach_the_completion_stage_without_an_archetype():
    biography,projection=inputs()
    biography['sections']=biography['sections'][1:]
    projection,_=cast_actor.project({'id':'mira','label':'Mira'},biography,casting_inference=True)
    design={field:values[0] for field,values in cast_actor.OPTIONS.items()}|{
        'texture':'clean and direct','gesture':'compact turns','habits':[],
        'accent':'Speak English with a clearly audible American accent.',
        'accent_authority':'casting_inference','accent_claims':[]}
    row={'input_sha256':key(projection),'design':design};model=Choice()
    cast_actor.complete_portrayal_gesture(lambda:model,projection,biography,row,[])
    assert row['design']['gesture']=='playful turns'
    assert len(model.calls)==1


def test_saved_earlier_projection_keeps_its_original_phrasing_request():
    _,projection=inputs()
    legacy=deepcopy(projection);legacy['casting_portrayal_revision']=1
    model=Choice(legacy=True)
    assert cast_actor.portrayal_gesture(model,legacy)[0]=='compact turns'
    assert 'direct_dispositions' not in model.calls[0]


@pytest.mark.parametrize('scope,stance',[
    ('event','asserted'),('temporary_state','asserted'),('recurring_habit','hypothetical'),
    ('identity','denied')])
def test_temporary_or_unasserted_qualities_do_not_become_direct_disposition_inputs(scope,stance):
    biography,_=inputs()
    biography['claims'][0].update(scope=scope,stance=stance)
    biography['sections']=[]
    projection,_=cast_actor.project({'id':'mira','label':'Mira'},biography,casting_inference=True)
    assert not cast_actor.direct_dispositions(projection)
