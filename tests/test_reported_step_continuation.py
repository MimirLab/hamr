"""A named speaker's corroborated continuation keeps its reporting beat narrated."""
import pytest

from audiobook.core import Block,Document
from audiobook.planner import plan


@pytest.mark.parametrize(('name','pronoun','verb'),[
    ('Reina','she','believe'),('Dane','he','think'),('Carmen','they','know')])
def test_repeated_first_person_opening_continues_across_the_named_speakers_step(name,pronoun,verb):
    text=f'“I {verb} that,” said {name}, and {pronoun} stepped forward. “I {verb} we can finish this.”'
    doc=Document('Negotiation','text','reported-step-source',[Block('turn',text,{})])
    old=plan(doc,{'full_cast':{}},rule_revision='faithful-562')
    current=plan(doc,{'full_cast':{}})
    roles={r['label']:r['id'] for r in current['full_cast']['roles']}
    assert old['utterances'][-1]['cast']['speaker']=='narrator'
    assert [(u['text'],u['cast']['speaker']) for u in current['utterances']]==[
        (f'“I {verb} that,”',roles[name]),
        (f'said {name}, and {pronoun} stepped forward.','narrator'),
        (f'“I {verb} we can finish this.”',roles[name])]
    assert current['full_cast']['roles']==old['full_cast']['roles']
    assert ' '.join(u['text'] for u in current['utterances'])==' '.join(u['text'] for u in old['utterances'])
    second=current['full_cast']['quotation_fragments'][-1]
    assert second['basis']=='explicit_reporting_clause'
    assert second['attribution_witness']['parts'][0]['block']=='turn'


@pytest.mark.parametrize(('bridge','reply','following'),[
    (' and Mara stepped forward. ','I believe we can finish this.',''),
    (' and she asked Mara. ','I believe we can finish this.',''),
    (' and she stepped forward.\n\n','I believe we can finish this.',''),
    (' and she stepped forward. ','You cannot finish this.',''),
    (' and she stepped forward, then Mara nodded. ','I believe we can finish this.',''),
    (' and she stepped forward. ','I believe we can finish this.',' Mara said.'),
    (' and she stepped forward. ','I believe we can finish this.',' The other woman answered.'),
])
def test_step_does_not_override_a_changed_subject_handoff_or_unbound_reply(bridge,reply,following):
    text=f'“I believe that,” said Reina,{bridge}“{reply}”{following}'
    doc=Document('Negotiation','text','reported-step-negative',[Block('turn',text,{})])
    old=plan(doc,{'full_cast':{}},rule_revision='faithful-562')
    current=plan(doc,{'full_cast':{}})
    assert [(u['text'],u['cast']['speaker']) for u in current['utterances']]==[
        (u['text'],u['cast']['speaker']) for u in old['utterances']]
