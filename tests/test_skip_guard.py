from audiobook.core import Block,Document,digest,loadjson
from audiobook.planner import plan
from audiobook.qa import missing_final_words
from audiobook.pipeline import critical
from audiobook.pdf_flow import insertions
import json
from pathlib import Path
import numpy as np
import pytest
from test_media import prepared
from audiobook import jobs,pipeline
from audiobook.backend import validate_pcm


PREFIX='During the summer the young animals wait at the den for their parents to return with food. Then the adult frequently takes one or'
ENDING='several of the young on exploratory trips away from the site.'
STORM_PASSAGE = ('After the family returned from the storm, the caretaker explained '
                 'that the door was locked and the windows were secure.')


def caption_document(folio='59)',rect=None):
    return Document('Book','pdf','source',[
        Block('a','The adults lead the young away. At',{'format':'pdf','page':1,'rect':[20,90,540,190]},chapter='One'),
        Block('folio',folio,{'format':'pdf','page':1,'rect':rect or [532,40,548,53]},chapter='One'),
        Block('caption','Two adults meet beside the den.',{'format':'pdf','page':2,'rect':[62,506,554,542]},chapter='One'),
        Block('b','first the young return with them. Later they return alone.',{'format':'pdf','page':2,'rect':[62,359,568,436]},chapter='One'),
        Block('clear','The next paragraph is complete.',{'format':'pdf','page':2,'rect':[62,220,568,355]},chapter='One')],
        inventory=[{'page':1,'size':[616,1022]},{'page':2,'size':[616,1022]}])


def test_damaged_margin_folio_cannot_hide_a_caption_or_be_silently_deleted():
    doc=caption_document();old=plan(doc,rule_revision='faithful-10');current=plan(doc)
    assert not old['issues']
    assert {i['block'] for i in current['issues']}=={'a','folio','caption','b'}
    assert [u['text'] for u in current['utterances']]==['The next paragraph is complete.']
    assert [d['source'] for d in current['decisions']]==[b.source for b in doc.blocks]
    assert plan(doc,rule_revision='faithful-10')==old


def test_a_body_number_or_non_numeric_prose_is_not_treated_as_margin_noise():
    for text,rect in [('59)',[200,200,216,213]),('59) essential words',[532,40,548,53]),('59)',[20,40,540,53])]:
        doc=caption_document(text,rect);p=plan(doc)
        assert insertions(doc.blocks,doc.inventory,expanded=True,margin_numbers=True)==insertions(doc.blocks,doc.inventory,expanded=True)
        assert any(text in d['source'] for d in p['decisions'])


def test_source_verified_caption_and_folio_choices_restore_the_complete_sentence():
    doc=caption_document();caption=doc.blocks[2]
    policy={'source_sha256':'source','blocks':{
        'folio':{'action':'companion','verified':True,'reason':'Checked printed folio.'},
        'caption':{'action':'speak','verified':True,'reason':'Checked photograph caption.','expected_source_sha256':digest(caption.source.encode()),'placement':'caption_after_paragraph'}}}
    p=plan(doc,{'document':policy})
    assert not p['issues']
    assert p['utterances'][0]['text']=='The adults lead the young away. At first the young return with them. Later they return alone.'
    assert p['utterances'][1]['text']=='Illustration caption. '+caption.source


def test_mid_sentence_tail_loss_is_critical_even_below_whole_take_wer_threshold():
    expected=PREFIX+' '+ENDING
    assert missing_final_words(expected,PREFIX)
    assert 'tail' in critical(expected,PREFIX)
    long_prefix='The animals remain beside the trees throughout the entire day. '*8+PREFIX
    assert len(ENDING.split())/len((long_prefix+' '+ENDING).split())<.2
    assert missing_final_words(long_prefix+' '+ENDING,long_prefix)


def test_tail_review_abstains_for_recovered_endings_short_losses_and_unrelated_asr():
    expected=PREFIX+' '+ENDING
    for observed in [expected,expected.replace('summer','spring'), ' '.join(expected.split()[4:]), ' '.join(expected.split()[:-3]),'An unrelated recognizer sentence which has no matching source prefix or final words at all.']:
        assert not missing_final_words(expected,observed)
    assert not missing_final_words('The same few words repeat here. '*6,'The same few words repeat here. '*4)


