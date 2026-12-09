from copy import deepcopy
import json

import pytest

from audiobook import cast_character_frame as frames, cast_frame_distillation as distill
from audiobook.core import Error


GOOD = {'character': 'preserved', 'physical': 'preserved', 'acoustics': 'preserved'}
SHORT = 'A warmly mischievous trickster, a living moth swarm behind a porcelain mask.'
IMPRESSION = {'character': 'A warmly mischievous trickster.',
              'physical': 'A living moth swarm behind a porcelain mask.', 'distinctive': True}


def fixture():
    proposal = {'status': 'proposed', 'input_sha256': 'a' * 64,
        'profile': {'age': 'adult', 'placement': 'feminine', 'pitch': 'high', 'accent': 'Indian English'},
        'reference_direction': ('Modern dry close-miked studio. Adult feminine voice, high pitch and bright resonance. '
            'Speak English with an Indian accent. Preserve clear, connected articulation and a warm fine grain. ') * 3,
        'reference_seed_offset': 4, 'reference_guidance': 1,
        'creative_casting': {'status': 'ready', 'concept': {
            'archetype': 'The generously whimsical trickster who invites everyone into her joyful games',
            'essence': 'She meets the world with a warm joke and invites everyone to play.',
            'defining_qualities': ['Warm, irreverent and generously playful toward the people around her',
                                  'Inventive, whimsical, quick to find an unexpected joke in a serious situation']}}}
    role = {'id': 'mira', 'label': 'Mira'}
    facts = {'form': {'statement': 'Mira is a living cloud of moths behind a porcelain mask, with pale wings that overlap in a shifting pattern around a hollow face and narrow eyes.',
        'facet': 'embodiment', 'scope': 'identity', 'basis': 'inference', 'stance': 'inferred'},
        'details': {'statement': 'Her moths drift like a cloak around her shoulders, their silver markings visible between the long folds of a dark robe and the delicate painted edges of her porcelain mask.',
        'facet': 'embodiment', 'scope': 'identity', 'basis': 'inference', 'stance': 'inferred'}}
    frame = frames.compile_frame(proposal['creative_casting'], label=role['label'], durable_facts=facts)
    prepared = distill.material(proposal, role, frame)
    assert prepared['required'] and prepared['state']['available_bytes'] > len(SHORT)
    return proposal, role, facts, prepared


class Model:
    def __init__(self, replies=None):
        self.calls = []
        self.replies = iter(replies) if replies is not None else None

    def decide(self, messages, schema, budget):
        state = json.loads(messages[1]['content'])
        self.calls.append(state)
        reply = next(self.replies) if self.replies is not None else (
            {'direction': SHORT} if 'direction' in schema['properties'] else
            dict(IMPRESSION) if 'distinctive' in schema['properties'] else dict(GOOD))
        return deepcopy(reply), {'method': 'controlled schema fixture'}


def test_distillation_keeps_acoustics_and_raw_inputs_and_reuses_completed_stages():
    proposal, role, facts, prepared = fixture(); before = deepcopy((proposal, facts))
    entry = {}; model = Model(); checkpoints = []
    distill.complete(lambda: model, prepared, entry, checkpoints.append)
    result = frames.apply(proposal, role, durable_facts=facts, distillation=entry)
    assert entry['status'] == 'ready' and len(model.calls) == 3
    assert model.calls[1] == {'direction': SHORT}
    assert model.calls[2]['direction_readback'] == IMPRESSION
    assert result['reference_direction'] == SHORT + ' ' + proposal['reference_direction']
    assert len(result['reference_direction'].encode()) <= 1024
    assert result['reference_character_frame']['uncompressed_instruction'] == prepared['original_frame']['instruction']
    assert (proposal, facts) == before
    for field in ('profile', 'reference_seed_offset', 'reference_guidance', 'creative_casting'):
        assert result[field] == proposal[field]
    assert result['input_sha256'] != proposal['input_sha256']
    saved = deepcopy(entry)
    distill.complete(lambda: pytest.fail('Completed stages regenerated.'), prepared, entry, checkpoints.append)
    assert entry == saved


def test_interruption_after_writing_resumes_the_comparison_only():
    *_, prepared = fixture(); entry = {}; model = Model()
    def interrupt(phase):
        if phase == 'after_cast_frame_direction': raise RuntimeError('Interrupted')
    with pytest.raises(RuntimeError, match='Interrupted'):
        distill.complete(lambda: model, prepared, entry, interrupt)
    assert len(model.calls) == 1 and entry['attempts'][0]['direction'] == SHORT
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    assert len(model.calls) == 3 and 'proposed_direction' in model.calls[-1]
    assert entry['status'] == 'ready'


