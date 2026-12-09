"""Record confirmed attribution defects with source ranges for regression work."""
import json

from .core import Error, check_revision, dumps, key


def labels(job):
    cast = job['plan'].get('full_cast') or {}
    return {role['id']: role['label'] for role in cast.get('roles', ())}


def observed_speaker(job, occurrence):
    from .full_cast import NARRATOR

    if occurrence['speaker'] is not None:
        return occurrence['speaker']
    if occurrence['mixed'] or not occurrence['utterances']:
        return None
    utterances = set(occurrence['utterances'])
    speakers = {unit['cast']['speaker'] for unit in job['plan']['utterances'] if unit['id'] in utterances}
    return NARRATOR if speakers == {NARRATOR} else None


def ticket(job, parts, observed, expected, reason, *, origin, witnesses=()):
    anchors = [{field: part[field] for field in ('block', 'start', 'end', 'sha256')} for part in parts]
    source = job['document']['source_sha256']
    identifier = key([source, anchors, observed, expected])
    return {'id': identifier, 'kind': 'speaker_misattribution', 'status': 'open',
            'job': job['id'], 'revision': job['revision'], 'source_sha256': source,
            'plan_sha256': job['plan']['plan_sha256'], 'rule_revision': job['plan']['rule_revision'],
            'origin': origin, 'observed': observed, 'expected': expected,
            'parts': parts, 'witnesses': list(witnesses), 'reason': reason}


def save(db, tickets):
    db.executemany('INSERT INTO cast_tickets VALUES (?, ?, ?) ON CONFLICT(id) DO NOTHING',
                   ((row['id'], row['job'], dumps(row)) for row in tickets))


def inspect(store, job=None, *, claim_store=None):
    query = 'SELECT payload FROM cast_tickets'
    args = ()
    if job is not None:
        query += ' WHERE job=?'
        args = (job,)
    tickets = [json.loads(payload) for (payload,) in store.db.execute(query + ' ORDER BY rowid', args)]
    if claim_store is not None:
        from .cast_ticket_claims import annotate

        annotate(tickets,claim_store)
    return {'schema_version': 1, 'tickets': tickets}


def confirmed_edit(before, after, operation):
    from .cast_review import targets

    action = operation['action']
    if action not in ('reassign', 'split', 'merge'):
        return []
    if action == 'merge':
        corrected = [row for row in targets(before) if row['speaker'] == operation['role']]
    else:
        corrected = [row for row in targets(before) if row['id'] == operation['occurrence']]
    if not corrected:
        return []
    updated = {row['id']: row for row in targets(after)}
    old_labels, new_labels = labels(before), labels(after)
    issues = []
    for row in corrected:
        prior = observed_speaker(before,row)
        current = updated.get(row['id'], {}).get('speaker')
        if prior not in old_labels or current not in new_labels or prior == current:
            continue
        reason = operation.get('reason', 'The cast editor confirmed that these roles were the same person.')
        issues.append(ticket(before, row['parts'], {'id': prior, 'label': old_labels[prior]},
                             {'id': current, 'label': new_labels[current]}, reason, origin='cast_editor'))
    return issues


def recovered_speakers(job):
    from .cast_review import block_map, source_parts

    plan = job['plan']
    cast = plan.get('full_cast') or {}
    applied = set(cast.get('analysis', {}).get('applied', ()))
    if not applied:
        return []
    decisions = plan['policy']['full_cast']['analysis']['decisions']
    role_labels, blocks = labels(job), block_map(job)
    issues = []
    for fragment in cast['quotation_fragments']:
        if fragment['id'] not in applied:
            continue
        # Printed evidence can resolve a fragment outside the saved model review.
        review = decisions.get(fragment['id'], {}).get('attribution_review', {})
        prior, current = review.get('proposed_speaker'), fragment['speaker']
        witness = fragment.get('attribution_witness')
        if (review.get('verdict') != 'recovered' or not witness or current != review.get('reviewed_speaker')
                or prior not in role_labels or current not in role_labels or prior == current):
            continue
        proof = witness['parts'] if witness.get('kind') == 'exchange' else [witness]
        issues.append(ticket(job, list(source_parts(fragment['parts'], blocks)),
                             {'id': prior, 'label': role_labels[prior]},
                             {'id': current, 'label': role_labels[current]},
                             'Source verification recovered the speaker from the cited witness.',
                             origin='source_review', witnesses=source_parts(proof, blocks)))
    return issues


