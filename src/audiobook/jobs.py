from __future__ import annotations
from .scratch import job_scope
import ctypes,errno,html,json,math,os,re,shutil,signal,subprocess,time,uuid
from concurrent.futures import ThreadPoolExecutor,wait,FIRST_COMPLETED
from contextlib import closing,nullcontext
from copy import deepcopy
from dataclasses import asdict
from itertools import groupby
from pathlib import Path
from .core import Block,Document,Error,RATE,Store,atomic,digest,dumps,fault,filehash,key,loadjson,regular_file_stamp,syncdir,syncfile,writejson
from .importers import inspect,cached_inspect,IMPORT_REVISION
from .planner import plan,RULES
from .source_bundle import capture, copy_snapshot, original_name
from .installation import command
from .backend import Engine,validate_pcm,validate_request
from .cast import resolve_voice
from . import cast_mix,continued_dialogue,electronic_treatment,full_cast,mastering,mastering_continuity,narration_retake,passage_audition,performance,quote_timing,speech_text


def rename_new(src,dst):
    # Linux atomic no-replace protects against a destination race, including empty directories.
    if os.name == 'nt':
        from .platform_support import windows_move
        try: windows_move(src,dst,replace=False)
        except FileExistsError as exc:
            raise Error('output_collision','Destination already exists.','Choose another output parent; existing publication is preserved.') from exc
        return
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.renameat2(-100,os.fsencode(src),-100,os.fsencode(dst),1)!=0:
        e=ctypes.get_errno()
        if e==errno.EEXIST: raise Error('output_collision','Destination already exists.','Choose another output parent; existing publication is preserved.')
        raise OSError(e,os.strerror(e),str(dst))
    syncdir(Path(dst).parent)

def document(j):
    d=j['document']; return Document(d['title'],d['format'],d['source_sha256'],[Block(**b) for b in d['blocks']],d['language'],d['inventory'],d['warnings'],d.get('metadata',{}))

@job_scope
def create(store,source,voice=None,policy=None,output=None,aliases=None,label=None,parallel=1,*,
           context_reviewer=None,mastering_mode=mastering.DEFAULT,source_options=None,announce=False,
           preview_sha=None,cast_analysis=None,metadata=None,offer_displays=False):
    from .intake import inspect_saved

    if mastering_mode not in mastering.MODES:
        raise Error('mastering_mode', 'Choose natural or off for mastering.')
    source = Path(source).absolute()
    saved_voice = resolve_voice(store,voice) if voice else None
    jid = uuid.uuid4().hex[:16]
    path = store.root/'jobs'/jid
    path.mkdir(mode=0o700)
    committed = False
    try:
        snapshot, selection = capture(source,path,**(source_options or {}))
        sha = filehash(snapshot)
        if preview_sha and sha!=preview_sha:
            raise Error('source_changed', 'The source changed after the plan preview.',
                        'Repeat the open command to review the new source.')
        backend = loadjson(store.root/'settings.json') if (store.root/'settings.json').exists() else None
        if parallel!=1:
            if type(parallel) is not int or not 1<=parallel<=4:
                raise Error('parallel_limit','Choose one to four concurrent streams.')
            if backend is None:
                raise Error('setup_required','Configure a backend before selecting concurrent streams.')
            if backend['settings'].get('text_encoder')=='cpu':
                raise Error('parallel_limit','Concurrent CPU text encoding is not qualified.')
            backend['settings'] = {**backend['settings'],'parallel':parallel}
        j = {'schema_version':1,'id':jid,'status':'queued','revision':1,'snapshot':str(snapshot),
             'source_name':source.name,'publication_label':label,'voice':saved_voice,'backend':backend,
             'output_parent':str(Path(output or Path.home()/'Audiobooks').absolute()),
             'clips':{},'repairs':[],'error':None,'created':time.time(),'speech_contract':2,
             'continued_dialogue_contract':continued_dialogue.REVISION,
             'speech_text_revision':speech_text.REVISION,
             'audio_gate':True,'mastering':mastering_mode,'mastering_contract':3}
        if metadata is not None:
            from .media import merge_overrides
            j['metadata_overrides'] = merge_overrides({},metadata)
        expanded = selection.kind!='file' or selection.route not in ('epub','pdf','markdown','text') or selection.route_override
        if expanded or cast_analysis:
            pending = {'issues':[],'utterances':[],'aliases':aliases or {},'policy':policy or {},
                       'rule_revision':RULES,'chapters':[],'estimated_minutes':0,
                       'plan_sha256':key({'pending_import':sha})}
            j.update(source_selection=selection.json(),
                     intake={'state':'pending','policy':policy,'aliases':aliases,'context_reviewer':context_reviewer,
                             **({'cast_analysis':'enhanced' if cast_analysis is True else cast_analysis}
                                if cast_analysis else {})},
                     document=Document(source.stem,selection.route,sha,[]).json(),plan=pending)
            with store.lock():
                store.save(j)
            committed = True
            if announce:
                import sys
                from .installation import command
                print(f'{jid}: original source saved. If interrupted, run:\n'+command(store.root,'resume',jid),
                      file=sys.stderr,flush=True)
            fault('after_source_snapshot')
            return finish_intake(store,jid,offer_displays=offer_displays)
        doc = (inspect_saved(snapshot,selection,store.root/'extractions') if selection.offline
               else cached_inspect(snapshot,store.root/'extractions'))
        finalize_intake(store,j,doc,policy,aliases,context_reviewer)
        committed = True
        return created_summary(store,j,offer_displays)
    except BaseException:
        if not committed:
            store.safe_remove(path)
        raise


def finalize_intake(store,job,doc,policy,aliases,context_reviewer,rule_revision=RULES):
    from .cast_dossier_repair import pending_refresh
    from .cast_tickets import recovered_speakers

    p = plan(doc,policy,aliases,rule_revision=rule_revision,context_reviewer=context_reviewer)
    if p.get('document_title'):
        doc.title = p['document_title']
    job.update(document=doc.json(),plan=p)
    if refresh:=pending_refresh(p):
        job['cast_dossier_refresh'] = refresh
    full_cast.bind(store,job)
    performance.bind(p,job['backend'],job['voice'],voices=job.get('cast_voices'))
    quote_timing.bind(store,job)
    writejson(store.path(job)/'plan.json',p)
    if tickets := recovered_speakers(job):
        store.save(job,cast_tickets=tickets)
    else:
        store.save(job)


def needs_preparation(job):
    return job.get('intake',{}).get('state')=='pending' or bool(job.get('cast_dossier_refresh'))


def prepare_for_speech(store, job, *, refresh_actors=True):
    from .cast_dossier_repair import pending_refresh
    from .cast_reference import stale_roles

    def refresh_needed(current):
        if current['status'] in ('ready','cancelled') or passage_audition.preserves_plan(current):
            return None
        if pending:=pending_refresh(current['plan']):
            return pending
        if refresh_actors and (roles:=stale_roles(current)):
            return {'state':'pending','roles':roles,'voice_only':True}
        return None

    jid = job['id']
    if needs_preparation(job):
        result = finish_intake(store,jid)
        if result['status']!='queued':
            return result
        job = store.get(jid)
    if not refresh_needed(job):
        return None
    with store.lock('pipeline'), store.lock():
        job = store.get(jid)
        if not needs_preparation(job):
            if not (pending:=refresh_needed(job)):
                return None
            job['cast_dossier_refresh'] = pending
            store.save(job)
    result = finish_intake(store,jid)
    return result if result['status']!='queued' else None


def manual_voice_refresh(job):
    """Reconcile a code-only pause without touching enhanced design or source repairs."""
    from .cast_dossier_repair import pending_refresh
    from .cast_reference import stale_roles

    plan = job['plan']
    policy = plan['policy'].get('full_cast')
    if (job.get('cast_dossier_refresh',{}).get('voice_only')
            and isinstance(policy,dict) and not policy.get('analysis') and not pending_refresh(plan)):
        return stale_roles(job)


def finish_dossier_repair(store,jid):
    from .cast_dossier_repair import refresh

    with store.lock('pipeline'):
        job = store.get(jid)
        if not job.get('cast_dossier_refresh') or job['status']=='cancelled':
            return summary(store,job)
        stamp = job['updated']
        try:
            plan = job['plan']
            pending = job['cast_dossier_refresh']
            if manual_voice_refresh(job)==[]:
                # Earlier drafts can have a stale pause after the last choice.
                with store.lock(wait=True):
                    job.pop('cast_dossier_refresh')
                    if (job.get('error') or {}).get('code')=='cast_analysis_setup':
                        job.update(status='queued',error=None)
                    if not store.save_if_current(job,stamp):
                        raise Error('pipeline_plan_changed','The saved cast changed during dossier repair.',
                                    command(store.root,'resume',jid))
                return summary(store,store.get(jid))
            policy = plan['policy']['full_cast']
            cast = refresh(store,document(job),{} if policy is True else policy,plan['rule_revision'],
                           store.path(job)/'cast-dossier-repair.json',
                           actor_roles=pending['roles'] if pending.get('voice_only') else ())
            return repair(store,jid,cast_policy=cast,_dossier_refresh_from=stamp)
        except Error as exc:
            with store.lock(wait=True):
                if store.get(jid)['updated']!=stamp:
                    raise Error('pipeline_plan_changed','The saved cast changed during dossier repair.',
                                command(store.root,'resume',jid)) from exc
                action = exc.action
                policy = plan['policy']['full_cast']
                if exc.code=='cast_analysis_setup' and not (isinstance(policy,dict) and policy.get('analysis')):
                    action = ('Choose voices for the remaining speakers in this draft, then resume.\n'
                              +command(store.root,'cast','review',jid,'--serve')
                              +'\nFor original actors, open the source as a new Full Cast book with enhanced analysis.')
                job.update(status='needs_review',error={'code':exc.code,'message':exc.message,
                    'action':'\n'.join(filter(None,(action,command(store.root,'resume',jid))))})
                store.save(job)
            return summary(store,job)


def finish_intake(store,jid,*,offer_displays=False):
    from .intake import inspect_saved
    from .installation import command

    current = store.get(jid)
    if current.get('cast_dossier_refresh'):
        return finish_dossier_repair(store,jid)
    cast_mode = current.get('intake',{}).get('cast_analysis')
    pipeline = store.lock('pipeline') if cast_mode else nullcontext()
    with store.lock('intake-'+jid), pipeline:
        job = store.get(jid)
        intake = job.get('intake',{})
        if intake.get('state')!='pending' or job['status']=='cancelled':
            return summary(store,job)
        if job['status']=='needs_review':
            job.update(status='queued',error=None)
            if not store.save_if_current(job,job['updated']):
                return summary(store,store.get(jid))
        stamp = job['updated']
        snapshot = Path(job['snapshot'])
        try:
            if filehash(snapshot)!=job['document']['source_sha256']:
                raise Error('snapshot_changed','The saved source snapshot has changed.')
            doc = inspect_saved(snapshot,job['source_selection'],store.root/'extractions',
                                title=Path(job['source_name']).stem)
            missing = next((item for item in doc.inventory if
                            item.get('error_code') in ('missing_ocr','missing_ocr_data')),None)
            if missing:
                raise Error(missing['error_code'], 'Raster OCR is unavailable for the saved scan. '+missing['reason'])
            if not any(b.source.strip() and b.role not in ('cover','furniture') for b in doc.blocks) and not any(b.issue for b in doc.blocks):
                raise Error('empty_document','The selected book has no narratable text.')
            policy = intake['policy']
            rules = job['plan']['rule_revision']
            if cast_mode:
                from .cast_analysis import prepare
                policy = prepare(store,doc,policy,cast_mode,store.path(job)/'cast-analysis.json',rules)
            with store.lock(wait=True):
                latest = store.get(jid)
                if latest['updated']!=stamp:
                    return summary(store,latest)
                job = latest
                job['intake'] = {'state':'complete','route':job['source_selection']['route']}
                job.update(status='queued',error=None)
                finalize_intake(store,job,doc,policy,intake['aliases'],intake['context_reviewer'],rules)
        except Error as exc:
            with store.lock(wait=True):
                job = store.get(jid)
                if job['updated']!=stamp:
                    return summary(store,job)
                job.update(intake=intake,status='needs_review',error={
                    'code':exc.code,'message':exc.message,
                    'action':' '.join(filter(None,(exc.action,command(store.root,'resume',jid))))})
                store.save(job)
        return created_summary(store,job,offer_displays)


def bind_speech(store,job):
    if job['backend'] is None:
        if not (store.root/'settings.json').is_file():
            raise Error('setup_required','No Breeze backend configured.','Run hamr setup.')
        job['backend']=loadjson(store.root/'settings.json')
    cast_bound=full_cast.bind(store,job)
    quote_timing.bind(store,job)
    performance_bound=performance.bind(job['plan'],job['backend'],job['voice'],
                                      fallbacks=job.get('performance_fallbacks',()),voices=job.get('cast_voices'))
    if performance_bound:
        apply_reaction_omissions(job)
    continued_dialogue.bind(store,job)
    return performance_bound or cast_bound


def quote_retake(job,unit,voice=None):
    """Find the active input-only change for this exact recorded role and occurrence."""
    seed = unit.get('seed',42)
    for record in reversed(job.get('automatic_retakes',())):
        if (record.get('seed')!=seed or not any(field in record for field in speech_text.QUOTE_RETAKE_FIELDS)
                or record['identity']!=take_selection(unit) or not (variant:=speech_text.quote_variant(job,unit))):
            continue
        field,text = variant
        voice_sha = record.get(field)
        if not voice_sha:
            continue
        voice = full_cast.effective_voice(job,unit) if voice is None else voice
        if voice_sha==key(full_cast.voice_identity(voice)):
            return record,text
    return None


def counted_beat_retake(job,unit,voice=None):
    if (not unit.get('counted_beat_spans') or unit.get('performance')
            or continued_dialogue.selection(job,unit) or quote_timing.active(job,unit)):
        return None
    for record in reversed(job.get('automatic_retakes',())):
        if (record.get('seed')!=unit.get('seed',42) or not record.get(speech_text.COUNT_RETAKE_FIELD)
                or record['identity']!=take_selection(unit)):
            continue
        voice = full_cast.effective_voice(job,unit) if voice is None else voice
        if record[speech_text.COUNT_RETAKE_FIELD]==key(full_cast.voice_identity(voice)):
            sites = record.get('counted_beat_spans') or record['word_disagreement']['counted_beat_spans']
            if text:=speech_text.counted_beat_variant(unit,sites):
                return sites,text
    return None


def copula_retake(job,unit,voice=None):
    if (unit.get('performance') or continued_dialogue.selection(job,unit) or quote_timing.active(job,unit)
            or any(unit.get(flag) for flag in ('reaction','fragment_echo'))):
        return None
    for record in reversed(job.get('automatic_retakes',())):
        if (record.get('seed')!=unit.get('seed',42) or not record.get(speech_text.COPULA_RETAKE_FIELD)
                or record['identity']!=take_selection(unit)):
            continue
        voice = full_cast.effective_voice(job,unit) if voice is None else voice
        if record[speech_text.COPULA_RETAKE_FIELD]==key(full_cast.voice_identity(voice)):
            spans = record.get('copula_spans',())
            if text:=speech_text.copula_variant(unit,spans):
                return spans,text
    return None


