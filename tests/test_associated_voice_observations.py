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
