"""Use exact source occurrences and guarded repairs through the local editor."""
from contextlib import closing
import json
from pathlib import Path
import shutil
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from audiobook import cast_review
from audiobook.cli import main
from audiobook.core import RATE, Error, Store, digest, key, writejson
from audiobook.full_cast import effective_voice, voice_identity
from audiobook.intake import inspect_source
from audiobook.jobs import cleanup, clip_key, create, repair
from audiobook.planner import plan


@pytest.fixture
def saved_cast(tmp_path):
    source = tmp_path/'scene.txt'
    source.write_text('“Yes,” Ada said.\n\n“Yes,” Ben replied.\n\n“Wait,” Ada whispered.\n\n'
                      '* * *\n\n“Can anyone hear me?”',encoding='utf-8')
    store = Store(tmp_path/'state')
    voices={'Ada':'cast:peggy-hill','Ben':'cast:hal-9000'}
    roles={role['id']:voices[role['label']]
           for role in plan(inspect_source(source),{'full_cast':{}})['full_cast']['roles']
           if role['label'] in voices}
    with closing(store.db):
        queued = create(store,source,voice='cast:james-burke',policy={'full_cast':{'roles':roles}})
        yield store,store.get(queued['job'])


def test_reassignment_preserves_distinct_identical_lines_and_requires_exact_preview(saved_cast, monkeypatch):
    from audiobook import cast_tickets

    store,job = saved_cast
    roles = {r['label']:r['id'] for r in job['plan']['full_cast']['roles']}
    rows = list(cast_review.targets(job))
    matches = [row for row in rows if row['parts'][0]['text']=='“Yes,”']
    assert len(matches)==2 and matches[0]['id']!=matches[1]['id']
    assert matches[0]['speaker']==roles['Ada'] and matches[1]['speaker']==roles['Ben']
    assert next(row for row in rows if 'anyone' in row['parts'][0]['text'])['utterances']
    operation = {'action':'reassign','role':roles['Ben'],'occurrence':matches[0]['id'],
                 'reason':'The first reply belongs to Ben.'}
    before = {unit['id']:clip_key(unit,job) for unit in job['plan']['utterances']}
    draft = cast_review.preview(store,job['id'],1,operation)
    assert store.get(job['id'])==job
    assert len(draft['affected'])==1
    witness, = draft['affected']
    assert witness['before']['speaker']==roles['Ada'] and witness['after']['speaker']==roles['Ben']
    assert draft['same_requests']==len(before)-1
    with pytest.raises(Error,match='changed after this preview'):
        cast_review.apply(store,job['id'],1,{**operation,'reason':'A different edit.'},draft['preview_sha256'])
    assert store.get(job['id'])==job
    assert cast_tickets.inspect(store)['tickets']==[]
    def fail_ticket_write(db, tickets):
        raise OSError('ticket write interrupted')

    with monkeypatch.context() as interrupted:
        interrupted.setattr(cast_tickets, 'save', fail_ticket_write)
        with pytest.raises(OSError, match='ticket write interrupted'):
            cast_review.apply(store,job['id'],1,operation,draft['preview_sha256'])
    assert store.get(job['id'])==job
    assert cast_tickets.inspect(store)['tickets']==[]
    saved = cast_review.apply(store,job['id'],1,operation,draft['preview_sha256'])
    assert saved['revision']==2
    issue, = cast_tickets.inspect(store)['tickets']
    assert saved['cast_tickets']==[issue['id']]
    assert issue['expected']=={'id':roles['Ben'],'label':'Ben'}
    assert issue['observed']=={'id':roles['Ada'],'label':'Ada'}
    assert issue['parts']==matches[0]['parts']
    assert issue['reason']==operation['reason']
    assert issue['plan_sha256']==job['plan']['plan_sha256']
    after = store.get(job['id'])
    assert len(after['plan']['policy']['full_cast']['spans'])==1
    assert [r['speaker'] for r in cast_review.targets(after) if r['parts'][0]['text']=='“Yes,”']==[roles['Ben']]*2
    assert [u['id'] for u in after['plan']['utterances'] if clip_key(u,after)!=before[u['id']]]==[matches[0]['utterances'][0]]
    with pytest.raises(Error):
        cast_review.apply(store,job['id'],1,operation,draft['preview_sha256'])
    assert cast_tickets.inspect(store)['tickets']==[issue]


