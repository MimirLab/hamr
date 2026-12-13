import json,subprocess
from pathlib import Path
from types import SimpleNamespace
import numpy as np,pytest
from audiobook.core import Store,Error,RATE,atomic,writejson,loadjson,key
from audiobook.jobs import create,clip_key,valid_clip,repair,cleanup,render
from audiobook.backend import validate_pcm
from audiobook.full_cast import effective_voice,voice_identity
from audiobook.qa import check,missing_parenthetical_counts,accept
import audiobook.qa_cache as cache

@pytest.fixture
def case(tmp_path,monkeypatch):
    s=Store(tmp_path/'state'); source=tmp_path/'book.md'
    source.write_text('# First\n\nThere are students (57) and faculty (four).\n\n# Second\n\nDo not lose this condition.\n')
    output = tmp_path / 'books'
    output.mkdir()
    j=s.get(create(s,source,output=output)['job']);j['backend']={'test':'not a real runtime'};j['voice']={'name':'test'};s.save(j)
    def clips():
        j=s.get(jid)
        for u in j['plan']['utterances']:
            k=clip_key(u,j);p=s.root/'clips'/k;p.mkdir(exist_ok=True)
            data=(np.sin(np.arange(RATE*3)*2*np.pi*200/RATE)*10000).astype('<i2').tobytes()
            _,receipt=validate_pcm(data);receipt['key']=k
            if 'cast' in u:
                receipt['voice_sha256']=key(voice_identity(effective_voice(j,u)))
            atomic(p/'audio.pcm',data);writejson(p/'receipt.json',receipt)
    jid=j['id'];clips();profile={'model_files':{'model.bin':'fake control'},'worker':'control; no real speech'}
    monkeypatch.setattr(cache,'observer_identity',lambda *args:dict(profile))
    calls=[]
    def run(args,**kwargs):
        request=json.loads(kwargs['input']);calls.append(request)
        texts={u['id']:u['text'] for u in s.get(jid)['plan']['utterances']}
        rows=[{'utterance':c['utterance'],'text':texts[c['utterance']],
               'segments':[{'start':0,'end':2.9,'text':texts[c['utterance']],'avg_logprob':-.1}],'seconds':.1} for c in request['clips']]
        return SimpleNamespace(stdout=json.dumps({'rows':rows}).encode())
    monkeypatch.setattr(cache.subprocess,'run',run)
    return s,jid,profile,calls,run,clips

