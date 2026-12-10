"""A rejected legacy actor can explicitly migrate without recasting the book."""
from copy import deepcopy

import pytest

from audiobook import cast_actor,cast_dossier_repair,cast_feedback,cast_imagination,cast_reference,cast_review,cast_tickets,full_cast,jobs
from audiobook.core import Error,RATE,digest,key,writejson
from audiobook.planner import RULES
from test_cast_prepare_imagination import preparation,legacy_preparation
from test_cast_analysis import local_model
from test_cast_reference import fake_transport


@pytest.fixture(params=[True,False])
def recorded_legacy(preparation,request,monkeypatch):
    doc,store,policy,checkpoint,prepare,events=preparation
    if not request.param:
        policy['full_cast']['roles']['jon'].pop('voice')
    legacy=legacy_preparation(preparation)
    current=prepare()
    job=store.get(jobs.create(store,checkpoint.with_name('quay.txt'),'cast:james-burke',current)['job'])
    audio,transport=fake_transport(monkeypatch)
    job['backend']={'test':'Breeze'}
    assert cast_reference.prepare(store,job,'python','asr',None,transport)
    full_cast.bind(store,job)
    job['clips']={u['id']:jobs.clip_key(u,job) for u in job['plan']['utterances']}
    store.save(job)
    events.clear()
    return store,store.get(job['id']),legacy,events,audio,transport


def recast(role='mira',**fields):
    return {'action':'recast','role':role,'reason':'The old voice misses the character.',**fields}


def test_recast_carries_saved_preferences_through_the_normal_creative_worker(recorded_legacy,tmp_path):
    store,before,_,events,_,_=recorded_legacy
    preference=cast_review.comment(store,before['id'],before['revision'],'mira','voice',
                                  'Higher and softer, but clear; neither breathy nor sensual.')
    temperament=cast_review.comment(store,before['id'],before['revision'],'mira','direction',
                                   'Keep her silly, aloof and playful.')
    cast_review.comment(store,before['id'],before['revision'],'jon','voice','A low, rough voice.')
    operation=recast(reason='The old-fashioned accent is wrong. Preserve the eccentricity.')
    preview=cast_review.preview(store,before['id'],before['revision'],operation)
    assert store.get(before['id'])==before and not events
    scope=preview['cast_file']['analysis']['actors']['creative_casting_roles']['mira']
    history=scope['feedback_history']
    assert [r['id'] for r in history]==[preference['id'],temperament['id']]
    assert [r['comment'] for r in history]==[preference['comment'],temperament['comment']]
    assert all(r['role']=='mira' and r['reference_sha256']==preference['reference_sha256'] for r in history)
    assert history[0]['source_binding']==key(preference)
    cast_review.apply(store,before['id'],before['revision'],operation,preview['preview_sha256'])
    changed=store.get(before['id']);recipe=changed['plan']['policy']['full_cast']
    refreshed=cast_dossier_repair.refresh(store,jobs.document(changed),recipe,RULES,
                                         tmp_path/'review-history-worker.json',actor_roles=['mira'])
    expected=cast_feedback.rejected_actor(operation['reason'],history=history)
    requests=[r for r in events if isinstance(r,dict) and r.get('casting_feedback')==expected]
    assert any('character_material' in r for r in requests)
    assert any('proposed_casting' in r for r in requests)
    assert any(r.get('pronunciation_fixed') for r in requests)
    assert refreshed['analysis']['dossier']==recipe['analysis']['dossier']
    assert cast_dossier_repair.reading_layout(changed['plan'])==cast_dossier_repair.reading_layout(before['plan'])
    assert changed['cast_voices']['jon']==before['cast_voices']['jon']


def test_new_same_role_feedback_invalidates_a_recast_preview(recorded_legacy):
    store,before,_,_,_,_=recorded_legacy
    cast_review.comment(store,before['id'],before['revision'],'mira','voice','Keep the clear tone.')
    operation=recast(reason='Use a contemporary accent.')
    preview=cast_review.preview(store,before['id'],before['revision'],operation)
    cast_review.comment(store,before['id'],before['revision'],'mira','voice','Keep the softer voice too.')
    with pytest.raises(Error,match='changed after this preview'):
        cast_review.apply(store,before['id'],before['revision'],operation,preview['preview_sha256'])
    assert store.get(before['id'])==before


