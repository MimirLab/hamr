"""Voice calibration, delivery relationships and source-owned automation."""
from copy import deepcopy

import numpy as np
import pytest

from audiobook import mastering, mastering_levels as control
from audiobook.core import RATE, key
from audiobook.mastering_continuity import render


def fixture(tmp_path, specifications, *, solo=False):
    units, levels, takes, receipts = [], [], [], []
    cache = {'speech_loudness': {}}
    for i,(speaker,lufs,recipe) in enumerate(specifications):
        uid = f'u{i}'
        unit = {'id':uid,'text':'A complete line.','cast':{'speaker':speaker,'kind':'dialogue'},'sources':['source']}
        if solo:
            unit.pop('cast')
        if recipe:
            unit['performance'] = {'recipe':recipe}
        units.append(unit)
        levels.append({'utterance':uid,'chapter':'one','scene':0,'samples':RATE,'active_samples':RATE,
                       'protection':'directed_or_possible_performance' if recipe else None})
        path = tmp_path/f'{uid}.pcm'
        path.write_bytes(np.full(RATE,1000,dtype='<i2').tobytes())
        takes.append((path,0))
        receipt = {'sha256':f'take{i}','samples':RATE}
        receipts.append(receipt)
        cache['speech_loudness'][key([control.SPEECH_METER,receipt['sha256'],0,RATE,RATE])] = {
            'integrated_lufs':lufs,'true_peak_dbtp':-40}
    job = {'voice':{'name':'narrator'},'cast_voices':{s:{'name':s} for s,_,_ in specifications},
           'plan':{'utterances':units}}
    return job,takes,receipts,levels,cache


def test_baseline_calibration_precedes_ordinary_take_and_delivery_adjustment(tmp_path):
    job,takes,receipts,levels,cache = fixture(tmp_path,[('narrator',-20,None),('narrator',-20,None),
        ('ada',-32,None),('ada',-22,None),('ada',-16,'whisper'),('narrator',-30,'forceful')])
    before = deepcopy((job,levels,cache))
    edits,report,_ = control.plan(job,takes,receipts,levels,{},cache)
    assert report['nominal_speech_lufs'] == -20
    assert edits['u2']['voice_calibration_db'] == 2
    assert edits['u2']['ordinary_correction_db'] == 8.5
    assert edits['u2']['gain_db'] == 10.5
    assert edits['u3']['gain_db'] == 2
    assert edits['u4']['voice_calibration_db'] == 2
    assert edits['u4']['gain_db'] == -8.5  # -16 → -24.5: audibly below ordinary -20.
    assert edits['u5']['gain_db'] == 11.5  # -30 → -18.5, independent of phonation.
    assert (job,levels,cache) == before


def test_measured_calibration_does_not_claim_to_come_from_a_published_book(tmp_path):
    job,takes,receipts,levels,cache=fixture(tmp_path,[('narrator',-20,None),('ada',-30,None)])
    edits,report,_=control.plan(job,takes,receipts,levels,{},cache)
    assert edits['u1']['voice_calibration_db']==10
    assert 'calibration_origin' not in report


def test_warm_measurements_do_not_request_repeated_checkpoint_writes(tmp_path):
    job,takes,receipts,levels,cache = fixture(tmp_path,[('narrator',-20,None)]*64)
    expected = control.plan(job,takes,receipts,levels,{},cache)
    def unchanged_checkpoint(_changes):
        pytest.fail('Reusing measured speech must not rewrite the aggregate cache.')
    assert control.plan(job,takes,receipts,levels,{},cache,
                        checkpoint=unchanged_checkpoint) == expected


