"""Pin the locally qualified official CUDA speech recipe and verify its receipts."""

from . import scratch as runtime_scratch
from pathlib import Path
import platform
import subprocess

from .core import Error, digest, filehash, key, loadjson
from .cuda_speech_worker import ADAPTER, MAX_FRAMES, request_digest

DEVICE = 'CUDA: NVIDIA GeForce RTX 5090'
PROFILE = 'cuda-bf16-fast-decode'
# The local 5090 control reserved 24.67 GiB before driver and context overhead.
DEVICE_BYTES = 27 * 1024**3
# Cold storage can take several minutes to load and warm the CUDA model.
STARTUP_SECONDS = 1800
ENVIRONMENT_CHECK_SECONDS = 120
WORKER = Path(__file__).with_name('cuda_speech_worker.py')


def require_host():
    """Check host driver and memory before reading a staged checkpoint."""
    from .hardware import _command

    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise Error('unsupported_platform','This staged CUDA recipe requires Linux x86_64.')
    code, output, diagnostic = _command(
        ['nvidia-smi','--query-gpu=name,memory.free','--format=csv,noheader,nounits'])
    if code == 18 or 'driver/library version mismatch' in (output+diagnostic).casefold():
        raise Error('cuda_driver_mismatch','The loaded NVIDIA driver and userspace libraries differ.',
                    'Bring the NVIDIA driver components back into alignment and repeat setup.')
    if code != 0 or not output.strip():
        return  # The CUDA worker can verify the device directly.
    devices = [line.partition(',') for line in output.splitlines()]
    free = [memory.strip() for name, _, memory in devices if f'CUDA: {name.strip()}' == DEVICE]
    if not free:
        raise Error('cuda_unavailable','This staged CUDA recipe requires an NVIDIA GeForce RTX 5090.')
    if all(memory.isascii() and memory.isdecimal() for memory in free) and (
            max(map(int,free)) * 1024**2 < DEVICE_BYTES):
        raise Error('insufficient_memory','This staged CUDA recipe requires 27 GiB of free device memory.',
                    'Release other GPU allocations before repeating setup.')


def official_package():
    catalog = loadjson(Path(__file__).with_name('catalog.json'))
    return catalog['runtimes']['official-cuda'], catalog['packages']['official']


def matches_pinned_recipe(identity):
    if identity.get('adapter') != ADAPTER:
        return False
    runtime, package = official_package()
    return (identity.get('profile') == PROFILE and identity.get('runtime_revision') == runtime['revision']
            and identity.get('model_sha256') == key(package)
            and identity.get('settings') == {'device':'cuda','parallel':1})


def source_digest(source):
    files = [source/'configs/fast.json']
    for name in ('breeze_infer', 'models'):
        files.extend((source/name).rglob('*.py'))
    return key({str(path.relative_to(source)): filehash(path) for path in files})


def worker_environment(source, cache, environment):
    return {**environment, 'PYTHONPATH': str(source), 'PYTHONNOUSERSITE': '1',
            'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1', 'TOKENIZERS_PARALLELISM': 'false',
            'OMP_NUM_THREADS': '4', 'MKL_NUM_THREADS': '4',
            'TRITON_CACHE_DIR': str(cache/'triton-cache'), 'TORCHINDUCTOR_CACHE_DIR': str(cache/'inductor-cache')}


def environment_digest(python):
    packages = subprocess.check_output([str(python), '-Im', 'pip', 'freeze'], text=True,
                                       timeout=ENVIRONMENT_CHECK_SECONDS, env=runtime_scratch.environment())
    return key(packages.splitlines())


