import sqlite3
from types import SimpleNamespace

import numpy as np
import pytest

from audiobook import cast_evidence, cast_embeddings, cast_claims, embedding_setup
from audiobook.core import Block, Document, Error, Store, digest
from audiobook.full_cast import Analysis
from audiobook.local_text import ContextLimit, LocalTextRecipe, LocalTextRuntime


def test_bidirectional_last_pooling_uses_one_complete_microbatch(tmp_path):
    row = {'profile':'eurobert','architecture':'eurobert','backend':'cpu','context':2048,
           'pooling':'last','dimensions':768,'bidirectional':True}
    recipe = embedding_setup.recipe(row,tmp_path/'server',tmp_path/'model',{'cpu_count':8})
    args = recipe.argv(9876)
    assert args[args.index('--pooling')+1]=='last'
    assert args[args.index('--batch-size')+1]==args[args.index('--ubatch-size')+1]=='2048'


def test_already_owned_embedding_hit_does_not_expand_a_minor_roles_dossier():
    doc = Document('The gate','text','edition',[Block('a','“Come in,” said Mira.',{})])
    analysis = Analysis(doc,{})
    role, = [role for role,row in analysis.roles.items() if row['label']=='Mira']
    _, windows = cast_evidence.scan(analysis,whole_edition=True)
    hit = {'id':cast_evidence.occurrence_id(windows[0]),'rank':1,'channel':'open'}
    report = {'purpose':'additional_evidence','roles':[{'role':role,'scene_scope':None,'forms':['mira'],
                                                        'groups':{'formation':[hit]}}]}
    assert list(cast_evidence.packets(analysis,2048,report))==list(cast_evidence.packets(analysis,2048))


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


def test_embedding_accelerator_fit_and_placement_are_bound_to_the_recipe(tmp_path,monkeypatch):
    from audiobook.hardware import GIB

    store = Store(tmp_path/'state')
    monkeypatch.setattr(embedding_setup.shutil,'disk_usage',lambda _:SimpleNamespace(free=16*GIB))
    gpu = {'name':'RX 6800 XT','pci_bus':'0000:0a:00.0','rocm_kfd_access':True,
           'memory_kind':'dedicated','available_vram_bytes':12*GIB}
    host = {'system':'Linux','arch':'x86_64','gpus':[gpu],'ram_total_bytes':16*GIB,
            'ram_available_bytes':13*GIB,'cpu_count':16}
    rows = embedding_setup.profiles(store,host)
    selected = rows['octen4_q8-rocm']
    assert selected['fits'] and selected['estimated_device_bytes']>selected['target']['bytes']
    assert selected['target']==rows['octen4_q8']['target']
    route = embedding_setup.identity(selected)
    assert route['backend']=='rocm' and route['pci_bus']==gpu['pci_bus']
    assert 'backend' not in embedding_setup.identity(rows['harrier270_q8'])
    with pytest.raises(Error,match='verified runtime device'):
        embedding_setup.recipe(selected,tmp_path/'llama-server',tmp_path/'weights',host)
    launch = embedding_setup.recipe(selected,tmp_path/'llama-server',tmp_path/'weights',host,device='ROCm0')
    argv = launch.argv(8030)
    assert argv[argv.index('--device')+1]=='ROCm0' and launch.pci_bus==gpu['pci_bus']

    gpu['available_vram_bytes'] = GIB
    rows = embedding_setup.profiles(store,host)
    assert not rows['octen4_q8-rocm']['fits'] and rows['octen4_q8']['fits']
    assert embedding_setup.identity(rows['octen4_q8-rocm'])==route
    gpu['pci_bus'] = '0000:0b:00.0'
    assert embedding_setup.identity(embedding_setup.profiles(store,host)['octen4_q8-rocm'])!=route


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

    retrieval['purpose'] = 'additional_evidence'
    hits = retrieval['roles'][0]['groups']['formation']
    for hit in hits:
        hit['channel'] = 'open'
    hits.extend([
        {'id':cast_evidence.occurrence_id(source['a']),'rank':3,'channel':'open'},
        {'id':cast_evidence.occurrence_id(source['g']),'rank':4,'channel':'linked'},
    ])
    packet = next(row for row in cast_evidence.packets(analysis,2048,retrieval)
                  if row['role']==role and row['group']=='formation')
    supplemental = [row['source']['block'] for row in packet['evidence'] if row.get('retrieval')]
    assert supplemental==['e']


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


