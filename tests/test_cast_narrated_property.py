"""Quoted content about an addressee is not a narrator's description of its speaker."""
from copy import deepcopy
import json

import pytest

from audiobook import cast_claims,cast_narrated_property,cast_persona
from audiobook.core import key
from audiobook.local_text import ContextLimit


def fixture(statement='Mira has wings.', *, facet='embodiment', words='You have wings.',
            narration='', basis='narrator_assertion'):
    text='“'+words+'”'+(' '+narration if narration else '')
    end=len(words)+2
    row={'id':'line','source':{'block':'line','start':0,'end':len(text),'text':text},
         'chapter':'one','scene':1,'speech':[{'speaker':'mira','basis':'direct_attribution','start':0,'end':end}],
         'mentions':[]}
    if narration:
        start=text.index('Mira',end)
        row['mentions']=[{'role':'mira','start':start,'end':start+4}]
        row['reporting']=[{'start':end+1,'end':len(text)}]
    packet={'id':'packet','role':'mira','labels':{'mira':'Mira','nola':'Nola'},'evidence':[row],
            'facets':[facet],'question':'Describe this character.','narrated_property_revision':2}
    claim={'role':'mira','facet':facet,'basis':basis,'scope':'unclear','stance':'claimed',
           'statement':statement,'support':['line'],'related_role':None}
    claim['id']=key(claim)[:24]
    proof=[{'evidence':'line','start':0,'end':len(text)}]
    return packet,claim,proof


class Reviewer:
    def __init__(self,kind='property', *, people=('Mira',), present='yes'):
        self.kind=kind;self.people=list(people);self.present=present;self.requests=[]

    def decide(self,messages,schema,tokens):
        self.requests.append((messages,schema))
        state=json.loads(messages[1]['content'])
        if 'kind' in schema['properties']:
            assert set(state)=={'observation','scope'}
            assert 'Mira' not in state['observation'] and 'You' not in state['observation']
            return {'kind':self.kind},{'fixture':'independent observation type'}
        if 'stated' in schema['properties']:
            assert set(state)=={'property','exact_narration'}
            assert 'You have wings' not in ' '.join(state['exact_narration'])
            return {'stated':self.present},{}
        if 'people' in schema['properties']:
            return {'people':self.people},{}
        return {slot:{'verdict':'supported','scope':'unclear',
                      'witnesses':field['properties']['witnesses']['items']['enum']}
                for slot,field in schema['properties'].items()},{'fixture':'primary reviewer'}


def ledger(packet,claim,result):
    verdicts,validity,witnesses,judgment=result
    return {'revision':cast_claims.REVISION,'persona_revision':cast_persona.REVISION,'packets':{
        packet['id']:{'role':packet['role'],'completed':True,'windows':{'w':{
            'evidence':['line'],'claims':[claim],'verdicts':verdicts,'validity':validity,
            'witnesses':witnesses,'judgment':judgment}}}}}


