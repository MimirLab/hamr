import io
import pytest
from PIL import Image,ImageDraw,ImageFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import ImageReader
from audiobook.importers import pdf
from audiobook.planner import plan


def mixed_pdf():
    # Independently authored visible and deceptive hidden observations.
    im=Image.new('RGB',(1200,400),'white'); draw=ImageDraw.Draw(im); font=ImageFont.load_default(size=34)
    draw.text((30,40),'Stop at 0.08 mg. Do not restart.',font=font,fill='black')
    draw.text((30,110),'Only continue after cooling below 8 C.',font=font,fill='black')
    b=io.BytesIO(); c=Canvas(b,pagesize=(600,800)); c.drawString(30,750,'Digital text beside a scanned region.')
    c.drawImage(ImageReader(im),20,420,width=560,height=187)
    t=c.beginText(30,550); t.setTextRenderMode(3); t.textLine('Stop at 0.80 mg.'); c.drawText(t); c.showPage()
    c.drawString(30,700,'A separate clear page can continue.'); c.showPage(); c.save(); return b.getvalue()


def test_hidden_numeric_text_challenged():
    data=mixed_pdf(); d=pdf(data); p=plan(d)
    assert d.inventory[0]['route']=='visual_ocr'
    assert '0.08' in d.inventory[0]['ocr_observation'] and '0.80' in d.inventory[0]['native_observation']
    assert any('Only continue after cooling below 8 C.' in b.source for b in d.blocks if b.locator['page']==1)
    assert p['issues'] and p['issues'][0]['location']['page']==1
    assert any('separate clear page' in u['text'] for u in p['utterances'])


def test_mixed_crop_preserves_native_text_and_binds_authored_caption(monkeypatch):
    from PIL import ImageChops
    from audiobook.pdf_ocr import observe

    image=Image.new('RGB',(900,300),'white')
    ImageDraw.Draw(image).multiline_text((30,25), 'The scanned region contains these words.\nThis line belongs to the same inset.',
                                         font=ImageFont.load_default(size=37),fill='black',spacing=16)
    output=io.BytesIO()
    canvas=Canvas(output,pagesize=(600,800))
    canvas.drawString(20,750,'Native prose remains in the book.')
    canvas.drawImage(ImageReader(image),20,410,width=450,height=150)
    canvas.drawString(25,395,'Figure 1. The original caption.')
    canvas.save()
    sizes=[]

    def record(png,*args):
        with Image.open(io.BytesIO(png)) as crop:
            sizes.append(crop.size)
            assert ImageChops.invert(crop.convert('RGB')).getbbox()
        return observe(png,*args)

    monkeypatch.setattr('audiobook.pdf_ocr.observe',record)
    doc=pdf(output.getvalue())
    assert sizes == [(900,300)]
    assert [b.source for b in doc.blocks].count('Native prose remains in the book.') == 1
    assert any('The scanned region contains these words.' in b.source for b in doc.blocks)
    assert doc.inventory[0]['route']=='regional_visual_ocr'
    observation,=doc.inventory[0]['visual_observations']
    caption=next(b for b in doc.blocks if b.role=='caption')
    assert observation['caption_block']==caption.id
    assert observation['rect']==[20,410,470,560]


def test_real_scanned_columns_preserve_column_major_order():
    im=Image.new('RGB',(1600,2100),'white')
    drawing=ImageDraw.Draw(im)
    font=ImageFont.load_default(size=32)
    left=['LEFT alpha.','LEFT beta.','LEFT gamma.','LEFT delta.']
    right=['RIGHT one.','RIGHT two.','RIGHT three.','RIGHT four.']
    for i,(first,last) in enumerate(zip(left,right)):
        drawing.text((82,118+75*i),first,font=font,fill='black')
        drawing.text((855,118+75*i),last,font=font,fill='black')
    output=io.BytesIO()
    canvas=Canvas(output,pagesize=(800,1050))
    canvas.drawImage(ImageReader(im),0,0,width=800,height=1050)
    canvas.save()
    doc=pdf(output.getvalue())
    assert ' '.join(' '.join(block.source.split()) for block in doc.blocks) == ' '.join(left+right)


