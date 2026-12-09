"""A character's accepted playful disposition reaches the actor's actual menu."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from audiobook import cast_actor,cast_persona
from audiobook.core import key


def character(name='Mira',portrait='Mira maintains a jokey, fun-loving facade.'):
    role={'id':name.casefold(),'label':name}
    claim={'id':'mask-'+role['id'],'role':role['id'],'statement':portrait,'scope':'identity',
           'facet':'public_mask','basis':'narrator_assertion','stance':'asserted'}
    biography={'persona_revision':cast_persona.REVISION,'claims':[claim],
               'sections':[{'topic':'archetype','text':portrait,'claims':[claim['id']]}]}
    return role,biography


def profile(projection):
    fields={field:values[0] for field,values in cast_actor.OPTIONS.items()}
    fields.update(texture='clean and direct',gesture='connected sweep',
                  **cast_actor.editorial_pronunciation(),habits=[])
    return cast_actor.validate(fields,projection)


@pytest.mark.parametrize('trait',['jokey','jocular','fun-loving','fun loving','fun‑loving',
                                 'happy-go-lucky','happy‑go‑lucky','whimsical','silly','impish'])
def test_playful_disposition_opens_a_choice_without_forcing_the_voice(trait):
    role,bio=character(portrait='Mira maintains a '+trait+' facade.')
    projection,_=cast_actor.project(role,bio)
    assert 'playful turns' in cast_actor.phrasing_options(projection)
    assert set(cast_actor.GESTURES)<=set(cast_actor.phrasing_options(projection))
    assert projection['phrasing_revision']==cast_actor.PHRASING_REVISION
    assert profile(projection)['gesture']=='connected sweep'


@pytest.mark.parametrize('portrait',[
    'Mira is not silly.','Mira never behaves whimsically.',
    'Mira used to be jokey but now speaks formally.',
    'Mira avoids a fun-loving manner.','Mira is a formal diplomat.',
])
def test_absent_or_withdrawn_playfulness_does_not_add_a_cache_dependency(portrait):
    role,bio=character(portrait=portrait)
    projection,_=cast_actor.project(role,bio)
    assert 'playful turns' not in cast_actor.phrasing_options(projection)
    assert 'phrasing_revision' not in projection


def test_existing_playful_menu_and_unrelated_projection_keep_their_cache_keys():
    for portrait in ['Mira is playful.','Mira speaks with quiet authority.']:
        role,bio=character(portrait=portrait)
        projection,_=cast_actor.project(role,bio)
        assert 'phrasing_revision' not in projection
        assert cast_actor.phrasing_options(projection)==cast_actor.phrasing_options(projection,expanded=False)


def test_only_phrasing_is_reconsidered_for_a_cached_actor():
    role,bio=character();projection,_=cast_actor.project(role,bio)
    earlier={name:value for name,value in projection.items() if name!='phrasing_revision'}
    original=profile(earlier)
    row={'input_sha256':key(earlier),'design':original,'observation':{'old':'acoustics'},
         'pronunciation':cast_actor.editorial_pronunciation(),'pronunciation_observation':{'old':'pronunciation'}}
    other,other_bio=character('Jon','Jon speaks with quiet authority.')
    other_projection,_=cast_actor.project(other,other_bio)
    stable={'input_sha256':key(other_projection),'design':profile(other_projection)}
    ledger={'revision':cast_actor.REVISION,'contrast_revision':cast_actor.CONTRAST_REVISION,
            'profiles':{role['id']:deepcopy(row),other['id']:deepcopy(stable)}}
    graph=SimpleNamespace(roles={role['id']:role,other['id']:other},source_presentations={},
        source_voice_introductions={},source_pronunciation={},source_registers={},
        discovery={'dialogue_turns':[]},block_order={})
    calls=[]
    class Model:
        def decide(self,messages,schema,limit):
            assert set(schema['properties'])=={'gesture'}
            assert 'playful turns' in schema['properties']['gesture']['enum']
            calls.append(messages)
            return {'gesture':'playful turns'},{'new':'phrasing'}
    cast_actor.complete(lambda:Model(),[(role['id'],bio),(other['id'],other_bio)],graph,ledger,lambda _:None)
    changed=ledger['profiles'][role['id']]
    assert len(calls)==1 and changed['design']=={**original,'gesture':'playful turns'}
    assert changed['observation']==row['observation']
    assert changed['pronunciation']==row['pronunciation']
    assert changed['pronunciation_observation']==row['pronunciation_observation']
    assert ledger['profiles'][other['id']]==stable
    assert cast_actor.phrasing_current(ledger)
    cast_actor.complete(lambda:pytest.fail('A current actor asked again'),
        [(role['id'],bio),(other['id'],other_bio)],graph,ledger,lambda _:None)


def test_series_disposition_changes_its_phrasing_binding_only_when_menu_changes():
    role,bio=character(portrait='Mira speaks with quiet authority.')
    projection,_=cast_actor.project(role,bio)
    row={'input_sha256':key(projection)}
    cards=[{'statement':'Mira presents a happy-go-lucky exterior.'}]
    old=key([row['input_sha256'],cards,'connected sweep'])
    assert cast_actor.series_phrasing_binding(row,projection,cards,'connected sweep')!=old
    assert 'playful turns' in cast_actor.phrasing_options(projection,series=cards)
    cards=[{'statement':'Mira presents a playful exterior.'}]
    assert cast_actor.series_phrasing_binding(row,projection,cards,'connected sweep')==key(
        [row['input_sha256'],cards,'connected sweep'])