@pytest.mark.parametrize(('corroborated','directed','retaken'),[
    (False,None,False),(True,None,True),('stray ending',None,True),
    ('stray ending','breath',True),(False,'breath',False),('stray ending','authored_sound',False),
])
def test_low_wer_truncation_stays_held_and_automatic_retakes_need_corroboration_and_stop_at_budget(
        tmp_path,monkeypatch,corroborated,directed,retaken):
    prefix='The observer followed the animals through the forest during a quiet summer afternoon and watched their progress from a sheltered station beside the familiar clearing. '+PREFIX
    expected=prefix+' '+ENDING
    assert len(ENDING.split())/len(expected.split())<.2
    source=tmp_path/'book.md';source.write_text(expected)
    s,j=prepared(tmp_path,source);assert len(j['plan']['utterances'])==1
    unit=j['plan']['utterances'][0]
    original=jobs.clip_key(unit,j)
    direction=None
    if directed:
        from audiobook.core import atomic, writejson

        direction={'recipe':'cast_scene','synthesis':unit['text'],'instruction':'Use short natural breaths.',
                   'cfg_scale':1,'revision':1}
        if directed=='authored_sound':
            direction['event']={'kind':'laugh','position':'after','asr_annotations':['laugh'],'asr_labels':['laugh'],
                                'word_offset':len(unit['text'].split())}
        unit['performance']=direction
        old=s.root/'clips'/original
        previous=jobs.valid_clip(s,original)
        original=jobs.clip_key(unit,j)
        atomic(s.root/'clips'/original/'audio.pcm',(old/'audio.pcm').read_bytes())
        writejson(s.root/'clips'/original/'receipt.json',{**previous,'key':original})
        s.save(j)
    instructions=[]
    def observe(store,job,utterances,python,model):
        rows=[]
        for u in utterances:
            receipt=jobs.valid_clip(store,jobs.clip_key(u,job))
            text=u['text'] if model.name=='second' and not corroborated else prefix
            if model.name=='second' and corroborated=='stray ending':
                text=prefix+' done so.'
            rows.append({'utterance':u['id'],'text':text,'segments':[{'start':0,'end':receipt['seconds'],'text':text}],'audio_seconds':receipt['seconds'],'audio_samples':receipt['samples'],'pcm_sha256':receipt['sha256']})
        return rows,{'model_files':{'model.bin':str(model)}},{}
    monkeypatch.setattr('audiobook.qa_cache.observe',observe)
    monkeypatch.setattr('audiobook.qa_cache.observer_identity',lambda *a:{'model_files':{'model.bin':str(a[1])}})
    class Engine:
        def __init__(self,*a):pass
        def __enter__(self):return self
        def __exit__(self,*a):pass
        def speech(self,text,voice,seed=42,**options):
            instructions.append(options.get('instruction'))
            data=(np.sin(np.arange(6000)*2*np.pi*(440+seed)/24000)*10000).astype('<i2').tobytes()
            return validate_pcm(data)
    monkeypatch.setattr(jobs,'Engine',Engine)
    result=pipeline.run(s,j['id'],Path('/unused'),Path('/first'),second_model=Path('/second'))
    state=json.loads((s.path(j)/'pipeline.json').read_text())
    assert result['status']=='needs_review' and state['phase']=='speech_review'
    assert len(state['retakes'])==(2 if retaken else 0)
    if retaken:
        assert state['retakes'][0]['word_disagreement']['sites']==[[len(prefix.split()),len(expected.split()),[]]]
        assert state['retakes'][0]['previous_clip']==original
        if direction:
            assert instructions==[direction['instruction']]*2
            assert all(row['performance']==direction for row in state['retakes'])
    assert not jobs.final_path(s.get(j['id'])).exists()
    assert jobs.valid_clip(s,original) and not s.get(j['id']).get('audio_acceptances')


