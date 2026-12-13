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


def source_action(block, text, speaker, kind, **direction):
    start = block.source.index(text)
    return {'source':{'block':block.id,'start':start,'end':start+len(text),
                      'sha256':digest(text.encode())},'speaker':speaker,'kind':kind,**direction}


@pytest.mark.parametrize(('description','kind','quality'),[
    ('Mira let out a long, slow sigh.','sigh','long, slow'),
    ('Mira let out a drawn-out sigh.','sigh','drawn-out'),
    ('Mira let out another choked gasp.','gasp','choked'),
    ('Mira let out a groan.','groan',None),
])
def test_described_named_vocal_action_keeps_its_actor_reporting_and_physical_direction(tmp_path,description,kind,quality):
    _,doc=book(tmp_path,'txt',OPENING,description)
    result=plan(doc,{'full_cast':{}})
    parent,action=next((u,a) for u in result['utterances'] for a in u.get('reactions_after',()))
    mira,=[r['id'] for r in result['full_cast']['roles'] if r['label']=='Mira']
    assert parent['cast']['speaker']=='narrator' and parent['text']==description
    assert action['speaker']==mira and action['kind']==kind
    assert action['execution_state']=='awaiting_qualification'
    if quality:
        assert quality in action['instruction'] and 'brief' not in action['instruction']
        qualifier,=action['source_qualifiers']
        part=qualifier['source'];text=doc.blocks[-1].source[part['start']:part['end']]
        assert text==quality and digest(text.encode())==part['sha256']
    prior=plan(doc,{'full_cast':{}},rule_revision='faithful-560')
    assert not any(u.get('reactions_after') for u in prior['utterances'])
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in prior['utterances']]
    voices={r['id']:{'reference_sha256':r['id'],'transcript':'The bridge is clear.'}
            for r in result['full_cast']['roles']}
    performance.bind(result,backend(),voices['narrator'],voices=voices)
    assert result['performance']['cast_reactions']=={'planned':1,'active':0}
    assert not any(u.get('reaction') for u in result['utterances'])


def test_described_scream_retains_simultaneous_intent_without_creating_spoken_words(tmp_path):
    source='Jon opened his mouth and let out a choked scream. A scream of agony and triumph all at once.'
    _,doc=book(tmp_path,'txt',OPENING,source)
    result=plan(doc,{'full_cast':{}})
    action,=[a for u in result['utterances'] for a in u.get('reactions_after',())]
    jon,=[r['id'] for r in result['full_cast']['roles'] if r['label']=='Jon']
    assert action['speaker']==jon and action['kind']=='scream'
    assert action['execution_state']=='awaiting_mapping'
    assert 'choked scream' in action['instruction'] and 'agony and triumph together' in action['instruction']
    intent,=[q for q in action['source_qualifiers'] if q['kind']=='expressive_intent']
    part=intent['source']
    assert source[part['start']:part['end']]=='agony and triumph' and intent['simultaneous']
    assert digest(source[part['start']:part['end']].encode())==part['sha256']
    context=action['context']
    assert source[context['start']:context['end']]==source
    narration=[u['text'] for u in result['utterances'] if doc.blocks[-1].id in u['sources']]
    assert ''.join(''.join(text.split()) for text in narration)==''.join(source.split())
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances']
               if doc.blocks[-1].id in u['sources'])


@pytest.mark.parametrize('source',[
    'Mira did not let out a sigh.',
    'Mira almost let out a groan.',
    'Mira let out a soundless scream.',
    'Mira let out a choked scream only in her mind.',
    'Mira let out a sigh yesterday.',
    'Someone let out a deep sigh.',
    '“Mira let out a sigh,” Jon read from the book.',
    'Mira let out a scream, “Wait!”',
])
def test_described_actions_abstain_on_unbound_silent_hypothetical_and_spoken_acts(tmp_path,source):
    _,doc=book(tmp_path,'txt',OPENING,source)
    assert not any(u.get('reactions_after') for u in plan(doc,{'full_cast':{}})['utterances'])


