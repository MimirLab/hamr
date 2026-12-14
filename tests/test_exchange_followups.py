import pytest
from audiobook.planner import plan
from audiobook.core import Document,Block

@pytest.mark.parametrize(('action_actor','opening','expected'),[
    ('Mara','Good to see you!','Mara'),
    ('Tessa','Good to see you!',None),
    ('Mara','Did you arrive today?',None),
])
def test_reaction_to_inspecting_the_addressee_follows_the_named_speaker(action_actor,opening,expected):
    source = f'“{opening}” said Mara. Then {action_actor} squinted, inspecting Felix, and her eyes widened. “Wait, you’re hurt?”'
    doc = Document('Quay','text','inspection-reaction',[
        Block('opening','“I had to get here,” said Felix. “We should go,” said Tessa.',{}),
        Block('p',source,{})
    ])
    result = plan(doc,{'full_cast':True})
    labels = {row['id']:row['label'] for row in result['full_cast']['roles']}
    first,second = [row for row in result['full_cast']['quotation_fragments']
                    if row['parts'][0]['block']=='p']
    assert labels[first['speaker']]=='Mara'
    assert labels.get(second['speaker'])==expected
    if expected:
        saved = plan(doc,{'full_cast':True},rule_revision='faithful-596')
        assert saved['full_cast']['quotation_fragments'][-1]['speaker'] is None
    assert any('eyes widened' in row['text'] and row['cast']['label']=='Narrator'
               for row in result['utterances'])


@pytest.mark.parametrize(('pronoun','target','expected'),[
    ('he','Leda','Felix'), ('she','Leda',None), ('he','Cara',None)])
def test_recognition_before_a_greeting_keeps_the_narrated_subject(pronoun,target,expected):
    source = ('Felix must have recognized her too; when he saw Leda, '
              f'{pronoun} stopped cold. "Good grief," he said. “Is that you? {target}!”')
    doc = Document('Quay','text','recognition-greeting',[
        Block('opening','“We found it,” said Felix. “The boat is ready,” said Leda.',{}),
        Block('p',source,{})
    ])
    result = plan(doc,{'full_cast':True})
    labels = {row['id']:row['label'] for row in result['full_cast']['roles']}
    quotes = [row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='p']
    assert [labels.get(row['speaker']) for row in quotes]==[expected,expected]


@pytest.mark.parametrize(('middle','name','expected'),[
    ('He studied her expression.','Leda','Felix'),
    ('Hugh stepped between them.','Leda',None),
    ('Another man came in.','Leda',None),
    ('The guard leaned over.','Leda',None),
    ('He studied her expression.','Hugh',None),
])
def test_confirmed_questioner_acknowledges_name_before_asking_for_an_account(middle,name,expected):
    doc = Document('Log','text','reported-name-followup',[
        Block('prior','“Have you found the doctor?” asked Leda.',{}),
        Block('lead','“No. I came alone,” said Felix.',{}),
        Block('assurance','She looked as though she might cry. “Hush, hush,” he said, kneeling, speaking softly. “I’m here with you.”',{}),
        Block('echo','She rubbed her eyes. “Really?”',{}),
        Block('intro','“Really,” he assured her. “My name is Felix. I can help.”',{}),
        Block('first','“What is your name?”',{}),
        Block('second','“Leda,” she said.',{}),
        Block('middle',middle,{}),
        Block('finish',f'“Okay, {name},” he said gently, “I need you to tell me what happened.”',{}),
        Block('after','“I found it,” said Hugh.',{})
    ])
    result = plan(doc,{'full_cast':True})
    labels = {row['id']:row['label'] for row in result['full_cast']['roles']}
    quotes = [row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='finish']
    speakers = [labels.get(row['speaker']) for row in quotes]
    if expected:
        assert speakers==[expected,expected]
    else:
        assert 'Felix' not in speakers
