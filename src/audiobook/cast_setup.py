"""Install and activate the optional native Full Cast analysis runtime."""
from . import scratch as runtime_scratch
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
import zipfile

from .backend import acquire, remaining_bytes, runtime_tree, verified_runtime
from .cast_profiles import (DEFAULT_CONTEXT, asset_path, candidates, comparison_candidates,
                            decision_route, files, fit, route_fingerprint, speaker_passes)
from .core import Error, filehash, key, loadjson, writejson
from .hardware import GIB, inspect_host
from .installation import command
from .local_text import LocalTextRecipe, LocalTextRuntime, native_environment


SETTINGS = 'cast-analysis.json'
CONTROL = [
    {'role':'system','content':'Assign each spoken quote to a supplied speaker using the reporting words.'},
    {'role':'user','content':(
        'Speaker IDs are mira for Mira and jon for Jon. The source has two identical lines. '
        'Mira asked, <q1>“Are you ready?”</q1> Jon checked his notes. '
        '<q2>“Are you ready?”</q2> Jon asked Mira. Return a speaker ID for each quote ID.')},
]
EXPECTED = {'q1':'mira','q2':'jon'}
SCHEMA = {'type':'object','properties':{q:{'type':'string','enum':['mira','jon']} for q in EXPECTED},
          'required':list(EXPECTED),'additionalProperties':False}


def identity(row):
    return {name:row[name] for name in ('profile','model_revision','backend','device','pci_bus','host_fingerprint',
                                      'context','cache_key','cache_value','decoding','threads')} | {
                'archives':[artifact['sha256'] for artifact in files(row)],
                **({'microbatch':row['microbatch']} if 'microbatch' in row else {})}


def active(store):
    path = store.root/SETTINGS
    if not path.is_file() or path.is_symlink() or path.is_junction():
        return None
    try:
        receipt = loadjson(path)
        record = receipt['qualification']
        if (receipt['schema_version']==1 and isinstance(record.get('identity'),dict)
                and isinstance(record.get('recipe'),dict) and receipt['fingerprint']==key(record)):
            return record
    except (AttributeError,KeyError,TypeError,ValueError,OSError):
        pass
    return None


def receipt_file(value):
    """Resolve moved parent directories while requiring a regular asset at the leaf."""
    path = Path(value)
    if not path.is_absolute() or not path.is_file() or path.is_symlink() or path.is_junction():
        raise ValueError('asset path')
    return path.parent.resolve(strict=True)/path.name


def pinned_executable(value, parent, tree_sha256):
    executable = receipt_file(value)
    tree = parent / executable.relative_to(parent).parts[0]
    if (any(path.is_symlink() or path.is_junction() for path in (tree,parent,parent.parent))
            or not tree.is_dir() or key(runtime_tree(tree))!=tree_sha256):
        raise ValueError('runtime')
    return executable


def installed_assets(store,record,row):
    try:
        recipe = record['recipe']
        if receipt_file(recipe['model'])!=asset_path(store,row['target']):
            return False
        draft = recipe['draft']
        if (receipt_file(draft) if draft is not None else None)!=(asset_path(store,row['draft']) if row['draft'] else None):
            return False
        if row.get('adapter') and receipt_file(recipe['adapter'])!=asset_path(store,row['adapter']):
            return False
        if not receipt_file(recipe['executable']).is_relative_to(asset_path(store,row['runtime']).parent):
            return False
        for artifact in files(row)[1:]:
            path = asset_path(store,artifact)
            if path.is_symlink() or not path.is_file() or path.stat().st_size!=artifact['bytes']:
                return False
    except (KeyError,ValueError,TypeError,OSError):
        return False
    return True


