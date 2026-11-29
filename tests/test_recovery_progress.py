from copy import deepcopy
import json
import sys
import pytest
from test_media import prepared
from audiobook.core import atomic,loadjson,writejson
from audiobook.jobs import summary,clip_key,repair


def test_orphaned_pipeline_reports_interruption_and_counts_only_current_observations(tmp_path):
    source=tmp_path/'source.md';source.write_text('The first complete sentence.\n\nThe next complete sentence.')
    store,j=prepared(tmp_path,source);old=clip_key(j['plan']['utterances'][0],j)
    repair(store,j['id'],retake=j['plan']['utterances'][0]['id']);j=store.get(j['id']);j['status']='rendering';store.save(j)
    current=clip_key(j['plan']['utterances'][0],j)
    previous = store.root/'clips'/old
    receipt = loadjson(previous/'receipt.json')
    current_path = store.root/'clips'/current
    atomic(current_path/'audio.pcm',(previous/'audio.pcm').read_bytes())
    writejson(current_path/'receipt.json',{**receipt,'key':current})
    writejson(store.path(j)/'pipeline.json',{'plan_sha256':j['plan']['plan_sha256'],'phase':'rendering','observed_unique_takes':3,'observed_pcm':{old:receipt['sha256'],current:receipt['sha256'],'unrelated':'another-old-recording'},'retakes':[]})
    before=deepcopy(j['plan']);result=summary(store,j)
    assert result['status']=='paused' and result['error']['code']=='worker_interrupted'
    assert result['pipeline_progress']['phase']=='interrupted' and result['pipeline_progress']['last_recorded_phase']=='rendering'
    assert result['pipeline_progress']['observed_unique_takes']==1 and result['pipeline_progress']['historical_observed_unique_takes']==3
    assert store.get(j['id'])['plan']==before


def test_status_rechecks_committed_audio_during_a_live_batch(tmp_path,capsys):
    from audiobook.cli import main

    source = tmp_path/'source.md'
    source.write_text('The first passage.\n\nA different second passage.\n\nA distinct final passage.')
    store,job = prepared(tmp_path,source)
    units = job['plan']['utterances']
    assert len(units)==3
    first,second,last = (clip_key(unit,job) for unit in units)
    job['status'] = 'rendering'
    job['clips'][units[0]['id']] = first
    store.save(job)
    # The second clip is durable and has not reached the job mapping yet.
    # The last clip file is incomplete at its recorded location.
    (store.root/'clips'/last/'audio.pcm').unlink()
    checkpoint = store.path(job)/'pipeline.json'
    receipt = loadjson(store.root/'clips'/first/'receipt.json')
    writejson(checkpoint,{'plan_sha256':job['plan']['plan_sha256'],'phase':'rendering',
        'total_unique_takes':3,'remaining_unique_takes':3,'observed_unique_takes':3,
        'observed_pcm':{first:receipt['sha256'],second:'replaced-recording',last:receipt['sha256']}})
    previous = checkpoint.read_bytes()
    with store.lock():
        assert main(['--home',str(store.root),'status',job['id'],'--json'])==0
    result = json.loads(capsys.readouterr().out)
    progress = result['pipeline_progress']
    assert result['status']=='rendering'
    assert (result['verified_clips'],result['total_unique_takes'])==(2,3)
    assert progress['remaining_unique_takes']==1 and progress['total_unique_takes']==3
    assert progress['observed_unique_takes']==1 and progress['historical_observed_unique_takes']==3
    assert checkpoint.read_bytes()==previous
    assert store.get(job['id'])['clips']==job['clips']


