import pytest

from audiobook.speech_compare import comparison_tokens, notation_observation


@pytest.mark.parametrize(('printed','heard'), [
    ('The flavour of the cheese changed.', 'The flavor of the cheese changed.'),
    ('The centre relied on local labour.', 'The center relied on local labor.'),
    ('They pasteurised and organised the milk.', 'They pasteurized and organized the milk.'),
    ('Cheesemaking required a cheeseboard.', 'Cheese making required a cheese board.'),
    ('Mr Jones met Mrs Brown and Dr Smith.', 'Mister Jones met Missus Brown and Doctor Smith.'),
    ('Mr. Jones met Mrs. Brown and Dr. Smith.', 'mr jones met mrs brown and dr smith.'),
])
def test_printed_and_transcribed_spelling_equivalences_are_symmetric(printed, heard):
    assert comparison_tokens(printed) == comparison_tokens(notation_observation(printed, heard))
    assert comparison_tokens(heard) == comparison_tokens(notation_observation(heard, printed))


@pytest.mark.parametrize(('printed','heard'), [
    ('The flavour changed after three hours.', 'The flavor changed after four hours.'),
    ('Cheesemaking did not require heat.', 'Cheese making did require heat.'),
    ('Mr Jones left after the milk had cooled.', 'Mister Jones left.'),
    ('We stayed at 12 Lake Dr.', 'We stayed at twelve Lake Doctor.'),
    ('The cheese was nowhere near ready.', 'The cheese was now here near ready.'),
    ('The centre was open.', 'The center was closed.'),
])
def test_spelling_equivalences_preserve_losses_values_and_other_meaning(printed, heard):
    assert comparison_tokens(printed) != comparison_tokens(notation_observation(printed, heard))


@pytest.mark.parametrize('abbreviation',['St','St.'])
def test_saint_abbreviation_uses_the_printed_named_saint(abbreviation):
    printed='We visited Saint Edmund before supper.'
    heard=f'We visited {abbreviation} Edmund before supper.'
    assert comparison_tokens(notation_observation(printed,heard))==comparison_tokens(printed)
    assert comparison_tokens(notation_observation(printed,heard.replace('Edmund','Edward')))!=comparison_tokens(printed)
    assert comparison_tokens('St. John')!=comparison_tokens('Street John')


def test_all_capital_initials_are_not_silently_changed_to_a_persons_title():
    assert comparison_tokens('Use MR imaging to confirm.')!=comparison_tokens('Use Mister imaging to confirm.')
    assert comparison_tokens('DR equipment was installed.')!=comparison_tokens('Doctor equipment was installed.')


@pytest.mark.parametrize('prefix',['https://example.test/','https://example.test/?label='])
def test_title_spelling_keeps_literal_url_components_distinct(prefix):
    assert comparison_tokens(f'Read {prefix}Dr. Henry')!=comparison_tokens(f'Read {prefix}Doctor Henry')
