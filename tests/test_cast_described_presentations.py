"""Printed reporting descriptions reach the original-voice request."""
import pytest

from audiobook import cast_actor,cast_dossier,cast_reference,planner
from audiobook.core import Block,Document


def source_description(label,*,basis='explicit_reporting_clause',sole=True):
    quote='“The bridge is clear,”'
    text=quote+' said '+label+'.'
    block=Block('bridge',text,{})
    start=text.index(label)
    fragment={'id':'call','kind':'dialogue','speaker':'speaker','basis':basis,'turn':'call',
              'parts':[{'block':block.id,'start':0,'end':len(quote)}],
              'mention':{'block':block.id,'start':start,'end':start+len(label)}}
    return block,fragment,{'call':{'speaker'} if sole else {'speaker','other'}}


@pytest.mark.parametrize(('label','presentation'),[
    ('the male reporter','masculine'),
    ('the female reporter','feminine'),
    ('the reporter lady','feminine'),
    ('the gray-haired man','masculine'),
    ('a green-skinned man','masculine'),
    ('a curly-haired blonde lady','feminine'),
    ('a broad-shouldered armored woman','feminine'),
    ('the young male scout','masculine'),
    ('the woman reporter','feminine'),
])
def test_source_description_preserves_presentation_through_the_reference_request(label,presentation):
    block,fragment,owners=source_description(label)
    rows=cast_dossier.voice_fit_evidence({block.id:block},[fragment],owners,{},
                                       exact_portrayal=True,described_presentations=True)
    observation,=rows['speaker']
    assert observation['value']==presentation
    assert observation['source']['text']==label
    assert observation['basis']==cast_dossier.EXACT_REPORT_BASIS
    dossiers={'speaker':{'spoken_words':5,'nearby_roles':[],'voice_fit_evidence':[observation]}}
    roles={'speaker':{'id':'speaker','label':label}}
    cast_actor.complete_source_portrayals(dossiers,roles,editorial_baseline=True)
    job={'document':{},'plan':{'policy':{'full_cast':{}},
                             'full_cast':{'identity_revision':431,'dossiers':dossiers},
                             'utterances':[{'cast':{'speaker':'speaker'},'id':'line'}]},'status':'ready'}
    request=cast_reference.pending(job)['speaker']
    assert request['profile']['placement']==presentation
    assert request['reference_direction'].startswith(presentation.capitalize()+' speaking voice')


@pytest.mark.parametrize('label',[
    'Arjun','Christina','the reporter','the operator','a Thousand Seas Tribe Scout',
    'the male reporter’s assistant','the mother of the boy','the friend of the woman',
    'the woman and man','the female or male reporter','the man like a woman',
    'the reporter with the girl','the male impersonating a woman','the female man',
])
def test_unknown_or_dependent_person_descriptions_do_not_assign_presentation(label):
    block,fragment,owners=source_description(label)
    assert cast_dossier.voice_fit_evidence({block.id:block},[fragment],owners,{},
                                          exact_portrayal=True,described_presentations=True)=={}


@pytest.mark.parametrize(('basis','sole'),[
    ('contextual_speaker',True),('enhanced_cast',True),('explicit_reporting_clause',False),
])
def test_a_description_requires_verified_unique_ownership(basis,sole):
    block,fragment,owners=source_description('the female reporter',basis=basis,sole=sole)
    assert cast_dossier.voice_fit_evidence({block.id:block},[fragment],owners,{},
                                          exact_portrayal=True,described_presentations=True)=={}


def test_hidden_description_cannot_supply_voice_evidence(monkeypatch):
    from audiobook import dialogue_analysis
    block,fragment,owners=source_description('the male reporter')
    start,end=fragment['mention']['start'],fragment['mention']['end']
    monkeypatch.setattr(dialogue_analysis,'visible_source',
                        lambda b:b.source[:start]+' '*(end-start)+b.source[end:])
    assert cast_dossier.voice_fit_evidence({block.id:block},[fragment],owners,{},
                                          exact_portrayal=True,described_presentations=True)=={}


@pytest.mark.parametrize('label',['the male reporter','the reporter lady','a curly-haired blonde lady'])
def test_new_edition_routes_printed_description_without_changing_the_spoken_owner(label):
    doc=Document('At the bridge','text','speaker-description',[
        Block('bridge','“The bridge is clear,” said '+label+'.',{})])
    old=planner.plan(doc,{'full_cast':True},rule_revision='faithful-548')
    current=planner.plan(doc,{'full_cast':True},rule_revision='faithful-549')
    identity=next(r['id'] for r in current['full_cast']['roles'] if r['label']==label)
    assert [(u['text'],u.get('cast',{}).get('speaker')) for u in old['utterances']]==[
        (u['text'],u.get('cast',{}).get('speaker')) for u in current['utterances']]
    assert 'placement' not in old['full_cast']['dossiers'][identity]['actor_proposal']['profile']
    proposal=current['full_cast']['dossiers'][identity]['actor_proposal']
    expected='masculine' if 'male ' in label else 'feminine'
    assert proposal['profile']['placement']==expected
    assert proposal['reference_direction'].startswith(expected.capitalize()+' speaking voice')
