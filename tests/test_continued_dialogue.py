from copy import deepcopy

import numpy as np
import pytest

from audiobook import continued_dialogue, jobs
from audiobook.backend import validate_pcm
from audiobook.core import RATE, Store, digest
from audiobook.importers import inspect
from audiobook.planner import plan
from audiobook.pronunciation import name_spelling_groups, words


def test_direct_address_spelling_requires_the_same_attested_pronunciation_and_site():
    exact_fragment = continued_dialogue.exact_fragment
    forms = name_spelling_groups()['phillipps']
    assert forms[0]=='phillipps'
    assert exact_fragment('Phillipps,',[{'word':'phillips'}],forms)
    assert exact_fragment('Phillipps,',[{'word':'philipps'}],forms)
    assert not exact_fragment('Phillipps,',[{'word':'philips'}],forms)
    assert not exact_fragment('Phillipps,',[{'word':'phillip'}],forms)
    assert not exact_fragment('Thank you, Phillipps.',[
        {'word':'thank'},{'word':'you'},{'word':'phillips'}],forms)

@pytest.mark.parametrize(('note','pickup','combined'), [
    ('(he counted on his fingers)','five days. Then I left.',True),
    ('(he counted on his fingers)','5 days. Then I left.',True),
    ('(he counted on her fingers)','five days. Then I left.',False),
    ('(he counted on his fingers)','Bad days. Then I left.',False),
    ('(Ada said “five days”)','five days. Then I left.',False),
])
def test_parenthetical_narrator_action_keeps_actor_time_phrase(tmp_path,note,pickup,combined):
    path = tmp_path/'time.txt'
    path.write_text(f'The artilleryman said, “I haven’t seen them—” {note} “{pickup}”',encoding='utf-8')
    document = inspect(path)
    before = plan(document,{'full_cast':{}},rule_revision='faithful-179')
    reading = plan(document,{'full_cast':{}})
    assert words(' '.join(unit['text'] for unit in before['utterances']))==words(
        ' '.join(unit['text'] for unit in reading['utterances']))
    assert not list(continued_dialogue.source_turns(before,23))
    assert not list(continued_dialogue.source_turns(reading,23))
    edges = list(continued_dialogue.source_turns(reading))
    if not combined:
        assert not edges
        return
    first,last,edge = edges.pop()
    assert not edges
    assert first['cast']['speaker']==last['cast']['speaker']!='narrator'
    assert edge['parts']==['I haven’t seen them—',pickup.split(' Then ')[0]]
    narrator = next(unit for unit in reading['utterances'] if unit['id']==edge['reporter'])
    assert narrator['text']==note and narrator['cast']['label']=='Narrator'
    assert jobs.planned_request({},narrator,None)[0]=='he counted on his fingers'
    assert reading['utterances'][-1]['text']=='Then I left.”'


