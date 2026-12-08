"""Book-relative actor references stay fixed across the ordinary job lifecycle."""
import json
from pathlib import Path

import numpy as np
import pytest

from audiobook import cast_reference, cli, full_cast, jobs
from audiobook.core import Store, key
from audiobook.cast_review import apply, edited_recipe, preview


def create_reference_job(store,source,policy,*,rules='faithful-552'):
    from functools import partial

    with pytest.MonkeyPatch.context() as control:
        control.setattr(jobs,'finalize_intake',partial(jobs.finalize_intake,rule_revision=rules))
        return jobs.create(store,source,'cast:nigel-thornberry',policy)


def prepared(tmp_path, *, rules='faithful-552'):
    source=tmp_path/'scenes.txt'
    source.write_text('“Bring the lantern,” Mira said.\n\n“Keep it high,” Jon replied to Mira.\n')
    store=Store(tmp_path/'state')
    # These lifecycle controls retain the historical source-only designs. The
    # current inference-required path has its own pending-design control below.
    queued=create_reference_job(store,source,{'full_cast':{}},rules=rules)
    job=store.get(queued['job'])
    roles={row['label']:row['id'] for row in job['plan']['full_cast']['roles'] if row['id']!='narrator'}
    assert {'Mira','Jon'} <= roles.keys()
    for name,role in roles.items():
        job['plan']['full_cast']['dossiers'][role]['actor_proposal']={
            'status':'proposed','input_sha256':key(name),
            'reference_direction':f'An expressive, natural delivery for {name}.'}
    job['backend']={'test':'Breeze'}
    store.save(job)
    return store,job,roles



@pytest.mark.parametrize('authority', ['editorial', 'edition_direction', 'explicit_voice'])
def test_saved_reference_plans_only_send_supported_pronunciation(authority):
    from audiobook.cast_actor import EDITORIAL_ACCENT
    from audiobook.cast_reference import proposed, reference_fields, reference_recipes

    plain = 'Use a warm speaking voice.'
    after = ' Give short replies a quick lift.'
    old = plain + ' ' + EDITORIAL_ACCENT + after
    original = {'status':'proposed','profile':{'accent_authority':authority},
                'input_sha256':'actor-dossier','reference_direction':old}
    job = {'plan':{'full_cast':{'dossiers':{'role':{'actor_proposal':original}}}}}
    candidate = proposed(job,'role')
    expected = plain + after if authority=='editorial' else old
    assert reference_fields(candidate,42)['instruction']==expected
    old_recipe = reference_recipes({}, {'role':original})[-1]
    new_recipe = reference_recipes({}, {'role':candidate})[-1]
    assert (old_recipe!=new_recipe)==(authority=='editorial')
    assert original['reference_direction']==old

def test_status_checks_binding_receipts_and_keeps_bound_takes_during_preparation(tmp_path):
    from audiobook.backend import validate_pcm
    from audiobook.core import RATE, atomic, writejson

    store,job,roles = prepared(tmp_path)
    mira = next(u for u in job['plan']['utterances'] if u['cast']['speaker']==roles['Mira'])
    jon = next(u for u in job['plan']['utterances'] if u['cast']['speaker']==roles['Jon'])
    data = (10000*np.sin(np.arange(RATE)*2*np.pi*220/RATE)).astype('<i2').tobytes()
    for unit in (mira,jon):
        clip = jobs.clip_key(unit,job)
        directory = store.root/'clips'/clip
        _,receipt = validate_pcm(data)
        fingerprint = key(full_cast.voice_identity(full_cast.effective_voice(job,unit)))
        atomic(directory/'audio.pcm',data)
        writejson(directory/'receipt.json',{**receipt,'key':clip,
            'voice_sha256':fingerprint if unit is mira else key('different actor')})
    complete = jobs.summary(store,job)
    assert complete['verified_clips']==1 and complete['total_unique_takes']>=2
    del job['cast_voices'][roles['Jon']]
    del job['cast_voice_selections'][roles['Jon']]
    store.save(job)
    incomplete = jobs.summary(store,job)
    assert incomplete['verified_clips']==1 and incomplete['total_unique_takes'] is None
    assert store.get(job['id'])==job


def fake_transport(monkeypatch, heard=None):
    events=[]
    class Engine:
        def __init__(self,store,backend):
            self.parallel=backend.get('settings',{}).get('parallel',1)
        def __enter__(self):
            events.append('start')
            return self
        def __exit__(self,*_):
            events.append('stop')
        def speech(self,text,voice=None,instruction=None,seed=42,*,cfg_scale=1):
            events.append(('take',instruction,seed,cfg_scale,self.parallel))
            hz=220 if 'Mira' in instruction else 240
            frames=np.arange(5*cast_reference.RATE)
            data=(np.sin(frames*(hz+seed)*2*np.pi/cast_reference.RATE)*12000).astype('<i2').tobytes()
            request = {'transport':'simulated-speech','fields':{'text':text,'instruction':instruction,
                       'seed':str(seed),'cfg_scale':format(cfg_scale,'g')}}
            return data,{'request':request,'request_sha256':key(request),'actual_device':'test'}

    def recognize(python,model,clips):
        assert events[-1]!='start'
        assert events.count('start')==events.count('stop')
        events.append(('check',model,len(clips)))
        return [{'text':heard if heard is not None else cast_reference.SCRIPT,'timing_kind':'unavailable'}
                for _ in clips]
    monkeypatch.setattr(cast_reference.qa_cache,'recognize',recognize)
    monkeypatch.setattr(cast_reference.qa_cache,'observer_identity',lambda *args:{'test':args[1]})
    return events,Engine


