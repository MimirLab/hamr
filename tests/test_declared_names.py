"""A printed self-name must keep one actor without erasing cast choices."""

from copy import deepcopy

import pytest

from audiobook.core import Block,Document,digest
from audiobook.planner import plan


def document(kind,case='proved'):
    if kind=='name':
        lead = 'Nora' if case=='other_actor' else 'Mira'
        lines = [f'{lead} cleared her throat. "I am Mira Vale. We have come to help."',
                 '"All right," said Mira.', '"Follow me," said Mira Vale.']
        if case=='another_name':
            lines.append('"I disagree," said Mira Stone.')
        if case=='interaction':
            lines.append('Mira looked at Mira Vale.')
        if case=='reply':
            lines.extend(('"Will you help?" said Mira.','"No," replied Mira Vale.'))
        if case=='reported_name':
            lines[0] = 'Mira cleared her throat. "She is Mira Vale. We have come to help."'
    else:
        lead = 'Nora' if case=='other_actor' else 'Kellan'
        lines = [f'{lead} cleared his throat. “Welcome, everyone!” he said.',
                 '“My name is Kellan, a Senior Auctioneer of the Guild. It is my honor to serve you.” Kellan gave a smooth bow.',
                 '“For most of you,” continued Auctioneer Kellan. “This will be the final sale.”',
                 '“And lastly,” continued Kellan. “We will close the doors.”']
        if case=='interaction':
            lines.append('Kellan looked at Auctioneer Kellan.')
        if case=='reply':
            lines.extend(('"Will you help?" said Kellan.','"No," replied Auctioneer Kellan.'))
        if case=='reported_name':
            lines[1] = lines[1].replace('My name is Kellan','Her name is Kellan')
        if case=='wrong_profession':
            lines[1] = lines[1].replace('Senior Auctioneer','Senior Archivist')
        if case=='successor':
            lines.append('The new Auctioneer Kellan arrived at noon.')
    return Document('The hall','text','declared-'+kind,[Block(str(i),line,{}) for i,line in enumerate(lines)])


@pytest.mark.parametrize('kind',['name','occupation'])
@pytest.mark.parametrize('selection',['none','short_voice','other_voice','brief','compatible','conflicting_voice',
                                     'conflicting_brief','authored_id','saved_merge'])
def test_witnessed_native_roster_preserves_explicit_casting(kind,selection):
    doc = document(kind)
    prior = plan(doc,{'full_cast':True},rule_revision='faithful-549')
    short = 'Mira' if kind=='name' else 'Kellan'
    other = 'Mira Vale' if kind=='name' else 'Auctioneer Kellan'
    ids = {role['label']:role['id'] for role in prior['full_cast']['roles']}
    roles = {ids[label]:{'label':label} for label in (short,other)}
    keep = ids[short]
    if selection in ('short_voice','compatible','conflicting_voice'):
        roles[ids[short]]['voice'] = 'series:chosen-actor'
    if selection in ('other_voice','compatible','conflicting_voice'):
        roles[ids[other]]['voice'] = 'series:other-actor' if selection=='conflicting_voice' else 'series:chosen-actor'
        if selection=='other_voice':
            keep = ids[other]
    if selection in ('brief','conflicting_brief'):
        roles[ids[short]]['brief'] = 'Measured, dry phrasing.'
    if selection=='conflicting_brief':
        roles[ids[other]]['brief'] = 'Buoyant, quick phrasing.'
    if selection=='authored_id':
        roles['my-authored-role'] = roles.pop(ids[other])
    config = {'source_sha256':doc.source_sha256,'roles':roles}
    if selection=='saved_merge':
        # A deliberate editor merge remains authoritative over a new inferred link.
        config['role_merges'] = {ids[other]:ids[short]}
    untouched = deepcopy(config)
    current = plan(doc,{'full_cast':config})
    assert config==untouched
    assert [u['text'] for u in current['utterances']]==[u['text'] for u in prior['utterances']]
    cast = current['full_cast']
    links = [row for row in cast.get('identity_links',())
             if row.get('basis') in ('vocal_self_identified_name','self_declared_occupation')]
    if selection in ('conflicting_voice','conflicting_brief','authored_id','saved_merge'):
        assert not links
        return
    link, = links
    assert link['role']==keep
    retired = next(role for role in (ids[short],ids[other]) if role!=keep)
    assert retired not in {role['id'] for role in cast['roles']}
    actor = next(role for role in cast['roles'] if role['id']==keep)
    if 'voice' in roles[keep]:
        assert actor['voice']==roles[keep]['voice']
    if selection=='brief':
        assert actor['brief']==roles[keep]['brief']
    assert {q['speaker'] for q in cast['quotation_fragments'] if q.get('speaker')}=={keep}
    blocks = {block.id:block.source for block in doc.blocks}
    assert all(digest(blocks[p['block']][p['start']:p['end']].encode())==p['sha256'] for p in link['evidence'])