def test_imported_review_history_is_bound_and_survives_another_recast(recorded_legacy):
    store,before,_,_,_,_=recorded_legacy
    record={'id':'external:earlier-choice','role':'mira','area':'voice','choice':'B',
            'comment':'A higher, softer clear voice.','origin':'audition_review',
            'source_binding':key('exact archived review and samples')}
    operation=recast(reason='Replace the antique accent.',feedback_history=[record])
    recipe=cast_review.edited_recipe(before,operation,store=store)
    original_recipe=deepcopy(recipe)
    first=recipe['analysis']['actors']['creative_casting_roles']['mira']
    assert first['feedback_history'][0]['source_binding']==record['source_binding']
    clone=deepcopy(before);clone['plan']['policy']['full_cast']=recipe
    second=cast_review.edited_recipe(clone,recast(reason='Keep those qualities; try another realization.'),store=store)
    history=second['analysis']['actors']['creative_casting_roles']['mira']['feedback_history']
    assert history[0]==first['feedback_history'][0]
    assert any(r['origin']=='previous_recast_request' and r['comment']==operation['reason'] for r in history)
    assert recipe==original_recipe
    for invalid in [{**record,'role':'jon'},{**record,'comment':'','choice':None},{**record,'source_binding':'not a hash'}]:
        with pytest.raises(Error):
            cast_review.edited_recipe(before,recast(feedback_history=[invalid]),store=store)


def test_feedback_history_keeps_origins_and_legacy_prompt_binding():
    assert 'history' not in cast_feedback.rejected_actor('UK')
    row={'id':'old','role':'mira','area':'direction','comment':'Playful, soft and clear.','choice':'A'}
    history=cast_feedback.review_history('mira',[row])
    assert cast_feedback.review_history('mira',history,[row])==history
    newer={**row,'comment':'Still playful; use a brighter tone.'}
    changed=cast_feedback.review_history('mira',history,[newer])
    assert len(changed)==1 and changed[0]['source_binding']==key(newer)
    choice=cast_feedback.review_history('mira',[{**row,'id':'choice-only','comment':'','choice':'A'}])
    assert choice[0]['comment']=='' and choice[0]['choice']=='A'
    payload=cast_feedback.rejected_actor('The recording sounds antique.',history=history)
    assert cast_feedback.HISTORY in cast_feedback.guidance('Original.',{'casting_feedback':payload})