def scan(store, job_id):
    """Recover already verified source corrections from an existing job."""
    job = store.get(job_id)
    if job.get('intake', {}).get('state') == 'pending':
        raise Error('cast_ticket_pending', 'Finish cast preparation before scanning for verified corrections.')
    tickets = recovered_speakers(job)
    with store.db:
        save(store.db, tickets)
    return {'schema_version': 1, 'job': job_id, 'tickets': [row['id'] for row in tickets]}


def source_target(job, occurrence):
    from .cast_review import block_map, source_parts
    from .source_projection import SpanProjection

    try:
        block_id, start, end = occurrence.rsplit(':', 2)
        start, end = int(start), int(end)
        blocks = block_map(job)
        block = blocks[block_id]
    except (KeyError, ValueError):
        return None
    decision = next((row for row in job['plan']['decisions'] if row['block'] == block_id), None)
    if not decision or not decision['spoken']:
        return None
    span = SpanProjection(block['source'], decision['spoken']).span(start, end)
    if span is None:
        return None
    offset = len(decision.get('spoken_prefix', ''))
    left, right = (offset + point for point in span)
    speakers = set()
    for unit in job['plan']['utterances']:
        cast = unit.get('cast', {})
        if any(part['block'] == block_id and part['start'] <= left < right <= part['end']
               for part in cast.get('reading_parts', ())):
            speakers.add(cast['speaker'])
    if len(speakers) != 1:
        return None
    parts = list(source_parts([{'block':block_id, 'start':start, 'end':end}], blocks))
    return {'speaker':speakers.pop(), 'parts':parts}


def report(store, job_id, revision, occurrence, expected, reason, *, local_role=False):
    from .cast_review import targets

    job = store.get(job_id)
    check_revision(job, revision)
    row = (source_target(job, occurrence) if ':' in occurrence
           else next((row for row in targets(job) if row['id'] == occurrence), None))
    role_labels = labels(job)
    prior = observed_speaker(job,row) if row else None
    if (type(local_role) is not bool or prior not in role_labels or not isinstance(expected, str) or not expected.strip()
            or not isinstance(reason, str) or not reason.strip()):
        raise Error('cast_ticket', 'Choose an occurrence with a saved reading, the expected speaker, and a reason.')
    expected = expected.strip()
    if local_role and expected in role_labels:
        raise Error('cast_ticket','Use a descriptive label with --local-role; an exact role ID already identifies a speaker.')
    if expected in role_labels:
        expected_id, expected_label = expected, role_labels[expected]
    else:
        expected_label = expected
        matches = [role for role, label in role_labels.items() if label.casefold() == expected.casefold()]
        expected_id = matches[0] if len(matches) == 1 and not local_role else None
    if prior == expected_id or (not local_role and expected_id is None
                               and expected_label.casefold() == role_labels[prior].casefold()):
        raise Error('cast_ticket', 'The expected speaker matches the saved speaker label.')
    desired = {'id':expected_id,'label':expected_label}
    if local_role:
        desired['scope'] = 'occurrence_scene'
    issue = ticket(job, row['parts'], {'id': prior, 'label': role_labels[prior]},
                   desired,
                   reason.strip(), origin='operator_report')
    with store.db:
        save(store.db, [issue])
    return {'schema_version': 1, 'ticket': issue['id']}
