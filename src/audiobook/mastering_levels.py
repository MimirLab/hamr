"""Calibrate voices, then regulate source-owned delivery in measured loudness."""
from . import scratch as runtime_scratch
from collections import defaultdict
from pathlib import Path
from statistics import median
import math
import re

from .core import RATE, Error, digest, filehash, key, loadjson
from .full_cast import effective_voice, voice_identity
from .performance import QUOTATION


POLICY_FILE = Path(__file__).with_suffix('.json')
SPEECH_METER = 'bs1770-bounded-speech-short-pad-1'
SPEECH_WINDOW = RATE * 2 // 5
MEASUREMENT_CHECKPOINT_INTERVAL = 32
REGION_BATCH_COUNT = 8
REGION_BATCH_SAMPLES = RATE * 90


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


def _valid_reading(result):
    return (isinstance(result,dict) and set(result)=={'integrated_lufs','true_peak_dbtp'}
            and all(v is None or type(v) in (int,float) and math.isfinite(v) for v in result.values()))


def _reading(cache, identity, measure):
    if not _valid_reading(cache.get(identity)):
        cache[identity] = measure()
    return cache[identity]


def _short_level(reading, samples):
    if samples<SPEECH_WINDOW and reading['integrated_lufs'] is not None:
        return {**reading,'integrated_lufs':round(reading['integrated_lufs']+10*math.log10(SPEECH_WINDOW/samples),3)}
    return reading


def observe_chunks(source, samples, *, floating=False):
    """Estimate very brief speech energy without inventing a longer recording.

    Below the 400ms integration window, pad only the meter's input with zeros
    and account for that dilution. No padding or gain touches the source PCM.
    This is a labeled short-region estimate, not programme integrated loudness.
    """
    from .mastering import FLOAT_INPUT, PCM_INPUT, meter
    def chunks():
        yield from source
        if samples<SPEECH_WINDOW:
            yield bytes((SPEECH_WINDOW-samples)*(4 if floating else 2))
    reading = meter(chunks=chunks(),pcm_input=FLOAT_INPUT if floating else PCM_INPUT)
    return _short_level(reading,samples)


def observe_region(path, first, last):
    return observe_chunks(pcm_region(path,first,last),last-first)


def observe_regions(regions):
    from .mastering import meter_speech_regions

    counts = [max(SPEECH_WINDOW, last-first) for _, first, last in regions]

    def chunks():
        for (path, first, last), samples in zip(regions, counts, strict=True):
            yield from pcm_region(path,first,last)
            if samples > last-first:
                yield bytes(2*(samples-(last-first)))

    return [_short_level(reading,last-first) for reading,(_,first,last) in
            zip(meter_speech_regions(counts,chunks()),regions,strict=True)]


def _plain_identity(receipt, start, end):
    return [SPEECH_METER,receipt['sha256'],start,end,RATE]


def _region_batches(regions):
    batch = []
    samples = 0
    for identity, (path, first, last) in regions.items():
        count = max(SPEECH_WINDOW,last-first)
        if batch and (len(batch)==REGION_BATCH_COUNT or samples+count>REGION_BATCH_SAMPLES):
            yield batch
            batch = []
            samples = 0
        if count <= REGION_BATCH_SAMPLES:
            batch.append((identity,(path,first,last)))
            samples += count
    if batch:
        yield batch


def _prime_plain_regions(units, takes, receipts, edits, observations):
    from .mastering_continuity import sample_bounds

    missing = {}
    for unit,(path,_),receipt in zip(units,takes,receipts,strict=True):
        edit = edits.get(unit['id'],{})
        if edit.get('burst_restoration'):
            continue
        first,last = sample_bounds(receipt['samples'],edit)
        if first >= last:
            continue
        identity = key(_plain_identity(receipt,first,last))
        if not _valid_reading(observations.get(identity)):
            missing.setdefault(identity,(path,first,last))
    for batch in _region_batches(missing):
        if len(batch)<2:
            continue
        identities,regions = zip(*batch,strict=True)
        try:
            measured = observe_regions(regions)
        except Error as exc:
            if exc.code != 'mastering_measure_failed':
                raise
            return False  # The individual meter will report any unreadable source region.
        observations.update(zip(identities,measured,strict=True))
    return True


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
    # Two conflicting takes have no majority. An independent book anchor can
    # break that tie. Three or more takes get their own median, even when the
    # voice is consistently much quieter or louder than the narrator.
    if len(values)==2 and context is not None:
        comparable = [v for v in values if abs(v-context)<=8]
        if len(comparable)==1:
            return comparable[0]
    return median(values)


