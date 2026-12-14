"""Publication boundaries must reject extra data and broken cast references."""
import hashlib
import json
from pathlib import Path
import tarfile
from io import BytesIO
from zipfile import ZipFile

import pytest

from tools.check_release import ReleaseError, audit


def contents(prefix=''):
    data = b'RIFF synthetic reference fixture'
    return {
        prefix + 'audiobook/cast.json': json.dumps({'characters': [
            {'id': 'example', 'sample_kind': 'reference'},
        ]}).encode(),
        prefix + 'audiobook/cast_assets/example/reference.wav': data,
        prefix + 'audiobook/cast_assets/example/voice.json': json.dumps({
            'transcript': 'A public reference fixture.',
            'reference_sha256': hashlib.sha256(data).hexdigest(),
            'source': 'Synthetic test recording',
        }).encode(),
    }


def wheel(tmp_path, files):
    path = tmp_path / 'hamr-0.2.1-py3-none-any.whl'
    with ZipFile(path, 'w') as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


def test_only_final_reference_and_metadata_pass(tmp_path):
    result = audit(wheel(tmp_path, contents()), '0.2.1')
    assert result['characters'] == 1 and result['character_files'] == 2


def test_cast_timing_code_requires_its_resident_rules(tmp_path):
    files=contents()
    files['audiobook/cadence.py']=b'# Source-owned timing compiler.\n'
    with pytest.raises(ReleaseError,match='cadence registry'):
        audit(wheel(tmp_path,files),'0.2.1')
    files['audiobook/cast_cadence.json']=b'{"schema_version":1}\n'
    assert audit(wheel(tmp_path,files),'0.2.1')['characters']==1


@pytest.mark.parametrize('missing', [
    'cuda-runtime-assets.json', 'cuda-runtime.lock', 'cuda-runtime-source.lock', 'cuda_speech_worker.py',
])
def test_managed_cuda_setup_requires_all_pinned_inputs(tmp_path, missing):
    files=contents()
    files['audiobook/cuda_setup.py']=b'# Managed pinned CUDA setup.\n'
    for name in ('cuda-runtime-assets.json','cuda-runtime.lock','cuda-runtime-source.lock','cuda_speech_worker.py'):
        files['audiobook/'+name]=b'{}\n' if name.endswith('.json') else b'# Public runtime input.\n'
    assert audit(wheel(tmp_path,files),'0.2.1')['characters']==1
    del files['audiobook/'+missing]
    with pytest.raises(ReleaseError,match='CUDA setup inputs'):
        audit(wheel(tmp_path,files),'0.2.1')


def test_voice_level_control_requires_its_resident_policy(tmp_path):
    files=contents()
    files['audiobook/mastering_levels.py']=b'# Voice calibration and delivery controller.\n'
    with pytest.raises(ReleaseError,match='delivery level policy'):
        audit(wheel(tmp_path,files),'0.2.1')
    files['audiobook/mastering_levels.json']=b'{"schema_version":1}\n'
    assert audit(wheel(tmp_path,files),'0.2.1')['characters']==1


@pytest.mark.parametrize('name', [
    '.git/config', 'evidence/book-plan.json', 'jobs/state.sqlite',
    'audiobook/cast_assets/example/sample.wav',
    'audiobook/cuda-private-state.json',
    'docs/art/hamr-storyforge.png',
    'docs/listen/example.mp3',
])
def test_extra_workspace_or_audition_file_rejected(tmp_path, name):
    files = contents()
    files[name] = b'Do not publish this extra file.'
    with pytest.raises(ReleaseError, match='Unexpected release file'):
        audit(wheel(tmp_path, files), '0.2.1')


def test_private_home_path_in_product_text_rejected(tmp_path):
    files = contents()
    files['audiobook/cli.py'] = b'path = ' + b'/'.join([b'', b'home', b'example', b'private'])
    with pytest.raises(ReleaseError, match='Private path'):
        audit(wheel(tmp_path, files), '0.2.1')


def test_reference_checksum_must_match(tmp_path):
    files = contents()
    files['audiobook/cast_assets/example/reference.wav'] += b'changed'
    with pytest.raises(ReleaseError, match='Reference metadata'):
        audit(wheel(tmp_path, files), '0.2.1')


def source(tmp_path, files):
    path = tmp_path / 'hamr-0.2.1.tar.gz'
    with tarfile.open(path, 'w:gz') as archive:
        for name, data in files.items():
            item = tarfile.TarInfo('hamr-0.2.1/' + name)
            item.size = len(data)
            archive.addfile(item, BytesIO(data))
    return path


def introduction_files(prefix='docs/listen/'):
    data = b'synthetic public audio fixture'
    return {
        prefix + 'example.mp3': data,
        prefix + 'manifest.json': json.dumps({'schema_version': 1, 'kind': 'hamr-generated-introductions',
            'recordings': [{'character': 'example', 'file': 'example.mp3', 'text': 'An invitation to read.',
                            'sha256': hashlib.sha256(data).hexdigest(), 'seconds': 5}]}).encode(),
    }


