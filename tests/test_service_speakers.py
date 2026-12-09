"""Unintroduced workers need their own source-bound voices, not a named visitor."""

from copy import deepcopy

import pytest

from audiobook.core import Block,Document,digest,key
from audiobook.planner import plan


def greeter(case='proved'):
    description = 'A smartly dressed woman greeted them with a perfect smile. She was a mage. Almost everyone here seemed to be.'
    greeting = '"Welcome! Mira Vale! One moment please."'
    signal = 'She got out a crystal, whispered into it, and nodded.'
    question = '"What?" said Mira warily.'
    reply = '"Our director asked us to let him know when you arrived."'
    if case=='other_pronoun':signal = signal.replace('She','He',1)
    if case=='other_addressee':greeting = greeting.replace('Mira Vale','Nora Stone')
    if case=='no_named_addressee':greeting = '"Welcome! One moment please."'
    if case=='named_action':description += ' Mira smiled.'
    if case=='other_speaker':description += ' Another woman greeted them.'
    if case=='sign':description = 'A brightly painted sign greeted them with a perfect smile.'
    if case=='conditional':description = 'If a smartly dressed woman greeted them, they would stop.'
    if case=='tagged_reply':reply += ' said Nora.'
    if case=='unspoken_label':reply = '"Office Hours"'
    return [description,greeting,signal,question,reply]


def make(lines,identifier):
    return Document('The visit','text',identifier,[Block(str(i),line,{}) for i,line in enumerate(lines)])


def quotes(result):
    labels = {row['id']:row['label'] for row in result['full_cast']['roles']}
    return [(q,labels.get(q['speaker'],q['speaker'])) for q in result['full_cast']['quotation_fragments']]


@pytest.mark.parametrize('saved',[False,True])
def test_named_visitor_does_not_take_the_greeters_voice(saved):
    from audiobook import cast_analysis
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    doc = make(greeter(),'greeting')
    config = {}
    old = plan(doc,{'full_cast':True},rule_revision='faithful-550')
    if saved:
        prior = Analysis(doc,{},shared_speech=True,identity_revision=for_rules('faithful-550'))
        visitor, = [r['id'] for r in prior.roles.values() if r['label']=='Mira']
        targets = [row for row in cast_analysis.targets(prior) if row['parts'][0]['block'] in ('1','4')]
        context = [{'block':block.id,'start':0,'end':len(block.source),
                    'visible_sha256':digest(block.source.encode())} for block in doc.blocks]
        decisions = {t['id']:{'speaker':visitor,'parts':t['proof'],'request_sha256':'context',
            'attribution_review':{'verdict':'tentative','proposed_speaker':visitor,'reviewed_speaker':visitor}}
            for t in targets}
        receipt = {'revision':cast_analysis.REVISION,'source_sha256':doc.source_sha256,'identity':{},'profile':None,
                   'decisions':decisions,'oversized':[],
                   'runs':[{'request_sha256':'context','targets':list(decisions),'source':context}]}
        config = {'analysis':{**receipt,'sha256':key(receipt)}}
    frozen = deepcopy(config)
    result = plan(doc,{'full_cast':config})
    assert config==frozen
    assert [u['text'] for u in result['utterances']]==[u['text'] for u in old['utterances']]
    rows = quotes(result)
    assert [label for _,label in rows]==['a smartly dressed woman','Mira','a smartly dressed woman']
    for q,label in rows:
        if label=='a smartly dressed woman':
            assert q['basis']=='verified_cast_report'
            assert q.get('attribution_witness') or q.get('introduction_witness')
    worker, = [r for r in result['full_cast']['roles'] if r['label']=='a smartly dressed woman']
    assert worker['scope_scene'] is not None
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances']
               if 'greeted them with a perfect smile' in u['text'])


@pytest.mark.parametrize('case',['other_pronoun','other_addressee','no_named_addressee','named_action',
                               'other_speaker','sign','conditional','tagged_reply','unspoken_label'])
def test_greeting_does_not_authorize_a_different_or_unproved_response(case):
    result = plan(make(greeter(case),'greeting-'+case),{'full_cast':True})
    tail, = [q for q,_ in quotes(result) if q['parts'][0]['block']=='4']
    assert not any(r['id']==tail.get('speaker') and r['label']=='a smartly dressed woman'
                   for r in result['full_cast']['roles'])
    if case in ('named_action','other_speaker','sign','conditional'):
        assert 'a smartly dressed woman' not in {r['label'] for r in result['full_cast']['roles']}


@pytest.mark.parametrize('case',['proved','other_group','named_continuation','other_tag'])
def test_plural_guard_antecedent_owns_only_its_attached_speech(case):
    lead = 'Guards in grey coats sealed off the entrance.'
    line = '"Stand clear!" shouted one of them, brandishing a staff. "Give her space!"'
    if case=='other_group':lead = 'Guards stood beside some passengers.'
    if case=='named_continuation':line = line.replace(' "Give her space!"',' Mira nodded. "Give her space!" said Mira.')
    if case=='other_tag':line = line.replace('one of them','Mira')
    result = plan(make([lead,line],'guard-'+case),{'full_cast':True})
    rows = quotes(result)
    if case in ('proved','named_continuation'):
        assert rows[0][1]=='one of the guards'
        assert rows[-1][1]==('Mira' if case=='named_continuation' else 'one of the guards')
    else:
        assert 'one of the guards' not in {r['label'] for r in result['full_cast']['roles']}
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if 'brandishing a staff' in u['text'])


@pytest.mark.parametrize('case',['proved','printed','conditional','other_tag'])
def test_vocal_announcement_does_not_cast_the_names_being_announced(case):
    lead = 'When they arrived, a Guild official blared an announcement.'
    line = '"Champion Mira Vale! And Captain Jori Stone!"'
    if case=='printed':lead = lead.replace('blared','printed')
    if case=='conditional':lead = 'If an official blared an announcement, they would stop.'
    if case=='other_tag':line += ' said Nora.'
    result = plan(make([lead,line],'announcement-'+case),{'full_cast':True})
    if case=='proved':
        q,label = quotes(result)[0]
        assert label=='a Guild official' and q['basis']=='verified_cast_report'
        assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if 'blared an announcement' in u['text'])
    else:
        assert 'a Guild official' not in {r['label'] for r in result['full_cast']['roles']}


@pytest.mark.parametrize('kind',['greeter','guard','official'])
def test_same_description_does_not_merge_two_independently_introduced_workers(kind):
    if kind=='greeter':
        lines=['A young woman greeted them.','"Welcome!"']*2
        label='a young woman'
    elif kind=='guard':
        lines=['Guards sealed off the entrance.','"Wait!" shouted one of them.']*2
        label='one of the guards'
    else:
        lines=['An official blared an announcement.','"Welcome, everyone!"']*2
        label='An official'
    result=plan(make(lines,'repeated-'+kind),{'full_cast':True})
    assert label not in {r['label'] for r in result['full_cast']['roles']}


def test_guard_identity_stays_local_to_its_printed_scene():
    lines=['Guards sealed off the entrance.','"Wait!" shouted one of them.',
           '***','Guards sealed off the entrance.','"Come through!" shouted one of them.']
    result=plan(make(lines,'local-guards'),{'full_cast':True})
    roles=[r for r in result['full_cast']['roles'] if r['label']=='one of the guards']
    assert len(roles)==2 and roles[0]['scope_scene']!=roles[1]['scope_scene']
    rows=quotes(result)
    assert rows[0][0]['speaker']!=rows[1][0]['speaker']
