"""Source canaries specify order independently of the extractor/navigation."""
import io
import json
import subprocess
import sys
import zipfile
from audiobook.importers import epub
from audiobook.planner import plan


def book(resources,spine,nav='',manifest_order=None):
    data=io.BytesIO()
    with zipfile.ZipFile(data,'w') as z:
        z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        keys=manifest_order or list(resources)
        manifest=''.join('<item id="'+name+'" href="'+name+'.xhtml"/>' for name in keys)
        manifest+='<item id="nav" href="nav.xhtml" properties="nav"/>'
        z.writestr('book.opf','<package><metadata><title>Coverage control</title><language>en</language></metadata><manifest>'+manifest+'</manifest><spine>'+''.join('<itemref idref="'+name+'"/>' for name in spine)+'</spine></package>')
        for name,body in resources.items():z.writestr(name+'.xhtml','<html xmlns:epub="http://www.idpf.org/2007/ops"><body>'+body+'</body></html>')
        z.writestr('nav.xhtml','<html xmlns:epub="http://www.idpf.org/2007/ops"><body>LINEAR_NAV_PREFIX<nav epub:type="toc">'+nav+'</nav></body></html>')
    return data.getvalue()


def speech(p):return ' '.join(u['text'] for u in p['utterances'])


def test_inline_objects_and_hidden_text_have_source_supported_positions():
    doc=epub(book({'c':'<p>BEFORE <img alt="ALTERNATIVE"/> AFTER.</p><p>LEFT <svg role="img" aria-label="RELATIONSHIP"><circle/></svg> RIGHT.</p><p>KEPT <span hidden="hidden">HIDDEN_ONLY</span> TAIL.</p>'},['c']))
    p=plan(doc);text=speech(p)
    assert 'BEFORE ALTERNATIVE AFTER.' in text and 'LEFT RELATIONSHIP RIGHT.' in text
    assert 'KEPT TAIL.' in text and 'HIDDEN_ONLY' not in text
    assert any('HIDDEN_ONLY' in d['source'] for d in p['decisions'])
    assert not p['issues']


def test_svg_title_and_aria_reference_are_read_once_in_their_source_position():
    body='<p>FIRST <svg><title>DRAWING_TITLE</title><circle/></svg> SECOND.</p><p>THIRD <svg aria-labelledby="label"><circle/></svg> FOURTH.</p><p hidden="hidden" id="label">REFERENCED_LABEL</p>'
    p=plan(epub(book({'c':body},['c'])))
    assert 'FIRST DRAWING_TITLE SECOND.' in speech(p)
    assert 'THIRD REFERENCED_LABEL FOURTH.' in speech(p)
    assert speech(p).count('DRAWING_TITLE')==speech(p).count('REFERENCED_LABEL')==1


def test_nav_is_an_ordered_view_and_does_not_omit_preface_or_reorder_spine(tmp_path):
    resources={'preface':'<h1>Preface</h1><p>PREFACE_CANARY.</p>',
        'a':'<p id="first">ALPHA_CANARY. <span id="middle">BETA_CANARY.</span> TAIL_CANARY.</p>',
        'b':'<p>CONTINUATION_CANARY.</p><h1 id="later">Same label</h1><p>GAMMA_CANARY.</p>'}
    nav='<a href="a.xhtml#first">Same label</a><a href="a.xhtml#middle">Second interval</a><a href="b.xhtml#later">Same label</a><a href="b.xhtml#missing">Broken anchor</a>'
    source=book(resources,['preface','a','b','a'],nav,manifest_order=['b','a','preface'])
    path=tmp_path/'control.epub';path.write_bytes(source)
    result=subprocess.run([sys.executable,'-m','audiobook','--home',str(tmp_path/'state'),'plan',str(path),'--json'],check=True,capture_output=True,text=True)
    p=json.loads(result.stdout);text=speech(p)
    expected=['PREFACE_CANARY.','ALPHA_CANARY.','BETA_CANARY.','TAIL_CANARY.','CONTINUATION_CANARY.','GAMMA_CANARY.','ALPHA_CANARY.','BETA_CANARY.','TAIL_CANARY.']
    assert [word for word in text.split() if 'CANARY.' in word]==expected
    assert 'LINEAR_NAV_PREFIX' not in text
    assert next(u for u in p['utterances'] if 'CONTINUATION_CANARY.' in u['text'])['chapter']=='Second interval'
    assert next(u for u in p['utterances'] if 'BETA_CANARY.' in u['text'])['chapter']=='Second interval'
    assert any('missing' in warning for warning in p['warnings'])
    assert not p['issues']


