from copy import deepcopy
import json

import pytest

from audiobook import cast_character_frame as frames, cast_vocal_body as body
from audiobook.core import Error


CUE = 'Give the voiced vowels a dry metallic ring and the consonants a light mechanical click.'
DESIGN = {'form': 'nonstandard', 'direction': CUE}
READER = {'audible': True, 'phrases': ['dry metallic ring', 'light mechanical click']}
GOOD = {'character': 'preserved', 'physical': 'preserved', 'acoustics': 'preserved'}


def fixture(*, human=False, form=None, label='Milo', physical=None):
    role = {'id': 'milo', 'label': label}
    proposal = {'status': 'proposed', 'input_sha256': 'a' * 64,
        'reference_direction': 'A dry contemporary studio recording. Adult masculine voice, mid pitch and measured pace. Use Indian English.',
        'profile': {'age': 'adult', 'placement': 'masculine', 'pitch': 'mid', 'pace': 'measured', 'accent': 'Indian English'},
        'reference_seed_offset': 4, 'reference_guidance': 1, 'scene_evidence': ['original-reading'],
        'creative_casting': {'status': 'ready', 'concept': {'archetype': 'The Gentle Inventor',
            'essence': 'He makes a difficult situation feel like a shared puzzle.',
            'defining_qualities': ['Gentle', 'Inventive']}}}
    if form:
        proposal['embodiment'] = {'name': form}
    facts = {'form': {'statement': physical or ('Milo is an ordinary human with brass spectacles.' if human else
                    'Milo is a clockwork salamander with brass lungs and a narrow metal jaw.'),
                    'facet': 'embodiment', 'scope': 'identity', 'basis': 'inference', 'stance': 'inferred'}}
    framed = frames.apply(proposal, role, durable_facts=facts)
    return role, framed, body.material(framed, role)


class Model:
    def __init__(self, replies=None):
        self.calls = []
        self.replies = iter(replies) if replies is not None else None
        self.comparison = None

    def decide(self, messages, schema, limit):
        state = json.loads(messages[1]['content'])
        self.calls.append(state)
        fields = schema['properties']
        if 'verdict' in fields:
            if self.replies is None:
                reply = {'verdict': GOOD[state['axis']]}
            else:
                if self.comparison is None:
                    self.comparison = next(self.replies)
                reply = {'verdict': self.comparison[state['axis']]}
                if state['axis'] == 'acoustics':
                    self.comparison = None
        else:
            reply = next(self.replies) if self.replies is not None else (DESIGN if 'form' in fields else READER)
        return deepcopy(reply), {'method': 'controlled stage fixture'}


def test_addition_preserves_the_person_profile_seed_guidance_and_source():
    role, proposal, prepared = fixture(); before = deepcopy(proposal)
    entry = {}; model = Model()
    body.complete(lambda: model, prepared, entry, lambda _: None)
    result = body.apply(proposal, role, entry)
    assert result['reference_direction'] == proposal['reference_direction'] + ' ' + CUE
    assert result['reference_vocal_body']['form'] == 'nonstandard'
    assert result['reference_vocal_body']['readback'] == READER
    assert result['input_sha256'] != proposal['input_sha256']
    for field in ('profile', 'creative_casting', 'reference_guidance', 'reference_seed_offset',
                  'scene_evidence', 'reference_character_frame'):
        assert result[field] == before[field]
    assert proposal == before and len(model.calls) == 5
    assert model.calls[1] == {'direction': CUE}
    body.complete(lambda: pytest.fail('Completed body regenerated.'), prepared, entry, lambda _: None)
    assert len(model.calls) == 5


@pytest.mark.parametrize('form,label', [('minotaur', 'Milo'), (None, 'the glass serpent')])
def test_selected_form_keeps_source_construction_for_the_body_writer(form, label):
    text = label + ' has an articulated brass jaw.'
    role, proposal, before = fixture(form=form, label=label, physical=text)
    facts = {'jaw': {'statement': text, 'facet': 'embodiment', 'scope': 'identity',
                     'basis': 'narrator_assertion', 'stance': 'asserted'}}
    original = deepcopy(proposal)
    prepared = body.material(proposal, role, durable_facts=facts)
    assert 'brass' not in json.dumps(before['state']['physical'])
    physical = prepared['state']['physical']
    assert physical['form'] == proposal['reference_character_frame']['form']
    assert physical['statements'] == [{'statement': text, 'claims': ['jaw'],
        'observations': [{'scope': 'identity', 'basis': 'narrator_assertion', 'stance': 'asserted'}]}]
    entry = {}; model = Model()
    body.complete(lambda: model, prepared, entry, lambda _: None)
    assert model.calls[0]['physical'] == physical
    result = body.apply(proposal, role, entry, durable_facts=facts)
    assert result['reference_direction'] == proposal['reference_direction'] + ' ' + CUE
    assert result['profile'] == proposal['profile'] and proposal == original
    assert body.apply(proposal, role, entry)['status'] == 'needs_review'


