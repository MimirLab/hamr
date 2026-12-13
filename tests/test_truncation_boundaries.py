import pytest

from audiobook import pipeline, qa
from audiobook.speech_review import category
from audiobook.speech_compare import comparison_tokens


CASES = [
    ('He turned towards the counter and said: ‘I have no idea. Shall we try them?’',
     'He turned towards the counter and said'),
    ('The committee eventually agreed that the cheese would ‘submit, uncrumbling, to the long journey. '
     'It would cross the valley in a covered cart, remain cool through the morning, and reach the market '
     'before the bell rang. The driver would then place each wheel upon a wooden shelf, record its weight '
     'in the ledger, and return the empty baskets to the dairy before evening.’',
     'The committee eventually agreed that the cheese would'),
    ('He slept upstairs in the small room (our bedroom) beside the old dairy.',
     'He slept upstairs in the small room our'),
    ('We slept in the room (our bedroom).', 'We slept in the room our'),
]


@pytest.mark.parametrize('expected,heard', CASES)
def test_opening_quote_or_bracket_cutoff_uses_existing_tail_retake_reason(expected, heard):
    assert qa.missing_final_words(expected, heard)
    assert 'tail' in pipeline.critical(expected, heard)
    assert 'tail' in pipeline.corroborated(expected, heard, heard)
    assert pipeline.shared_cutoff(comparison_tokens(expected),comparison_tokens(heard),
                                  comparison_tokens(heard),source=expected)
    assert category([qa.TAIL_REVIEW],[],[],expected,{})=='cutoff'


def test_exact_short_prefix_with_a_large_missing_tail_is_not_spelling_noise():
    expected='The porter carefully closed the gate before carrying the last basket into the cool dairy.'
    heard='The porter carefully closed the gate'
    assert 'tail' in pipeline.corroborated(expected,heard,heard)


def test_two_exact_short_prefixes_can_confirm_a_lost_ending():
    prefix = 'She looked at the road'
    complete = prefix + ' before the rain began.'
    assert 'tail' in pipeline.corroborated(complete, prefix, prefix)
    for recovered in (complete, 'She looked at the boat', prefix+' before'):
        assert 'tail' not in pipeline.corroborated(complete, prefix, recovered)
    assert not qa.missing_final_words(prefix+' '+prefix, prefix)


def test_printed_parenthetical_omission_uses_existing_internal_gap_retake():
    expected='They called him (a French Tommy) around the village.'
    heard='They called him around the village.'
    assert qa.content_gaps(expected,heard)
    assert 'internal_gap' in pipeline.corroborated(expected,heard,heard)


def test_parenthetical_after_a_short_named_subject_is_still_required():
    expected='The soldier (a French Tommy) waited beside the gate while the cart came down the hill.'
    heard='The soldier waited beside the gate while the cart came down the hill.'
    assert qa.content_gaps(expected,heard)
    assert 'internal_gap' in pipeline.corroborated(expected,heard,heard)
    noisy=heard.replace('soldier','saw')
    assert qa.content_gaps(expected,noisy)
    assert 'internal_gap' in pipeline.corroborated(expected,noisy,noisy)


def test_a_very_short_noisy_transcript_is_grouped_as_a_possible_cutoff():
    from audiobook.speech_compare import residual_edits
    expected=('The keeper checked the last crate and said: ‘I have no idea. Shall we try them?’ '
              'The visitors opened the wooden box, lifted out a wrapped round of cheese, and set it beside the bread. '
              'They waited while the keeper found a clean knife.')
    heard='But keep a check the last crate and say'
    edits=residual_edits(comparison_tokens(expected),comparison_tokens(heard))
    assert category([],[],edits,expected,{})=='cutoff'
    # A review category does not weaken independent automatic-retake admission.
    assert 'tail' not in pipeline.corroborated(expected,heard,'The keeper checked the last crate and said')


@pytest.mark.parametrize('expected,heard', CASES)
def test_one_cutoff_observer_cannot_override_a_complete_independent_readback(expected,heard):
    assert 'tail' not in pipeline.corroborated(expected,heard,expected)
    assert not qa.missing_final_words(expected,expected)


def test_complete_ending_and_isolated_proper_name_difference_are_not_truncations():
    expected='The porter carried Caerphilly to the old dairy before closing the gate.'
    assert not qa.missing_final_words(expected,'The porter carried Carefilly to the old dairy before closing the gate.')
    assert not qa.missing_final_words('Wait (our bedroom).','Wait our')