def test_proposal_acceptance_is_bound_to_exact_audition(saved_cast):
    store,job = saved_cast
    role = next(row['id'] for row in job['plan']['full_cast']['roles'] if row['label']=='Ada')
    reference = job['cast_voices'][role]['reference_sha256']
    proposal = key(['audition',reference])
    changed = key(['audition with a new effect',reference])
    cast_review.accept_casting(store,job,role,reference,True)
    approvals = cast_review.accepted_castings(store,job)
    assert not cast_review.casting_accepted(approvals,role,reference,proposal=proposal)
    cast_review.accept_casting(store,job,role,reference,True,proposal=proposal)
    approvals = cast_review.accepted_castings(store,job)
    assert cast_review.casting_accepted(approvals,role,reference,proposal=proposal)
    assert not cast_review.casting_accepted(approvals,role,reference,proposal=changed)
    cast_review.accept_casting(store,job,role,reference,False,proposal=proposal)
    approvals = cast_review.accepted_castings(store,job)
    assert cast_review.casting_accepted(approvals,role,reference)
    assert not cast_review.casting_accepted(approvals,role,reference,proposal=proposal)


def test_acceptance_only_rejection_reaches_cast_feedback_without_becoming_a_comment(saved_cast):
    store,job = saved_cast
    role = next(row['id'] for row in job['plan']['full_cast']['roles'] if row['label']=='Ada')
    reference = job['cast_voices'][role]['reference_sha256']
    proposal = key(['replacement audition',reference])
    rejection = {'job':job['id'],'revision':job['revision'],'plan_sha256':proposal,
                 'role':role,'label':'Ada','area':'voice','comment':'UK','reference_sha256':reference}
    rejection = {'id':key(rejection),**rejection}
    decision = {'role':role,'reference_sha256':reference,'proposal':proposal,
                'accepted':False,'rejection':rejection}
    identifier = cast_review.acceptance_key(role,reference,proposal)
    path = store.path(job)/'cast-acceptances.json'
    writejson(path,{identifier:decision})
    before = path.read_bytes()
    expected = {**rejection,'decision':'rejected'}
    assert cast_review.role_feedback(store,job)==[expected]
    ada = next(row for row in cast_review.character_snapshot(store,job)['roles'] if row['id']==role)
    assert ada['feedback']==[expected] and not ada['casting_accepted']
    comment = cast_review.comment(store,job['id'],job['revision'],role,'voice','Keep the lively character.')
    assert json.loads((store.path(job)/'cast-feedback.json').read_text())==[comment]
    assert cast_review.role_feedback(store,job)==[comment,expected]
    assert path.read_bytes()==before and store.get(job['id'])==job
    # A legacy producer may have saved the same event in both stores.
    writejson(store.path(job)/'cast-feedback.json',[comment,rejection])
    assert cast_review.role_feedback(store,job)==[comment,expected]
    writejson(store.path(job)/'cast-feedback.json',[comment])
    # The review's undo operation archives the original decision and clears it.
    history = store.path(job)/'withdrawn-cast-rejections'
    history.mkdir()
    writejson(history/(rejection['id']+'.json'),decision)
    writejson(path,{identifier:{name:value for name,value in decision.items() if name!='rejection'}})
    assert cast_review.role_feedback(store,job)==[comment]
    assert json.loads((history/(rejection['id']+'.json')).read_text())==decision


@pytest.mark.parametrize('changed',[
    {'accepted':True}, {'role':'different role'}, {'reference_sha256':key('different voice')},
    {'proposal':key('different proposal')},
])
def test_rejection_feedback_requires_an_active_matching_audition(saved_cast,changed):
    store,job = saved_cast
    role = next(row['id'] for row in job['plan']['full_cast']['roles'] if row['label']=='Ada')
    reference = job['cast_voices'][role]['reference_sha256']
    proposal = key('audition')
    rejection = {'id':key('rejection'),'job':job['id'],'role':role,
                 'reference_sha256':reference,'plan_sha256':proposal,'comment':'UK'}
    writejson(store.path(job)/'cast-acceptances.json',{'decision':{
        'role':role,'reference_sha256':reference,'proposal':proposal,
        'accepted':False,'rejection':rejection,**changed}})
    assert cast_review.role_feedback(store,job)==[]


