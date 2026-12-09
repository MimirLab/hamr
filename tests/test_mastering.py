import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pytest

from audiobook import mastering
from audiobook.core import Error, RATE, filehash
from audiobook.jobs import final_path, render, repair
from audiobook.media import packet_hash
from test_media import prepared


def cli(store, *args, env=None):
    return subprocess.run([sys.executable, '-m', 'hamr', '--home', str(store.root), *args, '--json'],
                          capture_output=True, text=True, env=env)


def test_legacy_book_remasters_and_recovers_without_touching_approved_takes(tmp_path, monkeypatch):
    source = tmp_path / 'book.md'
    source.write_text('# One\n\nThe room remains quiet.\n\n# Two\n\nThe second line still follows.')
    store, job = prepared(tmp_path, source)
    jid = job['id']
    assert job.pop('mastering') == 'natural'
    store.save(job)
    assert json.loads(cli(store, 'status', jid).stdout)['mastering'] == 'off'

    original = Path(render(store, jid, allow_synthesis=False)['output'])
    audio_hash = filehash(original / 'book.m4b')
    inputs = {path: filehash(path) for path in (store.root/'clips').glob('*/audio.pcm')}
    assert json.loads((original / 'report.json').read_text())['mastering'] == {'mode': 'off'}
    previous_plan = store.get(jid)['plan']
    changed = cli(store, 'repair', jid, '--mastering', 'natural')
    assert changed.returncode == 0, changed.stderr
    revised = store.get(jid)
    assert revised['plan'] == previous_plan
    assert 'metadata_repackage' not in revised

    crash = cli(store, 'resume', jid, '--no-synthesis',
                env={**os.environ, 'AUDIOBOOK_FAULT': 'after_mastering_analysis'})
    assert crash.returncode == 86
    assert not final_path(revised).exists()
    assert json.loads(cli(store, 'status', jid).stdout)['status'] == 'paused'
    cache_path = store.path(revised) / 'mastering-analysis.json'
    cache_hash = filehash(cache_path)

    finished = cli(store, 'resume', jid, '--no-synthesis')
    assert finished.returncode == 0, finished.stderr
    result = json.loads(finished.stdout)
    final = Path(result['output'])
    receipt = json.loads((final / 'report.json').read_text())['mastering']
    assert result['metrics']['clips_rendered'] == 0
    assert receipt['mode'] == 'natural' and receipt['analysis_cache_reused']
    assert receipt['decoded']['true_peak_dbtp'] <= mastering.BOOK['export_ceiling_dbtp']
    assert receipt['decoded_meter'] in (mastering.OVERSAMPLED_DECODE_METER,mastering.METER)
    canonical_peak = mastering.meter(final/'book.m4b')['true_peak_dbtp']
    assert receipt['decoded']['true_peak_dbtp'] == pytest.approx(canonical_peak,abs=.015)
    assert receipt['applied_gain_db'] != 0
    assert filehash(cache_path) == cache_hash
    assert filehash(original / 'book.m4b') == audio_hash
    assert all(filehash(path) == sha for path, sha in inputs.items())
    for filename in ('companion.json', 'companion.vtt'):
        assert (original/filename).read_bytes() == (final/filename).read_bytes()

    repair(store, jid, metadata={'title': 'Revised title'})

    def unexpected_analysis(*args, **kwargs):
        pytest.fail('Metadata-only repair must stream-copy the mastered audio')

    monkeypatch.setattr(mastering, 'analyze', unexpected_analysis)
    remux = Path(render(store, jid, allow_synthesis=False)['output'])
    assert packet_hash(remux / 'book.m4b') == packet_hash(final / 'book.m4b')
    assert json.loads((remux / 'report.json').read_text())['mastering'] == {**receipt, 'audio_stream_copy': True}


