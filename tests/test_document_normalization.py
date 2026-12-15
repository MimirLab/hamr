import io
import zipfile

import pytest
from reportlab.pdfgen.canvas import Canvas

from audiobook.core import Block, Document, Error, digest
from audiobook.importers import cached_inspect, epub, inspect, markdown, pdf
from audiobook.planner import normalize, plan
from audiobook.speech_compare import comparison_tokens, mathematical_markers
from tests.test_import import make_epub


def speech(result):
    return ' '.join(take['text'] for take in result['utterances'])


def test_markdown_notes_keep_ast_definitions_and_exact_reference_owners():
    source = ('# Notes\r\n\r\nOne.[^a] Literal `[^fake]`. Escape \\[^missing].\r\n\r\n'
              'Two.[^b] Inline ^[A *short* note.]\r\n\r\n'
              '[^a]: First *paragraph*.\r\n\r\n    Second paragraph.\r\n\r\n    - List item\r\n\r\n'
              '[^b]: First *paragraph*.\r\n\r\n    Second paragraph.\r\n\r\n    - List item\r\n\r\n'
              '[^unused]: Unreferenced context.\r\n')
    doc = markdown(source.encode()); result = plan(doc)
    assert not result['issues']
    assert speech(result).count('First paragraph. Second paragraph. List item.') == 2
    assert 'A short note.' in speech(result) and 'Unreferenced context' not in speech(result)
    body = [b for b in doc.blocks if b.role == 'body']
    assert len(body[0].links) == 1 and body[0].links[0]['href'] == 'markdown-note:a'
    assert body[0].links[0]['destination'] != body[1].links[0]['destination']
    notes = [b for b in doc.blocks if b.role == 'note']
    assert notes[0].source == notes[1].source
    assert all(b.locator['exact'] == source[b.locator['start']:b.locator['end']] for b in notes if 'start' in b.locator)
    assert 'Note.' in speech(plan(doc, {'notes': 'inline'}))
    assert 'First paragraph' not in speech(plan(doc, {'notes': 'companion'}))


@pytest.mark.parametrize('text', ['See [^missing].',
                                  'See [^a].\n\n[^a]: The first note cites [^missing].',
                                  'See [^a].\n\n[^a]: First meaning.\n\n[^a]: Second meaning.'])
def test_unresolved_markdown_note_retains_source_and_holds_spoken_plan(text):
    doc = markdown(text.encode()); result = plan(doc)
    assert result['issues'] and not result['utterances']
    assert '[^' in doc.blocks[0].locator['exact']


def modified_epub(transform=None, encryption=None, extra=None):
    result = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(make_epub())) as original, zipfile.ZipFile(result, 'w') as output:
        for name in original.namelist():
            data = original.read(name)
            output.writestr(name, transform(name, data) if transform else data)
        if encryption is not None:
            output.writestr('META-INF/encryption.xml', encryption)
        for name,data in (extra or {}).items():
            output.writestr(name,data)
    return result.getvalue()


def font_manifest(name, data):
    if name.endswith('.opf'):
        return data.replace(b'</manifest>', b'<item id="font" href="Book%20Font.otf" media-type="font/otf"/></manifest>')
    return data


def encrypted(target, algorithm='http://www.idpf.org/2008/embedding'):
    return ('<encryption xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
            'xmlns:enc="http://www.w3.org/2001/04/xmlenc#">'
            f'<enc:EncryptedData><enc:EncryptionMethod Algorithm="{algorithm}"/>'
            f'<enc:CipherData><enc:CipherReference URI="{target}"/></enc:CipherData>'
            '</enc:EncryptedData></encryption>')


def test_font_only_obfuscation_preserves_every_narration_block():
    raw = modified_epub(font_manifest, encrypted('OEBPS/Book%20Font.otf'), {'OEBPS/Book Font.otf': b'obfuscated bytes'})
    imported = epub(raw)
    assert imported.source_sha256 == digest(raw)
    assert imported.blocks == epub(make_epub()).blocks
    assert imported.inventory[-1]['kind'] == 'font_obfuscation'


@pytest.mark.parametrize('target,algorithm', [('OEBPS/a.xhtml','http://www.idpf.org/2008/embedding'),
                                             ('OEBPS/Book%20Font.otf','urn:unknown'),
                                             ('OEBPS/%2E%2E/Book%20Font.otf','http://www.idpf.org/2008/embedding'),
                                             ('OEBPS/unknown.ttf','http://www.idpf.org/2008/embedding')])
