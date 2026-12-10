"""Keep an explicitly selected passage audition as a durable render input."""

from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import wave

from . import electronic_treatment, full_cast
from .backend import validate_pcm
from .core import Error, RATE, atomic, check_revision, digest, key, loadjson, regular_file_stamp, syncdir, writejson


SHA256 = re.compile(r'[0-9a-f]{64}')
# Native auditions contain a 24 kHz, mono, 16-bit WAV wrapper around a bounded take.
MAX_WAV = 2*RATE*125+4096


def scope(job, unit):
    from .jobs import take_selection

    cast = unit.get('cast',{})
    voice = full_cast.effective_voice(job,unit)
    treatment = electronic_treatment.identity(unit)
    return {'source_sha256':job['document']['source_sha256'],'utterance':unit['id'],
            'source_blocks':unit['sources'],'reading_parts':cast.get('reading_parts',[]),
            'speaker':cast.get('speaker'),'take_selection_sha256':take_selection(unit),
            'voice_sha256':key(full_cast.voice_identity(voice) if cast else voice),
            **({'electronic_treatment':treatment} if treatment else {})}


def selected(job, unit):
    saved = job.get('audition_selections',{}).get(unit.get('id'))
    if saved and saved['seed']==unit.get('seed',42) and saved['scope']==scope(job,unit):
        return saved
    return None


def prune(job):
    saved = job.get('audition_selections')
    if not saved:
        return
    current, matches = {}, {}
    for unit in job['plan']['utterances']:
        try:
            target = scope(job,unit)
        except Error as exc:
            if exc.code!='cast_voice_missing':
                raise
            continue  # A pending replacement actor cannot inherit its old take.
        current[unit['id']] = unit,target
        identity = key([unit.get('seed',42),{k:v for k,v in target.items() if k!='utterance'}])
        matches.setdefault(identity,[]).append((unit,target))
    retained = {uid:record for uid,record in saved.items() if uid in current
                and record['seed']==current[uid][0].get('seed',42) and record['scope']==current[uid][1]}
    for uid,record in saved.items():
        if uid in retained or not record['scope'].get('reading_parts'):
            continue
        identity = key([record['seed'],{k:v for k,v in record['scope'].items() if k!='utterance'}])
        candidates = matches.get(identity,())
        if len(candidates)>1:
            raise Error('audition_scope_ambiguous','The approved recording matches more than one current source occurrence.',
                        'Resolve the duplicate source assignments before moving this recording.')
        if not candidates:
            continue
        unit,target = candidates[0]
        if unit['id'] in retained:
            raise Error('audition_scope_ambiguous','Different approved recordings would occupy the same source passage.')
        # The native/processed producer key and PCM receipt remain unchanged.
        # Only the current positional address moves; retain its original scope.
        retained[unit['id']] = {**record,'scope':target,
                               'origin_scope':record.get('origin_scope',record['scope'])}
    job['audition_selections'] = retained


def preserves_plan(job):
    return bool(job.get('audition_selections')) and job.get('audition_repair_revision')==job['revision']


def read_manifest(path, name):
    try:
        stamp = regular_file_stamp(path)
        if stamp[2]>4*1024*1024:
            raise ValueError
        report = loadjson(path)
        if (report['schema_version']!=1 or report['kind']!='preview_comparison'
                or report['ready'] is not False or path.name!=key(report)+'.json'):
            raise ValueError
        take, = (row for row in report['takes'] if row['name']==name)
        checksum = take['audio_sha256']
        if not SHA256.fullmatch(checksum) or take['file']!=checksum+'.wav':
            raise ValueError
        waveform = path.with_name(take['file'])
        wave_stamp = regular_file_stamp(waveform)
        if wave_stamp[2]>MAX_WAV:
            raise ValueError
        data = waveform.read_bytes()
        if digest(data)!=checksum or regular_file_stamp(waveform)!=wave_stamp or regular_file_stamp(path)!=stamp:
            raise ValueError
        with wave.open(BytesIO(data),'rb') as audio:
            if (audio.getnchannels(),audio.getsampwidth(),audio.getframerate(),audio.getcomptype())!=(1,2,RATE,'NONE'):
                raise ValueError
            frames = audio.getnframes()
            pcm = audio.readframes(frames)
        if len(pcm)!=2*frames or take['receipt']['sha256']!=digest(pcm) or take['receipt']['samples']!=frames:
            raise ValueError
        return report,take,pcm
    except (OSError,ValueError,KeyError,TypeError,AttributeError,EOFError,wave.Error) as exc:
        raise Error('audition_manifest','The named audition or its exact WAV and PCM receipts could not be verified.',
                    'Use the unchanged manifest and WAV from hamr preview --compare.') from exc


