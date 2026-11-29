"""Provision the character retrieval model through the managed cast runtime."""
from pathlib import Path
import shutil
import unicodedata

import numpy as np

from .backend import remaining_bytes, runtime_tree, verified_runtime
from .cast_profiles import CATALOG, MIB, accelerators, architecture, asset_path, fit, route_fingerprint
from .cast_setup import check_archive, device_name, get_asset, owned_asset_directory, process_peak_rss
from .core import Error, filehash, key, loadjson, writejson
from .hardware import inspect_host
from .installation import command
from .local_text import LocalTextRecipe, LocalTextRuntime


SETTINGS = 'cast-embedding.json'
REGISTRY = CATALOG.with_name('embedding_assets.json')
# Keep the tested encoder order and prefer native acceleration within each
# model. Its CPU transport remains available when the accelerator fails setup.
AUTO = ('harrier270_q8', 'f2llm80_q8', 'gist_small_q8', 'leaf_ir_q8_with_head')
TRANSPORT_ORDER = {'rocm':0, 'vulkan':1, 'cpu':2}
CONTROL_DOCUMENTS = [
    'Mara whispered so quietly that the guard on the other side of the door could not hear her.',
    'Professor Elias Rowan is called Professor Rowan by students and Elias by his sister.',
    'The bank charged interest on an unpaid loan.',
    'The damaged water pump stopped the cooling system.',
]
CONTROL_QUERIES = [
    'A character speaks in a hushed voice to avoid being overheard.',
    'What links a teacher’s formal title to his given name?',
]


def profiles(store, host):
    stem = f'{host["system"].lower()}-{architecture(host)}'
    runtimes = loadjson(CATALOG)['runtimes']
    devices = list(accelerators(host))
    free_disk = shutil.disk_usage(store.root).free
    result = {}
    for name, details in loadjson(REGISTRY)['profiles'].items():
        pins = [details['target'], *([details['head']] if 'head' in details else [])]
        weight = details['target']['bytes']
        host_memory = max(details.get('observed_peak_mib',0)*MIB,weight)+128*MIB
        routes = [('cpu',None)]
        routes.extend((route,gpu) for route,gpu in devices if route in details.get('gpu_backends',()))
        for backend,gpu in routes:
            runtime = runtimes.get(f'{stem}-{backend}')
            assets = [runtime,*pins] if runtime else pins
            needed = sum(item['bytes'] for item in assets if not asset_path(store,item).exists())
            device_memory = weight+384*MIB if gpu else 0
            budget = {'estimated_host_bytes':host_memory,'estimated_device_bytes':device_memory,'weights_bytes':weight}
            run_reason = (fit(host,gpu,budget) if runtime else
                          f'This platform has no pinned {backend} embedding runtime.')
            reason = run_reason
            if not reason and free_disk < needed+runtime['expanded_budget_bytes']+128*MIB:
                reason = 'The asset download and runtime staging need more free disk space.'
            selection = name
            device = {}
            if gpu:
                suffix = f'-{host["gpus"].index(gpu)}' if len(host['gpus'])>1 else ''
                selection = f'{name}-{backend}{suffix}'
                device = {'device':gpu['name'],'pci_bus':gpu.get('pci_bus'),'vulkan_index':gpu.get('vulkan_index'),
                          'host_fingerprint':route_fingerprint(host,gpu,backend)}
            result[selection] = {**details,**device,'profile':selection,'runtime':runtime,'backend':backend,
                                 'fits':reason is None,'reason':reason,'run_reason':run_reason,
                                 'estimated_working_bytes':host_memory,'estimated_device_bytes':device_memory,
                                 'pending_download_bytes':needed}
    return result


def active(store):
    try:
        path = store.root/SETTINGS
        if path.is_symlink() or path.is_junction():
            return None
        payload = loadjson(path)
        record = payload['qualification']
        if payload['schema_version']==1 and payload['fingerprint']==key(record):
            return record
    except (KeyError, OSError, ValueError, TypeError):
        pass
    return None