def test_checkpoint_reuses_native_takes_and_verified_references(tmp_path,monkeypatch,capsys):
    store,job,roles=prepared(tmp_path)
    events,factory=fake_transport(monkeypatch)
    def fail(point):
        if point=='after_cast_reference_verified':
            raise InterruptedError(point)
    with monkeypatch.context() as interrupted:
        interrupted.setattr(cast_reference,'fault',fail)
        with pytest.raises(InterruptedError):
            cast_reference.prepare(store,job,'python','asr',None,factory)
    assert events.count('start')==1
    assert len([e for e in events if isinstance(e,tuple) and e[0]=='take'])==2
    assert 'actor_references' not in store.get(job['id'])
    args=['--home',str(store.root),'status',job['id']]
    assert cli.main([*args,'--json'])==0
    status=json.loads(capsys.readouterr().out)
    assert status['actor_reference_progress']=={'total_roles':2,'attempted_roles':2,
        'recorded_roles':2,'verified_roles':1,'fallback_roles':0}
    assert status['verified_clips']==0
    assert cli.main(args)==0
    printed=capsys.readouterr().out
    assert 'Character voice preparation' in printed and '2 of 2 recorded · 1 speech-verified' in printed
    assert events.count('start')==1
    wav=next((store.path(job)/'actor-references').glob('*/*.wav'))
    original=wav.read_bytes()
    wav.write_bytes(original[:44])
    counts=cast_reference.saved_progress(store,store.get(job['id']))
    assert counts['recorded_roles']==1
    wav.write_bytes(original)
    resumed=store.get(job['id'])
    assert cast_reference.prepare(store,resumed,'python','asr',None,factory)
    assert events.count('start')==1
    full_cast.bind(store,resumed)
    for label,role in roles.items():
        voice=resumed['cast_voices'][role]
        assert voice['origin']=='book_actor' and Path(voice['reference']).is_file()
        assert resumed['plan']['full_cast']['actor_bindings'][role]['name']==label
        take = resumed['actor_references'][role]['take']
        assert take['request_sha256']==key(take['request']) and take['actual_device']=='test'
        assert take['request']['fields']['instruction']==cast_reference.proposed(resumed,role)['reference_direction']
        unit=next(unit for unit in resumed['plan']['utterances'] if unit['cast']['speaker']==role)
        assert full_cast.effective_voice(resumed,unit)==voice
    assert not cast_reference.pending(resumed)
    mira = resumed['actor_references'][roles['Mira']]['take']
    jon = resumed['actor_references'][roles['Jon']]['take']
    jon.pop('request')
    jon.pop('request_sha256')
    store.save(resumed)
    dossier = ['--home',str(store.root),'cast','dossier',resumed['id'],'--role']
    assert cli.main([*dossier,'Mira','--json'])==0
    record, = json.loads(capsys.readouterr().out)['roles']
    assert record['reference_request']=={'status':'recorded','instruction':'An expressive, natural delivery for Mira.',
        'seed':'42','guidance':'1','device':'test','request_sha256':mira['request_sha256']}
    assert cli.main([*dossier,'Jon'])==0
    assert 'This older reference predates saved Breeze requests.' in capsys.readouterr().out
    mira['request']['fields']['instruction'] = 'A different voice entirely.'
    store.save(resumed)
    assert cli.main([*dossier,'Mira','--json'])==0
    record, = json.loads(capsys.readouterr().out)['roles']
    assert record['reference_request']=={'status':'unavailable'}


@pytest.mark.parametrize(('occupied_by','tagged'),[('narrator',False),('narrator',True),('explicit_role',False)])
def test_resumed_reference_yields_to_a_pinned_voice(tmp_path,monkeypatch,occupied_by,tagged):
    from audiobook.core import filehash

    store,job,roles = prepared(tmp_path)
    events,factory = fake_transport(monkeypatch)
    assert cast_reference.prepare(store,job,'python','asr',None,factory)
    mira = roles['Mira']
    jon = roles['Jon']
    first = job['actor_references'][mira]
    pinned = first['voice']
    if tagged:
        data = Path(pinned['reference']).read_bytes()
        chunk = b'JUNK\x04\x00\x00\x00test'
        marked = tmp_path/'marked.wav'
        marked.write_bytes(data[:4]+(len(data)+len(chunk)-8).to_bytes(4,'little')+data[8:12]+chunk+data[12:])
        pinned = {**pinned,'reference':str(marked),'reference_sha256':filehash(marked)}

    resumed = store.get(job['id'])
    if occupied_by=='narrator':
        resumed['voice'] = pinned
        expected = {'total_roles':2,'attempted_roles':2,'recorded_roles':2,'verified_roles':1,'fallback_roles':0}
    else:
        resumed['plan']['policy']['full_cast']['roles'] = {jon:{'voice':'chosen-voice'}}
        resumed['cast_voices'][jon] = pinned
        resumed['cast_voice_selections'][jon] = 'chosen-voice'
        expected = {'total_roles':1,'attempted_roles':1,'recorded_roles':1,'verified_roles':0,'fallback_roles':0}
    assert cast_reference.saved_progress(store,resumed)==expected
    events.clear()
    assert cast_reference.prepare(store,resumed,'python','asr',None,factory)
    assert [row[2] for row in events if isinstance(row,tuple) and row[0]=='take']==[43]
    replacement = resumed['actor_references'][mira]
    assert replacement['take']['pcm_sha256']!=first['take']['pcm_sha256']
    assert replacement['voice']['transcript']==first['voice']['transcript']
    assert Path(pinned['reference']).is_file()
    if occupied_by=='explicit_role':
        assert resumed['cast_voices'][jon]==pinned and jon not in resumed['actor_references']


