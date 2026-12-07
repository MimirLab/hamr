"""Review-only upgrades keep compatible proposals without inheriting old judgments."""
from copy import deepcopy

import pytest

from audiobook import cast_analysis,cast_claims,cast_evidence,dialogue_identity,planner
from audiobook.core import Block,Document,key
from audiobook.full_cast import Analysis


def source(identifier):
    text='Mira unfolded her wings.'
    return {'id':identifier,'source':{'block':identifier,'start':0,'end':len(text),'text':text},
            'chapter':'one','scene':1,'mentions':[{'role':'mira','start':0,'end':4}],'speech':[]}


def claim(ids, statement='Mira has wings.'):
    value={'role':'mira','facet':'embodiment','basis':'narrator_assertion','scope':'identity',
           'stance':'asserted','statement':statement,'support':list(ids),'related_role':None}
    return {**value,'id':key(value)[:24]}


def window(ids, *, claims=None, split=False):
    row={'evidence':list(ids),'extraction':{'origin':'saved extraction'}}
    if split:
        row['split']=True
    else:
        row['claims']=[claim(ids)] if claims is None else claims
        row['verdicts']={card['id']:'supported' for card in row['claims']}
        row['validity']={card['id']:'identity' for card in row['claims']}
        row['judgment']={'old':'must not be copied'}
        row['witnesses']={card['id']:[] for card in row['claims']}
    return key(list(ids))[:24],row


def packet(ids=('line',)):
    return {'id':'current','role':'mira','labels':{'mira':'Mira'},'evidence':[source(i) for i in ids],
            'facets':['embodiment'],'question':'Describe this person.',
            'extraction_packet':'missing-intermediate','extraction_prior_packets':['old']}


def no_extraction(monkeypatch):
    def unexpected(*_):raise AssertionError('A compatible saved extraction was discarded.')
    monkeypatch.setattr(cast_claims,'extract',unexpected)


def reviewer(calls):
    def review(acquire, request, evidence, claims):
        calls.append((request['id'],[row['id'] for row in evidence],deepcopy(claims)))
        return ({card['id']:'ambiguous' for card in claims},
                {card['id']:'identity' for card in claims},
                {card['id']:[{'evidence':evidence[0]['id'],'start':0,
                             'end':len(evidence[0]['source']['text'])}] for card in claims},
                {'fresh':'review'})
    return review


def test_skipped_review_upgrade_reuses_proposals_and_runs_new_judgments(monkeypatch):
    current=packet();wid,old=window(['line'])
    ledger={'packets':{'old':{'role':'mira','completed':True,'windows':{wid:old}}}}
    original=deepcopy(ledger['packets']['old'])
    no_extraction(monkeypatch);calls=[]
    cast_claims.complete(object,current,ledger,lambda *_:None,review_window=reviewer(calls))
    new=ledger['packets']['current']['windows'][wid]
    assert len(calls)==1 and calls[0][2]==old['claims']
    assert new['claims']==old['claims'] and new['extraction']==old['extraction']
    assert new['judgment']=={'fresh':'review'}
    assert set(new['verdicts'].values())=={'ambiguous'}
    assert ledger['packets']['old']==original
    new['claims'][0]['statement']='A changed target cannot edit the archived extraction.'
    assert ledger['packets']['old']==original


def test_newest_available_empty_extraction_wins_over_older_nonempty_work(monkeypatch):
    current=packet();current['extraction_packet']='newer'
    wid,older=window(['line']);_,newer=window(['line'],claims=[])
    ledger={'packets':{name:{'role':'mira','completed':True,'windows':{wid:row}}
                       for name,row in [('old',older),('newer',newer)]}}
    no_extraction(monkeypatch);calls=[]
    cast_claims.complete(object,current,ledger,lambda *_:None,review_window=reviewer(calls))
    assert calls[0][2]==[] and ledger['packets']['current']['windows'][wid]['claims']==[]


def test_partial_split_extractions_reuse_the_nearest_available_window(monkeypatch):
    current=packet(('left','right'));current['extraction_packet']='partial'
    parent_id,parent=window(['left','right'],split=True)
    left_id,left=window(['left']);right_id,right=window(['right'])
    earlier_left=deepcopy(left);earlier_left['extraction']={'origin':'older left'}
    ledger={'packets':{
        'partial':{'role':'mira','completed':False,'windows':{parent_id:parent,left_id:left}},
        'old':{'role':'mira','completed':True,'windows':{parent_id:parent,left_id:earlier_left,right_id:right}}}}
    no_extraction(monkeypatch);calls=[]
    cast_claims.complete(object,current,ledger,lambda *_:None,review_window=reviewer(calls))
    assert [ids for _,ids,_ in calls]==[['left'],['right']]
    saved=ledger['packets']['current']['windows']
    assert saved[left_id]['extraction']==left['extraction']
    assert saved[right_id]['extraction']==right['extraction']
    assert all(saved[wid]['judgment']=={'fresh':'review'} for wid in (left_id,right_id))


