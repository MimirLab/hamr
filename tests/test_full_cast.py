"""Cast ownership must survive the real source and narration entry points."""

import json
from pathlib import Path
import re

import pytest

from audiobook.cli import main
from audiobook.core import Block, Document, Error, Store, digest
from audiobook.full_cast import effective_voice
from audiobook.jobs import clip_key, create, generate_takes, repair
from audiobook.intake import inspect_source
from audiobook.planner import plan
from audiobook.source_projection import SpanProjection


@pytest.mark.parametrize(('caption','ambiguous','matches'),[
    ('She spoke with a slight Portuguese accent. The name ‘Ines Duarte’ appeared on screen.',False,True),
    ('Her name ‘Ines Duarte’ flashed on the screen.',False,True),
    ('The name ‘Ines Duarte’ appeared on screen.',False,False),
    ('She spoke with a slight Portuguese accent. The name ‘Ines Duarte’ appeared on screen.',True,False),
    ('She introduced the guest. The name ‘Ines Duarte’ appeared on screen.',False,False),
    ('She addressed the crowd. “The name ‘Ines Duarte’ appeared on screen.”',False,False),
])
def test_screen_caption_identifies_the_described_speaker(caption,ambiguous,matches):
    doc = Document('The broadcast','text','screen-caption-identity',[
        Block('0',f'The feed switched—“Here is our update!” said a silver-haired reporter. {caption}',{}),
        Block('1','“Back to the studio,” said Reporter Ines Duarte.',{}),
    ])
    roles = {'other':{'label':'Ines Duarte'}} if ambiguous else {}
    policy = {'full_cast':{'roles':roles}}
    old = plan(doc,policy,rule_revision='faithful-329')
    result = plan(doc,policy)
    quote, *remaining = result['full_cast']['quotation_fragments']
    old_quote = old['full_cast']['quotation_fragments'][0]
    assert quote['parts']==old_quote['parts']
    assert [unit['text'] for unit in result['utterances']]==[unit['text'] for unit in old['utterances']]
    if matches:
        assert quote['speaker']==remaining[-1]['speaker']
        assert quote['speaker']!=old_quote['speaker']
        assert quote['basis']=='verified_cast_report'
        assert quote['attribution_witness']['parts'][0]['block']=='0'
        assert all(fragment['speaker'] is None for fragment in remaining[:-1])
    else:
        assert quote==old_quote


@pytest.mark.parametrize('new_arrival', [False,True])
def test_briefing_distinguishes_quoted_news_from_a_narrated_arrival(new_arrival):
    bridge = 'Someone entered the room.' if new_arrival else 'She was beginning to worry.'
    texts = [
        '“Nora,” said Dane, impatient. “We can go together.”',
        '“Really?”','“We can,” he said. “After winter.”',
        'Nora blinked at Dane.','The agreement surprised her.',
        '“I will finish this first,” he told her. “Then we can go.”',
        'He considered the plans.','“I will finish this week.”',
        'She kissed him. Then she was back to being Cheerful Nora again.',
        '“Actually,” she said after they pulled apart. “We got a message from a local team.”',
        'She frowned. “The gates are starting to fail.”',
        'She bit her lip. “It could even spread to the valley.”',
        '“Could it?”',
        'She nodded. “The valley is protected—” she felt an unexpected pang as she said it—“But what happens when the warning comes?”',
        bridge,
        '“I will be ready,” he promised her. He said it confidently.',
        'Then he finally looked around. The curtains were blue.',
        '“Where are we?”',
        '“The north suite,” she said. “It’s your new room.”',
        '“Huh.”',
        '“Someone told them,” she said, wincing. “You have a lot of new fans.”',
        '“Ah.” He blinked. “I… have fans?”',
        'He remembered the time he helped the people at the ford.',
        '“Of course you have fans,” said Nora, and she pointed. “Look!”',
    ]
    doc = Document('The north suite','text','briefing-narrated-arrivals',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{'dane':{'label':'Dane'},'nora':{'label':'Nora'}}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-459','faithful-460')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    assert [r['parts'] for r in new] == [r['parts'] for r in old]
    if new_arrival:
        assert new == old
    else:
        targets = {'9':'nora','10':'nora','11':'nora','13':'nora','17':'dane','19':'dane','21':'dane'}
        assert all(row['speaker'] == targets[block] for row in new
                   if (block:=row['parts'][0]['block']) in targets)
        assert all(u['cast']['speaker']=='narrator' for u in after['utterances']
                   if 'said after they pulled apart' in u['text'] or 'He blinked' in u['text'])


@pytest.mark.parametrize('interrupts', [False,True])
def test_offer_introduction_uses_the_named_visitors_own_words(interrupts):
    bridge = 'Another visitor entered.' if interrupts else 'They waited for him to finish.'
    texts = [
        '“My name is Ivo,” he said. “I am visiting on business.”',
        '“Did you come to see me?” said Dane.',
        '“I’ve been taking a tour of the islands.”',
        '“And what brought you here?” said Lina.',
        '“Yes,” Ivo’s eyes twinkled. “Before I was Ivo, harbor master, I was a merchant.”',
        bridge,
        'He gave a sheepish grin and carried on. “I’m good at spotting potential.”',
    ]
    doc = Document('The harbor','text','offer-introduction-witnesses',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{name.casefold():{'label':name} for name in ('Ivo','Dane','Lina')}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-460','faithful-461')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    assert [r['parts'] for r in new] == [r['parts'] for r in old]
    if interrupts:
        assert new == old
    else:
        assert [r['speaker'] for r in new if r['parts'][0]['block'] in {'2','4','6'}] == ['ivo'] * 4
        assert any('eyes twinkled' in u['text'] and u['cast']['speaker']=='narrator' for u in after['utterances'])


@pytest.mark.parametrize('echo', ['For the watch!', 'Hold the gate!'])
def test_duel_initiation_distinguishes_the_challenger_from_the_chorus(echo):
    texts = [
        'A few things stood out to Dane. The other fighter held his ground.',
        'He expected the man to attack him while he was inspecting. But Ivo just waited by the door. Then—“All right. I’m good.”',
        'Ivo nodded. “Then let us begin.” He turned his head skyward. “For Leon,” he whispered. “For the watch!”',
        f'“{echo}” roared the Watch.',
    ]
    doc = Document('The gate','text','duel-chorus-witness',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{name.casefold():{'label':name} for name in ('Ivo','Dane','Watch')}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-461','faithful-462')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    assert [r['parts'] for r in new] == [r['parts'] for r in old]
    if echo == 'For the watch!':
        assert [r['speaker'] for r in new[:-1]] == ['dane','ivo','ivo','ivo']
        assert new[-1] == old[-1]
        assert all(u['cast']['speaker']=='narrator' for u in after['utterances']
                   if 'turned his head' in u['text'] or 'he whispered' in u['text'])
    else:
        assert new == old


def test_duel_replies_use_the_narrated_speaker_with_a_separate_formal_name():
    texts = [
        '“We must duel to the death, Dane Lowell.”',
        'This wasn’t really how Dane thought things would go down.',
        '“Uh,” he said, scratching his head. “We don’t have to duel.” Which were words he never thought he’d say. “We can all go home.”',
        'He felt he should give him a way out.',
        'But at that Ivo’s anger spiked.',
        '“No. This will end only one way.” His men nodded behind him. “They are like family,” he started choking up. “You cannot ask me to forget.”',
    ]
    doc = Document('The gate','text','duel-reply-with-formal-address',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    roles = {'dane':{'label':'Dane'},'formal':{'label':'Dane Lowell'},'ivo':{'label':'Ivo'}}
    result = plan(doc,{'full_cast':{'roles':roles}},rule_revision='faithful-462')
    quotes = result['full_cast']['quotation_fragments']
    assert [r['speaker'] for r in quotes if r['parts'][0]['block']=='2'] == ['dane'] * 3
    assert [r['speaker'] for r in quotes if r['parts'][0]['block']=='5'] == ['ivo'] * 3
    assert any(role['id']=='formal' for role in result['full_cast']['roles'])


def test_reviewed_span_uses_the_discovered_role_without_changing_neighboring_ownership():
    from audiobook.dialogue_identity import source_role_id

    printed = '"Look," said Nora. "Keep out."'
    doc = Document('The gate','text','reviewed-exact-speaker',[
        Block('warning',printed,{}),Block('later','"All right," said Mira.',{})])
    earlier = plan(doc,{'full_cast':{}})
    start = printed.index('"Keep out.')
    approved = {
        'block':'warning','start':start,'end':len(printed),
        'speaker':source_role_id(doc.source_sha256,'Mira',None),'reviewed':True,
        'reason':'The printed reply establishes the intended actor.',
        'expected_source_sha256':digest(printed[start:].encode()),
    }
    result = plan(doc,{'full_cast':{'source_sha256':doc.source_sha256,'spans':[approved]}})
    assert result['full_cast']['quotation_fragments']==earlier['full_cast']['quotation_fragments']
    owners = [(unit['text'],unit['cast']['label']) for unit in result['utterances']]
    assert ('"Look,"','Nora') in owners
    assert ('said Nora.','Narrator') in owners
    assert ('"Keep out."','Mira') in owners
    assert ('"All right,"','Mira') in owners

    with pytest.raises(Error,match='exact edition'):
        plan(doc,{'full_cast':{'spans':[approved]}})


@pytest.mark.parametrize('same_traveler',[True,False])
def test_printed_identification_still_applies_after_the_escort_changes_chapter(same_traveler):
    description = 'stranger' if same_traveler else 'porter'
    texts = [
        'The stranger looked at Vera. She took a step back.',
        'The strength of that look startled her.',
        'Jonas Reed',
        'Level 6',
        '“Yes?” said the stranger.',
        '“Oh.” The stranger turned back to the gate.',
        'Chapter Two',
        f'“This way,” said Vera. She avoided turning her back to this {description}.',
        'The passage was empty.',
        '“Do you want us to wait?” Vera said. “Do you want us to stay here?”',
        '“No need.”',
        'Vera hesitated.',
        '“It would be easy,” said Vera. “We can just wait by the door.”',
        "The stranger shrugged as though saying, 'suit yourself'.",
    ]
    doc = Document('The gate','text','chapter-escort-with-printed-name',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    roles = {'vera':{'label':'Vera'},'jonas':{'label':'Jonas'}}
    result = plan(doc,{'full_cast':{'roles':roles}})
    quotes = {part['block']:q for q in result['full_cast']['quotation_fragments'] for part in q['parts']}
    assert quotes['5']['speaker']=='jonas'
    assert (quotes['10']['speaker']=='jonas')==same_traveler
    assert quotes['13'].get('narrative_use',{}).get('kind')=='unspoken'


@pytest.mark.parametrize('owns_blood',[True,False])
def test_notice_of_own_blood_grounds_the_returning_speakers_reassurance(owns_blood):
    ending = 'her own blood' if owns_blood else 'someone else’s blood'
    texts = [
        f'As Mara approached, she glanced down. Her coat was bloody. She realized it was {ending}.',
        '“I’m fine,” she said. Still, they stared at her, unable to speak.',
    ]
    doc = Document('The gate','text','injured-reassurance',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    roles = {'mara':{'label':'Mara'}}
    old = plan(doc,{'full_cast':{'roles':roles}},rule_revision='faithful-328')
    result = plan(doc,{'full_cast':{'roles':roles}})
    quote, = result['full_cast']['quotation_fragments']
    if owns_blood:
        assert quote['speaker']=='mara' and quote['basis']=='verified_cast_report'
    else:
        assert [quote]==old['full_cast']['quotation_fragments']


@pytest.mark.parametrize('same_scene',[True,False])
def test_descriptive_reporting_follows_the_person_just_seen(same_scene):
    paragraphs = [
        'She spotted movement. It was Celia, pushing against the gate. It did not budge.',
        *([] if same_scene else ['***']),
        '“Oh,” the girl whispered, wide-eyed.',
        '“You ready?” said Mara.',
        '“Yup, be right there!”',
        'They continued up the lane.',
    ]
    doc = Document('The gate','text','observed-descriptive-speaker',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    roles = {'celia':{'label':'Celia'},'mara':{'label':'Mara'}}
    result = plan(doc,{'full_cast':{'roles':roles}})
    first,_,reply = result['full_cast']['quotation_fragments']
    if same_scene:
        assert [first['speaker'],reply['speaker']]==['celia','celia']
    else:
        assert first['speaker']!='celia'
        assert reply['speaker']!='celia'
    assert next(line for line in result['utterances'] if 'wide-eyed' in line['text'])['cast']['speaker']=='narrator'


@pytest.mark.parametrize('last,expected',[
    ('“You’ve got this!” he called.','ellis'),
    ('“What time is it?” he asked.',None),
])
def test_concerned_partner_retains_the_voice_through_a_directed_gesture(last,expected):
    paragraphs = [
        'Ellis looked at him, worried. “Will you be all right?”',
        '“Yes.”',
        f'“Oh.” A pause. “Okay!” He gave Arun a thumbs-up. {last}',
    ]
    doc = Document('The gate','text','concerned-gesture-exchange',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    roles = {'ellis':{'label':'Ellis'},'arun':{'label':'Arun'}}
    result = plan(doc,{'full_cast':{'roles':roles}})
    quotes = result['full_cast']['quotation_fragments']
    if expected:
        assert [q['speaker'] for q in quotes]==['ellis','arun','ellis','ellis','ellis']
    else:
        assert all(q.get('basis')!='verified_cast_report' for q in quotes[2:])


def test_the_nodding_listener_does_not_inherit_the_coachs_next_instruction():
    paragraphs = [
        '“I need you to trust me. Can you do that?”',
        'Elias nodded, still trembling. “Good. Close your eyes. In. Out. In… out.”',
        'To Elias, it felt as though a voice was washing over him. He felt Mira’s steady hands.',
    ]
    doc = Document('The gate','text','breathing-instructions-after-nod',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    roles = {'elias':{'label':'Elias'},'mira':{'label':'Mira'}}
    result = plan(doc,{'full_cast':{'roles':roles}})
    quotes = result['full_cast']['quotation_fragments']
    assert [q['speaker'] for q in quotes]==['mira','mira']
    assert all(line['cast']['speaker']=='narrator' for line in result['utterances']
               if 'Elias nodded' in line['text'])


@pytest.mark.parametrize('reprise',[True,False])
def test_repeated_reassurance_uses_the_named_listener_and_coach(reprise):
    paragraphs = [
        '“Listen. We are going to finish. I promise.”',
        'Celia swallowed and nodded. “Okay.”',
        '“Say it.”',
        '“We’re—we’re going to finish.”',
        'Idris frowned. “Say it like you mean it.”',
        '“We’re going to finish!”',
        '“We will see this through, won’t we?”',
        '“Yes!”',
        '“We will see this through. And we will go home.”' if reprise else '“It is late. It is time to go home.”',
        '“Yes!” When Celia looked up, her eyes were watery.',
    ]
    doc = Document('The gate','text','repeated-reassurance-exchange',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    roles = {'celia':{'label':'Celia'},'idris':{'label':'Idris'}}
    result = plan(doc,{'full_cast':{'roles':roles}})
    quotes = result['full_cast']['quotation_fragments']
    if reprise:
        assert [quotes[i]['speaker'] for i in (3,5,6,7,9)]==['celia','celia','idris','celia','celia']
    else:
        assert not any(q.get('basis')=='verified_cast_report' for q in quotes)


@pytest.mark.parametrize('name_reveal,expected',[
    ('Daniel Rose','daniel'),
    ('Peter Rose',None),
])
def test_self_encouragement_uses_the_name_immediately_confirmed_in_the_source(name_reveal,expected):
    lines = [
        'It was a young boy with his eyes shut, crouching next to the garden wall. '
        '“You can do this,” the boy whispered. “Come on, Daniel. You can do this!”',
        'He trembled and held on to the wall. “Come on!”',
        name_reveal,
    ]
    doc = Document('The garden','text','self-encouragement-name-confirmation',[
        Block(str(i),line,{}) for i,line in enumerate(lines)])
    result = plan(doc,{'full_cast':{'roles':{'daniel':{'label':'Daniel'}}}})
    first = result['full_cast']['quotation_fragments'][:2]
    if expected:
        assert [q['speaker'] for q in first]==[expected,expected]
        assert [part['block'] for part in first[0]['attribution_witness']['parts']]==['0','1','2']
    else:
        assert all(q['speaker']!='daniel' for q in first)


@pytest.mark.parametrize('look,expected',[
    ('staring at her, eyes wide.','kevin'),
    ('looking at the clock.',''),
])
def test_surprised_speaker_and_named_listener_keep_their_respective_turns(look,expected):
    lines = [
        f'She found Kevin {look} “Wow…”',
        '“What?”',
        '“Lena, that was amazing!” he said earnestly.',
        '“…Thanks?”',
    ]
    doc = Document('The garden','text','surprise-and-vocative',[
        Block(str(i),line,{}) for i,line in enumerate(lines)])
    roles = {'lena':{'label':'Lena'},'kevin':{'label':'Kevin'}}
    result = plan(doc,{'full_cast':{'roles':roles}})
    before = plan(doc,{'full_cast':{'roles':roles}},rule_revision='faithful-326')
    quotes = result['full_cast']['quotation_fragments']
    if expected:
        assert [q['speaker'] for q in quotes]==[expected,'lena',expected,'lena']
        assert all(q['basis']=='verified_cast_report' for q in quotes)
    else:
        assert quotes==before['full_cast']['quotation_fragments']
    assert [q['parts'] for q in quotes]==[q['parts'] for q in before['full_cast']['quotation_fragments']]


def test_mixed_exclamation_closes_before_a_complete_question_and_addressed_answer():
    lines = [
        'She saw Kevin looking at her, eyes wide. “Wow…"',
        '"What?"',
        '“Lena, that was amazing!" he said earnestly.',
        '“…Thanks?”',
    ]
    doc = Document('The garden','text','mixed-delimiter-interruption',[
        Block(str(i),line,{}) for i,line in enumerate(lines)])
    roles = {'lena':{'label':'Lena'},'kevin':{'label':'Kevin'}}
    result = plan(doc,{'full_cast':{'roles':roles}})
    quotes = result['full_cast']['quotation_fragments']
    assert [q['speaker'] for q in quotes]==['kevin','lena','kevin','lena']
    assert [lines[int(part['block'])][part['start']:part['end']]
            for q in quotes for part in q['parts']]==[
                '“Wow…"','"What?"','“Lena, that was amazing!"','“…Thanks?”']
    assert all(line['cast']['speaker']=='narrator' for line in result['utterances']
               if 'She saw' in line['text'] or 'he said earnestly' in line['text'])


@pytest.mark.parametrize('outcome,expected',[
    ('No one took her up on it.','celia'),
    ('Everyone went with her.',None),
])
def test_unaccepted_invitation_uses_the_person_explicitly_left_alone(outcome,expected):
    doc = Document('The garden','text','unaccepted-invitation',[
        Block('offer','“If anybody wants to join me, I’m still here! Anyone?”',{}),
        Block('response',outcome,{}),
        Block('result','Celia was left standing there alone.',{}),
    ])
    result = plan(doc,{'full_cast':{'roles':{'celia':{'label':'Celia'}}}})
    quote, = result['full_cast']['quotation_fragments']
    assert quote['speaker']==expected


def test_comma_separated_adjectives_stay_inside_the_reporting_subject():
    text = '“There he is!” cried a short, red-haired woman.'
    doc = Document('The garden','text','coordinated-nominal-report',[Block('call',text,{})])
    result = plan(doc,{'full_cast':{}})
    quote, = result['full_cast']['quotation_fragments']
    assert quote['surface_label']=='a short, red-haired woman'
    assert quote['basis']=='explicit_reporting_clause'
    assert next(line for line in result['utterances'] if 'red-haired' in line['text'])['cast']['speaker']=='narrator'


@pytest.mark.parametrize('competing_reveal',[False,True])
def test_distinctive_clothing_requires_one_later_named_speaker(competing_reveal):
    lines = [
        '“You went without me,” rumbled a tall man in a green velvet coat.',
        'The rain continued outside.',
        '***',
        'The porter in a green velvet coat—Linus Calder, the night guard—spoke up.',
        '“I’ll check,” he said.',
    ]
    if competing_reveal:
        lines.extend([
            'The locksmith in a green velvet coat—Miles Dean, their neighbor—spoke up.',
            '“I can help,” he said.',
        ])
    doc = Document('Night shift','text','distinctive-clothing',[
        Block(str(i),line,{}) for i,line in enumerate(lines)])
    config = {'roles':{'linus':{'label':'Linus'},'miles':{'label':'Miles'}}}
    result = plan(doc,{'full_cast':config})
    first = result['full_cast']['quotation_fragments'][0]
    assert first['speaker']==(None if competing_reveal else 'linus')


def test_cast_keeps_caption_and_parenthetical_punctuation_with_speech():
    texts = [
        '[Illustration: Anthea suddenly screamed, "It\'s alive!"]',
        '"No, they won\'t," Anthea said ("Oh, my Lamb, don\'t cry any more"); "I am here."',
    ]
    doc = Document('Story','text','source',[Block(str(i),text,{}) for i,text in enumerate(texts)])
    spans = [{'block':str(i),'start':match.start(),'end':match.end(),'speaker':'anthea',
              'reason':'Anthea has the printed lines.','expected_source_sha256':digest(match[0].encode())}
             for i,text in enumerate(texts) for match in re.finditer('"[^"]+"',text)]
    result = plan(doc,{'full_cast':{'roles':{'anthea':{'label':'Anthea'}},'spans':spans}},
                  rule_revision='faithful-101')
    units = result['utterances']
    assert all(any(char.isalnum() for char in unit['text']) for unit in units)
    assert any(unit['cast']['label']=='Anthea' and unit['text'].endswith('alive!"') for unit in units)
    assert any(unit['cast']['label']=='Anthea' and unit['text'].endswith('more"') for unit in units)
    assert ''.join(''.join(unit['text'].split()) for unit in units)==''.join(
        ''.join(text.split()) for text in (texts[0][:-1],texts[1].replace(');','')))
    assert [row['source'] for row in result['decisions']]==texts
    for unit in units:
        part, = unit['cast']['reading_parts']
        assert texts[int(part['block'])][part['start']:part['end']]==unit['text']


@pytest.mark.parametrize('tag',['screamed the Gryphon.','the Gryphon screamed.'])
def test_attached_outcry_keeps_the_explicit_actor_and_narrated_report(tag):
    from audiobook.pronunciation import words

    source = f'“Swim after them!” {tag}'
    doc = Document('Story','text','edition',[Block('body',source,{})])
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-168')
    after = plan(doc,{'full_cast':{}})
    actor,report = after['utterances']
    assert actor['cast']['label']=='the Gryphon'
    assert actor['text']=='“Swim after them!”'
    assert report['cast']['kind']=='reporting_clause'
    assert report['cast']['speaker']=='narrator' and report['text']==tag
    assert words(' '.join(unit['text'] for unit in before['utterances']))==words(source)
    assert words(' '.join(unit['text'] for unit in after['utterances']))==words(source)
    old, = before['full_cast']['quotation_fragments']
    new, = after['full_cast']['quotation_fragments']
    assert old['speaker'] is None and new['basis']=='explicit_reporting_clause'
    assert old['parts']==new['parts']


def test_unattached_outcry_keeps_the_previous_owner_and_narration():
    lines = ['“Take the boat,” said Alice.',
             'Alice saw the title “Last Chance”. The Gryphon screamed at the sea.']
    doc = Document('Story','text','edition',[Block(str(index),line,{}) for index,line in enumerate(lines)])
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-168')
    after = plan(doc,{'full_cast':{}})
    assert before['full_cast']['quotation_fragments']==after['full_cast']['quotation_fragments']
    assert [(unit['text'],unit['cast']['speaker']) for unit in before['utterances']]==[
        (unit['text'],unit['cast']['speaker']) for unit in after['utterances']]


@pytest.mark.parametrize('after,expected',[
    ('She clutched her arm and staggered.', 'mira'),
    ('She grabbed his arm and staggered.', None),
    ('Nora clutched her arm and staggered.', None),
])
def test_named_outcry_and_physical_follow_through_anchor_the_bare_question(after,expected):
    paragraphs = ('The latch snapped. Mira screamed.', '“What did you do?!”', after)
    doc = Document('The door','text','named-outcry-and-reaction',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{'roles':{'mira':{'label':'Mira'},'nora':{'label':'Nora'}}}})
    q, = result['full_cast']['quotation_fragments']
    assert q['speaker']==expected
    if expected:
        assert q['basis']=='verified_cast_report'
        for part in q['attribution_witness']['parts']:
            block = paragraphs[int(part['block'])]
            assert part['visible_sha256']==digest(block[part['start']:part['end']].encode())
        assert [part['block'] for part in q['attribution_witness']['parts']]==['0','1','2']
        assert [(u['text'],u['cast']['speaker']) for u in result['utterances']]==[
            (paragraphs[0],'narrator'),(paragraphs[1],'mira'),(paragraphs[2],'narrator')]


def test_outcry_anchors_its_own_turn_without_inheriting_the_previous_reply():
    text = [
        '“Look at that, James and Mr. Crawley,” cried Mrs. Bute, pointing at the scared figure.',
        '“He gave ’em me; he gave ’em me!” she cried.',
        '“Gave them you, you abandoned creature!” screamed Mrs. Bute. “Bear witness, Mr. Crawley.”',
        'Betsy Horrocks flung herself down on her knees.',
    ]
    doc = Document('Story','text','edition',[Block(str(index),line,{}) for index,line in enumerate(text)])
    reading = plan(doc,{'full_cast':{}})
    cast = {unit['text']:unit['cast']['label'] for unit in reading['utterances']}
    assert cast['“Gave them you, you abandoned creature!”']=='Mrs. Bute'
    assert [speaker for line,speaker in cast.items() if line.startswith('“Bear witness,')]==['Mrs. Bute']
    quote = next(row for row in reading['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='1')
    assert quote['speaker'] is None


@pytest.mark.parametrize(('continuation','expected'), [
    (', putting his hands in his pockets and looking down at her.', 'masculine'),
    (', nodding her head towards him.', 'feminine'),
    (', putting her hands in his pockets.', None),
    (' to Jane, putting her hands in her pockets.', None),
    (', Jane putting her hands in her pockets.', None),
])
def test_cast_presentation_uses_only_the_reporting_subjects_action(continuation,expected):
    from audiobook.cast_actor import fixed_properties, project
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    source = '“Look here, Jane,” said the courier'+continuation
    document = Document('Story','text','edition',[Block('body',source,{})])
    current = plan(document,{'full_cast':{}})['full_cast']
    prior = plan(document,{'full_cast':{}},rule_revision='faithful-105')['full_cast']
    assert current['quotation_fragments']==prior['quotation_fragments']
    courier, = [row for row in current['roles'] if row['label']=='the courier']
    role = courier['id']
    dossier = current['dossiers'][role]
    rows = [row for row in dossier.get('voice_fit_evidence',[]) if row['scope']=='reporting_action']
    assert [row['value'] for row in rows]==([expected] if expected else [])
    if expected:
        proof = rows[0]['source']
        assert proof['text']==source[proof['start']:proof['end']]
        assert proof['text'].startswith('the courier,')
        assert dossier['actor_proposal']['profile']['placement']==expected
        analysis = Analysis(document,{},identity_revision=for_rules('faithful-106'),source_voice_fit=10)
        proposal,_ = project(courier,{'claims':[],'sections':[]},narration=analysis.source_presentations[role])
        assert fixed_properties(proposal)['placement']['value']==expected


@pytest.mark.parametrize(('caption','expected'),[
    ('A parent rests by the den.',[('Illustration caption. A parent rests by the den.','Narrator')]),
    ('“Wait here,” said Mira.',[
        ('Illustration caption.','Narrator'),('“Wait here,”','Mira'),('said Mira.','Narrator')]),
])
def test_deferred_caption_preserves_prepared_text_and_cast_ranges(caption,expected):
    blocks = [
        Block('earlier','The story continues.',{},chapter='First'),
        Block('picture',caption,{},chapter='First'),
        Block('later','The next chapter begins.',{},chapter='Second'),
    ]
    document = Document('Book','markdown','source',blocks)
    policy = {'full_cast':True,'document':{'source_sha256':'source','blocks':{
        'picture':{'action':'speak','verified':True,'reason':'The printed caption is separate.',
                   'expected_source_sha256':digest(caption.encode()),'placement':'caption_after_paragraph'}}}}
    result = plan(document,policy)
    assert not result['issues']
    units = [unit for unit in result['utterances'] if 'picture' in unit['sources']]
    assert [(unit['text'],unit['cast']['label']) for unit in units]==expected
    decision = next(row for row in result['decisions'] if row['block']=='picture')
    assert decision['source']==caption
    reading = decision['spoken_prefix']+decision['spoken']
    for unit in units:
        part, = unit['cast']['reading_parts']
        assert part['block']=='picture' and reading[part['start']:part['end']]==unit['text']
    selected = plan(document,{**policy,'chapters':[2]})
    assert all('picture' not in unit['sources'] for unit in selected['utterances'])
    assert not next(row for row in selected['decisions'] if row['block']=='picture').get('spoken_prefix')


def test_full_cast_rejects_a_passage_split_that_leaves_prepared_words_unused(monkeypatch):
    from audiobook import continuous

    original = continuous.passages

    def missing_end(text, **options):
        pieces = list(original(text,**options))
        pieces[-1] = {**pieces[-1],'text':pieces[-1]['text'].rsplit(' ',1)[0]}
        return pieces

    monkeypatch.setattr(continuous,'passages',missing_end)
    document = Document('Book','markdown','source',[Block('words','An ordinary complete sentence.',{})])
    with pytest.raises(Error) as error:
        plan(document,{'full_cast':True})
    assert error.value.code=='cast_coverage'


def authored_document(tmp_path):
    source = tmp_path / 'harbor.tei'
    source.write_text('''<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader>
      <profileDesc><particDesc><listPerson>
        <person xml:id="mara"><persName>Mara Reed</persName></person>
        <person xml:id="ada"><persName>Ada Reed</persName></person>
      </listPerson></particDesc></profileDesc></teiHeader><text><body>
      <div><head>The pier</head><p>Mara Reed and Ada Reed reached the bell.</p>
        <sp who="#mara"><speaker>Mara</speaker><p>Yes.</p></sp>
        <stage>The bell rang.</stage>
        <sp who="#ada"><speaker>Ada</speaker><p>Yes.</p></sp></div>
      <div><head>The crossing</head>
        <p>From the dark came a voice. <said who="#ada">Wait.</said></p>
        <p>“Keep close,” Mara whispered, “until the bell rings.”</p>
        <p>Ada <said who="#ada" direct="false" aloud="false">thought that the pier was too far away.</said></p>
      </div></body></text></TEI>''')
    return source, inspect_source(source)


def test_authored_roles_preserve_words_repeated_turns_and_narrator(tmp_path):
    _, doc = authored_document(tmp_path)
    solo = plan(doc)
    cast = plan(doc, {'full_cast':{}})
    assert not cast['issues'] and not cast['full_cast']['fallbacks']
    assert ' '.join(u['text'] for u in solo['utterances']) == ' '.join(u['text'] for u in cast['utterances'])
    assert [(u['text'],u['cast']['label']) for u in cast['utterances'] if u['text'] == 'Yes.'] == [
        ('Yes.','Mara Reed'), ('Yes.','Ada Reed')]
    assert next(u for u in cast['utterances'] if u['text'] == 'Wait.')['cast']['label'] == 'Ada Reed'
    assert [(u['text'],u['cast']['label']) for u in cast['utterances'] if 'Keep close' in u['text']
            or 'Mara whispered' in u['text'] or 'until the bell rings' in u['text']] == [
                ('“Keep close,”','Mara Reed'), ('Mara whispered,','Narrator'),
                ('“until the bell rings.”','Mara Reed')]
    assert all(u['cast']['speaker'] == 'narrator' for u in cast['utterances']
               if u['text'] in ('Mara','Ada','The bell rang.') or 'thought that' in u['text'])
    assert 'full_cast' not in solo and solo['schema_version'] == 1
    assert cast['schema_version'] == 2


def test_chapter_projection_keeps_the_whole_book_cast(tmp_path):
    _, doc = authored_document(tmp_path)
    whole = plan(doc, {'full_cast':{}})
    chapter = plan(doc, {'full_cast':{}, 'chapters':[2]})
    assert whole['full_cast']['roles'] == chapter['full_cast']['roles']
    assert whole['full_cast']['dossiers'] == chapter['full_cast']['dossiers']
    assert [u['cast'] for u in whole['utterances'] if u['chapter'] == 'The crossing'] == [
        u['cast'] for u in chapter['utterances']]


@pytest.mark.parametrize('tag', [
    'Mira began, raising her eyes from the floor, after a moment’s consideration,',
    'began Mira,',
])
def test_named_onset_preserves_both_halves_and_narrates_the_report(tag):
    doc = Document('The bell','text','edition',[
        Block('source',f'“I came,” {tag} “to ask you about the bell.”',{})])
    compiled = plan(doc,{'full_cast':{}})
    rows = compiled['utterances']
    assert [(row['text'],row['cast']['label']) for row in rows]==[
        ('“I came,”','Mira'),(tag,'Narrator'),('“to ask you about the bell.”','Mira')]
    first,second = compiled['full_cast']['quotation_fragments']
    assert first['turn']==second['turn']
    assert first['basis']==second['basis']=='explicit_reporting_clause'
    older = plan(doc,{'full_cast':{}},rule_revision='faithful-70')
    assert all(q.get('basis')!='explicit_reporting_clause' for q in older['full_cast']['quotation_fragments'])


def test_named_onset_cannot_take_ownership_across_an_interruption():
    doc = Document('The bell','text','edition',[
        Block('source','“I came,” Mira began, raising her hand, while Jon replied, “stay where you are.”',{})])
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-70')
    after = plan(doc,{'full_cast':{}})
    assert after['full_cast']['quotation_fragments']==before['full_cast']['quotation_fragments']


def test_standalone_reporting_colon_assigns_only_the_adjacent_quotation(tmp_path):
    source = tmp_path/'case.txt'
    source.write_text('Mr. Bounderby, very red and uncomfortable, resumed:\n\n“Try it, ma’am.”\n\n'
                      'Then Mira replied:\n\n“I have already tried.”\n\n'
                      'Mira called out:\n\nA tray crashed to the floor.\n\n“What was that?”\n\n'
                      'Mira replied:\n\n“No,” said Jon.', encoding='utf-8')
    doc = inspect_source(source)
    reading = plan(doc,{'full_cast':True})
    by_text = {unit['text']:unit for unit in reading['utterances']}
    assert by_text['“Try it, ma’am.”']['cast']['label']=='Mr. Bounderby'
    assert by_text['“I have already tried.”']['cast']['label']=='Mira'
    assert by_text['“No,”']['cast']['label']=='Jon'
    assert all(u['cast']['label']!='Mira' for text,u in by_text.items() if 'What was that' in text)
    reporting, = (u for u in reading['utterances'] if 'very red and uncomfortable, resumed:' in u['text'])
    assert reporting['cast']['speaker']=='narrator'
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-74')
    original = [u for u in previous['utterances'] if 'Try it' in u['text']]
    assert len(original)==1 and original[0]['cast']['label']!='Mr. Bounderby'


def test_preposed_reporting_connectives_stay_in_narration(tmp_path):
    source = tmp_path/'connectives.txt'
    source.write_text('“Wait for me,” said Jock. Then Jock said, “Take the lantern.”\n\n'
                      'But Jock asked, “Where are we going?”\n\n'
                      'Presently Jock replied: “I see the gate.”',encoding='utf-8')
    doc = inspect_source(source)
    reading = plan(doc,{'full_cast':True})
    actors = [role for role in reading['full_cast']['roles'] if role['id']!='narrator']
    assert [role['label'] for role in actors]==['Jock']
    by_text = {row['text']:row['cast'] for row in reading['utterances']}
    assert by_text['“Wait for me,”']['speaker']==actors[0]['id']
    for quote,report in [('“Take the lantern.”','said Jock. Then Jock said,'),
                         ('“Where are we going?”','But Jock asked,'),
                         ('“I see the gate.”','Presently Jock replied:')]:
        assert by_text[quote]['speaker']==actors[0]['id']
        assert by_text[report]['speaker']=='narrator'
    old = plan(doc,{'full_cast':True},rule_revision='faithful-75')
    assert {role['label'] for role in old['full_cast']['roles']} >= {'But Jock','Then Jock','Presently Jock'}


def test_postposed_reporting_name_keeps_its_internal_capitalized_letters(tmp_path):
    source = tmp_path/'names.txt'
    source.write_text('“We can wait,” said McBryde sadly.\n\n'
                      '“We must help one another,” said Mrs. McBryde.',encoding='utf-8')
    doc = inspect_source(source)
    result = plan(doc,{'full_cast':True})
    voices = {u['text']:u['cast']['label'] for u in result['utterances'] if u['text'].startswith('“')}
    assert voices=={'“We can wait,”':'McBryde','“We must help one another,”':'Mrs. McBryde'}
    assert {r['label'] for r in result['full_cast']['roles']}=={'Narrator','McBryde','Mrs. McBryde'}


@pytest.mark.parametrize('surname',['van der Luyden','de la Cruz','von Braun'])
def test_titled_surnames_with_particles_keep_distinct_people_in_the_roster(tmp_path,surname):
    source = tmp_path/'names.txt'
    source.write_text(f'“I can go first,” said Mrs. {surname}.\n\n'
                      f'“I can wait,” Mr. {surname} answered.',encoding='utf-8')
    doc = inspect_source(source)
    result = plan(doc,{'full_cast':True})
    old = plan(doc,{'full_cast':True},rule_revision='faithful-80')
    voices = {row['text']:row['cast']['label'] for row in result['utterances']}
    assert voices=={'“I can go first,”':f'Mrs. {surname}',f'said Mrs. {surname}.':'Narrator',
                    '“I can wait,”':f'Mr. {surname}',f'Mr. {surname} answered.':'Narrator'}
    assert ' '.join(row['text'] for row in old['utterances'])==' '.join(voices)
    assert {row['label'] for row in result['full_cast']['roles']}=={'Narrator',f'Mrs. {surname}',f'Mr. {surname}'}


def test_narrated_subject_resolves_a_pronoun_without_taking_the_reporting_words(tmp_path):
    source = tmp_path/'clock.txt'
    source.write_text('After a pause, Nora pulled out her watch. “I have time,” she murmured, '
                      '“and I can walk to the station.”\n\n“Bring your umbrella,” Nora said.',
                      encoding='utf-8')
    doc = inspect_source(source)
    result = plan(doc,{'full_cast':{}})
    first,second,_ = result['full_cast']['quotation_fragments']
    assert first['speaker']==second['speaker'] and first['turn']==second['turn']
    assert first['basis']==second['basis']=='cast_exchange'
    assert [(unit['text'],unit['cast']['label']) for unit in result['utterances'][:4]]==[
        ('After a pause, Nora pulled out her watch.','Narrator'),('“I have time,”','Nora'),
        ('she murmured,','Narrator'),('“and I can walk to the station.”','Nora')]
    blocks = {block.id:block.source for block in doc.blocks}
    parts = second['attribution_witness']['parts']
    assert [blocks[p['block']][p['start']:p['end']].strip() for p in parts]==[
        'After a pause, Nora pulled out her watch.','“I have time,”','she murmured,',
        '“and I can walk to the station.”']


@pytest.mark.parametrize('report,pause,expected',[
    ('continued','There was a pause.','Ivo'),
    ('said','There was a pause.','the man'),
    ('continued','She paused for a moment.','the man'),
])
def test_named_turns_ground_a_generic_continuation_at_its_own_occurrence(report,pause,expected):
    paragraphs = [
        '“The pier is closed,” said Ivo.',
        f'“The current is strong,” the man {report}. {pause} “Wait for the rope,” said Ivo.',
        'Later, on the other bank, a man called out.',
        '“Can you see me?” said the man.',
    ]
    doc = Document('The crossing','text','named-surroundings-and-continuation',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {r['id']:r['label'] for r in cast['roles']}
    first,lead,tail,other = cast['quotation_fragments']
    assert [labels[q['speaker']] for q in (first,lead,tail,other)]==['Ivo',expected,'Ivo','the man']
    if expected=='Ivo':
        assert lead['basis']=='verified_cast_report'
        assert [p['block'] for p in lead['attribution_witness']['parts']]==['0','1']
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if u['text'].startswith('the man '))


def test_named_listener_and_continued_report_keep_one_full_name_actor():
    blocks = [
        '“I can join,” said Ada Mercer.', '“I can wait,” said Mr. Holt.',
        'Ada Mercer looked at him.', '“You called it a ‘delay.’ You must tell me the truth, Ada Mercer.”',
        '“What do you want me to say?” asked Ada.',
        'Ada greeted us, and explained the reason for the delay.',
        '“You will understand, Holt,” she added, “that we can only stay an hour.”',
    ]
    doc = Document('The meeting','text','edition',[Block(str(i),text,{}) for i,text in enumerate(blocks)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-82')
    after = plan(doc,{'full_cast':True})
    cast = after['full_cast']
    role, = [row for row in cast['roles'] if row['label'].startswith('Ada')]
    assert role['aliases']==['Ada Mercer','Ada']
    link, = [row for row in cast['identity_links'] if row['basis']=='addressed_full_name']
    assert link['role']==role['id']
    assert [blocks[int(p['block'])][p['start']:p['end']] for p in link['evidence']]==[
        'Ada Mercer','Ada Mercer','Ada']
    assert [(row['text'],row['cast']['label']) for row in after['utterances'][-3:]]==[
        ('“You will understand, Holt,”','Ada Mercer'),('she added,','Narrator'),
        ('“that we can only stay an hour.”','Ada Mercer')]
    first,second = cast['quotation_fragments'][-2:]
    assert first['turn']==second['turn'] and first['basis']==second['basis']=='cast_exchange'
    assert ' '.join(unit['text'] for unit in after['utterances'])==' '.join(
        unit['text'] for unit in before['utterances'])


@pytest.mark.parametrize('possessive',["’s","'s","’"," s"])
def test_named_voice_interruption_owns_the_following_pronoun_tagged_quote(possessive):
    blocks = ['“Permit me,” said Silas.', '“We have time,” said Victor.',
              f'We turned back to our books. Suddenly, however, Silas{possessive} voice cut in upon us.',
              '“May I join you?” he asked.']
    doc = Document('The invitation','text','edition',[Block(str(i),text,{}) for i,text in enumerate(blocks)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-83')
    after = plan(doc,{'full_cast':True})
    assert [(row['text'],row['cast']['label']) for row in after['utterances'][-2:]]==[
        ('“May I join you?”','Silas'),('he asked.','Narrator')]
    witness = after['full_cast']['quotation_fragments'][-1]['attribution_witness']['parts']
    assert [blocks[int(p['block'])][p['start']:p['end']].strip() for p in witness]==[
        f'Suddenly, however, Silas{possessive} voice cut in upon us.','“May I join you?”','he asked.']
    assert ' '.join(row['text'] for row in after['utterances'])==' '.join(
        row['text'] for row in before['utterances'])


def test_narrated_turn_can_survive_a_joint_action_with_the_narrator():
    blocks = ['“I am listening,” said Marcus.', '“Do go on,” said Astrid.',
              'We finished our soup and Astrid told us a joke. She smiled and lowered her head, and we clinked glasses. '
              '“All in good fun,” she said. “May we begin?”']
    doc = Document('A dinner','text','edition',[Block(str(i),text,{}) for i,text in enumerate(blocks)])
    after = plan(doc,{'full_cast':True})
    first,last = after['full_cast']['quotation_fragments'][-2:]
    assert first['speaker']==last['speaker'] and first['turn']==last['turn']
    assert first['basis']==last['basis']=='cast_exchange'
    assert [(row['text'],row['cast']['label']) for row in after['utterances'][-3:]]==[
        ('“All in good fun,”','Astrid'),('she said.','Narrator'),('“May we begin?”','Astrid')]


@pytest.mark.parametrize('prose',[
    'Silas’s voice faded in the hall.',
    'We watched the door. Suddenly, however, Silas’ voice grew quiet.',
    'We ate and Astrid made a joke. She smiled and Carla winked, and we touched glasses.',
    'We ate and Astrid made a joke. She smiled and lowered her head, and we took our seats.',
])
def test_named_voice_and_joint_action_need_a_continuing_speech_subject(prose):
    blocks = ['“Permit me,” said Silas.','“We have time,” said Victor.',
              '“Do go on,” said Astrid.','“Very well,” said Carla.',
              prose,'“We can begin,” '+('he' if prose.startswith(('Silas','We watched')) else 'she')+' said.']
    doc = Document('A dinner','text','edition',[Block(str(i),text,{}) for i,text in enumerate(blocks)])
    after = plan(doc,{'full_cast':True})
    assert 'attribution_witness' not in after['full_cast']['quotation_fragments'][-1]


@pytest.mark.parametrize(('reaction','tag','supported'),[
    ('Leif looked to see if it didn’t.', 'he said.', True),
    ('Leif looked to see if it did.', 'he said.', False),
    ('Morgan looked to see if it didn’t.', 'he said.', False),
    ('Leif rubbed his eyes and left.', 'he said.', False),
    ('Leif looked to see if it didn’t.', 'said Leif.', False),
])
def test_acknowledged_reply_needs_the_caller_to_act_on_the_actual_words(reaction,tag,supported):
    from audiobook.cast_analysis import targets
    from audiobook.full_cast import Analysis

    lines = [
        '“Good morning,” said Corin.',
        '“Wait outside,” said Morgan.',
        '“Hallo, Corin!” said Leif.',
        f'Corin nodded quietly at him. “The clock may have stopped, you check if it doesn’t,” {tag}',
        reaction,
    ]
    doc = Document('The clock','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    previous = Analysis(doc,{},identity_revision=33,shared_speech=True)
    old_reply = previous.discovery['quotation_fragments'][-1]
    cast = plan(doc,{'full_cast':True})
    reply = cast['full_cast']['quotation_fragments'][-1]
    assert reply['id']==old_reply['id']
    if supported:
        actor = next(row['id'] for row in cast['full_cast']['roles'] if row['label']=='Corin')
        assert reply['speaker']==actor and reply['basis']=='cast_exchange'
        assert old_reply['id'] in {target['id'] for target in targets(previous)}
        assert [(row['text'],row['cast']['label']) for row in cast['utterances'][-3:-1]]==[
            ('“The clock may have stopped, you check if it doesn’t,”','Corin'),('he said.','Narrator')]
        proof = reply['attribution_witness']['parts']
        assert proof[0]['block']=='2' and proof[2]['block']=='4'
    else:
        assert 'attribution_witness' not in reply


@pytest.mark.parametrize(('extra','lead','address'),[
    ('“So will I,” said Ada Fox.','Ada Mercer looked at him.','You must tell me the truth, Ada Mercer.'),
    ('','Mr. Holt opened the door.','You must tell me the truth, Ada Mercer.'),
    ('','Ada Mercer looked at him.','You should speak to your neighbor, Ada Mercer, tomorrow.'),
])
def test_first_name_link_requires_a_unique_full_person_in_the_printed_exchange(extra,lead,address):
    blocks = ['“I can join,” said Ada Mercer.','“I can wait,” said Mr. Holt.']
    blocks.extend([extra] if extra else [])
    blocks.extend([lead,f'“{address}”','“What do you want me to say?” asked Ada.'])
    doc = Document('The meeting','text','edition',[Block(str(i),text,{}) for i,text in enumerate(blocks)])
    cast = plan(doc,{'full_cast':True})['full_cast']
    assert {row['label'] for row in cast['roles']} >= {'Ada','Ada Mercer'}


@pytest.mark.parametrize(('subject','separator','identity'),[
    ('The courier','--','Eugenio s our courier.'),
    ('The courier','—','Eugenio’s our courier.'),
    ('Eugenio','—','No one is in danger.'),
])
def test_parenthetical_listener_does_not_take_over_the_reporting_subject(tmp_path,subject,separator,identity):
    source = tmp_path/'courier.txt'
    source.write_text(f'“{identity}”\n\n“Does mademoiselle propose to go alone?” asked Eugenio.\n\n'
                      '“It is up to you,” said Winterbourne.\n\n'
                      f'{subject} looked for a moment at Winterbourne{separator}the latter thought he\n'
                      f'was smiling{separator}and then, solemnly, with a bow, '
                      '“As mademoiselle pleases!”\n he said.',encoding='utf-8')
    doc = inspect_source(source)
    current = plan(doc,{'full_cast':True})
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-79')
    fresh = next(row for row in current['utterances'] if 'As mademoiselle pleases' in row['text'])
    old = next(row for row in previous['utterances'] if 'As mademoiselle pleases' in row['text'])
    assert fresh['cast']['label']=='Eugenio'
    assert old['cast']['label']!='Eugenio'
    assert fresh['text']=='“As mademoiselle pleases!”'
    assert ' '.join(row['text'] for row in current['utterances'])==(
            ' '.join(row['text'] for row in previous['utterances']))
    assert any(row['text']=='he said.' and row['cast']['speaker']=='narrator' for row in current['utterances'])
    fragments = current['full_cast']['quotation_fragments']
    fresh_part = next(row for row in fragments if row['speaker']==fresh['cast']['speaker']
                      and row.get('attribution_witness'))
    texts = {block.id:block.source for block in doc.blocks}
    evidence = fresh_part['attribution_witness']['parts']
    observed = [texts[item['block']][item['start']:item['end']].strip() for item in evidence]
    assert observed[-2:]==['“As mademoiselle pleases!”','he said.']
    assert observed[-3].startswith(f'{subject} looked')
    if subject=='The courier':
        assert observed[:2]==[identity,'asked Eugenio.']


@pytest.mark.parametrize(('identity','prefix'),[
    ('“Eugenio is our courier.”\n\n“Marco is our courier.”','and then, solemnly, with a bow, '),
    ('“We saw Eugenio’s courier.”','and then, solemnly, with a bow, '),
    ('“Eugenio is our courier.”','and then Winterbourne nodded, '),
])
def test_interrupted_subject_requires_an_unambiguous_identity_and_continuation(tmp_path,identity,prefix):
    source = tmp_path/'courier.txt'
    source.write_text(f'{identity}\n\n“Can we go?” asked Eugenio.\n\n'
                      '“You may stay,” said Winterbourne.\n\n'
                      'The courier looked for a moment at Winterbourne—the latter thought he was smiling—'
                      f'{prefix}“As mademoiselle pleases!” he said.',encoding='utf-8')
    doc = inspect_source(source)
    result = plan(doc,{'full_cast':True})['full_cast']['quotation_fragments']
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-79')['full_cast']['quotation_fragments']
    assert result==previous


@pytest.mark.parametrize('prose', [
    'Alec handed her the keys.',
    'Nora closed her eyes while Beth looked away.',
])
def test_report_does_not_mistake_an_object_or_another_subject_for_the_speaker(tmp_path,prose):
    source = tmp_path/'keys.txt'
    source.write_text(f'{prose} “There is still time,” she said.\n\n'
                      '“Come along,” Nora said. “Bring the keys,” Beth answered. “I will,” Alec replied.',
                      encoding='utf-8')
    doc = inspect_source(source)
    after = plan(doc,{'full_cast':{}})['full_cast']['quotation_fragments']
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-71')['full_cast']['quotation_fragments']
    assert after==before


def test_reporting_forms_keep_the_actor_and_the_complete_narrator_clause():
    lines = [
        '“Stay low,” hissed the dockhand, a small man with a rasping voice. “The fog hides the harbor.”',
        '“I saw the light!” came the voice of the older traveling stone mason fellow. “It was faint.”',
    ]
    doc = Document('Fog at the harbor','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    current = plan(doc,{'full_cast':{}})
    previous = plan(doc,{'full_cast':{}},rule_revision='faithful-48')
    assert [u['cast']['speaker'] for u in previous['utterances']]==['narrator','narrator']
    units = [u for u in current['utterances'] if u['text']]
    assert [(u['text'],u['cast']['label']) for u in units]==[
        ('“Stay low,”','the dockhand'),
        ('hissed the dockhand, a small man with a rasping voice.','Narrator'),
        ('“The fog hides the harbor.”','the dockhand'),
        ('“I saw the light!”','the older traveling stone mason'),
        ('came the voice of the older traveling stone mason fellow.','Narrator'),
        ('“It was faint.”','the older traveling stone mason'),
    ]
    turns = current['full_cast']['dialogue_turns']
    assert [len(row['fragments']) for row in turns]==[2,2]
    assert [u['cast']['reported_turns'] for u in units if u['cast']['kind']=='reporting_clause']==[
        [turn['id']] for turn in turns]
    assert ' '.join(u['text'] for u in units)==' '.join(lines)


@pytest.mark.parametrize(('quote','tag','owner'),[
    ('“Boh! Madam Mope!”','cried the voice of John Reed; then he paused.','John Reed'),
    ('“So, cousin,”','said the cheerful voice of Richard to Ada behind me.','Richard'),
    ('“Duncan!”','said the tremulous voice of Cora, when he reached the door.','Cora'),
    ('“To humour me!”','cried the voice of the girl whom he had followed.','the girl'),
    ('“Me!”','replied the voice of the Dodger, through the key-hole.','the Dodger'),
    ('“Who is there?”','said the voice of\nBathsheba.','Bathsheba'),
    ('“Who is there?”','said the voice\nof Bathsheba.','Bathsheba'),
])
def test_voice_origin_report_keeps_the_owner_and_printed_clause(quote,tag,owner):
    source=f'{quote} {tag}'
    doc=Document('A voice in the hall','text','edition',[Block('scene',source,{})])
    current,previous=(plan(doc,{'full_cast':{}},rule_revision=rules)
                      for rules in ('faithful-121','faithful-120'))
    witness,=current['full_cast']['quotation_fragments']
    assert witness['parts']==previous['full_cast']['quotation_fragments'][0]['parts']
    roles={r['id']:r['label'] for r in current['full_cast']['roles']}
    assert roles[witness['speaker']]==owner
    mention=witness['mention']
    assert source[mention['start']:mention['end']]==owner
    assert ' '.join(row['text'] for row in current['utterances'])==' '.join(source.split())
    narration=[row['text'] for row in current['utterances'] if row['cast']['speaker']=='narrator']
    assert ' '.join(narration)==' '.join(tag.split())


@pytest.mark.parametrize('source',[
    '“It is late.” The voice of John came from the radio.',
    '“It is late!” He heard the voice of John in the passage.',
    '“It is late!” cried the voice of someone in the passage.',
    '“It is late!” cried the low voice of its owner, who stood in shadow.',
])
def test_voice_origin_requires_a_report_with_a_printed_owner(source):
    doc=Document('A voice in the hall','text','edition',[Block('scene',source,{})])
    old,new=(plan(doc,{'full_cast':{}},rule_revision=rules)
             for rules in ('faithful-120','faithful-121'))
    assert old['full_cast']['quotation_fragments']==new['full_cast']['quotation_fragments']


def test_hearing_a_new_title_keeps_an_independently_reported_short_name():
    doc=Document('At the door','text','edition',[
        Block('first','“Give me a candle,” said Lowborough.',{}),
        Block('aside','“It is in the hall,” said Lady Lowborough.',{}),
        Block('change','* * *',{},role='scene_break'),
        Block('last','“Now,” answered the low voice of Lord Lowborough.',{}),
    ])
    old,new=(plan(doc,{'full_cast':{}},rule_revision=rules)['full_cast']
             for rules in ('faithful-120','faithful-121'))
    first,lady,last=new['quotation_fragments']
    assert first['speaker']==old['quotation_fragments'][0]['speaker'] is not None
    assert lady['speaker']==old['quotation_fragments'][1]['speaker'] is not None
    names={row['id']:row['label'] for row in new['roles']}
    assert names[last['speaker']]=='Lord Lowborough'


def test_voice_origin_honorific_uses_the_established_speaker_identity():
    doc=Document('The visit','text','edition',[
        Block('early','“I saw him yesterday,” said Syed Mohammed.',{}),
        Block('later','“I think he is well,” said the voice of Mr. Syed Mohammed.',{}),
    ])
    old,new=(plan(doc,{'full_cast':{}},rule_revision=rules)['full_cast']
             for rules in ('faithful-120','faithful-121'))
    previous=old['quotation_fragments'][0]['speaker']
    assert previous is not None
    assert [row['speaker'] for row in new['quotation_fragments']]==[previous,previous]
    actor=next(row for row in new['roles'] if row['id']==previous)
    assert actor['label']=='Syed Mohammed' and 'Mr. Syed Mohammed' in actor['aliases']


@pytest.mark.parametrize(('tag','owner'),[
    ('said the deep and rather sarcastic voice of Mr. Rochester, proceeding from the chair.', 'Mr. Rochester'),
    ('replied the quiet but still familiar voice of Mira from the next room.', 'Mira'),
    ('said the girl, in the low voice of alarm.', 'the girl'),
    ('said the girl, in the quiet but very distinct voice of the watchman.', 'the girl'),
])
def test_coordinated_voice_manner_keeps_the_grammatical_speaker(tag,owner):
    quote='“Come in,”'
    doc=Document('At the door','text','edition',[Block('scene',f'{quote} {tag}',{})])
    old,book=(plan(doc,{'full_cast':{}},rule_revision=rules) for rules in ('faithful-121','faithful-122'))
    assert ' '.join(u['text'] for u in book['utterances'])==' '.join(u['text'] for u in old['utterances'])
    witness,=book['full_cast']['quotation_fragments']
    roles={role['id']:role['label'] for role in book['full_cast']['roles']}
    assert roles[witness['speaker']]==owner
    assert all(u['cast']['speaker']=='narrator' for u in book['utterances'][1:])


@pytest.mark.parametrize(('opening','following','role'),[
    ('“Boh!” cried the voice of John Reed; then he paused: he found the room empty.',
     '“Where is she!” he continued. “Lizzy! Georgy!”','John Reed'),
    ('“I am sure,” said Mrs. Cosham, rather tartly.',
     '“My sister,” she continued, “has a different story, so far--”','Mrs. Cosham'),
    ('“Try,” said Mr. Bruff, after a moment’s consideration.',
     '“You may find him,” he continued, rising, “before it gets dark.”','Mr. Bruff'),
    ('“Open it,” said the deep and rather sarcastic voice of Mr. Rochester, proceeding from the chair.',
     '“And mind,” he continued, “pay attention to the label.”','Mr. Rochester'),
])
def test_resumed_report_keeps_same_speaker_and_source_witness(opening,following,role):
    across = 'then he paused' in opening
    blocks = ([Block('opening',opening,{}),Block('return',following,{})] if across
              else [Block('exchange',opening+' '+following,{})])
    doc = Document('The visit','text','edition',blocks)
    previous,current = (plan(doc,{'full_cast':True},rule_revision=rules)
                        for rules in ('faithful-122','faithful-123'))
    before,after = (book['full_cast']['quotation_fragments'] for book in (previous,current))
    assert [r['parts'] for r in before]==[r['parts'] for r in after]
    assert ' '.join(u['text'] for u in previous['utterances'])==' '.join(u['text'] for u in current['utterances'])
    labels = {r['id']:r['label'] for r in current['full_cast']['roles']}
    assert all(labels[part['speaker']]==role for part in after)
    assert after[1]['turn']==after[2]['turn']!=after[0]['turn']
    evidence = after[1]['attribution_witness']['parts']
    print_by_block = {block.id:block.source for block in blocks}
    witness = [print_by_block[p['block']][p['start']:p['end']] for p in evidence]
    assert witness[-1].rstrip().casefold().endswith('continued'+('.' if across else ','))
    assert role in witness[1]
    if 'rising' in following:
        assert any('rising' in row['text'] and row['cast']['speaker']=='narrator'
                   for row in current['utterances'])


@pytest.mark.parametrize(('opening','gap','tag','blocks'),[
    ('“Go on,” Katharine observed,',' as he paused.','he continued.',True),
    ('“Wait, John Reed,” said Ben;',' then he paused.','he continued.',True),
    ('“Try,” said Mr. Bruff.',' Mrs. Elton nodded.','he continued.',True),
    ('“Try,” said Mr. Bruff,',' after a moment’s consideration.','she continued.',False),
    ('“Wait,” said Ben;',' then he paused: she looked at the door.','he continued.',True),
    ('“Do you know?” asked Ben;',' then he paused.','he continued.',True),
    ('“Really, do ye?” said Gabriel,',' gravely.','she continued, with reckless frankness;',False),
])
def test_resumed_report_leaves_role_changes_for_separate_source_evidence(opening,gap,tag,blocks):
    first = opening+gap
    words = '“No.”' if opening.startswith('“Do you know?') else '“I have decided.”'
    final = f'{words} {tag}'
    document = Document('The visit','text','edition',[
        *([Block('first',first,{}),Block('second',final,{})] if blocks
          else [Block('passage',first+' '+final,{})]),
        Block('third','“Now,” said John Reed.',{}),
    ])
    before,after = (plan(document,{'full_cast':True},rule_revision=rules)['full_cast']['quotation_fragments']
                    for rules in ('faithful-122','faithful-123'))
    assert [p['speaker'] for p in after]==[p['speaker'] for p in before]


@pytest.mark.parametrize(('x','expected'),[(44,True),(70,False)])
def test_resumed_report_preserves_speech_across_native_pdf_lines(tmp_path,x,expected):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path/'departing.pdf'
    pdf = Canvas(str(path),pagesize=(612,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(44,720,'“I am not surprised,” said Leslie, musingly.')
    pdf.drawString(x,701,'“Well, I suppose,” he continued, after a pause, “there is no')
    pdf.drawString(x,682,'use in speculating now. The hour is late.”')
    pdf.save()
    doc = inspect_source(path)
    old = plan(doc,{'full_cast':True},rule_revision='faithful-122')
    new = plan(doc,{'full_cast':True})
    assert ' '.join(u['text'] for u in new['utterances'])==' '.join(u['text'] for u in old['utterances'])
    opening,first,last = new['full_cast']['quotation_fragments']
    assert first['speaker']==last['speaker']==(opening['speaker'] if expected else None)
    if expected:
        assert first['turn']==last['turn']
        assert any('after a pause' in u['text'] and u['cast']['speaker']=='narrator'
                   for u in new['utterances'])


@pytest.mark.parametrize(('source','aside','actor'),[
    ('“Lizzy! Georgy! (calling to his sisters) Tell mother I am coming!” said John Reed.',
     '(calling to his sisters)','John Reed'),
    ('“You saw her, (turning to Mr. Knightley,) and I did too,” said Emma.',
     '(turning to Mr. Knightley,)','Emma'),
    ("“Shan’t I? (looking round with the expectation of everybody's assent)—Do not you all think I shall?” said Miss Bates.",
     "(looking round with the expectation of everybody's assent)",'Miss Bates'),
])
def test_embedded_action_keeps_the_narrator_and_spoken_ownership(source,aside,actor):
    from audiobook.cast_evidence import scan
    from audiobook.full_cast import Analysis

    doc = Document('The exchange','text','edition',[Block('exchange',source,{})])
    previous,current = (plan(doc,{'full_cast':True},rule_revision=rules)
                        for rules in ('faithful-123','faithful-124'))
    old, = previous['full_cast']['quotation_fragments']
    new, = current['full_cast']['quotation_fragments']
    assert (new['parts'],new['speaker'],new['turn'])==(old['parts'],old['speaker'],old['turn'])
    spoken = lambda book: re.findall(r"\w+(?:['’]\w+)?|[^\w\s]",' '.join(u['text'] for u in book['utterances']))
    assert spoken(current)==spoken(previous)
    head,narration,tail,report = current['utterances']
    assert [u['cast']['label'] for u in (head,narration,tail,report)]==[actor,'Narrator',actor,'Narrator']
    assert head['cast']['source_turns']==tail['cast']['source_turns']==[new['turn']]
    assert all(u['cadence']['kind']=='reporting_clause' for u in (head,narration))
    part, = new['narrated_actions']
    assert source[part['start']:part['end']]==aside
    graph = Analysis(doc,{},shared_speech=True)
    _,windows = scan(graph,whole_edition=True)
    marked = [mark for row in windows for mark in row['speech'] if mark['speaker']==new['speaker']]
    assert len(marked)==2
    assert all(mark['end']<=part['start'] or part['end']<=mark['start'] for mark in marked)


@pytest.mark.parametrize('source',[
    '“His worst habit, (calling to his sisters), was the reason the neighbors left,” said Mira.',
    '“She started, (turning to Emma) and left,” said Mira.',
    '“Keep going, (turning to his notes), and look for the map.” said Mira.',
    '“I have changed my mind (and I hope you will too),” said Mira.',
])
def test_embedded_action_preserves_spoken_parentheses(source):
    doc = Document('The exchange','text','edition',[Block('exchange',source,{})])
    previous,current = (plan(doc,{'full_cast':True},rule_revision=rules)
                        for rules in ('faithful-123','faithful-124'))
    assert [(u['text'],u['cast']) for u in previous['utterances']]==[
        (u['text'],u['cast']) for u in current['utterances']]
    assert all('narrated_actions' not in row for row in current['full_cast']['quotation_fragments'])


@pytest.mark.parametrize('ownership',['authored','manual'])
def test_embedded_action_respects_explicit_speech_ownership(ownership):
    text = '“You saw her, (turning to Mr. Knightley,) and I did too,” said Emma.'
    aside = '(turning to Mr. Knightley,)'
    first = text.index(aside)
    end = first+len(aside)
    locator = {}
    policy = {'roles':{'stage':{'label':'Author-selected actor'}}}
    if ownership=='authored':
        locator['inline_semantics'] = [{'kind':'speech_owner','source_start':first,'source_end':end,
                                       'speaker':'stage','source':aside}]
    else:
        policy['spans'] = [{'block':'exchange','start':first,'end':end,'speaker':'stage',
                           'reason':'Reviewed ownership','expected_source_sha256':digest(aside.encode())}]
    doc = Document('The exchange','text','edition',[Block('exchange',text,locator)])
    new = plan(doc,{'full_cast':policy})
    selected, = [u for u in new['utterances'] if 'turning to Mister Knightley' in u['text']]
    assert selected['cast']['speaker']=='stage'


def test_embedded_action_can_wrap_across_native_pdf_lines(tmp_path):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path/'calling.pdf'
    pdf = Canvas(str(path),pagesize=(612,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(44,720,'“Lizzy! Georgy! (calling to')
    pdf.drawString(44,701,'his sisters) Tell mother I am coming!” said John Reed.')
    pdf.save()
    doc = inspect_source(path)
    new = plan(doc,{'full_cast':True})
    head,narrator,tail,report = new['utterances']
    assert narrator['text']=='(calling to his sisters)'
    assert [u['cast']['label'] for u in (head,narrator,tail,report)]==['John Reed','Narrator','John Reed','Narrator']
    owner, = new['full_cast']['quotation_fragments']
    assert len(owner['narrated_actions'])==2
    assert [n['block'] for n in owner['narrated_actions']]==narrator['sources']
    assert narrator['cast']['reported_turns']==[owner['turn']]


@pytest.mark.parametrize('source,owners',[
    ('“What a racket!” The kettle hissed. “It is ready,” Mira said.', [None,'Mira']),
    ('“The window.” Mira hissed, “Stay low.”', [None,'Mira']),
    ('“Stay low,” hissed Mira, a woman with a deep voice. “I disagree,” said Ben.', ['Mira','Ben']),
    ('“Stay low,” hissed Mira, a woman with a deep voice, while Ben replied. “I disagree.”', ['Mira',None]),
    ('“Stay low,” hissed Mira, a woman with a deep voice.\n\n“I disagree.”', ['Mira',None]),
    ('“Stay low,” said Mira. She turned to the gate.\n\n“I disagree.”', ['Mira',None]),
    ('“Stay low,” said Mira. She listened as Ben took over. “I disagree.”', ['Mira',None]),
    ('“Stay low,” said Mira. She smiled as Ben spoke. “I disagree.”', ['Mira',None]),
    ('“Did you see it?” asked Mira. She stopped at the window. “Yes.”', ['Mira',None]),
    ('“Stay low,” said Mira. She turned to the gate. “I disagree,” said Ben.', ['Mira','Ben']),
    ('“Stay low,” said Mr. Arden. She turned to the gate. “I disagree.”', ['Mr. Arden',None]),
])
def test_reporting_cues_respect_new_actions_and_turns(tmp_path,source,owners):
    path = tmp_path/'scene.md'
    path.write_text(source)
    p = plan(inspect_source(path),{'full_cast':{}})
    rows = p['full_cast']['quotation_fragments']
    roles = {row['id']:row['label'] for row in p['full_cast']['roles']}
    assert [roles.get(row['speaker']) for row in rows]==owners


@pytest.mark.parametrize('line_break',[' ','\n'])
def test_pronoun_action_keeps_the_confirmed_actor_and_narration(line_break):
    action = f'He appeared near Mira’s window,{line_break}leading a small horse.'
    source = f'“Wait here,” came the voice of the guard. {action} “The clerk gave me the keys.”'
    doc = Document('At the gate','text','edition',[Block('a',source,{})])
    current = plan(doc,{'full_cast':{}})
    previous = plan(doc,{'full_cast':{}},rule_revision='faithful-49')
    first,follow = current['full_cast']['quotation_fragments']
    assert first['speaker']==follow['speaker'] and first['speaker'] is not None
    assert previous['full_cast']['quotation_fragments'][1]['speaker'] is None
    candidate, = follow['candidates']
    evidence, = candidate['evidence']
    assert evidence['kind']=='continued_after_action' and evidence['turn']==first['id']
    assert evidence['source']['block']=='a'
    assert source[evidence['source']['start']:evidence['source']['end']]==action
    units = [u for u in current['utterances'] if u['text']]
    assert [(u['text'],u['cast']['label']) for u in units if u['cast']['speaker']!='narrator']==[
        ('“Wait here,”','the guard'),('“The clerk gave me the keys.”','the guard')]
    narration = ' '.join(u['text'] for u in units if u['cast']['speaker']=='narrator')
    assert narration=='came the voice of the guard. '+' '.join(action.split())
    assert ' '.join(u['text'] for u in units)==' '.join(source.split())


@pytest.mark.parametrize('wrap',[True,False])
def test_cast_action_uses_native_pdf_line_geometry(tmp_path,wrap):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path/'crossing.pdf'
    pdf = Canvas(str(path),pagesize=(612,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(40,720,'“Stay low,” said Mira. She turned to the gate'+(',' if wrap else '.'))
    pdf.drawString(40,701,('leading a gray horse. ' if wrap else '')+'“The clerk gave me the key.”')
    pdf.save()
    doc = inspect_source(path)
    cast = plan(doc,{'full_cast':{}})['full_cast']
    first,second = cast['quotation_fragments']
    assert second['speaker']==(first['speaker'] if wrap else None)
    if wrap:
        evidence, = second['candidates'][0]['evidence']
        blocks = {b.id:b.source for b in doc.blocks}
        action = [blocks[p['block']][p['start']:p['end']] for p in evidence['parts']]
        assert evidence['kind']=='continued_after_action'
        assert action==['She turned to the gate,','leading a gray horse.']


@pytest.mark.parametrize('intervening,reply,expected',[
    ('my instructor. Sweat fell from the brim of his hat.', 'Stand by the gate.', 'Mr. Ward'),
    ('my instructor. Sweat fell\nfrom the brim of his hat.', 'Stand by the gate.', 'Mr. Ward'),
    ('my instructor. His eyes widened.', 'Stay here.', 'Mr. Ward'),
    ('my instructor. Ben wiped his eyes.', 'Stay here.', None),
    ('my instructor. His face reddened when I spoke.', 'Stay here.', None),
    ('my instructor. His eyes widened.', 'What do you mean?', None),
    ('my instructor. His eyes widened.\n\n', 'Stay here.', None),
])
def test_called_name_and_possessive_description_keep_the_instruction_with_the_caller(intervening,reply,expected):
    source = f'“Jon!” called Mr. Ward, {intervening} “{reply}”'
    doc = Document('At the gate','text','edition',[
        Block('name','“I see the gate,” Jon said.',{}),*(
            Block(str(index),text,{}) for index,text in enumerate(source.split('\n\n')))])
    planned = plan(doc,{'full_cast':{}})
    cast = planned['full_cast']
    roles = {row['id']:row['label'] for row in cast['roles']}
    last = cast['quotation_fragments'][-1]
    assert roles.get(last['speaker'])==expected
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-53')
    assert old['full_cast']['quotation_fragments'][-1]['speaker'] is None
    if expected:
        assert last['basis']=='cast_exchange'
        evidence, = last['candidates'][0]['evidence']
        assert evidence['kind']=='continued_after_description'
        assert source[evidence['source']['start']:evidence['source']['end']]==intervening
        assert [u['cast']['label'] for u in planned['utterances']
                if ' '.join(intervening.split()) in ' '.join(u['text'].split())]==['Narrator']


@pytest.mark.parametrize('suffix,following,owner',[
    (', alarmed.', '“What happened to the tide?”', 'Mira'),
    ('’s ghost, concerned.', '“What happened to the tide?”', 'Mira'),
    ('’s ghost, settling near the window.', '“I can stay until dawn.”', 'Mira'),
    (', alarmed.', '“The tide is turning,” said Ana.', 'Ana'),
    (', alarmed. Ana shut the latch.', '“The tide is turning.”', None),
    (', alarmed.', '“No.”', None),
    ('’s sister, alarmed.', '“What happened to the tide?”', None),
    (', alarmed.\n\n', '“What happened to the tide?”', None),
])
def test_named_report_modifier_keeps_only_its_own_continuation(suffix,following,owner):
    from audiobook.cast_analysis import targets
    from audiobook.cast_evidence import ROLE_EVIDENCE_REVISION, packets
    from audiobook.full_cast import Analysis

    source = '“Ana?” said Mira'+suffix+' '+following
    doc = Document('The foreshore','text','edition',[
        Block(str(index),text,{}) for index,text in enumerate(source.split('\n\n'))])
    planned = plan(doc,{'full_cast':True})
    cast = planned['full_cast']
    roles = {row['label']:row['id'] for row in cast['roles']}
    first,second = cast['quotation_fragments']
    assert second['speaker']==roles.get(owner)
    if owner=='Mira':
        assert first['turn']==second['turn']
        analysis = Analysis(doc,{},identity_revision=11,shared_speech=True)
        assert not list(targets(analysis))
        evidence, = second['candidates'][0]['evidence']
        assert evidence['kind']=='continued_after_report'
        assert source[evidence['source']['start']:evidence['source']['end']]==suffix
        dossier = cast['dossiers'][roles['Mira']]
        assert dossier['owned_source_turns']==1
        packet, = packets(analysis,4096,role_evidence_revision=ROLE_EVIDENCE_REVISION)
        assert packet['role']==roles['Mira']
        row, = packet['evidence']
        assert [(source[m['start']:m['end']],m['speaker'],m['basis']) for m in row['speech']]==[
            ('“Ana?”',roles['Mira'],'explicit_reporting_clause'),(following,roles['Mira'],'cast_exchange')]
        narrator = ' '.join(u['text'] for u in planned['utterances'] if u['cast']['speaker']=='narrator')
        assert narrator=='said Mira'+suffix
        legacy = plan(doc,{'full_cast':True},rule_revision='faithful-55')
        assert legacy['full_cast']['quotation_fragments'][1]['speaker'] is None


@pytest.mark.parametrize('report,exchange,owners',[
    ('came Mira’s voice.', '“I am here,” {report} “Can you see the lantern?”', ('Mira','Mira')),
    ('came the muffled voice of Mira.', '“I am here,” {report}', ('Mira',)),
    ('came Mira’s quiet voice from the cell to the left.', '“I am here,” {report} “Keep walking.”', ('Mira','Mira')),
    ('came Mira’s voice.', '“Can you see me?” {report} “No.”', ('Mira',None)),
    ('came Mira’s voice.', '“I am here,” {report} “Help is coming,” said Jon.', ('Mira','Jon')),
    ('came Mira’s voice from the cell.', '“I am here,” {report}\n\n“Keep walking.”', ('Mira',None)),
    ('came Mira’s name from the crowd.', '“The lantern is here,” {report}', (None,)),
    ('came Mira’s voice recording.', '“The lantern is here,” {report}', (None,)),
])
def test_named_source_of_a_voice_owns_the_attached_dialogue(report,exchange,owners):
    from audiobook.cast_analysis import targets
    from audiobook.full_cast import Analysis

    text = exchange.format(report=report)
    doc = Document('The landing','text','edition',[
        Block(str(index),value,{}) for index,value in enumerate(text.split('\n\n'))])
    cast = plan(doc,{'full_cast':{}})
    result = cast['full_cast']
    labels = {row['id']:row['label'] for row in result['roles']}
    fragments = result['quotation_fragments']
    assert tuple(labels.get(row['speaker']) for row in fragments)==owners
    if owners[0]=='Mira':
        spoken = [u['cast']['label'] for u in cast['utterances'] if report in u['text']]
        assert spoken==['Narrator']
        confirmed = {row['id'] for row,owner in zip(fragments,owners) if owner}
        assert not confirmed & {row['id'] for row in targets(Analysis(doc,{},shared_speech=True))}
        legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-57')
        assert legacy['full_cast']['quotation_fragments'][0]['speaker'] is None


def test_dossiers_cite_descriptions_and_exchanges_without_conflating_conflicting_traits():
    sources = [
        '“Stay here,” Ada said in her usual deep, rough voice.',
        '“I will,” Ben replied.',
        '“Farther back,” Ada said in her familiar high-pitched voice.',
        '“Careful,” Ben whispered.',
    ]
    doc = Document('The crossing','text','snapshot',[Block(str(i),text,{}) for i,text in enumerate(sources)])
    cast = plan(doc,{'full_cast':{}})['full_cast']
    ids = {role['label']:role['id'] for role in cast['roles']}
    ada,ben = (cast['dossiers'][ids[name]] for name in ('Ada','Ben'))
    assert ada['contrasting_descriptions']==[{'dimension':'register','descriptions':['deep','high-pitched']}]
    assert [row['source']['text'] for row in ada['voice_descriptions']]==[
        'Ada said in her usual deep, rough voice','Ada said in her familiar high-pitched voice']
    assert all(sources[int(row['source']['block'])][row['source']['start']:row['source']['end']]==row['source']['text']
               for row in ada['voice_descriptions'])
    relation, = ada['nearby_roles']
    assert relation['role']==ids['Ben'] and relation['nearby_dialogue_count']==3
    assert [item['spoken'] for item in relation['exchange']]==['“Stay here,”','“I will,”']
    assert ben['delivery']=={'whisper':1}
    assert {example['delivery'] for example in ben['examples']}=={None,'whisper'}
    assert ben['owned_source_turns']==2
    assert ids['Ada'] not in cast['voice_allocation'].get('source_voice_fit',{})


def test_title_and_name_keep_one_actor_and_the_quoted_labels():
    lines = [
        '“Carry on,” said the captain.',
        'The bell sounded. Captain Vale leaned across the rail.',
        '“Lower the sails,” said Captain Vale.',
        '“We have time,” said Vale.',
        '“Almost there,” said Captain Vale.',
    ]
    doc = Document('Sea trial','text','edition',[Block(str(i),value,{}) for i,value in enumerate(lines)])
    legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-42')
    current = plan(doc,{'full_cast':{}})
    frames = current['full_cast']
    assert {row['kind'] for row in frames['identity_links']}=={'titled_alias','scoped_title'}
    dialogue = [u for u in current['utterances'] if u['cast']['speaker']!='narrator']
    assert len(dialogue)==4 and len({unit['cast']['speaker'] for unit in dialogue})==1
    assert [u['cast']['label'] for u in dialogue]==['the captain','Captain Vale','Vale','Captain Vale']
    assert [u['text'] for u in current['utterances']]==[u['text'] for u in legacy['utterances']]
    for link in frames['identity_links']:
        for part in link['evidence']:
            assert digest(lines[int(part['block'])][part['start']:part['end']].encode())==part['sha256']


@pytest.mark.parametrize('lines',[
    ['Captain Vale stood beside Captain Drew.',
     '“I will stay,” said the captain.', '“Go,” said Captain Vale.', '“Come,” said Captain Drew.'],
    ['Captain Vale left the ship.', '“Go,” said the captain of the other ship.', '“Come,” said Captain Vale.'],
    ['Captain Vale appeared.', '“Go,” said Captain Vale.', '“No,” replied Vale.'],
    ['Captain Vale greeted Vale.', '“Go,” said Captain Vale.', '“No,” said Vale.'],
    ['“That man is Captain Vale,” said Ada.', '“Go,” said the captain.'],
    ['Captain Vale stopped.', '“Go,” said Captain Vale.', '“No,” said Vale.', '“We agree,” said Doctor Vale.'],
    ['The captain. Vale stood up.', '“Go,” said the captain.', '“Wait,” said Vale.'],
    ['Mrs. Vale sat on the left of the table. Vale sat on the right.',
     '“Go,” said Mrs. Vale.', '“Wait,” said Vale.'],
    ['Captain Vale looked across the table.', '“Go,” said Captain Vale.', '“I shall stay,” said Vale.',
     '* * *', 'Captain Vale introduced Vale to our host. “Take a seat,” said Captain Vale.'],
])
def test_title_links_preserve_ambiguous_names_and_distinct_officeholders(lines):
    doc = Document('Sea trial','text','edition',[Block(str(i),value,{}) for i,value in enumerate(lines)])
    assert 'identity_links' not in plan(doc,{'full_cast':{}})['full_cast']


def test_title_only_witness_stays_in_its_scene_and_respects_pinned_roles():
    lines = [
        'Captain Vale’s boat was ready.', '“Go,” said Captain Vale.', '“Make haste,” said the captain.',
        'Captain Drew arrived at the dock.', '“Stop,” said Captain Drew.', '“Tie up,” said the captain.',
        '“Who goes there?” said the captain.',
    ]
    doc = Document('Sea trial','text','edition',[
        Block(str(i),value,{},chapter=f'Part {i//3+1}') for i,value in enumerate(lines)])
    legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-42')['full_cast']
    dawn_captain = next(r['id'] for r in legacy['roles'] if r['label']=='the captain' and r['scope_scene']==1)
    fresh = plan(doc,{'full_cast':{}})['full_cast']
    quotes = fresh['quotation_fragments']
    assert quotes[0]['speaker']==quotes[1]['speaker']
    assert quotes[2]['speaker']==quotes[3]['speaker']
    assert len({quotes[i]['speaker'] for i in (1,3,4)})==3
    pinned = plan(doc,{'full_cast':{'roles':{dawn_captain:{'label':'the captain','voice':'cast:hal-9000'}}}})
    assert pinned['full_cast']['quotation_fragments'][1]['speaker']==dawn_captain
    assert any(r['id']==dawn_captain and r['voice']=='cast:hal-9000' for r in pinned['full_cast']['roles'])


@pytest.mark.parametrize('case',['linked','different_long_name','explicitly_distinct','relative',
                                 'separate_scene','protected_witness','pinned_actors'])
def test_narrated_title_contraction_requires_the_same_person(case):
    lines = [
        'Theo became the associate of Mr. Adrian Vale, who lived nearby. '
        'Theo painted the mountains, while Vale painted the sea.',
        'One morning Mr. Vale sat at his easel. Vale looked out at the sea.',
        '“The light is wonderful, Vale,” said Theo.',
        '“It will last all day,” said Mr. Vale.',
        '“We should start early,” said Vale.',
    ]
    if case=='different_long_name':
        lines.append('Mr. Edward Vale waited by the door.')
    elif case=='explicitly_distinct':
        lines.append('The following spring Mr. Adrian Vale visited. Mr. Adrian Vale greeted Mr. Vale.')
    elif case=='relative':
        lines[0] = lines[0].replace('who lived nearby','whose son also lived nearby')
    blocks = [Block(str(i),line,{},chapter='Part Two' if case=='separate_scene' and i else 'Part One')
              for i,line in enumerate(lines)]
    if case=='protected_witness':
        blocks[0].locator['speech_owner'] = {'speaker':'lecturer'}
    doc = Document('By the sea','text','edition',blocks)
    if case=='protected_witness':
        doc.metadata['authored_speakers'] = [{'id':'lecturer','label':'Lecturer'}]
    legacy = plan(doc,{'full_cast':True},rule_revision='faithful-151')
    policy = {}
    if case=='pinned_actors':
        voice = {'Vale':'cast:hal-9000','Mr. Vale':'cast:nigel-thornberry'}
        policy = {'roles':{role['id']:{'label':role['label'],'voice':voice[role['label']]}
                           for role in legacy['full_cast']['roles'] if role['label'] in voice}}
    result = plan(doc,{'full_cast':policy})
    casting = result['full_cast']
    forms = {role['label']:role for role in casting['roles']}
    assert [item['parts'] for item in casting['quotation_fragments']]==[
        item['parts'] for item in legacy['full_cast']['quotation_fragments']]
    if case=='linked':
        link, = [row for row in casting['identity_links'] if row.get('basis')=='narrated_title_contraction']
        assert set(link['forms'])==set(forms['Vale']['aliases'])=={'Vale','Mr. Vale','Mr. Adrian Vale'}
        assert forms['Vale']['id']==link['role'] and 'Mr. Vale' not in forms
        assert [item['cast']['label'] for item in result['utterances'] if item['cast']['speaker']==link['role']]==[
            'Mr. Vale','Vale']
        assert casting['dossiers'][link['role']]['spoken_words']==9
        for part in link['evidence']:
            assert part['sha256']==digest(lines[int(part['block'])][part['start']:part['end']].encode())
        from audiobook.dialogue_identity import for_rules
        from audiobook.full_cast import Analysis
        from audiobook.planner import RULES

        analysis = Analysis(doc,{},identity={},identity_revision=for_rules(RULES),shared_speech=True)
        assert not any(set(row['pair'])=={'Vale','Mr. Vale'} for row in analysis.discovery['identity_questions'])
    else:
        if case=='separate_scene':
            assert [row['speaker'] for row in casting['quotation_fragments']]==[
                row['speaker'] for row in legacy['full_cast']['quotation_fragments']]
        else:
            assert {'Vale','Mr. Vale'} <= forms.keys()
        assert not any(row.get('basis')=='narrated_title_contraction' for row in casting.get('identity_links',[]))


@pytest.mark.parametrize('indent',[40,76])
def test_narrated_title_contraction_uses_only_verified_pdf_wraps(tmp_path,indent):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path/'By the sea.pdf'
    pdf = Canvas(str(path),pagesize=(1100,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(40,751,'Theo became the associate of Mr. Adrian Vale, who lived nearby. Theo painted the mountains,')
    pdf.drawString(indent,732,'while Vale painted the sea.')
    pdf.drawString(40,692,'One morning Mr. Vale sat at his easel. Vale looked out at the sea.')
    pdf.drawString(40,651,'“The light is wonderful, Vale,” said Theo.')
    pdf.drawString(40,611,'“It will last all day,” said Mr. Vale.')
    pdf.drawString(40,571,'“We should start early,” said Vale.')
    pdf.save()
    result = plan(inspect_source(path),{'full_cast':True})['full_cast']
    titles = [row for row in result.get('identity_links',[]) if row.get('basis')=='narrated_title_contraction']
    assert bool(titles)==(indent==40)


def test_full_cast_reporting_manner_stays_out_of_nominal_identity():
    lines = [
        '“Walk on,” said the General moodily.',
        '“Give me a moment,” the General now said.',
        '“Wait here,” said the General.',
        '“I’ll take the stairs,” said the young man\nlanguidly.',
        '“Take your time,” the young man said.',
        '“My carriage is here,” said the Lady Kelly.',
    ]
    doc = Document('A meeting','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-64')
    after = plan(doc,{'full_cast':True})
    old,cast = (reading['full_cast']['quotation_fragments'] for reading in (before,after))
    assert [row['parts'] for row in cast] == [row['parts'] for row in old]
    assert [row['surface_label'] for row in cast] == [
        'the General','the General','the General','the young man','the young man','the Lady Kelly']
    assert len({row['speaker'] for row in cast[:3]}) == 1
    assert cast[3]['speaker'] == cast[4]['speaker'] != cast[0]['speaker']
    narrator = ' '.join(row['text'] for row in after['utterances'] if row['cast']['speaker']=='narrator')
    assert all(word in narrator for word in ('moodily','now','languidly'))
    for fragment in cast:
        mention = fragment['mention']
        printed = doc.blocks[int(mention['block'])].source[mention['start']:mention['end']]
        assert printed == fragment['surface_label']


def test_household_and_station_roles_leave_the_manner_in_the_reporting_clause():
    lines = [
        '“Come,” said her mistress kindly, “You must tell me.”',
        '“The train left hours ago,” said the station-master\ncarelessly. “You’re too late.”',
        '“My carriage has arrived,” added Lady Kindly.',
    ]
    doc = Document('Departure','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    original = plan(doc,{'full_cast':True},rule_revision='faithful-99')
    current = plan(doc,{'full_cast':True})
    before,after = (reading['full_cast']['quotation_fragments'] for reading in (original,current))
    assert [(row['id'],row['parts']) for row in before]==[(row['id'],row['parts']) for row in after]
    names = {row['id']:row['label'] for row in current['full_cast']['roles']}
    assert {names[row['speaker']] for row in after if row['speaker']}=={
        'her mistress','the station-master','Lady Kindly'}
    narrations = ' '.join(row['text'] for row in current['utterances'] if row['cast']['speaker']=='narrator')
    assert all(phrase in narrations for phrase in ('mistress kindly','station-master carelessly'))


def test_reporting_adjuncts_keep_the_same_actor_and_the_printed_narration():
    lines = [
        '“No, you don’t,” said the footman.',
        '“I should have thought,” said the footman sneeringly, “you had almost enough.”',
        '“Is it the Mafia?” asked the Comet noisily, and went on to prove that it was.',
        '“The carriage has arrived,” added Lady Kindly.',
        '“Ready when you are,” said the family.',
        '“You’re in luck,” said the lovely ally.',
    ]
    document = Document('A visit','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    old = plan(document,{'full_cast':True},rule_revision='faithful-154')['full_cast']
    new = plan(document,{'full_cast':True})
    fragments = new['full_cast']['quotation_fragments']
    assert [row['parts'] for row in fragments]==[row['parts'] for row in old['quotation_fragments']]
    assert fragments[0]['speaker']==fragments[1]['speaker']==fragments[2]['speaker']
    assert old['quotation_fragments'][0]['speaker']!=old['quotation_fragments'][1]['speaker']
    assert [row['surface_label'] for row in fragments]==[
        'the footman','the footman','the footman','the Comet','Lady Kindly','the family','the lovely ally']
    for row in fragments:
        part = row['mention']
        assert lines[int(part['block'])][part['start']:part['end']]==row['surface_label']
    assert [(row['cast']['label'],row['text']) for row in new['utterances'] if '1' in row['sources']]==[
        ('the footman','“I should have thought,”'),('Narrator','said the footman sneeringly,'),
        ('the footman','“you had almost enough.”')]
    configured = plan(document,{'full_cast':{'roles':{'preferred':{'label':'the footman sneeringly'}}}})
    assert all(row['speaker']=='preferred' for row in configured['full_cast']['quotation_fragments'][1:3])
    old_actor = old['quotation_fragments'][1]['speaker']
    pinned = plan(document,{'full_cast':{'source_sha256':document.source_sha256,
                                        'roles':{old_actor:'cast:nigel-thornberry'}}})['full_cast']
    assert all(row['speaker']==old_actor for row in pinned['quotation_fragments'][1:3])
    assert next(row['voice'] for row in pinned['roles'] if row['id']==old_actor)=='cast:nigel-thornberry'


def test_known_reporting_title_does_not_borrow_a_neighboring_pronoun():
    lines = [
        '“Will you tell me?” asked Syme with eager eyes.',
        '“I will take you there,” said the Professor, and took down his own hat from a peg.',
        'Syme stood looking at him with a sort of rigid excitement.',
        '“What do you mean?” he asked sharply. “Will you join me? Will you take the risk?”',
        '“Young man,” said the Professor pleasantly, “I am amused to observe that you think I am a coward.”',
    ]
    document = Document('The Man Who Was Thursday','text','edition',
                        [Block(str(i),line,{}) for i,line in enumerate(lines)])
    cast = plan(document,{'full_cast':True})['full_cast']
    fragments = cast['quotation_fragments']
    professor, = [row for row in cast['roles'] if row['label']=='the Professor']
    assert [row['speaker'] for row in fragments[4:]]==[professor['id']]*2
    assert all(row['speaker']!=professor['id'] for row in fragments[2:4])


@pytest.mark.parametrize('manner',['with enthusiasm','in an argumentative manner','in a soft voice'])
def test_reporting_manner_phrase_keeps_the_same_actor_and_exact_narrator_tag(manner):
    report = f'rejoined the matron {manner},'
    lines = ['“The lamps are ready,” said the matron.',
             f'“I could bring the lantern,” {report} “and light the way down.”',
             '“Take my place,” rejoined the boy with a wooden leg.',
             '“May I enter?” rejoined the son of Moses.']
    doc = Document('A reply','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-156')['full_cast']
    result = plan(doc,{'full_cast':True})
    fragments = result['full_cast']['quotation_fragments']
    assert [row['parts'] for row in before['quotation_fragments']]==[row['parts'] for row in fragments]
    assert before['quotation_fragments'][0]['speaker']!=before['quotation_fragments'][1]['speaker']
    assert len({row['speaker'] for row in fragments[:3]})==1
    assert [row['surface_label'] for row in fragments]==[
        'the matron','the matron','the matron','the boy with a wooden leg','the son of Moses']
    for row in fragments:
        mention = row['mention']
        assert lines[int(mention['block'])][mention['start']:mention['end']]==row['surface_label']
    assert [(row['cast']['label'],row['text']) for row in result['utterances'] if '1' in row['sources']]==[
        ('the matron','“I could bring the lantern,”'),('Narrator',report),('the matron','“and light the way down.”')]
    prior_actor = before['quotation_fragments'][1]['speaker']
    saved = {'source_sha256':doc.source_sha256,'roles':{prior_actor:'cast:nigel-thornberry'}}
    pinned = plan(doc,{'full_cast':saved})['full_cast']
    assert all(row['speaker']==prior_actor for row in pinned['quotation_fragments'][1:3])
    assert next(row['voice'] for row in pinned['roles'] if row['id']==prior_actor)=='cast:nigel-thornberry'


@pytest.mark.parametrize(('line','owners','tag'),[
    ('“Stop your talk!” the coachman rejoined. “You don’t want any children.”',
     ['the coachman','the coachman'],'the coachman rejoined.'),
    ('“As to all that,” rejoined Sir Walter coolly, “supposing I were induced to let my house.”',
     ['Sir Walter','Sir Walter'],'rejoined Sir Walter coolly,'),
    ('“Only in that case,” Mira retorted a little anxiously, “would it be proper.”',
     ['Mira','Mira'],'Mira retorted a little anxiously,'),
    ('The argument was over. Aziz retorted, “Very well, and we have no use for you.”',
     ['Aziz'],'Aziz retorted,'),
    ('“Wait here,” Mira rejoined the group on the carriage steps.',[None],None),
    ('When Mira rejoined, “All aboard!” The conductor waved.',[None],None),
    ('“What was it?” asked Jane as Tuppence rejoined her.',['Jane'],None),
])
def test_rejoinder_requires_an_attached_speech_report(line,owners,tag):
    doc = Document('A dispute','text','edition',[Block('line',line,{})])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-155')
    after = plan(doc,{'full_cast':True})
    revised = after['full_cast']
    fragments = revised['quotation_fragments']
    labels = {row['id']:row['label'] for row in revised['roles']}
    assert [labels.get(row['speaker']) for row in fragments]==owners
    assert [row['parts'] for row in fragments]==[
        row['parts'] for row in before['full_cast']['quotation_fragments']]
    assert ''.join(''.join(row['text'].split()) for row in after['utterances'])==''.join(line.split())
    if tag:
        for row in fragments:
            mention = row['mention']
            assert line[mention['start']:mention['end']]==row['surface_label']
        assert any(row['cast']['speaker']=='narrator' and tag in row['text'] for row in after['utterances'])


def test_rejoinder_pronoun_uses_the_adjacent_named_subject():
    lines = ['“First,” said Omar.','“Wait,” said Robin.','Omar stepped forward.','“Leave now,” he retorted.']
    doc = Document('A dispute','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-155')['full_cast']
    after = plan(doc,{'full_cast':True})['full_cast']
    a,b = (cast['quotation_fragments'] for cast in (before,after))
    assert a[:-1]==b[:-1]
    assert a[-1]['speaker'] is None
    assert b[-1]['speaker']==b[0]['speaker']
    assert lines[3][b[-1]['mention']['start']:b[-1]['mention']['end']]=='he'
    assert any(row['kind']=='local_reporting_subject' for row in b[-1]['candidates'][0]['evidence'])


def test_neuter_report_recovers_a_character_named_in_the_following_continuation():
    from audiobook.core import digest

    lines = [
        '“Here I am,” said the eagle.',
        'The others agreed, but not gaily; but when they found the Psammead, it wouldn’t.',
        '“Not I,” it said crossly, rubbing its face with its feet. “He will have to wait.”',
        '“Go away and leave me in peace, do,” the Psammead went on. “Come back later.”',
        '“That’s fine,” the eagle went on with its flight.',
        'When they found the Psammead, it was raining. “A cloud is coming,” it said.',
        '“Now tell me what you saw,” the now eager Anthea went on.',
        '“Long was the road,” the song went on.',
        'Margaret was silent. “But that’s all over,” she went on.',
    ]
    document = Document('A wish','text','edition',[Block(str(index),line,{}) for index,line in enumerate(lines)])
    legacy = plan(document,{'full_cast':True},rule_revision='faithful-100')['full_cast']
    result = plan(document,{'full_cast':True})
    cast = result['full_cast']
    names = {role['id']:role['label'] for role in cast['roles']}
    by_start = {(row['parts'][0]['block'],row['parts'][0]['start']):row for row in cast['quotation_fragments']}
    rejection = by_start['2',0]
    continuation = by_start['3',0]
    assert names[rejection['speaker']]=='the Psammead'
    assert rejection['speaker']==continuation['speaker']
    truth = rejection['attribution_witness']['parts']
    assert truth[0]['block']=='1'
    assert document.blocks[1].source[truth[0]['start']:truth[0]['end']]=='when they found the Psammead, it wouldn’t.'
    assert all(digest(document.blocks[int(row['block'])].source[row['start']:row['end']].encode())
               ==row['visible_sha256'] for row in truth)
    assert by_start['4',0].get('basis')!='explicit_reporting_clause'
    assert not any(row.get('attribution_witness') and row['parts'][0]['block']=='5'
                   for row in cast['quotation_fragments'])
    assert names[by_start['6',0]['speaker']]=='Anthea'
    assert by_start['7',0].get('basis')!='explicit_reporting_clause'
    assert by_start['8',21].get('basis')!='explicit_reporting_clause'
    assert [row['parts'] for row in legacy['quotation_fragments']]==[
        row['parts'] for row in cast['quotation_fragments']]


def test_named_reaction_grounds_neuter_dialogue_before_and_after_semicolon():
    lines = [
        '“Do you see?” said the Sand-fairy.',
        'The Sand-fairy shuddered. “Only once,” it said; “the water still hurts my left whisker.”',
        'The Sand-fairy turned, and the eagle flew away. “We should leave,” it said.',
        '“Do you want to listen?” asked Alice; “we need to understand.”',
        '“It hurts,” said the Sand-fairy gloomily, “but I can still speak.”',
        '“I came here first,” said the other. “We should talk,” said the other steadily.',
        '“Don’t worry,” Anthea was beginning, when the Sand-fairy leaped\nback.',
        '“My left whisker!” it said; “don’t let him touch me.”',
    ]
    document = Document('A wish','text','edition',[Block(str(index),line,{}) for index,line in enumerate(lines)])
    previous = plan(document,{'full_cast':True},rule_revision='faithful-101')['full_cast']
    current = plan(document,{'full_cast':True})['full_cast']
    names = {role['id']:role['label'] for role in current['roles']}
    pair = [row for row in current['quotation_fragments'] if row['parts'][0]['block']=='1']
    assert [names[row['speaker']] for row in pair]==['the Sand-fairy']*2
    assert all(row['attribution_witness']['parts'][0]['start']==0 for row in pair)
    ambiguous, = [row for row in current['quotation_fragments'] if row['parts'][0]['block']=='2']
    assert not ambiguous.get('attribution_witness')
    descriptive = [row for row in current['quotation_fragments'] if row['parts'][0]['block']=='4']
    assert [row['speaker'] for row in descriptive]==[pair[0]['speaker']]*2
    assert all('gloomily' not in row['surface_label'] for row in descriptive)
    distinct = [row for row in current['quotation_fragments'] if row['parts'][0]['block']=='5']
    assert len({row['speaker'] for row in distinct})==2
    wrapped = [row for row in current['quotation_fragments'] if row['parts'][0]['block']=='7']
    assert [row['speaker'] for row in wrapped]==[pair[0]['speaker']]*2
    assert [row['parts'] for row in previous['quotation_fragments']]==[
        row['parts'] for row in current['quotation_fragments']]


@pytest.mark.parametrize(('action','tag','supported'),[
    ('The owl had stretched itself out, and now it leaned back.', 'it said in a weak voice', True),
    ('The owl had stretched itself out, and now it leaned back.', 'said it', True),
    ('The owl had stretched itself out while the fox crept back.', 'it said in a weak voice', False),
    ('The owl had stretched itself out, and then the fox crept back.', 'it said in a weak voice', False),
    ('The owl had stretched itself out, and now it leaned back.', 'said it was going away', False),
])
def test_neuter_speech_uses_the_actual_subject_of_the_preceding_action(action,tag,supported):
    blocks = [Block('owl','“I know the way,” said the owl.',{}),
              Block('action',action,{}),
              Block('answer',f'“There!” {tag}; “it took all I had.”',{})]
    doc = Document('The crossing','text','source',blocks)
    old = plan(doc,{'full_cast':True},rule_revision='faithful-110')['full_cast']
    new = plan(doc,{'full_cast':True})
    first,reply,tail = new['full_cast']['quotation_fragments']
    assert old['quotation_fragments'][1]['speaker'] is None
    assert [row['parts'] for row in old['quotation_fragments']]==[row['parts'] for row in (first,reply,tail)]
    assert bool(reply.get('attribution_witness')) is supported
    if supported:
        assert first['speaker']==reply['speaker']==tail['speaker']
        assert reply['turn']==tail['turn']
        assert reply['attribution_witness']['parts'][0]['block']=='action'
        assert any(unit['cast']['speaker']=='narrator' and tag in unit['text'] for unit in new['utterances'])


@pytest.mark.parametrize(('action','question','tail','supported'),[
    ('The owl sat up and shook its head.','How’s your left eye today?','it is much better. Thank you for asking.',True),
    ('The owl sat up and shook the dust out of its fur.','How’s your eye today?','it is much better. Thank you for asking.',True),
    ('The owl sat up and shook as a dog turned its head.','How’s your eye today?','it is much better. Thank you for asking.',False),
    ('The owl sat up and shook its head.','How’s your eye, Alice?','it is much better. Thank you for asking.',False),
    ('The owl sat up and shook its head.','How’s your eye today?','it is foggy here at this hour.',False),
])
def test_neuter_reply_references_the_adjacent_question_and_its_source_target(action,question,tail,supported):
    blocks = [Block('owl','“I know the way,” said the owl.',{}),
              Block('action',action,{}),
              Block('question',f'“{question}” said Rob.',{}),
              Block('answer',f'“Nothing to boast of,” said it; “{tail}”',{})]
    doc = Document('The crossing','text','source',blocks)
    result = plan(doc,{'full_cast':True})
    owl,rob,reply,continuation = result['full_cast']['quotation_fragments']
    assert bool(reply.get('attribution_witness')) is supported
    if supported:
        assert owl['speaker']==reply['speaker']==continuation['speaker']!=rob['speaker']
        assert reply['turn']==continuation['turn']
        assert [part['block'] for part in reply['attribution_witness']['parts']][:3]==['action','question','answer']


@pytest.mark.parametrize('lines',[
    ('Orbit had stretched itself out, and now it leaned back.',),
    ('Orbit sat up and shook its head.', '“How’s your eye today?” said Rob.'),
])
def test_neuter_reply_can_keep_a_properly_named_actor(lines):
    sources = ['“I know the way,” said Orbit.',*lines,
               '“Better now,” said it; “it is much better. Thank you for asking.”']
    doc = Document('The crossing','text','source',[Block(str(i),line,{}) for i,line in enumerate(sources)])
    result = plan(doc,{'full_cast':True})
    first,*_,reply,tail = result['full_cast']['quotation_fragments']
    assert first['speaker'] and first['speaker']==reply['speaker']==tail['speaker']
    assert reply['turn']==tail['turn']


@pytest.mark.parametrize('join_reply',[False,True])
def test_neuter_reply_survives_ocr_combining_complete_source_lines(join_reply):
    lead = ('“I know the way,” said the owl.\n'
            'The owl sat up and shook the dust out of its fur.\n'
            '“How’s your eye today?” said Rob.')
    answer = '“Nothing to boast of,” said it; “it is much better. Thank you for asking.”'
    sources = [lead+'\n'+answer] if join_reply else [lead,answer]
    doc = Document('The crossing','pdf','source',[Block(str(i),part,{}) for i,part in enumerate(sources)])
    result = plan(doc,{'full_cast':True})
    owl,rob,reply,tail = result['full_cast']['quotation_fragments']
    assert owl['speaker'] and owl['speaker']==reply['speaker']==tail['speaker']!=rob['speaker']
    evidence = reply['attribution_witness']['parts'][0]
    assert evidence['block']=='0'
    assert sources[0][evidence['start']:evidence['end']]=='The owl sat up and shook the dust out of its fur.\n'
    assert reply['turn']==tail['turn']


@pytest.mark.parametrize(('action_indent','reply_indent','expected'),[
    (40,40,(True,True)),
    (72,40,(False,False)),
    (40,72,(True,False)),
])
def test_neuter_action_and_continuation_follow_verified_pdf_wraps(tmp_path,action_indent,reply_indent,expected):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path/'the crossing.pdf'
    pdf = Canvas(str(path),pagesize=(612,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(40,750,'“I know the way,” said the owl.')
    pdf.drawString(40,704,'The owl had stretched itself out,')
    pdf.drawString(action_indent,685,'and now it leaned back.')
    pdf.drawString(40,641,'“There!” it said in a weak voice; “it took all I had,')
    pdf.drawString(reply_indent,622,'and I can rest at last.”')
    pdf.save()
    doc = inspect_source(path)
    old = plan(doc,{'full_cast':True},rule_revision='faithful-110')['full_cast']['quotation_fragments']
    result = plan(doc,{'full_cast':True})
    first,reply,tail = result['full_cast']['quotation_fragments']
    assert [row['parts'] for row in old]==[row['parts'] for row in (first,reply,tail)]
    assert (reply['speaker']==first['speaker'],tail['speaker']==first['speaker'])==expected
    if expected==(True,True):
        assert reply['turn']==tail['turn']
        blocks = {block.id:block.source for block in doc.blocks}
        witness = reply['attribution_witness']['parts']
        assert [blocks[part['block']][part['start']:part['end']] for part in witness[:2]]==[
            'The owl had stretched itself out,','and now it leaned back.']
        assert any(unit['cast']['speaker']=='narrator' and unit['text']=='it said in a weak voice;'
                   for unit in result['utterances'])


def test_reporting_description_keeps_the_named_character_voice():
    lines = [
        '“I saw it,” said Jane.',
        '“Never mind,” said the hopeful Jane, “we’ll soon find him.”',
        '“Wait,” said the younger Jane.',
        '“Can you see?” said Robert.',
        'Robert turned to the bloodthirsty Robert.',
        '“We should leave,” said the bloodthirsty Robert.',
        '“Even so,” said the hopeful Jane.',
    ]
    blocks = [Block(str(i),line,{'chapter_id':'two' if i==6 else 'one'})
              for i,line in enumerate(lines)]
    document = Document('A wish','text','edition',blocks)
    old = plan(document,{'full_cast':True},rule_revision='faithful-102')['full_cast']
    result = plan(document,{'full_cast':True})
    cast = result['full_cast']
    fragments = cast['quotation_fragments']
    roles = {row['id']:row['label'] for row in cast['roles']}
    assert [roles[row['speaker']] for row in fragments]==[
        'Jane','Jane','Jane','the younger Jane','Robert','the bloodthirsty Robert','the hopeful Jane']
    assert [row['parts'] for row in old['quotation_fragments']]==[row['parts'] for row in fragments]
    assert all(row['cast']['speaker']=='narrator' for row in result['utterances']
               if 'said the hopeful Jane' in row['text'])
    link, = [row for row in cast['identity_links'] if row.get('basis')=='narrated_reporting_epithet']
    assert link['role']==fragments[0]['speaker']
    assert [blocks[int(row['block'])].source[row['start']:row['end']] for row in link['evidence']]==[
        'Jane','the hopeful Jane']
    prior_role = old['quotation_fragments'][1]['speaker']
    supplied = plan(document,{'full_cast':{'roles':{prior_role:'cast:garak'}}})['full_cast']
    assert supplied['quotation_fragments'][1]['speaker']==prior_role


@pytest.mark.parametrize('space',[' ','\u00a0','\n'])
def test_titled_report_keeps_the_complete_name_and_both_parts_of_the_turn(space):
    from audiobook.pronunciation import words

    line = f'“Yes,” replied the smooth Mr.{space}Bell, “that summons was awkward.”'
    doc = Document('An awkward summons','text','edition',[Block('body',line,{})])
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-170')
    reading = plan(doc,{'full_cast':True})
    left,tag,right = reading['utterances']
    assert [unit['cast']['label'] for unit in (left,tag,right)]==['Mr. Bell','Narrator','Mr. Bell']
    assert tag['cast']['kind']=='reporting_clause'
    assert 'smooth' in tag['text']
    assert left['cast']['speaker']==right['cast']['speaker']
    assert words(' '.join(u['text'] for u in previous['utterances']))==words(' '.join(
        u['text'] for u in reading['utterances']))
    old, new = (result['full_cast']['quotation_fragments'] for result in (previous,reading))
    assert [row['parts'] for row in old]==[row['parts'] for row in new]
    assert new[0]['basis']=='explicit_reporting_clause'
    mention = new[0]['mention']
    assert line[mention['start']:mention['end']]==f'Mr.{space}Bell'


@pytest.mark.parametrize('tag,delivery',[
    ('said Richard in a whisper,','whisper'), ('said Richard softly,','murmured'),
    ('Richard said in a whisper,','whisper'), ('said Richard, poking the fire,',None),
    ('said Richard, shaking his head pleasantly,',None),
])
def test_complete_modified_report_keeps_both_quotes_with_the_actor(tag,delivery):
    from audiobook.pronunciation import words

    text = f'“My dear Miss Summerson,” {tag} “I have ten pounds.”'
    doc = Document('The coins','text','edition',[Block('body',text,{})])
    old = plan(doc,{'full_cast':True},rule_revision='faithful-171')
    candidate = plan(doc,{'full_cast':True})
    first,report,second = candidate['utterances']
    assert [unit['cast']['label'] for unit in (first,report,second)]==['Richard','Narrator','Richard']
    assert report['text']==tag and report['cast']['kind']=='reporting_clause'
    assert first['cast']['source_turns']==second['cast']['source_turns']==report['cast']['reported_turns']
    assert [unit['cast'].get('delivery') for unit in (first,report,second)]==[delivery,None,delivery]
    assert [unit.get('performance_candidate',{}).get('recipe')
            for unit in (first,report,second)]==[delivery,None,delivery]
    for row in candidate['full_cast']['quotation_fragments']:
        assert row['basis']=='explicit_reporting_clause'
    assert [row['parts'] for row in candidate['full_cast']['quotation_fragments']]==[
        row['parts'] for row in old['full_cast']['quotation_fragments']]
    assert words(' '.join(unit['text'] for unit in candidate['utterances']))==words(text)


@pytest.mark.parametrize('mode',[None,'off'])
def test_cast_can_record_first_delivery_with_legacy_prose_scope(mode):
    body = '“Go now,” Ada whispered.'
    doc = Document('The gate','text','edition',[Block('body',body,{})])
    policy = {'full_cast':True}
    if mode:
        policy['performance'] = mode
    result = plan(doc,policy,automatic_prose=False,delivery_context=2)
    actor,narrator = result['utterances']
    assert actor['cast']['label']=='Ada' and actor['text']=='“Go now,”'
    assert narrator['cast']['kind']=='reporting_clause' and narrator['text']=='Ada whispered.'
    assert 'performance_candidate' not in narrator
    summary = result['performance']
    assert 'automatic_scope' not in summary
    if mode=='off':
        assert summary['bound'] and summary['candidates']==0
        assert 'performance_candidate' not in actor
    else:
        candidate = actor['performance_candidate']
        assert candidate['recipe']=='whisper' and candidate['synthesis']==actor['text']
        assert candidate['source']['parts']==actor['cast']['evidence']
        assert summary['candidates']==1 and not summary['bound']
        assert summary['context_version']==2
        assert summary['registry_sha256']==candidate['registry_sha256']


def test_repair_can_introduce_a_cast_direction_in_a_saved_legacy_job(tmp_path):
    from audiobook.jobs import document

    source = tmp_path/'gate.txt'
    source.write_text('“Go now,” Ada said.\n\nThe gate was closed.')
    store = Store(tmp_path/'state')
    job_id = create(store,source,'cast:brock-samson',{'full_cast':True})['job']
    saved = store.get(job_id)
    doc = document(saved)
    saved['plan'] = plan(doc,saved['plan']['policy'],automatic_prose=False)
    assert 'performance' not in saved['plan']
    store.save(saved)

    repair(store,job_id,block_id=doc.blocks[0].id,text='“Go now,” Ada whispered.',
           expect_revision=saved['revision'])
    updated = store.get(job_id)
    assert updated['revision']==saved['revision']+1
    assert updated['plan']['performance']['candidates']==1
    actor, = (unit for unit in updated['plan']['utterances'] if 'performance_candidate' in unit)
    assert actor['text']=='“Go now,”' and actor['cast']['label']=='Ada'
    assert actor['performance_candidate']['recipe']=='whisper'
    assert 'automatic_scope' not in updated['plan']['performance']


@pytest.mark.parametrize('body',[
    '“Listen,” said Ada, nodding, “I will not,” said Ben.',
    '“Listen,” said Ada, as Ben nodded, “I will not.”',
    '“Listen,” said Ada, nodding. “I will not.”',
    '“Listen,” said Ada, stirring the coals, “The Marble Palace” was the next title.',
])
def test_modified_report_respects_new_speakers_and_non_dialogue(body):
    doc = Document('Two listeners','text','edition',[Block('body',body,{})])
    old = plan(doc,{'full_cast':True},rule_revision='faithful-171')['full_cast']
    candidate = plan(doc,{'full_cast':True})['full_cast']
    assert candidate['quotation_fragments']==old['quotation_fragments']


@pytest.mark.parametrize('indent',[40,75])
def test_modified_report_retains_whisper_across_verified_native_pdf_lines(tmp_path,indent):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path/'The coins.pdf'
    pdf = Canvas(str(path),pagesize=(650,780))
    pdf.setFont('Helvetica',14)
    pdf.drawString(40,725,'“My dear Miss Summerson,” said Richard in a')
    pdf.drawString(indent,707,'whisper, “I have ten pounds.”')
    pdf.save()
    doc = inspect_source(path)
    old = plan(doc,{'full_cast':True},rule_revision='faithful-171')
    candidate = plan(doc,{'full_cast':True})
    if indent!=40:
        assert candidate['utterances']==old['utterances']
        return
    first,report,second = candidate['utterances']
    assert [u['cast']['label'] for u in (first,report,second)]==['Richard','Narrator','Richard']
    assert [u['cast'].get('delivery') for u in (first,report,second)]==['whisper',None,'whisper']
    assert report['text']=='said Richard in a whisper,'
    assert len(report['cast']['reading_parts'])==2
    assert first['cast']['source_turns']==second['cast']['source_turns']==report['cast']['reported_turns']


def test_titled_report_preserves_distinguishing_qualifiers_and_different_addressee():
    lines = ['“Listen to me,” said the younger Mr. Bell.',
             '“Allow me to finish,” answered the elder Mr. Bell.',
             '“Please wait,” said the stranger to Mr. Bell.']
    result = plan(Document('The cousins','text','edition',
                           [Block(str(i),line,{}) for i,line in enumerate(lines)]),{'full_cast':True})
    characters = [u['cast'] for u in result['utterances'] if u['cast']['kind']=='dialogue']
    assert [cast['label'] for cast in characters]==['the younger Mr. Bell','the elder Mr. Bell','the stranger']
    assert len({cast['speaker'] for cast in characters})==3


@pytest.mark.parametrize('indent',[40,72])
@pytest.mark.parametrize('ending',['Mr.','Bell,'])
def test_titled_report_crosses_only_a_verified_native_pdf_line(tmp_path,indent,ending):
    from reportlab.pdfgen.canvas import Canvas
    from audiobook.continued_dialogue import source_turns
    from audiobook.pronunciation import words

    path = tmp_path/'The summons.pdf'
    pdf = Canvas(str(path),pagesize=(570,740))
    pdf.setFont('Helvetica',14)
    sentence = '“Yes,” replied the smooth Mr. Bell, “that summons was awkward.”'
    split = sentence.index(ending)+len(ending)
    pdf.drawString(40,695,sentence[:split])
    pdf.drawString(indent,676,sentence[split:].strip())
    pdf.save()
    document = inspect_source(path)
    previous = plan(document,{'full_cast':True},rule_revision='faithful-170')
    result = plan(document,{'full_cast':True})
    old,new = (value['full_cast']['quotation_fragments'] for value in (previous,result))
    assert [quote['parts'] for quote in old]==[quote['parts'] for quote in new]
    spoken = words(' '.join(unit['text'] for unit in result['utterances']))
    expected = ['mister' if token=='mr' else token for token in words(sentence)]
    assert ['mister' if token=='mr' else token for token in spoken]==expected
    if indent!=40:
        assert not list(source_turns(result))
        assert new[1]['speaker']==old[1]['speaker']
        return
    first,tag,second = result['utterances']
    assert [row['cast']['label'] for row in (first,tag,second)]==['Mr. Bell','Narrator','Mr. Bell']
    assert new[0]['speaker']==new[1]['speaker'] and new[0]['basis']=='explicit_reporting_clause'
    left,right,thought = next(source_turns(result))
    assert left==first and right==second and tag['id']==thought['reporter']
    assert thought['parts']==['Yes,','that summons was awkward.']
    assert len(tag['cast']['reading_parts'])==(2 if ending=='Mr.' else 1)


@pytest.mark.parametrize('control',[
    'named','no_address','wrong_name','wrong_title','another_man','same_surname','explicit_voice',
])
def test_local_description_needs_a_named_report_and_a_distinct_actors_address(control):
    from audiobook.pronunciation import words

    lines = [
        '“Will he stay?” said the smooth clean-shaven man to his companion.',
        '“Leave the door open,” said the smooth man to the other.',
        'The other man looked doubtfully about him. “Is it wise, Bell?” he said.',
        '“Yes,” replied the smooth Mr. Bell, “we can go.”',
    ]
    if control in ('no_address','wrong_name'):
        lines[2] = lines[2].replace(', Bell','' if control=='no_address' else ', Grey')
    if control=='wrong_title':
        lines[3] = lines[3].replace('Mr. Bell','Mrs. Bell')
    if control=='another_man':
        lines[2] = 'Another smooth man had joined them. '+lines[2]
    if control=='same_surname':
        lines.append('“Wait for me,” said Dr. Bell.')
    blocks = [Block(str(i),line,{}) for i,line in enumerate(lines)]
    doc = Document('The summons','text','edition',blocks)
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-170')
    old = previous['full_cast']['quotation_fragments']
    policy = {'roles':{old[1]['speaker']:'cast:garak'}} if control=='explicit_voice' else True
    current = plan(doc,{'full_cast':policy})
    cast = current['full_cast']
    assert words(' '.join(u['text'] for u in previous['utterances']))==words(' '.join(
        u['text'] for u in current['utterances']))
    assert [quote['parts'] for quote in old]==[quote['parts'] for quote in cast['quotation_fragments']]
    links = [row for row in cast.get('identity_links',()) if row.get('basis')=='titled_description_exchange']
    first,second = cast['quotation_fragments'][:2]
    if control in ('named','explicit_voice'):
        assert len(links)==(2 if control=='named' else 1)
        assert [first['surface_label'],second['surface_label']]==['the smooth clean-shaven man','the smooth man']
        assert all(link['role']==first['speaker'] for link in links)
        for link in links:
            witnesses = [blocks[int(part['block'])].source[part['start']:part['end']] for part in link['evidence']]
            assert witnesses[:3]==['The other man looked doubtfully about him. ','Bell','the smooth Mr. Bell']
            assert [digest(value.encode()) for value in witnesses]==[part['sha256'] for part in link['evidence']]
        if control=='explicit_voice':
            assert second['speaker']==old[1]['speaker']
        else:
            assert first['speaker']==second['speaker']
    else:
        assert not links
        assert first['speaker']==old[0]['speaker'] and second['speaker']==old[1]['speaker']


@pytest.mark.parametrize('evidence', ['complete', 'no_restoration', 'spoken_origin', 'spoken_return', 'two_people'])
def test_same_characters_reported_name_follows_a_witnessed_temporary_portrayal(evidence):
    lines = [
        'The girls carried the Finch. He was the baby, and they called him that at home.',
        '“I want to go,” said the Baby.',
        '“Give it here,” said the Finch softly.',
        'The Finch suddenly grew up. This, then, was the Finch—grown up!',
        '“Allow me to offer a suggestion,” said the grown-up Finch.',
        '“My hat will do,” said the new Finch airily.',
        '“I will walk,” said the Finch.',
        'The Finch was a baby again. The grown-up Finch was gone for good.',
        '“Help me up,” said the Finch.',
        '“Hold my hand,” said Alice.',
    ]
    if evidence=='spoken_origin':
        lines[0] = '“'+lines[0]+'” said Alice.'
    elif evidence=='no_restoration':
        lines[7] = 'The grown-up Finch was gone for good.'
    elif evidence=='spoken_return':
        lines[7] = '“'+lines[7]+'” said Alice.'
    elif evidence=='two_people':
        lines[0] += ' The baby turned to the Finch.'
    doc = Document('A wish','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    old = plan(doc,{'full_cast':True},rule_revision='faithful-106')
    new = plan(doc,{'full_cast':True})
    before,after = old['full_cast'],new['full_cast']
    links = [row for row in after.get('identity_links',[]) if row['kind']=='temporary_portrayal']
    assert [row['source'] for row in old['decisions']]==[row['source'] for row in new['decisions']]
    previous = {row['parts'][0]['block']:row for row in before['quotation_fragments']}
    current = {row['parts'][0]['block']:row for row in after['quotation_fragments']}
    assert all(row['parts']==previous[block]['parts'] for block,row in current.items())
    if evidence not in ('complete','no_restoration'):
        assert links==[]
        assert after['quotation_fragments']==before['quotation_fragments']
        return
    link, = links
    child,adult = previous['1']['speaker'],previous['4']['speaker']
    assert (link['of_role'],link['role'])==(child,adult)
    labels = {'Narrator','Alice','the grown-up Finch','the Baby'}
    if evidence=='no_restoration':
        labels.add('the Finch')
    assert {row['label'] for row in after['roles']}==labels
    assert next(row for row in after['roles'] if row['id']==adult)['portrayal_of']==child
    end_voice = child if evidence=='complete' else previous['8']['speaker']
    assert [current[str(i)]['speaker'] for i in (1,2,4,5,6,8)]==[child,child,adult,adult,adult,end_voice]
    assert [current[str(i)]['surface_label'] for i in (2,5)]==['the Finch','the new Finch']
    assert current['9']['speaker']==previous['9']['speaker']
    for role,age in ((child,'very young child'), (adult,'adult')):
        actor = after['dossiers'][role]['actor_proposal']
        assert actor['explicit_voice_properties']['age']['value']==age
        assert actor['reference_direction'].casefold().startswith(age)
    assert all(digest(lines[int(part['block'])][part['start']:part['end']].encode())==part['sha256']
               for part in link['evidence'])
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances']
               if 'said the Finch softly' in unit['text'])
    explicit = previous['6']['speaker']
    chosen = plan(doc,{'full_cast':{'roles':{explicit:'cast:garak'}}})['full_cast']
    assert next(row for row in chosen['quotation_fragments']
                if row['parts']==previous['6']['parts'])['speaker']==explicit


@pytest.mark.parametrize(('gesture','second','speaker'),[
    ('stroking his beard.', '“I will go alone.”', 'Mira'),
    ('fingering the little black mustache.', '“I will go alone.”', 'Mira'),
    ('Jo stroked his beard.', '“I will go alone.”', None),
    ('stroking his beard.', '“I will go alone,” said Jo.', 'Jo'),
])
def test_reporting_gesture_can_keep_a_same_paragraph_first_person_continuation(gesture,second,speaker):
    line = f'“I can take my hat,” said Mira, {gesture} {second}'
    doc = Document('The plan','text','edition',[Block('line',line,{})])
    reading = plan(doc,{'full_cast':True})
    cast = reading['full_cast']
    roles = {row['id']:row['label'] for row in cast['roles']}
    prior = plan(doc,{'full_cast':True},rule_revision='faithful-106')['full_cast']
    first,last = cast['quotation_fragments']
    assert roles[first['speaker']]=='Mira'
    assert roles.get(last['speaker'])==speaker
    assert last['parts']==prior['quotation_fragments'][1]['parts']
    assert any(row['cast']['speaker']=='narrator' and gesture in row['text']
               for row in reading['utterances'])


@pytest.mark.parametrize(('aside','second','speaker'),[
    (', tenderly taking his hand,','“be at peace, please.”','Mira'),
    (' at parting, holding her hand,','“be at peace, please.”','Mira'),
    (', grasping her meaning intuitively,','“be at peace, please.”','Mira'),
    (', while Nelly was taking his hand,','“be at peace, please.”',None),
    (', Nelly taking his hand,','“be at peace, please.”',None),
    (', gently taking his hand.','“be at peace, please.”',None),
    (', gently taking his hand,','“Be at peace, please.”',None),
    (', gently taking his hand,','“be at peace, please,” said Jo.','Jo'),
])
def test_attached_action_preserves_reported_speech_ownership(aside,second,speaker):
    line = f'“My dear friend!” cried Mira{aside} {second}'
    doc = Document('The reply','text','edition',[Block('reply',line,{})])
    previous,current = (plan(doc,{'full_cast':True},rule_revision=revision)
                        for revision in ('faithful-146','faithful-147'))
    prior = previous['full_cast']['quotation_fragments']
    cast = current['full_cast']
    lead,tail = cast['quotation_fragments']
    assert [lead['parts'],tail['parts']]==[row['parts'] for row in prior]
    roles = {row['id']:row['label'] for row in cast['roles']}
    assert roles[lead['speaker']]=='Mira'
    assert roles.get(tail['speaker'])==speaker
    if speaker=='Mira':
        assert prior[1]['speaker'] is None
        assert tail['basis']=='explicit_reporting_clause' and tail['turn']==lead['turn']
        assert any(aside.strip(' ,') in row['text'] and row['cast']['speaker']=='narrator'
                   for row in current['utterances'])


@pytest.mark.parametrize('column_shift',[False,True])
def test_attached_action_respects_native_pdf_reading_flow(column_shift):
    lines = ('“My dear friend!” cried Mira, tenderly taking his hand,',
             '“be at peace, my dear friend, and know that',
             'I am listening.”')
    blocks = [Block(str(i),text,{'format':'pdf','page':1,'line':i,'tagged_paragraph':'reply',
        'rect':[345 if column_shift and i else 52,720-i*15,510,731-i*15]})
        for i,text in enumerate(lines)]
    reading = plan(Document('The reply','pdf','edition',blocks),{'full_cast':True})
    lead,tail = reading['full_cast']['quotation_fragments']
    assert [row['block'] for row in tail['parts']]==['1','2']
    if column_shift:
        assert tail['speaker'] is None
    else:
        assert tail['speaker']==lead['speaker'] and lead['speaker'] is not None
        assert tail['turn']==lead['turn']


def test_code_cast_uses_witnessed_portrayals_and_distinguishes_neighbors():
    from audiobook.cast_reference import pending

    lines = [
        'The young woman and Mrs. Bell waited beside the dock.',
        '“Where is the boat?” said the young woman anxiously.',
        '“Down by the stairs,” answered Mrs. Bell.',
        '“Then we can reach the inlet,” the young woman said.',
        '“Take my coat,” said Mrs. Bell.',
        '“There is very little time,” said Rowan.',
    ]
    doc = Document('The dock','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    reading = plan(doc,{'full_cast':True})
    old = plan(doc,{'full_cast':True},rule_revision='faithful-64')
    assert not pending({'plan':old,'document':{'metadata':{}}})
    names = {row['id']:row['label'] for row in reading['full_cast']['roles']}
    proposals = {names[role]:proposal for role,proposal in
                 pending({'plan':reading,'document':{'metadata':{}}}).items()}
    ordinary = proposals.pop('Rowan')
    assert ordinary['method']=='editorial_baseline' and 'placement' not in ordinary['profile']
    assert set(proposals)=={'the young woman','Mrs. Bell'}
    assert {row['profile']['placement'] for row in proposals.values()}=={'feminine'}
    assert len({row['profile']['resonance'] for row in proposals.values()})==2
    assert [unit['text'] for unit in reading['utterances']]==[unit['text'] for unit in old['utterances']]
    assert {scope:part['text'] for row in proposals.values()
            for scope,part in row['source_portrayal'].items()}=={
                'reported_subject':'the young woman','reported_title':'Mrs. Bell'}
    assert all(row['method']=='source_portrayal' and row['editorial_acoustics']==['resonance','gesture']
               for row in proposals.values())


def test_conflicting_portrayal_does_not_change_a_named_role():
    lines = ['Mrs. Bell shook his head.', '“The boat is gone,” said Mrs. Bell.']
    doc = Document('The dock','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    cast = plan(doc,{'full_cast':True})['full_cast']
    role = next(row['id'] for row in cast['roles'] if row['label']=='Mrs. Bell')
    dossier = cast['dossiers'][role]
    assert {row['value'] for row in dossier['voice_fit_evidence']}=={'feminine','masculine'}
    assert dossier['actor_proposal']['method']=='editorial_baseline'
    assert 'placement' not in dossier['actor_proposal']['profile']


def test_resolved_reporting_pronoun_reaches_code_cast_without_using_the_aside():
    lines = [
        '“Fabio is our courier. He will wait at the house,” said Eva.',
        '“Do you intend to go alone?” asked Fabio of Mrs. Lane.',
        '“No,” said Mrs. Lane.',
        'The courier looked for a moment at Jasper—the latter thought he was smiling—and then, '
        'solemnly, with a bow, “As the lady pleases!” he said.',
    ]
    doc = Document('The visitor','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    current = plan(doc,{'full_cast':True})
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-85')
    role = next(row['id'] for row in current['full_cast']['roles'] if row['label']=='Fabio')
    assert [unit['text'] for unit in current['utterances']]==[unit['text'] for unit in previous['utterances']]
    assert current['full_cast']['dossiers'][role]['actor_proposal']['profile']['placement']=='masculine'
    placement, = current['full_cast']['dossiers'][role]['voice_fit_evidence']
    assert placement['scope']=='resolved_reporting_pronoun' and placement['source']['text']=='he'
    assert placement['source']['start']==lines[-1].rfind('he said')
    assert 'actor_proposal' not in previous['full_cast']['dossiers'][role]


@pytest.mark.parametrize('report,relation,placement',[
    ('“Wait,” answered Daisy’s mamma.', 'Daisy’s mamma', 'feminine'),
    ('“Wait,” Daisy\'s brother replied.', "Daisy's brother", 'masculine'),
    ("James’ mother said, “Wait.”", 'James’ mother', 'feminine'),
    ('“Wait,” said Daisy’s cousin.', 'Daisy’s cousin', None),
])
def test_kinship_report_names_the_relative_and_keeps_the_full_narrator_tag(report,relation,placement):
    doc = Document('Relatives','text','edition',[
        Block('report',report,{}), Block('own','“Of course,” answered Daisy.',{})])
    reading = plan(doc,{'full_cast':True})
    roles = {row['label']:row['id'] for row in reading['full_cast']['roles']}
    assert roles[relation]!=roles['Daisy']
    fragment, = [item for item in reading['full_cast']['quotation_fragments'] if item.get('kinship_report')]
    source = fragment['mention']
    assert report[source['start']:source['end']]==relation
    window = next(unit for unit in reading['utterances'] if 'Wait' in unit['text'])
    assert window['cast']['speaker']==roles[relation]
    tag = next(unit for unit in reading['utterances'] if relation in unit['text'])
    assert tag['cast']['speaker']=='narrator'
    dossier = reading['full_cast']['dossiers'][roles[relation]]
    assert dossier.get('actor_proposal',{}).get('profile',{}).get('placement')==placement


@pytest.mark.parametrize('tag,label',[
    ("Jacob's son Billy",'Billy'),
    ("Mrs Chiley's niece, Mary",'Mary'),
    ('Daisy’s mamma, Mrs. Miller','Mrs. Miller'),
])
def test_explicit_apposition_links_kinship_and_personal_reporting_names(tag,label):
    relative = tag.rsplit(' ',1)[0] if ', ' not in tag else tag.split(', ',1)[0]
    lines = [f'“This way,” said {tag}, turning toward the gate.',
             f'“The chain is loose,” said {relative}.', '***', f'“Come in,” said {label}.']
    doc = Document('The gate','text','edition',[Block(str(i),text,{},role='scene_break' if text=='***' else 'body')
                                              for i,text in enumerate(lines)])
    reading = plan(doc,{'full_cast':True})
    cast = reading['full_cast']
    actors = {row['speaker'] for row in cast['quotation_fragments']}
    assert len(actors)==1 and None not in actors
    role, = [row for row in cast['roles'] if row['id'] in actors]
    assert role['label']==label and relative in role['aliases']
    link, = [row for row in cast['identity_links'] if row.get('basis')=='kinship_apposition']
    source, = link['evidence']
    assert lines[0][source['start']:source['end']]==tag
    spoken_tag = tag.replace('Mrs.', 'Missus')
    report, = [u for u in reading['utterances'] if u['sources']==['0'] and u['cast']['speaker']=='narrator']
    assert report['text']==f'said {spoken_tag}, turning toward the gate.'


def test_conflicting_named_relatives_keep_explicit_actors_and_scope_the_bare_tag():
    lines = ['“Over here,” said Ben’s daughter Mira.', '“I see,” said Ben’s daughter Lia.',
             '“Hurry,” said Ben’s daughter.']
    doc = Document('The gate','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    cast = plan(doc,{'full_cast':True})['full_cast']
    roles = {row['id']:row['label'] for row in cast['roles']}
    assert [roles[row['speaker']] for row in cast['quotation_fragments']]==['Mira','Lia','Ben’s daughter']
    assert not [row for row in cast.get('identity_links',[]) if row.get('basis')=='kinship_apposition']


def test_narrated_kinship_name_reuses_the_actor_with_exact_scene_evidence():
    lines = ['My brother Robert took his usual seat.', '“What happened?” asked Robert.',
             '“I understand,” said my brother.', '***', '“So do I,” said my brother.']
    doc = Document('The table','text','edition',[Block(str(i),line,{},
        role='scene_break' if line=='***' else 'body') for i,line in enumerate(lines)])
    reading = plan(doc,{'full_cast':True})
    cast = reading['full_cast']
    first,second,later = cast['quotation_fragments']
    assert first['speaker']==second['speaker']!=later['speaker']
    old = plan(doc,{'full_cast':True},rule_revision='faithful-95')['full_cast']
    assert old['quotation_fragments'][0]['speaker']!=old['quotation_fragments'][1]['speaker']
    link, = [entry for entry in cast['identity_links'] if entry.get('basis')=='narrated_kinship_name']
    assert link['role']==first['speaker']
    assert [lines[int(proof['block'])][proof['start']:proof['end']] for proof in link['evidence']]==[
        'My brother Robert','my brother']
    assert next(row for row in reading['utterances'] if row['text']=='said my brother.')['cast']['speaker']=='narrator'


@pytest.mark.parametrize(('introduction','reply'),[
    ('“My brother Robert took his usual seat,” said Mark.','“Yes,” said my brother.'),
    ('My brother Robert walked with my brother John.','“Yes,” said my brother.'),
    ('My brother Robert took his usual seat.','“Robert, you were there,” said my brother.'),
])
def test_narrated_kinship_name_respects_distinct_speakers_and_competing_relatives(introduction,reply):
    lines = [introduction,'“What happened?” asked Robert.',reply]
    doc = Document('The table','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    cast = plan(doc,{'full_cast':True})['full_cast']
    assert not [entry for entry in cast.get('identity_links',()) if entry.get('basis')=='narrated_kinship_name']
    assert cast['quotation_fragments'][-2]['speaker']!=cast['quotation_fragments'][-1]['speaker']


@pytest.mark.parametrize('action,owner',[
    ('Griffin put in.','Griffin'),
    ('Griffin put in the last screw.',None),
])
def test_put_in_owns_the_quote_only_in_a_complete_reporting_clause(action,owner):
    original = f'“Forty years!” {action}'
    doc = Document('The frame','text','edition',[Block('line',original,{})])
    reading = plan(doc,{'full_cast':True})
    fragment, = reading['full_cast']['quotation_fragments']
    speaker = next((row['label'] for row in reading['full_cast']['roles'] if row['id']==fragment['speaker']),None)
    assert speaker==owner
    if owner:
        quotation,report = reading['utterances']
        assert quotation['cast']['label']==owner and quotation['text']=='“Forty years!”'
        assert report['cast']['speaker']=='narrator' and report['text']==action


@pytest.mark.parametrize('tag,owned',[
    ('the saloon-keeper demanded.',True),
    ('the saloon-keeper demanded the money.',False),
])
def test_demanded_speech_report_is_distinct_from_narrated_action(tag,owned):
    doc = Document('The saloon','text','edition',[Block('line',f'“How much did the other mug get?” {tag}',{})])
    reading = plan(doc,{'full_cast':True})
    fragment, = reading['full_cast']['quotation_fragments']
    assert (fragment.get('basis')=='explicit_reporting_clause') is owned
    if owned:
        assert [(u['cast']['label'],u['text']) for u in reading['utterances']]==[
            ('the saloon-keeper','“How much did the other mug get?”'),('Narrator',tag)]


@pytest.mark.parametrize('tag,owner',[
    ('indignantly demanded Billy through the grating of his cell.', 'Billy'),
    ('quietly asked Ada from the window.', 'Ada'),
    ('coldly replied Sir Philip.', 'Sir Philip'),
    ('urgently demanded the money.', None),
    ('suddenly demanded Billy’s badge.', None),
])
def test_leading_manner_in_an_inverted_report_preserves_speech_ownership(tag,owner):
    quote = '“What do we pay rates and taxes for?”'
    doc = Document('The cell','text','edition',[Block('line',f'{quote} {tag}',{})])
    reading = plan(doc,{'full_cast':True})
    fragment, = reading['full_cast']['quotation_fragments']
    if owner is None:
        assert fragment['speaker'] is None
        return
    assert fragment['basis']=='explicit_reporting_clause'
    assert reading['utterances'][0]['cast']['label']==owner
    assert reading['utterances'][0]['text']==quote
    tags = reading['utterances'][1:]
    assert tags and all(unit['cast']['speaker']=='narrator' for unit in tags)
    assert ' '.join(unit['text'] for unit in tags)==tag
    legacy = plan(doc,{'full_cast':True},rule_revision='faithful-126')
    assert legacy['full_cast']['quotation_fragments'][0]['speaker'] is None


@pytest.mark.parametrize('x,y,tail,owned',[
    (40,701,'demanded Billy through the grating of his cell.',True),
    (65,701,'demanded Billy through the grating of his cell.',False),
    (40,685,'demanded Billy through the grating of his cell.',False),
    (40,701,'demanded the money before sunset.',False),
])
def test_leading_reporting_manner_respects_native_pdf_line_geometry(tmp_path,x,y,tail,owned):
    from reportlab.pdfgen.canvas import Canvas

    source = tmp_path/'Cell.pdf'
    pdf = Canvas(str(source),pagesize=(612,792))
    pdf.setFont('Helvetica',14)
    sentence = '“What do we pay rates and taxes for?”'
    pdf.drawString(40,720,f'{sentence} indignantly')
    pdf.drawString(x,y,tail)
    pdf.save()
    document = inspect_source(source)
    before = plan(document,{'full_cast':True},rule_revision='faithful-127')
    after = plan(document,{'full_cast':True})
    old, = before['full_cast']['quotation_fragments']
    quote, = after['full_cast']['quotation_fragments']
    assert old['speaker'] is None
    assert quote['parts']==old['parts']
    assert ' '.join(u['text'] for u in after['utterances'])==' '.join(u['text'] for u in before['utterances'])
    if owned:
        speech,*reports = after['utterances']
        assert speech['text']==sentence and speech['cast']['label']=='Billy'
        assert quote['basis']=='explicit_reporting_clause'
        assert all(u['cast']['speaker']=='narrator' for u in reports)
        assert ' '.join(u['text'] for u in reports)=='indignantly '+tail
    else:
        assert quote['speaker'] is None


@pytest.mark.parametrize('reference,expected',[('the former','Ada'),('the latter','Billy')])
def test_ordered_reporting_reference_resolves_an_exact_people_pair(reference,expected):
    words = '“I was standing quite close to it,”'
    prose = 'On the terrace Ada and Billy divided honours.'
    report = f'said {reference} impressively.'
    document = Document('The terrace','text','edition',[
        Block('earlier','“There she is,” said Ada. “Let us go,” said Billy.',{}),
        Block('pair',prose,{}),
        Block('speech',f'{words} {report}',{}),
    ])
    result = plan(document,{'full_cast':True})
    fragment = result['full_cast']['quotation_fragments'][-1]
    assert fragment['basis']=='cast_exchange'
    witness = fragment['attribution_witness']['parts'][0]
    assert prose[witness['start']:witness['end']]=='Ada and Billy'
    quote,tag = result['utterances'][-2:]
    assert quote['cast']['label']==expected and quote['text']==words
    assert tag['cast']['speaker']=='narrator' and tag['text']==report
    assert all(not role['label'].casefold().startswith(reference) for role in result['full_cast']['roles'])
    old = plan(document,{'full_cast':True},rule_revision='faithful-128')
    assert old['full_cast']['quotation_fragments'][-1]['parts']==fragment['parts']
    assert any(role['label']==f'{reference} impressively' for role in old['full_cast']['roles'])


@pytest.mark.parametrize('prose',[
    'Ada, Chad and Billy divided honours.',
    'Ada and Billy divided honours. Someone else stepped forward.',
    'The title was about the former and the latter.',
])
def test_ambiguous_ordered_report_does_not_mint_a_role(prose):
    document = Document('The terrace','text','edition',[
        Block('earlier','“Look,” said Ada. “Yes,” said Billy. “I see,” said Chad.',{}),
        Block('pair',prose,{}),
        Block('speech','“I stood quite close to it,” said the latter impressively.',{}),
    ])
    result = plan(document,{'full_cast':True})
    fragment = result['full_cast']['quotation_fragments'][-1]
    assert fragment.get('basis')!='cast_exchange'
    assert all('latter' not in role['label'] for role in result['full_cast']['roles'])


def test_former_as_a_modifier_keeps_an_explicit_human_role():
    result = plan(Document('The meeting','text','edition',[
        Block('speech','“I know it well,” said the former mayor.',{}),
    ]),{'full_cast':True})
    speech,tag = result['utterances']
    assert speech['cast']['label']=='the former mayor'
    assert tag['cast']['speaker']=='narrator'


@pytest.mark.parametrize('tail,owner',[
    (', “I am just across from the house.”','Billy'),
    ('; “’Pon my word, I was going to sa—”','Billy'),
    (', “I heard it,” said Clara.','Clara'),
    ('. Clara stepped forward. “I heard it,” she said.','Clara'),
])
def test_resolved_ordered_report_keeps_the_rest_of_the_same_turn(tail,owner):
    source = Document('The terrace','text','edition',[
        Block('earlier','“There she is,” said Ada. “Let us go,” said Billy. “Wait,” said Clara.',{}),
        Block('pair','Ada and Billy met them at the door.',{}),
        Block('speech',f'“My dear Clara,” said the latter{tail}',{}),
    ])
    result = plan(source,{'full_cast':True})
    first,following = result['full_cast']['quotation_fragments'][-2:]
    assert first['basis']=='cast_exchange'
    spoken = {row['id']:row['label'] for row in result['full_cast']['roles']}
    assert spoken[first['speaker']]=='Billy'
    assert spoken[following['speaker']]==owner
    assert (first['turn']==following['turn'])==(owner=='Billy')


def test_inverted_first_person_report_is_locked_before_model_attribution():
    from audiobook.cast_analysis import targets
    from audiobook.full_cast import Analysis

    doc = Document('The blots','text','edition',[Block('line','“But the blots, Turkey,” intimated I.',{})])
    graph = Analysis(doc,{})
    fragment, = graph.discovery['quotation_fragments']
    assert fragment['first_person_report'] is True and list(targets(graph))==[]
    reading = plan(doc,{'full_cast':True})
    assert [(u['cast']['label'],u['text']) for u in reading['utterances']]==[
        ('Narrator','“But the blots, Turkey,” intimated I.')]


def test_contextual_report_keeps_an_unregistered_honorific_with_its_name():
    lines = ['Whereupon Mrs. Griffin spoke. “Well, I know who he was.”',
             '“Forty years!” Griffin put in.']
    doc = Document('The house','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-92')['full_cast']
    current = plan(doc,{'full_cast':True},rule_revision='faithful-93')['full_cast']
    old,following = previous['quotation_fragments']
    corrected,kept = current['quotation_fragments']
    assert old['speaker']==following['speaker']
    assert corrected['speaker'] is None and corrected['parts']==old['parts']
    assert kept==following


@pytest.mark.parametrize(('opening','report','speaker'),[
    ('He left; whereupon Mrs. Griffin spoke. ','','Mrs. Griffin'),
    ('He left; whereupon Mrs. Griffin spoke about the house. ','',None),
    ('He left; whereupon Mrs. Griffin spoke.\n\n','',None),
    ('He left; whereupon Mrs. Griffin spoke. ',' said Douglas.', 'Douglas'),
])
def test_printed_turn_onset_supplies_the_complete_speaker(opening,report,speaker):
    texts = opening.split('\n\n')
    texts[-1] += f'“We know.”{report}'
    doc = Document('The house','text','edition',[Block(str(i),line,{}) for i,line in enumerate(texts)])
    cast = plan(doc,{'full_cast':True})['full_cast']
    fragment, = cast['quotation_fragments']
    roles = {role['id']:role['label'] for role in cast['roles']}
    assert roles.get(fragment['speaker'])==speaker
    if speaker:
        assert fragment['basis']=='explicit_reporting_clause'


def test_contextual_report_uses_the_complete_registered_titled_name():
    lines = ['Mrs. Griffin spoke. “Well, I know who he was.”',
             '“It’s true,” said Mrs. Griffin.', '“Forty years!” Griffin put in.']
    doc = Document('The house','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    cast = plan(doc,{'full_cast':True})['full_cast']
    roles = {row['id']:row['label'] for row in cast['roles']}
    action,reported,other = cast['quotation_fragments']
    assert [roles[row['speaker']] for row in (action,reported,other)]==['Mrs. Griffin','Mrs. Griffin','Griffin']
    evidence, = action['candidates'][0]['evidence']
    assert lines[0][evidence['source']['start']:evidence['source']['end']]=='Mrs. Griffin'


def test_elided_recipient_cannot_swallow_multiple_printed_speaker_turns():
    middle = '"I will--if I am the same size then," said Robert truthfully.'
    lines = ['"It worked!" he whispered to \'Becca. The tent was quiet.',middle,
             'Bill was talking in a low voice to \'Becca. "We must hurry," said Cyril.']
    doc = Document('The tent','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    older = plan(doc,{'full_cast':True},rule_revision='faithful-97')['full_cast']
    current = plan(doc,{'full_cast':True})
    cast = current['full_cast']
    roles = {row['id']:row['label'] for row in cast['roles']}
    assert any(len(row['parts'])>1 for row in older['quotation_fragments'])
    assert all(len(row['parts'])==1 for row in cast['quotation_fragments'])
    quotes = [(u['text'],u['cast']['label']) for u in current['utterances'] if u['cast']['label']!='Narrator']
    assert quotes == [('"I will--if I am the same size then,"','Robert'),('"We must hurry,"','Cyril')]


@pytest.mark.parametrize(('lines','speaker'),[
    (['At last the door opened. Mr. Whittington spoke\nagain:', '“Please come in.”'],'Mr. Whittington'),
    (['Mr. Winkle rose to say with great\nelegance, “I move that we adjourn.”'],'Mr. Winkle'),
    (['Mr. Winkle rose to say farewell. “I move that we adjourn.”'],None),
    (['Mr. Whittington spoke again about an old case.', '“Please come in.”'],None),
])
def test_named_speech_openings_preserve_the_title_and_reporting_boundary(lines,speaker):
    doc = Document('The meeting','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    cast = plan(doc,{'full_cast':True})['full_cast']
    roles = {row['id']:row['label'] for row in cast['roles']}
    fragment, = cast['quotation_fragments']
    assert roles.get(fragment['speaker'])==speaker
    if speaker:
        assert fragment['basis']=='explicit_reporting_clause'


@pytest.mark.parametrize(('reply','linked'), [
    ('“Why, of course I do!” he wheezed. “It s Mr. Arthur Finch, the cartographer. Remember you!”', True),
    ('“Why, of course I do!” he said. “You are Arthur Finch.”', True),
    ('“Why, of course I do!” he said. “It is Arthur Finch I hope to see.”', False),
    ('“Why, of course I do!” he said. Jones looked away. “You are Arthur Finch.”', False),
])
def test_recognition_reply_links_source_names_before_actor_design(reply, linked):
    lines = [
        'Finch shook his head.',
        '“I think you must recollect me, Mr. Paul Jones,” said Finch,\nquietly.',
        reply,
        '“I will take you there,” said Arthur Finch.',
    ]
    doc = Document('A meeting','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-65')
    after = plan(doc,{'full_cast':True})
    old,cast = (reading['full_cast'] for reading in (before,after))
    names = [role for role in cast['roles'] if role['label'].endswith('Finch')]
    assert len(names)==(1 if linked else 2)
    assert [q['parts'] for q in old['quotation_fragments']]==[q['parts'] for q in cast['quotation_fragments']]
    assert ' '.join(unit['text'] for unit in before['utterances'])==' '.join(unit['text'] for unit in after['utterances'])
    if linked:
        link, = cast['identity_links']
        assert link['basis']=='recognition_reply' and set(link['forms'])=={'Finch','Arthur Finch'}
        assert names[0]['aliases']==['Finch','Arthur Finch']
        assert cast['quotation_fragments'][0]['speaker']==cast['quotation_fragments'][-1]['speaker']==link['role']
        assert cast['dossiers'][link['role']]['actor_proposal']['method']=='source_portrayal'


def test_witnessed_alias_invalidates_alternation_between_the_same_person():
    lines = [
        '“My name is Arthur Finch,” said Finch.',
        '“I should like to hear your story,” said Arthur Finch. “What happened then?”',
        '“The letter arrived at midnight.”',
        '“Do you still have it?” said Finch.',
    ]
    doc = Document('A meeting','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-66')
    after = plan(doc,{'full_cast':True})
    old, new = (reading['full_cast']['quotation_fragments'] for reading in (before,after))
    assert [row['parts'] for row in old]==[row['parts'] for row in new]
    assert old[3]['basis']=='contextual_speaker' and old[3]['speaker']==old[0]['speaker']
    assert new[3]['speaker'] is None and not new[3]['candidates']
    assert all(new[index]['speaker']==old[index]['speaker'] for index in (0,1,2,4))
    assert ' '.join(unit['text'] for unit in before['utterances'])==' '.join(unit['text'] for unit in after['utterances'])
    assert next(unit['cast']['speaker'] for unit in after['utterances'] if unit['text']==lines[2])=='narrator'


def test_explicit_self_name_retains_individually_pinned_roles():
    lines = ['“My name is Arthur Finch,” said Finch.','“Take a seat,” said Arthur Finch.']
    doc = Document('A meeting','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    old = plan(doc,{'full_cast':True},rule_revision='faithful-65')['full_cast']
    roles = {role['label']:role['id'] for role in old['roles']}
    merged = plan(doc,{'full_cast':True})['full_cast']
    assert [link['basis'] for link in merged['identity_links']]==['spoken_self_name']
    pinned = plan(doc,{'full_cast':{'roles':{roles[name]:{'label':name,'voice':'narrator'}
                   for name in ('Finch','Arthur Finch')}}})['full_cast']
    assert not pinned.get('identity_links')
    assert {row['speaker'] for row in pinned['quotation_fragments']}=={roles['Finch'],roles['Arthur Finch']}


@pytest.mark.parametrize(('gesture','contradiction','pinned','linked'), [
    ('The hands of Finch, never still, opened and shut, which was Arthur’s sign of distress.', '', False, True),
    ('The hands of Arthur trembled, which was Finch’s customary sign of distress.', '', False, True),
    ('The hands of Arthur lifted, which was Finch’s sign to start the departure.', '', False, False),
    ('The hands of Finch trembled.', '', False, False),
    ('“The hands of Finch trembled, which was Arthur’s sign of distress.”', '', False, False),
    ('The hands of Finch trembled, which was Arthur’s sign of distress.', 'Arthur spoke to Finch.', False, False),
    ('The hands of Finch trembled, which was Arthur’s sign of distress.', '', True, False),
])
def test_narrated_personal_sign_binds_existing_names_and_resumes_owned_speech(gesture,contradiction,pinned,linked):
    lines = [
        'Arthur Finch was the first arrival.',
        '“I found the pocket book,” said Finch.',
        gesture+(' '+contradiction if contradiction else ''),
        '“I need to explain,” Arthur went on, “that I lost the map”\ufeff—Finch was quite sincere. “I retraced my steps.”',
    ]
    doc = Document('The pocket book','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-131')
    old = before['full_cast']
    options = {'roles':{role['id']:{'label':role['label'],'voice':'narrator'}
                       for role in old['roles'] if role['label'] in ('Arthur','Finch')}} if pinned else {}
    after = plan(doc,{'full_cast':options})
    cast = after['full_cast']
    assert [row['parts'] for row in old['quotation_fragments']]==[row['parts'] for row in cast['quotation_fragments']]
    assert ''.join(''.join(unit['text'].split()) for unit in before['utterances'])==''.join(
        ''.join(unit['text'].split()) for unit in after['utterances'])
    assert not old.get('identity_links')
    continuation = next(unit for unit in after['utterances'] if 'I retraced my steps.' in unit['text'])
    if linked:
        link, = cast['identity_links']
        assert link['basis']=='narrated_name_sign'
        assert set(link['forms'])=={'Arthur','Finch','Arthur Finch'}
        for part in link['evidence']:
            assert part['sha256']==digest(lines[int(part['block'])][part['start']:part['end']].encode())
        assert continuation['cast']['speaker']==link['role']
        assert continuation['text']=='“I retraced my steps.”'
        aside = next(unit for unit in after['utterances'] if 'quite sincere' in unit['text'])
        assert aside['cast']['speaker']=='narrator'
    else:
        assert not cast.get('identity_links')
        assert continuation['cast']['speaker']=='narrator'


@pytest.mark.parametrize('aside,beat,report,linked', [
    ('—he did not address Thery—', 'He seemed anxious to exculpate himself from the unspoken charge.',
     'he went on breathlessly', True),
    ('—he did address Thery—', 'He seemed anxious to exculpate himself from the unspoken charge.',
     'he went on breathlessly', False),
    ('—he did not address Thery—', 'He waited for Thery to answer.', 'he went on breathlessly', False),
    ('—he did not address Thery—', 'He seemed anxious to exculpate himself from the unspoken charge.',
     'she went on breathlessly', False),
    ('—he did not address Thery—', 'Thery seemed anxious to give his account.', 'he went on breathlessly', False),
])
def test_unaddressed_listener_stays_out_of_the_resumed_account(aside,beat,report,linked):
    lines = ['“I am listening,” said Thery.',
             '“Only once,” interrupted Leon quickly, “and not by my wish”'+aside+
             '“I advised against it. You remember?” '+beat+
             ' “It was a miserable little thing, and I was in Madrid,” '+report+
             ', “and they came to me from a factory.”']
    doc = Document('The factory','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    baseline = plan(doc,{'full_cast':True},rule_revision='faithful-148')
    candidate = plan(doc,{'full_cast':True})
    previous = baseline['full_cast']['quotation_fragments']
    fragments = candidate['full_cast']['quotation_fragments']
    assert [row['parts'] for row in fragments]==[row['parts'] for row in previous]
    lead,joined,third,fourth,last = [row for row in fragments if row['parts'][0]['block']=='1']
    assert lead['speaker']==joined['speaker'] and lead['speaker']!=fragments[0]['speaker']
    if linked:
        assert all(row['speaker']==lead['speaker'] and row['basis']=='verified_cast_report'
                   for row in (third,fourth,last))
        for row in (third,fourth,last):
            assert row['attribution_witness']['parts']
        for printed in ('did not address Thery', 'exculpate himself', 'went on breathlessly'):
            assert all(u['cast']['speaker']=='narrator' for u in candidate['utterances'] if printed in u['text'])
    else:
        assert all(row.get('basis')!='verified_cast_report' for row in (third,fourth,last))


@pytest.mark.parametrize('indent',[40,72])
def test_resumed_account_uses_verified_pdf_wraps(tmp_path,indent):
    from reportlab.pdfgen.canvas import Canvas

    path=tmp_path/'The Account.pdf'
    pdf=Canvas(str(path),pagesize=(2100,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(40,752,'“I am listening,” said Thery.')
    pdf.drawString(40,708,'“Only once,” interrupted Leon quickly, “and not by my wish”—he did not address Thery—'
                   '“I advised against it. You remember?” He seemed anxious to exculpate himself. '
                   '“It was a miserable little thing, and I was in Madrid,” he went on breathlessly,')
    pdf.drawString(indent,689,'“and they came to me from a factory.”')
    pdf.save()
    result=plan(inspect_source(path),{'full_cast':True})
    _,lead,joined,third,resumed,tail=result['full_cast']['quotation_fragments']
    assert lead['speaker']==joined['speaker']==third['speaker']==resumed['speaker']
    assert resumed['basis']=='verified_cast_report'
    assert tail['speaker']==(lead['speaker'] if indent==40 else None)


@pytest.mark.parametrize('case',['reading','named_action','third_speaker','new_subject','intervening_reply',
                                 'changed_report','authored_question'])
def test_directed_question_keeps_the_actor_and_the_named_listener_distinct(case):
    blocks = [
        '“Let me see,” said Ada.',
        'The two friends leaned over it, and Ada took it up and examined it closely.',
        '“The conservatory,” she read the inscription, and then, looking at the back of the card, '
        'she stared in amazement, and at last turned to Luca with a look of surprise.',
        '“Do you know what you have found?” she said.',
        '“A letter from my aunt,” said Luca.',
    ]
    if case=='named_action':
        blocks[2] = 'Ada turned to Luca with a smile.'
    elif case=='third_speaker':
        blocks.insert(1, '“Let me help,” said Ellen.')
        blocks[-1] = blocks[-1].replace('Luca','Ellen')
        blocks.insert(1, '“I will wait,” said Luca.')
    elif case=='new_subject':
        blocks[2] = blocks[2].replace('she stared','Ellen stared')
        blocks.insert(1, '“Let me help,” said Ellen.')
    elif case=='intervening_reply':
        blocks.insert(-1,'Luca looked down and Ellen moved between them.')
    elif case=='changed_report':
        blocks[-2] = blocks[-2].replace('she said','he said')
    doc = Document('The letter','text','edition',[Block(str(i),value,{}) for i,value in enumerate(blocks)])
    if case=='authored_question':
        doc.blocks[-2].locator['speech_owner'] = {'speaker':'character:editor'}
        doc.metadata['authored_speakers'] = [{'id':'character:editor','label':'Ellen'}]
    previous = plan(doc,{'full_cast':True},rule_revision='faithful-150')['full_cast']
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    old, new = previous['quotation_fragments'],cast['quotation_fragments']
    assert [quote['parts'] for quote in old]==[quote['parts'] for quote in new]
    roles = {role['label']:role['id'] for role in cast['roles']}
    if case in {'reading','named_action'}:
        question, answer = new[-2:]
        assert question['speaker']==roles['Ada'] and answer['speaker']==roles['Luca']
        assert question['basis']=='verified_cast_report'
        assert len(question['attribution_witness']['parts']) == (4 if case=='reading' else 3)
        narrator_lines = [u['text'] for u in result['utterances'] if u['cast']['speaker']=='narrator']
        assert any('she said' in line for line in narrator_lines)
    else:
        assert [quote['speaker'] for quote in old]==[quote['speaker'] for quote in new]


@pytest.mark.parametrize('indent',[40,72])
def test_directed_question_accepts_only_a_verified_pdf_wrap(tmp_path,indent):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path/'The Letter.pdf'
    pdf = Canvas(str(path),pagesize=(1100,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(40,752,'“Let me see,” said Ada.')
    pdf.drawString(40,712,'Ada opened the letter.')
    pdf.drawString(40,672,'“The conservatory,” she read the inscription, and then, looking at the back of the card,')
    pdf.drawString(indent,653,'she stared in amazement, and at last turned to Luca with a look of surprise.')
    pdf.drawString(40,613,'“Do you know what you have found?” she said.')
    pdf.drawString(40,573,'“A letter from my aunt,” said Luca.')
    pdf.save()
    result = plan(inspect_source(path),{'full_cast':True})['full_cast']
    question,answer = result['quotation_fragments'][-2:]
    labels = {role['id']:role['label'] for role in result['roles']}
    assert labels[answer['speaker']]=='Luca'
    if indent==40:
        assert labels[question['speaker']]=='Ada'
        assert question['basis']=='verified_cast_report'
        assert len(question['attribution_witness']['parts'])==5
    else:
        assert question.get('basis')!='verified_cast_report'


@pytest.mark.parametrize('case',['same_speaker','named_interruption','other_pronoun','new_paragraph'])
def test_added_reports_preserve_a_named_speaker_after_an_impersonal_outcome(case):
    lead = '“This to my face!” replied Sir Wulfric. But the appeal seemed to have gone home.'
    rest = ('“Yet thou sayest sooth,” he added thoughtfully. '
            '“Go where thou wilt,” he added nobly, “thou art free.”')
    if case=='named_interruption':
        lead += ' Jakin strode forwards.'
    elif case=='other_pronoun':
        rest = rest.replace('he added nobly','she added nobly')
    lines = [lead,rest] if case=='new_paragraph' else [lead+' '+rest]
    document = Document('The appeal','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    policy = {'full_cast':True}
    before = plan(document,policy,rule_revision='faithful-149')
    after = plan(document,policy)
    previous = before['full_cast']['quotation_fragments']
    fragments = after['full_cast']['quotation_fragments']
    assert [row['parts'] for row in previous]==[row['parts'] for row in fragments]
    if case=='same_speaker':
        lead_quote,*additions = fragments
        assert all(row['speaker']==lead_quote['speaker'] and row['basis']=='verified_cast_report'
                   for row in additions)
        assert all(row['attribution_witness']['parts'] for row in additions)
        assert all(row['cast']['speaker']=='narrator' for row in after['utterances']
                   if 'added ' in row['text'] or 'the appeal' in row['text'])
    else:
        assert [row['speaker'] for row in previous]==[row['speaker'] for row in fragments]


@pytest.mark.parametrize('indent',[40,72])
def test_added_reports_keep_a_tail_through_verified_native_pdf_wraps(tmp_path,indent):
    from reportlab.pdfgen.canvas import Canvas

    document=tmp_path/'The Appeal.pdf'
    pdf=Canvas(str(document),pagesize=(2100,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(40,752,'“This to my face!” replied Sir Wulfric. But the appeal seemed to have gone home. '
                   '“Yet thou sayest sooth,” he added thoughtfully. “Go where thou wilt,” he added nobly,')
    pdf.drawString(indent,733,'“thou art free.”')
    pdf.save()
    result=plan(inspect_source(document),{'full_cast':True})
    lead,first,second,tail=result['full_cast']['quotation_fragments']
    assert first['speaker']==second['speaker']==lead['speaker']
    assert tail['speaker']==(lead['speaker'] if indent==40 else None)


@pytest.mark.parametrize('case',['confirmed','different_caller','third_actor','echo_mismatch','different_tag',
                                'new_scene','authored_owner','new_paragraph'])
def test_echoed_neuter_exchange_keeps_both_reported_replies(case):
    rows = [
        '“I want to know,” Ada went on, “because the choice matters to us.”',
        'Ada had meant to say that. It is one thing to ask and another to speak.',
        '“Child,” said the lantern, “I can only advise you to think first”--',
        '“But I thought you never gave advice.”',
        '“That piece doesn’t count,” it said. “You’ll never take it!”',
        '“Would you say wings would be a silly wish?”',
        '“Wings?” it said. “I should think you might do worse.”',
        '“Tell me,” said Ada, “could you explain why?”',
    ]
    if case=='different_caller':
        rows[-1] = rows[-1].replace('Ada','Jane')
    if case=='third_actor':
        rows[1] = 'Ada had meant to say that. A stranger joined them.'
    if case=='echo_mismatch':
        rows[6] = rows[6].replace('Wings?','Farms?')
    if case=='different_tag':
        rows[4] = rows[4].replace('it said','he said')
    if case=='new_scene':
        rows.insert(5,'* * *')
    if case=='new_paragraph':
        rows[6:7] = rows[6].split(' “I should')
        rows[7] = '“I should'+rows[7]
    locators = [{'speech_owner':{'speaker':'ada'}} if case=='authored_owner' and i==5 else {}
                for i in range(len(rows))]
    doc = Document('Story','text','edition',[Block(str(i),line,locators[i]) for i,line in enumerate(rows)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-136')
    after = plan(doc,{'full_cast':True})
    old,new = (p['full_cast']['quotation_fragments'] for p in (before,after))
    assert [quote['parts'] for quote in old]==[quote['parts'] for quote in new]
    assert [row['source'] for row in before['decisions']]==[row['source'] for row in after['decisions']]
    def words(p):
        return re.findall(r"[\w]+(?:[’'][\w]+)?",' '.join(u['text'] for u in p['utterances']))
    assert words(before)==words(after)
    changed = [q for p,q in zip(old,new,strict=True) if p['speaker']!=q['speaker']]
    if case!='confirmed':
        assert not changed
        return
    assert len(changed)==6
    labels = {r['id']:r['label'] for r in after['full_cast']['roles']}
    assert [labels[q['speaker']] for q in changed]==[
        'Ada','the lantern','the lantern','Ada','the lantern','the lantern']
    assert all(q['basis']=='verified_cast_report' for q in changed)
    for part in changed[0]['attribution_witness']['parts']:
        assert part['visible_sha256']==digest(rows[int(part['block'])][part['start']:part['end']].encode())
    assert all(u['cast']['speaker']=='narrator' for u in after['utterances'] if 'it said.' in u['text'])
    from audiobook.cast_evidence import scan
    from audiobook.full_cast import Analysis

    packets,_ = scan(Analysis(doc,{}),verify_ownership=True)
    for quote in changed:
        part, = quote['parts']
        assert any(priority==3 and window['source']['block']==part['block']
                   for window,priority in packets[quote['speaker']].values())


@pytest.mark.parametrize('case',['confirmed','missing_departure','different_speaker','different_question',
                                'new_scene','authored_owner','unattached_continuation'])
def test_injury_reply_uses_the_narrated_speaker_across_pronouns(case):
    rows = [
        '“Wait here,” said the lantern, “I can still catch up.”',
        'Ada looked back.',
        'The lantern caught its breath and drew back.',
        '“I feel better,” it said, gasping slightly. “I can catch up.”',
        '“Are you hurt?” said Ada.',
        '“My hand, thanks,” said she, “but you were right to stop.”',
        'It rubbed dust off its hand and left the room.',
    ]
    if case=='missing_departure':
        rows[-1] = 'They went downstairs.'
    elif case=='different_speaker':
        rows[5] = rows[5].replace('said she','said Meg')
    elif case=='different_question':
        rows[4] = rows[4].replace('Are you hurt?','Who took it?')
    elif case=='new_scene':
        rows.insert(4,'* * *')
    elif case=='unattached_continuation':
        rows[5:6] = ['“My hand, thanks,” said she.', '“But you were right to stop.”']
    doc = Document('Story','text','edition',[
        Block(str(i),line,{'speech_owner':{'speaker':'ada'}} if case=='authored_owner' and i==5 else {})
        for i,line in enumerate(rows)])
    old = plan(doc,{'full_cast':True},rule_revision='faithful-143')
    new = plan(doc,{'full_cast':True})
    previous,current = (p['full_cast']['quotation_fragments'] for p in (old,new))
    assert [q['parts'] for q in previous]==[q['parts'] for q in current]
    assert [d['source'] for d in old['decisions']]==[d['source'] for d in new['decisions']]
    def spoken_words(p):
        return re.findall(r"[\w]+(?:[’'][\w]+)?",' '.join(unit['text'] for unit in p['utterances']))

    assert spoken_words(old)==spoken_words(new)
    verified = [quote for quote in current if quote.get('basis')=='verified_cast_report']
    if case!='confirmed':
        assert not verified
        return
    assert len(verified)==4
    actor, = (row['id'] for row in new['full_cast']['roles'] if row['label']=='the lantern')
    assert {quote['speaker'] for quote in verified}=={actor}
    for quote in verified:
        for part in quote['attribution_witness']['parts']:
            assert part['visible_sha256']==digest(rows[int(part['block'])][part['start']:part['end']].encode())
    assert any(u['cast']['speaker']=='narrator' and 'said she,' in u['text'] for u in new['utterances'])
    assert any(u['cast']['label']=='Ada' and 'Are you hurt?' in u['text'] for u in new['utterances'])


@pytest.mark.parametrize('case',['confirmed','one_gloss','in_dialogue','distinct','another','either','explicit'])
def test_narrated_gloss_merges_only_the_two_reports_in_its_scene(case):
    story = ['The children had found a Psammead, or Sand-fairy.',
             '“I can help,” said the Psammead.',
             '“Take your time,” said Anthea.',
             '“Bring it closer,” said the Sand-fairy.',
             '* * *',
             '“I live here,” said the Psammead.',
             '“Stand still,” said the Sand-fairy.',
             '* * *',
             'They remembered the Psammead, or Sand-fairy, from the gravel-pit.',
             '“I remember too,” said Anthea.']
    if case=='one_gloss':
        story[8] = 'They remembered their visit to the gravel-pit.'
    if case=='in_dialogue':
        story[8] = '“Do you remember the Psammead, or Sand-fairy, from the gravel-pit?”'
    if case=='either':
        story[0] = 'They wondered whether to call the Psammead, or Sand-fairy.'
        story[8] = 'They were unsure whether they wanted the Psammead, or Sand-fairy.'
    if case=='distinct':
        story.insert(4,'The Psammead turned to the Sand-fairy.')
    if case=='another':
        story.insert(4,'They met another Sand-fairy in the gravel-pit.')
    doc = Document('Story','text','edition',[Block(str(i),line,{}) for i,line in enumerate(story)])
    original = plan(doc,{'full_cast':{}},rule_revision='faithful-135')['full_cast']
    before = original['quotation_fragments']
    options = {}
    if case=='explicit':
        options['roles'] = {before[0]['speaker']:{'label':'the Psammead','voice':'narrator'},
                            before[2]['speaker']:{'label':'the Sand-fairy','voice':'cast:nigel-thornberry'}}
        before = plan(doc,{'full_cast':options},rule_revision='faithful-135')['full_cast']['quotation_fragments']
    revised = plan(doc,{'full_cast':options})['full_cast']
    after = revised['quotation_fragments']
    assert [quote['parts'] for quote in after]==[quote['parts'] for quote in before]
    assert [quote['speaker'] for quote in after[3:5]]==[quote['speaker'] for quote in before[3:5]]
    links = [row for row in revised.get('identity_links',()) if row.get('basis')=='narrated_descriptor_gloss']
    if case=='confirmed':
        link, = links
        assert after[0]['speaker']==after[2]['speaker']==link['role']
        assert after[1]['speaker']==before[1]['speaker']
        for part in link['evidence']:
            assert part['sha256']==digest(story[int(part['block'])][part['start']:part['end']].encode())
    else:
        assert not links
        assert after[0]['speaker']!=after[2]['speaker']


@pytest.mark.parametrize('case',['stable','titles_only','dream','costume','uncertain','speech_only'])
def test_narrator_gloss_supplies_body_evidence_to_the_resolved_actor(case):
    from audiobook import cast_claims, cast_evidence
    from audiobook.full_cast import Analysis

    line = {
        'stable':'They remembered the Psammead, or Sand-fairy, that evening.',
        'titles_only':'They remembered the Psammead, or Sand-fairy, that evening.',
        'dream':'In a dream they remembered the Psammead, or Sand-fairy.',
        'costume':'In that costume the Psammead, or Sand-fairy, stood very still.',
        'uncertain':'They wondered whether to call the Psammead, or Sand-fairy.',
        'speech_only':'“Did you see the Psammead, or Sand-fairy?” asked Ann.',
    }[case]
    introduction = 'They found the Psammead, or Sand-fairy.' if case=='titles_only' else 'They found a Psammead, or Sand-fairy.'
    paragraphs = [introduction,
                  '“I can help,” said the Psammead.',
                  '“Take your time,” said Ann.',
                  '“Bring it closer,” said the Sand-fairy.',
                  '* * *',line,'“I remember too,” said Ann.']
    doc = Document('The guardian','text','edition',[Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-140')['full_cast']
    new = plan(doc,{'full_cast':{}})['full_cast']
    assert [q['speaker'] for q in new['quotation_fragments']]==[q['speaker'] for q in old['quotation_fragments']]
    role = new['quotation_fragments'][0]['speaker']
    assert 'embodiment' not in old['dossiers'][role]['actor_proposal']
    assert all('embodiment' not in row.get('actor_proposal',{})
               for identifier,row in new['dossiers'].items() if identifier!=role)
    analysis = Analysis(doc,{},source_voice_fit=16)
    bodies = analysis.named_bodies.get(role,[])
    if case!='stable':
        assert not bodies and 'embodiment' not in new['dossiers'][role]['actor_proposal']
        return
    proof, = bodies
    assert proof['value']=='sand-fairy'
    assert {row['block'] for row in (proof['source'],*proof['related_sources'])}=={'0','5'}
    role_packet, = [packet for packet in cast_evidence.packets(analysis,2048,role_evidence_revision=8)
                    if packet['role']==role and packet['group']=='character']
    dossier = {'claims':{},'evidence':{}}
    cast_claims.named_portrayals(role_packet,dossier)
    claim, = dossier['claims'].values()
    assert claim['source_observation']=={'body':'sand-fairy'} and len(claim['support'])==2
    proposal = new['dossiers'][role]['actor_proposal']
    assert proposal['embodiment']['name']=='sand-fairy'
    assert proposal['profile']=={'texture':'weathered grain','gesture':'connected sweep'}


@pytest.mark.parametrize('case',['recognized','different_visit','duplicate_arrival','distinct_keeper'])
def test_recognized_visitor_keeps_the_recognition_with_the_narrator(case):
    event = 'A keeper came into my garden.'
    story = ['Chapter I',event,'“Are you lost?” I asked.','“Who is there?” he said.',
             'The keeper picked up the lantern.','The keeper stopped at the path.',
             'Chapter II','“I know this way,” said the keeper.',
             'Chapter III','I recognised him at once.','“You are the keeper who came into my garden.”',
             '“We should leave,” said the keeper.']
    if case=='different_visit':
        story[-2] = '“You are the keeper who came into my study.”'
    elif case=='duplicate_arrival':
        story.insert(5,event)
    elif case=='distinct_keeper':
        story.insert(5,'Another keeper appeared on the path.')
    blocks = [Block(str(index),text,{}) for index,text in enumerate(story)]
    source = Document('The keeper','text','edition',blocks)
    previous = plan(source,{'full_cast':{}},rule_revision='faithful-181')['full_cast']
    current = plan(source,{'full_cast':{}})['full_cast']
    first,last = (graph['quotation_fragments'] for graph in (previous,current))
    assert [row['parts'] for row in first]==[row['parts'] for row in last]
    assert last[0]['speaker']==first[0]['speaker']
    roles = [row for row in current['roles'] if row['label']=='the keeper']
    links = [link for link in current.get('identity_links',()) if link['basis']=='recognized_visit']
    if case!='recognized':
        assert not links and len(roles)==2
        return
    role, = roles
    link, = links
    assert role['scope_scenes']==[1,2,3]
    assert link['role']==role['id']==last[2]['speaker']==last[4]['speaker']
    assert last[3]['speaker']=='narrator'
    evidence = [blocks[int(row['block'])].source[row['start']:row['end']] for row in link['evidence']]
    assert evidence[0]==event[:-1]
    assert 'I recognised him at once.' in evidence
    assert '“You are the keeper who came into my garden.”' in evidence


@pytest.mark.parametrize('case',['same_visitor','wrong_sighting','new_speaker','unmatched_repeat'])
def test_witnessed_visit_preserves_narrator_and_visitor_speech(case):
    arrival = 'A keeper came into my garden. I looked down and saw him by the steps.'
    question,reply,follow,answer = ('“Where are you going?”','“God knows.”',
                                    '“Are you trying to hide?”','“That’s it.”')
    paragraphs = [arrival,question+' I asked.',reply,follow,answer,'“Come inside,” I said.',
                  '“Is it safe?” he asked.','“What has happened?” I asked.',
                  '“What hasn’t?” I could see he made a gesture of despair. “We lost the key,” he repeated.',
                  '“I lay still,” he said, “while the gate was closing.”',
                  'The keeper examined his hands.','The keeper reached for the lantern.']
    if case=='wrong_sighting':
        paragraphs[0] = arrival.replace('saw him','saw her')
    if case=='new_speaker':
        paragraphs.insert(1,'Another visitor stepped in.')
    prior = '“There’s nothing left. We’re beat.”'
    repeat = '“We’re beat.”' if case!='unmatched_repeat' else '“We have to go.”'
    story = ['Chapter I',*paragraphs,'Chapter II','“I know this road,” said the keeper.',
             'Chapter III','I recognised him at once.','“You are the keeper who came into my garden.”',
             prior,'I stared. I understood as soon as he spoke. He repeated his words, '+repeat,
             '“So we should leave,” said the keeper.']
    blocks = [Block(str(index),text,{}) for index,text in enumerate(story)]
    document = Document('The keeper','text','edition',blocks)
    old = plan(document,{'full_cast':{}},rule_revision='faithful-182')['full_cast']
    current = plan(document,{'full_cast':{}})['full_cast']
    original,observed = (graph['quotation_fragments'] for graph in (old,current))
    assert [row['parts'] for row in original]==[row['parts'] for row in observed]
    actor, = [row['id'] for row in current['roles'] if row['label']=='the keeper']
    owners = {''.join(blocks[int(part['block'])].source[part['start']:part['end']]
                      for part in row['parts']):row['speaker'] for row in observed}
    initial = {question:'narrator',reply:actor,follow:'narrator',answer:actor,'“Is it safe?”':actor,
               '“What hasn’t?”':actor,'“while the gate was closing.”':actor}
    for quote,owner in initial.items():
        assert owners[quote]==(None if case in ('wrong_sighting','new_speaker') else owner)
    assert owners[prior]==owners[repeat]==(None if case=='unmatched_repeat' else actor)


@pytest.mark.parametrize('case',['confirmed','same_title','different_caller','different_request',
                                'refusal','different_paragraph','ambiguous','distinct','one_gloss','explicit',
                                'pdf_wrap','pdf_report_column','pdf_gloss_column'])
def test_recalled_agreement_keeps_one_actor_in_the_exact_two_chapters(case):
    request = '“Won’t you let us have our wish just when we think of it, and just where we happen to be?” said Cyril.'
    response = '“It’ll only end in trouble,” said the Psammead, stretching its arms. “Have it your own way.”'
    recall = ('“Don’t you remember yesterday?” said the Sand-fairy, still more disagreeably. '
              '“You asked me to let you have your wishes wherever you happened to be, and you’ve got it.”')
    caller = '“I didn’t know it,” said Robert.' if case=='different_caller' else '“I didn’t know it,” said Cyril.'
    if case=='same_title':
        recall = recall.replace('the Sand-fairy','the Psammead')
    if case=='different_request':
        recall = recall.replace('wherever you happened to be','at the castle when the garrison sleeps')
    if case=='refusal':
        response = response.replace('Have it your own way','I refuse to grant it')
    responses = response.split(' “Have') if case=='different_paragraph' else [response]
    if case=='different_paragraph':
        responses[1] = '“Have'+responses[1]
    story = ['Chapter III','They found a Psammead, or Sand-fairy.','“Look,” said Anthea.',
             'Chapter VIII','“I am here,” said the Psammead.',
             'Chapter IX',request,*responses,'“Good-bye,” said Cyril.',
             'Chapter X',caller,recall,'“Thank you,” said Cyril.',
             'Chapter XI','They saw their old acquaintance.' if case=='one_gloss' else
             'They remembered the Psammead, or Sand-fairy.','“Look again,” said Anthea.']
    if case=='ambiguous':
        story[8:8] = [request,response,'“Good-bye,” said Cyril.']
    if case=='distinct':
        story.insert(story.index(recall),'The Psammead turned to the Sand-fairy.')
    blocks = []
    for i,line in enumerate(story):
        parts = [line]
        cut = (line.find(' Psammead, stretching') if line==response else
               line.find(' Sand-fairy') if line.startswith('They found ') else -1)
        native = case.startswith('pdf_')
        if native and cut>=0:
            parts = [line[:cut],line[cut+1:]]
        separate = (line==response and case=='pdf_report_column'
                    or line.startswith('They found ') and case=='pdf_gloss_column')
        for index,text in enumerate(parts):
            x = 250 if index and separate else 50
            rect = [x,700-index*15,520,712-index*15]
            locator = {'format':'pdf','page':i+1,'line':index,'rect':rect} if native else {}
            blocks.append(Block(str(len(blocks)),text,locator))
    document = Document('The wish','pdf' if native else 'text','edition',blocks)
    before = plan(document,{'full_cast':{}},rule_revision='faithful-138')
    owner = before['full_cast']['quotation_fragments']
    original = owner[3]['speaker']
    settings = {'roles':{original:{'label':'the Psammead','voice':'cast:nigel-thornberry'}}} if case=='explicit' else {}
    updated = plan(document,{'full_cast':settings})
    result = updated['full_cast']
    fragments = result['quotation_fragments']
    assert [quote['parts'] for quote in fragments]==[quote['parts'] for quote in owner]
    links = [row for row in result.get('identity_links',()) if row.get('basis')=='recalled_agreement']
    if case not in ('confirmed','same_title','pdf_wrap'):
        assert not links
        return
    link, = links
    if case!='pdf_wrap':
        assert link['role']==original
    assert [quotation['speaker'] for quotation in (fragments[3:5]+fragments[7:9])]==[link['role']]*4
    assert fragments[1]['speaker']==owner[1]['speaker']!=link['role']
    role, = [role for role in result['roles'] if role['id']==link['role']]
    assert role['scope_scenes']==link['scenes']
    for part in link['evidence']:
        assert part['sha256']==digest(blocks[int(part['block'])].source[part['start']:part['end']].encode())
    if case=='confirmed':
        cast_file = {'source_sha256':document.source_sha256,
                     'roles':{role['id']:{'label':role['label'],'voice':'cast:nigel-thornberry'}}}
        reimported = plan(document,{'full_cast':cast_file})
        assert [row['speaker'] for row in reimported['full_cast']['quotation_fragments']]==[
            row['speaker'] for row in fragments]
        assert [row['text'] for row in reimported['utterances']]==[row['text'] for row in updated['utterances']]
        assert all(row['voice']=='cast:nigel-thornberry'
                   for row in reimported['full_cast']['roles'] if row['id']==link['role'])


@pytest.mark.parametrize('case',['same_subject','new_subject','separate_paragraph','no_first_person'])
def test_started_action_keeps_the_same_paragraph_warning_with_its_actor(case):
    tag = 'beginning to burrow' if case!='new_subject' else 'while Alice began to burrow'
    warning = '“Never mind. And I wish you joy of it!”' if case!='no_first_person' else '“Never mind.”'
    report = f'“So you’ve forgotten?” said the Psammead, {tag}.'
    parts = [report,warning] if case=='separate_paragraph' else [report+' '+warning]
    document = Document('The warning','text','edition',[Block(str(i),part,{}) for i,part in enumerate(parts)])
    before = plan(document,{'full_cast':{}},rule_revision='faithful-139')['full_cast']
    current = plan(document,{'full_cast':{}})['full_cast']
    old_first,old_last = before['quotation_fragments']
    first,last = current['quotation_fragments']
    assert first['parts']==old_first['parts'] and last['parts']==old_last['parts']
    assert old_last['speaker'] is None
    if case=='same_subject':
        assert first['speaker']==last['speaker'] and first['turn']==last['turn']
        assert last['basis']=='explicit_reporting_clause'
    else:
        assert last['speaker'] is None


@pytest.mark.parametrize('case',['printed','another_actor','missing_mark','wrapped','column'])
def test_descriptive_speech_onset_across_a_paragraph(case):
    lead = 'They found out then. For the Psammead, which was very cross and sleepy,'
    verb = 'said--' if case!='missing_mark' else 'said.'
    if case=='another_actor':
        lead = 'They found out then. For the Psammead, which Robert had followed,'
    native = case in ('wrapped','column')
    paragraphs = [lead,verb] if native else [lead+' '+verb]
    paragraphs.append('“Oh, don’t bother me. You’ve had your wish.”')
    locator = lambda i: {'format':'pdf','page':1,'line':i,
                         'rect':[280 if case=='column' and i==1 else 52,720-i*18,510,732-i*18]}
    blocks = [Block(str(i),text,locator(i) if native else {}) for i,text in enumerate(paragraphs)]
    document = Document('The wish','pdf' if native else 'text','edition',blocks)
    current = plan(document,{'full_cast':{}})
    quote, = current['full_cast']['quotation_fragments']
    spoken = [u for u in current['utterances'] if u.get('cast',{}).get('speaker')==quote['speaker']]
    if case in ('printed','wrapped'):
        assert {role['label'] for role in current['full_cast']['roles'] if role['id']==quote['speaker']}=={'the Psammead'}
        assert quote['basis']=='explicit_reporting_clause'
        assert [row['text'] for row in spoken]==[paragraphs[-1]]
    else:
        assert quote['speaker'] is None


@pytest.mark.parametrize('case',['repeated','unmarked','different_words','second_man'])
def test_memory_replay_links_the_same_scoped_speaker(case):
    first = '“Is this where the road ends?” said the man. '+            '“They picked the oldest road through the hills and left us waiting by the old stone bridge until dawn.”'
    restated = '“Is this where the road ends?” whispered the man. '+               '“They picked the oldest road through the hills and kept us waiting by the old stone bridge until dawn.”'
    cue = 'The same memory played out again.'
    if case=='unmarked':
        cue = 'She wondered whether it was a new memory.'
    elif case=='second_man':
        cue += ' Another man stepped into the room.'
    elif case=='different_words':
        restated = '“Is this where the road ends?” whispered the man. '+                   '“The river rose all night and washed out every crossing for miles. It would take weeks to fix.”'
    document = Document('The crossing','text','memory-replay',
                        [Block(str(i),text,{}) for i,text in enumerate([first,'***',cue,restated])])
    baseline = plan(document,{'full_cast':{}},rule_revision='faithful-314')['full_cast']
    current = plan(document,{'full_cast':{}})['full_cast']
    old_speaker = baseline['quotation_fragments'][0]['speaker']
    replayed = [q for q in current['quotation_fragments'] if q['parts'][0]['block']=='3']
    aliases = [row for row in current.get('identity_links',[]) if row['basis']=='repeated_memory']
    assert len(replayed)==2
    if case=='repeated':
        assert len(aliases)==1 and all(q['speaker']==old_speaker for q in replayed)
        assert {part['block'] for q in replayed for part in q['attribution_witness']['parts']}=={'0','2','3'}
    else:
        assert not aliases and all(q['speaker']!=old_speaker for q in replayed)


@pytest.mark.parametrize('case',['retelling','rematch','different_actor','missing_caller'])
def test_retold_start_signal_keeps_the_original_caller(case):
    paragraphs = {
        'call':'Vera checked both lanes. She called out—',
        'ready':'“Runners ready?”',
        'runners':'Kai took his mark. Nora did too.',
        'start':'“Begin!”',
        'scene_break':'***',
        'viewpoint':'It was a long way to the far bank, Kai thought.',
        'anticipation':'The track looked slick.',
        'repeated':'“Begin!”',
        'action':'Kai ran straight for the bridge.',
    }
    if case=='rematch':
        paragraphs['anticipation'] = 'The second race would be harder.'
    elif case=='different_actor':
        paragraphs['action'] = 'Nora ran straight for the bridge.'
    elif case=='missing_caller':
        paragraphs['call'] = 'Vera walked toward the benches.'
    document = Document('The crossing','text','retold-start',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    settings = {'full_cast':{'roles':{name.casefold():{'label':name} for name in ('Vera','Kai','Nora')}}}
    current = plan(document,settings)['full_cast']
    repeated, = [q for q in current['quotation_fragments'] if q['parts'][0]['block']=='repeated']
    if case=='retelling':
        assert repeated['speaker']=='vera' and repeated['basis']=='verified_cast_report'
        assert [p['block'] for p in repeated['attribution_witness']['parts']]==[
            'call','ready','runners','start','viewpoint','repeated','action']
    else:
        assert repeated['speaker']!='vera'


@pytest.mark.parametrize('case',['self_interruption','complete_first_turn','other_observer',
                                  'new_scene','addressed_question','explicit_reply'])
def test_named_reaction_grounds_a_self_interrupted_question(case):
    paragraphs = {
        'lead':'“I thought we could go—” Vera blinked. Then frowned.',
        'question':'“Hold on, what is that?”',
        'reaction':'She stared at the ridge. He turned to look too.',
    }
    if case=='complete_first_turn':
        paragraphs['lead'] = '“I thought we could go.” Vera blinked. Then frowned.'
    elif case=='other_observer':
        paragraphs['reaction'] = 'She stared at Nora on the ridge. He turned to look too.'
    elif case=='new_scene':
        paragraphs = {'lead':paragraphs['lead'],'scene_break':'***',
                      'question':paragraphs['question'],'reaction':paragraphs['reaction']}
    elif case=='addressed_question':
        paragraphs['question'] = '“Wait, what did you see?”'
    elif case=='explicit_reply':
        paragraphs['question'] = '“Hold on, what is that?” Kai asked.'
    document = Document('The ridge','text','named-self-interruption',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    roles = {label.casefold():{'label':label} for label in ('Kai','Vera','Nora')}
    result = plan(document,{'full_cast':{'roles':roles}})
    first,second = result['full_cast']['quotation_fragments']
    if case=='self_interruption':
        assert all(row['speaker']=='vera' and row['basis']=='verified_cast_report' for row in (first,second))
        for row in (first,second):
            assert [part['block'] for part in row['attribution_witness']['parts']]==list(paragraphs)
        prose = [row['cast']['speaker'] for row in result['utterances']
                 if 'Vera blinked' in row['text'] or 'She stared' in row['text']]
        assert prose==['narrator','narrator']
    else:
        assert not any(row.get('basis')=='verified_cast_report' for row in (first,second))
        if case=='explicit_reply':
            assert second['speaker']=='kai'


@pytest.mark.parametrize('case',['addressed_reply','indirect_then_direct','recalled_question','named_continuation',
                                  'deliberation','demonstration','changed_demonstrator'])
def test_named_handoffs_protect_the_narrated_actions(case):
    passages = {
        'addressed_reply': ({
            'target':'“I disagree,” said Vera. “No offense.” She said that to Kai. Kai shrugged. “None taken.”',
        }, 'kai', -1),
        'indirect_then_direct': ({
            'target':'First, Vera gave the bag Dana had sold her to him. She said she could get another. '
                     '“Besides—you need it more.” She winked.',
        }, 'vera', 0),
        'recalled_question': ({
            'target':'After sunset, Kai, captain of the crew, had asked him if he was tired. '
                     '“You don’t look tired,” the man had said, chuckling.',
        }, 'kai', 0),
        'named_continuation': ({
            'target':'“You can take your gifts,” said Vera, quietly. “We decline your offer.”',
        }, 'vera', -1),
        'deliberation': ({
            'question':'Kai frowned at him. “You want me to sign this?”',
            'target':'“Just a simple agreement. A formality.”',
            'glance':'Kai and Vera exchanged a look.',
            'reply':'“Let us talk about it,” he said.',
            'departure':'“Sure. I’ll wait by the door.” Dana walked away, humming.',
        }, 'dana', 0),
        'demonstration': ({
            'setup':'Vera pressed the button. A blue light flashed.',
            'opening':'“It projects a picture,” said Vera. “You can adjust it too.”',
            'question':'“What’s different?” said Kai.',
            'target':'“I can make it sharper,” she said. She pressed the button. '
                     'The picture resolved into a familiar shape. “See?”',
        }, 'vera', 0),
    }
    paragraphs,owner,index = passages['demonstration' if case=='changed_demonstrator' else case]
    if case=='changed_demonstrator':
        paragraphs['setup'] = 'Dana pressed the button. A blue light flashed.'
    document = Document('The meeting','text','named-handoff',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    roles = {name.casefold():{'label':name} for name in ('Kai','Vera','Dana')}
    result = plan(document,{'full_cast':{'roles':roles}})
    quotes = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='target']
    found = quotes[index]
    if case=='changed_demonstrator':
        assert not found.get('attribution_witness')
        return
    assert found['speaker']==owner
    assert found.get('attribution_witness')
    assert any(part['block']=='target' for part in found['attribution_witness']['parts'])
    if case=='deliberation':
        reply, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='reply']
        assert reply['speaker']=='kai'
    assert all(line['cast']['speaker']=='narrator' for line in result['utterances']
               if any(phrase in line['text'] for phrase in ('Kai shrugged','She winked','had said','Dana walked away')))


@pytest.mark.parametrize('speaker',['Dana','Vera'])
def test_a_taunt_requires_the_same_named_actor_at_both_ends(speaker):
    passages = {
        'start':'Dana cackled. “You have come a long way.”',
        'middle':'He licked his lips. “You made my captain very angry.”',
        'thought':'What had they discovered?',
        'end':f'“Well?!” {speaker} swept his arms across the gathered guards. “Enough for you?”',
    }
    document = Document('The patrol','text','witnessed-taunt',
                        [Block(block,source,{}) for block,source in passages.items()])
    result = plan(document,{'full_cast':{'roles':{'dana':{'label':'Dana'},'vera':{'label':'Vera'}}}})
    quote, = [part for part in result['full_cast']['quotation_fragments'] if part['parts'][0]['block']=='middle']
    if speaker=='Dana':
        assert quote['speaker']=='dana' and quote['attribution_witness']['kind']=='exchange'
    else:
        assert not quote.get('attribution_witness')
    narrated, = [row for row in result['utterances'] if 'licked his lips' in row['text']]
    assert narrated['cast']['speaker']=='narrator'


@pytest.mark.parametrize('extra',['',' Jules stepped in and spoke.'])
def test_a_biographical_mention_does_not_take_over_the_objectors_turn(extra):
    rows = {
        'introduction':'“Please.” A tall man snorted. His name was Omar, and he was in Vera’s retinue. '
                       'He had just bet on Kai losing.'+extra+' “There is no chance of that.”',
        'reply':'“Really?” said Nell.',
        'followup':'“I am sure,” said Omar. “I know the odds.”',
    }
    document = Document('The contest','text','named-objector',
                        [Block(block,text,{}) for block,text in rows.items()])
    roles = {name.casefold():{'label':name} for name in ('Kai','Nell','Omar','Vera','Jules')}
    result = plan(document,{'full_cast':{'roles':roles}})
    introduction = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='introduction']
    if extra:
        assert all(not q.get('attribution_witness') for q in introduction)
    else:
        assert len(introduction)==2
        assert all(q['speaker']=='omar' and q.get('attribution_witness') for q in introduction)
    assert all(unit['cast']['speaker']=='narrator' for unit in result['utterances'] if 'Vera' in unit['text'])


@pytest.mark.parametrize('interruption',['',' Dana walked over to the table.'])
def test_reciprocal_address_supports_a_reassurance_without_crossing_a_third_person(interruption):
    rows = {
        'unease':'Vera spent most of the morning worrying over it.',
        'thought':'He figured it was a chance to practice.',
        'wish':'She bit her lip. “I wish we had more time.”',
        'answer':'“It will be fine,” he assured her.',
        'practice':'“I should have practiced more,” she said, shaking her head. “I have never tried this before.”',
        'start':'“This will be a good place to start.”',
        'doubt':'“What if the door jams? Kai, I still don’t know what will happen—”',
        'division':'“Vera,” he said, since he knew how hard she was trying. She blinked up at him, startled. '
                   '“I will guard the gate,” he said. “You will find the key.”',
        'fear':'“I don’t want to let you down.” She bit her lip. “But what if the others arrive early?”',
        'repeat':'“Vera,” he said again. He laid a hand on her shoulder.',
        'pause':'He waited for her to look up.'+interruption,
        'pledge':'“I am the plan,” he told her, looking her straight in the eyes. '
                 '“Whatever happens, you have me. We will make it through.”',
        'silence':'He held her gently.',
        'reaction':'She stared at him wide-eyed.',
        'conclusion':'“You have me,” he concluded. “Everything will work out.”',
    }
    document = Document('The gate','text','mutual-reassurance',
                        [Block(block,text,{}) for block,text in rows.items()])
    roles = {name.casefold():{'label':name} for name in ('Vera','Kai','Dana')}
    result = plan(document,{'full_cast':{'roles':roles}})
    exact = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block'] in ('wish','start')]
    if interruption:
        assert all(not q.get('attribution_witness') for q in exact)
    else:
        assert [(q['parts'][0]['block'],q['speaker']) for q in exact]==[('wish','vera'),('start','kai')]
    assert all(unit['cast']['speaker']=='narrator' for unit in result['utterances']
               if 'bit her lip' in unit['text'])


@pytest.mark.parametrize('text,spoken,report,owner',[
    ('“Move the raft,” Vera reminded him, and he flinched. “Of course!”',
     'Move the raft,','Vera reminded him','vera'),
    ('“The painted sign” reminded him of Vera.','The painted sign','reminded him',None),
    ('Instantly he heard Vera cry out—“Down!”','Down!','heard Vera','vera'),
    ('If he heard Vera cry out—“Down!”—he would return.','Down!','heard Vera',None),
])
def test_a_named_vocal_report_protects_the_surrounding_prose(text,spoken,report,owner):
    document = Document('The river','text','named-vocal-report',[Block('line',text,{})])
    result = plan(document,{'full_cast':{'roles':{'vera':{'label':'Vera'}}}})
    quotation, = [row for row in result['full_cast']['quotation_fragments']
                  if any(spoken in text[part['start']:part['end']] for part in row['parts'])]
    assert quotation['speaker']==owner
    reports = [unit for unit in result['utterances'] if report in unit['text']]
    assert reports and all(unit['cast']['speaker']=='narrator' for unit in reports)


@pytest.mark.parametrize('recipient',['Nell','Owen'])
def test_a_resumed_challenge_can_cross_a_witnessed_gesture_to_the_child(recipient):
    rows = {
        'child':'“You can do it!” chirped Nell.',
        'thanks':f'“Thank you!” said Mara brightly. This earned him another head pat, which {recipient} was very pleased about.',
        'challenge':'“Where was I? Right! The practice.” Then she jabbed a finger right at Ezra’s chest. '
                    '“Ezra, I hereby challenge you to a duel!”',
        'answer':'“Let me finish first,” said Ezra.',
        'continues':'“Fine.” She yawned. “Well, anyway. We can practice tomorrow.”',
    }
    document = Document('The practice yard','text','resume-challenge',
                        [Block(block,text,{}) for block,text in rows.items()])
    roles = {name.casefold():{'label':name} for name in ('Nell','Mara','Ezra','Owen')}
    result = plan(document,{'full_cast':{'roles':roles}})
    targets = [q for q in result['full_cast']['quotation_fragments']
               if q['parts'][0]['block'] in ('challenge','continues')]
    assert len(targets)==4
    if recipient=='Nell':
        assert all(q['speaker']=='mara' and q.get('attribution_witness') for q in targets)
    else:
        assert all(not q.get('attribution_witness') for q in targets)
    assert all(unit['cast']['speaker']=='narrator' for unit in result['utterances']
               if 'another head pat' in unit['text'])


@pytest.mark.parametrize('case',['matched','changed_container','named_interruption'])
def test_two_physical_gifts_bind_the_giver_and_the_second_recipient(case):
    paragraphs = {
        'request':'“I have been learning too,” said Vera.',
        'acknowledgment':'“Do you, now?” Dana blinked. “Well then! Perhaps I can make you an offer too.”',
        'aside':'“What offer?”',
        'intro':'“I was at the demonstration,” said the man. “I figure this might be of use to you.”',
        'produces':'He tapped his pouch, and out came a small gauge.',
        'handoff':'“Here.” He tossed it, and Kai caught it.',
        'inspection':'It was finer than anything in the workshop.',
        'gift':'“It’s a gift!” said Dana. “Go on, take it.” He slapped his pouch. “Speaking of…”',
        'other_gift':'Out came a brass key. “For you, Vera. It’s yours now.” '
                     'He tossed it to her too, and she caught it.',
        'recipient':'“Huh,” she said. “Looks new.” She seemed surprised. “What’s the catch?”',
        'closing':'“Must there be a catch?” said Dana. “It is yours.”',
    }
    if case=='changed_container':
        paragraphs['produces'] = 'He opened his satchel, and out came a small gauge.'
    elif case=='named_interruption':
        paragraphs['inspection'] = 'Jon arrived at the door and asked what they had found.'
    document = Document('The workshop','text','two-gifts',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    settings = {'full_cast':{'roles':{label.casefold():{'label':label} for label in ('Kai','Vera','Dana','Jon')}}}
    result = plan(document,settings)
    fragments = result['full_cast']['quotation_fragments']
    if case=='matched':
        expected = {'intro':'dana','handoff':'dana','other_gift':'dana','recipient':'vera'}
        for block,owner in expected.items():
            quotations = [q for q in fragments if q['parts'][0]['block']==block]
            assert quotations and all(q['speaker']==owner and q.get('attribution_witness') for q in quotations)
        assert all(row['cast']['speaker']=='narrator' for row in result['utterances']
                   if 'he tossed' in row['text'].casefold() or 'she said' in row['text'].casefold())
    else:
        intro = [q for q in fragments if q['parts'][0]['block']=='intro']
        assert intro and all(q['speaker']!='dana' for q in intro)


@pytest.mark.parametrize('case',['same_speaker','different_listener','new_scene'])
def test_named_outcry_anchors_the_immediate_question(case):
    paragraphs = {
        'outcry':'Kai shouted his alarm. “Stop!”',
        'question':'He froze for a moment. He turned to Vera. “Which way did it go?” he breathed.',
        'response':'Vera blinked. “Toward the river.”',
    }
    if case=='different_listener':
        paragraphs['response'] = 'Dana blinked. “Toward the river.”'
    elif case=='new_scene':
        paragraphs = {'outcry':paragraphs['outcry'],'divider':'***',
                      'question':paragraphs['question'],'response':paragraphs['response']}
    document = Document('The river','text','named-outcry',
                        [Block(block,text,{}) for block,text in paragraphs.items()])
    roles = {name.casefold():{'label':name} for name in ('Kai','Vera','Dana')}
    result = plan(document,{'full_cast':{'roles':roles}})
    quotations = {row['parts'][0]['block']:row for row in result['full_cast']['quotation_fragments']}
    assert quotations['outcry']['speaker']=='kai'
    if case=='same_speaker':
        assert quotations['question']['speaker']=='kai'
        assert [part['block'] for part in quotations['question']['attribution_witness']['parts']]==list(paragraphs)
    else:
        assert not quotations['question'].get('attribution_witness')
    assert all(unit['cast']['speaker']=='narrator' for unit in result['utterances']
               if 'shouted his alarm' in unit['text'] or 'he breathed' in unit['text'])


@pytest.mark.parametrize('case',['supported','another_result','different_closer','explicit_voice'])
def test_outcome_exchange_reconciles_the_same_actor_on_both_sides(case):
    result = 'request' if case=='another_result' else 'wish'
    closer = 'Mira' if case=='different_closer' else 'the Psammead'
    story = [
        'Chapter III','They found a Psammead, or Sand-fairy.','“Look,” said Ann.',
        'Chapter IX',
        '“Won’t you let us have our wish just where we happen to be?” asked Cyril.',
        '“You may,” said the Psammead. “Have it your own way.”',
        '“Thank you,” said Cyril.',
        'Chapter X', 'For the Psammead, which was still sleepy, said--',
        f'“You’ve had your {result}.”','“I didn’t know it,” said Cyril.',
        '“Don’t you remember yesterday?” said the Sand-fairy, still more disagreeably. '
        '“You asked me to let you have your wishes wherever you happened to be, and you’ve got it.”',
        '“Oh, have we?” said Robert. “What is it?”',
        f'“So you’ve forgotten?” said {closer}, beginning to burrow. “Never mind. I wish you joy of it!”',
        'Chapter XI','They remembered the Psammead, or Sand-fairy.','“Look again,” said Ann.',
    ]
    document = Document('A wish','text','edition',[Block(str(i),text,{}) for i,text in enumerate(story)])
    discovered = plan(document,{'full_cast':{}},rule_revision='faithful-139')['full_cast']
    kept = next(row['role'] for row in discovered['identity_links'] if row['basis']=='recalled_agreement')
    retired = next(quote['speaker'] for quote in discovered['quotation_fragments']
                   if quote['parts'][0]['block']=='13' and quote['speaker'] is not None)
    config = {'source_sha256':document.source_sha256,
              'roles':{retired:{'label':'the Psammead','voice':'cast:nigel-thornberry'}}} if case=='explicit_voice' else {}
    result = plan(document,{'full_cast':config})['full_cast']
    witnesses = [row for row in result['identity_links'] if row['basis']=='restated_agreement_outcome']
    if case=='supported':
        witness, = witnesses
        assert witness['from_role']==retired and witness['role']==kept
        for part in witness['evidence']:
            assert part['sha256']==digest(story[int(part['block'])][part['start']:part['end']].encode())
    else:
        assert not witnesses


@pytest.mark.parametrize(('case','resolved'), [
    ('described',True), ('named',True), ('different_pause',False), ('different_gesture',False),
    ('written_pause',False), ('shared_surname',False), ('explicit_choice',False),
    ('pdf_wrap',True), ('pdf_columns',False),
])
def test_monologue_keeps_its_actor_across_a_printed_gesture(case,resolved):
    label = 'Finch' if case=='named' else 'the taciturn Finch'
    gesture = 'she waved her hand' if case=='different_gesture' else 'he waved his hand'
    beat = 'Holt stopped to sip his tea.' if case=='different_pause' else 'Finch stopped to sip his tea.'
    if case=='written_pause':
        beat = '“'+beat+'”'
    story = (f'“Listen,” interrupted {label}; “once I had a visitor”\ufeff—{gesture}\ufeff'
             '—“and I asked him why he had come. He said, ‘I have lost my way.’”')
    lines = [story,beat,'“That was the beginning,” he said simply.',
             '* * *','“I already told you,” said Finch.']
    if case=='shared_surname':
        lines.append('“Let me explain,” said Clara Finch.')
    locators = [{} for line in lines]
    opening_blocks = {'0'}
    if case.startswith('pdf_'):
        stop = story.index(' visitor')
        lines[:1] = [story[:stop],story[stop+1:]]
        first_x = 52 if case=='pdf_wrap' else 266
        locators[:1] = [{'format':'pdf','page':1,'line':0,'rect':[52,612,200,624]},
                        {'format':'pdf','page':1,'line':1,'rect':[first_x,596,512,608]}]
        opening_blocks.add('1')
    doc = Document('The visitor','text','edition',
                   [Block(str(i),text,locators[i]) for i,text in enumerate(lines)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-134')
    old = before['full_cast']
    original = [quote['speaker'] for quote in old['quotation_fragments']
                if quote['parts'][0]['block'] in opening_blocks]
    options = {'roles':{original[0]:{'label':label,'voice':'narrator'}}} if case=='explicit_choice' else {}
    after = plan(doc,{'full_cast':options})
    cast = after['full_cast']
    assert [quote['parts'] for quote in old['quotation_fragments']]==[
        quote['parts'] for quote in cast['quotation_fragments']]
    assert ''.join(''.join(unit['text'].split()) for unit in before['utterances'])==''.join(
        ''.join(unit['text'].split()) for unit in after['utterances'])
    opening,middle,end = [quote for quote in cast['quotation_fragments']
                          if quote['parts'][0]['block'] in opening_blocks]
    matches = [link for link in cast.get('identity_links',[]) if link.get('basis')=='narrated_monologue_epithet']
    if not resolved:
        assert not matches
        assert [quote['speaker'] for quote in (opening,middle,end)]==original
        return
    role, = [row['id'] for row in cast['roles'] if row['label']=='Finch']
    assert opening['speaker']==middle['speaker']==end['speaker']==role
    assert len(matches)==int(case!='named')
    for quote in (middle,end):
        for part in quote['attribution_witness']['parts']:
            assert part['visible_sha256']==digest(lines[int(part['block'])][part['start']:part['end']].encode())
    for unit in after['utterances']:
        if gesture in unit['text'] or f'interrupted {label}' in unit['text']:
            assert unit['cast']['speaker']=='narrator'
        if 'I have lost my way.' in unit['text']:
            assert unit['cast']['speaker']==role
    from audiobook.cast_evidence import scan
    from audiobook.full_cast import Analysis

    index,_ = scan(Analysis(doc,{}), verify_ownership=True)
    story_windows = [(window,priority) for window,priority in index[role].values()
                     if 'I have lost my way.' in window['source']['text']]
    (window,priority), = story_windows
    assert priority==3
    assert any(mark['speaker']==role and mark['basis']=='narrated_monologue_continuation'
               and 'I have lost my way.' in window['source']['text'][mark['start']:mark['end']]
               for mark in window['speech'])
    assert not any(gesture in window['source']['text'][mark['start']:mark['end']]
                   for mark in window['speech'] if mark['speaker']==role)


@pytest.mark.parametrize(('extra','ending','link_expected'), [
    ('','I watched her until the white feather in her turban was out of sight.',True),
    ('','I kept my eyes on the white feather in another woman’s turban.',False),
    ('','I watched her until the feather in her blue turban was out of sight.',False),
    ('','“I liked the white feather in her turban,” said Captain Holt.',False),
    ('The clock rang. Another woman entered.',
     'I watched her until the white feather in her turban was out of sight.',False),
])
def test_visiting_role_needs_a_repeated_portrait_in_the_same_scene(extra,ending,link_expected):
    lines = [
        'Captain Holt was a tall man. Mrs. Bell entered the room. She wore a turban with a white feather.',
        '“I have come to you, Captain Holt,” she said.',
        '“I am listening,” said Captain Holt. “Is there something you wanted to ask?”',
        '“Yes. That is why I have come to you.”',
        *([extra] if extra else []),
        '“Goodbye,” said our visitor, and, with a glance around, she took her bag and hurried away. '+ending,
        '* * *',
        '“Do you have the time?” said our visitor.',
        '“Bring my bag,” said Mrs. Bell.',
    ]
    doc = Document('The visit','text','edition',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-67')
    after = plan(doc,{'full_cast':True})
    old,read = (item['full_cast'] for item in (before,after))
    links = [row for row in read.get('identity_links',()) if row['kind']=='scoped_descriptor']
    assert len(links)==int(link_expected)
    assert [row['parts'] for row in old['quotation_fragments']]==[
        row['parts'] for row in read['quotation_fragments']]
    assert ' '.join(unit['text'] for unit in before['utterances'])==' '.join(unit['text'] for unit in after['utterances'])
    if not link_expected:
        return
    link, = links
    role = link['role']
    assert link['forms']==['our visitor','Mrs. Bell']
    first,_,_,reply,departure,later,named = read['quotation_fragments']
    assert first['speaker']==reply['speaker']==departure['speaker']==named['speaker']==role
    assert later['speaker']!=role and departure['surface_label']=='our visitor'
    for part in reply['attribution_witness']['parts']:
        assert digest(lines[int(part['block'])][part['start']:part['end']].encode())==part['visible_sha256']
    earlier_id = old['quotation_fragments'][4]['speaker']
    pinned = plan(doc,{'full_cast':{'roles':{earlier_id:{'label':'our visitor','voice':'narrator'}}}})
    assert not any(row['kind']=='scoped_descriptor' for row in pinned['full_cast'].get('identity_links',()))


def test_named_narration_feeds_both_palette_and_small_context_dossiers():
    from audiobook.cast_actor import fixed_properties, project
    from audiobook.cast_claims import accepted
    from audiobook.cast_evidence import packets
    from audiobook.cast_persona import biographies
    from audiobook.full_cast import Analysis

    lines = [
        'Captain Vale was an enormous, matronly woman, whose dress appeared to be stitched by hand.',
        'Captain Vale usually spoke in a low-pitched, husky voice.',
        '“Carry on,” said Captain Vale.',
        '“Wait,” said Vale.',
        '“Back to the pier,” said Captain Vale.',
        '“Look at the charts,” said Vale.',
        '“There we are,” said Captain Vale.',
    ]
    doc = Document('Sea trial','text','edition',[Block(str(i),value,{}) for i,value in enumerate(lines)])
    analysis = Analysis(doc,{})
    role = next(row['id'] for row in analysis.roles.values() if row['label']=='Captain Vale')
    evidence = analysis.named_descriptions[role]
    assert [(row['dimension'],row['value']) for row in evidence]==[('presentation','feminine'),('register','low')]
    assert [row['source']['text'] for row in evidence]==[
        'Captain Vale was an enormous, matronly woman','Captain Vale usually spoke in a low-pitched, husky voice']
    cast = plan(doc,{'full_cast':{}},rule_revision='faithful-62')['full_cast']
    fit = cast['voice_allocation']['source_voice_fit'][role]
    assert fit['profile']['presentation']=='feminine'
    assert fit['preferred']['register']=={'value':'low','scope':'named_narration'}
    assert 'source_voice_fit' not in plan(doc,{'full_cast':{}},rule_revision='faithful-43')['full_cast']['voice_allocation']
    old = list(packets(analysis,2048,role_evidence_revision=2))
    new = list(packets(analysis,2048,role_evidence_revision=3))
    assert not any('named_description' in row for packet in old for row in packet['evidence'])
    ledger = {'packets':{},'personas':{}}
    results = accepted(new,ledger)
    claims = results[role]['claims']
    expected = {'The narrator describes Captain Vale as an enormous, matronly woman.',
                'The narrator describes Captain Vale as having a low-pitched, husky voice.'}
    assert {row['statement'] for row in claims.values()}==expected
    assert all(row['basis']=='narrator_assertion' and row['witnesses'][0]['start']==0 for row in claims.values())
    bio = dict(biographies(results,ledger))[role]
    facts,_ = project(analysis.roles[role],bio)
    pitch = fixed_properties(facts)['pitch']
    assert pitch['value']=='low' and len(pitch['sources'])==1


@pytest.mark.parametrize('explicit', [False,True])
def test_dossier_keeps_the_possessor_without_promoting_the_action(explicit):
    from audiobook.cast_actor import fixed_properties, project
    from audiobook.cast_claims import REVISION, accepted
    from audiobook.cast_evidence import packets
    from audiobook.cast_persona import biographies
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import CAST_SOURCE_VOICE_FIT, RULES

    source = ['Mira opened her eyes.','“Is it morning?” asked Mira.']
    if explicit:
        source.append('Mira was a tall woman.')
    doc = Document('The window','text','edition',[Block(str(i),text,{}) for i,text in enumerate(source)])
    ledger = {'revision':REVISION,'packets':{},'personas':{}}
    old_analysis,current = [Analysis(doc,{},identity_revision=for_rules(rules),
        source_voice_fit=CAST_SOURCE_VOICE_FIT[rules]) for rules in ('faithful-118',RULES)]
    old,new = [accepted(list(packets(graph,2048,role_evidence_revision=9)),ledger)
               for graph in (old_analysis,current)]
    role, = [r for r in current.roles if current.roles[r]['label']=='Mira']
    assert [r['statement'] for r in old[role]['claims'].values()]==[
        'The narrator describes Mira as opened her eyes.']
    assert [r['statement'] for r in new[role]['claims'].values()]==(
        ['The narrator describes Mira as a tall woman.'] if explicit else [])
    assert current.source_presentations[role][0]['source']['text']=='Mira opened her eyes'
    biography = dict(biographies(new,ledger)).get(role,{'claims':[],'sections':[]})
    projection,_ = project(current.roles[role],biography,narration=current.source_presentations[role])
    assert fixed_properties(projection)['placement']['value']=='feminine'
    for rules in ('faithful-118',RULES):
        line = next(row for row in plan(doc,{'full_cast':{}},rule_revision=rules)['utterances']
                    if row['text']=='Mira opened her eyes.')
        assert line['cast']['kind']=='narration'


def test_descriptions_exclude_quotes_hidden_text_temporary_voices_and_ambiguous_subjects():
    from audiobook.full_cast import Analysis

    cases = [
        '“Rhea was a large woman,” said Ben.',
        'Rhea was a woman in the play.',
        'Rhea had a deep voice that morning.',
        'Rhea had a deep voice for a moment.',
        'Rhea appeared to be a young girl.',
        'Rhea was an enormous woman, or so we thought.',
        'Rhea was a tall woman.',
    ]
    blocks = [Block(str(i),text,{} if i<len(cases)-1 else {'inline_semantics':[
        {'kind':'hidden','source_start':0,'source_end':len(text),'source':text}]}) for i,text in enumerate(cases)]
    blocks.append(Block('report','“Stay,” said Rhea.',{}))
    doc = Document('Sea trial','text','edition',blocks)
    assert not Analysis(doc,{}).named_descriptions
    doc.blocks.append(Block('true','Rhea was a tall woman.',{}))
    assert Analysis(doc,{}).named_descriptions
    config = {'roles':{'one':{'label':'Rhea'},'two':{'label':'Rhea'}}}
    assert not Analysis(doc,config).named_descriptions


def test_named_portrayals_keep_narrator_anatomy_out_of_other_roles():
    from audiobook.cast_claims import accepted, witness_supports_actor
    from audiobook.cast_evidence import scan
    from audiobook.core import key
    from audiobook.full_cast import Analysis

    blocks = [
        Block('body','My hands were skin and bone. A deep scar ran across my torso.',{}),
        Block('named','Captain Scar watched the sea.',{}),
        Block('line1','“Up the gangplank,” said Captain Scar.',{}),
        Block('line2','“Carry on,” said Scar.',{}),
    ]
    a = Analysis(Document('Sea trial','text','edition',blocks),{})
    role = next(r['id'] for r in a.roles.values() if r['label']=='Captain Scar')
    old,_ = scan(a)
    new,_ = scan(a,exact_named_subjects=True)
    before = next(row for row,_ in old[role].values() if row['source']['block']=='body')
    newer = next(row for row,_ in new[role].values() if row['source']['block']=='body')
    assert before['mentions'] and not newer['mentions']  # It remains nearby context.
    witness = {**newer,'viewpoint':{'speaker':'jim'}}
    part = {'evidence':witness['id'],'start':0,'end':len(witness['source']['text'])}
    claim = {'role':role,'basis':'narrator_assertion','facet':'embodiment','stance':'asserted',
             'scope':'identity','statement':'Captain Scar has a scar across her torso.',
             'support':[witness['id']],'related_role':None}
    identifier = key(claim)[:24]
    full = {**claim,'id':identifier}
    ledger = {'revision':3,'packets':{'packet':{'windows':{'one':{
        'evidence':[witness['id']], 'claims':[full], 'verdicts':{identifier:'supported'},
        'witnesses':{identifier:[part]}}}}}}
    packet = {'id':'packet','role':role,'evidence':[witness],'named_subject_witnesses':True}
    dossier = accepted([packet],ledger)[role]
    assert not dossier['claims'] and dossier['unresolved'][0]['reason']=='ambiguous'
    assert witness_supports_actor({**claim,'role':'jim'},[part],{witness['id']:witness})


def test_code_cast_keeps_stable_body_and_voice_properties_without_rewriting_text():
    from audiobook import cast_reference

    blocks = [
        Block('claimed','“Bram is a siren,” said Rhea.',{}),
        Block('staged','Bram was a siren in the play.',{}),
        Block('body','Bram was an orc.',{}),
        Block('voice','Bram usually spoke in a high-pitched voice.',{}),
        Block('line','“Stay by the door,” Bram said in his usual measured voice.',{}),
    ]
    source = Document('Sea trial','text','edition',blocks)
    old = plan(source,{'full_cast':True},rule_revision='faithful-54')
    new = plan(source,{'full_cast':True})
    role = next(row['id'] for row in new['full_cast']['roles'] if row['label']=='Bram')
    assert 'actor_proposal' not in old['full_cast']['dossiers'][role]
    assert [(u['text'],u['cast']['speaker']) for u in new['utterances']] == [
        (u['text'],u['cast']['speaker']) for u in old['utterances']]
    actor = new['full_cast']['dossiers'][role]['actor_proposal']
    assert actor['method']=='source_descriptions'
    assert actor['profile']=={'resonance':'chest-centered','texture':'dense rough edge',
                              'pitch':'high','pace':'measured'}
    assert actor['embodiment']['name']=='orc'
    assert {w['block'] for w in actor['source_evidence'].values()}=={'body','voice','line'}
    pending = cast_reference.pending({'plan':new,'document':{'metadata':{}}})
    assert pending.pop(role)==actor
    other, = pending
    assert new['full_cast']['dossiers'][other]['actor_proposal']['method']=='editorial_baseline'
    pinned = plan(source,{'full_cast':{'roles':{role:{'voice':'narrator'}}}})
    assert set(cast_reference.pending({'plan':pinned,'document':{'metadata':{}}}))=={other}


def test_code_cast_uses_edition_per_property_and_keeps_conflicting_body_visible():
    blocks = [
        Block('body','Bram was an orc.',{}),
        Block('other','Bram was a dragon.',{}),
        Block('voice','Bram usually spoke in a high-pitched, breathy voice.',{}),
        Block('line','“Stay by the door,” Bram said.',{}),
    ]
    source = Document('Sea trial','text','edition',blocks)
    known = plan(source,{'full_cast':True})
    role = next(row['id'] for row in known['full_cast']['roles'] if row['label']=='Bram')
    cast = plan(source,{'full_cast':{'roles':{role:{'brief':'A low-pitched voice.'}}}})
    actor = cast['full_cast']['dossiers'][role]['actor_proposal']
    assert 'embodiment' not in actor
    assert set(actor['conflicting_voice_properties']['body'])=={'orc','dragon'}
    assert actor['explicit_voice_properties']['pitch']=={'value':'low','sources':['edition']}
    assert actor['profile']=={'pitch':'low','texture':'airy resonance'}


def test_code_cast_does_not_use_hidden_recurring_voice_description():
    text = '“Stay by the door,” Mira said in her usual high-pitched voice.'
    start = text.index(' in her')
    span = {'kind':'hidden','source_start':start,'source_end':len(text),'source':text[start:]}
    block = Block('line',text,{'inline_semantics':[span]})
    source = Document('Sea trial','epub','edition',[block])
    cast = plan(source,{'full_cast':True})['full_cast']
    role = next(row['id'] for row in cast['roles'] if row['label']=='Mira')
    proposal = cast['dossiers'][role]['actor_proposal']
    assert proposal['method']=='editorial_baseline'
    assert 'pitch' not in proposal['profile']


def test_siren_uses_reviewed_direction_and_retains_an_independent_voice_trait():
    source = Document('Sea trial','text','edition',[
        Block('form','Lena was a siren.',{}),
        Block('dialogue','“Follow the tide,” Lena said.',{}),
    ])
    cast = plan(source,{'full_cast':True})['full_cast']
    role = next(row['id'] for row in cast['roles'] if row['label']=='Lena')
    original = cast['dossiers'][role]['actor_proposal']
    assert original['reference_guidance']==3
    assert original['reference_direction']==(
        'An enchanting siren speaking softly at close range. A clear, warm vowel tone flows from word '
        'to word with liquid legato, a gently curling rise and fall, and light airy releases. Let the '
        'vowels linger like a quiet musical invitation. Speak the complete English words.'
    )
    edit = {'full_cast':{'roles':{role:{'brief':'A low-pitched and airy voice. Use a breathy voice.'}}}}
    actor = plan(source,edit)['full_cast']['dossiers'][role]['actor_proposal']
    assert 'Use low pitch.' in actor['reference_direction']
    assert 'Let a light breath colour the resonance' in actor['reference_direction']
    assert 'liquid legato' in actor['reference_direction']
    assert 'A clear, warm vowel tone' not in actor['reference_direction']


def test_stable_narrator_claim_must_cite_narration_in_its_exact_witness():
    from audiobook.cast_claims import witness_supports_actor

    text = 'Captain Scar was a woman. “Captain Scar is a ghost,” said the one on the left.'
    quote_start,quote_end = text.index('“'),text.index('”')+1
    tag = text.index('said')
    row = {'source':{'text':text},'mentions':[],
           'speech':[{'start':quote_start,'end':quote_end,'basis':'explicit_reporting_clause','speaker':'ben'}],
           'reporting':[{'start':tag,'end':tag+len('said the one')}]}
    evidence = {'line':row}
    claim = {'role':'captain','basis':'narrator_assertion','facet':'social_formation','scope':'identity'}
    quoted = {'evidence':'line','start':quote_start,'end':len(text)}
    assert not witness_supports_actor(claim,[quoted],evidence)
    assert witness_supports_actor({**claim,'basis':'third_party_report'},[quoted],evidence)
    assert not witness_supports_actor({**claim,'basis':'self_report'},[quoted],evidence)
    plain = {'evidence':'line','start':0,'end':quote_start}
    assert witness_supports_actor(claim,[plain],evidence)


def test_character_claim_scope_checks_antecedents_and_spoken_intentions():
    from audiobook.cast_claims import complete, proof_scope, review
    from audiobook.core import key

    labels = {'mira':'Mira','mr':'Mr. Vale','mrs':'Mrs. Vale','bell':'Mrs. Bell'}

    def evidence(text, *, speaker=None, reporting=None):
        mentions = [{'role':role,'start':text.index(name),'end':text.index(name)+len(name)}
                    for role,name in labels.items() if name in text]
        spoken = [{'start':text.index('“'),'end':text.index('”')+1,'speaker':speaker,
                   'basis':'explicit_reporting_clause' if speaker else 'unverified_dialogue'}] if '“' in text else []
        row = {'id':'e','source':{'text':text},'mentions':mentions,
               'speech':spoken,'chapter':'Opening','scene':1}
        if reporting:
            start = text.index(reporting)
            row['reporting' if speaker else 'unresolved_reports'] = [{'start':start,'end':start+len(reporting)}]
        return row

    def claim(role, statement):
        return {'id':'c','role':role,'facet':'relationships','basis':'narrator_assertion','stance':'asserted',
                'statement':statement,'scope':'event','support':['e'],'related_role':None}

    def scope(row, outcome, target, start=0):
        witness = [{'evidence':'e','start':start,'end':len(row['source']['text'])}]
        result,proof = proof_scope(target,witness,{'e':row},labels)
        assert result is outcome
        return proof

    prose = 'Mrs. Vale looked up as Mira set the bowl down. “All right,” said Vale. She moved it.'
    ambiguous = evidence(prose,reporting='said Vale.')
    query = claim('mrs','Mrs. Vale moved the bowl.')
    scope(ambiguous,False,query,prose.index('She moved'))

    class Review:
        def decide(self,messages,schema,budget):
            data = json.loads(messages[1]['content'])
            assert list(data['evidence']['e1']['lines'].values())==['Mrs. Vale looked up as Mira set the bowl down.']
            return {'c1':{'verdict':'unsupported','scope':'event','witnesses':[]}},{}

    packet = {'role':'mrs','labels':labels,'source_role_witnesses':True,'claim_scope':True}
    verdicts,*_ = review(Review,packet,[ambiguous],[query])
    assert verdicts=={'c':'unsupported'}

    prose = 'Mira stayed at the lighthouse. She replaced the wick.'
    grounded = evidence(prose)
    proof = scope(grounded,True,claim('mira','Mira replaced the wick.'),prose.index('She replaced'))
    assert len(proof)==2
    assert prose[proof[-1]['start']:proof[-1]['end']].strip()=='Mira stayed at the lighthouse.'

    prose = '“Wait,” Mrs. Vale said to Mrs. Bell. She went to the door.'
    scope(evidence(prose,speaker='mrs'),False,claim('mrs','Mrs. Vale went to the door.'),prose.index('She went'))

    future = evidence('Mrs. Vale answered, “I will stay to look after the cat.”',speaker='mrs',
                      reporting='Mrs. Vale answered, ')
    scope(future,False,claim('mrs','Mrs. Vale stayed to look after the cat.'))
    scope(future,True,claim('mrs','Mrs. Vale said she would stay to look after the cat.'))
    scope(future,False,claim('mr','Mrs. Vale said she would stay to look after the cat.'))
    scope(evidence('Mira asked Mr. Vale, “Will you stay?”',speaker='mira',reporting='Mira asked Mr. Vale, '),
          True,claim('mr','Mira asked Mr. Vale to stay.'))

    class EarlierVerdict:
        def decide(self,messages,schema,budget):
            data = json.loads(messages[1]['content'])
            assert data['claims']['c1']['statement']=='Mrs. Vale stayed to look after the cat.'
            return {'c1':{'verdict':'supported','scope':'event','witnesses':['l1']}},{}

    window = key(['e'])[:24]
    prior = {'evidence':['e'],'claims':[claim('mrs','Mrs. Vale stayed to look after the cat.')],
             'extraction':{'measured':True},'verdicts':{'c':'supported'}}
    ledger = {'packets':{'prior':{'role':'mrs','completed':True,'windows':{window:prior}}}}
    packet = {**packet,'id':'scoped','extraction_packet':'prior','evidence':[future]}
    complete(EarlierVerdict,packet,ledger,lambda stage=None:None)
    scoped = ledger['packets']['scoped']['windows'][window]
    assert scoped['extraction']==prior['extraction'] and scoped['claims']==prior['claims']
    assert scoped['verdicts']=={'c':'ambiguous'} and prior['verdicts']=={'c':'supported'}


def test_compared_character_keeps_her_own_biography():
    from audiobook.cast_claims import witness_spans, witness_supports_actor

    text = ('Captain Vale reminded me very much of an old teacher, who had captained the cricket team. '
            'She had never won the title. Captain Vale had trained at sea.')
    named = [{'role':'captain','start':0,'end':len('Captain Vale')},
             {'role':'captain','start':text.rindex('Captain Vale'),'end':text.rindex('Captain Vale')+len('Captain Vale')}]
    row = {'source':{'text':text},'speech':[],'mentions':named}
    evidence = {'narration':row}
    relation,continuation,stated = [{'evidence':'narration','start':start,'end':end}
                                     for start,end in witness_spans(row)]
    claim = {'role':'captain','basis':'narrator_assertion','facet':'social_formation','scope':'identity'}
    assert not witness_supports_actor({**claim,'statement':'She captained the cricket team.'},[relation],evidence)
    assert not witness_supports_actor({**claim,'statement':'She had never won the title.'},[continuation],evidence)
    assert witness_supports_actor({**claim,'statement':'She reminded the narrator of his old teacher.'},[relation],evidence)
    assert witness_supports_actor({**claim,'statement':'She had trained at sea.'},[stated],evidence)


def test_dossier_review_and_replay_keep_performed_words_out_of_facts():
    from audiobook.cast_claims import REVISION, accepted, review, witness_spans
    from audiobook.core import key

    tag = 'Mara read it aloud: '
    borrowed = '“My name is Ilya.”'
    narration = 'Mara grew up in Bristol.'
    text = f'{tag}{borrowed} {narration}'
    quoted = {'start':len(tag),'end':len(tag)+len(borrowed),'speaker':'mara','basis':'performed_text'}
    row = {'id':'r1','source':{'text':text},'mentions':[], 'speech':[quoted],
           'reporting':[{'start':0,'end':len(tag)}],'chapter':'Opening','scene':1}
    packet = {'id':'p1','role':'mara','labels':{'mara':'Mara'},'evidence':[row],
              'named_subject_witnesses':True,'source_role_witnesses':True}
    assert [text[start:end] for start,end in witness_spans(row,source_roles=True)] == [
        tag.strip(),borrowed,narration]
    assert next(witness_spans(row)) == (0,len(tag)+len(borrowed))

    def claim(statement, basis):
        result = {'role':'mara','statement':statement,'basis':basis,'facet':'social_formation',
                  'scope':'identity','stance':'asserted','support':['r1'],'related_role':None}
        return {**result,'id':key(result)[:24]}

    false_name = claim('Mara’s name is Ilya.','inference')
    real_place = claim(narration,'narrator_assertion')
    claims = [false_name,real_place]

    class Reviewer:
        def decide(self,messages,schema,max_tokens):
            state = json.loads(messages[1]['content'])['evidence']['e1']
            assert list(state['lines'].values()) == [tag.strip(),narration]
            assert not state['speech'] and borrowed not in messages[1]['content']
            return ({'c1':{'scope':'identity','verdict':'supported','witnesses':['l1']},
                     'c2':{'scope':'identity','verdict':'supported','witnesses':['l2']}},None)

    verdicts, scopes, witnesses, _ = review(Reviewer,packet,[row],claims)
    assert verdicts == {false_name['id']:'ambiguous',real_place['id']:'supported'}
    ledger = {'revision':REVISION,'packets':{'p1':{'windows':{'first':{
        'evidence':['r1'],'claims':claims,'validity':scopes,
        'verdicts':{**verdicts,false_name['id']:'supported'},
        'witnesses':{**witnesses,false_name['id']:[
            {'evidence':'r1','start':0,'end':len(tag)+len(borrowed)}]},
    }}}}}
    dossier = accepted([packet],ledger)['mara']
    assert list(dossier['claims']) == [real_place['id']]
    assert dossier['unresolved'][0]['reason'] == 'ambiguous'


def test_reported_register_uses_the_speaker_and_documented_scope():
    text = [
        '“Call the guard!” exclaimed the girl, her voice loud and high-pitched enough to wake them.',
        '“Stay,” said the President in a deep voice.',
        '“Come back,” Ada said in her usual low-pitched voice.',
        '“Wait,” Ada said in a high-pitched voice.',
        '“I will,” Ben said, but Ada answered in a deep voice.',
        '“Never,” Ben said, his voice was neither deep nor high-pitched.',
        '“Perhaps in a deep voice,” Ben said.',
        '“Not I,” Ben said in a deep voice.',
    ]
    hidden = text[-1].index(' in a deep voice')
    blocks = [Block(str(i),value,{} if i!=7 else {'inline_semantics':[
        {'kind':'hidden','source_start':hidden,'source_end':len(value),'source':value[hidden:]}]})
              for i,value in enumerate(text)]
    doc = Document('The gate','text','snapshot',blocks)
    result = plan(doc,{'full_cast':{}},rule_revision='faithful-62')
    cast = result['full_cast']
    ids = {role['label']:role['id'] for role in cast['roles']}
    fits = cast['voice_allocation']['source_voice_fit']
    girl,president,ada,ben = (ids[name] for name in ('the girl','the President','Ada','Ben'))
    assert fits[girl]['profile']=={'register':'high','presentation':'feminine'}
    assert fits[president]['preferred']['register']=={'value':'low','scope':'reporting_clause'}
    assert fits[ada]['preferred']['register']=={'value':'low','scope':'recurring_voice_description'}
    assert fits[president]['profile']['register']==fits[ada]['profile']['register']=='low'
    assert 'voice_fit_evidence' not in cast['dossiers'][ben]
    for role in (girl,president,ada):
        for row in cast['dossiers'][role]['voice_fit_evidence']:
            anchor = row['source']
            assert text[int(anchor['block'])][anchor['start']:anchor['end']]==anchor['text']
    legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-41')
    assert 'source_voice_fit' not in legacy['full_cast']['voice_allocation']
    assert result['utterances']==legacy['utterances']


def test_source_voice_fit_improves_cast_without_costing_dialogue_separation():
    from audiobook.cast_allocator import assign

    def dossier(neighbors, pitch=None):
        return {'nearby_roles':[{'role':role,'nearby_dialogue_count':count} for role,count in neighbors.items()],
                'voice_fit_evidence':[{'dimension':'register','value':pitch,'scope':'reporting_clause'}]
                if pitch else []}

    cards = {'a':{'register':'low'},'b':{'register':'high'},'c':{'register':'middle'}}
    stats = {'first':dossier({'second':10},'high'), 'second':dossier({'first':10})}
    roles = {role:{} for role in stats}
    fit = assign(roles,stats,['a','b'],'narrator',profiles=cards)
    assert roles=={'first':{'voice':'b'},'second':{'voice':'a'}}
    assert not fit['shared_neighbor_voices']
    roles = {'first':{},'second':{'voice':'b'},'third':{'voice':'a'}}
    stats = {**stats,'third':dossier({})}
    fit = assign(roles,stats,['a','b'],'narrator',profiles=cards)
    assert roles['first']['voice']=='a' and roles['second']['voice']=='b'
    assert not fit['shared_neighbor_voices']
    assert fit['pinned']==['second','third']
    fit = assign({'first':{},'second':{}},stats,['c'],'narrator',profiles=cards)
    assert fit['source_voice_fit']['first']['palette_voice']=='c'


@pytest.mark.parametrize('constraint',['none','intervening_dialogue','pin','source_pitch'])
def test_exact_fit_can_reuse_a_preset_without_disturbing_other_roles(constraint):
    from audiobook.cast_allocator import assign

    cards = {'fit':{'presentation':'feminine','register':'high'},
             'plain':{'register':'low'}}
    roles = {'first':{'label':'The matron'},'second':{'label':'Mara'}}
    dossiers = {'first':{'spoken_words':40,'voice_fit_evidence':[
                    {'dimension':'presentation','value':'feminine','scope':'named_narration'}]},
                'second':{'spoken_words':20}}
    if constraint=='intervening_dialogue':
        dossiers['second']['voice_proximity'] = ['first']
    if constraint=='pin':
        roles['first']['voice'] = 'fit'
    if constraint=='source_pitch':
        dossiers['second']['voice_fit_evidence'] = [
            {'dimension':'register','value':'low','scope':'named_narration'}]
    pre = {role:row.copy() for role,row in roles.items()}
    old = assign(pre,dossiers,list(cards),'narrator',profiles=cards,use_name_usage=True)
    assert pre['second']['voice']=='plain' and 'fit_reuse' not in old
    new = assign(roles,dossiers,list(cards),'narrator',profiles=cards,use_name_usage=True,reuse_fitting=True)
    assert roles['first']['voice']=='fit'
    assert roles['second']['voice']==('fit' if constraint=='none' else 'plain')
    assert not new['shared_neighbor_voices']
    assert ('fit_reuse' in new)==(constraint=='none')


def test_palette_proximity_preserves_intervening_speakers_and_skips_title_names(tmp_path):
    source = tmp_path/'round table.txt'
    source.write_text('“There,” Ada said.\n\n“Good,” said Ben.\n\n“Stay,” said Lady Mellanby.')
    doc = inspect_source(source)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-60')['full_cast']
    new = plan(doc,{'full_cast':{}},rule_revision='faithful-62')['full_cast']
    ids = {row['label']:row['id'] for row in new['roles']}
    lady = ids['Lady Mellanby']
    assert lady in old['voice_allocation']['name_voice_fit']
    assert lady not in new['voice_allocation']['name_voice_fit']
    ada = ids['Ada']
    assert new['dossiers'][ada]['nearby_roles']==old['dossiers'][ada]['nearby_roles']
    assert [row['role'] for row in new['dossiers'][ada]['nearby_roles']]==[ids['Ben']]
    assert new['dossiers'][ada]['voice_proximity']==[lady]


def test_plain_text_italics_keep_words_and_attribution_together(tmp_path):
    source = tmp_path/'roulette.txt'
    quoted = '“How _did_ you do it, Madame?” Martha exclaimed ecstatically.'
    source.write_text(quoted+'\n\n“Look _here,_ on the left,” warned Ruth.')
    doc = inspect_source(source)
    legacy = plan(doc,{'full_cast':{}},rule_revision='faithful-61')
    cast = plan(doc,{'full_cast':{}})
    solo = plan(doc)
    assert legacy['utterances'][0]['text']=='“How _did_ you do it, Madame?”'
    assert [(u['text'],u['cast']['label']) for u in cast['utterances']]==[
        ('“How did you do it, Madame?”','Martha'),('Martha exclaimed ecstatically.','Narrator'),
        ('“Look here, on the left,”','Ruth'),('warned Ruth.','Narrator')]
    assert ' '.join(u['text'] for u in cast['utterances'])==' '.join(u['text'] for u in solo['utterances'])
    assert [doc.blocks[0].source,cast['decisions'][0]['source']]==[quoted,quoted]
    assert cast['full_cast']['quotation_fragments'][0]['parts']==legacy['full_cast']['quotation_fragments'][0]['parts']


@pytest.mark.parametrize('extension',['txt','md'])
def test_postposed_report_recovers_the_rest_of_the_same_speakers_turn(tmp_path,extension):
    from audiobook.cast_evidence import scan
    from audiobook.full_cast import Analysis

    source = tmp_path/f'the prize.{extension}'
    source.write_text('“How did you do it, Madame?” Martha exclaimed ecstatically. “Eight thousand roubles!”')
    doc = inspect_source(source)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-63')['full_cast']
    assert old['quotation_fragments'][1]['speaker'] is None
    result = plan(doc,{'full_cast':{}})
    first,second = result['full_cast']['quotation_fragments']
    assert first['speaker']==second['speaker'] and first['speaker'] is not None
    assert first['turn']==second['turn'] and first['id']!=second['id']
    assert first['parts']==old['quotation_fragments'][0]['parts']
    assert second['parts']==old['quotation_fragments'][1]['parts']
    assert [unit['cast']['label'] for unit in result['utterances']]==['Martha','Narrator','Martha']
    analysis=Analysis(doc,{},identity_revision=14)
    index,_=scan(analysis,verify_ownership=True,verify_reporting=True)
    assert any(mark['speaker']==second['speaker']
               and row['source']['text'][mark['start']:mark['end']]=='“Eight thousand roubles!”'
               for row,_ in index[second['speaker']].values() for mark in row['speech'])


@pytest.mark.parametrize('ending',[
    '\n\n“Eight thousand roubles!”',
    ' “Eight thousand roubles!” replied Jon.',
    ' “Eight thousand roubles!” Someone outside knocked on the door.',
    ' ‘Eight thousand roubles!’',
])
def test_report_continuation_preserves_existing_and_independent_quotes(tmp_path,ending):
    source = tmp_path/'the prize.txt'
    source.write_text('“How did you do it, Madame?” Martha exclaimed ecstatically.'+ending)
    doc = inspect_source(source)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-63')['full_cast']['quotation_fragments']
    new = plan(doc,{'full_cast':{}})['full_cast']['quotation_fragments']
    assert [(q['parts'],q['speaker']) for q in new]==[(q['parts'],q['speaker']) for q in old]


@pytest.mark.parametrize('manner',['still more\r\ndisagreeably','less sharply','even more quietly'])
def test_comparative_reporting_manner_keeps_the_source_turn(tmp_path,manner):
    source = tmp_path/'story.txt'
    source.write_bytes(('“Don’t you remember yesterday?” said the Sand-fairy, '+manner+
                        '. “You asked me to let you have your wishes.”').encode())
    doc = inspect_source(source)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-108')['full_cast']['quotation_fragments']
    result = plan(doc,{'full_cast':{}})
    first,second = result['full_cast']['quotation_fragments']
    assert old[1]['speaker'] is None
    assert first['speaker']==second['speaker'] and first['speaker'] is not None
    assert first['turn']==second['turn']
    assert [row['parts'] for row in (first,second)]==[row['parts'] for row in old]
    assert [unit['cast']['label'] for unit in result['utterances']]==['the Sand-fairy','Narrator','the Sand-fairy']
    assert ' '.join(manner.split()) in result['utterances'][1]['text']


@pytest.mark.parametrize('second',[
    '\n\n“Let me think about it.”',
    ' “Let me think about it,” said Robert.',
])
def test_comparative_manner_cannot_take_an_independent_reply(tmp_path,second):
    source = tmp_path/'story.txt'
    source.write_text('“Don’t you remember yesterday?” said the Sand-fairy, much less sharply.'+second)
    doc = inspect_source(source)
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-108')
    after = plan(doc,{'full_cast':{}})
    select = lambda result: [(q['parts'],q['speaker']) for q in result['full_cast']['quotation_fragments']]
    assert select(after)==select(before)


@pytest.mark.parametrize(('x','y','wrap'),[(40,701,True),(65,701,False),(40,685,False)])
def test_comparative_reporting_manner_uses_native_pdf_line_geometry(tmp_path,x,y,wrap):
    from reportlab.pdfgen.canvas import Canvas

    path = tmp_path/'an earlier wish.pdf'
    pdf = Canvas(str(path),pagesize=(612,792))
    pdf.setFont('Helvetica',14)
    pdf.drawString(40,720,'“Don’t you remember yesterday?” said the Sand-fairy, still more')
    pdf.drawString(x,y,'disagreeably. “You asked me to let you have your wishes')
    pdf.drawString(x,y-19,'wherever you happened to be.”')
    pdf.save()
    doc = inspect_source(path)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-109')['full_cast']['quotation_fragments']
    result = plan(doc,{'full_cast':{}})
    first,second = result['full_cast']['quotation_fragments']
    assert old[1]['speaker'] is None
    assert [row['parts'] for row in (first,second)]==[row['parts'] for row in old]
    assert second['speaker']==(first['speaker'] if wrap else None)
    if wrap:
        assert first['turn']==second['turn']
        _,report,_ = result['utterances']
        assert report['cast']['speaker']=='narrator'
        assert report['cast']['kind']=='reporting_clause'
        assert report['text']=='said the Sand-fairy, still more disagreeably.'


def test_plain_text_italics_preserve_literal_context_and_technical_words(tmp_path):
    source = tmp_path/'manual.txt'
    source.write_text('Read the variable _current_ and run `print(_mode_)` next.\n\n'
                      'Send files to /tmp/_part_ or read _main_.txt.\n\n'
                      '“Try _the window_,” said Ada.')
    doc = inspect_source(source)
    expected = plan(doc,rule_revision='faithful-61')['utterances']
    default = plan(doc)['utterances']
    assert [u['text'] for u in default[:-1]]==[u['text'] for u in expected[:-1]]
    assert 'the window' in default[-1]['text'] and '_the window_' not in default[-1]['text']
    technical = plan(doc,{'mode':'procedure'})['utterances']
    old_technical = plan(doc,{'mode':'procedure'},rule_revision='faithful-61')['utterances']
    assert [u['text'] for u in technical]==[u['text'] for u in old_technical]


def test_plain_text_emphasis_keeps_contextual_reading_across_soft_wrap(tmp_path):
    source = tmp_path/'the train.txt'
    quoted = ('“I must leave by the 9:30\ntrain. I have not yet squandered _everything_. '
              'I can still go home,” said Martha.')
    source.write_text(quoted)
    doc = inspect_source(source)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-61')
    cast = plan(doc,{'full_cast':{}})
    assert 'nine thirty train' in old['decisions'][0]['spoken']
    assert cast['decisions'][0]['spoken']==old['decisions'][0]['spoken'].replace('_everything_','everything')
    assert cast['decisions'][0]['source']==quoted
    prior, = old['decisions'][0]['context_events']
    current, = cast['decisions'][0]['context_events']

    def context_reading(event):
        # Candidate IDs include the exact contextual reader fingerprint.
        selected = next(i for i,row in enumerate(event['candidates']) if row['id']==event['selected'])
        return {**event,'selected':selected,'candidates':[
            {k:v for k,v in row.items() if k!='id'} for row in event['candidates']]}

    assert context_reading(current)==context_reading(prior)
    assert 'source_numbering' not in cast['decisions'][0]


def test_sparse_name_hint_changes_the_voice_and_preserves_saved_plans(tmp_path):
    source = tmp_path/'station.txt'
    source.write_text('“Keep your head down,” Mara said.\n\n“Wait here,” Mara said.')
    doc = inspect_source(source)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-58')
    fresh = plan(doc,{'full_cast':{}},rule_revision='faithful-62')
    mara = next(role for role in fresh['full_cast']['roles'] if role['label']=='Mara')
    assert old['full_cast']['roles'][0]['voice']=='cast:andrew-ryan'
    assert 'name_voice_fit' not in old['full_cast']['voice_allocation']
    assert [u['text'] for u in fresh['utterances']]==[u['text'] for u in old['utterances']]
    hint = fresh['full_cast']['voice_allocation']['name_voice_fit'][mara['id']]
    assert hint['preferred']=={'value':'feminine','scope':'name_usage','name':'Mara',
                               'observed_counts':[[6596,6596],[13513,13529]]}
    assert hint['profile']['presentation']=='feminine'
    assert mara['voice']==hint['palette_voice']
    recipe = {'roles':{mara['id']:{'label':'Mara','voice':'cast:andrew-ryan'}}}
    pinned = plan(doc,{'full_cast':recipe})['full_cast']
    assert pinned['roles'][0]['voice']=='cast:andrew-ryan'
    assert 'name_voice_fit' not in pinned['voice_allocation']


def test_new_cast_uses_original_proposals_and_requires_named_role_pins(tmp_path):
    source = tmp_path/'station.txt'
    source.write_text('Mara was a tall woman.\n\n“Keep your head down,” Mara said.\n\n“Now,” Jon said.')
    doc = inspect_source(source)
    config = {'palette':['cast:peggy-hill']}
    cast = plan(doc,{'full_cast':config})['full_cast']
    roles = {role['label']:role for role in cast['roles']}
    assert {roles[name]['voice'] for name in ('Mara','Jon')}=={'narrator'}
    mara=roles['Mara']['id']
    assert cast['dossiers'][mara]['actor_proposal']['profile']['placement']=='feminine'
    assert cast['voice_allocation']['palette']==['narrator']
    config['roles']={mara:'cast:peggy-hill'}
    pinned = plan(doc,{'full_cast':config})['full_cast']
    assert next(role['voice'] for role in pinned['roles'] if role['id']==mara)=='cast:peggy-hill'


@pytest.mark.parametrize('quote',[
    '“Turn back turn back turn back turn back!”',
    '"Turn back turn back turn back turn back. . . ."',
    '“Turn back turn back turn back TURN BACK—tread softly tread softly tread softly tread softly,”',
])
def test_repeated_quotation_preserves_its_words_and_owner(tmp_path,quote):
    from audiobook.planner import split
    from audiobook.speech_compare import comparison_tokens

    line = quote+' said Mara.'
    assert ' '.join(split(line))==line
    source = tmp_path/'station.txt'
    source.write_text(line)
    doc = inspect_source(source)
    reading = plan(doc,{'full_cast':{}})
    units = reading['utterances']
    assert units[-1]['text']=='said Mara.' and units[-1]['cast']['label']=='Narrator'
    assert comparison_tokens(' '.join(u['text'] for u in units[:-1]))==comparison_tokens(quote)
    assert all(u['cast']['label']=='Mara' for u in units[:-1])
    assert len({u['cast']['occurrence'] for u in units})==len(units)
    if '. . . ' in quote:
        assert units[-2]['authored_pause_samples']==12000


@pytest.mark.parametrize(('speaker','description','expected'),[
    ('Mara','Mara was a man.',('masculine','named_narration')),
    ('Casey','Casey opened her eyes.',('feminine','possessive_action')),
    ('Casey','Casey took her arm.',None),
    ('Casey','“Casey opened her eyes,” said Jordan.',None),
    ('Meryl','',None),
    ('Andrea','',None),
    ('Jordan','',None),
])
def test_ambiguous_names_and_locally_owned_pronouns(speaker,description,expected):
    lines = [description,f'“Keep your head down,” {speaker} said.',f'“Wait here,” {speaker} said.']
    doc = Document('Station','text','edition',[
        Block(str(i),line,{}) for i,line in enumerate(lines) if line])
    result = plan(doc,{'full_cast':{}},rule_revision='faithful-62')['full_cast']
    role = next(role['id'] for role in result['roles'] if role['label']==speaker)
    allocation = result['voice_allocation']
    assert role not in allocation.get('name_voice_fit',{})
    if expected:
        presentation = allocation['source_voice_fit'][role]['preferred']['presentation']
        assert (presentation['value'],presentation['scope'])==expected
    else:
        assert role not in allocation.get('source_voice_fit',{})


def test_automatic_voice_profile_tracks_the_exact_packaged_reference(tmp_path,monkeypatch):
    from audiobook import cast

    actor = 'peggy-hill'
    directory = tmp_path/actor
    directory.mkdir()
    (directory/'reference.wav').touch()
    (directory/'voice.json').write_text(json.dumps({'reference_sha256':'replaced'}))
    monkeypatch.setattr(cast,'ASSETS',tmp_path)
    assert cast.palette_profiles(['cast:'+actor,'private-voice'])=={}


def test_dossier_cli_uses_saved_complete_cast_and_links_only_selected_audio(tmp_path,capsys):
    source,_ = authored_document(tmp_path)
    store = Store(tmp_path/'state')
    jid = create(store,source,voice='cast:james-burke',
                 policy={'full_cast':{},'chapters':[2]})['job']
    original = store.get(jid)
    args = ['--home',str(store.root),'cast','dossier',jid,'--role','mara reed']
    assert main([*args,'--json'])==0
    dossier = json.loads(capsys.readouterr().out)
    assert dossier['scope']=='whole_book'
    role, = dossier['roles']
    assert role['owned_source_turns']==2
    assert {chapter['chapter'] for chapter in role['chapters']}=={'The pier','The crossing'}
    assert any(example['chapter']=='The pier' and 'preview' not in example for example in role['examples'])
    heard = next(example for example in role['examples'] if example['chapter']=='The crossing')
    assert 'preview' in heard and 'preview '+jid in heard['preview']
    assert main(args)==0 and 'Suggested brief' in capsys.readouterr().out
    assert store.get(jid)==original
    # An older saved selection has no whole-book record of authored requests.
    del original['plan']['full_cast']['dossiers']
    store.save(original)
    assert main([*args,'--json'])==0
    restored = json.loads(capsys.readouterr().out)
    assert restored['scope']=='saved_selection'
    assert restored['roles'][0]['owned_source_turns']==1


def test_small_palette_keeps_adjacent_roles_distinct_and_honors_pins():
    from itertools import product
    from audiobook.cast_allocator import assign

    graph = {'a':{'c':6},'b':{'c':3},'c':{'a':6,'b':3},'d':{}}
    dossiers = {role:{'nearby_roles':[
        {'role':other,'nearby_dialogue_count':count} for other,count in neighbors.items()]}
        for role,neighbors in graph.items()}
    roles = {role:({'voice':'red'} if role=='a' else {}) for role in graph}
    options = ['blue','red']
    report = assign(roles,dossiers,options,'narrator')
    assert report['pinned']==['a'] and report['shared_neighbor_voices']==[]
    assert (roles['a']['voice'],roles['b']['voice'],roles['c']['voice'])==('red','red','blue')
    minimum = min(sum(count for role,neighbors in graph.items() for other,count in neighbors.items()
                      if role<other and proposal[role]==proposal[other])
                  for proposal in ({'a':'red',**dict(zip('bcd',choices,strict=True))}
                                   for choices in product(options,repeat=3)))
    assert minimum==sum(row['nearby_dialogue_count'] for row in report['shared_neighbor_voices'])
    reversed_roles = {role:({'voice':'red'} if role=='a' else {}) for role in reversed(graph)}
    assert assign(reversed_roles,dossiers,list(reversed(options)),'narrator')==report
    assert reversed_roles==roles


def test_cast_binding_reports_distinct_saved_names_with_same_conditioning(tmp_path):
    from audiobook.core import writejson

    source = tmp_path/'scene.txt'
    source.write_text('“Stay,” Ada said.\n\n“Why?” Ben asked.')
    store = Store(tmp_path/'state')
    shared = {'origin':'clone','transcript':'Same local reference.',
              'reference_sha256':digest(b'shared test reference')}
    for name in ('first','second'):
        directory = store.root/'voices'/name
        directory.mkdir()
        writejson(directory/'voice.json',{**shared,'name':name})
    recipe = {'palette':['first','second','cast:peggy-hill']}
    planned = plan(inspect_source(source),{'full_cast':recipe})
    roles = {role['label']:role['id'] for role in planned['full_cast']['roles']}
    automatic = store.get(create(store,source,voice='cast:james-burke',policy={'full_cast':recipe})['job'])
    assert set(automatic['cast_voice_selections'].values())=={'narrator'}
    assert all(automatic['cast_voices'][roles[name]]==automatic['voice'] for name in ('Ada','Ben'))
    recipe['roles'] = {roles['Ada']:'first',roles['Ben']:'second'}
    pinned = plan(inspect_source(source),{'full_cast':recipe})
    assert pinned['full_cast']['voice_allocation']['shared_neighbor_voices']==[]
    job = store.get(create(store,source,voice='cast:james-burke',policy={'full_cast':recipe})['job'])
    recorded = job['plan']['full_cast']['voice_allocation']
    assert recorded['collision_basis']=='pinned_conditioning'
    clash, = recorded['shared_neighbor_voices']
    assert set(clash['voices'])=={'first','second'} and clash['nearby_dialogue_count']==1
    solo_palette = plan(inspect_source(source),{'full_cast':{'palette':[]}})['full_cast']
    assert {role['voice'] for role in solo_palette['roles'] if role['id']!='narrator'}=={'narrator'}


def test_manual_repeated_spans_and_completed_abbreviation_reading():
    block = Block('reply','Dr. Ada said yes. Dr. Ada said yes.', {'format':'text'})
    doc = Document('Repeated replies','text','snapshot', [block])
    boundary = len('Dr. Ada said yes.')
    config = {'roles':{'first':'cast:cave-johnson','second':'cast:hal-9000'}, 'spans':[
        {'block':block.id,'start':0,'end':boundary,'speaker':'first','reason':'Verified first speaker.',
         'expected_source_sha256':digest(block.source[:boundary].encode())},
        {'block':block.id,'start':boundary+1,'end':len(block.source),'speaker':'second','reason':'Verified second speaker.',
         'expected_source_sha256':digest(block.source[boundary+1:].encode())}]}
    result = plan(doc, {'full_cast':config})
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances']] == [
        ('Doctor Ada said yes.','first'), ('Doctor Ada said yes.','second')]
    assert len({u['cast']['occurrence'] for u in result['utterances']}) == 2


def test_manual_source_digest_and_overlaps_are_validated():
    block = Block('line','Yes. Yes.', {})
    doc = Document('Replies','text','snapshot',[block])
    span = {'block':'line','start':0,'end':4,'speaker':'ada','reason':'Source review.',
            'expected_source_sha256':digest(b'Yes.')}
    config = {'roles':{'ada':'cast:hal-9000'}, 'spans':[span]}
    with pytest.raises(Error, match='exact cast text'):
        plan(doc, {'full_cast':{**config,'spans':[{**span,'expected_source_sha256':'wrong'}]}})
    with pytest.raises(Error, match='overlap'):
        plan(doc, {'full_cast':{**config,'spans':[span,span]}})
    with pytest.raises(Error, match='different source'):
        plan(doc, {'full_cast':{**config,'source_sha256':'another-edition'}})


def test_displayed_speech_binds_its_voice_and_preserves_quotation_ownership(tmp_path):
    from audiobook.cast_review import edited_recipe, targets
    from audiobook.full_cast import export_assignments

    source = tmp_path/'Gate.txt'
    source.write_text('“The door looks heavy,” said Lena.\n\nLevel up! Vault unlocked.\n\n'
                      '“I will go first,” said Mara.\n\nThe others waited.',encoding='utf-8')
    doc = inspect_source(source)
    notice = next(block for block in doc.blocks if block.source=='Level up! Vault unlocked.')
    span = {'block':notice.id,'start':0,'end':len(notice.source),
            'expected_source_sha256':digest(notice.source.encode()),'reason':'The gate displays this notice.'}
    baseline = plan(doc,{'full_cast':{}})
    cast = {'source_sha256':doc.source_sha256,'roles':{'system':{
        'label':'Mara','voice':'cast:hal-9000','displayed_spans':[span]}}}
    store = Store(tmp_path/'state')
    result = create(store,source,'cast:brock-samson',{'full_cast':cast})
    job = store.get(result['job'])
    assert job['plan']['full_cast']['quotation_fragments'] == baseline['full_cast']['quotation_fragments']
    units = job['plan']['utterances']
    displayed = [unit for unit in units if unit['cast']['kind']=='displayed_speech']
    assert displayed and all(unit['cast']['speaker']=='system' for unit in displayed)
    assert ' '.join(unit['text'] for unit in displayed)==notice.source
    assert all(effective_voice(job,unit)['character']=='hal-9000' for unit in displayed)
    assert all(unit['cast']['speaker']!='system' for unit in units if notice.id not in unit['sources'])
    assert all(not any(row['role']=='system' for row in dossier['nearby_roles'])
               for dossier in job['plan']['full_cast']['dossiers'].values())
    assert export_assignments(job)['roles']['system']['displayed_spans']==[span]

    location = next(target for target in targets(job) if target['speaker']=='system')
    recipe = edited_recipe(job,{'action':'reassign','role':'narrator','occurrence':location['id'],
                                'reason':'Use the narrator for this notice.'})
    assert recipe['roles']['system']['displayed_spans']==[]
    result = plan(doc,{'full_cast':recipe})
    assert all(unit['cast']['speaker']=='narrator' for unit in result['utterances'] if notice.id in unit['sources'])


@pytest.mark.parametrize('displayed',[True,False])
def test_game_interface_labels_keep_exact_source_and_cast_ownership(displayed):
    from audiobook.cast_displays import ROLE

    literal = 'Literal: Rule [Rare]'
    start = literal.index('[Rare]')
    blocks = [
        Block('class','Class: Cartographer [Common]',{}),
        Block('ability','Amber Shield (Active) [Epic]: It absorbs heat.',{}),
        Block('status','Quill of Dawn [Signature].',{}),
        Block('progress','Plain Shield [Rare] -> Amber Shield [Epic]',{}),
        Block('literal',literal,{'inline_semantics':[{'kind':'literal','source_start':start,
                                                     'source_end':len(literal),'source':'[Rare]'}]}),
        Block('narration','“The file says Amber Shield [Epic],” said Mara.',{}),
    ]
    doc = Document('The gate','text','edition-with-labels',blocks)
    spans = [{'block':block.id,'start':0,'end':len(block.source),
              'expected_source_sha256':digest(block.source.encode()),'reason':'Printed interface text.'}
             for block in blocks[:-1]]
    role = {'label':'Interface','voice':'cast:hal-9000'}
    cast = {'source_sha256':doc.source_sha256,'roles':{ROLE:role}}
    if displayed:
        role['displayed_spans'] = spans
    else:
        cast['spans'] = [{**row,'speaker':ROLE} for row in spans]
    policy = {'full_cast':cast}
    old = plan(doc,policy,rule_revision='faithful-359')
    revised = plan(doc,policy)
    decisions = {row['block']:row for row in revised['decisions']}
    assert old['full_cast']['quotation_fragments']==revised['full_cast']['quotation_fragments']
    assert {row['block'] for row in decisions.values() if 'source_display_labels' in row}=={'class','ability','status'}
    assert decisions['class']['spoken']=='Class: Cartographer, Common.'
    assert decisions['ability']['spoken']=='Amber Shield (Active), Epic. It absorbs heat.'
    assert decisions['status']['spoken']=='Quill of Dawn, Signature.'
    for block in blocks[:3]:
        edit, = decisions[block.id]['source_display_labels']
        assert block.source[edit['source_start']:edit['source_end']]==edit['source']
        assert all(unit['cast']['speaker']==ROLE for unit in revised['utterances'] if block.id in unit['sources'])
    old_decisions = {row['block']:row for row in old['decisions']}
    for block in blocks[3:]:
        assert decisions[block.id]['spoken']==old_decisions[block.id]['spoken']


def test_extended_interface_fields_keep_every_endpoint_and_exact_owner():
    from audiobook.cast_displays import ROLE

    examples = [
        ('Power [Mythic -> Mythic+]', 'Power, Mythic to Mythic plus'),
        ('Ward [Epic] X -> Storm Ward [Mythic+] III', 'Ward, Epic, ten to Storm Ward, Mythic plus, three'),
        ('Ward [Mythic+] -> Storm Ward [Earth – Common]', 'Ward, Mythic plus to Storm Ward, Earth, Common'),
        ('Ward [Legendary (M)] -> Storm Ward [Common (E)]', 'Ward, Legendary, M to Storm Ward, Common, E'),
        ('Ward [Mythic+] IV -> V', 'Ward, Mythic plus, four to five'),
        ('Ward [Active] [Uncommon (E)] II', 'Ward, Active, Uncommon, E, two.'),
        ('Ward (Passive) [Rare (E)]: Holds fire.', 'Ward (Passive), Rare, E. Holds fire.'),
    ]
    blocks = [Block(str(index),written,{}) for index,(written,_) in enumerate(examples)]
    blocks += [
        Block('multiple','Power [Rare -> Epic -> Mythic]',{}),
        Block('ordinary','Ada copied the literal string [Mythic+].',{}),
        Block('quote','“Keep the unusual spelling,” said Ada.',{}),
    ]
    doc = Document('The interface','text','interface-edition',blocks)
    spans = [{'block':block.id,'start':0,'end':len(block.source),
              'expected_source_sha256':digest(block.source.encode()),'reason':'Printed interface panel.'}
             for block in blocks[:-2]]
    policy = {'full_cast':{'source_sha256':doc.source_sha256,'roles':{
        ROLE:{'label':'Interface','voice':'cast:hal-9000','displayed_spans':spans}}}}
    before = plan(doc,policy,rule_revision='faithful-361')
    current = plan(doc,policy)
    assert before['full_cast']['quotation_fragments']==current['full_cast']['quotation_fragments']
    for decision,(written,spoken) in zip(current['decisions'],examples):
        assert decision['source']==written and decision['spoken']==spoken
        for edit in decision['source_display_labels']:
            assert written[edit['source_start']:edit['source_end']]==edit['source']
        units = [unit for unit in current['utterances'] if decision['block'] in unit['sources']]
        assert units and all(unit['cast']['speaker']==ROLE for unit in units)
    for old,new in zip(before['decisions'][-3:],current['decisions'][-3:],strict=True):
        assert old['spoken']==new['spoken']


def test_epub_suggestions_include_an_exact_two_line_skill_announcement(tmp_path):
    from audiobook.cast_displays import ROLE, inspect
    from test_upstream_epub import book

    source = tmp_path/'interface.epub'
    body = (
        '<p>Skill learned!<br/>Amber Shield (Passive) [Uncommon (E)]</p>'
        '<p>Skill evolved!<br/>Silver Ward [Legendary (M) -&gt; Common (E)]</p>'
        '<p>Skill evolved!<br/>Indomitable Hide [Common (E) XII -&gt; Uncommon (E) VI]</p>'
        '<p>Skill Evolved!</p><p>Pseudo Stormfire [ Mythic+ (M) ] -&gt; True Stormfire [ Uncommon (E) — Initial Mastery ]</p>'
        '<p>Skill evolution requirements met!</p><p>Indomitable Hide [Common (E) XII -&gt; Uncommon (E) VI]</p>'
        '<p>Skill Evolved!</p><p>The report continued.</p><p>Detached Ward [Common (E) XII -&gt; Uncommon (E) VI]</p>'
        '<p>Under a heading in the manual, they copied Amber Shield [Uncommon (E)].</p>'
        '<p>Skill learned!<br/><code>Sample Guard [Uncommon (E)]</code></p>'
        '<p>“Skill learned!” said Ada.</p>')
    source.write_bytes(book({'page':body},['page']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    saved = store.get(created['job'])
    recipe = inspect(saved,voice='cast:hal-9000')
    blocks = {row['id']:row['source'] for row in saved['document']['blocks']}
    spans = recipe['roles'][ROLE]['displayed_spans']
    assert [blocks[row['block']] for row in spans]==[
        'Skill learned!\nAmber Shield (Passive) [Uncommon (E)]',
        'Skill evolved!\nSilver Ward [Legendary (M) -> Common (E)]',
        'Skill evolved!\nIndomitable Hide [Common (E) XII -> Uncommon (E) VI]',
        'Skill Evolved!',
        'Pseudo Stormfire [ Mythic+ (M) ] -> True Stormfire [ Uncommon (E) — Initial Mastery ]',
        'Skill evolution requirements met!',
        'Indomitable Hide [Common (E) XII -> Uncommon (E) VI]',
    ]


def test_terminal_decorative_face_keeps_printed_source_and_quote_ownership():
    from audiobook.dialogue_identity import for_rules

    assert for_rules('faithful-368')==for_rules('faithful-367')
    face = '( ๑‾̀‿‾́)σ'
    heading = f'102. {face}'
    line = f'Ada said, “Meet me there! {face}”'
    literal = f'The example is printed as {face}.'
    explicit = f'Copy this. {face}'
    start = explicit.index(face)
    doc = Document('The notice','text','decorative-face-qualification',[
        Block('heading',heading,{'inline_semantics':[
            {'kind':'hyperlink','href':'chapter.xhtml','source_start':0,'source_end':len(heading),'source':heading}]},
            role='heading'),
        Block('letter',line,{'inline_semantics':[
            {'kind':'display_case','transform':'uppercase','source_start':0,'source_end':len(line),'source':line}]}),
        Block('reply','“The gate will be open,” said Vera.',{}),
        Block('explanation',literal,{}),
        Block('literal',explicit,{'inline_semantics':[
            {'kind':'literal','source_start':start,'source_end':len(explicit),'source':face}]}),
    ])
    policy = {'full_cast':{'roles':{'ada':{'label':'Ada'},'vera':{'label':'Vera'}}}}
    old = plan(doc,policy,rule_revision='faithful-367')
    current = plan(doc,policy)
    marked = {row['block']:row for row in current['decisions'] if row.get('source_decorative_face')}
    assert set(marked)=={'heading','letter'}
    assert current['chapters']==old['chapters']
    assert current['full_cast']['quotation_fragments']==old['full_cast']['quotation_fragments']
    for identity,expected in (('heading',heading),('letter',line)):
        row = marked[identity]
        [edit] = row['source_decorative_face']
        assert row['source']==expected and row['source'][edit['source_start']:edit['source_end']]==face
        assert face not in row['spoken']
        assert face in next(d for d in old['decisions'] if d['block']==identity)['spoken']
    assert [(row['source'],row['spoken']) for row in current['decisions'][-2:]]==[(literal,literal),(explicit,explicit)]
    actors = [u for u in current['utterances'] if u['cast']['speaker']=='ada']
    assert any('Meet me there!' in actor['text'] and face not in actor['text'] for actor in actors)
    keep = plan(doc,{**policy,'context':{'conventions':{'emoji_speech':'literal'}}})
    assert [row['spoken'] for row in keep['decisions']]==[row['spoken'] for row in old['decisions']]


def test_game_interface_reads_printed_skill_class_and_volume_fields():
    from audiobook.cast_displays import ROLE

    drawings = [
        ('Guard’s Shield II','Guard’s Shield two.'),
        ('Amber Shield III (Active) [Rare]','Amber Shield three, Active, Rare.'),
        ('Iron Shield IV (Common)','Iron Shield four, Common.'),
        ('Soul Weapon: Golden Chain V [Signature]','Soul Weapon: Golden Chain five, Signature.'),
        ('Class: Defender (I)','Class: Defender, one.'),
        ('Shield of Amber, Vol. II (C)','Shield of Amber, Volume two, C.'),
        ('A single ! denotes a special Skill. It is Level V or above.',
         'A single exclamation mark denotes a special Skill. It is Level five or above.'),
        ('Level V','Level five.'),
        ('Health increased 25','Health increased 25'),
        ('Class: Defender (IL)','Class: Defender (IL)'),
        ('Before dawn I left.','Before dawn I left.'),
        ('Please wait!','Please wait!'),
    ]
    blocks = [Block(str(index),written,{}) for index,(written,_) in enumerate(drawings)]
    blocks.append(Block('quote','“The tower calls it Level V,” Ada said.',{}))
    doc = Document('The display','text','skill-and-level-fields',blocks)
    spans = [{'block':block.id,'start':0,'end':len(block.source),
              'expected_source_sha256':digest(block.source.encode()),'reason':'Printed interface panel.'}
             for block in blocks[:-1]]
    policy = {'full_cast':{'source_sha256':doc.source_sha256,'roles':{
        ROLE:{'label':'Interface','voice':'cast:hal-9000','displayed_spans':spans}}}}
    old = plan(doc,policy,rule_revision='faithful-363')
    new = plan(doc,policy)
    assert old['full_cast']['quotation_fragments']==new['full_cast']['quotation_fragments']
    assert old['decisions'][-1]['spoken']==new['decisions'][-1]['spoken']
    for decision,(written,spoken) in zip(new['decisions'][:-1],drawings,strict=True):
        assert decision['source']==written and decision['spoken']==spoken
        edits = decision.get('source_display_labels',())
        assert all(written[edit['source_start']:edit['source_end']]==edit['source'] for edit in edits)
        assert all(left['source_end']<=right['source_start'] for left,right in zip(edits,edits[1:]))


@pytest.mark.parametrize('displayed',[True,False])
def test_game_interface_objective_counts_keep_both_numbers_and_their_task(displayed):
    from audiobook.cast_displays import ROLE

    examples = [
        ('summary','Objectives met: 1/3','Objectives met: one out of three'),
        ('reversed_label','Objectives: 0/2 met','Objectives: zero out of two met'),
        ('requirements','(Prerequisites fulfilled: 1/2)','(Prerequisites fulfilled: one out of two)'),
        ('task','Clearance Condition: Slay the Fire Drake',None),
        ('count','(0/1)','(zero out of one)'),
        ('unbound','(1/2)',None),
        ('same_block','Defeat the Guard\n(1/1)','Defeat the Guard (one out of one)'),
        ('other_section_task','Slay the Shade',None),
        ('other_section_count','(0/1)',None),
        ('fraction','Add 1/2 pint of water.',None),
        ('too_many','Objectives complete: 2/1',None),
        ('zero_total','Objectives met: 0/0',None),
        ('literal','Objectives met: 0/3',None),
        ('narrator','Objectives met: 1/4',None),
        ('quotation','“Objectives met: 1/4,” Ada read.',None),
    ]
    blocks = []
    for id,written,_ in examples:
        locator = {'path':'other.xhtml' if id=='other_section_count' else 'display.xhtml'}
        if id=='literal':
            locator['inline_semantics'] = [{'kind':'literal','source_start':16,'source_end':19,'source':'0/3'}]
        blocks.append(Block(id,written,locator))
    doc = Document('The display','text','display-with-objective-counters',blocks)
    spans = [{'block':block.id,'start':0,'end':len(block.source),
              'expected_source_sha256':digest(block.source.encode()),'reason':'Printed interface panel.'}
             for block in blocks[:-2]]
    role = {'label':'Interface','voice':'cast:hal-9000'}
    cast = {'source_sha256':doc.source_sha256,'roles':{ROLE:role}}
    if displayed:
        role['displayed_spans'] = spans
    else:
        cast['spans'] = [{**span,'speaker':ROLE} for span in spans]
    before = plan(doc,{'full_cast':cast},rule_revision='faithful-364')
    prior = plan(doc,{'full_cast':cast},rule_revision='faithful-369')
    after = plan(doc,{'full_cast':cast})
    assert after['full_cast']['identity_revision']>=before['full_cast']['identity_revision']
    assert before['full_cast']['quotation_fragments']==after['full_cast']['quotation_fragments']
    for old,previous,new,(_,written,spoken) in zip(
            before['decisions'],prior['decisions'],after['decisions'],examples,strict=True):
        assert new['source']==written
        if spoken is None:
            assert new['spoken']==old['spoken']==previous['spoken']
            assert 'source_display_labels' not in new
            continue
        assert new['spoken']==spoken
        assert previous['spoken']==spoken.replace(' out of ',' of ',1)
        edit, = new['source_display_labels']
        assert written[edit['source_start']:edit['source_end']]==edit['source']
        assert all(unit['cast']['speaker']==ROLE for unit in after['utterances'] if new['block'] in unit['sources'])


def test_game_interface_speaks_status_and_detailed_labels_without_changing_attribution():
    from audiobook.cast_displays import ROLE

    examples = [
        ('You have entered safe zone [unclaimed]','You have entered safe zone, unclaimed.'),
        ('Faction: [unclaimed]!','Faction: unclaimed!'),
        ('Spirit Tool: N/A','Spirit Tool: N A.'),
        ('Titles: N/A.','Titles: N A.'),
        ('Class: N/A','Class: N A.'),
        ('The Power of Friendship (Passive) [Signature Skill]',
         'The Power of Friendship (Passive), Signature Skill.'),
        ('Pseudo-Stormfire (Active) [Legendary - Basic Mastery]',
         'Pseudo-Stormfire (Active), Legendary, Basic Mastery.'),
        ('Pseudo Stormfire [ Mythic+ (M) ] -> True Stormfire [ Uncommon (E) — Initial Mastery ]',
         'Pseudo Stormfire, Mythic plus, M to True Stormfire, Uncommon, E, Initial Mastery'),
        ('Indomitable Hide [Common (E) XII -> Uncommon (E) VI]',
         'Indomitable Hide, Common, E, twelve to Uncommon, E, six'),
        ('Plain Shield [Rare] -> Amber Shield [Epic]',None),
        ('Indomitable Hide [Common (E) IIX -> Uncommon (E) VI]',None),
        ('Book says unclaimed [manuscript note].',None),
        ('Faction: [unclaimed] route',None),
        ('Go to station N/A.',None),
        ('Faction: [unclaimed]',None),
    ]
    blocks = [Block(str(index),source,{}) for index,(source,_) in enumerate(examples)]
    document = Document('The panel','text','panel-with-extended-labels',blocks)
    spans = [{'block':block.id,'start':0,'end':len(block.source),
              'expected_source_sha256':digest(block.source.encode()),'reason':'Printed interface panel.'}
             for block in blocks[:-1]]
    policy = {'full_cast':{'source_sha256':document.source_sha256,'roles':{
        ROLE:{'label':'Interface','voice':'cast:hal-9000','displayed_spans':spans}}}}
    before = plan(document,policy,rule_revision='faithful-365')
    after = plan(document,policy)
    assert after['full_cast']['identity_revision']>=before['full_cast']['identity_revision']
    assert before['full_cast']['quotation_fragments']==after['full_cast']['quotation_fragments']
    for (source,spoken),old,new in zip(examples,before['decisions'],after['decisions'],strict=True):
        assert source==new['source']
        if spoken is None:
            assert new['spoken']==old['spoken']
            assert new.get('source_display_labels')==old.get('source_display_labels')
            continue
        assert new['spoken']==spoken
        [edit] = new['source_display_labels']
        assert source[edit['source_start']:edit['source_end']]==edit['source']
        assert all(unit['cast']['speaker']==ROLE for unit in after['utterances'] if new['block'] in unit['sources'])


def test_letter_grade_modifiers_preserve_exact_source_and_speakers():
    from audiobook.cast_displays import ROLE

    examples = [
        ('clearance','C+-ranked dungeon Abyssal Crater has been cleared!',
         'C plus ranked dungeon Abyssal Crater has been cleared!'),
        ('entry','You have entered: Dungeon: Abyssal Crater (C+)','You have entered: Dungeon: Abyssal Crater (C plus)'),
        ('narration','A B+ rank dungeon opened.','A B plus rank dungeon opened.'),
        ('said','“Bring the S+-grade Inheritance,” Mara said.','“Bring the S plus grade Inheritance,” Mara said.'),
        ('treasure','Mara brought a B+ treasure.','Mara brought a B plus treasure.'),
        ('prefix','It was Mortal B+ Grade.','It was Mortal B plus Grade.'),
        ('paired','Mara brought B+ and A-rank treasures.','Mara brought B plus and A-rank treasures.'),
        ('minus','Grade: B-.','Grade: B minus.'),
        ('minus_rank','A B--ranked dungeon opened.','A B minus ranked dungeon opened.'),
        ('suspended','Mara cleared F- and E-rank dungeons.',None),
        ('separated','An F- rank guard stood there.',None),
        ('ordinary','The Appendix (C+) came next.',None),
        ('outside','Appendix (C+).',None),
        ('software','The C++ grade calculator ran.',None),
        ('literal','Mara typed B+-ranked.',None),
    ]
    blocks = []
    for id,source,_ in examples:
        locator = {}
        if id=='literal':
            start = source.index('B+')
            locator['inline_semantics'] = [{'kind':'literal','source_start':start,'source_end':len(source)-1,
                                            'source':source[start:-1]}]
        blocks.append(Block(id,source,locator))
    document = Document('The dungeon','text','printed-grade-modifiers',blocks)
    spans = [{'block':block.id,'start':0,'end':len(block.source),
              'expected_source_sha256':digest(block.source.encode()),'reason':'Printed interface panel.'}
             for block in blocks[:2]]
    policy = {'full_cast':{'source_sha256':document.source_sha256,'roles':{
        ROLE:{'label':'Interface','voice':'cast:hal-9000','displayed_spans':spans}}}}
    before = plan(document,policy,rule_revision='faithful-366')
    after = plan(document,policy)
    assert after['full_cast']['quotation_fragments']==before['full_cast']['quotation_fragments']
    assert after['chapters']==before['chapters']
    for (id,source,spoken),old,new in zip(examples,before['decisions'],after['decisions'],strict=True):
        assert new['source']==old['source']==source
        assert new['spoken']==(old['spoken'] if spoken is None else spoken)
        if spoken is None:
            assert 'source_rank_modifiers' not in new
            continue
        [edit] = new['source_rank_modifiers']
        assert source[edit['source_start']:edit['source_end']]==edit['source']
        def owners(result):
            return {unit['cast']['speaker'] for unit in result['utterances']
                    if any(part['block']==id and part['start']<=edit['source_start']
                           and edit['source_end']<=part['end'] for part in unit['cast']['evidence'])}

        assert owners(after)==owners(before)
        if id in ('clearance','entry'):
            assert owners(after)=={ROLE}
    assert plan(document)['decisions'][2]['spoken']=='A B plus rank dungeon opened.'


@pytest.mark.parametrize('conflict', ['quotation','manual','stale'])
def test_displayed_speech_rejects_conflicts_and_edited_source(conflict):
    block = Block('notice','“I will go first,” said Mara.' if conflict=='quotation' else 'Vault unlocked.',{})
    doc = Document('The gate','text','exact-edition',[block])
    span = {'block':block.id,'start':0,'end':len(block.source),
            'expected_source_sha256':digest(block.source.encode()),'reason':'Displayed text.'}
    config = {'source_sha256':doc.source_sha256,'roles':{'system':{
        'label':'System','voice':'cast:hal-9000','displayed_spans':[span]}}}
    if conflict=='manual':
        config['spans'] = [{**span,'speaker':'narrator','reason':'Existing verified narrator span.'}]
    if conflict=='stale':
        span['expected_source_sha256'] = digest(b'Vault locked.')
    with pytest.raises(Error,match='exact cast text' if conflict=='stale' else 'overlaps'):
        plan(doc,{'full_cast':config})


def test_epub_display_suggestions_export_exact_spans_with_an_explicit_voice(tmp_path,capsys):
    from audiobook import jobs
    from audiobook.core import Store,digest
    from audiobook.full_cast import effective_voice
    from audiobook.pronunciation import words
    from test_upstream_epub import book

    item = "This Skill Scroll contains the Rare Skill 'Rain of Fire,' a ranged Technique."
    displays = ['Initializing System…','Health: 52','Strength: 8','Level-up!','Reward pending.',item,
                'Agree?','Begin!','Boom (Active)']
    body = ''.join(f'<p class="overlay frame">{line}</p>' for line in displays)
    body += ('<p class="frame overlay">“I can still walk,” said Mara.</p>'
             '<p class="frame overlay">This Scroll contains the Rare Spell “I will go first,” said Mara.</p>'
             '<p class="frame overlay">“Deliver the medicine,” wrote Mara.</p>'
             '<p class="frame overlay">Bang.</p>'
             '<p class="frame overlay">CRACK-BOOOOM!</p>'
             '<p class="frame overlay">Thud! Thud!</p>'
             f'<p>{item}</p>'
             '<p class="overlay frame">Hidden <span hidden="hidden">ledger</span> entry.</p>'
             '<p class="overlay frame">***</p>'
             '<p class="mixed"><strong>Class Skill unlocked!</strong></p>'
             '<p class="mixed">Warning! The bridge is slippery.</p>'
             '<p class="mixed">The crew listened to the wind.</p>'
             '<p class="mixed">They walked beside the river.</p>'
             '<p class="mixed">Rain fell on the stones.</p>'
             '<p class="mixed">Ships rested in the harbor.</p>'
             '<p class="mixed">Mara looked past the hills.</p>')
    source = tmp_path/'panels.epub'
    source.write_bytes(book({'c':body},['c']))
    store = Store(tmp_path/'state')
    created = jobs.create(store,source,voice='cast:brock-samson',policy={'full_cast':True})
    job = store.get(created['job'])
    cmd = ['--home',str(store.root),'cast','displays',job['id']]

    assert main(cmd)==0
    report = json.loads(capsys.readouterr().out)
    assert [(row['style'],row['eligible'],row['suggested_style']) for row in report['styles']]==[
        ('frame overlay',9,True),('mixed',7,False)]
    assert report['styles'][0]['protected']>=7
    assert main([*cmd,'--voice','cast:hal-9000'])==0
    recipe = json.loads(capsys.readouterr().out)
    assert store.get(job['id'])==job
    saved = {block['id']:block['source'] for block in job['document']['blocks']}
    spans = recipe['roles']['system:game-interface']['displayed_spans']
    assert [saved[row['block']][row['start']:row['end']] for row in spans]==displays+['Class Skill unlocked!']
    assert all(row['expected_source_sha256']==digest(saved[row['block']][row['start']:row['end']].encode()) for row in spans)

    title = next(row for row in spans if saved[row['block']]==item)
    quote = "'Rain of Fire,'"
    start = item.index(quote)
    partial = {**title,'start':start,'end':start+len(quote),'expected_source_sha256':digest(quote.encode())}
    roles = recipe['roles']
    invalid = {**recipe,'roles':{**roles,'system:game-interface':{
        **roles['system:game-interface'],'displayed_spans':[partial]}}}
    with pytest.raises(Error,match='overlaps'):
        jobs.repair(store,job['id'],cast_policy=invalid,expect_revision=job['revision'])

    assert main([*cmd,'--voice','cast:hal-9000','--style','overlay frame'])==0
    selected = json.loads(capsys.readouterr().out)
    assert selected['roles']['system:game-interface']['displayed_spans']==spans[:-1]
    jobs.repair(store,job['id'],cast_policy=recipe,expect_revision=job['revision'])
    revised = store.get(job['id'])
    before,after = job['plan'],revised['plan']
    assert before['full_cast']['quotation_fragments']==after['full_cast']['quotation_fragments']
    assert [word for row in before['utterances'] for word in words(row['text'])]==[
        word for row in after['utterances'] for word in words(row['text'])]
    displayed = [row for row in after['utterances'] if row['cast']['kind']=='displayed_speech']
    assert {part['block'] for row in displayed for part in row['cast']['reading_parts']}=={
        span['block'] for span in spans}
    assert all(effective_voice(revised,row)['character']=='hal-9000' for row in displayed)


def test_boundary_inside_replacement_is_unresolved():
    assert SpanProjection('57','fifty-seven').span(0,2) == (0,11)
    assert SpanProjection('57','fifty-seven').span(1,2) is None
    text = 'Yes. Yes.'
    assert SpanProjection(text,text).span(5,9) == (5,9)


def test_epub_game_map_labels_split_from_surrounding_narration(tmp_path):
    from audiobook.cast_displays import ROLE, inspect
    from audiobook.jobs import document
    from test_upstream_epub import book

    paragraphs = [
        'The crew reached the pass. The mini-map read—Northern Glass Basin.',
        'Her in-game map displayed: Harbor of White Reeds.',
        'The mini-map showed a fork on the other side of the river.',
        'The paper map read—South Station.',
        'The minimap read: This is where the old river flooded.',
        '“Mara, the mini-map reads—Tall Bank.”',
    ]
    source = tmp_path/'map-readout.epub'
    source.write_bytes(book({'route':''.join(f'<p>{text}</p>' for text in paragraphs)},['route']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    saved = store.get(created['job'])
    recipe = inspect(saved,voice='cast:hal-9000')
    blocks = {row['id']:row['source'] for row in saved['document']['blocks']}
    spans = recipe['roles'][ROLE]['displayed_spans']
    labels = [blocks[span['block']][span['start']:span['end']] for span in spans]
    assert labels==['Northern Glass Basin','Harbor of White Reeds']
    assert all(row['expected_source_sha256']==digest(label.encode()) for row,label in zip(spans,labels,strict=True))
    revised = plan(document(saved),{'full_cast':recipe})
    assert [unit['text'].rstrip('.') for unit in revised['utterances'] if unit['cast']['speaker']==ROLE]==labels
    assert any(unit['cast']['speaker']=='narrator' and 'The mini-map read' in unit['text']
               for unit in revised['utterances'])
    assert saved['plan']['full_cast']['quotation_fragments']==revised['full_cast']['quotation_fragments']


def test_unstyled_interface_panels_require_a_complete_printed_structure(tmp_path):
    from audiobook.cast_displays import ROLE, inspect
    from audiobook.jobs import document
    from test_upstream_epub import book

    ranking_rows = ['1. Ada Grey (S)','2. Caro Flores (A)','Rhea Stone (B)']
    body = [
        'A Guild Ranking opened in the menu.',
        'The Top 3 appeared before her:',
        *ranking_rows[:2],
        'But number three was the entry she wanted.',
        ranking_rows[2],
        'Rhea Stone met her eye.',
        'Mae Leong','Essence Level 38','Signature Title: Night Cartographer','Class: Scout',
        'Vitality: 76.25','Dexterity: 4.5',
    ]
    controls = [
        'The five candidates waited by the fence.',
        'Top 2:',
        '1. Irene Stone (A)','2. Lydia Lake (B)',
        'A Guild Ranking opened in the menu.',
        'The Top 2 appeared before her:',
        '1. Pavla Moon (A)','3. Nora Marsh (S)',
        'Amara Doyle','Essence Level 12','Signature Title: Clock Keeper','Class: Warden',
        'She put the map away and closed the gate.',
    ]
    paper = [
        'Mira read the guild ranking from a sheet of paper.',
        'Top 2:', '1. Helga Moss (S)', '2. Rai Vance (A)',
        'Mira copied the information from the written report.',
        'Eloise Burke', 'Essence Level 12', 'Class: Pathfinder', 'Vitality: 90', 'Speed: 19',
    ]
    source = tmp_path/'unstyled-panels.epub'
    panel = ''.join(f'<div>{text}</div>' if text in (ranking_rows[2],'Vitality: 76.25','Dexterity: 4.5')
                    else f'<p>{text}</p>' for text in body)
    source.write_bytes(book({'panel':panel,'prose':''.join(f'<p>{text}</p>' for text in controls),
                             'paper':''.join(f'<p>{text}</p>' for text in paper)},['panel','prose','paper']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    saved = store.get(created['job'])
    recipe = inspect(saved,voice='cast:hal-9000')
    blocks = {row['id']:row['source'] for row in saved['document']['blocks']}
    proposals = recipe['roles'][ROLE]['displayed_spans']
    assigned = [blocks[row['block']][row['start']:row['end']] for row in proposals]
    assert assigned==[*ranking_rows,'Mae Leong','Essence Level 38','Signature Title: Night Cartographer',
                      'Class: Scout','Vitality: 76.25','Dexterity: 4.5']
    result = plan(document(saved),{'full_cast':recipe})
    assignments = {blocks[part['block']] for unit in result['utterances'] if unit['cast']['speaker']==ROLE
                   for part in unit['cast']['reading_parts']}
    assert assignments==set(assigned)


def test_game_ranking_lookup_and_validated_quest_counters_leave_prose_untouched(tmp_path):
    from audiobook.cast_displays import ROLE, inspect
    from audiobook.jobs import document
    from test_upstream_epub import book

    roster = ['1. Ola Moreau (S)','2. Juno Fox (S)','3. Kira Leong (A)']
    rewards = 'Reward: Two stones, validated by the System and ready after quest completion.'
    counts = ['Participants: 17','Teams: 4']
    body = ['Despite his “great” placement, Ari opened the in-game menu at Guild Rank 9.',
            'He scrolled up.','The list had changed.',
            *roster,'He frowned at the list.',rewards,'Below the reward:',*counts,'She expected fewer.']
    controls = ['Ari opened the morning paper at Guild Rank 9.',
                '1. Yara Lopez (S)','2. Asha Yuan (S)','3. Mercy Cole (A)',
                'Ari opened the in-game screen at Guild Rank 7.',
                '1. Ian Bell (S)','2. Max Becker (S)','4. Ivan Redd (A)',
                '“Ari opened the in-game screen at Guild Rank 7,” said Juno.',
                '1. Mina Hart (S)','2. Finn Cai (S)','3. Cora Rios (A)',
                'Reward: A blue ribbon for the winning team.','Participants: 30','Teams: 6',
                rewards,'Participants: 2','Teams: 9',
                'Ari opened the in-game leaderboard at Guild Rank 4.',
                'She unfolded the printed list instead.',
                '1. Adele Fenix (S)','2. Jai Yen (S)','3. Tam Dow (A)',
                'She read the written report.',rewards,'Participants: 31','Teams: 4']
    source = tmp_path/'game-rosters.epub'
    source.write_bytes(book({'panel':''.join(f'<p>{text}</p>' for text in body),
                             'prose':''.join(f'<p>{text}</p>' for text in controls)},['panel','prose']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    saved = store.get(created['job'])
    recipe = inspect(saved,voice='cast:hal-9000')
    blocks = {row['id']:row['source'] for row in saved['document']['blocks']}
    proposals = recipe['roles'][ROLE]['displayed_spans']
    assert [blocks[row['block']][row['start']:row['end']] for row in proposals]==[*roster,*counts]
    result = plan(document(saved),{'full_cast':recipe})
    assert {blocks[part['block']] for unit in result['utterances'] if unit['cast']['speaker']==ROLE
            for part in unit['cast']['reading_parts']}=={*roster,*counts}


def test_inspection_and_completion_clusters_preserve_neighboring_narration(tmp_path):
    from audiobook.cast_displays import ROLE, inspect
    from audiobook.jobs import document
    from test_upstream_epub import book

    character = ['Mara Grey','Essence Level 21','Faction: North Gate Watch']
    monster = ['Copper Toad (Monster)','Essence Level 38','Key Laws','Major Law of Copper',
               'Key Skills:','Hammer Shell (Passive) [Rare]','A shell forged of copper.']
    activation = ['Health under 30%','Copper Guard Activated!','Speed increased 20%','Strength increased 10%']
    quest = ["Quest: 'Guard the North Pass' has been cleared!",'Reward:','4 stones','Dispensing…']
    items = [('Copper Note (B)','This note can be redeemed for 4 Credits.'),
             ('Harbor Book (B)','This book contains the Song of Reeds.'),
             ('Guard Ring (B)','An adjustable ring made from silver.')]
    checks = '<p>'+'</p><p>'.join([*character,'Ari read the name.',*monster,'She lowered her hands.',
                                     *activation,'Ari received a notification.',quest[0],
                                     'She had forgotten about it.',*quest[1:]])+'</p>'
    checks += '<p>There were three treasures.</p>'+''.join(
        f'<p class="card">{title}</p><p class="card">{description}</p><p>She set it aside.</p>'
        for title,description in items)
    negative = ['“Quest: ‘Walk in the Rain’ has been cleared!” said Ari.',
                'Reward:','3 stones','Dispensing…','Health under 90%','Silver Guard Activated!',
                'Speed increased 20%','She ran faster.',
                'A book stood on the shelf.','Guild Almanac (B)','This almanac contains an old map.',
                'She opened the written report.',
                'Amir Shah','Essence Level 70','Faction: East Gate Watch',
                'She opened the notebook.',
                'Copper Heron (Monster)','Essence Level 48','Key Laws','Major Law of Wind',
                'Key Skills:','Wind Shell (Passive) [Rare]','A shell forged of glass.',
                'She looked at the written report.',
                'Health under 40%','Red Guard Activated!','Vitality increased 10%','Regeneration increased 30%',
                'She read the ledger.',
                "Quest: 'Guard the Southern Pass' has been cleared!",'Reward:','8 coins','Dispensing…']
    printed_items = [('Harbor Voucher (B)','This voucher can be redeemed for 4 tickets.'),
                     ('Ferry Book (B)','This book contains the bridge schedule.'),
                     ('Summer Ring (B)','An adjustable ring made from brass.')]
    paper = '<p>She opened the printed catalogue.</p>'+''.join(
        f'<p class="paper">{title}</p><p class="paper">{description}</p>'
        for title,description in printed_items)
    source = tmp_path/'inspection-clusters.epub'
    source.write_bytes(book({'checks':checks,'prose':''.join(f'<p>{text}</p>' for text in negative),
                             'paper':paper},['checks','prose','paper']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    saved = store.get(created['job'])
    recipe = inspect(saved,voice='cast:hal-9000')
    blocks = {row['id']:row['source'] for row in saved['document']['blocks']}
    proposals = recipe['roles'][ROLE]['displayed_spans']
    expected = {*character,*monster,*activation,*quest,*(text for item in items for text in item)}
    assert {blocks[row['block']][row['start']:row['end']] for row in proposals}==expected
    plan_after = plan(document(saved),{'full_cast':recipe})
    assert {blocks[part['block']] for unit in plan_after['utterances'] if unit['cast']['speaker']==ROLE
            for part in unit['cast']['reading_parts']}==expected
    assert any(unit['cast']['speaker']=='narrator' and 'She had forgotten about it.' in unit['text']
               for unit in plan_after['utterances'])


def test_cli_dry_plan_works_without_models(tmp_path,capsys):
    source, _ = authored_document(tmp_path)
    assert main(['--home',str(tmp_path/'empty-state'),'plan',str(source),'--full-cast']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['full_cast']['roles'] and result['schema_version'] == 2


def test_tei_inline_speech_keeps_nested_notes_and_stage_ownership(tmp_path):
    path = tmp_path/'notes.tei'
    path.write_text('''<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><profileDesc>
      <particDesc><person xml:id="ada"><persName>Ada</persName></person></particDesc>
      </profileDesc></teiHeader><text><body>
      <sp who="#ada"><p>Stay here.</p><stage>A door opens.</stage><p>Wait.</p></sp>
      <p><said who="#ada">The <emph>old</emph> bell<note>The harbor bell.</note> rang.</said></p>
      </body></text></TEI>''')
    doc = inspect_source(path)
    result = plan(doc, {'full_cast':{}})
    words = ' '.join(u['text'] for u in result['utterances'])
    assert 'The harbor bell.' in words
    assert next(u for u in result['utterances'] if u['text']=='A door opens.')['cast']['speaker']=='narrator'
    assert next(u for u in result['utterances'] if 'The harbor bell.' in u['text'])['cast']['speaker']=='narrator'


def test_tei_citations_retain_the_performer_and_each_quotation_origin(tmp_path):
    from audiobook.cast_evidence import scan
    from audiobook.full_cast import Analysis

    path = tmp_path/'letter.tei'
    path.write_text('''<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><profileDesc><particDesc>
      <person xml:id="mara"><persName>Mara</persName></person>
      </particDesc></profileDesc></teiHeader><text><body><sp who="#mara">
      <p>I trained in Bristol.</p>
      <quote source="#letter"><p>I lived in Lublin.</p></quote>
      <p>Here is the last line: <quote source="#letter">I lived among the hunters.</quote> That is all.</p>
      </sp></body></text></TEI>''',encoding='utf-8')
    doc = inspect_source(path)
    cast = plan(doc,{'full_cast':{}})
    assert [u['cast']['label'] for u in cast['utterances']] == ['Mara']*len(cast['utterances'])
    _, rows = scan(Analysis(doc,{}),True,exact_named_subjects=True,authored_quotations=True)
    markings = {row['source']['text'][mark['start']:mark['end']].strip():mark['basis']
                for row in rows for mark in row['speech']}
    assert markings == {'I trained in Bristol.':'tei_speech','I lived in Lublin.':'performed_text',
        'Here is the last line:':'tei_speech','I lived among the hunters.':'performed_text',
        'That is all.':'tei_speech'}
    sources = [item for row in rows for item in row.get('quotation_sources',[])]
    assert all(s['pointers']==['#letter'] for s in sources)
    assert len({s['xml_path'] for s in sources})==2


def test_hidden_repeated_reply_cannot_supply_a_visible_speaker():
    raw = 'Yes. Yes.'
    block = Block('line',raw,{'inline_semantics':[
        {'kind':'hidden','source_start':0,'source_end':4,'source':'Yes.'},
        {'kind':'speech_owner','source_start':0,'source_end':4,'source':'Yes.','speaker':'ada'},
        {'kind':'speech_owner','source_start':5,'source_end':9,'source':'Yes.','speaker':'mara'}]})
    document = Document('Hidden duplicate','text','snapshot',[block])
    result = plan(document,{'full_cast':{'roles':{'ada':'cast:hal-9000','mara':'cast:cave-johnson'}}})
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances']] == [('Yes.','mara')]
    assert not result['full_cast']['fallbacks']


def test_voice_routing_and_cache_use_effective_conditioning():
    def voice(name, fingerprint):
        return {'name':name,'reference':name+'.wav','reference_sha256':fingerprint,'transcript':'A reference line.'}
    narrator, ada, mara = voice('Narrator','nar'),voice('Ada','ada'),voice('Mara','mara')
    job = {'voice':narrator,'backend':{'fixture':True},'cast_voices':{'ada':ada,'mara':mara}}
    units = [{'id':f'u{index}','text':'Yes.','language':'en','cast':{'speaker':speaker}}
             for index,speaker in enumerate(('narrator','ada','mara'))]
    keys = [clip_key(u,job) for u in units]
    assert len(set(keys))==3
    calls = []
    class Spy:
        def speech(self,text,voice,**options):
            calls.append((text,voice['reference_sha256']))
            return b'pcm',{}
    takes = list(generate_takes(Spy(),job,list(zip(units,keys)),parallel=2))
    assert len(takes)==3 and sorted(calls)==[('Yes.','ada'),('Yes.','mara'),('Yes.','nar')]
    job['cast_voices']['mara']={**ada,'name':'Another saved alias','reference':'another-path.wav'}
    assert clip_key(units[1],job)==clip_key(units[2],job)
    with pytest.raises(Error,match='no voice'):
        effective_voice({**job,'cast_voices':{}},units[1])


def test_saved_cast_repairs_only_change_affected_effective_requests(tmp_path):
    source, _ = authored_document(tmp_path)
    store = Store(tmp_path/'state')
    created = create(store,source,voice='cast:james-burke',policy={'full_cast':{}})
    job = store.get(created['job'])
    assert job['cast_voices']
    before = {u['id']:clip_key(u,job) for u in job['plan']['utterances']}
    mara = next(role for role in job['plan']['full_cast']['roles'] if role['label']=='Mara Reed')
    repair(store,job['id'],cast_policy={'roles':{mara['id']:{'label':'Mara, relabeled','voice':mara['voice']}}},expect_revision=1)
    relabeled = store.get(job['id'])
    assert before=={u['id']:clip_key(u,relabeled) for u in relabeled['plan']['utterances']}
    repair(store,job['id'],cast_policy={'roles':{mara['id']:'cast:cave-johnson'}},expect_revision=2)
    recast = store.get(job['id'])
    changed = {u['id'] for u in recast['plan']['utterances'] if clip_key(u,recast)!=before[u['id']]}
    expected = {u['id'] for u in job['plan']['utterances'] if u['cast']['speaker']==mara['id']}
    assert changed==expected and changed
    with pytest.raises(Error):
        repair(store,job['id'],cast_policy={},expect_revision=1)


def test_cast_render_recovers_checked_takes_and_publishes_actor_timeline(tmp_path,monkeypatch):
    import numpy as np

    from audiobook import jobs
    from audiobook.backend import validate_pcm
    from audiobook.core import RATE, loadjson

    source, _ = authored_document(tmp_path)
    state = tmp_path/'state'
    store = Store(state)
    output = tmp_path/'books'
    output.mkdir()
    created = create(store,source,voice='cast:james-burke',output=output,policy={'full_cast':{}})
    job = store.get(created['job'])
    job['backend']={'fixture':'transport and packaging only'}
    job['audio_gate']=False
    job['plan']['full_cast']['evidence_retrieval']={'chapters':{'private-scope':{}}}
    store.save(job)
    audio=(np.sin(np.arange(RATE)*2*np.pi*220/RATE)*10000).astype('<i2').tobytes()
    calls=[]
    class Spy:
        def __init__(self,*args):
            pass
        def __enter__(self):
            return self
        def __exit__(self,*args):
            pass
        def speech(self,text,voice,**options):
            calls.append((text,voice['reference_sha256']))
            return audio,validate_pcm(audio)[1]
    monkeypatch.setattr(jobs,'Engine',Spy)
    expected={(u['text'],effective_voice(job,u)['reference_sha256']) for u in job['plan']['utterances']}
    for _ in range(len(job['plan']['utterances'])+1):
        result=jobs.render(store,job['id'],max_new_takes=1)
        if result['status']=='ready':
            break
        assert result['status']=='paused'
        store.db.close()
        store=Store(state)
    assert result['status']=='ready'
    assert set(calls)==expected and len(calls)==len(expected)
    companion=loadjson(Path(result['output'])/'companion.json')
    assert companion['full_cast']['source_sha256']==job['document']['source_sha256']
    assert 'dossiers' in job['plan']['full_cast'] and 'dossiers' not in companion['full_cast']
    assert 'evidence_retrieval' not in companion['full_cast']
    for unit,row in zip(job['plan']['utterances'],companion['segments'],strict=True):
        assert row['cast']['speaker']==unit['cast']['speaker']
        assert row['voice']['name']==effective_voice(job,unit)['name']


def test_split_quote_keeps_expression_with_its_actor_and_respects_plain_mode(tmp_path):
    _, document = authored_document(tmp_path)
    directed = plan(document,{'full_cast':{}})
    quotes=[u for u in directed['utterances'] if u['cast'].get('delivery')=='whisper']
    assert len(quotes)==2
    assert all(u['cast']['label']=='Mara Reed' and u['performance_candidate']['recipe']=='whisper' for u in quotes)
    narrator=next(u for u in directed['utterances'] if u['text']=='Mara whispered,')
    assert 'performance_candidate' not in narrator
    plain=plan(document,{'full_cast':{},'performance':'off'})
    assert all('performance_candidate' not in u for u in plain['utterances'])


def test_cast_padding_repair_preserves_samples_and_updates_the_timeline(tmp_path):
    import numpy as np

    from audiobook import mastering_continuity as continuity
    from audiobook.core import RATE
    from audiobook.jobs import timeline

    speech=(np.sin(np.arange(RATE//2)*2*np.pi*220/RATE)*10000).astype('<i2')
    padding=np.zeros(RATE,dtype='<i2')
    padding[-1]=25  # A tiny decoder residue must not preserve a second of padding.
    first=np.concatenate((speech,padding))
    paths=[tmp_path/'first.pcm',tmp_path/'next.pcm']
    paths[0].write_bytes(first.tobytes())
    paths[1].write_bytes(speech.tobytes())
    units=[{'id':'first','text':'Yes.','sources':['one'],'chapter':'Scene','pause_samples':8400},
           {'id':'next','text':'The bell rang.','sources':['two'],'chapter':'Scene','pause_samples':8400}]
    receipts=[{'sha256':'first','samples':len(first)},{'sha256':'next','samples':len(speech)}]
    observations={r['sha256']:continuity.observe_cast_edges(p,r['samples']) for p,r in zip(paths,receipts)}
    levels=[{'voice_identity':'actor'},{'voice_identity':'narrator'}]
    edits=continuity.cast_boundaries(units,receipts,levels,observations)
    assert edits['first']['trim_trailing_samples']>=RATE*3//4
    assert edits['first']['pause_samples']<8400
    source=[(p,u['pause_samples']) for p,u in zip(paths,units)]
    actual=np.frombuffer(b''.join(continuity.render(source,units,edits)),dtype='<f4')
    assert np.array_equal(actual[:len(speech)],speech.astype('<f4')/32768)
    rows,chapters,total=timeline(units,receipts,edits)
    assert len(actual)==total==chapters[-1]['end_sample']
    assert rows[0]['take_samples']==len(first)
    assert rows[1]['start_sample']==rows[0]['end_sample']+rows[0]['pause_samples']


def test_quiet_acted_ending_and_chapter_break_are_protected(tmp_path):
    import numpy as np

    from audiobook import mastering_continuity as continuity
    from audiobook.core import RATE

    speech=np.full(RATE//2,5000,dtype='<i2')
    quiet=(np.sin(np.arange(RATE)*2*np.pi*200/RATE)*16).astype('<i2')
    data=np.concatenate((speech,quiet))
    path=tmp_path/'quiet-ending.pcm'
    path.write_bytes(data.tobytes())
    observation=continuity.observe_cast_edges(path,len(data))
    assert observation['trailing']>=RATE
    units=[{'id':'whisper','text':'Keep close.','chapter':'One','pause_samples':36000,
            'performance_candidate':{'recipe':'whisper'}},
           {'id':'next','text':'Next chapter.','chapter':'Two','pause_samples':8400}]
    receipts=[{'sha256':'quiet','samples':len(data)}]*2
    edits=continuity.cast_boundaries(units,receipts,[{'voice_identity':'a'},{'voice_identity':'b'}],{'quiet':observation})
    assert 'whisper' not in edits
    with pytest.raises(Error,match='audio bounds'):
        continuity.sample_bounds(100,{'trim_trailing_samples':100})


def test_recognizer_surname_spelling_does_not_hide_changed_values_or_names():
    from audiobook.pipeline import critical
    from audiobook.speech_compare import comparison_tokens, residual_edits

    intended='Mara Reed and Ada Reed reached the bell.'
    observed='Mara Reid and Ada Reed reached the bell.'
    assert comparison_tokens(intended)==comparison_tokens(observed)
    assert residual_edits(comparison_tokens(intended),comparison_tokens(observed))==[]
    assert 'quantity' in critical('Reed counted four birds.','Reid counted five birds.')
    assert 'negation' in critical('Reed did not go.','Reid did go.')
    assert comparison_tokens('Reed')!=comparison_tokens('Read')
    assert comparison_tokens('Mara Reed')!=comparison_tokens('Model Read')


def test_automatic_named_speakers_and_vocative_through_the_planner():
    text='“Ben, listen,” Alice said, “before you touch the wire.”'
    document=Document('The wire','text','snapshot',[Block('line',text,{})])
    result=plan(document,{'full_cast':{}})
    assert [(u['text'],u['cast']['label']) for u in result['utterances']]==[
        ('“Ben, listen,”','Alice'),('Alice said,','Narrator'),('“before you touch the wire.”','Alice')]
    assert {r['label'] for r in result['full_cast']['roles']}=={'Narrator','Alice'}


def test_two_speakers_in_one_paragraph_use_separate_reporting_mentions():
    source='“Stop,” said Mira. The signal changed. Jon shouted, “Go!”'
    document=Document('Signals','text','snapshot',[Block('line',source,{})])
    result=plan(document,{'full_cast':{}})
    quotes=[u for u in result['utterances'] if u['cast']['speaker']!='narrator']
    assert [(u['text'],u['cast']['label']) for u in quotes]==[('“Stop,”','Mira'),('“Go!”','Jon')]
    narrator=[u for u in result['utterances'] if u['cast']['speaker']=='narrator']
    assert len(narrator)==1 and narrator[0]['text']=='said Mira. The signal changed. Jon shouted,'
    assert narrator[0]['cast']['entry']['kind']==narrator[0]['cast']['exit']['kind']=='reporting_clause'
    assert ' '.join(u['text'] for u in result['utterances'])==source


def test_local_context_routes_reply_and_pronoun_but_resets_at_the_scene_break(tmp_path):
    source = tmp_path / 'turns.txt'
    source.write_text('“Which tunnel?” Ada had asked.\n\n“Use the left,” Ben was saying.\n\n'
                      '“Is it dry?”\n\n“Yes,” Ben answered grimly.\n\n'
                      'Ada raised the lantern. “Keep close,” she whispered.\n\n'
                      '* * *\n\n“Is anyone there?”')
    result = plan(inspect_source(source),{'full_cast':{}})
    cast = result['full_cast']
    roles = {r['id']:r['label'] for r in cast['roles']}
    reply, pronoun, isolated = cast['quotation_fragments'][2],cast['quotation_fragments'][-2],cast['quotation_fragments'][-1]
    assert roles[reply['speaker']] == roles[pronoun['speaker']] == 'Ada'
    assert {'before','after'} == {e['side'] for e in reply['candidates'][0]['evidence'] if e['kind']=='alternating_turn'}
    assert pronoun['surface_label']=='she' and pronoun['delivery']=='whisper'
    assert isolated['speaker'] is None
    assert any('she whispered' in u['text'] and u['cast']['speaker']=='narrator' for u in result['utterances'])
    assert any(u['text']=='“Keep close,”' and u['cast']['delivery']=='whisper' for u in result['utterances'])


def test_part_of_the_same_reported_turn_does_not_shift_alternating_speakers(tmp_path):
    source = tmp_path/'departure.txt'
    source.write_text(
        '“Give her my love,” said Ada. “We will see her later.”\n\n'
        '“I must leave before sunset.”\n\n'
        '“Stay a little longer,” said Ben.',encoding='utf-8')
    document = inspect_source(source)
    old = plan(document,{'full_cast':True},rule_revision='faithful-76')['full_cast']
    old_names = {role['id']:role['label'] for role in old['roles']}
    assert old_names[old['quotation_fragments'][2]['speaker']]=='Ada'

    current = plan(document,{'full_cast':True})
    cast = current['full_cast']
    names = {role['id']:role['label'] for role in cast['roles']}
    opening,continuation,departure,reply = cast['quotation_fragments']
    assert opening['speaker']==continuation['speaker'] and opening['turn']==continuation['turn']
    assert names[reply['speaker']]=='Ben'
    assert departure['speaker'] is None
    assert {names[row['speaker']]:row['score'] for row in departure['candidates']}=={'Ada':3,'Ben':3}
    assert next(row for row in current['utterances'] if 'leave before sunset' in row['text'])['cast']['speaker']=='narrator'


def test_first_person_dialogue_uses_its_section_name_while_prose_stays_with_narrator(tmp_path):
    source = tmp_path / 'voyage.txt'
    source.write_text('Chapter One · Leena\n\nI set down the compass. “I am ready,” I said.\n\n'
                      'Chapter Two · Thom\n\nI took the oar. “Keep close,” I whispered.\n\n'
                      'Chapter Three: London\n\nI looked up. “Can you see it?” I asked.')
    plan_result = plan(inspect_source(source),{'full_cast':{}})
    cast = plan_result['full_cast']
    roles = {r['id']:r['label'] for r in cast['roles']}
    assert [roles.get(q['speaker']) for q in cast['quotation_fragments']]==['Leena','Thom',None]
    assert all(u['cast']['speaker']=='narrator' for u in plan_result['utterances']
               if u['text'] not in ('“I am ready,”','“Keep close,”'))
    assert {v['evidence'][0]['kind'] for v in cast['viewpoints'].values()}=={'named_viewpoint_heading'}
    assert any(u['text']=='“Keep close,”' and u['cast']['delivery']=='whisper' for u in plan_result['utterances'])


@pytest.mark.parametrize('policy',[{}, {'full_cast':{}}])
def test_printed_viewpoint_heading_is_read_separately_from_first_person_prose(tmp_path,policy):
    source = tmp_path/'lantern.txt'
    source.write_text('The sun had gone down.\n\nChapter One · Rose\n\n'
                      'I set the lantern on the step.\n\n“I’ll be here,” I said.',encoding='utf-8')
    document = inspect_source(source)
    previous = plan(document,policy,rule_revision='faithful-116')['utterances']
    current = plan(document,policy)['utterances']
    assert any('Rose I set' in row['text'] for row in previous)
    header = next(row for row in current if row['text']=='Chapter One · Rose')
    assert current[current.index(header)+1]['text'].startswith('I set the lantern on the step.')
    assert header['sources']==[document.blocks[1].id]
    assert header['pause_samples']==14400
    assert ' '.join(row['text'] for row in previous)==' '.join(row['text'] for row in current)


@pytest.mark.parametrize(('report','last','owners'),[
    ('I boomed, every syllable a note of triumph.', '“Keep the light.”', ('Leena','Leena')),
    ('I admitted. I’d taken a careless turn at the gate.', '“Where do I go?”', ('Leena','Leena')),
    ('I hazarded.', '“Keep the light.”', ('Leena','Leena')),
    ('I admitted Vera to the room.', '“Where do I go?”', (None,None)),
    ('I admitted. I waited for her reply.', '“Where do I go?”', ('Leena',None)),
    ('I admitted. I looked up as Vera approached.', '“Where do I go?”', ('Leena',None)),
    ('I boomed, every syllable a note of triumph.', '“Keep the light,” said Vera.', ('Leena','Vera')),
    ('I boomed, every syllable a note of triumph.', '\n\n“Keep the light.”', ('Leena',None)),
])
def test_attached_reporting_verbs_and_owned_asides_preserve_the_viewpoint(tmp_path,report,last,owners):
    source = tmp_path/'lantern.txt'
    source.write_text(f'Chapter One · Leena\n\nI put down my bag. “Very well,” {report} {last}',encoding='utf-8')
    doc = inspect_source(source)
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-113')
    after = plan(doc,{'full_cast':{}})
    roles = {row['id']:row['label'] for row in after['full_cast']['roles']}
    fragments = after['full_cast']['quotation_fragments']
    assert tuple(roles.get(item['speaker']) for item in fragments)==owners
    assert [item['parts'] for item in fragments]==[
        item['parts'] for item in before['full_cast']['quotation_fragments']]
    assert [word for unit in after['utterances'] for word in unit['text'].split()]==[
        word for unit in before['utterances'] for word in unit['text'].split()]
    narrated = ' '.join(unit['text'] for unit in after['utterances'] if unit['cast']['speaker']=='narrator')
    assert report in narrated
    if owners==('Leena','Leena'):
        assert fragments[0]['turn']==fragments[1]['turn']


@pytest.mark.parametrize('address',["Ma'am",'Ma’am','Madam'])
def test_courtesy_address_does_not_give_a_narrator_a_name(tmp_path,address):
    path = tmp_path/'departure.txt'
    path.write_text(f'Chapter One\n\nI went to the door and waited. He bowed and said to me, '
                    f'“Come here, {address}.”\n\n'
                    '“Very well,” I admitted. I’d almost missed the train. “Can we go now?”\n\n'
                    f'He looked up and said to me, “Listen, {address}.”\n\n'
                    '“I see,” I said.',encoding='utf-8')
    doc = inspect_source(path)
    previous = plan(doc,{'full_cast':{}},rule_revision='faithful-114')['full_cast']
    current = plan(doc,{'full_cast':{}})['full_cast']
    old_roles = {row['id']:row['label'] for row in previous['roles']}
    assert any(old_roles[row['speaker']]==address for row in previous['viewpoints'].values())
    assert not current['viewpoints']
    assert not any(row['label']==address for row in current['roles'])
    assert [row['parts'] for row in current['quotation_fragments']]==[
        row['parts'] for row in previous['quotation_fragments']]


def test_unnamed_first_person_tags_can_anchor_a_named_reply(tmp_path):
    path = tmp_path/'door.txt'
    path.write_text('I walked to the door.\n\n'
                    '“May I come in?” asked Nell.\n\n'
                    '“Give me a moment,” I said.\n\n'
                    '“I can wait by the door.”\n\n'
                    '“Please do,” I answered.',encoding='utf-8')
    doc = inspect_source(path)
    previous = plan(doc,{'full_cast':{}},rule_revision='faithful-115')['full_cast']
    current = plan(doc,{'full_cast':{}})['full_cast']
    roles = {row['id']:row['label'] for row in current['roles']}
    fragments = current['quotation_fragments']
    assert [row['speaker'] for row in previous['quotation_fragments']][1:]==[None,None,None]
    assert [roles.get(row['speaker']) for row in fragments]==['Nell',None,'Nell',None]
    assert not current['viewpoints']
    assert [row['parts'] for row in fragments]==[row['parts'] for row in previous['quotation_fragments']]


@pytest.mark.parametrize(('source','target'),[
    ('“Your plan is neat,” said Nell; “but I would wait by the door.”\n\n'
     '“How would that help us?”\n\n“We could listen in the hall,” said I.',2),
    ('“I have reached the fort,” said Nell.\n\n“I can guide you into town.”\n\n'
     '“Then please lead us,” I said.\n\n“We will all walk together.”\n\n'
     '“I will get my bag,” I replied.',3),
])
def test_unnamed_narrator_does_not_supply_a_missing_named_turn(tmp_path,source,target):
    path = tmp_path/'arrival.txt'
    path.write_text(source,encoding='utf-8')
    document = inspect_source(path)
    previous = plan(document,{'full_cast':{}},rule_revision='faithful-116')['full_cast']
    current = plan(document,{'full_cast':{}})['full_cast']
    old,new = previous['quotation_fragments'],current['quotation_fragments']
    labels = {row['id']:row['label'] for row in previous['roles']}
    assert labels[old[target]['speaker']]=='Nell'
    assert new[target]['speaker'] is None
    assert [row['parts'] for row in old]==[row['parts'] for row in new]


def test_fronted_object_stays_in_the_report_instead_of_the_actor_name(tmp_path):
    path = tmp_path/'decline.txt'
    path.write_text('“To please their relatives, you suppose!” This he said with intense scorn.',encoding='utf-8')
    document = inspect_source(path)
    previous = plan(document,{'full_cast':{}},rule_revision='faithful-116')['full_cast']
    result = plan(document,{'full_cast':{}})
    current = result['full_cast']
    assert any(row['label']=='This he' for row in previous['roles'])
    assert {row['label'] for row in current['roles']}=={'Narrator'}
    assert current['quotation_fragments'][0]['parts']==previous['quotation_fragments'][0]['parts']
    assert ' '.join(row['text'] for row in result['utterances'])==document.blocks[0].source


def test_first_person_vocatives_require_independent_evidence_and_never_recast_prose(tmp_path):
    source = tmp_path / 'story.txt'
    scene = ('I walked to the doorway.\n\n“Come along, Clara,” Neri said.\n\n“I will,” I said.\n\n'
             '“Are you sure, Clara?” Neri asked.\n\n“I am ready,” I replied.\n\n')
    source.write_text('Chapter One\n\n'+scene+'Chapter Two\n\n'+scene+
                      'She turned to me. “A moment. Sit down, Evie.”\n\n“I waited,” I said.')
    result = plan(inspect_source(source),{'full_cast':{}})['full_cast']
    roles = {r['id']:r['label'] for r in result['roles']}
    narrator_tags = [q for q in result['quotation_fragments'] if q.get('surface_label')=='I']
    assert len(narrator_tags)==5
    assert {roles[q['speaker']] for q in narrator_tags}=={'Clara'}
    assert all(len(v['evidence'])>=2 for v in result['viewpoints'].values())


def test_named_aliases_and_scene_scoped_roles_never_collapse_distinct_people(tmp_path):
    source = tmp_path / 'keepers.txt'
    source.write_text('“Wait,” said Mr. Smith.\n\n“Here,” said Mr Smith.\n\n'
                      '“Hello,” said Mary Smith.\n\n“Who goes?” Smith asked.\n\n'
                      '“Open it,” said the guard.\n\n* * *\n\n“Close it,” said the guard.')
    cast = plan(inspect_source(source),{'full_cast':{}})['full_cast']
    first,second,mary,ambiguous,north,south = cast['quotation_fragments']
    assert first['speaker']==second['speaker'] and first['speaker']!=mary['speaker']
    assert ambiguous['speaker'] is None and len(ambiguous['ambiguous_name'])==2
    assert north['speaker']!=south['speaker']


def test_answering_a_printed_name_call_supplies_exact_viewpoint_aliases(tmp_path):
    source = tmp_path / 'scene.txt'
    source.write_text('I got up. A voice called: “Holt! I say, Holt! Clara Holt!”\n\n'
                      '“It’s a neighbor calling me,” I explained.\n\n'
                      'I put down the book. “I will go,” I said.')
    result = plan(inspect_source(source),{'full_cast':{}})['full_cast']
    speaker = next(role for role in result['roles'] if role['label']=='Clara Holt')
    assert set(speaker['aliases'])=={'Clara Holt','Holt'}
    assert [q['speaker'] for q in result['quotation_fragments']]==[None,speaker['id'],speaker['id']]
    evidence, = next(iter(result['viewpoints'].values()))['evidence']
    assert evidence['kind']=='narrator_answers_name_call'
    assert len(evidence['aliases'])==2


def test_printed_self_address_names_the_viewpoint_only_in_its_source_frame(tmp_path):
    source = tmp_path/'diary.txt'
    source.write_text('Chapter One\n\nI opened the window. “Martha Lee,” I kept telling myself, '
                      '“you should keep a light on.”\n\n“I have a match,” I said.\n\n'
                      'Chapter Two\n\nI checked the lamp. “Elena Winn,” he told himself. '
                      '“It is dark,” I said.',encoding='utf-8')
    document = inspect_source(source)
    previous = plan(document,{'full_cast':{}},rule_revision='faithful-77')['full_cast']
    assert not previous['viewpoints']
    cast = plan(document,{'full_cast':{}})['full_cast']
    principal = next(role for role in cast['roles'] if role['label']=='Martha Lee')
    assert all(role['label']!='Elena Winn' for role in cast['roles'])
    reports = [row for row in cast['quotation_fragments'] if row.get('surface_label')=='I'
               or row.get('first_person_report')]
    assert [row['speaker'] for row in reports]==[principal['id'],None]
    viewpoint, = cast['viewpoints'].values()
    witness, = viewpoint['evidence']
    assert witness['kind']=='narrator_addresses_self'
    blocks = {block.id:block.source for block in document.blocks}
    fragments = {name:blocks[part['block']][part['start']:part['end']].strip()
                 for name,part in ((name,witness[name]) for name in ('source','report'))}
    assert fragments=={'source':'Martha Lee','report':'I kept telling myself'}


def test_unreported_self_name_offers_a_candidate_without_inheriting_dialogue(tmp_path):
    from audiobook.cast_analysis import targets
    from audiobook.full_cast import Analysis

    source = tmp_path/'door.txt'
    source.write_text('I saw the stranger.\n\n“Would you hear me out?” he said.\n\n'
                      '“I can bring it to you. Your servant, Adrian P. Ward.”\n\n'
                      '“He said ‘I am Edith Hall.’” said Alice Browne.',encoding='utf-8')
    document = inspect_source(source)
    casting = Analysis(document,{},shared_speech=True)
    opening,claim,citation = casting.discovery['quotation_fragments']
    labels = {role['label']:role for role in casting.roles.values()}
    assert 'Edith Hall' not in labels
    role = labels['Adrian P. Ward']
    assert role['discovery']=='printed_name_candidate'
    assert opening['speaker'] is None and claim['speaker'] is None
    assert citation['speaker']==labels['Alice Browne']['id']
    selected = {row['id']:row for row in targets(casting)}
    assert role['id'] in selected[opening['id']]['roles']
    assert role['id'] in selected[claim['id']]['roles']
    name, = (row for row in casting.discovery['mentions'] if row['entity']==role['id'])
    assert casting.blocks[name['block']].source[name['start']:name['end']]=='Adrian P. Ward'


def test_printed_name_candidate_preserves_established_surname_reports(tmp_path):
    source = tmp_path/'ward.txt'
    source.write_text('Chapter One\n\n“Close the door,” Ward said.\n\n“It’s cold,” said Mr. Ward.\n\n'
                      'Chapter Two\n\nA stranger came into the hall.\n\n“I am Adrian P. Ward.”',
                      encoding='utf-8')
    document = inspect_source(source)
    policy = {'full_cast':{}}
    previous = plan(document,policy,rule_revision='faithful-77')['full_cast']
    current = plan(document,policy)['full_cast']
    assert {e['id']:e['speaker'] for e in previous['quotation_fragments']}=={
        e['id']:e['speaker'] for e in current['quotation_fragments']}
    assert current['quotation_fragments'][0]['speaker'] is not None
    assert any(role['label']=='Adrian P. Ward' and role['discovery']=='printed_name_candidate'
               for role in current['roles'])


@pytest.mark.parametrize('extension',['txt','md'])
def test_name_question_grounds_a_viewpoint_without_recasting_other_work_or_neighboring_quotes(tmp_path,extension):
    source = tmp_path / f'lantern.{extension}'
    original = (
        '# Chapter One\n\nI took the stairs. “Is the lamp lit?” I asked. I laughed softly.\n\n'
        '# Chapter Two\n\nI approached the desk.\n\n“Name?” said the man at the desk, who had a blue scarf.\n\n'
        '“Ari . . . ” I began, but I could not remember the rest.\n\n'
        '“Sam Bell,” said the clerk.\n\n'
        '# Chapter Three\n\nI set down my keys and rubbed my eyes. “Hey, Ari!” said Neri. “Coming,” I said.\n\n'
        '“Neri does all the work around here.”\n\n'
        '# Chapter Four\n\nI heard steps behind me and turned my head. “At last, Ari. The lamp is lit,” said Neri. “Good,” I said.\n\n'
        '# About the Author\n\nNotes about this book.\n\n'
        '# Preview\n\nI crossed the harbor. “Who left the boat here?” I asked. I laughed.\n')
    source.write_text(original if extension=='md' else original.replace('# ',''),encoding='utf-8')
    document = inspect_source(source)
    compiled = plan(document,{'full_cast':{}})
    before = plan(document,{'full_cast':{}},rule_revision='faithful-39')
    cast = compiled['full_cast']
    narrator = next(role for role in cast['roles'] if role['label']=='Ari')
    first,second,*middle,last = cast['quotation_fragments']
    assert [q['speaker'] for q in cast['quotation_fragments'] if q.get('surface_label')=='I']==[narrator['id']]*4
    assert last['speaker'] is None and last['first_person_report']
    old_by_id = {q['id']:q for q in before['full_cast']['quotation_fragments']}
    assert all(q['speaker']==old_by_id[q['id']]['speaker'] for q in [second,*middle]
               if q.get('surface_label')!='I')
    assert all(row['label']!='Ari' for row in before['full_cast']['roles'])
    earliest = next(unit for unit in compiled['utterances'] if unit['cast']['speaker']==first['speaker'])
    assert earliest['cast']['label']=='Viewpoint speaker'
    assert any(unit['cast']['label']=='Ari' for unit in compiled['utterances'])
    assert all(unit['cast']['speaker']=='narrator' for unit in compiled['utterances'] if 'I approached the desk.' in unit['text'])
    blocks = {block.id:block.source for block in document.blocks}
    evidence = next(iter(cast['viewpoints'].values()))['evidence'][0]
    assert evidence['kind']=='narrator_answers_name_question'
    for field,expected in (('source','Ari'),('question','“Name?”')):
        span = evidence[field]
        assert blocks[span['block']][span['start']:span['end']]==expected
    reactions = [(unit['cast']['speaker'],reaction) for unit in compiled['utterances']
                 for reaction in unit.get('reactions_after',())]
    assert [(voice,action['speaker'],action['presentation_label']) for voice,action in reactions]==[
        ('narrator',narrator['id'],'Viewpoint speaker')]


def test_conflicting_first_person_name_answers_stay_in_their_printed_sections(tmp_path):
    source = tmp_path/'narrators.txt'
    source.write_text('Chapter One\n\nI listened. “What’s your name?” asked Ben. “I’m Rhea,” I said.\n\n'
                      'Chapter Two\n\nI looked up. “I will leave,” I said.\n\n'
                      'Chapter Three\n\nI stood up. “Your name?” asked Ben. “Oren,” I said.\n\n'
                      'Chapter Four\n\nI stopped. “What’s his name?” asked Ben. “Sal!” I said.\n\n'
                      '“Move!” I began to run.',encoding='utf-8')
    cast=plan(inspect_source(source),{'full_cast':{}})['full_cast']
    roles={role['id']:role['label'] for role in cast['roles']}
    spoken=[roles.get(q['speaker']) for q in cast['quotation_fragments']]
    assert spoken==['Ben','Rhea',None,'Ben','Oren','Ben',None,None]
    assert 'Sal' not in roles.values()


@pytest.mark.parametrize('extension',['txt','md'])
def test_a_source_introduction_names_the_locally_reported_speaker(tmp_path,extension):
    from audiobook.cast_evidence import evidence_index
    from audiobook.full_cast import Analysis

    path = tmp_path/f'arrival.{extension}'
    path.write_text('“Stop!” exclaimed the guide, her voice loud and high-pitched. '
                    '“Welcome aboard. My name is Rhea, and I keep the keys.”\n\n'
                    '“My name is Sable,” said Vera.\n\n'
                    '“No talking,” said the porter. He stepped off the boat. '
                    '“My name is Milo.”\n\n'
                    '“She wrote, ‘The door is open. My name is Jasper.’” said the reader.\n\n'
                    '“All aboard,” exclaimed Vera.',encoding='utf-8')
    doc = inspect_source(path)
    current = plan(doc,{'full_cast':{}})
    previous = plan(doc,{'full_cast':{}},rule_revision='faithful-40')
    cast = current['full_cast']
    quotes = cast['quotation_fragments']
    roles = {r['id']:r['label'] for r in cast['roles']}
    assert [roles.get(q['speaker']) for q in quotes]==['Rhea','Rhea','Vera','the porter',None,'the reader','Vera']
    assert {'Sable','Milo','Jasper','the guide'}.isdisjoint(roles.values())
    assert [q['id'] for q in quotes]==[q['id'] for q in previous['full_cast']['quotation_fragments']]
    assert ''.join(''.join(u['text'].split()) for u in current['utterances'])==''.join(
        ''.join(u['text'].split()) for u in previous['utterances'])
    assert quotes[0]['turn']==quotes[1]['turn']
    witness = quotes[1]['identity_evidence']
    assert witness==quotes[0]['identity_evidence'] and witness['kind']=='spoken_self_name'
    name = witness['source']
    block = next(b for b in doc.blocks if b.id==name['block'])
    assert block.source[name['start']:name['end']]=='Rhea'
    assert any(u['cast']['speaker']=='narrator' and 'her voice loud and high-pitched' in u['text']
               for u in current['utterances'])
    material = evidence_index(Analysis(doc,{}))[quotes[1]['speaker']]
    assert any(weight==3 and 'her voice loud and high-pitched' in row['source']['text']
               for row,weight in material.values())
    assert not cast['dossiers'][quotes[1]['speaker']]['voice_descriptions']


def test_introduction_context_stays_evidence_for_the_role_without_claiming_narration(tmp_path):
    from audiobook.cast_evidence import evidence_index, introductory_context, packets, ROLE_EVIDENCE_REVISION
    from audiobook.full_cast import Analysis

    source = tmp_path/'arrival.txt'
    source.write_text('The girl had never known her birthplace and could not have been older than twenty.\n\n'
                      '“Stop!” exclaimed the girl, her voice loud and high-pitched. '
                      '“My name is Rhea, and I keep the keys.”\n\n'
                      '“The door is open,” said Rhea.',encoding='utf-8')
    doc = inspect_source(source)
    result = Analysis(doc,{})
    role = next(i for i,r in result.roles.items() if r['label']=='Rhea')
    rows = sorted(evidence_index(result)[role].values(),
                  key=lambda entry:result.block_order[entry[0]['source']['block']])
    index = introductory_context(rows,role,result.block_order)
    assert index==0
    adjacent,weight = rows[index]
    assert weight==0 and not adjacent['speech'] and not adjacent['mentions']
    packet, = [p for p in packets(result,2048,role_evidence_revision=ROLE_EVIDENCE_REVISION) if p['role']==role]
    assert packet['evidence'][0]['source']['text']==adjacent['source']['text']


@pytest.mark.parametrize('prior,gap,expected',[
    ("An undead girl who couldn't have been older than 20 when she had died stood there.",'','death'),
    ("A girl who looked no older than 19 stood beside the window.",'','introduction'),
    ("A girl who looked no older than 19, stood beside the window. Another girl entered.",'',None),
    ("A girl who looked no older than 19, stood beside the window. She walked away.",'',None),
    ("A girl who looked no older than 19 stood beside the window. Someone else stepped forward.",'',None),
    ("The portrait showed a girl who looked no older than 19.",'',None),
    ("A girl who looked no older than 19, stood beside the window. “Wait,” someone said.",'',None),
    ("A girl who looked no older than 19, stood beside the window.",'***\n\n',None),
    ("A girl who looked no older than 19, stood beside the window.",'Someone else took the keys. ',None),
])
def test_adjacent_narrated_age_is_bound_only_to_the_proven_introduction(tmp_path,prior,gap,expected):
    from audiobook import cast_claims, cast_evidence, cast_persona
    from audiobook.full_cast import Analysis

    source = tmp_path/'named.md'
    source.write_text(prior+'\n\n'+gap+'“Wait!” exclaimed the girl, her voice bright. '
                      '“My name is Rhea, and I keep the keys.”',encoding='utf-8')
    doc = inspect_source(source)
    analysis = Analysis(doc,{})
    role = next(role for role,row in analysis.roles.items() if row['label']=='Rhea')
    ledger = {'revision':cast_claims.REVISION,'packets':{},'personas':{}}
    legacy = list(cast_evidence.packets(analysis,2048,role_evidence_revision=1))
    assert all(not row['claims'] for row in cast_claims.accepted(legacy,ledger).values())
    packets = list(cast_evidence.packets(analysis,2048,
                                         role_evidence_revision=cast_evidence.ROLE_EVIDENCE_REVISION))
    claims = cast_claims.accepted(packets,ledger)[role]['claims']
    if expected is None:
        assert not claims
        assert not any('narrated_introduction' in row for packet in packets for row in packet['evidence'])
        return
    observed, = claims.values()
    assert observed['source_observation']['at']==expected
    assert observed['source_observation']['upper_bound']==(20 if expected=='death' else 19)
    if expected=='death':
        assert observed['statement']=='The narrator estimates that Rhea was no older than 20 at death.'
    biography = dict(cast_persona.biographies(cast_claims.accepted(packets,ledger),ledger))[role]
    assert [w['text'] for w in biography['claims'][0]['witnesses']][1:]==['the girl','Rhea']
    plan_result = plan(doc,{'full_cast':{}})
    assert any(unit['cast']['speaker']=='narrator' and 'older than' in unit['text']
               for unit in plan_result['utterances'])


@pytest.mark.parametrize('description,expected',[
    ('A scarred guide held the keys.',None),
    ('A guide who was 24 years old when she died held the keys.','Rhea was 24 years old at death.'),
    ('A guide who looked about 24 years old stood at the door.','Rhea looks about 24 years old at the introduction.'),
    ('A guide who was 24 years old when the king died held the keys.',None),
])
def test_narrated_subject_link_is_independent_of_a_supported_age_claim(tmp_path,description,expected):
    from audiobook import cast_claims, cast_evidence
    from audiobook.full_cast import Analysis

    source = tmp_path/'named.md'
    source.write_text(description+'\n\n“Wait!” exclaimed the guide. '
                      '“My name is Rhea, and I keep the keys.”',encoding='utf-8')
    analysis = Analysis(inspect_source(source),{})
    role = next(role for role,row in analysis.roles.items() if row['label']=='Rhea')
    packet, = [p for p in cast_evidence.packets(analysis,2048,role_evidence_revision=2) if p['role']==role]
    row, = [row for row in packet['evidence'] if 'narrated_introduction' in row]
    linked = row['narrated_introduction']
    source_phrase = row['source']['text'][linked['start']:linked['end']]
    assert 'guide' in source_phrase
    accepted = cast_claims.accepted([packet],{'revision':cast_claims.REVISION,'packets':{}})
    assert [r['statement'] for r in accepted[role]['claims'].values()]==([expected] if expected else [])


def test_continuing_dialogue_crosses_real_text_paragraphs_before_chapter_selection(tmp_path):
    path=tmp_path/'conversation.txt'
    path.write_text('Anna said, “First, the road was empty.\n\n“Then the rain came.”\n\nBen shut the window.')
    document=inspect_source(path)
    result=plan(document,{'full_cast':{}})
    spoken=[(u['text'],u['cast']['label']) for u in result['utterances']]
    assert any('First, the road was empty.' in text and actor=='Anna' for text,actor in spoken)
    assert any('Then the rain came.' in text and actor=='Anna' for text,actor in spoken)
    assert any('Ben shut the window.' in text and actor=='Narrator' for text,actor in spoken)


def test_performed_words_keep_reader_and_borrowed_identity_separate(tmp_path):
    from audiobook.cast_claims import witness_supports_actor
    from audiobook.cast_evidence import packets
    from audiobook.full_cast import Analysis

    source = tmp_path/'letter.md'
    source.write_text(
        '“I will wait,” Ilya said.\n\n'
        'Mara read Ilya’s letter aloud:\n\n'
        '“My name is Ilya. I will return before winter.\n\n'
        '“Leave the lamp lit for me.”\n\n'
        'Mara recited the old sailor’s verse: “The gulls go home when the light goes out.”\n\n'
        '“I have finished,” Mara said.', encoding='utf-8')
    document = inspect_source(source)
    cast = plan(document,{'full_cast':{}})
    single = plan(document)
    assert ' '.join(u['text'] for u in cast['utterances']) == ' '.join(u['text'] for u in single['utterances'])
    by_block = {b.id:b.source for b in document.blocks}
    spoken = [u for u in cast['utterances'] if u['cast'].get('spoken_forms')]
    assert len(spoken)>=3 and all(u['cast']['label']=='Mara' for u in spoken)
    assert {f['kind'] for u in spoken for f in u['cast']['spoken_forms']} == {'spoken_letter','recited_verse'}
    assert all(digest(by_block[w['block']][w['start']:w['end']].encode())==w['sha256']
               for u in spoken for f in u['cast']['spoken_forms'] for w in f['source'])
    assert next(u for u in cast['utterances'] if 'read Ilya’s letter' in u['text'])['cast']['label']=='Narrator'
    assert next(u for u in cast['utterances'] if 'I have finished' in u['text'])['cast']['label']=='Mara'
    assert not cast['full_cast'].get('identity_links')
    analysis = Analysis(document,{})
    role = spoken[0]['cast']['speaker']
    evidence = next(p['evidence'] for p in packets(analysis,8192,role_evidence_revision=3) if p['role']==role)
    for row in evidence:
        text = row['source']['text']
        claims = [mark for mark in row['speech'] if 'My name is Ilya' in text[mark['start']:mark['end']]]
        if claims:
            mark, = claims
            assert mark['basis']=='performed_text'
            proof = [{'evidence':row['id'],'start':mark['start'],'end':mark['end']}]
            for basis in ('self_report','third_party_report','inference'):
                assert not witness_supports_actor({'role':role,'basis':basis},proof,{row['id']:row})
            break
    else:
        pytest.fail('Expected the borrowed statement in the evidence packet.')


def test_wrapped_and_following_readings_keep_the_original_actor(tmp_path):
    path = tmp_path/'printed.txt'
    path.write_text(
        'Charles, to steady them\nfurther, read the enclosure out\nloud: “All is safe.”\n\n'
        '“It came from Ilya,” said Jane, and then read it aloud.\n\n'
        '“Leave the lamp lit.”\n\n“Good,” said Charles.',encoding='utf-8')
    cast = plan(inspect_source(path),{'full_cast':{}})
    spoken = [u for u in cast['utterances'] if u['cast'].get('spoken_forms')]
    assert [(u['text'],u['cast']['label']) for u in spoken] == [
        ('“All is safe.”','Charles'),('“Leave the lamp lit.”','Jane')]
    assert all(u['cast']['label']=='Narrator' for u in cast['utterances']
               if 'out loud' in u['text'] or 'and then read it aloud' in u['text'])
    previous = next(u for u in cast['utterances'] if 'It came from Ilya' in u['text'])
    assert previous['cast']['label']=='Jane' and 'spoken_forms' not in previous['cast']
    assert previous['cast']['source_turns']!=spoken[1]['cast']['source_turns']


@pytest.mark.parametrize(('beat','writer'), [
    ('Avery was seated at the desk, scribbling into his notebook. His concentration was evident.', 'Avery'),
    ('Avery wrote a few lines on foolscap.', 'Avery'),
    ('Avery watched at the desk. Ben wrote a few lines on foolscap.', 'Ben'),
    ('Avery was seated at the desk, watching Ben. Ben was writing furiously.', 'Ben'),
    ('Avery wrote a letter. Ben was writing furiously.', None),
    ('Avery wrote on foolscap while another secretary was writing beside him.', None),
    ('Avery wrote on foolscap. A secretary joined him.', None),
])
def test_reading_back_a_written_line_requires_matching_local_actor(tmp_path,beat,writer):
    from audiobook.full_cast import Analysis

    source = tmp_path/'notes.txt'
    source.write_text(f'{beat} “We arrived at dawn,” he read aloud as he wrote.\n\n'
                      '“The hour is late,” said Avery.\n\n“Let us go,” said Ben.',encoding='utf-8')
    doc = inspect_source(source)
    analysis = Analysis(doc,{})
    fragment = next(q for q in analysis.discovery['quotation_fragments'] if 'spoken_form' in q)
    assert analysis.roles.get(fragment['speaker'],{}).get('label')==writer
    if writer:
        evidence = next(e for e in fragment['candidates'][0]['evidence'] if e['kind']=='writing_subject')
        proof = evidence['source']
        assert analysis.blocks[proof['block']].source[proof['start']:proof['end']].strip().startswith(writer)
        result = plan(doc,{'full_cast':{}})
        assert next(u for u in result['utterances'] if 'We arrived' in u['text'])['cast']['label']==writer
        assert next(u for u in result['utterances'] if 'he read aloud' in u['text'])['cast']['speaker']=='narrator'


@pytest.mark.parametrize('lead', [
    'Mara read Ilya’s letter silently:',
    'If Mara read Ilya’s letter aloud:',
    'Mara did not recite the poem:',
    'Mara imagined that Ilya read the letter aloud:',
    '“You ought to read the letter aloud,” Mara said.',
])
def test_imagined_silent_or_instructed_reading_has_no_performed_speaker(tmp_path, lead):
    path = tmp_path/'passage.txt'
    path.write_text(lead+' “The bells are silent.”',encoding='utf-8')
    cast = plan(inspect_source(path),{'full_cast':{}})
    assert not any(u['cast'].get('spoken_forms') for u in cast['utterances'])
    assert not any('spoken_form' in q for q in cast['full_cast']['quotation_fragments'])


@pytest.mark.parametrize('extension',['txt','md','html','pdf'])
def test_cast_directions_bind_without_a_heading_through_normal_queue(tmp_path,extension):
    from audiobook import performance
    from audiobook.core import writejson

    text='“Stay behind me,” Ben whispered, “until the footsteps pass.”'
    source=tmp_path/('scene.'+extension)
    if extension=='pdf':
        from reportlab.pdfgen import canvas
        pdf=canvas.Canvas(str(source))
        pdf.setFont('Times-Roman',12)
        pdf.drawString(72,700,text)
        pdf.save()
    else:
        source.write_text('<html><body><p>'+text+'</p></body></html>' if extension=='html' else text)
    result=plan(inspect_source(source),{'full_cast':{}})
    assert result['performance']['candidates']==2
    assert not result['performance']['bound']
    runtime,models,archives=performance.pinned_backends()
    store=Store(tmp_path/'state')
    writejson(store.root/'settings.json',{'profile':'cpu-q8','runtime_revision':runtime,
        'runtime_archive_sha256':archives['linux_x86_64'],'model_sha256':models['cpu-q8'],
        'settings':{'device':'cpu'}})
    created=create(store,source,voice='cast:james-burke',policy={'full_cast':{}})
    job=store.get(created['job'])
    assert job['plan']['performance']['bound'] and job['plan']['performance']['active']==2
    quotes=[u for u in job['plan']['utterances'] if u['cast']['speaker']!='narrator']
    assert len(quotes)==2
    for unit in quotes:
        assert unit['performance_state']=='automatic'
        text,options=performance.request(unit)
        assert text==unit['text']
        assert options['instruction']==(
            'Whisper the entire line in a close, breathy, almost unvoiced whisper. '
            'Keep the character and every word clear.'
        )
    narrator=next(u for u in job['plan']['utterances'] if u['cast']['speaker']=='narrator')
    assert 'performance' not in narrator


def test_source_turn_identity_survives_normalized_reading_and_request_splitting(tmp_path):
    text='“There are 57 gates,” Ben whispered.'
    document=Document('The gates','text','snapshot',[Block('line',text,{})])
    first=plan(document,{'full_cast':{}})
    second=plan(document,{'full_cast':{}},aliases={'gates':'doors'})
    one=next(u for u in first['utterances'] if u['cast']['speaker']!='narrator')
    two=next(u for u in second['utterances'] if u['cast']['speaker']!='narrator')
    assert one['text']!=two['text'] and one['cast']['source_turns']==two['cast']['source_turns']
    assert len(one['cast']['source_turns'])==1
    raw_turn,=first['full_cast']['quotation_fragments']
    assert raw_turn['id']==one['cast']['source_turns'][0]
    part,=raw_turn['parts']
    assert text[part['start']:part['end']]=='“There are 57 gates,”'
    source=tmp_path/'continuing.txt'
    source.write_text('Anna said, “First, the road was empty.\n\n“Then the rain came.”')
    continued=plan(inspect_source(source),{'full_cast':{}})
    quotes=[u for u in continued['utterances'] if u['cast']['speaker']!='narrator']
    assert len(quotes)>=2 and len({turn for u in quotes for turn in u['cast']['source_turns']})==1


def test_actor_can_use_narrator_voice_without_losing_identity_on_repair(tmp_path):
    source=tmp_path/'scene.txt'
    source.write_text('“Yes,” Ada said, “there is still time.”')
    discovered=plan(inspect_source(source),{'full_cast':{}})
    role=next(r['id'] for r in discovered['full_cast']['roles'] if r['label']=='Ada')
    assert len(discovered['full_cast']['mentions'])==1
    store=Store(tmp_path/'state')
    created=create(store,source,voice='cast:james-burke',policy={'full_cast':{'roles':{role:'narrator'}}})
    job=store.get(created['job'])
    actor=next(u for u in job['plan']['utterances'] if u['cast']['speaker']==role)
    assert effective_voice(job,actor)==job['voice']
    assert actor['cast']['label']=='Ada' and actor['cast']['speaker']!='narrator'
    repair(store,job['id'],voice='cast:garak',expect_revision=1)
    updated=store.get(job['id'])
    actor=next(u for u in updated['plan']['utterances'] if u['cast']['speaker']==role)
    assert effective_voice(updated,actor)==updated['voice']!=job['voice']
    assert updated['cast_voices'][role]==updated['voice']


def test_discovery_preserves_explicit_voice_label_and_brief_for_automatic_roles(tmp_path):
    source=tmp_path/'scene.txt'
    source.write_text('“Stay,” Ada said.\n\n“Why?” Ben asked.')
    discovered=plan(inspect_source(source),{'full_cast':{}})
    roles={role['label']:role['id'] for role in discovered['full_cast']['roles']}
    config={'roles':{roles['Ada']:{'label':'The guide','voice':'cast:sylvanas','brief':'Patient and decisive.'},
                     roles['Ben']:'cast:garak'}}
    store=Store(tmp_path/'state')
    job=store.get(create(store,source,voice='cast:james-burke',policy={'full_cast':config})['job'])
    guide=next(role for role in job['plan']['full_cast']['roles'] if role['id']==roles['Ada'])
    assert guide['label']=='The guide' and guide['brief']=='Patient and decisive.' and 'Ada' in guide['aliases']
    assert job['cast_voices'][roles['Ada']]['character']=='sylvanas'
    assert job['cast_voices'][roles['Ben']]['character']=='garak'
    before={u['id']:clip_key(u,job) for u in job['plan']['utterances']}
    config['roles'][roles['Ada']]['voice']='cast:cave-johnson'
    repair(store,job['id'],cast_policy=config,expect_revision=1)
    revised=store.get(job['id'])
    changed={u['id'] for u in revised['plan']['utterances'] if clip_key(u,revised)!=before[u['id']]}
    assert changed=={u['id'] for u in job['plan']['utterances'] if u['cast']['speaker']==roles['Ada']}


def test_interrupted_turn_groups_quotes_without_stealing_the_reporting_words():
    source='“Stay here,” Ada said, “until it is safe.” “Then leave,” Ada said.'
    result=plan(Document('The gate','text','snapshot',[Block('line',source,{})]),{'full_cast':{}})
    fragments=result['full_cast']['quotation_fragments']
    turns=result['full_cast']['dialogue_turns']
    assert len(fragments)==3 and len(turns)==2
    assert fragments[0]['turn']==fragments[1]['turn']!=fragments[2]['turn']
    assert len({fragment['id'] for fragment in fragments})==3
    quotes=[u for u in result['utterances'] if u['cast']['speaker']!='narrator']
    assert len(quotes)==2  # Consecutive speech by the same actor stays together.
    assert quotes[0]['cast']['source_turns']==[fragments[0]['turn']]
    assert quotes[1]['cast']['source_turns']==[fragments[1]['turn'],fragments[2]['turn']]
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if 'Ada said' in u['text'])
    assert ' '.join(u['text'] for u in result['utterances'])==source


def test_glyph_mismatch_in_reported_multi_paragraph_speech_keeps_the_printed_speaker():
    paragraphs = ['"Of course," said Mara, the tall witness. "The offer has conditions.',
                  '"Here is the second part.”','The clerk wrote it down.']
    doc = Document('The offer','text','edition',[Block(str(i),line,{}) for i,line in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    first, continued = result['full_cast']['quotation_fragments']
    assert first['speaker'] == continued['speaker']
    assert continued['continued'] and continued['basis']=='verified_cast_report'
    assert any(u['cast']['label']=='Mara' and 'second part' in u['text'] for u in result['utterances'])
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if 'clerk' in u['text'])


def test_cli_exports_an_editable_cast_recipe_and_a_working_guarded_action(tmp_path,capsys):
    import shlex
    from audiobook.core import loadjson

    source=tmp_path/'scene.txt'
    source.write_text('“Stay,” Ada said.\n\n“Why?” Ben asked.')
    store=Store(tmp_path/'state')
    job=store.get(create(store,source,voice='cast:james-burke',policy={'full_cast':{}})['job'])
    argv=['--home',str(store.root),'cast','export',job['id']]
    assert main(argv)==0
    recipe=json.loads(capsys.readouterr().out)
    assert recipe['source_sha256']==job['document']['source_sha256']
    assert len(recipe['roles'])==2 and 'narrator' not in recipe['roles']
    target=tmp_path/'cast choices.json'
    assert main([*argv,'--output',str(target)])==0
    confirmation=json.loads(capsys.readouterr().out)
    assert loadjson(target)==recipe
    action=shlex.split(confirmation['action'])
    start=action.index('--home')
    assert action[start:]==['--home',str(store.root),'repair',job['id'],'--cast-file',str(target),
                             '--expect-revision','1']
    # Re-import exactly what the user exported through the printed command.
    assert main(action[start:])==0
    assert capsys.readouterr().out.startswith(job['id']+' · queued')
    current=store.get(job['id'])
    assert current['revision']==2
    assert [clip_key(u,current) for u in current['plan']['utterances']]==[
        clip_key(u,job) for u in job['plan']['utterances']]
    saved=target.read_bytes()
    assert main([*argv,'--output',str(target),'--json'])==2
    assert json.loads(capsys.readouterr().out)['error']['code']=='cast_export_exists'
    assert target.read_bytes()==saved


def test_verified_named_species_is_recoverable_from_the_fresh_dossier():
    from audiobook import cast_actor, cast_claims, cast_evidence, cast_persona
    from audiobook.full_cast import Analysis

    lines = [
        'Lin had an orc as a tutor.',
        '“Lin was a siren,” said Bram.',
        'Lin was a banshee in the play.',
        'Bram was a tall orc.',
        '“Come back,” said Bram.',
        '“I am waiting,” said Lin.',
    ]
    doc = Document('Door','text','edition',[Block(str(i),text,{}) for i,text in enumerate(lines)])
    analysis = Analysis(doc,{})
    roles = {row['label']:row['id'] for row in analysis.roles.values()}
    prior = list(cast_evidence.packets(analysis,2048,role_evidence_revision=7))
    current = list(cast_evidence.packets(analysis,2048,role_evidence_revision=8))
    assert [row for row in prior if row['role']==roles['Lin']]==[
        row for row in current if row['role']==roles['Lin']]
    ledger = {'packets':{},'personas':{}}
    bios = dict(cast_persona.biographies(cast_claims.accepted(current,ledger),ledger))
    bram,_ = cast_actor.project(analysis.roles[roles['Bram']],bios[roles['Bram']])
    lin,_ = cast_actor.project(analysis.roles[roles['Lin']],bios[roles['Lin']])
    assert 'body' not in lin
    assert bram['body']['name']=='orc'
    proof, = [claim for claim in bios[roles['Bram']]['claims']
              if claim['id'] in bram['body']['sources']]
    assert proof['source_observation']=={'body':'orc'}
    assert proof['witnesses'][0]['text']=='Bram was a tall orc'


@pytest.mark.parametrize(('paragraphs','expected'), [
    (['"You are safe," he assured her. "My name is Rowan."'], True),
    (['"I will help," she reassured him. "My name is Rowan."'], True),
    (['"You are safe," he assured her.', '"My name is Rowan."'], False),
    (['"You are safe," he assured her. She stepped forward. "My name is Rowan."'], False),
    (['"You are safe," he assured her. "Yes. My name is Rowan."'], False),
])
def test_an_immediate_self_introduction_can_name_the_reassuring_speaker(paragraphs, expected):
    document = Document('A meeting','text','edition',[
        Block(str(index), text, {}) for index,text in enumerate(paragraphs)
    ])
    prior = plan(document,{'full_cast':True},rule_revision='faithful-206')
    current = plan(document,{'full_cast':True})
    quotes = current['full_cast']['quotation_fragments']
    assert [quote['parts'] for quote in quotes] == [
        quote['parts'] for quote in prior['full_cast']['quotation_fragments']]
    assert ' '.join(unit['text'] for unit in current['utterances']) == ' '.join(paragraphs)
    if expected:
        from audiobook.cast_analysis import targets
        from audiobook.dialogue_identity import for_rules
        from audiobook.full_cast import Analysis
        from audiobook.planner import RULES

        speaker = next(role['id'] for role in current['full_cast']['roles'] if role['label']=='Rowan')
        assert all(quote['speaker']==speaker and quote['basis']=='self_introduction' for quote in quotes)
        assert quotes[0]['identity_evidence']==quotes[1]['identity_evidence']
        reporting, = [unit for unit in current['utterances'] if 'assured' in unit['text']]
        assert reporting['cast']['speaker']=='narrator'
        analysis = Analysis(document,{},shared_speech=True,identity_revision=for_rules(RULES))
        assert {quote['id'] for quote in quotes}.isdisjoint(row['id'] for row in targets(analysis))
    else:
        assert all(quote.get('basis')!='self_introduction' for quote in quotes)


@pytest.mark.parametrize(('acknowledgement','expected'), [
    ('All right, Mira,','Mira'),
    ('All right, Leda,', None),
])
def test_confirmed_one_word_name_answer_has_its_own_speaker(acknowledgement, expected):
    lines = [
        '“What’s your name?”',
        '“Mira,” she said.',
        'He considered the answer.',
        f'“{acknowledgement}” he replied.',
        '“We should leave,” said Mira.',
    ]
    document = Document('A meeting','text','name-answer',[
        Block(str(index), text, {}) for index,text in enumerate(lines)
    ])
    cast = plan(document,{'full_cast':True})['full_cast']
    names = {role['id']:role['label'] for role in cast['roles']}
    answer, = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='1']
    assert names.get(answer['speaker'])==expected
    if expected:
        assert answer['basis']=='verified_cast_report'
        assert {part['block'] for part in answer['attribution_witness']['parts']}=={'0','1','3'}


@pytest.mark.parametrize(('question','expected'), [
    ('Did Lena send you?','Rowan'),
    ('Did Mira send you?',None),
])
def test_named_reaction_can_own_an_answer_to_the_immediately_preceding_question(question, expected):
    lines = [
        f'“{question}”',
        'Lena? Rowan frowned; he had never heard that name. “No. I came alone.”',
        '“Keep going,” said Rowan.',
    ]
    document = Document('A meeting','text','named-reaction-answer',[
        Block(str(index), text, {}) for index,text in enumerate(lines)
    ])
    cast = plan(document,{'full_cast':True})['full_cast']
    names = {role['id']:role['label'] for role in cast['roles']}
    answer, = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='1']
    assert names.get(answer['speaker'])==expected
    if expected:
        assert answer['basis']=='verified_cast_report'


@pytest.mark.parametrize(('restatement','expected'), [
    ('“Your parcel. What did you bring?”', 'Rowan'),
    ('“Your parcel. Where did you get it?”', None),
    ('“What did you bring?”', None),
    ('Mira stepped between them. “Your parcel. What did you bring?”', None),
    ('“Your parcel. What did you bring?” asked Mira.', None),
])
def test_named_listener_answers_a_corroborated_restatement(restatement, expected):
    lines = (
        '"What did you bring?" asked Ada.',
        'Rowan frowned. “What?”',
        restatement,
        '"It is a spare key. I put it here for you.”',
        '“Walk this way,” said Rowan.',
    )
    document = Document('A question','text','clarified-question',[
        Block(str(index),text,{}) for index,text in enumerate(lines)
    ])
    older = plan(document,{'full_cast':True},rule_revision='faithful-211')
    result = plan(document,{'full_cast':True})
    reading, = [row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='3']
    previous, = [row for row in older['full_cast']['quotation_fragments'] if row['id']==reading['id']]
    assert previous['speaker'] is None
    labels = {role['id']:role['label'] for role in result['full_cast']['roles']}
    assert labels.get(reading['speaker']) == expected
    if expected:
        assert reading['basis']=='verified_cast_report'
        assert [part['visible_sha256'] for part in reading['attribution_witness']['parts']]==[
            digest(line.encode()) for line in lines[:4]]
        assert any(row['text']==lines[3] and row['cast']['label']==expected for row in result['utterances'])


def test_reversed_cutoff_before_narrated_restart_preserves_later_ownership():
    paragraphs = (
        '"I was going to say—“',
        'Elsa leaned against the window. "Ow—"',
        '"Take your time," said Marco.',
        'He sighed.',
        '"I am fine," said Elsa.',
    )
    document = Document('Restart', 'epub', 'a'*64, [
        Block(str(i), text, {'format':'epub', 'occurrence':1}) for i, text in enumerate(paragraphs)
    ])
    result = plan(document, {'full_cast':{}})
    quotes = result['full_cast']['quotation_fragments']
    assert [[part['block'] for part in row['parts']] for row in quotes] == [['0'],['1'],['2'],['4']]
    assert quotes[0]['mixed_delimiters']
    owners = {
        (part['block'], u['cast']['label'])
        for u in result['utterances'] for part in u['cast'].get('reading_parts', ())
    }
    assert ('2', 'Marco') in owners
    assert ('4', 'Elsa') in owners
    assert {owner for block,owner in owners if block=='3'} == {'Narrator'}


@pytest.mark.parametrize(('source','expected'), [
    ('Mina piped up. "I saw the lantern.”', 'Mina'),
    ('After Mina piped up, “The Lantern” remained the title of the story.', None),
])
def test_named_interjection_owns_only_the_attached_speech(source, expected):
    document = Document('Lantern', 'text', 'lantern', [Block('body', source, {})])
    before = plan(document, {'full_cast':{}}, rule_revision='faithful-210')
    result = plan(document, {'full_cast':{}})
    previous, = before['full_cast']['quotation_fragments']
    quote, = result['full_cast']['quotation_fragments']
    assert previous['speaker'] is None
    names = {role['id']:role['label'] for role in result['full_cast']['roles']}
    assert names.get(quote['speaker']) == expected
    assert [u['cast']['label'] for u in result['utterances']] == (
        ['Narrator', expected] if expected else ['Narrator'])


def test_narrated_reaction_after_cutoff_keeps_later_reporting_tags_local():
    paragraphs = (
        '“It was a joke,” laughed Bram. “We were just—" He got too carried away; he saw her face. “I’m sorry.”',
        'Ada shook her head.',
        '"Do you mean it?" said Ada.',
        '"I do," said Bram.',
    )
    document = Document('Apology','text','apology',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)
    ])
    result = plan(document, {'full_cast':{}})
    quotes = result['full_cast']['quotation_fragments']
    assert [[p['block'] for p in q['parts']] for q in quotes] == [['0'],['0'],['0'],['2'],['3']]
    assert quotes[1]['mixed_delimiters']
    assert 'carried away' not in paragraphs[0][quotes[1]['parts'][0]['start']:quotes[1]['parts'][0]['end']]
    assert any(u['cast']['label']=='Bram' and 'It was a joke' in u['text'] for u in result['utterances'])
    assert any(u['cast']['label']=='Narrator' and 'carried away' in u['text'] for u in result['utterances'])
    assert any(u['cast']['label']=='Ada' and 'Do you mean it?' in u['text'] for u in result['utterances'])


def test_reversed_cutoff_does_not_swallow_the_next_explicit_speaker():
    paragraphs = (
        '"How lucky you came,” gushed Ada. "We could use your help. I—“',
        '"Hold on," said Bram. He waited. "We can do this ourselves."',
    )
    document = Document('Help','text','help',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)
    ])
    result = plan(document, {'full_cast':{}})
    quotes = result['full_cast']['quotation_fragments']
    assert [[p['block'] for p in q['parts']] for q in quotes] == [['0'],['0'],['1'],['1']]
    assert [q['mixed_delimiters'] for q in quotes] == [True, True, False, False]
    assert any(u['cast']['label']=='Ada' and 'How lucky' in u['text'] for u in result['utterances'])
    assert any(u['cast']['label']=='Bram' and 'Hold on' in u['text'] for u in result['utterances'])


@pytest.mark.parametrize(('source','expected'), [
    ('"I suppose so," said Bram, forcing a nervous laugh. "Are we done here?”', 'Bram'),
    ('"I suppose so," said Bram, forcing a nervous laugh. Ada interrupted. "Are we done here?”', None),
    ('“We were there,” laughed Bram. “I told him to—" He got too carried away; he saw her face. '
     '“No, no, that’s not what I meant. Let me explain.”', 'Bram'),
    ('“We were there,” laughed Bram. “I told him to—" He got too carried away; he saw her face. '
     '“Are you telling the truth?”', None),
])
def test_vocal_reactions_resume_only_the_source_supported_turn(source, expected):
    doc = Document('Reaction','text','reaction',[Block('action',source,{})])
    result = plan(doc,{'full_cast':True})
    reply = result['full_cast']['quotation_fragments'][-1]
    if expected:
        roles = {row['id']:row['label'] for row in result['full_cast']['roles']}
        assert roles[reply['speaker']]==expected
        assert reply['basis']=='verified_cast_report'
        assert [part['visible_sha256'] for part in reply['attribution_witness']['parts']]==[digest(source.encode())]
        assert all(row['cast']['label']=='Narrator' for row in result['utterances']
                   if 'laugh.' in row['text'] or 'got too carried away' in row['text'])
    else:
        assert reply.get('basis')!='verified_cast_report'


@pytest.mark.parametrize(('recollection','expected'), [
    ('They had met several winters earlier.', 'Mara'),
    ('They had met several winters earlier. Then Ada entered.', None),
])
def test_named_reveal_grounds_a_pronoun_tagged_gasp_and_following_reply(recollection, expected):
    lines = (
        '“I found it,” said Leo.',
        f'It was his ex-girlfriend Mara. Bright, restless Mara. {recollection}',
        '"Leo?" She gasped. "You found it."',
        '“I am glad,” said Mara.',
        '“Come in,” said Ada.',
    )
    doc = Document('Arrival','text','arrival',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    result = plan(doc,{'full_cast':True})
    roles = {row['id']:row['label'] for row in result['full_cast']['roles']}
    replies = [row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='2']
    assert len(replies)==2
    if expected:
        assert [roles[row['speaker']] for row in replies]==[expected,expected]
        assert replies[1]['basis']=='verified_cast_report'
        assert [part['visible_sha256'] for part in replies[1]['attribution_witness']['parts']]==[
            digest(line.encode()) for line in lines[1:3]]
        assert next(row for row in result['utterances'] if row['text']=='She gasped.')['cast']['label']=='Narrator'
    else:
        assert not any(row.get('basis')=='verified_cast_report' for row in replies)


def test_adverb_after_named_tag_closes_mixed_quote_before_a_new_question():
    lines = (
        '"The key is here,” said Rowan quietly.',
        '“How did you find it?”',
        'Sasha cleaned her glasses.',
    )
    doc = Document('A key','text','a-key',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    result = plan(doc,{'full_cast':True})
    answer,question = result['full_cast']['quotation_fragments']
    assert answer['parts']==[{'block':'0','start':0,'end':lines[0].index('”')+1}]
    assert answer['basis']=='explicit_reporting_clause' and answer['mixed_delimiters']
    assert question['parts']==[{'block':'1','start':0,'end':len(lines[1])}]
    assert any(u['cast']['label']=='Rowan' and u['text']=='"The key is here,”' for u in result['utterances'])
    assert any(u['cast']['label']=='Narrator' and 'said Rowan quietly' in u['text'] for u in result['utterances'])
    older = plan(doc,{'full_cast':True},rule_revision='faithful-213')
    assert answer['id'] not in {row['id'] for row in older['full_cast']['quotation_fragments']}


def test_quoted_fragment_inside_reported_prose_keeps_the_narrator():
    from audiobook import cast_analysis
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    source = 'Ruth said he ‘looked lost’. “Come inside,” said Ruth.'
    doc = Document('Looked lost','text','looked-lost',[Block('body',source,{})])
    result = plan(doc,{'full_cast':True})
    cited,direct = result['full_cast']['quotation_fragments']
    assert cited['speaker'] is None and cited['narrative_use']['kind']=='reported_phrase'
    assert direct['basis']=='explicit_reporting_clause'
    assert [(row['text'],row['cast']['label']) for row in result['utterances']]==[
        ('Ruth said he ‘looked lost’.','Narrator'),('“Come inside,”','Ruth'),('said Ruth.','Narrator')]
    analysis = Analysis(doc,{},shared_speech=True,identity_revision=for_rules(result['rule_revision']))
    assert cited['id'] not in {row['id'] for row in cast_analysis.targets(analysis)}


@pytest.mark.parametrize('case',['afterthought','proverb','different_subject','reported_aloud','double_quotes'])
def test_a_recalled_saying_stays_with_the_surrounding_reflection(case):
    from audiobook import cast_analysis
    from audiobook.core import key
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    saying = '‘The road is shorter with good company,’'
    if case=='double_quotes':
        saying = '“The road is shorter with good company,”'
    tail = {
        'afterthought':'and so on. She still hoped the others would come.',
        'proverb':'as the proverb goes. She hoped the others would come.',
        'different_subject':'and so on. He still hoped the others would come.',
        'reported_aloud':'said Lena. She still hoped the others would come.',
        'double_quotes':'and so on. She still hoped the others would come.',
    }[case]
    source = f'She was not unduly worried about the journey. {saying} {tail}'
    doc = Document('The road','text','recalled-saying',[Block('body',source,{})])
    config = {'roles':{'lena':{'label':'Lena'}}}
    result = plan(doc,{'full_cast':config})
    cited, = result['full_cast']['quotation_fragments']
    if case=='reported_aloud':
        assert cited['speaker']=='lena' and cited['basis']=='explicit_reporting_clause'
    elif case in ('afterthought','proverb'):
        use = cited['narrative_use']
        assert cited['speaker'] is None and use['kind']=='recalled_saying'
        assert saying in source[use['source']['start']:use['source']['end']]
        before = Analysis(doc,config,shared_speech=True,identity_revision=for_rules('faithful-252'))
        target, = cast_analysis.targets(before)
        assert target['id']==cited['id']
        proof = {'block':'body','start':0,'end':len(source),'visible_sha256':digest(source.encode())}
        receipt = {'revision':cast_analysis.REVISION,'profile':None,'source_sha256':doc.source_sha256,
                   'decisions':{target['id']:{'parts':target['proof'],'speaker':'lena','request_sha256':'saying'}},
                   'oversized':[],'runs':[{'request_sha256':'saying','targets':[target['id']],'source':[proof]}]}
        policy = {'full_cast':{**config,'analysis':{**receipt,'sha256':key(receipt)}}}
        assert plan(doc,policy,rule_revision='faithful-252')['full_cast']['quotation_fragments'][0]['speaker']=='lena'
        replay = plan(doc,policy)
        assert replay['full_cast']['quotation_fragments'][0]['narrative_use']==use
        assert replay['full_cast']['analysis']['stale']==[target['id']]
        assert [u['cast']['speaker'] for u in replay['utterances'] if saying in u['text']]==['narrator']
    else:
        assert 'narrative_use' not in cited


@pytest.mark.parametrize('action',['Dara giggled.','Dara chuckled.','Dara giggled. Milo came in.'])
def test_a_named_laugh_can_anchor_the_speakers_following_remarks(action):
    source = f'{action} "Good news," she said. "We can leave the gate open!"'
    doc = Document('The gate','text','laugh-before-remarks',[Block('body',source,{})])
    config = {'roles':{'dara':{'label':'Dara'},'milo':{'label':'Milo'}}}
    result = plan(doc,{'full_cast':config})
    lead,tail = result['full_cast']['quotation_fragments']
    if action.endswith('Milo came in.'):
        assert 'attribution_witness' not in lead
    else:
        assert lead['speaker']==tail['speaker']=='dara'
        assert lead['basis']==tail['basis']=='cast_exchange'
        witness = lead['attribution_witness']['parts'][0]
        assert source[witness['start']:witness['end']].strip()==action
        assert [u['cast']['speaker'] for u in result['utterances'] if 'she said.' in u['text']]==['narrator']


@pytest.mark.parametrize(('greeting','bridge','other','expected'), [
    ('Sonia','Sonia had a fair point.','Mira','Bram'),
    ('Soni','Sonia had a fair point.','Mira','Bram'),
    ('Mira','Sonia had a fair point.','Mira',None),
    ('Soni','Sonia had a fair point.','Sonika',None),
    ('Sonia','Sonia looked at Mira, who then spoke.','Mira',None),
])
def test_reciprocal_addresses_ground_a_reply_after_named_laughter(greeting, bridge, other, expected):
    lines = (
        f'“I will wait here,” said {other}.',
        '“Wait a moment,” said Sonia.',
        '“You should leave,” said Bram.',
        'Sonia frowned. "You invited me, Bram! You know why I came.”',
        bridge,
        f'Bram laughed nervously. "Hey {greeting}, I can explain."',
    )
    doc = Document('An invitation','text','an-invitation',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    result = plan(doc,{'full_cast':True})
    answer, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='5']
    if expected:
        roles = {row['id']:row['label'] for row in result['full_cast']['roles']}
        assert roles[answer['speaker']]==expected and answer['basis']=='verified_cast_report'
        assert [part['visible_sha256'] for part in answer['attribution_witness']['parts']]==[
            digest(line.encode()) for line in lines[3:]]
        assert next(row for row in result['utterances'] if row['text']=='Bram laughed nervously.')['cast']['label']=='Narrator'
    else:
        assert answer.get('basis')!='verified_cast_report'


@pytest.mark.parametrize(('address','expected'), [('boss','Ellis'),('captain',None)])
def test_tagged_summons_and_repeated_address_identify_the_reply(address, expected):
    lines = (
        '“I am listening,” said Bram.',
        '"Boss...?" said Ellis hesitantly.',
        'Bram whirled on him so fast that his coat swayed. "What do you want?"',
        f'"We need more rope, {address}.”',
    )
    doc = Document('Rope','text','summons',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    result = plan(doc,{'full_cast':True})
    quote, = [f for f in result['full_cast']['quotation_fragments'] if f['parts'][0]['block']=='3']
    if expected:
        roles = {r['id']:r['label'] for r in result['full_cast']['roles']}
        assert roles[quote['speaker']]==expected and quote['basis']=='verified_cast_report'
        assert [p['block'] for p in quote['attribution_witness']['parts']]==['1','2','3']
    else:
        assert quote.get('basis')!='verified_cast_report'


@pytest.mark.parametrize('alternate',['Or Ellis saying they should close the windows;',
                                     'Or Ellis closing the windows;'])
def test_recalled_speech_uses_printed_reports_and_keeps_a_missing_role_open(alternate):
    recalled = ('First, it was Rowan questioning his plan—“Could we wait?” '+alternate+
                ' “Is it getting cold?” Bram had had enough by then. He’d exploded—“I want this finished!”')
    lines = ('“I am here,” said Bram.','“Hello,” said Ellis.',recalled)
    doc = Document('Memory','text','recalled-speech',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    result = plan(doc,{'full_cast':True})
    earlier,middle,last = [f for f in result['full_cast']['quotation_fragments'] if f['parts'][0]['block']=='2']
    assert earlier['speaker'] is None
    if 'saying' in alternate:
        roles = {r['id']:r['label'] for r in result['full_cast']['roles']}
        assert [roles[f['speaker']] for f in (middle,last)]==['Ellis','Bram']
        assert all(f['basis']=='verified_cast_report' for f in (middle,last))
    else:
        assert not any(f.get('basis')=='verified_cast_report' for f in (middle,last))


@pytest.mark.parametrize('confirmed',['Ellis','Milo'])
def test_returning_callers_report_and_repeat_preserve_the_two_actors(confirmed):
    lines = (
        '“I will wait here,” said Bram.',
        'He looked up. Ellis came back, looking worried. "Uh, Boss?" he mumbled. “I think you should read it.”',
        'Bram stared at him. “Say that again.”',
        f'“…Uh,” said {confirmed}. “It’s just—the report—”',
        '“Another report,” he breathed. He was beginning to wonder.',
    )
    doc = Document('Report','text','returning-exchange',[Block(str(i),line,{}) for i,line in enumerate(lines)])
    result = plan(doc,{'full_cast':True})
    recovered = [row for row in result['full_cast']['quotation_fragments'] if row.get('basis')=='verified_cast_report']
    if confirmed=='Ellis':
        roles = {r['id']:r['label'] for r in result['full_cast']['roles']}
        assert [(r['parts'][0]['block'],roles[r['speaker']]) for r in recovered]==[
            ('1','Ellis'),('1','Ellis'),('2','Bram'),('4','Bram')]
        assert all([part['block'] for part in r['attribution_witness']['parts']]==['1','2','3','4']
                   for r in recovered)
    else:
        assert not recovered


@pytest.mark.parametrize('tag,expected', [('', 'Felix'), (' said Tamar.', 'Tamar')])
def test_named_split_report_tolerates_a_mixed_closing_mark(tag,expected):
    source = '"Leave the lamp," Felix snapped. "I can see from here!”'+tag
    document = Document('Lamp','text','split-report',[Block('p',source,{})])
    full_cast = plan(document,{'full_cast':True})['full_cast']
    labels = {role['id']:role['label'] for role in full_cast['roles']}
    fragments = full_cast['quotation_fragments']
    assert [labels[quote['speaker']] for quote in fragments]==['Felix',expected]
    assert fragments[1]['mixed_delimiters']


@pytest.mark.parametrize('tag,tail,expected', [
    ('Mina gasped,',' She pointed past the pier.','Mina'),
    ('she gasped,',' She pointed past the pier.','Narrator'),
    ('Mina gasped.',' said Felix.','Felix'),
])
def test_mixed_closing_before_a_speech_tag_cannot_capture_later_paragraphs(tag,tail,expected):
    paragraphs = (
        f'"Here,” {tag} "The boat is this way!"{tail}',
        'The watchers waited. Nobody moved.',
        '"I see it," said Felix.',
    )
    doc = Document('Quay','text','mixed-opening-report',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)
    ])
    result = plan(doc,{'full_cast':True})
    quotes = result['full_cast']['quotation_fragments']
    assert len(quotes)==3 and all(len(q['parts'])==1 for q in quotes)
    expected_texts = ['"Here,”','"The boat is this way!"','"I see it,"']
    assert [paragraphs[int(part['block'])][part['start']:part['end']]
            for quote in quotes for part in quote['parts']]==expected_texts
    assert [q['mixed_delimiters'] for q in quotes]==[True,False,False]
    reads = [(row['text'],row['cast']['label']) for row in result['utterances']]
    assert ('"I see it,"','Felix') in reads
    assert ('The watchers waited. Nobody moved.','Narrator') in reads
    assert all(owner==expected for text,owner in reads if 'The boat is this way!' in text)
    if expected=='Mina':
        assert ('Mina gasped,','Narrator') in reads
        assert ('She pointed past the pier.','Narrator') in reads


@pytest.mark.parametrize('intro,continuation,tag,expected', [
    ('Next came Amira, a doctor who knew Max.',
     'At the hospital, she was calm. She spoke softly, but she had steady hands.', 'she promised', 'Amira'),
    ('Then came Oren, a sailor.', 'He seemed nervous.', 'he said', 'Oren'),
    ('There was Robin, a nurse.', 'Mira came forward. She seemed relieved.', 'she vowed', None),
    ('Then came Oren, a sailor.', 'She was ready.', 'he said', None),
    ('Next came Amira, a doctor.', 'She was nervous, but Lidia opened the door.', 'she promised', None),
])
def test_narrated_introduction_can_register_a_new_speaker(intro,continuation,tag,expected):
    source = f'{intro} {continuation} “I will keep watch,” {tag}. The hall fell quiet.'
    doc = Document('Watch','text','introduced-speaker',[Block('p',source,{})])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    fragment, = cast['quotation_fragments']
    assert labels.get(fragment['speaker'])==expected
    if expected:
        assert source[fragment['mention']['start']:fragment['mention']['end']]==expected
        part, = fragment['attribution_witness']['parts']
        assert part['visible_sha256']==digest(source[part['start']:part['end']].encode())
        assert [(row['text'],row['cast']['label']) for row in result['utterances']]==[
            (f'{intro} {continuation}','Narrator'),('“I will keep watch,”',expected),
            (f'{tag}. The hall fell quiet.','Narrator')]
    else:
        assert set(labels.values())=={'Narrator'}


@pytest.mark.parametrize('closing,second_report,continuation',[
    ('”','','Nita'),
    ('"','','Nita'),
    ('"',' said Aria.','Aria'),
])
def test_mixed_quotes_keep_the_reporting_clause_and_following_paragraph_with_the_narrator(
        closing,second_report,continuation):
    first = '"Look,” Nita told her friend. “I saw it!'+closing+second_report
    paragraphs = (first,'The room fell silent.','"Wait," said Gale.')
    document = Document('Light','text',digest(first.encode()),[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(document,{'full_cast':{}})
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert [labels[q['speaker']] for q in cast['quotation_fragments']]==['Nita',continuation,'Gale']
    assert [[part['block'] for part in q['parts']] for q in cast['quotation_fragments']]==[['0'],['0'],['2']]
    reads = [(u['text'],u['cast']['label']) for u in result['utterances']]
    assert ('"Look,”','Nita') in reads
    assert ('Nita told her friend.','Narrator') in reads
    assert ('“I saw it!'+closing,continuation) in reads
    assert ('The room fell silent.','Narrator') in reads
    assert ('"Wait,"','Gale') in reads


@pytest.mark.parametrize('tag',['Mira announced.','Mira announced quietly.','announced Mira.'])
def test_mixed_announcement_keeps_the_next_speaker_and_both_reports_separate(tag):
    paragraphs = (
        f'"Everyone,” {tag} “The ferry leaves at ten.”',
        '"What about the fog?" someone asked softly. It was Nita. She leaned across the rail.',
    )
    doc = Document('Harbor','text','announcement-then-introduced-speaker',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    roles = {role['id']:role['label'] for role in result['full_cast']['roles']}
    lead,resumption,answer = result['full_cast']['quotation_fragments']
    assert [roles[row['speaker']] for row in (lead,resumption,answer)]==['Mira','Mira','Nita']
    assert [[p['block'] for p in row['parts']] for row in (lead,resumption,answer)]==[['0'],['0'],['1']]
    mention = answer['mention']
    assert paragraphs[1][mention['start']:mention['end']]=='Nita'
    assert [(row['text'],row['cast']['label']) for row in result['utterances']]==[
        ('"Everyone,”','Mira'),(tag,'Narrator'),('“The ferry leaves at ten.”','Mira'),
        ('"What about the fog?"','Nita'),('someone asked softly. It was Nita. She leaned across the rail.','Narrator'),
    ]


@pytest.mark.parametrize('paragraphs,expected',[
    (('"Where is the ferry?" somebody asked. It was late.',), {'Narrator'}),
    (('"Where is the ferry?" somebody asked. It was Tuesday.',), {'Narrator'}),
    (('"Where is the ferry?" a voice called.', 'It was Nita.'), {'Narrator'}),
    (('Nita asked: "Where is the ferry?" someone replied. It was Mira.',), {'Narrator','Nita'}),
])
def test_a_speaker_reveal_needs_an_adjacent_indefinite_report_without_a_conflicting_speaker(paragraphs,expected):
    doc = Document('Harbor','text','uncorroborated-speaker-reveal',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    roles = {row['label'] for row in result['full_cast']['roles']}
    assert roles==expected


def test_named_apposition_anchors_an_interrupted_turn_and_creates_the_character():
    source = ('They drew closer. Mara, the station keeper, piped up—“Wait,” she stammered. '
              '“Did you see this—” she looked around. “Did the light go out?” Her voice faltered.')
    doc = Document('Lantern','text','appositive-speech-with-action',[Block('p',source,{})])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    role, = [row for row in cast['roles'] if row['label']=='Mara']
    assert [row['speaker'] for row in cast['quotation_fragments']]==[role['id']]*3
    assert [(row['text'],row['cast']['label']) for row in result['utterances']]==[
        ('They drew closer. Mara, the station keeper, piped up—','Narrator'),
        ('“Wait,”','Mara'),('she stammered.','Narrator'),('“Did you see this—”','Mara'),
        ('she looked around.','Narrator'),('“Did the light go out?”','Mara'),
        ('Her voice faltered.','Narrator'),
    ]
    for fragment in cast['quotation_fragments']:
        mention = fragment['mention']
        proof, = fragment['attribution_witness']['parts']
        assert source[mention['start']:mention['end']]=='Mara'
        assert proof['visible_sha256']==digest(source[proof['start']:proof['end']].encode())


@pytest.mark.parametrize('tail,owners',[
    (' she waved a hand. “I see.” said Gale.', ['Mara','Mara','Gale']),
    (' he gestured around. “I see.”', ['Mara','Mara',None]),
    ('\n\n“I see.”', ['Mara','Mara',None]),
])
def test_appositive_turn_yields_when_the_source_changes_speaker_or_paragraph(tail,owners):
    source = 'Mara, a station keeper, said—“Look,” she stammered. “The light is—”'+tail
    doc = Document('Lantern','text','appositive-speech-handoff',[
        Block(str(i),text,{}) for i,text in enumerate(source.split('\n\n'))])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    assert [labels.get(row['speaker']) for row in cast['quotation_fragments']]==owners


def test_subordinate_apposition_does_not_create_a_speaker():
    source = 'After Mara, the station keeper, piped up—“Wait!” remained her usual warning.'
    doc = Document('Lantern','text','subordinate-apposition',[Block('p',source,{})])
    result = plan(doc,{'full_cast':{}})
    quote, = result['full_cast']['quotation_fragments']
    assert quote['speaker'] is None
    assert [row['label'] for row in result['full_cast']['roles']]==['Narrator']


def test_appositive_onset_and_its_pronoun_tag_refer_to_the_same_speaker():
    source = 'The lights flickered. Amir, a medic, asked: “Can you see it?” he said. “Can you see the red light?”'
    doc = Document('Signal','text','appositive-with-ordinary-report',[Block('p',source,{})])
    result = plan(doc,{'full_cast':{}})
    assert [(row['text'],row['cast']['label']) for row in result['utterances']]==[
        ('The lights flickered. Amir, a medic, asked:','Narrator'),
        ('“Can you see it?”','Amir'),('he said.','Narrator'),('“Can you see the red light?”','Amir'),
    ]


@pytest.mark.parametrize('first_open,first_close,gesture,next_report,owner',[
    ('“','"','pointing to the platform','','Dante'),
    ('"','”','turning toward the ticket office','','Dante'),
    ('“','”','looking at the far door','','Dante'),
    ('“','"','gesturing at the platform',' said Mira.','Mira'),
])
def test_directed_gesture_ends_the_mixed_speech_range(first_open,first_close,gesture,next_report,owner):
    first_line = f'{first_open}Hurry,{first_close}'
    paragraphs = (
        f'{first_line} said Dante, {gesture}. “The train is leaving!”{next_report}',
        'The doors shut. A light flashed.',
        '"When is the next one?" asked Ellis.',
    )
    doc = Document('Platform','text','directed-gesture-at-a-speech-boundary',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    assert [labels[row['speaker']] for row in cast['quotation_fragments']]==['Dante',owner,'Ellis']
    assert [[part['block'] for part in q['parts']] for q in cast['quotation_fragments']]==[['0'],['0'],['2']]
    reads = [(row['text'],row['cast']['label']) for row in result['utterances']]
    assert (first_line,'Dante') in reads
    assert (f'said Dante, {gesture}.','Narrator') in reads
    assert ('“The train is leaving!”',owner) in reads
    assert ('The doors shut. A light flashed.','Narrator') in reads
    assert ('"When is the next one?"','Ellis') in reads


def test_directed_gesture_keeps_a_nested_straight_quote_inside_the_outer_speech():
    quote = ('“In the play it went, "Wait," said Mira, pointing to the door. '
             '“Come back!” Then the curtain fell.”')
    doc = Document('Platform','text','directed-gesture-and-nested-quote',[
        Block('p',quote+' said Dante.',{})])
    result = plan(doc,{'full_cast':{}})
    fragment, = result['full_cast']['quotation_fragments']
    assert fragment['parts']==[{'block':'p','start':0,'end':len(quote)}]
    assert [(row['text'],row['cast']['label']) for row in result['utterances']]==[
        (quote,'Dante'),('said Dante.','Narrator'),
    ]


@pytest.mark.parametrize('ending,action,closing',[
    ('…','fidgeted','”'),
    ('—','hesitated briefly','"'),
])
def test_reaction_after_a_cutoff_anchors_only_the_following_dialogue(ending,action,closing):
    first = f'"Wait{ending}"'
    second = f'"I think the ferry has already left.{closing}'
    doc = Document('Ferry','text','named-reaction-after-cutoff',[
        Block('0','"Will we make it?" asked Dane.',{}),
        Block('1',f'{first} Mira {action}. {second}',{}),
        Block('2','The light changed.',{}),
    ])
    result = plan(doc,{'full_cast':{}})
    roles = {row['id']:row['label'] for row in result['full_cast']['roles']}
    preceding,head,reply = result['full_cast']['quotation_fragments']
    assert roles[preceding['speaker']]=='Dane' and roles[reply['speaker']]=='Mira'
    assert head.get('mention') is None
    proof, = reply['attribution_witness']['parts']
    assert doc.blocks[1].source[proof['start']:proof['end']]==doc.blocks[1].source
    reads = [(row['text'],row['cast']['label']) for row in result['utterances']]
    assert any(f'Mira {action}.' in text and owner=='Narrator' for text,owner in reads)
    assert (second,'Mira') in reads


@pytest.mark.parametrize('paragraphs',[
    ('"Wait…" Mira paused.', '"I left it outside."'),
    ('"Wait…" Mira paused. "I left it outside," said Dane.',),
    ('"Wait…" Mira paused. "I Left It Outside!" was the title of the play.',),
])
def test_reaction_does_not_claim_a_new_paragraph_explicit_tag_or_quoted_title(paragraphs):
    doc = Document('Ferry','text','named-reaction-ownership-limits',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)
    ])
    result = plan(doc,{'full_cast':{}})
    assert all(row['label']!='Mira' for row in result['full_cast']['roles'])


@pytest.mark.parametrize('display,question,follow,expected',[
    ('Do you want to unlock this door?', 'Have you unlocked it?', 'Dane, you should do it.', 'Mira'),
    ('Would you prefer to archive the log?', 'Have you archived it?', 'Dane, you should do it.', 'Mira'),
    ('Do you want to unlock this door?', 'Have you copied it?', 'Dane, you should do it.', None),
    ('Do you want to unlock this door?', 'Have you unlocked it?', 'Mira, you should do it.', None),
    ('“Do you want to unlock this door?”', 'Have you unlocked it?', 'Dane, you should do it.', None),
])
def test_displayed_request_echo_uses_the_named_actor_and_verified_answer(display,question,follow,expected):
    paragraphs = (
        '“I can see the screen,” said Mira.',
        'Dane said, “Open the cabinet.”',
        'Mira did. A small screen lit up.',
        display,
        f'“{question}”',
        '“We were waiting for you,” said Dane.',
        f'“{follow}”',
    )
    doc = Document('Cabinet','text','reply-to-displayed-request',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    fragment, = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='4']
    if expected:
        roles = {row['id']:row['label'] for row in cast['roles']}
        assert roles[fragment['speaker']]==expected
        assert fragment['basis']=='verified_cast_report'
        assert {part['block'] for part in fragment['attribution_witness']['parts']}=={'1','2','3','4','5','6'}
    else:
        assert fragment.get('basis')!='verified_cast_report'


@pytest.mark.parametrize('anchor,beat,opener,expected',[
    ('Mira frowned. "Which platform should we use?"','Silence.','“','Mira'),
    ('"Which platform should we use?" asked Mira.','No one replied.','"','Mira'),
    ('Mira frowned. "Which platform should we use?"','Dane interrupted.','“',None),
    ('Mira frowned. "We should make up our minds."','Nobody answered.','"',None),
])
def test_questioner_keeps_two_parts_of_a_resumption_after_silence(anchor,beat,opener,expected):
    paragraphs = (
        '"We are ready," said Mira.',
        anchor,
        f'{beat} "All right," she said. {opener}We can try the next platform." That settled it.',
    )
    doc = Document('Platform','text','resumption-after-an-unanswered-question',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    roles = {row['id']:row['label'] for row in cast['roles']}
    pair = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='2']
    assert len(pair)==2
    if expected:
        assert [roles[row['speaker']] for row in pair]==[expected,expected]
        assert {row['basis'] for row in pair}=={'verified_cast_report'}
        assert all({p['block'] for p in row['attribution_witness']['parts']}=={'1','2'} for row in pair)
        reads = [(row['text'],row['cast']['label']) for row in result['utterances']]
        assert ('she said.','Narrator') in reads
        assert ('That settled it.','Narrator') in reads
    else:
        assert all(row.get('basis')!='verified_cast_report' for row in pair)


def test_described_group_members_get_distinct_roles_without_assigning_a_later_untagged_line():
    paragraphs = (
        '"Have you seen the signal?" It was one of the guards, a tall woman. She lifted a lantern. "Mine has gone out."',
        '"So has mine," whispered another guard.',
        '“I have to get back to the others!"',
        'Nobody answered her.',
    )
    doc = Document('Bastion','text','anonymous-guard-exchange',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    roles = {row['id']:row for row in cast['roles']}
    head,resume,reply,unclear = cast['quotation_fragments']
    assert head['speaker']==resume['speaker']!=reply['speaker']
    assert roles[head['speaker']]['label']=='a tall woman'
    assert roles[reply['speaker']]['label']=='another guard'
    assert roles[head['speaker']]['scope_scene']==roles[reply['speaker']]['scope_scene']==head['scene']
    assert unclear['speaker'] is None
    for row in (head,resume,reply):
        assert all(digest(paragraphs[int(part['block'])][part['start']:part['end']].encode())==part['visible_sha256']
                   for part in row['attribution_witness']['parts'])
    spoken = [(row['text'],row['cast']['label']) for row in result['utterances']]
    assert any('She lifted a lantern.' in text and label=='Narrator' for text,label in spoken)
    assert any('whispered another guard.' in text and label=='Narrator' for text,label in spoken)


def test_repeated_anonymous_labels_use_their_own_printed_anchors():
    paragraphs = (
        '“Are you ready?” It was one of the sailors, a tall man.',
        '“Yes,” answered another sailor.',
        'The rain got louder.',
        '“Can anyone see the harbor?” It was one of the sailors, a tall man.',
        '“No,” another sailor replied.',
        '“What next?” whispered another passenger.',
    )
    doc = Document('Voyage','text','repeated-anonymous-printed-labels',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    quotes = cast['quotation_fragments']
    ids = [row['speaker'] for row in quotes[:4]]
    assert len(set(ids))==4 and all(ids)
    assert len({row['scene'] for row in quotes[:4]})==1
    assert quotes[-1]['speaker'] is None
    assert [row['speaker'] for row in plan(doc,{'full_cast':{}})['full_cast']['quotation_fragments']]==[
        row['speaker'] for row in quotes
    ]


def test_ambiguous_group_or_different_pronoun_does_not_supply_a_new_speaker():
    paragraphs = (
        '"Can you see it?" It was one of the guards.',
        '"I can," said another guard.',
        '"Where is it?" It was one of the guards, a tall woman. He lifted a lantern. "Mine is working."',
    )
    doc = Document('Bastion','text','unsupported-anonymous-attribution',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    first,second,third,last = cast['quotation_fragments']
    assert first['speaker'] is None and second['speaker'] is None
    assert third['speaker'] and last['speaker'] is None


def test_spoken_self_address_binds_the_title_to_named_and_pronoun_reports_in_its_scene():
    paragraphs = (
        '"No," said the doctor with a tired smile. "Call me Mira.”',
        'Mira felt a sudden fondness for the child. It was the kind of thing anyone could understand.',
        '“Keep moving,” she gritted out.',
        '"Wait!" growled Mira. The door shut.',
        '***',
        '"Stop there," said the doctor.',
    )
    doc = Document('Passage','text','scoped-self-address',[
        Block(str(i),text,{},role='scene_break' if i==4 else 'body') for i,text in enumerate(paragraphs)])
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-230')
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    head,addressed,thought,warning,distant = cast['quotation_fragments']
    owner = head['speaker']
    assert [row['speaker'] for row in (addressed,thought,warning)]==[owner]*3
    assert old['full_cast']['quotation_fragments'][0]['speaker']==owner
    assert distant['speaker']!=owner
    by_role = {row['id']:row for row in cast['roles']}
    assert 'Mira' in by_role[owner]['aliases'] and 'Mira' not in by_role[distant['speaker']]['aliases']
    name = addressed['identity_evidence']['source']
    assert paragraphs[0][name['start']:name['end']]=='Mira'
    reads = [(row['text'],row['cast']['label']) for row in result['utterances']]
    assert ('said the doctor with a tired smile.','Narrator') in reads
    assert ('she gritted out.','Narrator') in reads
    assert any('growled Mira.' in text and label=='Narrator' for text,label in reads)


@pytest.mark.parametrize('paragraphs',[
    ('"No," said the doctor.', '"Call me Mira."'),
    ('"No," said the doctor. "Call me Mira," said Nell.',),
    ('Mira felt a sudden fondness for the boy. It seemed he wanted to leave.', '“Keep moving,” she gritted out.'),
])
def test_scoped_names_and_reflected_subjects_require_their_printed_link(paragraphs):
    doc = Document('Passage','text','unlinked-self-address-or-reflection',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)],
    )
    result = plan(doc,{'full_cast':{}})
    for role in result['full_cast']['roles']:
        if role['label']=='the doctor':
            assert 'Mira' not in role['aliases']
    if len(paragraphs)==2 and 'gritted out' in paragraphs[1]:
        assert result['full_cast']['quotation_fragments'][-1].get('basis')!='cast_exchange'


@pytest.mark.parametrize('paragraph,closer,tag,expected',[
    ('Mira checked her chart. A single line, but with the wrong number…','”','she muttered.','Mira'),
    ('Oren had to read his receipt again. Two charges, with an extra fee at the end...',
     '"','he murmured.','Oren'),
    ('Mira checked her chart. A single line, but with the wrong number…','”','he muttered.',None),
    ('Mira checked her chart and Oren shrugged. A single line, but with the wrong number…',
     '”','she muttered.',None),
    ('Mira checked her chart. Oren came over, with a new receipt…','”','she muttered.',None),
    ('Mira checked her chart. A guard stepped forward, with a lantern…','”','she muttered.',None),
])
def test_observer_owns_a_quiet_reaction_after_an_elliptical_note(paragraph,closer,tag,expected):
    quote = f'"What happened?{closer}'
    source = f'{paragraph} {quote} {tag}'
    doc = Document('Receipt','text','elliptical-observation-before-a-report',[
        Block('m','"I am ready," said Mira.',{}),
        Block('o','"So am I," said Oren.',{}),
        Block('p',source,{})])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    roles = {r['id']:r['label'] for r in cast['roles']}
    observed, = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='p']
    if expected:
        assert roles[observed['speaker']]==expected
        assert observed['basis']=='cast_exchange'
        proof = observed['attribution_witness']['parts']
        assert proof[0]['start']==0 and source[:proof[0]['end']].rstrip()==paragraph
        assert all(digest(source[p['start']:p['end']].encode())==p['visible_sha256'] for p in proof)
        assert [(u['text'],u['cast']['label']) for u in result['utterances'][-3:]]==[
            (paragraph,'Narrator'),(quote,expected),(tag,'Narrator')]
    else:
        assert observed.get('basis')!='cast_exchange'


def test_ordinary_action_before_an_ascii_ellipsis_keeps_its_existing_speaker():
    doc = Document('Receipt','text','actor-before-an-ascii-pause',[
        Block('m','"I am ready," said Mira.',{}),
        Block('p','Mira rubbed her hands... "What happened?" she muttered.',{}),
    ])
    result = plan(doc,{'full_cast':{}})
    anchor,reply = result['full_cast']['quotation_fragments']
    assert anchor['speaker']==reply['speaker']
    assert reply['basis']=='cast_exchange'


@pytest.mark.parametrize('beat,question,response,verified',[
    ('Mira turned toward the crowd, smiling.','“Could you hear the bell?”','They all nodded.',True),
    ('Mira faced the others.','“Are you all ready?”','Everyone nodded.',True),
    ('Mira faced the others.','“Did you hear it?”','Oren laughed.',False),
    ('Mira faced the others.','“Mira, did you hear it?”','They all nodded.',False),
    ('Mira faced the others.','“Did you hear it?” asked Oren.','They all nodded.',False),
    ('Mira faced the others.','“Did the bell ring?”','They all nodded.',False),
])
def test_group_acknowledgment_verifies_the_named_questioner(beat,question,response,verified):
    paragraphs = (
        '“Wait,” said Mira.',
        f'{beat} {question}',
        f'{response} “That was loud,” said Oren.',
    )
    doc = Document('Hall','text','named-question-and-group-acknowledgment',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    q, = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='1']
    if verified:
        owners = {row['id']:row['label'] for row in cast['roles']}
        assert owners[q['speaker']]=='Mira' and q['basis']=='verified_cast_report'
        before,after = q['attribution_witness']['parts']
        assert before=={'block':'1','start':0,'end':len(paragraphs[1]),
                        'visible_sha256':digest(paragraphs[1].encode())}
        assert after=={'block':'2','start':0,'end':len(response),'visible_sha256':digest(response.encode())}
        reads = [(row['text'],row['cast']['label']) for row in result['utterances']]
        assert (beat,'Narrator') in reads and (question,'Mira') in reads
        assert (response,'Narrator') in reads
    else:
        assert q.get('basis')!='verified_cast_report'


@pytest.mark.parametrize('beat,quote,expected',[
    ('Mira gasped.','“Why did the light go out? Where did it go?!”','Mira'),
    ('Mira choked.','"How did it come loose? What was that?"','Mira'),
    ('Mira gasped.','“Why did it stop? Can you tell?”',None),
    ('Mira choked.','“How are you? What happened?”',None),
    ('Mira choked on her drink.','“Why did the light go out? Where did it go?”',None),
])
def test_two_startled_questions_follow_the_named_reaction(beat,quote,expected):
    text = f'{beat} {quote}'
    doc = Document('Night','text','named-startled-questions',[Block('1',text,{})])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    q, = cast['quotation_fragments']
    assert labels.get(q['speaker'])==expected
    if expected:
        assert [(row['text'],row['cast']['label']) for row in result['utterances']]==[
            (beat,'Narrator'),(quote,expected),
        ]
        witness, = q['attribution_witness']['parts']
        assert witness['visible_sha256']==digest(text.encode())


@pytest.mark.parametrize('bridge,tail,expected',[
    ('He kept shivering.','"What was that?!”','Oren'),
    ('He couldn’t stop shaking.','"What was that?!"','Oren'),
    ('Mira turned to him.','"What was that?!"',None),
    ('He kept shivering.','"Where are you going?"',None),
    ('He kept shivering.','"What was that?!" asked Mira.','Mira'),
])
def test_croaked_question_continues_across_the_same_persons_reaction(bridge,tail,expected):
    text = f'"What?!" Oren croaked. {bridge} {tail}'
    doc = Document('Night','text','croaked-dialogue-and-continuation',[Block('1',text,{})])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    head,reaction = cast['quotation_fragments']
    assert labels[head['speaker']]=='Oren'
    if expected:
        assert labels[reaction['speaker']]==expected
    else:
        assert not reaction.get('attribution_witness')
    assert any(bridge in row['text'] and row['cast']['label']=='Narrator' for row in result['utterances'])
    if expected=='Oren':
        proof, = reaction['attribution_witness']['parts']
        assert digest(text[proof['start']:proof['end']].encode())==proof['visible_sha256']


@pytest.mark.parametrize('onset,action,question,expected',[
    ('Mira gasped.','She stared at her hands.','“…Why?!”',('Mira','Mira')),
    ('Mira groaned.','She glanced at her left hand.','“What was that?!”',('Mira','Mira')),
    ('Mira gasped.','She stared at his hands.','“…Why?!”',(None,None)),
    ('Mira gasped.','Nora stared at her hands.','“…Why?!”',(None,None)),
    ('Mira gasped.','She stared at her hands.','“Why?!” asked Nora.',(None,'Nora')),
    ('Mira gasped.','She stared at her hands.','“What did you do?!”',(None,None)),
])
def test_voiced_exclamation_and_self_directed_reaction_keep_the_named_speaker(onset,action,question,expected):
    text = f'{onset} “Oh!” {action} {question}'
    doc = Document('Night','text','voiced-reaction-and-followup',[
        Block('1','“The room is empty,” said Mira.',{}),
        Block('2','“The hall is empty,” said Nora.',{}),
        Block('3',text,{}),
    ])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    first,second = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='3']
    assert (labels.get(first['speaker']),labels.get(second['speaker']))==expected
    if expected==('Mira','Mira'):
        proof = {'kind':'exchange','parts':[
            {'block':'3','start':0,'end':len(text),'visible_sha256':digest(text.encode())}]}
        assert first['attribution_witness']==second['attribution_witness']==proof
        assert [(row['text'],row['cast']['label']) for row in result['utterances']][-4:]==[
            (onset,'Narrator'),('“Oh!”','Mira'),(action,'Narrator'),(question,'Mira')]


def test_startled_onset_does_not_capture_a_quote_that_spans_separate_paragraphs():
    doc = Document('Night','text','startled-onset-with-unverified-boundary',[
        Block('1','Mira gasped. "Where did it go? How could it move?',{}),
        Block('2','The street was empty.',{}),
        Block('3','Would the watch arrive?"',{}),
    ])
    result = plan(doc,{'full_cast':{}})
    q, = result['full_cast']['quotation_fragments']
    assert len(q['parts'])==3 and q['speaker'] is None


def test_recovered_cutoff_leaves_later_paragraphs_outside_the_quote():
    sources = [
        '“Wait—“ Claire looked uneasy, as if she had forgotten the key. “No—”',
        'The people by the window stayed still.',
        'The minutes were going by very slowly.',
        '“Claire,” said Marta. “Come with me.”',
        'The door opened.',
        '“Of course,” said Claire.',
    ]
    doc = Document('Keys','text','reversed-curly-delimiter',[
        Block(str(index),text,{}) for index,text in enumerate(sources)
    ])
    plan_before = plan(doc,{'full_cast':True},rule_revision='faithful-237')
    assert any(len(fragment['parts'])>1 for fragment in plan_before['full_cast']['quotation_fragments'])
    plan_after = plan(doc,{'full_cast':True})
    cast = plan_after['full_cast']
    assert [part['block'] for row in cast['quotation_fragments'] for part in row['parts']]==['0','0','3','3','5']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert labels[cast['quotation_fragments'][2]['speaker']]=='Marta'
    for text in [sources[1],sources[2],'Claire looked uneasy, as if she had forgotten the key.']:
        assert [u['cast']['speaker'] for u in plan_after['utterances'] if text in u['text']]==['narrator']


@pytest.mark.parametrize('narration,quote,expected',[
    ('Mara studied him. Then she sighed,','"What did you see?”','Mara'),
    ('Ivo considered them, as though he was weighing his options. He shrugged,',
     '“Where should we begin?”','Ivo'),
    ('Mara studied him. Then he sighed,','"What did you see?”',None),
    ('Mara considered him, like he was wondering what to do. Then she sighed,',
     '"Where should we begin?”',None),
    ('Mara studied him. Then she sighed,','"The train will leave soon.”',None),
    ('Mara studied him. Then she sighed,','"What did you see?" asked Ivo.','Ivo'),
])
def test_thought_followed_by_a_gesture_can_introduce_the_same_actors_question(narration,quote,expected):
    text = f'{narration} {quote}'
    doc = Document('The station','text','question-after-deliberation',[Block('line',text,{})])
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    labels = {r['id']:r['label'] for r in cast['roles']}
    fragment, = cast['quotation_fragments']
    assert labels.get(fragment['speaker'])==expected
    assert fragment['parts'][0]['start']==len(narration)+1
    assert [u['cast']['speaker'] for u in result['utterances'] if narration in u['text']]==['narrator']
    if expected:
        assert fragment['basis']=='explicit_reporting_clause'


def test_mixed_sibling_boundaries_keep_independent_speakers_and_reporting_prose():
    text = '“The bell just rang," said Mara. "Where did it come from?” asked Ivo. The hall went quiet.'
    doc = Document('The bell','text','independent-mixed-sibling-speakers',[Block('line',text,{})])
    reading = plan(doc,{'full_cast':True})
    labels = {role['id']:role['label'] for role in reading['full_cast']['roles']}
    quotes = reading['full_cast']['quotation_fragments']
    assert [labels[row['speaker']] for row in quotes]==['Mara','Ivo']
    assert [text[p['start']:p['end']] for q in quotes for p in q['parts']]==[
        '“The bell just rang,"','"Where did it come from?”',
    ]
    for phrase in ('said Mara.','asked Ivo.','The hall went quiet.'):
        assert [row['cast']['speaker'] for row in reading['utterances'] if phrase in row['text']]==['narrator']


def test_a_named_taunt_keeps_both_quotes_separate_from_the_reporting_clause():
    sources = {
        'lead':'"Very brave,” taunted Mira. "I wonder if you will say that in front of the captain!"',
        'reaction':'Nadia looked away.',
        'answer':'“I will,” said Nadia.',
    }
    doc = Document('The captain','text','separate-taunt',
                   [Block(identifier,source,{}) for identifier,source in sources.items()])
    reading = plan(doc,{'full_cast':True})
    labels = {role['id']:role['label'] for role in reading['full_cast']['roles']}
    assert [labels[q['speaker']] for q in reading['full_cast']['quotation_fragments']]==['Mira','Mira','Nadia']
    for phrase in ('taunted Mira.','Nadia looked away.'):
        assert [row['cast']['speaker'] for row in reading['utterances'] if phrase in row['text']]==['narrator']

    missing_close = Document('The captain','text','incomplete-taunt',
                             [Block('line',sources['lead'].removesuffix('"'),{})])
    reading = plan(missing_close,{'full_cast':True})
    assert not any(role['label']=='Mira' for role in reading['full_cast']['roles'])


@pytest.mark.parametrize('case',['matching_listener','other_listener','different_possessive','independent_report'])
def test_the_reported_speaker_can_resume_after_interpreting_the_listeners_reaction(case):
    possessive = 'His' if case=='different_possessive' else 'Her'
    reply = 'Ivo' if case=='other_listener' else 'Mira'
    text = ('“I’ll stay,” said Nora. She had interpreted Mira’s silence as assent. '
            f'{possessive} face softened. "Perhaps we can settle this.”')
    if case=='independent_report':
        text = text.replace('this.”','this,” said Mira.')
    doc = Document('The agreement','text','reaction-to-listener',[
        Block('proposal',text,{}),Block('answer',f'“Perhaps,” said {reply}.',{}),
    ])
    reading = plan(doc,{'full_cast':True})
    roles = {role['id']:role['label'] for role in reading['full_cast']['roles']}
    first,resumed,answer = reading['full_cast']['quotation_fragments']
    assert roles[first['speaker']]=='Nora' and roles[answer['speaker']]==reply
    if case=='matching_listener':
        assert roles[resumed['speaker']]=='Nora' and resumed['basis']=='verified_cast_report'
        assert {part['block'] for part in resumed['attribution_witness']['parts']}=={'proposal','answer'}
        assert [u['cast']['speaker'] for u in reading['utterances'] if 'face softened' in u['text']]==['narrator']
    else:
        assert 'attribution_witness' not in resumed
        if case=='independent_report':
            assert roles[resumed['speaker']]=='Mira'


@pytest.mark.parametrize('tag',['choked one.','the door opened.'])
def test_another_is_excluded_from_the_preceding_unnamed_turn(tag):
    from audiobook import cast_analysis
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    doc = Document('The hall','text','anonymous-reply',[
        Block('first',f'"I yield," {tag} "Please, let me go!”',{}),
        Block('reply','"It was her idea!” cried another.',{}),
        Block('action','The guards stood still.',{}),
    ])
    config = {'roles':{'guard':{'label':'Nadia'}}}
    analysis = Analysis(doc,config,shared_speech=True,source_voice_fit=17,identity_revision=for_rules('faithful-372'))
    plea,resumed,reply = analysis.discovery['quotation_fragments']
    assert plea['speaker'] is None and resumed['speaker'] is None
    assert reply['parts']==[{'block':'reply','start':0,'end':18}]
    if tag=='choked one.':
        role = reply['speaker']
        assert analysis.roles[role]['label']=='another'
        assert all(q['excluded_speakers']==[role] for q in (plea,resumed))
        targets = {q['id']:q['roles'] for q in cast_analysis.targets(analysis)}
        assert all(targets[q['id']]==['guard'] for q in (plea,resumed))
        reading = plan(doc,{'full_cast':True})
        assert [u['cast']['speaker'] for u in reading['utterances'] if 'cried another.' in u['text']]==['narrator']
    else:
        assert reply['speaker'] is None and 'excluded_speakers' not in plea


@pytest.mark.parametrize('reply',['"It was her idea!” cried another.','The door opened.'])
def test_first_anonymous_speaker_keeps_both_parts_of_the_printed_exchange(reply):
    doc = Document('The hall','text','owned-first-unnamed-turn',[
        Block('first','"I yield," choked one. "Please! Let me go!”',{}),
        Block('reply',reply,{}),
        Block('action','The guards stood still.',{}),
    ])
    current = plan(doc,{'full_cast':True})
    fragments = current['full_cast']['quotation_fragments']
    first,resumed = fragments[:2]
    if reply=='The door opened.':
        assert first['speaker'] is None and resumed['speaker'] is None
        return
    other = fragments[2]
    roles = {row['id']:row['label'] for row in current['full_cast']['roles']}
    assert first['speaker']==resumed['speaker']!=other['speaker']
    assert roles[first['speaker']]=='one' and roles[other['speaker']]=='another'
    for row in (first,resumed):
        assert row['mention']=={'block':'first','start':18,'end':21}
        assert row['excluded_speakers']==[other['speaker']]
    tags = [unit for unit in current['utterances'] if 'choked one.' in unit['text']]
    assert tags and all(unit['cast']['speaker']=='narrator' for unit in tags)


def test_recovered_mixed_quote_distinguishes_an_unnamed_group_member_from_its_owner():
    sources = {
        'earlier':'"Please stay," said Maya.',
        'group':'"Will you wait?” asked another of Maya’s friends—a worried woman.',
        'prose':'The rain grew heavier.',
        'named':'"Not for long,” Nora grumbled. The hall went quiet.',
        'end':'"Then come inside," said Maya.',
    }
    doc = Document('Storm','text','mixed-delimiter-possessive-group',[
        Block(identifier,text,{}) for identifier,text in sources.items()
    ])
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    group,named = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] in ('group','named')]
    assert group['parts']==[{'block':'group','start':0,'end':len('"Will you wait?”')}]
    assert group['speaker'] is None
    assert labels[named['speaker']]=='Nora' and named['basis']=='explicit_reporting_clause'
    assert named['parts']==[{'block':'named','start':0,'end':len('"Not for long,”')}]
    for text in ('asked another of',sources['prose'],'Nora grumbled.','The hall went quiet.'):
        assert [u['cast']['speaker'] for u in result['utterances'] if text in u['text']]==['narrator']


@pytest.mark.parametrize('reply,tag',[
    ('"I can still walk,”','Nora rasped'),
    ('“Yes,”','grunted Nora'),
    ('“Leave the door open,”','Nora groaned'),
])
def test_vocal_effort_reporting_keeps_the_tag_with_the_narrator(reply,tag):
    text = f'{reply} {tag}, leaning on the doorway.'
    doc = Document('A doorway','text','vocal-effort-report',[
        Block('speech',text,{}),
        Block('prose','The hall grew quiet.',{}),
        Block('response','“Let me help,” said Mira.',{}),
    ])
    plan_after = plan(doc,{'full_cast':True})
    cast = plan_after['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    first,last = cast['quotation_fragments']
    assert labels[first['speaker']]=='Nora' and first['basis']=='explicit_reporting_clause'
    assert first['parts']==[{'block':'speech','start':0,'end':len(reply)}]
    assert labels[last['speaker']]=='Mira'
    assert [u['cast']['speaker'] for u in plan_after['utterances'] if tag in u['text']]==['narrator']
    assert [u['cast']['speaker'] for u in plan_after['utterances'] if u['text']=='The hall grew quiet.']==['narrator']


@pytest.mark.parametrize('case',[
    'mixed_quotes','new_name','different_speaker','one_nod','new_subject',
    'different_listener','interruption','unspoken_intention',
])
def test_named_question_can_continue_through_the_listeners_repeated_nod(case):
    name = 'Ezra' if case=='new_name' else 'Nora'
    opening = 'Nora felt awkward asking so late, but—"Do you know where the key is?!”'
    acknowledgment = 'He nodded without looking up.'
    followup = '“Can you bring it upstairs?”'
    voice = 'She had to raise her voice as loudly as she could.'
    reply = 'Still, he nodded again.'
    tag = 'she said.'
    if case=='new_name':
        opening = 'Ezra hesitated to ask, but -- “Are you staying?”'
        acknowledgment = 'She nodded twice.'
        followup = '“Could you wait for me?”'
        voice = 'He had to call out.'
        reply = 'It seemed difficult to hear, but again she nodded.'
        tag = 'he said.'
    elif case=='different_speaker':
        tag = 'Max said.'
    elif case=='one_nod':
        reply = 'He nodded.'
    elif case=='new_subject':
        acknowledgment = 'He nodded while Max turned to her.'
    elif case=='different_listener':
        reply = 'Still, she nodded again.'
    elif case=='unspoken_intention':
        opening = 'Nora thought about asking, but—"Do you know where the key is?!”'
    sources = {'opening':opening,'acknowledgment':acknowledgment}
    if case=='interruption':
        sources['interruption'] = 'Outside, a cart rattled over the stones.'
    sources['followup'] = f'{followup} {voice} {reply} “I’ll be waiting,” {tag}'
    doc = Document('Keys','text','question-with-repeated-acknowledgments',
                   [Block(block,text,{}) for block,text in sources.items()])
    before = plan(doc,{'full_cast':True},rule_revision='faithful-236')
    after = plan(doc,{'full_cast':True})
    old = before['full_cast']['quotation_fragments']
    first,second,last = after['full_cast']['quotation_fragments']
    assert [row['parts'] for row in old]==[row['parts'] for row in (first,second,last)]
    assert old[0]['speaker'] is None and old[1]['speaker'] is None
    labels = {role['id']:role['label'] for role in after['full_cast']['roles']}
    if case=='unspoken_intention':
        assert first['speaker'] is None
    else:
        assert labels[first['speaker']]==name and first['basis']=='explicit_reporting_clause'
        assert sources['opening'][first['mention']['start']:first['mention']['end']]==name
    if case in ('mixed_quotes','new_name'):
        assert second['speaker']==first['speaker'] and second['basis']=='verified_cast_report'
        witness = second['attribution_witness']['parts']
        assert [part['block'] for part in witness]==['opening','acknowledgment','followup']
        for part in witness:
            exact = sources[part['block']][part['start']:part['end']]
            assert digest(exact.encode())==part['visible_sha256']
        actor = next(u['cast']['label'] for u in after['utterances'] if u['text']==followup)
        assert actor==name
    else:
        assert second.get('basis')!='verified_cast_report' and not second.get('attribution_witness')
    for passage in (acknowledgment,voice,reply):
        narrators = [u['cast']['speaker'] for u in after['utterances'] if passage in u['text']]
        assert narrators==['narrator']


@pytest.mark.parametrize('actor,follow,expected',[
    ('Ivo','You should get back.', 'Ivo'),
    ('Nora','You should get back.', None),
    ('Ivo','The ground was cracked.', None),
])
def test_named_possessive_reaction_can_continue_the_same_characters_direct_address(actor,follow,expected):
    previous = 'Ivo said, “You are standing on thin ice.”'
    reaction = f"{actor}'s eyes narrowed."
    dialogue = f'"{follow}”'
    doc = Document('The pond','text','continued-direct-address-after-reaction',[
        Block('1',previous,{}),Block('2',f'{reaction} {dialogue}',{}),
    ])
    result = plan(doc,{'full_cast':{'roles':{'nora':{'label':'Nora'}}}})
    cast = result['full_cast']
    labels = {r['id']:r['label'] for r in cast['roles']}
    before,after = cast['quotation_fragments']
    assert labels[before['speaker']]=='Ivo'
    assert labels.get(after['speaker'])==expected
    if expected:
        assert after['basis']=='verified_cast_report'
        assert [p['block'] for p in after['attribution_witness']['parts']]==['1','2']
        assert [(u['text'],u['cast']['label']) for u in result['utterances']][-2:]==[
            (reaction,'Narrator'),(dialogue,'Ivo')]


@pytest.mark.parametrize('case',['matched','second_voice','second_person','departure','not_self_identified'])
def test_initial_unseen_voice_follows_the_newcomers_own_introduction(case):
    bridge = {
        'second_voice':'Another voice called from the stairs.',
        'second_person':'A second woman was waiting there.',
        'departure':'She walked away. Hours later, footsteps returned.',
    }.get(case,'The room went still.')
    spoken_name = 'I’m not Mira.' if case=='not_self_identified' else 'I’m Mira.'
    paragraphs = [
        '“Hi! Am I too late?”',
        'The voice was quiet. It came from the doorway.',
        'At the end of the corridor stood a woman in a blue coat.',
        bridge,
        f'The woman stepped toward them. “Hello, {spoken_name} I can help.”',
    ]
    doc = Document('The hall','text','newcomer-located-and-introduced',[
        Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    first,last = cast['quotation_fragments']
    labels = {r['id']:r['label'] for r in cast['roles']}
    if case=='matched':
        assert [labels[q['speaker']] for q in (first,last)]==['Mira','Mira']
        assert first['attribution_witness']==last['attribution_witness']
        assert [p['block'] for p in first['attribution_witness']['parts']]==list('01234')
        assert last['identity_evidence']['kind']=='spoken_self_name'
        assert all(row['cast']['speaker']=='narrator' for row in result['utterances']
                   if row['text'].startswith(('The voice','At the end','The room','The woman')))
    else:
        assert first['speaker'] is None and 'attribution_witness' not in first


@pytest.mark.parametrize('report,expected',[
    ('Ivo got out.','Ivo'),
    ('Ivo got out of the boat.',None),
])
def test_effortful_speech_tag_and_its_following_turn(report,expected):
    text = f'“Wait,” {report} “You should stay here.” He sounded strained.'
    doc = Document('The pier','text','effortful-report',[Block('1',text,{})])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    assert [labels.get(q['speaker']) for q in cast['quotation_fragments']]==[expected,expected]
    if expected:
        assert [(u['text'],u['cast']['label']) for u in result['utterances']]==[
            ('“Wait,”','Ivo'),(report,'Narrator'),('“You should stay here.”','Ivo'),
            ('He sounded strained.','Narrator')]


@pytest.mark.parametrize('beat,expected',[
    ('She winked.','Mira'),
    ('He winked.',None),
])
def test_reciprocal_gaze_confirms_the_named_speaker_and_their_preceding_response(beat,expected):
    paragraphs = [
        '“I can open it,” said Mira.',
        '“You should wait outside,” said Ivo.',
        f'{beat} “I am always willing to help.”',
        'Ivo looked at the woman. Mira looked straight back. She seemed amused. “What are you waiting for?”',
    ]
    doc = Document('The gate','text','reciprocal-gaze-and-reply',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    assert [labels.get(q['speaker']) for q in cast['quotation_fragments']]==['Mira','Ivo',expected,'Mira']
    for phrase in (beat,'Ivo looked','She seemed amused.'):
        assert all(u['cast']['speaker']=='narrator' for u in result['utterances'] if phrase in u['text'])


@pytest.mark.parametrize('case',['matched','conflicting_name','different_companion'])
def test_restated_self_introduction_and_named_companion_ground_the_question_and_answer(case):
    full = 'Tara Vale' if case=='conflicting_name' else 'Mira Vale'
    companion = 'Nora' if case=='different_companion' else 'Mira'
    paragraphs = [
        '“Good,” muttered Mira. “He left.”',
        '“… Who are you?”',
        f'“I’m Mira,” said the woman. “{full}. I came yesterday.”',
        f'By now Ivo started walking away toward the harbor. {companion} fell into step beside him.',
    ]
    doc = Document('The harbor','text','restated-name-and-companion',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    config = {'roles':{'ivo':{'label':'Ivo'},'nora':{'label':'Nora'}}}
    result = plan(doc,{'full_cast':config})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    *_,question,answer,restatement = cast['quotation_fragments']
    assert labels.get(question['speaker'])==('Ivo' if case=='matched' else None)
    if case=='conflicting_name':
        assert answer['basis']!='self_introduction'
    else:
        assert [labels[q['speaker']] for q in (answer,restatement)]==['Mira','Mira']
        assert all(q['basis']=='self_introduction' for q in (answer,restatement))
        assert len(answer['attribution_witness']['parts'])==2


def test_mixed_close_with_a_complete_tagged_sibling_never_owns_the_following_narration():
    paragraphs = [
        '“Good," said Mira. “We can leave now.”',
        '…what?',
        'They walked towards the door.',
        'Ivo glanced back. “Can we go?”',
        '“Please,” said Mira.',
    ]
    doc = Document('The hallway','text','mixed-close-before-balanced-sibling',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {r['id']:r['label'] for r in cast['roles']}
    first,sibling,*_ = cast['quotation_fragments']
    assert first['mixed_delimiters'] and not sibling['mixed_delimiters']
    assert [labels[q['speaker']] for q in (first,sibling)]==['Mira','Mira']
    assert [p['block'] for q in (first,sibling) for p in q['parts']]==['0','0']
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances']
               if 'said Mira.'==u['text'] or any(p['block'] in ('1','2') for p in u['cast']['reading_parts']))


@pytest.mark.parametrize('case',['matched','different_question','no_silence','different_listener'])
def test_repeated_question_after_silence_links_the_questioner_and_named_reply(case):
    repeat = 'When are you leaving?' if case=='different_question' else 'Where are you going?'
    silence = 'Ivo arrived.' if case=='no_silence' else 'There was silence.'
    reactor = 'Nora' if case=='different_listener' else 'Ivo'
    paragraphs = [
        '"So where are you going?”',
        silence,
        f'Mira cleared her throat. “So,” she said even more slowly, “{repeat}”',
        f'She kept staring at Ivo until {reactor} became uncomfortable.',
        '“I’m heading home.”',
    ]
    doc = Document('The path','text','repeated-addressed-question',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    roles = {name.casefold():{'label':name} for name in ('Mira','Ivo','Nora')}
    result = plan(doc,{'full_cast':{'roles':roles}})
    early,marker,late,answer = result['full_cast']['quotation_fragments']
    if case in ('matched','different_listener'):
        assert [q['speaker'] for q in (early,marker,late)]==['mira']*3
        assert answer['speaker']==('ivo' if case=='matched' else None)
        report, = [row for row in result['utterances'] if 'even more slowly' in row['text']]
        assert report['text']=='she said even more slowly,' and report['cast']['speaker']=='narrator'
    else:
        assert 'attribution_witness' not in early and answer['speaker'] is None


def test_narrated_conversation_continues_after_unquoted_puzzlement():
    paragraphs = [
        '“Good,” said Mira. “The boat is nearby.”',
        '…what?',
        '“I hid it under the old bridge.”',
        'She kept talking as they walked. Ivo waited.',
    ]
    doc = Document('The path','text','conversation-after-unquoted-reaction',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    roles = {role['id']:role['label'] for role in cast['roles']}
    spoken = cast['quotation_fragments'][-1]
    assert roles[spoken['speaker']]=='Mira' and spoken['basis']=='verified_cast_report'
    thought, = [u for u in result['utterances'] if u['text']=='…what?']
    assert thought['cast']['speaker']=='narrator'


def test_explicit_clarification_can_confirm_the_previous_warning_and_who_answers():
    paragraphs = [
        '“Wait, wrong way!”',
        'Ivo kept going. Then he heard a clatter. He turned around. “Did you just shout at me?”',
        '“I was warning you,” Mira clarified. “I’m serious. Look there.”',
    ]
    doc = Document('The path','text','reaffirmed-direction-warning',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{'roles':{'ivo':{'label':'Ivo'}}}})
    cast = result['full_cast']
    roles = {role['id']:role['label'] for role in cast['roles']}
    assert [roles[q['speaker']] for q in cast['quotation_fragments']]==['Mira','Ivo','Mira','Mira']
    assert any(row['text']=='Mira clarified.' and row['cast']['speaker']=='narrator'
               for row in result['utterances'])


@pytest.mark.parametrize('case',['named_turn','pronoun_turn','different_guide','competing_instruction','mismatched_pronoun'])
def test_follow_me_is_attributed_when_the_named_guide_leads_and_another_person_follows(case):
    directive = '“Here, follow me. The bank is slippery.”'
    if case=='named_turn':
        paragraphs = ['Mira turned to go.',directive,'Mira set off along the creek.','Ivo followed her.']
        target_block = '1'
    else:
        other = '“Follow me instead.”' if case=='competing_instruction' else '“I think so.”'
        walker = 'Nora' if case=='different_guide' else 'Mira'
        pronoun = 'him' if case=='mismatched_pronoun' else 'her'
        paragraphs = [
            'Mira grinned crookedly. “I know this part of the path.”',
            'She turned.',directive,'“Is it safe?”',other,'“…”',
            f'{walker} started walking along the creek.',
            'She stopped and turned back. Ivo hadn’t moved. “You coming?”',
            f'Reluctantly Ivo followed {pronoun}.',
        ]
        target_block = '2'
    doc = Document('Along the creek','text','guide-follows-through',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    config = {'roles':{name.casefold():{'label':name} for name in ('Mira','Ivo','Nora')}}
    result = plan(doc,{'full_cast':config})
    fragment, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']==target_block]
    if case in ('named_turn','pronoun_turn'):
        assert fragment['speaker']=='mira' and fragment['basis']=='verified_cast_report'
        witness = fragment['attribution_witness']['parts']
        assert [part['block'] for part in witness]==[str(i) for i in range(len(paragraphs))]
        narration = [u for u in result['utterances'] if any(
            part['block']==str(len(paragraphs)-1) for part in u['cast']['reading_parts'])]
        assert narration and all(u['cast']['speaker']=='narrator' for u in narration)
    else:
        assert 'attribution_witness' not in fragment


def test_permission_and_same_subject_reaction_keep_both_turns_with_the_offer():
    paragraphs = [
        '“I can help,” said Mira.',
        'She rolled her eyes. “You always get in your own way—”',
        '“Fine, you can come along,” said Ivo hastily.',
        'She beamed. “Great!”',
    ]
    doc = Document('The gate','text','offer-with-named-permission',
                   [Block(str(i),text,{}) for i,text in enumerate(paragraphs)])
    result = plan(doc,{'full_cast':{}})
    cast = result['full_cast']
    labels = {row['id']:row['label'] for row in cast['roles']}
    _,appeal,permission,relief = cast['quotation_fragments']
    assert [labels[q['speaker']] for q in (appeal,permission,relief)]==['Mira','Ivo','Mira']
    assert appeal['attribution_witness']==relief['attribution_witness']
    assert [p['block'] for p in appeal['attribution_witness']['parts']]==list('0123')
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances']
               if u['text'].startswith(('She rolled','said Ivo','She beamed')))


def test_named_demonstration_routes_its_action_to_the_narrator():
    source = '"I can show you," Mira explained, “Like this…" she flexed her arms. "Grr! … something like that?"'
    doc = Document('Story','text','named-demonstration',[Block('speech',source,{})])
    result = plan(doc,{'full_cast':{'roles':{'mira':{'label':'Mira'}}}})
    assert [(u['text'],u['cast']['speaker']) for u in result['utterances']]==[
        ('"I can show you,"','mira'),('Mira explained,','narrator'),('“Like this…"','mira'),
        ('she flexed her arms.','narrator'),('"Grr! … something like that?"','mira'),
    ]
    *_,pickup = result['full_cast']['quotation_fragments']
    assert pickup['basis']=='verified_cast_report'
    assert pickup['attribution_witness']['parts']==[
        {'block':'speech','start':0,'end':len(source),'visible_sha256':digest(source.encode())}]


@pytest.mark.parametrize('beat,owner',[('She winced briefly.','mira'),('He winced briefly.',None)])
def test_an_ability_question_can_anchor_a_contrasting_reply(beat,owner):
    lead = 'Mira was relieved when he helped—“I’ve tried in every other room.”'
    question = '“Can’t you even lift the trapdoor?” asked Finn.'
    spoken = '“Well, I tried. Lifting weights is not my strength. That is your specialty.”'
    texts = (lead,question,f'{beat} {spoken}')
    doc = Document('Story','text','ability-contrast',[Block(str(i),row,{}) for i,row in enumerate(texts)])
    result = plan(doc,{'full_cast':{'roles':{'mira':{'label':'Mira'},'finn':{'label':'Finn'}}}})
    _,_,reply = result['full_cast']['quotation_fragments']
    assert reply['speaker']==owner
    if owner:
        assert reply['basis']=='verified_cast_report'
        assert [(u['text'],u['cast']['speaker']) for u in result['utterances'][-2:]]==[
            (beat,'narrator'),(spoken,'mira'),
        ]


@pytest.mark.parametrize('subject,owner',[('She','mira'),('He',None)])
def test_explicit_name_survives_two_same_subject_beats_and_a_pronoun_report(subject,owner):
    source = ('“Okay,” said Mira. She sounded tired, and her mouth was dry. '
              f'{subject} was holding it open, breathing through her mouth. '
              '“Not yet,” she said. “I need to sit for a minute.”')
    doc = Document('Workshop','text','named-resumption',[Block('body',source,{})])
    result = plan(doc,{'full_cast':{'roles':{'mira':{'label':'Mira'},'finn':{'label':'Finn'}}}})
    lead,first,second = result['full_cast']['quotation_fragments']
    assert lead['speaker']=='mira'
    assert [first['speaker'],second['speaker']]==[owner,owner]
    if owner:
        assert first['basis']==second['basis']=='verified_cast_report'
        assert any(u['text']=='she said.' and u['cast']['speaker']=='narrator' for u in result['utterances'])


@pytest.mark.parametrize('case',['guided','different_inspector','different_guide','changed_tag','no_landing'])
def test_guided_descent_uses_named_actions_and_the_distance_exchange_without_model_choices(case):
    poses = ('Ivo knelt, pressed his palm against the stone, and closed his eyes. She nodded.'
             if case=='different_inspector'
             else 'Mara knelt, pressed her palm against the stone, and closed her eyes. She nodded.')
    recognition = 'He realized it was him.' if case=='different_guide' else 'He realized it was her.'
    ask = 'she gasped.' if case=='changed_tag' else 'he gasped.'
    landing = 'The floor was still far below them.' if case=='no_landing' else 'Then he reached the floor.'
    strings = (
        f'They reached a ledge. {poses}',
        '“Yes. There’s a shaft under this shelf.” Ivo tried to see it through the dust.',
        f'Someone was scrambling onto his back. {recognition} '
        'She pointed at the wall. “All right, you can climb down now.”',
        'He took hold of the rungs and lowered himself down.',
        f'The wall was cold under his hands. “How far left?” {ask}',
        '“Almost there!”',
        landing,
    )
    doc = Document('The old mill','text','inspection-and-guide',[
        Block(str(i),line,{}) for i,line in enumerate(strings)
    ])
    result = plan(doc,{'full_cast':{'roles':{'mara':{'label':'Mara'},'ivo':{'label':'Ivo'}}}})
    speakers = [q['speaker'] for q in result['full_cast']['quotation_fragments']]
    expected = {
        'guided':['mara','mara','ivo','mara'],
        'different_inspector':[None,None,None,None],
        'different_guide':['mara',None,None,None],
        'changed_tag':['mara','mara',None,None],
        'no_landing':['mara','mara',None,None],
    }
    assert speakers==expected[case]
    if case=='guided':
        assert all(q['basis']=='verified_cast_report' for q in result['full_cast']['quotation_fragments'])
        assert any(u['text']=='he gasped.' and u['cast']['speaker']=='narrator' for u in result['utterances'])
        assert any(u['text']==landing and u['cast']['speaker']=='narrator' for u in result['utterances'])


@pytest.mark.parametrize('case',['confirmed','different_listener','no_protection','different_account','new_participant'])
def test_rescue_warning_uses_the_named_listener_and_the_rescuers_own_account(case):
    recipient = 'Nora' if case=='different_listener' else 'Mira'
    protection = 'He opened the gate.' if case=='no_protection' else 'He shielded her with his arm.'
    account = 'I don’t know how we got out.' if case=='different_account' else 'I managed to get you out.'
    motion = 'He adjusted his harness. Nora entered.' if case=='new_participant' else 'He adjusted his harness.'
    warning = '“Hold tight,”'
    strings = (
        '“Help,” said Mira.',f'At once he caught her. {protection}','He took a breath.',
        f'My turn. {warning} he told {recipient}.',motion,'Mira pulled away from him, shaking.',
        f'“We’re safe,” said Ivo. “{account}”',
    )
    doc = Document('At the gate','text','rescue-warning',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    config = {'roles':{'mira':{'label':'Mira'},'ivo':{'label':'Ivo'},'nora':{'label':'Nora'}}}
    result = plan(doc,{'full_cast':config})
    chosen, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='3']
    assert chosen['speaker']==('ivo' if case=='confirmed' else None)
    assert chosen['parts']==[{'block':'3','start':9,'end':9+len(warning)}]
    if case=='confirmed':
        assert chosen['basis']=='verified_cast_report'
        assert [p['block'] for p in chosen['attribution_witness']['parts']]==list(map(str,range(len(strings))))
        assert [(u['text'],u['cast']['speaker']) for u in result['utterances'] if '3' in u['sources']]==[
            ('My turn.','narrator'),(warning,'ivo'),('he told Mira.','narrator')]


@pytest.mark.parametrize('case',[
    'recovered','no_collapse','different_waker','missing_observer','different_reply','new_participant',
])
def test_dialogue_follows_the_named_person_through_collapse_and_recovery(case):
    collapse = 'She paused to listen.' if case=='no_collapse' else 'Then she fainted.'
    wake = ('Eventually he came to. He glanced at her, puzzled.' if case=='different_waker'
            else 'Eventually she came to. She glanced at him, puzzled.')
    report = 'he said.' if case=='different_waker' else 'she said.'
    witness = {
        'missing_observer':'“Are you okay?”',
        'different_reply':'“Look at the time,” said Ivo.',
    }.get(case,'“Are you okay?” said Ivo.')
    strings = (
        'Mira stepped out from him, swaying and pale.',
        '“Wait,” she gasped. “I think I might faint—”',
        collapse,
        *(['Nora entered the room.'] if case=='new_participant' else []),
        'He pulled up a chair and waited.',
        f'{wake} “Did I really faint?” {report} “I don’t remember it.”',
        witness,
    )
    doc = Document('The waiting room','text','fainting-dialogue',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    config = {'roles':{'mira':{'label':'Mira'},'ivo':{'label':'Ivo'},'nora':{'label':'Nora'}}}
    result = plan(doc,{'full_cast':config})
    quotes = result['full_cast']['quotation_fragments']
    before_collapse = [q for q in quotes if q['parts'][0]['block']=='1'][1]
    on_waking = [q for q in quotes if q['parts'][0]['block']==str(len(strings)-2)]
    assert before_collapse['speaker']==(None if case=='no_collapse' else 'mira')
    assert [q['speaker'] for q in on_waking]==(['mira','mira'] if case=='recovered' else [None,None])
    if case=='recovered':
        assert before_collapse['basis']=='verified_cast_report'
        assert [p['block'] for p in before_collapse['attribution_witness']['parts']]==['0','1','2']
        assert all(q['basis']=='verified_cast_report' for q in on_waking)
        assert all([p['block'] for p in q['attribution_witness']['parts']]==list(map(str,range(len(strings))))
                   for q in on_waking)
        assert any(u['text']=='she said.' and u['cast']['speaker']=='narrator' for u in result['utterances'])


@pytest.mark.parametrize(('case','expected'),[
    ('recovery_exchange',('mira','mira','ivo')),
    ('unrelated_claim',(None,None,None)),
    ('different_reaction',(None,None,None)),
    ('new_participant',('mira','mira',None)),
    ('unattributed_interruption',('mira','mira',None)),
    ('different_direction',('mira','mira',None)),
    ('different_reply',('mira','mira',None)),
    ('no_joint_action',('mira','mira',None)),
])
def test_recovery_exchange_keeps_rebuff_and_assent_with_the_two_established_speakers(case, expected):
    witness = 'The window is open.' if case=='unrelated_claim' else 'I managed to get you out.'
    reaction = 'He grimaced.' if case=='different_reaction' else 'She grimaced.'
    pause = 'Nora entered the room.' if case=='new_participant' else 'He folded his arms.'
    recollection = '“The train must be late.”' if case=='unattributed_interruption' else '“I blacked out when the lift stopped.”'
    instruction = 'You forgot your coat.' if case=='different_direction' else 'Just leave this to me, okay?'
    reply = 'Did it?' if case=='different_reply' else 'I’ll do that.'
    next_action = 'She stayed behind.' if case=='no_joint_action' else 'They walked out through the porch.'
    strings = (
        'Mira moved away from him, shaking.',
        '“Hold on,” she gasped. “I feel as though I might—”',
        'She passed out.',
        'He sat beside the door and waited.',
        'After a while she came round. She looked at him. “How long was I out?” she asked. “My head hurts.”',
        f'“Are you hurt?” said Ivo. “{witness}”',
        f'“Nonsense!” {reaction} “I could have handled it.”',
        pause,
        recollection,
        '“…” He blinked.',
        f'She shrugged. “It is only a scratch.” She sighed. “{instruction}”',
        f'“{reply}”',
        next_action,
    )
    doc = Document('The lift','text','after-the-lift',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    config = {'roles':{'mira':{'label':'Mira'},'ivo':{'label':'Ivo'},'nora':{'label':'Nora'}}}
    result = plan(doc,{'full_cast':config})
    selected = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block'] in ('6','11')]
    assert tuple(q['speaker'] for q in selected)==expected
    if case=='recovery_exchange':
        assert all(q['basis']=='verified_cast_report' for q in selected)
        assert [p['block'] for p in selected[-1]['attribution_witness']['parts']]==list(map(str,range(len(strings))))
        assert any(u['text']==reaction and u['cast']['speaker']=='narrator' for u in result['utterances'])
        assert any(u['text']==next_action and u['cast']['speaker']=='narrator' for u in result['utterances'])


@pytest.mark.parametrize(('case','owner'),[
    ('exact_echo','mara'),
    ('different_echo',None),
    ('different_actor',None),
    ('third_participant',None),
    ('different_request',None),
])
def test_named_voice_and_prompted_echo_keep_prose_in_narrator(case, owner):
    answer = 'Stay close.' if case=='different_echo' else 'Stand together.'
    hesitation = 'She started away. She sighed.' if case=='different_actor' else 'He started away. He sighed.'
    if case=='third_participant':
        hesitation = 'He started away. Nora entered. He sighed.'
    command = 'Go to the gate,' if case=='different_request' else 'Repeat it,'
    beat = 'Mara’s faint voice drifted from the loft.'
    gesture = 'She waited for him. Finally, he nodded.'
    strings = (
        f'"Watch out.” {beat} "Stand together!"',
        gesture,
        f'“{command}” Mara insisted.',
        hesitation,
        f'“{answer}”',
        '"That’s it!”',
        'He listened by the stairs.',
    )
    doc = Document('The loft','text','stand-together',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    result = plan(doc,{'full_cast':{'roles':{'mara':{'label':'Mara'},'nora':{'label':'Nora'}}}})
    fragments = result['full_cast']['quotation_fragments']
    assert [q['speaker'] for q in fragments if q['parts'][0]['block']=='0']==['mara','mara']
    reaction, = [q for q in fragments if q['parts'][0]['block']=='5']
    assert reaction['speaker']==owner
    assert any(beat in u['text'] and u['cast']['speaker']=='narrator' for u in result['utterances'])
    assert any(gesture==u['text'] and u['cast']['speaker']=='narrator' for u in result['utterances'])
    if owner:
        assert reaction['basis']=='verified_cast_report'
        assert [part['block'] for part in reaction['attribution_witness']['parts']]==list(map(str,range(6)))


@pytest.mark.parametrize('case',[
    'missing_opener','balanced','different_topic','different_reporter','unnamed_observer',
])
def test_named_participants_confirm_a_reported_inspection_through_the_question(case):
    question = '“How can you tell?”' if case=='balanced' else 'How can you tell?"'
    narrator = 'The stone door shook. The last gear—' if case=='different_topic' else 'The red weights slipped down. The last one—'
    answer = '“My calibration,” she said. “I can see the weights shifting.”' if case=='different_reporter' else (
        '“My calibration,” he said. “I can see the weights shifting.”')
    follow = 'The lamp lit the corridor.' if case=='unnamed_observer' else 'The lamp followed Felix, lighting him as he walked.'
    strings = (
        '“It’s heavy,” he told her. “The balance changes as it turns.”',
        question,
        answer,
        '“Do tell.”',
        narrator+'“',
        '“The back wheel is the worst.”',
        '“Got it,” Lina said. “So you take the handle?”',
        'He nodded.',
        follow,
    )
    doc = Document('The lift','text','weight-shift',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    roles = {'felix':{'label':'Felix'},'lina':{'label':'Lina'}}
    result = plan(doc,{'full_cast':{'roles':roles}})
    selected = [q for q in result['full_cast']['quotation_fragments'] if int(q['parts'][0]['block'])<6]
    if case in ('missing_opener','balanced'):
        assert [q['speaker'] for q in selected]==['felix','felix','lina','felix','felix','lina','felix']
        assert selected[2]['parts']==[{'block':'1','start':0,'end':len(question)}]
        assert selected[2].get('missing_opening',False)==(case=='missing_opener')
        assert [p['block'] for p in selected[-1]['attribution_witness']['parts']]==list(map(str,range(len(strings))))
        assert any(u['text'].startswith(narrator) and u['cast']['speaker']=='narrator' for u in result['utterances'])
        assert any(u['text']=='he told her.' and u['cast']['speaker']=='narrator' for u in result['utterances'])
    else:
        assert not any(q.get('basis')=='verified_cast_report' for q in selected)


@pytest.mark.parametrize('case',[
    'different_expectation','same_expectation','different_reporter','missing_name','new_participant',
])
def test_comparative_question_and_affirmation_follow_the_named_pair(case):
    action = 'He set his wrench on the bench.' if case=='missing_name' else 'Felix set his wrench on the bench.'
    question = '“You said the lock was easier than this?”' if case=='same_expectation' else (
        '“You said the lock was much harder than this?”')
    tag = 'she murmured.' if case=='different_reporter' else 'he murmured.'
    strings = (
        action,
        'Nora entered the workshop.' if case=='new_participant' else 'The latch fell open.',
        'He looked over at Lina. Lina looked back at him.',
        '“Really?” he said. “That was surprisingly easy.”',
        'Lina blinked at him. “What?”',
        question,
        '“… yes?”',
        f'“Good,” {tag} “I can do the others.”',
    )
    doc = Document('The old lock','text','comparative-question',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    roles = {name.lower():{'label':name} for name in ('Felix','Lina','Nora')}
    result = plan(doc,{'full_cast':{'roles':roles}})
    chosen = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block'] in ('5','6')]
    if case=='different_expectation':
        assert [q['speaker'] for q in chosen]==['felix','lina']
        assert all(q['basis']=='verified_cast_report' for q in chosen)
        assert [p['block'] for p in chosen[-1]['attribution_witness']['parts']]==list(map(str,range(len(strings))))
    else:
        assert not any(q.get('basis')=='verified_cast_report' for q in chosen)


@pytest.mark.parametrize('case',['continuation','spoken_interruption','new_participant'])
def test_comparative_exchange_can_continue_after_a_silent_beat(case):
    motion = 'She held up her hands. He walked away to the bench.'
    if case=='new_participant':
        motion = 'She held up her hands. Nora entered. He walked away to the bench.'
    pause = '“Of course.”' if case=='spoken_interruption' else '“…”'
    strings = (
        'Felix set his wrench on the bench.',
        'He looked over at Lina. Lina looked back at him.',
        '“Really?” He said. “That was surprisingly easy.”',
        'Lina blinked at him. “What?”',
        '“You said the lock was much harder than this?”',
        '“… yes?”',
        '“Good,” he murmured. “Time will tell.”',
        motion,
        '“Wait, you really want it to be harder?” she called.',
        pause,
        '“Are you serious?”',
    )
    doc = Document('The old lock','text','comparison-followup',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    roles = {name.lower():{'label':name} for name in ('Felix','Lina','Nora')}
    result = plan(doc,{'full_cast':{'roles':roles}})
    fragments = result['full_cast']['quotation_fragments']
    continuation = [q for q in fragments if q['parts'][0]['block']=='6'][-1]
    renewed = [q for q in fragments if q['parts'][0]['block'] in ('8','10')]
    assert continuation['speaker']=='felix' and continuation['basis']=='verified_cast_report'
    if case=='continuation':
        assert [q['speaker'] for q in renewed]==['lina','lina']
        assert [p['block'] for p in renewed[-1]['attribution_witness']['parts']]==list(map(str,range(len(strings))))
        silence, = [q for q in fragments if q['parts'][0]['block']=='9']
        assert not silence.get('attribution_witness')
        assert any(u['text']=='she called.' and u['cast']['speaker']=='narrator' for u in result['utterances'])
    else:
        assert not any(q.get('basis')=='verified_cast_report' for q in renewed)


@pytest.mark.parametrize('case',['clarified','unnamed_listener','new_speaker','different_report'])
def test_clarified_expectation_uses_names_in_its_own_scene(case):
    asker = 'He' if case=='unnamed_listener' else 'Felix'
    closing_speaker = 'Nora' if case=='new_speaker' else 'Lina'
    report = 'he said' if case=='different_report' else 'she said'
    strings = (
        'Lina was sorting through the drawings. When he examined them, he saw three signatures.',
        '“I thought so,” she said.',
        '“What?”',
        f'“I had a feeling you knew the artist,” {report}, smiling. “I expected we’d find these here.”',
        f'“I remember the old shop,” said {closing_speaker}.',
        f'{asker} understood what she meant.',
    )
    doc = Document('The drawings','text','clarifying-expectation',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    roles = {name.lower():{'label':name} for name in ('Felix','Lina','Nora')}
    result = plan(doc,{'full_cast':{'roles':roles}})
    chosen = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block'] in ('1','2')]
    if case=='clarified':
        assert [q['speaker'] for q in chosen]==['lina','felix']
        assert all(q['basis']=='verified_cast_report' for q in chosen)
        assert [p['block'] for p in chosen[-1]['attribution_witness']['parts']]==list(map(str,range(len(strings))))
    else:
        assert not any(q.get('basis')=='verified_cast_report' for q in chosen)


@pytest.mark.parametrize('case',['finds_piece','different_searcher','different_withdrawal','different_rejoinder'])
def test_named_reconsideration_continues_into_a_container_discovery(case):
    acted = 'He reached into the box.' if case=='different_searcher' else 'She reached into the box.'
    withdrew = 'He lifted the piece out.' if case=='different_withdrawal' else 'She lifted the piece out.'
    opening = '“Can you open the lid?”' if case=='different_rejoinder' else '“Looks too intricate, doesn’t it?”'
    beat = 'Mara bit her lower lip.'
    strings = (
        '“You think it’s fake?” He said. “Mass produced?”',
        f'{opening} {beat} “I suspect the maker hid a mark.”',
        acted,
        '“I can feel something—”',
        withdrew,
    )
    doc = Document('The cedar box','text','reconsidered-reply',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    result = plan(doc,{'full_cast':{'roles':{'mara':{'label':'Mara'},'ivo':{'label':'Ivo'}}}})
    quotes = result['full_cast']['quotation_fragments']
    leading,continuation = [q for q in quotes if q['parts'][0]['block']=='1']
    discovery, = [q for q in quotes if q['parts'][0]['block']=='3']
    assert (continuation.get('basis')=='verified_cast_report')==(case!='different_rejoinder')
    assert (discovery.get('basis')=='verified_cast_report')==(case=='finds_piece')
    if case=='finds_piece':
        assert leading['speaker']==continuation['speaker']==discovery['speaker']=='mara'
        assert [p['block'] for p in discovery['attribution_witness']['parts']]==list(map(str,range(len(strings))))
        assert any(u['text']==beat and u['cast']['speaker']=='narrator' for u in result['utterances'])


@pytest.mark.parametrize('case',['echoed','different_label','unrelated_question','different_listener'])
def test_named_reaction_between_a_printed_term_and_its_followup_questions(case):
    plate = 'The plate read Cauldron Depot.' if case=='different_label' else 'The plate read Caldera Station.'
    followup = 'Is anyone coming?' if case=='unrelated_question' else 'There are other stations?'
    listener = 'Lina' if case=='different_listener' else 'Mara'
    reaction = 'Ivo blinked.'
    strings = (
        plate,
        '“That’s strange,” said Mara.',
        f'“Caldera Station?” {reaction} “{followup}”',
        f'{listener} looked at him. “Of course. There’s one on the other side of town.”',
    )
    doc = Document('The plate','text','echoed-term',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    roles = {name.lower():{'label':name} for name in ('Ivo','Mara','Lina')}
    result = plan(doc,{'full_cast':{'roles':roles}})
    questions = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='2']
    if case=='echoed':
        assert [q['speaker'] for q in questions]==['ivo','ivo']
        assert all(q['basis']=='verified_cast_report' for q in questions)
        assert [p['block'] for p in questions[-1]['attribution_witness']['parts']]==list(map(str,range(len(strings))))
        assert any(u['text']==reaction and u['cast']['speaker']=='narrator' for u in result['utterances'])
    else:
        assert not any(q.get('basis')=='verified_cast_report' for q in questions)


@pytest.mark.parametrize('case',[
    'confirmed','different_capability_actor','different_requester','ambiguous_given_name',
    'different_status','declined','profile_has_other_name','undocumented_request','prior_revision',
])
def test_capability_reply_and_membership_follow_the_named_participants(case):
    tag = 'she said.' if case=='different_capability_actor' else 'he said.'
    person = 'Nora Mars' if case=='different_requester' else 'Lina Mora'
    status = 'Team: Repair Crew' if case=='different_status' else 'Team: Survey Team'
    acceptance = 'He declined.' if case=='declined' else 'He accepted.'
    profile = 'Nora Mars' if case=='profile_has_other_name' else person
    prompt = 'You can accept a membership request here.' if case=='undocumented_request' else 'Accept? (Y/N)'
    strings = (
        'The label read Old Channel.',
        '“That’s strange,” said Lina.',
        '“Old Channel?” Ivo blinked. “Are there other channels?”',
        'Lina looked at him. “Of course. It’s a separate route.”',
        f'“No idea,” {tag} “But neither of us can read it. You know any codes?”',
        'She shook her head. “I wonder how much the library would pay for it…”',
        'He offered to sell it and split the money, but she shook her head.',
        '“Nah. I’m part of your team now. Wait…” She tapped her forehead. “I forgot to request it. Here—”',
        f'{person} requests to join the Survey Team (A)',
        prompt,
        acceptance,
        profile,
        'Level 18',
        status,
        '“Great!” She smiled. “Now we can work together.” She packed the chart.',
    )
    doc = Document('The chart','text','membership-evidence',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    roles = {name.lower():{'label':name} for name in ('Ivo','Lina','Nora')}
    if case=='ambiguous_given_name':
        roles['another_lina'] = {'label':'Lina Moss'}
    policy = {'full_cast':{'roles':roles}}
    result = plan(doc,policy,rule_revision='faithful-286') if case=='prior_revision' else plan(doc,policy)
    fragments = result['full_cast']['quotation_fragments']
    capability = [q for q in fragments if q['parts'][0]['block'] in ('4','5')]
    membership = [q for q in fragments if q['parts'][0]['block'] in ('7','14')]
    if case in ('different_capability_actor','prior_revision'):
        assert not any(q.get('basis')=='verified_cast_report' for q in capability)
    else:
        assert [q['speaker'] for q in capability]==['ivo','ivo','lina']
        assert all(q['basis']=='verified_cast_report' for q in capability)
    if case=='confirmed':
        assert [q['speaker'] for q in membership]==['lina']*4
        assert all(q['basis']=='verified_cast_report' for q in membership)
        assert [p['block'] for p in membership[-1]['attribution_witness']['parts']]==list(map(str,range(len(strings))))
        for position in range(8,14):
            assert any(str(position) in row['sources'] and row['cast']['speaker']=='narrator'
                       for row in result['utterances'])
    else:
        assert not any(q.get('basis')=='verified_cast_report' for q in membership)


@pytest.mark.parametrize('case',[
    'continued_chapter','same_chapter','scene_break','different_inspector','different_action','no_expression',
])
def test_instruction_tracks_a_continued_inspection_without_inheriting_a_new_scene(case):
    seam = 'The glass was warm.' if case=='same_chapter' else 'Chapter 2'
    before_seam = '***' if case=='scene_break' else 'Something shifted under the lens.'
    inspector = 'She' if case=='different_inspector' else 'He'
    action = 'step back' if case=='different_action' else 'focus'
    expression = 'She gathered the loose papers.' if case=='no_expression' else 'She had a funny look on her face.'
    strings = (
        '“I’ll see,” said Felix.',
        'He turned his attention to the lens.',
        before_seam,
        seam,
        f'{inspector} inspected it.',
        'Its surface was scratched.',
        '“Look…” Lina came over. “Is that the test lens?”',
        '“How do you use it?”',
        '“You have to practice focusing. You have to get the angle right.”',
        f'“So I have to… {action}?” What did that even mean?',
        '“You have to focus. A lot.” She nodded.',
        '“Hmm,” he said.',
        expression,
        '“What?”',
        '“I’m trying,” she said slowly, “Not to make a joke.”',
    )
    blocks = [Block(str(i),line,{},role='heading' if i==3 and case!='same_chapter' else 'body',
                    chapter='The front room' if i<3 or case=='same_chapter' else 'The back room')
              for i,line in enumerate(strings)]
    doc = Document('The lens','text','object-instructions',blocks)
    roles = {name.lower():{'label':name} for name in ('Felix','Lina')}
    result = plan(doc,{'full_cast':{'roles':roles}})
    quotes = result['full_cast']['quotation_fragments']
    instruction = [q for q in quotes if 7<=int(q['parts'][0]['block'])<=11]
    concern, = [q for q in quotes if q['parts'][0]['block']=='13']
    if case in ('continued_chapter','same_chapter','no_expression'):
        assert [q['speaker'] for q in instruction]==['felix','lina','felix','lina','felix']
        assert all(q['basis']=='verified_cast_report' for q in instruction)
        assert [p['block'] for p in instruction[-1]['attribution_witness']['parts']]==list(map(str,range(12)))
        assert any('What did that even mean?' in u['text'] and u['cast']['speaker']=='narrator'
                   for u in result['utterances'])
        if case=='no_expression':
            assert concern.get('basis')!='verified_cast_report'
        else:
            assert concern['speaker']=='felix' and concern['basis']=='verified_cast_report'
    else:
        assert not any(q.get('basis')=='verified_cast_report' for q in (*instruction,concern))


@pytest.mark.parametrize('case',['valid','different_opener','unrelated_phrase','different_audience'])
def test_offers_retain_their_named_speaker_across_reported_incidents(case):
    opener = 'Neil' if case=='different_opener' else 'Miles'
    ended = 'He waited for a reply.' if case=='unrelated_phrase' else 'He forced out that last word.'
    objector = 'Mara' if case=='different_audience' else 'Dora'
    strings = (
        '“I’m listening,” said Dora.',
        'Miles Gray crossed the office.',
        'Gray drew a deep breath.',
        f'{opener} spoke first. His voice was very quiet.',
        '"You did well,” he said to Dora. "The panel agrees.”',
        'He spoke the words reluctantly.',
        '“There is more,” Gray continued. “Read the list.”',
        '“I have an offer to make you. My firm will pay the travel costs.”',
        ended,
        '“I see,” said Dora.',
        '“This way,” continued Gray, “everyone saves time.”',
        '“Yes,” said Gray, blinking as though he just remembered she was there. “This raises a final point.”',
        'He pointed at Dora. “You would need to sign today.”',
        '“Then I refuse that too.”',
        f'Gray twitched. He stared in disbelief, as though he couldn’t believe {objector} had refused. “Do you understand what you are risking?”',
        '“I am ready to leave,” said Dora.',
    )
    doc = Document('The panel','text','offer-negotiation',[Block(str(i),line,{}) for i,line in enumerate(strings)])
    roles = {name.lower():{'label':name} for name in ('Gray','Dora','Neil','Mara')}
    result = plan(doc,{'full_cast':{'roles':roles}})
    quotes = result['full_cast']['quotation_fragments']
    by_block = {str(i):[q for q in quotes if q['parts'][0]['block']==str(i)] for i in (4,7,11,14)}
    assert [q.get('basis')=='verified_cast_report' for q in by_block['4']]==[case!='different_opener']*2
    assert (by_block['7'][0].get('basis')=='verified_cast_report')==(case!='unrelated_phrase')
    assert by_block['11'][1].get('basis')=='verified_cast_report'
    assert (by_block['14'][0].get('basis')=='verified_cast_report')==(case!='different_audience')
    if case=='valid':
        assert all(q['speaker']=='gray' for fragments in by_block.values() for q in fragments)
        assert any('he said to Dora.' in row['text'] and row['cast']['speaker']=='narrator'
                   for row in result['utterances'])


@pytest.mark.parametrize('report', ['said Mira, smiling.','said Mira, wryly smirking.','sighed Mira.',
                                    'said Mira Vale, faintly amused.','said Mira, alarmed.'])
def test_named_delivery_and_its_actions_remain_outside_the_spoken_turn(report):
    lead,rest = '“I see,”','“We can still use the stairs.”'
    passage = f'{lead} {report} {rest}'
    doc = Document('The tower','text','named-delivery-aside',[
        Block('speech',passage,{}),
        Block('reply','“Let me go first,” said Elsie.',{}),
    ])
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    spoken = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='speech']
    actor = 'Mira Vale' if 'Mira Vale' in report else 'Mira'
    assert [labels.get(q['speaker']) for q in spoken]==[actor,actor]
    assert [passage[q['parts'][0]['start']:q['parts'][0]['end']] for q in spoken]==[lead,rest]
    assert [u['cast']['speaker'] for u in result['utterances'] if report in u['text']]==['narrator']


@pytest.mark.parametrize('report', ['Mira sighed.', 'said Mira, reaching for Vera.', 'said Mira, faintly amused.'])
def test_delivery_asides_do_not_attach_a_different_speakers_reply(report):
    passage = f'“I see.” {report} “We can still use the stairs,” said Vera.'
    doc = Document('The tower','text','competing-delivery-aside',[Block('speech',passage,{})])
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert labels[cast['quotation_fragments'][-1]['speaker']]=='Vera'
    assert [u['cast']['speaker'] for u in result['utterances'] if report in u['text']]==['narrator']


@pytest.mark.parametrize(('first','tag','expected'), [
    ('“Get back!”','Mira Vale screeched, her voice breaking.','Mira Vale'),
    ('“Get back!”','Mira shrieked.','Mira'),
    ('“Get back!”','The door screeched on its hinges.',None),
    ('“I see.”','Mira shrieked when she saw the rat.',None),
])
def test_named_outcry_keeps_the_tag_with_the_narrator(first,tag,expected):
    doc = Document('The tower','text','named-outcry',[Block('speech',f'{first} {tag}',{})])
    prior = plan(doc,{'full_cast':True},rule_revision='faithful-352')
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    quote, = cast['quotation_fragments']
    labels = {row['id']:row['label'] for row in cast['roles']}
    assert prior['full_cast']['quotation_fragments'][0]['speaker'] is None
    assert labels.get(quote['speaker'])==expected
    assert all(row['cast']['speaker']=='narrator' for row in result['utterances'] if tag in row['text'])


@pytest.mark.parametrize(('text','wording','kind'), [
    ('Lena shrugged as though saying, ‘Go ahead’.','‘Go ahead’','unspoken'),
    ('She was about to say, “I can help,” but she didn’t need to.','“I can help,”','unspoken'),
    ('It was what Lena called ‘the second entrance.’','‘the second entrance.’','quoted_label'),
    ('Lena decided to call it “the second entrance.”','“the second entrance.”','quoted_label'),
    ('She assumed it meant ‘the upstairs room’.','‘the upstairs room’','quoted_label'),
    ('‘The upstairs room’ now was little more than a closet.','‘The upstairs room’','quoted_label'),
])
def test_embedded_labels_and_withheld_words_stay_with_the_narrator(text,wording,kind):
    from audiobook import cast_analysis
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis

    source = text+' “Use this door,” said Lena.'
    doc = Document('The stairs','text','embedded-quotation',[Block('body',source,{})])
    result = plan(doc,{'full_cast':True})
    embedded,direct = result['full_cast']['quotation_fragments']
    use = embedded['narrative_use']
    assert use['kind']==kind and embedded['speaker'] is None
    assert wording in source[use['source']['start']:use['source']['end']]
    assert direct['basis']=='explicit_reporting_clause'
    assert [u['cast']['speaker'] for u in result['utterances'] if wording in u['text']]==['narrator']
    analysis = Analysis(doc,{},shared_speech=True,identity_revision=for_rules(result['rule_revision']))
    assert embedded['id'] not in {q['id'] for q in cast_analysis.targets(analysis)}


@pytest.mark.parametrize('source', [
    'Lena shrugged before saying, “I can help.”',
    'She was about to say, “I can help,” but then she spoke louder.',
    'She was about to say, “I can help,” but he didn’t need to.',
    '“Go upstairs,” Lena called.',
])
def test_embedded_prose_cues_leave_possible_spoken_words_available(source):
    doc = Document('The stairs','text','speech-prose-boundary',[Block('body',source,{})])
    quote, = plan(doc,{'full_cast':True})['full_cast']['quotation_fragments']
    assert 'narrative_use' not in quote


@pytest.mark.parametrize(('description','label'), [
    ('the wanderer slowly','the wanderer'),
    ('the night orderly','the night orderly'),
    ('the stranger quietly','the stranger'),
])
def test_report_manner_does_not_create_an_extra_character(description,label):
    source = f'“Yes,” said {description}, “it is too late.”'
    doc = Document('The passage','text','role-manner-boundary',[Block('body',source,{})])
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    roles = {row['id']:row['label'] for row in cast['roles']}
    assert [roles.get(q['speaker']) for q in cast['quotation_fragments']]==[label,label]
    assert [u['cast']['speaker'] for u in result['utterances'] if description in u['text']]==['narrator']


@pytest.mark.parametrize(('text','expected'), [
    ('Their captain, a wiry woman named Elise in a blue coat, took one look at him and said, "Stay there."', 'Elise'),
    ('His guide, a young man named Ezra, replied: “There is another way.”', 'Ezra'),
    ('Their captain, a woman named Elise in a blue coat, nodded. "Stay there," said Rosa.', 'Rosa'),
    ('“Silence!” spat Nadia. “Listen carefully.”', 'Nadia'),
    ('“Try again,” said Nadia. Roz spat on the floor.', 'Nadia'),
])
def test_printed_name_in_an_appositive_or_vocal_report_is_an_exact_speaker(text,expected):
    source = Document('A warning','text','embedded-speaker-description',[Block('body',text,{})])
    result = plan(source,{'full_cast':True})
    full_cast = result['full_cast']
    roles = {r['id']:r['label'] for r in full_cast['roles']}
    assert full_cast['quotation_fragments']
    assert all(roles.get(q['speaker'])==expected for q in full_cast['quotation_fragments'])
    for row in result['utterances']:
        if row['text'].startswith(('Their captain','His guide','spat Nadia','said Nadia','Roz spat')):
            assert row['cast']['speaker']=='narrator'


@pytest.mark.parametrize('disambiguation', ['', 'Elder Vale turned to Vale. '])
def test_an_elder_title_requires_a_locally_printed_name_and_no_distinct_participant(disambiguation):
    text = '“Hold,” spat Vale. '+disambiguation+'“Hear me out,” said Elder Vale.'
    source = Document('A council','text','elder-title',[Block('body',text,{})])
    result = plan(source,{'full_cast':True})
    full_cast = result['full_cast']
    quotes = full_cast['quotation_fragments']
    assert len(quotes)==2
    assert (quotes[0]['speaker']==quotes[1]['speaker'])==(not disambiguation)


def test_a_named_trailing_report_identifies_the_speaker_of_a_contiguous_turn():
    talk = '“The road looks clear,” he said nervously. "Except for those lights…"'
    doc = Document('The road','text','trailing-speech-report',[
        Block('talk',talk,{}),
        Block('report','Felix trailed off. Mara looked up.',{}),
    ])
    result = plan(doc,{'full_cast':True})
    full_cast = result['full_cast']
    roles = {row['id']:row['label'] for row in full_cast['roles']}
    assert [roles.get(q['speaker']) for q in full_cast['quotation_fragments']]==['Felix','Felix']
    assert [u['cast']['speaker'] for u in result['utterances'] if 'he said' in u['text'] or 'trailed off' in u['text']]==[
        'narrator','narrator']


def test_a_named_trailing_report_preserves_a_different_explicit_speaker():
    text = '“The road looks clear,” said Mara. “Except for those lights…”'
    doc = Document('The road','text','trailing-speech-conflict',[
        Block('talk',text,{}),
        Block('report','Felix trailed off.',{}),
    ])
    result = plan(doc,{'full_cast':True})
    full_cast = result['full_cast']
    roles = {row['id']:row['label'] for row in full_cast['roles']}
    assert roles[full_cast['quotation_fragments'][0]['speaker']]=='Mara'
    assert all(roles.get(q['speaker'])!='Felix' for q in full_cast['quotation_fragments'])


@pytest.mark.parametrize('tag',['Nora drawled.','drawled Nora.'])
def test_a_named_drawl_retains_its_reporting_words_in_prose(tag):
    text = f'"I see," {tag} She put down the letter.'
    source = Document('A passage','text','drawled-report',[Block('body',text,{})])
    result = plan(source,{'full_cast':True})
    cast = result['full_cast']
    quote, = cast['quotation_fragments']
    assert next(role['label'] for role in cast['roles'] if role['id']==quote['speaker'])=='Nora'
    assert [u['cast']['speaker'] for u in result['utterances'] if tag in u['text']]==['narrator']


@pytest.mark.parametrize('acknowledges',[True,False])
def test_addressed_epithet_requires_acknowledgment_by_the_named_listener(acknowledges):
    reply = '"Yes," said Felix. He stood, and looked at Mara with calm gray eyes. "You’re the one they call Winter Fox."'
    blocks = [
        Block('initial','"Are you joining?" said Mara.',{}),
        Block('address',reply,{}),
        Block('ack','Mara nodded.' if acknowledges else 'Rosa nodded.',{}),
        Block('epithet','"Only when it suits me," said the Winter Fox.',{}),
    ]
    doc = Document('The door','text','addressed-epithet',blocks)
    discovery = plan(doc,{'full_cast':True})['full_cast']
    actors = {role['id']:role['label'] for role in discovery['roles']}
    first,last = (discovery['quotation_fragments'][i] for i in (0,-1))
    assert actors[first['speaker']]=='Mara'
    assert (first['speaker']==last['speaker'])==acknowledges


@pytest.mark.parametrize('case',['admitted','name_discovery','second_visitor','second_voice',
                                  'wrong_name','different_host','told_to_wait','no_knock',
                                  'conflicting_introduction'])
def test_admitted_visitors_first_call_keeps_the_role_confirmed_at_introduction(case):
    signal = 'The clock ticked.' if case=='no_knock' else 'There was a knock at the outer door.'
    aside = 'came a voice, and another voice answered.' if case=='second_voice' else 'came a voice, soft and uneven.'
    permission = 'Wait outside.' if case=='told_to_wait' else 'Come inside.'
    visitor = 'Another courier stepped through.' if case=='second_visitor' else 'The others quietly put down their pens.'
    host = 'Eli' if case=='different_host' else 'Vera'
    name = 'Rina' if case=='wrong_name' else 'Lena'
    introduction = '“Ma’am, I’m Lena, ma’am. Lena Ortiz,” said Rina.' if case=='conflicting_introduction' else (
        '“Ma’am, I’m Lena, ma’am. Lena Ortiz.”')
    paragraphs = {
        'signal':signal,
        'call':f'“Ma’am?” {aside} “I have the letter.”',
        'admission':f'“Oh,” said Vera. She pushed her spectacles up. “{permission}”',
        'entry':'The door opened, and a young courier stepped through.',
        'bridge':visitor,
        'introduction':introduction,
        'reply':f'{host} smiled. “Thank you, {name}.”',
    }
    if case not in ('name_discovery','conflicting_introduction'):
        paragraphs['later'] = '“I can wait,” said Lena.'
    doc = Document('The study','text','voice-admitted-through-a-door',[
        Block(block,text,{}) for block,text in paragraphs.items()
    ])
    result = plan(doc,{'full_cast':{'roles':{'eli':{'label':'Eli'}}}})
    cast = result['full_cast']
    call = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='call']
    intro, = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='introduction']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert len(call)==2
    if case in ('admitted','name_discovery'):
        assert [labels[q['speaker']] for q in (*call,intro)]==['Lena']*3
        assert intro['identity_evidence']['kind']=='spoken_self_name'
        assert all(q['speaker']==intro['speaker'] for q in call)
        assert [part['block'] for part in call[0]['attribution_witness']['parts']]==list(paragraphs)[:7]
        assert [(line['text'],line['cast']['label']) for line in result['utterances']
                if any(word in line['text'] for word in ('uneven','stepped through','put down their pens','smiled.'))]==[
                    ('came a voice, soft and uneven.','Narrator'),
                    ('The door opened, and a young courier stepped through.','Narrator'),
                    ('The others quietly put down their pens.','Narrator'),
                    ('Vera smiled.','Narrator'),
                ]
    else:
        assert all(q['speaker'] is None and 'attribution_witness' not in q for q in call)
        if case=='conflicting_introduction':
            assert labels[intro['speaker']]=='Rina' and 'Lena' not in labels.values()


@pytest.mark.parametrize('case',['recorded','same_scene','echo','silent','duplicate','different_words'])
def test_recorded_quote_uses_one_exact_source_occurrence(case):
    cue = 'He remembered her words—' if case=='echo' else 'The last words the tape captured—'
    heard = 'They watched her lips move.' if case=='silent' else 'They heard her voice clearly.'
    recorded = "It's time to close both gates before dawn." if case=='different_words' else (
        "It's time to close both gates before sunrise.")
    blocks = [Block('original','Mira said, “It’s time to close both gates before sunrise.”',{})]
    if case=='duplicate':
        blocks.append(Block('other','Leo said, “It’s time to close both gates before sunrise.”',{}))
    if case!='same_scene':
        blocks.append(Block('heading','Chapter Two',{'role':'heading'}))
    blocks += [
        Block('start','They played back the tape.',{}),
        Block('sound',heard,{}),
        Block('playback',f'{cue}“{recorded}”',{}),
    ]
    result = plan(Document('The gates','text','recorded-quotation',blocks),{'full_cast':{}})
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    quote, = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='playback']
    if case in ('recorded','same_scene'):
        assert labels[quote['speaker']]=='Mira' and quote['basis']=='verified_cast_report'
        assert [part['block'] for part in quote['attribution_witness']['parts']]==[
            'original','start','sound','playback']
        assert [(u['text'],u['cast']['label']) for u in result['utterances'] if cue in u['text']]==[
            (cue,'Narrator')]
    else:
        assert quote.get('basis')!='verified_cast_report'


@pytest.mark.parametrize('reveal,expected',[
    ('She turned—it was Anika, running toward her.','Anika'),
    ('She looked up—it was Anika.','Anika'),
    ('She turned—it sounded like Anika.','a voice'),
    ('She turned. Anika was running toward her.','a voice'),
])
def test_inverted_anonymous_call_uses_a_direct_visual_identification(reveal,expected):
    source = f'“Wait for me!” cried a voice. {reveal}'
    doc = Document('The station','text','visually-identified-voice',[Block('body',source,{})])
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    quote, = cast['quotation_fragments']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert labels[quote['speaker']]==expected
    if expected=='Anika':
        mention = quote['mention']
        assert source[mention['start']:mention['end']]=='Anika'
    assert [(line['text'],line['cast']['label']) for line in result['utterances']]==[
        ('“Wait for me!”',expected),(f'cried a voice. {reveal}','Narrator')]


@pytest.mark.parametrize('beat,expected',[
    ('His grin was sheepish.','mateo'),
    ('Rina smiled. His grin was sheepish.',None),
    ('Her grin was sheepish.',None),
])
def test_named_lead_in_keeps_its_follow_up_across_the_speakers_own_expression(beat,expected):
    source = f'“Well,” said Mr Mateo. {beat} “Could we try again?”'
    doc = Document('The rehearsal','text','facial-beat-after-lead-in',[Block('body',source,{})])
    result = plan(doc,{'full_cast':{'roles':{'mateo':{'label':'Mr Mateo'},'rina':{'label':'Rina'}}}})
    lead_in,question = result['full_cast']['quotation_fragments']
    assert lead_in['speaker']=='mateo'
    assert question['speaker']==expected
    if expected:
        assert question['attribution_witness']['parts'][0]['visible_sha256']==digest(source.encode())
        assert [(line['text'],line['cast']['speaker']) for line in result['utterances']]==[
            ('“Well,”','mateo'),(f'said Mr Mateo. {beat}','narrator'),('“Could we try again?”','mateo')]


@pytest.mark.parametrize('destination,introduction,linked',[
    ('Hall of Saint Anne','I’m passing through. ',True),
    ('Hall of Saint Bernard','I’m passing through. ',False),
    ('Hall of Saint Anne','I work in this district. ',False),
])
def test_scoped_visitor_and_named_traveler_link_through_the_same_distinct_destination(destination,introduction,linked):
    paragraphs = {
        'visitor':'“I came from Vermont,” said the man. He held up his hands. '
                  '“Do you know where the Hall of Saint Anne is?”',
        'break':'***',
        'named':f'“{introduction}I need directions to the {destination},” said Omar.',
    }
    source = Document('The crossroads','text','visitor-seeks-a-printed-destination',[
        Block(block,words,{}) for block,words in paragraphs.items()])
    result = plan(source,{'full_cast':True})['full_cast']
    labels = {role['id']:role['label'] for role in result['roles']}
    visitor,question,named = result['quotation_fragments']
    assert labels[named['speaker']]=='Omar'
    assert labels[visitor['speaker']]==('Omar' if linked else 'the man')
    assert visitor['speaker']==question['speaker']
    aliases = [row for row in result.get('identity_links',()) if row.get('basis')=='repeated_named_destination']
    if linked:
        link, = aliases
        assert link['role']==named['speaker']
        assert [row['block'] for row in link['evidence']]==['visitor','break','named']
        assert all('the man' not in role.get('aliases',()) for role in result['roles'])
    else:
        assert not aliases


@pytest.mark.parametrize('match',[True,False])
def test_demonstration_across_chapters_uses_the_performer_named_during_the_same_gesture(match):
    paragraphs = [
        Block('start','A single woman stood on the stage, waiting for everyone to settle.',{}),
        Block('breath','She opened her eyes.',{}),
        Block('first','Then she said, “I am here to give a demonstration. Please watch.”',{}),
        Block('second','She paused. The crowd went quiet. “Here is my demonstration. Pay attention!”',{}),
        Block('action','She breathed out and held out her hands.',{}),
        Block('section','Chapter Two',{'role':'heading'}),
        Block('hands',"The air warmed above the Conductor’s hands.",{}),
        Block('confirmation',f'The {"Conductor" if match else "Assistant"} opened her palms.',{}),
        Block('name','“Now it is your turn,” said the Conductor.',{}),
    ]
    doc = Document('The audience','text','performers-gesture-across-heading',paragraphs)
    cast = plan(doc,{'full_cast':True})['full_cast']
    start,resumes,named = cast['quotation_fragments']
    assert named['speaker'] is not None
    if match:
        assert [q['speaker'] for q in (start,resumes)]==[named['speaker']]*2
        assert all(q['attribution_witness']['parts'][-1]['block']=='confirmation' for q in (start,resumes))
    else:
        assert all('attribution_witness' not in q for q in (start,resumes))


def test_short_clarification_uses_the_other_speaker_after_an_announced_topic():
    paragraphs = [
        Block('tease','“Only joking,” said Niko. “I have something important to tell you!”',{}),
        Block('question','“What is it?”',{}),
        Block('answer','“I’m moving abroad,” he said softly. “I hoped you’d understand.”',{}),
        Block('follow','“When are you leaving?” said Tessa.',{}),
    ]
    doc = Document('Departure','text','clarify-announced-topic',paragraphs)
    cast = plan(doc,{'full_cast':True})['full_cast']
    question, = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='question']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert labels[question['speaker']]=='Tessa' and question['basis']=='verified_cast_report'


@pytest.mark.parametrize('recognized,shown,applies',[
    ('Glass Captain','Mara',True),
    ('Harbor Captain','Mara',False),
    ('Glass Captain','Rina',False),
])
def test_full_epithet_resolves_only_the_short_title_in_the_continuing_exchange(recognized,shown,applies):
    paragraphs = {
        'other':'“The tide is turning,” said the Captain.',
        'chapter':'Chapter Two',
        'recognition':f'“You’re the {recognized}!” said Tessa.',
        'exchange':'“Stay here,” said the Captain. Her voice sounded tired. “You brought your lantern.”',
        'pause':'She raised a brow.',
        'question':'“Should I show you mine?”',
        'next_chapter':'Chapter Three',
        'action':f'{shown} raised a hand.',
        'reply':f'“Please sit,” said {shown}.',
    }
    doc = Document('The shore','text','recognized-title-at-chapter-break',[
        Block(block,line,{}) for block,line in paragraphs.items()])
    doc.metadata['authored_speakers'] = [
        {'id':'mara','label':'Mara','aliases':['Mara','the Glass Captain']},
        {'id':'rina','label':'Rina'},
    ]
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    other = next(q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='other')
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert labels[other['speaker']]=='the Captain'
    affected = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] in ('exchange','question')]
    if applies:
        assert [q['speaker'] for q in affected]==['mara']*3
        assert all(q['attribution_witness']['parts'][0]['block']=='recognition' for q in affected)
        assert all(line['cast']['speaker']=='narrator' for line in result['utterances']
                   if 'voice sounded' in line['text'] or 'raised a brow' in line['text'])
    else:
        assert all(q['speaker']!='mara' for q in affected)


@pytest.mark.parametrize('partner,competing,binds',[
    ('Eli',False,True),('Peter',False,False),('Eli',True,False),
])
def test_companions_keep_their_names_when_the_viewpoint_returns_to_the_same_group(partner,competing,binds):
    paragraphs = {
        'named_helper':'“There is the ferry,” said Lena.',
        'named_patient':'“I can see it,” said Adam.',
        'focal':'Lena kept looking for the ferry.',
        'memory':'Eli, her sweetheart and boyfriend of six years, had booked the crossing.',
        'runner':'The travelers scattered. It was the tall one who ran toward the gate.',
        'fall':'He fell down hard. A red-haired girl gasped, “No!”',
        'wounds':'The boy rolled away. He still stayed on one knee.',
        'cut':'***',
        'rescue':"Lena knelt by Adam’s side. “Get up, Adam. You’re okay.”",
        'chapter':'Chapter Two',
        'thanks':'“Thank you,” said the pretty red-haired girl.',
        'again':'She waited until the guard looked at one of the boys, this tall, lean runner, the boy with the torn coat.',
        'reply':'“We can help,” said the boy.',
        'claim':f'“My boyfriend, {partner}, knew the route,” said the red-haired girl.',
        'maybe':'Another red-haired girl joined them.' if competing else 'A bell rang in the distance.',
        'short':'“Should we leave?” said the girl timidly.',
        'warning':'“Use the other path,” said the red-haired girl.',
        'continues':'He wanted to explain to the girl what had happened.',
    }
    doc = Document('The ferry','text','named-companions-after-injury',[
        Block(block,line,{}) for block,line in paragraphs.items()])
    result = plan(doc,{'full_cast':{'roles':{'lena':{'label':'Lena'},'adam':{'label':'Adam'}}}})
    cast = result['full_cast']
    quotes = {q['parts'][0]['block']:q for q in cast['quotation_fragments']}
    assert quotes['fall']['speaker']=='lena'
    assert [p['block'] for p in quotes['fall']['attribution_witness']['parts']]==[
        'runner','fall','wounds','cut','rescue']
    if binds:
        assert quotes['reply']['speaker']=='adam'
        assert all(quotes[block]['speaker']=='lena' for block in ('thanks','claim','short','warning'))
        assert all(label not in roles.get('aliases',()) for roles in cast['roles']
                   for label in ('the boy','the red-haired girl','the girl'))
    else:
        assert quotes['reply']['speaker']!='adam'
        assert all(quotes[block]['speaker']!='lena' for block in ('thanks','claim','short','warning'))


@pytest.mark.parametrize('tag',['rumbled Inez.','Inez rumbled.'])
def test_named_rumbling_report_owns_the_adjacent_utterances(tag):
    doc = Document('The bridge','text','named-rumbling-report',[
        Block('spoken',f'“Stay put,” {tag} “The bridge is unsafe.”',{}),
        Block('noise','“Was that the bridge?” The engine rumbled.',{}),
    ])
    result = plan(doc,{'full_cast':{'roles':{'inez':{'label':'Inez'}}}})
    first,resumed,other = result['full_cast']['quotation_fragments']
    assert [first['speaker'],resumed['speaker']]==['inez','inez']
    assert other.get('basis')!='explicit_reporting_clause'
    assert all(line['cast']['speaker']=='narrator' for line in result['utterances']
               if tag in line['text'] or 'engine rumbled.' in line['text'])


@pytest.mark.parametrize('named',[True,False])
def test_recalled_parent_speech_uses_the_parent_named_in_the_later_incident(named):
    paragraphs = {
        'earlier':'“Wait here,” said Arnold.',
        'observe':'“I can see it,” said Ellis.',
        'memory':'Ellis had offered to cross the river for them. Dad never let him go without a rope.',
        'recall':'“Wait until the water comes down!” Dad had said. He meant it.',
        'heading':'Chapter Two',
        'fall':"Ellis’s body hit the bank. Arnold and Vera both stared at it.",
        'parent':'Then Ellis opened his eyes. He reached out to his shaking father.',
        'react':('Arnold choked. He stayed where he was, trembling.' if named else
                 'A few seconds passed. He stayed where he was, trembling.'),
    }
    doc = Document('The river','text','recalled-parent-in-a-later-scene',[
        Block(block,text,{}) for block,text in paragraphs.items()])
    config = {'roles':{name.lower():{'label':name} for name in ('Arnold','Ellis','Vera')}}
    result = plan(doc,{'full_cast':config})
    recalled, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='recall']
    if named:
        assert recalled['speaker']=='arnold'
        assert [p['block'] for p in recalled['attribution_witness']['parts']]==[
            'memory','recall','fall','parent','react']
    else:
        assert recalled['speaker']!='arnold'
    assert [(line['text'],line['cast']['speaker']) for line in result['utterances'] if 'Dad had said' in line['text']]==[
        ('Dad had said. He meant it.','narrator')]


@pytest.mark.parametrize('dismissed,another,links',[
    ('Owen',False,True),('Tomas',False,False),('Owen',True,False),
])
def test_the_participant_in_question_keeps_their_name_when_they_return(dismissed,another,links):
    paragraphs = {
        'name':'“Wait,” said Owen.',
        'early':'Owen studied him. “You look doubtful,” said the boy. “I’ll show you.”',
        'reference':'“So,” said Niko, “Owen tells me you found a way through.”',
        'entrance':'The door opened, and in came the boy in question. “Would you like some tea?”',
        'thanks':'“Thank you,” said Lina.',
        'request':'The boy waited beside the door. “Can I show you the map?”',
        'dismissal':f'“Later, {dismissed}!” said Niko. “We’re still talking.”',
        'departure':'“Right, sorry!” The boy hurried off.',
        'end':'Another boy showed up.' if another else 'They finished their tea.',
    }
    doc = Document('The inn','text','named-participant-in-question',[
        Block(block,line,{}) for block,line in paragraphs.items()])
    roles = {name.lower():{'label':name} for name in ('Owen','Niko','Lina','Tomas')}
    cast = plan(doc,{'full_cast':{'roles':roles}})['full_cast']
    early = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='early']
    alias = [link for link in cast.get('identity_links',[]) if link.get('basis')=='addressed_returning_speaker']
    if links:
        assert [q['speaker'] for q in early]==['owen','owen']
        link, = alias
        assert link['role']=='owen'
        assert {'reference','entrance','dismissal','departure'}<={part['block'] for part in link['evidence']}
    else:
        assert not alias
        assert all(q['speaker']!='owen' for q in early)


@pytest.mark.parametrize('correct', [True,False])
def test_a_description_is_linked_to_the_speaker_who_answers_on_both_sides(correct):
    paragraphs = {
        'description':('Mira was a short, stern old woman with reading glasses.' if correct else
                       'Lina was a short, stern old woman with reading glasses.'),
        'heading':'Chapter Two',
        'lead':'“I looked at it,” Mira continued. “The north lock is still closed.”',
        'gesture':'The old woman sighed. “We should wait.”',
        'prompt':'Lina took a sip of tea. “How long?”',
        'answer':'“A fortnight,” said Mira. “Then they can open it.”',
        'end':'“There is no faster route,” said the old woman.',
    }
    doc = Document('The lock','text','named-explanatory-description',[
        Block(block,line,{}) for block,line in paragraphs.items()])
    roles = {name.lower():{'label':name} for name in ('Mira','Lina')}
    cast = plan(doc,{'full_cast':{'roles':roles}})['full_cast']
    final, = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='end']
    if correct:
        assert final['speaker']=='mira'
        alias, = [link for link in cast['identity_links'] if link['role']=='mira']
        assert [p['block'] for p in alias['evidence']]==['description','lead','gesture','prompt','answer']
    else:
        assert final['speaker']!='mira'


@pytest.mark.parametrize('kind', ['same_speaker','different_ending','listener_speaks','additional_speaker'])
def test_an_explanation_keeps_its_speaker_when_the_listener_reacts(kind):
    narrator = 'Kira' if kind=='different_ending' else 'Inez'
    paragraphs = {
        'lead':'“As I was saying,” continued Inez. “Watch carefully.”',
        'comment':'“Most of you would struggle to hold the weights in one hand.”',
        'reaction':('Mara frowned. “I mean no offense,” she said.' if kind=='listener_speaks' else
                    'At Mara’s offended look—“I mean no offense.”'),
        'gesture':'She held up a hand. The scar showed across her palm.',
        'evidence':'“I got this scar the first time I tried it.”',
        'silence':'A stranger entered.' if kind=='additional_speaker' else 'They watched in silence.',
        'resumes':f'“But if you practice,” {narrator} continued, “you can avoid making the same mistake.”',
    }
    doc = Document('The class','text','explanation-after-listener-reacts',[
        Block(block,line,{}) for block,line in paragraphs.items()])
    roles = {name.lower():{'label':name} for name in ('Inez','Mara','Kira')}
    result = plan(doc,{'full_cast':{'roles':roles}})
    quote, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='reaction']
    if kind=='same_speaker':
        assert quote['speaker']=='inez' and quote['basis']=='verified_cast_report'
        assert [part['block'] for part in quote['attribution_witness']['parts']]==list(paragraphs)
        assert [(u['text'],u['cast']['speaker']) for u in result['utterances'] if 'offended look' in u['text']]==[
            ('At Mara’s offended look—','narrator')]
    else:
        assert quote['speaker']!='inez'


@pytest.mark.parametrize('delivery',['written','read_aloud','voice_message','no_sign_off','separate_sign_off'])
def test_later_prose_identifies_the_end_of_a_written_message(delivery):
    quoted = '“Try the bridge instead! :-)”'
    setup = 'Mira got a message. It was from Finn. He said the ferry was stuck.'
    ending = 'That was exactly how he ended his message.'
    if delivery=='read_aloud':
        setup += ' Mira read the last line aloud:'
    elif delivery=='voice_message':
        setup = 'Mira got a message. It was a voice message from Finn.'
    elif delivery=='no_sign_off':
        ending = 'That was what she had expected.'
    blocks = [Block('message',f'{setup} {quoted}',{})]
    if delivery=='separate_sign_off':
        blocks.append(Block('separator','***',{}))
    blocks.append(Block('ending',ending,{}))
    doc = Document('The ferry','text','written-message-at-paragraph-end',blocks)
    result = plan(doc,{'full_cast':{'roles':{'mira':{'label':'Mira'},'finn':{'label':'Finn'}}}})
    fragment, = result['full_cast']['quotation_fragments']
    if delivery=='written':
        evidence = fragment['narrative_use']
        assert evidence['kind']=='written_message' and fragment['speaker'] is None
        assert [part['block'] for part in evidence['parts']]==['message','ending']
        assert all(u['cast']['speaker']=='narrator' for u in result['utterances'])
    else:
        assert fragment.get('narrative_use',{}).get('kind')!='written_message'
        if delivery=='read_aloud':
            assert 'spoken_form' in fragment
            assert fragment['speaker']=='mira'


def test_mixed_quote_bridges_leave_unquoted_paragraphs_with_the_narrator():
    lines = [
        '"Wait,” Mara gasped, "stay near the door!" She reached for the latch.',
        'The visitors moved back.',
        '“When I took the—" He got too carried away; the room went quiet. “I meant the small one,” said Kellan.',
        'Mara watched a shadow move.',
        '"Is anyone there?" asked Iona.',
    ]
    document = Document('A locked door','text','mixed-quote-bridges',[
        Block(str(index),text,{}) for index,text in enumerate(lines)
    ])
    current = plan(document,{'full_cast':True})
    assert ' '.join(unit['text'] for unit in current['utterances']) == ' '.join(lines)
    reading = [(unit['text'],unit['cast']['label']) for unit in current['utterances']]
    for prose in ('She reached for the latch.', lines[1],
                  'He got too carried away; the room went quiet.', lines[3]):
        assert any(prose in text and label=='Narrator' for text,label in reading)
        assert all(prose not in text for text,label in reading if label!='Narrator')
    assert any('Is anyone there?' in text and label=='Iona' for text,label in reading)
    assert all(len(row['parts'])==1 for row in current['full_cast']['quotation_fragments'])


def test_new_mixed_quote_bridge_keeps_the_saved_rule_available():
    reaction = 'Mara got a little carried away; the room went quiet.'
    line = f'“When I took the—" {reaction} “I meant the small one,” said Kellan.'
    book = Document('A locked door','text','named-mixed-bridge',[Block('one',line,{})])
    prior = plan(book,{'full_cast':True},rule_revision='faithful-335')
    current = plan(book,{'full_cast':True},rule_revision='faithful-336')
    assert not prior['full_cast']['quotation_fragments']
    assert len(current['full_cast']['quotation_fragments'])==2
    assert any(reaction in unit['text'] and unit['cast']['label']=='Narrator'
               for unit in current['utterances'])
    assert any('I meant the small one' in unit['text'] and unit['cast']['label']=='Kellan'
               for unit in current['utterances'])


@pytest.mark.parametrize(('repeat','reaction','confirmed'),[
    ('“Right,” he said it again. “We can leave together.”','Lena stared at him, baffled.',True),
    ('“Sure,” he said it again. “We can leave together.”','Lena stared at him, baffled.',False),
    ('“Right,” she said it again. “We can leave together.”','Lena stared at him, baffled.',False),
    ('“Right,” he said it again. “We can leave together.”','Mika stared at him, baffled.',False),
])
def test_question_between_a_named_address_and_an_explicit_repetition(repeat,reaction,confirmed):
    from audiobook.core import Block, Document, digest
    from audiobook.planner import RULES, plan

    doc = Document('The crossing','text','repeated-acknowledgment',[
        Block('first','“Emmett, tell me what’s happening,” said Lena.',{}),
        Block('answer','“Lena,” said Emmett, exasperated. “Right.”',{}),
        Block('question','“… What?”',{}),
        Block('repeat',repeat,{}),
        Block('reaction',reaction,{}),
    ])
    prior,current = (plan(doc,{'full_cast':True},rule_revision=rules) for rules in ('faithful-338',RULES))
    assert [row['text'] for row in current['utterances']]==[row['text'] for row in prior['utterances']]
    old,new = (next(row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='question')
               for result in (prior,current))
    assert new['parts']==old['parts']
    if not confirmed:
        assert new==old
        return
    labels = {row['id']:row['label'] for row in current['full_cast']['roles']}
    assert labels[new['speaker']]=='Lena'
    assert new['basis']=='verified_cast_report'
    assert 'attribution_witness' not in old
    proof = new['attribution_witness']['parts']
    assert [part['block'] for part in proof]==['answer','question','repeat','reaction']
    blocks = {block.id:block for block in doc.blocks}
    assert all(digest(blocks[part['block']].source[part['start']:part['end']].encode())==part['visible_sha256']
               for part in proof)


@pytest.mark.parametrize(('middle','question','confirmed'),[
    ('She stumbled backward. Then she frowned at him.','“Blast! How did you see me?”',True),
    ('She flailed and fell on the floor. Then she glared at him.','“How’d you hear me?”',True),
    ('He stumbled backward. Then she frowned at him.','“Blast! How did you see me?”',False),
    ('She stumbled backward. Then she frowned at him.','“Blast! How did you see it?”',False),
    ('She stumbled backward. Then she frowned at him.','“How did you see me?” asked Paolo.',False),
])
def test_directed_question_keeps_the_subject_of_a_named_outcry(middle,question,confirmed):
    from audiobook.core import Block, Document, digest
    from audiobook.planner import RULES, plan

    source = f'And Mira shrieked. {middle} {question}'
    doc = Document('The vestibule','text','outcry-and-question',[
        Block('roles','“Keep close,” said Paolo. “I know,” said Mira.',{}),
        Block('question',source,{}),
    ])
    older,newer = (plan(doc,{'full_cast':True},rule_revision=rules) for rules in ('faithful-338',RULES))
    assert ' '.join(row['text'] for row in newer['utterances'])==' '.join(row['text'] for row in older['utterances'])
    old,new = (next(row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='question')
               for result in (older,newer))
    assert old['parts']==new['parts']
    if not confirmed:
        assert old==new
        return
    labels = {role['id']:role['label'] for role in newer['full_cast']['roles']}
    assert labels[new['speaker']]=='Mira'
    assert [(row['cast']['speaker'],row['text']) for row in newer['utterances']
            if any(part['block']=='question' for part in row['cast']['reading_parts'])]==[
        ('narrator',source.removesuffix(question).rstrip()),(new['speaker'],question)]
    assert new['basis']=='verified_cast_report'
    assert 'attribution_witness' not in old
    witness, = new['attribution_witness']['parts']
    assert witness=={'block':'question','start':0,'end':len(source),'visible_sha256':digest(source.encode())}


@pytest.mark.parametrize(('quiet','subject','arrival_reaction','expected'),[
    ('…','She','Nola',(True,True)),
    ('Wait.','She','Nola',(False,False)),
    ('…','He','Nola',(False,False)),
    ('…','She','Piers',(True,False)),
])
def test_interrupted_greeting_keeps_the_speaker_across_a_silent_beat(quiet,subject,arrival_reaction,expected):
    from audiobook.core import Block, Document, digest
    from audiobook.planner import RULES, plan

    possessive = 'her' if subject=='She' else 'his'
    doc = Document('The walkway','text','greeting-after-silence',[
        Block('opening','“Come here,” said Piers. “Wait by the door,” said Nola.',{}),
        Block('outcry','And Nola shrieked. She stumbled backward. Then she frowned at him. “How did you spot me?”',{}),
        Block('pause',f'“{quiet}”',{}),
        Block('greeting',f'“Pfft." {subject} brushed a strand of hair out of {possessive} face and grinned. '
                         '“…Anyway. How have you been?"',{}),
        Block('answer','“Good.”',{}),
        Block('continued','“Mm. Me too. I have so much to tell you—”',{}),
        Block('arrival',f'Just then, Jude stepped from behind him. And {arrival_reaction} gasped.',{}),
        Block('jude','“Hello,” said Jude.',{}),
    ])
    old,new = (plan(doc,{'full_cast':True},rule_revision=rules) for rules in ('faithful-339',RULES))
    assert ' '.join(row['text'] for row in new['utterances'])==' '.join(row['text'] for row in old['utterances'])
    fragments = new['full_cast']['quotation_fragments']
    roles = {row['id']:row['label'] for row in new['full_cast']['roles']}
    inputs = {block.id:block.source for block in doc.blocks}
    prior = {row['id']:row for row in old['full_cast']['quotation_fragments']}
    for block,supported in zip(('greeting','continued'),expected,strict=True):
        for fragment in (row for row in fragments if row['parts'][0]['block']==block):
            assert fragment['parts']==prior[fragment['id']]['parts']
            if not supported:
                assert fragment==prior[fragment['id']]
                continue
            assert roles[fragment['speaker']]=='Nola'
            assert fragment['basis']=='verified_cast_report'
            proof = fragment['attribution_witness']['parts']
            assert all(part['visible_sha256']==digest(inputs[part['block']][part['start']:part['end']].encode())
                       for part in proof)
    for block in ('pause','answer'):
        row, = [row for row in fragments if row['parts'][0]['block']==block]
        assert row==prior[row['id']]


@pytest.mark.parametrize(('focus','aside','address','topic','answer','supported'),[
    ('Piers','','Piers','him','“Good.”',True),
    ('Piers','After that, perhaps he would see the view…','Piers','him','“Good.”',True),
    ('Jude','','Piers','him','“Good.”',False),
    ('Piers','','Jude','him','“Good.”',False),
    ('Piers','','Piers','her','“Good.”',False),
    ('Piers','After that, Jude thought he would leave.','Piers','him','“Good.”',False),
    ('Piers','','Piers','him','“Good,” said Jude.',False),
])
def test_answered_greeting_keeps_the_focal_addressee(focus,aside,address,topic,answer,supported):
    from audiobook.core import Block, Document, digest
    from audiobook.planner import RULES, plan
    from audiobook.pronunciation import words

    blocks = [
        Block('opening','“Come here,” said Piers. “Wait by the door,” said Nola.',{}),
        Block('focus',f'{focus} wanted to see the map. Then he would check the stairs.',{}),
    ]
    if aside:
        blocks.append(Block('aside',aside,{}))
    blocks.extend((
        Block('stillness','He stopped.',{}),
        Block('approach','He heard something creeping up behind him.',{}),
        Block('turn','He turned around.',{}),
        Block('outcry','And Nola shrieked. She stumbled backward. Then she frowned at him. “How did you spot me?”',{}),
        Block('pause','“…”',{}),
        Block('greeting','“Pfft.” She brushed a strand of hair out of her face. “Anyway. How have you been?”',{}),
        Block('answer',answer,{}),
        Block('continued','“Mm. Me too. I have so much to show you—”',{}),
        Block('arrival','Just then, Jude stepped from behind him. And Nola gasped.',{}),
        Block('inspection','“Oh!” she said. She inspected him, squinting, and Jude blinked.',{}),
        Block('question',f'She looked up at {address}. “Where did you meet {topic}?”',{}),
        Block('jude','“Pleased to meet you,” said Jude.',{}),
    ))
    doc = Document('The walkway','text','confirmed-greeting-addressee',blocks)
    old,new = (plan(doc,{'full_cast':True},rule_revision=rules) for rules in ('faithful-343',RULES))
    old_quote,reply = (next(row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='answer')
                       for result in (old,new))
    assert [word for row in new['utterances'] for word in words(row['text'])]==[
        word for row in old['utterances'] for word in words(row['text'])]
    assert reply['parts']==old_quote['parts']
    if not supported:
        assert reply==old_quote
        return
    speakers = {role['id']:role['label'] for role in new['full_cast']['roles']}
    assert speakers[reply['speaker']]=='Piers' and reply['basis']=='verified_cast_report'
    assert reply['attribution_witness']['parts']==[
        {'block':block.id,'start':0,'end':len(block.source),'visible_sha256':digest(block.source.encode())}
        for block in blocks[1:-1]]


@pytest.mark.parametrize(('source','expected','printed'),[
    ("Once she reached the 'Glass House' hotel, a uniformed receptionist checked her into an upstairs room—"
     '“Courtesy of Ms. Rowen, madam.” The curtains were open.', 'the receptionist',False),
    ('A helpful desk clerk checked us in—“Compliments of Mr. Reed, sir.”', 'the desk clerk',False),
    ('If a receptionist checked her in—“Courtesy of Ms. Rowen, madam.”', None,False),
    ('A concierge checked me in—“Courtesy of Ms. Rowen.”', None,False),
    ('A concierge checked me in—“Courtesy of Ms. Rowen, madam,” said the sign.', None,False),
    ('A concierge checked me in. The card said “Courtesy of Ms. Rowen, madam.”', None,True),
    ('A concierge checked me in—“Courtesy of Ms. Rowen, madam,” said Piers.', None,False),
])
def test_addressed_courtesy_after_check_in_is_spoken_by_the_clerk(source,expected,printed):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    doc = Document('The hotel','text','addressed-check-in-courtesy',[
        Block('intake',source,{}),
        Block('other','“I’ll be in the lobby,” said Ms. Rowen.',{}),
    ])
    out = [plan(doc,{'full_cast':True},rule_revision=rules) for rules in ('faithful-340',RULES)]
    old,new = (next(row for row in result['full_cast']['quotation_fragments']
                    if any(source[p['start']+1:p['end']].casefold().startswith(('courtesy','compliments'))
                           for p in row['parts'] if p['block']=='intake')) for result in out)
    assert new['parts']==old['parts']
    spoken = [[word for unit in result['utterances'] for word in words(unit['text'])] for result in out]
    assert spoken[0]==spoken[1]
    if printed:
        assert new["speaker"] is None
        assert new["narrative_use"]["kind"]=="quoted_label"
        assert {k:v for k,v in new.items() if k!="narrative_use"}==old
        return
    if expected is None:
        assert new==old
        return
    role = next(row for row in out[1]['full_cast']['roles'] if row['id']==new['speaker'])
    assert role['label']==expected
    assert role['scope_scene']==new['scene'] and role['discovery']=='described_speaker'
    assert new['basis']=='verified_cast_report' and old['speaker']!=new['speaker']
    witness, = new['attribution_witness']['parts']
    assert witness['block']=='intake' and witness['end']==new['parts'][0]['end']
    assert witness['visible_sha256']==digest(source[witness['start']:witness['end']].encode())
    assert source[new['mention']['start']:new['mention']['end']].startswith(('a ', 'A '))


@pytest.mark.parametrize(('bridge','new_price','closing','expected'),[
    ('Noah kept staring at her.','Twenty-five.','Eventually they settled on eighteen. Mara regretted the final price.',True),
    ('Noah kept looking at her.','25.','They finally agreed on 18. Mara accepted the price.',True),
    ('Noah offered a counterproposal.','Twenty-five.','Eventually they settled on eighteen. Mara regretted the final price.',False),
    ('Mara kept staring at him.','Twenty-five.','Eventually they settled on eighteen. Mara regretted the final price.',False),
    ('Noah kept staring at her.','Forty.','Eventually they settled on eighteen. Mara regretted the final price.',False),
    ('Noah kept staring at her.','Twenty-five.','Eventually they settled on eighteen. Noah regretted the final price.',False),
    ('Noah kept staring at her.','Twenty-five.','Eventually they settled on twenty-eight. Mara regretted the final price.',False),
])
def test_named_seller_keeps_successive_price_concessions(bridge,new_price,closing,expected):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    doc = Document('The market','text','revised-offer',[
        Block('buyer','“Can you do any better?” asked Noah.',{}),
        Block('first-look','Noah looked at her.',{}),
        Block('advertised','“All right,” said Mara, sighing. “I might have exaggerated. It’s really only thirty.”',{}),
        Block('kept-looking',bridge,{}),
        Block('discount',f'“Fine, then! You got me. {new_price}”',{}),
        Block('settled',closing,{}),
    ])
    prior,new = (plan(doc,{'full_cast':True},rule_revision=rules) for rules in ('faithful-341',RULES))
    old,new_quote = (next(row for row in result['full_cast']['quotation_fragments']
                          if row['parts'][0]['block']=='discount') for result in (prior,new))
    assert new_quote['parts']==old['parts']
    assert [word for unit in prior['utterances'] for word in words(unit['text'])] == [
            word for unit in new['utterances'] for word in words(unit['text'])]
    if not expected:
        assert new_quote==old
        return
    role = next(row for row in new['full_cast']['roles'] if row['id']==new_quote['speaker'])
    assert role['label']=='Mara' and new_quote['basis']=='verified_cast_report'
    blocks = {block.id:block.source for block in doc.blocks}
    proof = new_quote['attribution_witness']['parts']
    assert [part['block'] for part in proof]==['first-look','advertised','kept-looking','discount','settled']
    assert all(part['visible_sha256']==digest(blocks[part['block']].encode()) for part in proof)


@pytest.mark.parametrize(('appeal','reflection','coda','expected'),[
    ('“How can you ask me to forget what happened?”', ' He would be angry if someone hurt Cora too.',
     'Nothing to add, Bram supposed… they needed an answer.',True),
    ('“Can you expect me to walk away?” said Edwin.','',
     'There was no point in pressing it, Bram supposed.',True),
    ('“How can you ask me to forget what happened?”',' Cora thought Edwin must be wrong.',
     'Nothing to add, Bram supposed… they needed an answer.',False),
    ('“How can you ask me to forget what happened?”','',
     'Nothing to add, Cora supposed… they needed an answer.',False),
    ('“How can you ask me to forget what happened?” said Bram.','',
     'Nothing to add, Bram supposed… they needed an answer.',False),
    ('“How long will the rain last?”','',
     'Nothing to add, Bram supposed… they needed an answer.',False),
])
def test_short_concession_between_named_reflections_preserves_its_speaker(appeal,reflection,coda,expected):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    doc = Document('The crossing','text','concession-after-reflection',[
        Block('opening','“I cannot stay,” said Edwin. “Wait here,” said Bram. “I know,” said Cora.',{}),
        Block('reaction',"But at that Edwin’s anger flared. His hands shook.",{}),
        Block('question',appeal,{}),
        Block('considers','Yeah… Bram supposed that did make sense.'+reflection,{}),
        Block('answer','“... All right...” '+coda,{}),
    ])
    old,new = (plan(doc,{'full_cast':True},rule_revision=rules) for rules in ('faithful-342',RULES))
    old_quote,quote = (next(row for row in result['full_cast']['quotation_fragments']
                            if row['parts'][0]['block']=='answer') for result in (old,new))
    assert quote['parts']==old_quote['parts']
    assert [word for unit in old['utterances'] for word in words(unit['text'])] == [
            word for unit in new['utterances'] for word in words(unit['text'])]
    if not expected:
        assert quote==old_quote
        return
    role = next(row for row in new['full_cast']['roles'] if row['id']==quote['speaker'])
    assert role['label']=='Bram' and quote['basis']=='verified_cast_report'
    assert [part['block'] for part in quote['attribution_witness']['parts']][-3:]==['question','considers','answer']
    narration = next(unit for unit in new['utterances'] if coda in unit['text'])
    assert narration['cast']['speaker']=='narrator'


def test_affliction_notice_speaks_its_printed_rank_only_in_the_game_interface():
    from audiobook.cast_displays import ROLE

    sources = {
        'affliction': 'You have been afflicted by: Healing Touch II',
        'effects': 'Health Effect: Health restored 20%',
        'skill': 'Skill Learned: Iron Ward II',
        'prose': 'You have been afflicted by: Healing Touch II',
        'unranked': 'You have been afflicted by: Healing Touch',
        'malformed': 'You have been afflicted by: Healing Touch IIX',
    }
    blocks = [Block(identity, source, {}) for identity,source in sources.items()]
    document = Document('A printed affliction', 'text', 'affliction-fingerprint', blocks)
    spans = [{'block':identity,'start':0,'end':len(source),
              'expected_source_sha256':digest(source.encode()),'reason':'Printed game notification'}
             for identity,source in sources.items() if identity!='prose']
    policy = {'full_cast':{'source_sha256':document.source_sha256,'roles':{
        ROLE:{'label':'Interface','voice':'cast:hal-9000','displayed_spans':spans}}}}
    prior = plan(document,policy,rule_revision='faithful-370')
    current = plan(document,policy,rule_revision='faithful-371')
    before, after = [{row['block']:row for row in result['decisions']} for result in (prior,current)]
    assert before['affliction']['spoken']=='You have been afflicted by: Healing Touch two.'
    assert after['affliction']['spoken']=='You have been afflicted by: Healing Touch, rank two.'
    changed, = after['affliction']['source_display_labels']
    assert changed['source']==' II'
    assert sources['affliction'][changed['source_start']:changed['source_end']]==changed['source']
    for identity in sources.keys()-{'affliction'}:
        expected = {**before[identity],'rule':current['rule_revision']}
        assert after[identity]==expected
    assert before['skill']['spoken']=='Skill Learned: Iron Ward two.'
    assert current['chapters']==prior['chapters']
    assert current['full_cast']['quotation_fragments']==prior['full_cast']['quotation_fragments']
    assert {row['cast']['speaker'] for row in current['utterances']
            if 'affliction' in row['sources']}=={ROLE}


@pytest.mark.parametrize(('before','tag','beat','continued'),[
    ('The room was booked, the attendant said softly.', 'she said.', 'She wrung her hands.', True),
    ('The room was booked, the receptionist explained.', 'he said.', 'He nodded.', True),
    ('The room was booked, the attendant said softly.', 'she said.', 'He nodded.', False),
    ('The room was booked, the attendant said softly.', 'she said.', 'She wrung her hands. Ben arrived.', False),
    ('The room was booked, the attendant said softly.', 'Ben said.', 'He nodded.', False),
    ('The room was booked, the attendant said softly.', 'said the sign.', 'She sighed.', False),
    ('The attendant checked his list.', 'she said.', 'She sighed.', False),
])
def test_indirect_staff_report_anchors_pronoun_quote_and_same_actor_beat(before,tag,beat,continued):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    source = f'{before} “They booked every evening,” {tag} {beat} “All week!”'
    doc = Document('The appointment','text','indirect-staff',[
        Block('known','“I can wait,” said Ben.',{}),Block('appointment',source,{}),
    ])
    prior, planned = [plan(doc,{'full_cast':True},rule_revision=rule) for rule in ('faithful-374',RULES)]
    assert [word for take in prior['utterances'] for word in words(take['text'])]==[
        word for take in planned['utterances'] for word in words(take['text'])]
    old, new = [[quote for quote in item['full_cast']['quotation_fragments']
                 if quote['parts'][0]['block']=='appointment'] for item in (prior,planned)]
    assert [quote['parts'] for quote in old]==[quote['parts'] for quote in new]
    title = 'the receptionist' if 'receptionist' in before else 'the attendant'
    if before.startswith('The room') and tag in ('she said.','he said.'):
        roles = {role['id']:role for role in planned['full_cast']['roles']}
        actor = roles[new[0]['speaker']]
        assert actor['label']==title and actor['scope_scene']==new[0]['scene']
        assert new[0]['basis']=='verified_cast_report'
        witness, = new[0]['attribution_witness']['parts']
        assert source[witness['start']:witness['end']].startswith(', '+title)
        assert witness['visible_sha256']==digest(source[witness['start']:witness['end']].encode())
        if continued:
            assert new[1]['speaker']==new[0]['speaker']
            assert new[1]['basis']=='verified_cast_report'
        else:
            assert new[1].get('attribution_witness')==old[1].get('attribution_witness')
        for part in (tag,beat):
            assert any(part in unit['text'] for unit in planned['utterances'] if unit['cast']['speaker']=='narrator')
    else:
        assert new==old


@pytest.mark.parametrize(('lead','reply','return_visit','linked'),[
    ('The receptionist was quite apologetic —', '“That’s fine,” said Mara.',
     'She came back later that evening.', True),
    ('The concierge was quite apologetic —', '“That’s fine,” said Mara.',
     'She came back later that evening.', False),
    ('The receptionist was quite apologetic —', '“That’s fine,” said Mara.',
     'A long time passed.', False),
    ('The receptionist was quite apologetic —', '“That’s fine,” said Mara.',
     'She came back later that evening and met a different receptionist.', False),
    ('The receptionist was quite apologetic —', '“That’s fine,” I said.',
     'She came back later that evening.', False),
])
def test_return_to_staff_links_the_earlier_apology_to_the_same_role(lead,reply,return_visit,linked):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    doc=Document('The appointment','text','staff-return',[
        Block('apology',lead+'“The room is booked, ma’am.”',{}),
        Block('reply',reply,{}),
        Block('return',return_visit+' All week, the receptionist said softly. “They never moved it,” she said.',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=rule) for rule in ('faithful-375',RULES)]
    before,after=(item['full_cast']['quotation_fragments'] for item in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    assert [row['speaker'] for row in before[1:]]==[row['speaker'] for row in after[1:]]
    if linked:
        opening,_,later=after
        assert opening['speaker'] and opening['speaker']==later['speaker']
        assert opening['basis']=='verified_cast_report'
        assert [part['block'] for part in opening['attribution_witness']['parts']]==['apology','reply','return']
    else:
        assert after==before


@pytest.mark.parametrize(('line','label'),[
    ('“A little more,” said D’Angelo Hall.', 'D’Angelo Hall'),
    ('D\'Angelo Hall said, “A little more.”', "D'Angelo Hall"),
    ('“You overdid it,” sighed D’Angelo Hall. He shook his head.', 'D’Angelo Hall'),
    ('“Not again!” O\'Neill snorted. He stared at the door.', "O'Neill"),
    ('“Not again,” muttered Niamh O’Neill.', 'Niamh O’Neill'),
    ('“Not again,” O’Neill’s brother sighed.', None),
    ('“Not again.” D’Angelo Hall sighed for a long time.', None),
])
def test_apostrophe_inside_a_printed_reporting_name(line,label):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    doc=Document('The argument','text','joined-reporting-name',[Block('body',line,{})])
    prior,current=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-376',RULES)]
    old, new=(p['full_cast']['quotation_fragments'][0] for p in (prior,current))
    assert new['parts']==old['parts']
    assert [word for take in prior['utterances'] for word in words(take['text'])]==[
        word for take in current['utterances'] for word in words(take['text'])]
    if label:
        role=next(item for item in current['full_cast']['roles'] if item['id']==new['speaker'])
        assert role['label']==label
        assert new['basis']=='explicit_reporting_clause'
        assert line[new['mention']['start']:new['mention']['end']]==label
    else:
        assert new==old


def test_unclosed_causal_elision_does_not_hide_later_dialogue():
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    lead="She came to the station 'cause Lia had left her a note."
    line='“You forgot your gloves,” said Lia.'
    doc=Document('The station','text','causal-elision',[Block('narration',lead,{}),Block('speech',line,{})])
    prior,current=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-377',RULES)]
    assert any(row['block']=='narration' for row in prior['full_cast']['unresolved'])
    assert not current['full_cast']['unresolved']
    quote,=current['full_cast']['quotation_fragments']
    role=next(row for row in current['full_cast']['roles'] if row['id']==quote['speaker'])
    assert role['label']=='Lia' and quote['basis']=='explicit_reporting_clause'
    assert [word for take in prior['utterances'] for word in words(take['text'])]==[
        word for take in current['utterances'] for word in words(take['text'])]
    narration=next(take for take in current['utterances'] if take['text']==lead)
    assert narration['cast']['speaker']=='narrator'


@pytest.mark.parametrize('line',[
    "She wrote 'cause and effect' across the top of the page.",
    "'cause the text began here and continued unclosed.",
    "She went straight to the old 'causeway and didn't look back.",
])
def test_causal_elision_preserves_other_single_mark_uses(line):
    from audiobook.dialogue_analysis import quotations

    prior,current=[quotations(line,recover_orphan_apostrophes=True,causal_elisions=value)
                   for value in (False,True)]
    assert current==prior


@pytest.mark.parametrize(('description','boundary'),[
    ('the woman', 'he was talking to'), ('the stranger', 'she was standing beside'),
    ('the man', 'they were speaking with'),
])
def test_speaker_label_excludes_the_unmarked_relative_object_report(description,boundary):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    source=f'“Is that true?” said {description} {boundary}.'
    doc=Document('A conversation','text','relative-speech',[Block('body',source,{})])
    old,current=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-377',RULES)]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in current['utterances'] for word in words(take['text'])]
    quote,=current['full_cast']['quotation_fragments']
    role=next(item for item in current['full_cast']['roles'] if item['id']==quote['speaker'])
    assert role['label']==description
    assert source[quote['mention']['start']:quote['mention']['end']]==description
    assert any(boundary in item['text'] for item in current['utterances'] if item['cast']['speaker']=='narrator')


@pytest.mark.parametrize(('extra','second_name','inserted','merge'),[
    ('',None,False,True),
    (' Mara took the chair next to him.',None,False,False),
    ('','D’Angelo Reed',False,False),
    ('',None,True,False),
])
def test_preceding_narrated_full_name_links_a_reported_first_name(extra,second_name,inserted,merge):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    blocks=[Block('anchor','“I’ll be upstairs,” said D’Angelo Hall.',{}),
            Block('other','“I can wait,” said Mara.',{})]
    if second_name:
        blocks.append(Block('competitor',f'“I’m leaving,” said {second_name}.',{}))
    intro='The curtain rose—there was D’Angelo Hall, arms folded. He shook his head.'+extra
    blocks.append(Block('intro',intro,{}))
    if inserted:
        blocks.append(Block('in_between','The hall had been empty all day.',{}))
    speech='“I saw it myself,” said D’Angelo.'
    blocks.append(Block('speech',speech,{}))
    doc=Document('The hall','text','narrated-full-name',blocks)
    prior,current=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-378',RULES)]
    assert [word for take in prior['utterances'] for word in words(take['text'])]==[
        word for take in current['utterances'] for word in words(take['text'])]
    before,after=(item['full_cast']['quotation_fragments'][-1] for item in (prior,current))
    assert before['parts']==after['parts']
    cast=current['full_cast']
    roles={item['id']:item for item in cast['roles']}
    assert roles[after['speaker']]['label']==('D’Angelo Hall' if merge else 'D’Angelo')
    assert len([row for row in cast['roles'] if row['label']=='D’Angelo'])==int(not merge)
    if merge:
        link,=[item for item in cast['identity_links'] if item['basis']=='introduced_full_name']
        assert len(link['evidence'])==2
        assert [part['block'] for part in link['evidence']]==['intro','speech']
        assert 'D’Angelo' in roles[after['speaker']]['aliases']


@pytest.mark.parametrize(('arrival','appearance','contents','expected'),[
    ('A thin, slick-haired man came out to greet them. His glasses had no lenses.',
     'The man smiled brightly. “Welcome to the station!”', True, ['Elias Calder']),
    ('A white-bearded, short old man scrambled out to catch her—',
     '“Is it true?” He said eagerly. “Did you find the marker?”', True, ['Elias Calder','Elias Calder']),
    ('A white-bearded, short old man followed her up the stairs—',
     '“Is it true?” He said eagerly.', True, [None]),
    ('A thin man came out to greet them.',
     '“Is it true?” said Mara.', True, ['Mara']),
    ('A thin man came out to greet them.',
     'The man smiled brightly. “Welcome to the station!”', False, [None]),
])
def test_character_profile_identifies_the_new_arrival(arrival,appearance,contents,expected):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    blocks=[Block('arrival',arrival,{}),Block('name','Elias Calder',{}),
            Block('level','Essence Level 66',{}),Block('class','Class: Wind Archmage',{})]
    if contents:
        blocks.append(Block('faction','Faction: Silver Coven.',{}))
    blocks.append(Block('first_speech',appearance,{}))
    doc=Document('The station','text','printed-character-profile',blocks)
    prior,current=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-379',RULES)]
    assert [word for take in prior['utterances'] for word in words(take['text'])]==[
        word for take in current['utterances'] for word in words(take['text'])]
    cast=current['full_cast']
    quoted=cast['quotation_fragments']
    roles={item['id']:item['label'] for item in cast['roles']}
    assert [roles.get(item['speaker']) for item in quoted]==expected
    for quote in quoted:
        if roles.get(quote['speaker'])=='Elias Calder':
            witness=quote['attribution_witness']['parts']
            assert [part['block'] for part in witness]==['arrival','name','level','class','faction','first_speech']
            assert quote['basis']=='verified_cast_report'
    assert all(unit['cast']['speaker']=='narrator' for unit in current['utterances']
               if unit['text'] in ('Elias Calder','Essence Level sixty-six','Faction: Silver Coven.'))


@pytest.mark.parametrize(('sound','report','recovered'),[
    ('A crack in the background.','it said. Followed by a grunt.',True),
    ('Explosions over the line.','it asked. Followed by a cough.',True),
    ('The hall was enormous.','it said. Followed by a grunt.',False),
    ('A crack in the background.','she said. Followed by a grunt.',True),
])
def test_mixed_double_quotes_recover_after_a_printed_sound_interruption(sound,report,recovered):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    source=f'"Is this urgent,” {report} "The sirens started and I was—“ {sound} "Never mind!"'
    reply='"It’s important," said Alia.'
    doc=Document('The call','text','audible-quote-aside',[
        Block('call',source,{}),Block('answer',reply,{})])
    prior,current=[plan(doc,{'full_cast':True},rule_revision=rule) for rule in ('faithful-380',RULES)]
    assert [word for take in prior['utterances'] for word in words(take['text'])]==[
        word for take in current['utterances'] for word in words(take['text'])]
    if recovered:
        quotes=current['full_cast']['quotation_fragments']
        excerpts=[source[part['start']:part['end']] for quote in quotes for part in quote['parts']
                  if part['block']=='call']
        assert excerpts==['"Is this urgent,”','"The sirens started and I was—“','"Never mind!"']
        assert any(unit['cast']['speaker']=='narrator' and sound in unit['text'] for unit in current['utterances'])
        roles={role['id']:role['label'] for role in current['full_cast']['roles']}
        assert roles[quotes[-1]['speaker']]=='Alia'
    else:
        assert current['full_cast']['quotation_fragments']==prior['full_cast']['quotation_fragments']


@pytest.mark.parametrize(('opening','voice','remote','other','expected'),[
    ('Sofia Salazar answered her phone.', 'A familiar voice came through.','“Do you have news?”',None,
     'Sofia Salazar'),
    ('Sofia Salazar, the station officer, was trembling as she activated her transmission crystal.',
     'A low voice streamed out.','“Do you have news?” asked Elin.',None,'Sofia Salazar'),
    ('Sofia Salazar answered her phone.', 'A familiar voice came through.',
     '“Do you have news?” asked Sofia.',None,'Sofia'),
    ('Elin Salazar answered her phone.', 'A familiar voice came through.','“Do you have news?”',None,'Sofia'),
    ('Sofia Salazar answered her phone.', 'A familiar light came through.','“Do you have news?”',None,'Sofia'),
    ('Sofia Salazar answered her phone.', 'A familiar voice came through.','“Do you have news?”',
     '“I saw that,” said Sofia Calder.','Sofia'),
])
def test_named_caller_keeps_the_person_who_replies_distinct_from_the_remote_voice(
        opening,voice,remote,other,expected):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    blocks=[Block('opening',opening,{}),Block('voice',voice,{}),Block('remote',remote,{}),
            Block('reply','“It’s urgent,” said Sofia. “I saw it myself.”',{})]
    if other:
        blocks.insert(0,Block('other',other,{}))
    doc=Document('The call','text','named-caller-reply',blocks)
    prior,current=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-381',RULES)]
    assert [word for take in prior['utterances'] for word in words(take['text'])]==[
        word for take in current['utterances'] for word in words(take['text'])]
    cast=current['full_cast']
    roles={role['id']:role['label'] for role in cast['roles']}
    reply=[quote for quote in cast['quotation_fragments'] if quote['parts'][0]['block']=='reply']
    assert [roles.get(quote['speaker']) for quote in reply]==[expected,expected]
    if expected=='Sofia Salazar':
        link,=[row for row in cast['identity_links'] if row['basis']=='introduced_full_name']
        assert [part['block'] for part in link['evidence']]==['opening','voice','remote','reply']
        quote,=[quote for quote in cast['quotation_fragments'] if quote['parts'][0]['block']=='remote']
        assert roles.get(quote['speaker'])==('Elin' if 'Elin' in remote else None)


@pytest.mark.parametrize(('spoken','aside','speaker'),[
    ('“Tell me again,”','Rowan purred, lingering on the last word.','Rowan'),
    ('“Come this way,”','purred Rowan Vale.','Rowan Vale'),
    ('“Tell me again.”','Rowan purred, curling next to her.',None),
    ('“Tell me again,”','the old engine purred.',None),
])
def test_named_purred_report_needs_an_attached_speech_tag(spoken,aside,speaker):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    source=f'{spoken} {aside}'
    doc=Document('The room','text','named-purred-report',[Block('body',source,{})])
    prior,current=[plan(doc,{'full_cast':True},rule_revision=rule) for rule in ('faithful-382',RULES)]
    assert [word for take in prior['utterances'] for word in words(take['text'])]==[
        word for take in current['utterances'] for word in words(take['text'])]
    cast=current['full_cast']
    quote,=cast['quotation_fragments']
    roles={role['id']:role['label'] for role in cast['roles']}
    assert roles.get(quote['speaker'])==speaker
    assert any(aside in item['text'] and item['cast']['speaker']=='narrator' for item in current['utterances'])


@pytest.mark.parametrize(('opening','prompt','tag','conflict','identified'),[
    ('World Rank #43 Rowan Vale had been a potter before the flood.', '“Rowan?” said the clerk.',
     'he said.', None, True),
    ('Rowan Vale used to be a potter.', '“Rowan?” said the clerk.',
     'he said.', None, True),
    ('Elias Vale used to be a potter.', '“Rowan?” said the clerk.',
     'he said.', None, False),
    ('Rowan Vale used to be a potter.', '“Rowan?” said the clerk.',
     'he pointed silently.', None, False),
    ('Rowan Vale used to be a potter.', '“Elias?” said the clerk.',
     'he said.', None, False),
    ('Rowan Vale used to be a potter.', '“Rowan?” she asked.',
     'he said.', None, False),
    ('Rowan Vale used to be a potter.', '“Rowan?” said the clerk.',
     'he said.', '“I have one,” Rowan Hale replied.', False),
    ('Rowan Vale used to be a potter.', '“Rowan?” said the clerk.',
     'he said.', '“I have one,” Rowan replied.', False),
])
def test_scene_opening_full_name_and_short_self_introduction_match_the_named_report(
        opening,prompt,tag,conflict,identified):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    blocks=[Block('cut','***',{}),Block('transition','Meanwhile, across the street…',{}),
            Block('opening',opening,{}),Block('approach','He came to the desk.',{}),
            Block('question',prompt,{}),
            Block('introduction',f'“Hey there!" {tag} "The name’s Rowan. Are you open?"',{}),
            Block('pause','The clerk looked from the clock to the door.',{}),
            Block('followup','“Show me the ledger,” Rowan purred, leaning close.',{})]
    if conflict:
        blocks.extend([Block('cut_again','***',{}),Block('conflict',conflict,{})])
    doc=Document('At the desk','text','framed-self-introduction',blocks)
    old,new=[plan(doc,{'full_cast':True},rule_revision=revision) for revision in ('faithful-383',RULES)]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    if not identified:
        assert old['full_cast']['quotation_fragments']==new['full_cast']['quotation_fragments']
        assert old['full_cast'].get('identity_links')==new['full_cast'].get('identity_links')
        return
    cast=new['full_cast']
    roles={role['id']:role['label'] for role in cast['roles']}
    assert [roles.get(quote['speaker']) for quote in cast['quotation_fragments']]==[
        'the clerk','Rowan Vale','Rowan Vale','Rowan Vale']
    link,=[row for row in cast['identity_links'] if row['basis']=='introduced_full_name']
    assert [part['block'] for part in link['evidence']]==[
        'opening','question','introduction','introduction','followup']
    assert any(tag in take['text'] and take['cast']['speaker']=='narrator' for take in new['utterances'])


@pytest.mark.parametrize(('credit','confirmation','later','matched'),[
    ('Primary Author: Captain Rowan Vale','I, Captain Rowan Vale, mapped this coast.',False,True),
    ('Primary Author: Captain Rowan Vale','I, Captain Rowan Vale, mapped this coast.',True,True),
    ('Primary Author: Captain Rowan Vale','I, Captain Rowan Vale, mapped this coast.','ended',True),
    ('Primary Author: Captain Rowan Vale','I, Captain Rowan Vale, mapped this coast.','ended_before_confirmation',False),
    ('Primary Author: Captain Rowan Vale','I, Captain Rowan Vale. I mapped this coast.',False,True),
    ('Primary Author: Captain Theo Hale','I, Captain Rowan Vale, mapped this coast.',False,False),
    ('Edited by: Captain Rowan Vale','I, Captain Rowan Vale, mapped this coast.',False,False),
    ('Primary Author: Captain Rowan Vale','Here is the map.',False,False),
    ('Primary Author: Captain Rowan Vale','I, Captain Rowan Vale, mapped this coast.','prior',False),
])
def test_credited_instructor_names_only_the_recorded_speaker(credit,confirmation,later,matched):
    blocks = [
        Block('credit',credit,{}),
        Block('first','“Welcome,” said the old man. “We will begin with the shore.”',{}),
        Block('second','“I charted this coast,” said the old man.',{}),
        Block('self','“It is where I, Captain Rowan Vale, spent twenty summers.”',{}),
        Block('reaction','Mira saw this man was the Captain.',{}),
        Block('short','“The shoals reach to the island,” said the Captain.',{}),
        Block('break','***',{}),
        Block('full',f'“Here is the map,” said Captain Rowan Vale. “{confirmation}”',{}),
        Block('more','“The first inlet is too narrow,” said the Captain.',{}),
    ]
    if later=='prior':
        blocks.insert(2,Block('other_instructor','Another old man joined the projection.',{}))
    if later=='ended_before_confirmation':
        blocks.insert(5,Block('end','The recording ended. Mira called for help.',{}))
    if later is True:
        blocks.extend([
            Block('arrival','Another Captain entered and stood by the door.',{}),
            Block('other','“Stop this scene,” said the Captain.',{}),
        ])
    if later=='ended':
        blocks.extend([
            Block('end','The recording ended. Mira turned toward the door.',{}),
            Block('other','“Close the door,” said the Captain.',{}),
        ])
    blocks.extend([Block('change','***',{}),Block('outside','“Prepare the deck,” said the Captain.',{})])
    document = Document('Charting the Coast','text','credited-instructor',blocks)
    before,after = (plan(document,{'full_cast':True},rule_revision=revision)
                    for revision in ('faithful-415','faithful-416'))
    def speakers(result):
        cast = result['full_cast']
        roles = {role['id']:role['label'] for role in cast['roles']}
        return [(quote['parts'][0]['block'],roles.get(quote['speaker'])) for quote in cast['quotation_fragments']]

    if matched:
        assert {part for part,label in speakers(after) if label=='Captain Rowan Vale'}=={
            'first','second','self','short','full','more'}
        for block in ('other','outside'):
            if block=='other' and later=='ended':
                assert (block,'Captain Rowan Vale') in speakers(before)
                assert (block,'the Captain') in speakers(after)
                continue
            assert [(part,label) for part,label in speakers(after) if part==block]==[
                (part,label) for part,label in speakers(before) if part==block]
    elif later=='ended_before_confirmation':
        assert {part for part,label in speakers(after) if label=='Captain Rowan Vale'}=={'full','more'}
        assert ('first','the old man') in speakers(after)
        assert ('second','the old man') in speakers(after)
    else:
        assert speakers(after)==speakers(before)
    assert any('said the Captain' in line['text'] and line['cast']['speaker']=='narrator'
               for line in after['utterances'])


@pytest.mark.parametrize(('stage','closing','matched'),[
    ('He paused. “The current will change.”','“We follow it,” said the Captain.',True),
    ('His nostrils flared. “This old recording can only show you so much.”',
     '“We follow it,” said the Captain.',True),
    ('Mira skipped past that too since she had it already. Then— “The current changes here!”',
     '“We follow it,” said the Captain.',True),
    ('Mira skipped past that too since she had it already. Then— “The current changes here!”',
     '“We follow it,” said Theo.',False),
    ('Mira skipped past that too since she had it already. Then— “The current changes here!”',
     'The recording ended. “We follow it,” said Captain Rowan Vale.',False),
    ('His nostrils flared. “The current will change.”','“We follow it,” said the Captain.',False),
    ('Mira paused. “The current will change.”','“We follow it,” said the Captain.',False),
])
def test_recorded_instructor_continues_over_printed_stage_directions(stage,closing,matched):
    blocks = [
        Block('viewer','“Start the lesson,” said Mira.',{}),
        Block('credit','Primary Author: Captain Rowan Vale',{}),
        Block('opening','“I mapped this coast,” said the old man.',{}),
        Block('name','“It is where I, Captain Rowan Vale, spent twenty summers.”',{}),
        Block('reaction','Mira saw this man was the Captain.',{}),
        Block('break','***',{}),
        Block('full','“Here is my map,” said Captain Rowan Vale. “I, Captain Rowan Vale. I mapped it.”',{}),
        Block('lead','“Watch the channel,” said the Captain.',{}),
        Block('stage',stage,{}),
        Block('finish',closing,{}),
    ]
    document = Document('The Channel','text','continuing-credited-instructor',blocks)
    before,after = (plan(document,{'full_cast':True},rule_revision=revision)
                    for revision in ('faithful-416','faithful-417'))
    def speakers(result):
        cast = result['full_cast']
        roles = {role['id']:role['label'] for role in cast['roles']}
        return {q['id']:(q['parts'],roles.get(q['speaker'])) for q in cast['quotation_fragments']}

    prior,current = speakers(before),speakers(after)
    changes = [row for quote,row in current.items() if row!=prior[quote]]
    assert changes==([([{'block':'stage','start':stage.index('“'),'end':len(stage)}],'Captain Rowan Vale')]
                      if matched else [])
    assert any(stage.split('“')[0].strip() in utterance['text']
               and utterance['cast']['speaker']=='narrator' for utterance in after['utterances'])


@pytest.mark.parametrize(('declaration','earlier_action','resumed_action','following_speaker','resolved'),[
    ('Rowan Vale, World Rank #5, A.K.A. the Ash Keeper, had arrived late.',
     'The Ash Keeper lifted his cup and started drinking. Then he looked at his opponent.',
     'The Keeper took another swig. Then he pointed at Lucan.',
     'Lucan',3),
    ('Rowan Vale, also known as the Ash Keeper, came in smiling.',
     'The Ash Keeper took a sip from his cup. He gave his companion a sharp look.',
     'The Ash Keeper drank again. Then he wagged a finger at Lucan Moss.',
     'Lucan Moss',3),
    ('“Rowan Vale, also known as the Ash Keeper,” someone muttered.',
     'The Ash Keeper took a sip from his cup. He gave his companion a sharp look.',
     'The Keeper drank again. Then he pointed at Lucan.',
     'Lucan',0),
    ('Rowan Vale, also known as the Ash Keeper, came in. Cal Rowan, also known as the Ash Keeper, followed.',
     'The Ash Keeper took a sip from his cup. He gave his companion a sharp look.',
     'The Keeper drank again. Then he pointed at Lucan.',
     'Lucan',0),
    ('Rowan Vale, also known as the Ash Keeper, came in smiling.',
     'The Ash Keeper lowered his cup. Then she looked at her companion.',
     'The Keeper drank again. Then he pointed at Lucan.',
     'Lucan',0),
    ('Rowan Vale, also known as the Ash Keeper, came in smiling.',
     'The Ash Keeper lifted an empty cup. Then he looked at his companion.',
     'The Keeper took another swig. Then he pointed at Lucan.',
     'Lucan',1),
    ('Rowan Vale, also known as the Ash Keeper, came in smiling.',
     'The Ash Keeper lifted his cup and started drinking. Then he looked at his opponent.',
     'The Keeper took another swig. Then he pointed at Lucan.',
     'Ansel',1),
])
def test_declared_epithet_identifies_an_addressed_question_and_resumed_action(
        declaration,earlier_action,resumed_action,following_speaker,resolved):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    question='“Did you notice the missing glass?” he sighed.'
    bridge=f'“Oh!” {resumed_action} “You should have told me.”'
    doc=Document('At the table','text','declared-epithet',[
        Block('alias',declaration,{}),Block('lead',earlier_action,{}),Block('ask',question,{}),
        Block('reply','“Yes,” said Lucan Moss, looking away. “I saw it.”',{}),
        Block('resume',bridge,{}),Block('answer',f'“I did tell you,” said {following_speaker}.',{})])
    old,new=[plan(doc,{'full_cast':True},rule_revision=r) for r in ('faithful-384',RULES)]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    cast=new['full_cast']
    roles={r['id']:r['label'] for r in cast['roles']}
    relevant=[row for row in cast['quotation_fragments'] if row['parts'][0]['block'] in ('ask','resume')]
    assert [roles.get(row['speaker']) for row in relevant].count('Rowan Vale')==resolved
    if resolved:
        found,=[row for row in cast['identity_links'] if row['basis']=='declared_epithet']
        assert found['forms']==['Rowan Vale','the Ash Keeper']
        assert {b['block'] for b in relevant[0]['attribution_witness']['parts']}=={'alias','lead','ask','reply'}
        assert any(take['cast']['speaker']=='narrator' and 'he sighed' in take['text'] for take in new['utterances'])
    if resolved==3:
        assert {b['block'] for b in relevant[-1]['attribution_witness']['parts']}=={
            'alias','lead','ask','reply','resume','answer'}
        assert [roles[row['speaker']] for row in cast['quotation_fragments'] if row['parts'][0]['block']=='answer']==[
            following_speaker]


@pytest.mark.parametrize(('initials','expansion','spoken_name','asker','gesture','thanker','count'),[
    ('SCA','Silver Coast Archive','Elias','Lucan','He','Lucan',3),
    ('S.C.A.','Silver Coast Archive','Elias','Lucan','He','Lucan',3),
    ('SCA','Silver Coast Bureau','Elias','Lucan','He','Lucan',0),
    ('SCA','Silver Coast Archive','Emil','Lucan','He','Lucan',0),
    ('SCA','Silver Coast Archive','Elias','Elias Brooks','He','Elias Brooks',0),
    ('SCA','Silver Coast Archive','Elias','Lucan','She','Lucan',2),
    ('SCA','Silver Coast Archive','Elias','Lucan','He','Ansel',2),
])
def test_profiled_greeter_explains_a_term_and_continues_after_a_short_self_introduction(
        initials,expansion,spoken_name,asker,gesture,thanker,count):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    doc=Document('The station','text','profiled-greeter-exchange',[
        Block('arrival','A thin, slick-haired man came out to greet them.',{}),
        Block('name','Elias Calder',{}),Block('level','Essence Level 66',{}),
        Block('class','Class: Wind Archmage',{}),Block('faction','Faction: Silver Coven.',{}),
        Block('greeting',f'The man smiled brightly. "Are you here for {initials}?"',{}),
        Block('echo',f'"{initials}?" said {asker}.',{}),
        Block('definition',f'"That’s short for {expansion}."',{}),
        Block('accepted','"We’re going there. Yes," said Rowan.',{}),
        Block('introduction',f'"Great! I’m {spoken_name}. I can show the way. See that?”',{}),
        Block('pointing',f'{gesture} pointed into the distance. This quiet beach stretched towards the cliffs.',{}),
        Block('directions','"That’s the entrance. Take the path above the beach."',{}),
        Block('thanks',f'"Thank you!" said {thanker}.',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=revision) for revision in ('faithful-385',RULES)]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    cast=new['full_cast']
    roles={role['id']:role['label'] for role in cast['roles']}
    excerpts={row['parts'][0]['block']:row for row in cast['quotation_fragments']}
    assert roles[excerpts['greeting']['speaker']]=='Elias Calder'
    assert roles[excerpts['echo']['speaker']]==asker
    assert roles[excerpts['accepted']['speaker']]=='Rowan'
    assert roles[excerpts['thanks']['speaker']]==thanker
    selected=[excerpts[name] for name in ('definition','introduction','directions')
              if roles.get(excerpts[name]['speaker'])=='Elias Calder']
    assert len(selected)==count
    for fragment in selected:
        assert fragment['basis']=='verified_cast_report'
        evidence=fragment['attribution_witness']['parts']
        assert {'arrival','name','greeting','echo','definition','accepted','introduction'} <= {
            part['block'] for part in evidence}
    if count==3:
        assert {'pointing','directions','thanks'} <= {
            part['block'] for part in excerpts['directions']['attribution_witness']['parts']}
    if not count:
        assert old['full_cast']['quotation_fragments']==cast['quotation_fragments']
    assert any(take['cast']['speaker']=='narrator' and 'pointed into the distance' in take['text']
               for take in new['utterances'])


@pytest.mark.parametrize(('reaction','opening_tag','intervening','short_tag','closing_tag','count'),[
    ("Beside him, Field Rank #4 D'Este Valen shook his head.",'','','snorted Valen.','',3),
    ("To his side, D'Este Valen raised an eyebrow.",'','','scoffed Valen.','',3),
    ("Rowan looked up. Alongside him, D'Este Valen let out a snort.",'','','snorted Valen.','',3),
    ("Beside him, D'Este Valen shook his head.",'','***','snorted Valen.','',1),
    ("Beside him, D'Este Valen shook his head.",'','"Agreed," said Vera Valen.','snorted Valen.','',1),
    ("Beside him, D'Este Valen shook his head.",'','','snorted Rowe.','',1),
    ("Beside him, D'Este Valen shook his head.",'','','snorted Valen.',' said Rowan Frost.',1),
    ("Beside him, D'Este Valen shook his head.",' said Rowan Frost.','','snorted Valen.','',0),
    ("D'Este Valen stood near the case. He shook his head.",'','','snorted Valen.','',0),
])
def test_named_companion_reaction_and_reported_surname(
        reaction,opening_tag,intervening,short_tag,closing_tag,count):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    opening_stop = ',' if opening_tag else '.'
    closing_stop = ',' if closing_tag else '.'
    doc=Document('The station','text','named-companion-reaction',[
        Block('introduce','“We shall see,” said D’Este Valen.',{}),
        Block('opening',f'{reaction} “You brought the wrong case{opening_stop}”{opening_tag}',{}),
        Block('listener','“Which one?” asked Rowan Frost.',{}),
        *([Block('intervening',intervening,{})] if intervening else []),
        Block('return',f'“Mercy,” {short_tag} “You know which one{closing_stop}”{closing_tag}',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=revision) for revision in ('faithful-386',RULES)]
    old_cast,new_cast=(value['full_cast'] for value in (old,new))
    old_ranges=[row['parts'] for row in old_cast['quotation_fragments']]
    assert old_ranges==[row['parts'] for row in new_cast['quotation_fragments']]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    roles={item['id']:item['label'] for item in new_cast['roles']}
    picks=[row for row in new_cast['quotation_fragments']
           if row['parts'][0]['block'] in {'opening','return'} and row.get('basis')=='verified_cast_report']
    assert len(picks)==count
    assert all(roles[row['speaker']]=='D’Este Valen' for row in picks)
    intro=next(row for row in new_cast['quotation_fragments'] if row['parts'][0]['block']=='listener')
    assert roles[intro['speaker']]=='Rowan Frost'
    for row in picks:
        proof={part['block'] for part in row['attribution_witness']['parts']}
        assert 'opening' in proof
        if row['parts'][0]['block']=='return':
            assert {'opening','listener','return'}<=proof
    assert any(row['cast']['speaker']=='narrator' and reaction.split()[-2] in row['text']
               for row in new['utterances'])


@pytest.mark.parametrize(('closing','reply','recovers'),[
    ('"', '“You have missed the point,” said D’Este Valen. “Who had the key?”',True),
    ('"', '“Who had the key?” asked D’Este Valen.',True),
    ('"', '“Who had the key?” The lights went out.',False),
    ('"', '“You have missed the point,” said on the radio.',False),
    ('”', '“You have missed the point,” said D’Este Valen. “Who had the key?”',False),
])
def test_reported_curly_quote_closes_preceding_mixed_cutoff(closing,reply,recovers):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    cut_off=f'Morgan Frost shook his head. “The road was blocked—{closing}'
    doc=Document('The station','text','reported-curly-restart',[
        Block('before','“I went there,” said Morgan Frost.',{}),
        Block('cutoff',cut_off,{}),
        Block('reply',reply,{}),
        Block('after','“You did,” said Morgan Frost.',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=revision) for revision in ('faithful-387',RULES)]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    before,after=(value['full_cast'] for value in (old,new))
    if not recovers:
        assert before['quotation_fragments']==after['quotation_fragments']
        return
    roles={item['id']:item['label'] for item in after['roles']}
    recovered=next(q for q in after['quotation_fragments'] if q['parts'][0]['block']=='cutoff')
    assert recovered['parts']==[{'block':'cutoff','start':cut_off.index('“'),'end':len(cut_off)}]
    assert recovered['mixed_delimiters']
    first_reply=next(q for q in after['quotation_fragments'] if q['parts'][0]['block']=='reply')
    assert first_reply['parts']==[{'block':'reply','start':0,'end':reply.index('”')+1}]
    assert first_reply['basis']=='explicit_reporting_clause'
    assert roles[first_reply['speaker']]=='D’Este Valen'
    assert any(row['cast']['speaker']=='narrator' and 'shook his head' in row['text']
               for row in new['utterances'])


@pytest.mark.parametrize(('pointed_at','interruption','other_full_name','links'),[
    ('Rowan','','',True),
    ('Elias','','',False),
    ('Rowan','***','',False),
    ('Rowan','','“We arrived together,” said Rowan Pike.',False),
])
def test_gesture_between_reports_joins_short_and_full_names(pointed_at,interruption,other_full_name,links):
    from audiobook.planner import RULES

    doc=Document('The late shift','text','gesture-first-name',[
        Block('full','“No,” said Rowan Blake. “You didn’t wake me.”',{}),
        Block('gesture',f'The warden shook her head. Then she pointed a finger at {pointed_at}, frowning. '
              '“You missed the late shift.”',{}),
        *([Block('interrupt',interruption,{})] if interruption else []),
        Block('short','“Did I?” said Rowan. “I thought the bell would ring.”',{}),
        *([Block('other',other_full_name,{})] if other_full_name else []),
    ])
    previous,current=[plan(doc,{'full_cast':True},rule_revision=revision)['full_cast']
                      for revision in ('faithful-388',RULES)]
    assert [q['parts'] for q in previous['quotation_fragments']]==[
        q['parts'] for q in current['quotation_fragments']]
    roles={role['id']:role['label'] for role in current['roles']}
    alias=[row for row in current.get('identity_links',())
           if row.get('basis')=='addressed_full_name' and 'Rowan Blake' in row['forms']]
    assert bool(alias)==links
    if links:
        link,=alias
        assert {part['block'] for part in link['evidence']}=={'full','gesture','short'}
        assert roles[link['role']]=='Rowan Blake'
    reports=[row for row in current['quotation_fragments']
             if row['parts'][0]['block']=='short' and row.get('basis')=='explicit_reporting_clause']
    assert len(reports)==1 and roles[reports[0]['speaker']]==('Rowan Blake' if links else 'Rowan')


@pytest.mark.parametrize(('name','outlook','follow_up','continues'),[
    ('Rowan Blake','I suspect she took the ferry.','Or maybe not. We’ll see.',True),
    ('Rowan Blake','She took the ferry.','Or maybe not. We’ll see.',False),
    ('Rowan Blake','I suspect she took the ferry.','It will be here soon.',False),
    ('Rhea','I suspect she took the ferry.','Or maybe not. We’ll see.',False),
])
def test_named_speaker_reconsiders_after_their_own_speculation(name,outlook,follow_up,continues):
    from audiobook.planner import RULES

    doc=Document('The ferry','text','named-reconsideration',[
        Block('seed','“We can wait,” said Rhea.',{}),
        Block('speculation',f'“I don’t know,” said Rowan Blake. He tapped his chin. “{outlook}”',{}),
        Block('follow',f'{name} licked his lips. “{follow_up}”',{}),
    ])
    result=plan(doc,{'full_cast':True},rule_revision=RULES)
    cast=result['full_cast']
    last=next(row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='follow')
    assert (last.get('basis')=='verified_cast_report')==continues
    if continues:
        role=next(row for row in cast['roles'] if row['id']==last['speaker'])
        assert role['label']=='Rowan Blake'
        assert {part['block'] for part in last['attribution_witness']['parts']}=={'speculation','follow'}
        assert any(row['cast']['speaker']=='narrator' and 'licked his lips' in row['text']
                   for row in result['utterances'])


@pytest.mark.parametrize('merge_to',[None,'Rowan Blake','Rhea'])
def test_reviewed_short_name_assignment_reopens_after_automatic_name_link(merge_to):
    from audiobook.core import digest
    from audiobook.planner import RULES

    reply='“Did I?” said Rowan. “I thought the bell would ring.”'
    doc=Document('The late shift','text','saved-gesture-first-name',[
        Block('captain','“Where were you?” asked Rhea.',{}),
        Block('full','“No,” said Rowan Blake. “You didn’t wake me.”',{}),
        Block('gesture','The warden sighed. Then she pointed a finger at Rowan. “You missed the late shift.”',{}),
        Block('short',reply,{}),
    ])
    prior=plan(doc,{'full_cast':True},rule_revision='faithful-388')
    ids={row['label']:row['id'] for row in prior['full_cast']['roles']}
    end=reply.index('”')+1
    span={'block':'short','start':0,'end':end,'speaker':ids['Rowan'],'reviewed':True,
          'reason':'The source report says Rowan.','expected_source_sha256':digest(reply[:end].encode())}
    policy={'source_sha256':doc.source_sha256,'spans':[span]}
    if merge_to:
        policy['role_merges']={ids['Rowan']:ids[merge_to]}
    current=plan(doc,{'full_cast':policy},rule_revision=RULES)
    expected=ids[merge_to or 'Rowan Blake']
    assert current['policy']['full_cast']['spans']==[span]
    assert ids['Rowan'] not in {row['id'] for row in current['full_cast']['roles']}
    assert next(q for q in current['full_cast']['quotation_fragments']
                if q['parts'][0]['block']=='short')['speaker']==expected
    assert next(q for q in current['full_cast']['quotation_fragments']
                if q['parts'][0]['block']=='full')['speaker']==ids['Rowan Blake']
    assert any(row['cast']['speaker']==expected and 'Did I?' in row['text'] for row in current['utterances'])


@pytest.mark.parametrize(('subject','whisper','address','turn','returning','gap','recovers'),[
    ('He','he whispered.','Commander?','Rowan','Rowan','',True),
    ('She','she whispered.','Ma’am?','Rowan','Rowan','',True),
    ('He','Ivor whispered.','Commander?','Rowan','Rowan','',False),
    ('He','he whispered.','What now?','Rowan','Rowan','',False),
    ('He','he whispered.','Commander?','Ivor','Rowan','',False),
    ('He','he whispered.','Commander?','Rowan','Ivor','',False),
    ('He','he whispered.','Commander?','Rowan','Rowan','***',False),
])
def test_ranked_observer_keeps_their_replies_separate_from_the_subordinate(
        subject,whisper,address,turn,returning,gap,recovers):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    possessive,object_case=('His','him') if subject=='He' else ('Her','her')
    doc=Document('The station','text','ranked-observer-exchange',[
        Block('ivor','“I’ll wait,” said Ivor Lake.',{}),
        Block('scene','***',{}),
        Block('profile','At the outer railing, Rowan Pike, Fleet Rank 17, stood by the control panel. '
              'Watching as Ivor Lake closed the gate.',{}),
        Block('whisper',f'{subject} sensed a vibration in the platform. “At last,” {whisper}',{}),
        Block('deputy',f'{possessive} deputy called behind {object_case}. “{address} Do you hear it too?”',{}),
        *([Block('interruption',gap,{})] if gap else []),
        Block('turn',f'{turn} turned around. “It’s starting!” The lights came on over the bay.',{}),
        Block('direction',f'“Watch closely!” {subject.lower()} said, heart racing. “The water will rise first.”',{}),
        Block('settles',f'The others nodded. Then {returning} looked back.',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=revision) for revision in ('faithful-389',RULES)]
    before,after=(result['full_cast']['quotation_fragments'] for result in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    if not recovers:
        assert before==after
        return
    names={role['id']:role['label'] for role in new['full_cast']['roles']}
    selected=[row for row in after if names.get(row['speaker'])=='Rowan Pike']
    assert [row['parts'][0]['block'] for row in selected]==['whisper','turn','direction','direction']
    assert all(row['basis']=='verified_cast_report' for row in selected)
    assert all({p['block'] for p in row['attribution_witness']['parts']}
               =={'profile','whisper','deputy','turn','direction','settles'} for row in selected)
    assert next(row for row in after if row['parts'][0]['block']=='deputy')['speaker']==next(
        row for row in before if row['parts'][0]['block']=='deputy')['speaker']
    assert any(take['cast']['speaker']=='narrator' and 'closed the gate' in take['text'] for take in new['utterances'])


@pytest.mark.parametrize(('short','address','named_adviser','reported_adviser','opening_voice','recovers'),[
    ('Shaw','Captain','Vera','Vera','he',True),
    ('Alden','Commander','Vera','Vera','he',True),
    ('Ivor','Captain','Vera','Vera','he',False),
    ('Shaw','friend','Vera','Vera','he',False),
    ('Shaw','Captain','Vera','Nora','he',False),
    ('Shaw','Captain','Nora','Nora','he',False),
    ('Shaw','Captain','Vera','Vera','she',False),
])
def test_ranked_leader_and_adviser_follow_their_own_reported_actions(
        short,address,named_adviser,reported_adviser,opening_voice,recovers):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    doc=Document('The watch','text','ranked-adviser-exchange',[
        Block('intro','He watched the crew assemble. He was Fleet Rank #8, Alden Shaw. The Red Captain.',{}),
        Block('outcry',f'“Splendid!” {opening_voice} boomed. He slapped his chest. “They’re both ready!”',{}),
        Block('question',f'“Who do you think should go first, {address}?” It was his adviser, '
              f'{named_adviser}—a young woman in a grey coat.',{}),
        Block('rebuke',f'“What?” {short} frowned. He nudged a tray toward the desk; it rattled against '
              'Vera’s cup. “You always ask about the schedule!”',{}),
        Block('apology',f'“Sorry…” winced {reported_adviser}, rubbing her wrist.',{}),
        Block('reply',f'{short} rubbed his chin, and sighed. “I’ll decide tomorrow.” Smiling, he took a sip. '
              '“They trained well!” He let out a hearty laugh.',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=revision) for revision in ('faithful-390',RULES)]
    before,after=(plan['full_cast']['quotation_fragments'] for plan in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    if not recovers:
        assert after==before
        return
    labels={row['id']:row['label'] for row in new['full_cast']['roles']}
    assert [labels[row['speaker']] for row in after]==[
        'Alden Shaw','Alden Shaw','Vera','Alden Shaw','Alden Shaw','Vera','Alden Shaw','Alden Shaw']
    for row in after:
        assert row['basis']=='verified_cast_report'
        assert {part['block'] for part in row['attribution_witness']['parts']}=={
            'intro','outcry','question','rebuke','apology','reply'}
    for phrase in ('slapped his chest','rubbing her wrist','took a sip'):
        assert any(take['cast']['speaker']=='narrator' and phrase in take['text'] for take in new['utterances'])
    assert not new['full_cast']['fallbacks']
    for phrase,label in (('Who do you think should go first','Vera'),
                         ('You always ask about the schedule','Alden Shaw'),
                         ('They trained well','Alden Shaw')):
        assert any(take['cast']['label']==label and phrase in take['text'] for take in new['utterances'])


@pytest.mark.parametrize(('preparation','rank','closing_address','intervening','recovers'),[
    ('Elen Marr','Fleet Rank #13','Commander',False,True),
    ('Marr Elen','Fleet Rank #13','Commander',False,True),
    ('Elen Marr','Fleet Rank #14','Commander',False,False),
    ('Elen Marr','Harbor Rank #13','Commander',False,False),
    ('Elen Marr','Fleet Rank #13','Captain',False,False),
    ('Elen Marr','Fleet Rank #13','Commander',True,False),
])
def test_planned_contact_identifies_remote_voice_across_chapters(
        preparation,rank,closing_address,intervening,recovers):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    earlier={'chapter_id':'before-call'}
    later={'chapter_id':'during-call'}
    opening=f'Elen Marr, {rank} and lookout of the harbor, was waiting as she activated her radio.'
    doc=Document('The watch','text','planned-remote-contact',[
        Block('device',f'One {preparation}, Fleet Rank #13, had a radio clutched tight in her palm.',earlier),
        Block('thought','Elen thought she saw smoke by the gate.',earlier),
        Block('intention','If it was true, her commander—the Fleet Rank #8 Daria Voss, '
              'the Red Banner—would want to know.',earlier),
        *([Block('earlier-call',opening,earlier),Block('earlier-break','***',earlier)] if intervening else []),
        Block('break','***',later),
        Block('opening',opening,later),
        Block('signal','An angry voice crackled through. Nearby doors slammed.',later),
        Block('incoming','“This must be urgent,” it said. Followed by a sigh. “I’m in the middle of something.” '
              'Noise in the background. “Make it quick.”',later),
        Block('outgoing','“It is urgent, Commander,” said Elen. “The gate is down.”',later),
        Block('prompt','“Oh!” There was a loud rattling sound. Then a groan, like a bolt had snapped. “Go on.”',later),
        Block('finish',f'“{closing_address}—the patrol sees smoke.”',later),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=rev) for rev in ('faithful-391',RULES)]
    previous,current=(p['full_cast']['quotation_fragments'] for p in (old,new))
    assert [q['parts'] for q in previous]==[q['parts'] for q in current]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    if not recovers:
        assert current==previous
        return
    roles={role['id']:role['label'] for role in new['full_cast']['roles']}
    assert [roles[row['speaker']] for row in current]==[
        'Daria Voss','Daria Voss','Daria Voss','Elen Marr','Elen Marr','Daria Voss','Daria Voss','Elen Marr']
    verified=[row for row in current if row.get('basis')=='verified_cast_report']
    assert len(verified)==6
    for row in verified:
        assert {part['block'] for part in row['attribution_witness']['parts']}=={
            'device','thought','intention','opening','signal','incoming','outgoing','prompt','finish'}
    for phrase in ('Nearby doors slammed','Followed by a sigh','There was a loud rattling sound'):
        assert any(take['cast']['speaker']=='narrator' and phrase in take['text'] for take in new['utterances'])


@pytest.mark.parametrize('conflict',[None,'wrong_name','wrong_pronoun','arrival','other_reply','different_relation','scene_break'])
def test_named_exchange_keeps_one_speakers_turn_across_tags_and_actions(conflict):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    closing_name = 'Matteo Green' if conflict=='wrong_name' else 'Julian Frost'
    closing_relationship = 'husband' if conflict=='different_relation' else 'partner'
    pronoun = 'He' if conflict=='wrong_pronoun' else 'She'
    extra = {
        'arrival':'Another traveler arrived.',
        'other_reply':'“Go ahead,” said Matteo Green.',
        'scene_break':'***',
    }.get(conflict)
    doc=Document('The station','text','witnessed-addressed-conversation',[
        Block('known','“I have the tickets,” said Nora Lake.',{}),
        Block('cut','***',{}),
        Block('intro','“You’re Nora Lake, aren’t you? Nora Lake,” Julian Frost purred, drawing out the words. '
              'Then he grinned. “We have a lot to discuss.”',{}),
        Block('origin','He thought of that line, just then.',{}),
        Block('request',f'{pronoun} frowned. “What do you need?”',{}),
        Block('answer','“Well,” he said with a smile. “I can get you into the exhibition.”',{}),
        Block('gesture','He raised his eyebrows. “Would you like to come with me?”',{}),
        *([Block('extra',extra,{})] if extra else []),
        Block('refusal','“I have a partner,” she replied softly. “I’m waiting here.”',{}),
        Block('echo','“Your partner could come too,” he said, smiling.',{}),
        Block('departure','She turned on her heel and walked away.',{}),
        Block('follows','So he forced a smile and ran after her. “Your partner can meet us by the door.”',{}),
        Block('followup','“Did you hear me?” He snapped. He hurried to catch up. “Please wait a moment.”',{}),
        Block('close',f'Now {closing_name} hoped her {closing_relationship} was at the other entrance.',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=rev) for rev in ('faithful-392',RULES)]
    before,after=(p['full_cast']['quotation_fragments'] for p in (old,new))
    assert [q['parts'] for q in before]==[q['parts'] for q in after]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    if conflict:
        assert after==before
        return
    changed = [y for x,y in zip(before,after,strict=True) if x['speaker']!=y['speaker']]
    assert [q['parts'][0]['block'] for q in changed]==[
        'intro','answer','answer','gesture','echo','follows','followup','followup']
    names={role['id']:role['label'] for role in new['full_cast']['roles']}
    assert {names[q['speaker']] for q in changed}=={'Julian Frost'}
    for q in changed:
        proof=q['attribution_witness']['parts']
        assert proof[0]['block']=='intro' and proof[-1]['block']=='close'
    for phrase in ('raised his eyebrows','hurried to catch up','thought of that line'):
        assert any(phrase in take['text'] and take['cast']['speaker']=='narrator' for take in new['utterances'])


@pytest.mark.parametrize(('conflict','number'),[
    (None,4),('different_subject',0),('missing_profile',0),('changed_description',1),
    ('unconfirmed_admission',1),('scene_break',1),('different_reaction',1),
])
def test_profiled_applicant_owns_the_wait_question_and_interrupted_protest(conflict,number):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    subject = 'He' if conflict=='different_subject' else 'She'
    description = 'dark-haired' if conflict=='changed_description' else 'red-haired'
    gesture = 'turned his back' if conflict=='unconfirmed_admission' else 'nodded'
    reaction = 'he' if conflict=='different_reaction' else 'she'
    doc=Document('The gate','text','profiled-admission-dialogue',[
        Block('line','People waited in line outside. A red-haired woman was arguing with the gate attendant.',{}),
        Block('profile','Mara Venn',{}),
        Block('level','Training Level 54' if conflict=='missing_profile' else 'Essence Level 54',{}),
        Block('class','Class: Storm Mage',{}),
        Block('faction','Faction: Rain Council',{}),
        Block('claim',f'“I have a guest pass!” {subject} cried, holding up a blue card.',{}),
        Block('refusal','“Miss,” he tried explaining. “You must wait until a seat opens—”',{}),
        Block('wait','“And how long will that take?!”',{}),
        *([Block('cut','***',{})] if conflict=='scene_break' else []),
        Block('visitor',f'A visitor walked up. The gate attendant took one look at him, frowned, and {gesture}.',{}),
        Block('direction','“Ah! Right this way, sir!”',{}),
        Block('objection',f'For a moment the {description} lady looked furious—“Why can he go in—”',{}),
        Block('pause',f'Then {reaction} recognized him. And stopped mid-sentence, staring. '
              f'{reaction.title()} paused. “… Oh.”',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=rev) for rev in ('faithful-393',RULES)]
    before,after=(p['full_cast']['quotation_fragments'] for p in (old,new))
    assert [q['parts'] for q in before]==[q['parts'] for q in after]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    changed=[b for a,b in zip(before,after,strict=True) if a['speaker']!=b['speaker']]
    assert [q['parts'][0]['block'] for q in changed]==['claim','wait','objection','pause'][:number]
    labels={r['id']:r['label'] for r in new['full_cast']['roles']}
    assert all(labels[q['speaker']]=='Mara Venn' for q in changed)
    if number==4:
        assert all(q['attribution_witness']['parts'][0]['block']=='line' for q in changed)
        for phrase in ('holding up a blue card','stopped mid-sentence'):
            assert any(phrase in take['text'] and take['cast']['speaker']=='narrator' for take in new['utterances'])


@pytest.mark.parametrize(('conflict','closer'),[
    (None,'”'),(None,'"'),('wrong_voice','”'),('same_person','”'),('no_shared_topic','”'),
    ('third_speaker','”'),('scene_break','”'),
])
def test_named_parent_explains_comparison_around_the_childs_example(conflict,closer):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    parent = 'Simon' if conflict=='same_person' else 'Ada'
    subject = 'he' if conflict=='wrong_voice' else 'she'
    comparison = 'The new runner took twelve minutes. One attempt.'
    if conflict=='no_shared_topic':
        comparison = 'The new runner placed first and left before lunch.'
    doc=Document('The trial','text','named-family-comparison',[
        Block('child','“I don’t understand,” said Simon Vale. He had been following the race with his mother.',{}),
        Block('question','Simon studied the board. “Didn’t someone break that record last week?”',{}),
        Block('parent',f'His mother, {parent}, looked over. {parent} knew all the earlier results. '
              f'“Well, son,” {subject} said in a low voice. “You remember those other runners, don’t you?”',{}),
        Block('example','“Yeah. Like the runner who won in May.”',{}),
        Block('earlier','“Well, he took fourteen minutes in three attempts. Another runner took thirteen minutes.”',{}),
        Block('gesture','She shook her head.',{}),
        *([Block('cut','***',{})] if conflict=='scene_break' else []),
        Block('result',f'“{comparison}{closer}'+(' said Mark Ellis.' if conflict=='third_speaker' else ''),{}),
        Block('ack','“…Oh.”',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=rev) for rev in ('faithful-393',RULES)]
    before,after=(p['full_cast']['quotation_fragments'] for p in (old,new))
    assert [q['parts'] for q in before]==[q['parts'] for q in after]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    if conflict:
        assert before==after
        return
    labels={r['id']:r['label'] for r in new['full_cast']['roles']}
    changed=[b for a,b in zip(before,after,strict=True) if a['speaker']!=b['speaker']]
    assert [q['parts'][0]['block'] for q in changed]==['parent','parent','earlier','result']
    assert {labels[q['speaker']] for q in changed}=={'Ada'}
    assert all({p['block'] for p in q['attribution_witness']['parts']}==
               {'child','question','parent','example','earlier','gesture','result','ack'} for q in changed)
    for phrase in ('said in a low voice','shook her head'):
        assert any(phrase in take['text'] and take['cast']['speaker']=='narrator' for take in new['utterances'])


@pytest.mark.parametrize('conflict',[None,'other_title','other_visitor','extra_voice','scene_break'])
def test_profiled_visitor_keeps_his_followup_remarks_after_a_named_response(conflict):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    closing_title = 'Captain North' if conflict=='other_title' else 'Captain Vale'
    final_voice = 'woman' if conflict=='other_visitor' else 'man'
    extras = {'extra_voice':'Then another voice sounded.','scene_break':'***'}
    doc=Document('The road','text','profiled-visitor-farewell',[
        Block('arrival','A gray-haired old man scrambled out to catch him—',{}),
        Block('profile','Ivor Gray',{}),
        Block('level','Essence Level 63',{}),
        Block('class','Class: Wind Mage',{}),
        Block('faction','Faction: River Council',{}),
        Block('questions','“Is that true?” He said eagerly. “Captain Vale! Did you face Reed Ford?”',{}),
        Block('confirmation','“Uh. Yes,” said Otto Vale. “… How did you—”',{}),
        Block('admiration','“Amazing! I wish I could have seen the duel. It must have been close.”',{}),
        Block('thanks','“Thanks.”',{}),
        Block('look','For a moment the old man just stared at him. Looking him up and down, wide-eyed.',{}),
        Block('query','“What are you doing?”',{}),
        Block('apology','“Ah! Sorry. Just taking you in, good sir!”',{}),
        *([Block('extra',extras[conflict],{})] if conflict in extras else []),
        Block('departure','“Right. I’m going to go now.”',{}),
        Block('call',f'He heard the {final_voice}’s excited voice ring out behind him—'
              f'“It was an honor to meet you, {closing_title}! A true honor!”',{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=rev) for rev in ('faithful-393',RULES)]
    before,after=(p['full_cast']['quotation_fragments'] for p in (old,new))
    assert [q['parts'] for q in before]==[q['parts'] for q in after]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    if conflict:
        assert before==after
        return
    labels={r['id']:r['label'] for r in new['full_cast']['roles']}
    changed=[b for a,b in zip(before,after,strict=True) if a['speaker']!=b['speaker']]
    assert [q['parts'][0]['block'] for q in changed]==['admiration','apology','call']
    assert {labels[q['speaker']] for q in changed}=={'Ivor Gray'}
    assert all(q['attribution_witness']['parts'][0]['block']=='arrival'
               and q['attribution_witness']['parts'][-1]['block']=='call' for q in changed)
    for phrase in ('stared at him','voice ring out behind him'):
        assert any(phrase in take['text'] and take['cast']['speaker']=='narrator' for take in new['utterances'])


@pytest.mark.parametrize(('pronoun','expected'),[('her','Elin Frost'),('him',None)])
def test_lecture_banner_identifies_the_living_speaker(pronoun,expected):
    from audiobook.planner import RULES

    source=(f"A woman on a dais was lecturing, gesturing to the audience. A banner above {pronoun} read "
            "'Lecture on Wind, by World Rank #12, Elin Frost.' "
            '“The first gust bends around the roof.”')
    doc=Document('The hall','text','banner-lecturer',[Block('hall',source,{})])
    cast=plan(doc,{'full_cast':True},rule_revision=RULES)['full_cast']
    sign,spoken=cast['quotation_fragments']
    roles={role['id']:role['label'] for role in cast['roles']}
    assert sign['speaker'] is None
    assert roles.get(spoken['speaker'])==expected
    if expected:
        assert spoken['attribution_witness']['parts'][0]['block']=='hall'


@pytest.mark.parametrize(('lead','intro','speaker'),[
    ('A voice cut into the feed—','Field Reporter Novak here—','Field Reporter Novak'),
    ('A voice broke into the broadcast—','Correspondent Helen Vale here, ','Correspondent Helen Vale'),
    ('A voice cut into the feed—','We heard from Reporter Novak earlier. ',None),
    ('Lena wrote in her notebook—','Field Reporter Novak here—',None),
])
def test_field_reporter_retains_the_name_spoken_on_the_feed(lead,intro,speaker):
    from audiobook.planner import RULES

    doc=Document('The dock','text','field-reporter-voice',[
        Block('presenter','“What is happening?” said the reporter.',{}),
        Block('incoming',f'{lead}“{intro}The boats are turning back.”',{}),
        Block('return','“Keep watching,” said the reporter.',{}),
    ])
    cast=plan(doc,{'full_cast':True},rule_revision=RULES)['full_cast']
    roles={role['id']:role['label'] for role in cast['roles']}
    assert [roles.get(q['speaker']) for q in cast['quotation_fragments']]==[
        'the reporter',speaker,'the reporter']


@pytest.mark.parametrize(('closer','booth','reporter','recovers'),[
    ('“','In the Bronze Watch’s booth—','said a Harbor Guard Scout, all frantic.',True),
    ('"','In the Bronze Watch’s booth—','said a Harbor Guard Scout, all frantic.',True),
    ('“','At the Bronze Watch’s station—','reported a Harbor Guard Scout, breathless.',True),
    ('“','At the Bronze Watch’s station—','said the guard.',False),
    ('“','People in the hall heard this—','said a Harbor Guard Scout, all frantic.',False),
])
def test_radio_handoff_recovers_each_quotation_around_the_other_scouts_report(
        closer,booth,reporter,recovers):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    first_end = '”' if closer=='"' else '"'
    second_start = '“' if closer=='"' else '"'
    primary = f'Scout Roan was shouting into his handset—"Look at the size of it!{closer}'
    neighbor = f'{booth}“Captain, wait,{first_end} {reporter} {second_start}It’s already here!”'
    doc=Document('The watch','text','radio-handoff-boundaries',[
        Block('primary',primary,{}),Block('neighbor',neighbor,{}),
    ])
    old,new=[plan(doc,{'full_cast':True},rule_revision=rev) for rev in ('faithful-394',RULES)]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    cast=new['full_cast']
    labels={role['id']:role['label'] for role in cast['roles']}
    excerpts={block.id:block.source for block in doc.blocks}
    if not recovers:
        assert cast['quotation_fragments']==old['full_cast']['quotation_fragments']
        return
    reported = [(labels[q['speaker']],excerpts[part['block']][part['start']:part['end']])
                for q in cast['quotation_fragments'] for part in q['parts']]
    assert reported==[
        ('Scout Roan',f'"Look at the size of it!{closer}'),
        ('a Harbor Guard Scout',f'“Captain, wait,{first_end}'),
        ('a Harbor Guard Scout',f'{second_start}It’s already here!”'),
    ]
    scout=next(role for role in cast['roles'] if role['label']=='a Harbor Guard Scout')
    assert scout.get('scope_scene') is not None
    assert any(reporter in take['text'] and take['cast']['speaker']=='narrator' for take in new['utterances'])


@pytest.mark.parametrize(('introduction','lead','reply','speaker'),[
    ('We met its Commander—Vale, a veteran.', '“Secure the gate,” Nell told the Commander, who saluted. ',
     '“Aye, ma’am!”', 'Commander Vale'),
    ('They met its Commander—Vale, a veteran. Its old Commander—Ray, a sailor, was already there.',
     '“Secure the gate,” Nell told the Commander, who saluted. ', '“Aye, ma’am!”', 'Commander Vale'),
    ('They met its Commander—Vale, a veteran. They greeted the Commander—Ray, a sailor.',
     '“Secure the gate,” Nell told the Commander, who saluted. ', '“Aye, ma’am!”', None),
    ('“Wait at the gate,” Nell said to Commander Vale. “Send word.”', 'The Commander saluted—',
     '“Y-yes sir!', 'Commander Vale'),
    ('“Wait at the gate,” Nell said to Colonel Vale. “Send word.”', 'The Commander saluted—',
     '“Y-yes sir!', None),
])
def test_named_officeholder_reads_only_the_witnessed_reply(introduction,lead,reply,speaker):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    doc = Document('The watch','text','named-officeholder-reply',[
        Block('introduction',introduction,{}),Block('reply',lead+reply,{}),
        Block('departure','The messenger carried the sealed letter away.',{}),
    ])
    old,new = [plan(doc,{'full_cast':True},rule_revision=revision) for revision in ('faithful-397', RULES)]
    assert [word for take in old['utterances'] for word in words(take['text'])]==[
        word for take in new['utterances'] for word in words(take['text'])]
    cast = new['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    target = {'block':'reply','start':len(lead),'end':len(lead)+len(reply)}
    matches = [q for q in cast['quotation_fragments'] if target in q['parts']]
    if speaker is None:
        assert all(labels.get(q['speaker'])!='Commander Vale' for q in matches)
        if not reply.endswith('”'):
            assert not matches
        return
    match, = matches
    assert labels[match['speaker']]==speaker
    assert match['attribution_witness']['parts'][0]['block']=='introduction'
    assert any(lead[lead.index('who '):].strip() in take['text'] and take['cast']['speaker']=='narrator'
               for take in new['utterances']) if 'who ' in lead else True


@pytest.mark.parametrize(('before','passage','expected'),[
    ('','The sign above the door read, “Use the rear exit.”','quoted_label'),
    ('','At the bottom, there was a display. It read, “B7.”','quoted_label'),
    ('','The lettering said, “Thank you for all your help, and do come back soon!”','quoted_label'),
    ('','Painted across the bridge read ‘Welcome to the coast!’','quoted_label'),
    ('','A silver sword called the ‘Blade of Glass.’','quoted_label'),
    ('','That was how the ship got its name. ‘The Wanderer.’','quoted_label'),
    ('','She wielded the Tier 2 ‘Flame of Spring.’','quoted_label'),
    ('','She knew about her signature skill—it had helped before. ‘Stone Ward’ could repel arrows.',
     'quoted_label'),
    ('','Her new search strategy. ‘Start at the waterfront.’','quoted_label'),
    ('','She smiled with a ‘who, me?’ grin.','quoted_label'),
    ('','“There’s no need,” said Rosa, grinning a ‘who, me?’ grin.','quoted_label'),
    ('','Being “tired” was ordinary. And being ‘a little sleepy’ still made her irritable.','quoted_label'),
    ('','She saved the only copy they had. It was ‘City News, May 7, 1902 edition.’','quoted_label'),
    ('','He saw all sorts of teams—‘The Foxes,’ ‘The Knights,’ ‘The Hill Cats.’','quoted_label'),
    ('‘Introduction to Weaving,’ taught by','‘City Rank #6 Kiara Shaw’ at noon.','quoted_label'),
])
def test_quoted_print_stays_narration_and_out_of_model_speaker_targets(before,passage,expected):
    from audiobook import cast_analysis
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    blocks = ([Block('first',before,{})] if before else []) + [
        Block('body',passage,{}),Block('reply','“Look over here,” said Shirin.',{})]
    doc = Document('The harbor','text','printed-quotation-use',blocks)
    result = plan(doc,{'full_cast':True})
    cast = result['full_cast']
    printed = [q for q in cast['quotation_fragments']
               if any(part['block']=='body' for part in q['parts'])
               and q.get('narrative_use',{}).get('kind')==expected]
    assert len(printed)==(3 if 'sorts of teams' in passage else 1)
    assert all(q['speaker'] is None for q in printed)
    assert cast['quotation_fragments'][-1]['basis']=='explicit_reporting_clause'
    analysis = Analysis(doc,{},shared_speech=True,identity_revision=for_rules(RULES))
    assert {q['id'] for q in printed}.isdisjoint(q['id'] for q in cast_analysis.targets(analysis))


@pytest.mark.parametrize('passage',[
    'Shirin read the notice aloud, “Use the rear exit.”',
    '“Use the rear exit,” said the attendant beside the sign.',
    '“Have a very good day!” The sign by the door was blinking.',
    '“City Rank #6 Kiara Shaw at noon?” asked Shirin.',
])
def test_writing_near_a_turn_does_not_suppress_reported_speech(passage):
    doc = Document('The harbor','text','printed-quotation-control',[Block('body',passage,{})])
    result = plan(doc,{'full_cast':True})
    quote, = result['full_cast']['quotation_fragments']
    assert 'narrative_use' not in quote


@pytest.mark.parametrize(('paragraphs','expected'),[
    (['"Wait!” Ivo blinked. “I know where she went.”', 'They shut the gate.',
      '“Lead the way,” said Mira.'],
     ['"Wait!”','“I know where she went.”','“Lead the way,”']),
    (['“Have you heard it?" asked Mira, turning toward the sound. Gently she closed the door. “We should go.”',
      'They took the stairs.','“Watch your step,” said Ivo.'],
     ['“Have you heard it?"','“We should go.”','“Watch your step,”']),
    (['“That did it," gasped Mira; her voice sounded thin, awed. “Look at the clouds!”',
      'The people went back inside.','“Too late,” said Ivo.'],
     ['“That did it,"','“Look at the clouds!”','“Too late,”']),
    (['“If he read the warning… “','Ivo just blinked at her.',
      '“But he cannot read,” said Mira, blinking.','“Oh.”'],
     ['“If he read the warning… “','“But he cannot read,”','“Oh.”']),
])
def test_mixed_quote_restarts_keep_the_narrated_beat_outside_dialogue(paragraphs,expected):
    from audiobook.planner import RULES
    from audiobook.pronunciation import words

    document = Document('The stairs','text','mixed-quotation-restart',[
        Block(str(index),text,{}) for index,text in enumerate(paragraphs)])
    old,new = [plan(document,{'full_cast':True},rule_revision=rule) for rule in ('faithful-399',RULES)]
    assert [word for unit in old['utterances'] for word in words(unit['text'])]==[
        word for unit in new['utterances'] for word in words(unit['text'])]
    quotes = new['full_cast']['quotation_fragments']
    assert [paragraphs[int(part['block'])][part['start']:part['end']]
            for quote in quotes for part in quote['parts']]==expected
    assert all(len(quote['parts'])==1 for quote in quotes)
    for unit in new['utterances']:
        if any(beat in unit['text'] for beat in ('blinked','gasped','took the stairs','closed the door','shut the gate')):
            assert unit['cast']['speaker']=='narrator'


def test_mixed_quote_restart_preserves_a_corroborated_continued_paragraph():
    document = Document('The stairs','text','valid-multiple-quote-paragraphs',[
        Block('lead','“It started at dusk.',{}),
        Block('tail','“We waited all night,” said Mira.',{}),
    ])
    result = plan(document,{'full_cast':True})
    quote, = result['full_cast']['quotation_fragments']
    assert quote['continued']
    assert [part['block'] for part in quote['parts']]==['lead','tail']


@pytest.mark.parametrize(('gaze','expected'), [('her','Mira'),('him',None)])
def test_speaker_can_correct_her_words_after_people_react_to_her(gaze,expected):
    blocks = [
        Block('lead','"I know how to do that!" said Mira. She turned toward them. "I always stay calm!”',{}),
        Block('reaction',f'They all stared blankly at {gaze}.',{}),
        Block('repair','She winced. "...Nevermind. Can you show me?”',{}),
    ]
    document = Document('The stairs','text','mixed-quote-speaker-correction',blocks)
    cast = plan(document,{'full_cast':True})['full_cast']
    roles = {r['id']:r['label'] for r in cast['roles']}
    initial,continuation,repair = cast['quotation_fragments']
    assert roles[initial['speaker']]==roles[continuation['speaker']]=='Mira'
    assert roles.get(repair['speaker'])==expected
    if expected:
        assert [p['block'] for p in repair['attribution_witness']['parts']]==[b.id for b in blocks]


@pytest.mark.parametrize('lead',['','“The relief valve,” said Mira, pointing to the wall. '])
def test_named_confused_listener_answers_a_restarted_explanation(lead):
    paragraphs = ['“The valve is over there,” said Ivo.',
                  lead+'“You would look for the relief valve if you… “','Ivo just blinked at her.',
                  '“... You don’t know what that is,” said Mira, blinking.','“No.”']
    document = Document('The stairs','text','mixed-quote-named-listener',[
        Block(str(index),text,{}) for index,text in enumerate(paragraphs)])
    cast = plan(document,{'full_cast':True})['full_cast']
    roles = {r['id']:r['label'] for r in cast['roles']}
    assert roles[cast['quotation_fragments'][-1]['speaker']]=='Ivo'
    assert [p['block'] for p in cast['quotation_fragments'][-1]['attribution_witness']['parts']]==['1','2','3','4']


@pytest.mark.parametrize(('tail','owner'), [('', 'Mira'),(' said Ivo.','Ivo')])
def test_mixed_quotation_keeps_continuation_unless_the_next_quote_has_its_own_report(tail,owner):
    paragraph = '“That did it," gasped Mira; her voice sounded thin, awed. "Look at the clouds!”'+tail
    document = Document('The stairs','text','mixed-quote-continuation-ownership',[Block('scene',paragraph,{})])
    result = plan(document,{'full_cast':True})
    cast = result['full_cast']
    roles = {r['id']:r['label'] for r in cast['roles']}
    first,continuation = cast['quotation_fragments']
    assert roles[first['speaker']]=='Mira'
    assert roles[continuation['speaker']]==owner
    assert any('her voice sounded thin' in u['text'] and u['cast']['speaker']=='narrator'
               for u in result['utterances'])


def test_reported_mixed_sibling_retains_its_witnessed_closing_mark():
    paragraphs = [
        '“The ferry is still running," said Noor. "We can get to the pier before sunset?” '
        'He glanced at the platform. They shrugged. “We can ask the conductor.”',
        '"Tickets are needed after five," said Mira.',
        'She checked the display and put on her coat.',
    ]
    document = Document('The stairs','text','witnessed-mixed-sibling-precedence',[
        Block(str(index),text,{}) for index,text in enumerate(paragraphs)])
    cast = plan(document,{'full_cast':True})['full_cast']
    assert [paragraphs[int(p['block'])][p['start']:p['end']] for q in cast['quotation_fragments']
            for p in q['parts']]==[
                '“The ferry is still running,"','"We can get to the pier before sunset?”',
                '“We can ask the conductor.”','"Tickets are needed after five,"']


@pytest.mark.parametrize(('beat','tag','verified'), [
    ('Mira looked over her shoulder.', 'she said.', True),
    ('Mira paused.', 'she said softly.', True),
    ('Mira looked over his shoulder.', 'she said.', False),
    ('Mira looked at Ivo.', 'she said.', False),
])
def test_local_pronoun_report_uses_a_named_beat_without_another_actor(beat,tag,verified):
    paragraphs = [
        '“Can we open the gate?” asked Ivo.',
        f'{beat} “The latch is stuck,” {tag}',
        '“Try the other handle,” said Mira.',
    ]
    doc = Document('The gate','text','local-pronoun-report',[
        Block(str(index),text,{}) for index,text in enumerate(paragraphs)])
    after = plan(doc,{'full_cast':True})
    cast = after['full_cast']
    roles = {r['id']:r['label'] for r in cast['roles']}
    target = cast['quotation_fragments'][1]
    witness = target.get('attribution_witness')
    if verified:
        assert roles[target['speaker']]=='Mira'
        assert target['basis']=='verified_cast_report'
        assert [p['block'] for p in witness['parts']]==['1']
        prior = plan(doc,{'full_cast':True},rule_revision='faithful-400')
        assert not prior['full_cast']['quotation_fragments'][1].get('attribution_witness')
    else:
        assert not witness
    assert any(tag in u['text'] and u['cast']['speaker']=='narrator' for u in after['utterances'])


def test_epub_class_catalogue_uses_exact_formatted_options(tmp_path):
    from audiobook import jobs
    from audiobook.cast_displays import ROLE, inspect
    from test_upstream_epub import book

    source = tmp_path/'catalogue.epub'
    catalogue = (
        '<p>Choose your starting class.</p>'
        '<p>Class: Guide [Common]</p>'
        '<p><i>Guides read trails. Possible evolutions: Pathfinder, Keeper.</i></p>'
        '<p>Class: Weaver [Rare]</p>'
        '<p><em>Weavers work with light. First evolutions: Binder, Lensmaker.</em></p>'
        '<p>Ivo shut the menu.</p>'
        '<p>Choose your class evolution.</p>'
        '<p>Wind Keeper [Rare]: <i>Keepers can read clouds.</i></p>'
        '<p>Salt Weaver [Common]: <em>Weavers can make sea glass.</em></p>'
        '<p>The trial grants you the choice of a special class path.</p>'
        '<p>Sky Astronomer [Legendary]: <i>Astronomers make maps at dusk.</i></p>'
        '<p>Soul Weapon: Bell of Glass</p>')
    prose = (
        '<p>“Choose your class evolution,” said Ivo.</p>'
        '<p>Forgotten Book [Rare]: <i>A record of a vanished city.</i></p>'
        '<p>Undrawn Map [Common]: <i>An unfinished illustration.</i></p>')
    source.write_bytes(book({'catalogue':catalogue,'prose':prose},['catalogue','prose']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    saved = store.get(created['job'])
    recipe = inspect(saved,voice='cast:hal-9000')
    blocks = {row['id']:row['source'] for row in saved['document']['blocks']}
    spans = recipe['roles'][ROLE]['displayed_spans']
    expected = ['Guides read trails. Possible evolutions: Pathfinder, Keeper.',
                'Weavers work with light. First evolutions: Binder, Lensmaker.',
                'Wind Keeper [Rare]: Keepers can read clouds.',
                'Salt Weaver [Common]: Weavers can make sea glass.',
                'Sky Astronomer [Legendary]: Astronomers make maps at dusk.']
    assert [blocks[row['block']] for row in spans if row['reason'].startswith('Formatted description')]==expected
    assert not any(blocks[row['block']].startswith(('Forgotten Book','Undrawn Map')) for row in spans)
    result = plan(jobs.document(saved),{'full_cast':recipe})
    proposed = {row['block'] for row in spans}
    assert {part['block'] for unit in result['utterances'] if unit['cast']['speaker']==ROLE
            for part in unit['cast']['reading_parts']}==proposed
    assert store.get(saved['id'])==saved


def test_epub_class_catalogue_keeps_weapon_details_with_each_option(tmp_path):
    from audiobook.cast_displays import ROLE, inspect
    from test_upstream_epub import book

    options = [
        ('River Warden [Rare]','Wardens can part a current.','Tidal Reach','The rod can reach the riverbed.',
         'Lantern Form','The rod turns into a lantern.'),
        ('Wind Binder [Epic]','Binders can catch a breeze.','Air Loop','The cord can swing between rooftops.',
         'Antenna Form','The cord takes the shape of an antenna.'),
    ]
    body = ['<p>Second class evolutions unlocked.</p>']
    expected = []
    for heading,description,detail,detail_text,form,form_text in options:
        body.extend([f'<p>{heading}</p>',f'<p><em>{description}</em></p>',
                     '<p>Soul Weapon Upgrade:</p>',f'<p>{detail}: <i>{detail_text}</i></p>',
                     f'<p>New Soul Weapon Form: <i>{form}: {form_text}</i></p>'])
        expected.extend([heading,description,'Soul Weapon Upgrade:',f'{detail}: {detail_text}',
                         f'New Soul Weapon Form: {form}: {form_text}'])
    body.append('<p><i>I still had to choose.</i></p>')
    appendix = ''.join(body[1:])
    source = tmp_path/'evolution.epub'
    source.write_bytes(book({'screen':''.join(body),'appendix':appendix},['screen','appendix']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    saved = store.get(created['job'])
    recipe = inspect(saved,voice='cast:hal-9000')
    blocks = {row['id']:row for row in saved['document']['blocks']}
    proposed = [blocks[row['block']] for row in recipe['roles'][ROLE]['displayed_spans']
                if row['reason']=='Formatted description in a printed class menu.']
    assert [row['source'] for row in proposed]==expected
    assert {row['locator']['path'] for row in proposed}=={'screen.xhtml'}


@pytest.mark.parametrize('final_speaker',['Ivo','Noor'])
def test_named_interjection_uses_two_reported_neighboring_turns(final_speaker):
    document = Document('A note','text','named-reply-in-an-exchange',[
        Block('opening','“I brought the copy,” said Mira.',{}),
        Block('first','“We’ll read it after lunch,” said Ivo.',{}),
        Block('gap','They went back to the table without looking up.',{}),
        Block('reply','Mira nodded. “I hope this is worth it.”',{}),
        Block('next',f'“Let’s speak about the timing,” said {final_speaker}.',{}),
    ])
    prior,after = [plan(document,{'full_cast':True},rule_revision=revision)
                   for revision in ('faithful-402','faithful-403')]

    def reply(plan):
        return next(row for row in plan['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='reply')

    observed = reply(after)
    if final_speaker=='Ivo':
        assert not reply(prior).get('attribution_witness')
        assert observed['basis']=='verified_cast_report'
        assert [row['block'] for row in observed['attribution_witness']['parts']]==['first','gap','reply','next']
        assert any(unit['cast']['label']=='Mira' and 'hope this is worth it' in unit['text']
                   for unit in after['utterances'])
    else:
        assert observed==reply(prior)


def test_epub_display_fields_need_adjacent_printed_evidence(tmp_path):
    from audiobook.cast_displays import ROLE, inspect
    from test_upstream_epub import book

    body = (
        '<p><strong>Mara Vale</strong></p><p>Essence Level 15</p><p>Class: Signal Reader</p>'
        '<p>Level 36</p><p><strong>Key Skills:</strong></p><p>Fog Signal (Active) [Common]</p>'
        '<p>Salt Reader (B)</p><p><i>Prerequisites: Two Water Arts</i></p>'
        '<p>Teaches the Rare Skill: Salt Reader.</p>'
        '<p><strong>Key Skills:</strong></p><p>Basic familiarity with railway schedules.</p>'
        '<p><i>Prerequisites: Familiarity with tides</i></p><p>Ask the harbor master.</p>'
        '<p><strong>Captain Ashe</strong></p>')
    new_chapter = '<p>Essence Level 20</p><p>Class: Rifle Scout</p>'
    source = tmp_path/'display-fields.epub'
    source.write_bytes(book({'fields':body,'next':new_chapter},['fields','next']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    saved = store.get(created['job'])
    recipe = inspect(saved,voice='cast:hal-9000')
    blocks = {row['id']:row['source'] for row in saved['document']['blocks']}
    fields = [blocks[row['block']] for row in recipe['roles'][ROLE]['displayed_spans']
              if row['reason']=='Formatted field between corroborating game-interface rows.']
    assert fields==['Mara Vale','Key Skills:','Prerequisites: Two Water Arts']


@pytest.mark.parametrize('legacy',[False,True])
def test_new_display_uses_already_assigned_interface_rows_without_replacing_them(tmp_path,legacy):
    from audiobook.cast_displays import ROLE, inspect
    from test_upstream_epub import book

    body = ('<p>Mira sighed.</p>'
            '<p>Level 36</p><p><strong>Key Skills:</strong></p><p>Fog Signal (Active) [Common]</p>'
            '<p>“Careful,” said Mira.</p>'
            '<p>Level 10</p><p><strong>Key Skills:</strong></p><p>Steel Leap (Active) [Rare]</p>')
    source = tmp_path/'existing-displays.epub'
    source.write_bytes(book({'fields':body},['fields']))
    store = Store(tmp_path/'state')
    created = create(store,source,'cast:brock-samson',{'full_cast':True})
    job = store.get(created['job'])
    blocks = job['document']['blocks']

    def span(row):
        return {'block':row['id'],'start':0,'end':len(row['source']),
                'expected_source_sha256':digest(row['source'].encode()),'reason':'Exact printed panel row.'}

    anchors = [span(row) for row in blocks if row['source'] in ('Level 36','Fog Signal (Active) [Common]')]
    protected = next(span(row) for row in blocks if row['source']=='Level 10')
    voice = 'cast:hal-9000'
    roles = {ROLE:{'label':'Game interface','voice':voice}}
    protected_narration = {**protected,'speaker':'narrator'}
    if legacy:
        spans = [{**row,'speaker':ROLE} for row in anchors]+[protected_narration]
    else:
        roles[ROLE]['displayed_spans'] = anchors
        spans = [protected_narration]
    initial = {'schema_version':1,'source_sha256':job['document']['source_sha256'],'roles':roles,'spans':spans}
    repair(store,job['id'],cast_policy=initial,expect_revision=job['revision'])
    saved = store.get(job['id'])
    suggestion = inspect(saved,voice=voice)
    intended, protected_header = [row['id'] for row in blocks if row['source']=='Key Skills:']
    if legacy:
        assert suggestion['roles']==roles
        assert suggestion['spans'][:len(spans)]==spans
        added, = suggestion['spans'][len(spans):]
        assert added['speaker']==ROLE and added['reviewed'] is True
        with pytest.raises(Error,match='Reuse the assigned Game Interface voice'):
            inspect(saved,voice='cast:brock-samson')
    else:
        assert suggestion['spans']==spans
        display_spans = suggestion['roles'][ROLE]['displayed_spans']
        assert display_spans[:len(anchors)]==anchors
        added, = display_spans[len(anchors):]
    assert added['block']==intended
    assert store.get(job['id'])==saved
    repair(store,job['id'],cast_policy=suggestion,expect_revision=saved['revision'])
    applied = store.get(job['id'])['plan']
    assert applied['full_cast']['quotation_fragments']==saved['plan']['full_cast']['quotation_fragments']
    assert {unit['cast']['speaker'] for unit in applied['utterances'] if intended in unit['sources']}=={ROLE}
    assert {unit['cast']['speaker'] for unit in applied['utterances'] if protected_header in unit['sources']}=={'narrator'}
    with pytest.raises(Error,match='no eligible displays'):
        inspect(store.get(job['id']),voice=voice)


@pytest.mark.parametrize('competing_subject',[False,True])
def test_unquoted_self_report_remains_bound_to_a_witnessed_subject(competing_subject):
    thought = 'Stay near the bank!'
    prefix = 'Mira looked at Noor. She told herself, ' if competing_subject else 'Mira stopped. She told herself, '
    text = prefix+thought
    markup = {'inline_semantics':[{'kind':'font_style','style':'italic','source_start':len(prefix),
                                   'source_end':len(text),'source':thought}]}
    echo = 'Hold on, she shouted to herself, hold on!'
    echo_markup = {'inline_semantics':[
        {'kind':'font_style','style':'italic','source_start':start,'source_end':end,'source':echo[start:end]}
        for start,end in ((0,7),(33,41))]}
    document = Document('At the river','epub','explicit-self-report',[
        Block('arrival','“I saw the boat,” said Mira.',{}),
        Block('other','“Leave it there,” said Noor.',{}),
        Block('action','There was barely time for Mira to reach the shore.',{}),
        Block('reaction','She fell to her knees; she was still trying to steady herself.',{}),
        Block('notification','Warning: Cold water!',{}),
        Block('echo',echo,echo_markup),
        Block('thought',text,markup),
        Block('doubt','Could there be another crossing?',{}),
    ])
    prior,after = [plan(document,{'full_cast':True},rule_revision=revision)
                   for revision in ('faithful-403','faithful-404')]
    assert not any(row.get('quoted') is False for row in prior['full_cast']['quotation_fragments'])
    unquoted = {row['parts'][0]['block']:row for row in after['full_cast']['quotation_fragments']
                if row.get('quoted') is False}
    assert set(unquoted)==({'echo'} if competing_subject else {'echo','thought'})
    assert [(r['start'],r['end']) for r in unquoted['echo']['parts']]==[(0,7),(33,41)]
    assert [r['block'] for r in unquoted['echo']['attribution_witness']['parts']]==['action','reaction','echo']
    assert any(unit['cast']['label']=='Narrator' and 'she shouted to herself' in unit['text']
               for unit in after['utterances'])
    if not competing_subject:
        assert any(unit['cast']['label']=='Mira' and unit['text']==thought for unit in after['utterances'])


@pytest.mark.parametrize('thought,direct',[
    ('she had no place to go.',False),
    ('how long the path had been.',False),
    ('if the boat could make it.',False),
    ('How long can I keep going?',True),
    ('If only I could stay!',True),
])
def test_italic_indirect_self_report_keeps_the_narrator(thought,direct):
    prefix = 'Mira looked up. She reminded herself, '
    text = prefix+thought
    markup = {'inline_semantics':[{'kind':'font_style','style':'italic','source_start':len(prefix),
                                   'source_end':len(text),'source':thought}]}
    document = Document('At the river','epub','styled-self-report',[
        Block('arrival','“Look outside,” said Mira.',{}),Block('thought',text,markup)])
    result = plan(document,{'full_cast':True},rule_revision='faithful-404')
    thought_units = [unit for unit in result['utterances'] if 'thought' in unit['sources']]
    assert thought_units
    assert {unit['cast']['label'] for unit in thought_units}==({'Narrator','Mira'} if direct else {'Narrator'})


@pytest.mark.parametrize('reaction,alert,styled,direct',[
    ('She shook her head.',False,False,True),
    ('She shook her head.',True,False,False),
    ('She followed the other woman into her room.',True,True,False),
    ('She saw a guard lift her hands.',False,False,False),
])
def test_reflexive_echo_does_not_cross_ambiguous_source(reaction,alert,styled,direct):
    echo = 'Go back, she whispered to herself, go back!'
    markup = {'inline_semantics':[
        {'kind':'font_style','style':'italic','source_start':start,'source_end':end,'source':echo[start:end]}
        for start,end in ((0,7),(35,len(echo)))]} if styled else {}
    blocks = [Block('arrival','“Look outside,” said Mira.',{}),
              Block('action','Mira set the cup on the table.',{}),Block('reaction',reaction,{})]
    if alert:
        blocks.append(Block('warning','Warning: Wet paint!',{}))
    blocks.append(Block('echo',echo,markup))
    document = Document('At the river','epub','self-report-barriers',blocks)
    result = plan(document,{'full_cast':True},rule_revision='faithful-404')
    for unit in result['utterances']:
        if 'warning' in unit['sources']:
            assert unit['cast']['label']=='Narrator'
    assert any(row.get('quoted') is False for row in result['full_cast']['quotation_fragments'])==direct


@pytest.mark.parametrize('prefix,thought,witnessed',[
    ('Mira’s breath caught. ','No!',True),
    ('The building creaked. Mira pursed her lips. ','Okay. Let’s go.',True),
    ('Mira wondered about the envelope. She realized the seals were different. How did they do it? ',
     'I need to see the other one.',True),
    ('Mira handed the letter over as Noor gasped. ','Stop!',False),
    ('Mira wondered about the envelope. Noor realized the seals were different. ',
     'I need to see the other one.',False),
    ('Mira wondered about a woman she had seen. She realized the seals were different. ',
     'I need to see the other one.',False),
    ('Mira frowned. ','Unlock Notice!',False),
    ('Mira frowned. ','No one remained in the station.',False),
    ('I was watching from the other dock. Mira sighed. ','I should have left earlier.',False),
    ('Mira looked at the program. ','I am the ocean.',False),
])
def test_styled_direct_thought_uses_its_named_perspective(prefix,thought,witnessed):
    markup = {'inline_semantics':[{'kind':'font_style','style':'italic','source_start':len(prefix),
                                   'source_end':len(prefix)+len(thought),'source':thought}]}
    document = Document('The letter','epub','locally-marked-thought',[
        Block('alice','“I brought the copy,” said Mira.',{}),
        Block('visitor','“It was delivered this morning,” said Noor.',{}),
        Block('reaction',prefix+thought,markup),
    ])
    before,after = [plan(document,{'full_cast':True},rule_revision=rule)
                    for rule in ('faithful-404','faithful-405')]
    previous = before['full_cast']['quotation_fragments']
    subsequent = after['full_cast']['quotation_fragments']
    assert previous==[row for row in subsequent if row.get('quoted') is not False]
    unquoted = [row for row in subsequent if row.get('quoted') is False]
    if witnessed:
        fragment, = unquoted
        assert fragment['parts']==[{'block':'reaction','start':len(prefix),'end':len(prefix)+len(thought)}]
        assert any(unit['cast']['label']=='Mira' and unit['text']==thought for unit in after['utterances'])
    else:
        assert not unquoted


def test_first_person_thought_does_not_take_a_neighboring_italic_question():
    prefix = 'Ada wondered about the map. She realized the markings had changed. '
    question = 'How did they get here? '
    thought = 'I need to see the original.'
    full = prefix+question+thought
    markup = {'inline_semantics':[{'kind':'font_style','style':'italic','source_start':len(prefix),
                                   'source_end':len(full),'source':question+thought}]}
    document = Document('A map','epub','adjacent-styled-words',[
        Block('arrival','“Look at this,” said Ada.',{}),
        Block('map',full,markup),
    ])
    result = plan(document,{'full_cast':True},rule_revision='faithful-405')
    fragment, = (row for row in result['full_cast']['quotation_fragments'] if row.get('quoted') is False)
    assert fragment['parts']==[{'block':'map','start':len(prefix)+len(question),'end':len(full)}]
    assert any(unit['cast']['label']=='Narrator' and question.rstrip() in unit['text']
               for unit in result['utterances'])


@pytest.mark.parametrize('previous,prefix,styled',[
    ('','Mira read the note from Noor. Mira frowned. ','I waited for you by the river.'),
    ('Mira unfolded Noor’s letter.','Mira blinked. ','I waited for you by the river.'),
    ('','Mira read the sign. Mira frowned. ','I will return before dark.'),
    ('Mira opened the owner’s recording.','Mira sighed. ','I can open the other one.'),
])
def test_styled_reaction_does_not_take_words_from_a_letter_sign_or_recording(previous,prefix,styled):
    source = prefix+styled
    markup = {'inline_semantics':[{'kind':'font_style','style':'italic','source_start':len(prefix),
                                   'source_end':len(source),'source':styled}]}
    blocks = [Block('first','“I brought the copy,” said Mira.',{}),
              Block('second','“It arrived this morning,” said Noor.',{})]
    if previous:
        blocks.append(Block('medium',previous,{}))
    blocks.append(Block('reaction',source,markup))
    document = Document('The message','epub','printed-or-recorded-styled-words',blocks)
    prior,updated = [plan(document,{'full_cast':True},rule_revision=rule)
                     for rule in ('faithful-404','faithful-405')]
    assert prior['full_cast']['quotation_fragments']==updated['full_cast']['quotation_fragments']
    assert any(unit['text']==source and unit['cast']['speaker']=='narrator' for unit in updated['utterances'])


@pytest.mark.parametrize('report,expected',[
    ('Ada thought, listening for the landing bell.',True),
    ('Ada thought as she stepped off the boat.',True),
    ('Ada thought about the landing before she left.',False),
    ('The guide thought, looking over the chart.',False),
])
def test_unquoted_question_with_named_thought_tag_keeps_the_reporting_prose(report,expected):
    thought = '… How did they get here?'
    document = Document('A landing','epub','named-thought-question',[
        Block('arrival','“Look at this,” said Ada.',{}),
        Block('map',thought+' '+report,{}),
    ])
    prior,result = [plan(document,{'full_cast':True},rule_revision=rule)
                    for rule in ('faithful-405','faithful-406')]
    assert not any(row.get('quoted') is False for row in prior['full_cast']['quotation_fragments'])
    fragments = [row for row in result['full_cast']['quotation_fragments'] if row.get('quoted') is False]
    if expected:
        fragment, = fragments
        assert fragment['parts']==[{'block':'map','start':0,'end':len(thought)}]
        assert any(unit['cast']['label']=='Ada' and unit['text']==thought for unit in result['utterances'])
        assert any(unit['cast']['label']=='Narrator' and report in unit['text'] for unit in result['utterances'])
    else:
        assert not fragments


@pytest.mark.parametrize('earlier,report',[
    ('','Ada thought, then went back to the chart.'),
    ('Ada unfolded Noor’s letter.','Ada thought.'),
    ('Ada started the recording.','Ada thought as she stepped off the boat.'),
])
def test_named_thought_question_respects_other_sources_and_narrative_actions(earlier,report):
    text = 'How did they get here? ' + report
    blocks = [Block('arrival','“Look at this,” said Ada.',{})]
    if earlier:
        blocks.append(Block('earlier',earlier,{}))
    blocks.append(Block('question',text,{}))
    document = Document('A landing','epub','reported-or-mediated-question',blocks)
    result = plan(document,{'full_cast':True},rule_revision='faithful-406')
    assert not any(row.get('quoted') is False for row in result['full_cast']['quotation_fragments'])
    assert any(unit['cast']['speaker']=='narrator' and unit['text']==text for unit in result['utterances'])


@pytest.mark.parametrize('second_speaker',['Ada','Mara','Mara Fen'])
def test_reversed_closing_mark_before_narrated_silence_and_tagged_replies(second_speaker):
    cutoff = '“Wait,” said Ada. “If we stayed here until—“'
    silence = 'Ada and Mara watched the shoreline in silence.'
    document = Document('A crossing','epub','reversed-end-and-two-reports',[
        Block('aside',cutoff,{}),
        Block('silence',silence,{}),
        Block('first','"…Well," said Mara.',{}),
        Block('second',f'“Maybe,” said {second_speaker}.',{}),
    ])
    prior,result = [plan(document,{'full_cast':True},rule_revision=rule)
                    for rule in ('faithful-406','faithful-407')]
    before = prior['full_cast']['quotation_fragments']
    after = result['full_cast']['quotation_fragments']
    if second_speaker!='Ada':
        assert after==before
        return
    labels = {row['id']:row['label'] for row in result['full_cast']['roles']}
    turns = [(row['parts'][0]['block'],labels.get(row['speaker'])) for row in after]
    assert turns==[('aside','Ada'),('aside','Ada'),('first','Mara'),('second','Ada')]
    narrator = [unit['text'] for unit in result['utterances'] if unit['cast']['label']=='Narrator']
    assert any(silence in text for text in narrator)
    assert any('said Mara' in text for text in narrator)
    assert any('said Ada' in text for text in narrator)


@pytest.mark.parametrize('action,release,announcement,heading,styled,expected',[
    ('Ada pounced. ',None,'Class Skill Learned!','Whirling Arc I',True,True),
    ('Turning toward the shore, Ada traced a line. It rushed out.',None,
     'Skill learned!','Whirling Arc II [Rare]',True,True),
    ('Ada drew a quiet breath. Her arm pulsed.','She let it loose.',
     'Skill evolved!','Whirling Arc (Active) [Rare]',True,True),
    ('Ada gave Mara a nod. ',None,'Skill learned!','Whirling Arc I',True,False),
    ('Ada pounced. ',None,'Awards:','Whirling Arc I',True,False),
    ('Ada pounced. ',None,'Skill learned!','Whirling Arc (Passive) [Rare]',True,False),
    ('Ada pounced. ',None,'Skill learned!','Whirling Arc I',False,False),
    ('Ada drew a quiet breath. Her arm pulsed.','Mara let it loose.',
     'Skill evolved!','Whirling Arc I',True,False),
    ('Ada drew a quiet breath. His arm pulsed.','She let it loose.',
     'Skill evolved!','Whirling Arc I',True,False),
    ('Ada traced a line. Mara stepped forward.',None,'Skill learned!','Whirling Arc I',True,False),
    ('Ada read the sign. Ada pounced. ',None,'Skill learned!','Whirling Arc I',True,False),
    ('Ada opened the recording. Ada pounced.',None,'Skill learned!','Whirling Arc I',True,False),
])
def test_marked_ability_invocation_uses_a_local_actor(action,release,announcement,heading,styled,expected):
    invocation = 'Whirling Arc!'
    prefix = action if action.endswith(' ') else ''
    semantics = [{'kind':'font_style','style':'italic','source_start':len(prefix),
                  'source_end':len(prefix)+len(invocation),'source':invocation}] if styled else []
    blocks = [Block('ada','“Look,” said Ada.',{}),Block('mara','“I see it,” said Mara.',{}),
              Block('announcement',announcement,{}),Block('heading',heading,{})]
    if not prefix:
        blocks.append(Block('action',action,{}))
    if release:
        blocks.append(Block('release',release,{}))
    blocks.append(Block('invocation',prefix+invocation,{'inline_semantics':semantics}))
    document = Document('An arc','epub','printed-activation',blocks)
    old,new = [plan(document,{'full_cast':True},rule_revision=rule)
               for rule in ('faithful-407','faithful-408')]
    before = old['full_cast']['quotation_fragments']
    after = new['full_cast']['quotation_fragments']
    assert before==[row for row in after if row.get('quoted') is not False]
    direct = [row for row in after if row.get('quoted') is False]
    if expected:
        fragment, = direct
        assert fragment['parts']==[{'block':'invocation','start':len(prefix),'end':len(prefix)+len(invocation)}]
        assert any(unit['cast']['label']=='Ada' and unit['text']==invocation for unit in new['utterances'])
        assert any(unit['cast']['label']=='Narrator' and action.strip() in unit['text'] for unit in new['utterances'])
        assert {'announcement','heading','invocation'}<={p['block'] for p in fragment['attribution_witness']['parts']}
    else:
        assert not direct


@pytest.mark.parametrize('previous,prefix,thought,expected',[
    ('A thought crossed Ada’s mind.','','…Could she swim it?',True),
    ('','Ada wondered how deep the channel was. ','Was there a safe crossing?',True),
    ('A thought crossed the guide’s mind.','','Could they swim it?',False),
    ('Ada wondered how deep the channel was.','','Could she swim it?',False),
    ('','Ada wondered how deep the channel was. ','She kept walking.',False),
    ('','Ada looked at the channel. ','Was there a safe crossing?',False),
    ('Ada opened the note.','Ada wondered how deep the channel was. ','Was there a safe crossing?',False),
])
def test_named_thought_introduction_leaves_its_report_with_narrator(previous,prefix,thought,expected):
    blocks = [Block('name','“I saw it,” said Ada.',{})]
    if previous:
        blocks.append(Block('cue',previous,{}))
    blocks.append(Block('target',prefix+thought,{}))
    document = Document('A passage','epub','named-thought-introduction',blocks)
    old,new = [plan(document,{'full_cast':True},rule_revision=rule)
               for rule in ('faithful-408','faithful-409')]
    before = old['full_cast']['quotation_fragments']
    after = new['full_cast']['quotation_fragments']
    assert before==[row for row in after if row.get('quoted') is not False]
    additions = [row for row in after if row.get('quoted') is False]
    if expected:
        fragment, = additions
        assert fragment['parts']==[{'block':'target','start':len(prefix),'end':len(prefix)+len(thought)}]
        assert any(unit['cast']['label']=='Ada' and unit['text']==thought for unit in new['utterances'])
        assert any(unit['cast']['label']=='Narrator' and (previous or prefix.strip()) in unit['text']
                   for unit in new['utterances'])
    else:
        assert not additions


@pytest.mark.parametrize('second,expected',[
    ('Then—oh, very clever.',True),
    ('Then she closed the locker.',False),
    ('Then—“oh, very clever.”',False),
])
def test_named_two_thoughts_cue_requires_both_printed_reactions(second,expected):
    cue = 'Ada had two thoughts then.'
    document = Document('At the locker','epub','named-thought-pair',[
        Block('name','“Is it mine?” asked Ada.',{}),
        Block('cue',cue,{}),
        Block('first','First, Ouch.',{}),
        Block('second',second,{}),
        Block('action','The locker finally opened.',{}),
    ])
    result = plan(document,{'full_cast':True},rule_revision='faithful-409')
    additions = [row for row in result['full_cast']['quotation_fragments'] if row.get('quoted') is False]
    assert [row['parts'][0] for row in additions]==([
        {'block':'first','start':7,'end':12},{'block':'second','start':5,'end':len(second)}] if expected else [])
    routed = [unit['text'] for unit in result['utterances'] if unit['cast']['label']=='Ada']
    if expected:
        assert 'Ouch.' in routed and 'oh, very clever.' in routed
    else:
        assert 'Ouch.' not in routed
    assert any(unit['cast']['label']=='Narrator' and cue in unit['text'] for unit in result['utterances'])


@pytest.mark.parametrize('thought,assigned',[('No!',False),('I need a minute.',True)])
def test_an_italic_reaction_needs_evidence_beyond_a_physical_response(thought,assigned):
    prior = 'Ada’s breath caught. '
    style = {'kind':'font_style','style':'italic','source_start':len(prior),
             'source_end':len(prior)+len(thought),'source':thought}
    document = Document('A landing','epub','reaction-with-physical-response',[
        Block('name','“Help me tie it off,” said Ada.',{}),
        Block('reaction',prior+thought,{'inline_semantics':[style]}),
    ])
    old,new = [plan(document,{'full_cast':True},rule_revision=rule)
               for rule in ('faithful-409','faithful-410')]
    assert any(row.get('quoted') is False for row in old['full_cast']['quotation_fragments'])
    assert any(row.get('quoted') is False for row in new['full_cast']['quotation_fragments'])==assigned
    expected_role = 'Ada' if assigned else 'Narrator'
    assert any(unit['cast']['label']==expected_role and thought in unit['text'] for unit in new['utterances'])
    assert any(unit['cast']['label']=='Narrator' and prior.strip() in unit['text'] for unit in new['utterances'])


@pytest.mark.parametrize('name,beat,prose,split',[
    ('Mara','Then he choked.','Across the room, the tall window burst open.',True),
    ('Ada','Then he choked.','Across the room, the tall window burst open.',False),
    ('Mara','Then she choked.','Across the room, the tall window burst open.',False),
    ('Mara','Then he looked up.','Across the room, the tall window burst open.',False),
    ('Mara','Then he choked.','Replay transcript begins',False),
    ('Mara','Then he choked.','   ### Replay notes.',False),
])
def test_mixed_cutoff_can_end_before_an_independent_named_reply(name,beat,prose,split):
    interruption = 'He chuckled. “After you, Mara, but I’d have thought—"'
    report = f'"Look out!" gasped {name}. "Get back!"'
    document = Document('The window','epub','vocal-quote-restart',[
        Block('opener','“It’s late,” said Elian.',{}),
        Block('cutoff',interruption,{}),Block('beat',beat,{}),Block('prose',prose,{}),
        Block('interjection',report,{}),Block('tail','“I’m fine,” said Elian.',{}),
    ])
    old,new = [plan(document,{'full_cast':True},rule_revision=rule)
               for rule in ('faithful-410','faithful-411')]
    old_parts = old['full_cast']['quotation_fragments']
    new_parts = new['full_cast']['quotation_fragments']
    if not split:
        assert old_parts==new_parts
        return
    assert all(len(row['parts'])==1 for row in new_parts)
    assert [row['parts'][0]['block'] for row in new_parts]==['opener','cutoff','interjection','interjection','tail']
    assert any(unit['cast']['label']=='Mara' and 'Look out!' in unit['text'] for unit in new['utterances'])
    assert any(unit['cast']['label']=='Narrator' and prose in unit['text'] for unit in new['utterances'])
    assert any(unit['cast']['label']=='Narrator' and beat in unit['text'] for unit in new['utterances'])


@pytest.mark.parametrize('dialogue,tag,assigned',[
    ("“It isn't,”",'Mara confirmed.',True),
    ('“They stopped!”','choked Mara into her radio.',True),
    ('“Ha!”','laughed Mara, breathless and grinning.',True),
    ("“It isn't,”",'Mara confirmed the booking.',False),
    ('“They stopped.”','Mara choked on her drink.',False),
    ('“Ha!”','laughed Mara, glancing out the window.',False),
])
def test_adjacent_named_delivery_requires_a_complete_spoken_report(dialogue,tag,assigned):
    document = Document('The station','epub','attached-reporting-delivery',[
        Block('ask','“Is the engine still running?” asked Ellis.',{}),
        Block('start','“Wait a moment,” said Mara.',{}),
        Block('reply',dialogue+' '+tag,{}),
    ])
    old,new = [plan(document,{'full_cast':True},rule_revision=rule)
               for rule in ('faithful-411','faithful-412')]
    before = old['full_cast']['quotation_fragments']
    after = new['full_cast']['quotation_fragments']
    if assigned:
        assert after[-1]['basis']=='explicit_reporting_clause'
        assert any(unit['cast']['label']=='Mara' and dialogue[1:-1].rstrip(',') in unit['text']
                   for unit in new['utterances'])
        assert any(unit['cast']['label']=='Narrator' and tag in unit['text'] for unit in new['utterances'])
    else:
        assert before==after


@pytest.mark.parametrize('first,report,assigned',[
    ('“Ha!”','laughed Mara, breathless and grinning.',True),
    ('“Wait!”','choked Mara into her radio. She sounded breathless; all her confidence was gone.',True),
    ('“Wait!”','choked Mara into her radio. He sounded breathless; all his confidence was gone.',False),
    ('“Wait!”','choked Mara into her radio. Ellis opened the door.',False),
])
def test_named_delivery_can_continue_past_its_own_report(first,report,assigned):
    document = Document('The station','epub','printed-delivery-continuation',[
        Block('ellis','“Is that you?” asked Ellis.',{}),
        Block('mara','“I’m here,” said Mara.',{}),
        Block('reply',first+' '+report+' “Leave the door open!”',{}),
    ])
    result = plan(document,{'full_cast':True},rule_revision='faithful-412')
    assert any(unit['cast']['label']=='Mara' and first[1:-1] in unit['text'] for unit in result['utterances'])
    assert any(unit['cast']['label']=='Mara' and 'Leave the door open!' in unit['text']
               for unit in result['utterances'])==assigned
    assert any(unit['cast']['label']=='Narrator' and report.split('.')[0] in unit['text']
               for unit in result['utterances'])


@pytest.mark.parametrize('tail,assigned',[("The bridge is clear.”",True),("Where should we go?”",False)])
def test_named_confirmation_can_continue_with_a_statement(tail,assigned):
    document = Document('A crossing','epub','mixed-confirmed-continuation',[
        Block('ask','“Any danger?” asked Ellis.',{}),
        Block('confirmed','"No," Mara confirmed. "'+tail,{}),
    ])
    result = plan(document,{'full_cast':True},rule_revision='faithful-412')
    assert any(unit['cast']['label']=='Mara' and 'No,' in unit['text'] for unit in result['utterances'])
    assert any(unit['cast']['label']=='Mara' and tail[:-1] in unit['text']
               for unit in result['utterances'])==assigned


@pytest.mark.parametrize('line,actor',[
    ('“Wait a moment!”','Mara'),
    ('“Wait a moment!” said Ellis.','Ellis'),
])
def test_throat_clear_introduces_the_following_quote(line,actor):
    lead = 'Mara cleared her throat—'
    document = Document('An entrance','epub','named-vocal-preparation',[
        Block('name','“Hello,” said Ellis.',{}),
        Block('preparation',lead,{}),
        Block('speech',line,{}),
    ])
    result = plan(document,{'full_cast':True},rule_revision='faithful-413')
    assert any(unit['cast']['label']==actor and 'Wait a moment!' in unit['text'] for unit in result['utterances'])
    assert any(unit['cast']['label']=='Narrator' and lead in unit['text'] for unit in result['utterances'])


@pytest.mark.parametrize('first_speaker,assigned',[('Ellis',True),('Mara',False)])
def test_vocal_cutoff_follows_its_named_speaker(first_speaker,assigned):
    interrupted = 'He chuckled. “After you, Mara, but I’d have thought—"'
    document = Document('The door','epub','reported-vocal-cutoff',[
        Block('opener',f'“We’re late,” said {first_speaker}.',{}),
        Block('cutoff',interrupted,{}),
        Block('reaction','Then he choked.',{}),
        Block('reply','“Watch the door!” cried Mara.',{}),
    ])
    result = plan(document,{'full_cast':True},rule_revision='faithful-413')
    assert any(unit['cast']['label']=='Ellis' and 'After you, Mara' in unit['text']
               for unit in result['utterances'])==assigned
    assert any(unit['cast']['label']=='Narrator' and 'He chuckled.' in unit['text'] for unit in result['utterances'])


@pytest.mark.parametrize('action,bridge,thought,report,assigned',[
    ('The rail jerked, so hard Ellis was jolted sideways.', ['He tightened his grip.'],
     "Don't let go.", ' He told himself, biting his lip.',True),
    ('The rail jerked, so hard Ellis was jolted sideways.', ['He felt another man move behind him.'],
     "Don't let go.", ' He told himself, biting his lip.',False),
    ('Ellis stepped back and Nora looked up.', ['He tightened his grip.'],
     "Don't let go.", ' He told himself, biting his lip.',False),
    ('Ellis opened the recording.', ['He tightened his grip.'],
     "Don't let go.", ' He told himself, biting his lip.',False),
    ('And Ellis pulled the lever.', ['Skill up!','Silent Guard II -> III'],
     'A little late,', ' he thought. He lowered his arms.',True),
    ('And Ellis pulled the lever.', ['The bell would ring soon.','A new guard entered.'],
     'A little late,', ' he thought. He lowered his arms.',False),
])
def test_pronoun_thought_tags_require_a_locally_attested_actor(action,bridge,thought,report,assigned):
    blocks = [Block('ellis','“Hold still,” said Ellis.',{}),Block('nora','“I can’t,” said Nora.',{}),
              Block('action',action,{})]
    blocks.extend(Block(f'bridge-{i}',line,{}) for i,line in enumerate(bridge))
    blocks.append(Block('thought',thought+report,{}))
    document = Document('The lever','epub','pronoun-thought-tag',blocks)
    result = plan(document,{'full_cast':True},rule_revision='faithful-414')
    direct = [row for row in result['full_cast']['quotation_fragments'] if row.get('quoted') is False]
    assert len(direct)==int(assigned)
    if assigned:
        assert direct[0]['parts']==[{'block':'thought','start':0,'end':len(thought)}]
        assert any(unit['cast']['label']=='Ellis' and thought in unit['text'] for unit in result['utterances'])
    assert any(unit['cast']['label']=='Narrator' and report.strip() in unit['text'] for unit in result['utterances'])


@pytest.mark.parametrize('mode,expected',[
    ('ranked',True),('paper',False),('missing_stats',False),
    ('other_actor',False),('passive_skill',False),('plain_emphasis',False),
])
def test_named_ranked_skill_panel_can_ground_a_later_printed_invocation(mode,expected):
    blocks = [Block('mara','“I’ll go,” said Mara.',{}),Block('adina','“Okay,” said Adina.',{})]
    if mode=='paper':
        blocks.append(Block('ledger','Mara studied the ledger. It listed these exercises.',{}))
    stats = [] if mode=='missing_stats' else ['Stats:','Speed: 18','Vitality: 12','Strength: 19']
    skill = 'Whirling Arc II (Passive)' if mode=='passive_skill' else 'Whirling Arc II'
    rows = ['Mara Vale','Essence Level 15','Class: Scout',*stats,'Key Skills:',skill,'Silver Shell I','Keen Vision III']
    blocks.extend(Block(f'panel-{i}',row,{}) for i,row in enumerate(rows))
    blocks.append(Block('break','***',{},role='scene_break'))
    prefix = 'Adina struck first. ' if mode=='other_actor' else 'Mara struck first. '
    text = prefix+'Whirling Arc!'
    styles = {'inline_semantics':[{'kind':'font_style','style':'italic','source_start':len(prefix),
                                  'source_end':len(text),'source':'Whirling Arc!'}]}
    blocks.append(Block('action',text,{} if mode=='plain_emphasis' else styles))
    document = Document('A crossing','epub','ranked-skill-panel',blocks)
    before,after = [plan(document,{'full_cast':True},rule_revision=rule)
                    for rule in ('faithful-414','faithful-415')]
    assert before['full_cast']['quotation_fragments']==[
        row for row in after['full_cast']['quotation_fragments'] if row.get('quoted') is not False]
    parts = [row for row in after['full_cast']['quotation_fragments'] if row.get('quoted') is False]
    if expected:
        fragment, = parts
        assert fragment['parts']==[{'block':'action','start':len(prefix),'end':len(text)}]
        assert any(row['text']=='Whirling Arc!' and row['cast']['label']=='Mara' for row in after['utterances'])
        assert any(row['text']==prefix.strip() and row['cast']['speaker']=='narrator' for row in after['utterances'])
    else:
        assert not parts


@pytest.mark.parametrize('action,cue,thought,assigned',[
    ('The room fell silent. Even Ellis felt it.','All he could think at that moment was—',
     'If only he had heard the warning!',True),
    ('Ellis stopped. He kept looking at the tower.','The oddest thought came to him.',
     'He really wanted to climb it.',True),
    ('Ellis stopped. Then Nora raised her hand.','The oddest thought came to him.',
     'He really wanted to climb it.',False),
    ('Even Ellis felt it.','All he could think at that moment was—','She really wanted to climb it.',False),
    ('Even Ellis felt it.','The oddest thought came to him.','He hurried across the room.',False),
])
def test_a_named_perspective_supports_an_explicit_unquoted_thought(action,cue,thought,assigned):
    blocks = [Block('name','“They have arrived,” said Ellis.',{}),
              Block('other','“Wait,” said Nora.',{}),
              Block('action',action,{}),Block('cue',cue,{}),Block('thought',thought,{})]
    result = plan(Document('The tower','epub','introduced-pronoun-thought',blocks),
                  {'full_cast':True},rule_revision='faithful-418')
    direct = [row for row in result['full_cast']['quotation_fragments'] if row.get('quoted') is False]
    assert [row['parts'] for row in direct]==([[{'block':'thought','start':0,'end':len(thought)}]] if assigned else [])
    assert any(cue in unit['text'] and unit['cast']['label']=='Narrator' for unit in result['utterances'])


@pytest.mark.parametrize('speech,marked,assigned',[
    ('“I should have said it sooner.”',True,True),
    ('“I should have said it sooner,” said Nora.',True,False),
    ('“I should have said it sooner.” Another man stepped in. “I agree.”',True,False),
    ('“I should have said it sooner.”',False,False),
])
def test_an_italic_reaction_with_a_thought_tag_follows_the_attested_speaker(speech,marked,assigned):
    lead = 'Ellis frowned. He just said what he meant. '
    reaction = 'It sounded awkward once it came out of his mouth. But he thought, eh. He had meant it.'
    start = reaction.index('eh.')
    styles = [{'source_start':start,'source_end':start+2,'kind':'font_style','style':'italic',
               'source':reaction[start:start+2]}] if marked else []
    blocks = [Block('name','“They have arrived,” said Ellis.',{}),
              Block('other','“Wait,” said Nora.',{}),
              Block('lead',lead+speech,{}),Block('reaction',reaction,{'inline_semantics':styles})]
    result = plan(Document('The tower','epub','marked-reflected-thought',blocks),
                  {'full_cast':True},rule_revision='faithful-418')
    direct = [row for row in result['full_cast']['quotation_fragments'] if row.get('quoted') is False]
    assert [row['parts'] for row in direct]==([[{'block':'reaction','start':start,'end':start+3}]] if assigned else [])
    assert any('But he thought,' in unit['text'] and unit['cast']['label']=='Narrator' for unit in result['utterances'])


@pytest.mark.parametrize('report,continued,owner',[
    ('said Ellis. His eyes started misting a little.','“There is more I need to tell you.”','Ellis'),
    ('mused Ellis; his eyes fluttered.','“There is more I need to tell you.”','Ellis'),
    ('said Ellis, panting heavily.','“There is more I need to tell you.”','Ellis'),
    ('said Ellis carefully, watching her.','“There is more I need to tell you.”','Ellis'),
    ("said Ellis. Nora's eyes fluttered.",'“There is more I need to tell you.”',None),
    ('said Ellis. His eyes fluttered.','“There is more I need to tell you,” said Nora.','Nora'),
    ('said Ellis. His eyes fluttered.','“Yes.”',None),
])
def test_named_report_retains_speech_through_its_breath_or_reaction(report,continued,owner):
    document = Document('A hesitation','epub','named-report-and-adjacent-beat',[
        Block('line',f'“What about yesterday?” {report} {continued}',{}),
    ])
    result = plan(document,{'full_cast':True},rule_revision='faithful-419')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    first,second = cast['quotation_fragments']
    assert labels[first['speaker']]=='Ellis'
    assert labels.get(second['speaker'])==owner
    if owner=='Ellis':
        assert second['attribution_witness']['parts'][0]['block']=='line'
    assert any(report in unit['text'] and unit['cast']['label']=='Narrator' for unit in result['utterances'])


@pytest.mark.parametrize('profile,greeting,body,matched',[
    ('Rowan Vale','Jules Rivers,','He gestured to the guards behind him.',{'greeting','intro','known'}),
    ('Rowan Hale','Jules Rivers,','He gestured to the guards behind him.',set()),
    ('Rowan Vale','Rowan Vale,','He gestured to the guards behind him.',{'intro','known'}),
    ('Rowan Vale','Jules Rivers,','She gestured to the guards behind her.',{'greeting','intro'}),
])
def test_printed_identity_and_self_introduction_locally_name_the_entering_speaker(profile,greeting,body,matched):
    blocks = [
        Block('profile',profile,{}),
        Block('level','Essence Level 63',{}),
        Block('title','Signature Title: Road Captain',{}),
        Block('arrival','Rowan looked up at the gate.',{}),
        Block('listener','Jules glanced around.',{}),
        Block('greeting',f'But Rowan stayed calm. He smiled. “{greeting}” he said softly. “We have met before.”',{}),
        Block('quiet','A long pause.',{}),
        Block('intro','“My name is Rowan Vale.” He bowed deeply. “These are my guards.”',{}),
        Block('gesture',body,{}),
        Block('looks','Jules watched silently.',{}),
        Block('known','“I have known all of these guards for many years.”',{}),
        Block('silence','A leaf caught on the gate.',{}),
        Block('report','“We travelled here together,” said Rowan.',{}),
    ]
    document = Document('The road','epub','profiled-self-introduction',blocks)
    before,after = (plan(document,{'full_cast':True},rule_revision=revision)
                    for revision in ('faithful-419','faithful-420'))
    prior = {row['id']:row['speaker'] for row in before['full_cast']['quotation_fragments']}
    cast = after['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    changes = [row for row in cast['quotation_fragments'] if row['speaker']!=prior[row['id']]]
    assert {row['parts'][0]['block'] for row in changes}==matched
    assert all(labels[row['speaker']]=='Rowan' for row in changes)
    assert any(profile in unit['text'] and unit['cast']['label']=='Narrator' for unit in after['utterances'])


@pytest.mark.parametrize(('target','verified'),[
    ('Mara nodded. “Yes.”',True),
    ('Mara shook her head. “Not yet.”',True),
    ('Mara shrugged. “Then no deal.”',True),
    ('Mara nodded. “No.”',False),
    ('Mara nodded. “Yes,” said Leona.',False),
    ('Leona nodded. Mara looked up. “Yes.”',False),
    ('Mara looked at Leona. “Yes.”',False),
])
def test_named_reply_gesture_needs_the_matching_reply_and_unique_source_subject(target,verified):
    document = Document('At the desk','epub','named-gesture-reply',[
        Block('lead','“Can you take us in?” said Leona.',{}),
        Block('target',target,{}),
        Block('known','“The door is behind you,” said Mara.',{}),
    ])
    prior,current = (plan(document,{'full_cast':True},rule_revision=revision)
                     for revision in ('faithful-420','faithful-421'))
    def reply(result):
        return next(row for row in result['full_cast']['quotation_fragments']
                    if row['parts'][0]['block']=='target')
    old,new = reply(prior),reply(current)
    assert old['speaker']==new['speaker']
    if verified:
        roles = {row['id']:row['label'] for row in current['full_cast']['roles']}
        assert roles[new['speaker']]=='Mara'
        assert old['basis']=='contextual_speaker'
        assert new['basis']=='verified_cast_report'
        assert [item['block'] for item in new['attribution_witness']['parts']]==['target']
    else:
        assert old.get('basis')==new.get('basis')
        assert old.get('attribution_witness')==new.get('attribution_witness')


@pytest.mark.parametrize('bridge,resumption,recovered',[
    ('Mara was struggling to find her voice.','“It’s going to hold!”',True),
    ('Mara was struggling to find her voice.','“The rail will hold!”',False),
    ('Mara wrote the words down.','“It’s going to hold!”',False),
])
def test_repeated_opening_curly_closes_a_witnessed_voice_cutoff(bridge,resumption,recovered):
    source = f'“It’s—“ {bridge} {resumption}'
    document = Document('The rail','epub','witnessed-curly-cutoff',[
        Block('broken',source,{}),
        Block('narration','The rail opened slowly in front of them.',{}),
        Block('later','“Stand back!” said Lionel.',{}),
    ])
    old,new = [plan(document,{'full_cast':True},rule_revision=rev)
               for rev in ('faithful-421','faithful-422')]
    quotes = new['full_cast']['quotation_fragments']
    if recovered:
        actors = {role['id']:role['label'] for role in new['full_cast']['roles']}
        assert [actors[q['speaker']] for q in quotes]==['Mara','Mara','Lionel']
        assert quotes[0]['parts']==[{'block':'broken','start':0,'end':len('“It’s—“')}]
        start = source.index(resumption)
        assert quotes[1]['parts']==[{'block':'broken','start':start,'end':len(source)}]
        assert any(bridge in unit['text'] and unit['cast']['label']=='Narrator' for unit in new['utterances'])
    else:
        assert quotes==old['full_cast']['quotation_fragments']


@pytest.mark.parametrize('question,expected',[('“How is it still standing?!”','Ellis'),('“It is still standing.”',None)])
def test_named_question_with_an_interposed_explanation_owns_only_the_question_words(question,expected):
    lead = 'Ellis asked the question on everyone’s mind—the question the crowd shouted from the stands—'
    doc = Document('The contest','epub','dash-introduced-named-question',[
        Block('called',lead+question,{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-422')
    cast = result['full_cast']
    actors = {role['id']:role['label'] for role in cast['roles']}
    quote, = cast['quotation_fragments']
    assert actors.get(quote['speaker'])==expected
    assert quote['parts']==[{'block':'called','start':len(lead),'end':len(lead+question)}]
    assert any(lead in unit['text'] and unit['cast']['label']=='Narrator' for unit in result['utterances'])


@pytest.mark.parametrize('answer,assigned',[
    ('YOU STILL THINK YOU CAN STOP ME?',True),
    ('The creature remained perfectly still.',False),
])
def test_reversed_cutoff_before_a_separate_vocal_response(answer,assigned):
    cut = '"Keep your hands on the rail—“'
    doc = Document('The crossing','epub','cutoff-before-another-voice',[
        Block('warning','“Lionel!” called Dana. Her voice was steady the whole time. '+cut,{}),
        Block('reaction','The creature laughed. It shook the windows.',{}),
        Block('answer',answer,{}),
        Block('later','“Stand well back!” said Lionel.',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-423')
    cast = result['full_cast']
    roles = {role['id']:role['label'] for role in cast['roles']}
    recovered = [q for q in cast['quotation_fragments']
                 if q['parts']==[{'block':'warning','start':len(doc.blocks[0].source)-len(cut),
                                  'end':len(doc.blocks[0].source)}]]
    assert [roles.get(q['speaker']) for q in recovered]==(['Dana'] if assigned else [])
    assert any('The creature laughed.' in unit['text'] and unit['cast']['label']=='Narrator'
               for unit in result['utterances'])


@pytest.mark.parametrize('breath,pause,owners',[
    ('He took a breath.','Another long silence.',['Reporter Kael Drew']),
    ('He took a breath.','Lionel took over the microphone.',[]),
    ('She took a breath.','Another long silence.',[None]),
])
def test_reporter_resumes_after_an_audible_cutoff_and_pause(breath,pause,owners):
    restart = '"The station has emergency room for everyone who needs it!”'
    doc = Document('The broadcast','epub','reporter-cutoff-and-restart',[
        Block('opening','“Please listen,” said Reporter Kael Drew.',{}),
        Block('breath',breath,{}),
        Block('cutoff','“We need to take everyone along the river to safety until—" he choked up.',{}),
        Block('pause',pause,{}),
        Block('restart',restart,{}),
        Block('end','His breathing grew heavier. “Please share this information with everyone you can.”',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-423')
    cast = result['full_cast']
    roles = {role['id']:role['label'] for role in cast['roles']}
    recovered = [roles.get(q['speaker']) for q in cast['quotation_fragments']
                 if q['parts']==[{'block':'restart','start':0,'end':len(restart)}]]
    assert recovered==owners
    assert any(pause in unit['text'] and unit['cast']['label']=='Narrator' for unit in result['utterances'])


@pytest.mark.parametrize('listener,wait,expected',[
    ('She listened with her hands folded.','She took a breath.','Mara'),
    ('A woman listened with her hands folded.','She took a breath.',None),
    ('She listened with her hands folded.','Dorian took a breath.',None),
])
def test_named_listener_owns_repaired_pronoun_reports(listener,wait,expected):
    question = '“How did you get the key? Or…”'
    doc = Document('The station','epub','listening-to-repaired-mixed-quotes',[
        Block('known','“I’m here,” said Mara.',{}),
        Block('prior','“The train’s late,” said Dorian.',{}),
        Block('lead',f'Dorian told Mara about the delay. {listener}',{}),
        Block('waiting',f'She was silent for a little, just thinking. {wait} Then—',{}),
        Block('mixed','“It sounds complicated," she said slowly. “I think the guards will help us.”',{}),
        Block('question','Something seemed to baffle her. '+question,{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-423')
    cast = result['full_cast']
    roles = {role['id']:role['label'] for role in cast['roles']}
    targets = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] in ('mixed','question')]
    assert [roles.get(q['speaker']) for q in targets]==[expected]*3
    assert any('she said slowly.' in unit['text'] and unit['cast']['label']=='Narrator' for unit in result['utterances'])


@pytest.mark.parametrize('greeting,cue,expected_blocks',[
    ('I KNOW WHY YOU HAVE COME.','The monster laughed. It shook the windows.',
     ['greeting','reply','expression']),
    ('SO THIS IS EARTH.','The stranger laughed. It shook the windows.',['greeting']),
    ('DANGER LEVEL EXTREME.','The monster laughed. It shook the windows.',[]),
    ('YOU HAVE ENTERED THE DUNGEON!','The monster laughed. It shook the windows.',[]),
])
def test_unquoted_caps_require_a_named_creature_and_a_spoken_reentry(greeting,cue,expected_blocks):
    expression = 'It smiled hideously.'
    second = 'THIS WAS NEVER YOUR PLACE TO STAND.'
    blocks = [
        Block('profile','“It says, Gorgon the Basilisk—classification—Monster Knight!”',{}),
        Block('opening','Then the basilisk opened its mouth.',{}),
        Block('greeting',greeting,{}),
        Block('notice','DANGER LEVEL EXTREME.',{}),
        Block('nearby','The basilisk took a step.',{}),
        Block('other','“Stand back!” said Mara.',{}),
        Block('cue',cue,{}),
        Block('reply','WHY DO YOU STILL STAND HERE?',{}),
        Block('expression',expression+' '+second,{}),
    ]
    doc = Document('The courtyard','epub','named-unquoted-creature-speech',blocks)
    result = plan(doc,{'full_cast':True},rule_revision='faithful-424')
    cast = result['full_cast']
    roles = {role['id']:role['label'] for role in cast['roles']}
    recovered = [row for row in cast['quotation_fragments'] if row.get('quoted') is False]
    assert [row['parts'][0]['block'] for row in recovered]==expected_blocks
    if not expected_blocks:
        assert any(greeting in unit['text'] and unit['cast']['label']=='Narrator'
                   for unit in result['utterances'])
    assert all(roles[row['speaker']]=='Gorgon' for row in recovered)
    assert any('DANGER LEVEL EXTREME.' in unit['text'] and unit['cast']['label']=='Narrator'
               for unit in result['utterances'])
    if 'expression' in expected_blocks:
        assert recovered[-1]['parts']==[{'block':'expression','start':len(expression)+1,
                                        'end':len(expression)+1+len(second)}]
        assert any(expression in unit['text'] and unit['cast']['label']=='Narrator'
                   for unit in result['utterances'])


def test_mixed_inscription_delimiters_leave_later_speech_independent():
    from audiobook.cast_quotation_use import printed_quotation
    from audiobook.dialogue_analysis import quotations

    label = "‘NO TRAVELLERS MAY ENTER!'"
    spoken = '“Come over here!”'
    text = f'The wind peeled the paint off the sign—{label} Underneath it was bare wood.\n\n{spoken} said Dana.'
    old = quotations(text)
    new = quotations(text,printed_quote_boundaries=True)
    assert old.quotations and all(row.depth for row in old.quotations)
    assert [(text[row.start:row.end],row.depth) for row in new.quotations]==[(label,0),(spoken,0)]
    assert not new.unresolved
    audible = f'Dana read aloud the letters on the sign—{label} She turned.'
    start = audible.index(label)
    assert printed_quotation(audible,start,start+len(label),mixed_inscriptions=True) is None
    result = plan(Document('The gate','epub','painted-inscription',[
        Block('inscription',text.split('\n\n')[0],{}),
        Block('speech',text.split('\n\n')[1],{}),
    ]),{'full_cast':True},rule_revision='faithful-426')
    label_quote,spoken_quote = result['full_cast']['quotation_fragments']
    assert label_quote['narrative_use']['kind']=='quoted_label'
    assert any(unit['cast']['label']=='Dana' and 'Come over here!' in unit['text']
               for unit in result['utterances'])


@pytest.mark.parametrize('bid,recovered',[('340',True),('350',False)])
def test_unopened_auction_call_requires_a_reported_bid_and_matching_numbers(bid,recovered):
    from audiobook.dialogue_analysis import quotations

    call = '“320, from the front row!”'
    next_call = f'Would anyone like to match it? I’m hearing 340—{bid}, from Booth 26!”'
    text = f'{call} called Dana. {next_call}'
    scan = quotations(text,printed_quote_boundaries=True)
    assert [text[row.start:row.end] for row in scan.quotations]==(
        [call,next_call] if recovered else [call])
    if recovered:
        assert scan.quotations[-1].missing_opening
        result = plan(Document('The auction','epub','continued-bid',[
            Block('bid',text,{}),
        ]),{'full_cast':True},rule_revision='faithful-426')
        assert [unit['cast']['label'] for unit in result['utterances']]==['Dana','Narrator','Dana']


@pytest.mark.parametrize('victor,owned',[('Dana',True),('Liana',False)])
def test_mixed_champion_speech_follows_the_named_weapon_user_and_crowd_reaction(victor,owned):
    result = plan(Document('The arena','epub','champion-speech',[
        Block('attack','A spear cut through the air as Dana stabbed out.',{}),
        Block('cry','There was a cry.',{}),
        Block('defeat','Challenger: Lyra Quinn, World Rank #95, has been defeated!',{}),
        Block('opening','"A fine fight!” laughed the spear-wielder. She looked triumphant.',{}),
        Block('crowd',f'The challenger lowered her hands and ducked out of the arena. '
              f'The crowd erupted into thunderous applause. {victor} soaked in it, bowing.',{}),
        Block('thanks','"Thank you!” she said. She had a strong voice. "Thank you, everyone!”',{}),
    ]),{'full_cast':True},rule_revision='faithful-426')
    cast = result['full_cast']
    roles = {role['id']:role['label'] for role in cast['roles']}
    assert [roles.get(q['speaker']) for q in cast['quotation_fragments']]==(['Dana']*3 if owned else [None]*3)


@pytest.mark.parametrize('echo,pronoun,possessive,owned',[
    ('castle','she','her',True),
    ('keep','she','her',False),
    ('castle','he','his',False),
])
def test_vocal_outcry_keeps_the_named_speaker_from_the_echo(echo,pronoun,possessive,owned):
    result = plan(Document('The road','epub','echoed-outcry',[
        Block('identity','He could never return without giving them all an answer, thought Dana.',{}),
        Block('outcry',f'She stood up. “Never!” she cried. It would be so much easier when {pronoun} took back {possessive} castle.',{}),
        Block('divider','***',{}),
        Block('echo',f'"…So much easier when I take back my {echo}!" Dana harrumphed.',{}),
    ]),{'full_cast':True},rule_revision='faithful-426')
    cast = result['full_cast']
    roles = {role['id']:role['label'] for role in cast['roles']}
    outcry = next(q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='outcry')
    assert roles.get(outcry['speaker'])==('Dana' if owned else None)


@pytest.mark.parametrize('lead,expected',[
    ('Then Dana opened her mouth.',True),
    ('Then Dana watched him open his mouth.',False),
])
def test_reported_delivery_follows_the_actor_who_opens_her_mouth(lead,expected):
    doc = Document('The gate','epub','named-speech-onset',[
        Block('intro','“I shall wait here,” said Dana.',{}),
        Block('lead',lead,{}),
        Block('speech','“Captain Adrian,” she said slowly. Each word was enunciated very carefully. '
              '“The people at the station sent me to speak with you.”',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-427')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    quotes = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='speech']
    assert [labels.get(q['speaker']) for q in quotes]==(['Dana','Dana'] if expected else [None,None])


@pytest.mark.parametrize('actor,tag,expected',[
    ('Dorian','he shrieked.','Dorian'),
    ('Dorian','Adrian shrieked.','Adrian'),
])
def test_the_advancing_actor_owns_only_his_own_explicit_outcry(actor,tag,expected):
    doc = Document('The gate','epub','named-advance-speech',[
        Block('first','“Stop,” said Dorian.',{}),
        Block('second','“Wait,” said Adrian.',{}),
        Block('outcry',f'{actor} came at him like a rabid animal. “TURN BACK!” {tag}',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-427')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    outcry = next(q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='outcry')
    assert labels.get(outcry['speaker'])==expected


@pytest.mark.parametrize('reflection,expected',[
    ('Adrian grunted. Adrian could say the same of him.',True),
    ('Adrian grunted. He thought about the station.',False),
    ('Dorian grunted. Dorian could say the same of him.',False),
])
def test_a_named_observer_needs_a_distinct_reaction_before_owning_the_reply(reflection,expected):
    doc = Document('The gate','epub','reciprocal-named-action',[
        Block('first','“Stop,” said Dorian.',{}),
        Block('second','“Wait,” said Adrian.',{}),
        Block('speech','Dorian studied him. “You take it well,” he said. “I thought you would leave.”',{}),
        Block('response',reflection,{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-427')
    quotes = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block']=='speech']
    proven = [q for q in quotes if any(p['block']=='response'
              for p in q.get('attribution_witness',{}).get('parts',()))]
    assert bool(proven)==expected
    if expected:
        roles = {role['id']:role['label'] for role in result['full_cast']['roles']}
        assert [roles[q['speaker']] for q in proven]==['Dorian','Dorian']


@pytest.mark.parametrize('responder,interruption,revision,expected', [
    ('Dorian', 'He looked up.', 'faithful-428', 'Dorian'),
    ('Marek', 'He looked up.', 'faithful-428', None),
    ('Dorian', 'He looked up. “I heard it too,” said Adrian.', 'faithful-428', None),
    ('Dorian', 'He looked up.', 'faithful-427', None),
])
def test_repeated_pain_sounds_belong_to_the_named_injured_actor(responder, interruption, revision, expected):
    doc = Document('The pass','epub','identified-injured-voice',[
        Block('duelist','“I am ready,” said Dorian.',{}),
        Block('witness','“Then start,” said Adrian.',{}),
        Block('third','“I will watch,” said Marek.',{}),
        Block('begin','Sure enough, he heard a cry—“AARGH!”',{}),
        Block('reaction',interruption,{}),
        Block('strike','Adrian struck the ground beside Dorian.',{}),
        Block('tries','He was close now.',{}),
        Block('cries','Again and again—cries of “AHHH!” “HRNG!” “GAH!” echoed down the pass.',{}),
        Block('result','Now that he was hurting the guy—and turning the ridge into a furnace—'
              'he’d expected Dorian to slow down a little.',{}),
        Block('confirmation',f'But {responder} was too furious to care. '
              'Adrian watched the guy run through the flames and stumble against the rock. '
              'He cried out with pain, let out a howl—but rushed on.',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision=revision)
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    cries = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] in ('begin','cries')]
    assert [labels.get(q['speaker']) for q in cries]==[expected]*4


@pytest.mark.parametrize('striker,expected', [('Adrian', 'Dorian'), ('Dorian', None)])
def test_the_chaser_does_not_own_the_injured_actors_croaked_appeal(striker, expected):
    doc = Document('The pass','epub','injured-forced-to-stop',[
        Block('duelist','“I am ready,” said Dorian.',{}),
        Block('opponent','“Then start,” said Adrian.',{}),
        Block('injury','Dorian goggled; his eyes bulged; his mouth hung open, choking, '
              'and then he went shrieking, flying toward the wall.',{}),
        Block('stops','He flopped to a halt outside the ring.',{}),
        Block('appeal','Adrian marched after him. Somehow, he managed to prop himself up to his elbows—'
              '“Elizabeth,” he croaked, blood running out of the cuts on his face. But he clung onto hope. '
              '“Help me stand!”',{}),
        Block('strike',f'{striker} kicked him in the head again. He shrieked.',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-428')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    quotes = [q for q in cast['quotation_fragments'] if q['parts'][0]['block']=='appeal']
    assert [labels.get(q['speaker']) for q in quotes]==[expected,expected]


@pytest.mark.parametrize('opening,effect,revision,expected', [
    ('The statue swung.', 'It sank into the side of the monster.', 'faithful-429', True),
    ('The statue swung.', 'The words had been printed on the wall.', 'faithful-429', False),
    ('Dana watched the recording. The statue swung.', 'It sank into the side of the monster.', 'faithful-429', False),
    ('The statue swung.', 'It sank into the side of the monster.', 'faithful-428', False),
])
def test_unstyled_named_punch_requires_an_immediate_physical_impact(opening, effect, revision, expected):
    doc = Document('The ring','epub','unquoted-physical-counter',[
        Block('speaker','“Ready,” said Dana.',{}),
        Block('notice','Skill learned!',{}),
        Block('skill','Mountain Punch [Epic]',{}),
        Block('action',f'{opening} And Dana ducked it. She launched her answer—and her fist landed clean.',{}),
        Block('invocation','Mountain Punch!',{}),
        Block('impact',effect,{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision=revision)
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    fragments = [q for q in cast['quotation_fragments'] if q.get('quoted') is False]
    assert [labels.get(q['speaker']) for q in fragments]==(['Dana'] if expected else [])
    assert any(effect in unit['text'] and unit['cast']['label']=='Narrator' for unit in result['utterances'])


def test_return_fire_uses_the_named_weapon_owner_and_exact_printed_emphasis():
    skill = 'Falling Star Slash!'
    prose = 'A brilliant red beam shot out at him. And he returned fire: '
    text = prose+skill
    emphasis = [{'source_start':len(prose),'source_end':len(text),'kind':'font_style','style':'italic','source':skill},
                {'source_start':0,'source_end':len(text),'kind':'font_style','style':'italic','source':text}]
    doc = Document('The ring','epub','marked-counterfire',[
        Block('speaker','“Ready,” said Dorian.',{}),
        Block('notice','Skill learned!',{}),
        Block('skill','Falling Star Slash I [Epic]',{}),
        Block('action',text,{'inline_semantics':emphasis}),
        Block('impact',"Two blazing crescents met an oncoming torrent. Dorian’s Axes rose to meet it.",{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-429')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    turn, = [q for q in cast['quotation_fragments'] if q.get('quoted') is False]
    assert labels[turn['speaker']]=='Dorian'
    assert turn['parts']==[{'block':'action','start':len(prose),'end':len(text)}]
    assert any(prose.strip() in unit['text'] and unit['cast']['label']=='Narrator' for unit in result['utterances'])


def test_rank_and_active_marker_leave_the_name_available_for_later_invocation():
    skill = 'Ice Snare!'
    emphasis = [{'source_start':0,'source_end':len(skill),'kind':'font_style','style':'italic','source':skill}]
    doc = Document('The garden','epub','ranked-active-invocation',[
        Block('speaker','“Ready,” said Dana.',{}),
        Block('notice','Skill learned!',{}),
        Block('skill','Ice Snare I (Active) [Rare]',{}),
        Block('action','As the creature blocked, Dana wrapped a chain around its arm. '
              'It tried in vain to shake itself free. Then she wrapped the other around its neck.',{}),
        Block('invocation',skill,{'inline_semantics':emphasis}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-429')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    turn, = [q for q in cast['quotation_fragments'] if q.get('quoted') is False]
    assert labels[turn['speaker']]=='Dana'
    assert turn['parts']==[{'block':'invocation','start':0,'end':len(skill)}]


@pytest.mark.parametrize('tag,aside_subject,revision,expected', [
    ('said Dorian.', 'she', 'faithful-430', True),
    ('said Marek.', 'she', 'faithful-430', False),
    ('said Dorian.', 'he', 'faithful-430', False),
    ('said Dorian.', 'she', 'faithful-429', False),
])
def test_restart_after_a_named_narrated_aside_preserves_the_two_speakers(
        tag, aside_subject, revision, expected):
    before = 'She pursed her lips. '
    opening = '"I was thinking we could take the whole crew and leave at sunset tomorrow.'
    aside = f'Dorian nodded again. He liked that. Dana kept explaining, waving at the trail as {aside_subject} spoke.'
    doc = Document('The trail','epub','restarted-planning-dialogue',[
        Block('opening',before+opening,{}),
        Block('aside',aside,{}),
        Block('first','“I’ve worked out most of the route. We can stop under the cliffs…”',{}),
        Block('second','“You’ll have to lead up the last steep section.” She frowned at that.',{}),
        Block('answer',f'“That’s all right. I’ve done it many times.” {tag} He settled back down again.',{}),
        Block('pause','Gingerly he lay his head back down on her lap.',{}),
        Block('sigh','“Oh Dorian,” she sighed.',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision=revision)
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    fragments = cast['quotation_fragments']
    if expected:
        assert [labels.get(q['speaker']) for q in fragments]==['Dana','Dana','Dana','Dorian','Dana']
        assert fragments[0]['parts']==[{'block':'opening','start':len(before),'end':len(before)+len(opening)}]
    else:
        assert not any(q['parts']==[{'block':'opening','start':len(before),'end':len(before)+len(opening)}]
                       for q in fragments)
    assert any(aside in u['text'] and u['cast']['label']=='Narrator' for u in result['utterances'])


@pytest.mark.parametrize('last_tag,expected',[
    ('His voice cracked as he yelled.',True),
    ('Adrian found the microphone.',False),
    ('His voice cracked as she yelled.',False),
])
def test_hoarse_named_report_owns_the_continuing_broadcast(last_tag,expected):
    doc = Document('The arena','epub','hoarse-commentator-continuation',[
        Block('start','“Adrian North,” screamed Dorian, voice hoarse. “He waited for that opening!”',{}),
        Block('explains','He shook his head. “He waited until the crossing opened and stood there without a word. '
              'We all saw Adrian take that last opening while the rest of us held our breath!”',{}),
        Block('closing',last_tag+' “That is the man who won the match!”',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-430')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert [labels.get(q['speaker']) for q in cast['quotation_fragments']]==(
        ['Dorian']*4 if expected else [None]*4)


def test_named_resume_survives_its_own_uncertain_gesture():
    doc = Document('The crossing','epub','named-resumption-with-uncertainty',[
        Block('discussion','“If the tracks are hidden, how can they expect us to follow?” Dana went on. '
              '“Maybe they want us to work out where the tracks start.” She shook her head. “I don’t know.”',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-430')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert [labels.get(q['speaker']) for q in cast['quotation_fragments']]==['Dana']*3
    assert any('She shook her head.' in unit['text'] and unit['cast']['label']=='Narrator'
               for unit in result['utterances'])


@pytest.mark.parametrize('tag,basis,expected',[
    ('he gasped, scrambling to catch up.','verified_cast_report','Dorian'),
    ('Marek gasped, scrambling to catch up.','explicit_reporting_clause','Marek'),
])
def test_trailing_caller_owns_a_confirmed_attempt_to_catch_up(tag,basis,expected):
    lead = 'She kept walking; she heard Dorian wheeze behind her.'
    doc = Document('The road','epub','witnessed-trailing-caller',[
        Block('first','“Go ahead,” said Dorian.',{}),
        Block('second','“I’ll wait,” said Marek.',{}),
        Block('call',f'{lead} “Wait, wait!” {tag} “I need to ask about the crossing.”',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-431')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    q = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='call']
    assert labels[q[0]['speaker']]==expected and q[0]['basis']==basis
    if expected=='Dorian':
        assert labels[q[1]['speaker']]=='Dorian'
    assert any(lead in u['text'] and u['cast']['label']=='Narrator' for u in result['utterances'])


def test_the_last_named_actor_can_own_a_pronoun_report_after_another_character_acts():
    lead = 'It seemed like a good idea to Marek, but Dana shook her head.'
    doc = Document('The crossing','epub','pronoun-report-with-a-new-subject',[
        Block('first','“We should go now,” said Dana.',{}),
        Block('decision',f'{lead} “We should hear them out first,” she said. “I don’t want to guess.”',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-431')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    q = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='decision']
    assert [labels.get(row['speaker']) for row in q]==['Dana','Dana']
    assert any(lead in u['text'] and u['cast']['label']=='Narrator' for u in result['utterances'])


def test_intercepting_speaker_owns_the_imperative_without_a_printed_you():
    doc = Document('The crossing','epub','intercepted-runner',[
        Block('known','“I will stay out here,” said Dana.',{}),
        Block('action','Adrian gasped. He was just reaching for the key when Dana grabbed him by the sleeve. '
              '“Whoa there!” she said. “Not so fast.”',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-431')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    q = [row for row in cast['quotation_fragments'] if row['parts'][0]['block']=='action']
    assert [labels.get(row['speaker']) for row in q]==['Dana','Dana']


@pytest.mark.parametrize('movement', [
    'She kept walking; he heard Dorian wheeze behind him.',
    'She kept walking; she heard Dorian wheeze behind him.',
])
def test_trailing_caller_rejects_a_change_of_perspective_inside_its_witness(movement):
    doc = Document('The road', 'epub', 'changed-hearing-perspective', [
        Block('known', '“Go ahead,” said Dorian.', {}),
        Block('call', f'{movement} “Wait, wait!” he gasped, scrambling to catch up. '
              '“I need to ask about the crossing.”', {}),
    ])
    cast = plan(doc, {'full_cast': True}, rule_revision='faithful-431')['full_cast']
    heard = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] == 'call']
    assert all(q.get('basis') != 'verified_cast_report' for q in heard)


@pytest.mark.parametrize('address,caregiver,returns,revision,assigned', [
    ('To Nolan—', 'she', 'him', 'faithful-432', True),
    ('To Adrian—', 'she', 'him', 'faithful-432', False),
    ('To Nolan—', 'he', 'him', 'faithful-432', False),
    ('To Nolan—', 'she', 'her', 'faithful-432', False),
    ('To Nolan—', 'she', 'him', 'faithful-431', False),
])
def test_introduced_companion_keeps_speakers_through_two_changes_of_addressee(
        address, caregiver, returns, revision, assigned):
    doc = Document('The garden','epub','introduced-companion-and-return',[
        Block('known','“Welcome,” said Adrian.',{}),
        Block('greeter','“Hello,” said Dana. She held out her hand. “I’m Dana.”',{}),
        Block('child','“I’m Nolan!” said Nolan.',{}),
        Block('request','She turned back to Adrian. “Can I take him for the day?”',{}),
        Block('assent','“Sure?”',{}),
        Block('invite',f'“Great!” Her smile turned playful. {address}“You’re coming with me. We can make a boat.”',{}),
        Block('observes',f'Adrian sensed {caregiver} wanted to take Nolan under her wing.',{}),
        Block('consent','Nolan still wasn’t sure what was going on, but he just went with it. “Okay!”',{}),
        Block('arm','She put an arm over the boy’s shoulder. “All right!”',{}),
        Block('promises',f'To Adrian—“I’ll bring {returns} back before supper.”',{}),
        Block('nod','Adrian nodded.',{}),
        Block('departure','“See you later!” She led Nolan away.',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision=revision)
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    targets = ('request','assent','invite','consent','arm','promises','departure')
    parts = [row for row in cast['quotation_fragments'] if row['parts'][0]['block'] in targets]
    if assigned:
        assert [labels.get(row['speaker']) for row in parts]==[
            'Dana','Adrian','Dana','Dana','Nolan','Dana','Dana','Dana']
    else:
        assert not any(row.get('attribution_witness') for row in parts)
    assert any('She led Nolan away.' in unit['text'] and unit['cast']['label']=='Narrator'
               for unit in result['utterances'])


@pytest.mark.parametrize('recipient,witnessed',[('Adrian',True),('Dorian',False)])
def test_quiz_feedback_follows_the_teacher_and_the_identified_pupil(recipient,witnessed):
    doc = Document('The crossing','epub','named-quiz-feedback',[
        Block('known','“Ready,” said Adrian.',{}),
        Block('teacher','“I’ve been teaching him how to read the trail,” said Dana. She grinned. “Watch this!”',{}),
        Block('question','She turned to Adrian, who was still eating his breakfast. '
              '“What do you do if the way ahead is blocked?”',{}),
        Block('answer','Adrian swallowed a bite of bread. “I stay where I am!” He said proudly.',{}),
        Block('grade','“Correct! Why?”',{}),
        Block('reason',"\"'Cause nobody else knows where I am.”",{}),
        Block('confirm','“Exactly.”',{}),
        Block('award',f'As a reward Dana gave him some extra breakfast, which {recipient} accepted quite happily.',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-433')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    target = [q for q in cast['quotation_fragments']
              if q['parts'][0]['block'] in ('answer','grade','reason','confirm')]
    if witnessed:
        assert [labels.get(q['speaker']) for q in target]==['Adrian','Dana','Adrian','Dana']
    else:
        assert not any(q.get('attribution_witness') for q in target)


@pytest.mark.parametrize('address,witnessed',[('Dana',True),('Ruth',False)])
def test_invitation_to_ask_a_question_matches_the_teacher_who_answers(address,witnessed):
    doc = Document('The crossing','epub','named-pupil-questions',[
        Block('known','“I’m ready,” said Adrian.',{}),
        Block('asks',f'Adrian sat there turning a coin over in his fingers. Then he blinked. '
              f'“Um. {address}? I have a question.”',{}),
        Block('invite','“Go ahead.”',{}),
        Block('question','“How can you tell if the bridge is stable?”',{}),
        Block('answer','“That’s a great question,” said Dana. “I usually check the pegs before trusting them.”',{}),
    ])
    result = plan(doc,{'full_cast':True},rule_revision='faithful-433')
    cast = result['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    target = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] in ('asks','invite','question')]
    if witnessed:
        assert [labels.get(q['speaker']) for q in target]==['Adrian','Dana','Adrian']
    else:
        assert not any(q.get('attribution_witness') for q in target)


@pytest.mark.parametrize('listener,answer,delimiters', [
    ('Lena', 'Lena', ('”', '"')),
    ('Lena', 'Lena', ('"', '”')),
    ('Nora', 'Lena', ('”', '"')),
    ('Lena', 'Nora', ('”', '"')),
])
def test_named_news_update_keeps_a_reaction_separate_from_the_report(listener, answer, delimiters):
    details_close, reaction_close = delimiters
    paragraphs = [
        '“I’ll tell you when I know,” said Mira.',
        '"What happened?" Lena asked.',
        f'"Have you heard about this—" Mira paused, checked the name again. "Tomas Bell? From the coast.{details_close} '
        'She noticed how Lena blinked at the name. Odd.',
        '“He found the missing chart under the bridge.”',
        f'{listener} gasped. Her hands tightened around the paper. “I thought he’d give it to me!{reaction_close}',
        '"Who is he?"',
        f'"Nobody!" said {answer} much too quickly.',
    ]
    document = Document('The chart','epub','named-update',[
        Block(str(index),text,{}) for index,text in enumerate(paragraphs)
    ])
    cast = {'roles': {'mira': {'label': 'Mira'}, 'lena': {'label': 'Lena'}, 'nora': {'label': 'Nora'}}}
    earlier, current = [plan(document,{'full_cast':cast},rule_revision=rule)
                        for rule in ('faithful-434','faithful-435')]
    labels = {role['id']:role['label'] for role in current['full_cast']['roles']}
    before = earlier['full_cast']['quotation_fragments']
    after = current['full_cast']['quotation_fragments']
    affected = [q for q in after if q['parts'][0]['block'] in ('2','3','4','5')]
    if listener != 'Lena' or answer != 'Lena':
        assert after == before
        return
    opening, *recovered = affected
    prior_opening = next(q for q in before if q['id'] == opening['id'])
    assert opening['speaker'] == prior_opening['speaker']
    assert [labels[q['speaker']] for q in recovered] == ['Mira','Mira','Lena','Mira']
    assert all(q.get('attribution_witness') and len(q['parts']) == 1 for q in recovered)
    assert [q['mixed_delimiters'] for q in affected] == [
        False, details_close == '”', False, reaction_close == '"', False,
    ]
    for word in ('paused', 'noticed', 'gasped', 'tightened'):
        units = [unit for unit in current['utterances'] if word in unit['text']]
        assert units and all(unit['cast']['speaker'] == 'narrator' for unit in units)


@pytest.mark.parametrize('recipient,actor,witnessed',[
    ('Tomas','Tomas',True),
    ('Milo','Tomas',False),
    ('Tomas','Milo',False),
])
def test_named_warning_and_acknowledgment_identify_the_next_reported_cry(recipient,actor,witnessed):
    paragraphs = [
        '“Keep your lantern high,” said Mara.',
        f'“{recipient},” warned Mara.',
        f'“Got it!” {actor} nodded.',
        '“Back away from the doorway!” he cried. “Now!”',
        'Mara ducked under the arch.',
    ]
    document = Document('The doorway','epub','acknowledged-warning',[
        Block(str(index),text,{}) for index,text in enumerate(paragraphs)
    ])
    cast = {'roles':{'tomas':{'label':'Tomas'},'mara':{'label':'Mara'},'milo':{'label':'Milo'}}}
    old,new = [plan(document,{'full_cast':cast},rule_revision=rule) for rule in ('faithful-435','faithful-436')]
    before,after = [result['full_cast']['quotation_fragments'] for result in (old,new)]
    if not witnessed:
        assert after==before
        return
    cry,tail = [quote for quote in after if quote['parts'][0]['block']=='3']
    assert cry['speaker']=='tomas' and cry['basis']=='verified_cast_report'
    assert {part['block'] for part in cry['attribution_witness']['parts']}=={'1','2','3'}
    assert tail['speaker']==next(quote for quote in before if tail['id']==quote['id'])['speaker']
    assert all(u['cast']['speaker']=='narrator' for u in new['utterances'] if 'nodded' in u['text'] or 'he cried' in u['text'])


@pytest.mark.parametrize('first,report,continuation',[
    ('“There are two of them?!"','choked Dana.','“They’re closing in from both directions!”'),
    ('“What a finish,”','breathed Dana.','“I didn’t see the runner take the lead.”'),
    ('“Look at the other side!”','roared Dana.','“The gate’s opening!”'),
    ('“I think he can make the jump,”','Dana agreed. Then—','“What is he doing?!”'),
    ('“They’re getting closer!”','yelped Dana. The force of its roar knocked her mount sideways; '
     'she had to struggle to stay upright.','“But look at the rider!”'),
])
def test_postposed_delivery_owns_the_attached_and_resumed_quote(first,report,continuation):
    doc = Document('The crossing','epub','postposed-vocal-report',[
        Block('start',f'{first} {report} {continuation}',{}),
        Block('reply','“I can see it now,” Adrian said.',{}),
    ])
    cast = plan(doc,{'full_cast':True},rule_revision='faithful-437')['full_cast']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert [labels.get(row['speaker']) for row in cast['quotation_fragments']]==['Dana','Dana','Adrian']


def test_postposed_report_does_not_cross_a_different_subjects_action():
    doc = Document('The crossing','epub','postposed-report-and-actor-change',[
        Block('exchange','“Watch out!” roared Dana. Adrian pulled on the rope. “I have it!”',{}),
    ])
    cast = plan(doc,{'full_cast':True},rule_revision='faithful-437')['full_cast']
    first,last = cast['quotation_fragments']
    labels = {role['id']:role['label'] for role in cast['roles']}
    assert labels.get(first['speaker'])=='Dana'
    assert not last.get('attribution_witness')


def test_new_title_alias_preserves_the_role_on_reviewed_source():
    first = '“We have time,”'
    doc = Document('Sea trial','epub','reviewed-captain',[
        Block('arrival','Captain Vale leaned across the rail.',{}),
        Block('early',f'{first} said Vale.',{}),
        Block('order','“Hold!” roared Captain Vale.',{}),
    ])
    old = plan(doc,{'full_cast':True},rule_revision='faithful-436')
    reviewed_id, = [role['id'] for role in old['full_cast']['roles'] if role['label']=='Vale']
    recipe = {'source_sha256':doc.source_sha256,'spans':[{
        'block':'early','start':0,'end':len(first),'speaker':reviewed_id,'reviewed':True,
        'expected_source_sha256':digest(first.encode()),'reason':'Source review confirmed the captain.',
    }]}
    current = plan(doc,{'full_cast':recipe},rule_revision='faithful-437')
    spoken = [fragment for fragment in current['full_cast']['quotation_fragments'] if fragment['speaker']]
    assert len(spoken)==2 and {fragment['speaker'] for fragment in spoken}=={reviewed_id}
    assert any(unit['cast']['speaker']==reviewed_id
               for unit in current['utterances'] if 'We have time' in unit['text'])


@pytest.mark.parametrize('guest_tag,other_host,expect_link',[
    ('Toby','',True),
    ('Riley','',False),
    ('Toby','“There is also a later session,” said Drew Hall.',False),
])
def test_introduced_guest_can_identify_a_host_by_first_name(guest_tag,other_host,expect_link):
    lines = [
        '“Today we have a special guest!” said Drew Lane.',
        'Behind him the small audience fell quiet.',
        '“Joining me is editor Toby Finn! Let’s start with you, Toby. What changed?”',
        f'“Thanks, Drew—I’m glad to be here.” {guest_tag} smiled.',
        '“We’ll continue in a moment,” said Drew.',
    ]
    if other_host:
        lines.append(other_host)
    doc = Document('Local programme','epub','introduced-host',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    old,new = [plan(doc,{'full_cast':True},rule_revision=rule) for rule in ('faithful-437','faithful-438')]
    before,after = (entry['full_cast'].get('identity_links',[]) for entry in (old,new))
    if not expect_link:
        assert before==after
        return
    alias, = [link for link in after if set(link.get('forms',()))=={'Drew','Drew Lane'}]
    assert not any(link.get('role')==alias['role'] for link in before)
    for part in alias['evidence']:
        source = lines[int(part['block'])][part['start']:part['end']]
        assert digest(source.encode())==part['sha256']
    owners = [row['speaker'] for row in new['full_cast']['quotation_fragments']
              if row['parts'][0]['block'] in ('0','4')]
    assert owners==[alias['role'],alias['role']]


@pytest.mark.parametrize('echo,pronoun,travel_partner,expected',[
    ('Ivo','she','Ivo',{'1','5'}),
    ('Rowan','she','Ivo',set()),
    ('Ivo','he','Ivo',set()),
    ('Ivo','she','Rowan',{'1'}),
])
def test_greeting_and_parallel_gestures_ground_the_first_visitors_replies(echo,pronoun,travel_partner,expected):
    lines = [
        f'The latch clicked. “Hello!” said Lina. There stood Ivo with her as well. She nodded. So did {echo}.',
        f'“You made it!” {pronoun} said, smiling. “Wonderful!”',
        '“Yeah.”',
        '“The climb looked steep,” said Ivo.',
        '“Thanks.”',
        f'“What did I tell you?” {pronoun} said. “The path is clear. {travel_partner} and I plan to set off soon.”',
        '“Right,” said Ivo.',
    ]
    doc = Document('The station','epub','paired-greeting',[
        Block(str(index), source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{'lina':{'label':'Lina'},'ivo':{'label':'Ivo'},'rowan':{'label':'Rowan'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-438','faithful-439')]
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    changed = [q for prior,q in zip(before,after,strict=True) if prior!=q]
    assert {q['parts'][0]['block'] for q in changed}==expected
    assert len(changed)==2*len(expected)
    for row in changed:
        assert row['speaker']=='lina'
        assert row['basis']=='verified_cast_report'
        for part in row['attribution_witness']['parts']:
            actual = lines[int(part['block'])][part['start']:part['end']]
            assert digest(actual.encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if 'The latch clicked' in unit['text'])


@pytest.mark.parametrize('cutoff_name,closing_name,early_actor,expected',[
    ('Lina','Finn','Finn',{'2','3','4','5','6','7','8','9'}),
    ('Lina','Finn','Mara',{'5','6','7','8','9'}),
    ('Mara','Finn','Finn',set()),
    ('Lina','Mara','Finn',set()),
])
def test_repeated_direct_addresses_anchor_an_interrupted_exchange(cutoff_name,closing_name,early_actor,expected):
    lines = [
        f'{early_actor} was growing uneasy.',
        '“I…” she took a breath. “I want to go with you. You shouldn’t have to go alone.”',
        '“Um—”',
        '“I told you there was a spare place on the boat. We can still catch the tide.”',
        '“Uh—”',
        '“You could use an extra pair of hands,” she went on. “I can mind the ropes while you steer.”',
        f'“{cutoff_name}—”',
        '“And besides,” she said. She raised a hand. “What if you run into fog—”',
        '“Lina—”',
        '“Finn, let me explain before you decide—”',
        f'“Lina,” said {closing_name}, impatiently. “Okay.”',
    ]
    doc = Document('The tide','epub','interrupted-addresses',[
        Block(str(index), source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{label.casefold():{'label':label} for label in ('Finn','Lina','Mara')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-439','faithful-440')]
    before,after = (item['full_cast']['quotation_fragments'] for item in (old,new))
    changed = [row for prior,row in zip(before,after,strict=True) if prior!=row]
    assert {row['parts'][0]['block'] for row in changed}==expected
    for row in changed:
        index = row['parts'][0]['block']
        assert row['speaker']==('finn' if index in ('2','4','6','8') else 'lina')
        proof = row['attribution_witness']
        assert proof['kind']=='exchange'
        for part in proof['parts']:
            text = lines[int(part['block'])][part['start']:part['end']]
            assert digest(text.encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances']
               if 'raised a hand' in unit['text'] or 'growing uneasy' in unit['text'])


@pytest.mark.parametrize('bridge,tail,continuation',[
    (' said Dana, nodding thoughtfully. ', '', True),
    (' said Dana with a grin. ', '', True),
    (' said Dana, eyes shining. ', '', True),
    (' said Dana. She paused. Her voice went shaky again. ', '', True),
    (' said Dana in a low, steady voice. ', ' And she gave Riley a thumbs up.', True),
    (' said Dana. Riley paused and took a breath. ', '', False),
    (' said Dana. ', ' said Riley.', False),
])
def test_complete_delivery_report_grounds_the_same_paragraph_continuation(bridge,tail,continuation):
    doc = Document('The harbor','epub','reported-delivery',[
        Block('talk',f'“The tide is turning,”{bridge}“We can cross now.”{tail}',{}),
    ])
    recipe = {'roles':{'dana':{'label':'Dana'},'riley':{'label':'Riley'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-440','faithful-441')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    assert before[0]['speaker']==after[0]['speaker']=='dana'
    if not continuation:
        assert before==after
        return
    last = after[-1]
    assert last['speaker']=='dana'
    assert last['attribution_witness']['kind']=='exchange'
    narrator = [unit['text'] for unit in new['utterances'] if unit['cast']['speaker']=='narrator']
    assert any('said Dana' in text for text in narrator)


def test_quoted_expression_inside_a_delivery_clause_stays_with_the_narrator():
    doc = Document('The harbor','epub','printed-expression',[
        Block('look','“The tide is turning,” said Dana, giving him a ‘what, me?’ look. “We can cross now.”',{}),
    ])
    old,new = [plan(doc,{'full_cast':True},rule_revision=rule) for rule in ('faithful-440','faithful-441')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert before==after
    assert any('what, me?' in unit['text'] and unit['cast']['speaker']=='narrator' for unit in new['utterances'])


@pytest.mark.parametrize('paragraph,followup,spoken,continues',[
    ('“Keep clear!” warned Dana. Then—“Watch out!”', 'She shouted that last bit after the bell rang.',
     '“Watch out!”', True),
    ('“Keep clear!” warned Dana. Then—“Watch out!”', 'Riley shouted that last bit after the bell rang.',
     '“Watch out!”', False),
    ('“Thanks, but that won’t be necessary,” said Dana hastily. It was just a short crossing, wasn’t it? “Let’s go.”',
     'They all nodded again.', '“Let’s go.”', True),
    ('“Thanks, but that won’t be necessary,” said Dana hastily. It was just a short crossing, wasn’t it? “Let’s go.”',
     'Riley pushed past her.', '“Let’s go.”', False),
])
def test_continuation_after_an_interruption_has_a_printed_followup(paragraph,followup,spoken,continues):
    doc = Document('The harbor','epub','delivery-followup',[
        Block('turn',paragraph,{}),
        Block('follow',followup,{}),
    ])
    recipe = {'roles':{'dana':{'label':'Dana'},'riley':{'label':'Riley'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-440','faithful-441')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if not continues:
        assert before==after
        return
    last = after[-1]
    assert last['speaker']=='dana'
    start,end = (last['parts'][0][field] for field in ('start','end'))
    assert paragraph[start:end]==spoken
    assert {p['block'] for p in last['attribution_witness']['parts']}=={'turn','follow'}
    assert any(followup in unit['text'] and unit['cast']['speaker']=='narrator' for unit in new['utterances'])


@pytest.mark.parametrize('initial,reply',[
    ('“Let’s move,”','“Dana, this isn’t safe!”'),
    ('“Should we cross?”','“No.”'),
])
def test_delivery_modifiers_leave_an_unmarked_response_unassigned(initial,reply):
    doc = Document('The harbor','epub','speaker-switch-control',[
        Block('call',f'{initial} said Dana, nodding. {reply}',{}),
    ])
    recipe = {'roles':{'dana':{'label':'Dana'},'riley':{'label':'Riley'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-440','faithful-441')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert before==after
    assert after[-1]['speaker'] is None


@pytest.mark.parametrize('echo,next_actor,grounded',[
    ('Lantern','Ari',True),
    ('Rope','Ari',False),
    ('Lantern','Jules',False),
])
def test_customer_item_list_and_sellers_echo_require_the_printed_pair(echo,next_actor,grounded):
    lines = [
        '“I need three things,” said Lina.',
        'Ari gasped. “You need what?”',
        '“One candle, one lantern, one bell.”',
        f'“{echo}?!”',
        '“It’s for Ivo.”',
        f'{next_actor} stared at her. “Hold on, let me check.”',
    ]
    doc = Document('The counter','epub','item-echo',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{name.casefold():{'label':name} for name in ('Ari','Ivo','Jules','Lina')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-441','faithful-442')]
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if not grounded:
        assert before==after
        return
    assert [row['speaker'] for row in after[1:5]]==['ari','lina','ari','lina']
    for row in after[1:5]:
        for part in row['attribution_witness']['parts']:
            source = lines[int(part['block'])][part['start']:part['end']]
            assert digest(source.encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if 'Ari gasped' in unit['text'])


@pytest.mark.parametrize('verb,suffix,grounded',[
    ('assured','him.',True),
    ('informed','him.',True),
    ('informed','him that the crates had arrived.',False),
])
def test_named_assurance_with_a_complete_report(verb,suffix,grounded):
    doc = Document('The storehouse','epub','addressed-assurance',[
        Block('a','“I checked the list,” said Rowan.',{}),
        Block('b',f'“Everything is ready,” Lina {verb} {suffix} “You can load it now.”',{}),
    ])
    recipe = {'roles':{'lina':{'label':'Lina'},'rowan':{'label':'Rowan'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-441','faithful-442')]
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    if not grounded:
        assert before==after
        return
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    assert all(row['speaker']=='lina' for row in after if row['parts'][0]['block']=='b')
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if verb in unit['text'])


@pytest.mark.parametrize('heard_name,refusal_owner',[
    ('Ari','lina'),
    ('Jules',None),
])
def test_counteroffer_and_named_appeal_ground_the_customers_short_refusal(heard_name,refusal_owner):
    lines = [
        '“I have to decline,” said Lina.',
        'Ari looked at her.',
        'Lina shook her head. “Then no deal.”',
        f'She kept moving; she heard {heard_name} gasp behind her. “Wait!” he gasped. “How about two bells?”',
        '“No.”',
        'Ari winced. “We should compromise.”',
    ]
    doc = Document('The bells','epub','counteroffer-refusal',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{name.casefold():{'label':name} for name in ('Ari','Jules','Lina')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-441','faithful-442')]
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    first, = [row for row in before if row['parts'][0]['block']=='4']
    last, = [row for row in after if row['parts'][0]['block']=='4']
    if refusal_owner:
        assert last['speaker']==refusal_owner
        assert last['attribution_witness']['kind']=='exchange'
    else:
        assert first==last


@pytest.mark.parametrize('title,quoted_minutes,expected',[
    ('examiner',12,True),
    ('examiner',21,False),
    ('assistant',12,False),
])
def test_verified_report_echo_preserves_both_speakers(title,quoted_minutes,expected):
    lines = [
        'The examiner cleared her throat. “As requested, I ended your test early.”',
        'Dana froze.',
        '“Your final test results are: 6 points in 12 minutes.”',
        'There was a long silence.',
        '“Err,” said Dana. “I thought I misheard you say 6 points in 12 minutes.”',
        f'“I did say that,” said the {title} lady.',
        f'“6 points. In {quoted_minutes} minutes.”',
        '“That’s right.”',
        f'“{quoted_minutes} minutes!”',
        '“Yes.”',
    ]
    doc = Document('The test','epub','repeated-number-report',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{'dana':{'label':'Dana'},'examiner':{'label':'the examiner lady'},
                      'assistant':{'label':'the assistant lady'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-442','faithful-443')]
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if not expected:
        assert before==after
        return
    expected_roles = {'0':'examiner','2':'examiner','6':'dana','7':'examiner','8':'dana','9':'examiner'}
    for row in after:
        index = row['parts'][0]['block']
        if index not in expected_roles:
            continue
        assert row['speaker']==expected_roles[index]
        for part in row['attribution_witness']['parts']:
            source = lines[int(part['block'])][part['start']:part['end']]
            assert digest(source.encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances']
               if 'Dana froze' in unit['text'] or 'cleared her throat' in unit['text'])


@pytest.mark.parametrize('reply,verified',[
    ('Yes, ma’am. I understand.',True),
    ('Is dinner served?',False),
])
def test_named_attendant_answers_their_employer(reply,verified):
    doc = Document('Dinner','epub','named-assistant',[
        Block('a','“We’ll wait another hour,” Dana grumbled.',{}),
        Block('b',f'Her secretary Ivo nodded. “{reply}”',{}),
    ])
    recipe = {'roles':{'dana':{'label':'Dana'},'ivo':{'label':'Ivo'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-442','faithful-443')]
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    if verified:
        assert after[-1]['speaker']=='ivo'
        assert after[-1]['attribution_witness']['kind']=='exchange'
    else:
        assert before==after


@pytest.mark.parametrize('hearing_actor,expected',[
    ('Ivo',{'2','4','5','8'}),
    ('Riley',set()),
])
def test_departing_guest_and_challenger_keep_their_short_replies(hearing_actor,expected):
    lines = [
        '“I’ll see you tomorrow,” Ivo said. He turned to walk away.',
        '“Wait!” cried Dana. “What did you change?!”',
        '“What?”',
        '“You’ve taken the key, haven’t you? Tell me!” They all stared at her.',
        f'{hearing_actor} looked confused. “What?”',
        '“How did you open the gate?!”',
        '“I turned the handle,” said Ivo. “It was already open.”',
        'A long silence.',
        '“…Ah.”',
        'Then Dana looked stunned.',
    ]
    doc = Document('The gate','epub','challenger-and-guest',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{label.casefold():{'label':label} for label in ('Dana','Ivo','Riley')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-442','faithful-443')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    changed = {q['parts'][0]['block']:q for prior,q in zip(before,after,strict=True) if prior!=q}
    assert set(changed)==expected
    for index,row in changed.items():
        assert row['speaker']==('ivo' if index in ('2','4') else 'dana')
        assert row['attribution_witness']['kind']=='exchange'


@pytest.mark.parametrize('source,expected',[
    ('“You can make it!” chirped Lena.', 'lena'),
    ('“To the ferry,” snapped Drew.', 'drew'),
    ('“Five crowns,” Lena countered.', 'lena'),
    ('“We did it!” concluded Lena, nodding happily.', 'lena'),
    ('“Drew—” Lena began.', 'lena'),
    ('“You can make it!” A nearby bird chirped.', None),
    ('“Five crowns.” Lena countered the blow.', None),
    ('“Drew.” Lena began the walk home.', None),
])
def test_adjacent_named_speech_report_requires_printed_attachment(source,expected):
    doc = Document('The ferry','epub','adjacent-report',[
        Block('a',source,{}),
    ])
    recipe = {'roles':{'lena':{'label':'Lena'},'drew':{'label':'Drew'}}}
    old,new = (plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-443','faithful-444'))
    before,after = (result['full_cast']['quotation_fragments'][0] for result in (old,new))
    assert before['parts'] == after['parts']
    assert after['speaker'] == expected
    if expected:
        assert after['basis'] == 'explicit_reporting_clause'
        tags = [unit['cast']['speaker'] for unit in new['utterances']
                if unit['cast']['kind'] == 'reporting_clause']
        assert tags == ['narrator']
    else:
        assert before == after


def test_named_reply_does_not_reassign_the_prior_paragraphs_pronoun():
    lines = [
        '“Charge!” cried Cleo, waving her hand. She tugged at Lyle.',
        'Lyle kept walking.',
        'She tugged again.',
        'Lyle sighed and turned left.',
        'Cleo peered over at him. Which meant she had to lean over, squinting. “You have to turn faster,” she said.',
        '“That will never happen,” grumbled Lyle.',
    ]
    doc = Document('The rider','epub','separate-reply-paragraph',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{'cleo':{'label':'Cleo'},'lyle':{'label':'Lyle'}}}
    old,new = (plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-443','faithful-444'))
    original = old['full_cast']['quotation_fragments']
    current = new['full_cast']['quotation_fragments']
    assert original[1]['speaker'] is None and current[1]['speaker'] is None
    assert current[2]['speaker'] == 'lyle'
    assert current[2]['basis'] == 'explicit_reporting_clause'


@pytest.mark.parametrize('lead,result,marked,expected',[
    ('Dara drew her blades. ','Her blades flew into the vines.',True,True),
    ('Dara drew her blades. ','Riley ducked and drew his own blades.',True,False),
    ('Dara drew her blades. ','Her blades flew into the vines.',False,False),
    ('Dara opened an old letter. ','Her blades flew into the vines.',True,False),
])
def test_styled_skill_use_owns_only_the_call_between_combat_actions(lead,result,marked,expected):
    call = 'Star Spiral!'
    prose = lead+call+' She leaped aside.'
    start,end = len(lead),len(lead)+len(call)
    layout = {'inline_semantics':[{'kind':'font_style','style':'italic','source_start':start,
                                   'source_end':end,'source':call}]} if marked else {}
    doc = Document('The vines','epub','witnessed-skill-use',[
        Block('header','Skill evolved!',{}),
        Block('skill','Star Arc [Epic] -> Star Spiral [Legendary]',{}),
        Block('call',prose,layout),
        Block('effect',result,{}),
    ])
    recipe = {'roles':{'dara':{'label':'Dara'},'riley':{'label':'Riley'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-444','faithful-445')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    if not expected:
        assert before==after
        return
    fragment, = [row for row in after if row not in before]
    assert fragment['speaker']=='dara' and fragment['quoted'] is False
    assert fragment['parts']==[{'block':'call','start':start,'end':end}]
    proof = fragment['attribution_witness']['parts']
    assert {part['block'] for part in proof}=={'header','skill','call','effect'}
    for part in proof:
        source, = [block.source for block in doc.blocks if block.id==part['block']]
        assert digest(source[part['start']:part['end']].encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if 'She leaped aside' in unit['text'])


@pytest.mark.parametrize('source,owner',[
    ('Cleo peered over at him. Which meant she had to lean over and look at him upside down. “Will you wait?” she said.',
     'cleo'),
    ('Cleo peered over at her. Which meant she had to lean over and look at her upside down. “Will you wait?” she said.',
     None),
    ('Dale and Cleo exchanged a glance. Cleo started looking around—“Who is watching us?” she said.', 'cleo'),
    ('And suddenly Dale was worried. “Wait!” He cried. “I did not mean that.”', 'dale'),
    ('Dale stiffened. “This is important,” he said coldly.', 'dale'),
])
def test_attached_pronoun_report_can_use_the_named_reaction_in_its_paragraph(source,owner):
    doc = Document('The waiting room','epub','adjacent-character-action',[Block('a',source,{})])
    recipe = {'roles':{'cleo':{'label':'Cleo'},'dale':{'label':'Dale'}}}
    old,new = (plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-445','faithful-446'))
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    assert [quote['parts'] for quote in before] == [quote['parts'] for quote in after]
    assert all(quote['speaker'] == owner for quote in after)
    if owner:
        assert all(quote['basis'] == 'cast_exchange' for quote in after)
        for quote in after:
            for part in quote['attribution_witness']['parts']:
                assert digest(source[part['start']:part['end']].encode()) == part['visible_sha256']
    else:
        assert before == after


@pytest.mark.parametrize('caller,ending,expected',[
    ('Dara Mills','She winked.',True),
    ('June Ross','She winked.',False),
    ('Dara Mills','June winked.',False),
])
def test_printed_studio_handoff_identifies_the_next_chapters_caller(caller,ending,expected):
    lines = [
        f'“We have a surprise caller—it’s {caller}, our first guest! We’re putting her through now…”',
        '2. The Interview',
        'The studio faded—and up came Dara’s smiling face.',
        '“This is a message to my sister,” she said. She lifted her hand. “Take care of yourself.”',
        'She nodded. “You remember the first time we went to the pier, right?”',
        'She paused. “I’ll meet you there when I get home.”',
        'She smiled. “Everything will be fine.”',
        ending,
        'The image faded to black.',
    ]
    doc = Document('The studio','epub','studio-guest',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{'dara':{'label':'Dara'},'june':{'label':'June'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-446','faithful-447')]
    before,after = (item['full_cast']['quotation_fragments'] for item in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if not expected:
        assert before==after
        return
    output = [row for row in after if row['parts'][0]['block'] in ('3','4','5','6')]
    assert len(output)==5 and all(row['speaker']=='dara' for row in output)
    for part in output[0]['attribution_witness']['parts']:
        source = lines[int(part['block'])][part['start']:part['end']]
        assert digest(source.encode())==part['visible_sha256']


@pytest.mark.parametrize('addressed,expect_speaker',[
    ('Riley',True),
    ('June',False),
])
def test_past_lesson_opening_identifies_the_child_by_later_named_exchange(addressed,expect_speaker):
    lines = [
        'Ten years ago…',
        f'“{addressed}, {addressed}! What are we doing today?”',
        '“You’ll see. It’s a surprise.”',
        'A teenager walked through the woods. Beside him ran a boy who resembled him closely.',
        '“Another running drill? Or a race?”',
        '“None of that,” laughed Riley. “Today we’re working on your balance.”',
        '“Balance?” said Ivo, blinking.',
    ]
    doc = Document('The woods','epub','past-balancing-lesson',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{label.casefold():{'label':label} for label in ('Ivo','June','Riley')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-446','faithful-447')]
    before,after = (item['full_cast']['quotation_fragments'] for item in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if expect_speaker:
        spoken, = [row for row in after if row['parts'][0]['block']=='1']
        assert spoken['speaker']=='ivo'
        assert spoken['attribution_witness']['kind']=='exchange'
    else:
        assert before==after


@pytest.mark.parametrize('signed_by,prefix,expected',[
    ('Ari','',True),
    ('Ari','From someone else it might’ve sounded odd, but ',True),
    ('Ari','Someone else stepped inside. ',False),
    ('Nina','',False),
])
def test_the_signed_card_and_repeated_prop_identify_the_giver(signed_by,prefix,expected):
    lines = [
        'There were Ari and Nina. There was a red streamer in Ari’s mouth. “You did it!” he exclaimed.',
        'Then he bent over, put down the streamer, and picked up a parcel. “Look! I made it for you.”',
        f'It was a card. The lettering said, “Enjoy the evening! —your friend {signed_by}.”',
        f'{prefix}Liam knew Ari meant every word of it. He grinned. “Thanks. I’ll enjoy this.”',
        '“Mhm!”',
        'Nina wrinkled her nose at Ari. “See, now you’re making me look bad.”',
    ]
    doc = Document('The card','epub','signed-gift',[
        Block(str(i),source,{}) for i,source in enumerate(lines)
    ])
    recipe = {'roles':{label.casefold():{'label':label} for label in ('Ari','Liam','Nina')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-447','faithful-448')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [part['parts'] for part in before]==[part['parts'] for part in after]
    if not expected:
        assert before==after
        return
    owners = {'1':'ari','3':'liam','4':'ari'}
    for fragment in after:
        block = fragment['parts'][0]['block']
        if block in owners:
            assert fragment['speaker']==owners[block]
            assert fragment['attribution_witness']['kind']=='exchange'
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances']
               if 'Enjoy the evening' in unit['text'] or 'The lettering said' in unit['text'])


@pytest.mark.parametrize('listeners,outcry,report,expected',[
    ('Mara and Asa…','NO.','He bellowed. He staggered to his feet.',True),
    ('Mara and Asa…','NO.','He thought. He staggered to his feet.',False),
    ('Mara and Asa…','ALERT.','He bellowed. He staggered to his feet.',False),
    ('Mara and Dane…','NO.','He bellowed. He staggered to his feet.',False),
    ('Mara and Asa…','NO.','She bellowed. She staggered to her feet.',False),
])
def test_unquoted_outcry_requires_a_vocal_report_and_the_same_focal_character(listeners,outcry,report,expected):
    lines = [
        'Dane frowned. His ankle throbbed.',
        'He could feel his strength fading.',
        f'Then he heard his companions just behind him, standing at the entrance. {listeners}',
        outcry,
        report,
    ]
    doc = Document('The flooded room','epub','unquoted-vocal-report',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    names = ('Dane','Mara','Asa')
    recipe = {'roles':{name.casefold():{'label':name} for name in names}}
    old,new = (plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-448','faithful-449'))
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    assert not before
    if expected:
        utterance, = after
        assert utterance['parts'] == [{'block':'3','start':0,'end':len(outcry)}]
        assert utterance['speaker'] == 'dane' and utterance['quoted'] is False
        for witness in utterance['attribution_witness']['parts']:
            source = lines[int(witness['block'])][witness['start']:witness['end']]
            assert digest(source.encode()) == witness['visible_sha256']
        assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if unit['text'] != outcry)
    else:
        assert not after


@pytest.mark.parametrize('final_actor,expected',[
    ('Ivo',True),
    ('Riley',False),
])
def test_repeated_demand_uses_the_named_outcry_and_silent_listener(final_actor,expected):
    lines = [
        '“Didn’t you hear what I said?” he snapped. But the man just closed his eyes.',
        'Ivo thought about leaving him there, but it wouldn’t be as fun.',
        '“Look at me!” he shrieked. Jules Mills did nothing. “Look. At. Me!”',
        'The man wouldn’t do it. His eyes were still closed.',
        '“ARGH!!!”',
        f'{final_actor} just started stamping his foot, screaming, “LOOK! AT! ME!”',
    ]
    doc = Document('The station','epub','ignored-repeated-demand',[
        Block(str(index),source,{}) for index,source in enumerate(lines)
    ])
    recipe = {'roles':{label.casefold():{'label':label} for label in ('Ivo','Jules','Riley')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-449','faithful-450')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if not expected:
        assert before==after
        return
    assert len(after)==5 and all(row['speaker']=='ivo' for row in after)
    for part in after[-1]['attribution_witness']['parts']:
        source = lines[int(part['block'])][part['start']:part['end']]
        assert digest(source.encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if 'Jules Mills did nothing' in unit['text'])


@pytest.mark.parametrize('addressed,expected',[
    ('Liam',True),
    ('Mia',False),
])
def test_an_interviewers_entrance_identifies_the_voice_and_the_guest(addressed,expected):
    lines = [
        f'“{addressed}! Wait up!” cried a familiar little voice.',
        'He felt a tug on the back of his sleeve. He turned.',
        'It was Ari, holding a little crystal microphone.',
        '“Hi!” beamed Ari. “Can I give you an interview?”',
        'Liam blinked. “Sure.”',
        '“Okay!”',
        'Ari blinked at Liam. Liam blinked back.',
        '“Um,” said Ari.',
    ]
    doc = Document('The plaza','epub','field-interview-opening',[
        Block(str(index),line,{}) for index,line in enumerate(lines)
    ])
    recipe = {'roles':{name.casefold():{'label':name} for name in ('Ari','Liam','Mia')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-450','faithful-451')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if not expected:
        assert before==after
        return
    assert [row['speaker'] for row in after]==['ari','ari','ari','liam','ari','ari']
    for part in after[0]['attribution_witness']['parts']:
        source = lines[int(part['block'])][part['start']:part['end']]
        assert digest(source.encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if 'felt a tug' in unit['text'])


@pytest.mark.parametrize('announcement,expected',[
    ('Dana Mills—final run-time—twelve minutes!',True),
    ('Would you like a glass of water?',False),
])
def test_typed_result_recovers_the_technicians_incomplete_reporting_verb(announcement,expected):
    source = f'The technician cleared her throat and announce shakily, “{announcement}”'
    doc = Document('The test','epub','technician-result',[
        Block('a',source,{}),
    ])
    old,new = [plan(doc,{'full_cast':True},rule_revision=rule) for rule in ('faithful-450','faithful-451')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if not expected:
        assert before==after
        return
    fragment, = after
    label, = [role['label'] for role in new['full_cast']['roles'] if role['id']==fragment['speaker']]
    assert label=='The technician'
    assert fragment['basis']=='explicit_reporting_clause'
    assert any(unit['cast']['speaker']=='narrator' and 'cleared her throat' in unit['text'] for unit in new['utterances'])


@pytest.mark.parametrize('ending,owner',[
    ('“I—I didn’t mean—”', 'dale'),
    ('“I—I didn’t mean—” said Cleo.', 'cleo'),
    ('“Do you mean me—”', None),
])
def test_witnessed_outcry_preserves_the_speakers_interrupted_retraction(ending,owner):
    lines = [
        f'And suddenly Dale was worried. “Wait!” He cried. {ending}',
        'Cleo smiled and waved at him.',
    ]
    doc = Document('The station','epub','interrupted-retraction',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{'cleo':{'label':'Cleo'},'dale':{'label':'Dale'}}}
    old,new = (plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-451','faithful-452'))
    before,after = (result['full_cast']['quotation_fragments'] for result in (old,new))
    assert [quote['parts'] for quote in before] == [quote['parts'] for quote in after]
    assert after[0]['speaker']=='dale' and after[1]['speaker']==owner
    if owner=='dale':
        witness = after[1]['attribution_witness']
        assert witness['kind']=='exchange'
        for span in witness['parts']:
            source = lines[int(span['block'])][span['start']:span['end']]
            assert digest(source.encode())==span['visible_sha256']
    else:
        assert before==after


@pytest.mark.parametrize('delimiter,interrupts',[('—',False),('— ',False),('— ',True)])
def test_additional_example_keeps_the_named_tutor_after_a_short_reaction(delimiter,interrupts):
    rows = {
        'example':'“Think about the angles,” mused Rosa. She tapped a finger to her lip. '
                  '“Take, for instance, a triangle.”',
        'reaction':'“Huh.”',
        'next':f'“Or say{delimiter}a square. Start by looking at its sides.”',
        'question':'“I see,” said Chen. “How do you know all this?”',
    }
    if interrupts:
        rows['reaction'] += ' “Did you call?” asked Eli.'
    document = Document('The shapes','text','additional-example',
                        [Block(block,text,{}) for block,text in rows.items()])
    roles = {name.casefold():{'label':name} for name in ('Rosa','Chen','Eli')}
    before,after = (plan(document,{'full_cast':{'roles':roles}},rule_revision=rule)
                    for rule in ('faithful-457','faithful-458'))
    old,quote = (next(fragment for fragment in result['full_cast']['quotation_fragments']
                      if fragment['parts'][0]['block']=='next') for result in (before,after))
    if interrupts:
        assert quote==old and quote['speaker']!='rosa'
    else:
        assert quote['speaker']=='rosa' and quote['attribution_witness']['kind']=='exchange'


@pytest.mark.parametrize('battle_object,established', [('clump',True),('visitor',False)])
def test_witnessed_companions_keep_opposing_reactions(battle_object,established):
    texts = [
        'Dane was struggling in the swell. He could barely see the bank.',
        f'The current carried another {battle_object} downriver.',
        'Lina stepped in front of him. She caught the branches as the current brought them down for him.',
        'He removed his shirt, set it on the stones. He found Lina staring at him.',
        '“What?”',
        'She blinked. “Sorry!” she waved a hand at him. “Your arm.”',
        '“…”',
        '“What?” she asked, blushing. “Would you like me to look away?”',
        '“Let’s not.”',
    ]
    doc = Document('The river','text','witnessed-companions',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{'dane':{'label':'Dane'},'lina':{'label':'Lina'}}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-458','faithful-459')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    assert [r['parts'] for r in new] == [r['parts'] for r in old]
    if established:
        expected = ['dane','lina','lina',None,'lina','lina','dane']
        assert [r['speaker'] for r in new] == expected
        assert all(u['cast']['speaker']=='narrator' for u in after['utterances']
                   if 'waved a hand' in u['text'] or 'she asked, blushing' in u['text'])
    else:
        assert new == old


@pytest.mark.parametrize('level', [19,20])
def test_level_surprise_replies_require_the_matching_named_profile(level):
    texts = [
        'Dane Lowell',f'Essence Level {level}','Class: Duelist','Stats:',
        'Strength: 13','Dexterity: 14','Speed: 16','Skills:',
        'Blade I','Guard II','Footwork III',
        'He felt alert as he got to his feet.',
        'Lina was waking up. She blinked at him. “Level 19?!”',
        '“Was it too much?”','She stared without answering.',
        '“I started in the wrong place,” he explained. “I should have left it alone.”',
        '“Why?”','“What if it is too easy now?”','“I’m going to punch you.”',
    ]
    doc = Document('The trial','text','witnessed-profile-response',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{'dane':{'label':'Dane'},'lina':{'label':'Lina'}}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-458','faithful-459')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    assert [r['parts'] for r in new] == [r['parts'] for r in old]
    if level == 19:
        owners = {r['parts'][0]['block']:r['speaker'] for r in new}
        assert {i:owners[i] for i in ('12','13','16','17','18')} == {
            '12':'lina','13':'dane','16':'lina','17':'dane','18':'lina'}
    else:
        assert new == old


def test_demonstration_separates_opposing_reports_within_one_paragraph():
    texts = [
        'Dane was struggling in the swell. He could barely see the bank.',
        'Lina stepped in front of him. She caught the branches as the current brought them down for him.',
        'He stood and waved to Lina. He had to share this. “Give it a try,” he said. “The stones hold.”',
        '“Really?”','“It won’t hurt you. Step carefully.”','“Oh, wow.”',
        'She came over and looked skeptically at the stones. “I’m unsure.”',
        '“Just try it.”','So she did. As soon as she sat down—“Ouch!”',
        '“Relax,” he told her. “Yes,” she replied through gritted teeth. “I’m trying!”',
        'Almost at once she shot to her feet. “Nope, I’m done.”',
        'He watched her step away.','“…”',
        '“I can feel when I’m about to slip.”','He looked puzzled.',
        '“It feels different,” she said. “I want firmer ground.”',
        'He frowned.','“Anyway—I’m happy sticking to the shore.”',
    ]
    doc = Document('The river','text','witnessed-demonstration-reports',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{'dane':{'label':'Dane'},'lina':{'label':'Lina'}}}}
    result = plan(doc,policy,rule_revision='faithful-459')
    quotes = result['full_cast']['quotation_fragments']
    assert [r['speaker'] for r in quotes if r['parts'][0]['block']=='9'] == ['dane','lina','lina']
    assert [r['speaker'] for r in quotes if r['parts'][0]['block']=='15'] == ['lina','lina']
    assert all(u['cast']['speaker']=='narrator' for u in result['utterances']
               if 'told her' in u['text'] or 'through gritted teeth' in u['text'])


@pytest.mark.parametrize('echo,expected', [('A minute',True),('An hour',False)])
def test_an_echoed_time_estimate_preserves_both_partners_after_scene_break(echo,expected):
    lines = [
        'Dale shot her a questioning look.',
        'They had spent the morning on the river.',
        'The channel curled north.',
        'The boat creaked softly.',
        'Twilight cast color across the water.',
        'The old rudder rasped in its housing.',
        'The reeds were getting higher.',
        'He watched the current.',
        'A stone scraped the hull.',
        '“We’re close,” said Lina. “I know the bend.”',
        'She grinned.',
        'She tapped the map. “We’ll be there in a minute.”',
        '***',
        f'‘{echo}’ turned out to be at least three hours on the river.',
        '“Can you balance in these waves?”',
        'She squirmed. “I manage when the boat is steady.”',
        'He studied the pole. “How did you do that on the bank?”',
        '“That’s my method. The advanced stance keeps me steady.”',
        '“Advanced stance?”',
        '“That’s right,” she said proudly.',
        '“How did you learn that?”',
        '“You practice on an uneven surface until your knees bend by themselves.”',
        '“Huh,” he said. “How did you get that much practice?”',
        '“It’s mostly my training. I used to do this every day.”',
    ]
    doc = Document('The river','epub','echoed-passage',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{'dale':{'label':'Dale'},'lina':{'label':'Lina'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-462','faithful-463')]
    before,after = (plan['full_cast']['quotation_fragments'] for plan in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if expected:
        named = [row for row in after if int(row['parts'][0]['block'])>=15]
        assert [row['speaker'] for row in named]==[
            'lina','dale','lina','dale','lina','dale','lina','dale','dale','lina',
        ]
        for row in named:
            for part in row['attribution_witness']['parts']:
                source = lines[int(part['block'])][part['start']:part['end']]
                assert digest(source.encode())==part['visible_sha256']
    else:
        assert before==after


@pytest.mark.parametrize('changes,expected', [
    ('Her skin grew green. He knew it was an illusion.',True),
    ('The wall lit up. He knew someone else was in the room.',False),
])
def test_the_illusion_keeps_the_person_who_visibly_takes_its_form(changes,expected):
    lines = [
        'He turned to face Lina with her arms crossed. “You got out of that too fast!”',
        '“It was a good trick,” he said. “Did you think I was trapped?”',
        '“Perhaps.”',
        'He studied the receding glow.',
        '“Watch closely,” she said. “That was a pocket mirage.” She snapped her fingers, and she started to warp.',
        changes,
        '“Stop there!” it said in a voice like tearing paper. “Wait, can you see me?”',
        '“It’s an impressive trick,” he offered.',
        'It stepped back from the window.',
        'She shrank back to normal human size and sighed. “You’re hard to impress.”',
        'He smiled at her.',
        'They turned back to the narrow path.',
        'He looked down at the road.',
        '“You said you fought the person on the ridge.”',
        '“Yes, he beat me.”',
        '“How strong is he?” said Dale. “Could you take him now?”',
    ]
    doc = Document('The ridge','epub','illusion-speaker',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{'dale':{'label':'Dale'},'lina':{'label':'Lina'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-462','faithful-463')]
    before,after = (plan['full_cast']['quotation_fragments'] for plan in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    former,latter = ([row for row in group if row['parts'][0]['block']=='6'] for group in (before,after))
    if expected:
        assert [row['speaker'] for row in latter]==['lina','lina']
        assert all(row['attribution_witness']['kind']=='exchange' for row in latter)
    else:
        assert former==latter
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if 'skin grew' in unit['text'])


@pytest.mark.parametrize('named,extends_responses',[('Arun Mills',True),('Ned',False)])
def test_interrupted_replies_belong_to_the_identified_duelist(named,extends_responses):
    lines = [
        '“It’s my turn!” cried Arun Mills. He took a breath. “My name is Arun Mills.”',
        'Arun Mills scrambled up to his feet, tears in his eyes. “That’s it!” He sniveled. “Now you’re in for it—take this!”',
        'Dale ducked as the light passed above him. Then he slapped the other man.',
        '“You will regret that—”',
        'Slap.',
        '“You will hear from—”',
        'Slap.',
        '“I—”',
        'Slap.',
        f'“Once Dad hears,” slobbered {named}. “You’ll be sorry!”',
        'Dale glanced toward the gate.',
        '“I’m sorry!” sobbed Arun Mills. “I yield!”',
        '“I’ve arrived,” said Ned.',
    ]
    doc = Document('The courtyard','epub','identified-duelist',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{
        'arun':{'label':'Arun Mills'},
        'dale':{'label':'Dale'},
        'ned':{'label':'Ned'},
    }}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-463','faithful-464')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    for block in ('1','3','5','7','9','11'):
        current = [row for row in after if row['parts'][0]['block']==block]
        if not extends_responses and block in ('3','5','7','9'):
            assert current==[row for row in before if row['parts'][0]['block']==block]
        else:
            assert current and all(row['speaker']=='arun' for row in current)
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if unit['text']=='Slap.')


@pytest.mark.parametrize('return_line,keeps_camera', [
    ('He passed the microphone back to the reporter. Ned collected his notes.',True),
    ('Ned was holding the microphone the whole time.',False),
])
def test_a_witnessed_microphone_transfer_keeps_the_addressed_viewer_silent(return_line,keeps_camera):
    lines = [
        '“Take a breath,” said Ren. “Hand over the microphone, please.”',
        'The reporter did, trembling.',
        'Ren grabbed it. And looked straight into the camera.',
        '“June!” he said, and grinned broadly. “Sister! How are you? It’s been years.”',
        'June froze. She lowered the remote.',
        'Ren’s eyes stayed bright. “I’ve been waiting for you to see this.”',
        'June remained silent.',
        '“We have much to talk about,” continued Ren. He tapped the table. “Let’s settle this with a race.”',
        'He tilted his head. “Where should we meet?”',
        'He held up one finger. “Let’s run to the top of the hill first.”',
        'His grin widened. “I’ll wait for your answer.”',
        'He winked. “You know where to find me.”',
        return_line,
        '“There you have it,” said Ned.',
    ]
    doc = Document('The studio','epub','microphone-address',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{name.lower():{'label':name} for name in ('Ren','June','Ned')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-464','faithful-465')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if keeps_camera:
        relevant = [row for row in after if row['parts'][0]['block'] in ('3','5','8','9','10','11')]
        assert len(relevant)==7 and all(row['speaker']=='ren' for row in relevant)
        for row in relevant:
            assert row['attribution_witness']['kind']=='exchange'
            assert row['attribution_witness']['parts'][-1]['block']=='12'
    else:
        assert before==after
    assert after[-1]['speaker']=='ned'
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if 'June remained silent' in unit['text'])


@pytest.mark.parametrize('verb,recovered', [('spluttered', True), ('watched', False)])
def test_mixed_report_recovers_bare_question_without_the_narration(verb, recovered):
    source = f'"Can his boat weather a storm?!” {verb} Scout Arden. At this hour—against that wind?!"'
    result = plan(Document('The harbor', 'epub', 'mixed-bare-question', [
        Block('lead', '“Their boat is listing,” said Scout Arden.', {}),
        Block('questions', source, {}),
        Block('answer', '“The crew knows,” said Jules.', {}),
    ]), {'full_cast': True}, rule_revision='faithful-466')
    cast = result['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    quotes = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] == 'questions']

    if not recovered:
        assert all(not q.get('missing_opening') for q in quotes)
        return
    assert [roles[q['speaker']] for q in quotes] == ['Scout Arden', 'Scout Arden']
    assert [(p['start'], p['end']) for q in quotes for p in q['parts']] == [
        (0, source.index('”') + 1), (source.index('At this'), len(source))]
    assert quotes[1]['missing_opening']


def test_scouts_share_a_game_but_keep_their_own_replies():
    result = plan(Document('The harbor', 'epub', 'scouts-and-game', [
        Block('setup', '“There is fog,” said Scout Arden.', {}),
        Block('lead', 'She sat playing stones with Scout Arden—another old veteran.', {}),
        Block('opening', 'Jules smiled as she played a move. “Two large ships this year!”', {}),
        Block('reply', 'Scout Arden set down a stone. “Wait for fog,” he grunted. “We may see only one.”', {}),
        Block('look', 'Jules gave him a look. “You never expect much.”', {}),
        Block('retort', '“I’m being careful.”', {}),
        Block('echo', '“Still. Two ships! When’s the last time we saw that?!”', {}),
        Block('pause', 'Arden paused. “A few years ago,” he admitted. “The spring was good for trade.”', {}),
        Block('question', '“Nothing impresses you,” sighed Jules. “Why do you come here?”', {}),
        Block('finish', '“Pays well.” Arden shrugged. Then he peered over the railing. “Looks like they’re here.”', {}),
        Block('observation', '“I see the flagship,” said Arden.', {}),
    ]), {'full_cast': True}, rule_revision='faithful-466')
    cast = result['full_cast']
    scout, = [row for row in cast['roles'] if 'Scout Arden' in {row['label'], *row.get('aliases', ())}]
    assert {'Arden', 'Scout Arden'} <= {scout['label'], *scout['aliases']}
    labels = {row['id']: row['label'] for row in cast['roles']}
    reading = [(q['parts'][0]['block'], labels.get(q['speaker'])) for q in cast['quotation_fragments']]
    assert [role for block, role in reading if block in {'reply','retort','pause','finish'}] == [scout['label']] * 7
    assert [role for block, role in reading if block == 'echo'] == ['Jules']


@pytest.mark.parametrize('beat,stays_on_air',[('The correspondent nodded.',True),('Ned nodded.',False)])
def test_field_snapshot_uses_the_reporter_with_the_printed_live_introduction(beat,stays_on_air):
    lines = [
        '“Here is our correspondent, Mira Dale!” said Ned.',
        'The broadcast shifted.',
        '“I’m coming to you from the harbor!” shouted a tall young woman. The wind almost drowned her out.',
        '“The crews are taking on the storm!” She pointed to the horizon, where the ships were rocking. “They’re holding steady!”',
        beat,
        '“Look there! The first boat is turning.”',
        '***',
        '“This is Kamal Brooks, field reporter!” shouted a broad-shouldered man. He looked soaked.',
        '“I am reporting live from the hillside!” he said. “Watch the road!”',
        'He gestured toward the bend.',
        'The reporter was standing by the fallen fence.',
        '“Look here!” he cried, pointing toward the town. “The trucks have made it through!”',
    ]
    doc = Document('The weather','epub','correspondent-handoff',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles': {
        'harbor':{'label':'a tall young woman'},
        'hillside':{'label':'a broad-shouldered man'},
        'ned':{'label':'Ned'},
    }}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-466','faithful-467')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    for block,owner in (('3','harbor'),('5','harbor'),('8','hillside'),('11','hillside')):
        witnessed = [row for row in after if row['parts'][0]['block']==block]
        if block in ('3','5') and not stays_on_air:
            assert witnessed==[row for row in before if row['parts'][0]['block']==block]
        else:
            assert witnessed and all(row['speaker']==owner for row in witnessed)
            for fragment in witnessed:
                for part in fragment['attribution_witness']['parts']:
                    source = lines[int(part['block'])][part['start']:part['end']]
                    assert digest(source.encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances']
               if 'She pointed' in unit['text'] or 'He gestured' in unit['text'])


@pytest.mark.parametrize('healed,expected',[('She was still healing him.', True),('Ned was still healing him.', False)])
def test_support_exchange_needs_the_named_patients_healer(healed,expected):
    lines = [
        'Still, Dale told Lina he would be careful. He could try a different route.',
        f'“That makes it harder for us to support you,” she said. {healed}',
        '“We can’t get close. I can’t heal you from the far side of the bridge.”',
        '“Let us back you up,” she said earnestly. “We can cross if we work together.”',
        '“Sure,” he said.',
        '***',
        'The bridge shook. Lina, as always, had a few theories. The first was that the supports were loose.',
        'The second—“The arch may be too heavy,” she said, holding up a finger. “Each block weighs a ton.”',
    ]
    doc = Document('The bridge','epub','supporting-a-companion',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{name.lower():{'label':name} for name in ('Dale','Lina','Ned')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-467','faithful-468')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    if expected:
        assert [row['speaker'] for row in after[:5]]==['lina','lina','lina','lina','dale']
    else:
        assert before[:5]==after[:5]
    assert [row['speaker'] for row in after[5:]]==['lina','lina']
    assert any(unit['cast']['speaker']=='narrator' and 'holding up a finger' in unit['text'] for unit in new['utterances'])


@pytest.mark.parametrize('echo,expected',[('“Huh?”',True),('Ned laughed. “Huh?”',False)])
def test_safety_lesson_follows_the_named_pupils_reactions(echo,expected):
    lines = [
        'Lina grabbed Milo by the shoulder. “Stop!”',
        'Milo blinked in confusion. “Huh?”',
        'Lina sighed. “Weren’t you watching for danger?”',
        echo,
        'Milo turned to face the glow.',
        '“That’s fine,” said Lina. She looked at his face. “What’s rule one?”',
        'Milo stared at the lantern. Then gasped.',
        '“There’s a person behind it, isn’t there?”',
        'Lina gave him a pat on the back. “Well done! You’re improving.”',
        'Milo beamed. He turned to Ned. “I’m improving!”',
        'Ned smiled at him.',
        '“Now shine some light on it,” said Lina.',
        '“Um. Okay!”',
        'He raised his staff, and the light filled the room.',
    ]
    doc = Document('The tunnel','epub','recognizing-a-danger',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{name.lower():{'label':name} for name in ('Lina','Milo','Ned')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-467','faithful-468')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    for block,speaker in (('0','lina'),('1','milo'),('3','milo'),('7','milo'),('9','milo'),('12','milo')):
        new_row, = [row for row in after if row['parts'][0]['block']==block]
        if not expected and block in ('0','1','3'):
            old_row, = [row for row in before if row['parts'][0]['block']==block]
            assert old_row==new_row
        else:
            assert new_row['speaker']==speaker
            for part in new_row['attribution_witness']['parts']:
                source = lines[int(part['block'])][part['start']:part['end']]
                assert digest(source.encode())==part['visible_sha256']


def test_farming_plan_keeps_the_witnessed_pair_through_the_interruption():
    result = plan(Document('The ledge', 'epub', 'farming-instead-of-fighting', [
        Block('warning', '“Dorian!” cried Tess. “Look at the egg!”', {}),
        Block('glow', 'A glow filled the crevice.', {}),
        Block('heat', 'The heat spread fast.', {}),
        Block('surging', 'A thin flame surged upward.', {}),
        Block('instruction', '“You have to break the shell,” called Tess, “before it opens!”', {}),
        Block('decision', 'He thought for a moment.', {}),
        Block('returns', 'Then he started walking back to her.', {}),
        Block('question', '“What are you doing?”', {}),
        Block('request', '“Hand me the bucket,” he said, “and stand back.”', {}),
        Block('surprise', '“What?”', {}),
        Block('clarification', '“I can do this again later.”', {}),
        Block('protest', '“Dorian, what the hell are you—”', {}),
        Block('question_game', '“You play video games?”', {}),
        Block('reply_game', '“A little?”', {}),
        Block('followup', '“Have you heard about this thing called farming?”', {}),
        Block('reaction', '“Oh.” She buried her face in her palms.', {}),
        Block('says_name', '“One more time,” said Dorian.', {}),
    ]), {'full_cast': True}, rule_revision='faithful-469')
    cast = result['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    expected = {'question_game': 'Dorian', 'reply_game': 'Tess', 'followup': 'Dorian'}
    observed = {q['parts'][0]['block']: roles.get(q['speaker'])
                for q in cast['quotation_fragments'] if q['parts'][0]['block'] in expected}
    assert observed == expected


@pytest.mark.parametrize('intervention', [False, True])
def test_returning_duelist_answers_when_the_challenger_confirms_the_turn(intervention):
    interruption = (
        'He frowned. Reina walked up and turned, eyes narrowed.' if intervention
        else 'He frowned. He turned, eyes narrowed.'
    )
    result = plan(Document('The ring', 'epub', 'unwilling-duelist', [
        Block('promise', '“I promised you a spar.” Anton sighed. Then shook his head. “Not today.”', {}),
        Block('surprise', 'Clara blinked. “What?”', {}),
        Block('refusal', '“You heard me,” said Anton. “I am no longer interested in fighting.”', {}),
        Block('offer', 'He breathed in. “I think I can beat you,” Clara called.', {}),
        Block('still', 'Anton went very still.', {}),
        Block('turn', interruption, {}),
        Block('question', '“Do you.”', {}),
        Block('reaction', 'Honestly, Clara hadn’t thought that would work. So when Anton turned she was caught off-guard.', {}),
        Block('answer', 'She thought about trying again. She ended up saying—“Uh. Yes.”', {}),
    ]), {'full_cast': True}, rule_revision='faithful-470')
    cast = result['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    owners = {
        q['parts'][0]['block']: roles.get(q['speaker'])
        for q in cast['quotation_fragments'] if q['parts'][0]['block'] in {'surprise', 'answer', 'question'}
    }
    assert owners == {'surprise': 'Clara', 'question': None if intervention else 'Anton',
                      'answer': None if intervention else 'Clara'}
@pytest.mark.parametrize('speaker',['She','He'])
def test_a_named_reader_keeps_the_reflection_if_the_reporting_pronouns_agree(speaker):
    prose = {
        'handoff':'Leo handed the notebook to Sana. She leafed through the pages, reading closely.',
        'thinking':f'After a moment—“That’s interesting,” {speaker.lower()} said at last. '
                   f'{speaker} sounded thoughtful. {speaker} bit {"her" if speaker=="She" else "his"} lip. '
                   '“I need to think about it.”',
    }
    document = Document('The notebook','text','witnessed-reading',
                        [Block(block,source,{}) for block,source in prose.items()])
    roles = {name.casefold():{'label':name} for name in ('Leo','Sana')}
    result = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-471')
    remarks = [row for row in result['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='thinking']
    assert len(remarks)==2
    if speaker=='She':
        assert all(row['speaker']=='sana' and row['attribution_witness']['kind']=='exchange' for row in remarks)
    else:
        assert all(not row.get('attribution_witness') for row in remarks)
    report = [row for row in result['utterances'] if 'sounded thoughtful' in row['text']]
    assert report and all(row['cast']['speaker']=='narrator' for row in report)


@pytest.mark.parametrize('interruption',[False,True])
def test_a_companions_name_anchors_a_check_in_after_uninterrupted_narration(interruption):
    passages = {
        'address':'He looked up at Sana, who was staring at him, eyes wide. “…Leo?”',
        'pause':'The wind was settling.',
    }
    if interruption:
        passages['another_voice']='“Can you hear me?” asked Mira.'
    passages.update({
        'approach':'Sana hurried up to him, held him by the shoulders. “Are you all right?”',
        'answer':'He nodded. “Yeah. I’m fine.”',
        'response':'“Oh.” Sana felt a flush of warmth at that.',
    })
    document = Document('The ruins','text','witnessed-check-in',
                        [Block(block,source,{}) for block,source in passages.items()])
    roles = {name.casefold():{'label':name} for name in ('Sana','Leo','Mira')}
    reading = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-471')
    rows = {row['parts'][0]['block']:row for row in reading['full_cast']['quotation_fragments']}
    for block,speaker in (('approach','sana'),('answer','leo'),('response','sana')):
        if interruption:
            assert not rows[block].get('attribution_witness')
        else:
            assert rows[block]['speaker']==speaker and rows[block]['attribution_witness']['kind']=='exchange'
@pytest.mark.parametrize('reported_name',['Ina','Dana'])
def test_a_group_leader_confronts_the_bystander_named_by_a_messenger(reported_name):
    passages = {
        'leader':'Tomas glared at him. “What did you hear?”',
        'messenger':f'“Well,” said Greg. “It’s just—{reported_name}—”',
        'incredulous':'“A stranger,” he breathed.',
        'reflection':'He took a breath.',
        'search':'He strode over to the crowd. “Which one of you is Ina?!”',
        'bystander':'A woman raised her hand. Tomas remembered. He stepped up to her, frowning.',
        'complaint':'“Greg tells me you want to stop?” he snarled. “Do you have something to say?”',
        'silence':'The woman hesitated. Then she shook her head. “Yeah,” he said. “Keep moving!”',
    }
    document = Document('The column','text','witnessed-bystander',
                        [Block(block,source,{}) for block,source in passages.items()])
    roles = {name.casefold():{'label':name} for name in ('Tomas','Greg','Ina','Dana')}
    reading = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-472')
    exchanges = {}
    for fragment in reading['full_cast']['quotation_fragments']:
        exchanges.setdefault(fragment['parts'][0]['block'],[]).append(fragment)
    assert exchanges['messenger'][0]['speaker']=='greg'
    if reported_name=='Ina':
        assert exchanges['search'][0]['speaker']=='tomas'
        assert exchanges['complaint'][1]['speaker']=='tomas'
        assert [fragment['speaker'] for fragment in exchanges['silence']]==['tomas','tomas']
        assert exchanges['search'][0]['attribution_witness']['kind']=='exchange'
    else:
        assert not exchanges['search'][0].get('attribution_witness')
    prose, = [row for row in reading['utterances'] if 'shook her head' in row['text']]
    assert prose['cast']['speaker']=='narrator'


@pytest.mark.parametrize('confirmer',['Tomas','Vera'])
def test_a_witnessed_discovery_allows_the_listener_to_be_mentioned_between_turns(confirmer):
    passages = {
        'listener':'“Well?” said the scout.',
        'deliberation':'All Tomas could do was stand there. He felt humiliated.',
        'announcement':'Then a new idea struck him, and slowly he began to smile. “Hey,” he said. “We found the lair.”',
        'question':'“You have?”',
        'attention':'Now he caught the scout’s attention.',
        'confirmation':f'“It’s in this cave,” said {confirmer}. “I can show you.”',
    }
    document = Document('The cave','text','witnessed-discovery',
                        [Block(block,source,{}) for block,source in passages.items()])
    roles = {name.casefold():{'label':name} for name in ('Tomas','Vera')}
    reading = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-472')
    announcement = [row for row in reading['full_cast']['quotation_fragments']
                    if row['parts'][0]['block']=='announcement']
    assert len(announcement)==2
    if confirmer=='Tomas':
        assert all(row['speaker']=='tomas' and row['attribution_witness']['kind']=='exchange' for row in announcement)
    else:
        assert all(not row.get('attribution_witness') for row in announcement)
    prose, = [row for row in reading['utterances'] if 'scout’s attention' in row['text']]
    assert prose['cast']['speaker']=='narrator'


@pytest.mark.parametrize('interruption', [False, True])
def test_quiet_visit_keeps_the_witnessed_host_and_named_visitor(interruption):
    later = 'Then Inez stepped between them.' if interruption else 'They both knew whom he meant.'
    doc = Document('The ridge', 'epub', 'quiet-visit-withdrawal', [
        Block('earlier', '“I preferred it quiet,” said Rion.', {}),
        Block('observed_bystander', '“Let me rest here,” said Inez.', {}),
        Block('earlier_opponent', '“I will stay,” said Victor.', {}),
        Block('host', 'Around evening, Rion found Inez asleep beside the well.', {}),
        Block('avoidance', 'He tried staying out of the public eye.', {}),
        Block('noise', 'Music came from the square.', {}),
        Block('departure', 'He excused himself and made for the far ledge. There he sat alone.', {}),
        Block('recollection', 'Victor still lived. Every time he thought about how it ended, he grew quiet.', {}),
        Block('visitor', 'And later, Nora herself came to visit.', {}),
        Block('joins', '“Can I join you?”', {}),
        Block('sits', 'He shrugged. She sat down beside him, looking at him.', {}),
        Block('notices', '“You seem… tense.”', {}),
        Block('thinks', 'It had been a long day.', {}),
        Block('opening', '“We have to return,” he said. “I need to put this right.”', {}),
        Block('interruption', later, {}),
        Block('comfort', '“We can do that tomorrow,” said Nora softly. “Can we rest first?”', {}),
        Block('leans', 'She leaned her head against his chest.', {}),
        Block('address', '“Nora—” he said hesitantly.', {}),
        Block('response', '“I know,” she whispered.', {}),
        Block('pause', 'For a while, they sat there in silence.', {}),
        Block('recalls', '“Earlier today,” he said. “In the storm. You came back for me.”', {}),
        Block('continues', 'He felt bad about asking. “You cannot always do that, Nora.”', {}),
        Block('question', 'She was quiet. Then she said—“It worked out, didn’t it?”', {}),
        Block('reply', '“It won’t always.”', {}),
        Block('assurance', 'She looked at him closely. “Yes, it will,” she said simply. “I trust you.”', {}),
    ])
    cast = plan(doc, {'full_cast': True}, rule_revision='faithful-473')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    checked = {'opening', 'address', 'recalls', 'continues', 'question', 'reply', 'assurance'}
    results = {}
    for quote in cast['quotation_fragments']:
        block = quote['parts'][0]['block']
        if block in checked and any(part['block'] == 'host' for part in quote.get('attribution_witness', {}).get('parts', ())):
            results.setdefault(block, []).append(roles[quote['speaker']])
    if interruption:
        assert not results
    else:
        assert results == {'opening': ['Rion', 'Rion'], 'address': ['Rion'], 'recalls': ['Rion', 'Rion'],
                           'continues': ['Rion'], 'question': ['Nora'], 'reply': ['Rion'],
                           'assurance': ['Nora', 'Nora']}


@pytest.mark.parametrize('last_reactor', ['Bren', 'Inez'])
def test_reported_contract_questions_share_the_named_interviewers(last_reactor):
    document = Document('The contract', 'epub', 'named-negotiators-and-repeated-questions', [
        Block('names', '“I suppose we can bargain,” said Bren. “Fine,” said Nahla.', {}),
        Block('other', '“Wait outside,” said Inez.', {}),
        Block('opening', 'It was interesting to watch Nahla work—she asked him to define every single word in his contract.', {}),
        Block('more', 'All the while, she peppered him with questions.', {}),
        Block('other_questions', '“Would you sign it with these restrictions in place?”', {}),
        Block('reaction', f'That last question had {last_reactor} cringing.', {}),
        Block('interview', 'When she asked him, “What do you project as the maximum in a year?” '
              'He said instantly, “Three thousand.” And to the question, '
              '“What do you project as the minimum in a year?” He said, “One hundred.”', {}),
        Block('penalty', 'More than once she caught him sneaking in a lie. Bren was sent rolling around.', {}),
    ])
    cast = plan(document, {'full_cast': True}, rule_revision='faithful-474')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    quotes = [quote for quote in cast['quotation_fragments'] if quote['parts'][0]['block'] == 'interview']
    witnessed = [roles[quote['speaker']] for quote in quotes
                 if any(part['block'] == 'reaction' for part in quote.get('attribution_witness', {}).get('parts', ()))]
    assert witnessed == (['Nahla', 'Bren', 'Nahla', 'Bren'] if last_reactor == 'Bren' else [])


@pytest.mark.parametrize('clapper', ['Soren', 'Mika'])
def test_the_contract_counterparty_keeps_the_witnessed_signoff(clapper):
    book = Document('The bargain', 'epub', 'contract-giver-signoff', [
        Block('speaker', '“They will hold their value,” said Soren.', {}),
        Block('recipient_lead', '“I will keep them intact,” said Mika.', {}),
        Block('hands_over', '“Each one of these is worth twice its weight in silver,” said Soren.', {}),
        Block('puts_away', 'Mika put them all in her bag of holding.', {}),
        Block('signoff', f'“And that should be it!” {clapper} clapped his hands. '
              '“To a long and fruitful partnership! We can meet again next spring.”', {}),
        Block('farewell', 'He grinned and held out a hand for a high-five. Mika watched.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-475')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    quotes = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] == 'signoff']
    recovered = [roles[q['speaker']] for q in quotes
                 if any(p['block'] == 'hands_over' for p in q.get('attribution_witness', {}).get('parts', ()))]
    assert recovered == (['Soren', 'Soren'] if clapper == 'Soren' else [])


@pytest.mark.parametrize('respondent', ['Lea', 'Bram'])
def test_contract_warning_uses_the_named_response_after_the_instruction(respondent):
    book = Document('The docks', 'epub', 'warning-before-a-deal', [
        Block('other', '“I will wait here,” said Bram.', {}),
        Block('observation', '“He seemed friendly,” said Lea.', {}),
        Block('caution', '“Be careful,” said Niko.', {}),
        Block('clarification', '“What do you mean?”', {}),
        Block('instruction', '“If anyone offers you a deal, do not take it. Come to me. I will handle it.”', {}),
        Block('confirmation', f'“Oh!” {respondent} blinked. “Okay.”', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-476')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    restored = {q['parts'][0]['block']: roles[q['speaker']] for q in cast['quotation_fragments']
                if q['parts'][0]['block'] in {'clarification','instruction'}
                and any(part['block'] == 'confirmation' for part in q.get('attribution_witness', {}).get('parts', ()))}
    assert restored == ({'clarification':'Lea','instruction':'Niko'} if respondent == 'Lea' else {})
@pytest.mark.parametrize('reporter',['Red Baron','Black Baron'])
def test_a_witnessed_reply_keeps_a_titled_speakers_question_with_the_same_actor(reporter):
    passages = [
        '“I came to answer the challenge,” said Dante. “I accepted it.”',
        'The Red Baron looked at him. Really looked.',
        '“No, you didn’t,” he breathed at last. “You’re like me!”',
        'Dante was silent. Then slowly, he began to smile. “Not quite,” he said. “But close.”',
        f'“Who sent you, Dante Hale?” purred {reporter}, “Was it the captain?”',
        '“I’m here on my own.”',
    ]
    document = Document('The challenge','text','witnessed-confrontation',
                        [Block(str(index),source,{}) for index,source in enumerate(passages)])
    roles = {'dante':{'label':'Dante'},'baron':{'label':'the Red Baron'}}
    reading = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-477')
    rows = {}
    for fragment in reading['full_cast']['quotation_fragments']:
        rows.setdefault(fragment['parts'][0]['block'],[]).append(fragment)
    assert [fragment['speaker'] for fragment in rows['2']]==['baron','baron']
    assert [fragment['speaker'] for fragment in rows['3']]==['dante','dante']
    if reporter=='Red Baron':
        assert [fragment['speaker'] for fragment in rows['4']]==['baron','baron']
        assert rows['5'][0]['speaker']=='dante'
    else:
        assert not rows['5'][0].get('attribution_witness')


@pytest.mark.parametrize('motion',['charging','looking'])
def test_the_named_opponent_keeps_one_role_across_the_chapter_break(motion):
    previous,next_chapter = 'Chapter One','Chapter Two'
    document = Document('The fight','text','continued-confrontation',[
        Block('first','“Again!” said the Red Baron.',{},chapter=previous),
        Block('pause','His eyes narrowed.',{},chapter=previous),
        Block('closing','He charged Dante for the last time.',{},chapter=previous),
        Block('heading',next_chapter,{},role='heading',chapter=next_chapter),
        Block('opening','Dante knew he was running out of time.',{},chapter=next_chapter),
        Block('resumption',f'As he saw the Red Baron {motion} toward him, he held his ground.',{},chapter=next_chapter),
        Block('second','“Once more,” said the Red Baron.',{},chapter=next_chapter),
    ])
    reading = plan(document,{'full_cast':{}},rule_revision='faithful-477')['full_cast']
    owners = [row['speaker'] for row in reading['quotation_fragments']]
    assert len(owners)==2 and all(owners)
    aliases = [row for row in reading.get('identity_links',()) if row['basis']=='continued_confrontation']
    if motion=='charging':
        assert owners[0]==owners[1] and len(aliases)==1
        assert {part['block'] for part in aliases[0]['evidence']}=={'first','closing','heading','opening','resumption'}
    else:
        assert owners[0]!=owners[1] and not aliases


def test_a_witnessed_retort_stays_with_the_actor_who_cannot_finish_speaking():
    texts = [
        'He blocked one blow after another after another. Slowly, the Red Baron was pushing through.',
        'The falling beams trapped the Baron in the doorway.',
        'Then the fire was up to his neck. “You sly one!” He chuckled. “You sly—”',
        'Then he couldn’t speak. Dante stood there shaking; he imagined the Red Baron was laughing.',
    ]
    document = Document('The fight','text','witnessed-broken-retort',
                        [Block(str(i),text,{}) for i,text in enumerate(texts)])
    roles = {'dante':{'label':'Dante'},'baron':{'label':'the Red Baron'}}
    reading = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-477')
    retort = reading['full_cast']['quotation_fragments']
    assert len(retort)==2
    assert all(row['speaker']=='baron' and row['attribution_witness']['kind']=='exchange' for row in retort)
    aside, = [unit for unit in reading['utterances'] if 'He chuckled.' in unit['text']]
    assert aside['cast']['speaker']=='narrator'
@pytest.mark.parametrize('recipient',['Sana','Tessa'])
def test_an_interview_uses_the_broadcast_handoff_to_name_the_reporter(recipient):
    passages = {
        'handoff':f'“They’re back!” said Niko. “We’ll see what they say—passing it off to you, {recipient}!”',
        'arrival':'The blonde reporter flew over, looking anxious.',
        'advice':'Leo looked at Mira, confused. “It’s an interview,” she explained. “Just answer their questions.”',
        'shrugs':'Leo shrugged.',
        'approach':'The craft drew alongside, and the breathless reporter started talking at him.',
        'offer':'“Are you free for a quick interview?”',
        'consent':'“Sure.”',
        'question':'“How did you stay so calm?”',
        'considers':'Leo got this kind of question a lot.',
        'reply':'“I wasn’t calm,” he explained. “I didn’t want my friends to get hurt.”',
        'surprise':'“Oh!” She didn’t seem to expect that answer. “I see.” She gave a little laugh.',
        'gesture':'Leo shrugged. It was simple.',
        'doubt':'“Did you have any doubts about your chances?”',
        'denial':'“No.”',
    }
    document = Document('The interview','text','handed-off-interview',
                        [Block(block,source,{}) for block,source in passages.items()])
    roles = {name.casefold():{'label':name} for name in ('Sana','Leo','Mira','Niko')}
    result = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-478')
    rows = {}
    for fragment in result['full_cast']['quotation_fragments']:
        rows.setdefault(fragment['parts'][0]['block'],[]).append(fragment)
    if recipient=='Sana':
        for block,speaker in (('offer','sana'),('consent','leo'),('question','sana'),('reply','leo'),
                              ('surprise','sana'),('doubt','sana')):
            assert all(row['speaker']==speaker and row['attribution_witness']['kind']=='exchange' for row in rows[block])
    else:
        assert not rows['offer'][0].get('attribution_witness')
    prose, = [unit for unit in result['utterances'] if 'didn’t seem to expect' in unit['text']]
    assert prose['cast']['speaker']=='narrator'


@pytest.mark.parametrize('camera_owner,expected', [('Cal','cal'), ('Ari',None)])
def test_live_field_introduction_needs_the_named_person_at_the_camera(camera_owner,expected):
    lines = [
        '“This is Cal from Channel Nine, reporting live from the harbor!”',
        f'{camera_owner} had to shout over the crowd with the microphone close to his face.',
        'The boat held steady above the waves.',
        '“That’s right, Cal!” said Ari. “We’re watching the boats from here.”',
        'Cal pointed down, where the boats were gathering. “Let’s take a closer look…”',
        'The helicopter swooped down for a better view. “They’ve reached the breakwater!” Cal shivered. “Luckily the wind is dying down!”',
        '“They’re turning!” said Ari. “They’ve caught the wind…”',
        'She pursed her lips. “I think they’re stalling, Cal—they may need help!”',
        '“Look at the ranks,” said Cal. “There are monsters below!”',
        'He shook his head. “That dungeon is more dangerous than it looks.”',
        '“Another team has joined!” said Ari. “Can you see anyone?”',
        'She scanned her monitor. Then gasped. “Look!”',
        '“For the viewers at home,” said Cal, sounding rather shaken. “We can see one person.”',
    ]
    doc = Document('The harbor','epub','field-reporter',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{'cal':{'label':'Cal'},'ari':{'label':'Ari'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-478','faithful-479')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    expected_roles = {'0':[expected],'4':[expected],'5':[expected,expected],'7':['ari'],
                      '9':['cal'],'11':['ari'],'12':['cal','cal']}
    for key,owners in expected_roles.items():
        witnessed = [row for row in after if row['parts'][0]['block']==key]
        if expected is None and key in ('0','4','5'):
            assert witnessed==[row for row in before if row['parts'][0]['block']==key]
        else:
            assert [row['speaker'] for row in witnessed]==owners
    for row in (row for row in after if row.get('attribution_witness',{}).get('kind')=='exchange'):
        for part in row['attribution_witness']['parts']:
            source = lines[int(part['block'])][part['start']:part['end']]
            assert digest(source.encode())==part['visible_sha256']
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances']
               if 'swooped down' in unit['text'] or 'pursed her lips' in unit['text'])


@pytest.mark.parametrize('sendoff,expected', [
    ('She saw him off at the station.', 'june'),
    ('They watched him from the station.', None),
])
def test_departure_wish_belongs_to_the_witnessed_travel_arranger(sendoff,expected):
    lines = [
        'He was almost ready. June had arranged him a ride out of town.',
        'June said the bus would leave soon.',
        'This time Dale was to take the early train. From there, she’d arranged a bus for him.',
        sendoff,
        '“Stay safe, all right?” she whispered. She gave him a hug.',
        'He took his seat on the train.',
    ]
    doc = Document('The station','epub','departure-wish',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{'dale':{'label':'Dale'},'june':{'label':'June'}}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-478','faithful-479')]
    before,after = (entry['full_cast']['quotation_fragments'][0] for entry in (old,new))
    assert before['parts']==after['parts']
    if expected:
        assert after['speaker']==expected
        assert after['attribution_witness']['kind']=='exchange'
    else:
        assert before==after
    assert any(unit['cast']['speaker']=='narrator' and 'she whispered' in unit['text'] for unit in new['utterances'])
@pytest.mark.parametrize('continues_ride',[True,False])
def test_a_playful_ride_ends_with_the_witnessed_carrier_and_rider(continues_ride):
    protest = 'Why are you putting me down?' if continues_ride else 'Where are the others?'
    passages = [
        'Lina, meanwhile, was eating it up. She waved cheerfully. “Hello!” she called to the crowd. '
        '“I won and claimed him as my loyal mount!”',
        'Dane grabbed her by the leg and was now dangling her upside down in front of him. He gave her a dry look.',
        '“Don’t push it.”',
        f'She nodded slowly. “{protest}”',
        '“You have lost your riding privileges.”',
        '“…Drat.”',
    ]
    document = Document('The walk','text','witnessed-ride',
                        [Block(str(i),source,{}) for i,source in enumerate(passages)])
    roles = {name.casefold():{'label':name} for name in ('Dane','Lina')}
    reading = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-480')
    replies = [row for row in reading['full_cast']['quotation_fragments'] if int(row['parts'][0]['block'])>=2]
    assert len(replies)==4
    if continues_ride:
        assert [row['speaker'] for row in replies]==['dane','lina','dane','lina']
        assert all(row['attribution_witness']['kind']=='exchange' for row in replies)
    else:
        assert all(not row.get('attribution_witness') for row in replies)


@pytest.mark.parametrize('subject',['penguins','dolphins'])
def test_reacting_to_a_topic_preserves_the_quoted_word_in_narration(subject):
    document = Document('The harbor','text','heard-topic',[
        Block('conversation','“We’re sailing south,” said Sana. “Perhaps we’ll see penguins?”',{}),
        Block('reaction','Leo had zoned out up until then; he was too busy staring at the boat. '
              'Then he heard the word ‘penguin,’ gasped, and instantly snapped back. '
              f'“I love {subject}!”',{}),
    ])
    roles = {name.casefold():{'label':name} for name in ('Sana','Leo')}
    reading = plan(document,{'full_cast':{'roles':roles}},rule_revision='faithful-480')
    mention,reaction = [row for row in reading['full_cast']['quotation_fragments']
                        if row['parts'][0]['block']=='reaction']
    assert mention['narrative_use']['kind']=='mention' and mention['speaker'] is None
    if subject=='penguins':
        assert reaction['speaker']=='leo' and reaction['attribution_witness']['kind']=='exchange'
    else:
        assert not reaction.get('attribution_witness')


@pytest.mark.parametrize('reacts', ['Niko', 'Lea'])
def test_observer_reacts_to_the_named_demonstrators_new_mirage(reacts):
    doc = Document('The practice field', 'epub', 'observer-of-a-mirage', [
        Block('overview', '“Looks like an image,” said Lea. “This one’s a field mirage.”', {}),
        Block('question', '“What’s the difference?” said Niko.', {}),
        Block('example', '“I can keep it in place much longer,” she said. “It will cover the entire field.”', {}),
        Block('reaction', f'{reacts} blinked. “Neat.”', {}),
        Block('limits', '“And you can’t break out of this by striking it,” said Lea. “You must walk past the boundary.”', {}),
    ])
    cast = plan(doc, {'full_cast': True}, rule_revision='faithful-481')['full_cast']
    quote, = (q for q in cast['quotation_fragments'] if q['parts'][0]['block'] == 'reaction')
    roles = {r['id']: r['label'] for r in cast['roles']}
    proof = quote.get('attribution_witness', {}).get('parts', ())
    assert any(part['block'] == 'overview' for part in proof) == (reacts == 'Niko')
    if reacts == 'Niko':
        assert roles[quote['speaker']] == 'Niko'


@pytest.mark.parametrize('addressed', ['Edda', 'Pia'])
def test_news_question_is_answered_by_the_addressed_speaker_after_an_interruption(addressed):
    doc = Document('The guest room', 'epub', 'news-after-an-interruption', [
        Block('named_guest', '“I thought so,” said Edda.', {}),
        Block('opening', f'“Anyway,” said Rion, looking up. “I am glad you made it. {addressed}?”', {}),
        Block('reaction', 'Edda flinched.', {}),
        Block('question', '“Any news since I’ve been gone?”', {}),
        Block('news', 'It took Edda a moment to collect herself. She took a deep breath. Her face was flushed. '
              '“Uh,” she said, which was a word she usually never said. '
              '“Well. I’ve been hearing several stories about the old tower.”', {}),
        Block('interrupts', '“They’re probably true,” said Pia.', {}),
        Block('continues', '“Yes, well. In the past few hours several villages have contacted us about it.”', {}),
    ])
    cast = plan(doc, {'full_cast': True}, rule_revision='faithful-482')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    observed = [(q['parts'][0]['block'],roles[q['speaker']]) for q in cast['quotation_fragments']
                if q['parts'][0]['block'] in {'question','news','continues'}
                and any(p['block'] == 'interrupts' for p in q.get('attribution_witness', {}).get('parts', ()))]
    assert observed == ([('question','Rion'),('news','Edda'),('news','Edda'),('continues','Edda')]
                        if addressed == 'Edda' else [])


@pytest.mark.parametrize('realizes', ['Kian', 'Mal'])
def test_the_named_reactor_owns_his_grunt_when_the_narration_confirms_it(realizes):
    book = Document('The other field', 'epub', 'grounded-reaction-noise', [
        Block('first', '“What happened?” said Kian.', {}),
        Block('second', '“Look at the field,” said Mal.', {}),
        Block('reacts', 'Then Kian’s face changed. “HRNGG!”', {}),
        Block('cause', 'Because Mal gave up trying to move him.', {}),
        Block('later', f'{realizes} found out that his magic could not reach his soul.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-483')['full_cast']
    quote, = (q for q in cast['quotation_fragments'] if q['parts'][0]['block'] == 'reacts')
    proof = quote.get('attribution_witness', {}).get('parts', ())
    assert any(part['block'] == 'later' for part in proof) == (realizes == 'Kian')
    if realizes == 'Kian':
        assert next(r['label'] for r in cast['roles'] if r['id'] == quote['speaker']) == 'Kian'
@pytest.mark.parametrize('trailing_presenter', ['Nolan','Ivo'])
def test_broadcast_replies_follow_the_same_two_presenters(trailing_presenter):
    texts = [
        '“How?!” said Nolan.',
        'Mara gasped.',
        '“Look—over his shoulder!” she cried. “It’s the chain!”',
        'The chain took the weight and held. Where it protected, Dane was only bruised.',
        f'“He planned that too?!” {trailing_presenter} looked ready to yank out his hair.',
    ]
    doc = Document('The arena','text','witnessed-broadcast-reaction',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{name.casefold():{'label':name} for name in ('Nolan','Mara','Ivo','Dane')}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-483','faithful-484')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    assert [r['parts'] for r in new] == [r['parts'] for r in old]
    if trailing_presenter == 'Nolan':
        assert [r['speaker'] for r in new] == ['nolan','mara','mara','nolan']
        assert any('she cried' in u['text'] and u['cast']['speaker']=='narrator' for u in after['utterances'])
    else:
        assert new == old


@pytest.mark.parametrize('relationship, first_report, expected', [
    ('daughter', 'Ada', True),
    ('daughter', 'Ada Trent', True),
    ('daughter', 'Dora Trent', False),
    ('friend', 'Ada', False),
])
def test_parental_practice_reply_uses_the_named_participants(relationship, first_report, expected):
    lines = [
        f'"Good," said {first_report}.',
        '"Really?" said Mina. She brightened. "Thank you, Mother."',
        '"As opposed to your last attempts. They were careless."',
        'Mina sagged. "Oh."',
        'Ada paused. "But," she sighed. "There has been a definite improvement."',
        f'"Yes, Mother!" Her {relationship} was smiling again.',
    ]
    doc = Document('The practice room', 'epub', 'parental-practice', [
        Block(str(pos), text, {}) for pos, text in enumerate(lines)
    ])
    roles = {'ada': {'label': 'Ada'}, 'mina': {'label': 'Mina'}}
    if first_report != 'Ada':
        roles['first-report'] = {'label': first_report}
    policy = {'full_cast': {'roles': roles}}
    previous, current = [plan(doc, policy, rule_revision=rule) for rule in ('faithful-484', 'faithful-485')]
    before, after = (entry['full_cast']['quotation_fragments'] for entry in (previous, current))
    assert [quote['parts'] for quote in after] == [quote['parts'] for quote in before]
    with_lead = plan(doc, policy, rule_revision='faithful-490')
    latest = with_lead['full_cast']['quotation_fragments']
    assert [quote['parts'] for quote in latest] == [quote['parts'] for quote in after]
    if expected:
        wanted = {'2': 'ada', '3': 'mina', '5': 'mina'}
        assert {quote['parts'][0]['block']: quote['speaker'] for quote in after
                if quote['parts'][0]['block'] in wanted} == wanted
        assert all(unit['cast']['speaker'] == 'narrator' for unit in current['utterances']
                   if 'sagged' in unit['text'] or 'was smiling' in unit['text'])
        assert [quote['speaker'] for quote in latest if quote['parts'][0]['block'] == '4'] == ['ada', 'ada']
        assert all(unit['cast']['speaker'] == 'narrator' for unit in with_lead['utterances']
                   if 'she sighed' in unit['text'])
    else:
        assert latest == after == before


@pytest.mark.parametrize('subject,expected', [('she', 'mina'), ('he', None)])
def test_a_mixed_quote_retains_its_named_speaker_through_a_matching_interruption(subject, expected):
    text = (
        f'"No!" said Mina too loudly. She flushed. "Someone I know!” She clenched her teeth. '
        f'“Soon I’ll be the one—err—" {subject} flushed and broke off. "… never mind…”'
    )
    doc = Document('The question', 'epub', 'interrupted-reconsideration', [Block('b', text, {})])
    policy = {'full_cast': {'roles': {'mina': {'label': 'Mina'}}}}
    report = plan(doc, policy, rule_revision='faithful-485')
    quotes = report['full_cast']['quotation_fragments']
    assert len(quotes) == 4 and all(quote['mixed_delimiters'] for quote in quotes[2:])
    assert [quote['speaker'] for quote in quotes[2:]] == [expected, expected]
    assert all(unit['cast']['speaker'] == 'narrator' for unit in report['utterances']
               if 'clenched' in unit['text'] or 'broke off' in unit['text'])


@pytest.mark.parametrize('introduced', ['Mira', 'Lea'])
def test_companion_introduction_requires_a_matching_handshake(introduced):
    book = Document('The reception', 'epub', 'companion-greeting', [
        Block('anchor', '“I will join you,” said Mira.', {}),
        Block('listener', '“She will be here,” said Tomas.', {}),
        Block('greeting', '“We meet again,” said Arian. He held out his hand. Tomas shook it.', {}),
        Block('question', '“And this is your partner?”', {}),
        Block('name', f'“{introduced}.”', {}),
        Block('salutation', '“Pleased to meet you, Miss Hale.”', {}),
        Block('decline', 'Arian offered a hand. Mira did not take it.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-486')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    recovered = {q['parts'][0]['block']: roles[q['speaker']] for q in cast['quotation_fragments']
                 if q['parts'][0]['block'] in {'question', 'name', 'salutation'}
                 and any(p['block'] == 'decline' for p in q.get('attribution_witness', {}).get('parts', ()))}
    assert recovered == ({'question': 'Arian', 'name': 'Tomas', 'salutation': 'Arian'}
                         if introduced == 'Mira' else {})


@pytest.mark.parametrize('smiling', ['Arian', 'Tomas'])
def test_shared_intention_needs_the_same_named_speaker_on_either_side(smiling):
    book = Document('The reception', 'epub', 'shared-intention', [
        Block('anchor', '“That is my plan,” said Arian.', {}),
        Block('announcement', '“After the storm…” Arian grimaced. “I will try to cross.”', {}),
        Block('reply', '“I plan to do that too,” said Tomas.', {}),
        Block('encouragement', f'“I look forward to it.” {smiling} smiled. “Be careful out there.”', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-486')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    recovered = [roles[q['speaker']] for q in cast['quotation_fragments']
                 if q['parts'][0]['block'] in {'announcement', 'encouragement'}
                 and {'announcement', 'reply', 'encouragement'} <=
                     {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}]
    assert recovered == (['Arian'] * 3 if smiling == 'Arian' else [])


@pytest.mark.parametrize('turns', ['He', 'She'])
def test_colleague_briefing_carries_the_named_reporter_through_the_handoff(turns):
    book = Document('Riverside', 'epub', 'briefing-handoff', [
        Block('setup', '“I set out early,” said Soren. “I rode for three hours.” '
              'He pointed at the valley. “The town came into view.”', {}),
        Block('continuation', '“The roads seemed clear.”', {}),
        Block('assessment', 'He gestured around them. “That is all I saw.” '
              'He chewed his lips. “The rest I am not sure of.”', {}),
        Block('asks', f'{turns} turned to his colleagues. “You all know?”', {}),
        Block('answers', '“I think so,” said Alma.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-487')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    witnessed = [roles[q['speaker']] for q in cast['quotation_fragments']
                 if q['parts'][0]['block'] in {'assessment', 'asks'}
                 and {'setup', 'assessment', 'answers'} <=
                     {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}]
    assert witnessed == (['Soren', 'Soren'] if turns == 'He' else [])


@pytest.mark.parametrize('laughs', ['Soren', 'Mika'])
def test_briefing_clarification_follows_the_repeated_named_respondent(laughs):
    book = Document('Riverside', 'epub', 'briefing-clarification', [
        Block('resume', '“Again,” said Alma, “the old bridge has been closed.”', {}),
        Block('assessment', 'He shook his head. “A river surge would still reach the other bank.”', {}),
        Block('echo', '“River surge?”', {}),
        Block('explains', 'Soren blinked at him. “When the water backs up, it rushes over the bank.”', {}),
        Block('asks', 'Mika considered this in silence. Finally, he asked, “Are the mills…” '
              'he gestured to them, “…still taking deliveries?”', {}),
        Block('answers', f'{laughs} let out a deep laugh. “Oh, absolutely not! They shut the gates this morning.”', {}),
        Block('anchor', '“I can see the gates,” said Mika.', {}),
        Block('other_anchor', '“The keys are still there,” said Soren.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-487')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    witnessed = {q['parts'][0]['block']: roles[q['speaker']] for q in cast['quotation_fragments']
                 if q['parts'][0]['block'] in {'assessment', 'explains', 'answers'}
                 and {'resume', 'echo', 'answers'} <=
                     {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}}
    assert witnessed == ({'assessment': 'Alma', 'explains': 'Soren', 'answers': 'Soren'}
                         if laughs == 'Soren' else {})
@pytest.mark.parametrize('addresses_companion', [True,False])
def test_manual_label_remains_in_the_named_explorers_spoken_speculation(addresses_companion):
    reaction = 'Dane was happy with how things were going.' if addresses_companion else 'Nora was happy with how things were going.'
    texts = [
        '“A thought,” said Nora. “I wonder what it’s all for. Look…” she pointed at the gate, “It was built.”',
        '“Maybe.”','“Have you thought about it?”','“No.”','They walked in silence.',
        '“There has to be a reason, does there not?”',
        '“Hmm.”',
        '“The evidence is here. This—” she waved around the B-grade manual—“says Mount Hall. Somebody printed it.”',
        f'“Eh.” {reaction}',
        '“You don’t care, do you?” said Nora, looking up at him. “You just want to get out.”',
        'He shrugged. “Pretty much.”','She grinned, punching him playfully. “You big grouch!”',
    ]
    doc = Document('The gate','text','travelling-speculation-witnesses',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{'dane':{'label':'Dane'},'nora':{'label':'Nora'}}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-487','faithful-488')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    assert [r['parts'] for r in new] == [r['parts'] for r in old]
    if addresses_companion:
        assert [r['speaker'] for r in new if r['parts'][0]['block']=='7'] == ['nora','nora']
        assert [r['speaker'] for r in new if r['parts'][0]['block'] in {'6','8','10'}] == ['dane'] * 3
        assert any('she waved around' in u['text'] and u['cast']['speaker']=='narrator' for u in after['utterances'])
    else:
        assert new == old
@pytest.mark.parametrize('speaker', ['Dane', 'Ivo'])
def test_brief_approval_uses_a_named_speaker_distinct_from_the_reporter(speaker):
    texts = [
        '“The coastal campaign goes well,” whispered Ivo. He giggled. “Our scouts have returned.”',
        '“Very good.”',
        '“Ah—and by this time, the envoys should have arrived.”',
        f'“Excellent,” said {speaker}. Lina wondered how long they would be waiting.',
    ]
    doc = Document('The meeting','text','brief-field-report-approval',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{name.casefold():{'label':name} for name in ('Ivo','Dane','Lina')}}}
    old,new = [plan(doc,policy,rule_revision=rev)['full_cast']['quotation_fragments']
               for rev in ('faithful-488','faithful-489')]
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if speaker == 'Dane':
        approval, = [q for q in new if q['parts'][0]['block']=='1']
        assert approval['speaker']=='dane'
        witness, = [p for p in approval['attribution_witness']['parts'] if p['block']=='3']
        assert texts[3][witness['start']:witness['end']].strip() == '“Excellent,” said Dane.'
    else:
        assert new == old


def test_cover_agreement_owns_the_speaker_before_the_other_persons_order():
    texts = [
        '“What’s the plan?” said Lina.',
        '“It’s only Level 12,” said Dane.',
        '“Yeah, and?”','“Let me try it on my own. Don’t interfere.”',
        'She looked at him like he was stupid. “You’re stupid,” she said.',
        '“I know.” He shrugged. “Let me be stupid once in a while.”',
        '“…Fine,” she sighed. “But if you’re about to sink, I will pull you out.”',
        'He nodded. “Drop the cover.”','Then he waded straight in.',
    ]
    doc = Document('The river','text','witnessed-cover-agreement',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{'dane':{'label':'Dane'},'lina':{'label':'Lina'}}}}
    result = plan(doc,policy,rule_revision='faithful-489')
    quotes = result['full_cast']['quotation_fragments']
    assert [q['speaker'] for q in quotes if q['parts'][0]['block'] in {'2','4','6','7'}] == [
        'lina','lina','lina','lina','dane']
    assert any('she sighed' in u['text'] and u['cast']['speaker']=='narrator' for u in result['utterances'])


@pytest.mark.parametrize('requester', ['Leo', 'Mira'])
def test_the_named_instructor_answers_a_trainees_permission_request(requester):
    lines = [
        f'“Sir!” {requester} piped up, bright-eyed. “Could you let us handle it? It would help us learn, sir!”',
        'Mira thought about it. Then shrugged. “Sure.”',
        'They picked up their practice swords.',
    ]
    doc = Document('The yard', 'epub', 'training-permission', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    recipe = {'roles': {'leo': {'label': 'Leo'}, 'mira': {'label': 'Mira'}}}
    previous, current = [plan(doc, {'full_cast': recipe}, rule_revision=rule)
                         for rule in ('faithful-490', 'faithful-491')]
    before, after = (value['full_cast']['quotation_fragments'] for value in (previous, current))
    assert [quote['parts'] for quote in before] == [quote['parts'] for quote in after]
    if requester == 'Leo':
        assert [quote['speaker'] for quote in after if quote['parts'][0]['block'] == '1'] == ['mira']
        assert all(unit['cast']['speaker'] == 'narrator' for unit in current['utterances']
                   if 'Then shrugged' in unit['text'])
    else:
        assert before == after
    reviewed = plan(doc, {'full_cast': recipe}, rule_revision='faithful-492')
    replies = reviewed['full_cast']['quotation_fragments']
    assert [quote['parts'] for quote in replies] == [quote['parts'] for quote in after]
    if requester == 'Leo':
        assert [quote['speaker'] for quote in replies] == ['leo', 'leo', 'mira']
        assert any('piped up' in unit['text'] and unit['cast']['speaker'] == 'narrator'
                   for unit in reviewed['utterances'])
    else:
        assert replies == after


def test_a_captain_description_requires_one_role_in_the_current_scene():
    from types import SimpleNamespace
    from audiobook.dialogue_ship import local_captain

    sequence = SimpleNamespace(roles={
        'earlier': {'label': 'the captain', 'scope_scene': 3},
        'current': {'label': 'the captain', 'scope_scene': 4},
        'named': {'label': 'Captain Lee'},
    })
    assert local_captain(sequence, 4) == 'current'
    assert local_captain(sequence, 5) is None
    sequence.roles['another'] = {'label': 'the captain', 'scope_scene': 4}
    assert local_captain(sequence, 4) is None

def test_the_instructor_owns_the_first_order_when_the_trainees_acknowledge():
    lines = [
        'Pavel wasn’t a very talkative person himself. That made the greeting rather awkward. He just grunted. “Right. Let’s get started.”',
        'They all nodded quickly. “Yes sir!”',
    ]
    doc = Document('Practice', 'epub', 'opening-training-order', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    recipe = {'roles': {'pavel': {'label': 'Pavel'}}}
    result = plan(doc, {'full_cast': recipe}, rule_revision='faithful-491')
    quotes = result['full_cast']['quotation_fragments']
    assert [quote['speaker'] for quote in quotes] == ['pavel', None]
    assert all(unit['cast']['speaker'] == 'narrator' for unit in result['utterances']
               if 'He just grunted' in unit['text'])


@pytest.mark.parametrize('actor', ['The captain', 'The navigator'])
def test_the_attached_ship_acknowledgment_needs_a_witnessed_captain(actor):
    lines = [
        'Ravi studied the waves.',
        '“Back the boat up,” he called to the captain.',
        '“Of course, sir!”',
        'The boat moved astern.',
        '“Is this enough?”',
        '“Keep going until I say stop!”',
        f'{actor} nodded, slowly. “Uh. Right away, sir!”',
    ]
    doc = Document('Sea trial', 'epub', 'witnessed-ship-ack', [
        Block(str(pos), text, {}) for pos, text in enumerate(lines)
    ], metadata={'authored_speakers': [
        {'id': 'captain', 'label': 'the captain', 'scope_scene': 1, 'voice': None},
    ]})
    roles = {'ravi': {'label': 'Ravi'}}
    previous, current = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                         for rule in ('faithful-491', 'faithful-492')]
    before, after = (value['full_cast']['quotation_fragments'] for value in (previous, current))
    assert [quote['parts'] for quote in before] == [quote['parts'] for quote in after]
    if actor == 'The captain':
        assert after[-1]['speaker'] == 'captain'
        assert after[-1]['basis'] == 'verified_cast_report'
        assert any('nodded' in unit['text'] and unit['cast']['speaker'] == 'narrator'
                   for unit in current['utterances'])
        assert after[:-1] == before[:-1]
    else:
        assert after == before


@pytest.mark.parametrize('repeats', ['Lina', 'Marta'])
def test_fan_greeting_and_questions_require_a_confirmed_self_introduction(repeats):
    book = Document('The morning walk', 'epub', 'fan-introduction', [
        Block('listener', '“I want to be on my way,” said Rowan.', {}),
        Block('call', 'Then—“Psst! Captain?” Rowan turned to see a young woman waving at him.', {}),
        Block('greeting', '“Hi,” she said. Her voice cracked. She cleared her throat and tried again. '
              '“I’m Lina—I’m a fan!”', {}),
        Block('reply', '“You are?” Rowan found it surprising to be meeting someone like this.', {}),
        Block('confirms', f'“I saw you last spring!” gushed {repeats}. “I was at the pier.”', {}),
        Block('acknowledges', '“Ah.”', {}),
        Block('asks', 'Lina swallowed. “Can I ask what you plan to do next?”', {}),
        Block('plan', '“I will swim the channel today.”', {}),
        Block('surprise', f'“Today?” gasped {repeats}. “You’re going to swim that far?”', {}),
        Block('yes', '“If I can.”', {}),
        Block('permission', 'Lina brightened. “Can I tell my friends? They would love to watch!”', {}),
        Block('end', 'Rowan nodded. Lina hurried off down the hill. The details came in quickly.', {}),
        Block('name', '“I will see you later,” said Lina.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-493')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    witnessed = [roles[q['speaker']] for q in cast['quotation_fragments']
                 if q['parts'][0]['block'] in {'call', 'greeting', 'asks', 'permission'}
                 and {'confirms', 'end'} & {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}]
    assert witnessed == (['Lina'] * 5 if repeats == 'Lina' else [])


@pytest.mark.parametrize('hands_over', ['Selim', 'Oren'])
def test_assessment_offer_keeps_the_named_visitor_and_candidate_roles(hands_over):
    book = Document('The challenge', 'epub', 'named-assessment-roles', [
        Block('anchors', '“You did well,” said Selim. “I tried,” said Oren.', {}),
        Block('previous', 'Selim held up his hands. “Your other cousin did well too, Oren.”', {}),
        Block('relation', 'He paused, then gave Oren a brief glance. “You are related, aren’t you?”', {}),
        Block('reply', 'Oren stiffened. “Cousin,” he said.', {}),
        Block('offer', '“How would you like to know how you compare?”', {}),
        Block('consent', 'Oren knew he was being baited. Even so—“Fine.”', {}),
        Block('handoff', f'“Excellent!” {hands_over} handed him the testing tablet.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-493')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    observed = {q['parts'][0]['block']: roles[q['speaker']] for q in cast['quotation_fragments']
                if q['parts'][0]['block'] in {'relation', 'consent'}
                and {'previous', 'handoff'} <=
                    {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}}
    assert observed == ({'relation': 'Selim', 'consent': 'Oren'} if hands_over == 'Selim' else {})


@pytest.mark.parametrize('looks_at', ['Oren', 'Fen'])
def test_assessment_count_assigns_the_answer_and_the_assessor_reaction(looks_at):
    book = Document('The challenge', 'epub', 'named-assessment-count', [
        Block('anchors', '“Very well,” said Oren. “I will wait here,” said Fen.', {}),
        Block('opening', '“Huh,” said Selim. “I wasn’t expecting that.”', {}),
        Block('question', 'He gave Oren a curious look. “How many awards do you have again?”', {}),
        Block('answer', 'Oren wasn’t even sure. “Eight?”', {}),
        Block('reaction', f'“Oh!” There was a new light in his eyes as he looked at {looks_at} again. '
              '“Well, well. I always knew you were gifted.”', {}),
        Block('pause', '“Right.”', {}),
        Block('resume', 'Selim rubbed his hands. “I have something further to offer.”', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-493')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    observed = {q['parts'][0]['block']: roles[q['speaker']] for q in cast['quotation_fragments']
                if q['parts'][0]['block'] in {'answer', 'reaction'}
                and {'opening', 'resume'} <=
                    {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}}
    assert observed == ({'answer': 'Oren', 'reaction': 'Selim'} if looks_at == 'Oren' else {})


@pytest.mark.parametrize('sighs', ['Dara', 'Omar'])
def test_family_news_uses_the_named_recipient_of_the_message(sighs):
    book = Document('Across the valley', 'epub', 'family-update-over-a-device', [
        Block('message', 'Dara frowned. She raised her speaking crystal to her ear. She listened for a while.', {}),
        Block('prompt', '“What now?”', {}),
        Block('introduces', '“You know that little sister I told you about?”', {}),
        Block('acknowledgment', '“Yes?”', {}),
        Block('update', f'“She just broke through.” {sighs} sighed. “It took her long enough!”', {}),
        Block('reaction', '“Good,” said Omar. “Does she remind you of yourself?”', {}),
        Block('comparison', 'Dara tilted her head. There was warmth in her eyes. “She’s a lot like me.”', {}),
        Block('anchor', '“I will write to her,” said Dara.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-493')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    witnessed = [roles[q['speaker']] for q in cast['quotation_fragments']
                 if q['parts'][0]['block'] in {'introduces', 'update', 'comparison'}
                 and {'message', 'reaction', 'comparison'} <=
                     {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}]
    assert witnessed == (['Dara'] * 3 if sighs == 'Dara' else [])


@pytest.mark.parametrize('considers', ['Dara', 'Omar'])
def test_timing_questions_use_the_named_customer_and_the_attendant_activation(considers):
    book = Document('A short visit', 'epub', 'attendant-run-timing', [
        Block('arrival', '“It costs three coins,” said the operator.', {}),
        Block('duration', '“How long does a run take?” he said.', {}),
        Block('answers', '“For most people, two hours.”', {}),
        Block('schedule', f'{considers} didn’t have that long. The meeting was at midday.', {}),
        Block('requests', '“Can I cut a run short?”', {}),
        Block('surprise', 'The operator blinked, surprised. “Yes, I suppose.”', {}),
        Block('warns', '“That will leave time unused.”', {}),
        Block('accepts', '“That’s fine,” said Dara, nodding.', {}),
        Block('sets', '“Very well,” said the operator. “Did you have a time limit in mind?”', {}),
        Block('limit', '“Pull me out after half an hour.”', {}),
        Block('starts', '“Understood. I’ll start the run now.”', {}),
        Block('device', 'A rod appeared in her gloved hands. She closed her eyes and held it out.', {}),
        Block('anchor', '“I will catch up later,” said Omar.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-493')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    witnessed = {q['parts'][0]['block']: roles[q['speaker']] for q in cast['quotation_fragments']
                 if q['parts'][0]['block'] in {'duration', 'requests', 'starts'}
                 and {'schedule', 'sets', 'device'} <=
                     {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}}
    assert witnessed == ({'duration': 'Dara', 'requests': 'Dara', 'starts': 'the operator'}
                         if considers == 'Dara' else {})


@pytest.mark.parametrize('release', ['loosed his loaded arrow', 'examined his loaded arrow'])
def test_unmarked_skill_title_needs_a_witnessed_release_and_immediate_effect(release):
    book = Document('The watchtower', 'epub', 'unmarked-released-skill', [
        Block('voice', '“I only have one arrow,” said Fen.', {}),
        Block('notice', 'Skill evolved!', {}),
        Block('skill', 'Wind Dart [Rare] -> Air Bolt [Epic]', {}),
        Block('footing', 'Fen stomped. He got his feet under him.', {}),
        Block('act', f'Then he {release}.', {}),
        Block('invocation', 'Air Bolt!', {}),
        Block('effect', "He wasn't ready for how bright the sky would get. It took his breath away.", {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-494')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    witnessed = [roles[q['speaker']] for q in cast['quotation_fragments']
                 if q['parts'][0]['block'] == 'invocation'
                 and {'notice', 'footing', 'act', 'effect'} <=
                     {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}]
    assert witnessed == (['Fen'] if release.startswith('loosed') else [])


@pytest.mark.parametrize('italic', [True, False])
def test_marked_comparison_reaction_before_speech_uses_existing_dialogue_partners(italic):
    thought = 'I’m like a what now?'
    text = thought + ' “I don’t need your help.”'
    inline = [{'kind': 'font_style', 'style': 'italic', 'source_start': 0,
               'source_end': len(thought), 'source': thought}] if italic else []
    book = Document('On the road', 'epub', 'marked-thought-before-dialogue', [
        Block('question', '“Why are you following me?” asked Dana.', {}),
        Block('comparison', '“It’s obvious,” said Cora. “You’re like a beacon to us.”', {}),
        Block('reaction', text, {'inline_semantics': inline}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-494')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    recovered = [q for q in cast['quotation_fragments'] if q['parts'][0]['block'] == 'reaction'
                 and q.get('quoted') is False]
    assert [(roles[q['speaker']], q['parts'][0]['start'], q['parts'][0]['end']) for q in recovered] == (
        [('Dana', 0, len(thought))] if italic else [])
    spoken, = [q for q in cast['quotation_fragments']
               if q['parts'][0]['block'] == 'reaction' and q.get('quoted', True)]
    assert spoken['parts'][0]['start'] == len(thought) + 1


@pytest.mark.parametrize('greets', ['Idris', 'Moran'])
def test_remembered_deckhand_greeting_returns_to_the_named_person(greets):
    book = Document('After landing', 'epub', 'remembered-deckhand', [
        Block('arrival', 'When Lysa came into a room, everyone paid attention.', {}),
        Block('recollection', 'He had seen some of the officers turn quiet at the sight of her.', {}),
        Block('attention', 'Idris blushed. Why would she pay attention to someone like him?', {}),
        Block('greeting', f'He was wearing his favorite linen shirt. He had just pulled at the collar '
              f'when she stopped and said, “{greets}! It’s good to see you again.” '
              'She gave him a warm smile. “You really like that shirt!”', {}),
        Block('stammers', 'He stammered.', {}),
        Block('realizes', 'She remembered him!', {}),
        Block('relief', 'He hoped that meant she liked him.', {}),
        Block('relationship', 'As she walked away, he thought better of it. Everyone knew Lysa was with Marlow.', {}),
        Block('anchor', '“It is time to go,” said Lysa.', {}),
        Block('partner', '“I am ready,” said Marlow.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-495')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    observed = [roles[q['speaker']] for q in cast['quotation_fragments']
                if q['parts'][0]['block'] == 'greeting'
                and {'arrival', 'relationship'} <=
                    {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}]
    assert observed == (['Lysa', 'Lysa'] if greets == 'Idris' else [])


@pytest.mark.parametrize('title', ['Steel Sparrow', 'Golden Eagle'])
def test_departure_order_uses_the_witnessed_title_and_named_partner(title):
    book = Document('After landing', 'epub', 'named-partner-in-departure', [
        Block('together', 'Galen and Dana just looked right together, side by side.', {}),
        Block('cabin', 'He saw Dana coming out of the Steel Sparrow’s room. Then she was on Galen Reed’s arm.', {}),
        Block('watching', 'The deckhand turned away.', {}),
        Block('waiting', 'The boat was still.', {}),
        Block('later', 'Later—', {}),
        Block('order', f'“Stay here,” the {title} said to Captain Vale. “We’ll be back soon.”', {}),
        Block('response', 'The Captain snapped to attention—“Yes, sir!”', {}),
        Block('names', '“It will take only a moment,” said Galen.', {}),
        Block('partner', '“I have what I need,” said Dana.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-495')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    observed = [roles[q['speaker']] for q in cast['quotation_fragments']
                if q['parts'][0]['block'] == 'order'
                and {'together', 'cabin', 'response'} <=
                    {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}]
    assert observed == (['Galen', 'Galen'] if title == 'Steel Sparrow' else [])


@pytest.mark.parametrize('first_member', ['Lena Dale', 'Mara Dove'])
def test_beacon_menu_dialogue_stays_with_the_named_claimant(first_member):
    book = Document('After the claim', 'epub', 'claimant-reading-a-beacon', [
        Block('nomination', 'Lena frowned at it. “We need a name. For our faction, what would fit?”', {}),
        Block('chooses', '“Okay, fine,” she said. “Lanterns will do.”', {}),
        Block('before', 'Then—', {}),
        Block('claimed', 'Safe Zone claimed!', {}),
        Block('faction', 'Faction: Lanterns', {}),
        Block('members', 'Members:', {}),
        Block('roster', first_member, {}),
        Block('menu', 'A menu popped up before her:', {}),
        Block('heading', 'Safe Zone F tier', {}),
        Block('upgrade', 'Upgrade', {}),
        Block('shop', 'Shop', {}),
        Block('map', 'Map', {}),
        Block('trade', 'Trade in', {}),
        Block('reads', 'She scratched her head. “It’s giving me a menu,” she said. “Hold on.”', {}),
        Block('selects', 'She tried ‘Upgrade.’', {}),
        Block('details', 'Would you like to upgrade this safe zone?', {}),
        Block('consideration', 'It would cost too much.', {}),
        Block('questions', 'She went to the next. “There’s a shop here,” she muttered. “Can you all see this?”', {}),
        Block('reaction', 'They squinted at the Beacon, then let out gasps of surprise.', {}),
        Block('anchor', '“I will show you,” said Lena.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-495')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    seen = [roles[q['speaker']] for q in cast['quotation_fragments']
            if q['parts'][0]['block'] in {'reads', 'questions'}
            and {'nomination', 'menu', 'reaction'} <=
                {part['block'] for part in q.get('attribution_witness', {}).get('parts', ())}]
    assert seen == (['Lena'] * 4 if first_member == 'Lena Dale' else [])


@pytest.mark.parametrize('repeats', ['Sparks', 'Scout'])
def test_nickname_rejoinder_keeps_the_two_named_speakers(repeats):
    book = Document('The shed', 'epub', 'witnessed-nickname-correction', [
        Block('anchors', '“I will wait,” said Niko. “Just a moment,” said Oren.', {}),
        Block('voice', 'It was Niko. He leaned forward to see them.', {}),
        Block('warns', '“Wait,” he growled. Then came closer. “Sparks, I’m talking to you!”', {}),
        Block('demands', 'Oren took a step, and he saw a flash of uncertainty in Niko’s eyes. '
              'Still, he put up a brave face. “Untie me right now!” '
              'He glanced at the door. “I swear—”', {}),
        Block('response', 'Oren put down the loose rope.', {}),
        Block('kneels', 'Niko breathed out. Then Oren knelt beside the crate.', {}),
        Block('rejoinder', f'“Don’t call me {repeats},” he said quietly.', {}),
        Block('nods', 'Niko nodded.', {}),
    ])
    cast = plan(book, {'full_cast': True}, rule_revision='faithful-495')['full_cast']
    roles = {row['id']: row['label'] for row in cast['roles']}
    tagged = [roles[q['speaker']] for q in cast['quotation_fragments']
              if q['parts'][0]['block'] in {'warns', 'demands', 'rejoinder'}
              and {'voice', 'kneels', 'nods'} <=
                  {p['block'] for p in q.get('attribution_witness', {}).get('parts', ())}]
    assert tagged == (['Niko', 'Niko', 'Niko', 'Oren'] if repeats == 'Sparks' else [])


@pytest.mark.parametrize('echo', ['Lina', 'Iris'])
def test_auction_bid_needs_matching_voice_witness(echo):
    document = Document('Sale', 'epub', 'auction-bid-witness', [
        Block('bid', 'Then Lina chimed in. “80 coins!” she called clearly.', {}),
        Block('audience', 'The crowd could hear their bids, Ravi noticed.', {}),
        Block('echo', f'{echo}’s voice rang across the room.', {}),
    ])
    cast = {'roles': {name.casefold(): {'label': name} for name in ('Ravi', 'Iris', 'Lina')}}
    old, current = [plan(document, {'full_cast': cast}, rule_revision=rule)
                    for rule in ('faithful-495', 'faithful-496')]
    before, after = [item['full_cast']['quotation_fragments'] for item in (old, current)]
    assert [row['parts'] for row in before] == [row['parts'] for row in after]
    if echo == 'Lina':
        assert after[0]['speaker'] == 'lina' and after[0]['basis'] == 'verified_cast_report'
        witness = after[0]['attribution_witness']['parts']
        assert [part['block'] for part in witness] == ['bid', 'audience', 'echo']
        assert any('Ravi noticed' in row['text'] and row['cast']['speaker'] == 'narrator'
                   for row in current['utterances'])
    else:
        assert after == before


@pytest.mark.parametrize('reporter', ['Marek', 'Ravi'])
def test_auction_host_opens_the_first_item_with_matching_reports(reporter):
    document = Document('Sale', 'epub', 'first-item-witness', [
        Block('set', '“Look at this two-item set!” boomed Marek.', {}),
        Block('spectator', 'Ravi watched the crowd crane its neck.', {}),
        Block('opening', '“First up…”', {}),
        Block('item', 'A red jewel materialized above the podium.', {}),
        Block('appearance', 'The cut stone caught light.', {}),
        Block('resumed', f'“A rare garnet!” cried {reporter}. “It glows in the dark.”', {}),
    ])
    cast = {'roles': {name.casefold(): {'label': name} for name in ('Ravi', 'Marek')}}
    old, current = [plan(document, {'full_cast': cast}, rule_revision=rule)
                    for rule in ('faithful-495', 'faithful-496')]
    before, after = [item['full_cast']['quotation_fragments'] for item in (old, current)]
    assert [row['parts'] for row in before] == [row['parts'] for row in after]
    if reporter == 'Marek':
        opening, = [row for row in after if row['parts'][0]['block'] == 'opening']
        assert opening['speaker'] == 'marek' and opening['basis'] == 'verified_cast_report'
        assert any('red jewel' in row['text'] and row['cast']['speaker'] == 'narrator'
                   for row in current['utterances'])
    else:
        assert after == before



@pytest.mark.parametrize('listener', ['Lina', 'Dane'])
def test_reassuring_speaker_and_worried_listener_are_bound_by_their_introductions(listener):
    lines = [
        'She looked like she was about to cry. “Hey, hey,” he said, crouching. “You’re safe now.”',
        'She wiped at her eyes. “Really?”',
        '“Really,” he assured her. “My name is Dane. I promise.”',
        'She seemed to calm down.',
        '“What is your name?”',
        f'“{listener},” she said.',
    ]
    doc = Document('The cellar', 'epub', 'reassurance-before-introductions', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {'dane': {'label': 'Dane'}, 'lina': {'label': 'Lina'}}}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-491', 'faithful-497')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if listener == 'Lina':
        restored = [q for q in new if q['parts'][0]['block'] in {'0', '1'}]
        assert [q['speaker'] for q in restored] == ['dane', 'dane', 'lina']
        assert all(q['attribution_witness']['parts'][-1]['block'] == '5' for q in restored)
        assert all(u['cast']['speaker'] == 'narrator' for u in after['utterances']
                   if 'he said, crouching' in u['text'] or 'She wiped' in u['text'])
    else:
        assert new == old



@pytest.mark.parametrize('addressee', ['Tomas', 'Niko'])
def test_encouragement_identifies_the_commander_and_preserves_the_listeners_hesitation(addressee):
    lines = [
        'He looked over to Tomas, who was pressed against the wall. He had an idea.',
        '“Hey,” he said.',
        '“What?” said Tomas, looking up at him.',
        '“I need you to open it,” he said. He pointed toward the door. “Use the tool I gave you.”',
        '“Um…”',
        f'“{addressee},” said Niko. “I believe in you. You can do this.”',
        'Tomas nodded. “Okay!”',
    ]
    doc = Document('The door', 'epub', 'witnessed-encouraged-command', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {'niko': {'label': 'Niko'}, 'tomas': {'label': 'Tomas'}}}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-491', 'faithful-497')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if addressee == 'Tomas':
        restored = [q for q in new if q['parts'][0]['block'] in {'1', '3', '4'}]
        assert [q['speaker'] for q in restored] == ['niko', 'niko', 'niko', 'tomas']
        assert all(q['attribution_witness']['parts'][-1]['block'] == '6' for q in restored)
        assert all(u['cast']['speaker'] == 'narrator' for u in after['utterances']
                   if 'He pointed toward the door.' in u['text'])
    else:
        assert new == old


@pytest.mark.parametrize('resumes', ['She', 'He'])
def test_auction_purchase_explanation_preserves_an_unrelated_quoted_title(resumes):
    document = Document('The sale', 'epub', 'auction-companion-purchase', [
        Block('offers', "A sash called the 'Winter Banner.' It would be perfect for Mira. "
              'Niko asked if she wanted to bid on it—she shook her head.', {}),
        Block('purchase', '“I’m getting you your wand first,” she said firmly. “We can do without the sash.”', {}),
        Block('clarifies', 'Then she blinked, like she realized what she was saying, and blushed. '
              '“For the expedition,” she added. “We can use it tomorrow.”', {}),
        Block('returns', f'{resumes} went back to bidding.', {}),
    ])
    cast = {'roles': {'mira': {'label': 'Mira'}, 'niko': {'label': 'Niko'}}}
    before, after = [plan(document, {'full_cast': cast}, rule_revision=rule)
                     for rule in ('faithful-497','faithful-498')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before,after))
    assert [q['parts'] for q in old] == [q['parts'] for q in new]
    if resumes == 'She':
        assert [q['speaker'] for q in new if q['parts'][0]['block'] in {'purchase','clarifies'}] == ['mira']*4
        assert [q for q in new if q['parts'][0]['block']=='offers'] == [q for q in old if q['parts'][0]['block']=='offers']
        assert any('she added' in unit['text'] and unit['cast']['speaker']=='narrator'
                   for unit in after['utterances'])
    else:
        assert new == old


@pytest.mark.parametrize('counterbid', ['Dane', 'Ravi'])
def test_auction_bidder_recognition_checks_the_next_named_counterbid(counterbid):
    document = Document('The sale', 'epub', 'auction-bidder-recognition', [
        Block('earlier', '“I won’t bid high,” said Dane. “I’ll watch,” said Ravi.', {}),
        Block('bid', '“50 gold,” said a calm low voice. Ravi looked at a face in the crowd. '
              'He knew who that was. It had to be Dane.', {}),
        Block('remembers', 'Ravi remembered Dane’s interest in the stone.', {}),
        Block('other', '“55,” said another voice.', {}),
        Block('counter', f'“60,” {counterbid} countered.', {}),
    ])
    before, after = [plan(document, {'full_cast': True}, rule_revision=rule)
                     for rule in ('faithful-497','faithful-498')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before,after))
    assert [q['parts'] for q in old] == [q['parts'] for q in new]
    if counterbid == 'Dane':
        roles = {role['id']:role['label'] for role in after['full_cast']['roles']}
        bid, = [quote for quote in new if quote['parts'][0]['block']=='bid']
        assert roles[bid['speaker']]=='Dane'
        assert {part['block'] for part in bid['attribution_witness']['parts']}=={'bid','remembers','other','counter'}
        assert [q for q in new if q['parts'][0]['block']=='other'] == [q for q in old if q['parts'][0]['block']=='other']
    else:
        assert new == old



@pytest.mark.parametrize('recognized', ['Pavel Maron', 'Hans Maron'])
def test_challenger_uses_the_surname_role_when_the_opponent_recognizes_the_entrant(recognized):
    lines = [
        'Oren was loving it; he took a victory lap.',
        '“Who’s next!” He roared. He even beat his chest. “Who’s next? I could beat any fighter alive!”',
        'Several fighters leaned forward.',
        'It turned out someone felt the same way. Because those words had hardly left Oren’s mouth '
        'when an uneasy feeling rose from the other side of the crowd.',
        'The feeling was unmistakable.',
        '“Is that so?” said a deep, measured voice.',
        'A powerful presence washed over the ring.',
        'It silenced the crowd.',
        'A man walked in from the edge of the crowd.',
        'Pavel Maron',
        'Essence Level 99',
        'Signature Title: The Bear',
        'The crowd fell silent.',
        'Pavel leapt—and landed in the ring.',
        'Then he looked at Oren. And spoke.',
        '“I’m next.”',
        '2. The Duel',
        f'“{recognized}!” said Oren. “What a surprise!”',
        'Silence followed.',
        'Maron nodded. He met Oren’s eyes.',
    ]
    doc = Document('The arena', 'epub', 'crowd-challenge-and-recognition', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {
        'oren': {'label': 'Oren'}, 'maron': {'label': 'Maron'},
        'full': {'label': 'Pavel Maron'},
    }}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-494', 'faithful-499')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    assert [q['speaker'] for q in new if q['parts'][0]['block'] == '1'] == ['oren', 'oren']
    response, = [q for q in new if q['parts'][0]['block'] == '5']
    assert response['speaker'] == ('maron' if recognized == 'Pavel Maron' else 'full')
    last_witness = response['attribution_witness']['parts'][-1]['block']
    assert last_witness == ('19' if recognized == 'Pavel Maron' else '15')



@pytest.mark.parametrize('apologizes', ['Lina', 'Felix'])
def test_congratulations_after_a_hug_and_question_from_the_storyteller(apologizes):
    lines = [
        'Felix, meanwhile, gave him a big hug.',
        '“You did it!” He beamed. He was so excited. “You saved the whole town!”',
        'They all sat down.',
        'Felix wanted to know how the fight went, so Pavel told him; Felix gasped the whole time. '
        'Lina, meanwhile, fell off her chair laughing when he said how he ended up tripping Omar. '
        'He frowned at her. “What?”',
        f'“Sorry,” gasped {apologizes}. “You should never change.”',
    ]
    doc = Document('Dinner', 'epub', 'witnessed-celebration', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {
        name.casefold(): {'label': name} for name in ('Felix', 'Lina', 'Omar', 'Pavel')
    }}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-494', 'faithful-499')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    assert [q['speaker'] for q in new if q['parts'][0]['block'] == '1'] == ['felix', 'felix']
    question, = [q for q in new if q['parts'][0]['block'] == '3']
    if apologizes == 'Lina':
        assert question['speaker'] == 'pavel'
        assert question['attribution_witness']['parts'][-1]['block'] == '4'
    else:
        assert question == next(q for q in old if q['parts'][0]['block'] == '3')


@pytest.mark.parametrize('recipient', ['Pavel', 'Dane'])
def test_reported_message_reactions_follow_the_witnessed_listener(recipient):
    lines = [
        'The scout told Pavel that last bit was exaggerated.',
        'Marek winked. “The mayor wants to meet you about the bridge.”',
        '“Really?”',
        '“You still don’t get it.” Marek held up his hands. He started counting them off. '
        '“The mayor, the clerk, and the whole council.”',
        'He chuckled. “Your partner has a message waiting for you. She heard from them first.”',
        '“Ah.” Lena had so much work already. He thought about helping her.',
        f'“Anyway,” said Marek. And he handed {recipient} a sealed envelope. “Here is the letter.”',
    ]
    document = Document('The council', 'epub', 'reported-message-reaction', [
        Block(str(pos), text, {}) for pos, text in enumerate(lines)
    ])
    roles = {name.casefold(): {'label': name} for name in ('Marek','Pavel','Lena','Dane')}
    before, after = [plan(document, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-499','faithful-500')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before,after))
    assert [q['parts'] for q in old] == [q['parts'] for q in new]
    if recipient == 'Pavel':
        assert [q['speaker'] for q in new if q['parts'][0]['block'] in {'2','5'}] == ['pavel','pavel']
        assert any('Lena had so much work' in unit['text'] and unit['cast']['speaker']=='narrator'
                   for unit in after['utterances'])
    else:
        assert new == old



@pytest.mark.parametrize('surname', ['Frost', 'Holt'])
def test_defender_returns_after_rescue_under_the_name_used_by_the_commander(surname):
    lines = [
        '“Fire!” croaked a tired mustached warrior by the door. He was Daren Frost, the Captain of the defense.',
        '“Where are they?” cried an archer.',
        '“Help will be here soon,” said Daren through gritted teeth. “Hold your ground!”',
        '***',
        'Pavel blocked the next blow.',
        'A tired, mustached man in steel armor strode up to them.',
        '“Thank heavens you came, sir!” he croaked. He was stammering a little. “We nearly lost the gate!”',
        'The man gave a trembling smile. “I’m glad to see you here.”',
        'Pavel scratched his head.',
        f'“Thank you for your work, Captain {surname},” said Lina, nodding. “We’ll take it from here.”',
        '“Yes, Commander!” gasped the man. He gave a salute and shuffled away.',
    ]
    doc = Document('The gate', 'epub', 'named-defender-after-rescue', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {
        name.casefold(): {'label': name} for name in ('Daren', 'Lina', 'Pavel')
    }}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-496', 'faithful-501')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    warning, = [q for q in new if q['parts'][0]['block'] == '0']
    assert warning['speaker'] == 'daren'
    restored = [q for q in new if q['parts'][0]['block'] in {'6', '7', '10'}]
    if surname == 'Frost':
        assert [q['speaker'] for q in restored] == ['daren'] * 4
        assert all(q['attribution_witness']['parts'][0]['block'] == '0' for q in restored)
    else:
        assert restored == [q for q in old if q['parts'][0]['block'] in {'6', '7', '10'}]



@pytest.mark.parametrize('actor', ['He adjusted his', 'She adjusted her'])
def test_styled_skill_after_a_witnessed_instruction_requires_the_same_attacker(actor):
    from audiobook.dialogue_self_report import printed_self_reports

    thought = 'My turn.'
    invocation = 'Gale Strike!'
    warning = '“Hold on tight,”'

    def italic(printed):
        return {'inline_semantics': [{'kind': 'font_style', 'style': 'italic',
                                      'source_start': 0, 'source_end': len(printed), 'source': printed}]}

    book = Document('A clash', 'epub', 'style-and-witnessed-attack', [
        Block('notice', 'Class Skill Learned!', {}),
        Block('title', 'Gale Strike (Active) [Rare]', {}),
        Block('warning', f'{thought} {warning} he told Mira.', italic(thought)),
        Block('invocation', invocation, italic(invocation)),
        Block('attack', f'{actor} blades to a wider arc, then spun.', {}),
    ])
    roles = {'ivo': {'label': 'Ivo'}, 'mira': {'label': 'Mira'}}
    scenes = {block.id: 0 for block in book.blocks}
    dialogue = [{'speaker': 'ivo', 'basis': 'explicit_reporting_clause',
                 'parts': [{'block': 'warning', 'start': len(thought) + 1,
                            'end': len(thought) + 1 + len(warning)}]}]
    reports = list(printed_self_reports(
        book, roles, scenes, dialogue, ability_invocations=True, witnessed_skill_invocations=True,
        mixed_thoughts=True, skill_after_companion_instruction=True))
    restored = [(speaker, parts, proof) for _, speaker, parts, _, proof in reports
                if parts[0]['block'] == 'invocation']
    if actor.startswith('He'):
        speaker, parts, proof = restored.pop()
        assert speaker == 'ivo'
        assert parts == [{'block': 'invocation', 'start': 0, 'end': len(invocation)}]
        assert {part['block'] for part in proof} == {'notice', 'title', 'warning', 'invocation', 'attack'}
    assert restored == []


@pytest.mark.parametrize('closing', ['And promptly burst into tears.', 'And carried on walking.'])
def test_emotional_cry_uses_the_named_subject_when_the_report_corroborates_it(closing):
    text = ('It was too much for poor Leo. He experienced a sudden rush of relief—he went “Waah!”. ' + closing)
    doc = Document('A surprise','epub','named-cry-with-tears',[Block('cry',text,{})])
    cast = {'roles':{'leo':{'label':'Leo'}}}
    old,new = [plan(doc,{'full_cast':cast},rule_revision=rule) for rule in ('faithful-501','faithful-502')]
    first,second = (row['full_cast']['quotation_fragments'] for row in (old,new))
    assert [quote['parts'] for quote in first] == [quote['parts'] for quote in second]
    if closing.endswith('tears.'):
        assert [quote['speaker'] for quote in second] == ['leo']
        assert any('burst into tears' in row['text'] and row['cast']['speaker']=='narrator'
                   for row in new['utterances'])
    else:
        assert first == second


@pytest.mark.parametrize('praised', ['Leo','Dane'])
def test_demonstration_cries_and_praise_have_different_source_witnessed_speakers(praised):
    lines = [
        'He managed to close Iris’s door. He found Leo playing outside.',
        'Leo was second to Ravi in the race.',
        '“Look!” he cried. He ran across the yard. Eventually Leo ran into a fence and crashed. “Ow…”',
        'The boy popped up a second later, eyes wide. “So what did you think?”',
        '“Well done.”',
        f'Ravi ruffled his hair. {praised} beamed.',
    ]
    doc = Document('A demonstration','epub','witnessed-companion-demonstration',
                   [Block(str(pos),text,{}) for pos,text in enumerate(lines)])
    cast = {'roles':{name.casefold():{'label':name} for name in ('Leo','Ravi','Dane','Iris')}}
    old,new = [plan(doc,{'full_cast':cast},rule_revision=rule) for rule in ('faithful-501','faithful-502')]
    first,second = (row['full_cast']['quotation_fragments'] for row in (old,new))
    assert [quote['parts'] for quote in first] == [quote['parts'] for quote in second]
    if praised=='Leo':
        assert [quote['speaker'] for quote in second if quote['parts'][0]['block'] in ('2','3','4')] == [
            'leo','leo','leo','ravi',
        ]
        assert any('crashed' in row['text'] and row['cast']['speaker']=='narrator'
                   for row in new['utterances'])
    else:
        assert first == second



@pytest.mark.parametrize('farewell', ['It was an honor meeting you!', 'Hold on, we haven’t finished!'])
def test_praised_visitor_owns_the_thanks_question_and_departure(farewell):
    lines = [
        '“Yes,” said Robin. “How did you—”',
        '“I wish I could’ve seen the match. A spectacular affair!”',
        '“Thank you.”',
        'The fan stared at him. Looking him up and down, wide-eyed.',
        '“Why are you staring?”',
        '“Pardon. Just taking you in, sir!”',
        'Since when was Robin a famous fighter?',
        '“Right. I’m going to leave now.”',
        f'He heard the voice behind him—“{farewell}”',
    ]
    doc = Document('After the match', 'epub', 'witnessed-departure-after-praise', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {'robin': {'label': 'Robin'}}}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-497', 'faithful-503')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if farewell.startswith('It was'):
        restored = [q for q in new if q['parts'][0]['block'] in {'2', '4', '7'}]
        assert [q['speaker'] for q in restored] == ['robin'] * 3
        assert all(q['attribution_witness']['parts'][-1]['block'] == '8' for q in restored)
    else:
        assert new == old



@pytest.mark.parametrize('guide', ['Mira', 'Nora'])
def test_the_named_escort_speaks_until_the_injured_person_greets_the_new_arrival(guide):
    lines = [
        'Then he felt a strong tug on his arm—it turned out to be Mira. “Easy now,” she said, guiding him along. '
        '“Stay with me now. We’re almost there.”',
        'Pavel nodded blearily.',
        'They stumbled toward the inn.',
        f'Then {guide} stopped right in the middle of the road.',
        '“Err,” she said.',
        'Standing there, blocking the way, was a familiar figure. Pavel grinned foolishly. '
        '“Dara,” he slurred. He stumbled toward her.',
    ]
    doc = Document('After the duel', 'epub', 'injured-companion-and-escort', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {
        name.casefold(): {'label': name} for name in ('Mira', 'Nora', 'Pavel', 'Dara')
    }}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-497', 'faithful-503')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if guide == 'Mira':
        assert [q['speaker'] for q in new] == ['mira', 'mira', 'mira', 'pavel']
        assert all(q['attribution_witness']['parts'][-1]['block'] == '5' for q in new
                   if q.get('basis') == 'verified_cast_report')
    else:
        assert new == old



@pytest.mark.parametrize('echo', ['battle spell', 'shield spell'])
def test_learning_explanation_keeps_the_two_speakers_through_their_repeated_question(echo):
    lines = [
        '“I finished it,” Dara said. “And added it to another technique.”',
        'Fen still looked baffled. “Heh?” He said again.',
        '“What?”',
        '“It’s been like half an hour!”',
        'Dara didn’t understand. Then—oh. She could see the confusion. '
        '“No,” she said. “I didn’t learn the whole battle spell at once. I combined the parts.”',
        'It would have sounded strange without the context.',
        'Fen looked more baffled. “Huh?!”',
        '“…”',
        f'“You learned a whole {echo} just now?”',
        'Dara shrugged.',
        'Fen scratched his head. He looked like he was realizing something.',
        '“Yes?” Dara prompted.',
    ]
    doc = Document('Training', 'epub', 'witnessed-explanation-about-learning', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {'dara': {'label': 'Dara'}, 'fen': {'label': 'Fen'}}}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-498', 'faithful-503')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if echo == 'battle spell':
        restored = [q for q in new if q['parts'][0]['block'] in {'3', '4', '6', '8', '11'}]
        assert [q['speaker'] for q in restored] == ['fen', 'dara', 'dara', 'fen', 'fen', 'dara']
        assert all(q['attribution_witness']['parts'][-1]['block'] == '11' for q in restored
                   if q.get('basis') == 'verified_cast_report')
    else:
        assert new == old



@pytest.mark.parametrize('reported_faction', ['Alpine Faction', 'Harbor Faction'])
def test_strangers_responses_require_a_matching_faction_after_the_scene_break(reported_faction):
    lines = [
        '“Stay there!” said Tomas. He raised his axe. “No weapons.”',
        'He looked amused. “No weapons,” he agreed. “I’m not here for a fight.”',
        '“You with the Ember Circle?” said Tomas.',
        'The man blinked. “Right. The cult. No.”',
        '“Then who are you?” whispered Lina.',
        '“I’m from the north. The Alpine Faction. I run a Safe Zone there,” said the man. '
        'He held up his hands. “Do you know the road?”',
        'The two exchanged a look.',
        '“Hey,” said Tomas, sounding faint, “Mira Holt’s trying to summon a demon!”',
        '“Mira Holt?” The man sounded baffled.',
        '“The leader,” said Tomas.',
        'The man weighed the answer.',
        '“They seized the roads,” said Tomas.',
        '“They gave away dangerous tools,” said Lina, fists clenched. “Tools they use to terrorize the rest of us.”',
        '“I see.”',
        '“They came through the gate,” said Tomas.',
        'Tomas finished breathlessly. The man looked skeptical. “…A demon?”',
        '“Yes,” said Tomas.',
        'They fell silent.',
        '“Just please,” begged Lina, “at least pass on the warning.”',
        '***',
        'He took a breath.',
        'There was a lot to take in.',
        'He pictured the road to the north.',
        'He would need to leave soon.',
        f'“Look,” he said gently. “I’ll let the {reported_faction} leaders know.”',
        'He thought it over. “But I can’t get distracted by this right now.”',
        'Just then, a boy burst through the trees. “Incoming!” he screamed. “The road!”',
        'Dara heard a low hum from the other side of the road.',
    ]
    doc = Document('The warning', 'epub', 'stranger-returns-to-the-warning', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {
        name.casefold(): {'label': name} for name in ('Dara', 'Lina', 'Tomas')
    }}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-499', 'faithful-504')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if reported_faction == 'Alpine Faction':
        replies = [q for q in new if q['parts'][0]['block'] in {'1', '3', '8', '13', '15'}]
        assert [q['speaker'] for q in replies] == ['dara'] * 6
        assert [q['speaker'] for q in new if q['parts'][0]['block'] == '12'] == ['lina', 'lina']
        assert all(q['attribution_witness']['parts'][-1]['block'] == '27' for q in replies)
    else:
        assert new == old



@pytest.mark.parametrize('challenger', ['Fen', 'Oren'])
def test_witnessed_duelist_keeps_his_reflection_and_resumption(challenger):
    lines = [
        'Oren grunted. “It wasn’t enough.”',
        'Fen stared. Then shook his head. “Remarkable,” he muttered. He kept staring at Oren, studying him. '
        '“There is something strange about your armor.”',
        'For a while, they just stood there.',
        'Oren could hardly remain upright. Fen was unsteady too.',
        f'“Well then.” {challenger} pursed his lips. “Shall we have one last round?”',
    ]
    doc = Document('The duel', 'epub', 'witnessed-survival-and-resumption', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {'fen': {'label': 'Fen'}, 'oren': {'label': 'Oren'}}}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-500', 'faithful-504')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if challenger == 'Fen':
        reflection = [q for q in new if q['parts'][0]['block'] == '1'][1]
        resumption = [q for q in new if q['parts'][0]['block'] == '4'][0]
        assert [q['speaker'] for q in (reflection, resumption)] == ['fen', 'fen']
        assert {part['block'] for part in reflection['attribution_witness']['parts']} == {
            '0', '1', '2', '3', '4'
        }
    else:
        assert new == old


@pytest.mark.parametrize('seller', ['Miles','Jon'])
def test_a_bargaining_reply_needs_two_matching_reports_from_the_seller(seller):
    doc = Document('The trade', 'epub', 'witnessed-bargaining-reply', [
        Block('income', '“You must earn ten coins a day,” said June.', {}),
        Block('correction', '“Three dozen,” Miles corrected. “Carry on.”', {}),
        Block('question', '“And you’re haggling this hard over a map.”', {}),
        Block('answer', f'“It’s not about the money,” said {seller}.', {}),
    ])
    roles = {name.casefold():{'label':name} for name in ('June','Miles','Jon')}
    first, second = [plan(doc,{'full_cast':{'roles':roles}},rule_revision=rule)
                     for rule in ('faithful-503','faithful-504')]
    old, new = [item['full_cast']['quotation_fragments'] for item in (first,second)]
    assert [quote['parts'] for quote in old] == [quote['parts'] for quote in new]
    if seller=='Miles':
        quote, = [quote for quote in new if quote['parts'][0]['block']=='question']
        assert quote['speaker']=='june' and quote['basis']=='verified_cast_report'
        assert [p['block'] for p in quote['attribution_witness']['parts']]==['income','correction','question','answer']
    else:
        assert new==old


@pytest.mark.parametrize('subject', ['Lina','She'])
def test_a_patient_gives_both_halves_of_the_same_reassurance_to_the_healer(subject):
    lines = [
        f'{subject} raised her shield. And finished it off at last.',
        'The room had gone silent.',
        'Dust clung to the wall.',
        'By the time Dane hurried over to heal her, she was already standing.',
        '“I feel fine,” she assured him. “Great, actually.”',
        'He checked over her body and found a small scrape.',
    ]
    doc = Document('The hall','epub','witnessed-patient-reassurance',[
        Block(str(pos),text,{}) for pos,text in enumerate(lines)
    ])
    roles = {'lina':{'label':'Lina'},'dane':{'label':'Dane'}}
    first, second = [plan(doc,{'full_cast':{'roles':roles}},rule_revision=rule)
                     for rule in ('faithful-503','faithful-504')]
    old, new = [item['full_cast']['quotation_fragments'] for item in (first,second)]
    assert [quote['parts'] for quote in old] == [quote['parts'] for quote in new]
    if subject=='Lina':
        assert [quote['speaker'] for quote in new] == ['lina','lina']
        assert any('she assured him' in line['text'] and line['cast']['speaker']=='narrator'
                   for line in second['utterances'])
    else:
        assert new==old



@pytest.mark.parametrize('corrects', ['Ivan', 'Dara'])
def test_investment_visit_uses_named_correction_and_separate_witness_for_offers(corrects):
    lines = [
        '“I’m well,” said Dara. “I know your work.”',
        '“You do?” said Ivan. “How surprising.”',
        '“You founded that hedge fund.”',
        f'“Venture capital firm,” {corrects} corrected. “But continue.”',
        '“What about your contracts?” said Dara.',
        'Ivan considered the question.',
        'Dara was not convinced. “Now you lead the whole company.”',
        'Ivan shrugged. “What can I say? I learned from the best.”',
        '“Yes,” said Ivan. “This is the entire set.”',
        'He paused. “All I ask is a small share in your future. Nothing more.”',
        'He snapped his fingers, and a gold quill appeared in his hand. “So! What do you say, Lady Dara?”',
        'Dara stared at him.',
        'Ivan sighed. “In case you ever change your mind, you know where to find me.”',
        'He snapped his fingers, and a calling card fell in his open palm. '
        'He winked as he pressed it to Dara’s chest. “Do let me know.”',
    ]
    doc = Document('A visit', 'epub', 'investment-negotiation', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {'dara': {'label': 'Dara'}, 'ivan': {'label': 'Ivan'}}}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-501', 'faithful-505')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    offered = [q for q in new if q['parts'][0]['block'] in {'9', '10', '13'}]
    assert [q['speaker'] for q in offered] == ['ivan', 'ivan', 'ivan']
    asked = [q for q in new if q['parts'][0]['block'] in {'2', '6'}]
    if corrects == 'Ivan':
        assert [q['speaker'] for q in asked] == ['dara', 'dara']
        assert all(q['attribution_witness']['parts'][-1]['block'] == '7' for q in asked)
    else:
        assert asked == [q for q in old if q['parts'][0]['block'] in {'2', '6'}]



@pytest.mark.parametrize('official_address', ['Fen', 'Rolan'])
def test_arena_reactions_use_the_witnesses_and_the_officials_address(official_address):
    lines = [
        'To his side, Cale Park raised a brow. “Didn’t you say you wanted to go home?”',
        '“That’s different.” Rolan paused. Then looked side-eyed at him. “Very funny.”',
        '***',
        'Mira screamed.',
        'Then she tried rushing the stage—she didn’t manage making it past the wards. She stood there pounding on it.',
        '“C’mon, Rolan!” she cried tearfully. “Get up! You can do it.”',
        'Rolan did not get up.',
        '***',
        'Fen shook his head, turned away, and sighed. Frowned at the wards.',
        'Then at the officials manning the stage ringside.',
        '“Why are they still up?” he rumbled.',
        f'“Sir {official_address}—” said one of them. “The readings here say the fight isn’t over.”',
    ]
    doc = Document('The arena', 'epub', 'witnessed-duel-reactions', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {
        name.casefold(): {'label': name} for name in ('Mira', 'Rolan', 'Fen')
    }}}
    before, after = [plan(doc, policy, rule_revision=rule)
                     for rule in ('faithful-501', 'faithful-505')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    assert [q['speaker'] for q in new if q['parts'][0]['block'] == '1'][1] == 'rolan'
    assert [q['speaker'] for q in new if q['parts'][0]['block'] == '5'] == ['mira', 'mira']
    ward_question, = [q for q in new if q['parts'][0]['block'] == '10']
    if official_address == 'Fen':
        assert ward_question['speaker'] == 'fen'
        assert ward_question['attribution_witness']['parts'][-1]['block'] == '11'
    else:
        assert ward_question == next(q for q in old if q['parts'][0]['block'] == '10')


@pytest.mark.parametrize('delivery_actor,preparer', [('she', 'Celia'), ('he', 'Celia'), ('she', 'Daphne')])
def test_auction_briefing_keeps_indirect_report_and_actions_in_narration(delivery_actor, preparer):
    lines = [
        'After supper, Celia went to the merchant hall. She returned with 30 trade tokens.',
        'Rolan wondered how she could gather that much.',
        'She briefed him about the auction.',
        f'They would start at dusk, she said. “Take this,” {delivery_actor} said, and handed him a paper pass.',
        '“The sale is private,” she explained. “Use the pass to enter through the side gate.”',
        'She slipped a leather pouch into his hand.',
        '“One trade token equals three silver pieces. We can use those to bid.”',
        'That sounded like a lot to Rolan.',
        'She nodded, bit her lip. “That should be enough.”',
        f'{preparer} was concerned, but Rolan had seen her prepare for worse.',
    ]
    doc = Document('The briefing', 'epub', 'auction-briefing', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    policy = {'full_cast': {'roles': {name.casefold(): {'label': name}
                                     for name in ('Celia', 'Daphne', 'Rolan')}}}
    old, new = [plan(doc, policy, rule_revision=rule) for rule in ('faithful-505', 'faithful-506')]
    previous, current = (item['full_cast']['quotation_fragments'] for item in (old, new))
    assert len(current) == 5
    assert [q['parts'] for q in current] == [q['parts'] for q in previous]
    if (delivery_actor, preparer) == ('she', 'Celia'):
        assert {q['speaker'] for q in current} == {'celia'}
        assert all(q['attribution_witness']['parts'][0]['block'] == '0' for q in current)
        assert any(unit['text'].startswith('They would start at dusk')
                   and unit['cast']['speaker'] == 'narrator' for unit in new['utterances'])
    else:
        assert current == previous


@pytest.mark.parametrize('brushed_away_tears', ['Mira', 'Kara'])
def test_duel_rescue_follows_the_named_companion_and_wounded_speaker(brushed_away_tears):
    lines = [
        'A gap opened in the smoke. There was Mira, panting heavily, looking down.',
        '“Nooo!” She cried. She cradled Ivo’s head. “Stay with me, Ivo! Please!”',
        'Ivo tried to sit up. Mira held him steady.',
        'Flakes of bark settled on the stones.',
        '“Not… dying,” Ivo croaked. His throat scratched with every word.',
        '“Oh.”',
        '“Will be… fine.”',
        'He pointed at the tree. “You. Stop. The tree. I’ll catch up…”',
        'He groaned, lying back. “First… rest…”',
        f'{brushed_away_tears} wiped away tears, sniffling. “Okay…”',
        '“Counting… on you.”',
        'Mira nodded very quickly. “Okay!”',
        '“Go.”',
        'And Mira jumped up, her hands shaking.',
    ]
    doc = Document('Duel rescue', 'epub', 'duel-rescue', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Ivo', 'Mira', 'Kara')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-501', 'faithful-506')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if brushed_away_tears == 'Kara':
        assert new == old
        return
    expected = {'1': ['mira', 'mira'], '7': ['ivo'], '8': ['ivo'], '9': ['mira'], '12': ['ivo']}
    for block, owners in expected.items():
        rows = [q for q in new if q['parts'][0]['block'] == block]
        assert [q['speaker'] for q in rows] == owners
        assert all(q['attribution_witness']['parts'][0]['block'] == '0' for q in rows)


@pytest.mark.parametrize('witness', ['Ludo', 'Sara'])
def test_duelist_keeps_his_voice_while_the_named_opponent_stays_silent(witness):
    lines = [
        'Ivo sat there, propped up against the wall. He was shivering.',
        'There was a faint gleam in his eyes.',
        '“Remarkable,” he rasped. “You finally got through my defenses.”',
        f'{witness} stayed silent. His boots scraped on the floor.',
        '“All right, then,” said Ivo. His ribs hurt. “Let us finish this.”',
        '***',
        'Ivo shook his head, sighed. A wry grin lifted the side of his mouth. “Well,” he rasped. “You win.”',
        f'{witness} stayed silent.',
        '“I’m proud of you.”',
        'Ludo stood to walk away, pausing only to take his coat.',
        '“What, really?” asked Ivo. “You have nothing to say to me?”',
    ]
    doc = Document('Duel aftermath', 'epub', 'witnessed-duel-aftermath', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Ivo', 'Ludo', 'Sara')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-506', 'faithful-507')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    target = [q for q in new if q['parts'][0]['block'] in {'2', '8'}]
    assert len(target) == 3
    if witness == 'Ludo':
        assert {q['speaker'] for q in target} == {'ivo'}
        assert [q['attribution_witness']['parts'][0]['block'] for q in target] == ['0', '0', '6']
    else:
        before_farewell, = [q for q in old if q['parts'][0]['block'] == '8']
        assert target[-1] == before_farewell
@pytest.mark.parametrize('leader', ['Storm Regent', 'Mountain King'])
def test_expedition_profiles_follow_the_later_credited_reporter(leader):
    lines = [
        'A picture began to play—a silver-haired old man in a raincoat. He was speaking into the camera.',
        'Snow rose off the slopes.',
        '“—On the scene with the Northern Team, ready for their expedition!” he said.',
        'The road ended at a crooked ridge.',
        'The camera panned west.',
        'The first climber waved.',
        '“It’s Amos Vale, World Rank #11!” called the reporter.',
        'The camera turned toward the rest of the team.',
        '“Then there’s Juno Hull, the team’s healer!”',
        'The third climber shouldered a pack.',
        '“Pia Noll, the tracker. She will be leading the search…”',
        'Ahead stood a tall man in black. “World Rank #9, the ranger Edwin Ford! And finally…”',
        'The camera turned to the captain.',
        '“And World Rank #1, Delia Thorn—The Storm Regent, the team’s captain!”',
        '***',
        '“They’re moving onto the third floor now,” said the silver-haired reporter. “They are making good time.”',
        '“They ought to be cautious, Ezra,” said his co-commentator, adjusting her headset. “It gets harder from here.”',
        f'“Certainly. But with the {leader} leading the way, they have a good chance.”',
    ]
    doc = Document('The expedition', 'epub', 'expedition-broadcast', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    before, after = [plan(doc, {'full_cast': True}, rule_revision=rule)
                     for rule in ('faithful-503', 'faithful-507')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if leader != 'Storm Regent':
        assert new == old
        return
    reporter = next(q['speaker'] for q in new if q['parts'][0]['block'] == '15')
    assert reporter and next(role['label'] for role in after['full_cast']['roles'] if role['id'] == reporter) == (
        'the silver-haired reporter')
    profiles = [q for q in new if q['parts'][0]['block'] in {'2', '8', '10', '11', '13'}]
    assert len(profiles) == 5 and all(q['speaker'] == reporter for q in profiles)
    assert all(q['attribution_witness']['parts'][-1]['block'] == '17' for q in profiles)


@pytest.mark.parametrize('surname', ['Baker', 'Bell'])
def test_field_reporter_uses_credited_name_and_camera_partner(surname):
    lines = [
        'Later, noted field reporter Mina Baker, who was covering the harbor cleanup, spotted smoke.',
        'The water looked quiet.',
        'Some gulls circled overhead.',
        'Far out, a bell rang.',
        f'Field Reporter {surname} was there with her camera operator Fred, filming the harbor.',
        'The boats stayed tied up.',
        'Something moved behind the ferry.',
        '“What is that?” muttered reporter Baker. Her jacket fluttered in the wind.',
        'She crossed her arms, frowning. Then she gasped—“Look!”',
        'Smoke lifted above the warehouse.',
        'They climbed down from the quay to get a better view.',
        '“There’s more…” she whispered. “Can you see it?”',
        'She and Fred exchanged a glance. She turned to the camera—“Stay tuned, folks! We’re getting closer.”',
        'They followed the path along the water.',
        '“There!” cried Mina.',
    ]
    doc = Document('Harbor report', 'epub', 'credited-harbor-report', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    before, after = [plan(doc, {'full_cast': True}, rule_revision=rule)
                     for rule in ('faithful-507', 'faithful-508')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if surname != 'Baker':
        assert new == old
        return
    reporter, = [q['speaker'] for q in new if q['parts'][0]['block'] == '14']
    target = [q for q in new if q['parts'][0]['block'] in {'7', '8', '12'}]
    assert len(target) == 3 and {q['speaker'] for q in target} == {reporter}
    assert all(q['attribution_witness']['parts'][0]['block'] == '0' for q in target)


@pytest.mark.parametrize('surname', ['Morel', 'Forest'])
def test_printed_parent_child_relationship_reassigns_only_the_outcry_and_question(surname):
    lines = [
        '“Nooooo!”',
        'The visitors walked out of the hall.',
        '***',
        'A similar sound rang out of a mountain cabin. “Nooooo!”',
        'Anna Morel looked in surprise at her daughter. “What’s wrong with you?”',
        '***',
        f'Elsewhere, he saw Anna bidding her daughter goodbye—Faye {surname} was crying.',
    ]
    roles = {name.casefold(): {'label': name} for name in ('Anna', 'Faye')}
    doc = Document('A family', 'epub', 'witnessed-family-outcry', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-507', 'faithful-508')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if surname != 'Morel':
        assert new == old
        return
    assert new[0] == old[0]
    assert [q['speaker'] for q in new[1:]] == ['faye', 'anna']
    assert all(q['attribution_witness']['parts'][0]['block'] == '6' for q in new[1:])
@pytest.mark.parametrize('shaggy_fighter', ['Hale', 'Rian'])
def test_stronghold_directions_follow_the_earlier_named_guide(shaggy_fighter):
    lines = [
        '“We fled before dawn,” said Hale, a Ranger—he had broken his bow. His burly arms were crossed. “They chased us all night.”',
        f'“We could go back,” said {shaggy_fighter}. He shook his shaggy head. “We ought to help.”',
        '***',
        '“Can someone,” he growled, “please give me directions?”',
        'When he looked at the burly, shaggy Ranger, the boy screamed.',
        '“Yes, sir,” he babbled. “To the mine, sir?”',
        '“Say it.”',
        '“It’s part of the clan’s territory, sir. The entrance is inside the fortress!”',
        'A young woman climbed to her feet.',
        'The wind stirred the grass.',
        'Alon thought for a moment.',
        'He turned back to the boy.',
        '“What level is their leader, this Marek?”',
        '“Thirty-seven,” said the boy. “His daughter is in charge right now.”',
        '“And what level is she?”',
        '“Twenty-eight.”',
        'Alon nodded. “And they’re the strongest?”',
        '“Some of the guards are close,” said the boy.',
    ]
    doc = Document('The stronghold', 'epub', 'named-stronghold-guide', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Alon', 'Hale', 'Rian')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-504', 'faithful-508')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if shaggy_fighter != 'Hale':
        assert new == old
        return
    answers = [q for q in new if q['parts'][0]['block'] in {'5', '7', '15'}]
    assert len(answers) == 4 and all(q['speaker'] == 'hale' for q in answers)
    assert all({part['block'] for part in q['attribution_witness']['parts']} >= {'0', '1', '4'}
               for q in answers)
@pytest.mark.parametrize('listener', ['Nell', 'Rian'])
def test_array_assessment_follows_the_named_speaker_across_an_objection(listener):
    lines = [
        'Galen had been told he could be too severe.',
        'He studied every challenger before a match.',
        'He thought today would end the same way.',
        'He turned back to the Array and studied it in silence. “Hm.”',
        'Then— “I’ve made great strides in my Skills,” he mused. '
        '“I’ve mastered the first stage. She’ll get to the upper floor, but no further.”',
        '“Um,” squeaked Nell. She was rooting for the new champion. “I think you’re wrong!”',
        f'Galen paused, blinked, looked down at {listener}. He gave a little smile. '
        '“Then I’ll be pleasantly surprised.”',
    ]
    doc = Document('The array', 'epub', 'named-array-assessment', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Galen', 'Nell', 'Rian')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-504', 'faithful-508')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if listener != 'Nell':
        assert new == old
        return
    assessment = [q for q in new if q['parts'][0]['block'] in {'3', '4', '6'}]
    assert len(assessment) == 4 and all(q['speaker'] == 'galen' for q in assessment)
    assert all(q['attribution_witness']['parts'][0]['block'] == '0' for q in assessment)
    assert [q for q in new if q['parts'][0]['block'] == '5'] == [q for q in old if q['parts'][0]['block'] == '5']


@pytest.mark.parametrize('observer,following,owner', [
    ('She','The light really was too bright.','mara'),
    ('He','The light really was too bright.','narrator'),
    ('She','The door swung open.','narrator'),
])
def test_recalled_thought_requires_a_grounded_judgment(observer, following, owner):
    cue = ('Mara had noticed him waiting by the door. '
           f'{observer}’d had a particular thought when the door opened. '
           f'{observer} was struck with it now.')
    document = Document('The hallway', 'text', 'recalled-thought', [
        Block('cue', cue, {}),
        Block('line', following, {}),
        Block('after', 'Mara stepped through the door.', {}),
    ])
    policy = {'full_cast': {'roles': {'mara': {'label': 'Mara'}}}}
    result = plan(document, policy, rule_revision='faithful-509')
    actual, = [unit['cast']['speaker'] for unit in result['utterances'] if unit['text'] == following]
    assert actual == owner
    assert all(unit['cast']['speaker'] == 'narrator' for unit in result['utterances']
               if 'struck with it now' in unit['text'])


@pytest.mark.parametrize('observer,owner', [('she','mara'), ('he','narrator')])
def test_questions_about_a_marker_share_the_explicitly_retained_viewpoint(observer, owner):
    passages = [
        'They left. Mara kept walking toward the lake.',
        'She checked her mini-map. She hadn’t expected to see a marker labeled ‘R’.',
        'An Officer?',
        'What had Eli said? He had warned them of a storm.',
        'Could the other guard have followed?',
        'Were they the same person?',
        f'These thoughts drifted idly by as {observer} walked.',
    ]
    document = Document('The trail', 'text', 'marked-reflection', [
        Block(str(index), text, {}) for index, text in enumerate(passages)
    ])
    policy = {'full_cast': {'roles': {'mara': {'label': 'Mara'}, 'eli': {'label': 'Eli'}}}}
    result = plan(document, policy, rule_revision='faithful-509')
    questions = {'An Officer?', 'Were they the same person?'}
    assert [unit['cast']['speaker'] for unit in result['utterances'] if unit['text'] in questions] == [owner, owner]
@pytest.mark.parametrize('weapons', ['blades', 'knives'])
def test_interrupted_demonstration_follows_the_challenger_and_newcomer(weapons):
    lines = [
        'Orin checked his nails, smiling. “Ahh… much better.”',
        'The crowd took a step back.',
        '“So!” said Orin. “Who wants to go next?”',
        'Rook stayed in the clearing.',
        '“I’d rather get past you.”',
        'Orin frowned at him. Then snorted. “Well,” he told his big guard. '
        '“Watch and learn. This is how you make an example.”',
        'Then he smiled. He held out his hands; silver blades flickered into being.',
        '“Tell me, how many cuts will it take to make you move?”',
        f'His {weapons} started twirling. “Let’s find out together, shall we?”',
        'But before he could take another step—',
        '“Hold it right there!”',
        'Someone was marching up next to Rook.',
        'It was the companion from the clearing. Lena Voss. Lena grinned.',
        '“Bright Star,” said Orin, frowning. His shoulders tightened.',
    ]
    doc = Document('The clearing', 'epub', 'interrupted-demonstration', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Orin', 'Rook', 'Lena')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-505', 'faithful-510')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if weapons != 'blades':
        assert new == old
        return
    expected = {'0': 'orin', '5': 'orin', '7': 'orin', '8': 'orin', '10': 'lena'}
    for block, owner in expected.items():
        reading = [q for q in new if q['parts'][0]['block'] == block][-1]
        assert reading['speaker'] == owner
        assert reading['attribution_witness']['parts'][-1]['block'] == '13'


@pytest.mark.parametrize('winner,confirmed', [('9', True), ('8', False)])
def test_a_numbered_booth_across_a_scene_break_requires_a_repeated_sale_witness(winner, confirmed):
    lines = [
        '“12,” said Booth 6 instantly.',
        '“20 Credits, from Booth 9!” cried Auctioneer Sara. “Any takers? Going once, going twice… sold!”',
        '***',
        'Then— “17!” came the low voice from booth 6.',
        f'“Sold!” said Sara. “Once again to the party in booth {winner}! Congratulations.”',
    ]
    doc = Document('The auction', 'epub', 'numbered-auction-booth', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    old, new = [plan(doc, {'full_cast': True}, rule_revision=rule)
                for rule in ('faithful-509', 'faithful-510')]
    previous, current = (item['full_cast']['quotation_fragments'] for item in (old, new))
    assert [q['parts'] for q in current] == [q['parts'] for q in previous]
    target, = [q for q in current if q['parts'][0]['block'] == '3']
    if confirmed:
        leader, = [q['speaker'] for q in current if q['parts'][0]['block'] == '0']
        assert leader and target['speaker'] == leader
        assert [part['block'] for part in target['attribution_witness']['parts']] == ['0','1','3','4']
    else:
        assert current == previous


@pytest.mark.parametrize('phrase', ['all of the dangers that a failing city can endure', 'the gates'])
def test_auction_warning_is_repeated_by_the_named_reacting_listener(phrase):
    lines = [
        '“There are precautions,” said Auctioneer Sara. “Listen carefully.”',
        'She paused. “You must withstand all of the dangers that a failing city can endure.”',
        'This was news to Rolan. Celia stiffened.',
        f'“‘{phrase}’?” she said. “What’s that supposed to—”',
        '“And lastly,” continued Auctioneer Sara. “Remember to return your passes before you leave.”',
    ]
    doc = Document('The auction', 'epub', 'auction-warning-repeated', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.casefold(): {'label': name} for name in ('Auctioneer Sara','Celia','Rolan')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-509', 'faithful-510')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if phrase == 'the gates':
        assert new == old
        return
    target = [q for q in new if q['parts'][0]['block'] == '3']
    assert len(target) == 2 and {q['speaker'] for q in target} == {'celia'}
    assert all(q['attribution_witness']['parts'][0]['block'] == '1' for q in target)
@pytest.mark.parametrize('marked',[True,False])
def test_a_marked_decision_between_printed_quotes_owns_only_its_exact_words(marked):
    words = 'ah, fuck it'
    source = ('Kai frowned. He wasn’t sure how to say this. “I agree,” he said. “And…” he paused. '
              f'He wasn’t sure how to say this either—{words}. “Let us try it.”')
    start = source.index(words)
    locator = {'inline_semantics':[{'kind':'font_style','style':'italic','source':words,
                                   'source_start':start,'source_end':start+len(words)}]} if marked else {}
    document = Document('The choice','text','marked-decision-between-quotes',[Block('choice',source,locator)])
    policy = {'full_cast':{'roles':{'kai':{'label':'Kai'}}}}
    previous = plan(document,policy,rule_revision='faithful-510')['full_cast']['quotation_fragments']
    current = plan(document,policy)['full_cast']['quotation_fragments']
    assert [q for q in current if q.get('quoted',True)]==previous
    decisions = [q for q in current if not q.get('quoted',True)]
    if marked:
        decision, = decisions
        assert decision['speaker']=='kai'
        assert [(p['start'],p['end']) for p in decision['parts']]==[(start,start+len(words)+1)]
    else:
        assert not decisions


@pytest.mark.parametrize('recipient,expected', [('him', 'ivo'), ('her', 'narrator')])
def test_marked_challenge_follows_the_combatants_witnessed_approach(recipient, expected):
    line = 'He put up his fists. Let’s go.'
    cue = line.index('Let’s go')
    source = [
        'He was already walking into the pit. “Don’t interfere.”',
        f'It rose to meet {recipient}, rattling the bars.',
        'He decided to make the first move.',
        line,
        'The idol raised fists of its own, twice the size of Ivo’s, and leaned forward.',
    ]
    blocks = [Block(str(index), text, {}) for index, text in enumerate(source)]
    blocks[3] = Block('3', line, {'inline_semantics': [{
        'kind': 'font_style', 'style': 'italic', 'source_start': cue, 'source_end': len(line),
        'source': line[cue:],
    }]})
    document = Document('The pit', 'epub', 'witnessed-marked-challenge', blocks)
    policy = {'full_cast': {'roles': {'ivo': {'label': 'Ivo'}}}}
    result = plan(document, policy, rule_revision='faithful-511')
    if expected == 'narrator':
        assert all(q['parts'][0]['block'] != '3' for q in result['full_cast']['quotation_fragments'])
    else:
        challenge, = [q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block'] == '3']
        assert challenge['speaker'] == expected
        assert challenge['parts'][0]['start'] == cue
@pytest.mark.parametrize('companion', ['Nell', 'Rian'])
def test_battle_partner_speaks_after_named_travel_and_reaction_cues(companion):
    lines = [
        '“The second floor was quieter,” murmured Nell. She frowned at the stairs. “What about the third floor?”',
        'There was one way to find out.',
        'As they stood before the entrance, she gave him a kiss. She pulled away with a determined look. '
        '“I’m right behind you,” she said, nodding.',
        'They went on through.',
        'Nell tensed at the sight of it. She held him tighter. Galen felt confident.',
        'He had one advantage this time.',
        f'The person beside him, also known as {companion}.',
        '“What’ll our battle plan be?” she said, chewing on a lip. “I have some ideas—”',
        '“Heal me,” Galen said simply. “And I will stop it.”',
        'He looked up at Nell, who was staring at him, mouth a little open. “…Galen?”',
        'Which snapped him out of it.',
    ]
    doc = Document('The descent', 'epub', 'named-battle-partners', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Galen', 'Nell', 'Rian')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-507', 'faithful-512')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    for block in ('2', '9'):
        reading, = [q for q in new if q['parts'][0]['block'] == block]
        assert reading['speaker'] == 'nell' and reading.get('attribution_witness')
    proposal = [q for q in new if q['parts'][0]['block'] == '7']
    if companion == 'Nell':
        assert len(proposal) == 2 and all(q['speaker'] == 'nell' and q.get('attribution_witness') for q in proposal)
    else:
        assert proposal == [q for q in old if q['parts'][0]['block'] == '7']

@pytest.mark.parametrize('guide', ['Nell', 'Rian'])
def test_expedition_scout_keeps_named_observations_and_warnings(guide):
    lines = [
        'Nell was studying him thoughtfully. “Hey, does being barefoot give you an advantage?”',
        '“…”',
        '***',
        '“One second!” Nell closed her eyes. Spread out her senses…',
        '“Ohhh boy,” she said a second later. “Let’s stay around the edge for now.”',
        'She started swimming for the rim.',
        'The others waited for an answer.',
        f'“So here’s what I’m thinking. We’ll go around the edge,” said {guide}.',
        '***',
        'It was Nell; she gasped. Then—',
        '“Watch out!” she cried. “Back, back, back!”',
        'She barreled into him, tried shoving him out of the way.',
        'A different shadow moved.',
        'Nell let out a strangled cry. “Behind you!”',
        'He felt a huge presence blasting right for him.',
    ]
    doc = Document('The expedition', 'epub', 'named-expedition-scout', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Nell', 'Rian')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-507', 'faithful-512')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    warnings = [q for q in new if q['parts'][0]['block'] in {'0', '10', '13'}]
    assert len(warnings) == 4 and all(q['speaker'] == 'nell' and q.get('attribution_witness') for q in warnings)
    route = [q for q in new if q['parts'][0]['block'] in {'3', '4'}]
    if guide == 'Nell':
        assert len(route) == 3 and all(q['speaker'] == 'nell' and q.get('attribution_witness') for q in route)
    else:
        assert route == [q for q in old if q['parts'][0]['block'] in {'3', '4'}]


@pytest.mark.parametrize('witness', ['Ludo', 'Jareth'])
def test_duel_boast_and_handshake_follow_the_named_opponents(witness):
    lines = [
        'Ivo nodded. He met Ludo’s eyes with a calm stare.',
        '“You said you could beat any swordsman. Did you mean that?” '
        'He sounded oddly hopeful. Mira even felt the mood change.',
        '“Sure,” Ludo blustered. “No doubt at all.”',
        'Ludo held his ground.',
        '“I hope so,” said Ivo. “Try me.” He took a breath. “Ready?”',
        'He held out a hand. “Shall we start?”',
        f'“Er—yes.” They shook. And {witness} gave a strained smile. “Good luck.”',
        '“Luck,” said Ivo. He smiled. “We will see.”',
    ]
    doc = Document('The challenge', 'epub', 'witnessed-duel-handshake', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.casefold(): {'label': name} for name in ('Ivo','Ludo','Jareth','Mira')}
    old, new = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                for rule in ('faithful-511','faithful-512')]
    prev, curr = (item['full_cast']['quotation_fragments'] for item in (old,new))
    assert [q['parts'] for q in curr] == [q['parts'] for q in prev]
    if witness != 'Ludo':
        assert curr == prev
        return
    spoken = [q for q in curr if q['parts'][0]['block'] in {'1','6'}]
    assert [q['speaker'] for q in spoken] == ['ivo','ludo','ludo']
    assert all(q['attribution_witness']['parts'][0]['block'] == '0' for q in spoken)
@pytest.mark.parametrize(('fighter', 'possessive'), [('man', 'his'), ('woman', 'her')])
def test_vision_speaker_keeps_the_scope_of_his_printed_self_description(fighter, possessive):
    lines = [
        'The man cursed and kept running.',
        'He reached for his sword.',
        '“Has the Warden no honor?” he screamed. “To ambush a rival at the threshold?”',
        'The beast backed away.',
        'He found room to breathe.',
        'It was quieter inside.',
        'In the vision, the man sat at the edge of the cave.',
        'The ridge rattled.',
        'He looked down.',
        '“Is this the end?” said the man. “To think! The Sage of the Western Rift, cornered here!”',
        'He glanced toward the cave mouth.',
        'The man drew his last slash and shuddered.',
        'The cave was filled with light.',
        'Galen caught none of it.',
        f'When the light faded, the {fighter} was on {possessive} knees, trembling.',
        '“Yes,” he whispered. “Yes, yes, yes!”',
    ]
    doc = Document('The vision', 'epub', 'scoped-vision-speaker', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    before, after = [plan(doc, {'full_cast': True}, rule_revision=rule)
                     for rule in ('faithful-507', 'faithful-512')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if fighter != 'man':
        assert new == old
        return
    anchor = next(q for q in new if q['parts'][0]['block'] == '9')
    role = next(role for role in after['full_cast']['roles'] if role['id'] == anchor['speaker'])
    assert role['label'] == 'the man' and role['scope_scene'] == anchor['scene']
    restored = [q for q in new if q['parts'][0]['block'] in {'2', '15'}]
    assert len(restored) == 4 and all(q['speaker'] == anchor['speaker'] for q in restored)
    assert all({part['block'] for part in q['attribution_witness']['parts']} >= {'0', '6', '9', '13'}
               for q in restored)
@pytest.mark.parametrize('cue', ['rereads','uncued','interrupts'])
def test_reaction_to_printed_numbers_preserves_adjacent_narration(cue):
    first = 'Dane reread the numbers. Then again.' if cue != 'uncued' else 'Dane looked down. Then again.'
    surprise = '10%? 30%?!'
    question = 'What did I just get?'
    comparison = 'He thought about the perk granting a 2% boost against only creatures. '
    style = {'inline_semantics':[{'kind':'font_style','style':'italic','source':question,
                                  'source_start':0,'source_end':len(question)}]}
    beat = '“What are you reading?” said Rena.' if cue == 'interrupts' else 'What.'
    doc = Document('The ledger','text','cued-reaction-to-numbers',[
        Block('0',first,{}),Block('1',beat,{}),Block('2',comparison+surprise+' He lowered the page.',{}),
        Block('3',question+' He was reeling.',style),
    ])
    policy = {'full_cast':{'roles':{'dane':{'label':'Dane'}}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-512','faithful-513')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    if cue == 'rereads':
        assert [(q['speaker'],q['parts']) for q in new] == [
            ('dane',[{'block':'2','start':len(comparison),'end':len(comparison)+len(surprise)}]),
            ('dane',[{'block':'3','start':0,'end':len(question)}]),
        ]
        assert all(u['cast']['speaker']=='narrator' for u in after['utterances']
                   if u['text']=='What.' or 'He was reeling' in u['text'])
    else:
        assert new == old


@pytest.mark.parametrize('pops_up',[True,False])
def test_a_witnessed_recollection_keeps_each_question_separate_from_the_goal_list(pops_up):
    opening = 'Weren’t there three bosses? He frowned. What were they, again? He tried remembering, and the box popped back up—'
    if not pops_up:
        opening = opening.replace('the box popped back up—','he walked away.')
    texts = [
        opening,
        '1. Slay the Gatekeeper',
        '2. Slay the Lookout',
        '3. Slay the King',
        'That left the Gatekeeper where Leo was. He had seen the tracks.',
    ]
    document = Document('The crossroads','text','witnessed-recollection',
                        [Block(str(i),source,{}) for i,source in enumerate(texts)])
    recipe = {'roles':{'leo':{'label':'Leo'}}}
    reading = plan(document,{'full_cast':recipe})
    questions = [row for row in reading['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='0']
    if not pops_up:
        assert not questions
        return
    assert len(questions)==2 and all(row['speaker']=='leo' and row['quoted'] is False for row in questions)
    expected = ['Weren’t there three bosses?', 'What were they, again?']
    assert [opening[part['start']:part['end']] for row in questions for part in row['parts']]==expected
    for row in reading['utterances']:
        if row['cast']['speaker']=='leo':
            assert row['text'] in expected


@pytest.mark.parametrize('marked,fighter,owner', [(True,'Ivo','ivo'), (False,'Ivo','narrator'),
                                                   (True,'Tomas','narrator')])
def test_an_unquoted_cry_requires_emphasis_and_the_same_named_silent_reaction(marked, fighter, owner):
    blocks = [
        Block('0','And he caught her by the throat with one hand. And all Ivo knew was fear.',{}),
        Block('1','NO!',{'inline_semantics':[{'kind':'font_style','style':'italic','source_start':0,
                                             'source_end':3,'source':'NO!'}]} if marked else {}),
        Block('2','She thrashed. She choked.',{}),
        Block('3',f'{fighter} opened his mouth and let out a soundless scream.',{}),
    ]
    doc = Document('The outcry','epub','witnessed-soundless-cry',blocks)
    roles = {name.lower(): {'label':name} for name in ('Ivo','Tomas')}
    result = plan(doc,{'full_cast':{'roles':roles}},rule_revision='faithful-514')
    actor, = [unit['cast']['speaker'] for unit in result['utterances'] if unit['text']=='NO!']
    assert actor == owner
@pytest.mark.parametrize('returns', [True, False])
def test_recovery_dialogue_keeps_the_named_patient_healer_and_companion(returns):
    lines = [
        'And there was Nell, looking a little pale—but also ready.',
        '“We’ve got your back,” she said, giving him a thumbs-up. “You just focus on healing up!”',
        'And the two of them ganged up on the monster.',
        'The creature backed toward the wall.',
        '“Raah!” cried Orr. The torch flashed.',
        'The creature went still. And Mira was pouring all her powers on him, holding him tight.',
        'Soon Galen had all he needed.',
        'His legs still shook.',
        '“I’m ready,” he rasped.',
        '“Are you sure?” she bit her lip. She didn’t want to let him go.',
        '“Let me finish the job,” he told her.',
        'She did. He limped toward the fight.' if returns else 'He stayed where he was.',
    ]
    doc = Document('The recovery', 'epub', 'named-recovery-dialogue', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Galen', 'Mira', 'Nell', 'Orr')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-508', 'faithful-515')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    cover = [q for q in new if q['parts'][0]['block'] == '1']
    assert len(cover) == 2 and all(q['speaker'] == 'nell' and q.get('attribution_witness') for q in cover)
    exchange = [q for q in new if q['parts'][0]['block'] in {'8', '9', '10'}]
    if returns:
        assert [q['speaker'] for q in exchange] == ['galen', 'mira', 'galen']
        assert all(q.get('attribution_witness') for q in exchange)
    else:
        assert exchange == [q for q in old if q['parts'][0]['block'] in {'8', '9', '10'}]
@pytest.mark.parametrize('healer', ['Mira', 'Galen'])
def test_witnessed_rescue_and_departure_keep_the_named_leader(healer):
    lines = [
        'Just enough time for Galen to get there, and throw his body in front of the blast.',
        *(['The water kept rising.'] * 12),
        '“You came back for me,” she said softly. “You saved me.”',
        '“Yeah,” he grunted, still tracking the serpent’s limbs.',
        'A tense silence followed.',
        '“You could have finished it,” she said. “Why didn’t you?”',
        '“I don’t know. Heal me, and let me focus on tracking this thing.”',
        'She did, thankfully. Soon she gathered enough essence to throw another spell on him.',
        'Health increased.',
        'The serpent could no longer reach them.',
        'They waited until he was nearly full health again.',
        '“All right,” he said. “I’m going for it. Stay behind me.”',
        f'“Got it,” said {healer}.',
        '***',
        '“By the way,” said Galen casually, “This is the last time I justify myself to the group.”',
        'Mira blushed. The others did not speak.',
        '“All right,” he said. “We’re going north to meet up with the others.”',
        'He gestured. “We’ll need to haul that chest with us.”',
        'They hesitated, then got on with it when Mira commanded them.',
    ]
    doc = Document('The cavern', 'epub', 'witnessed-rescue-and-departure', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Galen', 'Mira')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-508', 'faithful-515')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    for block in ('27', '28'):
        reading = [q for q in new if q['parts'][0]['block'] == block][-1]
        assert reading['speaker'] == 'galen' and reading.get('attribution_witness')
    rescue = [q for q in new if q['parts'][0]['block'] in {'14', '17'}]
    rescue.append(next(q for q in new if q['parts'][0]['block'] == '22'))
    if healer == 'Mira':
        assert len(rescue) == 3 and all(q['speaker'] == 'galen' and q.get('attribution_witness') for q in rescue)
    else:
        old_by_id = {q['id']: q for q in old}
        assert rescue == [old_by_id[q['id']] for q in rescue]
@pytest.mark.parametrize('second_reporter', ['Baldy', 'Mustache'])
def test_commentary_descriptions_follow_the_later_printed_nicknames(second_reporter):
    lines = [
        'It flickered to two reporters at a desk. Behind them stood a giant projector.',
        '“Heavens!” cried one of the men, a mustached guy. “Look at him go! He’s getting close to the record.”',
        'The fighter cleared the first room.',
        'The camera followed him down a long corridor.',
        'He reached the next room.',
        '“He’s setting a blistering pace,” went the other reporter, a short bald guy. '
        '“Much faster than the champion’s pace last time!”',
        '“It could be a record!” said Mustache. “Look—here comes the boss!”',
        'The creature moved over the stones.',
        'The fighter stepped forward.',
        'The creature fell.',
        'The judge signaled to the booth.',
        f'“That’s six rounds in thirty-five minutes!” roared {second_reporter}, voice strangled. “Incredible!”',
        '“What a finish!” said Mustache.',
    ]
    doc = Document('The commentators', 'epub', 'commentator-appearance-and-nicknames', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label': name} for name in ('Mustache', 'Baldy')}
    before, after = [plan(doc, {'full_cast': {'roles': roles}}, rule_revision=rule)
                     for rule in ('faithful-509', 'faithful-515')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if second_reporter != 'Baldy':
        assert new == old
        return
    exclamations = [q for q in new if q['parts'][0]['block'] == '1']
    assert exclamations[0] == next(q for q in old if q['parts'][0]['block'] == '1')
    pace = [q for q in new if q['parts'][0]['block'] == '5']
    assert exclamations[1]['speaker'] == 'mustache'
    assert [q['speaker'] for q in pace] == ['baldy', 'baldy']
    assert all(q.get('attribution_witness') for q in [exclamations[1], *pace])


@pytest.mark.parametrize('questioner', ['She','He'])
def test_rejection_uses_the_named_recipient_and_consistent_action(questioner):
    lines = [
        '“You’re Ari, aren’t you? Ari,” Nolan purred. “Pleased to meet you.”',
        'He thought his opening had gone well.',
        f'{questioner} started frowning. “What do you want?”',
        '“I have a spare pass,” he said.',
        '“Would you like to go?” he asked.',
        'He gave her a roguish wink.',
        '“I have a girlfriend,” she replied coldly. “I’m waiting for her right now.”',
        '“But you don’t have a famous girlfriend, do you?” he said, grinning.',
        'To his shock she didn’t even bother responding. She turned up her chin and walked away.',
    ]
    doc = Document('A rejection','epub','witnessed-rejection',[
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    roles = {name.lower(): {'label':name} for name in ('Ari','Nolan')}
    before,after = [plan(doc,{'full_cast':{'roles':roles}},rule_revision=revision)
                    for revision in ('faithful-514','faithful-515')]
    old,new = (item['full_cast']['quotation_fragments'] for item in (before,after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if questioner == 'He':
        assert new == old
        return
    readings = [q for q in new if q['parts'][0]['block'] in {'2','6'}]
    assert len(readings)==3 and {q['speaker'] for q in readings} == {'ari'}
    assert all(q['attribution_witness']['parts'][0]['block']=='0' for q in readings)


@pytest.mark.parametrize('bird', ['Little Blue', 'Little Green'])
def test_workshop_commands_keep_the_two_vision_speakers_distinct(bird):
    lines = [
        '“Here, Little Blue!” the man called. “Here, bird!”',
        'A phoenix flew down from the rafters.',
        'The man pointed at the workbench—he had two plates ready. “Fire!” he called.',
        f'{bird} opened its mouth. The plates fused.',
        '“Good bird,” said the man, and gave the bird a piece of bread.',
        '***',
        '“What is it?” said the old man.',
        '“The brew’s almost done!” said the boy.',
        '“You always say that,” the old man grumbled.',
        '“This time I mean it,” the boy insisted.',
        'He scrambled over to the furnace. “Here, Little Yellow!” he called. And a phoenix swooped down.',
        'The old man watched the bird with care.',
        '“All right,” he said, folding his arms. “Let’s see it.”',
        'The boy pointed. “Fire!”',
        'And the phoenix gave him what he wanted. The cauldron lit up—the brew bubbled and thickened.',
    ]
    doc = Document('The workshop', 'epub', 'vision-workshop-demonstrations', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    before, after = [plan(doc, {'full_cast': True}, rule_revision=rule)
                     for rule in ('faithful-515', 'faithful-516')]
    old, new = (result['full_cast']['quotation_fragments'] for result in (before, after))
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    roles = {role['id']: role['label'] for role in after['full_cast']['roles']}
    brew = [q for q in new if q['parts'][0]['block'] in {'9', '10', '13'}]
    assert len(brew) == 3 and all(roles[q['speaker']] == 'the boy' and q.get('attribution_witness') for q in brew)
    workbench, = [q for q in new if q['parts'][0]['block'] == '2']
    if bird == 'Little Blue':
        assert roles[workbench['speaker']] == 'the man' and workbench.get('attribution_witness')
    else:
        assert workbench == next(q for q in old if q['parts'][0]['block'] == '2')


@pytest.mark.parametrize('final_speaker', ['Arin', 'Micah'])
def test_unanswered_greetings_require_a_later_tag_for_the_same_speaker(final_speaker):
    lines = [
        '“I saw it,” said Arin.',
        '“So did I,” said Micah.',
        'Then Arin blinked, looked around—apparently the whole crowd was staring at him.',
        '“Oh,” he said. He scratched his head looking baffled.',
        '“Hey,” he said.',
        'He stood there, as if waiting for someone to say something. No one did.',
        f'“Uh,” said {final_speaker}. “I’m going to get the keys.”',
    ]
    doc = Document('The gallery', 'epub', 'unanswered-greeting', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    old, new = [plan(doc, {'full_cast': True}, rule_revision=rule)
                for rule in ('faithful-515', 'faithful-516')]
    before, after = [{q['parts'][0]['block']:q for q in result['full_cast']['quotation_fragments']
                      if q['parts'][0]['block'] in {'3', '4'}} for result in (old, new)]
    assert set(before) == set(after) == {'3', '4'}
    if final_speaker == 'Arin':
        roles = {role['id']: role['label'] for role in new['full_cast']['roles']}
        assert all(roles[q['speaker']] == 'Arin' and q.get('attribution_witness') for q in after.values())
    else:
        assert before == after


@pytest.mark.parametrize('nearby,restored', [
    ('The beast gathered its strength.', True),
    ('Mira took over the defense.', False),
    ('“Keep going!” cried Mira.', False),
])
def test_marked_evasion_uses_the_foreground_combatant_and_matching_skill(nearby, restored):
    from audiobook.dialogue_self_report import printed_self_reports

    invocation = 'Wind Step!'
    approach = 'He had a split-second to react. '
    lines = [
        ('anchor', 'Ivo just had to survive. Survive and do what damage he could. '
         'He had to keep its attention on him so Mira could chip away in the background.', {}),
        ('nearby', nearby, {}),
        ('attack', approach + invocation, {
            'inline_semantics': [{'kind': 'font_style', 'style': 'italic', 'source': invocation,
                                  'source_start': len(approach), 'source_end': len(approach + invocation)}],
        }),
        ('evade', 'He skidded out of the way of the blow.', {}),
        ('repeat', 'No time. He had to Wind Step again.', {}),
    ]
    book = Document('A clash', 'epub', 'repeating-evasion', [Block(*line) for line in lines])
    scenes = {block.id: 0 for block in book.blocks}
    roles = {'ivo': {'label': 'Ivo'}, 'mira': {'label': 'Mira'}}
    reports = list(printed_self_reports(
        book, roles, scenes, [], ability_invocations=True, witnessed_skill_invocations=True,
        witnessed_battle_skills=True))
    if restored:
        scene, speaker, parts, _, proof = reports.pop()
        assert scene == 0 and speaker == 'ivo'
        assert parts == [{'block': 'attack', 'start': len(approach), 'end': len(approach + invocation)}]
        assert {part['block'] for part in proof} == {row[0] for row in lines}
    assert not reports


@pytest.mark.parametrize('address,restored', [('Ivo', True), ('Mira', False)])
def test_marked_fist_cue_requires_a_warning_addressed_to_another_character(address, restored):
    from audiobook.dialogue_self_report import printed_self_reports

    warning = f'“Look out, {address}—”'
    invocation = 'Sky Fist!'
    book = Document('A clash', 'epub', 'warned-fist-invocation', [
        Block('notice', 'Class Skill Learned!', {}),
        Block('title', 'Sky Fist (Active) [Rare]', {}),
        Block('warning', f'{warning} Mira said.', {}),
        Block('reaction', 'The creature drew closer.', {}),
        Block('windup', 'He wound his fist all the way back.', {}),
        Block('approach', 'It swung for him. He dodged, turned, and brushed off an old trick…', {}),
        Block('close', 'The creature came in close.', {}),
        Block('attack', invocation, {
            'inline_semantics': [{'kind': 'font_style', 'style': 'italic', 'source': invocation,
                                  'source_start': 0, 'source_end': len(invocation)}],
        }),
        Block('impact', 'He caught it near the chin with the strike.', {}),
    ])
    scenes = {block.id: 0 for block in book.blocks}
    roles = {'ivo': {'label': 'Ivo'}, 'mira': {'label': 'Mira'}}
    dialogue = [{'speaker': 'mira', 'basis': 'explicit_reporting_clause',
                 'parts': [{'block': 'warning', 'start': 0, 'end': len(warning)}]}]
    reports = list(printed_self_reports(
        book, roles, scenes, dialogue, ability_invocations=True, witnessed_skill_invocations=True,
        witnessed_battle_skills=True))
    if restored:
        _, speaker, parts, _, proof = reports.pop()
        assert speaker == 'ivo'
        assert parts == [{'block': 'attack', 'start': 0, 'end': len(invocation)}]
        assert {part['block'] for part in proof} == {
            'notice', 'title', 'warning', 'windup', 'approach', 'close', 'attack', 'impact'}
    assert not reports


@pytest.mark.parametrize('other', ['Lina', 'Pavel'])
def test_breakthrough_exclamation_keeps_the_character_introduced_to_act_next(other):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_reactions import witnessed_breakthrough_reactions

    celebration = '“I did it!” he exclaimed. “I made it!”'
    lines = [
        'Next up was Pavel. The room fell silent.',
        'And he started to tremble. He jumped to his feet.',
        celebration,
        f'Iris tousled his hair. He grinned at {other}, then told {other} again.',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    cast = {name.casefold(): {'label': name} for name in ('Iris', 'Lina', 'Pavel')}
    quotes = [{'scene': 0, 'speaker': None, 'continued': False,
               'parts': [{'block': '2', 'start': match.start(), 'end': match.end()}]}
              for match in re.finditer('“[^”]+”', celebration)]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, cast, quotes)
    handoffs = list(witnessed_breakthrough_reactions(sequence))
    if other == 'Lina':
        assignments, proof, _ = handoffs.pop()
        assert assignments == [(quote, 'pavel') for quote in quotes]
        assert [part['block'] for part in proof] == ['0', '1', '2', '3']
    assert not handoffs


@pytest.mark.parametrize('learned', ['Gale Lash I (Active) [Rare]', 'Gale Lash I (Passive) [Rare]'])
def test_named_fighter_owns_the_marked_decision_and_immediately_used_ranked_skill(learned):
    cue = 'Let’s try out the new thing.'
    call = 'Gale Lash.'
    lines = [
        'Skill Learned:', learned,
        '“Soon,” Ivo repeated without looking back. He kept walking.',
        'He was going in blind. He had to make his first shot count.',
        'He summoned his Chains. He breathed out.',
        'The guards had spotted him. No going back.',
        'Even for him, that was a lot of enemies.',
        f'{cue} {call} He grabbed his Chains and threw them as hard as he could.',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    blocks[-1].locator['inline_semantics'] = [
        {'kind': 'font_style', 'style': 'italic', 'source': cue,
         'source_start': 0, 'source_end': len(cue)},
    ]
    book = Document('An assault', 'epub', 'applied-ranked-skill', blocks)
    policy = {'full_cast': {'roles': {'ivo': {'label': 'Ivo'}}}}
    result = plan(book, policy, rule_revision='faithful-519')
    restored = [quote for quote in result['full_cast']['quotation_fragments']
                if quote['parts'][0]['block'] == '7']
    if '(Active)' in learned:
        fragment, = restored
        assert fragment['speaker'] == 'ivo'
        assert fragment['parts'] == [{'block': '7', 'start': 0, 'end': len(f'{cue} {call}')}]
        assert not fragment['quoted']
    else:
        assert not restored


@pytest.mark.parametrize('interruption', [False, True])
def test_apology_and_reassurance_follow_the_named_sleepers_only_with_uninterrupted_context(interruption):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_arrivals import witnessed_pursuit_and_apology

    lines = [
        'That evening Pavel and Lina finished their tea, and he fell asleep.',
        'The pillow began to shift.' if not interruption else '“Good night,” said Iris.',
        'He woke up to find Lina pinned underneath him.',
        'Wincing, he got off her.',
        '“…Sorry.”',
        '“It’s fine,” she gasped.',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Lina', 'Pavel', 'Iris')}
    quotes = [
        {'scene': 0, 'speaker': None, 'continued': False,
         'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]}
        for pos, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, quotes)
    results = list(witnessed_pursuit_and_apology(sequence))
    if not interruption:
        assigned, proof, _ = results.pop()
        assert assigned == [(quotes[0], 'pavel'), (quotes[1], 'lina')]
        assert [part['block'] for part in proof] == [str(i) for i in range(6)]
    assert not results


@pytest.mark.parametrize('shouter', ['Marek', 'Ansel'])
def test_grief_outcries_require_the_same_named_shouter_after_the_reply(shouter):
    lines = [
        '"I’m ready," said Tomas.',
        'After a while, Marek finished up. He looked up again, sniffling, eyes red.',
        'Slowly, Marek turned. His face twisted. If he’d been angry before, well…." TOMAS HALE!"',
        '"Uh," said Tomas.',
        '"YOU TOOK MY FRIENDS FROM ME!"',
        '"Yeah…" He felt helpless.',
        f'"I’LL KILL YOU!" {shouter} screeched, his hands trembling.',
    ]
    doc = Document('The gate', 'epub', 'witnessed-grief-outcry', [
        Block(str(pos), line, {}) for pos, line in enumerate(lines)
    ])
    old, new = [plan(doc, {'full_cast': True}, rule_revision=rule)
                for rule in ('faithful-519', 'faithful-520')]
    before, after = [{q['parts'][0]['block']:q for q in result['full_cast']['quotation_fragments']
                      if q['parts'][0]['block'] in {'2', '4'}} for result in (old, new)]
    assert set(before) == set(after) == {'2', '4'}
    if shouter == 'Marek':
        roles = {role['id']: role['label'] for role in new['full_cast']['roles']}
        assert all(roles.get(q['speaker']) == 'Marek' and q.get('attribution_witness') for q in after.values())
    else:
        assert before == after


@pytest.mark.parametrize('explained_name', ['Lina', 'Mira'])
def test_handmade_gift_requires_the_recipient_in_both_the_named_turn_and_the_explanation(explained_name):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_gifts import witnessed_handmade_gifts

    lines = [
        '“What is this?” said Lina. “Is it a treasure?”',
        '“It was a treasure,” said Pavel. “I melted it down. And… made this. For you.”',
        'He melted it down by hand, and molded it by hand.',
        f'She just stared quietly. He felt he should say something. "You know, \'{explained_name}.\' It means light… right? So…”',
        'He had spent hours making it.',
        'He had tried his best to make it pretty.',
        'The little band glinted.',
        'She was so quiet, still staring. “Pavel…” she whispered.',
        '“I put two runes into it,” he said. “It should last, so it should never break.”',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Lina', 'Pavel', 'Mira')}
    known = {0: 'lina', 1: 'pavel'}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': known.get(pos),
         'basis': 'explicit_reporting_clause' if pos in known else None,
         'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]}
        for pos, line in enumerate(lines) for match in re.finditer('[“"][^”"]+[”"]', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, fragments)
    found = list(witnessed_handmade_gifts(sequence))
    if explained_name == 'Lina':
        assignments, proof, _ = found.pop()
        assert [(fragment['parts'][0]['block'], speaker) for fragment, speaker in assignments] == [
            ('3', 'pavel'), ('7', 'lina'), ('8', 'pavel')]
        assert [part['block'] for part in proof] == list(map(str, range(9)))
    assert not found


@pytest.mark.parametrize('marked', [True, False])
def test_direct_reluctance_uses_the_explicitly_named_sigh_in_the_same_paragraph(marked):
    thought = 'Don’t tell me I’ll have to…'
    passage = f'{thought} Ivo sighed. Oh, well! He was in this deep already.'
    locator = {'inline_semantics': [
        {'kind': 'font_style', 'style': 'italic', 'source': thought,
         'source_start': 0, 'source_end': len(thought)},
    ]} if marked else {}
    book = Document('An encounter', 'epub', 'named-sigh-in-combat', [
        Block('reaction', passage, locator),
        Block('charge', 'It was coming at him with another Rush, but he probably couldn’t take another blow.', {}),
    ])
    policy = {'full_cast': {'roles': {'ivo': {'label': 'Ivo'}}}}
    result = plan(book, policy, rule_revision='faithful-521')
    restored = [quote for quote in result['full_cast']['quotation_fragments']
                if quote['parts'][0]['block'] == 'reaction']
    if marked:
        fragment, = restored
        assert fragment['speaker'] == 'ivo'
        assert fragment['parts'] == [{'block': 'reaction', 'start': 0, 'end': len(thought)}]
        assert not fragment['quoted']
    else:
        assert not restored


@pytest.mark.parametrize('entrant', ['it', 'Mira'])
def test_marked_defiance_distinguishes_an_opponents_next_pass_from_a_new_arrival(entrant):
    thought = 'Okay, damn this thing.'
    book = Document('A clash', 'epub', 'counterattack-and-named-extension', [
        Block('wound', 'He scrambled up, and the next strike cut a burning line down his chest.', {}),
        Block('thought', thought, {
            'inline_semantics': [{'kind': 'font_style', 'style': 'italic', 'source': thought,
                                  'source_start': 0, 'source_end': len(thought)}],
        }),
        Block('retaliates', 'The next time it came in its direct charge, he ducked the spear and hit it in the face.', {}),
        Block('identified', f'This time {entrant} came in wary. '
              'It jabbed, and when Ivo grabbed at it, it hastily backed out of range.', {}),
    ])
    policy = {'full_cast': {'roles': {'ivo': {'label': 'Ivo'}, 'mira': {'label': 'Mira'}}}}
    result = plan(book, policy, rule_revision='faithful-521')
    restored = [quote for quote in result['full_cast']['quotation_fragments']
                if quote['parts'][0]['block'] == 'thought']
    if entrant == 'it':
        fragment, = restored
        assert fragment['speaker'] == 'ivo'
        assert fragment['parts'] == [{'block': 'thought', 'start': 0, 'end': len(thought)}]
    else:
        assert not restored


@pytest.mark.parametrize('continuation', ['But—', 'I agree.'])
def test_anxious_companion_owns_the_two_objections_and_then_agrees_to_repeat_the_plan(continuation):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_reassurance import witnessed_defender_and_companion_reactions

    lines = [
        '"Of course. I am sure of it," Pavel said with the calmness of someone who was sure.',
        "Ivo didn't even have experience like Pavel. Weirdly though, something about Pavel's calmness seemed to be infecting him too.",
        '"But—but what if—"',
        '"No."',
        f'"{continuation}"',
        '"No buts. We are going to win. I promise."',
        'Ivo swallowed and nodded. "Okay."',
        '"Say it."',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Pavel')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': 'pavel' if pos == 0 else None,
         'basis': 'explicit_reporting_clause' if pos == 0 else None,
         'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]}
        for pos, line in enumerate(lines) for match in re.finditer('"[^"]+"', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, fragments)
    results = list(witnessed_defender_and_companion_reactions(sequence))
    if continuation == 'But—':
        assigned, proof, _ = results.pop()
        assert [(fragment['parts'][0]['block'], speaker) for fragment, speaker in assigned] == [
            ('2', 'ivo'), ('4', 'ivo'), ('6', 'ivo')]
        assert [part['block'] for part in proof] == list(map(str, range(8)))
    assert not results


@pytest.mark.parametrize('addressee', ['Pavel', 'Iris'])
def test_party_reassurance_uses_the_leader_named_before_an_interrupted_address(addressee):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_reassurance import witnessed_party_reassurance

    lines = [
        '“Um!” said Ivo.',
        '“Damn,” gasped Iris.',
        'But Pavel stayed as calm as possible. He made sure they could see him doing it.',
        f'“{addressee}—” Lina began.',
        '“We can do this,” he said firmly. “I will hold them while you get clear.”',
        '“I would never fail you,” he promised them.',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    known = {0: 'ivo', 1: 'iris'}
    roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Iris', 'Pavel', 'Lina')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': known.get(pos),
         'basis': 'explicit_reporting_clause' if pos in known else None,
         'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]}
        for pos, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, fragments)
    results = list(witnessed_party_reassurance(sequence))
    if addressee == 'Pavel':
        assigned, proof, _ = results.pop()
        assert assigned == [(fragments[3], 'pavel')]
        assert [part['block'] for part in proof] == list(map(str, range(6)))
    assert not results


@pytest.mark.parametrize('clearance', ['Asura Hell Array has been cleared!', 'The audience cheered.'])
def test_result_announcements_reuse_the_witnessed_array_technician_with_a_matching_run(clearance):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_interviews import witnessed_array_announcements

    lines = [
        '“The Azure Sage has cleared the fifth layer!” The technician announced.',
        'The crowd cheered.',
        'The crowd studied the Array and discussed adding a projector.',
        'The operator called out—“The Azure Sage has entered the ninth layer!”',
        'Applause went up.',
        'They were installing a projector to carry the Array feed.',
        clearance,
        'The world opened out.',
        '***',
        'Pavel Holt staggered out into the plaza.',
        'The technician cleared her throat and announce shakily, “Pavel Holt—final run-time—thirty-two minutes!”',
        'Then Pavel looked to the scoreboard.',
        'His name moved to the top.',
        'Pavel Holt, 900 kills.',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    scenes = {block.id: (0 if pos < 3 else 1 if pos < 8 else 2) for pos, block in enumerate(blocks)}
    known = {0: 'technician', 10: 'local-technician'}
    roles = {
        'technician': {'label': 'The technician', 'scope_scene': 0},
        'local-technician': {'label': 'The technician', 'scope_scene': 2},
    }
    fragments = [
        {'id': f'quote-{pos}', 'scene': scenes[str(pos)], 'continued': False,
         'speaker': known.get(pos), 'basis': 'explicit_reporting_clause' if pos in known else None,
         'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]}
        for pos, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)}, scenes, roles, fragments)
    results = list(witnessed_array_announcements(sequence))
    assert results[0][0] == [(fragments[1], 'technician')]
    assert results[0][2] == set()
    if 'Array has been cleared' in clearance:
        assert len(results) == 2
        assert results[1][0] == [(fragments[2], 'technician')]
        assert results[1][2] == {'quote-10'}
    else:
        assert len(results) == 1


@pytest.mark.parametrize('prepares', ['Tomas', 'Iris'])
def test_intended_action_requires_the_same_actor_before_and_after_the_question(prepares):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_arrivals import witnessed_initiated_actions

    lines = [
        f'{prepares} started sitting up.',
        '“What’s going on?” murmured Anya. Tomas gently set her down.',
        '“There’s something I need to do,” he breathed.',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Tomas', 'Anya', 'Iris')}
    quotes = [
        {'scene': 0, 'continued': False, 'speaker': 'anya' if pos == 1 else None,
         'basis': 'explicit_reporting_clause' if pos == 1 else None,
         'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]}
        for pos, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, quotes)
    results = list(witnessed_initiated_actions(sequence))
    if prepares == 'Tomas':
        assignments, evidence, _ = results.pop()
        assert assignments == [(quotes[1], 'tomas')]
        assert [part['block'] for part in evidence] == ['0', '1', '2']
    assert not results


@pytest.mark.parametrize('joint_arrival', ['Lina and Ivo', 'Lina and Iris'])
def test_celebrating_companions_keep_the_exclamations_after_their_separate_gestures(joint_arrival):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_companion_turns import witnessed_companion_celebrations

    lines = [
        f'{joint_arrival} paddled over looking relieved. Lina gave him a hearty slap on the back. “Nice!”',
        'Ivo tackled him in a hug. “We did it!”',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Iris', 'Lina')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': None,
         'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]}
        for pos, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, fragments)
    results = list(witnessed_companion_celebrations(sequence))
    if joint_arrival == 'Lina and Ivo':
        assigned, proof, _ = results.pop()
        assert assigned == [(fragments[0], 'lina'), (fragments[1], 'ivo')]
        assert [part['block'] for part in proof] == ['0', '1']
    assert not results


def test_the_surprised_companion_and_the_whistling_companion_keep_their_respective_reactions():
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_companion_turns import witnessed_companion_celebrations

    lines = [
        'Iris came over, saw he was unhurt, and looked faintly stunned. '
        'Ivo was even more stunned. He was staring wide-eyed at everything. “Woah!”',
        'Lina whistled, hands on her hips, and inspected his work. “Nice.”',
        'Pavel turned back to the lair.',
    ]
    blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Iris', 'Lina', 'Pavel')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': None,
         'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]}
        for pos, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, fragments)
    (assigned, proof, _), = witnessed_companion_celebrations(sequence)
    assert assigned == [(fragments[0], 'ivo'), (fragments[1], 'lina')]
    assert [part['block'] for part in proof] == ['0', '1', '2']


@pytest.mark.parametrize('third_participant', [False, True])
def test_confrontation_follows_named_opponents_across_actions(third_participant):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_confrontation import witnessed_negotiation_confrontations

    exchanges = [
        ('“I know why you came,” said Ivo. “I do not trust you or your offer.”',
         'He shrugged. “And I do not like you. You tried to hurt me yesterday. Now you want to be my friend?”',
         'A vein throbbed in Soren’s forehead. “You would be a fool to refuse!”'),
        ('“Wait,” said Ivo. “Did you mean to take our home?”',
         'Soren turned. “That is so.”',
         '“So you have threatened my people. And you think you can just leave?” An amused smile crept across Ivo’s face.',
         'Soren looked like he couldn’t believe what he was hearing. “I have my reasons,” he said. “I am leaving.”'),
        ('Soren twitched. His eyes bulged. He took a deep breath.',
         '“You will die for that!” he snarled.',
         'His blade flashed, and he leapt. Ivo raised his shield to meet him.'),
    ]
    targets = [1, 2, 1]
    for lines, target, speaker, interruption in zip(exchanges, targets, ('ivo', 'ivo', 'soren'), (0, 1, 2)):
        if third_participant:
            lines = list(lines)
            lines[interruption] += ' Marek stepped between them.'
        blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
        roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Soren', 'Marek')}
        fragments = [
            {'scene': 0, 'continued': False,
             'speaker': 'ivo' if index == 0 and 'said Ivo' in line else None,
             'basis': 'explicit_reporting_clause' if index == 0 and 'said Ivo' in line else None,
             'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
            for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
        ]
        sequence = SourceSequence(
            blocks, {block.id: index for index, block in enumerate(blocks)},
            {block.id: 0 for block in blocks}, roles, fragments)
        found = list(witnessed_negotiation_confrontations(sequence))
        if third_participant:
            assert found == []
        else:
            (assigned, proof, _), = found
            assert [(fragment['parts'][0]['block'], role) for fragment, role in assigned] == [(str(target), speaker)]
            assert [part['block'] for part in proof] == list(map(str, range(len(lines))))


@pytest.mark.parametrize(('clause', 'actor'), [
    ('In the end she just said softly,', 'she'),
    ('In the end, he finally replied,', 'he'),
    ('In the end Lina said softly,', 'Lina'),
])
def test_final_adjunct_does_not_become_a_speaker_label(clause, actor):
    from audiobook.dialogue_analysis import direct_evidence, quotations

    text = f'The room went quiet. {clause} “We can begin.”'
    reports = direct_evidence(
        text, quotations(text).quotations, 'said|replied',
        r'he|she|Lina|the(?: [a-z]+){1,3}', final_adjunct_reports=True)
    report, = reports
    assert report['actor'] == actor
    assert text[report['mention_start']:report['mention_end']] == actor


@pytest.mark.parametrize('extra_speaker', ['', ' Iris stepped between them.'])
def test_companion_praise_and_comfort_require_an_uninterrupted_exchange(extra_speaker):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_companion_turns import witnessed_companion_planning_and_care

    lines = [
        'She wanted to say something, but hesitated. In the end she just said softly, '
        '“You did well,” and gave him a kiss.',
        'Lina felt like a vise was tightening around her heart.',
        'He was still trying to catch his breath.' + extra_speaker,
        'Ivo sat back and closed his eyes.',
        '“Oh, Ivo,” she sighed. She ran a gentle hand down his face.',
    ]
    blocks = [Block(str(index), source, {}) for index, source in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Lina', 'Iris')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': None,
         'parts': [{'block': block.id, 'start': match.start(), 'end': match.end()}]}
        for block in blocks for match in re.finditer('“[^”]+”', block.source)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, fragments)
    evidence = list(witnessed_companion_planning_and_care(sequence))
    if extra_speaker:
        assert not evidence
    else:
        (owners, proof, _), = evidence
        assert owners == [(fragments[0], 'lina'), (fragments[1], 'lina')]
        assert [part['block'] for part in proof] == ['0', '1', '2', '3', '4']


@pytest.mark.parametrize('change_actor', [False, True])
def test_reaction_after_narrowed_eyes_requires_reported_same_person(change_actor):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_reactions import witnessed_dialogue_followthrough

    speaker = 'Voss' if change_actor else 'Vale'
    lines = [
        '“I watched the match,” said Rina Vale. “I can copy her movements.”',
        f'When Ivo asked why she’d done that, {speaker} frowned. “I prepared,” she said. “You caught me off guard before.”',
        'Her eyes narrowed. “I do not like being caught off guard.”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {label.casefold(): {'label': label} for label in ('Rina Vale', 'Vale', 'Voss', 'Ivo')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': 'rina vale' if index == 0 else None,
         'basis': 'explicit_reporting_clause' if index == 0 else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(
        blocks, {block.id: index for index, block in enumerate(blocks)},
        {block.id: 0 for block in blocks}, roles, fragments)
    found = list(witnessed_dialogue_followthrough(sequence))
    if change_actor:
        assert found == []
    else:
        (assigned, proof, _), = found
        assert assigned == [(fragments[-1], 'rina vale')]
        assert [part['block'] for part in proof] == ['0', '1', '2']


@pytest.mark.parametrize('depiction', ['Ivo', 'Nolan'])
def test_parting_snort_requires_same_named_actor_on_both_sides(depiction):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_reactions import witnessed_dialogue_followthrough

    line = f'Then Ivo hesitated. Snorted. “You are such a pain to train with, Mira.” {depiction} left.'
    block = Block('turn', line, {})
    roles = {label.casefold(): {'label': label} for label in ('Ivo', 'Nolan', 'Mira')}
    fragment = {'scene': 0, 'continued': False, 'speaker': None,
                'parts': [{'block': 'turn', 'start': line.index('“'), 'end': line.index('”') + 1}]}
    sequence = SourceSequence([block], {'turn': 0}, {'turn': 0}, roles, [fragment])
    found = list(witnessed_dialogue_followthrough(sequence))
    if depiction == 'Ivo':
        (assigned, _, _), = found
        assert assigned == [(fragment, 'ivo')]
    else:
        assert not found


def test_choked_off_interjection_retains_the_named_speaker():
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_reactions import witnessed_dialogue_followthrough

    lines = ['“Look!” said Mira, wide-eyed. “He’s—he’s—”', 'She choked off. “Oh…”']
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': 'mira' if index == 0 else None,
         'basis': 'explicit_reporting_clause' if index == 0 else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {'0': 0, '1': 1}, {'0': 0, '1': 0},
                              {'mira': {'label': 'Mira'}}, fragments)
    (assigned, proof, _), = witnessed_dialogue_followthrough(sequence)
    assert assigned == [(fragments[-1], 'mira')]
    assert [part['block'] for part in proof] == ['0', '1']


@pytest.mark.parametrize('matching', [False, True])
def test_introductions_reactions_and_lesson_titles_need_exact_source_witnesses(matching):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_arrivals import witnessed_introduced_leader_greetings
    from audiobook.dialogue_companion_turns import witnessed_shared_success_reactions
    from audiobook.dialogue_continuity import witnessed_shortened_lesson_titles

    introduced = 'Nils' if matching else 'Otto'
    two_observers = 'They both perked up at the same time.' if matching else 'The crowd looked around.'
    first_item = 'Steady Hands' if matching else 'Quick Feet'
    fixtures = [
        (witnessed_introduced_leader_greetings, [
            '“Friends,” said Hana. “Our teams are ready!”',
            f'He gestured to his left, smiling. “It will be led by {introduced} Larsson of the North Club!”',
            'Nils was the only person in riding clothes; he waved. “Hi!”',
        ], [('2', 'nils')]),
        (witnessed_shared_success_reactions, [
            two_observers,
            'Hana grinned. “Wonderful!”',
            'Nils gasped. Then beamed. “She did it!”',
        ], [('2', 'nils')]),
        (witnessed_shortened_lesson_titles, [
            '“The manual was divided into two parts,” said the Mountain Sage in a dry voice. '
            '“Steady Hands. Quick Feet.”',
            f'“The first part,” said the Sage, saying the words like a teacher. “Is {first_item}!”',
        ], [('1', 'mountain'), ('1', 'mountain')]),
    ]
    for check, lines, expected in fixtures:
        blocks = [Block(str(pos), line, {}) for pos, line in enumerate(lines)]
        roles = {'hana': {'label': 'Hana'}, 'nils': {'label': 'Nils'},
                 'mountain': {'label': 'the Mountain Sage'}, 'sage': {'label': 'the Sage'}}
        fragments = []
        for pos, line in enumerate(lines):
            for part, match in enumerate(re.finditer('“[^”]+”', line)):
                owner = None
                if part == 0:
                    if 'said Hana' in line:
                        owner = 'hana'
                    elif 'said the Mountain Sage' in line:
                        owner = 'mountain'
                    elif 'said the Sage' in line:
                        owner = 'sage'
                fragments.append({'scene': 0, 'continued': False, 'speaker': owner,
                                  'basis': 'explicit_reporting_clause' if owner else None, 'id': f'{pos}/{part}',
                                  'parts': [{'block': str(pos), 'start': match.start(), 'end': match.end()}]})
        sequence = SourceSequence(
            blocks, {block.id: pos for pos, block in enumerate(blocks)},
            {block.id: 0 for block in blocks}, roles, fragments)
        result = list(check(sequence))
        if matching:
            (owners, proof, _), = result
            assert [(fragment['parts'][0]['block'], role) for fragment, role in owners] == expected
            assert [part['block'] for part in proof] == list(map(str, range(len(lines))))
        else:
            assert result == []


@pytest.mark.parametrize('two_reporters', [False, True])
def test_broadcast_signoff_requires_unique_named_owner_and_separate_cohost(two_reporters):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_interviews import witnessed_broadcast_remarks

    lines = [
        'The reporters were at it again. “The race starts now. This is Mira Quinn for Evening City News, stay tuned!”',
        '“We have a special guest today,” said the male reporter. “Say hello!”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {'mira': {'label': 'Mira'}, 'reporter': {'label': 'the male reporter'}}
    if two_reporters:
        roles['mira ross'] = {'label': 'Mira Ross'}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': 'reporter' if index else None,
         'basis': 'explicit_reporting_clause' if index else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {'0': 0, '1': 1}, {'0': 0, '1': 0}, roles, fragments)
    found = list(witnessed_broadcast_remarks(sequence))
    if two_reporters:
        assert found == []
    else:
        (assigned, proof, _), = found
        assert assigned == [(fragments[0], 'mira')]
        assert [item['block'] for item in proof] == ['0', '1']


@pytest.mark.parametrize('term_in_catalog', ['Interstellar', 'Interregional'])
def test_split_italic_reaction_is_joined_only_when_the_menu_lists_the_term(term_in_catalog):
    from audiobook.dialogue_marked_decisions import witnessed_marked_decisions

    thought = 'Hold on. Interstellar?'
    spans = [(0, 8), (9, len(thought))]
    locator = {'inline_semantics': [
        {'kind': 'font_style', 'style': 'italic', 'source_start': start, 'source_end': end}
        for start, end in spans
    ]}
    lines = [
        'Beneath a section marked Locked were—',
        f'Training Zones, {term_in_catalog} Teleportation Gateway...',
        thought,
        'The implications were a little mind-boggling.',
        '“Has anyone found a phone?”',
        'The teenager waited.',
        'Her friends stayed quiet.',
        'No one answered her. Ivo sighed.',
        'He directed his attention to the map option.',
    ]
    blocks = [Block(str(index), line, locator if index == 2 else {}) for index, line in enumerate(lines)]
    scenes = {block.id: 0 for block in blocks}
    roles = {'ivo': {'label': 'Ivo'}, 'sana': {'label': 'Sana'}}
    teen = {'speaker': 'sana', 'parts': [{'block': '4', 'start': 0, 'end': len(lines[4])}]}
    found = list(witnessed_marked_decisions(
        blocks, scenes, roles, [teen], {}, {}, private_reflections=True))
    if term_in_catalog == 'Interstellar':
        (scene, owner, parts, _, proof), = found
        assert scene == 0 and owner == 'ivo'
        assert parts == [{'block': '2', 'start': 0, 'end': len(thought)}]
        assert [item['block'] for item in proof] == list(map(str, range(len(lines))))
    else:
        assert not found
@pytest.mark.parametrize('last_listener', ['Dane','Ivo'])
def test_repeated_questions_stay_with_the_witnessed_listener_after_a_third_voice(last_listener):
    texts = [
        'He tried to explain. “I’ll believe it when I see it,” Lina told him.',
        '“Really,” he said.',
        '“Hmm,” said Lina. “Maybe we should try it together.”',
        'Dane blinked. “Because… teamwork?”',
        '“Because if you go down, we’d be in danger,” she said. “You always help us.”',
        '“…What?”',
        '“You do it all the time,” said Lina. “You do it for all of us.”',
        'Nolan nodded. “Yup!”',
        '“…What?”',
        '“You would just refuse to lose,” She nodded sagely.',
        '“That doesn’t make sense.”',
        '“I don’t get it either, honestly.”',
        f'“…” {last_listener} sighed.',
    ]
    doc = Document('The path','text','three-companions-witnessed-replies',[
        Block(str(i),text,{}) for i,text in enumerate(texts)])
    policy = {'full_cast':{'roles':{name.casefold():{'label':name} for name in ('Dane','Lina','Nolan','Ivo')}}}
    before,after = [plan(doc,policy,rule_revision=rev)
                    for rev in ('faithful-528','faithful-529')]
    old,new = [p['full_cast']['quotation_fragments'] for p in (before,after)]
    assert [q['parts'] for q in new] == [q['parts'] for q in old]
    if last_listener == 'Dane':
        found = {q['parts'][0]['block']:q['speaker'] for q in new}
        assert [found[str(i)] for i in (1,3,5,7,8,9,11)] == ['dane','dane','dane','nolan','dane','lina','lina']
    else:
        assert new == old


@pytest.mark.parametrize('requested_item',['apple','plum'])
def test_a_pupils_hint_and_plea_refer_to_the_same_item(requested_item):
    passages = {
        'restraint':'Leo gasped. He ran to take it when Mara caught him by the sleeve. “Wait!” she said. “Stay there.”',
        'surprise':'“What?” said Leo.',
        'question':'She put her hands on her hips. “What is rule number one?”',
        'answer':'“Ummmm.” He frowned. “Look for a trap,” said Leo. “Always check.”',
        'watching':'He watched her closely.',
        'grade':'“Correct!” said Mara, nodding.',
        'reaction':'Leo beamed.',
        'instruction':'“Don’t get too excited yet. There is more.” She pointed to the apple. “So.”',
        'hesitation':'“Ummmm,” said Leo.',
        'checking':'He studied the shape in front of them.',
        'focus':'He thought quietly.',
        'confused':'After a while—“I cannot see it.” he said quietly.',
        'feedback':'“Hmm.” Mara frowned at him. “Does the light look strange?”',
        'request':'“…Ummmm,” said Leo. After a while—“…can I have a hint?”',
        'hint':'“Okay then. Look around the apple.”',
        'plea':f'“Can I eat the {requested_item} first?” he said hopefully. “It will help me think!”',
        'refusal':'“Nope.”',
        'complaint':'“Aww…”',
        'discovery':'A few moments passed. Leo was trying as hard as he could. Then—“Ohhhh!” he gasped. “It has a shadow!”',
        'checks':'He pointed at the shadow and looked at Mara hopefully.',
        'reward':'“Correct!” said Mara. She rewarded him with a smile. Leo was beaming again.',
        'learning':'“I’m learning!” he said to Eli. He was very proud of himself.',
    }
    document = Document('The orchard','text','witnessed-item-lesson',
                        [Block(key,source,{}) for key,source in passages.items()])
    roles = {name.casefold():{'label':name} for name in ('Mara','Leo','Eli')}
    saved = plan(document,{'full_cast':{'roles':roles}})
    quotes = {}
    for fragment in saved['full_cast']['quotation_fragments']:
        quotes.setdefault(fragment['parts'][0]['block'],[]).append(fragment)
    assert [quote['speaker'] for quote in quotes['instruction']]==['mara','mara']
    assert quotes['question'][0]['speaker']=='mara'
    assert quotes['learning'][0]['speaker']=='leo'
    for prose in ('she pointed','he said hopefully','he was very proud'):
        narration, = [line for line in saved['utterances'] if prose in line['text'].casefold()]
        assert narration['cast']['speaker']=='narrator'
    if requested_item=='plum':
        assert not quotes['hint'][0].get('attribution_witness')
        return
    for block, index, owner in (('feedback',0,'mara'),('hint',0,'mara'),('plea',1,'leo'),
                                ('refusal',0,'mara'),('complaint',0,'leo'),('discovery',1,'leo')):
        assert quotes[block][index]['speaker']==owner
        assert quotes[block][index]['attribution_witness']['kind']=='exchange'




@pytest.mark.parametrize('listener', ['Ivo', 'Nils'])
def test_sure_belongs_to_the_other_person_when_they_are_left_alone(listener):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_reassurance import witnessed_companion_and_crew_replies

    lines = [
        'Which left just the two of them standing there.',
        f'Nils turned to {listener} beaming. “I’m a good boy!”',
        '“... Sure.”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Nils', 'Ivo')}
    quotations = [
        {'scene': 0, 'continued': False, 'speaker': None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {'0': 0, '1': 1, '2': 2}, {'0': 0, '1': 0, '2': 0}, roles, quotations)
    found = list(witnessed_companion_and_crew_replies(sequence))
    if listener == 'Ivo':
        (assigned, proof, _), = found
        assert assigned == [(quotations[-1], 'ivo')]
        assert [part['block'] for part in proof] == ['0', '1', '2']
    else:
        assert not found


@pytest.mark.parametrize('same_listener', [True, False])
def test_repeated_shirt_tug_links_both_questions_only_to_the_identified_companion(same_listener):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_companion_turns import witnessed_companion_questions

    listener = 'Ivo' if same_listener else 'Nolan'
    lines = [
        'After a while, he felt a little tug on the back of his shirt.',
        '“Um Ivo? Do you think we’re past the clouds?”',
        'He nodded.',
        'They kept climbing.',
        'The cold set in.',
        'They were getting close.',
        f'He felt another little tug on the back of his shirt. “Um {listener}?” It was Mira again, feeling nervous. '
        'Even more than usual. “Do you think that’s the Final Boss?”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Mira', 'Nolan')}
    quotations = [
        {'scene': 0, 'continued': False, 'speaker': None,
         'parts': [{'block': str(index), 'start': m.start(), 'end': m.end()}]}
        for index, line in enumerate(lines) for m in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {block.id: index for index, block in enumerate(blocks)},
                              {block.id: 0 for block in blocks}, roles, quotations)
    witnessed = list(witnessed_companion_questions(sequence))
    if same_listener:
        (assigned, proof, _), = witnessed
        assert assigned == [(quote, 'mira') for quote in quotations]
        assert [item['block'] for item in proof] == [str(index) for index in range(len(lines))]
    else:
        assert witnessed == []


def test_review_ticket_follows_the_retired_scoped_role_by_id():
    from audiobook.cast_ticket_check import _speaker_result
    from audiobook.core import digest

    text = 'We can fight too.'
    blocks = {'line': {'source': text}}
    decisions = {'line': {'spoken': text}}
    roles = {'named': {'label': 'Simon'}, 'other': {'label': 'the man'}}
    ticket = {'expected': {'id': 'retired', 'label': 'the man'},
              'parts': [{'block': 'line', 'start': 0, 'end': len(text), 'sha256': digest(text.encode())}]}
    links = [{'kind': 'alias', 'from_role': 'retired', 'role': 'named'}]
    readings = {'line': [(0, len(text), 'named')]}
    assert _speaker_result(ticket, roles, blocks, decisions, readings, links)['status'] == 'already_correct'
    assert _speaker_result(ticket, roles, blocks, decisions, readings)['status'] == 'still_wrong'
    unrelated = {'line': [(0, len(text), 'other')]}
    assert _speaker_result(ticket, roles, blocks, decisions, unrelated, links)['status'] == 'still_wrong'


def test_identification_panel_links_the_man_only_to_the_name_used_in_address():
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_descriptive_speakers import named_descriptive_speakers

    lines = [
        '“Yeah, you! I’m talking to you!” said the man. He was red-faced.',
        'Simon Cole',
        'Essence Level 9',
        '“What were you thinking?”',
        '“Quiet, Simon,” said Mira. “Enough.”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {'descriptor': {'label': 'the man', 'scope_scene': 0},
             'simon': {'label': 'Simon'}, 'mira': {'label': 'Mira'}}
    anchors = {0: 'descriptor', 4: 'mira'}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': anchors.get(index),
         'basis': 'explicit_reporting_clause' if index in anchors else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    ordered = {block.id: index for index, block in enumerate(blocks)}
    scenes = dict.fromkeys(ordered, 0)
    source = SourceSequence(blocks, ordered, scenes, roles, fragments)
    (old, named, scene, proof, _), = named_descriptive_speakers(source, identification_panels=True)
    assert (old, named, scene) == ('descriptor', 'simon', 0)
    assert [part['block'] for part in proof] == list(ordered)
    assert not list(named_descriptive_speakers(source))


@pytest.mark.parametrize('returning_opponent', ['Marek', 'Nolan'])
def test_breathed_challenge_keeps_both_clauses_with_the_same_speaker(returning_opponent):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_confrontation import witnessed_continued_reported_turns

    lines = [
        'Marek chuckled. He paused briefly. He carefully pocketed his bloody handkerchief. “Tell me your name.”',
        '“Are we just going to talk?” breathed Ivo, grinning. “Or will you fight me?”',
        f'{returning_opponent} blinked— for a second, he looked taken aback, then he laughed. “A man of few words. Very well!”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Marek', 'Ivo', 'Nolan')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {'0': 0, '1': 1, '2': 2}, {'0': 0, '1': 0, '2': 0}, roles, fragments)
    found = list(witnessed_continued_reported_turns(sequence))
    if returning_opponent == 'Marek':
        (assigned, proof, _), = found
        assert assigned == [(fragments[1], 'ivo'), (fragments[2], 'ivo')]
        assert [part['block'] for part in proof] == ['0', '1', '2']
    else:
        assert not found


@pytest.mark.parametrize(('handoff', 'next_corner', 'ready_tag', 'second_opener', 'attributed'), [
    ('', 'red', 'she called.', '“', True),
    ('', 'red', 'she called.', '"', True),
    ('A second announcer took over. ', 'red', 'she called.', '“', False),
    ('', 'blue', 'she called.', '“', False),
    ('', 'red', 'said Mara.', '“', False),
])
def test_arena_presenter_stays_local_to_the_printed_bout(handoff, next_corner, ready_tag, second_opener, attributed):
    paragraphs = [
        '“Good evening, ladies and gentlemen!”',
        'There stood a hooded woman in the center of the ring. She wore a violet cloak. '
        '“Welcome to the opening bout. Are you ready?”',
        '“First, in the blue corner, here is Simon!”',
        f'{second_opener}And second, in the {next_corner} corner, here is Jules!”',
        'A cheer went up. “Jules! Jules!” Feet stamped against the boards.',
        handoff + 'The announcer stepped out as the audience fell quiet.',
        f'“Contestants, are you ready?” {ready_tag}',
        'Simon and Jules put up their hands.',
    ]
    document = Document('Ring night', 'text', 'arena-presenter-witness', [
        Block(str(index), text, {}) for index, text in enumerate(paragraphs)
    ])
    policy = {'full_cast': {'roles': {'mara': {'label': 'Mara'}}}}
    baseline, candidate = [plan(document, policy, rule_revision=rule)
                           for rule in ('faithful-530', 'faithful-531')]
    old, new = [result['full_cast']['quotation_fragments'] for result in (baseline, candidate)]
    assert [quote['parts'] for quote in new] == [quote['parts'] for quote in old]
    speakers = {row['id']: row for row in candidate['full_cast']['roles']}
    roles = [role for role in speakers.values() if role['label'] == 'Unnamed hooded arena announcer']
    if attributed:
        role, = roles
        assert role['scope_scene'] == new[0]['scene']
        assert [quote['parts'][0]['block'] for quote in new if quote['speaker'] == role['id']] == [
            '0', '1', '2', '3', '6',
        ]
        for quote in new:
            if quote['speaker'] == role['id']:
                assert [part['block'] for part in quote['attribution_witness']['parts']] == list('0123456')
        assert new[4]['speaker'] == old[4]['speaker']
        assert all(unit['cast']['speaker'] == 'narrator' for unit in candidate['utterances']
                   if any(part['block'] == '5' for part in unit['cast']['reading_parts']))
    else:
        assert not roles
        assert [quote['speaker'] for quote in new] == [quote['speaker'] for quote in old]


@pytest.mark.parametrize('named_fighter', [True, False])
def test_marked_biting_retort_requires_a_named_viewpoint(named_fighter):
    from audiobook.dialogue_direct_reactions import witnessed_combat_reactions

    thought = 'Oh, is that what we’re doing?'
    lead = 'It bit at him. '
    fighter = 'Ivo' if named_fighter else 'he'
    passage = (
        f'{lead}{thought} So he bit back, latched onto a flap of ear, and pulled. '
        f'The creature howled—with one last jerk {fighter} tore it clean off.')
    blocks = [
        Block('warning', 'Warning! Health under 50%', {}),
        Block('reaction', passage, {}),
        Block('action', 'He got his arms around its throat and firmed a chokehold.', {}),
    ]
    marks = ((len(lead), len(lead) + len(thought)),)
    scenes = {block.id: 0 for block in blocks}
    found = list(witnessed_combat_reactions(
        blocks, 1, 0, scenes, {'Ivo': 'ivo'}, passage, marks, encounter_reactions=True))
    assert found == ([('ivo', marks[0], 0, 2)] if named_fighter else [])


@pytest.mark.parametrize('reporter', ['Tomas', 'Soren'])
def test_narrated_back_clap_carries_the_reported_speakers_congratulations(reporter):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_confrontation import witnessed_encounter_dialogue

    line = (
        f'“You rascal,” said {reporter}, the burly Faction leader he’d met earlier. '
        'He was grinning ear to ear as he clapped his hand on his back. “You actually went and did it!”')
    block = Block('cheers', line, {})
    roles = {label.casefold(): {'label': label} for label in ('Tomas', 'Soren')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': 'tomas' if index == 0 else None,
         'basis': 'explicit_reporting_clause' if index == 0 else None,
         'parts': [{'block': block.id, 'start': match.start(), 'end': match.end()}]}
        for index, match in enumerate(re.finditer('“[^”]+”', line))
    ]
    source = SourceSequence([block], {block.id: 0}, {block.id: 0}, roles, fragments)
    found = list(witnessed_encounter_dialogue(source))
    if reporter == 'Tomas':
        (assigned, proof, _), = found
        assert assigned == [(fragments[1], 'tomas')]
        assert [part['block'] for part in proof] == ['cheers']
    else:
        assert not found


@pytest.mark.parametrize(('actor', 'given', 'matched'), [
    ('Mira', 'Mira', True),
    ('Mira', 'Clara', False),
    ('Someone', 'Mira', False),
])
def test_prepared_self_introduction_uses_its_already_named_speaker(actor, given, matched):
    source = f'{actor} cleared her throat. “I am {given} Hale. We are expected here.”'
    document = Document('Arrival', 'text', 'named-self-introduction', [Block('lead', source, {})])
    policy = {'full_cast': {'roles': {'mira': {'label': 'Mira'}, 'other': {'label': 'Mira Hale'}}}}
    old, new = [plan(document, policy, rule_revision=rule) for rule in ('faithful-532', 'faithful-533')]
    before, = old['full_cast']['quotation_fragments']
    after, = new['full_cast']['quotation_fragments']
    assert before['parts'] == after['parts']
    assert after['speaker'] == ('mira' if matched else before['speaker'])
    assert all(unit['cast']['speaker'] != 'mira' for unit in new['utterances']
               if any(part['start'] == 0 for part in unit['cast']['reading_parts']))


@pytest.mark.parametrize('actor', ['She', 'He'])
def test_waiting_companion_uses_consistent_pronouns_for_the_nap_reply(actor):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_companion_turns import witnessed_cavern_and_training_dialogue

    lines = [
        '“Oh dear,” said Mara. “What am I supposed to do?”',
        'He shrugged. “Wait?”',
        f'{actor} made a face. “I’ll take a nap,” she said. She sat down against the cave wall, drew up the cords of her hoodie.',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {'mara': {'label': 'Mara'}}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': 'mara' if index == 0 else None,
         'basis': 'explicit_reporting_clause' if index == 0 else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {block.id: index for index, block in enumerate(blocks)},
                              {block.id: 0 for block in blocks}, roles, fragments)
    witnessed = list(witnessed_cavern_and_training_dialogue(sequence))
    if actor == 'She':
        (assignment, proof, _), = witnessed
        assert assignment == [(fragments[-1], 'mara')]
        assert [part['block'] for part in proof] == ['0', '1', '2']
    else:
        assert witnessed == []


@pytest.mark.parametrize('respondent', ['Eli', 'Mira'])
def test_destination_reply_keeps_the_inviter_when_the_listener_is_distinct(respondent):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_confrontation import witnessed_confrontation_with_onlookers

    lines = [
        '“Then come with me.”',
        '“What?”',
        '“Into the tunnel.”',
        f'In the silence that followed, you could hear {respondent} swallow. '
        'He choked out a laugh. “You’re joking.”',
        '“It’s clear,” said Mira, “according to you. Put your money where your mouth is.”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Eli', 'Mira')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': 'mira' if index == 4 else None,
         'basis': 'explicit_reporting_clause' if index == 4 else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {block.id: index for index, block in enumerate(blocks)},
                              {block.id: 0 for block in blocks}, roles, fragments)
    witnessed = list(witnessed_confrontation_with_onlookers(sequence))
    if respondent == 'Eli':
        (assigned, proof, _), = witnessed
        assert assigned == [(fragments[2], 'mira')]
        assert [part['block'] for part in proof] == ['0', '1', '2', '3', '4']
    else:
        assert witnessed == []


@pytest.mark.parametrize('laugher', ['the Iron Crow', 'Ivo'])
def test_named_laughter_after_a_nod_assigns_the_remark_to_the_opponent(laugher):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_confrontation import witnessed_threats_and_safety_appeals

    lines = [
        '“That’s right,” said Ivo.',
        '“And you’re alone. All alone!”',
        'Ivo nodded.',
        f'Then {laugher} started to giggle, to his surprise. Giggles turned to laughter, rather loud. “That is incredible!”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {'ivo': {'label': 'Ivo'}, 'iron-crow': {'label': 'the Iron Crow'}}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': 'ivo' if index == 0 else None,
         'basis': 'explicit_reporting_clause' if index == 0 else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {block.id: index for index, block in enumerate(blocks)},
                              {block.id: 0 for block in blocks}, roles, fragments)
    witnessed = list(witnessed_threats_and_safety_appeals(sequence))
    if laugher == 'the Iron Crow':
        (assigned, proof, _), = witnessed
        assert assigned == [(fragments[1], 'iron-crow')]
        assert [part['block'] for part in proof] == ['0', '1', '2', '3']
    else:
        assert witnessed == []


@pytest.mark.parametrize('awakened', ['Nora', 'Ivo'])
def test_waking_dialogue_follows_the_named_sleeper_instead_of_the_observer(awakened):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_companion_turns import witnessed_companion_check_ins

    lines = [
        f'Ivo was sitting against the cabin wall, thinking about his choices, when {awakened} woke.',
        'He heard her groan. She rubbed her eyes, blinking at the light.',
        '“What happened?” she croaked. “I feel awful.”',
        '“You’re awake.” Relief flooded him.',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Nora', 'Ivo')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {block.id: index for index, block in enumerate(blocks)},
                              {block.id: 0 for block in blocks}, roles, fragments)
    witnessed = list(witnessed_companion_check_ins(sequence))
    if awakened == 'Nora':
        (assigned, proof, _), = witnessed
        assert assigned == [(fragment, 'nora') for fragment in fragments[:2]]
        assert [part['block'] for part in proof] == ['0', '1', '2', '3']
    else:
        assert witnessed == []


@pytest.mark.parametrize('marked', [True, False])
def test_solo_decision_requires_the_printed_style_and_witnessed_action(marked):
    text = "Let's even the odds."
    inline = [{'source_start': 0, 'source_end': len(text), 'kind': 'font_style', 'style': 'italic', 'source': text}]
    passages = [
        Block('entry', 'Ivo peered in, scratching his head.', {}),
        Block('deliberation', 'He was going to save all his Law stuff for one big binge, too.', {}),
        Block('decision', text, {'inline_semantics': inline} if marked else {}),
        Block('action', "He took out the two Fire Law Fruit he'd got and downed them.", {}),
    ]
    document = Document('The cavern', 'text', 'witnessed-solo-decision', passages)
    policy = {'full_cast': {'roles': {'ivo': {'label': 'Ivo'}}}}
    result = plan(document, policy, rule_revision='faithful-535')
    spoken, = [line for line in result['utterances'] if line['text'] == text]
    assert spoken['cast']['speaker'] == ('ivo' if marked else 'narrator')


@pytest.mark.parametrize('witnessed_weapon', [True, False])
def test_unquoted_question_uses_the_named_character_only_in_the_witnessed_weapon_context(witnessed_weapon):
    thought = 'Did Hector count?'
    opening = 'He never played characters that fought with chains before.' if witnessed_weapon else 'He considered his options.'
    body = f'{opening} {thought} He was skeptical they could actually be used to fight.'
    document = Document('The new weapon', 'text', 'witnessed-unquoted-question', [
        Block('consideration', body, {}),
        Block('summons', 'He could feel them there, like a new limb, waiting. So he called them.', {}),
        Block('named-observation', 'The links glinted like the blackest thing Ivo had ever seen; it was uncanny.', {}),
    ])
    result = plan(document, {'full_cast': {'roles': {'ivo': {'label': 'Ivo'}}}}, rule_revision='faithful-536')
    spoken = [line for line in result['utterances'] if line['cast']['speaker'] == 'ivo']
    assert [line['text'] for line in spoken] == ([thought] if witnessed_weapon else [])


@pytest.mark.parametrize('addressed',['Hugo','Owen'])
def test_a_returning_helper_is_confirmed_by_the_hosts_address(addressed):
    lines = [
        '“Well,” said Owen, “Hugo tells me you helped at the gate.”',
        'The door opened, and in came the boy in question, carrying a tray of hot tea. '
        'He set it down. “For you, sir—fresh off the stove!”',
        '“Thank you,” said Dane.',
        'Then the boy just stood there awkwardly. “Sir,” he said again, '
        '“Actually, this is kind of embarrassing.” He flushed. “Could we have a spar?”',
        f'“Later, {addressed}!” snapped Owen. “We’re in the middle of something.”',
    ]
    document = Document('The visit','text','witnessed-helper',
                        [Block(str(i),text,{}) for i,text in enumerate(lines)])
    roles = {name.casefold():{'label':name} for name in ('Hugo','Owen','Dane')}
    reading = plan(document,{'full_cast':{'roles':roles}})
    helper = [row for row in reading['full_cast']['quotation_fragments']
              if row['parts'][0]['block'] in ('1','3')]
    assert len(helper)==4
    if addressed=='Hugo':
        assert all(row['speaker']=='hugo' and row['attribution_witness']['kind']=='exchange' for row in helper)
    else:
        assert all(not row.get('attribution_witness') for row in helper)
    thanks, = [row for row in reading['full_cast']['quotation_fragments'] if row['parts'][0]['block']=='2']
    assert thanks['speaker']=='dane'


@pytest.mark.parametrize('interrupts', [False, True])
def test_companion_buys_time_for_the_named_runner(interrupts):
    lines = [
        'Dale felt his injured leg buckle under him.',
        'The opening was nearly in reach.',
        'The stones shifted underfoot.',
        'He tried to keep moving.',
        'He stumbled into the passage.',
        'The two of them stopped against the wall.',
        'Cleo staggered out from him.',
        '“Are you hurt?” he asked.',
        'She nodded.',
        '“We can’t keep running,” said Cleo, shivering.',
        '“We will.”',
        '“No, I mean—we should stay and stand our ground.”',
        'He considered it.',
        'New lights swept across the hillside.' if not interrupts else 'Ned stepped in behind them.',
        '“There’s no time,” he said. “I need time to set up first.”',
        '“I’ll give you time!” she insisted. “I’ll hold them.”',
        '“How?”',
        '“Through that archway!” She pointed toward the door. “I’ll hold them here while you work.”',
        'She could see the doubt in his face.',
        '“Trust me!” she said, so fiercely he was taken aback. “We have to try.”',
        'He hesitated. Then nodded. “I trust you.”',
        '“How long do you need?”',
        '“Fifteen seconds.” Fifteen was cutting it close, but he could make it work.',
        'The archway loomed ahead, and Cleo nodded to him. “Go!”',
    ]
    doc = Document('The passage','epub','companion-buys-time',[
        Block(str(i),line,{}) for i,line in enumerate(lines)
    ])
    recipe = {'roles':{name.lower():{'label':name} for name in ('Dale','Cleo','Ned')}}
    old,new = [plan(doc,{'full_cast':recipe},rule_revision=rule) for rule in ('faithful-536','faithful-537')]
    before,after = (entry['full_cast']['quotation_fragments'] for entry in (old,new))
    assert [row['parts'] for row in before]==[row['parts'] for row in after]
    expected = {'10':['dale'],'11':['cleo'],'14':['dale','dale'],'16':['dale'],'20':['dale'],'22':['dale']}
    for key,owners in expected.items():
        current = [row for row in after if row['parts'][0]['block']==key]
        if interrupts and int(key)>=14:
            assert current==[row for row in before if row['parts'][0]['block']==key]
        else:
            assert [row['speaker'] for row in current]==owners
    assert all(unit['cast']['speaker']=='narrator' for unit in new['utterances'] if 'He hesitated' in unit['text'])


@pytest.mark.parametrize('alternates_actors', [True, False])
def test_uncredited_recording_uses_the_named_actor_in_the_original_exchange(alternates_actors):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_callbacks import uncredited_recorded_reply_owner

    warning_actor = 'she' if alternates_actors else 'he'
    lines = [
        'Ivo chucked his Axes right after. The shadow fell.',
        'The scene grew quiet.',
        'Then his Axes caught up, and finished off Nolan for good.',
        'He looked to Mara, who gave him a sheepish grin.',
        f'“Well,” {warning_actor} said, “Now they’ll really start coming for you.”',
        '“Let them,” he said. He licked his lips. “I’ll be ready for them next time.”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Mara', 'Nolan')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {block.id: index for index, block in enumerate(blocks)},
                              {block.id: 0 for block in blocks}, roles, fragments)
    result = uncredited_recorded_reply_owner(fragments[-1], sequence)
    if alternates_actors:
        owner, proof = result
        assert owner == 'ivo'
        assert [part['block'] for part in proof] == [str(index) for index in range(len(lines))]
    else:
        assert result is None


@pytest.mark.parametrize('scheduling_speaker', ['Nolan', 'Mara'])
def test_request_for_a_proposal_stays_with_the_other_participant(scheduling_speaker):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_reassurance import witnessed_rescuer_and_companion_replies

    lines = [
        '“Listen,” said Mara. “I have heard the story.” She waited a moment. “I’ll need to see it for myself.”',
        '“What, then?”',
        '“A duel,” she said. “Friendly duel. We can use practice swords.”',
        'Nolan thought about it. He supposed it was reasonable. “At dawn?”',
        f'“At dawn,” said {scheduling_speaker}. They shook firmly on it.',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Mara', 'Nolan')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': {0: 'mara', 4: scheduling_speaker.casefold()}.get(index),
         'basis': 'explicit_reporting_clause' if index in (0, 4) else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {block.id: index for index, block in enumerate(blocks)},
                              {block.id: 0 for block in blocks}, roles, fragments)
    witnessed = list(witnessed_rescuer_and_companion_replies(sequence))
    if scheduling_speaker == 'Mara':
        (assigned, proof, _), = witnessed
        assert assigned == [(fragments[3], 'nolan')]
        assert [part['block'] for part in proof] == [str(index) for index in range(len(lines))]
    else:
        assert witnessed == []


@pytest.mark.parametrize('response_name', ['Nolan', 'Ivo'])
def test_old_mans_followup_belongs_to_the_named_reporter(response_name):
    from audiobook.cast_sequence import SourceSequence
    from audiobook.dialogue_identified_exchanges import witnessed_survivor_and_winter_replies

    lines = [
        '“All we know,” said Nolan, “is that they had escape portals on them. Their whole teams got wiped.”',
        'The old man shrugged. “Who knows? Could be they just saved their own hides. The rest might be alive.”',
        'Ivo took a sip of the tea. “How many teams went in?”',
        f'“At least… say… fifteen?” said {response_name}. “More might come.”',
    ]
    blocks = [Block(str(index), line, {}) for index, line in enumerate(lines)]
    roles = {name.casefold(): {'label': name} for name in ('Ivo', 'Nolan')}
    fragments = [
        {'scene': 0, 'continued': False, 'speaker': {0: 'nolan', 3: response_name.casefold()}.get(index),
         'basis': 'explicit_reporting_clause' if index in (0, 3) else None,
         'parts': [{'block': str(index), 'start': match.start(), 'end': match.end()}]}
        for index, line in enumerate(lines) for match in re.finditer('“[^”]+”', line)
    ]
    sequence = SourceSequence(blocks, {block.id: index for index, block in enumerate(blocks)},
                              {block.id: 0 for block in blocks}, roles, fragments)
    witnessed = list(witnessed_survivor_and_winter_replies(sequence))
    if response_name == 'Nolan':
        (assigned, proof, _), = witnessed
        assert assigned == [(fragments[2], 'nolan')]
        assert [part['block'] for part in proof] == [str(index) for index in range(len(lines))]
    else:
        assert witnessed == []
