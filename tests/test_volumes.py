"""An ordered source corpus must retain earlier editions and exact citations."""
import json
from pathlib import Path

import pytest

from audiobook import volumes
from audiobook.cli import main
from audiobook.core import Error, Store, digest, filehash, key, writejson


@pytest.fixture
def books(tmp_path):
    first = tmp_path / 'first.txt'
    second = tmp_path / 'second.txt'
    first.write_text('The veiled envoy spoke softly.\n\n“I will return,” said the envoy.\n')
    second.write_text('The veiled envoy was Mara Vale. Her voice had always been soft.\n')
    return first, second


def test_series_order_and_citations_survive_original_removal(tmp_path, books):
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', list(reversed(books)))
    assert [row['source_name'] for row in series['volumes']] == ['second.txt', 'first.txt']
    assert [row['number'] for row in series['volumes']] == [1, 2]
    for book in books:
        book.unlink()
    saved = volumes.read(store, series['id'])
    (first, doc), _ = list(volumes.documents(store, saved))
    block = doc.blocks[0]
    text = 'Mara Vale'
    start = block.source.index(text)
    citation = volumes.source_span(store, series['id'], 1, 1, block.id,
                                   start, start + len(text), digest(text.encode()))
    assert citation['text'] == text
    assert citation['source_sha256'] == first['source_sha256']
    assert citation['volume_id'] == first['id']
    assert volumes.inspect(store, series['id'])['source_verified']
    assert 'documents' not in volumes.inspect(store, series['id'])
    assert volumes.inspect(store, series['id'], content=True)['documents'][0]['document'] == doc.json()


def test_series_link_keeps_later_source_and_an_earlier_role_label(tmp_path, capsys, monkeypatch):
    import numpy as np

    from audiobook import jobs, volume_cast, volume_dossier
    from audiobook.backend import validate_pcm
    from audiobook.core import RATE, loadjson
    from audiobook.full_cast import effective_voice, voice_identity
    from audiobook.jobs import create

    first = tmp_path / 'first.txt'
    first.write_text('“Open the gate,” said the envoy.', encoding='utf-8')
    second = tmp_path / 'second.txt'
    second.write_text('The envoy was Mara Vale.\n\n“Open the gate,” said Mara Vale in her usual husky voice.',
                      encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first, second])
    base = ['--home', str(store.root), 'series']
    assert main([*base, 'prepare', series['id'], '--cast-analysis', 'code', '--volume', '1']) == 0
    assert json.loads(capsys.readouterr().out)['volumes'][1]['status'] == 'pending'
    assert main([*base, 'prepare', series['id'], '--cast-analysis', 'code', '--volume', '2']) == 0
    catalog = json.loads(capsys.readouterr().out)
    envoy = next(role for role in catalog['volumes'][0]['roles'] if role['label'].lower() == 'the envoy')
    mara = next(role for role in catalog['volumes'][1]['roles'] if role['label'] == 'Mara Vale')
    (_, _), (_, doc) = list(volumes.documents(store, series))
    block = doc.blocks[0]
    proof = f'2:{block.id}:0:{len(block.source)}'
    assert main([*base, 'link', series['id'], envoy['id'], mara['id'], '--cast-analysis', 'code',
                 '--cite', proof]) == 0
    identity = json.loads(capsys.readouterr().out)
    assert identity['evidence'][0]['text'] == 'The envoy was Mara Vale.'
    assert identity['evidence'][0]['volume'] == 2
    assert main([*base, 'dossier', series['id'], identity['id'], '--cast-analysis', 'code']) == 0
    dossier = json.loads(capsys.readouterr().out)
    assert [item['label'] for item in dossier['appearances']] == [envoy['label'], 'Mara Vale']
    assert dossier['identity'] == identity
    assert dossier['appearances'][1]['voice_descriptions'][0]['source']['volume'] == 2
    assert main([*base, 'dossier', series['id'], identity['id'], '--cast-analysis', 'code', '--volume', '1']) == 0
    earlier_only = json.loads(capsys.readouterr().out)
    assert earlier_only['appearances'] == dossier['appearances'][:1]
    assert earlier_only['identity_link'] == identity['id'] and earlier_only['volume'] == 1
    assert earlier_only['evidence'] == [] and 'Mara Vale' not in json.dumps(earlier_only)
    assert main([*base, 'dossier', series['id'], identity['id'], '--cast-analysis', 'code', '--volume', '2']) == 0
    later_only = json.loads(capsys.readouterr().out)
    assert later_only['appearances'] == dossier['appearances'][1:]
    assert later_only['evidence'] == identity['evidence']

    mara_id = mara['id'].partition(':')[2]
    origin = store.get(create(store, second, voice='cast:james-burke',
                              policy={'full_cast': {'roles': {mara_id: 'cast:hal-9000'}}})['job'])
    origin['cast_voices'][mara_id]['name'] = 'Mara Vale'
    store.save(origin)
    assert main([*base, 'cast-file', series['id'], '1', '--cast-analysis', 'code',
                 '--actor', f'{identity["id"]}={origin["id"]}']) == 0
    recipe = json.loads(capsys.readouterr().out)
    assert 'Mara Vale' not in json.dumps(recipe)
    target = store.get(create(store, first, voice='cast:james-burke', output=tmp_path,
                              policy={'full_cast': recipe})['job'])
    utterance = next(unit for unit in target['plan']['utterances'] if unit['cast']['label'] == envoy['label'])
    assert voice_identity(effective_voice(target, utterance)) == voice_identity(origin['cast_voices'][mara_id])
    assert volume_cast.adopt(store, series, 'code', origin['id']) == catalog
    with pytest.raises(Error) as error:
        volume_dossier.actor_file(store, series, 'code', 1, [f'{identity["id"]}={origin["id"]}'] * 2)
    assert error.value.code == 'series_actor_choice'

    target.update(backend={'test': 'packaging only'}, audio_gate=False)
    store.save(target)
    audio = (np.sin(np.arange(RATE) * 2 * np.pi * 220 / RATE) * 10000).astype('<i2').tobytes()

    class TestTransport:
        def __init__(self, *args):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def speech(self, text, voice, **options):
            return audio, validate_pcm(audio)[1]

    monkeypatch.setattr(jobs, 'Engine', TestTransport)
    rendered = jobs.render(store, target['id'])
    assert rendered['status'] == 'ready'
    companion = loadjson(Path(rendered['output']) / 'companion.json')
    segment = next(row for row in companion['segments'] if row['cast']['speaker'] == utterance['cast']['speaker'])
    assert segment['voice']['name'] == envoy['label']
    assert segment['voice']['fingerprint'] == key(voice_identity(origin['cast_voices'][mara_id]))
    assert 'Mara Vale' not in json.dumps(companion)


