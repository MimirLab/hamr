from copy import deepcopy

import pytest

from audiobook import cast_actor, cast_feedback, cast_pronunciation_inference
from audiobook.cast_missing_accent import requested_missing_accent


@pytest.mark.parametrize('comment,phrase', [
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
    'Please use a British English accent.',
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
