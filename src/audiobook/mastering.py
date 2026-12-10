"""Streaming programme gain and performance-aware take diagnostics."""
from . import scratch as runtime_scratch
from collections import defaultdict
import json
import math
import re
from statistics import median
import subprocess
import tempfile

import numpy as np

from .core import RATE, Error, key, loadjson, run, writejson
from . import mastering_bursts
from . import mastering_continuity as continuity


MODES = ('natural', 'off')
DEFAULT = 'natural'
PCM_INPUT = ('-f', 's16le', '-ar', str(RATE), '-ac', '1', '-i', 'pipe:0')
FLOAT_INPUT = ('-f', 'f32le', *PCM_INPUT[2:])
BOOK = {'target_lufs': -19, 'max_boost_db': 6, 'input_ceiling_dbtp': -2.5, 'export_ceiling_dbtp': -2}
GALLERY = {**BOOK, 'target_lufs': -22, 'max_boost_db': 12}
METER = 'ffmpeg-loudnorm-input-v1'
LOUDNESS_FILTER = 'I=-19:TP=-2.5:LRA=11:dual_mono=false:print_format=json'
OVERSAMPLED_DECODE_METER = 'ffmpeg-ebur128-oversampled-peak-v1'
DECODE_PEAK_CONFIRMATION_DB = .10
PROGRAMME_SCAN_MIN_SAMPLES = 300*RATE
TAKE_METER = 'rms-active-100ms-v1'
OFFSET_DB = 6
CHUNK = RATE * 2


def rendered_pcm(takes):
    """Yield accepted mono PCM and planned silence in bounded chunks."""
    for path, pause in takes:
        with path.open('rb') as stream:
            while chunk := stream.read(CHUNK):
                yield chunk
        remaining = pause * 2
        while remaining:
            size = min(remaining, CHUNK)
            yield bytes(size)
            remaining -= size


def run_audio(args, chunks=None, *, error_code, message, action=""):
    """Spool diagnostics to disk so FFmpeg can consume a large pipe without deadlock."""
    with tempfile.TemporaryFile(dir=runtime_scratch.directory()) as log:
        with subprocess.Popen(args, stdin=subprocess.PIPE if chunks is not None else subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=log, env=runtime_scratch.environment()) as process:
            try:
                if chunks is not None:
                    try:
                        for chunk in chunks:
                            process.stdin.write(chunk)
                        process.stdin.close()
                    except BrokenPipeError:
                        process.wait()
                        raise Error(error_code, message + _diagnostic(log), action) from None
                if process.wait():
                    raise Error(error_code, message + _diagnostic(log), action)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        return _tail(log, 65536)


def _tail(log, limit):
    length = log.seek(0, 2)
    log.seek(max(0, length - limit))
    return log.read().decode('utf-8', 'replace')


def _diagnostic(log):
    lines = _tail(log, 4096).strip().splitlines()
    return f' FFmpeg: {lines[-1]}' if lines else ''


def meter(source=None, *, chunks=None, pcm_input=PCM_INPUT):
    inputs = pcm_input if source is None else ('-i', str(source))
    log = run_audio(['ffmpeg', '-hide_banner', '-nostdin', '-xerror', '-nostats', '-v', 'info',
                     *inputs, '-map', '0:a:0', '-af',
                     f'loudnorm={LOUDNESS_FILTER}',
                     '-f', 'null', '-'], chunks, error_code='mastering_measure_failed',
                    message='FFmpeg could not measure the complete audio stream.')
    matches = re.findall(r'\{\s*"input_i"\s*:[^{}]+\}', log)
    try:
        return _meter_reading(matches[-1])
    except (IndexError, ValueError, KeyError, TypeError) as exc:
        raise Error('mastering_measure_failed', 'FFmpeg did not return a valid loudness and true peak reading.') from exc


def _meter_reading(raw):
    data = json.loads(raw)
    loudness, peak = (float(data[field]) for field in ('input_i', 'input_tp'))
    if any(not math.isfinite(number) and number != -math.inf for number in (loudness, peak)):
        raise ValueError
    return {'integrated_lufs': loudness if math.isfinite(loudness) else None,
            'true_peak_dbtp': peak if math.isfinite(peak) else None}


