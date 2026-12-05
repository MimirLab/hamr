"""Cast level faults and expressive controls; tones test DSP, not acting."""
from copy import deepcopy
from pathlib import Path
import json

import numpy as np
import pytest

from audiobook import mastering_cast
from audiobook.core import RATE, atomic, filehash, key, writejson


def scene():
    units, levels = [], []
    for index, (speaker, rms, recipe) in enumerate([
            ('narrator', -22, None), ('ada', -38, None), ('narrator', -21, None),
            ('ben', -29, 'whisper'), ('narrator', -23, None), ('ada', -25, None)]):
        uid = f'u{index}'
        units.append({'id': uid, 'text': 'A complete spoken line.',
                      'cast': {'speaker': speaker, 'kind': 'narration' if speaker == 'narrator' else 'dialogue'}})
        if recipe:
            units[-1]['performance'] = {'recipe': recipe}
        levels.append({'utterance': uid, 'voice_identity': speaker, 'chapter': 'one', 'scene': 0,
            'active_rms_dbfs': rms, 'sample_peak_dbfs': rms + 12, 'active_samples': RATE,
            'samples': RATE * 2, 'protection': 'directed_or_possible_performance' if recipe else None})
    return units, levels


def test_sparse_actor_is_audible_without_equalizing_every_line():
    units, levels = scene()
    before = deepcopy((units, levels))
    edits = mastering_cast.plan(units, levels)
    assert set(edits) == {'u1'}
    assert edits['u1']['gain_db'] == 12
    assert edits['u1']['target_dbfs'] == -25
    assert edits['u1']['residual_db'] == 1
    assert (units, levels) == before
    # The second Ada line is not required: sparse roles still get a baseline.
    assert mastering_cast.plan(units[:-1], levels[:-1])['u1']['gain_db'] == 12


@pytest.mark.parametrize('recipe', mastering_cast.QUIET_DELIVERIES)
@pytest.mark.parametrize('full_cast', [True, False])
def test_quiet_delivery_above_normal_speech_is_only_attenuated(recipe, full_cast):
    units, levels = scene()
    units[3]['performance']['recipe'] = recipe
    if not full_cast:
        for unit, level in zip(units, levels):
            unit.pop('cast')
            level.pop('voice_identity')
    levels[3].update(active_rms_dbfs=-18, sample_peak_dbfs=-6)
    edits = mastering_cast.plan(units, levels)
    assert edits['u3']['gain_db'] == (-7 if full_cast else -8)
    assert edits['u3']['level_reason'] == 'quiet_delivery_ceiling'
    levels[3].update(active_rms_dbfs=-40, sample_peak_dbfs=-28)
    assert 'u3' not in mastering_cast.plan(units, levels)


@pytest.mark.parametrize('recipe', ['forceful', 'tearful', 'sigh', 'laugh', 'amused'])
def test_other_acting_is_not_an_ordinary_level_fault(recipe):
    units, levels = scene()
    units[1]['performance'] = {'recipe': recipe}
    levels[1]['protection'] = 'directed_or_possible_performance'
    levels[3].update(active_rms_dbfs=-40, sample_peak_dbfs=-28)
    assert not mastering_cast.plan(units, levels)


@pytest.mark.parametrize('protection', ['too_little_active_speech', 'source_structure',
                                       'directed_or_possible_performance'])
def test_short_interjections_silence_structure_and_possible_acting_are_not_boosted(protection):
    units, levels = scene()
    levels[1]['protection'] = protection
    assert not mastering_cast.plan(units, levels)
    levels[1].update(active_rms_dbfs=None, sample_peak_dbfs=None, active_samples=0)
    assert not mastering_cast.plan(units, levels)


def test_levels_do_not_cross_chapter_or_scene_and_require_speech_anchors():
    units, levels = scene()
    levels[1]['scene'] = 1
    assert not mastering_cast.plan(units, levels)
    levels[1]['scene'] = 0
    levels[1]['chapter'] = 'two'
    assert not mastering_cast.plan(units, levels)
    for level in levels:
        level['active_samples'] = 100
    assert not mastering_cast.plan(units, levels)


def test_steady_but_quiet_actor_is_balanced_and_peak_headroom_limits_boost():
    units, levels = scene()
    levels[1].update(active_rms_dbfs=-32, sample_peak_dbfs=-20)
    levels[-1].update(active_rms_dbfs=-31, sample_peak_dbfs=-19)
    edits = mastering_cast.plan(units, levels)
    assert edits['u1']['gain_db'] == 7 and edits['u5']['gain_db'] == 6
    levels[1]['sample_peak_dbfs'] = -4
    assert mastering_cast.plan(units, levels)['u1']['gain_db'] == 1
    levels[1]['sample_peak_dbfs'] = -2
    assert 'u1' not in mastering_cast.plan(units, levels)
    levels[1].update(active_rms_dbfs=-10, sample_peak_dbfs=-1)
    assert mastering_cast.plan(units, levels)['u1']['gain_db'] == -9


def test_no_narration_baseline_gives_actors_equal_weight():
    units, levels = scene()
    for unit in units:
        if unit['cast']['speaker'] == 'narrator':
            unit['cast']['speaker'] = 'guide'
    # A single faulty line cannot outweigh the other actor's ordinary register.
    levels[1].update(active_rms_dbfs=-25, sample_peak_dbfs=-13)
    assert not mastering_cast.plan(units, levels)