def test_repaired_measurements_survive_checkpoint_interruption_and_resume(tmp_path, monkeypatch):
    from audiobook.core import loadjson, writejson

    job,takes,receipts,levels,cache = fixture(tmp_path,[('narrator',-20,None)]*64)
    expected = control.plan(job,takes,receipts,levels,{},cache)
    identities = [key([control.SPEECH_METER,receipts[i]['sha256'],0,RATE,RATE]) for i in (0,33)]
    for identity in identities:
        cache['speech_loudness'][identity] = {'integrated_lufs':'invalid','true_peak_dbtp':-40}
    measured = []
    def measure(path,first,last):
        measured.append(path.name)
        assert (first,last)==(0,RATE)
        return {'integrated_lufs':-20,'true_peak_dbtp':-40}
    monkeypatch.setattr(control,'observe_region',measure)
    checkpoint_file = tmp_path/'checkpoint.json'
    def interrupt(changes):
        writejson(checkpoint_file,changes)
        raise RuntimeError('Interrupted after a durable checkpoint')
    with pytest.raises(RuntimeError,match='durable checkpoint'):
        control.plan(job,takes,receipts,levels,{},cache,checkpoint=interrupt)
    saved = loadjson(checkpoint_file)
    assert measured==['u0.pcm']
    assert saved['speech_loudness'][identities[0]]['integrated_lufs']==-20
    assert saved['speech_loudness'][identities[1]]['integrated_lufs']=='invalid'
    checkpoints = []
    def persist(changes):
        writejson(checkpoint_file,changes)
        checkpoints.append(loadjson(checkpoint_file))
    resumed = control.plan(job,takes,receipts,levels,{},saved,checkpoint=persist)
    assert resumed==expected and measured==['u0.pcm','u33.pcm']
    assert len(checkpoints)==1 and checkpoints[0]==expected[2]


def test_repeated_outlier_cannot_outvote_independent_ordinary_readings(tmp_path):
    job,takes,receipts,levels,cache=fixture(tmp_path,[('narrator',-20,None),('ada',-33,None),
        ('ada',-34,None),('ada',-20,None),('ada',-20,None),('ada',-20,None)])
    for index in (4,5):
        receipts[index] = receipts[3]
        takes[index] = takes[3]
    edits,report,_=control.plan(job,takes,receipts,levels,{},cache)
    ada = next(voice for voice in report['voices'].values() if voice['voice']=='ada')
    assert ada['ordinary_takes']==3
    assert ada['lufs']==-33
    assert edits['u1']['gain_db']==13
    assert edits['u3']['gain_db']==edits['u4']['gain_db']==edits['u5']['gain_db']==1.5


@pytest.mark.parametrize('recipe',[None,'whisper'])
def test_continued_thought_uses_one_gain_across_a_narrator_insert(tmp_path, monkeypatch, recipe):
    job,takes,receipts,levels,cache = fixture(tmp_path,[('ada',-30,recipe),('narrator',-20,None),('ada',-18,recipe)])
    joint = {'native_pcm_sha256':'joint take','binding':'same request','native_samples':2*RATE}
    receipts[0]['continued_dialogue'] = {**joint,'sample_range':[0,RATE]}
    receipts[2]['continued_dialogue'] = {**joint,'sample_range':[RATE,2*RATE]}
    cache['speech_loudness'][key([control.SPEECH_METER,'take2',0,RATE,RATE])]['true_peak_dbtp']=-4
    def combined(chunks, samples, *, floating):
        assert floating and samples==2*RATE
        assert len(b''.join(chunks))==samples*4
        return {'integrated_lufs':-24,'true_peak_dbtp':-12}
    monkeypatch.setattr(control,'observe_chunks',combined)
    edits,report,observations = control.plan(job,takes,receipts,levels,{},cache)
    assert edits['u0']['gain_db']==edits['u2']['gain_db']==(1 if recipe is None else -0.5)
    assert edits['u1']['gain_db']==0 and 'continued_dialogue_level' not in edits['u1']
    assert [edits[uid]['input_speech_lufs'] for uid in ('u0','u2')]==[-30,-18]
    evidence = edits['u0']['continued_dialogue_level']
    assert edits['u2']['continued_dialogue_level']==evidence
    assert evidence['true_peak_dbtp']==-4
    if recipe is None:
        ada = next(voice for voice in report['voices'].values() if voice['voice']=='ada')
        assert ada['ordinary_takes']==1 and ada['lufs']==-24
    assert control.plan(job,takes,receipts,levels,{},observations)[0]==edits

    # A targeted retake no longer completes the original native performance.
    receipts[2].pop('continued_dialogue')
    edits,_,_ = control.plan(job,takes,receipts,levels,{},observations)
    assert all('continued_dialogue_level' not in edit for edit in edits.values())
    assert edits['u0']['gain_db']!=edits['u2']['gain_db']


