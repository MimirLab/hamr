import json

import pytest

from audiobook.cast_pronunciation_inference import infer, studio_direction, STUDIO_DIRECTION, REVISION
from audiobook.core import Error


class Model:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.requests = []

    def decide(self, messages, schema, tokens):
        self.requests.append((messages, schema, tokens))
        return next(self.answers), {'fixture': True}


@pytest.mark.parametrize('name,culture',[
    ('Shen', 'Mandarin Chinese'), ('Hashimoto', 'Japanese'), ('Irina Volkova', 'Russian'),
    ('Amara Okafor', 'Nigerian'), ('Clara Müller', 'German'), ('Rafael Oliveira', 'Brazilian Portuguese'),
])
def test_a_name_alone_is_sent_for_cultural_casting_inference(name, culture):
    model = Model([{'culture': culture, 'basis': 'name', 'cue': name}])
    result, history = infer(model, {'character': name})
    assert culture in result['accent'] and 'English' in result['accent']
    assert result['accent_authority'] == 'casting_inference' and result['accent_claims'] == []
    payload = json.loads(model.requests[0][0][1]['content'])
    assert payload['names'] == [name] and payload['history'] == {}
    assert history[0]['casting_inference']['basis'] == 'name'
    assert 'name ALONE is sufficient' in model.requests[0][0][0]['content']


def test_history_and_all_aliases_reach_the_casting_model():
    model = Model([{'culture': 'Boston', 'basis': 'history', 'cue': 'Raised in Boston'}])
    result, _ = infer(model, {'character': 'Hashimoto', 'casting_names': ['Hashimoto', 'Akira Hashimoto'],
        'durable_facts': {'childhood': {'statement': 'Raised in Boston speaking the local English.'}}})
    payload = json.loads(model.requests[0][0][1]['content'])
    assert payload['history']['childhood']['statement'].startswith('Raised in Boston')
    assert payload['names'] == ['Hashimoto', 'Akira Hashimoto']
    assert 'Boston' in result['accent']


def test_uncertain_model_reply_is_retried_instead_of_becoming_generic_english():
    model = Model([{'culture': 'unknown', 'basis': 'name', 'cue': 'Surname only'},
                   {'culture': 'Japanese', 'basis': 'name', 'cue': 'Hashimoto'}])
    result, history = infer(model, {'character': 'Hashimoto'})
    assert 'Japanese' in result['accent'] and len(history) == 2


def test_overlong_cultural_explanation_is_retried_with_the_actual_output_bound():
    model=Model([{'culture':'Japanese','basis':'name','cue':'history '*40},
                 {'culture':'Japanese','basis':'name','cue':'Hashimoto surname'}])
    result,history=infer(model,{'character':'Hashimoto'})
    assert 'Japanese' in result['accent'] and len(history)==2
    first,second=model.requests
    assert first[1]['properties']['cue']['maxLength']==240
    assert 'at most twelve words' in first[0][0]['content']
    assert '240 characters' in json.loads(second[0][1]['content'])['retry']


def test_bad_replies_leave_preparation_pending_without_a_default_british_voice():
    model = Model([{'culture': 'unknown', 'basis': 'name', 'cue': 'Unknown'}] * 2)
    with pytest.raises(Error, match='usable cultural casting inference'):
        infer(model, {'character': 'Shen'})
    with pytest.raises(Error, match='local casting inference'):
        infer(None, {'character': 'Shen'})


def test_contemporary_direction_preserves_the_accent_and_creature_traits():
    character = 'Use Japanese pronunciation when speaking English. Give the vowels cavernous resonance.'
    direction = studio_direction(character)
    assert character in direction and direction.startswith(STUDIO_DIRECTION)
    assert studio_direction(direction) == direction


def graph_for_name(name='Hashimoto', *, selected=False):
    from types import SimpleNamespace

    role = {'id':'person','label':name,'aliases':['Akira Hashimoto']}
    if selected:
        role['voice'] = 'series:chosen'
    return SimpleNamespace(roles={'person':role},source_presentations={},source_registers={},
        source_voice_fit=27,discovery={'identity_revision':435,'dialogue_turns':[],'quotation_fragments':[
            {'speaker':'person','kind':'dialogue','parts':[{'block':'line','start':0,'end':5}]}]})