@pytest.mark.parametrize('selected', [False, True])
def test_changed_brief_cannot_reuse_an_old_automatic_reference_while_design_is_pending(selected):
    from copy import deepcopy

    role, other = 'character:rejected', 'character:retained'
    previous = {'roles':[{'id':role,'brief':'Earlier direction'}, {'id':other}]}
    original = {'reference_sha256':'rejected-recording'}
    retained = {'reference_sha256':'retained-recording'}
    job = {'plan':{'policy':{'full_cast':{'roles':{
        role:({'voice':'cast:garak'} if selected else {})}}},
        'full_cast':{'identity_revision':435,
            'roles':[{'id':role,'brief':'New direction'}, {'id':other}],
            'dossiers':{role:{'actor_proposal':{'status':'needs_refresh'}}}}},
        'actor_references':{role:{'status':'verified','voice':original},
                            other:{'status':'verified','voice':retained}},
        'cast_voices':{role:original, other:retained},
        'cast_voice_selections':{role:('cast:garak' if selected else 'automatic'),other:'automatic'}}
    before = deepcopy(job)

    assert cast_reference.proposed(job,role) is None
    assert cast_reference.discard_edited_references(job,previous)==(set() if selected else {role})
    if selected:
        assert job==before
    else:
        for field in ('actor_references','cast_voices','cast_voice_selections'):
            assert job[field]=={other:before[field][other]}
        assert job['plan']==before['plan']


def test_current_brief_edit_releases_rejected_reference_before_design_is_ready(tmp_path,monkeypatch):
    from audiobook.core import Error

    store,job,roles=prepared(tmp_path,rules='faithful-553')
    _,factory=fake_transport(monkeypatch)
    assert cast_reference.prepare(store,job,'python','asr',None,factory)
    full_cast.bind(store,job)
    store.save(job)
    role,other=roles['Mira'],roles['Jon']
    old_reference=job['cast_voices'][role]
    operation={'action':'role','role':role,'brief':'Use clear close studio acoustics.'}
    draft=preview(store,job['id'],job['revision'],operation)
    assert draft['affected'] and all(row['after'].get('reference_pending') for row in draft['affected'])
    apply(store,job['id'],job['revision'],operation,draft['preview_sha256'])
    revised=store.get(job['id'])
    assert role not in revised['actor_references']
    assert revised['cast_voices'][other]==job['cast_voices'][other]
    assert revised['cast_voices'].get(role)!=old_reference
    assert role in cast_reference.stale_roles(revised)
    with pytest.raises(Error) as error:
        cast_reference.require_current_actors(revised)
    assert error.value.code=='cast_actor_refresh'
    assert Path(old_reference['reference']).is_file()


def test_explicit_brief_refreshes_only_its_automatic_actor(tmp_path,monkeypatch):
    store,job,roles=prepared(tmp_path)
    events,factory=fake_transport(monkeypatch)
    assert cast_reference.prepare(store,job,'python','asr',None,factory)
    full_cast.bind(store,job)
    store.save(job)
    affected = roles['Mira']
    other = roles['Jon']
    brief = 'Adult masculine voice with low pitch and chest resonance.'
    operation = {'action':'role','role':affected,'brief':brief}
    proposal = preview(store,job['id'],job['revision'],operation)
    assert proposal['affected'] and proposal['same_requests']<proposal['total_requests']
    assert all(row['after']['speaker']==affected and row['after']['reference_pending']
               and row['after']['request'] is None for row in proposal['affected'])
    assert store.get(job['id'])['actor_references']==job['actor_references']

    apply(store,job['id'],job['revision'],operation,proposal['preview_sha256'])
    revised = store.get(job['id'])
    assert revised['actor_references']=={other:job['actor_references'][other]}
    assert list(cast_reference.pending(revised))==[affected]
    expected = 'Adult masculine speaking voice. Use low pitch. Use chest-centered resonance.'
    assert cast_reference.proposed(revised,affected)['reference_direction']==expected
    assert cast_reference.prepare(store,revised,'python','asr',None,factory)
    full_cast.bind(store,revised)
    assert revised['actor_references'][affected]['take']['request']['fields']['instruction']==expected
    assert revised['cast_voices'][other]==job['cast_voices'][other]
    assert any(event[:2]==('take',expected) for event in events if isinstance(event,tuple))
    store.save(revised)

    choose = {**operation,'voice':'cast:garak'}
    explicit = preview(store,job['id'],revised['revision'],choose)
    assert all(row['after'].get('reference_pending') is None for row in explicit['affected'])
    apply(store,job['id'],revised['revision'],choose,explicit['preview_sha256'])
    pinned = store.get(job['id'])
    updated_brief = {**operation,'brief':'Use a high-pitched speaking voice.'}
    locked = preview(store,job['id'],pinned['revision'],updated_brief)
    assert locked['same_requests']==locked['total_requests'] and not locked['affected']
    apply(store,job['id'],pinned['revision'],updated_brief,locked['preview_sha256'])
    edited = store.get(job['id'])
    assert edited['cast_voices'][affected]==pinned['cast_voices'][affected]
    assert not cast_reference.pending(edited,{affected})