def test_a_later_dossier_claim_keeps_its_scope_and_rejects_moved_witnesses(tmp_path, books):
    from audiobook import volume_dossier

    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', books)
    volume, doc = list(volumes.documents(store, series))[1]
    block = doc.blocks[0]
    index = block.source.index('Mara Vale')
    witness = {'block': block.id, 'start': index, 'end': index + 9, 'text': 'Mara Vale'}
    biography = {
        'evidence': [{'id': 'source-claim', 'source': {**witness, 'sha256': digest(b'Mara Vale')}}],
        'claims': [{'id': 'claim', 'scope': 'narrative_phase', 'stance': 'reported',
                    'support': ['source-claim'], 'witnesses': [{**witness, 'evidence': 'source-claim'}]}],
    }
    blocks = {block.id: block}
    claim = volume_dossier.cited_biography(volume, blocks, biography)['claims'][0]
    assert claim['observed_volume'] == 2
    assert claim['scope'] == 'narrative_phase' and claim['stance'] == 'reported'
    proof = claim['witnesses'][0]
    recovered = volumes.source_span(store, series['id'], 1, 2, proof['block'], proof['start'], proof['end'],
                                    proof['sha256'])
    assert recovered['text'] == 'Mara Vale'
    biography['claims'][0]['witnesses'][0] |= {'start': 0, 'end': 3, 'text': 'The'}
    with pytest.raises(Error) as error:
        volume_dossier.cited_biography(volume, blocks, biography)
    assert error.value.code == 'series_evidence_changed'


def test_series_evidence_returns_exact_copyable_spans_without_joining_roles(tmp_path, capsys):
    from audiobook import volume_cast, volume_dossier

    first, second, third = (tmp_path / name for name in ('first.txt', 'second.txt', 'third.txt'))
    first.write_text('“Open the gate,” said the veiled envoy.', encoding='utf-8')
    second.write_text('“I will return,” said Mara Vale.', encoding='utf-8')
    third.write_text('The veiled envoy was Mara Vale.\n\nMara Vale greeted Mara Valencourt.\n\n'
                     '“Mara Vale may be the veiled envoy,” said the scout.\n\n'
                     '“We should go,” said Mara Vale.', encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first, second, third])
    catalog = volume_cast.prepare(store, series, 'code')
    envoy = next(role['id'] for role in catalog['volumes'][0]['roles'] if role['label'] == 'the veiled envoy')
    mara = next(role['id'] for role in catalog['volumes'][1]['roles'] if role['label'] == 'Mara Vale')
    base = ['--home', str(store.root), 'series']
    assert main([*base, 'evidence', series['id'], envoy, mara, '--volume', '3', '--cast-analysis', 'code']) == 0
    result = json.loads(capsys.readouterr().out)
    assert [row['source']['text'] for row in result['matches']] == [
        'The veiled envoy was Mara Vale.', '“Mara Vale may be the veiled envoy,” said the scout.']
    proof = result['matches'][0]
    assert proof['source']['volume_id'] == series['volumes'][2]['id']
    assert set(proof['members']) == {envoy, mara}
    assert [proof['source']['text'][span['start']:span['end']] for span in proof['mentions']] == [
        'The veiled envoy', 'Mara Vale']
    assert not (volumes.directory(store, series['id']) / 'cast-links').exists()
    identity = volume_dossier.link(store, series, 'code', [envoy, mara], [proof['cite']])
    assert identity['evidence'] == [proof['source']]

    later_mara = next(role['id'] for role in catalog['volumes'][2]['roles'] if role['label'] == 'Mara Vale')
    assert volume_dossier.find_evidence(store, series, 'code', [mara, later_mara])['matches'] == []


