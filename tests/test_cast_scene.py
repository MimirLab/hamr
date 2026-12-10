"""Source-linked scene direction is distinct from speaker identity and the spoken reading."""
from copy import deepcopy
import json
import pytest

from audiobook import cast_scene, cast_timeline, cuda_speech, full_cast, performance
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
            return {slot:{'witness':'w1',**choices[entry['observation']]}
                    for slot,entry in request['observations'].items()},{}
    biography={'claims':claims}
    cast_scene.complete(Model,[(role,biography)],analysis,led,lambda _stage:None)
    return led,{role:biography}


def change(extent, changes=(), clears=(), action='none'):
    return {'extent':extent,'changes':list(changes),'clears':list(clears),'action':action}


def heard_changes(utterances, role):
    return [row['cast'].get('scene_score',{}).get('changes',{})
            for row in utterances if row['cast']['speaker']==role]


@pytest.mark.parametrize(('witness','interruption','dialogue','speaker','expected'),[
    ('Mira Reed warned Ben that the upper rail had come loose.','','Take the lower rail. Keep one hand free.','Mira Reed',True),
    ('Mira Reed cautioned Ben that the bridge could collapse.','','Avoid the bridge. Use the path.','Mira Reed',True),
    ('Mira Reed warned Ben that the upper rail had come loose.','','Take the torch.','Mira Reed',False),
    ('Mira Reed warned Ben that the upper rail had come loose.','','The lower rail feels firmer.','Mira Reed',False),
    ('Mira Reed warned Ben that the upper rail had come loose.','','Take the lower rail.','Ben',False),
    ('Mira Reed warned Ben that the upper rail had come loose.','\n\n# The next morning','Take the lower rail.','Mira Reed',False),
    ('Mira Reed warned Ben that the upper rail had come loose.','\n\nBen checked the gate.','Take the lower rail.','Mira Reed',False),
    ('“Mira Reed warned Ben that the upper rail had come loose.”','','Take the lower rail.','Mira Reed',False),
])
def test_printed_warning_reaches_only_its_speakers_adjacent_precaution(
        tmp_path,witness,interruption,dialogue,speaker,expected):
    source = tmp_path/'warning.md'
    source.write_text(f'{witness}{interruption}\n\n“{dialogue}” {speaker} said.\n\n'
                      '“Tell me when the last person is through,” Mira Reed said.\n',encoding='utf-8')
    doc = inspect_source(source)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-331')
    result = plan(doc,{'full_cast':{}})
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in old['utterances']]
    directed = [u for u in result['utterances'] if u['cast'].get('scene_score',{}).get('action')=='warn']
    if expected:
        unit, = directed
        assert dialogue in unit['text']
        cue = unit['cast']['scene_score']['source_warning']
        block = next(b for b in doc.blocks if b.id==cue['block'])
        assert block.source[cue['start']:cue['end']]==witness
        candidate = unit['performance_candidate']
        assert candidate['instruction']==cast_scene.action_direction('warn',{},breeze=True)
        assert candidate['synthesis']==unit['text']
    else:
        assert not directed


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