@pytest.mark.parametrize('edit_kind',['review','saved_recipe'])
def test_voice_repair_keeps_passages_from_an_older_context_reader(saved_cast,edit_kind):
    from copy import deepcopy

    store,job = saved_cast
    plan = job['plan']
    plan['policy']['context_implementation'] = 'retired-context-reader'
    plan['plan_sha256'] = key({field:value for field,value in plan.items() if field!='plan_sha256'})
    role = next(r['id'] for r in plan['full_cast']['roles'] if r['label']=='Ada')
    saved = {unit['id']:clip_key(unit,job) for unit in plan['utterances']}
    job['clips'] = saved
    store.save(job)
    operation = {'action':'role','role':role,'voice':'cast:garak'}
    if edit_kind=='review':
        with pytest.raises(Error,match='different contextual reader'):
            cast_review.preview(store,job['id'],1,{**operation,'label':'Changed role'})
        preview = cast_review.preview(store,job['id'],1,operation)
        assert preview['same_requests']==sum(u['cast']['speaker']!=role for u in plan['utterances'])
        assert {change['after']['speaker'] for change in preview['affected']}=={role}
        assert store.get(job['id'])==job
        cast_review.apply(store,job['id'],1,operation,preview['preview_sha256'])
    else:
        policy = deepcopy(plan['policy']['full_cast'])
        policy['roles'][role] = 'cast:garak'
        repair(store,job['id'],cast_policy=policy,expect_revision=1)
    repaired = store.get(job['id'])
    assert repaired['revision']==2
    assert repaired['plan']['policy']['context_implementation']=='retired-context-reader'
    assert repaired['plan']['utterances']==plan['utterances']
    assert repaired['plan']['full_cast']['quotation_fragments']==plan['full_cast']['quotation_fragments']
    assert repaired['cast_voice_selections'][role]=='cast:garak'
    assert repaired['clips']=={u['id']:saved[u['id']] for u in plan['utterances'] if u['cast']['speaker']!=role}


def test_speaker_ticket_can_be_reported_without_editing_the_book(saved_cast, capsys):
    store,job = saved_cast
    occurrence = next(row for row in cast_review.targets(job) if row['parts'][0]['text']=='“Yes,”')
    base = ['--home',str(store.root),'cast']
    arguments = [*base,'report',job['id'],occurrence['id'],'--expect-revision','1','--expected','Ben',
                 '--reason','The following line establishes who answered.']
    assert main(arguments)==0
    report = json.loads(capsys.readouterr().out)
    assert main(arguments)==0
    assert json.loads(capsys.readouterr().out)==report
    assert main([*base,'tickets','--job',job['id'],'--json'])==0
    issue, = json.loads(capsys.readouterr().out)['tickets']
    assert issue['id']==report['ticket'] and issue['origin']=='operator_report'
    assert issue['parts']==occurrence['parts']
    assert store.get(job['id'])==job


def test_report_and_edit_reuse_the_ticket_for_dialogue_read_by_the_narrator(saved_cast, capsys):
    from audiobook import cast_tickets

    store,job = saved_cast
    occurrence = next(row for row in cast_review.targets(job) if 'anyone' in row['parts'][0]['text'])
    assert occurrence['speaker'] is None and occurrence['utterances']
    ben = next(role['id'] for role in job['plan']['full_cast']['roles'] if role['label']=='Ben')
    reason = 'The author confirmed this line belongs to Ben.'
    command = ['--home',str(store.root),'cast','report',job['id'],occurrence['id'],
               '--expect-revision','1','--expected','Ben','--reason',reason]
    assert main(command)==0
    reported = json.loads(capsys.readouterr().out)['ticket']
    assert store.get(job['id'])==job
    issue, = cast_tickets.inspect(store)['tickets']
    assert issue['observed']=={'id':'narrator','label':'Narrator'}
    assert issue['expected']=={'id':ben,'label':'Ben'}
    operation = {'action':'reassign','role':ben,'occurrence':occurrence['id'],'reason':reason}
    draft = cast_review.preview(store,job['id'],1,operation)
    applied = cast_review.apply(store,job['id'],1,operation,draft['preview_sha256'])
    assert applied['cast_tickets']==[reported] and cast_tickets.inspect(store)['tickets']==[issue]


