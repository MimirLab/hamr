"""A context anchor cannot become new evidence about the dossier subject."""
from copy import deepcopy
import json
import pytest
from audiobook import cast_claims,cast_evidence,cast_persona,dialogue_identity,planner
from audiobook.core import Block,Document,key
from audiobook.full_cast import Analysis

TEXT=('Mira Vale was the strongest unranked fighter. Her power froze stone. '
      'She carried a chain, like Jon, and could pull a cart. '
      'He saw the iron bend.')

def fixture():
    row={'id':'line','chapter':'one','scene':1,
         'source':{'block':'line','start':0,'end':len(TEXT),'text':TEXT},
         'speech':[],'mentions':[{'role':role,'start':TEXT.index(name),'end':TEXT.index(name)+len(name)}
                                for role,name in [('mira','Mira Vale'),('jon','Jon')]]}
    claim={'role':'mira','facet':'social_formation','basis':'narrator_assertion','scope':'identity',
           'stance':'asserted','statement':'Mira Vale was the strongest unranked fighter.',
           'support':['line'],'related_role':'jon'}
    claim['id']=key(claim)[:24]
    spans=[{'evidence':'line','start':TEXT.index(start),'end':TEXT.index(start)+len(start)}
           for start in [claim['statement'],'He saw the iron bend.']]
    packet={'id':'current','role':'mira','labels':{'mira':'Mira Vale','jon':'Jon'},
            'question':'Who is this person?','facets':['social_formation'],'group':'formation',
            'evidence':[row],'claim_scope':True,'keep_context_bridges':True}
    return packet,claim,spans

def scope(packet,claim,proof,**options):
    return cast_claims.proof_scope(claim,proof,{r['id']:r for r in packet['evidence']},
                                   packet['labels'],**options)

def test_added_observer_context_replays_without_losing_the_actual_character_fact():
    packet,claim,proof=fixture()
    first,old=scope(packet,claim,proof)
    assert first and not scope(packet,claim,old)[0]
    assert cast_claims.context_bridge_needed(packet['evidence'][0],'mira',packet['labels'])
    for _ in range(4):
        grounded,updated=scope(packet,claim,proof,keep_context_bridges=True)
        assert grounded
        if len(proof)>2:
            assert updated==proof
        proof=updated
    assert len(proof)==3

def test_observer_context_does_not_identify_the_character_as_a_participant():
    packet,claim,proof=fixture()
    grounded,_=scope(packet,claim,proof[1:],keep_context_bridges=True)
    assert not grounded

@pytest.mark.parametrize('extra',['She held a key.','He was hungry.'])
def test_an_independent_unbound_span_cannot_borrow_a_context_anchor(extra):
    packet,claim,proof=fixture()
    row={'id':'elsewhere','chapter':'two','scene':2,
         'source':{'block':'elsewhere','start':0,'end':len(extra),'text':extra},
         'speech':[],'mentions':[]}
    packet['evidence'].append(row)
    extra_proof=[*proof,{'evidence':'elsewhere','start':0,'end':len(extra)}]
    assert not scope(packet,claim,extra_proof,keep_context_bridges=True)[0]

class Reviewer:
    def decide(self,messages,schema,budget):
        state=json.loads(messages[1]['content'])
        lines={slot:text for row in state['evidence'].values() for slot,text in row['lines'].items()}
        chosen=[slot for slot,text in lines.items()
                if text.startswith(('Mira Vale was','He saw'))]
        assert len(chosen)==2
        return {slot:{'verdict':'supported','scope':'identity','witnesses':chosen}
                for slot in schema['properties']},{'fixture':'same primary proof'}

def test_fresh_review_and_saved_acceptance_keep_the_same_source_supported_claim():
    packet,claim,_=fixture()
    result=cast_claims.review(lambda:Reviewer(),packet,packet['evidence'],[claim])
    assert result[0][claim['id']]=='supported'
    verdicts,validity,witnesses,judgment=result
    ledger={'revision':cast_claims.REVISION,'persona_revision':cast_persona.REVISION,'packets':{
        packet['id']:{'role':'mira','completed':True,'windows':{'all':{
            'claims':[claim],'evidence':['line'],'verdicts':verdicts,'validity':validity,
            'witnesses':witnesses,'judgment':judgment}}}}}
    before=deepcopy(ledger)
    accepted=cast_claims.accepted([packet],ledger)['mira']
    assert set(accepted['claims'])=={claim['id']}
    assert not accepted['unresolved'] and ledger==before

def test_packet_upgrade_reuses_raw_proposals_and_preserves_other_source_bindings():
    doc=Document('The quay','text','observer-context',[
        Block('intro',TEXT,{}),Block('speech','“Stay here,” said Mira Vale.',{})])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira Vale'},'jon':{'label':'Jon'}}},
                   identity_revision=dialogue_identity.for_rules(planner.RULES),
                   source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    before=list(cast_evidence.packets(graph,4096,role_evidence_revision=63))
    after=list(cast_evidence.packets(graph,4096,role_evidence_revision=64))
    old={r['id']:r for r in before}
    changed=[r for r in after if r.get('keep_context_bridges')]
    assert changed
    for row in changed:
        previous=old[row['extraction_packet']]
        assert previous['evidence']==row['evidence']
        assert previous['facets']==row['facets'] and previous['question']==row['question']
        assert row['id']!=previous['id']
    assert [r for r in before if r['id'] not in {c['extraction_packet'] for c in changed}]==[
        r for r in after if not r.get('keep_context_bridges')]