def validate(identity):
    if not matches_pinned_recipe(identity):
        raise ValueError('CUDA recipe identity')
    _, package = official_package()
    model = Path(identity['model'])
    for entry in package['files']:
        path = model/entry['path']
        if path.is_symlink() or path.stat().st_size != entry['bytes'] or filehash(path) != entry['sha256']:
            raise ValueError(entry['path'])
    cuda = identity['cuda']
    python = Path(identity['binary'])
    source = Path(cuda['source'])
    if (filehash(WORKER) != cuda['worker_sha256'] or filehash(python) != identity['binary_sha256']
            or source_digest(source) != cuda['source_sha256']
            or environment_digest(python) != cuda['environment_sha256']):
        raise ValueError('CUDA recipe identity')


def local_identity(directory):
    """Bind the verified checkout, weights and isolated environment of a local trial."""
    runtime, package = official_package()
    directory = Path(directory).resolve()
    source = directory/'official-source'
    model = directory/'official-weights'
    python = directory/'python/bin/python'
    try:
        revision = subprocess.check_output(['git','rev-parse','HEAD'], cwd=source, text=True, timeout=10, env=runtime_scratch.environment()).strip()
        changes = subprocess.check_output(['git','status','--porcelain'], cwd=source, timeout=10, env=runtime_scratch.environment())
        if revision != runtime['revision'] or changes or loadjson(directory/'official-weights-verified.json') != package:
            raise ValueError('The local checkout or checkpoint is not the catalog pin.')
        subprocess.run([str(python),'-Im','pip','check'], check=True, capture_output=True,
                       timeout=ENVIRONMENT_CHECK_SECONDS, env=runtime_scratch.environment())
        result = {'adapter': ADAPTER, 'profile': PROFILE, 'runtime_revision': revision,
                  'binary': str(python), 'binary_sha256': filehash(python),
                  'model': str(model), 'model_sha256': key(package),
                  'settings': {'device':'cuda','parallel':1},
                  'cuda': {'source': str(source), 'source_sha256': source_digest(source),
                           'worker_sha256': filehash(WORKER), 'environment_sha256': environment_digest(python),
                           'cache': str(directory)}}
        validate(result)
        return result
    except subprocess.TimeoutExpired as exc:
        raise Error('backend_validation_timeout','Checking the staged CUDA assets timed out.',
                    'Let storage activity settle and repeat CUDA setup.') from exc
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        raise Error('backend_changed','The local CUDA checkout, weights or environment could not be verified.',
                    'Restore the pinned trial assets and repeat the local CUDA qualification.') from exc


def launch(identity, port, scratch, env):
    try:
        validate(identity)
    except subprocess.TimeoutExpired as exc:
        raise Error('backend_validation_timeout','Checking the pinned CUDA environment timed out.',
                    'Let storage activity settle and resume with the same staged assets.') from exc
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        raise Error('backend_changed','The pinned CUDA worker, environment or model has changed.',
                    'Restore the exact job assets, or create a new job.') from exc
    cuda = identity['cuda']
    source = Path(cuda['source'])
    args = [identity['binary'],str(WORKER),'--model',identity['model'],'--warmup',
            str(source/'configs/fast.json'),'--scratch',str(scratch),'--port',str(port),
            '--identity',key(identity),'--device-bytes',str(DEVICE_BYTES)]
    return args, worker_environment(source, Path(cuda['cache']), env)


def verify_health(health, identity):
    if (health.get('adapter') != ADAPTER or health.get('identity') != key(identity)
            or health.get('actual_device') != DEVICE):
        raise Error('device_unverified','Breeze did not confirm the requested CUDA recipe and device.')
    return DEVICE


def verify_take(headers, fields, data, reference_sha256):
    try:
        frames = int(headers.get('x-hamr-generated-frames', ''))
    except ValueError:
        frames = 0
    if (not 0 < frames < MAX_FRAMES or headers.get('x-hamr-pcm-sha256') != digest(data)
            or headers.get('x-hamr-request-sha256') != request_digest(fields, reference_sha256)):
        raise Error('generation_failed','The CUDA worker did not confirm the complete requested take.',
                    'Inspect the owned backend log. Verified takes from previous requests are retained.')
    return frames
