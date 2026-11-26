"""An enacted reaction has its own actor, waveform and source evidence."""
from pathlib import Path

import pytest

from audiobook import jobs, performance
from audiobook.core import Store, digest, loadjson, writejson
from audiobook.full_cast import effective_voice
from audiobook.intake import inspect_source
from audiobook.planner import plan
from test_pdf_quote_flow import quote_pdf


OPENING = '"Keep it lit," Mira said. "Of course," Jon said.'
REACTION = 'Mira gave him a dry laugh and returned to the lamp.'
FOLLOWING = 'Jon chuckled. The door shut.'


def book(tmp_path, extension='txt', *paragraphs):
    source = tmp_path/f'Lantern.{extension}'
    if extension=='pdf':
        source.write_bytes(quote_pdf(*paragraphs,leading=34))
    else:
        source.write_text('\n\n'.join(paragraphs),encoding='utf-8')
    return source, inspect_source(source)


def backend():
    runtime,models,archives=performance.pinned_backends()
    return {'profile':'cpu-q8','runtime_revision':runtime,'runtime_platform':'linux_x86_64',
            'runtime_archive_sha256':archives['linux_x86_64'],'model_sha256':models['cpu-q8'],
            'settings':{'device':'cpu'}}


@pytest.mark.parametrize('extension',['txt','md','pdf'])
def test_ordinary_plan_keeps_two_sequential_reactions_with_their_actors(tmp_path,extension):
    source,doc=book(tmp_path,extension,OPENING,REACTION,FOLLOWING)
    store=Store(tmp_path/'state')
    writejson(store.root/'settings.json',backend())
    job=store.get(jobs.create(store,source,voice='cast:james-burke',policy={'full_cast':{}})['job'])
    readings=job['plan']['utterances']
    outputs=[(unit,readings[index-1]) for index,unit in enumerate(readings) if unit.get('reaction')]
    assert [(unit['cast']['label'],unit['reaction']['manner']) for unit,_ in outputs]==[
        ('Mira','dry'),('Jon','ordinary')]
    assert len(set(unit['id'] for unit in readings))==len(readings)
    for unit,parent in outputs:
        assert parent['cast']['speaker']=='narrator' and unit['reaction']['after']==parent['id']
        assert unit['text']=='' and unit['id']!=parent['id']
        text,options=performance.request(unit)
        assert text=='(laugh)' and 'No spoken words' in options['instruction']
        assert effective_voice(job,unit)==job['cast_voices'][unit['cast']['speaker']]
        evidence=unit['reaction']['source']
        block=next(b for b in doc.blocks if b.id==evidence['block'])
        assert digest(block.source[evidence['start']:evidence['end']].encode())==evidence['sha256']
    assert outputs[0][1]['text']==REACTION
    assert outputs[1][1]['text']=='Jon chuckled.'
    assert readings[-1]['text']=='The door shut.'
    assert ' '.join(u['text'] for u in readings if u['text'])==' '.join(
        u['text'] for u in plan(doc,{'full_cast':{}},rule_revision='faithful-37')['utterances'])


def test_negated_hypothetical_quoted_and_unowned_reactions_leave_words_intact(tmp_path):
    _,doc=book(tmp_path,'txt', OPENING,
        'Mira did not laugh. Mira wanted to laugh. Mira almost laughed. Mira had laughed yesterday.',
        'She gave a dry laugh. Mira remembered her laugh. Mira laughed yesterday. Mira laughed?',
        'Jon said, “I can prove it.\n\nMira gave him a dry laugh and returned to the lamp.\n\nThen the room went dark.”')
    plan_output=plan(doc,{'full_cast':{}})
    assert not any(unit.get('reactions_after') for unit in plan_output['utterances'])
    assert any('a dry laugh' in u['text'] for u in plan_output['utterances'])


def test_manner_applies_to_the_action_that_it_actually_modifies(tmp_path):
    _,doc=book(tmp_path,'txt',OPENING,
        'Mira laughed silently. Mira laughed, but only in her mind. '
        'Mira laughed dryly. Mira laughed and walked away silently.')
    planned=plan(doc,{'full_cast':{}})
    assert [(unit['text'].split('.')[-2].strip(),action['manner'])
            for unit in planned['utterances'] for action in unit.get('reactions_after',())]==[
        ('Mira laughed dryly','dry'),('Mira laughed and walked away silently','ordinary')]
    assert 'Mira laughed silently.' in ' '.join(unit['text'] for unit in planned['utterances'])