@pytest.mark.parametrize('reason',['UK','Too old; make her a lively young adult.'])
def test_recast_previews_then_replaces_one_legacy_actor_through_normal_resume(recorded_legacy,tmp_path,reason):
    store,before,legacy,events,audio,transport=recorded_legacy
    operation=recast(reason=reason,brief='A playful young woman with a clear contemporary American voice.')
    preview=cast_review.preview(store,before['id'],before['revision'],operation)
    assert store.get(before['id'])==before and not events
    assert {row['after']['speaker'] for row in preview['affected']}=={'mira'}
    assert all(row['after']['reference_pending'] for row in preview['affected'])
    assert preview['cast_dossier_refresh']=={'state':'pending','roles':['mira'],'voice_only':True}
    assert preview['same_requests']==sum(u['cast']['speaker']!='mira' for u in before['plan']['utterances'])
    with pytest.raises(Error,match='changed after this preview'):
        cast_review.apply(store,before['id'],before['revision'],recast(reason='A different reason.'),preview['preview_sha256'])
    assert store.get(before['id'])==before
    cast_review.apply(store,before['id'],before['revision'],operation,preview['preview_sha256'])
    changed=store.get(before['id']);recipe=changed['plan']['policy']['full_cast']
    actors=recipe['analysis']['actors']
    assert 'creative_casting_revision' not in actors
    assert set(actors['creative_casting_roles'])=={'mira'}
    assert actors['creative_casting_roles']['mira']['generation']==1
    assert actors['creative_casting_roles']['mira']['feedback_decision']=='rejected'
    history,=changed['cast_recast_history']
    assert history['actor_reference']==before['actor_references']['mira']
    assert history['voice']==before['cast_voices']['mira']
    assert history['profile']==legacy['actors']['profiles']['mira']
    assert history['reason']==operation['reason']
    assert 'mira' not in changed['actor_references']
    for field in ('actor_references','cast_voices','cast_voice_selections'):
        assert changed.get(field,{}).get('jon')==before.get(field,{}).get('jon')
    assert cast_dossier_repair.reading_layout(changed['plan'])==cast_dossier_repair.reading_layout(before['plan'])
    assert cast_reference.stale_roles(changed)==['mira']
    assert cast_tickets.inspect(store)['tickets']==[]
    # This is the ordinary voice-only dossier worker followed by its normal replan.
    refreshed=cast_dossier_repair.refresh(store,jobs.document(changed),recipe,RULES,
                                         tmp_path/'recast-worker.json',actor_roles=['mira'])
    assert set(refreshed['analysis']['actors']['creative_personas'])=={'mira'}
    assert refreshed['analysis']['dossier']==recipe['analysis']['dossier']
    assert refreshed['analysis']['decisions']==recipe['analysis']['decisions']
    requests=[e for e in events if isinstance(e,dict)]
    feedback = cast_feedback.rejected_actor(operation['reason'])
    assert len([e for e in requests if e.get('casting_feedback')==feedback])>=7
    assert any(e.get('casting_feedback')==feedback and 'character_material' in e for e in requests)
    assert any(e.get('casting_feedback')==feedback and e.get('pronunciation_fixed') for e in requests)
    if 'jon' in legacy['actors']['profiles']:
        assert refreshed['analysis']['actors']['profiles']['jon']==legacy['actors']['profiles']['jon']
    jobs.repair(store,changed['id'],cast_policy=refreshed,_dossier_refresh_from=changed['updated'])
    ready=store.get(changed['id'])
    assert 'cast_dossier_refresh' not in ready
    assert ready['plan']['full_cast']['dossiers']['mira']['actor_proposal']['creative_casting']['status']=='ready'
    assert set(cast_reference.pending(ready))=={'mira'}
    assert cast_dossier_repair.reading_layout(ready['plan'])==cast_dossier_repair.reading_layout(before['plan'])
    for field in ('actor_references','cast_voices','cast_voice_selections'):
        assert ready.get(field,{}).get('jon')==before.get(field,{}).get('jon')
    old_requests={u['id']:jobs.clip_key(u,before) for u in before['plan']['utterances'] if u['cast']['speaker']!='mira'}
    assert {u['id']:jobs.clip_key(u,ready) for u in ready['plan']['utterances'] if u['cast']['speaker']!='mira'}==old_requests
    prior_takes=len([e for e in audio if isinstance(e,tuple) and e[0]=='take'])
    assert cast_reference.prepare(store,ready,'python','asr',None,transport)
    takes=[e for e in audio if isinstance(e,tuple) and e[0]=='take'][prior_takes:]
    assert takes and all(e[2] not in cast_reference.SEEDS for e in takes)
    full_cast.bind(store,ready)
    assert ready['actor_references']['mira']['voice']['reference_sha256']!=before['actor_references']['mira']['voice']['reference_sha256']
    assert ready['cast_voices']['jon']==before['cast_voices']['jon']
    assert ready['cast_recast_history']==changed['cast_recast_history']


def test_legacy_feedback_binding_is_preserved_and_new_decisions_are_validated():
    scope={'generation':1,'reference_seed_offset':2,'request_sha256':key('saved request'),
           'feedback':'UK'}
    ledger={'creative_casting_roles':{'mira':scope}}
    before=deepcopy(ledger)
    assert cast_actor.creative_roles(ledger)==before['creative_casting_roles']
    assert ledger==before
    prompt='Original saved prompt.'
    assert cast_feedback.guidance(prompt,{'casting_feedback':{
        'about':'previous_actor','comment':'UK'}})==prompt
    for decision in ('accepted',None,True):
        with pytest.raises(Error,match='recasting request is invalid'):
            cast_actor.creative_roles({'creative_casting_roles':{
                'mira':{**scope,'feedback_decision':decision}}})


