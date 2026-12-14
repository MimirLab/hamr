from xml.sax.saxutils import escape
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen.canvas import Canvas

from audiobook.intake import inspect_source
from audiobook.planner import plan


LINES = ('"Wait for the lantern,', 'then count the bells,"', 'she whispered.')
PROSE = ' '.join(LINES)


def write_word(path, text):
    ns = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
    with ZipFile(path, 'w') as archive:
        archive.writestr('word/document.xml', f'<w:document xmlns:w="{ns}"><w:body><w:p>'
                         f'<w:r>{text}</w:r></w:p></w:body></w:document>')


def write_scan(path, lines):
    image = Image.new('RGB', (900,420), 'white')
    ImageDraw.Draw(image).multiline_text((80,60), '\n'.join(lines),
        font=ImageFont.load_default(size=54), fill='black', spacing=5)
    image.save(path)


def test_equivalent_prose_has_one_delivery_across_native_and_ocr_readers(tmp_path):
    text = tmp_path/'book.txt'
    markdown = tmp_path/'book.md'
    html = tmp_path/'book.html'
    docx = tmp_path/'book.docx'
    pdf = tmp_path/'book.pdf'
    scan = tmp_path/'book.png'
    text.write_text('\n'.join(LINES))
    markdown.write_text('\n'.join(LINES))
    html.write_text(f'<html><body><p>{escape(PROSE)}</p></body></html>')
    write_word(docx, f'<w:t>{escape(PROSE)}</w:t>')
    canvas = Canvas(str(pdf))
    canvas.setFont('Helvetica', 14)
    for index,line in enumerate(LINES):
        canvas.drawString(64, 720-index*16, line)
    canvas.save()
    write_scan(scan, LINES)
    requests = set()
    for path in (text,markdown,html,docx,pdf,scan):
        document = inspect_source(path,offline=True)
        result = plan(document)
        assert not result['issues'], path.suffix
        unit, = result['utterances']
        cue = unit['performance_candidate']
        assert cue['recipe'] == 'whisper' and cue['speech'] == PROSE, path.suffix
        block = next(block for block in document.blocks if block.id==cue['source']['block'])
        assert block.source[slice(*cue['source']['span'])] == 'whispered', path.suffix
        requests.add((cue['speech'],cue['synthesis'],cue['instruction'],cue['cfg_scale']))
    assert len(requests)==1
    assert '\n' in inspect_source(text).blocks[0].source
    assert '\n' in inspect_source(scan).blocks[0].source


def test_word_authored_line_break_remains_a_boundary(tmp_path):
    docx = tmp_path/'verse.docx'
    write_word(docx, f'<w:t>{escape(LINES[0])}</w:t><w:br/>'
                     f'<w:t>{escape(" ".join(LINES[1:]))}</w:t>')
    document = inspect_source(docx)
    assert document.blocks[0].locator['authored_line_breaks']
    unit, = plan(document)['utterances']
    assert unit['delivery_boundary']=='authored_lines'
    assert 'performance_candidate' not in unit


def test_pinned_plan_keeps_the_previous_text_layout_and_context_reader(tmp_path):
    text = tmp_path/'book.txt'
    text.write_text('\n'.join(LINES))
    pinned = '163ddcdc598df9b419aba3de219f26bd20bd5912c331e729ed921fd98c579287'
    result = plan(inspect_source(text), {'context_implementation':pinned}, rule_revision='faithful-17')
    assert result['policy']['context_implementation']==pinned
    assert result['performance']['context_version']==34
    assert not any('performance_candidate' in unit for unit in result['utterances'])


def test_scan_context_uses_the_same_time_evidence_as_text(tmp_path):
    lines = ('We board the train at about', '05:15 in the morning.')
    text = tmp_path/'train.txt'
    scan = tmp_path/'train.png'
    text.write_text('\n'.join(lines))
    write_scan(scan,lines)
    outputs = []
    for path in (text,scan):
        result = plan(inspect_source(path,offline=True))
        unit, = result['utterances']
        assert 'at about five fifteen in the morning' in unit['text']
        outputs.append(unit['text'])
    assert outputs[0]==outputs[1]


