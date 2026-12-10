"""Refining an exact vocal action keeps its independently captured source facts."""
from copy import deepcopy

import pytest

from audiobook import planner
from audiobook.core import Error,digest
from test_cast_reactions import OPENING,book


def selected(tmp_path,text):
    _,document=book(tmp_path,'txt',OPENING,text)
    baseline=planner.plan(document,{'full_cast':{}})
    action,=[a for unit in baseline['utterances'] for a in unit.get('reactions_after',())]
    return document,baseline,action


def reviewed(document,action,**changes):
    entry={'source':dict(action['source']),'speaker':action['speaker'],'kind':action['kind'],
           'instruction':'Retain the selected actor and refine the emotional intention. No spoken words.',**changes}
    return {'full_cast':{},'document':{'source_sha256':document.source_sha256,
                                     'performance':{'vocal_reactions':[entry]}}}


@pytest.mark.parametrize('text',[
    'Mira let out a long, slow sigh.',
    'Mira gave a strangled gasp.',
    'Mira opened her mouth and let out a choked scream. A scream of agony and triumph all at once.',
])
def test_reviewed_exact_action_keeps_physical_and_expressive_source_qualifiers(tmp_path,text):
    document,baseline,action=selected(tmp_path,text)
    policy=reviewed(document,action)
    old=planner.plan(document,policy,rule_revision='faithful-564')
    current=planner.plan(document,policy)
    previous,=[a for unit in old['utterances'] for a in unit.get('reactions_after',())]
    updated,=[a for unit in current['utterances'] for a in unit.get('reactions_after',())]
    assert 'source_qualifiers' not in previous
    assert updated['source_qualifiers']==action['source_qualifiers']
    assert updated['source']==action['source'] and updated['speaker']==action['speaker']
    assert updated['instruction']==policy['document']['performance']['vocal_reactions'][0]['instruction']
    assert updated['execution_state']==previous['execution_state']
    for qualifier in updated['source_qualifiers']:
        span=qualifier['source'];source=document.blocks[-1].source[span['start']:span['end']]
        assert digest(source.encode())==span['sha256']
    assert [(u['text'],u['cast']['speaker']) for u in current['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in baseline['utterances']]


@pytest.mark.parametrize('change',('actor','kind','start','end'))
def test_reviewed_different_actor_kind_or_scope_does_not_borrow_qualifiers(tmp_path,change):
    document,baseline,action=selected(tmp_path,'Mira let out a long, slow sigh.')
    other=deepcopy(action)
    if change=='actor':
        other['speaker']=next(r['id'] for r in baseline['full_cast']['roles'] if r['label']=='Jon')
    elif change=='kind':
        other['kind']='groan'
    else:
        source=other['source']
        source[change]+=1
        source['sha256']=digest(document.blocks[-1].source[source['start']:source['end']].encode())
    if change=='start':
        with pytest.raises(Error,match='did not map to one narrated source occurrence'):
            planner.plan(document,reviewed(document,other))
        return
    result=planner.plan(document,reviewed(document,other))
    explicit,=[a for unit in result['utterances'] for a in unit.get('reactions_after',()) if a['manner']=='reviewed']
    assert 'source_qualifiers' not in explicit
    assert explicit['source']==other['source'] and explicit['speaker']==other['speaker']
    assert explicit['kind']==other['kind']