@pytest.mark.parametrize('continuation',[
    'A scream of joy came from Jon.',
    'A scream of pain or pleasure.',
    'A scream of triumph, not agony.',
    'A sigh of relief.',
])
def test_described_affect_does_not_borrow_another_actor_ambiguity_negation_or_another_action(tmp_path,continuation):
    _,doc=book(tmp_path,'txt',OPENING,'Mira let out a scream. '+continuation)
    result=plan(doc,{'full_cast':{}})
    action,=[a for u in result['utterances'] for a in u.get('reactions_after',())]
    assert 'source_qualifiers' not in action
    assert action['context']['end']==len('Mira let out a scream.')
    assert not any(word in action['instruction'] for word in ('joy','pain','pleasure','triumph','agony','relief'))


@pytest.mark.parametrize(('verb','kind'),[('screamed','scream'),('groaned','groan')])
def test_synthetic_candidate_preserves_source_and_actor_without_automatic_execution(tmp_path,verb,kind):
    from copy import deepcopy
    from audiobook.core import Error

    _,doc=book(tmp_path,'txt',OPENING,f'Mira {verb} in agony.')
    baseline=plan(doc,{'full_cast':{}})
    role,=[r['id'] for r in baseline['full_cast']['roles'] if r['label']=='Mira']
    entry=source_action(doc.blocks[-1],doc.blocks[-1].source,role,kind,
        instruction='An involuntary cry of extreme pain in the selected voice. No spoken words.',
        candidate_synthesis={'text':'GAHHHH','origin':'synthetic_nonlinguistic'})
    result=plan(doc,{'full_cast':{},'document':{'source_sha256':doc.source_sha256,
        'performance':{'vocal_reactions':[entry]}}})
    parent,action=next((u,a) for u in result['utterances'] for a in u.get('reactions_after',()))
    assert parent['cast']['speaker']=='narrator' and action['speaker']==role
    assert action['source']==entry['source'] and action['execution_state']=='candidate_unqualified'
    assert action['candidate_synthesis']['qualification']=='unqualified'
    assert 'qualification' not in entry['candidate_synthesis']
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in baseline['utterances']]
    voices={r['id']:{'reference_sha256':r['id'],'transcript':'The bridge is clear.'}
            for r in result['full_cast']['roles']}
    performance.bind(result,backend(),voices['narrator'],voices=voices)
    assert result['performance']['cast_reactions']=={'planned':1,'active':0}
    assert not any(u.get('reaction') for u in result['utterances'])
    preview={'id':'preview','text':'','cast':{'speaker':role},'reaction':action,'seed':73}
    saved=deepcopy(preview)
    reference=voices[role]
    job={'voice':voices['narrator'],'cast_voices':voices}
    assert effective_voice(job,preview) is reference
    assert performance.request(preview,candidate=True)==('GAHHHH',{
        'seed':73,'instruction':entry['instruction'],'cfg_scale':1})
    assert preview==saved and effective_voice(job,preview) is reference
    with pytest.raises(Error,match='explicit candidate preview'):
        performance.request(preview)
    first=performance.request_identity(preview,candidate=True)
    other=deepcopy(preview)
    other['reaction']['candidate_synthesis']['text']='AAAHHH'
    assert performance.request_identity(other,candidate=True)!=first
    assert performance.lexical_observation(preview,'Open the door.')=='Open the door.'


def test_speech_through_pain_remains_distinct_from_a_synthetic_pain_cry(tmp_path):
    from audiobook.core import Error

    _,doc=book(tmp_path,'txt',OPENING,'“Stay with me,” Mira said.','Mira screamed in agony.')
    baseline=plan(doc,{'full_cast':{}})
    speech=next(u for u in baseline['utterances'] if u['text']=='“Stay with me,”')
    role=speech['cast']['speaker']
    entry=source_action(doc.blocks[-1],doc.blocks[-1].source,role,'scream',
        instruction='A raw wordless cry of agony.',
        candidate_synthesis={'text':'GAHHHH','origin':'synthetic_nonlinguistic'})
    policy={'full_cast':{},'document':{'source_sha256':doc.source_sha256,'performance':{
        'vocal_reactions':[entry],'passage_instructions':{
            doc.blocks[1].id:{'text':speech['text'],'instruction':'Speak these exact words through pain.'},
            doc.blocks[-1].id:{'text':doc.blocks[-1].source,'instruction':'Narrate the sudden agony with restraint.'}}}}}
    result=plan(doc,policy)
    voices={r['id']:{'reference_sha256':r['id'],'transcript':'The bridge is clear.'}
            for r in result['full_cast']['roles']}
    performance.bind(result,backend(),voices['narrator'],voices=voices)
    spoken=next(u for u in result['utterances'] if u['text']==speech['text'])
    report=next(u for u in result['utterances'] if u['text']==doc.blocks[-1].source)
    assert performance.request(spoken)[0]==speech['text'] and spoken['cast']['speaker']==role
    assert performance.request(spoken)[1]['instruction']=='Speak these exact words through pain.'
    assert report['cast']['speaker']=='narrator'
    assert performance.request(report)[1]['instruction']=='Narrate the sudden agony with restraint.'
    assert 'GAHHHH' not in ''.join(u['text'] for u in result['utterances'])
    with pytest.raises(Error,match='separate vocal actions'):
        performance.request(spoken,candidate=True)


