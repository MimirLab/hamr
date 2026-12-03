"""Source-linked scene direction is distinct from speaker identity and the spoken reading."""
from copy import deepcopy
import json
import pytest

from audiobook import cast_analysis, cast_claims, cast_persona, cast_scene, cast_timeline, full_cast, performance
from audiobook.core import digest, key
from audiobook.intake import inspect_source
from audiobook.planner import plan
from test_pdf_quote_flow import quote_pdf


def setup_scene(tmp_path, story, extension='md'):
    path=tmp_path/f'scene.{extension}'
    if extension=='pdf':
        path.write_bytes(quote_pdf(*story.strip().split('\n\n'),leading=34))
    else:
        path.write_text(story,encoding='utf-8')
    doc=inspect_source(path)
    analysis=full_cast.Analysis(doc,{})
    result=plan(doc,{'full_cast':{}})
    mira=next(role['id'] for role in result['full_cast']['roles'] if role['label']=='Mira')
    return doc,analysis,result,mira


def claim(analysis, cue, number, *, basis='narrator_assertion', stance='asserted'):
    block=next(block for block in analysis.blocks.values() if cue in block.source)
    start=block.source.index(cue)
    return {'id':number,'facet':'speech_behavior','scope':'temporary_state',
            'statement':cue,'basis':basis,'stance':stance,'witnesses':[{
                'block':block.id,'start':start,'end':start+len(cue),'text':cue}]}


def simulate(analysis, role, claims, choices):
    led={'revision':cast_scene.REVISION,'roles':{}}
    class Model:
        def decide(self,messages,schema,limit):
            request=json.loads(messages[1]['content'])
            reply={}
            for slot,entry in request['observations'].items():
                answer={'witness':'w1',**choices[entry['observation']]}
                if 'delivery' in schema['properties'][slot]['properties']:
                    answer['delivery']={cast_scene.CHANGES[cue][0]:cue for cue in answer.pop('changes')}
                    answer['delivery'].update((axis,'clear') for axis in answer.pop('clears'))
                reply[slot]=answer
            return reply,{}
    biography={'claims':claims}
    cast_scene.complete(Model,[(role,biography)],analysis,led,lambda _stage:None)
    return led,{role:biography}


def change(extent, changes=(), clears=(), action='none'):
    return {'extent':extent,'changes':list(changes),'clears':list(clears),'action':action}


def heard_changes(utterances, role):
    return [row['cast'].get('scene_score',{}).get('changes',{})
            for row in utterances if row['cast']['speaker']==role]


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


@pytest.mark.parametrize(('witness','action','changes'),[
    ('Mira confided in Jon about the key.', 'confide', {}),
    ('Mira confided in Captain Eli Rowan in a quiet voice.', 'confide', {'projection':'quiet_projection'}),
    ('In a quiet voice, Mira confided about the key.', 'confide', {'projection':'quiet_projection'}),
    ('Mira quietly confided in him.', 'confide', {'projection':'quiet_projection'}),
    ('Mira confided breathlessly about the key.', 'confide', {'breath':'short_breath'}),
    ('Mira confided slowly and quietly about the key.', 'confide',
     {'pace':'deliberate_pace','projection':'quiet_projection'}),
    ('Mira confided in Jon that the lock snapped loudly.', 'confide', {}),
    ('Mira wanted to confide in Jon about the key.', 'none', {}),
    ('Mira didn’t confide in Jon about the key.', 'none', {}),
])
def test_confiding_requires_its_own_delivery_evidence(witness,action,changes):
    event = {'action':'confide','extent':'scene',
             'changes':{'pace':'deliberate_pace','projection':'quiet_projection','breath':'short_breath'}}
    grounded = cast_scene.grounded_action(event,witness)
    assert grounded['action']==action and grounded['changes']==changes
    if action=='confide':
        assert grounded['extent']=='turn'


