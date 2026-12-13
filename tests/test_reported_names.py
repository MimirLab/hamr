import json
import pytest
from audiobook.core import Block, Document, digest
from audiobook.planner import plan

CLAIM = '“My friends call me Kit,” said the courier.'
FACT = 'The courier was known as Kit.'

def prepared(lines, recipe=True, revision=None):
    doc = Document('Reported names', 'text', digest('\n\n'.join(lines).encode()), [Block(str(i), text, {}) for i, text in enumerate(lines)])
    kwargs = {'rule_revision': revision} if revision else {}
    return doc, plan(doc, {'full_cast': recipe}, **kwargs)

@pytest.mark.parametrize('text', [CLAIM, '“Mother calls me Kit,” said the courier.', '“It’s father as calls me Sissy, sir,” returned the young girl in a trembling voice, and with another curtsy.'])
def test_printed_reported_name_survives_without_changing_the_voice(text):
    doc, result = prepared([text])
    rows = result['full_cast'].get('naming_observations', [])
    assert len(rows) == 1
    row = rows[0]
    assert row['status'] == 'provisional'
    assert row['owner'] == result['full_cast']['quotation_fragments'][0]['speaker']
    assert row['claimant'] == row['subject'] == row['owner']
    assert row['edition'] == doc.source_sha256
    assert row['strength'] == 'reported'
    for key in ['statement', 'name', 'reporter']:
        part = row[key]
        assert digest(text[part['start']:part['end']].encode()) == part['visible_sha256']
    assert text[row['name']['start']:row['name']['end']] == row['alias']
    assert all(row['alias'] not in role.get('aliases', []) for role in result['full_cast']['roles'])

@pytest.mark.parametrize('lines,status', [
    ([CLAIM, FACT], 'candidate_to_add_scoped_alias'),
    ([CLAIM, FACT, '“Ready,” said Kit.'], 'candidate_to_link_roles'),
    ([CLAIM, '“Ready,” said Kit.'], 'provisional'),
    ([CLAIM, '“The courier was known as Kit,” said Nolan.'], 'provisional'),
    ([CLAIM, 'The courier was never known as Kit.', FACT], 'conflict'),
    ([CLAIM, '“My friends call me Kit,” said Nolan.', FACT], 'conflict'),
    ([CLAIM, FACT, '***', '“My friends call me Kit,” said Nolan.'], 'candidate_to_add_scoped_alias'),
    ([CLAIM, '***', FACT, '“Ready,” said the courier.'], 'provisional'),
    ([CLAIM, 'The courier wishes she was known as Kit.'], 'provisional'),
])
def test_directional_names_keep_corroboration_and_conflicts_separate(lines, status):
    _, result = prepared(lines)
    assert result['full_cast']['naming_observations'][0]['status'] == status

@pytest.mark.parametrize('text', [
    '“My friends call her Kit,” said the courier.',
    '“My friends never call me Kit,” said the courier.',
    '“If my friends call me Kit, leave,” said the courier.',
    '“My friends call me Kit?” asked the courier.',
    '“She said ‘my friends call me Kit,’” said the courier.',
    'The sign read “My friends call me Kit.”',
    '“My friends call me Kit.”',
])
def test_other_people_denials_questions_and_unowned_words_supply_no_self_name(text):
    assert not prepared([text])[1]['full_cast'].get('naming_observations')

def test_two_named_owners_with_the_same_alias_remain_distinct():
    _, result = prepared([CLAIM, FACT], {'roles': {'first': {'label': 'Kit'}, 'second': {'label': 'Kit'}}})
    row, = result['full_cast']['naming_observations']
    assert row['status'] == 'conflict' and row['alias_roles'] == ['first', 'second']

def test_repeated_self_claim_does_not_become_independent_corroboration():
    _, result = prepared([CLAIM, CLAIM])
    rows = result['full_cast']['naming_observations']
    assert [row['status'] for row in rows] == ['provisional', 'provisional']
    assert rows[0]['target'] != rows[1]['target']