@pytest.mark.parametrize('proposal',[
    {'text':'','origin':'synthetic_nonlinguistic'},
    {'text':'GAHHHH','origin':'book_text'},
    {'text':'GAHHHH','origin':'synthetic_nonlinguistic','qualification':'qualified'},
    {'text':'GAHHHH','origin':'synthetic_nonlinguistic','speaker':'another actor'},
])
def test_synthetic_candidates_cannot_claim_book_origin_qualification_or_a_different_actor(tmp_path,proposal):
    from audiobook.core import Error

    _,doc=book(tmp_path,'txt',OPENING,'Mira screamed.')
    role,=[r['id'] for r in plan(doc,{'full_cast':{}})['full_cast']['roles'] if r['label']=='Mira']
    entry=source_action(doc.blocks[-1],doc.blocks[-1].source,role,'scream',
                        instruction='A wordless cry.',candidate_synthesis=proposal)
    with pytest.raises(Error) as caught:
        plan(doc,{'full_cast':{},'document':{'source_sha256':doc.source_sha256,
             'performance':{'vocal_reactions':[entry]}}})
    assert caught.value.code=='performance_policy'


def test_synthetic_candidate_requires_a_direction_and_an_explicit_proposal(tmp_path):
    from audiobook.core import Error

    _,doc=book(tmp_path,'txt',OPENING,'Mira screamed.')
    role,=[r['id'] for r in plan(doc,{'full_cast':{}})['full_cast']['roles'] if r['label']=='Mira']
    entry=source_action(doc.blocks[-1],doc.blocks[-1].source,role,'scream',
        candidate_synthesis={'text':'GAHHHH','origin':'synthetic_nonlinguistic'})
    with pytest.raises(Error,match='explicit performance instruction'):
        plan(doc,{'full_cast':{},'document':{'source_sha256':doc.source_sha256,
             'performance':{'vocal_reactions':[entry]}}})
    with pytest.raises(Error,match='no synthetic candidate'):
        performance.request({'text':'','reaction':{'kind':'laugh','instruction':'A dry laugh.'}},candidate=True)


def test_named_wordless_actions_preserve_narrator_words_and_event_owners(tmp_path):
    source,doc=book(tmp_path,'txt',OPENING,
        'Mira sobbed softly. Jon gasped. Mira groaned in pain. Jon sighed with relief.')
    store=Store(tmp_path/'state')
    writejson(store.root/'settings.json',backend())
    job=store.get(jobs.create(store,source,voice='cast:james-burke',policy={'full_cast':{}})['job'])
    units=job['plan']['utterances']
    assert not any(u.get('reaction') for u in units)
    assert job['plan']['performance']['cast_reactions']=={'planned':4,'active':0}
    labels={r['id']:r['label'] for r in job['plan']['full_cast']['roles']}
    reactions=[{'text':'','cast':{'speaker':a['speaker'],'label':labels[a['speaker']]},
                'reaction':{**a,'after':u['id']}}
               for u in units for a in u.get('reactions_after',())]
    assert [(u['cast']['label'],u['reaction']['kind']) for u in reactions]==[
        ('Mira','sob'),('Jon','gasp'),('Mira','groan'),('Jon','sigh')]
    for take in reactions:
        action=take['reaction']
        assert action['execution_state']=='awaiting_qualification'
        parent=next(u for u in units if u['id']==action['after'])
        assert parent['cast']['speaker']=='narrator'
        assert take['text']=='' and performance.request(take)[0]==f'({action["kind"]})'
        assert effective_voice(job,take)==job['cast_voices'][take['cast']['speaker']]
        context=action['context']
        block=next(b for b in doc.blocks if b.id==context['block'])
        assert digest(block.source[context['start']:context['end']].encode())==context['sha256']
    groan=next(u for u in reactions if u['reaction']['kind']=='groan')
    context=groan['reaction']['context']
    assert 'in pain' in doc.blocks[-1].source[context['start']:context['end']]
    previous=plan(doc,{'full_cast':{}},rule_revision='faithful-557')
    assert [(word,u['cast']['speaker']) for u in units for word in u['text'].split()]==[
        (word,u['cast']['speaker']) for u in previous['utterances'] for word in u['text'].split()]
    assert not any(u.get('reactions_after') for u in previous['utterances'])