def verified_recipe(store):
    """Check the recorded recipe, current device budget and pinned bytes before use."""
    install = command(store.root,'setup','--cast-analysis')
    record = active(store)
    if record is None:
        raise Error('cast_analysis_setup','Enhanced cast analysis needs a verified local text model.',install)
    saved = record['identity']
    context = saved.get('context')
    if type(context) is not int or not 0<context<=262144:
        raise Error('cast_analysis_setup','The saved cast analysis context could not be verified.',install)
    host = inspect_host()
    row = next((item for item in candidates(store,host,context) if identity(item)==saved),None)
    if row is None or not installed_assets(store,record,row):
        raise Error('cast_analysis_changed','The device, profile or installed files no longer match cast setup.',install)
    gpu = None if row['backend']=='cpu' else next((device for device in host['gpus']
        if route_fingerprint(host,device,row['backend'])==row['host_fingerprint']),None)
    if row['backend']!='cpu' and gpu is None:
        raise Error('cast_analysis_changed','The configured cast analysis device is unavailable.',install)
    if reason:=fit(host,gpu,row['memory']):
        raise Error('cast_analysis_fit',reason,command(store.root,'doctor'))
    recipe = record['recipe']
    archive_directory = asset_path(store,row['runtime']).parent
    try:
        executable = pinned_executable(recipe['executable'],archive_directory,record['runtime_tree_sha256'])
        targets = {field:asset_path(store,row[pin]) if row[pin] else None
                   for field,pin in (('model','target'),('draft','draft'))}
        if row.get('adapter'):
            targets['adapter'] = asset_path(store,row['adapter'])
        for field in targets:
            pin = 'target' if field=='model' else field
            if (path:=targets[field]) and (
                path.parent.is_symlink() or path.parent.is_junction() or filehash(path)!=row[pin]['sha256']
            ):
                raise ValueError(field)
        device = None if row['backend']=='cpu' else record['measurement']['placement']['device']
        result = LocalTextRecipe(executable,targets['model'],context,row['cache_key'],row['cache_value'],
                                 row['threads'],device,row['pci_bus'],targets['draft'],
                                 microbatch=row.get('microbatch'),adapter=targets.get('adapter'))
    except (OSError,KeyError,IndexError,ValueError,TypeError) as error:
        raise Error('cast_analysis_integrity','A cast analysis model or runtime failed its pinned integrity check.',install) from error
    return result, saved


def advise(store,host,context=None):
    rows = candidates(store,host,context)
    installed = active(store)
    selected = next((row for row in rows if row['fits'] and row['auto_eligible']),None)
    fits = installed and next((row for row in rows if row['fits'] and identity(row)==installed['identity']),None)
    saved_context = installed['identity'].get('context') if installed else None
    if fits is None and type(saved_context) is int and 0<saved_context<=262144 and saved_context!=context:
        fits = next((row for row in candidates(store,host,saved_context)
                     if row['fits'] and identity(row)==installed['identity']),None)
    ready = fits is not None and installed_assets(store,installed,fits) if installed else False
    if installed:
        reason = ('The installed profile matches the current device and estimated budget.'
                  if ready else 'The saved profile needs requalification. Check its assets, device, driver and available memory.')
        if ready and selected and selected['context']>saved_context:
            reason += (f' The saved window is {saved_context:,} tokens. Setup can check a '
                       f'{selected["context"]:,}-token window on this host.')
    elif selected:
        reason = f'{selected["model"]} fits the estimated {selected["context"]:,}-token analysis window.'
    else:
        reason = 'No packaged analysis candidate fits the measured host resources.'
    if context is None and selected and selected['context']<DEFAULT_CONTEXT:
        reason += f' Available memory limits the automatic {DEFAULT_CONTEXT:,}-token target.'
    if selected and (measured:=selected.get('comparison')):
        reason += (f' On this GPU and driver, ROCm completed a matched casting test in '
                   f'{measured["rocm_seconds"]:.2f} seconds versus {measured["vulkan_seconds"]:.2f} on Vulkan.')
    studies = comparison_candidates(rows,installed and installed['identity'])
    return {'active':installed,'ready':ready,'recommended':selected,'profiles':rows,'reason':reason,
            'speaker_policy':decision_route(installed['identity'] if ready else None),
            'speaker_passes':speaker_passes(rows,installed=installed['identity'] if ready else None),
            'comparison_profile':studies[0]['profile'] if studies else None,
            'setup_command':command(store.root,'setup','--cast-analysis') if selected or installed else None}


def owned_asset_directory(store,artifact):
    path = asset_path(store,artifact)
    for directory in (path.parent.parent,path.parent):
        if directory.is_symlink() or directory.is_junction() or directory.exists() and not directory.is_dir():
            raise Error('unsafe_path','Local analysis assets require an owned directory.')
        directory.mkdir(exist_ok=True)
    return path