def test_corrected_speaker_reranks_saved_embeddings_without_encoding_source_again(tmp_path,monkeypatch):
    from contextlib import nullcontext
    from audiobook.dialogue_identity import for_rules
    from audiobook.planner import RULES

    utterance = '“The lantern is mine.”'
    doc = Document('The store','text','edition',[Block('dialogue',utterance,{})])
    state = Store(tmp_path/'state')
    checkpoint = tmp_path/'cast.json'
    record = {'identity':{'profile':'control'}}
    row = {'profile':'control','dimensions':2}
    calls = []
    monkeypatch.setattr(embedding_setup,'verified_recipe',lambda *args:(SimpleNamespace(context=512),row,None))
    monkeypatch.setattr(cast_embeddings,'LocalTextRuntime',lambda *args:nullcontext(None))
    def evaluate(runtime,row,texts,*,query=False,**options):
        calls.append(query)
        return np.tile(np.asarray([1.,0.],dtype='<f4'),(len(texts),1)),{}

    def ownership(role):
        config = {'source_sha256':doc.source_sha256,'roles':{k:{'label':k.title()} for k in ('ada','bea')},
                  'spans':[{'block':'dialogue','start':1,'end':len(utterance)-1,'speaker':role,
                            'expected_source_sha256':digest(utterance[1:-1].encode()),'reason':'Source review'}]}
        return Analysis(doc,config,identity_revision=for_rules(RULES),shared_speech=True)

    monkeypatch.setattr(embedding_setup,'embed',evaluate)
    prior = cast_embeddings.collect(state,ownership('ada'),record,checkpoint,discovery=True)
    assert False in calls and True in calls
    old = {item['role']:item['groups'] for item in prior['roles']}
    assert all(old['ada'].values()) and not any(old['bea'].values())
    # A source-window count can shrink after a rules upgrade on the same edition.
    with sqlite3.connect(checkpoint.with_name('cast-evidence.sqlite')) as db:
        db.execute('INSERT INTO windows SELECT 1,occurrence,vector,skipped FROM windows WHERE position=0')
    calls.clear()
    fresh = cast_embeddings.collect(state,ownership('bea'),record,checkpoint,discovery=True,previous=prior)
    ranks = {item['role']:item['groups'] for item in fresh['roles']}
    assert all(ranks['bea'].values()) and not any(ranks['ada'].values())
    assert fresh['binding']==prior['binding'] and fresh['ranking_sha256']!=prior['ranking_sha256']
    assert calls and all(calls)
    calls.clear()
    assert cast_embeddings.collect(state,ownership('bea'),record,checkpoint,discovery=True,previous=fresh)==fresh
    assert calls==[]


def test_encoder_prepares_evidence_for_a_viewpoint_named_during_text_review(tmp_path,monkeypatch):
    text = [
        Block('training','I learned Polish as a child.',{},chapter='First'),
        Block('break','***',{},role='scene_break',chapter='First'),
        Block('waiting','I stood by the window and watched the clouds.',{},chapter='First'),
        Block('request','“May I come inside?” I said.',{},chapter='First'),
        Block('answer','“Of course, Bea,” Gray answered.',{},chapter='First'),
        Block('other','I learned Polish as a child.',{},chapter='Second'),
    ]
    doc = Document('Sample','text','original',text)
    store = Store(tmp_path/'state')
    seed = Analysis(doc,{},identity={})
    question, = seed.discovery['identity_questions']
    assert question['pair']==['Bea'] and {row['label'] for row in seed.roles.values()}=={'Narrator','Gray'}

    monkeypatch.setattr(embedding_setup,'verified_recipe',lambda *args:(
        None,{'profile':'control','dimensions':2},None))
    lifecycle = []

    class Runtime:
        def __init__(self,*args):
            pass

        def __enter__(self):
            lifecycle.append('encoder started')
            return self

        def __exit__(self,*args):
            lifecycle.append('encoder stopped')

    def embed(runtime,row,passages,query=False,**kwargs):
        return np.asarray([(1.,0.) if query or 'Polish' in passage else (0.,1.)
                           for passage in passages],dtype='<f4'),{}

    monkeypatch.setattr(cast_embeddings,'LocalTextRuntime',Runtime)
    monkeypatch.setattr(embedding_setup,'embed',embed)
    receipt = cast_embeddings.collect(store,seed,{'identity':{'profile':'control'}},tmp_path/'cast.json')
    assert lifecycle==['encoder started','encoder stopped']
    assert question['id'] not in cast_embeddings.match_ranks(seed,receipt)
    assert all(not row.get('viewpoint') or row['role']==question['id'] for row in receipt['roles'])

    resolved = Analysis(doc,{},identity={question['id']:{'link':'yes'}})
    role = next(role for role,row in resolved.roles.items() if row['label']=='Bea')
    candidates = cast_embeddings.match_ranks(resolved,receipt)[role]['formation']
    _,corpus = cast_evidence.scan(resolved,whole_edition=True)
    occurrences = {cast_evidence.occurrence_id(row):row['source']['block'] for row in corpus}
    assert occurrences[candidates[0]['id']]=='training'
    assert all(occurrences[hit['id']]!='other' for hit in candidates)
    packet = next(packet for packet in cast_evidence.packets(resolved,4096,receipt)
                  if packet['role']==role and packet['group']=='formation')
    evidence = {row['source']['block']:row for row in packet['evidence']}
    assert evidence['training']['retrieval']['character_link']=='candidate'
    assert evidence['training']['viewpoint']=={'speaker':role,'source':question['evidence'][0]}
    assert evidence['request']['speech'][0]['speaker']==role
    assert evidence['request']['speech'][0]['basis']=='first_person_viewpoint'
    state,_,_ = cast_claims.evidence_state(packet,packet['evidence'])
    assert any(row.get('narrative_viewpoint',{}).get('character')=='Bea' and 'Polish' in row['text']
               for row in state['evidence'].values())

    claim = {'facet':'social_formation','basis':'self_report','stance':'asserted','scope':'identity',
             'statement':'Bea says she learned Polish.','support':['witness'],'related':'none'}
    fields = dict.fromkeys(claim,{})
    result, = cast_claims.validate(packet,{'witness':evidence['training']},{},fields,{'claims':[claim]})
    assert 'rejection' not in result
    result, = cast_claims.validate(packet,{'witness':evidence['answer']},{},fields,{'claims':[claim]})
    assert result['rejection']=='unverified_self_reporter'

    legacy = next(packet for packet in cast_evidence.packets(resolved,4096,{**receipt,'revision':1})
                  if packet['role']==role and packet['group']=='formation')
    assert all('viewpoint' not in row for row in legacy['evidence'])