def test_global_retake_budget_prioritizes_missing_source_words(tmp_path, monkeypatch):
    quantity = 'There were five lanterns on the far side of the old landing.'
    source = tmp_path/'book.md'
    source.write_text(quantity+'\n\n'+PREFIX+' '+ENDING+'\n\n'
        'The next chapter begins with a new scene in the empty house.\n\n'
        'The caretaker looked out the window and closed the shutters.')
    store,job = prepared(tmp_path,source)
    first,second,third,fourth = job['plan']['utterances']
    for unit in (third,fourth):
        store.safe_remove(store.root/'clips'/jobs.clip_key(unit,job))
    rendered = []

    def observe(store, job, utterances, python, model):
        rows = []
        for unit in utterances:
            receipt = jobs.valid_clip(store,jobs.clip_key(unit,job))
            text = unit['text']
            if unit['id']==first['id']:
                text = text.replace('five','nine')
            elif unit['id']==second['id'] and unit.get('seed',42)==42:
                text = PREFIX if model.name=='first' else PREFIX+' done so.'
            rows.append({'utterance':unit['id'],'text':text,'audio_seconds':receipt['seconds'],
                         'audio_samples':receipt['samples'],'pcm_sha256':receipt['sha256'],
                         'segments':[{'text':text,'start':0,'end':receipt['seconds']}]})
        return rows,{'model_files':{'model.bin':str(model)}},{}

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42):
            rendered.append((text,seed))
            tone = (np.sin(np.arange(6000)*2*np.pi*(440+seed)/24000)*10000).astype('<i2').tobytes()
            return validate_pcm(tone)

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(pipeline.qa_cache,'observe',observe)
    monkeypatch.setattr(pipeline.qa_cache,'observer_identity',lambda _,model,*a:{'model_files':{'model.bin':str(model)}})
    args = (store,job['id'],Path('/unused'),Path('/first'))
    options = {'second_model':Path('/second'),'max_retakes':1}
    pipeline.run(*args,max_new_takes=1,**options)
    assert rendered==[(third['text'],42)] and not store.get(job['id'])['automatic_retakes']
    result = pipeline.run(*args,**options)
    saved = store.get(job['id'])
    assert result['status']=='needs_review'
    assert rendered==[(third['text'],42),(fourth['text'],42),(second['text'],43)]
    retake, = saved['automatic_retakes']
    assert retake['utterance']==second['id'] and 'tail' in retake['reasons']
    assert [row['utterance'] for row in saved['audio_review']]==[first['id']]


@pytest.mark.parametrize('expected,observed,flag',[
    ('The first vessel contains five liters of water and seven grams of powder.',
     'The first vessel contains five grams of water and seven liters of powder.','paired with a different unit'),
    ('Do not issue the final permit to Alice. Do issue the final permit to Bob.',
     'Do issue the final permit to Alice. Do not issue the final permit to Bob.','Negation is associated'),
])
def test_required_gate_holds_misassociated_values_and_negation(tmp_path,monkeypatch,expected,observed,flag):
    from audiobook import qa

    source=tmp_path/'book.md'
    source.write_text(expected)
    store,job=prepared(tmp_path,source)
    assert len(job['plan']['utterances'])==1

    def observe(store,job,utterances,python,model):
        unit,=utterances
        pcm=jobs.valid_clip(store,jobs.clip_key(unit,job))
        return ([{'utterance':unit['id'],'text':observed,'audio_seconds':pcm['seconds'],'pcm_sha256':pcm['sha256'],'audio_samples':pcm['samples'],
                  'segments':[{'text':observed,'start':0,'end':pcm['seconds']}]}],{'model_files':{}},{})

    monkeypatch.setattr('audiobook.qa_cache.observe',observe)
    result=qa.check(store,job['id'],Path('/fixture-python'),Path('/fixture-model'),require_review=True)
    saved=store.get(job['id'])
    assert result['status']=='needs_review' and not saved.get('audio_gate_approved_takes')
    assert any(flag in message for message in saved['audio_review'][0]['flags'])


@pytest.mark.parametrize('expected,first,second,category',[
    ('Do not issue the final permit to Alice. Do not issue the final permit to Bob.',
     'Do issue the final permit to Alice. Do not issue the final permit to Bob.',
     'Do not issue the final permit to Alice. Do issue the final permit to Bob.','negation'),
    ('Add two liters of water to Alice’s vessel, then pour five liters into Bob’s container.',
     'Add two of water to Alice’s vessel, then pour five liters into Bob’s container.',
     'Add two liters of water to Alice’s vessel, then pour five into Bob’s container.','math_or_unit'),
])
def test_automatic_retake_requires_a_shared_source_site(expected,first,second,category):
    assert category in pipeline.critical(expected,first) and category in pipeline.critical(expected,second)
    assert category in pipeline.corroborated(expected,first,first)
    assert not pipeline.corroborated(expected,first,second)


def test_word_substitution_needs_the_same_anchored_source_word():
    expected = 'Anne smiled wanly.'
    assert pipeline.substitution_sites(expected,'Anne smiled wandly.') == {2}
    assert pipeline.substitution_sites(expected,'And smiled wildly.') == {0,2}
    assert pipeline.substitution_sites(expected,'Anne smiled wanly.') == set()
    assert pipeline.substitution_sites(expected,'Anne smiled.') == set()
    assert pipeline.substitution_sites('Go left then right','Go right then left') == set()
    assert pipeline.substitution_sites(expected,'Jane cried loudly.') == set()