def test_series_evidence_finds_a_title_in_an_unprepared_volume(tmp_path, capsys):
    first, later = (tmp_path / name for name in ('first.txt', 'later.txt'))
    first.write_text('“I will return,” said Iris.', encoding='utf-8')
    later.write_text('The Glass Weaver was Iris.\n\nIris, the Glass Weaver, took off her mask.\n\n'
                     'Iris met the Glass Weavers.\n\nIris crossed the bridge.\n\n'
                     'The Glass Weaver disappeared.\n', encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first, later])
    base = ['--home', str(store.root), 'series']
    assert main([*base, 'prepare', series['id'], '--cast-analysis', 'code', '--volume', '1']) == 0
    prepared = json.loads(capsys.readouterr().out)
    assert prepared['volumes'][1]['status'] == 'pending'
    role = next(row['id'] for row in prepared['volumes'][0]['roles'] if row['label']=='Iris')
    assert main([*base, 'evidence', series['id'], role, '--volume', '2', '--cast-analysis', 'code',
                 '--term', 'Glass  Weaver', '--term', 'glass weaver']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['terms'] == ['Glass Weaver']
    matches = result['matches']
    assert {row['source']['text'] for row in matches} == {
        'The Glass Weaver was Iris.', 'Iris, the Glass Weaver, took off her mask.'}
    assert len(matches)==2
    for match in matches:
        assert match['members']==[role] and match['term']=='Glass Weaver'
        assert match['source']['source_sha256']==series['volumes'][1]['source_sha256']
        assert match['source']['volume_id']==series['volumes'][1]['id']
        assert {span['kind']:match['source']['text'][span['start']:span['end']]
                for span in match['mentions']} == {'role':'Iris','term':'Glass Weaver'}
        assert match['cite']==f"2:{match['source']['block']}:0:{len(match['source']['text'])}"
    assert not (volumes.directory(store, series['id']) / 'cast-links').exists()



def test_a_later_habitual_register_can_direct_an_earlier_actor(tmp_path, capsys):
    from audiobook import volume_cast, volume_dossier
    from audiobook.planner import plan

    first, second = (tmp_path / name for name in ('first.txt', 'second.txt'))
    first.write_text('“Open the gate,” said the envoy.', encoding='utf-8')
    second.write_text('The envoy was Mara Vale.\n\n'
                      '“I will return,” said Mara Vale in her usual low-pitched voice.\n\n'
                      '“Go now,” said Mara Vale in a high-pitched voice for a moment.', encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first, second])
    catalog = volume_cast.prepare(store, series, 'code')
    envoy, mara = (row['roles'][0]['id'] for row in catalog['volumes'])
    (_, earlier), (_, later) = list(volumes.documents(store, series))
    reveal = later.blocks[0]
    proof = f'2:{reveal.id}:0:{len(reveal.source)}'
    identity = volume_dossier.link(store, series, 'code', [envoy, mara], [proof])
    base = ['--home', str(store.root), 'series']
    assert main([*base, 'dossier', series['id'], identity['id'], '--cast-analysis', 'code']) == 0
    dossier = json.loads(capsys.readouterr().out)
    assert 'register_observations' not in dossier['appearances'][0]
    observation, = dossier['appearances'][1]['register_observations']
    assert observation['register'] == 'low'
    assert observation['sources'][0]['volume'] == 2
    assert 'usual low-pitched voice' in observation['sources'][0]['text']
    selection = f'{identity["id"]}={observation["id"]}'
    assert main([*base, 'cast-file', series['id'], '1', '--register', selection, '--cast-analysis', 'code']) == 0
    recipe = json.loads(capsys.readouterr().out)
    assert 'Mara Vale' not in json.dumps(recipe)
    role = envoy.partition(':')[2]
    assert recipe['series_register'][role] == {'link': identity['id'], 'observation': observation['id']}
    old = plan(earlier, {'full_cast': {}})
    rendered = plan(earlier, {'full_cast': recipe})
    proposal = rendered['full_cast']['dossiers'][role]['actor_proposal']
    assert proposal['profile']['pitch'] == 'low'
    assert proposal['explicit_voice_properties']['pitch']['sources'] == ['edition']
    assert [unit['text'] for unit in rendered['utterances']] == [unit['text'] for unit in old['utterances']]
    assert [unit['cast']['label'] for unit in rendered['utterances']] == [
        unit['cast']['label'] for unit in old['utterances']]
    with pytest.raises(Error, match='verified register observation'):
        volume_dossier.actor_file(store, series, 'code', 1, [], [f'{identity["id"]}={"0" * 64}'])


@pytest.mark.parametrize('conflict', (None, 'earlier', 'earlier_title', 'earlier_scene', 'later'))
def test_a_reviewed_presentation_uses_the_linked_role_and_preserves_the_book(
    tmp_path, capsys, conflict,
):
    from audiobook import volume_cast, volume_dossier
    from audiobook.planner import plan

    first, second = (tmp_path / name for name in ('first.txt', 'second.txt'))
    if conflict=='earlier':
        opening = 'Ren Vale was a young man.\n\n“Open the gate,” said Ren Vale.'
    elif conflict=='earlier_title':
        opening = 'The envoy was a young man.\n\n“Open the gate,” said the envoy.'
    elif conflict=='earlier_scene':
        opening = 'The envoy was a young man.\n\n* * *\n\n“Open the gate,” said the envoy.'
    else:
        opening = '“Open the gate,” said the envoy.'
    first.write_text(opening,encoding='utf-8')
    reveal = 'Ren Vale was Mara Vale.' if conflict=='earlier' else 'The envoy was Mara Vale.'
    second.write_text(
        f'{reveal}\n\nMara Vale was a thirty-eight-year-old woman from Tacoma.\n\n'
        'Mara Vale was an old man for the role.\n\n“You can wait,” said Mara Vale in her usual low-pitched voice.'
        + ('\n\nMara Vale was a young man.' if conflict=='later' else ''), encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first, second])
    catalog = volume_cast.prepare(store, series, 'code')
    earlier, later = (row['roles'][0]['id'] for row in catalog['volumes'])
    (_, earlier_book), (_, later_book) = volumes.documents(store, series)
    block = later_book.blocks[0]
    identity = volume_dossier.link(store, series, 'code', [earlier,later],
                                  [f'2:{block.id}:0:{len(block.source)}'])
    linked = volume_dossier.dossier(store, series, 'code', identity['id'])
    origin = linked['appearances'][1]
    cues = origin['presentation_observations']
    feminine, = [cue for cue in cues if cue['placement']=='feminine']
    assert feminine['sources'][0]['text']=='Mara Vale was a thirty-eight-year-old woman'
    assert feminine['sources'][0]['source_sha256']==series['volumes'][1]['source_sha256']
    assert len(cues)==(2 if conflict=='later' else 1)
    choice = f'{identity["id"]}={feminine["id"]}'
    if conflict in ('earlier','earlier_title','later'):
        with pytest.raises(Error, match='compatible presentation'):
            volume_dossier.actor_file(store,series,'code',1,[],presentations=[choice])
        return

    register, = origin['register_observations']
    base = ['--home',str(store.root),'series','cast-file',series['id'],'1','--cast-analysis','code']
    assert main([*base,'--presentation',choice,'--register',f'{identity["id"]}={register["id"]}'])==0
    recipe = json.loads(capsys.readouterr().out)
    actor = earlier.partition(':')[2]
    assert recipe['series_presentation'][actor]=={'link':identity['id'],'observation':feminine['id']}
    assert 'Mara Vale' not in json.dumps(recipe)
    simple = plan(earlier_book,{'full_cast':{}})
    fitted = plan(earlier_book,{'full_cast':recipe})
    proposal = fitted['full_cast']['dossiers'][actor]['actor_proposal']
    assert proposal['profile']['placement']=='feminine' and proposal['profile']['pitch']=='low'
    assert proposal['explicit_voice_properties']['placement']['sources']==['edition']
    assert [(row['text'],row['cast']) for row in simple['utterances']]==[
        (row['text'],row['cast']) for row in fitted['utterances']]
    with pytest.raises(Error, match='verified presentation observation'):
        volume_dossier.actor_file(store,series,'code',2,[],presentations=[choice])