def test_scoped_creative_recast_does_not_enable_inference_for_unrelated_sparse_roles(preparation):
    doc,_,policy,_,_,_=preparation
    analysis=full_cast.Analysis(doc,policy['full_cast'],identity_revision=434)
    # Supply a deliberately old, sparse edition with no global inference flag.
    analysis.roles['jon'].pop('voice',None)
    actors={'revision':cast_actor.REVISION,'profiles':{},'creative_casting_roles':{
        'mira':{'generation':1,'reference_seed_offset':2,'request_sha256':key('test request'),
                'feedback':'Preserve the playful character.'}}}
    assert not cast_actor.casting_inference_enabled(analysis)
    biographies=cast_actor.voice_biographies(analysis,{},actors=actors)
    assert set(biographies)=={'mira'}
    assert biographies['mira']['claims']==[] and biographies['mira']['sections']==[]
    assert any('boat is ready' in row['words'] for row in biographies['mira']['casting_dialogue']['samples'])
    from test_cast_imagination import Model
    class Reader(Model):
        def decide(self,messages,schema,budget):
            fields=schema['properties']
            if set(fields)=={'culture','basis','cue'}:
                return {'culture':'General American','basis':'setting','cue':'A test setting.'},{}
            if set(fields)=={'placement','cue'}:
                return {'placement':'feminine','cue':'A test actor.'},{}
            return super().decide(messages,schema,budget)
    cast_actor.complete(Reader,[],analysis,actors,lambda *_:None)
    assert set(actors['profiles'])=={'mira'}
    assert set(actors['creative_personas'])=={'mira'}
    assert 'casting_inference_revision' not in actors and 'creative_casting_revision' not in actors
    assert cast_actor.creative_current(actors)


def test_repeated_recast_keeps_persona_history_and_moves_past_the_previous_reference_seed(recorded_legacy,tmp_path):
    store,before,_,events,_,_=recorded_legacy
    def apply(operation):
        saved=store.get(before['id']);preview=cast_review.preview(store,saved['id'],saved['revision'],operation)
        cast_review.apply(store,saved['id'],saved['revision'],operation,preview['preview_sha256'])
        changed=store.get(saved['id'])
        result=cast_dossier_repair.refresh(store,jobs.document(changed),changed['plan']['policy']['full_cast'],RULES,
                                             tmp_path/f"worker-{changed['revision']}.json",actor_roles=['mira'])
        jobs.repair(store,changed['id'],cast_policy=result,_dossier_refresh_from=changed['updated'])
        return store.get(saved['id'])
    first=apply(recast())
    old=deepcopy(first['plan']['policy']['full_cast']['analysis']['actors']['creative_personas']['mira'])
    first['actor_references']['mira']={'status':'palette_fallback','take':{'seed':117}}
    store.save(first);events.clear()
    second=apply(recast())
    actors=second['plan']['policy']['full_cast']['analysis']['actors']
    assert actors['creative_casting_roles']['mira']['generation']==2
    assert actors['creative_personas']['mira']['previous_generations']==[old]
    proposal=second['plan']['full_cast']['dossiers']['mira']['actor_proposal']
    assert min(cast_reference.SEEDS)+proposal['reference_seed_offset']>117
    assert len(second['cast_recast_history'])==2
    assert second['cast_recast_history'][0]==first['cast_recast_history'][0]


def test_recast_of_a_selected_narrator_voice_releases_old_clips_even_before_the_actor_is_ready(recorded_legacy):
    store,before,_,_,_,_=recorded_legacy
    # An explicit narrator choice can produce the exact temporary fallback request.
    before['plan']['policy']['full_cast']['roles']['jon']['voice']='narrator'
    before['plan']['full_cast']['roles']=deepcopy(before['plan']['full_cast']['roles'])
    next(row for row in before['plan']['full_cast']['roles'] if row['id']=='jon')['voice']='narrator'
    before['actor_references'].pop('jon',None)
    before['cast_voices'].pop('jon',None);before['cast_voice_selections'].pop('jon',None)
    full_cast.bind(store,before)
    before['clips']={u['id']:jobs.clip_key(u,before) for u in before['plan']['utterances']}
    store.save(before)
    operation=recast('jon');preview=cast_review.preview(store,before['id'],before['revision'],operation)
    cast_review.apply(store,before['id'],before['revision'],operation,preview['preview_sha256'])
    after=store.get(before['id']);history,=after['cast_recast_history']
    target={u['id'] for u in before['plan']['utterances'] if u['cast']['speaker']=='jon'}
    assert set(history['clips'])==target
    assert target.isdisjoint(after['clips'])
    assert after['cast_voice_selections']['jon']=='narrator'
    assert 'voice' not in after['plan']['policy']['full_cast']['roles']['jon']
    assert after['cast_dossier_refresh']=={'state':'pending','roles':['jon'],'voice_only':True}
    assert after['actor_references']['mira']==before['actor_references']['mira']