def test_font_exemption_does_not_admit_protected_content_or_unknown_resource(target, algorithm):
    with pytest.raises(Error) as raised:
        epub(modified_epub(font_manifest, encrypted(target,algorithm), {'OEBPS/Book Font.otf': b'font'}))
    assert raised.value.code == 'protected_epub'


def test_epub_resolves_two_notes_in_the_same_paragraph():
    def transform(name, data):
        if name.endswith('/a.xhtml'):
            return data.replace(b'</a></p>',b'</a><a role="doc-noteref" href="notes.xhtml#n2">2</a></p>')
        if name.endswith('/notes.xhtml'):
            return data.replace(b'</body>',b'<aside id="n2">Maintain ventilation.</aside></body>')
        return data
    doc = epub(modified_epub(transform))
    claims = [b for b in doc.blocks if b.locator.get('anchor') == 'claim']
    assert len(claims[0].links) == 2 and len({link['source_start'] for link in claims[0].links}) == 2
    result = plan(doc)
    assert not result['issues'] and speech(result).count('Maintain ventilation.') == len(claims)


def test_epub_inventory_holds_visible_embedded_content_and_keeps_hidden_occurrences():
    def transform(name, data):
        if name.endswith('/b.xhtml'):
            return data.replace(b'</body>',b'<video src="field.mp4"/><canvas hidden="hidden"/></body>')
        return data
    doc = epub(modified_epub(transform))
    occurrence = next(row for row in doc.inventory if row.get('path')=='OEBPS/b.xhtml')
    assert [(row['element'],row['disposition']) for row in occurrence['embedded_objects']]==[('video','source review'),('canvas','authored hidden')]
    blocked = next(b for b in doc.blocks if b.locator.get('element_type')=='video')
    assert 'field.mp4' in blocked.locator['exact'] and any(issue['block']==blocked.id for issue in plan(doc)['issues'])
    choices = {'source_sha256':doc.source_sha256,'blocks':{blocked.id:{'action':'companion','verified':True,'reason':'Video retained for lookup.'}}}
    assert not plan(doc,{'document':choices})['issues']


@pytest.mark.parametrize('encoding', ['utf-8','utf-8-sig','utf-16','utf-32'])
def test_plain_text_decodes_strictly_and_accounts_for_source_lines(tmp_path,encoding):
    original = 'Preserve café\r\nand *literal* markers.\r\n\r\nNext paragraph.\r\n'
    path = tmp_path/'Control.txt';raw = original.encode(encoding);path.write_bytes(raw)
    doc = cached_inspect(path,tmp_path/'cache')
    assert doc.json() == inspect(path).json()
    assert doc.source_sha256 == digest(raw)
    assert doc.inventory[0]['represented_lines'] == 3 and doc.inventory[0]['blank_lines'] == 1
    assert [b.locator['exact'] for b in doc.blocks] == ['Preserve café\r\nand *literal* markers.\r\n','Next paragraph.\r\n']
    assert '*literal*' in speech(plan(doc))


def test_unknown_legacy_encoding_is_an_actionable_error(tmp_path):
    path = tmp_path/'Unknown.txt';path.write_bytes(b'caf\xe9')
    with pytest.raises(Error) as raised:
        inspect(path)
    assert raised.value.code == 'text_encoding'


@pytest.mark.parametrize(('codec','declaration','body','selected'),[
    ('iso-8859-1','ISO-8859-1','Café is written as café.','iso8859-1'),
    ('windows-1252','Windows-1252','“Café costs €2,” she said.','cp1252'),
    ('utf-8','ISO-8859-1','“Café costs €2,” she said.','utf-8'),
])
def test_gutenberg_legacy_encoding_is_decoded_without_changing_source_bytes(tmp_path,codec,declaration,body,selected):
    source = tmp_path/'Book.txt'
    prefix = ('The Project Gutenberg EBook of Book, by Author\r\n\r\n'
              f'Character set encoding: {declaration}\r\n\r\n'
              '*** START OF THIS PROJECT GUTENBERG EBOOK BOOK ***\r\n\r\n')
    raw = (prefix+body+'\r\n').encode(codec)
    source.write_bytes(raw)
    document = cached_inspect(source,tmp_path/'cache')
    info = document.inventory[0]
    assert document.source_sha256==digest(raw) and source.read_bytes()==raw
    assert info['encoding']==selected
    assert info.get('encoding_source')==('publisher_header' if selected!='utf-8' else None)
    assert document.blocks[-1].locator['exact']==body+'\r\n'