def producer_for(report, take, path):
    raw = take['receipt']
    if archive := take.get('archived_take'):
        try:
            checksum = archive['report_sha256']
            if not SHA256.fullmatch(checksum):
                raise ValueError
            source = path.with_name(checksum+'.archive.json')
            if regular_file_stamp(source)[2]>4*1024*1024:
                raise ValueError
            data = source.read_bytes()
            if digest(data)!=checksum:
                raise ValueError
            evidence = json.loads(data)
            earlier = evidence['takes'][archive['id']]
            if (evidence['status']!='complete' or earlier['pcm_sha256']!=raw['sha256']
                    or earlier['request']!=raw['request'] or earlier['request_sha256']!=raw['request_sha256']
                    or earlier['device']!=raw['actual_device'] or earlier['words']!=report['expected_words']
                    or [earlier['reading']]!=report['source_binding']['reading_parts']):
                raise ValueError
            return {'backend_sha256':None,'profile':evidence['backend_profile'],'device':earlier['device'],
                    'archive_receipt_sha256':checksum}
        except (OSError,ValueError,KeyError,TypeError) as exc:
            raise Error('audition_archive','The archived audition differs from its original producer receipt.') from exc
    if earlier := raw.get('adopted_audition'):
        return earlier.get('producer') if isinstance(earlier,dict) else None
    return {'backend_sha256':raw.get('backend_sha256') or report['source_binding'].get('backend_sha256'),
            'profile':report.get('backend',{}).get('profile'),'device':raw.get('actual_device')}


def recording_path(store, job, pcm_sha256):
    folder = store.path(job)/'approved-auditions'
    if folder.is_symlink() or folder.is_junction():
        raise Error('unsafe_path','The job audition directory cannot be a symlink or junction.')
    return folder/(pcm_sha256+'.pcm')


def restore(store, job, unit, record):
    from .jobs import rename_new, valid_take

    clip = record['key']
    if receipt:=valid_take(store,job,unit,clip):
        return receipt
    receipt = record['receipt']
    source = recording_path(store,job,receipt['sha256'])
    try:
        if regular_file_stamp(source)[2]!=2*receipt['samples']:
            raise ValueError
        pcm = source.read_bytes()
        if digest(pcm)!=receipt['sha256']:
            raise ValueError
    except (OSError,ValueError) as exc:
        raise Error('audition_recording_missing','The approved passage recording is missing or changed.',
                    'Reapply the exact saved audition or request a new retake explicitly.') from exc
    with TemporaryDirectory(dir=store.root/'runtime',prefix='approved-audition-') as scratch:
        stage = Path(scratch)/clip
        stage.mkdir(mode=0o700)
        atomic(stage/'audio.pcm',pcm)
        writejson(stage/'receipt.json',receipt)
        syncdir(stage)
        destination = store.root/'clips'/clip
        if destination.is_symlink() or destination.is_junction():
            raise Error('unsafe_path','The approved passage clip cannot be a symlink or junction.')
        if destination.exists():
            store.safe_remove(destination)
        rename_new(stage,destination)
    return receipt


