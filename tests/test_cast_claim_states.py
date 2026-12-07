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
