from copy import deepcopy

import numpy as np
import pytest

from audiobook import continued_dialogue, jobs
from audiobook.backend import validate_pcm
from audiobook.core import RATE, Store, digest
from audiobook.importers import inspect
from audiobook.planner import plan
from audiobook.pronunciation import words


def test_same_source_turn_can_cross_its_tag_and_keeps_other_takes_independent(tmp_path,monkeypatch):
    from audiobook import full_cast, quote_timing

    path = tmp_path/'speaker.md'
    path.write_text('“I could bring the lantern,” rejoined the matron with enthusiasm, '
                    '“and light the way down.”',encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    first,second,turn = next(continued_dialogue.source_turns(reading))
    tag = next(unit for unit in reading['utterances'] if unit['id']==turn['reporter'])
    assert turn['parts']==['I could bring the lantern,','and light the way down.']
    assert tag['text']=='rejoined the matron with enthusiasm,'
    changed = deepcopy(reading)
    next(unit for unit in changed['utterances'] if unit['id']==tag['id'])['cast']['reported_turns'] = []
    assert not list(continued_dialogue.source_turns(changed))
    secondary = deepcopy(reading)
    next(unit for unit in secondary['utterances'] if unit['id']==second['id'])['performance'] = {'directed':True}
    assert not list(continued_dialogue.source_turns(secondary))

    job = {'plan':reading,'backend':{},'continued_dialogue_contract':1}
    voice = {'reference_sha256':'a'*64,'transcript':'The lantern is by the window.'}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:voice)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    original = {unit['id']:jobs.clip_key(unit,job) for unit in reading['utterances']}
    continued_dialogue.bind(None,job)
    assert continued_dialogue.selection(job,first)['binding']==continued_dialogue.selection(job,second)['binding']
    assert all(jobs.clip_key(unit,job)!=original[unit['id']] for unit in (first,second))
    assert jobs.clip_key(tag,job)==original[tag['id']]
    assert not continued_dialogue.selection(job,{**second,'seed':43})


@pytest.mark.parametrize('quiet', [True,False])
def test_joined_speech_reuses_a_cut_checkpoint_and_keeps_all_original_samples(tmp_path,monkeypatch,quiet):
    from audiobook import quote_timing

    store = Store(tmp_path/'state')
    job = {'id':'0'*16,'continued_dialogue':{'observers':{'fluid':{},'models':['a','b']}}}
    store.path(job).mkdir()
    option = {'binding':'a'*64,'parts':['I could bring the lantern,','and light the way down.'],
              'turn':'attributed','reporter':'u2','side':0}
    # Short signals with a known silent interval between the two utterances.
    sound = np.int16(np.sin(np.arange(RATE*3//5)*.16)*5000).astype('<i2').tobytes()
    gap = bytes(RATE//5*2) if quiet else sound[:RATE//5*2]
    pcm,receipt = validate_pcm(sound+gap+sound, ' '.join(option['parts']))
    monkeypatch.setattr(quote_timing,'verified_models',lambda recipe:True)

    def timed(recipe,path,receipt,script,spellings):
        return [[{'word':word} for word in words(script)] for _ in recipe['models']]

    def fluid(recipe,path,receipt):
        script = option['parts'][int(path.name)] if path.name in ('0','1') else ' '.join(option['parts'])
        return [{'word':word,'first':(0.85 if index>=5 else .05*index),
                 'last':(0.85 if index>=5 else .11*index)}
                for index,word in enumerate(words(script))]

    monkeypatch.setattr(quote_timing,'timed_transcripts',timed)
    monkeypatch.setattr(quote_timing,'observe_fluid',fluid)
    attempts = []

    def synthesize(text,options):
        attempts.append((text,options))
        return pcm,receipt

    def interrupt(stage):
        if stage=='after_continued_dialogue_cut':
            raise InterruptedError

    monkeypatch.setattr(continued_dialogue,'fault',interrupt)
    with pytest.raises(InterruptedError):
        continued_dialogue.render(store,job,option,synthesize)
    first = continued_dialogue.render(store,job,option,synthesize)
    second = continued_dialogue.render(store,job,{**option,'side':1},synthesize)
    assert len(attempts)==1
    if quiet:
        assert first[0]+second[0]==pcm
        assert first[1]['continued_dialogue']['native_pcm_sha256']==digest(pcm)
        assert first[1]['continued_dialogue']['sample_range'][1]==second[1]['continued_dialogue']['sample_range'][0]
    else:
        assert first is second is None


def test_checked_word_alignment_can_retry_with_another_joint_seed(tmp_path,monkeypatch):
    from audiobook import quote_timing

    store = Store(tmp_path/'state')
    job = {'id':'1'*16,'continued_dialogue':{'observers':{}}}
    store.path(job).mkdir()
    option = {'binding':'b'*64,'parts':['I could bring the lantern,','and light the way down.'],
              'turn':'attributed','reporter':'u2','side':1,'revision':2}
    samples = RATE
    segment = (np.sin(np.arange(samples)*.16)*5000).astype('<i2').tobytes()
    pcm,receipt = validate_pcm(segment+segment)
    monkeypatch.setattr(quote_timing,'verified_models',lambda recipe:True)
    tried = []

    def synthesize(text,options):
        tried.append(options['seed'])
        return pcm,receipt

    def align(path,receipt,parts,recipe):
        found = {'sha256':receipt['sha256']}
        if path.name=='42':
            return {**found,'split':None,'reason':'unconfirmed_token_alignment'}
        return {**found,'split':RATE,'quiet':[RATE-1000,RATE+1000]}

    monkeypatch.setattr(continued_dialogue,'sound_parts',align)
    data,origin = continued_dialogue.render(store,job,option,synthesize)
    assert tried==[42,43] and data==segment
    assert origin['continued_dialogue']['revision']==2
    assert continued_dialogue.render(store,job,option,synthesize)[0]==segment
    assert tried==[42,43]