@pytest.mark.parametrize('declaration',[
    '*** START OF THIS PROJECT GUTENBERG EBOOK BOOK ***\nCharacter set encoding: ISO-8859-1',
    'Character set encoding: Latin-1\nCharacter set encoding: Windows-1252\n'
    '*** START OF THIS PROJECT GUTENBERG EBOOK BOOK ***',
])
def test_legacy_gutenberg_declaration_must_be_unambiguous_and_in_the_header(tmp_path,declaration):
    path = tmp_path/'Book.txt'
    path.write_bytes(f'The Project Gutenberg EBook of Book\n{declaration}\n\nCafé'.encode('latin-1'))
    with pytest.raises(Error) as exc:
        inspect(path)
    assert exc.value.code=='text_encoding'


@pytest.mark.parametrize('last_heading', ['CHAPTER II','CHAPTER II (AND LAST)'])
@pytest.mark.parametrize('appendix', ['', '\nAPPENDIX\n\nThe author returned to the village.\n'])
def test_gutenberg_wrapper_and_verified_contents_stay_in_the_companion(tmp_path,last_heading,appendix):
    path = tmp_path/'example.txt'
    original = ('The Project Gutenberg EBook of Example\nTitle: Example\nPublisher introduction.\n'
                '*** START OF THIS PROJECT GUTENBERG EBOOK EXAMPLE ***\n'
                'CONTENTS\n\nCHAPTER PAGE\n\nI FIRST  1\n\nII SECOND  3\n\n'
                'ILLUSTRATIONS\n\nTree from the front garden  2\n\n'
                'CHAPTER I\n\nFIRST\n\nNora waited.\n\n'
                f'{last_heading}\n\nSECOND\n\nNora went home.\n\n'
                f'* * * *\n\nTranscriber’s notes:\n\nPage 4 was corrected.\n{appendix}'
                '*** END OF THIS PROJECT GUTENBERG EBOOK EXAMPLE ***\nLicense text.\n')
    path.write_text(original,encoding='utf-8')
    document = inspect(path)
    reading = plan(document,{'full_cast':True})
    planned = speech(reading)
    assert document.title=='Example'
    assert reading['chapters']==['Chapter I — FIRST','Chapter II — SECOND']
    assert 'Nora waited.' in planned and 'Nora went home.' in planned
    if appendix:
        assert 'The author returned to the village.' in planned
    for element in ('Publisher introduction.','I FIRST  1','Tree from the front garden','Page 4 was corrected.','License text.'):
        assert element not in planned
        assert any(element in item.locator['exact'] and item.role=='furniture' for item in document.blocks)
    assert all(original[item.locator['start']:item.locator['end']]==item.locator['exact'] for item in document.blocks)


def test_gutenberg_mismatched_wrappers_do_not_hide_source_text(tmp_path):
    path = tmp_path/'example.txt'
    path.write_text('The Project Gutenberg EBook of Example\n\n'
                    '*** START OF THIS PROJECT GUTENBERG EBOOK EXAMPLE ***\n\nThe story begins.\n\n'
                    '*** END OF THIS PROJECT GUTENBERG EBOOK ANOTHER BOOK ***\n',encoding='utf-8')
    document = inspect(path)
    assert all(item.role=='body' for item in document.blocks)
    assert 'The story begins.' in speech(plan(document))


