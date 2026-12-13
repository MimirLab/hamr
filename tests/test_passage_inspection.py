"""A review link must refer to the intended passage of the saved revision."""
import json

import pytest

from audiobook import cli, operator_cli, speech_review
from audiobook.qa import flag
from test_qa_checkpoints import case


def test_show_one_passage_from_review(case, capsys):
    store, jid, *_ = case
    unit = store.get(jid)['plan']['utterances'][0]
    uid = unit['id']
    flag(store, jid, uid, 'Check this script.', kind='planned_reading')
    job = store.get(jid)
    review = speech_review.snapshot(store, job)
    [row] = review['groups'][0]['passages']
    assert f'--passage {uid}' in row['repair'] and '--content' not in row['repair']
    [speech] = [r for r in operator_cli.snapshot(store.root, job)['reviews'] if r['kind']=='speech']
    argv = speech['reading_argv'][1:]
    assert cli.main(argv)==0
    output = capsys.readouterr().out
    assert 'Do not lose this condition' not in output
    data = json.loads(output)
    assert (data['job'], data['revision'], data['utterance'], data['intended']) == (
        jid, job['revision'], uid, unit['text'])
    assert [r['id'] for r in data['source']]==unit['sources']
    assert all('--block '+r['id'] in r['repair'] and '--expect-revision' in r['repair']
               for r in data['source'])
    assert store.get(jid) == job
    job['revision'] += 1
    store.save(job)
    assert cli.main(argv)==2
    assert json.loads(capsys.readouterr().out)['error']['code']=='revision_changed'


def test_passage_lookup_never_falls_back_to_exporting_the_plan(case, capsys):
    store, jid, *_ = case
    args = ['--home', str(store.root), 'show', jid, '--passage', 'u99999', '--json']
    assert cli.main(args)==2
    assert json.loads(capsys.readouterr().out)['error']['code']=='unknown_utterance'
    with pytest.raises(SystemExit):
        cli.parser().parse_args(args+['--content'])


def test_reopening_history_follows_the_verified_occurrence_after_renumbering(case):
    from audiobook.core import key
    from audiobook.qa import accept
    from test_qa_checkpoints import qa

    store, jid, *_ = case
    qa(case, require_review=True)
    original = store.get(jid)['plan']['utterances'][0]['id']
    flag(store, jid, original, 'Check the opening.')
    accept(store, jid, original, 'Listened and approved.')
    job = store.get(jid)
    job['revision'] += 1
    units = job['plan']['utterances']
    unit = units[0]
    assert unit.get('source_parts')
    unit['id'], units[1]['id'] = units[1]['id'], original
    job['plan']['plan_sha256'] = key(units)

    def entry():
        return next(r for r in speech_review.snapshot(store, job)['history'] if r['decision']=='Accepted')

    assert entry()['utterance']==original
    assert entry()['current_utterance']==unit['id']
    assert entry()['current_key']
    assert entry()['can_report_planned_reading']
    acceptance = job['audio_acceptances'][0]
    acceptance['speaker'] = 'other-reader'
    assert not entry()['current_key']
    acceptance['speaker'] = None
    saved_hash = acceptance.pop('reading_sha256')
    assert entry()['current_utterance']==unit['id']
    assert not entry()['can_report_planned_reading']
    acceptance['reading_sha256'] = saved_hash
    units.append(dict(unit,id='u00442'))
    assert not entry()['current_key']
    units.pop()
    unit['seed'] = 765
    assert not entry()['current_key']