def test_verified_reporting_can_establish_ordinary_level_without_a_standalone_take(tmp_path):
    job,takes,receipts,levels,cache=fixture(tmp_path,[('narrator',-21,'whisper')],solo=True)
    unit=job['plan']['utterances'][0]
    unit['text']='“Wait,” Ada whispered. The door shut.'
    edge={'before':0,'start':1000,'end':8500,'after':9000}
    receipts[0]['quote_timing']={'selected':'directed','decoder_attempt':{
        'pcm_sha256':receipts[0]['sha256'],'quote_edges_samples':[edge]}}
    for start,end,value in [(1000,8500,-28),(9000,RATE,-22)]:
        cache['speech_loudness'][key([control.SPEECH_METER,'take0',start,end,RATE])] = {
            'integrated_lufs':value,'true_peak_dbtp':-12}
    edits,report,_=control.plan(job,takes,receipts,levels,{},cache)
    assert report['nominal_speech_lufs']==-22
    assert edits['u0']['calibration_basis']=='ordinary_book_reporting'
    assert [r['gain_db'] for r in edits['u0']['gain_regions']]==[0,0]
    # The ramp was allowed to extend into a quiet margin that was trimmed.
    edits,report,_=control.plan(job,takes,receipts,levels,{'u0':{'trim_leading_samples':500}},cache)
    assert edits['u0']['gain_regions'][0]['before']==500
    edits,report,_=control.plan(job,takes,receipts,levels,{'u0':{'trim_leading_samples':1200}},cache)
    assert 'gain_regions' not in edits['u0']
    assert report['unresolved']==[{'utterance':'u0','reason':'mixed_delivery_scope_unverified'}]


@pytest.mark.parametrize('recipe',[None,'heading','technical'])
@pytest.mark.parametrize('protection',['source_structure','too_little_active_speech','directed_or_possible_performance'])
def test_boundary_protection_does_not_exclude_ordinary_speech_from_level_control(tmp_path,recipe,protection):
    job,takes,receipts,levels,cache=fixture(tmp_path,[('narrator',-20,None),('narrator',-20,None),
                                                  ('narrator',-32,recipe)])
    levels[2]['protection']=protection
    edits,_,_=control.plan(job,takes,receipts,levels,{},cache)
    assert edits['u2']['gain_db']==10.5
    # These are gain-only edits: structural pauses/line breaks are untouched.
    assert not any('pause' in field or 'trim' in field for field in edits['u2'])


def test_neutral_fallback_is_leveled_without_flattening_active_emotion_or_vocal_events(tmp_path):
    job,takes,receipts,levels,cache=fixture(tmp_path,[('narrator',-20,None),('narrator',-20,None),
        ('narrator',-32,None),('narrator',-32,'tearful'),('narrator',-32,'laugh')])
    job['plan']['utterances'][2].update(performance_candidate={'recipe':'tearful'},performance_state='neutral_fallback')
    levels[2]['protection']='directed_or_possible_performance'
    edits,_,_=control.plan(job,takes,receipts,levels,{},cache)
    assert edits['u2']['gain_db']==10.5
    assert edits['u3']['gain_db']==edits['u4']['gain_db']==0


@pytest.mark.parametrize('solo',[True,False])
@pytest.mark.parametrize('value,expected',[(-16,-8.5),(-26,0),(-40,13)])
def test_whisper_is_regulated_in_both_directions_for_solo_and_full_cast(tmp_path,solo,value,expected):
    job,takes,receipts,levels,cache = fixture(tmp_path,[('narrator',-20,None),('narrator',-20,None),
                                                               ('narrator',value,'whisper')],solo=solo)
    edits,report,_ = control.plan(job,takes,receipts,levels,{},cache)
    assert edits['u2']['gain_db'] == expected
    assert not report['unresolved']


def test_reference_estimate_for_a_role_without_an_ordinary_book_line(tmp_path,monkeypatch):
    from audiobook.core import filehash
    job,takes,receipts,levels,cache = fixture(tmp_path,[('narrator',-20,None),('ben',-30,'whisper')])
    reference = tmp_path/'reference.wav'
    reference.write_bytes(b'pinned reference identity; meter is isolated here')
    job['cast_voices']['ben'].update(reference=str(reference),reference_sha256=filehash(reference),transcript='Reference.')
    calls=[]
    def meter(path):
        calls.append(path)
        return {'integrated_lufs':-25,'true_peak_dbtp':-10}
    monkeypatch.setattr(mastering,'meter',meter)
    edits,report,observations = control.plan(job,takes,receipts,levels,{},cache)
    assert edits['u1']['voice_calibration_db'] == 5
    assert edits['u1']['calibration_basis'] == 'conditioning_reference_estimate'
    assert len(calls)==1
    control.plan(job,takes,receipts,levels,{},observations)
    assert len(calls)==1
    reference.write_bytes(b'changed bytes must not calibrate the voice')
    edits,_,_ = control.plan(job,takes,receipts,levels,{},observations)
    assert edits['u1']['calibration_basis']=='book_context_estimate'


