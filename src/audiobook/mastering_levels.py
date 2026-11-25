"""Calibrate voices, then regulate source-owned delivery in measured loudness."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import math
import re

from .core import RATE, digest, filehash, key, loadjson
from .full_cast import effective_voice, voice_identity
from .performance import QUOTATION


POLICY_FILE = Path(__file__).with_suffix('.json')
SPEECH_METER = 'bs1770-bounded-speech-short-pad-1'


def pcm_region(path, first, last):
    with path.open('rb') as stream:
        stream.seek(first * 2)
        remaining = (last - first) * 2
        while remaining:
            data = stream.read(min(remaining, RATE * 2))
            if not data:
                raise OSError(f'Unexpected EOF in accepted take: {path}')
            yield data
            remaining -= len(data)


def _reading(cache, identity, measure):
    result = cache.get(identity)
    if not (isinstance(result,dict) and set(result)=={'integrated_lufs','true_peak_dbtp'}
            and all(v is None or type(v) in (int,float) and math.isfinite(v) for v in result.values())):
        result = measure()
        cache[identity] = result
    return result


def observe_chunks(source, samples):
    """Estimate very brief speech energy without inventing a longer recording.

    Below the 400ms integration window, pad only the meter's input with zeros
    and account for that dilution. No padding or gain touches the source PCM.
    This is a labeled short-region estimate, not programme integrated loudness.
    """
    from .mastering import meter
    window = RATE * 2 // 5
    def chunks():
        yield from source
        if samples<window:
            yield bytes((window-samples)*2)
    reading = meter(chunks=chunks())
    if samples<window and reading['integrated_lufs'] is not None:
        reading = {**reading,'integrated_lufs':round(reading['integrated_lufs']+10*math.log10(window/samples),3)}
    return reading


def observe_region(path, first, last):
    return observe_chunks(pcm_region(path,first,last),last-first)


def _edges(unit, receipt):
    """Use timing evidence for these exact accepted bytes, never an old trial."""
    text = unit['text']
    if unit.get('performance',{}).get('recipe')=='quiet_scene':
        return []
    quotes = list(re.finditer(QUOTATION,text))
    remainder = re.sub(QUOTATION,'',text)
    if unit.get('cast',{}).get('kind')=='dialogue' or not quotes or not re.search(r'\w',remainder):
        return []  # The delivery owns this complete take.
    timing = receipt.get('quote_timing',{})
    reports = ([timing.get('decoder_attempt',{}), *timing.get('inline_attempts',[]), *timing.get('trials',[])]
               if timing.get('selected')=='directed' else [])
    if (derived:=receipt.get('mastering_scopes')) and derived.get('source_text_sha256')==digest(text.encode()):
        reports.append(derived)
    for report in reversed(reports):
        edges = report.get('quote_edges_samples')
        if edges is None and len(quotes)==1 and isinstance(report.get('edges_samples'),dict):
            edges = [report['edges_samples']]
        if report.get('pcm_sha256')!=receipt['sha256'] or not isinstance(edges,list) or len(edges)!=len(quotes):
            continue
        cursor = 0
        for edge in edges:
            if (not isinstance(edge,dict) or set(edge)!={'before','start','end','after'}
                    or not all(type(v) is int for v in edge.values())
                    or not cursor<=edge['before']<=edge['start']<edge['end']<=edge['after']<=receipt['samples']):
                break
            cursor = edge['after']
        else:
            return edges
    return None


def _baseline(values, context):
    # A corrupted quiet take must not define an actor with only two lines.
    comparable = [v for v in values if abs(v-context)<=8]
    return median(comparable or values)


def _ordinary_delivery(unit, receipt):
    # Boundary protection is not a volume instruction. Headings, verse and
    # technical readings still need audible ordinary speech; a neutral retake
    # has no active acting even if its rejected candidate remains in the plan.
    recipe = unit.get('performance',{}).get('recipe')
    return (recipe in (None,'heading','technical')
            and receipt.get('quote_timing',{}).get('selected')!='directed')


def plan(job, takes, receipts, levels, edits, cache, *, checkpoint=None, calibration=None):
    from .mastering import METER, meter
    from .mastering_continuity import sample_bounds

    policy = loadjson(POLICY_FILE)
    observations = dict(cache.get('speech_loudness',{}))
    references = dict(cache.get('reference_loudness',{}))
    rows = []
    ordinary = defaultdict(list)
    by_voice = {}
    for index,(unit,(path,_),receipt,level) in enumerate(zip(job['plan']['utterances'],takes,receipts,levels,strict=True)):
        voice = effective_voice(job,unit)
        actor = key(voice_identity(voice) if voice.get('reference_sha256') and voice.get('transcript') else voice)
        by_voice[actor] = voice
        first,last = sample_bounds(receipt['samples'],edits.get(unit['id'],{}))
        identity = key([SPEECH_METER,receipt['sha256'],first,last,RATE])
        reading = _reading(observations,identity,lambda:observe_region(path,first,last))
        row = {**level,'actor':actor,**reading,'first':first,'last':last}
        rows.append(row)
        if level['protection'] is None and reading['integrated_lufs'] is not None:
            ordinary[actor].append(reading['integrated_lufs'])
        if checkpoint and (index+1)%32==0:
            checkpoint({'speech_loudness':observations,'reference_loudness':references})
    pool = [v for values in ordinary.values() for v in values]
    context = median(pool) if pool else None
    baselines = {}
    for actor,voice in by_voice.items():
        previous = (calibration or {}).get('voices',{}).get(actor)
        if (isinstance(previous,dict) and type(previous.get('lufs')) in (int,float)
                and math.isfinite(previous['lufs'])):
            baselines[actor] = dict(previous)
            continue
        values = ordinary[actor]
        if values:
            baselines[actor] = {'lufs':_baseline(values,context),'basis':'ordinary_book_speech',
                                'ordinary_takes':len(values)}
            continue
        path = Path(voice['reference']) if voice.get('reference') else None
        expected = voice.get('reference_sha256')
        if path is not None and path.is_file() and expected and filehash(path)==expected:
            reading = _reading(references,key([METER,expected]),lambda:meter(path))
            if reading['integrated_lufs'] is not None:
                baselines[actor] = {'lufs':reading['integrated_lufs'],'basis':'conditioning_reference_estimate',
                                    'ordinary_takes':0}
    fallback = context if context is not None else median(
        [b['lufs'] for b in baselines.values()] or [r['integrated_lufs'] for r in rows
                                                   if r['integrated_lufs'] is not None] or [-24])
    for actor in by_voice:
        baselines.setdefault(actor,{'lufs':fallback,'basis':'book_context_estimate','ordinary_takes':0})
        baselines[actor]['voice'] = by_voice[actor].get('name',actor)
    narrators = [r['integrated_lufs'] for unit,r in zip(job['plan']['utterances'],rows,strict=True)
                 if unit.get('cast',{}).get('speaker','narrator')=='narrator'
                 and r['protection'] is None and r['integrated_lufs'] is not None]
    nominal = _baseline(narrators,fallback) if narrators else median(b['lufs'] for b in baselines.values())
    if (calibration and all(actor in calibration.get('voices',{}) for actor in by_voice)
            and type(calibration.get('nominal_speech_lufs')) in (int,float)
            and math.isfinite(calibration['nominal_speech_lufs'])):
        nominal = calibration['nominal_speech_lufs']
    result = {}
    unresolved = []
    for unit,(path,_),receipt,row in zip(job['plan']['utterances'],takes,receipts,rows,strict=True):
        actor = baselines[row['actor']]
        voice_gain = nominal - actor['lufs']
        gain = voice_gain
        recipe = unit.get('performance',{}).get('recipe')
        timed = receipt.get('quote_timing',{})
        if recipe is None and timed.get('selected')=='directed':
            recipe = 'murmured' if timed.get('direction')=='softened' else 'whisper'
        band = policy['delivery_bands_lu'].get(recipe)
        scopes = _edges(unit,receipt) if band else []
        value = row['integrated_lufs']
        adjustment = 0
        gain_regions = []
        if band and scopes is None:
            unresolved.append({'utterance':unit['id'],'reason':'mixed_delivery_scope_unverified'})
        elif band and scopes:
            targets = [(edge,band,'delivery') for edge in scopes]
            cursor = row['first']
            for edge in scopes:
                if edge['before']-cursor>=RATE//10:
                    targets.append(({'before':cursor,'start':cursor,'end':edge['before'],'after':edge['before']},
                                    policy['ordinary_band_lu'],'ordinary_reporting'))
                cursor = edge['after']
            if row['last']-cursor>=RATE//10:
                targets.append(({'before':cursor,'start':cursor,'end':row['last'],'after':row['last']},
                                policy['ordinary_band_lu'],'ordinary_reporting'))
            for edge,target_band,kind in sorted(targets,key=lambda target:target[0]['start']):
                identity = key([SPEECH_METER,receipt['sha256'],edge['start'],edge['end'],RATE])
                local = _reading(observations,identity,lambda:observe_region(path,edge['start'],edge['end']))
                measured = local['integrated_lufs']
                if measured is not None:
                    offset = measured + voice_gain - nominal
                    delta = min(target_band[1],max(target_band[0],offset)) - offset
                    gain_regions.append({**edge,'gain_db':round(max(-policy['max_gain_db'],min(policy['max_gain_db'],delta)),3),
                                         'input_lufs':measured,'true_peak_dbtp':local['true_peak_dbtp'],
                                         'kind':kind,'target_band_lu':target_band})
                else:
                    unresolved.append({'utterance':unit['id'],'reason':'delivery_region_too_short_for_loudness'})
        elif value is not None:
            ordinary_take = row['active_samples']>0 and _ordinary_delivery(unit,receipt)
            target_band = band if band else policy['ordinary_band_lu'] if ordinary_take else None
            if target_band:
                offset = value + voice_gain - nominal
                adjustment = min(target_band[1],max(target_band[0],offset)) - offset
                gain += adjustment
        requested = gain
        gain = max(-policy['max_gain_db'],min(policy['max_gain_db'],gain))
        peak = row['true_peak_dbtp']
        if gain>0 and peak is not None:
            gain = min(gain,max(0,policy['boost_ceiling_dbtp']-peak))
        for region in gain_regions:
            delta = max(-policy['max_gain_db']-gain,min(policy['max_gain_db']-gain,region['gain_db']))
            if delta>0 and region['true_peak_dbtp'] is not None:
                delta = min(delta,max(0,policy['boost_ceiling_dbtp']-region['true_peak_dbtp']-gain))
            region['gain_db'] = round(delta,3)
        # Keep explicit components even at unity: the report is the audit trail.
        result[unit['id']] = {'gain_db':round(gain,3),'level_recipe':policy['recipe'],
            'voice_calibration_db':round(voice_gain,3),
            'ordinary_correction_db':round(adjustment,3) if band is None else 0,
            'delivery_correction_db':round(adjustment,3) if band else 0,
            'calibration_basis':actor['basis'],'ordinary_voice_lufs':round(actor['lufs'],3),
            'nominal_speech_lufs':round(nominal,3),'input_speech_lufs':value,
            'speech_measurement':'short_padded_energy_estimate' if row['last']-row['first']<RATE*2//5 else 'integrated_speech_loudness',
            'residual_gain_db':round(requested-gain,3)}
        if band:
            result[unit['id']]['delivery_band_lu'] = band
        if gain_regions:
            result[unit['id']]['gain_regions'] = gain_regions
    return result,{'recipe':policy['recipe'],'policy':policy,'nominal_speech_lufs':nominal,
                   **({'calibration_origin':'published_book'} if calibration else {}),
                   'voices':baselines,'unresolved':unresolved}, {
                   'speech_loudness':observations,'reference_loudness':references}


def verify_decoded(book, segments, edits, programme_gain):
    """Verify speech levels in one sequential decoded stream with bounded scratch."""
    import subprocess
    import tempfile
    from .core import Error

    records = []
    with tempfile.TemporaryFile() as log, subprocess.Popen(
            ['ffmpeg','-nostdin','-hide_banner','-v','error','-i',str(book),'-map','0:a:0',
             '-ar',str(RATE),'-ac','1','-f','s16le','pipe:1'],stdout=subprocess.PIPE,stderr=log) as decoder:
        position = 0
        def transfer(count,destination=None):
            nonlocal position
            remaining = count*2
            while remaining:
                data = decoder.stdout.read(min(remaining,RATE*2))
                if not data:
                    raise Error('mastering_level_decode','Decoded audio ended before its speech timeline.')
                if destination is not None:
                    destination.write(data)
                remaining -= len(data)
            position += count
        try:
            for segment in segments:
                uid = segment['id']
                edit = edits.get(uid,{})
                transfer(segment['start_sample']-position)
                samples = segment['end_sample']-segment['start_sample']
                with tempfile.TemporaryFile() as speech:
                    transfer(samples,speech)
                    if 'input_speech_lufs' not in edit:
                        continue
                    targets = edit.get('gain_regions') or [{'start':edit.get('trim_leading_samples',0),
                        'end':edit.get('trim_leading_samples',0)+samples,'gain_db':0,
                        'input_lufs':edit['input_speech_lufs'],'kind':'take'}]
                    for target in targets:
                        first = target['start']-edit.get('trim_leading_samples',0)
                        last = target['end']-edit.get('trim_leading_samples',0)
                        if not 0<=first<last<=samples:
                            raise Error('mastering_level_bounds','A delivery region exceeds the decoded speech segment.')
                        speech.seek(first*2)
                        def chunks():
                            remaining = (last-first)*2
                            while remaining:
                                data = speech.read(min(remaining,RATE*2))
                                if not data:
                                    raise Error('mastering_level_decode','Decoded speech measurement is incomplete.')
                                remaining -= len(data)
                                yield data
                        observed = observe_chunks(chunks(),last-first)['integrated_lufs']
                        expected = (target['input_lufs']+edit['gain_db']+target['gain_db']+programme_gain
                                    if target['input_lufs'] is not None else None)
                        deviation = observed-expected if observed is not None and expected is not None else None
                        records.append({'utterance':uid,'kind':target['kind'],
                            'start_sample':segment['start_sample']+first,'end_sample':segment['start_sample']+last,
                            'expected_lufs':expected,'decoded_lufs':observed,
                            'deviation_lu':round(deviation,3) if deviation is not None else None,
                            'measurement':'short_energy_estimate' if last-first<RATE*2//5 else 'integrated_speech_loudness'})
                        tolerance = 1.5 if last-first<RATE*2//5 else 1
                        if deviation is not None and abs(deviation)>tolerance:
                            raise Error('mastering_level_drift',
                                f'Decoded speech level for {uid} changed by {deviation:+.2f} LU during export.')
            while decoder.stdout.read(RATE*2):
                pass
            if decoder.wait():
                raise Error('mastering_level_decode','Could not decode the export for speech-level verification.')
        finally:
            if decoder.poll() is None:
                decoder.kill()
                decoder.wait()
    return {'meter':SPEECH_METER,'regions':records}


def preview_wav(store, job, unit, data, receipt, destination):
    """Present a consumer audition relative to ordinary voice, not its whisper."""
    import tempfile
    import wave
    from .core import Error, atomic, digest, writejson
    from .mastering import GALLERY, FLOAT_INPUT, _assess, _take_reading, meter, run_audio
    from .mastering_continuity import render

    with tempfile.TemporaryDirectory(prefix='preview-levels-',dir=store.path(job)) as scratch:
        path = Path(scratch)/'audio.pcm'
        atomic(path,data)
        preview_job = {**job,'plan':{**job['plan'],'utterances':[unit]}}
        rows = _assess(preview_job,[receipt],{receipt['sha256']:_take_reading(path)})['takes']
        cache_path = store.path(job)/'preview-mastering-analysis.json'
        cache = {}
        for previous in (store.path(job)/'mastering-analysis.json',cache_path):
            try:
                saved = loadjson(previous)
            except (OSError,ValueError):
                continue
            if isinstance(saved,dict):
                for field in ('speech_loudness','reference_loudness','delivery_scopes'):
                    if isinstance(saved.get(field),dict):
                        cache.setdefault(field,{}).update(saved[field])
        from .mastering_scopes import prepare
        analyzed,scopes = prepare(store,preview_job,[(path,0)],[receipt],cache.get('delivery_scopes'))
        calibration = None
        from .jobs import final_path, publication_report
        try:
            published = publication_report(final_path(job),job)
            if published:
                calibration = published['mastering']['take_levels']['level_control']
        except (OSError,ValueError,KeyError,TypeError):
            pass
        edits,report,observations = plan(preview_job,[(path,0)],analyzed,rows,{},cache,calibration=calibration)
        writejson(cache_path,{**observations,'delivery_scopes':scopes})
        input_reading = meter(chunks=render([(path,0)],[unit],edits),pcm_input=FLOAT_INPUT)
        gain = min(18,GALLERY['target_lufs']-report['nominal_speech_lufs'])
        if input_reading['true_peak_dbtp'] is not None:
            gain = min(gain,GALLERY['input_ceiling_dbtp']-input_reading['true_peak_dbtp'])
        run_audio(['ffmpeg','-y','-nostdin','-v','error',*FLOAT_INPUT,'-af',f'volume={gain:.8f}dB',
                   '-c:a','pcm_s16le',str(destination)],render([(path,0)],[unit],edits),
                  error_code='preview_mastering',message='Could not master the voice preview.')
        decoded = meter(destination)
        if decoded['true_peak_dbtp'] is not None and decoded['true_peak_dbtp']>GALLERY['export_ceiling_dbtp']:
            raise Error('preview_mastering_peak','Voice preview exceeded its decoded peak ceiling.')
        with wave.open(str(destination)) as wav:
            pcm = wav.readframes(wav.getnframes())
        return {'mode':'natural','recipe':report['recipe'],'level_control':report,
                'edits':edits,'input':input_reading,'decoded':decoded,'applied_gain_db':round(gain,3),
                'gain_reference':'ordinary_voice_baseline','ordinary_target_lufs':GALLERY['target_lufs'],
                'raw_pcm_sha256':receipt['sha256'],'preview_pcm_sha256':digest(pcm)}
