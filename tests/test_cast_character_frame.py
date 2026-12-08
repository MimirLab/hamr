from copy import deepcopy

import pytest

from audiobook import cast_character_frame
from audiobook.core import Error


def proposal(archetype='The Showman', qualities=None):
    return {'status': 'proposed', 'input_sha256': 'a' * 64,
            'profile': {'age': 'adult', 'placement': 'masculine', 'pitch': 'mid', 'accent': 'Indian English'},
            'creative_casting': {'revision': 8, 'status': 'ready',
                'concept': {'archetype': archetype, 'defining_qualities': qualities or ['Eager', 'Playful']}},
            'reference_direction': 'A contemporary studio recording. Adult masculine voice. Use Indian English.',
            'reference_guidance': 1, 'reference_seed_offset': 2, 'scene_evidence': ['source-witness']}


def test_different_characters_with_identical_acoustics_keep_their_concepts():
    showman = proposal()
    trickster = proposal('The Bidding Trickster', ['Quick-witted', 'Competitive'])
    assert showman['profile'] == trickster['profile']
    a = cast_character_frame.apply(showman, {'label': 'Milo'})
    b = cast_character_frame.apply(trickster, {'label': 'the cat-boy'})
    assert a['reference_direction'] != b['reference_direction']
    assert 'The Showman' in a['reference_direction']
    assert 'the cat-boy' in b['reference_direction'] and 'Quick-witted' in b['reference_direction']
    assert a['input_sha256'] != b['input_sha256']


def test_frame_preserves_profile_guidance_seed_source_and_prior_input():
    before = proposal()
    original = deepcopy(before)
    after = cast_character_frame.apply(before, {'label': 'Milo'})
    assert before == original
    assert after['reference_direction'].endswith(before['reference_direction'])
    for field in ('profile', 'reference_guidance', 'reference_seed_offset', 'scene_evidence', 'creative_casting'):
        assert after[field] == before[field]
    assert after['input_sha256'] != before['input_sha256']


@pytest.mark.parametrize('label', ['an obsidian-winged courier', 'a serpentine automaton', 'the cat-boy'])
def test_unlisted_descriptive_form_does_not_require_a_species_catalogue(label):
    result = cast_character_frame.apply(proposal(), {'label': label})
    assert result['reference_character_frame']['form'] == {'value': label, 'basis': 'descriptive_role'}
    assert 'Speak as ' + label + '.' in result['reference_direction']


def test_established_body_wins_over_a_descriptive_role():
    before = proposal()
    before['embodiment'] = {'name': 'minotaur', 'sources': ['printed']}
    after = cast_character_frame.apply(before, {'label': 'a strange visitor'})
    assert after['reference_character_frame']['form'] == {'value': 'minotaur', 'basis': 'established_embodiment'}
    assert after['reference_direction'].startswith('Speak as a minotaur.')


@pytest.mark.parametrize('label', ['Milo', 'Cat Stevens', 'the man', 'the boy'])
def test_a_proper_name_or_generic_label_does_not_invent_a_body(label):
    result = cast_character_frame.apply(proposal(), {'label': label})
    assert 'form' not in result['reference_character_frame']


@pytest.mark.parametrize('kind', ['selected', 'no_creative', 'needs_review'])
def test_existing_voices_and_unready_or_ordinary_proposals_keep_their_requests(kind):
    before = proposal()
    role = {'label': 'Milo'}
    if kind == 'selected':
        role['voice'] = {'name': 'Chosen actor'}
    elif kind == 'no_creative':
        before.pop('creative_casting')
    else:
        before['creative_casting']['status'] = 'needs_review'
    assert cast_character_frame.apply(before, role) == before


@pytest.mark.parametrize('bad', ['x' * 101, 'unfinished\u200b', '', '.', None])
def test_bad_concepts_hold_without_truncating_or_dropping_the_frame(bad):
    before = proposal()
    before['creative_casting']['concept']['archetype'] = bad
    with pytest.raises(Error, match='character frame'):
        cast_character_frame.apply(before, {'label': 'Milo'})


def test_one_quality_is_complete_and_does_not_require_a_fabricated_second_one():
    after = cast_character_frame.apply(proposal(qualities=['Reserved']), {'label': 'Milo'})
    assert 'Convey Reserved.' in after['reference_direction']
