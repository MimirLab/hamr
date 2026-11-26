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


def acoustic_reply(revision=cast_actor.REVISION):
    fields = {field:values[0] for field,values in cast_actor.OPTIONS.items()}
    if revision>=4:
        return fields | {'texture':'clean and direct','gesture':'connected sweep'}
    return fields | {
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
        'input_sha256':key(projection),'design':acoustic_reply(1) | cast_actor.editorial_pronunciation(),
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
    projection,_ = cast_actor.project(role,biography,revision=3)
    accent = {'accent':'Polish-influenced English','accent_authority':'speech_history',
              'accent_claims':['origin']}
    model = Model([acoustic_reply(3) | {'character_sound':'Use a gentle Polish lilt.'},acoustic_reply(3)])
    profile,_ = cast_actor.request(model,projection,accent=accent)
    assert len(model.calls)==2
    assert profile['accent']==accent['accent']
    assert 'Polish' not in profile['character_sound']


def test_repeated_accent_echo_replaces_only_the_contradictory_field():
    role,biography = character()
    projection,_ = cast_actor.project(role,biography,revision=3)
    accent = {'accent':'Polish-influenced English','accent_authority':'speech_history',
              'accent_claims':['origin']}
    raw = acoustic_reply(3) | {'character_sound':'Use a gentle Polish lilt.'}
    profile,observation = cast_actor.request(Model([raw,raw]),projection,accent=accent)
    assert profile['accent']==accent['accent'] and profile['signature']==raw['signature']
    assert observation['acoustic_fallback_fields']==['character_sound']


def test_verified_range_reaches_actor_while_scene_events_cannot_enter_the_reference():
    role,biography = character()
    observation = {'facet':'speech_behavior','basis':'narrator_assertion','stance':'asserted',
                   'scope':'event','observed_at':[]}
    biography['claims'].extend([
        {**observation,'id':'excited','statement':'Her voice rose brightly when she greeted the visitors.'},
        {**observation,'id':'gasp','statement':'She gasped after hearing the news.'},
        {**observation,'id':'durable','scope':'recurring_habit','statement':'Bea usually speaks with a lisp.'},
        {**observation,'id':'quoted','basis':'inference','statement':'Another character says she never speaks above a whisper.'},
    ])
    projection,scene = cast_actor.project(role,biography)
    positive = acoustic_reply() | {'pitch':'high','texture':'bright ringing edge','gesture':'lift important stresses'}
    model = Model([positive | {'gesture':'A sudden breathy gasp at the end of every sentence.'},positive])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    assert len(model.calls)==2
    assert [row['claim'] for row in model.calls[-1]['observed_vocal_range']]==['excited','gasp']
    assert {row['claim'] for row in scene}=={'excited','gasp','quoted'}
    style = cast_actor.compile_direction(profile)
    assert 'high pitch' in style and 'Let selected stressed words lift' in style
    assert 'lisp' in style and 'gasp' not in style and 'whisper' not in style
    assert cast_actor.documented_habits({**projection,'edition_direction':'Use no lisp for this edition.'})==[]


def test_explicit_age_high_pitch_and_rough_voice_remain_independent():
    role = {'id':'command','label':'Orc commander'}
    base = {'scope':'identity','facet':'embodiment','basis':'narrator_assertion','stance':'asserted'}
    biography = {'sections':[],'claims':[
        {**base,'id':'embodiment','statement':'The orc commander is an older man with a high voice and heavy, rough resonance.'},
        {**base,'id':'neighbor','statement':'His father has a low voice.'},
        {**base,'id':'disguise','scope':'temporary_state','observed_at':[],
         'statement':'The orc commander speaks in a low voice while disguised.'},
    ]}
    projection,_ = cast_actor.project(role,biography)
    expected = {'age':'older','pitch':'high','texture':'dense rough edge'}
    assert {field:item['value'] for field,item in cast_actor.fixed_properties(projection).items()}==expected
    valid = acoustic_reply() | expected
    model = Model([valid | {'age':'adult'},valid])
    profile,_ = cast_actor.request(model,projection,accent=cast_actor.editorial_pronunciation())
    assert len(model.calls)==2 and model.calls[-1]['explicit_voice_properties']==expected
    assert 'Older' in cast_actor.compile_direction(profile)
    assert 'controlled rough edge' in cast_actor.compile_direction(profile)
    tailored,_ = cast_actor.project({**role,'brief':'Use a low voice for this edition.'},biography)
    assert cast_actor.fixed_properties(tailored)=={'pitch':{'value':'low','sources':['edition']}}


def test_casting_biography_keeps_exact_verified_cards_and_reviews_new_interpretation():
    from audiobook import cast_persona

    role,biography = character()
    description = biography['claims'][0]
    noted = {**description,'id':'rumor','stance':'claimed','basis':'third_party_report',
             'statement':'Everyone feared Bea.'}
    claims = {row['id']:row for row in (description,noted)}
    as_written = {'topic':'identity_and_formation','text':description['statement'],'claims':['origin']}
    rumor = {'topic':'relationships','text':noted['statement'],'claims':['rumor']}
    extrapolated = {**as_written,'text':'Bea has a strong Polish accent and cannot speak English fluently.'}
    model = Model([{'s2':'unsettled','s3':'unsettled'}])
    sections = [as_written,rumor,extrapolated]
    verdicts,observation = cast_persona.verify(lambda:model,sections,claims)
    assert verdicts==['supported','unsettled','unsettled']
    assert observation['exact_claim_restatements']==[0]
    assert set(model.calls[0]['state'])=={'s2','s3'}
    biography['sections'] = [section for section,verdict in zip(sections,verdicts,strict=True)
                             if verdict=='supported']
    projection,_ = cast_actor.project(role,biography)
    assert projection['identity']==[description['statement']]
    assert not projection['portrayal']


def test_biography_selects_verified_card_text_without_asking_the_model_to_rewrite_it():
    from audiobook import cast_persona

    role,biography = character()
    origin = biography['claims'][0]
    reply = {'sections':[{'topic':'identity_and_formation','text':'','claims':['c1']}]}
    model = Model([reply,{'sections':[]}])
    arguments = ({role['id']:role['label']},role['id'],{'origin':origin})
    rows,_ = cast_persona.write(model,*arguments)
    assert rows==[{'topic':'identity_and_formation','text':origin['statement'],'claims':['origin']}]
    assert cast_persona.verify(lambda:pytest.fail('Exact claim needed no new model call'),rows,
                               arguments[-1])==(['supported'],{'exact_claim_restatements':[0]})
    assert cast_persona.write(model,*arguments)[0]==[]
