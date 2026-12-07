"""Literal narrated character descriptions need a topic that can retain their qualities."""
from copy import deepcopy

import pytest

from audiobook import cast_evidence,dialogue_identity,planner
from audiobook.core import Block,Document
from audiobook.full_cast import Analysis


def row(text,*,name='Mira',spoken=False):
    start=text.index(name)
    return {'id':'description','source':{'text':text,'block':'intro','start':0,'end':len(text)},
            'mentions':[{'role':'mira','start':start,'end':start+len(name)}],
            'speech':[{'speaker':'jon','start':0,'end':len(text)}] if spoken else [],
            'chapter':'one','scene':1}


@pytest.mark.parametrize('text',[
    'Mira, a playful newcomer, entered.',
    'Mira Vale, an irreverent, prank-playing, cruelty-hating companion, helped them escape.',
    'Mira Éloïse Durand, a whimsical visitor, laughed.',
    'Mira, the gentle minotaur, lifted the child.',
])
def test_narrated_named_apposition_is_available_without_trait_keyword_lists(text):
    source=row(text)
    assert list(cast_evidence.narrated_description_rows([(source,3)],'mira'))==[source]


@pytest.mark.parametrize('text',[
    'Mira greeted Alia, a playful newcomer.',
    'Mira’s companion, a playful newcomer, entered.',
    'Mira warned the host about a playful newcomer.',
])
def test_another_persons_description_is_not_retrieved_for_the_nearby_name(text):
    assert not list(cast_evidence.narrated_description_rows([(row(text),3)],'mira'))


def test_spoken_description_is_not_treated_as_a_narrator_apposition():
    source=row('“Mira, a stern officer, will come,” said Jon.',spoken=True)
    assert not list(cast_evidence.narrated_description_rows([(source,3)],'mira'))
    assert not list(cast_evidence.narrated_description_rows([(row('Mira, a stern officer, arrived.'),0)],'mira'))


def test_description_after_a_known_speakers_reporting_tag_is_retrieved():
    source=row('“Welcome,” said Mira, a cheerful host.')
    source['speech']=[{'speaker':'mira','start':0,'end':10}]
    source['reporting']=[{'start':11,'end':20}]
    assert list(cast_evidence.narrated_description_rows([(source,3)],'mira'))==[source]


def test_new_topic_retains_description_and_preserves_all_earlier_packets():
    intro='Mira Vale, an irreverent, prank-playing, cruelty-hating companion, helped the party escape.'
    doc=Document('The quay','text','narrated-trait-packet',[
        Block('intro',intro,{}),
        *[Block('b'+str(i),f'“Turn to page {i+1},” said Mira.',{}) for i in range(10)]])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira'}}},
                   identity_revision=dialogue_identity.for_rules(planner.RULES),
                   source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    owners=deepcopy(graph.discovery['quotation_fragments'])
    old=list(cast_evidence.packets(graph,4096,role_evidence_revision=52))
    new=list(cast_evidence.packets(graph,4096,role_evidence_revision=53))
    added=[p for p in new if p['id'] not in {r['id'] for r in old}]
    assert added
    assert all(p['question']==cast_evidence.NARRATED_DESCRIPTION_QUESTION for p in added)
    assert any(e['source']['text']==intro for p in added for e in p['evidence'])
    assert all('public_mask' in p['facets'] for p in added)
    assert {p['id']:p for p in old}.items()<={p['id']:p for p in new}.items()
    # Retrieval cannot assign a voice or change the original document.
    assert graph.blocks['intro'].source==intro
    assert graph.discovery['quotation_fragments']==owners


def test_bounded_narrator_description_is_not_an_action_episode():
    intro=('Jon escaped with help from Mira Vale, a cheerful, prank-playing '
           'new friend, and defeated the tyrant.')
    doc=Document('The quay','text','apposition-not-episode',[
        Block('intro',intro,{}),
        *[Block('b'+str(i),f'“Turn to page {i+1},” said Mira.',{}) for i in range(10)]])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira'}}},
                   identity_revision=dialogue_identity.for_rules(planner.RULES),
                   source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    before=list(cast_evidence.packets(graph,4096,role_evidence_revision=54))
    after=list(cast_evidence.packets(graph,4096,role_evidence_revision=55))
    old=next(p for p in before if p.get('narrated_disposition'))
    current=next(p for p in after if p.get('narrated_disposition'))
    assert old['check_episode_actor']
    assert 'check_episode_actor' not in current
    for guard in ('named_subject_witnesses','claim_scope','check_narrated_subject','review_exact_witnesses'):
        assert current.get(guard)==old.get(guard)
    assert current['named_subject_witnesses']
    assert current['review_exact_witnesses']
    assert current['extraction_packet']==old['id']
    assert current['evidence']==old['evidence']
    # All ordinary/choice packets keep their exact identities and guards.
    assert [p for p in before if not p.get('narrated_disposition')]==[
        p for p in after if not p.get('narrated_disposition')]