def test_gruff_reporting_only_scores_the_exact_quote_in_a_shared_turn(tmp_path):
    story = ('“We can leave soon,” Mira said.\n\n'
             'Mira swallowed. “Put the lantern out,” Mira said gruffly. “Pack the maps now.”\n\n'
             '“He spoke gruffly in the story,” Mira said.\n')
    doc,analysis,current,mira = setup_scene(tmp_path,story)
    legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-356')
    def reading(result):
        return [(unit['id'],unit['text'],unit['cast']['speaker'],unit['cast']['reading_parts'])
                for unit in result['utterances']]
    assert reading(current)==reading(legacy)
    assert current['full_cast']['quotation_fragments']==legacy['full_cast']['quotation_fragments']
    quote, = [u for u in current['utterances'] if 'gruff_voice' in
              u['cast'].get('scene_score',{}).get('changes',{}).values()]
    next_quote, = [u for u in current['utterances'] if 'Pack the maps now' in u['text']]
    assert quote['cast']['speaker']==next_quote['cast']['speaker']==mira
    assert quote['cast']['source_turns']==next_quote['cast']['source_turns']
    witness, = quote['cast']['scene_score']['source_reports']
    assert analysis.blocks[witness['block']].source[witness['start']:witness['end']]=='Mira said gruffly.'
    assert all('scene_score' not in unit['cast'] for unit in legacy['utterances'])

    runtime,package = cuda_speech.official_package()
    backend = {'profile':cuda_speech.PROFILE,'adapter':cuda_speech.ADAPTER,
               'runtime_revision':runtime['revision'],'model_sha256':key(package),
               'settings':{'device':'cuda','parallel':1}}
    voice = {'reference_sha256':'a'*64,'transcript':'A pinned voice reference.'}
    original = quote['text']
    unpinned = deepcopy(current)
    assert performance.bind(unpinned,{**backend,'model_sha256':'0'*64},voice,voices={mira:voice})
    assert all('performance' not in unit for unit in unpinned['utterances'])
    assert performance.bind(current,backend,voice,voices={mira:voice})
    spoken,options = performance.request(quote)
    assert spoken==original
    assert options['instruction']==cast_scene.CHANGES['gruff_voice'][1]
    assert 'performance' not in next_quote


@pytest.mark.parametrize(('between','second','expect_directed'),[
    ('She sobbed.','Mira called.',True),
    ('She sobbed.','Ben called.',False),
    ('Ben sobbed.','Mira called.',False),
    ('She sobbed. Ben opened the door.','Mira called.',False),
])
def test_an_interposed_sob_only_directs_matching_verified_quotes(tmp_path,between,second,expect_directed):
    story = f'Mira shouted, “Help!” {between} “Please!” {second} “Then it’s settled,” said Mira.'
    doc,analysis,current,mira = setup_scene(tmp_path,story)
    legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-357')
    assert current['full_cast']['quotation_fragments']==legacy['full_cast']['quotation_fragments']
    # Capturing a separate sob can split the narrator's report at the action.
    # Guard every source word's owner rather than the old render boundaries.
    blocks={block.id:block.source for block in doc.blocks}
    def word_owners(value):
        owners={}
        for unit in value['utterances']:
            for part in unit['cast']['reading_parts']:
                for offset in range(part['start'],part['end']):
                    if blocks[part['block']][offset].isalnum():
                        address=part['block'],offset
                        owner=unit['cast']['speaker']
                        assert owners.get(address,owner)==owner
                        owners[address]=owner
        return owners
    assert word_owners(current)==word_owners(legacy)
    assert ''.join(''.join(u['text'].split()) for u in current['utterances'])==''.join(
        ''.join(u['text'].split()) for u in legacy['utterances'])
    if between=='She sobbed. Ben opened the door.':
        action,=[a for u in current['utterances'] for a in u.get('reactions_after',())]
        assert (action['speaker'],action['kind'])==(mira,'sob')
        assert action['execution_state'] in ('awaiting_mapping','awaiting_qualification')
    assert all('scene_score' not in unit['cast'] for unit in legacy['utterances'])
    directed = [u for u in current['utterances'] if u['cast'].get('scene_score')]
    if not expect_directed:
        assert not directed
        return
    assert [u['text'] for u in directed]==['“Help!”','“Please!”']
    assert all(u['cast']['speaker']==mira for u in directed)
    assert directed[0]['cast']['source_turns']!=directed[1]['cast']['source_turns']
    witnesses = [u['cast']['scene_score']['source_reports'] for u in directed]
    assert witnesses[0]==witnesses[1]
    report, = witnesses[0]
    assert analysis.blocks[report['block']].source[report['start']:report['end']]=='She sobbed.'
    for unit in directed:
        candidate = unit['performance_candidate']
        assert candidate['instruction'].endswith(cast_scene.CHANGES['sobbing_voice'][1])
        assert candidate['neutral']==unit['text']


