"""Story timing is distinct from synthesis padding and voice identity."""

import pytest

from audiobook.core import Block, Document, Error, RATE, Store, digest
from audiobook.intake import inspect_source
from audiobook.jobs import clip_key, create, repair
from audiobook.planner import plan


def test_real_source_roles_choose_different_pause_intents(tmp_path):
    source=tmp_path/'scene.tei'
    source.write_text('''<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><div>
      <head>The gate</head><sp who="#ada"><speaker>Ada</speaker><p>Wait.</p></sp>
      <stage>The gate rang.</stage>
      <p>“Keep close,” Mara whispered, “until the gate opens.”</p>
      <p>They crossed the road.</p></div><div><head>Daybreak</head><p>Light came.</p></div>
      </body></text></TEI>''')
    # Authored who targets must resolve; keep a declared local person.
    source.write_text(source.read_text().replace('<text>',
        '<teiHeader><profileDesc><particDesc><person xml:id="ada"><persName>Ada</persName>'
        '</person></particDesc></profileDesc></teiHeader><text>'))
    result=plan(inspect_source(source),{'full_cast':{}})
    units={u['text']:u for u in result['utterances']}
    assert units['Ada']['cast']['kind']=='speaker_label'
    assert units['Ada']['cadence']['kind']=='speaker_label'
    assert units['Wait.']['cadence']['kind']=='dialogue_to_narration'
    assert units['Mara whispered,']['cast']['kind']=='reporting_clause'
    assert units['“Keep close,”']['cadence']['kind']=='directed_reporting_clause'
    assert units['Mara whispered,']['cadence']['kind']=='directed_reporting_clause'
    assert units['“until the gate opens.”']['cadence']['kind']=='dialogue_to_narration'
    assert units['They crossed the road.']['cadence']['kind']=='short_chapter'
    assert units['Ada']['cadence']['target_samples']==units['Mara whispered,']['cadence']['target_samples']
    assert units['Wait.']['cadence']['target_samples']>units['Ada']['cadence']['target_samples']
    assert 'cadence' not in result['utterances'][-1]


def test_scene_break_overrides_dialogue_exchange_and_long_chapters_keep_their_pause():
    blocks=[Block('a','“Wait,” Ada said.',{}),Block('scene','* * *',{},role='scene_break'),
            Block('b','“Go,” Ben said.',{}),Block('long','The rain fell. '*40,{}),
            Block('new','Next morning',{},role='heading',chapter='Next')]
    result=plan(Document('The road','text','snapshot',blocks),{'full_cast':{}})
    scene=next(u for u in result['utterances'] if u['cadence']['kind']=='scene_break')
    assert scene['cadence']['target_samples']==scene['pause_samples']>=RATE//2
    chapter=next(u for u in result['utterances'] if u.get('cadence',{}).get('kind')=='chapter')
    assert chapter['cadence']['target_samples']==chapter['pause_samples']==RATE*3//2


def test_a_printed_pause_between_actors_survives_cadence_compilation():
    source = '“Wait.” -- “Go.”'
    roles = {'ada':'cast:james-burke','ben':'cast:cave-johnson'}
    spans = [{'block':'exchange','start':start,'end':end,'speaker':role,'reason':'Explicit actor',
              'expected_source_sha256':digest(source[start:end].encode())}
             for start,end,role in ((0,7,'ada'),(11,len(source),'ben'))]
    result = plan(Document('Pause','text','snapshot',[Block('exchange',source,{})]),
                  {'full_cast':{'roles':roles,'spans':spans}})
    first,second = result['utterances']
    assert (first['text'],second['text'])==('“Wait.”','“Go.”')
    assert first['cadence']['kind']=='dialogue_exchange'
    assert first['cadence']['target_samples']==first['authored_pause_samples']==RATE//2


def test_cadence_overrides_change_only_assembly_inputs(tmp_path):
    source=tmp_path/'conversation.txt'
    source.write_text('“Stay,” Ada said.\n\n“Why?” Ben asked.')
    store=Store(tmp_path/'state')
    created=create(store,source,voice='cast:james-burke',policy={'full_cast':{}})
    before=store.get(created['job'])
    keys=[clip_key(u,before) for u in before['plan']['utterances']]
    repair(store,before['id'],cast_policy={'cadence':{'reporting_clause':420}},expect_revision=1)
    after=store.get(before['id'])
    assert after['revision']==2
    assert after['plan']['plan_sha256']!=before['plan']['plan_sha256']
    assert keys==[clip_key(u,after) for u in after['plan']['utterances']]
    target=next(u['cadence']['target_samples'] for u in after['plan']['utterances']
                if u.get('cadence',{}).get('kind')=='reporting_clause')
    assert target==round(RATE*.420)
    for invalid in ({'invented':1},{'dialogue_exchange':-1},{'reporting_clause':True}):
        with pytest.raises(Error):
            plan(inspect_source(source),{'full_cast':{'cadence':invalid}})


