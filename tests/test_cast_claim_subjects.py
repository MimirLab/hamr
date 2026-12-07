"""Narrated character observations retain their exact source participant."""
import re

import pytest

from audiobook import cast_claims
from audiobook.core import key


@pytest.mark.parametrize('lead',[
    'When a ship arrived, ',
    'Whenever the tide turned, ',
    'While the dock was quiet, ',
    'After the bell rang, ',
    'Before the next ferry, ',
    'Once the gate opened, ',
    'As the visitors entered, ',
    'Every time the lantern flashed, ',
    'Each time the clock chimed, ',
    'At first, ',
    'Once again, ',
    'But every time a ship arrived, ',
])
@pytest.mark.parametrize('target',['mira','nora'])
def test_temporal_introductions_keep_a_named_action_with_its_source_actor(lead,target):
    labels = {'mira':'Mira','nora':'Nora'}
    text = lead+'Nora updated the harbour ledger.'
    _check_review_and_saved(labels,text,'Nora updated the harbour ledger.',target,target=='nora')


@pytest.mark.parametrize('lead',[
    'Whenever Mira asked for a map, ',
    'Each time Mira asked for a map, ',
    'After Mira requested directions, ',
])
@pytest.mark.parametrize('statement',[
    'Nora handed Mira a chart.',
    'Nora handed her a chart.',
])
def test_a_temporal_witness_can_identify_the_genuine_recipient(lead,statement):
    labels = {'mira':'Mira','nora':'Nora'}
    _check_review_and_saved(labels,lead+'Nora handed her a chart.',statement,'mira',True)


def _check_review_and_saved(labels,text,statement,target,supported):
    # The target is present nearby, but the selected witness must establish their part.
    text = 'Mira checked the noticeboard. '+text
    mentions = [{'role':role,'start':m.start(),'end':m.end()}
                for role,name in labels.items() for m in re.finditer(r'\b'+name+r'\b',text)]
    row = {'id':'line','source':{'text':text},'chapter':'The harbour','scene':1,
           'mentions':mentions,'speech':[]}
    claim = {'role':target,'facet':'relationships','basis':'narrator_assertion','stance':'asserted',
             'scope':'event','statement':statement,'support':['line'],
             'related_role':'nora' if target!='nora' else None}
    claim['id'] = key(claim)[:24]
    packet = {'id':'participant','role':target,'labels':labels,'evidence':[row],
              'check_narrated_subject':True}

    class Reviewer:
        def decide(self,messages,schema,budget):
            return {slot:{'verdict':'supported','scope':'event',
                          'witnesses':fields['properties']['witnesses']['items']['enum'][-1:]}
                    for slot,fields in schema['properties'].items()},{}

    verdicts,validity,proof,_ = cast_claims.review(Reviewer,packet,[row],[claim])
    assert verdicts[claim['id']]==('supported' if supported else 'ambiguous')
    # An older cached model verdict must receive the same source-ownership check.
    saved = {'revision':cast_claims.REVISION,'packets':{packet['id']:{'windows':{'all':{
        'evidence':['line'],'claims':[claim],'validity':validity,'witnesses':proof,
        'verdicts':{claim['id']:'supported'}}}}}}
    result = cast_claims.accepted([packet],saved)[target]
    assert (claim['id'] in result['claims'])==supported
    if not supported:
        assert any(item['claim']['id']==claim['id'] for item in result['unresolved'])