def interface_rarity_retake(job,unit,voice=None):
    from .cast_displays import ROLE

    if (unit.get('cast',{}).get('speaker')!=ROLE
            or continued_dialogue.selection(job,unit) or quote_timing.active(job,unit)):
        return None
    for record in reversed(job.get('automatic_retakes',())):
        if (record.get('seed')!=unit.get('seed',42) or not record.get(speech_text.INTERFACE_RARITY_RETAKE_FIELD)
                or record['identity']!=take_selection(unit)):
            continue
        voice = full_cast.effective_voice(job,unit) if voice is None else voice
        if (record[speech_text.INTERFACE_RARITY_RETAKE_FIELD]==key(full_cast.voice_identity(voice))
                and (variant:=speech_text.interface_rarity_recovery(job,unit))
                and variant[0]==record.get('interface_rarity')):
            return variant
    return None


def planned_request(job,unit,voice):
    text,options = performance.request(unit)
    if text==unit['text']:
        if note:=speech_text.narrator_parenthesis(unit):
            text = note
        elif counted:=counted_beat_retake(job,unit,voice):
            _,text = counted
        elif attempt:=quote_retake(job,unit,voice):
            _,text = attempt
        elif copula:=copula_retake(job,unit,voice):
            _,text = copula
        elif rarity:=interface_rarity_retake(job,unit,voice):
            _,text = rarity
        else:
            for record in reversed(job.get('automatic_retakes',())):
                if (record.get('identity')==take_selection(unit)
                        and record.get('seed')==unit.get('seed',42)
                        and record.get(speech_text.PARENTHETICAL_RETAKE_FIELD)
                        and record[speech_text.PARENTHETICAL_RETAKE_FIELD]==key(full_cast.voice_identity(voice))):
                    text = speech_text.parenthetical_variant(unit,record.get('parenthetical_spans',())) or text
                    break
    return text,options


def clip_key(u,j):
    if audition:=passage_audition.selected(j,u):
        return audition['key']
    return speech_clip_key(u,j)


def speech_clip_key(u,j,*,dry=False):
    voice = full_cast.effective_voice(j,u)
    text,options=planned_request(j,u,voice)
    identity={'text':speech_text.clean(j,text),'language':u['language'],'voice':full_cast.voice_identity(voice) if 'cast' in u else voice,'backend':j['backend'],
              'seed':options['seed'],'split_chars':0,'max_new_tokens':1500,
              'cfg_scale':options.get('cfg_scale',1),'codec':'hoppou-s16le-24000',
              'receipt_revision':j.get('speech_contract',1)}
    if not dry and (treatment := electronic_treatment.identity(u)):
        identity['electronic_treatment'] = treatment
    if active:=performance.request_identity(u):identity['performance']=active
    if quote_timing.active(j,u):
        identity['quote_timing']=[u['quote_timing'],j['quote_timing_models']]
    if continuation:=continued_dialogue.selection(j,u):
        identity['continued_dialogue']=[continuation['binding'],continuation['side']]
        if fallback:=continuation.get('fallback'):
            identity['continued_dialogue'].append(fallback['binding'])
    if narration_context:=narration_retake.selection(j,u):
        identity['narration_context']=narration_context['binding']
    return key(identity)


def reaction_selection(unit,job):
    reaction = unit['reaction']
    return key([job['document']['source_sha256'],reaction['source'],reaction['speaker'],
                clip_key({**unit,'seed':42},job)])


def apply_reaction_omissions(job):
    records = {row['selection']:row for row in job.get('reaction_omissions',()) if not row.get('restored')}
    if not records:
        return
    omitted = []
    for unit in job['plan']['utterances']:
        if unit.get('reaction') and (selection:=reaction_selection(unit,job)) in records:
            row = records[selection]
            omitted.append({field:row[field] for field in ('selection','clip_key','pcm_sha256','actor','reason',
                                                          'matched_word_count','observer_sha256','automatic_retakes')}
                           | {'utterance':unit['id'], 'after':unit['reaction']['after'],
                              'kind':unit['reaction']['kind'],'source':unit['reaction']['source']})
    if omitted:
        from .cast_reactions import omit
        omit(job['plan'],omitted)


def verified_reaction_disagreement(store,job,unit,witness):
    from .qa import reading_identity

    clip = clip_key(unit,job)
    receipt = valid_take(store,job,unit,clip)
    reading = reading_identity(job,unit)
    listening = any(row['status']=='open' and (row['clip_key']==clip or row.get('reading_sha256')==reading)
                    for row in job.get('listening_findings',()))
    accepted = any(row['clip_key']==clip and row['pcm_sha256']==witness['pcm_sha256']
                   and row['source_sha256']==job['document']['source_sha256']
                   for row in job.get('audio_acceptances',()))
    if (not unit.get('reaction') or not receipt or witness['pcm_sha256']!=receipt['sha256']
            or listening or accepted):
        raise Error('qa_clip_changed','The reaction or its listening decision changed after speech checking.',
                    command(store.root,'resume',job['id']))
    return clip,receipt


def omit_reactions(store,jid,observations,*,expect_revision):
    """Commit corroborated omissions and leave original speech eligible for ordinary QA."""
    from .core import check_revision

    with store.lock():
        job = store.get(jid)
        check_revision(job,expect_revision)
        by_id = {unit['id']:unit for unit in job['plan']['utterances']}
        rows = job.setdefault('reaction_omissions',[])
        for uid,witness in observations:
            unit = by_id[uid]
            clip,receipt = verified_reaction_disagreement(store,job,unit,witness)
            rows.append({'selection':reaction_selection(unit,job),'unit':unit,'clip_key':clip,
                         'pcm_sha256':receipt['sha256'],'actor':unit['cast']['label'],
                         'reason':'corroborated_extra_speech','matched_word_count':len(witness['matched_words']),
                         'observer_sha256':witness['observer_sha256'],
                         'automatic_retakes':sum(r['identity']==take_selection(unit)
                                                for r in job.get('automatic_retakes',()))})
        apply_reaction_omissions(job)
        job.update(revision=job['revision']+1,status='queued',error=None,audio_review=[],
                   audio_gate_approved_plan=None,audio_gate_approved_takes=None)
        for uid,_ in observations:
            job['clips'].pop(uid,None)
        for field in ('metadata_repackage','progress','failed_take'):
            job.pop(field,None)
        writejson(store.path(job)/'plan.json',job['plan'])
        store.save(job)
        return job


def speak_text(engine,job,text,voice,options):
    text,options=speech_text.request(job,text,options)
    return engine.speech(text,voice,**options)


def speak(engine,unit,voice,job=None):
    text,options=planned_request(job or {},unit,voice)
    return speak_text(engine,job or {},text,voice,options)

MAX_CACHED_CLIP_RECEIPTS = 16_384


def valid_clip(store,k,*,voice_sha256=None,fresh=False):
    p=store.root/'clips'/k
    if p.is_symlink() or (os.name=='nt' and p.is_junction()): return None
    receipt_path, pcm = p/'receipt.json', p/'audio.pcm'
    cache = getattr(store,'clip_receipt_cache',None)
    try:
        for _ in range(2):
            stamp = regular_file_stamp(receipt_path), regular_file_stamp(pcm)
            if cache is not None and not fresh:
                cached = cache.get(k)
                if cached and cached[0]==stamp:
                    receipt = cached[1]
                    return deepcopy(receipt) if voice_sha256 is None or receipt.get('voice_sha256')==voice_sha256 else None
            if cache is not None:
                cache.pop(k,None)
            r=loadjson(receipt_path)
            if not isinstance(r,dict):return None
            if voice_sha256 is not None and r.get('voice_sha256')!=voice_sha256:return None
            import math
            if type(r.get('samples')) is not int or not 0<r['samples']<=RATE*125 or type(r.get('sample_rate')) is not int or r['sample_rate']!=RATE:return None
            if type(r.get('seconds')) not in (float,int) or not math.isfinite(r['seconds']) or abs(r['seconds']-r['samples']/RATE)>.001:return None
            if pcm.stat().st_size!=r['samples']*2 or filehash(pcm)!=r['sha256'] or r['key']!=k: return None
            if stamp!=(regular_file_stamp(receipt_path),regular_file_stamp(pcm)):
                # Linking a take into another review changes its metadata. Read
                # both files again and require a stable, matching pair.
                continue
            if cache is not None:
                # This is only a hint for repeated scans in the same process.
                if len(cache)>=MAX_CACHED_CLIP_RECEIPTS:
                    cache.pop(next(iter(cache)))
                cache[k] = stamp,deepcopy(r)
            return r
    except (OSError,ValueError,KeyError):
        return None
    return None


def valid_take(store,job,unit,clip,*,fresh=False):
    """Validate a current take against the cast voice required by the render plan."""
    fingerprint = (key(full_cast.voice_identity(full_cast.effective_voice(job,unit)))
                   if 'cast' in unit else None)
    receipt = valid_clip(store,clip,voice_sha256=fingerprint,fresh=fresh)
    if receipt and not electronic_treatment.matches(unit,receipt):
        return None
    if receipt and (audition:=passage_audition.selected(job,unit)) and audition['key']==clip:
        if receipt!=audition['receipt']:
            return None
    return receipt


def treated_from_dry(store, job, unit):
    """Derive the requested playback from an existing verified synthesis."""
    if not electronic_treatment.for_unit(unit):
        return None
    clip = speech_clip_key(unit,job,dry=True)
    voice = full_cast.voice_identity(full_cast.effective_voice(job,unit))
    receipt = valid_clip(store,clip,voice_sha256=key(voice),fresh=True)
    if (not receipt or receipt.get('backend_sha256')!=key(job['backend'])
            or any(k in receipt for k in ('electronic_effect','electronic_effect_revision','adopted_audition'))):
        return None
    request = receipt.get('request')
    if (not isinstance(request,dict) or receipt.get('request_sha256')!=key(request)
            or request.get('reference_audio_sha256')!=voice['reference_sha256']):
        return None
    try:
        pcm = (store.root/'clips'/clip/'audio.pcm').read_bytes()
    except OSError:
        return None
    if digest(pcm)!=receipt['sha256']:
        return None
    receipt.pop('key')
    receipt.update(raw_clip_key=clip,utterance_sha256=digest(unit['text'].encode()))
    return electronic_treatment.apply(unit,pcm,receipt)


def commit_clip(store, scratch, clip, data, receipt):
    destination = store.root/'clips'/clip
    if destination.exists():
        store.safe_remove(destination)
    stage = scratch/clip
    stage.mkdir()
    atomic(stage/'audio.pcm',data)
    writejson(stage/'receipt.json',{**receipt,'key':clip})
    syncdir(stage)
    fault('before_clip_rename')
    rename_new(stage,destination)
    fault('after_clip_rename')


def take_receipt_signature(receipts):
    return key(sorted({(r['key'],r['sha256'],r['samples']) for r in receipts}))


def take_signature(store,j):
    receipts=[]
    requests={clip_key(u,j):u for u in j['plan']['utterances']}
    for k,unit in requests.items():
        receipt=valid_take(store,j,unit,k)
        if not receipt:return None
        receipts.append(receipt)
    return take_receipt_signature(receipts)

def publication_manifest(path,j):
    if path.is_symlink(): return None
    try:
        m=loadjson(path/'manifest.json')
        required={'book.m4b','companion.json','companion.vtt','source.html','report.json',original_name(j['snapshot'],j.get('source_selection'))}
        if not isinstance(m,dict) or not isinstance(m.get('files'),dict) or not required<=set(m['files']):return None
        if m['job']==j['id'] and m['revision']==j['revision'] and m['plan_sha256']==j['plan']['plan_sha256']:
            return m
    except (OSError,ValueError,KeyError):
        return None
    return None


def verify_publication(path,j):
    manifest = publication_manifest(path,j)
    if manifest is None:
        return False
    try:
        for name,sha in manifest['files'].items():
            if Path(name).name!=name or (path/name).is_symlink() or filehash(path/name)!=sha: return False
        return True
    except (OSError,ValueError,KeyError): return False


def publication_report(path,j):
    """Read the current report using its manifest digest without rehashing the book."""
    manifest = publication_manifest(path,j)
    report = path/'report.json'
    if manifest is None or report.is_symlink():
        return None
    try:
        data = report.read_bytes()
        if digest(data) == manifest['files']['report.json']:
            result = json.loads(data)
            if isinstance(result,dict):
                return result
    except (OSError,ValueError):
        return None
    return None

def final_path(j): return Path(j['output_parent'])/(j['id']+f'-r{j["revision"]}')


def speech_check_pending(jid):
    return {'code':'speech_qa_pending',
            'message':'The narration is saved. Hamr will check it automatically before writing the audiobook. Listening to speech alerts is optional.',
            'action':f'Run hamr resume {jid} to check the saved audio and finish the book.'}


def checked_signature(job):
    """A completed current speech check permits export even with advisory findings."""
    from .speech_compare import POLICY

    for state in ('checked', 'approved'):
        prefix = 'audio_gate_' + state
        current = job.get(prefix+'_comparison_policy') == POLICY
        legacy = state=='approved' and job.get('speech_contract',1)<2
        if (current or legacy) and job.get(prefix+'_plan')==job['plan']['plan_sha256']:
            if signature:=job.get(prefix+'_takes'):
                return signature
    return None


def speech_check_status(job):
    if not job.get('audio_gate'):
        return 'not_required'
    if job.get('audio_gate_approved_plan')==job['plan']['plan_sha256'] and job.get('audio_gate_approved_takes'):
        return 'passed'
    if checked_signature(job):
        return 'checked_with_alerts'
    return 'pending'


def review_error(store,j):
    error=j['error']
    if needs_preparation(j) and error:
        return error
    code=(error or {}).get('code')
    jid=j['id']
    if code in ('speech_qa_review','listening_review') and not j['plan']['issues']:
        return {'code':'speech_qa_pending',
                'message':'Refresh the saved speech check. Listening is optional.',
                'action':command(store.root,'qa',jid,'--recheck')}
    if code=='source_review' or (code in (None,'speech_qa_pending') and j['plan']['issues']):
        return {'code':'source_review',
                'message':'Some source passages need to be resolved before Hamr can finish the audiobook.',
                'action':'Inspect the source passages and their repair IDs with this command.\n'
                         + command(store.root,'show',jid,'--content')}
    if code in (None,'speech_qa_pending'):
        from .checks_setup import configured, recovery
        error=speech_check_pending(jid)
        if not configured(store):
            error['action']=recovery(store, job=jid)
        else:
            error['action']='Run this command to check the saved audio and finish the book.\n' + command(store.root, 'resume', jid)
    return error


RENDER_PROGRESS_FILE = 'render-progress.json'


