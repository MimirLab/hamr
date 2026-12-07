"""A semantic hit is a candidate passage, not a character identity witness."""
import pytest

from audiobook import cast_claims
from audiobook.core import key


def fixture(*,facet='public_mask'):
    text='She bottled up her stress. He seemed utterly reliable.'
    row={'id':'candidate','source':{'block':'candidate','start':0,'end':len(text),'text':text},
         'chapter':'one','scene':1,'mentions':[],'speech':[],
         'retrieval':{'channel':'semantic','rank':1,'character_link':'candidate'}}
    packet={'id':'packet','role':'mira','labels':{'mira':'Mira'},'evidence':[row],
            'facets':[facet],'question':'Describe the character.','check_retrieved_subject':True}
    claim={'facet':facet,'basis':'narrator_assertion','scope':'recurring_habit','stance':'inferred',
           'statement':'Mira is perceived as utterly reliable.','role':'mira','related_role':None,
           'support':['candidate']}
    claim['id']=key(claim)[:24]
    return packet,claim


class Reviewer:
    def decide(self,messages,schema,tokens):
        return {slot:{'verdict':'supported','scope':'recurring_habit',
                      'witnesses':field['properties']['witnesses']['items']['enum']}
                for slot,field in schema['properties'].items()},{}


def ledger(packet,claim,result):
    verdicts,validity,witnesses,judgment=result
    return {'revision':cast_claims.REVISION,'persona_revision':32,'packets':{
        packet['id']:{'role':'mira','completed':True,'windows':{'w':{
            'evidence':[r['id'] for r in packet['evidence']],'claims':[claim],
            'verdicts':verdicts,'validity':validity,'witnesses':witnesses,'judgment':judgment}}}}}


@pytest.mark.parametrize('facet',[
    'public_mask','disposition','speech_behavior','embodiment','knowledge','relationships','wants_and_costs'])
def test_an_unbound_search_hit_cannot_supply_any_kind_of_character_fact(facet):
    packet,claim=fixture(facet=facet)
    result=cast_claims.review(lambda:Reviewer(),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'
    saved=ledger(packet,claim,result)
    saved['packets']['packet']['windows']['w']['verdicts'][claim['id']]='supported'
    dossier=cast_claims.accepted([packet],saved)['mira']
    assert not dossier['claims']
    assert dossier['unresolved'][0]['reason']=='unanchored_semantic_subject'


def test_legacy_retrieval_receipts_keep_their_original_review_contract():
    packet,claim=fixture();packet.pop('check_retrieved_subject')
    result=cast_claims.review(lambda:Reviewer(),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    assert cast_claims.accepted([packet],ledger(packet,claim,result))['mira']['claims']


@pytest.mark.parametrize('kind',['named','viewpoint','self_report','attached','ordinary'])
def test_structurally_owned_source_keeps_its_character_fact(kind):
    packet,claim=fixture(facet='disposition');row=packet['evidence'][0]
    if kind=='named':
        row['source']['text']='Mira was habitually patient.'
        row['mentions']=[{'role':'mira','start':0,'end':4}]
    elif kind=='viewpoint':
        row['source']['text']='I have always been patient.';row['viewpoint']={'speaker':'mira'}
    elif kind=='self_report':
        row['source']['text']='“I have always been patient.”'
        row['speech']=[{'speaker':'mira','start':0,'end':len(row['source']['text']),'basis':'direct_attribution'}]
        claim['basis']='self_report';claim['stance']='claimed'
    elif kind=='attached':row['retrieval']['character_link']='attached'
    else:row.pop('retrieval')
    row['source']['end']=len(row['source']['text'])
    claim['statement']='Mira has always been patient.'
    claim['id']=key({k:v for k,v in claim.items() if k!='id'})[:24]
    result=cast_claims.review(lambda:Reviewer(),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    assert cast_claims.accepted([packet],ledger(packet,claim,result))['mira']['claims']


def reflection():
    packet,claim=fixture(facet='disposition');row=packet['evidence'][0]
    row['source']['text']='She had always been patient.';row['source']['end']=len(row['source']['text'])
    row['narrative_link']={'role':'mira','anchors':['before','after']}
    for identifier,words in [('before','Mira arrived.'),('after','Mira departed.')]:
        packet['evidence'].append({'id':identifier,'source':{'block':identifier,'start':0,'end':len(words),'text':words},
                                   'chapter':'one','scene':1,'mentions':[{'role':'mira','start':0,'end':4}],'speech':[]})
    claim['support']=['before','candidate','after'];claim['statement']='Mira was habitually patient.'
    claim['id']=key({k:v for k,v in claim.items() if k!='id'})[:24]
    return packet,claim


def test_a_pronoun_reflection_keeps_both_exact_identity_witnesses():
    packet,claim=reflection()
    result=cast_claims.review(lambda:Reviewer(),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    saved=ledger(packet,claim,result)
    assert cast_claims.accepted([packet],saved)['mira']['claims']
    window=saved['packets']['packet']['windows']['w']
    window['witnesses'][claim['id']]=[p for p in window['witnesses'][claim['id']] if p['evidence']!='after']
    assert not cast_claims.accepted([packet],saved)['mira']['claims']


def test_a_name_elsewhere_in_the_search_window_does_not_ground_the_selected_pronoun():
    packet,claim=fixture();row=packet['evidence'][0]
    row['source']['text']+=' Mira arrived.';row['source']['end']=len(row['source']['text'])
    start=row['source']['text'].index('Mira');row['mentions']=[{'role':'mira','start':start,'end':start+4}]
    proof=[{'evidence':'candidate','start':0,'end':start}]
    assert not cast_claims.retrieved_portrayal_supported(claim,proof,{'candidate':row},candidate_only=True)