@pytest.mark.parametrize('kind,case',[
    ('name','other_actor'),('name','another_name'),('name','interaction'),('name','reported_name'),
    ('name','reply'),('occupation','reply'),
    ('occupation','other_actor'),('occupation','interaction'),('occupation','reported_name'),
    ('occupation','wrong_profession'),('occupation','successor')])
def test_ambiguous_or_other_people_are_not_joined(kind,case):
    current = plan(document(kind,case),{'full_cast':True})['full_cast']
    assert not [row for row in current.get('identity_links',())
                if row.get('basis') in ('vocal_self_identified_name','self_declared_occupation')]


def test_old_edition_keeps_the_exported_roster():
    doc = document('name')
    prior = plan(doc,{'full_cast':True},rule_revision='faithful-549')
    config = {'source_sha256':doc.source_sha256,'roles':{
        row['id']:{'label':row['label']} for row in prior['full_cast']['roles'] if row['id']!='narrator'}}
    repeated = plan(doc,{'full_cast':config},rule_revision='faithful-549')
    assert [(q['parts'],q.get('speaker')) for q in repeated['full_cast']['quotation_fragments']]==[
        (q['parts'],q.get('speaker')) for q in prior['full_cast']['quotation_fragments']]


def test_overlapping_identity_proposals_require_a_single_explicit_resolution():
    doc = document('name')
    doc.blocks.extend((
        Block('profession','Mira cleared her throat. "My name is Mira, a Senior Auctioneer of the Guild."',{}),
        Block('title','"Here is the first lot," continued Auctioneer Mira.',{})))
    current = plan(doc,{'full_cast':True})['full_cast']
    assert not [row for row in current.get('identity_links',())
                if row.get('basis') in ('vocal_self_identified_name','self_declared_occupation')]


@pytest.mark.parametrize('review_case',['tentative','conflict','unclear'])
def test_saved_alias_decision_follows_identity_but_not_an_unaccepted_choice(review_case):
    from audiobook import cast_analysis
    from audiobook.core import key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    doc = document('name')
    doc.blocks.extend((Block('break','***',{}),Block('later','"Bring the map."',{})))
    prior = Analysis(doc,{},shared_speech=True,identity_revision=for_rules('faithful-549'))
    ids = {role['label']:role['id'] for role in prior.roles.values()}
    target, = [row for row in cast_analysis.targets(prior) if row['parts'][0]['block']=='later']
    old,new = ids['Mira Vale'],ids['Mira']
    review = {'verdict':'tentative','proposed_speaker':old,'reviewed_speaker':old}
    if review_case=='conflict':
        review.update(verdict='conflict',reviewed_speaker=new)
    elif review_case=='unclear':
        review.update(verdict='unclear',reviewed_speaker=None)
    choice = {'speaker':None if review_case=='conflict' else old,'parts':target['proof'],
              'request_sha256':'context','attribution_review':review}
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'identity':{},'profile':None,
               'decisions':{target['id']:choice},'oversized':[],
               'runs':[{'request_sha256':'context','targets':[target['id']],
                        'source':[{'block':'later','start':0,'end':len(doc.blocks[-1].source),
                                   'visible_sha256':digest(doc.blocks[-1].source.encode())}]}]}
    config = {'source_sha256':doc.source_sha256,'roles':{
        ids[label]:{'label':label} for label in ('Mira','Mira Vale')},
        'analysis':{**receipt,'sha256':key(receipt)}}
    current = plan(doc,{'full_cast':config})['full_cast']
    quote, = [row for row in current['quotation_fragments'] if row['id']==target['id']]
    assert quote['speaker']==(None if review_case=='conflict' else new)
    if review_case=='unclear':
        assert any(row['fragment']==target['id'] and row['verdict']=='unclear'
                   for row in current['analysis']['attribution_flags'])