@pytest.mark.parametrize('policy',[{}, {'full_cast':True}, {'delivery':{'flow':'segmented'}}])
def test_gutenberg_illustration_caption_has_its_own_reading_and_preserves_print(tmp_path,policy):
    path = tmp_path/'illustrated.txt'
    original = ('The Project Gutenberg EBook of Example\nTitle: Example\n\n'
                '*** START OF THIS PROJECT GUTENBERG EBOOK EXAMPLE ***\n\n'
                '“Come here,” said Nora.\n\n'
                '[Illustration: “Who goes there?” said Miriam at\n'
                'the old gate.]\n\n'
                '[Illustration]\n\n'
                'Nora closed the door.\n\n'
                'She copied [Illustration: a tree] onto the card.\n\n'
                '*** END OF THIS PROJECT GUTENBERG EBOOK EXAMPLE ***\n')
    path.write_text(original,encoding='utf-8')
    document = inspect(path)
    saved = document.json()
    reading = plan(document,policy)
    block = next(item for item in document.blocks if 'said Miriam' in item.source)
    decision = next(row for row in reading['decisions'] if row['block']==block.id)
    assert decision['source']==block.source and decision['spoken_prefix']=='Illustration caption. '
    assert original[block.locator['start']:block.locator['end']]==block.locator['exact']
    caption = [u for u in reading['utterances'] if block.id in u['sources']]
    assert caption and all(u['sources']==[block.id] for u in caption)
    assert 'Illustration caption.' in caption[0]['text']
    assert '[Illustration:' not in ' '.join(u['text'] for u in caption)
    assert 'said Miriam at the old gate.' in ' '.join(u['text'] for u in caption)
    if policy.get('full_cast'):
        assert all(u['cast']['speaker']=='narrator' for u in caption)
        assert 'Miriam' not in {role['label'] for role in reading['full_cast']['roles']}
    empty = next(row for row in reading['decisions'] if row['source']=='[Illustration]')
    assert empty['action']=='companion' and empty['spoken']==''
    assert 'copied [Illustration: a tree] onto the card.' in speech(reading)
    assert document.json()==saved
    assert '[Illustration:' in speech(plan(document,policy,rule_revision='faithful-125'))


@pytest.mark.parametrize('policy',[{}, {'full_cast':True}])
def test_gutenberg_plain_text_italics_preserve_words_and_literal_underscores(tmp_path,policy):
    path = tmp_path/'edition.txt'
    body = ('_Published October, 1905_\r\n\r\n'
            '“Follow the _Old\r\nNorth Road_,” said Nora.\r\n\r\n'
            '[Illustration: A _19th Century_ engraving.]\r\n\r\n'
            'He read _Ti--aras_ aloud.\r\n\r\n'
            'Keep `code _name_`, variable _count_, item_key, _123_, and _unmatched.\r\n\r\n')
    source = ('The Project Gutenberg EBook of Example\r\nTitle: Example\r\n\r\n'
              '*** START OF THIS PROJECT GUTENBERG EBOOK EXAMPLE ***\r\n\r\n'
              +body+'*** END OF THIS PROJECT GUTENBERG EBOOK EXAMPLE ***\r\n')
    path.write_bytes(source.encode())
    document = inspect(path)
    saved = document.json()
    current = plan(document,policy)
    decisions = {row['source']:row['spoken'] for row in current['decisions']}
    for marker in ('Published October, 1905','Old\r\nNorth Road','19th Century','Ti--aras'):
        spoken, = [value for original,value in decisions.items() if f'_{marker}_' in original]
        assert spoken and '_' not in spoken
    assert 'Old North Road' in speech(current)
    for literal in ('_name_','_count_','item_key','_123_','_unmatched'):
        assert literal in speech(current)
    if policy.get('full_cast'):
        assert any(row['cast']['label']=='Nora' and 'Old North Road' in row['text'] for row in current['utterances'])
    assert all(source[item.locator['start']:item.locator['end']]==item.locator['exact'] for item in document.blocks)
    assert document.json()==saved
    assert '_Published October, 1905_' in speech(plan(document,policy,rule_revision='faithful-142'))
    path.write_bytes(body.encode())
    assert '_Published October, 1905_' in speech(plan(inspect(path),policy))


def test_typed_readings_preserve_distinct_repeated_ranges_and_unknown_forms():
    text = 'Room 007 costs $12.50. Departure 08:05. Record 0.080 and 0.080. Use 1,234.500 mL at 20 °C. Dates 03/04 and v1.090 stay literal.'
    decision = plan(markdown(text.encode()))['decisions'][0]
    assert 'Room zero zero seven costs twelve dollars and fifty cents.' in decision['spoken']
    assert 'Departure time, eight oh five.' in decision['spoken']
    assert 'zero point zero eight zero and zero point zero eight zero' in decision['spoken']
    assert 'one thousand two hundred thirty four point five zero zero milliliters at twenty degrees Celsius' in decision['spoken']
    assert 'zero three slash zero four and v1.090' in decision['spoken']
    audit = decision['normalization']
    basis = decision['source'] if audit['input_basis'] == 'block_source' else audit['input']
    for edit in audit['edits']:
        assert basis[edit['input_start']:edit['input_end']] == edit['source']
        assert decision['spoken'][edit['output_start']:edit['output_end']] == edit['spoken']
    decimals = [edit for edit in audit['edits'] if edit['kind']=='decimal_precision']
    assert len(decimals)==2 and decimals[0]['input_end']<decimals[1]['input_start']
    assert normalize('Use 0.080.',rule_revision='faithful-12')=='Use 0.080.'
    assert comparison_tokens('Keep 0.080.') != comparison_tokens('Keep zero point zero eight.')
    assert mathematical_markers('Use 5 mL at 20 °C.') != mathematical_markers('Use 5 mL at 20 °F.')


