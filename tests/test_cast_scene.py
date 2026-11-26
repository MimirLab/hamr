"""Source-linked scene direction is distinct from speaker identity and the spoken reading."""
from copy import deepcopy
import json

from audiobook import cast_scene, full_cast, performance
from audiobook.core import key
from audiobook.intake import inspect_source
from audiobook.planner import plan


def setup_scene(tmp_path, story):
    path=tmp_path/'scene.md'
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
