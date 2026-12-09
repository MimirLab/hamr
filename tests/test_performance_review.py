import json
from pathlib import Path
import wave

import pytest

from tools.performance_review import Inbox, render


def test_test_clarification_preserves_original_ballot_and_audio(tmp_path):
    directory = pack(tmp_path, 'body')
    inbox = Inbox(tmp_path/'inbox')
    inbox.add(directory)
    identifier = 'body:opening'
    inbox.record({identifier:'tie'}, comments={identifier:'Neither sounds mechanical.'})
    original, = inbox.entries(completed=True)
    identity = inbox.sample_identity(original['sample'])
    note = 'Body test: listen for metal resonance.\nAccent is held fixed. <script>alert(1)</script>'
    inbox.clarify(identifier, note, expected_sample_sha256=identity)
    inbox.clarify(identifier, note, expected_sample_sha256=identity)
    reopened = Inbox(tmp_path/'inbox')
    reopened.add(directory)
    assert reopened.entries(completed=True) == [original]
    page, files, picks, comments = reopened.snapshot(include_comments=True)
    assert page['pairs'][0]['review_clarifications'] == [note]
    assert picks == {identifier:'tie'} and comments == {identifier:'Neither sounds mechanical.'}
    assert set(files) == {original['sample']['A'], original['sample']['B']}
    html = render(page, picks, comments, inbox=True)
    assert 'Accent is held fixed.' in html and '<script>alert(1)</script>' not in html
    assert html.index('Test clarification') < html.index('Listen to the transition.')
    assert '&lt;script&gt;alert(1)&lt;/script&gt;' in html
    assert all(url in html for url in files)


def test_clarification_cannot_attach_to_different_material_or_reopen_review(tmp_path):
    inbox = Inbox(tmp_path/'inbox')
    inbox.add(pack(tmp_path, 'original'))
    inbox.add(pack(tmp_path, 'other'))
    original, other = inbox.entries()
    with pytest.raises(ValueError, match='exact registered sample'):
        inbox.clarify(other['id'], 'Wrong actor.',
                      expected_sample_sha256=inbox.sample_identity(original['sample']))
    assert inbox.clarifications() == {}
    inbox.clarify(original['id'], 'Body test, not an accent change.',
                  expected_sample_sha256=inbox.sample_identity(original['sample']))
    inbox.record({original['id']:'tie'})
    inbox.complete(original['id'], 'tie', 'Failed the body test; follow-up logged.')
    assert [p['id'] for p in inbox.snapshot()[0]['pairs']] == [other['id']]
    assert inbox.entries(completed=True)[0]['resolution'] == 'Failed the body test; follow-up logged.'


def test_cli_clarification_uses_exact_material_and_keeps_saved_feedback(tmp_path):
    from tools.performance_review import inbox_main

    inbox = Inbox(tmp_path/'inbox')
    inbox.add(pack(tmp_path, 'voice'))
    row, = inbox.entries()
    note = tmp_path/'note.txt'
    note.write_text('Accent: authored fixture. Archetype: playful inventor.', encoding='utf-8')
    inbox_main([str(tmp_path/'inbox'), 'clarify', row['id'], '--expect-sample-sha256',
                inbox.sample_identity(row['sample']), '--note-file', str(note)])
    assert inbox.entries() == [row]
    assert inbox.snapshot()[0]['pairs'][0]['review_clarifications'] == [note.read_text()]


def pack(tmp_path, name, *, single=False, option_count=2):
    directory = tmp_path / name
    directory.mkdir()
    takes = ({'sample': 'sample.wav'} if single else
             {chr(65+i):chr(97+i)+'.wav' for i in range(option_count)})
    for index, filename in enumerate(takes.values()):
        with wave.open(str(directory / filename), 'wb') as out:
            out.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
            out.writeframes(bytes((index, 0)) * 240)
    entry = {'id': 'opening', 'title': name, 'prompt': 'Listen to the transition.', 'words': 'The door closed.', **takes}
    (directory / 'listening-pack.json').write_text(json.dumps({'id': name, 'pairs': [entry]}))
    return directory


