"""A spoken observation keeps its feeling with the person described."""
import re

import pytest

from audiobook import cast_claims
from audiobook.core import key


def check_state(source,statement,*,supported,speaker='mira',self_address=False):
    labels={'mira':'Mira','nora':'Nora'}
    quotes=list(re.finditer('“[^”]+”',source))
    row={'id':'encounter','source':{'text':source},'chapter':'The quay','scene':1,
         'mentions':[{'role':role,'start':m.start(),'end':m.end()}
                     for role,name in labels.items() for m in re.finditer(r'\b'+name+r'\b',source)],
         'speech':[{'speaker':speaker,'start':m.start(),'end':m.end(),
                    'basis':'explicit_reporting_clause'} for m in quotes]}
    if self_address:
        row['reporting']=[{'start':quotes[0].end()+1,'end':len(source)}]
    claim={'role':'mira','facet':'relationships','basis':'narrator_assertion','stance':'asserted',
           'scope':'event','statement':statement,'support':['encounter'],'related_role':'nora'}
    claim['id']=key(claim)[:24]
    packet={'id':'state-subject','role':'mira','labels':labels,'evidence':[row],
            'check_claim_participant':True}

    class Reader:
        def decide(self,messages,schema,budget):
            return {slot:{'verdict':'supported','scope':'event',
                          'witnesses':fields['properties']['witnesses']['items']['enum']}
                    for slot,fields in schema['properties'].items()},{}

    verdicts,validity,proof,_=cast_claims.review(Reader,packet,[row],[claim])
    assert verdicts[claim['id']]==('supported' if supported else 'ambiguous')
    saved={'revision':cast_claims.REVISION,'packets':{packet['id']:{'windows':{'all':{
        'claims':[claim],'evidence':['encounter'],'validity':validity,'witnesses':proof,
        'verdicts':{claim['id']:'supported'}}}}}}
    cached=cast_claims.accepted([packet],saved)['mira']
    assert (claim['id'] in cached['claims'])==supported


@pytest.mark.parametrize('state',['afraid of','angry with','proud of','worried about'])
@pytest.mark.parametrize('lead',['And you… are not ','You are not ',"You're not ","You aren't "])
def test_the_listener_feeling_does_not_become_the_speaker_feeling(state,lead):
    check_state('“'+lead+state+' me.” Mira said to Nora.',
                'Mira is not '+state+' Nora.',supported=False)


@pytest.mark.parametrize('lead',['I am not ',"I'm not ",'I was not ',"I wasn't "])
def test_an_explicit_first_person_feeling_is_retained(lead):
    check_state('“'+lead+'afraid of you.” Mira said to Nora.',
                'Mira is not afraid of Nora.',supported=True)


@pytest.mark.parametrize('source',[
    '“You are not afraid of me. I am not afraid of you.” Mira said to Nora.',
    '“I am not afraid of you, but you are not afraid of me.” Mira said to Nora.',
    '“You are not afraid of me.” Mira said to Nora. Mira was not afraid of Nora.',
    'Mira was not afraid of Nora. “You are not afraid of me.” Mira said to Nora.',
])
def test_independent_evidence_can_establish_the_same_state_for_both_people(source):
    check_state(source,'Mira is not afraid of Nora.',supported=True)


def test_the_opposite_first_person_state_does_not_ground_the_claim():
    check_state('“You are not afraid of me, but I am afraid of you.” Mira said to Nora.',
                'Mira is not afraid of Nora.',supported=False)


def test_a_speaker_can_report_the_other_person_feeling_without_reversal():
    check_state('“You are not afraid of me.” Nora said to Mira.',
                'Mira is not afraid of Nora.',supported=True,speaker='nora')


def test_quoted_report_content_is_distinct_from_a_claim_about_the_speaker_state():
    check_state('“You are not afraid of me.” Mira said to Nora.',
                'Mira says Nora is not afraid of her.',supported=True)


def test_an_explicit_self_address_preserves_the_grounded_feeling():
    check_state('“You are not afraid of Nora.” Mira told herself.',
                'Mira is not afraid of Nora.',supported=True,self_address=True)