def restore_job(store, job):
    if job.get('audition_selections'):
        for unit in job['plan']['utterances']:
            if record:=selected(job,unit):
                restore(store,job,unit,record)


def adopt(store, jid, manifest, name, *, expect_revision):
    from . import jobs, qa

    if expect_revision is None:
        raise Error('audition_revision','Pass --expect-revision for the current job.')
    report,take,pcm = read_manifest(manifest,name)
    with store.lock('pipeline'),store.lock():
        job = store.get(jid)
        check_revision(job,expect_revision)
        if jobs.needs_preparation(job) or not job.get('voice') or not job.get('backend'):
            raise Error('audition_not_prepared','Prepare the book and its voice before adopting an audition.')
        unit = next((u for u in job['plan']['utterances'] if u['id']==report.get('utterance')),None)
        binding = report.get('source_binding')
        target = scope(job,unit) if unit else None
        if (not target or not isinstance(binding,dict)
                or any(k not in binding or value!=binding[k] for k,value in target.items())
                or binding.get('electronic_treatment')!=target.get('electronic_treatment')
                or report.get('expected_words')!=unit['text']):
            raise Error('audition_scope','The audition belongs to a different source passage, speaker or voice.')
        if any(row.get('reading_sha256')==qa.reading_identity(job,unit) and row['status']=='open'
               for row in job.get('listening_findings',())):
            raise Error('planned_reading_repair','Resolve the reported planned reading before applying a different recording.')

        raw = take['receipt']
        if not electronic_treatment.matches(unit,raw):
            raise Error('audition_effect','The saved audition does not use the passage’s electronic treatment.')
        producer = producer_for(report,take,manifest)
        fingerprint = isinstance(producer,dict) and (producer.get('backend_sha256') or producer.get('archive_receipt_sha256'))
        voice = full_cast.effective_voice(job,unit)
        request = raw.get('request')
        if (not isinstance(request,dict) or key(request)!=raw.get('request_sha256')
                or request.get('reference_audio_sha256')!=voice['reference_sha256']
                or not isinstance(fingerprint,str) or not SHA256.fullmatch(fingerprint)):
            raise Error('audition_request','The saved audition lacks a verified voice request or backend identity.')

        _,signal = validate_pcm(pcm,unit['text'])
        approval = {'manifest_sha256':manifest.stem,'origin_job':report.get('job'),
                    'origin_revision':report.get('revision'),'origin_plan_sha256':report.get('plan_sha256'),
                    'take':name,'pcm_sha256':signal['sha256'],'audio_sha256':take['audio_sha256'],'producer':producer}
        clip = key(['adopted_audition',target,approval])
        record = {'key':clip,'scope':target,'seed':unit.get('seed',42),
                  'receipt':{**raw,**signal,'key':clip,'voice_sha256':target['voice_sha256'],
                             'utterance_sha256':digest(unit['text'].encode()),
                             'backend_sha256':producer.get('backend_sha256'),'adopted_audition':approval}}
        source = recording_path(store,job,signal['sha256'])
        atomic(source,pcm)
        previous = job.setdefault('audition_selections',{}).get(unit['id'])
        job['audition_selections'][unit['id']] = record
        restore(store,job,unit,record)
        if record!=previous:
            job.update(revision=job['revision']+1,status='queued',error=None,audio_gate=True,audio_review=[])
            job['clips'][unit['id']] = clip
            for field in ('metadata_repackage','progress','failed_take','audio_gate_checked_plan',
                          'audio_gate_checked_takes','audio_gate_checked_comparison_policy','audio_gate_approved_plan',
                          'audio_gate_approved_takes','audio_gate_approved_comparison_policy'):
                job.pop(field,None)
            if jobs.take_signature(store,job):
                job['audition_repair_revision'] = job['revision']
            store.save(job)
        return {**jobs.summary(store,job),'adopted_audition':{**approval,'utterance':unit['id'],'clip_key':clip}}
