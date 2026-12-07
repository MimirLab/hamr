"""A character must not inherit the temperament of somebody they merely meet."""
from copy import deepcopy
import json

import pytest

from audiobook import cast_claims,cast_disposition_subject
from audiobook.core import key


def fixture(*,owner='mira',statement='Mira is cheerful.'):
    text='Mira greeted Nola, a cheerful, prank-playing new friend.'
    row={'id':'line','source':{'block':'line','start':0,'end':len(text),'text':text},
         'chapter':'one','scene':1,'speech':[],
         'mentions':[{'role':role,'start':text.index(name),'end':text.index(name)+len(name)}
                     for role,name in [('mira','Mira'),('nola','Nola')]]}
    packet={'id':'packet','role':owner,'labels':{'mira':'Mira','nola':'Nola'},
            'evidence':[row],'facets':['disposition'],'question':'Describe this person.',
            'named_subject_witnesses':True,'claim_scope':True,'review_disposition_subject':True}
    claim={'facet':'disposition','basis':'narrator_assertion','scope':'recurring_habit',
           'stance':'asserted','statement':statement,'role':owner,'related_role':None,'support':['line']}
    claim['id']=key(claim)[:24]
    proof=[{'evidence':'line','start':0,'end':len(text)}]
    return packet,claim,proof


class Reviewer:
    def __init__(self,people):self.people=people;self.requests=[]

    def decide(self,messages,schema,tokens):
        self.requests.append((messages,schema))
        if 'people' in schema['properties']:
            state=json.loads(messages[1]['content'])
            assert state['property'] in ('is cheerful.','plays pranks.')
            assert 'observation' not in state
            assert set(state['people'])=={'Mira','Nola'}
            return {'people':self.people},{'fixture':'independent property owner'}
        return {'c1':{'verdict':'supported','scope':'recurring_habit','witnesses':['l1']}},{'fixture':'original reviewer'}


def ledger(packet,claim,result):
    verdicts,validity,witnesses,judgment=result
    return {'revision':cast_claims.REVISION,'persona_revision':30,'packets':{
        packet['id']:{'role':packet['role'],'completed':True,'windows':{'window':{
            'evidence':['line'],'claims':[claim],'verdicts':verdicts,'validity':validity,
            'witnesses':witnesses,'judgment':judgment}}}}}


