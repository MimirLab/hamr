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