@pytest.mark.parametrize('issue',['changed_direction','missing_direction','missing_receipt','changed_digest'])
def test_actor_reference_requires_a_matching_transport_receipt(tmp_path,monkeypatch,issue):
    from audiobook.core import Error

    store,job,_=prepared(tmp_path)
    _,factory=fake_transport(monkeypatch)

    class UnverifiedRequest(factory):
        def speech(self,*args,**kwargs):
            data,receipt=super().speech(*args,**kwargs)
            request=receipt['request']
            if issue=='missing_receipt':
                return data,{'actual_device':'test'}
            if issue=='changed_digest':
                receipt['request_sha256']='invalid'
            else:
                if issue=='missing_direction':
                    del request['fields']['instruction']
                else:
                    request['fields']['instruction']='A different reference direction.'
                receipt['request_sha256']=key(request)
            return data,receipt

    with pytest.raises(Error) as caught:
        cast_reference.prepare(store,job,'python','asr',None,UnverifiedRequest)
    assert caught.value.code=='cast_reference_request'
    directory = store.path(job)/'actor-references'
    assert not list(directory.glob('*/*.wav'))
    report, = directory.glob('*/*-request-mismatch.json')
    evidence = json.loads(report.read_text())
    if issue=='missing_receipt':
        assert evidence['actual'] is None
    elif issue=='changed_digest':
        assert evidence['request_sha256']!=key(evidence['actual'])
    else:
        assert evidence['expected']['instruction']!=evidence['actual']['fields'].get('instruction')


@pytest.mark.parametrize('checkpoint',['after_cast_reference_take','after_cast_reference_verified'])
@pytest.mark.parametrize('issue',['changed_direction','missing_receipt'])
def test_resume_rebuilds_a_cached_actor_take_with_the_wrong_request(tmp_path,monkeypatch,checkpoint,issue):
    from audiobook.core import loadjson, writejson

    store,job,roles = prepared(tmp_path)
    events,factory = fake_transport(monkeypatch)

    def interrupt(point):
        if point==checkpoint:
            raise InterruptedError(point)

    with monkeypatch.context() as stopped:
        stopped.setattr(cast_reference,'fault',interrupt)
        with pytest.raises(InterruptedError):
            cast_reference.prepare(store,job,'python','asr',None,factory,only={roles['Mira']})

    stamp, = (store.path(job)/'actor-references').glob('*/42.json')
    receipt = loadjson(stamp)
    original = receipt['request'].copy()
    if issue=='missing_receipt':
        del receipt['request'], receipt['request_sha256']
    else:
        receipt['request'] = {**original,'fields':{**original['fields'],'instruction':'Another actor.'}}
        receipt['request_sha256'] = key(receipt['request'])
    writejson(stamp,receipt)
    verified = stamp.with_name('verified.json')
    if verified.is_file():
        writejson(verified,{**loadjson(verified),'take':receipt})

    recovered = store.get(job['id'])
    assert cast_reference.saved_progress(store,recovered)['recorded_roles']==0
    assert cast_reference.prepare(store,recovered,'python','asr',None,factory,only={roles['Mira']})
    assert [event[1] for event in events if isinstance(event,tuple) and event[0]=='take']==[
        original['fields']['instruction']]*2
    assert recovered['actor_references'][roles['Mira']]['take']['request']==original
    full_cast.bind(store,recovered)
    assert recovered['cast_voices'][roles['Mira']]['origin']=='book_actor'


@pytest.mark.parametrize('recognition',['exact','joined_name','omission','other_name'])
@pytest.mark.parametrize('peer_count',[0,8])
def test_outlying_actor_retry_requires_book_speech_and_resumes(tmp_path,monkeypatch,capsys,recognition,peer_count):
    from audiobook import cast_register
    from audiobook.core import RATE, digest

    names = 'Alice Beth Claire Diane Emma Fiona Grace Helen Isla'.split()[:peer_count+1]
    line = '“Oh, Rowan Blake, the lamp is still burning.”'
    complete = recognition in ('exact','joined_name')
    source = tmp_path/'scene.txt'
    source.write_text('\n\n'.join(f'{name} said, {line}' for name in names),encoding='utf-8')
    store = Store(tmp_path/'state')
    jid = jobs.create(store,source,'cast:nigel-thornberry',{'full_cast':{}})['job']
    job = store.get(jid)
    roles = {row['label']:row['id'] for row in job['plan']['full_cast']['roles'] if row['id']!='narrator'}
    for name,role in roles.items():
        job['plan']['full_cast']['dossiers'][role]['actor_proposal'] = {
            'status':'proposed','input_sha256':key(name),'reference_direction':name,
            'profile':{'pitch':'low','placement':'masculine','age':'adult','resonance':'chest-centered'},
        }
    job['backend'] = {'test':'Breeze'}
    store.save(job)
    heard, pitches, calls, active = {}, {}, [], []

    class Engine:
        def __init__(self,*_):
            pass

        def __enter__(self):
            active.append(self)
            return self

        def __exit__(self,*_):
            active.pop()

        def speech(self,text,voice=None,instruction=None,seed=42,*,cfg_scale=1):
            if voice:
                hz, prior = pitches[voice['reference_sha256']]
                words = text
                if prior==43:
                    words = {'joined_name':text.replace('Rowan Blake','Rowanblake'),
                             'omission':text.replace('still',''),
                             'other_name':text.replace('Rowan Blake','Rowanblack')}.get(recognition,text)
            else:
                hz = (193 if seed==42 else 113) if instruction=='Alice' else 102+3*names.index(instruction)
                words = text
            frames = np.arange((3 if voice else 5)*RATE)
            pcm = (np.sin(frames*hz*2*np.pi/RATE)*12000).astype('<i2').tobytes()
            heard[digest(pcm)] = words
            pitches[digest(cast_reference.wav_bytes(pcm))] = (hz,seed)
            fields = {'text':text,'seed':str(seed),'cfg_scale':format(cfg_scale,'g')}
            if voice:
                fields['ref_text'] = voice['transcript']
            else:
                fields['instruction'] = instruction
            request = {'fields':fields,'reference_audio_sha256':voice['reference_sha256'] if voice else None}
            calls.append((text,seed))
            return pcm,{'request':request,'request_sha256':key(request)}

    def recognize(python,model,clips):
        assert not active
        return [{'text':heard[digest(Path(clip['path']).read_bytes())],'timing_kind':'unavailable'} for clip in clips]

    monkeypatch.setattr(cast_reference.qa_cache,'recognize',recognize)
    monkeypatch.setattr(cast_reference.qa_cache,'observer_identity',lambda *args:{'test':args[1]})
    def break_after_comparison(_):
        raise RuntimeError('stopped after saving the voice comparison')

    monkeypatch.setattr(cast_register,'fault',break_after_comparison)
    if not peer_count:
        original_plan_rule = job['plan']['rule_revision']
        job['plan']['rule_revision'] = 'faithful-133'
        cast_reference.prepare(store,job,'python','one','two',Engine)
        assert len(calls)==1 and 'register_comparison' not in job['actor_references'][roles['Alice']]
        job = store.get(jid)
        assert job['plan']['rule_revision']==original_plan_rule
    with pytest.raises(RuntimeError,match='stopped after saving'):
        cast_reference.prepare(store,job,'python','one','two',Engine)
    assert len(calls)==len(names)+3
    monkeypatch.setattr(cast_register,'fault',lambda _:None)
    recovered = store.get(jid)
    assert cast_reference.prepare(store,recovered,'python','one','two',Engine)
    assert len(calls)==len(names)+3
    actors = recovered['actor_references']
    alice = actors[roles['Alice']]
    assert alice['take']['seed']==(43 if complete else 42)
    assert alice['register_comparison']['status']==('retry_selected' if complete else 'original_retained')
    proof, = alice['register_comparison']['actual_lines']
    assert proof['text']==line
    assert proof['lower_register'] and proof['complete_retry_reading']==complete
    assert alice['register_comparison']['basis']==('comparable_cast' if peer_count else 'low_adult_reference')
    assert all('register_comparison' not in actors[role] for name,role in roles.items() if name!='Alice')
    full_cast.bind(store,recovered)
    store.save(recovered)
    assert cli.main(['--home',str(store.root),'cast','dossier',jid,'--role','Alice','--json'])==0
    report, = json.loads(capsys.readouterr().out)['roles']
    assert report['reference_register_check']['status']==alice['register_comparison']['status']
    assert report['reference_request']['seed']==str(alice['take']['seed'])