@pytest.mark.parametrize('form,expected,resonance',(
    ('ancient lich','lich','hollow and deep'),
    ('gentle minotaur','minotaur','chest-centered'),
    ('gigantic demon','giant-demon','hollow and deep'),
))
def test_reviewed_later_form_routes_the_earlier_voice(tmp_path,capsys,form,expected,resonance):
    from audiobook import volume_cast, volume_dossier
    from audiobook.planner import plan

    first,second = (tmp_path / name for name in ('first.txt','second.txt'))
    first.write_text('“Open the gate,” said the envoy.',encoding='utf-8')
    second.write_text(f'The envoy was Mara Vale.\n\nMara Vale had always been a {form}.\n\n'
                      'Mara Vale was a siren for the role.\n\nMara Vale was a golem in a dream.\n\n'
                      '“I was a dragon,” said Mara Vale in her usual high-pitched voice.',encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store,'The Envoy',[first,second])
    prepared = volume_cast.prepare(store,series,'code')
    earlier,later = (row['roles'][0]['id'] for row in prepared['volumes'])
    (_, book), (_, sequel) = volumes.documents(store,series)
    witness = sequel.blocks[0]
    link = volume_dossier.link(store,series,'code',[earlier,later],
                               [f'2:{witness.id}:0:{len(witness.source)}'])
    origins = volume_dossier.dossier(store,series,'code',link['id'])['appearances']
    assert 'embodiment_observations' not in origins[0]
    cue, = origins[1]['embodiment_observations']
    assert cue['form']==expected
    assert cue['sources'][0]['text']==f'Mara Vale had always been a {form}'
    assert cue['sources'][0]['source_sha256']==series['volumes'][1]['source_sha256']
    register, = origins[1]['register_observations']
    choice = f'{link["id"]}={cue["id"]}'
    cmd = ['--home',str(store.root),'series','cast-file',series['id'],'1','--cast-analysis','code']
    assert main([*cmd,'--embodiment',choice,'--register',f'{link["id"]}={register["id"]}'])==0
    recipe = json.loads(capsys.readouterr().out)
    role = earlier.partition(':')[2]
    assert recipe['series_embodiment'][role]=={'link':link['id'],'observation':cue['id'],'form':expected}
    assert 'Mara Vale' not in json.dumps(recipe)
    original = plan(book,{'full_cast':{}})
    final = plan(book,{'full_cast':recipe})
    cast = final['full_cast']['dossiers'][role]['actor_proposal']
    assert cast['voice_routes']['embodiment']==expected
    assert cast['profile']['pitch']=='high' and cast['profile']['resonance']==resonance
    assert cast['series_embodiment']==recipe['series_embodiment'][role]
    assert [(item['text'],item['cast']) for item in final['utterances']]==[
        (item['text'],item['cast']) for item in original['utterances']]
    older = plan(sequel,{'full_cast':{}},rule_revision='faithful-312')
    assert all('form_evidence' not in dossier for dossier in older['full_cast']['dossiers'].values())
    with pytest.raises(Error,match='verified embodiment observation'):
        volume_dossier.actor_file(store,series,'code',2,[],embodiments=[choice])
    with pytest.raises(Error,match='one form observation'):
        volume_dossier.actor_file(store,series,'code',1,[],embodiments=[choice,choice])


@pytest.mark.parametrize('location,phrase',(
    ('first','The envoy was human.'),
    ('first','The envoy was an old dragon.'),
    ('second','Mara Vale was a human being.'),
))
def test_series_form_rejects_a_conflicting_appearance(tmp_path,location,phrase):
    from audiobook import volume_cast, volume_dossier

    first,second = (tmp_path / name for name in ('first.txt','second.txt'))
    first.write_text((f'{phrase}\n\n' if location=='first' else '')+
                     '“Open the gate,” said the envoy.',encoding='utf-8')
    second.write_text('The envoy was Mara Vale.\n\nMara Vale was a lich.\n\n'
                      +(f'{phrase}\n\n' if location=='second' else '')+
                      '“I have returned,” said Mara Vale.',encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store,'The Envoy',[first,second])
    cast = volume_cast.prepare(store,series,'code')
    members = [row['roles'][0]['id'] for row in cast['volumes']]
    (_, _), (_, later) = volumes.documents(store,series)
    proof = later.blocks[0]
    link = volume_dossier.link(store,series,'code',members,[f'2:{proof.id}:0:{len(proof.source)}'])
    origin = volume_dossier.dossier(store,series,'code',link['id'])['appearances'][1]
    lich, = [row for row in origin['embodiment_observations'] if row['form']=='lich']
    with pytest.raises(Error,match='compatible form'):
        volume_dossier.actor_file(store,series,'code',1,[],embodiments=[f'{link["id"]}={lich["id"]}'])


