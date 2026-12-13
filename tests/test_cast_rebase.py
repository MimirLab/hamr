"""Reimport maps exact cast occurrences, never just a quotation's wording."""
from copy import deepcopy

import pytest

from audiobook import jobs, performance
from audiobook.core import Error, Store, key, digest, writejson
from audiobook.full_cast import export_assignments


def setup_store(tmp_path):
    store = Store(tmp_path / 'state')
    runtime, models, archives = performance.pinned_backends()
    writejson(store.root / 'settings.json', {'profile': 'cpu-q8', 'runtime_revision': runtime,
        'runtime_platform': 'linux_x86_64', 'runtime_archive_sha256': archives['linux_x86_64'],
        'model_sha256': models['cpu-q8'], 'settings': {'device': 'cpu'}})
    return store


def setup_cast(tmp_path):
    source = tmp_path / 'scene.txt'
    source.write_text('The gate was still.\n\n“Stay close,” Ada whispered, “until the signal.”\n\n'
                      '“Not yet,” Ben whispered.\n\nThey waited together.')
    store = setup_store(tmp_path)
    job = store.get(jobs.create(store, source, voice='cast:james-burke', policy={'full_cast': {}})['job'])
    assert job['plan']['performance']['active'] == 3
    config = export_assignments(job)
    block = next(b for b in job['document']['blocks'] if 'Not yet' in b['source'])
    ben = next(r['id'] for r in job['plan']['full_cast']['roles'] if r['label'] == 'Ben')
    quoted = '“Not yet,”'
    config['spans'] = [{'block': block['id'], 'start': 0, 'end': len(quoted), 'speaker': ben,
        'reason': 'Reviewed exact speaker occurrence.', 'expected_source_sha256': digest(quoted.encode())}]
    jobs.repair(store, job['id'], cast_policy=config)
    revised = store.get(job['id'])
    assert revised['plan']['performance']['active'] == 3  # Speaker edit keeps authored delivery.
    return store, revised


def test_grouping_annotations_do_not_invalidate_exact_delivery_occurrences():
    candidate = {'source': {'parts': [{'block': 'a', 'start': 1, 'end': 4, 'sha256': 'bytes', 'turn': 'old'},
                                      {'block': 'b', 'start': 0, 'end': 7, 'sha256': 'other', 'turn': 'old'}]},
                 'recipe': 'whisper', 'neutral': 'Wait for the signal.'}
    changed = deepcopy(candidate)
    for part in changed['source']['parts']:
        part['turn'] = 'new semantic grouping'
    assert performance.candidate_id('same-book', candidate) == performance.candidate_id('same-book', changed)
    changed['source']['parts'][1]['start'] = 1
    assert performance.candidate_id('same-book', candidate) != performance.candidate_id('same-book', changed)
    fallback = {**candidate, 'candidate': 'old decision'}
    assert performance.rebase({}, {'a': 'x'}, [fallback], 'same-book') == {}
    assert fallback['retired_after_reimport']
    assert fallback['source'] == candidate['source']  # No partial ownership transfer.


def test_legacy_compound_pins_and_fallback_survive_replan(tmp_path):
    store, job = setup_cast(tmp_path)
    acted = [u for u in job['plan']['utterances'] if 'performance' in u]
    pinned, fallback = acted[0], acted[-1]
    for unit in (pinned, fallback):
        candidate = unit['performance_candidate']
        candidate['source'] = {k:v for k,v in candidate['source'].items() if k!='reading_parts'}
        unit['performance']['source'] = candidate['source']
        legacy = key([job['document']['source_sha256'], candidate['source'], candidate['recipe'], candidate['neutral']])
        candidate['id'] = legacy
        unit['performance']['id'] = legacy
    pinned['performance']['instruction'] = 'Preserve this exact committed performance request.'
    job['performance_fallbacks'] = [{**fallback['performance_candidate'],
                                   'candidate': fallback['performance_candidate']['id']}]
    fallback.pop('performance')
    fallback['performance_state'] = 'neutral_fallback'
    store.save(job)
    before = {u['text']: jobs.clip_key(u, job) for u in job['plan']['utterances']}
    jobs.repair(store, job['id'], chapters='all')
    after = store.get(job['id'])
    assert {u['text']: jobs.clip_key(u, after) for u in after['plan']['utterances']} == before
    assert next(u for u in after['plan']['utterances'] if u['text'] == fallback['text'])['performance_state'] == 'neutral_fallback'


