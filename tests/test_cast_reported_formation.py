"""Volunteered background must survive a small model's unrelated proposals."""
from copy import deepcopy
import json
import pytest

from audiobook import cast_claims,cast_evidence,cast_persona
from audiobook.core import Block,Document,key
from audiobook.full_cast import Analysis


def source(text, *, speaker='mira', basis='self_introduction'):
    return {'id':'intro','chapter':'one','scene':1,
            'source':{'block':'intro','start':0,'end':len(text),'text':text},'mentions':[],
            'speech':[{'speaker':speaker,'basis':basis,'start':0,'end':len(text)}]}


@pytest.mark.parametrize(('text','expected'),[
    ('“I’m thirty, and I’m from Lagos.”','I’m from Lagos'),
    ('“Well, I am a sculptor; I was raised in Granada.”','I was raised in Granada'),
    ('“Let’s see… I’m a dancer, and I’m originally from New Delhi.”','I’m originally from New Delhi'),
    ('“I’m quiet, but I grew up in Accra.”','I grew up in Accra'),
    ('  “I’m a singer, and I’m from Trondheim.”','I’m from Trondheim'),
])
def test_coordinated_background_retains_the_exact_owned_clause(text,expected):
    row=source(text)
    assert not cast_evidence.reported_formation(row,'mira')
    reports=cast_evidence.reported_formation(row,'mira',coordinated=True)
    assert [text[s['start']:s['end']] for s in reports]==[expected]
    assert all(s['scope']=='identity' and s['partial'] for s in reports)


@pytest.mark.parametrize('text',[
    '“If I’m thirty, and I’m from Lagos, what follows?”',
    '“I wish I were a dancer, and I’m from Lagos.”',
    '“I’m pretending to be a dancer, and I’m from Lagos.”',
    '“I’m reading this: ‘I’m a dancer, and I’m from Lagos.’”',
    '“I’m reading this: \\"I’m a dancer, and I’m from Lagos.\\"”',
    '“I’m thirty, and I’m not from Lagos.”',
    '“I’m thirty, and I’m from Lagos?”',
    '“I’m a traveler, and I’m from Lagos, if anyone asks.”',
    '“I’m a traveler, and I’m from Lagos unless they know me.”',
])
def test_unowned_or_framed_words_do_not_become_volunteered_background(text):
    assert not cast_evidence.reported_formation(source(text),'mira',coordinated=True)


@pytest.mark.parametrize(('speaker','basis'),[
    ('someone_else','explicit_reporting_clause'),('mira','performed_text'),('mira','unverified_dialogue')])
def test_background_requires_owned_direct_speech(speaker,basis):
    row=source('“I’m thirty, and I’m from Lagos.”',speaker=speaker,basis=basis)
    assert not cast_evidence.reported_formation(row,'mira',coordinated=True)


def packet(row):
    return {'id':'packet','role':'mira','group':'formation','labels':{'mira':'Mira'},
            'question':'Where is this person from?','facets':['social_formation','embodiment'],
            'evidence':[row],'reported_formation':{
                row['id']:cast_evidence.reported_formation(row,'mira',coordinated=True)}}


def test_partial_retention_keeps_the_rest_of_the_passage_available_to_extraction():
    row=source('“I’m forty years old, and I’m from Lagos.”');p=packet(row);calls=[]
    class EmptyExtractor:
        def decide(self,messages,schema,budget):
            calls.append(json.loads(messages[1]['content']))
            return {'claims':[]},{'fixture':'software data flow only'}
    ledger={'revision':cast_claims.REVISION,'packets':{}}
    cast_claims.complete(lambda:EmptyExtractor(),p,ledger,lambda *args:None)
    assert len(calls)==1 and 'forty years old' in json.dumps(calls[0])
    claims=cast_claims.accepted([p],ledger)['mira']['claims'].values()
    claim,=claims
    assert claim['basis']=='self_report' and claim['stance']=='claimed'
    assert 'I’m from Lagos' in claim['statement']


def test_a_retained_origin_does_not_discard_an_independently_reviewed_age():
    row=source('“I’m forty years old, and I’m from Lagos.”');p=packet(row)
    claim={'role':'mira','facet':'embodiment','basis':'self_report','stance':'claimed','scope':'identity',
           'statement':'Mira says she is forty years old.','support':['intro'],'related_role':None}
    claim['id']=key(claim)[:24]
    ledger={'revision':cast_claims.REVISION,'persona_revision':cast_persona.REVISION,'packets':{
        p['id']:{'windows':{'all':{'evidence':['intro'],'claims':[claim],
            'verdicts':{claim['id']:'supported'},'validity':{claim['id']:'identity'},
            'witnesses':{claim['id']:[{'evidence':'intro','start':1,'end':20}]}}}}}}
    original=deepcopy(ledger)
    accepted=cast_claims.accepted([p],ledger)['mira']['claims']
    assert claim['id'] in accepted and len(accepted)==2
    assert ledger==original


def test_semantic_additions_receive_the_same_background_binding(monkeypatch):
    text='“I’m from Granada,” said Mira.'
    doc=Document('Visits','text','semantic-formation',[
        *[Block(f'p{i}',f'“We should leave before noon,” said Mira. Door {i} was locked.',
                {},chapter=f'Visit {i}') for i in range(9)],
        Block('intro',text,{},chapter='Visit 9')])
    graph=Analysis(doc,{})
    role,=[rid for rid,r in graph.roles.items() if r['label']=='Mira']
    _,corpus=cast_evidence.scan(graph,whole_edition=True,viewpoint_evidence=True,exact_named_subjects=True,
        authored_quotations=True,verify_ownership=True,verify_reporting=True)
    intro=next(row for row in corpus if row['source']['block']=='intro')
    ranking={'purpose':'additional_evidence','rank_revision':3,'roles':[{
        'role':role,'scene_scope':None,'forms':['mira'],'groups':{'formation':[
            {'id':cast_evidence.occurrence_id(intro),'rank':1,'channel':'linked'}]}}]}
    retrieve=cast_evidence.retrieve
    # Isolate the metadata handoff after retrieval; this is not a model-quality test.
    monkeypatch.setattr(cast_evidence,'retrieve',lambda *args,**kwargs:[r for r in retrieve(*args,**kwargs)
        if r['source']['block']!='intro'])
    def selected(revision):
        return next(p for p in cast_evidence.packets(graph,4096,ranking,role_evidence_revision=revision)
                    if p['role']==role and p['group']=='formation')
    legacy=selected(65);current=selected(66)
    for p in (legacy,current):
        assert any(r['source']['block']=='intro' and r.get('retrieval') for r in p['evidence'])
    assert not legacy.get('reported_formation')
    reports=current['reported_formation']
    row=next(r for r in current['evidence'] if r['source']['block']=='intro')
    assert row['id'] in reports
    accepted=cast_claims.accepted([current],{'revision':cast_claims.REVISION,'packets':{}})[role]
    assert any('Granada' in c['statement'] for c in accepted['claims'].values())
    assert selected(65)==legacy