def test_report_source_span_files_dialogue_missing_from_cast_review(tmp_path, capsys):
    from audiobook import cast_tickets

    source = tmp_path/'scene.txt'
    printed = '"Can you hear me?”'
    source.write_text(f'“Are you ready?” asked Ben.\n\n{printed} asked Ben.', encoding='utf-8')
    store = Store(tmp_path/'state')
    with closing(store.db):
        queued = create(store,source,voice='cast:james-burke',policy={'full_cast':{}})
        job = store.get(queued['job'])
        document = inspect_source(source)
        job['plan'] = plan(document,{'full_cast':{}},rule_revision='faithful-183')
        store.save(job)
        block = next(row.id for row in document.blocks if row.source.startswith(printed))
        assert not any(row['parts'][0]['block']==block for row in cast_review.targets(job))
        arguments = ['--home',str(store.root),'cast','report',job['id'],f'{block}:0:{len(printed)}',
                     '--expect-revision','1','--expected','Ben','--reason','The printed tag names Ben.']
        assert main(arguments)==0
        saved = json.loads(capsys.readouterr().out)
        issue, = cast_tickets.inspect(store)['tickets']
        assert issue['id']==saved['ticket']
        assert issue['parts'][0]['text']==printed
        assert issue['observed']=={'id':'narrator','label':'Narrator'}
        assert store.get(job['id'])==job


def test_report_accepts_an_exact_role_id_when_two_actors_share_a_label(tmp_path, capsys):
    from audiobook import cast_tickets

    source = tmp_path/'decks.txt'
    source.write_text('“Lower the sails,” said the captain.\n\n* * *\n\n'
                      '“Raise the anchor,” said the captain.', encoding='utf-8')
    store = Store(tmp_path/'state')
    with closing(store.db):
        queued = create(store,source,voice='cast:james-burke',policy={'full_cast':{}})
        job = store.get(queued['job'])
        first,second = cast_review.targets(job)
        assert first['speaker'] != second['speaker']
        arguments = ['--home',str(store.root),'cast','report',job['id'], second['id'],
                     '--expect-revision','1','--reason','The second scene resumes the first captain’s account.']
        assert main([*arguments,'--expected',first['speaker']]) == 0
        reported = json.loads(capsys.readouterr().out)['ticket']
        issue, = cast_tickets.inspect(store)['tickets']
        assert issue['id'] == reported
        assert issue['observed'] == {'id':second['speaker'],'label':'the captain'}
        assert issue['expected'] == {'id':first['speaker'],'label':'the captain'}
        assert store.get(job['id']) == job



def test_exported_role_settings_restore_two_identically_named_scoped_speakers(tmp_path):
    from audiobook.full_cast import export_assignments

    source = tmp_path/'ships.txt'
    source.write_text('“Lower the sails,” said the captain.\n\n* * *\n\n'
                      '“Start the engines,” said the captain.',encoding='utf-8')
    doc = inspect_source(source)
    original = plan(doc,{'full_cast':True})
    recipe = export_assignments({'plan':original,'document':doc.json()})
    first = original['full_cast']['quotation_fragments']
    assert len({row['speaker'] for row in first})==2 and all(row['speaker'] for row in first)
    restored = plan(doc,{'full_cast':recipe})
    assert restored['full_cast']['quotation_fragments']==first
    assert [(row['text'],row['cast']['speaker']) for row in restored['utterances']]==[
        (row['text'],row['cast']['speaker']) for row in original['utterances']]


