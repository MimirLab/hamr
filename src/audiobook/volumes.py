"""Ordered, immutable source editions for a shared series dossier.

Series revisions retain their own manifest; adding a book never edits a previous
edition. Sources use the same capture and intake contract as individual jobs.
"""
from pathlib import Path
import re
import shutil
import uuid

from .core import Error, filehash, key, loadjson, syncdir, writejson
from .intake import inspect_saved, payload_document
from .source_bundle import capture, relative_file


SCHEMA = 1
IDENTIFIER = re.compile(r'[a-f0-9]{16}')


def directory(store, identifier=None, *, create=False):
    root = store.root / 'series'
    if identifier is not None and (not isinstance(identifier, str) or not IDENTIFIER.fullmatch(identifier)):
        raise Error('series_id', 'Use the exact series ID printed by series create or series inspect.')
    paths = [root, *([root / identifier] if identifier is not None else [])]
    for path in paths:
        if path.is_symlink() or path.is_junction() or path.exists() and not path.is_dir():
            raise Error('unsafe_path', 'Series state must use owned directories.')
        if create:
            path.mkdir(exist_ok=True, mode=0o700)
    return paths[-1]


def checked_json(path):
    if path.is_symlink() or path.is_junction():
        raise Error('unsafe_path', 'A series record cannot follow a link.')
    try:
        return loadjson(path)
    except (OSError, ValueError) as error:
        raise Error('series_record', 'The saved series record is missing or unreadable.') from error


def owned_folder(root, name):
    path = root / name
    if path.is_symlink() or path.is_junction() or not path.is_dir():
        raise Error('unsafe_path', 'Series source and revision directories must be owned real directories.')
    return path


def manifest(store, identifier, revision=None):
    """Read a checked manifest without rehashing the underlying source files."""
    root = directory(store, identifier)
    if revision is not None and (type(revision) is not int or revision < 1):
        raise Error('series_revision', 'Choose a positive series revision.')
    path = (root / 'revisions' / f'{revision}.json') if revision is not None else root / 'series.json'
    if revision is not None:
        relative_file(root, f'revisions/{revision}.json')
    row = checked_json(path)
    if (not isinstance(row, dict) or row.get('schema_version') != SCHEMA
            or row.get('id') != identifier or type(row.get('revision')) is not int
            or row['revision'] < 1 or revision is not None and row['revision'] != revision
            or not isinstance(row.get('title'), str) or not row['title'].strip()
            or not isinstance(row.get('volumes'), list) or not row['volumes']
            or row.get('sha256') != key({k:v for k,v in row.items() if k != 'sha256'})):
        raise Error('series_record', 'The series manifest does not match its recorded identity.')
    seen = set()
    for number, volume in enumerate(row['volumes'], 1):
        if (not isinstance(volume, dict) or volume.get('number') != number
                or not isinstance(volume.get('id'), str)
                or volume['id'] != key([volume.get('source_sha256'), volume.get('document_sha256')])[:24]
                or volume.get('source_sha256') in seen
                or not isinstance(volume.get('selection'), dict)):
            raise Error('series_record', 'Series volumes must have distinct sources in their declared order.')
        seen.add(volume['source_sha256'])
    return row


def read(store, identifier, revision=None):
    row = manifest(store, identifier, revision)
    root = directory(store, identifier)
    for volume in row['volumes']:
        # Paths are resolved through every component without following links.
        original = relative_file(root, volume['snapshot'])
        document = relative_file(root, volume['document'])
        if filehash(original) != volume['source_sha256'] or key(checked_json(document)) != volume['document_sha256']:
            raise Error('series_source_changed', f'Volume {volume["number"]} no longer matches its saved source.')
    return row


def documents(store, series, numbers=None):
    root = directory(store, series['id'])
    for volume in series['volumes']:
        if numbers is not None and volume['number'] not in numbers:
            continue
        payload = checked_json(relative_file(root, volume['document']))
        if key(payload) != volume['document_sha256'] or payload.get('source_sha256') != volume['source_sha256']:
            raise Error('series_source_changed', f'Volume {volume["number"]} has different normalized source.')
        yield volume, payload_document(payload)


def _capture(store, root, sources, prior=()):
    parent = owned_folder(root, 'volumes')
    volumes = list(prior)
    seen = {volume['source_sha256'] for volume in prior}
    created = []
    try:
        for source in sources:
            number = len(volumes) + 1
            folder = parent / f'{number:04d}'
            if folder.exists() or folder.is_symlink():
                raise Error('series_volume_collision', f'Volume {number} already has source state.')
            folder.mkdir(mode=0o700)
            created.append(folder)
            snapshot, selected = capture(Path(source).expanduser().absolute(), folder)
            checksum = filehash(snapshot)
            if checksum in seen:
                raise Error('series_duplicate_source', 'The same source edition is already in this series.')
            doc = inspect_saved(snapshot, selected, store.root / 'extractions')
            # inspect_saved pins the original snapshot hash for every reader.
            if doc.source_sha256 != checksum:
                raise Error('series_source_changed', 'The imported volume lost its original source identity.')
            payload = doc.json()
            normalized = folder / 'document.json'
            writejson(normalized, payload)
            normalized.chmod(0o400)
            fingerprint = key(payload)
            volumes.append({'number':number, 'id':key([checksum, fingerprint])[:24],
                            'title':doc.title, 'source_name':Path(source).name,
                            'source_sha256':checksum, 'document_sha256':fingerprint,
                            'snapshot':snapshot.relative_to(root).as_posix(),
                            'document':normalized.relative_to(root).as_posix(),
                            'selection':selected.json(), 'format':doc.format,
                            'blocks':len(doc.blocks), 'warnings':doc.warnings})
            seen.add(checksum)
        return volumes, created
    except BaseException:
        # Only unpublished paths allocated by this invocation are retired.
        for folder in reversed(created):
            shutil.rmtree(folder)
        raise