def test_confiding_directs_only_its_turn_and_keeps_authored_quiet(tmp_path,monkeypatch):
    plain = 'Mira confided in Jon about one key.'
    quiet = 'Mira confided in Jon in a quiet voice.'
    words = 'I kept the last key.'
    doc,analysis,_,mira = setup_scene(tmp_path,
        f'{plain}\n\n“{words}” Mira said.\n\n“Maybe,” Jon said.\n\n'
        f'“Are you ready?” Mira asked.\n\n{quiet}\n\n“{words}” Mira said.\n')
    led,biographies = simulate(analysis,mira,[claim(analysis,plain,'plain'),claim(analysis,quiet,'quiet')],{
        witness:change('scene',changes=['deliberate_pace','short_breath','quiet_projection'],action='confide')
        for witness in (plain,quiet)
    })
    monkeypatch.setattr(cast_analysis,'dossier_packets',lambda *args:None)
    monkeypatch.setattr(cast_claims,'accepted',lambda *args:None)
    monkeypatch.setattr(cast_persona,'biographies',lambda *args:biographies.items())
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'identity':{},'decisions':{},'runs':[],'oversized':[],
               'dossier':{'revision':cast_claims.REVISION},'scenes':led}
    policy = {'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    modern = plan(doc,policy,rule_revision='faithful-310')
    prior = plan(doc,policy,rule_revision='faithful-309')
    assert [(u['text'],u['cast']['speaker']) for u in modern['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in prior['utterances']]
    assert any(changes.get('breath')=='short_breath' for changes in heard_changes(prior['utterances'],mira))
    directed = [u for u in modern['utterances'] if u['cast'].get('scene_score')]
    first,last = directed
    assert [unit['cast']['speaker'] for unit in directed]==[mira,mira]
    assert [unit['cast']['scene_score']['action'] for unit in directed]==['confide','confide']
    assert [unit['cast']['scene_score']['changes'] for unit in directed]==[{}, {'projection':'quiet_projection'}]
    monkeypatch.setattr(performance,'supports_prose_direction',lambda backend:True)
    performance.bind(modern,{'profile':'x','runtime_revision':'pinned'},
                     {'reference_sha256':'voice','transcript':'The fixed voice.'})
    assert performance.request(first)[0]==first['text'] and words in first['text']
    assert performance.request(last)[0]==last['text'] and words in last['text']
    assert performance.request(first)[1]['instruction']==cast_scene.CONFIDING_DIRECTION
    assert performance.request(last)[1]['instruction']==' '.join((
        cast_scene.CONFIDING_DIRECTION,cast_scene.CHANGES['quiet_projection'][1]))


def test_confiding_filters_loudness_inside_what_the_character_shares():
    event = {'action':'confide','extent':'scene',
             'changes':{'projection':'forceful_projection','texture':'hoarse_voice'}}
    report = 'Mira confided hoarsely in Eli that the bells rang loudly.'
    grounded = cast_scene.grounded_action(event,report)
    assert grounded['changes']=={'texture':'hoarse_voice'}
    assert grounded['extent']=='turn' and grounded['action']=='confide'


@pytest.mark.parametrize(('witness','action','expected'),[
    ('Mira begged Jon to stay.', 'appeal', {}),
    ('Mira pled with Jon quietly.', 'appeal', {'projection':'quiet_projection'}),
    ('Mira challenged Jon slowly.', 'challenge', {'pace':'deliberate_pace'}),
    ('Mira deflected the question.', 'deflect', {}),
    ('Mira ordered Captain Eli Rowan to stop.', 'command', {}),
    ('Mira ordered Captain Eli Rowan in a quiet voice.', 'command', {'projection':'quiet_projection'}),
    ('In a strained voice, Mira explained the problem.', 'explain', {'texture':'strained_voice'}),
    ('Mira warned Jon that the lock snapped loudly.', 'warn', {}),
    ('Mira reassured Jon that it would be fine.', 'reassure', {}),
    ('Mira said there was an order.', 'none', {}),
])
def test_spoken_action_checks_independent_physical_cues(witness,action,expected):
    event = {'action':'command' if action=='none' else action,'extent':'scene',
             'changes':{'pace':'deliberate_pace','texture':'strained_voice',
                        'projection':'quiet_projection'},'clears':['initiation']}
    checked = cast_scene.grounded_action(event,witness,exact=True)
    assert checked['action']==action
    assert checked['changes']==expected and checked['clears']==[]
    if action!='none':
        assert checked['extent']=='turn'


def test_optional_scene_axes_preserve_good_receipts_and_retry_old_conflicts(tmp_path,monkeypatch):
    first = 'Mira reassured her.'
    second = 'Mira explained the key in a quiet voice.'
    _, analysis, _, mira = setup_scene(tmp_path,
        f'{first}\n\n“Wait here,” said Mira.\n\n{second}\n\n“Look,” said Mira.')
    analysis.source_voice_fit = cast_scene.SCENE_AXES_SOURCE_FIT
    observations = []
    for identifier, text in (('old',first),('retry',second)):
        row = claim(analysis,text,identifier)
        observations.append((row,row['witnesses']))
    groups = {key(observations):{'split':True},
              key(observations[:1]):{'events':[],'measurement':{'provenance':'earlier'}},
              key(observations[1:]):{'error':'local_text_reply','claims':['retry']}}
    ledger = {'revision':cast_scene.REVISION,'roles':{mira:groups}}
    monkeypatch.setattr(cast_scene,'inputs',lambda *_:iter(observations))
    seen = []

    class Model:
        def decide(self,messages,schema,limit):
            request = json.loads(messages[1]['content'])
            assert [item['observation'] for item in request['observations'].values()]==[second]
            fields = schema['properties']['c1']['properties']
            assert fields['delivery']['required']==[]
            assert fields['delivery']['properties']['pace']['enum']==[
                'clear','deliberate_pace','hurried_pace','unsteady_pace']
            assert 'quiet_projection' not in fields['delivery']['properties']['pace']['enum']
            seen.append(request)
            return {'c1':{'witness':'w1','extent':'scene','action':'explain',
                          'delivery':{'projection':'quiet_projection','initiation':'clear'}}},{}

    biographies = {mira:{'claims':[item[0] for item in observations]}}
    for _ in range(2):
        cast_scene.complete(Model,biographies.items(),analysis,ledger,lambda _:None)
    assert len(seen)==1
    assert groups[key(observations[:1])]=={'events':[],'measurement':{'provenance':'earlier'}}
    events,_ = cast_scene.scene_events(analysis,ledger,biographies,breeze_actions=True)
    event, = events[mira]
    assert event['claim']=='retry' and event['extent']=='turn' and event['action']=='explain'
    assert event['changes']=={'projection':'quiet_projection'} and not event['clears']


def test_reported_recovery_in_explanation_does_not_clear_the_actors_voice(tmp_path):
    text = 'Mira explained that Jon’s speech was back to normal.'
    _, analysis, _, mira = setup_scene(tmp_path,f'{text}\n\n“Good news,” Mira said.')
    analysis.source_voice_fit = cast_scene.SCENE_AXES_SOURCE_FIT
    led,biographies = simulate(analysis,mira,[claim(analysis,text,'report')],{
        text:change('scene',clears=['initiation'],action='explain'),
    })
    events,_ = cast_scene.scene_events(analysis,led,biographies,breeze_actions=True)
    event, = events[mira]
    assert event['action']=='explain' and event['extent']=='turn' and not event['clears']


def test_an_unsupported_action_does_not_clear_an_independent_vocal_condition():
    event = {'action':'explain','extent':'scene','changes':{'texture':'hoarse_voice'},'clears':[]}
    witness = 'Mira’s voice was hoarse for the rest of the evening.'
    assert cast_scene.grounded_action(event,witness,exact=True)=={**event,'action':'none'}


def test_explanation_has_one_direction_on_the_assigned_turn(tmp_path,monkeypatch):
    report = 'Mira explained to Jon how the latch worked.'
    words = 'Hold the latch down as you pull the door.'
    doc,analysis,_,mira = setup_scene(tmp_path,
        f'{report}\n\n“{words}” Mira said.\n\n“Got it,” Jon said.\n\n“Good,” Mira said.')
    led,biographies = simulate(analysis,mira,[claim(analysis,report,'explain')],{
        report:change('scene',changes=['deliberate_pace','husky_voice'],clears=['initiation'],action='explain')
    })
    monkeypatch.setattr(cast_analysis,'dossier_packets',lambda *args:None)
    monkeypatch.setattr(cast_claims,'accepted',lambda *args:None)
    monkeypatch.setattr(cast_persona,'biographies',lambda *args:biographies.items())
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'identity':{},'decisions':{},'runs':[],'oversized':[],
               'dossier':{'revision':cast_claims.REVISION},'scenes':led}
    policy = {'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    revised = plan(doc,policy,rule_revision='faithful-311')
    original = plan(doc,policy,rule_revision='faithful-310')
    assert [(u['text'],u['cast']['speaker']) for u in revised['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in original['utterances']]
    directed, = [unit for unit in revised['utterances'] if unit['cast'].get('scene_score')]
    assert directed['cast']['speaker']==mira and words in directed['text']
    assert directed['cast']['scene_score']['action']=='explain'
    assert directed['cast']['scene_score']['changes']=={}
    monkeypatch.setattr(performance,'supports_prose_direction',lambda _:True)
    performance.bind(revised,{'profile':'x','runtime_revision':'pinned'},
                     {'reference_sha256':'voice','transcript':'The fixed voice.'})
    read, direction = performance.request(directed)
    assert read==directed['text'] and direction['instruction']==cast_scene.ACTIONS['explain']


def test_authored_warning_reaches_breeze_with_same_voice_and_words(tmp_path,monkeypatch):
    warning='Mira warned the visitor that the loose step could shift.'
    words='Keep your hand on the rail.'
    doc,analysis,_,mira=setup_scene(tmp_path,
        f'{warning}\n\n“{words}” Mira said.\n\n“No harm done,” Jon said.\n\n“{words}” Mira said.\n')
    led,biographies=simulate(analysis,mira,[claim(analysis,warning,'warning')],{
        warning:change('scene',changes=['deliberate_pace','forceful_projection'],action='warn'),
    })
    monkeypatch.setattr(cast_analysis,'dossier_packets',lambda *args:None)
    monkeypatch.setattr(cast_claims,'accepted',lambda *args:None)
    monkeypatch.setattr(cast_persona,'biographies',lambda *args:biographies.items())
    receipt={'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
             'identity':{},'decisions':{},'runs':[],'oversized':[],
             'dossier':{'revision':cast_claims.REVISION},'scenes':led}
    policy={'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    modern=plan(doc,policy,rule_revision='faithful-305')
    saved=plan(doc,policy,rule_revision='faithful-304')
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


def test_postposed_vocal_report_applies_to_its_turn_through_a_flashback(tmp_path):
    report='Mira said hoarsely'
    unrelated='Mira looked worried.'
    story=(f'# The night of the fire\n\n“Put the lantern out,” {report}.\n\n'
           '“The oil is gone,” Ben said.\n\n'
           '“We can walk from here,” Mira said.\n\n'
           '# Three days before the fire\n\n“Put the lantern out,” Mira said.\n\n'
           f'# Back the night of the fire\n\n{unrelated}\n\n'
           '“The door is still open,” Mira said.\n')
    doc,analysis,_,mira=setup_scene(tmp_path,story)
    result=plan(doc,{'full_cast':{}},rule_revision='faithful-56')
    larynx={'texture':'hoarse_voice'}
    ledger,biographies=simulate(analysis,mira,[
        claim(analysis,report,'voice'),claim(analysis,unrelated,'description'),
    ],{report:change('turn',changes=['hoarse_voice']),
       unrelated:change('none')})
    units=result['utterances']
    old=deepcopy(units)
    cast_scene.projected(analysis,old,{**ledger,'revision':5},biographies)
    assert heard_changes(old,mira)==[{},larynx,{},{}]
    cast_scene.projected(analysis,units,ledger,biographies)
    assert heard_changes(units,mira)==[larynx,{},{},{}]
    assert [(u['id'],u['text'],u['cast']['speaker']) for u in units]==[
        (u['id'],u['text'],u['cast']['speaker']) for u in old]


@pytest.mark.parametrize('extension',['md','pdf'])
def test_written_vocal_manner_uses_its_actor_without_model_analysis(tmp_path,extension):
    reporting='Mira said hoarsely.'
    story=(f'“Put the lantern out,” {reporting}\n\n'
           '“We can walk from here,” Mira said.\n\n'
           '“Yes,” replied the child faintly.\n\n'
           '“Not yet,” the child said.\n')
    if extension=='pdf':
        story=story.replace('“','"').replace('”','"')
    doc,analysis,result,mira=setup_scene(tmp_path,story,extension)
    roles = {row['label']:row['id'] for row in result['full_cast']['roles']}
    assert 'the child faintly' not in roles and 'the child' in roles
    assert heard_changes(result['utterances'],mira)==[{'texture':'hoarse_voice'},{}]
    assert heard_changes(result['utterances'],roles['the child'])==[{'projection':'quiet_projection'},{}]
    directed = [unit for unit in result['utterances'] if unit['cast'].get('scene_score')]
    assert len(directed)==2
    report, = directed[0]['cast']['scene_score']['source_reports']
    assert analysis.blocks[report['block']].source[report['start']:report['end']]==reporting
    assert directed[0]['performance_candidate']['synthesis'].strip('“”"')=='Put the lantern out,'
    legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-56')
    assert all('scene_score' not in unit['cast'] for unit in legacy['utterances'])


def test_earlier_chapter_and_return_preserve_actor_text_and_prior_receipts(tmp_path):
    onset='The injury made Mira stumble at the beginning of every sentence.'
    _,analysis,result,mira=setup_scene(tmp_path,
        f'# On the night of the accident\n\n{onset}\n\n“Turn the lamp down,” Mira said.\n\n'
        '# Three days before the accident\n\n“Turn the lamp down,” Mira said.\n\n'
        '# Back on the night of the accident\n\n“Turn the lamp down,” Mira said.\n')
    ledger,biographies=simulate(analysis,mira,[claim(analysis,onset,'injury')],{
        onset:change('continuing',changes=['blocked_start']),
    })
    units=result['utterances']
    old=deepcopy(units)
    cast_scene.projected(analysis,old,{**ledger,'revision':1},biographies)
    assert heard_changes(old,mira)==[{'initiation':'blocked_start'}]*3
    timeline=cast_scene.projected(analysis,units,ledger,biographies)
    assert heard_changes(units,mira)==[{'initiation':'blocked_start'},{},{'initiation':'blocked_start'}]
    assert [(u['id'],u['text'],u['cast']['speaker']) for u in units]==[
        (u['id'],u['text'],u['cast']['speaker']) for u in old]
    assert [row['kind'] for row in timeline['story_time']]==['named_time','relative_day','return']
    assert timeline['story_time'][1]['reference_block']==timeline['story_time'][0]['block']
    for witness in timeline['story_time']:
        assert witness['sha256']==digest(analysis.blocks[witness['block']].source.encode())


def test_a_dated_flashback_can_recover_an_earlier_state_after_the_printed_recovery(tmp_path):
    onset='Mira’s throat stayed hoarse for the next four days.'
    recovered='Mira’s voice was back to normal.'
    _,analysis,result,mira=setup_scene(tmp_path,
        f'# October 3, 1892\n\n{onset}\n\n“Good morning,” Mira said.\n\n'
        f'# 8 October 1892\n\n{recovered}\n\n“Good morning,” Mira said.\n\n'
        '# Flashback: 1892-10-05\n\n“Good morning,” Mira said.\n\n'
        '# 1 October 1892\n\n“Good morning,” Mira said.\n\n'
        '# Back in the present\n\n“Good morning,” Mira said.\n')
    ledger,biographies=simulate(analysis,mira,[
        claim(analysis,onset,'injury'),claim(analysis,recovered,'recovery'),
    ],{onset:change('continuing',changes=['hoarse_voice']),
         recovered:change('continuing',clears=['texture'])})
    timeline=cast_scene.projected(analysis,result['utterances'],ledger,biographies)
    assert heard_changes(result['utterances'],mira)==[
        {'texture':'hoarse_voice'},{},{'texture':'hoarse_voice'},{},{}]
    assert timeline['scored_passages']==2


def test_nested_earlier_scenes_and_quoted_memories_keep_separate_state(tmp_path):
    current='For the rest of her life Mira’s speech would catch at the first syllable.'
    earlier='At that time Mira’s throat stayed hoarse.'
    _,analysis,result,mira=setup_scene(tmp_path,
        f'# On the night of the accident\n\n{current}\n\n“Keep well,” Mira said.\n\n'
        f'# Four days earlier\n\n{earlier}\n\n“Keep well,” Mira said.\n\n'
        '# Years earlier\n\n“Keep well,” Mira said.\n\n'
        '# Back four days earlier\n\n“Keep well,” Mira said.\n\n'
        '# Back in the present\n\nMira recalled an earlier visit.\n\n'
        '“Three days before the accident,” Mira said.\n\n“Keep well,” Mira said.\n')
    ledger,biographies=simulate(analysis,mira,[
        claim(analysis,current,'injury'),claim(analysis,earlier,'cold'),
    ],{current:change('continuing',changes=['blocked_start']),
         earlier:change('continuing',changes=['hoarse_voice'])})
    cast_scene.projected(analysis,result['utterances'],ledger,biographies)
    assert heard_changes(result['utterances'],mira)==[
        {'initiation':'blocked_start'},{'texture':'hoarse_voice'},{},
        {'texture':'hoarse_voice'},{'initiation':'blocked_start'},{'initiation':'blocked_start'}]


def test_countdown_to_the_same_event_keeps_known_continuing_state(tmp_path):
    onset='Mira’s throat grew hoarse and stayed that way.'
    _,analysis,result,mira=setup_scene(tmp_path,
        f'# Three days before the wedding\n\n{onset}\n\n“Keep well,” Mira said.\n\n'
        '# Two days before the wedding\n\n“Keep well,” Mira said.\n\n'
        '# On the day of the wedding\n\n“Keep well,” Mira said.\n\n'
        '# One week before the wedding\n\n“Keep well,” Mira said.\n')
    ledger,biographies=simulate(analysis,mira,[claim(analysis,onset,'cold')],{
        onset:change('continuing',changes=['hoarse_voice']),
    })
    cast_scene.projected(analysis,result['utterances'],ledger,biographies)
    assert heard_changes(result['utterances'],mira)==[{'texture':'hoarse_voice'}]*3+[{}]


@pytest.mark.parametrize('extension',['txt','pdf'])
def test_standalone_time_cards_follow_the_same_actor_from_ordinary_intake(tmp_path,extension):
    onset='Mira stuttered for the next four days.'
    recovered='By summer her speech was steady again.'
    _,analysis,result,mira=setup_scene(tmp_path,
        f'On the night of the accident\n\n{onset}\n\n"Turn the lamp down," Mira said.\n\n'
        'Three days before the accident\n\n"Turn the lamp down," Mira said.\n\n'
        'Back on the night of the accident\n\n"Turn the lamp down," Mira said.\n\n'
        f'The next summer\n\n{recovered}\n\n"Turn the lamp down," Mira said.\n',extension)
    ledger,biographies=simulate(analysis,mira,[
        claim(analysis,onset,'injury'),claim(analysis,recovered,'recovery'),
    ],{onset:change('scene',changes=['blocked_start']),recovered:change('none')})
    utterances=result['utterances']
    previous=deepcopy(utterances)
    assert 'story_time' not in cast_scene.projected(analysis,previous,{**ledger,'revision':4},biographies)
    report=cast_scene.projected(analysis,utterances,ledger,biographies)
    assert heard_changes(utterances,mira)==[{'initiation':'blocked_start'},{},{'initiation':'blocked_start'},{}]
    assert [(u['text'],u['cast']['speaker']) for u in utterances]==[
        (u['text'],u['cast']['speaker']) for u in previous]
    assert [row['kind'] for row in report['story_time']]==['named_time','relative_day','return']
    for witness in report['story_time']:
        block=analysis.blocks[witness['block']]
        assert block.role=='body' and witness['sha256']==digest(block.source.encode())
    assert report['story_time'][1]['reference_block']==report['story_time'][0]['block']


def test_standalone_cues_inside_quotations_and_adverbials_stay_in_the_scene(tmp_path):
    doc,analysis,_,_=setup_scene(tmp_path,
        '1909-02-15\n\nMira said, “The poll was taken at the harbor.\n\n'
        'On the night of the accident\n\nThree days before the accident\n\nBack in the present\n\n'
        'and none of the lamps went out.”\n\n'
        'Three days before the accident, Mira bought a lamp.\n\n'
        'On the night of the accident, Mira took it out again.\n\n'
        'Three days before the wedding\n\n"Keep well," Mira said.\n', 'txt')
    quoted={part['block'] for row in analysis.discovery['quotation_fragments'] for part in row['parts']}
    assert all(b.id in quoted for b in doc.blocks if b.source in (
        'On the night of the accident','Three days before the accident','Back in the present'))
    _,transitions=cast_timeline.source_time(analysis)
    assert [row['kind'] for row in transitions]==['calendar_day']


def test_source_duration_corrects_a_scene_local_model_reading(tmp_path):
    onset='For the next several days she stumbled at the beginning of her sentences, whenever she spoke.'
    recovered='By summer Mira’s jaw had healed and her measured speech was unbroken again.'
    _,analysis,result,mira=setup_scene(tmp_path,
        f'# On the night of the accident\n\n{onset}\n\n“Keep well,” Mira said.\n\n'
        '# Three days before the accident\n\n“Keep well,” Mira said.\n\n'
        '# Back on the night of the accident\n\n“Keep well,” Mira said.\n\n'
        f'# The next summer\n\n{recovered}\n\n“Keep well,” Mira said.\n')
    ledger,biographies=simulate(analysis,mira,[
        claim(analysis,onset,'onset'),claim(analysis,recovered,'recovery'),
    ],{onset:change('scene',changes=['hesitant_start','unsteady_pace','strained_voice']),
         recovered:change('none')})
    cast_scene.projected(analysis,result['utterances'],ledger,biographies)
    assert heard_changes(result['utterances'],mira)==[
        {'initiation':'blocked_start'},{},{'initiation':'blocked_start'},{}]
    onset_event=next(row for group in ledger['roles'][mira].values()
                     for row in group['events'] if row['claim']=='onset')
    assert onset_event['extent']=='continuing'
    assert onset_event['duration']['sha256']==cast_timeline.vocal_duration(onset)['sha256']
    assert [row['clears'] for group in ledger['roles'][mira].values()
            for row in group['events'] if row['claim']=='recovery']==[['initiation','pace']]


def test_a_finite_vocal_interval_reveals_the_earlier_direction_when_it_expires(tmp_path):
    hoarse='Mira’s voice was hoarse after the operation.'
    strained='Mira’s voice stayed strained for the next four days.'
    _,analysis,result,mira=setup_scene(tmp_path,
        f'# 1892-10-03\n\n{hoarse}\n\n“Keep well,” Mira said.\n\n'
        f'# 1892-10-04\n\n{strained}\n\n“Keep well,” Mira said.\n\n'
        '# 1892-10-08\n\n“Keep well,” Mira said.\n\n'
        '# 1892-10-06\n\n“Keep well,” Mira said.\n')
    ledger,biographies=simulate(analysis,mira,[
        claim(analysis,hoarse,'operation'),claim(analysis,strained,'strain'),
    ],{hoarse:change('continuing',changes=['hoarse_voice']),
         strained:change('scene',changes=['strained_voice'])})
    cast_scene.projected(analysis,result['utterances'],ledger,biographies)
    assert heard_changes(result['utterances'],mira)==[
        {'texture':'hoarse_voice'},{'texture':'strained_voice'},
        {'texture':'hoarse_voice'},{'texture':'strained_voice'}]


def test_a_duration_elsewhere_in_a_witness_does_not_prolong_the_delivery():
    for witness in (
        'For the next several days she worked in the library and once stammered.',
        'For the next four days she would travel. Her voice was hoarse.',
        'For the next four days she stammered only once.',
        'Mira remembered she was hoarse for the next four days.',
        'Mira’s throat was hoarse for the rest of the evening.',
        'Mira’s voice was never hoarse for the next four days.',
    ):
        assert cast_timeline.vocal_duration(witness) is None
    for length in ('few','couple of'):
        assert cast_timeline.vocal_duration(f'For the next {length} days she stammered.')['days'] is None


def test_ambiguous_recovery_does_not_end_an_active_condition():
    for witness in (
        'Mira hoped her speech was unbroken again.',
        'Nobody knew if Mira’s speech was unbroken again.',
        'Mira wished her voice was normal again.',
        'Mira’s voice was not normal again.',
    ):
        assert cast_scene.recovered_axes(witness)==[]


def test_same_words_same_actor_scoped_direction_and_explicit_recovery(tmp_path,monkeypatch):
    doc,analysis,result,mira=setup_scene(tmp_path,
        '# Before\n\n“Be careful,” Mira said.\n\n'
        '# Winter\n\nMira stumbled at the beginning of her sentences for the rest of the evening.\n\n'
        '“Be careful,” Mira said.\n\n“She has always done that,” Jon claimed.\n\n'
        '# Summer\n\nBy summer Mira’s speech was unbroken again.\n\n“Be careful,” Mira said.\n')
    onset='Mira stumbled at the beginning of her sentences for the rest of the evening.'
    recovered='By summer Mira’s speech was unbroken again.'
    claims=[claim(analysis,onset,'onset'),claim(analysis,recovered,'recovery'),
            claim(analysis,'She has always done that','rumor',basis='third_party_report',stance='claimed')]
    ledger,biographies=simulate(analysis,mira,claims,{
        onset:change('scene',changes=['blocked_start'],action='explain'),
        recovered:change('turn',changes=['quiet_projection'],action='reassure'),
    })
    state=cast_scene.projected(analysis,result['utterances'],ledger,biographies)
    scenes=[unit for unit in result['utterances'] if unit['cast']['speaker']==mira]
    assert len(scenes)==3 and len({unit['text'] for unit in scenes})==1
    assert state['scored_passages']==1 and state['events']==2
    assert [u['cast'].get('scene_score',{}).get('changes') for u in scenes]==[
        None, {'initiation':'blocked_start'},None]
    assert scenes[1]['cast']['scene_score']['claims']==['onset']
    assert scenes[1]['cast']['scene_score']['action']=='none'
    full_cast.annotate_performance(result,doc)
    monkeypatch.setattr(performance,'supports_prose_direction',lambda backend:True)
    performance.bind(result,{'profile':'x','runtime_revision':'pinned'},{
        'reference_sha256':'voice','transcript':'A fixed actor.'})
    words=[performance.request(unit)[0] for unit in scenes]
    assert len(set(words))==1
    assert performance.request(scenes[1])[1]['instruction']==cast_scene.CHANGES['blocked_start'][1]
    assert all('instruction' not in performance.request(unit)[1] for unit in (scenes[0],scenes[2]))


def test_single_turn_overlay_reveals_ongoing_delivery_and_cannot_cross_roles(tmp_path):
    doc,analysis,result,mira=setup_scene(tmp_path,
        'Mira’s throat stayed hoarse until the spring.\n\n'
        '“We have enough,” Mira said.\n\n'
        'On the next thing she said, Mira’s voice shook.\n\n'
        '“We have enough,” Mira said.\n\n'
        '“We have enough,” Jon said.\n\n'
        '“We have enough,” Mira said.\n\n'
        '# Spring\n\nMira’s throat recovered.\n\n“Good,” Mira said.\n')
    lasting='Mira’s throat stayed hoarse until the spring.'
    immediate='On the next thing she said, Mira’s voice shook.'
    recovered='Mira’s throat recovered.'
    claims=[claim(analysis,lasting,'start'),claim(analysis,immediate,'spike'),claim(analysis,recovered,'end')]
    ledger,biographies=simulate(analysis,mira,claims,{
        lasting:change('continuing',changes=['hoarse_voice']),
        immediate:change('turn',changes=['trembling_voice']),
        recovered:change('scene',clears=['texture']),
    })
    cast_scene.projected(analysis,result['utterances'],ledger,biographies)
    assert [u['cast'].get('scene_score',{}).get('changes') for u in result['utterances']
            if u['cast']['speaker']==mira]==[
        {'texture':'hoarse_voice'},{'texture':'trembling_voice'},{'texture':'hoarse_voice'},None]
    assert all('scene_score' not in unit['cast'] for unit in result['utterances']
               if unit['cast']['speaker']!=mira)


def test_manual_passage_instruction_and_exact_source_evidence(tmp_path):
    doc,analysis,result,mira=setup_scene(tmp_path,
        'Mira was hoarse.\n\n“Watch the lamps,” Mira said.\n')
    claims=[claim(analysis,'Mira was hoarse.','start')]
    ledger,biographies=simulate(analysis,mira,claims,{'Mira was hoarse.':change('scene',changes=['hoarse_voice'])})
    corrupt=deepcopy(ledger)
    row=next(iter(corrupt['roles'][mira].values()))
    row['events'][0]['anchor']['sha256']=key('changed')
    assert cast_scene.projected(analysis,result['utterances'],corrupt,biographies)['scored_passages']==0
    unit=next(u for u in result['utterances'] if u['cast']['speaker']==mira)
    result['policy']['document']={'performance':{'passage_instructions':{
        unit['sources'][0]:{'text':unit['text'],'instruction':'Speak with measured intent.'}}}}
    performance.annotate(result,doc,automatic_prose=True,context_version=3)
    cast_scene.projected(analysis,result['utterances'],ledger,biographies)
    full_cast.annotate_performance(result,doc)
    assert unit['performance_candidate']['instruction']=='Speak with measured intent.'
    assert unit['cast']['scene_score']['changes']=={'texture':'hoarse_voice'}