def test_equal_adjacent_titles_remain_distinct_source_intervals():
    p=plan(epub(book({'c':'<p id="one">FIRST_CANARY.</p><p id="two">SECOND_CANARY.</p>'},['c'],
        '<a href="c.xhtml#one">Same</a><a href="c.xhtml#two">Same</a>')))
    assert p['chapters']==['Same','Same']
    assert len({u['chapter_id'] for u in p['utterances']})==2


def test_heading_group_titles_keep_one_chapter_and_leave_the_opening_prose_separate():
    body = ('<section id="one"><hgroup><h2>I</h2><p epub:type="title">Thery’s Trade</p>'
            '<p hidden="hidden">HIDDEN_TITLE</p></hgroup><p>Four men sat about a table.</p></section>'
            '<section><hgroup><p>Part Two</p><h2 id="two">The Chase</h2></hgroup>'
            '<p>They left the room.</p></section>')
    nav = '<a href="c.xhtml#one">I: Thery’s Trade</a><a href="c.xhtml#two">II: The Chase</a>'
    doc = epub(book({'c':body},['c'],nav))
    for policy in ({},{'full_cast':{}}):
        p = plan(doc,policy)
        assert p['chapters']==['I: Thery’s Trade','II: The Chase']
        assert [u['text'] for u in p['utterances']]==[
            'I','Thery’s Trade','Four men sat about a table.','Part Two','The Chase','They left the room.']
        assert len({u['chapter_id'] for u in p['utterances'][:3]})==1
        assert len({u['chapter_id'] for u in p['utterances'][3:]})==1
        assert all(p['utterances'][i]['performance_candidate']['recipe']=='heading' for i in (0,1,3,4))
    assert next(b for b in doc.blocks if b.source=='HIDDEN_TITLE').role=='hidden'


def test_epub_chapter_parts_require_a_matching_navigation_title_and_link():
    from audiobook.speech_compare import comparison_tokens,notation_observation

    title = '9. The Northern Wall (VI)'
    contents = ('<p>Contents</p>'
                f'<p><a href="north.xhtml#title">{title}</a></p>'
                '<p><a href="north.xhtml#title">9. The Eastern Wall (VI)</a></p>'
                f'<p>{title}</p>')
    body = f'<p id="title">{title}</p><p>The mist was low.</p><p>{title}</p>'
    nav = (f'<a href="contents.xhtml">Contents</a><a href="north.xhtml#title">{title}</a>')
    document = epub(book({'contents':contents,'north':body},['contents','north'],nav))
    old = plan(document,{'full_cast':True},rule_revision='faithful-344')
    revised = plan(document,{'full_cast':True})
    assert old['chapters']==revised['chapters']==['Contents',title]
    prior = {row['block']:row for row in old['decisions']}
    changes = [row for row in revised['decisions'] if row['spoken']!=prior[row['block']]['spoken']]
    assert len(changes)==2
    assert all(row['source']==title and row['spoken'].endswith(', part six') for row in changes)
    link,heading = changes
    hint, = link['source_chapter_part']
    assert hint['chapter_title_block']==heading['block']
    assert title[hint['source_start']:hint['source_end']]=='(VI)'
    assert len([row for row in revised['decisions'] if row['source']==title])==4
    expected = 'Number nine, The Northern Wall, part six'
    assert comparison_tokens(notation_observation(expected,'Number 9, The Northern Wall, Part VI.'))==comparison_tokens(expected)
    for other in ('Number 9, The Northern Wall, Part VII.','Number 9, The Northern Wall.'):
        assert comparison_tokens(notation_observation(expected,other))!=comparison_tokens(expected)
    later = 'The Northern Wall, part twenty one'
    assert comparison_tokens(notation_observation(later,'The Northern Wall, Part XXI.'))==comparison_tokens(later)


