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