def test_a_destination_pinned_before_form_evidence_still_rejects_a_conflict(tmp_path):
    from audiobook import volume_cast, volume_dossier
    from audiobook.planner import plan

    first,second = (tmp_path / name for name in ('first.txt','second.txt'))
    first.write_text('The envoy was human.\n\n“Open the gate,” said the envoy.',encoding='utf-8')
    second.write_text('The envoy was Mara Vale.\n\nMara Vale was a lich.\n\n'
                      '“Welcome back,” said Mara Vale.',encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store,'The Envoy',[first,second])
    (volume,earlier), (_,later) = volumes.documents(store,series)
    saved = plan(earlier,{'full_cast':{}},rule_revision='faithful-312')
    path = volume_cast.record_path(store,series,volume,'code','faithful-312')
    writejson(path,volume_cast.cast_record(volume,'code',saved))
    cast = volume_cast.prepare(store,series,'code',(2,))
    members = [row['roles'][0]['id'] for row in cast['volumes']]
    proof = later.blocks[0]
    link = volume_dossier.link(store,series,'code',members,[f'2:{proof.id}:0:{len(proof.source)}'])
    origin = volume_dossier.dossier(store,series,'code',link['id'])['appearances'][1]
    lich, = origin['embodiment_observations']
    recipe = volume_dossier.actor_file(store,series,'code',1,[],embodiments=[f'{link["id"]}={lich["id"]}'])
    with pytest.raises(Error,match='destination edition describes a conflicting form'):
        plan(earlier,{'full_cast':recipe})


def test_reviewed_later_portrayal_reaches_only_the_linked_actor(tmp_path, capsys):
    from audiobook import cast_actor, cast_analysis, cast_claims, volume_cast, volume_dossier
    from audiobook.full_cast import Analysis
    from audiobook.planner import CAST_SOURCE_VOICE_FIT, RULES, plan

    first, second = (tmp_path / name for name in ('first.txt','second.txt'))
    first.write_text('“Open the gate,” said the envoy.', encoding='utf-8')
    second.write_text('The envoy was Mara Vale.\n\nMara Vale always gave frightened people time to answer.\n\n'
                      '“You can wait,” said Mara Vale in her usual low-pitched voice.', encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first,second])
    (_,earlier),(volume,later) = volumes.documents(store,series)
    original = plan(earlier,{'full_cast':{}})
    later_plan = plan(later,{'full_cast':{}})
    envoy, = [role['id'] for role in original['full_cast']['roles'] if role['id']!='narrator']
    mara, = [role['id'] for role in later_plan['full_cast']['roles'] if role['id']!='narrator']
    witness = later.blocks[1]
    source = {'block':witness.id,'start':0,'end':len(witness.source),'text':witness.source}
    durable = {'scope':'recurring_habit','basis':'narrator_assertion','stance':'asserted','facet':'wants_and_costs',
               'statement':'Mara Vale gives frightened people time to answer.','role':mara,'support':['proof'],
               'witnesses':[{**source,'evidence':'proof'}]}
    claims = [{'id':'enduring',**durable},
              {**durable,'id':'phase','scope':'narrative_phase'},
              {**durable,'id':'inference','basis':'inference'},
              {**durable,'id':'unwitnessed','witnesses':[]},
              {**durable,'id':'different_role','role':envoy}]
    later_plan['full_cast']['dossiers'][mara]['biography'] = {
        'claims':claims,'evidence':[{'id':'proof','source':source}]}
    for edition,book_plan in zip(series['volumes'],(original,later_plan),strict=True):
        path = volume_cast.record_path(store,series,edition,'enhanced')
        writejson(path,volume_cast.cast_record(edition,'enhanced',book_plan))
    identity = volume_dossier.link(store,series,'enhanced',[f'1:{envoy}',f'2:{mara}'],
                                  [f'2:{later.blocks[0].id}:0:{len(later.blocks[0].source)}'])
    whole = volume_dossier.dossier(store,series,'enhanced',identity['id'])
    observation, = whole['appearances'][1]['portrayal_observations']
    register, = whole['appearances'][1]['register_observations']
    assert observation['claim']=='enduring'
    assert observation['sources'][0]['volume_id']==volume['id']
    assert observation['sources'][0]['text']==witness.source
    assert 'Mara Vale' not in json.dumps(volume_dossier.dossier(store,series,'enhanced',identity['id'],number=1))
    select = f'{identity["id"]}={observation["id"]}'
    assert main(['--home',str(store.root),'series','cast-file',series['id'],'1','--portrayal',select,
                 '--register',f'{identity["id"]}={register["id"]}'])==0
    recipe = json.loads(capsys.readouterr().out)
    cards = recipe['series_portrayal'][envoy]
    assert cards==[{'link':identity['id'],'observation':observation['id'],
                    **{field:durable[field] for field in ('facet','scope','statement')}}]
    assert cast_analysis.mode(store,{'full_cast':recipe})=='enhanced'
    with pytest.raises(Error,match='uses enhanced'):
        cast_analysis.mode(store,{'full_cast':recipe},'code')
    with pytest.raises(Error,match='verified portrayal observation'):
        volume_dossier.actor_file(store,series,'enhanced',2,[],portrayals=[select])
    with pytest.raises(Error,match='different portrayal'):
        volume_dossier.actor_file(store,series,'enhanced',1,[],portrayals=[select,select])

    fit = CAST_SOURCE_VOICE_FIT[RULES]
    source_analysis = Analysis(earlier,recipe,source_voice_fit=fit)
    calls = []

    class Model:
        def decide(self,messages,schema,limit):
            calls.append(json.loads(messages[-1]['content']))
            reply = {name:field['enum'][0] for name,field in schema['properties'].items()}
            if reply.keys()=={'gesture'}:
                reply['gesture'] = 'ease into emphasis'
            return reply,{}

    ledger = {'revision':cast_actor.REVISION,'profiles':{}}
    checkpoints = []
    cast_actor.complete(Model,[],source_analysis,ledger,checkpoints.append)
    assert 'Mara Vale' not in json.dumps(calls[0])
    assert calls[1]['confirmed_series_observations']==[{field:durable[field] for field in ('facet','scope','statement')}]
    assert checkpoints[-1]=='after_cast_actor_series_gesture'
    cast_actor.complete(Model,[],source_analysis,ledger,checkpoints.append)
    assert len(calls)==2
    receipt = {'revision':cast_analysis.REVISION,'source_sha256':earlier.source_sha256,'decisions':{},'runs':[],'profile':{},
               'oversized':[],'dossier':{'revision':cast_claims.REVISION,'packets':{},'personas':{}},'actors':ledger}
    result = plan(earlier,{'full_cast':{**recipe,'analysis':{**receipt,'sha256':key(receipt)}}})
    proposal = result['full_cast']['dossiers'][envoy]['actor_proposal']
    baseline = ledger['profiles'][envoy]
    assert proposal['profile']=={**baseline['design'],'gesture':'ease into emphasis'}
    assert proposal['profile']['pitch']=='low'
    assert proposal['input_sha256']!=baseline['input_sha256']
    assert 'Mara Vale' not in proposal['reference_direction']
    assert 'Mara Vale' not in json.dumps(result['full_cast']['roles'])
    assert proposal['series_portrayal']['observations']==[observation['id']]
    assert cast_actor.GESTURES['ease into emphasis'] in proposal['reference_direction']
    assert 'Mara Vale' not in proposal['reference_direction']
    assert [(unit['text'],unit['cast']) for unit in result['utterances']]==[
        (unit['text'],unit['cast']) for unit in original['utterances']]