def test_clock_observation_requires_explicit_clock_words_and_keeps_exact_minutes():
    expected = comparison_tokens('Departure time, eight oh five.')
    for observed in ('Departure time 08:05.','Departure time 805.','Departure time 8.05.','Departure time. 8.05.'):
        assert comparison_tokens(observed)==expected
    for other in ('Departure time 08:50.','Departure time 890.','Departure 805.','Departure time 805 UTC.','Clock reads 8.05 seconds.',
                  'Departure time was unknown. 8.05.'):
        assert comparison_tokens(other)!=expected


def test_normalization_audit_distinguishes_canonicalized_input_and_literals():
    text = 'Cafe\u0301 records 0.080.'
    decision = plan(markdown(text.encode()))['decisions'][0]
    audit = decision['normalization']
    assert audit['input_basis']=='normalization_input' and audit['input']=='Café records 0.080.'
    literal = 'Keep `0.080` literal, then check 0.080.'
    spoken = speech(plan(markdown(literal.encode())))
    assert spoken == 'Keep 0.080 literal, then check zero point zero eight zero.'
    assert normalize('Open https://example.test/?price=$12.50 and read v2.04.01.')=='Open https://example.test/?price=$12.50 and read v2.04.01.'


def test_copyright_mark_reads_as_a_single_word_with_the_printed_year_and_owner():
    original = 'Copyright © 2024 Lantern Press'
    doc = markdown(f'{original}\n\n©1998–2002 Lark House\n\nA banner showed © 2024.\n\n`© 2024`'.encode())
    for policy in ({},{'full_cast':True}):
        current = plan(doc,policy)
        prior = plan(doc,policy,rule_revision='faithful-345')
        notice, years, quoted, literal = current['decisions']
        assert notice['source']==prior['decisions'][0]['spoken']==original
        assert notice['spoken']=='Copyright 2024 Lantern Press'
        assert years['source']=='©1998–2002 Lark House'
        assert years['spoken']=='Copyright 1998 to 2002 Lark House'
        assert quoted['spoken']==prior['decisions'][2]['spoken']=='A banner showed © 2024.'
        assert literal['spoken']==prior['decisions'][3]['spoken']=='© 2024'
        edit, = notice['source_copyright_notice']
        assert original[edit['source_start']:edit['source_end']]==edit['source']=='Copyright © '
        assert edit['reading']=='Copyright '


def test_written_progressions_preserve_the_source_and_both_endpoints():
    examples = (
        ('Shield Craft I -> II','Shield Craft one to two','rank_transition',(1,2)),
        ('Shield Craft V → IV.','Shield Craft five to four.','rank_transition',(5,4)),
        ('Tier MCMXCIX → MM','Tier one thousand nine hundred ninety nine to two thousand',
         'rank_transition',(1999,2000)),
        ('Ward [Rare] -> Iron Ward [Epic]','Ward, Rare, to Iron Ward, Epic','rarity_transition',('Rare','Epic')),
    )
    doc = markdown('\n\n'.join(source for source,_,_,_ in examples).encode())
    current = plan(doc,{'full_cast':{}})
    saved = plan(doc,{'full_cast':{}},rule_revision='faithful-358')
    assert not current['issues']
    assert current['full_cast']['quotation_fragments']==saved['full_cast']['quotation_fragments']
    assert [d['source'] for d in current['decisions']]==[d['source'] for d in saved['decisions']]
    for decision,(source,spoken,kind,values) in zip(current['decisions'],examples,strict=True):
        assert decision['spoken']==spoken and spoken in speech(current)
        edit, = decision['normalization']['edits']
        assert edit['kind']==kind and edit['fields']==dict(zip(('from','to'),values))
        assert source[edit['input_start']:edit['input_end']]==edit['source']
        assert spoken[edit['output_start']:edit['output_end']]==edit['spoken']
    assert all('transition' not in str(d.get('normalization')) for d in saved['decisions'])
    assert 'Shield Craft I -> II' in speech(saved)
    assert normalize('Essence Level: 20 -> 21.')==normalize('Essence Level: 20 -> 21.',rule_revision='faithful-358')