def test_default_alerts_only_for_substantial_risks_and_recheck_without_inference(case,monkeypatch):
    from audiobook.speech_review import snapshot
    store,jid,observer,_,_,clips = case
    job = store.get(jid)
    pairs = [
        ('They watched the knight emerge from the trees.', 'They watched the night emerge from the trees.'),
        ('They spotted the lookout in the tall tree.', 'They spotted the look out in the tall tree.'),
        ('Her wool coat kept the chill at bay.', 'Her wooll coat kept the chill at bay.'),
        ('The switch stayed on through the night.', 'The switch stayed off through the night.'),
        ('They counted fifty birds beside the field.', 'They counted fifteen birds beside the field.'),
        ('The keeper returned to the valley after the sun had set.', 'The keeper returned to the valley.'),
        ('He stopped at the gate.', 'He stopped stopped at the gate.'),
    ]
    template = job['plan']['utterances'][0]
    units = job['plan']['utterances'] = [{**template,'id':f'u{i:05d}','text':text}
                                        for i,(text,_) in enumerate(pairs,1)]
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    clips()
    for unit,(_,heard) in zip(units,pairs,strict=True):
        clip = clip_key(unit,job)
        cache.write_observation(store,clip,valid_clip(store,clip),observer,
                                {'text':heard,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    def unexpected(*args,**kwargs):
        pytest.fail('Unexpected recognition or broad word check')
    monkeypatch.setattr(cache,'recognize',unexpected)
    monkeypatch.setattr('audiobook.qa_word_corroboration.check_words',unexpected)
    def verify(result):
        rows = loadjson(Path(result['report']))['rows']
        assert [(row['expected'],row['text']) for row in rows] == pairs
        assert all(row.get('diagnostic_reasons') and row['residual_word_edits'] for row in rows[:3])
        assert result['diagnostic_passages']==3
        assert [bool(row['flags']) for row in rows] == [False]*3+[True]*4
        current = store.get(jid)
        assert current['status']=='queued' and not current.get('audio_acceptances')
        assert not current.get('audio_gate_approved_takes')
        assert {g['reason']:g['count'] for g in snapshot(store,current)['groups']} == {
            'meaning':2,'cutoff':1,'extra_audio':1}
    verify(check(store,jid,None,None,require_review=True))
    verify(check(store,jid,None,None,recheck=True))


def test_advisory_alerts_check_the_disputed_site_and_preserve_label_samples(case,monkeypatch):
    from audiobook.speech_review import snapshot
    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    pairs = [
        ('By noon it kind of settled down.', 'By noon kinda settled down.'),
        ('It hit the white wall and bounced back.', 'It hit the wall and bounced back.'),
        ('Level fifty. Healing Wind III restores twenty percent.', 'Level 50. Healing Wind 3 restores 20%.'),
        ('Level fifty. Healing Wind III restores twenty percent.', 'Level 50. Healing Wind 2 restores 20%.'),
        ('Level fifty. Healing Wind III restores twenty percent.', 'Level 50. Healing Wind 3 restores 10%.'),
        ('On day four he waited in the pale light.', 'On day 4 he waited in the.'),
        ('On day four he heard the sound of the sea.', 'On day 4 he heard the sound of the sea. Seven.'),
        ('Keen Wind [Epic] protects everyone around you.', 'Keen Wind protects everyone around you.'),
        ('Red Tide [Epic] protects everyone around you.', 'Red Tide protects everyone around you.'),
        ('The keeper turned toward the far end of the valley.', 'The keeper turned toward the valley.'),
        ('She spoke and raised her hand.', 'She spoke and turned aside and raised her hand.'),
        ('He looked up. The lights failed.', 'He looked up. Lightning.'),
        ('He looked up. The lights failed. She fled.', 'He looked up. Lightning. She fled.'),
        ('Healing Wind III restores health.', 'Healing Wind 2 restores health.'),
    ]
    template = job['plan']['utterances'][0]
    units = job['plan']['utterances'] = [{**template, 'id':f'u{i:05d}', 'text':text, 'seed':100+i}
                                         for i,(text,_) in enumerate(pairs,1)]
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    clips()
    for unit,(_,heard) in zip(units,pairs,strict=True):
        clip = clip_key(unit,job)
        cache.write_observation(store,clip,valid_clip(store,clip),primary,
                                {'text':heard,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    monkeypatch.setattr(cache,'recognize',lambda *a,**k:pytest.fail('Unexpected inference'))
    result = check(store,jid,None,None,require_review=True)
    rows = loadjson(Path(result['report']))['rows']
    assert [n for n,row in enumerate(rows) if not row['flags']]==[0,1,2]
    assert all(row['diagnostic_reasons'] for row in rows[:3])
    data = snapshot(store,store.get(jid))
    assert data['word_groups']==[]
    assert data['workload']['items']==data['count']-1
    assert data['workload']['patterns']==[{'label':'Missing label · epic','count':2,'first':units[7]['id']}]
    assert not store.get(jid).get('audio_acceptances')
    assert check(store,jid,None,None,recheck=True,all_differences=True)['flagged_passages']==len(pairs)


def test_alert_readbacks_use_only_exact_takes_and_stop_at_first_disagreement(case,monkeypatch):
    from audiobook import checks_setup
    from audiobook.qa import flag
    from audiobook.speech_review import snapshot
    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    pairs = [
        ('She watched the pale light flicker.', 'She watched the flicker.'),
        ('They took fifty steps.', 'They took fifteen steps.'),
        ('The birds did not return.', 'The birds did return.'),
        ('The keeper walked into the woods as night fell.', 'The keeper walked into the woods.'),
        ('His wool coat kept him warm.', 'His wooll coat kept him warm.'),
    ]
    template = job['plan']['utterances'][0]
    units = job['plan']['utterances'] = [{**template, 'id':f'u{i:05d}', 'text':text}
                                         for i,(text,_) in enumerate(pairs,1)]
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    clips()
    for unit,(_,heard) in zip(units,pairs,strict=True):
        clip = clip_key(unit,job)
        cache.write_observation(store,clip,valid_clip(store,clip),primary,
                                {'text':heard,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    monkeypatch.setattr(checks_setup,'configured',lambda _: {'python':'/local-python','model':'third'})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        primary if model=='first' else {'model_files':{'model.bin':model}})
    clip = clip_key(units[0],job)
    cache.write_observation(store,clip,valid_clip(store,clip),{'model_files':{'model.bin':'second'}},
                            {'text':pairs[0][0],'seconds':3,'segments':[],'timing_kind':'unavailable'})
    requested = []
    def recognize(python,model,clips):
        ids = [clip['utterance'] for clip in clips]
        requested.append((model,ids))
        # The third checker contradicts the second on the number. Both
        # recover the missing negation. No extra model runs for the cutoff.
        return [{'text':pairs[i][int(model=='third' and i==1)],
                 'segments':[],'seconds':3,'timing_kind':'unavailable'}
                for i,u in enumerate(units) if u['id'] in ids]
    monkeypatch.setattr(cache,'recognize',recognize)
    report = loadjson(Path(check(store,jid,'python','first',require_review=True,second_model='second')['report']))
    assert requested==[('second',[u['id'] for u in units[1:3]]),('third',[u['id'] for u in units[1:3]])]
    assert [bool(row['flags']) for row in report['rows']]==[False,True,False,True,False]
    for i in (0,2):
        row = report['rows'][i]
        assert row['text']==pairs[i][1] and row['word_errors'] and row['diagnostic_reasons']
        assert row['residual_word_edits'] and len(row['alert_readbacks'])==(1 if i==0 else 2)
    data = snapshot(store,store.get(jid))
    assert {r['second_transcript'] for g in data['groups'] for r in g['passages']}=={pairs[1][1],None}
    monkeypatch.setattr(cache,'recognize',lambda *a,**k:pytest.fail('Unexpected inference'))
    monkeypatch.setattr(cache,'observer_identity',lambda *a,**k:pytest.fail('Unexpected probe'))
    assert check(store,jid,None,None,recheck=True)['flagged_passages']==2
    flag(store,jid,units[0]['id'],'I heard missing speech.')
    assert check(store,jid,None,None,recheck=True)['flagged_passages']==3
    assert not store.get(jid).get('audio_acceptances')
    # Changing the PCM invalidates both positive readbacks, even at the
    # same clip key. Supply only the primary observation for the new take.
    unit = units[2]
    clip = clip_key(unit,job)
    folder = store.root/'clips'/clip
    data = (np.sin(np.arange(RATE*3)*2*np.pi*330/RATE)*10000).astype('<i2').tobytes()
    _,receipt = validate_pcm(data)
    receipt['key'] = clip
    atomic(folder/'audio.pcm',data)
    writejson(folder/'receipt.json',receipt)
    cache.write_observation(store,clip,receipt,primary,{'text':pairs[2][1],'segments':[],
                                                        'seconds':3,'timing_kind':'unavailable'})
    changed = loadjson(Path(check(store,jid,None,None,recheck=True)['report']))['rows'][2]
    assert changed['flags'] and 'alert_readbacks' not in changed


def qa(case,**kwargs):
    s,jid,*_=case
    return check(s,jid,Path('/not-executed'),Path('/not-executed-model'),all_clips=True,all_differences=True,**kwargs)


@pytest.mark.parametrize(('stale','transport'), [(None,'api'),(None,'cli'),(None,'http'),
                                                ('recording','api'),('membership','api')])
def test_repeated_word_review_is_exact_and_bulk_accept_is_atomic(case, stale, transport):
    from audiobook import qa as decisions
    from audiobook.speech_review import snapshot
    store,jid,observer,_,_,clips = case
    job = store.get(jid)
    template = job['plan']['utterances'][0]
    pairs = [('The Caerphilly cheese was ready for the table.',
              'The Care Philly cheese was ready for the table.'),
             ('We brought Caerphilly cheese home for our supper.',
              'We brought Care Philly cheese home for our supper.'),
             ('We brought Caerphilly cheese home after the milk had cooled.',
              'We brought Care Philly cheese home.')]
    job['plan']['utterances'] = [{**template,'id':f'u{i:05d}','text':text}
                                for i,(text,_) in enumerate(pairs,1)]
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job);clips()
    for unit,(_,heard) in zip(job['plan']['utterances'],pairs,strict=True):
        clip = clip_key(unit,job)
        cache.write_observation(store,clip,valid_clip(store,clip),observer,
                                {'text':heard,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    qa(case,require_review=True)
    job = store.get(jid)
    data = snapshot(store,job)
    [group] = data['word_groups']
    assert group['count'] == 2
    assert group['label'] == 'caerphilly ×2'
    assert data['workload']['items']==2 and data['count']==3
    assert data['workload']['audio_seconds']==9
    assert data['workload']['queues']=={'Listen first':1,'Recurring words':2,'Other differences':0}
    assert data['workload']['patterns'][0]['count']==2
    assert data['groups'][0]['reason']=='cutoff'
    assert not data['groups'][0]['passages'][0].get('review_pattern')
    assert {member['utterance'] for member in group['members']} == {'u00001','u00002'}
    before = store.get(jid)
    if stale == 'recording':
        unit = job['plan']['utterances'][1]
        clip = clip_key(unit,job)
        path = store.root/'clips'/clip
        pcm = (np.sin(np.arange(RATE*3)*2*np.pi*300/RATE)*10000).astype('<i2').tobytes()
        _,receipt = validate_pcm(pcm);receipt['key'] = clip
        atomic(path/'audio.pcm',pcm);writejson(path/'receipt.json',receipt)
    elif stale == 'membership':
        report_path = store.path(job)/'qa-r1.json'
        report = loadjson(report_path)
        report['rows'][1]['residual_word_edits'][0]['observed'] = ['different']
        writejson(report_path,report)
    if stale:
        with pytest.raises(Error) as error:
            decisions.accept_group(store,jid,group['id'],'Sampled the pronunciation.',expect_revision=job['revision'])
        assert error.value.code == 'review_changed'
        assert store.get(jid) == before
    else:
        note='Sampled both recordings; the name is correct.'
        if transport=='cli':
            from audiobook.cli import main
            assert main(['--home',str(store.root),'review',jid,'--accept-group',group['id'],
                         '--reason',note,'--expect-revision',str(job['revision']),'--json'])==0
        elif transport=='http':
            from audiobook.speech_review_server import server
            from http.client import HTTPConnection
            from threading import Thread
            from urllib.parse import urlsplit
            httpd,url=server(store,jid)
            thread=Thread(target=httpd.serve_forever);thread.start()
            address=urlsplit(url)
            connection=HTTPConnection(address.hostname,address.port,timeout=5)
            try:
                connection.request('POST',address.path+'decision',
                    json.dumps({'action':'accept_group','group':group['id'],'reason':note,'revision':job['revision']}),
                    {'Content-Type':'application/json','Origin':'http://'+address.netloc})
                response=connection.getresponse()
                assert response.status==200, response.read()
                assert json.loads(response.read())['count']==1
            finally:
                connection.close();httpd.shutdown();thread.join();httpd.server_close()
        else:
            decisions.accept_group(store,jid,group['id'],note,expect_revision=job['revision'])
        result = store.get(jid)
        assert [row['utterance'] for row in result['audio_acceptances']] == ['u00001','u00002']
        assert [row['utterance'] for row in result['audio_review']] == ['u00003']
        assert not snapshot(store,result)['word_groups']


def test_cast_name_spellings_keep_pcm_bound_evidence_and_other_word_holds(case, monkeypatch):
    s, jid, primary, _, _, clips = case
    job = s.get(jid)
    old = job['plan']['utterances'][0]
    samples = [('“Jon,”', 'John', 'John'), ('Mira said,', 'Mirror said', 'Mira said'),
               ('Mira said she would return.', 'Mirror said she would retreat.', 'Mira said she would return.'),
               ('Mira whispered.', 'Maria whispered.', 'Mira whispered.'),
               ('Mira cried.', 'Mirror cried.', 'Mirror cried.')]
    units = [{**old, 'id': f'u{i:05d}', 'text': printed, 'cast': {'speaker':'narrator','reading_parts':[{}]}}
             for i, (printed, _, _) in enumerate(samples)]
    job['plan']['utterances'] = units
    job['plan']['full_cast'] = {'roles': [{'id': f'character:{name}', 'label': name} for name in ('Mira','Jon')]}
    job['plan']['plan_sha256'] = key(job['plan'])
    job['voice'].update(reference_sha256='test reference', transcript='read by a synthetic observer')
    s.save(job)
    clips()
    second = {'model_files': {'model.bin': 'distinct test observer'}}
    def raw(text):
        return {'text':text, 'segments':[], 'seconds':3, 'timing_kind':'unavailable'}
    for u, (_, first_text, second_text) in zip(units, samples):
        k = clip_key(u,job)
        receipt = valid_clip(s,k)
        cache.write_observation(s,k,receipt,primary,raw(first_text))
        cache.write_observation(s,k,receipt,second,raw(second_text))
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        second if Path(model).name=='control-second' else primary)
    assert qa(case,require_review=True,second_model=Path('/control-second'))['flagged_passages'] == 3
    report = loadjson(s.path(job)/'qa-r1.json')
    jon, mira, *holds = report['rows']
    assert jon['text'] == 'John' and jon['cast_name_resolution']['kind'] == 'same_dictionary_pronunciation'
    assert mira['raw_word_errors'] == 1 and mira['word_errors'] == 0
    assert mira['cast_name_resolution']['observation']['text'] == 'Mira said'
    assert all(row['flags'] and 'cast_name_resolution' not in row for row in holds)
    assert not s.get(jid).get('audio_acceptances')

    def unavailable(*args, **kwargs):
        pytest.fail('Recheck unexpectedly loaded an observer')
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    monkeypatch.setattr(cache,'recognize',unavailable)
    assert check(s,jid,None,None,recheck=True,all_differences=True)['flagged_passages'] == 3


def test_cast_name_spelling_does_not_merge_distinct_printed_roles():
    from audiobook.cast_name_qa import name_roles, spelling_candidate
    from audiobook.speech_compare import notation_observation

    unit = {'text':'“Jon,”', 'cast':{'reading_parts':[{}]}}
    row = {'comparison_text':'John', 'word_errors':1, 'observation_warnings':[]}
    assert spelling_candidate(unit,row,{'jon'})
    assert spelling_candidate(unit,row,{'jon','john'}) is None
    assert spelling_candidate({'text':'“Jon,”'},row,{'jon'}) is None
    assert notation_observation('Jon asked for tea.', 'John asked for tea.',
                                name_roles={'jon':{'character:a'}, 'john':{'character:b'}}) == 'John asked for tea.'
    assert notation_observation('Jon asked for tea.', 'John asked for tea.',
                                name_roles={'jon':{'character:a'}, 'john':{'character:a'}}) == 'Jon asked for tea.'
    job = {'plan':{'full_cast':{'roles':[{'id':'character:a','label':'Jon'},
                                      {'id':'character:b','label':'Captain John','aliases':['Capt. John']}]}}}
    roles = name_roles(job)
    assert spelling_candidate(unit,row,roles) is None
    unit['text'] = 'Jon’s letter arrived.'
    row['comparison_text'] = "John's letter arrived."
    assert spelling_candidate(unit,row,{'jon'})['kind']=='same_dictionary_pronunciation'
    assert spelling_candidate(unit,row,roles) is None

def test_name_corroboration_checks_exact_audio_and_retains_real_conflicts(case,monkeypatch):
    from audiobook import checks_setup
    from audiobook.speech_review import snapshot

    store,jid,primary,_,_,add_clips = case
    primary['profile'] = 'fluid-int8'
    second = {'model_files':{'model.bin':'second weights'}}
    third = {'model_files':{'model.bin':'third weights'}}
    samples = [
        ('Anthea said.','Anthea said.','And Thea said.','Anthea said.','Anthea said.'),
        ('I called Falmouth.','I called Falmouth.','I called Fulmouth.','I called Falmouth.','I called Fulmouth.'),
        ('Ramon nodded.','Ramon nodded.','Raymond nodded.','Ramon nodded.','Ramon nodded.'),
        ('Robert came home.','Robert came home.','Robot came home.','Robert came later.','Robert came home.'),
        ('Robert asked us to bring it home.','Robert asked us to bring it home.','Robert asked us.','',''),
        ('Poiccart stopped.','Pwah-cart stopped.','Paw card stopped.','Pockart stopped.','Pockart stopped.'),
        ('Anthea saw Anthea.','Anthea saw Anthea.','And Thea saw And Thea.','Anthea saw Anthea.','Anthea saw Anthea.'),
        ('Falmouth told Ramon.','Falmouth told Ramon.','Fulmouth told Ramone.','Falmouth told Ramon.','Fulmouth told Ramon.'),
        ('Robert called Ramon.','Robert called Ramon.','Robot called Raymond.','Robert called Ramon.','Robert called Ramon.'),
        ('Will will see Ramon.','Will will see Ramon.','Will wheel see Ramone.','Will will see Ramon.','Will will see Ramon.'),
        ('Robert went to Falmouth.','Robert went to Falmouth.','Robot went to Fulmouth.','Robert went to Falmouth.','Robert went to Falmouth.'),
        ('Robert asked that Ramon would come early.','Robert asked that Ramon would come early.',
         'Robot asked that Ramone would come.','Robert asked that Ramon would come early.','Robert asked that Ramon would come early.'),
    ]
    job = store.get(jid)
    template = job['plan']['utterances'][0]
    blocks = []
    units = []
    for index,(original,planned,*_) in enumerate(samples):
        identifier = f'b{index}'
        blocks.append({**job['document']['blocks'][0],'id':identifier,'source':original})
        units.append({**template,'id':f'u{index:05d}','text':planned,'sources':[identifier],
            'cast':{'speaker':'narrator','reading_parts':[{'block':identifier,'start':0,'end':len(original)}]}})
    job['document']['blocks'] = blocks
    job['plan']['utterances'] = units
    job['plan']['full_cast'] = {'roles':[{'id':f'character:{name}','label':name}
        for name in ('Anthea','Falmouth','Ramon','Raymond','Robert','Poiccart','Will')]}
    job['plan']['aliases'] = {'Poiccart':'Pwah-cart'}
    job['plan']['plan_sha256'] = key(job['plan'])
    job['voice'].update(reference_sha256='test reference',transcript='Neutral recording.')
    store.save(job)
    add_clips()
    for unit,(_,_,*observations) in zip(units,samples,strict=True):
        clip = clip_key(unit,job)
        receipt = valid_clip(store,clip)
        for identity,text in zip((primary,second,third),observations,strict=True):
            cache.write_observation(store,clip,receipt,identity,
                {'text':text,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        {'small':second,'base':third}.get(Path(model).name,primary))
    monkeypatch.setattr(checks_setup,'configured',lambda store:{'model':'base'})

    report = qa(case,require_review=True,second_model=Path('small'))
    assert report['flagged_passages']==9
    saved = loadjson(store.path(job)/'qa-r1.json')
    valid,other,competing,single,missing,pronounced,repeated,multi,changed,modal,corroborated,clipped = saved['rows']
    assert valid['raw_word_errors']==2 and valid['word_errors']==0
    assert valid['cast_name_resolution']['kind']=='corroborated_name_reading'
    assert saved['word_errors']==sum(row['word_errors'] for row in saved['rows'])
    assert other['cast_name_dispute']['second_observation']['matches_reading']
    assert not other['cast_name_dispute']['third_observation']['matches_reading']
    assert competing['cast_name_dispute']['different_cast_name']
    assert 'third_observation' not in single['cast_name_dispute']
    assert 'third_observation' not in competing['cast_name_dispute']
    assert 'cast_name_dispute' not in missing
    assert pronounced['cast_name_dispute']['printed']=='Poiccart'
    assert repeated['flags']==[] and [site['printed'] for site in repeated['cast_name_resolution']['sites']]==['Anthea','Anthea']
    assert multi['cast_name_dispute']['printed']=='Falmouth, Ramon' and multi['flags']
    assert changed['cast_name_dispute']['different_cast_name'] and changed['flags']
    assert 'third_observation' not in changed['cast_name_dispute']
    assert 'cast_name_dispute' not in modal and modal['flags']
    assert corroborated['flags']==[] and len(corroborated['cast_name_resolution']['sites'])==2
    assert 'cast_name_dispute' not in clipped and clipped['flags']
    current = snapshot(store,store.get(jid))
    group, = [g for g in current['groups'] if g['reason']=='name']
    assert {p['pattern'] for p in group['passages']}=={'Falmouth','Robert','Poiccart','Falmouth, Ramon'}
    read, = [p for p in group['passages'] if p['pattern']=='Poiccart']
    assert read['second_transcript']=='Pockart stopped.'
    two_names, = [p for p in group['passages'] if p['pattern']=='Falmouth, Ramon']
    assert two_names['listen_for']==['Falmouth','Ramon']

    def unavailable(*args):
        pytest.fail('Comparison-only recheck should use the existing receipts')
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    monkeypatch.setattr(cache,'recognize',unavailable)
    after = qa(case,recheck=True)
    assert after['flagged_passages']==9
    assert after['observation_checkpoints']['recognized_unique_takes']==0
    restored = loadjson(store.path(job)/'qa-r1.json')
    assert restored['rows']==saved['rows']


def test_name_dispute_checks_the_complete_printed_name_around_the_changed_word():
    from audiobook.cast_name_qa import name_dispute, pronunciation_forms
    from audiobook.speech_compare import comparison_tokens, residual_edits

    forms = pronunciation_forms({'plan':{}},{
        'the psammead':{'character:first','character:second'},
        'the visitor':{'character:visitor'}, 'the artist':{'character:artist'},
    })

    def dispute(expected, heard, printed=None):
        source = printed if printed is not None else expected
        unit = {'text':expected,'cast':{'reading_parts':[{'block':'source','start':0,'end':len(source)}]}}
        review = {'comparison_text':heard,'residual_word_edits':residual_edits(
            comparison_tokens(expected),comparison_tokens(heard))}
        return name_dispute(unit,review,forms,{'source':source})

    assert dispute('I heard the Psammead at the door.','I heard the Samoyed at the door.')=={
        'printed':'the Psammead','recognized':'the samoyed','different_cast_name':False}
    assert dispute("I heard the Psammead's voice.","I heard the Samoyed's voice.")['printed']=="the Psammead's"
    assert dispute('I heard the Psammead at the door.','I heard the Visitor at the door.')['different_cast_name']
    assert dispute('I heard the Psammead at the door.','I heard a Samoyed at the door.') is None
    assert dispute('I heard the Psammead at the door.','I heard the Samoyed by the door.') is None
    assert dispute('I heard the Psammead at the door.','I heard the Samoyed at the door.',
                   'A voice came from the door.') is None
    assert dispute('The artist waited at the door.','The painter waited at the door.') is None


def test_word_timed_names_preserve_competing_roles_and_require_literal_spellings(case,monkeypatch):
    from audiobook import checks_setup

    store,jid,primary,_,_,add_clips = case
    primary['profile'] = 'fluid-int8'
    coarse = {'model_files':{'model.bin':'coarse weights'}}
    challenger = {'model_files':{'model.bin':'ordinary challenger weights'}}
    timed = {'model_files':{'model.bin':'timed weights'}}
    aligner = store.root/'timing-model'
    aligner.mkdir()
    (aligner/'model.bin').touch()
    examples = [
        ('Ramon crossed the bridge.','Ramone crossed the bridge.',
         'Ramone crossed the narrow bridge.',None,2.8),
        ('Ramon waited beside the door.','Ramone waited beside the door.',
         'Raymond waited by the door.',None,2.8),
        ('Ramon called from inside.','Raymond called from inside.',
         'Ramone called from inside.',None,2.8),
        ('Jon met us after dark.','Jahn met us after dark.',
         'Jahn met us after dark.','John met us after dark.',2.8),
        ('Ramon took the path north.','Ramone took the path north.',
         'Ramone took the path north.',None,3.4),
    ]
    job = store.get(jid)
    template = job['plan']['utterances'][0]
    block_template = job['document']['blocks'][0]
    units, blocks = [], []
    for index,(source,*_) in enumerate(examples):
        block = f'b{index}'
        blocks.append({**block_template,'id':block,'source':source})
        units.append({**template,'id':f'u{index:05d}','text':source,'sources':[block],
                      'cast':{'speaker':'narrator','reading_parts':[{'block':block,'start':0,'end':len(source)}]}})
    job['document']['blocks'] = blocks
    job['plan']['utterances'] = units
    job['plan']['full_cast'] = {'roles':[{'id':f'character:{name}','label':name} for name in ('Ramon','Raymond','Jon')]}
    job['plan']['plan_sha256'] = key(job['plan'])
    job['voice'].update(reference_sha256='test reference',transcript='Neutral recording.')
    store.save(job)
    add_clips()

    def raw(text, end=2.8):
        return {'text':text,'segments':[{'text':text,'start':0,'end':end,'avg_logprob':-.1}],'seconds':1}

    for unit,(source,first,other,aligned,coarse_end) in zip(units,examples,strict=True):
        clip = clip_key(unit,job)
        current = valid_clip(store,clip)
        cache.write_observation(store,clip,current,primary,raw(first))
        cache.write_observation(store,clip,current,coarse,raw(source,coarse_end))
        cache.write_observation(store,clip,current,challenger,raw(other))
        aligned = aligned or source
        words = [dict(text=word,start=i*.2,end=(i+1)*.2,avg_logprob=-.1) for i,word in enumerate(aligned.split())]
        cache.write_observation(store,clip,current,timed,{'text':aligned,'segments':words,'seconds':1})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        {'small':coarse,'base':challenger,'timing-model':timed}.get(Path(model).name,primary))
    monkeypatch.setattr(checks_setup,'configured',lambda store:{'model':'base','word_timing_model':str(aligner)})

    result = qa(case,require_review=True,second_model=Path('small'))
    report = loadjson(Path(result['report']))
    exact, other_name, primary_name, other_spelling, late = report['rows']
    assert exact['flags']==[] and exact['word_timing_resolution']['pcm_sha256']==exact['pcm_sha256']
    assert [observation['observer_sha256'] for observation in exact['word_timing_resolution']['observations']]==[
        key(coarse),key(timed)]
    assert other_name['cast_name_dispute']['third_observation']['text'].startswith('Raymond')
    assert primary_name['cast_name_dispute']['different_cast_name']
    assert all(row['flags'] and 'word_timing_resolution' not in row for row in (
        other_name,primary_name,other_spelling,late))
    assert result['flagged_passages']==4

    def unavailable(*args,**kwargs):
        pytest.fail('Recheck must use the saved readbacks')
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    monkeypatch.setattr(cache,'recognize',unavailable)
    replay = qa(case,recheck=True)
    assert loadjson(Path(replay['report']))['rows']==report['rows']


@pytest.mark.parametrize('invalid_coarse',[False,True])
def test_repeated_word_timing_checks_advance_past_cached_disagreements(case,monkeypatch,invalid_coarse):
    from audiobook import checks_setup, qa_word_timing

    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    units = job['plan']['utterances'][:3]
    for unit,place in zip(units,('door','landing','table'),strict=True):
        unit['text'] = 'Lanterns burned softly beside the '+place+'.'
        unit['protected_counts'] = []
    job['plan']['utterances'] = units
    store.save(job)
    clips()
    extra = store.root/'third-model'
    extra.mkdir()
    (extra/'model.bin').touch()
    coarse_path = Path('/independent-model')
    coarse = {'model_files':{'model.bin':'independent model'}}
    timed = {**coarse,'word_timing_worker':True}
    confirmation = {'model_files':{'model.bin':'third speech model'},'word_timing_worker':True}
    monkeypatch.setattr(qa_word_timing,'MAX_TAKES',1)
    monkeypatch.setattr(checks_setup,'configured',lambda _:{'word_timing_model':str(extra)})
    def observer(_,model,worker):
        if model==coarse_path:
            return timed if worker==qa_word_timing.WORKER else coarse
        return confirmation if model==extra else primary

    def observation(text,end=2.8):
        return {'text':text,'segments':[{'text':text,'start':0,'end':end,'avg_logprob':-.1}],'seconds':.1}

    for unit in units:
        take = clip_key(unit,job)
        receipt = valid_clip(store,take)
        cache.write_observation(store,take,receipt,primary,
                                observation(unit['text'].replace('Lanterns','Candles')))
        cache.write_observation(store,take,receipt,coarse,observation(unit['text'],8 if invalid_coarse else 2.8))

    requested = []
    def recognize(_,model,inputs,*,worker):
        assert worker==qa_word_timing.WORKER
        output = []
        for item in inputs:
            unit, = [u for u in units if u['id']==item['utterance']]
            requested.append((model,unit['id']))
            text = unit['text'].replace('Lanterns','Candles') if unit==units[0] else unit['text']
            output.append(observation(text))
        return output

    monkeypatch.setattr(cache,'observer_identity',observer)
    monkeypatch.setattr(cache,'recognize',recognize)
    for remaining in (3,2,1,1):
        result = qa(case,require_review=True,second_model=coarse_path)
        assert result['flagged_passages']==remaining
    rows = loadjson(Path(result['report']))['rows']
    assert rows[0]['flags'] and 'word_timing_resolution' not in rows[0]
    assert all(row['word_timing_resolution']['pcm_sha256']==row['pcm_sha256'] for row in rows[1:])
    assert [uid for model,uid in requested if model==extra]==[u['id'] for u in units[int(invalid_coarse):]]
    assert [uid for model,uid in requested if model==coarse_path]==(
        [u['id'] for u in units] if invalid_coarse else [])


def test_word_timing_keeps_valid_earlier_observers_when_a_new_checker_is_configured(case,monkeypatch):
    from audiobook import checks_setup

    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    first,second = job['plan']['utterances'][:2]
    first['text'],second['text'] = ('Lanterns burned softly.', 'Candles flickered quietly.')
    for unit in (first,second):
        unit['protected_counts'] = []
    job['plan']['utterances'] = [first,second]
    store.save(job)
    clips()
    coarse_path = Path('/independent-model')
    coarse = {'model_files':{'model.bin':'distinct coarse model'}}
    older_path = store.root/'earlier'
    current_path = store.root/'current'
    earlier = {'model_files':{'model.bin':'earlier timed model'},'device':'cuda'}
    current = {'model_files':{'model.bin':'current timed model'},'device':'cpu'}
    for path in (older_path,current_path):
        path.mkdir()
        (path/'model.bin').touch()
    settings = {'word_timing_model':str(older_path)}
    monkeypatch.setattr(checks_setup,'configured',lambda _:settings)
    monkeypatch.setattr(cache,'observer_identity',lambda _,model,worker:
                        {coarse_path:coarse,older_path:earlier,current_path:current}.get(model,primary))

    def observation(text):
        return {'text':text,'segments':[{'text':text,'start':0,'end':2.8,'avg_logprob':-.1}],'seconds':.1}

    for unit in (first,second):
        take = clip_key(unit,job)
        receipt = valid_clip(store,take)
        expected = unit['text']
        wrong = 'Curtains '+expected.split(' ',1)[1]
        for identity,text in ((primary,wrong),(coarse,expected),
                              (earlier,expected if unit is first else wrong),
                              (current,expected if unit is second else wrong)):
            cache.write_observation(store,take,receipt,identity,observation(text))
    monkeypatch.setattr(cache,'recognize',lambda *args,**kwargs:pytest.fail('Every readback is cached.'))

    original = qa(case,require_review=True,second_model=coarse_path)
    assert original['flagged_passages']==1
    settings['word_timing_model'] = str(current_path)
    refreshed = qa(case,require_review=True,second_model=coarse_path)
    latest = loadjson(Path(refreshed['report']))
    assert refreshed['flagged_passages']==0
    assert latest['word_timing_observers']['second']==current
    assert latest['word_timing_observer_history'][0]['second']==earlier
    assert [row['word_timing_resolution']['observations'][1]['observer_sha256']
            for row in latest['rows']]==[key(earlier),key(current)]
    assert qa(case,recheck=True)['flagged_passages']==0
    assert loadjson(Path(refreshed['report']))['rows']==latest['rows']


def test_cache_only_word_timing_uses_every_bound_pair_on_long_recordings(case,monkeypatch):
    from audiobook.qa_word_timing import MAX_TAKES

    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    template = job['plan']['utterances'][0]
    successes = MAX_TAKES+2
    units = [{**template,'id':f'u{index:05d}',
              'text':f'The carpenter bolted the marked door tagged fixture{index} before leaving.'}
             for index in range(successes+3)]
    job['plan']['utterances'] = units
    job['plan']['plan_sha256'] = key({k:v for k,v in job['plan'].items() if k!='plan_sha256'})
    store.save(job)
    clips()
    coarse = {'model_files':{'model.bin':'ordinary weights'}}
    first = {'model_files':{'model.bin':'first word timing weights'}}
    second = {'model_files':{'model.bin':'second word timing weights'}}

    for index,unit in enumerate(units):
        clip = clip_key(unit,job)
        receipt = valid_clip(store,clip)
        text = unit['text']
        difference = text.replace('carpenter','gardener')
        cache.write_observation(store,clip,receipt,primary,
                                {'text':difference,'segments':[],'seconds':0,'timing_kind':'unavailable'})
        if index==successes+2:
            cache.write_observation(store,clip,receipt,coarse,
                                    {'text':difference,
                                     'segments':[dict(text=difference,start=0,end=2.7,avg_logprob=-.1)],
                                     'seconds':0})
        words = [dict(text=word,start=.2*i,end=.2*(i+1),avg_logprob=-.1)
                 for i,word in enumerate(text.split())]
        cache.write_observation(store,clip,receipt,first,{'text':text,'segments':words,'seconds':0})
        if index!=successes:
            if index==successes+1:
                words[-1]['end'] = 3.5
            cache.write_observation(store,clip,receipt,second,{'text':text,'segments':words,'seconds':0})
    original = qa(case,require_review=True)
    assert original['flagged_passages']==len(units)
    path = Path(original['report'])
    report = loadjson(path)
    writejson(path,{**report,'word_timing_observers':{'coarse':coarse,'first':first,'second':second}})

    def unavailable(*args,**kwargs):
        pytest.fail('Comparison-only recheck loaded an observer')
    monkeypatch.setattr(cache,'recognize',unavailable)
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    replay = qa(case,recheck=True)
    rows = loadjson(Path(replay['report']))['rows']
    assert replay['flagged_passages']==3
    assert all(row['audio_seconds']>1.25 and row['word_timing_resolution']['pcm_sha256']==row['pcm_sha256']
               for row in rows[:successes])
    assert all(row['flags'] and 'word_timing_resolution' not in row for row in rows[successes:])


def test_review_finds_mentioned_names_without_changing_saved_speech_evidence(case, capsys):
    from audiobook.cli import main
    from audiobook.core import filehash

    store, jid, primary, calls, _, add_clips = case
    job = store.get(jid)
    template = job['plan']['utterances'][0]
    original = '“Thou art free. Wulfric de Talbot warreth not with babes, and Jakin here shall bear thee company.”'
    samples = [
        (original, original.replace('Wulfric', 'Wulfrig').replace('Jakin', 'Jacin'), original),
        (original, original.replace('Talbot', 'Tolbert'), original),
        (original, original.replace('Jakin', 'Simon'), original),
        (original, original.replace('Jakin', 'Jacin').replace('bear', 'bring'), original),
        (original, original.replace('Jakin', 'Jacin'), original.replace('Jakin', 'Jacin')),
        ('Morning came too soon.', 'Warning came too soon.', 'Morning came too soon.'),
        ('He called Us at the gate.', 'He called wuss at the gate.', 'He called Us at the gate.'),
        ('She saw the Ptero-what-do-you-call-thems.', 'She saw the Tarot what do you call thems.',
         'She saw the Ptero-what-do-you-call-thems.'),
    ]
    blocks, units = [], []
    for index, (planned, _, source) in enumerate(samples):
        block = f'b{index}'
        blocks.append({**job['document']['blocks'][0], 'id':block, 'source':source})
        units.append({**template, 'id':f'u{index:05d}', 'text':planned, 'seed':42+index, 'sources':[block],
                      'cast':{'speaker':'narrator', 'reading_parts':[{'block':block, 'start':0, 'end':len(source)}]}})
    job['document']['blocks'] = blocks
    job['plan']['utterances'] = units
    job['plan']['full_cast'] = {'roles':[{'id':'character:simon','label':'Simon'}]}
    job['plan']['plan_sha256'] = key(job['plan'])
    job['voice'].update(reference_sha256='test reference', transcript='Neutral recording.')
    store.save(job)
    add_clips()
    for unit, (_, heard, _) in zip(units, samples, strict=True):
        clip = clip_key(unit, job)
        cache.write_observation(store, clip, valid_clip(store, clip), primary,
                                {'text':heard, 'segments':[], 'seconds':3, 'timing_kind':'unavailable'})
    assert qa(case, require_review=True)['flagged_passages'] == len(samples)
    report = store.path(job)/'qa-r1.json'
    digest = filehash(report)
    before = store.get(jid)
    assert main(['--home', str(store.root), 'review', jid, '--json']) == 0
    data = json.loads(capsys.readouterr().out)
    assert data['status'] == 'queued' and data['count'] == len(samples)
    groups = {group['reason']:group['passages'] for group in data['groups']}
    assert [entry['listen_for'] for entry in groups['name']] == [['Wulfric de Talbot', 'Jakin'], ['Wulfric de Talbot']]
    assert [entry['utterance'] for entry in groups['words']] == [row['id'] for row in units[2:]]
    assert groups['name'][0]['transcript'] == samples[0][1]
    assert filehash(report) == digest and store.get(jid) == before and not calls


def test_repeat_qa_reuses_only_raw_observations_and_rescores(case):
    s,jid,profile,calls,_,_=case;qa(case,require_review=True);first=len(calls);result=qa(case,require_review=True)
    assert len(calls)==first and result['flagged_passages']==0
    report=loadjson(s.path(s.get(jid))/'qa-r1.json')
    assert report['observation_checkpoints']['recognized_unique_takes']==0
    stored=next((s.root/'clips').glob('*/asr-*.json'))
    assert set(loadjson(stored)['observation'])=={'text','segments','seconds'}
    cleanup(s,apply=True);assert stored.exists()


def test_review_prioritizes_an_exact_missing_opening_without_accepting_saved_audio(case, capsys):
    from audiobook.cli import main
    from audiobook.core import filehash

    store, jid, observer, calls, _, add_clips = case
    job = store.get(jid)
    readings = (
        ('“All right,”', 'Right.'),
        ('The last boat turned for home.', 'Last boat turned for home.'),
        ('She took one long breath.', 'She took one breath.'),
        ('There were two choices.', 'Were two choices.'),
    )
    template = job['plan']['utterances'][0]
    units = [{**template, 'id':f'u{i:05d}', 'text':written} for i,(written,_) in enumerate(readings,1)]
    job['plan']['utterances'] = units
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    add_clips()
    for unit, (_, heard) in zip(units,readings,strict=True):
        clip = clip_key(unit,job)
        cache.write_observation(store,clip,valid_clip(store,clip),observer,
                                {'text':heard,'segments':[],'seconds':0.1,'timing_kind':'unavailable'})
    assert qa(case,require_review=True)['flagged_passages'] == len(readings)
    saved = store.get(jid)
    report = store.path(saved)/'qa-r1.json'
    before = filehash(report)
    assert main(['--home',str(store.root),'review',jid,'--json']) == 0
    data = json.loads(capsys.readouterr().out)
    omission, other = data['groups']
    assert omission['reason']=='omission' and other['reason']=='words'
    assert [row['listen_for'] for row in omission['passages']]==[['all'],['the'],['there']]
    assert other['passages'][0]['listen_for']==['long']
    assert data['status']=='queued' and data['count']==4
    assert store.get(jid)==saved and filehash(report)==before and not calls

def test_interrupted_batch_resumes_completed_observations(case,monkeypatch):
    s,jid,profile,calls,run,_=case;monkeypatch.setattr(cache,'BATCH_SIZE',1)
    count=0
    def fail_second(*args,**kwargs):
        nonlocal count
        count+=1
        if count==2:raise subprocess.CalledProcessError(1,args[0])
        return run(*args,**kwargs)
    monkeypatch.setattr(cache.subprocess,'run',fail_second)
    with pytest.raises(Error,match='retained'):qa(case)
    progress=loadjson(s.path(s.get(jid))/'qa-progress.json');assert progress['completed_unique_takes']==1
    assert progress['phase']=='interrupted_or_failed'
    import shlex
    recovery=shlex.split(progress['resume'])
    assert recovery[-4:]==['--home',str(s.root),'resume',jid]
    monkeypatch.setattr(cache.subprocess,'run',run);before=len(calls);qa(case)
    assert len(calls)-before==len(s.get(jid)['plan']['utterances'])-1

def test_word_site_progress_survives_interruption_and_resumes_exact_saved_takes(case,monkeypatch,capsys):
    from audiobook import operator_cli
    from audiobook.cli import main

    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    first,second = job['plan']['utterances'][0],job['plan']['utterances'][-1]
    first['text'] = 'Careful crews guide heavy wagons over narrow roads today.'
    second['text'] = 'Steady workers carry blue flags across the field today.'
    store.save(job)
    clips()
    secondary = {'model_files':{'model.bin':'independent verifier'}}
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        secondary if Path(model).name=='control-second' else primary)
    monkeypatch.setattr(cache,'BATCH_SIZE',1)
    for unit,word,replacement in ((first,'heavy','empty'),(second,'blue','green')):
        take = clip_key(unit,job)
        raw = {'text':unit['text'].replace(word,replacement),'segments':[],
               'seconds':2.9,'timing_kind':'unavailable'}
        cache.write_observation(store,take,valid_clip(store,take),primary,raw)

    path = store.path(job)/'qa-progress.json'
    asked = []
    interrupted = True
    recognize = cache.recognize

    def observe(python,model,batch):
        if Path(model).name!='control-second':
            return recognize(python,model,batch)
        stage = loadjson(path)['supplemental']
        assert stage['stage']=='word_sites' and stage['total_unique_takes']==2
        assert stage['reused_observations']==(0 if interrupted else 1)
        [request] = batch
        identity = request['utterance']
        asked.append(identity)
        if interrupted and identity==second['id']:
            raise KeyboardInterrupt
        original = next(row['text'] for row in (first,second) if row['id']==identity)
        return [{'text':original,'segments':[],'seconds':2.9,'timing_kind':'unavailable'}]

    monkeypatch.setattr(cache,'recognize',observe)
    with pytest.raises(KeyboardInterrupt):
        qa(case,require_review=True,second_model=Path('/control-second'))
    saved = loadjson(path)
    assert saved['phase']=='interrupted_or_failed'
    assert saved['completed_utterances']==len(job['plan']['utterances'])
    assert saved['supplemental']['completed_unique_takes']==1
    assert operator_cli.snapshot(store.root,job)['speech_checks']['supplemental']==saved['supplemental']
    assert main(['--home',str(store.root),'status',jid])==0
    assert 'Speech QA word-site checks · 1 of 2 takes saved' in capsys.readouterr().out
    assert 'speech_checks' not in operator_cli.snapshot(store.root,{**job,'revision':job['revision']+1})

    interrupted = False
    result = qa(case,require_review=True,second_model=Path('/control-second'))
    assert asked==[first['id'],second['id'],second['id']]
    # Checkpoint completion alone cannot settle two conflicting untimed readings.
    assert result['flagged_passages']==2
    disputed = [r for r in loadjson(Path(result['report']))['rows'] if r['flags']]
    assert [r['untimed_word_conflict']['observation']['text'] for r in disputed] == [first['text'],second['text']]
    terminal = loadjson(path)
    assert terminal['phase']=='checks_complete' and 'supplemental' not in terminal


def test_changed_observer_and_retake_invalidate_cache(case):
    s,jid,profile,calls,_,clips=case;qa(case);profile['worker']='new observer';before=len(calls);qa(case);assert len(calls)>before
    old=s.get(jid);repair(s,jid,retake=old['plan']['utterances'][0]['id']);clips();before=len(calls);qa(case)
    requested=[r for c in calls[before:] for r in c['clips']]
    assert len(requested)==1

def test_corrupt_observation_is_recomputed(case):
    s,jid,_,calls,_,_=case;qa(case);p=next((s.root/'clips').glob('*/asr-*.json'));p.write_text('{}');before=len(calls);qa(case)
    assert sum(len(c['clips']) for c in calls[before:])==1

def test_symlink_observation_is_never_followed_or_overwritten(case,tmp_path):
    s,jid,_,calls,_,_=case;qa(case);p=next((s.root/'clips').glob('*/asr-*.json'));p.unlink();sentinel=tmp_path/'sentinel';sentinel.write_text('untouched');p.symlink_to(sentinel)
    with pytest.raises(Error,match='symlink'):qa(case)
    assert sentinel.read_text()=='untouched' and p.is_symlink()

def test_parenthetical_count_cannot_hide_below_wer_threshold():
    assert missing_parenthetical_counts('The student body (57) and faculty (four).','The student body 57 and faculty.')==['four']
    assert missing_parenthetical_counts('Body (57) and faculty (four).','Body fifty-seven and faculty 4.')==[]
    assert missing_parenthetical_counts('Code (007) stays literal.','Code stays literal.')==[]
    assert missing_parenthetical_counts('(four) plus (four)','4')==['four']

def test_same_conditioning_key_with_different_pcm_requires_new_qa(case):
    import hashlib
    s,jid,_,_,_,_=case;qa(case,require_review=True);j=s.get(jid);u=j['plan']['utterances'][0];k=clip_key(u,j)
    p=s.root/'clips'/k/'audio.pcm';data=bytearray(p.read_bytes());data[2]^=1;atomic(p,bytes(data))
    receipt=loadjson(p.parent/'receipt.json');receipt['sha256']=hashlib.sha256(data).hexdigest();writejson(p.parent/'receipt.json',receipt)
    assert valid_clip(s,k)
    with pytest.raises(Error,match='physical takes changed'):accept(s,jid,u['id'],'Old QA is bound to different actual bytes.')
    repair(s,jid);held=render(s,jid)
    assert held['status']=='needs_review' and held['error']['code']=='speech_qa_pending'

def test_one_review_covers_identical_pcm_occurrences(case,monkeypatch):
    s,jid,_,_,run,_=case;j=s.get(jid);first=j['plan']['utterances'][0];second=j['plan']['utterances'][-1]
    j['plan']['utterances']=[first,{**first,'id':second['id']}];j['plan']['plan_sha256']=key(j['plan']);s.save(j)
    def uncertain(*args,**kwargs):
        result=run(*args,**kwargs);observed=json.loads(result.stdout)
        for r in observed['rows']:
            r['text']='wrong control observation';r['segments'][0]['text']=r['text']
        return SimpleNamespace(stdout=json.dumps(observed).encode())
    monkeypatch.setattr(cache.subprocess,'run',uncertain);qa(case,require_review=True)
    assert len(s.get(jid)['audio_review'])==2
    accept(s,jid,first['id'],'Synthetic review control, not a real voice-quality pass.')
    j=s.get(jid);assert not j['audio_review'] and len(j['audio_acceptances'])==1
    assert j['audio_acceptances'][0]['pcm_sha256']==valid_clip(s,clip_key(first,j))['sha256']

def test_impossible_asr_tail_is_preserved_but_not_counted_as_spoken(case,monkeypatch):
    s,jid,_,_,run,_=case
    def tail(*args,**kwargs):
        result=run(*args,**kwargs);observed=json.loads(result.stdout)
        for r in observed['rows']:
            r['segments'].append({'start':4,'end':8,'text':'not 999 impossible words','avg_logprob':-1})
            r['text']+=' not 999 impossible words'
        return SimpleNamespace(stdout=json.dumps(observed).encode())
    monkeypatch.setattr(cache.subprocess,'run',tail);qa(case,require_review=True)
    report=loadjson(s.path(s.get(jid))/'qa-r1.json')
    assert report['flagged_passages']==0 and report['raw_word_errors']>0
    assert all(r['ASR_segments_wholly_after_audio']==1 and r['observation_warnings'] for r in report['rows'])
    assert all('999' in r['text'] and '999' not in r['comparison_text'] for r in report['rows'])


def test_review_comparison_handles_notation_but_preserves_real_losses():
    from audiobook.pipeline import critical

    assert not critical('The raven said Nevermore again.', 'The raven said never more again.')
    assert 'negation' in critical('She will never wait again.', 'She will wait again.')
    assert not critical('The survey, nineteen sixty eight through nineteen seventy three, found them.',
                        'The survey, 1968-1973, found them.')
    assert 'quantity' in critical('The survey, nineteen sixty eight through nineteen seventy three, found them.',
                                  'The survey, 1968-1974, found them.')
    assert not critical('Read lines sixty through sixty three again.', 'Read lines 60-63 again.')
    assert not critical('Read sixty through sixty three again.', 'Read 60-63 again.')
    assert critical('Read sixty through sixty three again.', 'Read 60-64 again.')
    assert critical('Read sixty through sixty three again.', 'Read 6063 again.')
    assert not critical('At seven forty eight A M, they left.', 'At 7:48AM, they left.')
    assert 'quantity' in critical('At seven forty eight A M, they left.', 'At 7:49AM, they left.')
    assert 'math_or_unit' in critical('At seven forty eight A M, they left.', 'At 7:48PM, they left.')
    assert 'negation' in critical('I waited never more than a minute.', 'I waited more than a minute.')
    assert 'quantity' in critical('The survey, nineteen sixty eight through nineteen seventy three, found them.',
                                  'The survey, 19681973, found them.')


@pytest.mark.parametrize('change',['clip_key','pcm_sha256','audio_samples','ambiguous'])
def test_report_recovery_rejects_unbound_or_conflicting_readbacks(case,change):
    s,jid,*_=case
    qa(case,require_review=True)
    path=s.path(s.get(jid))/'qa-r1.json'
    report=loadjson(path)
    row=report['rows'][0]
    if change=='ambiguous':
        report['rows'].append({**row,'text':'Different words','segments':[],'timing_kind':'unavailable'})
    elif change=='audio_samples':
        row[change]+=1
    else:
        row[change]='0'*64
    writejson(path,report)
    for observation in (s.root/'clips').glob('*/asr-*.json'):
        observation.unlink()
    with pytest.raises(Error) as failure:
        qa(case,recheck=True)
    assert failure.value.code=='qa_observations_missing'


def test_recheck_recovers_exact_raw_report_observations(case):
    s,jid,_,calls,_,_=case
    qa(case,require_review=True)
    report=loadjson(s.path(s.get(jid))/'qa-r1.json')
    for observation in (s.root/'clips').glob('*/asr-*.json'):
        observation.unlink()
    result=qa(case,recheck=True)
    assert len(calls)==1
    assert result['observation_checkpoints']['observations_recovered_from_report']==len(report['rows'])
    assert result['observation_checkpoints']['recognized_unique_takes']==0
    assert result['flagged_passages']==0


def test_repair_and_review_commands_include_the_saved_job(case,capsys):
    from audiobook.cli import main

    s,jid,*_=case
    job=s.get(jid)
    job['plan']['policy']['context_implementation']='obsolete contextual reader'
    s.save(job)
    flags=['--home',str(s.root)]
    assert main([*flags,'repair',jid,'--references','companion'])==2
    failure=capsys.readouterr().err
    assert f'repair {jid} --upgrade-rules' in failure
    assert f'resume {jid}' in failure
    assert main([*flags,'repair',jid,'--upgrade-rules'])==0
    assert f'resume {jid}' in capsys.readouterr().out.splitlines()[-1]
    passage=s.get(jid)['plan']['utterances'][0]['id']
    assert main([*flags,'review',jid,'--instructions',passage])==0
    instructions=capsys.readouterr().out
    assert f'review {jid} --play {passage}' in instructions
    assert f'excerpt {jid} --start {passage}' in instructions
    assert f'review {jid} --report' in instructions


def test_recheck_rescores_original_observations_without_a_checker(case, monkeypatch):
    from audiobook import qa as checker
    from audiobook.pipeline import critical

    expected = 'Inspect lines twelve to sixteen and keep the appendix.'
    observed = 'Inspect lines 12-16 and keep the appendix.'
    assert not critical(expected, observed)
    assert 'quantity' in critical(expected, observed.replace('16', '17'))
    assert 'negation' in critical(expected, 'Do not inspect lines 12-16 and keep the appendix.')
    assert critical('She woke at seven forty three and left.', 'She woke at colon four three and left.')
    assert not critical('She woke at seven forty three and left.', 'She woke at 7:43 and left.')

    s, jid, _, calls, _, clips = case
    j = s.get(jid)
    j['plan']['utterances'][0]['text'] = expected
    s.save(j)
    clips()
    first = j['plan']['utterances'][0]
    clip = clip_key(first, j)
    receipt = valid_clip(s, clip)
    identity = cache.observer_identity(None, None, None)
    cache.write_observation(s, clip, receipt, identity, {'text': observed, 'segments': [], 'seconds': 0.1,
                                                        'timing_kind': 'unavailable'})
    with monkeypatch.context() as before:
        before.setattr(checker, 'notation_observation', lambda expected, observed, **options: observed)
        assert qa(case, require_review=True)['flagged_passages'] == 1
    def unavailable(*args, **kwargs):
        raise AssertionError('Recheck loaded a verifier or ran recognition')
    monkeypatch.setattr(cache, 'observer_identity', unavailable)
    monkeypatch.setattr(cache, 'recognize', unavailable)
    after = checker.check(s, jid, None, None, recheck=True)
    assert after['flagged_passages'] == 0
    assert after['observation_checkpoints']['recognized_unique_takes'] == 0
    assert len(calls) == 1 and valid_clip(s, clip) == receipt


@pytest.mark.parametrize(('challenger', 'challenger_end', 'retaken', 'clears'), [
    ('Careful crews guide heavy wagons over winding roads today.', 2.8, False, True),
    ('Careful crews guide heavy wagons over narrow roads today.', 2.8, False, True),
    ('Careful crews guide empty wagons over narrow roads today.', 2.8, False, False),
    ('Careful crews do not guide heavy wagons over narrow roads today.', 2.8, False, False),
    ('Careful crews guide heavy wagons over narrow roads.', 2.8, False, False),
    ('Careful crews guide heavy wagons over winding roads today.', 30, False, False),
    ('Careful crews guide heavy wagons over narrow roads today.', 2.8, True, False),
])
def test_independent_word_site_checks_preserve_both_transcripts_and_recheck(
        case, monkeypatch, challenger, challenger_end, retaken, clears):
    store, jid, primary, calls, _, clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    unit['text'] = 'Careful crews guide heavy wagons over narrow roads today.'
    if retaken:
        from audiobook.jobs import take_selection

        job['automatic_retakes'] = [{'identity':take_selection(unit), 'seed':unit.get('seed',42),
                                    'reasons':['opening_loss']}]
    store.save(job)
    clips()
    primary_text = 'Careful crews guide empty wagons over narrow roads today.'
    secondary = {'model_files': {'model.bin': 'distinct unprompted control'}}
    take = clip_key(unit, job)
    receipt = valid_clip(store, take)
    for identity, text, end in ((primary, primary_text, 2.8), (secondary, challenger, challenger_end)):
        cache.write_observation(store,take,receipt,identity,
            {'text':text, 'segments':[{'start':0,'end':end,'text':text,'avg_logprob':-.1}], 'seconds':.1})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        secondary if Path(model).name=='control-second' else primary)
    outcome = qa(case,require_review=True,second_model=Path('/control-second'))
    assert outcome['flagged_passages']==int(not clears)
    report = loadjson(Path(outcome['report']))
    original = report['rows'][0]
    assert original['text']==original['comparison_text']==primary_text
    assert original['raw_word_errors']==original['word_errors']==1
    if clears:
        evidence = original['word_site_resolution']
        assert evidence['primary_source_ranges']==[[3,4]]
        assert evidence['secondary_source_ranges']==([[6,7]] if 'winding' in challenger else [])
        assert evidence['observation']['text']==challenger and evidence['observer_sha256']==key(secondary)
    assert not store.get(jid).get('audio_acceptances')
    assert len(calls)==1

    def unavailable(*args, **kwargs):
        pytest.fail('Comparison-only recheck loaded a verifier')
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    monkeypatch.setattr(cache,'recognize',unavailable)
    again = check(store,jid,None,None,recheck=True,all_differences=True)
    assert again['flagged_passages']==outcome['flagged_passages']
    assert loadjson(Path(again['report']))['rows'][0].get('word_site_resolution')==original.get('word_site_resolution')


@pytest.mark.parametrize(('case_kind','secondary_change','end','verdict'), [
    ('complete',None,2.8,'clear'),
    ('short_left_anchor',None,2.8,'clear'),
    ('elsewhere',('before dawn','before lunch'),2.8,'word_review'),
    ('shared_gap',('past several tall cedars ',''),2.8,'gap_review'),
    ('unproven_anchor',('the old square','the narrow square'),2.8,'gap_review'),
    ('invalid_timing',None,8,'gap_review'),
    ('duplicate_anchor',None,2.8,'gap_review'),
])
def test_internal_gap_check_reuses_the_exact_recording(case, monkeypatch, case_kind,
                                                      secondary_change, end, verdict):
    from audiobook.qa import GAP_REVIEW, RESIDUAL_WORD_REVIEW
    from audiobook.speech_review import snapshot

    store, jid, primary, calls, _, clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    phrase = 'across the old square past several tall cedars and left them by'
    unit['text'] = ('Careful crews guided carts '+phrase+' the gates before dawn that morning.')
    if case_kind=='duplicate_anchor':
        unit['text'] += ' Later they went '+phrase+' the road.'
    if case_kind=='short_left_anchor':
        unit['text'] = 'Winter Mist [Epic] shields the entire party from harm.'
    store.save(job)
    clips()
    initial = unit['text'].replace('[Epic] ' if case_kind=='short_left_anchor' else 'past several tall cedars ','',1)
    readback = unit['text'].replace(*secondary_change,1) if secondary_change else unit['text']
    secondary = {'model_files':{'model.bin':'independent gap checker'}}
    take = clip_key(unit,job)
    receipt = valid_clip(store,take)
    for identity, words, seconds in ((primary,initial,2.8),(secondary,readback,end)):
        cache.write_observation(store,take,receipt,identity,{'text':words,
            'segments':[{'start':0,'end':seconds,'text':words,'avg_logprob':-.1}], 'seconds':.1})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        secondary if Path(model).name=='control-second' else primary)
    result = qa(case,require_review=True,second_model=Path('/control-second'))
    report = loadjson(Path(result['report']))
    row = report['rows'][0]
    assert row['text']==initial and row['pcm_sha256']==receipt['sha256']
    if verdict=='gap_review':
        assert row['flags']==[GAP_REVIEW]
        assert 'internal_gap_resolution' not in row
    else:
        evidence = row['internal_gap_resolution']
        assert evidence['original_comparison_text']==initial
        assert evidence['recovered_source_ranges']==([[2,3]] if case_kind=='short_left_anchor' else [[8,12]])
        assert evidence['observation']['text']==readback and evidence['observer_sha256']==key(secondary)
        assert row['comparison_text']==readback and row['word_errors']==(verdict=='word_review')
        if verdict=='clear':
            assert not row['flags']
        else:
            assert row['flags']==[RESIDUAL_WORD_REVIEW]
            assert row['residual_word_edits'][0]['expected']==['dawn']
            review = snapshot(store,store.get(jid))
            passage = next(p for group in review['groups'] for p in group['passages'] if p['utterance']==unit['id'])
            assert passage['listen_for']==['dawn'] and passage['second_transcript']==readback
    assert report['word_errors']==sum(r['word_errors'] for r in report['rows'])
    assert len(calls)==1

    def unavailable(*args, **kwargs):
        pytest.fail('Comparison-only recheck loaded a verifier')
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    monkeypatch.setattr(cache,'recognize',unavailable)
    again = check(store,jid,None,None,recheck=True,all_differences=True)
    latest = loadjson(Path(again['report']))['rows'][0]
    assert latest['flags']==row['flags']
    assert latest.get('internal_gap_resolution')==row.get('internal_gap_resolution')



@pytest.mark.parametrize(('secondary_text','primary_timing','secondary_timing','clears'), [
    ('A ring of Duskmantle shimmered at dawn.', False, True, True),
    ('A ring of Duskmantle shimmered at dawn.', True, False, True),
    ('A ring of dusk mantle shimmered at dawn.', True, True, False),
    ('A ring of Duskmantle shimmered at dawn.', False, False, False),
    ('A ring of Duskmantle shimmered at noon.', False, True, False),
])
def test_body_compound_qa_rechecks_exact_timed_reading(
        case,monkeypatch,secondary_text,primary_timing,secondary_timing,clears):
    from audiobook import chapter_spelling

    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    unit['text'] = 'A ring of Duskmantle shimmered at dawn.'
    (block,) = unit['sources']
    spellings = ({'duskmantle':{'source-title'}}, {block:unit['text']},
                 {('dusk','mantle'):{('some','during',False)}})
    monkeypatch.setattr(chapter_spelling,'body_spellings',lambda *_:spellings)
    store.save(job)
    clips()
    take = clip_key(unit,job)
    receipt = valid_clip(store,take)
    secondary = {'model_files':{'model.bin':'independent compound observer'}}
    first = unit['text'].replace('Duskmantle','dusk mantle')

    def observation(text, has_timing):
        if not has_timing:
            return {'text':text,'segments':[],'seconds':.1,'timing_kind':'unavailable'}
        return {'text':text,'segments':[{'start':0,'end':2.8,'text':text,'avg_logprob':-.1}],'seconds':.1}

    last = observation(secondary_text,secondary_timing)
    cache.write_observation(store,take,receipt,primary,observation(first,primary_timing))
    cache.write_observation(store,take,receipt,secondary,last)
    monkeypatch.setattr(cache,'observer_identity',lambda _,model,worker:
                        secondary if model==Path('/compound-second') else primary)
    result = qa(case,require_review=True,second_model=Path('/compound-second'))
    assert result['flagged_passages']==int(not clears)
    report = loadjson(Path(result['report']))
    row = report['rows'][0]
    assert row['text']==first
    assert report['body_spelling_observer']==secondary
    assert row['word_errors']==(0 if clears else 2)
    if clears:
        proof = row['body_spelling_resolution']
        assert proof['source_block']==block and proof['source_neighbors']==['of','shimmered']
        assert proof['primary_has_timing']==primary_timing
        assert proof['independent_readback']['has_timing']==secondary_timing
        assert proof['independent_readback']['observation']==last
        assert proof['independent_readback']['observer_sha256']==key(secondary)
        assert row['comparison_text']==unit['text']
    else:
        assert 'body_spelling_resolution' not in row

    def unavailable(*args, **kwargs):
        pytest.fail('Comparison-only reread loaded a verifier')
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    monkeypatch.setattr(cache,'recognize',unavailable)
    rechecked = check(store,jid,None,None,recheck=True,all_differences=True)
    assert rechecked['flagged_passages']==result['flagged_passages']
    reread = loadjson(Path(rechecked['report']))['rows'][0]
    assert reread.get('body_spelling_resolution')==row.get('body_spelling_resolution')


@pytest.mark.parametrize(('pause','different_word','competing_source','misaligned'), [
    (False,False,False,False),
    (True,False,False,False),
    (False,True,False,False),
    (False,False,True,False),
    (False,False,False,True),
])
def test_word_timed_chapter_compound_checks_the_recorded_seam(
        case,monkeypatch,pause,different_word,competing_source,misaligned):
    from audiobook import chapter_spelling, checks_setup

    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    unit['text'] = 'A ring of Duskmantle shimmered at dawn.'
    (block,) = unit['sources']
    neighbor = 'of' if competing_source else 'some'
    spellings = ({'duskmantle':{'source-title'}},{block:unit['text']},
                 {('dusk','mantle'):{(neighbor,'during',False)}})
    monkeypatch.setattr(chapter_spelling,'body_spellings',lambda *_:spellings)
    store.save(job)
    clips()
    take = clip_key(unit,job)
    clip = store.root/'clips'/take
    if pause:
        audio = np.frombuffer((clip/'audio.pcm').read_bytes(),dtype='<i2').copy()
        audio[round(1.02*RATE):round(1.22*RATE)] = 0
        data = audio.tobytes()
        _,receipt = validate_pcm(data)
        atomic(clip/'audio.pcm',data)
        writejson(clip/'receipt.json',{**receipt,'key':take})
    receipt = valid_clip(store,take)
    coarse = {'model_files':{'model.bin':'coarse compound observer'}}
    timed = {'model_files':{'model.bin':'timed compound observer'}}
    model = store.root/'timing'
    model.mkdir()
    (model/'model.bin').touch()
    monkeypatch.setattr(checks_setup,'configured',lambda store:{'word_timing_model':str(model)})
    monkeypatch.setattr(cache,'observer_identity',lambda _,path,worker:
                        {Path('/coarse'):coarse,model:timed}.get(path,primary))

    split = unit['text'].replace('Duskmantle','dusk mantle')
    ordinary = split.replace('dawn','noon') if different_word else split
    words = [dict(text=word,start=i*.3,end=(i+1)*.3,avg_logprob=-.1)
             for i,word in enumerate(split.split())]
    if misaligned:
        words[3]['end'] = words[3]['start']
    cache.write_observation(store,take,receipt,primary,
                            {'text':split,'segments':[],'timing_kind':'unavailable','seconds':.1})
    cache.write_observation(store,take,receipt,coarse,
                            {'text':ordinary,'segments':[dict(text=ordinary,start=0,end=2.4,avg_logprob=-.1)],
                             'seconds':.1})
    cache.write_observation(store,take,receipt,timed,{'text':split,'segments':words,'seconds':.1})
    result = qa(case,require_review=True,second_model=Path('/coarse'))
    report = loadjson(Path(result['report']))
    row = report['rows'][0]
    clears = not any((pause,different_word,competing_source,misaligned))
    assert bool(row['flags'])!=clears
    if clears:
        evidence = row['word_timing_resolution']
        assert evidence['pcm_sha256']==receipt['sha256']
        assert evidence['chapter_compound']['source']['source_block']==block
        assert evidence['chapter_compound']['seams']==[
            {'sample_range':[round(1.05*RATE),round(1.35*RATE)],'longest_quiet_samples':0}]
    else:
        assert 'word_timing_resolution' not in row
    monkeypatch.setattr(cache,'recognize',lambda *_args,**_kwargs:pytest.fail('Expected a cache-only recheck'))
    replay = qa(case,recheck=True)
    assert loadjson(Path(replay['report']))['rows']==report['rows']


@pytest.mark.parametrize(('independent_text','same_recording','clears'), [
    ('Chapter four. Blue Harbor. The boats waited.',True,True),
    ('Chapter four. Blueharbor. The boats waited.',True,False),
    ('Chapter four. Blue Harbor. The boats sank.',True,False),
    ('Chapter four. Blue Harbor. The boats waited.',False,False),
])
def test_joined_chapter_title_qa_requires_a_complete_same_pcm_reading(
        case,monkeypatch,independent_text,same_recording,clears):
    from audiobook import chapter_spelling
    from audiobook.speech_compare import comparison_tokens

    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    unit['text'] = 'Chapter four. Blue Harbor. The boats waited.'
    unit['protected_counts'] = []
    job['plan']['utterances'] = [unit]
    title = unit['sources'][0]
    printed = tuple(comparison_tokens('Chapter four. Blue Harbor'))
    spellings = {title:(title,{printed},{('blue','harbor'):[('Blue Harbor',(3,14))]})}
    monkeypatch.setattr(chapter_spelling,'joined_title_spellings',lambda *_:spellings)
    store.save(job)
    clips()
    take = clip_key(unit,job)
    receipt = valid_clip(store,take)
    secondary = {'model_files':{'model.bin':'independent title observer'}}
    joined = unit['text'].replace('Blue Harbor','Blueharbor')

    def observation(text):
        return {'text':text,'segments':[{'start':0,'end':2.8,'text':text,'avg_logprob':-.1}],'seconds':.1}

    cache.write_observation(store,take,receipt,primary,observation(joined))
    stamp = receipt if same_recording else {**receipt,'sha256':'d'*64}
    cache.write_observation(store,take,stamp,secondary,observation(independent_text))
    monkeypatch.setattr(cache,'observer_identity',lambda _,model,worker:
                        secondary if model==Path('/title-second') else primary)

    def recognize(_,model,inputs):
        assert not same_recording and model==Path('/title-second')
        return [observation(joined) for _ in inputs]

    monkeypatch.setattr(cache,'recognize',recognize)
    result = qa(case,require_review=True,second_model=Path('/title-second'))
    row = loadjson(Path(result['report']))['rows'][0]
    assert row['text']==joined
    assert result['flagged_passages']==int(not clears)
    if clears:
        proof = row['joined_title_spelling_resolution']
        assert proof['printed']=='Blue Harbor' and proof['source_block']==title
        assert proof['independent_readback']['observation']['text']==independent_text
        assert proof['independent_readback']['observer_sha256']==key(secondary)
        assert row['comparison_text']==unit['text']
    else:
        assert 'joined_title_spelling_resolution' not in row


@pytest.mark.parametrize(('readback','same_pcm','timed','stale_source','clears'), [
    ('Bright Amber Thorn!',True,True,False,True),
    ('Bright Amberthorn!',True,True,False,False),
    ('Bright Amber Throne!',True,True,False,False),
    ('Bright Amber Thorn now!',True,True,False,False),
    ('Bright Amber Thorn!',False,True,False,False),
    ('Bright Amber Thorn!',True,False,False,False),
    ('Bright Amber Thorn!',True,True,True,False),
])
def test_joined_marked_utterance_qa_keeps_exact_pcm_source_and_second_reading_gates(
        case,monkeypatch,readback,same_pcm,timed,stale_source,clears):
    from audiobook.core import digest

    store,jid,primary,_,_,clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    unit['text'] = 'Bright Amber Thorn!'
    unit['protected_counts'] = []
    block_id = unit['sources'][0]
    part = {'block':block_id,'start':0,'end':len(unit['text'])}
    unit['cast'] = {'speaker':'character:actor','kind':'dialogue','reading_parts':[part],
                    'evidence':[{**part,'sha256':'0'*64 if stale_source else digest(unit['text'].encode())}]}
    block = next(b for b in job['document']['blocks'] if b['id']==block_id)
    block.update(source=unit['text'],role='body',locator={'inline_semantics':[
        {'kind':'font_style','style':'italic','source_start':0,'source_end':len(unit['text'])}]})
    job['plan']['utterances'] = [unit]
    job['cast_voices'] = {'character:actor':{'reference_sha256':'software control reference',
                                            'transcript':'Synthetic reference for software checks.'}}
    store.save(job)
    clips()
    take = clip_key(unit,job)
    receipt = valid_clip(store,take)
    secondary = {'model_files':{'model.bin':'independent marked-name observer'}}
    joined = 'Bright Amberthorn!'

    def observation(text,with_timing=False):
        if with_timing:
            return {'text':text,'segments':[{'start':0,'end':2.8,'text':text,'avg_logprob':-.1}],'seconds':.1}
        return {'text':text,'segments':[],'seconds':.1,'timing_kind':'unavailable'}

    cache.write_observation(store,take,receipt,primary,observation(joined))
    stamp = receipt if same_pcm else {**receipt,'sha256':'d'*64}
    cache.write_observation(store,take,stamp,secondary,observation(readback,timed))
    monkeypatch.setattr(cache,'observer_identity',lambda _,model,worker:
                        secondary if model==Path('/marked-second') else primary)
    monkeypatch.setattr(cache,'recognize',lambda *_args,**_kwargs:[observation(joined,timed)])
    result = qa(case,require_review=True,second_model=Path('/marked-second'))
    row = loadjson(Path(result['report']))['rows'][0]
    assert row['text']==joined
    assert result['flagged_passages']==int(not clears)
    if clears:
        proof = row['joined_marked_name_spelling_resolution']
        assert proof['marked_source_range']==[0,len(unit['text'])]
        assert proof['marked_source_sha256']==digest(unit['text'].encode())
        assert proof['independent_readback']['observation']['text']==readback
        assert row['comparison_text']==unit['text']
    else:
        assert 'joined_marked_name_spelling_resolution' not in row
    assert not store.get(jid).get('audio_acceptances')


def test_disputed_word_witnesses_require_local_anchors_and_keep_cast_names():
    from audiobook.qa_word_corroboration import local_word_evidence

    printed = 'every crew will carry blue flags across the valley today'.split()
    assert local_word_evidence(printed, 'every crew will carry flags across the valley today'.split(), printed)
    assert local_word_evidence(printed, 'every crew will carry very blue flags across the valley today'.split(), printed)
    assert not local_word_evidence(
        printed, 'every crew will carry yellow flags across the valley today'.split(), printed, (['yellow'],))
    repeated = 'the bright leaf fell and the bright leaf fell yesterday'.split()
    assert not local_word_evidence(
        repeated, 'the dark leaf fell and the bright leaf fell yesterday'.split(), repeated)
    assert not local_word_evidence(
        printed, 'every crew will carry red bags across the valley today'.split(), printed)


def test_planned_reading_and_recording_findings_are_independent(case):
    from audiobook.qa import flag
    from audiobook.speech_review import snapshot

    s, jid, _, _, _, _ = case
    qa(case, require_review=True)
    j = s.get(jid)
    first = j['plan']['utterances'][0]['id']
    second = j['plan']['utterances'][-1]['id']
    flag(s, jid, first, 'The source time should be said as a clock.', kind='planned_reading')
    flag(s, jid, second, 'The final word was clipped.')
    qa(case, recheck=True)
    data = snapshot(s, s.get(jid))
    assert [g['reason'] for g in data['groups']] == ['planned_reading', 'recording']
    assert '--retake' not in data['groups'][0]['passages'][0]['repair']
    assert data['groups'][1]['passages'][0]['transcript']
    with pytest.raises(Error, match='planned reading problem'):
        repair(s, jid, retake=first)
    repair(s, jid, retake=second)


def test_review_shows_cached_secondary_for_current_take(case, capsys):
    from audiobook.cli import main
    from audiobook.qa import flag

    s, jid, primary, calls, _, _ = case
    qa(case, require_review=True)
    job = s.get(jid)
    unit = job['plan']['utterances'][0]
    flag(s, jid, unit['id'], 'Check the final words.')
    clip = clip_key(unit, job)
    receipt = valid_clip(s, clip)
    secondary = {'model_files': {'model.bin': 'distinct verifier'}}
    observation = {'text': 'The second verifier heard this.', 'segments': [],
                   'seconds': 0.1, 'timing_kind': 'unavailable'}
    cache.write_observation(s, clip, {**receipt, 'sha256': '1'*64}, secondary,
                            {**observation, 'text': 'Text from another recording.'})
    cache.write_observation(s, clip, receipt, {'model_files': {}},
                            {**observation, 'text': 'Text from another verifier.'})
    checkpoint = s.path(job)/'pipeline.json'
    state = {'job': jid, 'plan_sha256': job['plan']['plan_sha256'],
             'observer_sha256': key(primary), 'second_observer_sha256': key(secondary)}
    writejson(checkpoint, state)

    def review():
        assert main(['--home', str(s.root), 'review', jid, '--json']) == 0
        data = json.loads(capsys.readouterr().out)
        assert data['count'] == 1
        return data['groups'][0]['passages'][0]

    assert review()['second_transcript'] is None
    cache.write_observation(s, clip, receipt, secondary, observation)
    row = review()
    assert row['second_transcript'] == observation['text'] and row['pcm_sha256'] == receipt['sha256']
    writejson(checkpoint, {**state, 'plan_sha256': '2'*64})
    assert review()['second_transcript'] is None
    assert len(calls) == 1 and not s.get(jid).get('audio_acceptances')


def test_local_review_exact_audio_and_decision_history(case):
    from hashlib import sha256
    from http.client import HTTPConnection
    from io import BytesIO
    from threading import Thread
    from urllib.parse import urlsplit
    import wave

    from audiobook.qa import flag
    from audiobook.speech_review_server import server

    s, jid, _, _, _, _ = case
    qa(case, require_review=True)
    job = s.get(jid)
    uid = job['plan']['utterances'][0]['id']
    flag(s, jid, uid, 'The ending needs checking.')
    httpd, url = server(s, jid)
    thread = Thread(target=httpd.serve_forever)
    thread.start()
    addr = urlsplit(url)

    def request(method, path, body=None, origin=None):
        headers = {'Content-Type': 'application/json'}
        if origin:
            headers['Origin'] = origin
        conn = HTTPConnection(addr.hostname, addr.port, timeout=5)
        try:
            conn.request(method, addr.path+path, body=json.dumps(body) if body else None, headers=headers)
            res = conn.getresponse()
            return res.status, res.read()
        finally:
            conn.close()

    try:
        assert request('GET', '')[0] == 200
        code, response = request('GET', 'data')
        assert code == 200
        data = json.loads(response)
        row = data['groups'][0]['passages'][0]
        assert row['source'] and row['intended'] and row['transcript']
        code, audio = request('GET', 'audio/'+row['clip_key']+'/'+row['pcm_sha256']+'.wav')
        assert code == 200
        with wave.open(BytesIO(audio)) as wav:
            assert wav.getframerate() == RATE
            assert sha256(wav.readframes(wav.getnframes())).hexdigest() == row['pcm_sha256']
        payload = {k:row[k] for k in ('utterance','clip_key','pcm_sha256')}
        payload.update(action='accept', reason='Checked all the words on this exact take.', revision=data['revision'])
        origin = 'http://'+addr.netloc
        assert request('POST', 'decision', payload, 'https://example.invalid')[0] == 409
        assert request('POST', 'decision', {**payload, 'pcm_sha256':'0'*64}, origin)[0] == 409
        code, result = request('POST', 'decision', payload, origin)
        assert code == 200 and json.loads(result)['count'] == 0
        code, result = request('POST', 'decision', {**payload, 'action':'recording', 'reason':'Heard a click.'}, origin)
        assert code == 200 and json.loads(result)['count'] == 1
        assert [row['decision'] for row in json.loads(result)['history']].count('Acceptance withdrawn') == 1
        code, result = request('GET', 'report.md')
        assert code == 200 and b'Heard a click.' in result and b'WAV' not in result.splitlines()[0]
    finally:
        httpd.shutdown()
        thread.join()
        httpd.server_close()


def test_same_audio_can_have_a_planned_reading_issue_at_only_one_source(case):
    from audiobook.qa import flag

    s, jid, _, _, _, _ = case
    job = s.get(jid)
    first, last = job['plan']['utterances'][0], job['plan']['utterances'][-1]
    repeated = {**first, 'id': last['id'], 'sources': last['sources']}
    job['plan']['utterances'] = [first, repeated]
    job['plan']['plan_sha256'] = key(job['plan'])
    s.save(job)
    qa(case, require_review=True)
    flag(s, jid, first['id'], 'Incorrect reading for the first source.', kind='planned_reading')
    flag(s, jid, repeated['id'], 'Confirm this instance of the recording.')
    accept(s, jid, repeated['id'], 'The reading is right for the second source.')
    job = s.get(jid)
    assert [row['utterance'] for row in job['audio_review']] == [first['id']]
    qa(case, recheck=True)
    job = s.get(jid)
    assert [row['utterance'] for row in job['audio_review']] == [first['id']]
    assert job['listening_findings'][0]['status'] == 'open'


def test_review_prioritizes_short_cutoffs_and_shows_missing_words():
    from audiobook.speech_compare import comparison_tokens, residual_edits
    from audiobook.speech_review import category

    intended = 'One bird went caw, rattled twice, then whistled.'
    observed = 'One bird went.'
    edits = residual_edits(comparison_tokens(intended), comparison_tokens(observed))
    assert category([], [], edits, intended, {}) == 'cutoff'
    assert edits[-1]['expected'] == ['caw','rattled','twice','then','whistled']


@pytest.mark.parametrize('readback',['matches','different_word','unavailable'])
def test_roman_rank_readback_preserves_a_different_spoken_word(case,monkeypatch,readback):
    store,jid,primary,_,_,add_clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    unit['text'] = 'She taught us a Level IV Epic skill.'
    job['plan']['utterances'] = [unit]
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    add_clips()
    clip = clip_key(unit,job)
    receipt = valid_clip(store,clip)
    secondary = {'model_files':{'model.bin':'separate weights'}}
    observations = [(primary,'She taught us a level 4 epic skill.')]
    if readback!='unavailable':
        text = 'She taught us a level four epic skill.' if readback=='matches' else 'She taught him a level four epic skill.'
        observations.append((secondary,text))
    for observer,text in observations:
        cache.write_observation(store,clip,receipt,observer,
                                {'text':text,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        secondary if model==Path('second') else primary)
    model = Path('second') if readback!='unavailable' else None
    assert qa(case,require_review=True,second_model=model)['flagged_passages']==int(readback!='matches')
    result = loadjson(store.path(job)/'qa-r1.json')['rows'][0]
    assert 'roman_rank_observation' in result and not result['comparison_quantities_observed']
    if readback!='unavailable':
        assert result['roman_rank_readback']['matches_reading']==(readback=='matches')
    if readback=='different_word':
        from audiobook.speech_review import snapshot

        [group] = snapshot(store,store.get(jid))['groups']
        assert group['passages'][0]['second_transcript']=='She taught him a level four epic skill.'


@pytest.mark.parametrize('printed,marked,first,second,clears',[
    ('Tower Shield I, huh?',True,'Tower Shield one, huh?','Tower Shield 1, huh?',True),
    ('Tower Shield I, huh?',True,'Tower Shield one, huh?','Tower Shield two, huh?',False),
    ('Tower Shield I, huh?',True,'Tower Shield one, huh?','Tower Spear one, huh?',False),
    ('Tower Shield I, huh?',False,'Tower Shield one, huh?','Tower Shield 1, huh?',False),
    ('And Then I, right?',True,'And then one, right?','And then one, right?',False),
])
def test_italic_title_number_requires_source_mark_and_independent_agreement(
        case,monkeypatch,printed,marked,first,second,clears):
    store,jid,primary,calls,_,add_clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    block, = (item for item in job['document']['blocks'] if item['id']==unit['sources'][0])
    prefix = 'They had chosen this one. '
    unit['text'] = block['source'] = prefix + printed
    if marked:
        block['locator']['inline_semantics'] = [
            {'kind':'font_style','style':'italic','source_start':len(prefix),
             'source_end':len(unit['text']),'source':printed}]
    job['plan']['utterances'] = [unit]
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    add_clips()
    clip = clip_key(unit,job)
    receipt = valid_clip(store,clip)
    secondary = {'model_files':{'model.bin':'independent title readback'}}
    for identity,text in ((primary,first),(secondary,second)):
        cache.write_observation(store,clip,receipt,identity,
                                {'text':prefix+text,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        secondary if model==Path('title-readback') else primary)
    result = qa(case,require_review=True,second_model=Path('title-readback'))
    assert result['flagged_passages']==int(not clears)
    saved = loadjson(store.path(job)/'qa-r1.json')['rows'][0]
    assert saved['text']==prefix+first
    if marked and printed.startswith('Tower'):
        assert saved['roman_rank_observation']['printed_title_ranks'][0]['printed']==printed
        assert saved['roman_rank_readback']['matches_reading']==clears
    else:
        assert 'roman_rank_observation' not in saved
    assert check(store,jid,None,None,recheck=True,all_differences=True)['flagged_passages']==int(not clears)
    assert calls==[]


@pytest.mark.parametrize('other', ['Don’t know, she said.', 'Don’t know, she guessed.'])
def test_brief_negation_requires_complete_independent_readback(case,monkeypatch,other):
    store,jid,primary,calls,_,add_clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    unit['text'] = '“Don’t know,” she said.'
    job['plan']['utterances'] = [unit]
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    add_clips()
    clip = clip_key(unit,job)
    receipt = valid_clip(store,clip)
    secondary = {'model_files':{'model.bin':'independent brief negation readback'}}
    for identity,text in ((primary,'Dunno, she said.'),(secondary,other)):
        cache.write_observation(store,clip,receipt,identity,
                                {'text':text,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        secondary if model==Path('negation-readback') else primary)
    check_needed = other != 'Don’t know, she said.'
    result = qa(case,require_review=True,second_model=Path('negation-readback'))
    assert result['flagged_passages']==int(check_needed)
    saved = loadjson(store.path(job)/'qa-r1.json')['rows'][0]
    assert saved['brief_negation_observation']['reductions'][0]['observed']=='Dunno'
    assert saved['brief_negation_readback']['text']==other
    assert saved['brief_negation_readback']['matches_reading'] is not check_needed
    assert check(store,jid,None,None,recheck=True,all_differences=True)['flagged_passages']==int(check_needed)
    assert calls==[]


def test_meaning_disagreements_require_two_exact_readbacks_and_preserve_listening_holds(case,monkeypatch):
    from audiobook import checks_setup
    from audiobook.qa import flag, QUANTITY_REVIEW

    store,jid,primary,_,_,add_clips = case
    job = store.get(jid)
    samples = [
        ('The crew packed twenty jars.', 'The crew packed forty jars.', 'The crew packed twenty jars.'),
        ('She brought five spare ropes.', 'She brought fifteen spare ropes.', 'She brought six spare ropes.'),
    ]
    original = job['plan']['utterances'][0]
    units = [{**original,'id':f'u{i:05d}','text':text} for i,(text,_,_) in enumerate(samples)]
    job['plan']['utterances'] = units
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    add_clips()
    other = {'model_files':{'model.bin':'other recognizer'}}
    third = {'model_files':{'model.bin':'third recognizer'}}
    models = {'other':other,'third':third}
    monkeypatch.setattr(checks_setup,'configured',lambda _: {'python':'/local-python','model':'third'})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        models.get(Path(model).name,primary))
    for unit,(expected,first,last) in zip(units,samples,strict=True):
        clip = clip_key(unit,job)
        receipt = valid_clip(store,clip)
        for identity,text in ((primary,first),(other,expected),(third,last)):
            cache.write_observation(store,clip,receipt,identity,
                                    {'text':text,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    assert qa(case,require_review=True,second_model=Path('other'))['flagged_passages']==1
    report = loadjson(store.path(job)/'qa-r1.json')
    accepted, disputed = report['rows']
    assert accepted['text']==samples[0][1] and accepted['flags']==[]
    resolution = accepted['meaning_readback_resolution']
    assert resolution['original_flags']==[QUANTITY_REVIEW]
    assert {row['observer_sha256'] for row in resolution['readbacks']}=={key(other),key(third)}
    assert disputed['flags']==[QUANTITY_REVIEW] and 'meaning_readback_resolution' not in disputed
    assert not store.get(jid).get('audio_acceptances')

    def unavailable(*args,**kwargs):
        pytest.fail('Recheck unexpectedly ran a recognizer')
    monkeypatch.setattr(cache,'recognize',unavailable)
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    assert qa(case,recheck=True)['flagged_passages']==1
    flag(store,jid,units[0]['id'],'The listener heard forty jars.')
    assert qa(case,recheck=True)['flagged_passages']==2
    [held,_] = loadjson(store.path(job)/'qa-r1.json')['rows']
    assert 'meaning_readback_resolution' not in held and held['listening_findings']


def test_speech_review_groups_reported_suffixes_and_preserves_priority_and_pcm(case):
    from audiobook.speech_review import markdown, snapshot

    s, jid, primary, _, _, add_clips = case
    job = s.get(jid)
    template = job['plan']['utterances'][0]
    pairs = [
        ('He turned toward the door.', 'He turned toward the door, she replied.'),
        ('Come in.', 'Come in, he called.'),
        ('I walked home.', 'I walked slowly home.'),
        ('One bird went caw, rattled twice, then whistled.', 'One bird went.'),
        ('Let it go.', 'Let it go, never.'),
    ]
    units = [{**template, 'id': f'u{i:05d}', 'text': planned} for i,(planned,_) in enumerate(pairs,1)]
    job['plan']['utterances'] = units
    job['plan']['plan_sha256'] = key(job['plan'])
    s.save(job)
    add_clips()
    for unit, (_, observed) in zip(units,pairs,strict=True):
        clip = clip_key(unit,job)
        cache.write_observation(s,clip,valid_clip(s,clip),primary,
                                {'text':observed,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    assert qa(case,require_review=True)['flagged_passages']==len(pairs)
    job = s.get(jid)
    result = snapshot(s,job)
    assert [group['reason'] for group in result['groups']]==['cutoff','meaning','extra_audio','words']
    additions = result['groups'][2]['passages']
    assert [row['listen_for'] for row in additions]==[['she replied'],['he called']]
    assert {row['pattern'] for row in additions}=={'Words after the planned ending'}
    assert [row['transcript'] for row in additions]==[record[1] for record in pairs[:2]]
    assert 'Listen for: she replied' in markdown(result)
    assert len(job['audio_review'])==len(pairs) and not job.get('audio_acceptances')

    path = s.path(job)/f'qa-r{job["revision"]}.json'
    report = loadjson(path)
    report['rows'][0]['pcm_sha256'] = '0'*64
    writejson(path,report)
    stale = snapshot(s,job)
    assert [[row['utterance'] for row in group['passages']] for group in stale['groups']
            if group['reason']=='extra_audio']==[[units[1]['id']]]


@pytest.mark.parametrize('edge', ['opening','ending'])
@pytest.mark.parametrize('other_result', ['matches','disagrees','unavailable'])
def test_review_rechecks_the_exact_replacement_boundary_with_two_observers(case,monkeypatch,edge,other_result):
    from audiobook.jobs import take_selection
    from audiobook.qa import RETAKEN_ENDING_REVIEW, RETAKEN_OPENING_REVIEW
    from audiobook.speech_review import snapshot

    store,jid,primary,_,_,add_clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    original = 'This morning we came from the sandy shore.'
    unit.update(text=original,seed=43)
    job['plan']['plan_sha256'] = key(job['plan'])
    history = {'reasons':['opening_loss']} if edge=='opening' else {
        'word_disagreement':{'terminal_endings':{'primary':['rose'],'secondary':['roads']}}}
    job['automatic_retakes'] = [{'identity':take_selection(unit),'seed':43,**history}]
    store.save(job)
    add_clips()
    secondary = {'model_files':{'model.bin':'separate weights'}}
    observed = original if other_result=='matches' else (
        'We came from the sandy shore.' if edge=='opening' else original+' Please.')
    if other_result!='unavailable':
        clip = clip_key(unit,job)
        cache.write_observation(store,clip,valid_clip(store,clip),secondary,
                                {'text':observed,'timing_kind':'unavailable','segments':[],'seconds':0})
    monkeypatch.setattr(cache,'observer_identity',lambda python,model,worker:
                        secondary if model==Path('second') else primary)
    model = Path('second') if other_result!='unavailable' else None
    assert qa(case,require_review=True,second_model=model)['flagged_passages']==int(other_result!='matches')
    report = loadjson(store.path(job)/'qa-r1.json')
    row = report['rows'][0]
    hold = RETAKEN_OPENING_REVIEW if edge=='opening' else RETAKEN_ENDING_REVIEW
    assert row['flags']==([] if other_result=='matches' else [hold])
    assert row[f'replacement_{edge}_confirmation']==(None if other_result=='unavailable' else {
        'observer_sha256':key(secondary),'text':observed,'matches_reading':other_result=='matches','timing_valid':True})
    if other_result=='disagrees':
        assert snapshot(store,store.get(jid))['groups'][0]['passages'][0]['second_transcript']==observed
    assert not store.get(jid).get('audio_acceptances')

    diagnostic = qa(case)
    assert Path(diagnostic['report']).name=='qa-diagnostic-r1.json'
    assert loadjson(store.path(job)/'qa-r1.json')==report
    if other_result!='unavailable':
        assert report['replacement_observer']==secondary
        # A pre-upgrade report can contain only the kind-specific field.
        if edge=='ending':
            legacy = dict(report)
            legacy['replacement_ending_observer'] = legacy.pop('replacement_observer')
            writejson(store.path(job)/'qa-r1.json',legacy)

    def unavailable(*args,**kwargs):
        pytest.fail('Rechecking a retake must reuse the exact saved observations')
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    monkeypatch.setattr(cache,'recognize',unavailable)
    assert qa(case,recheck=True)['flagged_passages']==int(other_result!='matches')
    assert loadjson(store.path(job)/'qa-r1.json')['rows']==report['rows']



@pytest.mark.parametrize('condition', ['matches','different_word','outside_audio','same_model','listening_finding'])
@pytest.mark.parametrize('coarse_timing', ['outside_audio','bounded'])
def test_word_timing_fallback_requires_two_exact_recording_reads(case,monkeypatch,condition,coarse_timing):
    from audiobook import checks_setup

    store,jid,primary,_,_,add_clips = case
    job = store.get(jid)
    unit = job['plan']['utterances'][0]
    unit['text'] = 'Go now.'
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    add_clips()
    current = valid_clip(store,clip_key(unit,job))
    second = Path('/ordinary-second')
    extra = store.root/'timing-model'
    extra.mkdir()
    (extra/'model.bin').touch()
    coarse = {'model_files':{'model.bin':'second weights'}}
    first_timed = {**coarse,'word_timing_worker':True}
    other = {'model_files':{'model.bin':'second weights' if condition=='same_model' else 'third weights'},
             'word_timing_worker':True}
    def identity(_, model, worker):
        if model==extra:
            return other
        if model==second:
            return first_timed if worker.name=='qa_timed_worker.py' else coarse
        return primary
    monkeypatch.setattr(cache,'observer_identity',identity)
    monkeypatch.setattr(checks_setup,'configured',lambda store:{'word_timing_model':str(extra)})
    def raw(words, end):
        segments = [{'start':0,'end':end,'text':words,'avg_logprob':-.1}]
        return {'text':words,'segments':segments,'seconds':1}
    cache.write_observation(store,current['key'],current,primary,raw('Now.',1))
    cache.write_observation(store,current['key'],current,coarse,raw('Go now.',.6 if coarse_timing=='bounded' else 5))
    aligned = {'text':'Go now.','segments':[
        {'start':0,'end':.4,'text':'Go','avg_logprob':-.1},
        {'start':.4,'end':.6,'text':'now.','avg_logprob':-.1}],'seconds':1}
    if coarse_timing!='bounded':
        cache.write_observation(store,current['key'],current,first_timed,aligned)
    last = raw('Go out.',.6) if condition=='different_word' else raw('Go now.',5) if condition=='outside_audio' else aligned
    cache.write_observation(store,current['key'],current,other,last)
    if condition=='listening_finding':
        job['listening_findings'] = [{'status':'open','source_sha256':job['document']['source_sha256'],
                                      'clip_key':current['key'],'pcm_sha256':current['sha256'],'reason':'listener hold'}]
        store.save(job)

    result = qa(case,require_review=True,second_model=second)
    snapshot = loadjson(Path(result['report']))
    row = snapshot['rows'][0]
    assert bool(row['flags'])==(condition!='matches')
    if condition=='matches':
        assert row['word_timing_resolution']['pcm_sha256']==current['sha256']
        first_reading = coarse if coarse_timing=='bounded' else first_timed
        assert row['word_timing_resolution']['observations'][0]['observer_sha256']==key(first_reading)
        assert row['comparison_text']==unit['text']
        assert row['word_errors']==0
        assert snapshot['word_timing_resolved_passages']==1
    else:
        assert 'word_timing_resolution' not in row
    assert not store.get(jid).get('audio_acceptances')

    def unavailable(*args, **kwargs):
        pytest.fail('A timing recheck must use the exact saved evidence')
    monkeypatch.setattr(cache,'observer_identity',unavailable)
    monkeypatch.setattr(cache,'recognize',unavailable)
    recheck=qa(case,recheck=True)
    assert recheck['flagged_passages']==result['flagged_passages']
    assert loadjson(Path(recheck['report']))['rows'][0]==row

@pytest.mark.parametrize('transport',['api','cli','http'])
def test_multi_edit_groups_clear_only_reviewed_sites_and_keep_missing_clauses(case,transport):
    from audiobook import qa as decisions
    from audiobook.speech_review import snapshot
    store,jid,observer,_,_,clips=case
    job=store.get(jid)
    template=job['plan']['utterances'][0]
    samples=[
        ('We carried Caerphilly cheese beside Wensleydale through the market.',
         'We carried carefilly cheese beside wenseldail through the market.'),
        ('They brought Caerphilly cheese beside Wensleydale through the village.',
         'They brought kerfilli cheese beside wenseldail through the village.'),
        ('The driver carried Caerphilly cheese through the village before the gate closed.',
         'The driver carried carefilly cheese.'),
    ]
    job['plan']['utterances']=[{**template,'id':f'u{i:05d}','text':text}
                               for i,(text,_) in enumerate(samples,1)]
    job['plan']['plan_sha256']=key(job['plan'])
    store.save(job)
    clips()
    for u,(_,heard) in zip(job['plan']['utterances'],samples,strict=True):
        clip=clip_key(u,job)
        cache.write_observation(store,clip,valid_clip(store,clip),observer,
                                {'text':heard,'segments':[],'seconds':3,'timing_kind':'unavailable'})
    qa(case,require_review=True)
    def accept_sample(group):
        args=['--home',str(store.root),'review',jid,'--accept-group',group['id'],
              '--reason','Listened to the name samples.','--expect-revision',str(job['revision']),'--json']
        if transport=='cli':
            from audiobook.cli import main
            assert main(args)==0
        elif transport=='http':
            from audiobook.speech_review_server import server
            from threading import Thread
            from http.client import HTTPConnection
            from urllib.parse import urlsplit
            httpd,url=server(store,jid)
            thread=Thread(target=httpd.serve_forever);thread.start()
            address=urlsplit(url)
            connection=HTTPConnection(address.hostname,address.port)
            try:
                connection.request('POST',address.path+'decision',json.dumps({
                    'action':'accept_group','group':group['id'],'reason':'Listened to samples.',
                    'revision':job['revision']}),{'Content-Type':'application/json','Origin':'http://'+address.netloc})
                response=connection.getresponse()
                assert response.status==200,response.read()
                response.read()
            finally:
                connection.close();httpd.shutdown();thread.join();httpd.server_close()
        else:
            decisions.accept_group(store,jid,group['id'],'Listened to name samples.',
                                   expect_revision=job['revision'])
    data=snapshot(store,store.get(jid))
    group=next(g for g in data['word_groups'] if g['expected']==['caerphilly'])
    assert group['count']==2 and len(group['variants'])==2
    accept_sample(group)
    assert len(store.get(jid)['audio_review'])==3
    assert not store.get(jid).get('audio_acceptances')
    # Rechecking retains partial listening decisions without trusting new PCM.
    assert check(store,jid,None,None,recheck=True,all_differences=True)['flagged_passages']==3
    data=snapshot(store,store.get(jid))
    [remaining]=data['word_groups']
    assert remaining['expected']==['wensleydale']
    accept_sample(remaining)
    assert [row['utterance'] for row in store.get(jid)['audio_review']]==['u00003']
    assert check(store,jid,None,None,recheck=True,all_differences=True)['flagged_passages']==1
    assert len(store.get(jid)['word_edit_acceptances'])==4
    current=store.get(jid)
    assert len([r for r in snapshot(store,current)['history'] if r['decision']=='Word accepted'])==4
    u=current['plan']['utterances'][0]
    accepted=[row['edit'] for row in current['word_edit_acceptances'] if row['utterance']==u['id']]
    pcm=current['word_edit_acceptances'][0]['pcm_sha256']
    assert not decisions.unaccepted_word_edits(current,u,pcm,accepted)
    assert decisions.unaccepted_word_edits(current,{**u,'seed':u.get('seed',42)+1},pcm,accepted)==accepted


def book_case(case, text, *, cast=True):
    from audiobook.core import Block, Document
    from audiobook.planner import plan

    store,jid,*_,clips = case
    job = store.get(jid)
    doc = Document('Review','text','edition',[Block('line',text,{})])
    job['document'] = doc.json()
    job['plan'] = plan(doc,{'full_cast':True} if cast else {})
    if cast:
        job['voice'].update(reference_sha256='f'*64,transcript='Control reference.')
        job['cast_voices'] = {r['id']:job['voice'] for r in job['plan']['full_cast']['roles']}
    store.save(job)
    clips()
    return store,jid,job


def test_reused_take_does_not_accept_another_speakers_script_in_the_same_block(case):
    from audiobook.qa import flag

    store,jid,job = book_case(case,'“Yes,” said Alice. “Yes,” said Bob.')
    alice,_,bob,_ = job['plan']['utterances']
    assert clip_key(alice,job)==clip_key(bob,job)
    qa(case,require_review=True)
    flag(store,jid,alice['id'],'Review the first line.',kind='planned_reading')
    flag(store,jid,bob['id'],'Check delivery.')
    accept(store,jid,bob['id'],'The second reading sounds right.')
    for replay in (False, True):
        if replay:
            qa(case,recheck=True)
        current = store.get(jid)
        assert [r['utterance'] for r in current['audio_review']]==[alice['id']]
        assert [r['status'] for r in current['listening_findings']]==['open','accepted']
        assert not current['audio_gate_approved_plan']


def test_undo_reopens_returning_script_and_exact_recording_until_listener_accepts(case):
    from audiobook.qa import flag

    store,jid,job = book_case(case,'The DOJ called.',cast=False)
    unit, = job['plan']['utterances']
    qa(case,require_review=True)
    flag(store,jid,unit['id'],'Check the acronym.',kind='planned_reading')
    flag(store,jid,unit['id'],'Check the opening click.')
    for reviewed in (False,True):
        for alias in ('DOJ=Department of Justice','DOJ='):
            repair(store,jid,alias=alias)
            case[-1]()
            restored = alias=='DOJ='
            if restored:
                calls = len(case[3])
                qa(case,recheck=True)
                assert len(case[3])==calls
            else:
                qa(case,require_review=True)
            current = store.get(jid)
            expected = 'accepted' if reviewed else 'open' if restored else 'superseded'
            assert [f['status'] for f in current['listening_findings']]==[expected,expected]
            assert bool(current['audio_gate_approved_plan'])==(expected!='open')
            if expected=='open':
                row, = current['audio_review']
                assert row['kind']=='planned_reading' and row['utterance']==unit['id']
                assert len([f for f in row['flags'] if f.startswith('Listening finding')])==2
                accept(store,jid,unit['id'],'Checked both the script and the recording.')


def test_split_script_finding_survives_partial_review_replay_and_undo(case):
    from audiobook.qa import flag
    from audiobook.planner import plan
    from audiobook.jobs import document, take_selection

    store,jid,job = book_case(case,'The DOJ called. “'+('Stay back. '*180)+'” whispered Bob.')
    old = job['plan']['utterances'][2]
    qa(case,require_review=True)
    flag(store,jid,old['id'],'Check this whole passage.',kind='planned_reading')
    for moved in (True,False):
        current = store.get(jid)
        current['revision'] += 1
        current['plan'] = plan(document(current),{'full_cast':True},
                               {'DOJ':'Department of Justice'} if moved else {})
        store.save(current)
        case[-1]()
        qa(case,require_review=True)
        current = store.get(jid)
        # The old request contains sentences 59..118. Count spoken sentences
        # independently of the source positions saved by the planner.
        expected = []
        count = 0
        for unit in current['plan']['utterances']:
            end = count+unit['text'].count('Stay back.')
            if count<118 and end>58:
                expected.append(unit)
            count = end
        assert len(expected)==(2 if moved else 1)
        assert [r['utterance'] for r in current['audio_review']]==[u['id'] for u in expected]
        assert all((take_selection(u)!=take_selection(old))==moved for u in expected)
        if moved:
            first,last = expected
            accept(store,jid,first['id'],'First part reviewed.')
            qa(case,recheck=True)
            assert [r['utterance'] for r in store.get(jid)['audio_review']]==[last['id']]
        assert store.get(jid)['listening_findings'][0]['status']=='open'


def test_studio_resolves_verified_takes_even_after_positions_are_reset(case):
    from audiobook.jobs import summary
    from audiobook.studio_server import reading

    store,jid,*_ = case
    repair(store,jid,metadata={'title':'New title'})
    current = store.get(jid)
    view = reading(store,current)
    assert view['title']==summary(store,current)['title']=='New title'
    assert all(row['audio'] for row in view['lines'])
    repair(store,jid,retake=view['lines'][0]['id'])
    after = reading(store,store.get(jid))
    assert [line['id'] for line in after['lines'] if not line['audio']]==[view['lines'][0]['id']]


@pytest.mark.parametrize('heard', ['2 + 3 = 6','2 + 3 equals 6','two plus three equals six',
                                  'two three equals six','2 × 3 equals 6','2 - 3 equals 6',
                                  '3 + 2 = 6','2 + 3 = 5'])
def test_required_check_preserves_authored_operands_and_operator(case,heard):
    store,jid,job = book_case(case,'2 + 3 = 6',cast=False)
    unit, = job['plan']['utterances']
    clip = clip_key(unit,job)
    cache.write_observation(store,clip,valid_clip(store,clip),case[2],
                            {'text':heard,'timing_kind':'unavailable','segments':[],'seconds':1})
    result = qa(case,require_review=True)
    row, = loadjson(Path(result['report']))['rows']
    assert row['text']==heard
    assert bool(row['flags'])==(heard not in ('2 + 3 = 6','2 + 3 equals 6','two plus three equals six'))


def test_unattached_script_finding_survives_when_there_are_no_flagged_clips(case):
    from audiobook.qa import flag
    from audiobook.speech_review import snapshot,markdown

    store,jid,job = book_case(case,'“Wait,” said Ada. “Later,” said Bob.')
    qa(case,require_review=True)
    first,*others = job['plan']['utterances']
    flag(store,jid,first['id'],'Keep the first line in review.',kind='planned_reading')
    job = store.get(jid)
    job['plan']['utterances'] = others
    job['plan']['plan_sha256'] = key(job['plan'])
    store.save(job)
    result = qa(case,recheck=True)
    assert result['status']=='queued' and result['flagged_passages']==0
    current = store.get(jid)
    assert not current['audio_gate_approved_plan']
    assert current['listening_findings'][0]['status']=='open'
    assert 'Keep the first line in review.' in markdown(snapshot(store,current))


def test_legacy_secondary_identity_requires_an_unambiguous_witness():
    from audiobook.qa import replacement_observer

    secondary = {'model_files':{'model.bin':'checker'}}
    other = {'model_files':{'model.bin':'other'}}
    row = {'replacement_copula_confirmation':{'observer_sha256':key(secondary)}}
    report = {'rows':[row],'word_site_observer':secondary,'replacement_ending_observer':other}
    assert replacement_observer(report)==secondary
    del report['word_site_observer']
    assert replacement_observer(report) is None
    report['rows'] = []
    report['replacement_interface_rarity_observer'] = secondary
    assert replacement_observer(report) is None


def test_review_summary_caps_long_pattern_lists_and_keeps_commands(capsys):
    from audiobook.speech_review import print_summary, workload

    rows = [{'utterance':f'u{i:05d}', 'audio_seconds':3, 'review_pattern':f'word {i%50}',
             'play':'play-this', 'export':'export-this'} for i in range(1000)]
    groups = [{'label':'Words','count':len(rows),'passages':rows}]
    data = {'job':'review-test','title':'Synthetic review','revision':1,'count':len(rows),
            'report':'full-review.json','planned_output':'planned.m4b','groups':groups,
            'word_groups':[{'label':'repeated','accept':'bulk-command'}]*50,
            'workload':workload(groups),'commands':{'report':'write-report','review':'open-review'}}
    print_summary(data)
    output = capsys.readouterr().out
    assert '50 review items' in output and '50.0 minutes' in output
    assert len(output.splitlines())<25 and 'bulk-command' not in output
    assert all(command in output for command in ('full-review.json','play-this','export-this','write-report'))
    assert output.rstrip().endswith('open-review')