def _ordinary_delivery(unit, receipt):
    # Boundary protection is not a volume instruction. Headings, verse and
    # technical readings still need audible ordinary speech; a neutral retake
    # has no active acting even if its rejected candidate remains in the plan.
    recipe = unit.get('performance',{}).get('recipe')
    return (recipe in (None,'heading','technical') and not unit.get('reaction')
            and receipt.get('quote_timing',{}).get('selected')!='directed')


def delivery_recipe(unit, receipt):
    recipe = unit.get('performance',{}).get('recipe')
    timed = receipt.get('quote_timing',{})
    if recipe is None and timed.get('selected')=='directed':
        return 'murmured' if timed.get('direction')=='softened' else 'whisper'
    return recipe


def _local_targets(scopes, first, last, band, ordinary_band):
    """Keep ramps inside the retained audio and measure the unaffected prose."""
    targets = []
    cursor = first
    for edge in scopes:
        if edge['start']<first or edge['end']>last:
            return None
        before = max(first,edge['before'])
        after = min(last,edge['after'])
        if before-cursor>=RATE//10:
            targets.append(({'before':cursor,'start':cursor,'end':before,'after':before},
                            ordinary_band,'ordinary_reporting'))
        targets.append(({**edge,'before':before,'after':after},band,'delivery'))
        cursor = after
    if last-cursor>=RATE//10:
        targets.append(({'before':cursor,'start':cursor,'end':last,'after':last},
                        ordinary_band,'ordinary_reporting'))
    return targets


def _continued_levels(units, takes, receipts, rows, edits, observations):
    """Meter complete slices of one actor performance together, without the inserts."""
    from .mastering_continuity import render_take

    candidates = defaultdict(list)
    for index, receipt in enumerate(receipts):
        if (isinstance(part:=receipt.get('continued_dialogue'),dict)
                and all(isinstance(part.get(field),str) for field in ('binding','native_pcm_sha256'))
                and type(part.get('native_samples')) is int):
            candidates[part['binding'],part['native_pcm_sha256']].append(index)
    grouped = {}
    for (binding,pcm), members in candidates.items():
        if len(members)<2:
            continue
        cursor = 0
        deliveries = set()
        regions = []
        for index in members:
            unit,receipt,row = units[index],receipts[index],rows[index]
            part = receipt['continued_dialogue']
            stop = cursor+receipt['samples']
            if (part['sample_range']!=[cursor,stop] or stop>part['native_samples']
                    or row['scopes']!=[]):
                break
            cursor = stop
            deliveries.add((row['actor'],delivery_recipe(unit,receipt),_ordinary_delivery(unit,receipt),
                            part['native_samples']))
            regions.append((receipt['sha256'],edits.get(unit['id'],{})))
        else:
            if len(deliveries)!=1 or cursor!=part['native_samples']:
                continue
            identity = key([SPEECH_METER,'continued_dialogue',regions])
            samples = sum(rows[i]['last']-rows[i]['first'] for i in members)
            chunks = (chunk for i,(_,edit) in zip(members,regions,strict=True)
                      for chunk in render_take(takes[i][0],edit))
            reading = _reading(observations,identity,lambda:observe_chunks(chunks,samples,floating=True))
            peak = max((p for p in [reading['true_peak_dbtp'],*(rows[i]['true_peak_dbtp'] for i in members)]
                        if p is not None),default=None)
            measurement = {'binding':binding,'native_pcm_sha256':pcm,'members':members,
                           'active_samples':sum(rows[i]['active_samples'] for i in members),
                           'integrated_lufs':reading['integrated_lufs'],'true_peak_dbtp':peak}
            grouped.update(dict.fromkeys(members,measurement))
    return grouped


