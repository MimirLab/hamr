"""Pinned local casting candidates and their current resource fit."""
import platform
from pathlib import Path
import re
import shutil

from .core import Error, key, loadjson
from .hardware import GIB


CATALOG = Path(__file__).with_name('cast_analysis_assets.json')
DEFAULT_CONTEXT = 32768
AUTO_CONTEXTS = (65536, DEFAULT_CONTEXT, 16384, 8192)
MIB = 1024**2


def allocated_context(tokens):
    if type(tokens) is not int or not 0 < tokens <= 262144:
        raise Error('cast_context','Use a positive analysis context up to the Bonsai 2 limit of 262144 tokens.')
    return (tokens+255)//256*256


def architecture(host):
    machine = host['arch'].lower()
    return {'amd64':'x86_64','arm64':'aarch64'}.get(machine,machine)


def route_fingerprint(host,gpu=None,route='cpu'):
    # Free memory changes between invocations. The physical device, driver,
    # platform and executable configuration determine qualification identity.
    system = {k:host.get(k) for k in ('system','arch','cpu_avx2')}
    system.update(kernel=platform.release(),cpu=platform.processor())
    if host['system']=='Linux':
        try:
            fields = Path('/proc/cpuinfo').read_text().split('\n\n',1)[0]
            system['cpu'] = re.findall(r'^(?:model name|vendor_id|CPU (?:part|implementer)|flags|Features)\s*:\s*(.*)',fields,re.M)
        except OSError:
            pass
    if gpu is not None:
        fields = ('name','vendor','pci_bus','pci_id','driver')
        if route=='vulkan':
            fields += ('vulkan_driver','vulkan_api','vulkan_driver_cache','vulkan_device_uuid','vulkan_driver_uuid')
        system['gpu'] = {name:gpu.get(name) for name in fields}
    return key(system)


def memory(model, weights, context, route, cache, draft=None, adapter=None):
    width = model['attention_layers']*model['kv_heads']*model['head_size']
    # GGML Q8_0 stores 32 values and one two-byte scale per block.
    kv = width*context*34//16 if cache=='q8_0' else width*context*4
    if cache=='k2v3' and model['head_size']==256:
        # Conservative persistent budget for the measured D256 K2/V3 layout.
        # Keep a separate workspace reserve for transient materialization.
        kv = kv//5+width*640*4+8192*model['attention_layers']
    recurrent = model['recurrent_layers']*4*MIB*(9 if draft else 1)
    compute = 384*MIB
    cache_transients = 1280*MIB if cache=='k2v3' else 0
    draft_kv = context*24*1024 if draft else 0
    draft_compute = 384*MIB if draft else 0
    draft_weights = draft['bytes'] if draft else 0
    working = weights['bytes']+kv+recurrent+compute+cache_transients+draft_kv+draft_compute+draft_weights
    adapter_bytes = adapter['bytes'] if adapter else 0
    # Allow a separate staging copy during adapter upload.
    working += adapter_bytes
    host_overhead = 768*MIB+adapter_bytes
    # A dedicated accelerator can still fault the mapped weight pages into
    # host memory during loading. Count those pages independently of VRAM.
    mapped_weights = weights['bytes']+draft_weights+adapter_bytes
    return {'adapter_bytes':adapter_bytes,'weights_bytes':weights['bytes'],'kv_bytes':kv,'recurrent_bytes':recurrent,
            'compute_bytes':compute,'cache_transient_bytes':cache_transients,
            'draft_weights_bytes':draft_weights,'draft_kv_bytes':draft_kv,
            'draft_compute_bytes':draft_compute,'host_overhead_bytes':host_overhead,
            'estimated_host_bytes':host_overhead+(working if route=='cpu' else mapped_weights),
            'estimated_device_bytes':working if route!='cpu' else 0}