def test_adjacent_substitutions_keep_only_corroborated_source_positions():
    from audiobook.speech_compare import aligned_substitutions,shared_adjacent_substitutions,stable_replacement_sites

    original = 'We leave at dawn.'
    first = aligned_substitutions(original,'We leave it, Don.')
    second = aligned_substitutions(original,'We leave it done.')
    assert shared_adjacent_substitutions(first,second)=={(2,3,('it',))}
    assert shared_adjacent_substitutions(second,second)=={(2,3,('it',)),(3,4,('done',))}
    assert shared_adjacent_substitutions(first,aligned_substitutions(original,'We leave it dawn.'))=={(2,3,('it',))}
    assert not shared_adjacent_substitutions(first,aligned_substitutions(original,'We leave in daylight.'))
    assert aligned_substitutions(original,original) is None
    assert aligned_substitutions('We will leave at dawn.',"We'll leave at dawn.") is None
    assert aligned_substitutions('Go left then right.','Go right then left.') is None
    # Replacing both middle words ties with aligning a shifted copy of red.
    assert stable_replacement_sites('go red blue now'.split(),'go green red now'.split(),{1,2})==set()


@pytest.mark.parametrize('observed,operation,expected_site,observed_site',[
    ('unlocked','replace',['locked'],['unlocked']),
    ('','delete',['locked'],[]),
])
def test_low_wer_residual_cannot_approve_a_take(tmp_path,monkeypatch,observed,operation,expected_site,observed_site):
    from audiobook import qa

    expected = 'When the family returned to the house after the storm, the caretaker explained that the door was locked and the windows were secure.'
    source = tmp_path/'book.md'
    source.write_text(expected)
    store,job = prepared(tmp_path,source)
    pcm = jobs.valid_clip(store,jobs.clip_key(job['plan']['utterances'][0],job))

    def observe(store,job,utterances,python,model):
        unit, = utterances
        transcript = unit['text'].replace('locked',observed)
        row = {'utterance':unit['id'],'text':transcript,'audio_seconds':pcm['seconds'],
               'pcm_sha256':pcm['sha256'],'audio_samples':pcm['samples'],
               'segments':[{'text':transcript,'start':0,'end':pcm['seconds']}]}
        return [row],{'model_files':{}},{}

    monkeypatch.setattr(pipeline.qa_cache,'observe',observe)
    result = qa.check(store,job['id'],Path('/unused'),Path('/unused-model'),require_review=True)
    report = json.loads(Path(result['report']).read_text())
    row, = report['rows']
    site, = row['residual_word_edits']
    assert result['status']=='needs_review' and result['wer']<.05
    assert row['flags']==[qa.RESIDUAL_WORD_REVIEW] and row['pcm_sha256']==pcm['sha256']
    assert (site['operation'],site['expected'],site['observed'])==(operation,expected_site,observed_site)
    assert site['expected_token_range']==[17,18]
    assert not store.get(job['id']).get('audio_gate_approved_takes')


