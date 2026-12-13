"""One source line can be spoken by several independently checked actors."""
from pathlib import Path

import pytest

from audiobook import jobs
from audiobook.cast_analysis import targets
from audiobook.cast_evidence import evidence_index
from audiobook.cast_mix import GROUP
from audiobook.core import RATE, Store, digest, loadjson
from audiobook.full_cast import Analysis, effective_voice
from audiobook.intake import inspect_source
from audiobook.planner import plan


@pytest.mark.parametrize('revision', [None,'faithful-69','faithful-70'])
def test_shared_words_cover_source_once_and_retain_named_actors(tmp_path,revision):
    source = tmp_path/'dialogue.txt'
    source.write_text(
        '“Ready,” Mira and Jon said together.\n\n'
        'Mira and Jon answered in unison, “At last.”\n\n'
        'Mira turned toward Jon. They both said yes.\n\n'
        '“Yes,” Mara Vale, Ada Reed, and Kai Lee said in unison.\n\n'
        'Mira and Jon said “yes” in turn.\n\n'
        '“Yes,” Mira said, and Jon nodded.\n\n'
        'They both said no.\n\n'
        '“A sentence continues here,\n\nMira and Jon both said yes. I wrote that.”',
        encoding='utf-8')
    doc = inspect_source(source)
    result = plan(doc,{'full_cast':{}},**({'rule_revision':revision} if revision else {}))
    units = result['utterances']
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-51')
    prepared = ''.join(''.join(unit['text'].split()) for unit in units if 'shared_take_of' not in unit)
    assert prepared==''.join(''.join(unit['text'].split()) for unit in old['utterances'])
    assert result['estimated_minutes']==old['estimated_minutes']
    acted = [unit for unit in units if unit['cast'].get('shared_dialogue')]
    assert [(line['text'],line['cast']['label'],GROUP in line) for line in acted]==[
        ('“Ready,”','Mira',True),('“Ready,”','Jon',True),
        ('“At last.”','Mira',True),('“At last.”','Jon',True),
        ('yes.','Mira',True),('yes.','Jon',True),
        ('“Yes,”','Mara Vale',True),('“Yes,”','Ada Reed',True),('“Yes,”','Kai Lee',True),
        ('“yes”','Mira',False),('“yes”','Jon',False),
    ]
    blocks = {block.id:block.source for block in doc.blocks}
    for unit in acted:
        evidence = unit['cast']['shared_dialogue']['witness']
        assert digest(blocks[evidence['block']][evidence['start']:evidence['end']].encode())==evidence['sha256']
    assert len({jobs.take_selection(unit) for unit in acted})==len(acted)
    assert len({unit['id'] for unit in units})==len(units)
    analysis = Analysis(doc,{},shared_speech=True)
    e = evidence_index(analysis)
    for label in ['Mira','Jon','Mara Vale','Ada Reed','Kai Lee']:
        role = next(key for key,value in analysis.roles.items() if value['label']==label)
        assert any(mark['speaker']==role and mark['basis']=='shared_reporting_clause'
                   for row,_ in e[role].values() for mark in row['speech'])
    assert not any('shared_dialogue' in row for row in targets(analysis))


def test_manual_ownership_overrides_the_shared_quote(tmp_path):
    source=tmp_path/'choice.md'
    text='“Ready,” Mira and Jon said together.'
    source.write_text(text,encoding='utf-8')
    doc=inspect_source(source)
    block=doc.blocks[0]
    proof=block.source[:8]
    result=plan(doc,{'full_cast':{'roles':{'fixed':{'label':'Reader'}},'spans':[
        {'block':block.id,'start':0,'end':len(proof),'speaker':'fixed',
         'expected_source_sha256':digest(proof.encode()),'reason':'The edition credits a solo reply.'},
    ]}})
    assert [(unit['text'],unit['cast']['label']) for unit in result['utterances']]==[
        ('“Ready,”','Reader'),('Mira and Jon said together.','Narrator')]
    assert not any(GROUP in unit for unit in result['utterances'])


@pytest.mark.parametrize('clause,shared_text',[
    ('Vale and Mr. Vale answered in unison, “We both heard it.”','“We both heard it.”'),
    ('“We both heard it,” Vale and Mr. Vale said in unison.','“We both heard it,”'),
    ('Vale and Mr. Vale both said yes.','yes.'),
])
def test_printed_shared_reply_blocks_an_affirmative_alias_decision(tmp_path,clause,shared_text):
    source = tmp_path/'two-voices.txt'
    source.write_text('“I saw the door,” said Vale.\n\n“Always,” said Mr. Vale.\n\n'+clause,
                      encoding='utf-8')
    doc = inspect_source(source)
    old = Analysis(doc,{},identity={},shared_speech=True,identity_revision=53)
    question, = old.discovery['identity_questions']
    saved = {question['id']:{'link':'yes'}}
    combined = Analysis(doc,{},identity=saved,shared_speech=True,identity_revision=53)
    assert len(combined.roles)==2
    assert not any('shared_dialogue' in row for row in combined.discovery['quotation_fragments'])

    current = Analysis(doc,{},identity=saved,shared_speech=True)
    assert current.discovery['identity_questions']==[]
    assert not current.discovery['identity_links']
    shared, = [row for row in current.discovery['quotation_fragments'] if 'shared_dialogue' in row]
    assert [current.roles[role]['label'] for role in shared['speakers']]==['Vale','Mr. Vale']
    planned = plan(doc,{'full_cast':True})
    assert [(row['text'],row['cast']['label']) for row in planned['utterances'] if GROUP in row]==[
        (shared_text,'Vale'),(shared_text,'Mr. Vale')]
    assert len({row['cast']['speaker'] for row in planned['utterances'] if GROUP in row})==2