def test_equal_printed_voice_directions_use_distinct_recoverable_seeds(tmp_path,monkeypatch):
    from audiobook.intake import inspect_source
    from audiobook.planner import plan

    source=tmp_path/'twovoices.txt'
    source.write_text('Mira had a low-pitched voice.\n\n“Bring the lantern,” Mira said.\n\n'
                      'Jon had a low-pitched voice.\n\n“Keep it high,” Jon replied to Mira.\n')
    store=Store(tmp_path/'state')
    policy={'full_cast':{}}
    job=store.get(create_reference_job(store,source,policy)['job'])
    job['backend']={'test':'Breeze'}
    actors=cast_reference.pending(job)
    assert len(actors)==2
    prior=plan(inspect_source(source),policy,rule_revision='faithful-103')
    previous={role:prior['full_cast']['dossiers'][role]['actor_proposal'] for role in actors}
    assert all('reference_seed_offset' not in row for row in previous.values())
    assert len({row['reference_direction'] for row in actors.values()})==1
    assert sorted(row.get('reference_seed_offset',0) for row in actors.values())==[0,2]

    # A single-role preview has the same recipe as the complete render.
    events,factory=fake_transport(monkeypatch)
    shifted=next(role for role,row in actors.items() if row.get('reference_seed_offset'))
    with monkeypatch.context() as interrupted:
        def fail(point):
            if point=='after_cast_reference_take':
                raise InterruptedError(point)
        interrupted.setattr(cast_reference,'fault',fail)
        with pytest.raises(InterruptedError):
            cast_reference.prepare(store,job,'python','asr',None,factory,only={shifted})
    expected={'total_roles':2,'attempted_roles':1,'recorded_roles':1,
              'verified_roles':0,'fallback_roles':0}
    assert cast_reference.saved_progress(store,job)==expected

    assert cast_reference.prepare(store,job,'python','asr',None,factory)
    samples=[row for row in events if isinstance(row,tuple) and row[0]=='take']
    assert sorted(row[2] for row in samples)==[42,44]
    assert all(row['status']=='verified' for row in job['actor_references'].values())
    full_cast.bind(store,job)
    assert len({job['cast_voices'][role]['reference_sha256'] for role in actors})==2