def test_reimport_preserves_direction_dependencies_between_exact_occurrences():
    first = {'recipe': 'whisper', 'neutral': 'Keep close.',
             'source': {'block': 'a', 'start': 0, 'end': 11, 'sha256': 'one'}}
    first['id'] = performance.candidate_id('book', first)
    second = {'recipe': 'gentle_entry', 'neutral': 'The road was still.', 'anchor': first['id'],
              'source': {'parts': [{'block': 'b', 'start': 0, 'end': 19, 'sha256': 'two'}]}}
    second['id'] = performance.candidate_id('book', second)
    units = {c['id']: {'performance_candidate': c, 'performance': deepcopy(c)} for c in (first, second)}
    before = deepcopy(units)
    changed = performance.rebase(units, {'a': 'new-a', 'b': 'new-b'}, [], 'book')
    candidates = {u['performance_candidate']['recipe']: u for u in changed.values()}
    anchor = candidates['whisper']['performance_candidate']['id']
    assert anchor != first['id']
    assert candidates['gentle_entry']['performance_candidate']['anchor'] == anchor
    assert candidates['gentle_entry']['performance']['anchor'] == anchor
    assert units == before


def test_reimport_maps_manual_cast_pins_fallbacks_and_retakes_atomically(tmp_path, monkeypatch):
    store, job = setup_cast(tmp_path)
    acted = [u for u in job['plan']['utterances'] if 'performance' in u]
    acted[0]['performance']['instruction'] = 'Preserve this exact committed performance request.'
    store.save(job)
    jobs.repair(store, job['id'], retake=acted[0]['id'])
    job = store.get(job['id'])
    acted = [u for u in job['plan']['utterances'] if 'performance' in u]
    last = acted[-1]
    job['performance_fallbacks'] = [{**last['performance_candidate'], 'candidate': last['performance_candidate']['id']}]
    last.pop('performance')
    last['performance_state'] = 'neutral_fallback'
    store.save(job)
    before = {u['text']: jobs.clip_key(u, job) for u in job['plan']['utterances']}
    policy = deepcopy(job['plan']['policy']['full_cast'])
    fresh = jobs.document(job)
    for block in fresh.blocks:
        block.id += '-new-import'
    monkeypatch.setattr(jobs, 'cached_inspect', lambda *a: deepcopy(fresh))
    jobs.repair(store, job['id'], reimport=True)
    after = store.get(job['id'])
    assert {u['text']: jobs.clip_key(u, after) for u in after['plan']['utterances']} == before
    expected = {**policy, 'spans': [{**s, 'block': s['block'] + '-new-import'} for s in policy['spans']]}
    assert after['plan']['policy']['full_cast'] == expected
    for unit in after['plan']['utterances']:
        if 'performance' in unit:
            assert all(p['block'].endswith('-new-import') for p in unit['performance']['source']['parts'])
            assert unit['performance']['source'] == unit['performance_candidate']['source']
    assert after['performance_fallbacks'][0]['source']['parts'][0]['block'].endswith('-new-import')
    assert next(u for u in after['plan']['utterances'] if u['text'] == last['text'])['performance_state'] == 'neutral_fallback'
    # A changed imported source cannot inherit a manual speaker decision.
    persisted = store.db.execute('select payload from jobs where id=?', (job['id'],)).fetchone()[0]
    plan_bytes = (store.path(after) / 'plan.json').read_bytes()
    fresh.blocks[2].source = 'Different quoted words.'
    with pytest.raises(Error, match='unique matching source'):
        jobs.repair(store, job['id'], reimport=True)
    assert store.db.execute('select payload from jobs where id=?', (job['id'],)).fetchone()[0] == persisted
    assert (store.path(after) / 'plan.json').read_bytes() == plan_bytes


def test_manual_cast_can_be_replaced_explicitly_during_reimport(tmp_path, monkeypatch):
    store, job = setup_cast(tmp_path)
    fresh = jobs.document(job)
    fresh.blocks[2].source = 'A narrator sentence replaces the old quote.'
    fresh.blocks[2].id += '-changed'
    monkeypatch.setattr(jobs, 'cached_inspect', lambda *a: deepcopy(fresh))
    jobs.repair(store, job['id'], reimport=True, cast_policy={'roles': export_assignments(job)['roles']})
    after = store.get(job['id'])
    assert 'spans' not in after['plan']['policy']['full_cast']
    assert any('replaces the old quote' in u['text'] for u in after['plan']['utterances'])


def test_reimport_keeps_a_displayed_voice_bound_to_exact_source(tmp_path, monkeypatch):
    source = tmp_path/'gate.txt'
    source.write_text('Vault unlocked.\n\n“After you,” said Ben.',encoding='utf-8')
    store = setup_store(tmp_path)
    job = store.get(jobs.create(store,source,voice='cast:james-burke',policy={'full_cast':{}})['job'])
    config = export_assignments(job)
    notice = job['document']['blocks'][0]
    span = {'block':notice['id'],'start':0,'end':len(notice['source']),
            'expected_source_sha256':digest(notice['source'].encode()),'reason':'Printed vault notice.'}
    config['roles']['system'] = {'label':'System','voice':'cast:hal-9000','displayed_spans':[span]}
    jobs.repair(store,job['id'],cast_policy=config)
    saved = store.get(job['id'])
    remapped = jobs.document(saved)
    remapped.blocks[0].id = 'reimported-notice'
    monkeypatch.setattr(jobs,'cached_inspect',lambda *args: deepcopy(remapped))
    jobs.repair(store,job['id'],reimport=True)
    after = store.get(job['id'])
    assert export_assignments(after)['roles']['system']['displayed_spans']==[{**span,'block':'reimported-notice'}]
    unit, = (unit for unit in after['plan']['utterances'] if unit['cast']['kind']=='displayed_speech')
    assert unit['text']==notice['source']
    assert unit['cast']['speaker']=='system'
    assert after['cast_voices']['system']['character']=='hal-9000'