def test_dossier_links_survive_new_planner_rules_and_reuse_an_older_job(tmp_path):
    from audiobook import jobs, volume_cast, volume_dossier
    from audiobook.planner import KNOWN_RULES, RULES

    first = tmp_path / 'first.txt'
    second = tmp_path / 'second.txt'
    first.write_text('“Open the gate,” said the envoy.', encoding='utf-8')
    second.write_text('“I will return,” said Mara Vale.', encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first, second])
    older_rules = KNOWN_RULES[-2]
    for source, (_, document) in zip((first, second), volumes.documents(store, series), strict=True):
        queued = jobs.create(store, source, policy={'full_cast': {}})
        job = store.get(queued['job'])
        jobs.finalize_intake(store, job, document, {'full_cast': {}}, {}, None, rule_revision=older_rules)
        catalog = volume_cast.adopt(store, series, 'code', job['id'])
    assert [row['rule_revision'] for row in catalog['volumes']] == [older_rules, older_rules]
    addresses = [row['roles'][0]['id'] for row in catalog['volumes']]
    saved = volume_dossier.link(store, series, 'code', addresses, [])
    before = volume_dossier.dossier(store, series, 'code', saved['id'])

    current = volume_cast.prepare(store, series, 'code')
    assert [row['rule_revision'] for row in current['volumes']] == [RULES, RULES]
    compare = volume_dossier.link(store, series, 'code', addresses, [])
    assert saved['id'] != compare['id']
    assert volume_dossier.dossier(store, series, 'code', saved['id']) == before


