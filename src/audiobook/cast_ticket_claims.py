"""Coordinate attribution work across private copies of a source-review job."""

from contextlib import closing, contextmanager
import json
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from .core import Error, dumps, key


def claims(path):
    path = Path(path).resolve()
    result = {'schema_version':1,'claims':[],'checks':[]}
    if not path.exists():
        return result
    try:
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True,timeout=10)) as db:
            db.execute('BEGIN')
            tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'cast_claims' in tables:
                result['claims'] = _records(db)
            if 'cast_ticket_checks' in tables:
                checks = (json.loads(payload) for payload, in db.execute(
                    'SELECT payload FROM cast_ticket_checks ORDER BY rowid'))
                result['checks'] = sorted(checks,key=lambda row: row['checked_at'])
            return result
    except sqlite3.Error as exc:
        raise Error('cast_claim_store',f'Could not read the shared claims file: {exc}.') from exc


@contextmanager
def _writer(path):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    try:
        with closing(sqlite3.connect(path,timeout=10)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('CREATE TABLE IF NOT EXISTS cast_claims '
                       '(id TEXT PRIMARY KEY, status TEXT NOT NULL, payload TEXT NOT NULL)')
            yield db
    except sqlite3.Error as exc:
        raise Error('cast_claim_store',f'Could not update the shared claims file: {exc}.') from exc


def _records(db):
    return [json.loads(payload) for payload, in db.execute(
        "SELECT payload FROM cast_claims WHERE status IN ('claimed','completed') ORDER BY rowid")]


def _anchors(tickets):
    parts = {(ticket['source_sha256'],p['block'],p['start'],p['end'])
             for ticket in tickets for p in ticket['parts']}
    return [{'source_sha256':source,'block':block,'start':start,'end':end}
            for source,block,start,end in sorted(parts)]


def _overlap(left,right):
    return any(a['source_sha256']==b['source_sha256'] and a['block']==b['block']
               and a['start']<b['end'] and b['start']<a['end']
               for a in left for b in right)


def annotate(tickets, path):
    """Show work ownership and the latest recorded exact-ticket check."""
    shared = claims(path)
    checks = {row['ticket']:row for row in shared['checks']}
    for ticket in tickets:
        ranges = _anchors([ticket])
        matches = [row for row in shared['claims']
                   if ticket['id'] in row['tickets'] or _overlap(ranges,row['ranges'])]
        ticket['claims'] = [{field:row[field] for field in ('id','owner','status','result') if field in row}
                            for row in matches]
        if check := checks.get(ticket['id']):
            ticket['verification'] = check


def verify_and_record(store,path,ids,owner,*,source_only=False):
    """Publish the exact replay without reserving any source ranges."""
    from .cast_ticket_check import verify

    owner = owner.strip()
    if not owner or not ids:
        raise Error('cast_claim','Provide an owner and at least one speaker ticket.')
    result = verify(store,ids,source_only=source_only)
    with _writer(path) as db:
        checked_at = time.time()
        db.execute('CREATE TABLE IF NOT EXISTS cast_ticket_checks '
                   '(id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
        for check in result['checks']:
            payload = {**check,'checked_by':owner,'checked_at':checked_at}
            db.execute('INSERT INTO cast_ticket_checks VALUES (?,?) '
                       'ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                       (key(check),dumps(payload)))
    return result


def verify_and_claim(store,path,ids,owner,*,reopen=False,source_only=False):
    """Publish the preflight, then reserve only reproducible defects."""
    result = verify_and_record(store,path,ids,owner,source_only=source_only)
    remaining = [check['ticket'] for check in result['checks'] if check['status']=='still_wrong']
    result['claim'] = claim(store,path,remaining,owner,reopen=reopen) if remaining else None
    return result


def claim(store,path,ids,owner,*,reopen=False):
    owner = owner.strip()
    ids = sorted(set(ids))
    if not owner or not ids:
        raise Error('cast_claim','Provide an owner and at least one speaker ticket.')
    tickets = []
    for identifier in ids:
        saved = store.db.execute('SELECT payload FROM cast_tickets WHERE id=?',(identifier,)).fetchone()
        if not saved or (ticket:=json.loads(saved[0])).get('status')!='open':
            raise Error('cast_claim',f'Open speaker ticket not found: {identifier}.')
        tickets.append(ticket)
    ranges = _anchors(tickets)
    if any(not ticket['parts'] for ticket in tickets) or any(p['start']<0 or p['end']<=p['start'] for p in ranges):
        raise Error('cast_claim','The requested tickets need exact source ranges.')
    with _writer(path) as db:
        existing = _records(db)
        if retry := next((row for row in existing if row['status']=='claimed'
                          and row['owner']==owner and row['tickets']==ids),None):
            return retry
        for current in existing:
            if current['status']=='claimed' and _overlap(ranges,current['ranges']):
                raise Error('cast_claim_conflict',
                            f"{current['owner']} already holds overlapping source ranges.",
                            f"Inspect claim {current['id']} in the shared claims file.")
            if current['status']=='completed' and not reopen and _overlap(ranges,current['ranges']):
                raise Error('cast_claim_completed',f"{current['owner']} already completed overlapping source ranges.",
                            f"Inspect claim {current['id']} and its result before using --reopen.")
        record = {'id':uuid4().hex,'owner':owner,'status':'claimed','tickets':ids,
                  'ranges':ranges,'claimed_at':time.time()}
        db.execute('INSERT INTO cast_claims VALUES (?,?,?)',
                   (record['id'],record['status'],dumps(record)))
        return record


def finish(path,identifier,owner,*,result=None):
    if result is not None:
        result = result.strip()
        if not result:
            raise Error('cast_claim','Provide the commit or qualification result for completed work.')
    status = 'completed' if result is not None else 'released'
    if not Path(path).is_file():
        raise Error('cast_claim_owner',f'No claim {identifier} in the shared claims file.')
    with _writer(path) as db:
        saved = db.execute('SELECT payload FROM cast_claims WHERE id=?',(identifier,)).fetchone()
        if not saved or (record:=json.loads(saved[0]))['owner']!=owner.strip():
            raise Error('cast_claim_owner',f'No claim {identifier} for this owner in the shared claims file.')
        if record['status']==status and record.get('result')==result:
            return record
        if record['status']!='claimed':
            raise Error('cast_claim_inactive',f"Claim {identifier} is already {record['status']}.")
        record.update(status=status,finished_at=time.time())
        if result is not None:
            record['result'] = result
        db.execute('UPDATE cast_claims SET status=?,payload=? WHERE id=?',
                   (status,dumps(record),identifier))
        return record
