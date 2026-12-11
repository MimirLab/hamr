import pytest

from audiobook.speech_compare import comparison_tokens, notation_observation


@pytest.mark.parametrize(('printed','heard'),[
    ('unpasteurised','unpasteurized'),('standardisation','standardization'),
    ('realised','realized'),('characterising','characterizing'),('centralised','centralized'),
    ('unorganised','unorganized'),('savoury','savory'),('favourite','favorite'),
    ('parlours','parlors'),('learnt','learned'),('dairymaid','dairy maid'),
    ('Wensleydale','Wensley dale'),('southwest','south west'),('St John','Saint John'),
])
def test_productive_spelling_and_source_bound_splits(printed,heard):
    for expected,observed in ((printed,heard),(heard,printed)):
        expected = f'We spoke about {expected} before the visit.'
        observed = f'We spoke about {observed} before the visit.'
        assert comparison_tokens(expected)==comparison_tokens(notation_observation(expected,observed))


@pytest.mark.parametrize(('printed','heard'),[
    ('The artist prised the lid.','The artist prized the lid.'),
    ('We lived in the court.','We lived in the cort.'),
    ('It was nowhere near ready.','It was now here near ready.'),
    ('She cannot take it.','She can not take it all.'),
    ('We sold twelve barrels.','We sold two barrels.'),
    ('Neal brought whey to Leicester.','Neil brought way to Lester.'),
    ('We lived on 12 Lake St.','We lived on twelve Lake Saint.'),
    ('The dairymaid was not present.','The dairy maid was present.'),
])
def test_orthography_keeps_meaning_and_unreviewed_homophones(printed,heard):
    assert comparison_tokens(printed)!=comparison_tokens(notation_observation(printed,heard))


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


@pytest.mark.parametrize(('source','heard'),[
    ('It was less than less than thirty kilos.','It was less than thirty kilos.'),
    ('We walked into into the dairy.','We walked into the dairy.'),
    ('He put the the jar down.','He put the jar down.'),
])
def test_source_duplicate_function_words_do_not_require_a_spoken_stutter(source,heard):
    assert comparison_tokens(source)==comparison_tokens(notation_observation(source,heard))
    assert comparison_tokens(source)!=comparison_tokens(notation_observation(source,heard.replace('the','a',1)+' now'))


@pytest.mark.parametrize(('source','heard'),[
    ('No no, do not go.','No, do not go.'),('It was very very cold.','It was very cold.'),
    ('He had had enough.','He had enough.'),('We saw two two-barrel carts.','We saw two-barrel carts.'),
    ('We exercised carefully.','We exorcised carefully.'),
])
def test_meaningful_repetitions_and_lexical_changes_remain_visible(source,heard):
    assert comparison_tokens(source)!=comparison_tokens(notation_observation(source,heard))


@pytest.mark.parametrize(('source','heard'),[
    ('The ticket cost £12 before noon.','The ticket cost twelve pounds before noon.'),
    ('The ticket cost £12 before noon.','The ticket cost 12 pounds before noon.'),
])
def test_sterling_symbol_and_spoken_pounds_keep_the_same_amount(source,heard):
    assert comparison_tokens(source)==comparison_tokens(notation_observation(source,heard))


@pytest.mark.parametrize(('source','heard'),[
    ('The ticket cost £12 before noon.','The ticket cost thirteen pounds before noon.'),
    ('The ticket cost £12 before noon.','The ticket cost twelve dollars before noon.'),
    ('The ticket cost twelve British pounds.','The ticket cost twelve pounds.'),
    ('Use /dairymaid in the command.','Use /dairy maid in the command.'),
    ('Open dairymaid.txt in the editor.','Open dairy maid.txt in the editor.'),
])
def test_explicit_currency_and_literal_compounds_are_not_guessed(source,heard):
    assert comparison_tokens(source)!=comparison_tokens(notation_observation(source,heard))


def test_word_joining_does_not_change_a_different_lexical_phrase():
    source='The therapist arrived before noon.'
    heard='The rapist arrived before noon.'
    assert comparison_tokens(source)!=comparison_tokens(notation_observation(source,heard))
