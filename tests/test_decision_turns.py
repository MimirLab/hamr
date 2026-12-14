"""Printed-scope contrasts independent of model attribution."""
import pytest

from audiobook.dialogue_analysis import quotations


def scan(text, enabled=True, *, joined=False):
    return quotations(text, recover_orphan_apostrophes=True, resolve_lexical_scope=True,
                      reported_replies=enabled, joined_reports=joined)


def outer(text, enabled=True):
    return [text[q.start:q.end] for q in scan(text,enabled).quotations if not q.depth]


def test_false_outer_pair_with_a_closed_previous_turn():
    text = '''"Good."'

"Go," Pia returned.

"Wait," remarked Luis.

She took the girls' coats.'''
    assert len(outer(text,False)) == 2
    assert outer(text) == ['"Good."', '"Go,"', '"Wait,"']
    assert not scan(text).unresolved


def test_real_enclosing_quote_keeps_parent():
    text = """'An example.

"Go," Pia said.

"Wait," Luis answered.

The end.'"""
    assert scan(text)==scan(text,False)
    assert [q.depth for q in scan(text).quotations]==[0,1,1]


def test_ambiguous_tick_without_independent_reports():
    text = '''"Good."'

"Go," Pia said, "now."

She took the girls' coats.'''
    assert scan(text)==scan(text,False)


def test_speaker_referred_to_in_interrupted_reply():
    text = '''"Listen," Clara observed, "we must rest.

"We cannot go on.

"But Clara has the car--" the captain stood up--"and we can drive."'''
    assert len(outer(text,False))==3
    assert outer(text)==['"Listen,"','"we must rest.\n\n"We cannot go on.',
                         '"But Clara has the car--"','"and we can drive."']
    assert scan(text).quotations[1].continued_at==(text.index('"We'),)


@pytest.mark.parametrize('aside', ['Clara stood up','he stood up','the doctor sighed'])
def test_one_action_does_not_break_an_extended_speech(aside):
    text = f'''"Fine," Clara replied, "I am here.

"But Clara has time--" {aside}--"so I can wait."'''
    assert scan(text)==scan(text,False)


def test_signed_letter_and_following_comment():
    text = '''“Dear Mr Smith,

“Come tomorrow.

Yours sincerely, “A. BROWN.”

“Brown knows,” my brother said.'''
    assert len(outer(text,False))==1
    letter,remark=outer(text)
    assert letter.endswith('“A. BROWN.”') and remark=='“Brown knows,”'
    assert [(q.depth,q.parent_start) for q in scan(text).quotations]==[(0,None),(1,0),(0,None)]


@pytest.mark.parametrize('intro,tail',[('Long ago','my brother said.'),('Dear Alice','then it was over.')])
def test_signature_like_words_without_letter_and_reply(intro,tail):
    text = f'''“{intro},

“Yours sincerely, “A. BROWN.”

“Another line,” {tail}'''
    assert scan(text)==scan(text,False)


@pytest.mark.parametrize('join',[' ', '\n', '\r\n', '\n\n'])
def test_finished_turn_and_stray_tick_before_independent_replies(join):
    text = '''"Good."'{}"Go," Pia returned.

"Wait," Luis answered.

She took the girls' coats.'''.format(join)
    result = scan(text,joined=True)
    assert [text[q.start:q.end] for q in result.quotations]==['"Good."','"Go,"','"Wait,"']
    # An enclosing voice can quote multiple speakers without a possessive tail.
    genuine = text.replace("girls' coats.", "coats.'")
    assert scan(genuine,joined=True)==scan(genuine)