def test_changed_construction_cannot_reuse_a_selected_forms_old_body_direction():
    role, proposal, _ = fixture(form='minotaur')
    fact = {'facet': 'embodiment', 'scope': 'identity', 'basis': 'inference', 'stance': 'inferred'}
    first = {'jaw': {**fact, 'statement': 'Milo has an articulated brass jaw.'}}
    second = {'jaw': {**fact, 'statement': 'Milo has a flexible ceramic jaw.'}}
    prepared = body.material(proposal, role, durable_facts=first)
    entry = {}; model = Model()
    body.complete(lambda: model, prepared, entry, lambda _: None)
    saved = deepcopy(entry)
    assert body.apply(proposal, role, entry, durable_facts=second)['status'] == 'needs_review'
    changed = body.material(proposal, role, durable_facts=second)
    body.complete(lambda: model, changed, entry, lambda _: None)
    assert entry['previous'] == [saved] and len(model.calls) == 10


@pytest.mark.parametrize('changes', [{'scope': 'scene'}, {'stance': 'uncertain'}, {'facet': 'relationship'}])
def test_non_body_or_non_durable_details_leave_the_selected_form_input_unchanged(changes):
    role, proposal, before = fixture(form='minotaur')
    fact = {'statement': 'Milo admires a brass jaw.', 'facet': 'embodiment', 'scope': 'identity',
            'basis': 'narrator_assertion', 'stance': 'asserted', **changes}
    assert body.material(proposal, role, durable_facts={'other': fact}) == before


@pytest.mark.parametrize('phase', ['after_cast_vocal_body_direction', 'after_cast_vocal_body_readback',
                                  'after_cast_vocal_body_character', 'after_cast_vocal_body_physical',
                                  'after_cast_vocal_body_acoustics', 'after_cast_vocal_body_comparison'])
def test_body_stage_resumes_each_decision_without_repeating_it(phase):
    _, _, prepared = fixture(); entry = {}; model = Model()
    def interrupt(current):
        if current == phase: raise InterruptedError
    with pytest.raises(InterruptedError):
        body.complete(lambda: model, prepared, entry, interrupt)
    prior_calls = deepcopy(model.calls)
    body.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'ready' and len(model.calls) == 5
    assert model.calls[:len(prior_calls)] == prior_calls


def test_all_saved_comparisons_can_finish_without_reacquiring_the_model():
    _, _, prepared = fixture(); entry = {}; model = Model()
    def interrupt(phase):
        if phase == 'after_cast_vocal_body_acoustics': raise InterruptedError
    with pytest.raises(InterruptedError):
        body.complete(lambda: model, prepared, entry, interrupt)
    assert set(entry['attempts'][0]['comparisons']) == {'character', 'physical', 'acoustics'}
    assert 'review' not in entry['attempts'][0] and len(model.calls) == 5
    body.complete(lambda: pytest.fail('Saved judgments acquired a model.'), prepared, entry, lambda _: None)
    assert entry['status'] == 'ready' and body.read(prepared, entry)['review'] == GOOD


def test_a_changed_individual_judgment_cannot_reuse_a_ready_body():
    _, _, prepared = fixture(); entry = {}; model = Model()
    body.complete(lambda: model, prepared, entry, lambda _: None)
    entry['attempts'][0]['comparisons']['character']['reply']['verdict'] = 'changed'
    with pytest.raises(Error, match='saved vocal-body direction'):
        body.read(prepared, entry)


def test_ordinary_human_visual_details_do_not_request_an_extra_voice():
    role, proposal, prepared = fixture(human=True)
    model = Model([{'form': 'ordinary_human', 'direction': ''}, GOOD]); entry = {}
    body.complete(lambda: model, prepared, entry, lambda _: None)
    result = body.apply(proposal, role, entry)
    assert result['reference_direction'] == proposal['reference_direction']
    assert result['input_sha256'] == proposal['input_sha256']
    assert result['reference_vocal_body']['form'] == 'ordinary_human'
    assert len(model.calls) == 4


def test_body_label_alone_stays_pending_even_if_the_comparison_approves_it():
    role, proposal, prepared = fixture(); entry = {}
    label = {'form': 'nonstandard', 'direction': 'Speak as a clockwork salamander.'}
    model = Model([label, {'audible': False, 'phrases': []}, GOOD] * 2)
    body.complete(lambda: model, prepared, entry, lambda _: None)
    result = body.apply(proposal, role, entry)
    assert result['status'] == 'needs_review' and result['reason'] == 'vocal_body_preparation'
    assert result['reference_direction'] == proposal['reference_direction']
    assert all(r['review']['physical'] == 'unclear' for r in entry['attempts'])
    assert all(r['review_observation']['raw_comparison'] == GOOD for r in entry['attempts'])
    body.complete(lambda: pytest.fail('Held actor retried.'), prepared, entry, lambda _: None)