def automatic_profiles(rows):
    for model in AUTO:
        matching = [name for name in rows if name==model or name.startswith(model+'-')]
        yield from sorted(matching,key=lambda name:TRANSPORT_ORDER[rows[name]['backend']])


def advise(store,host):
    rows = profiles(store,host)
    selected = next((name for name in automatic_profiles(rows) if rows[name]['fits']),None)
    installed = active(store)
    return {'active':installed,'recommended':selected,'profiles':rows,
            'reason':('The recommendation prefers a fitting accelerator for the same encoder. '
                      'Setup checks the actual device and passage ranking before activating a route.'),
            'setup_command':command(store.root,'setup','--cast-analysis') if selected else None}


def identity(row):
    fields = ('profile','architecture','pooling','dimensions','context','raw_dimensions',
              'query_prefix','document_prefix','document_template','unicode_normalization','bidirectional')
    if row['backend']!='cpu':
        fields += ('backend','pci_bus','host_fingerprint')
    return {field:row[field] for field in fields if field in row} | {
        'assets':{field:row[field]['sha256'] for field in ('runtime','target','head') if field in row}}


def format_input(row, text, query=False, title=None):
    if not query and 'document_template' in row:
        text = row['document_template'].format(text=text,title_or_none=title or 'none')
    prepared = row['query_prefix' if query else 'document_prefix']+text
    if form:=row.get('unicode_normalization'):
        prepared = unicodedata.normalize(form,prepared)
    return prepared


