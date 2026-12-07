"""Unnamed labels resolve in source space independently of the assigned actor."""

from contextlib import closing
from copy import deepcopy
import json

import pytest

from audiobook import cast_ticket_check,cast_ticket_claims,cast_tickets
from audiobook.cli import main
from audiobook.core import Error,Store,digest
from audiobook.jobs import create


def fixture(actor='hall',local=True):
    source='"Wait!"'
    part={'block':'q','start':0,'end':len(source),'sha256':digest(source.encode())}
    expected={'id':None,'label':'the guard'}
    if local:expected['scope']='occurrence_scene'
    ticket={'parts':[part],'expected':expected}
    roles={'hall':{'label':'the guard','scope_scene':0},'road':{'label':'the guard','scope_scene':1}}
    blocks={'q':{'source':source}};decisions={'q':{'spoken':source}}
    readings={'q':[(0,len(source),actor)]}
    fragments=[{'parts':[part],'scene':0}]
    return ticket,roles,blocks,decisions,readings,fragments


@pytest.mark.parametrize('actor,status',[('hall','already_correct'),('road','still_wrong')])
def test_local_role_uses_the_source_scene_and_not_the_current_actor(actor,status):
    ticket,roles,blocks,decisions,readings,fragments=fixture(actor)
    scene=cast_ticket_check._ticket_scene(ticket,fragments)
    assert scene==0
    checked=cast_ticket_check._speaker_result(ticket,roles,blocks,decisions,readings,scene=scene)
    assert checked['status']==status and checked['expected_scene']==0


def test_legacy_free_label_still_requires_a_unique_identity():
    ticket,roles,blocks,decisions,readings,_=fixture(local=False)
    checked=cast_ticket_check._speaker_result(ticket,roles,blocks,decisions,readings)
    assert checked['status']=='inconclusive'
    assert 'expected_scene' not in checked


@pytest.mark.parametrize('case',['missing','two_scenes','unknown_scope','same_scene_duplicates','stale_source'])
def test_ambiguous_local_expectations_remain_inconclusive(case):
    ticket,roles,blocks,decisions,readings,fragments=fixture()
    if case=='missing':fragments=[]
    if case=='two_scenes':fragments.append({**fragments[0],'scene':1})
    if case=='unknown_scope':ticket['expected']['scope']='somewhere'
    if case=='same_scene_duplicates':roles['road']['scope_scene']=0
    if case=='stale_source':ticket['parts'][0]['sha256']=digest(b'Changed.')
    scene=cast_ticket_check._ticket_scene(ticket,fragments)
    checked=cast_ticket_check._speaker_result(ticket,roles,blocks,decisions,readings,scene=scene)
    assert checked['status']=='inconclusive'


def test_unscoped_and_local_same_labels_do_not_silently_choose_the_actual_actor():
    ticket,roles,blocks,decisions,readings,_=fixture()
    roles['road']['scope_scene']=None
    assert cast_ticket_check._speaker_result(ticket,roles,blocks,decisions,readings,scene=0)['status']=='inconclusive'


def test_local_alias_respects_the_canonical_speakers_scope():
    ticket,roles,blocks,decisions,readings,_=fixture('road')
    ticket['expected']['id']='retired'
    links=[{'kind':'alias','from_role':'retired','role':'road'}]
    assert cast_ticket_check._speaker_result(ticket,roles,blocks,decisions,readings,links,scene=0)['status']=='still_wrong'


def test_source_scene_must_agree_across_all_report_parts():
    ticket,_,_,_,_,fragments=fixture()
    second={**ticket['parts'][0],'block':'other'}
    ticket['parts'].append(second)
    fragments.append({'parts':[second],'scene':1})
    assert cast_ticket_check._ticket_scene(ticket,fragments) is None


def test_local_role_cli_rechecks_an_already_fixed_scene_without_claiming_it(tmp_path,capsys):
    source=tmp_path/'scenes.txt'
    source.write_text('"Wait!" said the guard.\n\n***\n\n"Come through!" said the guard.',encoding='utf-8')
    home=tmp_path/'state';store=Store(home)
    with closing(store.db):
        job=store.get(create(store,source,voice='cast:james-burke',policy={'full_cast':True})['job'])
        fragment=job['plan']['full_cast']['quotation_fragments'][0]
        part,=fragment['parts'];occurrence=f"{part['block']}:{part['start']}:{part['end']}"
        before=deepcopy(job)
        assert main(['--home',str(home),'cast','report',job['id'],occurrence,'--expect-revision','1',
                     '--expected','the guard','--local-role','--reason','The printed tag names the local guard.','--json'])==0
        identifier=json.loads(capsys.readouterr().out)['ticket']
        issue,=cast_tickets.inspect(store)['tickets']
        assert issue['expected']=={'id':None,'label':'the guard','scope':'occurrence_scene'}
        shared=tmp_path/'claims.sqlite'
        assert main(['--home',str(home),'cast','claim',identifier,'--verify','--owner','reviewer',
                     '--claim-store',str(shared),'--json'])==0
        checked=json.loads(capsys.readouterr().out)
        assert checked['checks'][0]['status']=='already_correct' and checked['claim'] is None
        assert store.get(job['id'])==before
        role=fragment['speaker']
        with pytest.raises(Error,match='descriptive label'):
            cast_tickets.report(store,job['id'],1,occurrence,role,'An exact ID needs no local label.',local_role=True)


def test_a_label_found_only_in_another_scene_is_not_preselected(tmp_path):
    source=tmp_path/'two.txt'
    source.write_text('"Wait!" said Mira.\n\n***\n\n"Come through!" said the guard.',encoding='utf-8')
    store=Store(tmp_path/'state')
    with closing(store.db):
        job=store.get(create(store,source,voice='cast:james-burke',policy={'full_cast':True})['job'])
        first=job['plan']['full_cast']['quotation_fragments'][0];part,=first['parts']
        occurrence=f"{part['block']}:{part['start']}:{part['end']}"
        row=cast_tickets.report(store,job['id'],1,occurrence,'the guard','The local role is missing.',local_role=True)
        issue,=cast_tickets.inspect(store)['tickets']
        assert issue['expected']['id'] is None
        result=cast_ticket_check.verify(store,[row['ticket']])
        assert result['checks'][0]['status']=='still_wrong'
