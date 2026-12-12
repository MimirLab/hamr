import pytest

from audiobook.core import Block, Document, digest
from audiobook.planner import RULES, plan


def panel_scene(middle):
    return [
        '“I will speak,” Simon said.',
        '“Yeah, you! I’m talking to you!” said the man. He was red-faced.',
        'Simon Cole', 'Essence Level 9', middle,
        '“Quiet, Simon,” said Mira. “Enough.”',
    ]


def returning_scene(middle):
    return [
        '“Wait,” said Owen.',
        'Owen studied him. “You look doubtful,” said the boy. “I’ll show you.”',
        '“So,” said Niko, “Owen tells me you found a way through.”',
        'The door opened, and in came the boy in question. “Would you like some tea?”',
        middle,
        'The boy waited beside the door. “Can I show you the map?”',
        '“Later, Owen!” said Niko. “We’re still talking.”',
        '“Right, sorry!” The boy hurried off.',
    ]


CASES = [
    (panel_scene, '“I am his brother,” Simon said to the man.', True),
    (panel_scene, '“Watch the stars,” said the man to Simon.', True),
    (panel_scene, '“Look at that,” Simon whispered to the man.', True),
    (panel_scene, '“What were you thinking?”', False),
    (panel_scene, '“I will call,” Simon said to Mira.', False),
    (panel_scene, '“Read it,” Simon said to the man’s sister.', False),
    (panel_scene, '“Proceed,” said Mira to the man.', False),
    (panel_scene, '“Listen,” Simon said. To the man, silence was best.', False),
    (panel_scene, '“They printed ‘Simon said to the man.’ What a joke,” said Mira.', False),
    (panel_scene, '“Wait,” Simon said to the man in the painting.', False),
    (returning_scene, '“Let me help,” Owen said to the boy.', True),
    (returning_scene, '“Stand still,” the boy whispered to Owen.', True),
    (returning_scene, '“How kind,” Owen said to Lina.', False),
    (returning_scene, '“How kind,” said Lina.', False),
]


def alias_plan(scene, line, revision):
    lines = scene(line)
    names = ('Simon', 'Mira') if scene is panel_scene else ('Owen', 'Niko', 'Lina')
    source = Document('Role identity', 'text', digest('\n\n'.join(lines).encode()),
                      [Block(str(index), text, {}) for index, text in enumerate(lines)])
    policy = {'full_cast': {'roles': {name.lower(): {'label': name} for name in names}}}
    return plan(source, policy, rule_revision=revision)


@pytest.mark.parametrize('scene,line,distinct', CASES)
def test_local_link_keeps_the_speaker_and_printed_recipient_distinct(scene, line, distinct):
    name, description, basis = (('Simon', 'the man', 'identified_speaking_combatant')
                                if scene is panel_scene else ('Owen', 'the boy', 'addressed_returning_speaker'))
    for revision, merged in [('faithful-577', True), (RULES, not distinct)]:
        result = alias_plan(scene, line, revision)
        cast = result['full_cast']
        roles = {role['id']: role['label'] for role in cast['roles']}
        assert (description in roles.values()) == (not merged)
        aliases = [link for link in cast.get('identity_links', ()) if link.get('basis') == basis]
        assert [link['role'] for link in aliases] == ([name.lower()] if merged else [])
        first_report = next(q for q in cast['quotation_fragments'] if q['parts'][0]['block'] == '1')
        assert roles[first_report['speaker']] == (name if merged else description)
        voices = {unit['cast']['speaker'] for unit in result['utterances']
                  if unit['cast']['reading_parts'] == first_report['parts']}
        assert voices == {first_report['speaker']}


@pytest.mark.parametrize('name,recipient', [('Ada', 'the man'), ('Silas', 'the man'), ('Ada', 'Mira')])
def test_identity_follows_the_reported_participants_across_renames(name, recipient):
    line = f'“The forecast has changed,” Simon said to {recipient}.'
    lines = [text.replace('Simon', name) for text in panel_scene(line)]
    doc = Document('The forecast', 'text', digest('\n'.join(lines).encode()),
                   [Block(str(i), text, {}) for i, text in enumerate(lines)])
    result = plan(doc, {'full_cast': {'roles': {s.lower(): {'label': s} for s in (name, 'Mira')}}})
    quote = next(q for q in result['full_cast']['quotation_fragments'] if q['parts'][0]['block'] == '1')
    assert (quote['speaker'] != name.lower()) == (recipient == 'the man')
    assert quote['speaker'] is not None