def test_voice_only_refresh_keeps_a_verified_take_when_an_equal_request_leaves(tmp_path,monkeypatch):
    from audiobook.cast_dossier_repair import reading_layout

    source=tmp_path/'twovoices.txt'
    source.write_text('Mira had a low-pitched voice.\n\n“Bring the lantern,” Mira said.\n\n'
                      'Jon had a low-pitched voice.\n\n“Keep it high,” Jon replied to Mira.\n')
    store=Store(tmp_path/'state')
    jid=create_reference_job(store,source,{'full_cast':{}})['job']
    job=store.get(jid)
    job['backend']={'test':'Breeze'}
    actors=cast_reference.pending(job)
    assert len(actors)==2 and len({row['reference_direction'] for row in actors.values()})==1
    retained=next(role for role,row in actors.items() if row.get('reference_seed_offset'))
    changed=next(role for role in actors if role!=retained)
    events,factory=fake_transport(monkeypatch)
    assert cast_reference.prepare(store,job,'python','asr',None,factory)
    full_cast.bind(store,job)
    job['cast_dossier_refresh']={'state':'pending','roles':[changed],'voice_only':True}
    store.save(job)
    before=store.get(jid)
    original=jobs.plan

    def updated_plan(*args,**kwargs):
        candidate=original(*args,**kwargs)
        dossiers=candidate['full_cast']['dossiers']
        dossiers[changed]['actor_proposal']['reference_direction']+=' Give the words a firm attack.'
        dossiers[retained]['actor_proposal'].pop('reference_seed_offset')
        dossiers[retained]['actor_proposal']['input_sha256']=key('unallocated request')
        return candidate

    monkeypatch.setattr(jobs,'plan',updated_plan)
    jobs.repair(store,jid,cast_policy=before['plan']['policy']['full_cast'],
                _dossier_refresh_from=before['updated'])
    after=store.get(jid)
    assert reading_layout(after['plan'])==reading_layout(before['plan'])
    assert after['actor_references'][retained]==before['actor_references'][retained]
    assert after['cast_voices'][retained]==before['cast_voices'][retained]
    assert cast_reference.proposed(after,retained)==actors[retained]
    assert set(cast_reference.pending(after))=={changed}
    assert cast_reference.prepare(store,after,'python','asr',None,factory)
    assert len([row for row in events if isinstance(row,tuple) and row[0]=='take'])==3


@pytest.mark.parametrize('changed_design',[False,True])
def test_pending_neighbor_keeps_unrecorded_seed_allocations_bound_to_their_design(changed_design):
    from copy import deepcopy

    def proposal(role):
        return {'status':'proposed','input_sha256':key(['actor',role]),'reference_direction':'Speak steadily.'}
    roles={role:{} for role in ('a','b','c')}
    prior={'identity_revision':17,'roles':[{'id':role} for role in roles],
           'dossiers':{role:{'spoken_words':10,'actor_proposal':proposal(role)} for role in roles}}
    cast_reference.separate_identical_directions(prior['dossiers'],roles)
    assert [prior['dossiers'][role]['actor_proposal'].get('reference_seed_offset',0) for role in roles]==[0,2,4]
    current=deepcopy(prior)
    current['dossiers']['a']['actor_proposal']={'status':'needs_refresh'}
    for role in ('b','c'):
        current['dossiers'][role]['actor_proposal']=proposal(role)
    if changed_design:
        current['dossiers']['c']['actor_proposal']['input_sha256']=key('new character interpretation')
    cast_reference.separate_identical_directions(current['dossiers'],roles)
    assert current['dossiers']['c']['actor_proposal']['reference_seed_offset']==2
    job={'plan':{'full_cast':current,'policy':{'full_cast':{}}},'actor_references':{}}
    cast_reference.refresh_actor_references(job,prior,set())
    assert current['dossiers']['b']['actor_proposal']==prior['dossiers']['b']['actor_proposal']
    if changed_design:
        assert current['dossiers']['c']['actor_proposal']['input_sha256']!=prior['dossiers']['c']['actor_proposal']['input_sha256']
    else:
        assert current['dossiers']['c']['actor_proposal']==prior['dossiers']['c']['actor_proposal']


def test_new_equal_voice_request_avoids_the_seeds_of_a_retained_actor():
    same_direction={'status':'proposed','input_sha256':key('common request'),
                    'reference_direction':'Use a steady voice.'}
    saved={**same_direction,'reference_seed_offset':4}
    new={**same_direction,'reference_seed_offset':4}
    dossiers={'new':{'spoken_words':7,'actor_proposal':new}}
    cast_reference.separate_identical_directions(dossiers,{'new':{}},retained={'old':(saved,47)})
    assert new['reference_seed_offset']==6
    assert new['input_sha256']!=same_direction['input_sha256']
    assert saved['reference_seed_offset']==4


def test_other_cast_edits_retain_reference_and_explicit_voice_overrides_it(tmp_path,monkeypatch):
    store,job,roles=prepared(tmp_path)
    _,factory=fake_transport(monkeypatch)
    assert cast_reference.prepare(store,job,'python','asr',None,factory)
    full_cast.bind(store,job)
    store.save(job)
    before={role:job['cast_voices'][role]['reference_sha256'] for role in roles.values()}
    recipe=edited_recipe(job,{'action':'role','role':roles['Mira'],'label':'Mira Reed'})
    assert not any('voice' in record for record in recipe['roles'].values())
    jobs.repair(store,job['id'],cast_policy=recipe)
    unchanged=store.get(job['id'])
    assert all(unchanged['cast_voices'][role]['reference_sha256']==value for role,value in before.items())
    also_automatic=edited_recipe(unchanged,{'action':'role','role':roles['Mira'],'voice':'cast:peggy-hill'})
    jobs.repair(store,job['id'],cast_policy=also_automatic)
    changed=store.get(job['id'])
    assert changed['cast_voices'][roles['Mira']]['origin']=='clone'
    assert changed['cast_voices'][roles['Jon']]['reference_sha256']==before[roles['Jon']]
    assert not cast_reference.pending(changed)


