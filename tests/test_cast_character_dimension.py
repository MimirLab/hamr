"""Keep skills and bodies as character data without turning them into temperament."""
from copy import deepcopy
import json

import pytest

from audiobook import cast_actor,cast_character_dimension,cast_claims,cast_persona
from audiobook.core import key
from audiobook.local_text import ContextLimit


def fixture(text='Mira could sense the elemental currents.',statement='Mira has a gift for sensing elemental currents.'):
    row={'id':'line','source':{'block':'line','start':0,'end':len(text),'text':text},
         'chapter':'one','scene':1,'mentions':[{'role':'mira','start':0,'end':4}],'speech':[]}
    packet={'id':'packet','role':'mira','labels':{'mira':'Mira'},'evidence':[row],
            'facets':['disposition'],'question':'Character qualities',
            'disposition_dimension_revision':1,'named_subject_witnesses':True,'claim_scope':True}
    claim={'facet':'disposition','basis':'narrator_assertion','scope':'recurring_habit',
           'stance':'asserted','statement':statement,'role':'mira','related_role':None,'support':['line']}
    claim['id']=key(claim)[:24]
    return packet,claim


class Reviewer:
    def __init__(self,dimension,*,verdict='supported',scope='identity'):
        self.dimension=dimension;self.verdict=verdict;self.scope=scope;self.requests=[]

    def decide(self,messages,schema,tokens):
        self.requests.append((messages,schema))
        if 'dimension' in schema['properties']:
            state=json.loads(messages[1]['content'])
            assert state['exact_source'] and state['statement']
            return {'dimension':self.dimension},{'fixture':'dimension'}
        return {slot:{'verdict':self.verdict,'scope':self.scope,
                      'witnesses':fields['properties']['witnesses']['items']['enum']}
                for slot,fields in schema['properties'].items()},{'fixture':'independent source review'}


def ledger(packet,claims,result):
    verdicts,validity,witnesses,judgment=result
    return {'revision':cast_claims.REVISION,'persona_revision':cast_persona.REVISION,
            'packets':{packet['id']:{'role':packet['role'],'completed':True,'windows':{'w':{
                'evidence':['line'],'claims':claims,'verdicts':verdicts,'validity':validity,
                'witnesses':witnesses,'judgment':judgment}}}}}


def test_native_review_and_cached_replay_keep_the_ability_in_its_own_dimension():
    packet,claim=fixture();original=deepcopy(claim);model=Reviewer('knowledge')
    result=cast_claims.review(lambda:model,packet,packet['evidence'],[claim])
    assert len(model.requests)==2
    saved=ledger(packet,[claim],result)
    dossier=cast_claims.accepted([packet],saved)['mira']
    ability,=dossier['claims'].values()
    assert ability['facet']=='knowledge' and ability['statement']==claim['statement']
    assert ability['role']==claim['role'] and ability['support']==claim['support']
    assert ability['witnesses'] and ability['id']!=claim['id']
    assert claim==original and saved['packets']['packet']['windows']['w']['claims']==[original]
    assert not cast_persona.archetype_claims(dossier['claims'],dossier['evidence'])
    projection,_=cast_actor.project({'id':'mira','label':'Mira'}, {'claims':[ability],'sections':[]},casting_inference=True)
    assert not cast_actor.direct_dispositions(projection)


def test_a_real_personality_quality_survives_routing():
    packet,claim=fixture('Mira was a fun-loving prankster.','Mira is a fun-loving prankster.')
    result=cast_claims.review(lambda:Reviewer('disposition'),packet,packet['evidence'],[claim])
    dossier=cast_claims.accepted([packet],ledger(packet,[claim],result))['mira']
    trait,=dossier['claims'].values()
    assert trait['facet']=='disposition' and trait['statement']==claim['statement']
    assert cast_persona.archetype_claims(dossier['claims'],dossier['evidence'])


@pytest.mark.parametrize('dimension,text,statement',[
    ('embodiment','Mira had silver scales and wings.','Mira has scales and wings.'),
    ('public_mask','Mira hid cruelty behind public gentleness.','Mira conceals cruelty behind public gentleness.'),
])
def test_other_character_dimensions_keep_the_original_fact(dimension,text,statement):
    packet,claim=fixture(text,statement)
    result=cast_claims.review(lambda:Reviewer(dimension),packet,packet['evidence'],[claim])
    resolved,=cast_claims.accepted([packet],ledger(packet,[claim],result))['mira']['claims'].values()
    assert (resolved['facet'],resolved['statement'])==(dimension,statement)


@pytest.mark.parametrize('dimension',['event','temporary_state'])
def test_an_event_or_mood_cannot_be_promoted_to_identity_by_the_primary_judge(dimension):
    packet,claim=fixture('Mira was frightened during the ambush.','Mira was frightened during the ambush.')
    result=cast_claims.review(lambda:Reviewer(dimension),packet,packet['evidence'],[claim])
    assert result[1][claim['id']]==dimension
    saved=ledger(packet,[claim],result)
    saved['packets']['packet']['windows']['w']['validity'][claim['id']]='identity'
    resolved,=cast_claims.accepted([packet],saved)['mira']['claims'].values()
    assert resolved['scope']==dimension


def test_a_dimension_label_cannot_override_an_unsupported_source_judgment():
    packet,claim=fixture()
    result=cast_claims.review(lambda:Reviewer('knowledge',verdict='unsupported'),packet,packet['evidence'],[claim])
    assert not cast_claims.accepted([packet],ledger(packet,[claim],result))['mira']['claims']