def test_end_punctuation_distinguishes_hesitation_and_interruption():
    text='“Well…” Ada said. “No—” Ben shouted. “Wait?” Ada asked. “Yes,” Ben said.'
    result=plan(Document('The gate','text','snapshot',[Block('line',text,{})]),{'full_cast':{}})
    units=result['utterances']
    # Reporting words remain ordinary narration. Ellipsis intent survives a
    # narrator tag; an interruption only applies to directly adjacent dialogue.
    first=next(u for u in units if 'Well' in u['text'])
    assert first['cadence']['kind']=='hesitation'
    assert first['cadence']['target_samples']>RATE//2


@pytest.mark.parametrize(('opening','closing','mark','kind'),[
    ('“','”','--','interruption'),
    ('“','”','–','interruption'),
    ('“','”','—','interruption'),
    ('‘','’','--','interruption'),
    ('«','»','–','interruption'),
    ('"','"','-','dialogue_exchange'),
    ('“','”','…','hesitation'),
    ('“','”','.','dialogue_exchange'),
])
def test_a_printed_cutoff_has_the_same_pause_across_supported_dash_styles(opening,closing,mark,kind):
    left = f'{opening}We were about to{mark}{closing}'
    right = f'{opening}Wait.{closing}'
    source = left+' '+right
    spans = [{'block':'exchange','start':begin,'end':end,'speaker':speaker,'reason':'Explicit actor',
              'expected_source_sha256':digest(source[begin:end].encode())}
             for begin,end,speaker in ((0,len(left),'ada'),(len(left)+1,len(source),'ben'))]
    roles = {'ada':'cast:james-burke','ben':'cast:cave-johnson'}
    settings = {'full_cast':{'roles':roles,'spans':spans}}
    document = Document('Dialogue','text','snapshot',[Block('exchange',source,{})])
    old = plan(document,settings,rule_revision='faithful-169')
    current = plan(document,settings)
    prior,new = old['utterances'][0],current['utterances'][0]
    assert new['cadence']['kind']==kind
    assert new['cadence']['target_samples']==RATE*{'interruption':60,'dialogue_exchange':320,'hesitation':650}[kind]//1000
    assert prior['cadence']['kind']==('dialogue_exchange' if mark in ('--','–') else kind)
    assert [{key:value for key,value in u.items() if key!='cadence'} for u in old['utterances']]==[
        {key:value for key,value in u.items() if key not in ('cadence','source_parts')} for u in current['utterances']]
    assert {**old['full_cast'],'identity_revision':current['full_cast']['identity_revision']}==current['full_cast']
    assert [u['text'] for u in current['utterances']]==[left,right]


def test_delivery_change_has_its_own_timing_without_delaying_plain_exchange():
    from audiobook.cadence import annotate

    units=[{'id':str(i),'text':text,'chapter':'One','pause_samples':8400,'sources':['line'],
            'cast':{'speaker':speaker,'kind':'dialogue',**({'delivery':mode} if mode else {})}}
           for i,(text,speaker,mode) in enumerate([
               ('Wait.','a',None),('“Come here,”','b','whisper'),
               ('“Did you hear?”','c','whisper'),('“Yes.”','b','whisper')])]
    annotate({'policy':{'full_cast':{}},'utterances':units,'decisions':[]})
    assert units[0]['cadence']['kind']=='delivery_change'
    assert units[1]['cadence']['kind']=='dialogue_exchange'
    assert units[2]['cadence']['kind']=='question_response'
    assert units[0]['cadence']['target_samples']>units[1]['cadence']['target_samples']
    annotate({'policy':{'full_cast':{},'performance':'off'},'utterances':units,'decisions':[]})
    assert units[0]['cadence']['kind']=='dialogue_exchange'


def test_reporting_tag_belongs_to_its_own_turn_not_the_next_speaker():
    source='“Can you hear that?” Ada asked.\n\n“Stay behind me,” Ben whispered, “until the footsteps pass.”'
    document=Document('At the gate','text','snapshot',[
        Block('question',source.split('\n\n')[0],{}),Block('reply',source.split('\n\n')[1],{})])
    result=plan(document,{'full_cast':{}})
    units={u['text']:u for u in result['utterances']}
    question=units['“Can you hear that?”']
    tag=units['Ada asked.']
    reply=units['“Stay behind me,”']
    continuation=units['“until the footsteps pass.”']
    assert tag['cast']['reported_turns']==question['cast']['source_turns']
    assert tag['cast']['reported_turns']!=reply['cast']['source_turns']
    assert question['cadence']['kind']=='reporting_clause'
    assert tag['cadence']['kind']=='delivery_change'
    assert tag['cadence']['target_samples']==round(RATE*.45)
    assert reply['cadence']['kind']=='directed_reporting_clause'
    assert units['Ben whispered,']['cast']['reported_turns']==continuation['cast']['source_turns']


