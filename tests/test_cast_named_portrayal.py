"""Exact named descriptions must survive retrieval and original voice design."""
import pytest
from audiobook import cast_actor,cast_claims,cast_descriptions,cast_evidence
from audiobook.core import Block,Document
from audiobook.full_cast import Analysis

def graph_for(text,name='Captain Sato',*,revision=436):
    blocks=[Block('intro',text,{}),Block('speech',f'“The ship is ready,” {name} said.',{})]
    graph=Analysis(Document('The harbor','text','edition',blocks),{},
                   identity_revision=revision,source_voice_fit=27)
    role=next(r for r,v in graph.roles.items() if v['label']==name)
    return graph,role

@pytest.mark.parametrize(('text','name','age','placement'),[
    ('The captain came on deck—Captain Sato, a fierce old man with a white beard.','Captain Sato','older','masculine'),
    ('Commander Leila, an elderly woman with a steady gaze, examined the chart.','Commander Leila','older','feminine'),
    ('Elena, a middle-aged woman, closed the door.','Elena','middle-aged','feminine'),
    ('Petra, a middle aged woman, closed the door.','Petra','middle-aged','feminine'),
    ('Ravi, a small young boy, reached for the rope.','Ravi','child','masculine'),
    ('Nadia, a tall teenage girl, waited by the gate.','Nadia','teenage','feminine'),
    ('Tomas, a slender young man, lifted the oar.','Tomas','young','masculine'),
    ('Milan, a young-adult man, lifted the oar.','Milan','young adult','masculine'),
    ('Rin, a teenage person in a wool coat, opened the book.','Rin','teenage',None),
    ('Rin, an old person in a wool coat, opened the book.','Rin','older',None),
])
def test_named_apposition_reaches_voice_constraints_with_exact_source(text,name,age,placement):
    graph,role=graph_for(text,name)
    rows=graph.named_descriptions[role]
    source=[r for r in rows if r.get('basis')=='named_apposition']
    assert source
    for row in source:
        witness=row['source']
        assert witness['text']==graph.blocks[witness['block']].source[witness['start']:witness['end']]
        assert name in witness['text']
    projection,_=cast_actor.project(graph.roles[role],{'claims':[],'sections':[]},
                                   narration=graph.source_presentations.get(role,()),source_age=True)
    fixed=cast_actor.fixed_properties(projection)
    assert fixed['age']['value']==age
    assert fixed.get('placement',{}).get('value')==placement

@pytest.mark.parametrize('text',[
    'If Captain Sato, an old man, appeared, we would leave.',
    'Someone imagined Captain Sato, an old man, at the door.',
    'Captain Sato, an old man in the play, entered.',
    'Captain Sato, an old man in a portrait, watched the room.',
    'Captain Sato, an old man, or so we thought.',
    'Captain Sato, a friend of the old man, entered.',
    'Captain Sato, an actor playing an old man, entered.',
    'Captain Sato, not an old man, entered.',
    'Captain Sato, an allegedly old man, entered.',
    'Captain Sato, a former old man, entered.',
    'Captain Sato, an old man or a young boy, entered.',
    'Captain Sato, a man and woman, entered.',
    'Captain Sato’s companion, an old man, entered.',
    'Captain Sato, an old man’s attendant, entered.',
    "Captain Sato, a young girl's father, entered.",
    '“Captain Sato, an old man, will come,” Ilya said.',
])
def test_nonliteral_or_other_person_description_does_not_become_a_fixed_age(text):
    graph,role=graph_for(text)
    assert not any(r.get('basis')=='named_apposition' for r in graph.named_descriptions.get(role,()))

def test_narrator_description_after_conditional_dialogue_remains_usable():
    text='“If we hurry, we can leave,” said Captain Sato, a fierce old man.'
    graph,role=graph_for(text)
    rows=graph.named_descriptions[role]
    assert any(r['dimension']=='age' and r['value']=='older' for r in rows)

def test_a_nearby_child_does_not_supply_the_named_womans_age():
    graph,role=graph_for('Leila, a tall woman with a young boy beside her, came in.','Leila')
    rows=graph.named_descriptions[role]
    assert any(r['dimension']=='presentation' and r['value']=='feminine' for r in rows)
    assert not any(r['dimension']=='age' for r in rows)

def test_appearance_survives_the_claim_pipeline_even_when_model_extraction_omits_it():
    graph,role=graph_for('Captain Sato, a fierce old man, came on deck.')
    evidence=list(cast_evidence.named_windows(graph,role,'formation',graph.named_descriptions[role]))
    packet={'role':role,'labels':{role:'Captain Sato'},'evidence':evidence}
    dossier={'claims':{},'evidence':{}}
    cast_claims.named_portrayals(packet,dossier)
    claims=list(dossier['claims'].values())
    assert any(c['source_observation'].get('age')=='older' for c in claims)
    assert all(c['basis']=='narrator_assertion' and c['witnesses'] for c in claims)

def test_literal_age_does_not_override_the_edition_direction():
    graph,role=graph_for('Captain Sato, an old man, came on deck.')
    actor={**graph.roles[role],'brief':'Use a young adult masculine speaking voice.'}
    projection,_=cast_actor.project(actor,{'claims':[],'sections':[]},
        narration=graph.source_presentations[role],source_age=True,specific_edition_ages=True)
    assert cast_actor.fixed_properties(projection)['age']['value']=='young adult'

def test_old_reading_rules_keep_their_prior_cue_projection():
    text='Captain Sato, a fierce old man, came on deck.'
    previous,role=graph_for(text,revision=435)
    current,_=graph_for(text)
    assert not previous.named_descriptions.get(role)
    assert any(r['dimension']=='age' for r in current.named_descriptions[role])
    assert previous.discovery['quotation_fragments']==current.discovery['quotation_fragments']

def test_an_ambiguous_repeated_name_does_not_bind_the_description():
    graph,role=graph_for('Captain Sato, a fierce old man, came on deck.')
    graph.roles['other-sato']={**graph.roles[role],'id':'other-sato'}
    assert not cast_descriptions.named_descriptions(graph,ages=True,appositives=True)

def test_a_character_owned_description_is_not_narrator_evidence():
    graph,role=graph_for('Captain Sato, an old man, came on deck.')
    graph.manual['intro']=[{'start':0,'end':len(graph.blocks['intro'].source),'speaker':role}]
    assert not graph.named_descriptions.get(role)

def test_hidden_age_description_does_not_supply_a_voice_property():
    graph,role=graph_for('Captain Sato, an old man, came on deck.')
    block=graph.blocks['intro']
    first=block.source.index('old')
    block.locator['inline_semantics']=[{'kind':'hidden','source_start':first,'source_end':first+3}]
    assert not any(r.get('basis')=='named_apposition' for r in graph.named_descriptions.get(role,()))

def test_conflicting_age_descriptions_leave_the_speaking_age_open():
    graph,role=graph_for('Captain Sato, an old man, entered. Captain Sato, a little boy, stood by the door.')
    projection,_=cast_actor.project(graph.roles[role],{'claims':[],'sections':[]},
        narration=graph.source_presentations[role],source_age=True)
    assert 'age' not in cast_actor.fixed_properties(projection)