def test_epub_binds_styled_consecutive_counts_to_recovery_without_changing_the_first_reading():
    from audiobook.dialogue_identity import for_rules
    from audiobook.speech_text import counted_beat_variant

    fixture = ('<h1 id="title">The Crossing</h1>'
               '<p><span style="font-style: italic">9… 10…</span> Then they came.</p>'
               '<p>She counted <span style="font-style: italic">4... 3... 2...</span> before moving.</p>'
               '<p>They saw 9… 10… at the gate.</p>'
               '<p>There were <span style="font-style: italic">4… 7…</span> in the list.</p>'
               '<p>Keep <span style="font-style: italic">09… 10…</span> as printed.</p>'
               '<p>Use <code><span style="font-style: italic">3… 4…</span></code> literally.</p>'
               '<p>Mara said, “Go now.”</p>')
    source = epub(book({'chapter':fixture},['chapter'],'<a href="chapter.xhtml#title">The Crossing</a>'))
    earlier = plan(source,{'full_cast':True},rule_revision='faithful-371')
    revised = plan(source,{'full_cast':True},rule_revision='faithful-372')
    assert for_rules(earlier['rule_revision'])==for_rules(revised['rule_revision'])
    assert earlier['full_cast']['quotation_fragments']==revised['full_cast']['quotation_fragments']
    before = {row['source']:row for row in earlier['decisions']}
    after = {row['source']:row for row in revised['decisions']}
    assert before.keys()==after.keys()
    changed = {'9… 10… Then they came.':'Nine… ten… Then they came.',
               'She counted 4... 3... 2... before moving.':'She counted four... three... two... before moving.'}
    for printed,row in after.items():
        assert row['spoken']==before[printed]['spoken']
        if printed in changed:
            edit, = row['source_counted_beats']
            assert printed[edit['source_start']:edit['source_end']]==edit['source']
            assert 'source_counted_beats' not in before[printed]
            unit, = (unit for unit in revised['utterances'] if row['block'] in unit['sources'])
            span, = unit['counted_beat_spans']
            assert counted_beat_variant(unit,[span[:2]])==unit['text'].replace(printed,changed[printed])
        else:
            assert 'source_counted_beats' not in row
    assert set(changed)<=after.keys()
    assert speech(earlier)==speech(revised)


def test_epub_title_spelling_preserves_other_speech_disagreements():
    from dataclasses import asdict

    from audiobook.chapter_spelling import compound_observation,title_spellings
    from audiobook.speech_compare import comparison_tokens,notation_observation

    title = '9. Duskmantle Warden (VI)'
    contents = f'<h1>Contents</h1><p><a href="north.xhtml#title">{title}</a></p><h2>{title}</h2>'
    body = f'<h1 id="title">{title}</h1><p>The Duskmantle Warden waited near the Dusk Mantle Highlands.</p>'
    nav = f'<a href="contents.xhtml">Contents</a><a href="north.xhtml#title">{title}</a>'

    def fixture(extra=''):
        return epub(book({'contents':contents,'north':body+extra},['contents','north'],nav))

    document = fixture()
    spellings = title_spellings({'document':asdict(document)})
    competing = [title_spellings({'document':asdict(fixture(extra))})
                 for extra in ('<p>Dusk-Mantle Warden.</p>','<p>He saw the Dusk Mantle.</p>')]
    # Study includes the contents-page copy so both spelling sites are tested;
    # listen mode retains only the narrative chapter title.
    assert len([unit for unit in plan(document)['utterances']
                if 'Duskmantle Warden, part six' in unit['text']])==1
    for mode in ({'mode':'study'}, {'mode':'study','full_cast':True}):
        units = plan(document,mode)['utterances']
        titles = [unit for unit in units if unit['text'] in (
            'Duskmantle Warden, part six','Chapter nine. Duskmantle Warden, part six')]
        assert [unit['text'] for unit in titles]==[
            'Duskmantle Warden, part six','Chapter nine. Duskmantle Warden, part six']
        for unit in titles:
            number = 'Chapter 9. ' if unit['text'].startswith('Chapter ') else ''
            original = notation_observation(unit['text'],number+'Dusk Mantle Warden. Part 6.',
                                            protected_compounds=spellings[0][unit['sources'][0]][1])
            compared,proof = compound_observation(unit,original,spellings)
            assert comparison_tokens(compared)==comparison_tokens(unit['text'])
            assert proof['chapter_title_block']==titles[1]['sources'][0]
            assert proof['source_block']==unit['sources'][0]
            assert proof['printed']=='Duskmantle' and proof['observed']=='Dusk Mantle'
            assert proof['original_comparison_text']==original
            for spellings_with_alternate in competing:
                assert compound_observation(unit,original,spellings_with_alternate)==(original,None)
            for altered in ('Dusk Metal Warden. Part 6.', 'Dusk Mantle Warden.',
                            'Dusk Mantle Warden. Part 7.', 'Dusk Mantle Guard. Part 6.'):
                compared = notation_observation(unit['text'],number+altered)
                assert compound_observation(unit,compared,spellings)==(compared,None)
            if number:
                for cue in ('Chapter 10. ', ''):
                    wrong_number = notation_observation(unit['text'],cue+'Dusk Mantle Warden. Part 6.')
                    assert compound_observation(unit,wrong_number,spellings)==(wrong_number,None)
        unlinked = next(unit for unit in units if unit['sources'] not in [u['sources'] for u in titles]
                        and 'Duskmantle Warden (VI)' in unit['text'])
        line = unlinked['text'].replace('Duskmantle','Dusk Mantle')
        assert compound_observation(unlinked,line,spellings)==(line,None)