def test_whole_role_merge_persists_the_destination_voice_and_source(saved_cast):
    from audiobook.full_cast import effective_voice, export_assignments

    store,job = saved_cast
    roles = {row['label']:row['id'] for row in job['plan']['full_cast']['roles']}
    ada,ben = (roles[name] for name in ('Ada','Ben'))
    operation = {'action':'merge','role':ada,'into':ben}
    draft = cast_review.preview(store,job['id'],1,operation)
    assert store.get(job['id'])==job
    assert {row['before']['speaker'] for row in draft['affected']}=={ada}
    assert {row['after']['speaker'] for row in draft['affected']}=={ben}
    assert all(row['before']['text']==row['after']['text'] for row in draft['affected'])
    cast_review.apply(store,job['id'],1,operation,draft['preview_sha256'])
    after = store.get(job['id'])
    cast = after['plan']['full_cast']
    assert ada not in {row['id'] for row in cast['roles']}
    assert all(row['speaker']==ben for row in cast['dialogue_turns'])
    assert [row['text'] for row in after['plan']['utterances']]==[row['text'] for row in job['plan']['utterances']]
    assert {effective_voice(after,row)['name'] for row in after['plan']['utterances']
            if row['cast']['speaker']==ben}=={job['cast_voices'][ben]['name']}
    replay = plan(inspect_source(Path(after['snapshot'])),{'full_cast':export_assignments(after)})
    assert replay['full_cast']['dialogue_turns']==cast['dialogue_turns']


def test_merging_identically_named_roles_keeps_a_third_scene_separate(tmp_path):
    source = tmp_path/'roles.txt'
    source.write_text('“Take the lift,” said the guide.\n\n* * *\n\n'
                      '“Use these stairs,” said the guide.\n\n* * *\n\n'
                      '“Welcome to Mars,” said the guide.',encoding='utf-8')
    store = Store(tmp_path/'state')
    job = store.get(create(store,source,policy={'full_cast':True})['job'])
    old = job['plan']['full_cast']['quotation_fragments']
    origin,survivor,other = (row['speaker'] for row in old)
    operation = {'action':'merge','role':origin,'into':survivor}
    draft = cast_review.preview(store,job['id'],1,operation)
    current = plan(inspect_source(source),{'full_cast':draft['cast_file']},rule_revision='faithful-98')
    cast = current['full_cast']
    assert [row['speaker'] for row in cast['quotation_fragments']]==[survivor,survivor,other]
    role = next(row for row in cast['roles'] if row['id']==survivor)
    assert role['scope_scenes']==sorted(row['scene'] for row in old[:2])
    assert cast['dossiers'][survivor]['owned_source_turns']==2


def test_role_merge_preserves_an_explicit_shared_line_until_corrected(tmp_path):
    source = tmp_path/'shared.txt'
    source.write_text('“Ready,” Mira and Jon said together.\n\n“Then go,” Jon said.',encoding='utf-8')
    store = Store(tmp_path/'state')
    with closing(store.db):
        job = store.get(create(store,source,policy={'full_cast':True})['job'])
        roles = {row['label']:row['id'] for row in job['plan']['full_cast']['roles']}
        merge = {'action':'merge','role':roles['Jon'],'into':roles['Mira']}
        with pytest.raises(Error,match='shared line as separate speakers'):
            cast_review.preview(store,job['id'],1,merge)
        assert store.get(job['id'])==job
        ready = next(row for row in cast_review.targets(job) if row['parts'][0]['text']=='“Ready,”')
        edit = {'action':'reassign','role':roles['Mira'],'occurrence':ready['id'],
                'reason':'The adjacent editorial attribution identifies a solo line.'}
        preview = cast_review.preview(store,job['id'],1,edit)
        cast_review.apply(store,job['id'],1,edit,preview['preview_sha256'])
        preview = cast_review.preview(store,job['id'],2,merge)
        cast_review.apply(store,job['id'],2,merge,preview['preview_sha256'])
        units = store.get(job['id'])['plan']['utterances']
        assert [unit['text'] for unit in units if unit['cast']['speaker']==roles['Mira']]==[
            '“Ready,”','“Then go,”']
        assert all('shared_take_of' not in unit for unit in units)


def test_cli_split_preview_exports_exact_cast_recipe(saved_cast,tmp_path,capsys):
    store,job = saved_cast
    target = next(row for row in cast_review.targets(job) if row['parts'][0]['text']=='“Wait,”')
    file = tmp_path/'operation.json'
    writejson(file,{'revision':1,'operation':{'action':'split','occurrence':target['id'],
        'label':'Disguised caller','voice':'cast:hal-9000','reason':'Independent voice in this line.'}})
    prefix = ['--home',str(store.root)]
    assert main([*prefix,'cast','review',job['id'],'--edit',str(file),'--json'])==0
    result = json.loads(capsys.readouterr().out)
    witness, = result['affected']
    assert witness['after']['label']=='Disguised caller'
    recipe = tmp_path/'recipe.json'
    writejson(recipe,result['cast_file'])
    assert main([*prefix,'repair',job['id'],'--cast-file',str(recipe),'--expect-revision','1','--json'])==0
    capsys.readouterr()
    current = store.get(job['id'])
    split = next(u for u in current['plan']['utterances'] if u['cast']['label']=='Disguised caller')
    assert split['text']=='“Wait,”' and split['cast']['delivery']=='whisper'


