import pytest
from audiobook.dialogue_analysis import quotations,read_reports

letter='\n\n“Dear Sir,\n\n“Come soon.\n\nYours faithfully, “F. SMITH.”\n\n“He is right,” my sister answered.'


@pytest.mark.parametrize('lead',['I read the message to her:', 'Here was the reply that I read aloud—'])
def test_independent_reader(lead):
    s=lead+letter
    quotes=quotations(s,reported_replies=True).quotations
    r,=read_reports(s,quotes,[])
    assert r['actor']==s[r['mention_start']:r['mention_end']]=='I'
    assert r['quote'].start==s.index('“Dear')
    assert not list(read_reports(s,quotes,[r]))


@pytest.mark.parametrize('lead',['She wrote:', 'I read it silently—', 'I never read to him—',
                                  'I read the message—', '“I read the note to him:”'])
def test_do_not_take_a_signature_for_a_reader(lead):
    s=lead+letter
    assert not list(read_reports(s,quotations(s,reported_replies=True).quotations,[]))