def test_joined_title_spelling_is_anchored_to_epub_title_with_following_prose():
    from dataclasses import asdict

    from audiobook.chapter_spelling import joined_title_observation,joined_title_spellings,title_spellings
    from audiobook.speech_compare import comparison_tokens

    title = '9. Dusk Mantle Warden (VI)'
    body = 'The Dusk Mantle Warden kept watch as the rain came in.'
    document = epub(book({'north':f'<h1 id="title">{title}</h1><p>{body}</p>'},
                         ['north'],f'<a href="north.xhtml#title">{title}</a>'))
    planned = plan(document,{'full_cast':True})
    job = {'document':asdict(document),'plan':planned}
    spellings = joined_title_spellings(job,title_spellings(job))
    heading = next(unit for unit in planned['utterances'] if unit['text'].startswith('Chapter nine.'))
    prose = next(unit for unit in planned['utterances'] if unit['text']==body)
    composite = {**heading,'text':heading['text']+' '+prose['text'],'sources':heading['sources']+prose['sources']}
    heard = 'Chapter 9. Duskmantle Warden. Part 6. '+body
    compared,proof = joined_title_observation(composite,heard,spellings)
    assert comparison_tokens(compared)==comparison_tokens(composite['text'])
    assert proof['source_block']==proof['chapter_title_block']==heading['sources'][0]
    assert proof['printed']=='Dusk Mantle' and proof['observed']=='Duskmantle'
    assert proof['original_comparison_text']==heard

    for wrong in (heard.replace('Chapter 9','Chapter 8'),heard.replace('Part 6','Part 5'),
                  heard.replace('rain','storm'),heard.replace('Duskmantle','Duskmetal'),
                  heard.replace('came in.','came in now.')):
        assert joined_title_observation(composite,wrong,spellings)==(wrong,None)
    joined_body = body.replace('Dusk Mantle','Duskmantle')
    assert joined_title_observation(prose,joined_body,spellings)==(joined_body,None)
    elsewhere = heard.replace('Duskmantle','Dusk Mantle').replace(body,joined_body)
    assert joined_title_observation(composite,elsewhere,spellings)==(elsewhere,None)


def test_joined_marked_name_requires_the_complete_owned_raw_source_phrase():
    from copy import deepcopy
    from dataclasses import asdict
    from audiobook.chapter_spelling import joined_marked_name_observation
    from audiobook.core import digest

    for phrase,heard in (('Bright Amber Thorn!','Bright Amberthorn!'),
                         ('Silver Copper Wing Talon!','Silver Copper Wingtalon!')):
        document = epub(book({'c':f'<p>She turned. <span style="font-style:italic">{phrase}</span> The gate opened.</p>'},['c']))
        block = next(b for b in asdict(document)['blocks'] if phrase in b['source'])
        start = block['source'].index(phrase)
        end = start+len(phrase)
        unit = {'text':phrase,'sources':[block['id']],
                'cast':{'kind':'dialogue','speaker':'character:actor',
                        'reading_parts':[{'block':block['id'],'start':start,'end':end}],
                        'evidence':[{'block':block['id'],'start':start,'end':end,
                                     'sha256':digest(phrase.encode())}]}}
        frozen = deepcopy(unit),deepcopy(block)
        compared,proof = joined_marked_name_observation(unit,heard,{block['id']:block})
        assert compared==phrase
        assert proof['original_comparison_text']==heard
        assert proof['marked_source_range']==[start,end]
        assert proof['marked_source_sha256']==digest(phrase.encode())
        assert proof['speaker']=='character:actor'
        assert 'chapter_title_block' not in proof
        assert (unit,block)==frozen
        contextual = {**deepcopy(unit),'sources':['context-only',block['id']]}
        assert joined_marked_name_observation(contextual,heard,{block['id']:block})[0]==phrase
        for changed in (heard+' No.',heard.replace('thorn','thorny').replace('talon','talons'),
                        'Bright Amber Throne!','Silver Copper Talon!'):
            assert joined_marked_name_observation(unit,changed,{block['id']:block})==(changed,None)
        for field,value in (('kind','narration'),('speaker','narrator'),('evidence',[]),
                            ('reading_parts',[])):
            invalid = deepcopy(unit)
            invalid['cast'][field] = value
            assert joined_marked_name_observation(invalid,heard,{block['id']:block})==(heard,None)
        for field,value in (('start',start+1),('end',end-1),('sha256','0'*64)):
            invalid = deepcopy(unit)
            invalid['cast']['evidence'][0][field] = value
            assert joined_marked_name_observation(invalid,heard,{block['id']:block})==(heard,None)
        invalid = deepcopy(block)
        invalid['locator']['inline_semantics'] = []
        assert joined_marked_name_observation(unit,heard,{block['id']:invalid})==(heard,None)
        invalid = deepcopy(unit)
        invalid['text'] = phrase+' Again!'
        assert joined_marked_name_observation(invalid,heard,{block['id']:block})==(heard,None)