def test_quote_subject_review_has_a_new_packet_binding_and_reuses_only_extraction():
    doc=Document('The quay','text','quoted-personality',[
        Block('intro','Mira, a cheerful newcomer, greeted Jon.',{}),
        Block('speech','“You are too stubborn,” said Mira.',{})])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}}},
                   identity_revision=dialogue_identity.for_rules(planner.RULES),
                   source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    old=list(cast_evidence.packets(graph,4096,role_evidence_revision=56))
    new=list(cast_evidence.packets(graph,4096,role_evidence_revision=57))
    before={p['id']:p for p in old}
    changed=[p for p in new if p.get('disposition_subject_revision')==2]
    assert changed
    for packet in changed:
        previous=before[packet['extraction_packet']]
        assert previous['review_disposition_subject']
        assert 'disposition_subject_revision' not in previous
        assert packet['id']!=previous['id']
        assert packet['evidence']==previous['evidence']
    assert [p for p in new if not p.get('review_disposition_subject')]==[
        p for p in old if not p.get('review_disposition_subject')]


def test_dimension_routing_rebinds_review_while_retaining_the_original_proposals():
    doc=Document('The quay','text','character-dimensions',[
        Block('intro','Mira, a gifted navigator, greeted Jon.',{}),
        Block('speech','“Turn to the east,” said Mira.',{})])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}}},
                   identity_revision=dialogue_identity.for_rules(planner.RULES),
                   source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    before=list(cast_evidence.packets(graph,4096,role_evidence_revision=58))
    after=list(cast_evidence.packets(graph,4096,role_evidence_revision=59))
    old={p['id']:p for p in before}
    routed=[p for p in after if p.get('disposition_dimension_revision')]
    assert routed
    for packet in routed:
        prior=old[packet['extraction_packet']]
        assert packet['id']!=prior['id']
        assert packet['evidence']==prior['evidence'] and packet['facets']==prior['facets']
        assert packet['disposition_subject_revision']==prior['disposition_subject_revision']==3
    assert [p for p in before if 'disposition' not in p['facets']]==[
        p for p in after if not p.get('disposition_dimension_revision')]


def test_narrated_property_checks_reuse_extraction_but_rebind_quoted_reviews():
    doc=Document('The quay','text','quoted-properties',[
        Block('intro','Mira greeted Jon at the quay.',{}),
        Block('speech','“You have wings,” said Mira.',{})])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}}},
                   identity_revision=dialogue_identity.for_rules(planner.RULES),
                   source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    before=list(cast_evidence.packets(graph,4096,role_evidence_revision=60))
    after=list(cast_evidence.packets(graph,4096,role_evidence_revision=61))
    old={packet['id']:packet for packet in before}
    guarded=[packet for packet in after if packet.get('narrated_property_revision')]
    assert guarded
    for packet in guarded:
        previous=old[packet['extraction_packet']]
        assert packet['id']!=previous['id'] and packet['evidence']==previous['evidence']
        assert packet['facets']==previous['facets'] and any(row['speech'] for row in packet['evidence'])
    assert [packet for packet in before if not any(row['speech'] for row in packet['evidence'])]==[
        packet for packet in after if not packet.get('narrated_property_revision')]


def test_possessive_property_refresh_retains_the_original_extraction_and_unquoted_packets():
    doc=Document('The quay','text','possessive-properties',[
        Block('intro','Mira greeted Jon at the quay.',{}),
        Block('speech','“You have wings,” said Mira.',{})])
    graph=Analysis(doc,{'roles':{'mira':{'label':'Mira'},'jon':{'label':'Jon'}}},
                   identity_revision=dialogue_identity.for_rules(planner.RULES),
                   source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    before=list(cast_evidence.packets(graph,4096,role_evidence_revision=61))
    after=list(cast_evidence.packets(graph,4096,role_evidence_revision=62))
    old={packet['id']:packet for packet in before}
    guarded=[packet for packet in after if packet.get('narrated_property_revision')]
    assert guarded
    for packet in guarded:
        previous=old[packet['extraction_packet']]
        assert previous['narrated_property_revision']==1 and packet['narrated_property_revision']==2
        assert packet['evidence']==previous['evidence'] and packet['facets']==previous['facets']
    assert [packet for packet in before if not packet.get('narrated_property_revision')]==[
        packet for packet in after if not packet.get('narrated_property_revision')]