@pytest.mark.parametrize('facet,statement,words',[
    ('embodiment','Mira has wings.','You have wings.'),
    ('knowledge','Mira knows the route.','You know the route.'),
    ('social_formation','Mira was born in Japan.','You were born in Japan.'),
    ('speech_behavior','Mira has a deep voice.','You have a deep voice.'),
])
def test_a_supported_second_person_property_is_withheld_without_narrated_evidence(facet,statement,words):
    packet,claim,_=fixture(statement,facet=facet,words=words)
    before=deepcopy(packet)
    legacy={k:v for k,v in packet.items() if k!='narrated_property_revision'}
    assert cast_claims.review(lambda:Reviewer(),legacy,packet['evidence'],[claim])[0][claim['id']]=='supported'
    result=cast_claims.review(lambda:Reviewer(),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'
    audit=result[3]['narrated_property_reviews'][claim['id']]
    assert audit['reason']=='no_narrated_property'
    saved=ledger(packet,claim,result)
    window=saved['packets']['packet']['windows']['w']
    window['verdicts'][claim['id']]='supported'
    assert not cast_claims.accepted([packet],saved)['mira']['claims']
    window['judgment'].pop('narrated_property_reviews')
    assert not cast_claims.accepted([packet],saved)['mira']['claims']
    assert packet==before


def test_a_literal_utterance_observation_keeps_its_speaker_and_cached_audit():
    packet,claim,_=fixture('Mira speaks in capital letters.',facet='speech_behavior',words='YOU HAVE WINGS.')
    model=Reviewer('utterance')
    result=cast_claims.review(lambda:model,packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    saved=ledger(packet,claim,result)
    assert cast_claims.accepted([packet],saved)['mira']['claims']
    assert len(model.requests)==3
    # A different quotation cannot reuse the audit just because the narrator
    # remainder and speaker labels happen to be the same.
    changed=deepcopy(packet)
    changed['evidence'][0]['source']['text']=changed['evidence'][0]['source']['text'].lower()
    assert not cast_claims.accepted([changed],saved)['mira']['claims']


def test_the_utterance_owner_is_checked_independently_of_the_proposed_person():
    packet,claim,_=fixture('Mira asks where the door is.',facet='speech_behavior',words='Where is the door?')
    result=cast_claims.review(lambda:Reviewer('utterance',people=[]),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'


def test_a_reporting_clause_can_establish_an_actual_acoustic_property():
    packet,claim,_=fixture('Mira has a deep voice.',facet='speech_behavior',
                          narration='Mira said in her deep, booming voice.')
    row=packet['evidence'][0]
    prepared=cast_narrated_property.request(claim,[{'evidence':'line','start':0,'end':len(row['source']['text'])}],
                                           {'line':row},packet['labels'])
    assert prepared['narration']['state']['exact_narration']==['Mira said in her deep, booming voice.']
    result=cast_claims.review(lambda:Reviewer(),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    assert cast_claims.accepted([packet],ledger(packet,claim,result))['mira']['claims']


@pytest.mark.parametrize('apostrophe',["'",'’'])
def test_a_possessive_voice_property_keeps_its_original_person(apostrophe):
    packet,claim,proof=fixture('Mira'+apostrophe+'s voice is clipped.',facet='speech_behavior',
                              words='Good.',narration='Mira said. One clipped syllable.')
    prepared=cast_narrated_property.request(claim,proof,{'line':packet['evidence'][0]},packet['labels'])
    assert prepared['state']['property']=='their voice is clipped.'
    result=cast_claims.review(lambda:Reviewer(),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    assert cast_claims.accepted([packet],ledger(packet,claim,result))['mira']['claims']


def test_possessive_parsing_retains_the_actual_possessed_person_or_property():
    packet,claim,proof=fixture("Mira's daughter has wings.")
    prepared=cast_narrated_property.request(claim,proof,{'line':packet['evidence'][0]},packet['labels'])
    assert prepared['state']['property']=='their daughter has wings.'
    assert prepared['state']['property']!='has wings.'


@pytest.mark.parametrize('apostrophe',["'",'’'])
def test_a_full_possessive_name_does_not_fall_through_to_a_different_short_named_role(apostrophe):
    packet,claim,proof=fixture('Mira Vale'+apostrophe+'s voice is clipped.',facet='speech_behavior',
                              words='Good.',narration='Mira Vale said. One clipped syllable.')
    packet['labels']={'mira':'Mira Vale','other':'Mira'}
    mention=packet['evidence'][0]['mentions'][0]
    mention['end']=mention['start']+len('Mira Vale')
    prepared=cast_narrated_property.request(claim,proof,{'line':packet['evidence'][0]},packet['labels'])
    assert prepared['state']['property']=='their voice is clipped.'
    assert prepared['narration']['choices']=={'Mira Vale':'mira'}
    result=cast_claims.review(lambda:Reviewer(people=['Mira Vale']),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    assert cast_claims.accepted([packet],ledger(packet,claim,result))['mira']['claims']


def test_a_narrator_mention_does_not_borrow_the_property_from_the_quote():
    packet,claim,_=fixture(narration='Mira smiled at the guard.')
    result=cast_claims.review(lambda:Reviewer(present='no'),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'


@pytest.mark.parametrize('kind',['property','utterance'])
def test_an_uncertain_type_cannot_reuse_a_positive_support_result(kind):
    statement='Mira says she has wings.' if kind=='utterance' else 'Mira has wings.'
    packet,claim,proof=fixture(statement,narration='Mira spread her wings.')
    prepared=cast_narrated_property.request(claim,proof,{'line':packet['evidence'][0]},packet['labels'])
    audit=cast_narrated_property.review(lambda:Reviewer(kind),prepared)
    assert cast_narrated_property.confirmed(audit,prepared,'mira')
    audit['kind']='unclear'
    assert not cast_narrated_property.confirmed(audit,prepared,'mira')


def test_explicit_self_reports_keep_their_separate_review_contract():
    packet,claim,proof=fixture(words='I have wings.',basis='self_report')
    assert cast_narrated_property.request(claim,proof,{'line':packet['evidence'][0]},packet['labels']) is None
    model=Reviewer()
    result=cast_claims.review(lambda:model,packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported' and len(model.requests)==1


def test_unquoted_properties_do_not_start_an_unneeded_dialogue_review():
    packet,claim,proof=fixture();packet['evidence'][0]['speech']=[]
    assert cast_narrated_property.request(claim,proof,{'line':packet['evidence'][0]},packet['labels']) is None


def test_legacy_property_receipts_keep_their_prior_subject_contract():
    packet,claim,proof=fixture("Mira's voice is clipped.",facet='speech_behavior',
                              narration='Mira said in a clipped voice.')
    evidence={'line':packet['evidence'][0]}
    assert cast_narrated_property.request(claim,proof,evidence,packet['labels'],revision=1)=={
        'error':'unresolved_property_subject'}
    assert 'error' not in cast_narrated_property.request(claim,proof,evidence,packet['labels'],revision=2)


@pytest.mark.parametrize('reply',[{}, {'kind':'person'}, {'kind':True}])
def test_malformed_observation_types_fail_closed(reply):
    packet,claim,proof=fixture()
    prepared=cast_narrated_property.request(claim,proof,{'line':packet['evidence'][0]},packet['labels'])
    class Bad:
        def decide(self,*_):return reply,{}
    audit=cast_narrated_property.review(lambda:Bad(),prepared)
    assert audit['error']=='local_text_reply'
    assert not cast_narrated_property.confirmed(audit,prepared,'mira')


def test_context_exhaustion_leaves_the_property_unresolved():
    packet,claim,proof=fixture()
    prepared=cast_narrated_property.request(claim,proof,{'line':packet['evidence'][0]},packet['labels'])
    class Full:
        def decide(self,*_):raise ContextLimit('The bounded source window is full.')
    audit=cast_narrated_property.review(lambda:Full(),prepared)
    assert audit['error']=='context_limit' and not cast_narrated_property.confirmed(audit,prepared,'mira')
