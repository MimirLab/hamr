"""An utterance audit supplies ownership, not evidence of a lasting vocal trait."""
from copy import deepcopy
import json

import pytest

from audiobook import cast_claims,cast_imagination
from audiobook.core import key


def inputs(source,words,statement,kind):
    start=source.index('“');end=source.index('”')+1
    first=source.index('Mina')
    row={'id':'e','source':{'block':'b','start':0,'end':len(source),'text':source},
         'chapter':'One','scene':1,'mentions':[{'role':'mina','start':first,'end':first+4}],
         'speech':[{'speaker':'mina','basis':'verified_cast_report','start':start,'end':end}]}
    claim={'role':'mina','related_role':None,'facet':'speech_behavior','scope':'narrative_phase',
           'basis':'narrator_assertion','stance':'asserted','support':['e'],'statement':statement}
    claim['id']=key(claim)[:24]
    packet={'id':'p','role':'mina','labels':{'mina':'Mina'},'evidence':[row],
            'narrated_property_revision':2,'check_portrayal_phase':True,'check_utterance_phase':True}
    class Model:
        def decide(self,messages,schema,budget):
            fields=schema['properties']
            if set(fields)=={'c1'}:
                choices=fields['c1']['properties']['witnesses']['items']['enum']
                return {'c1':{'verdict':'supported','scope':'narrative_phase','witnesses':choices}},{}
            if set(fields)=={'kind'}:return {'kind':kind},{}
            if set(fields)=={'stated'}:return {'stated':'yes'},{}
            if set(fields)=={'people'}:return {'people':fields['people']['items']['enum']},{}
            pytest.fail(f'Unexpected review request: {json.loads(messages[1]["content"])}')
    assert source[start:end]==words
    return packet,row,claim,Model


@pytest.mark.parametrize('source,words,statement,kind,scope',[
    ('Mina stared at him. “Not again.”','“Not again.”','Mina said the words Not again.','utterance','event'),
    ('Mina said, “For six months I waited.”','“For six months I waited.”',
     'Mina said she waited for six months.','utterance','event'),
    ('For six months, Mina repeated “Stay here.”','“Stay here.”',
     'Mina repeats the words Stay here.','utterance','narrative_phase'),
    ('Mina’s voice was a steady low alto. “Come in.”','“Come in.”',
     'Mina has a steady low voice.','property','narrative_phase'),
])
def test_only_audited_single_utterances_lose_the_longer_interval(source,words,statement,kind,scope):
    packet,row,claim,Model=inputs(source,words,statement,kind)
    before=deepcopy((packet,row,claim))
    verdicts,validity,proof,observed=cast_claims.review(Model,packet,[row],[claim])
    assert verdicts=={claim['id']:'supported'}
    assert validity=={claim['id']:scope}
    # Replay a historical incorrect phase verdict with its actual typed audit.
    window={'evidence':['e'],'claims':[claim],'validity':{claim['id']:'narrative_phase'},
            'witnesses':proof,'verdicts':verdicts,'judgment':observed}
    ledger={'revision':cast_claims.REVISION,'packets':{'p':{'windows':{'all':window}}}}
    saved=deepcopy(ledger)
    result=cast_claims.accepted([packet],ledger)['mina']
    accepted,=result['claims'].values()
    assert accepted['scope']==scope and accepted['statement']==statement
    assert accepted['witnesses']==proof[claim['id']]
    assert (packet,row,claim)==before and ledger==saved
    legacy={**packet,'check_utterance_phase':False}
    prior,=cast_claims.accepted([legacy],ledger)['mina']['claims'].values()
    assert prior['scope']=='narrative_phase'
    role={'id':'mina','label':'Mina'}
    prepared=cast_imagination.material(role,{'claims':[accepted],'sections':[]},
                                      {'character':'Mina','identity':[],'portrayal':[]})
    assert bool(prepared['review_anchors'])==(scope!='event')


def test_speech_kind_is_not_guessed_from_the_presence_of_quoted_words():
    packet,row,claim,_=inputs('Mina stared. “Come here.”','“Come here.”',
                              'Mina said the words Come here.','utterance')
    proof=[{'evidence':'e','start':0,'end':len(row['source']['text'])}]
    assert cast_claims.witnessed_portrayal_phase(claim,'narrative_phase',proof,{'e':row})=='narrative_phase'
    assert cast_claims.witnessed_portrayal_phase(claim,'narrative_phase',proof,{'e':row},utterance=True)=='event'
    self_report={**claim,'basis':'self_report'}
    assert cast_claims.witnessed_portrayal_phase(self_report,'narrative_phase',proof,{'e':row},utterance=True)=='narrative_phase'
