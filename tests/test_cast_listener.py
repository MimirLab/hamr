"""A model's listener-effect interpretation cannot change words, speaker or biography."""
from copy import deepcopy
import json

import pytest

from audiobook import cast_listener, full_cast, performance, planner
from audiobook.core import Error, key, loadjson
from audiobook.intake import inspect_source
from test_cast_analysis import local_model


def source(tmp_path, story=None):
    path = tmp_path/'scene.md'
    path.write_text(story or (
        'Mira wanted the children to enjoy the next game.\n\n'
        '“Are you ready?” said Mira.\n\n'
        'The children cheered.\n\n'
        '“Then let us begin!” Mira called.\n\n'
        '# Next morning\n\n'
        '“Are you ready?” asked Ben.\n\n'
        'Ben checked the patient’s bandage.'))
    doc = inspect_source(path)
    analysis = full_cast.Analysis(doc, {})
    return doc, analysis, planner.plan(doc, {'full_cast': {}})


class Model:
    def __init__(self, judgment='supported'):
        self.calls = []
        self.judgment = judgment

    def decide(self, messages, schema, budget, *, cache_prompt=False):
        self.calls.append(json.loads(messages[1]['content']))
        assert budget == 80 and cache_prompt
        assert messages[0]['content'] == cast_listener.PROMPT
        return {'judgment': self.judgment, 'witness': 'speech'}, {'control': True}


def ledger(analysis, judgment='supported'):
    model = Model(judgment)
    saved = {}
    cast_listener.complete(lambda: model, analysis, saved, lambda stage: None)
    return saved, model


def test_complete_turn_context_stops_at_existing_scene_and_keeps_exact_ownership(tmp_path):
    doc, analysis, plan = source(tmp_path)
    before = deepcopy(analysis.discovery)
    targets = list(cast_listener.targets(analysis))
    assert targets
    first = targets[0]
    assert 'children' in '\n'.join(first['context'].values())
    assert 'bandage' not in '\n'.join(first['context'].values())
    assert first['speech'] == '\n'.join(analysis.blocks[p['block']].source[p['start']:p['end']]
                                       for p in first['parts'])
    assert first['source_sha256'] == doc.source_sha256
    assert analysis.discovery == before
    assert all(t['speaker'] != 'narrator' for t in targets)


def test_unknown_or_narrator_turn_never_reaches_the_model(tmp_path):
    _, analysis, _ = source(tmp_path)
    for turn in analysis.discovery['dialogue_turns']:
        turn['speaker'] = None
    result, model = ledger(analysis)
    assert result['complete'] and result['turns'] == {} and model.calls == []


def test_interrupted_effect_leaf_reuses_exact_decisions_without_repeating_work(tmp_path):
    _, analysis, _ = source(tmp_path)
    model = Model()
    saved = {}
    def interrupt(stage):
        if stage == 'after_cast_listener_effect':
            raise RuntimeError('simulated shutdown')
    with pytest.raises(RuntimeError, match='shutdown'):
        cast_listener.complete(lambda: model, analysis, saved, interrupt)
    assert len(saved['turns']) == len(model.calls) == 1
    original = deepcopy(saved['turns'])
    cast_listener.complete(lambda: model, analysis, saved, lambda stage: None)
    assert len(model.calls) == len(list(cast_listener.targets(analysis)))
    assert all(saved['turns'][identifier] == row for identifier, row in original.items())
    cast_listener.complete(lambda: pytest.fail('completed turn repeated'), analysis, saved, lambda stage: None)


@pytest.mark.parametrize('judgment', ['not_established', 'uncertain'])
def test_abstention_preserves_all_performance_requests(tmp_path, judgment):
    _, analysis, plan = source(tmp_path)
    before = deepcopy(plan)
    saved, _ = ledger(analysis, judgment)
    report = cast_listener.project(analysis, plan['utterances'], saved)
    assert report['scored_passages'] == 0
    assert bool(report['unresolved']) == (judgment == 'uncertain')
    assert plan == before


def test_changed_context_or_witness_cannot_reuse_a_supported_cue(tmp_path):
    _, analysis, plan = source(tmp_path)
    saved, _ = ledger(analysis)
    before = deepcopy(plan)
    for result in saved['turns'].values():
        result['source_witnesses'][0]['sha256'] = 'different source'
    assert cast_listener.project(analysis, plan['utterances'], saved)['scored_passages'] == 0
    assert plan == before


def test_effect_compiler_preserves_text_cast_reference_and_authored_instruction(tmp_path):
    doc, analysis, plan = source(tmp_path)
    saved, _ = ledger(analysis)
    before = deepcopy(plan)
    report = cast_listener.project(analysis, plan['utterances'], saved)
    assert report['scored_passages']
    selected = next(u for u in plan['utterances'] if u['cast'].get('listener_effect'))
    selected['performance_candidate'] = {
        'id': 'authored', 'passage_instruction': 'fixed', 'instruction': 'Keep my exact direction.'}
    authored = deepcopy(selected['performance_candidate'])
    registry = loadjson(performance.RULES_FILE)
    cast_listener.compose(plan, doc, registry, set())
    assert selected['performance_candidate'] == authored
    assert any(cast_listener.DIRECTION in u.get('performance_candidate', {}).get('instruction', '')
               for u in plan['utterances'])
    assert [(u['text'], u['cast']['speaker'], u.get('voice'), u['cast']['reading_parts'])
            for u in plan['utterances']] == [
               (u['text'], u['cast']['speaker'], u.get('voice'), u['cast']['reading_parts'])
               for u in before['utterances']]
    assert plan['full_cast']['dossiers'] == before['full_cast']['dossiers']


