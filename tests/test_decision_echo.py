import pytest
from audiobook.dialogue_analysis import quotations


def depths(text,enabled=True):
    scan=quotations(text,reported_replies=True,echo=enabled)
    return [(q.depth,len(q.continued_at))for q in scan.quotations]


Q='“Ready,” said Pia Barton. “Where can you go now?\n\n“Go?” said the driver. “I can drive to the coast.”'


def test_echo():
    assert depths(Q,False)==[(0,0),(0,1),(0,0)]
    assert depths(Q)==[(0,0)]*4


@pytest.mark.parametrize('source,substitute',[
    ('Go?', 'Stop?'), ('you go', 'we go'), ('said the driver', 'said Pia Barton'),
    ('I can', 'We can'), ('said Pia Barton', 'muttered someone'), ('now?', 'now.'),
])
def test_weak_echo(source,substitute):
    text=Q.replace(source,substitute)
    assert depths(text)==depths(text,False)
