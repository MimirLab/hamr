from copy import deepcopy

import pytest

from audiobook.core import Error
from audiobook.importers import epub
from audiobook.planner import plan
from test_upstream_epub import book, speech


@pytest.mark.parametrize('alt', ['page break', 'SECTION BREAK', 'Images', 'picture', 'photo',
                                  'figure', 'ornament', 'divider', ' decorative image '])
def test_placeholder_alt_is_not_spoken_in_a_paragraph_or_standalone(alt):
    body = (f'<p>Before <img src="common.jpg" alt="{alt}"/> after.</p>'
            f'<img src="common.jpg" alt="{alt}"/><p>Final paragraph.</p>')
    result = plan(epub(book({'c': body}, ['c'])))
    assert speech(result) == 'Before after. Final paragraph.'
    assert not result['issues']


@pytest.mark.parametrize('wrapper',[
    '<img role="img" src="common.jpg" alt="Images"/>',
    '<img role="figure" src="common.jpg" alt="Images"/>',
    '<a href="#chapter"><img src="common.jpg" alt="Images"/></a>',
])
def test_image_roles_and_links_do_not_turn_a_placeholder_into_a_description(wrapper):
    result=plan(epub(book({'c':f'<p id="chapter">Before {wrapper} after.</p>'},['c'])))
    assert speech(result)=='Before after.' and not result['issues']


def test_meaningful_image_title_replaces_a_placeholder_alternative():
    result=plan(epub(book({'c':'<p>Before <img src="photo.jpg" alt="Images" title="Workers turning the cheeses"/> after.</p>'},['c'])))
    assert speech(result)=='Before Workers turning the cheeses after.'


def test_section_break_placeholder_preserves_a_real_pause_and_following_words():
    doc = epub(book({'c': '<p>The first sentence.</p><p><img src="common.jpg" alt="page break"/></p>'
                         '<p>The next sentence.</p>'}, ['c']))
    result = plan(doc)
    assert speech(result) == 'The first sentence. The next sentence.'
    assert any(row['action'] == 'pause' for row in result['decisions'])
    assert len(result['utterances']) == 2


def test_section_break_at_the_start_of_a_paragraph_does_not_join_the_previous_one():
    result = plan(epub(book({'c': '<p>The first sentence.</p>'
                                 '<p><img src="common.jpg" alt="section break"/>The next sentence.</p>'}, ['c'])))
    assert [row['text'] for row in result['utterances']] == ['The first sentence.', 'The next sentence.']


def test_section_break_in_the_middle_or_end_of_a_paragraph_keeps_its_pause():
    result=plan(epub(book({'c':'<p>Before the break.<img src="common.jpg" alt="section break"/>After the break.'
                                '<img src="common.jpg" alt="page break"/></p><p>Final paragraph.</p>'},['c'])))
    assert [row['text'] for row in result['utterances']]==['Before the break.','After the break.','Final paragraph.']
    assert all(row['pause_samples']>=12000 for row in result['utterances'][:2])


def test_repeated_unnamed_resource_between_paragraphs_is_a_divider_not_an_image_hold():
    body = '<p>Opening words.</p>' + ''.join(
        f'<img src="common.jpg"/><p>Paragraph number {number}.</p>' for number in ['one', 'two', 'three', 'four'])
    doc = epub(book({'c': body}, ['c']))
    result = plan(doc)
    assert not result['issues']
    assert sum(row['action'] == 'pause' for row in result['decisions']) == 4
    assert all(f'Paragraph number {word}.' in speech(result) for word in ['one', 'two', 'three', 'four'])


def test_meaningful_repeated_alt_and_aria_description_remain_spoken_and_reviewable():
    body = '<p>Opening.</p>' + ''.join(
        '<img src="map.jpg" alt="Map of Somerset cheese dairies"/><p>Another paragraph.</p>' for _ in range(4))
    body += '<p><img src="photo.jpg" alt="Images" aria-label="Workers turning the cheeses"/></p>'
    result = plan(epub(book({'c': body}, ['c'])))
    assert speech(result).count('Map of Somerset cheese dairies') == 4
    assert 'Workers turning the cheeses' in speech(result)
    groups = result['review_groups']['groups']
    group, = (row for row in groups if row.get('kind') == 'image_alt' and row['image_resource'] == 'map.jpg')
    assert group['reading'] == 'Map of Somerset cheese dairies' and len(group['occurrences']) == 4


def test_book_policy_silences_one_image_resource_without_erasing_its_neighbors():
    doc = epub(book({'c': '<p>Before <img src="map.jpg" alt="Map of Somerset cheese dairies"/> after.</p>'
                         '<img src="other.jpg" alt="A wheel of hard cheese"/>'}, ['c']))
    original = deepcopy(doc.json())
    policy = {'document': {'source_sha256': doc.source_sha256, 'silenced_images': ['map.jpg']}}
    result = plan(doc, policy)
    assert speech(result) == 'Before after. A wheel of hard cheese'
    assert doc.json() == original
    assert not any(row.get('image_resource') == 'map.jpg' for row in result['review_groups']['groups'])
    policy['document']['silenced_images'] = ['missing.jpg']
    with pytest.raises(Error) as error:
        plan(doc, policy)
    assert error.value.code == 'document_policy_images'


def test_cli_source_bound_image_policy_uses_the_normal_plan_path(tmp_path, capsys):
    import json
    from audiobook.cli import main

    data=book({'c':'<p>Retained prose.</p><img src="map.jpg" alt="Map of Somerset cheese dairies"/>'},['c'])
    source=tmp_path/'source.epub';source.write_bytes(data)
    settings=tmp_path/'image-policy.json'
    settings.write_text(json.dumps({'source_sha256':epub(data).source_sha256,'silenced_images':['map.jpg']}))
    assert main(['--home',str(tmp_path/'state'),'plan',str(source),'--document-policy',str(settings),'--json']) in (None,0)
    result=json.loads(capsys.readouterr().out)
    assert speech(result)=='Retained prose.'