def test_written_progressions_keep_literal_and_ambiguous_arrows():
    source = ('Compare with `Shield Craft I -> II`.\n\nRead Pressure > 2.\n\nRun x->2.\n\n'
              'Rule C -> D.\n\nShield Craft IIX -> III.\n\nShield Craft I -> II -> III.\n\n'
              'Trade 2 crates -> 3 coins.\n\nHenry III kept his promise.')
    spoken = speech(plan(markdown(source.encode())))
    for unchanged in ('Shield Craft I -> II','Pressure greater than 2','Run x->2',
                      'Rule C -> D','Shield Craft IIX -> III','Shield Craft I -> II -> III','Trade 2 crates -> 3 coins',
                      'Henry the third kept his promise'):
        assert unchanged in spoken


def test_a_labelled_count_transition_preserves_both_unit_spellings():
    source = 'Awakening Elixir: 1 drop -> 2 drops'
    result = plan(markdown(source.encode()))
    decision, = result['decisions']
    assert decision['spoken']=='Awakening Elixir: one drop to two drops'
    edit, = decision['normalization']['edits']
    assert edit['kind']=='count_transition'
    assert edit['fields']=={'from':1,'to':2,'from_unit':'drop','to_unit':'drops'}
    assert decision['source'][edit['input_start']:edit['input_end']]=='1 drop -> 2 drops'


def test_typed_reading_survives_request_packing_inside_a_long_sentence():
    before = ' '.join(['a quiet steady message']*28)+' held back while we measure '
    text = before + '0.080 mL during the pause. '
    for flow in ('continuous','segmented'):
        doc = markdown(text.encode())
        result = plan(doc,{'document':{'source_sha256':doc.source_sha256,'delivery':{'flow':flow}}})
        assert not result['issues'] and any('zero point zero eight zero milliliters' in take['text'] for take in result['utterances'])


def test_unknown_character_is_localized_and_can_be_repaired():
    doc = markdown('Known line.\n\nValue 0\ue00193 is uncertain.\n\nAnother intact line.'.encode())
    result = plan(doc); bad = result['decisions'][1]
    assert len(result['issues'])==1 and bad['action']=='unreadable'
    sample = bad['source_characters']['samples'][0]
    assert bad['source'][sample['start']:sample['end']]=='\ue001'
    assert 'Known line.' in speech(result) and 'Another intact line.' in speech(result)
    policy = {'source_sha256':doc.source_sha256,'blocks':{bad['block']:{'verified':True,'action':'speak',
              'reason':'Checked the original visual reading.', 'expected_source_sha256':digest(bad['source'].encode()),'spoken':'Value 0.93 is uncertain.'}}}
    assert 'Value 0.93' in speech(plan(doc,{'document':policy}))


@pytest.mark.parametrize('policy', [{}, {'full_cast':{}}])
def test_repeated_email_header_repairs_only_missing_closing_punctuation(policy):
    source = io.BytesIO()
    with zipfile.ZipFile(source,'w') as book:
        book.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
        book.writestr('book.opf','<package><manifest><item id="a" href="a.xhtml"/>'
                      '<item id="b" href="b.xhtml"/></manifest><spine><itemref idref="a"/>'
                      '<itemref idref="b"/></spine></package>')
        book.writestr('a.xhtml','<html><body><h1>First</h1><p><b>From:</b> “Nora Page”</p>'
                      '<p>&lt;nora@example.test&gt;</p><p>The first letter.</p></body></html>')
        book.writestr('b.xhtml','<html><body><h1>Second</h1><p><b>From:</b> “Nora Page��</p>'
                      '<p>&lt;nora@example.test&gt;</p><p>“Read the letter,” said Mira.</p></body></html>')
    document = epub(source.getvalue())
    raw = {block.id:block.source for block in document.blocks}
    result = plan(document,policy)
    assert '“Read the letter,” said Mira.' in raw.values()
    assert not result['issues']
    repaired, = [row for row in result['decisions'] if row.get('source_character_repair')]
    repair = repaired['source_character_repair']
    assert repaired['action']=='speak' and repaired['spoken']=='From: “Nora Page”'
    assert repaired['source']==raw[repaired['block']]=='From: “Nora Page��'
    assert repaired['source'][repair['start']:repair['end']]=='��'
    assert repaired['source_characters']['count']==2 and repair['replacement']=='”'
    for evidence in (repair['target'],repair['witness']):
        assert evidence['sha256']==digest(raw[evidence['block']].encode())
        assert evidence['address_sha256']==digest(raw[evidence['address_block']].encode())
    assert repaired['spoken'] in speech(result)
    if policy:
        dialogue = result['full_cast']['quotation_fragments']
        excluded = {repair['target']['block'],repair['witness']['block']}
        assert not any(part['block'] in excluded for quote in dialogue for part in quote['parts'])
        header_takes = [unit for unit in result['utterances'] if any(
            part['block']==repaired['block'] for part in unit['cast']['reading_parts'])]
        assert header_takes and all(unit['cast']['speaker']=='narrator' for unit in header_takes)
        assert any(unit['cast']['label']=='Mira' and 'Read the letter' in unit['text']
                   for unit in result['utterances'])
    assert plan(document,policy,rule_revision='faithful-111')['issues'][0]['block']==repaired['block']
    assert {block.id:block.source for block in document.blocks}==raw