def test_series_link_keeps_exact_actor_after_the_source_job_is_purged(saved_cast,tmp_path,capsys):
    from audiobook import cast_series
    from audiobook.full_cast import effective_voice, export_assignments, voice_identity

    store,target = saved_cast
    source = tmp_path/'volume one.txt'
    source.write_text('“Open the door,” said Mara.',encoding='utf-8')
    source_role = next(role['id'] for role in plan(inspect_source(source),{'full_cast':True})['full_cast']['roles']
                       if role['label']=='Mara')
    origin = store.get(create(store,source,voice='cast:james-burke',
                              policy={'full_cast':{'roles':{source_role:'cast:hal-9000'}}})['job'])
    reference = store.path(origin)/'source-reference.wav'
    actor = origin['cast_voices'][source_role]
    shutil.copyfile(actor['reference'],reference)
    # A verified automatic actor can keep "narrator" as its fallback selector.
    actor.update(origin='book_actor',reference=str(reference))
    origin['cast_voice_selections'][source_role] = 'narrator'
    store.save(origin)
    target_role = next(role['id'] for role in target['plan']['full_cast']['roles'] if role['label']=='Ada')
    assert cast_series.choices(store,target['id'])==[
        {'id':origin['id'],'title':origin['document']['title'],'roles':[{'id':source_role,'label':'Mara'}]}]
    edit = {'action':'series','role':target_role,'from_job':origin['id'],'from_role':source_role}
    request = tmp_path/'link.json'
    writejson(request,{'revision':target['revision'],'operation':edit})
    command = ['--home',str(store.root),'cast','review',target['id'],'--edit',str(request),'--json']
    assert main(command)==0
    preview = json.loads(capsys.readouterr().out)
    assert store.get(target['id'])==target
    assert {row['after']['speaker'] for row in preview['affected']}=={target_role}
    assert preview['same_requests']==preview['total_requests']-len(preview['affected'])

    writejson(request,{'revision':target['revision'],'operation':edit,'preview_sha256':preview['preview_sha256']})
    assert main([*command,'--apply'])==0
    capsys.readouterr()
    linked = store.get(target['id'])
    selector = export_assignments(linked)['roles'][target_role]['voice']
    assert selector.startswith('series:')
    binding = linked['plan']['full_cast']['actor_bindings'][target_role]
    assert binding['status']=='series_locked' and binding['continuity']['job']==origin['id']
    for unit in linked['plan']['utterances']:
        if unit['cast']['speaker']==target_role:
            assert voice_identity(effective_voice(linked,unit))==voice_identity(actor)
            assert unit['cast']['label']=='Ada'

    cleanup(store,purge_job=origin['id'],apply=True)
    assert not reference.exists()
    assert cast_series.pin(store,linked,target_role)==selector
    locked = cast_series.resolve(store,selector)
    assert voice_identity(locked)==voice_identity(actor)
    repair(store,linked['id'],cast_policy=export_assignments(linked),expect_revision=linked['revision'])
    current = store.get(linked['id'])
    assert voice_identity(current['cast_voices'][target_role])==voice_identity(actor)
    occurrence = next(row for row in cast_review.targets(current) if row['speaker']==target_role)
    drafted = cast_review.preview(store,current['id'],current['revision'],{
        'action':'split','occurrence':occurrence['id'],'label':'A new speaker','reason':'A different character.'})
    split, = (role for role in drafted['cast_file']['roles'].values() if role['label']=='A new speaker')
    assert split['voice']=='narrator'
    unlinked = cast_review.preview(store,current['id'],current['revision'],{
        'action':'role','role':target_role,'voice':''})
    assert 'voice' not in unlinked['cast_file']['roles'][target_role]
    Path(locked['reference']).write_bytes(b'changed actor')
    with pytest.raises(Error,match='missing, damaged'):
        cast_series.resolve(store,selector)