@pytest.mark.parametrize('expected,site,first,second,reason,witness_sites',[
    (STORM_PASSAGE,'locked','unlocked','unlocked','residual_word_disagreement',[(14,15,['unlocked'])]),
    (STORM_PASSAGE,'locked','unlocked','locked',None,[]),
    (STORM_PASSAGE,'locked','unlocked','blocked',None,[]),
    (STORM_PASSAGE,'locked and','unlocked but','unlocked while','adjacent_word_substitution',[(14,15,['unlocked'])]),
    ('We leave at dawn.','at dawn','it Don','it done','adjacent_word_substitution',[(2,3,['it'])]),
    ('We leave at dawn.','at dawn','it Don','at dawn',None,[]),
    ('We leave at dawn.','at dawn','it Don','in daylight',None,[]),
    ("The room wasn't empty when we left.","wasn't",'was an','was an','negation',[(3,4,['an'])]),
    ("The room hadn’t emptied when we left.","hadn’t",'and','and','negation',[(2,4,['and'])]),
    ("Notice… he said the door wasn't open.","wasn't",'was an','was an','negation',[(6,7,['an'])]),
])
def test_word_retake_corroboration_requires_separate_observers_and_the_same_edit(
        tmp_path,monkeypatch,expected,site,first,second,reason,witness_sites):
    source = tmp_path/'book.md'
    source.write_text(expected)
    voice = {'name':'Narrator','reference_sha256':digest(b'fixture'), 'transcript':'Test reference.'}
    store,job = prepared(tmp_path,source,voice=voice)
    old = jobs.clip_key(job['plan']['utterances'][0],job)
    primary = Path('/primary')
    secondary = Path('/secondary')
    seen = []
    requests = []
    multiple_expansion_seeds = expected.startswith('Notice…')

    def identity(python,model,worker):
        return {'model_files':{'model.bin':model.name}}

    def observe(store,job,utterances,python,model):
        unit, = utterances
        clip = jobs.clip_key(unit,job)
        pcm = jobs.valid_clip(store,clip)
        heard = unit['text']
        if clip==old:
            heard = heard.replace(site,first if model==primary else second)
        elif multiple_expansion_seeds and 43<=unit.get('seed',42)<46 and model==secondary:
            heard = heard.removeprefix('Notice… ')
        seen.append((clip,model,heard))
        row = {'utterance':unit['id'],'text':heard,'audio_seconds':pcm['seconds'],
               'pcm_sha256':pcm['sha256'],'audio_samples':pcm['samples'],
               'segments':[{'text':heard,'start':0,'end':pcm['seconds']}]}
        return [row],identity(python,model,None),{}

    class Engine:
        def __init__(self,*a): pass
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def speech(self,text,voice,seed=42):
            requests.append((text,seed))
            pcm = (np.sin(np.arange(6000)*2*np.pi*(440+seed)/24000)*10000).astype('<i2').tobytes()
            return validate_pcm(pcm)

    monkeypatch.setattr(pipeline.qa_cache,'observer_identity',identity)
    monkeypatch.setattr(pipeline.qa_cache,'observe',observe)
    monkeypatch.setattr(jobs,'Engine',Engine)
    if reason=='negation':
        def observe_replacement(store,job,targets,python,model,existing,**kwargs):
            confirmed = {}
            for unit,_ in targets:
                rows,_,_ = observe(store,job,[unit],python,model)
                confirmed[unit['id']] = rows[0]
            return identity(python,model,None),confirmed

        monkeypatch.setattr(pipeline.qa_cache,'observe_subset',observe_replacement)
    if reason:
        def interrupt(point):
            if point=='after_automatic_retake_commit':
                raise KeyboardInterrupt

        with monkeypatch.context() as patch:
            patch.setattr(pipeline,'fault',interrupt)
            with pytest.raises(KeyboardInterrupt):
                pipeline.run(store,job['id'],Path('/unused'),primary,second_model=secondary)
        assert store.get(job['id'])['status']=='paused'
        assert jobs.valid_clip(store,old)

    result = pipeline.run(store,job['id'],Path('/unused'),primary,second_model=secondary)
    state = store.get(job['id'])
    assert any(clip==old and model==secondary for clip,model,_ in seen)
    assert bool(state['automatic_retakes'])==bool(reason)
    assert result['status']==('ready' if reason else 'needs_review')
    if reason:
        record, *later = state['automatic_retakes']
        assert len(later) == (3 if multiple_expansion_seeds else 0)
        if later:
            assert all(row['reasons']==['negation_expansion_disagreement'] for row in later)
        assert record['reasons']==[reason] and record['previous_clip']==old
        witness = record['word_disagreement']
        assert witness['pcm_sha256']==jobs.valid_clip(store,old)['sha256']
        assert len(set(witness['observer_sha256']))==2
        assert witness['sites']==[list(row) for row in witness_sites]
        assert state['audio_gate_approved_takes']==jobs.take_signature(store,state)
        if reason=='negation':
            expanded = {"wasn't":'was not','hadn’t':'had not'}[site]
            reading = expected.replace(site,expanded)
            if multiple_expansion_seeds:
                reading = reading.replace('Notice… he','Notice. He')
                assert requests == [(reading,seed) for seed in range(43,47)]
            else:
                assert requests == [(reading,43)]
            unit, = state['plan']['utterances']
            assert unit['text'] == expected
            position = 6 if multiple_expansion_seeds else 3
            assert record['expanded_negation']['token_index'] == position
            voice = jobs.full_cast.effective_voice(state,unit)
            assert not jobs.negation_retake(state,unit,{**voice,'transcript':'The other narrator.'})
            published = loadjson(Path(result['output'])/'report.json')
            assert published['expanded_negation_retakes'] == [{
                'utterance':unit['id'],'seed':46 if multiple_expansion_seeds else 43,'token_index':position}]
    else:
        assert not state.get('audio_gate_approved_takes')