@pytest.mark.parametrize('legacy',[False,True])
def test_retaking_one_repeated_dialogue_chunk_keeps_the_other_requests(tmp_path, monkeypatch, legacy):
    from collections import Counter

    source = tmp_path / 'repeat.txt'
    source.write_text('“' + ' '.join(['Wait by the gate.'] * 180) + '” Ada whispered.')
    store = setup_store(tmp_path)
    job = store.get(jobs.create(store,source,voice='cast:james-burke',policy={'full_cast':{}})['job'])
    units = job['plan']['utterances']
    acted = [u for u in units if 'performance' in u]
    text, count = Counter(u['text'] for u in acted).most_common(1)[0]
    assert count >= 3
    repeated = [u for u in acted if u['text']==text]
    target, fallback, sibling = repeated[:3]
    assert len({u['performance_candidate']['id'] for u in repeated}) == len(repeated)
    assert len({jobs.take_selection(u) for u in repeated}) == len(repeated)
    assert len({jobs.clip_key(u,job) for u in repeated}) == 1
    block = job['document']['blocks'][0]['id']
    compiled = next(row['spoken'] for row in job['plan']['decisions'] if row['block']==block)
    for u in acted:
        part, = u['cast']['reading_parts']
        assert part['block'] == block and compiled[part['start']:part['end']] == u['text']
    if legacy:
        for u in units:
            u.pop('source_parts',None)
            u['cast'].pop('reading_parts')
            if 'performance_candidate' in u:
                for field in ('performance_candidate','performance'):
                    u[field]['source'].pop('reading_parts')
                    u[field]['id'] = performance.candidate_id(job['document']['source_sha256'],u[field])
        # A genuine old retake applied to every identical request. Preserve its
        # existing audio when the user explicitly asks to retake one occurrence.
        job['retakes'] = {jobs.take_selection(target):43}
        for u in repeated:
            u['seed'] = 43
    else:
        fallback.pop('performance')
        fallback['performance_state'] = 'neutral_fallback'
        c = fallback['performance_candidate']
        job['performance_fallbacks'] = [{**c,'candidate':c['id']}]
    store.save(job)
    before = [jobs.clip_key(u,job) for u in units]
    jobs.repair(store,job['id'],retake=target['id'],expect_revision=1)
    revised = store.get(job['id'])
    after = [jobs.clip_key(u,revised) for u in revised['plan']['utterances']]
    assert {u['id'] for u,a,b in zip(units,before,after,strict=True) if a!=b} == {target['id']}
    assert revised['plan']['utterances'][units.index(sibling)]['performance_state']=='automatic'
    fresh = jobs.document(revised)
    fresh.blocks[0].id += '-new-import'
    monkeypatch.setattr(jobs,'cached_inspect',lambda *args: deepcopy(fresh))
    jobs.repair(store,job['id'],reimport=True,expect_revision=2)
    reimported = store.get(job['id'])
    assert [jobs.clip_key(u,reimported) for u in reimported['plan']['utterances']] == after
    assert all(p['block'].endswith('-new-import') for u in reimported['plan']['utterances'] for p in u['cast']['reading_parts'])


@pytest.mark.parametrize('cast',[True,False])
def test_rule_upgrade_keeps_existing_seed_on_the_same_unchanged_source(tmp_path,cast):
    from audiobook import planner

    store = setup_store(tmp_path)
    source = tmp_path/'edition.txt'
    source.write_text('“All done,” said Mira. “All done,” said Dawn.' if cast else 'The old mill.')
    policy = {'full_cast':{}} if cast else {}
    job = store.get(jobs.create(store,source,voice='cast:james-burke',policy=policy)['job'])
    job['plan'] = planner.plan(jobs.document(job),policy,rule_revision='faithful-585')
    old = job['plan']['utterances'][2 if cast else 0]
    assert 'source_parts' not in old
    old['seed'] = 44
    job['retakes'] = {jobs.take_selection(old):44}
    store.save(job)
    jobs.repair(store,job['id'],upgrade_rules=True)
    updated = store.get(job['id'])
    retained, = [u for u in updated['plan']['utterances'] if u.get('seed')==44]
    assert retained['id']==old['id'] and retained['source_parts']
    assert jobs.take_selection(retained) in updated['retakes']
