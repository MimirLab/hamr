"""An observed voice quality keeps its spoken owner without becoming a persona."""
from copy import deepcopy

import pytest

from audiobook import cast_claims,cast_evidence,cast_imagination,dialogue_identity,planner
from audiobook.core import Block,Document,digest
from audiobook.full_cast import Analysis
from audiobook.local_text import ContextLimit


def graph(description='The voice was high, almost melodic.', *, greeting='Mira said, “Hello there.”',gap=None,spans=()):
    blocks=[Block('greeting',greeting,{})]
    if gap:
        blocks.append(Block('gap',gap,{}))
    blocks.extend((Block('description',description,{}),Block('reply','Jon said, “Keep going.”',{})))
    document=Document('The archway','text','associated-voice-source',blocks)
    analysis=Analysis(document,{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}},'spans':list(spans)},
                      identity_revision=dialogue_identity.for_rules(planner.RULES),
                      source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    return document,analysis


def observations(analysis):
    return [p for p in cast_evidence.packets(analysis,4096,role_evidence_revision=70)
            if p.get('associated_voice_observation')]


@pytest.mark.parametrize('description',[
    'The voice was high, almost melodic.',
    'The voice sounded low and rough.',
    'The voice was very deep, with an uneven edge.',
    'The voice was high with fear, only for a moment.',
])
def test_exact_owned_speech_and_raw_voice_observation_reach_existing_topic(description):
    document,analysis=graph(description)
    prior=deepcopy(analysis.discovery)
    packet,=observations(analysis)
    assert packet['role']=='mira' and packet['group']=='voice_and_phases'
    assert len(packet['evidence'])==2
    assert packet['claim_scope'] and 'check_episode_actor' not in packet
    cue,=[r for r in packet['evidence'] if r.get('associated_speech')]
    assert cue['source']['text']==description
    assert cue['source']['sha256']==digest(description.encode())
    assert cue['speech']==[] and cue['mentions']==[]
    link=cue['associated_speech']
    assert link['speaker']=='mira' and link['source']['block']=='greeting'
    assert link['source']['text']==document.blocks[0].source
    assert link['source']['text'][link['start']:link['end']]=='“Hello there.”'
    assert 'named_description' not in cue
    assert analysis.discovery==prior
    assert not any(u.get('reactions_after') for u in planner.plan(document,{'full_cast':{}})['utterances'])


def test_previous_packets_remain_exact_and_the_observation_creates_no_automatic_trait():
    _,analysis=graph()
    before=list(cast_evidence.packets(analysis,4096,role_evidence_revision=69))
    after=list(cast_evidence.packets(analysis,4096,role_evidence_revision=70))
    old={p['id']:p for p in before};new={p['id']:p for p in after}
    assert old.items()<=new.items()
    added=[p for p in after if p['id'] not in old]
    assert len(added)==1 and added[0]['associated_voice_observation']
    result=cast_claims.accepted(added,{'revision':cast_claims.REVISION,'packets':{}})
    assert result['mira']['claims']=={}
    assert result['mira']['unresolved']


def test_next_sentence_about_someone_else_is_not_part_of_the_voice_witness():
    _,analysis=graph('The voice was high, almost melodic. Jon’s voice was low.')
    packet,=observations(analysis)
    cue,=[row for row in packet['evidence'] if row.get('associated_speech')]
    assert cue['source']['text']=='The voice was high, almost melodic.'
    assert cue['source']['start']==0 and cue['source']['end']==35
    assert cue['source']['sha256']==digest(cue['source']['text'].encode())
    assert not cue['mentions'] and cue['associated_speech']['speaker']=='mira'


def test_source_association_survives_a_bounded_window_without_relabeling_the_narration():
    _,analysis=graph()
    packet,=observations(analysis)
    cue,=[r for r in packet['evidence'] if r.get('associated_speech')]
    state,_,_=cast_claims.evidence_state(packet,[cue])
    row=state['evidence']['e1']
    assert row['speech']==[]
    assert row['described_speech_voice']['character']=='Mira'
    assert row['described_speech_voice']['words']=='“Hello there.”'
    assert 'Temporal extent needs source review' in row['described_speech_voice']['scope']
    assert 'instruction' not in row and 'pitch' not in row