def test_source_archive_uses_same_boundary(tmp_path):
    files = {**contents('src/'), **introduction_files()}
    files['README.md'] = b'Public documentation.'
    files['tests/test_faithful3.py'] = b'# Generic regression test module with a version in its name.\n'
    files['docs/USAGE.md'] = b'Public command guide.'
    files['docs/CASTING_QUALITY.md'] = b'Public casting quality target.'
    files['docs/FULL_CAST_STATUS.md'] = b'Public development status.'
    files['docs/PERFORMANCE_PROMPT_BANKS.md'] = b'Public performance prompt-bank contract.'
    files['docs/art/hamr-storyforge.png'] = b'Public illustration fixture.'
    result = audit(source(tmp_path, files), '0.2.1')
    assert result['character_files'] == 2 and result['public_introductions'] == 1


@pytest.mark.parametrize('fault', ['no_manifest', 'changed_audio', 'unknown_character', 'extra_file', 'incomplete_cast'])
@pytest.mark.parametrize('archive_kind', ['source', 'wheel'])
def test_introductions_require_exact_public_cast_and_hashes(tmp_path, fault, archive_kind):
    prefix = 'docs/listen/' if archive_kind == 'source' else 'audiobook/cast_previews/'
    files = {**contents('src/' if archive_kind == 'source' else ''), **introduction_files(prefix)}
    if fault == 'no_manifest':
        del files[prefix + 'manifest.json']
    elif fault == 'changed_audio':
        files[prefix + 'example.mp3'] += b'changed'
    elif fault == 'extra_file':
        files[prefix + 'extra.mp3'] = b'unapproved extra'
    else:
        manifest = json.loads(files[prefix + 'manifest.json'])
        if fault == 'incomplete_cast': manifest['recordings'] = []
        else: manifest['recordings'][0]['character'] = 'unknown'
        files[prefix + 'manifest.json'] = json.dumps(manifest).encode()
    with pytest.raises(ReleaseError, match='public introductions'):
        audit(source(tmp_path, files) if archive_kind == 'source' else wheel(tmp_path, files), '0.2.1')


def test_wheel_includes_introductions_beside_original_conditioning_assets(tmp_path):
    files = {**contents(), **introduction_files('audiobook/cast_previews/')}
    catalog = json.loads(files['audiobook/cast.json'])
    catalog['characters'][0]['sample_kind'] = 'introduction'
    files['audiobook/cast.json'] = json.dumps(catalog).encode()
    result = audit(wheel(tmp_path, files), '0.2.1')
    assert result['public_introductions'] == 1 and result['character_files'] == 2
    del files['audiobook/cast_previews/manifest.json']
    del files['audiobook/cast_previews/example.mp3']
    with pytest.raises(ReleaseError, match='Missing public introductions'):
        audit(wheel(tmp_path, files), '0.2.1')


@pytest.mark.parametrize('payload',[None,b'{}'])
def test_speaker_comparison_requires_checked_coefficients(tmp_path,payload):
    files=contents()
    files['audiobook/dialogue_conflicts.py']=b'# Speaker comparison.\n'
    if payload is not None:
        files['audiobook/decision_weights.json']=payload
    with pytest.raises(ReleaseError,match='speaker comparison weights'):
        audit(wheel(tmp_path,files),'0.2.1')


def test_studio_assets_are_explicit_and_required(tmp_path):
    from tools.check_release import STUDIO_ASSETS, STUDIO_MEDIA

    root = Path(__file__).resolve().parents[1] / 'src' / 'audiobook' / 'studio'
    files = contents()
    files['audiobook/studio_server.py'] = b''
    files.update({name: b'fixture' for name in STUDIO_ASSETS | STUDIO_MEDIA})
    # Build the fixture from the shipped UI's entry points as well as the
    # audit manifest. A new module must be both permitted and required.
    for name in ('motion.css', 'story-motion.js', 'shore.js', 'publication.js', 'spirits.js',
                 'starlit-village.png', 'starlit-observatory.png', 'starlit-fantasy.png', 'starlit-mystery.png'):
        assert (root / name).is_file()
        files['audiobook/studio/' + name] = b'fixture'
    assert audit(wheel(tmp_path, files), '0.2.1')['characters'] == 1
    files['audiobook/studio/unlisted.js'] = b'fixture'
    with pytest.raises(ReleaseError, match='Unexpected release file'):
        audit(wheel(tmp_path, files), '0.2.1')
    del files['audiobook/studio/unlisted.js'], files['audiobook/studio/motion.css']
    with pytest.raises(ReleaseError, match='Missing Studio assets'):
        audit(wheel(tmp_path, files), '0.2.1')
