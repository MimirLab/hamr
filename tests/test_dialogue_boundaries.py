"""Source through spoken roles, with controls for ambiguous and historical readings."""
import pytest

from audiobook import planner
from audiobook.full_cast import Analysis
from audiobook.intake import inspect_source
from audiobook.text_source import project_chapters


def source(tmp_path, *paragraphs):
    path = tmp_path/'book.txt'
    path.write_text('\n\n'.join(paragraphs),encoding='utf-8',newline='')
    return inspect_source(path,offline=True)


def read(doc,rule=planner.RULES):
    return planner.plan(doc,{'full_cast':{}},rule_revision=rule)


def owners(plan):
    cast = plan['full_cast']
    names = {role['id']:role['label'] for role in cast['roles']}
    return [names.get(row['speaker']) for row in cast['quotation_fragments']]


@pytest.mark.parametrize('line,expected',[
    ('Nora turned to look, and after a moment exclaimed, “Away!”','Nora'),
    ('Nora spoke, and in a measured manner said, “Away!”','Nora'),
    ('At length Nora spoke, and in a\r\nconstrained manner said, “Away!”','Nora'),
    ('At length Nora spoke, and in a constrained manner said, “Away!”','Nora'),
    ('Nora was again deep in thought, and after a time exclaimed, “Away!”','Nora'),
    ('To this Nora very solemnly replied, “Away!”','Nora'),
    ('Nora leaned forward and while examining her map said in a whisper, “Away!”','Nora'),
    ('“Away!” cried the courier urgently.','the courier'),
    ('“Away!” said the police agent loftily.','the police agent'),
    ('“Away!” said Nora’s father.','Nora’s father'),
    ('“Away!” said Lily.','Lily'),
    ('“Away!” René answered.','René'),
])
def test_attachment_preserves_the_whole_report_and_exact_subject(tmp_path,line,expected):
    doc = source(tmp_path,'“Yes,” Nora said.','“No,” Daniel said.',line)
    plan = read(doc)
    row = plan['full_cast']['quotation_fragments'][-1]
    assert row['basis']=='explicit_reporting_clause' and owners(plan)[-1]==expected
    span = row['mention']
    assert line[span['start']:span['end']]==expected
    units = [u for u in plan['utterances'] if doc.blocks[-1].id in u['sources']]
    assert [u['cast']['label'] for u in units if u['text']=='“Away!”']==[expected]
    assert ' '.join(u['text'] for u in units if u['cast']['speaker']=='narrator')==' '.join(line.replace('“Away!”','').split())


def test_inverted_pair_is_shared_but_a_second_subject_with_its_own_verb_is_not(tmp_path):
    doc = source(tmp_path,'“Yes,” Nora said.','“No,” Daniel said.',
                 '“Away!” said Nora and Daniel.','“Wait!” said Nora and Daniel laughed.')
    plan = read(doc)
    assert [u['cast']['label'] for u in plan['utterances'] if u['text']=='“Away!”']==['Nora','Daniel']
    assert 'shared_dialogue' not in plan['full_cast']['quotation_fragments'][-1]
    assert any(u['text']=='said Nora and Daniel.' for u in plan['utterances'])


@pytest.mark.parametrize('year',["In the summer of '81 we slept.","The year '79 was cold.",
                                 "In the early '60's we slept.","In May ’67 we slept.",
                                 "Between the years '82 and '90 the road was closed."])
def test_abbreviated_year_does_not_swallow_later_speech(tmp_path,year):
    doc = source(tmp_path,year,"'89 people,' said John.",'“Close the door,” Nora said.')
    plan = read(doc)
    assert owners(plan)==['John','Nora']
    assert plan==read(doc)


def test_place_elision_inside_a_long_account_preserves_nested_and_following_dialogue(tmp_path):
    doc = source(tmp_path,'"Listen," said John. "In \'84 I went to \'Haven. I heard \'Go now,\' said he, \'and hurry!\'',
                 '"I stayed in \'Haven. After that I went home."','"Then what?" asked Dora.')
    plan = read(doc)
    assert owners(plan)[-1]=='Dora'
    assert any(unit['text']=='"Then what?"' and unit['cast']['label']=='Dora' for unit in plan['utterances'])