def test_semantic_loss_is_retained_then_retried_once():
    *_, prepared = fixture(); entry = {}
    bad = {**GOOD, 'character': 'changed'}
    model = Model([{'direction': 'A solemn and rigid rules scholar.'}, IMPRESSION, bad,
                   {'direction': SHORT}, IMPRESSION, GOOD])
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'ready' and entry['accepted_attempt'] == 1
    assert entry['attempts'][0]['review']['character'] == 'changed'
    assert model.calls[3]['earlier_attempts'][0]['review'] == bad


@pytest.mark.parametrize('dimension', ['character', 'physical', 'acoustics'])
def test_repeated_meaning_loss_holds_instead_of_rewriting_the_actor(dimension):
    proposal, role, facts, prepared = fixture(); entry = {}; lost = {**GOOD, dimension: 'changed'}
    model = Model([{'direction': SHORT}, IMPRESSION, lost, {'direction': SHORT}, IMPRESSION, lost])
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    result = frames.apply(proposal, role, durable_facts=facts, distillation=entry)
    assert result['status'] == 'needs_review' and result['reason'] == 'character_frame_distillation'
    assert len(model.calls) == 6 and entry['status'] == 'needs_review'
    distill.complete(lambda: pytest.fail('A held actor retried without changed input.'), prepared, entry, lambda _: None)


def test_multibyte_overflow_never_reaches_the_comparison():
    *_, prepared = fixture(); entry = {}
    text = '界' * min(250, prepared['state']['available_bytes'])
    model = Model([{'direction': text}, {'direction': text}])
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'needs_review' and len(model.calls) == 2
    assert all(row['error'] == 'local_text_reply' for row in entry['attempts'])


@pytest.mark.parametrize('unfinished', [
    'A playful trickster whose warmth dissolves nervousness into',
    'A warm, fine-grained voice, with crisp consonants and',
])
def test_cutoff_direction_is_not_accepted_even_if_a_model_might_approve_its_meaning(unfinished):
    *_, prepared = fixture(); entry = {}
    model = Model([{'direction': unfinished}, {'direction': SHORT}, IMPRESSION, GOOD])
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'ready' and entry['accepted_attempt'] == 1
    assert entry['attempts'][0]['error'] == 'local_text_reply'
    assert len(model.calls) == 4


def test_stale_result_is_not_reused_and_old_result_stays_in_history():
    proposal, role, facts, prepared = fixture(); entry = {}; model = Model()
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    previous = deepcopy(entry)
    proposal['input_sha256'] = 'b' * 64
    changed = distill.material(proposal, role, prepared['original_frame'])
    assert distill.read(changed, entry) is None
    with pytest.raises(Error, match='1024-byte'):
        frames.apply(proposal, role, durable_facts=facts, distillation=entry)
    distill.complete(lambda: model, changed, entry, lambda _: None)
    assert len(model.calls) == 6 and entry['previous'] == [previous]


def test_changed_meaning_rubric_refreshes_an_earlier_hold_and_retains_its_judgments(monkeypatch):
    proposal, role, _, prepared = fixture()
    current_check = distill.CHECK
    with monkeypatch.context() as prior:
        prior.setattr(distill, 'CHECK', 'Earlier character and physical comparison rubric.')
        old = distill.material(proposal, role, prepared['original_frame'])
        unclear = {**GOOD, 'physical': 'unclear'}
        model = Model([{'direction': SHORT}, IMPRESSION, unclear,
                       {'direction': SHORT}, IMPRESSION, unclear])
        entry = {}
        distill.complete(lambda: model, old, entry, lambda _: None)
    assert distill.CHECK == current_check and entry['status'] == 'needs_review'
    previous = deepcopy(entry)
    assert distill.read(prepared, entry) is None
    replacement = Model()
    distill.complete(lambda: replacement, prepared, entry, lambda _: None)
    assert entry['status'] == 'ready' and entry['previous'] == [previous]
    assert len(replacement.calls) == 3
    assert entry['previous'][0]['attempts'][0]['review'] == unclear
    assert distill.read(prepared, entry)['direction'] == SHORT
    distill.complete(lambda: pytest.fail('Revised rubric regenerated completed work.'),
                     prepared, entry, lambda _: None)