def test_joined_marked_name_does_not_clear_article_phrases_or_unowned_emphasis():
    from audiobook.chapter_spelling import joined_marked_name_observation
    from audiobook.core import digest

    for phrase,heard in (('The Rapist!','Therapist!'),('Now Here!','Nowhere!'),
                         ('amber thorn!','Amberthorn!'),('Amber Thorn!','Amberthorn!')):
        block = {'id':'body','role':'body','source':phrase,
                 'locator':{'inline_semantics':[{'kind':'font_style','style':'italic',
                     'source_start':0,'source_end':len(phrase)}]}}
        part = {'block':'body','start':0,'end':len(phrase)}
        unit = {'text':phrase,'sources':['body'],'cast':{'kind':'dialogue','speaker':'character:actor',
                'reading_parts':[part],'evidence':[{**part,'sha256':digest(phrase.encode())}]}}
        assert joined_marked_name_observation(unit,heard,{'body':block})==(heard,None)


def test_chapter_attested_compound_in_body_needs_a_unique_printed_site():
    from dataclasses import asdict

    from audiobook.chapter_spelling import body_compound_observation,body_spellings,title_spellings
    from audiobook.speech_compare import comparison_tokens

    title = '9. Duskmantle and Rainforge'
    prose = ('<p>In the great Rainforge, the wall stood until dawn.</p>'
             '<p>They examined the Pseudo-Duskmantle by the gate.</p>'
             '<p>They examined the Duskmantle by the gate.</p>'
             '<p>She looked across the dusk mantle by the tower.</p>'
             '<p>The Pseudo-Duskmantle and the Pseudo-Duskmantle returned.</p>'
             '<p>She measured the Imaginaryshell with a yardstick.</p>'
             '<p>Rainforge groaned, and another Rainforge answered at dusk.</p>')
    nav = f'<a href="north.xhtml#title">{title}</a>'
    chapters = {'north':f'<h1 id="title">{title}</h1>{prose}'}
    document = epub(book(chapters,['north'],nav))
    job = {'document':asdict(document)}
    body = body_spellings(job,title_spellings(job))
    units = plan(document,{'full_cast':True})['utterances']

    for expected,heard,printed in (
        ('In the great Rainforge, the wall stood until dawn.',
         'In the great Rain Forge, the wall stood until dawn.', 'Rainforge'),
        ('They examined the Pseudo-Duskmantle by the gate.',
         'They examined the Pseudo Dusk Mantle by the gate.', 'Duskmantle'),
    ):
        unit = next(unit for unit in units if unit['text']==expected)
        compared,proof = body_compound_observation(unit,heard,body)
        assert comparison_tokens(compared)==comparison_tokens(expected)
        assert proof['printed']==printed and proof['chapter_title_blocks']
        source = next(block.source for block in document.blocks if block.id==proof['source_block'])
        start,end = proof['source_range']
        assert source[start:end]==printed
        for altered in (heard.replace('the gate','the hall').replace('dawn','noon'),
                        heard.replace('the gate','no gate').replace('until dawn','until noon')):
            assert body_compound_observation(unit,altered,body)==(altered,None)
        assert body_compound_observation({**unit,'sources':[]},heard,body)==(heard,None)

    for expected,heard in (
        ('They examined the Duskmantle by the gate.', 'They examined the Dusk Mantle by the gate.'),
        ('She measured the Imaginaryshell with a yardstick.', 'She measured the Imaginary Shell with a yardstick.'),
        ('The Pseudo-Duskmantle and the Pseudo-Duskmantle returned.',
         'The Pseudo-Dusk Mantle and the Pseudo-Dusk Mantle returned.'),
    ):
        unit = next(unit for unit in units if unit['text']==expected)
        assert body_compound_observation(unit,heard,body)==(heard,None)

    expected = 'Rainforge groaned, and another Rainforge answered at dusk.'
    divided = expected.replace('Rainforge','Rain Forge')
    unit = next(unit for unit in units if unit['text']==expected)
    compared,proof = body_compound_observation(unit,divided,body)
    assert compared==expected
    assert proof['original_comparison_text']==divided
    assert [row['printed'] for row in proof['sites']]==['Rainforge','Rainforge']
    source_ranges = [row['source_range'] for row in proof['sites']]
    assert source_ranges[0][1]<source_ranges[1][0]
    for changed in (divided.replace('at dusk','at noon'),divided.replace('another ','')):
        assert body_compound_observation(unit,changed,body)==(changed,None)

    alternate = '<p>They saw the pseudo dusk mantle again.</p>'
    other = epub(book({'north':chapters['north']+alternate},['north'],nav))
    other_job = {'document':asdict(other)}
    other_body = body_spellings(other_job,title_spellings(other_job))
    unit = next(unit for unit in plan(other,{'full_cast':True})['utterances']
                if unit['text']=='They examined the Pseudo-Duskmantle by the gate.')
    heard = 'They examined the pseudo dusk mantle by the gate.'
    assert body_compound_observation(unit,heard,other_body)==(heard,None)



