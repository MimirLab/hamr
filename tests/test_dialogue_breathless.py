"""Both sides of an interrupted gasp keep its source-witnessed speaker."""

import pytest

from audiobook.core import Block, Document
from audiobook.planner import plan


@pytest.mark.parametrize(('condition','report','tail','recover'), [
    ('Mira was still hyperventilating.', 'she gasped,', '', True),
    ('Mira was still out of breath.', 'she gasped,', '', True),
    ('Mira was panting.', 'she gasped,', '', True),
    ('Mira was no longer hyperventilating.', 'she gasped,', '', False),
    ('Mira remembered that Nora was hyperventilating.', 'she gasped,', '', False),
    ('Mira was still hyperventilating.', 'he gasped,', '', False),
    ('Mira was still hyperventilating.', 'Nora gasped,', '', False),
    ('Mira was still hyperventilating.', 'she gasped,', ' said Nora.', False),
    ('Mira was still hyperventilating. Nora walked over.', 'she gasped,', '', False),
])
def test_named_breathless_speaker_owns_both_quoted_halves(condition, report, tail, recover):
    doc = Document('The evacuation', 'text', 'witnessed-opening-gasp', [
        Block('mira', '“We can leave soon,” Mira said. She folded her map.', {}),
        Block('nora', '“I heard you,” Nora said.', {}),
        Block('condition', condition, {}),
        Block('speech', f'"Okay,” {report} "Okay, calm down, everyone!"{tail}', {}),
        Block('later', '“We have time,” Mira said.', {}),
    ])
    prior = plan(doc, {'full_cast': {}}, rule_revision='faithful-546')
    current = plan(doc, {'full_cast': {}})
    assert [unit['text'] for unit in current['utterances']] == [unit['text'] for unit in prior['utterances']]
    assert current['full_cast']['roles'] == prior['full_cast']['roles']
    before = prior['full_cast']['quotation_fragments']
    after = current['full_cast']['quotation_fragments']
    assert [q['parts'] for q in before] == [q['parts'] for q in after]
    delta = [(old,new) for old,new in zip(before,after,strict=True) if old['speaker'] != new['speaker']]
    if recover:
        old,new = next((old,new) for old,new in zip(before,after,strict=True)
                       if new['parts'][0]['block']=='speech')
        assert all(changed['id']==new['id'] for _,changed in delta)
        assert old.get('basis') != 'verified_cast_report'
        assert new['basis'] == 'verified_cast_report'
        assert new['parts'] == [{'block':'speech','start':0,'end':7}]
        assert next(role['label'] for role in current['full_cast']['roles'] if role['id']==new['speaker']) == 'Mira'
        speech = [q for q in after if q['parts'][0]['block']=='speech']
        assert all(q['speaker']==new['speaker'] for q in speech)
        for unit in current['utterances']:
            if report in unit['text']:
                assert unit['cast']['speaker'] == 'narrator'
    else:
        assert before == after


def test_conflicting_printed_title_does_not_bind_the_opening_gasp():
    doc = Document('The evacuation', 'text', 'conflicting-title-gasp', [
        Block('mira', '“We can leave soon,” said Lady Mira.', {}),
        Block('nora', '“I heard you,” said Nora.', {}),
        Block('condition', 'Lady Mira was still hyperventilating.', {}),
        Block('speech', '“Okay,” he gasped, “Okay, calm down, everyone!”', {}),
    ])
    prior = plan(doc, {'full_cast': {}}, rule_revision='faithful-546')
    current = plan(doc, {'full_cast': {}})
    assert current['full_cast']['quotation_fragments'] == prior['full_cast']['quotation_fragments']