def test_dossier_reopens_an_exact_pin_from_another_planner_branch(tmp_path, capsys):
    from audiobook import volume_cast, volume_dossier
    from audiobook.planner import KNOWN_RULES

    first, second = (tmp_path / name for name in ('first.txt', 'second.txt'))
    first.write_text('“Open the gate,” said the envoy.', encoding='utf-8')
    second.write_text('The envoy was Mara Vale.\n\n“I will return,” said Mara Vale.', encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first, second])
    catalog = volume_cast.prepare(store, series, 'code')
    addresses = [row['roles'][0]['id'] for row in catalog['volumes']]
    link = volume_dossier.link(store, series, 'code', addresses, [])
    before = volume_dossier.dossier(store, series, 'code', link['id'])

    volume = series['volumes'][0]
    rules = 'faithful-205'
    assert rules not in KNOWN_RULES
    path = volume_cast.record_path(store, series, volume, 'code')
    row = volume_cast.saved_record(store, series, volume, 'code')
    row = {name: value for name, value in row.items() if name != 'sha256'}
    row['rule_revision'] = rules
    checksum = key(row)
    foreign = path.with_name(f'cast-{rules}-code.json')
    writejson(foreign, {**row, 'sha256': checksum})
    path.unlink()

    link.pop('id')
    link['members'][0]['record_sha256'] = checksum
    identity = key(link)
    writejson(volume_dossier.link_path(store, series, identity), link)
    reopened = volume_dossier.dossier(store, series, 'code', identity)
    assert reopened['appearances'] == before['appearances']
    assert volume_cast.catalog(store, series, 'code')['volumes'][0]['status'] == 'pending'
    with pytest.raises(Error, match='Prepare Full Cast for volume 1'):
        volume_dossier.find_evidence(store,series,'code',[addresses[0]],(2,),terms=['Mara Vale'])
    base = ['--home',str(store.root),'series']
    assert main([*base,'evidence',series['id'],addresses[0],'--cast-analysis','code',
                 '--link',identity,'--volume','2','--term','Mara Vale']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['identity_link'] == identity
    match, = result['matches']
    assert match['source']['text']=='The envoy was Mara Vale.'
    with pytest.raises(Error, match='belonging to the saved identity'):
        volume_dossier.find_evidence(store,series,'code',['1:other'],(2,),terms=['Mara Vale'],link_id=identity)
    with pytest.raises(Error, match='supports the saved series cast rules'):
        volume_cast.record_path(store, series, volume, 'code', rules)
    writejson(foreign, {**row, 'sha256': checksum, 'issues': 42})
    with pytest.raises(Error, match='saved Full Cast record'):
        volume_dossier.dossier(store, series, 'code', identity)
    later = volume_dossier.dossier(store, series, 'code', identity, number=2)
    assert later['appearances'] == before['appearances'][1:]


def test_adopting_a_revised_job_keeps_the_old_link_and_uses_the_corrected_cast(tmp_path, monkeypatch):
    from audiobook import cast_review, jobs, volume_cast, volume_dossier

    first, second = (tmp_path / name for name in ('first.txt', 'second.txt'))
    first.write_text('“Open the gate,” said Ada.\n\n“Close the gate,” said Ben.', encoding='utf-8')
    second.write_text('“I will return,” said Mara Vale.', encoding='utf-8')
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', [first, second])
    initial = volume_cast.prepare(store, series, 'code')
    ada, ben = (next(role['id'] for role in initial['volumes'][0]['roles'] if role['label'] == name)
                for name in ('Ada', 'Ben'))
    saved = volume_dossier.link(store, series, 'code', [ada, initial['volumes'][1]['roles'][0]['id']], [])
    before = volume_dossier.dossier(store, series, 'code', saved['id'])
    job_id = jobs.create(store, first, policy={'full_cast': {}})['job']
    operation = {'action': 'merge', 'role': ada.partition(':')[2], 'into': ben.partition(':')[2]}
    draft = cast_review.preview(store, job_id, 1, operation)
    assert cast_review.apply(store, job_id, 1, operation, draft['preview_sha256'])['revision'] == 2

    head = volume_cast.record_path(store, series, series['volumes'][0], 'code')

    def interrupt(path, value):
        if path == head:
            raise OSError('interrupted cast update')
        writejson(path, value)

    with monkeypatch.context() as patch:
        patch.setattr(volume_cast, 'writejson', interrupt)
        with pytest.raises(OSError, match='interrupted cast update'):
            volume_cast.adopt(store, series, 'code', job_id)
    assert volume_cast.catalog(store, series, 'code') == initial
    assert volume_dossier.dossier(store, series, 'code', saved['id']) == before
    updated = volume_cast.adopt(store, series, 'code', job_id)
    assert updated['volumes'][0]['roles'] == [{'id': ben, 'label': 'Ben'}]
    assert volume_cast.adopt(store, series, 'code', job_id) == updated
    assert volume_dossier.dossier(store, series, 'code', saved['id']) == before


def test_series_dossier_can_extend_a_published_identity_after_appending_a_volume(tmp_path, capsys):
    from audiobook import volume_cast, volume_dossier

    first, second, third = (tmp_path / name for name in ('first.txt', 'second.txt', 'third.txt'))
    first.write_text('“Open the gate,” said the envoy.', encoding='utf-8')
    second.write_text('The envoy was Mara Vale.\n\n“I will return,” said Mara Vale.', encoding='utf-8')
    third.write_text('Mara Vale was the commander.\n\n“Carry on,” said the commander.', encoding='utf-8')
    store = Store(tmp_path / 'state')
    original = volumes.create(store, 'The Envoy', [first, second])
    catalog = volume_cast.prepare(store, original, 'code')
    base = ['--home', str(store.root), 'series']
    addresses = [row['roles'][0]['id'] for row in catalog['volumes']]
    reveal = list(volumes.documents(store, original))[1][1].blocks[0]
    saved = volume_dossier.link(store, original, 'code', addresses, [f'2:{reveal.id}:0:{len(reveal.source)}'])
    # A link written by the first development build has no revision field.
    old_row = {name: value for name, value in saved.items() if name not in ('id', 'series_revision')}
    old_id = key(old_row)
    writejson(volume_dossier.link_path(store, original, old_id), old_row)
    before = volume_dossier.dossier(store, original, 'code', old_id)

    current = volumes.append(store, original['id'], [third], expect_revision=1)
    assert volume_dossier.dossier(store, current, 'code', old_id) == before
    assert volume_dossier.dossier(store, current, 'code', saved['id'])['revision'] == 1
    assert volume_dossier.dossier(store, current, 'code', old_id, number=1)['revision'] == 1
    later = list(volumes.documents(store, current))[2][1].blocks[0]
    proof = f'3:{later.id}:0:{len(later.source)}'
    assert main([*base, 'link', original['id'], '--extends', old_id, '--cite', proof, '--cast-analysis', 'code']) == 0
    with_evidence = json.loads(capsys.readouterr().out)
    assert with_evidence['members'] == old_row['members']
    assert with_evidence['evidence'][1]['text'] == 'Mara Vale was the commander.'
    assert volume_dossier.dossier(store, current, 'code', with_evidence['id'])['appearances'] == before['appearances']
    assert volume_cast.catalog(store, current, 'code')['volumes'][2]['status'] == 'pending'
    local = volume_dossier.dossier(store, current, 'code', with_evidence['id'], number=3)
    assert local['appearances'] == [] and local['evidence'] == with_evidence['evidence'][1:]
    with pytest.raises(Error, match='no appearance or citation in volume 3'):
        volume_dossier.dossier(store, current, 'code', old_id, number=3)

    catalog = volume_cast.prepare(store, current, 'code', [3])
    commander = catalog['volumes'][2]['roles'][0]['id']
    arguments = [*base, 'link', original['id'], commander, '--extends', old_id, '--cast-analysis', 'code',
                 '--cite', proof]
    assert main(arguments) == 0
    extended = json.loads(capsys.readouterr().out)
    assert extended['extends'] == old_id
    assert extended['members'][:2] == old_row['members']
    assert [row['volume'] for row in extended['evidence']] == [2, 3]
    assert main(arguments) == 0
    assert json.loads(capsys.readouterr().out) == extended
    after = volume_dossier.dossier(store, current, 'code', extended['id'])
    assert after['revision'] == 2
    assert after['appearances'][:2] == before['appearances']
    assert after['appearances'][2]['id'] == commander
    with pytest.raises(Error, match='earlier revision'):
        volume_dossier.dossier(store, original, 'code', extended['id'])
    with pytest.raises(Error, match='one role per volume'):
        volume_dossier.link(store, current, 'code', addresses[:1], [], extends=old_id)


def test_append_retains_the_exact_prior_revision_and_source(tmp_path, books):
    store = Store(tmp_path / 'state')
    before = volumes.create(store, 'The Envoy', books[:1])
    root = volumes.directory(store, before['id'])
    files = [root / before['volumes'][0][name] for name in ('snapshot', 'document')]
    identities = [(path.stat().st_ino, filehash(path)) for path in files]
    after = volumes.append(store, before['id'], books[1:], expect_revision=1)
    assert after['revision'] == 2
    assert after['volumes'][:1] == before['volumes']
    assert after['sha256'] != before['sha256']
    assert volumes.read(store, before['id'], 1) == before
    assert volumes.read(store, before['id']) == after
    assert [(path.stat().st_ino, filehash(path)) for path in files] == identities
    with pytest.raises(Error, match='revision 2') as error:
        volumes.append(store, before['id'], [tmp_path / 'missing'], expect_revision=1)
    assert error.value.code == 'series_revision_changed'


def test_duplicate_or_unreadable_append_does_not_change_the_series(tmp_path, books):
    store = Store(tmp_path / 'state')
    before = volumes.create(store, 'The Envoy', books[:1])
    for additional in ([books[0]], [books[1], tmp_path / 'missing.txt']):
        with pytest.raises(Error):
            volumes.append(store, before['id'], additional, expect_revision=1)
        assert volumes.read(store, before['id']) == before
        assert [path.name for path in (volumes.directory(store, before['id']) / 'volumes').iterdir()] == ['0001']


def test_series_rejects_snapshot_and_document_tampering(tmp_path, books):
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', books)
    root = volumes.directory(store, series['id'])
    path = root / series['volumes'][0]['snapshot']
    path.chmod(0o600)
    path.write_text('A different edition.')
    with pytest.raises(Error) as error:
        volumes.read(store, series['id'])
    assert error.value.code == 'series_source_changed'


def test_repeated_local_block_ids_do_not_cross_volume_citations(tmp_path, books, monkeypatch):
    original = volumes.inspect_saved

    def same_id(*args, **kwargs):
        document = original(*args, **kwargs)
        for number, block in enumerate(document.blocks):
            block.id = f'paragraph-{number}'
        return document

    monkeypatch.setattr(volumes, 'inspect_saved', same_id)
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', books)
    text = 'The veiled envoy was Mara Vale.'
    citation = volumes.source_span(store, series['id'], 1, 2, 'paragraph-0', 0, len(text), digest(text.encode()))
    assert citation['text'] == text and citation['volume'] == 2
    with pytest.raises(Error) as error:
        volumes.source_span(store, series['id'], 1, 1, 'paragraph-0', 0, len(text), digest(text.encode()))
    assert error.value.code == 'series_evidence_changed'


def test_head_write_failure_retains_the_durable_revision_and_both_sources(tmp_path, books, monkeypatch):
    store = Store(tmp_path / 'state')
    before = volumes.create(store, 'The Envoy', books[:1])
    original = volumes.writejson

    def fail_head(path, value):
        if path.name == 'series.json':
            raise OSError('simulated full filesystem while committing the series head')
        return original(path, value)

    monkeypatch.setattr(volumes, 'writejson', fail_head)
    with pytest.raises(OSError):
        volumes.append(store, before['id'], books[1:], expect_revision=1)
    assert volumes.read(store, before['id']) == before
    recovered = volumes.read(store, before['id'], 2)
    assert len(recovered['volumes']) == 2
    assert len(list(volumes.documents(store, recovered))) == 2
    monkeypatch.setattr(volumes, 'writejson', original)
    assert volumes.recover(store, before['id'], 2, expect_revision=1) == recovered
    assert volumes.read(store, before['id']) == recovered


def test_series_paths_cannot_escape_or_follow_a_link(tmp_path, books):
    store = Store(tmp_path / 'state')
    with pytest.raises(Error):
        volumes.read(store, '../outside')
    series = volumes.create(store, 'The Envoy', books)
    root = volumes.directory(store, series['id'])
    manifest = {k:v for k,v in series.items() if k != 'sha256'}
    manifest['volumes'][0]['snapshot'] = '../outside.txt'
    writejson(root / 'series.json', {**manifest, 'sha256':key(manifest)})
    with pytest.raises(Error) as error:
        volumes.read(store, series['id'])
    assert error.value.code == 'unsafe_source_member'


def test_ordinary_series_cli_registers_and_inspects_ordered_sources(tmp_path, books, capsys):
    args = ['--home', str(tmp_path / 'state')]
    assert main([*args, 'series', 'create', 'The Envoy', *map(str, books), '--json']) == 0
    created = json.loads(capsys.readouterr().out)['series']
    assert len(created['volumes']) == 2
    assert main([*args, 'series', 'inspect', created['id'], '--revision', '1', '--json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['source_verified'] and result['series'] == created
    assert main([*args, 'series', 'inspect', '--json']) == 0
    result = json.loads(capsys.readouterr().out)
    assert result['series'][0]['id'] == created['id'] and result['series'][0]['volumes'] == 2


def test_append_rejects_a_redirected_volume_directory(tmp_path, books):
    store = Store(tmp_path / 'state')
    series = volumes.create(store, 'The Envoy', books[:1])
    root = volumes.directory(store, series['id'])
    (root / 'volumes').rename(root / 'saved-volumes')
    outside = tmp_path / 'outside'
    outside.mkdir()
    (root / 'volumes').symlink_to(outside, target_is_directory=True)
    with pytest.raises(Error) as error:
        volumes.append(store, series['id'], books[1:], expect_revision=1)
    assert error.value.code == 'source_member_missing' or error.value.code == 'unsafe_source_member'
    assert not list(outside.iterdir())


def test_initial_head_failure_can_be_discovered_and_recovered(tmp_path, books, monkeypatch):
    store = Store(tmp_path / 'state')
    original = volumes.writejson

    def fail_head(path, value):
        if path.name == 'series.json':
            raise OSError('simulated initial head interruption')
        return original(path, value)

    monkeypatch.setattr(volumes, 'writejson', fail_head)
    with pytest.raises(OSError):
        volumes.create(store, 'The Envoy', books)
    identifier, = volumes.inspect(store)['pending_head_recovery']
    monkeypatch.setattr(volumes, 'writejson', original)
    recovered = volumes.recover(store, identifier, 1, expect_revision=0)
    assert volumes.read(store, identifier) == recovered
    assert len(recovered['volumes']) == 2