@pytest.mark.parametrize('case',['plain','room_tone','authored_pause','directed','chapter_boundary'])
def test_short_reporting_gap_trims_only_surplus_digital_silence(tmp_path,case):
    import numpy as np

    from audiobook import mastering_continuity as continuity

    doc=Document('The gate','text','snapshot',[Block('quote','“Wait,” Ada said.',{})])
    job={'document':doc.json(),'plan':plan(doc,{'full_cast':{}})}
    quote,tag=job['plan']['utterances']
    assert quote['cadence']['kind']=='reporting_clause'
    if case=='authored_pause':
        quote['authored_pause_samples']=quote['cadence']['target_samples']
    elif case=='directed':
        quote['performance_candidate']={'recipe':'whisper'}
    elif case=='chapter_boundary':
        tag['chapter']='Another chapter'
    spoken=np.full(RATE//2,1800,dtype='<i2')
    weak_tail=np.full(RATE*30//1000,8,dtype='<i2')
    margin=np.full(RATE*285//1000,1 if case=='room_tone' else 0,dtype='<i2')
    raw=np.concatenate((spoken,weak_tail,margin))
    takes=[]
    receipts=[]
    edges={}
    for unit,signals in ((quote,raw),(tag,spoken)):
        path=tmp_path/unit['id']
        path.write_bytes(signals.tobytes())
        takes.append((path,unit['pause_samples']))
        receipts.append({'samples':len(signals),'sha256':unit['id']})
        edges[unit['id']]=continuity.observe_cast_edges(path,len(signals))
    edits=continuity.cast_boundaries([quote,tag],receipts,[{},{}],edges,job=job)
    changed=edits.get(quote['id'],{})
    assert changed.get('pause_samples')==0
    if case!='plain':
        assert 'cadence_quiet_trim_samples' not in changed
        assert 'trim_trailing_samples' not in changed
        return
    removed=RATE*95//1000
    assert changed['trim_trailing_samples']==changed['cadence_quiet_trim_samples']==removed
    assert changed['existing_quiet_samples']==changed['target_pause_samples']==RATE*220//1000
    assert not raw[-removed:].any()
    assembled=b''.join(continuity.render(takes,[quote,tag],edits))
    decoded=np.rint(np.frombuffer(assembled,dtype='<f4')*32768).astype('<i2')
    closing=np.zeros(tag['pause_samples'],dtype='<i2')
    assert np.array_equal(decoded,np.concatenate((raw[:-removed],spoken,closing)))
    assert np.array_equal(decoded[:len(spoken)+len(weak_tail)],np.concatenate((spoken,weak_tail)))


@pytest.mark.parametrize(('continuation','cue'),[
    ('The chain snapped against the stone.', 'The chain snapped'),
    ('Without warning, the horses bolted.', 'Without warning'),
    ('A shot rang out.', 'A shot rang out'),
    ('The pane had shattered before he spoke.', None),
    ('The door slammed after ten minutes of silence.', None),
    ('If the rope snapped, we would fall.', None),
    ('Later, the pane shattered.', None),
    ('She pictured another accident.', None),
])
def test_immediate_action_refines_only_the_owned_narrator_handoff(continuation,cue):
    from audiobook import mastering_continuity

    doc=Document('The gate','text','snapshot',[
        Block('quote','“Stay behind me,” Ben whispered.',{}),
        Block('following',continuation,{})])
    result=plan(doc,{'full_cast':{}})
    job={'document':doc.json(),'plan':result}
    units=result['utterances']
    quote,tag,action=units
    assert tag['cadence']['kind']=='paragraph'
    fake_takes=[{'samples':RATE*2,'sha256':unit['id']} for unit in units]
    levels=[{'voice_identity':unit['cast']['speaker']} for unit in units]
    leading=240
    trailing=1920
    edges={unit['id']:{'leading':leading,'trailing':trailing,
                      'strict_leading':leading,'strict_trailing':trailing} for unit in units}
    edits=mastering_continuity.cast_boundaries(units,fake_takes,levels,edges,job=job)
    edited=edits[tag['id']]
    expected_target=(285 if cue else 350)*RATE//1000
    assert edited['target_pause_samples']==expected_target
    assert edited['pause_samples']==expected_target-leading-trailing
    if cue:
        assert edited['cadence_kind']=='immediate_action'
        witness=edited['cadence_evidence']
        assert witness['block']=='following'
        assert continuation[witness['start']:witness['end']]==cue
        assert witness['sha256']==digest(cue.encode())
        from audiobook.cadence import immediate_handoffs

        for protected in ({'authored_pause_samples':2400},{'pause_samples':RATE},
                          {'cadence':{**tag['cadence'],'kind':'scene_break'}}):
            assert not list(immediate_handoffs(job,[[quote],[{**tag,**protected}],[action]]))
        assert not list(immediate_handoffs(job,[[{**quote,'cast':{}}],[tag],[action]]))
    else:
        assert edited['cadence_kind']=='paragraph'
        assert 'cadence_evidence' not in edited