def meter_speech_regions(counts, chunks):
    """Measure independent regions in one FFmpeg process with a filter per region."""
    size = len(counts)
    split = '[0:a]asplit=' + str(size) + ''.join(f'[region{i}]' for i in range(size))
    filters = [split]
    output = []
    start = 0
    for index, samples in enumerate(counts):
        end = start + samples
        filters.append(f'[region{index}]atrim=start_sample={start}:end_sample={end},'
                       f'asetpts=PTS-STARTPTS,loudnorm@take_{index}={LOUDNESS_FILTER}[out{index}]')
        output.extend(('-map', f'[out{index}]'))
        start = end
    log = run_audio(['ffmpeg', '-hide_banner', '-nostdin', '-xerror', '-nostats', '-v', 'info',
                     *PCM_INPUT, '-filter_complex_threads', '1', '-filter_complex', ';'.join(filters),
                     *output, '-f', 'null', '-'], chunks, error_code='mastering_measure_failed',
                    message='FFmpeg could not measure the group of speech regions.')
    matches = re.findall(r'\[loudnorm@take_(\d+) @ [^\]]+\]\s*(\{\s*"input_i"\s*:[^{}]+\})', log)
    try:
        readings = {int(index): _meter_reading(raw) for index, raw in matches}
        if len(matches) != size or readings.keys() != set(range(size)):
            raise ValueError
    except (ValueError, KeyError, TypeError) as exc:
        raise Error('mastering_measure_failed', 'FFmpeg did not report one reading for each speech region.') from exc
    return [readings[index] for index in range(size)]


def initial_gain(reading, recipe, *, gain_reference_lufs=None):
    loudness = reading['integrated_lufs'] if gain_reference_lufs is None else gain_reference_lufs
    gain = 0 if loudness is None else min(recipe['target_lufs'] - loudness, recipe['max_boost_db'])
    peak = reading['true_peak_dbtp']
    if peak is not None:
        gain = min(gain, recipe['input_ceiling_dbtp'] - peak)
    return math.floor(gain * 100 + 1e-8) / 100


def _oversampled_meter(source=None, *, chunks=None, pcm_input=PCM_INPUT):
    """Measure a decoded file or a PCM stream with the same oversampled scan."""
    inputs = pcm_input if source is None else ('-i',str(source))
    log = run_audio(['ffmpeg','-hide_banner','-nostdin','-xerror','-nostats','-v','info',
                     *inputs,'-map','0:a:0','-af',
                     'aresample=192000,ebur128=framelog=quiet,'
                     'astats=measure_perchannel=none:measure_overall=Peak_level',
                     '-f','null','-'], chunks,error_code='mastering_measure_failed',
                    message='FFmpeg could not scan the complete programme audio.')
    try:
        peak = float(re.findall(r'(?m)Peak level dB:[ \t]+(-?[0-9]+(?:\.[0-9]+)?)[ \t]*$',log)[-1])
        loudness = float(re.findall(r'(?m)^\s*I:\s+(-?[0-9]+(?:\.[0-9]+)?) LUFS',log)[-1])
        if not (math.isfinite(peak) and math.isfinite(loudness) and loudness>-70):
            raise ValueError
    except (IndexError,ValueError) as error:
        raise Error('mastering_measure_failed','The oversampled scan did not return measurable speech levels.') from error
    return {'integrated_lufs':loudness,'true_peak_dbtp':peak}


def _check_decoded_master(path, ceiling):
    """Scan the oversampled output and confirm marginal peaks with the native meter."""
    try:
        reading = _oversampled_meter(path)
    except Error:
        return meter(path),METER
    if reading['true_peak_dbtp']<=ceiling-DECODE_PEAK_CONFIRMATION_DB:
        return reading,OVERSAMPLED_DECODE_METER
    return meter(path),METER


def encode_checked(path, reading, recipe, encode, *, gain_reference_lufs=None, fast_decoded_meter=False):
    """Retry only from the approved input stream, with static gain and codec headroom."""
    gain = initial_gain(reading, recipe,gain_reference_lufs=gain_reference_lufs)
    attempts = []
    for _ in range(3):
        encode(gain)
        if fast_decoded_meter:
            measured,decoded_meter = _check_decoded_master(path,recipe['export_ceiling_dbtp'])
        else:
            measured,decoded_meter = meter(path),METER
        method = {'decoded_meter':decoded_meter} if fast_decoded_meter else {}
        attempts.append({'gain_db': gain, **measured, **method})
        peak = measured['true_peak_dbtp']
        if peak is None and reading['true_peak_dbtp'] is not None:
            raise Error('mastering_measure_failed', 'The decoded export lost all measurable signal.')
        if peak is None or peak <= recipe['export_ceiling_dbtp']:
            loudness = reading['integrated_lufs'] if gain_reference_lufs is None else gain_reference_lufs
            peak_limited = (loudness is not None and gain < min(recipe['target_lufs'] - loudness,
                         recipe['max_boost_db']) - .011)
            return {'meter': METER, 'recipe': recipe, 'input': reading, 'applied_gain_db': gain,
                    **({'gain_reference':'ordinary_speech','gain_reference_lufs':gain_reference_lufs} if gain_reference_lufs is not None else {}),
                    'decoded': measured, **method, 'peak_limited': peak_limited, 'attempts': attempts}
        gain = math.floor((gain - (peak - recipe['export_ceiling_dbtp']) - .1) * 100 + 1e-8) / 100
    raise Error('mastering_peak', f'The decoded export reached {peak:.2f} dBTP after three attempts. '
                f'The required ceiling is {recipe["export_ceiling_dbtp"]} dBTP.')


