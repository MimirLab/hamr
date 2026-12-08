from copy import deepcopy
import json

import pytest

from audiobook import cast_vocal_body as body, cast_vocal_techniques as techniques
from audiobook.core import Error, key
from test_cast_vocal_body import fixture as ordinary_fixture, GOOD


def fixture(**kwargs):
    role, proposal, _ = ordinary_fixture(**kwargs)
    return role, proposal, body.material(proposal, role, strategy='techniques')


class Model:
    def __init__(self, form='nonstandard', selected=None, verdicts=None):
        self.form = form
        self.selected = selected if selected is not None else {
            'techniques': ['metallic_ring', 'mechanical_consonants'], 'needs_research': False}
        self.verdicts = verdicts or GOOD
        self.calls = []

    def decide(self, messages, schema, limit):
        payload = json.loads(messages[1]['content'])
        self.calls.append({'state': payload, 'schema': deepcopy(schema), 'limit': limit})
        fields = set(schema['properties'])
        if fields == {'form'}:
            reply = {'form': self.form}
        elif fields == {'techniques', 'needs_research'}:
            reply = self.selected
        elif fields == {'audible', 'phrases'}:
            reply = {'audible': True, 'phrases': [payload['direction']]}
        elif fields == {'verdict'}:
            reply = {'verdict': self.verdicts[payload['axis']]}
        else:
            raise AssertionError(fields)
        return deepcopy(reply), {'method': 'typed technique fixture'}


def test_body_uses_only_catalogue_sentences_and_preserves_actor_fields():
    role, proposal, prepared = fixture(); original = deepcopy(proposal)
    model = Model(); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    expected = ' '.join(techniques.CATALOGUE[k] for k in model.selected['techniques'])
    result = body.apply(proposal, role, entry, strategy='techniques')
    assert result['reference_direction'] == proposal['reference_direction'] + ' ' + expected
    assert result['reference_vocal_body']['technique_plan']['techniques'] == model.selected['techniques']
    for field in ('profile', 'creative_casting', 'reference_guidance', 'reference_seed_offset',
                  'scene_evidence', 'reference_character_frame'):
        assert result[field] == original[field]
    assert proposal == original and len(model.calls) == 6
    assert model.calls[0]['state'] == {'physical': prepared['state']['physical']}
    assert set(model.calls[1]['schema']['properties']) == {'techniques', 'needs_research'}
    assert 'base_direction' in model.calls[1]['state']
    assert len(entry['attempts']) == 1


@pytest.mark.parametrize('phase', [
    'after_cast_vocal_body_classification', 'after_cast_vocal_body_selection',
    'after_cast_vocal_body_compilation', 'after_cast_vocal_body_direction',
    'after_cast_vocal_body_readback', 'after_cast_vocal_body_character',
    'after_cast_vocal_body_physical', 'after_cast_vocal_body_acoustics',
    'after_cast_vocal_body_comparison'])
def test_each_typed_decision_resumes_without_regeneration(phase):
    _, _, prepared = fixture(); entry = {}; model = Model()
    def interrupt(current):
        if current == phase:
            raise InterruptedError
    with pytest.raises(InterruptedError):
        body.complete(lambda: model, prepared, entry, interrupt)
    before = deepcopy(model.calls)
    body.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'ready' and len(model.calls) == 6
    assert model.calls[:len(before)] == before
    body.complete(lambda: pytest.fail('Completed typed result acquired a model.'), prepared, entry, lambda _: None)


def test_saved_typed_comparisons_finish_without_any_model():
    _, _, prepared = fixture(); entry = {}; model = Model()
    def interrupt(phase):
        if phase == 'after_cast_vocal_body_acoustics':
            raise InterruptedError
    with pytest.raises(InterruptedError):
        body.complete(lambda: model, prepared, entry, interrupt)
    body.complete(lambda: pytest.fail('Saved comparisons acquired a model.'), prepared, entry, lambda _: None)
    assert entry['status'] == 'ready' and len(model.calls) == 6


def test_ordinary_human_routes_without_a_technique_or_new_direction():
    role, proposal, prepared = fixture(human=True); model = Model(form='ordinary_human'); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    result = body.apply(proposal, role, entry, strategy='techniques')
    assert result['input_sha256'] == proposal['input_sha256']
    assert result['reference_direction'] == proposal['reference_direction']
    assert result['reference_vocal_body']['technique_plan']['techniques'] == []
    assert len(model.calls) == 4


@pytest.mark.parametrize('form,selected,reason', [
    ('unclear', None, 'body_form_unclear'),
    ('nonstandard', {'techniques': [], 'needs_research': True}, 'vocal_technique_coverage'),
])
def test_unexpressed_form_is_a_durable_research_hold(form, selected, reason):
    role, proposal, prepared = fixture()
    model = Model(form=form, selected=selected); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    result = body.apply(proposal, role, entry, strategy='techniques')
    assert result['status'] == 'needs_review'
    assert result['reference_direction'] == proposal['reference_direction']
    assert result['vocal_body_review']['technique_plan']['reason'] == reason
    assert not any('axis' in c['state'] or 'direction' in c['state'] for c in model.calls)
    assert len(entry['attempts']) == 1
    body.complete(lambda: pytest.fail('Research hold regenerated.'), prepared, entry, lambda _: None)


