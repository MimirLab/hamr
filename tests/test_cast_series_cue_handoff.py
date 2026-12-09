"""Selected series characterization must survive a weak or absent biography rewrite."""
from copy import deepcopy
import json

from audiobook import cast_actor
from audiobook.core import key


def inputs(statement='Mira has a happy-go-lucky exterior.'):
    role={'id':'mira','label':'Mira'}
    observation={'link':'a'*64,'observation':'b'*64,'facet':'public_mask',
                 'scope':'identity','statement':statement}
    biography={'claims':[],'sections':[],'reviewed_series_portrayal':[observation]}
    return role,biography


def test_reviewed_character_cue_reaches_actor_when_biography_abstains():
    role,biography=inputs()
    projection,_=cast_actor.project(role,biography,casting_inference=True)
    assert projection['portrayal']==[]
    assert projection['reviewed_series_portrayal']==biography['reviewed_series_portrayal']

    class Actor:
        def decide(self,messages,schema,tokens):
            state=json.loads(messages[1]['content'])
            assert state['reviewed_series_portrayal']==[{
                'facet':'public_mask','scope':'identity','statement':biography['reviewed_series_portrayal'][0]['statement']}]
            assert 'playful turns' in schema['properties']['gesture']['enum']
            return {name:values[0] for name,values in cast_actor.OPTIONS.items()} | {
                'placement':'feminine','texture':'springy and light','gesture':'playful turns'},{}

    profile,_=cast_actor.request(Actor(),projection,
        accent={'accent':'Speak English with a clearly audible General American accent.',
                'accent_authority':'casting_inference','accent_claims':[]},
        presentation={'placement':'feminine'})
    assert profile['gesture']=='playful turns'
    assert 'Lift lightly into an aside' in cast_actor.compile_direction(profile)


def test_revised_series_description_invalidates_only_its_automatic_casting_input():
    role,biography=inputs()
    before,_=cast_actor.project(role,biography,casting_inference=True)
    revised=deepcopy(biography)
    revised['reviewed_series_portrayal'][0]['statement']='Mira is no longer playful; she speaks formally.'
    after,_=cast_actor.project(role,revised,casting_inference=True)
    assert key(before)!=key(after)
    assert before['reviewed_series_portrayal'][0]['statement']=='Mira has a happy-go-lucky exterior.'
    assert 'playful turns' not in cast_actor.phrasing_options(after)
    other,_=cast_actor.project({'id':'jon','label':'Jon'},{'claims':[],'sections':[]},casting_inference=True)
    assert 'reviewed_series_portrayal' not in other


def test_saved_legacy_casting_projection_does_not_gain_new_series_inputs():
    role,biography=inputs()
    before,_=cast_actor.project(role,biography)
    after,_=cast_actor.project(role,{'claims':[],'sections':[]})
    assert before==after


def test_withdrawn_series_playfulness_does_not_enable_the_playful_route():
    role,biography=inputs('Mira is no longer whimsical; she speaks formally now.')
    projection,_=cast_actor.project(role,biography,casting_inference=True)
    assert 'playful turns' not in cast_actor.phrasing_options(projection)


def test_followup_phrasing_stages_keep_reviewed_personality_available():
    role,biography=inputs()
    projection,_=cast_actor.project(role,biography,casting_inference=True)
    cards=biography['reviewed_series_portrayal']

    class Phrasing:
        calls=[]

        def decide(self,messages,schema,tokens):
            state=json.loads(messages[1]['content'])
            self.calls.append(state)
            assert any(cards[0]['statement']==item['statement'] for value in state.values()
                       if isinstance(value,list) for item in value if 'statement' in item)
            assert 'playful turns' in schema['properties']['gesture']['enum']
            return {'gesture':'playful turns'},{}

    model=Phrasing()
    assert cast_actor.portrayal_gesture(model,projection,cards)[0]=='playful turns'
    assert cast_actor.series_gesture(model,projection,cards,'compact turns')[0]=='playful turns'
    assert len(model.calls)==2
