"""Standalone bounded synthesis, CPU observation, review and publication loop."""
from pathlib import Path
from contextlib import contextmanager,ExitStack
from difflib import SequenceMatcher
from itertools import groupby
import math,time
from .core import Error,key,writejson,loadjson,filehash,fault
from . import continued_dialogue,jobs,narration_retake,passage_audition,performance,qa,qa_cache,quote_timing,speech_text
from .asr_fluid import BOOK_RAM_HEADROOM, Recipe, memory_available
from .speech_compare import (aligned_substitutions, comparison_tokens, extra_final_words, isolated_substitutions,
                             mathematical_disagreement, mathematical_markers, negations, notation_observation,
                             quantities,
                             shared_adjacent_substitutions, shared_residual_sites, unit_sites)


from .full_cast import effective_voice


SOURCE_LOSSES = {'tail','internal_gap','measurement_instruction','opening_loss','short_opening_loss','short_ending_loss'}
EARLY_RETAKES = SOURCE_LOSSES | {'negation','negation_scope','reference_leakage'}
MEANING_CHANGES = {'quantity','count','count_replacement_unconfirmed','negation','negation_scope',
                   'math_or_unit','reference_leakage','interface_rarity_loss','interface_rarity_unconfirmed'}


def retake_priority(reasons, *, reaction=False):
    if reaction:
        return 3
    if not SOURCE_LOSSES.isdisjoint(reasons):
        return 0
    return 1 if not MEANING_CHANGES.isdisjoint(reasons) else 2


def binding(job):
    from .full_cast import voice_identity
    speech=[{k:v for k,v in u.items() if k!='id'} for u in job['plan']['utterances']]
    return key({'document':job['document'],'speech':speech,'policy':job['plan']['policy'],
                'aliases':job['plan']['aliases'],'voice':job['voice'],'backend':job['backend'],
                **({'cast_voices':{role:voice_identity(voice) for role,voice in job['cast_voices'].items()}} if 'cast_voices' in job else {}),
                **({'quote_timing_models':job['quote_timing_models']} if 'quote_timing_models' in job else {}),
                **({'adopted_auditions':{uid:row['key'] for uid,row in job['audition_selections'].items()}}
                   if job.get('audition_selections') else {}),
                **({'narration_retake_contexts':job['narration_retake_contexts']}
                   if job.get('narration_retake_contexts') else {})})


def critical(expected,observed,protected=None,reference=None):
    observed=notation_observation(expected,observed)
    ref=comparison_tokens(expected);hyp=comparison_tokens(observed);result=set()
    if quantities(ref)!=quantities(hyp):result.add('quantity')
    if negations(ref)!=negations(hyp):result.add('negation')
    if qa.misplaced_negation(expected,observed):result.add('negation_scope')
    if qa.content_gaps(expected,observed):result.add('internal_gap')
    if qa.missing_measurement_instruction(expected,observed):result.add('measurement_instruction')
    if qa.reference_leakage(expected,observed,reference):result.add('reference_leakage')
    if unit_sites(ref,hyp) or mathematical_disagreement(expected,observed):result.add('math_or_unit')
    if qa.missing_parenthetical_counts(expected,observed,protected):result.add('count')
    if qa.missing_final_clause(expected,observed) or qa.missing_final_words(expected,observed):result.add('tail')
    if qa.opening_word_cut(ref,hyp) is not None:result.add('opening_loss')
    return result


def corroborated(expected,first,second,protected=None,reference=None):
    """Both observations must support the same source disagreement."""
    first,second=(notation_observation(expected,observed) for observed in (first,second))
    shared=critical(expected,first,protected,reference)&critical(expected,second,protected,reference)
    if not shared:return shared
    ref,a,b=map(comparison_tokens,(expected,first,second))
    markers=mathematical_markers(first),mathematical_markers(second)
    if a==b and markers[0]==markers[1]:return shared

    # For unequal transcripts, each confirmation needs an independently
    # aligned source site. A broad error category cannot authorize a retake.
    sites={}
    if shared&{'negation','negation_scope'}:
        same=qa.negation_sites(ref,a)&qa.negation_sites(ref,b)
        sites.update(negation=same,negation_scope=same)
    if 'quantity' in shared:
        expected_values=quantities(ref)
        def quantity_sites(tokens):
            values=quantities(tokens)
            return {(i,j,tuple(values[k:l])) for action,i,j,k,l in SequenceMatcher(None,expected_values,values,autojunk=False).get_opcodes()
                    if action!='equal'}
        sites['quantity']=quantity_sites(a)&quantity_sites(b)
    if 'math_or_unit' in shared:
        sites['math_or_unit']=unit_sites(ref,a)&unit_sites(ref,b)
    if 'internal_gap' in shared:
        sites['internal_gap']={tuple(gap['expected_token_range']) for gap in qa.content_gaps(expected,first)} & {
            tuple(gap['expected_token_range']) for gap in qa.content_gaps(expected,second)}
    if 'tail' in shared:
        sites['tail'] = shared_cutoff(ref,a,b,source=expected)
    if 'opening_loss' in shared:
        left,right = qa.opening_word_cut(ref,a),qa.opening_word_cut(ref,b)
        sites['opening_loss'] = left is not None and left==right
    return {kind for kind in shared if sites.get(kind)}