def test_failed_reference_retakes_report_palette_fallback(tmp_path,monkeypatch):
    store,job,roles=prepared(tmp_path)
    events,factory=fake_transport(monkeypatch,heard='The window is open.')
    before={role:job['cast_voices'][role]['reference_sha256'] for role in roles.values()}
    assert cast_reference.prepare(store,job,'python','primary','secondary',factory)
    full_cast.bind(store,job)
    assert events.count('start')==2
    counts=cast_reference.saved_progress(store,store.get(job['id']))
    assert counts['fallback_roles']==2 and counts['verified_roles']==0
    for role in roles.values():
        assert job['cast_voices'][role]['reference_sha256']==before[role]
        assert job['plan']['full_cast']['actor_bindings'][role]['status']=='palette_fallback'
    assert not cast_reference.pending(job)


@pytest.mark.parametrize('case',['verified','different_endings','incomplete_prefix'])
def test_reference_prefix_uses_two_complete_readings_and_keeps_original_pcm(tmp_path,monkeypatch,case):
    store,job,roles = prepared(tmp_path)
    role = roles['Mira']
    events, transport = fake_transport(monkeypatch)
    rate = cast_reference.RATE
    shortened = cast_reference.SCRIPT.removesuffix(' you.')+'.'

    class Engine(transport):
        def speech(self,*args,**kwargs):
            data,receipt = super().speech(*args,**kwargs)
            pcm = bytearray(data)
            pcm[rate*5:rate*6] = bytes(rate)
            return bytes(pcm),receipt

    def read(python,model,clips):
        assert events.count('start')==events.count('stop')
        checked = []
        for clip in clips:
            if Path(clip['path']).stat().st_size < 2*rate*5:
                text = cast_reference.SCRIPT_OPENING
                if case=='incomplete_prefix' and model=='secondary':
                    text = text.removesuffix(' arrive.')
            else:
                text = shortened
                if case=='different_endings' and model=='secondary':
                    text = text.removesuffix(' behind.')
            checked.append({'text':text,'timing_kind':'unavailable'})
        events.append(('check',model,len(clips)))
        return checked

    monkeypatch.setattr(cast_reference.qa_cache,'recognize',read)
    assert cast_reference.prepare(store,job,'python','primary','secondary',Engine,only={role})
    record = job['actor_references'][role]
    assert events.count('start')==2
    if case!='verified':
        assert record['status']=='palette_fallback'
        assert not list((store.path(job)/'actor-references').glob('*/43-prefix.wav'))
        return
    assert record['transcript_verification']==cast_reference.VERIFIED_PREFIX
    assert record['voice']['transcript']==cast_reference.SCRIPT_OPENING
    prefix = Path(record['voice']['reference'])
    raw = cast_reference.read_take(prefix.with_name('43.wav'),record['prefix_source']['take'])
    assert cast_reference.read_take(prefix,record['take'])==raw[:record['take']['samples']*2]
    assert cast_reference.saved_progress(store,store.get(job['id']))['verified_roles']==1
    current = store.get(job['id'])
    assert cast_reference.prepare(store,current,'python','primary','secondary',Engine,only={role})
    assert current['actor_references'][role]==record
    assert events.count('start')==2


def test_changed_failed_recipe_retries_after_existing_narration_and_recovers(tmp_path,monkeypatch):
    store,job,roles = prepared(tmp_path)
    _,engine = fake_transport(monkeypatch,'An incomplete reading.')
    assert cast_reference.prepare(store,job,'python','asr',None,engine)
    full_cast.bind(store,job)
    target = roles['Mira']
    retained = roles['Jon']
    previous = job['actor_references'].copy()
    old_recipe = previous[target]['recipe_sha256']
    unit = next(u for u in job['plan']['utterances'] if u['cast']['speaker']==target)
    old_key = jobs.clip_key(unit,job)
    job['clips'][unit['id']] = old_key
    assert not cast_reference.pending(job)

    job['plan']['full_cast']['dossiers'][target]['actor_proposal']['reference_seed_offset'] = 4
    job['plan']['full_cast']['dossiers'][target]['actor_proposal']['input_sha256'] = key('separated seeds')
    job['status'] = 'ready'
    assert not cast_reference.pending(job)
    job['status'] = 'queued'
    job['plan']['policy']['full_cast']['roles'] = {target:'narrator'}
    assert not cast_reference.pending(job)
    del job['plan']['policy']['full_cast']['roles']
    assert list(cast_reference.pending(job))==[target]
    store.save(job)
    events,engine = fake_transport(monkeypatch)
    def fail(point):
        if point=='after_cast_reference_verified':
            raise InterruptedError(point)
    with monkeypatch.context() as interrupted:
        interrupted.setattr(cast_reference,'fault',fail)
        with pytest.raises(InterruptedError):
            cast_reference.prepare(store,job,'python','asr',None,engine)
    resumed = store.get(job['id'])
    assert resumed['actor_references']==previous
    assert cast_reference.prepare(store,resumed,'python','asr',None,engine)
    full_cast.bind(store,resumed)
    assert [row[2] for row in events if isinstance(row,tuple) and row[0]=='take']==[46]
    assert resumed['actor_references'][retained]==previous[retained]
    assert resumed['actor_references'][target]['status']=='verified'
    assert (store.path(job)/'actor-references'/old_recipe/'verified.json').is_file()
    assert jobs.clip_key(unit,resumed)!=old_key
    assert not cast_reference.pending(resumed)


def test_palettes_leave_current_roles_available_for_original_design(tmp_path):
    _,job,roles=prepared(tmp_path)
    job['plan']['policy']['full_cast']['palette']=['cast:nigel-thornberry']
    assert set(cast_reference.pending(job))==set(roles.values())
    job['plan']['policy']['full_cast']['palette']=['my-local-voice']
    assert set(cast_reference.pending(job))==set(roles.values())
    job['plan']['policy']['full_cast'].pop('palette')
    unit=next(u for u in job['plan']['utterances'] if u['cast']['speaker']==roles['Mira'])
    job['clips'][unit['id']]='existing'
    assert set(cast_reference.pending(job))=={roles['Jon']}


