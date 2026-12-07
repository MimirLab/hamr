"""Ordinary personality needs a durable route distinct from masks, roles and scene emotion."""
from types import SimpleNamespace

import pytest

from audiobook import cast_actor,cast_claims,cast_evidence,cast_persona,cast_scene


def trait(scope='recurring_habit',*,facet='disposition'):
    words='Mira is fun-loving and plays pranks.'
    return {'id':'temperament','role':'mira','facet':facet,'scope':scope,
            'basis':'narrator_assertion','stance':'asserted',
            'statement':words,
            'support':['intro'],'witnesses':[{'evidence':'intro','block':'intro','start':0,'end':len(words)}]}


def evidence():
    return {'intro':{'id':'intro','chapter':'one','scene':1,'source':{'text':'Mira is fun-loving and plays pranks.'}}}


def test_current_personality_topics_offer_disposition_without_reinterpreting_old_packets():
    for group in ('disposition','characterization'):
        assert 'disposition' not in cast_evidence.dossier_questions(53)[group][0]
        assert 'disposition' in cast_evidence.dossier_questions(54)[group][0]


@pytest.mark.parametrize('scope',['identity','recurring_habit'])
def test_one_direct_narrated_disposition_can_support_a_portrait(scope):
    card=trait(scope)
    assert cast_persona.relevant_topic('archetype',[card],evidence())
    assert cast_persona.relevant_topic('disposition',[card],evidence())


@pytest.mark.parametrize('scope',['event','temporary_state','narrative_phase','unclear'])
def test_an_episode_does_not_become_an_ordinary_disposition(scope):
    card=trait(scope)
    assert not cast_persona.relevant_topic('archetype',[card],evidence())
    assert not cast_persona.relevant_topic('disposition',[card],evidence())


def test_explicit_personality_is_not_crowded_out_by_routine_claims():
    cards={str(i):{**trait(),'id':str(i),'facet':'wants_and_costs',
                  'statement':f'Mira decided to open door {i}.'} for i in range(20)}
    cards['temperament']=trait()
    selected=cast_persona.archetype_claims(cards,evidence())
    assert next(iter(selected))=='temperament'


def test_an_unclear_disposition_cannot_ride_along_with_a_supported_archetype():
    cards={'temperament':trait(),'unclear':{**trait('unclear'),'id':'unclear',
                                          'statement':'Mira is stubborn.'}}
    assert list(cast_persona.archetype_claims(cards,evidence()))==['temperament']
    assert 'unclear' in cast_persona.archetype_claims(cards,evidence(),disposition_scope=False)


def test_direct_trait_survives_an_abstaining_biography_writer_and_does_not_act_every_scene():
    biography={'claims':[trait()],'sections':[]}
    projection,_=cast_actor.project({'id':'mira','label':'Mira'},biography,casting_inference=True)
    assert projection['durable_facts']['temperament']['facet']=='disposition'
    assert 'playful turns' in cast_actor.phrasing_options(projection)
    assert not list(cast_scene.inputs(SimpleNamespace(),biography,{}))


def test_narrated_trait_extraction_is_a_bounded_proposal_not_a_relationship_or_change():
    words='Mira, a cheerful prankster, entered.'
    source={'id':'intro','source':{'block':'intro','start':0,'end':len(words),'text':words},
            'chapter':'one','scene':1,'mentions':[{'role':'mira','start':0,'end':4}],'speech':[]}
    packet={'role':'mira','labels':{'mira':'Mira','jon':'Jon'},'facets':['disposition','narrative_change'],
            'question':'Describe the narrator’s standing qualities.','narrated_disposition':True}

    class Extractor:
        def decide(self,messages,schema,tokens):
            fields=schema['properties']['claims']['items']['properties']
            assert fields['facet']['enum']==['disposition']
            assert fields['related']['enum']==['none']
            return {'claims':[{'facet':'disposition','basis':'narrator_assertion','stance':'asserted',
                              'scope':'recurring_habit','statement':'Mira is a cheerful prankster.',
                              'support':['e1'],'related':'none'}]},{}

    claims,_=cast_claims.extract(Extractor(),packet,[source])
    assert claims[0]['related_role'] is None
    assert claims[0]['scope']=='recurring_habit'


def test_independent_scope_review_can_downgrade_a_proposed_standing_trait():
    card=trait()
    source={'intro':{'source':{'text':card['statement']},'speech':[]}}
    proof=[{'evidence':'intro','start':0,'end':len(card['statement'])}]

    class Scope:
        def decide(self,*_):return {'answer':'incident'},{}

    audit=cast_claims.review_portrayal_scope(lambda:Scope(),card,proof,source)
    assert cast_claims.PORTRAYAL_SCOPE_ANSWERS[audit['answer']]=='event'
