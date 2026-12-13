"""Prepare existing Full Cast dossiers against individual series source editions."""
from collections import defaultdict
from contextlib import nullcontext
import re
import sys

from . import volumes
from .core import Error, key, writejson


SCHEMA = 1
MODES = ('code', 'enhanced')
SHA256 = re.compile(r'[a-f0-9]{64}')
RULE_REVISION = re.compile(r'faithful-[1-9][0-9]*')


def record_path(store, series, volume, mode, rule_revision=None):
    from .planner import KNOWN_RULES, RULES

    if mode not in MODES:
        raise Error('series_cast_mode', 'Choose code or enhanced series preparation.')
    rule_revision = rule_revision or RULES
    if rule_revision not in KNOWN_RULES:
        raise Error('newer_rules', 'Use a Hamr build that supports the saved series cast rules.')
    root = volumes.directory(store, series['id'])
    owned = volumes.owned_folder(volumes.owned_folder(root, 'volumes'), f'{volume["number"]:04d}')
    return owned / f'cast-{rule_revision}-{mode}.json'


def read_record(path, volume, mode, *, rule_revision=None, expected_sha=None):
    if not (path.exists() or path.is_symlink()):
        return None
    return _checked_record(volumes.checked_json(path), volume, mode,
                           rule_revision=rule_revision, expected_sha=expected_sha)


def _checked_record(row, volume, mode, *, rule_revision=None, expected_sha=None):
    from .planner import KNOWN_RULES

    rules = row.get('rule_revision') if isinstance(row, dict) else None
    supported = rules in KNOWN_RULES
    # A linked dossier uses saved, digest-pinned observations. It does not run the planner again.
    pinned = expected_sha is not None and isinstance(rules, str) and RULE_REVISION.fullmatch(rules)
    if (not isinstance(row, dict) or row.get('schema_version') != SCHEMA
            or row.get('volume_id') != volume['id'] or row.get('mode') != mode
            or row.get('source_sha256') != volume['source_sha256']
            or not (supported or pinned)
            or rule_revision is not None and rules != rule_revision
            or expected_sha is not None and row.get('sha256') != expected_sha
            or row.get('sha256') != key({name: value for name, value in row.items() if name != 'sha256'})):
        raise Error('series_cast_changed', f'The saved Full Cast record for volume {volume["number"]} has changed.')
    return row


def saved_record(store, series, volume, mode, rule_revision=None):
    from .planner import RULES

    rules = rule_revision or RULES
    return read_record(record_path(store, series, volume, mode, rules), volume, mode, rule_revision=rules)


def history_path(directory, checksum, *, create=False):
    if not isinstance(checksum, str) or not SHA256.fullmatch(checksum):
        raise Error('series_cast_changed', 'The saved series cast digest is invalid.')
    folder = directory / 'cast-history'
    if folder.exists() or folder.is_symlink() or folder.is_junction():
        volumes.owned_folder(directory, 'cast-history')
    elif create:
        folder.mkdir(mode=0o700, exist_ok=True)
    return folder / f'{checksum}.json'


def find_record(store, series, volume, mode, *, expected_sha=None):
    """Read the latest supported cast or the exact record pinned by a link."""
    from .planner import KNOWN_RULES

    directory = record_path(store, series, volume, mode).parent
    options = {path.name for path in directory.glob(f'cast-faithful-*-{mode}.json')}
    for rules in sorted(KNOWN_RULES, key=lambda revision: int(revision.split('-')[-1]), reverse=True):
        if f'cast-{rules}-{mode}.json' not in options:
            continue
        row = saved_record(store, series, volume, mode, rules)
        if row and (expected_sha is None or row['sha256'] == expected_sha):
            return row
    if expected_sha is not None:
        archived = read_record(history_path(directory, expected_sha), volume, mode, expected_sha=expected_sha)
        if archived is not None:
            return archived
        for name in sorted(options):
            rules = name.removeprefix('cast-').removesuffix(f'-{mode}.json')
            if rules in KNOWN_RULES or not RULE_REVISION.fullmatch(rules):
                continue
            row = volumes.checked_json(directory / name)
            if isinstance(row, dict) and row.get('sha256') == expected_sha:
                return _checked_record(row, volume, mode, rule_revision=rules, expected_sha=expected_sha)
    return None


def selection(series, numbers):
    all_numbers = {volume['number'] for volume in series['volumes']}
    if any(type(number) is not int or number not in all_numbers for number in numbers):
        raise Error('series_volume', 'Choose an existing volume number.')
    return set(numbers) or all_numbers


