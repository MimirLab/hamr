from dataclasses import replace

from audiobook.core import Block, Document
from audiobook.planner import plan
from audiobook.source_passages import SourceReadings


def raised_script():
    source = 'We saw a dis-\ncretionary rise of x2.'
    split = 'dis-\ncretionary'
    wrap_start = source.index(split)
    formula_start = source.index('x2')
    location = {
        'page':1,
        'line_wrap_joins':[{'original':split,'spoken':'discretionary','kind':'discretionary',
                            'source_span':[wrap_start,wrap_start+len(split)],
                            'native_region_span':[wrap_start,wrap_start+len(split)],
                            'evidence':'Verified native line wrap.'}],
        'pdf_inline_formula':{
            'source':source,
            'reading':source.replace('x2','x to the power of 2'),
            'formulas':[{'span':[formula_start,formula_start+2],'script':[formula_start+1,formula_start+2],
                         'source':'x2','reading':'x to the power of 2'}],
        },
    }
    return Block('body',source,location)


def test_printed_wrap_and_script_use_the_same_exact_projection():
    block = raised_script()
    text,protected = SourceReadings(block).paragraph('after_paragraph',modern=True,contextual=True,
                                                     unified=True,projected=True)
    assert text=='We saw a discretionary rise of x to the power of 2.'
    assert [text[a:b] for a,b in protected]==['x to the power of 2']
    default = plan(Document('Geometric script','pdf','source-digest',[block]),{'mode':'study'})
    utterance, = default['utterances']
    assert utterance['text']==text
    assert utterance['performance_candidate']['recipe']=='technical'
    observation = next(e for e in default['decisions'][0]['context_structure'] if e['kind']=='superscript')
    start,end = observation['source_span']
    assert block.source[start:end]=='x2'
    assert block.source[slice(*observation['fields']['script'])]=='2'
    assert 'dis-\ncretionary' in block.source


def test_printed_script_with_stale_coordinates_does_not_fall_back_to_raw_digits():
    block = raised_script()
    stale = replace(block,source='First. '+block.source)
    result = plan(Document('Shifted source','pdf','source-digest',[stale]))
    assert not result['utterances']
    assert result['issues'][0]['block']==stale.id
    assert 'no longer matches its source span' in result['issues'][0]['reason']


def test_typed_table_cell_must_own_its_original_row_and_column():
    rows = [['Quantity','Value'],['Example','2026-11-23']]
    location = {
        'page':1,'rows':rows,'panel_row':1,
        'pdf_table_cells':[{'native_ranges':[[4,11]]},{'native_ranges':[[12,22]]}],
        'pdf_cell_readings':[{'row':1,'column':1,'source':'2026-11-23','reading':'the serial number',
                              'event_id':'CR-N035','kind':'formula_notation','fields':{}}],
    }
    block = Block('table','Example | 2026-11-23',location,'table')
    good = plan(Document('Serial number','pdf','source-digest',[block]))
    assert good['utterances'][0]['text']=='Table. Quantity: Example; Value: the serial number.'
    evidence = next(e for e in good['decisions'][0]['context_structure'] if e['kind']=='typed_cell')
    assert evidence['source']=='2026-11-23' and evidence['fields']['native_ranges']==[[12,22]]
    location['pdf_cell_readings'][0]['column'] = 0
    moved = plan(Document('Shifted source','pdf','source-digest',[block]))
    assert not moved['utterances']
    assert 'no longer matches its source span or table cell' in moved['issues'][0]['reason']


def test_scan_wrap_needs_original_line_geometry_and_exclusive_spelling():
    from audiobook.text_source import project_apparatus
    text = 'We crossed the foot-\nbridge again.'
    block = Block('walk',text,{'page':1,'format':'pdf','paragraph':1,'ocr_confidence':93,
                               'rect':[20,300,270,360]})
    support = Block('proof','A footbridge stood here.',{'page':2,'format':'pdf'})
    words = [{'text':word,'group':[1,1,1,i],'confidence':91,'rect_pixels':[40+65*j,30*i,50,20]}
             for i,line in enumerate(text.splitlines(),1) for j,word in enumerate(line.split())]
    page = {'page':1,'route':'visual_ocr','rotation':0,'size':[360,440],'scale':2,'ocr_words':words}
    doc = Document('Walk','pdf','digest',[block,support],inventory=[page])
    saved = doc.json()
    current = plan(doc)
    assert 'the footbridge again.' in current['utterances'][0]['text']
    assert 'footbridge' not in plan(doc,rule_revision='faithful-597')['utterances'][0]['text']
    event = next(e for e in current['decisions'][0]['context_structure'] if e['kind']=='hyphen_wrap')
    assert event['source_span']==[text.index('foot-'),text.index(' again')]
    assert doc.json()==saved
    for competing in ('Another crossing.', 'A footbridge, a foot-bridge.', 'A footbridge or foot bridge.'):
        other = replace(doc,blocks=[block,replace(support,source=competing)])
        assert 'line_wrap_joins' not in project_apparatus(other,layout=True).blocks[0].locator
    words[4]['group']=[1,2,1,1]
    assert 'line_wrap_joins' not in project_apparatus(doc,layout=True).blocks[0].locator