def test_context_splitting_keeps_the_observation_owner_and_scope():
    _,analysis=graph()
    packet,=observations(analysis)
    seen=[]
    class SmallWindow:
        def decide(self,messages,schema,budget):
            import json
            evidence=json.loads(messages[1]['content'])['evidence']
            if len(evidence)>1:
                raise ContextLimit('Split the source window.')
            seen.extend(row['described_speech_voice'] for row in evidence.values()
                        if 'described_speech_voice' in row)
            return {'claims':[]},{}
    ledger={'packets':{}}
    cast_claims.complete(SmallWindow,packet,ledger,lambda *_:None)
    assert ledger['packets'][packet['id']]['completed']
    assert len(seen)==1 and seen[0]['character']=='Mira'
    assert seen[0]['words']=='“Hello there.”'


def test_creative_context_keeps_the_voice_link_even_for_another_dossier_subject():
    _,analysis=graph()
    packet,=observations(analysis)
    cue,=[r for r in packet['evidence'] if r.get('associated_speech')]
    claim={'witnesses':[{'evidence':cue['id'],'text':cue['source']['text']}]}
    for role,label,owner in [('mira','Mira','Mira'),('jon','Jon','another character')]:
        row,=cast_imagination.context_for([claim],{'id':role,'label':label},{cue['id']:cue})
        assert row['text']==cue['source']['text'] and row['speech']==[]
        assert row['described_speech_voice']['character']==owner


@pytest.mark.parametrize('boundary',['chapter','scene'])
def test_voice_observation_cannot_cross_a_source_boundary(boundary):
    document,_=graph()
    if boundary=='chapter':
        document.blocks[1].chapter='Two'
    else:
        document.blocks.insert(1,Block('break','***',{},role='scene_break'))
    analysis=Analysis(document,{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}}},
                      identity_revision=dialogue_identity.for_rules(planner.RULES),
                      source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    assert not observations(analysis)


@pytest.mark.parametrize(('greeting','description','gap'),[
    ('“Hello there.”','The voice was high.',None),
    ('Mira said, “Hello.” Jon said, “Goodbye.”','The voice was high.',None),
    ('Mira said, “Hello.”','Another voice was high.',None),
    ('Mira said, “Hello.”','Jon’s voice was high.',None),
    ('Mira said, “Hello.”','The voice was not high.',None),
    ('Mira said, “Hello.”','The voice was high, but it wasn’t hers.',None),
    ('Mira said, “Hello.”','The voice was a recording of Jon.',None),
    ('Mira said, “Hello.”','“The voice was high,” Jon read.',None),
    ('Mira said, “Hello.”','The voice was high.','A moment passed.'),
    ('Mira said, “Hello.” Then Jon laughed.','The voice was high.',None),
])
def test_unbound_other_or_redirected_voice_does_not_borrow_the_last_speaker(greeting,description,gap):
    _,analysis=graph(description,greeting=greeting,gap=gap)
    assert not observations(analysis)


def test_authored_ownership_of_the_description_is_preserved():
    description='The voice was high.'
    _,analysis=graph(description,spans=[{'block':'description','start':0,'end':len(description),'speaker':'jon',
                                       'expected_source_sha256':digest(description.encode()),'reason':'Authored ownership'}])
    assert not observations(analysis)


def test_pitch_rebinds_an_actor_and_reaches_the_speech_request_without_reassigning_words():
    import json

    from audiobook import cast_actor,cast_analysis,cast_reference

    document,analysis=graph()
    analysis.roles['jon']['voice']='listener-selected'
    before=deepcopy(analysis.discovery)
    biography={'sections':[],'claims':[]}
    ledger={'revision':cast_actor.REVISION,'profiles':{}}
    requested=[]

    class Actor:
        def decide(self,messages,schema,budget):
            fields=schema['properties']
            if 'culture' in fields:
                return {'culture':'Irish','basis':'name','cue':'Mira'},{}
            if 'pitch' not in fields:
                return {'placement':'feminine','cue':'Mira'},{}
            state=json.loads(messages[1]['content'])
            requested.append((fields['pitch']['enum'],state.get('narrated_voice_example')))
            answer={k:v['enum'][0] for k,v in fields.items()}
            if 'mid' in fields['pitch']['enum']:
                answer['pitch']='mid'
            return answer,{}

    def inspect(fit):
        return cast_actor.inspect(analysis.roles['mira'],biography,ledger,source_age=True,
            casting_inference=True,casting_setting=cast_actor.casting_setting(analysis),
            source_voice_fit=fit,creature_frames=True,specific_edition_ages=True,
            register_descriptions=cast_actor.register_descriptions(analysis,'mira',fit))

    def complete(fit):
        cast_actor.complete(Actor,[('mira',biography)],analysis,ledger,lambda *_:None,
                            source_registers=True,source_voice_fit=fit)

    analysis.source_voice_fit=planner.CAST_SOURCE_VOICE_FIT['faithful-590']
    old,new=(cast_analysis.actor_source_fit(analysis,{'role_evidence_revision':rev})
             for rev in (71,cast_evidence.ROLE_EVIDENCE_REVISION))
    complete(old)
    assert inspect(old)['profile']['pitch']=='mid'
    assert inspect(new)['status']=='needs_refresh'
    complete(new)
    proposal=inspect(new)
    assert proposal['profile']['pitch']=='high'
    assert 'high pitch' in cast_reference.reference_fields(proposal,44)['instruction']
    assert requested[-1]==(['high'],document.blocks[1].source)
    complete(new)
    assert len(requested)==2
    assert set(ledger['profiles'])=={'mira'} and analysis.roles['jon']['voice']=='listener-selected'
    assert analysis.discovery==before