def local_dossier(dossier):
    # The job needs the assembled performance. Only observations of this
    # edition can become witnesses when that job is adopted into a series.
    biography = dossier.get('biography') or {}
    imported = [row for row in biography.get('claims', ()) if 'series_source' in row]
    if not imported:
        return dossier
    claims = [row for row in biography['claims'] if 'series_source' not in row]
    foreign = {item for row in imported for item in row['support']}
    foreign.difference_update(item for row in claims for item in row['support'])
    biography = dict(biography)
    if scene := biography.pop('scene_voice_claims', None):
        local = set(scene).intersection(row['id'] for row in claims)
        if local:
            biography['scene_voice_claims'] = sorted(local)
    return {**dossier, 'biography': {**biography, 'claims':claims,
            'sections':[row for row in biography['sections'] if 'series_source' not in row],
            'evidence':[row for row in biography['evidence'] if row['id'] not in foreign]}}


def cast_record(volume, mode, plan, job=None):
    cast = plan['full_cast']
    row = {'schema_version': SCHEMA, 'volume_id': volume['id'], 'mode': mode,
           'source_sha256': volume['source_sha256'], 'rule_revision': plan['rule_revision'],
           'roles': cast['roles'],
           'dossiers': {role:local_dossier(row) for role,row in cast['dossiers'].items()},
           'identity_links': cast.get('identity_links', []),
           'passages': len(plan['utterances']), 'issues': len(plan.get('issues', []))}
    if job is not None:
        row['job'] = {'id': job['id'], 'revision': job['revision']}
    return {**row, 'sha256': key(row)}


def adopt(store, series, mode, job_id):
    """Reuse a completed analysis of a whole source volume in this store."""
    from .planner import KNOWN_RULES

    job = store.get(job_id)
    plan = job['plan']
    config = plan.get('policy', {}).get('full_cast')
    cast = plan.get('full_cast')
    rule_revision = plan.get('rule_revision')
    if (not cast or not isinstance(config, dict) or rule_revision not in KNOWN_RULES
            or plan.get('policy', {}).get('chapters') or job.get('intake', {}).get('state') == 'pending'
            or (mode == 'enhanced') != ('analysis' in config)):
        raise Error('series_cast_job', 'Choose a complete Full Cast plan for the whole volume and this analysis mode.')
    source = job['document']['source_sha256']
    volume = next((item for item in series['volumes'] if item['source_sha256'] == source), None)
    if volume is None or cast.get('source_sha256') != source:
        raise Error('series_cast_job', 'The saved job does not match a source edition in this series.')
    candidate = cast_record(volume, mode, plan, job)
    with store.lock('series-cast'):
        path = record_path(store, series, volume, mode, rule_revision)
        current = read_record(path, volume, mode, rule_revision=rule_revision)
        if current != candidate:
            if current is not None:
                checksum = current['sha256']
                archive = history_path(path.parent, checksum, create=True)
                if read_record(archive, volume, mode, expected_sha=checksum) is None:
                    writejson(archive, current)
            writejson(path, candidate)
    return catalog(store, series, mode)


def prepare(store, series, mode, numbers=()):
    from . import cast_analysis, planner

    wanted = selection(series, numbers)
    with store.lock('series-cast'):
        for volume, doc in volumes.documents(store, series, wanted):
            if saved_record(store, series, volume, mode):
                continue
            print(f'Preparing Full Cast for volume {volume["number"]}.', file=sys.stderr, flush=True)
            path = record_path(store, series, volume, mode)
            checkpoint = path.with_suffix('.checkpoint.json')
            if checkpoint.is_symlink() or checkpoint.is_junction():
                raise Error('unsafe_path', 'A series analysis checkpoint cannot follow a link.')
            policy = {'full_cast': {}}
            with store.lock('pipeline') if mode == 'enhanced' else nullcontext():
                if mode == 'enhanced':
                    policy = cast_analysis.prepare(store, doc, policy, mode, checkpoint, planner.RULES)
                plan = planner.plan(doc, policy)
            writejson(path, cast_record(volume, mode, plan))
    return catalog(store, series, mode)


def catalog(store, series, mode):
    from .dialogue_identity import scene_scope
    from .full_cast import NARRATOR

    by_name = defaultdict(dict)
    rows = []
    for volume in series['volumes']:
        number = volume['number']
        row = {'volume': number, 'title': volume['title'], 'status': 'pending'}
        if prepared := find_record(store, series, volume, mode):
            roles = []
            for role in prepared['roles']:
                if role['id'] == NARRATOR:
                    continue
                label = role['label']
                address = f'{number}:{role["id"]}'
                roles.append({'id': address, 'label': label})
                if scene_scope(role) is None:
                    for name in (label, *role.get('aliases', ())):
                        normalized = ' '.join(name.casefold().split())
                        by_name[normalized][address] = {'id': address, 'label': label, 'volume': number}
            row.update(status='prepared', roles=roles, issues=prepared['issues'], passages=prepared['passages'],
                       rule_revision=prepared['rule_revision'])
        rows.append(row)
    return {'schema_version': SCHEMA, 'series': series['id'], 'revision': series['revision'],
            'series_sha256': series['sha256'], 'mode': mode, 'volumes': rows,
            'name_matches': [{'name': name, 'members': list(members.values())}
                             for name, members in sorted(by_name.items())
                             if len({row['volume'] for row in members.values()}) > 1]}