def projection(path, source, target):
    """Read the pinned LEAF dense layer without loading a second ML framework."""
    data = path.read_bytes()
    import json
    size = int.from_bytes(data[:8],'little')
    fields = json.loads(data[8:8+size])
    views = []
    for name,shape in (('linear.weight',[target,source]),('linear.bias',[target])):
        field = fields[name]
        start,end = field['data_offsets']
        if (field['dtype']!='F32' or field['shape']!=shape or not 0<=start<end<=len(data)-8-size
                or end-start!=4*int(np.prod(shape))):
            raise ValueError('Invalid projection tensor.')
        values = np.frombuffer(data,dtype='<f4',count=(end-start)//4,offset=8+size+start).reshape(shape)
        if not np.isfinite(values).all():
            raise ValueError('Invalid projection value.')
        views.append(values)
    return tuple(views)


def embed(runtime,row,texts,*,query=False,title=None,head=None):
    vectors,observed = runtime.embed([format_input(row,text,query,title) for text in texts])
    matrix = np.asarray(vectors,dtype='<f4')
    if head is not None:
        weights,bias = head
        matrix = matrix @ weights.T + bias
        lengths = np.linalg.norm(matrix,axis=1,keepdims=True)
        if (not np.isfinite(lengths).all()) or (lengths<=0).any():
            raise Error('embedding_projection','The local embedding projection returned invalid vectors.')
        matrix /= lengths
    return matrix,observed


def recipe(row, executable, target, host, *, device=None):
    if row['backend']!='cpu' and not device:
        raise Error('embedding_device','The selected GPU embedding profile has no verified runtime device.')
    bidirectional = row.get('bidirectional',row['pooling']!='last')
    return LocalTextRecipe(executable,target,row['context'],threads=min(4,host.get('cpu_count') or 1),
                           device=device,pci_bus=row.get('pci_bus'),
                           microbatch=row['context'] if bidirectional else 256,
                           pooling=row['pooling'],embedding_dimensions=row.get('raw_dimensions',row['dimensions']),
                           embedding_normalize=-1 if 'head' in row else 2,embedding_bidirectional=bidirectional)


def checked_head(path,row):
    if path is None:
        return None
    if path.is_symlink() or path.parent.is_symlink() or path.parent.is_junction() or filehash(path)!=row['head']['sha256']:
        raise ValueError('projection asset')
    return projection(path,row['raw_dimensions'],row['dimensions'])


def verified_recipe(store,record):
    host = inspect_host()
    action = command(store.root,'setup','--cast-analysis')
    try:
        row = profiles(store,host).get(record['identity']['profile'])
        if row is None:
            raise Error('embedding_fit','The selected embedding device is no longer available.',action)
        if row['run_reason'] or record['identity']!=identity(row):
            raise Error('embedding_fit',row['run_reason'] or 'The selected embedding recipe has changed.',action)
        parent = asset_path(store,row['runtime']).parent
        executable = Path(record['executable'])
        tree = parent / executable.relative_to(parent).parts[0]
        if (not executable.is_file() or any(path.is_symlink() or path.is_junction()
                                           for path in (executable,tree,parent,parent.parent))
                or not executable.resolve().is_relative_to(tree)
                or key(runtime_tree(tree))!=record['runtime_tree_sha256']):
            raise ValueError('runtime')
        target = asset_path(store,row['target'])
        if target.is_symlink() or target.parent.is_symlink() or target.parent.is_junction() or filehash(target)!=row['target']['sha256']:
            raise ValueError('model asset')
        head = checked_head(asset_path(store,row['head']) if 'head' in row else None,row)
        device = record['measurement']['placement']['device'] if row['backend']!='cpu' else None
    except (OSError, KeyError, IndexError, ValueError, TypeError) as error:
        raise Error('embedding_integrity','The character embedding runtime or weights failed verification.',action) from error
    return recipe(row,executable,target,host,device=device),row,head


def provision(store,progress,cache=None,selected=None):
    host = inspect_host()
    rows = profiles(store,host)
    if selected and selected not in rows:
        raise Error('embedding_profile',f'Unknown embedding profile {selected!r}.',command(store.root,'doctor','--json'))
    failures = []
    for name in (selected,) if selected else automatic_profiles(rows):
        row = rows[name]
        if not row['fits']:
            failures.append(row['reason'])
            continue
        pins = [row[field] for field in ('runtime','target','head') if field in row]
        pending = [(pin,owned_asset_directory(store,pin)) for pin in pins]
        additional = sum(remaining_bytes(pin['url'],path,pin['sha256'],pin['bytes']) for pin,path in pending)
        if shutil.disk_usage(store.root).free < additional+pins[0]['expanded_budget_bytes']+128*MIB:
            raise Error('disk_space','There is insufficient space for the selected embedding model.')
        archive,target,*heads = [get_asset(store,pin,cache,progress) for pin in pins]
        bundle = row['runtime']
        check_archive(archive,bundle['expanded_budget_bytes'])
        variant = 'windows_x86_64' if archive.suffix=='.zip' else 'linux_x86_64'
        tree,executable = verified_runtime(archive.parent,archive,bundle['sha256'],variant,progress,program='llama-server')
        head = checked_head(heads[0] if heads else None,row)
        try:
            if progress:
                progress.stage(f'Checking character evidence retrieval with {name}')
            device = device_name(row,executable)
            with LocalTextRuntime(recipe(row,executable,target,host,device=device),store.root/'runtime') as runtime:
                documents,_ = embed(runtime,row,CONTROL_DOCUMENTS,head=head)
                queries,observed = embed(runtime,row,CONTROL_QUERIES,query=True,head=head)
                ranks = np.argmax(queries @ documents.T,axis=1).tolist()
                if ranks!=[0,1]:
                    raise Error('embedding_control',f'{name} failed the passage-ranking control.')
                measurement = {'placement':runtime.placement,'allocation':runtime.allocation,'ranks':ranks,
                               'observation':observed,'peak_process_rss_bytes':process_peak_rss(runtime.process.pid)}
        except Error as error:
            if selected or (error.code!='cast_device' and not error.code.startswith(('local_text_','embedding_'))):
                raise
            failures.append(f'{name}: {error.message}')
            if progress:
                progress.stage(f'{name} failed its device or ranking check. Trying the next fitting route.')
            continue
        outcome = {'identity':identity(row),'executable':str(executable),
                   'runtime_tree_sha256':key(runtime_tree(tree)),'measurement':measurement}
        writejson(store.root/SETTINGS,{'schema_version':1,'fingerprint':key(outcome),'qualification':outcome})
        return outcome
    raise Error('embedding_fit','No selected character embedding profile passed setup. '+' '.join(dict.fromkeys(failures)),
                command(store.root,'doctor','--json'))