def test_take_diagnostics_only_compare_comparable_speech_and_reuse_unaffected_pcm(tmp_path, monkeypatch):
    blocks = []
    units = []
    takes = []
    receipts = []
    for i, amplitude in enumerate((6000, 6000, 13000, 6000, 1200, 21000, 3200, 0, 27000)):
        block = str(i)
        blocks.append({'id': block, 'role': 'body', 'locator': {'line': i + 1}})
        unit = {'id': f'u{i}', 'chapter': 'One', 'sources': [block]}
        if i in (4, 5, 6):
            unit['performance_candidate'] = {'recipe': {4: 'whisper', 5: 'forceful', 6: 'sigh'}[i]}
        units.append(unit)
        pcm = (np.sin(np.arange(RATE) * 2 * np.pi * 311 / RATE) * amplitude).astype('<i2')
        path = tmp_path / (block + '.pcm')
        path.write_bytes(pcm.tobytes())
        takes.append((path, 400))
        receipts.append({'sha256': filehash(path), 'samples': RATE})
    blocks.insert(-1, {'id': 'break', 'role': 'scene_break', 'locator': {'line': 9}})
    job = {'document': {'blocks': blocks}, 'plan': {'utterances': units, 'decisions': []}}
    cache = tmp_path / 'analysis.json'

    reading, levels, reused = mastering.analyze(cache, job, takes, receipts)
    assert not reused
    assert reading['true_peak_dbtp'] is not None
    assert levels['findings'] == [{'utterance': 'u2', 'offset_db': pytest.approx(6.72, abs=.02),
                                   'nearby_median_dbfs': pytest.approx(-17.76, abs=.02),
                                   'source_locations': [{'line': 3}]}]
    assert [r['protection'] for r in levels['takes'][4:8]] == ['directed_or_possible_performance'] * 3 + ['too_little_active_speech']

    checked = []
    original = mastering._take_reading

    def count(path):
        checked.append(path.name)
        return original(path)

    monkeypatch.setattr(mastering, '_take_reading', count)
    assert mastering.analyze(cache, job, takes, receipts)[2]
    assert checked == []
    path, _ = takes[2]
    path.write_bytes(takes[0][0].read_bytes()[::-1])
    receipts[2]['sha256'] = filehash(path)
    assert not mastering.analyze(cache, job, takes, receipts)[2]
    assert checked == ['2.pcm']
    takes[2] = (path, 800)
    assert not mastering.analyze(cache, job, takes, receipts)[2]
    assert checked == ['2.pcm']


