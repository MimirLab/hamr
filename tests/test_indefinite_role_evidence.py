"""An anonymous reporting label is not a name for every use of its words."""
from copy import deepcopy

import pytest

from audiobook import cast_evidence, dialogue_identity, planner
from audiobook.core import Block, Document, digest
from audiobook.full_cast import Analysis


def analyze(blocks, config=None):
    document = Document('The gate', 'text', 'local-anonymous-source', blocks)
    return Analysis(document, config or {}, identity_revision=dialogue_identity.for_rules(planner.RULES),
                    source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])


def scan(graph, *, current=True):
    return cast_evidence.scan(graph, whole_edition=True, exact_named_subjects=True,
                              verify_ownership=True, verify_reporting=True,
                              bind_indefinite_references=current)


def pleas(before):
    return analyze([
        Block('named', 'Mira said, “Stay there.”', {}),
        Block('before', before, {}),
        Block('first', '“I yield,” choked one. “Please! Let me go!”', {}),
        Block('reply', '“It was her idea!” cried another.', {}),
        Block('after', 'The guards stood still.', {}),
    ])


@pytest.mark.parametrize('word,prose', [
    ('one', 'One moment passed before Mira returned.'),
    ('one', 'They went away one by one while Mira waited.'),
    ('one', 'There was one more day before Mira would return.'),
    ('another', 'Another day passed before Mira returned.'),
    ('another', 'Mira chose another road.'),
])
def test_nonreferential_words_do_not_become_mentions_of_a_local_speaker(word, prose):
    graph = pleas(prose)
    role, = [r for r in graph.roles if graph.roles[r]['label'] == word]
    original = deepcopy(graph.discovery)
    old_index, old = scan(graph, current=False)
    index, current = scan(graph)
    prior, = [r for r in old if r['source']['block'] == 'before']
    row, = [r for r in current if r['source']['block'] == 'before']
    assert any(m['role'] == role for m in prior['mentions'])
    assert not any(m['role'] == role for m in row['mentions'])
    assert row['source'] == prior['source']
    assert [m for m in row['mentions'] if m['role'] != role] == [
        m for m in prior['mentions'] if m['role'] != role]
    # Neighboring prose may remain context. It is not a direct character hit.
    assert not any(r['source']['block'] == 'before' and weight >= 2
                   for r, weight in index[role].values())
    assert graph.discovery == original


def test_exact_source_reporting_and_both_owned_pleas_survive():
    graph = pleas('They went away one by one. Another day was coming.')
    one, = [r for r in graph.roles if graph.roles[r]['label'] == 'one']
    other, = [r for r in graph.roles if graph.roles[r]['label'] == 'another']
    _, rows = scan(graph)
    first, = [r for r in rows if r['source']['block'] == 'first']
    reply, = [r for r in rows if r['source']['block'] == 'reply']
    assert first['mentions'] == [{'role': one, 'start': 18, 'end': 21}]
    assert {m['role'] for m in reply['mentions']} == {other}
    assert [first['source']['text'][s['start']:s['end']] for s in first['speech']] == [
        '“I yield,”', '“Please! Let me go!”']
    assert all(s['speaker'] == one for s in first['speech'])
    assert all(s['speaker'] == other for s in reply['speech'])
    assert any(first['source']['text'][s['start']:s['end']].strip() == 'choked one.'
               for s in first['reporting'])
    assert first['source']['sha256'] == digest(first['source']['text'].encode())


def test_another_described_group_member_keeps_its_report_not_a_fresh_person():
    graph = analyze([
        Block('first', '“Have you seen the signal?” It was one of the guards, a tall woman. '
              'She lifted a lantern. “Mine has gone out.”', {}),
        Block('reply', '“So has mine,” whispered another guard.', {}),
        Block('new', 'Another guard arrived at the far gate.', {}),
    ])
    role, = [r for r in graph.roles if graph.roles[r]['label'] == 'another guard']
    _, old = scan(graph, current=False)
    _, current = scan(graph)
    before, = [r for r in old if r['source']['block'] == 'new']
    after, = [r for r in current if r['source']['block'] == 'new']
    assert any(m['role'] == role for m in before['mentions'])
    assert not any(m['role'] == role for m in after['mentions'])
    report, = [r for r in current if r['source']['block'] == 'reply']
    assert any(m['role'] == role for m in report['mentions'])
    assert any(s['speaker'] == role for s in report['speech'])


def test_same_label_participants_keep_their_own_source_report_mentions():
    graph = analyze([
        Block('first', '“Is it clear?” It was one of the guards, a tall woman.', {}),
        Block('reply', '“No,” whispered another guard.', {}),
        Block('rain', 'The rain grew louder.', {}),
        Block('later', '“Is it clear now?” It was one of the guards, a tall woman.', {}),
        Block('answer', '“Yes,” whispered another guard.', {}),
    ])
    roles = {r for r in graph.roles if graph.roles[r]['label'] == 'another guard'}
    assert len(roles) == 2
    _, current = scan(graph)
    found = {}
    for row in current:
        for mark in row['mentions']:
            if mark['role'] in roles:
                assert row['source']['text'][mark['start']:mark['end']] == 'another guard'
                found[mark['role']] = row['source']['block']
    assert set(found) == roles and set(found.values()) == {'reply', 'answer'}


@pytest.mark.parametrize('label', ['the guard', 'the concierge', 'the attendant', 'the one-eyed guard'])
def test_definite_descriptions_and_hyphenated_traits_keep_their_local_narration(label):
    graph = analyze([
        Block('speech', f'“Welcome,” said {label}.', {}),
        Block('action', f'{label.capitalize()} trembled and clutched the door.', {}),
    ])
    _, old = scan(graph, current=False)
    index, current = scan(graph)
    assert current == old
    role, = [r for r in graph.roles if graph.roles[r]['label'] == label]
    assert any(row['source']['block'] == 'action' and weight >= 2 for row, weight in index[role].values())


def test_an_explicit_capitalized_character_name_is_not_an_indefinite_label():
    graph = analyze([Block('action', 'One waited beside the gate.', {})],
                    {'roles': {'named': {'label': 'One'}}})
    _, rows = scan(graph)
    assert rows[0]['mentions'] == [{'role': 'named', 'start': 0, 'end': 3}]


def test_literal_window_offsets_keep_the_existing_reporting_anchor():
    prefix = 'The air was quiet. ' * 48
    graph = analyze([
        Block('first', prefix + '“I yield,” choked one. “Please! Let me go!”', {}),
        Block('reply', '“It was her idea!” cried another.', {}),
    ])
    role, = [r for r in graph.roles if graph.roles[r]['label'] == 'one']
    _, rows = scan(graph)
    marks = [(r, m) for r in rows for m in r['mentions'] if m['role'] == role]
    assert len(marks) == 1
    row, mark = marks[0]
    assert row['source']['text'][mark['start']:mark['end']] == 'one'
    assert row['source']['start'] + mark['start'] == len(prefix) + 18