def test_wrapped_and_adjacent_source_cues_in_pdf_and_prose(tmp_path):
    from test_pdf_quote_flow import quote_pdf

    pdf=tmp_path/'voices.pdf'
    pdf.write_bytes(quote_pdf('"Ready," Mira and Jon said together.',leading=34))
    planned=plan(inspect_source(pdf),{'full_cast':{}})
    assert [unit['cast']['label'] for unit in planned['utterances'] if GROUP in unit]==['Mira','Jon']
    source=tmp_path/'neighboring.txt'
    source.write_text('Mira and Jon waited at the gate.\n\n“Yes,” they both exclaimed.',encoding='utf-8')
    doc=inspect_source(source)
    planned=plan(doc,{'full_cast':{}})
    group=[unit for unit in planned['utterances'] if GROUP in unit]
    assert [unit['cast']['label'] for unit in group]==['Mira','Jon']
    subjects=group[0]['cast']['shared_dialogue']['subjects']
    assert all(subject['block']==doc.blocks[0].id for subject in subjects)


def test_authored_tei_group_and_unresolved_pointer(tmp_path):
    source=tmp_path/'scene.tei'
    source.write_text(
        '<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt>'
        '<title>At the harbor</title></titleStmt></fileDesc><profileDesc><particDesc><listPerson>'
        '<person xml:id="mira"><persName>Mira</persName></person>'
        '</listPerson></particDesc></profileDesc></teiHeader><text><body>'
        '<castList><castItem><role xml:id="jon">Jon</role></castItem></castList>'
        '<sp who="#mira #jon"><p>Yes.</p></sp>'
        '<p>The fog lifted. <said who="#mira #jon" direct="true">At last.</said></p>'
        '<sp who="#mira #missing"><p>No.</p></sp>'
        '</body></text></TEI>',encoding='utf-8')
    doc=inspect_source(source)
    result=plan(doc,{'full_cast':{}})
    actors=[(unit['text'],unit['cast']['label']) for unit in result['utterances'] if GROUP in unit]
    assert actors==[('Yes.','Mira'),('Yes.','Jon'),('At last.','Mira'),('At last.','Jon')]
    assert next(unit for unit in result['utterances'] if unit['text']=='No.')['cast']['label']=='Narrator'
    assert not any(GROUP in unit for unit in plan(doc,{'full_cast':{}},rule_revision='faithful-51')['utterances'])