def test_reviewed_pronoun_actions_keep_emotion_performer_and_narrator_direction_independent(tmp_path):
    _,doc=book(tmp_path,'txt',OPENING,
        'Mira held the splintered hand.','She groaned in pain.',
        'Jon settled into the warm bath.','He groaned with pleasure.')
    default=plan(doc,{'full_cast':{}})
    assert not any(u.get('reactions_after') for u in default['utterances'])
    roles={r['label']:r['id'] for r in default['full_cast']['roles']}
    entries=[source_action(doc.blocks[2],'She groaned in pain.',roles['Mira'],'groan',
                           instruction='A brief involuntary groan of pain. No spoken words.'),
             source_action(doc.blocks[4],'He groaned with pleasure.',roles['Jon'],'groan',
                           instruction='A quiet, relaxed groan of pleasure. No spoken words.')]
    narrator=next(u for u in default['utterances'] if u['text']=='She groaned in pain.')
    policy={'full_cast':{},'document':{'source_sha256':doc.source_sha256,'performance':{
        'vocal_reactions':entries,
        'passage_instructions':{doc.blocks[2].id:{'text':narrator['text'],
            'instruction':'Narrate the sudden pain with restrained concern.'}},
    }}}
    result=plan(doc,policy)
    voices={r['id']:{'reference_sha256':r['id'],'transcript':'The bridge is clear.'}
            for r in result['full_cast']['roles']}
    performance.bind(result,backend(),voices['narrator'],voices=voices)
    assert not any(u.get('reaction') for u in result['utterances'])
    assert result['performance']['cast_reactions']=={'planned':2,'active':0}
    reactions=[{'text':'','cast':{'speaker':a['speaker']},'reaction':{**a,'after':u['id']}}
               for u in result['utterances'] for a in u.get('reactions_after',())]
    assert [u['cast']['speaker'] for u in reactions]==[roles['Mira'],roles['Jon']]
    assert [performance.request(u)[1]['instruction'] for u in reactions]==[r['instruction'] for r in entries]
    parent=next(u for u in result['utterances'] if u['id']==reactions[0]['reaction']['after'])
    assert parent['cast']['speaker']=='narrator'
    assert performance.request(parent)[1]['instruction']=='Narrate the sudden pain with restrained concern.'
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances'] if u['text']]==[
        (u['text'],u['cast']['speaker']) for u in default['utterances']]
    policy['performance']='off'
    assert not any(u.get('reactions_after') for u in plan(doc,policy)['utterances'])


def test_nonvocal_figures_negation_recollection_and_ambiguous_cries_do_not_invent_events(tmp_path):
    _,doc=book(tmp_path,'txt',OPENING,
        'Mira did not sob. Jon almost gasped. Mira could have groaned. Jon sobbed silently. '
        'Mira sobbed yesterday. Mira remembered how Jon sobbed. If Jon groaned, Mira would leave. '
        'Mira groaned or Jon gasped; no one knew. The wind groaned. She sobbed. '
        'Mira cried, “Look out!” Mira was in pain but made no sound. '
        'Mira screamed at herself. Mira roared in her head.')
    assert not any(u.get('reactions_after') for u in plan(doc,{'full_cast':{}})['utterances'])