def get_asset(store,artifact,cache,progress):
    destination = owned_asset_directory(store,artifact)
    source = Path(cache)/artifact['path'] if cache else None
    if source and source.is_file() and not destination.exists():
        if source.stat().st_size!=artifact['bytes'] or filehash(source)!=artifact['sha256']:
            raise Error('asset_integrity',f'Cached {artifact["path"]} does not match the pinned size and digest.')
        with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as stream:
            staging = Path(stream.name)
        try:
            shutil.copyfile(source,staging)
            os.replace(staging,destination)
        finally:
            staging.unlink(missing_ok=True)
    acquire(artifact['url'],destination,artifact['sha256'],artifact['bytes'],progress=progress)
    return destination


def check_archive(path,budget):
    if path.suffix=='.zip':
        with zipfile.ZipFile(path) as archive:
            entries = archive.infolist()
            size = sum(row.file_size for row in entries)
    else:
        with tarfile.open(path) as archive:
            entries = archive.getmembers()
            size = sum(row.size for row in entries)
    if len(entries)>1024 or size>budget:
        raise Error('runtime_layout','The local analysis runtime exceeds its pinned extraction budget.')


def device_name(row,executable):
    if row['backend']=='cpu':
        return None
    try:
        listing = subprocess.run([str(executable),'--list-devices'],stdin=subprocess.DEVNULL,
                                 capture_output=True,text=True,timeout=12,check=True,
                                 env=runtime_scratch.environment(native_environment(executable)),cwd=executable.parent)
    except (OSError,subprocess.SubprocessError) as error:
        raise Error('cast_device','The pinned analysis runtime could not list usable devices.') from error
    lines = listing.stdout+'\n'+listing.stderr
    label_prefix = {'vulkan':'Vulkan','rocm':'ROCm'}[row['backend']]
    options = re.findall(rf'^\s*({label_prefix}\d+):\s*(.+?)\s*\(\d+ MiB, \d+ MiB free\)\s*$',lines,re.M)
    expected = row['device']
    if row['backend']=='rocm':
        expected = re.sub(r' \(RADV [^)]+\)$','',expected)
    matches = [label for label,name in options if name.strip()==expected]
    if len(matches)==1:
        return matches[0]
    guess = f'Vulkan{row["vulkan_index"]}'
    if row['backend']=='vulkan' and row['pci_bus'] and guess in matches:
        return guess
    raise Error('cast_device','The pinned runtime did not unambiguously match the selected hardware device.')


def verify_cache(runtime,recipe):
    allocation = runtime.allocation
    modes = [(entry['key'],entry['value']) for entry in allocation['cache'] if entry['key']!='none']
    modes.extend((entry['key'],entry['value']) for entry in allocation['structured_cache']
                 if entry['layers']>0 and entry['storage_mib']>0)
    if not modes or modes[0]!=(recipe.cache_key,recipe.cache_value):
        raise Error('cast_cache_unverified','The runtime did not verify the selected target cache format.')
    expected = recipe.draft_cache_key,recipe.draft_cache_value
    if recipe.draft and (len(modes)<2 or any(mode!=expected for mode in modes[1:])):
        raise Error('cast_cache_unverified','The runtime did not verify the selected draft cache format.')