@pytest.mark.parametrize('mismatch',['role','missing_evidence','order','claim_support','claim_role','window_binding'])
def test_incompatible_saved_window_cannot_supply_new_character_evidence(monkeypatch,mismatch):
    current=packet(('left','right'));wid,old=window(['left','right'])
    entry={'role':'mira','completed':True,'windows':{wid:old}}
    if mismatch=='role':entry['role']='another-person'
    elif mismatch=='missing_evidence':old['evidence']=['foreign']
    elif mismatch=='order':old['evidence']=['right','left']
    elif mismatch=='claim_role':old['claims'][0]['role']='another-person'
    elif mismatch=='window_binding':old['evidence']=['left']
    else:old['claims'][0]['support']=['foreign']
    ledger={'packets':{'old':entry}};extracted=[]
    def fresh(runtime,request,evidence):
        extracted.append([r['id'] for r in evidence]);return [],{'origin':'new extraction'}
    monkeypatch.setattr(cast_claims,'extract',fresh)
    cast_claims.complete(object,current,ledger,lambda *_:None,review_window=reviewer([]))
    assert extracted==[['left','right']]
    assert ledger['packets']['current']['windows'][wid]['extraction']=={'origin':'new extraction'}


def test_narrator_formation_extraction_keeps_its_distinct_window_binding():
    current=packet();_,saved=window(['line'])
    saved['formation_only']=True
    identifier=key(['narrator_formation',['line']])[:24]
    result=cast_claims.prior_extraction_windows(current,{
        'old':{'role':'mira','windows':{identifier:saved}}})
    assert set(result)=={identifier}
    assert result[identifier]['formation_only'] is True
    assert result[identifier]['claims']==saved['claims']
    assert not {'verdicts','judgment','validity','witnesses'}.intersection(result[identifier])


def test_refresh_preserves_all_compatible_predecessors_and_unrelated_current_work():
    current=packet();wid,old=window(['line'])
    other={'id':'other-current','role':'other'}
    receipt={'dossier':{'complete':True,'packets':{
        'old':{'role':'mira','completed':True,'windows':{wid:old}},
        'other-current':{'role':'other','completed':True,'windows':{}},
        'obsolete':{'role':'mira','windows':{}}},'personas':{'mira':{},'other':{'keep':True}}}}
    original=deepcopy(receipt['dossier']['packets']['old'])
    cast_analysis.refresh_dossier_work([current,other],receipt,{'mira'})
    assert set(receipt['dossier']['packets'])=={'old','other-current'}
    assert receipt['dossier']['packets']['old']==original
    assert receipt['dossier']['personas']=={'other':{'keep':True}}
    assert receipt['dossier']['complete'] is False


def graph():
    doc=Document('The quay','text','extraction-lineage',[
        Block('intro','Mira greeted Jon at the quay.',{}),
        Block('speech','“True freedom means leaving before anyone can ask for an explanation,” said Mira to Jon.',{})])
    return Analysis(doc,{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}}},
                    identity_revision=dialogue_identity.for_rules(planner.RULES),
                    source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])


def test_generated_review_aliases_reach_a_skipped_revision_without_changing_current_requests():
    analysis=graph()
    old=list(cast_evidence.packets(analysis,4096,role_evidence_revision=60))
    previous=list(cast_evidence.packets(analysis,4096,role_evidence_revision=62))
    latest=list(cast_evidence.packets(analysis,4096,role_evidence_revision=63))
    assert old and len(old)==len(previous)==len(latest)
    for oldest,before,after in zip(old,previous,latest,strict=True):
        aliases=after.get('extraction_prior_packets',[])
        assert {k:v for k,v in after.items() if k!='extraction_prior_packets'}==before
        assert not ('extraction_prior_packets' in before)
        if before['id']!=oldest['id']:
            assert oldest['id'] in [after.get('extraction_packet'),*aliases]
        assert len(set(aliases))==len(aliases)
        assert after['id'] not in aliases and after.get('extraction_packet') not in aliases


def test_incompatible_extraction_changes_break_the_predecessor_chain():
    analysis=graph()
    before=list(cast_evidence.packets(analysis,4096,role_evidence_revision=32))
    reset=list(cast_evidence.packets(analysis,4096,role_evidence_revision=33))
    latest=list(cast_evidence.packets(analysis,4096,role_evidence_revision=63))
    outlook={row['role']:row for row in latest if row['group']=='outlook'}
    assert outlook
    old={row['role']:row for row in before if row['group']=='outlook'}
    new={row['role']:row for row in reset if row['group']=='outlook'}
    for role,row in outlook.items():
        aliases=[row.get('extraction_packet'),*row.get('extraction_prior_packets',())]
        assert old[role]['id'] not in aliases and new[role]['id'] in aliases