def test_a_corroborated_expansion_can_follow_two_seed_only_attempts(tmp_path):
    from audiobook.core import Error, atomic, writejson

    source = tmp_path/'scene.txt'
    source.write_text("The room hadn’t emptied when we left.", encoding='utf-8')
    store, job = prepared(tmp_path,source)
    unit, = job['plan']['utterances']
    plain = {'limit':8,'reasons':['negation']}
    clip = jobs.clip_key(unit,job)
    original = jobs.valid_clip(store,clip)
    pcm = (store.root/'clips'/clip/'audio.pcm').read_bytes()
    for _ in range(2):
        jobs.repair(store,job['id'],retake=unit['id'],expect_revision=job['revision'],automatic=plain)
        job = store.get(job['id'])
        unit, = job['plan']['utterances']
    clip = jobs.clip_key(unit,job)
    atomic(store.root/'clips'/clip/'audio.pcm',pcm)
    writejson(store.root/'clips'/clip/'receipt.json',{**original,'key':clip})
    flags = {'pcm_sha256':original['sha256'],'observer_sha256':['primary','secondary'],
             'sites':[[2,4,['and']]],'negation_token_index':3}
    no_corroboration = {**plain,'word_disagreement':{**flags,'observer_sha256':['primary','primary']}}
    for attempt in (plain,no_corroboration):
        with pytest.raises(Error,match='automatic retake budget'):
            jobs.repair(store,job['id'],retake=unit['id'],expect_revision=job['revision'],automatic=attempt)
    verified = {**plain,'word_disagreement':flags}
    jobs.repair(store,job['id'],retake=unit['id'],expect_revision=job['revision'],automatic=verified)
    after = store.get(job['id'])
    replacement, = after['plan']['utterances']
    assert jobs.negation_retake(after,replacement)[1] == "The room had not emptied when we left."
    assert len(after['automatic_retakes']) == 3
    with pytest.raises(Error,match='automatic retake budget'):
        jobs.repair(store,job['id'],retake=unit['id'],expect_revision=after['revision'],automatic=verified)