def test_independent_reading_reconciles_only_a_contextually_distinct_chapter_word():
    from dataclasses import asdict

    from audiobook.chapter_spelling import body_compound_observation,body_spellings,corroborated_reading,title_spellings
    from audiobook.speech_compare import comparison_tokens

    title = '9. Duskmantle'
    printed = 'A ring of Duskmantle shimmered over the gate.'
    divided = printed.replace('Duskmantle','dusk mantle')
    nav = f'<a href="north.xhtml#title">{title}</a>'
    exact = {'text':printed, 'timing_valid':True, 'matches_reading':True,
             'has_timing':False, 'observer_sha256':'complete'}
    split = {'text':divided, 'timing_valid':True, 'matches_reading':False,
             'has_timing':True, 'observer_sha256':'separated'}

    for rival, clears in (
        ('She collected some dusk mantle during the spring.', True),
        ('She collected more of dusk mantle during the spring.', False),
        ('A dusting of ash and dusk mantle shimmered inside the room.', False),
        ('They saw the Dusk Mantle Highlands during the spring.', False),
    ):
        document = epub(book({'north':f'<h1 id="title">{title}</h1><p>{printed}</p><p>{rival}</p>'},['north'],nav))
        job = {'document':asdict(document)}
        spellings = body_spellings(job,title_spellings(job))
        unit = next(u for u in plan(document,{'full_cast':True})['utterances'] if u['text']==printed)
        assert body_compound_observation(unit,divided,spellings)==(divided,None)
        normalized,proof = corroborated_reading(unit,split,exact,spellings)
        if not clears:
            assert (normalized,proof)==(divided,None)
            continue
        assert comparison_tokens(normalized)==comparison_tokens(printed)
        assert proof['printed']=='Duskmantle'
        assert proof['source_neighbors']==['of','shimmered']
        assert proof['rival_neighbors']==[['some','during']]
        assert corroborated_reading(unit,{**split,'has_timing':False},exact,spellings)==(divided,None)
        for invalid in (
            {**exact,'text':divided},
            {**exact,'timing_valid':False},
            {**exact,'observer_sha256':split['observer_sha256']},
            {**exact,'text':printed.replace('the gate','a gate')},
        ):
            assert corroborated_reading(unit,split,invalid,spellings)==(divided,None)
        for altered in (divided.replace('dusk mantle','dusk mantles'),divided.replace('shimmered','shivered')):
            assert corroborated_reading(unit,{**split,'text':altered},exact,spellings)==(altered,None)


def test_epub_copyright_heading_keeps_its_audible_boundary_and_printed_owner():
    source = ('<p id="rights">Copyright</p><p>Copyright © 2024 LanternPress710</p>'
              '<p>Copyright</p><p>The plain title follows.</p>')
    nav = '<a href="c.xhtml#rights">Copyright</a>'
    doc = epub(book({'c':source},['c'],nav))
    for policy in ({},{'full_cast':True}):
        prior = plan(doc,policy,rule_revision='faithful-346')
        current = plan(doc,policy)
        title,notice,repeat,_ = current['decisions']
        assert title['source']==prior['decisions'][0]['spoken']=='Copyright'
        assert title['spoken']=='Copyright.'
        assert title['source_copyright_heading'][0]['source']=='Copyright'
        assert notice['spoken']==prior['decisions'][1]['spoken']=='Copyright 2024 LanternPress710'
        assert repeat['spoken']=='Copyright' and 'source_copyright_heading' not in repeat