def test_damaged_quote_does_not_license_a_cross_scene_reader(tmp_path):
    doc = source(tmp_path,'Chapter I','“Come,” said the lady.','Chapter II',
                 "He read 'lost forever.",'“Run,” said the lady.')
    old,plan = read(doc,'faithful-593'),read(doc)
    assert any(u['cast']['label']=='the lady' and 'Run' in u['text'] for u in old['utterances'])
    assert all(u['cast']['speaker']=='narrator' for u in plan['utterances'] if 'Run' in u['text'])
    analysis = Analysis(doc,{},identity_revision=462)
    block = analysis.document.blocks[-1]
    role, = [r for r in analysis.roles.values() if r['label']=='the lady']
    scene = analysis.discovery['block_scenes'][block.id]
    assert not analysis.known_attribution(block)
    role['scope_scenes'] = [scene,scene+1]
    assert analysis.known_attribution(block)[0]['speaker']==role['id']
    role['scope_scenes'] = [scene+1]
    assert not analysis.known_attribution(block)
    role.pop('scope_scenes')
    role['scope_scene'] = None
    assert analysis.known_attribution(block)[0]['speaker']==role['id']
    # Filter source roles in their original scopes before deduplicating
    # aliases of the same explicitly merged participant.
    analysis.source_roles = [dict(role),dict(role,id='other',scope_scene=scene+1)]
    analysis.role_redirects = {role['id']:'merged'}
    assert analysis.known_attribution(block)[0]['speaker']=='merged'
    analysis.source_roles[1]['scope_scene'] = scene
    assert not analysis.known_attribution(block)
    analysis.role_redirects['other'] = 'merged'
    assert analysis.known_attribution(block)[0]['speaker']=='merged'


def test_later_self_introduction_records_the_claim_once_without_renaming_the_role(tmp_path):
    doc = source(tmp_path,'“My name,” answered our visitor, “is probably familiar to you. I am Robert Heath, of the firm.”')
    plan = read(doc)
    claim, = plan['full_cast']['naming_observations']
    name = claim['name']
    assert doc.blocks[0].source[name['start']:name['end']]==claim['alias']=='Robert Heath'
    assert claim['status']=='provisional' and claim['independent_statements']==[]
    assert owners(plan)==['our visitor','our visitor']
    assert all('Robert Heath' not in r.get('aliases',[]) for r in plan['full_cast']['roles'])
    assert 'naming_observations' not in read(doc,'faithful-593')['full_cast']


@pytest.mark.parametrize('words',['He said, ‘I am Robert Heath.’','I am not Robert Heath.','I am Ready.'])
def test_no_self_introduction_from_quoted_denied_or_ambiguous_words(tmp_path,words):
    doc = source(tmp_path,'“Listen to me. '+words+'” said our visitor.')
    assert not read(doc)['full_cast'].get('naming_observations')


def test_relative_has_a_scoped_voice_cue_but_no_global_identity(tmp_path):
    doc = source(tmp_path,'Chapter I','“Take it!” cried his wife.','Chapter II','“Leave it!” cried his wife.')
    cast = read(doc)['full_cast']
    speakers = {q['speaker'] for q in cast['quotation_fragments']}
    assert len(speakers)==2
    for speaker in speakers:
        proposal = cast['dossiers'][speaker]['actor_proposal']
        assert proposal['profile']['placement']=='feminine'
        assert proposal['source_portrayal']['reported_subject']['block'] in {b.id for b in doc.blocks}