def render_progress(job_dir, job):
    """Read an advisory checkpoint from the current render attempt."""
    if job['status']=='rendering':
        path = job_dir/RENDER_PROGRESS_FILE
        try:
            regular_file_stamp(path)
            recorded = loadjson(path)
            if (recorded['job_updated']==job['updated']
                    and recorded['plan_sha256']==job['plan']['plan_sha256']
                    and isinstance(recorded['progress'],dict)):
                return recorded['progress']
        except (OSError,ValueError,KeyError,TypeError):
            pass
    return job.get('progress',{})


def checked_takes(store,j):
    units = j['plan']['utterances']
    take_by_utterance, checked = {}, {}
    if j.get('backend') and j.get('voice'):
        for unit in units:
            try:
                voice = full_cast.effective_voice(j,unit)
            except Error as exc:
                if exc.code!='cast_voice_missing':
                    raise
                continue
            if voice is None:
                continue
            take = clip_key(unit,j)
            take_by_utterance[unit['id']] = take
            if take not in checked:
                checked[take] = valid_take(store,j,unit,take)
    # Take directories are committed before position mappings and survive replanning.
    current_pcm = {k:receipt['sha256'] for k,receipt in checked.items() if receipt is not None}
    return take_by_utterance,current_pcm,checked


def created_summary(store,job,offer_displays):
    result = summary(store,job)
    if offer_displays and job['plan'].get('full_cast'):
        from . import cast_displays,cast_setup
        if cast_displays.review_examples(job['plan'],job['document']['blocks']):
            local = bool(cast_setup.active(store))
            method = 'with the configured text model' if local else 'for structured fields offline'
            result['display_review'] = {
                'reason':f'Recurring game notices may suit a separate voice. Preview {method} without changing the cast.',
                'mode':'local' if local else 'offline',
                'command':command(store.root,'cast','displays',job['id'],*(['--local'] if local else []))}
    return result


def summary(store,j):
    resume_command = command(store.root,'resume',j['id'])
    if j['status'] in ('rendering','assembling'):
        try:
            # Kernel locks disappear after a crash/reboot; stale PID-file contents do not matter.
            # Recheck under the actual writer lock so a starting worker cannot race this transition.
            with store.lock():
                current=store.get(j['id'])
                if current['status'] in ('rendering','assembling'):
                    current['progress']=render_progress(store.path(current),current)
                    current['progress'].pop('timing',None)
                    stamp=current['updated'];current['status']='paused'
                    current['error']={'code':'worker_interrupted','message':'The rendering worker stopped; committed takes are retained.','action':resume_command}
                    store.save_if_current(current,stamp)
                j=store.get(j['id'])
        except Error as e:
            if e.code!='busy':raise
    final=final_path(j)
    if j['status']=='ready' and not verify_publication(final,j):
        j['status']='failed'; j['error']={'code':'publication_corrupt','message':f'The published audiobook is missing or damaged at {final}.','action':'Choose another existing output directory and pass it with --output when resuming.'}
        if not store.save_if_current(j,j['updated']): return summary(store,store.get(j['id']))
    reviews=list(j['plan']['issues'])
    alerts=[]
    from .qa import planned_reviews
    reported_readings,unattached=planned_reviews(store,j)
    alerts.extend({'reason':'Unmapped planned reading: '+f['reason'],'sources':f['sources'],
                    'repair':command(store.root,'show',j['id'],'--content')} for f in unattached)
    locators={b['id']:b['locator'] for b in j['document']['blocks']}
    for r in j.get('audio_review',[]):
        locations=[{k:v for k,v in locators[bid].items() if k not in ('exact','rows')} for bid in r['sources'] if bid in locators]
        planned=r.get('kind')=='planned_reading' or r['utterance'] in reported_readings
        repair_command = (command(store.root,'show',j['id'],'--content') if planned
                          else command(store.root,'repair',j['id'],'--retake',r['utterance']))
        alerts.append({'utterance':r['utterance'],'location':locations,'reason':' '.join(r['flags']),'report':r['report'],'repair':repair_command,
                        **({'residual_word_edits':r['residual_word_edits']} if r.get('residual_word_edits') else {})})
    qa_progress=None
    try:
        recorded=loadjson(store.path(j)/'qa-progress.json')
        if (recorded['plan_sha256']==j['plan']['plan_sha256']
                and recorded.get('revision',j['revision'])==j['revision']):
            qa_progress={**recorded,'resume':resume_command}
    except (OSError,ValueError,KeyError): pass
    units = j['plan']['utterances']
    take_by_utterance,current_pcm,checked = checked_takes(store,j)
    total_unique_takes = len(checked) if len(take_by_utterance)==len(units) else None
    pipeline_progress=None
    try:
        recorded=loadjson(store.path(j)/'pipeline.json')
        current_pipeline = recorded['plan_sha256']==j['plan']['plan_sha256']
        if current_pipeline and j.get('audition_selections'):
            from .pipeline import binding

            current_pipeline = recorded.get('binding')==binding(j)
        if current_pipeline:
            pipeline_progress={k:v for k,v in recorded.items() if k in ('phase','observer_profile','updated','elapsed_seconds_this_run','new_takes_this_run','total_unique_takes','remaining_unique_takes','observed_unique_takes','source_locations','speech_locations','error')}
            observations=recorded.get('observed_pcm',{})
            if total_unique_takes is not None:
                pipeline_progress['total_unique_takes']=total_unique_takes
                pipeline_progress['remaining_unique_takes']=total_unique_takes-len(current_pcm)
            pipeline_progress['observed_unique_takes']=sum(observations.get(k)==sha for k,sha in current_pcm.items())
            pipeline_progress['historical_observed_unique_takes']=len(observations)
            if j['status']=='paused' and (j.get('error') or {}).get('code') in ('worker_interrupted','pipeline_interrupted') and recorded['phase']!='complete':
                pipeline_progress['last_recorded_phase']=recorded['phase'];pipeline_progress['phase']='interrupted'
            elif j['status'] in ('failed','cancelled'):
                # A crash may persist the job error before the next progress
                # checkpoint. Report its terminal state without altering that
                # older checkpoint or inferring whether OS cleanup has finished.
                phase='stopped' if j['status']=='failed' else 'cancelled'
                if recorded['phase']!=phase:pipeline_progress['last_recorded_phase']=recorded['phase']
                pipeline_progress['phase']=phase
                if (j.get('error') or {}).get('message'):pipeline_progress['error']=j['error']['message']
            pipeline_progress['automatic_retakes_used']=len(recorded.get('retakes',[]))
    except (OSError,ValueError,KeyError):pass
    error=review_error(store,j) if j['status']=='needs_review' else j['error']
    if error and error['code'] in ('worker_interrupted','pipeline_interrupted'):
        error={**error,'action':resume_command}
    elif error and error['code'] in ('speech_checks_required', 'asr_profile_unavailable'):
        from .checks_setup import configured, recovery
        if error['code']=='speech_checks_required' and configured(store):
            error={**error,'message':'The speech checker is now installed. Resume the saved book.',
                   'action':command(store.root, 'resume', j['id'])}
        else:
            profile='whisper' if error['code']=='asr_profile_unavailable' else None
            action=recovery(store, job=j['id'], profile=profile)
            if profile:
                action='Free memory and resume, or switch to the lower-memory checker.\n' + action
            error={**error,'action':action}
    metrics = {**j.get('metrics', {}), 'semantic_qa':speech_check_status(j)}
    result={'schema_version':1,'job':j['id'],'status':j['status'],'revision':j['revision'],'title':j.get('metadata_overrides',{}).get('title') or j['document']['title'],'source_sha256':j['document']['source_sha256'],'plan_sha256':j['plan']['plan_sha256'],'utterances':len(units),'verified_clips':len(current_pcm),'total_unique_takes':total_unique_takes,'needs_review':reviews,'listening_findings':j.get('listening_findings',[]),'error':error,'output':str(final) if j['status']=='ready' else None,'planned_output':str(final/'book.m4b'),'resume':resume_command,'metrics':metrics,'progress':render_progress(store.path(j),j),'qa_progress':qa_progress,'pipeline_progress':pipeline_progress,'failed_take':j.get('failed_take')}
    if alerts:
        result['speech_alerts']=alerts
    if j.get('audio_review'):
        jid=j['id']; rev=j['revision']
        first=[r['utterance'] for r in j['audio_review'][:3]]
        uid=first[0]
        result['speech_review']={'count':len(j['audio_review']),'command':command(store.root,'review',jid),
                                 'first_passages':first,
                                 'export':command(store.root,'excerpt',jid,'--start',uid,'--count','1',
                                                  '--output',f'hamr-review-{jid}-{uid}-r{rev}')}
    if 'full_cast' in j['plan']:
        from .cast_reference import casting_readiness
        result['casting']=casting_readiness(j['plan'],j)
        if result['casting']['count']:
            result['casting']['review']=command(store.root,'cast','review',j['id'],'--serve')
    result['mastering']=j.get('mastering','off')
    if fallback:=(j['plan'].get('full_cast') or {}).get('analysis_fallback'):
        action = fallback.get('action')
        if fallback['code'] in ('cast_analysis_setup','cast_analysis_changed'):
            action = command(store.root,'setup','--cast-analysis')
        elif fallback['code']=='cast_analysis_fit':
            action = command(store.root,'doctor')
        result['cast_analysis_fallback']={**fallback,'action':action}
    if j['status']=='ready' and (report:=publication_report(final,j)):
        control=report.get('mastering',{}).get('take_levels',{}).get('level_control')
        if isinstance(control,dict):
            unresolved=control.get('unresolved',[])
            result['mastering_checks']={'unresolved_delivery_regions':len(unresolved),
                'unresolved_passages':len({entry['utterance'] for entry in unresolved}),'report':str(final/'report.json')}
            if unresolved:
                result['mastering_checks']['preview']=command(store.root,'preview',j['id'],'--utterance',unresolved[0]['utterance'])
    if intake:=j.get('intake'):
        result['intake'] = {'state':intake['state'],'route':j['source_selection']['route']}
        if intake['state']=='pending' and intake.get('cast_analysis'):
            from .cast_analysis import saved_progress
            result['cast_progress'] = saved_progress(store.path(j)/'cast-analysis.json',j['document']['source_sha256'])
    if refresh:=j.get('cast_dossier_refresh'):
        from .cast_dossier_repair import saved_progress
        result['cast_dossier_refresh'] = {**refresh,'resume':resume_command}
        result['cast_progress'] = saved_progress(store,j)
    if cast_progress:=result.get('cast_progress'):
        if profile := (j.get('backend') or {}).get('profile'):
            cast_progress['breeze_profile'] = profile
    elif j['status'] in ('queued','paused','needs_review') and j['plan'].get('full_cast'):
        from .cast_reference import saved_progress
        if references:=saved_progress(store,j):
            result['actor_reference_progress'] = references
    if delivery:=performance.status(j):
        def selection(utterance):
            receipt = checked.get(take_by_utterance.get(utterance)) or {}
            return receipt.get('quote_timing',{}).get('selected')
        if timed := quote_timing.summarize(j,selection):
            delivery['timed_quotations'] = timed
        result['performance']=delivery
    if omissions:=j['plan'].get('reaction_omissions'):
        result['reaction_omissions']=omissions
    return result

def generate_takes(engine,j,todo,parallel):
    """Keep at most N requests in flight; the caller alone commits durable state."""
    def take(u,k):
        started=time.monotonic()
        for attempt in range(2):
            try:
                data,receipt=speak(engine,u,full_cast.effective_voice(j,u),j)
                receipt['request_wall_seconds']=time.monotonic()-started
                return data,receipt,attempt
            except Error as exc:
                if attempt or exc.code in ('speech_deadline','speech_input_limit','backend_timeout','generation_failed','device_unverified'): raise
    pool=ThreadPoolExecutor(max_workers=parallel); pending={}; remaining=iter(todo)
    def refill():
        while len(pending)<parallel:
            item=next(remaining,None)
            if item is None: break
            u,k=item; pending[pool.submit(take,u,k)]=item
    try:
        refill()
        while pending:
            completed,_=wait(pending,return_when=FIRST_COMPLETED)
            for future in completed:
                u,k=pending.pop(future)
                try: data,receipt,attempt=future.result()
                except Error:
                    j['failed_take']={'utterance':u['id'],'key':k,'seed':u.get('seed',42)}
                    raise
                yield u,k,data,receipt,attempt
            refill()
    except BaseException:
        # Stop owned streams before joining threads, including on terminal interruption.
        if hasattr(engine,'__exit__'): engine.__exit__(None,None,None)
        raise
    finally: pool.shutdown(wait=True,cancel_futures=True)


def take_timing(job, unit):
    if narration_retake.selection(job,unit):
        return 'narration_context'
    if continued_dialogue.selection(job,unit):
        return 'continued_dialogue'
    return 'quotation_timing' if quote_timing.active(job,unit) else None


def generate_with_timing(store, job, selected, parallel, engine_session, *, record_timing):
    if not any(take_timing(job,unit) for unit,_ in selected):
        context = engine_session.use(job['backend']) if engine_session else Engine(store,job['backend'])
        with context as engine:
            yield from generate_takes(engine,job,selected,parallel)
        return

    from . import asr_fluid, cuda_speech
    from .backend import ResidentEngineSession

    context = nullcontext(engine_session) if engine_session else ResidentEngineSession(store,factory=Engine)
    with context as session:
        resident_cuda = engine_session is not None and job['backend'].get('adapter')==cuda_speech.ADAPTER

        def prepare_timing_observers():
            # The timing observers run on the CPU. Use the book observer's
            # system RAM budget before sharing the resident CUDA session.
            if not resident_cuda or (asr_fluid.memory_available() or 0)<asr_fluid.BOOK_RAM_HEADROOM:
                session.release()

        def synthesize(text,options):
            try:
                with session.use(job['backend']) as engine:
                    take = speak_text(engine,job,text,full_cast.effective_voice(job,unit),options)
            except BaseException:
                session.release()
                raise
            prepare_timing_observers()
            return take

        for timed, units in groupby(selected,lambda item:take_timing(job,item[0])):
            if not timed:
                with session.use(job['backend']) as engine:
                    yield from generate_takes(engine,job,units,parallel)
                continue
            for unit,clip in units:
                started = time.monotonic()
                record_timing(timed,unit)
                prepare_timing_observers()
                try:
                    if timed in ('continued_dialogue','narration_context'):
                        renderer = narration_retake if timed=='narration_context' else continued_dialogue
                        option = renderer.selection(job,unit)
                        result = renderer.render(store,job,option,synthesize)
                        if result is None:
                            with session.use(job['backend']) as engine:
                                yield from generate_takes(engine,job,[(unit,clip)],parallel)
                            continue
                        data,receipt = result
                    else:
                        data,receipt = quote_timing.render(store,job,unit,clip,synthesize)
                except Error:
                    job['failed_take']={'utterance':unit['id'],'key':clip,'seed':unit.get('seed',42)}
                    raise
                receipt['request_wall_seconds']=time.monotonic()-started
                yield unit,clip,data,receipt,0


