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
    tender = proposal('The Inventor', ['Curious', 'Precise', 'Tender', 'Patient'])
    reckless = proposal('The Inventor', ['Curious', 'Precise', 'Reckless', 'Boastful'])
    tender['creative_casting']['concept']['essence'] = 'He helps frightened friends feel safe.'
    reckless['creative_casting']['concept']['essence'] = 'He turns every danger into a personal spectacle.'
    assert tender['profile'] == reckless['profile']
    a = cast_character_frame.apply(tender, {'label': 'Milo'})
    b = cast_character_frame.apply(reckless, {'label': 'Milo'})
    assert a['reference_direction'] != b['reference_direction']
    assert 'frightened friends feel safe' in a['reference_direction']
    assert 'Tender' in a['reference_direction'] and 'Patient' in a['reference_direction']
    assert 'personal spectacle' in b['reference_direction']
    assert 'Reckless' in b['reference_direction'] and 'Boastful' in b['reference_direction']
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


def test_complete_concept_uses_the_final_request_budget():
    before = proposal('A warm inventor who welcomes everyone into a difficult shared problem', [
        'Patient with frightened companions and generous with the time needed to understand each other',
        'Curious about unexpected answers and delighted when an unlikely experiment finally works',
        'Tender toward people who feel excluded and alert to a quiet request for reassurance',
        'Playfully inventive without making every conversation feel like a technical lecture'])
    before['creative_casting']['concept']['essence'] = (
        'He meets the world with patient warmth, turning a difficult shared problem into an invitation '
        'for frightened or excluded people to discover that they can contribute, while his own curiosity '
        'keeps the atmosphere lively and open to surprise.')
    result = cast_character_frame.apply(before, {'label': 'Milo'})
    concept = before['creative_casting']['concept']
    assert concept['essence'] in result['reference_direction']
    assert all(quality in result['reference_direction'] for quality in concept['defining_qualities'])
    assert result['reference_direction'].endswith(before['reference_direction'])


def body_fact(statement, **changes):
    return {'statement': statement, 'scope': 'identity', 'basis': 'inference',
            'stance': 'inferred', 'facet': 'embodiment', **changes}


def test_open_body_is_an_independent_dimension_with_complete_claim_binding():
    before = proposal('The Gentle Jester', ['Playful', 'Tender'])
    facts = {'form': body_fact('Milo is a porcelain-and-mist colossus.')}
    original = deepcopy((before, facts))
    result = cast_character_frame.apply(before, {'label': 'Milo'}, durable_facts=facts)
    assert 'Milo is a porcelain-and-mist colossus.' in result['reference_direction']
    assert 'The Gentle Jester' in result['reference_direction'] and 'Playful and Tender' in result['reference_direction']
    assert result['reference_character_frame']['physical_context']['statements'] == [{
        'statement': facts['form']['statement'], 'claims': ['form'],
        'observations': [{'scope': 'identity', 'basis': 'inference', 'stance': 'inferred'}]}]
    assert result['reference_direction'].endswith(before['reference_direction'])
    for field in ('profile', 'creative_casting', 'reference_guidance', 'reference_seed_offset', 'scene_evidence'):
        assert result[field] == before[field]
    assert (before, facts) == original


def test_maximum_claim_length_is_carried_whole():
    text = 'Milo is a luminous being with ' + 'x' * 229 + '.'
    assert len(text) == 260
    result = cast_character_frame.apply(proposal(), {'label': 'Milo'}, durable_facts={'form': body_fact(text)})
    assert text in result['reference_direction']
    assert result['reference_character_frame']['physical_context']['omitted_claims'] == []


@pytest.mark.parametrize('ending', ['.', '!', '?', '…', '...'])
def test_complete_statement_punctuation_is_preserved(ending):
    text = 'Milo is a creature of ink and memory' + ending
    result = cast_character_frame.apply(proposal(), {'label': 'Milo'}, durable_facts={'form': body_fact(text)})
    assert result['reference_character_frame']['physical_context']['statements'][0]['statement'] == text


@pytest.mark.parametrize('statement', ['x' * 261, 'A glass body\u200b.'])
def test_malformed_body_text_holds_instead_of_being_silently_cut(statement):
    with pytest.raises(Error, match='character frame'):
        cast_character_frame.apply(proposal(), {'label': 'Milo'}, durable_facts={'form': body_fact(statement)})