def test_third_participant_blocks_mechanical_alternation_but_never_overrules_a_report(tmp_path):
    def exchange(answer):
        return source(tmp_path,'“Please listen,” said Lord Grey.','“I should have told you.”',
                      answer,'“We can explain,” remarked the stranger.')
    doc = exchange('“Perhaps, Mrs. Green, you would like to sit down?”')
    assert owners(read(doc,'faithful-593'))[1]=='the stranger'
    assert owners(read(doc))==['Lord Grey',None,None,'the stranger']
    from audiobook.cast_analysis import targets

    analysis = Analysis(doc,{},identity_revision=462,shared_speech=True)
    pending = list(targets(analysis))
    assert [q['parts'][0]['block'] for q in pending]==[doc.blocks[i].id for i in (1,2)]
    assert all(len(q['roles'])==2 for q in pending)
    assert owners(read(exchange('“Would you like to sit down?”')))[1]=='the stranger'
    explicit = exchange('“Mrs. Green, you may sit down,” said Daniel.')
    assert owners(read(explicit))[2]=='Daniel'


def test_nested_text_navigation_is_a_repeatable_projection_with_source_bound_ordinals(tmp_path):
    doc = source(tmp_path,'Contents','Chapter I','Chapter II','Book I','Chapter I',
                 'The morning dawned bright and early.','Chapter III','They walked beside the water.',
                 'Book II','Chapter I','A second winter came at last.','Chapter II','The gate was open.')
    before = doc.json()
    projected = project_chapters(doc)
    headings = [b for b in projected.blocks if b.role=='heading']
    assert [h.source for h in headings]==['Book I','Chapter I','Chapter III','Book II','Chapter I','Chapter II']
    assert len({h.locator['chapter_id'] for h in headings})==len(headings)
    assert [(b.id,b.source) for b in doc.blocks]==[(b.id,b.source) for b in projected.blocks]
    assert project_chapters(projected)==projected and doc.json()==before
    assert len(read(doc,'faithful-593')['chapters'])==1
    assert len(read(doc)['chapters'])==7
    assert doc.json()==before


def test_story_headings_wrap_but_clauses_and_contents_stay_in_the_reading(tmp_path):
    doc = source(tmp_path,'ADVENTURE I. FIRST','ADVENTURE II. SECOND',
                 'ADVENTURE I.\nTHE LIGHT','They saw the flashing light.',
                 'II. THE STORM','They watched the wind rise.')
    plan = read(doc)
    assert len(plan['chapters'])==3
    assert 'ADVENTURE one' in ' '.join(u['text'] for u in plan['utterances'])
    assert all(any(b.id in u['sources'] for u in plan['utterances']) for b in doc.blocks)
    plain = source(tmp_path,'1. Terms','This agreement is binding.','2. Conditions','Every clause will apply.')
    assert project_chapters(plain) is plain


@pytest.mark.parametrize('ending',['EXAMPLE','WRONG'])
def test_older_publisher_heading_still_requires_agreeing_markers(tmp_path,ending):
    doc = source(tmp_path,"Project Gutenberg's Example, by A. Writer",
                 '*** START OF THIS PROJECT GUTENBERG EBOOK EXAMPLE ***',
                 'The story is still here.',
                 f'*** END OF THIS PROJECT GUTENBERG EBOOK {ending} ***','License text.')
    assert any(b.role=='furniture' for b in doc.blocks)==(ending=='EXAMPLE')
    assert any('The story is still here.' in u['text'] for u in read(doc)['utterances'])


def test_dense_list_with_nested_titles_cannot_prove_a_body_sequence(tmp_path):
    doc = source(tmp_path,'Book I','Chapter I The First Morning','Chapter II A New Day',
                 'Book II','Chapter I The First Morning','Chapter II Another New Day')
    assert project_chapters(doc) is doc


@pytest.mark.parametrize('wrap',[' ','\n','\r\n'])
def test_soft_wrap_counts_once_at_action_length_limit(tmp_path,wrap):
    action = ' and sat down at the bench with his pad in his hand and a bundle of notes before him.'
    # The matcher allows 84 characters between the action and its final stop.
    assert len(action.rstrip('.'))==84
    line = 'Daniel rose'+action.replace(' and a ',wrap+'and a ')+' “Wait here,” he said.'
    doc = source(tmp_path,'“Leave,” said Daniel.',line)
    plan = read(doc)
    assert owners(plan)[-1]=='Daniel'
    part = plan['full_cast']['quotation_fragments'][-1]['parts'][0]
    assert line[part['start']:part['end']]=='“Wait here,”'