def test_witnessed_outcries_direct_only_their_owned_dialogue(tmp_path):
    story = (
        '“We can leave soon,” Mira said.\n\n'
        '“Hello,” said Ellis.\n\n'
        'First, it was Rowan questioning her plan—“Could we wait?” '
        'Or Ellis saying they should close the windows; “Is it getting cold?” '
        'Mira had had enough by then. She’d exploded—“I want this finished!”\n\n'
        '“Get back!” Mira shrieked. “It will open,” Mira said.\n\n'
        '“Here is the key,” Mira said. Ellis shrieked when the window opened.\n')
    doc, analysis, current, mira = setup_scene(tmp_path, story)
    legacy = plan(doc, {'full_cast': {}}, rule_revision='faithful-541')
    assert current['full_cast']['quotation_fragments'] == legacy['full_cast']['quotation_fragments']
    assert [(u['text'], u['cast']['speaker'], u['cast']['reading_parts']) for u in current['utterances']] == [
        (u['text'], u['cast']['speaker'], u['cast']['reading_parts']) for u in legacy['utterances']]
    directed = [unit for unit in current['utterances'] if unit['cast'].get('scene_score')]
    assert [unit['text'] for unit in directed] == ['“I want this finished!”', '“Get back!”']
    expected = ['Mira had had enough by then. She’d exploded—', 'Mira shrieked']
    for unit, text in zip(directed, expected, strict=True):
        score = unit['cast']['scene_score']
        assert unit['cast']['speaker'] == mira
        assert score['changes'] == {'projection': 'forceful_projection'}
        witness, = score['source_reports']
        assert analysis.blocks[witness['block']].source[witness['start']:witness['end']] == text
    assert all('scene_score' not in unit['cast'] for unit in legacy['utterances'])

    runtime, package = cuda_speech.official_package()
    backend = {'profile': cuda_speech.PROFILE, 'adapter': cuda_speech.ADAPTER,
               'runtime_revision': runtime['revision'], 'model_sha256': key(package),
               'settings': {'device': 'cuda', 'parallel': 1}}
    voice = {'reference_sha256': 'a'*64, 'transcript': 'A pinned voice reference.'}
    assert performance.bind(current, backend, voice, voices={mira: voice})
    for unit in directed:
        spoken, options = performance.request(unit)
        assert spoken == unit['text']
        assert options['instruction'] == cast_scene.CHANGES['forceful_projection'][1]


def test_narrated_shriek_by_another_actor_does_not_direct_the_quote(tmp_path):
    story = ('“You heard me,” Mira said.\n\n'
             '“I see it,” Mira replied. Ellis shrieked. “Where is it?” Mira asked.')
    _, _, current, _ = setup_scene(tmp_path, story)
    assert all('scene_score' not in unit['cast'] for unit in current['utterances'])


@pytest.mark.parametrize(('condition','change'), [
    ('Mira was still hyperventilating.', 'hyperventilating_breath'),
    ('Mira was still out of breath.', 'labored_breath'),
    ('Mira was still panting.', 'labored_breath'),
    ('Nora was still hyperventilating.', None),
    ('Mira was no longer hyperventilating.', None),
    ('Mira remembered that Nora was hyperventilating.', None),
])
def test_named_breathlessness_activates_only_matching_gasped_quotes(tmp_path, condition, change):
    story = ('“We can leave soon,” Mira said.\n\n'
             '“I heard you,” Nora said.\n\n'
             f'{condition}\n\n'
             '“Okay,” she gasped, “calm down, everyone!” said Mira.\n\n'
             '“We have time,” Mira said.')
    doc, analysis, current, mira = setup_scene(tmp_path, story)
    previous = plan(doc, {'full_cast':{}}, rule_revision='faithful-542')
    assert [(q['parts'],q['speaker']) for q in current['full_cast']['quotation_fragments']] == [
        (q['parts'],q['speaker']) for q in previous['full_cast']['quotation_fragments']]
    assert [(u['text'],u['cast']['speaker'],u['cast']['reading_parts']) for u in current['utterances']] == [
        (u['text'],u['cast']['speaker'],u['cast']['reading_parts']) for u in previous['utterances']]
    directed = [u for u in current['utterances'] if
                u['cast'].get('scene_score',{}).get('changes',{}).get('breath')
                in ('labored_breath', 'hyperventilating_breath')]
    if change is None:
        assert not directed
        return
    assert [u['text'] for u in directed] == ['“Okay,”', '“calm down, everyone!”']
    for unit in directed:
        assert unit['cast']['scene_score']['changes']['breath'] == change
        witnesses = unit['cast']['scene_score']['source_reports']
        assert [analysis.blocks[w['block']].source[w['start']:w['end']].strip() for w in witnesses] == [
            condition, 'she gasped,']
    runtime, package = cuda_speech.official_package()
    backend = {'profile':cuda_speech.PROFILE,'adapter':cuda_speech.ADAPTER,
               'runtime_revision':runtime['revision'],'model_sha256':key(package),
               'settings':{'device':'cuda','parallel':1}}
    voice = {'reference_sha256':'a'*64,'transcript':'A pinned voice reference.'}
    assert performance.bind(current, backend, voice, voices={mira:voice})
    for unit in directed:
        speech, options = performance.request(unit)
        assert speech == unit['text']
        assert cast_scene.SOURCE_DIRECTIONS[change][1] in options['instruction']
        if change == 'hyperventilating_breath':
            assert options['instruction'] == cast_scene.HYPERVENTILATING_BREATH
    if change == 'hyperventilating_breath':
        historical = plan(doc, {'full_cast':{}}, rule_revision='faithful-545')
        assert all(u['cast'].get('scene_score',{}).get('changes',{}).get('breath') != change
                   for u in historical['utterances'])