def preview_take(store, job, unit, clip):
    """Read the committed take or render it through the book's speech path."""
    audition = passage_audition.selected(job,unit)
    receipt = (passage_audition.restore(store,job,unit,audition) if audition
               else valid_take(store,job,unit,clip))
    if receipt:
        saved_clip = audition['key'] if audition else clip
        return (store.root/'clips'/saved_clip/'audio.pcm').read_bytes(),receipt,True
    if derived := treated_from_dry(store,job,unit):
        data,receipt = derived
        return data,receipt,False
    [(_,_,data,receipt,_)] = generate_with_timing(store,job,[(unit,clip)],1,None,record_timing=lambda *_:None)
    data,receipt = electronic_treatment.apply(unit,data,receipt)
    return data,receipt,False


def preview_binding(job, unit, clip):
    """Identify the source reading and voice used for a passage audition."""
    return {**passage_audition.scope(job,unit),'backend_sha256':key(job['backend']),'book_clip_key':clip}


RENDER_PROGRESS_INTERVAL = 10
RENDER_RATE_HISTORY_TAKES = 256
RENDER_RATE_MINIMUM_TAKES = 12


def _render_rate_history(progress,binding,remaining):
    rate = progress.get('synthesis_rate') if isinstance(progress,dict) else None
    if not isinstance(rate,dict) or rate.get('binding')!=binding:
        return 0,0.
    previous = rate.get('remaining_takes')
    count,seconds = rate.get('observed_takes'),rate.get('observed_seconds')
    if (type(previous) is not int or previous<remaining or type(count) is not int or count<=0
            or type(seconds) not in (float,int) or not math.isfinite(seconds) or seconds<=0):
        return 0,0.
    retained = min(count,RENDER_RATE_HISTORY_TAKES)
    return retained,seconds*(retained/count)


@job_scope
def render(store,jid,output=None,allow_synthesis=True,max_new_takes=None,engine_session=None,
           *, record_run_metrics=None):
    from .cast_reference import require_current_actors

    if max_new_takes is not None and (type(max_new_takes) is not int or not 1<=max_new_takes<=4096):
        raise Error('render_budget','Choose one to4096 new takes per render batch.')
    if needs_preparation(store.get(jid)):
        result = finish_intake(store,jid)
        if result['status']!='queued':
            return result
    with store.lock():
        j=store.get(jid)
        if j['status']=='cancelled': raise Error('cancelled','Job was cancelled.','Repair or create a new job to render it.')
        if output: j['output_parent']=str(Path(output).absolute())
        final=final_path(j)
        if verify_publication(final,j):
            if record_run_metrics:
                record_run_metrics(j)
            if j.get('audio_gate') and not checked_signature(j):
                j['status']='needs_review'; store.save(j); return summary(store,j)
            j['status']='ready'; j['error']=None; store.save(j); return summary(store,j)
        if final.exists(): raise Error('output_collision',f'An existing folder at {final} does not match this audiobook job.','Choose another existing output directory and pass it with --output when resuming.')
        if not j['voice']: raise Error('voice_required','Job requires one saved narrator.','Use hamr voice design/clone, then repair JOB --voice NAME.')
        if not passage_audition.preserves_plan(j):
            require_current_actors(j)
        if filehash(Path(j['snapshot']))!=j['document']['source_sha256']: raise Error('snapshot_changed','Immutable source snapshot has changed.')
        if not passage_audition.preserves_plan(j) and bind_speech(store,j):
            writejson(store.path(j)/'plan.json',j['plan'])
        previous_progress = render_progress(store.path(j),j)
        started=time.monotonic(); reused=0; rendered=0; retries=0
        j['status']='rendering'; j['error']=None; store.save(j)
        try:
            for dependency in ('ffmpeg','ffprobe'):
                if not shutil.which(dependency): raise Error('missing_dependency',f'Missing executable: {dependency}',f'Install {dependency} in user space and resume.')
            if not Path(j['output_parent']).is_dir(): raise Error('output_unavailable',f'Output directory is unavailable: {j["output_parent"]}','Create or reconnect that directory, then resume.')
            estimated_seconds=j['plan']['estimated_minutes']*60
            expected_clip_bytes=int(estimated_seconds*RATE*2*1.3)
            retained=sum(p.stat().st_size for k in j['clips'].values() if (p:=store.root/'clips'/k/'audio.pcm').is_file())
            if shutil.disk_usage(store.root).free<max(50*1024*1024,expected_clip_bytes-retained): raise Error('disk_space',f'Insufficient clip space at {store.root}.','Free space on the app-state filesystem, then resume.')
            if shutil.disk_usage(j['output_parent']).free<max(50*1024*1024,int(estimated_seconds*10000)): raise Error('disk_space',f'Insufficient output space at {j["output_parent"]}.','Free space on the output filesystem, then resume.')
            # Reap only app-owned attempt debris while no writer can race it.
            scratch=store.path(j)/'scratch'
            if scratch.exists(): store.safe_remove(scratch)
            scratch.mkdir()
            passage_audition.restore_job(store,j)
            todo={}; occurrences={}; checked={}
            for u in j['plan']['utterances']:
                k=clip_key(u,j); occurrences.setdefault(k,[]).append(u['id'])
                if k not in checked:
                    checked[k]=valid_take(store,j,u,k)
                    if checked[k] is None and (derived := treated_from_dry(store,j,u)):
                        data,receipt = derived
                        commit_clip(store,scratch,k,data,receipt)
                        checked[k] = receipt
                if checked[k]: j['clips'][u['id']]=k; reused+=1
                else: j['clips'].pop(u['id'],None); todo.setdefault(k,u)
            parallel=j['backend'].get('settings',{}).get('parallel',1)
            total = len(j['plan']['utterances'])
            backend_hash = key(j['backend'])
            binding = key([j['revision'],j['plan']['plan_sha256'],backend_hash,list(occurrences)])
            prior_count,prior_seconds = _render_rate_history(previous_progress,binding,len(todo))
            completed = reused

            def current_progress(elapsed):
                remaining = len(todo)-rendered
                count = prior_count+rendered
                seconds = prior_seconds+(elapsed if rendered else 0)
                eta = 0 if not remaining else None
                if remaining and count>=RENDER_RATE_MINIMUM_TAKES:
                    eta = seconds/count*remaining
                return {'completed_utterances':completed,'total_utterances':total,
                        'unique_takes_rendered_this_run':rendered,'reused_utterances':reused,
                        'elapsed_seconds':elapsed,'eta_seconds':eta,'parallel':parallel,
                        'synthesis_rate':{'binding':binding,'remaining_takes':remaining,
                                          'observed_takes':count,'observed_seconds':seconds}}

            j['progress'] = current_progress(time.monotonic()-started)
            store.save(j)
            next_checkpoint = time.monotonic() - started + RENDER_PROGRESS_INTERVAL
            timing_active = False

            def save_progress(progress):
                writejson(store.path(j)/RENDER_PROGRESS_FILE,{
                    'job_updated':j['updated'],'plan_sha256':j['plan']['plan_sha256'],
                    'progress':progress})

            def record_timing(stage, unit):
                nonlocal timing_active
                timing_active = True
                save_progress({**j['progress'],'elapsed_seconds':time.monotonic()-started,
                               'timing':{'stage':stage,'utterance':unit['id'],'started':time.time()}})

            if todo:
                if not allow_synthesis:
                    retry = command(store.root, 'resume', jid)
                    raise Error('synthesis_required', 'This resume skipped speech synthesis and some passages still need recordings.',
                                f"Run {retry} to render using the job's saved speech profile. Verified recordings are kept.")
                selected=list(todo.items())[:max_new_takes] if max_new_takes is not None else list(todo.items())
                for _,take in selected:
                    voice=full_cast.effective_voice(j,take)
                    request_text,options=planned_request(j,take,voice)
                    try:validate_request(speech_text.clean(j,request_text),voice,options.get('instruction'))
                    except Error:
                        j['failed_take']={'utterance':take['id'],'key':clip_key(take,j),'seed':take.get('seed',42)};raise
                with closing(generate_with_timing(
                        store,j,[(u,k) for k,u in selected],parallel,engine_session,
                        record_timing=record_timing)) as takes:
                    for u,k,data,receipt,attempt in takes:
                        retries+=attempt
                        selected_voice = full_cast.effective_voice(j,u)
                        fingerprint = full_cast.voice_identity(selected_voice) if 'cast' in u else selected_voice
                        receipt.update({'utterance_sha256':digest(u['text'].encode()),'backend_sha256':backend_hash,'voice_sha256':key(fingerprint),'attempts':attempt+1})
                        if electronic_treatment.for_unit(u):
                            output,treated = electronic_treatment.apply(u,data,receipt)
                            dry = speech_clip_key(u,j,dry=True)
                            saved = store.root/'clips'/dry
                            if not (saved.exists() or saved.is_symlink()):
                                commit_clip(store,scratch,dry,data,receipt)
                                treated['raw_clip_key'] = dry
                            data,receipt = output,treated
                        commit_clip(store,scratch,k,data,receipt)
                        if receipt.get('quote_timing'):
                            store.safe_remove(store.path(j)/'quote-timing'/k)
                        for uid in occurrences[k]: j['clips'][uid]=k
                        j.pop('failed_take',None); rendered+=1
                        elapsed=time.monotonic()-started
                        completed+=len(occurrences[k])
                        j['progress'] = current_progress(elapsed)
                        # Resume reattaches durable PCM from its exact take key.
                        # Stage changes and counters use the same small checkpoint.
                        if timing_active or elapsed >= next_checkpoint:
                            save_progress(j['progress'])
                            timing_active = False
                            next_checkpoint = time.monotonic() - started + RENDER_PROGRESS_INTERVAL
                        eta = j['progress']['eta_seconds']
                        estimate = f'; ETA {eta/60:.1f} min' if eta is not None else ' (estimating remaining time)'
                        print(f'{j["id"]}: verified {completed}/{total}{estimate}',file=__import__('sys').stderr,flush=True)
            j['metrics']={'wall_seconds_this_run':time.monotonic()-started,'clips_reused':reused,'clips_rendered':rendered,'retries':retries,'accepted_audio_seconds':sum(valid_clip(store,k)['seconds'] for k in j['clips'].values())}
            if max_new_takes is not None and rendered<len(todo):
                j['status']='paused';j['error']={'code':'render_batch_complete','message':'The selected speech batch is complete; verified takes are retained.','action':command(store.root,'resume',jid,'--max-new-takes',str(max_new_takes))}
                store.save(j)
                if scratch.exists():store.safe_remove(scratch)
                return summary(store,j)
            if j.get('audio_gate'):
                signature = checked_signature(j)
                if not signature or signature != take_signature(store,j):
                    j['status']='needs_review'
                    j['error']=speech_check_pending(jid)
                    store.save(j); return summary(store,j)
            if j['plan']['issues']:
                j['status']='needs_review'; store.save(j); return summary(store,j)
            j['status']='assembling'; store.save(j); publish(store,j,record_run_metrics=record_run_metrics)
            fault('before_ready_db'); j['status']='ready'; store.save(j); fault('after_ready_db')
            if scratch.exists(): store.safe_remove(scratch)
            return summary(store,j)
        except KeyboardInterrupt:
            j['status']='paused'; j['error']={'code':'interrupted','message':'Owned work stopped; verified clips are retained.','action':f'hamr resume {jid}'}; store.save(j); raise
        except (Error,OSError) as e:
            j['status']='failed'; j['error']={'code':getattr(e,'code','storage_or_io'),'message':getattr(e,'message',f'{getattr(e,"strerror",None) or "I/O failed"}: {getattr(e,"filename",None) or store.path(j)}'),'action':getattr(e,'action',f'Fix the filesystem problem, then run hamr resume {jid}.')} ; store.save(j)
            raise Error(j['error']['code'],j['error']['message'],j['error']['action']) from e


def timeline(utterances,receipts,edits=None):
    from .source_passages import chapter_label

    if len(utterances)!=len(receipts):
        raise ValueError('Every timeline entry needs one accepted take.')
    pos=0; rows=[]; chapters=[]
    chapter_key=None
    edits=edits or {}
    remaining=iter(receipts)
    for group in cast_mix.groups(utterances):
        u=group[0]
        occurrence=(u['chapter'],u.get('chapter_id'))
        if chapter_key!=occurrence:
            chapter_key=occurrence
            title,identity=occurrence
            chapter={'title':chapter_label(title),'start_sample':pos}
            if identity is not None:
                chapter['chapter_id']=identity
            chapters.append(chapter)
        group_end=pos
        for index,u in enumerate(group):
            r=next(remaining)
            edit=edits.get(u['id'],{})
            if 'pause_samples' in edit:
                u={**u,'pause_samples':edit['pause_samples'],'planned_pause_samples':u['pause_samples']}
            if index<len(group)-1 and u['pause_samples']:
                u={**u,'pause_samples':0,'planned_pause_samples':u.get('planned_pause_samples',u['pause_samples'])}
            take_start,take_end=mastering_continuity.sample_bounds(r['samples'],edit)
            delay=edit.get('mix_delay_samples',0)
            start=pos+delay
            end=start+take_end-take_start
            group_end=max(group_end,end)
            row={**u,'start_sample':start,'end_sample':end,'start':start/RATE,'end':end/RATE,'destination':'source.html#'+u['sources'][0]}
            if delay:
                row['mix_delay_samples']=delay
            if take_start or take_end!=r['samples']:
                row.update(take_start_sample=take_start,take_end_sample=take_end,take_samples=r['samples'])
            if 'mix_onset_samples' in edit:
                row['audible_onset_sample']=start+edit['mix_onset_samples']
            rows.append(row)
        pos=group_end+u['pause_samples']
    for i,c in enumerate(chapters): c['end_sample']=chapters[i+1]['start_sample'] if i+1<len(chapters) else pos
    return rows,chapters,pos

def escape_meta(s):
    if '\0' in s:raise Error('metadata_control','Metadata contains an unsupported null character.')
    return re.sub(r'([\\=;#\n])',lambda m:'\\'+m[1],s)

def publish(store,j,*,record_run_metrics=None):
    rejected_replies = {}
    for attempt in range(3):
        rejected = _publish(store,j,record_run_metrics=record_run_metrics,
                            rejected_replies=rejected_replies,force_reply_alignment=attempt==2)
        if not rejected:
            return
        for group,failure in rejected.items():
            rejected_replies.setdefault(group,[]).append(failure)
    raise Error('shared_reply_publication','Could not finish the audiobook with checked shared replies.')