@pytest.mark.parametrize('damaged,extra,separate_scope', [
    ('From: “Nora Pa�� <nora@example.test>', (), False),
    ('From: “Nora Page�� <different@example.test>', (), False),
    ('To: “Nora Page�� <nora@example.test>', (), False),
    ('From: “Nora Page�� and then she laughed.', (), False),
    ('From: “Nora Page��', ('<nora@example.test>',), True),
    ('From: “Nora Page�� <nora@example.test>', ('From: “Eli Gray” <nora@example.test>',), False),
    ('From: “Nora Page��\x1c <nora@example.test>', (), False),
])
def test_email_punctuation_repair_requires_exact_source_corroboration(damaged,extra,separate_scope):
    source = ['From: “Nora Page” <nora@example.test>',damaged,*extra]
    blocks = [Block(str(index), text, {'format':'epub','occurrence':2 if separate_scope and index==2 else 1})
              for index,text in enumerate(source)]
    decision = plan(Document('Mail','epub','hash',blocks))['decisions'][1]
    assert decision['action']=='unreadable' and 'source_character_repair' not in decision


def test_nonpainting_pdf_text_admits_an_independent_visual_reading(monkeypatch):
    raw = io.BytesIO(); writer = Canvas(raw,pagesize=(220,100))
    writer.drawString(20,70,'Visible value 0.08.')
    hidden = writer.beginText(20,70);hidden.setTextRenderMode(3);hidden.textOut('Visible value 0.80.');writer.drawText(hidden);writer.save()
    observation = ('level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
                   '5\t1\t1\t1\t1\t1\t40\t40\t190\t24\t96\tVisible value 0.08.\n')
    monkeypatch.setattr('audiobook.pdf_ocr.configuration',lambda:None)
    monkeypatch.setattr('audiobook.pdf_ocr.observe',lambda *a:(observation,False))
    doc = pdf(raw.getvalue()); page = doc.inventory[0]
    assert page['ocr_admission']==['nonpainting text layer'] and page['nonpainting_text_regions'][0]['render_mode']==3
    assert '0.80' in page['native_observation'] and '0.08' in page['ocr_observation']
    assert plan(doc)['issues']


@pytest.mark.parametrize('closing',["Project Gutenberg’s The Coast, by Jane Doe",
    'the Project Gutenberg EBook of The Coast, by\r\nJane Doe'])
def test_legacy_signoff_requires_the_complete_byline_immediately_inside_the_end_marker(tmp_path,closing):
    path = tmp_path/'legacy.txt'
    path.write_bytes(('Project Gutenberg’s The Coast, by Jane Doe\n\n'
                      '*** START OF THIS PROJECT GUTENBERG EBOOK THE COAST ***\n\n'
                      f'End of {closing}\n\nThe story continues.\n\n'
                      f'End of {closing}\n\n*** END OF THIS PROJECT GUTENBERG EBOOK THE COAST ***\n').encode())
    doc = inspect(path)
    original = doc.json()
    assert speech(plan(doc,rule_revision='faithful-594')).count('End of')==2
    current = plan(doc)
    assert speech(current).count('End of')==1
    assert 'The story continues.' in speech(current)
    assert doc.json()==original
    assert current['decisions'][-2]['action']=='companion'
    doc.blocks[-2].source = doc.blocks[-2].source.replace('Doe','Jones')
    assert plan(doc)['decisions'][-2]['action']=='speak'


