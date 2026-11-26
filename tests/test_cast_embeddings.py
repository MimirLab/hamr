from types import SimpleNamespace

import numpy as np
import pytest

from audiobook import cast_evidence, cast_embeddings, cast_claims, embedding_setup
from audiobook.core import Block, Document, Error, Store, digest
from audiobook.full_cast import Analysis
from audiobook.local_text import ContextLimit, LocalTextRecipe, LocalTextRuntime


def test_embedding_transport_rejects_truncation_and_keeps_input_order(tmp_path,monkeypatch):
    recipe = LocalTextRecipe(tmp_path/'server',tmp_path/'model',8,pooling='cls',embedding_dimensions=2)
    runtime = LocalTextRuntime(recipe,tmp_path)
    response = {'data':[{'index':1,'embedding':[0,1]},{'index':0,'embedding':[1,0]}],
                'usage':{'prompt_tokens':4,'total_tokens':4}}
    requests = []
    def post(path,data):
        requests.append((path,data))
        if path=='/tokenize':
            return {'tokens':list(range(int(data['content'])))}
        return response
    monkeypatch.setattr(runtime,'_post',post)
    assert runtime.embed(['1','3'])[0]==[[1,0],[0,1]]
    assert requests[-1][1]['input']==[[0],[0,1,2]]
    response['usage']['prompt_tokens'] -= 1
    with pytest.raises(Error,match='complete compatible embeddings'):
        runtime.embed(['1','3'])
    with pytest.raises(ContextLimit):
        runtime.embed(['8'])
    assert requests[-1][0]=='/tokenize'


def test_hybrid_packets_preserve_exact_anchors_and_mark_open_hits():
    doc = Document('Sample','text','original',[
        Block('a','“We can start now,” Mira said.',{},chapter='First'),
        Block('b','The ice carried a sheet of pale clouds.',{},chapter='First'),
        Block('c','“Come tomorrow,” Jon replied.',{},chapter='First'),
        Block('d','“The fog is rising,” Mira said.',{},chapter='Second'),
        Block('g','The lantern was tall and dull.',{},chapter='Second'),
        Block('e','The old keeper had spent two winters abroad.',{},chapter='Second'),
        Block('f','Some held the rope, some carried the fire.',{},chapter='Second'),
    ])
    analysis = Analysis(doc,{})
    role,row = next((key,row) for key,row in analysis.roles.items() if row['label']=='Mira')
    _,corpus = cast_evidence.scan(analysis,whole_edition=True)
    source = {item['source']['block']:item for item in corpus}
    retrieval = {'roles':[{'role':role,'forms':['mira'],'scene_scope':row.get('scope_scene'),
                           'groups':{'formation':[{'rank':i,'id':cast_evidence.occurrence_id(source[block])}
                                                 for i,block in enumerate(('e','c'),1)]}}]}
    code = [packet for packet in cast_evidence.packets(analysis,2048) if packet['role']==role]
    mixed = next(packet for packet in cast_evidence.packets(analysis,2048,retrieval)
                 if packet['role']==role and packet['group']=='formation')
    indexed = {item['source']['block']:item for item in mixed['evidence']}
    assert {'a','d','e'}<=indexed.keys() and 'c' not in indexed
    assert {row['id'] for packet in code for row in packet['evidence'] if row['mentions']} <= {
        row['id'] for row in mixed['evidence']}
    assert indexed['e']['retrieval']['character_link']=='candidate'
    state,_,_ = cast_claims.evidence_state(mixed,mixed['evidence'])
    assert any('Unverified semantic match' in passage.get('character_link','') for passage in state['evidence'].values())
    src = indexed['e']['source']
    assert src['text']==doc.blocks[-2].source[src['start']:src['end']]
    assert src['sha256']==digest(src['text'].encode())


def test_edition_index_resume_reuses_commits_and_invalidates_changed_edition(tmp_path,monkeypatch):
    body = [Block(f'b{i}',f'The boats rested beside the pier on evening {i}.',{}) for i in range(15)]
    doc = Document('First volume','text','shared bundle hash',body)
    store = Store(tmp_path/'state')
    model = SimpleNamespace(context=512)
    row = {'profile':'control','dimensions':2}
    checkpoint = tmp_path/'cast.json'
    monkeypatch.setattr(embedding_setup,'verified_recipe',lambda *args:(model,row,None))
    lifecycle = []
    class Runtime:
        def __init__(self,*args):
            pass
        def __enter__(self):
            lifecycle.append('load')
            return self
        def __exit__(self,*args):
            lifecycle.append('unload')
    monkeypatch.setattr(cast_embeddings,'LocalTextRuntime',Runtime)
    calls = []
    def evaluate(runtime,row,texts,**kwargs):
        calls.append(len(texts))
        return np.tile(np.asarray([1.,0.],dtype='<f4'),(len(texts),1)),{}
    monkeypatch.setattr(embedding_setup,'embed',evaluate)
    def stop(point):
        raise InterruptedError(point)
    record = {'identity':{'profile':'control'}}
    with monkeypatch.context() as breaking:
        breaking.setattr(cast_embeddings,'fault',stop)
        with pytest.raises(InterruptedError):
            cast_embeddings.collect(store,Analysis(doc,{}),record,checkpoint)
    retrieved = cast_embeddings.collect(store,Analysis(doc,{}),record,checkpoint)
    assert calls==[12,3] and lifecycle==['load','unload','load','unload']
    assert retrieved['chapters']['Opening']['indexed']==15
    doc.title = 'Second volume'
    fresh = cast_embeddings.collect(store,Analysis(doc,{}),record,checkpoint)
    assert calls==[12,3,12,3] and fresh['binding']!=retrieved['binding']