def _publish(store,j,*,record_run_metrics,rejected_replies,force_reply_alignment):
    parent=Path(j['output_parent'])
    # Do not recreate a vanished destination mount/directory: require explicit existing parent.
    if not parent.is_dir(): raise Error('output_unavailable',f'Output directory is unavailable: {parent}','Create or reconnect that directory, then resume.')
    final=final_path(j); stage=parent/('.audiobook-'+j['id']+f'-r{j["revision"]}.partial')
    if stage.is_symlink(): raise Error('unsafe_path','Publication staging path is a symlink.')
    if stage.exists():
        try: marker=loadjson(stage/'owner.json')
        except (OSError,ValueError): raise Error('unowned_stage','Existing output staging directory lacks an ownership receipt.')
        if marker!={'job':j['id'],'revision':j['revision']}: raise Error('unowned_stage','Output staging directory belongs to another job.')
        # Only known leaf artifacts; never recursive deletion of destination-controlled contents.
        allowed={'owner.json','book.m4b','companion.json','companion.vtt','source.html','report.json','chapters.ffmeta','encode.log','manifest.json',original_name(j['snapshot'],j.get('source_selection'))}
        if any(p.name not in allowed or p.is_symlink() or not p.is_file() for p in stage.iterdir()): raise Error('unsafe_stage','Unexpected content in staging; move it aside before resuming.')
        for p in stage.iterdir(): p.unlink()
        stage.rmdir()
    stage.mkdir(mode=0o700); writejson(stage/'owner.json',{'job':j['id'],'revision':j['revision']})
    receipts=[valid_take(store,j,u,j['clips'][u['id']],fresh=True) for u in j['plan']['utterances']]
    if not receipts or any(r is None for r in receipts): raise Error('clips_missing','Verified clips are missing.','Resume to rerender missing takes.')
    from .installation import command
    from .media import tag_publication,verify_container,verify_audio_decode,packet_hash
    takes_sha256=take_receipt_signature(receipts)
    previous=j.get('metadata_repackage');previous_hash=None
    if previous and previous.get('takes_sha256')!=takes_sha256:
        if previous.get('require_copy'):
            raise Error('edition_changed', 'The recordings differ from the verified edition.')
        # The same reading plan can use new audio after an updated speech binding.
        previous=None
        j.pop('metadata_repackage',None)
    book=stage/'book.m4b'
    units=j['plan']['utterances']
    takes=[(store.root/'clips'/j['clips'][u['id']]/'audio.pcm',u['pause_samples']) for u in units]
    mode=j.get('mastering','off')
    master_report={'mode':mode}
    edits={}
    input_reading=None
    retry=command(store.root,'resume',j['id'],'--no-synthesis')
    disable=command(store.root,'repair',j['id'],'--mastering','off')
    recover=(f'Resolve the audio or storage error, then retry.\n{retry}\n'
             f'To make an edition with mastering off, run this command, then retry the resume command.\n{disable}')
    if previous:
        source=Path(previous['audio'])
        if filehash(source)!=previous['sha256'] or previous['plan_sha256']!=j['plan']['plan_sha256']:
            raise Error('repackage_source_changed','The previous publication changed; original PCM remains available.')
        if mode=='natural':
            prior_report=source.with_name('report.json')
            if filehash(prior_report)!=previous.get('report_sha256'):
                raise Error('repackage_source_changed','The previous mastering report changed.',
                            'Create a fresh edition with repair --mastering natural, then resume.')
            master_report=loadjson(prior_report)['mastering']
            edits=master_report.get('take_levels',{}).get('continuity',{}).get('edits',{})
    elif mode=='natural':
        try:
            input_reading,diagnostics,reused=mastering.analyze(
                store.path(j)/'mastering-analysis.json',j,takes,receipts,store=store,
                rejected_replies=rejected_replies,force_reply_alignment=force_reply_alignment)
        except Error as exc:
            raise Error(exc.code,exc.message+' Checked narration is retained.',recover) from exc
        edits=diagnostics.get('continuity',{}).get('edits',{})
        fault('after_mastering_analysis')
    if mode=='off':
        mastering_continuity.align_mixes(units,receipts,takes,edits)
    rows,chapters,total=timeline(units,receipts,edits)
    if 'full_cast' in j['plan']:
        for row,unit in zip(rows,units,strict=True):
            voice = full_cast.effective_voice(j,unit)
            # The reference may come from a volume that discloses a later identity.
            # Keep its original display name in the private binding only.
            name = (unit.get('cast', {}).get('label', 'Series actor')
                    if voice.get('origin') == 'series_actor' else voice['name'])
            row['voice'] = {'name':name,'fingerprint':key(full_cast.voice_identity(voice))}
    if shutil.disk_usage(parent).free<max(50*1024*1024,total*2//3+Path(j['snapshot']).stat().st_size):
        raise Error('disk_space','Insufficient space on output filesystem.','Free space at the selected output destination and resume.')
    chapter_metadata=';FFMETADATA1\ntitle='+escape_meta(j['document']['title']+(' — '+j['publication_label'] if j.get('publication_label') else ''))+'\nartist='+escape_meta(j['voice']['name'])+'\n'
    for c in chapters:
        chapter_metadata+=f'[CHAPTER]\nTIMEBASE=1/{RATE}\nSTART={c["start_sample"]}\nEND={c["end_sample"]}\ntitle={escape_meta(c["title"])}\n'
    atomic(stage/'chapters.ffmeta',chapter_metadata.encode()); fault('during_assembly')
    common=['ffmpeg','-v','error','-xerror','-nostdin','-y']
    metadata=['-f','ffmetadata','-i',str(stage/'chapters.ffmeta'),'-map','0:a:0',
              '-map_metadata','1','-map_chapters','1']
    output=['-movflags','+faststart+disable_chpl','-f','mp4',str(book)]
    encode_recovery=f'Check the destination storage and FFmpeg, then retry.\n{retry}'

    def encode(gain, bitrate=64):
        volume=['-af',f'volume={gain:.2f}dB:precision=double'] if gain else []
        if edits:
            pcm_input=mastering.FLOAT_INPUT
            audio=mastering_continuity.render(takes,units,edits)
        else:
            pcm_input=mastering.PCM_INPUT
            audio=mastering.rendered_pcm(takes)
        mastering.run_audio([*common,*pcm_input,*metadata,*volume,
                             '-ar',str(RATE),'-c:a','aac','-b:a',f'{bitrate}k',*output],
                            audio,error_code='encode_failed',message='AAC assembly failed.',action=encode_recovery)

    if previous:
        previous_hash=packet_hash(source)
        mastering.run_audio([*common,'-i',str(source),*metadata,'-c:a','copy',*output],
                            error_code='encode_failed',message='AAC stream copy failed.',action=encode_recovery)
        master_report['audio_stream_copy']=True
    elif input_reading is not None:
        try:
            recipe = mastering.BOOK
            reference = None
            if control:=diagnostics.get('level_control'):
                reference = control['nominal_speech_lufs']
                recipe = {**recipe,'target_lufs':control['policy']['ordinary_target_lufs'],
                          'max_boost_db':control['policy']['programme_max_boost_db']}
            attempts = []
            for bitrate in (64,96,128):
                mastered = mastering.encode_checked(book,input_reading,recipe,
                    lambda gain:encode(gain,bitrate),gain_reference_lufs=reference,fast_decoded_meter=True)
                if control:
                    from .mastering_levels import verify_decoded

                    try:
                        mastered['decoded_speech_levels'] = verify_decoded(
                            book,rows,edits,mastered['applied_gain_db'],takes)
                    except Error as exc:
                        if exc.code!='mastering_level_drift' or bitrate==128:
                            raise
                        attempts.append({'bitrate_kbps':bitrate,'code':exc.code,'message':exc.message})
                        continue
                master_report.update(mastered,meter=diagnostics['programme_meter'],aac_bitrate_kbps=bitrate,
                                     analysis_cache_reused=reused,take_levels=diagnostics)
                if attempts:
                    master_report['rejected_aac_attempts'] = attempts
                break
            if checks:=diagnostics.get('shared_reply_timing'):
                from .mastering_shared import verify_decoded
                if rejected:=verify_decoded(store,j,book,rows,checks):
                    return rejected
        except Error as exc:
            if exc.code=='mastering_mix_missing':
                recover = f'Check the shared reply in the mix, then rebuild from the saved takes.\n{retry}'
            raise Error(exc.code,exc.message+' Checked narration is retained.',recover) from exc
    else:
        encode(0)
    metadata_receipt=tag_publication(book,j)
    metadata_receipt['audio_stream_copy']=bool(previous)
    if previous_hash and metadata_receipt['audio_packet_sha256']!=previous_hash:raise Error('repackage_audio_changed','Metadata-only remux changed audio packets.')
    try:
        probe=verify_container(book,chapters,total)
        decoded_audio=verify_audio_decode(book,total,probe=probe)
    except Error as exc:
        raise Error(exc.code,exc.message+' Checked narration is retained.',
                    f'Rebuild and check the output from the saved speech.\n{retry}') from exc
    actual=float(probe['format']['duration'])
    original=original_name(j['snapshot'],j.get('source_selection'))
    copy_snapshot(Path(j['snapshot']),stage/original)
    if filehash(stage/original)!=j['document']['source_sha256']: raise Error('source_copy','Publication source copy differs from the immutable input.')
    source_links=[{'source_block':b['id'],**link} for b in j['document']['blocks'] for link in b.get('links',[]) if link.get('destinations')]
    source_kind = (j.get('source_selection') or {}).get('kind','file')
    if source_kind=='file':
        source_kind = j['document'].get('metadata',{}).get('source_archive_kind','file')
    block_locations = {b['id']:b['locator'].get('location_id') or b['id'] for b in j['document']['blocks']}
    source_locations = {block_locations[b['id']]:{**b['locator'],'location_id':block_locations[b['id']]}
                        for b in j['document']['blocks']}
    for block in j['document']['blocks']:
        for fragment in block['locator'].get('source_fragments',()):
            if source_block:=fragment.get('source_block'):
                location = fragment.get('location_id') or source_block
                source_locations.setdefault(location,{**fragment,'location_id':location})
                block_locations.setdefault(source_block,location)
    resources = j['document'].get('metadata',{}).get('source_resources',())
    source_locations.update((resource['location_id'],resource) for resource in resources)
    aliases = {block_id:location for block_id,location in block_locations.items() if block_id!=location}
    writejson(stage/'companion.json',{'schema_version':1,'original_source':original,'source_sha256':j['document']['source_sha256'],'plan_sha256':j['plan']['plan_sha256'],'sample_rate':RATE,'samples':total,'chapters':chapters,'segments':rows,'decisions':j['plan']['decisions'],'source_inventory':j['document']['inventory'],'source_metadata':j['document'].get('metadata',{}),'source_links':source_links,
        'source_kind':source_kind,'source_locations':source_locations,
        **({'reaction_omissions':j['plan']['reaction_omissions']} if 'reaction_omissions' in j['plan'] else {}),
        **({'full_cast':{field:value for field,value in j['plan']['full_cast'].items() if field not in ('dossiers','evidence_retrieval','actor_bindings')}}
           if 'full_cast' in j['plan'] else {}),
        **({'source_block_locations':aliases} if aliases else {})})
    def ts(sec):
        ms=round(sec*1000); return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}'
    def caption(row):
        if reaction:=row.get('reaction'):
            action = f': {reaction["kind"].replace("_", " ")}' if 'marker' in reaction else ' laughs'
            return f'[{row["cast"]["label"]}{action}]'
        return row['text']
    shared_bounds = {}
    for row in rows:
        if (group := row.get(cast_mix.GROUP)) and row['cast'].get('shared_dialogue'):
            first,last = shared_bounds.get(group,(row['start'],row['end']))
            shared_bounds[group] = (min(first,row['start']),max(last,row['end']))
    def timestamps(row):
        start,end = shared_bounds.get(row.get(cast_mix.GROUP),(row['start'],row['end']))
        return f'{ts(start)} --> {ts(end)}'
    vtt='WEBVTT\n\n'+'\n\n'.join(
        f'{r["id"]}\n{timestamps(r)}\n'
        f'{html.escape(caption(r),quote=False)}\n{r["destination"]}'
        for r in rows if not ('shared_take_of' in r and cast_mix.GROUP in r))+'\n'
    atomic(stage/'companion.vtt',vtt.encode())
    first_by_source = {}
    for row in rows:
        for block in row['sources']:
            first_by_source[block] = min(first_by_source.get(block,row['start']),row['start'])
    pointers={};context_time=0
    for b in j['document']['blocks']:
        context_time=first_by_source.get(b['id'],context_time)
        pointers[b['id']]=context_time
    decisions_by_id={d['block']:d for d in j['plan']['decisions']}
    inline_event_readings={}
    for row in rows:
        active=row.get('performance',{})
        if active.get('event',{}).get('position')=='within':
            for evidence in active.get('evidence',()):
                if evidence['kind']=='authored_sentence_boundary':
                    inline_event_readings[evidence.get('block',row['sources'][0])]=row['text']
    source='<!doctype html><meta charset="utf-8"><title>Timed source companion</title><h1>'+html.escape(j['document']['title'])+'</h1><p><a href="'+original+'">Open original source</a></p><audio controls src="book.m4b"></audio>'
    if j['document']['format']=='pdf':source+='<p>Scanned text can contain reading errors. Open the original page to check a number, table or diagram.</p>'
    for b in j['document']['blocks']:
        location_id = block_locations[b['id']]
        locator = source_locations[location_id]
        page = locator.get('page')
        member = locator.get('inner_member',{}).get('member') or locator.get('member') or locator.get('path')
        labels = [f'Page {page}'] if type(page) is int and page>0 else []
        if type(slide:=locator.get('slide')) is int and slide>0:
            labels.append(f'Slide {slide}')
        if member:
            labels.append(member)
        if locator.get('json_path') and locator.get('element'):
            labels.append(locator['element'])
        original_link = original
        if labels and source_kind=='file' and Path(original).suffix.lower()=='.pdf' and type(page) is int and page>0:
            original_link += f'#page={page}'
        description = html.escape(' · '.join(labels) or 'Original source')
        source+=f'<section id="{b["id"]}"><h2>{html.escape(b["chapter"])}</h2>'
        source+=f'<p><a href="{html.escape(original_link,quote=True)}">{description}</a> · Source location <code>{html.escape(location_id)}</code></p>'
        source+=f'<a href="book.m4b#t={pointers[b["id"]]:.3f}">Listen near {ts(pointers[b["id"]])}</a><p>{html.escape(dumps(locator))}</p><pre style="white-space:pre-wrap">{html.escape(locator.get("exact",b["source"]))}</pre>'
        if b.get('issue'):source+='<p>Source review. '+html.escape(b['issue'])+'</p>'
        for link in b.get('links',[]):
            for destination in link.get('destinations',[]):
                source+='<p><a href="'+html.escape(destination,quote=True)+'">'+html.escape(link.get('label') or ('Note' if link.get('kind')=='note' else 'Linked source'))+'</a></p>'
        for link in source_links:
            if 'source.html#'+b['id'] in link['destinations']:
                source+='<p><a href="#'+link['source_block']+'">Back to referring passage</a></p>'
        decision=decisions_by_id[b['id']]
        if b['id'] in inline_event_readings:
            source+='<details><summary>Spoken words in this passage</summary><pre style="white-space:pre-wrap">'+html.escape(inline_event_readings[b['id']])+'</pre></details>'
        elif j['document']['format']=='pdf' and decision['action']=='speak' and ' '.join(decision['spoken'].split())!=' '.join(b['source'].split()):
            source+='<details><summary>Reading used in the audiobook</summary><pre style="white-space:pre-wrap">'+html.escape(decision['spoken'])+'</pre><p>'+html.escape(decision['reason'])+'</p></details>'
        source+='</section>'
    variants = [item for item in j['document']['inventory']
                if isinstance(item,dict) and item.get('kind')=='text_variant']
    if variants:
        source+='<h2>Text variants</h2>'
        for variant in variants:
            label = html.escape(variant['source_file']+' · line '+str(variant['lines'][0]))
            source+=f'<details><summary>{label}</summary><ul>'
            for reading in variant['readings']:
                qualifier = 'Read in this edition' if reading['selected'] else 'Alternate reading'
                labels = [qualifier,' '.join(reading.get('witnesses',())),reading.get('expression')]
                detail = html.escape(' · '.join(filter(None,labels)))
                value = html.escape(reading['text'])
                source+=f'<li><strong>{detail}</strong> {value}</li>'
            source+='</ul></details>'
    if resources:
        source+='<h2>Original source resources</h2><ul>'
        for resource in resources:
            ident = html.escape(resource['location_id'],quote=True)
            member = resource.get('resource_label') or resource.get('inner_member',{}).get('member') or resource['member']
            source+=f'<li id="resource-{ident}">{html.escape(member)} · Source location <code>{ident}</code></li>'
        source+='</ul>'
    atomic(stage/'source.html',source.encode())
    if record_run_metrics:
        record_run_metrics(j)
    metrics = {**j['metrics'], 'semantic_qa':speech_check_status(j)}
    qa_message = {
        'passed': 'Container and required offline speech checks passed.',
        'checked_with_alerts': 'Container checks passed. Speech checks completed with optional listening alerts.',
        'not_required': 'Container checks passed. Offline speech checking was not required for this publication.',
    }[metrics['semantic_qa']]
    timing = [{'utterance':unit['id'],**receipt['quote_timing']}
              for unit,receipt in zip(units,receipts,strict=True) if receipt.get('quote_timing')]
    continued = [{'utterance':unit['id'],**receipt['continued_dialogue']}
                 for unit,receipt in zip(units,receipts,strict=True) if receipt.get('continued_dialogue')]
    contextual_retakes = [{'utterance':unit['id'],**receipt['narration_context']}
                          for unit,receipt in zip(units,receipts,strict=True) if receipt.get('narration_context')]
    auditions = [{'utterance':unit['id'],'clip_key':receipt['key'],**receipt['adopted_audition']}
                 for unit,receipt in zip(units,receipts,strict=True) if receipt.get('adopted_audition')]
    treatments = [{'utterance':unit['id'],'clip_key':receipt['key'],'pcm_sha256':receipt['sha256'],
                   'raw_pcm_sha256':receipt['raw_pcm_sha256'],**treatment}
                  for unit,receipt in zip(units,receipts,strict=True)
                  if (treatment := electronic_treatment.identity(unit))]
    eligible = {row['binding'] for row in j.get('continued_dialogue',{}).get('units',{}).values()}
    echoes = [{'utterance':unit['id'],**unit['fragment_echo']}
               for unit in units if unit.get('fragment_echo')]
    quote_retakes = {}
    for unit in units:
        if attempt:=quote_retake(j,unit):
            record,_ = attempt
            name = 'narrated_repeat_retakes' if 'narrated_repeat_voice_sha256' in record else 'actor_quote_retakes'
            quote_retakes.setdefault(name,[]).append({'utterance':unit['id'],'seed':record['seed'],
                                                      'reasons':record['reasons']})
    writejson(stage/'report.json',{'schema_version':1,'job':j['id'],'revision':j['revision'],'metrics':metrics,'warnings':j['plan']['warnings']+metadata_receipt['warnings'],'issues':j['plan']['issues'],'qa':qa_message,'backend':j['backend'],'voice':{k:v for k,v in j['voice'].items() if k!='transcript'},'publication_metadata':metadata_receipt,'mastering':master_report,'container_duration':actual,'decoded_audio':decoded_audio,'pcm_samples':total,'created':time.time(),
                                  **({'quote_timing':timing} if timing else {}),
                                  **({'continued_dialogue':{'eligible_turns':len(eligible),'fragments':continued}}
                                     if eligible else {}),
                                  **({'narration_context_retakes':contextual_retakes} if contextual_retakes else {}),
                                  **({'adopted_auditions':auditions} if auditions else {}),
                                  **({'electronic_treatments':treatments} if treatments else {}),
                                  **({'fragment_echoes':echoes} if echoes else {}),
                                  **quote_retakes})
    (stage/'chapters.ffmeta').unlink()
    files={p.name:filehash(p) for p in stage.iterdir() if p.name!='owner.json'}
    writejson(stage/'manifest.json',{'schema_version':1,'job':j['id'],'revision':j['revision'],'plan_sha256':j['plan']['plan_sha256'],'source_sha256':j['document']['source_sha256'],'takes_sha256':takes_sha256,'files':files})
    for p in stage.iterdir():
        syncfile(p)
    syncdir(stage); fault('before_publish_rename'); rename_new(stage,final); fault('after_publish_rename')
    if not verify_publication(final,j): raise Error('publication_validation','Published directory failed checksum validation.')