@pytest.mark.parametrize('dimension', ['character', 'physical', 'acoustics'])
def test_incompatible_addition_never_replaces_the_original_actor(dimension):
    role, proposal, prepared = fixture(); entry = {}
    bad = {**GOOD, dimension: 'changed'}
    model = Model([DESIGN, READER, bad] * 2)
    body.complete(lambda: model, prepared, entry, lambda _: None)
    result = body.apply(proposal, role, entry)
    assert result['status'] == 'needs_review'
    assert result['reference_direction'] == proposal['reference_direction']
    assert result['profile'] == proposal['profile'] and len(entry['attempts']) == 2
    assert all(row['review'][dimension] == 'changed' for row in entry['attempts'])


def test_readback_cannot_borrow_a_technique_from_the_unchanged_base():
    _, _, prepared = fixture(); entry = {}
    invalid = {'audible': True, 'phrases': ['mid pitch']}
    model = Model([DESIGN, invalid] * 2)
    body.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'needs_review' and len(model.calls) == 4
    assert all(row['reader_reply'] == invalid and row['error'] == 'local_text_reply' for row in entry['attempts'])


@pytest.mark.parametrize('bad', ['Give the vowels a metallic ring while', '界' * 100 + '.'])
def test_incomplete_or_multibyte_oversized_direction_is_retained_and_retried(bad):
    _, _, prepared = fixture(); entry = {}
    model = Model([{'form': 'nonstandard', 'direction': bad}, DESIGN, READER, GOOD])
    body.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'ready' and entry['accepted_attempt'] == 1
    assert entry['attempts'][0]['writer_reply']['direction'] == bad
    assert entry['attempts'][0]['error'] == 'local_text_reply'
    assert len(model.calls) == 6


def test_a_changed_base_or_prompt_keeps_prior_body_decisions_in_history(monkeypatch):
    role, proposal, prepared = fixture(); entry = {}; model = Model()
    body.complete(lambda: model, prepared, entry, lambda _: None)
    previous = deepcopy(entry)
    monkeypatch.setattr(body, 'CHECK', body.CHECK + ' Extra compatibility control.')
    changed = body.material(proposal, role)
    assert body.read(changed, entry) is None
    body.complete(lambda: model, changed, entry, lambda _: None)
    assert entry['previous'] == [previous] and len(model.calls) == 10
    proposal['reference_direction'] += ' Keep a clear vocal core.'
    assert body.apply(proposal, role, entry)['status'] == 'needs_review'


def test_a_changed_saved_addition_is_a_receipt_error():
    _, _, prepared = fixture(); entry = {}
    body.complete(Model, prepared, entry, lambda _: None)
    entry['attempts'][0]['design']['direction'] = 'Use an unrelated voice.'
    with pytest.raises(Error, match='saved vocal-body direction'):
        body.read(prepared, entry)


@pytest.mark.parametrize('skip', ['selected', 'no_physical', 'unready', 'narrator'])
def test_no_model_stage_for_selected_or_ineligible_actors(skip):
    role, proposal, _ = fixture()
    if skip == 'selected': role['voice'] = 'chosen actor'
    elif skip == 'no_physical': proposal['reference_character_frame'].pop('physical_context')
    elif skip == 'unready': proposal['status'] = 'needs_review'
    else: role['id'] = 'narrator'
    assert body.material(proposal, role) is None
    entry = {'keep': True}
    body.complete(lambda: pytest.fail('An ineligible actor acquired the model.'), None, entry, lambda _: None)
    assert entry == {'keep': True} and body.apply(proposal, role, None) == proposal


@pytest.mark.parametrize('form', ['siren', 'orc', 'vampire'])
def test_additive_mode_leaves_personality_choices_open_but_keeps_explicit_vocal_facts(form):
    from audiobook import cast_actor

    role={'id':'mara','label':'Mara','brief':'Use a high-pitched speaking voice.'}
    biography={'claims':[{'id':'form','statement':f'Mara is a {form}.','scope':'identity',
        'facet':'embodiment','basis':'narrator_assertion','stance':'asserted'}],'sections':[]}
    projection,_=cast_actor.project(role,biography)
    fixed=cast_actor.fixed_properties(projection)
    assert cast_actor.body_properties(projection,fixed)
    additive=body.base_projection(projection)
    assert cast_actor.body_properties(additive,fixed)=={}
    assert cast_actor.fixed_properties(additive)==fixed
    assert fixed['pitch']['value']=='high'
    assert additive['body']==projection['body'] and additive['durable_facts']==projection['durable_facts']