def test_source_action_is_captured_without_borrowing_a_different_execution_marker(tmp_path):
    _,doc=book(tmp_path,'txt',OPENING,'Mira roared in pain.',
               'Jon hissed. Mira roared, “Get out!”')
    result=plan(doc,{'full_cast':{}})
    actions=[row for u in result['utterances'] for row in u.get('reactions_after',())]
    labels={r['id']:r['label'] for r in result['full_cast']['roles']}
    assert [(labels[a['speaker']],a['kind']) for a in actions]==[('Mira','roar'),('Jon','hiss')]
    assert all(a['execution_state']=='awaiting_mapping' and 'marker' not in a for a in actions)
    voices={role:{'reference_sha256':role,'transcript':'The bridge is clear.'} for role in labels}
    performance.bind(result,backend(),voices['narrator'],voices=voices)
    assert not any(u.get('reaction') for u in result['utterances'])
    assert result['performance']['cast_reactions']=={'planned':2,'active':0}
    assert any(u['text']=='Mira roared in pain.' and u['cast']['speaker']=='narrator'
               for u in result['utterances'])


def test_named_creature_style_sounds_preserve_the_actor_and_quoted_speech_controls(tmp_path):
    _,doc=book(tmp_path,'txt',OPENING,
        'Mira bellowed. Jon howled. Mira grunted. Jon growled. Mira screeched.',
        'Mira howled, “Help me!” Jon bellowed inwardly. Mira almost howled. '
        'Jon grunted silently. Mira growled in a dream.')
    result=plan(doc,{'full_cast':{}})
    labels={r['id']:r['label'] for r in result['full_cast']['roles']}
    actions=[a for u in result['utterances'] for a in u.get('reactions_after',())]
    assert [(labels[a['speaker']],a['kind']) for a in actions]==[
        ('Mira','bellow'),('Jon','howl'),('Mira','grunt'),('Jon','growl'),('Mira','screech')]
    assert all(a['execution_state']=='awaiting_mapping' for a in actions)


def test_reviewed_semantic_event_name_is_independent_of_renderer_markers(tmp_path):
    _,doc=book(tmp_path,'txt',OPENING,'Mira made a wavering sound.')
    baseline=plan(doc,{'full_cast':{}})
    role,=[r['id'] for r in baseline['full_cast']['roles'] if r['label']=='Mira']
    entry=source_action(doc.blocks[-1],doc.blocks[-1].source,role,'spectral_wail',
                        instruction='A resonant, wordless wail in the selected voice.')
    result=plan(doc,{'full_cast':{},'document':{'source_sha256':doc.source_sha256,
                         'performance':{'vocal_reactions':[entry]}}})
    parent,action=next((u,a) for u in result['utterances'] for a in u.get('reactions_after',()))
    assert parent['cast']['speaker']=='narrator' and action['speaker']==role
    assert action['kind']=='spectral_wail' and action['execution_state']=='awaiting_mapping'
    assert 'marker' not in action and action['source']==entry['source']
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in baseline['utterances']]


def test_reviewed_action_retains_independent_actor_witness_and_rejects_stale_evidence(tmp_path):
    from audiobook.core import Error

    _,doc=book(tmp_path,'txt',OPENING,'Mira lifted the box.','She whimpered.')
    roles={r['label']:r['id'] for r in plan(doc,{'full_cast':{}})['full_cast']['roles']}
    witness=source_action(doc.blocks[1],doc.blocks[1].source,roles['Mira'],'whimper')['source']
    action=source_action(doc.blocks[2],'She whimpered.',roles['Mira'],'whimper',witnesses=[witness])
    policy={'full_cast':{},'document':{'source_sha256':doc.source_sha256,
        'performance':{'vocal_reactions':[action]}}}
    result=plan(doc,policy)
    planned,=[a for u in result['utterances'] for a in u.get('reactions_after',())]
    assert planned['witnesses']==[witness] and planned['speaker']==roles['Mira']
    witness['sha256']='0'*64
    with pytest.raises(Error,match='witness no longer matches'):
        plan(doc,policy)


