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