@pytest.mark.parametrize('suffix',['txt','html','asciidoc','epub'])
def test_preformatted_stanza_preserves_words_and_source_lines(tmp_path,suffix):
    from audiobook.intake import inspect_source
    from test_epub_reference_sections import package

    stanza = 'The frost has fled at last,\nThe stars are burning bright.\nThe winter wind is past,\nThe birds return tonight.'
    pre = f'<pre>{stanza}</pre>'
    body = {'html':f'<html><body>{pre}</body></html>'.encode(),
            'asciidoc':('= The sky\n\n....\n'+stanza+'\n....\n').encode(),
            'epub':package({'song':pre}), 'txt':stanza.encode()}[suffix]
    path = tmp_path/f'poem.{suffix}'
    path.write_bytes(body)
    doc = inspect_source(path,offline=True)
    saved = doc.json()
    result = plan(doc)
    assert ' '.join(speech(result).split())==' '.join(stanza.split())
    assert doc.json()==saved
    if suffix!='txt':
        b, = [x for x in doc.blocks if x.role=='code']
        assert b.source==stanza
        assert 'winter wind' not in speech(plan(doc,rule_revision='faithful-597'))
        decision = next(row for row in result['decisions'] if row['block']==b.id)
        assert decision['source']==stanza and '\n' in decision['spoken']


@pytest.mark.parametrize('layout',[
    '<pre>North    East    West\nSouth    Up      Down</pre>',
    '<pre>Dear Martha,\nThe birds are coming.\nWe will follow.\nYours sincerely,\nAlice</pre>',
    '<pre>Jump to the gate!\nTake the key!\nOpen the door!\nWin the game!</pre>',
    '<pre>+----+\n| XX |\n+----+</pre>',
    '<pre>Anna Bell, Esq.\nRose Garden,\nUnder the stairs,\nBy the gate.</pre>',
    '<pre><code>The frost has fled at last,\nThe stars are burning bright.\nThe winter wind is past,\nThe birds return tonight.</code></pre>',
    '<pre class="language-python">def read():\n    return True</pre>'])
def test_preformatting_alone_cannot_promote_literal_material(layout):
    from test_epub_reference_sections import package
    doc = epub(package({'example':layout}))
    assert plan(doc)['decisions'][0]['action']=='companion'


def test_verified_production_credit_requires_both_printed_title_and_byline(tmp_path):
    from audiobook.intake import inspect_source
    path = tmp_path/'story.txt'
    for author in ('By Ana West','By Paul Hill'):
        path.write_text('The Project Gutenberg EBook of The Bay, by Ana West\n\n'
                        '*** START OF THIS PROJECT GUTENBERG EBOOK THE BAY ***\n\n'
                        'Produced by Paul Hill\n\nTHE BAY\n\n'+author+'\n\n'
                        'Foreword\n\nProduced by several storms, the swell rose.\n\n'
                        '*** END OF THIS PROJECT GUTENBERG EBOOK THE BAY ***\n')
        doc = inspect_source(path,offline=True)
        spoken = speech(plan(doc))
        assert ('Produced by Paul Hill' in spoken)==(author=='By Paul Hill')
        assert author in spoken and 'Produced by several storms' in spoken
        assert 'Produced by Paul Hill' in speech(plan(doc,rule_revision='faithful-597'))


def test_preformatted_publisher_layout_does_not_announce_license_or_dividers():
    from test_epub_reference_sections import package
    opening = "Project Gutenberg's The Bay, by Ana West"
    header = f'<pre>{opening}\n\n*** START OF THIS PROJECT GUTENBERG EBOOK THE BAY ***\n\nProduced by Pat Day</pre>'
    tail = f'<pre>End of {opening}\n\n*** END OF THIS PROJECT GUTENBERG EBOOK THE BAY ***\n\n*** START: FULL LICENSE ***</pre>'
    story = '<p>The sea was blue.</p><pre>*   *   *\n *   *   *</pre><p>We arrived.</p><pre>THE END</pre>'
    doc = epub(package({'book':header+story+tail}))
    assert speech(plan(doc))=='The sea was blue. We arrived. THE END'
    assert 'literal block' in speech(plan(doc,rule_revision='faithful-597'))
    unpaired = epub(package({'book':header+story+tail.replace('THE BAY','THE HILL')}))
    assert 'literal block' in speech(plan(unpaired))