@pytest.mark.parametrize(('line_reads','expected_initial'), [
    ((('"I','opened'),('"I','opened')), '"I'),
    ((('"I','opened'),('"T','opened')), '"T'),
    ((('"I','closed'),), '"T'),
    ((('"T','opened'),), '"T'),
])
def test_quoted_initial_rechecked_before_planning(monkeypatch, line_reads, expected_initial):
    image = Image.new('RGB',(440,240),'white')
    ImageDraw.Draw(image).text((40,35),'"I opened the door."',fill='black')
    output = io.BytesIO()
    canvas = Canvas(output,pagesize=(220,120))
    canvas.drawImage(ImageReader(image),0,0,width=220,height=120)
    canvas.save()
    remaining = iter(line_reads)
    observed = []
    recipe = {'page_segmentation':'default'}

    def observe(png, config, cache, scope):
        segmentation = config[2]['page_segmentation']
        observed.append(segmentation)
        initial, verb = next(remaining) if segmentation==7 else ('"T','opened')
        rows = ['level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext']
        for index, word in enumerate((initial,verb,'the','door."')):
            rows.append(f'5\t1\t1\t1\t1\t{index+1}\t{40+40*index}\t35\t30\t20\t82\t{word}')
        return '\n'.join(rows)+'\n',False

    monkeypatch.setattr('audiobook.pdf_ocr.observe',observe)
    doc = pdf(output.getvalue(),ocr_config=(None,None,recipe,False))
    unit, = plan(doc)['utterances']
    assert unit['text'] == f'{expected_initial} opened the door."'
    assert observed == ['default', *([7]*len(line_reads))]
    if expected_initial == '"I':
        correction, = doc.inventory[0]['ocr_rechecks']
        assert (correction['original'],correction['text']) == ('"T','"I')
        assert correction['rect_pixels'] == [40,35,30,20]
    else:
        assert 'ocr_rechecks' not in doc.inventory[0]


@pytest.mark.parametrize(('connector','stem','bar_bottom','expected'),[
    ('until','come',43,'I'),
    ('until','come',49,'|'),
    ('until','sum',43,'|'),
    ('or','come',43,'|'),
])
def test_ocr_pipe_needs_prose_and_a_matching_glyph(connector,stem,bar_bottom,expected):
    from audiobook.pdf_visual import recheck_pipe_pronouns

    page = Image.new('L',(230,80),255)
    draw = ImageDraw.Draw(page)
    draw.rectangle((40,20,42,bar_bottom),fill=0)
    draw.rectangle((154,20,157,43),fill=0)
    words = [
        ['5','1','1','1','1',str(position),str(x),'20',str(width),str(height),'94',token]
        for position,(token,x,width,height) in enumerate((
            (connector,8,18,24),('|',40,1,bar_bottom-19),(stem,65,39,24),
            ('“I',140,18,24),('can',180,30,24)
        ),1)
    ]
    correction = recheck_pipe_pronouns(page,words)
    assert words[1][11]==expected
    assert bool(correction)==(expected=='I')
    if correction:
        assert correction[0]['original']=='|' and correction[0]['reason']=='matching_pronoun_on_line'


@pytest.mark.parametrize(('quoted','height','next_word','expected'),[
    (True,24,'can','I'),(True,30,'can','|'),
    (False,24,'can','|'),(True,24,'sum','|'),
])
def test_ocr_recovers_a_pronoun_after_a_sentence_inside_quoted_prose(quoted,height,next_word,expected):
    from audiobook.pdf_visual import recheck_pipe_pronouns

    page = Image.new('L',(420,80),255)
    ImageDraw.Draw(page).rectangle((130,20,132,20+height-1),fill=0)
    tokens = ['"Keep' if quoted else 'Keep','steady.','|',next_word,'see','the',
              'shore,"' if quoted else 'shore,','Mira','said.']
    words = [
        ['5','1','1','1','1',str(i),str(x),'20',str(3 if token=='|' else width),
         str(height if token=='|' else 24),'94',token]
        for i,(token,x,width) in enumerate(zip(tokens,(8,68,130,145,183,214,245,310,365),
                                               (50,52,3,30,24,25,55,45,39)),1)
    ]
    correction = recheck_pipe_pronouns(page,words)
    assert words[2][11]==expected
    assert bool(correction)==(expected=='I')


@pytest.mark.parametrize('same_paragraph,height,expected', [
    (True,21,'I'), (False,21,'|'), (True,27,'|'),
])
def test_ocr_uses_wrapped_quote_context_and_glyph_geometry(same_paragraph,height,expected):
    from audiobook.pdf_visual import recheck_pipe_pronouns

    image = Image.new('L',(380,130),255)
    ImageDraw.Draw(image).rectangle((144,65,146,64+height),fill=0)
    rows = []
    for line,tokens in enumerate((('"I','can','wait'),('until','then.','|','must','leave."')),1):
        paragraph = 1 if same_paragraph else line
        top = 20 if line==1 else 65
        for position,token in enumerate(tokens,1):
            rows.append(['5','1','1',str(paragraph),str(line),str(position),str(64+40*(position-1)),
                         str(top),str(3 if token=='|' else 35),str(height if token=='|' else 21),
                         '94',token])
    corrections = recheck_pipe_pronouns(image,rows)
    assert rows[5][11]==expected
    assert bool(corrections)==(expected=='I')