def actor_reply():
    from audiobook import cast_actor

    return {field:values[0] for field,values in cast_actor.OPTIONS.items()} | {
        'texture':'clean and direct','gesture':'compact turns'}


def test_native_actor_completion_does_not_skip_a_speaking_name_without_biography_claims():
    from audiobook import cast_actor
    from audiobook.core import key

    graph = graph_for_name()
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    model = Model([{'culture':'Japanese','basis':'name','cue':'Hashimoto surname'},
                   {'placement':'masculine','cue':'Hashimoto'},actor_reply() | {'placement':'masculine'}])
    stages = []
    cast_actor.complete(lambda:model,[],graph,ledger,stages.append)
    row = ledger['profiles']['person']
    projection,_ = cast_actor.project(graph.roles['person'],{'claims':[],'sections':[]},
                                      source_age=True,source_voice_fit=27,casting_inference=True)
    assert row['input_sha256']==key(projection)
    assert row['design']['accent_authority']=='casting_inference'
    proposal = cast_actor.inspect(graph.roles['person'],{'claims':[],'sections':[]},ledger,
                                  source_age=True,source_voice_fit=27,casting_inference=True)
    assert proposal['status']=='proposed' and proposal['casting_inference_revision']==REVISION
    assert 'clearly audible Japanese accent' in proposal['reference_direction']
    assert STUDIO_DIRECTION in proposal['reference_direction']
    assert stages==['after_cast_actor_pronunciation','after_cast_actor_presentation','after_cast_actor']
    cast_actor.complete(lambda:pytest.fail('A current actor should reuse its native receipt'),
                        [],graph,ledger,stages.append)


def test_failed_inference_cannot_become_an_editorial_original_voice():
    from audiobook import cast_actor

    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    model = Model([{'culture':'unknown','basis':'name','cue':'Unknown'}]*2)
    cast_actor.complete(lambda:model,[],graph_for_name(),ledger,lambda _:None)
    row = ledger['profiles']['person']
    assert row['error']=='local_text_reply'
    assert 'pronunciation' not in row and 'design' not in row


def test_chosen_voice_is_preserved_and_does_not_request_an_automatic_actor():
    from audiobook import cast_actor

    graph = graph_for_name(selected=True)
    prior = {'design':{'recorded':'original chosen actor'}}
    ledger = {'revision':cast_actor.REVISION,'profiles':{'person':prior.copy()}}
    cast_actor.complete(lambda:pytest.fail('An explicit choice must not be recast'),
                        [('person',{'claims':[],'sections':[]})],graph,ledger,lambda _:None)
    assert ledger['profiles']['person']==prior and graph.roles['person']['voice']=='series:chosen'


def test_new_plan_holds_unprepared_generic_actors_and_preserves_previous_source_details():
    from audiobook.core import Block, Document
    from audiobook.planner import plan
    from audiobook import cast_reference

    doc = Document('Arrival','text','name-only-casting',[
        Block('line','“Welcome,” said Hashimoto. “The storm is coming.”',{})])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-552')
    after = plan(doc,{'full_cast':True})
    role, = [r for r in after['full_cast']['roles'] if r['label']=='Hashimoto']
    original = before['full_cast']['dossiers'][role['id']]['actor_proposal']
    current = after['full_cast']['dossiers'][role['id']]['actor_proposal']
    assert current['status']=='needs_refresh' and current['reason']=='casting_inference_pending'
    assert current['profile']==original['profile']
    assert cast_reference.proposed({'plan':after},role['id']) is None
    assert [u['text'] for u in before['utterances']]==[u['text'] for u in after['utterances']]
    assert before['full_cast']['quotation_fragments']==after['full_cast']['quotation_fragments']
    job = {'plan':after,'voice':{'reference_sha256':'narrator'},'cast_voices':{}}
    assert cast_reference.stale_roles(job)==[role['id']]
    with pytest.raises(Error,match='need to be refreshed'):
        cast_reference.require_current_actors(job)


def test_culture_inference_cannot_be_smuggled_into_a_historical_profile():
    from audiobook import cast_actor

    role = {'id':'person','label':'Hashimoto'}
    biography = {'claims':[],'sections':[]}
    old,_ = cast_actor.project(role,biography)
    accent = {'accent':'Use Japanese pronunciation when speaking English.',
              'accent_authority':'casting_inference','accent_claims':[]}
    with pytest.raises(Error,match='ground its accent'):
        cast_actor.validate({**actor_reply(),**accent,'habits':[]},old)
    assert cast_actor.pronunciation(None,old)==(cast_actor.editorial_pronunciation(),None)


