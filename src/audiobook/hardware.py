"""Read-only host observations and advisory backend choices; never activate a model."""
from __future__ import annotations

from . import scratch as runtime_scratch
import csv
import ctypes.util
import io
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import json
from .runtime_catalog import runtime_key
from .core import loadjson

GIB = 1024 ** 3
UPSTREAM = 'https://github.com/HoppouAI/Breeze-TTS-2.cpp/blob/4110a9fff4e47d4d1ba850d92d81f3ba86bf39c6/README.md#weights'
# Conservative working ranges, not measurements or hard admission limits.
# GPU lower bounds follow the pinned upstream table. CPU offload is unmeasured.
BUDGETS = {
    'vulkan-f16': ((7, 9), (4, 8), 'F16', 'Least weight compression; reference baseline.', 'Local speech/clone rendering on Radeon RX 6800 XT 16 GiB.'),
    'vulkan-q8': ((4, 6), (3, 6), 'Q8', 'Smaller weights and lower memory use. Compresses parts of the depth decoder and codec.', 'Local matched speech/clone controls on Radeon RX 6800 XT 16 GiB.'),
    'vulkan-q6': ((3.5, 5), (3, 6), 'Q6', 'More compression; speed and quality need local comparison.', None),
    'vulkan-q4': ((3, 4.5), (3, 6), 'Q4', 'Smallest implemented GPU model; greater compression tradeoff.', None),
    'vulkan-q8-cpu-text-encoder': ((4, 6), (8, 12), 'Q8', 'Same Q8 weights; CPU text encoding can reduce GPU pressure and slow generation. Budget conservatively until measured.', None),
    'cpu-f16': ((0, 0), (10, 16), 'F16', 'F16 weights on the CPU; highest memory budget, potentially very slow.', None),
    'cpu-q8': ((0, 0), (8, 12), 'Q8', 'Q8 weights on the CPU; trades memory and time for less compression.', None),
    'cpu-q6': ((0, 0), (7, 11), 'Q6', 'Q6 weights on the CPU; intermediate memory/precision choice.', None),
    'cpu-q4': ((0, 0), (6, 10), 'Q4', 'No GPU work; CPU generation may be much slower than playback.', None),
}


def _command(args):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=5, check=False, env=runtime_scratch.environment())
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.SubprocessError) as exc:
        return None, '', type(exc).__name__


def _read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ''


def _integer(path):
    try:
        return int(_read(path))
    except ValueError:
        return None


def _reclaimable_file_cache(folder, used):
    """Credit inactive disk pages that can be reclaimed without swap or writeback."""
    minimum = _read(folder/'memory.min')
    if minimum=='max':
        return 0
    fields = dict(re.findall(
        r'^(file|shmem|inactive_file|file_dirty|file_writeback)\s+(\d+)$',
        _read(folder/'memory.stat'), re.M))
    if len(fields)!=5:
        return 0
    cold = min(int(fields['inactive_file']),int(fields['file'])-int(fields['shmem']))
    clean = cold-int(fields['file_dirty'])-int(fields['file_writeback'])
    above_reserve = used-(int(minimum) if minimum.isdecimal() else 0)
    return max(0,min(clean,above_reserve))


def effective_ram(host_available,sysroot,procroot):
    """Limit available memory to the tightest Linux cgroup v2 ancestor."""
    root=sysroot/'fs/cgroup'
    path=next((line[3:] for line in _read(procroot/'self/cgroup').splitlines() if line.startswith('0::/')),None)
    candidates=[host_available] if host_available is not None else []
    if path is not None and '..' not in Path(path).parts:
        group=root/path.lstrip('/')
        for folder in (group,*group.parents):
            if not folder.is_relative_to(root):break
            limit,used=_integer(folder/'memory.max'),_integer(folder/'memory.current')
            if limit is not None and used is not None:
                cache = _reclaimable_file_cache(folder,used)
                candidates.append(max(0,limit-max(0,used-cache)))
    return min(candidates,default=None)


def linux_memory(procroot=Path('/proc')):
    return {k:int(v)*1024 for k,v in re.findall(r'^(MemTotal|MemAvailable):\s+(\d+)',_read(procroot/'meminfo'),re.M)}


