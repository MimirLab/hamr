"""Linked source material reaches casting without changing the local reading."""
import copy
import json

import pytest

from audiobook import cast_actor, cast_analysis, cast_claims, cast_evidence, cast_imagination, cast_persona
from audiobook import cast_series, planner, volume_cast, volume_dossier, volumes
from audiobook.cli import main
from audiobook.core import Error, Store, key, writejson
from audiobook.dialogue_identity import for_rules
from audiobook.full_cast import Analysis


def prepared(tmp_path, local_accent=''):
    first, second = (tmp_path / name for name in ('first.txt', 'second.txt'))
    first.write_text('“Good evening,” said Keiko Hashimoto. She had a slight Spanish accent.\n\n'
                     '“Wait here,” said Nadia Morozova.')
    second.write_text('“Welcome back,” said Keiko Hashimoto.' + local_accent + '\n\n'
                      '“I can help,” said Nadia Morozova.')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The embassy', [first, second])
    documents, members = [], []
    for volume, document in volumes.documents(store, series):
        documents.append(document)
        plan = planner.plan(document, {'full_cast': {}})
        graph = Analysis(document, {}, identity_revision=for_rules(planner.RULES),
                         source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
        # Ordinary exact-property retention, without invented model claims.
        packets = list(cast_evidence.packets(graph, 4096, role_evidence_revision=65))
        accepted = cast_claims.accepted(packets, {'packets': {}})
        biographies = dict(cast_persona.biographies(accepted, {'persona_revision':cast_persona.REVISION,'personas':{}}))
        for role, biography in biographies.items():
            plan['full_cast']['dossiers'][role]['biography'] = biography
        path = volume_cast.record_path(store, series, volume, 'code')
        writejson(path, volume_cast.cast_record(volume, 'code', plan))
        role, = [row for row in plan['full_cast']['roles'] if row['label'] == 'Keiko Hashimoto']
        members.append(f'{volume["number"]}:{role["id"]}')
    witness = documents[0].blocks[0]
    identity = volume_dossier.link(store, series, 'code', members,
                                   [f'1:{witness.id}:0:{len(witness.source)}'])
    return store, series, documents, members, identity


def test_all_confirmed_background_reaches_linked_actor_with_source_and_no_speaker_changes(tmp_path, capsys):
    store, series, documents, members, identity = prepared(tmp_path)
    assert main(['--home',str(store.root),'series','cast-file',series['id'],'2','--cast-analysis','code']) == 0
    recipe = json.loads(capsys.readouterr().out)
    target = members[1].partition(':')[2]
    assert set(recipe['series_background']) == {target}
    card, = recipe['series_background'][target]
    assert card['link'] == identity['id'] and card['appearance'] == members[0]
    assert card['source_sha256'] == documents[0].source_sha256
    assert cast_analysis.mode(store, {'full_cast':recipe}) == 'enhanced'
    baseline = {'source_sha256':documents[1].source_sha256,
                'roles':{'narrator':'cast:brock'}, 'spans':[], 'review_notes':'Keep the approved cast.'}
    carried = cast_series.carry(store, documents[1].source_sha256, baseline, recipe, None)
    assert {k:v for k,v in carried.items() if k != 'series_background'} == baseline
    assert carried['series_background'] == recipe['series_background']
    graph = Analysis(documents[1], recipe, identity_revision=for_rules(planner.RULES),
                     source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    before = planner.plan(documents[1], {'full_cast':{}})
    after = planner.plan(documents[1], {'full_cast':recipe})
    assert after['utterances'] == before['utterances']
    assert graph.source_pronunciation == {}  # Foreign evidence does not become local source attribution.
    biographies = cast_actor.voice_biographies(graph, {})
    claim, = [c for c in biographies[target]['claims'] if c.get('source_observation',{}).get('accent')]
    assert claim['role'] == target and claim['observed_volume'] == 1
    assert claim['witnesses'][0]['volume_id'] == series['volumes'][0]['id']
    assert claim['witnesses'][0]['text'] == 'She had a slight Spanish accent'
    assert cast_actor.voice_biographies(graph, copy.deepcopy(biographies)) == biographies
    witnesses = cast_actor.source_pronunciation(graph, {'reviewed_pronunciation':True})
    projection, _ = cast_actor.project(graph.roles[target], biographies[target],
        pronunciation_witnesses=witnesses[target], casting_inference=True)
    accent, _ = cast_actor.pronunciation(None, projection)
    assert accent['accent'] == 'Speak English with a slight Spanish accent.'
    assert accent['accent_authority'] == 'explicit_voice'
    material = cast_imagination.material(graph.roles[target], biographies[target], projection)
    assert any('Spanish accent' in row['statement'] and row['observed_volumes'] == [1]
               for row in material['state']['character_material'].values())
    assert not any('Spanish accent' in str(row) for rid,row in biographies.items() if rid != target)
    # Exact record tampering cannot silently reuse the earlier casting request.
    broken = copy.deepcopy(recipe)
    broken['series_background'][target][0]['biography']['claims'][0]['statement'] = 'Changed'
    with pytest.raises(Error, match='has changed'):
        Analysis(documents[1], broken)


def test_current_explicit_accent_and_accepted_voice_keep_precedence(tmp_path):
    store, series, documents, members, _ = prepared(tmp_path, ' She had a refined British accent.')
    recipe = volume_dossier.actor_file(store, series, 'code', 2, [])
    target = members[1].partition(':')[2]
    graph = Analysis(documents[1], recipe, identity_revision=for_rules(planner.RULES),
                     source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    native = graph.reviewed_source_pronunciation[target]
    assert cast_actor.source_pronunciation(graph, {'reviewed_pronunciation':True})[target] == native
    recipe['roles'][target] = {'voice':'cast:hal-9000'}
    accepted = Analysis(documents[1], recipe, identity_revision=for_rules(planner.RULES),
                        source_voice_fit=planner.CAST_SOURCE_VOICE_FIT[planner.RULES])
    assert accepted.roles[target]['voice'] == 'cast:hal-9000'
    assert target not in cast_actor.voice_biographies(accepted, {})


def test_unlinked_matching_name_has_no_background_import(tmp_path):
    store, series, _, _, identity = prepared(tmp_path)
    volume_dossier.link_path(store, series, identity['id']).unlink()
    with pytest.raises(Error, match='Prepare and link'):
        volume_dossier.actor_file(store, series, 'code', 2, [])


def test_conflicting_links_do_not_merge_two_people(tmp_path):
    store, series, documents, members, _ = prepared(tmp_path)
    first = volume_cast.find_record(store, series, series['volumes'][0], 'code')
    other, = [r['id'] for r in first['roles'] if r['label'] == 'Nadia Morozova']
    proof = documents[0].blocks[-1]
    volume_dossier.link(store, series, 'code', [f'1:{other}', members[1]],
                        [f'1:{proof.id}:0:{len(proof.source)}'])
    with pytest.raises(Error, match='conflicting identity links'):
        volume_dossier.actor_file(store, series, 'code', 2, [])


def test_biography_claims_about_someone_else_do_not_become_background(tmp_path):
    store, series, _, members, identity = prepared(tmp_path)
    first = volume_cast.find_record(store, series, series['volumes'][0], 'code')
    origin = members[0].partition(':')[2]
    biography = first['dossiers'][origin]['biography']
    assert biography['claims']
    for claim in biography['claims']:
        claim['role'] = 'character:someone-else'
    first['sha256'] = key({k:v for k,v in first.items() if k != 'sha256'})
    # A fresh link pins this deliberately malformed saved biography; the import
    # must still keep each claim attached to its subject.
    volume_dossier.link_path(store, series, identity['id']).unlink()
    writejson(volume_cast.record_path(store,series,series['volumes'][0],'code'),first)
    volume_dossier.link(store,series,'code',members,[])
    with pytest.raises(Error, match='Prepare and link'):
        volume_dossier.actor_file(store,series,'code',2,[])


@pytest.mark.parametrize('scene,statement',[
    (True,'Her voice was suddenly low-pitched.'),
    (True,'“W-wait,” Mira stuttered.'),
    (False,'Her usual low-pitched voice.'),
])
def test_effective_scope_applies_to_actor_and_creative_review_across_volumes(scene,statement):
    origin = {'claims':[{'id':'detail','role':'old','statement':statement,'scope':'recurring_habit',
                         'facet':'speech_behavior','stance':'asserted','basis':'narrator_assertion',
                         'support':['line'],'observed_at':[]}],
              'sections':[],'evidence':[{'id':'line'}],'scene_voice_claims':['detail'] if scene else []}
    card = {'appearance':'1:old','source_sha256':'a'*64,'link':'b'*64,'biography':origin}
    original = copy.deepcopy(origin)
    for role,bio in [('old',origin),('new',cast_actor.with_background({},[card],'new'))]:
        character = {'id':role,'label':'Mira'}
        projection,_ = cast_actor.project(character,bio)
        material = cast_imagination.material(character,bio,projection)
        assert bool(projection['durable_facts'])==bool(not scene)
        assert ('c1' in material['review_anchors'])==bool(not scene)
        detail = material['state']['character_material']['c1']
        assert detail['statement']==statement
        assert detail['scopes']==['event' if scene else 'recurring_habit']
    assert origin==original


def test_adopted_job_does_not_claim_another_volumes_witness(tmp_path):
    store,series,documents,members,old = prepared(tmp_path)
    target = members[1].partition(':')[2]
    recipe = volume_dossier.actor_file(store,series,'code',2,[])
    plan = planner.plan(documents[1],{'full_cast':recipe})
    job = {'id':'0123456789abcdef','status':'queued','revision':1,'document':documents[1].json(),'plan':plan}
    dossier = plan['full_cast']['dossiers'][target]
    dossier['biography'] = cast_actor.with_background({},recipe['series_background'][target],target)
    assert any('series_source' in row for row in dossier['biography']['claims'])
    store.path(job).mkdir(exist_ok=True)
    store.save(job)
    volume_cast.adopt(store,series,'code',job['id'])
    current = volume_dossier.link(store,series,'code',members,[])
    for link in (old,current):
        first,second = volume_dossier.dossier(store,series,'code',link['id'])['appearances']
        assert first['biography']['claims']
        assert not second.get('biography',{}).get('claims')
    exported = volume_dossier.actor_file(store,series,'code',2,[])
    assert len(exported['series_background'][target])==1
