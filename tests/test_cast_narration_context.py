"""Source context travels with a passage without becoming a speaker decision."""
from copy import deepcopy
import json

from audiobook import cast_claims,cast_disposition_subject,cast_evidence,cast_imagination
from audiobook.core import key
from audiobook.local_text import ContextLimit


def row(identifier,text,people,*,scene=1,chapter='one'):
    return {'id':identifier,'source':{'block':identifier,'start':0,'end':len(text),'text':text},
            'chapter':chapter,'scene':scene,'speech':[],
            'mentions':[{'role':role,'start':text.index(name),'end':text.index(name)+len(name)}
                        for role,name in people]}


def source():
    prior=row('prior','Nola looked into the tunnel.',[('nola','Nola')])
    main=row('main',"Usually she preferred seeing her opponent first; now she had only Mira's word.",
             [('mira','Mira')])
    return prior,main


def test_exact_preceding_source_is_bound_to_its_pronoun_passage():
    prior,main=source();before=deepcopy([prior,main])
    context=cast_evidence.preceding_narration([prior,main],{'prior':0,'main':1})
    result,=cast_evidence.contextual_narration([main],context)
    assert result['source']==main['source'] and result['id']!=main['id']
    assert result['preceding_narration']==prior
    assert [prior,main]==before
    assert not {'viewpoint','narrative_link','narrated_introduction'}&result.keys()


def test_context_stops_at_a_chapter_scene_or_nonadjacent_source():
    prior,main=source()
    for other,order in (({**main,'scene':2},{'prior':0,'main':1}),
                        ({**main,'chapter':'two'},{'prior':0,'main':1}),
                        (main,{'prior':0,'main':3})):
        assert not cast_evidence.preceding_narration([prior,other],order)
    quoted=deepcopy(prior)
    quoted['speech']=[{'start':0,'end':len(quoted['source']['text']),'speaker':'nola','basis':'direct_attribution'}]
    assert not cast_evidence.preceding_narration([quoted,main],{'prior':0,'main':1})


def test_only_narrated_pronouns_retain_the_preceding_source():
    prior,main=source()
    named=row('named','Mira was a patient listener.',[('mira','Mira')])
    assert cast_evidence.contextual_narration([named],{'named':prior})==[named]
    quoted=row('quoted','Mira said, “She is patient.”',[('mira','Mira')])
    start=quoted['source']['text'].index('“')
    quoted['speech']=[{'start':start,'end':len(quoted['source']['text']),'speaker':'mira','basis':'direct_attribution'}]
    assert cast_evidence.contextual_narration([quoted],{'quoted':prior})==[quoted]


def test_context_only_resolves_the_quality_owner():
    prior,main=source()
    attached,=cast_evidence.contextual_narration([main],{'main':prior})
    packet={'role':'mira','labels':{'mira':'Mira','nola':'Nola'}}
    rendered,_,_=cast_claims.evidence_state(packet,[attached])
    assert rendered['evidence']['e1']['preceding_narration']['text']==prior['source']['text']
    proof=[{'evidence':attached['id'],'start':0,'end':len(main['source']['text'])}]
    claim={'role':'mira','facet':'disposition','basis':'narrator_assertion',
           'statement':'Mira prefers seeing her opponent first.'}
    prepared=cast_disposition_subject.request(claim,proof,{attached['id']:attached},packet['labels'],revision=3)
    assert set(prepared['state']['people'])=={'Mira','Nola'}
    assert prepared['state']['exact_narration']==[main['source']['text']]
    assert prepared['state']['preceding_narration']==[prior['source']['text']]
    class Check:
        def decide(self,messages,schema,budget):
            state=json.loads(messages[1]['content'])
            if 'stated' in schema['properties']:
                assert 'preceding_narration' not in state
                assert state['exact_narration']==[main['source']['text']]
                return {'stated':'yes'},{}
            return {'people':['Nola']},{}
    audit=cast_disposition_subject.review(Check,prepared)
    assert not cast_disposition_subject.confirmed(audit,prepared,'mira')
    changed=deepcopy(prepared);changed['state']['preceding_narration']=['Nola left the tunnel.']
    changed['input_sha256']=key([3,changed['state'],changed['choices']])
    assert not cast_disposition_subject.confirmed(audit,changed,'nola')


def test_unverified_words_in_preceding_source_stay_redacted():
    prior=row('prior','Nola heard “Mira hates visitors.”',[('nola','Nola'),('mira','Mira')])
    start=prior['source']['text'].index('“')
    prior['speech']=[{'start':start,'end':len(prior['source']['text']),
                      'speaker':None,'basis':'unverified_dialogue'}]
    _,main=source()
    attached,=cast_evidence.contextual_narration([main],{'main':prior})
    state,_,_=cast_claims.evidence_state({'role':'mira','labels':{'mira':'Mira','nola':'Nola'}},[attached])
    rendered=state['evidence']['e1']['preceding_narration']
    assert 'hates visitors' not in rendered['text'] and 'speaker unverified' in rendered['text']
    assert not rendered['speech']


def test_portrait_context_carries_people_named_only_in_the_preceding_source():
    prior,main=source()
    attached,=cast_evidence.contextual_narration([main],{'main':prior})
    claim={'witnesses':[{'evidence':attached['id'],'text':main['source']['text']}]}
    result=cast_imagination.context_for([claim],{'id':'mira','label':'Mira'},{attached['id']:attached})
    assert len(result)==1
    assert result[0]['mentions']==['Mira']
    assert result[0]['preceding_narration']['mentions']==['Nola']
    assert result[0]['preceding_narration']['text']==prior['source']['text']


def test_context_survives_native_context_window_splitting():
    prior,main=source()
    first,=cast_evidence.contextual_narration([main],{'main':prior})
    second=deepcopy(first);second['id']='second';second['source']={**first['source'],'block':'second'}
    packet={'id':'packet','role':'mira','labels':{'mira':'Mira','nola':'Nola'},
            'facets':['disposition'],'question':'Describe this person.','evidence':[first,second]}
    seen=[]
    class SmallWindow:
        def decide(self,messages,schema,budget):
            evidence=json.loads(messages[1]['content'])['evidence']
            if len(evidence)>1:raise ContextLimit('Split the primary passages.')
            passage=next(iter(evidence.values()))
            seen.append(passage['preceding_narration']['text'])
            return {'claims':[]},{}
    ledger={'packets':{}}
    cast_claims.complete(SmallWindow,packet,ledger,lambda *_:None)
    assert seen==[prior['source']['text'],prior['source']['text']]
    assert ledger['packets']['packet']['completed']