def test_voice_only_repair_can_use_new_casting_without_upgrading_source_ownership():
    from audiobook import cast_actor

    graph = graph_for_name()
    graph.discovery['identity_revision'] = 434
    ledger = {'revision':cast_actor.REVISION,'profiles':{},'casting_inference_revision':1}
    model = Model([{'culture':'Japanese','basis':'name','cue':'Hashimoto'},
                   {'placement':'masculine','cue':'Hashimoto'},actor_reply() | {'placement':'masculine'}])
    cast_actor.complete(lambda:model,[],graph,ledger,lambda _:None)
    graph.config = {'analysis':{'actors':ledger}}
    assert cast_actor.casting_inference_enabled(graph)
    assert ledger['profiles']['person']['design']['accent_authority']=='casting_inference'
    assert graph.discovery['identity_revision']==434


def test_missing_casting_setup_returns_a_recoverable_error_instead_of_a_key_error(tmp_path):
    from audiobook.cast_dossier_repair import refresh

    with pytest.raises(Error) as caught:
        refresh(None,None,{},'faithful-553',tmp_path/'unused.json',actor_roles=['person'])
    assert caught.value.code=='cast_analysis_setup'
    assert '--cast-analysis enhanced' in caught.value.action
    assert not (tmp_path/'unused.json').exists()


def test_a_fierce_feminine_portrait_is_resolved_before_the_acoustic_picker():
    from audiobook import cast_actor

    graph = graph_for_name('Irina Volkova')
    graph.roles['person']['aliases'] = ['Irina']
    biography = {'claims':[{'id':'mask','statement':'Irina Volkova bottles up stress.',
        'scope':'habitual','facet':'public_mask','basis':'narrator_assertion','stance':'asserted'}],
        'sections':[{'topic':'archetype','text':'Her public mask drives her to snarl and rush forward.',
                     'claims':['mask']}],'persona_revision':12}
    replies = [
        {'culture':'Russian','basis':'name','cue':'Irina Volkova'},
        {'placement':'feminine','cue':'Her public mask describes the character herself.'},
        actor_reply(),
        {'gesture':'compact turns'},
    ]
    class Checked(Model):
        def decide(self,messages,schema,tokens):
            if 'texture' in schema['properties']:
                assert schema['properties']['placement']['enum']==['feminine']
            return super().decide(messages,schema,tokens)
    model = Checked(replies)
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[('person',biography)],graph,ledger,lambda _:None)
    assert ledger['profiles']['person']['design']['placement']=='feminine'
    assert ledger['profiles']['person']['presentation_observation'][-1]['casting_presentation']['cue'].startswith('Her')


def test_explicit_vocal_placement_overrides_a_name_without_guessing_again():
    from audiobook import cast_actor

    graph = graph_for_name('Irina Volkova')
    graph.roles['person']['brief'] = 'Use an adult masculine speaking voice.'
    model = Model([{'culture':'Russian','basis':'name','cue':'Irina Volkova'},
                   actor_reply() | {'placement':'masculine','age':'adult'}])
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    cast_actor.complete(lambda:model,[],graph,ledger,lambda _:None)
    assert len(model.requests)==2
    assert ledger['profiles']['person']['design']['placement']=='masculine'
    assert ledger['profiles']['person']['presentation_observation']=={'method':'established_voice'}


@pytest.mark.parametrize('body',['minotaur','serpentine','siren'])
def test_compiled_body_and_region_keep_clean_studio_direction(body):
    from audiobook import cast_actor

    profile = {**actor_reply(),'age':'adult','placement':'feminine',
        'accent':'Use Mandarin Chinese pronunciation when speaking English.',
        'accent_authority':'casting_inference','accent_claims':[],'habits':[]}
    neutral = cast_actor.compile_direction(profile)
    result = cast_actor.reference_direction(profile,body,neutral,creature_frames=True,contemporary=True)
    assert 'Mandarin Chinese pronunciation' in result['reference_direction']
    assert STUDIO_DIRECTION in result['reference_direction']