def plan(job, takes, receipts, levels, edits, cache, *, checkpoint=None, calibration=None):
    from .mastering import METER, meter
    from .mastering_continuity import render_take, sample_bounds

    policy = loadjson(POLICY_FILE)
    observations = dict(cache.get('speech_loudness',{}))
    references = dict(cache.get('reference_loudness',{}))
    checkpoint_observations = dict(observations) if checkpoint else None
    rows = []
    ordinary = defaultdict(dict)
    reporting = defaultdict(dict)
    by_voice = {}
    unresolved = []
    narrator_actor = None
    units = job['plan']['utterances']
    batches = True
    for index,(unit,(path,_),receipt,level) in enumerate(zip(units,takes,receipts,levels,strict=True)):
        if batches and index%MEASUREMENT_CHECKPOINT_INTERVAL==0:
            end = index+MEASUREMENT_CHECKPOINT_INTERVAL
            batches = _prime_plain_regions(units[index:end],takes[index:end],receipts[index:end],edits,observations)
        voice = effective_voice(job,unit)
        actor = key(voice_identity(voice) if voice.get('reference_sha256') and voice.get('transcript') else voice)
        by_voice[actor] = voice
        if unit.get('cast',{}).get('speaker','narrator')=='narrator':
            narrator_actor = actor
        edit = edits.get(unit['id'],{})
        first,last = sample_bounds(receipt['samples'],edit)
        def measure(start,end):
            factors = _plain_identity(receipt,start,end)
            repair = edit.get('burst_restoration')
            if repair and any(lo<end and hi>start for lo,hi in repair['regions']):
                region = {'trim_leading_samples':start,'trim_trailing_samples':receipt['samples']-end,
                          'burst_restoration':repair}
                return _reading(observations,key([*factors,repair]),
                    lambda:observe_chunks(render_take(path,region),end-start,floating=True))
            return _reading(observations,key(factors),lambda:observe_region(path,start,end))
        reading = measure(first,last)
        band = policy['delivery_bands_lu'].get(delivery_recipe(unit,receipt))
        scopes = _edges(unit,receipt) if band else []
        targets = _local_targets(scopes,first,last,band,policy['ordinary_band_lu']) if scopes else scopes
        local = []
        if targets is None:
            unresolved.append({'utterance':unit['id'],'reason':'mixed_delivery_scope_unverified'})
        for edge,target_band,kind in targets or []:
            start,end = edge['start'],edge['end']
            measured = measure(start,end)
            value = measured['integrated_lufs']
            if value is None:
                unresolved.append({'utterance':unit['id'],'reason':'delivery_region_unmeasurable'})
                continue
            local.append({**edge,**measured,'kind':kind,'target_band_lu':target_band})
            if kind=='ordinary_reporting' and end-start>=RATE*2//5:
                # Multiple reporting clauses from one generation are one
                # observation, as are repeated uses of the same accepted PCM.
                reporting[actor].setdefault(receipt['sha256'],{})[start,end] = value
        row = {**level,'actor':actor,**reading,'first':first,'last':last,
               'band':band,'scopes':scopes,'local':local}
        rows.append(row)
        if (checkpoint and (index+1)%MEASUREMENT_CHECKPOINT_INTERVAL==0
                and observations != checkpoint_observations):
            checkpoint({'speech_loudness':observations,'reference_loudness':references})
            # Readings are replaced, not mutated. Keep the previous mapping so
            # a repaired value under the same cache key also gets checkpointed.
            checkpoint_observations = dict(observations)
    continued = _continued_levels(units,takes,receipts,rows,edits,observations)
    for index,(unit,receipt,row) in enumerate(zip(units,receipts,rows,strict=True)):
        group = continued.get(index)
        if not _ordinary_delivery(unit,receipt):
            continue
        if group:
            if index!=group['members'][0]:
                continue
            protections = {rows[i]['protection'] for i in group['members']}
            if None in protections and protections<={None,'too_little_active_speech'} and group['integrated_lufs'] is not None:
                ordinary[row['actor']].setdefault(group['native_pcm_sha256'],group['integrated_lufs'])
        elif row['protection'] is None and row['integrated_lufs'] is not None:
            ordinary[row['actor']].setdefault(receipt['sha256'],row['integrated_lufs'])
    evidence = {}
    for actor in by_voice:
        if ordinary[actor]:
            evidence[actor] = ('ordinary_book_speech',list(ordinary[actor].values()))
        elif reporting[actor]:
            evidence[actor] = ('ordinary_book_reporting',[
                median(regions.values()) for regions in reporting[actor].values()])
    observed = {actor:median(values) for actor,(_,values) in evidence.items()}
    context = observed.get(narrator_actor)
    if context is None and observed:
        context = median(observed.values())
    baselines = {}
    for actor,voice in by_voice.items():
        previous = (calibration or {}).get('voices',{}).get(actor)
        if (isinstance(previous,dict) and type(previous.get('lufs')) in (int,float)
                and math.isfinite(previous['lufs'])):
            baselines[actor] = dict(previous)
            continue
        if actor in evidence:
            basis,values = evidence[actor]
            peers = [value for other,value in observed.items() if other!=actor]
            anchor = observed.get(narrator_actor) if narrator_actor!=actor else None
            if anchor is None and peers:
                anchor = median(peers)
            baselines[actor] = {'lufs':_baseline(values,anchor),'basis':basis,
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
    if narrator_actor in evidence:
        nominal = baselines[narrator_actor]['lufs']
    elif evidence:
        nominal = median(baselines[actor]['lufs'] for actor in evidence)
    else:
        nominal = median(b['lufs'] for b in baselines.values())
    if (calibration and all(actor in calibration.get('voices',{}) for actor in by_voice)
            and type(calibration.get('nominal_speech_lufs')) in (int,float)
            and math.isfinite(calibration['nominal_speech_lufs'])):
        nominal = calibration['nominal_speech_lufs']
    result = {}
    for index,(unit,receipt,row) in enumerate(zip(units,receipts,rows,strict=True)):
        group = continued.get(index)
        measured = group if group else row
        actor = baselines[row['actor']]
        voice_gain = nominal - actor['lufs']
        gain = voice_gain
        band = row['band']
        value = measured['integrated_lufs']
        adjustment = 0
        if row['scopes']==[] and value is not None:
            ordinary_take = measured['active_samples']>0 and _ordinary_delivery(unit,receipt)
            target_band = band if band else policy['ordinary_band_lu'] if ordinary_take else None
            if target_band:
                offset = value + voice_gain - nominal
                adjustment = min(target_band[1],max(target_band[0],offset)) - offset
                gain += adjustment
        requested = gain
        gain = max(-policy['max_gain_db'],min(policy['max_gain_db'],gain))
        peak = measured['true_peak_dbtp']
        if gain>0 and peak is not None:
            gain = min(gain,max(0,policy['boost_ceiling_dbtp']-peak))
        gain_regions = []
        for local in row['local']:
            target_band = local['target_band_lu']
            measured = local['integrated_lufs']
            offset = measured - nominal + voice_gain
            desired = voice_gain + min(target_band[1],max(target_band[0],offset)) - offset
            combined = max(-policy['max_gain_db'],min(policy['max_gain_db'],desired))
            # A peak elsewhere in the take must not keep a verified, quieter
            # speech region from receiving its own available gain.
            local_peak = local['true_peak_dbtp']
            if combined>0 and local_peak is not None:
                combined = min(combined,max(0,policy['boost_ceiling_dbtp']-local_peak))
            gain_regions.append({**{field:reading for field,reading in local.items() if field!='integrated_lufs'},
                                 'gain_db':round(combined-gain,3),'input_lufs':measured,
                                 'residual_gain_db':round(desired-combined,3)})
        # Keep explicit components even at unity: the report is the audit trail.
        result[unit['id']] = {'gain_db':round(gain,3),'level_recipe':policy['recipe'],
            'voice_calibration_db':round(voice_gain,3),
            'ordinary_correction_db':round(adjustment,3) if band is None else 0,
            'delivery_correction_db':round(adjustment,3) if band else 0,
            'calibration_basis':actor['basis'],'ordinary_voice_lufs':round(actor['lufs'],3),
            'nominal_speech_lufs':round(nominal,3),'input_speech_lufs':row['integrated_lufs'],
            'speech_measurement':'short_padded_energy_estimate' if row['last']-row['first']<RATE*2//5 else 'integrated_speech_loudness',
            'residual_gain_db':round(requested-gain,3)}
        if group:
            result[unit['id']]['continued_dialogue_level'] = {field:group[field] for field in
                ('binding','native_pcm_sha256','integrated_lufs','true_peak_dbtp')}
        if band:
            result[unit['id']]['delivery_band_lu'] = band
        if gain_regions:
            result[unit['id']]['gain_regions'] = gain_regions
    return result,{'recipe':policy['recipe'],'policy':policy,'nominal_speech_lufs':nominal,
                   **({'calibration_origin':'published_book'} if calibration else {}),
                   'voices':baselines,'unresolved':unresolved}, {
                   'speech_loudness':observations,'reference_loudness':references}


def verify_decoded(book, segments, edits, programme_gain, takes=None):
    """Verify speech levels in one sequential decoded stream with bounded scratch."""
    import subprocess
    import tempfile
    from .core import Error

    from .cast_mix import GROUP, groups

    records = []
    shared_mix = []
    paths = {row['id']:path for row,(path,_) in zip(segments,takes,strict=True)
             if GROUP in row} if takes is not None else {}
    with tempfile.TemporaryFile(dir=runtime_scratch.directory()) as log, subprocess.Popen(
            ['ffmpeg','-nostdin','-hide_banner','-v','error','-i',str(book),'-map','0:a:0',
             '-ar',str(RATE),'-ac','1','-f','s16le','pipe:1'],stdout=subprocess.PIPE,stderr=log, env=runtime_scratch.environment()) as decoder:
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
            for event in groups(segments):
                segment=event[0]
                uid=segment['id']
                edit=edits.get(uid,{})
                start=min(row['start_sample'] for row in event)
                end=max(row['end_sample'] for row in event)
                if start<position or end<=start:
                    raise Error('mastering_level_bounds','Invalid or overlapping decoded speech timeline.')
                transfer(start-position)
                samples=end-start
                with tempfile.TemporaryFile(dir=runtime_scratch.directory()) as speech:
                    transfer(samples,speech)
                    if GROUP in segment:
                        members=[row['id'] for row in event]
                        shared_mix.extend(members)
                        inputs=[edits.get(member,{}) for member in members]
                        if any(item.get('input_speech_lufs') is not None for item in inputs):
                            speech.seek(0)
                            measurement=observe_chunks(iter(lambda:speech.read(RATE*2),b''),samples)
                            if measurement['true_peak_dbtp'] is None:
                                raise Error('mastering_level_missing',f'Decoded shared reply {uid} is silent.')
                            records.append({'utterance':uid,'kind':'shared_reply','members':members,
                                            'start_sample':start,'end_sample':end,
                                            'decoded_lufs':measurement['integrated_lufs'],
                                            'measurement':('mixed_event_presence' if measurement['integrated_lufs'] is not None
                                                           else 'inconclusive_quiet_mix')})
                            if paths and len(event)>1 and measurement['integrated_lufs'] is not None:
                                from .mastering_shared import compare_contributors
                                records[-1]['mix_comparison'] = compare_contributors(speech,event,paths,edits)
                        continue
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
                        measurement = observe_chunks(chunks(),last-first)
                        observed = measurement['integrated_lufs']
                        expected = (target['input_lufs']+edit['gain_db']+target['gain_db']+programme_gain
                                    if target['input_lufs'] is not None else None)
                        if expected is not None and observed is None and measurement['true_peak_dbtp'] is None:
                            raise Error('mastering_level_missing',f'Decoded speech for {uid} is silent.')
                        deviation = observed-expected if observed is not None and expected is not None else None
                        records.append({'utterance':uid,'kind':target['kind'],
                            'start_sample':segment['start_sample']+first,'end_sample':segment['start_sample']+last,
                            'expected_lufs':expected,'decoded_lufs':observed,
                            'deviation_lu':round(deviation,3) if deviation is not None else None,
                            'measurement':('inconclusive_quiet_speech' if observed is None and expected is not None else
                                           'short_energy_estimate' if last-first<RATE*2//5 else 'integrated_speech_loudness')})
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
    return {'meter':SPEECH_METER,'regions':records,
            **({'mixed_utterances':shared_mix} if shared_mix else {})}


def preview_wav(store, job, unit, data, receipt, destination):
    """Present a consumer audition relative to ordinary voice, not its whisper."""
    import tempfile
    import wave
    from .core import Error, atomic, digest, writejson
    from .mastering import GALLERY, FLOAT_INPUT, _assess, _take_reading, meter, run_audio
    from .mastering_continuity import render
    from . import mastering_bursts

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
                for field in ('speech_loudness','reference_loudness','delivery_scopes','burst_speech_checks'):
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
        candidates = mastering_bursts.plan([unit],[(path,0)],analyzed)
        checked,_,used = mastering_bursts.check(store,preview_job,[(path,0)],analyzed,candidates,
                                               cache.get('burst_speech_checks'))
        restoration = {uid:{'burst_restoration':treatment} for uid,treatment in checked.items()}
        gains,report,observations = plan(preview_job,[(path,0)],analyzed,rows,restoration,cache,
                                        calibration=calibration)
        edits = {uid:{**restoration.get(uid,{}),**gain} for uid,gain in gains.items()}
        writejson(cache_path,{**observations,'delivery_scopes':scopes,'burst_speech_checks':used})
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