@pytest.mark.parametrize('status,code,checkpoint_phase,expected_phase',[
    ('failed','truncated_stream','rendering','stopped'),
    ('failed','publication_corrupt','complete','stopped'),
    ('cancelled',None,'observing','cancelled'),
    ('paused','render_batch_complete','resident_rest','resident_rest'),
    ('needs_review','source_review','source_review','source_review'),
])
def test_terminal_job_state_wins_over_stale_progress_without_rewriting_evidence(tmp_path,status,code,checkpoint_phase,expected_phase):
    source=tmp_path/'source.md';source.write_text('Keep this complete sentence and its source.')
    store,j=prepared(tmp_path,source);j['status']=status
    j['error']={'code':code,'message':'Retained terminal failure.'} if code else None
    store.save(j)
    path=store.path(j)/'pipeline.json'
    writejson(path,{'plan_sha256':j['plan']['plan_sha256'],'phase':checkpoint_phase,'error':None,'observed_pcm':{},'retakes':[]})
    checkpoint=path.read_bytes();payload=store.db.execute('SELECT payload FROM jobs WHERE id=?',(j['id'],)).fetchone()[0]
    result=summary(store,j);progress=result['pipeline_progress']
    assert result['status']==status and progress['phase']==expected_phase
    if status in ('failed','cancelled'):
        assert progress['last_recorded_phase']==checkpoint_phase
        if code:assert progress['error']==j['error']['message']
    assert path.read_bytes()==checkpoint
    assert store.db.execute('SELECT payload FROM jobs WHERE id=?',(j['id'],)).fetchone()[0]==payload


def test_status_uses_current_invocation_in_saved_qa_progress(tmp_path,monkeypatch,capsys):
    from audiobook.cli import main
    from audiobook.installation import shell_command

    source = tmp_path/'manual.txt'
    source.write_text('Keep the transcript and the review state.',encoding='utf-8')
    store,job = prepared(tmp_path,source)
    path = store.path(job)/'qa-progress.json'
    writejson(path,{'plan_sha256':job['plan']['plan_sha256'],'phase':'interrupted_or_failed',
                    'completed_unique_takes':1,'resume':f'hamr resume {job["id"]}'})
    checkpoint = path.read_bytes()
    launcher = tmp_path/'Current Hamr'/'hamr'
    launcher.parent.mkdir()
    launcher.touch()
    monkeypatch.setattr(sys,'argv',[str(launcher)])

    assert main(['--home',str(store.root),'status',job['id'],'--json'])==0
    result = json.loads(capsys.readouterr().out)
    assert result['resume']==result['qa_progress']['resume']==shell_command(
        [str(launcher),'--home',str(store.root),'resume',job['id']])
    assert result['qa_progress']['completed_unique_takes']==1
    assert path.read_bytes()==checkpoint


def test_resume_reports_preparation_instead_of_the_previous_failure(tmp_path,monkeypatch,capsys):
    from audiobook import intake, jobs
    from audiobook.cli import main
    from audiobook.core import Error, Store

    store = Store(tmp_path/'state')
    source = tmp_path/'source.txt'
    source.write_text('Keep every word.',encoding='utf-8')

    def first_failure(*args,**kwargs):
        raise Error('local_text_timeout','The earlier preparation attempt timed out.')

    monkeypatch.setattr(intake,'inspect_saved',first_failure)
    job = jobs.create(store,source,policy={'full_cast':True},cast_analysis='enhanced')
    jid = job['job']
    status = ['--home',str(store.root),'status',jid,'--json']
    assert main(status)==0
    failed = json.loads(capsys.readouterr().out)
    assert failed['status']=='needs_review' and failed['error']['code']=='local_text_timeout'

    def retry(*args,**kwargs):
        assert main(status)==0
        active = json.loads(capsys.readouterr().out)
        assert active['status']=='queued' and active['error'] is None
        assert active['cast_progress']['phase']=='starting'
        assert active['revision']==job['revision'] and active['source_sha256']==job['source_sha256']
        raise Error('text_encoding','The current attempt encountered a new source error.')

    monkeypatch.setattr(intake,'inspect_saved',retry)
    assert main(['--home',str(store.root),'resume',jid,'--json'])==3
    current = json.loads(capsys.readouterr().out)
    assert current['status']=='needs_review' and current['error']['code']=='text_encoding'
    assert current['source_sha256']==job['source_sha256']
