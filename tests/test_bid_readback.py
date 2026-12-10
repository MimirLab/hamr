import pytest

from audiobook.core import Block, Document
from audiobook.planner import plan


def planned(text, revision, *, cast=True, locator=None):
    book = Document('The sale', 'text', 'read-back-test', [Block('bid', text, locator or {})])
    return plan(book, {'full_cast': cast}, rule_revision=revision)


@pytest.mark.parametrize('opening', ['', '“'])
@pytest.mark.parametrize('cast', [False, True])
def test_repeated_bid_preserves_the_two_numbers_and_their_ownership(opening, cast):
    source = f'“320, from the front row!” called Dana. {opening}Would anyone like to match it? I’m hearing 340—340, from Booth 26!”'
    old = planned(source, 'faithful-571', cast=cast)
    new = planned(source, 'faithful-573', cast=cast)
    before = [u['text'] for u in old['utterances']]
    after = [u['text'] for u in new['utterances']]
    assert '340 to 340' in ' '.join(before)
    assert '340, 340' in ' '.join(after)
    assert after == [s.replace('340 to 340', '340, 340') for s in before]
    projected, = new['decisions'][0]['source_bid_readbacks']
    assert source[projected['source_start']:projected['source_end']] == '—'
    assert projected['reading'] == ', '
    if cast:
        assert new['full_cast']['quotation_fragments'] == old['full_cast']['quotation_fragments']
        assert [u['cast']['speaker'] for u in new['utterances']] == [u['cast']['speaker'] for u in old['utterances']]


@pytest.mark.parametrize('source', [
    'The index covers pages 320–340.',
    'The archival register says “340—340.”',
    'The placard read “Would anyone like to match it? I’m hearing 340—340, from Booth 26!”',
    '“320!” called Dana. Would anyone like to match it? I’m hearing 340—350, from Booth 26!”',
    '“320!” called Dana. Would anyone like to match it? I’m hearing 340—340, from Booth 26!',
])
def test_other_numeric_readings_and_boundaries_retain_their_legacy_behavior(source):
    old = planned(source, 'faithful-571')
    new = planned(source, 'faithful-573')
    assert 'source_bid_readbacks' not in new['decisions'][0]
    assert [u['text'] for u in old['utterances']] == [u['text'] for u in new['utterances']]
    assert old['full_cast']['quotation_fragments'] == new['full_cast']['quotation_fragments']


def test_readback_projects_around_unicode_and_respects_an_authored_reading():
    source = '“🌧 From the floor!” cried Dana. “Starting now,” called Dana. Would anyone like to beat that? I’m hearing 2,400–2,400 from Booth 81!”'
    new = planned(source, 'faithful-573')
    edit, = new['decisions'][0]['source_bid_readbacks']
    dash = source.index('–')
    assert (edit['source_start'], edit['source_end']) == (dash, dash+1)
    authored = {'inline_semantics': [{
        'kind':'typed_reading', 'source':'–', 'reading':' then ', 'source_start':dash, 'source_end':dash+1,
    }]}
    special = planned(source, 'faithful-573', locator=authored)
    assert 'source_bid_readbacks' not in special['decisions'][0]
    assert any(' then ' in u['text'] for u in special['utterances'])


def test_default_reading_preserves_repeated_bid_occurrences():
    from audiobook.planner import RULES
    source = '“320!” called Dana. Would anyone like to match it? I’m hearing 340—340, from Booth 26!”'
    result = planned(source, RULES)
    assert '340, 340' in ' '.join(unit['text'] for unit in result['utterances'])
