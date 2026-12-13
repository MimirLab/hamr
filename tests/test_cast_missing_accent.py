from copy import deepcopy

import pytest

from audiobook import cast_actor, cast_feedback, cast_pronunciation_inference
from audiobook.cast_missing_accent import requested_missing_accent


@pytest.mark.parametrize('comment,phrase', [
    ('Please use a British English accent.', 'British English accent'),
    ('The previous take has no subtle Korean accent.', 'subtle Korean accent'),
    ('The old voice has no slight Italian accent.', 'slight Italian accent'),
    ('Her requested Brazilian accent is missing.', 'Brazilian accent'),
    ('It is missing the Nigerian accent.', 'Nigerian accent'),
    ('She lacks a subtle New England accent.', 'subtle New England accent'),
    ('The slight Romanian accent is absent.', 'slight Romanian accent'),
])
def test_missing_accent_is_positive_direction_with_exact_rejected_review_span(comment, phrase):
    feedback = cast_feedback.rejected_actor(comment)
    before = deepcopy(feedback)
    correction = requested_missing_accent(feedback)
    assert correction['requested_accent'] == phrase
    span = correction['comment_span']
    assert comment[span['start']:span['end']] == span['text']
    assert feedback['requested_pronunciation'] == correction
    assert feedback == before and feedback['comment'] == comment


@pytest.mark.parametrize('comment', [
    'UK', 'echo and old recording', 'no accent',
    'Do not use a Japanese accent; use Boston English.',
    'Use the next voice without a Russian accent.',
    'The Russian accent is not missing.',
    'no French accent, please',
    'If the voice lacks a Norwegian accent, ask me first.',
    'No Russian accent and no Italian accent.',
])
def test_other_or_ambiguous_feedback_is_not_turned_into_a_positive_accent(comment):
    feedback = cast_feedback.rejected_actor(comment)
    assert requested_missing_accent(feedback) is None
    assert 'requested_pronunciation' not in feedback


@pytest.mark.parametrize('decision', [None, 'accepted'])
def test_absence_in_ordinary_character_material_is_not_a_listener_request(decision):
    assert requested_missing_accent({'about': 'previous_actor', 'decision': decision,
                                    'comment': 'No slight Italian accent.'}) is None


def test_exact_listener_correction_survives_conflicting_history_without_another_model_choice():
    projection, _ = cast_actor.project({'id': 'lina', 'label': 'Lina'}, {'claims': [{
        'id': 'history', 'statement': 'Lina grew up in London speaking English.',
        'facet': 'social_formation', 'basis': 'narrator_assertion',
        'stance': 'asserted', 'scope': 'identity',
    }], 'sections': []}, casting_inference=True)
    projection['casting_feedback'] = cast_feedback.rejected_actor('The old voice has no slight Italian accent.')
    before = deepcopy(projection)
    result, history = cast_actor.pronunciation(None, projection)
    assert result['accent'] == 'Use a slight Italian accent when speaking English.'
    assert result['accent_claims'] == []
    assert history[0]['model_calls'] == 0
    assert cast_pronunciation_inference.infer(None, projection) == (result, history)
    assert projection == before


def test_listener_accent_resolution_keeps_compatible_requests_and_obeys_latest_prohibition():
    from audiobook.cast_rejected_accent import rejects

    role = {'id':'mira','label':'Mira'}
    projection,_ = cast_actor.project(role,{'claims':[{
        'id':'home','statement':'Mira grew up in Dublin speaking English.',
        'facet':'social_formation','basis':'narrator_assertion','scope':'identity','stance':'asserted'
    }],'sections':[]}, casting_inference=True)
    default,_ = cast_actor.pronunciation(None,projection)
    assert 'Dublin' in default['accent']
    history = []
    for index,comment in enumerate(['Please use a slight Italian accent.',
                                    'The old voice has no slight Italian accent.',
                                    'Keep her voice warm.',
                                    'The voice is missing a slight Italian accent. I changed my mind. Avoid a slight Italian accent.',
                                    'Keep the friendly tone.', 'Use a slight Italian accent.']):
        feedback = cast_feedback.rejected_actor(comment,history=history)
        selection,_ = cast_actor.pronunciation(None,{**projection,'casting_feedback':feedback})
        if index in (3,4):
            assert selection==default
            assert rejects(feedback,'Italian') and 'requested_pronunciation' not in feedback
        else:
            assert selection['accent']=='Use a slight Italian accent when speaking English.'
            assert not rejects(feedback,selection['accent'])
            if index==2:
                assert feedback['requested_pronunciation']['review_id']=='1'
        history.append({'id':str(index),'role':'mira','area':'voice','comment':comment})