@pytest.mark.parametrize('count',[3,4,5,8])
def test_multiple_voices_keep_each_exact_audio_and_saved_choice(tmp_path,count):
    from hashlib import sha256

    directory=pack(tmp_path,'voices',option_count=count)
    inbox=Inbox(tmp_path/'inbox')
    inbox.add(directory,destination='cast')
    entry,=inbox.entries(destination='cast')
    options=tuple(chr(65+i) for i in range(count))
    audio={side:entry['sample'][side] for side in options}
    assert len(set(audio.values()))==count
    for side,url in audio.items():
        assert (inbox.audio/Path(url).name).read_bytes()==(directory/(side.lower()+'.wav')).read_bytes()
        assert Path(url).stem==sha256((directory/(side.lower()+'.wav')).read_bytes()).hexdigest()
    assert inbox.record({'voices:opening':options[-1]},comments={'voices:opening':'Keep this exact actor.'}) is None
    reopened=Inbox(tmp_path/'inbox')
    reopened.add(directory,destination='cast')
    saved,=reopened.entries(destination='cast')
    assert saved['pick']==options[-1] and saved['comment']=='Keep this exact actor.'
    assert all(saved['sample'][side]==url for side,url in audio.items())
    html=render({'id':'voices','pairs':[saved['sample']]},{saved['id']:saved['pick']},inbox=True)
    assert all(f'value="{side}"' in html and audio[side] in html for side in options)
    assert reopened.snapshot()[0]['pairs']==[]


@pytest.mark.parametrize('labels',[('A',),('A','B','D'),tuple('ABCDEFGHI')])
def test_comparison_cannot_silently_drop_an_unregistered_option(tmp_path,labels):
    from tools.performance_review import load_pack

    directory=pack(tmp_path,'invalid')
    path=directory/'listening-pack.json'
    data=json.loads(path.read_text());pair=data['pairs'][0]
    pair.pop('A');pair.pop('B')
    pair.update({side:side.lower()+'.wav' for side in labels})
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='two to eight consecutive'):
        load_pack(directory)


def test_cast_reviews_keep_feedback_and_audio_outside_the_listening_mailbox(tmp_path):
    inbox = Inbox(tmp_path/'inbox')
    casting, listening = pack(tmp_path,'characters'), pack(tmp_path,'transition')
    inbox.add(casting,destination='cast')
    inbox.add(listening)
    assert inbox.record({'characters:opening':'B'},comments={'characters:opening':'Keep this actor.'}) is None
    before = inbox.entries(completed=True)
    page,files,picks = inbox.snapshot()
    assert [p['id'] for p in page['pairs']] == ['transition:opening']
    assert picks == {} and files
    assert inbox.entries(destination='cast')[0]['comment'] == 'Keep this actor.'
    assert all((inbox.audio/Path(name).name).is_file()
               for name in inbox.entries(destination='cast')[0]['sample'].values()
               if isinstance(name,str) and name.startswith('/audio/'))
    inbox.add(casting)
    assert inbox.entries(destination='cast')[0]['pick'] == 'B'
    assert inbox.entries(completed=True) == before
    assert inbox.record({'characters:opening':'A'},destination='listening') == 409
    assert inbox.entries(completed=True) == before
    assert inbox.record({'characters:opening':'A'},destination='cast') is None


def test_routing_existing_reviews_preserves_completed_and_unprocessed_history(tmp_path):
    inbox = Inbox(tmp_path/'inbox')
    inbox.add(pack(tmp_path,'cast'))
    inbox.add(pack(tmp_path,'completed'))
    inbox.record({'cast:opening':'A','completed:opening':'B'},comments={'cast:opening':'Revisit this voice.'})
    inbox.complete('completed:opening','B','Already used')
    before = inbox.entries(completed=True)
    inbox.set_destination(['cast:opening','completed:opening'],'cast')
    assert inbox.entries(completed=True) == before
    assert inbox.snapshot()[0]['pairs'] == []
    assert len(inbox.entries(completed=True,destination='cast')) == 2
    inbox.set_destination(['cast:opening'],'listening')
    assert inbox.snapshot()[2] == {'cast:opening':'A'}
    assert inbox.entries(completed=True) == before


def test_unknown_review_does_not_partially_route_a_batch(tmp_path):
    inbox = Inbox(tmp_path/'inbox')
    inbox.add(pack(tmp_path,'kept'))
    with pytest.raises(ValueError,match='registered'):
        inbox.set_destination(['kept:opening','unknown'],'cast')
    assert inbox.snapshot()[0]['pairs'][0]['id'] == 'kept:opening'
    with pytest.raises(ValueError,match='destination'):
        inbox.add(tmp_path/'kept',destination='unknown')


def test_cli_routes_cast_entries_without_resolving_them(tmp_path,capsys):
    from tools.performance_review import inbox_main
    casting = pack(tmp_path,'actors')
    directory = tmp_path/'inbox'
    inbox_main([str(directory),'add',str(casting),'--destination','cast'])
    inbox_main([str(directory),'route','actors:opening','--destination','listening'])
    inbox_main([str(directory),'list','--all'])
    row, = json.loads(capsys.readouterr().out)
    assert row['resolution'] is None and row['pick'] is None
    assert Inbox(directory).snapshot()[0]['pairs'][0]['id'] == 'actors:opening'