def test_compact_match_keeps_authored_breaks_and_masked_text(tmp_path):
    from audiobook.source_passages import compact_soft_wraps

    block, = source(tmp_path,'Mira turned\r\nand waited.').blocks
    visible = 'turned  and waited.'
    assert compact_soft_wraps(block,5,visible)=='turned and waited.'
    masked = visible.replace('and','   ')
    assert compact_soft_wraps(block,5,masked)==masked
    block.locator['authored_line_breaks'] = True
    assert compact_soft_wraps(block,5,visible)==visible


@pytest.mark.parametrize('mark',["'",'?'])
def test_continued_quote_preserves_the_opening_and_all_independent_reports(tmp_path,mark):
    passage = ['"Remember the poem.', '"'+mark+"Before the day, the sun will rise.'", '"That is all."']
    reports = ['"Leave," said Jane.','"Stay," said Ruth.']*28
    doc = source(tmp_path,*passage,'The day began.',*reports)
    original = doc.json()
    result = read(doc)
    first,*later = result['full_cast']['quotation_fragments']
    assert first['parts']==[dict(block=b.id,start=0,end=len(b.source)) for b in doc.blocks[:3]]
    assert owners(result)[1:]==['Jane','Ruth']*28
    assert all(f['basis']=='explicit_reporting_clause' for f in later)
    assert [f['parts'][0]['block'] for f in later]==[b.id for b in doc.blocks[4:]]
    assert doc.json()==original
    if mark=='?':
        assert len(read(doc,'faithful-594')['full_cast']['quotation_fragments'])<56


def test_long_intact_speech_with_nested_verse_and_contractions_stays_together(tmp_path):
    doc = source(tmp_path,'"This is the first line.',
                 *['"She wrote, \'Wait until it’s light.\'']*150,
                 '"That is the end," said Jane.','"Thank you," said Ruth.')
    result = read(doc)
    first,last = result['full_cast']['quotation_fragments']
    assert [p['block'] for p in first['parts']]==[b.id for b in doc.blocks[:-1]]
    assert owners(result)==['Jane','Ruth']
    assert last['parts'][0]['block']==doc.blocks[-1].id


@pytest.mark.parametrize('subject,tag,owner',[
    ('Iris was','she','Iris'),('Maya was','she','Maya'),
    ('Both women were','she',None),('Iris was','Maya','Maya')])
def test_restarted_phrase_uses_the_interrupted_report_and_keeps_the_narrator(tmp_path,subject,tag,owner):
    doc = source(tmp_path,'“We can leave soon,” Iris said. She folded her map.',
                 '“I heard you,” Maya said.',f'{subject} still hyperventilating.',
                 f'“Okay,” {tag} gasped, “Okay, everyone, stay together!”','“We have time,” Iris said.')
    result = read(doc)
    assert owners(result)==['Iris','Maya',owner,owner,'Iris']
    if owner:
        units = [u for u in result['utterances'] if doc.blocks[3].id in u['sources']]
        assert [u['cast']['label'] for u in units]==[owner,'Narrator',owner]
        assert units[1]['text']==tag+' gasped,'


def test_question_tag_is_not_an_independent_witness_for_a_reply(tmp_path):
    from audiobook.cast_analysis import targets

    doc = source(tmp_path,'“Will you do it?” asked Alex.',
                 'A noise came from below. “It is done,” said she. “The gate is closed.”',
                 '“Well done!” cried Alex.')
    assert owners(read(doc,'faithful-594'))==['Alex','Alex',None,'Alex']
    current = read(doc)
    assert owners(current)==['Alex',None,None,'Alex']
    reply = current['full_cast']['quotation_fragments'][1]
    assert reply['id'] in {t['id'] for t in targets(Analysis(doc,{},identity_revision=463))}
    assert [e['kind'] for e in reply['candidates'][0]['evidence']]==['local_reported_turn']
    for answer in ('Alex smiled. “Please,” she said.', '“Please,” she added.'):
        control = source(tmp_path,'“Will you do it?” asked Alex.',answer,'“Please stay!” cried Alex.')
        assert owners(read(control))==['Alex']*3


