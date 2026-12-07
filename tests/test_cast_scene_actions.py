"""Keep reported intent distinct from invented pace and projection."""
import pytest
from audiobook import cast_analysis, cast_claims, cast_persona, cast_scene, performance
from audiobook.core import key
from audiobook.planner import plan
from test_cast_scene import setup_scene, claim, simulate, change, heard_changes


@pytest.mark.parametrize(('witness','action','asked','supported'),[
    ('Mira warned him slowly and loudly.', 'warn',
     ['deliberate_pace','forceful_projection'],['deliberate_pace','forceful_projection']),
    ('Mira reassured her softly.', 'reassure',
     ['deliberate_pace','quiet_projection'],['quiet_projection']),
    ('Mira warned him quietly not to move.', 'warn',
     ['quiet_projection'],['quiet_projection']),
    ('Mira warned the visitor in a quiet voice.', 'warn',
     ['quiet_projection'],['quiet_projection']),
    ('Mira reassured her friend at a slow pace.', 'reassure',
     ['deliberate_pace'],['deliberate_pace']),
    ('Mira warned him that the drums sounded loudly.', 'warn',
     ['deliberate_pace','forceful_projection'],[]),
    ('Mira reassured her. Across the hall, Ben spoke loudly.', 'reassure',
     ['forceful_projection'],[]),
    ('Mira wondered if Ben warned him loudly.', 'none',
     ['forceful_projection'],[]),
])
def test_action_does_not_supply_its_own_acoustic_evidence(witness,action,asked,supported):
    event={'action':'reassure' if 'reassured' in witness else 'warn','extent':'scene',
           'changes':{cast_scene.CHANGES[cue][0]:cue for cue in asked}}
    grounded=cast_scene.grounded_action(event,witness)
    assert grounded['action']==action
    assert list(grounded['changes'].values())==supported
    if action!='none':
        assert grounded['extent']=='turn'


def test_authored_warning_reaches_breeze_with_same_voice_and_words(tmp_path,monkeypatch):
    warning='Mira warned the visitor that the loose step could shift.'
    words='Keep your hand on the rail.'
    doc,analysis,_,mira=setup_scene(tmp_path,
        f'{warning}\n\n“{words}” Mira said.\n\n“No harm done,” Jon said.\n\n“{words}” Mira said.\n')
    led,biographies=simulate(analysis,mira,[claim(analysis,warning,'warning')],{
        warning:change('scene',changes=['deliberate_pace','forceful_projection'],action='warn'),
    })
    monkeypatch.setattr(cast_analysis,'dossier_packets',lambda *args,**kwargs:None)
    monkeypatch.setattr(cast_claims,'accepted',lambda *args,**kwargs:None)
    monkeypatch.setattr(cast_persona,'biographies',lambda *args,**kwargs:biographies.items())
    receipt={'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
             'identity':{},'decisions':{},'runs':[],'oversized':[],
             'dossier':{'revision':cast_claims.REVISION},'scenes':led}
    policy={'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    modern=plan(doc,policy,rule_revision='faithful-548')
    saved=plan(doc,policy,rule_revision='faithful-547')
    assert [[u['text'],u['cast']['speaker']] for u in modern['utterances']]==[
        [u['text'],u['cast']['speaker']] for u in saved['utterances']]
    directed=[u for u in modern['utterances'] if u['cast'].get('scene_score')]
    chosen,=directed
    assert chosen['cast']['speaker']==mira
    assert chosen['cast']['scene_score']['changes']=={}
    monkeypatch.setattr(performance,'supports_prose_direction',lambda backend:True)
    performance.bind(modern,{'profile':'x','runtime_revision':'pinned'},
                     {'reference_sha256':'voice','transcript':'The fixed voice.'})
    spoken,directions=performance.request(chosen)
    assert spoken==chosen['text'] and words in spoken
    assert directions['instruction']==cast_scene.ACTION_DELIVERY['warn'][0][1]
    assert heard_changes(saved['utterances'],mira)==[
        {'pace':'deliberate_pace','projection':'forceful_projection'}]*2

@pytest.mark.parametrize(('witness','action','expected'),[
    ('Mira did not warn him loudly.','warn','none'),
    ('Mira imagined she reassured him quietly.','reassure','none'),
    ('Mira warned him that Ben had reassured a child quietly.','warn','warn'),
    ('Mira reassured him while the alarm sounded loudly.','reassure','reassure'),
])
def test_reported_action_keeps_other_peoples_sound_separate(witness,action,expected):
    event={'action':action,'extent':'scene','changes':{'projection':'forceful_projection'}}
    observed=cast_scene.grounded_action(event,witness)
    assert observed['action']==expected
    assert observed['changes']=={}

@pytest.mark.parametrize(('action','changes','expected'),[
    ('warn',{'initiation':'blocked_start'},'Give the warning one clear point of emphasis.'),
    ('reassure',{'pace':'deliberate_pace'},'Let the last words of the reassurance land gently.'),
])
def test_action_instruction_preserves_the_independently_selected_axis(action,changes,expected):
    assert cast_scene.action_direction(action,changes,breeze=True)==expected
    assert cast_scene.action_direction(action,changes,breeze=False)==cast_scene.ACTIONS[action]