def test_mixed_quote_gain_leaves_reporting_words_and_timing_untouched(tmp_path):
    job,takes,receipts,levels,cache = fixture(tmp_path,[('narrator',-20,None),('narrator',-20,None),
                                                               ('narrator',-18,'whisper')],solo=True)
    unit=job['plan']['utterances'][2]
    unit['text']='“Stay close,” Ben whispered.'
    edge={'before':0,'start':1000,'end':12000,'after':13000}
    receipts[2]['quote_timing']={'selected':'directed','decoder_attempt':{
        'pcm_sha256':receipts[2]['sha256'],'quote_edges_samples':[edge]}}
    cache['speech_loudness'][key([control.SPEECH_METER,'take2',1000,12000,RATE])] = {
        'integrated_lufs':-18,'true_peak_dbtp':-30}
    cache['speech_loudness'][key([control.SPEECH_METER,'take2',13000,RATE,RATE])] = {
        'integrated_lufs':-20,'true_peak_dbtp':-30}
    edits,report,_=control.plan(job,takes,receipts,levels,{},cache)
    assert not report['unresolved']
    assert edits['u2']['gain_db']==0
    assert edits['u2']['gain_regions'][0]['gain_db']==-6.5
    signal=np.frombuffer(b''.join(render([takes[2]],[unit],edits)),dtype='<f4')
    assert len(signal)==RATE
    assert np.allclose(signal[1000:12000],1000/32768*10**(-6.5/20))
    assert np.array_equal(signal[13000:],np.full(RATE-13000,1000/32768,dtype='<f4'))
    assert np.all(signal>0)  # Quiet phonemes are attenuated, never removed.
    receipts[2]['quote_timing']['decoder_attempt']['pcm_sha256']='different recording'
    edits,report,_=control.plan(job,takes,receipts,levels,{},cache)
    assert 'gain_regions' not in edits['u2']
    assert report['unresolved']==[{'utterance':'u2','reason':'mixed_delivery_scope_unverified'}]


def test_peak_headroom_and_gain_caps_report_unsatisfied_target(tmp_path):
    job,takes,receipts,levels,cache=fixture(tmp_path,[('narrator',-20,None),('narrator',-20,None),('ada',-50,None)])
    identity=key([control.SPEECH_METER,'take2',0,RATE,RATE])
    cache['speech_loudness'][identity]['true_peak_dbtp']=-8
    edits,_,_=control.plan(job,takes,receipts,levels,{},cache)
    assert edits['u2']['gain_db']==5
    assert edits['u2']['residual_gain_db']==25


def test_mixed_reporting_uses_its_own_peak_headroom(tmp_path):
    job,takes,receipts,levels,cache=fixture(tmp_path,[('narrator',-20,None),
        ('ada',-32,None),('ada',-30,'whisper')])
    unit=job['plan']['utterances'][2]
    unit.pop('cast')  # The same actor reads the quotation and reporting text.
    job['voice']={'name':'ada'}
    unit['text']='“Careful,” Ada whispered. The stair was broken.'
    edge={'before':0,'start':1000,'end':8500,'after':9000}
    receipts[2]['quote_timing']={'selected':'directed','decoder_attempt':{
        'pcm_sha256':'take2','quote_edges_samples':[edge]}}
    for start,end,lufs,peak in [(0,RATE,-30,-4),(1000,8500,-28,-4),(9000,RATE,-32,-26)]:
        cache['speech_loudness'][key([control.SPEECH_METER,'take2',start,end,RATE])] = {
            'integrated_lufs':lufs,'true_peak_dbtp':peak}
    calibration={'nominal_speech_lufs':-20,'voices':{
        key({'name':'ada'}):{'lufs':-32,'basis':'ordinary_book_speech'},
        key({'name':'narrator'}):{'lufs':-20,'basis':'ordinary_book_speech'}}}
    edits,_,_=control.plan(job,takes,receipts,levels,{},cache,calibration=calibration)
    edit=edits['u2']
    assert edit['gain_db']==1
    whisper,reporting=edit['gain_regions']
    assert whisper['gain_db']==0
    assert whisper['residual_gain_db']==2.5
    assert reporting['gain_db']==11
    assert reporting['residual_gain_db']==0