@pytest.mark.parametrize('miras_voice',['cast:peggy-hill','my-local-voice'])
def test_legacy_automatic_clone_binding_requires_a_direct_choice(tmp_path,miras_voice):
    from audiobook.cast import resolve_voice
    from audiobook.core import writejson

    store,job,roles=prepared(tmp_path)
    if not miras_voice.startswith('cast:'):
        folder = store.root/'voices'/miras_voice
        folder.mkdir()
        reference = resolve_voice(store,'cast:peggy-hill')
        reference.pop('character')
        writejson(folder/'voice.json',{**reference,'name':miras_voice})
    mira=roles['Mira']
    jon=roles['Jon']
    job['plan']['rule_revision']='faithful-62'
    selected={mira:miras_voice,jon:'cast:hal-9000'}
    policy=job['plan']['policy']['full_cast']
    policy['roles']={jon:selected[jon]}
    for role in job['plan']['full_cast']['roles']:
        if role['id'] in selected:
            role['voice']=selected[role['id']]
    job['cast_voice_selections']=selected.copy()
    job['cast_voices']={role:resolve_voice(store,voice) for role,voice in selected.items()}
    unit=next(unit for unit in job['plan']['utterances'] if unit['cast']['speaker']==mira)
    prior=jobs.clip_key(unit,job)
    job['clips'][unit['id']]=prior
    assert set(cast_reference.pending(job))=={mira}
    assert 'voice' not in full_cast.export_assignments(job)['roles'][mira]
    full_cast.bind(store,job,preserve_choices=True)
    assert jobs.clip_key(unit,job)!=prior
    assert job['cast_voice_selections']=={mira:'narrator',jon:'cast:hal-9000'}
    assert full_cast.effective_voice(job,unit)==job['voice']
    assert job['plan']['full_cast']['voice_allocation']['narrated_roles']==[mira]


def test_recorded_narrator_fallback_does_not_prevent_preparing_a_new_original_actor(tmp_path):
    _,job,roles = prepared(tmp_path)
    role = roles['Mira']
    job['plan']['policy']['full_cast'].pop('palette',None)
    job['cast_voice_selections'][role] = 'narrator'
    job['plan']['full_cast']['dossiers'][role]['actor_proposal']['method'] = 'editorial_baseline'
    unit = next(unit for unit in job['plan']['utterances'] if unit['cast']['speaker']==role)
    job['clips'][unit['id']] = jobs.clip_key(unit,job)
    assert role in cast_reference.pending(job)
    job['plan']['policy']['full_cast']['roles'] = {role:'narrator'}
    assert role not in cast_reference.pending(job)


def test_consensus_repairs_a_reference_determiner_only(tmp_path,monkeypatch):
    store,job,roles=prepared(tmp_path)
    text=cast_reference.SCRIPT.replace('Bring the small','Bring this small')
    events,factory=fake_transport(monkeypatch,heard=text)
    assert cast_reference.prepare(store,job,'python','primary','secondary',factory)
    full_cast.bind(store,job)
    assert events.count('start')==1
    for role in roles.values():
        voice=job['cast_voices'][role]
        assert voice['origin']=='book_actor' and voice['transcript']==text
        assert job['actor_references'][role]['transcript_verification']=='consensus_determiner'
    assert cast_reference.verified_transcript([
        {'text':text,'observer_sha256':'same'},{'text':text,'observer_sha256':'same'}]) is None
    for altered in (text.replace('window','door'),cast_reference.SCRIPT.removeprefix('The ')):
        assert cast_reference.verified_transcript([
            {'text':altered,'observer_sha256':'first'},{'text':altered,'observer_sha256':'second'}]) is None

    # A cold process verifies the saved receipt with the actual transcript
    # and does not start another synthesis worker.
    reused=store.get(job['id'])
    assert cast_reference.prepare(store,reused,'python','primary','secondary',factory)
    assert events.count('start')==1
    assert all(reused['actor_references'][role]['voice']['transcript']==text for role in roles.values())


def test_stronger_reference_guidance_keeps_parallel_book_and_plain_reference_recipe(tmp_path,monkeypatch):
    store,job,roles = prepared(tmp_path)
    guided,plain = roles['Mira'],roles['Jon']
    job['backend']['settings'] = {'parallel':2}
    drafts = job['plan']['full_cast']['dossiers']
    drafts[guided]['actor_proposal']['reference_guidance'] = 3
    proposal = drafts[plain]['actor_proposal']
    old_recipe = key([cast_reference.REVISION,plain,job['backend'],proposal['input_sha256'],
                      proposal['reference_direction'],cast_reference.SCRIPT])
    store.save(job)
    events,factory = fake_transport(monkeypatch)
    assert cast_reference.prepare(store,job,'python','primary','secondary',factory)
    assert [event[3:] for event in events if isinstance(event,tuple) and event[0]=='take']==[(1,2),(3,1)]
    assert events.count('start')==events.count('stop')==2
    assert job['backend']['settings']['parallel']==2
    assert job['actor_references'][plain]['recipe_sha256']==old_recipe
    stronger = job['actor_references'][guided]
    assert stronger['reference_settings']=={'cfg_scale':3,'parallel':1}
    assert cast_reference.actor_report(stronger)['reference_settings']==stronger['reference_settings']
    resumed = store.get(job['id'])
    assert cast_reference.prepare(store,resumed,'python','primary','secondary',factory)
    assert events.count('start')==2
    assert resumed['actor_references'][guided]==stronger
