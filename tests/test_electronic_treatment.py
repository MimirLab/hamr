"""Exercise electronic display playback through the ordinary book workflow."""
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from audiobook import electronic_treatment, full_cast, jobs, passage_audition, preview_compare, qa
from audiobook.backend import validate_pcm
from audiobook.cast_displays import ROLE
from audiobook.core import Error, RATE, Store, digest, key, loadjson
from audiobook.intake import inspect_source
from test_listening_findings import matching_observations


EFFECT = {'ring_hz':38,'ring_mix':.16,'delay_ms':0,'delay_mix':0}


def test_display_effect_survives_repair_preview_qa_and_publication(tmp_path, monkeypatch):
    source = tmp_path/'book.txt'
    source.write_text('Mira stepped back.\n\nSystem status ready.\n', encoding='utf-8')
    document = inspect_source(source)
    display = document.blocks[-1]
    span = {'block':display.id,'start':0,'end':len(display.source),
            'expected_source_sha256':digest(display.source.encode()),'reason':'Printed status display'}
    store = Store(tmp_path/'state')
    output = tmp_path/'books'
    output.mkdir()
    recipe = {'source_sha256':document.source_sha256,'roles':{
        ROLE:{'label':'Game Interface','voice':'cast:hal-9000','displayed_spans':[span]}}}
    jid = jobs.create(store,source,voice='cast:james-burke',output=output,policy={'full_cast':recipe})['job']
    job = store.get(jid)
    job.update(backend={'fixture':'transport-only control','settings':{}},audio_gate=True)
    store.save(job)
    raw_samples = (9000*np.sin(np.arange(RATE)*2*np.pi*223/RATE)).astype('<i2')
    raw = raw_samples.tobytes()
    calls = []

    class Engine:
        def __init__(self,*args):
            pass

        def __enter__(self):
            return self

        def __exit__(self,*args):
            pass

        def speech(self,text,voice,**options):
            calls.append(text)
            data,receipt = validate_pcm(raw)
            request = {'fields':{'text':text},'reference_audio_sha256':voice['reference_sha256']}
            return data,{**receipt,'request':request,'request_sha256':key(request),'actual_device':'CPU'}

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(preview_compare,'Engine',Engine)
    matching_observations(monkeypatch)
    assert jobs.render(store,jid)['status']=='needs_review'
    dry = store.get(jid)
    system, = (unit for unit in dry['plan']['utterances'] if unit['cast']['speaker']==ROLE)
    narrator, = (unit for unit in dry['plan']['utterances'] if unit['cast']['speaker']=='narrator')
    archive = preview_compare.audition(store,dry,system,{'dry':{}})
    recipe = full_cast.export_assignments(dry)
    treated_recipe = deepcopy(recipe)
    treated_recipe['roles'][ROLE]['electronic_effect'] = EFFECT

    def forbid_replan(*args,**kwargs):
        pytest.fail('An electronic treatment edit rebuilt the reviewed reading.')

    monkeypatch.setattr(jobs,'plan',forbid_replan)
    jobs.repair(store,jid,cast_policy=treated_recipe)
    wet = store.get(jid)
    system_wet, = (unit for unit in wet['plan']['utterances'] if unit['id']==system['id'])
    assert wet['plan']['full_cast']['quotation_fragments']==dry['plan']['full_cast']['quotation_fragments']
    assert [(u['id'],u['text'],u['cast']['reading_parts']) for u in wet['plan']['utterances']]==[
        (u['id'],u['text'],u['cast']['reading_parts']) for u in dry['plan']['utterances']]
    assert full_cast.export_assignments(wet)['roles'][ROLE]['electronic_effect']==EFFECT
    assert wet['clips']=={narrator['id']:dry['clips'][narrator['id']]}
    current_clip = jobs.clip_key(system_wet,wet)
    assert current_clip!=jobs.clip_key(system,dry)
    with pytest.raises(Error,match='different source passage'):
        passage_audition.adopt(store,jid,Path(archive['manifest']),'dry',expect_revision=wet['revision'])

    rendered,receipt,reused = jobs.preview_take(store,wet,system_wet,current_clip)
    assert not reused
    values = np.frombuffer(rendered,dtype='<i2')
    assert values[6000]==round(raw_samples[6000]*(1-2*EFFECT['ring_mix']))
    assert receipt['raw_pcm_sha256']==digest(raw) and receipt['sha256']==digest(rendered)!=digest(raw)
    assert len(rendered)==len(raw)
    comparison = preview_compare.audition(store,wet,system_wet,{'alternative':{'seed':43}})
    alternative, = loadjson(Path(comparison['manifest']))['takes']
    assert alternative['receipt']['sha256']==receipt['sha256']
    assert electronic_treatment.matches(system_wet,alternative['receipt'])

    calls.clear()
    assert jobs.render(store,jid)['status']=='needs_review'
    assert calls==[system_wet['text']]
    cached = store.get(jid)
    assert jobs.preview_take(store,cached,system_wet,current_clip)[::2]==(rendered,True)
    result = qa.check(store,jid,Path('/unused'),Path('/unused'),require_review=True)
    report = loadjson(Path(result['report']))
    assert next(row for row in report['rows'] if row['utterance']==system['id'])['pcm_sha256']==digest(rendered)
    revised = store.get(jid)
    adopted = passage_audition.adopt(store,jid,Path(comparison['manifest']),'alternative',
                                     expect_revision=revised['revision'])
    adopted_key = adopted['adopted_audition']['clip_key']
    qa.check(store,jid,Path('/unused'),Path('/unused'),require_review=True)
    assert jobs.render(store,jid,allow_synthesis=False)['status']=='ready'
    current = store.get(jid)
    publication = loadjson(jobs.final_path(current)/'report.json')
    assert publication['electronic_treatments']==[
        {'utterance':system['id'],'clip_key':adopted_key,'pcm_sha256':digest(rendered),
         'raw_pcm_sha256':digest(raw),'revision':1,'recipe':EFFECT}]
    assert jobs.verify_publication(jobs.final_path(current),current)

    jobs.repair(store,jid,cast_policy=recipe)
    restored = store.get(jid)
    original, = (unit for unit in restored['plan']['utterances'] if unit['id']==system['id'])
    assert jobs.clip_key(original,restored)==dry['clips'][system['id']]
    assert not electronic_treatment.for_unit(original)
    assert not restored['audition_selections']


@pytest.mark.parametrize('bad',[
    {'ring_hz':True}, {'ring_mix':1.1}, {'delay_mix':.2}, {'ring_hz':float('nan')},
    {'ring_mix':.9,'delay_ms':5,'delay_mix':.2},
])
def test_invalid_electronic_recipes_are_rejected(bad):
    with pytest.raises(Error) as error:
        electronic_treatment.checked_recipe({**EFFECT,**bad})
    assert error.value.code=='cast_electronic_effect'