def take_selection(u, *, scoped=True):
    identity={'text':u['text'],'sources':u['sources']}
    cast=u.get('cast',{})
    if scoped and u.get('source_parts'):
        identity['source_parts']=u['source_parts']
        if cast:
            identity['speaker']=cast['speaker']
    elif scoped and (parts:=cast.get('reading_parts') or u.get('reading_parts')):
        identity['reading_parts']=parts
    if cast.get('shared_dialogue'):
        identity['shared_speaker']=cast['speaker']
    if active:=performance.request_identity(u):identity['performance']=active
    if timing:=u.get('quote_timing'):identity['quote_timing']=timing
    if echo:=u.get('fragment_echo'):identity['fragment_echo']=echo
    return key(identity)


def rebase_take(u, mapping):
    rebased = {**u, 'sources':[mapping[bid] for bid in u['sources']]}
    for field in ('source_parts','reading_parts'):
        if field in u:
            rebased[field]=[{**part,'block':mapping[part['block']]} for part in u[field]]
    if parts := u.get('cast',{}).get('reading_parts'):
        rebased['cast'] = {**u['cast'], 'reading_parts':[
            {**part,'block':mapping[part['block']]} for part in parts]}
    return rebased


def legacy_take_map(old_units, new_plan, mapping, old_decisions):
    """Migrate positional decisions only across demonstrably unchanged readings."""
    from collections import defaultdict

    before = {row['block']:row for row in old_decisions}
    after = {row['block']:row for row in new_plan['decisions']}
    def unchanged(block):
        previous = before.get(block)
        current = after.get(mapping.get(block) if mapping is not None else block)
        return previous and current and all(previous.get(field)==current.get(field)
            for field in ('source','spoken','spoken_prefix'))

    def group(unit):
        cast = unit.get('cast',{})
        return take_selection(unit,scoped=False),cast.get('speaker')

    original, current = defaultdict(list), defaultdict(list)
    for unit in old_units:
        if all(unchanged(block) for block in unit['sources']):
            original[group(rebase_take(unit,mapping) if mapping is not None else unit)].append(unit)
    for unit in new_plan['utterances']:
        current[group(unit)].append(unit)
    destinations = {}
    for identity,rows in original.items():
        if len(rows)!=len(current[identity]):
            continue
        for old,new in zip(rows,current[identity]):
            prior = rebase_take(old,mapping) if mapping is not None else old
            if parts := prior.get('cast',{}).get('reading_parts'):
                if parts!=new.get('cast',{}).get('reading_parts'):
                    continue
            destinations[old['id']] = new
    return destinations


def automatic_take_selections(job):
    history = job.get('automatic_retakes',())
    selections = job.get('retakes',{})
    # Older jobs recorded the origin without the seed. A job with only
    # automatic retakes, or an attempt at its current revision, proves origin.
    automatic_only = len(history)==sum(edit['kind']=='retake' for edit in job['repairs'])
    return {entry['identity'] for entry in history
            if ('seed' in entry and entry['seed']==selections.get(entry['identity'])
                or 'seed' not in entry and (automatic_only or entry.get('revision')==job['revision']))}


def previous_edition(j):
    old_output, old_plan = final_path(j), j["plan"]["plan_sha256"]
    previous=None
    if verify_publication(old_output,j):
        manifest=loadjson(old_output/'manifest.json')
        signature=manifest.get('takes_sha256')
        if not signature:
            signature=j.get('audio_gate_approved_takes') if j.get('audio_gate_approved_plan')==old_plan else None
        if signature:
            previous={'audio':str(old_output/'book.m4b'),'sha256':manifest['files']['book.m4b'],
                      'plan_sha256':old_plan,'takes_sha256':signature}
    return previous


@job_scope
def apply_publication(store, jid, revision, update, credit=None, *, expected_status):
    """Only a verified stream copy may replace a ready edition in Studio."""
    from .core import check_revision
    from .media import artwork, merge_overrides

    with store.lock('pipeline'), store.lock():
        job = store.get(jid)
        check_revision(job, revision)
        if (job['status'] != expected_status or job['status'] not in ('queued','ready','paused','needs_review')
                or needs_preparation(job)):
            raise Error('edition_busy', 'The job changed or is busy. Refresh before applying details.')
        job['metadata_overrides'] = merge_overrides(job.get('metadata_overrides',{}), update)
        if 'cover' in update:
            job.pop('cover_credit',None)
            if (update['cover'] or '').startswith('art-'):
                artwork(store.path(job), update['cover'])
                job['cover_credit'] = credit
        if job['status']=='ready':
            previous = previous_edition(job)
            if (not previous or not job.get('clips') or
                    job.get('audio_gate') and checked_signature(job)!=previous['takes_sha256']):
                raise Error('edition_changed', 'Verify the previous edition and its speech checks before repackaging.')
            if job.get('mastering')=='natural':
                previous['report_sha256']=loadjson(final_path(job)/'manifest.json')['files']['report.json']
            job['metadata_repackage'] = dict(previous, require_copy=True)
            job['revision'] += 1
            if final_path(job).exists():
                raise Error('output_collision', 'The next edition folder is already in use.')
            publish(store, job)
            job.pop('metadata_repackage')
        else:
            job['revision'] += 1
        store.save(job)
        return {'revision':job['revision'], 'status':job['status']}