def test_foreign_apposition_overrides_an_incorrect_supported_source_judgment():
    packet,claim,_=fixture()
    old={k:v for k,v in packet.items() if k!='review_disposition_subject'}
    assert cast_claims.review(lambda:Reviewer(['Nola']),old,packet['evidence'],[claim])[0][claim['id']]=='supported'
    model=Reviewer(['Nola'])
    result=cast_claims.review(lambda:model,packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'
    assert len(model.requests)==2
    assert not cast_claims.accepted([packet],ledger(packet,claim,result))['mira']['claims']


def test_the_object_person_keeps_their_own_trait_in_fresh_and_cached_review():
    packet,claim,_=fixture(owner='nola',statement='Nola plays pranks.')
    result=cast_claims.review(lambda:Reviewer(['Nola']),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    saved=ledger(packet,claim,result)
    assert cast_claims.accepted([packet],saved)['nola']['claims']
    window=next(iter(saved['packets']['packet']['windows'].values()))
    del window['judgment']['disposition_subject_reviews']
    assert not cast_claims.accepted([packet],saved)['nola']['claims']


def test_saved_owner_result_is_bound_to_the_exact_property_and_source():
    packet,claim,_=fixture(owner='nola',statement='Nola plays pranks.')
    result=cast_claims.review(lambda:Reviewer(['Nola']),packet,packet['evidence'],[claim])
    saved=ledger(packet,claim,result)
    changed=deepcopy(packet)
    changed['evidence'][0]['source']['text']=changed['evidence'][0]['source']['text'].replace('cheerful','morose  ')
    assert not cast_claims.accepted([changed],saved)['nola']['claims']


@pytest.mark.parametrize('people',[['unknown'],['Nola','Nola'],None])
def test_malformed_ownership_cannot_keep_a_supported_trait(people):
    packet,claim,_=fixture()
    result=cast_claims.review(lambda:Reviewer(people),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'


def test_full_name_is_removed_from_property_without_losing_its_predicate():
    packet,claim,proof=fixture(statement='Mira Éloïse Vale is cheerful.')
    prepared=cast_disposition_subject.request(claim,proof,{'line':packet['evidence'][0]},packet['labels'])
    assert prepared['state']['property']=='is cheerful.'


def test_single_person_or_a_different_facet_keeps_the_existing_review():
    packet,claim,proof=fixture()
    evidence={'line':packet['evidence'][0]}
    assert cast_disposition_subject.request({**claim,'facet':'relationships'},proof,evidence,packet['labels']) is None
    evidence['line']['mentions']=evidence['line']['mentions'][:1]
    assert cast_disposition_subject.request(claim,proof,evidence,packet['labels']) is None


def test_quoted_descriptions_are_excluded_from_the_independent_narrator_request():
    packet,claim,proof=fixture()
    row=packet['evidence'][0]
    row['speech']=[{'speaker':'nola','basis':'direct_attribution','start':18,'end':len(row['source']['text'])}]
    prepared=cast_disposition_subject.request(claim,proof,{'line':row},packet['labels'])
    assert 'cheerful' not in ' '.join(prepared['state']['exact_narration'])


def quoted_fixture(statement='Mira is stubborn.', *, basis='narrator_assertion', narration='She nodded sagely.'):
    words='“You would refuse to lose. You are too stubborn,” '
    text=words+narration
    row={'id':'line','source':{'block':'line','start':0,'end':len(text),'text':text},
         'chapter':'one','scene':1,'mentions':[],
         'speech':[{'speaker':'mira','basis':'direct_attribution','start':0,'end':len(words)}]}
    packet={'id':'quoted','role':'mira','labels':{'mira':'Mira','jon':'Jon'},'evidence':[row],
            'facets':['disposition'],'question':'Describe this person.',
            'review_disposition_subject':True,'disposition_subject_revision':2}
    claim={'facet':'disposition','basis':basis,'scope':'unclear','stance':'asserted',
           'statement':statement,'role':'mira','related_role':'jon','support':['line']}
    claim['id']=key(claim)[:24]
    return packet,claim,[{'evidence':'line','start':0,'end':len(text)}]


class QuotedReviewer:
    def __init__(self,people=()):self.people=list(people);self.requests=[]

    def decide(self,messages,schema,tokens):
        self.requests.append((messages,schema))
        if 'people' in schema['properties']:
            state=json.loads(messages[1]['content'])
            assert state['people']==['Mira']
            assert state['exact_narration']==['She nodded sagely.']
            assert 'You' not in ' '.join(state['exact_narration'])
            return {'people':self.people},{}
        lines=schema['properties']['c1']['properties']['witnesses']['items']['enum']
        return {'c1':{'verdict':'supported','scope':'unclear','witnesses':lines}},{}


@pytest.mark.parametrize('statement',['Mira is stubborn.','Mira refuses to lose.'])
def test_second_person_disposition_is_not_given_to_its_speaker_in_fresh_or_cached_review(statement):
    packet,claim,_=quoted_fixture(statement)
    original_speech=deepcopy(packet['evidence'][0]['speech'])
    model=QuotedReviewer()
    result=cast_claims.review(lambda:model,packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'
    assert len(model.requests)==2
    saved=ledger(packet,claim,result)
    assert not cast_claims.accepted([packet],saved)['mira']['claims']
    window=next(iter(saved['packets']['quoted']['windows'].values()))
    window['verdicts'][claim['id']]='supported'
    window['judgment'].pop('disposition_subject_reviews')
    assert not cast_claims.accepted([packet],saved)['mira']['claims']
    assert packet['evidence'][0]['speech']==original_speech


def test_empty_narration_cannot_establish_a_narrated_disposition():
    packet,claim,proof=quoted_fixture(narration='')
    prepared=cast_disposition_subject.request(claim,proof,{'line':packet['evidence'][0]},
                                             packet['labels'],revision=2)
    assert prepared=={'error':'unresolved_property_source'}


def test_first_person_self_report_keeps_its_separate_source_review():
    packet,claim,proof=quoted_fixture(statement='Mira refuses to lose.',basis='self_report')
    packet['evidence'][0]['source']['text']=packet['evidence'][0]['source']['text'].replace('You','I  ')
    assert cast_disposition_subject.request(claim,proof,{'line':packet['evidence'][0]},
                                             packet['labels'],revision=2) is None


def test_revision_one_keeps_its_previous_no_named_narrator_contract():
    packet,claim,proof=quoted_fixture()
    assert cast_disposition_subject.request(claim,proof,{'line':packet['evidence'][0]},packet['labels']) is None
    named,claim,proof=fixture()
    prepared=cast_disposition_subject.request(claim,proof,{'line':named['evidence'][0]},named['labels'])
    assert prepared['input_sha256']==key([1,prepared['state'],prepared['choices']])


def test_a_quote_does_not_erase_an_independently_named_narrator_trait():
    packet,claim,proof=quoted_fixture(narration='Mira was a stubborn, irrepressible companion.')
    row=packet['evidence'][0];start=row['source']['text'].index('Mira')
    row['mentions']=[{'role':'mira','start':start,'end':start+4}]
    prepared=cast_disposition_subject.request(claim,proof,{'line':row},packet['labels'],revision=2)
    assert prepared['state']['exact_narration']==['Mira was a stubborn, irrepressible companion.']
    audit={'input_sha256':prepared['input_sha256'],'people':['mira']}
    assert cast_disposition_subject.confirmed(audit,prepared,'mira')


def test_property_presence_precedes_a_single_candidate_that_the_owner_model_would_accept():
    packet,claim,_=quoted_fixture('Mira refuses to lose.')
    packet['disposition_subject_revision']=3

    class Presence(QuotedReviewer):
        def decide(self,messages,schema,tokens):
            if 'stated' in schema['properties']:
                state=json.loads(messages[1]['content'])
                assert state=={'property':'refuses to lose.','exact_narration':['She nodded sagely.']}
                return {'stated':'no'},{}
            # The earlier owner-only native pilot falsely returned Mira.
            assert 'people' not in schema['properties']
            return super().decide(messages,schema,tokens)

    result=cast_claims.review(lambda:Presence(['Mira']),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'
    audit=result[3]['disposition_subject_reviews'][claim['id']]
    assert audit['property_support']['stated']=='no' and audit['people']==[]
    assert not cast_claims.accepted([packet],ledger(packet,claim,result))['mira']['claims']


def test_present_quality_still_needs_its_own_person_and_bound_support():
    packet,claim,proof=fixture(owner='nola',statement='Nola plays pranks.')
    prepared=cast_disposition_subject.request(claim,proof,{'line':packet['evidence'][0]},
                                             packet['labels'],revision=3)

    class Presence(Reviewer):
        def decide(self,messages,schema,tokens):
            if 'stated' in schema['properties']:
                assert 'people' not in json.loads(messages[1]['content'])
                return {'stated':'yes'},{}
            return super().decide(messages,schema,tokens)

    audit=cast_disposition_subject.review(lambda:Presence(['Nola']),prepared)
    assert cast_disposition_subject.confirmed(audit,prepared,'nola')
    assert not cast_disposition_subject.confirmed(audit,prepared,'mira')
    del audit['property_support']
    assert not cast_disposition_subject.confirmed(audit,prepared,'nola')


@pytest.mark.parametrize('reply',[{'stated':'maybe'},{'stated':True},{}])
def test_invalid_property_support_cannot_keep_a_disposition(reply):
    packet,claim,proof=fixture()
    prepared=cast_disposition_subject.request(claim,proof,{'line':packet['evidence'][0]},
                                             packet['labels'],revision=3)

    class Bad:
        def decide(self,*_):return reply,{}

    audit=cast_disposition_subject.review(lambda:Bad(),prepared)
    assert audit['error']=='local_text_reply'
    assert not cast_disposition_subject.confirmed(audit,prepared,'mira')