def test_ocr_checks_a_quote_opening_inside_a_line_and_uses_the_verified_pronoun():
    from audiobook.pdf_visual import recheck_pipe_pronouns

    image = Image.new('L',(520,80),255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((181,20,185,26),fill=0)
    draw.rectangle((192,20,194,40),fill=0)
    draw.rectangle((330,20,332,40),fill=0)
    text = [('Mira',8,45),('said,',66,50),('"|',180,15),('have',205,45),
            ('found',253,27),('that',284,35),('|',330,3),('received',350,80),('it."',440,21)]
    rows = [['5','1','1','1','1',str(i),str(x),'20',str(width),'21','94',token]
            for i,(token,x,width) in enumerate(text,1)]
    corrections = recheck_pipe_pronouns(image,rows)
    assert [row[11] for row in rows] == [
        'Mira','said,','"I','have','found','that','I','received','it."']
    assert [row['reason'] for row in corrections] == [
        'opening_quoted_pronoun_matches_cap_height','matching_pronoun_on_line']


@pytest.mark.parametrize(('opening','ending','top','height','verb','expected'),[
    ('“','”',20,21,'saw','“I'),
    ('"','"',20,21,'heard','"I'),
    ('“','”',20,27,'saw','“|'),
    ('“','”',15,21,'saw','“|'),
    ('“','”',20,21,'or','“|'),
    ('“','',20,21,'saw','“|'),
])
def test_ocr_pipe_at_opening_quote_needs_a_cap_height_and_complete_clause(
    opening,ending,top,height,verb,expected,
):
    from audiobook.pdf_visual import recheck_pipe_pronouns

    image = Image.new('L',(295,75),255)
    draw = ImageDraw.Draw(image)
    draw.rectangle((16,21,20,27),fill=0)
    draw.rectangle((26,top,28,top+height-1),fill=0)
    original = opening+'|'
    tokens = [(original,16,min(top,21),13,max(top+height,28)-min(top,21)),
              (verb,38,24,48,17),(f'it!{ending}',98,20,33,21),
              ('said',147,20,39,21),('Mira.',200,20,53,21)]
    words = [['5','1','1','1','1',str(index),str(x),str(y),str(width),str(h),'83',token]
             for index,(token,x,y,width,h) in enumerate(tokens,1)]
    corrections = recheck_pipe_pronouns(image,words)
    assert [row[11] for row in words] == [expected,*[row[0] for row in tokens[1:]]]
    if original==expected:
        assert corrections==[]
    else:
        correction, = corrections
        assert correction['original']==original and correction['text']==expected
        assert correction['rect_pixels']==[16,20,13,21]
        assert correction['exemplar_stroke']==[20,41]


def test_native_cache_does_not_probe_ocr(tmp_path,monkeypatch):
    from audiobook import intake
    from audiobook.importers import ADAPTERS, cached_inspect

    source=tmp_path/'Native.pdf'
    canvas=Canvas(str(source),pagesize=(600,800))
    canvas.drawString(20,750,'All source words are visible native text.')
    canvas.save()
    calls=[]

    def unexpected_ocr(*args):
        raise AssertionError('A native PDF must bypass OCR')

    def inspect(*args,**kwargs):
        calls.append(1)
        return pdf(*args,**kwargs)

    monkeypatch.setattr('audiobook.pdf_ocr.configuration',unexpected_ocr)
    monkeypatch.setitem(ADAPTERS,'.pdf',inspect)
    cache=tmp_path/'cache'
    first=cached_inspect(source,cache)
    second=cached_inspect(source,cache)
    assert first.json()==second.json()
    assert calls == [1]

    digest = intake.filehash

    def changed_table_reader(path):
        return '0'*64 if path.name=='visual_table_alignment.py' else digest(path)

    monkeypatch.setattr(intake,'filehash',changed_table_reader)
    assert cached_inspect(source,cache).json()==first.json()
    assert calls == [1,1]


def test_authored_decorative_raster_bypasses_ocr(monkeypatch):
    output=io.BytesIO()
    canvas=Canvas(output,pagesize=(600,800))
    canvas.drawString(20,750,'Native text remains the source.')
    canvas._code.append('/Artifact BMC')
    canvas.drawImage(ImageReader(Image.new('RGB',(20,20),'black')),510,710,width=20,height=20)
    canvas._code.append('EMC')
    canvas.save()

    def unexpected_ocr(*args):
        raise AssertionError('An authored PDF artifact must not request OCR')

    monkeypatch.setattr('audiobook.pdf_ocr.configuration',unexpected_ocr)
    doc=pdf(output.getvalue())
    assert doc.inventory[0]['authored_raster_artifacts']==[[510,710,530,730]]
    assert doc.inventory[0]['route']=='native'
