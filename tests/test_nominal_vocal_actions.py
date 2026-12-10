"""A named actor can give a vocal action while Narrator keeps its reporting."""
import pytest

from audiobook.core import digest
from audiobook.planner import plan
from test_cast_reactions import OPENING,book


@pytest.mark.parametrize(('actor','noun','quality'),[
    ('Mira','gasp','strangled'),('Jon','gasp','choked'),
    ('Mira','sigh','drawn-out'),('Jon','groan','deep')])
def test_explicit_named_nominal_action_retains_its_source_actor_and_literal_qualities(tmp_path,actor,noun,quality):
    source=f'{actor} gave a {quality} {noun}.'
    _,doc=book(tmp_path,'txt',OPENING,source)
    prior=plan(doc,{'full_cast':{}},rule_revision='faithful-563')
    result=plan(doc,{'full_cast':{}})
    assert not any(u.get('reactions_after') for u in prior['utterances'])
    parent,action=next((u,a) for u in result['utterances'] for a in u.get('reactions_after',()))
    role,=[r['id'] for r in result['full_cast']['roles'] if r['label']==actor]
    assert parent['text']==source and parent['cast']['speaker']=='narrator'
    assert action['speaker']==role and action['kind']==noun
    assert action['instruction']==f'Give one {quality} {noun} in the same voice. No spoken words.'
    assert action['execution_state']=='awaiting_qualification'
    assert action['source']['sha256']==digest(source[:-1].encode())
    physical,=action['source_qualifiers'];span=physical['source']
    assert physical['kind']=='physical_delivery' and source[span['start']:span['end']]==quality
    assert digest(quality.encode())==span['sha256']
    assert 'prompt_bank' not in action
    assert [(u['text'],u['cast']['speaker']) for u in prior['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in result['utterances']]


@pytest.mark.parametrize('source',[
    'She gave a strangled gasp.',
    'Mira did not give a gasp.',
    'Mira almost gave a gasp.',
    'Mira gave a soundless gasp.',
    'Mira gave a gasp only in her mind.',
    'Mira gave a gasp silently.',
    'Mira gave a gasp yesterday.',
    'Mira gave a gasp, or Jon did.',
    'Mira gave a gasp if the guard asked.',
    '“Mira gave a gasp,” Jon read.',
    '“Stay back,” Mira gave a strangled gasp.',
    'Mira gave a hand to Jon.',
])
def test_nominal_action_does_not_invent_an_unbound_silent_conditional_or_duplicate_speech_event(tmp_path,source):
    _,doc=book(tmp_path,'txt',OPENING,source)
    assert not any(u.get('reactions_after') for u in plan(doc,{'full_cast':{}})['utterances'])


def test_coordinated_explicit_subjects_keep_their_own_actions_and_existing_laugh(tmp_path):
    source='Mira gave a strangled gasp and Jon laughed.'
    _,doc=book(tmp_path,'txt',OPENING,source)
    prior=plan(doc,{'full_cast':{}},rule_revision='faithful-563')
    result=plan(doc,{'full_cast':{}})
    roles={r['label']:r['id'] for r in result['full_cast']['roles']}
    actions=[a for u in result['utterances'] for a in u.get('reactions_after',())]
    assert [(a['speaker'],a['kind']) for a in actions]==[(roles['Mira'],'gasp'),(roles['Jon'],'laugh')]
    assert not any(u.get('reactions_after') for u in prior['utterances'])
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if doc.blocks[-1].id in u['sources'])


def test_nominal_capture_does_not_infer_a_new_emotion_or_enable_plain_mode_actions(tmp_path):
    source='Mira gave a strangled gasp after the near miss.'
    _,doc=book(tmp_path,'txt',OPENING,source)
    result=plan(doc,{'full_cast':{}})
    action,=[a for u in result['utterances'] for a in u.get('reactions_after',())]
    assert not any(word in action['instruction'] for word in ('pain','pleasure','fright','alarm'))
    off=plan(doc,{'full_cast':{},'performance':'off'})
    assert not any(u.get('reactions_after') for u in off['utterances'])
