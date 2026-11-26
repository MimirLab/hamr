import json
from types import SimpleNamespace

import pytest

from audiobook import cast_actor
from audiobook.core import key


def character():
    role = {'id':'bea','label':'Bea'}
    biography = {'claims':[{
        'id':'origin','statement':'Bea spoke Polish at home before learning English.',
        'scope':'identity','facet':'social_formation','basis':'narrator_assertion','stance':'asserted',
    }],'sections':[]}
    return role,biography


def acoustic_reply():
    return {field:values[0] for field,values in cast_actor.OPTIONS.items()} | {
        'character_sound':'Keep a settled vocal tone.',
        'signature':'Release the final consonant gently.',
    }


class Model:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.calls = []

    def decide(self,messages,schema,limit):
        self.calls.append(json.loads(messages[1]['content']))
        reply = next(self.replies)
        assert reply.keys()==schema['properties'].keys()
        return reply,{'preflight_tokens':100}


def test_durable_pronunciation_survives_recovery_and_cannot_change_in_acoustic_pass():
    role,biography = character()
    analysis = SimpleNamespace(roles={'bea':role},discovery={'dialogue_turns':[]})
    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    model = Model([
        {'source':'f1','accent':'Light Polish influence in English'},
        {'authority':'speech_history'},
        acoustic_reply(),
    ])
    def interrupt(point):
        if point=='after_cast_actor_pronunciation':
            raise InterruptedError

    with pytest.raises(InterruptedError):
        cast_actor.complete(lambda:model,[('bea',biography)],analysis,ledger,interrupt)
    assert len(model.calls)==2
    cast_actor.complete(lambda:model,[('bea',biography)],analysis,ledger,lambda point:None)
    assert len(model.calls)==3 and model.calls[-1]['pronunciation_fixed']
    assert 'Light Polish influence in English' not in json.dumps(model.calls[-1])
    proposal = cast_actor.inspect(role,biography,ledger)
    assert proposal['profile']['accent_claims']==['origin']
    assert proposal['profile']['accent_authority']=='speech_history'
    assert 'Light Polish influence in English.' in proposal['reference_direction']


def test_pronunciation_keeps_literal_edition_override_and_rejects_an_invented_blend():
    role,biography = character()
    role['brief'] = 'Use London English with clear articulation.'
    projection,_ = cast_actor.project(role,biography)
    output,history = cast_actor.pronunciation(Model([
        {'source':'edition','accent':'London English with a Polish trace'},
        {'source':'edition','accent':'London English'},
        {'authority':'edition_direction'},
    ]),projection)
    assert 'review' not in history[0]
    assert output=={'accent':'London English','accent_claims':[],'accent_authority':'edition_direction'}


def test_pronunciation_declines_adult_language_as_an_accent_and_clears_generic_citation():
    role,biography = character()
    biography['claims'][0]['statement'] = 'Bea studied Polish in adulthood for a trip.'
    projection,_ = cast_actor.project(role,biography)
    output,history = cast_actor.pronunciation(Model([
        {'source':'f1','accent':'Polish accented English'},
        {'authority':'unsupported'},
        {'source':'f1','accent':'General'},
    ]),projection)
    assert history[0]['review']['authority']=='unsupported'
    assert output==cast_actor.editorial_pronunciation()


def test_previous_actor_ledger_keeps_binding():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography,revision=1)
    ledger = {'revision':1,'profiles':{'bea':{
        'input_sha256':key(projection),'design':acoustic_reply() | cast_actor.editorial_pronunciation(),
    }}}
    assert cast_actor.inspect(role,biography,ledger)['status']=='proposed'


@pytest.mark.parametrize('cue,authority,brief,expected',[
    ('London','edition_direction','Use a natural London English accent.','London English'),
    ('Polish','speech_history','','Speak English with Polish influence.'),
    ('Northern Irish','cultural_default','','Use Northern Irish pronunciation in English.'),
    ('Glasgow','explicit_voice','','Use Glasgow pronunciation in English.'),
    ('Fluent English with a light Polish influence','speech_history','','Fluent English with a light Polish influence'),
])
def test_short_pronunciation_retains_its_source_and_reaches_breeze(cue,authority,brief,expected):
    role,biography = character()
    role['brief'] = brief
    projection,_ = cast_actor.project(role,biography)
    selected = 'edition' if brief else 'f1'
    profile,_ = cast_actor.request(Model([
        {'source':selected,'accent':cue},{'authority':authority},acoustic_reply(),
    ]),projection)
    assert profile['accent']==expected
    assert profile['accent_authority']==authority
    assert profile['accent_claims']==([] if brief else ['origin'])
    assert expected.rstrip('.') in cast_actor.compile_direction(profile)


def test_a_stated_accent_keeps_its_authority_in_a_claim_about_upbringing():
    role,biography = character()
    biography['claims'][0]['statement'] = 'Bea grew up in Glasgow and speaks with a Glasgow accent.'
    projection,_ = cast_actor.project(role,biography)
    output,_ = cast_actor.pronunciation(Model([
        {'source':'f1','accent':'Glasgow English'},
        {'authority':'speech_history'},
    ]),projection)
    assert output['accent_authority']=='explicit_voice'
    assert output['accent_claims']==['origin']


def test_acoustic_writer_retries_if_it_repeats_the_accent():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography)
    accent = {'accent':'Polish-influenced English','accent_authority':'speech_history',
              'accent_claims':['origin']}
    model = Model([acoustic_reply() | {'character_sound':'Use a gentle Polish lilt.'},acoustic_reply()])
    profile,_ = cast_actor.request(model,projection,accent=accent)
    assert len(model.calls)==2
    assert profile['accent']==accent['accent']
    assert 'Polish' not in profile['character_sound']


def test_repeated_accent_echo_replaces_only_the_contradictory_field():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography)
    accent = {'accent':'Polish-influenced English','accent_authority':'speech_history',
              'accent_claims':['origin']}
    raw = acoustic_reply() | {'character_sound':'Use a gentle Polish lilt.'}
    profile,observation = cast_actor.request(Model([raw,raw]),projection,accent=accent)
    assert profile['accent']==accent['accent'] and profile['signature']==raw['signature']
    assert observation['acoustic_fallback_fields']==['character_sound']