@pytest.mark.parametrize('interrupt', ['scopes', 'levels', 'before_shared', 'shared', 'programme'])
def test_mastering_checkpoints_preserve_previous_and_completed_stage_observations(tmp_path, monkeypatch, interrupt):
    from audiobook import mastering_continuity, mastering_levels, mastering_scopes, mastering_shared, mastering_tails
    from audiobook.core import loadjson, writejson

    pcm = tmp_path/'take.pcm'
    pcm.write_bytes((np.sin(np.arange(RATE)*2*np.pi*311/RATE)*6000).astype('<i2').tobytes())
    unit = {'id':'narration', 'chapter':'One', 'text':'Calm words.', 'sources':['body'],'pause_samples':0}
    job = {'mastering':'natural', 'voice':{'name':'Narrator','reference_sha256':filehash(pcm),'transcript':'Test reading.'},
           'plan':{'utterances':[unit], 'decisions':[], 'full_cast':{}},
           'document':{'blocks':[{'id':'body','role':'body','locator':{'line':1}}]}}
    receipt = {'sha256':filehash(pcm),'samples':RATE}
    path = tmp_path/'analysis.json'
    previous = {
        'delivery_scopes':{'old-scope':{'a':1}},
        'speech_loudness':{'old-voice-level':{'integrated_lufs':-17,'true_peak_dbtp':-5}},
        'reference_loudness':{'old-reference':{'integrated_lufs':-18,'true_peak_dbtp':-5}},
        'shared_reply_checks':{'old-reply':{'verified_candidates':[500]}},
        'program_key':'previous-programme',
        'program':{'integrated_lufs':-20,'true_peak_dbtp':-4},
    }
    writejson(path,previous)
    monkeypatch.setattr(mastering_tails,'prepare',lambda *args,**kwargs: ({},{}))
    monkeypatch.setattr(mastering_continuity,'plan',lambda *args,**kwargs: {})
    scope_measurements = {**previous['delivery_scopes'],'new-scope':{'a':2}}
    partial_levels = {
        'speech_loudness':{**previous['speech_loudness'],'new-voice-level':{'integrated_lufs':-19,'true_peak_dbtp':-7}},
        'reference_loudness':previous['reference_loudness'],
    }
    complete_levels = {**partial_levels,'reference_loudness':{
        **previous['reference_loudness'],'new-reference':{'integrated_lufs':-21,'true_peak_dbtp':-8}}}

    def scopes(store,job,takes,receipts,cache,*,checkpoint):
        assert cache==previous['delivery_scopes']
        checkpoint(scope_measurements)
        if interrupt=='scopes':
            raise KeyboardInterrupt
        return receipts,scope_measurements

    def levels(job,takes,receipts,levels,edits,cache,*,checkpoint):
        assert cache['speech_loudness']==previous['speech_loudness']
        checkpoint(partial_levels)
        if interrupt=='levels':
            raise KeyboardInterrupt
        return {},{},complete_levels

    def shared(store,job,takes,receipts,edits,edges,cache,*,checkpoint=None,**kwargs):
        assert cache==previous['shared_reply_checks']
        if interrupt=='before_shared':
            raise KeyboardInterrupt
        new = {'new-reply':{'verified_candidates':[180]}}
        checkpoint(new)
        if interrupt=='shared':
            raise KeyboardInterrupt
        return {},{},{**cache,**new}

    def programme(*args,**kwargs):
        assert interrupt=='programme'
        raise KeyboardInterrupt

    monkeypatch.setattr(mastering_scopes,'prepare',scopes)
    monkeypatch.setattr(mastering_levels,'plan',levels)
    monkeypatch.setattr(mastering_shared,'prepare',shared)
    monkeypatch.setattr(mastering,'meter',programme)
    with pytest.raises(KeyboardInterrupt):
        mastering.analyze(path,job,[(pcm,0)],[receipt],store=object())
    resumed = loadjson(path)
    assert resumed['delivery_scopes']==scope_measurements
    for field in ('speech_loudness','reference_loudness','shared_reply_checks'):
        assert all(resumed[field][name]==reading for name,reading in previous[field].items())
    assert resumed['program_key']==previous['program_key'] and resumed['program']==previous['program']
    if interrupt!='scopes':
        assert resumed['speech_loudness']==partial_levels['speech_loudness']
    if interrupt not in ('scopes','levels'):
        assert resumed['reference_loudness']==complete_levels['reference_loudness']
    if interrupt in ('shared','programme'):
        assert resumed['shared_reply_checks']['new-reply']=={'verified_candidates':[180]}