def test_saved_pitch_branch_and_later_readers_keep_their_own_casting_rules():
    document,_ = graph()
    policy = {'full_cast':{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}}}}
    for n,identity in [(590,459),(591,459),(592,460),(593,461),(594,462),(595,463),(596,463),(597,464)]:
        rule = f'faithful-{n}'
        result = planner.plan(document,policy,rule_revision=rule)
        profile = result['full_cast']['dossiers']['mira']['actor_proposal']['profile']
        assert dialogue_identity.for_rules(rule)==identity
        assert profile.get('pitch')==('high' if n in (591,596,597) else None)


@pytest.mark.parametrize(('description','pitch'),[
    ('The voice was high, almost melodic.','high'),
    ('The voice sounded low and rough.','low'),
    ('Mira had a high voice.','high'),
    ('Mira’s voice was low.','low'),
])
def test_current_source_plan_carries_pitch_with_the_exact_owner(description,pitch):
    document,_=graph(description)
    policy={'full_cast':{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}}}}
    old,new=(planner.plan(document,policy,rule_revision=rule)['full_cast']['dossiers']
             for rule in ('faithful-590',planner.RULES))
    assert 'pitch' not in old['mira']['actor_proposal']['profile']
    proposal=new['mira']['actor_proposal']
    assert proposal['profile']['pitch']==pitch
    assert new['jon']==old['jon']
    assert any(row['block']=='description' for row in proposal['source_evidence'].values())


@pytest.mark.parametrize('description',[
    'The voice was high, shaking.',
    'The voice was high with fear.',
    'The voice was high. It returned to normal.',
    'The voice was low for a moment.',
    'The voice was not high.',
    'The voice was higher than usual.',
    'Mira’s voice was low with anger.',
    'Mira had a high opinion of them.',
])
def test_temporary_or_unrelated_pitch_does_not_set_the_actor(description):
    _,analysis=graph(description)
    assert not analysis.observed_registers
    assert not any(row['dimension']=='register' for row in analysis.named_descriptions.get('mira',()))


def test_temporary_delivery_stays_in_the_scene_even_with_an_unqualified_following_sentence():
    _,analysis=graph(greeting='Shaking with fear, Mira said, “Hello there.”')
    assert observations(analysis)
    assert not analysis.observed_registers


def test_observed_register_respects_edition_habit_and_conflicting_observations():
    from audiobook import cast_actor

    _,analysis=graph()
    role=analysis.roles['mira']
    observed=analysis.observed_registers['mira']
    def pitch(brief='',registers=None,rows=observed):
        projection,_=cast_actor.project({**role,'brief':brief},{'sections':[],'claims':[]},
            source_voice_fit=28,registers=registers,register_descriptions=rows)
        return cast_actor.fixed_properties(projection).get('pitch',{}).get('value')

    assert pitch()=='high'
    assert pitch('Use a low voice for this edition.')=='low'
    assert pitch(registers={'habit':'low'})=='low'
    _,other=graph('The voice was low.')
    conflicting=[*observed,*other.observed_registers['mira']]
    assert pitch(rows=conflicting) is None
    assert cast_actor.source_proposal(role,conflicting,[]) is None
