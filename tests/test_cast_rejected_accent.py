from copy import deepcopy
import json

import pytest

from audiobook import cast_actor, cast_feedback, cast_imagination, cast_pronunciation_inference
from audiobook.cast_rejected_accent import rejects
from audiobook.core import Error
from test_cast_pronunciation_inference import Model


@pytest.mark.parametrize('comment,culture,excluded', [
    ('UK', 'British', True), ('UK', 'General American', False),
    ('UK', 'Scottish English', True), ('UK', 'Edinburgh English', True),
    ('English accent', 'British', True), ('Scottish accent', 'Edinburgh English', True),
    ('Scottish', 'English', False), ('Welsh', 'Scottish', False),
    ('Received Pronunciation', 'Scottish', False),
    ('Sounds UK', 'British English', True),
    ('too British', 'British', True), ('Japanese', 'Japanese English', True),
    ('Russian', 'Belarusian', False), ('US', 'American English', True),
    ('US', 'South American', False), ('UK', 'Canadian English', False),
    ('Please use a British accent.', 'British', False),
    ('The old take has no mild Hungarian accent.', 'Hungarian', False), ('old', 'British', False),
    ('Do not use a Japanese accent; use Boston English.', 'Japanese', True),
    ('Do not use a Japanese accent; use Boston English.', 'Boston', False),
    ('Avoid a Russian accent.', 'Russian', True), ('no French accent, please', 'French', True),
])
def test_rejected_accents_keep_aliases_requests_and_recording_complaints_separate(comment, culture, excluded):
    assert rejects(cast_feedback.rejected_actor(comment), culture) is excluded


def answer(culture):
    return {'culture': culture, 'basis': 'name', 'cue': 'Fictional character name'}


def test_rejected_model_choice_is_retried_before_it_can_become_an_actor():
    model = Model([answer('British English'), answer('General American')])
    projection = {'character': 'Mira', 'casting_feedback': cast_feedback.rejected_actor('UK')}
    before = deepcopy(projection)
    result, history = cast_pronunciation_inference.infer(model, projection)
    assert 'General American' in result['accent']
    assert len(model.requests) == len(history) == 2
    assert history[0]['rejected_by_listener'] is True
    retry = json.loads(model.requests[1][0][1]['content'])
    assert retry['rejected_reply']['culture'] == 'British English'
    assert 'matches the rejected voice' in retry['retry']
    assert projection == before


def test_two_excluded_replies_leave_the_actor_pending_instead_of_accepting_a_default():
    model = Model([answer('British'), answer('Received Pronunciation')])
    with pytest.raises(Error, match='usable cultural casting inference'):
        cast_pronunciation_inference.infer(model, {
            'character': 'Mira', 'casting_feedback': cast_feedback.rejected_actor('UK')})
    assert len(model.requests) == 2


@pytest.mark.parametrize('source', ['printed', 'edition'])
def test_rejection_can_replace_an_older_explicit_accent_without_changing_its_source_record(source):
    role = {'id': 'mira', 'label': 'Mira'}
    witnesses = []
    if source == 'edition':
        role['brief'] = 'Use a natural Edinburgh English accent.'
    else:
        witnesses = [{'id': 'printed', 'authority': 'explicit_voice',
                      'direction': 'Speak English with a faint British accent.',
                      'source': {'text': 'She spoke with a faint British accent'}}]
    projection, _ = cast_actor.project(
        role, {'claims': [], 'sections': []}, pronunciation_witnesses=witnesses,
        casting_inference=True, source_voice_fit=27)
    projection['casting_feedback'] = cast_feedback.rejected_actor('UK')
    before = deepcopy(projection)
    model = Model([answer('General American')])
    result, _ = cast_actor.pronunciation(model, projection)
    assert 'General American' in result['accent'] and len(model.requests) == 1
    assert projection == before
    ordinary = {k: v for k, v in projection.items() if k != 'casting_feedback'}
    result, _ = cast_actor.pronunciation(None, ordinary)
    assert ('British' if source == 'printed' else 'Edinburgh') in result['accent']


def test_a_requested_british_replacement_is_allowed():
    model = Model([answer('British')])
    result, _ = cast_pronunciation_inference.infer(model, {
        'character': 'Mira', 'casting_feedback': cast_feedback.rejected_actor('Please use a British accent.')})
    assert result['accent']=='Use a British accent when speaking English.' and not model.requests


def test_saved_persona_refreshes_when_rejection_validation_changes_and_keeps_its_history():
    from test_cast_imagination import inputs, Model as CreativeModel

    role, bio, projection = inputs()
    feedback = cast_feedback.rejected_actor('UK')
    old_feedback = {k: v for k, v in feedback.items() if k != 'accent_validation_revision'}
    old = cast_imagination.material(role, bio, {**projection, 'casting_feedback': old_feedback})
    current = cast_imagination.material(role, bio, {**projection, 'casting_feedback': feedback})
    model = CreativeModel(); entry = {}
    cast_imagination.complete(lambda: model, old, entry, lambda *_: None)
    earlier = deepcopy(entry)
    cast_imagination.complete(lambda: model, current, entry, lambda *_: None)
    assert len(model.calls) == 6
    assert entry['previous_generations'] == [earlier]
    assert cast_imagination.ready(entry, current)
    cast_imagination.complete(lambda: pytest.fail('An unchanged refreshed actor called the model again'),
                              current, entry, lambda *_: None)
