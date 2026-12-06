import pytest
from audiobook.speech_compare import comparison_tokens as c
from audiobook.speech_compare import mathematical_markers,notation_observation,quantities


@pytest.mark.parametrize('written,spoken',[
    ('100','a hundred'),('123','one hundred and twenty three'),
    ('1005','one thousand and five'),('30000','thirty thousand'),
    ('1200000','one million two hundred thousand'),
    ('1234567','one million two hundred and thirty four thousand five hundred and sixty seven'),
    ('0.080','zero point zero eight zero'),('-0.08','minus zero point zero eight'),
])
def test_bounded_number_spellings_compare_by_exact_value_and_decimal_precision(written,spoken):
    assert c(written)==c(spoken)


def test_distinct_identifiers_precision_and_number_sequences_do_not_collapse():
    assert c('zero zero seven')==['#0','#0','#7']
    assert c('two three')==['#2','#3']
    assert c('one and one half')==['#1','and','#1','half']
    for a,b in [('0.080','0.08'),('007','7'),('1200000','1020000'),('one thousand and five','one thousand and fifty')]:assert quantities(c(a))!=quantities(c(b))


def test_spaced_decimal_observation_keeps_the_exact_repeated_stat_values():
    expected = 'Focus: 55.42 Balance: 9.60 Stamina: 37.12 Speed: 12.4'
    observed = 'Focus 55 .42, Balance 9 .60, Stamina 37 .12, Speed 12 .4.'
    revised = notation_observation(expected,observed)
    assert revised=='Focus 55.42, Balance 9.60, Stamina 37.12, Speed 12.4.'
    assert c(revised)==c(expected)
    assert mathematical_markers(revised)==mathematical_markers(expected)


@pytest.mark.parametrize('expected,observed',[
    ('Speed: 23.8','Speed 23 .9.'),
    ('Speed: 23.80','Speed 23 .8.'),
    ('Speed: 23.8 kilometers','Speed 23 .8.'),
    ('First, 62. Second, 83.','First, 62 .83.'),
    ('Value 23.8. File version 23.8.7.','Value 23 .8. File version 23 .8.7.'),
    ('Speed 21.1. Focus 23.41.','Speed 23 .41. Focus 21 .1.'),
])
def test_spaced_decimal_observation_does_not_hide_a_changed_reading(expected,observed):
    assert notation_observation(expected,observed)==observed
