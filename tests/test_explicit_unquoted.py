"""The writer can identify a reader independently of typography and quotation marks."""
import pytest

from audiobook.core import Block, Document, digest
from audiobook.planner import plan


def story(*lines,style='',chapter_break=False):
    blocks=[]
    for i,text in enumerate(lines):
        spans = [dict(kind=style,style='oblique',element='em',source_start=0,source_end=len(text),
                      source=text)] if style and i==2 else []
        blocks.append(Block(str(i),text,{'inline_semantics':spans},
                            chapter='Two' if chapter_break and i>=2 else 'One'))
    return Document('The climb','text',digest((' '.join(lines)+style).encode()),blocks)


def routes(result):
    return [(unit['cast']['label'],unit['cast']['kind'],unit['text']) for unit in result['utterances']]


@pytest.mark.parametrize('style',['','font_style','emphasis','strong'])
@pytest.mark.parametrize('lead,body,owner,kind',[
    ('Anya thought to herself in silence.','Return to camp.','Anya','private_thought'),
    ('Cato read the alert aloud to Anya.','Return to camp.','Cato','read_aloud'),
    ('Anya read the system notice aloud.','You gained 12 XP.','Anya','read_aloud'),
    ('Anya found a note in the atlas.','Return to camp.','Narrator','narration'),
])
def test_performer_of_a_direct_instruction(style,lead,body,owner,kind):
    doc=story('“I agree,” said Cato.',lead,body,'Anya folded her arms.',style=style)
    result=plan(doc,{'full_cast':True})
    previous=plan(doc,{'full_cast':True},rule_revision='faithful-596')
    assert ' '.join(x[2] for x in routes(result))==' '.join(x[2] for x in routes(previous))
    captured=result['full_cast'].get('unquoted',[])
    if owner=='Narrator':
        assert not captured
        return
    event,=captured
    assert (event['block'],event['start'],event['end'],event['sha256'])==('2',0,len(body),digest(body.encode()))
    assert [w['block'] for w in event['witnesses']]==['1','2']
    assert any((label,act)==(owner,kind) for label,act,_ in routes(result))
    assert all(who=='Narrator' for who,_,text in routes(result) if lead in text or 'folded' in text)
    assert result['full_cast']['quotation_fragments']==previous['full_cast']['quotation_fragments']


@pytest.mark.parametrize('text,phrase',[
    ('It was raining. My chance, thought Florence. Florence turned away.','My chance,'),
    ('I should leave, Florence thought. Florence turned away.','I should leave,'),
    ('Florence thought: Where am I? Florence turned away.','Where am I?'),
    ('Florence read aloud: Leave the lantern here. Florence turned away.','Leave the lantern here.'),
])
def test_keep_tag_and_later_action_with_narrator(text,phrase):
    result=plan(story('“I agree,” said Cato.',text),{'full_cast':True})
    assert [(who,words) for who,_,words in routes(result) if who!='Narrator' and who!='Cato']==[('Florence',phrase)]
    assert any(who=='Narrator' and 'turned away' in words for who,_,words in routes(result))


@pytest.mark.parametrize('lead,body',[
    ('Anya thought that she might have lost the map.','Return to camp.'),
    ('After dinner, Anya thought.','Take the bridge.'),
    ('In the forest, Cato wondered.','Take the bridge.'),
    ('Cato never read the letter aloud.','Take the bridge.'),
    ('Cato read the letter silently.','Take the bridge.'),
    ('Cato read the letter aloud.','Anya left the room.'),
    ('Cato read the letter aloud.','The windows were dark.'),
    ('Cato read the letter aloud.','She now understood.'),
    ('Cato read the letter aloud.','His back stiffened.'),
    ('Cato read the letter aloud.','Anya now knew the answer.'),
    ('Anya thought to herself in silence.','The gate slammed shut!'),
    ('Cato met Anya. I must hurry, he thought.','Take the bridge.'),
    ('I must hurry, she thought.','Take the bridge.'),
    ('She read aloud.','Go home.'),
    ('Anya thought to herself in silence.','“Go home,” said Cato.'),
    ('Anya thought to herself in silence.','The path was muddy.'),
    ('Anya thought: She had missed the train.','Take the bridge.'),
    ('My friend, thought to be dead, came home.','Take the bridge.'),
])
def test_no_invented_reader(lead,body):
    result=plan(story('“I agree,” said Cato.',lead,body,'Anya turned away.',style='font_style'),
                {'full_cast':True})
    assert not result['full_cast'].get('unquoted')


@pytest.mark.parametrize('change',['manual','display','chapter','literal'])
def test_existing_readers_and_boundaries_take_precedence(change):
    text='Go home.'
    doc=story('“I agree,” said Cato.','Cato read the letter aloud.',text,
              style='literal' if change=='literal' else '',chapter_break=change=='chapter')
    policy={'source_sha256':doc.source_sha256}
    span={'block':'2','start':0,'end':len(text),'expected_source_sha256':digest(text.encode()),'reason':'prior review'}
    if change=='manual':
        policy['spans']=[dict(span,speaker='narrator')]
    elif change=='display':
        policy['roles']={'panel':{'label':'Panel','voice':'cast:brock-samson','displayed_spans':[span]}}
    result=plan(doc,{'full_cast':policy})
    assert not result['full_cast'].get('unquoted')
    assert any(who==('Panel' if change=='display' else 'Narrator') and text in words
               for who,_,words in routes(result))