def test_too_small_instruction_budget_holds_before_technique_selection():
    role, proposal, prepared = fixture(); prepared = deepcopy(prepared)
    prepared['state']['available_bytes'] = 5
    model = Model(); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'needs_review' and len(model.calls) == 1
    assert entry['research_request']['reason'] == 'vocal_technique_budget'


@pytest.mark.parametrize('selected', [
    {'techniques': ['British accent'], 'needs_research': False},
    {'techniques': ['metallic_ring', 'metallic_ring'], 'needs_research': False},
    {'techniques': [], 'needs_research': False},
    {'techniques': ['metallic_ring'], 'needs_research': True},
    {'techniques': ['metallic_ring'], 'needs_research': False, 'direction': 'Use another accent.'},
])
def test_invalid_selection_never_reaches_a_breeze_direction(selected):
    role, proposal, prepared = fixture(); model = Model(selected=selected); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    result = body.apply(proposal, role, entry, strategy='techniques')
    assert result['status'] == 'needs_review' and result['reference_direction'] == proposal['reference_direction']
    assert all(a['error'] == 'local_text_reply' for a in entry['attempts'])
    assert all('design' not in a for a in entry['attempts'])


def test_selected_sentences_are_never_truncated_to_the_budget():
    _, _, prepared = fixture(); prepared = deepcopy(prepared)
    prepared['state']['available_bytes'] = max(len(techniques.CATALOGUE[k]) for k in Model().selected['techniques'])
    model = Model(); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'needs_review'
    assert all('design' not in a for a in entry['attempts'])
    assert all(a['selection_reply'] == model.selected for a in entry['attempts'])


@pytest.mark.parametrize('field', ['classification_reply', 'selection_reply', 'technique_plan', 'design'])
def test_changed_saved_selection_or_compilation_is_a_receipt_error(field):
    _, _, prepared = fixture(); model = Model(); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    attempt = entry['attempts'][0]
    if field == 'classification_reply':
        attempt[field]['form'] = 'ordinary_human'
    elif field == 'selection_reply':
        attempt[field]['techniques'] = ['glass_shimmer']
    elif field == 'technique_plan':
        attempt[field]['direction'] = 'Use another voice.'
    else:
        attempt[field]['direction'] = 'Use another voice.'
    with pytest.raises(Error, match='saved vocal-body direction'):
        body.read(prepared, entry)


def test_changed_research_request_cannot_be_silently_accepted():
    _, _, prepared = fixture(); model = Model(form='unclear'); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    entry['research_request'] = {**entry['research_request'], 'reason': 'different'}
    with pytest.raises(Error, match='research request'):
        body.read(prepared, entry)


def test_catalogue_revision_invalidates_only_the_typed_body_generation(monkeypatch):
    role, proposal, prepared = fixture(); model = Model(); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    saved = deepcopy(entry)
    prose_before = body.recipe()
    monkeypatch.setitem(techniques.CATALOGUE, 'metallic_ring', 'Give voiced vowels a fine metallic ring.')
    current = body.material(proposal, role, strategy='techniques')
    assert current['input_sha256'] != prepared['input_sha256'] and body.recipe() == prose_before
    assert body.read(current, entry) is None
    body.complete(lambda: model, current, entry, lambda _: None)
    assert entry['previous'] == [saved] and entry['status'] == 'ready'
    assert proposal['reference_direction'] == prepared['state']['base_direction']


def test_explicit_strategy_switch_retains_the_earlier_result():
    role, proposal, prepared = fixture(); model = Model(); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    saved = deepcopy(entry)
    from test_cast_vocal_body import Model as ProseModel
    prose = body.material(proposal, role)
    body.complete(lambda: ProseModel(), prose, entry, lambda _: None)
    assert entry['previous'] == [saved] and 'strategy' not in body.read(prose, entry)['recipe']
    assert body.apply(proposal, role, entry, strategy='techniques')['status'] == 'needs_review'


def test_prose_recipe_retains_its_original_digest():
    assert body.recipe() == {'revision': body.REVISION,
        'prompt_sha256': key([body.BASE_GUIDANCE, body.WRITE, body.READBACK, body.CHECK, body.CHECKS]),
        'conditioning_bytes': 1024, 'attempts': 2}


def test_unsupported_strategy_does_not_change_actor_intent_or_load_a_model():
    from audiobook import cast_actor

    ledger = {'revision': cast_actor.REVISION, 'profiles': {}}
    before = deepcopy(ledger)
    with pytest.raises(Error, match='strategy is unsupported'):
        cast_actor.complete(lambda: pytest.fail('Unsupported strategy acquired model.'), [], object(),
                            ledger, lambda _: None, creative_casting=True, vocal_body_strategy='unknown')
    assert ledger == before


def test_unknown_saved_strategy_cannot_silently_fall_back_to_prose():
    ledger = {'reference_vocal_body_revision': 1, 'reference_vocal_body_strategy': 'unknown'}
    with pytest.raises(Error, match='strategy is unsupported'):
        body.current(ledger)