def test_epub_navigation_target_ends_before_following_prose():
    title = '42. The Sable Door'
    prose = 'Clara waited by the door. “Keep watch,” she told Theo.'
    contents = f'<p>Contents</p><p><a href="section.xhtml#sable">{title}</a></p>'
    body = f'<p id="sable">{title}</p><p>{prose}</p><p>{title}</p><p>The words stayed in the ledger.</p>'
    nav = f'<a href="contents.xhtml">Contents</a><a href="section.xhtml#sable">{title}</a>'
    doc = epub(book({'contents':contents,'section':body},['contents','section'],nav))
    target = next(block.id for block in doc.blocks if block.locator.get('anchor')=='sable')
    for policy in ({},{'full_cast':True}):
        prior = plan(doc,policy,rule_revision='faithful-347')
        separated = plan(doc,policy,rule_revision='faithful-348')
        intact = plan(doc,policy,rule_revision='faithful-368')
        revised = plan(doc,policy)
        assert any(target in unit['sources'] and 'Clara waited' in unit['text']
                   for unit in prior['utterances'])
        printed = [row for row in revised['decisions'] if row['source']==title]
        assert [row['block'] for row in printed if 'source_chapter_heading' in row]==[target]
        assert [row['block'] for row in printed if 'source_chapter_number' in row]==[target]
        evidence, = next(row for row in printed if row['block']==target)['source_chapter_number']
        assert title[evidence['source_start']:evidence['source_end']]==evidence['source']=='42.'
        heading = [unit for unit in revised['utterances'] if target in unit['sources']]
        assert [unit['text'] for unit in separated['utterances'] if target in unit['sources']]==[
            '42.','The Sable Door']
        assert [unit['text'] for unit in intact['utterances'] if target in unit['sources']]==[title]
        assert len(heading)==1 and heading[0]['sources']==[target]
        assert heading[0]['text']=='Chapter forty two. The Sable Door'
        assert [unit['text'] for unit in revised['utterances'] if target not in unit['sources']]==[
            unit['text'] for unit in intact['utterances'] if target not in unit['sources']]
        assert heading[0]['pause_samples']==14400
        assert prior['chapters']==revised['chapters']
        if policy:
            assert prior['full_cast']['quotation_fragments']==revised['full_cast']['quotation_fragments']


def test_epub_marks_roman_ordinals_as_spoken_headings_and_keeps_printed_labels():
    body = ('<section id="one" epub:type="chapter"><hgroup>'
            '<h2 epub:type="z3998:ordinal z3998:roman">I</h2><p>Arrival</p></hgroup>'
            '<p>I see <span epub:type="z3998:roman ordinal">IV</span>.</p></section>'
            '<section id="two" epub:type="chapter">'
            '<h5><span epub:type="label">Stave</span> <span epub:type="ordinal z3998:roman">II</span></h5>'
            '<p>They waited.</p></section>'
            '<section id="three" epub:type="chapter">'
            '<h2 epub:type="ordinal z3998:roman">I<em hidden="hidden">V</em></h2><p>He stopped.</p></section>'
            '<section id="part" epub:type="part">'
            '<h2><span epub:type="label">Book</span> <span epub:type="ordinal z3998:roman">III</span></h2>'
            '<p>We heard a noise.</p></section>')
    nav = ('<a href="c.xhtml#one">I: Arrival</a><a href="c.xhtml#two">Stave II</a>'
           '<a href="c.xhtml#three">I</a><a href="c.xhtml#part">Book III</a>')
    document = epub(book({'c':body},['c'],nav))
    for policy in ({},{'full_cast':{}}):
        result = plan(document,policy)
        assert result['chapters']==['I: Arrival','Stave II','I','Book III']
        assert [row['text'] for row in result['utterances']]==[
            'Chapter one','Arrival','I see IV.','Stave two','They waited.','I','He stopped.',
            'Book three','We heard a noise.']
        assert [row['source'] for row in result['decisions'] if row['spoken'] in
                ('Chapter one','Stave two','Book three')]==['I','Stave II','Book III']
        assert [row['performance_candidate']['recipe'] for row in result['utterances']
                if row['text'] in ('Chapter one','Stave two','Book three')]==['heading']*3


def test_xhtml_export_keeps_the_authored_roman_chapter_reading(tmp_path):
    path = tmp_path/'chapter.xhtml'
    path.write_text('<html xmlns:epub="http://www.idpf.org/2007/ops"><body>'
                    '<section epub:type="chapter"><h2 epub:type="ordinal z3998:roman">IV</h2>'
                    '<p>I kept going.</p></section></body></html>')
    result = subprocess.run([sys.executable,'-m','audiobook','--home',str(tmp_path/'state'),
                             'plan',str(path),'--full-cast','--json'],check=True,capture_output=True,text=True)
    result = json.loads(result.stdout)
    assert result['chapters']==['IV']
    assert [row['text'] for row in result['utterances']]==['Chapter four','I kept going.']
    assert [row['source'] for row in result['decisions']]==['IV','I kept going.']