@pytest.mark.parametrize(('report','sob','second','expected'),[
    ('All Mira felt from him was sheer terror. She could see it on his face.','He sobbed.','Ben',True),
    ('All Mira sensed from Ben was raw panic.','Ben sobbed.','Ben',True),
    ('Mira felt sheer terror herself.','He sobbed.','Ben',False),
    ('All Mira felt from Jon was sheer terror.','Ben sobbed.','Ben',False),
    ('All Mira felt from her was sheer terror.','He sobbed.','Ben',False),
    ('All Mira felt from him was sheer terror. She could see it on her face.','He sobbed.','Ben',False),
    ('All Mira felt from him was sheer terror.','He sobbed.','Jon',False),
])
def test_exact_terror_is_directed_at_the_actor_pleading_through_sobs(report,sob,second,expected):
    from audiobook import cast_analysis
    from audiobook.core import Block, Document
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    words = ('“Help me!”','“Please!”')
    body = f'{report} {words[0]} {sob} {words[1]}'
    doc = Document('The gate','text','terror-test',[
        Block('intro','“It’s open,” said Ben. “I can see it,” said Jon.',{}),Block('body',body,{})])
    discovery = full_cast.Analysis(doc,{},identity_revision=for_rules(RULES),shared_speech=True)
    roles = {row['label']:role for role,row in discovery.roles.items()}
    targets = [row for row in cast_analysis.targets(discovery) if row['parts'][0]['block']=='body']
    decisions = {row['id']:{'parts':row['proof'],'request_sha256':'review','speaker':roles[role]}
                 for row,role in zip(targets,('Ben',second),strict=True)}
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,
               'identity':{},'decisions':decisions,'oversized':[],
               'runs':[{'request_sha256':'review','targets':list(decisions),'source':[
                   {'block':'body','start':0,'end':len(body),'visible_sha256':digest(body.encode())}]}]}
    policy = {'full_cast':{'analysis':{**receipt,'sha256':key(receipt)}}}
    before = plan(doc,policy,rule_revision='faithful-362')
    current = plan(doc,policy)
    assert before['full_cast']['quotation_fragments']==current['full_cast']['quotation_fragments']
    assert [(unit['text'],unit['cast']['speaker']) for unit in before['utterances']]==[
        (unit['text'],unit['cast']['speaker']) for unit in current['utterances']]
    directed = [unit for unit in current['utterances'] if unit['cast'].get('scene_score',{}).get('source_terror')]
    assert [unit['text'] for unit in directed]==(list(words) if expected else [])
    for unit in directed:
        assert unit['cast']['speaker']==roles['Ben']
        part = unit['cast']['scene_score']['source_terror']
        assert body[part['start']:part['end']].rstrip()==report
        assert unit['performance_candidate']['instruction']==cast_scene.TERROR_PLEA
        assert unit['performance_candidate']['synthesis']==unit['text']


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
