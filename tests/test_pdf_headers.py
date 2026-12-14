from audiobook.core import Block,Document
from audiobook.pdf_headers import mark_headers
from audiobook.planner import plan


def test_repeated_folio_header_keeps_uncertainty_in_companion_but_not_spoken_body():
    inventory=[{'page':n,'size':[600,800]} for n in range(1,7)]
    blocks=[Block(str(n),f'{n} NATURAL HISTORY',{'page':n,'rect':[30,760,300,773]},issue='OCR folio disagreement.') for n in range(1,7)]
    legitimate=Block('body','42 NATURAL HISTORY',{'page':2,'rect':[30,400,300,413]});blocks.append(legitimate)
    mark_headers(blocks,inventory);p=plan(Document('Book','pdf','source',blocks,inventory=inventory))
    assert all(b.role=='furniture' and b.issue for b in blocks[:-1]) and legitimate.role=='body'
    assert not p['issues'] and len(p['utterances'])==1 and '42' in p['utterances'][0]['text']
    assert all(d['source'] for d in p['decisions'])


def test_recurring_uppercase_body_without_folio_or_short_occurrence_does_not_disappear():
    blocks=[Block(str(n),'NATURAL HISTORY',{'page':n,'rect':[30,760,300,773]}) for n in range(1,7)]
    blocks+=[Block('rare'+str(n),f'{n} SHORT SECTION',{'page':n,'rect':[30,760,300,773]}) for n in range(1,4)]
    mark_headers(blocks,[{'page':n,'size':[600,800]} for n in range(1,7)])
    assert all(b.role=='body' for b in blocks)


def corroborated_header(text='NATURAL HISTORY n',native='NATURAL HISTORY 12'):
    blocks=[Block(str(n),f'{n} NATURAL HISTORY',{'page':n,'rect':[30,760,300,773]}) for n in range(1,6)]
    b=Block('corrupt',text,{'page':6,'rect':[30,760,300,773],'paragraph':0},issue='Disputed printed folio.')
    blocks.append(b)
    inventory=[{'page':n,'size':[600,800]} for n in range(1,6)]+[{'page':6,'size':[600,800],'rotation':0,'route':'visual_ocr','critical_localization':{'scope':'paragraph','qualified_geometry':True,'native_critical_coverage':True,'visual_critical_coverage':True,'regions':[{'paragraph':0,'rect':[30,760,300,773],'native_observation':native}]}}]
    return blocks,inventory,b


def test_corrupt_folio_header_needs_same_localized_native_label_and_five_distinct_support_pages():
    for text in ('NATURAL HISTORY n','3n NATURAL HISTORY'):
        blocks,inventory,b=corroborated_header(text);source=b.source;identity=b.id
        mark_headers(blocks,inventory)
        assert b.role=='furniture' and b.issue and b.source==source and b.id==identity
        assert b.locator['running_header']['native_folio_corroborated'] is True
        assert b.locator['running_header']['occurrences']==5
        p=plan(Document('Book','pdf','source',blocks,inventory=inventory))
        assert not p['issues'] and next(d for d in p['decisions'] if d['block']==identity)['source_warning']==b.issue


def test_corrupt_header_abstains_on_missing_or_conflicting_affiliation_evidence():
    for fault in ('native_label','native_folio','coverage','geometry','rect','rotation','body_position','duplicate_support_page','unknown_visual_suffix'):
        blocks,inventory,b=corroborated_header();local=inventory[-1]['critical_localization']
        if fault=='native_label':local['regions'][0]['native_observation']='OTHER CHAPTER 12'
        if fault=='native_folio':local['regions'][0]['native_observation']='NATURAL HISTORY'
        if fault=='coverage':local['native_critical_coverage']=False
        if fault=='geometry':local['qualified_geometry']=False
        if fault=='rect':local['regions'][0]['rect']=[30,750,300,773]
        if fault=='rotation':inventory[-1]['rotation']=90
        if fault=='body_position':b.locator['rect']=[30,400,300,413]
        if fault=='duplicate_support_page':blocks[0].locator['page']=2
        if fault=='unknown_visual_suffix':b.source='NATURAL HISTORY Methods'
        mark_headers(blocks,inventory)
        assert b.role=='body' and b.issue,fault


def test_split_folio_and_short_running_label_follow_a_document_sequence():
    inventory = [{'page': page, 'size': [600, 800]} for page in range(40, 49)]
    blocks = []
    for page in range(40, 45):
        blocks.append(Block(f'anchor-{page}', f'THE LONG TITLE {page - 30}',
                            {'page': page, 'rect': [90, 755, 450, 765]}))
    for page in (45, 47):
        blocks.extend([Block(f'number-{page}', str(page - 30), {'page': page, 'rect': [50, 756, 70, 764]}),
                       Block(f'label-{page}', 'NATURAL HISTORY', {'page': page, 'rect': [160, 755, 361, 765]})])
    blocks.extend([Block('isolated', '18', {'page': 48, 'rect': [50, 765, 70, 775]}),
                   Block('chapter', 'NATURAL HISTORY', {'page': 48, 'rect': [160, 741, 361, 751]}),
                   Block('body', 'A separate region carries prose.', {'page': 48, 'rect': [50, 685, 450, 715]})])

    mark_headers(blocks, inventory)

    assert all(b.role == 'furniture' and b.locator['running_header']['sequence_folio'] for b in blocks[5:9])
    assert all(b.role == 'body' for b in blocks[9:])


