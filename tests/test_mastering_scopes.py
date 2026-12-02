"""Mixed delivery uses exact recording observations, never text-only guesses."""
from copy import deepcopy

from audiobook import mastering_scopes as scopes, quote_timing
from audiobook.core import RATE, digest
from audiobook.mastering_levels import _edges


def fixture(tmp_path):
    unit={'id':'u','text':'“Step back!” Ben shouted. The gate was moving.',
          'sources':['line'],'performance':{'recipe':'forceful'}}
    path=tmp_path/'audio.pcm'
    path.write_bytes(bytes(RATE*2))
    receipt={'sha256':digest(path.read_bytes()),'samples':RATE}
    job={'plan':{'utterances':[unit],'decisions':[]}}
    return job,[(path,0)],[receipt]


def test_mixed_forceful_scope_is_derived_once_and_reused_without_another_observer(tmp_path,monkeypatch):
    job,takes,receipts=fixture(tmp_path)
    calls=[]
    edge=quote_timing.Edges(0,1000,8000,9000)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda _: {'fixture':'observer pair'})
    monkeypatch.setattr(quote_timing,'verified_models',lambda _:True)
    def measure(*args):
        calls.append(args)
        return [edge],[]
    monkeypatch.setattr(quote_timing,'measure_take',measure)
    original=deepcopy(receipts)
    analyzed,cache=scopes.prepare(object(),job,takes,receipts,{})
    assert _edges(job['plan']['utterances'][0],analyzed[0])==[{'before':0,'start':1000,'end':8000,'after':9000}]
    assert receipts==original
    monkeypatch.setattr(quote_timing,'alignment_models',lambda _: (_ for _ in ()).throw(AssertionError('No new model load')))
    replay,_=scopes.prepare(object(),job,takes,receipts,cache)
    assert replay==analyzed and len(calls)==1
    job['plan']['utterances'][0]['text']='“Keep away!” Ben shouted. The gate was moving.'
    monkeypatch.setattr(quote_timing,'alignment_models',lambda _:None)
    changed,_=scopes.prepare(object(),job,takes,receipts,cache)
    assert _edges(job['plan']['utterances'][0],changed[0]) is None


def test_partial_or_out_of_bounds_word_mapping_never_controls_neighboring_speech(tmp_path,monkeypatch):
    job,takes,receipts=fixture(tmp_path)
    unit=job['plan']['utterances'][0]
    unit['text']='“Step back,” Ben shouted, “until it stops.”'
    monkeypatch.setattr(quote_timing,'alignment_models',lambda _: {'fixture':'observer pair'})
    monkeypatch.setattr(quote_timing,'verified_models',lambda _:True)
    monkeypatch.setattr(quote_timing,'measure_take',lambda *a:([quote_timing.Edges(0,1000,8000,9000),None],[]))
    analyzed,cache=scopes.prepare(object(),job,takes,receipts,{})
    assert analyzed==receipts and not cache
    monkeypatch.setattr(quote_timing,'measure_take',lambda *a:([quote_timing.Edges(0,1000,8000,9000),
                                                               quote_timing.Edges(9000,10000,RATE*2,RATE*3)],[]))
    analyzed,cache=scopes.prepare(object(),job,takes,receipts,{})
    assert _edges(unit,analyzed[0]) is None and not cache


def test_owned_cast_dialogue_needs_no_additional_model_or_alignment(tmp_path,monkeypatch):
    job,takes,receipts=fixture(tmp_path)
    unit=job['plan']['utterances'][0]
    unit.update(text='“Step back!”',cast={'speaker':'ben','kind':'dialogue'})
    monkeypatch.setattr(quote_timing,'alignment_models',lambda _:(_ for _ in ()).throw(AssertionError('Unnecessary observer')))
    analyzed,cache=scopes.prepare(object(),job,takes,receipts,{})
    assert analyzed==receipts and not cache


def test_unmapped_delivery_is_visible_without_holding_an_otherwise_complete_export(tmp_path,capsys):
    import numpy as np
    from audiobook import cli, jobs, performance
    from audiobook.backend import validate_pcm
    from audiobook.core import Store, atomic, writejson
    store=Store(tmp_path/'state')
    runtime,models,archives=performance.pinned_backends()
    writejson(store.root/'settings.json',{'profile':'cpu-q8','runtime_revision':runtime,'runtime_platform':'linux_x86_64',
              'runtime_archive_sha256':archives['linux_x86_64'],'model_sha256':models['cpu-q8'],'settings':{'device':'cpu'}})
    source=tmp_path/'mixed.txt'
    source.write_text('The gate was still.\n\n“Step back!” Ben shouted. The gate began to move.')
    output=tmp_path/'books';output.mkdir()
    job=store.get(jobs.create(store,source,voice='cast:james-burke',output=output)['job'])
    job['audio_gate']=False  # DSP transport control; a tone is not speech QA evidence.
    store.save(job)
    pcm=(3000*np.sin(np.arange(RATE)*2*np.pi*311/RATE)).astype('<i2').tobytes()
    _,receipt=validate_pcm(pcm)
    for unit in job['plan']['utterances']:
        k=jobs.clip_key(unit,job)
        atomic(store.root/'clips'/k/'audio.pcm',pcm)
        writejson(store.root/'clips'/k/'receipt.json',{**receipt,'key':k})
    result=jobs.render(store,job['id'],allow_synthesis=False)
    assert result['status']=='ready'
    assert result['mastering_checks']['unresolved_delivery_regions']==1
    cli.emit(result,False)
    text=capsys.readouterr().out
    assert "kept the model's volume changes" in text and 'Level report:' in text
    assert result['mastering_checks']['preview'] in text