@pytest.mark.parametrize('answer,expected',[
    ('explicit_denial','supported'),('no_denial','unsupported'),('unclear','ambiguous'),
])
def test_denial_status_survives_saved_review_and_cannot_be_bypassed(answer,expected):
    from copy import deepcopy

    text='Mira denied owing Nora money.'
    card={'id':'source','source':{'text':text},'chapter':'Harbour','scene':1,
          'mentions':[],'speech':[]}
    claim={'role':'mira','facet':'relationships','basis':'narrator_assertion','stance':'denied',
           'scope':'event','statement':text,'support':['source'],'related_role':'nora'}
    claim['id']=key(claim)[:24]
    window_id=key(['source'])[:24]
    old={'id':'old','role':'mira','completed':True,'windows':{window_id:{
        'evidence':['source'],'claims':[claim],'verdicts':{claim['id']:'supported'}}}}
    packet={'id':'new','role':'mira','labels':{'mira':'Mira','nora':'Nora'},'evidence':[card],
            'extraction_packet':'old','review_denial_status':True}
    ledger={'revision':cast_claims.REVISION,'packets':{'old':old}}
    calls=[]

    class Reviewer:
        def decide(self,messages,schema,budget):
            calls.append(messages)
            return {'c1':{'verdict':'supported','scope':'event','witnesses':['l1'],
                          'denial_status':answer}},{}

    cast_claims.complete_packets(Reviewer,[packet],ledger,lambda *args:None)
    assert len(calls)==1 # Old extraction is reused; its old verdict is not.
    window=next(iter(ledger['packets']['new']['windows'].values()))
    assert window['verdicts'][claim['id']]==expected
    assert window['judgment']['denial_reviews'][claim['id']]=={
        'answer':answer,'reported_verdict':'supported'}
    result=cast_claims.accepted([packet],ledger)['mira']
    assert bool(result['claims'])==(expected=='supported')
    cast_claims.complete_packets(Reviewer,[packet],ledger,lambda *args:None)
    assert len(calls)==1
    # Even a stale supported bit cannot replace the missing status observation.
    stale=deepcopy(ledger)
    stale_window=next(iter(stale['packets']['new']['windows'].values()))
    stale_window['verdicts'][claim['id']]='supported'
    stale_window['judgment'].pop('denial_reviews')
    assert not cast_claims.accepted([packet],stale)['mira']['claims']
    # A saved older recipe retains its contract rather than inventing a new observation.
    legacy={**packet,'id':'old'}
    legacy.pop('review_denial_status')
    legacy['extraction_packet']='unused'
    old['windows'][window_id]['validity']={claim['id']:'event'}
    old['windows'][window_id]['witnesses']={claim['id']:[{'evidence':'source','start':0,'end':len(text)}]}
    assert cast_claims.accepted([legacy],ledger)['mira']['claims']


def test_new_evidence_rechecks_account_status_without_replacing_source_material():
    from audiobook import cast_evidence, planner
    from audiobook.core import Block, Document
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    doc=Document('The quay','text','denial-recipe',[
        Block('one','“Ready,” said Mira.',{}),
        Block('two','Mira trusted Nora completely. Nora never betrayed Mira.',{}),
        Block('three','“Let us go,” said Nora.',{}),
    ])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira'},'nora':{'label':'Nora'}}},
        identity_revision=for_rules(planner.RULES),
        source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    old=list(cast_evidence.packets(graph,4096,role_evidence_revision=66))
    current=list(cast_evidence.packets(graph,4096,role_evidence_revision=67))
    by_id={p['id']:p for p in old}
    changed=[p for p in current if p.get('review_denial_status')]
    assert changed
    for p in changed:
        prior=by_id[p['extraction_packet']]
        assert prior['evidence']==p['evidence'] and prior['labels']==p['labels']
        assert prior['facets']==p['facets'] and prior['question']==p['question']
        assert p['id'] not in by_id
    assert all(p in old for p in current if not p.get('review_denial_status'))