def test_gain_automation_is_invariant_to_the_one_second_stream_chunk(tmp_path):
    path=tmp_path/'stream.pcm'
    pcm=(np.sin(np.arange(RATE*3)*.05)*3000).astype('<i2')
    path.write_bytes(pcm.tobytes())
    region={'before':RATE-300,'start':RATE+100,'end':RATE*2-100,'after':RATE*2+300,'gain_db':-5}
    actual=np.frombuffer(b''.join(render([(path,0)],[{'id':'line'}],{'line':{'gain_regions':[region]}})),dtype='<f4')
    expected=pcm.astype('<f4')/32768
    from audiobook.mastering_continuity import _region_gain
    _region_gain(expected,0,[region])
    assert np.array_equal(actual,expected)


def test_short_speech_estimate_matches_a_longer_level_control_and_never_amplifies_silence(tmp_path):
    path=tmp_path/'speech.pcm'
    path.write_bytes((3000*np.sin(np.arange(RATE)*2*np.pi*311/RATE)).astype('<i2').tobytes())
    baseline=control.observe_region(path,0,RATE)['integrated_lufs']
    for length in (RATE//10,RATE//4):
        assert control.observe_region(path,0,length)['integrated_lufs']==pytest.approx(baseline,abs=.2)
    path.write_bytes(bytes(RATE*2))
    assert control.observe_region(path,0,RATE//10)['integrated_lufs'] is None


def test_batched_meter_matches_independent_regions_in_order(tmp_path):
    voice = tmp_path/'voice.pcm'
    quiet = tmp_path/'quiet.pcm'
    silent = tmp_path/'silent.pcm'
    t = np.arange(RATE*2) / RATE
    voice.write_bytes((8000*np.sin(t*2*np.pi*277)).astype('<i2').tobytes())
    quiet.write_bytes((1000*np.sin(t*2*np.pi*320)).astype('<i2').tobytes())
    silent.write_bytes(bytes(RATE*2))
    regions = [(voice,173,RATE+61), (quiet,37,RATE//8+17), (silent,51,RATE//3), (voice,203,2*RATE)]
    expected = [control.observe_region(*region) for region in regions]
    assert control.observe_regions(regions) == expected
    assert expected[0]['integrated_lufs'] > expected[1]['integrated_lufs']
    assert expected[2] == {'integrated_lufs':None,'true_peak_dbtp':None}


def test_interrupted_metering_reuses_checkpointed_observations(tmp_path,monkeypatch):
    job,takes,receipts,levels,_=fixture(tmp_path,[('narrator',-20,None)]*34)
    calls=[];saved=[]
    def observe(*args):
        calls.append(args)
        if len(calls)==33:
            raise KeyboardInterrupt
        return {'integrated_lufs':-20,'true_peak_dbtp':-10}
    monkeypatch.setattr(control,'observe_region',observe)
    monkeypatch.setattr(control,'observe_regions',lambda regions:[observe(*region) for region in regions])
    with pytest.raises(KeyboardInterrupt):
        control.plan(job,takes,receipts,levels,{}, {},checkpoint=lambda value:saved.append(deepcopy(value)))
    assert len(saved[-1]['speech_loudness'])==32
    calls.clear()
    control.plan(job,takes,receipts,levels,{},saved[-1])
    assert len(calls)==2


def test_unsupported_batched_meter_falls_back_and_stops_retrying(tmp_path,monkeypatch):
    job,takes,receipts,levels,_=fixture(tmp_path,[('narrator',-20,None)]*35)
    batch_calls = []
    single_calls = []
    def batch(regions):
        batch_calls.append(regions)
        raise control.Error('mastering_measure_failed','unsupported filter label')
    def single(*region):
        single_calls.append(region)
        return {'integrated_lufs':-20,'true_peak_dbtp':-10}
    monkeypatch.setattr(control,'observe_regions',batch)
    monkeypatch.setattr(control,'observe_region',single)
    _,_,observations = control.plan(job,takes,receipts,levels,{}, {})
    assert len(batch_calls)==1
    assert len(single_calls)==len(takes)==len(observations['speech_loudness'])


@pytest.mark.parametrize('region_gain',[-8,4])
def test_actual_aac_export_verifies_owned_region_level_and_detects_drift(tmp_path,region_gain):
    from audiobook.core import Error
    path=tmp_path/'accepted.pcm'
    signal=(3000*np.sin(np.arange(RATE*3)*2*np.pi*311/RATE)).astype('<i2')
    path.write_bytes(signal.tobytes())
    first,last=RATE,RATE*2
    observed=control.observe_region(path,first,last)
    edit={'gain_db':1,'input_speech_lufs':control.observe_region(path,0,len(signal))['integrated_lufs'],
          'gain_regions':[{'before':first-200,'start':first,'end':last,'after':last+200,
                           'gain_db':region_gain,'input_lufs':observed['integrated_lufs'],'kind':'delivery'}]}
    book=tmp_path/'book.m4b'
    mastering.run_audio(['ffmpeg','-v','error',*mastering.FLOAT_INPUT,'-af','volume=0.5dB',
                        '-c:a','aac','-b:a','96k',str(book)],render([(path,0)],[{'id':'u'}],{'u':edit}),
                       error_code='test_encode',message='AAC control encoding failed.')
    report=control.verify_decoded(book,[{'id':'u','start_sample':0,'end_sample':len(signal)}],{'u':edit},.5)
    assert abs(report['regions'][0]['deviation_lu'])<.25
    with pytest.raises(Error,match='during export'):
        control.verify_decoded(book,[{'id':'u','start_sample':0,'end_sample':len(signal)}],{'u':edit},3)


def test_consumer_preview_does_not_normalize_a_whisper_back_to_ordinary_volume(tmp_path):
    import wave
    from audiobook.backend import validate_pcm
    from audiobook.core import Store, filehash
    store=Store(tmp_path/'state')
    source=(3000*np.sin(np.arange(RATE)*2*np.pi*311/RATE)).astype('<i2').tobytes()
    reference=tmp_path/'reference.wav'
    with wave.open(str(reference),'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(RATE);wav.writeframes(source)
    original=filehash(reference)
    voice={'name':'Original voice','reference':str(reference),'reference_sha256':original,'transcript':'Reference.'}
    unit={'id':'u','text':'Stay close.','chapter':'One','sources':['body']}
    job={'id':'preview','voice':voice,'document':{'blocks':[{'id':'body','role':'body','locator':{}}]},
         'plan':{'utterances':[unit],'decisions':[]}}
    store.path(job).mkdir()
    levels=[]
    for name,pcm,performance in [('ordinary',source,None),('whisper',(np.frombuffer(source,dtype='<i2')*2).astype('<i2').tobytes(),{'recipe':'whisper'})]:
        chosen={**unit,**({'performance':performance} if performance else {})}
        _,receipt=validate_pcm(pcm)
        result=control.preview_wav(store,job,chosen,pcm,receipt,tmp_path/(name+'.wav'))
        levels.append(result['decoded']['integrated_lufs'])
        assert result['gain_reference']=='ordinary_voice_baseline'
    assert levels[0]==pytest.approx(-22,abs=.2)
    assert levels[1]<=levels[0]-4.3
    assert filehash(reference)==original


def test_an_all_whispered_book_keeps_its_offset_after_final_normalization(tmp_path):
    import wave
    from audiobook.backend import validate_pcm
    from audiobook.core import filehash
    source=(3000*np.sin(np.arange(RATE)*2*np.pi*311/RATE)).astype('<i2')
    reference=tmp_path/'normal-reference.wav'
    with wave.open(str(reference),'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(RATE);wav.writeframes(source.tobytes())
    path=tmp_path/'accepted.pcm'
    path.write_bytes((source*2).astype('<i2').tobytes())  # Deliberately too loud raw delivery.
    _,receipt=validate_pcm(path.read_bytes())
    unit={'id':'u','text':'Stay close.','performance':{'recipe':'whisper'}}
    job={'voice':{'name':'Original','reference':str(reference),'reference_sha256':filehash(reference),'transcript':'Reference.'},
         'plan':{'utterances':[unit]}}
    level={'utterance':'u','chapter':'one','scene':0,'samples':RATE,'active_samples':RATE,
           'protection':'directed_or_possible_performance'}
    takes=[(path,0)]
    edits,report,_=control.plan(job,takes,[receipt],[level],{}, {})
    reading=mastering.meter(chunks=render(takes,[unit],edits),pcm_input=mastering.FLOAT_INPUT)
    book=tmp_path/'whisper-book.m4b'
    def encode(gain):
        mastering.run_audio(['ffmpeg','-y','-v','error',*mastering.FLOAT_INPUT,'-af',f'volume={gain}dB',
                            '-c:a','aac','-b:a','96k',str(book)],render(takes,[unit],edits),
                           error_code='test_encode',message='AAC control encoding failed.')
    policy=report['policy']
    receipt=mastering.encode_checked(book,reading,{**mastering.BOOK,'max_boost_db':policy['programme_max_boost_db']},encode,
                                    gain_reference_lufs=report['nominal_speech_lufs'])
    assert receipt['gain_reference']=='ordinary_speech'
    assert receipt['input']==reading  # Actual measured input, not a fabricated reference reading.
    assert receipt['decoded']['integrated_lufs']==pytest.approx(-23.5,abs=.3)


@pytest.mark.parametrize('condition',['solo_loss','cancel','identical','different'])
def test_decode_detects_total_loss_of_measurable_speech(tmp_path,condition):
    from audiobook.cast_mix import GROUP
    from audiobook.core import Error

    def tone(hz):
        return (8000*np.sin(np.arange(RATE)*2*np.pi*hz/RATE)).astype('<i2')

    shared = condition!='solo_loss'
    signals = [tone(311),{'cancel':-tone(311),'identical':tone(311),'different':tone(457)}[condition]] if shared else [tone(311)]
    units,edits,takes = [],{},[]
    for i,signal in enumerate(signals):
        uid = str(i)
        path = tmp_path/(uid+'.pcm')
        path.write_bytes(signal.tobytes())
        units.append({'id':uid,'chapter':'One','start_sample':0,'end_sample':RATE,
                      **({GROUP:'reply'} if shared else {})})
        edits[uid] = {'gain_db':0,'input_speech_lufs':control.observe_region(path,0,RATE)['integrated_lufs']}
        takes.append((path,0))
    book = tmp_path/'book.m4b'
    mastering.run_audio(['ffmpeg','-v','error',*mastering.FLOAT_INPUT,'-c:a','aac','-b:a','96k',str(book)],
                        render(takes,units,edits) if shared else [bytes(4*RATE)],
                        error_code='test_encode',message='AAC control encoding failed.')
    if condition in ('cancel','solo_loss'):
        with pytest.raises(Error,match='silent'):
            control.verify_decoded(book,units,edits,0)
    else:
        region, = control.verify_decoded(book,units,edits,0,takes)['regions']
        assert region['members']==['0','1'] and region['decoded_lufs'] is not None
        assert region['mix_comparison']['result']==('consistent' if condition=='different' else 'inconclusive')


def test_decoded_three_way_reply_checks_each_offset_and_leaves_ambiguous_matches_open(tmp_path):
    from io import BytesIO
    from audiobook.cast_mix import GROUP
    from audiobook.core import Error
    from audiobook.mastering_shared import compare_contributors

    # Compose the reference independently of Hamr's mixer, with unequal
    # lengths, reverse onset order, a trim and a change in level.
    size = RATE+3000
    group,paths,edits,tracks = [],{},{},[]
    for uid,hz,start,end in [('A',253,600,size),('B',337,0,RATE),('C',419,1200,RATE//2)]:
        samples = (4000*np.sin(np.arange(end-start)*2*np.pi*hz/RATE)).astype('<i2')
        paths[uid] = tmp_path/uid
        paths[uid].write_bytes(bytes(200)+samples.tobytes())
        group.append({'id':uid,GROUP:'echo','start_sample':start,'end_sample':end})
        edits[uid] = {'trim_leading_samples':100,'gain_db':-6 if uid=='B' else 0}
        tracks.append(np.pad(samples*(10**(-6/20) if uid=='B' else 1.),(start,size-end)))

    def check(audio):
        return compare_contributors(BytesIO(audio.astype('<i2').tobytes()),group,paths,edits)['result']

    total = sum(tracks)
    assert check(total*.4)=='consistent'
    for row,track in zip(group,tracks):
        with pytest.raises(Error,match='Check '+row['id']) as missing:
            check(total-track)
        assert missing.value.code=='mastering_mix_missing'
    assert check(np.roll(total,23))=='inconclusive'
    edits['C']['gain_db'] = -40
    assert check(total-tracks[2])=='inconclusive'
