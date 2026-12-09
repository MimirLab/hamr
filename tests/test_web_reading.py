from audiobook.core import Block, Document
from audiobook.dialogue_identity import for_rules
from audiobook.planner import plan
from audiobook.speech_compare import comparison_tokens, notation_observation
from audiobook.web_reading import spoken_address


def markup(text, kind, *, start=0, href=None):
    span = {'kind': kind, 'source_start': start, 'source_end': start + len(text), 'source': text}
    if href:
        span['href'] = href
    return {'inline_semantics': [span]}


def test_visible_web_addresses_and_diamond_dividers_preserve_source_and_cast():
    address = 'https://www.publisher.invalid/author339'
    read = 'H T T P S colon slash slash W W W dot publisher dot invalid slash author three three nine'
    quoted_url = 'http://docs.invalid/Guide_003?Page=2#Top'
    quoted = f'Ada said, “Use {quoted_url} to find it.”'
    label = 'Visit the author page.'
    blocks = [
        Block('address', address, markup(address, 'hyperlink', href='https://redirect.invalid/other')),
        Block('divider', '◆◆◆', {}),
        Block('quote', quoted, markup(quoted_url, 'hyperlink', start=quoted.index(quoted_url), href=quoted_url)),
        Block('label', label, markup(label, 'hyperlink', href=address)),
        Block('bare', 'http://example.invalid/books', {}),
        Block('literal', address, markup(address, 'literal')),
        Block('symbol-prose', 'The printed code says ◆◆◆ for level three.', {}),
        Block('literal-divider', '◆ ◆ ◆', markup('◆ ◆ ◆', 'literal')),
    ]
    book = Document('An address', 'epub', 'fixed-book-source', blocks)
    policy = {'full_cast': {}}
    old = plan(book, policy, rule_revision='faithful-395')
    current = plan(book, policy, rule_revision='faithful-396')
    assert for_rules('faithful-396') == for_rules('faithful-395')
    assert current['full_cast']['quotation_fragments'] == old['full_cast']['quotation_fragments']

    rows = {row['block']: row for row in current['decisions']}
    assert rows['address']['source'] == address
    assert rows['address']['spoken'] == read
    [address_span] = rows['address']['source_web_addresses']
    assert address_span['source'] == address and address_span['source_start'] == 0
    assert address_span['source_end'] == len(address)
    assert rows['divider']['source'] == '◆◆◆'
    assert rows['divider']['action'] == 'pause' and rows['divider']['spoken'] == ''
    assert rows['label']['spoken'] == label
    assert rows['bare']['spoken'] == 'H T T P colon slash slash example dot invalid slash books'
    assert rows['literal']['spoken'] == address
    assert rows['symbol-prose']['spoken'] == blocks[-2].source
    assert rows['literal-divider']['action'] == 'speak'

    quoted_read = 'H T T P colon slash slash docs dot invalid slash capital G U I D E underscore zero zero three question mark capital P A G E equals two hash capital T O P'
    assert quoted_read in rows['quote']['spoken']
    assert any(unit['cast']['label'] == 'Ada' and quoted_read in unit['text'] for unit in current['utterances'])
    assert any(unit['text'] == read and 'divider' in unit['sources'] and unit['pause_samples'] >= 12000
               for unit in current['utterances'])
    old_rows = {row['block']: row for row in old['decisions']}
    assert old_rows['address']['spoken'] == address and old_rows['divider']['spoken'] == '◆◆◆'


def test_compact_web_observation_keeps_every_printed_address_component():
    source = 'https://www.publisher.invalid:8042/books/Guide_003?Page=2#Top'
    spoken = spoken_address(source)
    assert spoken == (
        'H T T P S colon slash slash W W W dot publisher dot invalid colon eight zero four two slash books slash '
        'capital G U I D E underscore zero zero three question mark capital P A G E equals two hash capital T O P'
    )
    expected = f'Visit {spoken}.'
    actual = notation_observation(expected, f'Visit {source}.')
    assert comparison_tokens(actual) == comparison_tokens(expected)
    for changed in (source.replace('8042', '842'), source.replace('Top', 'top'), source.replace('Page=2', 'Page=3'),
                    source.replace('publisher', 'another'), source.replace('https:', 'http:')):
        assert comparison_tokens(notation_observation(expected, changed)) != comparison_tokens(expected)


def test_partially_compact_url_matches_only_with_the_same_spoken_components():
    address = 'https://www.publisher.invalid/author339'
    expected = spoken_address(address)
    readback = 'H-T-T-P-S colon slash slash www.publisher.invalid slash author339.'
    for planned in (expected, expected.replace('S colon', 'S. Colon,').replace('slash slash', 'slash, slash.')):
        assert comparison_tokens(notation_observation(planned, readback)) == comparison_tokens(expected)
    for observed in ('HTTPS colon slash slash www dot publisher dot invalid slash author three three nine',
                     'https colon slash slash www dot publisher dot invalid slash author 339'):
        assert comparison_tokens(notation_observation(expected, observed)) == comparison_tokens(expected)
        assert comparison_tokens(notation_observation(expected, observed.replace('publisher', 'publishers'))) != comparison_tokens(expected)
    for altered in (readback.replace('colon', 'coins'), readback.replace('H-T-T-P-S', 'H-T-T-P'),
                    readback.replace('339', '338'), readback.replace('author339', 'Author339'),
                    readback.replace('slash slash', 'slash'), readback.replace('publisher', 'another')):
        assert comparison_tokens(notation_observation(expected, altered)) != comparison_tokens(expected)


def test_complete_numbered_address_preserves_a_split_handle_and_digits():
    from audiobook.web_reading import compact_observation, spoken_address

    expected = spoken_address('https://www.publisher.invalid/writervale339')
    observed = 'H -T -T -P -S colon slash slash www .publisher .invalid slash Writer Vale 339.'
    ordinary = 'HTTPS colon slash slash www dot publisher dot invalid slash writer vale three three nine'
    assert compact_observation(expected,observed)==expected
    assert compact_observation(expected,ordinary)==expected

    for changed in (observed.replace('Writer Vale','Writer Vole'),observed.replace('339','349'),
                    observed.replace('.invalid','.example'),observed+' An extra sentence.'):
        assert compact_observation(expected,changed)==changed