@pytest.mark.parametrize('first,second,padded,retry',[
    (' he','',' I','unstable_ending_observation'),
    (' he','','','unstable_ending_observation'),
    (' yes','',' yes',None),
    (' yes',' yes',None,'terminal_word_insertion'),
    (' yes','',' yes again',None),
    (' I said',' I said',None,'terminal_word_insertion'),
    (' I said',' he said',None,None),
    (' I said',' I said again',None,None),
    (' I said','',None,None),
    (' type',' time',None,'terminal_insertion_site'),
])
def test_disputed_final_word_uses_padding_only_to_authorize_a_fresh_take(
        tmp_path,monkeypatch,first,second,padded,retry):
    from audiobook.core import digest

    source = tmp_path/'scene.txt'
    source.write_text('The window stayed open while the rain fell on the floor.')
    store,job = prepared(tmp_path,source)
    unit, = job['plan']['utterances']
    clip = jobs.clip_key(unit,job)
    original = (store.root/'clips'/clip/'audio.pcm').read_bytes()
    primary,secondary = Path('/primary'),Path('/secondary')
    calls = []
    probes = []

    def identity(python,model,worker):
        return {'model_files':{'model.bin':model.name}}

    def observe(store,job,utterances,python,model):
        speech, = utterances
        key = jobs.clip_key(speech,job)
        receipt = jobs.valid_clip(store,key)
        extra = (first if model==primary else second) if key==clip else ''
        spoken = speech['text']+extra
        return [{'utterance':speech['id'],'text':spoken,'audio_seconds':receipt['seconds'],
                 'pcm_sha256':receipt['sha256'],'audio_samples':receipt['samples'],
                 'segments':[{'text':spoken,'start':0,'end':receipt['seconds']}]}],identity(python,model,None),{}

    def decode_padding(python,model,clips):
        item, = clips
        data = Path(item['path']).read_bytes()
        if model==secondary:
            assert retry in ('terminal_word_insertion','terminal_insertion_site')
            assert data!=original
            return [{'text':unit['text'],'timing_kind':'unavailable','segments':[],'seconds':0}]
        assert padded is not None and model==primary
        assert data==original+bytes(pipeline.qa_cache.ENDING_PAD_SAMPLES*2)
        assert item['receipt']=={'samples':len(data)//2,'sha256':digest(data)}
        probes.append(item['receipt'])
        return [{'text':unit['text']+padded,'timing_kind':'unavailable','segments':[],'seconds':0}]

    class Engine:
        def __init__(self,*a): pass
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def speech(self,text,voice,seed=42):
            calls.append((text,seed))
            return validate_pcm((np.sin(np.arange(6000)*2*np.pi*(440+seed)/24000)*10000).astype('<i2').tobytes())

    monkeypatch.setattr(pipeline.qa_cache,'observer_identity',identity)
    monkeypatch.setattr(pipeline.qa_cache,'observe',observe)
    monkeypatch.setattr(pipeline.qa_cache,'recognize',decode_padding)
    monkeypatch.setattr(jobs,'Engine',Engine)
    result = pipeline.run(store,job['id'],Path('/unused'),primary,second_model=secondary)
    final = store.get(job['id'])
    assert result['status']==('ready' if retry else 'needs_review')
    assert bool(probes)==(padded is not None)
    assert (store.root/'clips'/clip/'audio.pcm').read_bytes()==original
    assert not final.get('audio_acceptances')
    if retry:
        record, = final['automatic_retakes']
        assert calls==[(unit['text'],record['seed'])]
        assert record['reasons']==[retry] and record['previous_clip']==clip
        assert record['word_disagreement']['pcm_sha256']==digest(original)
        assert final['audio_gate_approved_takes']==jobs.take_signature(store,final)
        if probes:
            assert record['word_disagreement']['ending_probe']['padded_pcm_sha256']==probes[0]['sha256']
        if retry=='terminal_word_insertion':
            end = len(pipeline.comparison_tokens(unit['text']))
            assert record['word_disagreement']['sites']==[[end,end,pipeline.comparison_tokens(first)]]
        if retry in ('terminal_word_insertion','terminal_insertion_site'):
            evidence = record['word_disagreement']['terminal_endings']
            assert evidence=={'expected_token_index':len(pipeline.comparison_tokens(unit['text'])),
                              'primary':pipeline.comparison_tokens(first),'secondary':pipeline.comparison_tokens(second)}
    else:
        assert not calls and not final.get('automatic_retakes') and not final.get('audio_gate_approved_takes')


def test_copied_model_cannot_confirm_its_own_disagreement(tmp_path,monkeypatch):
    source=tmp_path/'book.md'
    source.write_text('Fill this vessel with exactly five liters of clean water before final inspection.')
    store,job=prepared(tmp_path,source)
    first,second=tmp_path/'first',tmp_path/'second'
    for path in (first,second):
        path.mkdir()
        (path/'model.bin').write_bytes(b'duplicate toy model')
    from audiobook.core import filehash
    def identity(python,model,worker):return {'model_files':{'model.bin':filehash(model/'model.bin')}}
    monkeypatch.setattr(pipeline.qa_cache,'observer_identity',identity)

    calls=[]
    def observe(store,job,utterances,python,model):
        calls.append(model)
        unit,=utterances
        pcm=jobs.valid_clip(store,jobs.clip_key(unit,job))
        text=unit['text'].replace('five','seven')
        return ([{'utterance':unit['id'],'text':text,'audio_seconds':pcm['seconds'],'pcm_sha256':pcm['sha256'],'audio_samples':pcm['samples'],
                  'segments':[{'text':text,'start':0,'end':pcm['seconds']}]}],identity(python,model,None),{})

    monkeypatch.setattr(pipeline.qa_cache,'observe',observe)
    result=pipeline.run(store,job['id'],Path('/fixture-python'),first,second_model=second)
    checkpoint=json.loads((store.path(job)/'pipeline.json').read_text())
    assert result['status']=='needs_review' and checkpoint['second_observer_status']=='duplicate_or_unverified_model'
    assert calls==[first,first] and not store.get(job['id'])['automatic_retakes']


@pytest.mark.parametrize('confirms_replacement',[True,False])
@pytest.mark.parametrize(('printed','request_text','suffix','validation_field','report_field'),[
    ('“I haven’t,”','I haven’t,',' said Mira.','unwrapped_quote_voice_sha256','actor_quote_retakes'),
    ('She had repeated her own words: “Before dark.”','She had repeated her own words. Before dark.',
     '','narrated_repeat_voice_sha256','narrated_repeat_retakes'),
])
def test_quote_ending_retake_keeps_source_and_requires_an_independent_readback(
        tmp_path,monkeypatch,confirms_replacement,printed,request_text,suffix,validation_field,report_field):
    from audiobook.core import Store,loadjson,writejson

    source = tmp_path/'dialogue.txt'
    source.write_text(printed+suffix+'\n\nThe hallway was quiet.',encoding='utf-8')
    store = Store(tmp_path/'state')
    writejson(store.root/'settings.json',{'test':'speaker quote recovery'})
    roles = {row['id']:'narrator' for row in plan(jobs.inspect(source),{'full_cast':{}})['full_cast']['roles']
             if row['label']=='Mira'}
    job = jobs.create(store,source,voice='cast:james-burke',output=tmp_path,
                      policy={'full_cast':{'roles':roles}})['job']
    primary,secondary = Path('/primary'),Path('/secondary')
    calls = []
    target_samples = 6000 if suffix else 36000

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42,**kwargs):
            calls.append((text,seed))
            size = target_samples if text in (printed,request_text) else 6000
            pcm = (np.sin(np.arange(size)*2*np.pi*(400+seed+len(text))/24000)*10000).astype('<i2')
            return validate_pcm(pcm.tobytes(),text)

    def identity(python,model,worker):
        return {'model_files':{'model.bin':model.name}}

    def observe(store,current,utterances,python,model):
        rows = []
        for unit in utterances:
            clip = jobs.valid_take(store,current,unit,jobs.clip_key(unit,current))
            spoken = unit['text']
            if spoken==printed and unit.get('seed',42)==42 and model==primary:
                spoken = request_text+' said'
            rows.append({'utterance':unit['id'],'text':spoken,'audio_seconds':clip['seconds'],
                         'pcm_sha256':clip['sha256'],'audio_samples':clip['samples'],
                         'segments':[{'text':spoken,'start':0,'end':clip['seconds']}]})
        return rows,identity(python,model,None),{}

    def recognize(python,model,clips):
        clip, = clips
        if model==primary:
            assert clip['receipt']['samples']==target_samples+pipeline.qa_cache.ENDING_PAD_SAMPLES
            heard = request_text
        else:
            heard = request_text if confirms_replacement else 'I have.'
        return [{'text':heard,'timing_kind':'unavailable','segments':[],'seconds':0}]

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(pipeline.qa_cache,'observer_identity',identity)
    monkeypatch.setattr(pipeline.qa_cache,'observe',observe)
    monkeypatch.setattr(pipeline.qa_cache,'recognize',recognize)
    interrupted = RuntimeError('interrupted after quote retake')
    with monkeypatch.context() as once:
        def fault(point):
            if point=='after_automatic_retake_commit':
                raise interrupted
        once.setattr(pipeline,'fault',fault)
        with pytest.raises(RuntimeError,match='interrupted after quote retake'):
            pipeline.run(store,job,Path('/unused'),primary,second_model=secondary)
    saved = store.get(job)
    original, = saved['automatic_retakes']
    assert original[validation_field] and original['reasons']==['unstable_ending_observation']
    first = jobs.valid_clip(store,original['previous_clip'])
    assert first['sha256']==original['previous_pcm_sha256']
    store.db.close()
    store = Store(tmp_path/'state')
    result = pipeline.run(store,job,Path('/unused'),primary,second_model=secondary)
    final = store.get(job)
    unit, = [unit for unit in final['plan']['utterances'] if unit['text']==printed]
    assert jobs.quote_retake(final,unit)[1]==request_text
    if suffix:
        assert jobs.speech_text.actor_quote({**unit,'delivery_boundary':'incomplete'})==request_text
    else:
        assert not jobs.quote_retake({**final,'speech_text_revision':2},unit)
    assert not jobs.quote_retake({**final,'speech_text_revision':1},unit)
    voice = jobs.full_cast.effective_voice(final,unit)
    assert not jobs.quote_retake(final,unit,{**voice,'transcript':'Different conditioning words.'})
    assert not jobs.quote_retake(final,{**unit,'performance_candidate':{'recipe':'whisper'}})
    assert not jobs.speech_text.actor_quote({**unit,'text':'“He actually said ‘no.’”'})
    from audiobook.preview_compare import requests
    cases = list(requests(unit,voice,{'settings':{}},{'saved':{},'printed':{'markers':False}},job=final))
    assert [case[1] for case in cases]==[request_text,printed]
    assert [(text,seed) for text,seed in calls if text in (printed,request_text)]==[(printed,42),(request_text,43)]
    assert len(calls)==len(final['plan']['utterances'])+1
    audio = jobs.valid_take(store,final,unit,jobs.clip_key(unit,final))
    assert audio and audio['sha256']!=first['sha256']
    assert jobs.valid_clip(store,original['previous_clip'])==first
    assert result['status']==('ready' if confirms_replacement else 'needs_review')
    if confirms_replacement:
        publication = Path(result['output'])
        companion = loadjson(publication/'companion.json')
        assert companion['segments'][0]['text']==printed
        report = loadjson(publication/'report.json')
        assert report[report_field]==[
            {'utterance':unit['id'],'seed':43,'reasons':['unstable_ending_observation']}]
    else:
        check = loadjson(store.path(final)/f"qa-r{final['revision']}.json")
        checked, = [row for row in check['rows'] if row['utterance']==unit['id']]
        assert pipeline.qa.RETAKEN_ENDING_REVIEW in checked['flags']