def test_authored_line_outside_render_selection_can_be_edited(tmp_path):
    source = tmp_path/'scene.tei'
    source.write_text("""<TEI xmlns="http://www.tei-c.org/ns/1.0">
      <teiHeader><fileDesc><titleStmt><title>Two scenes</title></titleStmt></fileDesc>
      <profileDesc><particDesc><listPerson>
        <person xml:id="ada"><persName>Ada</persName></person>
        <person xml:id="ben"><persName>Ben</persName></person>
      </listPerson></particDesc></profileDesc></teiHeader>
      <text><body>
        <div type="chapter"><head>First</head><sp who="#ada"><p>Yes.</p></sp></div>
        <div type="chapter"><head>Second</head><sp who="#ben"><p>Yes.</p></sp></div>
      </body></text>
    </TEI>""",encoding='utf-8')
    store = Store(tmp_path/'state')
    with closing(store.db):
        queued = create(store,source,voice='cast:james-burke',policy={'full_cast':{},'chapters':[2]})
        jid = queued['job']
        job = store.get(jid)
        by_chapter = {row['parts'][0]['chapter']:row for row in cast_review.targets(job)}
        assert len(by_chapter)==2
        first, second = by_chapter['First'], by_chapter['Second']
        assert not first['utterances'] and second['utterances'] and first['speaker']!=second['speaker']
        operation = {'action':'reassign','occurrence':first['id'],'role':second['speaker'],
                     'reason':'Correct the source owner in chapter one.'}
        draft = cast_review.preview(store,jid,1,operation)
        assert draft['affected']==[] and draft['same_requests']==draft['total_requests']
        cast_review.apply(store,jid,1,operation,draft['preview_sha256'])
        assert next(row['speaker'] for row in cast_review.targets(store.get(jid))
                    if row['id']==first['id'])==second['speaker']