def test_nested_wrapper_text_and_lists_are_not_visited_twice():
    p=plan(epub(book({'c':'<div>BEFORE <p>MIDDLE.</p> AFTER.</div><ul><li>OUTER <ul><li>INNER.</li></ul> TAIL.</li></ul>'},['c'])))
    assert speech(p)=='BEFORE MIDDLE. AFTER. OUTER INNER. TAIL.'


def test_a_linear_nav_resource_retains_its_non_navigation_prose():
    p=plan(epub(book({'c':'<p>BODY_CANARY.</p>'},['nav','c'],'<a href="c.xhtml">Contents label</a>')))
    assert 'LINEAR_NAV_PREFIX' in speech(p) and 'BODY_CANARY.' in speech(p)
    assert 'Contents label' not in speech(p)


def test_split_nav_interval_retains_note_at_its_calling_occurrence():
    body='<p id="first">FIRST<a role="doc-noteref" href="#n">1</a>. <span id="next">SECOND.</span></p><aside epub:type="footnote" id="n">NOTE_CANARY.</aside>'
    source=book({'c':body},['c'],'<a href="c.xhtml#first">One</a><a href="c.xhtml#next">Two</a>')
    p=plan(epub(source));one=' '.join(u['text'] for u in p['utterances'] if u['chapter']=='One')
    two=' '.join(u['text'] for u in p['utterances'] if u['chapter']=='Two')
    assert 'FIRST' in one and 'NOTE_CANARY.' in one
    assert 'SECOND.' in two and 'NOTE_CANARY.' not in two


def test_print_page_marker_is_lookup_data_without_changing_neighboring_words():
    doc=epub(book({'c':'<p>pressure<span role="doc-pagebreak" aria-label="Page 50">50</span>rose.</p>'},['c']));p=plan(doc)
    assert speech(p)=='pressure rose.'
    assert any(s['kind']=='pagebreak' and s['label']=='Page 50' for s in doc.blocks[0].locator['inline_semantics'])
    assert 'pressure50rose.' in p['decisions'][0]['source']


def test_standalone_image_uses_its_authored_aria_description():
    p=plan(epub(book({'c':'<img aria-label="SOURCE_DESCRIPTION"/>'},['c'])))
    assert speech(p)=='SOURCE_DESCRIPTION' and not p['issues']


def test_explicit_empty_image_alt_preserves_text_and_missing_descriptions_are_reviewed():
    body = ('<img src="ornament.jpg" alt=""/>'
            '<p>A sentence <img src="separator.jpg" alt=""/> continues here.</p>'
            '<p><img src="chart.jpg" alt="" aria-label="The ratio increases."/></p>'
            '<img src="diagram.jpg"/>'
            '<p><a href="#destination"><img src="control.jpg" alt=""/></a></p>'
            '<p id="destination">The final words are present.</p>')
    doc = epub(book({'c':body},['c']))
    result = plan(doc)
    assert 'A sentence continues here.' in speech(result)
    assert 'The ratio increases.' in speech(result)
    assert 'The final words are present.' in speech(result)
    assert 'Decorative image' not in speech(result)
    ornament = next(b for b in doc.blocks if b.locator.get('image_resource')=='ornament.jpg')
    assert next(d for d in result['decisions'] if d['block']==ornament.id)['action']=='companion'
    assert sum('has no authored' in issue['reason'] for issue in result['issues'])==2


def test_written_cutoff_at_spine_boundary_stays_audible_before_a_damaged_item():
    body = {'a':'<p>She ran to the door. “Wait, I can expl—”</p>',
            'b':'<p>From: Sender&#xfffd;</p><p>The final message is intact.</p>'}
    doc = epub(book(body,['a','b']))
    result = plan(doc)
    assert '“Wait, I can expl—”' in speech(result)
    assert len(result['issues'])==1 and 'unmapped' in result['issues'][0]['reason']
    prior = plan(doc,rule_revision='faithful-32')
    assert not any('expl—' in u['text'] for u in prior['utterances'])
    assert plan(doc,prior['policy'],rule_revision='faithful-32')['plan_sha256']==prior['plan_sha256']
    body['a']='<p>She ran to the door. It led to a space without</p>'
    held=plan(epub(book(body,['a','b'])))
    assert 'space without' not in speech(held)
    assert any('unfinished source' in i['reason'] for i in held['issues'])