@pytest.mark.parametrize('fault',['source','speaker','kind','duplicate','quote','cast_scope'])
def test_reviewed_actions_reject_stale_unowned_or_unprojectable_ranges(tmp_path,fault):
    from audiobook.core import Error

    _,doc=book(tmp_path,'txt',OPENING,'She sobbed.','“Stay here,” Mira said.')
    roles={r['label']:r['id'] for r in plan(doc,{'full_cast':{}})['full_cast']['roles']}
    action=source_action(doc.blocks[1],'She sobbed.',roles['Mira'],'sob')
    entries=[action]
    if fault=='source': action['source']['sha256']='0'*64
    if fault=='speaker': action['speaker']='unknown'
    if fault=='kind': action['kind']='new event?'
    if fault=='duplicate': entries.append(dict(action))
    if fault in ('quote','cast_scope'):
        entries[:]=[source_action(doc.blocks[-1],'“Stay here,”' if fault=='quote' else 'Mira said.',roles['Mira'],'sob')]
    policy={'full_cast':{},'document':{'source_sha256':doc.source_sha256,
        'performance':{'vocal_reactions':entries}}}
    if fault=='cast_scope':
        # This interval is deliberately assigned to Mira; a wordless action
        # cannot silently disappear when its supposed report is spoken dialogue.
        anchor=entries[0]['source']
        policy['full_cast'].update(source_sha256=doc.source_sha256,spans=[{
            **{field:anchor[field] for field in ('block','start','end')},
            'speaker':roles['Mira'],'expected_source_sha256':anchor['sha256'],
            'reviewed':True,'reason':'Fixture checks a report assigned to a character.'}])
    with pytest.raises(Error) as caught:
        plan(doc,policy)
    assert caught.value.code==('performance_reaction_scope' if fault=='cast_scope' else 'performance_policy')


def test_nonlaugh_observation_keeps_extra_words_and_distinct_event_kinds():
    from audiobook.cast_reactions import shared_speech

    event={'reaction':{'kind':'sob'}}
    assert performance.lexical_observation(event,'[sobbing]')==''
    assert performance.lexical_observation(event,'(sobbing)')==''
    for text in ('[laughing]','[sobbing] Open the window.','Open the window.'):
        assert performance.lexical_observation(event,text)==text
    assert shared_speech('[sobbing]','[sobbing]','sob')==[]
    assert shared_speech('Open the window.','Open the window.','sob')==['open','the','window']
    legacy={'text':'','reaction':{'kind':'laugh','instruction':'A dry laugh.','revision':1}}
    assert performance.request(legacy)[0]=='(laugh)'
    assert performance.request_identity(legacy)=={'reaction':'laugh','instruction':'A dry laugh.','revision':1}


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


def test_shared_reactions_preserve_explicit_sequence_and_old_plan(tmp_path):
    from audiobook.cast_mix import GROUP

    together = 'Mira gave him a dry laugh and Jon chuckled.'
    joint = 'Mira and Jon both laughed softly.'
    _,doc=book(tmp_path,'txt',OPENING,together,joint,
        'Mira laughed and then Jon chuckled. Mira laughed and Jon chuckled a moment later.')
    current=plan(doc,{'full_cast':{}})
    older=plan(doc,{'full_cast':{}},rule_revision='faithful-50')
    grouped={unit['text']:unit['reactions_after'] for unit in current['utterances'] if unit.get('reactions_after')}
    for line in (together,joint):
        left,right=grouped[line]
        assert left[GROUP]==right[GROUP] and left['speaker']!=right['speaker']
    for line,actions in grouped.items():
        if line not in (together,joint):
            assert not any(GROUP in action for action in actions)
    assert all(GROUP not in action for unit in older['utterances'] for action in unit.get('reactions_after',()))
    assert '\n'.join(u['text'] for u in older['utterances'])=='\n'.join(u['text'] for u in current['utterances'])


