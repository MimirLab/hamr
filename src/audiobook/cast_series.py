"""Preserve explicitly linked actor references across book jobs."""
from pathlib import Path
import json
import re

from .core import Error, atomic, key, loadjson, writejson


PREFIX = 'series:'
ADDRESS = re.compile(r'[a-f0-9]{64}')


def directory(store, identifier, *, create=False):
    parent = store.root/'voices'/'.series'
    target = parent/identifier
    for path in (parent,target):
        if path.is_symlink() or path.is_junction():
            raise Error('unsafe_path','A series voice directory cannot be a symlink or junction.')
        if create:
            path.mkdir(exist_ok=True,mode=0o700)
    return target


def checked_audio(path, expected):
    from .cast import audio

    if path.is_symlink() or path.is_junction():
        raise Error('unsafe_path','A series voice reference cannot be a symlink or junction.')
    try:
        return audio(path,expected,2,30)
    except (Error,OSError) as error:
        raise Error('cast_series_reference','The saved actor recording is missing, damaged, or incompatible.',
                    'Restore the exact saved actor reference or select a different source role.') from error


def saved_actor(job, role):
    from .full_cast import NARRATOR

    voice = job.get('cast_voices',{}).get(role)
    if (role==NARRATOR or not voice
            or (job.get('cast_voice_selections',{}).get(role)==NARRATOR
                and voice.get('origin') not in ('book_actor','series_actor'))):
        return None
    transcript = voice.get('transcript')
    checksum = voice.get('reference_sha256')
    reference = voice.get('reference')
    if (isinstance(transcript,str) and transcript.strip()
            and isinstance(checksum,str) and ADDRESS.fullmatch(checksum)
            and isinstance(reference,str) and reference and Path(reference).is_file()):
        return voice
    return None


def choices(store, current):
    """List saved series sources when the cast editor requests them."""
    books = []
    for (payload,) in store.db.execute('SELECT payload FROM jobs WHERE id<>? ORDER BY updated DESC',(current,)):
        job = json.loads(payload)
        cast = job['plan'].get('full_cast') or {}
        roles = [{'id':row['id'],'label':row['label']} for row in cast.get('roles',())
                 if saved_actor(job,row['id'])]
        if roles:
            books.append({'id':job['id'],'title':job['document']['title'],'roles':roles})
    return books


def pin(store, source, role):
    """Snapshot the exact reference of a user-selected role from another job."""
    from .full_cast import voice_identity

    cast = source['plan'].get('full_cast') or {}
    voice = saved_actor(source,role) if any(row['id']==role for row in cast.get('roles',())) else None
    if not voice:
        raise Error('cast_series_source','Choose a source role with a saved actor reference.',
                    'Finish preparing the actor in the source book, or choose a different role.')
    conditioning = voice_identity(voice)
    if voice.get('origin')=='series_actor':
        selector = PREFIX+key([voice['continuity'],conditioning])
        resolve(store,selector)
        return selector
    origin = {'job':source['id'],'revision':source['revision'],'role':role,
              'source_sha256':source['document']['source_sha256']}
    identifier = key([origin,conditioning])
    selector = PREFIX+identifier
    target = directory(store,identifier,create=True)
    record = target/'voice.json'
    reference = target/'reference.wav'
    if record.is_file():
        resolve(store,selector)
        return selector
    if record.is_symlink() or record.is_junction() or reference.is_symlink() or reference.is_junction():
        raise Error('unsafe_path','A series voice file cannot be a symlink or junction.')
    data,seconds = checked_audio(Path(voice['reference']),conditioning['reference_sha256'])
    atomic(reference,data)
    writejson(record,{'name':voice['name'],'origin':'series_actor','continuity':origin,
                      'seconds':seconds,**conditioning})
    return selector


def carry(store, source_sha256, base, recipe, record):
    """Apply saved series actors to the reviewed cast for the same edition."""
    if not isinstance(base,dict) or base.get('source_sha256')!=source_sha256:
        raise Error('series_cast_base','Use a reviewed cast file for this exact source edition.')
    if (not isinstance(recipe,dict) or recipe.keys()-{'series_background'}!={'schema_version','source_sha256','roles'}
            or recipe['schema_version']!=1 or recipe['source_sha256']!=source_sha256
            or not isinstance(recipe['roles'],dict) or not (recipe['roles'] or recipe.get('series_background'))):
        raise Error('series_cast_carry','Use a saved-actor or linked-background series cast file for this exact source edition.')
    from .cast_actor import background_inputs

    background = background_inputs(recipe)
    roles = base.get('roles',{})
    if not isinstance(roles,dict):
        raise Error('cast_roles','Cast roles must map role IDs to voice or role settings.')
    choices = recipe['roles']
    for field in ('role_merges','series_portrayal','series_embodiment'):
        existing = base.get(field,{})
        if not isinstance(existing,dict):
            raise Error('series_cast_base',f'The reviewed cast has invalid {field} settings.')
        if conflict:=choices.keys() & existing.keys():
            raise Error('series_cast_conflict',f'The reviewed cast already redirects or directs these roles: {", ".join(sorted(conflict))}.',
                        'Choose an actor for the active role and resolve any conflicting voice direction.')
    labels = {row['id']:row['label'] for row in record['roles']} if record else {}
    roles = dict(roles)
    for role,choice in choices.items():
        if (not role or role=='narrator' or not isinstance(choice,dict) or choice.keys()!={'voice'}
                or not isinstance(choice['voice'],str) or not choice['voice'].startswith(PREFIX)):
            raise Error('series_cast_carry','Each carried role needs exactly one saved series voice.')
        previous = roles.get(role,{})
        if isinstance(previous,str):
            previous = {'voice':previous}
        if not isinstance(previous,dict):
            raise Error('cast_roles',f'Invalid settings for {role}.')
        if 'label' not in previous:
            if role not in labels:
                raise Error('series_cast_role',f'The destination cast has no saved label for {role}.',
                            'Use the same cast analysis mode that prepared the destination or export its reviewed cast.')
            previous = {**previous,'label':labels[role]}
        resolve(store,choice['voice'])
        roles[role] = {**previous,'voice':choice['voice']}
    return {**base,'roles':roles, **({'series_background':{**background_inputs(base), **background}} if background else {})}


def resolve(store, selector):
    """Verify a durable lock without needing the source job to exist."""
    from .full_cast import voice_identity

    identifier = selector.removeprefix(PREFIX)
    if not ADDRESS.fullmatch(identifier):
        raise Error('cast_series_voice','The saved series voice ID is invalid.')
    target = directory(store,identifier)
    record = target/'voice.json'
    if record.is_symlink() or record.is_junction():
        raise Error('unsafe_path','A series voice record cannot be a symlink or junction.')
    try:
        row = loadjson(record)
        if (row['origin']!='series_actor' or key([row['continuity'],voice_identity(row)])!=identifier
                or not isinstance(row['name'],str) or not row['name']):
            raise ValueError('Series reference identity changed.')
    except (OSError,KeyError,TypeError,ValueError) as error:
        raise Error('cast_series_voice','The saved series voice is unavailable or its record changed.',
                    'Restore its exact reference or preview a new series link.') from error
    reference = target/'reference.wav'
    _,seconds = checked_audio(reference,row['reference_sha256'])
    return {**row,'reference':str(reference),'seconds':seconds}