@job_scope
def repair(store,jid,alias=None,block_id=None,text=None,voice=None,retake=None,reimport=False,upgrade_rules=False,document_policy=None,metadata=None,chapters=None,*,expect_revision=None,context=None,context_review=None,context_reviewer=None,automatic=None,performance_mode=None,mastering_mode=None,cast_policy=None,cast_preview=False,expected_cast_preview=None,cast_operation=None,_dossier_refresh_from=None,references=None):
    with store.lock():
        from .core import check_revision
        j=store.get(jid)
        check_revision(j,expect_revision)
        display_review = isinstance(cast_policy,dict) and 'display_review' in cast_policy
        if display_review:
            cast_policy = dict(cast_policy)
            review = cast_policy.pop('display_review')
            if (not isinstance(review,dict) or review.get('job')!=j['id']
                    or review.get('revision')!=j['revision'] or not isinstance(review.get('preview_sha256'),str)):
                raise Error('cast_display_review','Use the reviewed recipe on its original job and revision.')
            expected_cast_preview = review['preview_sha256']
        if _dossier_refresh_from is not None and j['updated']!=_dossier_refresh_from:
            raise Error('pipeline_plan_changed','The saved cast changed during dossier repair.')
        recast = cast_operation is not None and cast_operation.get('action')=='recast'
        voice_only = recast or (_dossier_refresh_from is not None
                                and j.get('cast_dossier_refresh',{}).get('voice_only'))
        if cast_preview or expected_cast_preview is not None:
            from copy import deepcopy
            cast_before=deepcopy(j)
        from .qa import bind_legacy_findings, planned_reviews
        bind_legacy_findings(j)
        doc=document(j); aliases=dict(j['plan']['aliases'])
        old_plan=j['plan']['plan_sha256'];old_voice=j['voice'];old_output=final_path(j)
        pinned_directions={u['performance_candidate']['id']:u for u in j['plan']['utterances']
                           if 'performance_state' in u}
        prior_cast_references = ({cid:full_cast.voice_identity(full_cast.effective_voice(j,u))
                                  for cid,u in pinned_directions.items()}
                                 if cast_policy is not None else {})
        takes=j.get('retakes',{});rebased_takes={};rebased_automatic={}
        # Before source coordinates, the saved selection could be a reading
        # offset (cast) or one key shared by every textual repetition (solo).
        prior_decisions = j['plan']['decisions']
        legacy_units = [u for u in j['plan']['utterances']
                        if 'cast' in u and 'reading_parts' not in u['cast']
                        or upgrade_rules and not u.get('source_parts')]
        legacy_keys = {u['id']:take_selection(u) for u in legacy_units}
        legacy_identities = set(legacy_keys.values())
        mapping = None
        legacy_target = None
        retake_record = None
        target=None
        restore_reaction=None
        blocked_reading=None
        if retake:
            target=next((u for u in j['plan']['utterances'] if u['id']==retake),None)
            if target is None and automatic is None:
                saved=next((r for r in j['plan'].get('reaction_omissions',()) if r['utterance']==retake),None)
                if saved:
                    restore_reaction=next(r for r in j['reaction_omissions']
                                          if r['selection']==saved['selection'] and not r.get('restored'))
                    target=restore_reaction['unit']
            if target is None: raise Error('unknown_utterance','Retake ID does not belong to this approved plan.')
            if retake in legacy_keys:
                legacy_target = target
            planned,_=planned_reviews(store,j)
            blocked_reading=planned.get(retake,[])
        previous=previous_edition(j)
        if mastering_mode is not None:
            if mastering_mode not in mastering.MODES:
                raise Error('mastering_mode', 'Choose natural or off for mastering.')
            j['mastering']=mastering_mode
            j['mastering_contract']=3
        if metadata is not None:
            from .media import merge_overrides
            j['metadata_overrides']=merge_overrides(j.get('metadata_overrides',{}),metadata)
        if reimport:
            previous_doc = doc
            if selection:=j.get('source_selection'):
                from .intake import inspect_saved
                fresh = inspect_saved(Path(j['snapshot']),selection,store.root/'extractions',
                                      title=Path(j['source_name']).stem)
            else:
                fresh = cached_inspect(Path(j['snapshot']),store.root/'extractions')
            if fresh.source_sha256!=previous_doc.source_sha256: raise Error('snapshot_changed','Reimport source identity differs from the saved revision.')
            from .source_rebase import rebase
            selected={take_selection(u):u for u in j['plan']['utterances'] if take_selection(u) in takes}
            automatic_selections=automatic_take_selections(j)
            retained={bid for identity,unit in selected.items() if identity not in automatic_selections for bid in unit['sources']}
            optional={bid for identity,unit in selected.items() if identity in automatic_selections for bid in unit['sources']}
            for unit in pinned_directions.values():
                optional.update(performance.source_blocks(unit['performance_candidate']['source']))
            for entry in j.get('performance_fallbacks',()):
                if not entry.get('retired_after_reimport'):
                    optional.update(performance.source_blocks(entry['source']))
            stored_cast = None if cast_policy is not None else j['plan']['policy'].get('full_cast')
            displayed = {}
            if isinstance(stored_cast,dict):
                retained.update(span['block'] for span in stored_cast.get('spans',[]))
                displayed = {role:settings for role,settings in stored_cast.get('roles',{}).items()
                             if isinstance(settings,dict) and 'displayed_spans' in settings}
                retained.update(span['block'] for settings in displayed.values()
                                for span in settings['displayed_spans'])
            if target:retained.update(target['sources'])
            findings=[f for f in j.get('listening_findings',()) if f['status']=='open' and f.get('source_parts')]
            retained.update(p['block'] for f in findings for p in f['source_parts'])
            stored=None if document_policy is not None else j['plan']['policy'].get('document')
            j['repairs'],rebased_policy,mapping=rebase(previous_doc,fresh,j['repairs'],stored,
                                                      retain_sources=retained,optional_sources=optional)
            for finding in findings:
                finding['source_parts']=[{**part,'block':mapping[part['block']]} for part in finding['source_parts']]
                finding['sources']=[mapping.get(bid,bid) for bid in finding['sources']]
            for original,unit in selected.items():
                seed=takes.pop(original)
                if not all(bid in mapping for bid in unit['sources']):
                    continue
                if original in legacy_identities:
                    takes[original] = seed  # Migrated by occurrence after the new plan is available.
                    continue
                replacement=take_selection(rebase_take(unit,mapping))
                if original in automatic_selections:
                    rebased_automatic[replacement]=seed
                else:
                    rebased_takes[replacement]=seed
            if target:target=rebase_take(target,mapping)
            pinned_directions=performance.rebase(pinned_directions,mapping,j.get('performance_fallbacks',()),fresh.source_sha256)
            for record in j.get('automatic_retakes',[]):
                if (record.get('sources') and record['identity'] not in legacy_identities
                        and all(bid in mapping for bid in record['sources'])):
                    rebased=rebase_take(record,mapping)
                    record.update(rebased,identity=take_selection(rebased))
            if stored is not None:j['plan']['policy']={**j['plan']['policy'],'document':rebased_policy}
            if isinstance(stored_cast,dict) and ('spans' in stored_cast or displayed):
                rebased_cast = dict(stored_cast)
                if 'spans' in stored_cast:
                    rebased_cast['spans'] = [{**span,'block':mapping[span['block']]} for span in stored_cast['spans']]
                if displayed:
                    rebased_cast['roles'] = {**stored_cast['roles'],**{
                        role:{**settings,'displayed_spans':[
                            {**span,'block':mapping[span['block']]} for span in settings['displayed_spans']]}
                        for role,settings in displayed.items()}}
                j['plan']['policy'] = {**j['plan']['policy'],'full_cast':rebased_cast}
            doc=fresh; j['repairs'].append({'kind':'reimport','import_revision':IMPORT_REVISION,'source_sha256':doc.source_sha256,'previous_plan_sha256':j['plan']['plan_sha256'],'source_block_map':mapping})
        if alias:
            src,sep,dst=alias.partition('=')
            if not sep or not src: raise Error('alias_format','Use SOURCE=SPOKEN to set a pronunciation or SOURCE= to restore the printed reading.')
            if dst:
                aliases[src]=dst
            else:
                aliases.pop(src,None)
        if block_id:
            matches=[b for b in doc.blocks if b.id==block_id]
            if not matches: raise Error('unknown_block','Block ID does not belong to this source revision.')
            b=matches[0]; old=b.source; b.source=text; b.issue=None; b.evidence.append('User-verified replacement for this exact source occurrence')
            j['repairs'].append({'kind':'verified_reading','block':block_id,'original':old,
                                 'replacement':text,'source_sha256':doc.source_sha256})
        if voice: j['voice']=resolve_voice(store,voice)
        reading_changed = reimport or upgrade_rules or any(value is not None for value in (
            alias,block_id,voice,document_policy,chapters,context,context_review,context_reviewer,performance_mode,references))
        cast_playback = (full_cast.playback_changes(j,cast_policy)
                         if not reading_changed and retake is None and _dossier_refresh_from is None else {})
        reading_changed |= cast_policy is not None and not cast_playback
        # Older cast plans need occurrence-scoped identities before one repeated request can change.
        seed_only = target is not None and legacy_target is None and restore_reaction is None and not reading_changed
        if target:
            identity=take_selection(target)
            seed=target.get('seed',42)+1
            if legacy_target is None:
                takes[identity]=seed
                if reimport:rebased_takes[identity]=seed
            if automatic is not None:
                history=j.setdefault('automatic_retakes',[])
                if len(history)>=automatic['limit'] or sum(r['identity']==identity for r in history)>=2:
                    raise Error('automatic_retake_budget','The saved automatic retake budget has been used.')
                original = {}
                witness = automatic.get('word_disagreement')
                if reaction_witness:=automatic.get('reaction_disagreement'):
                    previous_key,receipt=verified_reaction_disagreement(store,j,target,reaction_witness)
                    original = {'previous_clip':previous_key,'previous_pcm_sha256':receipt['sha256'],
                                'reaction_disagreement':reaction_witness}
                elif witness or 'word_substitution' in automatic['reasons']:
                    previous_key = clip_key(target,j)
                    receipt = valid_clip(store,previous_key)
                    if not receipt or witness and witness['pcm_sha256']!=receipt['sha256']:
                        raise Error('qa_clip_changed','The take marked for a word retake is no longer available.')
                    original = {'previous_clip':previous_key,'previous_pcm_sha256':receipt['sha256']}
                    if witness:
                        original['word_disagreement'] = witness
                retake_record = {'identity':identity,'utterance':retake,'reasons':automatic['reasons'],'at':time.time(),
                                'text':target['text'],'sources':target['sources'],'revision':j['revision']+1,
                                'seed':seed,
                                **original,
                                **{name:target[name] for name in ('source_parts','reading_parts') if name in target},
                                **({'cast':{field:target['cast'][field] for field in
                                             (('reading_parts','speaker','shared_dialogue')
                                              if target['cast'].get('shared_dialogue') else ('reading_parts','speaker'))}}
                                   if 'reading_parts' in target.get('cast',{}) else {}),
                                **({'performance':target['performance']} if target.get('performance') else {})}
                if (witness and narration_retake.REASON in automatic['reasons']
                        and len(set(witness.get('observer_sha256',())))==2
                        and (neighbor:=witness.get('narration_context_neighbor'))
                        and (context_binding:=narration_retake.register(store,j,target,neighbor,seed))):
                    retake_record['narration_context'] = context_binding
                if (witness and set(automatic['reasons']) in ({'unstable_ending_observation'}, {'short_opening_loss'})
                        and not continued_dialogue.selection(j,target) and not quote_timing.active(j,target)
                        and (variant:=speech_text.quote_variant(j,target))):
                    field,_ = variant
                    if not any(row['identity']==identity and row.get(field) for row in history):
                        voice = full_cast.effective_voice(j,target)
                        retake_record[field] = key(full_cast.voice_identity(voice))
                if (witness and len(set(witness.get('observer_sha256',())))==2
                        and not continued_dialogue.selection(j,target) and not quote_timing.active(j,target)
                        and not target.get('performance') and not speech_text.narrator_parenthesis(target)):
                    voice = full_cast.effective_voice(j,target)
                    parenthetical = witness.get('parenthetical_spans',())
                    prior_gap = any(row['identity']==identity and 'internal_gap' in row.get('reasons',())
                                    for row in history)
                    if ('internal_gap' in automatic['reasons'] and prior_gap
                            and speech_text.parenthetical_variant(target,parenthetical)):
                        retake_record['parenthetical_spans'] = parenthetical
                        retake_record[speech_text.PARENTHETICAL_RETAKE_FIELD] = key(full_cast.voice_identity(voice))
                    sites = witness.get('counted_beat_spans',()) if 'quantity' in automatic['reasons'] else ()
                    if active:=counted_beat_retake(j,target,voice):
                        earlier,_ = active
                        sites = sorted({tuple(site) for site in (*earlier,*sites)})
                    if speech_text.counted_beat_variant(target,sites):
                        retake_record['counted_beat_spans'] = [list(site) for site in sites]
                        retake_record[speech_text.COUNT_RETAKE_FIELD] = key(full_cast.voice_identity(voice))
                    if not any(field in retake_record for field in (*speech_text.QUOTE_RETAKE_FIELDS,
                                                                    speech_text.PARENTHETICAL_RETAKE_FIELD,
                                                                    speech_text.COUNT_RETAKE_FIELD)):
                        spans = witness.get('copula_spans',())
                        if active:=copula_retake(j,target,voice):
                            earlier,_ = active
                            spans = sorted({tuple(site) for site in (*earlier,*spans)})
                        if speech_text.copula_variant(target,spans):
                            retake_record['copula_spans'] = [list(site) for site in spans]
                            retake_record[speech_text.COPULA_RETAKE_FIELD] = key(full_cast.voice_identity(voice))
                    if set(automatic['reasons']) & {'interface_rarity_loss','interface_rarity_unconfirmed'}:
                        scope = witness.get('interface_rarity')
                        if active:=interface_rarity_retake(j,target,voice):
                            scope = active[0]
                        if (recovery:=speech_text.interface_rarity_recovery(j,target)) and recovery[0]==scope:
                            retake_record['interface_rarity'] = scope
                            retake_record[speech_text.INTERFACE_RARITY_RETAKE_FIELD] = key(full_cast.voice_identity(voice))
                history.append(retake_record)
            j['repairs'].append({'kind':'retake','utterance':retake,'seed':seed})
            if seed_only:
                target['seed']=seed
        j['retakes']=takes
        refresh=upgrade_rules or performance_mode is not None or context is not None or (context_review is not None or context_reviewer is not None) and j['plan']['rule_revision']!=RULES
        revision=RULES if refresh else j['plan']['rule_revision']
        if refresh: j['repairs'].append({'kind':'rules_upgrade','from':j['plan']['rule_revision'],'to':revision})
        selected_policy=dict(j['plan']['policy'])
        if references is not None:
            if references not in ('speak','companion'):
                raise Error('reference_policy','References must be speak or companion.')
            selected_policy.update(references=references, epub_citations=2)
            j['repairs'].append({'kind':'references','policy':references})
        automatic_prose=(performance_mode is not None or upgrade_rules or
                         j['plan'].get('performance',{}).get('automatic_scope')=='prose')
        delivery_context=(None if performance_mode is not None or upgrade_rules else
                          j['plan'].get('performance',{}).get('context_version',1))
        if performance_mode is not None:selected_policy['performance']=performance_mode
        if refresh:selected_policy.pop('context_implementation',None)
        if context is not None:
            selected_policy['context']=context
            selected_policy.pop('context_review',None)
        if context_review is not None:
            selected_policy.pop('context_review_receipt',None)
            selected_policy['context_review']=context_review
        if chapters is not None:
            from .selection import parse
            selected=parse(chapters)
            if selected is None:selected_policy.pop('chapters',None)
            else:selected_policy['chapters']=selected
        if document_policy is not None:
            selected_policy['document']=document_policy
            j['repairs'].append({'kind':'document_policy','policy_sha256':key(document_policy),'source_sha256':doc.source_sha256})
        if cast_policy is not None:
            if not cast_playback:
                selected_policy['full_cast'] = cast_policy
            if _dossier_refresh_from is None:
                j['repairs'].append({'kind':'full_cast','policy_sha256':key(cast_policy),'source_sha256':doc.source_sha256})
        replan = reading_changed or (retake is not None and not seed_only)
        reference_refresh=set()
        if replan:
            from .cast_dossier_repair import pending_refresh, reading_layout

            bind_verified_readings(selected_policy,j['repairs'],doc.source_sha256,block_id)
            prior_cast = j['plan'].get('full_cast',{})
            prior_recipe = j['plan']['policy'].get('full_cast',{})
            prior_layout = reading_layout(j['plan']) if voice_only else None
            rendered_roles = {unit['cast']['speaker'] for unit in j['plan']['utterances']
                              if 'cast' in unit and unit['id'] in j['clips']} if voice_only else ()
            j['document']=doc.json(); j['plan']=plan(doc,selected_policy,aliases,rule_revision=revision,
                                                   context_reviewer=context_reviewer,automatic_prose=automatic_prose,
                                                   delivery_context=delivery_context)
            if voice_only and reading_layout(j['plan'])!=prior_layout:
                raise Error('cast_dossier_attribution_changed','Voice design refresh changed the saved speaker or reading layout.')
            if voice_only or _dossier_refresh_from is not None or upgrade_rules:
                from .cast_reference import refresh_actor_references

                refresh_actor_references(j,prior_cast,rendered_roles,unrecorded_only=not voice_only)
            if upgrade_rules and 'full_cast' in j['plan']:
                j['continued_dialogue_contract'] = continued_dialogue.REVISION
                j['speech_text_revision'] = speech_text.REVISION
            if cast_policy is not None and _dossier_refresh_from is None:
                from .cast_reference import discard_edited_references

                if recast:
                    from .cast_recast import release

                    reference_refresh = release(j,prior_cast,prior_recipe,cast_operation)
                else:
                    reference_refresh = discard_edited_references(j,prior_cast)
            full_cast.bind(store,j,preserve_choices=cast_policy is None or _dossier_refresh_from is not None)
            extra_roles = None
            if voice_only:
                from .cast_reference import stale_roles

                extra_roles = reference_refresh if recast else stale_roles(j)
            if refresh:=pending_refresh(j['plan'],voice_only_roles=extra_roles):
                if _dossier_refresh_from is not None:
                    raise Error('cast_dossier_changed','The updated cast still has source evidence awaiting review.')
                j['cast_dossier_refresh'] = refresh
                if recast:
                    j['cast_dossier_refresh']['voice_only'] = True
            else:
                j.pop('cast_dossier_refresh',None)
            if cast_policy is not None and voice is None and not upgrade_rules:
                candidates = {u['performance_candidate']['id']:u for u in j['plan']['utterances']
                              if 'performance_candidate' in u}
                pinned_directions = {cid:u for cid,u in pinned_directions.items()
                    if cid in candidates and prior_cast_references[cid] ==
                    full_cast.voice_identity(full_cast.effective_voice(j,candidates[cid]))}
            performance.bind(j['plan'],j['backend'],j['voice'],fallbacks=j.get('performance_fallbacks',()),
                             previous=pinned_directions if performance_mode is None and not (upgrade_rules or voice) else None,
                             voices=j.get('cast_voices'))
            if restore_reaction:
                restored=next((u for u in j['plan']['utterances'] if 'reaction' in u
                               and reaction_selection(u,j)==restore_reaction['selection']),None)
                if restored is None:
                    raise Error('reaction_changed','The omitted reaction no longer matches this source and voice.')
                takes[take_selection(restored)]=target.get('seed',42)+1
                restore_reaction['restored']=True
            apply_reaction_omissions(j)
            if legacy_units and (takes or legacy_target or j.get('automatic_retakes') or j.get('listening_findings')):
                from .source_rebase import conflict
                legacy_map = legacy_take_map(legacy_units,j['plan'],mapping,prior_decisions)
                from .qa import reading_scope, reading_identity
                for finding in j.get('listening_findings',()):
                    if (finding.get('status')=='open' and finding.get('reading_sha256')
                            and not finding.get('source_parts') and finding.get('planned_text')
                            and finding['revision']==j['revision'] and (newer:=legacy_map.get(finding['utterance']))
                            and finding['planned_text']==newer['text']):
                        finding.update(reading_scope(newer),sources=newer['sources'],
                                       reading_sha256=reading_identity(j,newer))
                deferred = set()
                for old_id, old_key in legacy_keys.items():
                    if old_key not in takes:
                        continue
                    if newer := legacy_map.get(old_id):
                        takes.setdefault(take_selection(newer),takes[old_key])
                    elif reimport and old_key not in automatic_selections:
                        conflict()
                    elif not reimport:
                        deferred.add(old_key)
                for old_key in legacy_identities - deferred:
                    takes.pop(old_key,None)
                for record in j.get('automatic_retakes',()):
                    uid=record['utterance']
                    if record['identity']==legacy_keys.get(uid) or record is retake_record and legacy_target:
                        if newer := legacy_map.get(uid):
                            record.update(sources=newer['sources'],identity=take_selection(newer))
                            for field in ('source_parts','reading_parts'):
                                if field in newer:
                                    record[field]=newer[field]
                            if 'cast' in newer:
                                record['cast']={k:newer['cast'][k] for k in ('speaker','reading_parts','shared_dialogue')
                                                if k in newer['cast']}
                if legacy_target is not None:
                    if (newer := legacy_map.get(retake)) is None:
                        conflict()
                    takes[take_selection(newer)]=legacy_target.get('seed',42)+1
        elif cast_playback:
            full_cast.change_playback(store,j,cast_playback)
            if any('voice' in update for update in cast_playback.values()):
                from .cast_reference import casting_readiness

                continued_dialogue.bind(store,j)
                if 'casting_preview' in j['plan']:
                    j['plan']['casting_preview'] = casting_readiness(j['plan'])
                if (remaining:=manual_voice_refresh(j)) is not None:
                    if remaining:
                        j['cast_dossier_refresh']['roles'] = remaining
                    else:
                        j.pop('cast_dossier_refresh')
        if rebased_takes or rebased_automatic:
            from collections import Counter
            from .source_rebase import conflict
            destinations=Counter(take_selection(u) for u in j['plan']['utterances'])
            if any(destinations[identity]!=1 for identity in rebased_takes):conflict()
            takes.update((identity,seed) for identity,seed in rebased_automatic.items() if destinations[identity]==1)
            takes.update(rebased_takes)
        if j['plan'].get('document_title'):j['document']['title']=j['plan']['document_title']
        if replan:
            for u in j['plan']['utterances']:
                seed=takes.get(take_selection(u))
                if seed is None and 'source_parts' not in u and 'reading_parts' in u.get('cast',{}):
                    seed=takes.get(take_selection(u,scoped=False))
                if seed: u['seed']=seed
        if replan or seed_only or cast_playback:
            j['plan'].pop('plan_sha256',None)
            j['plan']['plan_sha256']=key(j['plan'])
        if blocked_reading and any(f in blocked_reading for group in planned_reviews(store,j)[0].values() for f in group):
            from .installation import command
            raise Error('planned_reading_repair','This passage has a reported planned reading problem.',
                        'Apply a verified reading correction before generating another take.\n'
                        + command(store.root,'show',jid,'--content'))
        if cast_preview or expected_cast_preview is not None:
            from .cast_review import changes
            if display_review and any(j.get('cast_voices',{}).get(k)!=v
                                      for k,v in cast_before.get('cast_voices',{}).items()):
                raise Error('cast_display_review','This change would replace an existing cast voice.')
            checked = changes(cast_before,j,cast_policy,reference_refresh=reference_refresh)
            if cast_preview:
                return checked
            if checked['preview_sha256']!=expected_cast_preview:
                raise Error('cast_preview_changed','The cast or its speech requests changed after this preview.',
                            'Reload the saved cast and preview your change again.')
        tickets = []
        if cast_operation is not None and expected_cast_preview is not None:
            from .cast_tickets import confirmed_edit
            tickets.extend(confirmed_edit(cast_before,j,cast_operation))
        if _dossier_refresh_from is not None or upgrade_rules:
            from .cast_tickets import recovered_speakers
            tickets.extend(recovered_speakers(j))
        if _dossier_refresh_from is None:
            j['revision']+=1
        passage_audition.prune(j)
        j['status']='queued'; j['error']=None
        j.pop('metadata_repackage',None)
        if previous and mastering_mode is None and old_plan==j['plan']['plan_sha256'] and old_voice==j['voice']:
            if j.get('mastering')=='natural':
                previous['report_sha256']=loadjson(old_output/'manifest.json')['files']['report.json']
            j['metadata_repackage']=previous
        if j.get('audio_gate') and (voice or j.get('audio_gate_checked_plan')!=j['plan']['plan_sha256']):
            # Position IDs may move after rechunking. Keep historical QA reports,
            # but expose no old-position repair commands or premature acceptances.
            j['audio_review']=[];j['audio_gate_approved_plan']=None;j['audio_gate_approved_takes']=None
        if cast_playback:
            j['clips'] = {u['id']:clip for u in j['plan']['utterances']
                          if (clip:=j['clips'].get(u['id'])) and clip==clip_key(u,j)}
        else:
            j['clips']={}  # content keys recover all unaffected takes without positional coupling
        j.pop('progress',None)  # A repaired plan must not display the prior run as complete.
        j.pop('failed_take',None)  # Position IDs from the former plan are stale.
        writejson(store.path(j)/'plan.json',j['plan'])
        if tickets:
            store.save(j,cast_tickets=tickets)
        else:
            store.save(j)
        result = summary(store,j)
        if tickets:
            result['cast_tickets'] = list(dict.fromkeys(row['id'] for row in tickets))
        return result


