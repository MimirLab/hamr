"""Characterization reaches source search before dossier inference."""
from copy import deepcopy

import numpy as np
import pytest

from audiobook import cast_embeddings,cast_evidence,embedding_setup
from audiobook.core import Block,Document,Store,digest
from audiobook.full_cast import Analysis


@pytest.mark.parametrize('description,previously_found',[
    ('Mira kept a sunny façade for visitors; under the surface she remained reserved.',False),
    ('Mira kept a sunny facade for visitors; underneath the surface she remained reserved.',False),
    ('Mira maintained a public persona of cheerfulness; deep down she preferred quiet.',True),
    ('Mira was outwardly cheerful, but at heart she preferred quiet.',False),
])
def test_characterization_reads_explicit_narrated_presentation_contrasts(description,previously_found):
    doc=Document('The harbour','text','edition',[
        Block('opening','“Welcome to the harbour,” Mira said.',{},chapter='Opening'),
        *[Block(f'b{i}',f'Mira smirked at the new challenge on day {i}.',{},chapter=f'Visit {i}')
          for i in range(6)],
        Block('contrast',description,{},chapter='Closing'),
    ])
    analysis=Analysis(doc,{})
    role=next(role for role,row in analysis.roles.items() if row['label']=='Mira')
    before=list(cast_evidence.packets(analysis,4096,role_evidence_revision=50))
    after=list(cast_evidence.packets(analysis,4096,role_evidence_revision=51))
    old=next(p for p in before if p['role']==role and p['group']=='characterization')
    new=next(p for p in after if p['role']==role and p['group']=='characterization')
    assert ('contrast' in {e['source']['block'] for e in old['evidence']})==previously_found
    source=next(e['source'] for e in new['evidence'] if e['source']['block']=='contrast')
    assert source['text']==description[source['start']:source['end']]
    assert source['sha256']==digest(source['text'].encode())
    assert old['question']==new['question']


def test_native_embedding_queries_cover_the_dossier_characterization_topic_and_reuse_vectors(tmp_path,monkeypatch):
    doc=Document('The harbour','text','edition',[
        Block('a','“Welcome to the harbour,” Mira said.',{},chapter='One'),
        Block('b','Mira kept a sunny façade for visitors; deep down she preferred quiet.',{},chapter='Two'),
        Block('c','“Have a safe journey,” Mira said.',{},chapter='Three'),
    ])
    analysis=Analysis(doc,{})
    store=Store(tmp_path/'state')
    recipe=type('Recipe',(),{'context':512})()
    row={'profile':'control','dimensions':2}
    monkeypatch.setattr(embedding_setup,'verified_recipe',lambda *args:(recipe,row,None))
    lifecycle=[]
    class Runtime:
        def __init__(self,*args):pass
        def __enter__(self):lifecycle.append('load');return self
        def __exit__(self,*args):lifecycle.append('unload')
    monkeypatch.setattr(cast_embeddings,'LocalTextRuntime',Runtime)
    requests=[]
    def embed(runtime,profile,texts,**kwargs):
        requests.extend(texts)
        return np.tile(np.asarray([1.,0.],dtype='<f4'),(len(texts),1)),{}
    monkeypatch.setattr(embedding_setup,'embed',embed)
    checkpoint=tmp_path/'cast.json'
    record={'identity':{'profile':'control'}}
    result=cast_embeddings.collect(store,analysis,record,checkpoint,discovery=True)
    question=cast_evidence.dossier_questions(cast_evidence.ROLE_EVIDENCE_REVISION)['characterization'][2]
    assert any(text.endswith(question) for text in requests)
    assert result['roles'] and all('characterization' in r['groups'] for r in result['roles'])
    assert lifecycle==['load','unload']
    old=deepcopy(result)
    old['rank_revision']=cast_embeddings.RANK_REVISION-1
    for role in old['roles']:role['groups'].pop('characterization')
    requests.clear()
    resumed=cast_embeddings.collect(store,analysis,record,checkpoint,discovery=True,previous=old)
    assert resumed==result
    assert requests==[]
    assert lifecycle==['load','unload','load','unload']
