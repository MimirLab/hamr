"""Acquire the isolated, pinned official CUDA runtime without activating speech."""
from . import scratch as runtime_scratch
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess

from .core import Error, filehash, key, loadjson, writejson
from . import cuda_speech

ASSETS = Path(__file__).with_name('cuda-runtime-assets.json')
LOCK = ASSETS.with_name('cuda-runtime.lock')
SOURCE_LOCK = ASSETS.with_name('cuda-runtime-source.lock')
ENVIRONMENT_BYTES = 18 * 1024**3
PROBE = """
import sys,json,re,importlib.metadata as metadata
normalize = lambda name: re.sub(r'[-_.]+','-',name).lower()
actual = {normalize(d.metadata['Name']):d.version for d in metadata.distributions()}
assert actual == json.loads(sys.argv[1]), 'Pinned CUDA package inventory changed.'
import torch, torchaudio, transformers, qwen_tts, fastapi, uvicorn, multipart
assert sys.version_info[:3] == (3,12,16)
assert torch.__version__ == '2.9.1+cu128' and torch.version.cuda == '12.8'
assert torchaudio.__version__ == '2.9.1+cu128'
assert transformers.__version__ == '4.57.3'
"""


def owned_directory(path):
    if path.is_symlink() or path.is_junction() or path.exists() and not path.is_dir():
        raise Error('unsafe_path', 'CUDA setup requires owned regular directories.')
    path.mkdir(exist_ok=True)
    return path


def recipe():
    runtime, model = cuda_speech.official_package()
    return {'runtime_revision': runtime['revision'], 'model_sha256': key(model),
            'assets_sha256': filehash(ASSETS), 'lock_sha256': filehash(LOCK),
            'source_lock_sha256': filehash(SOURCE_LOCK)}


def execute(command, log, environment, *, timeout):
    try:
        with log.open('a') as output:
            subprocess.run([str(a) for a in command], check=True, stdin=subprocess.DEVNULL,
                           stdout=output, stderr=subprocess.STDOUT, env=runtime_scratch.environment(environment), timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise Error('cuda_setup_timeout', 'A CUDA installation step exceeded its time budget.',
                    f'Repeat setup to reuse verified assets. Details: {log}') from error
    except (OSError, subprocess.SubprocessError) as error:
        raise Error('cuda_setup_failed', 'The isolated CUDA installation did not complete.',
                    f'Repeat setup after checking the installation log: {log}') from error


def source_checkout(target, runtime, cache, log, environment):
    if not (target/'.git').exists():
        if any(target.iterdir()):
            raise Error('backend_changed', 'The CUDA source staging directory is not a clean checkout.')
        cached = Path(cache)/'official-source' if cache else None
        if cached and (cached/'.git').is_dir():
            revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=cached,
                                               text=True, timeout=30, env=runtime_scratch.environment()).strip()
            changes = subprocess.check_output(['git', 'status', '--porcelain'], cwd=cached, timeout=30, env=runtime_scratch.environment())
            if revision!=runtime['revision'] or changes:
                raise Error('asset_integrity', 'Cached CUDA source differs from its pin.')
            execute(['git', 'clone', '--no-checkout', '--no-hardlinks', cached, target],
                    log, environment, timeout=600)
            execute(['git', '-C', target, 'checkout', '--detach', runtime['revision']],
                    log, environment, timeout=120)
        else:
            execute(['git', 'init', target], log, environment, timeout=30)
    result = subprocess.run(['git', 'rev-parse', '--verify', 'HEAD'], cwd=target,
                            capture_output=True, text=True, timeout=30, env=runtime_scratch.environment())
    if not result.returncode:
        changes = subprocess.check_output(['git', 'status', '--porcelain'], cwd=target, timeout=30, env=runtime_scratch.environment())
        if result.stdout.strip()!=runtime['revision'] or changes:
            raise Error('backend_changed', 'The pinned CUDA source checkout has changed.')
        return
    # A failed fetch can leave an unborn repository. Keep it for the next attempt.
    execute(['git', '-C', target, 'fetch', '--depth=1', runtime['repo'], runtime['revision']],
            log, environment, timeout=600)
    execute(['git', '-C', target, 'checkout', '--detach', runtime['revision']],
            log, environment, timeout=120)


def cached_asset(source, target, item):
    if not source or not source.is_file() or source.is_symlink():
        return False
    if source.stat().st_size!=item['bytes'] or filehash(source)!=item['sha256']:
        raise Error('asset_integrity', f'Cached CUDA asset differs from its pin: {source.name}')
    try:
        os.link(source, target, follow_symlinks=False)
    except OSError:
        # The shared asset downloader still provides bound-partial recovery.
        return False
    return True