def test_recast_worker_resumes_without_repeating_the_completed_concept(recorded_legacy,tmp_path,monkeypatch):
    store,before,_,events,_,_=recorded_legacy
    operation=recast();preview=cast_review.preview(store,before['id'],before['revision'],operation)
    cast_review.apply(store,before['id'],before['revision'],operation,preview['preview_sha256'])
    changed=store.get(before['id']);config=changed['plan']['policy']['full_cast']
    checkpoint=tmp_path/'interrupted-worker.json'
    def refresh():
        return cast_dossier_repair.refresh(store,jobs.document(changed),config,RULES,checkpoint,actor_roles=['mira'])
    def interrupt(stage):
        if stage=='after_cast_persona_imagination':raise InterruptedError
    with monkeypatch.context() as control:
        control.setattr(cast_dossier_repair,'fault',interrupt)
        with pytest.raises(InterruptedError):refresh()
    result=refresh()
    assert cast_actor.creative_current(result['analysis']['actors'])
    concepts=[e for e in events if isinstance(e,dict) and 'character_material' in e
              and 'casting_concept' not in e and 'proposed_casting' not in e]
    assert len(concepts)==1
    assert store.get(before['id'])==changed


def test_a_rejected_creative_generation_cannot_silently_use_the_narrator(recorded_legacy,tmp_path,monkeypatch):
    store,before,_,_,_,_=recorded_legacy
    operation=recast();preview=cast_review.preview(store,before['id'],before['revision'],operation)
    cast_review.apply(store,before['id'],before['revision'],operation,preview['preview_sha256'])
    changed=store.get(before['id']);config=changed['plan']['policy']['full_cast']
    original=cast_imagination.review
    def incoherent(*args):
        result,observed=original(*args)
        return {**result,'coherence':'incoherent'},observed
    monkeypatch.setattr(cast_imagination,'review',incoherent)
    refreshed=cast_dossier_repair.refresh(store,jobs.document(changed),config,RULES,
                                         tmp_path/'rejected-worker.json',actor_roles=['mira'])
    with pytest.raises(Error,match='still has source evidence awaiting review'):
        jobs.repair(store,changed['id'],cast_policy=refreshed,_dossier_refresh_from=changed['updated'])
    assert store.get(before['id'])==changed
    assert not cast_reference.pending(changed)


def test_rejected_performances_survive_cleanup_until_the_book_is_purged(recorded_legacy):
    store,before,_,_,_,_=recorded_legacy
    unit=next(u for u in before['plan']['utterances'] if u['cast']['speaker']=='mira')
    clip=before['clips'][unit['id']];folder=store.root/'clips'/clip;folder.mkdir(parents=True)
    pcm=b'\x00\x00'*240
    (folder/'audio.pcm').write_bytes(pcm)
    writejson(folder/'receipt.json',{'key':clip,'samples':240,'sample_rate':RATE,
                                    'seconds':240/RATE,'sha256':digest(pcm)})
    operation=recast();preview=cast_review.preview(store,before['id'],before['revision'],operation)
    cast_review.apply(store,before['id'],before['revision'],operation,preview['preview_sha256'])
    assert str(folder) not in jobs.cleanup(store)['candidates']
    jobs.cleanup(store,apply=True)
    assert (folder/'audio.pcm').read_bytes()==pcm
    assert str(folder) in jobs.cleanup(store,purge_job=before['id'])['candidates']


@pytest.mark.parametrize('operation',[recast('narrator'),recast('unknown'),recast(reason=''),
                                    recast(brief=[]),recast(extra=True)])
def test_invalid_recast_is_read_only(preparation,operation):
    doc,store,_,checkpoint,prepare,_=preparation
    job=store.get(jobs.create(store,checkpoint.with_name('quay.txt'),'cast:james-burke',prepare())['job'])
    with pytest.raises(Error):cast_review.preview(store,job['id'],job['revision'],operation)
    assert store.get(job['id'])==job