@pytest.mark.parametrize('reply', [None, {}, {'judgment': 'supported', 'witness': 'not printed'},
                                 {'judgment': 'invent an accent', 'witness': 'speech'}])
def test_malformed_model_reply_is_saved_without_an_effect(tmp_path, reply):
    _, analysis, plan = source(tmp_path)
    class BadModel:
        def decide(self, *args, **kwargs):
            return reply, {}
    saved = {}
    cast_listener.complete(BadModel, analysis, saved, lambda stage: None)
    assert all(row['error'] == 'local_text_reply' for row in saved['turns'].values())
    assert cast_listener.project(analysis, plan['utterances'], saved)['scored_passages'] == 0


def test_runtime_failure_remains_retryable(tmp_path):
    _, analysis, _ = source(tmp_path)
    class LostModel:
        def decide(self, *args, **kwargs):
            raise Error('local_text_runtime', 'process exited')
    saved = {}
    with pytest.raises(Error, match='process exited'):
        cast_listener.complete(LostModel, analysis, saved, lambda stage: None)
    assert not saved['turns'] and not saved.get('complete')


def test_legacy_rules_do_not_apply_new_effect_projection(tmp_path):
    doc, _, _ = source(tmp_path)
    assert planner.plan(doc, {'full_cast': {}}, rule_revision='faithful-548')['full_cast'].get('listener_direction') is None


def test_new_effect_stage_resumes_completed_dossiers_without_rewriting_them(tmp_path, local_model, monkeypatch):
    from audiobook import cast_analysis
    from audiobook.core import Store

    doc, _, _ = source(tmp_path)
    state = Store(tmp_path/'state')
    checkpoint = tmp_path/'cast.json'
    old = cast_analysis.prepare(state, doc, {'full_cast': True}, 'enhanced', checkpoint,
                                rule_revision='faithful-548')
    before = deepcopy(old['full_cast']['analysis'])
    assert before['dossier']['packets'] and before['actors']['complete'] and before['scenes']['complete']
    local_model.clear()
    requests = []
    def judge(runtime, target):
        requests.append(target['turn'])
        return {'judgment': 'supported', 'witness': 'speech', 'source_witnesses': target['parts'],
                'measurement': {'controlled_effect': True}}
    monkeypatch.setattr(cast_listener, 'request', judge)
    new = cast_analysis.prepare(state, doc, {'full_cast': True}, 'enhanced', checkpoint,
                                rule_revision='faithful-549')
    after = new['full_cast']['analysis']
    for field in ('dossier', 'actors', 'scenes', 'identity', 'decisions', 'proposals'):
        assert after[field] == before[field]
    assert requests and after['listener_effects']['complete']
    assert local_model == ['started', 'closed']
    heard = planner.plan(doc, new)
    assert heard['full_cast']['listener_direction']['scored_passages']
    assert any(cast_listener.DIRECTION in u.get('performance_candidate', {}).get('instruction', '')
               for u in heard['utterances'])
    previous = deepcopy(requests)
    assert cast_analysis.prepare(state, doc, {'full_cast': True}, 'enhanced', checkpoint,
                                  rule_revision='faithful-549') == new
    assert requests == previous and local_model == ['started', 'closed']


def test_already_completed_leaf_is_not_marked_complete_during_a_new_partial_pass(tmp_path):
    _, analysis, _ = source(tmp_path)
    saved, model = ledger(analysis)
    missing = next(iter(saved['turns']))
    saved['turns'].pop(missing)
    def interrupt(stage):
        if stage == 'after_cast_listener_effect':
            assert saved['complete'] is False
            raise InterruptedError
    with pytest.raises(InterruptedError):
        cast_listener.complete(lambda: model, analysis, saved, interrupt)
    assert saved['complete'] is False


def test_effect_reaches_pinned_cuda_request_with_the_same_words_and_actor(tmp_path):
    from audiobook import cuda_speech, jobs

    doc, analysis, plan = source(tmp_path)
    saved, _ = ledger(analysis)
    cast_listener.project(analysis, plan['utterances'], saved)
    full_cast.annotate_performance(plan, doc)
    original = deepcopy(plan)
    runtime, package = cuda_speech.official_package()
    backend = {'profile': cuda_speech.PROFILE, 'adapter': cuda_speech.ADAPTER,
               'runtime_revision': runtime['revision'], 'model_sha256': key(package),
               'settings': {'device': 'cuda', 'parallel': 1}}
    voice = {'reference_sha256': 'a'*64, 'transcript': 'A pinned actor reference.'}
    assert performance.bind(plan, backend, voice)
    directed = [u for u in plan['utterances'] if u['cast'].get('listener_effect')]
    assert directed
    for unit in directed:
        words, options = jobs.planned_request({'plan': plan}, unit, voice)
        assert words == unit['text']
        assert options['instruction'].endswith(cast_listener.DIRECTION)
        assert options['cfg_scale'] == 1
    rejected = deepcopy(original)
    performance.bind(rejected, {**backend, 'model_sha256': '0'*64}, voice)
    assert not any(u.get('performance') for u in rejected['utterances'])


def test_effect_composition_is_idempotent(tmp_path):
    doc, analysis, plan = source(tmp_path)
    saved, _ = ledger(analysis)
    cast_listener.project(analysis, plan['utterances'], saved)
    full_cast.annotate_performance(plan, doc)
    before = deepcopy(plan)
    cast_listener.compose(plan, doc, loadjson(performance.RULES_FILE), set())
    assert plan == before