def provision(store, progress=None, cache=None):
    """Prepare immutable assets; the caller owns setup locks and speech activation."""
    from .backend import acquire, remaining_bytes

    if platform.system()!='Linux' or platform.machine()!='x86_64':
        raise Error('unsupported_platform', 'The CUDA installer supports Linux x86_64.')
    uv = shutil.which('uv')
    if not uv or not shutil.which('git'):
        raise Error('missing_dependency', 'CUDA setup needs uv and git.',
                    'Install uv and git, then repeat the same setup command.')
    manifest = loadjson(ASSETS)
    pinned = recipe()
    parent = owned_directory(store.root/'assets'/cuda_speech.PROFILE)
    root = owned_directory(parent/key(pinned)[:24])
    source = owned_directory(root/'official-source')
    model = owned_directory(root/'official-weights')
    wheels = owned_directory(root/'wheelhouse')
    for name in ('uv-cache', 'managed-python', 'tmp'):
        owned_directory(root/name)
    runtime, package = cuda_speech.official_package()
    items = [(item, model/item['path'],
              Path(cache)/'official-weights'/item['path'] if cache else None)
             for item in package['files']]
    items += [(item, wheels/item['filename'],
               Path(cache)/'wheelhouse'/item['filename'] if cache else None)
              for item in manifest['files']]
    for _, target, _ in items:
        relative = target.parent.relative_to(root)
        current = root
        for part in relative.parts:
            current = owned_directory(current/part)
    python = root/'python/bin/python'
    ready = root/'cuda-assets-ready.json'
    install_environment = not ready.is_file() or loadjson(ready)!=pinned or not python.is_file()
    needed = sum(remaining_bytes(item['url'], target, item['sha256'], item['bytes'])
                 for item, target, cached in items if not cached or not cached.is_file())
    headroom = ENVIRONMENT_BYTES if install_environment else 1024**3
    if shutil.disk_usage(root).free < needed+headroom:
        raise Error('disk_space', 'Insufficient headroom for the isolated CUDA installation.',
                    'Free space on the Hamr state filesystem; verified assets remain reusable.')
    environment = {**os.environ, 'UV_CACHE_DIR':str(root/'uv-cache'),
                   'UV_PYTHON_INSTALL_DIR':str(root/'managed-python'),
                   'TMPDIR':str(root/'tmp'), 'UV_NO_PROGRESS':'1'}
    log = store.root/'runtime/cuda-setup.log'
    if progress:
        progress.stage('Acquiring the pinned CUDA source checkout')
    source_checkout(source, runtime, cache, log, environment)
    for item, target, cached in items:
        if not target.exists() and cached_asset(cached, target, item):
            if progress:
                progress.stage(f'Reusing pinned {target.name}')
        acquire(item['url'], target, item['sha256'], item['bytes'],
                **({'progress':progress} if progress else {}))
    writejson(root/'official-weights-verified.json', package)
    if install_environment:
        if progress:
            progress.stage('Installing the isolated CUDA Python environment')
        execute([uv, 'venv', '--allow-existing', '--python', manifest['python'], root/'python'],
                log, environment, timeout=600)
        execute([uv, '--no-config', 'pip', 'sync', '--python', python, '--no-index',
                 '--find-links', wheels, '--require-hashes', '--only-binary', ':all:', LOCK],
                log, environment, timeout=1800)
        # Only the pinned pure-Python SoX wrapper lacks a published wheel. Its
        # source hash is checked and its build uses the installed locked tools.
        execute([uv, '--no-config', 'pip', 'install', '--python', python, '--no-index',
                 '--find-links', wheels, '--require-hashes', '--no-deps',
                 '--no-build-isolation', '-r', SOURCE_LOCK], log, environment, timeout=180)
    if progress:
        progress.stage('Checking CUDA package compatibility without loading speech weights')
    expected = {re.sub(r'[-_.]+','-',row['name']).lower():row['version']
                for row in manifest['files']}
    try:
        execute([uv, '--no-config', 'pip', 'check', '--python', python],
                log, environment, timeout=120)
        # A dependency check has no need to allocate on the operator's GPU.
        execute([python, '-I', '-c', PROBE, json.dumps(expected,sort_keys=True)], log,
                {**environment, 'CUDA_VISIBLE_DEVICES':''}, timeout=180)
    except Error:
        ready.unlink(missing_ok=True)
        raise
    writejson(ready, pinned)
    return root