@pytest.mark.parametrize('mode',['natural','off'])
def test_simultaneous_export_aligns_voices_and_keeps_longer_tail(tmp_path,monkeypatch,mode):
    import numpy as np
    from audiobook.backend import validate_pcm
    from audiobook.cast_mix import GROUP
    from audiobook.core import RATE

    source,doc=book(tmp_path,'md','# Arrival',OPENING,'Mira laughed and Jon chuckled.',
                   '# Departure','The lamp was still burning.')
    store=Store(tmp_path/'state')
    writejson(store.root/'settings.json',backend())
    voices={'Mira':'cast:peggy-hill','Jon':'cast:hal-9000'}
    roles={role['id']:voices[role['label']] for role in plan(doc,{'full_cast':{}})['full_cast']['roles']
           if role['label'] in voices}
    job=store.get(jobs.create(store,source,voice='cast:james-burke',output=tmp_path,
                             policy={'full_cast':{'roles':roles}},mastering_mode=mode)['job'])
    job['audio_gate']=False
    store.save(job)
    mira,jon=[unit for unit in job['plan']['utterances'] if unit.get('reaction')]
    assert mira[GROUP]==jon[GROUP]
    mira_ref=effective_voice(job,mira)['reference_sha256']
    calls=[]

    class Engine:
        def __init__(self,*args): pass
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def speech(self,text,voice,seed=42,**kwargs):
            reference=voice['reference_sha256']
            calls.append((text,reference,seed))
            padding,duration,pitch=(1200,16800,300) if reference==mira_ref else (6600,28800,460)
            samples=(np.sin(np.arange(duration)*pitch*2*np.pi/RATE)*10000).astype('<i2')
            return validate_pcm(bytes(padding*2)+samples.tobytes()+bytes(RATE//5),text)

    monkeypatch.setattr(jobs,'Engine',Engine)
    result=jobs.render(store,job['id'])
    companion=loadjson(Path(result['output'])/'companion.json')
    mix=[row for row in companion['segments'] if GROUP in row]
    left,right=mix
    assert left['start_sample']==right['start_sample']
    assert left['audible_onset_sample']==right['audible_onset_sample']
    assert left['take_start_sample']+5400==right['take_start_sample']
    assert left['end_sample']<right['end_sample']
    pause=right['pause_samples']
    assert companion['chapters'][1]['start_sample']==right['end_sample']+pause
    assert len([call for call in calls if call[0]=='(laugh)'])==2

    before=store.get(job['id'])
    jobs.repair(store,job['id'],retake=mira['id'])
    assert jobs.render(store,job['id'])['status']=='ready'
    after=store.get(job['id'])
    assert [uid for uid,clip in before['clips'].items() if after['clips'][uid]!=clip]==[mira['id']]
    assert calls[-1]==('(laugh)',mira_ref,43)


@pytest.mark.parametrize('observation', ['[laughing]','Heh heh heh.','Mm-hmm.','Ha, ha.','hahahaha'])
def test_vocalization_readings_do_not_license_extra_words(observation):
    event={'reaction':{'kind':'laugh'}}
    assert performance.lexical_observation(event,observation)==''
    text=observation+' Open the window.'
    assert performance.lexical_observation(event,text)==text


def test_reaction_cache_resume_export_and_retake_keep_the_spoken_pcm(tmp_path,monkeypatch):
    import numpy as np

    from audiobook.backend import validate_pcm
    from audiobook.core import RATE

    source,doc=book(tmp_path,'txt',OPENING,REACTION)
    # This exercises waveform recovery with explicitly selected actors;
    # automatic casting requires a separately prepared character design.
    voices={role['id']:'narrator' for role in plan(doc,{'full_cast':{}})['full_cast']['roles']
            if role['id']!='narrator'}
    store=Store(tmp_path/'state')
    output=tmp_path/'books'
    output.mkdir()
    writejson(store.root/'settings.json',backend())
    job=store.get(jobs.create(store,source,voice='cast:james-burke',
                             output=output,policy={'full_cast':{'roles':voices}})['job'])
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


@pytest.mark.parametrize('outcome', ['recovered','omitted','uncertain'])
def test_pipeline_recovers_real_word_disagreement_without_replacing_source_speech(tmp_path,monkeypatch,outcome):
    import numpy as np

    from audiobook import pipeline
    from audiobook.backend import validate_pcm
    from audiobook.core import RATE

    source,_=book(tmp_path,'txt',OPENING,'Mira gave him a dry laugh and Jon chuckled.','The lamp went out.')
    store=Store(tmp_path/'state')
    writejson(store.root/'settings.json',backend())
    cast = plan(inspect_source(source),{'full_cast':{}})['full_cast']
    voices = {role['id']:'narrator' for role in cast['roles'] if role['id']!='narrator'}
    job=store.get(jobs.create(store,source,voice='cast:james-burke',output=tmp_path,
                             policy={'full_cast':{'roles':voices}})['job'])
    mira,jon=[u for u in job['plan']['utterances'] if u.get('reaction')]
    spoken={u['id']:jobs.clip_key(u,job) for u in job['plan']['utterances'] if not u.get('reaction')}
    original_ending={field:jon[field] for field in ('cadence','pause_samples','authored_pause_samples') if field in jon}
    calls=[]
    class Engine:
        def __init__(self,*args):pass
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def speech(self,text,voice,seed=42,**kwargs):
            calls.append((text,voice['reference_sha256'],seed))
            data=(np.sin(np.arange(RATE*2)*(301+seed)*2*np.pi/RATE)*10000).astype('<i2').tobytes()
            return validate_pcm(data,text)

    def observer_identity(python,model,*args):
        return {'model_files':{'model.bin':str(model)}}

    def observe(store,job,utterances,python,model):
        rows=[]
        for unit in utterances:
            take=jobs.valid_clip(store,jobs.clip_key(unit,job))
            text=unit['text']
            if unit.get('reaction'):
                seed=unit.get('seed',42)
                bad=unit['cast']['label']=='Jon' and seed<45 and (outcome!='recovered' or seed==42)
                if bad:
                    text='Dang, my Froben.' if model.name=='primary' else (
                        'Dang my frobin.' if outcome!='uncertain' else 'Who is that?')
                else:
                    text='hahahaha' if model.name=='primary' else 'Ha ha.'
            rows.append({'utterance':unit['id'],'text':text,'segments':[], 'timing_kind':'unavailable',
                         'audio_seconds':take['seconds'],'audio_samples':take['samples'],'pcm_sha256':take['sha256']})
        return rows,observer_identity(python,model),{}

    monkeypatch.setattr(jobs,'Engine',Engine)
    monkeypatch.setattr(pipeline.qa_cache,'observe',observe)
    monkeypatch.setattr(pipeline.qa_cache,'observer_identity',observer_identity)
    args=(store,job['id'],Path('/python'),Path('/primary'),Path('/secondary'))
    if outcome=='omitted':
        def fault(point):
            if point=='after_reaction_omission_commit':
                raise KeyboardInterrupt
        with monkeypatch.context() as interrupt:
            interrupt.setattr(pipeline,'fault',fault)
            with pytest.raises(KeyboardInterrupt):
                pipeline.run(*args)
        stopped=store.get(job['id'])
        assert len(stopped['automatic_retakes'])==2 and stopped['reaction_omissions'][0]['unit']['id']==jon['id']
        assert not jobs.final_path(stopped).exists()
        calls.clear()
    result=pipeline.run(*args)
    current=store.get(job['id'])
    assert all(current['clips'][uid]==key for uid,key in spoken.items())
    history=current['automatic_retakes']
    assert result['status']=='ready'
    publication=Path(result['output'])
    companion=loadjson(publication/'companion.json')
    reactions=[u['cast']['label'] for u in companion['segments'] if u.get('reaction')]
    if outcome=='uncertain':
        assert not history and not current.get('reaction_omissions') and not current.get('audio_acceptances')
        assert reactions==['Mira','Jon'] and 'reaction_omissions' not in companion
        assert result['metrics']['semantic_qa']=='checked_with_alerts'
        alert, = current['audio_review']
        assert alert['utterance']==jon['id'] and alert['clip_key']==jobs.clip_key(jon,job)
        assert alert['pcm_sha256']==jobs.valid_clip(store,alert['clip_key'])['sha256']
        assert jobs.verify_publication(publication,current)
        return
    assert len(history)==(2 if outcome=='omitted' else 1)
    assert all(row['reaction_disagreement']['matched_words']==['dang','my'] and row['utterance']==jon['id']
               for row in history)
    if outcome=='recovered':
        assert reactions==['Mira','Jon'] and 'reaction_omissions' not in companion
        return
    assert not calls and reactions==['Mira']
    assert companion['reaction_omissions']==result['reaction_omissions']
    assert companion['reaction_omissions'][0]['pcm_sha256']==current['reaction_omissions'][0]['pcm_sha256']
    saved_mira=next(u for u in current['plan']['utterances'] if u['id']==mira['id'])
    assert {field:saved_mira[field] for field in original_ending}==original_ending
    replanned=jobs.repair(store,job['id'],alias='Kyro=Kairo')
    assert replanned['reaction_omissions']==result['reaction_omissions']
    jobs.repair(store,job['id'],retake=jon['id'])
    restored=pipeline.run(*args)
    assert restored['status']=='ready' and 'reaction_omissions' not in restored
    assert calls==[('(laugh)',effective_voice(job,jon)['reference_sha256'],45)]
    assert (publication/'book.m4b').exists()