def test_an_unsettled_routed_claim_keeps_the_original_proposal_identity():
    packet,claim=fixture()
    result=cast_claims.review(lambda:Reviewer('knowledge',verdict='ambiguous'),packet,packet['evidence'],[claim])
    dossier=cast_claims.accepted([packet],ledger(packet,[claim],result))['mira']
    assert not dossier['claims'] and dossier['unresolved'][0]['claim']==claim


def test_unclear_routing_stays_reviewable_without_becoming_a_durable_trait():
    packet,claim=fixture();model=Reviewer('unclear')
    result=cast_claims.review(lambda:model,packet,packet['evidence'],[claim])
    assert len(model.requests)==1 and result[0][claim['id']]=='ambiguous'
    dossier=cast_claims.accepted([packet],ledger(packet,[claim],result))['mira']
    assert not dossier['claims']
    assert dossier['unresolved'][0]['reason']=='character_dimension_uncertain'
    assert dossier['unresolved'][0]['claim']==claim


@pytest.mark.parametrize('change',['missing','source','claim'])
def test_saved_routing_is_bound_to_the_exact_proposal_and_source(change):
    packet,claim=fixture()
    result=cast_claims.review(lambda:Reviewer('knowledge'),packet,packet['evidence'],[claim])
    saved=ledger(packet,[claim],result)
    if change=='missing':saved['packets']['packet']['windows']['w']['judgment'].pop('character_dimension_reviews')
    elif change=='source':packet['evidence'][0]['source']['text']=packet['evidence'][0]['source']['text'].replace('sense','paint')
    else:
        claim['statement']='Mira is solemn.';claim['id']=key({k:v for k,v in claim.items() if k!='id'})[:24]
        window=saved['packets']['packet']['windows']['w']
        for field in ('verdicts','validity','witnesses'):window[field]={claim['id']:next(iter(window[field].values()))}
    assert not cast_claims.accepted([packet],saved)['mira']['claims']


def test_an_older_packet_keeps_its_original_facet_and_requires_no_classifier():
    packet,claim=fixture();packet.pop('disposition_dimension_revision');model=Reviewer('knowledge')
    result=cast_claims.review(lambda:model,packet,packet['evidence'],[claim])
    assert len(model.requests)==1
    resolved,=cast_claims.accepted([packet],ledger(packet,[claim],result))['mira']['claims'].values()
    assert resolved['facet']=='disposition'


@pytest.mark.parametrize('reply',[{}, {'dimension':'made_up'},{'dimension':None}])
def test_invalid_routing_reply_cannot_invent_a_dimension(reply):
    packet,claim=fixture();prepared=cast_character_dimension.request(claim,{'line':packet['evidence'][0]})
    class Bad:
        def decide(self,*_):return reply,{}
    audit=cast_character_dimension.review(lambda:Bad(),prepared)
    assert audit['error']=='local_text_reply'
    assert cast_character_dimension.apply(claim,audit,{'line':packet['evidence'][0]}) is None


def test_context_limit_withholds_only_the_unclassified_proposal():
    packet,claim=fixture();prepared=cast_character_dimension.request(claim,{'line':packet['evidence'][0]})
    class Limited:
        def decide(self,*_):raise ContextLimit('fixture context limit')
    audit=cast_character_dimension.review(lambda:Limited(),prepared)
    assert audit['error']=='context_limit'
    assert cast_character_dimension.apply(claim,audit,{'line':packet['evidence'][0]}) is None


def test_a_routed_ability_still_cannot_borrow_the_other_named_persons_description():
    packet,claim=fixture('Mira greeted Nola, a gifted navigator.','Mira is a gifted navigator.')
    packet.update(labels={'mira':'Mira','nola':'Nola'},review_disposition_subject=True,disposition_subject_revision=3)
    row=packet['evidence'][0];start=row['source']['text'].index('Nola');row['mentions'].append({'role':'nola','start':start,'end':start+4})
    class Other(Reviewer):
        def decide(self,messages,schema,tokens):
            if 'stated' in schema['properties']:return {'stated':'yes'},{}
            if 'people' in schema['properties']:return {'people':['Nola']},{}
            return super().decide(messages,schema,tokens)
    result=cast_claims.review(lambda:Other('knowledge'),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='ambiguous'
    saved=ledger(packet,[claim],result)
    saved['packets']['packet']['windows']['w']['verdicts'][claim['id']]='supported'
    assert not cast_claims.accepted([packet],saved)['mira']['claims']


def test_a_dimension_request_cannot_reuse_a_prior_primary_review_prefix():
    packet,claim=fixture();legacy={**packet,'id':'legacy'};legacy.pop('disposition_dimension_revision')
    saved={'revision':cast_claims.REVISION,'persona_revision':cast_persona.REVISION,'packets':{
        p['id']:{'role':'mira','completed':False,'windows':{key(['line'])[:24]:{
            'evidence':['line'],'claims':[claim],'extraction':{}}}}
        for p in (legacy,packet)}}
    class Uncached(Reviewer):
        def decide(self,*args,**kwargs):
            assert not kwargs.get('cache_prompt')
            return super().decide(*args)
    model=Uncached('knowledge')
    cast_claims.complete_packets(lambda:model,[legacy,packet],saved,lambda *_:None,reuse_review_prefix=True)
    assert len(model.requests)==3