def test_named_actions_in_one_sentence_remain_ordered_and_uncertainty_stays_narrated(tmp_path):
    _,doc=book(tmp_path,'txt',OPENING,
        'Mira laughed and Jon chuckled. Mira shook her head and laughed softly. '
        'Jon laughed inwardly. Mira laughed because Jon’s story was funny yesterday. '
        'If Mira laughed, Jon gave a soft chuckle. Mira remembered how Jon chuckled. '
        'Mira turned to Jon and Jon chuckled. Jon laughed, but only in his head. '
        'Mira laughed or Jon chuckled; it was hard to tell. Mira laughed if the joke was good. '
        'Mira laughed and Jon pretended to chuckle.')
    projected=plan(doc,{'full_cast':{}})
    labels={role['id']:role['label'] for role in projected['full_cast']['roles']}
    blocks={block.id:block.source for block in doc.blocks}
    actions=[(labels[action['speaker']],action['manner'],
              blocks[action['source']['block']][action['source']['start']:action['source']['end']])
             for unit in projected['utterances'] for action in unit.get('reactions_after',())]
    assert actions==[
        ('Mira','ordinary','Mira laughed'),('Jon','ordinary','Jon chuckled'),
        ('Mira','soft','Mira shook her head and laughed softly'),
        ('Mira','ordinary','Mira laughed'),('Jon','ordinary','Jon chuckled'),
        ('Mira','ordinary','Mira laughed'),
    ]
    voices={role:{'reference_sha256':role,'transcript':'The bridge is clear.'} for role in labels}
    assert performance.bind(projected,backend(),voices['narrator'],voices=voices)
    ordered=[(index,unit) for index,unit in enumerate(projected['utterances']) if unit.get('reaction')]
    first,mira=ordered[0]
    second,jon=ordered[1]
    assert second==first+1 and (mira['cast']['label'],jon['cast']['label'])==('Mira','Jon')
    assert mira['reaction']['after']==jon['reaction']['after']==projected['utterances'][first-1]['id']
    controls=plan(doc,{'full_cast':{}},rule_revision='faithful-38')
    assert any(u.get('reactions_after') and 'laughed inwardly' in u['text'] for u in controls['utterances'])
    assert ' '.join(u['text'] for u in projected['utterances'] if u['text'])==' '.join(
        u['text'] for u in controls['utterances'] if u['text'])


def test_plain_mode_and_unsupported_backend_keep_narration(tmp_path):
    _,doc=book(tmp_path,'txt',OPENING,REACTION)
    flat=plan(doc,{'full_cast':{},'performance':'off'})
    assert not any(unit.get('reactions_after') for unit in flat['utterances'])
    primary=plan(doc,{'full_cast':{}})
    initial=[(u['text'],u['pause_samples']) for u in primary['utterances']]
    voices={role['id']:{'reference_sha256':role['id'],'transcript':'The bridge is clear.'}
            for role in primary['full_cast']['roles']}
    assert performance.bind(primary,{'profile':'external'},voices['narrator'],voices=voices)
    assert [(u['text'],u['pause_samples']) for u in primary['utterances']]==initial
    assert primary['performance']['cast_reactions']=={'planned':1,'active':0}


@pytest.mark.parametrize('observation', ['[laughing]','Heh heh heh.','Mm-hmm.','Ha, ha.'])
def test_vocalization_readings_do_not_license_extra_words(observation):
    event={'reaction':{'kind':'laugh'}}
    assert performance.lexical_observation(event,observation)==''
    text=observation+' Open the window.'
    assert performance.lexical_observation(event,text)==text


def test_reaction_cache_resume_export_and_retake_keep_the_spoken_pcm(tmp_path,monkeypatch):
    import numpy as np

    from audiobook.backend import validate_pcm
    from audiobook.core import RATE

    source,_=book(tmp_path,'txt',OPENING,REACTION)
    store=Store(tmp_path/'state')
    output=tmp_path/'books'
    output.mkdir()
    writejson(store.root/'settings.json',backend())
    job=store.get(jobs.create(store,source,voice='cast:james-burke',
                             output=output,policy={'full_cast':{}})['job'])
    job['audio_gate']=False
    store.save(job)
    calls=[]
    class Engine:
        def __init__(self,*args):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def speech(self,text,voice,seed=42,**kwargs):
            calls.append((text,voice['reference_sha256'],seed))
            data=(np.sin(np.arange(RATE*2)*(seed+178)*2*np.pi/RATE)*10000).astype('<i2').tobytes()
            return validate_pcm(data,text)
    monkeypatch.setattr(jobs,'Engine',Engine)
    reaction,=[unit for unit in job['plan']['utterances'] if unit.get('reaction')]
    key=jobs.clip_key(reaction,job)
    marker=RuntimeError('interrupted after committing the reaction waveform')
    def fault(point):
        if point=='after_clip_rename' and (store.root/'clips'/key).exists():
            raise marker
    with monkeypatch.context() as patch:
        patch.setattr(jobs,'fault',fault)
        with pytest.raises(RuntimeError,match='interrupted after committing'):
            jobs.render(store,job['id'])
    assert jobs.valid_clip(store,key)
    store.db.close()
    store=Store(tmp_path/'state')
    ready=jobs.render(store,job['id'])
    assert ready['status']=='ready'
    companion=loadjson(Path(ready['output'])/'companion.json')
    segments=companion['segments']
    heard,=[u for u in segments if u.get('reaction')]
    predecessor=segments[segments.index(heard)-1]
    assert heard['cast']['label']=='Mira' and heard['id']==reaction['id']
    assert predecessor['text']==REACTION and heard['start_sample']>=predecessor['end_sample']
    assert len([call for call in calls if call[0]=='(laugh)'])==1
    assert calls[-1]==('(laugh)',effective_voice(job,reaction)['reference_sha256'],42)
    before=store.get(job['id'])
    jobs.repair(store,job['id'],retake=reaction['id'])
    assert jobs.render(store,job['id'])['status']=='ready'
    after=store.get(job['id'])
    assert [(old,new) for uid,old in before['clips'].items()
            if (new:=after['clips'][uid])!=old]==[(key,after['clips'][reaction['id']])]
    assert calls[-1]==('(laugh)',effective_voice(job,reaction)['reference_sha256'],43)