def _take_reading(path):
    with path.open('rb') as stream:
        return _read_take_level(stream)


def _read_take_level(stream):
    # Clip receipts cap duration. Read at most one second of samples at a time.
    peak = 0
    energy = 0.0
    active_samples = 0
    while chunk := stream.read(CHUNK):
        samples = np.frombuffer(chunk, dtype='<i2').astype(np.float64)
        peak = max(peak, float(np.max(np.abs(samples))))
        window = RATE // 10
        count = len(samples) // window
        windows = samples[:count * window].reshape(count, window)
        squares = np.sum(windows * windows, axis=1)
        lengths = np.full(count, window)
        if len(tail := samples[count * window:]) >= window // 2:
            squares = np.append(squares, np.dot(tail, tail))
            lengths = np.append(lengths, len(tail))
        active = squares >= lengths * (32768 * 10 ** (-48 / 20)) ** 2
        energy += float(squares[active].sum())
        active_samples += int(lengths[active].sum())

    return {'sample_peak_dbfs': round(20 * math.log10(peak / 32768), 2) if peak else None,
            'active_rms_dbfs': round(10 * math.log10(energy / active_samples / 32768**2), 2) if active_samples else None,
            'active_samples': active_samples}


def _valid_db(value):
    return value is None or (type(value) in (int, float) and math.isfinite(value))


def _valid_take(reading, samples):
    return (isinstance(reading, dict) and {'active_samples', 'sample_peak_dbfs', 'active_rms_dbfs'} == reading.keys()
            and type(reading['active_samples']) is int and 0 <= reading['active_samples'] <= samples
            and all(_valid_db(reading[field]) for field in ('sample_peak_dbfs', 'active_rms_dbfs'))
            and (reading['active_rms_dbfs'] is not None) == bool(reading['active_samples']))