def test_browser_preview_apply_and_stale_audio_are_bound_to_the_job(saved_cast):
    from audiobook.cast_review_server import server

    store,job = saved_cast
    ada_id = next(row['id'] for row in job['plan']['full_cast']['roles'] if row['label']=='Ada')
    job['cast_voice_selections'][ada_id] = 'narrator'
    first, second = (unit for unit in job['plan']['utterances'] if unit['cast']['speaker']==ada_id)
    pcm = b'\x00\x00' * 240
    for unit in (first, second):
        clip = clip_key(unit,job)
        job['clips'][unit['id']] = clip
        folder = store.root/'clips'/clip
        folder.mkdir(parents=True)
        (folder/'audio.pcm').write_bytes(pcm)
        fingerprint = key(voice_identity(effective_voice(job,unit))) if unit is second else key('wrong voice')
        writejson(folder/'receipt.json',{'key':clip,'samples':240,'sample_rate':RATE,'seconds':240/RATE,
                                         'sha256':digest(pcm),'voice_sha256':fingerprint})
    store.save(job)
    httpd,url = server(store,job['id'])
    thread = Thread(target=httpd.serve_forever,daemon=True)
    thread.start()
    try:
        with urlopen(url,timeout=5) as response:
            assert b'<title>Cast review' in response.read()
            assert 'frame-ancestors' in response.headers['Content-Security-Policy']
        with urlopen(url+'cast.js',timeout=5) as response:
            assert b'textContent' in response.read()
        with urlopen(url+'data',timeout=5) as response:
            data = json.load(response)
        with urlopen(url+'characters',timeout=5) as response:
            characters = json.load(response)
        assert not {'passages','occurrences','inventory'}.intersection(characters)
        role = next(row for row in characters['roles'] if row['id']==ada_id)
        assert role['rendered_sample']['id']==second['id']
        assert role['rendered_sample']['speaker']==ada_id
        with urlopen(url+role['rendered_sample']['audio'],timeout=5) as response:
            assert response.headers['Content-Type']=='audio/wav'
            assert response.read().startswith(b'RIFF')
        with urlopen(url+'series',timeout=5) as response:
            assert json.load(response)=={'books':[]}
        ada = next(row for row in data['roles'] if row['label']=='Ada')
        ben = next(row for row in data['roles'] if row['label']=='Ben')
        edit = {'revision':data['revision'],'operation':{'action':'role','role':ada['id'],'brief':'A short brief.'}}
        origin = url[:url.index('/',7)]

        def post(path, payload, *, site=origin):
            request = Request(url+path,json.dumps(payload).encode(),method='POST',
                              headers={'Origin':site,'Content-Type':'application/json'})
            with urlopen(request,timeout=5) as response:
                return json.load(response)

        with pytest.raises(HTTPError):
            post('preview',edit,site='http://localhost')
        with urlopen(url+ada['saved_voice']['audio'],timeout=5) as response:
            assert response.headers['Content-Type']=='audio/wav'
            assert response.read()==Path(job['cast_voices'][ada['id']]['reference']).read_bytes()
        review = {'revision':data['revision'],'role':ada['id'],'area':'voice','comment':'The delivery sounds too bright.'}
        entry = post('comment',review)
        assert entry['reference_sha256']==job['cast_voices'][ada['id']]['reference_sha256']
        assert post('comment',review)==entry
        with urlopen(url+'characters',timeout=5) as response:
            refreshed = json.load(response)
        assert next(row for row in refreshed['roles'] if row['id']==ada['id'])['feedback']==[entry]
        approval = {'revision':data['revision'],'role':ada['id'],'accepted':True,
                    'reference_sha256':ada['saved_voice']['reference_sha256']}
        assert not ada['casting_accepted']
        assert post('accept',approval)['accepted']
        with pytest.raises(HTTPError):
            post('accept',{**approval,'reference_sha256':ben['saved_voice']['reference_sha256']})
        with urlopen(url+'characters',timeout=5) as response:
            reviewed = {row['id']:row for row in json.load(response)['roles']}
        assert reviewed[ada['id']]['casting_accepted']
        assert not reviewed[ben['id']]['casting_accepted']
        assert not post('accept',{**approval,'accepted':False})['accepted']
        assert post('accept',approval)['accepted']
        draft = post('preview',edit)
        assert draft['affected']==[] and draft['same_requests']==draft['total_requests']
        assert store.get(job['id'])==job
        assert post('apply',{**edit,'preview_sha256':draft['preview_sha256']})['revision']==2
        with urlopen(url+'characters',timeout=5) as response:
            assert next(row for row in json.load(response)['roles'] if row['id']==ada['id'])['casting_accepted']
        with pytest.raises(HTTPError):
            post('accept',approval)
        with pytest.raises(HTTPError):
            post('comment',review)
        with pytest.raises(HTTPError):
            urlopen(url+data['passages'][0]['audio'],timeout=5)
        with pytest.raises(HTTPError):
            post('apply',{**edit,'preview_sha256':draft['preview_sha256']})
        merge = {'revision':2,'operation':{'action':'merge','role':ada['id'],'into':ben['id']}}
        preview = post('preview',merge)
        assert {row['after']['speaker'] for row in preview['affected']}=={ben['id']}
        assert post('apply',{**merge,'preview_sha256':preview['preview_sha256']})['revision']==3
    finally:
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=5)


def test_studio_counts_repeated_reader_pair_without_binding_or_bulk_edit(saved_cast):
    from audiobook import studio_server

    store,job = saved_cast
    fc = job['plan']['full_cast']
    roles = {r['label']:r['id'] for r in fc['roles']}
    leads = [{'fragment':row['id'],'incumbent':roles['Ada'],'alternative':roles['Ben'],
              'parts':[{k:p[k] for k in ('block','start','end','sha256')} for p in row['parts']]}
             for row in cast_review.targets(job) if row['speaker']==roles['Ada']]
    assert len(leads)==2
    fc.setdefault('analysis',{})['speaker_challenges'] = leads
    job['document'].setdefault('metadata', {})['cover'] = {'href':'source.jpg'}
    before = key(job)
    studio = studio_server.reading(store,job)
    assert studio['cover']
    assert (studio['reader_pairs'],studio['reader_lines'])==(1,2)
    assert len([x for x in cast_review.snapshot(store,job)['occurrences'] if 'speaker_challenge' in x])==2
    assert key(job)==before
    leads[0]['parts'][0]['sha256'] = 'old'
    assert studio_server.reading(store,job)['reader_lines']==1
    leads[1]['alternative']='retired'
    assert 'reader_pairs' not in studio_server.reading(store,job)
