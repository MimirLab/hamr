"""Exercise electronic display playback through the ordinary book workflow."""
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest

from audiobook import electronic_treatment, full_cast, jobs, passage_audition, preview_compare, qa
from audiobook.backend import validate_pcm
from audiobook.cast_displays import ROLE
from audiobook.core import Error, RATE, Store, digest, key, loadjson, writejson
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

    dry_receipt = store.root/'clips'/dry['clips'][system['id']]/'receipt.json'
    before = loadjson(dry_receipt)
    writejson(dry_receipt,{**before,'electronic_effect':EFFECT})
    assert jobs.treated_from_dry(store,wet,system_wet) is None
    writejson(dry_receipt,before)
    calls.clear()
    rendered,receipt,reused = jobs.preview_take(store,wet,system_wet,current_clip)
    assert not reused
    assert calls==[]
    assert receipt['raw_clip_key']==dry['clips'][system['id']]
    values = np.frombuffer(rendered,dtype='<i2')
    assert values[6000]==round(raw_samples[6000]*(1-2*EFFECT['ring_mix']))
    assert receipt['raw_pcm_sha256']==digest(raw) and receipt['sha256']==digest(rendered)!=digest(raw)
    assert len(rendered)==len(raw)
    comparison = preview_compare.audition(store,wet,system_wet,{'exact':{},'alternative':{'seed':43}})
    exact,alternative = loadjson(Path(comparison['manifest']))['takes']
    assert exact['receipt']['raw_clip_key']==dry['clips'][system['id']]
    assert len(calls)==1
    assert alternative['receipt']['sha256']==receipt['sha256']
    assert electronic_treatment.matches(system_wet,alternative['receipt'])

    calls.clear()
    assert jobs.render(store,jid,allow_synthesis=False)['status']=='needs_review'
    assert calls==[]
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

    fresh_recipe = deepcopy(treated_recipe)
    fresh_recipe['roles'][ROLE]['voice'] = 'cast:brock-samson'
    jobs.repair(store,jid,cast_policy=fresh_recipe)
    commit = jobs.commit_clip

    def stop_after_dry(store,scratch,clip,data,receipt):
        if 'electronic_effect' in receipt:
            raise KeyboardInterrupt
        commit(store,scratch,clip,data,receipt)

    with monkeypatch.context() as changes:
        changes.setattr(jobs,'commit_clip',stop_after_dry)
        with pytest.raises(KeyboardInterrupt):
            jobs.render(store,jid)
    fresh = store.get(jid)
    assert fresh['status']=='paused'
    displayed = next(unit for unit in fresh['plan']['utterances'] if unit['id']==system['id'])
    dry_key = jobs.speech_clip_key(displayed,fresh,dry=True)
    assert jobs.valid_clip(store,dry_key)['sha256']==digest(raw)
    assert str(store.root/'clips'/dry_key) not in jobs.cleanup(store)['candidates']
    another_effect = deepcopy(fresh_recipe)
    another_effect['roles'][ROLE]['electronic_effect']['ring_mix'] = .24
    jobs.repair(store,jid,cast_policy=another_effect)
    calls.clear()
    assert jobs.render(store,jid,allow_synthesis=False)['status']=='needs_review'
    changed = store.get(jid)
    new_receipt = jobs.valid_clip(store,changed['clips'][system['id']])
    assert calls==[]
    assert new_receipt['raw_clip_key']==dry_key and new_receipt['raw_pcm_sha256']==digest(raw)
    assert new_receipt['sha256']!=digest(rendered)


@pytest.mark.parametrize('bad',[
    {'ring_hz':True}, {'ring_mix':1.1}, {'delay_mix':.2}, {'ring_hz':float('nan')},
    {'ring_mix':.9,'delay_ms':5,'delay_mix':.2},
])
def test_invalid_electronic_recipes_are_rejected(bad):
    with pytest.raises(Error) as error:
        electronic_treatment.checked_recipe({**EFFECT,**bad})
    assert error.value.code=='cast_electronic_effect'