@pytest.mark.parametrize(('mode','spoken','delay','confirmed'),[
    ('off','Mira and Jon shouted at once, “Get down!”',0,True),
    ('natural','Mira and Jon shouted at once, “Get down!”',1680,True),
    ('natural','Mira and Jon shouted at once, “Get down!”',360,'smaller'),
    ('natural','Mira and Jon shouted at once, “Get down!”',-1680,'reverse'),
    ('natural','Mira and Jon shouted at once, “Get down!”',-1680,'decoded_retry'),
    ('natural','Mira and Jon shouted at once, “Get down!”',0,'decoded_disagreement'),
    ('natural','Mira and Jon shouted at once, “Get down!”',0,None),
    ('natural','Mira and Jon shouted in unison, “Get down!”',0,True),
    ('natural','Mira and Jon shouted, “Get down!” in unison.',0,True),
])
def test_grouped_speech_publishes_once_and_retakes_only_one_actor(tmp_path,monkeypatch,mode,spoken,delay,confirmed):
    import numpy as np
    from audiobook import qa_cache
    from audiobook.backend import validate_pcm
    from audiobook.media import verify_audio_decode

    source=tmp_path/'Harbor.txt'
    source.write_text(f'{spoken}\n\nThe bell rang.',encoding='utf-8')
    # Exercise mixing and retakes with chosen actors. Automatic character
    # design is a separate stage and must not fall back to the clone bank.
    chosen={'Mira':'cast:peggy-hill','Jon':'cast:hal-9000'}
    roles={role['id']:chosen[role['label']]
           for role in plan(inspect_source(source),{'full_cast':{}})['full_cast']['roles']
           if role['label'] in chosen}
    store=Store(tmp_path/'state')
    job=store.get(jobs.create(store,source,voice='cast:james-burke',output=tmp_path,
                             policy={'full_cast':{'roles':roles}},mastering_mode=mode)['job'])
    job['backend']={'profile':'external','settings':{'device':'cpu'}}
    job['audio_gate']=False
    store.save(job)
    primary,secondary=[unit for unit in job['plan']['utterances'] if GROUP in unit]
    assert primary['performance_candidate']['id']!=secondary['performance_candidate']['id']
    calls=[]

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42,**kwargs):
            marker=voice['reference_sha256']
            calls.append((text,marker,seed))
            pads=1200 if marker==effective_voice(job,primary)['reference_sha256'] else 4800
            frequency = seed + (300 if confirmed is None and pads==4800 else 0)
            samples=(np.sin(np.arange(RATE)*frequency*2*np.pi/RATE)*10000).astype('<i2')
            return validate_pcm(bytes(pads*2)+samples.tobytes(),text)

    monkeypatch.setattr(jobs,'Engine',Engine)
    pair = ('python', ('one','two'), ['one','two']) if confirmed is not None else None
    monkeypatch.setattr(qa_cache,'independent_pair',lambda _:pair)
    checks = []
    decoded_rounds = 0

    def observe(_python,model,requests):
        nonlocal decoded_rounds
        checks.append(model)
        if len(requests)==1:
            disagree = confirmed=='decoded_disagreement' or confirmed=='decoded_retry' and not decoded_rounds
            if model=='two':
                decoded_rounds += 1
            return [{'text':'Get out!' if disagree and model=='two' else 'Get down!'}]
        decoded_rounds = 0
        assert len(requests)==8
        passing = {'smaller':{6},'reverse':{1}}.get(confirmed,set(range(8)))
        return [{'text':'Get down!' if index in passing or model=='two' else 'Get out!'}
                for index in range(len(requests))]

    monkeypatch.setattr(qa_cache,'recognize',observe)
    if confirmed is None:
        # No independent recognizer. Drop the second actor at the mixer,
        # preserving the length and an audible first voice.
        from audiobook import cast_mix
        from audiobook.core import Error
        with monkeypatch.context() as fault:
            fault.setattr(cast_mix,'mix',lambda tracks:tracks[0]())
            with pytest.raises(Error,match=secondary['id']) as missing:
                jobs.render(store,job['id'])
        assert missing.value.code=='mastering_mix_missing'
        assert '--no-synthesis' in missing.value.action
        assert store.get(job['id'])['status']=='failed'
    ready=jobs.render(store,job['id'],allow_synthesis=confirmed is not None)
    folder=Path(ready['output'])
    if confirmed is None:
        levels = loadjson(folder/'report.json')['mastering']['decoded_speech_levels']
        reply, = [r for r in levels['regions'] if r['kind']=='shared_reply']
        assert reply['mix_comparison']['result']=='consistent'
    companion=loadjson(folder/'companion.json')
    tracks=[row for row in companion['segments'] if GROUP in row]
    assert tracks[1]['audible_onset_sample']-tracks[0]['audible_onset_sample']==delay
    assert tracks[1]['start_sample']-tracks[0]['start_sample']==delay
    expected_batches = 3 if confirmed in ('decoded_retry','decoded_disagreement') else 2 if delay else 0
    assert checks==['one','two']*expected_batches
    if confirmed in ('decoded_retry','decoded_disagreement'):
        evidence=loadjson(folder/'report.json')['mastering']['take_levels']['shared_reply_timing']
        proof=next(iter(evidence.values()))
        assert proof['selected_candidate']==delay
        assert all(row['reason']=='decoded_word_disagreement' for row in proof['rejected_after_decode'])
        assert [row['candidate'] for row in proof['rejected_after_decode']]==(
            [1680] if delay else [1680,-1680])
    following = companion['segments'][companion['segments'].index(tracks[-1])+1]
    assert following['start_sample']==max(row['end_sample'] for row in tracks)+tracks[-1]['pause_samples']
    captions=(folder/'companion.vtt').read_text()
    def timestamp(samples):
        milliseconds=round(1000*samples/RATE)
        return f'00:00:{milliseconds//1000:02}.{milliseconds%1000:03}'
    first=timestamp(min(row['start_sample'] for row in tracks))
    last=timestamp(max(row['end_sample'] for row in tracks))
    assert f'{first} --> {last}\n“Get down!”' in captions
    assert captions.count('“Get down!”')==1
    decoded = verify_audio_decode(folder/'book.m4b',companion['samples'])
    assert abs(decoded['track_difference_from_timeline'])<=24
    assert decoded['samples'] in {decoded['track_samples'],(decoded['track_samples']+1023)//1024*1024}
    before=store.get(job['id'])['clips']
    jobs.repair(store,job['id'],retake=secondary['id'])
    assert jobs.render(store,job['id'])['status']=='ready'
    assert [uid for uid,clip in store.get(job['id'])['clips'].items() if before[uid]!=clip]==[secondary['id']]
    assert calls[-1]==(secondary['text'],effective_voice(job,secondary)['reference_sha256'],43)


def test_delayed_track_keeps_streaming_blocks_and_all_samples():
    from audiobook.cast_mix import delayed

    first, last = b'n'*(RATE*4), b'm'*80
    blocks = list(delayed(lambda: iter([first,last]),720))
    assert [len(block) for block in blocks]==[RATE*4,720*4+80]
    assert b''.join(blocks)==bytes(720*4)+first+last