def configure(store,row,cache,progress):
    pending = [(artifact,owned_asset_directory(store,artifact)) for artifact in files(row)]
    need = sum(remaining_bytes(artifact['url'],path,artifact['sha256'],artifact['bytes'])
               for artifact,path in pending)+row['runtime']['expanded_budget_bytes']+GIB
    if shutil.disk_usage(store.root).free<need:
        raise Error('disk_space','Not enough space to finish this analysis profile with extraction headroom.')
    assets = {artifact['sha256']:get_asset(store,artifact,cache,progress) for artifact,_ in pending}
    archive,target = (assets[row[part]['sha256']] for part in ('runtime','target'))
    draft,adapter = (assets[row[part]['sha256']] if row.get(part) else None for part in ('draft','adapter'))
    shipping = row['runtime']
    check_archive(archive,shipping['expanded_budget_bytes'])
    variant = 'windows_x86_64' if archive.suffix=='.zip' else 'linux_x86_64'
    directory,executable = verified_runtime(archive.parent,archive,shipping['sha256'],variant,progress,program='llama-server')
    current = next((option for option in candidates(store,inspect_host(),row['context'])
                    if identity(option)==identity(row)),None)
    if current is None or not current['fits']:
        raise Error('cast_profile_changed','The device or available resources changed during installation.',
                    current['reason'] if current else command(store.root,'doctor'))
    if progress:
        progress.stage(f'Checking {row["profile"]} on an attributed repeated-line control')
    recipe = LocalTextRecipe(executable,target,row['context'],row['cache_key'],row['cache_value'],
                             row['threads'],device_name(row,executable),row['pci_bus'],draft,
                             microbatch=row.get('microbatch'),adapter=adapter)
    start = time.monotonic()
    with LocalTextRuntime(recipe,store.root/'runtime') as runtime:
        opened = time.monotonic()
        verify_cache(runtime,recipe)
        result,probe = runtime.decide(CONTROL,SCHEMA,40)
        if adapter:
            selected,control = runtime.score_options({'source':'<q>“Yes,”</q> Mira said.'},
                'Who speaks the words inside <q> in the source? Choose none if the speaker is absent or unclear.',
                {'mira':'Mira','jon':'Jon'},adapted=True)
            restored,_ = runtime.decide(CONTROL,SCHEMA,40)
            if selected!='mira' or restored!=EXPECTED:
                raise Error('cast_control','The option control or subsequent ordinary text control failed.')
        finished = time.monotonic()
        if result!=EXPECTED or (row['draft'] and not probe['timings'].get('draft_n_accepted')):
            raise Error('cast_control','The local runtime did not pass the repeated-line casting control.')
        rss = process_peak_rss(runtime.process.pid)
    measured = {'startup_seconds':round(opened-start,3),'decision_seconds':round(finished-opened,3),
                'placement':runtime.placement,'allocation':runtime.allocation,'control':result,
                'usage':probe['usage'],'timings':probe['timings'],'control_sha256':key(CONTROL),
                'peak_process_rss_bytes':rss}
    if adapter:
        measured['adapter_control'] = control
    return {'identity':identity(row),'recipe':{
                **({'adapter':str(adapter)} if adapter else {}),
                'executable':str(recipe.executable),'model':str(recipe.model),'context':recipe.context,
                'cache_key':recipe.cache_key,'cache_value':recipe.cache_value,'threads':recipe.threads,
                'device':recipe.device,'pci_bus':recipe.pci_bus,'draft':str(recipe.draft) if recipe.draft else None,
                **({'microbatch':recipe.microbatch} if recipe.microbatch is not None else {})},
            'runtime_tree_sha256':key(runtime_tree(directory)),'model_sha256':row['target']['sha256'],
            'draft_sha256':row['draft']['sha256'] if row['draft'] else None,'measurement':measured}


def process_peak_rss(pid):
    try:
        status = Path(f'/proc/{pid}/status').read_text()
    except OSError:
        return None
    found = re.search(r'^VmHWM:\s+(\d+) kB$',status,re.M)
    return int(found[1])*1024 if found else None


def provision(store,progress,cache=None,profile=None,context=None):
    rows = candidates(store,inspect_host(),context)
    experiment = profile in ('speaker-comparison','speaker-pass')
    if profile=='speaker-pass':
        ordered = speaker_passes(rows)
        candidates_by_profile = {row['profile']:row for row in rows}
        rows = [candidates_by_profile[item['profile']] for item in ordered]
    elif experiment:
        installed = active(store)
        rows = comparison_candidates(rows,installed and installed['identity'])
    elif profile:
        rows = [row for row in rows if row['profile']==profile]
        if not rows:
            raise Error('cast_profile',f'Unknown or unavailable cast analysis profile {profile!r}.',
                        command(store.root,'doctor','--json'))
    available = [row for row in rows if row['fits'] and (profile or row['auto_eligible'])]
    if not available:
        reason = next((row['reason'] for row in rows if row['reason']),'There is no packaged analysis runtime for this host.')
        raise Error('cast_profile_fit',reason,command(store.root,'doctor','--json'))
    failures = []
    for row in available:
        try:
            qualified = configure(store,row,cache,progress)
        except Error as error:
            if (profile and not experiment) or not (error.code.startswith('local_text_') or error.code.startswith('cast_')):
                raise
            failures.append({'profile':row['profile'],'code':error.code,'message':error.message})
            if progress:
                progress.stage(f'{row["profile"]} failed the device or model control. Checking the next fitting candidate.')
            continue
        result = {'schema_version':1,'fingerprint':key(qualified),'qualification':qualified,
                  'rejected':failures}
        writejson(store.root/SETTINGS,result)
        return result
    raise Error('cast_profiles_failed','No fitting cast analysis profile passed its local runtime and attribution check.',
                'See hamr doctor --json for the candidates. '+ '; '.join(f'{f["profile"]} ({f["code"]})' for f in failures))