def test_scan_holds_a_word_split_across_two_pages(tmp_path):
    scans = tmp_path/'book'
    scans.mkdir()
    write_scan(scans/'page1.png', ['We met at the inter-'])
    write_scan(scans/'page2.png', ['national gathering.'])
    source = inspect_source(scans,offline=True)
    assert [block.source for block in source.blocks]==['We met at the inter-','national gathering.']
    result = plan(source)
    assert not result['utterances']
    assert all('split across source pages' in issue['reason'] for issue in result['issues'])
    assert [issue['location']['page'] for issue in result['issues']]==[1,2]


def test_visible_conversation_through_six_importers(tmp_path):
    """A report can cross a print line without changing reader or model slots."""
    from audiobook import cast_analysis, dialogue_identity, full_cast, planner
    from test_epub_reference_sections import package

    paragraphs = ('"Wait," Mara said.', '"Go," Eliot replied.', '"Up?" Jen asked.',
                  '"No," Diego said.', '"Why?"', '"Try it."',
                  '''"Go."' "Where?" Eva asked.''', '"Home," Kit replied.', "The sailors' bags were ready.")
    plain = '\n\n'.join(paragraphs)
    (tmp_path/'book.txt').write_text(plain.replace(' Mara','\nMara'))
    (tmp_path/'book.md').write_text(plain)
    body = ''.join('<p>'+escape(p)+'</p>' for p in paragraphs)
    (tmp_path/'book.html').write_text('<html><body>'+body+'</body></html>')
    (tmp_path/'book.epub').write_bytes(package({'body':body}))
    word = '</w:t></w:r></w:p><w:p><w:r><w:t>'.join(map(escape,paragraphs))
    write_word(tmp_path/'book.docx',f'<w:t>{word}</w:t>')
    pdf = Canvas(str(tmp_path/'book.pdf'),invariant=1)
    pdf.setFont('Helvetica',14)
    y = 720
    for paragraph in paragraphs:
        for line in paragraph.replace(' Mara','\nMara').splitlines():
            pdf.drawString(64,y,line)
            y -= 16
        y -= 12
    pdf.save()

    prompt = None
    for path in sorted(tmp_path.glob('book.*')):
        doc = inspect_source(path,offline=True)
        result = plan(doc,{'full_cast':True})
        readers = [u['cast']['label'] for u in result['utterances'] if u['cast']['speaker']!='narrator']
        assert readers==['Mara','Eliot','Jen','Diego','Eva','Kit'],path
        graph = full_cast.Analysis(doc,{},identity_revision=dialogue_identity.for_rules(planner.RULES),
                                   shared_speech=True)
        source = cast_analysis.Passages(graph)
        assert source.text==plain
        for block in doc.blocks:
            offset = source.starts[block.id]
            assert source.text[offset:offset+len(block.source)]==block.source.replace('\n',' ')
        request = source.request(list(cast_analysis.targets(graph)),500,16384)
        if prompt is None:
            prompt = request[:2]
        assert request[:2]==prompt,path


def test_speaker_view_keeps_breaks_and_masks_hidden_characters():
    from audiobook.core import Block
    from audiobook.source_passages import visible_source

    raw = '“Come,”\nMara said.\n\nWait.'
    soft = Block('one',raw,{'inline_semantics':[dict(kind='hidden',source_start=8,source_end=12)]})
    authored = Block('two',raw,{'authored_line_breaks':[7]})
    assert visible_source(soft,unified=True)=='“Come,”      said.\n\nWait.'
    assert visible_source(authored,unified=True)==raw
    assert visible_source(soft)=='“Come,”\n     said.\n\nWait.'


def test_saved_readers_keep_the_previously_shipped_context_identity(tmp_path):
    path = tmp_path/'dialogue.txt'
    path.write_text('"Wait," Mara said.')
    doc = inspect_source(path,offline=True)
    pinned = '0375c1e5b75eeadd14e68d1eca5115ebd141e116ae12d469e98a560ecc2398f5'
    for n in range(587,591):
        saved = plan(doc,{'context_implementation':pinned,'full_cast':True},rule_revision=f'faithful-{n}')
        assert saved['policy']['context_implementation']==pinned
        assert saved['utterances'][0]['cast']['label']=='Mara'