@pytest.mark.parametrize('saved_contract',[1,2,3])
def test_default_natural_export_and_remaster_keep_raw_audio_and_exact_timing(tmp_path,monkeypatch,capsys,saved_contract):
    from audiobook import mastering_levels
    from audiobook.backend import validate_pcm
    from audiobook.core import Error, Store
    from audiobook.intake import inspect_source
    from audiobook.jobs import bind_speech, clip_key, create, render, repair
    from audiobook.full_cast import effective_voice, voice_identity
    from audiobook.planner import plan

    source = tmp_path / 'cast.txt'
    source.write_text('The friends stopped.\n\n“Can you hear that?” Ada asked.\n\n'
                      'The gate swung open.\n\n“Keep close,” Ben whispered.\n\n'
                      'The footsteps faded.\n\n“Yes,” Ada said.\n\n“Now we can cross,” Ada said.')
    store = Store(tmp_path / 'state')
    (tmp_path / 'books').mkdir()
    voices={'Ada':'cast:peggy-hill','Ben':'cast:hal-9000'}
    roles={role['id']:voices[role['label']]
           for role in plan(inspect_source(source),{'full_cast':{}})['full_cast']['roles']
           if role['label'] in voices}
    job = store.get(create(store, source, voice='cast:james-burke', output=tmp_path / 'books',
                           policy={'full_cast': {'roles':roles}})['job'])
    assert job['mastering'] == 'natural'
    job['mastering_contract'] = saved_contract  # Older unfinished natural jobs get the same output policy on resume.
    job['backend'] = {'test': 'mastering signal control'}
    job['audio_gate'] = False
    bind_speech(store, job)
    store.save(job)
    raw = {}
    for unit in job['plan']['utterances']:
        amplitude = 800 if 'Can you hear' in unit['text'] else 8000
        if unit.get('performance_candidate'):
            amplitude = 3000
        samples=RATE
        if unit['text']=='“Yes,”':
            amplitude=2000
            samples=RATE//5
        pcm = (amplitude * np.sin(np.arange(samples) * 2 * np.pi * 311 / RATE)).astype('<i2').tobytes()
        _, receipt = validate_pcm(pcm)
        k = clip_key(unit, job)
        path = store.root / 'clips' / k / 'audio.pcm'
        atomic(path, pcm)
        writejson(path.with_name('receipt.json'), {**receipt, 'key': k,
                  'voice_sha256': key(voice_identity(effective_voice(job, unit)))})
        raw[path] = filehash(path)
    if saved_contract==3:
        accepted_levels = mastering_levels.verify_decoded
        calls = []

        def reject_first_bitrate(*args):
            checked = accepted_levels(*args)
            calls.append(checked)
            if len(calls)==1:
                raise Error('mastering_level_drift','The first AAC export changed the measured level.')
            return checked

        monkeypatch.setattr(mastering_levels,'verify_decoded',reject_first_bitrate)
    first = Path(render(store, job['id'], allow_synthesis=False)['output'])
    report = json.loads((first / 'report.json').read_text())
    if saved_contract==3:
        assert len(calls)==2
        assert report['mastering']['aac_bitrate_kbps']==96
        assert report['mastering']['rejected_aac_attempts']==[{
            'bitrate_kbps':64,'code':'mastering_level_drift',
            'message':'The first AAC export changed the measured level.'}]
    edits = report['mastering']['take_levels']['continuity']['edits']
    quiet = next(u['id'] for u in job['plan']['utterances'] if 'Can you hear' in u['text'])
    assert edits[quiet]['gain_db'] == 18
    short=next(u['id'] for u in job['plan']['utterances'] if u['text']=='“Yes,”')
    assert 10<edits[short]['gain_db']<12
    assert edits[short]['speech_measurement']=='short_padded_energy_estimate'
    assert report['mastering']['decoded']['true_peak_dbtp'] <= -2
    assert report['mastering']['gain_reference']=='ordinary_speech'
    checked = report['mastering']['decoded_speech_levels']['regions']
    assert len(checked)==len(job['plan']['utterances'])
    assert all(r['deviation_lu'] is None or abs(r['deviation_lu'])<=1 for r in checked)
    assert all(filehash(path) == sha for path, sha in raw.items())
    from audiobook import cli, jobs
    def unnecessary_engine(*args,**kwargs):
        pytest.fail('A book preview must reuse the published job recording.')
    monkeypatch.setattr(jobs,'Engine',unnecessary_engine)
    assert cli.main(['--home',str(store.root),'preview',job['id'],'--utterance',quiet,'--json'])==0
    preview=json.loads(capsys.readouterr().out)
    assert preview['cached_recording']
    unit = next(u for u in job['plan']['utterances'] if u['id']==quiet)
    binding = preview['source_binding']
    assert binding['speaker']==unit['cast']['speaker']
    assert binding['reading_parts']==unit['cast']['reading_parts']
    assert binding['voice_sha256']==key(voice_identity(effective_voice(job,unit)))
    assert preview['mastering']['level_control']['calibration_origin']=='published_book'
    first_hash = filehash(first / 'book.m4b')
    repair(store, job['id'], mastering_mode='natural')
    second = Path(render(store, job['id'], allow_synthesis=False)['output'])
    assert first != second and filehash(first / 'book.m4b') == first_hash
    assert (first / 'companion.json').read_bytes() == (second / 'companion.json').read_bytes()
    assert all(filehash(path) == sha for path, sha in raw.items())
    repair(store, job['id'], mastering_mode='off')
    bypass = Path(render(store, job['id'], allow_synthesis=False)['output'])
    assert json.loads((bypass / 'report.json').read_text())['mastering'] == {'mode': 'off'}