def _commit(root, row):
    row = {**row, 'sha256':key(row)}
    path = owned_folder(root, 'revisions') / f'{row["revision"]}.json'
    if path.exists() or path.is_symlink():
        raise Error('series_revision_collision', 'The next series revision already exists.')
    writejson(path, row)
    path.chmod(0o400)
    writejson(root / 'series.json', row)
    return row


def create(store, title, sources):
    if not isinstance(title, str) or not title.strip() or not sources:
        raise Error('series_input', 'Supply a series title and its books in reading order.')
    with store.lock('series'):
        identifier = uuid.uuid4().hex[:16]
        root = directory(store, identifier, create=True)
        (root / 'volumes').mkdir(mode=0o700)
        (root / 'revisions').mkdir(mode=0o700)
        committed = False
        try:
            volumes, _ = _capture(store, root, sources)
            result = _commit(root, {'schema_version':SCHEMA, 'id':identifier, 'revision':1,
                                    'title':title.strip(), 'volumes':volumes})
            committed = True
            syncdir(root.parent)
            return result
        finally:
            if not committed and not (root / 'revisions' / '1.json').is_file():
                shutil.rmtree(root)


def append(store, identifier, sources, *, expect_revision):
    if not sources:
        raise Error('series_input', 'Supply at least one additional volume.')
    with store.lock('series'):
        before = read(store, identifier)
        if type(expect_revision) is not int or before['revision'] != expect_revision:
            raise Error('series_revision_changed', f'The series is at revision {before["revision"]}.',
                        'Inspect the current series and repeat with its exact --expect-revision.')
        root = directory(store, identifier)
        volumes, created = _capture(store, root, sources, before['volumes'])
        try:
            return _commit(root, {k:v for k,v in before.items() if k != 'sha256'} |
                           {'revision':before['revision'] + 1, 'volumes':volumes})
        except BaseException:
            # A durable revision remains inspectable even if updating the head
            # pointer failed. Never leave that manifest pointing at deleted books.
            if not (root / 'revisions' / f'{before["revision"] + 1}.json').is_file():
                for folder in reversed(created):
                    shutil.rmtree(folder)
            raise


def recover(store, identifier, revision, *, expect_revision):
    """Promote a fully verified revision retained after a head-write failure."""
    with store.lock('series'):
        root = directory(store, identifier)
        if not (root / 'series.json').exists() and not (root / 'series.json').is_symlink():
            if type(expect_revision) is not int or expect_revision != 0 or type(revision) is not int or revision != 1:
                raise Error('series_revision', 'Recover a new series with --revision 1 --expect-revision 0.')
            recovered = read(store, identifier, 1)
            writejson(root / 'series.json', recovered)
            return recovered
        current = read(store, identifier)
        if type(expect_revision) is not int or current['revision'] != expect_revision:
            raise Error('series_revision_changed', f'The series is at revision {current["revision"]}.')
        if type(revision) is not int or revision != current['revision'] + 1:
            raise Error('series_revision', 'Recover only the next complete saved series revision.')
        recovered = read(store, identifier, revision)
        if (recovered['title'] != current['title']
                or recovered['volumes'][:len(current['volumes'])] != current['volumes']):
            raise Error('series_revision', 'The saved revision does not extend the current series.')
        writejson(directory(store, identifier) / 'series.json', recovered)
        return recovered


def inspect(store, identifier=None, *, revision=None, content=False):
    if identifier is None:
        root = directory(store)
        series = [read(store, child.name) for child in sorted(root.iterdir())
                  if IDENTIFIER.fullmatch(child.name) and (child / 'series.json').exists()] if root.exists() else []
        pending = [child.name for child in sorted(root.iterdir())
                   if IDENTIFIER.fullmatch(child.name) and not (child / 'series.json').exists()
                   and (child / 'revisions/1.json').is_file()] if root.exists() else []
        return {'schema_version':SCHEMA, **({'pending_head_recovery':pending} if pending else {}), 'series':[{
            'id':row['id'], 'title':row['title'], 'revision':row['revision'],
            'volumes':len(row['volumes']), 'sha256':row['sha256']} for row in series]}
    row = read(store, identifier, revision)
    result = {'schema_version':SCHEMA, 'series':row, 'source_verified':True}
    if content:
        result['documents'] = [{'volume':volume['number'], 'document':doc.json()}
                               for volume, doc in documents(store, row)]
    return result


def source_span(store, identifier, revision, volume_number, block, start, end, expected_sha256):
    """Resolve a dossier witness to the exact original volume and Unicode range."""
    from .core import digest

    series = read(store, identifier, revision)
    if type(volume_number) is not int or not 1 <= volume_number <= len(series['volumes']):
        raise Error('series_volume', 'Choose an existing volume number.')
    volume, doc = next(documents(store, series, {volume_number}))
    selected = next((item for item in doc.blocks if item.id == block), None)
    if (selected is None or type(start) is not int or type(end) is not int
            or not 0 <= start < end <= len(selected.source)
            or digest(selected.source[start:end].encode()) != expected_sha256):
        raise Error('series_evidence_changed', 'The dossier citation does not match the exact volume passage.')
    return {'series':identifier, 'revision':revision, 'volume':volume_number,
            'volume_id':volume['id'], 'title':volume['title'],
            'source_sha256':volume['source_sha256'], 'block':block, 'start':start, 'end':end,
            'sha256':expected_sha256, 'text':selected.source[start:end], 'locator':selected.locator}
