"""Exercise shared attribution ownership through independent ticket copies."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from threading import Barrier

import pytest

from audiobook import cast_ticket_claims, cast_tickets
from audiobook.cli import main
from audiobook.core import Error, Store, digest


def saved_ticket(home, start, end, *, source='edition', expected='Ada'):
    job = {'id':home.name,'revision':1,'document':{'source_sha256':digest(source.encode())},
           'plan':{'plan_sha256':digest(home.name.encode()),'rule_revision':'faithful-395'}}
    part = {'block':'opening','start':start,'end':end,'sha256':digest(f'{start}:{end}'.encode())}
    issue = cast_tickets.ticket(job,[part],{'id':'narrator','label':'Narrator'},
                               {'id':None,'label':expected},'The source names the speaker.',origin='source_review')
    with closing(Store(home).db) as db,db:
        cast_tickets.save(db,[issue])
    return issue['id']


def test_local_cli_shows_and_finishes_claims_across_private_job_copies(tmp_path,capsys):
    first,second = tmp_path/'first',tmp_path/'second'
    shared = tmp_path/'shared'/'cast-claims.sqlite'
    one = saved_ticket(first,4,17)
    two = saved_ticket(second,9,11,expected='Ben')
    assert one!=two

    def run(action,*args,status=0,home=first):
        assert main(['--home',str(home),'cast',action,*args,'--claim-store',str(shared),'--json'])==status
        return json.loads(capsys.readouterr().out)

    assert run('claims')['claims']==[] and not shared.exists()
    record = run('claim',one,'--owner','thread-A')
    assert record['status']=='claimed'
    assert run('claim',one,'--owner','thread-A')==record
    listed, = run('tickets',home=second)['tickets']
    assert listed['claims']==[{'id':record['id'],'owner':'thread-A','status':'claimed'}]
    assert run('claim',two,'--owner','thread-B',home=second,status=2)['error']['code']=='cast_claim_conflict'
    assert run('release-claim',record['id'],'--owner','thread-B',status=2)['error']['code']=='cast_claim_owner'

    finished = run('complete-claim',record['id'],'--owner','thread-A','--result','verified commit')
    assert finished['status']=='completed' and finished['result']=='verified commit'
    assert run('claim',two,'--owner','thread-B',home=second,status=2)['error']['code']=='cast_claim_completed'
    reopened = run('claim',two,'--owner','thread-B','--reopen',home=second)
    assert reopened['id']!=record['id']
    assert run('claim',two,'--owner','thread-B',home=second)==reopened
    assert run('release-claim',reopened['id'],'--owner','thread-B')['status']=='released'
    assert run('claims')['claims']==[finished]
    with closing(Store(second).db) as db:
        assert json.loads(db.execute('SELECT payload FROM cast_tickets').fetchone()[0])['status']=='open'


def test_claiming_batches_is_all_or_nothing_and_allows_unrelated_ranges(tmp_path):
    home = tmp_path/'job'
    shared = tmp_path/'claims.sqlite'
    held = saved_ticket(home,0,8)
    overlapping = saved_ticket(home,7,9)
    adjacent = saved_ticket(home,8,16)
    elsewhere = saved_ticket(home,0,8,source='different edition')
    store = Store(home)
    with closing(store.db):
        first = cast_ticket_claims.claim(store,shared,[held],'one')
        with pytest.raises(Error,match='overlapping source ranges'):
            cast_ticket_claims.claim(store,shared,[overlapping,adjacent,elsewhere],'two')
        assert cast_ticket_claims.claims(shared)['claims']==[first]
        second = cast_ticket_claims.claim(store,shared,[adjacent,elsewhere],'two')
        assert second['tickets']==sorted([adjacent,elsewhere])


def test_simultaneous_claims_from_two_job_copies_have_one_winner(tmp_path):
    shared = tmp_path/'claims.sqlite'
    first,second = tmp_path/'first',tmp_path/'second'
    one = saved_ticket(first,40,55)
    two = saved_ticket(second,48,60,expected='Ben')
    start = Barrier(2)

    def attempt(home,identifier):
        store = Store(home)
        with closing(store.db):
            start.wait(timeout=10)
            try:
                return cast_ticket_claims.claim(store,shared,[identifier],home.name)
            except Error as exc:
                return exc.code

    with ThreadPoolExecutor(max_workers=2) as workers:
        left=workers.submit(attempt,first,one)
        right=workers.submit(attempt,second,two)
        results=[left.result(),right.result()]
    winner, = [result for result in results if isinstance(result,dict)]
    assert results.count('cast_claim_conflict')==1
    assert cast_ticket_claims.claims(shared)['claims']==[winner]


def test_source_only_claim_logs_the_replay_mode_and_reserves_only_reproduced_tickets(tmp_path,capsys,monkeypatch):
    from audiobook import cast_ticket_check

    home = tmp_path/'source'
    shared = tmp_path/'claims.sqlite'
    still_wrong = saved_ticket(home,0,8)
    already_correct = saved_ticket(home,10,15)
    args = ['--home',str(home),'cast','claim',still_wrong,already_correct,
            '--owner','worker','--claim-store',str(shared),'--json']

    def verify(store, tickets, *, source_only=False):
        states = ('still_wrong','already_correct') if source_only else ('already_correct','already_correct')
        mode = 'source_only' if source_only else 'saved_analysis'
        return {'schema_version':1,'checks':[
            {'ticket':ticket,'mode':mode,'status':state} for ticket,state in zip(tickets,states,strict=True)]}

    monkeypatch.setattr(cast_ticket_check,'verify',verify)
    assert main([*args,'--verify'])==0
    saved_model = json.loads(capsys.readouterr().out)
    assert saved_model['claim'] is None
    assert {row['mode'] for row in saved_model['checks']}=={'saved_analysis'}
    assert main([*args,'--source-only'])==0
    source = json.loads(capsys.readouterr().out)
    assert source['claim']['tickets']==[still_wrong]
    assert {row['mode'] for row in source['checks']}=={'source_only'}
    recorded = cast_ticket_claims.claims(shared)
    assert recorded['claims']==[source['claim']]
    assert len(recorded['checks'])==4
    assert {row['mode'] for row in recorded['checks']}=={'source_only','saved_analysis'}


def test_verify_replays_current_rules_without_overriding_the_exact_tickets(tmp_path,capsys):
    from copy import deepcopy

    from audiobook.cast_review import block_map, source_parts
    from audiobook.jobs import create, document
    from audiobook.planner import plan

    home = tmp_path/'check'
    source = tmp_path/'scene.txt'
    source.write_text('“Follow me,” said Ada Vale.\n\n“Wait here,” said Ben Orr.',encoding='utf-8')
    store = Store(home)
    with closing(store.db):
        job=store.get(create(store,source,voice='cast:james-burke',policy={'full_cast':{}})['job'])
        roles={role['label']:role['id'] for role in job['plan']['full_cast']['roles']}
        first,second=job['plan']['full_cast']['quotation_fragments']
        first_parts=list(source_parts(first['parts'],block_map(job)))
        second_parts=list(source_parts(second['parts'],block_map(job)))
        part,=second_parts
        fixture=deepcopy(job['plan']['policy'])
        fixture['full_cast']['source_sha256']=job['document']['source_sha256']
        fixture['full_cast']['spans']=[
            {'block':part['block'],'start':part['start'],'end':part['end'],'speaker':roles['Ada Vale'],
             'expected_source_sha256':part['sha256'],'reason':'Deliberate cast editor override.','reviewed':True}]
        job['plan']=plan(document(job),fixture)
        store.save(job)
        assert cast_tickets.source_target(job,f"{part['block']}:{part['start']}:{part['end']}")['speaker']==roles['Ada Vale']
        prior={'id':'narrator','label':'Narrator'}
        desired={'id':roles['Ada Vale'],'label':'Ada Vale'}
        stale=cast_tickets.ticket(job,first_parts,prior,desired,'Older source miss.',origin='source_review')
        masked=cast_tickets.ticket(job,second_parts,prior,desired,'Manual assignment must not prove the engine.',origin='source_review')
        missing=cast_tickets.ticket(job,[*first_parts,{**part,'sha256':'different'}],prior,desired,
                                    'Later part is stale.',origin='source_review')
        with store.db:
            cast_tickets.save(store.db,[stale,masked,missing])
        assert main(['--home',str(home),'cast','verify-ticket',*(t['id'] for t in (stale,masked,missing)),
                     '--source-only','--json'])==0
        checked=json.loads(capsys.readouterr().out)['checks']
        assert [row['status'] for row in checked]==['already_correct','still_wrong','inconclusive']
        assert [row['actual'][0]['label'] for row in checked[:2]]==['Ada Vale','Ben Orr']
        assert {row['mode'] for row in checked}=={'source_only'}
        assert store.get(job['id'])['plan']['plan_sha256']==job['plan']['plan_sha256']

        shared = tmp_path/'ledger.sqlite'
        def verified_claim(*tickets,owner='thread-A',status=0):
            assert main(['--home',str(home),'cast','claim',*(t['id'] for t in tickets),
                         '--verify','--owner',owner,'--claim-store',str(shared),'--json'])==status
            return json.loads(capsys.readouterr().out)

        batch = verified_claim(stale,masked,missing)
        assert [row['status'] for row in batch['checks']]==['already_correct','still_wrong','inconclusive']
        assert batch['claim']['tickets']==[masked['id']]
        saved = cast_ticket_claims.claims(shared)
        assert saved['claims']==[batch['claim']]
        assert len(saved['checks'])==3
        assert {row['checked_by'] for row in saved['checks']}=={'thread-A'}
        tickets = cast_tickets.inspect(store,claim_store=shared)['tickets']
        assert [row['verification']['status'] for row in tickets]==[
            'already_correct','still_wrong','inconclusive']
        assert [row['verification']['plan_sha256'] for row in tickets]==[
            row['plan_sha256'] for row in batch['checks']]
        stale_only = verified_claim(stale,owner='thread-B')
        assert stale_only['claim'] is None
        with_alternate_plan = cast_ticket_claims.claims(shared)
        later = with_alternate_plan['checks'][-1]
        assert len(with_alternate_plan['checks'])==4
        assert later['checked_by']=='thread-B'
        assert later['plan_sha256']==stale_only['checks'][0]['plan_sha256']
        assert later['plan_sha256']!=batch['checks'][0]['plan_sha256']
        assert verified_claim(masked,owner='thread-B',status=2)['error']['code']=='cast_claim_conflict'

        recheck = ['--home',str(home),'cast','verify-ticket',*(t['id'] for t in (stale,masked,missing)),
                   '--source-only','--claim-store',str(shared),'--json']
        assert main(recheck)==2
        assert 'Pass both' in json.loads(capsys.readouterr().out)['error']['message']
        assert main([*recheck,'--owner','thread-C'])==0
        assert json.loads(capsys.readouterr().out)['checks']==batch['checks']
        refreshed = cast_ticket_claims.claims(shared)
        assert refreshed['claims']==saved['claims']
        assert len(refreshed['checks'])==4
        tickets = cast_tickets.inspect(store,claim_store=shared)['tickets']
        assert all(row['verification']['checked_by']=='thread-C' for row in tickets)
        assert [row['verification']['plan_sha256'] for row in tickets]==[
            row['plan_sha256'] for row in batch['checks']]
        assert store.get(job['id'])['plan']['plan_sha256']==job['plan']['plan_sha256']
