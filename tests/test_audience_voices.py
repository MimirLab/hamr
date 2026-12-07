"""Audience dialogue needs a local cast without inventing a named individual."""

from copy import deepcopy

import pytest

from audiobook.core import Block,Document,digest,key
from audiobook.planner import plan


LABEL='unidentified crowd voices'


def lines(kind='reaction'):
    if kind=='heard':
        return ['"I can try again," said Mira.',
                'She noticed most of the crowd had stopped. They were looking at her. Whispering in hushed tones.',
                'She started walking back.',
                'She heard her name as she passed, and her Title—',
                '"That’s the Moon Champion!"','"I didn’t know she’d come in!"',
                '"She arrived today. My friend works tickets."','"Do you think she’ll fight?"',
                'Mira waved to Jori.']
    if kind=='vocal':
        return ['"I can try again," said Mira.',
                'People began gasping, jumping to their feet—',
                '"No way…”','"Mira Vale’s won again!"','"Everyone, get ready!"',
                'Mira waved to Jori.']
    return ['"I can try again," said Mira.',
            'The crowd stared in shock. Then—',
            '"Oh!"','"It’s the Moon Champion!"','"Did she win the tournament?"',
            '"Is she challenging Jori?"','Mira waved to Jori.']


def document(texts,identifier='audience'):
    return Document('The contest','text',identifier,[Block(str(i),t,{}) for i,t in enumerate(texts)])


def ownership(p):
    return [(q['parts'],q['speaker'],q['kind']) for q in p['full_cast']['quotation_fragments']]


@pytest.mark.parametrize('kind',['reaction','heard','vocal'])
@pytest.mark.parametrize('saved',[False,True])
def test_multiple_audience_reactions_do_not_use_the_person_they_discuss(kind,saved):
    from audiobook import cast_analysis
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    doc=document(lines(kind),'audience-'+kind)
    prior=plan(doc,{'full_cast':True},rule_revision='faithful-551')
    config={}
    if saved:
        analysis=Analysis(doc,{},shared_speech=True,identity_revision=for_rules('faithful-551'))
        mira,=[r['id'] for r in analysis.roles.values() if r['label']=='Mira']
        targets=[t for t in cast_analysis.targets(analysis)]
        choices={t['id']:{'speaker':mira,'parts':t['proof'],'request_sha256':'context',
            'attribution_review':{'verdict':'tentative','proposed_speaker':mira,'reviewed_speaker':mira}} for t in targets}
        receipt={'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'profile':None,'identity':{},
                 'decisions':choices,'oversized':[],'runs':[{'request_sha256':'context','targets':list(choices),
                 'source':[{'block':b.id,'start':0,'end':len(b.source),'visible_sha256':digest(b.source.encode())} for b in doc.blocks]}]}
        config={'analysis':{**receipt,'sha256':key(receipt)}}
    frozen=deepcopy(config)
    result=plan(doc,{'full_cast':config})
    assert config==frozen
    assert {d['block']:d.get('spoken') for d in result['decisions']}=={
        d['block']:d.get('spoken') for d in prior['decisions']}
    group,=[r for r in result['full_cast']['roles'] if r['label']==LABEL]
    assert group['discovery']=='audience_voice' and group['scope_scene'] is not None
    assert 'different onlookers' in group['brief'] and 'unestablished' in group['brief']
    quotes=result['full_cast']['quotation_fragments']
    assert all(q['speaker']==group['id'] for q in quotes[1:])
    for q in quotes[1:]:
        assert q['basis']=='verified_cast_report' and q['attribution_witness']['parts']
        if kind=='heard':assert q['delivery']=='whisper'
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances']
               if 'stared in shock' in u['text'] or 'jumping to their feet' in u['text'])


@pytest.mark.parametrize('case',['conditional','memory','no_observer_cues','first_person_commitment',
                               'named_speaker','interrupted','nested_quote','two_audiences'])
def test_audiences_do_not_capture_other_or_ambiguous_speech(case):
    text=lines()
    if case=='conditional':text[1]='If the crowd stared in shock, Mira would leave.'
    if case=='memory':text[1]='Mira imagined the crowd staring in shock. Then—'
    if case=='no_observer_cues':text[2:6]=['"Oh!"','"Wow!"']
    if case=='first_person_commitment':text[2]='"I’m next!"'
    if case=='named_speaker':text[3]+=' said Jori.'
    if case=='interrupted':text.insert(3,'Jori stepped forward.')
    if case=='nested_quote':text[3]='"Is that “the Champion”?"'
    if case=='two_audiences':text.extend(lines()[1:])
    doc=document(text,'audience-negative-'+case)
    old=plan(doc,{'full_cast':True},rule_revision='faithful-551')
    new=plan(doc,{'full_cast':True})
    assert LABEL not in {r['label'] for r in new['full_cast']['roles']}
    assert ownership(old)==ownership(new)


@pytest.mark.parametrize('case',['no_crowd','no_whisper','other_movement','wrong_possessive'])
def test_auditory_frame_requires_all_printed_links(case):
    text=lines('heard')
    if case=='no_crowd':text[1]=text[1].replace('crowd','trees')
    if case=='no_whisper':text[1]=text[1].replace('Whispering in hushed tones.','Standing perfectly still.')
    if case=='other_movement':text[2]=text[2].replace('She','He')
    if case=='wrong_possessive':text[3]=text[3].replace('her name','his name')
    doc=document(text,'auditory-'+case)
    old=plan(doc,{'full_cast':True},rule_revision='faithful-551');new=plan(doc,{'full_cast':True})
    assert ownership(old)==ownership(new)


def test_two_scenes_do_not_turn_their_audiences_into_one_person():
    doc=document([*lines(),'***',*lines()],'separate-audiences')
    result=plan(doc,{'full_cast':True})
    groups=[r for r in result['full_cast']['roles'] if r['label']==LABEL]
    assert len(groups)==2 and groups[0]['scope_scene']!=groups[1]['scope_scene']


def test_a_bounded_audience_does_not_become_a_nearby_unproved_speaker():
    doc=document([*lines(),'"Wait one moment."'],'bounded-audience')
    result=plan(doc,{'full_cast':True})
    group,=[r for r in result['full_cast']['roles'] if r['label']==LABEL]
    last=result['full_cast']['quotation_fragments'][-1]
    assert last['speaker']!=group['id'] and group['id'] not in last.get('candidates',[])


def test_accepted_voice_and_brief_keep_their_authority():
    doc=document(lines(),'chosen-audience')
    prior=plan(doc,{'full_cast':True})
    group,=[r for r in prior['full_cast']['roles'] if r['label']==LABEL]
    config={'source_sha256':doc.source_sha256,'roles':{
        group['id']:{'label':LABEL,'voice':'narrator','brief':'An understated supporting performer.'}}}
    result=plan(doc,{'full_cast':config})
    selected,=[r for r in result['full_cast']['roles'] if r['id']==group['id']]
    assert selected['voice']=='narrator' and selected['brief']=='An understated supporting performer.'