def shared_cutoff(expected,first,second,*,source=None):
    left,right = (qa.final_word_cut(expected,heard) for heard in (first,second))
    if source is not None:
        if left is None:left=qa.opening_boundary_cut(source,first)
        if right is None:right=qa.opening_boundary_cut(source,second)
    if left is not None and right is not None and abs(left-right)<=2:
        return max(left,right),len(expected),()
    return None


def substitution_sites(expected, observed):
    """Find replacement words whose source positions have matching neighbors."""
    return isolated_substitutions(aligned_substitutions(expected,observed))


def run(store,jid,python,model,second_model=None,batch_takes=1,max_retakes=8,prepare_clear=False,max_new_takes=None,resident=False,batch_rest_seconds=0,overlap_batch_rest=False,report_progress=False):
    if type(batch_takes) is not int or not 1<=batch_takes<=4096 or not 0<=max_retakes<=32:raise Error('pipeline_budget','Invalid batch or retake budget.')
    if max_new_takes is not None and (type(max_new_takes) is not int or max_new_takes<0):raise Error('pipeline_budget','The run take limit must be nonnegative.')
    if type(resident) is not bool or type(batch_rest_seconds) not in (int,float) or not math.isfinite(batch_rest_seconds) or not 0<=batch_rest_seconds<=600:
        raise Error('pipeline_budget','Resident mode and batch rest must be explicit, finite and bounded to600seconds.')
    if batch_rest_seconds and not resident:raise Error('pipeline_budget','Batch rest requires a resident engine.')
    if type(overlap_batch_rest) is not bool or (overlap_batch_rest and not (resident and batch_rest_seconds)):
        raise Error('pipeline_budget','Overlapping CPU review with rest requires resident mode and a positive batch rest.')
    saved_only = max_new_takes==0
    job = store.get(jid)
    if not saved_only and (result := jobs.prepare_for_speech(store,job)):
        return result
    path=store.path(job)/'pipeline.json'
    started = time.monotonic()
    generated = retries = 0
    existing_clips = None
    if path.is_symlink():raise Error('unsafe_path','Pipeline checkpoint cannot be a symlink.')
    code={str(p):filehash(p) for p in Path(__file__).parent.glob('*.py')}
    from .backend import ResidentEngineSession
    with store.lock('pipeline'), ExitStack() as resources:
        job=store.get(jid)
        if saved_only and (jobs.needs_preparation(job) or not job['backend']):
            return jobs.summary(store,job)
        engine_session=(resources.enter_context(ResidentEngineSession(store,factory=jobs.Engine))
                        if resident and not saved_only else None)
        starting_binding=binding(job)
        starting_update=job['updated']
        prepare_speech = not (saved_only or passage_audition.preserves_plan(job))
        performance_bound=prepare_speech and jobs.bind_speech(store,job)
        actors_prepared=False
        if prepare_speech and (not job['plan']['issues'] or prepare_clear) and job['status']!='cancelled':
            from . import cast_reference

            cast_reference.require_current_actors(job)

            def reference_progress():
                latest=store.get(jid)
                if latest['updated']!=starting_update:
                    raise Error('pipeline_plan_changed','The saved job changed during actor preparation.',
                                'The completed voice references are retained for the next resume.')

            if cast_reference.pending(job):
                if report_progress:
                    import sys
                    print(f'{jid}: preparing voices for the book’s characters',file=sys.stderr,flush=True)
                actors_prepared=cast_reference.prepare(
                    store,job,python,model,second_model,jobs.Engine,guard=reference_progress)
                if actors_prepared:
                    jobs.bind_speech(store,job)
        owner=binding(job)
        try:state=loadjson(path)
        except FileNotFoundError:state={'retakes':[],'observed_pcm':{},'runs':[]}
        # Explicit invocation after repair starts a new binding, retaining the
        # job's cumulative automatic-retake history rather than resetting it.
        if state.get('binding')!=owner:state['observed_pcm']={}
        observer=qa_cache.observer_identity(python,model,Path(__file__).with_name('qa_worker.py'))
        confirming_observer=None
        if state.get('observer_sha256')!=key(observer):state['observed_pcm']={}
        state.pop('second_observer_sha256',None)
        state.pop('second_observer_status',None)
        state.update(observer_sha256=key(observer),observer_profile=observer.get('profile','whisper'),observer_options={'python':str(python),'model':str(model),'second_model':str(second_model) if second_model else None})
        state.update(binding=owner,job=jid,plan_sha256=job['plan']['plan_sha256'],phase='starting',error=None,
                     resident_model=engine_session is not None)
        state['runs'].append({'revision':job['revision'],'started':time.time(),'batch_takes':batch_takes,'max_retakes':max_retakes,'prepare_clear':prepare_clear,'resident':resident,'batch_rest_seconds':batch_rest_seconds,'overlap_batch_rest':overlap_batch_rest})
        last_phase = None
        progress_token = None
        progress_keys = set()
        def progress(phase,**fields):
            nonlocal last_phase,progress_token,progress_keys
            labels = {'observing': 'Checking rendered speech', 'required_QA': 'Checking the full narration',
                      'checking_disputed_endings': 'Checking disputed passage endings',
                      'assembling': 'Assembling the audiobook'}
            if report_progress and phase != last_phase and phase in labels:
                import sys
                profile=f' ({state["observer_profile"]})' if phase!='assembling' else ''
                print(f'{jid}: {labels[phase]}{profile}', file=sys.stderr, flush=True)
            last_phase = phase
            state.update(phase=phase,updated=time.time(),elapsed_seconds_this_run=time.monotonic()-started,
                         new_takes_this_run=generated,**fields)
            if engine_session is not None:state['resident_engine_starts']=engine_session.starts
            # Adjacent checkpoints often share the same saved job. A database
            # change invalidates the projection, including changes by another writer.
            token = store.change_token()
            if token!=progress_token:
                progress_job = store.get(jid)
                progress_keys = {jobs.clip_key(unit,progress_job) for unit in progress_job['plan']['utterances']}
                progress_token = token
            state['observed_unique_takes']=len(progress_keys&state['observed_pcm'].keys())
            state['historical_observed_unique_takes']=len(state['observed_pcm'])
            writejson(path,state)
        def wait_writer(operation):
            deadline=time.monotonic()+15
            while True:
                try:return operation()
                except Error as exc:
                    if exc.code!='busy' or time.monotonic()>=deadline:raise
                    progress('waiting_for_writer');time.sleep(.2)
        @contextmanager
        def writer():
            # Another short status/cleanup action can win the writer lock
            # between stages. Wait boundedly without rerendering committed PCM.
            with ExitStack() as stack:
                wait_writer(lambda:stack.enter_context(store.lock()))
                yield
        def current_code():
            if any(not Path(p).is_file() or filehash(Path(p))!=sha for p,sha in code.items()):raise Error('pipeline_code_changed','Application code changed; restart with the matching installed build.')
        def current():
            current_code()
            j=store.get(jid)
            if binding(j)!=owner:raise Error('pipeline_plan_changed','The source, voice or narration plan changed outside this run. Restart on the repaired plan; committed recordings are retained.')
            if j['status']=='cancelled':raise Error('cancelled','This job was cancelled.')
            if j['status']=='paused' and (j.get('error') or {}).get('code')=='user_paused':raise KeyboardInterrupt
            return j
        def record_run_metrics(j):
            # The assembly pass reuses everything synthesized earlier in
            # this run. Account for reuses only from its starting cache.
            cached = existing_clips or set()
            metrics = j.setdefault('metrics',{})
            metrics.update(
                wall_seconds_this_run=time.monotonic()-started,
                clips_rendered=generated,
                clips_reused=sum(clip in cached for clip in j['clips'].values()),
                retries=retries,
            )
        def finish_without_publication():
            with writer():
                j = current()
                record_run_metrics(j)
                store.save(j)
            return jobs.summary(store,j)
        def observe(selected,chosen_model):
            with writer():
                rows,identity,checkpoint=qa_cache.observe(store,current(),selected,python,chosen_model)
            return rows,identity
        def spoken_observation(row,unit):
            observed=qa_cache.audible_text(row,row['audio_seconds'])
            return performance.lexical_observation(unit,observed)
        def retake_candidates(rows,j,*,final=False,incomplete=False):
            from .cast_reactions import shared_speech

            nonlocal confirming_observer
            byid={u['id']:u for u in j['plan']['utterances']};candidates=[]
            priorities = {}
            narration_neighbors = {}
            flagged = {row['utterance'] for row in rows} if final else set()
            source=j['document']['source_sha256']
            listening=qa.recording_findings(j)
            planned_readings,_=qa.planned_reviews(store,j)
            accepted={(r['clip_key'],r.get('pcm_sha256')) for r in j.get('audio_acceptances',[])
                      if r['source_sha256']==source}
            for row in rows:
                u=byid[row['utterance']];identity=jobs.take_selection(u)
                clip=jobs.clip_key(u,j)
                directed = u.get('performance')
                if (passage_audition.selected(j,u) or (clip,row['pcm_sha256']) in listening or (clip,row['pcm_sha256']) in accepted
                        or u['id'] in planned_readings):continue
                if directed and (directed.get('event') or u.get('reaction') or u.get('fragment_echo')
                                 or directed['synthesis']!=u['text']):
                    continue
                first=row['comparison_text']
                if u.get('reaction'):
                    # Check optional sounds after complete speech QA so they
                    # never take retake budget from source-word faults.
                    if final and comparison_tokens(first):
                        candidates.append((row,None,False,(),False))
                        priorities[u['id']] = retake_priority((),reaction=True)
                    continue
                if len(state['retakes'])>=max_retakes or sum(t['identity']==identity for t in state['retakes'])>=2:
                    continue
                mismatch=critical(u['text'],first,u.get('protected_counts'),(effective_voice(j,u) or {}).get('transcript'))
                if not final or qa.OPENING_REVIEW not in row.get('flags',()) or row.get('observation_warnings'):
                    mismatch.discard('opening_loss')
                if directed:
                    mismatch &= SOURCE_LOSSES
                # The tested recovery pairs Fluid with a different model.
                # Two Whisper checkpoints agreed on a muted short opening.
                short_opening = (final and isinstance(model,Recipe) and not row.get('observation_warnings')
                                 and speech_text.short_opening_variant(j,u,first)
                                 and not any(t['identity']==identity and 'short_opening_loss' in t.get('reasons',())
                                             for t in state['retakes']))
                if incomplete and mismatch.isdisjoint(EARLY_RETAKES):
                    continue
                alignment = None
                extra_ending = ()
                flags = row.get('flags')
                short_ending = (final and not directed and not row.get('observation_warnings')
                                and flags in ([qa.RESIDUAL_WORD_REVIEW],[qa.WORD_ERROR_REVIEW])
                                and qa.missing_short_final_word(u['text'],first))
                residual = not directed and (flags==[qa.RESIDUAL_WORD_REVIEW] or short_ending)
                if flags in ([qa.RESIDUAL_WORD_REVIEW], [qa.WORD_ERROR_REVIEW]):
                    receipt = jobs.valid_take(store,j,u,clip)
                    timed = (receipt or {}).get('quote_timing',{})
                    if timed.get('selected')=='directed' or row.get('word_boundary_only'):
                        residual = False
                    else:
                        if not directed:
                            alignment = aligned_substitutions(u['text'],first)
                        if final and not row.get('observation_warnings') and not u.get('fragment_echo'):
                            extra_ending = extra_final_words(comparison_tokens(u['text']),comparison_tokens(first))
                count_retry = final and jobs.counted_beat_retake(j,u)
                copula_retry = final and jobs.copula_retake(j,u)
                if (final and second_model and not (row.get('observation_warnings') or row.get('cast_name_dispute'))
                        and not any(t['identity']==identity and narration_retake.REASON in t.get('reasons',())
                                    for t in state['retakes'])
                        and (pair := narration_retake.companion(j,u,flagged))):
                    neighbor = pair[1] if pair[0]['id']==u['id'] else pair[0]
                    narration_neighbors[u['id']] = neighbor['id']
                if final and not row.get('observation_warnings'):
                    if speech_text.interface_rarity_recovery(j,u,first):
                        mismatch.add('interface_rarity_loss')
                    elif jobs.interface_rarity_retake(j,u):
                        mismatch.add('interface_rarity_unconfirmed')
                if (mismatch or alignment or residual or extra_ending or short_opening or count_retry
                        or copula_retry or u['id'] in narration_neighbors):
                    candidates.append((row,alignment,residual,extra_ending,short_opening))
                    if short_opening:
                        mismatch.add('short_opening_loss')
                    if short_ending:
                        mismatch.add('short_ending_loss')
                    if count_retry:
                        mismatch.add('count_replacement_unconfirmed')
                    priorities[u['id']] = retake_priority(mismatch)
            confirmed=[]
            endings=[]
            if second_model and candidates:
                if confirming_observer is None:
                    primary=qa_cache.model_fingerprint(observer)
                    try:
                        secondary=qa_cache.observer_identity(python,second_model,Path(__file__).with_name('qa_worker.py'))
                        other=qa_cache.model_fingerprint(secondary)
                        confirming_observer=secondary if primary and other and primary!=other else False
                        state['second_observer_status']='distinct_model' if confirming_observer else 'duplicate_or_unverified_model'
                        if confirming_observer:
                            state['second_observer_sha256'] = key(secondary)
                    except (Error,OSError):
                        confirming_observer=False
                        state['second_observer_status']='unavailable'
                if not confirming_observer:return confirmed
                available = max_retakes - len(state['retakes'])
                bounded = final and available > 0 and len(candidates) > qa_cache.BATCH_SIZE
                eligible = set()

                def observation_batches():
                    if not bounded:
                        yield candidates
                        return
                    def priority(item):
                        return priorities[item[0]['utterance']]

                    size = qa_cache.BATCH_SIZE
                    for _,group in groupby(sorted(candidates,key=priority),key=priority):
                        items = list(group)
                        for offset in range(0,len(items),size):
                            yield items[offset:offset+size]

                def observation_pairs():
                    nonlocal confirming_observer
                    checked = 0
                    for batch in observation_batches():
                        if bounded and len(eligible) >= available:
                            return
                        progress('second_observer',candidates=len(candidates),candidates_checked=checked)
                        try:
                            others,observed_identity=observe([byid[row['utterance']] for row,*_ in batch],second_model)
                        except (FileNotFoundError,Error) as exc:
                            if isinstance(exc,Error) and exc.code not in ('asr_environment','asr_failed','asr_contract'):raise
                            confirming_observer=False
                            state['second_observer_status']='unavailable'
                            return
                        if observed_identity!=confirming_observer:
                            confirming_observer=False
                            state['second_observer_status']='changed_model'
                            return
                        yield from zip(batch,others,strict=True)
                        checked += len(batch)

                for (row,alignment,residual,extra_ending,short_opening),other in observation_pairs():
                    u=byid[row['utterance']]
                    if other['utterance']!=row['utterance'] or other['pcm_sha256']!=row['pcm_sha256']:
                        raise Error('qa_clip_changed','Speech changed between independent observations.',
                                    f'Run hamr resume {jid} to check the current takes.')
                    first,second=row['comparison_text'],spoken_observation(other,u)
                    if u.get('reaction'):
                        if words:=shared_speech(first,second,u['reaction']['kind']):
                            confirmed.append((u,{'reaction_spoken_words'},
                                              {'pcm_sha256':row['pcm_sha256'],'observer_sha256':[key(observer),key(confirming_observer)],
                                               'matched_words':words}))
                        continue
                    shared=corroborated(u['text'],first,second,u.get('protected_counts'),(effective_voice(j,u) or {}).get('transcript'))
                    narration_neighbor = None
                    if (u['id'] in narration_neighbors and narration_retake.corroborated(u,first,second)
                            and qa_cache.reading(u,row,other,{},confirming_observer)['timing_valid']):
                        narration_neighbor = narration_neighbors[u['id']]
                        shared.add(narration_retake.REASON)
                    if u.get('performance'):
                        shared &= SOURCE_LOSSES
                    counted_beats = []
                    if not final and u.get('counted_beat_spans'):
                        # Use the full timing check before retrying a printed count.
                        shared.discard('quantity')
                    if (final and u.get('counted_beat_spans') and not row.get('observation_warnings')
                            and not continued_dialogue.selection(j,u) and not quote_timing.active(j,u)):
                        counted_beats = speech_text.counted_beat_losses(u,first,second)
                        if counted_beats and qa_cache.reading(u,row,other,{},confirming_observer)['timing_valid']:
                            shared.add('quantity')
                        else:
                            counted_beats = []
                    sites = shared_residual_sites(u['text'],first,second) if residual else set()
                    if (sites and final and not row.get('observation_warnings')
                            and qa.missing_short_final_word(u['text'],first)
                            and qa.missing_short_final_word(u['text'],second)
                            and qa_cache.reading(u,row,other,{},confirming_observer)['timing_valid']):
                        shared.add('short_ending_loss')
                    elif sites and row.get('flags')==[qa.RESIDUAL_WORD_REVIEW]:
                        shared.add('residual_word_disagreement')
                    else:
                        sites.clear()
                    copulas = []
                    interface_rarity = None
                    if final and not row.get('observation_warnings'):
                        first_rarity = speech_text.interface_rarity_recovery(j,u,first)
                        if first_rarity and first_rarity==speech_text.interface_rarity_recovery(j,u,second):
                            if qa_cache.reading(u,row,other,{},confirming_observer)['timing_valid']:
                                interface_rarity = first_rarity[0]
                                shared.add('interface_rarity_loss')
                    if ('residual_word_disagreement' in shared and final and not row.get('observation_warnings')
                            and not continued_dialogue.selection(j,u) and not quote_timing.active(j,u)):
                        copulas = speech_text.copula_losses(u,sites)
                        if copulas and not qa_cache.reading(u,row,other,{},confirming_observer)['timing_valid']:
                            copulas = []
                    if 'tail' in shared:
                        ref = comparison_tokens(u['text'])
                        first_tokens,second_tokens = (
                            comparison_tokens(notation_observation(u['text'],text)) for text in (first,second))
                        if cutoff:=shared_cutoff(ref,first_tokens,second_tokens,source=u['text']):
                            sites.add(cutoff)
                    if 'opening_loss' in shared:
                        if (not final or qa.OPENING_REVIEW not in row.get('flags',()) or row.get('observation_warnings')
                                or not qa_cache.reading(u,row,other,{},confirming_observer)['timing_valid']):
                            shared.discard('opening_loss')
                        else:
                            ref = comparison_tokens(u['text'])
                            heard = comparison_tokens(notation_observation(u['text'],first))
                            sites.add((0,len(ref)-len(heard),()))
                    if (short_opening and speech_text.short_opening_variant(j,u,second)
                            and qa_cache.reading(u,row,other,{},confirming_observer)['timing_valid']):
                        shared.add('short_opening_loss')
                        sites.add((0,1,()))
                    if alignment and not sites and (confirmation:=aligned_substitutions(u['text'],second)):
                        if not residual and isolated_substitutions(alignment) & isolated_substitutions(confirmation):
                            shared.add('word_substitution')
                        if adjacent:=shared_adjacent_substitutions(alignment,confirmation):
                            shared.add('adjacent_word_substitution')
                            sites.update(adjacent)
                    terminal_endings = None
                    if extra_ending and not shared and qa_cache.reading(u,row,other,{},confirming_observer)['timing_valid']:
                        expected = comparison_tokens(u['text'])
                        alternative = comparison_tokens(notation_observation(u['text'],second))
                        suffix = extra_final_words(expected,alternative)
                        if suffix==extra_ending:
                            shared.add('terminal_word_insertion')
                            sites.add((len(expected),len(expected),extra_ending))
                        elif len(extra_ending)==len(suffix)==1 and all(word.isalpha() for word in (*extra_ending,*suffix)) and not any(
                            retake['identity']==jobs.take_selection(u) and 'terminal_insertion_site' in retake.get('reasons',())
                            for retake in state['retakes']
                        ):
                            shared.add('terminal_insertion_site')
                        elif not u.get('performance') and len(extra_ending)==1 and alternative==expected and not any(
                            retake['identity']==jobs.take_selection(u)
                            and 'unstable_ending_observation' in retake.get('reasons',())
                            for retake in state['retakes']
                        ):
                            endings.append((u,row['pcm_sha256'],expected,extra_ending[0]))
                        if shared & {'terminal_word_insertion','terminal_insertion_site'}:
                            terminal_endings={'expected_token_index':len(expected),
                                              'primary':list(extra_ending),'secondary':list(suffix)}
                    replacement = None
                    if not shared and final and not row.get('observation_warnings'):
                        if jobs.counted_beat_retake(j,u):
                            replacement = 'count_replacement_unconfirmed'
                        elif jobs.copula_retake(j,u):
                            replacement = 'copula_replacement_unconfirmed'
                        elif jobs.interface_rarity_retake(j,u):
                            replacement = 'interface_rarity_unconfirmed'
                    if replacement:
                        # This is another attempt at the original corroborated
                        # repair. Both readers still need to clear the new take.
                        second_read = qa_cache.reading(u,row,other,{},confirming_observer)
                        if second_read['timing_valid'] and (
                                comparison_tokens(first)!=comparison_tokens(u['text'])
                                or not second_read['matches_reading']):
                            shared.add(replacement)
                    if shared:
                        witness = {'pcm_sha256':row['pcm_sha256'],
                                   'observer_sha256':[key(observer),key(confirming_observer)]}
                        if 'internal_gap' in shared:
                            witness['parenthetical_spans'] = speech_text.parenthetical_losses(u,first,second)
                        if sites:
                            witness['sites']=[[start,end,list(words)] for start,end,words in sorted(sites)]
                        if terminal_endings:
                            witness['terminal_endings']=terminal_endings
                        if counted_beats:
                            witness['counted_beat_spans'] = counted_beats
                        if copulas:
                            witness['copula_spans'] = copulas
                        if interface_rarity:
                            witness['interface_rarity'] = interface_rarity
                        if narration_neighbor:
                            witness['narration_context_neighbor'] = narration_neighbor
                        confirmed.append((u,shared,witness))
                        # Downgraded leads should not stop a search for higher-priority
                        # or earlier same-priority candidates.
                        if bounded and retake_priority(shared)<=priorities[u['id']]:
                            eligible.add(jobs.take_selection(u))
                if not confirming_observer:
                    return []
                if bounded:
                    order = {row['utterance']:index for index,(row,*_) in enumerate(candidates)}
                    confirmed.sort(key=lambda item:order[item[0]['id']])
                    endings.sort(key=lambda item:order[item[0]['id']])
            if endings and len(confirmed)+len(state['retakes'])<max_retakes:
                progress('checking_disputed_endings',candidates=len(endings))
                try:
                    with writer():
                        probes = qa_cache.ending_padding(store,current(),
                            [(unit,pcm) for unit,pcm,_,_ in endings],python,model,observer)
                except Error as exc:
                    if exc.code not in ('asr_environment','asr_failed','asr_contract',
                                        'asr_diagnostic_memory','asr_diagnostic_failed'):
                        raise
                    state['ending_probe_error'] = exc.code
                else:
                    for unit,pcm,expected,added in endings:
                        probe = probes[unit['id']]
                        padded = comparison_tokens(notation_observation(unit['text'],probe['observed']))
                        padded_ending = extra_final_words(expected,padded)
                        alternate = padded_ending[0] if len(padded_ending)==1 else None
                        if padded==expected or alternate and alternate!=added:
                            witness = {'pcm_sha256':pcm,'observer_sha256':[key(observer),key(confirming_observer)],
                                       'ending_probe':{**probe,'original_extra_word':added,
                                                       'padded_extra_word':alternate}}
                            confirmed.append((unit,{'unstable_ending_observation'},witness))
            return confirmed
        def recover(confirmed, *, incomplete=False):
            nonlocal owner
            omitted = []
            changed = False
            # Keep one attempt for the full comparison, where every passage can compete.
            limit = max_retakes - int(incomplete)
            def priority(item):
                unit,reasons,_ = item
                return retake_priority(reasons,reaction=bool(unit.get('reaction')))

            for u,reasons,witness in sorted(confirmed,key=priority):
                identity=jobs.take_selection(u)
                if len(state['retakes'])>=limit or sum(r['identity']==identity for r in state['retakes'])>=2:
                    if u.get('reaction'):
                        omitted.append((u['id'],witness))
                    continue
                before=current()
                evidence = 'reaction_disagreement' if u.get('reaction') else 'word_disagreement'
                wait_writer(lambda:jobs.repair(store,jid,retake=u['id'],expect_revision=before['revision'],
                                               automatic={'limit':max_retakes,'reasons':sorted(reasons),
                                                          evidence:witness}))
                fault('after_automatic_retake_commit')
                j=store.get(jid);state['retakes']=j['automatic_retakes']
                owner=binding(j);state.update(binding=owner,plan_sha256=j['plan']['plan_sha256']);progress('bounded_retake_queued')
                changed = True
            if omitted:
                before=current()
                j=wait_writer(lambda:jobs.omit_reactions(store,jid,omitted,expect_revision=before['revision']))
                fault('after_reaction_omission_commit')
                owner=binding(j)
                state.update(binding=owner,plan_sha256=j['plan']['plan_sha256'])
                progress('reaction_omitted',omitted_reactions=len(j['plan']['reaction_omissions']))
                changed = True
            return changed
        def source_hold():
            with writer():
                j=current();j['status']='needs_review';j['error']={'code':'source_review','message':'Source regions remain unresolved; verified clear speech is retained.','action':'Inspect the source locations and apply a source-supported repair.'}
                record_run_metrics(j)
                store.save(j)
            progress('source_review',source_locations=len(j['plan']['issues']),publication_attempted=False)
            return jobs.summary(store,j)
        with writer():
            latest=store.get(jid)
            if latest['revision']!=job['revision'] or binding(latest)!=starting_binding:
                raise Error('pipeline_plan_changed','The saved job changed before this pipeline started.')
            if actors_prepared:
                reference_progress()
                for field in ('actor_references','cast_voices','cast_voice_selections'):
                    latest[field]=job[field]
            latest['backend']=job['backend']
            if 'quote_timing_models' in job:
                latest['quote_timing_models']=job['quote_timing_models']
            # Clip keys depend on continuations before the first synthesis batch.
            if 'continued_dialogue' in job:
                latest['continued_dialogue']=job['continued_dialogue']
            else:
                latest.pop('continued_dialogue',None)
            if performance_bound or actors_prepared:
                latest['plan']=job['plan']
                writejson(store.path(latest)/'plan.json',latest['plan'])
            job=latest
            state['retakes']=job.setdefault('automatic_retakes',state.get('retakes',[]))
            if job['status']=='cancelled':raise Error('cancelled','This job was cancelled.')
            if (job.get('error') or {}).get('code')=='user_paused':job['error']=None;job['status']='queued'
            passage_audition.restore_job(store,job)
            job['audio_gate']=True;store.save(job)
        try:
            while True:
                batch_completed=None
                j=current()
                if j['plan']['issues'] and not prepare_clear:return source_hold()
                required={jobs.clip_key(u,j):u for u in j['plan']['utterances']}
                missing={k for k,u in required.items() if not jobs.valid_take(store,j,u,k)}
                if existing_clips is None:
                    existing_clips = required.keys() - missing
                progress('rendering' if missing and not saved_only else 'observing',
                         total_unique_takes=len(required),remaining_unique_takes=len(missing))
                if missing and not saved_only:
                    budget=batch_takes if max_new_takes is None else min(batch_takes,max_new_takes-generated)
                    if budget<=0:
                        progress('paused_at_run_limit');return finish_without_publication()
                    result=wait_writer(lambda:jobs.render(store,jid,max_new_takes=budget,**({'engine_session':engine_session} if resident else {})))
                    # Rendering has returned only after all this batch's streams
                    # finished and their complete PCM was durably committed.
                    batch_completed=time.monotonic()
                    batch_metrics = result.get('metrics',{})
                    generated += batch_metrics.get('clips_rendered',0)
                    retries += batch_metrics.get('retries',0)
                    j=current()
                selected=[];seen=set();unrendered=False
                for u in j['plan']['utterances']:
                    k=jobs.clip_key(u,j)
                    if k in seen:continue
                    seen.add(k);receipt=jobs.valid_take(store,j,u,k)
                    if not receipt:unrendered=True
                    if receipt and (saved_only or state['observed_pcm'].get(k)!=receipt['sha256']):
                        selected.append(u)
                if isinstance(model,Recipe) and engine_session is not None:
                    if not unrendered:
                        engine_session.release()
                    elif selected and (memory_available() or 0)<BOOK_RAM_HEADROOM:
                        progress('speech_check_deferred',reason='Waiting for synthesis to release system memory.')
                        selected=[]
                if selected:
                    progress('observing',pending_unique_observations=len(selected))
                    rows,observed_identity=observe(selected,model)
                    if qa_cache.model_fingerprint(observer) and observed_identity!=observer:
                        raise Error('asr_environment_changed','The primary speech checker changed during the job.',
                                    f'Run hamr resume {jid} with the current checker.')
                    for u,row in zip(selected,rows):state['observed_pcm'][jobs.clip_key(u,j)]=row['pcm_sha256']
                    progress('observations_checkpointed',observed_unique_takes=len(state['observed_pcm']),pending_unique_observations=0)
                    # Catch critical omissions in clear work now, rather than
                    # waiting for every remaining chapter to finish. This is
                    # still partial evidence and never publication approval.
                    early=[{'utterance':r['utterance'],'pcm_sha256':r['pcm_sha256'],
                            'comparison_text':spoken_observation(r,u)} for r,u in zip(rows,selected)]
                    early_capacity = unrendered and len(state['retakes'])<max_retakes-1
                    if early_capacity or len(selected)==len(required):
                        confirmed=retake_candidates(early,current(),incomplete=unrendered)
                        recover(confirmed,incomplete=unrendered)
                j=current()
                required={jobs.clip_key(u,j):u for u in j['plan']['utterances']}
                remaining=[k for k,u in required.items() if not jobs.valid_take(store,j,u,k)]
                progress(state['phase'],remaining_unique_takes=len(remaining))
                if remaining:
                    if max_new_takes is not None and generated>=max_new_takes:
                        progress('paused_at_run_limit',remaining_unique_takes=len(remaining));return finish_without_publication()
                    if resident and batch_rest_seconds:
                        now=time.monotonic()
                        credit=min(batch_rest_seconds,max(0,now-batch_completed)) if overlap_batch_rest and batch_completed is not None else 0
                        deadline=now+batch_rest_seconds-credit
                        progress('resident_rest',batch_rest_seconds=batch_rest_seconds,overlap_batch_rest=overlap_batch_rest,
                                 post_render_seconds_counted_as_rest=credit,additional_rest_seconds=max(0,deadline-now))
                        checked_token=None
                        while time.monotonic()<deadline:
                            # Keep cancellation/code checks prompt without
                            # repeatedly decoding a large unchanged source graph.
                            token=store.change_token()
                            if token!=checked_token:
                                current();checked_token=token
                            else:current_code()
                            time.sleep(min(.25,max(0,deadline-time.monotonic())))
                        current()  # A fresh full check before the next iteration.
                    continue
                if j['plan']['issues']:return source_hold()
                progress('required_QA')
                wait_writer(lambda:qa.check(store,jid,python,model,all_clips=True,require_review=True,
                                            second_model=second_model));j=current()
                if second_model and (len(state['retakes'])<max_retakes
                                     or any(u.get('reaction') for u in j['plan']['utterances'])):
                    report=loadjson(store.path(j)/f'qa-r{j["revision"]}.json')
                    # Advisory filtering and automatic repair are separate. Preserve the
                    # corroborated recovery paths for compact narration and lost words.
                    candidates = []
                    for unit,row in zip(j['plan']['utterances'],report['rows'],strict=True):
                        if row['flags']:
                            candidates.append(row)
                        elif (row.get('diagnostic_reasons') and not row.get('alert_readbacks')
                              and not row.get('word_boundary_only')
                              and not row.get('cast_name_dispute')
                              and (narration_retake.short_text(unit)
                                   or jobs.counted_beat_retake(j,unit) or jobs.copula_retake(j,unit)
                                   or jobs.interface_rarity_retake(j,unit)
                                   or any(edit['operation']!='replace' or len(edit['expected'])==len(edit['observed'])>1
                                          for edit in row.get('residual_word_edits',())))):
                            candidates.append({**row,'flags':row['diagnostic_reasons']})
                    if recover(retake_candidates(candidates,j,final=True)):
                        continue
                if engine_session is not None:
                    engine_session.release()
                progress('assembling')
                result=wait_writer(lambda:jobs.render(store,jid,allow_synthesis=False,record_run_metrics=record_run_metrics))
                progress('complete' if result['status']=='ready' else 'publication_held',output=result['output'],acceptances_added=0)
                if result['status']!='ready':
                    return finish_without_publication()
                return jobs.summary(store,current())
        except BaseException as exc:
            progress('interrupted' if isinstance(exc,KeyboardInterrupt) else 'stopped',error=str(exc),automatic_boot_resume=False)
            if isinstance(exc,KeyboardInterrupt):
                with writer():
                    j=store.get(jid)
                    if j['status'] not in ('ready','cancelled'):
                        j['status']='paused';j['error']={'code':'pipeline_interrupted','message':'The pipeline stopped; committed audio and observations are retained.','action':f'hamr run {jid} with the saved observer options'};store.save(j)
            raise