@pytest.mark.parametrize('start,end',[
    ("We met on 'Change.", "He sent 'em home."),
    ("We were two 'prentices.", "We worked to our hearts' content."),
    ("We were two 'prentices.", "Night fell.")])
def test_elisions_cannot_own_two_independent_tagged_paragraphs(tmp_path,start,end):
    doc = source(tmp_path,start,'"Listen," said Nora.','"Wait," said Iris.',end)
    before = doc.json()
    result = read(doc)
    assert owners(result)==['Nora','Iris']
    for q,b in zip(result['full_cast']['quotation_fragments'],doc.blocks[1:3],strict=True):
        part, = q['parts']
        assert part['block']==b.id and b.source[part['start']:part['end']]==b.source.split(' said')[0]
    assert doc.json()==before
    assert owners(read(doc,'faithful-597'))!=['Nora','Iris']


def test_nested_dialect_does_not_delay_a_continued_speech_close(tmp_path):
    doc = source(tmp_path,'"I am sure; \'tis late.', '"Stand back!" said Iris.',
                 'The crew fell silent.', '"\'Tis true," said Nora.', '"I agree," said Pat.')
    result = read(doc)
    assert owners(result)==['Iris','Nora','Pat']
    assert [len(q['parts']) for q in result['full_cast']['quotation_fragments']]==[2,1,1]
    assert owners(read(doc,'faithful-597'))==['Nora','Pat']
    # A quoted imperative with a real closing mark remains intact.
    doc = source(tmp_path,"'Change the lock,' said Iris.",'"Read the word \'Change\' again," said Pat.')
    assert owners(read(doc))==owners(read(doc,'faithful-597'))==['Iris','Pat']


def test_letter_signature_never_offers_narration_for_reassignment(tmp_path):
    doc = source(tmp_path,'"I am, dear Madam,\n"Your most obedient\n"humble servant,\n"JOHN RIVERS."',
                 'She unfolded the letter.','"Hello!" said Nina.')
    result = read(doc)
    assert owners(result)[-1]=='Nina'
    assert not any(p['block']==doc.blocks[1].id
                   for q in result['full_cast']['quotation_fragments'] for p in q['parts'])
    assert any('She unfolded' in u['text'] and u['cast']['label']=='Narrator' for u in result['utterances'])


def test_same_title_and_surname_cannot_establish_two_speakers(tmp_path):
    def scene(first,last):
        return source(tmp_path,f'"Hurry," said {first}.','"There is a storm."',
                      '"It is near."',f'"We know," said {last}.')
    doc = scene('Mr. Stone','Mr. Alan Stone')
    assert owners(read(doc,'faithful-597'))[1:3]==['Mr. Alan Stone','Mr. Stone']
    assert owners(read(doc))==['Mr. Stone',None,None,'Mr. Alan Stone']
    for first,last in [('Mr. Stone','Mrs. Stone'),('Mr. Ben Stone','Mr. Alan Stone')]:
        distinct = scene(first,last)
        assert owners(read(distinct))==[first,last,first,last]


@pytest.mark.parametrize('lead,line,owner',[
    ('Nora turned her eyes to his face.', '"Perhaps," he replied.',None),
    ('Nora turned her eyes to his face.', '"Perhaps," she replied.','Nora'),
    ('Nora opened the door.', '"You have been busy, Nora," he said.',None),
    ('Nora opened the door.', '"You have been busy," she said.','Nora')])
def test_local_pronoun_witnesses_check_both_proximity_and_later_exchange(tmp_path,lead,line,owner):
    doc = source(tmp_path,'"Come in," said Nora.',lead,line,'"Thank you," said Nora.')
    assert owners(read(doc,'faithful-597'))[1]=='Nora'
    assert owners(read(doc))==['Nora',owner,'Nora']