def test_whole_form_leads_cosmetic_details_with_bounded_selection_visible():
    facts = {'eyes': body_fact('Milo has silver eyes.'), 'hair': body_fact('Milo has blue hair.'),
             'skin': body_fact('Milo has emerald skin.'),
             'form': body_fact('Milo is a living cloud of moths inside a porcelain mask.')}
    result = cast_character_frame.apply(proposal(), {'label': 'Milo'}, durable_facts=facts)
    physical = result['reference_character_frame']['physical_context']
    assert physical['statements'][0]['claims'] == ['form']
    assert physical['statements'][1]['claims'] == ['eyes']
    assert physical['omitted_claims'] == ['hair', 'skin']
    assert facts['form']['statement'] in result['reference_direction']


def test_repeated_body_statements_do_not_displace_distinct_features():
    facts = {'form': body_fact('Milo is a clockwork salamander.'),
             'repeat': body_fact('Milo is a clockwork salamander.', basis='self_report', stance='claimed'),
             'lungs': body_fact('His lungs are brass bellows.')}
    result = cast_character_frame.apply(proposal(), {'label': 'Milo'}, durable_facts=facts)
    physical = result['reference_character_frame']['physical_context']
    assert physical['statements'][0]['claims'] == ['form', 'repeat']
    assert len(physical['statements'][0]['observations']) == 2
    assert result['reference_direction'].count('Milo is a clockwork salamander.') == 1
    assert 'His lungs are brass bellows.' in result['reference_direction']


@pytest.mark.parametrize('changes', [
    {'stance': 'denied'}, {'stance': 'hypothetical'}, {'scope': 'temporary_state'},
    {'scope': 'narrative_phase'}, {'facet': 'knowledge'}, {'facet': 'capability'},
])
def test_other_character_material_cannot_silently_become_a_permanent_body(changes):
    before = proposal()
    role = {'label': 'Milo'}
    legacy = cast_character_frame.apply(before, role)
    after = cast_character_frame.apply(before, role, durable_facts={
        'other': body_fact('Milo studies the anatomy of a crystalline mantis.', **changes)})
    assert after == legacy


@pytest.mark.parametrize('selected_form', ['established', 'descriptive'])
def test_existing_form_route_keeps_its_exact_instruction_and_binding(selected_form):
    before = proposal()
    role = {'label': 'Milo' if selected_form == 'established' else 'the cat-boy'}
    if selected_form == 'established':
        before['embodiment'] = {'name': 'minotaur', 'sources': ['selected-series-body']}
    legacy = cast_character_frame.apply(before, role)
    assert cast_character_frame.apply(before, role, durable_facts={
        'old': body_fact('Milo is a crystalline mantis.')}) == legacy


def test_changed_open_body_changes_the_reference_binding():
    before = proposal()
    role = {'label': 'Milo'}
    first = cast_character_frame.apply(before, role, durable_facts={
        'form': body_fact('Milo is a crystalline mantis.')})
    second = cast_character_frame.apply(before, role, durable_facts={
        'form': body_fact('Milo is a clockwork salamander.')})
    assert first['input_sha256'] != second['input_sha256']
    assert first['reference_character_frame']['recipe_sha256'] == second['reference_character_frame']['recipe_sha256']


@pytest.mark.parametrize('kind', ['selected', 'no_creative', 'needs_review'])
def test_physical_context_cannot_enable_recasting_a_pinned_or_unready_actor(kind):
    before = proposal()
    role = {'label': 'Milo'}
    if kind == 'selected':
        role['voice'] = {'name': 'Chosen actor'}
    elif kind == 'no_creative':
        before.pop('creative_casting')
    else:
        before['creative_casting']['status'] = 'needs_review'
    assert cast_character_frame.apply(before, role, durable_facts={
        'form': body_fact('Milo is a crystalline mantis.')}) == before


@pytest.mark.parametrize('body', ['x' * 250, '界' * 250])
def test_complete_reference_instruction_uses_the_backend_byte_guard(body):
    before = proposal('a' * 100, ['b' * 100, 'c' * 100])
    before['reference_direction'] = 'A dry contemporary studio voice. ' * 19
    facts = {'body': body_fact(body)}
    original = deepcopy((before, facts))
    with pytest.raises(Error, match='1024-byte'):
        cast_character_frame.apply(before, {'label': 'Milo'}, durable_facts=facts)
    assert (before, facts) == original


def test_complete_reference_instruction_accepts_exact_byte_limit():
    before = proposal()
    prefix = cast_character_frame.compile_frame(before['creative_casting'])['instruction'] + ' '
    before['reference_direction'] = 'x' * (1024 - len(prefix.encode('utf-8')))
    result = cast_character_frame.apply(before, {'label': 'Milo'})
    assert len(result['reference_direction'].encode('utf-8')) == 1024
    before['reference_direction'] += 'x'
    with pytest.raises(Error, match='1024-byte'):
        cast_character_frame.apply(before, {'label': 'Milo'})