@pytest.mark.parametrize('format',['txt','pdf'])
def test_named_listener_resumes_around_the_narrators_explanation(tmp_path,format):
    path = tmp_path/f'town.{format}'
    introduction = '‘Say, rather,’ interposed Miss Wilson, ‘that Mr. Markham feels he should stay.’'
    direction = ('I observed to Miss Wilson, that it would perhaps be better to call again tomorrow, '
                 'when I should be sure to find him at home.')
    reply = ('‘Oh, no!’ said she; ‘if you wait a minute, he will be sure to come; for he has business at L—’ '
             '(that was our market-town), ‘and will require a little refreshment before he goes.’')
    if format=='pdf':
        from textwrap import wrap
        from reportlab.pdfgen import canvas

        pdf = canvas.Canvas(str(path),pagesize=(530,360))
        pdf.setFont('Times-Roman',11)
        y = 300
        for paragraph in (introduction,direction,reply):
            for line in wrap(paragraph,90,break_on_hyphens=False,break_long_words=False):
                pdf.drawString(42,y,line)
                y -= 14
            y -= 13
        pdf.save()
    else:
        path.write_text('\n\n'.join((introduction,direction,reply)),encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    first,last,edge = next((a,b,link) for a,b,link in continued_dialogue.source_turns(reading)
                          if 'refreshment' in b['text'])
    assert first['cast']['label']==last['cast']['label']=='Miss Wilson'
    assert edge['parts']==['if you wait a minute, he will be sure to come; for he has business at L—',
                           'and will require a little refreshment before he goes.']
    narrator = next(unit for unit in reading['utterances'] if unit['id']==edge['reporter'])
    assert narrator['text']=='(that was our market-town),'
    assert jobs.planned_request({},narrator,None)[0]=='that was our market-town,'
    fragment = next(row for row in reading['full_cast']['quotation_fragments'] if row.get('basis')=='cast_exchange'
                    and row['speaker']==first['cast']['speaker'])
    assert fragment['attribution_witness']['kind']=='exchange'


@pytest.mark.parametrize('intervening',[False,True])
def test_recognized_listener_owns_pronoun_replies_until_another_person_enters(tmp_path,intervening):
    path = tmp_path/'garden.txt'
    change = 'Another man joined us. ' if intervening else ''
    path.write_text('I recognised him at the same moment.\n\n'
                    '“You are the artilleryman who came into my garden.”\n\n'
                    '“Good luck!” he said. “We are lucky ones!” He put out a hand, and I took it. '
                    '“Have you seen any Martians?” I said.\n\n'+change+
                    '“They went away,” he said. “I haven’t seen them—” (he counted on his fingers) '
                    '“five days.”\n\n“Then we should leave,” said the artilleryman.',encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    edges = list(continued_dialogue.source_turns(reading))
    if intervening:
        assert not edges
    else:
        first,last,edge = edges.pop()
        assert not edges and first['cast']['label']==last['cast']['label']=='the artilleryman'
        assert edge['parts']==['I haven’t seen them—','five days.']


def test_repeated_words_report_preserves_the_preceding_thought():
    from audiobook.core import Block, Document

    text = ('“I had hoped,” said Anna, “to be there before dark.” '
            'She had repeated her own words: “Before dark.”')
    document = Document('Story','text','edition',[Block('body',text,{})])
    before = plan(document,{'full_cast':{}},rule_revision='faithful-180')
    reading = plan(document,{'full_cast':{}})
    first,last,echo = reading['full_cast']['quotation_fragments']
    assert first['speaker']==last['speaker'] and echo['speaker'] is None
    assert {role['label'] for role in reading['full_cast']['roles']}=={'Narrator','Anna'}
    assert text[last['mention']['start']:last['mention']['end']]=='Anna'
    assert [quote['parts'] for quote in before['full_cast']['quotation_fragments']]==[
        quote['parts'] for quote in (first,last,echo)]
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(text)
    assert not list(continued_dialogue.source_turns(before))
    (_,_,edge), = continued_dialogue.source_turns(reading)
    assert edge['parts']==['I had hoped,','to be there before dark.']


@pytest.mark.parametrize(('text','quote','name'), [
    ('Grimsby repulsed him with a solemn wave of the hand, and then turning to me, continued, with the '
     'same drawling tones and strange uncertainty of utterance and heavy gravity of aspect as before: '
     '‘But as I was saying, Mrs. Huntingdon, it is not for you to judge.’',
     'But as I was saying', 'Grimsby'),
    ('After discussing prices during tea with Mr. Featherstone Caleb rose to bid him good-by, and said, '
     '“I want to speak to you, Mary.”', 'I want to speak', 'Caleb'),
    ('We were going on in this way, when one morning at breakfast Mr.\nJarndyce received a letter, '
     'and looking at the superscription, said, “From Boythorn? Aye, aye!”', 'From Boythorn', 'Mr. Jarndyce'),
    ('Norwood was much too near; but Mr. Spenlow came to himself a little short of it, and said, '
     '“You must come in, Copperfield, and rest!”', 'You must come in', 'Mr. Spenlow'),
    ('Hodson laughed too, and then looking more grave and nodding his head, said, “Come inside.”',
     'Come inside', 'Hodson'),
    ('M. Riviere paused, and then added: “I will ask again tomorrow.”', 'I will ask again', 'M. Riviere'),
    ('Mary, turning to John, answered in a level voice, “Leave the window open.”',
     'Leave the window open', 'Mary'),
    ('Mary gave John the key, and he said, “We should leave now.”', 'We should leave now', None),
    ('Mary gave John the key, and John answered, “We should leave now.”', 'We should leave now', 'John'),
    ('Mary gave John the key, and it was reported that he said, “We should leave now.”',
     'We should leave now', None),
    ('Mary gave John the key, and turned away.\n\nLooking at the door, he said, “We should leave now.”',
     'We should leave now', None),
])
def test_preposed_action_uses_the_report_subject(tmp_path,text,quote,name):
    path = tmp_path/'reading.txt'
    path.write_text(text,encoding='utf-8')
    document = inspect(path)
    before = plan(document,{'full_cast':{}},rule_revision='faithful-178')
    reading = plan(document,{'full_cast':{}})
    full_cast = reading['full_cast']
    roles = {role['id']:role['label'] for role in full_cast['roles']}
    fragment, = full_cast['quotation_fragments']
    assert roles.get(fragment['speaker'])==name
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(
        ' '.join(unit['text'] for unit in before['utterances']))
    if name:
        assert fragment['basis']=='explicit_reporting_clause'
        assert any(unit['cast']['label']==name and words(unit['text'])[:len(words(quote))]==words(quote)
                   for unit in reading['utterances'])


@pytest.mark.parametrize('gap',[14,36])
def test_preposed_action_crosses_verified_native_pdf_lines(gap):
    from audiobook.core import Block, Document

    lines = ('Mr.', 'Jarndyce received a letter, and looking at the',
             'superscription, said, “From Boythorn? Aye, aye!”')
    blocks = [Block(f'b{i}',line,{'format':'pdf','page':1,'line':i+1,
              'rect':[54,720-i*gap,410,731-i*gap]}) for i,line in enumerate(lines)]
    reading = plan(Document('The letter','pdf','a'*64,blocks),{'full_cast':{}})
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(' '.join(lines))
    expected = {'Mr. Jarndyce'} if gap==14 else set()
    assert {role['label'] for role in reading['full_cast']['roles'] if role['label']!='Narrator'}==expected


@pytest.mark.parametrize(('text','actor','delivery'), [
    ('Both combatants saluted. The Colonel said quietly, "Engage!" and the two blades touched and tingled.',
     'The Colonel','murmured'),
    ('I drifted asleep. A voice shouted, “Fire away,” and I fainted and knew nothing more.',
     'A voice','forceful'),
])
def test_narrators_request_continues_around_the_owned_quote(tmp_path,monkeypatch,text,actor,delivery):
    from audiobook import quote_timing

    path = tmp_path/'narrator.txt'
    path.write_text(text,encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    opening,first,spoken,last = reading['utterances']
    assert [u['cast']['label'] for u in reading['utterances']]==['Narrator','Narrator',actor,'Narrator']
    assert words(' '.join(u['text'] for u in reading['utterances']))==words(text)
    assert not opening['cast']['evidence'] and first['cast']['kind']=='reporting_clause'
    assert spoken['cast']['delivery']==delivery
    assert not list(continued_dialogue.source_turns(reading,16))
    left,right,link = next(continued_dialogue.source_turns(reading))
    assert (left,right)==(first,last)
    assert link['parts']==[first['text'],last['text']]
    assert link['source']==[u['cast']['reading_parts'][0] for u in (first,spoken,last)]
    assert link['narrator_pickup']['utterance']==spoken['id']
    assert 'synthesis_options' not in link

    narrator = {'reference_sha256':'a'*64,'transcript':'The rain fell steadily.'}
    actor_voice = {**narrator,'reference_sha256':'b'*64}
    speaker = spoken['cast']['speaker']
    job = {'plan':reading,'voice':narrator,'cast_voices':{speaker:actor_voice},'backend':{},
           'continued_dialogue_contract':continued_dialogue.REVISION}
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    before = jobs.clip_key(spoken,job)
    continued_dialogue.bind(None,job)
    l,r = [continued_dialogue.selection(job,unit) for unit in (first,last)]
    assert l['binding']==r['binding'] and (l['side'],r['side'])==(0,1)
    assert l['revision']==r['revision']==17
    assert not continued_dialogue.selection(job,spoken) and jobs.clip_key(spoken,job)==before
    assert not continued_dialogue.selection(job,opening)
    job['cast_voices'][speaker] = narrator
    continued_dialogue.bind(None,job)
    assert not any(continued_dialogue.selection(job,unit) for unit in (first,spoken,last))


@pytest.mark.parametrize('shift',[0,15])
def test_preposed_narrator_report_requires_verified_native_pdf_line_wrap(shift):
    from audiobook.core import Block, Document

    lines = ('The principals saluted. The Colonel said',
             'quietly, “Engage!” and the two blades touched and tingled.',
             'Everybody watched.')
    blocks = [Block(f'b{i}',text,{'format':'pdf','page':1,'line':i+1,
              'rect':[54+(shift if i==1 else 0),720-i*14,410,731-i*14]}) for i,text in enumerate(lines)]
    doc = Document('The duel','pdf','a'*64,blocks)
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-172')
    after = plan(doc,{'full_cast':{}})
    assert not list(continued_dialogue.source_turns(before,16,document=doc.json()))
    assert [word for unit in after['utterances'] for word in words(unit['text'])]==words(' '.join(lines))
    links = list(continued_dialogue.source_turns(after,document=doc.json()))
    if shift:
        assert not links
        assert all(unit['cast']['label']=='Narrator' for unit in after['utterances'])
    else:
        _,_,edge = links.pop()
        assert edge['parts']==['The Colonel said quietly,','and the two blades touched and tingled.']
        assert [unit['cast']['label'] for unit in after['utterances']]==[
            'Narrator','Narrator','The Colonel','Narrator','Narrator']
        assert after['utterances'][2]['performance_candidate']['recipe']=='murmured'
        assert len({part['block'] for part in edge['source']})==2
        assert not links


@pytest.mark.parametrize('text', [
    'The Colonel said quietly, “Engage!” And the two blades touched and tingled.',
    'The Colonel said quietly, “Engage!”\n\nand the two blades touched and tingled.',
    'The Colonel said quietly, “Engage! I insist.” and the two blades touched and tingled.',
    'The Colonel said quietly, “Engage!” said Mary, and the two blades touched and tingled.',
    'The Colonel smiled, as much as to say, “Engage!” and the two blades touched and tingled.',
])
def test_narrator_pickup_requires_one_printed_sentence_and_its_directly_reported_turn(tmp_path,text):
    path = tmp_path/'not-a-pickup.txt'
    path.write_text(text,encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    assert not list(continued_dialogue.narrator_pickups(reading))


@pytest.mark.parametrize('opening,closing', [('"','"'),('‘','’'),('“','”')])
def test_direct_address_keeps_the_actors_complete_following_request(tmp_path,monkeypatch,opening,closing):
    from audiobook import full_cast, quote_timing

    path = tmp_path/'address.txt'
    path.write_text(
        f"{opening}My dear Rick,{closing} said Mr. Jarndyce, poking the fire, "
        f"{opening}I'll take an oath it is in the east. I can feel it already.{closing}",
        encoding='utf-8',
    )
    reading = plan(inspect(path),{'full_cast':{}})
    first,report,second = reading['utterances']
    assert [unit['cast']['label'] for unit in (first,report,second)]==[
        'Mr. Jarndyce','Narrator','Mr. Jarndyce']
    assert not list(continued_dialogue.source_turns(reading,14))
    voice = {'reference_sha256':'a'*64,'transcript':'That one is in the garden.'}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:voice)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    job = {'plan':reading,'backend':{},'continued_dialogue_contract':continued_dialogue.REVISION}
    before = jobs.clip_key(report,job)
    continued_dialogue.bind(None,job)
    a,b = [continued_dialogue.selection(job,unit) for unit in (first,second)]
    assert a['binding']==b['binding'] and (a['side'],b['side'])==(0,1)
    assert a['parts']==['My dear Rick,',"I'll take an oath it is in the east. I can feel it already."]
    assert a['reporter']==report['id']
    assert not continued_dialogue.selection(job,report) and jobs.clip_key(report,job)==before

    # A scoped retake of a saved group keeps the accepted partner address.
    first['seed'] = 43
    continued_dialogue.bind(None,job)
    assert not continued_dialogue.selection(job,first)
    assert continued_dialogue.selection(job,second)==b

    # A rules upgrade of separate takes must not start the group halfway in.
    old_job = {'plan':reading,'backend':{},'continued_dialogue_contract':15}
    continued_dialogue.bind(None,old_job)
    assert not continued_dialogue.selection(old_job,first)
    assert not continued_dialogue.selection(old_job,second)

    # A prior candidate under another reference is a different performance.
    changed = {**voice, 'reference_sha256':'b'*64}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:changed)
    continued_dialogue.bind(None,job)
    assert not continued_dialogue.selection(job,second)


@pytest.mark.parametrize('text', [
    '“Dear me,” said Walter, “I should have thought of that.”',
    '“My dear Rick!” said Walter. “I should have thought of that.”',
    '“My dear Rick,” said Walter. “I should have thought of that,” replied Gail.',
    '“My dear Rick,” said Walter in a whisper, “I should have thought of that.”',
    '“My dear Rick,” said Walter, “I should have thought of that, and—”',
])
def test_direct_address_does_not_bridge_another_source_or_delivery_boundary(tmp_path,text):
    path = tmp_path/'address.txt'
    path.write_text(text,encoding='utf-8')
    assert not list(continued_dialogue.source_turns(plan(inspect(path),{'full_cast':{}})))


@pytest.mark.parametrize('change',['none','different_instruction','inserted_event','frame_scope','neutral_fallback'])
def test_one_authored_direction_can_cover_the_complete_continued_thought(tmp_path,change):
    path = tmp_path/'directed.txt'
    path.write_text('“It would please me,” whispered Henry, “if you could stay. I have some news.”',
                    encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    first,tag,second = reading['utterances']
    for unit in (first,second):
        assert unit['cast']['delivery']=='whisper'
        unit['performance'] = {'synthesis':unit['text'],'instruction':'Whisper every word.','cfg_scale':1}
    if change=='different_instruction':
        second['performance']['instruction'] = 'Speak softly.'
    if change=='inserted_event':
        second['performance']['synthesis'] += ' (laugh)'
    if change=='frame_scope':
        second['performance']['frame_guidance'] = {'windows':[{'start_frame':2,'end_frame':5}]}
    if change=='neutral_fallback':
        second.pop('performance')
    assert not list(continued_dialogue.source_turns(reading,15))
    links = list(continued_dialogue.source_turns(reading))
    if change=='none':
        left,right,edge = links.pop()
        assert (left,right)==(first,second)
        assert edge['reporter']==tag['id']
        assert edge['parts']==['It would please me,','if you could stay. I have some news.']
        assert edge['synthesis_options']=={'instruction':'Whisper every word.','cfg_scale':1}
    assert not links


def test_direct_address_can_keep_the_same_whisper_instruction(tmp_path):
    path = tmp_path/'address.txt'
    path.write_text('“My dear Anne,” whispered Henry, “I know where the key is.”',encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    first,report,second = reading['utterances']
    for unit in (first,second):
        assert unit['cast']['delivery']=='whisper'
        unit['performance'] = {'synthesis':unit['text'],'instruction':'Whisper every word.','cfg_scale':1}
    left,right,edge = next(continued_dialogue.source_turns(reading))
    assert (left,right)==(first,second)
    assert edge['reporter']==report['id']
    assert edge['parts']==['My dear Anne,','I know where the key is.']
    assert edge['synthesis_options']['instruction']=='Whisper every word.'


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


@pytest.mark.parametrize('ending,joins',[('“--so long as I see you again,”',True),
                                       ('“Actually, I know where we should go,”',False),
                                       ('“so long as I see you again,”',False)])
def test_reported_interjection_keeps_the_other_character_and_every_narrator_take(tmp_path,monkeypatch,ending,joins):
    from audiobook import full_cast, quote_timing

    path = tmp_path/'exchange.txt'
    path.write_text('“I don’t mind where--” said Mira.\n\n'
                    '“The lane is dark,” said Owen.\n\n'
                    f'{ending} Mira added as an explanation.',encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    units = reading['utterances']
    first,tag,reply,second_tag,second,closing = units
    assert [unit['cast']['label'] for unit in units]==['Mira','Narrator','Owen','Narrator','Mira','Narrator']
    assert [unit['text'] for unit in units if unit['cast']['speaker']=='narrator']==[
        'said Mira.','said Owen.','Mira added as an explanation.']
    voice = {'reference_sha256':'a'*64,'transcript':'I was in the garden before dawn.'}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:voice)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    previous = {'plan':reading,'backend':{},'continued_dialogue_contract':8}
    continued_dialogue.bind(None,previous)
    assert all(not continued_dialogue.selection(previous,unit) for unit in units)
    job = {**previous,'continued_dialogue_contract':continued_dialogue.REVISION}
    continued_dialogue.bind(None,job)
    selected = [unit for unit in units if continued_dialogue.selection(job,unit)]
    assert selected==([first,second] if joins else [])
    assert all(jobs.clip_key(unit,job)==jobs.clip_key(unit,previous) for unit in (tag,reply,second_tag,closing))
    if joins:
        left,right = [continued_dialogue.selection(job,unit) for unit in selected]
        assert left['binding']==right['binding'] and (left['side'],right['side'])==(0,1)
        assert left['parts']==['I don’t mind where—','so long as I see you again.']
        assert left['interjections'][0]['inserted_utterances']==[tag['id'],reply['id'],second_tag['id']]
        assert left['actor_turns']==[first['cast']['source_turns'][0],second['cast']['source_turns'][0]]
        first['performance_candidate'] = {'recipe':'contrastive_emphasis'}
        assert not list(continued_dialogue.source_turns(reading))


@pytest.mark.parametrize(('opening','closing'),[('‘','’'),('«','»'),('‹','›'),("'","'")])
def test_interjections_use_balanced_printed_quotes_without_removing_lexical_apostrophes(tmp_path,opening,closing):
    path = tmp_path/'dialogue.txt'
    path.write_text(f'{opening}I don’t mind where--{closing} said Mira.\n\n'
                    f'{opening}The lane is dark,{closing} said Owen.\n\n'
                    f'{opening}--so long as I see you again,{closing} Mira added.',encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    assert not list(continued_dialogue.cross_speaker_links(reading,9))
    first,second,link = next(continued_dialogue.cross_speaker_links(reading))
    assert first['text'].startswith(opening) and second['text'].endswith(closing)
    assert first['cast']['label']==second['cast']['label']=='Mira'
    assert link['parts']==['I don’t mind where—','so long as I see you again.']


@pytest.mark.parametrize('change',[None,'new_sentence','new_speaker','no_return_anchor'])
def test_one_performance_can_cross_both_a_narrator_tag_and_a_spoken_interruption(tmp_path,monkeypatch,change):
    from audiobook import full_cast, quote_timing

    lead = '"Miss Barbary, sir," returned Mrs. Rachael, "who is now among the Seraphim--"'
    reply = '"I hope so, I am sure," said Mr. Kenge politely.'
    tail = '"--Wished Esther only to know what would be serviceable to her. And she knows nothing more."'
    next_turn = '"Well!" said Mr. Kenge.'
    if change=='new_sentence':
        tail = tail.replace('--Wished','She wished')
    if change=='new_speaker':
        tail = tail[:-2]+'," said Esther.'
    if change=='no_return_anchor':
        next_turn = ''
    text = '\n\n'.join([lead,reply,tail,next_turn])
    path = tmp_path/'barbary.txt'
    path.write_text(text,encoding='utf-8')
    document = inspect(path)
    reading = plan(document,{'full_cast':{}})
    units = reading['utterances']
    assert words(' '.join(unit['text'] for unit in units))==words(' '.join(
        unit['text'] for unit in plan(document,{})['utterances']))
    assert not list(continued_dialogue.mixed_groups(continued_dialogue.source_turns(reading,19)))
    first,report,second,interjection,reply_report,follow,*_ = units
    assert [unit['cast']['label'] for unit in units[:5]]==[
        'Mrs. Rachael','Narrator','Mrs. Rachael','Mr. Kenge','Narrator']

    voice = {'reference_sha256':'a'*64,'transcript':'It was rather cold that evening.'}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:voice)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    old = {'plan':reading,'backend':{},'continued_dialogue_contract':19}
    continued_dialogue.bind(None,old)
    job = {**old,'continued_dialogue_contract':20}
    continued_dialogue.bind(None,job)
    if change:
        assert not continued_dialogue.selection(job,follow)
        assert continued_dialogue.selection(job,first)==continued_dialogue.selection(old,first)
        return

    pieces = [continued_dialogue.selection(job,unit) for unit in (first,second,follow)]
    assert [piece['side'] for piece in pieces]==[0,1,2]
    assert len({piece['binding'] for piece in pieces})==1
    take = pieces[0]
    assert take['parts']==['Miss Barbary, sir,','who is now among the Seraphim—',tail[3:-1]]
    assert take['source']==[part for unit in units[:6] for part in unit['cast']['reading_parts']]
    assert take['reporters']==[report['id']]
    assert take['fallback']==continued_dialogue.selection(old,first)
    assert pieces[1]['fallback']==continued_dialogue.selection(old,second)
    assert 'fallback' not in pieces[2]
    assert take['interjections'][0]['inserted_utterances']==[interjection['id'],reply_report['id']]
    assert all(jobs.clip_key(unit,job)==jobs.clip_key(unit,old)
               for unit in (report,interjection,reply_report))
    assert continued_dialogue.interruption_ellipsis(take,0) is None
    assert continued_dialogue.interruption_ellipsis(take,1)==f'Miss Barbary, sir, who is now among the Seraphim… {tail[3:-1]}'

    current = {**job,'continued_dialogue_contract':22}
    continued_dialogue.bind(None,current)
    revised = [continued_dialogue.selection(current,unit) for unit in (first,second,follow)]
    assert [row['interruption_boundaries'] for row in revised]==[[1],[1],[1]]
    assert [row['parts'] for row in revised]==[take['parts']]*3
    assert all(jobs.clip_key(unit,current)==jobs.clip_key(unit,job)
               for unit in (report,interjection,reply_report))

    follow['seed'] = 43
    continued_dialogue.bind(None,job)
    assert continued_dialogue.selection(job,follow) is None
    assert continued_dialogue.selection(job,first)==take


@pytest.mark.parametrize('change',[None,'different_reader','independent_reply','removed_pickup'])
def test_a_second_speaker_can_supply_the_object_of_a_continuing_phrase(tmp_path,change):
    source = tmp_path/'lobsters.txt'
    text = ('‘Then, you know,’ the Mock Turtle went on, ‘you throw the--’\n\n'
            '‘The lobsters!’ shouted the Gryphon, with a bound into the air.\n\n'
            '‘--as far out to sea as you can--’\n\n'
            '‘Swim after them!’ screamed the Gryphon.')
    if change=='different_reader':
        text = text.replace('screamed the Gryphon','screamed Alice')
    if change=='independent_reply':
        text = text.replace('The lobsters!','Wait for me!')
    if change=='removed_pickup':
        text = text.replace('‘--as far', '‘As far')
    source.write_text(text,encoding='utf-8')
    document = inspect(source)
    earlier,current = [plan(document,{'full_cast':{}},rule_revision=f'faithful-{revision}')
                       for revision in (177,178)]
    spoken = lambda book:[token for unit in book['utterances'] for token in words(unit['text'])]
    assert spoken(earlier)==spoken(current)
    pickup = next(unit for unit in current['utterances'] if 'out to sea' in unit['text'])
    older = next(unit for unit in earlier['utterances'] if 'out to sea' in unit['text'])
    bindings = [q for q in current['full_cast']['quotation_fragments'] if q.get('phrase_completion')]
    if change:
        assert not bindings
        assert pickup['cast']['speaker']==older['cast']['speaker']
        return
    assert older['cast']['label']=='Narrator'
    assert pickup['cast']['label']=='the Mock Turtle'
    quote, = bindings
    source_roles = {row['id']:row['label'] for row in current['full_cast']['roles']}
    by_id = {q['id']:q for q in current['full_cast']['quotation_fragments']}
    assert source_roles[by_id[quote['phrase_completion']['contribution']]['speaker']]=='the Gryphon'
    own = {block.id:block.source for block in document.blocks}
    for part in quote['attribution_witness']['parts']:
        assert part['visible_sha256']==digest(own[part['block']][part['start']:part['end']].encode())
    (_,last,group),=continued_dialogue.source_turns(current)
    assert last['text']=='‘you throw the--’' and group['parts']==['Then, you know,','you throw the--']


def test_an_explicitly_owned_return_keeps_the_other_speakers_completion(tmp_path):
    source = tmp_path/'rope.txt'
    source.write_text('“We can carry the--” said Mira.\n\n'
                      '“The rope!” said Owen.\n\n'
                      '“--through the gate,” Mira went on.',encoding='utf-8')
    reading = plan(inspect(source),{'full_cast':{}})
    assert len(list(continued_dialogue.source_turns(reading,20)))==1
    assert not list(continued_dialogue.source_turns(reading,21))


def test_resumed_actor_keeps_a_continuing_clause_before_another_reporting_tag(tmp_path):
    source = tmp_path/'exchange.txt'
    source.write_text('“Before you go,” said Mira, “take the—”\n\n'
                      '“What?” Owen asked.\n\n'
                      '“—the lantern,” said Mira, “and light the stairs.”',encoding='utf-8')
    reading = plan(inspect(source),{'full_cast':{}})
    (members,group), = continued_dialogue.mixed_groups(continued_dialogue.source_turns(reading))
    assert group['parts']==['Before you go,','take the—','the lantern,','and light the stairs.']
    assert [unit['cast']['label'] for unit in members]==['Mira']*4
    assert len(group['reporters'])==2
    omitted = set(group['reporters'])|set(group['interjections'][0]['inserted_utterances'])
    assert omitted=={unit['id'] for unit in reading['utterances'] if unit['cast']['label']!='Mira'}


@pytest.mark.parametrize('format',['txt','pdf'])
def test_fronted_clause_brings_only_its_completed_thought_into_the_joint_take(tmp_path,format):
    source = tmp_path/f'lantern.{format}'
    left,tag = '“Before you go,”','said Mira,'
    right,tail = '“I want to show you the letter.','Keep it in your pocket.”'
    text = ' '.join((left,tag,right,tail))
    if format=='pdf':
        from reportlab.pdfgen import canvas

        pdf = canvas.Canvas(str(source))
        pdf.setFont('Times-Roman',12)
        pdf.drawString(60,740,text)
        pdf.save()
    else:
        source.write_text(text,encoding='utf-8')
    document = inspect(source)
    prior = plan(document,{'full_cast':{}},rule_revision='faithful-162')
    reading = plan(document,{'full_cast':{}})
    assert prior['utterances'][-1]['text']==f'{right} {tail}'
    assert [unit['text'] for unit in reading['utterances']]==[left,tag,right,tail]
    assert {**reading['full_cast'],'identity_revision':prior['full_cast']['identity_revision']}==prior['full_cast']
    first,second,option = next(continued_dialogue.source_turns(reading))
    narrator = reading['utterances'][1]
    assert option['parts']==['Before you go,','I want to show you the letter.']
    assert option['reporter']==narrator['id'] and narrator['cast']['speaker']=='narrator'
    assert first['cast']['speaker']==second['cast']['speaker']==reading['utterances'][-1]['cast']['speaker']
    assert not list(continued_dialogue.source_turns(reading,5))
    assert not list(continued_dialogue.source_turns(prior))
    for unit in reading['utterances']:
        part, = unit['cast']['reading_parts']
        line = next(row['spoken'] for row in reading['decisions'] if row['block']==part['block'])
        assert line[part['start']:part['end']]==unit['text']

    from audiobook import cast_dossier

    actor = second['cast']['speaker']
    example = cast_dossier.occurrence(prior['utterances'][-1],{block.id:block for block in document.blocks})
    reading['full_cast']['dossiers'][actor]['examples']=[example]
    job = {'id':'0'*16,'revision':1,'plan':reading,'document':document.json()}
    dossier, = cast_dossier.inspect(job,'Mira',lambda uid:uid)['roles']
    audition, = dossier['examples']
    assert audition['spoken']==f'{right} {tail}'
    assert audition['preview']==second['id'] and audition['preview_spoken']==right


@pytest.mark.parametrize(('opening','closing'), [('‘','’'),("'","'"),('« ',' »'),('‹','›'),('“','”')])
def test_owned_narrator_interruption_joins_only_the_current_thought(tmp_path,opening,closing):
    source = tmp_path/'duchess.txt'
    lead = f'{opening}It’s a Cheshire cat,{closing}'
    resume = f'{opening}and that’s why.'
    later = f'Pig!{closing}'
    printed = f'{lead} said the Duchess, {resume} {later}'
    source.write_text(printed,encoding='utf-8')
    document = inspect(source)
    previous = plan(document,{'full_cast':{}},rule_revision='faithful-165')
    current = plan(document,{'full_cast':{}})
    units = current['utterances']
    assert [unit['text'] for unit in units]==[lead,'said the Duchess,',resume,later]
    assert [unit['cast']['label'] for unit in units]==['the Duchess','Narrator','the Duchess','the Duchess']
    assert all(unit['delivery_boundary']=='sentence' for unit in units)
    for name in ('roles','quotation_fragments','dialogue_turns'):
        assert current['full_cast'][name]==previous['full_cast'][name]
    first,second,thought = next(continued_dialogue.source_turns(current))
    assert (first,second)==(units[0],units[2])
    assert thought['parts']==['It’s a Cheshire cat,','and that’s why.']
    assert thought['reporter']==units[1]['id']
    assert all(unit['text']==printed[part['start']:part['end']]
               for unit in units for part in unit['cast']['reading_parts'])
    assert words(' '.join(unit['text'] for unit in units))==words(printed)
    if opening=='“':
        _,_,old = next(continued_dialogue.source_turns(previous,11))
        assert old['parts'][1]=='and that’s why. Pig!'
    else:
        assert not list(continued_dialogue.source_turns(previous,11))


def test_prior_sentences_keep_their_own_take_before_a_narrator_interruption(tmp_path):
    source = tmp_path/'mira.txt'
    source.write_text('‘Close the window. If the fog lifts,’ said Mira, '
                      '‘I’ll go down first.’',encoding='utf-8')
    reading = plan(inspect(source),{'full_cast':{}})
    first,lead,report,pickup = reading['utterances']
    assert first['text']=='‘Close the window.'
    assert first['cast']['speaker']==lead['cast']['speaker']
    left,right,thought = next(continued_dialogue.source_turns(reading))
    assert (left,right)==(lead,pickup)
    assert thought['parts']==['If the fog lifts,','I’ll go down first.']
    assert thought['reporter']==report['id']


@pytest.mark.parametrize(('printed','parts','later'), [
    ("“‘Course he is,” said Mira, “and a decent fellow too. He says, ‘A different matter.’”",
     ['‘Course he is,','and a decent fellow too.'],'He says, ‘A different matter.’”'),
    ("“I heard a call,” said Mira, “when she called ‘Wait. I’ll go.’ before leaving. Close the door.”",
     ['I heard a call,','when she called ‘Wait. I’ll go.’ before leaving.'],'Close the door.”'),
])
def test_lexical_apostrophes_and_nested_quotes_keep_their_owned_thought(tmp_path,printed,parts,later):
    source = tmp_path/'voice.txt'
    source.write_text(printed,encoding='utf-8')
    reading = plan(inspect(source),{'full_cast':{}})
    first,second,thought = next(continued_dialogue.source_turns(reading))
    assert first['cast']['speaker']==second['cast']['speaker']
    assert thought['parts']==parts
    assert reading['utterances'][-1]['text']==later
    assert ' '.join(u['text'] for u in reading['utterances'])==printed


def test_spaced_guillemet_closes_an_extended_sentence_for_planning_and_speech():
    from audiobook.backend import validate_request
    from audiobook.continuous import passages
    from audiobook.core import Error

    sentence = '« '+' '.join(['carefully']*120)+'. »'
    planned, = passages(sentence,separate_incomplete=True,whole_sentences=True,guillemets=True)
    assert planned=={'text':sentence,'boundary':'sentence','over_budget':False}
    validate_request(sentence)
    with pytest.raises(Error,match='bounded one-pass'):
        validate_request(sentence+' She left.')


@pytest.mark.parametrize(('text','other'), [
    ('“I’ll say this much,” said Mira, “I know the road. She went to the gate.”',None),
    ('“If I could have gone,” rejoined Rose, “I could have ”\n\n'
     '“Have caught it?” said Harry.', 'Harry'),
    ('“If he is not,” said Mr. Grimwig, “I’ll ” and down went the stick.\n\n'
     '“I’ll answer for his truth,” said Mr. Brownlow.', 'Brownlow'),
])
def test_capitalized_resume_does_not_join_new_statements_or_speaker_takeovers(tmp_path,text,other):
    source = tmp_path/'scene.txt'
    source.write_text(text,encoding='utf-8')
    document = inspect(source)
    reading = plan(document,{'full_cast':{}})
    prior = plan(document,{'full_cast':{}},rule_revision='faithful-162')
    assert reading['utterances']==prior['utterances']
    assert not list(continued_dialogue.source_turns(reading))
    if other:
        assert other in reading['utterances'][-2]['cast']['label']


def test_repeated_pronouns_keep_an_entire_sentence_with_its_named_actor(tmp_path,monkeypatch):
    from audiobook import full_cast, quote_timing

    source = tmp_path/'speaker.md'
    source.write_text('“I will take the lantern,” said Elias to himself, '
                      '“and find the side door,” he said, “before the fog reaches the road,” '
                      'he said. “The street is empty.”',encoding='utf-8')
    doc = inspect(source)
    reading = plan(doc,{'full_cast':{}})
    groups = list(continued_dialogue.linked_groups(continued_dialogue.source_turns(reading)))
    members,turn = groups[0]
    assert len(groups)==1 and len(members)==3 and len(turn['reporters'])==2
    assert [unit['cast']['label'] for unit in members]==['Elias']*3
    assert [row['text'] for row in reading['utterances'] if row['id'] in turn['reporters']]==[
        'said Elias to himself,','he said,']
    assert all('The street is empty' not in unit['text'] for unit in members)
    old = plan(doc,{'full_cast':{}},rule_revision='faithful-157')
    assert not any(len(members)>2 for members,_ in
                   continued_dialogue.linked_groups(continued_dialogue.source_turns(old)))

    job = {'plan':reading,'backend':{},'continued_dialogue_contract':continued_dialogue.REVISION}
    voice = {'reference_sha256':'a'*64,'transcript':'The lantern is by the window.'}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:voice)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    keys = {unit['id']:jobs.clip_key(unit,job) for unit in reading['utterances']}
    continued_dialogue.bind(None,job)
    options = [continued_dialogue.selection(job,unit) for unit in members]
    assert len({option['binding'] for option in options})==1
    assert [option['side'] for option in options]==[0,1,2]
    assert all(jobs.clip_key(unit,job)==keys[unit['id']] for unit in reading['utterances']
               if unit['id'] in turn['reporters'])


@pytest.mark.parametrize('second_line_x,joined',[(60,True),(108,False)])
def test_repeated_reporting_follows_contiguous_native_pdf_lines(tmp_path,second_line_x,joined):
    from reportlab.pdfgen import canvas

    source = tmp_path/'speaker.pdf'
    first = '“I could bring the lantern,” said Elias to himself, “and light the way down,”'
    second = 'he said, “before the fog covers the trail,” he said.'
    pdf = canvas.Canvas(str(source))
    pdf.setFont('Times-Roman',12)
    pdf.drawString(60,740,first)
    pdf.drawString(second_line_x,725.6,second)
    pdf.save()
    doc = inspect(source)
    reading = plan(doc,{'full_cast':{}})
    groups = list(continued_dialogue.linked_groups(continued_dialogue.source_turns(reading)))
    assert any(len(actors)==3 for actors,_ in groups)==joined
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(first+' '+second)
    if joined:
        actors,turn = groups[0]
        assert [actor['cast']['label'] for actor in actors]==['Elias']*3
        assert [unit['text'] for unit in reading['utterances'] if unit['id'] in turn['reporters']]==[
            'said Elias to himself,','he said,']
        old = plan(doc,{'full_cast':{}},rule_revision='faithful-158')
        assert not list(continued_dialogue.source_turns(old))


@pytest.mark.parametrize('aside,ending,expected',[
    ('(she might well say this),','“before the fog reaches the road.”',True),
    ('fixing her eyes upon Elias,','“before the fog reaches the road.”',True),
    ('turning to Elias,','“before the fog reaches the road.”',True),
    ('turning to her brother,','“before the fog reaches the road.”',True),
    ('then Elias stepped forward.','“Before the fog reaches the road.”',False),
    ('turning to Elias,','“before the fog reaches the road,” said Elias.',False),
])
def test_continuing_dialogue_keeps_its_printed_narrator_aside(tmp_path,aside,ending,expected):
    source = tmp_path/'dialogue.md'
    text = f'“I will take the lantern,” said Mira, “and find the side door,” {aside} {ending}'
    source.write_text(text,encoding='utf-8')
    document = inspect(source)
    reading = plan(document,{'full_cast':{}})
    groups = list(continued_dialogue.linked_groups(continued_dialogue.source_turns(reading)))
    triple = [(members,group) for members,group in groups if len(members)==3]
    assert bool(triple)==expected
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(text)
    if expected:
        (actors,turn), = triple
        assert [actor['cast']['label'] for actor in actors]==['Mira']*3
        reporters = [unit for unit in reading['utterances'] if unit['id'] in turn['reporters']]
        assert [tag['text'] for tag in reporters]==['said Mira,',aside]
        assert all(tag['cast']['speaker']=='narrator' for tag in reporters)
        old = plan(document,{'full_cast':{}},rule_revision='faithful-159')
        assert not any(len(members)==3 for members,_ in
                       continued_dialogue.linked_groups(continued_dialogue.source_turns(old)))


@pytest.mark.parametrize('second_line_x,joined',[(60,True),(108,False)])
def test_narrator_parenthetical_can_wrap_to_next_native_pdf_line(tmp_path,second_line_x,joined):
    from reportlab.pdfgen import canvas

    source = tmp_path/'aside.pdf'
    first = '“I will take the lantern,” said Mira, “and find the side door,”'
    second = '(she might well say this), “before the fog reaches the road.”'
    pdf = canvas.Canvas(str(source))
    pdf.setFont('Times-Roman',12)
    pdf.drawString(60,740,first)
    pdf.drawString(second_line_x,725.6,second)
    pdf.save()
    reading = plan(inspect(source),{'full_cast':{}})
    groups = list(continued_dialogue.linked_groups(continued_dialogue.source_turns(reading)))
    assert any(len(actors)==3 for actors,_ in groups)==joined
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(first+' '+second)


@pytest.mark.parametrize(('aside','suffix','expected'), [
    ('Mira spoke', '', 'Mira'),
    ('Mira’s voice shook a little', '', 'Mira'),
    ('Mira examined it as she spoke', '', 'Mira'),
    ('Mira shook her head', ' said Mira.', 'Mira'),
    ('Mira looked at Elias as he spoke', '', None),
    ('Mira looked at Elias', '', None),
    ('Mira spoke', ' said Elias.', None),
    ('Mira smiled', ' said Elias.', None),
    ('Mira gave her own assessment of', ' said Elias.', None),
])
def test_dashed_aside_needs_speaker_evidence(tmp_path,aside,suffix,expected):
    path = tmp_path/'dashed.txt'
    ending = ',”'+suffix if suffix else '.”'
    printed = f'“I think”—{aside}—“we can wait{ending}'
    path.write_text(printed,encoding='utf-8')
    document = inspect(path)
    reading = plan(document,{'full_cast':{}})
    old = plan(document,{'full_cast':{}},rule_revision='faithful-161')
    assert [row['parts'] for row in reading['full_cast']['quotation_fragments']]==[
        row['parts'] for row in old['full_cast']['quotation_fragments']]
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(printed)
    groups = list(continued_dialogue.source_turns(reading))
    assert not list(continued_dialogue.source_turns(reading,4))
    if expected:
        (first,second,turn), = groups
        assert first['cast']['label']==second['cast']['label']==expected
        assert turn['parts']==['I think—','we can wait,' if suffix else 'we can wait.']
        reporting = next(unit for unit in reading['utterances'] if unit['id']==turn['reporter'])
        assert reporting['cast']['speaker']=='narrator'
        assert reporting['text']==f'—{aside}—'
    else:
        assert not groups


@pytest.mark.parametrize(('addressee','verb','joins'), [
    ('Mira','interrupted',True),
    ('Jon','interrupted',False),
    ('Mira','said',False),
])
def test_cut_off_dialogue_checks_the_reply_for_its_previous_speaker(tmp_path,addressee,verb,joins):
    path = tmp_path/'interrupted.txt'
    path.write_text('“Our friend here”\ufeff—Mira pointed in the direction of Elias\ufeff—'
                    f'“our friend has seen and—”\n\n“Only once,” {verb} Elias, '
                    f'“and you remember, {addressee}; it was late.”',encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    groups = [(a,b,turn) for a,b,turn in continued_dialogue.source_turns(reading)
              if a['text']=='“Our friend here”']
    assert bool(groups)==joins
    if joins:
        (first,second,_), = groups
        assert first['cast']['label']==second['cast']['label']=='Mira'
        assert [unit['cast']['label'] for unit in reading['utterances']
                if unit['cast']['kind']=='dialogue']==['Mira','Mira','Elias','Elias']


@pytest.mark.parametrize('indent', [60,108])
def test_dashed_aside_keeps_a_verified_pdf_line_wrap(tmp_path,indent):
    from reportlab.pdfgen import canvas

    path = tmp_path/'dashed.pdf'
    first,second = '“The next thing”—Mira spoke—','“we need is a lantern.”'
    pdf = canvas.Canvas(str(path))
    pdf.setFont('Times-Roman',12)
    pdf.drawString(60,740,first)
    pdf.drawString(indent,725.6,second)
    pdf.save()
    reading = plan(inspect(path),{'full_cast':{}})
    groups = list(continued_dialogue.source_turns(reading))
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(first+' '+second)
    assert bool(groups)==(indent==60)
    if groups:
        (a,b,turn), = groups
        assert a['cast']['label']==b['cast']['label']=='Mira'
        assert len({part['block'] for part in turn['source']})==2


@pytest.mark.parametrize('indent', [60,108])
def test_a_native_pdf_thought_preserves_all_ranges_within_wrapped_actor_passages(tmp_path,indent):
    from reportlab.pdfgen import canvas

    source = tmp_path/'wrapped.pdf'
    lines = (
        '“I could bring the',
        'lantern,” said Mira, “and light',
        'the way down,”',
        '(she might well say this), “before the fog covers',
        'the trail.”',
    )
    pdf = canvas.Canvas(str(source))
    pdf.setFont('Times-Roman',12)
    for i,text in enumerate(lines):
        pdf.drawString(indent if i==1 else 60,740-14.4*i,text)
    pdf.save()
    doc = inspect(source)
    reading = plan(doc,{'full_cast':{}})
    prior = plan(doc,{'full_cast':{}},rule_revision='faithful-160')
    groups = list(continued_dialogue.linked_groups(continued_dialogue.source_turns(reading)))
    prior_groups = continued_dialogue.linked_groups(continued_dialogue.source_turns(prior))
    assert not list(continued_dialogue.source_turns(reading,3))
    assert not any(len(actors)==3 for actors,_ in prior_groups)
    assert words(' '.join(row['text'] for row in reading['utterances']))==words(' '.join(lines))
    assert reading['full_cast']['quotation_fragments']==prior['full_cast']['quotation_fragments']
    if indent==60:
        (actors,group), = groups
        assert [actor['cast']['label'] for actor in actors]==['Mira']*3
        assert [len(actor['cast']['reading_parts']) for actor in actors]==[2,2,2]
        assert group['parts']==['I could bring the lantern,','and light the way down,',
                                'before the fog covers the trail.']
        assert group['source']==[part for unit in reading['utterances']
                                 for part in unit['cast']['reading_parts']]
    else:
        assert not groups


def test_renumbering_a_reporting_clause_reuses_its_checked_actor_audio(tmp_path,monkeypatch):
    from audiobook import full_cast, quote_timing

    source = tmp_path/'dialogue.txt'
    source.write_text('“I could bring the lantern,” said Mira, “and light the way down.”',encoding='utf-8')
    reading = plan(inspect(source),{'full_cast':{}})
    first,report,last = reading['utterances']
    voice = {'reference_sha256':'a'*64,'transcript':'The lantern is by the window.'}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:voice)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    monkeypatch.setattr(quote_timing,'verified_models',lambda _:True)
    store = Store(tmp_path/'state')
    job = {'id':'0'*16,'plan':reading,'backend':{},'speech_text_revision':1,
           'continued_dialogue_contract':continued_dialogue.REVISION}
    store.path(job).mkdir()
    continued_dialogue.bind(store,job)
    original = continued_dialogue.selection(job,first)
    sound = np.int16(np.sin(np.arange(RATE)*.16)*5000).astype('<i2').tobytes()
    pcm,receipt = validate_pcm(sound+bytes(RATE//5*2)+sound,' '.join(original['parts']))
    split = RATE*11//10
    calls = []

    def synthesize(text, options):
        calls.append((text,options['seed']))
        return pcm,receipt

    def check(*args, **kwargs):
        return {'split':split,'quiet':[RATE,RATE*6//5],'sha256':receipt['sha256']}

    monkeypatch.setattr(continued_dialogue,'sound_parts',check)
    left,_ = continued_dialogue.render(store,job,original,synthesize)
    assert left==pcm[:2*split]
    shifted = deepcopy(reading)
    for index,unit in enumerate(shifted['utterances'],8):
        unit['id'] = f'u{index:05d}'
    after = {**job,'plan':shifted}
    continued_dialogue.bind(store,after)
    new_first,new_report,new_last = shifted['utterances']
    updated = continued_dialogue.selection(after,new_last)
    assert updated['binding']!=original['binding']
    assert updated['checkpoint']['binding']==original['binding']
    assert updated['reporter']==new_report['id']!=report['id']
    assert jobs.clip_key(new_last,after,original_report_position=True)==jobs.clip_key(last,job)
    historical = {**updated}
    historical.pop('checkpoint')
    earlier_position = {**after,'continued_dialogue':{'units':{new_last['id']:historical}}}
    assert jobs.clip_key(new_last,after)!=jobs.clip_key(new_last,earlier_position)
    continued_dialogue.bind(store,after)
    assert continued_dialogue.selection(after,new_first)['checkpoint']==updated['checkpoint']
    right,info = continued_dialogue.render(store,after,updated,synthesize)
    assert left+right==pcm and len(calls)==1
    assert info['continued_dialogue']['reporting_utterance']==new_report['id']
    assert info['continued_dialogue']['checkpoint_binding']==original['binding']

    for override in ({'speech_text_revision':2}, {'backend':{'different_model':True}}):
        changed = {**after,**override}
        continued_dialogue.bind(store,changed)
        assert 'checkpoint' not in continued_dialogue.selection(changed,new_first)
    voice['reference_sha256'] = 'b'*64
    continued_dialogue.bind(store,after)
    assert 'checkpoint' not in continued_dialogue.selection(after,new_first)


@pytest.mark.parametrize('gaps,rematch', [((True,),False),((False,),False),((True,True),False),
                                        ((True,False),False),((True,True),True)])
def test_joined_speech_reuses_a_cut_checkpoint_and_keeps_all_original_samples(tmp_path,monkeypatch,gaps,rematch):
    from audiobook import quote_timing

    store = Store(tmp_path/'state')
    job = {'id':'0'*16,'continued_dialogue':{'observers':{'fluid':{},'models':['a','b']}}}
    store.path(job).mkdir()
    part_count = len(gaps)+1
    parts = ['I could bring the lantern,','and light the way down.']
    if part_count==3:
        parts.insert(1,'to find the side door,')
    option = {'binding':'a'*64,'parts':parts,'revision':3 if part_count==3 else 1,
              'turn':'attributed','reporter':'u2','side':0}
    # Keep the first pause intact when testing a failure at the second cut.
    sound = np.int16(np.sin(np.arange(RATE*3//5)*.16)*5000).astype('<i2').tobytes()
    margins = [bytes(RATE//5*2) if quiet else sound[:RATE//5*2] for quiet in gaps]
    pcm,receipt = validate_pcm(sound+b''.join(gap+sound for gap in margins),' '.join(parts))
    monkeypatch.setattr(quote_timing,'verified_models',lambda recipe:True)

    def timed(recipe,path,receipt,script,spellings):
        if rematch and path.parent.name=='42' and path.name=='1':
            return [[{'word':'misread'}]]
        return [[{'word':word} for word in words(script)] for _ in recipe['models']]

    def fluid(recipe,path,receipt):
        sections = [parts[int(path.name)]] if path.name in ('0','1','2') else parts
        return [{'word':word,'first':offset*.8+.11*index,'last':offset*.8+.11*index}
                for offset,part in enumerate(sections) for index,word in enumerate(words(part))]

    monkeypatch.setattr(quote_timing,'timed_transcripts',timed)
    monkeypatch.setattr(quote_timing,'observe_fluid',fluid)
    observed_batches = []
    def batch(recipe,takes):
        observed_batches.append(len(takes))
        return [fluid(recipe,path,receipt) for path,receipt in takes]
    monkeypatch.setattr(quote_timing,'observe_fluid_many',batch)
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
    monkeypatch.setattr(continued_dialogue,'fault',lambda _:None)
    rendered = [continued_dialogue.render(store,job,{**option,'side':i},synthesize)
                for i in range(part_count)]
    assert [options['seed'] for _,options in attempts]==([42,43] if rematch or gaps==(True,False) else [42])
    if all(gaps):
        assert b''.join(audio for audio,_ in rendered)==pcm
        assert all(info['continued_dialogue']['native_pcm_sha256']==digest(pcm) for _,info in rendered)
        ranges = [info['continued_dialogue']['sample_range'] for _,info in rendered]
        assert all(left[1]==right[0] for left,right in zip(ranges,ranges[1:]))
        assert observed_batches==[part_count]
    else:
        assert all(result is None for result in rendered) and not observed_batches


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


@pytest.mark.parametrize('revision, outcome', [
    (11,'original_fails'), (14,'original_passes'), (14,'alternate_passes'), (14,'alternate_fails'),
    (14,'alternate_second_passes'),
])
def test_interruption_ellipsis_keeps_source_words_and_checks_all_slices(tmp_path,monkeypatch,revision,outcome):
    from audiobook import quote_timing

    store = Store(tmp_path/'state')
    job = {'id':'2'*16,'continued_dialogue':{'observers':{}}}
    store.path(job).mkdir()
    parts = ['I can show you where—','and when they left—','so you can find them.']
    option = {'binding':'c'*64,'parts':parts,'turn':'lead','side':0,'revision':revision,
              'actor_turns':['lead','middle','end'],'interjections':[{'turn':'a'},{'turn':'b'}]}
    original = ' '.join(parts)
    alternate = ('I can show you where— and when they left… so you can find them.'
                 if outcome=='alternate_second_passes' else
                 'I can show you where… and when they left— so you can find them.')
    signal = (np.sin(np.arange(RATE)*.16)*4000).astype('<i2').tobytes()
    pause = bytes(RATE//10*2)
    pcm,receipt = validate_pcm((signal+pause)*2+signal)
    first = RATE+RATE//20
    second = first+RATE+RATE//10
    recorded = []
    checked = []
    monkeypatch.setattr(quote_timing,'verified_models',lambda recipe:True)

    def synthesize(text,options):
        recorded.append((text,options['seed']))
        return pcm,receipt

    def align(path,record,expected,recipe,**quality):
        assert expected==parts and quality=={'retry_positions':True,'quiet_valley':True,'token_edge':True}
        checked.append(path.name)
        approved = {'original_passes':'42','alternate_passes':'ellipsis-42',
                    'alternate_second_passes':'ellipsis-43'}.get(outcome)
        if path.name==approved:
            return {'sha256':record['sha256'],'split':[first,second],
                    'quiet':[[first-400,first+400],[second-400,second+400]]}
        if outcome=='alternate_second_passes' and path.name=='43':
            return {'sha256':record['sha256'],'split':None,'reason':'no_quiet_cut','failed_boundary':1}
        return {'sha256':record['sha256'],'split':None,'reason':'unconfirmed_fragment_words'}

    monkeypatch.setattr(continued_dialogue,'sound_parts',align)
    if outcome=='alternate_second_passes':
        def interrupt(point):
            if point=='after_continued_dialogue_cut' and checked[-1]=='ellipsis-43':
                raise InterruptedError

        monkeypatch.setattr(continued_dialogue,'fault',interrupt)
        with pytest.raises(InterruptedError):
            continued_dialogue.render(store,job,option,synthesize)
        monkeypatch.setattr(continued_dialogue,'fault',lambda _:None)
    result = [continued_dialogue.render(store,job,{**option,'side':i},synthesize) for i in range(3)]
    expected = [(original,42)]
    if outcome!='original_passes':
        expected.append((original,43))
    if outcome.startswith('alternate'):
        expected.append((alternate,42))
        if outcome!='alternate_passes':
            expected.append((alternate,43))
    assert recorded==expected and len(recorded)==len(checked)
    if outcome.endswith('passes'):
        assert b''.join(audio for audio,_ in result)==pcm
        for _,record in result:
            origin = record['continued_dialogue']
            assert origin['interjections']==option['interjections']
            assert origin.get('synthesis_variant')==(
                'interruption_ellipsis' if outcome.startswith('alternate') else None)
    else:
        assert result==[None]*3
    assert words(original)==words(alternate) and option['parts']==parts


@pytest.mark.parametrize('failed_boundary',[None,0,1])
def test_mixed_retry_cues_the_printed_interruption(tmp_path,monkeypatch,failed_boundary):
    from audiobook import quote_timing

    store = Store(tmp_path)
    job = {'id':'3'*16,'continued_dialogue':{'observers':{'fluid':{},'models':['a','b']}}}
    store.path(job).mkdir()
    parts = ['Before we leave,','bring the lantern—','and a spare candle.']
    option = {'binding':'a'*64,'side':0,'parts':parts,'revision':22,'turn':'speaker',
              'actor_turns':['speaker','pickup'],'interjections':[{'turn':'reply'}],
              'mixed_interruptions':True,'interruption_boundaries':[1]}
    signal = (np.sin(np.arange(RATE)*.16)*4000).astype('<i2').tobytes()
    pause = bytes(RATE//5)
    pcm,receipt = validate_pcm((signal+pause)*2+signal)
    splits = [RATE+RATE//20,2*RATE+3*RATE//20]
    requests = []
    monkeypatch.setattr(quote_timing,'verified_models',lambda _:True)

    def synthesize(text,options):
        requests.append((text,options['seed']))
        return pcm,receipt

    def align(path,record,expected,recipe,**quality):
        assert expected==parts and quality['verify_all_fragments']
        cut = {'sha256':record['sha256'],'split':None,'reason':'unconfirmed_token_alignment'}
        if path.name.startswith('ellipsis'):
            return {**cut,'split':splits,'quiet':[[cut-400,cut+400] for cut in splits]}
        if failed_boundary is not None:
            cut.update(reason='no_quiet_cut',failed_boundary=failed_boundary)
        return cut

    monkeypatch.setattr(continued_dialogue,'sound_parts',align)
    output = [continued_dialogue.render(store,job,{**option,'side':side},synthesize) for side in range(3)]
    assert requests[:2]==[(' '.join(parts),42),(' '.join(parts),43)]
    if failed_boundary==0:
        assert len(requests)==2 and output==[None]*3
    else:
        assert requests[2:]==[('Before we leave, bring the lantern… and a spare candle.',42)]
        assert b''.join(audio for audio,_ in output)==pcm
        assert all(record['continued_dialogue']['synthesis_cue_boundary']==1 for _,record in output)


@pytest.mark.parametrize('defect',[None,'silent_word','timing_overlap','isolated_words','whole_words'])
def test_shared_word_timing_can_confirm_quiet_cuts_after_a_short_read_disagrees(tmp_path,monkeypatch,defect):
    from audiobook import quote_timing

    parts = ['before dawn','bring the lantern','and the candle']
    width,gap = RATE,RATE//5
    sound = (np.sin(np.arange(width)*.16)*4000).astype('<i2').tobytes()
    pauses = bytes(gap*2)
    data = (sound+pauses)*2+sound
    if defect=='silent_word':
        beginning = width+gap
        end = beginning+width//3
        data = data[:2*beginning]+bytes(2*(end-beginning))+data[2*end:]
    data,record = validate_pcm(data)
    path = tmp_path/'take'
    path.mkdir()
    (path/'audio.pcm').write_bytes(data)
    recipe = {'models':['first','second'],'fluid':{}}
    observations = []
    for index,part in enumerate(parts):
        labels = words(part)
        for offset,label in enumerate(labels):
            start = index*(width+gap)+offset*width//len(labels)
            stop = index*(width+gap)+(offset+1)*width//len(labels)
            observations.append({'word':label,'start':start/RATE,'end':stop/RATE})

    def timed(recipe,trial,receipt,text,spellings):
        if trial==path:
            second = [row.copy() for row in observations]
            if defect=='whole_words':
                second[0]['word'] = 'missing'
            elif defect=='timing_overlap':
                second[2]['start'] = (width-100)/RATE
            return [observations,second]
        checked = [{'word':label} for label in words(text)]
        return [checked,[{'word':'different'}]]

    def complete(recipe,trial,receipt):
        return [{'word':row['word'],'first':row['start'],'last':row['end']} for row in observations]

    def isolated(recipe,takes):
        rows = [[{'word':label} for label in words(part)] for part in parts]
        if defect=='isolated_words':
            rows[1] = [{'word':'missing'}]
        return rows

    monkeypatch.setattr(quote_timing,'timed_transcripts',timed)
    monkeypatch.setattr(quote_timing,'observe_fluid',complete)
    monkeypatch.setattr(quote_timing,'observe_fluid_many',isolated)
    result = continued_dialogue.sound_parts(path,record,parts,recipe,verify_all_fragments=True,
                                            corroborate_fragments=True)
    if defect=='whole_words':
        assert result is None
    elif defect:
        assert result['split'] is None
        if defect=='silent_word':
            assert result['unsupported_word']['word']=='bring'
    else:
        assert result['placement']=='corroborated_fragments'
        assert result['split']==[width+gap//2,2*width+3*gap//2]
        assert b''.join((path/'common'/str(i)/'audio.pcm').read_bytes() for i in range(3))==data


def test_combined_pause_retry_preserves_the_actor_and_cut_receipt(tmp_path,monkeypatch):
    from audiobook import quote_timing

    store = Store(tmp_path)
    job = {'id':'4'*16,'continued_dialogue':{'observers':{'fluid':{},'models':['a','b']}}}
    store.path(job).mkdir()
    parts = ['Before we leave,','bring the lantern—','and a spare candle.']
    option = {'binding':'b'*64,'side':0,'parts':parts,'revision':23,'turn':'speaker',
              'actor_turns':['speaker','pickup'],'interjections':[{'turn':'reply'}],
              'mixed_interruptions':True,'interruption_boundaries':[1]}
    data,record = validate_pcm((np.sin(np.arange(3*RATE)*.13)*4000).astype('<i2').tobytes())
    requests = []
    monkeypatch.setattr(quote_timing,'verified_models',lambda _:True)

    def synthesize(text,options):
        requests.append((text,options['seed']))
        return data,record

    def align(path,take,expected,recipe,**quality):
        assert expected==parts and quality['corroborate_fragments']
        if path.name=='combined-pauses-42':
            return {'sha256':record['sha256'],'split':[RATE,2*RATE],
                    'quiet':[[RATE-500,RATE+500],[2*RATE-500,2*RATE+500]],
                    'placement':'corroborated_fragments'}
        return {'sha256':record['sha256'],'split':None,'reason':'unconfirmed_token_alignment'}

    monkeypatch.setattr(continued_dialogue,'sound_parts',align)
    recordings = [continued_dialogue.render(store,job,{**option,'side':side},synthesize) for side in range(3)]
    assert requests==[(' '.join(parts),42),(' '.join(parts),43),
                      ('Before we leave… bring the lantern… and a spare candle.',42)]
    assert b''.join(audio for audio,_ in recordings)==data
    assert all(take['continued_dialogue']['synthesis_variant']=='combined_pause_cues' for _,take in recordings)
    assert all(take['continued_dialogue']['cut_placement']=='corroborated_fragments' for _,take in recordings)


@pytest.mark.parametrize('marked_cut',[True,False])
def test_missing_quiet_retries_a_reporting_comma_with_the_same_words(tmp_path,monkeypatch,marked_cut):
    from audiobook import quote_timing

    store = Store(tmp_path)
    job = {'id':'6'*16,'continued_dialogue':{'observers':{'fluid':{},'models':['a','b']}}}
    store.path(job).mkdir()
    parts = ['Say, rather,','that Mister Markham has arrived.']
    option = {'binding':'e'*64,'side':0,'parts':parts,'revision':26,'turn':'wilson','reporter':'tag'}
    data,record = validate_pcm((np.sin(np.arange(2*RATE)*.15)*3900).astype('<i2').tobytes())
    requests = []
    monkeypatch.setattr(quote_timing,'verified_models',lambda _:True)

    def synthesize(text,options):
        requests.append((text,options['seed']))
        return data,record

    def align(path,take,expected,recipe,**quality):
        assert expected==parts and quality['verify_all_fragments'] and quality['corroborate_fragments']
        accepted = 'reporting-pause-42' if marked_cut else '43'
        if path.name==accepted:
            return {'sha256':record['sha256'],'split':RATE,'quiet':[RATE-500,RATE+500]}
        return {'sha256':record['sha256'],'split':None,'reason':'no_quiet_cut','failed_boundary':0}

    monkeypatch.setattr(continued_dialogue,'sound_parts',align)
    takes = [continued_dialogue.render(store,job,{**option,'side':side},synthesize) for side in range(2)]
    expected_requests = [(' '.join(parts),42),('Say, rather… that Mister Markham has arrived.',42)]
    if not marked_cut:
        expected_requests.append((' '.join(parts),43))
    assert requests==expected_requests
    assert b''.join(audio for audio,_ in takes)==data
    for _,take in takes:
        origin = take['continued_dialogue']
        assert origin['reporting_utterance']=='tag'
        assert origin.get('synthesis_variant')==('reporting_pause' if marked_cut else None)
    assert continued_dialogue.reporting_pause({**option,'interjections':[{}]},0) is None
    assert continued_dialogue.reporting_pause({**option,'parts':['Keep out.','That was it.']},0) is None


def test_masked_letter_retry_keeps_the_actual_letter_and_restores_the_aside(tmp_path,monkeypatch):
    from audiobook import quote_timing

    store = Store(tmp_path)
    job = {'id':'5'*16,'continued_dialogue':{'observers':{'fluid':{},'models':['a','b']}}}
    store.path(job).mkdir()
    parts = ['He has business at L—','and will need a little refreshment.']
    option = {'binding':'c'*64,'side':0,'parts':parts,'revision':25,'turn':'wilson',
              'reporter':'aside','narrator_notes':['aside']}
    data,record = validate_pcm((np.sin(np.arange(2*RATE)*.15)*3900).astype('<i2').tobytes())
    requests = []
    monkeypatch.setattr(quote_timing,'verified_models',lambda _:True)

    def synthesize(text,options):
        requests.append((text,options['seed']))
        return data,record

    def align(path,take,expected,recipe,**quality):
        assert expected==parts and quality['verify_all_fragments']
        if path.name=='masked-initial-42':
            return {'sha256':record['sha256'],'split':RATE,'quiet':[RATE-500,RATE+500]}
        return {'sha256':record['sha256'],'split':None}

    monkeypatch.setattr(continued_dialogue,'sound_parts',align)
    takes = [continued_dialogue.render(store,job,{**option,'side':side},synthesize) for side in range(2)]
    assert requests==[(' '.join(parts),42),(' '.join(parts),43),
                      ('He has business at Ell… and will need a little refreshment.',42)]
    assert b''.join(audio for audio,_ in takes)==data
    assert all(take['continued_dialogue']['synthesis_variant']=='masked_initial_pause' for _,take in takes)
    assert all(take['continued_dialogue']['reporting_utterance']=='aside' for _,take in takes)
    assert continued_dialogue.masked_letter_pause({**option,'narrator_notes':['different note']}) is None


@pytest.mark.parametrize('failure',[None,'middle','whole'])
def test_alternate_cuts_require_one_verified_chain_on_the_same_audio(tmp_path,monkeypatch,failure):
    from audiobook import quote_timing

    parts = ['the gate','opens softly','after dusk']
    samples = RATE*3//5
    gap = RATE//5
    voice = (np.cos(np.arange(samples)*.16)*5000).astype('<i2').tobytes()
    pcm,receipt = validate_pcm(voice+bytes(gap*2)+voice+bytes(gap*2)+voice,' '.join(parts))
    quiet = [[samples,samples+gap],[samples*2+gap,samples*2+gap*2]]
    _,earlier,_ = continued_dialogue.alternate_positions(quiet[0])
    _,_,later = continued_dialogue.alternate_positions(quiet[1])
    total = receipt['samples']
    needs = {(0,earlier):0,(earlier,later):1,(later,total):2}
    root = tmp_path/'joint'
    root.mkdir()
    (root/'audio.pcm').write_bytes(pcm)
    calls = []

    def timed(recipe,path,record,text,spellings):
        if failure=='middle' and path.name==f'{earlier}-{later}':
            return [[{'word':'changed'}]]
        return [[{'word':word} for word in words(text)] for _ in recipe['models']]

    def complete(recipe,path,record):
        assert path==root
        points = [0,quiet[0][0],quiet[0][1],quiet[1][0],quiet[1][1],total-1]
        result = [{'word':word,'first':point/RATE,'last':point/RATE}
                  for word,point in zip(words(' '.join(parts)),points,strict=True)]
        return [*result,{'word':'extra','first':total/RATE,'last':total/RATE}] if failure=='whole' else result

    def fragments(recipe,takes):
        calls.append(len(takes))
        result = []
        for path,record in takes:
            index = None
            if '-' in path.name:
                edges = tuple(map(int,path.name.split('-')))
                assert (path/'audio.pcm').read_bytes()==pcm[2*edges[0]:2*edges[1]]
                index = needs.get(edges)
            result.append([{'word':word} for word in words(parts[index])] if index is not None
                          else [{'word':'changed'}])
        return result

    monkeypatch.setattr(quote_timing,'timed_transcripts',timed)
    monkeypatch.setattr(quote_timing,'observe_fluid',complete)
    monkeypatch.setattr(quote_timing,'observe_fluid_many',fragments)
    checks = {'fluid':{},'models':['a','b']}
    cut = continued_dialogue.sound_parts(root,receipt,parts,checks,retry_positions=True)
    if failure:
        assert cut['split'] is None
        if failure=='whole':
            assert cut['reason']=='unconfirmed_token_alignment' and not calls
        else:
            assert cut['reason']=='unconfirmed_fragment_words'
    else:
        assert cut['split']==[earlier,later] and cut['placement']=='verified_alternative'
        edges,_ = continued_dialogue.cut_geometry(cut,total,len(parts))
        assert b''.join(pcm[2*a:2*b] for a,b in zip(edges,edges[1:]))==pcm
        assert calls==[3,3,3,1]
    assert not list(root.glob('cut-check-*'))


@pytest.mark.parametrize('condition',['valley','weak_speech','step','wrong_words'])
def test_low_level_cut_requires_both_local_signal_and_verified_slices(tmp_path,monkeypatch,condition):
    from audiobook import quote_timing

    parts = ['“There you are,”','she wanted to finish.']
    sound = np.full(RATE//2,140 if condition=='weak_speech' else 1000,dtype='<i2')
    guard = continued_dialogue.CUT_GUARD
    valley = np.full(guard*2,55,dtype='<i2')
    if condition=='step':
        valley[guard] = 95
    data = b''.join(section.tobytes() for section in (sound,valley,sound))
    data,receipt = validate_pcm(data,' '.join(parts))
    (tmp_path/'audio.pcm').write_bytes(data)
    start,end = len(sound),len(sound)+len(valley)
    expected = [words(part) for part in parts]

    def timed(recipe,path,record,text,spellings):
        return [[{'word':word} for word in words(text)] for _ in recipe['models']]

    def fluid(recipe,path,record):
        return [{'word':word,'first':point/RATE,'last':point/RATE}
                for index,phrase in enumerate(expected)
                for point in (start if index==0 else end,) for word in phrase]

    def sliced(recipe,takes):
        assert len(takes)==2
        return [[{'word':word} for word in phrase]
                for phrase in (expected if condition!='wrong_words' else (expected[0],['changed']))]

    monkeypatch.setattr(quote_timing,'timed_transcripts',timed)
    monkeypatch.setattr(quote_timing,'observe_fluid',fluid)
    monkeypatch.setattr(quote_timing,'observe_fluid_many',sliced)
    recipe = {'fluid':{},'models':['a','b']}
    previous = continued_dialogue.sound_parts(tmp_path,receipt,parts,recipe,retry_positions=True)
    assert previous['reason']=='no_quiet_cut'
    observed = continued_dialogue.sound_parts(tmp_path,receipt,parts,recipe,retry_positions=True,quiet_valley=True)
    if condition=='valley':
        assert observed['split']==start+guard and observed['quiet']==[start,end]
        assert observed['low_level_cuts']==[0]
        edges,_ = continued_dialogue.cut_geometry(observed,receipt['samples'],2)
        assert b''.join(data[2*a:2*b] for a,b in zip(edges,edges[1:]))==data
    else:
        assert observed['split'] is None
        assert observed['reason']==('unconfirmed_fragment_words' if condition=='wrong_words' else 'no_quiet_cut')


@pytest.mark.parametrize('condition',['settled','active','out_of_agreement','wrong_slice','secondary_disagrees'])
def test_low_floor_requires_common_word_timing_and_an_exact_near_zero_seam(tmp_path,monkeypatch,condition):
    from audiobook import quote_timing

    parts = ('I can stay,','if there is room.')
    words_by_part = [words(part) for part in parts]
    speech = np.full(RATE//2,1000,dtype='<i2')
    pause = np.full(RATE//4,8 if condition!='active' else 40,dtype='<i2')
    pause[::24] = 42
    pause[len(pause)//2-1:len(pause)//2+1] = 0
    pcm,receipt = validate_pcm(speech.tobytes()+pause.tobytes()+speech.tobytes(),' '.join(parts))
    (tmp_path/'audio.pcm').write_bytes(pcm)

    def timed(recipe,path,record,text,spellings):
        if len(recipe['models'])==1:
            return [[{'word':word} for word in words(text)]]
        if text in parts:
            verified = [{'word':word} for word in words(text)]
            alternate = [{'word':'different'}] if condition=='secondary_disagrees' else verified
            return [verified,alternate]
        return [[{'word':word,'end':end,'start':begin}
                 for part,begin,end in zip(words_by_part,(0,.75),(last,1.25),strict=True)
                 for word in part] for last in (.71 if condition=='out_of_agreement' else .5,.5)]

    def emissions(recipe,path,record):
        return [{'word':word,'first':point,'last':point}
                for part,point in zip(words_by_part,(.5,.75),strict=True) for word in part]

    def fragments(recipe,takes):
        return [[{'word':word} for word in part] for part in (
            words_by_part if condition!='wrong_slice' else (words_by_part[0],('different',)))]

    monkeypatch.setattr(quote_timing,'timed_transcripts',timed)
    monkeypatch.setattr(quote_timing,'observe_fluid',emissions)
    monkeypatch.setattr(quote_timing,'observe_fluid_many',fragments)
    recipe = {'fluid':{},'models':['a','b']}
    assert continued_dialogue.sound_parts(tmp_path,receipt,parts,recipe)['split'] is None
    result = continued_dialogue.sound_parts(tmp_path,receipt,parts,recipe,quiet_floor=True,verify_floor=True)
    if condition=='settled':
        split = result['split']
        assert result['low_floor_cuts']==[0]
        assert split==len(speech)+len(pause)//2
        edges,_ = continued_dialogue.cut_geometry(result,receipt['samples'],2)
        assert b''.join(pcm[2*a:2*b] for a,b in zip(edges,edges[1:]))==pcm
    else:
        assert result['split'] is None
        disagreement = condition in ('wrong_slice','secondary_disagrees')
        assert result['reason']==('unconfirmed_fragment_words' if disagreement else 'no_quiet_cut')


@pytest.mark.parametrize('condition',['recovered','no_acoustic_gap','distant_observer','wrong_slice'])
def test_early_token_timestamp_can_truncate_a_real_pause(tmp_path,monkeypatch,condition):
    from audiobook import quote_timing

    parts = ('Wait here—','until I return.')
    speech = np.full(RATE//2,1000,dtype='<i2')
    pause = np.full(RATE//20,160 if condition=='no_acoustic_gap' else 0,dtype='<i2')
    pcm,receipt = validate_pcm(speech.tobytes()+pause.tobytes()+speech.tobytes(),' '.join(parts))
    (tmp_path/'audio.pcm').write_bytes(pcm)
    onset = .5+len(pause)/RATE
    early_emission = .51
    names = [words(part) for part in parts]

    def timed(recipe,path,record,text,spellings):
        if len(recipe['models'])==1:
            return [[{'word':word} for word in words(text)]]
        previous = [{'word':word,'end':.49} for word in names[0]]
        return [previous+[{'word':word,'start':begin} for word in names[1]]
                for begin in (onset,.18 if condition=='distant_observer' else .48)]

    def emissions(recipe,path,record):
        return [{'word':word,'first':point,'last':point}
                for part,point in zip(names,(.48,early_emission),strict=True) for word in part]

    def sliced(recipe,takes):
        assert len(takes)==2
        return [[{'word':word} for word in group]
                for group in (names if condition!='wrong_slice' else (names[0],['wrong']))]

    monkeypatch.setattr(quote_timing,'timed_transcripts',timed)
    monkeypatch.setattr(quote_timing,'observe_fluid',emissions)
    monkeypatch.setattr(quote_timing,'observe_fluid_many',sliced)
    recipe = {'fluid':{},'models':['primary','secondary']}
    options = {'quiet_valley':True}
    assert continued_dialogue.sound_parts(tmp_path,receipt,parts,recipe,**options)['reason']=='no_quiet_cut'
    cut = continued_dialogue.sound_parts(tmp_path,receipt,parts,recipe,token_edge=True,**options)
    if condition=='recovered':
        assert cut['token_edge_cuts']==[0]
        assert cut['quiet']==[len(speech),len(speech)+len(pause)]
        geometry = continued_dialogue.cut_geometry(cut,receipt['samples'],2)
        assert geometry and b''.join(pcm[2*a:2*b] for a,b in zip(geometry[0],geometry[0][1:]))==pcm
    else:
        assert cut['split'] is None
        assert cut['reason']==('unconfirmed_fragment_words' if condition=='wrong_slice' else 'no_quiet_cut')


@pytest.mark.parametrize('case',['late','voiced','distant','ambiguous_words'])
def test_late_token_cut_requires_a_real_quiet_run_and_three_independent_slice_reads(tmp_path,monkeypatch,case):
    from audiobook import quote_timing

    parts = ('A voice shouted,','and I fainted.')
    joined = ' '.join(parts)
    speech = np.full(RATE//2,1000,dtype='<i2')
    decay = np.full(RATE*55//1000,180,dtype='<i2')
    gap = np.full(RATE*45//1000,180 if case=='voiced' else 0,dtype='<i2')
    pcm,receipt = validate_pcm(speech.tobytes()+decay.tobytes()+gap.tobytes()+speech.tobytes(),joined)
    (tmp_path/'audio.pcm').write_bytes(pcm)
    names = [words(part) for part in parts]
    observed_slices = []

    def timed(recipe,path,record,text,spellings):
        if text==joined:
            return [[*({'word':word,'end':.49} for word in names[0]),
                     *({'word':word,'start':onset} for word in names[1])]
                    for onset in (.65 if case=='distant' else .596,.22)]
        observed_slices.append((text,len(recipe['models'])))
        reference = [{'word':word} for word in words(text)]
        second = [{'word':'wrong'}] if case=='ambiguous_words' and text==parts[1] else reference
        return [reference,second]

    def emissions(recipe,path,record):
        return [{'word':word,'first':point,'last':point}
                for part,point in zip(names,(.49,.52),strict=True) for word in part]

    monkeypatch.setattr(quote_timing,'timed_transcripts',timed)
    monkeypatch.setattr(quote_timing,'observe_fluid',emissions)
    monkeypatch.setattr(quote_timing,'observe_fluid_many',lambda *_:[
        [{'word':word} for word in part] for part in names])
    recipe = {'fluid':{},'models':['primary','secondary']}
    assert continued_dialogue.sound_parts(tmp_path,receipt,parts,recipe,token_edge=True)['split'] is None
    result = continued_dialogue.sound_parts(tmp_path,receipt,parts,recipe,token_edge=True,late_token=True)
    if case=='late':
        assert result['late_token_cuts']==[0]
        assert result['quiet']==[len(speech)+len(decay),round(.596*RATE)]
        edges,_ = continued_dialogue.cut_geometry(result,receipt['samples'],2)
        assert b''.join(pcm[2*a:2*b] for a,b in zip(edges,edges[1:]))==pcm
    else:
        assert result['split'] is None
        assert result['reason']==('unconfirmed_fragment_words' if case=='ambiguous_words' else 'no_quiet_cut')
    assert observed_slices==([(part,2) for part in parts] if case in ('late','ambiguous_words') else [])


@pytest.mark.parametrize('opening,closing,first_bracket,format',[
    ('"','"','(','txt'),('‘','’','[','txt'),('«','»','(','txt'),('“','”','(','pdf'),
])
def test_parenthetical_replies_remain_independent_during_one_resumed_thought(
        tmp_path,monkeypatch,opening,closing,first_bracket,format):
    from audiobook import full_cast, quote_timing

    def quote(text):
        return opening+text+closing

    text = ('At last Mira recovered her voice, and she went on again:--\n\n'
            f'{quote("I can show you what we found--")} {first_bracket}{quote("I know,")} said Ada)--'
            f'{quote("and where we hid it--")} (Ada began to say {quote("I once found--")} '
            f'but checked herself hastily, and said {quote("Please go on")}) '
            f'{quote("--so we can fetch it tomorrow!")}')
    path = tmp_path/f'parenthetical.{format}'
    if format=='pdf':
        from reportlab.pdfgen import canvas

        pdf = canvas.Canvas(str(path))
        pdf.setFont('Times-Roman',10)
        lines = text.replace(' said Ada)',' said\nAda)').replace(' (Ada began','\n(Ada began').splitlines()
        for line_number,line in enumerate(lines):
            if line:
                pdf.drawString(45,738-line_number*14,line)
        pdf.save()
    else:
        path.write_text(text,encoding='utf-8')
    document = inspect(path)
    old = plan(document,{'full_cast':{}},rule_revision='faithful-167')
    reading = plan(document,{'full_cast':{}})
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(text)
    assert [row['parts'] for row in reading['full_cast']['quotation_fragments']]==[
        row['parts'] for row in old['full_cast']['quotation_fragments']]
    assert not list(continued_dialogue.source_turns(reading,12))
    units = reading['utterances']
    actor = [unit for unit in units if unit['cast']['label']=='Mira']
    replies = [unit for unit in units if unit['cast']['label']=='Ada']
    assert len(actor)==len(replies)==3
    voice = {'reference_sha256':'a'*64,'transcript':'That one is in the garden.'}
    monkeypatch.setattr(full_cast,'effective_voice',lambda *_:voice)
    monkeypatch.setattr(quote_timing,'alignment_models',lambda *_:{'fluid':{}})
    job = {'plan':reading,'backend':{},'continued_dialogue_contract':continued_dialogue.REVISION}
    original = {unit['id']:jobs.clip_key(unit,job) for unit in units}
    continued_dialogue.bind(None,job)
    choices = [continued_dialogue.selection(job,unit) for unit in actor]
    assert [choice['side'] for choice in choices]==[0,1,2]
    assert len({choice['binding'] for choice in choices})==1
    assert {choice['revision'] for choice in choices}=={14}
    assert choices[0]['parts']==['I can show you what we found—','and where we hid it—','so we can fetch it tomorrow!']
    assert [[reply['utterance'] for reply in edge['replies']] for edge in choices[0]['interjections']]==[
        [replies[0]['id']],[unit['id'] for unit in replies[1:]]]
    assert all(jobs.clip_key(unit,job)==original[unit['id']] for unit in units if unit not in actor)


@pytest.mark.parametrize('edit',[
    ('her voice, and she','her voice, and he'),
    ('--because we must go','--Tomorrow we go'),
    ('checked herself','Mira checked Ada'),
    ('(Ada began','(Mira began'),
])
def test_parenthetical_edges_require_a_compatible_report_and_real_independent_reply(tmp_path,edit):
    text = ('Mira recovered her voice, and she continued: “I’ll explain it--” '
            '(Ada began to say “I once heard--” but checked herself, and said “All right”) '
            '“--because we must go.”')
    path = tmp_path/'interruption.txt'
    path.write_text(text,encoding='utf-8')
    assert len(list(continued_dialogue.source_turns(plan(inspect(path),{'full_cast':{}}))))==1
    path.write_text(text.replace(*edit),encoding='utf-8')
    assert not list(continued_dialogue.source_turns(plan(inspect(path),{'full_cast':{}})))


def test_named_action_recovers_an_interruption_with_two_authored_replies(tmp_path):
    text = ('Mira recovered her voice, and she continued: “I’ll explain it--” '
            '(Ada began to say “I once heard--” but Ada checked Mira, and said “All right”) '
            '“--because we must go.”')
    path = tmp_path/'interruption.txt'
    path.write_text(text,encoding='utf-8')
    doc = inspect(path)
    before = plan(doc,{'full_cast':{}},rule_revision='faithful-178')
    reading = plan(doc,{'full_cast':{}})
    assert not list(continued_dialogue.source_turns(before))
    first,last,_ = next(continued_dialogue.source_turns(reading))
    assert first['cast']['label']==last['cast']['label']=='Mira'
    assert [unit['cast']['label'] for unit in reading['utterances']]==[
        'Narrator','Mira','Narrator','Ada','Narrator','Ada','Mira']
    assert words(' '.join(unit['text'] for unit in reading['utterances']))==words(text)


@pytest.mark.parametrize('edit',[
    None,
    ('interrupted Ada','replied Ada'),
    ('"--turn it twice--"','"You should go back."'),
    ('cried Ada.','cried Leon.'),
])
def test_unattributed_pickup_needs_a_printed_interruption_and_both_speaker_anchors(tmp_path,edit):
    text = ('"Two marks!" cried Elias. "Look for the lamp, and when you get there--"\n\n'
            '"I have to find it first," interrupted Ada.\n\n'
            '"--turn it twice--"\n\n'
            '"I will fetch the ladder!" cried Ada.')
    if edit:
        text = text.replace(*edit)
    path = tmp_path/'interrupting-reply.txt'
    path.write_text(text,encoding='utf-8')
    reading = plan(inspect(path),{'full_cast':{}})
    assert not list(continued_dialogue.cross_speaker_links(reading,13))
    links = list(continued_dialogue.cross_speaker_links(reading,14))
    if edit:
        assert not links
        return
    (first,second,edge), = links
    assert first['cast']['label']==second['cast']['label']=='Elias'
    assert [first['text'],second['text']]==[
        '"Look for the lamp, and when you get there--"','"--turn it twice--"']
    inserted = edge['interjections'][0]['inserted_utterances']
    assert [unit['text'] for unit in reading['utterances'] if unit['id'] in inserted]==[
        '"I have to find it first,"','interrupted Ada.']
    assert words(continued_dialogue.interruption_ellipsis(edge))==words(' '.join(edge['parts']))


@pytest.mark.parametrize('format',['txt','pdf'])
def test_an_enclosed_relative_tag_keeps_the_named_actor_and_the_polite_pickup(format):
    from audiobook.core import Block, Document

    parts = ('“If you please, miss,” said Charley, to whom I looked',
             'in some astonishment, “Jenny says that she kept the handkerchief.',
             'I think it was yours, miss.”')
    if format=='pdf':
        blocks = [Block(f'b{i}',line,{'format':'pdf','page':1,'line':i+1,
                  'rect':[54,720-i*14,480,731-i*14]}) for i,line in enumerate(parts)]
    else:
        blocks = [Block('scene',' '.join(parts),{})]
    document = Document('The handkerchief',format,'edition',blocks)
    old = plan(document,{'full_cast':{}},rule_revision='faithful-174')
    current = plan(document,{'full_cast':{}})
    assert not list(continued_dialogue.source_turns(old,18,document=document.json()))
    prior_quotes = old['full_cast']['quotation_fragments']
    lead,resumption = current['full_cast']['quotation_fragments']
    assert [row['parts'] for row in (lead,resumption)]==[row['parts'] for row in prior_quotes]
    assert lead['turn']==resumption['turn'] and lead['speaker']==resumption['speaker'] is not None
    units = current['utterances']
    assert [unit['cast']['label'] for unit in units]==['Charley','Narrator','Charley','Charley']
    assert units[1]['text']=='said Charley, to whom I looked in some astonishment,'
    first,second,edge = next(continued_dialogue.source_turns(current,document=document.json()))
    assert (first,second)==(units[0],units[2]) and edge['reporter']==units[1]['id']
    assert edge['parts']==['If you please, miss,','Jenny says that she kept the handkerchief.']
    assert 'I think' in units[3]['text']
    assert [word for unit in units for word in words(unit['text'])]==words(' '.join(parts))


@pytest.mark.parametrize(('tag','tail','who'),[
    ('said Charley, to whom I said,','“I will take it.”',None),
    ('said Charley, who asked Ada,','“Will you take it?”','Charley'),
    ('said Charley, who turned to Ada,','“I will take it,” Ada replied.','Ada'),
    ('said Charley, to whom I looked in astonishment.','“The door is open.”',None),
    ('said Charley, to whom I looked in astonishment,','“The door is open.”','Charley'),
])
def test_relative_tag_needs_a_single_report_and_a_continuing_thought(tag,tail,who):
    from audiobook.core import Block, Document

    line = f'“The linen is dry,” {tag} {tail}'
    document = Document('The handkerchief','text','edition',[Block('scene',line,{})])
    current = plan(document,{'full_cast':{}})
    first,last = current['full_cast']['quotation_fragments']
    actors = {row['id']:row['label'] for row in current['full_cast']['roles']}
    assert actors.get(last['speaker'])==who
    if 'who asked Ada' in tag:
        assert last['relative_speech_report'] and first['turn']!=last['turn']
        assert all(row['label']!='Ada' for row in current['full_cast']['roles'])
    assert not list(continued_dialogue.source_turns(current))