def bind_verified_readings(policy,repairs,source_sha256,current):
    """Keep the full replacement reading independent of original inline evidence."""
    edits = {edit['block']:edit for edit in repairs if 'block' in edit}
    document_policy = policy.get('document',{})
    if not isinstance(document_policy,dict) or not isinstance(document_policy.get('blocks',{}),dict):
        return  # The planner will report the original policy validation error.
    blocks = dict(document_policy.get('blocks',{}))
    reason = 'User-verified replacement reading.'
    for block,edit in edits.items():
        spoken = edit['replacement']
        if edit.get('kind')!='verified_reading':
            continue
        if spoken.strip() and (block==current or block not in blocks):
            blocks[block] = {'action':'speak','verified':True,'reason':reason,
                             'expected_source_sha256':digest(spoken.encode()),'spoken':spoken}
        elif block==current and not spoken.strip() and isinstance(blocks.get(block),dict):
            if blocks[block].get('reason')==reason and blocks[block].get('spoken')==edit['original']:
                del blocks[block]
    if blocks!=document_policy.get('blocks',{}):
        policy['document'] = {'source_sha256':source_sha256,**document_policy,'blocks':blocks}


def cleanup(store,purge_job=None,apply=False):
    with store.lock():
        jobs=store.jobs(); pins=set()
        for j in jobs:
            if j['id']!=purge_job:
                pins.update(j['clips'].values())
                if j.get('backend') and j.get('voice'):
                    for unit in j['plan']['utterances']:
                        pins.add(clip_key(unit,j))
                        if electronic_treatment.for_unit(unit):
                            pins.add(speech_clip_key(unit,j,dry=True))
                # Listening evidence remains inspectable after a retake. Purging
                # its owning job explicitly releases these historical pins.
                for field in ('listening_findings','audio_acceptances','word_edit_acceptances','revoked_audio_acceptances'):
                    pins.update(finding['clip_key'] for finding in j.get(field,[]))
                for actor in j.get('cast_recast_history',[]):
                    pins.update(actor.get('clips',{}).values())
                pins.update(entry['clip_key'] for entry in j.get('performance_fallbacks',[]))
                pins.update(entry['clip_key'] for entry in j.get('reaction_omissions',[]))
                pins.update(entry['previous_clip'] for entry in j.get('automatic_retakes',[]) if 'previous_clip' in entry)
        candidates=[]; skipped=[]
        for p in (store.root/'clips').iterdir():
            if p.is_symlink() or p.is_junction(): skipped.append(str(p)); continue
            receipt_path=p/'receipt.json'
            try:
                receipt=loadjson(receipt_path) if p.is_dir() and re.fullmatch('[0-9a-f]{64}',p.name) and not receipt_path.is_symlink() and receipt_path.is_file() else None
                owned=isinstance(receipt,dict) and receipt.get('key')==p.name
            except (OSError,ValueError): owned=False
            if not owned: skipped.append(str(p)); continue
            if p.name not in pins: candidates.append(p)
        for j in jobs:
            scratch=store.path(j)/'scratch'
            if scratch.exists() and not scratch.is_symlink(): candidates.append(scratch)
            timing=store.path(j)/'quote-timing'
            if timing.is_dir() and not (timing.is_symlink() or timing.is_junction()):
                candidates.extend(p for p in timing.iterdir() if p.is_dir() and not (p.is_symlink() or p.is_junction())
                                  and re.fullmatch('[0-9a-f]{64}',p.name) and valid_clip(store,p.name))
        staging=store.root/'runtime'/'voice-staging'
        if staging.is_dir() and not (staging.is_symlink() or staging.is_junction()):
            for stage in staging.iterdir():
                record=stage/'owner.json'
                if stage.is_symlink() or stage.is_junction() or record.is_symlink():
                    skipped.append(str(stage))
                    continue
                try:
                    owned=loadjson(record)=={'type':'voice_preparation','name':stage.name}
                except (OSError,ValueError):
                    owned=False
                (candidates if owned else skipped).append(stage if owned else str(stage))
        if purge_job:
            j=store.get(purge_job)
            candidates.append(store.path(j))
        paths=[str(p) for p in candidates]
        if apply:
            fault('during_cleanup')
            for p in candidates:
                if p.exists(): store.safe_remove(p)
                fault('after_cleanup_item')
            if purge_job:
                with store.db: store.db.execute('DELETE FROM jobs WHERE id=?',(purge_job,))
        return {'schema_version':1,'applied':apply,'candidates':paths,'skipped_unowned_or_symlink':skipped,'preserved':'Sources/voices/pinned clips and published output are retained except the explicitly purged job data.'}


@job_scope
def excerpt(store,jid,start,count,output):
    """Export consecutive committed takes without occupying the generation writer."""
    import tempfile,wave
    j=store.get(jid);utterances=j['plan']['utterances']
    index=next((i for i,u in enumerate(utterances) if u['id']==start),None)
    if index is None:raise Error('unknown_utterance','Unknown excerpt starting utterance.')
    if type(count) is not int or not 1<=count<=20:raise Error('excerpt_count','Choose one to twenty consecutive utterances.')
    selected=utterances[index:index+count]
    if len(selected)!=count:raise Error('excerpt_range','Excerpt extends beyond the approved plan.')
    receipts={};missing=[]
    for u in selected:
        k=clip_key(u,j)
        if k not in receipts:receipts[k]=valid_take(store,j,u,k)
        if not receipts[k]:missing.append(u['id'])
    if missing:raise Error('excerpt_pending','Excerpt awaits committed takes: '+', '.join(missing),'Choose completed consecutive passages or wait for rendering. No passage is skipped.')
    dest=Path(output).absolute()
    if dest.exists() or dest.is_symlink():raise Error('output_collision','Excerpt destination already exists.','Choose a new excerpt directory.')
    if not dest.parent.is_dir():raise Error('output_unavailable','Excerpt parent directory is unavailable.')
    stage=Path(tempfile.mkdtemp(prefix='.audiobook-excerpt-',dir=dest.parent))
    try:
        writejson(stage/'owner.json',{'job':jid,'revision':j['revision'],'role':'experimental_excerpt'})
        pos=0;rows=[]
        with wave.open(str(stage/'audio.wav'),'wb') as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(RATE)
            playing=[{**u,'pause_samples':0} if i==len(selected)-1 else u
                     for i,u in enumerate(selected)]
            checked=[]; takes=[]
            for u in playing:
                k=clip_key(u,j)
                path=store.root/'clips'/k/'audio.pcm'
                r=receipts[k]
                if filehash(path)!=r['sha256']:
                    raise Error('excerpt_clip_changed','A cached take changed during excerpt export.','Resume the job to recover that take.')
                checked.append(r)
                takes.append((path,u['pause_samples']))
                rows.append({**u,'clip_key':k,'pcm_sha256':r['sha256']})
            edits={}
            mastering_continuity.align_mixes(playing,checked,takes,edits)
            positions,_,pos=timeline(playing,checked,edits)
            for row,position,unit in zip(rows,positions,selected,strict=True):
                row['pause_samples']=unit['pause_samples']
                row.update({name:position[name] for name in ('start_sample','end_sample','audible_onset_sample',
                            'take_start_sample','take_end_sample','take_samples') if name in position})
            if edits:
                import numpy as np
                for block in mastering_continuity.render(takes,playing,edits):
                    samples=np.frombuffer(block,dtype='<f4')
                    w.writeframesraw(np.clip(np.rint(samples*32768),-32768,32767).astype('<i2').tobytes())
            else:
                for block in mastering.rendered_pcm(takes):
                    w.writeframesraw(block)
        ids={b for u in selected for b in u['sources']}
        receipt={'schema_version':1,'kind':'experimental_excerpt','ready_publication':False,'job':jid,'revision':j['revision'],'plan_sha256':j['plan']['plan_sha256'],'source_sha256':j['document']['source_sha256'],'source_snapshot':j['snapshot'],'voice_name':j['voice']['name'],'sample_rate':RATE,'samples':pos,'seconds':pos/RATE,'utterances':rows,'source_blocks':[b for b in j['document']['blocks'] if b['id'] in ids],'audio_sha256':filehash(stage/'audio.wav'),'qualification':'Committed signal-checked takes; human listening and full-book qualification are separate.'}
        writejson(stage/'excerpt.json',receipt)
        for p in stage.iterdir():
            syncfile(p)
        syncdir(stage);rename_new(stage,dest)
        return {'schema_version':1,'job':jid,'kind':'experimental_excerpt','ready_publication':False,'audio':str(dest/'audio.wav'),'receipt':str(dest/'excerpt.json'),'utterances':[u['id'] for u in selected],'seconds':pos/RATE}
    finally:
        if stage.exists():
            for name in ('audio.wav','excerpt.json','owner.json'):(stage/name).unlink(missing_ok=True)
            stage.rmdir()