def test_two_split_labels_without_a_document_folio_sequence_stay_in_the_body():
    inventory = [{'page': n, 'size': [600, 800]} for n in (12, 13)]
    blocks = []
    for n in (12, 13):
        blocks.extend([Block(f'n{n}', '25', {'page': n, 'rect': [50, 755, 75, 765]}),
                       Block(f'h{n}', 'NATURAL HISTORY', {'page': n, 'rect': [160, 755, 350, 765]})])
    mark_headers(blocks, inventory)
    assert all(b.role == 'body' for b in blocks)


def native_book():
    lines = ["Project Gutenberg's The Blue", 'Harbor, by Jane Doe',
             'This eBook is for the use of anyone anywhere.', 'Title: The Blue Harbor',
             '*** START OF THIS PROJECT GUTENBERG EBOOK THE BLUE','HARBOR ***',
             'Produced by Lily.','“Project Gutenberg printed it,” said Iris.', 'THE END',
             "End of Project Gutenberg's The Blue Harbor, by Jane", 'Doe',
             '*** END OF THIS PROJECT GUTENBERG EBOOK THE BLUE', 'HARBOR ***',
             '*** START: FULL LICENSE ***', 'License text.']
    blocks = [Block(str(i),s,{'format':'pdf','page':1,'line':i,'rect':[50,720-i*16,390,730-i*16]})
              for i,s in enumerate(lines)]
    return Document('Sample','pdf','source',blocks,inventory=[{'page':1,'size':[600,800],'route':'native'}])


def test_wrapped_native_publisher_markers_preserve_every_body_line_and_original_offsets():
    from audiobook.full_cast import Analysis

    doc = native_book()
    original = doc.json()
    old = plan(doc,rule_revision='faithful-594')
    assert 'License text.' in ' '.join(u['text'] for u in old['utterances'])
    for policy in ({},{'full_cast':{}}):
        result = plan(doc,policy)
        spoken = ' '.join(u['text'] for u in result['utterances'])
        assert spoken=='Produced by Lily. “Project Gutenberg printed it,” said Iris. THE END'
        assert [row['source'] for row in result['decisions']]==[b.source for b in doc.blocks]
        assert [row['action'] for row in result['decisions']]==['companion']*6+['speak']*3+['companion']*6
    assert [b.id for b in Analysis(doc,{},identity_revision=463).document.blocks if b.role=='body']==['6','7','8']
    assert doc.json()==original


def test_uncertain_pdf_boundaries_do_not_hide_blocks():
    from audiobook.text_source import project_apparatus

    for index,text in [(0,'An example of a Gutenberg marker'),(4,'*** END OF A DIFFERENT BOOK ***'),
                       (2,'A preface.'),(3,'Title: Different'),(5,'WATER ***'),(7,'*** START OF THE PROJECT GUTENBERG EBOOK THE BLUE HARBOR ***'),
                       (10,'Jones'),(11,'This is the last page.'),(13,'LICENSE')]:
        doc = native_book()
        doc.blocks[index].source = text
        assert project_apparatus(doc) is doc
    doc = native_book()
    doc.blocks[5].locator['rect'][0] += 200
    assert project_apparatus(doc) is doc
    doc = native_book()
    doc.blocks[-1].issue = 'Text could not be read.'
    assert project_apparatus(doc) is doc
    doc = native_book()
    doc.inventory[0]['route'] = 'visual_ocr'
    assert project_apparatus(doc) is doc


def alternating_scan():
    inventory = [{'page':n,'size':[600,800],'route':'visual_ocr'} for n in range(1,15)]
    blocks = [Block('margin','CHAPTER I u',{'page':1,'rect':[260,760,515,776]}),
              Block('heading','CHAPTER I.',{'page':1,'rect':[240,650,360,675]})]
    for n in range(2,15):
        text = f'CHAPTER I {n+10}' if n%2 else f'{n+10} THE OPEN ROAD'
        blocks.append(Block(str(n),text,{'page':n,'rect':[260,760,515,776] if n%2 else [50,760,355,776]}))
    mark_headers(blocks,inventory)
    return Document('Scan','pdf','source',blocks,inventory=inventory)


def test_damaged_scan_folio_needs_alternating_sequence_and_independent_heading():
    from audiobook.pdf_headers import project_scan_headers

    doc = alternating_scan()
    margin,heading = project_scan_headers(doc).blocks[:2]
    assert margin.role=='furniture' and margin.locator['running_header']['projected_folio']==11
    assert margin.source=='CHAPTER I u' and heading.role=='body'
    assert doc.blocks[0].role=='body'
    assert [d['action'] for d in plan(doc)['decisions'][:2]]==['companion','speak']
    assert plan(doc,rule_revision='faithful-594')['decisions'][0]['action']=='speak'
    for token in ('i','v','u and me','XII'):
        doc = alternating_scan()
        doc.blocks[0].source = 'CHAPTER I '+token
        assert project_scan_headers(doc) is doc
    doc = alternating_scan()
    doc.blocks[1].source = 'CHAPTER II.'
    assert project_scan_headers(doc) is doc
    doc = alternating_scan()
    doc.blocks[0].locator['rect'] = [20,760,290,776]
    assert project_scan_headers(doc) is doc
    doc = alternating_scan()
    doc.blocks[2].source = '23 THE OPEN ROAD'
    assert project_scan_headers(doc) is doc
    doc = alternating_scan()
    doc.inventory = doc.inventory[:10]
    assert project_scan_headers(doc) is doc