def fit(host,gpu,budget):
    available = host.get('ram_available_bytes')
    if available is not None:
        available -= max(0,host.get('reserved_ram_bytes',0))
    total = host.get('ram_total_bytes') or available or 0
    host_need = budget['estimated_host_bytes']+min(2*GIB,max(256*MIB,total//8))
    device_need = budget['estimated_device_bytes']
    dedicated = gpu is not None and gpu.get('memory_kind')=='dedicated'
    if gpu is not None and not dedicated:
        # Count the device-resident weights once in the shared pool.
        mapped = budget.get('weights_bytes',0)+budget.get('draft_weights_bytes',0)+budget.get('adapter_bytes',0)
        host_need += device_need-mapped
    if available is None:
        return 'Available system memory could not be measured.'
    if host_need>available:
        return f'Needs about {host_need/GIB:.2f} GiB of system memory with headroom.'
    if gpu is not None:
        device_free = gpu.get('available_vram_bytes')
        reservation = max(0,gpu.get('reserved_vram_bytes',0))
        if not dedicated and host_need+reservation>available:
            return 'Shared memory is reserved for another stage.'
        device_need += reservation+(512*MIB if dedicated else 0)
        if device_free is None and dedicated:
            return 'Available dedicated device memory could not be measured.'
        if device_free is not None and device_need>device_free:
            return f'Needs about {device_need/GIB:.2f} GiB available on {gpu["name"]} with headroom.'
    return None


def files(row):
    return [row['runtime'],row['target'],*(row[name] for name in ('draft','adapter') if row.get(name))]


def asset_path(store,artifact):
    return store.root/'assets'/'cast-analysis'/artifact['sha256']/artifact['path']


def accelerators(host):
    gpus = host.get('gpus',())
    if host.get('vulkan',{}).get('status')=='available':
        yield from (('vulkan',gpu) for gpu in gpus if gpu.get('vulkan_device')
                    and not re.search(r'llvmpipe|lavapipe|software',gpu['name'],re.I))
    yield from (('rocm',gpu) for gpu in gpus if gpu.get('rocm_kfd_access'))


def candidates(store,host,requested_context=None):
    catalog = loadjson(CATALOG)
    automatic = requested_context is None
    contexts = AUTO_CONTEXTS if automatic else (allocated_context(requested_context),)
    system = host['system'].lower()
    stem = f'{system}-{architecture(host)}'
    free_disk = shutil.disk_usage(store.root).free-max(0,host.get('reserved_disk_bytes',0))
    routes = [*accelerators(host),('cpu',None)]
    result = []
    experiments = []
    for tier,model in reversed(tuple(catalog['models'].items())):
        tier_rows = []
        for route,gpu in routes:
            variants = [('pq2_0','f16',None),('pq2_0','q8_0',None),('ptq1_0','f16',None)]
            drafter = next((pin for name,pin in model['assets'].items() if name.startswith('dflash2-')),None)
            if drafter and gpu is not None:
                variants.append(('pq2_0','f16',drafter))
            for packing,cache,draft in variants:
                bundle = catalog['runtimes'].get(f'{stem}-{route}')
                if bundle is None:
                    continue
                suffix = '-dflash2' if draft else '-q8' if cache=='q8_0' else '-ptq' if packing=='ptq1_0' else ''
                row = profile(store,host,gpu,tier,model,bundle,packing,cache,draft,
                              contexts,requested_context,route,suffix,free_disk)
                evidence = route_evidence(catalog,host,gpu,tier,row)
                if evidence:
                    row['comparison'] = evidence
                elif automatic and route_evidence(catalog,host,gpu,tier,row,at_requested_context=False):
                    row['previously_preferred_backend'] = True
                tier_rows.append(row)
                adapter = catalog.get('decision_adapter')
                if (adapter and packing=='pq2_0' and cache=='f16' and draft is None
                        and row['target']['sha256']==adapter['base_sha256']):
                    experiments.append(profile(store,host,gpu,tier,model,bundle,packing,cache,None,
                        contexts,requested_context,route,'-decider',free_disk,adapter=adapter))
            if tier=='27b' and route=='rocm' and (bundle:=catalog['runtimes'].get(f'{stem}-bee-rocm')):
                row = profile(store,host,gpu,tier,model,bundle,'pq2_0','k2v3',None,
                              contexts,requested_context,route,'-bee-k2v3',free_disk)
                row['microbatch'] = 8
                tier_rows.append(row)
        if tier=='4b' and (bundle:=catalog['runtimes'].get(f'{stem}-bee-cpu')):
            tier_rows.append(profile(store,host,None,tier,model,bundle,'pq2_0','k2v3',None,
                                     contexts,requested_context,'cpu','-bee-k2v3',free_disk))
        result.extend(sorted(tier_rows,key=lambda row:not (
            'comparison' in row or row.get('previously_preferred_backend'))))
    if automatic:
        # Aim for a useful long-form window before falling back on a small
        # host. Preserve the quality and backend ordering inside that group.
        result.sort(key=lambda row:max(0,DEFAULT_CONTEXT-row['context']))
    return result+experiments


def route_evidence(catalog,host,gpu,tier,row,*,at_requested_context=True):
    if gpu is None:
        return None
    for comparison in catalog.get('comparisons',[]):
        if (comparison['system']==host['system'] and comparison['arch']==architecture(host)
                and all(comparison[name]==gpu.get(name) for name in ('pci_id','driver','vulkan_driver'))
                and comparison['packing']==row['packing'] and comparison['cache']==row['cache_key']==row['cache_value']
                and comparison['decoding']==row['decoding']
                and (not at_requested_context or row['context']<=comparison['max_context'])
                and comparison['preferred_backend']==row['backend']):
            return comparison['models'].get(tier)
    return None


def profile(store,host,gpu,tier,model,bundle,packing,cache,draft,contexts,requested,route,suffix,free_disk,*,adapter=None):
    target = model['assets'][packing]
    for context in contexts:
        budget = memory(model,target,context,route,cache,draft,adapter)
        reason = fit(host,gpu,budget)
        if reason is None:
            break
    device_slot = f'-{host["gpus"].index(gpu)}' if gpu and len(host['gpus'])>1 else ''
    identifier = f'bonsai-{tier}-{route}{device_slot}{suffix}'
    row = {'profile':identifier,'model':f'Ternary Bonsai 2 {tier.upper()}','packing':packing,
           'model_revision':model['revision'],'runtime':bundle,'target':target,'draft':draft,
           'backend':route,'device':gpu['name'] if gpu else None,'pci_bus':gpu.get('pci_bus') if gpu else None,
           'vulkan_index':gpu.get('vulkan_index') if gpu else None,'host_fingerprint':route_fingerprint(host,gpu,route),
           'requested_context':requested if requested is not None else DEFAULT_CONTEXT,'context':context,
           'context_selection':'automatic' if requested is None else 'explicit',
           'cache_key':'kvarn2' if cache=='k2v3' else cache,'cache_value':'kvarn3' if cache=='k2v3' else cache,
           'decoding':'dflash2' if draft else 'ordinary','memory':budget,
           'auto_eligible':draft is None and cache!='k2v3',
           'threads':min(4,host.get('cpu_count') or 1)}
    if adapter:
        row.update(adapter=adapter,auto_eligible=False)
    missing = 0
    for artifact in files(row):
        path = asset_path(store,artifact)
        if not path.is_file() or path.stat().st_size!=artifact['bytes']:
            missing += artifact['bytes']
    peak_disk = missing+bundle['expanded_budget_bytes']
    if reason is None and peak_disk+GIB>free_disk:
        reason = f'Needs about {(peak_disk+GIB)/GIB:.2f} GiB of disk space including extraction and headroom.'
    row.update(fits=reason is None,reason=reason,download_bytes=missing,peak_disk_bytes=peak_disk,
               memory_basis='Planning estimates for the exact recipe. Setup verifies device, context and source decisions.')
    return row


def decision_route(identity, *, comparison=False):
    """Separate the issued speaker policy from optional resident measurements."""
    arms = []
    if (comparison and identity and identity.get('decoding')=='ordinary'
            and len(identity.get('archives',()))>=2):
        catalog = loadjson(CATALOG)
        runtime,model,*other = identity['archives']
        supported = {catalog['models'][tier]['assets']['pq2_0']['sha256'] for tier in ('9b','27b')}
        adapter = catalog['decision_adapter']
        if (model in supported and identity.get('cache_key')==identity.get('cache_value')=='f16'
                and runtime in {row['sha256'] for row in catalog['runtimes'].values()
                                if row.get('revision')==catalog['runtimes']['linux-x86_64-cpu']['revision']}):
            arms.append('grouped')
            if model==adapter['base_sha256'] and other==[adapter['sha256']]:
                arms.append('adapted')
    return {'issued':'enhanced' if identity else 'code','comparisons':arms,
            'automatic_decisions':False,'reason':'No specialist has met the independent speaker promotion criteria.'}


def comparison_candidates(rows, installed):
    """Prefer an existing matching installation when explicitly comparing adapter coverage."""
    def priority(row):
        configured = bool(installed and installed.get('archives')==[x['sha256'] for x in files(row)]
                        and installed.get('host_fingerprint')==row['host_fingerprint']
                        and installed.get('cache_key')==installed.get('cache_value')=='f16'
                        and installed.get('decoding')=='ordinary')
        return (not configured,row['backend']=='cpu',not row.get('adapter'),-row['context'],row['download_bytes'])
    return sorted((r for r in rows if r['fits'] and decision_route(
        {**r,'archives':[a['sha256'] for a in files(r)]},comparison=True)['comparisons']),key=priority)


def speaker_passes(rows, *, installed=None, resident=None, measurements=None):
    """Plan a complete pass. Only trusted, exact-profile evaluation rows enter the ranking."""
    from .cast_setup import identity

    if measurements is None:
        measurements = loadjson(CATALOG).get('speaker_measurements',())
    measured = {key(item['identity']):item for item in measurements if item['task']=='speaker'}
    options = []
    for row in rows:
        if not row['fits'] or not row['auto_eligible']:
            continue
        profile = identity(row)
        stats = measured.get(key(profile),{})
        proven = (stats.get('independent') and stats.get('issued',0)>=200 and stats.get('books',0)>=6
                  and stats.get('domain_book') and stats.get('precision_lower',0)>=.95
                  and stats.get('protected_changes')==0 and stats.get('net_gain',0)>0
                  and stats.get('accepted') is True)
        live = profile==resident
        seconds = None
        if stats and 'pass_seconds' in stats:
            seconds = stats['pass_seconds']+(0 if live else stats['transition_seconds'])
        # Unknown timings are not zero. Without comparative evidence preserve
        # the catalogue's ordinary quality order within the same context tier.
        options.append({'profile':row['profile'],'identity':profile,
                        'validated_gain':stats['net_gain'] if proven else None,
                        'installed':profile==installed,'resident':live,'seconds':seconds,
                        'loads':int(not live),'peak_disk_bytes':row['peak_disk_bytes'],
                        'memory':row['memory'],'passes':['identity','proposal','verification'],
                        'comparisons':decision_route(profile,comparison=True)['comparisons']})
    def ranking(item):
        gain = item['validated_gain']
        return (gain is None,-(gain or 0),item['seconds'] is None,item['seconds'] or 0,
                not item['resident'])
    return sorted(options,key=ranking)