def test_retrieval_expands_for_roles_in_many_scenes_and_keeps_foreign_matches_out():
    def card(identifier,scene,role=None):
        return {'id':identifier,'scene':scene,'chapter':'book','speech':[],
                'mentions':[{'role':role}] if role else []}

    major = [card(f'lead-{index}',index,'lead') for index in range(26)]
    minor = [card(f'once-{index}',30,'once') for index in range(26)]
    open_cards = [card(f'open-{index}',31+index) for index in range(12)]
    linked = {'lead':{row['id']:(row,2) for row in major},
              'once':{row['id']:(row,2) for row in minor}}
    budgets = cast_embeddings.retrieval_budgets(linked)
    assert budgets['lead']=={'scenes':26,'linked':8,'open':5}
    assert budgets['once']=={'scenes':1,'linked':3,'open':3}
    corpus = [*major,*minor,*open_cards]
    db = sqlite3.connect(':memory:')
    try:
        db.execute('CREATE TABLE windows (position INTEGER, occurrence TEXT, vector BLOB)')
        db.executemany('INSERT INTO windows VALUES (?,?,?)',[
            (index,row['id'],np.asarray([1,index],dtype='<f4').tobytes())
            for index,row in enumerate(corpus)])
        queries = [(role,'characterization','question',None,None) for role in ('lead','once')]
        vectors = np.asarray([(0,1),(0,1)],dtype='<f4')
        first,last = cast_embeddings.rank(db,corpus,linked,vectors,queries,{},budgets)
    finally:
        db.close()
    assert [hit['id'] for hit in first if hit['channel']=='linked']==[row['id'] for row in major[-1:-9:-1]]
    assert [hit['id'] for hit in last if hit['channel']=='linked']==[row['id'] for row in minor[-1:-4:-1]]
    assert sum(hit['channel']=='open' for hit in first)==5
    assert sum(hit['channel']=='open' for hit in last)==3
    assert all(not hit['id'].startswith('once-') for hit in first)


def test_semantic_ranking_can_supply_unsampled_linked_evidence_for_a_recurring_role():
    doc = Document('The gate','text','edition',[
        *[Block(f'p{i}',f'“We should go before noon,” said Mira. The lantern showed door number {i}.',
                {},chapter=f'Visit {i}') for i in range(9)],
        Block('other','“No one stayed on the pier,” said Jon.',{},chapter='Visit 9'),
    ])
    analysis = Analysis(doc,{})
    role = next(role for role,row in analysis.roles.items() if row['label']=='Mira')
    baseline = next(packet for packet in cast_evidence.packets(
        analysis,4096,role_evidence_revision=22) if packet['role']==role and packet['group']=='formation')
    initial = {row['source']['block'] for row in baseline['evidence']}
    _,corpus = cast_evidence.scan(analysis,whole_edition=True,viewpoint_evidence=True,exact_named_subjects=True,
                                  authored_quotations=True,verify_ownership=True,verify_reporting=True)
    available = {row['source']['block']:cast_evidence.occurrence_id(row) for row in corpus}
    omitted = [block for block in available if block.startswith('p') and block not in initial]
    assert len(omitted)>=3
    hits = [{'id':available[block],'rank':rank,'channel':'linked'}
            for rank,block in enumerate(('other',*omitted),1)]
    retrieval = {'purpose':'additional_evidence','roles':[{
        'role':role,'scene_scope':None,'forms':['mira'],'groups':{'formation':hits}}]}
    for revision in (1,2):
        packet = next(item for item in cast_evidence.packets(
            analysis,4096,{**retrieval,'rank_revision':revision},role_evidence_revision=22)
            if item['role']==role and item['group']=='formation')
        supplemented = [row['source']['block'] for row in packet['evidence'] if row.get('retrieval')]
        assert supplemented==(omitted[:3] if revision==2 else [])