def test_shared_reply_metering_resumes_at_the_first_unchecked_group(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from audiobook import cast_mix, mastering_shared, qa_cache

    units = [{'id':str(i),'chapter':'One','text':'Agreed.',
              cast_mix.GROUP:f'reply-{i//2}','cast':{'shared_dialogue':True}} for i in range(4)]
    job = {'plan':{'utterances':units},'document':{'blocks':[]}}
    receipts = [{'sha256':str(i)*64,'samples':RATE} for i in range(4)]
    edges = {receipt['sha256']:{'leading':0,'trailing':0} for receipt in receipts}
    takes = [(tmp_path/f'{i}.pcm',0) for i in range(4)]
    edits = {unit['id']:{} for unit in units}
    store = SimpleNamespace(path=lambda _:tmp_path)
    monkeypatch.setattr(cast_mix,'shared_reply_spread',lambda *args:RATE*70//1000)
    monkeypatch.setattr(mastering_shared,'write_mix',lambda path,*args:path.write_bytes(bytes(16)))
    monkeypatch.setattr(qa_cache,'independent_pair',lambda store:('python',(1,2),('first','second')))
    monkeypatch.setattr(qa_cache,'BATCH_SIZE',8)
    calls = []
    saved = {}

    def recognize(python,model,requests):
        calls.append(model)
        if len(calls)==3 and not resumed:
            raise KeyboardInterrupt
        return [{'text':'Agreed.'} for request in requests]

    resumed = False
    monkeypatch.setattr(qa_cache,'recognize',recognize)
    with pytest.raises(KeyboardInterrupt):
        mastering_shared.prepare(store,job,takes,receipts,edits,edges,{},checkpoint=saved.update)
    assert len(saved)==1 and calls==[1,2,1]
    resumed = True
    calls.clear()
    _,choices,used = mastering_shared.prepare(store,job,takes,receipts,edits,edges,saved)
    assert calls==[1,2]
    assert set(choices)=={'reply-0','reply-1'} and len(used)==2


def test_full_cast_mastering_measures_each_uncached_recording_with_one_open(tmp_path, monkeypatch):
    from audiobook import mastering_continuity as continuity

    samples = 3 * RATE
    pcm = np.zeros(samples,dtype='<i2')
    pcm[RATE//2:2*RATE] = 3000
    pcm[-1] = 1500
    path = tmp_path/'take.pcm'
    path.write_bytes(pcm.tobytes())
    sha = filehash(path)
    takes = [(path,400),(path,600)]
    receipts = [{'sha256':sha,'samples':samples}]*2
    expected = {
        'take_meter':mastering.TAKE_METER,'takes':{sha:mastering._take_reading(path)},
        'edge_meter':continuity.EDGE_METER,'edges':{sha:continuity.observe_edges(path,samples)},
        'cast_edge_meter':continuity.CAST_EDGE_METER,'cast_edges':{sha:continuity.observe_cast_edges(path,samples)},
    }
    opened = []
    original = Path.open

    def track(file, *args, **kwargs):
        if file==path:
            opened.append(file)
        return original(file,*args,**kwargs)

    monkeypatch.setattr(Path,'open',track)
    measure = {'measure_edges':True,'measure_cast_edges':True}
    assert mastering._observe_takes(takes,receipts,{},**measure)==expected
    assert opened==[path]
    assert mastering._observe_takes(takes,receipts,expected,**measure)==expected
    assert opened==[path]
    missing_short_edges = {**expected,'edges':{}}
    assert mastering._observe_takes(takes,receipts,missing_short_edges,**measure)==expected
    assert opened==[path,path]
    missing_cast_edges = {**expected,'cast_edge_meter':'older'}
    assert mastering._observe_takes(takes,receipts,missing_cast_edges,**measure)==expected
    assert opened==[path,path,path]


def test_long_programme_meter_reuses_exact_cache_and_replays_fallback(tmp_path,monkeypatch):
    pcm = (np.sin(np.arange(2*RATE)*2*np.pi*311/RATE)*6000).astype('<i2').tobytes()
    path = tmp_path/'source.pcm'
    path.write_bytes(pcm)
    job = {'document':{'blocks':[{'id':'source','role':'body','locator':{}}]},
           'plan':{'utterances':[{'id':'u0','chapter':'One','sources':['source']}],'decisions':[]}}
    receipts = [{'sha256':filehash(path),'samples':2*RATE}]
    takes = [(path,200)]
    reference = mastering.meter(chunks=[pcm,bytes(400)])
    old_cache = tmp_path/'native-cache.json'
    mastering.analyze(old_cache,job,takes,receipts)

    monkeypatch.setattr(mastering,'PROGRAMME_SCAN_MIN_SAMPLES',1)
    cache = tmp_path/'fast-cache.json'
    measured,levels,reused = mastering.analyze(cache,job,takes,receipts)
    assert not reused and levels['programme_meter']==mastering.OVERSAMPLED_DECODE_METER
    assert measured['true_peak_dbtp']==pytest.approx(reference['true_peak_dbtp'],abs=.015)
    assert measured['integrated_lufs']==pytest.approx(reference['integrated_lufs'],abs=.15)
    assert mastering.analyze(cache,job,takes,receipts)[2]
    assert mastering.analyze(old_cache,job,takes,receipts)[1]['programme_meter']==mastering.METER

    seen = []
    def failed_scan(*, chunks, pcm_input):
        seen.append(b''.join(chunks))
        raise Error('mastering_measure_failed','The scan could not finish.')
    def native(*, chunks, pcm_input):
        seen.append(b''.join(chunks))
        return reference
    monkeypatch.setattr(mastering,'_oversampled_meter',failed_scan)
    monkeypatch.setattr(mastering,'meter',native)
    fallback = tmp_path/'fallback-cache.json'
    measured,levels,reused = mastering.analyze(fallback,job,takes,receipts)
    assert not reused and measured==reference and levels['programme_meter']==mastering.METER
    assert seen==[pcm+bytes(400)]*2
    assert mastering.analyze(fallback,job,takes,receipts)[2] and len(seen)==2


def test_peak_retry_uses_same_source_with_extra_headroom(monkeypatch):
    measurements = iter(({'integrated_lufs': -18.8, 'true_peak_dbtp': -1.35},
                         {'integrated_lufs': -19.5, 'true_peak_dbtp': -2.17}))
    monkeypatch.setattr(mastering, 'meter', lambda path: next(measurements))
    gains = []
    receipt = mastering.encode_checked('book.m4b', {'integrated_lufs': -20, 'true_peak_dbtp': -3.5},
                                       mastering.BOOK, gains.append)
    assert gains == [1, .25]
    assert receipt['decoded']['true_peak_dbtp'] == -2.17
    assert receipt['peak_limited']
    assert mastering.initial_gain({'integrated_lufs': None, 'true_peak_dbtp': -10}, mastering.BOOK) == 0


@pytest.mark.parametrize('scan_peak,expected_meter', [
    ('-2.405', mastering.OVERSAMPLED_DECODE_METER),
    ('-2.045', mastering.METER),
    ('-1.989', mastering.METER),
    ('-inf', mastering.METER),
])
def test_fast_decoded_meter_confirms_peaks_near_or_above_the_ceiling(monkeypatch,scan_peak,expected_meter):
    monkeypatch.setattr(mastering,'run_audio',lambda *args,**kwargs:
                        f'Peak level dB: {scan_peak}\nIntegrated loudness:\n    I: -20.2 LUFS\n')
    measured = []
    def native(path):
        measured.append(path)
        return {'integrated_lufs':-20.21,'true_peak_dbtp':-2.03}
    monkeypatch.setattr(mastering,'meter',native)
    gains = []
    output = mastering.encode_checked('draft.m4b',{'integrated_lufs':-20,'true_peak_dbtp':-4},
                                      mastering.BOOK,gains.append,fast_decoded_meter=True)
    assert gains==[1]
    assert output['decoded_meter']==expected_meter
    assert measured==(['draft.m4b'] if expected_meter==mastering.METER else [])
    assert output['decoded']['true_peak_dbtp']==(-2.03 if measured else -2.405)


def test_failed_master_stops_and_prints_working_recovery_choices(tmp_path, monkeypatch):
    source = tmp_path / 'book.md'
    source.write_text('Keep the original words.')
    store, job = prepared(tmp_path, source)

    def failed(*args, **kwargs):
        raise Error('mastering_peak', 'The decoded export exceeded the peak ceiling.')

    monkeypatch.setattr(mastering, 'encode_checked', failed)
    with pytest.raises(Error) as status:
        render(store, job['id'], allow_synthesis=False)
    assert status.value.code == 'mastering_peak'
    assert f"resume {job['id']} --no-synthesis" in status.value.action
    assert f"repair {job['id']} --mastering off" in status.value.action
    assert not final_path(job).exists()
    assert store.get(job['id'])['status'] == 'failed'
    assert cli(store, 'repair', job['id'], '--mastering', 'off').returncode == 0
    finished = cli(store, 'resume', job['id'], '--no-synthesis')
    assert json.loads(finished.stdout)['metrics']['clips_rendered'] == 0


def test_continuity_edits_are_local_and_companion_tracks_real_pause_samples(tmp_path):
    from audiobook.backend import validate_pcm
    from audiobook.core import atomic, writejson
    from audiobook.jobs import clip_key, timeline

    source = tmp_path / 'book.md'
    source.write_text('# First\n\n' + '\n\n'.join(f'The narrator reads passage number {i} aloud.' for i in range(1, 7))
                      + '\n\n# Second\n\nThe next chapter begins here.')
    store, job = prepared(tmp_path, source)
    units = job['plan']['utterances']
    quiet = np.zeros(RATE // 15, dtype='<i2')
    tone = (8000 * np.sin(np.arange(RATE) * 2 * np.pi * 220 / RATE)).astype('<i2')
    receipts = []
    raw_hashes = {}
    for index, unit in enumerate(units):
        speech = tone if index != 3 else (tone // 4).astype('<i2')
        pcm = np.concatenate((quiet, speech, quiet)).astype('<i2')
        if index == 2:
            pcm[-1] = 2000
        payload = pcm.tobytes()
        _, receipt = validate_pcm(payload)
        k = clip_key(unit, job)
        folder = store.root/'clips'/k
        atomic(folder/'audio.pcm', payload)
        writejson(folder/'receipt.json', {**receipt, 'key': k})
        receipts.append(receipt)
        raw_hashes[folder/'audio.pcm'] = receipt['sha256']

    original_rows, original_chapters, original_samples = timeline(units, receipts)
    output = Path(render(store, job['id'], allow_synthesis=False)['output'])
    report = json.loads((output/'report.json').read_text())
    companion = json.loads((output/'companion.json').read_text())
    edits = report['mastering']['take_levels']['continuity']['edits']
    assert edits[units[2]['id']]['fade_out_samples'] == 8
    assert edits[units[3]['id']]['gain_db'] == pytest.approx(10.5,abs=.2)
    assert len([e for e in edits.values() if abs(e.get('gain_db',0))>=.25]) == 1
    assert edits[units[0]['id']]['gain_db'] == 0
    assert edits[units[-2]['id']]['gain_db'] == 0
    saved_pause = sum(e.get('planned_pause_samples', 0) - e.get('pause_samples', 0) for e in edits.values())
    assert saved_pause > 0 and companion['samples'] == original_samples - saved_pause
    assert companion['chapters'][1]['start_sample'] == original_chapters[1]['start_sample'] - saved_pause
    assert all(row['end_sample'] - row['start_sample'] == r['samples']
               for row, r in zip(companion['segments'], receipts, strict=True))
    adjusted = next(row for row in companion['segments'] if row.get('planned_pause_samples'))
    assert adjusted['pause_samples'] < adjusted['planned_pause_samples']
    assert all(filehash(path) == digest for path, digest in raw_hashes.items())

    repair(store, job['id'], metadata={'title': 'Replacement title'})
    copy = Path(render(store, job['id'], allow_synthesis=False)['output'])
    for filename in ('companion.vtt', 'companion.json'):
        assert (copy/filename).read_bytes() == (output/filename).read_bytes()
    assert packet_hash(copy/'book.m4b') == packet_hash(output/'book.m4b')


def test_isolated_step_detector_does_not_treat_a_quiet_initial_consonant_or_plosive_as_a_click(tmp_path):
    from audiobook import mastering_continuity as continuity

    leading = np.zeros(RATE, dtype='<i2')
    leading[0] = 4000
    leading[29:429] = np.resize([185, -185], 400)
    leading[-1] = -5500
    path = tmp_path / 'take.pcm'
    path.write_bytes(leading.tobytes())
    edges = continuity.observe_edges(path, len(leading))
    assert edges['leading_step'] == 0
    assert edges['trailing_step'] == 8
    units = [{'id': 'a'}]
    audio = np.frombuffer(b''.join(continuity.render([(path, 0)], units, {'a': {'fade_out_samples': 8}})), dtype='<f4')
    assert np.array_equal(audio[:-8], leading[:-8] / 32768)
    assert len(audio) == len(leading) and audio[-1] == 0


def test_default_mastering_restores_local_burst_across_stream_blocks(tmp_path):
    from audiobook import mastering_bursts, mastering_continuity
    from audiobook.backend import validate_pcm
    from audiobook.core import atomic, writejson
    from audiobook.jobs import clip_key
    from audiobook.media import verify_audio_decode

    source = tmp_path / 'sentence.txt'
    source.write_text('Come closer. There is something you ought to hear.')
    store, job = prepared(tmp_path, source)
    unit, = job['plan']['utterances']
    clip = clip_key(unit, job)
    path = store.root / 'clips' / clip / 'audio.pcm'
    t = np.arange(2 * RATE) / RATE
    speech = 3200 * np.sin(2 * np.pi * 380 * t)
    injected = slice(RATE - 250, RATE + 270)
    speech[injected] += 12900 * np.sin(2 * np.pi * 10100 * t[injected])
    original = speech.astype('<i2')
    raw, receipt = validate_pcm(original.tobytes(), unit['text'])
    atomic(path, raw)
    writejson(path.with_name('receipt.json'), {**receipt, 'key': clip})

    exported = cli(store, 'resume', job['id'], '--no-synthesis')
    assert exported.returncode == 0, exported.stdout + exported.stderr
    result = json.loads(exported.stdout)
    assert result['mastering'] == 'natural' and result['metrics']['clips_rendered'] == 0
    out = Path(result['output'])
    report = json.loads((out / 'report.json').read_text())
    companion = json.loads((out / 'companion.json').read_text())
    edits = report['mastering']['take_levels']['continuity']['edits']
    edit = {'burst_restoration': edits[unit['id']]['burst_restoration']}
    restoration = edit['burst_restoration']
    assert restoration['source_pcm_sha256'] == filehash(path) == receipt['sha256']
    cached = json.loads((store.path(job) / 'mastering-analysis.json').read_text())['burst_scans']
    assert cached['recipe'] == mastering_bursts.RECIPE
    assert cached['takes'][receipt['sha256']] == {
        'samples': len(original), 'regions': restoration['regions']}
    (first, last), = restoration['regions']
    assert first < RATE < last
    finished = np.frombuffer(b''.join(mastering_continuity.render_take(path, edit)), '<f4')
    assert np.array_equal(finished[:first], original[:first] / 32768)
    assert np.array_equal(finished[last:], original[last:] / 32768)
    assert np.max(np.abs(finished[injected])) < np.max(np.abs(original[injected])) / 65536
    center = slice(RATE - 120, RATE + 120)
    assert np.sqrt(np.mean((finished[center] - original[center] / 32768) ** 2)) > .20
    assert companion['segments'][0]['end_sample'] == len(original) == len(finished)
    decoded = verify_audio_decode(out/'book.m4b',companion['samples'])
    assert decoded['track_samples']==companion['samples']
    assert decoded['samples'] in {decoded['track_samples'],(decoded['track_samples']+1023)//1024*1024}
    authored = {**unit, 'performance': {'event': {'kind': 'laugh'}}}
    assert mastering_bursts.plan([authored], [(path, 0)], [receipt]) == {}


def test_burst_scan_cache_reuses_positive_and_empty_scans(monkeypatch):
    from audiobook import mastering_bursts

    calls = []
    regions = [[RATE // 4, RATE // 2]]

    def observe(path, samples):
        calls.append(path)
        return regions if path == 'burst' else []

    monkeypatch.setattr(mastering_bursts, 'observe', observe)
    units = [{'id': name, 'text': name} for name in ('a', 'b', 'a-again', 'laugh')]
    units[-1]['performance'] = {'event': {'kind': 'laugh'}}
    takes = [(name, 0) for name in ('burst', 'clean', 'burst', 'authored')]
    receipts = [{'sha256': name, 'samples': RATE}
                for name in ('burst-hash', 'clean-hash', 'burst-hash', 'authored-hash')]
    cache = {}
    expected = mastering_bursts.plan(units, takes, receipts, cache=cache)
    assert set(expected) == {'a', 'a-again'}
    assert expected['a']['regions'] == regions
    assert set(cache['takes']) == {'burst-hash', 'clean-hash'}
    assert calls == ['burst', 'clean']

    calls.clear()
    persisted = json.loads(json.dumps(cache))
    assert mastering_bursts.plan(units, takes, receipts, cache=persisted) == expected
    assert calls == []

    updated_receipts = list(receipts)
    updated_receipts[1] = {'sha256': 'new-clean-hash', 'samples': RATE}
    assert mastering_bursts.plan(units, takes, updated_receipts, cache=persisted) == expected
    assert calls == ['clean']
    assert 'clean-hash' not in persisted['takes']

    calls.clear()
    persisted['takes']['burst-hash']['regions'] = [[-1, RATE]]
    assert mastering_bursts.plan(units, takes, updated_receipts, cache=persisted) == expected
    assert calls == ['burst']

    calls.clear()
    persisted['recipe'] = 'outdated'
    assert mastering_bursts.plan(units, takes, updated_receipts, cache=persisted) == expected
    assert calls == ['burst', 'clean']


def test_burst_restoration_keeps_original_if_checked_word_changes(tmp_path, monkeypatch):
    from audiobook import checks_setup, mastering_bursts, qa_cache
    from audiobook.core import Store

    store = Store(tmp_path / 'state')
    unit = {'id': 'u1', 'text': "I thought you couldn't last."}
    job = {'id': 'restoration', 'plan': {'utterances': [unit]}, 'audio_gate': True}
    raw = tmp_path / 'take.pcm'
    raw.write_bytes(bytes(RATE * 2))
    receipt = {'sha256': filehash(raw), 'samples': RATE}
    treatment = {'recipe': mastering_bursts.RECIPE, 'source_pcm_sha256':receipt['sha256'],
                 'regions': [[1200, 2400]]}
    monkeypatch.setattr(checks_setup, 'observer', lambda *args, **kwargs:(None,None,None))
    monkeypatch.setattr(qa_cache, 'observer_identity', lambda *args:{'model_sha256':'test'})
    baseline = {'text':"I thought you couldn't last.", 'timing_kind':'unavailable'}
    monkeypatch.setattr(qa_cache, 'read_observation', lambda *args:baseline)
    calls = []

    def recognize(python, model, requests):
        calls.extend(request['utterance'] for request in requests)
        return [{'text':"I thought you couldn't laugh.", 'timing_kind':'unavailable'}]

    monkeypatch.setattr(qa_cache, 'recognize', recognize)
    restored, decisions, cache = mastering_bursts.check(
        store, job, [(raw, 0)], [receipt], {'u1':treatment}, {})
    assert restored == {} and decisions == {'u1':'new_word_discrepancy'}
    assert filehash(raw) == receipt['sha256']
    repeated = mastering_bursts.check(store, job, [(raw, 0)], [receipt], {'u1':treatment}, cache)
    assert repeated == (restored, decisions, cache)
    assert calls == ['u1-restored']


def test_mastering_protects_single_quote_dialogue_without_treating_apostrophes_as_quotes():
    from audiobook.mastering_continuity import _protected_form

    assert _protected_form({'text': "'Stay here,' she said."})
    assert _protected_form({'text': '‘Stay here,’ she said.'})
    assert not _protected_form({'text': "The fox's tail is long, isn't it?"})