def test_old_replay_and_every_audible_binding_are_preserved():
    lines = [CLAIM, FACT, '“Ready,” said Kit.']
    _, old = prepared(lines, revision='faithful-574')
    _, new = prepared(lines)
    assert 'naming_observations' not in old['full_cast']
    assert [{k:v for k,v in u.items() if k!='source_parts'} for u in new['utterances']] == old['utterances']
    for key in ['roles', 'quotation_fragments', 'dialogue_turns', 'dossiers', 'voice_allocation', 'identity_links']:
        assert new['full_cast'].get(key) == old['full_cast'].get(key)


def test_reader_merge_keeps_the_local_claim_without_a_global_alias():
    lines = [CLAIM, '“I can help,” said Nolan.']
    doc, baseline = prepared(lines, revision='faithful-574')
    roles = {role['label']:role['id'] for role in baseline['full_cast']['roles']}
    policy = {'source_sha256':doc.source_sha256,
              'role_merges':{roles['the courier']:roles['Nolan']}}
    _, current = prepared(lines, policy)
    _, historical = prepared(lines, policy, revision='faithful-574')
    row, = current['full_cast']['naming_observations']
    assert row['owner'] == row['claimant'] == row['subject'] == roles['Nolan']
    assert row['scene'] == baseline['full_cast']['quotation_fragments'][0]['scene']
    assert [{k:v for k,v in u.items() if k!='source_parts'} for u in current['utterances']] == historical['utterances']
    assert current['full_cast']['roles'] == historical['full_cast']['roles']
    assert all('Kit' not in role.get('aliases', []) for role in current['full_cast']['roles'])


@pytest.mark.parametrize('kind', ['manual', 'reviewed', 'authored'])
def test_overridden_claim_cannot_introduce_a_name(kind):
    doc, _ = prepared([CLAIM])
    end = CLAIM.index('”')+1
    config = {'source_sha256':doc.source_sha256, 'roles':{'chosen':{'label':'Reviewed speaker'}}}
    if kind == 'authored':
        doc.blocks[0].locator['speech_owner'] = {'speaker':'chosen'}
    else:
        config['spans'] = [{'block':'0','start':0,'end':end,'speaker':'chosen',
                           'reason':'The reviewed performer','expected_source_sha256':digest(CLAIM[:end].encode()),
                           **({'reviewed':True} if kind=='reviewed' else {})}]
    result = plan(doc, {'full_cast':config})
    assert not result['full_cast'].get('naming_observations')


def request_with_names(lines, padding):
    from audiobook.cast_analysis import Passages, targets
    from audiobook.cast_embodiment import CREATURE_VOICE_FIT
    from audiobook.dialogue_identity import for_rules
    from audiobook.full_cast import Analysis
    from audiobook.planner import RULES

    doc, _ = prepared(lines)
    analysis = Analysis(doc, {}, identity_revision=for_rules(RULES), source_voice_fit=CREATURE_VOICE_FIT)
    pending = list(targets(analysis))
    target = next(row for row in pending if row['parts'][0]['block']=='0')
    messages, schema, requested, roles, source = Passages(analysis).request([target], padding, 8192)
    return analysis, json.loads(messages[-1]['content']), roles


def test_normal_request_retrieves_the_missing_spelling_as_a_claim_not_a_new_voice():
    analysis, payload, roles = request_with_names(['“Who left this here?”', CLAIM, '“I will ask,” said Nolan.'], 1800)
    row, = payload['reported_names']
    assert row['name']=='Kit' and row['status']=='provisional'
    assert analysis.roles[roles[row['speaker']]]['label']=='the courier'
    assert row['statement']==CLAIM[:CLAIM.index('”')+1]
    assert all('Kit' not in role.get('aliases',[]) and role['label']!='Kit' for role in analysis.roles.values())


def test_request_without_the_statement_does_not_get_its_name():
    _, payload, _ = request_with_names(['“Who left this here?”', CLAIM, '“I will ask,” said Nolan.'], 0)
    assert 'reported_names' not in payload


def test_reported_names_do_not_leak_across_scene_boundaries():
    analysis, payload, roles = request_with_names(['“Who left this here?”', CLAIM, '***',
                                                  '“My friends call me Kit,” said Nolan.'], 1800)
    row, = payload['reported_names']
    assert analysis.roles[roles[row['speaker']]]['label']=='the courier'