def _assess(job, receipts, readings):
    blocks = {block['id']: block for block in job['document']['blocks']}
    pauses = {entry['block'] for entry in job['plan']['decisions'] if entry['action'] == 'pause'}
    scenes = {}
    scene = 0
    for bid, block in blocks.items():
        scenes[bid] = scene
        if bid in pauses or block['role'] == 'scene_break':
            scene += 1

    levels = []
    groups = defaultdict(list)
    for unit, receipt in zip(job['plan']['utterances'], receipts, strict=True):
        reading = readings[receipt['sha256']]
        chapter = unit.get('chapter_id') or unit['chapter']
        scene_ids = {scenes[bid] for bid in unit['sources'] if bid in scenes}
        roles = {blocks[bid]['role'] for bid in unit['sources'] if bid in blocks}
        protection = None
        if (unit.get('performance') or unit.get('performance_candidate') or unit.get('performance_state') or unit.get('reaction')
                or receipt.get('quote_timing',{}).get('selected')=='directed'):
            protection = 'directed_or_possible_performance'
        elif (len(scene_ids) != 1 or roles != {'body'} or unit.get('literal_repeat')
              or unit.get('delivery_boundary') == 'authored_lines'
              or any(bid in pauses for bid in unit['sources'])):
            protection = 'source_structure'
        elif reading['active_samples'] < max(RATE // 2, receipt['samples'] // 5):
            protection = 'too_little_active_speech'
        row = {'utterance': unit['id'], 'source_blocks': unit['sources'], 'chapter': chapter,
               'samples': receipt['samples'], 'seconds': receipt['samples'] / RATE, **reading,
               'protection': protection,
               'scene': next(iter(scene_ids)) if len(scene_ids) == 1 else None}
        from .full_cast import effective_voice, voice_identity
        actor = key(voice_identity(effective_voice(job,unit))) if 'full_cast' in job['plan'] else None
        if actor is not None:
            row['voice_identity'] = actor
        levels.append(row)
        if protection is None:
            groups[chapter, next(iter(scene_ids)), actor].append(row)

    findings = []
    for group in groups.values():
        for index, row in enumerate(group):
            nearby = group[max(0, index - 4):index] + group[index + 1:index + 5]
            if len(nearby) < 3:
                continue
            baseline = median(other['active_rms_dbfs'] for other in nearby)
            offset = round(row['active_rms_dbfs'] - baseline, 2)
            if abs(offset) >= OFFSET_DB:
                findings.append({'utterance': row['utterance'], 'offset_db': offset,
                                 'nearby_median_dbfs': round(baseline, 2),
                                 'source_locations': [{k: v for k, v in blocks[bid]['locator'].items()
                                                       if k not in ('exact', 'rows')}
                                                      for bid in row['source_blocks']]})
    return {'meter': TAKE_METER, 'offset_threshold_db': OFFSET_DB, 'takes': levels, 'findings': findings}


def _observe_takes(takes, receipts, cache, *, measure_edges, measure_cast_edges):
    def saved(field, meter_field, meter):
        values = cache.get(field)
        return values if cache.get(meter_field) == meter and isinstance(values,dict) else {}

    old_readings = saved('takes','take_meter',TAKE_METER)
    old_edges = saved('edges','edge_meter',continuity.EDGE_METER) if measure_edges else {}
    old_cast_edges = saved('cast_edges','cast_edge_meter',continuity.CAST_EDGE_METER) if measure_cast_edges else {}
    readings,edges,cast_edges = {},{},{}
    for (path, _), receipt in zip(takes, receipts, strict=True):
        sha = receipt['sha256']
        if sha in readings:
            continue
        samples = receipt['samples']
        level = old_readings.get(sha)
        need_level = not _valid_take(level,samples)
        if not measure_edges:
            readings[sha] = _take_reading(path) if need_level else level
            continue
        ordinary,cast = old_edges.get(sha),old_cast_edges.get(sha)
        need_ordinary = not continuity.valid_edges(ordinary,samples)
        need_cast = measure_cast_edges and not continuity.valid_cast_edges(cast,samples)
        if need_level or need_ordinary or need_cast:
            with path.open('rb') as stream:
                if need_level:
                    level = _read_take_level(stream)
                if need_ordinary or need_cast:
                    observed,cast_observed = continuity.observe_take_edges(
                        stream,samples,ordinary=need_ordinary,cast=need_cast)
                    if need_ordinary:
                        ordinary = observed
                    if need_cast:
                        cast = cast_observed
        readings[sha] = level
        edges[sha] = ordinary
        if measure_cast_edges:
            cast_edges[sha] = cast
    updated = {'take_meter': TAKE_METER, 'takes': readings}
    if measure_edges:
        updated.update(edge_meter=continuity.EDGE_METER,edges=edges)
    if measure_cast_edges:
        updated.update(cast_edge_meter=continuity.CAST_EDGE_METER,cast_edges=cast_edges)
    return updated


def analyze(cache_path, job, takes, receipts, *, store=None, rejected_replies=None, force_reply_alignment=False):
    try:
        cache = loadjson(cache_path)
    except (OSError, ValueError):
        cache = {}
    if not isinstance(cache, dict):
        cache = {}
    measure_edges = job.get('mastering_contract', 1) >= 2 or job.get('mastering')=='natural'
    updated = _observe_takes(takes,receipts,cache,measure_edges=measure_edges,
                             measure_cast_edges=measure_edges and 'full_cast' in job['plan'])
    checkpointed = False

    def checkpoint(changes=None):
        nonlocal checkpointed
        # Later stages may still need verified entries saved by an earlier run.
        writejson(cache_path,{**cache,**updated,**(changes or {})})
        checkpointed = True

    units = job['plan']['utterances']
    diagnostics = _assess(job, receipts, updated['takes'])
    stream = [(receipt['sha256'], receipt['samples'], pause)
              for receipt, (_, pause) in zip(receipts, takes, strict=True)]
    edits = {}
    source = rendered_pcm
    pcm_input = PCM_INPUT
    if measure_edges:
        margins = updated['edges']
        cast_edges = updated.get('cast_edges')
        calibrated = job.get('mastering')=='natural' and job.get('voice') is not None
        tail_repairs = None
        if calibrated and cast_edges is not None and store is not None:
            from .mastering_tails import prepare
            old_tail_checks = cache.get('reporting_tail_checks')
            if not isinstance(old_tail_checks, dict):
                old_tail_checks = {}
            tail_repairs, updated['reporting_tail_checks'] = prepare(
                store, job, takes, receipts, old_tail_checks,
                checkpoint=lambda rows:checkpoint({'reporting_tail_checks':{**old_tail_checks,**rows}}))
        edits = continuity.plan(job, receipts, diagnostics['takes'], margins, cast_edges,
                                calibrated=calibrated, tail_repairs=tail_repairs)
        restoration = {}
        if job.get('mastering') == 'natural':
            prior_scans = cache.get('burst_scans')
            burst_scans = dict(prior_scans) if isinstance(prior_scans, dict) else {}
            restoration = mastering_bursts.plan(units, takes, receipts, cache=burst_scans)
            updated['burst_scans'] = burst_scans
        if restoration and store is not None:
            old_checks = cache.get('burst_speech_checks')
            if not isinstance(old_checks, dict):
                old_checks = {}
            restoration, checks, used = mastering_bursts.check(store,job,takes,receipts,restoration,old_checks,
                checkpoint=lambda rows:checkpoint({'burst_speech_checks':{**old_checks,**rows}}))
            updated['burst_speech_checks'] = used
            if checks:
                diagnostics['burst_speech_checks'] = checks
        for uid, treatment in restoration.items():
            edits.setdefault(uid, {})['burst_restoration'] = treatment
        if calibrated:
            from .mastering_levels import plan as level_plan
            if store is not None:
                from .mastering_scopes import prepare
                receipts,scopes = prepare(store,job,takes,receipts,cache.get('delivery_scopes'),
                    checkpoint=lambda scopes:checkpoint({'delivery_scopes':scopes}))
                updated['delivery_scopes'] = scopes
            gains,control,observations = level_plan(job,takes,receipts,diagnostics['takes'],edits,cache,
                checkpoint=checkpoint)
            for uid,correction in gains.items():
                edits.setdefault(uid,{}).update(correction)
            updated.update(observations)
            if cast_edges is not None and store is not None:
                from .mastering_shared import prepare
                if any(cache.get(field)!=value for field,value in observations.items()):
                    checkpoint()
                shared_cache = cache.get('shared_reply_checks')
                if not isinstance(shared_cache,dict):
                    shared_cache = {}
                mix_delays, checks, updated['shared_reply_checks'] = prepare(
                    store, job, takes, receipts, edits, cast_edges, shared_cache,
                    rejected=rejected_replies,force_alignment=force_reply_alignment,
                    checkpoint=lambda rows:checkpoint({'shared_reply_checks':{**shared_cache,**rows}}))
                if mix_delays:
                    edits = continuity.plan(job, receipts, diagnostics['takes'], margins, cast_edges,
                                            calibrated=True, tail_repairs=tail_repairs, mix_delays=mix_delays)
                    for uid,treatment in restoration.items():
                        edits.setdefault(uid, {})['burst_restoration'] = treatment
                    for uid,correction in gains.items():
                        edits.setdefault(uid,{}).update(correction)
                if checks:
                    diagnostics['shared_reply_timing'] = checks
            diagnostics['level_control'] = control
        edit_identity = continuity.identity(receipts, units, edits)
        diagnostics['continuity'] = {'recipe': continuity.RECIPE, 'identity': edit_identity, 'edits': edits}
        if edits:
            stream = edit_identity
            pcm_input = FLOAT_INPUT

            def source(takes):
                return continuity.render(takes, units, edits)

    programme_samples = sum(row['samples']+pause for row,(_,pause) in zip(receipts,takes,strict=True))
    long_programme = programme_samples>=PROGRAMME_SCAN_MIN_SAMPLES
    signature = {'ffmpeg':run(['ffmpeg','-version']).stdout.decode(errors='replace'),
                 'rate':RATE,'recipe':BOOK,'stream':stream}
    methods = (METER,OVERSAMPLED_DECODE_METER) if long_programme else (METER,)
    identities = {method:key({'meter':method,**signature}) for method in methods}
    used = next((method for method,identity in identities.items() if cache.get('program_key')==identity),None)
    reading = cache.get('program')
    reused = (used is not None and isinstance(reading, dict)
              and set(reading) == {'integrated_lufs', 'true_peak_dbtp'} and all(map(_valid_db, reading.values())))
    if not reused:
        if any(cache.get(field) != value for field, value in updated.items()):
            checkpoint()
        used = METER
        if long_programme:
            try:
                reading = _oversampled_meter(chunks=source(takes),pcm_input=pcm_input)
                used = OVERSAMPLED_DECODE_METER
            except Error:
                pass
        if used==METER:
            reading = meter(chunks=source(takes),pcm_input=pcm_input)
    diagnostics['programme_meter'] = used
    updated.update(program_key=identities[used],program=reading)
    if checkpointed or updated != cache:
        writejson(cache_path, updated)
    return reading, diagnostics, reused