def test_inbox_keeps_picks_until_processed_and_retains_history(tmp_path):
    first = pack(tmp_path, 'first')
    second = pack(tmp_path, 'second', single=True)
    (first / 'listening-picks.json').write_text('{"opening": "B"}')
    inbox = Inbox(tmp_path / 'inbox')
    inbox.add(first)
    inbox.add(second)
    assert inbox.snapshot()[2] == {'first:opening': 'B'}
    assert inbox.record({'first:opening': 'A', 'second:opening': 'flag'}) is None
    inbox.add(first)
    restored = Inbox(tmp_path / 'inbox')
    page, media, picks = restored.snapshot()
    assert [item['id'] for item in page['pairs']] == ['first:opening', 'second:opening']
    assert picks == {'first:opening': 'A', 'second:opening': 'flag'}
    assert len(media) == 2 and all(path.is_file() for path in media.values())
    html = render(page, picks, inbox=True)
    assert all(f'id="state-{key}">Pick saved · awaiting follow-up' in html for key in picks)

    with pytest.raises(ValueError, match='No open entry matches'):
        restored.complete('first:opening', 'B', 'Stale result')
    restored.complete('first:opening', 'A', 'Used the preferred take')
    restored.add(first)
    page, _, picks = restored.snapshot()
    assert [item['id'] for item in page['pairs']] == ['second:opening'] and picks == {'second:opening': 'flag'}
    assert restored.record({'first:opening': 'B'}) == 409
    assert restored.record({'second:opening': []}) == 400
    assert restored.entries(completed=True)[0]['resolution'] == 'Used the preferred take'


def test_feedback_migrates_preserves_and_checks_readback(tmp_path):
    import sqlite3

    directory = tmp_path / 'inbox'
    directory.mkdir()
    with sqlite3.connect(directory / 'reviews.sqlite3') as db:
        db.execute('CREATE TABLE entries (id TEXT PRIMARY KEY, sample TEXT NOT NULL, source TEXT NOT NULL,'
                   ' pick TEXT, resolution TEXT)')
        db.execute('INSERT INTO entries VALUES (?, ?, ?, ?, ?)', ('earlier:opening',
                   '{"id":"earlier:opening","A":"/audio/a.wav","B":"/audio/b.wav"}',
                   'private', 'B', 'Already applied'))
    inbox = Inbox(directory)
    first, second = pack(tmp_path, 'first'), pack(tmp_path, 'second')
    (first / 'listening-comments.json').write_text('{"opening":"Imported setup"}')
    inbox.add(first)
    inbox.add(second)
    earlier = inbox.entries(completed=True)[0]
    assert earlier['pick'] == 'B' and earlier['comment'] == '' and earlier['resolution'] == 'Already applied'

    key = 'first:opening'
    note = '00:01\nThe entrance is loud. </script>'
    assert inbox.record({key: 'A'}, comments={key: note}) is None
    assert inbox.record({key: 'B'}, comments={'unknown': 'Should fail'}) == 400
    assert inbox.record({}, comments={key: 'too long ' * 1000}) == 400
    assert inbox.record({}, comments={key: 'Different'}, imported=True) == 409
    page, _, picks, comments = Inbox(directory).snapshot(include_comments=True)
    assert picks[key] == 'A' and comments[key] == note
    html = render(page, picks, comments, inbox=True)
    assert 'Pick saved · Comment saved' in html
    assert f'id="comment-{key}"' in html
    assert r'\u003c/script>' in html
    assert 'The entrance is loud. </script>' not in html

    with pytest.raises(ValueError, match='No open entry matches'):
        inbox.complete(key, 'A', 'Stale note', expected_comment='An old comment')
    inbox.complete(key, 'A', 'Kept the quieter entrance', expected_comment=note)
    assert inbox.record({}, comments={key: ''}) == 409
    assert inbox.entries(completed=True)[1]['comment'] == note

    only_comment = '00:03 the speaker changes register'
    assert inbox.record({}, comments={'second:opening': only_comment}) is None
    inbox.complete('second:opening', None, 'Investigated the change', expected_comment=only_comment)
    assert inbox.entries() == []


def test_review_displays_variant_notes_and_requires_a_description_for_each_option(tmp_path):
    from tools.performance_review import load_pack

    directory = pack(tmp_path, 'unblinded')
    path = directory / 'listening-pack.json'
    data = json.loads(path.read_text())
    data['pairs'][0]['variant_notes'] = {'A': 'Original', 'B': 'Opening <2 dB quieter'}
    path.write_text(json.dumps(data))
    bank, _ = load_pack(directory)
    html = render(bank, {})
    assert 'A · Original' in html
    assert 'B · Opening &lt;2 dB quieter' in html

    del data['pairs'][0]['variant_notes']['A']
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match='describe every audio option'):
        load_pack(directory)
