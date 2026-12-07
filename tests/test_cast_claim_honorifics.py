"""Character evidence keeps a spoken honorific with its actual user."""
import re

import pytest

from audiobook import cast_claims
from audiobook.core import key


@pytest.mark.parametrize('form',[
    "Mira was addressed by Nora as 'captain'",
    'Mira was called by Nora as “captain”',
    "Mira had been hailed by Nora as ‘captain’",
    "Mira was called 'captain' by Nora",
])
@pytest.mark.parametrize('tail',['.'," and responded with 'Aye, captain!'."])
@pytest.mark.parametrize('source',[
    '“Aye, captain!” Mira said to Nora.',
    '“Aye, captain!” Nora said to Mira.',
    '“Aye, captain!” Mira said to Nora. “Thank you, captain!” Nora said to Mira.',
])
def test_passive_honorific_checks_the_actual_speaker_in_fresh_and_cached_review(form,tail,source):
    # Both characters may use the title: one use cannot disprove the other.
    labels={'mira':'Mira','nora':'Nora'}
    quotes=list(re.finditer('“[^”]+”',source))
    speakers=['mira','nora'] if len(quotes)==2 else ['mira' if 'Mira said' in source else 'nora']
    speech=[{'start':m.start(),'end':m.end(),'speaker':speaker,'basis':'explicit_reporting_clause'}
            for m,speaker in zip(quotes,speakers,strict=True)]
    row={'id':'greeting','chapter':'The harbour','scene':1,'source':{'text':source},
         'mentions':[{'role':role,'start':m.start(),'end':m.end()}
                     for role,name in labels.items() for m in re.finditer(r'\b'+name+r'\b',source)],
         'speech':speech}
    claim={'role':'mira','facet':'relationships','basis':'narrator_assertion','stance':'asserted',
           'scope':'event','statement':form+tail,'support':['greeting'],'related_role':'nora'}
    claim['id']=key(claim)[:24]
    packet={'id':'greeting-proof','role':'mira','labels':labels,'evidence':[row],
            'check_claim_participant':True}

    class Reader:
        def decide(self,messages,schema,budget):
            return {slot:{'verdict':'supported','scope':'event',
                          'witnesses':fields['properties']['witnesses']['items']['enum']}
                    for slot,fields in schema['properties'].items()},{}

    verdicts,validity,proof,_=cast_claims.review(Reader,packet,[row],[claim])
    supported='nora' in speakers
    assert verdicts[claim['id']]==('supported' if supported else 'ambiguous')
    ledger={'revision':cast_claims.REVISION,'packets':{packet['id']:{'windows':{'all':{
        'claims':[claim],'evidence':['greeting'],'validity':validity,'witnesses':proof,
        'verdicts':{claim['id']:'supported'}}}}}}
    cached=cast_claims.accepted([packet],ledger)['mira']
    assert (claim['id'] in cached['claims'])==supported