def inspect_host(sysroot=Path('/sys'), procroot=Path('/proc'), command=_command):
    """No model/download; optional bounded vendor and Vulkan information tools."""
    system = platform.system()
    linux = system == 'Linux'
    memory = linux_memory(procroot) if linux else {}
    cpu = _read(procroot / 'cpuinfo') if linux else ''
    flags = re.search(r'^flags\s*:\s*(.*)$', cpu, re.M)
    pci = {}
    if linux and shutil.which('lspci'):
        code, out, _ = command(['lspci', '-D', '-nn'])
        if code == 0:
            for row in out.splitlines():
                if re.search(r'VGA|3D controller|Display controller', row, re.I):
                    bus, _, description = row.partition(' ')
                    pci[bus] = description
    gpus = []
    seen = set()
    cards = sorted((sysroot / 'class/drm').glob('card[0-9]*')) if linux else []
    for card in cards:
        if not re.fullmatch(r'card\d+', card.name) or not (card / 'device').exists():
            continue
        device = (card / 'device').resolve()
        if str(device) in seen:
            continue
        seen.add(str(device))
        vendor = {'0x1002': 'AMD', '0x10de': 'NVIDIA', '0x8086': 'Intel'}.get(_read(device / 'vendor'), 'Unknown')
        driver = (device / 'driver').resolve().name if (device / 'driver').exists() else None
        gpus.append({'device': str(device), 'pci_bus': device.name, 'vendor': vendor,
                     'driver': driver, 'pci_id': _read(device / 'device'),
                     'name': pci.get(device.name, f'{vendor} GPU {_read(device / "device")}').strip(),
                     'vram_bytes': _integer(device / 'mem_info_vram_total'),
                     'used_bytes': _integer(device / 'mem_info_vram_used')})
    if shutil.which('nvidia-smi'):
        code, out, _ = command(['nvidia-smi', '--query-gpu=pci.bus_id,name,memory.total,memory.free', '--format=csv,noheader,nounits'])
        if code == 0:
            for row in csv.reader(io.StringIO(out)):
                if len(row) != 4:
                    continue
                bus, name, total, free = [v.strip() for v in row]
                bus = re.sub(r'^00000000:', '0000:', bus).lower()
                try:
                    total, free = int(total) * 1024**2, int(free) * 1024**2
                except ValueError:
                    continue
                gpu = next((g for g in gpus if g['pci_bus'].lower() == bus), None)
                if gpu is None:
                    gpu = {'device': bus, 'pci_bus': bus, 'driver': 'nvidia', 'pci_id': ''}
                    gpus.append(gpu)
                gpu.update(name=name, vendor='NVIDIA', vram_bytes=total, used_bytes=max(0, total-free))
    for gpu in gpus:
        total, used = gpu.get('vram_bytes'), gpu.get('used_bytes')
        gpu['available_vram_bytes'] = max(0, total-used) if total is not None and used is not None else None
        gpu['memory_kind'] = 'dedicated' if total else 'unknown_or_shared'
        if linux and gpu['vendor']=='AMD' and gpu['driver']=='amdgpu':
            gpu['rocm_kfd_access'] = os.access('/dev/kfd',os.R_OK|os.W_OK)
    vulkan = {'status': 'unknown', 'loader_found': bool(ctypes.util.find_library('vulkan')), 'devices': [],
              'reason': 'vulkaninfo is not installed; GPU/driver presence alone does not prove usable Vulkan. Install vulkan-tools and run vulkaninfo --summary.'}
    if shutil.which('vulkaninfo'):
        code, out, err = command(['vulkaninfo', '--summary'])
        devices = []
        for block in re.split(r'GPU\d+\s*:', out)[1:]:
            name = re.search(r'deviceName\s*=\s*(.+)', block)
            kind = re.search(r'deviceType\s*=\s*(.+)', block)
            if name:
                devices.append({'name': name[1].strip(), 'type': kind[1].strip() if kind else 'unknown'})
        real = [d for d in devices if 'CPU' not in d['type'].upper() and not re.search(r'llvmpipe|lavapipe|software', d['name'], re.I)]
        if code == 0 and real:
            vulkan.update(status='available', devices=devices, reason='vulkaninfo enumerated a hardware Vulkan device; model allocation and speech are not tested.')
            if not gpus:
                gpus = [{'name': d['name'], 'vendor': 'Unknown', 'vram_bytes': None, 'available_vram_bytes': None, 'memory_kind': 'unknown_or_shared'} for d in real]
        elif code == 0 and devices:
            vulkan.update(status='unavailable', devices=devices, reason='Only a software/CPU Vulkan device was enumerated.')
        elif code is None:
            vulkan.update(reason='vulkaninfo could not complete within its bounded probe; Vulkan support remains unknown.')
        else:
            vulkan.update(status='unavailable', reason='vulkaninfo failed to enumerate hardware devices. Check the Vulkan loader, vendor driver/ICD and device access.', diagnostic=(err or out)[-400:])
    if system in ('Linux', 'Windows'):
        code, out, err = command([sys.executable, '-m', 'audiobook.vulkan_probe'])
        try:
            probe = json.loads(out) if code == 0 else None
        except ValueError:
            probe = None
        if isinstance(probe, dict) and probe.get('status') in ('available', 'unavailable'):
            vulkan.update(probe, probe='built-in Vulkan inventory')
            if probe['status'] == 'available':
                vulkan['loader_found'] = True
            for index, device in enumerate(probe.get('devices', [])):
                if device.get('type') not in ('INTEGRATED_GPU', 'DISCRETE_GPU', 'VIRTUAL_GPU'):
                    continue
                bus = device.get('pci_bus')
                gpu = next((g for g in gpus if g.get('pci_bus')==bus and bus),None)
                if gpu is None:
                    gpu = next((g for g in gpus if not g.get('vulkan_device') and (not bus or not g.get('pci_bus'))
                                and g.get('pci_id', '').lower() == f'0x{device.get("device_id", -1):04x}'), None)
                if gpu is None:
                    gpu = next((g for g in gpus if not g.get('vulkan_device') and not g.get('pci_id') and g['name'].casefold() == device['name'].casefold()), None)
                if gpu is None:
                    gpu = {'device': f'vulkan:{index}', 'vendor': {0x1002:'AMD',0x10de:'NVIDIA',0x8086:'Intel'}.get(device.get('vendor_id'), 'Unknown'), 'driver': 'Vulkan', 'pci_id': f'0x{device.get("device_id", 0):04x}'}
                    gpus.append(gpu)
                gpu.update(name=device['name'], vulkan_device=True, vulkan_index=index,
                           vulkan_api=device.get('api_version'), vulkan_driver=device.get('driver_version'),
                           vulkan_driver_cache=device.get('driver_cache_uuid'), vulkan_device_uuid=device.get('device_uuid'),
                           vulkan_driver_uuid=device.get('driver_uuid'))
                if bus:
                    gpu['pci_bus'] = bus
                gpu['memory_kind'] = 'shared' if device['type'] == 'INTEGRATED_GPU' else 'dedicated'
                if not gpu.get('vram_bytes'):
                    gpu['vram_bytes'] = device.get('vram_bytes')
                if gpu.get('available_vram_bytes') is None and device.get('available_budget_bytes') is not None:
                    gpu['available_vram_bytes'] = device['available_budget_bytes']
                    gpu['memory_measurement'] = 'driver_budget'
        elif vulkan['status'] != 'available':
            vulkan.update(status='unknown', reason='The built-in Vulkan inventory did not complete. Run vulkaninfo --summary to inspect the driver; no model was loaded.', diagnostic=err[-240:])
    total, available = memory.get('MemTotal'), memory.get('MemAvailable')
    avx2 = 'avx2' in flags[1].split() if flags else None
    if system == 'Windows':
        from .platform_support import windows_memory
        total, available, avx2 = windows_memory()
    host_available=available
    if linux:available=effective_ram(available,sysroot,procroot)
    cpu_count = len(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else os.cpu_count()
    return {'system': system, 'arch': platform.machine(), 'gpus': gpus,
            'ram_total_bytes': total, 'ram_available_bytes': available, 'cpu_avx2': avx2, 'cpu_count': cpu_count, 'vulkan': vulkan,
            'host_ram_available_bytes':host_available,'cgroup_ram_limited':linux and available!=host_available,
            'cuda_visible_devices':os.environ.get('CUDA_VISIBLE_DEVICES')}


def profile_catalog(catalog, host=None):
    from .runtime_catalog import hoppou_archives

    runtime_variants = catalog['runtimes']['hoppou']
    variant = runtime_key(host['system'],host['arch']) if host else runtime_key()
    asset_variant = variant if variant in runtime_variants else 'linux_x86_64'
    recipes = json.loads(Path(__file__).with_name('gguf_recipes.json').read_text(encoding='utf-8'))
    license_bytes = next(f['bytes'] for f in catalog['packages']['official']['files'] if f['path'] == 'LICENSE')
    result = []
    for entry in catalog['profiles']:
        row = {**entry, 'implemented': entry['runtime'] == 'hoppou' and entry['id'] in BUDGETS}
        if entry['id']=='cuda-bf16-fast-decode' and entry['runtime']=='official-cuda':
            from .cuda_setup import ASSETS
            from .cuda_speech import DEVICE_BYTES
            row.update(implemented=True, platforms=['Linux x86_64 with NVIDIA GeForce RTX 5090'],
                       precision='BF16',estimated_peak_vram_gib=[DEVICE_BYTES/GIB,DEVICE_BYTES/GIB],
                       estimated_peak_system_ram_gib=[12,20],
                       memory_basis='27 GiB device admission follows the measured staged CUDA recipe; host RAM is an unmeasured planning estimate.',
                       download_bytes=loadjson(ASSETS)['payload_bytes']+catalog['packages']['official']['payload_bytes'],
                       additional_downloads='Managed Python and the pinned Git checkout are additional.',
                       tradeoff='Native BF16 CUDA with eager prefill and accelerated decoding; RTX 5090 only. Setup verifies speech before activation.',
                       testing_status='locally_tested',
                       testing_evidence='Managed RTX 5090 CUDA setup and five voice designs with five ordinary reference clones passed native device, request and PCM checks. Audible quality is a separate assessment.',
                       memory_source='Local pinned RTX 5090 controls; see docs/ENGINES.md#rtx-5090-cuda-trial.',tensor_recipe=None)
        elif row['implemented']:
            runtime = hoppou_archives(runtime_variants,asset_variant,entry['id'])[0]
            vram, ram, precision, tradeoff, tested = BUDGETS[row['id']]
            package = entry['packages'][0]
            recipe = recipes.get(package)
            if recipe and recipe['model_sha256'] != catalog['packages'][package]['files'][0]['sha256']:
                recipe = None
            status = 'locally_tested' if tested else 'implemented_experimental'
            if variant == 'windows_x86_64':
                status, tested = 'implemented_experimental', None
            if row['id'] == 'cpu-q8' and variant in ('linux_x86_64', 'windows_x86_64'):
                status = 'short_control_tested'
                tested = ('A short Linux control survived interruption and passed speech and M4B checks.'
                          if variant == 'linux_x86_64' else
                          'A short control passed speech and M4B checks on a native Windows runner.')
            if row['id'] == 'cpu-q6' and variant == 'linux_x86_64' and runtime.get('quote_guidance') == 1:
                status = 'short_control_tested'
                tested = 'Short Linux Full Cast and timed-whisper controls passed offline speech and M4B checks.'
            row.update(platforms=['Linux x86_64 with AVX2','Windows x86_64 with AVX2 (preview)'], precision=precision,
                       estimated_peak_vram_gib=list(vram), estimated_peak_system_ram_gib=list(ram),
                       memory_basis='Planning estimates; upstream approximate GPU footprint plus transient headroom. System RAM/offload peaks unmeasured.',
                       download_bytes=runtime['bytes'] + sum(catalog['packages'][p]['payload_bytes'] for p in entry['packages']) + license_bytes,
                       tradeoff=tradeoff, testing_status=status,
                       testing_evidence=tested, memory_source=UPSTREAM, tensor_recipe=recipe)
        else:
            row.update(testing_status='catalog_only', availability='No setup adapter in this release.')
        result.append(row)
    return result


def cuda_advice(host, row):
    reasons = []
    status = 'likely'
    gpu = next((g for g in host['gpus'] if g['name']=='NVIDIA GeForce RTX 5090'),None)
    if host['system']!='Linux' or host['arch']!='x86_64':
        return 'unsupported',['The native CUDA recipe requires Linux x86_64.']
    if gpu is None:
        return 'unsupported',['The native CUDA recipe requires an NVIDIA GeForce RTX 5090.']
    if gpu.get('memory_kind') == 'shared':
        status = 'tentative'
        reasons.append('Shared memory does not establish the CUDA recipe\'s dedicated device-memory fit.')
    visible = host.get('cuda_visible_devices')
    if visible is not None:
        if visible.strip() in ('','-1'):
            return 'unavailable',['CUDA_VISIBLE_DEVICES hides the CUDA device.']
        if visible.strip() != '0':
            status = 'tentative'
            reasons.append('The CUDA device mask needs verification against the native worker before automatic selection.')
    free = gpu.get('available_vram_bytes')
    if free is None:
        status = 'tentative'
        reasons.append('Free CUDA device memory is unknown; setup checks the actual device before loading.')
    else:
        reasons.append(f'{free/GIB:.1f} GiB observed free VRAM; the CUDA recipe requires 27 GiB.')
        if free<row['estimated_peak_vram_gib'][0]*GIB:
            status = 'insufficient_memory'
    ram = host.get('ram_available_bytes')
    low, high = row['estimated_peak_system_ram_gib']
    if ram is None:
        if status=='likely':status = 'tentative'
        reasons.append('Available system RAM is unknown.')
    else:
        reasons.append(f'{ram/GIB:.1f} GiB system RAM available; {low:g}–{high:g} GiB is an unmeasured planning range.')
        if ram<low*GIB:status = 'insufficient_memory'
        elif ram<high*GIB and status=='likely':status = 'tentative'
    reasons.append('Setup verifies the pinned CUDA device, runtime and speech before activation.')
    return status,reasons


def advise(host, catalog):
    profiles = profile_catalog(catalog,host)
    warnings = []
    supported = runtime_key(host['system'],host['arch']) in catalog['runtimes']['hoppou']
    candidates = host['gpus']
    if host['vulkan']['status'] == 'available' and any(g.get('vulkan_device') for g in candidates):
        candidates = [g for g in candidates if g.get('vulkan_device')]
    gpu = max(candidates, key=lambda g: g.get('available_vram_bytes') or 0, default=None)
    free = gpu.get('available_vram_bytes') if gpu else None
    ram = host.get('ram_available_bytes')
    if host.get('cgroup_ram_limited'):
        warnings.append('Profile advice uses the memory available to this Linux cgroup.')
    if len(host['gpus']) > 1:
        warnings.append('Multiple GPUs detected. Advice assumes the GPU with most observed free VRAM; the backend device choice must be checked separately.')
    if host['cpu_avx2'] is None:
        warnings.append('CPU AVX2 capability could not be determined; the prebuilt runtime requires it.')
    if host['vulkan']['status'] == 'unknown':
        warnings.append(host['vulkan']['reason'])
    if gpu and free is None:
        warnings.append('Free dedicated VRAM is unknown or shared with system RAM; memory fit cannot be established.')
    for row in profiles:
        if not row['implemented']:
            continue
        if row['id']=='cuda-bf16-fast-decode':
            status,reasons = cuda_advice(host,row)
            row.update(compatibility=status,reasons=reasons)
            continue
        reasons = []
        status = 'likely'
        needs_gpu = row['settings'].get('device') != 'cpu'
        if not supported:
            status = 'unsupported'; reasons.append('The packaged speech engine needs x86_64 Linux or Windows. Other engine families require their own adapter.')
        elif host['cpu_avx2'] is False:
            status = 'unsupported'; reasons.append('The prebuilt runtime requires an AVX2 CPU, including for GPU profiles.')
        elif host['vulkan'].get('loader_found') is False:
            loader = 'vulkan-1.dll from a current graphics driver' if host['system']=='Windows' else 'libvulkan.so.1'
            status = 'unavailable'; reasons.append(f'Install the Vulkan loader library ({loader}). The shipped runtime links it even for CPU execution.')
        elif needs_gpu and host['vulkan']['status'] == 'unavailable':
            status = 'unavailable'; reasons.append(host['vulkan']['reason'])
        else:
            if host['cpu_avx2'] is None:
                status = 'tentative'; reasons.append('AVX2 is unverified.')
            if needs_gpu:
                if host['vulkan']['status'] != 'available':
                    status = 'tentative'; reasons.append('Hardware Vulkan support is unverified.')
                if free is None:
                    status = 'tentative'; reasons.append('GPU memory fit is unknown.')
                else:
                    low, high = row['estimated_peak_vram_gib']
                    label = 'driver memory budget' if gpu.get('memory_measurement') == 'driver_budget' else 'observed free VRAM'
                    reasons.append(f'{free/GIB:.1f} GiB {label}; estimated working range {low:g}–{high:g} GiB.')
                    if free < low*GIB:
                        status = 'insufficient_memory'
                    elif free < high*GIB:
                        status = 'tentative'; reasons.append('Only the lower end of the estimated range fits; transient headroom is tight.')
            low, high = row['estimated_peak_system_ram_gib']
            if ram is None:
                if status == 'likely': status = 'tentative'
                reasons.append('Available system RAM is unknown.')
            else:
                reasons.append(f'{ram/GIB:.1f} GiB system RAM available; estimated working range {low:g}–{high:g} GiB.')
                if ram < low*GIB:
                    status = 'insufficient_memory'
                elif ram < high*GIB and status == 'likely':
                    status = 'tentative'
            if not needs_gpu:
                reasons.append('CPU execution does not require a usable Vulkan GPU. The shipped binary still links the Vulkan loader.')
        row.update(compatibility=status, reasons=reasons)
    order = ['vulkan-f16', 'vulkan-q8', 'vulkan-q6', 'vulkan-q4']
    by_id = {r['id']: r for r in profiles if r['implemented']}
    # Prefer headroom over an F16 model that only barely fits. Unknown probes
    # stay advisory; never activate settings based on these observations.
    gpu_rows = [by_id[i] for i in order if gpu is not None and i in by_id and by_id[i]['compatibility'] in ('likely', 'tentative')]
    if free is None:
        gpu_rows.sort(key=lambda r: r['estimated_peak_vram_gib'][1])
    if gpu and gpu.get('memory_kind') == 'shared':
        gpu_rows.sort(key=lambda r: r['estimated_peak_vram_gib'][1])
        warnings.append('Integrated GPU memory is shared with system RAM. Starting with a smaller model leaves more room for the desktop and CPU work.')
        for row in gpu_rows:
            row['compatibility'] = 'tentative'
    roomy = [r for r in gpu_rows if free is not None and free >= r['estimated_peak_vram_gib'][1]*GIB]
    choice = next(iter(roomy), None) or min(gpu_rows, key=lambda r: r['estimated_peak_vram_gib'][1], default=None)
    # The native worker uses CUDA device zero. Only recommend its qualified
    # recipe when one observed GPU and an unmasked fit remove mapping doubt.
    cuda = by_id.get('cuda-bf16-fast-decode')
    if (len(host['gpus']) == 1 and cuda and cuda['compatibility'] == 'likely'
            and cuda['testing_status'] == 'locally_tested'):
        choice = cuda
    if choice is None:
        choice = next((row for profile in ('cpu-q8', 'cpu-q6') if (row := by_id.get(profile))
                       and row['compatibility'] == 'likely' and row['testing_status'] == 'short_control_tested'), None)
        q4 = by_id.get('cpu-q4')
        if choice is None and q4 and q4['compatibility'] in ('likely', 'tentative'):
            choice = q4
    if choice:
        quality_basis = {
            'cuda-bf16-fast-decode': 'prefer the locally tested native NVIDIA route when its full device and host memory budgets fit; this does not establish better sound',
            'cpu-q8': 'prefer the tested Q8 CPU option when memory permits',
            'cpu-q6': 'prefer the tested Q6 CPU option when the estimated Q8 working range is tight',
            'cpu-q4': 'prefer the smallest implemented CPU option when memory is tight',
        }.get(choice['id'], 'prefer reference precision when headroom permits; quality equivalence has not been established')
        recommendation = {'profile': choice['id'], 'command': f'hamr setup --profile {choice["id"]}',
                          'confidence': 'tentative' if choice['compatibility'] != 'likely' or len(host['gpus']) > 1 else 'moderate',
                          'reasons': choice['reasons'], 'testing_status': choice['testing_status'],
                          'uncertainty': 'Fit estimate. Setup checks loading on this computer. Choosing the best sound requires a matched listening comparison.',
                          'quality_basis': quality_basis,
                          'automatic_eligible': choice['compatibility'] == 'likely' and choice['testing_status'] == 'locally_tested' and len(host['gpus']) <= 1}
    else:
        recommendation = None
        warnings.append('No implemented profile has an established memory/platform fit. See profile reasons and the hardware guide.')
    return {'profiles': profiles, 'recommended_profile': recommendation, 'uncertainties': warnings}