def test_verse_end_cannot_open_a_turn_for_the_next_speaker():
    from audiobook.importers import epub
    from test_epub_reference_sections import package
    doc = epub(package({'book':"""<pre>The moon is rising high,
The clouds are turning white.
The birds are flying by,
The lamps are burning bright.'

[The next stanza follows.]
The meadow lies below,
The river runs in sight.</pre>
<p>'Sing it again!' cried Nora.</p>"""}))
    result = read(doc)
    assert owners(result)==['Nora']
    assert all(u['cast']['label']=='Narrator' for u in result['utterances'] if doc.blocks[0].id in u['sources'])
    assert any('meadow' in u['text'] for u in result['utterances'])


@pytest.mark.parametrize('straight',[False,True])
def test_possessive_inside_dialogue_preserves_owners_and_solo_whisper(tmp_path,straight):
    def form(text):
        return text.replace('‘',"'").replace('’',"'") if straight else text

    for raw in ('‘Tell the girls’ mother I’m sorry,’ whispered Mara, ‘and keep the lantern low.’',
                '‘She left the girls’ mother at the boys’ school,’ whispered Mara.',
                '‘I saw James’ car,’ whispered Mara.'):
        text=form(raw)
        doc=source(tmp_path,text)
        before=doc.json()
        result=read(doc)
        count=2 if 'lantern' in raw else 1
        assert owners(result)==['Mara']*count
        assert [q['delivery'] for q in result['full_cast']['quotation_fragments']]==['whisper']*count
        unit,=planner.plan(doc)['utterances']
        cue=unit['performance_candidate']
        assert cue['recipe']=='whisper' and cue['speech']==text==unit['text']
        assert 'ʼ' not in cue['synthesis']
        assert doc.json()==before
    wrapped=source(tmp_path,form('‘Tell the girls’ mother'),form('I am sorry,’ whispered Mara.'))
    assert owners(read(wrapped))==['Mara']
    unit,=planner.plan(wrapped)['utterances']
    assert unit['performance_candidate']['recipe']=='whisper'
    nested=source(tmp_path,form('“He said, ‘I saw the girls’ mother,’” whispered Mara.'))
    assert owners(read(nested))==['Mara']
    for text,owner in [('‘Mind the boats’ said Ivo.','Ivo'),('‘Send the girls’ whispered Mara.','Mara')]:
        assert owners(read(source(tmp_path,form(text))))==[owner]


@pytest.mark.parametrize('first,last',[('Chapter One','Chapter Two'),('PART TWENTY-ONE','PART TWENTY-TWO'),
                                       ('Prologue','Epilogue')])
def test_non_numeric_headings_need_a_body_between_siblings(tmp_path,first,last):
    prose='The sun rose above the river.'
    doc=source(tmp_path,first,prose,last,'The boat reached the sea.')
    before=doc.json()
    assert planner.plan(doc)['chapters']==read(doc)['chapters']==[first,last]
    assert read(doc,'faithful-599')['chapters']==['Opening']
    assert doc.json()==before
    assert read(source(tmp_path,first,last,prose))['chapters']==['Opening']


def test_a_later_elision_does_not_confirm_a_possessive():
    from audiobook.boundaries import possessive_apostrophes

    for text in ("We 'd jes' as well be goin' home.","One of the 'ups and downs' out o' the way."):
        assert not list(possessive_apostrophes(text))


def test_structural_list_boundaries_do_not_split_sentence_continuations(tmp_path):
    from test_epub_reference_sections import epub,package

    doc=epub(package({'story':'<ul><li>Milk</li><li><p>Eggs</p></li><li>Bread</li></ul><p>Then she left.</p>'}))
    for result in (planner.plan(doc),read(doc)):
        assert [u['text'] for u in result['utterances']]==['Milk','Eggs','Bread','Then she left.']
        assert [u['sources'] for u in result['utterances']]==[[b.id] for b in doc.blocks]
    for left,right in [('She expected','Alice to return.'),('The winning team was','New York.'),
                       ('The names were:','Alice and Bob.'),('“I know','the way,” she said.')]:
        unit,=planner.plan(source(tmp_path,left,right))['utterances']
        assert unit['text']==left+' '+right