def test_corrupt_ready_result_is_a_receipt_error():
    *_, prepared = fixture(); entry = {}; model = Model()
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    entry['attempts'][0]['direction'] = 'An unrelated creature.'
    with pytest.raises(Error, match='saved distilled character'):
        distill.read(prepared, entry)


def test_selected_and_short_actors_do_not_call_a_model_or_change_the_cache():
    proposal, role, facts, prepared = fixture(); entry = {'untouched': True}
    selected = {**role, 'voice': {'name': 'Chosen actor'}}
    assert distill.material(proposal, selected, prepared['original_frame']) is None
    distill.complete(lambda: pytest.fail('Selected actor regenerated.'), None, entry, lambda _: None)
    assert frames.apply(proposal, selected, durable_facts=facts, distillation=entry) == proposal
    proposal['reference_direction'] = 'Dry studio voice. Use Indian English.'
    small = distill.material(proposal, role, frames.compile_frame(proposal['creative_casting'], label='Mira'))
    assert not small['required']
    distill.complete(lambda: pytest.fail('A fitting frame acquired a model.'), small, entry, lambda _: None)
    assert entry == {'untouched': True}


def test_generic_direction_cannot_pass_when_comparison_imports_the_intended_personality():
    *_, prepared = fixture(); entry = {}
    class GenericModel:
        def decide(self, messages, schema, budget):
            fields = schema['properties']
            if 'direction' in fields:
                reply = {'direction': 'An adult woman reading in a neutral, polished voice.'}
            elif 'distinctive' in fields:
                reply = {'character': 'Unspecified.', 'physical': 'Unspecified.', 'distinctive': False}
            else:
                reply = dict(GOOD)
            return reply, {'method': 'replay of generic-direction false approval'}
    distill.complete(lambda: GenericModel(), prepared, entry, lambda _: None)
    assert entry['status'] == 'needs_review'
    assert all(row['review']['character'] == 'changed' for row in entry['attempts'])
    assert all(row['review_observation']['raw_comparison'] == GOOD for row in entry['attempts'])


def test_interruption_after_readback_resumes_only_the_final_comparison():
    *_, prepared = fixture(); entry = {}; model = Model()
    def interrupt(phase):
        if phase == 'after_cast_frame_readback': raise RuntimeError('Interrupted')
    with pytest.raises(RuntimeError, match='Interrupted'):
        distill.complete(lambda: model, prepared, entry, interrupt)
    assert len(model.calls) == 2 and entry['attempts'][0]['readback'] == IMPRESSION
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    assert len(model.calls) == 3 and entry['status'] == 'ready'


def test_all_defining_qualities_reach_the_distillation_input():
    proposal, role, _, prepared = fixture()
    proposal['creative_casting']['concept']['defining_qualities'] += ['Unsentimental courage', 'A generous host']
    revised = distill.material(proposal, role, prepared['original_frame'])
    assert revised['state']['concept']['qualities'] == proposal['creative_casting']['concept']['defining_qualities']
    assert revised['input_sha256'] != prepared['input_sha256']


@pytest.mark.parametrize('bad', [
    {**IMPRESSION, 'distinctive': 'false'}, {**IMPRESSION, 'character': ''},
    {**IMPRESSION, 'physical': 'x' * 241}, {**IMPRESSION, 'extra': True},
])
def test_invalid_readback_is_retained_and_cannot_reach_comparison(bad):
    *_, prepared = fixture(); entry = {}
    model = Model([{'direction': SHORT}, bad, {'direction': SHORT}, bad])
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    assert entry['status'] == 'needs_review' and len(model.calls) == 4
    assert all(row['readback_reply'] == bad and 'review' not in row for row in entry['attempts'])


def test_absent_body_constraint_does_not_become_a_false_hold():
    *_, prepared = fixture(); prepared['state']['physical'] = []
    model = Model([IMPRESSION, {**GOOD, 'physical': 'unclear'}])
    verdict, observed = distill.review(model, prepared, SHORT)
    assert verdict == GOOD and observed['raw_comparison']['physical'] == 'unclear'


def test_saved_readback_is_bound_to_the_ready_result():
    *_, prepared = fixture(); entry = {}; model = Model()
    distill.complete(lambda: model, prepared, entry, lambda _: None)
    entry['attempts'][0]['readback']['character'] = 'A solemn and rigid official.'
    with pytest.raises(Error, match='saved distilled character'):
        distill.read(prepared, entry)
